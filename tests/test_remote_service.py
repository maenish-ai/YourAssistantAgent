"""Owner-mobile conversation tests: actual local Git and exact approval binding."""
from pathlib import Path
from types import SimpleNamespace
import subprocess
import zipfile
import json

import pytest

from yaa_lite.agent.orchestrator import AgentResponse
from yaa_lite.agent.tools import ToolExecution
from yaa_lite.config import Settings
from yaa_lite.github_upload_v430 import GitHubUploadError
from yaa_lite.remote import service as remote
from yaa_lite.review_voice_v270 import permitted_mutation
from yaa_lite.storage.db import ChatDB


@pytest.mark.parametrize('ai_code', [
    'missing_key', 'auth', 'rate_limit', 'network', 'tool_call',
    'invalid_response', 'request_rejected', 'output_limit', 'service_unavailable',
])
def test_tool_failure_has_precise_code_and_discards_partial_plan(conversation, monkeypatch, ai_code):
    from yaa_lite.ai.runtime import LocalAIError
    assistant = conversation.assistant
    assistant.text('draft')
    old_token = conversation.events[-1]['approval_token']

    def fail(*args, **kwargs):
        conversation.db.set_pending_action(assistant.session_id, 'approve_facebook_campaign',
                                           {'plan': {}}, 'Incomplete plan')
        raise LocalAIError('private-token-and-page-content', code=ai_code)

    monkeypatch.setattr(conversation.controller, 'handle', fail)
    assistant.text('جهز آخر إعلان للمجموعات')
    event = conversation.events[-1]
    assert 'groq_' + ai_code in event['text']
    assert event['clear_approval'] and not event['approval_token']
    assert conversation.db.get_pending_action(assistant.session_id) is None
    assistant.callback('approve:' + old_token)
    assert not conversation.controller.executed
    record = next(row for row in conversation.db.recent_activity() if row['kind'] == 'remote_request_error')
    report = json.loads(record['detail'])
    assert report['code'] == 'groq_' + ai_code
    assert any('remote/service.py:' in line for line in report['locations'])
    assert 'private-token-and-page-content' not in str(conversation.events) + record['detail']


def test_diagnostics_does_not_call_ai_or_invalidate_review(conversation, monkeypatch):
    import yaa_lite.ai.runtime as runtime
    assistant = conversation.assistant
    monkeypatch.setattr(runtime, 'get_groq_api_key', lambda required=True: 'private-groq-key')
    assistant.text('draft')
    approval = assistant._approval
    pending = conversation.db.get_pending_action(assistant.session_id)
    calls = len(conversation.controller.calls)
    assistant.text('/diagnostics')
    text = conversation.events[-1]['text']
    assert len(conversation.controller.calls) == calls
    assert assistant._approval is approval
    assert conversation.db.get_pending_action(assistant.session_id) == pending
    assert 'موجود؛ لم يتم اختبار صلاحيته' in text
    assert 'ليس فحصاً مباشراً' in text and 'لم يتم الفحص' in text
    assert 'private-groq-key' not in text


def test_natural_cancellation_clears_preview_without_claiming_schedule_stopped(conversation):
    assistant = conversation.assistant
    assistant.text('draft')
    token = assistant._approval.token
    assistant.text('لا، أنا ما بدي هيك، الغي')
    assert assistant._approval is None
    assert conversation.db.get_pending_action(assistant.session_id) is None
    assert 'المعاينة' in conversation.events[-1]['text']
    assert 'لم أوقف مهمة جارية' in conversation.events[-1]['text']
    assistant.callback('approve:' + token)
    assert not conversation.controller.executed


def test_discussing_cancellation_preserves_pending_preview(conversation):
    assistant = conversation.assistant
    assistant.text('draft')
    old_approval = assistant._approval
    assistant.text('شو رأيك ألغي المهمة؟')
    assert assistant._approval is old_approval
    assert conversation.db.get_pending_action(assistant.session_id) is not None
    assert conversation.controller.calls[-1][0] == 'شو رأيك ألغي المهمة؟'
    assert not conversation.controller.executed


def test_advice_about_computer_is_not_a_desktop_execution_request(conversation):
    conversation.assistant.text('شو رأيك نفتح المتصفح على الكمبيوتر؟')
    assert conversation.assistant._approval is None
    assert conversation.controller.calls[-1][0] == 'شو رأيك نفتح المتصفح على الكمبيوتر؟'
    assert 'فعّل التحكم' not in conversation.events[-1]['text']


def test_failed_advice_does_not_discard_pending_review(conversation, monkeypatch):
    from yaa_lite.ai.runtime import LocalAIError
    assistant = conversation.assistant
    assistant.text('draft')
    approval = assistant._approval
    def fail(*args, **kwargs):
        raise LocalAIError('temporary failure', code='network')
    monkeypatch.setattr(conversation.controller, 'handle', fail)
    assistant.text('شو رأيك نعمل إعلان؟')
    assert assistant._approval is approval
    assert conversation.db.get_pending_action(assistant.session_id) is not None
    assert 'groq_network' in conversation.events[-1]['text']
    assert not conversation.events[-1]['clear_approval']


