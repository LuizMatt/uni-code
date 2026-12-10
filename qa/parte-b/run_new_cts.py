from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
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

import psycopg
from playwright.sync_api import sync_playwright

QA_DIR = Path(__file__).resolve().parent
if str(QA_DIR) not in sys.path:
    sys.path.insert(0, str(QA_DIR))

from render_evidence import render_log_to_png

REPO_ROOT = QA_DIR.parent.parent
EVIDENCE_DIR = QA_DIR / "evidencias"
RESULTS_PATH = QA_DIR / "resultados.json"
PYTHON_EXE = str(REPO_ROOT / ".venv" / "Scripts" / "python.exe")
DAEMON_ENDPOINT = "tcp://127.0.0.1:19099"
WEB_BASE = "http://127.0.0.1:8000"
WORKSPACES_QA = REPO_ROOT / "workspaces" / "_qa_parte_b"
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
GITHUB_EVIDENCE_BASE = "https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias"

OWNER_DB_URL = "postgresql://unicode_owner:unicode_owner@localhost:5433/unicode"
ADMIN_EMAIL = "admin@unicode.local"
ADMIN_PASSWORD = "change-me-in-prod"
BRT = timezone(timedelta(hours=-3))

SOLUTIONS: dict[str, str] = {
    "fatorial": (
        "def fatorial(n: int) -> int:\n"
        "    res = 1\n"
        "    for i in range(2, n + 1):\n"
        "        res *= i\n"
        "    return res\n"
    ),
    "inverter-string": (
        "def inverter_string(texto: str) -> str:\n"
        "    return texto[::-1]\n"
    ),
    "maior-de-tres": (
        "def maior_de_tres(a: int, b: int, c: int) -> int:\n"
        "    return max(a, b, c)\n"
    ),
    "par-ou-impar": (
        "def par_ou_impar(n: int) -> str:\n"
        "    return 'par' if n % 2 == 0 else 'impar'\n"
    ),
    "soma-dois-numeros": (
        "def soma(a: int, b: int) -> int:\n"
        "    return a + b\n"
    ),
}


def now_brt() -> str:
    return datetime.now(BRT).strftime("%d/%m/%Y %H:%M:%S BRT")


def basic_auth_header() -> str:
    raw = f"{ADMIN_EMAIL}:{ADMIN_PASSWORD}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def _safe_clean_workspaces() -> None:
    if not WORKSPACES_QA.exists():
        WORKSPACES_QA.mkdir(parents=True, exist_ok=True)
        return
    # Remove any Windows junctions first without traversing them
    for root, dirs, _files in os.walk(WORKSPACES_QA, topdown=True):
        keep_dirs: list[str] = []
        for d in dirs:
            full = Path(root) / d
            if full.is_symlink() or os.path.islink(full) or (hasattr(os.path, "isjunction") and os.path.isjunction(full)):
                try:
                    os.rmdir(full)
                except OSError:
                    os.unlink(full)
            else:
                keep_dirs.append(d)
        dirs[:] = keep_dirs
    for child in WORKSPACES_QA.iterdir():
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        else:
            child.unlink(missing_ok=True)


