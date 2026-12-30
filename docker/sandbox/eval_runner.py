import json
import os
import secrets
import shutil
import socket
import sys
from pathlib import Path
from typing import Any

import pytest


def execute_pytest_suite(
    *,
    test_eval_code: str,
    eval_dir: Path,
    proxy_source_dir: Path,
    ipc_fd: int,
) -> dict[str, Any]:
    """Write isolated test/proxy files in `eval_dir`, run pytest, and close `ipc_fd`."""
    test_file = eval_dir / "test_eval.py"
    test_file.write_text(test_eval_code, encoding="utf-8")

    shutil.copyfile(proxy_source_dir / "ipc.py", eval_dir / "ipc.py")
    shutil.copyfile(proxy_source_dir / "solution_proxy.py", eval_dir / "solution.py")
    if sys.platform != "win32":
        os.chmod(test_file, 0o400)
        os.chmod(eval_dir / "ipc.py", 0o400)
        os.chmod(eval_dir / "solution.py", 0o400)

    token = secrets.token_hex(8)
    report_path = eval_dir / f"report-{token}.json"

    old_cwd = Path.cwd()
    old_sys_path = list(sys.path)
    sys.modules.pop("solution", None)
    os.environ["UNICODE_IPC_FD"] = str(ipc_fd)
    sys.path.insert(0, str(eval_dir))

    exit_code = -1
    try:
        os.chdir(eval_dir)
        rc = pytest.main(
            [
                "test_eval.py",
                "-q",
                "--tb=short",
                "--no-header",
                "-p",
                "no:cacheprovider",
                "--json-report",
                f"--json-report-file={report_path}",
            ]
        )
        exit_code = int(rc)
    finally:
        os.chdir(old_cwd)
        sys.path[:] = old_sys_path
        leftover_fd = os.environ.pop("UNICODE_IPC_FD", "").strip()
        mod = sys.modules.pop("solution", None)
        sock_obj = getattr(mod, "_ipc_sock", None) if mod is not None else None
        if isinstance(sock_obj, socket.socket):
            try:
                sock_obj.close()
            except Exception:
                pass
        elif leftover_fd:
            try:
                os.close(int(leftover_fd))
            except OSError:
                pass

    report_data: dict[str, Any] | None = None
    if report_path.exists():
        try:
            parsed = json.loads(report_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                report_data = parsed
        except Exception:
            report_data = None

    return {
        "exit_code": exit_code,
        "report": report_data,
    }


def main() -> int:
    if sys.platform != "win32":
        os.umask(0o077)

    ipc_fd = int(sys.argv[1])
    init_fd = int(sys.argv[2])
    result_fd = int(sys.argv[3])

    with os.fdopen(init_fd, "r", encoding="utf-8", errors="replace") as init_stream:
        test_eval_code = init_stream.read()

    result = execute_pytest_suite(
        test_eval_code=test_eval_code,
        eval_dir=Path("/run/eval"),
        proxy_source_dir=Path("/usr/local/lib/unicode-sandbox"),
        ipc_fd=ipc_fd,
    )

    with os.fdopen(result_fd, "w", encoding="utf-8") as result_stream:
        result_stream.write(json.dumps(result))
        result_stream.flush()

    sys.stdout.flush()
    sys.stderr.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