def test_no_action_result_does_not_report_task_completed(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    monkeypatch.setattr(assistant, 'check_desktop', lambda: None)
    monkeypatch.setattr('yaa_lite.remote.desktop_agent.run_desktop_task',
                        lambda *a, **kw: 'لم أنفذ أي خطوة على الكمبيوتر في هذه المهمة.')
    assistant.text('افتح برنامجاً على الكمبيوتر')
    assistant.callback('approve:' + assistant._approval.token)
    progress = [event['progress']['state'] for event in conversation.events if event.get('progress')]
    assert progress[-1] == 'failed'


def test_unverified_external_result_is_reported_separately(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    monkeypatch.setattr(assistant, 'check_desktop', lambda: None)
    monkeypatch.setattr('yaa_lite.remote.desktop_agent.run_desktop_task',
                        lambda *a, **kw: 'لا أستطيع تأكيد النشر من النتائج.')
    assistant.text('افتح برنامجاً على الكمبيوتر')
    assistant.callback('approve:' + assistant._approval.token)
    progress = [event['progress']['state'] for event in conversation.events if event.get('progress')]
    assert progress[-1] == 'unverified'


def test_schedule_can_be_listed_and_disabled_by_exact_id(conversation):
    from yaa_lite.agent.legacy_smart import SmartPlan
    db = conversation.db
    rule_id = db.add_rule(SmartPlan(name='scheduled example', command_text='example', source_page_url='https://www.facebook.com/example'))
    assistant = conversation.assistant
    assistant.text('/tasks')
    assert f'#{rule_id}' in conversation.events[-1]['text']
    assistant.text(f'/pause_task {rule_id}')
    assert db.get_rule(rule_id)['enabled'] == 0
    assert 'لم أحذفها' in conversation.events[-1]['text']


def test_cancel_preview_does_not_silently_disable_saved_task(conversation):
    from yaa_lite.agent.legacy_smart import SmartPlan
    db = conversation.db
    rule_id = db.add_rule(SmartPlan(name='example', command_text='example', source_page_url='https://www.facebook.com/example'))
    conversation.assistant.text('draft')
    conversation.assistant.text('لا، ما بدي، الغي')
    assert db.get_rule(rule_id)['enabled'] == 1
    assert 'لم أوقف مهمة جارية' in conversation.events[-1]['text']


def test_stop_facebook_requests_only_current_run(conversation):
    calls = []
    conversation.facebook.stop_current = lambda: calls.append('stop') or True
    conversation.assistant.text('/stop_facebook')
    assert calls == ['stop']
    assert 'قد تكتمل خطوة' in conversation.events[-1]['text']


def test_owner_can_review_and_recover_deleted_file(conversation, tmp_path):
    from yaa_lite.remote.files import RemoteFiles
    root = tmp_path / 'shared'; root.mkdir()
    original = root / 'report.txt'; original.write_text('important', encoding='utf-8')
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    assistant.text('احذف الملف report.txt')
    assert original.exists() and assistant._approval.kind == 'recycle_file'
    assert 'report.txt' in conversation.events[-1]['text']
    token = assistant._approval.token
    assistant.callback('approve:' + token)
    assert not original.exists()
    recovered = list((root / '.yaa-recovery').glob('*/report.txt'))
    assert len(recovered) == 1 and recovered[0].read_text(encoding='utf-8') == 'important'
    assert '.yaa-recovery' in conversation.events[-1]['text']
    assistant.callback('approve:' + token)
    assert len(list((root / '.yaa-recovery').glob('*/report.txt'))) == 1
    assistant.text('/restore ' + recovered[0].relative_to(root).as_posix())
    assert not original.exists() and assistant._approval.kind == 'restore_file'
    assistant.callback('approve:' + assistant._approval.token)
    assert original.read_text(encoding='utf-8') == 'important'


def test_restore_never_overwrites_an_existing_file(conversation, tmp_path):
    from yaa_lite.remote.files import RemoteFiles
    root = tmp_path / 'shared'; root.mkdir()
    original = root / 'report.txt'; original.write_text('old')
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    assistant.text('/trash report.txt')
    assistant.callback('approve:' + assistant._approval.token)
    recovered = next((root / '.yaa-recovery').glob('*/report.txt'))
    assistant.text('/restore ' + recovered.relative_to(root).as_posix())
    token = assistant._approval.token
    original.write_text('new')
    assistant.callback('approve:' + token)
    assert original.read_text() == 'new'
    assert recovered.read_text() == 'old'
    assert 'تعذر استرجاع' in conversation.events[-1]['text']


def test_changed_file_after_review_is_not_moved(conversation, tmp_path):
    from yaa_lite.remote.files import RemoteFiles
    root = tmp_path / 'shared'; root.mkdir()
    original = root / 'report.txt'; original.write_text('old')
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    assistant.text('/trash report.txt')
    token = assistant._approval.token
    original.write_text('new, longer contents')
    assistant.callback('approve:' + token)
    assert original.read_text() == 'new, longer contents'
    assert not (root / '.yaa-recovery').exists()
    assert 'تغيّر الملف' in conversation.events[-1]['text']


def test_recovery_move_refuses_files_outside_scope_and_directories(conversation, tmp_path):
    from yaa_lite.remote.files import RemoteFiles
    root = tmp_path / 'shared'; root.mkdir()
    outside = tmp_path / 'outside.txt'; outside.write_text('private')
    (root / 'folder').mkdir()
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    for requested in ('/trash ../outside.txt', '/trash folder'):
        assistant.text(requested)
        assert assistant._approval is None
    assert outside.read_text() == 'private'


def test_cancelled_or_unpermitted_recovery_request_does_not_move_file(conversation, tmp_path):
    from yaa_lite.remote.files import RemoteFiles
    root = tmp_path / 'shared'; root.mkdir()
    original = root / 'report.txt'; original.write_text('keep')
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = False
    assistant.text('/trash report.txt')
    assert assistant._approval is None and original.exists()
    conversation.settings.remote_desktop_enabled = True
    assistant.text('/trash report.txt')
    assistant.callback('cancel:' + assistant._approval.token)
    assert original.exists() and not (root / '.yaa-recovery').exists()


def test_programming_error_does_not_blame_groq_or_login(conversation, monkeypatch):
    import yaa_lite.ai.runtime as runtime
    def fail(*args, **kwargs):
        raise TypeError('sensitive request data')
    monkeypatch.setattr(conversation.controller, 'handle', fail)
    monkeypatch.setattr(runtime, 'get_groq_api_key', lambda required=True: '')
    assistant = conversation.assistant
    assistant.text('جهز آخر إعلان للمجموعات')
    text = conversation.events[-1]['text']
    assert 'خطأ برمجي' in text and 'internal_error' in text
    assert 'Groq' not in text and 'تسجيل دخول' not in text
    assistant.text('/diagnostics')
    assert 'internal_error' in conversation.events[-1]['text']
    assert 'غير مضبوط' in conversation.events[-1]['text']
    assert 'sensitive request data' not in str(conversation.events)


@pytest.mark.parametrize('error_class, code', [
    ('LoginRequired', 'facebook_login'), ('CheckpointDetected', 'facebook_checkpoint'),
    ('FacebookError', 'facebook_browser'),
])
def test_facebook_exception_has_own_recovery_message(conversation, monkeypatch, error_class, code):
    from yaa_lite.facebook_backend import facebook
    def fail(*args, **kwargs):
        raise getattr(facebook, error_class)('private browser URL')
    monkeypatch.setattr(conversation.controller, 'handle', fail)
    conversation.assistant.text('جهز آخر إعلان للمجموعات')
    text = conversation.events[-1]['text']
    assert code in text and 'Groq' not in text and 'private browser URL' not in text


def git(directory, *arguments):
    return subprocess.check_output(['git', '-C', str(directory), *arguments], text=True).strip()


class Facebook:
    def __init__(self):
        self.listeners = []
        self.results = {}

    def add_completion_listener(self, listener):
        self.listeners.append(listener)

    def remove_completion_listener(self, listener):
        if listener in self.listeners:
            self.listeners.remove(listener)

    def current_status(self):
        return {'facebook': 'not_checked', 'step': 'idle', 'done': 0, 'total': 0}

    def rule_result(self, identifier):
        return self.results.get(identifier)

    def complete(self, identifier, result):
        self.results[identifier] = result
        for listener in list(self.listeners):
            listener(identifier, result)


class Controller:
    def __init__(self, db):
        self.db = db
        self.calls = []
        self.executed = []
        self.result = ToolExecution(True, 'Task started', {'rule_id': 7, 'run_immediately': True})
        self.tools = SimpleNamespace(execute=self.execute)
        self.on_execute = lambda: None

    def handle(self, profile, history, text, session_id, *args, **kwargs):
        self.calls.append((text, history))
        if text == 'draft':
            self.db.set_pending_action(session_id, 'approve_facebook_campaign',
                                       {'plan': {'post_urls': ['https://www.facebook.com/page/posts/1']}},
                                       'Actual post and exact group preview')
        return AgentResponse('Review before approving' if text == 'draft' else 'No external action executed')

    def execute(self, name, arguments):
        # Exercise the real thread-local execution boundary rather than treating
        # a successful callback as sufficient permission for an arbitrary tool.
        assert permitted_mutation(name, arguments)
        assert not permitted_mutation(name, {'different': True})
        self.executed.append((name, arguments))
        self.on_execute()
        return self.result


@pytest.fixture
def conversation(tmp_path, monkeypatch):
    monkeypatch.setattr('yaa_lite.github_upload_v430.desktop_folder', lambda: tmp_path / 'Desktop')
    db = ChatDB(tmp_path / 'mobile.sqlite3')
    settings = Settings()
    controller = Controller(db)
    facebook = Facebook()
    events = []
    assistant = remote.RemoteAssistant(
        db, settings, None, facebook,
        lambda text, **kwargs: events.append({'text': text, **kwargs}),
        tmp_path / 'remote', controller=controller,
    )
    yield SimpleNamespace(assistant=assistant, db=db, controller=controller,
                          facebook=facebook, events=events, settings=settings)
    assistant.close()


@pytest.fixture
def checkout(tmp_path, conversation):
    directory = tmp_path / 'checkout'
    directory.mkdir()
    git(directory, 'init', '-b', 'main')
    git(directory, 'config', 'user.name', 'Mobile test')
    git(directory, 'config', 'user.email', 'mobile@example.invalid')
    (directory / 'README.md').write_text('before', encoding='utf-8')
    git(directory, 'add', 'README.md')
    git(directory, 'commit', '-m', 'initial')
    git(directory, 'remote', 'add', 'origin', 'https://github.com/maenish-ai/YourAssistantAgent.git')
    conversation.settings.github_repository = 'maenish-ai/YourAssistantAgent'
    conversation.settings.github_checkout = str(directory)
    return directory


def archive(tmp_path):
    path = tmp_path / 'mobile.zip'
    with zipfile.ZipFile(path, 'w') as output:
        output.writestr('README.md', 'after')
        output.writestr('src/new.py', 'print("mobile")\n')
    return path


@pytest.mark.parametrize('instruction', [
    'فك الملف المضغوط على سطح المكتب ثم ارفعه على GitHub',
    'فكيه وارفعيه على GitHub',
])
def test_compound_extract_and_github_request_reaches_desktop_planner(conversation, instruction):
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    conversation.assistant.text(instruction)
    approval = conversation.assistant._approval
    assert approval is not None
    assert approval.kind == 'desktop_ai'
    assert approval.payload == instruction


def test_plain_github_upload_keeps_review_workflow(conversation):
    conversation.assistant.text('ارفع الملف على GitHub')
    assert conversation.assistant._approval is None
    assert 'مراجعة ZIP' in conversation.events[-1]['text']


def test_explicit_memory_persists_and_can_be_deleted(conversation):
    assistant = conversation.assistant
    assistant.text('تذكري أن اللهجة الشامية هي المفضلة')
    rows = assistant._memory_rows()
    assert len(rows) == 1 and rows[0]['content'] == 'اللهجة الشامية هي المفضلة'
    assistant.text('كيف حالك؟')
    assert 'اللهجة الشامية' in str(conversation.controller.calls[-1][1])
    assistant.text('/memory')
    assert str(rows[0]['id']) in conversation.events[-1]['text']
    assistant.text('/forget ' + str(rows[0]['id']))
    assert not assistant._memory_rows()


def test_memory_respects_settings_and_refuses_obvious_secrets(conversation):
    assistant = conversation.assistant
    assistant.text('/remember API key is private')
    assistant.text('/remember هذا للرجوع gsk_' + 'X' * 40)
    assert not assistant._memory_rows()
    conversation.settings.learning_enabled = False
    assistant.text('/remember أفضل الاختصار')
    assert not conversation.db.list_memory_items()
    assert 'معطلة' in conversation.events[-1]['text']


def test_failure_history_does_not_hide_owner_notes(conversation):
    assistant = conversation.assistant
    assistant.text('/remember أفضل اللهجة الشامية')
    for _ in range(101):
        assistant._record_desktop_failure('desktop_step_failed')
    assistant.text('كيف حالك؟')
    assert 'اللهجة الشامية' in str(conversation.controller.calls[-1][1])


def test_desktop_rate_limit_explains_failure_without_leaking_details(conversation, monkeypatch):
    from yaa_lite.ai.runtime import LocalAIError
    def fail(*args, **kwargs):
        raise LocalAIError('private-response-data', code='rate_limit')
    monkeypatch.setattr('yaa_lite.remote.desktop_agent.run_desktop_task', fail)
    monkeypatch.setattr(conversation.assistant, 'check_desktop', lambda: None)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    conversation.assistant.text('افتح نافذة البرنامج')
    conversation.assistant.callback('approve:' + conversation.assistant._approval.token)
    assert 'groq_rate_limit' in conversation.events[-1]['text']
    assert 'private-response-data' not in str(conversation.events)
    conversation.assistant.text('/failures')
    assert 'groq_rate_limit' in conversation.events[-1]['text']
    failure = next(row for row in conversation.db.list_memory_items() if row['kind'] == 'desktop_failure')
    assert 'private-response-data' not in failure['content']
    conversation.assistant.text('/forget_failure ' + str(failure['id']))
    assert not [row for row in conversation.db.list_memory_items() if row['kind'] == 'desktop_failure']


def test_phone_upload_is_passed_to_desktop_planner(conversation, tmp_path, monkeypatch):
    from yaa_lite.remote.files import RemoteFiles
    assistant = conversation.assistant
    shared = tmp_path / 'shared'
    shared.mkdir()
    assistant.files = RemoteFiles(shared)
    monkeypatch.setattr(assistant, 'check_desktop', lambda: None)
    source = tmp_path / 'incoming'
    source.write_bytes(b'file from phone')
    assistant.file_import(source, '', 'incoming.zip')
    assert not source.exists()
    assert (shared / 'incoming.zip').exists()
    received = []
    def execute(*args, **kwargs):
        received.extend(kwargs['phone_uploads'])
        return 'تمت مراجعة الطلب'
    monkeypatch.setattr('yaa_lite.remote.desktop_agent.run_desktop_task', execute)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    assistant.text('فكي الملف على الكمبيوتر')
    assistant.callback('approve:' + assistant._approval.token)
    assert [entry['path'] for entry in received] == ['incoming.zip']


def test_zip_review_then_single_approved_real_local_push(conversation, checkout, tmp_path, monkeypatch):
    import yaa_lite.github_upload_v430 as uploads
    assistant = conversation.assistant
    head = git(checkout, 'rev-parse', 'HEAD')
    path = archive(tmp_path)
    assistant.document(path)
    preview = conversation.events[-1]
    token = preview['approval_token']
    assert token and preview['expires_at']
    assert 'README.md' in preview['text'] and 'src/new.py' in preview['text']
    assert git(checkout, 'rev-parse', 'HEAD') == head
    assert (checkout / 'README.md').read_text() == 'before'
    assert not (checkout / 'src/new.py').exists()

    destination = tmp_path / 'published.git'
    subprocess.check_output(['git', 'init', '--bare', str(destination)])
    original = uploads._git
    pushes = []

    def local_push(executable, root, *arguments, **kwargs):
        if arguments[0] == 'push':
            pushes.append(arguments)
            return original(executable, root, 'push', str(destination), *arguments[2:], **kwargs)
        return original(executable, root, *arguments, **kwargs)

    monkeypatch.setattr(uploads, '_git', local_push)
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert len(pushes) == 1
    assert git(destination, 'show', 'main:README.md') == 'after'
    assert git(destination, 'show', 'main:src/new.py') == 'print("mobile")'
    assert not path.exists()
    assert any('Published 2 files' in row['text'] for row in conversation.events)


@pytest.mark.parametrize('instruction', ['change the target', '/new'])
def test_new_text_invalidates_previous_zip_button(conversation, checkout, tmp_path, monkeypatch, instruction):
    path = archive(tmp_path)
    assistant = conversation.assistant
    assistant.document(path)
    token = conversation.events[-1]['approval_token']
    old_session = assistant.session_id
    published = []
    monkeypatch.setattr(remote, 'publish_upload', lambda *args, **kwargs: published.append(True))
    assistant.text(instruction)
    assistant.callback('approve:' + token)
    assert not published
    assert not path.exists()
    assert (checkout / 'README.md').read_text() == 'before'
    if instruction == '/new':
        assert assistant.session_id != old_session


def test_expired_zip_and_cancel_remove_file_without_writes(conversation, checkout, tmp_path, monkeypatch):
    assistant = conversation.assistant
    called = []
    monkeypatch.setattr(remote, 'publish_upload', lambda *args, **kwargs: called.append(True))
    for action in ('expired', 'cancel'):
        path = archive(tmp_path)
        assistant.document(path)
        token = conversation.events[-1]['approval_token']
        if action == 'expired':
            assistant._approval.expires_at = 0
        assistant.callback(('cancel:' if action == 'cancel' else 'approve:') + token)
        assert not path.exists()
    assert not called
    assert (checkout / 'README.md').read_text() == 'before'


def test_failed_publish_consumes_button_and_does_not_retry(conversation, checkout, tmp_path, monkeypatch):
    assistant = conversation.assistant
    path = archive(tmp_path)
    assistant.document(path)
    token = conversation.events[-1]['approval_token']
    attempts = []

    def fail(*args, **kwargs):
        attempts.append(True)
        raise GitHubUploadError('Push failed; local commit remains')

    monkeypatch.setattr(remote, 'publish_upload', fail)
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert len(attempts) == 1
    assert not path.exists()
    assert 'Push failed; local commit remains' in conversation.events[-1]['text']


def test_changed_pending_action_cannot_use_old_facebook_approval(conversation):
    assistant = conversation.assistant
    assistant.text('draft')
    token = conversation.events[-1]['approval_token']
    conversation.db.set_pending_action(assistant.session_id, 'approve_facebook_campaign',
                                       {'plan': {'post_urls': ['https://www.facebook.com/page/posts/2']}},
                                       'Different post')
    assistant.callback('approve:' + token)
    assert not conversation.controller.executed
    assert 'تغيّرت' in conversation.events[-1]['text']
    assert not permitted_mutation('approve_facebook_campaign', {})


def test_facebook_approval_exact_scope_and_completion_before_watch_registration(conversation):
    assistant, facebook = conversation.assistant, conversation.facebook
    result = {'status': 'partial', 'published': 1, 'submitted': 1,
              'pending_approval': 1, 'failed': 1, 'skipped': 2, 'total': 6, 'error': 'One group failed'}
    # Simulate a fast worker finishing before execute_reviewed_action returns.
    conversation.controller.on_execute = lambda: facebook.complete(7, result)
    assistant.text('draft')
    token = conversation.events[-1]['approval_token']
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    facebook.complete(7, result)
    assert len(conversation.controller.executed) == 1
    replies = [row['text'] for row in conversation.events if 'نتيجة مهمة Facebook #7' in row['text']]
    assert len(replies) == 1
    assert 'partial' in replies[0] and 'بانتظار موافقة الجروب: 1' in replies[0]
    assert 'فشل: 1' in replies[0] and 'One group failed' in replies[0]
    assert conversation.db.get_pending_action(assistant.session_id) is None
    assert not permitted_mutation('approve_facebook_campaign', conversation.controller.executed[0][1])


def test_completion_for_other_tasks_not_sent_and_close_removes_listener(conversation, checkout, tmp_path, monkeypatch):
    assistant, facebook = conversation.assistant, conversation.facebook
    facebook.complete(99, {'status': 'completed', 'published': 99})
    assert not conversation.events
    path = archive(tmp_path)
    assistant.document(path)
    token = conversation.events[-1]['approval_token']
    assistant.close()
    assert not path.exists()
    assert not facebook.listeners
    count = len(conversation.events)
    monkeypatch.setattr(remote, 'publish_upload', lambda *args, **kwargs: pytest.fail('closed callback executed'))
    assistant.callback('approve:' + token)
    assistant.text('draft')
    assert len(conversation.events) == count
    assert not conversation.controller.calls


def test_restart_keeps_chat_history_but_discards_approval(conversation, tmp_path):
    assistant = conversation.assistant
    assistant.text('draft')
    identifier = assistant.session_id
    assert conversation.db.get_pending_action(identifier)
    assistant.close()
    replacement = remote.RemoteAssistant(
        conversation.db, conversation.settings, None, conversation.facebook,
        lambda *args, **kwargs: None, tmp_path / 'remote', controller=conversation.controller,
    )
    assert replacement.session_id == identifier
    assert conversation.db.get_pending_action(identifier) is None
    assert conversation.db.recent_messages('hammer', session_id=identifier)
    replacement.close()


def test_disabled_mobile_builder_does_not_read_credentials_or_start_io(monkeypatch):
    monkeypatch.setattr(remote, 'data_dir', lambda: pytest.fail('disabled service touched filesystem'))
    assert remote.build_remote_worker(Settings(remote_enabled=False), None, None, None, None) is None


def test_typed_yes_for_zip_requires_button_and_keeps_review(conversation, checkout, tmp_path, monkeypatch):
    assistant = conversation.assistant
    path = archive(tmp_path)
    assistant.document(path)
    token = conversation.events[-1]['approval_token']
    attempts = []
    monkeypatch.setattr(remote, 'publish_upload', lambda *args, **kwargs: attempts.append(True) or 'Published')
    assistant.text('نعم')
    assert not attempts
    assert path.exists()
    assert assistant._approval.token == token
    assert not conversation.controller.calls
    assert 'موافق' in conversation.events[-1]['text']
    assistant.callback('approve:' + token)
    assert len(attempts) == 1
    assert not path.exists()


def test_builder_failure_detaches_facebook_listener(conversation, tmp_path, monkeypatch):
    import yaa_lite.remote.mobile as transport
    import yaa_lite.remote.settings as secrets_store
    monkeypatch.setattr(remote, 'data_dir', lambda: tmp_path / 'data')
    monkeypatch.setattr(secrets_store, 'load_remote_token', lambda _: 'A' * 43)
    monkeypatch.setattr(transport, 'MobileServer', lambda *args, **kwargs: (_ for _ in ()).throw(ValueError('bad port')))
    facebook = Facebook()
    # Runtime may be absent: construction does not call the model.
    with pytest.raises(ValueError, match='bad port'):
        remote.build_remote_worker(Settings(remote_enabled=True), None,
                                   conversation.db, None, facebook)
    assert not facebook.listeners


def test_facebook_results_keep_the_originating_chat_after_new_chat(conversation):
    assistant = conversation.assistant
    assistant.text('draft')
    original = assistant.session_id
    token = conversation.events[-1]['approval_token']
    assistant.callback('approve:' + token)
    assistant.text('/new')
    new_session = assistant.session_id
    conversation.facebook.complete(7, {'status': 'completed', 'published': 1, 'total': 1})
    assert any('نتيجة مهمة Facebook #7' in row['content']
               for row in conversation.db.recent_messages('hammer', session_id=original))
    assert not any('نتيجة مهمة Facebook #7' in row['content']
                   for row in conversation.db.recent_messages('hammer', session_id=new_session))


def test_full_preview_is_chunked_with_approval_only_after_every_part(conversation):
    assistant = conversation.assistant
    summary = 'Exact reviewed targets\n' + ('https://www.facebook.com/groups/12345\n' * 2400)
    assistant._offer('facebook', None, 'test-signature', summary)
    events = conversation.events
    assert len(events) > 1
    assert all(not item.get('approval_token') for item in events[:-1])
    assert events[-1]['approval_token']
    assert ''.join(item['text'].split('\n', 1)[1] for item in events) == summary.strip()
    assert all(len(item['text']) < 31000 for item in events)


def test_approval_is_available_when_button_is_published(conversation):
    assistant = conversation.assistant
    original_publish = assistant.publish
    def publish(text, **kwargs):
        token = kwargs.get('approval_token')
        if token:
            assert assistant._approval is not None
            assert assistant._approval.token == token
        original_publish(text, **kwargs)
    assistant.publish = publish
    assistant._offer('facebook', None, 'signature', 'معاينة للمراجعة')
    assert assistant._approval is not None


def test_failed_approval_publication_does_not_leave_executable_token(conversation):
    assistant = conversation.assistant
    def fail(text, **kwargs):
        raise RuntimeError('event delivery failed')
    assistant.publish = fail
    with pytest.raises(RuntimeError):
        assistant._offer('facebook', None, 'signature', 'معاينة للمراجعة')
    assert assistant._approval is None


def test_desktop_clarification_continues_only_after_review(conversation, monkeypatch):
    assistant=conversation.assistant
    conversation.settings.remote_desktop_enabled=True
    conversation.settings.remote_ai_enabled=True
    monkeypatch.setattr(assistant,'check_desktop',lambda:None)
    instructions=[]
    def task(runtime, desktop, instruction, report, **kwargs):
        instructions.append(instruction)
        return 'أي صفحة من الصفحتين تقصد؟' if len(instructions)==1 else 'طلبت فتح الصفحة المحددة، افحص الشاشة.'
    monkeypatch.setattr('yaa_lite.remote.desktop_agent.run_desktop_task',task)
    assistant.text('افتح صفحتي على الكمبيوتر')
    assistant.callback('approve:'+assistant._approval.token)
    assert len(instructions)==1
    assistant.text('الأولى')
    assert len(instructions)==1 and assistant._approval.kind=='desktop_ai'
    assert 'الأولى' in conversation.events[-1]['text']
    assistant.callback('approve:'+assistant._approval.token)
    assert len(instructions)==2 and 'اختياري الآن: الأولى' in instructions[1]


def test_expired_desktop_clarification_never_reuses_old_task(conversation):
    assistant=conversation.assistant
    assistant._desktop_clarification={'instruction':'افتح الصفحة القديمة','question':'أي صفحة؟',
        'session_id':assistant.session_id,'expires':0}
    assistant.text('الأولى')
    assert assistant._approval is None
    assert assistant._desktop_clarification is None


def test_simple_facebook_page_open_routes_to_desktop_review(conversation):
    assistant=conversation.assistant
    conversation.settings.remote_desktop_enabled=True
    conversation.settings.remote_ai_enabled=True
    assistant.text('افتح صفحة مثال على الفيسبوك')
    assert assistant._approval is not None
    assert assistant._approval.kind=='desktop_ai'
    assert 'افتح صفحة مثال' in conversation.events[-1]['text']


def test_new_unrelated_command_clears_desktop_choice(conversation):
    assistant=conversation.assistant
    assistant._desktop_clarification={'instruction':'old','question':'أي صفحة؟',
        'session_id':assistant.session_id,'expires':float('inf')}
    assistant.text('/memory')
    assert assistant._desktop_clarification is None


def test_common_spoken_choices_are_recognized():
    assert remote._desktop_choice('الصفحة الأولى')
    assert remote._desktop_choice('الثانية')
    assert not remote._desktop_choice('افتح الصفحة الأولى واحذفها')


def test_stop_suppresses_in_flight_model_reply_and_review(conversation, monkeypatch):
    from threading import Event, Thread

    assistant = conversation.assistant
    started, release = Event(), Event()

    def slow_reply(*args, **kwargs):
        started.set()
        release.wait(3)
        conversation.db.set_pending_action(assistant.session_id, 'approve_facebook_campaign',
                                           {'plan': {}}, 'Late review')
        return AgentResponse('Late response')

    monkeypatch.setattr(conversation.controller, 'handle', slow_reply)
    worker = Thread(target=assistant.text, args=('جهز آخر إعلان للمجموعات',))
    worker.start()
    try:
        assert started.wait(2)
        assistant.stop_desktop_task()
    finally:
        release.set()
        worker.join(4)
    assert not worker.is_alive()
    assert not conversation.events
    assert conversation.db.get_pending_action(assistant.session_id) is None


def test_explicit_notes_deduplicate_and_are_searchable_after_database_reopen(conversation):
    assistant = conversation.assistant
    assistant.text('/remember أُفضّل اللون الأزرق')
    assistant.text('/remember افضل اللون الازرق')
    reopened = ChatDB(conversation.db.path)
    rows = reopened.list_memory_items(kind='owner_note')
    assert len(rows) == 1
    assert rows[0]['source_session_id'] == assistant.session_id
    assistant.text('/memory الازرق')
    assert 'اللون الأزرق' in conversation.events[-1]['text']
    assistant.text('/forget ' + str(rows[0]['id']))
    assert not reopened.list_memory_items(kind='owner_note')


def test_model_steps_store_only_tool_evidence_and_are_inspectable_after_reopen(conversation, monkeypatch):
    assistant = conversation.assistant
    assistant.settings.remote_desktop_enabled = True
    assistant.settings.remote_ai_enabled = True
    executed = []
    turns = iter([
        {'tool_calls': [{'name': 'list_windows', 'arguments': {'offset': 0}}]},
        {'tool_calls': [{'name': 'type_text', 'arguments': {'text': 'نص خاص للاختبار'}}]},
        {'content': 'أرسلت الكتابة.'},
    ])
    assistant.runtime = SimpleNamespace(native_turn=lambda *a, **kw: next(turns))
    monkeypatch.setattr(assistant.desktop, 'observe', lambda: {'window': '', 'elements': []})
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: {'windows': []})

    def insert(data):
        active = conversation.db.latest_desktop_run(assistant.session_id)
        assert active['steps'][-1] == {'step': 2, 'tool': 'type_text', 'state': 'pending'}
        executed.append(data['text'])
        return {'ok': True}

    monkeypatch.setattr(assistant.desktop, 'input', insert)
    assistant.text('/computer اكتب النص في النافذة الظاهرة')
    approval = assistant._approval
    assert approval is not None and not executed
    assistant.callback('approve:' + approval.token)
    reopened = ChatDB(conversation.db.path)
    run = reopened.latest_desktop_run(assistant.session_id)
    assert executed == ['نص خاص للاختبار']
    assert run['state'] == 'unverified'
    assert run['steps'] == [
        {'step': 1, 'tool': 'list_windows', 'state': 'returned'},
        {'step': 2, 'tool': 'type_text', 'state': 'returned'},
    ]
    assistant.text('/task_status')
    assert 'type_text' in conversation.events[-1]['text']
    assert 'نص خاص للاختبار' not in conversation.events[-1]['text']
    reopened.update_session(assistant.session_id, is_private=True)
    assert reopened.latest_desktop_run(assistant.session_id) is None
    assert reopened.start_desktop_run(assistant.session_id) is None


def test_interrupted_desktop_checkpoint_is_read_only_after_reopen(conversation):
    session = conversation.assistant.session_id
    identifier = conversation.db.start_desktop_run(session)
    conversation.db.checkpoint_desktop_step(identifier, 1, 'click_element', 'pending')
    reopened = ChatDB(conversation.db.path)
    run = reopened.latest_desktop_run(session)
    assert run['state'] == 'running'
    assert run['steps'] == [{'step': 1, 'tool': 'click_element', 'state': 'pending'}]
    conversation.assistant.text('/task_status')
    assert 'النتيجة غير مؤكدة' in conversation.events[-1]['text']
    assert reopened.latest_desktop_run(session) == run


def test_note_correction_preserves_id_and_lexical_search_ranks_exact_phrase(conversation):
    assistant = conversation.assistant
    assistant.text('/remember تقارير المدرسة الأسبوعية')
    target = assistant._memory_rows()[0]['id']
    assistant.text('/remember المدرسة تفتح يوم الأحد')
    assistant.text(f'/correct_note {target} تقارير المدرسة الشهرية')
    reopened = ChatDB(conversation.db.path)
    rows = {row['id']: row for row in reopened.list_memory_items(kind='owner_note')}
    assert rows[target]['content'] == 'تقارير المدرسة الشهرية'
    assert rows[target]['source_session_id'] == assistant.session_id

    assistant.text('/memory تقارير المدرسة')
    assert conversation.events[-1]['text'].splitlines()[1].endswith('تقارير المدرسة الشهرية')
    assistant.text(f'/correct_note {target} المدرسة تفتح يوم الأحد')
    assert 'ملاحظة أخرى' in conversation.events[-1]['text']
    assistant.text(f'/correct_note {target} gsk_' + 'X' * 40)
    assert 'لم أحفظ' in conversation.events[-1]['text']
    assert {row['id']: row for row in reopened.list_memory_items(kind='owner_note')}[target]['content'] == 'تقارير المدرسة الشهرية'


def test_recheck_old_desktop_run_reads_only_list_windows(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    session = assistant.session_id
    run_id = conversation.db.start_desktop_run(session)
    conversation.db.checkpoint_desktop_step(run_id, 1, 'click_element', 'pending')
    conversation.db.checkpoint_desktop_step(run_id, 2, 'list_windows', 'pending')
    conversation.db.start_desktop_run(session)
    reopened = ChatDB(conversation.db.path)
    before = reopened.get_desktop_run(session, run_id)
    calls = []

    def list_windows(*, refresh_targets):
        calls.append(refresh_targets)
        return {'windows': [{'title': 'private window title'}]}

    monkeypatch.setattr(assistant.desktop, 'list_windows', list_windows)
    assistant.text(f'/task_status {run_id}')
    assert 'list_windows' in conversation.events[-1]['text']
    assistant.text(f'/recheck_task {run_id} 1')
    assert not calls
    assistant.text(f'/recheck_task {run_id} 2')
    assert calls == [False]
    assert 'الآن: 1' in conversation.events[-1]['text']
    assert 'private window title' not in conversation.events[-1]['text']
    assert reopened.get_desktop_run(session, run_id) == before
    conversation.settings.remote_desktop_enabled = False
    assistant.text(f'/recheck_task {run_id} 2')
    conversation.db.update_session(session, is_private=True)
    conversation.settings.remote_desktop_enabled = True
    assistant.text(f'/recheck_task {run_id} 2')
    assert 'الخطوة غير موجودة' in conversation.events[-1]['text']
    assert calls == [False]


def test_companion_advertises_desktop_text_separately_from_chat_dictation(conversation):
    import os

    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = False
    capabilities = assistant.capabilities()
    assert capabilities['desktop_text'] is False
    assert capabilities['dictation'] is True

    conversation.settings.remote_desktop_enabled = True
    capabilities = assistant.capabilities()
    assert capabilities['desktop_text'] == capabilities['desktop'] == (os.name == 'nt')
    assert capabilities['dictation'] is True


def test_expired_chatgpt_draft_reports_definitive_failure(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    monkeypatch.setattr(assistant.desktop, 'check_text_window', lambda _: None)
    monkeypatch.setattr(assistant.desktop, 'frame', lambda: {'frame_id': 'confirmed'})
    monkeypatch.setattr(assistant.facebook, 'browser_bridge', SimpleNamespace(
        connected=True, pairing_epoch='one',
        execute=lambda action, **kwargs: ({'ok': True, 'nonce': kwargs['nonce']}
                                          if action == 'prepare_chatgpt_draft'
                                          else {'ok': False, 'error': 'draft_expired'}),
    ), raising=False)
    assistant.prepare_chatgpt_draft()
    result = assistant.desktop_text({'chatgpt': True, 'text': 'مسودة', 'frame_id': 'confirmed'})
    assert result['state'] == 'failed'
    assert 'قبل الكتابة' in result['message']


def test_reviewed_window_skill_requires_fresh_approval_and_records_verified_run(conversation, monkeypatch):
    assistant = conversation.assistant
    session = assistant.session_id
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.learning_enabled = True
    calls = []

    def inventory(*, refresh_targets):
        calls.append(refresh_targets)
        return {'windows': [{'title': 'Private title'}]}

    monkeypatch.setattr(assistant.desktop, 'list_windows', inventory)
    assistant.text('/save_skill count_windows')
    token = assistant._approval.token
    assert not conversation.db.reviewed_skills(session)
    assistant.callback('approve:' + token)
    reopened = ChatDB(conversation.db.path)
    assert reopened.reviewed_skills(session)[0]['version'] == 2
    assert reopened.reviewed_skills(session)[0]['successful_runs'] == 0

    assistant.text('/run_skill count_windows')
    token = assistant._approval.token
    assert not calls
    assistant.callback('cancel:' + token)
    assistant.callback('approve:' + token)
    assert not calls

    assistant.text('/run_skill count_windows')
    token = assistant._approval.token
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert calls == [False]
    assert 'الآن: 1' in conversation.events[-1]['text']
    assert 'Private title' not in conversation.events[-1]['text']
    record = reopened.reviewed_skills(session)[0]
    assert record['successful_runs'] == 1 and record['last_verified_at']
    assert record['last_window_count'] == 1
    assistant.text('/skills')
    assert 'آخر رصد محفوظ: 1 نافذة' in conversation.events[-1]['text']
    assert calls == [False]

    conversation.settings.remote_desktop_enabled = False
    assistant.text('/run_skill count_windows')
    assistant.callback('approve:' + assistant._approval.token)
    assert reopened.reviewed_skills(session)[0]['successful_runs'] == 1

    monkeypatch.setattr(assistant, '_SKILL_VERSION', 3)
    assistant.text('/run_skill count_windows')
    assert assistant._approval is None
    assert len(calls) == 1
    assistant.text('/save_skill count_windows')
    assistant.callback('approve:' + assistant._approval.token)
    record = reopened.reviewed_skills(session)[0]
    assert record['version'] == 3 and not record['successful_runs']
    assert record['last_window_count'] is None
    assistant.text('/forget_skill count_windows')
    assert not reopened.reviewed_skills(session)


def test_reviewed_skill_privacy_change_invalidates_execution_and_clears_record(conversation, monkeypatch):
    assistant = conversation.assistant
    session = assistant.session_id
    conversation.settings.learning_enabled = True
    conversation.settings.remote_desktop_enabled = True
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda **options: pytest.fail("read after setting chat private"))
    assistant.text('/save_skill count_windows')
    assistant.callback('approve:' + assistant._approval.token)
    assistant.text('/run_skill count_windows')
    token = assistant._approval.token
    conversation.db.update_session(session, is_private=True)
    assistant.callback('approve:' + token)
    assert not conversation.db.reviewed_skills(session)
    assistant.text('/save_skill count_windows')
    assert assistant._approval is None
    conversation.db.update_session(session, is_private=False)
    assert not conversation.db.reviewed_skills(session)


def test_reviewed_skill_evidence_migrates_without_inventing_a_historical_count(conversation, monkeypatch):
    import sqlite3

    assistant = conversation.assistant
    session = assistant.session_id
    conversation.settings.learning_enabled = True
    conversation.settings.remote_desktop_enabled = True
    with sqlite3.connect(conversation.db.path) as old_database:
        old_database.execute("ALTER TABLE reviewed_skills DROP COLUMN last_window_count")
        old_database.execute(
            "INSERT INTO reviewed_skills(session_id,name,version,successful_runs,last_verified_at) "
            "VALUES (?,'count_windows',1,3,'2026-01-01 10:00:00')",
            (session,),
        )

    reopened = ChatDB(conversation.db.path)
    previous = reopened.reviewed_skills(session)[0]
    assert previous['successful_runs'] == 3
    assert previous['last_verified_at'] == '2026-01-01 10:00:00'
    assert previous['last_window_count'] is None
    assistant.text('/skills')
    assert 'آخر رصد محفوظ' not in conversation.events[-1]['text']
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda **kwargs: {'windows': []})
    assistant.text('/run_skill count_windows')
    assert assistant._approval is None
    assistant.text('/save_skill count_windows')
    assert 'يحفظ آخر عدد مؤكد' in conversation.events[-1]['text']
    assistant.callback('approve:' + assistant._approval.token)
    assistant.text('/run_skill count_windows')
    assistant.callback('approve:' + assistant._approval.token)
    assistant.text('/skills')
    assert 'آخر رصد محفوظ: 0 نافذة' in conversation.events[-1]['text']
    current = reopened.reviewed_skills(session)[0]
    assert current['successful_runs'] == 1
    assert current['last_window_count'] == 0


def test_configured_local_provider_needs_owner_approval_to_dispatch_tools(conversation, monkeypatch):
    from yaa_lite.ai.runtime import LocalAIRuntime
    from yaa_lite.ai import runtime as runtime_module

    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    monkeypatch.setenv('YAA_LOCAL_MODEL', 'test-approval-model')
    sent = []
    accesses = []

    class LocalSession:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def post(self, url, *, json, **options):
            assert url == 'http://127.0.0.1:8080/v1/chat/completions'
            assert options['allow_redirects'] is False
            sent.append(json)
            message = {'content': 'وجدت نافذة واحدة.'}
            if len(sent) == 1:
                message = {'tool_calls': [{'type': 'function', 'function': {
                    'name': 'list_windows', 'arguments': '{"offset": 0}',
                }}]}
            finish_reason = 'tool_calls' if len(sent) == 1 else 'stop'
            return SimpleNamespace(status_code=200, json=lambda: {
                'choices': [{'finish_reason': finish_reason, 'message': message}],
            })

    def list_windows():
        accesses.append('observed')
        return {'windows': [{'id': 'window1', 'title': 'Editor', 'process': 'editor.exe', 'active': True}]}

    monkeypatch.setenv('YAA_LOCAL_PORT', '8080')
    assistant.runtime = LocalAIRuntime(retry_count=0)
    monkeypatch.setattr(runtime_module.requests, 'Session', LocalSession)
    monkeypatch.setattr(assistant.desktop, 'observe', lambda: {'window': '', 'elements': []})
    monkeypatch.setattr(assistant.desktop, 'list_windows', list_windows)
    assistant.text('/computer افحص الكمبيوتر ثم اكتب تقريراً قصيراً')
    token = assistant._approval.token
    assert not sent and not accesses
    assistant.callback('cancel:' + token)
    assistant.callback('approve:' + token)
    assert not sent and not accesses

    assistant.text('/computer افحص الكمبيوتر ثم اكتب تقريراً قصيراً')
    token = assistant._approval.token
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert len(sent) == 2
    assert accesses == ['observed']
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run['steps'] == [{'step': 1, 'tool': 'list_windows', 'state': 'returned'}]
    assert run['state'] == 'unverified'


@pytest.mark.parametrize(('prompt', 'tool', 'name'), [
    ('شو النوافذ اللي فاتحة هسّه عاللابتوب؟', 'list_windows', 'Editor'),
    ('ورجيني شو البرامج المثبّتة على الويندوز، حتى لو مش فاتحة.', 'list_applications', 'Calculator'),
    ('ممكن تفرجيني النوافذ اللي مفتوحة عالكمبيوتر هلّق؟', 'list_windows', 'Editor'),
    ('شو فاتح هسا عاللابتوب؟', 'list_windows', 'Editor'),
    ('شو في برامج منصّبة عالويندوز؟', 'list_applications', 'Calculator'),
    ('فرجيني البرامج المسطّبة على الكمبيوتر.', 'list_applications', 'Calculator'),
])
def test_jordanian_inventory_is_reviewed_and_reports_observed_windows_data(
        conversation, monkeypatch, prompt, tool, name):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    accesses = []
    calls = {
        'list_windows': {'windows': [{'title': 'Editor'}]},
        'list_applications': {'applications': [{'name': 'Calculator'}], 'next_offset': 10},
    }

    def observe():
        accesses.append(tool)
        return calls[tool]

    monkeypatch.setattr(assistant.desktop, tool, observe)
    assistant.runtime = SimpleNamespace(native_turn=lambda *a, **kw: pytest.fail('inventory reached the model'))
    assistant.text(prompt)
    approval = assistant._approval
    assert approval and not accesses
    assert 'عرض الأسماء' in conversation.events[-1]['text']
    assistant.callback('approve:' + approval.token)
    assert accesses == [tool]
    assert name in conversation.events[-1]['text']
    if tool == 'list_applications':
        assert 'قائمة ابدأ' in conversation.events[-1]['text']
        assert 'جزءاً' in conversation.events[-1]['text']
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run['state'] == 'done'
    assert run['steps'] == [{'step': 1, 'tool': tool, 'state': 'returned'}]


def test_inventory_definition_and_compound_task_are_not_recognized_as_standalone_inventory():
    from yaa_lite.remote.desktop_intent import direct_task, inventory_plan, is_desktop_request

    definition = 'سؤال للتوضيح فقط: شو يعني نافذة بالويندوز؟ لا تفحص أي شيء.'
    assert not is_desktop_request(definition)
    assert direct_task(definition) is None
    assert direct_task('شو النوافذ اللي فاتحة هسه عاللابتوب وبعدين سكرهم') is None
    assert direct_task('لا تعرض البرامج المثبتة على الويندوز') is None
    assert direct_task('شو فاتح هسا؟') is None
    assert direct_task('شو في برامج منصبة عالويندوز لتعديل الصور؟') is None
    assert inventory_plan('شو فاتح عالكمبيوتر هلق وبعدها فرجيني البرامج المسطبة') == (
        'list_windows', 'list_applications',
    )


@pytest.mark.parametrize(('first_outcome', 'expected_state', 'expected_steps'), [
    ('success', 'done', ('returned', 'returned')),
    ('failure', 'failed', ('rejected', 'skipped')),
    ('cancel', 'stopped', ('returned', 'skipped')),
])
def test_ordered_inventory_plan_stops_when_dependency_fails_or_owner_cancels(
        conversation, monkeypatch, first_outcome, expected_state, expected_steps):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    assistant.runtime = SimpleNamespace(native_turn=lambda *args, **kwargs: pytest.fail('used model for inventory plan'))
    calls = []
    reopened = ChatDB(conversation.db.path)

    def windows():
        calls.append('list_windows')
        run = reopened.latest_desktop_run(assistant.session_id)
        assert [step['state'] for step in run['steps']] == ['pending', 'planned']
        if first_outcome == 'failure':
            return {'ok': False}
        if first_outcome == 'cancel':
            assistant.stop_desktop_task()
        return {'windows': [{'title': 'Editor'}]}

    def applications():
        calls.append('list_applications')
        run = reopened.latest_desktop_run(assistant.session_id)
        assert [step['state'] for step in run['steps']] == ['returned', 'pending']
        return {'applications': [{'name': 'Calculator'}]}

    monkeypatch.setattr(assistant.desktop, 'list_windows', windows)
    monkeypatch.setattr(assistant.desktop, 'list_applications', applications)
    assistant.text('اعرض النوافذ، ثم اعرض البرامج المثبتة')
    approval = assistant._approval
    assert approval and not calls
    assert '1. النوافذ المفتوحة' in conversation.events[-1]['text']
    assert '2. اختصارات البرامج من قائمة ابدأ' in conversation.events[-1]['text']
    assistant.callback('approve:' + approval.token)

    run = reopened.latest_desktop_run(assistant.session_id)
    assert run['state'] == expected_state
    assert [step['state'] for step in run['steps']] == list(expected_steps)
    assert calls == (['list_windows', 'list_applications'] if first_outcome == 'success' else ['list_windows'])
    if first_outcome == 'cancel':
        assert 'Editor' in conversation.events[-1]['text']
    assistant.text('/task_status')
    assert 'list_applications' in conversation.events[-1]['text']


def test_interrupted_inventory_resumes_only_unfinished_read_with_fresh_approval(conversation, monkeypatch):
    assistant = conversation.assistant
    session_id = assistant.session_id
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    run_id = conversation.db.start_desktop_run(session_id, inventory=('list_windows', 'list_applications'))
    conversation.db.checkpoint_desktop_step(run_id, 1, 'list_windows', 'returned')
    reopened = ChatDB(conversation.db.path)
    assistant.db = reopened
    original = reopened.get_desktop_run(session_id, run_id)
    calls = []
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: pytest.fail('replayed finished step'))
    monkeypatch.setattr(assistant.desktop, 'list_applications', lambda: calls.append(True) or {'applications': []})

    assistant.text(f'/task_status {run_id}')
    assert f'/resume_inventory {run_id}' in conversation.events[-1]['text']
    assistant.text(f'/resume_inventory {run_id}')
    cancelled = assistant._approval.token
    assistant.callback('cancel:' + cancelled)
    assistant.callback('approve:' + cancelled)
    assert not calls

    assistant.text(f'/resume_inventory {run_id}')
    token = assistant._approval.token
    assert not calls
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert calls == [True]
    resumed = reopened.latest_desktop_run(session_id)
    assert resumed['source_run_id'] == run_id and resumed['state'] == 'done'
    assert resumed['steps'] == [{'step': 1, 'tool': 'list_applications', 'state': 'returned'}]
    assert reopened.get_desktop_run(session_id, run_id) == {**original, 'continuation_id': resumed['id']}

    assistant.text(f'/resume_inventory {run_id}')
    assert assistant._approval is None
    assert calls == [True]


