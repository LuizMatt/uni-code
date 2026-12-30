import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from unicode.config import Settings
from unicode.sandbox.runner import (
    DockerSandboxRunner,
    _build_docker_run_cmd,
    _parse_container_execution,
    extract_expected_test_names,
    run_in_sandbox,
)


def test_build_docker_run_cmd_includes_multi_uid_hardening_flags() -> None:
    settings = Settings(
        sandbox_image="unicode-sandbox:test",
        sandbox_timeout_seconds=4,
        sandbox_memory_mb=128,
        sandbox_cpus=0.5,
        sandbox_pids_limit=32,
    )
    cmd = _build_docker_run_cmd(
        container_name="unicode-sbx-123",
        settings=settings,
    )
    assert cmd[:4] == ["docker", "run", "-i", "--name"]
    assert "unicode-sbx-123" in cmd
    assert "--network" in cmd and cmd[cmd.index("--network") + 1] == "none"
    assert "--read-only" in cmd
    assert "--cap-drop" in cmd and cmd[cmd.index("--cap-drop") + 1] == "ALL"
    assert cmd.count("--cap-add") == 2
    assert "SETUID" in cmd and "SETGID" in cmd
    assert "--security-opt" in cmd and cmd[cmd.index("--security-opt") + 1] == "no-new-privileges"
    assert "--pids-limit" in cmd and cmd[cmd.index("--pids-limit") + 1] == "32"
    assert "--memory" in cmd and cmd[cmd.index("--memory") + 1] == "128m"
    assert "--memory-swap" in cmd and cmd[cmd.index("--memory-swap") + 1] == "128m"
    assert "--cpus" in cmd and cmd[cmd.index("--cpus") + 1] == "0.5"
    assert "--shm-size" in cmd and cmd[cmd.index("--shm-size") + 1] == "4m"
    assert "-v" not in cmd
    tmpfs_values = [cmd[i + 1] for i, token in enumerate(cmd) if token == "--tmpfs"]
    assert any(v.startswith("/run/eval:") and "uid=10001,gid=10001" in v for v in tmpfs_values)
    assert any(v.startswith("/run/student:") and "uid=65534,gid=65534" in v for v in tmpfs_values)
    assert any(v.startswith("/tmp:") for v in tmpfs_values)
    assert cmd[-1] == "unicode-sandbox:test"


def test_parse_container_execution_all_passed() -> None:
    envelope = {
        "timed_out": False,
        "exit_code": 0,
        "stdout": "...\n3 passed in 0.02s\n",
        "stderr": "",
        "report": {
            "summary": {"total": 3, "passed": 3},
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [
                {"nodeid": "test_eval.py::test_a", "outcome": "passed"},
                {"nodeid": "test_eval.py::test_b", "outcome": "passed"},
                {"nodeid": "test_eval.py::test_c", "outcome": "passed"},
            ],
        },
    }
    res = _parse_container_execution(
        returncode=0,
        stdout=json.dumps(envelope),
        stderr="",
    )
    assert res.outcome == "passed"
    assert res.tests_total == 3
    assert res.tests_passed == 3
    assert res.first_failed_test is None
    assert res.error_category is None


def test_parse_container_execution_partial_failure_extracts_first_failed_test() -> None:
    envelope = {
        "timed_out": False,
        "exit_code": 1,
        "stdout": "1 failed, 2 passed",
        "stderr": "",
        "report": {
            "summary": {"total": 3, "passed": 2, "failed": 1},
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [
                {"nodeid": "test_eval.py::test_positivos", "outcome": "passed"},
                {
                    "nodeid": "test_eval.py::test_negativos",
                    "outcome": "failed",
                    "call": {"longrepr": "assert 0 == -10"},
                },
                {"nodeid": "test_eval.py::test_zero", "outcome": "passed"},
            ],
        },
    }
    res = _parse_container_execution(
        returncode=1,
        stdout=json.dumps(envelope),
        stderr="",
    )
    assert res.outcome == "failed"
    assert res.tests_total == 3
    assert res.tests_passed == 2
    assert res.first_failed_test == "test_negativos"
    assert "assert 0 == -10" in res.diagnostic_output


