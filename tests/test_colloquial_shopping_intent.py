from urllib.parse import parse_qs, urlsplit

import pytest

from yaa_lite.remote.desktop_intent import direct_task, is_desktop_request


@pytest.mark.parametrize(("prompt", "product"), [
    ("دورلي ع سعر Canon EOS R50", "Canon EOS R50"),
    ("فتش لي ع عروض iPhone 15 Pro", "iPhone 15 Pro"),
    ("شوفلي قديش سعر ASUS ROG Ally Z1", "ASUS ROG Ally Z1"),
    ("احكيلي أديش سعر Logitech MX Master 3S؟", "Logitech MX Master 3S"),
])
def test_colloquial_price_requests_prepare_only_a_search(prompt, product):
    assert is_desktop_request(prompt)
    name, arguments = direct_task(prompt)
    target = urlsplit(arguments["url"])
    assert name == "shop_search"
    assert target.scheme == "https" and target.hostname == "www.google.com"
    assert parse_qs(target.query) == {"q": [product + " أسعار"]}


@pytest.mark.parametrize("prompt", [
    "شوفلي قديش سعر Canon EOS R50 واشتريه",
    "فتش ع عروض iPhone 15 Pro وبعدها اطلبه",
    "دور ع سعر ASUS ROG Ally Z1 وادفع",
    "لا تشوفلي قديش سعر Canon EOS R50",
    "هاد مثال فقط: شوفلي قديش سعر Canon EOS R50",
])
def test_followup_actions_and_negation_are_not_treated_as_simple_price_search(prompt):
    assert direct_task(prompt) is None


def test_price_search_does_not_claim_verified_price_when_browser_opens():
    from threading import Event
    from types import SimpleNamespace

    from yaa_lite.remote.desktop_agent import run_desktop_task

    callbacks = []
    opened = []

    def open_url(url):
        opened.append(url)
        return {"ok": True}

    desktop = SimpleNamespace(cancel=Event(), open_url=open_url)
    answer = run_desktop_task(None, desktop, "شوفلي قديش سعر ASUS ROG Ally Z1",
                              lambda _: None, report_outcome=callbacks.append)
    assert len(opened) == 1
    assert callbacks == ["unverified"]
    assert "ما تحققت بعد من السعر النهائي" in answer
