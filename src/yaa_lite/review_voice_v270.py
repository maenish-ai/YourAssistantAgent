"""v2.7: explicit local approval UI and optional Arabic female voice comparison.

No general command execution, phone API, credential upload or payment path is added.
An explicit reviewed approval is required for each mutating agent tool. The
desktop button and the authenticated mobile callback share the same boundary.
"""
from __future__ import annotations

import hashlib
import json
import queue
import re
import threading
import time
from datetime import datetime, timezone
from tkinter import ttk, messagebox

from .voice.provider_v270 import (
    get_voice_preference, set_voice_preference, speak_with_provider,
    PUBLIC_PREVIEW_TEXT, redact_sensitive_text,
)

_ALLOWED_MUTATIONS = frozenset({
    'approve_facebook_campaign', 'run_facebook_rule_now',
})
_READ_ONLY_TOOLS = frozenset({
    'app_status', 'facebook_status', 'verify_facebook_connection', 'open_facebook_login', 'open_facebook_publishing_login',
    'discover_facebook_groups', 'search_facebook_groups',
    'search_facebook_pages', 'read_facebook_posts',
    'list_tasks', 'backup_status', 'count_facebook_groups',
})
_APPROVAL_TTL_SECONDS = 15 * 60
_CLICK_TTL_SECONDS = 45
_CONFIRM = re.compile(r'^\s*(?:نعم|موافق|اعتمد|اكد|أكد|تمام|yes|approve|confirm)\s*[.!؟]?\s*$', re.I)
_LOCAL_APPROVAL = threading.local()
_INSTALLED = False


def pending_signature(pending: dict | None) -> str:
    if not pending:
        return ''
    payload = {
        'tool_name': str(pending.get('tool_name') or ''),
        'arguments': pending.get('arguments') or {},
        'summary': str(pending.get('summary') or ''),
        'created_at': str(pending.get('created_at') or ''),
    }
    data = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str)
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def pending_is_fresh(pending: dict | None, now: datetime | None = None) -> bool:
    if not pending or pending.get('tool_name') not in _ALLOWED_MUTATIONS:
        return False
    try:
        raw = str(pending.get('created_at') or '')
        created = datetime.fromisoformat(raw.replace('Z', '+00:00'))
        if created.tzinfo is None:
            # SQLite CURRENT_TIMESTAMP is UTC.
            created = created.replace(tzinfo=timezone.utc)
        moment = now or datetime.now(timezone.utc)
        seconds = (moment - created).total_seconds()
        return 0 <= seconds <= _APPROVAL_TTL_SECONDS
    except (ValueError, TypeError):
        return False


