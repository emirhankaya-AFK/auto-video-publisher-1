"""One-time GET-only Facebook insights and Instagram cleanup inventory audit."""
import json
import os
from collections import Counter
import re
from datetime import datetime
from itertools import islice
from low_view_cleanup import assess, collect_instagram_snapshot, expected_instagram_sources, EXCLUDED_ACCOUNTS
from stats_reporter import META_TARGETS, TZ, get_meta_page_info, graph_pages, graph_get

METRICS = ("total_video_views", "fb_reels_total_plays")


def lifetime_value(payload, metric):
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return None
    matches = [r for r in payload["data"] if isinstance(r, dict) and
               r.get("name") == metric and r.get("period") == "lifetime"]
    if len(matches) != 1:
        return None
    values = matches[0].get("values")
    if not isinstance(values, list) or len(values) != 1 or not isinstance(values[0], dict):
        return None
    value = values[0].get("value")
    return value if type(value) is int and value >= 0 else None


def error_code(exc):
    # Only allowlisted numeric provider codes, never raw errors or tokens.
    match = re.fullmatch(r"Meta API HTTP ([0-9]{3})(?: code=([0-9]+))?", str(exc))
    return {"http": int(match[1]), "code": int(match[2]) if match[2] else None} if match else {"type": type(exc).__name__}


def probe_facebook(targets, page_lookup, pages, get):
    results = []
    for account, page_name, platform in targets:
        if not platform.startswith("Facebook") or account in {"📺 ToonZone"}:
            continue
        row = {"account": account, "samples": [], "status": "unavailable"}
        try:
            page = page_lookup(page_name)
            if not str(page.get("page_id", "")).isdecimal() or not page.get("page_token"):
                raise ValueError("missing_page_identity")
            videos = list(islice(pages(f"{page['page_id']}/videos", page["page_token"],
                                  fields="id,views", limit=3), 3))
            for video in videos:
                vid = str(video.get("id", ""))
                if not vid.isdecimal():
                    continue
                sample = {"legacy_views": video.get("views") if type(video.get("views")) is int else None}
                for metric in METRICS:
                    try:
                        response = get(f"{vid}/video_insights", page["page_token"], metric=metric, period="lifetime")
                        sample[metric] = lifetime_value(response, metric)
                    except Exception as exc:
                        sample[metric] = None
                        sample[metric + "_error"] = error_code(exc)
                row["samples"].append(sample)
            if row["samples"]:
                row["status"] = "sample_only"
        except Exception as exc:
            row["error"] = error_code(exc)
        results.append(row)
    return results


def inventory_summary(report, required):
    counts = Counter(row["account"] for row in report["candidates"])
    return {account: counts.get(account, 0) if report["collection_complete"] else None
            for account, platform in sorted(required)}


def main():
    if os.getenv("INVENTORY_ONLY") != "true":
        print("FACEBOOK_INSIGHTS_PROBE " + json.dumps(probe_facebook(META_TARGETS, get_meta_page_info, graph_pages, graph_get), ensure_ascii=False), flush=True)
    now = datetime.now(TZ)
    snapshot, errors = collect_instagram_snapshot(include_pages=False, excluded_accounts=EXCLUDED_ACCOUNTS)
    required = expected_instagram_sources(META_TARGETS, excluded_accounts=EXCLUDED_ACCOUNTS)
    report = assess(snapshot, now.isoformat(), now=now, expected_sources=required, collection_errors=errors)
    print("CLEANUP_READONLY_PROBE " + json.dumps({
        "complete": report["collection_complete"],
        "required_accounts": len(required),
        "candidate_count": len(report["candidates"]),
        "candidate_counts_by_account": inventory_summary(report, required),
        "configured_automatic_deletion": os.getenv("OBSERVED_LOW_VIEW_DELETE_ENABLED", "").strip().lower() == "true",
        "held_count": len(report["held"]),
        "unavailable_sources": report["unavailable_sources"],
        "collection_errors": report["collection_errors"],
        "deletion_requests": 0
    }, ensure_ascii=False), flush=True)
    return 0 if report["collection_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
