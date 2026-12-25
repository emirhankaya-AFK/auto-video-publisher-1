"""Unified, strictly read-only system health check for Auto Video Publisher.

Checks:
1. Offline structural & security invariants (workflow YAML, permissions, timeouts,
   no shell injection from dispatch inputs, and explicit HTTP timeouts in Python).
2. Optional live read-only GitHub Actions run status for key production workflows
   (publisher, evidence receipt, Neon sync, token expiry watchdog, daily stats).

Never calls Meta/Drive/Telegram write APIs, never mutates state, and never logs
tokens or secrets.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

DEFAULT_REPO = "emirhankaya985-cloud/auto-video-publisher"
API_BASE = "https://api.github.com"
INPUT_IN_RUN_RE = re.compile(r"\$\{\{\s*(?:github\.event\.)?inputs\.")
KEY_WORKFLOWS = (
    ("publisher", "public_link_schedule.yml"),
    ("evidence_receipt", "publisher_evidence_receipt.yml"),
    ("neon_sync", "neon_publication_sync.yml"),
    ("token_watchdog", "meta_token_expiry_watchdog.yml"),
    ("daily_stats", "daily_stats.yml"),
)


def check_offline_invariants(root: Path) -> dict:
    """Verify workflow security/reliability and Python HTTP timeout invariants."""
    workflows_dir = root / ".github" / "workflows"
    issues: list[str] = []
    workflow_count = 0

    for path in sorted(workflows_dir.glob("*.yml")):
        workflow_count += 1
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:
            issues.append(f"yaml_invalid:{path.name}:{type(exc).__name__}")
            continue
        if not isinstance(data, dict):
            issues.append(f"yaml_not_mapping:{path.name}")
            continue
        has_top_perms = "permissions" in data
        for job_name, job_cfg in (data.get("jobs") or {}).items():
            if not isinstance(job_cfg, dict):
                continue
            if not has_top_perms and "permissions" not in job_cfg:
                issues.append(f"missing_permissions:{path.name}:{job_name}")
            if "runs-on" in job_cfg:
                timeout = job_cfg.get("timeout-minutes")
                if not isinstance(timeout, int) or timeout <= 0 or timeout > 360:
                    issues.append(f"invalid_timeout:{path.name}:{job_name}")
            for idx, step in enumerate(job_cfg.get("steps") or []):
                if isinstance(step, dict) and isinstance(step.get("run"), str):
                    if INPUT_IN_RUN_RE.search(step["run"]):
                        issues.append(f"input_interpolation:{path.name}:{job_name}:step_{idx}")

    python_files = 0
    for path in sorted(root.glob("*.py")):
        if path.name.startswith("test_"):
            continue
        python_files += 1
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
        except SyntaxError:
            issues.append(f"syntax_error:{path.name}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in {"get", "post", "put", "delete", "patch", "urlopen"}:
                    if isinstance(node.func.value, ast.Name) and node.func.value.id in {"requests", "urllib", "request"}:
                        kw_names = {k.arg for k in node.keywords}
                        if "timeout" not in kw_names:
                            issues.append(f"missing_http_timeout:{path.name}:{node.lineno}")

    return {
        "status": "ok" if not issues else "failed",
        "workflows_checked": workflow_count,
        "python_modules_checked": python_files,
        "issues": issues,
    }


def _github_get_json(url: str, token: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "auto-video-publisher-health-check",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def summarize_workflow_runs(runs: list[dict]) -> dict:
    """Summarize recent completed main-branch runs for a single workflow."""
    completed = [
        r for r in runs
        if isinstance(r, dict)
        and r.get("head_branch") == "main"
        and r.get("status") == "completed"
    ]
    if not completed:
        return {"status": "unknown", "total_checked": 0, "failures": 0, "latest_conclusion": None, "latest_run_id": None}
    latest = completed[0]
    failures = sum(1 for r in completed if r.get("conclusion") == "failure")
    latest_conclusion = latest.get("conclusion")
    if latest_conclusion == "success" and failures == 0:
        status = "healthy"
    elif latest_conclusion == "success":
        status = "degraded"
    else:
        status = "failing"
    return {
        "status": status,
        "total_checked": len(completed),
        "failures": failures,
        "latest_conclusion": latest_conclusion,
        "latest_run_id": latest.get("id"),
        "latest_updated_at": latest.get("updated_at"),
    }


def check_live_workflows(repo: str, token: str, *, fetcher=_github_get_json) -> dict:
    """Read-only GitHub Actions workflow health summary."""
    results = {}
    for key, filename in KEY_WORKFLOWS:
        url = f"{API_BASE}/repos/{repo}/actions/workflows/{filename}/runs?branch=main&per_page=10"
        try:
            payload = fetcher(url, token)
            runs = payload.get("workflow_runs", []) if isinstance(payload, dict) else []
            results[key] = summarize_workflow_runs(runs)
        except Exception as exc:
            results[key] = {"status": "unknown", "error_type": type(exc).__name__}
    statuses = {v["status"] for v in results.values()}
    if "failing" in statuses:
        overall = "failing"
    elif "degraded" in statuses:
        overall = "degraded"
    elif "unknown" in statuses:
        overall = "partial"
    else:
        overall = "healthy"
    return {"status": overall, "workflows": results}


def render_markdown(report: dict) -> str:
    lines = [
        f"## System Health Check — {report['checked_at_utc']}",
        "",
        f"- **Offline invariants:** `{report['offline']['status']}` "
        f"({report['offline']['workflows_checked']} workflows, {report['offline']['python_modules_checked']} Python modules)",
    ]
    if report["offline"]["issues"]:
        lines.append("- **Offline issues:** " + ", ".join(report["offline"]["issues"][:10]))
    live = report.get("live")
    if live:
        lines.extend([
            f"- **Live Actions summary:** `{live['status']}`",
            "",
            "| Workflow | Status | Latest | Failures (last 10) | Run ID |",
            "| --- | --- | --- | ---: | --- |",
        ])
        for key, info in live["workflows"].items():
            lines.append(
                f"| `{key}` | `{info.get('status')}` | `{info.get('latest_conclusion') or '-'}` | "
                f"{info.get('failures', '-')} | {info.get('latest_run_id') or '-'} |"
            )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent
    offline = check_offline_invariants(root)
    report: dict = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "offline": offline,
    }
    token = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN") or ""
    repo = os.getenv("GITHUB_REPOSITORY") or DEFAULT_REPO
    if token and "--offline-only" not in (argv or sys.argv[1:]):
        report["live"] = check_live_workflows(repo, token)

    out_path = os.getenv("HEALTH_REPORT_JSON")
    if out_path:
        Path(out_path).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    md = render_markdown(report)
    print(md)
    summary_file = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as handle:
            handle.write(md)

    return 0 if offline["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
