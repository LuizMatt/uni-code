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

QA_DIR = Path(__file__).resolve().parent
REPO_ROOT = QA_DIR.parents[1]
sys.path.insert(0, str(QA_DIR))

from matrix_core import MatrixBundle, MatrixRow, build_matrix_bundle  # noqa: E402

OUT_DOCX = QA_DIR / "matriz-rastreabilidade.docx"
OUT_MD = QA_DIR / "matriz-rastreabilidade.md"
OUT_JSON = QA_DIR / "resumo-cobertura.json"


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


def _format_cell(
    cell: Any,
    text: str,
    *,
    width: float,
    bold: bool = False,
    font_size: float = 8.5,
    color_rgb: RGBColor | None = None,
    fill_hex: str | None = None,
) -> None:
    cell.width = Inches(width)
    if fill_hex:
        set_cell_shading(cell, fill_hex)
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(1.5)
    p.paragraph_format.space_after = Pt(1.5)
    run = p.add_run(text)
    run.bold = bold
    run.font.name = "Calibri"
    run.font.size = Pt(font_size)
    if color_rgb is not None:
        run.font.color.rgb = color_rgb


def _coverage_label(row: MatrixRow) -> str:
    if row.cobertura == "Coberto":
        return "Coberto"
    return f"Não coberto: {row.justificativa}"


def _format_pct(pct: float) -> str:
    return f"{pct:.1f}%".replace(".", ",")


def _conformity_sentence(bundle: MatrixBundle) -> tuple[str, list[str]]:
    reqs_with_defects = [r for r in bundle.rows if r.defects]
    reqs_clean = len(bundle.rows) - len(reqs_with_defects)
    summary = (
        f"Nos {bundle.total_cts} casos de teste executados (Partes A e B, commit "
        f"{bundle.metadata.get('commit_testado', '4d99ccd')}), {bundle.passed_cts} passaram, "
        f"{bundle.failed_cts} falharam e {bundle.blocked_cts} ficaram bloqueados, originando "
        f"{len(bundle.defects)} defeitos registrados (DEF-001 a DEF-015 — sendo 13 via CTs e "
        f"2 exclusivos das sessões exploratórias SE-01/SE-02). Dos {len(bundle.rows)} requisitos "
        f"principais, {reqs_clean} não registraram defeitos e {len(reqs_with_defects)} tiveram "
        f"ao menos um defeito aberto:"
    )
    items = [f"{r.id} ({', '.join(r.defects)})" for r in reqs_with_defects]
    return summary, items


