"""Security and reliability regression guards for active GitHub Actions workflows."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

import yaml

WORKFLOWS_DIR = Path(__file__).parent / ".github" / "workflows"
INPUT_IN_RUN_RE = re.compile(r"\$\{\{\s*(?:github\.event\.)?inputs\.")


class WorkflowSecurityHardeningTests(unittest.TestCase):
    def test_all_active_workflows_define_explicit_permissions_and_job_timeouts(self):
        workflows = sorted(WORKFLOWS_DIR.glob("*.yml"))
        self.assertGreater(len(workflows), 10)
        for path in workflows:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict, f"{path.name} did not parse to a mapping")
            jobs = data.get("jobs") or {}
            has_top_perms = "permissions" in data
            for job_name, job_cfg in jobs.items():
                if not isinstance(job_cfg, dict):
                    continue
                if not has_top_perms:
                    self.assertIn(
                        "permissions",
                        job_cfg,
                        f"{path.name}:{job_name} missing explicit permissions",
                    )
                if "runs-on" in job_cfg:
                    timeout = job_cfg.get("timeout-minutes")
                    self.assertIsInstance(
                        timeout,
                        int,
                        f"{path.name}:{job_name} missing integer timeout-minutes",
                    )
                    self.assertGreater(timeout, 0)
                    self.assertLessEqual(timeout, 360)

    def test_no_workflow_run_script_interpolates_dispatch_inputs_directly(self):
        for path in sorted(WORKFLOWS_DIR.glob("*.yml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            for job_name, job_cfg in (data.get("jobs") or {}).items():
                if not isinstance(job_cfg, dict):
                    continue
                for idx, step in enumerate(job_cfg.get("steps") or []):
                    if not isinstance(step, dict):
                        continue
                    run_script = step.get("run")
                    if isinstance(run_script, str):
                        self.assertIsNone(
                            INPUT_IN_RUN_RE.search(run_script),
                            f"{path.name}:{job_name}:step[{idx}] interpolates inputs.* directly in run:",
                        )

    def test_public_link_schedule_guards_result_upload_when_publish_is_skipped(self):
        text = (WORKFLOWS_DIR / "public_link_schedule.yml").read_text(encoding="utf-8")
        self.assertIn(
            "steps.release_gate.outputs.publish_allowed != 'true' || steps.publish.outcome != 'skipped'",
            text,
        )

    def test_evidence_receipt_workflow_accepts_external_slot_run_name_for_publisher_path(self):
        text = (WORKFLOWS_DIR / "publisher_evidence_receipt.yml").read_text(encoding="utf-8")
        self.assertIn("RUN_PATH: ${{ github.event.workflow_run.path }}", text)
        self.assertIn("AVP external_slot:[a-z0-9_]+:[0-9]+", text)

    def test_all_python_http_calls_specify_timeout(self):
        import ast

        root = Path(__file__).parent
        missing = []
        for path in sorted(root.glob("*.py")):
            if path.name.startswith("test_"):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr in {"get", "post", "put", "delete", "patch", "urlopen"}:
                        if isinstance(node.func.value, ast.Name) and node.func.value.id in {"requests", "urllib", "request"}:
                            kw_names = {k.arg for k in node.keywords}
                            if "timeout" not in kw_names:
                                missing.append(f"{path.name}:{node.lineno}:{node.func.attr}")
        self.assertEqual(missing, [], f"HTTP calls missing explicit timeout=: {missing}")


if __name__ == "__main__":
    unittest.main()
