from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_jtl import analyze_carga_jtl, build_metrics_bundle  # noqa: E402
from generate_jmx import build_carga_jmx_xml, write_jmeter_assets  # noqa: E402

BRT = timezone(timedelta(hours=-3))
REPO_ROOT = Path(__file__).resolve().parents[2]
QA_DIR = Path(__file__).resolve().parent
EVIDENCE_DIR = QA_DIR / "evidencias"
JMETER_DIR = REPO_ROOT / "jmeter"
JMETER_BAT = Path(
    os.environ.get(
        "UNICODE_JMETER_BAT",
        r"C:\Users\luizm\Desktop\apache-jmeter-5.6.3\apache-jmeter-5.6.3\bin\jmeter.bat",
    )
)
API_CONTAINER_NAME = "unicode-web-qa"
API_IMAGE_NAME = "unicode-web-qa:4d99ccd"
DOCKER_NETWORK_NAME = "unicode_default"


def now_brt() -> str:
    return datetime.now(BRT).strftime("%d/%m/%Y %H:%M:%S BRT")


def _run_capture(cmd: list[str], *, cwd: Path = REPO_ROOT) -> str:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return (proc.stdout + "\n" + proc.stderr).strip()


def collect_environment_info(api_mode: str) -> dict[str, Any]:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    ps_hw = _run_capture(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "$cpu=(Get-CimInstance Win32_Processor | Select-Object -First 1); "
            "$cs=(Get-CimInstance Win32_ComputerSystem); "
            "$os=(Get-CimInstance Win32_OperatingSystem); "
            "@{cpu=$cpu.Name.Trim(); cores=$cpu.NumberOfCores; logical=$cpu.NumberOfLogicalProcessors; "
            "ram_gb=[math]::Round($cs.TotalPhysicalMemory/1GB,1); "
            "os=\"$($os.Caption) ($($os.Version))\"} | ConvertTo-Json -Compress",
        ]
    )
    try:
        hw = json.loads(ps_hw.splitlines()[-1])
    except Exception:
        hw = {
            "cpu": platform.processor(),
            "cores": os.cpu_count(),
            "logical": os.cpu_count(),
            "ram_gb": None,
            "os": platform.platform(),
        }

    java_out = _run_capture(["java", "-version"])
    java_line = next((l.strip() for l in java_out.splitlines() if "version" in l.lower()), java_out)
    docker_ver = _run_capture(["docker", "--version"]).splitlines()[0]
    git_head = _run_capture(["git", "rev-parse", "--short", "HEAD"]).splitlines()[0]

    info = {
        "collected_at_brt": now_brt(),
        "commit_testado": "4d99ccd",
        "git_head_qa": git_head,
        "cpu": hw.get("cpu"),
        "cores": hw.get("cores"),
        "logical_processors": hw.get("logical"),
        "ram_gb": hw.get("ram_gb"),
        "os": hw.get("os"),
        "java_version": java_line,
        "jmeter_version": "Apache JMeter 5.6.3",
        "jmeter_path": str(JMETER_BAT),
        "docker_version": docker_ver,
        "api_mode": api_mode,
        "api_url": "http://localhost:8000",
    }
    (EVIDENCE_DIR / "ambiente.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return info


def _wait_for_api(timeout_s: float = 45.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8000/api/auth/me", timeout=3) as resp:
                if resp.status in (200, 401):
                    return True
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                return True
        except Exception:
            pass
        time.sleep(1.0)
    return False


def ensure_postgres_and_seed() -> None:
    print("[ENV] Subindo PostgreSQL 16 via docker compose (porta 5433 conforme .env)...")
    compose_env = {**os.environ, "UNICODE_PG_PORT": "5433"}
    subprocess.run(
        ["docker", "compose", "up", "-d", "postgres"],
        cwd=str(REPO_ROOT),
        env=compose_env,
        check=True,
    )
    time.sleep(2.0)
    print("[ENV] Aplicando migrações Alembic...")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=str(REPO_ROOT), check=True)
    print("[ENV] Restaurando seed limpo...")
    subprocess.run([sys.executable, "seed.py", "--reset"], cwd=str(REPO_ROOT), check=True)


def reset_seed() -> None:
    print("[SEED] Executando python seed.py --reset...")
    subprocess.run([sys.executable, "seed.py", "--reset"], cwd=str(REPO_ROOT), check=True)


def start_api_docker_or_host() -> tuple[str, subprocess.Popen[str] | None]:
    """Start unicode-web in Docker using root Dockerfile; fallback to host uvicorn if build fails."""
    if _wait_for_api(3.0):
        # Verifica se o container unicode-web-qa já está rodando
        ps_out = _run_capture(["docker", "ps", "--filter", f"name={API_CONTAINER_NAME}", "--format", "{{.Names}}"])
        if API_CONTAINER_NAME in ps_out:
            print(f"[OK] Reutilizando container {API_CONTAINER_NAME} já ativo em http://localhost:8000.")
            return "docker", None

    subprocess.run(
        ["docker", "rm", "-f", API_CONTAINER_NAME],
        cwd=str(REPO_ROOT),
        capture_output=True,
    )
    print(f"[DOCKER] Buildando imagem {API_IMAGE_NAME} a partir do Dockerfile oficial...")
    build = subprocess.run(
        ["docker", "build", "-t", API_IMAGE_NAME, "."],
        cwd=str(REPO_ROOT),
    )
    if build.returncode == 0:
        print(f"[DOCKER] Subindo container {API_CONTAINER_NAME} na rede {DOCKER_NETWORK_NAME}...")
        run_proc = subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                API_CONTAINER_NAME,
                "--network",
                DOCKER_NETWORK_NAME,
                "-p",
                "127.0.0.1:8000:8000",
                "-e",
                "UNICODE_PANEL_DATABASE_URL=postgresql://unicode_panel:unicode_panel@postgres:5432/unicode",
                API_IMAGE_NAME,
            ],
            cwd=str(REPO_ROOT),
        )
        if run_proc.returncode == 0 and _wait_for_api(45.0):
            print("[OK] API unicode-web ativa em Docker (http://localhost:8000).")
            return "docker", None

    print("[WARN] Build/run Docker falhou; acionando fallback nativo (uv run unicode-web --port 8000).")
    host_proc = subprocess.Popen(
        [sys.executable, "-m", "unicode.cli_web", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(REPO_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    if not _wait_for_api(30.0):
        host_proc.terminate()
        raise RuntimeError("API unicode-web não respondeu em http://127.0.0.1:8000.")
    print("[OK] API unicode-web ativa em modo nativo (http://localhost:8000).")
    return "host_fallback", host_proc


def stop_api(api_mode: str, host_proc: subprocess.Popen[str] | None) -> None:
    if api_mode == "docker":
        subprocess.run(["docker", "rm", "-f", API_CONTAINER_NAME], capture_output=True)
    elif host_proc is not None:
        host_proc.terminate()


def run_smoke_test() -> None:
    print("[SMOKE] Passo 6: Validando plano com 1 usuário por 20 s...")
    reset_seed()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        smoke_jmx = tmp_dir / "smoke.jmx"
        smoke_jtl = tmp_dir / "smoke.jtl"
        shutil.copy2(JMETER_DIR / "usuarios.csv", tmp_dir / "usuarios.csv")
        smoke_jmx.write_text(
            build_carga_jmx_xml(threads=1, ramp_up=1, duration=20, enable_results_tree=False),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [str(JMETER_BAT), "-n", "-t", str(smoke_jmx), "-l", str(smoke_jtl), "-f"],
            cwd=str(tmp_dir),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        print(proc.stdout[-1200:])
        if proc.returncode != 0:
            raise RuntimeError(f"Smoke test falhou (exit={proc.returncode}): {proc.stderr}")
        summary = analyze_carga_jtl(smoke_jtl)
        print(
            f"[SMOKE] Amostras={summary['total']['samples']} | "
            f"Erros={summary['total']['error_pct']}% | Rotas={len(summary['by_label'])}"
        )
        if summary["total"]["failures"] > 0 or len(summary["by_label"]) < 6:
            raise RuntimeError(
                f"Smoke test encontrou erros ou rotas ausentes: {summary['top_errors']}"
            )
    print("[OK] Smoke test 100% verde (0 erros em todas as 6 rotas).")


def run_carga_test() -> None:
    print("[CARGA] Passo 7: Rodando teste de carga oficial (50 usuários, 5 min)...")
    reset_seed()
    out_jtl = JMETER_DIR / "resultados" / "carga.jtl"
    out_report = JMETER_DIR / "relatorios" / "carga"
    if out_report.exists():
        shutil.rmtree(out_report)
    cmd = [
        str(JMETER_BAT),
        "-n",
        "-t",
        "carga.jmx",
        "-l",
        str(out_jtl),
        "-f",
        "-e",
        "-o",
        str(out_report),
        "-Jjmeter.reportgenerator.overall_granularity=5000",
    ]
    proc = subprocess.run(cmd, cwd=str(JMETER_DIR), stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        raise RuntimeError(f"Teste de carga falhou com exit={proc.returncode}")
    print(f"[OK] Relatório HTML de carga gerado em {out_report / 'index.html'}")


class DockerStatsMonitor:
    def __init__(self, csv_path: Path, peak_log_path: Path, peak_window_s: tuple[int, int]) -> None:
        self.csv_path = csv_path
        self.peak_log_path = peak_log_path
        self.peak_window_s = peak_window_s
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._t0 = 0.0
        self._peak_captured = False

    def start(self) -> None:
        self._t0 = time.time()
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        with self.csv_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp_brt", "elapsed_s", "name", "cpu_pct", "mem_usage", "mem_pct"])
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=15)

    def _loop(self) -> None:
        while not self._stop.is_set():
            elapsed = int(time.time() - self._t0)
            ts = now_brt()
            fmt = "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}"
            proc = subprocess.run(
                ["docker", "stats", "--no-stream", "--format", fmt],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            lines = [l.strip() for l in proc.stdout.splitlines() if l.strip()]
            with self.csv_path.open("a", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                for line in lines:
                    parts = line.split("|")
                    if len(parts) == 4:
                        writer.writerow([ts, elapsed, parts[0], parts[1], parts[2], parts[3]])

            if (
                not self._peak_captured
                and self.peak_window_s[0] <= elapsed <= self.peak_window_s[1]
            ):
                pretty = _run_capture(["docker", "stats", "--no-stream"])
                header = (
                    f"$ docker stats --no-stream   # Captura no pico de stress ({elapsed}s · {ts})\n"
                    + "-" * 96
                    + "\n"
                )
                self.peak_log_path.write_text(header + pretty + "\n", encoding="utf-8")
                self._peak_captured = True

            self._stop.wait(5.0)


def run_stress_test(max_stress_users: int = 800) -> None:
    print(f"[STRESS] Passo 10: Rodando teste de stress oficial (até {max_stress_users} usuários)...")
    reset_seed()
    out_jtl = JMETER_DIR / "resultados" / "stress.jtl"
    out_report = JMETER_DIR / "relatorios" / "stress"
    if out_report.exists():
        shutil.rmtree(out_report)

    steps_count = 6 + max(0, (max_stress_users - 800) // 200)
    peak_start = (steps_count - 1) * 120 + 20
    peak_end = steps_count * 120 - 10
    monitor = DockerStatsMonitor(
        EVIDENCE_DIR / "docker_stats.csv",
        EVIDENCE_DIR / "docker-stats-pico.log",
        peak_window_s=(peak_start, peak_end),
    )
    monitor.start()
    try:
        cmd = [
            str(JMETER_BAT),
            "-n",
            "-t",
            "stress.jmx",
            "-l",
            str(out_jtl),
            "-f",
            "-e",
            "-o",
            str(out_report),
            "-Jjmeter.reportgenerator.overall_granularity=10000",
        ]
        proc = subprocess.run(cmd, cwd=str(JMETER_DIR), stdin=subprocess.DEVNULL)
        if proc.returncode != 0:
            raise RuntimeError(f"Teste de stress falhou com exit={proc.returncode}")
    finally:
        monitor.stop()
    print(f"[OK] Relatório HTML de stress gerado em {out_report / 'index.html'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Orquestra testes JMeter da Parte D no UniCode.")
    parser.add_argument(
        "--mode",
        choices=("smoke", "carga", "stress", "all"),
        default="all",
    )
    parser.add_argument("--max-stress-users", type=int, default=800)
    parser.add_argument("--keep-api", action="store_true")
    args = parser.parse_args()

    if not JMETER_BAT.is_file():
        raise FileNotFoundError(f"JMeter não encontrado em {JMETER_BAT}")

    write_jmeter_assets(REPO_ROOT, max_stress_users=args.max_stress_users)
    ensure_postgres_and_seed()
    api_mode, host_proc = start_api_docker_or_host()
    collect_environment_info(api_mode)

    try:
        if args.mode in ("smoke", "all"):
            run_smoke_test()
        if args.mode in ("carga", "all"):
            run_carga_test()
        if args.mode in ("stress", "all"):
            run_stress_test(max_stress_users=args.max_stress_users)
        build_metrics_bundle(REPO_ROOT, max_stress_users=args.max_stress_users)
    finally:
        if not args.keep_api:
            stop_api(api_mode, host_proc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
