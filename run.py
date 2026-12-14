#!/usr/bin/env python3
"""Shim: `python run.py ...` is the same as `gtm-kit ...` (see gtm_kit/cli.py)."""
from gtm_kit.cli import main

raise SystemExit(main())
