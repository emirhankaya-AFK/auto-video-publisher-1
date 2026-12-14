"""Validate an explicitly dated, narrowly timed external report run."""
import os
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TR = ZoneInfo("Europe/Istanbul")


def external_report_day(env, now):
    raw = env.get("EXTERNAL_NIGHTLY_DAY", "")
    if not (env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_RUN_ATTEMPT") == "1"
            and re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw)):
        raise ValueError("external_nightly_identity_invalid")
    day = date.fromisoformat(raw)
    due = datetime.combine(day, time(23, 59), TR)
    local = now.astimezone(TR)
    if not due + timedelta(minutes=20) <= local < due + timedelta(hours=6):
        raise ValueError("external_nightly_window_invalid")
    return day


if __name__ == "__main__":
    if os.getenv("EXTERNAL_NIGHTLY_DAY", ""):
        try:
            day = external_report_day(os.environ, datetime.now(TR))
        except ValueError:
            raise SystemExit("External nightly report rejected; no collection or send.")
        print("External nightly report date verified:", day.isoformat())
