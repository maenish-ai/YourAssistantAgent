import base64
import unittest
from unittest.mock import patch
import cleanup_workflow_runs as cleanup


class MainRetention(unittest.TestCase):
    workflow = "Build Windows Setup"

    def readme(self, run):
        body = "".join(f"[download](https://github.com/{cleanup.EXPECTED_REPOSITORY}/actions/runs/{i}/artifacts/42)"
                       for i in (run, 99)).encode()
        return dict(encoding="base64", size=len(body), content=base64.b64encode(body).decode())

    def simulate(self, links):
        older = dict(name=self.workflow, path=".github/workflows/build-windows.yml",
                     head_repository=dict(full_name=cleanup.EXPECTED_REPOSITORY),
                     head_branch="main", event="push", status="completed",
                     conclusion="success", run_attempt=1)
        runs = [dict(older, id=i) for i in (1, 2, 3)] + [dict(older, id=4, status="queued")]
        self.deleted = []

        def request(url, token, method="GET"):
            if method == "DELETE":
                self.deleted.append(int(url.split("/")[-1]))
            elif "contents/README" in url:
                return next(links)
            elif "artifacts?" in url:
                return dict(artifacts=[dict(expired=False)])
            elif "runs?" in url:
                return dict(workflow_runs=runs)
            else:
                return runs[int(url.split("/")[-1])-1]

        with patch.object(cleanup, "_request", side_effect=request):
            cleanup.cleanup_main("test", self.workflow, 5)

    def test_preserve_published_and_latest(self):
        self.simulate(iter([self.readme(1)]*2))
        self.assertEqual(self.deleted, [2])

    def test_new_pin_during_cleanup(self):
        self.simulate(iter([self.readme(1), self.readme(2)]))
        self.assertEqual(self.deleted, [])

    def test_unreadable_links_stop_cleanup(self):
        for invalid in (dict(encoding="none"), dict(self.readme(1), size=0), self.readme(99)):
            with self.assertRaises(ValueError):
                self.simulate(iter([invalid]))
            self.assertEqual(self.deleted, [])
