"""One-command local and CI verification script for Auto Video Publisher."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    steps = [
        ("Offline structural & security invariants", [sys.executable, str(ROOT / "system_health_check.py"), "--offline-only"]),
        ("Workflow security hardening tests", [sys.executable, "-m", "unittest", "-v", "test_workflow_security_hardening"]),
        ("Full Python unittest suite", [sys.executable, "-m", "unittest", "discover", "-p", "test*.py"]),
    ]
    for label, cmd in steps:
        print(f"\n=== {label} ===", flush=True)
        result = subprocess.run(cmd, cwd=ROOT, check=False)
        if result.returncode != 0:
            print(f"FAILED: {label} (exit={result.returncode})", flush=True)
            return result.returncode
    print("\nALL CHECKS PASSED.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
