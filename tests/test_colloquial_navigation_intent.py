from urllib.parse import parse_qs, urlsplit

import pytest

from yaa_lite.remote.desktop_intent import direct_task, is_desktop_request


@pytest.mark.parametrize(("prompt", "url"), [
    ("ودّيني ع GitHub", "https://github.com/"),
    ("ممكن وديني على موقع Example.com/Case?Q=AbC", "https://example.com/Case?Q=AbC"),
    ("وصّلني على https://example.com/Path?Query=Mixed", "https://example.com/Path?Query=Mixed"),
])
def test_colloquial_navigation_recognizes_explicit_sites_without_changed_target(prompt, url):
    assert is_desktop_request(prompt)
    assert direct_task(prompt) == ("open_url", {"url": url})


def test_colloquial_named_page_prepares_search_without_guessing_a_page():
    name, args = direct_task("وديني ع صفحة The Jordan Trail على الفيسبوك")
    target = urlsplit(args["url"])
    assert name == "open_url" and args["search"] is True
    assert (target.hostname, target.path) == ("www.facebook.com", "/search/pages/")
    assert parse_qs(target.query) == {"q": ["The Jordan Trail"]}



def test_colloquial_unknown_named_site_falls_back_to_search():
    name, args = direct_task("وديني على موقع Jordan Trail Map")
    target = urlsplit(args["url"])
    assert name == "open_url" and args["search"] is True
    assert target.hostname == "www.google.com"
    assert parse_qs(target.query) == {"q": ["Jordan Trail Map"]}


@pytest.mark.parametrize("prompt", [
    "لا توديني ع GitHub",
    "هاد مثال فقط: وديني ع GitHub",
    "وديني ع الصفحة",
    "وديني ع صفحة The Jordan Trail وبعدها ابعت رسالة على الفيسبوك",
])
def test_negated_unknown_and_compound_navigation_do_not_use_shortcut(prompt):
    assert direct_task(prompt) is None
