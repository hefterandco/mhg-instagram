"""Double-post safety tests for publish.py. Fake Graph API; nothing is sent. Run: python3 -m unittest poster/test_publish.py"""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publish as P  # noqa: E402

CAPTION = "Hook line. 🏡\n\nBody"


class FakeGraph:
    """Records calls; container status and publish behaviour are set per test."""
    def __init__(self, status="FINISHED", publish_raises=None, recent=None):
        self.status, self.publish_raises, self.recent = status, publish_raises, recent or []
        self.calls, self.created = [], 0

    def __call__(self, method, path, params=None):
        self.calls.append((method, path, dict(params or {})))
        if method == "POST" and path.endswith("/media"):
            self.created += 1
            return {"id": f"c{self.created}"}
        if method == "POST" and path.endswith("/media_publish"):
            if self.publish_raises:
                raise self.publish_raises
            self.status = "PUBLISHED"
            return {"id": "m1"}
        if method == "GET" and path.endswith("/media"):
            return {"data": self.recent}
        if method == "GET" and params and "status_code" in params.get("fields", ""):
            return {"status_code": self.status}
        if method == "GET":
            return {"permalink": "https://instagram.com/p/x"}
        raise AssertionError((method, path))

    def publishes(self):
        return sum(1 for m, p, _ in self.calls if p.endswith("/media_publish"))


class Publish(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "2026-12-30-test"
        self.folder.mkdir()
        self.post = {"caption": CAPTION, "images": ["1.jpg"], "location_id": ""}
        self._api, self._base = P.api, P.base_url
        P.base_url = lambda: "https://raw.example/sha"
        P.IG_USER_ID = "u"

    def tearDown(self):
        P.api, P.base_url = self._api, self._base
        self.tmp.cleanup()

    def test_normal_image_post_publishes_once_and_clears_container(self):
        P.api = g = FakeGraph()
        res = P.publish(self.folder, self.post)
        self.assertEqual(res["media_id"], "m1")
        self.assertEqual(g.publishes(), 1)
        self.assertFalse((self.folder / "container.json").exists())

    def test_lost_publish_reply_is_not_posted_again(self):
        # Run 1: Instagram publishes but the reply never arrives.
        P.api = g = FakeGraph(publish_raises=TimeoutError("timed out"))
        with self.assertRaises(TimeoutError):
            P.publish(self.folder, self.post)
        self.assertTrue((self.folder / "container.json").exists())
        # Run 2: the container now reads PUBLISHED; it must be recorded, not posted again.
        P.api = g2 = FakeGraph(status="PUBLISHED", recent=[{"id": "m9", "permalink": "https://instagram.com/p/y", "caption": CAPTION}])
        res = P.publish(self.folder, self.post)
        self.assertEqual(g2.publishes(), 0)
        self.assertEqual(g2.created, 0)
        self.assertEqual(res["media_id"], "m9")
        self.assertFalse((self.folder / "container.json").exists())

    def test_unpublished_saved_container_is_reused_not_recreated(self):
        P.save_container(self.folder, "c-old")
        P.api = g = FakeGraph(status="FINISHED")
        P.publish(self.folder, self.post)
        self.assertEqual(g.created, 0)
        self.assertEqual(g.publishes(), 1)

    def test_expired_saved_container_is_replaced(self):
        old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=30)).isoformat()
        (self.folder / "container.json").write_text(json.dumps({"id": "c-old", "created_at": old}))
        P.api = g = FakeGraph()
        P.publish(self.folder, self.post)
        self.assertEqual(g.created, 1)

    def test_api_error_drops_container_so_next_run_starts_fresh(self):
        P.api = FakeGraph(status="ERROR")
        with self.assertRaises(P.ApiError):
            P.publish(self.folder, self.post)
        self.assertFalse((self.folder / "container.json").exists())

    def test_not_ready_keeps_container(self):
        P.api = FakeGraph(status="IN_PROGRESS")
        P.STATUS_POLL_TRIES, P.STATUS_POLL_SECONDS = 1, 0
        with self.assertRaises(P.NotReadyYet):
            P.publish(self.folder, self.post)
        self.assertTrue((self.folder / "container.json").exists())

    def test_published_reel_container_is_recorded_not_reposted(self):
        P.save_container(self.folder, "c-reel")
        P.api = g = FakeGraph(status="PUBLISHED", recent=[{"id": "m7", "caption": CAPTION}])
        res = P.publish(self.folder, {"caption": CAPTION, "reel": "x.mp4", "location_id": ""})
        self.assertEqual((g.publishes(), g.created, res["media_id"]), (0, 0, "m7"))


class BaseUrl(unittest.TestCase):
    def test_uses_checked_out_commit_over_trigger_commit(self):
        import os
        old = dict(os.environ)
        try:
            os.environ.update(GITHUB_REPOSITORY="o/r", GITHUB_SHA="trigger-sha")
            P.PUBLIC_BASE_URL = ""
            head = P.checked_out_sha()
            self.assertTrue(head)
            self.assertEqual(P.base_url(), f"https://raw.githubusercontent.com/o/r/{head}")
        finally:
            os.environ.clear(); os.environ.update(old)


if __name__ == "__main__":
    unittest.main()
