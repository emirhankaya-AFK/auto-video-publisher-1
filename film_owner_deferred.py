"""Exact owner-approved Film Instagram exception; never a publication receipt."""
from expired_ig_container_recovery import (
    FILM17_SOURCE_ID, FILM17_FILENAME, FILM17_SOURCE_SHA256, FILM17_CAPTION_HASH,
    FILM17_CONTAINER_ID,
)

CONTAINERS = {FILM17_CONTAINER_ID, "17908115514599675"}


def film17_disposition(route, platform, item, entry):
    if route != "film" or platform != "instagram":
        return "normal"
    if item.get("id") != FILM17_SOURCE_ID and item.get("name") != FILM17_FILENAME:
        return "normal"
    if (item.get("id") != FILM17_SOURCE_ID or item.get("name") != FILM17_FILENAME
            or not isinstance(entry, dict)
            or entry.get("route") != route or entry.get("platform") != platform
            or entry.get("file") != FILM17_FILENAME
            or entry.get("source_sha256") != FILM17_SOURCE_SHA256
            or entry.get("caption_hash") != FILM17_CAPTION_HASH):
        return "hold"
    if entry.get("status") == "done" and str(entry.get("post_id") or "").isdecimal():
        return "normal"
    failure = entry.get("failure")
    if (entry.get("status") not in {"uncertain", "held"}
            or entry.get("post_id") or entry.get("container_publish_attempted")
            or not isinstance(failure, dict)
            or str(failure.get("container_id")) not in CONTAINERS
            or failure.get("stage") != "Instagram ikili video aktarımı"
            or failure.get("http_status") != 400
            or failure.get("safe_to_repost") is not False):
        return "hold"
    return "defer"


def preserve_deferred(entry):
    """Keep original uncertainty and receipt; never authorize retry."""
    entry.setdefault("owner_deferred", {
        "approved_day": "2026-12-14",
        "reason": "owner_approved_skip_blocked_instagram_part_17",
        "publication_confirmed": False,
        "retry_authorized": False,
        "requires_fresh_source_and_publication_reconciliation": True,
    })
