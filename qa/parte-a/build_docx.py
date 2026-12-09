from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
import yaml

QA_DIR = Path(__file__).resolve().parent
CASOS_PATH = QA_DIR / "casos.yaml"
RESULTS_PATH = QA_DIR / "resultados.json"
OUT_DOCX = QA_DIR / "casos-de-teste.docx"
OUT_MD = QA_DIR / "casos-de-teste.md"
OUT_DEFECTS = QA_DIR / "defeitos.md"

DEFECT_CATALOG: dict[str, dict[str, str]] = {
    "DEF-001": {
        "titulo": "Sandbox encerra execução com TimeoutError aos 5 s (e 0.5 vCPU) em vez dos 10 s (e 1 vCPU) especificados",
        "origem": "CT-028",
        "requisito": "RN11, RNF03, D03",
        "severidade": "Alta (S2 / P2)",
        "passos": (
            "1. Restaurar o ambiente com `uv run python seed.py --reset`.\n"
            "2. Iniciar a unidade `unit-01` com `unicode start unit-01` (aluna 202601004).\n"
            "3. Editar `solution.py` com solução correta precedida por `import time; time.sleep(9)`.\n"
            "4. Submeter via `unicode submit <slug>` com a configuração padrão do commit `4d99ccd`."
        ),
        "esperado": "Conforme RNF03/D03 (limite de 10 s e 1 vCPU), a execução de 9 s deveria concluir normalmente e aprovar a submissão.",
        "causa_tecnica": "Em `src/unicode/config.py`, `sandbox_timeout_seconds` está definido como `5` e `sandbox_cpus` como `0.5`; além disso, `timeout_seconds` de `question.yaml` não é repassado ao `DockerSandboxRunner`.",
    },
    "DEF-002": {
        "titulo": "DELETE /api/students/{registration} retorna HTTP 500 (InsufficientPrivilege em sessions) no PostgreSQL real",
        "origem": "CT-055",
        "requisito": "RF08, PM06",
        "severidade": "Crítica (S1 / P1)",
        "passos": (
            "1. Restaurar o ambiente com `uv run python seed.py --reset` e subir `unicode-web` conectado ao PostgreSQL real.\n"
            "2. Criar um aluno via `POST /api/students` (ex.: `202688001`) com Basic Auth do professor.\n"
            "3. Executar `DELETE /api/students/202688001` com Basic Auth do professor."
        ),
        "esperado": "HTTP 200 OK com `{\"deleted\": true, \"registration\": \"202688001\"}` e exclusão do aluno.",
        "causa_tecnica": "A migration `0003_panel_write_permissions.py` concedeu `DELETE` na tabela `sessions` para a role `unicode_panel`, mas sem `SELECT` na coluna `student_registration` usada na cláusula `WHERE` de `DELETE FROM sessions WHERE student_registration = %s`.",
    },
    "DEF-003": {
        "titulo": "Comando `unicode view` especificado em RF03 não existe na CLI do aluno",
        "origem": "CT-016",
        "requisito": "RF03",
        "severidade": "Média (S3 / P3)",
        "passos": (
            "1. Abrir sessão válida para o aluno `202601001`.\n"
            "2. Executar `unicode --help` e `unicode view soma-dois-numeros`."
        ),
        "esperado": "Comando `unicode view <questao>` disponível para consultar enunciado conforme descrito no RF03.",
        "causa_tecnica": "A CLI `src/unicode/cli_student.py` implementa apenas `start`, `status`, `submit` e `test`; o enunciado fica apenas no arquivo local `README.md` do workspace.",
    },
    "DEF-004": {
        "titulo": "Aluno com matrícula trancada (202601099 / Marcos Lima) ausente do seed.py e sem coluna de status/bloqueio no banco",
        "origem": "CT-006",
        "requisito": "RF01, RN01, D05",
        "severidade": "Média (S3 / P3)",
        "passos": (
            "1. Executar `uv run python seed.py --reset`.\n"
            "2. Consultar `SELECT * FROM students WHERE registration = '202601099'` e as colunas da tabela `students`.\n"
            "3. Tentar login via `unicode-login` com `marcos.lima@aluno.dev` / `202601099`."
        ),
        "esperado": "Existência do perfil `202601099` no seed com mecanismo explícito de bloqueio para matrícula trancada (D05).",
        "causa_tecnica": "A tabela `students` possui apenas `(registration, email, name, class_group, created_at)` sem coluna de status/ativo, e `seed.py` não insere `202601099`. O login falha apenas por usuário inexistente.",
    },
    "DEF-005": {
        "titulo": "Build da imagem Docker `docker/aluno-shell/Dockerfile` falha por ausência do arquivo README.md",
        "origem": "CT-034",
        "requisito": "RF01, RNF01, RNF02",
        "severidade": "Crítica (S1 / P1)",
        "passos": (
            "1. Na raiz do repositório (commit `4d99ccd`), executar `docker build -t unicode-aluno-shell -f docker/aluno-shell/Dockerfile .`."
        ),
        "esperado": "Construção bem-sucedida da imagem `unicode-aluno-shell` (exit 0) para isolar cada sessão SSH de aluno.",
        "causa_tecnica": "`docker/aluno-shell/Dockerfile` copia apenas `pyproject.toml` e `CLAUDE.md` para `/opt/unicode/`, mas `pyproject.toml` declara `readme = \"README.md\"`, causando `OSError: Readme file does not exist: README.md` durante o `pip install`.",
    },
}


