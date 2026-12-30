import ast
import json
import re
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from unicode.config import Settings, get_settings
from unicode.models.sandbox import SandboxResult

_SANDBOX_SHM_SIZE = "4m"
_MAX_DIAGNOSTIC_OUTPUT_CHARS = 65_536
_TRUNCATION_SUFFIX = "\n... [saída truncada]"

_ERROR_TYPE_RE = re.compile(
    r"\b(SyntaxError|IndentationError|TabError|ImportError|ModuleNotFoundError|"
    r"NameError|TypeError|RecursionError|OSError|PermissionError)\b"
)


class SandboxRunner(Protocol):
    """Protocol for isolated test execution engines."""

    def run(
        self,
        code: str,
        test_eval_path: Path,
        *,
        timeout_seconds: int | None = None,
    ) -> SandboxResult: ...


def extract_expected_test_names(test_eval_source: str) -> set[str]:
    """Extract expected `test_*` function and `Test*` method names from `test_eval.py` via AST."""
    tree = ast.parse(test_eval_source)
    expected: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
            "test_"
        ):
            expected.add(node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for item in node.body:
                if isinstance(
                    item, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and item.name.startswith("test_"):
                    expected.add(item.name)
    return expected


def _sanitize_nul(text: str) -> str:
    return text.replace("\x00", "\ufffd")


def _truncate_output(text: str, max_chars: int = _MAX_DIAGNOSTIC_OUTPUT_CHARS) -> str:
    if len(text) <= max_chars:
        return text
    if max_chars <= len(_TRUNCATION_SUFFIX):
        return text[:max_chars]
    keep = max_chars - len(_TRUNCATION_SUFFIX)
    return f"{text[:keep]}{_TRUNCATION_SUFFIX}"


def _build_docker_run_cmd(
    *,
    container_name: str,
    settings: Settings,
) -> list[str]:
    return [
        "docker",
        "run",
        "-i",
        "--name",
        container_name,
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--cap-add",
        "SETUID",
        "--cap-add",
        "SETGID",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        str(settings.sandbox_pids_limit),
        "--memory",
        f"{settings.sandbox_memory_mb}m",
        "--memory-swap",
        f"{settings.sandbox_memory_mb}m",
        "--cpus",
        str(settings.sandbox_cpus),
        "--shm-size",
        _SANDBOX_SHM_SIZE,
        "--tmpfs",
        "/run/eval:rw,noexec,nosuid,size=4m,mode=0700,uid=10001,gid=10001",
        "--tmpfs",
        "/run/student:rw,noexec,nosuid,size=4m,mode=0700,uid=65534,gid=65534",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=16m,mode=1777",
        settings.sandbox_image,
    ]


def _inspect_container_oom_killed(container_name: str) -> bool:
    try:
        proc = subprocess.run(
            ["docker", "inspect", "--format", "{{.State.OOMKilled}}", container_name],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except Exception:
        return False
    return proc.returncode == 0 and proc.stdout.strip().lower() == "true"


def _extract_error_category(text: str, default: str = "ExecutionError") -> str:
    match = _ERROR_TYPE_RE.search(text)
    if match:
        return match.group(1)
    return default


def _extract_base_test_name(nodeid: str) -> str:
    return nodeid.split("[", 1)[0].split("::")[-1].strip()


def _parse_container_execution_raw(
    *,
    returncode: int,
    stdout: str,
    stderr: str,
    expected_test_names: set[str] | None = None,
    oom_killed: bool = False,
) -> SandboxResult:
    if returncode == 137:
        diag = f"Container finalizado por limite de memória (exit 137).\n{stderr}".strip()
        return SandboxResult(
            outcome="oom",
            tests_total=0,
            tests_passed=0,
            error_category="MemoryError",
            diagnostic_output=diag,
        )

    try:
        envelope = json.loads(stdout) if stdout.strip() else None
    except json.JSONDecodeError:
        envelope = None

    if not isinstance(envelope, dict):
        combined = f"returncode={returncode}\nstdout={stdout}\nstderr={stderr}".strip()
        if oom_killed:
            return SandboxResult(
                outcome="oom",
                tests_total=0,
                tests_passed=0,
                error_category="MemoryError",
                diagnostic_output=combined or "Estouro de memória detectado na sandbox.",
            )
        return SandboxResult(
            outcome="error",
            tests_total=0,
            tests_passed=0,
            error_category="SandboxError",
            diagnostic_output=combined,
        )

    if bool(envelope.get("timed_out")) and not oom_killed:
        diag = (
            f"Tempo limite excedido.\n{envelope.get('stdout', '')}\n{envelope.get('stderr', '')}"
        ).strip()
        return SandboxResult(
            outcome="timeout",
            tests_total=0,
            tests_passed=0,
            error_category="TimeoutError",
            diagnostic_output=diag,
        )

    inner_exit = int(envelope.get("exit_code", -1))
    worker_exit = int(envelope.get("worker_exit_code", 0))
    inner_stdout = str(envelope.get("stdout", ""))
    inner_stderr = str(envelope.get("stderr", ""))
    combined_out = f"{inner_stdout}\n{inner_stderr}".strip()

    if oom_killed or inner_exit in (-9, 137) or worker_exit in (-9, 137):
        return SandboxResult(
            outcome="oom",
            tests_total=0,
            tests_passed=0,
            error_category="MemoryError",
            diagnostic_output=combined_out or "Estouro de memória detectado na sandbox.",
        )

    report = envelope.get("report")
    if not isinstance(report, dict):
        category = _extract_error_category(combined_out, default="ExecutionError")
        return SandboxResult(
            outcome="error",
            tests_total=0,
            tests_passed=0,
            error_category=category,
            diagnostic_output=combined_out or f"Falha sem relatório JSON (exit={inner_exit}).",
        )

    collectors: list[dict[str, Any]] = [
        c for c in (report.get("collectors") or []) if isinstance(c, dict)
    ]
    failed_collectors = [c for c in collectors if c.get("outcome") == "failed"]
    if failed_collectors:
        longreprs = "\n".join(str(c.get("longrepr", "")) for c in failed_collectors).strip()
        diag = f"{longreprs}\n{combined_out}".strip()
        category = _extract_error_category(diag, default="CollectionError")
        return SandboxResult(
            outcome="error",
            tests_total=0,
            tests_passed=0,
            error_category=category,
            diagnostic_output=diag,
        )

    tests_list: list[dict[str, Any]] = [
        t for t in (report.get("tests") or []) if isinstance(t, dict)
    ]
    tests_total = len(tests_list)
    if tests_total == 0:
        category = _extract_error_category(combined_out, default="NoTestsCollected")
        return SandboxResult(
            outcome="error",
            tests_total=0,
            tests_passed=0,
            error_category=category,
            diagnostic_output=combined_out or "Nenhum teste coletado.",
        )

    reported_base_names = {
        _extract_base_test_name(str(t.get("nodeid", ""))) for t in tests_list
    }
    if expected_test_names is not None:
        if not expected_test_names or reported_base_names != expected_test_names:
            return SandboxResult(
                outcome="error",
                tests_total=0,
                tests_passed=0,
                error_category="IntegrityError",
                diagnostic_output=(
                    "Integridade do relatório violada: conjunto de testes reportados diverge "
                    "da especificação da questão."
                ),
            )

    tests_passed = sum(1 for t in tests_list if t.get("outcome") == "passed")
    first_failed_test: str | None = None
    failure_details: list[str] = []

    for t in tests_list:
        if t.get("outcome") != "passed":
            base_name = _extract_base_test_name(str(t.get("nodeid", "")))
            if first_failed_test is None and base_name:
                first_failed_test = base_name
            call_info = t.get("call")
            if isinstance(call_info, dict) and call_info.get("longrepr"):
                failure_details.append(f"[{base_name}]\n{call_info['longrepr']}")

    diag_parts = [f"passed={tests_passed}/{tests_total}"]
    if failure_details:
        diag_parts.extend(failure_details)
    if combined_out:
        diag_parts.append(combined_out)
    diagnostic_output = "\n\n".join(diag_parts)

    if tests_passed == tests_total and inner_exit == 0:
        return SandboxResult(
            outcome="passed",
            tests_total=tests_total,
            tests_passed=tests_passed,
            diagnostic_output=diagnostic_output,
        )

    return SandboxResult(
        outcome="failed",
        tests_total=tests_total,
        tests_passed=tests_passed,
        first_failed_test=first_failed_test,
        diagnostic_output=diagnostic_output,
    )


def _parse_container_execution(
    *,
    returncode: int,
    stdout: str,
    stderr: str,
    expected_test_names: set[str] | None = None,
    oom_killed: bool = False,
) -> SandboxResult:
    raw = _parse_container_execution_raw(
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
        expected_test_names=expected_test_names,
        oom_killed=oom_killed,
    )
    return replace(
        raw,
        diagnostic_output=_truncate_output(_sanitize_nul(raw.diagnostic_output)),
        first_failed_test=(
            _sanitize_nul(raw.first_failed_test)
            if raw.first_failed_test is not None
            else None
        ),
        error_category=(
            _sanitize_nul(raw.error_category)
            if raw.error_category is not None
            else None
        ),
    )


def run_in_sandbox(
    code: str,
    test_eval_path: Path,
    *,
    settings: Settings | None = None,
    timeout_seconds: int | None = None,
) -> SandboxResult:
    """Run student code against `test_eval_path` inside an ephemeral hardened container."""
    if not test_eval_path.exists() or not test_eval_path.is_file():
        raise FileNotFoundError(f"arquivo de testes não encontrado: {test_eval_path}")

    cfg = settings or get_settings()
    effective_timeout = (
        timeout_seconds if timeout_seconds is not None else cfg.sandbox_timeout_seconds
    )
    if isinstance(effective_timeout, bool) or effective_timeout <= 0:
        raise ValueError(f"timeout_seconds inválido para execução na sandbox: {effective_timeout}")

    test_eval_code = test_eval_path.read_text(encoding="utf-8")
    expected_tests = extract_expected_test_names(test_eval_code)

    container_name = f"unicode-sbx-{uuid4().hex}"
    cmd = _build_docker_run_cmd(
        container_name=container_name,
        settings=cfg,
    )
    payload_json = json.dumps(
        {
            "solution_code": code,
            "test_eval_code": test_eval_code,
            "timeout_seconds": effective_timeout,
        },
        ensure_ascii=False,
    )
    host_timeout = effective_timeout + 3
    oom_killed = False

    try:
        proc = subprocess.run(
            cmd,
            input=payload_json,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=host_timeout,
            check=False,
        )
        oom_killed = _inspect_container_oom_killed(container_name)
    except subprocess.TimeoutExpired:
        return SandboxResult(
            outcome="timeout",
            tests_total=0,
            tests_passed=0,
            error_category="TimeoutError",
            diagnostic_output=(
                f"Execução excedeu o tempo máximo de {effective_timeout}s."
            ),
        )
    finally:
        try:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                check=False,
            )
        except Exception:
            pass

    return _parse_container_execution(
        returncode=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
        expected_test_names=expected_tests,
        oom_killed=oom_killed,
    )


class DockerSandboxRunner:
    """Default Docker-based sandbox runner."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    def run(
        self,
        code: str,
        test_eval_path: Path,
        *,
        timeout_seconds: int | None = None,
    ) -> SandboxResult:
        return run_in_sandbox(
            code,
            test_eval_path,
            settings=self._settings,
            timeout_seconds=timeout_seconds,
        )