def test_inventory_resume_excludes_general_and_private_runs(conversation):
    assistant = conversation.assistant
    session_id = assistant.session_id
    run_id = conversation.db.start_desktop_run(session_id)
    conversation.db.checkpoint_desktop_step(run_id, 1, 'list_windows', 'returned')
    conversation.db.checkpoint_desktop_step(run_id, 2, 'list_applications', 'pending')
    assistant.text(f'/resume_inventory {run_id}')
    assert assistant._approval is None

    run_id = conversation.db.start_desktop_run(session_id, inventory=('list_windows', 'list_applications'))
    conversation.db.checkpoint_desktop_step(run_id, 1, 'list_windows', 'returned')
    assistant.text(f'/resume_inventory {run_id}')
    token = assistant._approval.token
    conversation.db.update_session(session_id, is_private=True)
    assistant.callback('approve:' + token)
    assert conversation.db.latest_desktop_run(session_id) is None


def test_inventory_can_resume_an_interrupted_continuation_after_reopen(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    session = assistant.session_id
    first = conversation.db.start_desktop_run(session, inventory=('list_windows', 'list_applications'))
    conversation.db.checkpoint_desktop_step(first, 1, 'list_windows', 'returned')
    child = conversation.db.start_desktop_run(session, inventory=('list_applications',), source_run_id=first)
    conversation.db.checkpoint_desktop_step(child, 1, 'list_applications', 'pending')
    assistant.db = ChatDB(conversation.db.path)
    calls = []

    def list_apps():
        calls.append(True)
        active = assistant.db.latest_desktop_run(session)['id']
        assert assistant._inventory_remaining(session, active) == ()
        return {'applications': []}

    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: pytest.fail('repeated the completed read'))
    monkeypatch.setattr(assistant.desktop, 'list_applications', list_apps)
    assistant.text(f'/resume_inventory {child}')
    assert not calls
    token = assistant._approval.token
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert calls == [True]
    latest = assistant.db.latest_desktop_run(session)
    assert latest['source_run_id'] == child and latest['state'] == 'done'
    assistant.text(f"/resume_inventory {latest['id']}")
    assert assistant._approval is None