def set_cell_shading(cell: Any, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tc_pr.append(shd)


def set_table_borders(table: Any, color: str = "B8CCE4") -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tbl_pr.append(borders)


def add_hyperlink(paragraph: Any, text: str, url: str) -> None:
    part = paragraph.part
    r_id = part.relate_to(
        url,
        docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK,
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")
    r_color = OxmlElement("w:color")
    r_color.set(qn("w:val"), "1155CC")
    r_u = OxmlElement("w:u")
    r_u.set(qn("w:val"), "single")
    r_sz = OxmlElement("w:sz")
    r_sz.set(qn("w:val"), "19")
    r_pr.append(r_color)
    r_pr.append(r_u)
    r_pr.append(r_sz)
    new_run.append(r_pr)

    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def build_docx(cases: list[dict[str, Any]], results: dict[str, Any]) -> None:
    doc = docx.Document()
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    title = doc.add_heading("5.5 Catálogo Completo de Casos de Teste (Parte A)", level=2)
    title.runs[0].font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)

    total = len(cases)
    passed = sum(1 for c in cases if results[c["id"]]["situacao"] == "Passou")
    failed = sum(1 for c in cases if results[c["id"]]["situacao"] == "Falhou")
    blocked = sum(1 for c in cases if results[c["id"]]["situacao"] == "Bloqueado")
    dates = sorted(results[c["id"]]["executed_at"] for c in cases)

    intro = doc.add_paragraph(
        f"Execução caixa-preta em nível de sistema realizada em ambiente local sobre o commit congelado 4d99ccd "
        f"(sem alteração do código da aplicação), entre {dates[0]} e {dates[-1]}."
    )
    intro.paragraph_format.space_after = Pt(6)

    # Tabela resumo
    sum_table = doc.add_table(rows=2, cols=5)
    sum_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(sum_table)
    headers = ["Total de Casos", "Passou", "Falhou (Defeitos)", "Bloqueado", "Commit Testado"]
    values = [str(total), str(passed), str(failed), str(blocked), "4d99ccd"]
    for i, (h, v) in enumerate(zip(headers, values)):
        c0 = sum_table.cell(0, i)
        set_cell_shading(c0, "2F5597")
        p0 = c0.paragraphs[0]
        r0 = p0.add_run(h)
        r0.bold = True
        r0.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        r0.font.size = Pt(9.5)

        c1 = sum_table.cell(1, i)
        p1 = c1.paragraphs[0]
        r1 = p1.add_run(v)
        r1.bold = True
        r1.font.size = Pt(10)

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    current_block = None
    for c in cases:
        if c["bloco"] != current_block:
            current_block = c["bloco"]
            bh = doc.add_heading(current_block, level=3)
            bh.runs[0].font.color.rgb = RGBColor(0x2F, 0x55, 0x97)

        res = results[c["id"]]
        passos_txt = "\n".join(f"{i}. {step}" for i, step in enumerate(c["passos"], start=1))
        obtido_txt = f"[{res['executed_at']}] {res['resultado_obtido']}"
        if res.get("defeito_id"):
            obtido_txt += f" (Registrado em {res['defeito_id']})"

        rows_data = [
            ("ID", c["id"]),
            ("Requisito", ", ".join(c["requisitos"])),
            ("Título", c["titulo"]),
            ("Técnica", c["tecnica"]),
            ("Pré-condições", c["pre_condicoes"]),
            ("Passos / entrada", passos_txt),
            ("Resultado esperado", c["resultado_esperado"]),
            ("Resultado obtido", obtido_txt),
            ("Situação", res["situacao"]),
            ("Evidência", None),
        ]

        tbl = doc.add_table(rows=len(rows_data) + 1, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        set_table_borders(tbl)

        # Cabeçalho da tabela no modelo oficial
        hdr_labels = ("Campo", f"Detalhamento ({c['id']})")
        for idx, text in enumerate(hdr_labels):
            cell = tbl.cell(0, idx)
            cell.width = Inches(1.6 if idx == 0 else 5.4)
            set_cell_shading(cell, "2F5597")
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(text)
            r.bold = True
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            r.font.size = Pt(9.5)

        for row_idx, (field, val) in enumerate(rows_data, start=1):
            c_left = tbl.cell(row_idx, 0)
            c_right = tbl.cell(row_idx, 1)
            c_left.width = Inches(1.6)
            c_right.width = Inches(5.4)
            if row_idx % 2 == 0:
                set_cell_shading(c_left, "EEF3FA")
                set_cell_shading(c_right, "EEF3FA")
            else:
                set_cell_shading(c_left, "F7F9FC")

            pl = c_left.paragraphs[0]
            pl.paragraph_format.space_before = Pt(2)
            pl.paragraph_format.space_after = Pt(2)
            rl = pl.add_run(field)
            rl.bold = True
            rl.font.size = Pt(9.5)

            pr = c_right.paragraphs[0]
            pr.paragraph_format.space_before = Pt(2)
            pr.paragraph_format.space_after = Pt(2)
            if field == "Evidência":
                add_hyperlink(pr, f"Print ({c['id']}.png)", res["evidencia_png"])
                pr.add_run("  |  ").font.size = Pt(9.5)
                add_hyperlink(pr, f"Log bruto ({c['id']}.log)", res["evidencia_log"])
            else:
                rr = pr.add_run(val or "")
                rr.font.size = Pt(9.5)
                if field == "Situação":
                    rr.bold = True
                    if val == "Passou":
                        rr.font.color.rgb = RGBColor(0x1B, 0x7A, 0x3D)
                    elif val == "Falhou":
                        rr.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
                    else:
                        rr.font.color.rgb = RGBColor(0xB4, 0x5F, 0x06)

        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_before = Pt(0)
        spacer.paragraph_format.space_after = Pt(6)

    doc.save(OUT_DOCX)


def build_markdown(cases: list[dict[str, Any]], results: dict[str, Any]) -> None:
    total = len(cases)
    passed = sum(1 for c in cases if results[c["id"]]["situacao"] == "Passou")
    failed = sum(1 for c in cases if results[c["id"]]["situacao"] == "Falhou")
    blocked = sum(1 for c in cases if results[c["id"]]["situacao"] == "Bloqueado")

    lines = [
        "# Parte A — Catálogo Completo de Casos de Teste (UniCode)",
        "",
        f"- **Commit testado:** `4d99ccd`",
        f"- **Resumo:** **{total}** casos executados — **{passed} Passou**, **{failed} Falhou**, **{blocked} Bloqueado**.",
        "",
    ]

    current_block = None
    for c in cases:
        if c["bloco"] != current_block:
            current_block = c["bloco"]
            lines.append(f"## {current_block}")
            lines.append("")

        res = results[c["id"]]
        passos_md = "<br>".join(f"{i}. {step}" for i, step in enumerate(c["passos"], start=1))
        obtido = f"[{res['executed_at']}] {res['resultado_obtido']}"
        if res.get("defeito_id"):
            obtido += f" ({res['defeito_id']})"
        ev = f"[Print ({c['id']}.png)]({res['evidencia_png']}) \\| [Log ({c['id']}.log)]({res['evidencia_log']})"

        lines.extend(
            [
                f"### {c['id']} — {c['titulo']}",
                "",
                "| Campo | Preenchimento |",
                "| :--- | :--- |",
                f"| **ID** | `{c['id']}` |",
                f"| **Requisito** | {', '.join(c['requisitos'])} |",
                f"| **Título** | {c['titulo']} |",
                f"| **Técnica** | {c['tecnica']} |",
                f"| **Pré-condições** | {c['pre_condicoes']} |",
                f"| **Passos / entrada** | {passos_md} |",
                f"| **Resultado esperado** | {c['resultado_esperado']} |",
                f"| **Resultado obtido** | {obtido} |",
                f"| **Situação** | **{res['situacao']}** |",
                f"| **Evidência** | {ev} |",
                "",
            ]
        )

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


def build_defects(cases: list[dict[str, Any]], results: dict[str, Any]) -> int:
    failed_cases = [c for c in cases if results[c["id"]]["situacao"] == "Falhou"]
    lines = [
        "# Registro de Defeitos Reais Encontrados — Parte A (UniCode)",
        "",
        "Fichas prontas no formato da **Seção 4.8 (Gestão de Defeitos)** para abertura como Issues em `https://github.com/LuizMatt/uni-code/issues`.",
        "",
        f"**Total de defeitos confirmados:** {len(failed_cases)} (commit `4d99ccd`, status: `Aberto para correção futura`).",
        "",
        "---",
        "",
    ]

    for c in failed_cases:
        res = results[c["id"]]
        def_id = res.get("defeito_id") or f"DEF-{c['id']}"
        meta = DEFECT_CATALOG.get(def_id, {})
        lines.extend(
            [
                f"## {def_id} · {meta.get('titulo', c['titulo'])}",
                "",
                f"- **Origem:** `{c['id']}`",
                f"- **Requisito violado:** {meta.get('requisito', ', '.join(c['requisitos']))}",
                f"- **Commit testado:** `4d99ccd`",
                f"- **Severidade / Prioridade:** {meta.get('severidade', 'Média (S3 / P3)')}",
                f"- **Status:** Aberto para correção futura",
                f"- **Data da evidência:** {res['executed_at']}",
                "",
                "**Passos para reproduzir (a partir do `seed.py`):**",
                meta.get("passos", "\n".join(f"{i}. {s}" for i, s in enumerate(c["passos"], start=1))),
                "",
                f"**Esperado:** {meta.get('esperado', c['resultado_esperado'])}",
                "",
                f"**Obtido:** {res['resultado_obtido']}",
                "",
                f"**Diagnóstico técnico:** {meta.get('causa_tecnica', 'Ver log da evidência.')}",
                "",
                f"**Evidências:** [Print ({c['id']}.png)]({res['evidencia_png']}) | [Log bruto ({c['id']}.log)]({res['evidencia_log']})",
                "",
                "---",
                "",
            ]
        )

    OUT_DEFECTS.write_text("\n".join(lines), encoding="utf-8")
    return len(failed_cases)


def main() -> int:
    cases = yaml.safe_load(CASOS_PATH.read_text(encoding="utf-8"))["cases"]
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    missing = [c["id"] for c in cases if c["id"] not in results]
    assert not missing, f"Casos sem resultado em resultados.json: {missing}"

    build_docx(cases, results)
    build_markdown(cases, results)
    n_defects = build_defects(cases, results)
    print(f"OK: gerados casos-de-teste.docx, casos-de-teste.md e defeitos.md ({len(cases)} casos, {n_defects} defeitos).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
