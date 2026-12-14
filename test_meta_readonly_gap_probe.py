import unittest
from meta_readonly_gap_probe import lifetime_value, probe_facebook


class GapProbeTests(unittest.TestCase):
    def test_metric_identity_and_missing_not_zero(self):
        row = {"name": "total_video_views", "period": "lifetime", "values": [{"value": 17}]}
        self.assertEqual(lifetime_value({"data": [row]}, "total_video_views"), 17)
        for bad in (None, True, -1, "17"):
            self.assertIsNone(lifetime_value({"data": [{**row, "values": [{"value": bad}]}]}, "total_video_views"))
        self.assertIsNone(lifetime_value({"data": []}, "total_video_views"))
        self.assertIsNone(lifetime_value({"data": [row, row]}, "total_video_views"))
        self.assertIsNone(lifetime_value({"data": [row]}, "fb_reels_total_plays"))

    def test_bounded_read_only_sample(self):
        targets = [("A", "A", "Facebook"), ("A", "A", "Instagram"), ("📺 ToonZone", "X", "Facebook")]
        calls = []
        def get(path, token, **params):
            calls.append(path)
            return {"data": [{"name": params["metric"], "period": "lifetime", "values": [{"value": 10}]}]}
        rows = probe_facebook(targets, lambda x: {"page_id": "123", "page_token": "fixture"},
                               lambda *a, **kw: ({"id": str(i), "views": 0} for i in range(1, 100)), get)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]["samples"]), 3)
        self.assertEqual(len(calls), 6)
        self.assertTrue(all(path.endswith("/video_insights") for path in calls))


class InventorySummaryTests(unittest.TestCase):
    def test_counts_and_missing_inventory(self):
        from meta_readonly_gap_probe import inventory_summary
        required={("A","Instagram"),("B","Instagram")}
        report={"collection_complete":True,"candidates":[{"account":"A"},{"account":"A"}]}
        self.assertEqual(inventory_summary(report,required),{"A":2,"B":0})
        self.assertEqual(inventory_summary({**report,"collection_complete":False},required),{"A":None,"B":None})
