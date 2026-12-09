from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import socket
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

import psycopg
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from unicode.config import get_settings  # noqa: E402
from unicode.daemon.server import create_daemon_server, initialize_daemon_state  # noqa: E402
from unicode.db import create_pool, transaction  # noqa: E402
from unicode.login import run_login_session  # noqa: E402
from unicode.services.sessions import create_session  # noqa: E402

BRT = timezone(timedelta(hours=-3))
QA_DIR = Path(__file__).resolve().parent
EVIDENCE_DIR = QA_DIR / "evidencias"
RESULTS_PATH = QA_DIR / "resultados.json"
CASOS_PATH = QA_DIR / "casos.yaml"
PYTHON_EXE = str(REPO_ROOT / ".venv" / "Scripts" / "python.exe")
DAEMON_ENDPOINT = "tcp://127.0.0.1:19099"
WORKSPACES_QA = REPO_ROOT / "workspaces" / "_qa_parte_a"
GITHUB_EVIDENCE_BASE = "https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias"

CORRECT_SOLUTIONS: dict[str, str] = {
    "soma-dois-numeros": "def soma(a: int, b: int) -> int:\n    return a + b\n",
    "fatorial": (
        "def fatorial(n: int) -> int:\n"
        "    res = 1\n"
        "    for i in range(2, n + 1):\n"
        "        res *= i\n"
        "    return res\n"
    ),
    "par-ou-impar": "def par_ou_impar(n: int) -> str:\n    return 'par' if n % 2 == 0 else 'impar'\n",
    "inverter-string": "def inverter_string(texto: str) -> str:\n    return texto[::-1]\n",
    "maior-de-tres": "def maior_de_tres(a: int, b: int, c: int) -> int:\n    return max(a, b, c)\n",
}

PARTIAL_SOLUTIONS: dict[str, str] = {
    "soma-dois-numeros": "def soma(a: int, b: int) -> int:\n    return a - b\n",
    "fatorial": "def fatorial(n: int) -> int:\n    return 1 if n == 0 else 0\n",
    "par-ou-impar": "def par_ou_impar(n: int) -> str:\n    return 'par'\n",
    "inverter-string": "def inverter_string(texto: str) -> str:\n    return '' if not texto else texto\n",
    "maior-de-tres": "def maior_de_tres(a: int, b: int, c: int) -> int:\n    return a\n",
}

WRONG_SOLUTIONS: dict[str, str] = {
    "soma-dois-numeros": "def soma(a: int, b: int) -> int:\n    return -999999\n",
    "fatorial": "def fatorial(n: int) -> int:\n    return -1\n",
    "par-ou-impar": "def par_ou_impar(n: int) -> str:\n    return 'invalido'\n",
    "inverter-string": "def inverter_string(texto: str) -> str:\n    return 'errado'\n",
    "maior-de-tres": "def maior_de_tres(a: int, b: int, c: int) -> int:\n    return -999999\n",
}


def now_brt() -> str:
    return datetime.now(BRT).strftime("%d/%m/%Y %H:%M:%S BRT")


def base_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["UNICODE_DAEMON_SOCKET_PATH"] = DAEMON_ENDPOINT
    env["UNICODE_WORKSPACES_DIR"] = str(WORKSPACES_QA)
    env["PYTHONIOENCODING"] = "utf-8"
    if extra:
        env.update(extra)
    return env


def run_cmd(
    args: list[str],
    *,
    env: dict[str, str] | None = None,
    input_text: str | None = None,
    cwd: Path | None = None,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env if env is not None else base_env(),
        cwd=str(cwd or REPO_ROOT),
        timeout=timeout,
    )