def test_parse_container_execution_syntax_error_during_collection() -> None:
    envelope = {
        "timed_out": False,
        "exit_code": 2,
        "stdout": "",
        "stderr": "",
        "report": {
            "summary": {"total": 0},
            "collectors": [
                {
                    "nodeid": "test_eval.py",
                    "outcome": "failed",
                    "longrepr": "SyntaxError: invalid syntax (solution.py, line 1)",
                }
            ],
            "tests": [],
        },
    }
    res = _parse_container_execution(
        returncode=2,
        stdout=json.dumps(envelope),
        stderr="",
    )
    assert res.outcome == "error"
    assert res.tests_total == 0
    assert res.tests_passed == 0
    assert res.error_category == "SyntaxError"
    assert "SyntaxError" in res.diagnostic_output


def test_parse_container_execution_oom_killed() -> None:
    res = _parse_container_execution(
        returncode=137,
        stdout="",
        stderr="Killed",
    )
    assert res.outcome == "oom"
    assert res.tests_total == 0
    assert res.tests_passed == 0
    assert res.error_category == "MemoryError"


def test_parse_container_execution_internal_timeout() -> None:
    envelope = {
        "timed_out": True,
        "exit_code": -9,
        "stdout": "",
        "stderr": "TimeoutExpired",
        "report": None,
    }
    res = _parse_container_execution(
        returncode=0,
        stdout=json.dumps(envelope),
        stderr="",
    )
    assert res.outcome == "timeout"
    assert res.tests_total == 0
    assert res.tests_passed == 0
    assert res.error_category == "TimeoutError"


def test_runner_always_removes_container_on_host_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_eval = tmp_path / "test_eval.py"
    test_eval.write_text("def test_ok(): assert True\n", encoding="utf-8")

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd[:2] == ["docker", "run"]:
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=5)
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    res = run_in_sandbox("x = 1\n", test_eval, settings=Settings(sandbox_timeout_seconds=2))
    assert res.outcome == "timeout"
    assert res.error_category == "TimeoutError"
    assert len(calls) == 2
    assert calls[0][:2] == ["docker", "run"]
    assert calls[1][:3] == ["docker", "rm", "-f"]


def test_parse_container_execution_non_zero_exit_with_all_tests_passed() -> None:
    envelope = {
        "timed_out": False,
        "exit_code": 1,
        "stdout": "3 passed",
        "stderr": "warning or abnormal exit",
        "report": {
            "summary": {"total": 3, "passed": 3},
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [
                {"nodeid": "test_eval.py::test_a", "outcome": "passed"},
                {"nodeid": "test_eval.py::test_b", "outcome": "passed"},
                {"nodeid": "test_eval.py::test_c", "outcome": "passed"},
            ],
        },
    }
    res = _parse_container_execution(
        returncode=1,
        stdout=json.dumps(envelope),
        stderr="warning or abnormal exit",
    )
    assert res.outcome == "failed"
    assert res.tests_total == 3
    assert res.tests_passed == 3


def test_runner_cleanup_error_does_not_mask_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_eval = tmp_path / "test_eval.py"
    test_eval.write_text("def test_ok(): assert True\n", encoding="utf-8")

    envelope = {
        "timed_out": False,
        "exit_code": 0,
        "stdout": "ok",
        "stderr": "",
        "report": {
            "summary": {"total": 1, "passed": 1},
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [{"nodeid": "test_eval.py::test_ok", "outcome": "passed"}],
        },
    }

    kw_records: list[dict[str, Any]] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        kw_records.append(kwargs)
        if cmd[:2] == ["docker", "run"]:
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout=json.dumps(envelope), stderr=""
            )
        # docker rm raises an exception
        raise OSError("Host docker daemon communication failure")

    monkeypatch.setattr(subprocess, "run", fake_run)

    res = run_in_sandbox("x = 1\n", test_eval, settings=Settings(sandbox_timeout_seconds=2))
    assert res.outcome == "passed"
    assert res.tests_passed == 1
    # Check that encoding and errors were provided to subprocess.run
    assert kw_records[0].get("encoding") == "utf-8"
    assert kw_records[0].get("errors") == "replace"
    assert kw_records[1].get("encoding") == "utf-8"
    assert kw_records[1].get("errors") == "replace"


