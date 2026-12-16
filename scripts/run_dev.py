"""Cross-platform local development runner for API and Web servers."""

from __future__ import annotations

import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_DIR = ROOT / "apps" / "api"
WEB_DIR = ROOT / "apps" / "web"


def _terminate_process(proc: subprocess.Popen[bytes]) -> None:
    """Terminate a child process gracefully, killing on timeout."""
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def main() -> int:
    """Start uvicorn API and Next.js web dev servers together."""
    npm_cmd = shutil.which("npm")
    if npm_cmd is None:
        raise FileNotFoundError("npm executable not found on PATH")

    api_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "uap_api.main:create_app",
            "--factory",
            "--reload",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd=API_DIR,
    )
    # Why: npm_cmd is resolved from PATH via shutil.which with fixed non-user arguments.
    web_proc = subprocess.Popen(  # noqa: S603
        [npm_cmd, "run", "dev"],
        cwd=WEB_DIR,
    )

    def _handle_signal(_signum: int, _frame: object) -> None:
        _terminate_process(web_proc)
        _terminate_process(api_proc)
        raise SystemExit(0)

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        while True:
            api_rc = api_proc.poll()
            web_rc = web_proc.poll()
            if api_rc is not None:
                _terminate_process(web_proc)
                return api_rc
            if web_rc is not None:
                _terminate_process(api_proc)
                return web_rc
            time.sleep(0.5)
    finally:
        _terminate_process(web_proc)
        _terminate_process(api_proc)


if __name__ == "__main__":
    raise SystemExit(main())