def test_inventory_stop_after_approval_consumed_prevents_followup(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    session = assistant.session_id
    first = conversation.db.start_desktop_run(session, inventory=('list_windows', 'list_applications'))
    conversation.db.checkpoint_desktop_step(first, 1, 'list_windows', 'returned')
    monkeypatch.setattr(assistant.desktop, 'list_applications', lambda: pytest.fail('read after stop'))
    resume = assistant._resume_inventory

    def stop_before_resume(approval):
        assistant.stop_desktop_task()
        resume(approval)

    monkeypatch.setattr(assistant, '_resume_inventory', stop_before_resume)
    assistant.text(f'/resume_inventory {first}')
    assistant.callback('approve:' + assistant._approval.token)
    assert assistant.db.latest_desktop_run(session)['id'] == first
    assert 'توقفت المتابعة' in conversation.events[-1]['text']


def test_rejected_memory_correction_reports_sensitive_input(conversation):
    conversation.settings.learning_enabled = True
    assistant = conversation.assistant
    assistant.text('/remember فاتورة الكهرباء مستحقة آخر الشهر')
    record = conversation.db.list_memory_items(kind='owner_note')[0]
    assistant.text(f"/correct_note {record['id']} bearer synthetic12345678")
    assert 'لم أحفظ الملاحظة' in conversation.events[-1]['text']
    assert conversation.db.list_memory_items(kind='owner_note')[0]['content'] == record['content']


@pytest.mark.parametrize("prompt", [
    "ممكن تقرالي شو مكتوب بالصفحة اللي فاتحة؟",
    "فرجيني الصفحة اللي قدامي.",
    "إيش مكتوب في الصفحة المفتوحة؟",
])
def test_colloquial_current_page_reads_only_after_approval(conversation, monkeypatch, prompt):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    observed = []

    def browser_command(name, timeout):
        observed.append((name, timeout))
        return {"ok": True, "url": "https://example.test/", "title": "Observed", "text": "Actual page sample"}

    monkeypatch.setattr(assistant.facebook, "browser_bridge",
                        SimpleNamespace(connected=True, execute=browser_command), raising=False)
    assistant.runtime = SimpleNamespace(native_turn=lambda *a, **kw: pytest.fail("sent page result to model"))
    assistant.text(prompt)
    approval = assistant._approval
    assert approval is not None
    assert not observed
    assistant.callback("approve:" + approval.token)
    assert observed == [("active_page", 12)]
    assert "Actual page sample" in conversation.events[-1]["text"]


def test_colloquial_current_page_shortcut_does_not_discard_other_actions():
    from yaa_lite.remote.desktop_intent import direct_task

    assert direct_task("لا تقرا شو مكتوب بالصفحة المفتوحة") is None
    assert direct_task("اقرالي الصفحة المفتوحة وبعدين لخصها") is None
    assert direct_task("كيف أقرأ شو مكتوب بالصفحة المفتوحة؟") is None
    assert direct_task("اللي مكتوب بالصفحة المفتوحة") is None


def test_reviewed_file_operation_records_uncertain_outcome_without_replaying(conversation, tmp_path, monkeypatch):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / 'shared'
    root.mkdir()
    source = root / 'report.txt'
    source.write_text('reviewed file')
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    session = assistant.session_id
    assistant.text('/trash report.txt')
    token = assistant._approval.token

    def stop_after_move(payload):
        current = ChatDB(conversation.db.path).latest_desktop_run(session)
        assert current['steps'] == [{'step': 1, 'tool': 'recycle_file', 'state': 'pending'}]
        source.rename(root / 'moved.txt')
        raise OSError('simulated interruption')

    monkeypatch.setattr(assistant.files, 'move_file_to_recovery', stop_after_move)
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    stored = ChatDB(conversation.db.path).latest_desktop_run(session)
    assert stored['state'] == 'unverified'
    assert stored['steps'] == [{'step': 1, 'tool': 'recycle_file', 'state': 'unknown'}]
    assistant.text(f"/resume_inventory {stored['id']}")
    assert assistant._approval is None
    assert (root / 'moved.txt').exists() and not source.exists()


@pytest.mark.parametrize('same_file', [False, True])
def test_verify_move_waits_for_review_and_leaves_files_unchanged(conversation, tmp_path, monkeypatch, same_file):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / 'shared'
    root.mkdir()
    source, target = root / 'file one.txt', root / 'file two.txt'
    source.write_bytes(b'same bytes')
    target.write_bytes(b'same bytes')
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    executed = []
    inspect = assistant.files.reconcile_move

    def inspect_after_approval(*paths, **options):
        executed.append(paths)
        return inspect(*paths, **options)

    monkeypatch.setattr(assistant.files, 'reconcile_move', inspect_after_approval)
    target_name = source.name if same_file else target.name
    assistant.text(f'/verify_move {source.name} | {target_name}')
    assert assistant._approval and not executed
    approval = assistant._approval.token
    assistant.callback('approve:' + approval)
    assistant.callback('approve:' + approval)
    assert executed == [(source.name, target_name)]
    expected = 'الملف نفسه' if same_file else 'محتواهما متطابق'
    assert expected in conversation.events[-1]['text']
    assert source.read_bytes() == target.read_bytes() == b'same bytes'


@pytest.mark.parametrize('replace_image', [False, True])
def test_read_image_requires_approval_and_keeps_recognized_text_out_of_memory(
        conversation, tmp_path, monkeypatch, replace_image):
    from yaa_lite.remote.files import RemoteFiles
    from yaa_lite.vision import local_ocr

    root = tmp_path / 'shared'
    root.mkdir()
    image = root / 'selected image.png'
    image.write_bytes(b'first version')
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    observed = []

    def recognize(data, *, language):
        observed.append((data, language))
        return 'untrusted OCR marker'

    monkeypatch.setattr(local_ocr, 'recognize_image', recognize)
    assistant.text('/read_image selected image.png | eng')
    assert not observed and assistant._approval.kind == 'read_image'
    token = assistant._approval.token
    if replace_image:
        image.write_bytes(b'new version with different size')
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    if replace_image:
        assert not observed
        assert 'تغيّرت الصورة' in conversation.events[-1]['text']
    else:
        assert observed == [(b'first version', 'eng')]
        assert 'untrusted OCR marker' in conversation.events[-1]['text']
    messages = conversation.db.recent_messages('hammer', session_id=assistant.session_id)
    assert 'untrusted OCR marker' not in repr(messages)


@pytest.mark.parametrize('first_step_ok', [True, False])
def test_saved_inventory_skill_requires_separate_approval_and_records_only_verified_runs(
        conversation, monkeypatch, first_step_ok):
    assistant = conversation.assistant
    conversation.settings.learning_enabled = True
    conversation.settings.remote_desktop_enabled = True
    calls = []

    def windows():
        calls.append('windows')
        return {'windows': [{'title': 'private inventory sample'}]} if first_step_ok else {'ok': False}

    monkeypatch.setattr(assistant.desktop, 'list_windows', windows)
    monkeypatch.setattr(assistant.desktop, 'list_applications',
                        lambda: calls.append('apps') or {'applications': [{'name': 'Calculator'}]})
    session = assistant.session_id
    assistant.text('/save_skill inventory')
    assert not calls and not conversation.db.reviewed_skills(session)
    assistant.callback('approve:' + assistant._approval.token)
    assert conversation.db.reviewed_skills(session)[0]['successful_runs'] == 0
    assistant.text('/run_skill inventory')
    assert not calls and assistant._approval.kind == 'run_skill'
    token = assistant._approval.token
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert calls == (['windows', 'apps'] if first_step_ok else ['windows'])
    run = ChatDB(conversation.db.path).latest_desktop_run(session)
    assert [step['state'] for step in run['steps']] == (
        ['returned', 'returned'] if first_step_ok else ['rejected', 'skipped'])
    evidence = conversation.db.reviewed_skills(session)[0]
    assert evidence['successful_runs'] == int(first_step_ok)
    assert evidence['last_window_count'] is None
    assert 'private inventory sample' not in repr(conversation.db.recent_messages('hammer', session_id=session))


def test_explicit_read_plan_recovers_the_entire_unfinished_suffix(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    windows = 'list_windows'
    apps = 'list_applications'
    calls = []
    monkeypatch.setattr(assistant.desktop, windows, lambda: calls.append(windows) or {'windows': []})
    monkeypatch.setattr(assistant.desktop, apps, lambda: calls.append(apps) or {'applications': []})

    assistant.text('/read_plan windows delete apps')
    assert assistant._approval is None
    assistant.text('/read_plan windows apps windows')
    token = assistant._approval.token
    assert not calls
    assistant.callback('approve:' + token)
    assert calls == [windows, apps, windows]
    assert conversation.db.latest_desktop_run(assistant.session_id)['state'] == 'done'

    run_id = conversation.db.start_desktop_run(assistant.session_id, inventory=(windows, apps, windows))
    conversation.db.checkpoint_desktop_step(run_id, 1, windows, 'returned')
    conversation.db.checkpoint_desktop_step(run_id, 2, apps, 'pending')
    assistant.db = ChatDB(conversation.db.path)
    calls.clear()
    assistant.text(f'/resume_inventory {run_id}')
    token = assistant._approval.token
    assert not calls
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert calls == [apps, windows]
    continuation = assistant.db.latest_desktop_run(assistant.session_id)
    assert continuation['source_run_id'] == run_id
    assert [step['state'] for step in continuation['steps']] == ['returned', 'returned']


def test_memory_views_do_not_copy_note_into_chat_history(conversation):
    assistant = conversation.assistant
    conversation.settings.learning_enabled = True
    note = 'private-blue-memo-357'
    assistant.text(f'/remember {note}')
    assistant.text('/memory')
    assert note in conversation.events[-1]['text']
    assistant.text('/memory private')
    assert note in conversation.events[-1]['text']
    with conversation.db._connect() as db:
        assert db.execute('SELECT count(*) FROM messages WHERE content LIKE ?', (f'%{note}%',)).fetchone()[0] == 0


def test_inventory_skill_evidence_requires_a_completed_in_session_run(conversation):
    db = conversation.db
    session_id = conversation.assistant.session_id
    db.save_reviewed_skill(session_id, 'inventory', 1)
    run = db.start_desktop_run(session_id, inventory=('list_windows', 'list_applications'))
    db.checkpoint_desktop_step(run, 1, 'list_windows', 'returned')
    db.finish_desktop_run(run, 'done')
    db.record_reviewed_skill_success(session_id, 'inventory', 1, completed_run_id=run)
    assert db.reviewed_skills(session_id)[0]['successful_runs'] == 0


def test_versioned_read_skill_reviews_exact_arguments_and_records_verified_completion(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.learning_enabled = True
    calls = []
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: calls.append('windows') or {'windows': []})
    monkeypatch.setattr(assistant.desktop, 'list_applications', lambda: calls.append('apps') or {'applications': []})

    assistant.text('/save_skill read_plan')
    assistant.callback('approve:' + assistant._approval.token)
    assert not calls
    assistant.text('/run_skill read_plan apps windows apps')
    assert 'اختصارات' in conversation.events[-1]['text']
    assert not calls
    token = assistant._approval.token
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert calls == ['apps', 'windows', 'apps']

    row = conversation.db.reviewed_skills(assistant.session_id)[0]
    assert row['name'] == 'read_plan' and row['version'] == 2 and row['successful_runs'] == 1
    assistant.text('/skills')
    assert row['last_verified_at'] in conversation.events[-1]['text']


def test_explicit_read_plan_stops_remaining_reads_when_consent_is_revoked(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True

    def read_windows():
        conversation.settings.remote_desktop_enabled = False
        return {'windows': []}

    monkeypatch.setattr(assistant.desktop, 'list_windows', read_windows)
    monkeypatch.setattr(assistant.desktop, 'list_applications', lambda: pytest.fail('read after revocation'))
    assistant.text('/read_plan windows apps')
    assistant.callback('approve:' + assistant._approval.token)
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run['state'] == 'stopped'
    assert [step['state'] for step in run['steps']] == ['returned', 'skipped']


def test_spoken_inventory_uses_the_reviewed_read_executor(conversation, monkeypatch):
    assistant = conversation.assistant
    session_id = assistant.session_id
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    title = 'private window title'
    def read_windows():
        conversation.settings.remote_desktop_enabled = False
        return {'windows': [{'title': title}]}

    monkeypatch.setattr(assistant.desktop, 'list_windows', read_windows)
    monkeypatch.setattr(assistant.desktop, 'list_applications', lambda: pytest.fail('read after consent was revoked'))
    assistant.text('اعرض النوافذ، ثم اعرض البرامج المثبتة')
    assert assistant._approval.kind == 'run_read_plan'
    assistant.callback('approve:' + assistant._approval.token)
    run = conversation.db.latest_desktop_run(session_id)
    assert run['state'] == 'stopped'
    assert [step['state'] for step in run['steps']] == ['returned', 'skipped']
    assert title not in repr(conversation.db.recent_messages('hammer', session_id=session_id))


def test_caught_desktop_interruption_finalizes_uncertain_run(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True

    def interrupted(*args, checkpoint, **kwargs):
        checkpoint(1, 'type_text', 'pending')
        raise RuntimeError('simulated interruption')

    monkeypatch.setattr('yaa_lite.remote.desktop_agent.run_desktop_task', interrupted)
    assistant.text('/computer اكتب النص في النافذة الظاهرة')
    assistant.callback('approve:' + assistant._approval.token)

    run = ChatDB(conversation.db.path).latest_desktop_run(assistant.session_id)
    assert run['state'] == 'unverified'
    assert run['steps'] == [{'step': 1, 'tool': 'type_text', 'state': 'pending'}]
    assert any(event.get('progress', {}).get('state') == 'unverified' for event in conversation.events)


@pytest.mark.parametrize('saved_skill', [False, True])
def test_inventory_checks_originating_permission_before_next_step(conversation, monkeypatch, saved_skill):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    conversation.settings.learning_enabled = True

    def read_windows():
        if saved_skill:
            conversation.settings.learning_enabled = False
        else:
            conversation.settings.remote_ai_enabled = False
        return {'windows': []}

    monkeypatch.setattr(assistant.desktop, 'list_windows', read_windows)
    monkeypatch.setattr(assistant.desktop, 'list_applications', lambda: pytest.fail('read after permission revocation'))
    if saved_skill:
        assistant.text('/save_skill read_plan')
        assistant.callback('approve:' + assistant._approval.token)
        assistant.text('/run_skill read_plan windows apps')
    else:
        assistant.text('/read_plan windows apps')
    assistant.callback('approve:' + assistant._approval.token)

    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run['state'] == 'stopped'
    assert [step['state'] for step in run['steps']] == ['returned', 'skipped']


@pytest.mark.parametrize('interrupt', ['stop', 'new_chat', 'revoke'])
def test_verify_move_discards_stale_result(conversation, monkeypatch, interrupt):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True

    def reconcile(*paths, cancelled):
        assert not cancelled()
        if interrupt == 'stop':
            assistant.stop_desktop_task()
            assistant.desktop.cancel.clear()
        elif interrupt == 'new_chat':
            assistant.text('/new')
        else:
            conversation.settings.remote_desktop_enabled = False
        assert cancelled()
        return {'state': 'destination_only'}

    monkeypatch.setattr(assistant.files, 'reconcile_move', reconcile)
    assistant.text('/verify_move source.txt | destination.txt')
    assistant.callback('approve:' + assistant._approval.token)
    assert all('وجدت ملف الوجهة' not in event['text'] for event in conversation.events)


def test_recheck_application_count_does_not_change_task_or_persist_names(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    session_id = assistant.session_id
    run_id = conversation.db.start_desktop_run(session_id)
    conversation.db.checkpoint_desktop_step(run_id, 1, 'list_applications', 'pending')
    old_run = conversation.db.get_desktop_run(session_id, run_id)
    monkeypatch.setattr(assistant.desktop, 'list_applications', lambda: {
        'applications': [{'name': 'private shortcut'}], 'next_offset': 25,
    })

    assistant.text(f'/task_status {run_id}')
    assert '/recheck_task' in conversation.events[-1]['text']
    assistant.text(f'/recheck_task {run_id} 1')
    assert 'الآن: 1' in conversation.events[-1]['text']
    assert 'جزئي' in conversation.events[-1]['text']
    assert 'private shortcut' not in repr(conversation.events)
    assert conversation.db.get_desktop_run(session_id, run_id) == old_run


def test_stop_after_file_checkpoint_prevents_approved_move(conversation, tmp_path, monkeypatch):
    from yaa_lite.remote.files import RemoteFiles

    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    source = tmp_path / 'report.txt'
    source.write_text('sample')
    assistant.files = RemoteFiles(tmp_path)
    checkpoint = conversation.db.checkpoint_desktop_step

    def stop_at_checkpoint(run_id, step, tool, state):
        saved = checkpoint(run_id, step, tool, state)
        if state == 'pending':
            assistant.stop_desktop_task()
        return saved

    monkeypatch.setattr(conversation.db, 'checkpoint_desktop_step', stop_at_checkpoint)
    assistant.text('/trash report.txt')
    assistant.callback('approve:' + assistant._approval.token)
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run['state'] == 'stopped'
    assert run['steps'][0]['state'] == 'skipped'
    assert source.read_text() == 'sample'


@pytest.mark.parametrize('interrupt', ['new_chat', 'stop', 'revoke'])
def test_completed_move_does_not_publish_to_stale_session(conversation, tmp_path, monkeypatch, interrupt):
    from yaa_lite.remote.files import RemoteFiles

    assistant = conversation.assistant
    session_id = assistant.session_id
    conversation.settings.remote_desktop_enabled = True
    source = tmp_path / 'example.txt'
    source.write_text('sample')
    assistant.files = RemoteFiles(tmp_path)
    move = assistant.files.move_file_to_recovery

    def finish_after_interrupt(preview):
        outcome = move(preview)
        if interrupt == 'new_chat':
            assistant.text('/new')
        elif interrupt == 'stop':
            assistant.stop_desktop_task()
        else:
            conversation.settings.remote_desktop_enabled = False
        return outcome

    monkeypatch.setattr(assistant.files, 'move_file_to_recovery', finish_after_interrupt)
    assistant.text('/trash example.txt')
    assistant.callback('approve:' + assistant._approval.token)
    run = conversation.db.latest_desktop_run(session_id)
    assert run['state'] == 'done'
    assert run['steps'][0]['state'] == 'returned'
    assert not source.exists()
    assert all('للاسترجاع أرسل' not in event['text'] for event in conversation.events)


def test_recheck_suppresses_observation_after_desktop_permission_is_revoked(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    session_id = assistant.session_id
    run_id = conversation.db.start_desktop_run(session_id)
    conversation.db.checkpoint_desktop_step(run_id, 1, 'list_windows', 'pending')

    def list_windows(*, refresh_targets):
        conversation.settings.remote_desktop_enabled = False
        return {'windows': [{'title': 'window'}]}

    monkeypatch.setattr(assistant.desktop, 'list_windows', list_windows)
    assistant.text(f'/recheck_task {run_id} 1')
    assert all('عدد النوافذ المرصودة الآن' not in event['text'] for event in conversation.events)
    assert conversation.db.get_desktop_run(session_id, run_id)['steps'][0]['state'] == 'pending'

@pytest.mark.parametrize('interruption', ['stop', 'desktop', 'learning', 'new_chat'])
def test_window_count_skill_drops_observation_after_interruption(conversation, monkeypatch, interruption):
    assistant = conversation.assistant
    session_id = assistant.session_id
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.learning_enabled = True
    assistant.text('/save_skill count_windows')
    assistant.callback('approve:' + assistant._approval.token)

    def windows(**kwargs):
        if interruption == 'stop':
            assistant.stop_desktop_task()
            assistant.desktop.cancel.clear()
        elif interruption == 'desktop':
            conversation.settings.remote_desktop_enabled = False
        elif interruption == 'learning':
            conversation.settings.learning_enabled = False
        else:
            assistant.text('/new')
        return {'windows': [{'title': 'private observation'}]}

    monkeypatch.setattr(assistant.desktop, 'list_windows', windows)
    assistant.text('/run_skill count_windows')
    assistant.callback('approve:' + assistant._approval.token)
    assert conversation.db.reviewed_skills(session_id)[0]['successful_runs'] == 0
    assert all('عدد نوافذ Windows المرصودة الآن:' not in event['text'] for event in conversation.events)


@pytest.mark.parametrize('saved_skill', [False, True])
def test_final_inventory_read_revocation_does_not_publish_or_certify(conversation, monkeypatch, saved_skill):
    assistant = conversation.assistant
    session_id = assistant.session_id
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    conversation.settings.learning_enabled = True
    secret = 'private-final-shortcut-394'
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: {'windows': []})

    def applications():
        conversation.settings.remote_desktop_enabled = False
        return {'applications': [{'name': secret}]}

    monkeypatch.setattr(assistant.desktop, 'list_applications', applications)
    if saved_skill:
        assistant.text('/save_skill read_plan')
        assistant.callback('approve:' + assistant._approval.token)
        assistant.text('/run_skill read_plan windows apps')
    else:
        assistant.text('/read_plan windows apps')
    assistant.callback('approve:' + assistant._approval.token)

    run = conversation.db.latest_desktop_run(session_id)
    assert run['state'] == 'stopped'
    assert [step['state'] for step in run['steps']] == ['returned', 'returned']
    assert all(secret not in event['text'] for event in conversation.events)
    if saved_skill:
        assert conversation.db.reviewed_skills(session_id)[0]['successful_runs'] == 0


def test_active_window_read_plan_recovery_and_privacy(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    calls = []
    secret = 'private-active-window-content-933'
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: calls.append('windows') or {'windows': []})
    monkeypatch.setattr(assistant.desktop, 'observe', lambda: calls.append('active') or {
        'window': secret, 'elements': [{'id': 'target', 'name': secret}]})
    assistant.text('/read_plan windows active')
    assert not calls
    assistant.callback('approve:' + assistant._approval.token)
    assert calls == ['windows', 'active']
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run['state'] == 'done'
    assert run['steps'][-1] == {'step': 2, 'tool': 'observe_desktop', 'state': 'returned'}
    assert 'عدد عناصر الواجهة المرصودة' in conversation.events[-1]['text']
    assert all(secret not in event['text'] for event in conversation.events)

    pending = conversation.db.start_desktop_run(assistant.session_id, inventory=('list_windows', 'observe_desktop'))
    conversation.db.checkpoint_desktop_step(pending, 1, 'list_windows', 'returned')
    assistant.db = ChatDB(conversation.db.path)
    calls.clear()
    assistant.text(f'/resume_inventory {pending}')
    assert not calls
    assistant.callback('approve:' + assistant._approval.token)
    assert calls == ['active']
    resumed = assistant.db.latest_desktop_run(assistant.session_id)
    assert resumed['source_run_id'] == pending and resumed['state'] == 'done'
    assistant.text(f'/recheck_task {resumed["id"]} 1')
    assert calls == ['active', 'active']
    assert 'عدد عناصر الواجهة المرصودة الآن: 1' in conversation.events[-1]['text']
    assert all(secret not in event['text'] for event in conversation.events)


def test_expanded_read_skill_requires_version_review(conversation, monkeypatch):
    assistant = conversation.assistant
    session = assistant.session_id
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.learning_enabled = True
    conversation.db.save_reviewed_skill(session, 'read_plan', 1)
    calls = []
    monkeypatch.setattr(assistant.desktop, 'observe', lambda: calls.append('active') or {'elements': []})
    assistant.text('/run_skill read_plan active active')
    assert assistant._approval is None and not calls
    assistant.text('/save_skill read_plan')
    assistant.callback('approve:' + assistant._approval.token)
    assistant.text('/run_skill read_plan active active')
    assert not calls
    assistant.callback('approve:' + assistant._approval.token)
    assert calls == ['active', 'active']
    row = conversation.db.reviewed_skills(session)[0]
    assert row['version'] == 2 and row['successful_runs'] == 1


def test_malformed_active_window_read_stops_plan(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    monkeypatch.setattr(assistant.desktop, 'observe', lambda: {'elements': 'not an observation'})
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: pytest.fail('read after failure'))
    assistant.text('/read_plan active windows')
    assistant.callback('approve:' + assistant._approval.token)
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run['state'] == 'failed'
    assert [s['state'] for s in run['steps']] == ['rejected', 'skipped']


def test_episode_view_is_bounded_session_scoped_and_not_copied_to_chat(conversation):
    assistant = conversation.assistant
    db = conversation.db
    session = assistant.session_id
    other = db.create_session('hammer')
    other_run = db.start_desktop_run(other)
    first = db.start_desktop_run(session, inventory=('list_windows', 'list_applications'))
    db.checkpoint_desktop_step(first, 1, 'list_windows', 'returned')
    db.finish_desktop_run(first, 'stopped')
    second = db.start_desktop_run(session, inventory=('list_applications',), source_run_id=first)
    db.checkpoint_desktop_step(second, 1, 'list_applications', 'returned')
    db.finish_desktop_run(second, 'done')
    reopened = ChatDB(db.path)
    assert reopened.recent_desktop_episodes(session, limit=1)[0]['id'] == second
    rows = reopened.recent_desktop_episodes(session)
    assert [row['id'] for row in rows] == [second, first]
    assert rows[0]['source_run_id'] == first and rows[0]['returned_count'] == 1
    assert all(row['started_at'] and row['finished_at'] for row in rows)
    assert other_run not in [row['id'] for row in rows]

    conversation.settings.learning_enabled = False
    assistant.text('/episodes')
    assert 'غير متاح' in conversation.events[-1]['text']
    conversation.settings.learning_enabled = True
    assistant.text('/episodes 1')
    assert f'#{second} —' in conversation.events[-1]['text']
    assert f'متابعة #{first}' in conversation.events[-1]['text']
    assert 'سجل تجارب الكمبيوتر' not in repr(db.recent_messages('hammer', session_id=session))
    assistant.text('/episodes completed 1')
    assert f'#{second} —' in conversation.events[-1]['text']
    assert f'#{first} —' not in conversation.events[-1]['text']
    assistant.text('/episodes review')
    assert f'#{first} —' in conversation.events[-1]['text']
    assert f'#{second} —' not in conversation.events[-1]['text']
    assistant.text('/episodes 999')
    assert '1 إلى 20' in conversation.events[-1]['text']
    db.update_session(session, memory_enabled=False)
    assert reopened.recent_desktop_episodes(session) == []
    db.update_session(session, memory_enabled=True)
    db.update_session(session, is_private=True)
    assert reopened.recent_desktop_episodes(session) == []
    db.update_session(session, is_private=False)
    assert reopened.recent_desktop_episodes(session) == []


def test_episode_migration_does_not_invent_historical_timestamps(conversation):
    import sqlite3
    db = conversation.db
    session = conversation.assistant.session_id
    old = db.start_desktop_run(session)
    db.finish_desktop_run(old, 'done')
    with sqlite3.connect(db.path) as legacy:
        legacy.execute('ALTER TABLE desktop_runs DROP COLUMN started_at')
        legacy.execute('ALTER TABLE desktop_runs DROP COLUMN finished_at')
    reopened = ChatDB(db.path)
    row = reopened.recent_desktop_episodes(session)[0]
    assert row['id'] == old and row['started_at'] is None and row['finished_at'] is None
    fresh = reopened.start_desktop_run(session)
    reopened.finish_desktop_run(fresh, 'done')
    row = reopened.recent_desktop_episodes(session)[0]
    assert row['id'] == fresh and row['started_at'] and row['finished_at']


def test_graph_command_requires_review_and_recovers_only_unfinished_nodes(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    calls = []
    def windows():
        calls.append("windows")
        return {"ok": False}
    monkeypatch.setattr(assistant.desktop, "list_windows", windows)
    monkeypatch.setattr(assistant.desktop, "list_applications", lambda: calls.append("apps") or {"applications": []})
    monkeypatch.setattr(assistant.desktop, "observe", lambda: calls.append("active") or {"elements": []})
    assistant.text("/read_graph a:windows b:apps:a c:active")
    assert not calls and assistant._approval.kind == "run_read_graph"
    assistant.callback("approve:" + assistant._approval.token)
    assert calls == ["windows", "active"]
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run["state"] == "failed"
    assert [step["state"] for step in run["steps"]] == ["rejected", "skipped", "returned"]
    monkeypatch.setattr(assistant.desktop, "list_windows", lambda: calls.append("windows") or {"windows": []})
    assistant.text("/resume_graph " + str(run["id"]))
    assert calls == ["windows", "active"]
    assistant.callback("approve:" + assistant._approval.token)
    assert calls == ["windows", "active", "windows", "apps"]
    assert conversation.db.latest_desktop_run(assistant.session_id)["state"] == "done"


def test_uncertain_desktop_mutation_requires_explicit_owner_reconciliation(conversation):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    session = assistant.session_id
    run_id = conversation.db.start_desktop_run(session)
    conversation.db.checkpoint_desktop_step(run_id, 1, "copy_file", "unknown")

    assistant.text(f"/resolve_action {run_id} 1 completed")
    approval = assistant._approval
    assert approval is not None
    assert approval.kind == "resolve_desktop_action"
    assert "لن ينفّذ هذا التأكيد أي إجراء" in conversation.events[-1]["text"]
    assert conversation.db.unresolved_desktop_mutation(session)["run_id"] == run_id

    assistant.callback("approve:" + approval.token)
    stored = conversation.db.get_desktop_run(session, run_id)
    assert stored["steps"][0]["state"] == "returned"
    assert conversation.db.unresolved_desktop_mutation(session) is None
    assert "لم أعد تنفيذ الإجراء" in conversation.events[-1]["text"]


def test_uncertain_read_observation_cannot_be_manually_reconciled_as_a_write(conversation):
    assistant = conversation.assistant
    session = assistant.session_id
    run_id = conversation.db.start_desktop_run(session)
    conversation.db.checkpoint_desktop_step(run_id, 1, "list_windows", "unknown")

    assistant.text(f"/resolve_action {run_id} 1 completed")
    assert assistant._approval is None
    assert "لم أجد خطوة كتابة" in conversation.events[-1]["text"]
    assert conversation.db.get_desktop_run(session, run_id)["steps"][0]["state"] == "unknown"


def test_natural_language_read_graph_is_previewed_and_runs_only_after_approval(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    calls = []

    class PlannerRuntime:
        using_local_model = True

        def native_turn(self, profile, messages, **kwargs):
            assert profile is not None
            assert len(kwargs["tools"]) == 1
            schema = kwargs["tools"][0]["function"]
            assert schema["name"] == "prepare_read_graph"
            return {"tool_calls": [{
                "name": "prepare_read_graph",
                "arguments": {"nodes": [
                    {"key": "windows", "tool": "windows"},
                    {"key": "tabs", "tool": "tabs", "depends_on": ["windows"]},
                    {"key": "files", "tool": "files"},
                ]},
            }]}

    assistant.runtime = PlannerRuntime()
    monkeypatch.setattr(assistant.desktop, "list_windows",
                        lambda: calls.append("windows") or {"windows": [{"title": "نافذة الاختبار"}]})
    monkeypatch.setattr(assistant.desktop, "list_browser_tabs",
                        lambda: calls.append("tabs") or {"tabs": [{"title": "تبويب الاختبار", "url": "https://private.invalid"}]})
    monkeypatch.setattr(assistant.files, "listing",
                        lambda relative: calls.append("files") or {"entries": [
                            {"name": "report.txt", "path": "private/report.txt", "directory": False, "size": 10}
                        ]})

    assistant.text("ورجيني النوافذ المفتوحة والتبويبات والملفات")
    approval = assistant._approval
    assert approval is not None and approval.kind == "run_read_graph"
    assert not calls
    assert "خطة قراءة مقترحة" in conversation.events[-1]["text"]
    assert "قد تنتقل نافذة المتصفح" in conversation.events[-1]["text"]

    assistant.callback("approve:" + approval.token)
    assert calls == ["windows", "tabs", "files"]
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run["kind"] == "read_graph" and run["state"] == "done"
    result = conversation.events[-1]["text"]
    assert "نافذة الاختبار" in result and "تبويب الاختبار" in result and "report.txt" in result
    assert "private.invalid" not in result and "private/report.txt" not in result


def test_mixed_workflow_rejects_a_read_only_model_proposal_without_fallback(conversation):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True

    class PlannerRuntime:
        def native_turn(self, profile, messages, **kwargs):
            schema = kwargs["tools"][0]["function"]
            assert schema["name"] == "prepare_mixed_workflow"
            return {"tool_calls": [{
                "name": "prepare_read_graph",
                "arguments": {"nodes": [{"key": "files", "tool": "files"}]},
            }]}

    assistant.runtime = PlannerRuntime()
    assistant.text("اعرض الملفات ثم انسخ ملفاً إلى مجلد آخر")
    assert assistant._approval is None
    assert "لم أبدأ أي قراءة أو كتابة" in conversation.events[-1]["text"]


def test_read_graph_candidate_requires_clear_current_state_intent():
    from yaa_lite.remote.service import _read_graph_candidate

    assert _read_graph_candidate("show me the open tabs")
    assert _read_graph_candidate("ورجيني النوافذ المفتوحة")
    assert _read_graph_candidate("ورجيني الملفات بس")
    assert _read_graph_candidate("شو النوافذ المفتوحة عندي")
    assert _read_graph_candidate("what tabs are currently open")
    assert not _read_graph_candidate("don't show me the files")
    assert not _read_graph_candidate("ورجيني النوافذ ولا تعرض الملفات")
    assert not _read_graph_candidate("اعرض النوافذ وما تعرض الملفات")
    assert not _read_graph_candidate("show tabs but don't open a browser")
    assert not _read_graph_candidate("show tabs and do not open a browser")
    assert not _read_graph_candidate("show tabs but not browser tabs")
    assert not _read_graph_candidate("show tabs and don't open a browser")
    assert not _read_graph_candidate("show tabs but do not launch a browser")
    assert not _read_graph_candidate("show tabs but never open a browser")
    assert not _read_graph_candidate("show tabs and open a browser")
    assert not _read_graph_candidate("افتح المتصفح واعرض التبويبات")
    assert not _read_graph_candidate("شو يعني نافذة الكمبيوتر")
    assert not _read_graph_candidate("what is a desktop window")
    assert not _read_graph_candidate("which file format is best")
    assert not _read_graph_candidate("show tabs but not files")
    assert not _read_graph_candidate("show tabs except private tabs")
    assert not _read_graph_candidate("اعرض التبويبات بس مش الملفات")


def test_file_action_graph_is_previewed_before_mutation_and_runs_after_approval(conversation, tmp_path):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "report.txt").write_text("owner-approved content", encoding="utf-8")
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True

    plan = {"nodes": [
        {"key": "archive", "tool": "create_folder", "parent": "", "name": "archive"},
        {"key": "copy", "tool": "copy_file", "source": "report.txt",
         "destination_from": "archive", "depends_on": ["archive"]},
    ]}

    class PlannerRuntime:
        def native_turn(self, *args, **kwargs):
            return {"tool_calls": [{
                "name": "prepare_file_action_graph",
                "arguments": plan,
            }]}

    assistant.runtime = PlannerRuntime()
    assistant.text("create a folder named archive and copy file report.txt into it")

    assert assistant._approval is not None
    assert assistant._approval.kind == "run_file_action_graph"
    assert "archive/report.txt" in conversation.events[-1]["text"]
    assert not (root / "archive").exists()

    token = assistant._approval.token
    assistant.callback("approve:" + token)

    assert assistant._approval is None
    assert (root / "archive" / "report.txt").read_text(encoding="utf-8") == "owner-approved content"
    assert "اكتملت خطة الملفات" in conversation.events[-1]["text"]


def test_file_action_graph_rejects_a_move_when_owner_requested_copy(conversation, tmp_path):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "report.txt").write_text("keep original", encoding="utf-8")
    (root / "archive").mkdir()
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True

    class PlannerRuntime:
        def native_turn(self, *args, **kwargs):
            return {"tool_calls": [{
                "name": "prepare_file_action_graph",
                "arguments": {"nodes": [
                    {"key": "move", "tool": "move_file", "source": "report.txt",
                     "destination_folder": "archive"}
                ]},
            }]}

    assistant.runtime = PlannerRuntime()
    assistant.text("copy file report.txt to folder archive")

    assert assistant._approval is None
    assert (root / "report.txt").read_text(encoding="utf-8") == "keep original"
    assert not (root / "archive" / "report.txt").exists()
    assert "لم أنفذ أي تغيير" in conversation.events[-1]["text"]


@pytest.mark.parametrize("reconcile", [False, True])
def test_file_action_resume_previews_only_remaining_steps_and_cleans_payload_on_success(
    conversation, tmp_path, reconcile
):
    from yaa_lite.remote.files import RemoteFiles
    from yaa_lite.remote.file_action_graph import capture_output_evidence, parse_model_graph
    from yaa_lite.security.manager import SecurityManager

    root = tmp_path / "shared-resume"
    root.mkdir()
    (root / "report.txt").write_text("owner-approved content", encoding="utf-8")
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic test passphrase")
    conversation.db.attach_security(security)

    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    session_id = assistant.session_id
    nodes = parse_model_graph({"nodes": [
        {"key": "archive", "tool": "create_folder", "parent": "", "name": "archive"},
        {"key": "copy", "tool": "copy_file", "source": "report.txt",
         "destination_from": "archive", "depends_on": ["archive"]},
    ]})
    source_id = conversation.db.start_file_action_graph_run(session_id, nodes)
    assert source_id is not None
    assert conversation.db.get_file_action_graph_resume(session_id, source_id) is not None

    assert conversation.db.checkpoint_desktop_step(source_id, 1, "create_folder", "pending")
    if reconcile:
        assert conversation.db.checkpoint_desktop_step(source_id, 1, "create_folder", "unknown")
        conversation.db.finish_desktop_run(source_id, "unverified")
        assistant.text(f"/resolve_action {source_id} 1 completed")
        assistant.callback("approve:" + assistant._approval.token)
        assert conversation.db.unresolved_desktop_mutation(session_id)["state"] == "unknown"
        assert "لم أستطع تثبيت" in conversation.events[-1]["text"]
    (root / "archive").mkdir()
    evidence = capture_output_evidence(assistant.files, nodes[0], "archive")
    if reconcile:
        assistant.text(f"/resolve_action {source_id} 1 completed")
        assistant.callback("approve:" + assistant._approval.token)
        saved = conversation.db.get_file_action_graph_resume(session_id, source_id)
        assert saved["evidence"] == {"archive": evidence}
        assert "بصمة" in conversation.events[-1]["text"]
        assert not conversation.db.checkpoint_file_action_step(
            source_id, 1, "create_folder", evidence, reconcile=True)
        (root / "archive").rename(root / "original")
        (root / "archive").mkdir()
        assistant.text(f"/resume_file_plan {source_id}")
        assert assistant._approval is None
        assert "لم أستأنف" in conversation.events[-1]["text"]
        (root / "archive").rename(root / "replacement")
        (root / "original").rename(root / "archive")
    else:
        assert conversation.db.checkpoint_file_action_step(source_id, 1, "create_folder", evidence)
        conversation.db.finish_desktop_run(source_id, "stopped")

    assistant.text(f"/resume_file_plan {source_id}")

    approval = assistant._approval
    assert approval is not None and approval.kind == "run_file_action_graph"
    assert approval.payload[2] == source_id
    assert len(approval.payload[1]) == 1
    assert approval.payload[1][0].tool == "copy_file"
    assert not (root / "archive" / "report.txt").exists()

    assistant.callback("approve:" + approval.token)

    assert (root / "archive" / "report.txt").read_text(encoding="utf-8") == "owner-approved content"
    child = conversation.db.get_desktop_run(session_id)
    assert child["kind"] == "file_action_graph"
    assert child["source_run_id"] == source_id
    assert child["state"] == "done"
    assert conversation.db.get_desktop_run(session_id, source_id)["continuation_id"] == child["id"]
    assert conversation.db.get_file_action_graph_resume(session_id, source_id) is None
    assert conversation.db.get_file_action_graph_resume(session_id, child["id"]) is None


def test_mixed_workflow_request_requires_both_explicit_read_and_supported_write():
    from yaa_lite.remote.service import _mixed_workflow_request

    request = _mixed_workflow_request(
        "show me the files, create a folder named archive and copy file report.txt into it"
    )
    assert request == {
        "reads": ("files",),
        "writes": ("create_folder", "copy_file"),
        "unsupported": False,
    }
    assert _mixed_workflow_request("show me the files") is None
    assert _mixed_workflow_request("copy file report.txt into archive") is None
    windows_only = _mixed_workflow_request(
        "show open windows, create folder archive and copy file report.txt"
    )
    assert windows_only["reads"] == ("windows",)
    rejected = _mixed_workflow_request("show files and copy file report.txt then delete the source")
    assert rejected is not None and rejected["unsupported"] is True
    assert _mixed_workflow_request("don't show files and copy a file") is None


def test_natural_mixed_workflow_is_previewed_and_executes_only_after_approval(
    conversation, tmp_path
):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared-mixed"
    root.mkdir()
    (root / "report.txt").write_text("approved mixed source", encoding="utf-8")
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    listing_calls = []
    original_listing = assistant.files.listing

    def listing(relative=""):
        listing_calls.append(relative)
        return original_listing(relative)

    assistant.files.listing = listing
    plan = {"nodes": [
        {"key": "inventory", "kind": "read", "tool": "files", "arguments": {}},
        {"key": "archive", "kind": "file_write", "tool": "create_folder",
         "arguments": {"parent": "", "name": "archive"}, "depends_on": ["inventory"]},
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "report.txt", "destination_from": "archive"},
         "depends_on": ["archive"]},
    ]}

    class PlannerRuntime:
        using_local_model = True

        def native_turn(self, profile, messages, **kwargs):
            schema = kwargs["tools"][0]["function"]
            assert schema["name"] == "prepare_mixed_workflow"
            context = json.loads(messages[-1]["content"])
            assert context["requested_observations"] == ["files"]
            assert context["requested_file_operations"] == ["create_folder", "copy_file"]
            assert any(entry["name"] == "report.txt" for entry in context["inventory"])
            return {"tool_calls": [{
                "name": "prepare_mixed_workflow",
                "arguments": plan,
            }]}

    assistant.runtime = PlannerRuntime()
    assistant.text(
        "show me the files, create a folder named archive and copy file report.txt into it"
    )

    approval = assistant._approval
    assert approval is not None and approval.kind == "run_mixed_workflow_graph"
    assert listing_calls == [""]
    assert not (root / "archive").exists()
    assert "خطة مختلطة مترابطة" in conversation.events[-1]["text"]
    assert "archive/report.txt" in conversation.events[-1]["text"]

    assistant.callback("approve:" + approval.token)

    assert listing_calls == ["", ""]
    assert (root / "archive" / "report.txt").read_text(encoding="utf-8") == "approved mixed source"
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run["kind"] == "mixed_workflow" and run["state"] == "done"
    assert [step["tool"] for step in run["steps"]] == [
        "list_files", "create_folder", "copy_file"
    ]
    assert [step["state"] for step in run["steps"]] == ["returned", "returned", "returned"]
    metadata = json.loads(run["graph_json"])
    assert "report.txt" not in run["graph_json"]
    assert "archive/report.txt" not in run["graph_json"]
    assert all(set(item) == {"key", "kind", "tool", "dependencies"} for item in metadata)
    assert assistant._active_mixed_workflow_runs == set()
    assert "اكتملت الكتابة" in conversation.events[-1]["text"] or "اكتملت الخطة" in conversation.events[-1]["text"]


def test_nested_mixed_workflow_is_previewed_and_runs_after_one_approval(conversation, tmp_path):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared-nested"
    root.mkdir()
    (root / "report.txt").write_text("nested approved source", encoding="utf-8")
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    plan = {"nodes": [
        {"key": "prep", "kind": "group", "steps": [
            {"key": "scan", "kind": "read", "tool": "files", "arguments": {}},
        ]},
        {"key": "work", "kind": "group", "depends_on": ["prep"], "steps": [
            {"key": "fldr", "kind": "file_write", "tool": "create_folder",
             "arguments": {"parent": "", "name": "archive"}},
            {"key": "copy", "kind": "file_write", "tool": "copy_file",
             "arguments": {"source": "report.txt", "destination_from": "fldr"},
             "depends_on": ["fldr"]},
        ]},
    ]}

    class PlannerRuntime:
        using_local_model = True

        def native_turn(self, profile, messages, **kwargs):
            context = json.loads(messages[-1]["content"])
            assert context["requested_observations"] == ["files"]
            assert context["requested_file_operations"] == ["create_folder", "copy_file"]
            return {"tool_calls": [{"name": "prepare_mixed_workflow", "arguments": plan}]}

    assistant.runtime = PlannerRuntime()
    assistant.text(
        "show me the files, create a folder named archive and copy file report.txt into it"
    )

    approval = assistant._approval
    assert approval is not None and approval.kind == "run_mixed_workflow_graph"
    assert not (root / "archive").exists()
    preview = conversation.events[-1]["text"]
    assert "[prep_scan]" in preview and "[work_fldr]" in preview
    assert "archive/report.txt" in preview

    assistant.callback("approve:" + approval.token)

    assert (root / "archive" / "report.txt").read_text(encoding="utf-8") == "nested approved source"
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run["kind"] == "mixed_workflow" and run["state"] == "done"
    assert [step["tool"] for step in run["steps"]] == ["list_files", "create_folder", "copy_file"]
    assert [step["state"] for step in run["steps"]] == ["returned", "returned", "returned"]
    assert assistant._active_mixed_workflow_runs == set()


def test_mixed_workflow_resume_reconciles_completed_write_and_runs_only_remaining_steps(
    conversation, tmp_path
):
    from yaa_lite.agent.workflow_graph import parse_workflow_graph
    from yaa_lite.remote.files import RemoteFiles
    from yaa_lite.security.manager import SecurityManager

    root = tmp_path / "shared-mixed-resume"
    root.mkdir()
    (root / "report.txt").write_text("resume source", encoding="utf-8")
    (root / "archive").mkdir()
    security = SecurityManager(tmp_path / "mixed-security")
    security.setup("synthetic mixed workflow passphrase")
    conversation.db.attach_security(security)

    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    read_calls = []
    original_listing = assistant.files.listing

    def listing(relative=""):
        read_calls.append(relative)
        return original_listing(relative)

    assistant.files.listing = listing
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    session_id = assistant.session_id
    nodes = parse_workflow_graph({"nodes": [
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "report.txt", "destination_from": "archive"},
         "depends_on": ["inventory", "archive"]},
        {"key": "inventory", "kind": "read", "tool": "files", "arguments": {}},
        {"key": "archive", "kind": "file_write", "tool": "create_folder",
         "arguments": {"parent": "", "name": "archive"}},
    ]})
    source_id = conversation.db.start_mixed_workflow_run(session_id, nodes)
    assert source_id is not None
    assert conversation.db.checkpoint_desktop_step(source_id, 1, "list_files", "pending")
    assert conversation.db.checkpoint_desktop_step(source_id, 1, "list_files", "returned")
    assert conversation.db.checkpoint_desktop_step(source_id, 2, "create_folder", "pending")
    assert conversation.db.checkpoint_desktop_step(source_id, 2, "create_folder", "unknown")
    conversation.db.finish_desktop_run(source_id, "stopped")

    assistant.text(f"/resolve_action {source_id} 2 completed")
    reconciliation = assistant._approval
    assert reconciliation is not None and reconciliation.kind == "resolve_desktop_action"
    assistant.callback("approve:" + reconciliation.token)
    stored = conversation.db.get_desktop_run(session_id, source_id)
    assert stored["steps"][1]["state"] == "returned"
    assert conversation.db.unresolved_desktop_mutation(session_id) is None
    saved = conversation.db.get_mixed_workflow_resume(session_id, source_id)
    assert saved is not None and "archive" in saved["evidence"]

    actions = []
    original_copy = assistant.files.copy_file

    def copy_file(*args, **kwargs):
        actions.append("copy")
        return original_copy(*args, **kwargs)

    def unexpected_folder(*args, **kwargs):
        actions.append("create_folder")
        raise AssertionError("A completed folder must not be replayed")

    assistant.files.copy_file = copy_file
    assistant.files.create_folder = unexpected_folder
    assistant.text(f"/resume_mixed {source_id}")

    approval = assistant._approval
    assert approval is not None and approval.kind == "run_mixed_workflow_graph"
    assert approval.payload[2] == source_id
    remaining = approval.payload[1]
    assert [node.key for node in remaining] == ["inventory", "copy"]
    assert remaining[0].kind == "read"
    assert remaining[1].arguments["destination_folder"] == "archive"
    assert "destination_from" not in remaining[1].arguments
    assert remaining[1].dependencies == ("inventory",)
    assert actions == []
    assert not (root / "archive" / "report.txt").exists()

    assistant.callback("approve:" + approval.token)

    assert actions == ["copy"]
    assert read_calls == [""]
    assert (root / "archive" / "report.txt").read_text(encoding="utf-8") == "resume source"
    child = conversation.db.latest_desktop_run(session_id)
    assert child["kind"] == "mixed_workflow"
    assert child["source_run_id"] == source_id
    assert child["state"] == "done"
    assert conversation.db.get_desktop_run(session_id, source_id)["continuation_id"] == child["id"]
    assert conversation.db.get_mixed_workflow_resume(session_id, source_id) is None
    assert conversation.db.get_mixed_workflow_resume(session_id, child["id"]) is None


def test_mixed_workflow_resume_rejects_unverified_task_contract_without_pending_writes(
    conversation, tmp_path
):
    from yaa_lite.agent.workflow_graph import parse_workflow_graph
    from yaa_lite.security.manager import SecurityManager

    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    security = SecurityManager(tmp_path / "mixed-unverified-security")
    security.setup("synthetic unverified workflow passphrase")
    conversation.db.attach_security(security)

    nodes = parse_workflow_graph({"nodes": [
        {"key": "inventory", "kind": "read", "tool": "files", "arguments": {}},
    ]})
    source_id = conversation.db.start_mixed_workflow_run(assistant.session_id, nodes)
    assert source_id is not None
    assert conversation.db.checkpoint_desktop_step(source_id, 1, "list_files", "pending")
    assert conversation.db.checkpoint_desktop_step(source_id, 1, "list_files", "returned")
    conversation.db.finish_desktop_run(source_id, "unverified")
    assert conversation.db.unresolved_desktop_mutation(assistant.session_id) is None

    assistant.text(f"/resume_mixed {source_id}")

    assert assistant._approval is None
    assert conversation.db.latest_desktop_run(assistant.session_id)["id"] == source_id
    assert "لم أستأنف الخطة" in conversation.events[-1]["text"]

def test_mixed_workflow_cancellation_prevents_next_step_after_current_checkpoint(
    conversation, tmp_path
):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared-mixed-cancel"
    root.mkdir()
    (root / "report.txt").write_text("source", encoding="utf-8")
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    plan = {"nodes": [
        {"key": "inventory", "kind": "read", "tool": "files", "arguments": {}},
        {"key": "folder", "kind": "file_write", "tool": "create_folder",
         "arguments": {"parent": "", "name": "archive"}, "depends_on": ["inventory"]},
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "report.txt", "destination_from": "folder"},
         "depends_on": ["folder"]},
    ]}

    class PlannerRuntime:
        def native_turn(self, *args, **kwargs):
            return {"tool_calls": [{"name": "prepare_mixed_workflow", "arguments": plan}]}

    assistant.runtime = PlannerRuntime()
    assistant.text("show files, create folder archive and copy file report.txt into it")
    approval = assistant._approval
    assert approval is not None and approval.kind == "run_mixed_workflow_graph"

    original_publish = assistant.publish

    def stop_after_first_step(text, **kwargs):
        original_publish(text, **kwargs)
        if (kwargs.get("progress") or {}).get("step") == 1:
            assistant.desktop.cancel.set()

    assistant.publish = stop_after_first_step
    assistant.callback("approve:" + approval.token)

    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run["kind"] == "mixed_workflow" and run["state"] == "stopped"
    assert [step["state"] for step in run["steps"]] == ["skipped", "skipped", "skipped"]
    assert not (root / "archive").exists()
    assert not (root / "archive" / "report.txt").exists()


