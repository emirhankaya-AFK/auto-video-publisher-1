"""Owner-authorized complete catalog rounds; confirmed receipts only."""
import copy
import re

ROUTES = {"tarladaki", "penguen", "gonle", "daily_laugh", "film"}


def _confirmed(row, route, platform, item, live, caption_key, remote_day):
    pid = str(row.get("post_id") or "")
    if (row.get("status") != "done" or row.get("route") != route
            or row.get("platform") != platform or row.get("file") != item["name"]
            or not pid.isdecimal() or not isinstance(row.get("day"), str)):
        return False
    # A persisted real upload/migration receipt remains valid even if the
    # low-view cleanup removed its remote post or history has rolled off.
    if row.get("publication_run_id") or row.get("proof") == "verified-afk-log":
        return True
    receipt = live.get(pid)
    if not receipt or row.get("reconciliation_proof") == "unique_platform_history_caption":
        return False
    try:
        remote_caption = receipt.get("description") or receipt.get("caption") or ""
        return (remote_day(receipt) == row["day"]
                and caption_key(remote_caption) == row.get("caption_hash"))
    except (ValueError, TypeError, RuntimeError, KeyError):
        return False


def reserve_replay(state, route, page, videos, platforms, counts, due, histories,
                   day, run_id, caption_key, remote_day, caption_loader=None):
    if route not in ROUTES or not run_id or not videos:
        return None
    entries = state["entries"]
    ids = [str(item["id"]) for item in videos]
    if len(set(ids)) != len(ids):
        return None
    cycles = state.setdefault("archive_replay_cycles", {})
    candidates = {}
    for p in platforms:
        if counts.get(p, 0) >= due:
            continue
        # A replay is not permission to retry an ambiguous provider write.
        if any(row.get("route") == route and row.get("platform") == p
               and row.get("day") == day and row.get("status") in {"intent", "uncertain"}
               for row in entries.values()):
            continue
        live = {str(r.get("id")): r for r in histories.get(p, [])}
        rows = {str(item["id"]): entries.get(f"{route}:{p}:{item['id']}", {})
                for item in videos}
        # Each destination must have completed the entire original catalog.
        # A damaged/unknown source is not a completed video.
        if not all(_confirmed(rows[str(item["id"])], route, p, item, live,
                              caption_key, remote_day) for item in videos):
            continue
        cycle_key = f"{route}:{p}"
        cycle = cycles.get(cycle_key)
        if cycle is None:
            cycle = {"number": 2, "members": ids, "seen": []}
        else:
            cycle = copy.deepcopy(cycle)
            if (type(cycle.get("number")) is not int or cycle["number"] < 2
                    or not isinstance(cycle.get("members"), list)
                    or not isinstance(cycle.get("seen"), list)):
                continue
        number = cycle["number"]
        prior_members = set(cycle["members"])
        seen = set(cycle["seen"]) & set(ids)
        # New items published normally join the current round, not a separate
        # catch-up round. Only confirmed replay rows advance existing members.
        seen.update(i for i in ids if i not in prior_members
                    or rows[i].get("archive_replay_cycle") == number)
        if seen == set(ids):
            number += 1
            seen.clear()
        cycles[cycle_key] = {"number": number, "members": ids,
                             "seen": [i for i in ids if i in seen]}
        item = next(item for item in videos if str(item["id"]) not in seen)
        row = rows[str(item["id"])]
        if row["day"] >= day:
            continue
        caption = row.get("publish_caption")
        if not isinstance(caption, str) or not caption.strip():
            receipt = live.get(str(row["post_id"]), {})
            caption = receipt.get("description") or receipt.get("caption")
        if not isinstance(caption, str) or not caption.strip():
            if caption_loader is None:
                continue
            try:
                caption = caption_loader(item, p)
            except (OSError, RuntimeError, ValueError, KeyError):
                continue
        if not isinstance(caption, str) or not caption.strip():
            continue
        candidates[p] = (item, row, caption, number)
    if not candidates:
        return None
    # Maintain catalog order independently for Facebook and Instagram.
    selected_id = min((str(v[0]["id"]) for v in candidates.values()), key=ids.index)
    targets = [p for p in platforms if p in candidates
               and str(candidates[p][0]["id"]) == selected_id]
    item = candidates[targets[0]][0]
    archive = state.setdefault("archive_replay_receipts", {})
    captions = {}
    for p in targets:
        _, row, caption, number = candidates[p]
        key = f"{route}:{p}:{item['id']}"
        receipt_key = key + ":" + str(row["post_id"])
        archive.setdefault(receipt_key, copy.deepcopy(row))
        entry = dict(route=route, platform=p, status="intent", file=item["name"],
                     source_id=str(item["id"]), day=day, run_id=run_id,
                     caption_hash=caption_key(caption), publish_caption=caption,
                     caption_source=row.get("caption_source") or "archive-replay",
                     prepublish_retry_count=0, archive_replay=True,
                     archive_replay_receipt=receipt_key, archive_replay_cycle=number)
        if re.fullmatch(r"[0-9a-f]{64}", str(row.get("source_sha256", ""))):
            entry["source_sha256"] = row["source_sha256"]
        entries[key] = entry
        captions[p] = caption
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
        cycle = state.get("archive_replay_cycles", {}).get(f"{item['route']}:{p}", {})
        if (row.get("archive_replay") is not True or row.get("run_id") != run_id
                or row.get("status") != "intent" or prior.get("status") != "done"
                or prior.get("route") != item["route"] or prior.get("platform") != p
                or prior.get("file") != item["name"] or row.get("file") != item["name"]
                or not str(prior.get("post_id") or "").isdecimal()
                or not isinstance(prior.get("day"), str)
                or prior["day"] >= row.get("day", "")
                or row.get("archive_replay_cycle") != cycle.get("number")
                or str(item["id"]) not in cycle.get("members", [])
                or str(item["id"]) in cycle.get("seen", [])
                or row.get("publish_caption") != item["captions"].get(p)):
            return False
    return True
