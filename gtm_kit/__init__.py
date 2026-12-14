"""gtm-kit: a config-driven GTM engineering kit.

Use it as an engine from your own project (config and data live in YOUR folder, not in this package):

    from gtm_kit import load_config, run_batch

    cfg = load_config("acme")                 # <root>/configs/acme.json, or a path to a JSON file
    metrics = run_batch(cfg, dry_run=True)    # writes <root>/out/acme/console.html and more

The project root is the current directory unless `root=` / $GTM_KIT_ROOT says otherwise.
"""
from __future__ import annotations

__version__ = "0.2.0"
__all__ = ["run_batch", "load_config", "__version__"]


def load_config(client, root=None, data_root=None):
    """Load and validate a client config: a name (looked up in <root>/configs/) or a path to a JSON file."""
    from gtm_kit.core.config import load_client
    return load_client(client, root=root, data_root=data_root)


def run_batch(client, *args, **kwargs):
    """Run the batch pipeline for a client (name, path or Config) and return the metrics dict.

    run_batch(client, dry_run=True, limit=None, use_llm=True, root=None, data_root=None)
    """
    from gtm_kit.pipeline import run_batch as _run
    return _run(client, *args, **kwargs)
