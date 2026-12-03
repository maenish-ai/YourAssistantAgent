import pytest

from yaa_lite.remote.desktop_intent import direct_task, is_desktop_request


@pytest.mark.parametrize('request_text', [
    'اقرألي هالصفحة لو سمحت',
    'ورجيني محتوى هاي الصفحة',
    'احكيلي شو مكتوب بهالصفحة',
    'شو مكتوب عالصفحة اللي قدامك؟',
])
def test_jordanian_current_page_request_uses_approved_local_reader(request_text):
    assert is_desktop_request(request_text)
    assert direct_task(request_text) == ('read_web_page', {})


@pytest.mark.parametrize('request_text', [
    'لا تقرألي هالصفحة',
    'هاد مثال فقط: اقرألي هالصفحة',
    'اقرألي هالصفحة وبعدها انشر النص',
    'شو مكتوب بهالصفحة إذا فتحتها؟',
    'اقرألي صفحة ثانية',
])
def test_current_page_shortcut_does_not_choose_unknown_targets_or_executable_tails(request_text):
    selected = direct_task(request_text)
    assert selected is None or selected[0] != 'read_web_page'
