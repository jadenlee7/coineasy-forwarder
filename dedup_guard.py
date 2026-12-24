"""24-hour duplicate-forward guard for CoinEasy Telegram channel forwarder.

Stdlib-only helper that deduplicates single posts and albums by:
  - exact (source, first message ID)
  - normalized source-scoped text hash (when >= 20 non-whitespace chars)
  - normalized cross-channel global text hash (when >= 40 non-whitespace chars)

Entries expire after DEDUP_TTL_SECONDS (24h) and optionally persist atomically
to a local JSON file so container restarts do not re-forward recent posts.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

DEDUP_TTL_SECONDS = 24 * 3600  # 86400.0

_LEADING_SOURCE_RE = re.compile(r"^\s*\[[^\]]+\]\r?\n+")
_WHITESPACE_RE = re.compile(r"\s+")
_TRAILING_PUNCT_RE = re.compile(r"[\s.,!?;:…~·•\-–—'\"`]+$")


def _normalize_batch_text(messages) -> str:
    """Combine and normalize text across a message batch (single or album)."""
    ordered = sorted(messages, key=lambda m: getattr(m, "id", 0))
    chunks: list[str] = []
    for msg in ordered:
        raw = getattr(msg, "text", None)
        if not raw:
            raw = getattr(msg, "raw_text", None)
        if raw:
            chunks.append(str(raw))
    combined = "\n".join(chunks)
    if not combined:
        return ""
    combined = _LEADING_SOURCE_RE.sub("", combined)
    combined = _WHITESPACE_RE.sub(" ", combined).strip()
    combined = _TRAILING_PUNCT_RE.sub("", combined)
    return combined.lower()


class DuplicateForwardGuard:
    """Tracks recently forwarded messages/texts within a sliding TTL window."""

    def __init__(
        self,
        ttl_seconds: float = DEDUP_TTL_SECONDS,
        state_path: str | os.PathLike | None = None,
    ) -> None:
        self.ttl_seconds = float(ttl_seconds)
        self.state_path = Path(state_path) if state_path else None
        self._seen: dict[str, float] = {}
        self._load()

    def _load(self) -> None:
        if self.state_path is None:
            return
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        now = time.time()
        loaded: dict[str, float] = {}
        for key, value in raw.items():
            if not isinstance(key, str):
                continue
            try:
                ts = float(value)
            except (TypeError, ValueError):
                continue
            if now - ts < self.ttl_seconds:
                loaded[key] = ts
        self._seen = loaded

    def _save(self) -> None:
        if self.state_path is None:
            return
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.state_path.with_name(
                f".{self.state_path.name}.{os.getpid()}.tmp"
            )
            tmp_path.write_text(
                json.dumps(self._seen, ensure_ascii=False, sort_keys=True),
                encoding="utf-8",
            )
            os.replace(tmp_path, self.state_path)
        except OSError:
            return

    def _prune(self, now: float) -> None:
        cutoff = now - self.ttl_seconds
        expired = [k for k, ts in self._seen.items() if ts <= cutoff]
        for k in expired:
            del self._seen[k]

    def _keys(self, messages, source_name: str) -> list[str]:
        if not messages:
            return []
        ordered = sorted(messages, key=lambda m: getattr(m, "id", 0))
        first_id = getattr(ordered[0], "id", None)
        src = str(source_name or "unknown").strip().lower()

        keys: list[str] = [f"msg:{src}:{first_id}"]
        normalized = _normalize_batch_text(ordered)
        if normalized:
            non_ws_len = len(_WHITESPACE_RE.sub("", normalized))
            if non_ws_len >= 20:
                sha256_hex = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
                keys.append(f"src_txt:{src}:{sha256_hex[:24]}")
                if non_ws_len >= 40:
                    keys.append(f"global_txt:{sha256_hex[:24]}")
        return keys

    def is_duplicate(
        self, messages, source_name: str, now: float | None = None
    ) -> str | None:
        ts = time.time() if now is None else float(now)
        self._prune(ts)
        for key in self._keys(messages, source_name):
            if key in self._seen:
                return key
        return None

    def record(
        self, messages, source_name: str, now: float | None = None
    ) -> None:
        ts = time.time() if now is None else float(now)
        self._prune(ts)
        for key in self._keys(messages, source_name):
            self._seen[key] = ts
        self._save()
