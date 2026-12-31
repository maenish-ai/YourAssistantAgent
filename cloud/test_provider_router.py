import unittest

from provider_router import NoFreeProviderAvailable, Provider, ProviderRouter


def provider(name="first", **changes):
    values = dict(
        name=name, capability="image", documentation_url="https://example.org/docs",
        terms_url="https://example.org/terms", verified_at="2026-12-29",
        free=True, automation_permitted=True, enabled=True, remaining_quota=3,
    )
    values.update(changes)
    return Provider(**values)


class ProviderRouterTests(unittest.TestCase):
    def test_empty_registry_fails_closed(self):
        with self.assertRaises(NoFreeProviderAvailable):
            ProviderRouter([]).execute("image", lambda p: b"fake")

    def test_disallows_paid_unauthorized_and_exhausted(self):
        entries = [
            provider("paid", requires_payment=True),
            provider("blocked", automation_permitted=False),
            provider("exhausted", remaining_quota=0),
            provider("disabled", enabled=False),
            provider("wrong", capability="video"),
            provider("unverified", documentation_url="http://example.org"),
        ]
        self.assertEqual(ProviderRouter(entries).candidates("image"), [])

    def test_fallback_after_failure(self):
        attempted = []
        def run(p):
            attempted.append(p.name)
            if p.name == "first":
                raise RuntimeError("quota expired")
            return b"image"
        chosen, artifact = ProviderRouter([provider(), provider("second")]).execute("image", run)
        self.assertEqual(attempted, ["first", "second"])
        self.assertEqual(chosen.name, "second")
        self.assertEqual(artifact, b"image")

    def test_blank_payloads_are_not_success(self):
        for payload in (b"", "", [], {}):
            with self.subTest(payload=payload), self.assertRaises(NoFreeProviderAvailable):
                ProviderRouter([provider()]).execute("image", lambda p: payload)

    def test_missing_verification_metadata_rejected(self):
        self.assertEqual(ProviderRouter([provider(verified_at="")]).candidates("image"), [])

    def test_empty_result_is_not_success(self):
        with self.assertRaises(NoFreeProviderAvailable):
            ProviderRouter([provider()]).execute("image", lambda p: None)


if __name__ == "__main__":
    unittest.main()


class ClassicReview(unittest.TestCase):
    def test_registry_and_review(self):
        from provider_router import CLASSIC, VERIFIED_PROVIDERS, classic_matches
        self.assertEqual(ProviderRouter(VERIFIED_PROVIDERS).candidates("image"), [CLASSIC])
        sample = """> **Free · no signup · rate-limited.** The Classic API is kept stable for existing apps.
Free requests are anonymous and limited per IP address:
https://image.pollinations.ai/prompt/{your prompt}
| Images | One at a time, at least 45 seconds apart |
Beyond the limit you get **402 Payment Required**, with a `Retry-After` header
[Terms of Service](https://pollinations.ai/terms)"""
        self.assertTrue(classic_matches(sample))
        for change in ("45", "anonymous", "no signup", "Retry-After", "pollinations.ai/terms"):
            self.assertFalse(classic_matches(sample.replace(change,"changed")))
        self.assertFalse(classic_matches(sample + "\n| Images | 1 per day |"))

    def test_review_timeout_expiry_and_size(self):
        import image_service
        from unittest.mock import patch
        with patch.object(image_service, "_review", None), \
                patch("urllib.request.build_opener") as opener, \
                patch("time.monotonic", return_value=100) as clock:
            request = opener.return_value.open
            request.side_effect = TimeoutError
            self.assertEqual(image_service.review_classic(), "docs_unavailable")
            request.assert_called_once_with(image_service.CLASSIC_DOCS, timeout=10)
            clock.return_value = 159
            self.assertEqual(image_service.review_classic(), "docs_unavailable")
            request.assert_called_once()
            request.side_effect = None
            response = request.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b"paid only"
            clock.return_value = 160
            self.assertEqual(image_service.review_classic(), "docs_changed")
            response.read.assert_called_once_with(65537)
            clock.return_value = 220
            response.read.return_value = b"x"*65537
            self.assertEqual(image_service.review_classic(), "docs_unavailable")
