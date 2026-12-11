"""Logging setup: console plus one log file per client run folder."""
from __future__ import annotations

import logging
from pathlib import Path

FMT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def setup(out_dir: Path | None = None, level: int = logging.INFO) -> None:
    """Configure root logging. With out_dir, also append to <out_dir>/run.log."""
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if out_dir is not None:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(Path(out_dir) / "run.log", encoding="utf-8"))
    logging.basicConfig(level=level, format=FMT, handlers=handlers, force=True)


def get(name: str) -> logging.Logger:
    return logging.getLogger(name)
