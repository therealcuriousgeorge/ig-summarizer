"""
notes_exporter.py — Exports video summaries to Bear Notes or Apple Notes.

Bear: uses the bear:// URL scheme (Bear must be installed and running).
Apple Notes: uses osascript/AppleScript (plain text only, no Markdown).

Two export modes:
  combined  — one note containing all video summaries (best for batches)
  individual — one note per video
"""

import html
import subprocess
import tempfile
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import List


# ---------------------------------------------------------------------------
# Bear
# ---------------------------------------------------------------------------

def _bear_create(title: str, body: str, tags: str) -> None:
    """Open a Bear create URL to create a new note."""
    params = urllib.parse.urlencode(
        {"title": title, "text": body, "tags": tags, "open_note": "no"},
        quote_via=urllib.parse.quote,
    )
    subprocess.run(["open", f"bear://x-callback-url/create?{params}"], check=True)


def _format_bear_video_block(video: dict, index: int, total: int) -> str:
    """Format a single video as a Markdown section for a Bear note."""
    uploader = video.get("uploader") or "unknown"
    url = video.get("url") or ""
    description = (video.get("description") or "").strip()
    summary = (video.get("summary") or "*(no summary)*").strip()
    transcript = (video.get("transcript") or "").strip()

    lines = [f"## {index}/{total} — @{uploader}"]
    if url:
        lines.append(f"[View on Instagram]({url})\n")
    lines.append(f"**Summary**\n{summary}")
    if description:
        lines.append(f"\n**Caption**\n{description}")
    if transcript:
        lines.append(f"\n**Transcript**\n{transcript}")
    return "\n\n".join(lines)


def export_to_bear_combined(videos: List[dict], tags: str = "instagram,video-summary") -> None:
    """Create a single Bear note containing summaries of all videos."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    title = f"Instagram Summaries — {now}"

    sections = [
        _format_bear_video_block(v, i + 1, len(videos))
        for i, v in enumerate(videos)
    ]
    body = f"# {title}\n\n" + "\n\n---\n\n".join(sections)

    print(f'\nCreating combined Bear note: "{title}"')
    _bear_create(title, body, tags)
    print("Done — check Bear.")


def export_to_bear_individual(videos: List[dict], tags: str = "instagram,video-summary") -> None:
    """Create one Bear note per video."""
    for i, video in enumerate(videos):
        uploader = video.get("uploader") or "unknown"
        video_id = video.get("id", f"video-{i+1}")
        title = f"@{uploader} — {video_id}"
        body = _format_bear_video_block(video, 1, 1)

        print(f'  Creating Bear note: "{title}"')
        _bear_create(title, body, tags)

    print(f"\nCreated {len(videos)} Bear note(s).")


# ---------------------------------------------------------------------------
# Apple Notes
# ---------------------------------------------------------------------------

def _apple_notes_create(title: str, body: str) -> None:
    """Create a note in Apple Notes via AppleScript (plain text)."""
    # Escape double quotes and backslashes for AppleScript
    safe_title = title.replace("\\", "\\\\").replace('"', '\\"')
    safe_body = body.replace("\\", "\\\\").replace('"', '\\"')

    script = f'''
    tell application "Notes"
        tell account "iCloud"
            make new note with properties {{name:"{safe_title}", body:"{safe_body}"}}
        end tell
    end tell
    '''
    subprocess.run(["osascript", "-e", script], check=True)


def _format_apple_notes_video_block(video: dict, index: int, total: int) -> str:
    uploader = video.get("uploader") or "unknown"
    url = video.get("url") or ""
    description = (video.get("description") or "").strip()
    summary = (video.get("summary") or "(no summary)").strip()
    transcript = (video.get("transcript") or "").strip()

    parts = [f"[{index}/{total}] @{uploader}"]
    if url:
        parts.append(f"URL: {url}")
    parts.append(f"\nSummary:\n{summary}")
    if description:
        parts.append(f"\nCaption:\n{description}")
    if transcript:
        parts.append(f"\nTranscript:\n{transcript}")
    return "\n".join(parts)


def export_to_apple_notes_combined(videos: List[dict]) -> None:
    """Create a single Apple Note containing summaries of all videos."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    title = f"Instagram Summaries — {now}"

    sections = [
        _format_apple_notes_video_block(v, i + 1, len(videos))
        for i, v in enumerate(videos)
    ]
    body = "\n\n---\n\n".join(sections)

    print(f'\nCreating Apple Note: "{title}"')
    _apple_notes_create(title, body)
    print("Done — check Apple Notes.")


