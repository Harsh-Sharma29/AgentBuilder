"""Cross-platform setup helper for local environment bootstrapping."""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    """Create .env from .env.example if it does not already exist."""
    env_example = ROOT / ".env.example"
    env_file = ROOT / ".env"

    if not env_example.is_file():
        raise FileNotFoundError(f"Missing template file: {env_example}")

    if not env_file.exists():
        shutil.copyfile(env_example, env_file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
