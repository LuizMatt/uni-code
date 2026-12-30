import base64
import json
import socket
import struct
from typing import Any

MAX_IPC_FRAME_BYTES = 16 * 1024 * 1024
MAX_VALUE_DEPTH = 64

_SAFE_EXCEPTIONS: dict[str, type[Exception]] = {
    "ArithmeticError": ArithmeticError,
    "AssertionError": AssertionError,
    "AttributeError": AttributeError,
    "EOFError": EOFError,
    "FileNotFoundError": FileNotFoundError,
    "ImportError": ImportError,
    "IndentationError": IndentationError,
    "IndexError": IndexError,
    "KeyError": KeyError,
    "LookupError": LookupError,
    "MemoryError": MemoryError,
    "ModuleNotFoundError": ModuleNotFoundError,
    "NameError": NameError,
    "NotImplementedError": NotImplementedError,
    "OSError": OSError,
    "OverflowError": OverflowError,
    "PermissionError": PermissionError,
    "RecursionError": RecursionError,
    "RuntimeError": RuntimeError,
    "StopIteration": StopIteration,
    "SyntaxError": SyntaxError,
    "TabError": TabError,
    "TypeError": TypeError,
    "ValueError": ValueError,
    "ZeroDivisionError": ZeroDivisionError,
}


def encode_value(value: Any, *, depth: int = 0) -> dict[str, Any]:
    """Encode supported Python primitives and containers into a tagged JSON-safe dict."""
    if depth > MAX_VALUE_DEPTH:
        raise TypeError("Profundidade máxima de estrutura excedida na serialização")

    if value is None:
        return {"t": "none"}
    if isinstance(value, bool):
        return {"t": "bool", "v": value}
    if isinstance(value, int):
        sign = "-" if value < 0 else ""
        return {"t": "int", "v": f"{sign}{abs(value):x}"}
    if isinstance(value, float):
        return {"t": "float", "v": repr(value)}
    if isinstance(value, str):
        return {"t": "str", "v": value}
    if isinstance(value, bytes):
        return {"t": "bytes", "v": base64.b64encode(value).decode("ascii")}
    if isinstance(value, list):
        return {"t": "list", "v": [encode_value(item, depth=depth + 1) for item in value]}
    if isinstance(value, tuple):
        return {"t": "tuple", "v": [encode_value(item, depth=depth + 1) for item in value]}
    if isinstance(value, set):
        return {"t": "set", "v": [encode_value(item, depth=depth + 1) for item in value]}
    if isinstance(value, frozenset):
        return {"t": "frozenset", "v": [encode_value(item, depth=depth + 1) for item in value]}
    if isinstance(value, dict):
        return {
            "t": "dict",
            "v": [
                [encode_value(k, depth=depth + 1), encode_value(v, depth=depth + 1)]
                for k, v in value.items()
            ],
        }
    raise TypeError(f"Tipo de dado não suportado pela avaliação isolada: {type(value).__name__}")


def decode_value(node: dict[str, Any], *, depth: int = 0) -> Any:
    """Decode a tagged dict created by `encode_value` without executing arbitrary code."""
    if depth > MAX_VALUE_DEPTH or not isinstance(node, dict):
        raise ValueError("Estrutura IPC inválida ou excede profundidade máxima")

    tag = node.get("t")
    val = node.get("v")

    if tag == "none":
        return None
    if tag == "bool":
        if not isinstance(val, bool):
            raise ValueError("Valor booleano inválido no IPC")
        return val
    if tag == "int":
        if not isinstance(val, str):
            raise ValueError("Valor inteiro inválido no IPC")
        return int(val, 16)
    if tag == "float":
        if not isinstance(val, str):
            raise ValueError("Valor float inválido no IPC")
        return float(val)
    if tag == "str":
        if not isinstance(val, str):
            raise ValueError("Valor string inválido no IPC")
        return val
    if tag == "bytes":
        if not isinstance(val, str):
            raise ValueError("Valor bytes inválido no IPC")
        return base64.b64decode(val.encode("ascii"))
    if tag == "list" and isinstance(val, list):
        return [decode_value(item, depth=depth + 1) for item in val]
    if tag == "tuple" and isinstance(val, list):
        return tuple(decode_value(item, depth=depth + 1) for item in val)
    if tag == "set" and isinstance(val, list):
        return {decode_value(item, depth=depth + 1) for item in val}
    if tag == "frozenset" and isinstance(val, list):
        return frozenset(decode_value(item, depth=depth + 1) for item in val)
    if tag == "dict" and isinstance(val, list):
        out: dict[Any, Any] = {}
        for pair in val:
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError("Par chave/valor inválido em dict IPC")
            k = decode_value(pair[0], depth=depth + 1)
            v = decode_value(pair[1], depth=depth + 1)
            out[k] = v
        return out
    raise ValueError(f"Tag de tipo desconhecida no IPC: {tag!r}")


def reconstruct_exception(error_type: str, message: str) -> Exception:
    """Reconstruct a safe built-in Python exception without dynamic imports or eval."""
    if error_type in ("SystemExit", "KeyboardInterrupt", "GeneratorExit"):
        return RuntimeError(f"{error_type}: {message}")
    exc_cls = _SAFE_EXCEPTIONS.get(error_type)
    if exc_cls is not None:
        return exc_cls(message)
    return RuntimeError(f"{error_type}: {message}")


def _recv_exact(sock: socket.socket, size: int) -> bytes | None:
    chunks: list[bytes] = []
    remaining = size
    while remaining > 0:
        try:
            chunk = sock.recv(remaining)
        except OSError:
            return None
        if not chunk:
            if not chunks:
                return None
            raise ConnectionError("Frame IPC truncado pelo processo remoto")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def send_msg(sock: socket.socket, payload: dict[str, Any]) -> None:
    """Send a length-prefixed UTF-8 JSON message over a connected stream socket."""
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(raw) > MAX_IPC_FRAME_BYTES:
        raise ValueError("Mensagem IPC excede o limite de 16 MB")
    header = struct.pack(">I", len(raw))
    sock.sendall(header + raw)


def recv_msg(sock: socket.socket) -> dict[str, Any] | None:
    """Receive a length-prefixed UTF-8 JSON message; returns None on clean EOF."""
    header = _recv_exact(sock, 4)
    if header is None:
        return None
    (size,) = struct.unpack(">I", header)
    if size > MAX_IPC_FRAME_BYTES:
        raise ValueError("Frame IPC recebido excede o limite de 16 MB")
    body = _recv_exact(sock, size)
    if body is None:
        raise ConnectionError("Corpo do frame IPC ausente")
    parsed = json.loads(body.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("Payload IPC deve ser um objeto JSON")
    return parsed
