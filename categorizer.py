"""
categorizer.py — Generates a short title, summary, and inferred topic for
a saved Instagram item from its caption + hashtags.

Supports two backends (chosen via config.CATEGORIZER_BACKEND or the
Categorizer(backend=...) argument):
  - "ollama" (default): a local Ollama model (e.g. gemma3:12b) — free,
    private, no API key required, but needs `ollama serve` running.
  - "claude": the Anthropic API — higher quality, requires
    ANTHROPIC_API_KEY.

Results are cached on disk per reel id (cache/categorize/<reel_id>.json),
keyed only by reel id (not by backend), so re-running process_export.py
never re-calls either model for items already categorized in a previous
run.
"""

import json
import re
import urllib.error
import urllib.request
from pathlib import Path

import config

SYSTEM_PROMPT = """\
You are an expert content analyst who organizes a personal Instagram \
saved-posts archive.

Given a saved post's caption, hashtags, and (if known) the collection \
it was manually filed under, respond with ONLY a JSON object with these \
exact keys:
  "title": a short (<=8 word) descriptive title for the post
  "summary": a 1-2 sentence plain-English summary of what it's about
  "topic": a single short category label (1-3 words, Title Case), \
consistent with common-sense categories like "Recipe", "Travel", \
"Home Decor", "Tech Tips", "Fitness", "Motivation", "Humor", "Fashion", \
"Parenting", "Finance", etc. If an existing collection name is given \
and it's already a good category label, reuse it (normalized to Title \
Case) rather than inventing a new one.

Do not include any text before or after the JSON object.\
"""

CACHE_DIR = Path(__file__).parent / "cache" / "categorize"


class Categorizer:
    """Dispatches to a local Ollama model or the Claude API, with per-reel disk caching."""

    def __init__(self, backend: str = None, model: str = None):
        self.backend = backend or config.CATEGORIZER_BACKEND
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

        if self.backend == "ollama":
            self._model = model or config.OLLAMA_MODEL
            self._check_ollama_reachable()
        elif self.backend == "claude":
            import anthropic
            self._anthropic = anthropic
            self._client = anthropic.Anthropic()
            self._model = model or config.CLAUDE_MODEL
        else:
            raise ValueError(f"Unknown categorizer backend: {self.backend!r}")

    def _check_ollama_reachable(self):
        try:
            req = urllib.request.Request(f"{config.OLLAMA_HOST}/api/tags")
            urllib.request.urlopen(req, timeout=5).close()
        except (urllib.error.URLError, OSError):
            raise SystemExit(
                f"Could not reach Ollama at {config.OLLAMA_HOST}. "
                "Start it with `ollama serve` (or `ollama run "
                f"{self._model}`) and retry."
            )

    def categorize(self, record: dict) -> dict:
        """Return {title, summary, topic} for a saved-item record."""
        cache_file = CACHE_DIR / f"{record['reel_id']}.json"

        if cache_file.exists():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached.get("title") or cached.get("summary"):
                    return cached
            except json.JSONDecodeError:
                pass

        collections = record.get("collections") or []
        fallback_topic = collections[0] if collections else "Uncategorized"
        result = {"title": "", "summary": "", "topic": fallback_topic}

        user_content = _build_user_content(record, collections)

        try:
            if self.backend == "ollama":
                text = self._call_ollama(user_content)
            else:
                text = self._call_claude(user_content)

            parsed = _extract_json(text)
            if parsed:
                result.update(parsed)

        except self._auth_error_types():
            raise SystemExit(
                "Anthropic API key is invalid. Set ANTHROPIC_API_KEY and retry."
            )
        except Exception as e:
            print(f"  Warning: categorization failed for {record['reel_id']}: {e}")

        cache_file.write_text(json.dumps(result), encoding="utf-8")
        return result

    def _auth_error_types(self):
        if self.backend == "claude":
            return (self._anthropic.AuthenticationError,)
        return ()

    def _call_ollama(self, user_content: str) -> str:
        payload = json.dumps({
            "model": self._model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "format": "json",
            "stream": False,
        }).encode("utf-8")

        req = urllib.request.Request(
            f"{config.OLLAMA_HOST}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=config.OLLAMA_TIMEOUT) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return body.get("message", {}).get("content", "")

    def _call_claude(self, user_content: str) -> str:
        with self._client.messages.stream(
            model=self._model,
            max_tokens=300,
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_content}],
        ) as stream:
            response = stream.get_final_message()
        return next(
            (block.text for block in response.content if block.type == "text"), ""
        ).strip()


def _build_user_content(record: dict, collections: list) -> str:
    caption = record.get("caption") or "(no caption)"
    hashtags = ", ".join(record.get("hashtags") or []) or "(none)"
    collections_str = ", ".join(collections) or "(uncategorized)"
    owner = record.get("owner_username") or "unknown"
    return (
        f"Owner: @{owner}\n"
        f"Existing collection(s): {collections_str}\n"
        f"Hashtags: {hashtags}\n\n"
        f"Caption:\n{caption}"
    )


def _extract_json(text: str) -> dict:
    """Best-effort extraction of a JSON object from a model response."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).rstrip("`").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    return {}