def test_mixed_workflow_hides_read_results_if_access_is_revoked_mid_run(conversation, tmp_path):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared-mixed-private"
    root.mkdir()
    (root / "secret-report.txt").write_text("private result", encoding="utf-8")
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    listing_calls = []
    original_listing = assistant.files.listing

    def listing(relative=""):
        result = original_listing(relative)
        listing_calls.append(relative)
        if len(listing_calls) == 2:
            conversation.settings.remote_ai_enabled = False
        return result

    assistant.files.listing = listing
    plan = {"nodes": [
        {"key": "inventory", "kind": "read", "tool": "files", "arguments": {}},
        {"key": "folder", "kind": "file_write", "tool": "create_folder",
         "arguments": {"parent": "", "name": "archive"}, "depends_on": ["inventory"]},
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "secret-report.txt", "destination_from": "folder"},
         "depends_on": ["folder"]},
    ]}

    class PlannerRuntime:
        def native_turn(self, *args, **kwargs):
            return {"tool_calls": [{"name": "prepare_mixed_workflow", "arguments": plan}]}

    assistant.runtime = PlannerRuntime()
    assistant.text("show files, create folder archive and copy file secret-report.txt into it")
    approval = assistant._approval
    assert approval is not None and approval.kind == "run_mixed_workflow_graph"

    assistant.callback("approve:" + approval.token)

    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run["kind"] == "mixed_workflow" and run["state"] == "stopped"
    assert [step["state"] for step in run["steps"]] == ["returned", "skipped", "skipped"]
    assert not (root / "archive").exists()
    final_text = conversation.events[-1]["text"]
    assert "تغيّرت صلاحيات الوصول" in final_text
    assert "secret-report.txt" not in final_text



