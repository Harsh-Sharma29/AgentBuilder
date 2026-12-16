"""Install pre-commit git hooks when running inside a git working tree."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    """Install pre-commit hooks if .git directory is present."""
    if not (ROOT / ".git").exists():
        return 0
    result = subprocess.run(
        [sys.executable, "-m", "pre_commit", "install"],
        cwd=ROOT,
        check=False,
    )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
