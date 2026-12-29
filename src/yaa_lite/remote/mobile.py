"""Authenticated Android API with loopback and explicit personal HTTPS modes.

Legacy mode stays on loopback for an owner's reverse proxy. Personal hosting
binds the home interfaces only with a TLS context. Application tasks are queued
rather than executed by HTTP request threads.
"""
from __future__ import annotations

from collections import deque
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import queue
import re
import secrets
import socket
import ssl
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit
import zipfile

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_JSON_BYTES = 32 * 1024
MAX_EVENTS_RESPONSE_BYTES = 1024 * 1024
_REQUEST_ID = re.compile(r'^[A-Za-z0-9_-]{8,128}$')
_NONCE = re.compile(r'^[A-Za-z0-9_-]{8,100}$')
_TOKEN = re.compile(r'^[A-Za-z0-9_-]{32,128}$')


class MobileServerError(RuntimeError):
    pass


class MobileServer:
    def __init__(self, token: str, handler, inbox: Path, port: int = 8766, activity=None, keep_awake=False, bind='127.0.0.1', tls_context=None, *, live_audio_output=''):
        if not isinstance(token, str) or not _TOKEN.fullmatch(token):
            raise MobileServerError('Invalid Android pairing token')
        if not 0 <= int(port) <= 65535:
            raise MobileServerError('Invalid Android companion port')
        self._token = token
        self.handler = handler
        self.inbox = Path(inbox)
        self.port = int(port)
        if bind not in ('127.0.0.1','0.0.0.0','::') or (bind!='127.0.0.1' and tls_context is None):
            raise MobileServerError('Non-loopback connections require HTTPS')
        self.bind,self.tls_context=bind,tls_context
        self._live_audio_output = (
            (live_audio_output or os.environ.get('YAA_LIVE_AUDIO_OUTPUT', '')).strip()
            if tls_context is not None and sys.platform == 'win32' else ''
        )
        self._live_audio_cancel = None
        self.activity = activity or (lambda *_: None)
        from .power import AwakeGuard
        self._power = AwakeGuard(keep_awake, activity=self.activity)
        self._lock = threading.RLock()
        self._events = deque(maxlen=512)
        self._event_id = 0
        self._event_epoch = secrets.token_hex(16)
        self._requests = {}
        self._stop_requests = {}
        self._desktop_text_status = {}
        self._desktop_receipts = None
        self._jobs = queue.Queue(maxsize=16)
        self._audio_jobs=queue.Queue(maxsize=2)
        self._stopping = threading.Event()
        self._accepting = threading.Event()
        self._server = None
        self._http_thread = None
        self._worker = None
        self._audio_worker=None
        self._last_seen = 0.0

    def _check_file_transfer(self):
        if self._stopping.is_set():
            raise MobileServerError('File transfer stopped')
        self.handler.check_desktop()

    def audio_playback_allowed(self):
        """Recheck desktop consent during playback, including the final write."""
        if self._stopping.is_set():
            return False
        try:
            self.handler.check_desktop()
        except Exception:
            return False
        return True

    def publish(self, text: str, approval_token: str | None = None, expires_at: float | None = None,
                clear_approval: bool = False, download_path=None, download_name=None,
                dictation_id=None,dictation_text=None,dictation_error=None, progress=None, source_preview=None, receipt_nonce=None) -> dict:
        if len(str(text)) > 65536:
            raise MobileServerError('Android message exceeds event limit')
        if approval_token is not None and not _NONCE.fullmatch(approval_token):
            raise MobileServerError('Invalid approval identifier')
        if approval_token:
            expiry = time.time() + 900 if expires_at is None else float(expires_at)
            if not math.isfinite(expiry):
                raise MobileServerError('Invalid approval expiry')
        if dictation_id is not None and not _NONCE.fullmatch(str(dictation_id)):raise MobileServerError('Invalid dictation identifier')
        with self._lock:
            if self._stopping.is_set():
                return {}
            self._event_id += 1
            event = {'id': self._event_id, 'type': 'approval' if approval_token else 'message',
                     'text': str(text), 'created_at': time.time()}
            if progress is not None:
                if not isinstance(progress, dict):
                    raise MobileServerError('Invalid task progress')
                state = progress.get('state')
                if state not in ('started', 'working', 'done', 'failed', 'stopped', 'unverified'):
                    raise MobileServerError('Invalid task progress state')
                event['type'] = 'progress'
                event['progress'] = {'state': state, 'step': max(0, min(100, int(progress.get('step', 0))))}
            if clear_approval:
                event['clear_approval'] = True
            if source_preview is not None:
                # Older clients must not offer an unchecked download.
                event.update(source_path=source_preview.destination.name, source_receipt=receipt_nonce,
                             source_sha256=source_preview.archive_sha256, source_size=source_preview.size)
            if download_path is not None:
                event.update(type='file', download_path=str(download_path), download_name=str(download_name or 'download'))
            if dictation_id is not None:
                event.update(type='dictation',dictation_id=str(dictation_id))
                if dictation_text is not None:event['dictation_text']=str(dictation_text)[:5000]
                if dictation_error is not None:event['dictation_error']=str(dictation_error)[:500]
            if clear_approval or approval_token:
                # Retain preview text, but never replay superseded controls, even
                # when the invalidation falls on a later page than the preview.
                for previous in self._events:
                    previous.pop('token', None)
            if approval_token:
                event['expires_at'] = expiry
                if expiry > time.time():
                    event['token'] = approval_token
            self._events.append(event)
            return dict(event)

    def send_message(self, chat_id, text: str, reply_markup=None) -> dict:
        """Channel adapter used by the desktop assistant service."""
        approval_token = None
        if isinstance(reply_markup, dict):
            for row in reply_markup.get('inline_keyboard', []):
                for button in row:
                    data = str(button.get('callback_data') or '')
                    if data.startswith('approve:'):
                        approval_token = data.split(':', 1)[1]
        expiry = reply_markup.get('expires_at') if isinstance(reply_markup, dict) else None
        event = self.publish(text, approval_token=approval_token, expires_at=expiry)
        return {'message_id': event.get('id', 0), **event}

    def status_text(self) -> str:
        if not self._accepting.is_set():
            return 'Android connection stopped'
        if self._last_seen and time.time() - self._last_seen < 15:
            return f'Android connected — 127.0.0.1:{self.port}'
        return f'Android waiting for phone — 127.0.0.1:{self.port}'

    def _snapshot(self, after: int, epoch: str | None = None) -> dict:
        with self._lock:
            oldest = self._events[0]['id'] if self._events else self._event_id + 1
            reset = ((epoch is not None and epoch != self._event_epoch)
                     or after > self._event_id or after < oldest - 1)
            selected = []
            # The native app bounds responses to 2 MiB. Account for UTF-8
            # bytes, not character count: full Arabic previews can be large.
            # Leave room for envelope fields and delimiters.
            encoded_size = 1024
            now = time.time()
            for event in self._events:
                if not reset and event['id'] <= after:
                    continue
                if 'token' in event and event['expires_at'] <= now:
                    event.pop('token')
                event_size = len(json.dumps(event, ensure_ascii=False).encode('utf-8')) + 2
                if selected and (len(selected) >= 100 or encoded_size + event_size > MAX_EVENTS_RESPONSE_BYTES):
                    break
                selected.append(dict(event))
                encoded_size += event_size
            cursor = selected[-1]['id'] if selected else self._event_id
            return {'events': selected, 'cursor': cursor, 'epoch': self._event_epoch,
                    'reset': reset, 'has_more': cursor < self._event_id}

    def _enqueue(self, request_id: str, fingerprint: str, task: tuple) -> tuple[int, dict]:
        stop = task[0] == 'desktop_stop'
        tracked_text = task[0] == 'desktop_text'
        with self._lock:
            if not self._accepting.is_set():
                return 503, {'error': 'connection_stopping'}
            previous = self._requests.get(request_id) or self._stop_requests.get(request_id)
            if previous:
                old_fingerprint, job_id = previous
                if not hmac.compare_digest(old_fingerprint, fingerprint):
                    return 409, {'error': 'request_id_conflict'}
                return 202, {'job_id': job_id, 'duplicate': True}
            job_id = request_id if tracked_text else secrets.token_urlsafe(12)
            if stop:
                # Keep emergency cancellation available even if the normal
                # request cache is full.
                self._stop_requests[request_id] = (fingerprint, job_id)
                if len(self._stop_requests) > 128:
                    del self._stop_requests[next(iter(self._stop_requests))]
            else:
                if len(self._requests) >= 4096:
                    return 429, {'error': 'request_limit_restart_connection'}
                if tracked_text:
                    if self._jobs.full():
                        return 429, {'error': 'task_queue_full'}
                    receipt = self._desktop_receipts.reserve(job_id, fingerprint)
                    if receipt == 'conflict':
                        return 409, {'error': 'request_id_conflict'}
                    if receipt == 'duplicate':
                        return 202, {'job_id': job_id, 'duplicate': True}
                try:
                    (self._audio_jobs if task[0]=='dictation' else self._jobs).put_nowait((job_id, task))
                except queue.Full:
                    return 429, {'error': 'task_queue_full'}
                self._requests[request_id] = (fingerprint, job_id)
                if tracked_text:
                    self._desktop_text_status[job_id] = {'state': 'queued'}
        # Run cancellation promptly, outside both the job queue and transport
        # lock. Cancelling may publish an event through this transport.
        if stop:
            self.handler.stop_desktop_task()
        return 202, {'job_id': job_id}

    def _discard_queued_job(self, job_id, task):
        if task[0] == 'document':
            task[1].unlink(missing_ok=True)
        elif task[0] in {'file_import', 'dictation'}:
            task[1][0].unlink(missing_ok=True)
        elif task[0] == 'desktop_text':
            try:
                self._desktop_receipts.finish(job_id, 'cancelled')
            except Exception:
                self.activity('remote_receipt_error', 'Could not persist queued desktop cancellation')
            with self._lock:
                self._desktop_text_status[job_id] = {'state': 'cancelled'}

    def _close_desktop_receipts(self):
        # Detach under the server lock so stop() and the worker's finalizer may
        # race safely without double-releasing the shared encrypted store.
        with self._lock:
            receipts, self._desktop_receipts = self._desktop_receipts, None
        if receipts is not None:
            try:
                receipts.close()
            except Exception:
                self.activity('remote_receipt_error', 'Could not close encrypted desktop receipts')

    def _run_jobs(self,jobs=None):
        jobs=self._jobs if jobs is None else jobs
        try:
            while not self._stopping.is_set():
                try:
                    job_id, task = jobs.get(timeout=.2)
                except queue.Empty:
                    continue
                try:
                    if self._stopping.is_set():
                        self._discard_queued_job(job_id, task)
                        continue
                    kind, value = task
                    if kind == 'text':
                        self.handler.text(value)
                    elif kind == 'document':
                        self.handler.document(value, '')
                    elif kind == 'desktop_input':
                        self.handler.desktop_input(value)
                    elif kind == 'desktop_text':
                        with self._lock:
                            self._desktop_text_status[job_id] = {'state': 'working'}
                        result = self.handler.desktop_text(value)
                        self._desktop_receipts.finish(job_id, result.get('state'))
                        with self._lock:
                            self._desktop_text_status[job_id] = result
                    elif kind == 'file_import':
                        self.handler.file_import(*value)
                    elif kind=='dictation':self.handler.dictation(*value)
                    elif kind=='desktop_control':self.handler.desktop_control(value)
                    else:
                        self.handler.callback(value)
                except Exception:
                    # Exceptions from HTTP libraries can contain credentials/URLs.
                    # Never forward their text to the phone or activity log.
                    self.publish('تعذر إكمال المهمة. افحص حالة البرنامج على الكمبيوتر قبل إعادة المحاولة.')
                    self.activity('remote_task_error', f'job={job_id}; operation failed')
                    if task[0] == 'desktop_text':
                        with self._lock:
                            self._desktop_text_status[job_id] = {'state': 'unknown'}
                    if task[0] == 'document':
                        task[1].unlink(missing_ok=True)
                    elif task[0] in {'file_import','dictation'}:
                        task[1][0].unlink(missing_ok=True)
                finally:
                    jobs.task_done()
        finally:
            # Only the primary job worker touches desktop-text receipts. If it
            # outlives stop()'s bounded join, it releases the store on exit.
            if jobs is self._jobs and self._stopping.is_set():
                self._close_desktop_receipts()

    def start(self) -> bool:
        if self._accepting.is_set():
            return True
        if self._stopping.is_set():
            raise MobileServerError('Create a new Android connection after stopping it')
        self.inbox.mkdir(parents=True, exist_ok=True)
        from .desktop_receipts import DesktopTextReceipts

        self._desktop_receipts = DesktopTextReceipts(self.inbox.parent / 'desktop-receipts.sqlite3', self._token)
        companion = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            server_version = 'YourAssistant'
            sys_version = ''

            def setup(self):
                super().setup()
                self.connection.settimeout(15)

            def log_message(self, *_):
                pass

            def _send(self, status: int, payload: dict):
                body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Connection', 'close')
                self.end_headers()
                self.close_connection = True
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def _authorized(self) -> bool:
                # The native Android client sends no Origin. Disallow webpages
                # from using this loopback bridge, even if they know its URL.
                if self.headers.get('Origin') is not None:
                    self._send(403, {'error': 'browser_origin_not_allowed'})
                    return False
                authorization = self.headers.get('Authorization', '')
                expected = 'Bearer ' + companion._token
                if not hmac.compare_digest(authorization.encode('utf-8'), expected.encode('ascii')):
                    self._send(401, {'error': 'unauthorized'})
                    return False
                if not companion._accepting.is_set():
                    self._send(503, {'error': 'connection_stopping'})
                    return False
                companion._last_seen = time.time()
                return True

            def do_OPTIONS(self):
                self._send(405, {'error': 'method_not_allowed'})

            def do_GET(self):
                if not self._authorized():
                    return
                parsed = urlsplit(self.path)
                if parsed.path == '/v1/desktop/live-audio' and not parsed.query:
                    return self._live_audio(probe=True)
                if parsed.path == '/v1/capabilities':
                    capabilities = companion.handler.capabilities()
                    if companion._live_audio_output and capabilities.get('desktop'):
                        capabilities = {**capabilities, 'live_audio_preview': True}
                    return self._send(200, capabilities)
                if parsed.path == '/v1/desktop/task-queue':
                    snapshot = getattr(companion.handler, 'recovery_queue_snapshot', None)
                    if not callable(snapshot):
                        return self._send(404, {'error': 'not_found'})
                    if parsed.query:
                        return self._send(400, {'error': 'unexpected_query'})
                    try:
                        return self._send(200, snapshot())
                    except Exception:
                        return self._send(503, {'error': 'task_queue_unavailable'})
                if parsed.path == '/v1/desktop/task':
                    snapshot = getattr(companion.handler, 'recovery_task_snapshot', None)
                    if not callable(snapshot):
                        return self._send(404, {'error': 'not_found'})
                    match = re.fullmatch(r'id=([1-9][0-9]{0,17})(?:&before=([1-9][0-9]{0,17}))?', parsed.query)
                    if not match:
                        return self._send(400, {'error': 'invalid_task_id'})
                    try:
                        task = snapshot(int(match[1]), before=int(match[2]) if match[2] else None)
                    except Exception:
                        return self._send(503, {'error': 'task_queue_unavailable'})
                    return self._send(200, task) if task else self._send(404, {'error': 'task_not_found'})
                if parsed.path == '/v1/desktop/text':
                    identifier = parse_qs(parsed.query).get('id', [''])[0]
                    if not _REQUEST_ID.fullmatch(identifier) or len(identifier) > 110:
                        return self._send(400, {'error': 'invalid_operation_id'})
                    job_id = 'desktop_text_' + identifier
                    with companion._lock:
                        status = companion._desktop_text_status.get(job_id)
                    return self._send(200, status if status is not None else companion._desktop_receipts.lookup(job_id))
                if parsed.path=='/v1/windows':
                    try:
                        companion.handler.check_desktop()
                        return self._send(200,companion.handler.desktop.list_windows())
                    except Exception:return self._send(400,{'error':'تعذر قراءة النوافذ. تحقق من جلسة Windows وصلاحيات التحكم.'})
                if parsed.path in {'/v1/desktop', '/v1/files', '/v1/files/download'}:
                    transfer_started = False
                    try:
                        companion.handler.check_desktop()
                        if parsed.path == '/v1/desktop':
                            if parsed.query == 'draft=chatgpt':
                                return self._send(200, companion.handler.prepare_chatgpt_draft())
                            image_id = parse_qs(parsed.query).get('image_id', [''])[0]
                            if re.fullmatch(r'[0-9a-f]{64}', image_id):
                                return self._send(200, companion.handler.desktop.frame(known_image=image_id))
                            return self._send(200, companion.handler.desktop.frame())
                        query = parse_qs(parsed.query)
                        relative = query.get('path', [''])[0]
                        if parsed.path == '/v1/files':
                            return self._send(200, companion.handler.files.listing(relative))
                        from .files import MAX_TRANSFER, _download_identity
                        path = companion.handler.files.resolve(relative, file=True)
                        signature = _download_identity(path.stat(follow_symlinks=False))
                        flags = (os.O_RDONLY | getattr(os, 'O_BINARY', 0) |
                                 getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
                        with os.fdopen(os.open(path, flags), 'rb') as source:
                            opened = os.fstat(source.fileno())
                            if _download_identity(opened) != signature:
                                return self._send(409, {'error': 'File changed before download'})
                            size = opened.st_size
                            if size > MAX_TRANSFER:
                                return self._send(413, {'error': 'File exceeds 256 MiB'})
                            transfer_started = True
                            self.send_response(200)
                            self.send_header('Content-Type', 'application/octet-stream')
                            self.send_header('Content-Length', str(size))
                            self.send_header('Cache-Control', 'no-store')
                            self.send_header('Connection', 'close')
                            self.end_headers()
                            self.close_connection = True
                            remaining = size
                            while remaining:
                                chunk = source.read(min(65536, remaining))
                                if not chunk:
                                    return
                                remaining -= len(chunk)
                                if not remaining:
                                    # Withhold the final block on changes. Once headers are
                                    # sent, an early EOF signals failure to the client.
                                    current = companion.handler.files.resolve(relative, file=True)
                                    if (current != path
                                            or _download_identity(os.fstat(source.fileno())) != signature
                                            or _download_identity(current.stat(follow_symlinks=False)) != signature):
                                        return
                                # Stop an in-flight transfer when the owner disables sharing.
                                companion._check_file_transfer()
                                self.wfile.write(chunk)
                        return
                    except (BrokenPipeError, ConnectionResetError):
                        return
                    except Exception as exc:
                        if transfer_started:
                            self.close_connection = True
                            return
                        from .desktop import DesktopError
                        from .files import FileError
                        return self._send(400, {'error': str(exc) if isinstance(exc,(DesktopError,FileError)) else 'Desktop/file operation unavailable'})
                if parsed.path != '/v1/events':
                    return self._send(404, {'error': 'not_found'})
                try:
                    query = parse_qs(parsed.query, strict_parsing=bool(parsed.query), keep_blank_values=True)
                    if set(query) - {'after', 'epoch'}:
                        raise ValueError()
                    values = query.get('after', ['0'])
                    if len(values) != 1 or not values[0].isdigit():
                        raise ValueError()
                    after = int(values[0])
                    epochs = query.get('epoch')
                    if epochs is not None and (len(epochs) != 1 or not re.fullmatch(r'[0-9a-f]{32}', epochs[0])):
                        raise ValueError()
                except ValueError:
                    return self._send(400, {'error': 'invalid_cursor'})
                self._send(200, companion._snapshot(after, epochs[0] if epochs else None))

            def _length(self, maximum: int, allow_empty=False) -> int | None:
                lengths = self.headers.get_all('Content-Length') or []
                if self.headers.get('Transfer-Encoding') is not None or len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,10}', lengths[0]):
                    self._send(400, {'error': 'content_length_required'})
                    return None
                length = int(lengths[0])
                if length > maximum:
                    self._send(413, {'error': 'payload_too_large'})
                    return None
                if length == 0 and not allow_empty:
                    self._send(400, {'error': 'empty_payload'})
                    return None
                return length

            def _live_audio(self, *, probe=False):
                from ..voice.live_output import PCM_FRAME_BYTES, PCM_MAX_BYTES, check_output_route, play_pcm

                if not companion._live_audio_output:
                    return self._send(503 if probe else 404, {'error': 'live_audio_output_unavailable'})
                if not probe:
                    if self.headers.get('Transfer-Encoding') or self.headers.get('Content-Type') != 'application/octet-stream':
                        return self._send(415, {'error': 'unsupported_media_type'})
                    length = self._length(PCM_MAX_BYTES)
                    if length is None:
                        return
                    if length % PCM_FRAME_BYTES:
                        return self._send(400, {'error': 'invalid_pcm_length'})
                try:
                    companion.handler.check_desktop()
                except Exception:
                    return self._send(403, {'error': 'desktop_disabled'})
                with companion._lock:
                    cancelled = None
                    if companion._live_audio_cancel is None:
                        cancelled = companion._live_audio_cancel = threading.Event()
                if cancelled is None:
                    return self._send(409, {'error': 'live_audio_busy'})
                try:
                    import sounddevice

                    if probe:
                        check_output_route(sounddevice, companion._live_audio_output)
                        if cancelled.is_set() or not companion.audio_playback_allowed():
                            return self._send(409, {'error': 'live_audio_interrupted'})
                        return self._send(200, {'ready': True})
                    self.connection.settimeout(1.5)
                    played = play_pcm(sounddevice, companion._live_audio_output, self.rfile.read1, length,
                                      lambda: cancelled.is_set() or not companion.audio_playback_allowed())
                    return self._send(200, {'received_bytes': played})
                except (InterruptedError, EOFError, TimeoutError):
                    return self._send(409, {'error': 'live_audio_interrupted'})
                except Exception:
                    return self._send(503, {'error': 'live_audio_output_unavailable'})
                finally:
                    with companion._lock:
                        companion._live_audio_cancel = None

            def do_POST(self):
                if not self._authorized():
                    return
                parsed = urlsplit(self.path)
                path = parsed.path
                if path == '/v1/desktop/live-audio' and not parsed.query:
                    return self._live_audio()
                if path not in {'/v1/source-receipt', '/v1/messages', '/v1/new-chat', '/v1/uploads', '/v1/approvals', '/v1/desktop/input', '/v1/desktop/text', '/v1/desktop/stop', '/v1/files/upload','/v1/windows/action','/v1/dictation'}:
                    return self._send(404, {'error': 'not_found'})
                request_id = self.headers.get('X-Request-ID', '')
                if not _REQUEST_ID.fullmatch(request_id):
                    return self._send(400, {'error': 'request_id_required'})
                content_type = self.headers.get('Content-Type', '').split(';', 1)[0].strip().lower()
                is_upload = path == '/v1/uploads'
                is_file = path == '/v1/files/upload'
                is_audio=path=='/v1/dictation'
                if content_type != ('audio/mp4' if is_audio else 'application/octet-stream' if is_file else 'application/zip' if is_upload else 'application/json'):
                    return self._send(415, {'error': 'unsupported_media_type'})
                from .files import MAX_TRANSFER
                length = self._length(MAX_AUDIO_BYTES if is_audio else MAX_TRANSFER if is_file else MAX_UPLOAD_BYTES if is_upload else MAX_JSON_BYTES, allow_empty=is_file)
                if length is None:
                    return
                uploaded = None
                try:
                    digest = hashlib.sha256(self.path.encode('utf-8'))
                    if is_upload or is_file or is_audio:
                        if is_audio:
                            query=parse_qs(parsed.query)
                            if set(query)!={'id'} or len(query['id'])!=1 or not _NONCE.fullmatch(query['id'][0]):raise ValueError()
                            identifier=query['id'][0]
                        if is_file:
                            companion.handler.check_desktop()
                            query = parse_qs(parsed.query, keep_blank_values=True)
                            if set(query) != {'folder','name'} or any(len(v)!=1 for v in query.values()):raise ValueError()
                            folder, name = query['folder'][0], query['name'][0]
                            companion.handler.files.resolve(folder)
                            companion.handler.files.name(name)
                        uploaded = companion.inbox / (secrets.token_hex(16) + ('.m4a' if is_audio else '.bin' if is_file else '.zip'))
                        remaining = length
                        with uploaded.open('xb') as output:
                            # All transient uploads may contain private owner data.
                            # Restrict POSIX permissions before writing the first byte.
                            try:
                                os.chmod(uploaded, 0o600)
                            except OSError:
                                pass
                            while remaining:
                                block = self.rfile.read(min(65536, remaining))
                                if not block:
                                    raise ValueError()
                                if is_file:
                                    companion._check_file_transfer()
                                output.write(block)
                                digest.update(block)
                                remaining -= len(block)
                        if is_file:
                            # Also covers empty files and revocation during the final write.
                            companion._check_file_transfer()
                        if is_upload and not zipfile.is_zipfile(uploaded):
                            raise ValueError()
                        if is_audio:
                            with uploaded.open('rb') as audio:
                                if audio.read(12)[4:8]!=b'ftyp':raise ValueError()
                            task=('dictation',(uploaded,identifier))
                        else:task = ('file_import', (uploaded, folder, name)) if is_file else ('document', uploaded)
                    else:
                        raw = self.rfile.read(length)
                        if len(raw) != length:
                            raise ValueError()
                        digest.update(raw)
                        data = json.loads(raw.decode('utf-8'))
                        if not isinstance(data, dict):
                            raise ValueError()
                        if path == '/v1/source-receipt':
                            if (parsed.query or set(data) != {'nonce', 'sha256', 'size'}
                                    or not isinstance(data['nonce'], str)
                                    or not re.fullmatch('[0-9a-f]{48}', data['nonce'])
                                    or not isinstance(data['sha256'], str)
                                    or not re.fullmatch('[0-9a-f]{64}', data['sha256'])
                                    or type(data['size']) is not int or not 0 < data['size'] <= MAX_TRANSFER):
                                raise ValueError()
                            accepted = companion.handler.record_phone_receipt(
                                data['nonce'], data['sha256'], data['size'])
                            if not accepted:
                                return self._send(409, {'recorded': False})
                            return self._send(200, {'recorded': True, 'job_id': request_id})
                        if path == '/v1/messages':
                            value = data.get('text')
                            if set(data) != {'text'} or not isinstance(value, str) or not value.strip() or len(value) > 6000:
                                raise ValueError()
                            task = ('text', value.strip())
                        elif path == '/v1/desktop/text':
                            companion.handler.check_desktop()
                            identifier = data.pop('operation_id', None)
                            if not isinstance(identifier, str) or len(identifier) > 110 or not _REQUEST_ID.fullmatch(identifier):
                                raise ValueError()
                            if (set(data) - {'text', 'frame_id', 'chatgpt'}
                                    or not isinstance(data.get('frame_id'), str)
                                    or not isinstance(data.get('text'), str) or not 1 <= len(data['text']) <= 4000
                                    or '\x00' in data['text'] or type(data.get('chatgpt')) is not bool):
                                raise ValueError()
                            request_id = 'desktop_text_' + identifier
                            task = ('desktop_text', {**data, 'action': 'text', 'guard_window': True})
                        elif path == '/v1/desktop/input':
                            companion.handler.check_desktop()
                            task = ('desktop_input', data)
                        elif path=='/v1/windows/action':
                            companion.handler.check_desktop()
                            if set(data)!={'id','action'} or not isinstance(data['id'],str) or not _NONCE.fullmatch(data['id']) or data['action'] not in {'focus','close','minimize','maximize','restore'}:raise ValueError()
                            task=('desktop_control',data)
                        elif path == '/v1/desktop/stop':
                            if data:raise ValueError()
                            with companion._lock:
                                if companion._live_audio_cancel is not None:
                                    companion._live_audio_cancel.set()
                            task = ('desktop_stop', None)
                        elif path == '/v1/new-chat':
                            if data:
                                raise ValueError()
                            task = ('text', '/new')
                        else:
                            nonce = data.get('token')
                            approved = data.get('approve')
                            if set(data) != {'token', 'approve'} or not isinstance(nonce, str) or not _NONCE.fullmatch(nonce) or type(approved) is not bool:
                                raise ValueError()
                            task = ('callback', ('approve:' if approved else 'cancel:') + nonce)
                    status, payload = companion._enqueue(request_id, digest.hexdigest(), task)
                    if uploaded and (status != 202 or payload.get('duplicate')):
                        uploaded.unlink(missing_ok=True)
                    self._send(status, payload)
                except Exception:
                    if uploaded:
                        uploaded.unlink(missing_ok=True)
                    self._send(400, {'error': 'invalid_payload'})

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            address_family=socket.AF_INET6 if ':' in companion.bind else socket.AF_INET
            def server_bind(self):
                if self.address_family==socket.AF_INET6:
                    self.socket.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,0)
                super().server_bind()
            def handle_error(self,request,address):
                if not isinstance(sys.exc_info()[1],(ConnectionError,ssl.SSLError,TimeoutError)):
                    companion.activity("remote_transport_error",type(sys.exc_info()[1]).__name__)
            def process_request(self,request,address):
                if not self.slots.acquire(blocking=False):request.close();return
                try:super().process_request(request,address)
                except Exception:self.slots.release();raise
            def process_request_thread(self,request,address):
                try:super().process_request_thread(request,address)
                finally:self.slots.release()

        try:
            self._server = Server((self.bind, self.port), Handler)
            self._server.slots=threading.BoundedSemaphore(32)
            if self.tls_context:
                self._server.socket=self.tls_context.wrap_socket(self._server.socket,server_side=True,do_handshake_on_connect=False)
        except OSError as exc:
            if self._server is not None:
                try:
                    self._server.server_close()
                except OSError:
                    pass
                self._server = None
            self._close_desktop_receipts()
            raise MobileServerError('Android companion port is unavailable') from exc
        except Exception:
            if self._server is not None:
                try:
                    self._server.server_close()
                except OSError:
                    pass
                self._server = None
            self._close_desktop_receipts()
            raise
        self.port = self._server.server_address[1]
        self._accepting.set()
        self._worker = threading.Thread(target=self._run_jobs, daemon=True, name='yaa-android-tasks')
        self._audio_worker=threading.Thread(target=self._run_jobs,args=(self._audio_jobs,),daemon=True,name='yaa-android-dictation')
        self._http_thread = threading.Thread(target=self._server.serve_forever, daemon=True, name='yaa-android-api')
        try:
            self._worker.start()
            self._audio_worker.start()
            self._http_thread.start()
            self._power.start()
        except Exception:
            self._accepting.clear()
            self._stopping.set()
            try:
                self._power.stop()
            except Exception:
                pass
            if self._server is not None:
                if self._http_thread.is_alive():
                    self._server.shutdown()
                self._server.server_close()
                self._server = None
            for worker in (self._worker, self._audio_worker):
                if worker.is_alive():
                    worker.join(timeout=.5)
            if not any(worker.is_alive() for worker in (self._worker, self._audio_worker)):
                self._close_desktop_receipts()
            raise
        self.activity('remote_started', f'Android companion port:{self.port}, TLS:{self.tls_context is not None}')
        return True

    def stop(self) -> None:
        self._power.stop()
        with self._lock:
            self._accepting.clear()
            self._stopping.set()
        if hasattr(self.handler, 'close'):
            try:
                self.handler.close()
            except Exception:
                self.activity('remote_close_error', 'Android handler cleanup failed')
        for jobs in (self._jobs,self._audio_jobs):
            while True:
                try:job_id,task=jobs.get_nowait()
                except queue.Empty:break
                try:
                    self._discard_queued_job(job_id, task)
                finally:
                    jobs.task_done()
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._worker and self._worker is not threading.current_thread():
            self._worker.join(timeout=.5)
        if self._audio_worker and self._audio_worker is not threading.current_thread():self._audio_worker.join(timeout=.5)
        workers_alive = any(
            thread and thread.is_alive() for thread in (self._worker, self._audio_worker)
        )
        if self._desktop_receipts is not None and not workers_alive:
            self._close_desktop_receipts()