def test_runner_missing_test_eval_raises_file_not_found(tmp_path: Path) -> None:
    runner = DockerSandboxRunner()
    with pytest.raises(FileNotFoundError):
        runner.run("x = 1\n", tmp_path / "nonexistent_test_eval.py")


def test_extract_expected_test_names_finds_top_level_and_test_class_methods() -> None:
    src = (
        "def helper() -> int:\n    return 1\n\n"
        "def test_alpha() -> None:\n    assert True\n\n"
        "class TestGroup:\n"
        "    def test_beta(self) -> None:\n        assert True\n"
        "    def _not_a_test(self) -> None:\n        pass\n"
    )
    assert extract_expected_test_names(src) == {"test_alpha", "test_beta"}


def test_parse_container_execution_rejects_forged_unknown_or_missing_tests() -> None:
    forged_single = {
        "timed_out": False,
        "exit_code": 0,
        "worker_exit_code": 0,
        "stdout": "",
        "stderr": "",
        "report": {
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [{"nodeid": "test_eval.py::test_fake", "outcome": "passed"}],
        },
    }
    res_unknown = _parse_container_execution(
        returncode=0,
        stdout=json.dumps(forged_single),
        stderr="",
        expected_test_names={"test_real_1", "test_real_2"},
    )
    assert res_unknown.outcome == "error"
    assert res_unknown.tests_passed == 0
    assert res_unknown.error_category == "IntegrityError"

    partial_report = {
        "timed_out": False,
        "exit_code": 0,
        "worker_exit_code": 0,
        "stdout": "",
        "stderr": "",
        "report": {
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [{"nodeid": "test_eval.py::test_real_1", "outcome": "passed"}],
        },
    }
    res_missing = _parse_container_execution(
        returncode=0,
        stdout=json.dumps(partial_report),
        stderr="",
        expected_test_names={"test_real_1", "test_real_2"},
    )
    assert res_missing.outcome == "error"
    assert res_missing.tests_passed == 0
    assert res_missing.error_category == "IntegrityError"


def test_parse_container_execution_strips_parametrize_brackets_from_first_failed_test() -> None:
    envelope = {
        "timed_out": False,
        "exit_code": 1,
        "worker_exit_code": 0,
        "stdout": "",
        "stderr": "",
        "report": {
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [
                {
                    "nodeid": "test_eval.py::test_soma[segredo_oculto-999]",
                    "outcome": "failed",
                    "call": {"longrepr": "assert 1 == 999"},
                }
            ],
        },
    }
    res = _parse_container_execution(
        returncode=1,
        stdout=json.dumps(envelope),
        stderr="",
        expected_test_names={"test_soma"},
    )
    assert res.outcome == "failed"
    assert res.first_failed_test == "test_soma"
    assert "segredo_oculto" not in (res.first_failed_test or "")

    envelope_with_colons = {
        "timed_out": False,
        "exit_code": 1,
        "worker_exit_code": 0,
        "stdout": "",
        "stderr": "",
        "report": {
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [
                {
                    "nodeid": "test_eval.py::test_soma[segredo::oculto-999]",
                    "outcome": "failed",
                    "call": {"longrepr": "assert 1 == 999"},
                }
            ],
        },
    }
    res_colons = _parse_container_execution(
        returncode=1,
        stdout=json.dumps(envelope_with_colons),
        stderr="",
        expected_test_names={"test_soma"},
    )
    assert res_colons.outcome == "failed"
    assert res_colons.first_failed_test == "test_soma"
    assert "segredo" not in (res_colons.first_failed_test or "")
    assert "oculto" not in (res_colons.first_failed_test or "")


