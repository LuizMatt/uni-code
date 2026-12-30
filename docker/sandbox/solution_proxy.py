import os
import socket
import threading
from collections.abc import Callable
from typing import Any

from ipc import decode_value, encode_value, reconstruct_exception, recv_msg, send_msg


def _is_safe_export_name(name: str) -> bool:
    return (
        name.isidentifier()
        and not (name.startswith("__") and name.endswith("__"))
        and name != "_ipc_sock"
    )


def _make_remote_callable(
    fn_name: str,
    sock: socket.socket,
    lock: threading.Lock,
) -> Callable[..., Any]:
    _encode = encode_value
    _decode = decode_value
    _send = send_msg
    _recv = recv_msg
    _reconstruct = reconstruct_exception
    _RuntimeError = RuntimeError
    _Exception = Exception
    _bool = bool
    _str = str
    _isinstance = isinstance
    _dict = dict

    def _remote_call(*args: Any, **kwargs: Any) -> Any:
        req = {
            "op": "call",
            "name": fn_name,
            "args": _encode(args),
            "kwargs": _encode(kwargs),
        }
        with lock:
            try:
                _send(sock, req)
                resp = _recv(sock)
            except _Exception as exc:
                raise _RuntimeError(
                    "Processo da solução encerrou abruptamente durante a execução"
                ) from exc

        if resp is None:
            raise _RuntimeError("Processo da solução encerrou abruptamente durante a execução")

        if not _bool(resp.get("ok")):
            err_type = _str(resp.get("error_type", "RuntimeError"))
            msg = _str(resp.get("message", "Erro na execução da solução"))
            raise _reconstruct(err_type, msg)

        res_node: Any = resp.get("result")
        if not _isinstance(res_node, _dict):
            raise _RuntimeError("Resposta IPC inválida do worker")
        return _decode(res_node)

    _remote_call.__name__ = fn_name
    _remote_call.__qualname__ = fn_name
    return _remote_call


def build_proxy_namespace(sock: socket.socket) -> dict[str, Any]:
    """Initialize the remote student module and build exported callables/constants."""
    lock = threading.Lock()
    try:
        send_msg(sock, {"op": "init"})
        resp = recv_msg(sock)
    except Exception as exc:
        raise RuntimeError(
            "Processo da solução encerrou inesperadamente durante a importação"
        ) from exc

    if resp is None:
        raise RuntimeError("Processo da solução encerrou inesperadamente durante a importação")

    if not bool(resp.get("ok")):
        err_type = str(resp.get("error_type", "RuntimeError"))
        msg = str(resp.get("message", "Erro ao importar solution.py"))
        raise reconstruct_exception(err_type, msg)

    namespace: dict[str, Any] = {}
    raw_constants = resp.get("constants")
    if isinstance(raw_constants, dict):
        for const_name, const_node in raw_constants.items():
            if (
                isinstance(const_name, str)
                and _is_safe_export_name(const_name)
                and isinstance(const_node, dict)
            ):
                namespace[const_name] = decode_value(const_node)

    raw_callables = resp.get("callables")
    if isinstance(raw_callables, list):
        for fn_name in raw_callables:
            if isinstance(fn_name, str) and _is_safe_export_name(fn_name):
                namespace[fn_name] = _make_remote_callable(fn_name, sock, lock)

    return namespace


_ipc_fd_raw = os.environ.pop("UNICODE_IPC_FD", "").strip()
if _ipc_fd_raw:
    _ipc_sock = socket.socket(fileno=int(_ipc_fd_raw))
    try:
        globals().update(build_proxy_namespace(_ipc_sock))
    except BaseException:
        _ipc_sock.close()
        raise
