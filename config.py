from pathlib import Path

# Directory where downloaded videos and sidecar files are stored
OUTPUT_DIR = Path.home() / "ig-summarizer-downloads"

# Where the saved-items catalog views (catalog.md / catalog.html) are also
# copied so they're viewable from your phone (Files app -> Safari) and any
# other Mac via iCloud Drive sync. Set to None to disable syncing.
ICLOUD_CATALOG_DIR = (
    Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "ig-summarizer-catalog"
)

# Default directory process_export.py --watch scans for new export zips
WATCH_DOWNLOADS_DIR = Path.home() / "Downloads"
WATCH_ZIP_PATTERN = "instagram-*.zip"

# Apple Notes: a single persistent note (matched by this exact title) is
# created on first run and refreshed in place on every subsequent run, so
# the catalog stays up to date in Notes without piling up duplicates.
SYNC_APPLE_NOTES = True
APPLE_NOTES_TITLE = "Instagram Saved Items Catalog"
APPLE_NOTES_ACCOUNT = "iCloud"

# Whisper model size: "base" is fastest, "large" is most accurate
# Options: tiny | base | small | medium | large
WHISPER_MODEL = "base"

# Claude model used for summarization
CLAUDE_MODEL = "claude-opus-4-7"

# Backend used by categorizer.py to generate titles/summaries/topics for
# the saved-items catalog. "ollama" runs fully locally (free, private,
# needs `ollama serve`); "claude" uses the Anthropic API (needs
# ANTHROPIC_API_KEY) for higher quality output.
CATEGORIZER_BACKEND = "ollama"
OLLAMA_HOST = "http://localhost:11434"
OLLAMA_MODEL = "gemma3:12b"
OLLAMA_TIMEOUT = 120

# Tags applied to every Bear note (comma-separated, no # prefix needed)
BEAR_TAGS = "instagram,video-summary"

# Seconds to wait between yt-dlp downloads to avoid rate limiting
DOWNLOAD_DELAY = 2.0
