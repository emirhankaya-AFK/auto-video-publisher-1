import unittest
from archive_replay import reserve_replay, is_reserved_replay


class ArchiveReplayTests(unittest.TestCase):
    def setUp(self):
        self.state = {"entries": {}}
        self.videos = [{"id": "a", "name": "1.mp4"}, {"id": "b", "name": "2.mp4"}]
        self.history = {"facebook": [], "instagram": []}
        for i, item in enumerate(self.videos):
            for j, p in enumerate(self.history):
                pid = str(100 + i * 2 + j)
                day = f"2026-12-0{1+i}"
                row = dict(route="tarladaki", platform=p, status="done",
                           file=item["name"], post_id=pid, day=day,
                           publish_caption="caption", caption_hash="caption")
                self.state["entries"][f"tarladaki:{p}:{item['id']}"] = row
                self.history[p].append(dict(id=pid, day=day, caption="caption"))

    def reserve(self, route="tarladaki", counts=None):
        return reserve_replay(self.state, route, "Page", self.videos,
                              list(self.history), counts or {}, 1,
                              self.history, "2026-12-14", "123",
                              lambda x: x, lambda x: x["day"])

    def test_oldest_confirmed_and_archive_preserved(self):
        item = self.reserve()
        self.assertEqual(item["id"], "a")
        self.assertTrue(is_reserved_replay(item, self.state, "123"))
        self.assertFalse(is_reserved_replay(item, self.state, "124"))
        self.assertEqual(len(self.state["archive_replay_receipts"]), 2)
        self.assertIsNone(self.reserve())

    def test_missing_exact_receipt_skips_candidate(self):
        self.history["instagram"].pop(0)
        self.assertEqual(self.reserve()["id"], "b")

    def test_same_day_and_uncertain_not_recycled(self):
        self.state["entries"]["tarladaki:facebook:a"]["day"] = "2026-12-14"
        self.state["entries"]["tarladaki:facebook:b"]["status"] = "uncertain"
        self.assertIsNone(self.reserve())

    def test_quota_and_serial_routes_unchanged(self):
        self.assertIsNone(self.reserve("film"))
        self.assertIsNone(self.reserve(counts={"facebook": 1, "instagram": 1}))

    def test_partial_quota(self):
        self.assertEqual(self.reserve(counts={"facebook": 1})["platforms"], ["instagram"])


if __name__ == "__main__":
    unittest.main()
