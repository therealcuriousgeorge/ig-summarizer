"""
export_parser.py — Parses Instagram's official data-export JSON reports
(saved_posts.json and saved_collections.json) into a unified list of
plain Python dicts, one per saved item.

Handles two known JSON export quirks:
  - Meta's exports mis-encode non-ASCII text: each UTF-8 byte ends up
    escaped as its own \\uXXXX codepoint. We undo this with a latin-1
    round trip (the standard fix for Facebook/Instagram data exports).
  - The same saved item can appear in saved_posts.json (the flat list of
    everything you've ever saved) and/or inside one or more collections
    in saved_collections.json. Records are merged by reel id so each
    item lists every collection it belongs to.
"""

import json
import re
from pathlib import Path
from typing import Optional

REEL_ID_RE = re.compile(r"instagram\.com/(?:reel|p|tv)/([A-Za-z0-9_-]+)/?")


def fix_mojibake(text: str) -> str:
    """Undo Meta's export mis-encoding (UTF-8 bytes escaped as separate codepoints)."""
    if not text:
        return text
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeDecodeError, UnicodeEncodeError):
        return text


def _label(label_values: list, label: str) -> str:
    """Return the first non-empty value for a given label in a label_values list."""
    for lv in label_values:
        if lv.get("label") == label and lv.get("value"):
            return fix_mojibake(lv["value"])
    return ""


def _group(label_values: list, title: str) -> list:
    """Return the raw list under a titled group (e.g. Hashtags, Owner, Media)."""
    for lv in label_values:
        if lv.get("title") == title:
            return lv.get("dict", [])
    return []


def _extract_hashtags(label_values: list) -> list:
    tags = []
    for entry in _group(label_values, "Hashtags"):
        name = _label(entry.get("dict", []), "Name")
        if name:
            tags.append(name)
    return tags


def _extract_owner(label_values: list):
    owners = _group(label_values, "Owner")
    if not owners:
        return "", ""
    fields = owners[0].get("dict", [])
    return _label(fields, "Name"), _label(fields, "Username")


def _reel_id_from_url(url: str) -> Optional[str]:
    match = REEL_ID_RE.search(url or "")
    return match.group(1) if match else None


def _parse_item(label_values: list, saved_at) -> Optional[dict]:
    url = _label(label_values, "URL")
    reel_id = _reel_id_from_url(url)
    if not reel_id:
        return None

    owner_name, owner_username = _extract_owner(label_values)

    return {
        "reel_id": reel_id,
        "url": url,
        "caption": _label(label_values, "Caption"),
        "title": _label(label_values, "Title"),
        "hashtags": _extract_hashtags(label_values),
        "owner_name": owner_name,
        "owner_username": owner_username,
        "saved_at": saved_at,
        "collections": [],
    }


def parse_saved_posts(path: Path) -> dict:
    """Parse saved_posts.json into {reel_id: record}."""
    data = json.loads(path.read_text(encoding="utf-8"))
    records = {}
    for post in data:
        record = _parse_item(post.get("label_values", []), post.get("timestamp"))
        if record:
            records[record["reel_id"]] = record
    return records


def parse_saved_collections(path: Path) -> dict:
    """
    Parse saved_collections.json into {reel_id: record}, with each
    record's "collections" field populated from the collection(s) it
    was found under.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    records = {}

    for collection in data:
        label_values = collection.get("label_values", [])
        name = fix_mojibake(_label(label_values, "Name")).strip()

        update_time = None
        for lv in label_values:
            if lv.get("label") == "Update time":
                update_time = lv.get("timestamp_value")

        for media_entry in _group(label_values, "Media"):
            record = _parse_item(media_entry.get("dict", []), update_time)
            if not record:
                continue

            existing = records.get(record["reel_id"])
            if existing:
                if name and name not in existing["collections"]:
                    existing["collections"].append(name)
            else:
                if name:
                    record["collections"] = [name]
                records[record["reel_id"]] = record

    return records


def load_export(export_dir: Path) -> list:
    """
    Load and merge saved_posts.json + saved_collections.json from an
    extracted export directory (the directory containing
    your_instagram_activity/saved/*.json).

    Returns a de-duplicated list of records, one per unique reel id,
    each with a "collections" field listing every collection it belongs
    to (empty list if it's an uncategorized "quick save").
    """
    saved_dir = export_dir / "your_instagram_activity" / "saved"
    posts_path = saved_dir / "saved_posts.json"
    collections_path = saved_dir / "saved_collections.json"

    if not posts_path.exists() and not collections_path.exists():
        raise FileNotFoundError(
            f"No saved_posts.json or saved_collections.json found under {saved_dir}. "
            "Make sure the Instagram export was requested in JSON format "
            "(not HTML) — Accounts Center → Download your information → "
            "Format: JSON."
        )

    posts = parse_saved_posts(posts_path) if posts_path.exists() else {}
    collection_items = parse_saved_collections(collections_path) if collections_path.exists() else {}

    merged = dict(posts)
    for reel_id, record in collection_items.items():
        if reel_id in merged:
            for col in record["collections"]:
                if col not in merged[reel_id]["collections"]:
                    merged[reel_id]["collections"].append(col)
        else:
            merged[reel_id] = record

    return list(merged.values())