def test_parse_container_execution_detects_worker_sigkill_as_oom() -> None:
    envelope = {
        "timed_out": False,
        "exit_code": 1,
        "worker_exit_code": -9,
        "stdout": "",
        "stderr": "",
        "report": None,
    }
    res = _parse_container_execution(
        returncode=0,
        stdout=json.dumps(envelope),
        stderr="",
        expected_test_names={"test_ok"},
    )
    assert res.outcome == "oom"
    assert res.error_category == "MemoryError"


def test_run_in_sandbox_sends_payload_via_stdin_without_host_bind_mount(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_eval = tmp_path / "test_eval.py"
    test_eval.write_text("def test_ok() -> None:\n    assert True\n", encoding="utf-8")

    envelope = {
        "timed_out": False,
        "exit_code": 0,
        "worker_exit_code": 0,
        "stdout": "1 passed",
        "stderr": "",
        "report": {
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [{"nodeid": "test_eval.py::test_ok", "outcome": "passed"}],
        },
    }
    captured_inputs: list[str] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd[:3] == ["docker", "run", "-i"]:
            captured_inputs.append(str(kwargs.get("input", "")))
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout=json.dumps(envelope), stderr=""
            )
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    res = run_in_sandbox("def ok() -> int:\n    return 1\n", test_eval, settings=Settings())
    assert res.outcome == "passed"
    assert len(captured_inputs) == 1
    sent_payload = json.loads(captured_inputs[0])
    assert "def ok()" in sent_payload["solution_code"]
    assert "def test_ok()" in sent_payload["test_eval_code"]


def test_run_in_sandbox_honors_per_question_timeout_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_eval = tmp_path / "test_eval.py"
    test_eval.write_text("def test_ok() -> None:\n    assert True\n", encoding="utf-8")

    envelope = {
        "timed_out": False,
        "exit_code": 0,
        "worker_exit_code": 0,
        "stdout": "1 passed",
        "stderr": "",
        "report": {
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [{"nodeid": "test_eval.py::test_ok", "outcome": "passed"}],
        },
    }
    captured_payloads: list[dict[str, Any]] = []
    captured_host_timeouts: list[float] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd[:3] == ["docker", "run", "-i"]:
            captured_payloads.append(json.loads(str(kwargs["input"])))
            captured_host_timeouts.append(float(kwargs["timeout"]))
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout=json.dumps(envelope), stderr=""
            )
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="false\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    runner = DockerSandboxRunner(settings=Settings(sandbox_timeout_seconds=10))
    res = runner.run("def ok() -> int:\n    return 1\n", test_eval, timeout_seconds=14)
    assert res.outcome == "passed"
    assert captured_payloads[0]["timeout_seconds"] == 14
    assert captured_host_timeouts[0] == 17.0

    with pytest.raises(ValueError, match="timeout_seconds"):
        runner.run("def ok() -> int:\n    return 1\n", test_eval, timeout_seconds=0)


def test_parse_container_execution_truncates_massive_diagnostic_output() -> None:
    huge_stdout = "X" * 300_000
    envelope = {
        "timed_out": False,
        "exit_code": 1,
        "worker_exit_code": 0,
        "stdout": huge_stdout,
        "stderr": "",
        "report": {
            "collectors": [{"nodeid": "test_eval.py", "outcome": "passed"}],
            "tests": [
                {
                    "nodeid": "test_eval.py::test_ok",
                    "outcome": "failed",
                    "call": {"longrepr": "AssertionError: falhou"},
                }
            ],
        },
    }
    res = _parse_container_execution(
        returncode=1,
        stdout=json.dumps(envelope),
        stderr="",
        expected_test_names={"test_ok"},
    )
    assert res.outcome == "failed"
    assert len(res.diagnostic_output) == 65_536
    assert res.diagnostic_output.startswith("passed=0/1\n\n[test_ok]\nAssertionError: falhou")
    assert res.diagnostic_output.endswith("\n... [saída truncada]")


