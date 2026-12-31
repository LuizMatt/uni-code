import os
import re
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Annotated

import typer

from unicode.config import get_settings
from unicode.daemon.client import (
    DaemonClient,
    DaemonClientError,
    DaemonConnectionError,
    DaemonRemoteError,
)
from unicode.models.assignment import QuestionStatus, QuestionView
from unicode.models.attempt import StudentFeedback
from unicode.models.question import SLUG_RE

app = typer.Typer(
    name="unicode",
    help="UniCode - Ferramenta de linha de comando do aluno.",
    add_completion=False,
)

_CODE_BLOCK_RE = re.compile(r"```(?:python|py)\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)

_STATE_LABELS: dict[str, str] = {
    "pending": "pendente",
    "passed": "aprovada",
    "exhausted": "esgotada",
    "replaced": "substituída",
}

_FEEDBACK_LABELS: dict[str, str] = {
    "passed": "APROVADA",
    "failed": "REPROVADA",
    "error": "ERRO",
}


class LocalContextError(Exception):
    """Raised when the local question folder or solution.py cannot be located."""


def _require_session_token() -> str:
    token = os.environ.get("UNICODE_SESSION", "").strip()
    if not token:
        typer.echo(
            "Erro: variável UNICODE_SESSION não definida (sessão não iniciada).",
            err=True,
        )
        raise typer.Exit(code=2)
    return token


def _validate_cli_identifier(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned or not SLUG_RE.fullmatch(cleaned):
        raise LocalContextError(
            f"{label} inválido: '{value}' "
            "(use apenas letras minúsculas, números e hifens)"
        )
    return cleaned


def _resolve_workspace_root(workspace_dir: Path) -> Path:
    return workspace_dir.resolve()


def _ensure_file_within_workspace(
    candidate: Path,
    workspace_root: Path,
    *,
    display_path: Path | str | None = None,
) -> Path:
    resolved = candidate.resolve()
    if not resolved.is_relative_to(workspace_root):
        label = display_path if display_path is not None else candidate
        raise LocalContextError(
            f"caminho '{label}' está fora da pasta de trabalho do aluno"
        )
    if not resolved.exists() or not resolved.is_file():
        label = display_path if display_path is not None else candidate
        raise LocalContextError(f"arquivo '{label}' não encontrado")
    return resolved


def _infer_parent_unit(question_dir: Path, workspace_root: Path) -> str | None:
    resolved_dir = question_dir.resolve()
    if not resolved_dir.is_relative_to(workspace_root):
        return None
    rel = resolved_dir.relative_to(workspace_root)
    if len(rel.parts) != 2:
        return None
    unit_name = rel.parts[0]
    if unit_name == "_archive" or unit_name.startswith(".") or not SLUG_RE.fullmatch(unit_name):
        return None
    return unit_name


def _find_confined_readme(
    question_dir: Path,
    workspace_root: Path,
    *,
    unit_code: str | None = None,
    question_slug: str | None = None,
) -> Path | None:
    candidates: list[Path] = [question_dir / "README.md"]
    if unit_code is not None and question_slug is not None:
        fallback = workspace_root / unit_code / question_slug / "README.md"
        if fallback != candidates[0]:
            candidates.append(fallback)

    for candidate in candidates:
        resolved = candidate.resolve()
        if not resolved.is_relative_to(workspace_root):
            raise LocalContextError(
                f"caminho '{candidate}' está fora da pasta de trabalho do aluno"
            )
        if resolved.exists() and resolved.is_file():
            return resolved
    return None


def resolve_local_question_identity(
    question_slug: str | None,
    unit_code: str | None,
    *,
    cwd: Path,
    workspace_dir: Path,
) -> tuple[str, str | None]:
    """Resolve and validate (question_slug, unit_code) from CLI arguments or workspace cwd."""
    workspace_root = _resolve_workspace_root(workspace_dir)
    validated_unit = (
        _validate_cli_identifier(unit_code, "código da unidade")
        if unit_code is not None
        else None
    )

    if question_slug is not None:
        validated_slug = _validate_cli_identifier(question_slug, "slug da questão")
        if validated_unit is not None:
            return (validated_slug, validated_unit)
        resolved_cwd = cwd.resolve()
        if resolved_cwd.is_relative_to(workspace_root):
            rel = resolved_cwd.relative_to(workspace_root)
            if len(rel.parts) == 2 and rel.parts[1] == validated_slug:
                return (validated_slug, _infer_parent_unit(resolved_cwd, workspace_root))
        return (validated_slug, None)

    resolved_cwd = cwd.resolve()
    if not resolved_cwd.is_relative_to(workspace_root):
        raise LocalContextError(
            "diretório atual está fora da pasta de trabalho do aluno; informe o slug da questão"
        )
    rel = resolved_cwd.relative_to(workspace_root)
    if len(rel.parts) != 2:
        raise LocalContextError(
            "informe o slug da questão ou execute o comando dentro da pasta da questão"
        )
    inferred_unit = _infer_parent_unit(resolved_cwd, workspace_root)
    if inferred_unit is None:
        raise LocalContextError(
            "informe o slug da questão ou execute o comando dentro da pasta da questão"
        )
    inferred_slug = _validate_cli_identifier(rel.parts[1], "slug da questão")
    return (inferred_slug, validated_unit or inferred_unit)


def resolve_local_question_files(
    question_slug: str | None,
    unit_code: str | None,
    file_path: Path | None,
    *,
    cwd: Path,
    workspace_dir: Path,
) -> tuple[str, str | None, Path, Path | None]:
    """Resolve (question_slug, unit_code, solution_path, readme_path) in student workspace."""
    workspace_root = _resolve_workspace_root(workspace_dir)
    validated_slug = (
        _validate_cli_identifier(question_slug, "slug da questão")
        if question_slug is not None
        else None
    )
    validated_unit = (
        _validate_cli_identifier(unit_code, "código da unidade")
        if unit_code is not None
        else None
    )

    if file_path is not None:
        anchored = file_path if file_path.is_absolute() else cwd / file_path
        resolved_file = _ensure_file_within_workspace(
            anchored,
            workspace_root,
            display_path=file_path,
        )
        if validated_slug is None:
            if resolved_file.parent == workspace_root:
                raise LocalContextError(
                    "informe o slug da questão ao usar '--arquivo' na raiz da pasta de trabalho"
                )
            inferred_slug = _validate_cli_identifier(
                resolved_file.parent.name, "slug da questão"
            )
        else:
            inferred_slug = validated_slug
        inferred_unit = (
            validated_unit
            if validated_unit is not None
            else _infer_parent_unit(resolved_file.parent, workspace_root)
        )
        readme_path = _find_confined_readme(
            resolved_file.parent,
            workspace_root,
            unit_code=inferred_unit,
            question_slug=inferred_slug,
        )
        return (inferred_slug, inferred_unit, resolved_file, readme_path)

    if validated_slug is None:
        resolved_cwd = cwd.resolve()
        if not resolved_cwd.is_relative_to(workspace_root):
            raise LocalContextError(
                "diretório atual está fora da pasta de trabalho do aluno; informe o slug da questão"
            )
        sol_here = resolved_cwd / "solution.py"
        resolved_sol = sol_here.resolve()
        if not resolved_sol.is_relative_to(workspace_root):
            raise LocalContextError(
                f"caminho '{sol_here}' está fora da pasta de trabalho do aluno"
            )
        if resolved_sol.exists() and resolved_sol.is_file():
            inferred_slug = _validate_cli_identifier(resolved_cwd.name, "slug da questão")
            inferred_unit = (
                validated_unit
                if validated_unit is not None
                else _infer_parent_unit(resolved_cwd, workspace_root)
            )
            readme_path = _find_confined_readme(
                resolved_cwd,
                workspace_root,
                unit_code=inferred_unit,
                question_slug=inferred_slug,
            )
            return (inferred_slug, inferred_unit, resolved_sol, readme_path)
        raise LocalContextError(
            "informe o slug da questão ou execute o comando dentro da pasta da questão"
        )

    candidates: list[tuple[Path, str | None]] = []
    resolved_cwd = cwd.resolve()
    cwd_in_ws = resolved_cwd.is_relative_to(workspace_root)

    if cwd_in_ws:
        if resolved_cwd.name == validated_slug:
            inferred = validated_unit or _infer_parent_unit(resolved_cwd, workspace_root)
            candidates.append((resolved_cwd / "solution.py", inferred))

        cwd_q_dir = resolved_cwd / validated_slug
        cwd_unit = validated_unit or _infer_parent_unit(cwd_q_dir, workspace_root)
        candidates.append((cwd_q_dir / "solution.py", cwd_unit))

    if validated_unit is not None:
        if cwd_in_ws:
            candidates.append(
                (resolved_cwd / validated_unit / validated_slug / "solution.py", validated_unit)
            )
        candidates.append(
            (workspace_root / validated_unit / validated_slug / "solution.py", validated_unit)
        )

    scan_bases = [workspace_root]
    if cwd_in_ws and resolved_cwd != workspace_root:
        scan_bases.insert(0, resolved_cwd)

    for base in scan_bases:
        if base.exists() and base.is_dir():
            for child in sorted(base.iterdir()):
                if (
                    child.is_dir()
                    and not child.name.startswith(".")
                    and child.name != "_archive"
                    and SLUG_RE.fullmatch(child.name)
                ):
                    if validated_unit is not None and child.name != validated_unit:
                        continue
                    cand = child / validated_slug / "solution.py"
                    candidates.append((cand, validated_unit or child.name))

    for sol_cand, u_cand in candidates:
        resolved_sol = sol_cand.resolve()
        if not resolved_sol.is_relative_to(workspace_root):
            raise LocalContextError(
                f"caminho '{sol_cand}' está fora da pasta de trabalho do aluno"
            )
        if resolved_sol.exists() and resolved_sol.is_file():
            readme_path = _find_confined_readme(
                resolved_sol.parent,
                workspace_root,
                unit_code=u_cand,
                question_slug=validated_slug,
            )
            return (validated_slug, u_cand, resolved_sol, readme_path)

    raise LocalContextError(
        f"arquivo 'solution.py' não encontrado para a questão '{validated_slug}'"
    )


def extract_readme_assert_blocks(readme_text: str) -> list[str]:
    """Extract ```python code blocks containing assert statements from README.md."""
    blocks: list[str] = []
    for match in _CODE_BLOCK_RE.finditer(readme_text):
        block = match.group(1).strip()
        if any(line.strip().startswith("assert ") for line in block.splitlines()):
            blocks.append(block)
    return blocks


def run_local_public_examples(
    solution_path: Path,
    readme_path: Path | None,
    *,
    workspace_dir: Path | None = None,
    timeout_seconds: int = 5,
) -> tuple[bool, int, str]:
    """Run public assert examples from README.md and any local test_*.py against solution.py."""
    workspace_root = _resolve_workspace_root(workspace_dir) if workspace_dir is not None else None
    if workspace_root is not None:
        resolved_solution = _ensure_file_within_workspace(solution_path, workspace_root)
    else:
        if not solution_path.exists() or not solution_path.is_file():
            raise LocalContextError(f"arquivo '{solution_path}' não encontrado")
        resolved_solution = solution_path

    blocks: list[str] = []
    if readme_path is not None:
        if workspace_root is not None:
            resolved_readme = readme_path.resolve()
            if not resolved_readme.is_relative_to(workspace_root):
                raise LocalContextError(
                    f"caminho '{readme_path}' está fora da pasta de trabalho do aluno"
                )
            if resolved_readme.exists() and resolved_readme.is_file():
                blocks = extract_readme_assert_blocks(
                    resolved_readme.read_text(encoding="utf-8")
                )
        elif readme_path.exists():
            blocks = extract_readme_assert_blocks(readme_path.read_text(encoding="utf-8"))

    assert_lines: list[str] = []
    for block in blocks:
        for line in block.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                assert_lines.append(stripped)

    local_test_files: list[Path] = []
    for p in sorted(resolved_solution.parent.glob("test_*.py")):
        if p.name == "test_eval.py":
            continue
        if workspace_root is not None:
            resolved_test = p.resolve()
            if not resolved_test.is_relative_to(workspace_root):
                raise LocalContextError(
                    f"caminho '{p}' está fora da pasta de trabalho do aluno"
                )
            if resolved_test.is_file():
                local_test_files.append(resolved_test)
        elif p.is_file():
            local_test_files.append(p)

    if not assert_lines and not local_test_files:
        return (
            False,
            0,
            "Nenhum exemplo público com 'assert' encontrado no README.md da questão.",
        )

    total_count = len(assert_lines) + len(local_test_files)
    tmp_dir = Path(tempfile.mkdtemp(prefix="unicode-local-test-"))
    try:
        shutil.copyfile(resolved_solution, tmp_dir / "solution.py")
        for test_file in local_test_files:
            shutil.copyfile(test_file, tmp_dir / test_file.name)

        env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "TEMP": str(tmp_dir),
            "TMP": str(tmp_dir),
            "PYTHONPATH": str(tmp_dir),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        outputs: list[str] = []
        all_ok = True

        if assert_lines:
            harness_lines = [
                "import sys",
                f"sys.path.insert(0, {str(tmp_dir)!r})",
                "import traceback",
                "try:",
                "    import solution",
                "    from solution import *",
                "except Exception as exc:",
                "    print(f'FALHOU ao importar solution.py: {type(exc).__name__}: {exc}')",
                "    sys.exit(1)",
                f"examples = {assert_lines!r}",
                "passed = 0",
                "for idx, stmt in enumerate(examples, 1):",
                "    try:",
                "        exec(stmt, globals())",
                "        passed += 1",
                "        print(f'  [OK] Exemplo {idx}: {stmt}')",
                "    except AssertionError:",
                "        print(f'  [FALHA] Exemplo {idx} falhou: {stmt}')",
                (
                    "        print("
                    "f'\\nResultado local: FALHOU ({passed}/{len(examples)} exemplos passaram)')"
                ),
                "        sys.exit(1)",
                "    except Exception as exc:",
                "        err_name = type(exc).__name__",
                "        print(f'  [ERRO] Exemplo {idx} ({stmt}) levantou {err_name}: {exc}')",
                (
                    "        print("
                    "f'\\nResultado local: FALHOU ({passed}/{len(examples)} exemplos passaram)')"
                ),
                "        sys.exit(1)",
                (
                    "print("
                    "f'\\nResultado local: PASSOU ({passed}/{len(examples)} "
                    "exemplos públicos passaram)')"
                ),
                "sys.exit(0)",
            ]
            harness_path = tmp_dir / "_run_examples.py"
            harness_path.write_text("\n".join(harness_lines) + "\n", encoding="utf-8")

            try:
                proc = subprocess.run(
                    [sys.executable, "-X", "utf8", "-I", str(harness_path)],
                    cwd=str(tmp_dir),
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return (
                    False,
                    total_count,
                    f"Resultado local: FALHOU (tempo limite de {timeout_seconds}s excedido)",
                )

            combined = (proc.stdout + ("\n" + proc.stderr if proc.stderr else "")).strip()
            if combined:
                outputs.append(combined)
            if proc.returncode != 0:
                all_ok = False

        if local_test_files and all_ok:
            try:
                proc_py = subprocess.run(
                    [
                        sys.executable,
                        "-X",
                        "utf8",
                        "-I",
                        "-m",
                        "pytest",
                        "-q",
                        "-p",
                        "no:cacheprovider",
                        *[p.name for p in local_test_files],
                    ],
                    cwd=str(tmp_dir),
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return (
                    False,
                    total_count,
                    f"Resultado local: FALHOU (tempo limite de {timeout_seconds}s excedido)",
                )

            py_combined = (
                proc_py.stdout + ("\n" + proc_py.stderr if proc_py.stderr else "")
            ).strip()
            if py_combined:
                outputs.append(py_combined)
            if proc_py.returncode == 0:
                outputs.append("Resultado local (pytest): PASSOU")
            else:
                all_ok = False
                outputs.append("Resultado local (pytest): FALHOU")

        return (all_ok, total_count, "\n".join(outputs).strip())
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def format_start_output(
    unit_code: str,
    created: bool,
    questions: list[QuestionStatus],
) -> str:
    header = (
        f"Unidade {unit_code} iniciada (novo sorteio realizado):"
        if created
        else f"Unidade {unit_code} (sorteio ativo recuperado):"
    )
    lines = [header]
    for q in questions:
        state_lbl = _STATE_LABELS.get(q.state, q.state)
        lines.append(
            f"  - {q.question_slug}: {q.question_title} "
            f"[{state_lbl}, tentativas restantes: {q.attempts_remaining}/3] "
            f"-> {q.unit_code}/{q.question_slug}/solution.py"
        )
    return "\n".join(lines)


def format_status_output(questions: list[QuestionStatus]) -> str:
    if not questions:
        return "Nenhuma questão sorteada até o momento. Use 'unicode start <unidade>' para iniciar."

    by_unit: dict[str, list[QuestionStatus]] = {}
    for q in questions:
        by_unit.setdefault(q.unit_code, []).append(q)

    blocks: list[str] = []
    headers = ("QUESTÃO", "TÍTULO", "ESTADO", "TENTATIVAS", "PONTOS")

    for u_code, items in by_unit.items():
        total_points = sum((item.points for item in items), Decimal("0.0"))
        rows: list[tuple[str, str, str, str, str]] = []
        for item in items:
            state_lbl = _STATE_LABELS.get(item.state, item.state)
            att_str = f"{item.attempts_used}/3 ({item.attempts_remaining})"
            rows.append(
                (
                    item.question_slug,
                    item.question_title,
                    state_lbl,
                    att_str,
                    f"{item.points:.1f}",
                )
            )
        widths = [len(h) for h in headers]
        for r in rows:
            for idx, val in enumerate(r):
                widths[idx] = max(widths[idx], len(val))
        fmt = "  ".join(f"{{:<{w}}}" for w in widths)
        unit_lines = [
            f"Unidade: {u_code} (Nota: {total_points:.1f} / 1.0)",
            fmt.format(*headers),
        ]
        for r in rows:
            unit_lines.append(fmt.format(*r))
        blocks.append("\n".join(unit_lines))

    return "\n\n".join(blocks)


def format_view_output(view: QuestionView) -> str:
    q = view.status
    state_lbl = _STATE_LABELS.get(q.state, q.state)
    att_str = f"{q.attempts_used}/3 (restantes: {q.attempts_remaining})"
    sep = "-" * 60
    header_lines = [
        f"Questão: {q.unit_code} / {q.question_slug} — {q.question_title}",
        f"Estado: {state_lbl} | Tentativas: {att_str} | Pontos: {q.points:.1f}",
        sep,
    ]
    body = view.statement.strip()
    if body:
        return "\n".join(header_lines) + "\n\n" + body
    return "\n".join(header_lines)


def format_submit_output(
    unit_code: str,
    question_slug: str,
    feedback: StudentFeedback,
) -> str:
    res_label = _FEEDBACK_LABELS.get(feedback.status, feedback.status.upper())
    state_label = _STATE_LABELS.get(feedback.assignment_state, feedback.assignment_state)
    lines = [
        f"Submissão: {unit_code} / {question_slug} (tentativa {feedback.attempt_number}/3)",
        f"  resultado:            {res_label}",
        f"  testes aprovados:     {feedback.tests_passed}/{feedback.tests_total}",
        f"  tentativas restantes: {feedback.attempts_remaining}",
        f"  estado da questão:    {state_label}",
        f"  pontos na questão:    {feedback.points:.1f}",
    ]
    if feedback.first_failed_test:
        lines.append(f"  primeiro teste falho: {feedback.first_failed_test}")
    if feedback.error_category:
        lines.append(f"  categoria do erro:    {feedback.error_category}")
    return "\n".join(lines)


def _handle_daemon_error(exc: DaemonClientError) -> None:
    if isinstance(exc, DaemonRemoteError):
        if exc.code == "auth_error":
            typer.echo(f"Erro de autenticação: {exc.message}", err=True)
            raise typer.Exit(code=2)
        typer.echo(f"Erro: {exc.message}", err=True)
        raise typer.Exit(code=1)
    if isinstance(exc, DaemonConnectionError):
        typer.echo(f"Erro de conexão com o servidor: {exc}", err=True)
        raise typer.Exit(code=2)
    typer.echo(f"Erro de comunicação: {exc}", err=True)
    raise typer.Exit(code=2)


@app.command("start")
def start_cmd(
    unidade: Annotated[
        str,
        typer.Argument(help="Código da unidade a iniciar (ex.: unit-01)."),
    ],
) -> None:
    """Realiza ou recupera o sorteio de questões da unidade e prepara a pasta."""
    token = _require_session_token()
    try:
        validated_unit = _validate_cli_identifier(unidade, "código da unidade")
    except LocalContextError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from None

    client = DaemonClient()
    try:
        created, questions = client.start_unit(token, validated_unit)
    except DaemonClientError as exc:
        _handle_daemon_error(exc)
        return

    typer.echo(format_start_output(validated_unit, created, questions))


@app.command("status")
def status_cmd(
    unidade: Annotated[
        str | None,
        typer.Option("--unidade", "-u", help="Filtrar por código da unidade."),
    ] = None,
) -> None:
    """Mostra questões sorteadas, tentativas usadas/restantes e pontuação."""
    token = _require_session_token()
    validated_unit: str | None = None
    if unidade is not None:
        try:
            validated_unit = _validate_cli_identifier(unidade, "código da unidade")
        except LocalContextError as exc:
            typer.echo(f"Erro: {exc}", err=True)
            raise typer.Exit(code=2) from None

    client = DaemonClient()
    try:
        questions = client.get_status(token, unit_code=validated_unit)
    except DaemonClientError as exc:
        _handle_daemon_error(exc)
        return

    typer.echo(format_status_output(questions))


@app.command("view")
def view_cmd(
    questao: Annotated[
        str | None,
        typer.Argument(help="Slug da questão (opcional se estiver dentro da pasta dela)."),
    ] = None,
    unidade: Annotated[
        str | None,
        typer.Option("--unidade", "-u", help="Código da unidade (opcional)."),
    ] = None,
) -> None:
    """Exibe no terminal o enunciado oficial da questão sorteada."""
    settings = get_settings()
    try:
        slug, inferred_unit = resolve_local_question_identity(
            questao,
            unidade,
            cwd=Path.cwd(),
            workspace_dir=settings.student_workspace_dir,
        )
    except LocalContextError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from None

    token = _require_session_token()
    client = DaemonClient()
    try:
        view = client.get_question_view(token, slug, unit_code=inferred_unit)
    except DaemonClientError as exc:
        _handle_daemon_error(exc)
        return

    typer.echo(format_view_output(view))


@app.command("submit")
def submit_cmd(
    questao: Annotated[
        str | None,
        typer.Argument(help="Slug da questão (opcional se estiver dentro da pasta dela)."),
    ] = None,
    unidade: Annotated[
        str | None,
        typer.Option("--unidade", "-u", help="Código da unidade (opcional)."),
    ] = None,
    arquivo: Annotated[
        Path | None,
        typer.Option("--arquivo", "-f", help="Caminho explícito do solution.py."),
    ] = None,
) -> None:
    """Envia solution.py ao daemon e avalia nos testes ocultos (consome 1 tentativa)."""
    token = _require_session_token()
    settings = get_settings()
    try:
        slug, inferred_unit, sol_path, _ = resolve_local_question_files(
            questao,
            unidade,
            arquivo,
            cwd=Path.cwd(),
            workspace_dir=settings.student_workspace_dir,
        )
    except LocalContextError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from None

    try:
        code = sol_path.read_text(encoding="utf-8")
    except Exception as exc:
        typer.echo(f"Erro ao ler '{sol_path}': {exc}", err=True)
        raise typer.Exit(code=2) from None

    if not code.strip():
        typer.echo("Erro: o arquivo solution.py está vazio.", err=True)
        raise typer.Exit(code=1)

    client = DaemonClient()
    try:
        resolved_unit, resolved_slug, feedback = client.submit(
            token,
            slug,
            code,
            unit_code=inferred_unit,
        )
    except DaemonClientError as exc:
        _handle_daemon_error(exc)
        return

    typer.echo(format_submit_output(resolved_unit, resolved_slug, feedback))
    if feedback.status != "passed":
        raise typer.Exit(code=1)


@app.command("test")
def test_cmd(
    questao: Annotated[
        str | None,
        typer.Argument(help="Slug da questão (opcional se estiver dentro da pasta dela)."),
    ] = None,
    unidade: Annotated[
        str | None,
        typer.Option("--unidade", "-u", help="Código da unidade (opcional)."),
    ] = None,
    arquivo: Annotated[
        Path | None,
        typer.Option("--arquivo", "-f", help="Caminho explícito do solution.py."),
    ] = None,
) -> None:
    """Roda apenas os exemplos públicos localmente (não consome tentativa)."""
    settings = get_settings()
    try:
        slug, _, sol_path, readme_path = resolve_local_question_files(
            questao,
            unidade,
            arquivo,
            cwd=Path.cwd(),
            workspace_dir=settings.student_workspace_dir,
        )
    except LocalContextError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from None

    typer.echo(
        f"Execução local de exemplos públicos para '{slug}' (não consome tentativa):"
    )
    try:
        ok, _, output = run_local_public_examples(
            sol_path,
            readme_path,
            workspace_dir=settings.student_workspace_dir,
        )
    except LocalContextError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=2) from None
    typer.echo(output)
    if not ok:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
