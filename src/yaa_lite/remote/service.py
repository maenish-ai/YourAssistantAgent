"""Conversation and single-use review approvals for the Android companion.

The HTTP transport authenticates the paired device. This service never accepts
shell commands or treats plain text as permission to publish.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import json
import os
import stat
import re
from pathlib import Path
import secrets
import threading
import time
from typing import Callable

from ..agent.calculator import calculate, requested_expression
from ..agent.orchestrator import SmartAgentController
from ..ai.engine import ChatEngine
from ..ai.profiles import QWEN
from ..config import data_dir
from ..github_upload_v430 import (GitHubUploadError, describe_plan,
                                 is_upload_request, prepare_configured_upload, publish_upload)
from ..review_voice_v270 import (execute_reviewed_action, pending_is_fresh,
                                pending_signature)
from ..text_first_v300 import chat_context


def _desktop_choice(text):
    from ..agent.intent import normalized_command
    value = normalized_command(text).strip(' .،!؟?')
    return bool(re.fullmatch(r'(?:(?:الصفحه|الصفحة|النافذه|النافذة|التبويب|الخيار|رقم)\s+)?(?:الاول|الاولي|الاولى|الثاني|الثانيه|الثانية|الثالث|الثالثه|الثالثة|الرابع|الرابعه|الرابعة|[1-9١-٩])', value))


def _read_graph_candidate(text):
    """Only spend a planner turn on explicit requests to inspect current state."""
    from ..agent.intent import normalized_command

    value = normalized_command(str(text or ''))
    explicit_read = re.search(
        r'(?:ورجيني|فرجيني|اعرض|اظهر|افحص|شيك|تحقق|قائمة|'
        r'list|show|inspect|check|display)\b', value, re.I
    )
    question_read = re.search(r'(?:شو|ايش|what|which)\b', value, re.I)
    current_state = re.search(
        r'(?:المفتوح|مفتوح|المفتوحة|مفتوحه|المثبت|المثبتة|المثبته|'
        r'الحالي|الحالية|عندي|موجود|موجودة|'
        r'\bopen\b|\binstalled\b|\bcurrent(?:ly)?\b|'
        r'\bavailable\b|\bon my (?:computer|desktop)\b)', value, re.I
    )
    target = re.search(
        r'(?:ال)?(?:نافذ|نوافذ|نافذة|برنامج|برامج|تبويب|تبويبات|ملف|ملفات|مجلد|مجلدات|'
        r'windows?|apps?|applications?|tabs?|files?|folders?|desktop)\b', value, re.I
    )
    write_intent = re.search(
        r'(?:افتح|افتحي|فتح|اغلق|اغلاق|اقفل|سكر|احذف|امسح|انقل|انسخ|'
        r'اكتب|اضغط|شغل|نفذ|انشر|ارفع|حمل|فك|استخرج|ارسل|ابعث|'
        r'close|delete|move|copy|write|click|launch|execute|publish|upload|download|extract|unzip|send|pay|buy)\b',
        value, re.I
    )
    english_open_action = re.search(r'(?:^|(?:then|and|please)\s+)open\b', value, re.I)
    negative_intent = re.search(
        r"^(?:لا|ما|مش|don't|do not|never)\b|"
        r"(?:\b(?:و)?(?:لا|ما|مش)\s+(?:تعرض|ورجيني|فرجيني|افحص|شيك|تحقق)\b)|"
        r"(?:\b(?:don't|do not|never)\s+(?:show|list|inspect|check|display)\b)",
        value, re.I
    )
    exclusion_intent = re.search(
        r"(?:\b(?:but|and)\s+(?:do\s+not|don'?t|never|not)\b)|"
        r"(?:\b(?:except|excluding)\b)|"
        r"(?:\b(?:بس|لكن)\s+(?:مش|غير|بدون)\b|\b(?:ما عدا|باستثناء)\b)",
        value, re.I
    )
    asks_for_state = bool(explicit_read or (question_read and current_state))
    return bool(asks_for_state and target and not write_intent
                and not english_open_action and not negative_intent
                and not exclusion_intent)


def _mixed_workflow_request(text):
    """Return exact read/write intent only for explicit, supported mixed requests."""
    from ..agent.intent import explicit_example_only, normalized_command

    raw = str(text or "").strip()
    if not raw or explicit_example_only(raw):
        return None
    value = normalized_command(raw).strip(" .،!؟?")
    if re.match(r"^(?:كيف|شو يعني|ما هو|ما هي|what is|how to|can you explain|why)\b", value, re.I):
        return None
    if re.search(
        r"\b(?:don't|do not|never|not)\b|(?:^|[\s،])(?:لا|مش|بدون|ما)(?:\s|$)",
        value, re.I,
    ):
        return None
    read_pattern = r"(?:ورجيني|فرجيني|اعرض|اظهر|افحص|شيك|تحقق|قائمة|\b(?:list|show|inspect|check|display)\b)"
    write_verbs = (
        r"\b(?:create|make|copy|move|extract|unzip)\b|"
        r"(?:انشئ|انشي|اعمل|سوي|جهز|انسخ|انسخي|انقل|انقلي|فك|فكي|استخرج|استخرجي)"
    )
    read_segments = []
    for segment in re.split(write_verbs, value, flags=re.I):
        match = re.search(read_pattern, segment, re.I)
        if match:
            read_segments.append(segment[match.start():])
    read_text = " ".join(read_segments)
    if not read_text:
        return None

    reads = []
    patterns = (
        ("windows", r"(?:نوافذ|النوافذ|\bwindows?\b)"),
        ("apps", r"(?:برامج|برنامج|تطبيقات|تطبيق|\bapps?\b|\bapplications?\b|\bprograms?\b)"),
        ("active", r"(?:واجهة|عناصر الواجهة|النافذة النشطة|نافذة نشطة|\bactive\b|\bvisible elements\b|\bui elements\b)"),
        ("tabs", r"(?:تبويبات|تبويب|\btabs?\b)"),
        ("files", r"(?:ملفات|ملف|مجلدات|مجلد|فولدرات|\bfiles?\b|\bfolders?\b)"),
    )
    for alias, pattern in patterns:
        if re.search(pattern, read_text, re.I):
            reads.append(alias)
    if not reads or len(set(reads)) != len(reads):
        return None

    file_reference = bool(re.search(
        r"(?:ملفات?|ملف|archive|zip|\bfiles?\b|"
        r"\b[\w.-]+\.(?:pdf|docx?|xlsx?|pptx?|txt|csv|zip|png|jpe?g|gif|mp3|mp4|py|json|md)\b)",
        value, re.I,
    ))
    folder_reference = bool(re.search(
        r"(?:مجلد|مجلدات|فولدر|folders?|\bdirectories\b)", value, re.I
    ))
    create = bool(re.search(r"\b(?:create|make)\b|(?:انشئ|انشي|اعمل|سوي|جهز)", value, re.I))
    copy = bool(re.search(r"\bcopy\b|(?:انسخ|انسخي)", value, re.I))
    move = bool(re.search(r"\bmove\b|(?:انقل|انقلي)", value, re.I))
    extract = bool(re.search(r"\b(?:extract|unzip)\b|(?:فك|فكي|استخرج|استخرجي)", value, re.I))

    writes = []
    if create and folder_reference:
        writes.append("create_folder")
    if copy and file_reference:
        writes.append("copy_file")
    if move and file_reference:
        writes.append("move_file")
    if extract and file_reference:
        writes.append("extract_zip")
    if not writes:
        return None

    unsupported = bool(re.search(
        r"\b(?:delete|remove|upload|download|publish|share|send|email|rename|install|"
        r"shell|script|execute|write|click|type|press)\b|"
        r"(?:احذف|احذفي|امسح|امسحي|ارفع|حمّل|حمل|انشر|شارك|ارسل|ابعث|"
        r"غير اسم|اعد تسمية|اكتب|اضغط|ثبت)",
        value, re.I,
    ))
    return {"reads": tuple(reads), "writes": tuple(writes), "unsupported": unsupported}


@dataclass
class Approval:
    token: str
    kind: str
    payload: object
    signature: str
    expires_at: float


class RemoteAssistant:
    def __init__(self, db, settings, runtime, facebook, publish: Callable,
                 root: Path, activity=None, controller=None):
        self.db, self.settings, self.facebook = db, settings, facebook
        self.runtime = runtime
        from .desktop import WindowsDesktop
        from .files import RemoteFiles
        self.desktop = WindowsDesktop(lambda: bool(getattr(settings,'remote_desktop_enabled',False)))
        self.files = RemoteFiles(Path.home() if getattr(settings,'remote_files_all_drives',False) else (getattr(settings,'remote_files_root','') or Path.home()),
                                 all_drives=getattr(settings,'remote_files_all_drives',False))
        self.publish = publish
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.activity = activity or db.add_activity
        self.controller = controller or SmartAgentController(db, settings, ChatEngine(runtime), facebook)
        self._lock = threading.RLock()
        self._closed = False
        self._reply_generation = 0
        self._approval: Approval | None = None
        self._watching: dict[int, int] = {}
        self._notified: set[int] = set()
        self._last_failure: dict | None = None
        self._last_chat_route: tuple[int, str] | None = None
        self._desktop_history: list[dict] = []
        self._active_inventory_runs: set[int] = set()
        self._active_file_action_runs: set[int] = set()
        self._active_mixed_workflow_runs: set[int] = set()
        self._desktop_clarification = None
        self._phone_uploads: list[dict] = []
        self.session_id = self._load_session()
        # A restart cannot retain a remotely clickable operation.
        self.db.clear_pending_action(self.session_id)
        if hasattr(facebook, 'add_completion_listener'):
            facebook.add_completion_listener(self._completed)

    def _load_session(self) -> int:
        path = self.root / 'conversation.json'
        try:
            identifier = int(json.loads(path.read_text(encoding='utf-8'))['session_id'])
            if self.db.get_session(identifier):
                return identifier
        except (OSError, ValueError, TypeError, KeyError):
            pass
        return self._new_session()

    def _new_session(self) -> int:
        identifier = self.db.create_session('hammer', title='Android')
        path = self.root / 'conversation.json'
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps({'session_id': identifier}), encoding='utf-8')
        temporary.replace(path)
        return identifier

    def _reply(self, text: str, *, token=None, expires_at=None, session_id=None, clear_approval=False, persist=True) -> None:
        with self._lock:
            if self._closed:
                return
            text = str(text or '').strip()
            if not text:
                return
            if persist:
                self.db.add_message('assistant', text, 'hammer', session_id or self.session_id)
            # Events carry the complete preview, including every target. Native
            # Android renders it with a scroll view; nothing is truncated here.
            chunks = [text[i:i + 30000] for i in range(0, len(text), 30000)]
            for i, chunk in enumerate(chunks):
                final = i == len(chunks) - 1
                prefix = f'({i + 1}/{len(chunks)})\n' if len(chunks) > 1 else ''
                self.publish(prefix + chunk, approval_token=token if final else None,
                             expires_at=expires_at if final else None,
                             clear_approval=clear_approval and i == 0)

    def _invalidate(self) -> None:
        with self._lock:
            approval, self._approval = self._approval, None
        if approval and approval.kind == 'github':
            Path(approval.payload.archive).unlink(missing_ok=True)
        if approval and not self._closed:
            # Persist the invalidation in the event stream so reconnecting
            # clients do not revive buttons from older replayed previews.
            self.publish('', clear_approval=True)

    def _offer(self, kind: str, payload, signature: str, summary: str) -> None:
        self._invalidate()
        ttl = min(15 * 60, max(60, int(self.settings.approval_timeout_minutes) * 60))
        approval = Approval(secrets.token_urlsafe(24), kind, payload, signature, time.time() + ttl)
        # Publish and install the approval under the same lock: a fast phone
        # must not observe a button before callback() can recognize its token.
        # If publication fails, no approval remains executable.
        with self._lock:
            if self._closed:
                return
            self._approval = approval
            try:
                self._reply(summary, token=approval.token, expires_at=approval.expires_at)
            except Exception:
                if self._approval is approval:
                    self._approval = None
                raise

    def diagnostics(self) -> str:
        """Local snapshot, intentionally independent of model/browser calls."""
        from .. import __version__
        from ..ai.runtime import get_groq_api_key
        configured = bool(get_groq_api_key(required=False))
        states = {'not_checked': 'لم يتم الفحص', 'connected': 'متصل',
                  'manual_login': 'يلزم تسجيل الدخول', 'not_connected': 'غير متصل',
                  'verification_required': 'يلزم تحقق فيسبوك',
                  'browser_not_connected': 'المتصفح غير مربوط', 'error': 'خطأ في آخر فحص'}
        # Cached status is not a new login check. Do not forward arbitrary
        # service error text as part of a shareable report.
        state = states.get(getattr(self.facebook, '_last_status', 'not_checked'), 'غير مؤكد')
        lines = ['تشخيص الاتصال', f'Windows: {__version__}',
                 'الهاتف ← الكمبيوتر: وصل طلب التشخيص بنجاح',
                 'مفتاح Groq: ' + ('موجود؛ لم يتم اختبار صلاحيته بهذا الأمر' if configured else 'غير مضبوط'),
                 'فيسبوك (آخر حالة محفوظة، وليس فحصاً مباشراً): ' + state,
                 f'المجموعات المحفوظة: {self.db.count_groups()}']
        from .home import connection_scope
        lines.append('الوصول من خارج البيت: ' + connection_scope(self.settings))
        if getattr(self.settings, 'local_chat_for_advice', False):
            lines.append('أسئلة الرأي: النموذج المحلي — لفحصه أرسل /local_check.')
        report = self._last_failure
        if report:
            lines.extend([f"آخر خطأ خلال هذا التشغيل: {report['code']} / {report['reference']}",
                          'وقت الخطأ: ' + report['time_utc'],
                          'المرحلة: ' + report['stage']])
            if report['locations']:
                lines.append('موضع الكود: ' + ' → '.join(report['locations']))
        else:
            lines.append('لم يُسجل خطأ تجهيز مهمة خلال هذا التشغيل.')
        return '\n'.join(lines)

    def _memory_rows(self):
        session = self.db.get_session(self.session_id)
        if not getattr(self.settings, 'learning_enabled', False) or not session or not session.get('memory_enabled', 1) or session.get('is_private', 0):
            return []
        return self.db.list_memory_items(limit=20, kind='owner_note')

    def _memory_command(self, text):
        """Owner notes and explicit evidence views never authorize actions."""
        if text.split(maxsplit=1)[0].casefold() == '/episodes':
            query = re.fullmatch(r'/episodes(?:\s+(completed|review))?(?:\s+([1-9]|1[0-9]|20))?', text, re.I)
            if not query:
                self._reply('أرسل /episodes [completed أو review] [عدد من 1 إلى 20].', persist=False)
                return True
            outcome = (query[1] or 'all').lower()
            limit = int(query[2] or 10)
            with self._lock:
                session_id = self.session_id
                if not self._skills_enabled(session_id):
                    self._reply('عرض الذاكرة العرضية غير متاح؛ تحقق من إعدادات التعلم والخصوصية.', persist=False)
                    return True
                rows = self.db.recent_desktop_episodes(session_id, limit=limit, outcome=outcome)
                if not self._skills_enabled(session_id):
                    return True
                states = {'running': 'لم تسجل نتيجة نهائية', 'done': 'انتهت الخطوات',
                          'stopped': 'توقفت', 'failed': 'تعذرت', 'unverified': 'تحتاج إلى تحقق'}
                lines = ['سجل تجارب الكمبيوتر في هذه المحادثة (بيانات التنفيذ فقط):']
                for row in rows:
                    state = states.get(row['state'], 'غير معروفة')
                    started = row['started_at'] + ' UTC' if row['started_at'] else 'وقت غير مسجل'
                    finished = row['finished_at'] + ' UTC' if row['finished_at'] else 'وقت غير مسجل'
                    line = (f"#{row['id']} — {state} | بدء: {started} | نهاية: {finished} | "
                            f"ردود الأدوات: {row['returned_count']}/{row['step_count']}")
                    if row['source_run_id'] is not None:
                        line += f" | متابعة #{row['source_run_id']}"
                    lines.append(line)
                self._reply('\n'.join(lines) if rows else 'لا توجد تجارب تنفيذ محفوظة في هذه المحادثة.',
                            persist=False)
            return True
        if text.strip().lower() in {'/failures', 'الأخطاء السابقة', 'الاخطاء السابقة'}:
            session = self.db.get_session(self.session_id)
            enabled = bool(getattr(self.settings, 'learning_enabled', False) and session and
                           session.get('memory_enabled', 1) and not session.get('is_private', 0))
            rows = self.db.list_memory_items(limit=5, kind='desktop_failure') if enabled else []
            if not rows:
                self._reply('لا توجد أخطاء محفوظة متاحة، أو أن التعلم معطل.')
            else:
                self._reply('آخر أخطاء مهام الكمبيوتر المسجلة (رموز فقط، بلا تفاصيل خاصة):\n' +
                            '\n'.join(f"{r['id']}: {r['content']} — {r['created_at']}" for r in rows) +
                            '\nيمكن حذف سجل برقم /forget_failure متبوعاً بالرقم.')
            return True
        forget_failure = re.fullmatch(r'/forget_failure\s+(\d+)', text.strip(), re.I)
        if forget_failure:
            session = self.db.get_session(self.session_id)
            enabled = bool(getattr(self.settings, 'learning_enabled', False) and session and
                           session.get('memory_enabled', 1) and not session.get('is_private', 0))
            rows = self.db.list_memory_items(limit=100, kind='desktop_failure') if enabled else []
            item = next((r for r in rows if r['kind'] == 'desktop_failure' and r['id'] == int(forget_failure.group(1))), None)
            if item:
                self.db.delete_memory_item(item['id'])
                self._reply('حذفت سجل الخطأ.')
            else:
                self._reply('لم أجد سجل خطأ بهذا الرقم.')
            return True
        if text.strip().lower() in {'/memory', 'اعرض الذاكرة', 'اعرض الذاكره'}:
            rows = self._memory_rows()
            self._reply('الذاكرة المحفوظة:\n' + '\n'.join(f"{r['id']}: {r['content']}" for r in rows)
                        if rows else 'لا توجد ملاحظات متاحة في الذاكرة، أو أن التعلم معطل.', persist=False)
            return True
        if text.split(maxsplit=1)[0].casefold() == '/memory_semantic':
            from ..agent.semantic_memory import SemanticMemoryError, rank_semantic_notes
            parts = text.strip().split(maxsplit=1)
            if len(parts) != 2 or not 1 <= len(parts[1]) <= 300:
                self._reply('أرسل /memory_semantic ثم عبارة بحث من 1 إلى 300 حرف. يتطلب مزود تضمين محلياً موثوقاً.', persist=False)
                return True
            with self._lock:
                session_id = self.session_id
                rows = self._memory_rows()
                if not rows:
                    self._reply('لا توجد ملاحظات متاحة للبحث الدلالي.', persist=False)
                    return True
            try:
                matches = rank_semantic_notes(parts[1], rows)
            except SemanticMemoryError:
                self._reply('البحث الدلالي المحلي غير متاح. استخدم /memory للبحث العادي. لم يُستخدم مزود سحابي.', persist=False)
                return True
            with self._lock:
                # Consent, session and note visibility can change during inference.
                if self.session_id != session_id or self._memory_rows() != rows:
                    return True
                self._reply('نتائج البحث الدلالي التقريبية:\n' + '\n'.join(
                    f"{row['id']}: {row['content']}" for row in matches)
                    if matches else 'لم أجد ملاحظات مطابقة دلالياً.', persist=False)
            return True
        search = re.fullmatch(r'/memory\s+(.+)', text.strip(), re.I)
        if search:
            from ..agent.memory_retrieval import rank_owner_notes

            matches = rank_owner_notes(search[1], self._memory_rows(), limit=20)
            self._reply('الملاحظات المطابقة:\n' + '\n'.join(f"{row['id']}: {row['content']}" for row in matches)
                        if matches else 'لا توجد ملاحظات مطابقة متاحة.', persist=False)
            return True
        forget = re.fullmatch(r'/(?:forget)\s+(\d+)', text.strip(), re.I)
        if forget:
            item = next ( (r for r in self._memory_rows() if r['id'] == int(forget.group(1))), None)
            if item:
                self.db.delete_memory_item(item['id'])
                self._reply('حذفت الملاحظة من الذاكرة.')
            else:
                self._reply('لم أجد ملاحظة بهذا الرقم في الذاكرة المتاحة.')
            return True
        correction = re.fullmatch(r'/correct_note\s+([0-9]{1,18})\s+(.+)', text.strip(), re.I | re.S)
        match = re.match(r'^(?:/remember\s+|تذكر(?:ي)?\s+(?:(?:أن|ان)\s+)?)(.+)$', text.strip(), re.I | re.S)
        if not match and not correction:
            return False
        session = self.db.get_session(self.session_id)
        if not getattr(self.settings, 'learning_enabled', False) or not session or not session.get('memory_enabled', 1) or session.get('is_private', 0):
            self._reply('الذاكرة معطلة لهذه المحادثة أو من إعدادات التعلم؛ لم أحفظ الملاحظة.')
            return True
        note = ' '.join((correction[2] if correction else match[1]).split())
        if len(note) > 300 or re.search(
            r'password|api.?key|token|secret|كلمة\s*(?:المرور|السر)|مفتاح\s*(?:api|الواجهة)'
            r'|\b(?:sk-|gsk_|gh[pousr]_|github_pat_)[A-Za-z0-9_-]{15,}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----'
            r'|https?://[^\s/]+:[^\s/]+@',
            note, re.I,
        ):
            self._reply('لم أحفظ الملاحظة؛ اجعلها أقل من 300 حرف ولا تضع فيها كلمات مرور أو مفاتيح.')
            return True
        if correction:
            identifier = int(correction[1])
            outcome = self.db.correct_owner_note(identifier, note, self.session_id)
            self._reply({'updated': f'حدّثت الملاحظة رقم {identifier}.',
                         'duplicate': 'هذا النص موجود كملاحظة أخرى. اختر تعديلها أو حذف التكرار.',
                         'missing': 'لم أجد ملاحظة متاحة بهذا الرقم.',
                         'blocked': 'تغيّرت خصوصية المحادثة أو إعدادات الذاكرة. لم أحفظ التعديل.',
                         'sensitive': 'لم أحفظ الملاحظة؛ احذف بيانات الدخول والمفاتيح منها.'}[outcome])
            return True
        identifier, created = self.db.remember_owner_note(note, self.session_id)
        if identifier is None:
            self._reply('تعذر حفظ الملاحظة. تحقق من إعدادات الذاكرة لهذه المحادثة، أو حرّر مساحة باستخدام /memory ثم /forget.')
        elif created:
            self._reply(f'حفظت الملاحظة رقم {identifier}.\nلعرض الذاكرة أرسل /memory ولحذفها أرسل /forget {identifier}.')
        else:
            self._reply(f'الملاحظة محفوظة مسبقاً برقم {identifier}.')
        return True

    def _record_desktop_failure(self, code):
        # Store only a fixed diagnostic code, never instructions, paths or
        # exception text. These records cannot authorize a future retry.
        session = self.db.get_session(self.session_id)
        if getattr(self.settings, 'learning_enabled', False) and session and session.get('memory_enabled', 1) and not session.get('is_private', 0):
            self.db.add_memory_item('desktop_failure', code, self.session_id)

    _SKILL_NAME = 'count_windows'
    _SKILL_VERSION = 2
    _INVENTORY_SKILL = 'inventory'
    _READ_PLAN_SKILL = 'read_plan'
    _READ_PLAN_TOOLS = {'windows': 'list_windows', 'apps': 'list_applications', 'active': 'observe_desktop'}
    _PROCEDURE_TOOLS = {**_READ_PLAN_TOOLS, 'tabs': 'list_browser_tabs', 'files': 'list_files'}
    _INVENTORY_STEPS = ('list_windows', 'list_applications')

    def _skill_versions(self):
        return {self._SKILL_NAME: self._SKILL_VERSION, self._INVENTORY_SKILL: 1, self._READ_PLAN_SKILL: 2}

    def _skills_enabled(self, session_id):
        session = self.db.get_session(session_id)
        return bool(getattr(self.settings, 'learning_enabled', False) and session
                    and session.get('memory_enabled') and not session.get('is_private'))

    def _procedure_record(self, session_id, name):
        return next((row for row in self.db.reviewed_procedures(session_id) if row['name'] == name), None)

    def _procedure_command(self, text):
        parts = text.casefold().split()
        action = parts[0]
        if action not in {'/procedures', '/save_procedure', '/run_procedure', '/forget_procedure'}:
            return False
        from ..agent.procedures import validate_procedure, validate_procedure_graph
        from .desktop_intent import INVENTORY_LABELS

        with self._lock:
            session_id = self.session_id
            if action == '/forget_procedure' and len(parts) == 2:
                self._invalidate()
                self._reply('حذفت الإجراء.' if self.db.delete_reviewed_procedure(session_id, parts[1]) else 'الإجراء غير موجود.')
                return True
            if not self._skills_enabled(session_id):
                self._reply('الإجراءات غير متاحة في هذه المحادثة أو أن التعلم معطل.', persist=False)
                return True
            if action == '/procedures' and len(parts) == 1:
                records = self.db.reviewed_procedures(session_id)
                self._reply('\n'.join(
                    f"{r['name']} v{r['version']} — {'خطة مترابطة' if r.get('definition_kind') == 'graph' else 'خطة مرتبة'} — نجاحات مؤكدة: {r['successful_runs']}"
                    for r in records
                ) or 'لا توجد إجراءات محفوظة. أرسل /save_procedure NAME windows apps أو استخدم صيغة الرسم المترابط.', persist=False)
                return True
            if action == '/save_procedure' and len(parts) >= 4:
                name = parts[1]
                try:
                    if all(token in self._PROCEDURE_TOOLS for token in parts[2:]):
                        definition_kind = 'sequence'
                        definition = validate_procedure(
                            name, tuple(self._PROCEDURE_TOOLS[token] for token in parts[2:])
                        )
                    else:
                        from .read_graph import parse_graph
                        definition_kind = 'graph'
                        definition = validate_procedure_graph(name, parse_graph(' '.join(parts[2:])))
                except (ValueError, TypeError):
                    self._reply(
                        'أرسل /save_procedure NAME windows apps tabs files، أو خطة مترابطة مثل '
                        '/save_procedure NAME a:windows b:tabs:a c:files:b. القراءة فقط، من 2 إلى 8 خطوات.',
                        persist=False,
                    )
                    return True
                current = self._procedure_record(session_id, name)
                revision = current['revision'] if current else None
                version = current['version'] + 1 if current else 1
                kind = 'save_procedure'
            elif action == '/run_procedure' and len(parts) == 2:
                name = parts[1]
                current = self._procedure_record(session_id, name)
                if not current:
                    self._reply('لا يوجد إجراء محفوظ بهذا الاسم.', persist=False)
                    return True
                if self._active_inventory_runs or self._active_file_action_runs or self._active_mixed_workflow_runs:
                    self._reply('هناك مهمة كمبيوتر قيد التنفيذ. انتظر انتهائها قبل تشغيل إجراء محفوظ.', persist=False)
                    return True
                definition_kind = current.get('definition_kind', 'sequence')
                definition = current.get('nodes') if definition_kind == 'graph' else current['steps']
                revision, version = current['revision'], current['version']
                kind = 'run_procedure'
                self.desktop.cancel.clear()
            else:
                self._reply(
                    'أرسل /procedures أو /save_procedure NAME windows apps أو '
                    '/save_procedure NAME a:windows b:tabs:a أو /run_procedure NAME أو /forget_procedure NAME.',
                    persist=False,
                )
                return True

            if definition_kind == 'graph':
                preview_lines = ['خطة قراءة مترابطة:']
                for node in definition:
                    line = f"{node.key}: {INVENTORY_LABELS[node.tool]}"
                    if node.dependencies:
                        line += ' بعد ' + '، '.join(node.dependencies)
                    preview_lines.append(line)
                if any(node.tool == 'list_browser_tabs' for node in definition):
                    preview_lines.append('قد تظهر نافذة المتصفح في المقدمة لقراءة عناوين التبويبات.')
                preview_lines.append('القراءة فقط: أسماء النوافذ والتبويبات والملفات وبياناتها الوصفية، دون قراءة محتوى الملفات. لا توجد كتابة أو نقر أو إرسال. هل توافق؟')
                preview = '\n'.join(preview_lines)
            else:
                preview = '، ثم '.join(INVENTORY_LABELS[step] for step in definition)
                preview += '. القراءة فقط، والموافقة مطلوبة لكل تشغيل. هل توافق؟'
            self._offer(
                kind, (session_id, name, revision, definition_kind, definition), name,
                f"{'حفظ' if kind == 'save_procedure' else 'تشغيل'} الإجراء {name} v{version}: {preview}",
            )
        return True

    def _execute_reviewed_procedure_graph(self, session_id, run_id, nodes, *, allowed):
        from .desktop_agent import _inventory_result
        from .read_graph import execute_graph
        from .desktop_intent import INVENTORY_LABELS

        def permitted():
            with self._lock:
                session = self.db.get_session(session_id)
                return bool(
                    not self._closed and self.session_id == session_id and session
                    and not session.get('is_private') and session.get('memory_enabled')
                    and self._skills_enabled(session_id)
                    and getattr(self.settings, 'remote_desktop_enabled', False)
                    and allowed() and not self.desktop.cancel.is_set()
                )

        def publish_step(ordinal, node):
            if permitted():
                self.publish(
                    f"خطوة {ordinal}: {INVENTORY_LABELS[node.tool]}",
                    progress={'state': 'working', 'step': ordinal},
                )

        state = 'unverified'
        result = 'تعذر التحقق من نتيجة الإجراء. راجع سجل المهمة.'
        try:
            state, result = execute_graph(
                nodes, lambda tool: _inventory_result(self.desktop, tool, self.files),
                publish_step,
                lambda ordinal, tool, status: self.db.checkpoint_desktop_step(run_id, ordinal, tool, status),
                permitted=permitted, cancelled=self.desktop.cancel.is_set,
            )
        except Exception:
            state, result = 'unverified', 'تعذر اعتماد الإجراء. راجع سجل المهمة.'
        finally:
            try:
                self.db.finish_desktop_run(run_id, state)
            finally:
                with self._lock:
                    self._active_inventory_runs.discard(run_id)
        return state, result

    def _approved_procedure(self, approval):
        session_id, name, revision, definition_kind, definition = approval.payload
        with self._lock:
            if self._closed or self.session_id != session_id or not self._skills_enabled(session_id):
                return
            if approval.kind == 'save_procedure':
                if definition_kind == 'graph':
                    saved = self.db.save_reviewed_graph_procedure(session_id, name, definition, revision)
                else:
                    saved = self.db.save_reviewed_procedure(session_id, name, definition, revision)
                self._reply('حُفظ الإجراء. أرسل /run_procedure ' + name if saved else 'تغيّر الإجراء أو تعذر حفظه. أعد المعاينة.')
                return

            def allowed():
                record = self._procedure_record(session_id, name)
                current = record.get('nodes') if record and record.get('definition_kind') == 'graph' else (record or {}).get('steps')
                return bool(
                    self._skills_enabled(session_id) and record is not None
                    and record['revision'] == revision
                    and record.get('definition_kind', 'sequence') == definition_kind
                    and current == definition
                    and getattr(self.settings, 'remote_desktop_enabled', False)
                )

            if not allowed():
                self._reply('تغيّر الإجراء المحفوظ أو إعدادات الوصول. أعد المعاينة.')
                return
            if self._active_inventory_runs or self._active_file_action_runs or self._active_mixed_workflow_runs:
                self._reply('هناك مهمة كمبيوتر قيد التنفيذ. لم أبدأ الإجراء المحفوظ.')
                return
            try:
                self.check_desktop()
            except Exception:
                self._reply('التحكم بسطح المكتب غير متاح.')
                return
            if self.desktop.cancel.is_set():
                return
            if definition_kind == 'graph':
                run_id = self.db.start_reviewed_graph_procedure_run(
                    session_id, name, revision, definition
                )
            else:
                run_id = self.db.start_reviewed_procedure_run(
                    session_id, name, revision, definition
                )
            if run_id is None:
                self._reply('تعذر إنشاء سجل الإجراء.')
                return
            self._active_inventory_runs.add(run_id)

        if definition_kind == 'graph':
            state, result = self._execute_reviewed_procedure_graph(
                session_id, run_id, definition, allowed=allowed
            )
        else:
            state, result = self._execute_logged_inventory(
                session_id, run_id, definition, allowed=allowed
            )
        with self._lock:
            if (self._closed or self.session_id != session_id or not allowed()
                    or not getattr(self.settings, 'remote_desktop_enabled', False)):
                return
            if state == 'done' and not self.desktop.cancel.is_set():
                self.db.record_reviewed_procedure_success(session_id, name, revision, run_id)
            self.publish(f'سجل الإجراء {run_id}\n{result}')

    def _skill_command(self, text):
        parts = text.casefold().split()
        action = parts[0]
        commands = {'/skills', '/save_skill', '/run_skill', '/forget_skill'}
        if action not in commands:
            return False
        session_id = self.session_id
        versions = self._skill_versions()
        name = parts[1] if len(parts) == 2 else None
        steps = ()
        if action == '/run_skill' and parts[1:2] == [self._READ_PLAN_SKILL]:
            steps = self._read_plan_steps(parts[2:])
            if not steps:
                self._reply('أرسل /run_skill read_plan ثم 2 إلى 8 خطوات من windows وapps وactive.')
                return True
            name = self._READ_PLAN_SKILL
        if action == '/forget_skill' and name in versions:
            self._invalidate()
            deleted = self.db.delete_reviewed_skill(session_id, name)
            self._reply('حذفت الإجراء المحفوظ.' if deleted else 'لا يوجد إجراء بهذا الاسم في هذه المحادثة.')
            return True
        if not self._skills_enabled(session_id):
            self._reply('الإجراءات المحفوظة غير متاحة في هذه المحادثة أو أن التعلم معطّل.')
            return True
        if action == '/skills' and len(parts) == 1:
            rows = self.db.reviewed_skills(session_id)
            lines = []
            for row in rows:
                line = f"{row['name']} v{row['version']} • مرات التحقق: {row['successful_runs']}"
                if row['last_window_count'] is not None:
                    line += f"\nآخر رصد محفوظ: {row['last_window_count']} نافذة • {row['last_verified_at']} UTC"
                elif row['last_verified_at'] is not None:
                    line += f"\nآخر تنفيذ متحقق: {row['last_verified_at']} UTC"
                lines.append(line)
            self._reply('\n'.join(lines) or 'لا توجد إجراءات محفوظة. للحفظ أرسل /save_skill count_windows أو /save_skill inventory.')
            return True
        if name not in versions or action not in {'/save_skill', '/run_skill'}:
            self._reply('أرسل /skills، أو /save_skill NAME أو /run_skill NAME أو /forget_skill NAME. '
                        'الأسماء المتاحة: count_windows وinventory وread_plan.')
            return True
        if action == '/run_skill' and not self._current_skill_saved(session_id, name):
            self._reply(f'احفظ الإصدار الحالي أولاً باستخدام /save_skill {name}.')
            return True
        kind = 'save_skill' if action == '/save_skill' else 'run_skill'
        payload = (session_id, name, versions[name])
        if name == self._READ_PLAN_SKILL:
            from .desktop_intent import INVENTORY_LABELS

            if steps:
                order = '، ثم '.join(INVENTORY_LABELS[tool] for tool in steps)
                description = f'ترتيب القراءة: {order}. هل توافق؟'
                payload += (steps,)
            else:
                description = ('يتيح ترتيب 2 إلى 8 قراءات للنوافذ أو اختصارات البرامج أو عدّ عناصر الواجهة النشطة دون أسمائها. '
                               'يُعرض ترتيب كل تشغيل للموافقة قبل القراءة. هل توافق؟')
        elif name == self._INVENTORY_SKILL:
            description = ('1. قراءة النوافذ المفتوحة.\n2. قراءة اختصارات قائمة ابدأ بعد نجاح الخطوة الأولى.\n'
                           'يعرض النتيجة ويحتفظ بحالة الخطوات في السجل. هل توافق؟')
        else:
            description = ('يعرض الإجراء العدد فقط ويحفظ آخر عدد مؤكد ووقت رصده في هذه المحادثة. هل توافق؟')
        with self._lock:
            if kind == 'run_skill':
                self.desktop.cancel.clear()
            verb = 'حفظ' if kind == 'save_skill' else 'تشغيل'
            self._offer(kind, payload, name,
                        f'{verb} الإجراء {name} v{versions[name]}.\n' + description)
        return True

    def _current_skill_saved(self, session_id, name):
        version = self._skill_versions()[name]
        return any(row['name'] == name and row['version'] == version for row in self.db.reviewed_skills(session_id))

    def _observed_window_count(self):
        self.check_desktop()
        result = self.desktop.list_windows(refresh_targets=False)
        if result.get('ok') is False or not isinstance(result.get('windows'), list):
            raise ValueError('Window inventory unavailable')
        return len(result['windows'])

    def _approved_skill(self, approval):
        session_id, name, version, *parameters = approval.payload
        if (self.session_id != session_id or version != self._skill_versions().get(name)
                or not self._skills_enabled(session_id)):
            self._reply('تغيّرت المحادثة أو إعدادات الذاكرة. أعد طلب الإجراء.')
            return
        if approval.kind == 'save_skill':
            self.db.save_reviewed_skill(session_id, name, version)
            if not self._current_skill_saved(session_id, name):
                self._reply('تعذر حفظ الإجراء لهذه المحادثة.')
                return
            example = f'/run_skill {name}'
            if name == self._READ_PLAN_SKILL:
                example += ' windows apps'
            self._reply(f'الإجراء محفوظ. لتشغيله أرسل {example} وراجع المعاينة.')
            return
        if not self._current_skill_saved(session_id, name):
            self._reply('الإجراء غير محفوظ أو يحتاج مراجعة الإصدار.')
            return
        if name in {self._INVENTORY_SKILL, self._READ_PLAN_SKILL}:
            steps = parameters[0] if parameters else self._INVENTORY_STEPS
            self._run_inventory_skill(session_id, name, version, steps)
            return
        with self._lock:
            generation = self._reply_generation
            if (self._closed or self.session_id != session_id or self.desktop.cancel.is_set()
                    or not self._skills_enabled(session_id)
                    or not getattr(self.settings, 'remote_desktop_enabled', False)):
                return
        try:
            count = self._observed_window_count()
        except Exception:
            with self._lock:
                if (not self._closed and self.session_id == session_id
                        and self._reply_generation == generation and self._skills_enabled(session_id)):
                    self._reply('تعذر حصر النوافذ. تحقق من اتصال Windows وإعدادات التحكم.')
            return
        with self._lock:
            if (self._closed or self.session_id != session_id or self._reply_generation != generation
                    or self.desktop.cancel.is_set() or not self._skills_enabled(session_id)
                    or not getattr(self.settings, 'remote_desktop_enabled', False)
                    or not self._current_skill_saved(session_id, name)):
                return
            self.db.record_reviewed_skill_success(session_id, name, version, window_count=count)
            self._reply(f'عدد نوافذ Windows المرصودة الآن: {count}.', session_id=session_id)

    def _run_inventory_skill(self, session_id, name, version, steps):
        with self._lock:
            if self._closed or self.session_id != session_id or not self._skills_enabled(session_id):
                return
            try:
                self.check_desktop()
            except Exception:
                self._reply('تعذر قراءة الجرد. تحقق من إعدادات التحكم على Windows.', session_id=session_id)
                return
            if self.desktop.cancel.is_set():
                self._reply('أُوقف الإجراء قبل القراءة.', session_id=session_id)
                return
            run_id = self.db.start_desktop_run(session_id, inventory=steps)
            if run_id is None:
                self._reply('تعذر إنشاء سجل الإجراء لهذه المحادثة.', session_id=session_id)
                return
            self._active_inventory_runs.add(run_id)
        state, result = self._execute_logged_inventory(
            session_id, run_id, steps, allowed=lambda: self._skills_enabled(session_id),
        )
        with self._lock:
            if (self._closed or self.session_id != session_id or not self._skills_enabled(session_id)
                    or not getattr(self.settings, 'remote_desktop_enabled', False)):
                return
            if state == 'done' and not self.desktop.cancel.is_set():
                self.db.record_reviewed_skill_success(session_id, name, version, completed_run_id=run_id)
            self.publish(f'سجل الجرد {run_id}\n{result}')

    def _recheck_desktop_step(self, run_id: int, ordinal: int) -> None:
        with self._lock:
            session_id = self.session_id
            generation = self._reply_generation
            run = self.db.get_desktop_run(session_id, run_id)
        step = next((step for step in run['steps'] if step['step'] == ordinal), None) if run else None
        if step is None:
            self._reply('الخطوة غير موجودة في سجل هذه المحادثة.')
            return
        if step['tool'] not in {'list_windows', 'list_applications', 'observe_desktop'}:
            self._reply('إعادة الفحص متاحة لحصر النوافذ أو اختصارات البرامج أو عدّ عناصر الواجهة النشطة. راجع سطح المكتب للتحقق من هذه الخطوة.')
            return
        try:
            self.check_desktop()
            if step['tool'] == 'list_windows':
                count = self._observed_window_count()
                observation = f'عدد النوافذ المرصودة الآن: {count}.'
            elif step['tool'] == 'observe_desktop':
                from .desktop_agent import _active_window_observation_count

                count = _active_window_observation_count(self.desktop)
                observation = f'عدد عناصر الواجهة المرصودة الآن: {count}. الرصد محدود.'
            else:
                listing = self.desktop.list_applications()
                rows = listing.get('applications')
                if listing.get('ok') is False or not isinstance(rows, list):
                    raise ValueError('Invalid application inventory')
                observation = f'عدد اختصارات البرامج في صفحة الفحص الآن: {len(rows)}.'
                if listing.get('truncated') or listing.get('next_offset') is not None:
                    observation += ' الفحص جزئي.'
            message = (f'حصر جديد للمهمة {run_id}، الخطوة {ordinal}. {observation} '
                       'حالة التنفيذ الأصلية محفوظة كما ظهرت في السجل.')
        except Exception:
            observation = None
            message = 'تعذر الحصر حاليًا. تحقق من اتصال الكمبيوتر وإعدادات التحكم.'
        with self._lock:
            if (self._reply_generation == generation and self.session_id == session_id
                    and self.db.get_desktop_run(session_id, run_id) is not None
                    and (observation is None or getattr(self.settings, 'remote_desktop_enabled', False))):
                self._reply(message, persist=False)

    def _inventory_remaining(self, session_id, run_id):
        from .desktop_intent import INVENTORY_LABELS, INVENTORY_MAX_STEPS

        if run_id in self._active_inventory_runs:
            return ()
        run = self.db.get_desktop_run(session_id, run_id)
        if (not run or run['kind'] != 'inventory' or run['continuation_id'] is not None
                or run['state'] not in {'running', 'stopped'}):
            return ()
        steps = run['steps']
        if not 1 <= len(steps) <= INVENTORY_MAX_STEPS:
            return ()
        if any(step['step'] != ordinal or step['tool'] not in INVENTORY_LABELS
               for ordinal, step in enumerate(steps, 1)):
            return ()
        first_unfinished = next((index for index, step in enumerate(steps)
                                 if step['state'] != 'returned'), len(steps))
        remaining = steps[first_unfinished:]
        if any(step['state'] not in {'planned', 'pending', 'skipped'} for step in remaining):
            return ()
        return tuple(step['tool'] for step in remaining)

    def _offer_inventory_resume(self, run_id):
        from .desktop_intent import INVENTORY_LABELS

        with self._lock:
            session_id = self.session_id
            remaining = self._inventory_remaining(session_id, run_id)
            if not remaining:
                self._reply('لا توجد خطوة قراءة قابلة للاستئناف في هذه المهمة.')
                return
            self.desktop.cancel.clear()
            self._offer('resume_inventory', (session_id, run_id, remaining), str(run_id),
                        f'استئناف المهمة {run_id} بالترتيب التالي: '
                        + '، ثم '.join(INVENTORY_LABELS[tool] for tool in remaining) + '. '
                        'تبقى الخطوات السابقة في السجل. هل توافق؟')

    def _read_plan_steps(self, names):
        from .desktop_intent import INVENTORY_MAX_STEPS

        if not 2 <= len(names) <= INVENTORY_MAX_STEPS or any(name not in self._READ_PLAN_TOOLS for name in names):
            return ()
        return tuple(self._READ_PLAN_TOOLS[name] for name in names)

    def _remaining_read_graph(self, session_id, run_id):
        from .read_graph import decode_graph, remaining_graph

        if run_id in self._active_inventory_runs:
            return ()
        run = self.db.get_desktop_run(session_id, run_id)
        if (not run or run['kind'] != 'read_graph' or run['continuation_id'] is not None
                or run['state'] not in {'running', 'stopped', 'failed'}):
            return ()
        try:
            return remaining_graph(decode_graph(run['graph_json']), run['steps'])
        except (ValueError, TypeError):
            return ()


    def _offer_file_action_resume(self, text):
        command, _, argument = text.partition(" ")
        if command.casefold() != "/resume_file_plan":
            return False
        if not re.fullmatch(r"[0-9]{1,18}", argument.strip()):
            self._reply("أرسل /resume_file_plan ثم رقم سجل خطة الملفات.")
            return True

        from .file_action_graph import preview_graph, remaining_file_action_graph

        source_id = int(argument.strip())
        with self._lock:
            session_id = self.session_id
            if source_id in self._active_file_action_runs:
                self._reply("خطة الملفات ما زالت قيد التنفيذ. انتظر نتيجتها قبل طلب الاستئناف.")
                return True
            run = self.db.get_desktop_run(session_id, source_id)
            if (not run or run["kind"] != "file_action_graph"
                    or run["continuation_id"] is not None
                    or run["state"] not in {"running", "stopped", "failed", "unverified"}):
                self._reply("لا توجد خطة ملفات قابلة للاستئناف بهذا الرقم.")
                return True
            unresolved = self.db.unresolved_desktop_mutation(session_id)
            if unresolved:
                self._reply(
                    f"هناك كتابة غير محسومة في السجل {unresolved['run_id']}، "
                    f"الخطوة {unresolved['step']}. افحص النتيجة ثم استخدم "
                    f"/resolve_action {unresolved['run_id']} {unresolved['step']} completed أو not_done."
                )
                return True
            saved = self.db.get_file_action_graph_resume(session_id, source_id)
            if not saved:
                self._reply(
                    "لا تتوفر نسخة استئناف مشفّرة لهذه الخطة. يلزم تفعيل ذاكرة المحادثة "
                    "وفتح قفل الأمان عند إنشاء الخطة؛ لم أعد تنفيذ أي خطوة."
                )
                return True
            try:
                remaining = remaining_file_action_graph(
                    saved["nodes"], saved["steps"], self.files, saved["evidence"]
                )
                if not remaining:
                    self._reply("كل خطوات الخطة مسجلة كمكتملة ولا توجد عمليات متبقية لإعادة تنفيذها.")
                    return True
                preview = preview_graph(remaining, self.files)
            except Exception as exc:
                self.activity("desktop_file_action_resume_rejected", type(exc).__name__)
                self._reply(
                    "لم أستأنف الخطة لأن التحقق من مخرجات الخطوات السابقة أو من مساراتها لم ينجح. "
                    "افحص الملفات وأنشئ خطة جديدة بعد مراجعة النتيجة."
                )
                return True

            session = self.db.get_session(session_id)
            if (not session or session.get("is_private")
                    or not getattr(self.settings, "remote_ai_enabled", False)
                    or not getattr(self.settings, "remote_desktop_enabled", False)):
                self._reply("فعّل مساعد الكمبيوتر والتحكم، وتأكد أن المحادثة ليست خاصة.")
                return True
            if self._active_file_action_runs:
                self._reply("هناك خطة ملفات أخرى قيد التنفيذ. لم أبدأ هذه المتابعة.")
                return True
            signature = json.dumps(
                {"source_run_id": source_id,
                 "nodes": [{"key": node.key, "tool": node.tool, "arguments": node.arguments,
                            "dependencies": list(node.dependencies)} for node in remaining]},
                ensure_ascii=False, sort_keys=True,
            )
            self.desktop.cancel.clear()
            self._offer(
                "run_file_action_graph", (session_id, remaining, source_id), signature,
                f"معاينة استئناف خطة الملفات {source_id} — ستُنفذ الخطوات المتبقية فقط:\n"
                + preview + "\nهل توافق؟",
            )
        return True

    def _offer_read_graph(self, text):
        from .read_graph import parse_graph
        from .desktop_intent import INVENTORY_LABELS
