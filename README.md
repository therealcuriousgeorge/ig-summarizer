# ig-summarizer

Download Instagram Reels, transcribe the audio with [Whisper](https://github.com/openai/whisper), summarize with [Claude](https://www.anthropic.com), and push the results straight into **Bear** or **Apple Notes**.

## How it works

```
Instagram URL / URL list
        ↓
   yt-dlp (download video + caption)
        ↓
   Whisper (transcribe audio)
        ↓
   Claude claude-opus-4-7 (summarize)
        ↓
   Bear Notes / Apple Notes
```

## Setup

### 1. Install system dependencies

```bash
brew install ffmpeg yt-dlp
```

### 2. Install Python dependencies

```bash
pip install -r requirements.txt
```

> Python 3.10+ recommended.

### 3. Set your Anthropic API key

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

Add it to your `~/.zshrc` or `~/.zprofile` to persist it.

## Usage

### Summarize a single Reel

```bash
python main.py --url https://www.instagram.com/reel/ABC123/
```

### Summarize all Reels from a profile

```bash
python main.py --url https://www.instagram.com/username/reels/ --limit 20
```

### Summarize a saved list of URLs

Create a text file with one URL per line (lines starting with `#` are ignored):

```
# my saved reels
https://www.instagram.com/reel/ABC123/
https://www.instagram.com/reel/DEF456/
```

Then run:

```bash
python main.py --urls-file my_reels.txt
```

### One note per video instead of a combined note

```bash
python main.py --urls-file my_reels.txt --individual
```

### Export to Apple Notes

```bash
python main.py --urls-file my_reels.txt --app apple_notes
```

### Use a more accurate Whisper model

```bash
python main.py --urls-file my_reels.txt --whisper-model medium
```

| Model  | Speed  | Accuracy |
|--------|--------|----------|
| tiny   | fastest | lowest  |
| base   | fast    | good    |
| small  | medium  | better  |
| medium | slow    | great   |
| large  | slowest | best    |

### Private or age-restricted content

Pass your browser name to extract session cookies:

```bash
python main.py --url https://www.instagram.com/username/ --cookies chrome
```

Supported browsers: `chrome`, `firefox`, `safari`, `edge`.

## All options

```
Options:
  --url TEXT                  Instagram profile or reel URL.
  --urls-file PATH            Text file with one Instagram URL per line.
  --app [bear|apple_notes]    Note-taking app to export to.  [default: bear]
  --combined / --individual   One combined note or one note per video.  [default: combined]
  --whisper-model TEXT        Whisper model size.  [default: base]
  --cookies BROWSER           Browser to extract cookies from.
  --limit INTEGER             Max videos to download from a profile URL.
  --output-dir PATH           Directory for downloaded videos.  [default: ~/ig-summarizer-downloads]
  --help                      Show this message and exit.
```

## Caching

Downloaded videos, transcripts (`.transcript`), and summaries (`.summary`) are saved as sidecar files next to each video in `~/ig-summarizer-downloads/`. Re-running the tool skips already-processed videos automatically.

## Notes on Instagram

- **Public profiles** work without cookies.
- **Private profiles / saved collections** require `--cookies <browser>` with a logged-in session.
- Instagram rate-limits aggressively — a 2-second delay between downloads is applied by default.
- Instagram does not have official "playlists". To use a saved collection, export the URLs manually into a `--urls-file`.

## Saved-items catalog (recurring, no duplicates)

Instagram has no API for reading your saved posts/collections, so there's no way to
fully automate pulling them. Instead, `process_export.py` ingests Instagram's own
"Download your information" export — which already includes every saved item's
caption, hashtags, owner, timestamp, and collection membership — with zero web
scraping or login automation.

### One-time setup

```bash
ollama pull gemma3:12b   # or any other local model; see config.CATEGORIZER_BACKEND
```

By default, `categorizer.py` uses a local [Ollama](https://ollama.com) model
(`gemma3:12b`) to generate a title, summary, and topic for each saved item — no API
key, no per-item cost, fully private. Pass `--backend claude` (with
`ANTHROPIC_API_KEY` set) instead for higher-quality categorization at a small cost
per new item.

### Monthly workflow

1. In Instagram: **Settings → Accounts Center → Your information and permissions →
   Export your information → Create export**. Set the date range to **All time**
   and format to **JSON**, then download the resulting zip once Instagram emails you.
2. Run:
   ```bash
   python process_export.py ~/Downloads/instagram-<username>-<date>-<id>.zip
   ```
   This dedups against everything already in the catalog (keyed by each post's
   stable reel ID), categorizes only genuinely new items, and regenerates
   `catalog/catalog.md` and `catalog/catalog.html`.
3. Both views are also copied to iCloud Drive
   (`~/Library/Mobile Documents/com~apple~CloudDocs/ig-summarizer-catalog/`) so you
   can open `catalog.html` from **Files → ig-summarizer-catalog** on your iPhone
   (opens in Safari) or from Finder on any Mac — no server or hosting needed.
4. The same catalog is also synced into a single persistent Apple Note titled
   **“Instagram Saved Items Catalog”** (`config.APPLE_NOTES_TITLE`). Every run
   finds that note by title and overwrites its body in place — it never creates
   a second note — so it's viewable/searchable in Notes on all your devices via
   iCloud sync. Set `config.SYNC_APPLE_NOTES = False` to disable this. The first
   run may prompt for permission to let your terminal/script control Notes.app;
   approve it once.

### Fully automatic pickup (optional)

Install the LaunchAgent so any export zip you download to `~/Downloads` gets
processed automatically — the only manual step left is requesting + downloading
the export from Instagram itself:

```bash
cp com.venkat.ig-summarizer.watch-downloads.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.venkat.ig-summarizer.watch-downloads.plist
```

To stop it: `launchctl unload ~/Library/LaunchAgents/com.venkat.ig-summarizer.watch-downloads.plist`.
Logs are written to `logs/watch-downloads.log` and `logs/watch-downloads.err.log`.

### Files this creates

- `catalog/all_saves.csv` — the source of truth (one row per saved item, Excel-openable)
- `catalog/catalog.md` / `catalog/catalog.html` — regenerated views grouped by
  collection (or inferred topic for uncategorized "quick saves"), each entry linking
  back to the original Instagram post
- `catalog/processed_exports.txt` — ledger of export zip filenames already ingested
  by `--watch`, so re-downloading the same export is a no-op
- `cache/categorize/<reel_id>.json` — per-item categorization cache so re-running
  never re-calls the model for items already processed