def build_docx(bundle: MatrixBundle) -> None:
    doc = docx.Document()
    for section in doc.sections:
        section.top_margin = Inches(0.65)
        section.bottom_margin = Inches(0.65)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(9.5)

    # Título principal (Seção 7 · Parte C)
    h1 = doc.add_heading("7. Matriz de Rastreabilidade (Parte C)", level=1)
    h1.runs[0].font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)

    intro = doc.add_paragraph(
        f"Esta seção cruza todos os {bundle.total_geral.total} itens da especificação do UniCode "
        f"(RF01–RF08, RN01–RN15, RNF01–RNF06 e PM01–PM11) com os {bundle.total_cts} casos de teste "
        f"executados (CT-001 a CT-068), as 2 sessões exploratórias (SE-01 e SE-02) e os testes de "
        f"carga e stress no JMeter (Parte D), sobre o commit congelado "
        f"{bundle.metadata.get('commit_testado', '4d99ccd')}."
    )
    intro.paragraph_format.space_after = Pt(5)

    # Tabela 1: Matriz principal (4 colunas oficiais do modelo MedAgenda)
    widths_main = (0.75, 2.95, 2.50, 1.00)
    headers_main = ("Requisito", "Descrição resumida", "Casos de teste", "Cobertura")
    tbl = doc.add_table(rows=1 + len(bundle.rows), cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)

    for col_idx, (title, w) in enumerate(zip(headers_main, widths_main, strict=True)):
        _format_cell(
            tbl.cell(0, col_idx),
            title,
            width=w,
            bold=True,
            font_size=9.0,
            color_rgb=RGBColor(0xFF, 0xFF, 0xFF),
            fill_hex="2F5597",
        )

    for row_idx, r in enumerate(bundle.rows, start=1):
        zebra = "F2F6FC" if row_idx % 2 == 0 else None
        _format_cell(tbl.cell(row_idx, 0), r.id, width=widths_main[0], bold=True, fill_hex=zebra)
        _format_cell(tbl.cell(row_idx, 1), r.descricao, width=widths_main[1], fill_hex=zebra)
        _format_cell(tbl.cell(row_idx, 2), r.casos_formatados, width=widths_main[2], fill_hex=zebra)
        cov_color = (
            RGBColor(0x1B, 0x6E, 0x2D) if r.cobertura == "Coberto" else RGBColor(0xC0, 0x00, 0x00)
        )
        _format_cell(
            tbl.cell(row_idx, 3),
            _coverage_label(r),
            width=widths_main[3],
            bold=True,
            color_rgb=cov_color,
            fill_hex=zebra,
        )

    # Subseção 7.1: Total, % de cobertura e síntese de conformidade
    h2_cov = doc.add_heading("7.1. Total de Cobertura e Síntese de Conformidade", level=2)
    h2_cov.runs[0].font.color.rgb = RGBColor(0x2F, 0x55, 0x97)

    summary_rows = [
        bundle.categories[0],
        bundle.categories[1],
        bundle.categories[2],
        bundle.subtotal_enunciado,
        bundle.categories[3],
        bundle.total_geral,
    ]
    widths_cov = (3.40, 0.85, 0.95, 1.05, 0.95)
    headers_cov = ("Categoria", "Total", "Cobertos", "Não cobertos", "Cobertura")
    tbl_cov = doc.add_table(rows=1 + len(summary_rows), cols=5)
    tbl_cov.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl_cov)

    for col_idx, (title, w) in enumerate(zip(headers_cov, widths_cov, strict=True)):
        _format_cell(
            tbl_cov.cell(0, col_idx),
            title,
            width=w,
            bold=True,
            font_size=9.0,
            color_rgb=RGBColor(0xFF, 0xFF, 0xFF),
            fill_hex="2F5597",
        )

    for row_idx, cat in enumerate(summary_rows, start=1):
        is_highlight = cat.key in ("RF+RN+RNF", "TOTAL")
        fill = "D9E2F3" if is_highlight else ("F2F6FC" if row_idx % 2 == 0 else None)
        vals = (
            cat.label,
            str(cat.total),
            str(cat.covered),
            str(cat.uncovered),
            _format_pct(cat.pct),
        )
        for col_idx, (val, w) in enumerate(zip(vals, widths_cov, strict=True)):
            _format_cell(
                tbl_cov.cell(row_idx, col_idx),
                val,
                width=w,
                bold=is_highlight or col_idx == 4,
                font_size=8.5,
                color_rgb=RGBColor(0x1B, 0x6E, 0x2D) if col_idx == 4 else None,
                fill_hex=fill,
            )

    summary_text, affected_items = _conformity_sentence(bundle)
    p_conf = doc.add_paragraph()
    p_conf.paragraph_format.space_before = Pt(5)
    p_conf.paragraph_format.space_after = Pt(2)
    r_lbl = p_conf.add_run("Conformidade e defeitos: ")
    r_lbl.bold = True
    p_conf.add_run(summary_text)

    p_list = doc.add_paragraph()
    p_list.paragraph_format.space_before = Pt(1)
    p_list.paragraph_format.space_after = Pt(5)
    r_aff = p_list.add_run(" · ".join(affected_items) + ".")
    r_aff.font.size = Pt(8.5)

    # Subseção 7.2: Rastreabilidade Complementar (Dúvidas D01–D06)
    h2_d = doc.add_heading("7.2. Rastreabilidade Complementar: Dúvidas da Especificação (D01–D06)", level=2)
    h2_d.runs[0].font.color.rgb = RGBColor(0x2F, 0x55, 0x97)

    p_d = doc.add_paragraph(
        "Os 6 itens abaixo registram a verificação das interpretações da Seção 2.6 e não entram no "
        "denominador dos 40 requisitos principais."
    )
    p_d.paragraph_format.space_after = Pt(4)

    headers_d = ("Dúvida", "Interpretação adotada", "Casos de teste", "Cobertura")
    tbl_d = doc.add_table(rows=1 + len(bundle.doubt_rows), cols=4)
    tbl_d.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl_d)

    for col_idx, (title, w) in enumerate(zip(headers_d, widths_main, strict=True)):
        _format_cell(
            tbl_d.cell(0, col_idx),
            title,
            width=w,
            bold=True,
            font_size=9.0,
            color_rgb=RGBColor(0xFF, 0xFF, 0xFF),
            fill_hex="2F5597",
        )

    for row_idx, r in enumerate(bundle.doubt_rows, start=1):
        zebra = "F2F6FC" if row_idx % 2 == 0 else None
        _format_cell(tbl_d.cell(row_idx, 0), r.id, width=widths_main[0], bold=True, fill_hex=zebra)
        _format_cell(tbl_d.cell(row_idx, 1), r.descricao, width=widths_main[1], fill_hex=zebra)
        _format_cell(tbl_d.cell(row_idx, 2), r.casos_formatados, width=widths_main[2], fill_hex=zebra)
        _format_cell(
            tbl_d.cell(row_idx, 3),
            _coverage_label(r),
            width=widths_main[3],
            bold=True,
            color_rgb=RGBColor(0x1B, 0x6E, 0x2D),
            fill_hex=zebra,
        )

    doc.save(OUT_DOCX)


