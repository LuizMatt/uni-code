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
SPEC_PATH = QA_DIR / "sessoes.yaml"
RESULTS_PATH = QA_DIR / "resultados.json"
OUT_DOCX = QA_DIR / "sessoes-exploratorias.docx"
OUT_MD = QA_DIR / "sessoes-exploratorias.md"
OUT_DEFECTS = QA_DIR / "defeitos.md"
GITHUB_EVIDENCE_BASE = "https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias"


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


def _style_header_row(tbl: Any, left_label: str, right_label: str) -> None:
    for idx, text in enumerate((left_label, right_label)):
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


def _md_cell(text: str) -> str:
    """Escapa pipes literais em células de tabela Markdown."""
    return text.replace("|", "\\|")


def build_docx_file(spec: dict[str, Any], results: dict[str, Any]) -> None:
    doc = docx.Document()
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    # BLOCO 1: Parte B - Sessões de Teste Exploratório
    h_b = doc.add_heading("6. Sessões de Teste Exploratório (Parte B)", level=1)
    h_b.runs[0].font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)

    intro_b = doc.add_paragraph(
        "Duas sessões exploratórias focadas (SE-01 e SE-02) executadas sem roteiro fixo sobre o commit 4d99ccd "
        "em ambiente local (banco restaurado via seed.py), com horários reais em BRT e novos casos derivados para a Parte A."
    )
    intro_b.paragraph_format.space_after = Pt(6)

    for s in spec["sessions"]:
        sh = doc.add_heading(f"Sessão {s['id']}", level=2)
        sh.runs[0].font.color.rgb = RGBColor(0x2F, 0x55, 0x97)

        notes_txt = "\n".join(s["anotacoes"])
        achados_txt = "\n".join(f"• {a}" for a in s["achados"])
        novos_txt = ", ".join(s["novos_casos"])
        if s.get("resumo_novos_casos"):
            novos_txt += f" ({s['resumo_novos_casos']})"

        rows_se = [
            ("ID e charter", s["id_e_charter"]),
            ("Testador(es) e data", s["testador_e_data"]),
            ("Duração", s["duracao"]),
            ("Perfil e ambiente", s["perfil_e_ambiente"]),
            ("Anotações", notes_txt),
            ("Achados", achados_txt),
            ("Novos casos", novos_txt),
        ]

        tbl = doc.add_table(rows=len(rows_se) + 1, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        set_table_borders(tbl)
        _style_header_row(tbl, "Campo", f"Registro da Sessão ({s['id']})")

        for row_idx, (field, val) in enumerate(rows_se, start=1):
            c_left = tbl.cell(row_idx, 0)
            c_right = tbl.cell(row_idx, 1)
            c_left.width = Inches(1.6)
            c_right.width = Inches(5.4)
            fill = "EEF3FA" if row_idx % 2 == 0 else "F7F9FC"
            set_cell_shading(c_left, fill)
            if row_idx % 2 == 0:
                set_cell_shading(c_right, fill)

            pl = c_left.paragraphs[0]
            pl.paragraph_format.space_before = Pt(2)
            pl.paragraph_format.space_after = Pt(2)
            rl = pl.add_run(field)
            rl.bold = True
            rl.font.size = Pt(9.5)

            pr = c_right.paragraphs[0]
            pr.paragraph_format.space_before = Pt(2)
            pr.paragraph_format.space_after = Pt(2)
            rr = pr.add_run(val)
            rr.font.size = Pt(9.5)

            if field == "Achados" and s.get("evidencias"):
                p_ev = c_right.add_paragraph()
                p_ev.paragraph_format.space_before = Pt(4)
                p_ev.paragraph_format.space_after = Pt(2)
                lbl = p_ev.add_run("Evidências da sessão: ")
                lbl.bold = True
                lbl.font.size = Pt(9.0)
                for idx_ev, ev in enumerate(s["evidencias"]):
                    if idx_ev > 0:
                        p_ev.add_run("  |  ").font.size = Pt(9.0)
                    add_hyperlink(p_ev, f"{ev['id']}.png", f"{GITHUB_EVIDENCE_BASE}/{ev['id']}.png")
                    p_ev.add_run(" / ").font.size = Pt(9.0)
                    add_hyperlink(p_ev, ".log", f"{GITHUB_EVIDENCE_BASE}/{ev['id']}.log")

        doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # BLOCO 2: Novos Casos de Teste para acrescentar ao final da Parte A (Seção 5.5)
    h_add = doc.add_heading("Complemento da Seção 5.5 (Parte A) · Novos Casos Originados na Parte B", level=1)
    h_add.runs[0].font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)

    new_cases = spec["new_cases"]
    case_results = results["cases"]
    base = results.get("parte_a_baseline", {"total": 58, "passed": 53, "failed": 5, "blocked": 0})
    add_total = len(new_cases)
    add_pass = sum(1 for c in new_cases if case_results[c["id"]]["situacao"] == "Passou")
    add_fail = sum(1 for c in new_cases if case_results[c["id"]]["situacao"] == "Falhou")
    add_block = sum(1 for c in new_cases if case_results[c["id"]]["situacao"] == "Bloqueado")

    p_sum = doc.add_paragraph(
        f"Conforme exigido na Seção 2.3 do enunciado, os {add_total} novos casos abaixo ({new_cases[0]['id']} a "
        f"{new_cases[-1]['id']}) surgiram das sessões SE-01 e SE-02 e entram ao final da Parte A. "
        "A tabela a seguir mostra o quadro-resumo consolidado da Parte A após a inclusão:"
    )
    p_sum.paragraph_format.space_after = Pt(6)

    sum_tbl = doc.add_table(rows=2, cols=5)
    sum_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(sum_tbl)
    headers = ["Total de Casos", "Passou", "Falhou (Defeitos)", "Bloqueado", "Commit Testado"]
    values = [
        str(base["total"] + add_total),
        str(base["passed"] + add_pass),
        str(base["failed"] + add_fail),
        str(base["blocked"] + add_block),
        "4d99ccd",
    ]
    for i, (h, v) in enumerate(zip(headers, values)):
        c0 = sum_tbl.cell(0, i)
        set_cell_shading(c0, "2F5597")
        r0 = c0.paragraphs[0].add_run(h)
        r0.bold = True
        r0.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        r0.font.size = Pt(9.5)

        c1 = sum_tbl.cell(1, i)
        r1 = c1.paragraphs[0].add_run(v)
        r1.bold = True
        r1.font.size = Pt(10)

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    bh = doc.add_heading("Bloco 7 · Casos Derivados das Sessões Exploratórias (SE-01 e SE-02)", level=3)
    bh.runs[0].font.color.rgb = RGBColor(0x2F, 0x55, 0x97)

    for c in new_cases:
        res = case_results[c["id"]]
        passos_txt = "\n".join(f"{i}. {step}" for i, step in enumerate(c["passos"], start=1))
        obtido_txt = f"[{res['executed_at']}] {res['resultado_obtido']}"
        if res.get("defeito_id"):
            obtido_txt += f" (Registrado em {res['defeito_id']})"

        rows_ct = [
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

        ct_tbl = doc.add_table(rows=len(rows_ct) + 1, cols=2)
        ct_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        ct_tbl.autofit = False
        set_table_borders(ct_tbl)
        _style_header_row(ct_tbl, "Campo", f"Detalhamento ({c['id']} · origem {c['origem_sessao']})")

        for row_idx, (field, val) in enumerate(rows_ct, start=1):
            c_left = ct_tbl.cell(row_idx, 0)
            c_right = ct_tbl.cell(row_idx, 1)
            c_left.width = Inches(1.6)
            c_right.width = Inches(5.4)
            fill = "EEF3FA" if row_idx % 2 == 0 else "F7F9FC"
            set_cell_shading(c_left, fill)
            if row_idx % 2 == 0:
                set_cell_shading(c_right, fill)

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
            elif field == "Situação":
                rs = pr.add_run(str(val))
                rs.bold = True
                rs.font.size = Pt(9.5)
                rs.font.color.rgb = (
                    RGBColor(0x1E, 0x7E, 0x34) if val == "Passou" else RGBColor(0xC0, 0x00, 0x00)
                )
            else:
                rv = pr.add_run(str(val))
                rv.font.size = Pt(9.5)

        doc.add_paragraph().paragraph_format.space_after = Pt(6)

    doc.save(OUT_DOCX)


def build_markdown_files(spec: dict[str, Any], results: dict[str, Any]) -> None:
    md_lines = [
        "# Parte B — Sessões de Teste Exploratório (UniCode)",
        "",
        "**Commit testado:** `4d99ccd` (sem alterações no código da aplicação)",
        "",
    ]
    for s in spec["sessions"]:
        novos_md = ", ".join(s["novos_casos"])
        if s.get("resumo_novos_casos"):
            novos_md += f" ({s['resumo_novos_casos']})"
        md_lines.extend(
            [
                f"## {s['id']}",
                "",
                "| Campo | Registro |",
                "| :--- | :--- |",
                f"| **ID e charter** | {_md_cell(s['id_e_charter'])} |",
                f"| **Testador(es) e data** | {_md_cell(s['testador_e_data'])} |",
                f"| **Duração** | {_md_cell(s['duracao'])} |",
                f"| **Perfil e ambiente** | {_md_cell(s['perfil_e_ambiente'])} |",
                "| **Anotações** | " + "<br>".join(_md_cell(a) for a in s["anotacoes"]) + " |",
                "| **Achados** | " + "<br>".join(_md_cell(a) for a in s["achados"]) + " |",
                f"| **Novos casos** | {_md_cell(novos_md)} |",
                "",
                "**Evidências da sessão:** "
                + " · ".join(
                    f"[{ev['id']}.png]({GITHUB_EVIDENCE_BASE}/{ev['id']}.png) ([.log]({GITHUB_EVIDENCE_BASE}/{ev['id']}.log))"
                    for ev in s.get("evidencias", [])
                ),
                "",
            ]
        )

    md_lines.extend(["---", "", "## Novos Casos de Teste Derivados (Complemento da Parte A)", ""])
    for c in spec["new_cases"]:
        res = results["cases"][c["id"]]
        passos_md = "<br>".join(f"{i}. {_md_cell(st)}" for i, st in enumerate(c["passos"], start=1))
        obtido_md = f"[{res['executed_at']}] {_md_cell(res['resultado_obtido'])}"
        if res.get("defeito_id"):
            obtido_md += f" (Registrado em {res['defeito_id']})"
        md_lines.extend(
            [
                f"### {c['id']} — {c['titulo']} *(origem: {c['origem_sessao']})*",
                "",
                "| Campo | Detalhamento |",
                "| :--- | :--- |",
                f"| **ID** | {c['id']} |",
                f"| **Requisito** | {', '.join(c['requisitos'])} |",
                f"| **Título** | {_md_cell(c['titulo'])} |",
                f"| **Técnica** | {_md_cell(c['tecnica'])} |",
                f"| **Pré-condições** | {_md_cell(c['pre_condicoes'])} |",
                f"| **Passos / entrada** | {passos_md} |",
                f"| **Resultado esperado** | {_md_cell(c['resultado_esperado'])} |",
                f"| **Resultado obtido** | {obtido_md} |",
                f"| **Situação** | **{res['situacao']}** |",
                f"| **Evidência** | [Print ({c['id']}.png)]({res['evidencia_png']}) \\| [Log bruto ({c['id']}.log)]({res['evidencia_log']}) |",
                "",
            ]
        )
    OUT_MD.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    defects = spec.get("defects", [])
    def_lines = [
        "# Registro de Defeitos Reais Encontrados — Parte B (UniCode)",
        "",
        "Fichas prontas no formato da **Seção 4.8 (Gestão de Defeitos)** para abertura como Issues em `https://github.com/LuizMatt/uni-code/issues`.",
        "",
        f"**Total de novos defeitos confirmados na Parte B:** {len(defects)} (commit `4d99ccd`, status: `Aberto para correção futura`).",
        "",
        "---",
        "",
    ]
    for d in defects:
        ev_ids = [d["evidencia_id"], *d.get("evidencias_extras", [])]
        ev_links = " | ".join(
            f"[Print ({eid}.png)]({GITHUB_EVIDENCE_BASE}/{eid}.png) | [Log bruto ({eid}.log)]({GITHUB_EVIDENCE_BASE}/{eid}.log)"
            for eid in ev_ids
        )
        def_lines.extend(
            [
                f"## {d['id']} · {d['titulo']}",
                "",
                f"- **Origem:** `{d['origem']}`",
                f"- **Requisito violado:** {d['requisito']}",
                "- **Commit testado:** `4d99ccd`",
                f"- **Severidade / Prioridade:** {d['severidade']}",
                "- **Status:** Aberto para correção futura",
                f"- **Data da evidência:** {d['data_evidencia']}",
                "",
                "**Passos para reproduzir (a partir do `seed.py`):**",
                d["passos"].strip(),
                "",
                f"**Esperado:** {d['esperado']}",
                "",
                f"**Obtido:** {d['obtido']}",
                "",
                f"**Diagnóstico técnico:** {d['diagnostico']}",
                "",
                f"**Evidências:** {ev_links}",
                "",
                "---",
                "",
            ]
        )
    OUT_DEFECTS.write_text("\n".join(def_lines), encoding="utf-8")


def main() -> int:
    spec = yaml.safe_load(SPEC_PATH.read_text(encoding="utf-8"))
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    build_docx_file(spec, results)
    build_markdown_files(spec, results)
    print(
        f"GERADOS:\n"
        f" - {OUT_DOCX} ({OUT_DOCX.stat().st_size} bytes)\n"
        f" - {OUT_MD} ({OUT_MD.stat().st_size} bytes)\n"
        f" - {OUT_DEFECTS} ({OUT_DEFECTS.stat().st_size} bytes)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
