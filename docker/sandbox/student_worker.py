import importlib.util
import os
import socket
import sys
import traceback
from pathlib import Path
from types import ModuleType
from typing import Any

_SANDBOX_DIR = str(Path(__file__).resolve().parent)
if _SANDBOX_DIR not in sys.path:
    sys.path.insert(0, _SANDBOX_DIR)

from ipc import decode_value, encode_value, recv_msg, send_msg  # noqa: E402


def _format_error(exc: BaseException) -> dict[str, Any]:
    return {
        "ok": False,
        "error_type": type(exc).__name__,
        "message": str(exc),
        "traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
    }


def _load_solution_module(solution_code: str, work_dir: Path) -> ModuleType:
    solution_path = work_dir / "solution.py"
    solution_path.write_text(solution_code, encoding="utf-8")
    work_str = str(work_dir)
    if work_str not in sys.path:
        sys.path.insert(0, work_str)

    spec = importlib.util.spec_from_file_location("solution", solution_path)
    if spec is None or spec.loader is None:
        raise ImportError("Não foi possível preparar o módulo solution.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["solution"] = module
    spec.loader.exec_module(module)
    return module


def serve_student_module(sock: socket.socket, solution_code: str, work_dir: Path) -> int:
    """Handle 'init' and 'call' IPC requests for untrusted student code."""
    module: ModuleType | None = None

    while True:
        try:
            req = recv_msg(sock)
        except Exception:
            return 1
        if req is None:
            return 0

        op = req.get("op")
        if op == "init":
            try:
                module = _load_solution_module(solution_code, work_dir)
                callables: list[str] = []
                constants: dict[str, Any] = {}
                for attr_name, attr_val in vars(module).items():
                    if attr_name.startswith("__") and attr_name.endswith("__"):
                        continue
                    if callable(attr_val):
                        callables.append(attr_name)
                    else:
                        try:
                            constants[attr_name] = encode_value(attr_val)
                        except TypeError:
                            pass
                resp: dict[str, Any] = {
                    "ok": True,
                    "callables": callables,
                    "constants": constants,
                }
            except BaseException as exc:
                resp = _format_error(exc)

            try:
                send_msg(sock, resp)
            except Exception:
                return 1
            continue

        if op == "call":
            if module is None:
                resp = {
                    "ok": False,
                    "error_type": "RuntimeError",
                    "message": "Módulo solution ainda não inicializado",
                    "traceback": "",
                }
            else:
                fn_name = str(req.get("name", ""))
                try:
                    raw_args = req.get("args")
                    raw_kwargs = req.get("kwargs")
                    if not isinstance(raw_args, dict) or not isinstance(raw_kwargs, dict):
                        raise ValueError("Argumentos IPC inválidos")
                    args = decode_value(raw_args)
                    kwargs = decode_value(raw_kwargs)
                    target = getattr(module, fn_name)
                    result = target(*args, **kwargs)
                    resp = {"ok": True, "result": encode_value(result)}
                except BaseException as exc:
                    resp = _format_error(exc)

            try:
                send_msg(sock, resp)
            except Exception:
                return 1
            continue

        try:
            send_msg(
                sock,
                {
                    "ok": False,
                    "error_type": "RuntimeError",
                    "message": f"Operação IPC desconhecida: {op!r}",
                    "traceback": "",
                },
            )
        except Exception:
            return 1


def main() -> None:
    ipc_fd = int(sys.argv[1])
    init_fd = int(sys.argv[2])
    with os.fdopen(init_fd, "r", encoding="utf-8", errors="replace") as init_stream:
        solution_code = init_stream.read()

    sock = socket.socket(fileno=ipc_fd)
    rc = 1
    try:
        rc = serve_student_module(sock, solution_code, Path("/run/student"))
    finally:
        try:
            sock.close()
        except Exception:
            pass
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
    os._exit(rc)


if __name__ == "__main__":
    main()