def export_to_apple_notes_individual(videos: List[dict]) -> None:
    """Create one Apple Note per video."""
    for i, video in enumerate(videos):
        uploader = video.get("uploader") or "unknown"
        video_id = video.get("id", f"video-{i+1}")
        title = f"@{uploader} — {video_id}"
        body = _format_apple_notes_video_block(video, 1, 1)

        print(f'  Creating Apple Note: "{title}"')
        _apple_notes_create(title, body)

    print(f"\nCreated {len(videos)} Apple Note(s).")


# ---------------------------------------------------------------------------
# Apple Notes — persistent saved-items catalog note
#
# Unlike export_to_apple_notes_*, which always create a brand-new note,
# sync_catalog_to_apple_notes finds-or-updates a single note by a fixed
# title, so re-running process_export.py refreshes that same note in
# place instead of piling up a new note on every run.
# ---------------------------------------------------------------------------

def _escape_applescript(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _build_catalog_notes_body(rows: List[dict], group_by_category) -> str:
    """Render the catalog as simple HTML that Apple Notes' rich-text body accepts."""
    groups = group_by_category(rows)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    parts = [
        "<div><b>Instagram Saved Items Catalog</b></div>",
        f"<div>{len(rows)} items across {len(groups)} categories &middot; updated {now}</div>",
        "<div><br/></div>",
    ]
    for category, items in groups.items():
        parts.append(f"<div><b>{html.escape(category)} ({len(items)})</b></div>")
        for item in sorted(items, key=lambda r: r.get("saved_at") or "", reverse=True):
            title = html.escape(item.get("title") or (item.get("caption", "")[:60]) or "(untitled)")
            summary = html.escape(item.get("summary") or "")
            url = html.escape(item.get("url", ""))
            owner = item.get("owner_username") or ""
            saved_at = item.get("saved_at") or ""
            meta = " &middot; ".join(x for x in [f"@{owner}" if owner else "", saved_at] if x)

            line = f'<div>&bull; <a href="{url}">{title}</a>'
            if meta:
                line += f" &mdash; <i>{html.escape(meta)}</i>"
            line += "</div>"
            if summary:
                line += f'<div style="margin-left:16px;">{summary}</div>'
            parts.append(line)
        parts.append("<div><br/></div>")

    return "".join(parts)


def sync_catalog_to_apple_notes(rows: List[dict], group_by_category, title: str, account: str = "iCloud") -> None:
    """
    Create-or-update a single persistent Apple Note containing the full
    saved-items catalog. Safe to call on every process_export.py run —
    it always refreshes the same note (matched by exact title) instead
    of creating a new one.
    """
    body_html = _build_catalog_notes_body(rows, group_by_category)
    safe_title = _escape_applescript(title)
    safe_body = _escape_applescript(body_html)

    script = (
        'tell application "Notes"\n'
        f'    tell account "{account}"\n'
        f'        set matchingNotes to notes whose name is "{safe_title}"\n'
        "        if (count of matchingNotes) > 0 then\n"
        f'            set body of item 1 of matchingNotes to "{safe_body}"\n'
        "        else\n"
        f'            make new note with properties {{name:"{safe_title}", body:"{safe_body}"}}\n'
        "        end if\n"
        "    end tell\n"
        "end tell\n"
    )

    # Write to a temp .applescript file rather than passing via `-e`, since
    # the catalog body can be tens of KB and this is more robust/debuggable.
    with tempfile.NamedTemporaryFile("w", suffix=".applescript", delete=False, encoding="utf-8") as f:
        f.write(script)
        script_path = f.name

    try:
        subprocess.run(["osascript", script_path], check=True, capture_output=True, text=True)
    finally:
        Path(script_path).unlink(missing_ok=True)