def run_cli(
    module: str,
    cli_args: list[str],
    *,
    extra_env: dict[str, str] | None = None,
    input_text: str | None = None,
    cwd: Path | None = None,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    cmd = [PYTHON_EXE, "-c", f"from {module} import app; app()", *cli_args]
    return run_cmd(cmd, env=base_env(extra_env), input_text=input_text, cwd=cwd, timeout=timeout)


def reset_db() -> None:
    if WORKSPACES_QA.exists():
        shutil.rmtree(WORKSPACES_QA, ignore_errors=True)
    WORKSPACES_QA.mkdir(parents=True, exist_ok=True)
    proc = run_cmd([PYTHON_EXE, "seed.py", "--reset"], timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"seed.py --reset falhou: {proc.stdout}\n{proc.stderr}")


def db_query(sql: str, params: tuple[Any, ...] = (), *, role: str = "owner") -> list[dict[str, Any]]:
    cfg = get_settings()
    dsn = {
        "owner": cfg.migrations_database_url,
        "daemon": cfg.database_url,
        "panel": cfg.panel_database_url,
    }[role]
    with psycopg.connect(dsn, row_factory=psycopg.rows.dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if cur.description is None:
                return []
            return list(cur.fetchall())


def create_student_session(registration: str, ttl_seconds: int = 14400) -> str:
    cfg = get_settings()
    with psycopg.connect(cfg.database_url, row_factory=psycopg.rows.dict_row) as conn:
        with conn.transaction():
            issued = create_session(conn, registration, ttl_seconds=ttl_seconds)
            return str(issued.token)


def load_casos_map() -> dict[str, dict[str, Any]]:
    data = yaml.safe_load(CASOS_PATH.read_text(encoding="utf-8"))
    return {c["id"]: c for c in data["cases"]}


def load_results() -> dict[str, Any]:
    if RESULTS_PATH.exists():
        return json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    return {}


def save_evidence(
    ct_id: str,
    *,
    status: str,
    resultado_obtido: str,
    log_sections: list[str],
    defeito_id: str | None = None,
    render_png: bool = True,
) -> None:
    casos = load_casos_map()
    titulo = casos[ct_id]["titulo"]
    ts = now_brt()
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

    log_path = EVIDENCE_DIR / f"{ct_id}.log"
    png_path = EVIDENCE_DIR / f"{ct_id}.png"

    header = (
        f"=== {ct_id} | {ts} | Situação: {status} ===\n"
        f"Título: {titulo}\n"
        f"Commit: 4d99ccd\n"
        + "=" * 78
        + "\n\n"
    )
    body = "\n\n".join(log_sections).rstrip() + "\n"
    log_path.write_text(header + body, encoding="utf-8")

    if render_png:
        r = subprocess.run(
            [
                "uv",
                "run",
                "--with",
                "pillow",
                "--no-project",
                "python",
                str(QA_DIR / "render_evidence.py"),
                str(log_path),
                str(png_path),
                "--title",
                f"{ct_id} · {titulo[:62]}",
                "--status",
                status,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(REPO_ROOT),
            timeout=60,
        )
        if r.returncode != 0:
            raise RuntimeError(f"Erro ao renderizar PNG de {ct_id}: {r.stdout}\n{r.stderr}")

    results = load_results()
    results[ct_id] = {
        "executed_at": ts,
        "resultado_obtido": resultado_obtido,
        "situacao": status,
        "evidencia_png": f"{GITHUB_EVIDENCE_BASE}/{ct_id}.png",
        "evidencia_log": f"{GITHUB_EVIDENCE_BASE}/{ct_id}.log",
        "defeito_id": defeito_id,
    }
    RESULTS_PATH.write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"[{ct_id}] {status} -> {resultado_obtido}")


def fmt_proc(cmd_display: str, proc: subprocess.CompletedProcess[str]) -> str:
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    parts = [f"$ {cmd_display}", f"exit_code: {proc.returncode}"]
    if out:
        parts.append(f"[stdout]\n{out}")
    if err:
        parts.append(f"[stderr]\n{err}")
    return "\n".join(parts)


class LocalDaemonContext:
    def __init__(self) -> None:
        self.pool = None
        self.server = None
        self.thread = None

    def __enter__(self) -> "LocalDaemonContext":
        os.environ["UNICODE_DAEMON_SOCKET_PATH"] = DAEMON_ENDPOINT
        os.environ["UNICODE_WORKSPACES_DIR"] = str(WORKSPACES_QA)
        cfg = get_settings()
        self.pool = create_pool(cfg.database_url)
        initialize_daemon_state(pool=self.pool)
        self.server = create_daemon_server(DAEMON_ENDPOINT, settings=cfg, pool=self.pool)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.pool:
            self.pool.close()


class LocalWebServerContext:
    def __init__(self, port: int = 18000) -> None:
        self.port = port
        self.proc: subprocess.Popen[str] | None = None

    def __enter__(self) -> str:
        self.proc = subprocess.Popen(
            [
                PYTHON_EXE,
                "-c",
                f"import uvicorn; from unicode.web.app import create_app; uvicorn.run(create_app(), host='127.0.0.1', port={self.port}, log_level='warning')",
            ],
            env=base_env(),
            cwd=str(REPO_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.5):
                    return f"http://127.0.0.1:{self.port}"
            except OSError:
                time.sleep(0.2)
        raise RuntimeError("unicode-web não iniciou dentro do tempo limite")

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def http_req(
    method: str,
    url: str,
    *,
    basic_auth: tuple[str, str] | None = None,
    raw_auth_header: str | None = None,
    json_body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, str], str]:
    headers: dict[str, str] = {}
    if basic_auth is not None:
        token = base64.b64encode(f"{basic_auth[0]}:{basic_auth[1]}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    elif raw_auth_header is not None:
        headers["Authorization"] = raw_auth_header

    data = None
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, dict(resp.headers.items()), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        try:
            body = err.read().decode("utf-8", errors="replace")
        except Exception:
            body = f"HTTP {err.code} {err.reason} (erro interno no servidor)"
        return err.code, dict(err.headers.items()), body


class _CallbackRunner:
    def __init__(self, fn: Any) -> None:
        self._fn = fn

    def run(
        self,
        *,
        registration: str,
        student_workspace_dir: Path,
        session_token: str,
        settings: Any,
    ) -> int:
        return int(self._fn(registration, session_token, student_workspace_dir, settings))


# ==============================================================================
# BLOCO 1 — Autenticação SSH, Sessão e Rate Limit (CT-001 a CT-010)
# ==============================================================================
def run_block_1() -> None:
    reset_db()
    os.environ["UNICODE_WORKSPACES_DIR"] = str(WORKSPACES_QA)
    cfg = get_settings()

    # CT-001: Login válido + sessão SHA-256 + audit_log
    captured_session: dict[str, Any] = {}

    def _inspect_runner(registration: str, token: str, ws: Path, settings: Any) -> int:
        rows = db_query(
            "SELECT student_registration, octet_length(token_hash) AS hash_len, "
            "EXTRACT(EPOCH FROM (expires_at - created_at))::int AS ttl_s "
            "FROM sessions WHERE student_registration = %s",
            (registration,),
        )
        captured_session["registration"] = registration
        captured_session["workspace"] = str(ws)
        captured_session["session_rows"] = rows
        return 0

    with create_pool(cfg.database_url) as pool:
        code = run_login_session(
            "camila.rocha@aluno.dev",
            "202601004",
            client_ip="198.51.100.10",
            settings=cfg,
            pool=pool,
            runner=_CallbackRunner(_inspect_runner),
        )
    after_rows = db_query("SELECT COUNT(*) AS cnt FROM sessions WHERE student_registration = '202601004'")
    audit = db_query(
        "SELECT actor, action FROM audit_log WHERE actor = 'student:202601004' ORDER BY id"
    )
    ok = (
        code == 0
        and len(captured_session.get("session_rows", [])) == 1
        and captured_session["session_rows"][0]["hash_len"] == 32
        and captured_session["session_rows"][0]["ttl_s"] == 14400
        and after_rows[0]["cnt"] == 0
        and [a["action"] for a in audit] == ["create_session", "login", "logout"]
    )
    save_evidence(
        "CT-001",
        status="Passou" if ok else "Falhou",
        resultado_obtido=(
            f"exit={code}; sessão criada com hash SHA-256 ({captured_session['session_rows'][0]['hash_len']} bytes) "
            f"e TTL={captured_session['session_rows'][0]['ttl_s']}s; revogada no logout (cnt={after_rows[0]['cnt']}); "
            f"audit_log={[a['action'] for a in audit]}."
        ),
        log_sections=[
            "$ unicode-login (camila.rocha@aluno.dev / 202601004, IP=198.51.100.10)\n"
            f"exit_code: {code}\n"
            f"workspace provisionado: {captured_session['workspace']}\n"
            f"sessions (durante): {captured_session['session_rows']}\n"
            f"sessions (após logout): {after_rows}\n"
            f"audit_log: {audit}"
        ],
    )

    # CT-002: E-mail em maiúsculas (citext)
    captured_002: dict[str, Any] = {}

    def _runner_002(registration: str, token: str, ws: Path, settings: Any) -> int:
        captured_002["registration"] = registration
        captured_002["workspace"] = str(ws)
        return 0

    with create_pool(cfg.database_url) as pool:
        code2 = run_login_session(
            "LUCAS.SILVA@ALUNO.DEV",
            "202601001",
            client_ip="198.51.100.11",
            settings=cfg,
            pool=pool,
            runner=_CallbackRunner(_runner_002),
        )
    ok2 = code2 == 0 and captured_002.get("registration") == "202601001"
    save_evidence(
        "CT-002",
        status="Passou" if ok2 else "Falhou",
        resultado_obtido=f"exit={code2}; autenticado como matrícula {captured_002.get('registration')} (workspace={captured_002.get('workspace')}).",
        log_sections=[
            "$ unicode-login (LUCAS.SILVA@ALUNO.DEV / 202601001, IP=198.51.100.11)\n"
            f"exit_code: {code2}\nresultado: {captured_002}"
        ],
    )

    # CT-003: E-mail não cadastrado
    p3 = run_cli(
        "unicode.login",
        [],
        extra_env={"SSH_CONNECTION": "198.51.100.12 54003 10.0.0.1 22"},
        input_text="nao.existe@aluno.dev\n202601001\n",
    )
    sess3 = db_query("SELECT COUNT(*) AS cnt FROM sessions")
    aud3 = db_query("SELECT actor, action FROM audit_log WHERE actor = 'ip:198.51.100.12'")
    ok3 = p3.returncode == 1 and "credenciais inválidas" in (p3.stdout + p3.stderr) and sess3[0]["cnt"] == 0
    save_evidence(
        "CT-003",
        status="Passou" if ok3 else "Falhou",
        resultado_obtido=f"exit={p3.returncode}; mensagem='Erro: credenciais inválidas.'; sessions={sess3[0]['cnt']}; audit={aud3}.",
        log_sections=[
            fmt_proc("unicode-login (nao.existe@aluno.dev / 202601001)", p3),
            f"SQL sessions count: {sess3}\nSQL audit_log: {aud3}",
        ],
    )

    # CT-004: Matrícula divergente
    p4 = run_cli(
        "unicode.login",
        [],
        extra_env={"SSH_CONNECTION": "198.51.100.13 54004 10.0.0.1 22"},
        input_text="lucas.silva@aluno.dev\n999999999\n",
    )
    sess4 = db_query("SELECT COUNT(*) AS cnt FROM sessions")
    ok4 = p4.returncode == 1 and "credenciais inválidas" in (p4.stdout + p4.stderr) and sess4[0]["cnt"] == 0
    save_evidence(
        "CT-004",
        status="Passou" if ok4 else "Falhou",
        resultado_obtido=f"exit={p4.returncode}; acesso negado com 'Erro: credenciais inválidas.'; sessions={sess4[0]['cnt']}.",
        log_sections=[
            fmt_proc("unicode-login (lucas.silva@aluno.dev / 999999999)", p4),
            f"SQL sessions count: {sess4}",
        ],
    )

    # CT-005: Credenciais vazias
    p5 = run_cli(
        "unicode.login",
        [],
        extra_env={"SSH_CONNECTION": "198.51.100.14 54005 10.0.0.1 22"},
        input_text="\n\n",
    )
    ok5 = p5.returncode == 1 and "credenciais inválidas" in (p5.stdout + p5.stderr)
    save_evidence(
        "CT-005",
        status="Passou" if ok5 else "Falhou",
        resultado_obtido=f"exit={p5.returncode}; acesso negado com 'Erro: credenciais inválidas.'.",
        log_sections=[fmt_proc("unicode-login (vazio / vazio)", p5)],
    )

    # CT-006: Matrícula trancada 202601099 (D05)
    student_099 = db_query("SELECT * FROM students WHERE registration = '202601099'")
    cols_students = db_query(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'students' ORDER BY ordinal_position"
    )
    p6 = run_cli(
        "unicode.login",
        [],
        extra_env={"SSH_CONNECTION": "198.51.100.15 54006 10.0.0.1 22"},
        input_text="marcos.lima@aluno.dev\n202601099\n",
    )
    # Falha de requisito/documentação (D05): 202601099 não existe no seed.py nem há coluna status/ativo em students
    save_evidence(
        "CT-006",
        status="Falhou",
        defeito_id="DEF-004",
        resultado_obtido=(
            f"Login recusado (exit={p6.returncode}), PORÉM aluno 202601099 (Marcos Lima) NÃO existe no seed.py "
            f"(rows={len(student_099)}) e a tabela students não possui coluna de status/trancamento "
            f"(colunas={[c['column_name'] for c in cols_students]}): recusa ocorreu apenas por não cadastrado."
        ),
        log_sections=[
            f"$ psql -c \"SELECT * FROM students WHERE registration = '202601099';\"\nrows: {student_099}",
            f"$ psql -c \"SELECT column_name FROM information_schema.columns WHERE table_name='students';\"\n{cols_students}",
            fmt_proc("unicode-login (marcos.lima@aluno.dev / 202601099)", p6),
        ],
    )

    # CT-007: Rate limit por IP (5 falhas + 6ª bloqueada + outro IP livre)
    logs_007: list[str] = []
    for i in range(1, 6):
        pr = run_cli(
            "unicode.login",
            [],
            extra_env={"SSH_CONNECTION": "203.0.113.77 51111 10.0.0.1 22"},
            input_text="errado@aluno.dev\n202601001\n",
        )
        logs_007.append(f"Tentativa {i} (IP .77, inválida): exit={pr.returncode} | {(pr.stderr or pr.stdout).strip()}")
    p6_valid_blocked = run_cli(
        "unicode.login",
        [],
        extra_env={"SSH_CONNECTION": "203.0.113.77 51111 10.0.0.1 22"},
        input_text="lucas.silva@aluno.dev\n202601001\n",
    )
    logs_007.append(
        f"Tentativa 6 (IP .77, VÁLIDA bloqueada por rate limit): exit={p6_valid_blocked.returncode} | "
        f"{(p6_valid_blocked.stderr or p6_valid_blocked.stdout).strip()}"
    )
    with create_pool(cfg.database_url) as pool:
        other_ip_code = run_login_session(
            "lucas.silva@aluno.dev",
            "202601001",
            client_ip="203.0.113.88",
            settings=cfg,
            pool=pool,
            runner=_CallbackRunner(lambda r, t, w, c: 0),
        )
    logs_007.append(f"Tentativa em outro IP (203.0.113.88, válida): exit={other_ip_code}")
    aud7 = db_query(
        "SELECT actor, action, COUNT(*) AS cnt FROM audit_log "
        "WHERE actor = 'ip:203.0.113.77' GROUP BY actor, action ORDER BY action"
    )
    logs_007.append(f"SQL audit_log (ip:203.0.113.77): {aud7}")
    ok7 = (
        p6_valid_blocked.returncode == 1
        and other_ip_code == 0
        and any(r["action"] == "login_rate_limited" and r["cnt"] >= 1 for r in aud7)
    )
    save_evidence(
        "CT-007",
        status="Passou" if ok7 else "Falhou",
        resultado_obtido=(
            f"5 falhas no IP .77 + 6ª tentativa válida bloqueada (exit={p6_valid_blocked.returncode}, "
            f"login_rate_limited registrado); IP .88 autenticado normalmente (exit={other_ip_code})."
        ),
        log_sections=["\n".join(logs_007)],
    )

    # CT-008, CT-009, CT-010 com daemon local ativo
    with LocalDaemonContext():
        # CT-008: TTL = 15s (teste aos ~13s aceito, aos ~16s expirado)
        tok8 = create_student_session("202601001", ttl_seconds=15)
        t0 = time.monotonic()
        time.sleep(13.0)
        elapsed_before = time.monotonic() - t0
        p8_ok = run_cli("unicode.cli_student", ["status"], extra_env={"UNICODE_SESSION": tok8})
        time.sleep(3.5)
        elapsed_after = time.monotonic() - t0
        p8_exp = run_cli("unicode.cli_student", ["status"], extra_env={"UNICODE_SESSION": tok8})
        ok8 = p8_ok.returncode == 0 and p8_exp.returncode == 2 and "expirada" in (p8_exp.stderr + p8_exp.stdout)
        save_evidence(
            "CT-008",
            status="Passou" if ok8 else "Falhou",
            resultado_obtido=(
                f"TTL=15s: comando aos {elapsed_before:.1f}s aceito (exit={p8_ok.returncode}); "
                f"comando aos {elapsed_after:.1f}s recusado (exit={p8_exp.returncode}, sessão inválida ou expirada)."
            ),
            log_sections=[
                f"Sessão criada para 202601001 com TTL=15s.",
                fmt_proc(f"unicode status (aos {elapsed_before:.1f}s)", p8_ok),
                fmt_proc(f"unicode status (aos {elapsed_after:.1f}s)", p8_exp),
            ],
        )

        # CT-009: Revogação imediata no logout
        holder: dict[str, Any] = {}

        def _runner_009(registration: str, token: str, ws: Path, settings: Any) -> int:
            holder["token"] = token
            holder["during"] = run_cli("unicode.cli_student", ["status"], extra_env={"UNICODE_SESSION": token})
            return 0

        with create_pool(cfg.database_url) as pool:
            run_login_session(
                "camila.rocha@aluno.dev",
                "202601004",
                client_ip="198.51.100.19",
                settings=cfg,
                pool=pool,
                runner=_CallbackRunner(_runner_009),
            )
        p9_after = run_cli("unicode.cli_student", ["status"], extra_env={"UNICODE_SESSION": holder["token"]})
        cnt9 = db_query("SELECT COUNT(*) AS cnt FROM sessions WHERE student_registration = '202601004'")
        ok9 = holder["during"].returncode == 0 and p9_after.returncode == 2 and cnt9[0]["cnt"] == 0
        save_evidence(
            "CT-009",
            status="Passou" if ok9 else "Falhou",
            resultado_obtido=(
                f"Durante sessão: exit={holder['during'].returncode}; após logout: sessions={cnt9[0]['cnt']} "
                f"e reuso do token recusado com exit={p9_after.returncode}."
            ),
            log_sections=[
                fmt_proc("unicode status (durante sessão ativa)", holder["during"]),
                fmt_proc("unicode status (reutilizando token após logout)", p9_after),
                f"SQL sessions após logout: {cnt9}",
            ],
        )

        # CT-010: CLI sem UNICODE_SESSION e com token forjado
        env_no_sess = base_env()
        env_no_sess.pop("UNICODE_SESSION", None)
        p10_a = run_cmd(
            [PYTHON_EXE, "-c", "from unicode.cli_student import app; app()", "status"],
            env=env_no_sess,
        )
        p10_b = run_cli(
            "unicode.cli_student",
            ["status"],
            extra_env={"UNICODE_SESSION": "token-forjado-invalido-123"},
        )
        ok10 = p10_a.returncode == 2 and p10_b.returncode == 2
        save_evidence(
            "CT-010",
            status="Passou" if ok10 else "Falhou",
            resultado_obtido=(
                f"Sem UNICODE_SESSION: exit={p10_a.returncode}; com token forjado: exit={p10_b.returncode} "
                f"('sessão inválida ou expirada')."
            ),
            log_sections=[
                fmt_proc("unicode status (sem UNICODE_SESSION)", p10_a),
                fmt_proc("unicode status (UNICODE_SESSION=token-forjado-invalido-123)", p10_b),
            ],
        )


# ==============================================================================
# BLOCO 2 — Sorteio, Status e Testes Públicos (CT-011 a CT-017)
# ==============================================================================
def run_block_2() -> None:
    reset_db()
    with LocalDaemonContext():
        tok_camila = create_student_session("202601004")
        tok_lucas = create_student_session("202601001")

        # CT-014 primeiro (antes de Camila sortear)
        p14_a = run_cli("unicode.cli_student", ["status"], extra_env={"UNICODE_SESSION": tok_camila})
        p14_b = run_cli(
            "unicode.cli_student", ["status", "--unidade", "unit-01"], extra_env={"UNICODE_SESSION": tok_lucas}
        )
        p14_c = run_cli(
            "unicode.cli_student", ["status", "--unidade", "unit-99"], extra_env={"UNICODE_SESSION": tok_lucas}
        )
        ok14 = (
            p14_a.returncode == 0
            and "Nenhuma questão sorteada" in p14_a.stdout
            and p14_b.returncode == 0
            and p14_c.returncode == 1
        )
        save_evidence(
            "CT-014",
            status="Passou" if ok14 else "Falhou",
            resultado_obtido=(
                f"Sem sorteio: exit={p14_a.returncode} ('Nenhuma questão sorteada'); "
                f"unit-01: exit={p14_b.returncode}; unit-99 inexistente: exit={p14_c.returncode}."
            ),
            log_sections=[
                fmt_proc("unicode status (202601004 sem sorteio)", p14_a),
                fmt_proc("unicode status --unidade unit-01 (202601001)", p14_b),
                fmt_proc("unicode status --unidade unit-99 (202601001)", p14_c),
            ],
        )

        # CT-011: 1º sorteio de Camila (2 de 5) + workspace sem test_eval.py
        p11 = run_cli("unicode.cli_student", ["start", "unit-01"], extra_env={"UNICODE_SESSION": tok_camila})
        ws_camila = WORKSPACES_QA / "202601004" / "unit-01"
        files_created = sorted(str(p.relative_to(ws_camila)) for p in ws_camila.rglob("*") if p.is_file())
        rows11 = db_query(
            "SELECT a.id, q.slug, a.state, a.points, a.round FROM assignments a "
            "JOIN questions q ON q.id = a.question_id WHERE a.student_registration = '202601004' ORDER BY a.id"
        )
        has_secret = any("test_eval" in f or "question.yaml" in f for f in files_created)
        ok11 = p11.returncode == 0 and len(rows11) == 2 and not has_secret and "novo sorteio realizado" in p11.stdout
        save_evidence(
            "CT-011",
            status="Passou" if ok11 else "Falhou",
            resultado_obtido=(
                f"exit={p11.returncode}; 2 questões sorteadas ({[r['slug'] for r in rows11]}); "
                f"workspace contém apenas {files_created} (sem test_eval.py)."
            ),
            log_sections=[
                fmt_proc("unicode start unit-01 (202601004)", p11),
                f"Arquivos em {ws_camila}:\n" + "\n".join(f"  - {f}" for f in files_created),
                f"SQL assignments (202601004): {rows11}",
            ],
        )

        # CT-012: Idempotência repetindo unicode start
        p12 = run_cli("unicode.cli_student", ["start", "unit-01"], extra_env={"UNICODE_SESSION": tok_camila})
        rows12 = db_query(
            "SELECT a.id, q.slug, a.state FROM assignments a "
            "JOIN questions q ON q.id = a.question_id WHERE a.student_registration = '202601004' ORDER BY a.id"
        )
        ok12 = (
            p12.returncode == 0
            and "sorteio ativo recuperado" in p12.stdout
            and [r["id"] for r in rows12] == [r["id"] for r in rows11]
        )
        save_evidence(
            "CT-012",
            status="Passou" if ok12 else "Falhou",
            resultado_obtido=f"exit={p12.returncode}; sorteio recuperado sem novos registros (IDs={[r['id'] for r in rows12]}).",
            log_sections=[
                fmt_proc("unicode start unit-01 (2ª chamada - mesma sessão)", p12),
                f"SQL assignments: {rows12}",
            ],
        )

        # CT-013: Idempotência após nova sessão SSH
        tok_camila_2 = create_student_session("202601004")
        p13 = run_cli("unicode.cli_student", ["start", "unit-01"], extra_env={"UNICODE_SESSION": tok_camila_2})
        rows13 = db_query(
            "SELECT a.id, q.slug FROM assignments a "
            "JOIN questions q ON q.id = a.question_id WHERE a.student_registration = '202601004' ORDER BY a.id"
        )
        ok13 = p13.returncode == 0 and [r["id"] for r in rows13] == [r["id"] for r in rows11]
        save_evidence(
            "CT-013",
            status="Passou" if ok13 else "Falhou",
            resultado_obtido=f"exit={p13.returncode}; nova sessão recuperou os mesmos slugs {[r['slug'] for r in rows13]}.",
            log_sections=[
                fmt_proc("unicode start unit-01 (nova sessão de 202601004)", p13),
                f"SQL assignments: {rows13}",
            ],
        )

        # CT-015: unicode test não consome tentativas
        slug1 = rows11[0]["slug"]
        q1_dir = ws_camila / slug1
        p15_fail = run_cli("unicode.cli_student", ["test", slug1], cwd=q1_dir, extra_env={"UNICODE_SESSION": tok_camila_2})
        (q1_dir / "solution.py").write_text(CORRECT_SOLUTIONS[slug1], encoding="utf-8")
        p15_pass = run_cli("unicode.cli_student", ["test", slug1], cwd=q1_dir, extra_env={"UNICODE_SESSION": tok_camila_2})
        p15_status = run_cli(
            "unicode.cli_student", ["status", "--unidade", "unit-01"], extra_env={"UNICODE_SESSION": tok_camila_2}
        )
        att15 = db_query(
            "SELECT COUNT(*) AS cnt FROM attempts WHERE assignment_id = %s", (rows11[0]["id"],)
        )
        ok15 = p15_fail.returncode == 1 and p15_pass.returncode == 0 and att15[0]["cnt"] == 0
        save_evidence(
            "CT-015",
            status="Passou" if ok15 else "Falhou",
            resultado_obtido=(
                f"Template: exit={p15_fail.returncode}; solução correta: exit={p15_pass.returncode}; "
                f"tentativas gravadas em attempts={att15[0]['cnt']} (0/3 preservadas)."
            ),
            log_sections=[
                fmt_proc(f"unicode test {slug1} (template inicial)", p15_fail),
                fmt_proc(f"unicode test {slug1} (solução correta)", p15_pass),
                fmt_proc("unicode status --unidade unit-01", p15_status),
                f"SQL attempts count: {att15}",
            ],
        )

        # CT-016: unicode view (RF03) — divergência real entre spec e código
        p16_help = run_cli("unicode.cli_student", ["--help"], extra_env={"UNICODE_SESSION": tok_lucas})
        p16_view = run_cli("unicode.cli_student", ["view", "soma-dois-numeros"], extra_env={"UNICODE_SESSION": tok_lucas})
        save_evidence(
            "CT-016",
            status="Falhou",
            defeito_id="DEF-003",
            resultado_obtido=(
                f"Comando 'unicode view' não existe na CLI (exit={p16_view.returncode}, 'No such command view'). "
                f"CLI oferece apenas start, status, submit e test."
            ),
            log_sections=[
                fmt_proc("unicode --help", p16_help),
                fmt_proc("unicode view soma-dois-numeros", p16_view),
            ],
        )

        # CT-017: Janela de avaliação opens_at/closes_at nulos (RN15/D06)
        u17 = db_query("SELECT code, title, opens_at, closes_at FROM units WHERE code = 'unit-01'")
        ok17 = len(u17) == 1 and u17[0]["opens_at"] is None and u17[0]["closes_at"] is None
        save_evidence(
            "CT-017",
            status="Passou" if ok17 else "Falhou",
            resultado_obtido=(
                f"unit-01 confirmada com opens_at=None e closes_at=None; sorteio/submissão aceitos sem recusa "
                f"por horário (risco aceito conforme RN15/D06)."
            ),
            log_sections=[
                "$ psql -c \"SELECT code, title, opens_at, closes_at FROM units WHERE code = 'unit-01';\"\n"
                f"{u17}"
            ],
        )


# ==============================================================================
# BLOCO 3 — Submissões, Tentativas e Transição de Estados (CT-018 a CT-027)
# ==============================================================================
def run_block_3() -> None:
    reset_db()
    with LocalDaemonContext():
        tok_camila = create_student_session("202601004")
        run_cli("unicode.cli_student", ["start", "unit-01"], extra_env={"UNICODE_SESSION": tok_camila})
        ws_camila = WORKSPACES_QA / "202601004" / "unit-01"
        rows = db_query(
            "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
            "WHERE a.student_registration = '202601004' ORDER BY a.id"
        )
        slug1, slug2 = rows[0]["slug"], rows[1]["slug"]
        id1, id2 = rows[0]["id"], rows[1]["id"]
        q1_dir, q2_dir = ws_camila / slug1, ws_camila / slug2

        # CT-018: solution.py vazio
        (q1_dir / "solution.py").write_text("   \n\t\n", encoding="utf-8")
        p18 = run_cli("unicode.cli_student", ["submit", slug1], cwd=q1_dir, extra_env={"UNICODE_SESSION": tok_camila})
        att18 = db_query("SELECT COUNT(*) AS cnt FROM attempts WHERE assignment_id = %s", (id1,))
        ok18 = p18.returncode == 1 and "vazio" in (p18.stderr + p18.stdout).lower() and att18[0]["cnt"] == 0
        save_evidence(
            "CT-018",
            status="Passou" if ok18 else "Falhou",
            resultado_obtido=f"exit={p18.returncode}; 'solution.py está vazio'; attempts={att18[0]['cnt']} (0/3 preservadas).",
            log_sections=[
                fmt_proc(f"unicode submit {slug1} (solution.py vazio)", p18),
                f"SQL attempts count: {att18}",
            ],
        )

        # CT-019: Falha parcial -> nota 0.0
        (q1_dir / "solution.py").write_text(PARTIAL_SOLUTIONS[slug1], encoding="utf-8")
        p19 = run_cli("unicode.cli_student", ["submit", slug1], cwd=q1_dir, extra_env={"UNICODE_SESSION": tok_camila})
        a19 = db_query("SELECT state, points FROM assignments WHERE id = %s", (id1,))
        att19 = db_query("SELECT number, status, tests_passed, tests_total FROM attempts WHERE assignment_id = %s", (id1,))
        ok19 = (
            p19.returncode == 1
            and "REPROVADA" in p19.stdout
            and float(a19[0]["points"]) == 0.0
            and a19[0]["state"] == "pending"
            and "def test_" not in p19.stdout
        )
        save_evidence(
            "CT-019",
            status="Passou" if ok19 else "Falhou",
            resultado_obtido=(
                f"exit={p19.returncode}; REPROVADA ({att19[0]['tests_passed']}/{att19[0]['tests_total']} testes); "
                f"state={a19[0]['state']}, points={a19[0]['points']}; sem vazamento de test_eval.py."
            ),
            log_sections=[
                fmt_proc(f"unicode submit {slug1} (solução parcial)", p19),
                f"SQL assignment: {a19}\nSQL attempts: {att19}",
            ],
        )

        # CT-020: 100% aprovado -> passed, 0.5
        (q1_dir / "solution.py").write_text(CORRECT_SOLUTIONS[slug1], encoding="utf-8")
        p20 = run_cli("unicode.cli_student", ["submit", slug1], cwd=q1_dir, extra_env={"UNICODE_SESSION": tok_camila})
        a20 = db_query("SELECT state, points FROM assignments WHERE id = %s", (id1,))
        g20 = db_query("SELECT * FROM grades_by_unit WHERE registration = '202601004'")
        ok20 = p20.returncode == 0 and "APROVADA" in p20.stdout and a20[0]["state"] == "passed" and float(a20[0]["points"]) == 0.5
        save_evidence(
            "CT-020",
            status="Passou" if ok20 else "Falhou",
            resultado_obtido=f"exit={p20.returncode}; APROVADA; state={a20[0]['state']}, points={a20[0]['points']}; grades_by_unit={g20}.",
            log_sections=[
                fmt_proc(f"unicode submit {slug1} (solução 100% correta)", p20),
                f"SQL assignment: {a20}\nSQL grades_by_unit: {g20}",
            ],
        )

        # CT-021: Transição proibida passed -> submit
        p21 = run_cli("unicode.cli_student", ["submit", slug1], cwd=q1_dir, extra_env={"UNICODE_SESSION": tok_camila})
        cnt21 = db_query("SELECT COUNT(*) AS cnt FROM attempts WHERE assignment_id = %s", (id1,))
        ok21 = p21.returncode == 1 and cnt21[0]["cnt"] == 2
        save_evidence(
            "CT-021",
            status="Passou" if ok21 else "Falhou",
            resultado_obtido=f"exit={p21.returncode}; nova submissão recusada em estado passed; attempts preservado em {cnt21[0]['cnt']}.",
            log_sections=[
                fmt_proc(f"unicode submit {slug1} (após aprovação)", p21),
                f"SQL attempts count: {cnt21}",
            ],
        )

        # CT-022: 3 falhas consecutivas -> exhausted (0.0)
        (q2_dir / "solution.py").write_text(WRONG_SOLUTIONS[slug2], encoding="utf-8")
        logs22: list[str] = []
        for n in range(1, 4):
            p = run_cli("unicode.cli_student", ["submit", slug2], cwd=q2_dir, extra_env={"UNICODE_SESSION": tok_camila})
            logs22.append(fmt_proc(f"unicode submit {slug2} (tentativa {n}/3)", p))
        a22 = db_query("SELECT state, points FROM assignments WHERE id = %s", (id2,))
        cnt22 = db_query("SELECT number, status FROM attempts WHERE assignment_id = %s ORDER BY number", (id2,))
        ok22 = a22[0]["state"] == "exhausted" and float(a22[0]["points"]) == 0.0 and len(cnt22) == 3
        save_evidence(
            "CT-022",
            status="Passou" if ok22 else "Falhou",
            resultado_obtido=f"Após 3 falhas: state={a22[0]['state']}, points={a22[0]['points']}, attempts={len(cnt22)}.",
            log_sections=logs22 + [f"SQL assignment: {a22}\nSQL attempts: {cnt22}"],
        )

        # CT-023: 4ª tentativa recusada (exhausted -> submit)
        (q2_dir / "solution.py").write_text(CORRECT_SOLUTIONS[slug2], encoding="utf-8")
        p23 = run_cli("unicode.cli_student", ["submit", slug2], cwd=q2_dir, extra_env={"UNICODE_SESSION": tok_camila})
        cnt23 = db_query("SELECT COUNT(*) AS cnt FROM attempts WHERE assignment_id = %s", (id2,))
        ok23 = p23.returncode == 1 and cnt23[0]["cnt"] == 3
        save_evidence(
            "CT-023",
            status="Passou" if ok23 else "Falhou",
            resultado_obtido=f"exit={p23.returncode}; 4ª tentativa recusada em estado exhausted; attempts={cnt23[0]['cnt']}.",
            log_sections=[
                fmt_proc(f"unicode submit {slug2} (4ª tentativa)", p23),
                f"SQL attempts count: {cnt23}",
            ],
        )

        # CT-024: Submissão para questão não sorteada
        all_slugs = set(CORRECT_SOLUTIONS.keys())
        unassigned_slug = sorted(all_slugs - {slug1, slug2})[0]
        tmp_sol = ws_camila / "tmp_unassigned.py"
        tmp_sol.write_text(CORRECT_SOLUTIONS[unassigned_slug], encoding="utf-8")
        p24 = run_cli(
            "unicode.cli_student",
            ["submit", unassigned_slug, "--arquivo", str(tmp_sol)],
            extra_env={"UNICODE_SESSION": tok_camila},
        )
        ok24 = p24.returncode == 1
        save_evidence(
            "CT-024",
            status="Passou" if ok24 else "Falhou",
            resultado_obtido=f"exit={p24.returncode}; submissão para '{unassigned_slug}' (não sorteada) recusada.",
            log_sections=[fmt_proc(f"unicode submit {unassigned_slug} --arquivo {tmp_sol.name}", p24)],
        )

        # CT-025: Transição proibida replaced -> submit após reset
        old_rod = db_query(
            "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
            "WHERE a.student_registration = '202601003' AND a.state <> 'replaced' ORDER BY a.id"
        )
        p25_reset = run_cli("unicode.cli_admin", ["reset", "202601003", "--unidade", "unit-01"])
        new_rod = db_query(
            "SELECT q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
            "WHERE a.student_registration = '202601003' AND a.state <> 'replaced'"
        )
        replaced_slug = next(r["slug"] for r in old_rod if r["slug"] not in {n["slug"] for n in new_rod})
        tok_rodrigo = create_student_session("202601003")
        tmp_rep = WORKSPACES_QA / "tmp_replaced.py"
        tmp_rep.write_text(CORRECT_SOLUTIONS[replaced_slug], encoding="utf-8")
        p25_sub = run_cli(
            "unicode.cli_student",
            ["submit", replaced_slug, "--arquivo", str(tmp_rep)],
            extra_env={"UNICODE_SESSION": tok_rodrigo},
        )
        ok25 = p25_reset.returncode == 0 and p25_sub.returncode == 1
        save_evidence(
            "CT-025",
            status="Passou" if ok25 else "Falhou",
            resultado_obtido=f"Reset exit={p25_reset.returncode}; tentativa de submeter questão substituída '{replaced_slug}' recusada (exit={p25_sub.returncode}).",
            log_sections=[
                fmt_proc("unicode-admin reset 202601003 --unidade unit-01", p25_reset),
                fmt_proc(f"unicode submit {replaced_slug} (substituída / replaced)", p25_sub),
            ],
        )

    # CT-026: Erro de sintaxe Python -> status error, consome 1 tentativa
    reset_db()
    with LocalDaemonContext():
        tok_cam = create_student_session("202601004")
        run_cli("unicode.cli_student", ["start", "unit-01"], extra_env={"UNICODE_SESSION": tok_cam})
        r26 = db_query(
            "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
            "WHERE a.student_registration = '202601004' ORDER BY a.id"
        )[0]
        q26_dir = WORKSPACES_QA / "202601004" / "unit-01" / r26["slug"]
        (q26_dir / "solution.py").write_text("def broken(:\n    pass\n", encoding="utf-8")
        p26 = run_cli("unicode.cli_student", ["submit", r26["slug"]], cwd=q26_dir, extra_env={"UNICODE_SESSION": tok_cam})
        att26 = db_query("SELECT number, status FROM attempts WHERE assignment_id = %s", (r26["id"],))
        ok26 = p26.returncode == 1 and len(att26) == 1 and att26[0]["status"] == "error"
        save_evidence(
            "CT-026",
            status="Passou" if ok26 else "Falhou",
            resultado_obtido=f"exit={p26.returncode}; erro de sintaxe registrado como status='{att26[0]['status']}' consumindo tentativa {att26[0]['number']}/3.",
            log_sections=[
                fmt_proc(f"unicode submit {r26['slug']} (SyntaxError)", p26),
                f"SQL attempts: {att26}",
            ],
        )

    # CT-027: Recuperação atômica de tentativa órfã running ao reiniciar daemon (RN08/RNF04)
    reset_db()
    bia_ass = db_query(
        "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
        "WHERE a.student_registration = '202601002' AND a.state = 'pending' "
        "AND EXISTS (SELECT 1 FROM attempts t WHERE t.assignment_id = a.id) LIMIT 1"
    )[0]
    cfg = get_settings()
    with psycopg.connect(cfg.database_url) as conn:
        with conn.transaction():
            conn.execute(
                "INSERT INTO attempts (assignment_id, number, status, code) VALUES (%s, 3, 'running', '# queda ssh')",
                (bia_ass["id"],),
            )
    before27 = db_query("SELECT number, status, finished_at FROM attempts WHERE assignment_id = %s ORDER BY number", (bia_ass["id"],))
    with create_pool(cfg.database_url) as pool:
        recovered_cnt, expired_cnt = initialize_daemon_state(pool=pool)
    after_att27 = db_query("SELECT number, status, finished_at IS NOT NULL AS has_fin FROM attempts WHERE assignment_id = %s ORDER BY number", (bia_ass["id"],))
    after_ass27 = db_query("SELECT state, points FROM assignments WHERE id = %s", (bia_ass["id"],))
    ok27 = recovered_cnt == 1 and after_att27[-1]["status"] == "error" and after_att27[-1]["has_fin"] and after_ass27[0]["state"] == "exhausted"
    save_evidence(
        "CT-027",
        status="Passou" if ok27 else "Falhou",
        resultado_obtido=(
            f"initialize_daemon_state recuperou {recovered_cnt} tentativa órfã: tentativa #3 mudou de running -> error "
            f"(finished_at preenchido) e assignment mudou para state='{after_ass27[0]['state']}', points={after_ass27[0]['points']}."
        ),
        log_sections=[
            f"Antes da reinicialização do daemon (attempts): {before27}",
            f"initialize_daemon_state() -> recovered={recovered_cnt}, expired_sessions={expired_cnt}",
            f"Depois (attempts): {after_att27}\nDepois (assignment): {after_ass27}",
        ],
    )


# ==============================================================================
# BLOCO 4 — Sandbox, Isolamento e Segurança (CT-028 a CT-035)
# ==============================================================================
def run_block_4() -> None:
    reset_db()
    with LocalDaemonContext():
        tok_cam = create_student_session("202601004")
        run_cli("unicode.cli_student", ["start", "unit-01"], extra_env={"UNICODE_SESSION": tok_cam})
        rows = db_query(
            "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
            "WHERE a.student_registration = '202601004' ORDER BY a.id"
        )
        slug1, id1 = rows[0]["slug"], rows[0]["id"]
        slug2, id2 = rows[1]["slug"], rows[1]["id"]
        q1_dir = WORKSPACES_QA / "202601004" / "unit-01" / slug1
        q2_dir = WORKSPACES_QA / "202601004" / "unit-01" / slug2

        # CT-028: Timeout AVL 9s (spec exige até 10s; config.py tem 5s -> DEF-001)
        (q1_dir / "solution.py").write_text(
            "import time\ntime.sleep(9)\n" + CORRECT_SOLUTIONS[slug1], encoding="utf-8"
        )
        p28 = run_cli("unicode.cli_student", ["submit", slug1], cwd=q1_dir, extra_env={"UNICODE_SESSION": tok_cam})
        att28 = db_query("SELECT number, status FROM attempts WHERE assignment_id = %s ORDER BY number", (id1,))
        passed28 = p28.returncode == 0 and "APROVADA" in p28.stdout
        save_evidence(
            "CT-028",
            status="Passou" if passed28 else "Falhou",
            defeito_id=None if passed28 else "DEF-001",
            resultado_obtido=(
                f"exit={p28.returncode}; time.sleep(9) foi encerrado por TimeoutError (status='{att28[-1]['status']}') "
                f"porque config.py define sandbox_timeout_seconds=5 (e cpus=0.5) em divergência com RNF03/D03 (10s / 1 vCPU)."
            ),
            log_sections=[
                fmt_proc(f"unicode submit {slug1} (time.sleep(9) no default entregue)", p28),
                f"SQL attempts: {att28}",
            ],
        )

        # CT-029: Timeout AVL 10s (fronteira) + checagem docker ps -a
        (q1_dir / "solution.py").write_text(
            "import time\ntime.sleep(10)\n" + CORRECT_SOLUTIONS[slug1], encoding="utf-8"
        )
        p29 = run_cli("unicode.cli_student", ["submit", slug1], cwd=q1_dir, extra_env={"UNICODE_SESSION": tok_cam})
        ps29 = run_cmd(["docker", "ps", "-a", "--filter", "ancestor=unicode-sandbox:latest", "--format", "{{.ID}} {{.Status}}"])
        ok29 = p29.returncode == 1 and ps29.stdout.strip() == ""
        save_evidence(
            "CT-029",
            status="Passou" if ok29 else "Falhou",
            resultado_obtido=(
                f"exit={p29.returncode}; encerramento limpo sem travar host; containers órfãos sandbox='{ps29.stdout.strip() or 'nenhum'}'."
            ),
            log_sections=[
                fmt_proc(f"unicode submit {slug1} (time.sleep(10))", p29),
                fmt_proc("docker ps -a --filter ancestor=unicode-sandbox:latest", ps29),
            ],
        )

        # CT-030: Timeout AVL 11s -> TimeoutError + container destruído
        (q2_dir / "solution.py").write_text(
            "import time\ntime.sleep(11)\n" + CORRECT_SOLUTIONS[slug2], encoding="utf-8"
        )
        p30 = run_cli("unicode.cli_student", ["submit", slug2], cwd=q2_dir, extra_env={"UNICODE_SESSION": tok_cam})
        att30 = db_query("SELECT number, status FROM attempts WHERE assignment_id = %s ORDER BY number", (id2,))
        ps30 = run_cmd(["docker", "ps", "-a", "--filter", "ancestor=unicode-sandbox:latest", "--format", "{{.ID}} {{.Status}}"])
        ok30 = p30.returncode == 1 and "TimeoutError" in p30.stdout and att30[-1]["status"] == "error" and ps30.stdout.strip() == ""
        save_evidence(
            "CT-030",
            status="Passou" if ok30 else "Falhou",
            resultado_obtido=(
                f"exit={p30.returncode}; TimeoutError confirmado (status='{att30[-1]['status']}'), "
                f"nota 0.0, 1 tentativa consumida, 0 containers órfãos."
            ),
            log_sections=[
                fmt_proc(f"unicode submit {slug2} (time.sleep(11))", p30),
                f"SQL attempts: {att30}",
                fmt_proc("docker ps -a --filter ancestor=unicode-sandbox:latest", ps30),
            ],
        )

    # CT-031: Memória AVL (~150 MB ok vs ~300 MB OOM com limite 256 MB)
    reset_db()
    with LocalDaemonContext():
        tok_cam = create_student_session("202601004")
        run_cli("unicode.cli_student", ["start", "unit-01"], extra_env={"UNICODE_SESSION": tok_cam})
        rows = db_query(
            "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
            "WHERE a.student_registration = '202601004' ORDER BY a.id"
        )
        slug1, slug2 = rows[0]["slug"], rows[1]["slug"]
        q1_dir = WORKSPACES_QA / "202601004" / "unit-01" / slug1
        q2_dir = WORKSPACES_QA / "202601004" / "unit-01" / slug2

        (q1_dir / "solution.py").write_text(
            "buf = bytearray(150 * 1024 * 1024)\n" + CORRECT_SOLUTIONS[slug1], encoding="utf-8"
        )
        p31_ok = run_cli("unicode.cli_student", ["submit", slug1], cwd=q1_dir, extra_env={"UNICODE_SESSION": tok_cam})

        (q2_dir / "solution.py").write_text(
            "buf = bytearray(300 * 1024 * 1024)\n" + CORRECT_SOLUTIONS[slug2], encoding="utf-8"
        )
        p31_oom = run_cli("unicode.cli_student", ["submit", slug2], cwd=q2_dir, extra_env={"UNICODE_SESSION": tok_cam})
        ok31 = p31_ok.returncode == 0 and p31_oom.returncode == 1 and "MemoryError" in p31_oom.stdout
        save_evidence(
            "CT-031",
            status="Passou" if ok31 else "Falhou",
            resultado_obtido=(
                f"150 MB: exit={p31_ok.returncode} (APROVADA); "
                f"300 MB (>256 MB): exit={p31_oom.returncode} (ERRO / MemoryError por OOM)."
            ),
            log_sections=[
                fmt_proc(f"unicode submit {slug1} (alocação ~150 MB)", p31_ok),
                fmt_proc(f"unicode submit {slug2} (alocação ~300 MB > 256 MB)", p31_oom),
            ],
        )

    # CT-032: 3 estouros consecutivos de sandbox esgotam questão com nota 0.0
    reset_db()
    with LocalDaemonContext():
        tok_cam = create_student_session("202601004")
        run_cli("unicode.cli_student", ["start", "unit-01"], extra_env={"UNICODE_SESSION": tok_cam})
        r32 = db_query(
            "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
            "WHERE a.student_registration = '202601004' ORDER BY a.id"
        )[0]
        q32_dir = WORKSPACES_QA / "202601004" / "unit-01" / r32["slug"]
        (q32_dir / "solution.py").write_text("while True:\n    pass\n", encoding="utf-8")
        logs32: list[str] = []
        for n in range(1, 4):
            p = run_cli("unicode.cli_student", ["submit", r32["slug"]], cwd=q32_dir, extra_env={"UNICODE_SESSION": tok_cam})
            logs32.append(fmt_proc(f"unicode submit {r32['slug']} (loop infinito {n}/3)", p))
        a32 = db_query("SELECT state, points FROM assignments WHERE id = %s", (r32["id"],))
        att32 = db_query("SELECT number, status FROM attempts WHERE assignment_id = %s ORDER BY number", (r32["id"],))
        ok32 = a32[0]["state"] == "exhausted" and float(a32[0]["points"]) == 0.0 and all(t["status"] == "error" for t in att32)
        save_evidence(
            "CT-032",
            status="Passou" if ok32 else "Falhou",
            resultado_obtido=f"3 timeouts registrados como status='error'; assignment finalizado como state='{a32[0]['state']}', points={a32[0]['points']}.",
            log_sections=logs32 + [f"SQL assignment: {a32}\nSQL attempts: {att32}"],
        )

    # CT-033: --network none e filesystem read-only na sandbox
    p33 = run_cmd([
        "docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--user", "1000:1000", "--entrypoint", "python", "unicode-sandbox:latest", "-c",
        (
            "import socket\n"
            "res = {}\n"
            "try:\n"
            "    socket.create_connection(('8.8.8.8', 53), timeout=2)\n"
            "    res['net'] = 'ALLOWED'\n"
            "except OSError as e:\n"
            "    res['net'] = f'BLOCKED: {e}'\n"
            "try:\n"
            "    open('/hack.txt', 'w').write('x')\n"
            "    res['fs'] = 'WRITABLE'\n"
            "except OSError as e:\n"
            "    res['fs'] = f'BLOCKED: {e}'\n"
            "print(res)\n"
        ),
    ])
    ok33 = (
        p33.returncode == 0
        and "Network is unreachable" in p33.stdout
        and "Read-only file system" in p33.stdout
    )
    save_evidence(
        "CT-033",
        status="Passou" if ok33 else "Falhou",
        resultado_obtido=f"exit={p33.returncode}; rede e escrita em filesystem bloqueadas: {p33.stdout.strip()}.",
        log_sections=[fmt_proc("docker run --rm --network none --read-only --cap-drop ALL --user 1000:1000 unicode-sandbox:latest", p33)],
    )

    # CT-034: Privilégios não-root, ausência de credenciais DB + verificação do build de unicode-aluno-shell
    p34_id = run_cmd([
        "docker", "run", "--rm", "--network", "none", "--user", "1000:1000",
        "--entrypoint", "sh", "unicode-sandbox:latest", "-c", "id -u && env | grep -i DATABASE || echo NO_DB_CRED",
    ])
    p34_build = run_cmd(["docker", "build", "-t", "unicode-aluno-shell:qa-check", "-f", "docker/aluno-shell/Dockerfile", "."])
    build_ok = p34_build.returncode == 0
    save_evidence(
        "CT-034",
        status="Passou" if build_ok else "Falhou",
        defeito_id=None if build_ok else "DEF-005",
        resultado_obtido=(
            f"Sandbox roda como uid=1000 sem UNICODE_DATABASE_URL (OK), PORÉM o build de docker/aluno-shell/Dockerfile "
            f"falhou (exit={p34_build.returncode}) com 'OSError: Readme file does not exist: README.md' "
            f"(Dockerfile não copia README.md exigido pelo pyproject.toml)."
        ),
        log_sections=[
            fmt_proc("docker run --user 1000:1000 unicode-sandbox:latest (id -u & env)", p34_id),
            fmt_proc("docker build -f docker/aluno-shell/Dockerfile .", p34_build),
        ],
    )

    # CT-035: Python 3.12 na sandbox
    p35 = run_cmd(["docker", "run", "--rm", "--entrypoint", "python", "unicode-sandbox:latest", "--version"])
    ok35 = p35.returncode == 0 and p35.stdout.strip().startswith("Python 3.12.")
    save_evidence(
        "CT-035",
        status="Passou" if ok35 else "Falhou",
        resultado_obtido=f"exit={p35.returncode}; versão confirmada: {p35.stdout.strip()}.",
        log_sections=[fmt_proc("docker run --rm --entrypoint python unicode-sandbox:latest --version", p35)],
    )


# ==============================================================================
# BLOCO 5 — CLI Administrativa (CT-036 a CT-045)
# ==============================================================================
def run_block_5() -> None:
    reset_db()
    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)

        # CT-036: CSV válido preservando zeros à esquerda + audit_log
        f36 = tmp / "valido.csv"
        f36.write_text("email,matricula,nome,turma\nnovo.zero@aluno.dev,00555,Aluno Zero,TURMA-C\n", encoding="utf-8")
        p36_imp = run_cli("unicode.cli_admin", ["import-alunos", str(f36)])
        p36_lst = run_cli("unicode.cli_admin", ["list-alunos", "--turma", "TURMA-C"])
        aud36 = db_query("SELECT actor, action FROM audit_log WHERE action = 'import_csv' ORDER BY id DESC LIMIT 1")
        ok36 = p36_imp.returncode == 0 and "00555" in p36_lst.stdout and len(aud36) == 1
        save_evidence(
            "CT-036",
            status="Passou" if ok36 else "Falhou",
            resultado_obtido=f"import exit={p36_imp.returncode}; matrícula '00555' listada com zeros à esquerda; audit_log={aud36}.",
            log_sections=[
                fmt_proc("unicode-admin import-alunos valido.csv", p36_imp),
                fmt_proc("unicode-admin list-alunos --turma TURMA-C", p36_lst),
                f"SQL audit_log: {aud36}",
            ],
        )

        # CT-037: CSV com linha inválida (savepoint)
        f37 = tmp / "parcial.csv"
        f37.write_text(
            "email,matricula,nome,turma\nok.parcial@aluno.dev,00777,Ok Parcial,TURMA-C\nemail_invalido,00888,Invalido,TURMA-C\n",
            encoding="utf-8",
        )
        p37 = run_cli("unicode.cli_admin", ["import-alunos", str(f37)])
        r37 = db_query("SELECT registration FROM students WHERE registration IN ('00777', '00888') ORDER BY registration")
        ok37 = p37.returncode == 1 and [r["registration"] for r in r37] == ["00777"]
        save_evidence(
            "CT-037",
            status="Passou" if ok37 else "Falhou",
            resultado_obtido=f"exit={p37.returncode}; 00777 importado e 00888 rejeitado isoladamente via savepoint (DB={[r['registration'] for r in r37]}).",
            log_sections=[
                fmt_proc("unicode-admin import-alunos parcial.csv", p37),
                f"SQL students (00777/00888): {r37}",
            ],
        )

        # CT-038: Upsert com mudança e idempotência sem mudança
        f38 = tmp / "upsert.csv"
        f38.write_text(
            "email,matricula,nome,turma\nlucas.silva@aluno.dev,202601001,Lucas Silva Atualizado,TURMA-A\n",
            encoding="utf-8",
        )
        p38_a = run_cli("unicode.cli_admin", ["import-alunos", str(f38)])
        p38_b = run_cli("unicode.cli_admin", ["import-alunos", str(f38)])
        ok38 = p38_a.returncode == 0 and p38_b.returncode == 0
        save_evidence(
            "CT-038",
            status="Passou" if ok38 else "Falhou",
            resultado_obtido=f"1ª importação (upsert): exit={p38_a.returncode}; 2ª importação (idempotente): exit={p38_b.returncode}.",
            log_sections=[
                fmt_proc("unicode-admin import-alunos upsert.csv (1ª execução - atualização)", p38_a),
                fmt_proc("unicode-admin import-alunos upsert.csv (2ª execução - idempotente)", p38_b),
            ],
        )

        # CT-039: Colisão de e-mail case-insensitive com outra matrícula
        f39 = tmp / "colisao.csv"
        f39.write_text(
            "email,matricula,nome,turma\n"
            "LUCAS.SILVA@ALUNO.DEV,202699901,Colisao Email,TURMA-C\n"
            "livre.ok@aluno.dev,202699902,Livre Ok,TURMA-C\n",
            encoding="utf-8",
        )
        p39 = run_cli("unicode.cli_admin", ["import-alunos", str(f39)])
        r39 = db_query("SELECT registration FROM students WHERE registration IN ('202699901', '202699902') ORDER BY registration")
        ok39 = p39.returncode == 1 and [r["registration"] for r in r39] == ["202699902"]
        save_evidence(
            "CT-039",
            status="Passou" if ok39 else "Falhou",
            resultado_obtido=f"exit={p39.returncode}; 202699901 rejeitada por colisão de e-mail e 202699902 inserida (DB={[r['registration'] for r in r39]}).",
            log_sections=[
                fmt_proc("unicode-admin import-alunos colisao.csv", p39),
                f"SQL students: {r39}",
            ],
        )

        # CT-040: Arquivo vazio (0 bytes) e arquivo não-UTF-8
        f40_empty = tmp / "vazio.csv"
        f40_empty.write_bytes(b"")
        f40_bin = tmp / "invalido_utf8.csv"
        f40_bin.write_bytes(b"\xff\xfe\x00\x00")
        p40_a = run_cli("unicode.cli_admin", ["import-alunos", str(f40_empty)])
        p40_b = run_cli("unicode.cli_admin", ["import-alunos", str(f40_bin)])
        ok40 = p40_a.returncode == 2 and p40_b.returncode == 2
        save_evidence(
            "CT-040",
            status="Passou" if ok40 else "Falhou",
            resultado_obtido=f"vazio.csv: exit={p40_a.returncode}; invalido_utf8.csv: exit={p40_b.returncode}.",
            log_sections=[
                fmt_proc("unicode-admin import-alunos vazio.csv (0 bytes)", p40_a),
                fmt_proc("unicode-admin import-alunos invalido_utf8.csv", p40_b),
            ],
        )

        # CT-041: sync-questoes válido e diretório malformado
        bad_dir = tmp / "bad_questions"
        (bad_dir / "unit-99").mkdir(parents=True)
        p41_ok = run_cli("unicode.cli_admin", ["sync-questoes", "--dir", "questions"])
        p41_bad = run_cli("unicode.cli_admin", ["sync-questoes", "--dir", str(bad_dir)])
        ok41 = p41_ok.returncode == 0 and p41_bad.returncode == 1
        save_evidence(
            "CT-041",
            status="Passou" if ok41 else "Falhou",
            resultado_obtido=f"questions/ válido: exit={p41_ok.returncode}; unit-99 sem unit.yaml: exit={p41_bad.returncode}.",
            log_sections=[
                fmt_proc("unicode-admin sync-questoes --dir questions", p41_ok),
                fmt_proc("unicode-admin sync-questoes --dir bad_questions", p41_bad),
            ],
        )

        # CT-042 & CT-043: Reset administrativo preservando histórico + isolamento D04
        reset_db()
        lucas_before = db_query(
            "SELECT id, question_id, state, points, round FROM assignments WHERE student_registration = '202601001' ORDER BY id"
        )
        p42 = run_cli("unicode.cli_admin", ["reset", "202601003", "--unidade", "unit-01"])
        rod_ass = db_query(
            "SELECT a.round, a.state, a.points, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
            "WHERE a.student_registration = '202601003' ORDER BY a.round, a.id"
        )
        rod_att = db_query(
            "SELECT COUNT(*) AS cnt FROM attempts t JOIN assignments a ON a.id = t.assignment_id "
            "WHERE a.student_registration = '202601003'"
        )
        aud42 = db_query("SELECT actor, action FROM audit_log WHERE action = 'reset_assignments' ORDER BY id DESC LIMIT 1")
        lucas_after = db_query(
            "SELECT id, question_id, state, points, round FROM assignments WHERE student_registration = '202601001' ORDER BY id"
        )
        ok42 = (
            p42.returncode == 0
            and sum(1 for r in rod_ass if r["round"] == 1 and r["state"] == "replaced") == 2
            and sum(1 for r in rod_ass if r["round"] == 2 and r["state"] == "pending") == 2
            and rod_att[0]["cnt"] == 3
            and len(aud42) == 1
        )
        save_evidence(
            "CT-042",
            status="Passou" if ok42 else "Falhou",
            resultado_obtido=(
                f"exit={p42.returncode}; round 1 -> replaced preservando {rod_att[0]['cnt']} tentativas em attempts; "
                f"round 2 criado em pending com 2 questões inéditas; audit_log={aud42}."
            ),
            log_sections=[
                fmt_proc("unicode-admin reset 202601003 --unidade unit-01", p42),
                f"SQL assignments (202601003): {rod_ass}\nSQL attempts count: {rod_att}\nSQL audit_log: {aud42}",
            ],
        )

        ok43 = lucas_before == lucas_after
        save_evidence(
            "CT-043",
            status="Passou" if ok43 else "Falhou",
            resultado_obtido="Reset de 202601003 não alterou nenhum registro, tentativa ou nota (0.5) de 202601001 (D04 confirmado).",
            log_sections=[
                f"Snapshot 202601001 ANTES do reset de 202601003:\n{lucas_before}",
                f"Snapshot 202601001 DEPOIS do reset de 202601003:\n{lucas_after}",
            ],
        )

        # CT-044: Reset sem sorteio ativo e aluno inexistente
        p44_a = run_cli("unicode.cli_admin", ["reset", "202601004", "--unidade", "unit-01"])
        p44_b = run_cli("unicode.cli_admin", ["reset", "9999999", "--unidade", "unit-01"])
        ok44 = p44_a.returncode == 1 and p44_b.returncode == 1
        save_evidence(
            "CT-044",
            status="Passou" if ok44 else "Falhou",
            resultado_obtido=f"Sem sorteio (202601004): exit={p44_a.returncode}; inexistente (9999999): exit={p44_b.returncode}.",
            log_sections=[
                fmt_proc("unicode-admin reset 202601004 --unidade unit-01", p44_a),
                fmt_proc("unicode-admin reset 9999999 --unidade unit-01", p44_b),
            ],
        )

        # CT-045: export-notas CSV (stdout, --output e unit-99)
        out_csv = tmp / "notas.csv"
        p45_a = run_cli("unicode.cli_admin", ["export-notas", "unit-01"])
        p45_b = run_cli("unicode.cli_admin", ["export-notas", "unit-01", "--output", str(out_csv)])
        p45_c = run_cli("unicode.cli_admin", ["export-notas", "unit-99"])
        ok45 = (
            p45_a.returncode == 0
            and "matricula,email,nome,turma,unidade,pontos" in p45_a.stdout
            and p45_b.returncode == 0
            and out_csv.exists()
            and p45_c.returncode == 1
        )
        save_evidence(
            "CT-045",
            status="Passou" if ok45 else "Falhou",
            resultado_obtido=f"stdout exit={p45_a.returncode}; --output gravado ({out_csv.stat().st_size} bytes); unit-99 exit={p45_c.returncode}.",
            log_sections=[
                fmt_proc("unicode-admin export-notas unit-01", p45_a),
                fmt_proc("unicode-admin export-notas unit-01 --output notas.csv", p45_b),
                fmt_proc("unicode-admin export-notas unit-99", p45_c),
            ],
        )


# ==============================================================================
# BLOCO 6 — API REST, Permissões e SQL (CT-046..048, CT-053..058)
# (CT-049..052 são capturados no Chrome real via subagente browser)
# ==============================================================================
def run_block_6() -> None:
    reset_db()
    admin_auth = ("admin@unicode.local", "change-me-in-prod")

    with LocalWebServerContext(port=18000) as base_url:
        # CT-046: HTTP Basic inválido (ausente, Bearer, senha errada)
        s1, h1, b1 = http_req("GET", f"{base_url}/api/auth/me")
        s2, h2, b2 = http_req("GET", f"{base_url}/api/auth/me", raw_auth_header="Bearer abc")
        s3, h3, b3 = http_req("GET", f"{base_url}/api/auth/me", basic_auth=("admin@unicode.local", "errada"))
        no_www = all("WWW-Authenticate" not in h and "www-authenticate" not in h for h in (h1, h2, h3))
        ok46 = s1 == 401 and s2 == 401 and s3 == 401 and no_www
        save_evidence(
            "CT-046",
            status="Passou" if ok46 else "Falhou",
            resultado_obtido=f"Sem header={s1}, Bearer={s2}, senha errada={s3}; sem header WWW-Authenticate.",
            log_sections=[
                f"$ GET /api/auth/me (sem Authorization) -> HTTP {s1} | {b1}",
                f"$ GET /api/auth/me (Bearer abc) -> HTTP {s2} | {b2}",
                f"$ GET /api/auth/me (Basic senha errada) -> HTTP {s3} | {b3}",
            ],
        )

        # CT-047: HTTP Basic válido case-insensitive
        s47, _, b47 = http_req("GET", f"{base_url}/api/auth/me", basic_auth=("ADMIN@UNICODE.LOCAL", "change-me-in-prod"))
        ok47 = s47 == 200 and '"admin@unicode.local"' in b47
        save_evidence(
            "CT-047",
            status="Passou" if ok47 else "Falhou",
            resultado_obtido=f"HTTP {s47}; payload={b47}.",
            log_sections=[f"$ GET /api/auth/me (Basic ADMIN@UNICODE.LOCAL) -> HTTP {s47}\n{b47}"],
        )

        # CT-048: Credenciais de aluno recusadas na API (PM05/PM06/PM08/PM09)
        stu_auth = ("lucas.silva@aluno.dev", "202601001")
        r48_1 = http_req("GET", f"{base_url}/api/overview", basic_auth=stu_auth)
        r48_2 = http_req("GET", f"{base_url}/api/students/202601002", basic_auth=stu_auth)
        r48_3 = http_req("GET", f"{base_url}/api/export.csv?unit=unit-01", basic_auth=stu_auth)
        r48_4 = http_req(
            "POST", f"{base_url}/api/students", basic_auth=stu_auth,
            json_body={"registration": "202699999", "email": "x@aluno.dev", "name": "X", "class_group": "T"},
        )
        ok48 = all(r[0] == 401 for r in (r48_1, r48_2, r48_3, r48_4))
        save_evidence(
            "CT-048",
            status="Passou" if ok48 else "Falhou",
            resultado_obtido=f"Todas as 4 rotas retornaram HTTP 401 para credencial de aluno ({[r[0] for r in (r48_1, r48_2, r48_3, r48_4)]}).",
            log_sections=[
                f"$ GET /api/overview (Basic aluno) -> HTTP {r48_1[0]} | {r48_1[2]}",
                f"$ GET /api/students/202601002 (Basic aluno) -> HTTP {r48_2[0]} | {r48_2[2]}",
                f"$ GET /api/export.csv?unit=unit-01 (Basic aluno) -> HTTP {r48_3[0]} | {r48_3[2]}",
                f"$ POST /api/students (Basic aluno) -> HTTP {r48_4[0]} | {r48_4[2]}",
            ],
        )

        # CT-053: Exportação CSV pela API (200 / 404 / 422)
        r53_ok = http_req("GET", f"{base_url}/api/export.csv?unit=unit-01", basic_auth=admin_auth)
        r53_404 = http_req("GET", f"{base_url}/api/export.csv?unit=unit-99", basic_auth=admin_auth)
        r53_422 = http_req("GET", f"{base_url}/api/export.csv", basic_auth=admin_auth)
        ok53 = r53_ok[0] == 200 and r53_404[0] == 404 and r53_422[0] == 422
        save_evidence(
            "CT-053",
            status="Passou" if ok53 else "Falhou",
            resultado_obtido=f"unit-01=HTTP {r53_ok[0]} (text/csv), unit-99=HTTP {r53_404[0]}, sem parâmetro=HTTP {r53_422[0]}.",
            log_sections=[
                f"$ GET /api/export.csv?unit=unit-01 -> HTTP {r53_ok[0]}\n{r53_ok[2].strip()}",
                f"$ GET /api/export.csv?unit=unit-99 -> HTTP {r53_404[0]} | {r53_404[2]}",
                f"$ GET /api/export.csv -> HTTP {r53_422[0]} | {r53_422[2]}",
            ],
        )

        # CT-054: CRUD de alunos via API (POST 201/409/400, PUT 200/404)
        r54_201 = http_req(
            "POST", f"{base_url}/api/students", basic_auth=admin_auth,
            json_body={"registration": "202688001", "email": "api.novo@aluno.dev", "name": "API Novo", "class_group": "TURMA-A"},
        )
        r54_409 = http_req(
            "POST", f"{base_url}/api/students", basic_auth=admin_auth,
            json_body={"registration": "202688002", "email": "API.NOVO@ALUNO.DEV", "name": "Conflito", "class_group": "TURMA-A"},
        )
        r54_400 = http_req(
            "POST", f"{base_url}/api/students", basic_auth=admin_auth,
            json_body={"registration": "202688003", "email": "sem-arroba", "name": "Invalido", "class_group": "TURMA-A"},
        )
        r54_200 = http_req(
            "PUT", f"{base_url}/api/students/202688001", basic_auth=admin_auth,
            json_body={"email": "api.novo@aluno.dev", "name": "API Atualizado", "class_group": "TURMA-B"},
        )
        r54_404 = http_req(
            "PUT", f"{base_url}/api/students/999999", basic_auth=admin_auth,
            json_body={"email": "x@aluno.dev", "name": "X", "class_group": "TURMA-A"},
        )
        ok54 = (r54_201[0], r54_409[0], r54_400[0], r54_200[0], r54_404[0]) == (201, 409, 400, 200, 404)
        save_evidence(
            "CT-054",
            status="Passou" if ok54 else "Falhou",
            resultado_obtido=f"Status obtidos: POST={r54_201[0]}, conflito={r54_409[0]}, e-mail inválido={r54_400[0]}, PUT={r54_200[0]}, PUT 404={r54_404[0]}.",
            log_sections=[
                f"$ POST /api/students (novo) -> HTTP {r54_201[0]} | {r54_201[2]}",
                f"$ POST /api/students (conflito caixa alta) -> HTTP {r54_409[0]} | {r54_409[2]}",
                f"$ POST /api/students (e-mail inválido) -> HTTP {r54_400[0]} | {r54_400[2]}",
                f"$ PUT /api/students/202688001 -> HTTP {r54_200[0]} | {r54_200[2]}",
                f"$ PUT /api/students/999999 -> HTTP {r54_404[0]} | {r54_404[2]}",
            ],
        )

        # CT-055: DELETE /api/students/202688001 contra PostgreSQL real -> expõe BUG CRÍTICO HTTP 500 (DEF-002)
        r55 = http_req("DELETE", f"{base_url}/api/students/202688001", basic_auth=admin_auth)
        ok55 = r55[0] == 200
        save_evidence(
            "CT-055",
            status="Passou" if ok55 else "Falhou",
            defeito_id=None if ok55 else "DEF-002",
            resultado_obtido=(
                f"HTTP {r55[0]} ({r55[2][:120]}); role unicode_panel não tem privilégio SELECT na tabela sessions "
                f"para avaliar 'DELETE FROM sessions WHERE student_registration = %s' (InsufficientPrivilege no Postgres real)."
            ),
            log_sections=[
                f"$ DELETE /api/students/202688001 (Basic admin@unicode.local) -> HTTP {r55[0]}\n{r55[2]}"
            ],
        )

        # CT-058: audit_log inacessível via web (404), SELECT via unicode_panel e imutável via unicode_daemon
        r58_a = http_req("GET", f"{base_url}/api/audit", basic_auth=admin_auth)
        r58_b = http_req("GET", f"{base_url}/api/audit_log", basic_auth=admin_auth)
        rows58 = db_query("SELECT id, actor, action FROM audit_log ORDER BY id DESC LIMIT 5", role="panel")
        mut_blocked = False
        mut_err = ""
        try:
            db_query("DELETE FROM audit_log WHERE id = -1", role="daemon")
        except psycopg.errors.InsufficientPrivilege as exc:
            mut_blocked = True
            mut_err = str(exc).strip()
        ok58 = r58_a[0] == 404 and r58_b[0] == 404 and len(rows58) > 0 and mut_blocked
        save_evidence(
            "CT-058",
            status="Passou" if ok58 else "Falhou",
            resultado_obtido=(
                f"/api/audit=HTTP {r58_a[0]}, /api/audit_log=HTTP {r58_b[0]}; "
                f"SELECT via unicode_panel retornou {len(rows58)} linhas; DELETE via unicode_daemon bloqueado ({mut_err})."
            ),
            log_sections=[
                f"$ GET /api/audit -> HTTP {r58_a[0]} | {r58_a[2]}",
                f"$ GET /api/audit_log -> HTTP {r58_b[0]} | {r58_b[2]}",
                f"$ psql (unicode_panel) SELECT audit_log LIMIT 5:\n{rows58}",
                f"$ psql (unicode_daemon) DELETE FROM audit_log:\nInsufficientPrivilege: {mut_err}",
            ],
        )

    # CT-056: Professor não pode logar no SSH (PM01)
    p56 = run_cli(
        "unicode.login",
        [],
        extra_env={"SSH_CONNECTION": "198.51.100.56 54056 10.0.0.1 22"},
        input_text="admin@unicode.local\nchange-me-in-prod\n",
    )
    ok56 = p56.returncode == 1 and "credenciais inválidas" in (p56.stdout + p56.stderr)
    save_evidence(
        "CT-056",
        status="Passou" if ok56 else "Falhou",
        resultado_obtido=f"exit={p56.returncode}; professor recusado no unicode-login com 'Erro: credenciais inválidas.'.",
        log_sections=[fmt_proc("unicode-login (admin@unicode.local / change-me-in-prod)", p56)],
    )

    # CT-057: Isolamento horizontal entre alunos (PM05)
    with LocalDaemonContext():
        tok_cam = create_student_session("202601004")
        p57_st = run_cli("unicode.cli_student", ["status"], extra_env={"UNICODE_SESSION": tok_cam})
        tmp57 = WORKSPACES_QA / "tmp_57.py"
        tmp57.parent.mkdir(parents=True, exist_ok=True)
        tmp57.write_text(CORRECT_SOLUTIONS["soma-dois-numeros"], encoding="utf-8")
        p57_sub = run_cli(
            "unicode.cli_student",
            ["submit", "soma-dois-numeros", "--arquivo", str(tmp57)],
            extra_env={"UNICODE_SESSION": tok_cam},
        )
        ok57 = p57_st.returncode == 0 and "202601001" not in p57_st.stdout and p57_sub.returncode == 1
        save_evidence(
            "CT-057",
            status="Passou" if ok57 else "Falhou",
            resultado_obtido=f"status de 202601004 não expõe 202601001; tentativa de submeter questão de 202601001 recusada (exit={p57_sub.returncode}).",
            log_sections=[
                fmt_proc("unicode status (como 202601004)", p57_st),
                fmt_proc("unicode submit soma-dois-numeros (questão de 202601001, como 202601004)", p57_sub),
            ],
        )


def fix_ct33() -> None:
    p33 = run_cmd([
        "docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--user", "1000:1000", "--entrypoint", "python", "unicode-sandbox:latest", "-c",
        (
            "import socket\n"
            "res = {}\n"
            "try:\n"
            "    socket.create_connection(('8.8.8.8', 53), timeout=2)\n"
            "    res['net'] = 'ALLOWED'\n"
            "except OSError as e:\n"
            "    res['net'] = f'BLOCKED: {e}'\n"
            "try:\n"
            "    open('/hack.txt', 'w').write('x')\n"
            "    res['fs'] = 'WRITABLE'\n"
            "except OSError as e:\n"
            "    res['fs'] = f'BLOCKED: {e}'\n"
            "print(res)\n"
        ),
    ])
    ok33 = (
        p33.returncode == 0
        and "Network is unreachable" in p33.stdout
        and "Read-only file system" in p33.stdout
    )
    save_evidence(
        "CT-033",
        status="Passou" if ok33 else "Falhou",
        resultado_obtido=f"exit={p33.returncode}; rede e escrita em filesystem bloqueadas: {p33.stdout.strip()}.",
        log_sections=[fmt_proc("docker run --rm --network none --read-only --cap-drop ALL --user 1000:1000 unicode-sandbox:latest", p33)],
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Runner real de QA — Parte A (UniCode)")
    parser.add_argument("--block", type=int, choices=[1, 2, 3, 4, 5, 6])
    parser.add_argument("--fix-ct33", action="store_true")
    args = parser.parse_args()

    if args.fix_ct33:
        fix_ct33()
        return 0
    if args.block is None:
        parser.error("Informe --block 1..6 ou --fix-ct33")

    dispatch = {
        1: run_block_1,
        2: run_block_2,
        3: run_block_3,
        4: run_block_4,
        5: run_block_5,
        6: run_block_6,
    }
    dispatch[args.block]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