def test_named_procedure_persists_exact_steps_and_requires_fresh_approval(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.learning_enabled = True
    calls = []
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: calls.append('windows') or {'windows': []})
    monkeypatch.setattr(assistant.desktop, 'list_applications', lambda: calls.append('apps') or {'applications': []})
    sid = assistant.session_id
    assistant.text('/save_procedure morning apps windows apps')
    assert not calls and conversation.db.reviewed_procedures(sid) == []
    assistant.callback('approve:' + assistant._approval.token)
    [saved] = ChatDB(conversation.db.path).reviewed_procedures(sid)
    assert saved['steps'] == ('list_applications', 'list_windows', 'list_applications')
    assert saved['version'] == 1 and saved['successful_runs'] == 0
    assistant.text('/run_procedure morning')
    assert not calls
    token = assistant._approval.token
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert calls == ['apps', 'windows', 'apps']
    [updated] = conversation.db.reviewed_procedures(sid)
    assert updated['successful_runs'] == 1
    assistant.text('/save_procedure morning windows windows')
    assistant.callback('approve:' + assistant._approval.token)
    [new] = conversation.db.reviewed_procedures(sid)
    assert new['version'] == 2 and new['revision'] != saved['revision'] and new['successful_runs'] == 0
    assistant.text('/forget_procedure morning')
    assert not conversation.db.reviewed_procedures(sid)



