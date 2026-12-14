import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from nightly_report_guard import external_report_day

class NightlyGuardTests(unittest.TestCase):
    def test_date_window_and_first_attempt(self):
        now=datetime(2026,12,15,0,27,tzinfo=ZoneInfo("Europe/Istanbul"))
        env={"GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main",
             "GITHUB_RUN_ATTEMPT":"1","EXTERNAL_NIGHTLY_DAY":"2026-12-14"}
        self.assertEqual(external_report_day(env,now).isoformat(),"2026-12-14")
        for field,value in [("EXTERNAL_NIGHTLY_DAY","2026-12-15"),
                            ("GITHUB_RUN_ATTEMPT","2"),("GITHUB_REF","refs/heads/test"),
                            ("GITHUB_EVENT_NAME","schedule")]:
            with self.assertRaises(ValueError):
                external_report_day({**env,field:value},now)
        with self.assertRaises(ValueError):
            external_report_day(env,now.replace(hour=12))
