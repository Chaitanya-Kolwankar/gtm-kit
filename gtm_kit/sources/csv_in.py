"""Read the input list: a CSV with a `domain` column (anything else is ignored)."""
from __future__ import annotations

import csv
from pathlib import Path

from gtm_kit.core.normalise import dedupe


def load(path: Path) -> tuple[list[tuple[str, str]], int]:
    """Return ([(domain, raw)] deduped, rows_in). Raises FileNotFoundError with a clear message."""
    if not Path(path).exists():
        raise FileNotFoundError(f"input CSV not found: {path} (set input_csv in the client config)")
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "domain" not in [h.strip().lower() for h in reader.fieldnames]:
            raise ValueError(f"{path} needs a 'domain' column")
        key = next(h for h in reader.fieldnames if h.strip().lower() == "domain")
        return dedupe([rec.get(key) or "" for rec in reader])


def raw_rows(path: Path) -> list[str]:
    """The raw `domain` cell of every non-blank row, in file order (for showing duplicates). [] if unreadable."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            key = next((h for h in (reader.fieldnames or []) if h.strip().lower() == "domain"), None)
            return [(rec.get(key) or "").strip() for rec in reader if key and (rec.get(key) or "").strip()]
    except OSError:
        return []
