"""Opt-in DeepL API Free adapter for a trusted, local user interface.

Only an independently reviewed offer is accepted. No model-facing action, paid
endpoint, implicit language detection or retry is provided.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
import tempfile
from uuid import uuid4
from http.client import HTTPSConnection, HTTPException
import json
import re
import sqlite3
from threading import Lock

from ..security.manager import SecurityError
from .registry import CapabilityInterface, CapabilityRegistry, PrivacyImpact, evaluate_zero_cost
from .routing import QuotaSnapshot, ReviewedOffer, RouteRequest
from .source_routing import SourceCheckedRouter
from .source_validation import validate_provider_provenance


_HOST = 'api-free.deepl.com'
_PUBLIC_HOSTS = {'deepl.com', 'www.deepl.com', 'developers.deepl.com'}
_MAX_RESPONSE = 65536
_FREE_KEY = re.compile(r'[A-Za-z0-9_-]{16,128}:fx')
_PAIRS = {('EN', 'AR'), ('AR', 'EN-US'), ('AR', 'EN-GB')}


def translation_secret_name(grant_id: str) -> str:
    """A dedicated vault slot for the account allowance reviewed by the owner."""
    if type(grant_id) is not str or not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,63}', grant_id):
        raise ValueError('Invalid grant')
    return 'deepl-free.' + sha256(grant_id.encode()).hexdigest()[:48]


@dataclass(frozen=True)
class TranslationReview:
    session_id: int
    request_id: str
    text: str = field(repr=False)
    source: str
    target: str
    characters: int
    terms_url: str
    privacy_url: str
    pricing_url: str
    destination: str = _HOST


@dataclass(frozen=True)
class TranslationResult:
    state: str
    text: str | None = field(default=None, repr=False)
    characters: int | None = None
    sha256: str | None = None


def _unique(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError('Duplicate response field')
    return obj


def _validate_text(text, limit):
    if (type(text) is not str or not text.strip() or len(text) > limit
            or any(ord(c) < 32 and c not in '\r\n\t' for c in text)):
        raise ValueError('Invalid text')
    return text.encode('utf-8')


def save_translation(result: TranslationResult, directory: Path, *, current) -> Path:
    """Publish verified UTF-8 bytes only on explicit local export."""
    if result.state != 'received' or current() is not True:
        raise ValueError('Translation unavailable')
    data = _validate_text(result.text, 20000)
    if sha256(data).hexdigest() != result.sha256:
        raise ValueError('Translation digest mismatch')
    folder = directory.resolve(strict=True)
    destination = folder / f'translation-{uuid4().hex}.txt'
    stream = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            stream.seek(0)
            if stream.read(len(data) + 1) != data:
                raise OSError('Translation verification failed')
        if current() is not True:
            raise ValueError('Session changed')
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def _exchange(secret, body, current):
    """One fixed-origin HTTPS exchange. No cookies, redirects, proxies or retries."""
    conn = HTTPSConnection(_HOST, timeout=10)
    try:
        conn.set_debuglevel(0)
        headers = {'Authorization': 'DeepL-Auth-Key ' + secret, 'Accept': 'application/json',
                   'Accept-Encoding': 'identity'}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        conn.connect()
        if not current():
            raise ValueError('Consent expired')
        if body is None:
            conn.request('GET', '/v2/usage', headers=headers)
        else:
            conn.request('POST', '/v2/translate', body=body, headers=headers)
        with conn.getresponse() as response:
            if (response.status != 200
                    or response.getheader('Content-Type', '').split(';')[0].strip().lower() != 'application/json'
                    or response.getheader('Content-Encoding', 'identity').lower() != 'identity'):
                raise ValueError('Unexpected response')
            data = response.read(_MAX_RESPONSE + 1)
            if not data or len(data) > _MAX_RESPONSE:
                raise ValueError('Invalid response size')
            obj = json.loads(data.decode('utf-8'), object_pairs_hook=_unique)
            if type(obj) is not dict:
                raise ValueError('Unexpected response shape')
            return obj
    finally:
        conn.close()


def _approved_offer(review, now):
    if type(review) is not ReviewedOffer:
        raise ValueError('Reviewed offer required')
    offer = review.provider
    registry = CapabilityRegistry((offer,))
    publisher = review.publisher
    if (offer.provider_id != 'deepl-free' or offer.capability_id != 'translation'
            or publisher.publisher_id != 'deepl' or offer.interface is not CapabilityInterface.API
            or offer.privacy_impact is not PrivacyImpact.PROVIDER_PROCESSING
            or not offer.account_required or not offer.quota_limited
            or not offer.terms_url or not offer.privacy_url or offer.cost.grant is None
            or offer.cost.grant.unit != 'characters'
            or not evaluate_zero_cost(offer, now=now).eligible
            or not set(publisher.official_domains + publisher.terms_domains) <= _PUBLIC_HOSTS):
        raise ValueError('Not a reviewed translation offer')
    validate_provider_provenance(offer, publisher, review.sources, now=now)
    return registry


class DeepLFreeTranslator:
    """Reuse per profile. Controller supplies a stable request ID and local approval."""

    def __init__(self, db, review: ReviewedOffer, *, clock=None, fetcher=None):
        self._db = db
        self._review = review
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._registry = _approved_offer(review, self._clock())
        self._lock = Lock()
        self._router = SourceCheckedRouter(fetcher=fetcher, clock=self._clock, quota_reader=self._usage)
        self._current = None
        self._credential_digest = None

    def _slot(self):
        return translation_secret_name(self._review.provider.cost.grant.grant_id)

    def needs_credential(self):
        """Check the reviewed grant only. Never return a key to the view."""
        return self._db._memory_security.load_secret(self._slot()) is None

    def provision(self, value, *, session_id, security, generation, confirmed):
        """Local, create-only setup. No public page or provider request."""
        if (confirmed is not True or type(value) is not str or not _FREE_KEY.fullmatch(value)
                or type(session_id) is not int or not 0 < session_id < 2**63
                or not self._lock.acquire(blocking=False)):
            return False
        try:
            db = self._db
            with db._lock, db._connect() as con:
                if (security is None or security is not db._memory_security or not security.unlocked
                        or security.unlock_generation != generation or db._encrypted_store is None
                        or db._owner_note_policy(con) != (True, True)
                        or not con.execute('SELECT 1 FROM sessions WHERE id=? AND is_private=0 AND memory_enabled=1',
                                           (session_id,)).fetchone()):
                    return False
                _approved_offer(self._review, self._clock())
                security.save_secret(self._slot(), value, overwrite=False)
                return True
        except (SecurityError, sqlite3.Error, ValueError, OSError):
            return False
        finally:
            self._lock.release()

    def _secret(self):
        secret = self._db._memory_security.load_secret(self._slot(), required=True)
        if type(secret) is not str or not _FREE_KEY.fullmatch(secret):
            raise ValueError('Free credential required')
        return secret

    def _usage(self, offer):
        if offer != self._review.provider or not self._current():
            raise ValueError('Review expired')
        secret = self._secret()
        if sha256(secret.encode()).digest() != self._credential_digest:
            raise ValueError('Credential changed')
        observed_at = self._clock()
        obj = _exchange(secret, None, self._current)
        count, limit = obj.get('character_count'), obj.get('character_limit')
        if (type(count) is not int or type(limit) is not int or not 0 <= count <= limit < 2**63
                or any(k.startswith('api_key_character_') for k in obj)):
            raise ValueError('Invalid free allowance')
        grant = offer.cost.grant
        return QuotaSnapshot(offer.provider_id, offer.capability_id, grant.grant_id,
                             grant.unit, limit - count, observed_at)

    def preview(self, *, session_id, request_id, text, source, target):
        """Return the exact immutable disclosure to display before submission."""
        _validate_text(text, 5000)
        if (type(session_id) is not int or not 0 < session_id < 2**63
                or type(request_id) is not str or not re.fullmatch(r'[a-zA-Z0-9._-]{1,128}', request_id)
                or type(source) is not str or type(target) is not str or (source, target) not in _PAIRS):
            raise ValueError('Invalid translation request')
        offer = self._review.provider
        return TranslationReview(session_id, request_id, text, source, target, len(text),
                                 offer.terms_url, offer.privacy_url, offer.cost.source_url)

    def translate(self, *, session_id, request_id, text, source, target, confirm, is_current):
        """Confirm the exact disclosure. Treat post-reservation failure as uncertain."""
        if not self._lock.acquire(blocking=False):
            return TranslationResult('busy')
        reserved = False
        try:
            prompt = self.preview(session_id=session_id, request_id=request_id, text=text,
                                  source=source, target=target)
            if not callable(confirm) or not callable(is_current):
                return TranslationResult('invalid')
            db = self._db
            security = db._memory_security
            if security is None or not security.unlocked or db._encrypted_store is None:
                return TranslationResult('denied')
            generation = security.unlock_generation
            offer = self._review.provider

            def current():
                if (is_current() is not True or db._memory_security is not security or not security.unlocked
                        or security.unlock_generation != generation
                        or not evaluate_zero_cost(offer, now=self._clock()).eligible):
                    return False
                if (self._credential_digest is not None
                        and sha256(self._secret().encode()).digest() != self._credential_digest):
                    return False
                with db._lock, db._connect() as con:
                    return (db._owner_note_policy(con) == (True, True)
                            and con.execute('SELECT 1 FROM sessions WHERE id=? AND is_private=0 AND memory_enabled=1',
                                            (session_id,)).fetchone() is not None)

            if not current() or confirm(prompt) is not True or not current():
                return TranslationResult('denied')
            self._credential_digest = sha256(self._secret().encode()).digest()
            self._current = current
            request = RouteRequest('translation', 'text/plain', 'text/plain', self._review.memory_mib,
                                   len(text), 'characters', (offer.provider_id,))
            result = self._router.select(db, self._registry, request, (self._review,), request_id=request_id,
                                         authorized=lambda candidate: candidate == offer and current())
            if result.route is None:
                return TranslationResult(result.skipped[-1][1] if result.skipped else 'unavailable')
            reserved = True
            secret = self._secret()
            if (result.route.provider_id != offer.provider_id or not current()
                    or sha256(secret.encode()).digest() != self._credential_digest):
                return TranslationResult('cancelled')
            body = json.dumps({'text': [text], 'source_lang': source, 'target_lang': target,
                               'show_billed_characters': True}, ensure_ascii=False).encode('utf-8')
            obj = _exchange(secret, body, current)
            items = obj.get('translations')
            if type(items) is not list or len(items) != 1 or type(items[0]) is not dict:
                return TranslationResult('unverified')
            item = items[0]
            translated = item.get('text')
            output = _validate_text(translated, 20000)
            billed = item.get('billed_characters')
            if (item.get('detected_source_language') != source or type(billed) is not int
                    or billed != len(text) or secret in translated or not current()):
                return TranslationResult('unverified')
            return TranslationResult('received', translated, billed, sha256(output).hexdigest())
        except (ValueError, TypeError, RecursionError, OSError, HTTPException, SecurityError, sqlite3.Error):
            return TranslationResult('unverified' if reserved else 'unavailable')
        finally:
            self._current = None
            self._credential_digest = None
            self._lock.release()
