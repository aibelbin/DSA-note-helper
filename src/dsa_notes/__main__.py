"""Entry point: `uv run dsa-notes` or `python -m dsa_notes`."""

from __future__ import annotations

import sys

from .app import DsaNotesApp
from .config import ConfigError, ensure_config


def main() -> int:
    try:
        cfg = ensure_config()
    except ConfigError as exc:
        print(f"Setup problem: {exc}")
        return 1
    if not cfg.api_key:
        print(
            f"API key is not set. Put your key on one line in {cfg.key_path} "
            f"and run: chmod 600 {cfg.key_path}"
        )
    app = DsaNotesApp(cfg)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
