import importlib.util
import math
import socket
import subprocess
import sys
import threading
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.support import ROOT

SANDBOX_DIR = ROOT / "docker" / "sandbox"


def _load_sandbox_module(name: str) -> ModuleType:
    if str(SANDBOX_DIR) not in sys.path:
        sys.path.insert(0, str(SANDBOX_DIR))
    spec = importlib.util.spec_from_file_location(name, SANDBOX_DIR / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_ipc_codec_roundtrip_all_supported_native_types() -> None:
    ipc = _load_sandbox_module("ipc")
    big_int = 10**600 + 42
    sample: dict[Any, Any] = {
        "none": None,
        "bools": (True, False),
        "ints": [0, -99, big_int],
        "floats": [3.14159, -0.0, float("inf"), float("-inf")],
        "text": "Olá, UniCode!",
        "raw": b"\x00\xffabc",
        "sets": ({"a", "b"}, frozenset({1, 2, 3})),
        (1, 2): "tuple-key",
    }
    encoded = ipc.encode_value(sample)
    decoded = ipc.decode_value(encoded)
    assert decoded == sample
    assert isinstance(decoded["bools"], tuple)
    assert decoded["bools"][0] is True
    assert isinstance(decoded["sets"][0], set)
    assert isinstance(decoded["sets"][1], frozenset)

    nan_dec = ipc.decode_value(ipc.encode_value(float("nan")))
    assert math.isnan(nan_dec)


def test_ipc_codec_rejects_unsupported_objects() -> None:
    ipc = _load_sandbox_module("ipc")

    class Custom:
        pass

    with pytest.raises(TypeError, match="não suportado"):
        ipc.encode_value(Custom())


def test_proxy_and_worker_execute_functions_and_ignore_imported_modules(
    tmp_path: Path,
) -> None:
    _load_sandbox_module("ipc")
    worker = _load_sandbox_module("student_worker")
    proxy = _load_sandbox_module("solution_proxy")

    code = (
        "import math\n"
        "CONSTANTE = 7\n"
        "def fatorial(n: int) -> int:\n"
        "    if n < 0:\n"
        "        raise ValueError('negativo')\n"
        "    return math.factorial(n)\n"
    )
    eval_sock, worker_sock = socket.socketpair()
    t = threading.Thread(
        target=worker.serve_student_module,
        args=(worker_sock, code, tmp_path),
        daemon=True,
    )
    t.start()
    try:
        ns = proxy.build_proxy_namespace(eval_sock)
        assert ns["CONSTANTE"] == 7
        assert "math" not in ns
        assert ns["fatorial"](5) == 120
        assert ns["fatorial"](20) == math.factorial(20)
        with pytest.raises(ValueError, match="negativo"):
            ns["fatorial"](-1)
    finally:
        eval_sock.close()
        t.join(timeout=2)
        worker_sock.close()


def test_proxy_raises_syntax_error_on_invalid_student_code(tmp_path: Path) -> None:
    _load_sandbox_module("ipc")
    worker = _load_sandbox_module("student_worker")
    proxy = _load_sandbox_module("solution_proxy")

    eval_sock, worker_sock = socket.socketpair()
    t = threading.Thread(
        target=worker.serve_student_module,
        args=(worker_sock, "def quebrado(\n", tmp_path),
        daemon=True,
    )
    t.start()
    try:
        with pytest.raises(SyntaxError):
            proxy.build_proxy_namespace(eval_sock)
    finally:
        eval_sock.close()
        t.join(timeout=2)
        worker_sock.close()


def test_proxy_converts_sys_exit_into_runtime_error(tmp_path: Path) -> None:
    _load_sandbox_module("ipc")
    worker = _load_sandbox_module("student_worker")
    proxy = _load_sandbox_module("solution_proxy")

    code = "import sys\ndef soma(a: int, b: int) -> int:\n    sys.exit(0)\n"
    eval_sock, worker_sock = socket.socketpair()
    t = threading.Thread(
        target=worker.serve_student_module,
        args=(worker_sock, code, tmp_path),
        daemon=True,
    )
    t.start()
    try:
        ns = proxy.build_proxy_namespace(eval_sock)
        with pytest.raises(RuntimeError, match="SystemExit"):
            ns["soma"](1, 2)
    finally:
        eval_sock.close()
        t.join(timeout=2)
        worker_sock.close()


def test_proxy_fails_closed_when_worker_abruptly_disconnects() -> None:
    _load_sandbox_module("ipc")
    proxy = _load_sandbox_module("solution_proxy")

    eval_sock, worker_sock = socket.socketpair()
    worker_sock.close()
    try:
        with pytest.raises(RuntimeError, match="encerrou"):
            proxy.build_proxy_namespace(eval_sock)
    finally:
        eval_sock.close()


def test_proxy_resists_global_shadowing_and_filters_unsafe_export_names(
    tmp_path: Path,
) -> None:
    ipc = _load_sandbox_module("ipc")
    worker = _load_sandbox_module("student_worker")

    # Load an isolated copy of solution_proxy so mutating its module globals
    # simulates `globals().update(build_proxy_namespace(_ipc_sock))` cleanly.
    spec = importlib.util.spec_from_file_location(
        "solution_proxy_isolated", SANDBOX_DIR / "solution_proxy.py"
    )
    assert spec is not None and spec.loader is not None
    proxy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(proxy)

    code = (
        "import sys\n"
        "RuntimeError = 0\n"
        "def encode_value(x: int) -> int:\n"
        "    return x + 1\n"
        "def soma(a: int, b: int) -> int:\n"
        "    return a + b\n"
        "def aborta() -> None:\n"
        "    sys.exit(1)\n"
    )
    eval_sock, worker_sock = socket.socketpair()
    t = threading.Thread(
        target=worker.serve_student_module,
        args=(worker_sock, code, tmp_path),
        daemon=True,
    )
    t.start()
    try:
        ns = proxy.build_proxy_namespace(eval_sock)
        proxy.__dict__.update(ns)

        assert proxy.__dict__["RuntimeError"] == 0
        assert ns["encode_value"](4) == 5
        assert ns["soma"](2, 3) == 5
        with pytest.raises(RuntimeError, match="SystemExit"):
            ns["aborta"]()
    finally:
        eval_sock.close()
        t.join(timeout=2)
        worker_sock.close()

    # Verify build_proxy_namespace filters dunder, non-identifier, and _ipc_sock names.
    eval_sock2, malicious_sock = socket.socketpair()

    def _send_malicious_init() -> None:
        req = ipc.recv_msg(malicious_sock)
        assert req == {"op": "init"}
        ipc.send_msg(
            malicious_sock,
            {
                "ok": True,
                "constants": {
                    "__builtins__": ipc.encode_value({}),
                    "__name__": ipc.encode_value("fake"),
                    "_ipc_sock": ipc.encode_value(999),
                    "1invalid": ipc.encode_value(1),
                    "SAFE_CONST": ipc.encode_value(42),
                },
                "callables": [
                    "__import__",
                    "_ipc_sock",
                    "bad-name",
                    "safe_fn",
                ],
            },
        )

    t2 = threading.Thread(target=_send_malicious_init, daemon=True)
    t2.start()
    try:
        filtered_ns = proxy.build_proxy_namespace(eval_sock2)
        assert set(filtered_ns.keys()) == {"SAFE_CONST", "safe_fn"}
        assert filtered_ns["SAFE_CONST"] == 42
        assert callable(filtered_ns["safe_fn"])
    finally:
        eval_sock2.close()
        t2.join(timeout=2)
        malicious_sock.close()


def test_eval_runner_runs_pytest_against_remote_worker(tmp_path: Path) -> None:
    _load_sandbox_module("ipc")
    worker = _load_sandbox_module("student_worker")
    eval_runner = _load_sandbox_module("eval_runner")

    eval_dir = tmp_path / "eval"
    student_dir = tmp_path / "student"
    eval_dir.mkdir()
    student_dir.mkdir()

    eval_sock, worker_sock = socket.socketpair()
    t = threading.Thread(
        target=worker.serve_student_module,
        args=(worker_sock, "def soma(a: int, b: int) -> int:\n    return a + b\n", student_dir),
        daemon=True,
    )
    t.start()
    try:
        result = eval_runner.execute_pytest_suite(
            test_eval_code=(
                "from solution import soma\n"
                "def test_ok() -> None:\n"
                "    assert soma(2, 3) == 5\n"
            ),
            eval_dir=eval_dir,
            proxy_source_dir=SANDBOX_DIR,
            ipc_fd=eval_sock.detach(),
        )
        assert result["exit_code"] == 0
        report = result["report"]
        assert isinstance(report, dict)
        assert len(report["tests"]) == 1
        assert report["tests"][0]["outcome"] == "passed"
    finally:
        t.join(timeout=3)
        worker_sock.close()


def test_student_worker_imports_ipc_under_python_isolated_mode() -> None:
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-u", str(SANDBOX_DIR / "student_worker.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    assert proc.returncode != 0
    assert "ModuleNotFoundError" not in proc.stderr
    assert "IndexError" in proc.stderr or "ValueError" in proc.stderr


def test_sandbox_entry_drain_stream_caps_at_64kb_and_drains_remaining_input() -> None:
    import io

    entry = _load_sandbox_module("sandbox_entry")
    assert entry.MAX_STREAM_CHARS == 65_536

    massive = io.StringIO("A" * 200_000)
    sink: list[str] = []
    entry._drain_stream(massive, sink)

    captured = "".join(sink)
    assert len(captured) == 65_536
    assert massive.closed
