from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

FONT_NAME = "Arial"
BLUE_DARK = RGBColor(0x1F, 0x4E, 0x79)
BLUE_MED = RGBColor(0x2F, 0x55, 0x97)
GREEN_OK = RGBColor(0x1B, 0x6E, 0x2D)
RED_FAIL = RGBColor(0xB8, 0x25, 0x1E)
MUTED_GRAY = RGBColor(0x59, 0x59, 0x59)

HEADER_FILL = "2F5597"
ZEBRA_FILL = "F2F6FC"
BORDER_HEX = "B8CCE4"


def _force_arial_run(
    run: Any,
    size_pt: float,
    *,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor | None = None,
) -> None:
    run.font.name = FONT_NAME
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    r_pr = run._r.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        r_fonts.set(qn(attr), FONT_NAME)


def _set_cell_shading(cell: Any, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tc_pr.append(shd)


def _set_table_borders(table: Any, color: str = BORDER_HEX) -> None:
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


def _add_heading(doc: docx.Document, text: str, level: int) -> None:
    p = doc.add_heading("", level=level)
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(4)
    size = 14 if level == 1 else (12 if level == 2 else 10.5)
    color = BLUE_DARK if level == 1 else BLUE_MED
    run = p.add_run(text)
    _force_arial_run(run, size, bold=True, color=color)


def _add_paragraph(
    doc: docx.Document,
    text: str,
    *,
    bold_prefix: str = "",
    size_pt: float = 10.0,
    space_after: float = 5.0,
) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        _force_arial_run(r0, size_pt, bold=True)
    r1 = p.add_run(text)
    _force_arial_run(r1, size_pt)


def _add_bullet(doc: docx.Document, bold_prefix: str, text: str, size_pt: float = 10.0) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        _force_arial_run(r0, size_pt, bold=True)
    r1 = p.add_run(text)
    _force_arial_run(r1, size_pt)


def _add_table(
    doc: docx.Document,
    headers: list[str],
    rows: list[list[str]],
    widths: list[float],
    *,
    status_col_idx: int | None = None,
) -> None:
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(table)

    for c_idx, title in enumerate(headers):
        cell = table.rows[0].cells[c_idx]
        cell.width = Inches(widths[c_idx])
        _set_cell_shading(cell, HEADER_FILL)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(title)
        _force_arial_run(run, 8.5, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    for r_idx, row_vals in enumerate(rows):
        fill = ZEBRA_FILL if r_idx % 2 == 1 else None
        for c_idx, val in enumerate(row_vals):
            cell = table.rows[r_idx + 1].cells[c_idx]
            cell.width = Inches(widths[c_idx])
            if fill:
                _set_cell_shading(cell, fill)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            color: RGBColor | None = None
            bold = c_idx == 0
            if status_col_idx is not None and c_idx == status_col_idx:
                low = val.lower()
                if low == "atende":
                    color, bold = GREEN_OK, True
                elif "não atende" in low or "nao atende" in low:
                    color, bold = RED_FAIL, True
            run = p.add_run(val)
            _force_arial_run(run, 8.5, bold=bold, color=color)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(4)


def _add_figure(
    doc: docx.Document,
    img_path: Path,
    caption: str,
    explanation: str = "",
    width_in: float = 6.3,
) -> None:
    if img_path.is_file():
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(4)
        p_img.paragraph_format.space_after = Pt(2)
        p_img.add_run().add_picture(str(img_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_after = Pt(3 if explanation else 6)
    r_cap = p_cap.add_run(caption)
    _force_arial_run(r_cap, 8.5, italic=True, color=MUTED_GRAY)

    if explanation:
        _add_paragraph(doc, explanation, size_pt=9.5, space_after=6.0)


def _fmt_num(val: float, decimals: int = 1) -> str:
    return f"{val:.{decimals}f}".replace(".", ",")


def _bottleneck_analysis(metrics: dict[str, Any]) -> tuple[str, str]:
    stress = metrics.get("stress") or {}
    ds = (metrics.get("docker_stats") or {}).get("containers") or {}
    api_name = next((k for k in ds if "web" in k.lower() or "api" in k.lower()), None)
    pg_name = next((k for k in ds if "postgres" in k.lower() or "pg" in k.lower()), None)

    api_cpu = ds[api_name]["max_cpu_pct"] if api_name else None
    pg_cpu = ds[pg_name]["max_cpu_pct"] if pg_name else None
    worst = stress.get("worst_label") or "05 Detalhe do Aluno (RNF05)"

    if api_cpu is not None and pg_cpu is not None:
        if api_cpu >= pg_cpu * 1.5:
            gargalo = (
                f"O principal gargalo concentrou-se na camada da API FastAPI/Uvicorn ({api_name}: pico de "
                f"{_fmt_num(api_cpu)}% de CPU e {ds[api_name]['peak_mem_usage']}), enquanto o PostgreSQL "
                f"({pg_name}) permaneceu em {_fmt_num(pg_cpu)}% de CPU ({ds[pg_name]['peak_mem_usage']}). "
                f"A requisição que mais degradou sob alta concorrência foi '{worst}', pressionando o "
                f"worker único do Uvicorn e o pool fixo de 10 conexões (psycopg_pool: max_size=10)."
            )
        else:
            gargalo = (
                f"A saturação foi compartilhada entre a API ({api_name}: pico de {_fmt_num(api_cpu)}% CPU) "
                f"e o PostgreSQL ({pg_name}: pico de {_fmt_num(pg_cpu)}% CPU), com maior degradação em "
                f"'{worst}', evidenciando contenção no pool de 10 conexões e nos joins das tabelas "
                f"assignments/attempts."
            )
    else:
        gargalo = (
            f"A requisição que mais degradou foi '{worst}', refletindo contenção no worker único do "
            f"Uvicorn e no pool fixo de 10 conexões do psycopg_pool (max_size=10)."
        )

    errs = stress.get("top_errors") or []
    if errs:
        top_desc = "; ".join(
            f"{e['label']}: {e['response_code']} ({e['message'] or 'falha'}) — {e['count']} ocorrências"
            for e in errs[:4]
        )
        erros_txt = f"Os principais erros registrados no stress foram: {top_desc}."
    else:
        erros_txt = "Nenhum erro HTTP ou timeout foi registrado durante os degraus executados."
    return gargalo, erros_txt


def build_all(repo_root: Path) -> tuple[Path, Path]:
    qa_d = repo_root / "qa" / "parte-d"
    ev = qa_d / "evidencias"
    metrics = json.loads((qa_d / "metricas.json").read_text(encoding="utf-8"))
    cov_path = repo_root / "qa" / "parte-c" / "resumo-cobertura.json"
    cov = json.loads(cov_path.read_text(encoding="utf-8")) if cov_path.is_file() else {}

    env = metrics.get("ambiente") or {}
    carga = metrics.get("carga") or {}
    stress = metrics.get("stress") or {}
    gargalo_txt, erros_txt = _bottleneck_analysis(metrics)

    rnf05_ok = bool(carga.get("rnf05_atendido"))
    cap = stress.get("capacidade_usuarios")
    rup = stress.get("ruptura_usuarios")
    rec_ok = bool(stress.get("recuperacao_ok"))
    steps = stress.get("steps") or []
    rec_step = next((s for s in steps if s["step_name"] == "Recuperação"), None)

    doc = docx.Document()
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    normal = doc.styles["Normal"]
    normal.font.name = FONT_NAME
    normal.font.size = Pt(10)

    _add_heading(doc, "Nota de Revisão do Plano de Testes (para inserir ao final da Seção 4.1)", 3)
    _add_paragraph(
        doc,
        "Entre a Entrega 1 e a Entrega 2, o plano foi atualizado para refletir a execução real sobre o "
        "commit congelado 4d99ccd: (a) adoção do OpenJDK 25.0.4.1 LTS (compatível com Apache JMeter 5.6.3) "
        "em substituição ao Java 21 originalmente previsto na Seção 4.5; (b) containerização da API "
        "unicode-web a partir do Dockerfile oficial já presente no repositório durante a Parte D, "
        "permitindo medição comparativa simultânea de CPU e memória de API e PostgreSQL no docker stats; "
        "(c) ampliação da suíte de 58 para 68 casos de teste após a incorporação de 10 casos derivados "
        "das sessões exploratórias SE-01 e SE-02 (CT-059 a CT-068).",
        size_pt=9.5,
    )

    _add_heading(doc, "8. Testes de Carga e Stress com o Apache JMeter (Parte D)", 1)
    _add_paragraph(
        doc,
        "Esta seção documenta os testes de desempenho (carga e stress em degraus) executados com o "
        "Apache JMeter 5.6.3 sobre a API REST FastAPI do UniCode (commit congelado 4d99ccd), em ambiente "
        "estritamente local, com restauração da base via seed.py --reset antes de cada bateria. Todos os "
        "artefatos executáveis (.jmx, usuarios.csv, .jtl e relatórios HTML) estão versionados na pasta "
        "jmeter/ do repositório.",
    )

    _add_heading(doc, "8.1. Objetivo e Critérios do RNF05", 2)
    _add_table(
        doc,
        ["Pergunta", "Teste", "Critério Objetivo (Seção 4.5)"],
        [
            [
                "Com 50 usuários simultâneos, a API cumpre o RNF05?",
                "Teste de carga (5 min)",
                "p95 < 800 ms e taxa de erros < 1% nas rotas críticas 05 Detalhe do Aluno e 06 Exportacao CSV",
            ],
            [
                "Até quantos usuários a API cumpre o RNF05 (capacidade)?",
                "Teste de stress (degraus)",
                "Último degrau simultâneo que ainda mantém p95 < 800 ms e erros < 1%",
            ],
            [
                "Em quantos usuários a API quebra (ponto de ruptura)?",
                "Teste de stress (degraus)",
                "Primeiro degrau em que erros > 5% ou p95 > 5.000 ms (5 s)",
            ],
            [
                "A API se recupera quando a carga volta ao normal?",
                "Teste de stress (recuperação)",
                "Nos 3 minutos finais (50 usuários), p95 volta ao patamar da carga e erros < 1% sem reiniciar containers",
            ],
        ],
        [2.3, 1.5, 3.2],
    )

    _add_heading(doc, "8.2. Ambiente de Execução", 2)
    _add_table(
        doc,
        ["Item", "Configuração Real Utilizada"],
        [
            [
                "Processador (CPU)",
                f"{env.get('cpu', 'N/D')} ({env.get('cores', '?')} núcleos físicos / {env.get('logical_processors', '?')} lógicos)",
            ],
            ["Memória RAM", f"{env.get('ram_gb', 'N/D')} GB"],
            ["Sistema Operacional", str(env.get("os", "Windows"))],
            ["Java (JDK)", str(env.get("java_version", "OpenJDK 25.0.4.1 LTS"))],
            ["Apache JMeter", str(env.get("jmeter_version", "Apache JMeter 5.6.3"))],
            ["Docker", str(env.get("docker_version", "Docker 29.9.2"))],
            [
                "Alvo sob teste",
                f"UniCode API REST (FastAPI + Uvicorn, commit {env.get('commit_testado', '4d99ccd')}) + PostgreSQL 16 em Docker (modo: {env.get('api_mode', 'docker')}, endpoint http://localhost:8000)",
            ],
        ],
        [2.0, 5.0],
    )

    _add_heading(doc, "8.3. Plano de Teste e Cenário", 2)
    _add_paragraph(
        doc,
        "O plano de teste reproduz a jornada contínua de monitoramento docente no painel do UniCode: "
        "validação inicial de credenciais HTTP Basic (Once Only Controller) seguida, em loop com pausa "
        "aleatória de 1 a 3 segundos (Uniform Random Timer), pela consulta do dashboard, listagem de alunos "
        "com sorteio dinâmico de matrícula via JSON Extractor (Match No. = 0), detalhe da unidade, detalhe "
        "completo do aluno e exportação CSV de notas. O View Results Tree permaneceu desativado durante "
        "as execuções oficiais em modo non-GUI.",
    )
    _add_table(
        doc,
        ["Cenário", "Usuários", "Ramp-up", "Duração", "Pausa (Think Time)", "Timeouts / Asserção"],
        [
            [
                "Teste de Carga (carga.jmx)",
                "50 simultâneos",
                "60 s",
                "300 s (5 min)",
                "1 a 3 s (Uniform Random)",
                "Connect 5s / Response 30s / HTTP 200",
            ],
            [
                "Teste de Stress (stress.jmx)",
                f"Degraus 50→{stress.get('max_stress_users', 800)} + 50 (recup.)",
                "20 s por degrau",
                f"{int((len(steps) - 1) * 2 + 3)} min ({int((len(steps) - 1) * 120 + 180)} s)",
                "1 a 3 s (Uniform Random)",
                "Connect 5s / Response 30s / HTTP 200",
            ],
        ],
        [1.45, 1.15, 0.85, 1.05, 1.15, 1.35],
    )
    _add_figure(
        doc,
        ev / "01-arvore-jmeter.png",
        "Figura 4 — Árvore do plano de teste no Apache JMeter 5.6.3 (jmeter/carga.jmx).",
    )

    _add_heading(doc, "8.4. Resultado do Teste de Carga (50 usuários, 5 minutos)", 2)
    carga_rows: list[list[str]] = []
    for lbl in carga.get("ordered_labels", []):
        m = carga["by_label"][lbl]
        rnf_col = ("Atende" if m["rnf05_ok"] else "Não atende") if "RNF05" in lbl else "—"
        carga_rows.append(
            [
                lbl,
                "50",
                str(m["samples"]),
                _fmt_num(m["avg_ms"]),
                _fmt_num(m["p95_ms"]),
                _fmt_num(m["error_pct"], 2),
                _fmt_num(m["throughput_rps"], 2),
                rnf_col,
            ]
        )
    tot = carga.get("total") or {}
    carga_rows.append(
        [
            "TOTAL",
            "50",
            str(tot.get("samples", 0)),
            _fmt_num(tot.get("avg_ms", 0.0)),
            _fmt_num(tot.get("p95_ms", 0.0)),
            _fmt_num(tot.get("error_pct", 0.0), 2),
            _fmt_num(tot.get("throughput_rps", 0.0), 2),
            "Atende" if rnf05_ok else "Não atende",
        ]
    )
    _add_table(
        doc,
        ["Requisição", "Usuários", "Amostras", "Média (ms)", "p95 (ms)", "Erros (%)", "Vazão (req/s)", "RNF05"],
        carga_rows,
        [1.9, 0.65, 0.7, 0.75, 0.75, 0.7, 0.8, 0.75],
        status_col_idx=7,
    )
    _add_figure(
        doc,
        ev / "02-carga-statistics.png",
        "Figura 5 — Tabela Statistics do relatório HTML do Teste de Carga (50 usuários, 5 min).",
    )
    concl_carga = (
        "SIM — O RNF05 FOI ATENDIDO com 50 usuários simultâneos: ambas as requisições críticas "
        "(05 Detalhe do Aluno e 06 Exportacao CSV de Notas) mantiveram o p95 abaixo de 800 ms e a taxa "
        "de erros abaixo de 1% ao longo de toda a janela de 5 minutos."
        if rnf05_ok
        else "NÃO — O RNF05 FOI VIOLADO com 50 usuários simultâneos: ao menos uma rota crítica excedeu "
        "o limiar de p95 < 800 ms ou taxa de erros < 1%, configurando defeito de desempenho (DEF-016)."
    )
    _add_paragraph(doc, concl_carga, bold_prefix="Conclusão do Teste de Carga (RNF05): ")

    _add_heading(doc, "8.5. Resultado do Teste de Stress (degraus e recuperação)", 2)
    stress_rows: list[list[str]] = []
    for s in steps:
        stress_rows.append(
            [
                s["step_name"],
                str(s["users"]),
                _fmt_num(s["p95_detalhe_aluno_ms"]),
                _fmt_num(s["p95_export_csv_ms"]),
                _fmt_num(s["error_pct"], 2),
                _fmt_num(s["throughput_rps"], 2),
                "Atende" if s["rnf05_ok"] else "Não atende",
            ]
        )
    _add_table(
        doc,
        [
            "Degrau",
            "Usuários",
            "p95 Detalhe Aluno (ms)",
            "p95 Export CSV (ms)",
            "Erros (%)",
            "Vazão (req/s)",
            "RNF05",
        ],
        stress_rows,
        [1.0, 0.75, 1.2, 1.2, 0.85, 1.0, 1.0],
        status_col_idx=6,
    )

    _add_figure(
        doc,
        ev / "03-stress-active-threads.png",
        "Figura 6 — Active Threads Over Time (Teste de Stress).",
        "O gráfico confirma o perfil em escada planejado, subindo a carga a cada 2 minutos até o pico máximo e retornando para 50 usuários nos 3 minutos finais de recuperação.",
    )
    _add_figure(
        doc,
        ev / "04-stress-response-times.png",
        "Figura 7 — Response Times Over Time (Teste de Stress).",
        "Mostra a evolução do tempo médio de resposta de cada rota conforme os degraus de usuários sobem, evidenciando o ponto em que a latência deixa o patamar estável e passa a crescer.",
    )
    _add_figure(
        doc,
        ev / "05-stress-percentiles-over-time.png",
        "Figura 8 — Response Time Percentiles Over Time (successful responses).",
        "Permite observar exatamente em qual degrau o 95th percentile das respostas bem-sucedidas ultrapassa o limite de 800 ms definido no RNF05 e depois retorna ao patamar normal na recuperação.",
    )
    _add_figure(
        doc,
        ev / "06-stress-total-tps.png",
        "Figura 9 — Total Transactions Per Second (Teste de Stress).",
        "Apresenta as curvas de vazão de sucesso e de falha ao longo do tempo, indicando o teto de saturação (quando a vazão de sucesso estabiliza ou cai) e o surgimento das falhas.",
    )
    _add_figure(
        doc,
        ev / "07-stress-response-codes.png",
        "Figura 10 — Response Codes Per Second (Teste de Stress).",
        "Detalha a distribuição temporal dos códigos HTTP 200 frente a eventuais erros 5xx ou exceções de conexão/timeout (Non HTTP response code) durante o pico.",
    )
    _add_figure(
        doc,
        ev / "09-resumo-capacidade-ruptura.png",
        "Figura 11 — Síntese Capacidade × Ponto de Ruptura obtida com os dados reais do stress.jtl.",
        "Consolida o p95 das rotas críticas (escala logarítmica) contra o limite de 800 ms e a taxa de erros por degrau, destacando visualmente a capacidade saudável e o ponto de ruptura.",
    )
    _add_figure(
        doc,
        ev / "08-docker-stats-pico.png",
        "Figura 12 — Consumo de CPU e memória via docker stats no pico do Teste de Stress (API + PostgreSQL).",
        "Captura real no momento de carga máxima comparando os containers da API unicode-web e do banco PostgreSQL 16 para identificação direta do gargalo.",
    )

    _add_heading(doc, "8.6. Análise de Desempenho", 2)
    cap_txt = (
        f"A capacidade saudável da API neste ambiente foi de {cap} usuários simultâneos, último degrau em que ambas as rotas críticas mantiveram p95 abaixo de 800 ms e erros abaixo de 1%."
        if cap is not None
        else "A API não atingiu o critério do RNF05 já no primeiro degrau de 50 usuários simultâneos."
    )
    rup_txt = (
        f"O ponto de ruptura ocorreu no degrau de {rup} usuários simultâneos (erros > 5% ou p95 > 5.000 ms)."
        if rup is not None
        else f"Até o topo testado de {stress.get('max_stress_users', 800)} usuários simultâneos, a API não ultrapassou o critério formal de ruptura (erros > 5% ou p95 > 5 s)."
    )
    rec_p95 = _fmt_num(rec_step["p95_detalhe_aluno_ms"]) if rec_step else "N/D"
    rec_err = _fmt_num(rec_step["error_pct"], 2) if rec_step else "N/D"
    rec_txt = (
        f"Nos 3 minutos finais com retorno a 50 usuários, o p95 retornou para {rec_p95} ms com {rec_err}% de erros sem necessidade de reiniciar nenhum container — confirmando recuperação automática."
        if rec_ok
        else f"Nos 3 minutos finais (50 usuários), o p95 permaneceu em {rec_p95} ms e os erros em {rec_err}%, indicando recuperação parcial ou degradação residual."
    )
    _add_bullet(doc, "Capacidade da API: ", cap_txt)
    _add_bullet(doc, "Ponto de ruptura: ", rup_txt)
    _add_bullet(doc, "Recuperação: ", rec_txt)
    _add_bullet(doc, "Gargalo identificado: ", gargalo_txt)
    _add_bullet(doc, "Erros observados: ", erros_txt)

    _add_heading(doc, "9. Conclusão e Parecer de Liberação", 1)

    _add_heading(doc, "9.1. Parecer Final: o UniCode pode ser liberado para uso real em laboratório?", 2)
    total_cts = cov.get("total_cts", 68)
    passed_cts = cov.get("passed_cts", 55)
    failed_cts = cov.get("failed_cts", 13)
    total_defs = cov.get("total_defects", 15) + (0 if rnf05_ok else 1)
    _add_paragraph(
        doc,
        f"NÃO — o sistema UniCode na versão congelada 4d99ccd NÃO está apto para liberação imediata em "
        f"avaliações reais de laboratório. Embora o projeto tenha atingido 100,0% de cobertura de requisitos "
        f"(40/40 itens na Matriz de Rastreabilidade; {passed_cts}/{total_cts} casos aprovados e {failed_cts} "
        f"reprovados) e demonstrado solidez na arquitetura central, os testes revelaram {total_defs} defeitos "
        f"abertos, incluindo quatro defeitos de severidade Crítica (S1/P1) que comprometem diretamente a "
        f"integridade das provas e a operação docente: (1) DEF-006 — fraude de nota na sandbox, onde "
        f"solution.py lê /workspace/test_eval.py e forja /tmp/report-*.json + os._exit(0) recebendo 0,5 ponto "
        f"sem implementar a solução; (2) DEF-007 — lockout permanente da questão em estado running quando a "
        f"saída do aluno contém byte NUL (\\x00); e (3) DEF-002 e DEF-011 — HTTP 500 ao excluir aluno ou "
        f"apagar turma no painel web por ausência de privilégio SELECT na tabela sessions para a role "
        f"unicode_panel. A liberação para uso real fica condicionada à correção e reteste de regressão de "
        f"todos os defeitos S1/P1 e S2/P2.",
    )

    _add_heading(doc, "9.2. O que funcionou bem", 2)
    _add_bullet(
        doc,
        "Integridade do sorteio e das regras de submissão: ",
        "sorteio determinístico e idempotente entre reconexões (CT-011 a CT-013), pontuação binária tudo ou nada (CT-019/CT-020), bloqueio de 4ª tentativa e estados finais (CT-021 a CT-023) e proteção contra condição de corrida com 3 submissões simultâneas na última tentativa (CT-063).",
    )
    _add_bullet(
        doc,
        "Controles de isolamento e resiliência: ",
        "container sem rede (--network none, CT-033), contenção de fork bomb via --pids-limit=64 (SE-01-03), limite de memória 256 MB com OOM limpo (CT-031), teto de payload IPC de 256 KB e recuperação automática de tentativas órfãs (CT-027).",
    )
    _add_bullet(
        doc,
        "CLI administrativa e segurança web básica: ",
        "importação CSV por linha com savepoints, upsert idempotente e rejeição isolada de colisões (CT-036 a CT-040), reset isolado por aluno preservando histórico e trilha imutável audit_log (CT-042, CT-043, CT-058), além de escape adequado contra XSS no painel React (CT-068).",
    )
    _add_bullet(
        doc,
        "Desempenho sob carga de laboratório: ",
        f"no teste de carga do JMeter (50 usuários simultâneos, 5 min), a API {'atendeu' if rnf05_ok else 'não atendeu'} ao RNF05 (p95 geral de {_fmt_num(tot.get('p95_ms', 0.0))} ms e {_fmt_num(tot.get('error_pct', 0.0), 2)}% de erros), com capacidade saudável medida em {cap if cap is not None else 'N/D'} usuários simultâneos.",
    )

    _add_heading(doc, "9.3. Dificuldades encontradas", 2)
    _add_bullet(
        doc,
        "Divergências entre especificação e implementação: ",
        "timeout efetivo da sandbox em 5 s (config.py) contra 10 s da especificação (DEF-001), comando unicode view documentado mas inexistente na CLI (DEF-003), ausência do aluno trancado 202601099 no seed (DEF-004) e divergência do cabeçalho CSV exibido no modal do painel (DEF-012).",
    )
    _add_bullet(
        doc,
        "Adaptação do ambiente Linux/SSH para testes locais no Windows: ",
        "falha de build em docker/aluno-shell/Dockerfile por ausência de COPY README.md (DEF-005), exigindo validação rigorosa via IPC TCP local e containerização da API via Dockerfile oficial da raiz.",
    )
    _add_bullet(
        doc,
        "Adaptação do protocolo no JMeter: ",
        "como o UniCode utiliza HTTP Basic Auth sem header WWW-Authenticate (validado em CT-046), foi necessário configurar envio preemptivo via HTTP Header Manager + Base64 em usuarios.csv para evitar 401 indevidos.",
    )
    _add_bullet(
        doc,
        "Restrição de congelamento do código: ",
        "por regra do projeto, nenhum defeito pôde ser corrigido durante a bateria, exigindo isolamento disciplinado entre evidências, issues e reexecuções limpas com seed.py --reset.",
    )

    _add_heading(doc, "9.4. Trabalhos futuros", 2)
    _add_bullet(
        doc,
        "Prioridade imediata (bloqueadores S1/P1): ",
        "impedir leitura de test_eval.py e escrita do relatório pytest pelo processo do aluno na sandbox (DEF-006); sanitizar bytes NUL antes da persistência em PostgreSQL (DEF-007); conceder privilégio SELECT em sessions para unicode_panel ou ajustar exclusão em cascata (DEF-002 e DEF-011).",
    )
    _add_bullet(
        doc,
        "Correções estruturais (S2/P2): ",
        "alinhar timeout=10 s e cpus=1.0 ao RNF03 (DEF-001); corrigir Dockerfile do aluno-shell (DEF-005); truncar attempts.output e limitar --shm-size (DEF-008); confinar --arquivo e slugs ao workspace (DEF-009); neutralizar CSV Formula Injection CWE-1236 (DEF-010); alinhar cabeçalho CSV do modal e validação de matrícula/nome (DEF-012 e DEF-013).",
    )
    _add_bullet(
        doc,
        "Segurança operacional e requisitos evolutivos: ",
        "implantar HTTPS/TLS no painel da VPS (R12), proteger /api/docs e /api/openapi.json com autenticação (DEF-015), adicionar read timeout no socket IPC (DEF-014), implementar janela automática de avaliação (RN15) e suporte a status de matrícula trancada (D05).",
    )
    _add_bullet(
        doc,
        "Escalabilidade: ",
        "ajustar número de workers do Uvicorn e tamanho do pool psycopg_pool conforme o gargalo medido na Parte D, além de estender os testes de carga para a camada SSH/unicode-daemon em laboratório.",
    )

    _add_heading(doc, "10. Referências e Links", 1)
    refs = [
        ("Repositório oficial do UniCode (código, evidências QA e pasta jmeter/)", "https://github.com/LuizMatt/uni-code"),
        ("Registro de defeitos do projeto (GitHub Issues — DEF-001 a DEF-015+)", "https://github.com/LuizMatt/uni-code/issues"),
        ("ISO/IEC/IEEE 29119-3 — Software Testing: Test Documentation", "https://www.iso.org/standard/79429.html"),
        ("Apache JMeter 5.6.3 — User's Manual", "https://jmeter.apache.org/usermanual/index.html"),
        ("Apache JMeter — Generating Report Dashboard", "https://jmeter.apache.org/usermanual/generating-dashboard.html"),
        ("Eclipse Adoptium (Temurin OpenJDK LTS)", "https://adoptium.net/"),
        ("Docker & Docker Compose Documentation", "https://docs.docker.com/"),
        ("FastAPI Documentation", "https://fastapi.tiangolo.com/"),
        ("PostgreSQL 16 Official Documentation", "https://www.postgresql.org/docs/16/"),
        ("psycopg 3 & psycopg_pool Documentation", "https://www.psycopg.org/psycopg3/docs/"),
        ("pytest Documentation", "https://docs.pytest.org/"),
        ("React 19 Official Documentation", "https://react.dev/"),
        ("Playwright for Python Documentation", "https://playwright.dev/python/"),
        ("OWASP — CSV Injection (CWE-1236)", "https://owasp.org/www-community/attacks/CSV_Injection"),
        ("OWASP — Cross Site Scripting Prevention Cheat Sheet", "https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html"),
    ]
    for title, url in refs:
        _add_bullet(doc, f"{title}: ", url, size_pt=9.5)

    out_docx = qa_d / "parte-d-e-conclusao.docx"
    out_md = qa_d / "parte-d-e-conclusao.md"
    doc.save(str(out_docx))

    md_lines = [
        "# Parte D (JMeter), Conclusão e Referências — UniCode",
        "",
        "## 8. Testes de Carga e Stress com o Apache JMeter (Parte D)",
        "",
        f"- **Ambiente:** {env.get('cpu')} | {env.get('ram_gb')} GB RAM | {env.get('os')} | {env.get('java_version')} | {env.get('jmeter_version')} | {env.get('docker_version')}",
        f"- **Teste de Carga (50 usuários, 5 min):** RNF05 atendido = `{rnf05_ok}` | p95 geral = `{_fmt_num(tot.get('p95_ms', 0.0))} ms` | erros = `{_fmt_num(tot.get('error_pct', 0.0), 2)}%`",
        f"- **Teste de Stress:** Capacidade = `{cap}` usuários | Ponto de ruptura = `{rup}` usuários | Recuperação OK = `{rec_ok}`",
        f"- **Gargalo:** {gargalo_txt}",
        f"- **Erros:** {erros_txt}",
        "",
        "## 9. Conclusão e Parecer de Liberação",
        "",
        "**Parecer:** NÃO APROVADO para liberação em laboratório na versão `4d99ccd` até correção dos defeitos críticos (`DEF-002`, `DEF-006`, `DEF-007`, `DEF-011`) e altos (`DEF-001`, `DEF-005`, `DEF-008`–`DEF-010`, `DEF-012`, `DEF-013`).",
        "",
        "## 10. Referências e Links",
        "",
    ]
    for title, url in refs:
        md_lines.append(f"- **{title}:** {url}")
    out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return out_docx, out_md


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    docx_path, md_path = build_all(repo_root)
    print(f"[OK] DOCX (Arial) gerado em: {docx_path}")
    print(f"[OK] Markdown gerado em:     {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