def build_markdown(bundle: MatrixBundle) -> None:
    lines: list[str] = [
        "# 7. Matriz de Rastreabilidade (Parte C)",
        "",
        f"Cruzamento de todos os **{bundle.total_geral.total} itens** da especificação do UniCode "
        f"(`RF01–RF08`, `RN01–RN15`, `RNF01–RNF06` e `PM01–PM11`) com os **{bundle.total_cts} casos "
        f"de teste executados** (`CT-001` a `CT-068`), as **2 sessões exploratórias** (`SE-01` e `SE-02`) "
        f"e os **testes de carga e stress no JMeter (Parte D)**, sobre o commit congelado "
        f"`{bundle.metadata.get('commit_testado', '4d99ccd')}`.",
        "",
        "| Requisito | Descrição resumida | Casos de teste | Cobertura |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for r in bundle.rows:
        lines.append(f"| **{r.id}** | {r.descricao} | {r.casos_formatados} | {_coverage_label(r)} |")

    lines.extend(
        [
            "",
            "## 7.1. Total de Cobertura e Síntese de Conformidade",
            "",
            "| Categoria | Total | Cobertos | Não cobertos | Cobertura |",
            "| :--- | :---: | :---: | :---: | :---: |",
        ]
    )
    for cat in (
        bundle.categories[0],
        bundle.categories[1],
        bundle.categories[2],
        bundle.subtotal_enunciado,
        bundle.categories[3],
        bundle.total_geral,
    ):
        b = "**" if cat.key in ("RF+RN+RNF", "TOTAL") else ""
        lines.append(
            f"| {b}{cat.label}{b} | {b}{cat.total}{b} | {b}{cat.covered}{b} | "
            f"{b}{cat.uncovered}{b} | {b}{_format_pct(cat.pct)}{b} |"
        )

    summary_text, affected_items = _conformity_sentence(bundle)
    lines.extend(
        [
            "",
            f"**Conformidade e defeitos:** {summary_text}",
            "",
            " · ".join(affected_items) + ".",
            "",
            "## 7.2. Rastreabilidade Complementar: Dúvidas da Especificação (D01–D06)",
            "",
            "> Os 6 itens abaixo registram a verificação das interpretações da Seção 2.6 e não entram no denominador dos 40 requisitos principais.",
            "",
            "| Dúvida | Interpretação adotada | Casos de teste | Cobertura |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )
    for r in bundle.doubt_rows:
        lines.append(f"| **{r.id}** | {r.descricao} | {r.casos_formatados} | {_coverage_label(r)} |")

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_json(bundle: MatrixBundle) -> None:
    payload = {
        "metadata": bundle.metadata,
        "coverage": {
            "subtotal_enunciado_rf_rn_rnf": {
                "total": bundle.subtotal_enunciado.total,
                "covered": bundle.subtotal_enunciado.covered,
                "uncovered": bundle.subtotal_enunciado.uncovered,
                "pct": bundle.subtotal_enunciado.pct,
            },
            "total_geral_plano_4_5": {
                "total": bundle.total_geral.total,
                "covered": bundle.total_geral.covered,
                "uncovered": bundle.total_geral.uncovered,
                "pct": bundle.total_geral.pct,
            },
            "by_category": {
                c.key: {
                    "label": c.label,
                    "total": c.total,
                    "covered": c.covered,
                    "uncovered": c.uncovered,
                    "pct": c.pct,
                }
                for c in bundle.categories
            },
        },
        "execution": {
            "total_cts": bundle.total_cts,
            "passed_cts": bundle.passed_cts,
            "failed_cts": bundle.failed_cts,
            "blocked_cts": bundle.blocked_cts,
            "total_defects": len(bundle.defects),
        },
        "requirements": [
            {
                "id": r.id,
                "categoria": r.categoria,
                "descricao": r.descricao,
                "casos_formatados": r.casos_formatados,
                "ct_ids": list(r.ct_ids),
                "extras": list(r.extras),
                "cobertura": r.cobertura,
                "passed_cts": r.passed_cts,
                "failed_cts": r.failed_cts,
                "blocked_cts": r.blocked_cts,
                "defects": list(r.defects),
            }
            for r in bundle.rows
        ],
        "doubts": [
            {
                "id": r.id,
                "descricao": r.descricao,
                "casos_formatados": r.casos_formatados,
                "ct_ids": list(r.ct_ids),
                "cobertura": r.cobertura,
                "defects": list(r.defects),
            }
            for r in bundle.doubt_rows
        ],
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    bundle = build_matrix_bundle(REPO_ROOT)
    build_docx(bundle)
    build_markdown(bundle)
    build_json(bundle)
    print(
        f"OK: matriz compilada com sucesso — "
        f"{bundle.total_geral.covered}/{bundle.total_geral.total} ({bundle.total_geral.pct:.1f}%) geral | "
        f"{bundle.subtotal_enunciado.covered}/{bundle.subtotal_enunciado.total} ({bundle.subtotal_enunciado.pct:.1f}%) RF+RN+RNF | "
        f"{bundle.total_cts} CTs | {len(bundle.defects)} defeitos."
    )
    print(f" - {OUT_DOCX}")
    print(f" - {OUT_MD}")
    print(f" - {OUT_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
