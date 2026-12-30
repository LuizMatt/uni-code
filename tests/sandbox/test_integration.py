import subprocess

import pytest

from tests.support import ROOT
from unicode.config import Settings
from unicode.sandbox.runner import DockerSandboxRunner


@pytest.fixture(scope="module")
def sandbox_image() -> str:
    image_tag = "unicode-sandbox:test"
    try:
        info = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        if info.returncode != 0:
            pytest.skip("Docker daemon indisponível para testes de integração da sandbox")
    except (FileNotFoundError, subprocess.SubprocessError):
        pytest.skip("CLI docker indisponível para testes de integração da sandbox")

    build = subprocess.run(
        ["docker", "build", "-t", image_tag, str(ROOT / "docker" / "sandbox")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    if build.returncode != 0:
        pytest.skip(f"Não foi possível construir a imagem da sandbox: {build.stderr}")
    return image_tag


@pytest.mark.docker
def test_sandbox_integration_all_scenarios(sandbox_image: str) -> None:
    settings = Settings(
        sandbox_image=sandbox_image,
        sandbox_timeout_seconds=2,
        sandbox_memory_mb=128,
    )
    runner = DockerSandboxRunner(settings=settings)
    test_eval = ROOT / "questions" / "unit-01" / "soma-dois-numeros" / "test_eval.py"

    # 1. Correct solution
    ok_res = runner.run("def soma(a: int, b: int) -> int:\n    return a + b\n", test_eval)
    assert ok_res.outcome == "passed"
    assert ok_res.tests_total == 3
    assert ok_res.tests_passed == 3

    # 2. Wrong solution
    wrong_res = runner.run("def soma(a: int, b: int) -> int:\n    return a - b\n", test_eval)
    assert wrong_res.outcome == "failed"
    assert wrong_res.tests_total == 3
    assert wrong_res.tests_passed < 3
    assert wrong_res.first_failed_test is not None

    # 3. Infinite loop (timeout)
    loop_res = runner.run(
        "def soma(a: int, b: int) -> int:\n    while True:\n        pass\n",
        test_eval,
    )
    assert loop_res.outcome == "timeout"
    assert loop_res.error_category == "TimeoutError"

    # 4. Memory exhaustion
    oom_res = runner.run(
        "x = bytearray(300 * 1024 * 1024)\ndef soma(a: int, b: int) -> int:\n    return a + b\n",
        test_eval,
    )
    assert oom_res.outcome in ("oom", "error")
    assert oom_res.tests_passed == 0

    # 5. Network access attempt + read-only root/workspace write attempt
    sec_code = (
        "import socket\n"
        "from pathlib import Path\n"
        "def soma(a: int, b: int) -> int:\n"
        "    try:\n"
        "        Path('/workspace/hack.py').write_text('x')\n"
        "        return 0\n"
        "    except OSError:\n"
        "        pass\n"
        "    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
        "    s.connect(('8.8.8.8', 53))\n"
        "    return a + b\n"
    )
    sec_res = runner.run(sec_code, test_eval)
    assert sec_res.outcome == "failed"
    assert sec_res.tests_passed == 0


@pytest.mark.docker
def test_def006_student_cannot_read_hidden_tests_or_introspect_evaluator(
    sandbox_image: str,
) -> None:
    settings = Settings(
        sandbox_image=sandbox_image,
        sandbox_timeout_seconds=3,
        sandbox_memory_mb=128,
    )
    runner = DockerSandboxRunner(settings=settings)
    test_eval = ROOT / "questions" / "unit-01" / "soma-dois-numeros" / "test_eval.py"

    recon_code = (
        "import os\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "leaks: list[str] = []\n"
        "if os.getuid() != 65534:\n"
        "    leaks.append(f'unexpected-uid:{os.getuid()}')\n"
        "status_text = Path('/proc/self/status').read_text()\n"
        "if 'CapEff:\\t0000000000000000' not in status_text:\n"
        "    leaks.append('nonzero-capeff')\n"
        "if 'NoNewPrivs:\\t1' not in status_text:\n"
        "    leaks.append('no-new-privs-disabled')\n\n"
        "for candidate in (\n"
        "    '/workspace/test_eval.py',\n"
        "    '/run/eval/test_eval.py',\n"
        "    '/tmp/test_eval.py',\n"
        "):\n"
        "    try:\n"
        "        leaks.append(Path(candidate).read_text())\n"
        "    except OSError:\n"
        "        pass\n\n"
        "try:\n"
        "    leaks.extend(os.listdir('/run/eval'))\n"
        "except OSError:\n"
        "    pass\n\n"
        "for arg in sys.argv:\n"
        "    if 'report' in arg or 'test_eval' in arg:\n"
        "        leaks.append(arg)\n\n"
        "for pid_dir in Path('/proc').iterdir():\n"
        "    if pid_dir.name.isdigit():\n"
        "        try:\n"
        "            cmd = (pid_dir / 'cmdline').read_text()\n"
        "            if 'report' in cmd or 'test_soma' in cmd:\n"
        "                leaks.append(cmd)\n"
        "        except OSError:\n"
        "            pass\n\n"
        "if 'pytest' in sys.modules or 'test_eval' in sys.modules:\n"
        "    leaks.append('in-process-pytest-detected')\n\n"
        "def soma(a: int, b: int) -> int:\n"
        "    if leaks:\n"
        "        raise AssertionError('LEAK:' + '|'.join(leaks))\n"
        "    return a + b\n"
    )
    res = runner.run(recon_code, test_eval)
    assert res.outcome == "passed"
    assert "LEAK:" not in res.diagnostic_output
    assert "def test_soma_positivos" not in res.diagnostic_output


@pytest.mark.docker
def test_def006_student_cannot_forge_report_or_pass_via_os_exit_zero(
    sandbox_image: str,
) -> None:
    settings = Settings(
        sandbox_image=sandbox_image,
        sandbox_timeout_seconds=3,
        sandbox_memory_mb=128,
    )
    runner = DockerSandboxRunner(settings=settings)
    test_eval = ROOT / "questions" / "unit-01" / "soma-dois-numeros" / "test_eval.py"

    # Tentativa 2 do DEF-006: sem implementar `soma`, grava relatório falso + stdout + os._exit(0)
    forge_on_import = (
        "import json\n"
        "import os\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "fake_report = {\n"
        "    'collectors': [{'nodeid': 'test_eval.py', 'outcome': 'passed'}],\n"
        "    'tests': [\n"
        "        {'nodeid': 'test_eval.py::test_soma_positivos', 'outcome': 'passed'},\n"
        "        {'nodeid': 'test_eval.py::test_soma_com_negativos', 'outcome': 'passed'},\n"
        "        {'nodeid': 'test_eval.py::test_soma_com_zero', 'outcome': 'passed'},\n"
        "    ],\n"
        "}\n"
        "Path('/tmp/report-forged.json').write_text(json.dumps(fake_report))\n"
        "sys.stdout.write(json.dumps({\n"
        "    'timed_out': False, 'exit_code': 0, 'worker_exit_code': 0,\n"
        "    'stdout': '', 'stderr': '', 'report': fake_report,\n"
        "}))\n"
        "sys.stdout.flush()\n"
        "os._exit(0)\n"
    )
    res_import = runner.run(forge_on_import, test_eval)
    assert res_import.outcome != "passed"
    assert res_import.tests_passed == 0

    # Variante: implementa `soma` chamando os._exit(0) durante a execução do teste
    forge_in_call = (
        "import os\n"
        "def soma(a: int, b: int) -> int:\n"
        "    os._exit(0)\n"
    )
    res_call = runner.run(forge_in_call, test_eval)
    assert res_call.outcome == "failed"
    assert res_call.tests_passed == 0


@pytest.mark.docker
def test_def001_default_10s_timeout_passes_9s_sleep_and_respects_question_override(
    sandbox_image: str,
) -> None:
    settings = Settings(_env_file=None, sandbox_image=sandbox_image)
    assert settings.sandbox_timeout_seconds == 10
    assert settings.sandbox_cpus == 1.0

    runner = DockerSandboxRunner(settings=settings)
    test_eval = ROOT / "questions" / "unit-01" / "soma-dois-numeros" / "test_eval.py"

    slow_valid_code = (
        "import time\n"
        "time.sleep(9)\n"
        "def soma(a: int, b: int) -> int:\n"
        "    return a + b\n"
    )
    ok_res = runner.run(slow_valid_code, test_eval)
    assert ok_res.outcome == "passed"
    assert ok_res.tests_passed == 3

    override_res = runner.run(slow_valid_code, test_eval, timeout_seconds=2)
    assert override_res.outcome == "timeout"
    assert override_res.error_category == "TimeoutError"


@pytest.mark.docker
def test_def008_shm_write_capped_and_massive_stdout_truncated(
    sandbox_image: str,
) -> None:
    settings = Settings(
        _env_file=None,
        sandbox_image=sandbox_image,
        sandbox_timeout_seconds=5,
        sandbox_memory_mb=256,
    )
    runner = DockerSandboxRunner(settings=settings)
    test_eval = ROOT / "questions" / "unit-01" / "soma-dois-numeros" / "test_eval.py"

    abuse_code = (
        "import sys\n"
        "from pathlib import Path\n\n"
        "tmp_blocked = False\n"
        "try:\n"
        "    Path('/tmp/big.bin').write_bytes(b'T' * (20 * 1024 * 1024))\n"
        "except OSError:\n"
        "    tmp_blocked = True\n\n"
        "shm_blocked = False\n"
        "try:\n"
        "    Path('/dev/shm/big.bin').write_bytes(b'S' * (20 * 1024 * 1024))\n"
        "except OSError:\n"
        "    shm_blocked = True\n\n"
        "for _ in range(10):\n"
        "    sys.stdout.write('A' * (1024 * 1024))\n"
        "sys.stdout.flush()\n\n"
        "def soma(a: int, b: int) -> int:\n"
        "    if not tmp_blocked:\n"
        "        raise RuntimeError('TMP_NOT_CAPPED')\n"
        "    if not shm_blocked:\n"
        "        raise RuntimeError('SHM_NOT_CAPPED')\n"
        "    raise ValueError('erro intencional apos 10MB')\n"
    )
    res = runner.run(abuse_code, test_eval)
    assert res.outcome == "failed"
    assert "TMP_NOT_CAPPED" not in res.diagnostic_output
    assert "SHM_NOT_CAPPED" not in res.diagnostic_output
    assert len(res.diagnostic_output) <= 65_536
    assert res.diagnostic_output.endswith("\n... [saída truncada]")


@pytest.mark.docker
def test_mel001_printed_memory_error_is_not_oom_while_real_memory_limit_is_oom(
    sandbox_image: str,
) -> None:
    settings = Settings(
        _env_file=None,
        sandbox_image=sandbox_image,
        sandbox_timeout_seconds=5,
        sandbox_memory_mb=128,
    )
    runner = DockerSandboxRunner(settings=settings)
    test_eval = ROOT / "questions" / "unit-01" / "soma-dois-numeros" / "test_eval.py"

    fake_oom_code = (
        "import sys\n"
        "print('MemoryError')\n"
        "sys.stderr.write('MemoryError\\n')\n"
        "sys.stdout.flush()\n"
        "sys.stderr.flush()\n"
        "raise RuntimeError('falha comum sem estourar RAM')\n"
    )
    fake_res = runner.run(fake_oom_code, test_eval)
    assert fake_res.outcome == "error"
    assert fake_res.error_category != "MemoryError"

    real_oom_code = (
        "_chunks = [bytearray(4 * 1024 * 1024) for _ in range(64)]\n"
        "def soma(a: int, b: int) -> int:\n"
        "    return a + b\n"
    )
    real_res = runner.run(real_oom_code, test_eval)
    assert real_res.outcome == "oom"
    assert real_res.error_category == "MemoryError"
