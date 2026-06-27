#!/usr/bin/env python3
"""Backward-compatible entrypoint for the AI news workflow."""

import sys

from ai_news_workflow.cli import main


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
