"""Offline unit tests for system_health_check.py."""
from __future__ import annotations

import unittest
from pathlib import Path

from system_health_check import (
    check_live_workflows,
    check_offline_invariants,
    render_markdown,
    summarize_workflow_runs,
)


class SystemHealthCheckTests(unittest.TestCase):
    def test_offline_invariants_pass_on_repo(self):
        result = check_offline_invariants(Path(__file__).resolve().parent)
        self.assertEqual(result["status"], "ok", f"Unexpected issues: {result['issues']}")
        self.assertGreater(result["workflows_checked"], 10)
        self.assertGreater(result["python_modules_checked"], 10)

    def test_summarize_workflow_runs_classifies_healthy_degraded_failing_and_unknown(self):
        self.assertEqual(summarize_workflow_runs([])["status"], "unknown")
        healthy = summarize_workflow_runs([
            {"head_branch": "main", "status": "completed", "conclusion": "success", "id": 10},
            {"head_branch": "main", "status": "completed", "conclusion": "success", "id": 9},
        ])
        self.assertEqual(healthy["status"], "healthy")
        self.assertEqual(healthy["failures"], 0)

        degraded = summarize_workflow_runs([
            {"head_branch": "main", "status": "completed", "conclusion": "success", "id": 12},
            {"head_branch": "main", "status": "completed", "conclusion": "failure", "id": 11},
        ])
        self.assertEqual(degraded["status"], "degraded")
        self.assertEqual(degraded["failures"], 1)

        failing = summarize_workflow_runs([
            {"head_branch": "main", "status": "completed", "conclusion": "failure", "id": 13},
        ])
        self.assertEqual(failing["status"], "failing")

    def test_check_live_workflows_is_read_only_and_handles_errors_safely(self):
        def fake_fetcher(url, token):
            if "neon_publication_sync" in url:
                raise RuntimeError("secret-token-must-not-leak")
            return {
                "workflow_runs": [
                    {"head_branch": "main", "status": "completed", "conclusion": "success", "id": 100}
                ]
            }

        live = check_live_workflows("owner/repo", "tok", fetcher=fake_fetcher)
        self.assertEqual(live["status"], "partial")
        self.assertEqual(live["workflows"]["publisher"]["status"], "healthy")
        self.assertEqual(live["workflows"]["neon_sync"]["status"], "unknown")
        self.assertNotIn("secret-token-must-not-leak", str(live))

    def test_render_markdown_includes_summary_table(self):
        md = render_markdown({
            "checked_at_utc": "2026-12-25T17:00:00+00:00",
            "offline": {"status": "ok", "workflows_checked": 40, "python_modules_checked": 100, "issues": []},
            "live": {
                "status": "healthy",
                "workflows": {
                    "publisher": {"status": "healthy", "latest_conclusion": "success", "failures": 0, "latest_run_id": 42}
                },
            },
        })
        self.assertIn("System Health Check", md)
        self.assertIn("| `publisher` | `healthy` |", md)


if __name__ == "__main__":
    unittest.main()