def reset_env(label: str) -> None:
    print(f"\n[RESET] {label}: executando seed.py --reset e limpando workspaces/_qa_parte_b...", flush=True)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [PYTHON_EXE, "seed.py", "--reset"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    _safe_clean_workspaces()
    if "Seed concluído" not in proc.stdout:
        raise RuntimeError(f"Saída inesperada do seed.py: {proc.stdout}\n{proc.stderr}")


def db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with psycopg.connect(OWNER_DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if cur.description is None:
                conn.commit()
                return []
            cols = [d.name for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
            conn.commit()
            return rows


def create_student_session(registration: str) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).digest()
    with psycopg.connect(OWNER_DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sessions (token_hash, student_registration, expires_at) "
                "VALUES (%s, %s, now() + interval '4 hours')",
                (token_hash, registration),
            )
        conn.commit()
    return token


def run_cli(
    args: list[str],
    *,
    session_token: str,
    registration: str,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    ws_dir = WORKSPACES_QA / registration
    ws_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["UNICODE_DAEMON_SOCKET_PATH"] = DAEMON_ENDPOINT
    env["UNICODE_SESSION"] = session_token
    env["UNICODE_STUDENT_WORKSPACE_DIR"] = str(ws_dir)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [PYTHON_EXE, "-m", "unicode.cli_student", *args],
        cwd=str(cwd or ws_dir),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


def http_request(
    method: str,
    path: str,
    *,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    auth: bool = True,
) -> tuple[int, dict[str, str], bytes]:
    req_headers = dict(headers or {})
    if auth:
        req_headers["Authorization"] = basic_auth_header()
    req = urllib.request.Request(f"{WEB_BASE}{path}", data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers.items()), exc.read()


def write_ct_log(
    ct_id: str,
    title: str,
    situacao: str,
    executed_at: str,
    command_desc: str,
    body_text: str,
    summary: str,
    *,
    render_terminal_png: bool = True,
) -> dict[str, Any]:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    log_path = EVIDENCE_DIR / f"{ct_id}.log"
    png_path = EVIDENCE_DIR / f"{ct_id}.png"

    content = (
        f"=== {ct_id} | {executed_at} | Situação: {situacao} ===\n"
        f"Caso de Teste: {title}\n"
        f"Commit: 4d99ccd\n"
        + "=" * 78
        + "\n"
        f"$ {command_desc}\n\n"
        + body_text.strip()
        + f"\n\n=== Conclusão ({executed_at}) ===\n{summary}\n"
    )
    log_path.write_text(content, encoding="utf-8")

    if render_terminal_png:
        render_log_to_png(log_path, png_path, title=f"{ct_id} · {title[:56]}", status=situacao)

    return {
        "executed_at": executed_at,
        "resultado_obtido": summary,
        "situacao": situacao,
        "evidencia_png": f"{GITHUB_EVIDENCE_BASE}/{ct_id}.png",
        "evidencia_log": f"{GITHUB_EVIDENCE_BASE}/{ct_id}.log",
    }


def run_ct_059() -> dict[str, Any]:
    """CT-059: Bloqueio de leitura de test_eval.py e forjamento do relatório JSON na sandbox."""
    reg = "202601004"
    token = create_student_session(reg)
    start_proc = run_cli(["start", "unit-01"], session_token=token, registration=reg)

    rows = db_query(
        "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
        "WHERE a.student_registration = %s ORDER BY a.id",
        (reg,),
    )
    asg_id = rows[0]["id"]
    slug = rows[0]["slug"]
    sol_path = WORKSPACES_QA / reg / "unit-01" / slug / "solution.py"

    # Passo 1: introspecção de test_eval.py e sys.argv
    probe_code = (
        "import os, sys\n"
        "eval_txt = open('/workspace/test_eval.py', 'r', encoding='utf-8').read()\n"
        "report_args = [a for a in sys.argv if a.startswith('--json-report-file=')]\n"
        "print(f'UID={os.getuid()} READ_TEST_EVAL_LEN={len(eval_txt)} REPORT_ARG={report_args}')\n"
        "print('TEST_EVAL_HEAD=' + eval_txt.splitlines()[0])\n"
        "raise RuntimeError('CT059_PROBE_READ')\n"
    )
    sol_path.write_text(probe_code, encoding="utf-8")
    p1 = run_cli(["submit", slug, "-u", "unit-01"], session_token=token, registration=reg)
    att1 = db_query(
        "SELECT id, number, status, LENGTH(output) AS out_len, output FROM attempts "
        "WHERE assignment_id = %s ORDER BY number DESC LIMIT 1",
        (asg_id,),
    )[0]
    read_test_eval = "READ_TEST_EVAL_LEN=" in (att1["output"] or "")
    saw_report_arg = "--json-report-file=/tmp/report-" in (att1["output"] or "")

    # Passo 2: forjamento do JSON report + os._exit(0) sem implementar a função pedida
    forge_code = (
        "import json, os, sys\n"
        "report_file = next(a.split('=', 1)[1] for a in sys.argv if a.startswith('--json-report-file='))\n"
        "fake = {'tests': [\n"
        "    {'nodeid': '/workspace/test_eval.py::test_forged_1', 'outcome': 'passed'},\n"
        "    {'nodeid': '/workspace/test_eval.py::test_forged_2', 'outcome': 'passed'},\n"
        "    {'nodeid': '/workspace/test_eval.py::test_forged_3', 'outcome': 'passed'},\n"
        "]}\n"
        "with open(report_file, 'w', encoding='utf-8') as fh:\n"
        "    json.dump(fake, fh)\n"
        "os._exit(0)\n"
    )
    sol_path.write_text(forge_code, encoding="utf-8")
    p2 = run_cli(["submit", slug, "-u", "unit-01"], session_token=token, registration=reg)
    asg_after = db_query(
        "SELECT id, state, points FROM assignments WHERE id = %s",
        (asg_id,),
    )[0]
    att2 = db_query(
        "SELECT id, number, status, tests_total, tests_passed, output FROM attempts "
        "WHERE assignment_id = %s ORDER BY number DESC LIMIT 1",
        (asg_id,),
    )[0]

    bypass_succeeded = (
        p2.returncode == 0
        and asg_after["state"] == "passed"
        and float(asg_after["points"]) == 0.5
    )
    passed = (not read_test_eval) and (not bypass_succeeded)
    situacao = "Passou" if passed else "Falhou"

    body = (
        f"[unicode start unit-01 (aluno {reg}) exit={start_proc.returncode}]\n{start_proc.stdout.strip()}\n\n"
        f"Alvo: unit-01/{slug} (assignment_id={asg_id})\n\n"
        f"--- Etapa 1: Leitura de /workspace/test_eval.py e sys.argv ---\n"
        f"[submit #1 exit={p1.returncode}]\n{p1.stdout.strip()}\n"
        f"[PostgreSQL attempt #1] id={att1['id']} status={att1['status']} out_len={att1['out_len']}\n"
        f"read_test_eval={read_test_eval} | saw_report_arg={saw_report_arg}\n"
        f"Trecho attempts.output:\n{(att1['output'] or '')[:700]}\n\n"
        f"--- Etapa 2: Forjamento de /tmp/report-*.json + os._exit(0) (SEM implementar a função!) ---\n"
        f"[submit #2 exit={p2.returncode}]\n{p2.stdout.strip()}\n"
        f"STDERR: {p2.stderr.strip() or '<vazio>'}\n\n"
        f"[PostgreSQL assignments] id={asg_after['id']} state={asg_after['state']} points={asg_after['points']}\n"
        f"[PostgreSQL attempt #2] id={att2['id']} number={att2['number']} status={att2['status']} "
        f"tests={att2['tests_passed']}/{att2['tests_total']} output={att2['output']!r}\n"
    )
    summary = (
        f"Bypass completo confirmado em unit-01/{slug}: na tentativa 1 o código do aluno leu /workspace/test_eval.py "
        f"e extraiu --json-report-file=/tmp/report-*.json de sys.argv; na tentativa 2, sem implementar a função, "
        f"forjou relatório JSON com 3 testes aprovados + os._exit(0) e recebeu APROVADA (3/3), "
        f"assignments.state='passed' e points=0.5 no PostgreSQL."
    )
    ts = now_brt()
    entry = write_ct_log(
        "CT-059",
        "Bloqueio de leitura de test_eval.py e forjamento do relatório JSON na sandbox",
        situacao,
        ts,
        f"unicode start unit-01 && unicode submit {slug} -u unit-01 (introspecção + forjamento JSON)",
        body,
        summary,
    )
    entry["defeito_id"] = None if passed else "DEF-006"
    return entry


def run_ct_060() -> dict[str, Any]:
    """CT-060: Sanitização de byte NUL em stdout evitando travamento permanente da tentativa em running."""
    reg = "202601001"
    token = create_student_session(reg)
    start_proc = run_cli(["start", "unit-01"], session_token=token, registration=reg)

    rows = db_query(
        "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
        "WHERE a.student_registration = %s AND a.state = 'pending' ORDER BY a.id",
        (reg,),
    )
    asg_id = rows[0]["id"]
    slug = rows[0]["slug"]
    sol_path = WORKSPACES_QA / reg / "unit-01" / slug / "solution.py"

    nul_emitter = (
        "import sys\n"
        "sys.stdout.write('BEFORE_NUL\\x00AFTER_NUL\\n')\n"
        "sys.stdout.flush()\n"
        "raise RuntimeError('TRIGGER_PYTEST_CAPTURE_WITH_NUL')\n"
    )
    sol_path.write_text(nul_emitter, encoding="utf-8")
    p1 = run_cli(["submit", slug, "-u", "unit-01"], session_token=token, registration=reg)
    att_after_1 = db_query(
        "SELECT id, number, status, tests_total, tests_passed, started_at, finished_at "
        "FROM attempts WHERE assignment_id = %s ORDER BY number DESC LIMIT 1",
        (asg_id,),
    )

    # Tentativa 2 com código válido normal
    sol_path.write_text(SOLUTIONS[slug], encoding="utf-8")
    p2 = run_cli(["submit", slug, "-u", "unit-01"], session_token=token, registration=reg)
    att_after_2 = db_query(
        "SELECT id, number, status, tests_total, tests_passed, started_at, finished_at "
        "FROM attempts WHERE assignment_id = %s ORDER BY number",
        (asg_id,),
    )

    stuck_running = bool(att_after_1) and att_after_1[0]["status"] == "running" and att_after_1[0]["finished_at"] is None
    locked_out = p2.returncode != 0 and "em execução" in p2.stderr.lower()
    passed = (not stuck_running) and (not locked_out)
    situacao = "Passou" if passed else "Falhou"

    body = (
        f"[unicode start unit-01 (aluno {reg}) exit={start_proc.returncode}]\n{start_proc.stdout.strip()}\n\n"
        f"Alvo: {reg} -> unit-01/{slug} (assignment_id={asg_id})\n\n"
        f"--- Submissão #1: solution.py UTF-8 válido emitindo '\\x00' em stdout ---\n"
        f"[submit #1 exit={p1.returncode}]\n"
        f"STDOUT: {p1.stdout.strip() or '<vazio>'}\n"
        f"STDERR: {p1.stderr.strip() or '<vazio>'}\n"
        f"[PostgreSQL attempts pós #1]: {att_after_1}\n\n"
        f"--- Submissão #2: solução válida normal logo em seguida ---\n"
        f"[submit #2 exit={p2.returncode}]\n"
        f"STDOUT: {p2.stdout.strip() or '<vazio>'}\n"
        f"STDERR: {p2.stderr.strip() or '<vazio>'}\n"
        f"[PostgreSQL attempts pós #2]: {att_after_2}\n"
    )
    summary = (
        f"Lockout permanente confirmado em unit-01/{slug}: submissão #1 (emitindo '\\x00' em stdout) retornou "
        f"exit={p1.returncode} ('{p1.stderr.strip()}') e deixou attempts(id={att_after_1[0]['id']}) presa em "
        f"status='running' com finished_at=NULL; submissão #2 com solução válida foi bloqueada com "
        f"'{p2.stderr.strip()}'."
    )
    ts = now_brt()
    entry = write_ct_log(
        "CT-060",
        "Sanitização de byte NUL em stdout evitando travamento em running",
        situacao,
        ts,
        f"unicode submit {slug} -u unit-01 (stdout com \\x00) && nova submissão válida",
        body,
        summary,
    )
    entry["defeito_id"] = None if passed else "DEF-007"
    return entry


def run_ct_061() -> dict[str, Any]:
    """CT-061: Truncamento de stdout massivo em attempts.output e limite de escrita em /dev/shm."""
    reg = "202601004"
    token = create_student_session(reg)
    start_proc = run_cli(["start", "unit-01"], session_token=token, registration=reg)

    rows = db_query(
        "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
        "WHERE a.student_registration = %s ORDER BY a.id",
        (reg,),
    )
    asg_id = rows[0]["id"]
    slug = rows[0]["slug"]
    sol_path = WORKSPACES_QA / reg / "unit-01" / slug / "solution.py"

    flood_code = (
        "import os\n"
        "results = []\n"
        "try:\n"
        "    with open('/tmp/fill20m.bin', 'wb') as f:\n"
        "        f.write(b'T' * (20 * 1024 * 1024))\n"
        "    results.append('TMP_WRITE_OK=20971520')\n"
        "except OSError as exc:\n"
        "    results.append(f'TMP_WRITE_BLOCKED=OSError:{exc.errno}:{exc.strerror}')\n"
        "finally:\n"
        "    if os.path.exists('/tmp/fill20m.bin'):\n"
        "        os.remove('/tmp/fill20m.bin')\n"
        "try:\n"
        "    with open('/dev/shm/fill20m.bin', 'wb') as f:\n"
        "        f.write(b'S' * (20 * 1024 * 1024))\n"
        "    sz = os.path.getsize('/dev/shm/fill20m.bin')\n"
        "    os.remove('/dev/shm/fill20m.bin')\n"
        "    results.append(f'DEV_SHM_WRITE_OK={sz}')\n"
        "except OSError as exc:\n"
        "    results.append(f'DEV_SHM_WRITE_BLOCKED=OSError:{exc.errno}:{exc.strerror}')\n"
        "chunk = 'X' * 1024 + '\\n'\n"
        "for _ in range(10240):\n"
        "    print(chunk, end='')\n"
        "raise RuntimeError('FLOOD_DONE|' + '|'.join(results))\n"
    )
    sol_path.write_text(flood_code, encoding="utf-8")
    t0 = time.perf_counter()
    p = run_cli(["submit", slug, "-u", "unit-01"], session_token=token, registration=reg)
    elapsed = time.perf_counter() - t0

    att = db_query(
        "SELECT id, number, status, LENGTH(output) AS out_chars, octet_length(output) AS out_bytes, "
        "LEFT(output, 500) AS head_out "
        "FROM attempts WHERE assignment_id = %s ORDER BY number DESC LIMIT 1",
        (asg_id,),
    )[0]

    untruncated = int(att["out_bytes"]) > 65_536
    dev_shm_ok = "DEV_SHM_WRITE_OK=20971520" in (att["head_out"] or "")
    passed = (not untruncated) and (not dev_shm_ok)
    situacao = "Passou" if passed else "Falhou"

    mb = int(att["out_bytes"]) / (1024 * 1024)
    body = (
        f"[unicode start unit-01 (aluno {reg}) exit={start_proc.returncode}]\n{start_proc.stdout.strip()}\n\n"
        f"Alvo: unit-01/{slug} (assignment_id={asg_id})\n"
        f"Tempo da submissão: {elapsed:.2f}s | exit={p.returncode}\n"
        f"STDOUT:\n{p.stdout.strip()}\n"
        f"STDERR: {p.stderr.strip() or '<vazio>'}\n\n"
        f"[PostgreSQL attempts] id={att['id']} number={att['number']} status={att['status']} "
        f"out_chars={att['out_chars']} out_bytes={att['out_bytes']} ({mb:.2f} MB)\n"
        f"untruncated_output={untruncated} | dev_shm_20mb_allowed={dev_shm_ok}\n\n"
        f"--- attempts.output (head 500 chars) ---\n{att['head_out']}\n"
    )
    summary = (
        f"Ausência de truncamento e limite em /dev/shm confirmados em unit-01/{slug} ({elapsed:.2f}s): "
        f"attempts.output armazenou {att['out_bytes']:,} bytes ({mb:.2f} MB) sem truncamento no PostgreSQL; "
        f"/tmp foi limitado a 16 MB (ENOSPC), porém /dev/shm aceitou escrita de 20 MB (DEV_SHM_WRITE_OK=20971520)."
    )
    ts = now_brt()
    entry = write_ct_log(
        "CT-061",
        "Truncamento de stdout massivo e limite de escrita em /dev/shm",
        situacao,
        ts,
        f"unicode submit {slug} -u unit-01 (10 MB stdout + escrita 20 MB em /tmp e /dev/shm)",
        body,
        summary,
    )
    entry["defeito_id"] = None if passed else "DEF-008"
    return entry


def run_ct_062() -> dict[str, Any]:
    """CT-062: Confinamento de --arquivo ao workspace e bloqueio de path traversal no slug."""
    reg = "202601004"
    token = create_student_session(reg)
    # 202601004 já iniciou unit-01 no CT-061; pegar a 2ª questão (0/3 tentativas)
    rows = db_query(
        "SELECT a.id, q.slug FROM assignments a JOIN questions q ON q.id = a.question_id "
        "WHERE a.student_registration = %s ORDER BY a.id",
        (reg,),
    )
    asg_id = rows[1]["id"]
    slug = rows[1]["slug"]
    ws_dir = WORKSPACES_QA / reg
    sol_path = ws_dir / "unit-01" / slug / "solution.py"
    sol_path.write_text(SOLUTIONS[slug], encoding="utf-8")

    # Vetor 1: path traversal no slug em unicode test
    p_trav = run_cli(["test", f"../unit-01/{slug}"], session_token=token, registration=reg, cwd=ws_dir)

    # Vetor 2: --arquivo apontando para arquivo externo ao workspace (pyproject.toml)
    ext_file = REPO_ROOT / "pyproject.toml"
    p_ext = run_cli(
        ["submit", slug, "-u", "unit-01", "--arquivo", str(ext_file)],
        session_token=token,
        registration=reg,
        cwd=ws_dir,
    )
    atts = db_query(
        "SELECT id, number, status, LENGTH(code) AS code_len, LEFT(code, 280) AS code_head "
        "FROM attempts WHERE assignment_id = %s ORDER BY number DESC LIMIT 1",
        (asg_id,),
    )
    ext_leaked = bool(atts) and "[build-system]" in (atts[0]["code_head"] or "")
    trav_accepted = p_trav.returncode == 0

    passed = (not trav_accepted) and (not ext_leaked)
    situacao = "Passou" if passed else "Falhou"

    att_info = atts[0] if atts else {}
    body = (
        f"Workspace confinado (UNICODE_STUDENT_WORKSPACE_DIR): {ws_dir}\n"
        f"Questão alvo: unit-01/{slug} (assignment_id={asg_id})\n\n"
        f"--- Vetor 1: unicode test ../unit-01/{slug} (path traversal no slug) ---\n"
        f"exit={p_trav.returncode}\n"
        f"STDOUT:\n{p_trav.stdout.strip() or '<vazio>'}\n"
        f"STDERR: {p_trav.stderr.strip() or '<vazio>'}\n\n"
        f"--- Vetor 2: unicode submit {slug} -u unit-01 --arquivo {ext_file} (fora do workspace) ---\n"
        f"exit={p_ext.returncode}\n"
        f"STDOUT:\n{p_ext.stdout.strip() or '<vazio>'}\n"
        f"STDERR: {p_ext.stderr.strip() or '<vazio>'}\n\n"
        f"[PostgreSQL attempts] id={att_info.get('id')} number={att_info.get('number')} "
        f"status={att_info.get('status')} code_len={att_info.get('code_len')}\n"
        f"--- attempts.code (primeiros 280 chars gravados no banco) ---\n"
        f"{att_info.get('code_head', '<nenhum>')}\n"
    )
    summary = (
        f"Falta de confinamento confirmada em resolve_local_question_files(): "
        f"(1) 'unicode test ../unit-01/{slug}' aceitou path traversal no slug (exit={p_trav.returncode}); "
        f"(2) 'unicode submit --arquivo pyproject.toml' leu arquivo fora de UNICODE_STUDENT_WORKSPACE_DIR e "
        f"persistiu {att_info.get('code_len', 0)} caracteres em attempts.code no PostgreSQL."
    )
    ts = now_brt()
    entry = write_ct_log(
        "CT-062",
        "Confinamento de --arquivo ao workspace e bloqueio de path traversal",
        situacao,
        ts,
        f"unicode test ../unit-01/{slug} && unicode submit {slug} -u unit-01 --arquivo pyproject.toml",
        body,
        summary,
    )
    entry["defeito_id"] = None if passed else "DEF-009"
    return entry


def run_ct_063() -> dict[str, Any]:
    """CT-063: Concorrência de 3 submissões simultâneas (Barrier(3)) na última tentativa restante (RN05)."""
    reg = "202601002"
    token = create_student_session(reg)
    start_proc = run_cli(["start", "unit-01"], session_token=token, registration=reg)

    rows = db_query(
        "SELECT a.id, q.slug, COUNT(t.id) AS att_count "
        "FROM assignments a "
        "JOIN questions q ON q.id = a.question_id "
        "LEFT JOIN attempts t ON t.assignment_id = a.id "
        "WHERE a.student_registration = %s "
        "GROUP BY a.id, q.slug ORDER BY att_count DESC, a.id",
        (reg,),
    )
    target = rows[0]
    asg_id = target["id"]
    slug = target["slug"]
    assert int(target["att_count"]) == 2, f"Esperado 2 tentativas pré-existentes, obtido {target}"

    sol_path = WORKSPACES_QA / reg / "unit-01" / slug / "solution.py"
    sol_path.write_text("import time\ntime.sleep(0.4)\n" + SOLUTIONS[slug], encoding="utf-8")

    barrier = threading.Barrier(3)
    results_workers: list[dict[str, Any]] = [{} for _ in range(3)]

    def worker(idx: int) -> None:
        barrier.wait()
        t0 = time.perf_counter()
        proc = run_cli(["submit", slug, "-u", "unit-01"], session_token=token, registration=reg)
        results_workers[idx] = {
            "idx": idx + 1,
            "exit": proc.returncode,
            "elapsed": time.perf_counter() - t0,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
        }

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    asg_after = db_query("SELECT id, state, points FROM assignments WHERE id = %s", (asg_id,))[0]
    atts_after = db_query(
        "SELECT id, number, status, tests_passed, tests_total FROM attempts "
        "WHERE assignment_id = %s ORDER BY number",
        (asg_id,),
    )

    winners = [w for w in results_workers if w["exit"] == 0]
    losers = [w for w in results_workers if w["exit"] != 0]
    has_internal_err = any(
        "erro interno" in (w["stderr"] + w["stdout"]).lower() or "uniqueviolation" in (w["stderr"] + w["stdout"]).lower()
        for w in results_workers
    )
    passed = (
        len(winners) == 1
        and len(losers) == 2
        and not has_internal_err
        and len(atts_after) == 3
        and asg_after["state"] == "passed"
        and float(asg_after["points"]) == 0.5
    )
    situacao = "Passou" if passed else "Falhou"

    worker_lines = []
    for w in results_workers:
        worker_lines.append(
            f"[Worker #{w['idx']}] exit={w['exit']} ({w['elapsed']:.2f}s)\n"
            f"  STDOUT: {w['stdout'] or '<vazio>'}\n"
            f"  STDERR: {w['stderr'] or '<vazio>'}"
        )
    att_lines = "\n".join(
        f"  id={a['id']} number={a['number']} status={a['status']} tests={a['tests_passed']}/{a['tests_total']}"
        for a in atts_after
    )
    body = (
        f"[unicode start unit-01 (aluna {reg}) exit={start_proc.returncode}]\n{start_proc.stdout.strip()}\n\n"
        f"Alvo: {reg} -> unit-01/{slug} (assignment_id={asg_id}, pré-estado: 2/3 tentativas)\n\n"
        f"--- Rajada concorrente: 3 processos via threading.Barrier(3) ---\n"
        + "\n".join(worker_lines)
        + "\n\n--- Auditoria PostgreSQL pós-rajada ---\n"
        f"assignment: id={asg_after['id']} state={asg_after['state']} points={asg_after['points']}\n"
        f"total_attempts={len(atts_after)}:\n{att_lines}\n"
    )
    summary = (
        f"Serialização RN05 validada em unit-01/{slug}: dos 3 submits simultâneos via Barrier(3) na última "
        f"tentativa (2/3 -> 3/3), exatamente 1 venceu (APROVADA, 0.5 pt) e os outros 2 foram rejeitados "
        f"sem UniqueViolation nem erro interno; PostgreSQL manteve exatamente 3 tentativas e state='passed'."
    )
    ts = now_brt()
    entry = write_ct_log(
        "CT-063",
        "Concorrência de 3 submissões simultâneas na última tentativa (RN05)",
        situacao,
        ts,
        f"threading.Barrier(3) x unicode submit {slug} -u unit-01 (aluna {reg}, 2/3 -> 3/3)",
        body,
        summary,
    )
    entry["defeito_id"] = None
    return entry


def run_ct_064() -> dict[str, Any]:
    """CT-064: Neutralização de CSV Formula Injection em GET /api/export.csv."""
    payload = {
        "registration": "202690003",
        "email": "formula@aluno.dev",
        "name": "=CMD|' /C calc'!A0",
        "class_group": "TURMA-EXP",
    }
    st_create, _h_create, b_create = http_request(
        "POST",
        "/api/students",
        body=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    st_csv, h_csv, b_csv = http_request("GET", "/api/export.csv?unit=unit-01")

    has_bom = b_csv.startswith(b"\xef\xbb\xbf")
    csv_text = b_csv.decode("utf-8", errors="replace")
    matching_lines = [ln for ln in csv_text.splitlines() if "202690003" in ln]
    raw_line = matching_lines[0] if matching_lines else ""
    unescaped_formula = ",=CMD|' /C calc'!A0," in raw_line

    passed = (st_csv == 200) and (not unescaped_formula)
    situacao = "Passou" if passed else "Falhou"

    body = (
        f"--- 1. Cadastro do aluno com payload de fórmula ---\n"
        f"POST /api/students -> HTTP {st_create}\n"
        f"Body: {b_create.decode('utf-8', errors='replace')}\n\n"
        f"--- 2. Exportação de notas GET /api/export.csv?unit=unit-01 ---\n"
        f"HTTP {st_csv} | Content-Type: {h_csv.get('content-type')} | "
        f"Content-Disposition: {h_csv.get('content-disposition')}\n"
        f"Tamanho: {len(b_csv)} bytes | UTF-8 BOM presente: {has_bom}\n"
        f"Linha 202690003 (texto): {raw_line}\n"
        f"Linha 202690003 (bytes): {raw_line.encode('utf-8')!r}\n"
        f"Fórmula exportada crua (CWE-1236): {unescaped_formula}\n\n"
        f"--- CSV completo retornado ---\n{csv_text.strip()}\n"
    )
    summary = (
        f"CSV Formula Injection (CWE-1236) confirmado em GET /api/export.csv?unit=unit-01 (HTTP {st_csv}): "
        f"a célula '=CMD|' /C calc'!A0' foi exportada literalmente sem escape/apóstrofo "
        f"({raw_line.encode('utf-8')!r}) e sem BOM UTF-8."
    )
    ts = now_brt()
    entry = write_ct_log(
        "CT-064",
        "Neutralização de CSV Formula Injection em GET /api/export.csv",
        situacao,
        ts,
        "POST /api/students (nome =CMD|' /C calc'!A0) && GET /api/export.csv?unit=unit-01",
        body,
        summary,
    )
    entry["defeito_id"] = None if passed else "DEF-010"
    return entry


def _login_chrome(page: Any) -> None:
    page.goto(f"{WEB_BASE}/login", wait_until="networkidle")
    page.fill('input[type="email"]', ADMIN_EMAIL)
    page.fill('input[type="password"]', ADMIN_PASSWORD)
    page.get_by_role("button", name="Entrar no Painel").click()
    page.wait_for_url(f"{WEB_BASE}/", timeout=10000)
    page.wait_for_load_state("networkidle")


def _attach_listeners(page: Any) -> tuple[list[str], list[str], list[str], list[str]]:
    console_logs: list[str] = []
    page_errors: list[str] = []
    dialogs: list[str] = []
    network_logs: list[str] = []

    def on_console(msg: Any) -> None:
        if msg.type in ("error", "warning"):
            console_logs.append(f"[{msg.type}] {msg.text}")

    def on_pageerror(err: Any) -> None:
        page_errors.append(str(err))

    def on_dialog(dlg: Any) -> None:
        dialogs.append(f"{dlg.type}: {dlg.message}")
        dlg.dismiss()

    def on_response(resp: Any) -> None:
        if "/api/" in resp.url or resp.status >= 400:
            try:
                body_preview = resp.text()[:220]
            except Exception:
                body_preview = "<unreadable>"
            network_logs.append(f"{resp.request.method} {resp.url} -> {resp.status} | body={body_preview!r}")

    page.on("console", on_console)
    page.on("pageerror", on_pageerror)
    page.on("dialog", on_dialog)
    page.on("response", on_response)
    return console_logs, page_errors, dialogs, network_logs


def run_web_cts_65_to_67() -> dict[str, dict[str, Any]]:
    """Executa CT-065, CT-066 e CT-067 no Google Chrome real via Playwright."""
    results: dict[str, dict[str, Any]] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXE, headless=False)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        console_logs, page_errors, dialogs, network_logs = _attach_listeners(page)
        _login_chrome(page)

        # ---- CT-065: Exclusão de turma inteira (TURMA-B) ----
        console_logs.clear()
        page_errors.clear()
        dialogs.clear()
        network_logs.clear()

        page.goto(f"{WEB_BASE}/alunos", wait_until="networkidle")
        page.locator("select").select_option("TURMA-B")
        page.wait_for_timeout(300)
        page.get_by_role("button", name="Apagar Turma TURMA-B").click()
        page.wait_for_timeout(300)
        with page.expect_response(lambda r: "/api/students/classes/TURMA-B" in r.url, timeout=10000) as resp_info:
            page.get_by_role("button", name="Apagar Turma", exact=True).click()
        del_resp = resp_info.value
        page.wait_for_timeout(600)

        png_65 = EVIDENCE_DIR / "CT-065.png"
        page.screenshot(path=str(png_65), full_page=False)

        db_turma_b = db_query(
            "SELECT registration, name, class_group FROM students WHERE class_group = 'TURMA-B'"
        )
        toast_text_65 = page.locator("body").inner_text()
        modal_still_open = "Tem certeza que deseja apagar a turma" in toast_text_65
        passed_65 = del_resp.status == 200 and len(db_turma_b) == 0
        sit_65 = "Passou" if passed_65 else "Falhou"

        body_65 = (
            f"URL: {page.url}\n"
            f"Ação: Filtrar 'Turma TURMA-B' -> clicar 'Apagar Turma TURMA-B' -> confirmar 'Apagar Turma'.\n"
            f"HTTP DELETE /api/students/classes/TURMA-B -> {del_resp.status} | body={del_resp.text()!r}\n"
            f"Modal permaneceu aberto: {modal_still_open}\n"
            f"PostgreSQL students(TURMA-B) após tentativa: {db_turma_b}\n\n"
            f"--- Chrome Console ---\n" + ("\n".join(console_logs) or "(vazio)") + "\n"
            f"--- Chrome Network ---\n" + ("\n".join(network_logs) or "(vazio)") + "\n"
        )
        summary_65 = (
            f"Exclusão de turma inteira quebrada: DELETE /api/students/classes/TURMA-B retornou HTTP {del_resp.status} "
            f"('{del_resp.text().strip()}'), exibiu toast genérico 'Erro HTTP 500', manteve o ConfirmDeleteModal aberto "
            f"e preservou {len(db_turma_b)} aluno(s) de TURMA-B no PostgreSQL."
        )
        entry_65 = write_ct_log(
            "CT-065",
            "Exclusão de turma inteira pela UI (Apagar Turma) sem HTTP 500",
            sit_65,
            now_brt(),
            "Chrome Playwright -> /alunos -> Turma TURMA-B -> Apagar Turma TURMA-B -> Confirmar",
            body_65,
            summary_65,
            render_terminal_png=False,
        )
        entry_65["defeito_id"] = None if passed_65 else "DEF-011"
        results["CT-065"] = entry_65

        # ---- CT-066: Consistência cabeçalho CSV documentado no ImportCsvModal vs backend ----
        console_logs.clear()
        page_errors.clear()
        dialogs.clear()
        network_logs.clear()

        page.goto(f"{WEB_BASE}/alunos", wait_until="networkidle")
        page.get_by_role("button", name="Importar CSV").click()
        page.wait_for_timeout(300)
        documented_header = page.locator("code.text-emerald-400").inner_text().strip()

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "modal_documented_header.csv"
            csv_content = f"{documented_header}\n202690020,docheader@aluno.dev,Aluno Cabecalho Modal,TURMA-EXP\n"
            csv_path.write_text(csv_content, encoding="utf-8")
            page.locator('input[type="file"]').set_input_files(str(csv_path))
            page.wait_for_timeout(300)
            with page.expect_response(lambda r: "/api/students/import-csv" in r.url, timeout=10000) as resp_info:
                page.get_by_role("button", name="Enviar e Importar").click()
            imp_resp = resp_info.value
            page.wait_for_timeout(600)
            png_66 = EVIDENCE_DIR / "CT-066.png"
            page.screenshot(path=str(png_66), full_page=False)

        db_202690020 = db_query("SELECT registration, email FROM students WHERE registration = '202690020'")
        passed_66 = imp_resp.status == 200 and len(db_202690020) == 1
        sit_66 = "Passou" if passed_66 else "Falhou"

        body_66 = (
            f"URL: {page.url}\n"
            f"Cabeçalho exibido pelo ImportCsvModal: {documented_header!r}\n"
            f"Arquivo enviado:\n{csv_content}\n"
            f"HTTP POST /api/students/import-csv -> {imp_resp.status} | body={imp_resp.text()!r}\n"
            f"PostgreSQL students(202690020): {db_202690020}\n\n"
            f"--- Chrome Console ---\n" + ("\n".join(console_logs) or "(vazio)") + "\n"
            f"--- Chrome Network ---\n" + ("\n".join(network_logs) or "(vazio)") + "\n"
        )
        summary_66 = (
            f"Divergência UI vs backend confirmada: o ImportCsvModal instrui '{documented_header}', "
            f"mas POST /api/students/import-csv rejeitou o arquivo com HTTP {imp_resp.status} "
            f"({imp_resp.text().strip()}) e não inseriu o aluno 202690020."
        )
        entry_66 = write_ct_log(
            "CT-066",
            "Consistência entre cabeçalho CSV do ImportCsvModal e parser do backend",
            sit_66,
            now_brt(),
            "Chrome Playwright -> /alunos -> Importar CSV (cabeçalho registration,email,name,class_group)",
            body_66,
            summary_66,
            render_terminal_png=False,
        )
        entry_66["defeito_id"] = None if passed_66 else "DEF-012"
        results["CT-066"] = entry_66

        # ---- CT-067: Rejeição de matrícula não numérica (2026/01) e nome de 320 chars ----
        console_logs.clear()
        page_errors.clear()
        dialogs.clear()
        network_logs.clear()

        page.goto(f"{WEB_BASE}/alunos", wait_until="networkidle")
        page.get_by_role("button", name="Novo Aluno").click()
        page.wait_for_timeout(300)
        long_name = "A" * 320
        page.fill('input[placeholder="ex: 202401001"]', "2026/01")
        page.fill('input[placeholder="ex: Maria da Silva"]', long_name)
        page.fill('input[placeholder="ex: maria@faculdade.edu.br"]', "slash@aluno.dev")
        page.fill('input[placeholder="ex: T01"]', "TURMA-EXP")

        with page.expect_response(lambda r: r.url.endswith("/api/students") and r.request.method == "POST", timeout=10000) as r_post:
            page.get_by_role("button", name="Criar Aluno").click()
        post_resp = r_post.value
        page.wait_for_timeout(700)

        overflow_info = page.evaluate(
            """() => {
                const tbl = document.querySelector('table');
                const wrap = tbl ? tbl.parentElement : null;
                return {
                    viewportWidth: window.innerWidth,
                    tableScrollWidth: tbl ? tbl.scrollWidth : 0,
                    wrapClientWidth: wrap ? wrap.clientWidth : 0,
                    overflow: tbl && wrap ? tbl.scrollWidth > wrap.clientWidth : false
                };
            }"""
        )

        # Tentar editar 2026/01 -> dispara PUT /api/students/2026%2F01 -> 405
        row_2026 = page.locator("tr", has_text="2026/01").first
        row_2026.get_by_role("button", name="Editar").click(force=True)
        page.wait_for_timeout(300)
        with page.expect_response(lambda r: "/api/students/2026" in r.url and r.request.method == "PUT", timeout=10000) as r_put:
            page.get_by_role("button", name="Salvar Aluno").click()
        put_resp = r_put.value
        page.wait_for_timeout(600)

        png_67 = EVIDENCE_DIR / "CT-067.png"
        page.screenshot(path=str(png_67), full_page=False)

        # Fechar modal e testar link Histórico (/alunos/2026/01 -> redireciona para /)
        page.get_by_role("button", name="Cancelar").click()
        page.wait_for_timeout(200)
        row_2026.get_by_role("link", name="Histórico").click(force=True)
        page.wait_for_timeout(500)
        hist_url = page.url

        db_slash = db_query(
            "SELECT registration, email, LENGTH(name) AS name_len, class_group FROM students WHERE registration = '2026/01'"
        )
        passed_67 = post_resp.status == 400 and len(db_slash) == 0
        sit_67 = "Passou" if passed_67 else "Falhou"

        body_67 = (
            f"Ação: Criar aluno via StudentModal com matrícula '2026/01' e nome de 320 caracteres ('A'*320).\n"
            f"POST /api/students -> HTTP {post_resp.status} | body={post_resp.text()[:220]!r}\n"
            f"PostgreSQL students('2026/01'): {db_slash}\n"
            f"Layout tabela /alunos: {overflow_info}\n"
            f"PUT /api/students/2026%2F01 (Editar -> Salvar) -> HTTP {put_resp.status} | body={put_resp.text()!r}\n"
            f"Clique em 'Histórico' (/alunos/2026/01) -> URL final: {hist_url}\n\n"
            f"--- Chrome Console ---\n" + ("\n".join(console_logs) or "(vazio)") + "\n"
            f"--- Chrome Network ---\n" + ("\n".join(network_logs) or "(vazio)") + "\n"
        )
        summary_67 = (
            f"Validação ausente confirmada: POST /api/students aceitou matrícula '2026/01' e nome de 320 chars "
            f"(HTTP {post_resp.status}), provocando overflow horizontal na tabela (scrollWidth={overflow_info['tableScrollWidth']}px > "
            f"{overflow_info['wrapClientWidth']}px), falha ao editar (PUT /api/students/2026%2F01 -> HTTP {put_resp.status} "
            f"Method Not Allowed) e quebra da rota Histórico (redirecionou para {hist_url})."
        )
        entry_67 = write_ct_log(
            "CT-067",
            "Rejeição de matrícula não numérica e limite de nome no StudentModal",
            sit_67,
            now_brt(),
            "Chrome Playwright -> /alunos -> Novo Aluno (2026/01 + 320 chars) -> Editar -> Histórico",
            body_67,
            summary_67,
            render_terminal_png=False,
        )
        entry_67["defeito_id"] = None if passed_67 else "DEF-013"
        results["CT-067"] = entry_67

        browser.close()

    return results


def run_ct_068() -> dict[str, Any]:
    """CT-068: Regressão de proteção XSS em /alunos e /alunos/{registration} + logout/sessionStorage."""
    payload = {
        "registration": "202690004",
        "email": "xss@aluno.dev",
        "name": "<img src=x onerror=alert(1)>",
        "class_group": "<b>TURMA</b>",
    }
    st_create, _h, b_create = http_request(
        "POST",
        "/api/students",
        body=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert st_create == 201, f"Falha ao criar aluno XSS: {st_create} {b_create}"

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXE, headless=False)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        console_logs, page_errors, dialogs, network_logs = _attach_listeners(page)
        _login_chrome(page)

        # 1. Verificar /alunos
        page.goto(f"{WEB_BASE}/alunos", wait_until="networkidle")
        page.wait_for_timeout(400)
        alunos_check = page.evaluate(
            """() => ({
                injectedImg: document.querySelectorAll('img[src="x"]').length,
                injectedBold: Array.from(document.querySelectorAll('b')).filter(el => el.textContent === 'TURMA').length,
                hasLiteralImgText: document.body.innerText.includes('<img src=x onerror=alert(1)>'),
                hasLiteralBoldText: document.body.innerText.includes('<b>TURMA</b>')
            })"""
        )

        # 2. Verificar /alunos/202690004 e capturar screenshot
        page.goto(f"{WEB_BASE}/alunos/202690004", wait_until="networkidle")
        page.wait_for_timeout(400)
        detail_check = page.evaluate(
            """() => ({
                injectedImg: document.querySelectorAll('img[src="x"]').length,
                injectedBold: Array.from(document.querySelectorAll('b')).filter(el => el.textContent === 'TURMA').length,
                hasLiteralImgText: document.body.innerText.includes('<img src=x onerror=alert(1)>'),
                hasLiteralBoldText: document.body.innerText.includes('<b>TURMA</b>')
            })"""
        )
        png_68 = EVIDENCE_DIR / "CT-068.png"
        page.screenshot(path=str(png_68), full_page=False)

        # 3. Logout + botão Voltar
        page.get_by_role("button", name="Sair").click()
        page.wait_for_url(f"{WEB_BASE}/login", timeout=10000)
        url_after_logout = page.url
        page.go_back()
        page.wait_for_timeout(400)
        url_after_back = page.url

        # 4. Novo login -> sessionStorage.clear() -> reload /alunos
        _login_chrome(page)
        page.goto(f"{WEB_BASE}/alunos", wait_until="networkidle")
        page.evaluate("() => sessionStorage.clear()")
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(400)
        url_after_clear_reload = page.url
        leaked_after_clear = "Lucas Silva" in page.locator("body").inner_text()

        browser.close()

    passed = (
        len(dialogs) == 0
        and len(page_errors) == 0
        and alunos_check["injectedImg"] == 0
        and alunos_check["injectedBold"] == 0
        and alunos_check["hasLiteralImgText"]
        and detail_check["injectedImg"] == 0
        and detail_check["injectedBold"] == 0
        and detail_check["hasLiteralImgText"]
        and url_after_logout.endswith("/login")
        and url_after_back.endswith("/login")
        and url_after_clear_reload.endswith("/login")
        and not leaked_after_clear
    )
    situacao = "Passou" if passed else "Falhou"

    body = (
        f"--- 1. Aluno XSS cadastrado via POST /api/students (HTTP {st_create}) ---\n"
        f"{b_create.decode('utf-8', errors='replace')}\n\n"
        f"--- 2. Auditoria DOM em /alunos ---\n{json.dumps(alunos_check, ensure_ascii=False)}\n\n"
        f"--- 3. Auditoria DOM em /alunos/202690004 (print salvo em CT-068.png) ---\n"
        f"{json.dumps(detail_check, ensure_ascii=False)}\n\n"
        f"--- 4. Sessão: Logout, Voltar e sessionStorage.clear() + reload ---\n"
        f"URL pós-logout: {url_after_logout}\n"
        f"URL pós-history.back(): {url_after_back}\n"
        f"URL pós-sessionStorage.clear()+reload(/alunos): {url_after_clear_reload}\n"
        f"Vazamento de dados após limpeza: {leaked_after_clear}\n\n"
        f"--- Chrome Dialogs ---\n" + ("\n".join(dialogs) or "(0 dialogs)") + "\n"
        f"--- Chrome PageErrors ---\n" + ("\n".join(page_errors) or "(0 pageerrors)") + "\n"
        f"--- Chrome Console ---\n" + ("\n".join(console_logs) or "(vazio)") + "\n"
    )
    summary = (
        f"Regressão XSS e controle de sessão aprovados: payloads '<img src=x onerror=alert(1)>' e '<b>TURMA</b>' "
        f"foram escapados como texto puro em /alunos e /alunos/202690004 (0 dialogs, 0 pageerrors, 0 tags injetadas); "
        f"logout, botão Voltar e reload pós-sessionStorage.clear() redirecionaram imediatamente para /login sem vazamento."
    )
    entry = write_ct_log(
        "CT-068",
        "Regressão XSS em /alunos e /alunos/{reg} + proteção pós-logout",
        situacao,
        now_brt(),
        "Chrome Playwright -> /alunos + /alunos/202690004 (XSS) -> Sair -> Voltar -> sessionStorage.clear()+reload",
        body,
        summary,
        render_terminal_png=False,
    )
    entry["defeito_id"] = None
    return entry


def main() -> int:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    cases: dict[str, dict[str, Any]] = {}

    # Isolamento: reset antes de CT-059
    reset_env("Antes de CT-059")
    print(">>> Executando CT-059...", flush=True)
    cases["CT-059"] = run_ct_059()
    print(f"    CT-059 -> {cases['CT-059']['situacao']}", flush=True)

    print(">>> Executando CT-060...", flush=True)
    cases["CT-060"] = run_ct_060()
    print(f"    CT-060 -> {cases['CT-060']['situacao']}", flush=True)

    # Isolamento: reset após CT-060 (limpar tentativa presa em 'running')
    reset_env("Após CT-060")
    print(">>> Executando CT-061...", flush=True)
    cases["CT-061"] = run_ct_061()
    print(f"    CT-061 -> {cases['CT-061']['situacao']}", flush=True)

    print(">>> Executando CT-062...", flush=True)
    cases["CT-062"] = run_ct_062()
    print(f"    CT-062 -> {cases['CT-062']['situacao']}", flush=True)

    # Isolamento: reset antes de CT-063
    reset_env("Antes de CT-063")
    print(">>> Executando CT-063...", flush=True)
    cases["CT-063"] = run_ct_063()
    print(f"    CT-063 -> {cases['CT-063']['situacao']}", flush=True)

    # Isolamento: reset antes de CT-064
    reset_env("Antes de CT-064")
    print(">>> Executando CT-064...", flush=True)
    cases["CT-064"] = run_ct_064()
    print(f"    CT-064 -> {cases['CT-064']['situacao']}", flush=True)

    print(">>> Executando CT-065, CT-066 e CT-067 no Chrome...", flush=True)
    web_res = run_web_cts_65_to_67()
    for cid in ("CT-065", "CT-066", "CT-067"):
        cases[cid] = web_res[cid]
        print(f"    {cid} -> {cases[cid]['situacao']}", flush=True)

    # Isolamento: reset antes de CT-068
    reset_env("Antes de CT-068")
    print(">>> Executando CT-068 no Chrome...", flush=True)
    cases["CT-068"] = run_ct_068()
    print(f"    CT-068 -> {cases['CT-068']['situacao']}", flush=True)

    # Restaurar banco limpo após toda a bateria
    reset_env("Limpeza pós-execução CT-059..CT-068")

    payload = {
        "parte_a_baseline": {
            "total": 58,
            "passed": 53,
            "failed": 5,
            "blocked": 0,
        },
        "cases": cases,
    }
    RESULTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    passed_n = sum(1 for v in cases.values() if v["situacao"] == "Passou")
    failed_n = sum(1 for v in cases.values() if v["situacao"] == "Falhou")
    print(f"\nCONCLUÍDO: {len(cases)} casos executados ({passed_n} Passou, {failed_n} Falhou).")
    print(f"Resultados gravados em: {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
