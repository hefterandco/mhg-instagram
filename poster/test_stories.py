"""Story rotation tests. Nothing is sent. Run: python3 -m unittest poster/test_stories.py"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stories as S  # noqa: E402


class OnceFrames(unittest.TestCase):
    def test_published_and_failed_frames_are_not_retried(self):
        with tempfile.TemporaryDirectory() as d:
            old = S.ONCE_DIR
            S.ONCE_DIR = Path(d)
            try:
                for n in ("a.jpg", "b.jpg", "c.jpg"):
                    (Path(d) / n).write_bytes(b"x")
                history = [{"file": "once/a.jpg", "status": "published"}, {"file": "once/b.jpg", "status": "failed"}]
                self.assertEqual([p.name for p in S.once_images(history)], ["c.jpg"])
            finally:
                S.ONCE_DIR = old


if __name__ == "__main__":
    unittest.main()