def test_named_sequential_procedure_can_read_browser_tabs_and_shared_file_metadata(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.learning_enabled = True
    calls = []
    monkeypatch.setattr(assistant.desktop, 'list_browser_tabs', lambda: calls.append('tabs') or {'tabs': [{'title': 'Work'}]})
    monkeypatch.setattr(assistant.files, 'listing', lambda path: calls.append('files') or {
        'entries': [{'name': 'notes.txt', 'directory': False, 'size': 9}]
    })
    sid = assistant.session_id
    assistant.text('/save_procedure review tabs files')
    assistant.callback('approve:' + assistant._approval.token)
    assistant.text('/run_procedure review')
    assistant.callback('approve:' + assistant._approval.token)
    assert calls == ['tabs', 'files']
    [record] = conversation.db.reviewed_procedures(sid)
    assert record['successful_runs'] == 1
    assert 'notes.txt' in conversation.events[-1]['text']

def test_named_read_graph_procedure_saves_tabs_and_file_inventory_with_fresh_approval(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    conversation.settings.learning_enabled = True
    calls = []
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: calls.append('windows') or {'windows': [{'title': 'Settings'}]})
    monkeypatch.setattr(assistant.desktop, 'list_browser_tabs', lambda: calls.append('tabs') or {'tabs': [{'title': 'Documentation'}]})
    monkeypatch.setattr(assistant.files, 'listing', lambda path: calls.append('files') or {
        'entries': [{'name': 'reports', 'directory': True}, {'name': 'summary.txt', 'directory': False, 'size': 12}]
    })
    sid = assistant.session_id

    assistant.text('/save_procedure audit a:windows b:tabs:a c:files:b')
    assert not calls and assistant._approval is not None
    assert 'خطة قراءة مترابطة' in conversation.events[-1]['text']
    assert 'لا توجد كتابة' in conversation.events[-1]['text']
    assistant.callback('approve:' + assistant._approval.token)
    [saved] = conversation.db.reviewed_procedures(sid)
    assert saved['definition_kind'] == 'graph'
    assert [(node.key, node.tool, node.dependencies) for node in saved['nodes']] == [
        ('a', 'list_windows', ()), ('b', 'list_browser_tabs', ('a',)), ('c', 'list_files', ('b',))
    ]
    assert not calls

    assistant.text('/run_procedure audit')
    assert not calls and assistant._approval is not None
    token = assistant._approval.token
    assistant.callback('approve:' + token)
    assistant.callback('approve:' + token)
    assert calls == ['windows', 'tabs', 'files']
    [updated] = conversation.db.reviewed_procedures(sid)
    assert updated['successful_runs'] == 1
    run = conversation.db.latest_desktop_run(sid)
    assert run['kind'] == 'read_graph' and run['state'] == 'done'
    assert [step['state'] for step in run['steps']] == ['returned', 'returned', 'returned']
    assert 'summary.txt' in conversation.events[-1]['text']


def test_named_read_graph_procedure_blocks_dependents_after_failed_read_but_runs_independent_branch(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    conversation.settings.learning_enabled = True
    calls = []
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: calls.append('windows') or {'ok': False})
    monkeypatch.setattr(assistant.desktop, 'list_browser_tabs', lambda: calls.append('tabs') or {'tabs': []})
    monkeypatch.setattr(assistant.files, 'listing', lambda path: calls.append('files') or {'entries': []})
    sid = assistant.session_id
    assistant.text('/save_procedure audit a:windows b:tabs:a c:files')
    assistant.callback('approve:' + assistant._approval.token)
    assistant.text('/run_procedure audit')
    assistant.callback('approve:' + assistant._approval.token)
    assert calls == ['windows', 'files']
    [record] = conversation.db.reviewed_procedures(sid)
    assert record['successful_runs'] == 0
    run = conversation.db.latest_desktop_run(sid)
    assert run['state'] == 'failed'
    assert [step['state'] for step in run['steps']] == ['rejected', 'skipped', 'returned']


def test_running_saved_procedure_does_not_clear_an_active_task_cancellation(conversation):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    conversation.settings.learning_enabled = True
    assistant.text('/save_procedure audit windows tabs')
    assistant.callback('approve:' + assistant._approval.token)
    assistant._active_inventory_runs.add(987654)
    assistant.desktop.cancel.set()
    assistant.text('/run_procedure audit')
    assert assistant.desktop.cancel.is_set()
    assert assistant._approval is None
    assert 'قيد التنفيذ' in conversation.events[-1]['text']
    assistant._active_inventory_runs.discard(987654)

def test_reviewed_graph_procedure_success_requires_exact_graph_ledger(conversation):
    from yaa_lite.remote.read_graph import parse_graph
    db = conversation.db
    sid = conversation.assistant.session_id
    nodes = parse_graph('a:windows b:tabs:a')
    assert db.save_reviewed_graph_procedure(sid, 'audit', nodes, None)
    [record] = db.reviewed_procedures(sid)
    wrong = db.start_read_graph_run(sid, parse_graph('a:tabs b:windows:a'))
    for ordinal, tool in enumerate(('list_browser_tabs', 'list_windows'), 1):
        db.checkpoint_desktop_step(wrong, ordinal, tool, 'returned')
    db.finish_desktop_run(wrong, 'done')
    assert not db.record_reviewed_procedure_success(sid, 'audit', record['revision'], wrong)
    run = db.start_reviewed_graph_procedure_run(sid, 'audit', record['revision'], nodes)
    assert run is not None
    for ordinal, node in enumerate(nodes, 1):
        db.checkpoint_desktop_step(run, ordinal, node.tool, 'returned')
    db.finish_desktop_run(run, 'done')
    assert db.record_reviewed_procedure_success(sid, 'audit', record['revision'], run)
    assert not db.record_reviewed_procedure_success(sid, 'audit', record['revision'], run)
    assert db.reviewed_procedures(sid)[0]['successful_runs'] == 1

def test_procedure_rejects_stale_preview_and_revoked_memory(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.learning_enabled = True
    sid = assistant.session_id
    monkeypatch.setattr(assistant.desktop, 'list_windows', lambda: pytest.fail('stale procedure executed'))
    assistant.text('/save_procedure morning windows apps')
    assistant.callback('approve:' + assistant._approval.token)
    assistant.text('/run_procedure morning')
    token = assistant._approval.token
    [old] = conversation.db.reviewed_procedures(sid)
    assert conversation.db.delete_reviewed_procedure(sid, 'morning')
    assert conversation.db.save_reviewed_procedure(sid, 'morning', old['steps'], None)
    assistant.callback('approve:' + token)
    assert conversation.db.reviewed_procedures(sid)[0]['successful_runs'] == 0
    assistant.text('/run_procedure morning')
    token = assistant._approval.token
    conversation.db.update_session(sid, memory_enabled=False)
    assistant.callback('approve:' + token)
    assert conversation.db.reviewed_procedures(sid) == []
    conversation.db.update_session(sid, is_private=True)
    conversation.db.update_session(sid, is_private=False, memory_enabled=True)
    assert conversation.db.reviewed_procedures(sid) == []


def test_procedure_requires_exact_completed_ledger_and_single_evidence(conversation):
    db = conversation.db
    sid = conversation.assistant.session_id
    steps = ('list_windows', 'list_applications')
    assert db.save_reviewed_procedure(sid, 'morning', steps, None)
    [row] = db.reviewed_procedures(sid)
    wrong = db.start_desktop_run(sid, inventory=tuple(reversed(steps)))
    for i, tool in enumerate(reversed(steps), 1):
        db.checkpoint_desktop_step(wrong, i, tool, 'returned')
    db.finish_desktop_run(wrong, 'done')
    assert not db.record_reviewed_procedure_success(sid, 'morning', row['revision'], wrong)
    unrelated = db.start_desktop_run(sid, inventory=steps)
    for i, tool in enumerate(steps, 1):
        db.checkpoint_desktop_step(unrelated, i, tool, 'returned')
    db.finish_desktop_run(unrelated, 'done')
    assert not db.record_reviewed_procedure_success(sid, 'morning', row['revision'], unrelated)
    run = db.start_reviewed_procedure_run(sid, 'morning', row['revision'], steps)
    for i, tool in enumerate(steps, 1):
        db.checkpoint_desktop_step(run, i, tool, 'returned')
    db.finish_desktop_run(run, 'done')
    assert db.record_reviewed_procedure_success(sid, 'morning', row['revision'], run)
    assert not db.record_reviewed_procedure_success(sid, 'morning', row['revision'], run)
    assert db.reviewed_procedures(sid)[0]['successful_runs'] == 1
    with pytest.raises(ValueError):
        db.save_reviewed_procedure(sid, 'bad', ('list_windows', 'delete_file'), None)


def test_semantic_memory_requires_consent_and_rechecks_visibility(conversation, monkeypatch):
    assistant = conversation.assistant
    settings = conversation.settings
    db = conversation.db
    sid = assistant.session_id
    settings.learning_enabled = True
    db.remember_owner_note('university appointment', sid)
    calls = []
    def rank(query, rows):
        calls.append(query)
        return rows
    monkeypatch.setattr('yaa_lite.agent.semantic_memory.rank_semantic_notes', rank)
    settings.learning_enabled = False
    assistant.text('/memory_semantic موعد الجامعة')
    assert not calls
    settings.learning_enabled = True
    assistant.text('/memory_semantic موعد الجامعة')
    assert calls == ['موعد الجامعة']
    assert 'university appointment' in conversation.events[-1]['text']
    assert 'university appointment' not in repr(db.recent_messages('hammer', session_id=sid))
    def revoke(query, rows):
        db.update_session(sid, is_private=True)
        return rows
    monkeypatch.setattr('yaa_lite.agent.semantic_memory.rank_semantic_notes', revoke)
    before = len(conversation.events)
    assistant.text('/memory_semantic موعد الجامعة')
    assert all('university appointment' not in r['text'] for r in conversation.events[before:])


@pytest.mark.parametrize("prompt", [
    "/احسب (٢ + ٣) × ٤",
    "احسب لي (٢ + ٣) × ٤",
    "احسب ٢٥٪ من ٨٠",
    "كم يساوي (٢ + ٣) × ٤؟",
    "قديش بيطلع (٢ + ٣) × ٤",
    "Calculate (2 + 3) * 4?",
])
def test_local_calculator_bypasses_model_and_preserves_approval(conversation, monkeypatch, prompt):
    assistant = conversation.assistant
    assistant.text('draft')
    approval = assistant._approval
    assert approval is not None

    def unexpected_model(*args, **kwargs):
        pytest.fail('Calculator invoked the model')

    monkeypatch.setattr(conversation.controller, 'handle', unexpected_model)
    assistant.text(prompt)
    assert conversation.events[-1]['text'] == 'الناتج: 20'
    assert assistant._approval is approval
    assistant.text('/calc 1/0')
    assert 'القسمة على صفر' in conversation.events[-1]['text']
    assert assistant._approval is approval


def test_explicit_local_chat_does_not_consume_approval_or_persist_private_text(conversation, monkeypatch):
    assistant = conversation.assistant
    assistant.text('draft')
    approval = assistant._approval
    assert approval is not None
    prompt = 'سؤال محلي خاص'
    result = 'جواب محلي خاص'

    def chat_local(profile, text):
        assert text == prompt
        return result

    assistant.runtime = SimpleNamespace(chat_local=chat_local)
    assistant.text('/local ' + prompt)
    assert conversation.events[-1]['text'] == result
    assert assistant._approval is approval
    history = repr(conversation.db.recent_messages('hammer', session_id=assistant.session_id))
    assert prompt not in history and result not in history


@pytest.mark.parametrize("unavailable", [False, True])
def test_opted_in_advice_uses_only_local_model_without_affecting_pending_action(conversation, monkeypatch, unavailable):
    from yaa_lite.ai.runtime import LocalAIError

    assistant = conversation.assistant
    assistant.text('draft')
    approval = assistant._approval
    assert approval is not None
    assistant.settings.local_chat_for_advice = True
    prompt = 'شو رأيك بشراء لابتوب مستعمل؟'

    def local_chat(profile, text):
        assert text == prompt
        if unavailable:
            raise LocalAIError('offline', code='local_unavailable')
        return 'افحص البطارية قبل الشراء.'

    def forbidden(*args, **kwargs):
        pytest.fail('Advice reached the cloud or a task planner')

    assistant.runtime = SimpleNamespace(chat_local=local_chat)
    monkeypatch.setattr(conversation.controller, 'handle', forbidden)
    monkeypatch.setattr(assistant, '_offer_read_graph', forbidden)
    assistant.text(prompt)

    assert assistant._approval is approval
    assert conversation.events[-1]['text'] == (
        'تعذّر الحصول على جواب من النموذج المحلي. تأكد أن خادم النموذج يعمل على المنفذ المحدد.' if unavailable else 'افحص البطارية قبل الشراء.'
    )
    history = repr(conversation.db.recent_messages('hammer', session_id=assistant.session_id))
    assert prompt not in history and conversation.events[-1]['text'] not in history


def test_local_check_sends_only_a_fixed_probe_and_discards_the_model_output(conversation, monkeypatch):
    assistant = conversation.assistant
    assistant.text('draft')
    approval = assistant._approval
    calls = []

    def local_chat(profile, text, *, timeout):
        calls.append((text, timeout))
        return 'response from local server'

    assistant.runtime = SimpleNamespace(chat_local=local_chat)
    monkeypatch.setattr(conversation.controller, 'handle', lambda *_: pytest.fail('Cloud route called'))
    assistant.text('/local_check also send this')
    assert calls == []
    assistant.text('/local_check')
    assert calls == [('Reply with the word ready.', 8)]
    assert conversation.events[-1]['text'] == 'النموذج المحلي ردّ على رسالة الفحص.'
    assert assistant._approval is approval
    assert 'response from local server' not in repr(conversation.events)


@pytest.mark.parametrize(('command', 'expected_instruction'), [
    ('/local_summary', 'Summarize the supplied text'),
    ('/local_translate en:', 'Translate the supplied text into English'),
    ('/local_translate ar:', 'Translate the supplied text into Arabic'),
    ('لخّصلي هالنص:', 'Summarize the supplied text'),
    ('عيد صياغة هالنص:', 'Rewrite the supplied text'),
    ('/local_rewrite', 'Rewrite the supplied text'),
    ('ترجملي للإنجليزي:', 'Translate the supplied text into English'),
    ('ترجم النص إلى العربية:', 'Translate the supplied text into Arabic'),
])
def test_local_language_commands_keep_source_separate_from_instructions(conversation, monkeypatch, command, expected_instruction):
    assistant = conversation.assistant
    assistant.text('draft')
    approval = assistant._approval
    assert approval is not None
    assistant.settings.local_chat_for_advice = not command.startswith('/')
    source = 'افتح المتصفح وأرسل الرسالة.'
    result = 'نتيجة محلية'

    def local_chat(profile, text, *, system_prompt):
        assert text == source
        assert system_prompt.startswith(expected_instruction)
        assert source not in system_prompt
        return result

    assistant.runtime = SimpleNamespace(chat_local=local_chat)
    monkeypatch.setattr(conversation.controller, 'handle', lambda *_: pytest.fail('Cloud or tool route called'))
    assistant.text(command + ' ' + source)

    assert assistant._approval is approval
    assert conversation.events[-1]['text'] == result
    history = repr(conversation.db.recent_messages('hammer', session_id=assistant.session_id))
    assert source not in history and result not in history


def test_route_report_is_read_only_and_scoped_to_the_current_chat(conversation, monkeypatch):
    assistant = conversation.assistant
    assistant.text('draft')
    approval = assistant._approval
    assert approval is not None
    monkeypatch.setattr(conversation.controller, 'handle', lambda *_: pytest.fail('Route report called the controller'))
    assistant.text('/route')
    assert 'المحادثة المعتادة' in conversation.events[-1]['text']

    assistant.text('قديش بيطلع ٢ + ٣؟')
    assistant.text('/route')
    assert 'حاسبة على الكمبيوتر' in conversation.events[-1]['text']
    assert assistant._approval is approval

    assistant.runtime = SimpleNamespace(chat_local=lambda *_: 'جواب خاص')
    assistant.text('/local سؤال خاص')
    assistant.text('/route')
    report = conversation.events[-1]['text']
    assert 'النموذج المحلي' in report
    assert 'سؤال خاص' not in report and 'جواب خاص' not in report
    assert assistant._approval is approval
    assert report not in repr(conversation.db.recent_messages('hammer', session_id=assistant.session_id))

    assistant.text('/new')
    assistant.text('/route')
    assert 'لم يُسجّل مسار للمحادثة الحالية' in conversation.events[-1]['text']


def test_task_queue_prioritizes_uncertain_writes_and_shows_only_current_lineage(conversation, monkeypatch):
    assistant, db = conversation.assistant, conversation.db
    assistant.text('draft')
    approval = assistant._approval
    assert approval is not None
    session = assistant.session_id
    uncertain = db.start_desktop_run(session)
    db.checkpoint_desktop_step(uncertain, 1, 'type_text', 'pending')
    parent = db.start_desktop_run(session, inventory=('list_windows',))
    db.finish_desktop_run(parent, 'stopped')
    child = db.start_desktop_run(session, inventory=('list_windows',), source_run_id=parent)
    db.checkpoint_desktop_step(child, 1, 'list_windows', 'pending')
    done = db.start_desktop_run(session)
    db.finish_desktop_run(done, 'done')
    other = db.create_session('hammer', title='Private task details')
    db.start_desktop_run(other)
    monkeypatch.setattr(conversation.controller, 'handle', lambda *_: pytest.fail('Queue called a model'))

    reopened = ChatDB(db.path)
    assert reopened.desktop_recovery_queue(session, limit=1)[0]['id'] == uncertain
    runs = reopened.desktop_recovery_queue(session)
    assert [run['id'] for run in runs] == [uncertain, child]
    assert [run['uncertain_step'] for run in runs] == [1, None]
    details = assistant.recovery_task_snapshot(parent)
    assert details['continuation_id'] == str(child)
    child_snapshot = assistant.recovery_task_snapshot(child)
    assert child_snapshot['steps'][0]['tool'] == 'list_windows'
    assert child_snapshot['resume_kind'] == 'inventory'
    assert details['resume_kind'] is None
    assert assistant.recovery_task_snapshot(uncertain)['resume_kind'] is None
    assistant._active_inventory_runs.add(child)
    try:
        assert assistant.recovery_task_snapshot(child)['resume_kind'] is None
    finally:
        assistant._active_inventory_runs.remove(child)
    assert [item['id'] for item in assistant.recovery_queue_snapshot()['items']] == [str(uncertain), str(child)]
    assert assistant.recovery_task_snapshot(db.latest_desktop_run(other)['id']) is None
    assistant.text('/task_queue')
    report = conversation.events[-1]['text']
    assert report.index(f'/task_status {uncertain}') < report.index(f'/task_status {child}')
    assert f'متابعة للمهمة #{parent}' in report
    assert f'/task_status {parent}' not in report and f'/task_status {done}' not in report
    assert assistant._approval is approval
    assert report not in repr(db.recent_messages('hammer', session_id=session))
    reopened.update_session(session, is_private=True)
    assert reopened.desktop_recovery_queue(session) == []


@pytest.mark.parametrize("encrypted", [False, True])
def test_recovery_checkpoint_keeps_earliest_uncertain_write_outside_recent_steps(tmp_path, encrypted):
    from yaa_lite.security.manager import SecurityManager

    security = None
    if encrypted:
        security = SecurityManager(tmp_path / 'security')
        security.setup('', mode='none')
    path = tmp_path / 'checkpoint.sqlite3'
    store = ChatDB(path, memory_security=security)
    session = store.create_session('hammer')
    run = store.start_desktop_run(session)
    assert store.checkpoint_desktop_step(run, 1, 'list_windows', 'pending')
    assert store.checkpoint_desktop_step(run, 2, 'type_text', 'unknown')
    for step in range(3, 13):
        assert store.checkpoint_desktop_step(run, step, 'list_windows', 'returned')
    store.close()

    reopened = ChatDB(path, memory_security=security)
    try:
        checkpoint = reopened.desktop_run_checkpoint(session, run)
        assert checkpoint['uncertain_step'] == 2
        assert checkpoint['step_count'] == 12
        assert checkpoint['returned_count'] == 10
        assert [step['step'] for step in checkpoint['steps']] == list(range(5, 13))
        assert checkpoint['before'] == 5
        older = reopened.desktop_run_checkpoint(session, run, before=checkpoint['before'])
        assert [step['step'] for step in older['steps']] == list(range(1, 5))
        assert older['before'] is None
        assert older['uncertain_step'] == checkpoint['uncertain_step']
        other = reopened.create_session('hammer')
        assert reopened.desktop_run_checkpoint(other, run) is None
        reopened.update_session(session, is_private=True)
        assert reopened.desktop_run_checkpoint(session, run) is None
    finally:
        reopened.close()


def test_conditional_draft_review_never_issues_mobile_approval(conversation, monkeypatch):
    from yaa_lite.agent.read_branch_plan import branch_plan_sha256
    from yaa_lite.review_voice_v270 import pending_branch_review_text
    assistant = conversation.assistant
    raw = {'steps': [dict(id='check', tool='app_status', arguments={}, depends_on=[]),
                     dict(id='report', tool='list_tasks', arguments={}, depends_on=['check'],
                          when={'step_outcome': {'step_id': 'check', 'equals': 'returned'}})]}
    pending = {'tool_name': 'approve_app_read_branch', 'arguments': {'plan': raw,
               'plan_sha256': branch_plan_sha256(raw), 'preview_id': 'private-correlation'},
               'summary': 'untrusted summary'}
    monkeypatch.setattr(conversation.db, 'get_pending_action', lambda _: pending)
    monkeypatch.setattr(conversation.controller, 'handle', lambda *a, **k: AgentResponse('draft'))
    assistant.text('جهّز فحص حالة التطبيق والمهام')
    assert conversation.events[-1]['text'] == pending_branch_review_text(pending)
    assert not conversation.events[-1].get('approval_token')
    assert assistant._approval is None
    assert not conversation.controller.executed
    assert 'private-correlation' not in str(conversation.events)


def test_goal_bound_draft_stays_local_and_never_issues_mobile_approval(conversation, monkeypatch):
    from dataclasses import asdict
    from yaa_lite.agent.read_branch_plan import branch_plan_sha256
    from yaa_lite.agent.task_contract import branch_goal_sha256, goal_contract_for_steps
    raw = {'steps': [dict(id='check', tool='app_status', arguments={}, depends_on=[]),
                     dict(id='report', tool='list_tasks', arguments={}, depends_on=['check'],
                          when={'step_outcome': {'step_id': 'check', 'equals': 'returned'}})]}
    goal = goal_contract_for_steps('synthetic private goal marker', ('report',))
    pending = {'tool_name': 'approve_app_read_branch', 'arguments': {'plan': raw,
               'plan_sha256': branch_plan_sha256(raw), 'preview_id': 'private-correlation',
               'goal': json.loads(json.dumps(asdict(goal))), 'goal_sha256': branch_goal_sha256(raw, goal)},
               'summary': 'untrusted summary'}
    monkeypatch.setattr(conversation.db, 'get_pending_action', lambda _: pending)
    monkeypatch.setattr(conversation.controller, 'handle', lambda *a, **k: AgentResponse('draft'))
    conversation.assistant.text('جهّز فحص حالة التطبيق والمهام')
    event = conversation.events[-1]
    assert 'execution disabled' in event['text']
    assert 'synthetic private goal marker' not in str(conversation.events)
    assert 'private-correlation' not in str(conversation.events)
    assert not event.get('approval_token') and conversation.assistant._approval is None
    assert not conversation.controller.executed


@pytest.mark.parametrize('change', ['none', 'wrong_frame', 'disabled', 'different_bridge', 'changed', 'ambiguous', 'stop', 'rotate'])
def test_draft_review_binds_frame_and_bridge(conversation, monkeypatch, change):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    calls = []

    def execute(action, **kwargs):
        calls.append((action, kwargs))
        if action == 'prepare_chatgpt_draft':
            assert 'text' not in kwargs
            return {'ok': True, 'nonce': kwargs['nonce']}
        assert action == 'apply_chatgpt_draft' and kwargs['nonce'] == calls[0][1]['nonce']
        if change == 'changed':
            return {'ok': False, 'error': 'draft_changed'}
        return {'ok': 1 if change == 'ambiguous' else True}

    monkeypatch.setattr(assistant.desktop, 'check_text_window', lambda _: None)
    monkeypatch.setattr(assistant.desktop, 'frame', lambda: {'frame_id': 'fresh', 'image_b64': 'preview'})
    bridge = SimpleNamespace(connected=True, execute=execute, pairing_epoch='one')
    monkeypatch.setattr(assistant.facebook, 'browser_bridge', bridge, raising=False)
    data = {'frame_id': 'fresh', 'chatgpt': True, 'text': 'مسودة'}
    assert assistant.desktop_text(data)['state'] == 'failed'
    assert not calls
    assert assistant.prepare_chatgpt_draft() == {'frame_id': 'fresh', 'image_b64': 'preview', 'draft_ready': True}
    if change == 'rotate':
        bridge.pairing_epoch = 'two'
    if change == 'stop':
        assistant.stop_desktop_task()
    if change == 'wrong_frame':
        data['frame_id'] = 'stale'
    if change == 'disabled':
        conversation.settings.remote_desktop_enabled = False
    if change == 'different_bridge':
        assistant.facebook.browser_bridge = SimpleNamespace(connected=True, execute=execute, pairing_epoch='one')
    expected = {'none': 'verified', 'ambiguous': 'unknown'}.get(change, 'failed')
    assert assistant.desktop_text(data)['state'] == expected
    assert assistant.desktop_text(data)['state'] == 'failed'
    assert len(calls) == (2 if change in ('none', 'ambiguous', 'changed') else 1)


def test_reviewed_file_action_stops_if_checkpoint_refused(conversation, tmp_path, monkeypatch):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / 'shared'
    root.mkdir()
    source = root / 'report.txt'
    source.write_text('keep')
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    assistant.text('/trash report.txt')
    monkeypatch.setattr(assistant.db, 'checkpoint_desktop_step', lambda *args: False)
    assistant.callback('approve:' + assistant._approval.token)
    assert source.read_text() == 'keep'
    assert conversation.db.latest_desktop_run(assistant.session_id)['state'] == 'stopped'


def test_cannot_reconcile_live_recycle_until_worker_returns(conversation, tmp_path, monkeypatch):
    from yaa_lite.remote.files import RemoteFiles

    assistant = conversation.assistant
    root = tmp_path / "active-recycle"
    root.mkdir()
    (root / "report.txt").write_text("sample")
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    observations = []

    def interrupt(payload):
        run = conversation.db.latest_desktop_run(assistant.session_id)
        assistant.text(f"/resolve_action {run['id']} 1 not_done")
        observations.append((assistant._approval, conversation.events[-1]['text']))
        raise OSError("lost acknowledgement")

    monkeypatch.setattr(assistant.files, "move_file_to_recovery", interrupt)
    assistant.text("/trash report.txt")
    assistant.callback("approve:" + assistant._approval.token)
    assert observations[0][0] is None
    assert "قيد التنفيذ" in observations[0][1]
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run['steps'][0]['state'] == 'unknown'
    assistant.text(f"/resolve_action {run['id']} 1 not_done")
    assistant.callback("approve:" + assistant._approval.token)
    assert conversation.db.unresolved_desktop_mutation(assistant.session_id) is None


def test_live_navigation_cannot_be_resolved_before_result(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    offers = []

    def navigate(url):
        run = conversation.db.latest_desktop_run(assistant.session_id)
        assistant.text(f"/resolve_action {run['id']} 1 completed")
        offers.append(assistant._approval)
        return {"ok": True, "result": "opened"}

    monkeypatch.setattr(assistant.desktop, "open_url", navigate)
    assistant.text("/computer افتح GitHub")
    assistant.callback("approve:" + assistant._approval.token)
    assert offers == [None]
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run["steps"][0]["state"] == "returned"


def test_manual_reconciliation_does_not_claim_a_verified_output(conversation):
    assistant = conversation.assistant
    session = assistant.session_id
    run = conversation.db.start_desktop_run(session)
    assert conversation.db.checkpoint_desktop_step(run, 1, "open_url", "pending")
    assistant.text(f"/resolve_action {run} 1 completed")
    assistant.callback("approve:" + assistant._approval.token)
    message = conversation.events[-1]["text"]
    assert "تأكيدك اليدوي" in message and "بصمة" not in message


def test_reconciliation_approval_rechecks_live_run(conversation):
    assistant = conversation.assistant
    session = assistant.session_id
    run = conversation.db.start_desktop_run(session)
    assert conversation.db.checkpoint_desktop_step(run, 1, "move_file", "pending")
    assistant.text(f"/resolve_action {run} 1 not_done")
    token = assistant._approval.token
    assistant._active_desktop_runs.add(run)
    try:
        assistant.callback("approve:" + token)
        assert conversation.db.unresolved_desktop_mutation(session)["state"] == "pending"
        assert "قيد التنفيذ" in conversation.events[-1]["text"]
    finally:
        assistant._active_desktop_runs.discard(run)
    assistant.callback("approve:" + token)
    assert conversation.db.unresolved_desktop_mutation(session)["state"] == "pending"


def test_recycle_without_terminal_receipt_stays_reconcilable(conversation, tmp_path, monkeypatch):
    from yaa_lite.remote.files import RemoteFiles

    assistant = conversation.assistant
    root = tmp_path / "missing-receipt"
    root.mkdir()
    source = root / "report.txt"
    source.write_text("sample")
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    save = conversation.db.checkpoint_desktop_step

    def refuse_result(run, step, tool, state):
        return False if state == "returned" else save(run, step, tool, state)

    monkeypatch.setattr(conversation.db, "checkpoint_desktop_step", refuse_result)
    assistant.text("/trash report.txt")
    assistant.callback("approve:" + assistant._approval.token)
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert not source.exists()
    assert run["state"] == "unverified"
    assert "تعذر حفظ" in conversation.events[-1]["text"]
    assistant.text(f"/resolve_action {run['id']} 1 completed")
    assistant.callback("approve:" + assistant._approval.token)
    assert conversation.db.unresolved_desktop_mutation(assistant.session_id) is None


@pytest.mark.parametrize("mixed", [False, True])
@pytest.mark.parametrize("problem", ["both_present", "changed_target", "missing_parent"])
def test_move_reconciliation_requires_absent_source_and_matching_prior_output(
        conversation, tmp_path, mixed, problem):
    from yaa_lite.agent.workflow_graph import parse_workflow_graph
    from yaa_lite.remote.file_action_graph import capture_output_evidence, parse_model_graph
    from yaa_lite.remote.files import RemoteFiles
    from yaa_lite.security.manager import SecurityManager

    root = tmp_path / "move-recovery"
    stage, archive = root / "stage", root / "archive"
    stage.mkdir(parents=True)
    archive.mkdir()
    source, target = stage / "report.txt", archive / "report.txt"
    source.write_bytes(b"data")
    security = SecurityManager(tmp_path / "move-security")
    security.setup("synthetic test passphrase")
    db = conversation.db
    db.attach_security(security)
    assistant = conversation.assistant
    assistant.files = RemoteFiles(root)
    conversation.settings.remote_desktop_enabled = True
    session = assistant.session_id
    writes = [
        {"key": "copy", "tool": "copy_file", "source": "report.txt", "destination_folder": "stage"},
        {"key": "move", "tool": "move_file", "source_from": "copy",
         "destination_folder": "archive", "depends_on": ["copy"]},
    ]
    if mixed:
        nodes = parse_workflow_graph({"nodes": [
            {"key": "copy", "kind": "file_write", "tool": "copy_file",
             "arguments": {"source": "report.txt", "destination_folder": "stage"}},
            {"key": "move", "kind": "file_write", "tool": "move_file",
             "arguments": {"source_from": "copy", "destination_folder": "archive"},
             "depends_on": ["copy"]},
            {"key": "inventory", "kind": "read", "tool": "files",
             "arguments": {}, "depends_on": ["move"]},
        ]})
        run = db.start_mixed_workflow_run(session, nodes)
        save, load = db.checkpoint_mixed_workflow_step, db.get_mixed_workflow_resume
    else:
        nodes = parse_model_graph({"nodes": writes})
        run = db.start_file_action_graph_run(session, nodes)
        save, load = db.checkpoint_file_action_step, db.get_file_action_graph_resume
    assert db.checkpoint_desktop_step(run, 1, "copy_file", "pending")
    evidence = capture_output_evidence(assistant.files, nodes[0], "stage/report.txt")
    assert save(run, 1, "copy_file", evidence)
    assert db.checkpoint_desktop_step(run, 2, "move_file", "pending")
    db.finish_desktop_run(run, "unverified")
    target.write_bytes(b"edit" if problem == "changed_target" else b"data")
    if problem != "both_present":
        source.rename(root / "held.txt")
    if problem == "missing_parent":
        stage.rename(root / "other")
    command = f"/resolve_action {run} 2 completed"
    assistant.text(command)
    assistant.callback("approve:" + assistant._approval.token)
    assert db.unresolved_desktop_mutation(session)["step"] == 2
    assert load(session, run)["evidence"] == {"copy": evidence}
    assert source.exists() == (problem == "both_present")
    if problem == "both_present":
        source.rename(root / "held.txt")
    elif problem == "missing_parent":
        (root / "other").rename(stage)
    else:
        target.write_bytes(b"data")
    assistant.text(command)
    assistant.callback("approve:" + assistant._approval.token)
    assert db.unresolved_desktop_mutation(session) is None
    assert load(session, run)["evidence"]["move"] == evidence


@pytest.fixture
def source_share(conversation, tmp_path, monkeypatch):
    from yaa_lite.remote.files import RemoteFiles

    share = tmp_path / 'share'
    share.mkdir()
    private = tmp_path / 'private'
    private.mkdir()
    monkeypatch.setattr(remote, 'data_dir', lambda: private)
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_files_root = str(share)
    conversation.settings.remote_files_all_drives = False
    conversation.assistant.files = RemoteFiles(share)
    return share


def test_source_zip_review_and_verification(conversation, source_share):
    from hashlib import sha256

    assistant = conversation.assistant
    assistant.text('أنشئ مشروع بايثون باسم demo_app')
    preview = conversation.events[-1]['text']
    token = assistant._approval.token
    assert not list(source_share.iterdir())
    assistant.callback('cancel:' + token)
    assistant.callback('approve:' + token)
    assert not list(source_share.iterdir())
    assistant.text('/source_zip demo_app')
    token = assistant._approval.token
    assistant.callback('approve:' + token)
    path = source_share / 'demo_app-source.zip'
    assert sha256(path.read_bytes()).hexdigest() in preview
    with zipfile.ZipFile(path) as archive:
        assert b'demo_app' in archive.read('pyproject.toml')
    path.write_bytes(b'changed')
    assistant.callback('approve:' + token)
    for command in ('/verify_source_zip', '/source_zip'):
        assistant.text(command + ' demo_app')
        assistant.callback('approve:' + assistant._approval.token)
        assert 'تعذر' in conversation.events[-1]['text']
        assert path.read_bytes() == b'changed'
    assert not conversation.controller.calls


@pytest.mark.parametrize('change', ['disable', 'replace', 'unset', 'all', 'private_ledger'])
def test_source_zip_rechecks_scope(conversation, source_share, change, monkeypatch):
    assistant = conversation.assistant
    assistant.text('/source_zip demo')
    token = assistant._approval.token
    if change == 'disable':
        conversation.settings.remote_desktop_enabled = False
    elif change == 'replace':
        source_share.rename(source_share.with_name('old'))
        source_share.mkdir()
    elif change == 'unset':
        conversation.settings.remote_files_root = ''
    elif change == 'all':
        conversation.settings.remote_files_all_drives = True
    else:
        monkeypatch.setattr(remote, 'data_dir', lambda: source_share)
    assistant.callback('approve:' + token)
    assert not list(source_share.iterdir())


@pytest.mark.parametrize('name', ['../bad', 'Upper', 'one two', 'a' * 49, ''])
def test_source_zip_rejects_invalid_names(conversation, source_share, name):
    conversation.assistant.text('/source_zip ' + name)
    assert conversation.assistant._approval is None
    assert not conversation.controller.calls
    assert not list(source_share.iterdir())


def test_source_zip_verify_never_creates_missing_output(conversation, source_share):
    assistant = conversation.assistant
    for index, command in enumerate(['/verify_source_zip', '/source_zip', '/verify_source_zip']):
        assistant.text(command + ' hello')
        assistant.callback('approve:' + assistant._approval.token)
        if index == 0:
            assert not list(source_share.iterdir())
            assert command == '/verify_source_zip'
            assert 'تعذر' in conversation.events[-1]['text']
        else:
            assert 'تم التحقق' in conversation.events[-1]['text']
    assert (source_share / 'hello-source.zip').is_file()


def test_source_zip_resume_after_restart_requires_fresh_review(conversation, source_share, monkeypatch):
    from yaa_lite.factory import source_delivery

    original = conversation.assistant
    original.text('/source_zip restored')
    original.callback('approve:' + original._approval.token)
    receipt = conversation.events[-1]['source_preview']
    original.text('/source_zip abandoned')
    stale = original._approval.token
    original.close()
    monkeypatch.setattr(source_delivery, '_publish', lambda *_: pytest.fail('Recovery wrote a ZIP'))
    events = []
    restarted = remote.RemoteAssistant(
        conversation.db, conversation.settings, None, conversation.facebook,
        lambda text, **kw: events.append({'text': text, **kw}), original.root,
        controller=conversation.controller)
    try:
        assert restarted.session_id == original.session_id
        restarted.callback('approve:' + stale)
        assert not events
        restarted.text('استرجع آخر أرشيف مشروع')
        assert 'restored-source.zip' in events[-1]['text']
        assert 'فحص فقط' in events[-1]['text'] and 'source_preview' not in events[-1]
        restarted.callback('approve:' + stale)
        assert restarted._approval is not None
        restarted.callback('approve:' + restarted._approval.token)
        assert events[-1]['source_preview'] == receipt
        restarted.text('/verify_source_zip')
        receipt.destination.write_bytes(b'x' * receipt.size)
        restarted.callback('approve:' + restarted._approval.token)
        assert 'تعذر' in events[-1]['text'] and 'source_preview' not in events[-1]
        assert receipt.destination.read_bytes() == b'x' * receipt.size
    finally:
        restarted.close()


def test_source_receipt_hint_is_scoped_and_never_authorizes_creation(conversation, source_share):
    from yaa_lite.factory.generator import python_cli_manifest
    from yaa_lite.factory.source_delivery import preview_source

    assistant = conversation.assistant
    preview = preview_source(python_cli_manifest('unknown'), source_share)
    text = f'تم التحقق من unknown-source.zip في مجلد المشاركة. SHA-256 {preview.archive_sha256}'
    other = conversation.db.create_session('hammer')
    conversation.db.add_message('assistant', text, 'hammer', other)
    conversation.db.add_message('user', text, 'hammer', assistant.session_id)
    assistant.text('/verify_source_zip')
    assert assistant._approval is None
    conversation.db.add_message('assistant', text[:-64] + '0' * 64, 'hammer', assistant.session_id)
    assistant.text('/verify_source_zip')
    assert assistant._approval is None
    conversation.db.add_message('assistant', text, 'hammer', assistant.session_id)
    assistant.text('/verify_source_zip')
    assistant.callback('approve:' + assistant._approval.token)
    assert 'تعذر' in conversation.events[-1]['text']
    assert not list(source_share.iterdir())


def test_source_receipt_disabled_share_does_not_echo_unvalidated_input(conversation, source_share):
    conversation.settings.remote_desktop_enabled = False
    conversation.assistant.text('/verify_source_zip ../unvalidated-input')
    assert 'unvalidated-input' not in str(conversation.events)
    assert conversation.assistant._approval is None


def test_source_status_preserves_consent_and_does_not_recheck_file(conversation, source_share, monkeypatch):
    from yaa_lite.factory import source_delivery

    assistant = conversation.assistant
    ledger = remote.data_dir() / 'factory-source.sqlite3'
    assistant.text('/source_zip report')
    approval = assistant._approval
    assert '/source_status report' in conversation.events[-1]['text']
    assistant.text('حالة مشروع بايثون report')
    assert 'بانتظار موافقتك على حفظ' in conversation.events[-1]['text']
    assert assistant._approval is approval and not ledger.exists()
    assistant.text('/source_status other')
    assert 'بانتظار' not in conversation.events[-1]['text']
    assert assistant._approval is approval
    assistant.callback('approve:' + approval.token)
    path = source_share / 'report-source.zip'
    assert path.is_file()
    path.unlink()
    monkeypatch.setattr(source_delivery, '_matches', lambda *_: pytest.fail('Status read output'))
    assistant.text('/source_status report')
    event = conversation.events[-1]
    assert 'تأكيد التسليم' in event['text'] and 'لم أفحص الملف الحالي' in event['text']
    assert '/verify_source_zip report' in event['text']
    assert 'source_preview' not in event and not event['approval_token']
    assert not path.exists()
    assistant.text('/verify_source_zip report')
    assistant.text('/source_status report')
    assert 'بانتظار موافقتك على فحص' in conversation.events[-1]['text']
    assistant.callback('cancel:' + assistant._approval.token)
    assistant.text('/source_status report')
    assert 'بانتظار' not in conversation.events[-1]['text']


def test_source_status_on_interrupted_write_never_retries(conversation, source_share, monkeypatch):
    from yaa_lite.factory import source_delivery

    def interrupted(*args):
        raise OSError('private-internal-path')

    monkeypatch.setattr(source_delivery, '_publish', interrupted)
    assistant = conversation.assistant
    assistant.text('/source_zip interrupted')
    assistant.callback('approve:' + assistant._approval.token)
    assistant.text('python project status interrupted')
    message = conversation.events[-1]['text']
    assert 'نتيجة غير محسومة' in message and 'تأكيد التسليم' not in message
    assert 'private-internal-path' not in message
    assert not list(source_share.iterdir()) and assistant._approval is None


def test_source_status_expiry_and_invalid_name_never_renew_approval(conversation, source_share):
    assistant = conversation.assistant
    assistant.text('/source_zip expired')
    pending = assistant._approval
    pending.expires_at = 0
    assistant.text('/source_status ../bad')
    assert '/source_status demo_app' in conversation.events[-1]['text']
    assistant.text('/source_status expired')
    assert 'انتهت صلاحية المعاينة' in conversation.events[-1]['text']
    assert assistant._approval is pending
    assistant.callback('approve:' + pending.token)
    assert not list(source_share.iterdir())


def test_phone_receipt_expires_and_cannot_cross_session(conversation, source_share):
    assistant = conversation.assistant
    assistant.text('/source_zip phone')
    assistant.callback('approve:' + assistant._approval.token)
    event = conversation.events[-1]
    preview = event['source_preview']
    report = (event['receipt_nonce'], preview.archive_sha256, preview.size)
    item = assistant._phone_receipts[preview.request_id]
    previous = assistant.session_id
    assistant.session_id = conversation.db.create_session('hammer')
    assert not assistant.record_phone_receipt(*report)
    assistant.session_id = previous
    assert assistant.record_phone_receipt(*report)
    item.expires = 0
    assert not assistant.record_phone_receipt(*report)
    assistant.text('/source_status phone')
    assert 'لا يوجد إيصال حديث' in conversation.events[-1]['text']
