"""Config loading: .env for secrets, configs/<client>.json for everything client-specific.

Keys starting with "_" in the JSON (such as "_help") are comments and are dropped on load.
`load_client` validates required keys and raises ConfigError with the file and key named.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

ROOT_ENV = "GTM_KIT_ROOT"
ENRICH_PROVIDERS = ["homepage", "mock", "hunter", "apollo"]
SINK_NAMES = ["call_list_csv", "clay_csv", "sequencer_csv", "slack", "crm_hubspot"]

REQUIRED = [
    "seller.name", "seller.offer", "seller.sells", "seller.signoff", "seller.target_label",
    "console.title", "console.subtitle",
    "input_csv", "industries", "default_industry.name", "default_industry.points",
    "default_industry.reason",
    "page_probe.label", "page_probe.short_label", "page_probe.link_keywords", "page_probe.subdomains",
    "page_probe.paths", "page_probe.points_if_missing", "page_probe.reason_if_missing",
    "geo.core_countries", "geo.core_label", "geo.core_points", "geo.core_reason",
    "geo.other_points", "geo.other_reason",
    "careers.keywords", "careers.link_keywords", "careers.fallback_paths",
    "scoring.fetch_error_points", "scoring.fetch_error_reason",
    "scoring.hiring_signal_points", "scoring.hiring_signal_reason",
    "routing.mode", "enrichment.providers", "brief.offer_items", "brief.offer_items_label",
    "brief.context", "brief.extra_rules", "sinks",
]


class ConfigError(Exception):
    """Raised for an unknown client or an invalid config file."""


def env(key: str) -> str:
    """A stripped environment variable, '' if unset. Never log the value of a secret."""
    return os.environ.get(key, "").strip()


def _strip_comments(x):
    if isinstance(x, dict):
        return {k: _strip_comments(v) for k, v in x.items() if not str(k).startswith("_")}
    if isinstance(x, list):
        return [_strip_comments(v) for v in x]
    return x


def _lookup(data: dict, dotted: str):
    cur = data
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(dotted)
        cur = cur[part]
    return cur


class Config:
    """A validated client config plus the paths derived from it."""

    def __init__(self, name: str, data: dict, root: Path, data_root: Path):
        self.name, self.data, self.root, self.data_root = name, data, Path(root), Path(data_root)

    def get(self, dotted: str, default=None):
        try:
            return _lookup(self.data, dotted)
        except KeyError:
            return default

    def __getitem__(self, key: str):
        return self.data[key]

    @property
    def dashboard_mode(self) -> str:
        return self.get("dashboard.mode", "pitch")

    @property
    def out_dir(self) -> Path:
        return self.data_root / "out" / self.name

    @property
    def payload_dir(self) -> Path:
        return self.out_dir / "payloads"

    @property
    def db_path(self) -> Path:
        return self.data_root / "data" / f"{self.name}.db"

    @property
    def input_csv_path(self) -> Path:
        p = Path(self.data["input_csv"])
        return p if p.is_absolute() else self.root / p

    def sink(self, name: str) -> dict:
        return self.data["sinks"].get(name) or {}

    def sink_enabled(self, name: str) -> bool:
        return bool(self.sink(name).get("enabled"))

    def industry_names(self) -> list[str]:
        return list(self.data["industries"]) + [self.data["default_industry"]["name"]]

    def signed(self, points: int | float) -> str:
        return f"{points:+d}" if isinstance(points, int) else f"{points:+g}"


def project_root(root=None) -> Path:
    """The project folder holding configs/, data/ and out/: the argument, else $GTM_KIT_ROOT, else the cwd.

    Never relative to the installed package, so the kit works as a pip dependency of another project.
    """
    return Path(root or os.environ.get(ROOT_ENV) or Path.cwd()).expanduser().resolve()


def load_env(root=None) -> None:
    """Read <project root>/.env if present. Variables already set in the shell win."""
    load_dotenv(project_root(root) / ".env", override=False)


def load_client(name: str, root: Path | None = None, data_root: Path | None = None) -> Config:
    """Load and validate configs/<name>.json (or, if `name` is a path to a .json file, that file).

    root: the project folder (default: $GTM_KIT_ROOT or the cwd). data_root moves out/ and data/*.db.
    """
    root = project_root(root)
    load_env(root)
    if name and (str(name).endswith(".json") or os.sep in str(name) or "/" in str(name)):
        path = Path(name).expanduser()
        if not path.is_absolute():
            path = root / path
        name = path.stem
        if not path.exists():
            raise ConfigError(f"config file not found: {path}")
    else:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name or ""):
            raise ConfigError(f"invalid client name {name!r} (use letters, digits, - and _)")
        path = root / "configs" / f"{name}.json"
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name or ""):
        raise ConfigError(f"invalid client name {name!r} (use letters, digits, - . and _)")
    if not path.exists():
        have = sorted(p.stem for p in (root / "configs").glob("*.json"))
        raise ConfigError(f"client {name!r} not found at {path}. Available: {have}")
    try:
        data = _strip_comments(json.loads(path.read_text(encoding="utf-8")))
    except ValueError as e:
        raise ConfigError(f"{path.name} is not valid JSON: {e}") from e
    missing = []
    for dotted in REQUIRED:
        try:
            _lookup(data, dotted)
        except KeyError:
            missing.append(dotted)
    if missing:
        raise ConfigError(f"{path.name} is missing required keys: {', '.join(missing)}")
    _validate(path.name, data)
    return Config(name, data, root, project_root(data_root) if data_root else root)


def _validate(fname: str, d: dict) -> None:
    def bad(msg: str):
        raise ConfigError(f"{fname}: {msg}")

    if not isinstance(d["industries"], dict):
        bad("industries must be an object {name: {...}}")
    for ind, cfg in d["industries"].items():
        for k in ("keywords", "points", "reason", "regulated"):
            if k not in cfg:
                bad(f"industries.{ind} is missing {k!r}")
    dash = d.get("dashboard", {})
    if dash.get("mode", "pitch") not in ("pitch", "ops"):
        bad("dashboard.mode must be 'pitch' or 'ops'")
    for i, row in enumerate(d.get("story", {}).get("problems", [])):
        if not isinstance(row, dict) or not row.get("title"):
            bad(f"story.problems[{i}] needs a 'title' (and optionally 'quote', 'source')")
    for i, row in enumerate(d.get("story", {}).get("next_steps", [])):
        if not isinstance(row, dict) or not row.get("title"):
            bad(f"story.next_steps[{i}] needs a 'title' (and optionally 'text')")
    if not d["brief"]["offer_items"]:
        bad("brief.offer_items must not be empty")
    mode = d["routing"]["mode"]
    if mode not in ("country_map", "round_robin"):
        bad("routing.mode must be 'country_map' or 'round_robin'")
    if mode == "country_map" and not isinstance(d["routing"].get("country_map"), dict):
        bad("routing.country_map must be an object when mode is country_map")
    if mode == "round_robin" and not d["routing"].get("owners"):
        bad("routing.owners must be a non-empty list when mode is round_robin")
    for p in d["enrichment"]["providers"]:
        if p not in ENRICH_PROVIDERS:
            bad(f"enrichment.providers has unknown provider {p!r}; choose from {ENRICH_PROVIDERS}")
    for s in d["sinks"]:
        if s not in SINK_NAMES:
            bad(f"sinks has unknown sink {s!r}; choose from {SINK_NAMES}")
