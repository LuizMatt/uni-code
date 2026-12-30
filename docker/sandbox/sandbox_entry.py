import json
import os
import socket
import subprocess
import sys
import threading
from collections.abc import Callable
from typing import IO, Any

EVALUATOR_UID = 10001
EVALUATOR_GID = 10001
SUPERVISOR_UID = 10002
SUPERVISOR_GID = 10002
STUDENT_UID = 65534
STUDENT_GID = 65534

SANDBOX_LIB_DIR = "/usr/local/lib/unicode-sandbox"
MAX_STREAM_CHARS = 262_144
MAX_RESULT_CHARS = 16 * 1024 * 1024


def _drop_privileges(uid: int, gid: int) -> None:
    if sys.platform == "win32":
        raise RuntimeError("sandbox_entry requer ambiente Linux")
    os.setgroups([])
    os.setresgid(gid, gid, gid)
    os.setresuid(uid, uid, uid)


def _make_preexec_drop(uid: int, gid: int) -> Callable[[], None]:
    def _preexec() -> None:
        _drop_privileges(uid, gid)

    return _preexec


def _write_and_close(fd: int, text: str) -> None:
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
    except OSError:
        pass


def _drain_stream(
    stream: IO[str] | None,
    sink: list[str],
    max_chars: int = MAX_STREAM_CHARS,
) -> None:
    if stream is None:
        return
    stored = 0
    try:
        for chunk in iter(lambda: stream.read(8192), ""):
            if stored < max_chars:
                remaining = max_chars - stored
                piece = chunk[:remaining]
                sink.append(piece)
                stored += len(piece)
    except Exception:
        pass
    finally:
        try:
            stream.close()
        except Exception:
            pass


def _emit_and_exit(envelope: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(envelope))
    sys.stdout.flush()
    os._exit(0)


def _invalid_payload_envelope() -> dict[str, Any]:
    return {
        "timed_out": False,
        "exit_code": -1,
        "worker_exit_code": -1,
        "stdout": "",
        "stderr": "Payload stdin inválido na sandbox.",
        "report": None,
    }


def main() -> None:
    raw_stdin = sys.stdin.read()
    if not raw_stdin.strip():
        _emit_and_exit(_invalid_payload_envelope())
        return
    try:
        payload = json.loads(raw_stdin)
    except json.JSONDecodeError:
        _emit_and_exit(_invalid_payload_envelope())
        return

    if not isinstance(payload, dict):
        _emit_and_exit(_invalid_payload_envelope())
        return

    if sys.platform == "win32":
        raise RuntimeError("sandbox_entry requer ambiente Linux")

    raw_timeout = payload.get("timeout_seconds", 5)
    if isinstance(raw_timeout, bool) or not isinstance(raw_timeout, int) or raw_timeout <= 0:
        _emit_and_exit(_invalid_payload_envelope())
        return

    solution_code = str(payload.get("solution_code", ""))
    test_eval_code = str(payload.get("test_eval_code", ""))
    timeout_sec = raw_timeout

    eval_sock, worker_sock = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    worker_init_r, worker_init_w = os.pipe()
    eval_init_r, eval_init_w = os.pipe()
    result_r, result_w = os.pipe()

    base_path = os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")
    worker_env = {
        "PATH": base_path,
        "HOME": "/run/student",
        "TMPDIR": "/run/student",
    }
    eval_env = {
        "PATH": base_path,
        "HOME": "/run/eval",
        "TMPDIR": "/run/eval",
    }

    worker_proc = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-B",
            "-u",
            f"{SANDBOX_LIB_DIR}/student_worker.py",
            str(worker_sock.fileno()),
            str(worker_init_r),
        ],
        cwd="/run/student",
        env=worker_env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        close_fds=True,
        pass_fds=(worker_sock.fileno(), worker_init_r),
        preexec_fn=_make_preexec_drop(STUDENT_UID, STUDENT_GID),
    )
    worker_sock.close()
    os.close(worker_init_r)

    eval_proc = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-B",
            "-u",
            f"{SANDBOX_LIB_DIR}/eval_runner.py",
            str(eval_sock.fileno()),
            str(eval_init_r),
            str(result_w),
        ],
        cwd="/run/eval",
        env=eval_env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        close_fds=True,
        pass_fds=(eval_sock.fileno(), eval_init_r, result_w),
        preexec_fn=_make_preexec_drop(EVALUATOR_UID, EVALUATOR_GID),
    )
    eval_sock.close()
    os.close(eval_init_r)
    os.close(result_w)

    # Drop PID 1 privileges immediately so no process in the container runs as UID 0.
    _drop_privileges(SUPERVISOR_UID, SUPERVISOR_GID)

    threading.Thread(
        target=_write_and_close, args=(worker_init_w, solution_code), daemon=True
    ).start()
    threading.Thread(
        target=_write_and_close, args=(eval_init_w, test_eval_code), daemon=True
    ).start()
    del test_eval_code

    eval_out_chunks: list[str] = []
    eval_err_chunks: list[str] = []
    worker_out_chunks: list[str] = []
    worker_err_chunks: list[str] = []
    result_chunks: list[str] = []

    result_stream = os.fdopen(result_r, "r", encoding="utf-8", errors="replace")

    readers = [
        threading.Thread(
            target=_drain_stream, args=(eval_proc.stdout, eval_out_chunks), daemon=True
        ),
        threading.Thread(
            target=_drain_stream, args=(eval_proc.stderr, eval_err_chunks), daemon=True
        ),
        threading.Thread(
            target=_drain_stream, args=(worker_proc.stdout, worker_out_chunks), daemon=True
        ),
        threading.Thread(
            target=_drain_stream, args=(worker_proc.stderr, worker_err_chunks), daemon=True
        ),
        threading.Thread(
            target=_drain_stream,
            args=(result_stream, result_chunks, MAX_RESULT_CHARS),
            daemon=True,
        ),
    ]
    for reader in readers:
        reader.start()

    try:
        eval_proc.wait(timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        combined_out = "".join(worker_out_chunks + eval_out_chunks)
        combined_err = "".join(worker_err_chunks + eval_err_chunks)
        _emit_and_exit(
            {
                "timed_out": True,
                "exit_code": -9,
                "worker_exit_code": -9,
                "stdout": combined_out,
                "stderr": combined_err,
                "report": None,
            }
        )
        return

    worker_exit_code = 0
    try:
        worker_exit_code = worker_proc.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        worker_exit_code = -9

    for reader in readers:
        reader.join(timeout=0.5)

    exit_code = -1
    report_data: dict[str, Any] | None = None
    raw_result = "".join(result_chunks).strip()
    if raw_result:
        try:
            parsed_res = json.loads(raw_result)
            if isinstance(parsed_res, dict):
                exit_code = int(parsed_res.get("exit_code", -1))
                rep = parsed_res.get("report")
                if isinstance(rep, dict):
                    report_data = rep
        except Exception:
            report_data = None

    worker_out = "".join(worker_out_chunks).strip()
    eval_out = "".join(eval_out_chunks).strip()
    worker_err = "".join(worker_err_chunks).strip()
    eval_err = "".join(eval_err_chunks).strip()

    combined_stdout = "\n".join(part for part in (worker_out, eval_out) if part)
    combined_stderr = "\n".join(part for part in (worker_err, eval_err) if part)

    _emit_and_exit(
        {
            "timed_out": False,
            "exit_code": exit_code,
            "worker_exit_code": worker_exit_code,
            "stdout": combined_stdout,
            "stderr": combined_stderr,
            "report": report_data,
        }
    )


if __name__ == "__main__":
    main()
