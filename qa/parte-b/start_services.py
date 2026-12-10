from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON_EXE = str(REPO_ROOT / ".venv" / "Scripts" / "python.exe")
DAEMON_ENDPOINT = "tcp://127.0.0.1:19099"
WORKSPACES_QA = REPO_ROOT / "workspaces" / "_qa_parte_b"


def wait_http(url: str, timeout_s: float = 15.0) -> int:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                return resp.status
        except urllib.error.HTTPError as exc:
            return exc.code
        except Exception:
            time.sleep(0.4)
    raise RuntimeError(f"Timeout aguardando {url}")


def main() -> int:
    WORKSPACES_QA.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["UNICODE_DAEMON_SOCKET_PATH"] = DAEMON_ENDPOINT
    env["UNICODE_WORKSPACES_DIR"] = str(WORKSPACES_QA)
    env["PYTHONIOENCODING"] = "utf-8"

    daemon_proc = subprocess.Popen(
        [PYTHON_EXE, "-m", "unicode.cli_daemon"],
        cwd=str(REPO_ROOT),
        env=env,
    )
    web_proc = subprocess.Popen(
        [PYTHON_EXE, "-m", "unicode.cli_web", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(REPO_ROOT),
        env=env,
    )

    def _shutdown(*_: object) -> None:
        for p in (web_proc, daemon_proc):
            if p.poll() is None:
                p.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    code = wait_http("http://127.0.0.1:8000/api/auth/me")
    print(
        f"SERVICES READY: daemon={DAEMON_ENDPOINT} (pid={daemon_proc.pid}), "
        f"web=http://127.0.0.1:8000 (pid={web_proc.pid}, auth_check={code})",
        flush=True,
    )

    while True:
        if daemon_proc.poll() is not None:
            print(f"DAEMON EXITED: {daemon_proc.returncode}", flush=True)
            return 1
        if web_proc.poll() is not None:
            print(f"WEB EXITED: {web_proc.returncode}", flush=True)
            return 1
        time.sleep(1.0)


if __name__ == "__main__":
    sys.exit(main())
