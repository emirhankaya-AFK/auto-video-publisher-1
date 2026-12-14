import unittest
from archive_replay import reserve_replay, is_reserved_replay


class ArchiveReplayTests(unittest.TestCase):
    def make(self, route="tarladaki", count=3):
        self.route = route
        self.videos = [{"id": str(i), "name": f"{i}.mp4"} for i in range(count)]
        self.state = {"entries": {}}
        for i, item in enumerate(self.videos):
            for j, p in enumerate(("facebook", "instagram")):
                self.state["entries"][f"{route}:{p}:{item['id']}"] = dict(
                    route=route, platform=p, status="done", file=item["name"],
                    post_id=str(100+i*2+j), day="2026-01-01",
                    publication_run_id="99", publish_caption="caption", caption_hash="caption")
        self.history = {"facebook": [], "instagram": []}

    def reserve(self, day="2026-02-01", counts=None):
        return reserve_replay(self.state, self.route, "Page", self.videos,
                              list(self.history), counts or {}, 1, self.history,
                              day, "123", lambda x: x, lambda x: x["day"])

    def confirm(self, item, n):
        for p in item["platforms"]:
            row = self.state["entries"][f"{self.route}:{p}:{item['id']}"]
            row.update(status="done", post_id=str(n*10 + (p == "instagram")),
                       publication_run_id="123")

    def test_100_100_100(self):
        from datetime import date, timedelta
        self.make(count=100)
        for i in range(300):
            day = (date(2026, 2, 1) + timedelta(days=i)).isoformat()
            item = self.reserve(day)
            self.assertEqual(item["id"], str(i % 100))
            self.assertTrue(is_reserved_replay(item, self.state, "123"))
            self.confirm(item, i+1000)
        self.assertEqual(len(self.state["archive_replay_receipts"]), 600)

    def test_entire_initial_catalog_required(self):
        self.make()
        self.state["entries"].pop("tarladaki:facebook:2")
        self.assertEqual(self.reserve()["platforms"], ["instagram"])

    def test_film_in_catalog_order(self):
        self.make("film")
        self.assertEqual(self.reserve()["id"], "0")

    def test_pending_and_same_day_protected(self):
        self.make()
        item = self.reserve()
        self.assertFalse(is_reserved_replay(item, self.state, "different"))
        self.assertIsNone(self.reserve())
        self.confirm(item, 1000)
        self.assertEqual(self.reserve()["id"], "1")

    def test_quota_and_frozen_routes(self):
        self.make()
        self.assertIsNone(self.reserve(counts={"facebook": 1, "instagram": 1}))
        self.make("toonzone")
        self.assertIsNone(self.reserve())

    def test_new_video_joins_current_round(self):
        self.make(count=2)
        self.confirm(self.reserve(), 1000)
        self.videos.append({"id":"2", "name":"2.mp4"})
        for p in self.history:
            self.state["entries"][f"tarladaki:{p}:2"] = dict(
                route="tarladaki", platform=p, status="done", file="2.mp4",
                post_id="300" if p=="facebook" else "301", day="2026-02-01",
                publication_run_id="124", publish_caption="caption", caption_hash="caption")
        self.confirm(self.reserve("2026-02-02"), 1001)
        self.assertEqual(self.reserve("2026-02-03")["id"], "0")


if __name__ == "__main__":
    unittest.main()