def pending_branch_review_text(pending: dict | None, *, local: bool = True, local_ready: bool = False) -> str:
    """Render a validated branch draft without granting execution authority.

    The plan is closed, bounded and contains no free-text tool arguments.
    Never show the correlation token, unlock generation, or stored summary.
    This is a disabled review surface until goal-bound dispatch is integrated.
    """
    from .agent.read_branch_plan import branch_plan_sha256, normalize_branch_plan
    from .agent.task_contract import GoalContract, branch_goal_sha256
    import unicodedata

    if not pending or pending.get('tool_name') != 'approve_app_read_branch':
        return ''
    try:
        args = pending.get('arguments')
        if type(args) is not dict:
            return ''
        plan = args['plan']
        steps = normalize_branch_plan(plan)
        digest = branch_plan_sha256(plan)
        if digest != args.get('plan_sha256') or not any('when' in step or 'join' in step for step in steps):
            return ''
        goal_review = ''
        if 'goal' in args or 'goal_sha256' in args:
            raw = args.get('goal')
            if (type(raw) is not dict or set(raw) != {'goal_id', 'outcome', 'success_criteria', 'constraints', 'privacy_scope'}
                    or type(raw['success_criteria']) is not list or type(raw['constraints']) is not list):
                return ''
            goal = GoalContract(raw['goal_id'], raw['outcome'], tuple(raw['success_criteria']),
                                tuple(raw['constraints']), raw['privacy_scope'])
            goal_digest = branch_goal_sha256(plan, goal)
            if goal_digest != args.get('goal_sha256'):
                return ''
            # Do not send free-text goal contents into the remote relay/event stream.
            if not local:
                return 'Conditional read preview — execution disabled / راجع الهدف محليًا على الكمبيوتر؛ التنفيذ غير مفعّل'
            rendered = json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
            # Escape format controls (including bidi overrides) to prevent a goal
            # string from impersonating the surrounding trusted review labels.
            rendered = ''.join(json.dumps(c, ensure_ascii=True)[1:-1] if unicodedata.category(c) in {'Cf', 'Zl', 'Zp'} else c for c in rendered)
            goal_review = 'Goal SHA-256: ' + goal_digest + '\nGoal (data): ' + rendered + '\n'
        heading = ('Conditional read preview — local read only / قراءة محلية فقط'
                   if local and local_ready and goal_review else
                   'Conditional read preview — execution disabled / معاينة فقط؛ التنفيذ غير مفعّل')
        return (heading + '\n'
                + 'SHA-256: ' + digest + '\n' + goal_review
                + '\n'.join(json.dumps(step, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                            for step in steps))
    except (KeyError, TypeError, ValueError):
        return ''


def permitted_mutation(tool_name: str, arguments: dict | None = None) -> bool:
    """Never let model-controlled tool arguments grant their own permission."""
    if tool_name in _READ_ONLY_TOOLS:
        return True
    # Deny by default: newly introduced or unknown tools have no execution
    # rights until explicitly classified and reviewed in this boundary.
    approval = getattr(_LOCAL_APPROVAL, 'details', None)
    if not approval or tool_name not in _ALLOWED_MUTATIONS:
        return False
    return (approval['tool'] == tool_name
            and approval['arguments'] == json.dumps(arguments or {}, sort_keys=True,
                                                     ensure_ascii=False, separators=(',', ':'), default=str)
            and time.monotonic() <= approval['deadline'])


def execute_reviewed_action(controller, session_id: int, signature: str):
    """Execute one exact preview after its transport verified an approval click.

    The mobile service supplies this signature from a single-use, expiring
    callback. Plain messages and model arguments never call this entrypoint.
    """
    from .agent.tools import ToolExecution
    pending = controller.db.get_pending_action(session_id)
    if not pending_is_fresh(pending) or not signature or pending_signature(pending) != signature:
        return ToolExecution(False, 'انتهت المعاينة أو تغيّرت. جهّز العملية وراجعها من جديد.')
    controller.db.clear_pending_action(session_id)
    controller._v270_authorization = None
    _LOCAL_APPROVAL.details = {
        'tool': pending['tool_name'],
        'arguments': json.dumps(pending.get('arguments') or {}, sort_keys=True,
                                ensure_ascii=False, separators=(',', ':'), default=str),
        'deadline': time.monotonic() + _CLICK_TTL_SECONDS,
    }
    try:
        return controller.tools.execute(pending['tool_name'], pending.get('arguments') or {})
    finally:
        _LOCAL_APPROVAL.details = None


def execute_reviewed_local_branch(controller, session_id: int, signature: str, *, is_current):
    """Trusted desktop-only controller boundary; not a model or mobile tool.

    Accept only the reviewed signature. Dispatch exact local read implementations,
    not the general registry wrapper (which can perform a live Facebook check or
    turn an exception into a rejected result). No raw output leaves the runner.
    The caller must verify a real local click and supply its cancellation guard.
    """
    from .agent.orchestrator import SmartAgentController
    from .agent.read_branch_runner import BranchRunResult, run_reviewed_branch
    from .agent.tools import (AppStatusTool, BackupStatusTool, FacebookStatusTool,
                              ListTasksTool, ToolExecution, ToolRegistry)

    if (type(controller) is not SmartAgentController or type(controller.tools) is not ToolRegistry
            or not callable(is_current)):
        return BranchRunResult('not_approved')
    registry = controller.tools
    if getattr(registry, '_yaa_db', None) is not controller.db:
        return BranchRunResult('not_approved')
    allowed = {'app_status': AppStatusTool, 'facebook_status': FacebookStatusTool,
               'list_tasks': ListTasksTool, 'backup_status': BackupStatusTool}

    def execute(name, arguments):
        expected = allowed.get(name)
        if expected is None or type(arguments) is not dict or arguments:
            raise ValueError('Not an approved local read')
        tool = registry.tools.get(name)
        if type(tool) is not expected:
            raise ValueError('Unexpected local read implementation')
        if name == 'app_status':
            result = tool._summary(strict=True)
        else:
            result = tool.forward()
        if type(result) is not str:
            raise ValueError('Invalid local read result')
        # The branch predicates are outcome-only, not result-text predicates.
        # Never retain private result content in the approval or receipt path.
        return ToolExecution(True, '')

    return run_reviewed_branch(controller.db, session_id=session_id,
                               expected_signature=signature, execute=execute, is_current=is_current)


def verified_local_branch_display_state(db, session_id, pending, result, generation):
    """Recheck terminal evidence at display time, not only worker completion.

    The pending snapshot is the exact reviewed local row captured before claim.
    Only a previously authenticated terminal result can be displayed as such.
    Neither raw tool output nor a generic SQL state is used as evidence.
    """
    from .agent.read_branch_runner import BranchRunResult
    from .agent.task_contract import GoalContract
    from .storage.branch_receipt_store import read_branch_finalization

    if type(result) is not BranchRunResult:
        return 'unverified'
    if result.state not in {'done', 'failed'}:
        return result.state
    security = db._memory_security
    if security is None or not security.unlocked or security.unlock_generation != generation:
        return 'unverified'
    try:
        args = pending['arguments']
        raw = args['goal']
        goal = GoalContract(raw['goal_id'], raw['outcome'], tuple(raw['success_criteria']),
                            tuple(raw['constraints']), raw['privacy_scope'])
        verified = read_branch_finalization(db, args['plan'], session_id=session_id, run_id=result.run_id,
            approved_sha256=args['plan_sha256'], goal=goal, approved_goal_sha256=args['goal_sha256'])
        if (verified == (result.state, result.evidence) and security.unlocked
                and security.unlock_generation == generation):
            return result.state
    except Exception:
        # The status surface must fail closed if the evidence cannot be read.
        pass
    return 'unverified'


def install_execution_boundary():
    from .agent.tools import ToolExecution, ToolRegistry
    from .agent.orchestrator import AgentResponse, SmartAgentController
    if getattr(ToolRegistry, '_yaa_v270_mutation_guard', False):
        return

    old_execute = ToolRegistry.execute
    def execute(self, name, arguments=None):
        if not permitted_mutation(name, arguments):
            return ToolExecution(False, 'BLOCKED: هذا إجراء حساس يحتاج موافقة صريحة من زر «موافق» على تفاصيل هذه العملية.')
        from .agent.read_branch_runner import _SLOT
        if not _SLOT.acquire(blocking=False):
            return ToolExecution(False, 'BUSY: another reviewed operation is active.')
        try:
            return old_execute(self, name, arguments)
        finally:
            _SLOT.release()
    ToolRegistry.execute = execute
    ToolRegistry._yaa_v270_mutation_guard = True

    old_handle = SmartAgentController.handle
    def handle(self, profile, history, user_text, session_id, max_tokens, timeout, status=None):
        text = str(user_text or '').strip()
        if not _CONFIRM.fullmatch(text):
            self._v270_authorization = None
            return old_handle(self, profile, history, user_text, session_id, max_tokens, timeout, status=status)
        pending = self.db.get_pending_action(session_id)
        if not pending:
            return old_handle(self, profile, history, user_text, session_id, max_tokens, timeout, status=status)
        if not pending_is_fresh(pending):
            self.db.clear_pending_action(session_id)
            return AgentResponse('انتهت صلاحية طلب الموافقة. اطلب تجهيز العملية من جديد قبل التنفيذ.', used_tools=False)
        authorization = getattr(self, '_v270_authorization', None)
        # In-memory authorization is produced only by clicking the local button.
        self._v270_authorization = None  # single use
        if not authorization or authorization[0] != pending_signature(pending) or time.monotonic() > authorization[1]:
            return AgentResponse('لأمان حساباتك، لازم تضغط زر «موافق» الظاهر مع تفاصيل العملية. كلمة «نعم» وحدها لا تنفّذها.', used_tools=False)
        _LOCAL_APPROVAL.details = {
            'tool': pending['tool_name'],
            'arguments': json.dumps(pending.get('arguments') or {}, sort_keys=True,
                                    ensure_ascii=False, separators=(',', ':'), default=str),
            'deadline': time.monotonic() + _CLICK_TTL_SECONDS,
        }
        try:
            return old_handle(self, profile, history, user_text, session_id, max_tokens, timeout, status=status)
        finally:
            _LOCAL_APPROVAL.details = None
    SmartAgentController.handle = handle
    SmartAgentController._yaa_v270_local_approvals = True


def install_voice_and_approval_ui():
    from .ui.chat_window import ChatWindow
    from .voice.cloud_service import CloudVoiceService
    if getattr(ChatWindow, '_yaa_v270_voice_review', False):
        return

    old_speak = CloudVoiceService.speak
    def speak(self, text):
        safe_text = redact_sensitive_text(str(text or ''))
        if get_voice_preference() == 'sana':
            return speak_with_provider('sana', safe_text, self.cancel_event)
        return old_speak(self, safe_text)
    CloudVoiceService.speak = speak

    old_build = ChatWindow._build
    old_poll = ChatWindow._poll_results
    old_destroy = ChatWindow.destroy
    old_cancel = ChatWindow._v260_cancel

    def _build(self):
        old_build(self)
        self._v270_voice_events = queue.Queue()
        self._v270_preview_service = None
        self._v270_preview_cancel = None
        self._v270_preview_serial = 0
        self._v270_last_review = ''
        self._v270_review_frame = ttk.Frame(self, padding=(16, 8))
        self._v270_review_title = ttk.Label(self._v270_review_frame, text='🔐 هذه العملية تنتظر موافقتك',
                                            style='CardTitle.TLabel')
        self._v270_review_title.pack(anchor='w')
        self._v270_review_text = ttk.Label(self._v270_review_frame, text='', wraplength=770, justify='right')
        self._v270_review_text.pack(fill='x', pady=5)
        actions = ttk.Frame(self._v270_review_frame)
        actions.pack(fill='x', pady=3)
        self._v270_approve_button = ttk.Button(actions, text='✅ موافق — نفّذ العملية المعروضة',
                                                command=self._v270_approve)
        self._v270_approve_button.pack(side='right', padx=4)
        ttk.Button(actions, text='✖ إلغاء', command=self._v270_reject).pack(side='right', padx=4)
        self._v270_review_frame.grid(row=4, column=0, sticky='ew', padx=16, pady=4)
        self._v270_review_frame.grid_remove()

        composer = self.input.master
        choice = ttk.Frame(composer)
        choice.grid(row=4, column=0, columnspan=5, sticky='ew', padx=8, pady=(0, 7))
        ttk.Label(choice, text='صوت المساعدة:').pack(side='left', padx=(0, 5))
        self._v270_voice_selection = __import__('tkinter').StringVar(value=get_voice_preference())
        ttk.Radiobutton(choice, text='Noura (Groq)', value='noura',
                        variable=self._v270_voice_selection, command=self._v270_select_voice).pack(side='left', padx=4)
        ttk.Radiobutton(choice, text='Sana (تجريبي)', value='sana',
                        variable=self._v270_voice_selection, command=self._v270_select_voice).pack(side='left', padx=4)
        ttk.Button(choice, text='🔊 جرّب الصوت', command=self._v270_preview).pack(side='right')

    def _v270_select_voice(self):
        choice = self._v270_voice_selection.get()
        if choice == 'sana' and not messagebox.askyesno(
                'Sana — خدمة خارجية تجريبية',
                'هذا الصوت يستخدم edge-tts غير الرسمي. النصوص المنطوقة تُرسل إلى Microsoft، وليس إلى Groq فقط.\n\n'
                'هل توافق على ذلك؟ لا ترسل محتوى سريًا عبر هذا الصوت.', parent=self):
            self._v270_voice_selection.set('noura')
            set_voice_preference('noura')
            return
        try:
            set_voice_preference(choice)
            if choice == 'sana':
                self.status.config(text='Sana عبر خدمة Microsoft غير الرسمية؛ لا ترسل معلومات سرية للصوت.')
            else:
                self.status.config(text='اخترت Noura عبر GroqCloud.')
        except Exception as exc:
            self.status.config(text=f'تعذر حفظ الصوت: {type(exc).__name__}')

    def _v270_preview(self):
        provider = self._v270_voice_selection.get()
        try:
            set_voice_preference(provider)
        except Exception as exc:
            self.status.config(text=f'خطأ بالإعدادات: {exc}')
            return
        old_cancel = getattr(self, '_v270_preview_cancel', None)
        if old_cancel:
            old_cancel.set()
        cancel = threading.Event()
        self._v270_preview_cancel = cancel
        self._v270_preview_serial += 1
        serial = self._v270_preview_serial
        self.status.config(text=f'جاري تجربة {provider}…')
        def work():
            try:
                if provider == 'noura':
                    service = CloudVoiceService(self.settings)
                    self._v270_preview_service = service
                    # Use the explicit Groq voice, independent of selected-provider patch.
                    if not service._speak_cloud_arabic(PUBLIC_PREVIEW_TEXT):
                        raise RuntimeError('Groq Noura unavailable (network/free tier).')
                else:
                    speak_with_provider('sana', PUBLIC_PREVIEW_TEXT, cancel)
                message = f'✅ تشغيل {provider} نجح على جهازك.'
            except Exception as exc:
                message = f'تعذر تجربة {provider}: {type(exc).__name__}: {str(exc)[:110]}'
            if not cancel.is_set():
                self._v270_voice_events.put((serial, message))
        threading.Thread(target=work, daemon=True, name=f'yaa-v270-preview-{serial}').start()

    def _v270_approve(self):
        pending = self.db.get_pending_action(self.session_id)
        if self.busy or not pending or not pending_is_fresh(pending):
            self.status.config(text='الموافقة غير صالحة أو العملية قيد التنفيذ. اطلب تجهيز العملية مجددًا.')
            return
        if pending_signature(pending) != self._v270_last_review:
            self.status.config(text='تفاصيل الطلب تغيّرت؛ راجع العملية الجديدة قبل الموافقة.')
            return
        self.controller._v270_authorization = (self._v270_last_review,
                                                time.monotonic() + _CLICK_TTL_SECONDS)
        self.prefill_and_send('نعم')

    def _v270_reject(self):
        if self.busy:
            return
        self.controller._v270_authorization = None
        if getattr(self, '_v270_branch_review_session', None) is not None:
            from .storage.branch_receipt_store import cancel_reviewed_branch_preview
            cancelled = (self.session_id == self._v270_branch_review_session and
                         cancel_reviewed_branch_preview(self.db, session_id=self.session_id,
                                                        expected_signature=self._v270_last_review))
            self.status.config(text='ألغيت المعاينة.' if cancelled else 'تغيّرت المعاينة؛ راجعها مجددًا.')
            return
        self.prefill_and_send('إلغاء')

    def _poll(self):
        result = old_poll(self)
        try:
            while True:
                serial, msg = self._v270_voice_events.get_nowait()
                if serial == self._v270_preview_serial:
                    self.status.config(text=msg)
        except queue.Empty:
            pass
        try:
            pending = self.db.get_pending_action(self.session_id)
            branch_review = pending_branch_review_text(pending)
            self._v270_branch_review_session = self.session_id if branch_review else None
            signature = pending_signature(pending) if branch_review or pending_is_fresh(pending) else ''
            if signature != self._v270_last_review:
                self._v270_last_review = signature
                if signature:
                    self._v270_review_text.config(text=branch_review or str(pending.get('summary') or '')[:3000])
                    self._v270_review_frame.grid()
                else:
                    self._v270_review_frame.grid_remove()
            self._v270_approve_button.state(['disabled'] if self.busy or branch_review else ['!disabled'])
        except Exception:
            pass
        return result

    def _cancel(self, *, quiet=False):
        if not quiet:
            self.controller._v270_authorization = None
        return old_cancel(self, quiet=quiet)

    def _destroy(self):
        if self._v270_preview_cancel:
            self._v270_preview_cancel.set()
        svc = getattr(self, '_v270_preview_service', None)
        if svc:
            svc.cancel()
        return old_destroy(self)

    ChatWindow._build = _build
    ChatWindow._poll_results = _poll
    ChatWindow._v270_approve = _v270_approve
    ChatWindow._v270_reject = _v270_reject
    ChatWindow._v270_select_voice = _v270_select_voice
    ChatWindow._v270_preview = _v270_preview
    ChatWindow._v260_cancel = _cancel
    ChatWindow.destroy = _destroy
    ChatWindow._yaa_v270_voice_review = True


def apply_review_voice_v270():
    global _INSTALLED
    if _INSTALLED:
        return
    install_execution_boundary()
    install_voice_and_approval_ui()
    _INSTALLED = True