def test_mel001_printing_memory_error_does_not_classify_as_oom() -> None:
    # Case 1: Non-JSON / crashed output containing literal "MemoryError" without OOM signal
    res_raw = _parse_container_execution(
        returncode=1,
        stdout="MemoryError impresso pelo aluno",
        stderr="",
        oom_killed=False,
    )
    assert res_raw.outcome == "error"
    assert res_raw.error_category == "SandboxError"

    # Case 2: Non-zero exit without pytest report, printing "MemoryError"
    env_no_report = {
        "timed_out": False,
        "exit_code": 1,
        "worker_exit_code": 1,
        "stdout": "MemoryError",
        "stderr": "MemoryError fake",
        "report": None,
    }
    res_no_report = _parse_container_execution(
        returncode=0,
        stdout=json.dumps(env_no_report),
        stderr="",
        oom_killed=False,
    )
    assert res_no_report.outcome == "error"
    assert res_no_report.error_category == "ExecutionError"

    # Case 3: Collection error where student printed "MemoryError" and raised RuntimeError
    env_collector = {
        "timed_out": False,
        "exit_code": 2,
        "worker_exit_code": 0,
        "stdout": "MemoryError",
        "stderr": "",
        "report": {
            "collectors": [
                {
                    "nodeid": "test_eval.py",
                    "outcome": "failed",
                    "longrepr": "RuntimeError: falha comum apos print MemoryError",
                }
            ],
            "tests": [],
        },
    }
    res_collector = _parse_container_execution(
        returncode=0,
        stdout=json.dumps(env_collector),
        stderr="",
        oom_killed=False,
    )
    assert res_collector.outcome == "error"
    assert res_collector.error_category == "CollectionError"


def test_run_in_sandbox_detects_oom_via_docker_inspect_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_eval = tmp_path / "test_eval.py"
    test_eval.write_text("def test_ok() -> None:\n    assert True\n", encoding="utf-8")

    envelope = {
        "timed_out": False,
        "exit_code": 1,
        "worker_exit_code": 1,
        "stdout": "",
        "stderr": "",
        "report": None,
    }

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd[:3] == ["docker", "run", "-i"]:
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout=json.dumps(envelope), stderr=""
            )
        if cmd[:2] == ["docker", "inspect"]:
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="true\n", stderr="")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    res = run_in_sandbox("x = 1\n", test_eval, settings=Settings())
    assert res.outcome == "oom"
    assert res.error_category == "MemoryError"


def test_parse_container_execution_sanitizes_null_bytes() -> None:
    payload = {
        "timed_out": False,
        "exit_code": 1,
        "worker_exit_code": 1,
        "stdout": "antes\x00depois",
        "stderr": "err\x00msg",
        "report": {
            "collectors": [],
            "tests": [
                {
                    "nodeid": "test_eval.py::test_caso\x00nulo",
                    "outcome": "failed",
                    "call": {"longrepr": "assert 'a\x00b' == 'ab'"},
                }
            ],
        },
    }
    res = _parse_container_execution(
        returncode=0,
        stdout=json.dumps(payload),
        stderr="",
        expected_test_names=None,
    )
    assert res.outcome == "failed"
    assert "\x00" not in res.diagnostic_output
    assert "antes\ufffddepois" in res.diagnostic_output
    assert "err\ufffdmsg" in res.diagnostic_output
    assert "assert 'a\ufffdb' == 'ab'" in res.diagnostic_output
    assert res.first_failed_test is not None
    assert "\x00" not in res.first_failed_test
