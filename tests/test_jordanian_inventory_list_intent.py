import pytest

from yaa_lite.remote.desktop_intent import direct_task, inventory_plan, is_desktop_request


@pytest.mark.parametrize(('request_text', 'tool'), [
    ('بتقدر تعطيني قائمة بالنوافذ اللي فاتحة هسه عاللابتوب؟', 'list_windows'),
    ('فيك تطلعلي ليستة بالبرامج اللي مسطبة عالويندوز هسا؟', 'list_applications'),
    ('ممكن تعطيني قائمة للبرامج المثبتة على الكمبيوتر؟', 'list_applications'),
])
def test_explicit_jordanian_list_requests_select_only_inventory(request_text, tool):
    assert is_desktop_request(request_text)
    assert inventory_plan(request_text) == (tool,)
    assert direct_task(request_text) == (tool, {})


@pytest.mark.parametrize('request_text', [
    'ما تعطيني قائمة بالنوافذ اللي فاتحة',
    'كيف بتقدر تعطيني قائمة بالنوافذ اللي فاتحة؟',
    'هاد مثال فقط: بتقدر تعطيني قائمة بالنوافذ اللي فاتحة؟',
    'بتقدر تعطيني قائمة بالنوافذ اللي فاتحة وبعدها سكّرها؟',
    'بتقدر تعطيني قائمة بالنوافذ اللي فاتحة إذا أعطيتك صلاحية؟',
    'بتقدر تعطيني قائمة بالبرامج اللي مسطبة على هاتف ثاني؟',
    'بتقدر تعطيني قائمة بكل ملفات البرامج المثبتة؟',
])
def test_ambiguous_or_modified_requests_do_not_use_inventory_shortcut(request_text):
    assert inventory_plan(request_text) == ()
    assert direct_task(request_text) is None
