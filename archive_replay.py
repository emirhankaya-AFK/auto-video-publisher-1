"""Owner-authorized recycling of confirmed old Meta videos after fresh stock is exhausted."""
import copy
import re

ROUTES = {"tarladaki", "penguen", "gonle", "daily_laugh"}


def reserve_replay(state, route, page, videos, platforms, counts, due, histories,
                   day, run_id, caption_key, remote_day):
    if route not in ROUTES or not run_id:
        return None
    entries = state["entries"]
    targets = [p for p in platforms if counts.get(p, 0) < due]
    if not targets:
        return None
    # Never advance a replay while today's provider outcome is uncertain.
    if any(row.get("route") == route and row.get("platform") in targets
           and row.get("day") == day and row.get("status") in {"intent", "uncertain"}
           for row in entries.values()):
        return None
    live = {p: {str(r.get("id")): r for r in histories.get(p, [])} for p in targets}
    candidates = []
    for item in videos:
        old = {}
        captions = {}
        for p in targets:
            key = f"{route}:{p}:{item['id']}"
            row = entries.get(key, {})
            post_id = str(row.get("post_id") or "")
            receipt = live[p].get(post_id)
            if (row.get("status") != "done" or row.get("route") != route
                    or row.get("platform") != p or row.get("file") != item["name"]
                    or not post_id.isdecimal() or not receipt
                    or not isinstance(row.get("day"), str) or row["day"] >= day):
                break
            # Never recycle the same clip on the same platform on the same day.
            try:
                if remote_day(receipt) != row["day"]:
                    break
            except (ValueError, TypeError, RuntimeError, KeyError):
                break
            caption = row.get("publish_caption")
            remote_caption = receipt.get("description") or receipt.get("caption") or ""
            if (not isinstance(caption, str) or not caption.strip()
                    or caption_key(caption) != row.get("caption_hash")
                    or caption_key(remote_caption) != row.get("caption_hash")):
                break
            # Match a known exact receipt, never just a similar caption.
            old[p] = row
            captions[p] = caption
        if len(old) == len(targets):
            candidates.append((max(row["day"] for row in old.values()), item["name"], item, old, captions))
    if not candidates:
        return None
    _, _, item, old, captions = min(candidates, key=lambda x: (x[0], x[1], str(x[2]["id"])))
    archive = state.setdefault("archive_replay_receipts", {})
    for p, row in old.items():
        key = f"{route}:{p}:{item['id']}"
        receipt_key = key + ":" + str(row["post_id"])
        archive.setdefault(receipt_key, copy.deepcopy(row))
        entry = dict(route=route, platform=p, status="intent", file=item["name"],
                     source_id=str(item["id"]), day=day, run_id=run_id,
                     caption_hash=caption_key(captions[p]), publish_caption=captions[p],
                     caption_source=row.get("caption_source") or "archive-replay",
                     prepublish_retry_count=0, archive_replay=True,
                     archive_replay_receipt=receipt_key)
        if re.fullmatch(r"[0-9a-f]{64}", str(row.get("source_sha256", ""))):
            entry["source_sha256"] = row["source_sha256"]
        entries[key] = entry
    return dict(item, route=route, page=page, platforms=targets,
                captions=captions, caption_source="archive-replay", archive_replay=True)


def is_reserved_replay(item, state, run_id):
    if not item.get("archive_replay") or item.get("route") not in ROUTES or not run_id:
        return False
    archive = state.get("archive_replay_receipts", {})
    if not item.get("platforms"):
        return False
    for p in item["platforms"]:
        key = f"{item['route']}:{p}:{item['id']}"
        row = state["entries"].get(key, {})
        prior = archive.get(row.get("archive_replay_receipt"), {})
        if (row.get("archive_replay") is not True or row.get("run_id") != run_id
                or row.get("status") != "intent" or prior.get("status") != "done"
                or prior.get("route") != item["route"] or prior.get("platform") != p
                or prior.get("file") != item["name"] or row.get("file") != item["name"]
                or not str(prior.get("post_id") or "").isdecimal()
                or not isinstance(prior.get("day"), str)
                or prior["day"] >= row.get("day", "")
                or row.get("publish_caption") != item["captions"].get(p)):
            return False
    return True
