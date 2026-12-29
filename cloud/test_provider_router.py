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
