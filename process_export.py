#!/usr/bin/env python3
"""
process_export.py — Ingest an Instagram data export into the saved-items
catalog, without ever re-adding an item that's already there.

Usage:

  # Process a single export (a .zip download, or an already-extracted folder)
  python process_export.py /path/to/instagram-username-*.zip
  python process_export.py /path/to/extracted/export/root

  # Scan ~/Downloads for new export zips and process any not seen before.
  # This is what the LaunchAgent (com.venkat.ig-summarizer.watch-downloads.plist)
  # runs automatically whenever something changes in ~/Downloads.
  python process_export.py --watch
"""

import shutil
import tempfile
import zipfile
from pathlib import Path

import click

import catalog
import config
import notes_exporter
from categorizer import Categorizer
from export_parser import load_export

WATCH_LEDGER = Path(__file__).parent / "catalog" / "processed_exports.txt"


def _resolve_export_dir(path: Path) -> Path:
    """Accept either a .zip export or an already-extracted export directory."""
    if path.is_file() and path.suffix == ".zip":
        tmp_dir = Path(tempfile.mkdtemp(prefix="ig-export-"))
        with zipfile.ZipFile(path) as zf:
            zf.extractall(tmp_dir)
        return tmp_dir
    return path


def _sync_to_icloud(md_path: str, html_path: str):
    if not config.ICLOUD_CATALOG_DIR:
        return
    try:
        config.ICLOUD_CATALOG_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy(md_path, config.ICLOUD_CATALOG_DIR / "catalog.md")
        shutil.copy(html_path, config.ICLOUD_CATALOG_DIR / "catalog.html")
        click.echo(f"  Synced to iCloud Drive: {config.ICLOUD_CATALOG_DIR}")
    except OSError as e:
        click.echo(f"  Warning: could not sync to iCloud Drive: {e}")


def _sync_to_apple_notes(all_rows):
    if not config.SYNC_APPLE_NOTES:
        return
    try:
        notes_exporter.sync_catalog_to_apple_notes(
            all_rows,
            catalog._group_by_category,
            title=config.APPLE_NOTES_TITLE,
            account=config.APPLE_NOTES_ACCOUNT,
        )
        click.echo(f"  Synced to Apple Notes: \"{config.APPLE_NOTES_TITLE}\"")
    except Exception as e:
        click.echo(f"  Warning: could not sync to Apple Notes: {e}")


def ingest(export_path: Path, backend: str = None, model: str = None) -> int:
    """Ingest one export path (zip or directory). Returns count of new items added."""
    export_dir = _resolve_export_dir(export_path)

    click.echo(f"Parsing export: {export_path}")
    records = load_export(export_dir)
    click.echo(f"  Found {len(records)} unique saved item(s) in export.")

    existing_ids = catalog.load_existing_ids()
    new_records = [r for r in records if r["reel_id"] not in existing_ids]
    click.echo(
        f"  {len(new_records)} new item(s) to add "
        f"({len(records) - len(new_records)} already in catalog)."
    )

    if new_records:
        categorizer = Categorizer(backend=backend, model=model)
        click.echo(f"  Categorizing new items with backend={categorizer.backend!r}, model={categorizer._model!r}...")
        for i, record in enumerate(new_records, 1):
            result = categorizer.categorize(record)
            record.update(result)
            if i % 10 == 0 or i == len(new_records):
                click.echo(f"    {i}/{len(new_records)}")

        catalog.append_rows(new_records)

    all_rows = catalog.load_all_rows()
    md_path = catalog.render_markdown(all_rows)
    html_path = catalog.render_html(all_rows)
    _sync_to_icloud(md_path, html_path)
    _sync_to_apple_notes(all_rows)

    click.echo(f"  Catalog now has {len(all_rows)} item(s) total.")
    return len(new_records)


def _load_ledger() -> set:
    if not WATCH_LEDGER.exists():
        return set()
    return {line.strip() for line in WATCH_LEDGER.read_text().splitlines() if line.strip()}


def _append_ledger(name: str):
    WATCH_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with WATCH_LEDGER.open("a", encoding="utf-8") as f:
        f.write(name + "\n")


def watch_scan(downloads_dir: Path, pattern: str, backend: str = None, model: str = None):
    """Scan downloads_dir for export zips not yet processed, and ingest each."""
    processed = _load_ledger()
    candidates = sorted(downloads_dir.glob(pattern))
    new_zips = [p for p in candidates if p.name not in processed]

    if not new_zips:
        click.echo("No new Instagram export zips found.")
        return

    for zip_path in new_zips:
        click.echo(f"\n=== Processing {zip_path.name} ===")
        try:
            ingest(zip_path, backend=backend, model=model)
        except Exception as e:
            click.echo(f"  Error processing {zip_path.name}: {e}")
            continue
        _append_ledger(zip_path.name)


@click.command()
@click.argument("export_path", required=False, type=click.Path(exists=True, path_type=Path))
@click.option("--watch", is_flag=True, help="Scan for new Instagram export zips in --downloads-dir instead of processing a single path.")
@click.option("--downloads-dir", default=str(config.WATCH_DOWNLOADS_DIR), show_default=True, type=click.Path(path_type=Path))
@click.option("--pattern", default=config.WATCH_ZIP_PATTERN, show_default=True, help="Glob pattern for export zip filenames.")
@click.option("--backend", default=None, type=click.Choice(["ollama", "claude"]), help=f"Categorization backend. [default: {config.CATEGORIZER_BACKEND}]")
@click.option("--model", default=None, help="Model name override for the chosen backend.")
def main(export_path, watch, downloads_dir, pattern, backend, model):
    """Ingest EXPORT_PATH (a .zip or extracted folder) into the saved-items catalog."""
    if watch:
        watch_scan(downloads_dir, pattern, backend=backend, model=model)
    elif export_path:
        ingest(export_path, backend=backend, model=model)
    else:
        raise click.UsageError("Provide EXPORT_PATH or use --watch.")


if __name__ == "__main__":
    main()
