"""Owner-authorized Film Mağarası series transition, source selection only.

Bıçkın Part 8 must remain held because the present Drive source visually
duplicates Part 3. This module selects an intact DIFFERENT series without
altering any old post, source ID, saved intent or legacy platform receipt.
Selection alone never grants permission to publish.
"""
from __future__ import annotations

import re

SERIES_PREFIX = "En_Buyuk_Saban"
EXPECTED_PARTS = 32
ALLOWED_ROUTES = frozenset({"film", "film_second"})
EXACT_MP4 = re.compile(r"^En_Buyuk_Saban_Part_([1-9][0-9]*)\.mp4$")


def switch_film_source(route, videos, catalog):
    """Allow only canonical Part 1..32 after all paired TXT files are present.

    Publication still requires the original Meta preflight, remote-history
    checks, exact captions, source preparation, dedupe and durable post IDs.
    All previous Bıçkın and Yoksul ledger records remain unchanged.
    """
    if route not in ALLOWED_ROUTES:
        return list(videos)
    if not isinstance(catalog, dict) or not isinstance(videos, list):
        raise ValueError("film_source_inventory_invalid")
    expected_video_names = {
        f"{SERIES_PREFIX}_Part_{p}.mp4" for p in range(1, EXPECTED_PARTS + 1)}
    expected_txt_names = {
        f"{SERIES_PREFIX}_Part_{p}.txt" for p in range(1, EXPECTED_PARTS + 1)}
    if not expected_video_names.issubset(catalog) or not expected_txt_names.issubset(catalog):
        raise RuntimeError("new_film_source_or_txt_incomplete")
    selected = []
    parts = set()
    for v in videos:
        if not isinstance(v, dict) or not isinstance(v.get("name"), str):
            raise ValueError("film_source_row_invalid")
        match = EXACT_MP4.fullmatch(v["name"])
        if not match:
            continue
        part = int(match.group(1))
        if part > EXPECTED_PARTS or part in parts or not str(v.get("id") or ""):
            raise ValueError("new_film_source_part_invalid")
        parts.add(part)
        selected.append(v)
    if parts != set(range(1, EXPECTED_PARTS + 1)):
        raise RuntimeError("new_film_source_selection_incomplete")
    return selected


EXCLUDED_LEGACY_SERIES = frozenset({
    "avanak apti",
    "bickin",
    "yoksul 1986",
    "en buyuk saban",
})
DUPLICATE_EXPORT_SUFFIX = re.compile(r"\s*\(\d+\)$")


def _handoff_complete(route, handoff_videos, state, platforms):
    entries = state.get("entries", {}) if isinstance(state, dict) else {}
    if not isinstance(entries, dict) or not handoff_videos or not platforms:
        return False
    done_files = {
        (row.get("platform"), row.get("file"))
        for row in entries.values()
        if isinstance(row, dict) and row.get("route") == route and row.get("status") == "done"
    }
    for video in handoff_videos:
        vid = str(video.get("id") or "")
        name = video.get("name")
        for platform in platforms:
            entry = entries.get(f"{route}:{platform}:{vid}")
            if isinstance(entry, dict) and entry.get("status") == "done":
                continue
            if (platform, name) in done_files:
                continue
            return False
    return True


def select_post_handoff_film_series(route, handoff_videos, all_videos, catalog, state, platforms):
    """Continue with remaining complete film series once En_Buyuk_Saban 1-32 is done.

    Historical abandoned/completed series (Avanak Apti, Bıçkın, Yoksul 1986,
    En Büyük Şaban) remain excluded so old held/uncertain intents are never
    touched or retried.
    """
    if route not in ALLOWED_ROUTES or not _handoff_complete(route, handoff_videos, state, platforms):
        return list(handoff_videos), False
    from pathlib import Path
    from ordered_channels import parse_order

    grouped = {}
    for video in all_videos:
        if not isinstance(video, dict) or not isinstance(video.get("name"), str):
            continue
        stem = Path(video["name"]).stem
        if DUPLICATE_EXPORT_SUFFIX.search(stem):
            continue
        order = parse_order(stem, "film")
        if not order:
            continue
        series_key, part_num = order
        if series_key in EXCLUDED_LEGACY_SERIES or part_num < 1:
            continue
        if f"{stem}.txt" not in catalog or not str(video.get("id") or ""):
            continue
        grouped.setdefault(series_key, {})[part_num] = video

    selected = []
    for series_key in sorted(grouped):
        parts_map = grouped[series_key]
        max_part = max(parts_map)
        if max_part < 2 or set(parts_map) != set(range(1, max_part + 1)):
            continue
        for part_num in range(1, max_part + 1):
            selected.append(parts_map[part_num])
    return selected, True
