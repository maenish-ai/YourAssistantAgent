from urllib.parse import parse_qs, urlsplit

import pytest

from yaa_lite.remote.desktop_intent import direct_task, is_desktop_request


@pytest.mark.parametrize(("prompt", "query"), [
    ("دورلي عالنت عن Python 3.12 عبر Windows", "Python 3.12 عبر Windows"),
    ("فتش لي ع النت على متحف الأردن؟", "متحف الأردن"),
    ("فتشي على الإنترنت عن Canon EOS R50", "Canon EOS R50"),
    ("دور بالويب ع Jordan Trail", "Jordan Trail"),
])
def test_explicit_colloquial_web_search_preserves_query(prompt, query):
    assert is_desktop_request(prompt)
    name, arguments = direct_task(prompt)
    target = urlsplit(arguments["url"])
    assert name == "open_url" and arguments["search"] is True
    assert (target.scheme, target.hostname, target.path) == ("https", "www.google.com", "/search")
    assert parse_qs(target.query) == {"q": [query]}


@pytest.mark.parametrize("prompt", [
    "دورلي على ملف التقرير",
    "لا تفتش عالنت عن الملف",
    "هاد مثال فقط: دور عالنت عن الجدول",
    "فتش عالنت عن البيان وبعدها ارفعه",
    "دور عالنت عن العرض واشتريه",
])
def test_ambiguous_and_compound_searches_are_not_shortcut(prompt):
    assert direct_task(prompt) is None
