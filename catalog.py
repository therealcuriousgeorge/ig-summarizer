"""
catalog.py — Maintains the master saved-items catalog (catalog/all_saves.csv)
and renders it as browsable Markdown and HTML views.

The CSV is the single source of truth, keyed by reel_id, so re-running
process_export.py against overlapping or repeated exports never creates
duplicate rows.
"""

import csv
import html as html_lib
from datetime import datetime, timezone
from pathlib import Path

CATALOG_DIR = Path(__file__).parent / "catalog"
CSV_PATH = CATALOG_DIR / "all_saves.csv"
MD_PATH = CATALOG_DIR / "catalog.md"
HTML_PATH = CATALOG_DIR / "catalog.html"

FIELDNAMES = [
    "reel_id", "url", "collections", "topic", "title", "summary",
    "owner_username", "owner_name", "hashtags", "saved_at", "caption",
]


def load_existing_ids() -> set:
    if not CSV_PATH.exists():
        return set()
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        return {row["reel_id"] for row in csv.DictReader(f)}


def load_all_rows() -> list:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _format_saved_at(saved_at) -> str:
    if not saved_at:
        return ""
    try:
        return datetime.fromtimestamp(int(saved_at), tz=timezone.utc).strftime("%Y-%m-%d")
    except (ValueError, TypeError, OSError):
        return ""


def append_rows(records) -> int:
    """Append new rows to the CSV. Returns the number of rows written."""
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    records = list(records)
    if not records:
        return 0

    is_new_file = not CSV_PATH.exists()
    with CSV_PATH.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if is_new_file:
            writer.writeheader()
        for r in records:
            writer.writerow({
                "reel_id": r["reel_id"],
                "url": r["url"],
                "collections": "; ".join(r.get("collections") or []),
                "topic": r.get("topic", ""),
                "title": r.get("title", ""),
                "summary": r.get("summary", ""),
                "owner_username": r.get("owner_username", ""),
                "owner_name": r.get("owner_name", ""),
                "hashtags": "; ".join(r.get("hashtags") or []),
                "saved_at": _format_saved_at(r.get("saved_at")),
                "caption": (r.get("caption") or "").replace("\n", " ").strip(),
            })
    return len(records)


def _group_by_category(rows: list) -> dict:
    groups = {}
    for row in rows:
        collections = [c.strip() for c in (row.get("collections") or "").split(";") if c.strip()]
        category = collections[0] if collections else (row.get("topic") or "Uncategorized")
        groups.setdefault(category, []).append(row)
    return dict(sorted(groups.items(), key=lambda kv: kv[0].lower()))


def render_markdown(rows: list) -> str:
    groups = _group_by_category(rows)
    lines = [
        "# Instagram Saved Items Catalog",
        f"_{len(rows)} items across {len(groups)} categories \u00b7 generated {datetime.now().strftime('%Y-%m-%d %H:%M')}_",
        "",
    ]
    for category, items in groups.items():
        lines.append(f"## {category} ({len(items)})")
        for item in sorted(items, key=lambda r: r.get("saved_at") or "", reverse=True):
            title = item.get("title") or (item.get("caption", "")[:60]) or "(untitled)"
            summary = item.get("summary") or ""
            owner = item.get("owner_username")
            saved_at = item.get("saved_at")
            meta = " \u00b7 ".join(x for x in [f"@{owner}" if owner else "", saved_at] if x)
            line = f"- [{title}]({item['url']})"
            if meta:
                line += f" \u2014 _{meta}_"
            if summary:
                line += f"\n  {summary}"
            lines.append(line)
        lines.append("")

    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    MD_PATH.write_text("\n".join(lines), encoding="utf-8")
    return str(MD_PATH)


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Instagram Saved Items Catalog</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; max-width: 720px; margin: 0 auto; padding: 16px; line-height: 1.4; }}
  h1 {{ font-size: 1.4rem; margin-bottom: 4px; }}
  .meta {{ color: #888; font-size: 0.85rem; margin-bottom: 16px; }}
  #search {{ width: 100%; box-sizing: border-box; padding: 10px 12px; font-size: 1rem; border-radius: 8px; border: 1px solid #ccc; margin-bottom: 20px; }}
  details {{ margin-bottom: 8px; border-bottom: 1px solid #eee; }}
  summary {{ font-weight: 600; padding: 10px 0; cursor: pointer; font-size: 1.05rem; }}
  .item {{ padding: 10px 0 10px 8px; border-top: 1px solid #f2f2f2; }}
  .item a.title {{ font-weight: 600; text-decoration: none; color: #1877f2; }}
  .item .summary {{ color: #444; font-size: 0.92rem; margin-top: 2px; }}
  .item .item-meta {{ color: #999; font-size: 0.8rem; margin-top: 4px; }}
  .hidden {{ display: none; }}
</style>
</head>
<body>
<h1>Instagram Saved Items Catalog</h1>
<div class="meta">{count} items across {group_count} categories \u00b7 generated {generated_at}</div>
<input id="search" type="search" placeholder="Search titles, captions, hashtags\u2026" oninput="filterItems(this.value)">
{sections}
<script>
function filterItems(query) {{
  query = query.trim().toLowerCase();
  document.querySelectorAll('.item').forEach(function(el) {{
    var match = !query || el.dataset.search.indexOf(query) !== -1;
    el.classList.toggle('hidden', !match);
  }});
  document.querySelectorAll('details').forEach(function(d) {{
    var anyVisible = d.querySelectorAll('.item:not(.hidden)').length > 0;
    d.classList.toggle('hidden', !anyVisible);
    if (query) d.setAttribute('open', '');
  }});
}}
</script>
</body>
</html>
"""


def render_html(rows: list) -> str:
    groups = _group_by_category(rows)
    sections = []
    for category, items in groups.items():
        item_html = []
        for item in sorted(items, key=lambda r: r.get("saved_at") or "", reverse=True):
            title = html_lib.escape(item.get("title") or (item.get("caption", "")[:60]) or "(untitled)")
            summary = html_lib.escape(item.get("summary") or "")
            owner = item.get("owner_username") or ""
            saved_at = item.get("saved_at") or ""
            search_blob = html_lib.escape(
                " ".join([
                    title, summary, item.get("caption", ""), item.get("hashtags", ""), owner,
                ]).lower()
            )
            meta_bits = " \u00b7 ".join(x for x in [f"@{owner}" if owner else "", saved_at] if x)
            item_html.append(
                f'<div class="item" data-search="{search_blob}">'
                f'<a class="title" href="{html_lib.escape(item["url"])}" target="_blank" rel="noopener">{title}</a>'
                + (f'<div class="summary">{summary}</div>' if summary else "")
                + (f'<div class="item-meta">{html_lib.escape(meta_bits)}</div>' if meta_bits else "")
                + "</div>"
            )
        sections.append(
            f"<details open><summary>{html_lib.escape(category)} ({len(items)})</summary>"
            + "".join(item_html) + "</details>"
        )

    out = HTML_TEMPLATE.format(
        count=len(rows),
        group_count=len(groups),
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        sections="\n".join(sections),
    )
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    HTML_PATH.write_text(out, encoding="utf-8")
    return str(HTML_PATH)
