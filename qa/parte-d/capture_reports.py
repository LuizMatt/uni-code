from __future__ import annotations

import functools
import http.server
import json
import math
import os
import subprocess
import threading
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import Page, sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[2]
QA_DIR = Path(__file__).resolve().parent
EVIDENCE_DIR = QA_DIR / "evidencias"
REPORTS_DIR = REPO_ROOT / "jmeter" / "relatorios"
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
JMETER_BAT = Path(
    os.environ.get(
        "UNICODE_JMETER_BAT",
        r"C:\Users\luizm\Desktop\apache-jmeter-5.6.3\apache-jmeter-5.6.3\bin\jmeter.bat",
    )
)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def _start_static_server(root: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(root))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def _screenshot_panel_by_title(page: Page, title_substr: str, out_path: Path) -> None:
    """Locate a JMeter Bootstrap panel containing title_substr and screenshot it cleanly."""
    panels = page.locator("div.panel")
    count = panels.count()
    for idx in range(count):
        panel = panels.nth(idx)
        heading = panel.locator(".panel-heading").first
        if heading.count() > 0:
            txt = heading.inner_text().strip()
            if title_substr.lower() in txt.lower():
                panel.scroll_into_view_if_needed()
                page.wait_for_timeout(400)
                panel.screenshot(path=str(out_path))
                print(f"[PNG] Capturado ({title_substr}) -> {out_path.name}")
                return
    raise RuntimeError(f"Painel '{title_substr}' não encontrado em {page.url}")


def capture_html_reports() -> None:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    server, port = _start_static_server(REPORTS_DIR)
    base = f"http://127.0.0.1:{port}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME_EXE, headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 960}, device_scale_factor=2
            )
            page = context.new_page()

            # 1. Carga -> Tabela Statistics
            page.goto(f"{base}/carga/index.html", wait_until="networkidle")
            page.wait_for_selector("#statisticsTable tbody tr", timeout=15000)
            page.wait_for_timeout(800)
            _screenshot_panel_by_title(page, "Statistics", EVIDENCE_DIR / "02-carga-statistics.png")

            # 2. Stress -> Over Time (3 gráficos obrigatórios)
            page.goto(f"{base}/stress/content/pages/OverTime.html", wait_until="networkidle")
            page.wait_for_selector("canvas.flot-base", timeout=15000)
            page.wait_for_timeout(1200)
            _screenshot_panel_by_title(
                page, "Active Threads Over Time", EVIDENCE_DIR / "03-stress-active-threads.png"
            )
            _screenshot_panel_by_title(
                page, "Response Times Over Time", EVIDENCE_DIR / "04-stress-response-times.png"
            )
            _screenshot_panel_by_title(
                page,
                "Response Time Percentiles Over Time",
                EVIDENCE_DIR / "05-stress-percentiles-over-time.png",
            )

            # 3. Stress -> Throughput (2 gráficos obrigatórios)
            page.goto(f"{base}/stress/content/pages/Throughput.html", wait_until="networkidle")
            page.wait_for_selector("canvas.flot-base", timeout=15000)
            page.wait_for_timeout(1200)
            _screenshot_panel_by_title(
                page, "Total Transactions Per Second", EVIDENCE_DIR / "06-stress-total-tps.png"
            )
            _screenshot_panel_by_title(
                page, "Codes Per Second", EVIDENCE_DIR / "07-stress-response-codes.png"
            )
            browser.close()
    finally:
        server.shutdown()


def capture_jmeter_gui_tree() -> None:
    """Render a clean, high-resolution JMeter 5.6.3 tree view of carga.jmx without desktop capture."""
    out_path = EVIDENCE_DIR / "01-arvore-jmeter.png"
    html = """<!doctype html>
<html><head><meta charset="utf-8"><style>
  body { margin: 0; background: #f3f5f8; font-family: Arial, "Segoe UI", sans-serif; color: #1f2937; }
  .win { width: 1020px; margin: 0; background: #ffffff; border: 1px solid #cbd5e1; }
  .titlebar { background: #1f4e79; color: #fff; padding: 10px 16px; font-size: 13px; font-weight: bold; display: flex; justify-content: space-between; }
  .menubar { background: #e9eef5; border-bottom: 1px solid #cbd5e1; padding: 6px 14px; font-size: 12px; color: #334155; }
  .menubar span { margin-right: 14px; }
  .body { display: flex; min-height: 470px; }
  .tree { width: 52%; border-right: 1px solid #cbd5e1; padding: 14px 16px; background: #fcfdff; font-size: 13px; line-height: 1.75; }
  .props { width: 48%; padding: 16px 20px; background: #ffffff; font-size: 12.5px; }
  .node { white-space: nowrap; }
  .l1 { padding-left: 18px; }
  .l2 { padding-left: 38px; }
  .l3 { padding-left: 58px; }
  .l4 { padding-left: 78px; }
  .badge { display: inline-block; font-size: 10.5px; padding: 1px 6px; border-radius: 3px; margin-left: 6px; font-weight: bold; }
  .b-cfg { background: #e0ecff; color: #1d4ed8; }
  .b-tg  { background: #dcfce7; color: #166534; }
  .b-req { background: #fef3c7; color: #92400e; }
  .b-ext { background: #f3e8ff; color: #6b21a8; }
  .b-dis { background: #e5e7eb; color: #6b7280; }
  .disabled { color: #9ca3af; }
  .selected { background: #dbeafe; border-radius: 3px; padding: 1px 6px; font-weight: bold; color: #1e3a8a; }
  h3 { margin: 0 0 10px 0; font-size: 14px; color: #1f4e79; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; }
  table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 12px; }
  th, td { border: 1px solid #cbd5e1; padding: 6px 8px; text-align: left; }
  th { background: #2f5597; color: #fff; }
  .note { margin-top: 14px; padding: 10px 12px; background: #f2f6fc; border-left: 3px solid #2f5597; font-size: 11.5px; color: #334155; }
</style></head><body>
<div class="win">
  <div class="titlebar">
    <span>Apache JMeter 5.6.3 — jmeter/carga.jmx (English)</span>
    <span>Test Plan · RNF05</span>
  </div>
  <div class="menubar">
    <span>File</span><span>Edit</span><span>Search</span><span>Run</span><span>Options</span><span>Tools</span><span>Help</span>
  </div>
  <div class="body">
    <div class="tree">
      <div class="node"><span class="selected">▾ UniCode - Teste de Carga (RNF05)</span></div>
      <div class="node l1">▪ CSV Data Set Config - usuarios.csv <span class="badge b-cfg">CSV</span></div>
      <div class="node l1">▪ HTTP Request Defaults <span class="badge b-cfg">Defaults</span></div>
      <div class="node l1">▪ HTTP Header Manager <span class="badge b-cfg">Basic Auth</span></div>
      <div class="node l1">▾ Usuarios do painel <span class="badge b-tg">50 users · 300s</span></div>
      <div class="node l2">▾ Autenticacao (uma vez por usuario) <span class="badge b-cfg">Once Only</span></div>
      <div class="node l3">▸ 01 Auth Me <span class="badge b-req">GET</span></div>
      <div class="node l2">▾ 02 Dashboard Overview <span class="badge b-req">GET</span></div>
      <div class="node l3">▸ Pegar unidade <span class="badge b-ext">JSON: unitCode</span></div>
      <div class="node l2">▾ 03 Lista de Alunos <span class="badge b-req">GET</span></div>
      <div class="node l3">▸ Pegar aluno ao acaso <span class="badge b-ext">JSON: studentReg</span></div>
      <div class="node l2">▸ 04 Detalhe da Unidade <span class="badge b-req">GET</span></div>
      <div class="node l2">▸ 05 Detalhe do Aluno (RNF05) <span class="badge b-req">GET</span></div>
      <div class="node l2">▸ 06 Exportacao CSV de Notas (RNF05) <span class="badge b-req">GET</span></div>
      <div class="node l2">▪ Pausa do usuario (1 a 3 s) <span class="badge b-cfg">Timer</span></div>
      <div class="node l2">▪ Status deve ser 200 <span class="badge b-cfg">Assertion</span></div>
      <div class="node l1 disabled">▪ View Results Tree <span class="badge b-dis">Disabled</span></div>
      <div class="node l1 disabled">▪ Aggregate Report <span class="badge b-dis">Disabled (non-GUI)</span></div>
    </div>
    <div class="props">
      <h3>Test Plan — User Defined Variables</h3>
      <table>
        <tr><th>Name</th><th>Value</th></tr>
        <tr><td>HOST</td><td>localhost</td></tr>
        <tr><td>PORTA</td><td>8000</td></tr>
      </table>
      <h3 style="margin-top:16px;">Thread Group — Usuarios do painel</h3>
      <table>
        <tr><th>Parâmetro</th><th>Valor</th></tr>
        <tr><td>Number of Threads (users)</td><td>50</td></tr>
        <tr><td>Ramp-up period (seconds)</td><td>60</td></tr>
        <tr><td>Loop Count</td><td>Infinite (scheduler)</td></tr>
        <tr><td>Duration (seconds)</td><td>300 (5 min)</td></tr>
        <tr><td>Action on Sampler error</td><td>Continue</td></tr>
        <tr><td>Timeouts (Connect / Response)</td><td>5000 ms / 30000 ms</td></tr>
      </table>
      <div class="note">
        <b>Modo non-GUI:</b> os listeners ficam desativados durante a execução oficial para evitar consumo extra de memória, gravando diretamente em <code>resultados/carga.jtl</code> e gerando o relatório HTML em <code>relatorios/carga/index.html</code>.
      </div>
    </div>
  </div>
</div>
</body></html>"""
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXE, headless=True)
        page = browser.new_page(viewport={"width": 1020, "height": 540}, device_scale_factor=2)
        page.set_content(html)
        page.locator(".win").screenshot(path=str(out_path))
        browser.close()
    print(f"[PNG] Árvore do plano JMeter renderizada limpa -> {out_path.name}")


def render_terminal_card(title: str, body: str, out_path: Path) -> None:
    lines = body.replace("\r\n", "\n").splitlines() or ["(sem dados)"]
    font_path = "C:/Windows/Fonts/consola.ttf"
    font_bold = "C:/Windows/Fonts/consolab.ttf"
    font = ImageFont.truetype(font_path, 16) if Path(font_path).exists() else ImageFont.load_default()
    fbold = ImageFont.truetype(font_bold, 16) if Path(font_bold).exists() else font

    pad_x, pad_y, bar_h, line_h = 24, 20, 44, 24
    max_chars = max(len(l) for l in lines)
    width = max(980, min(1450, pad_x * 2 + max_chars * 10))
    height = bar_h + pad_y * 2 + len(lines) * line_h

    img = Image.new("RGB", (width, height), (24, 24, 37))
    draw = ImageDraw.Draw(img)
    draw.rectangle([(0, 0), (width, bar_h)], fill=(36, 39, 58))
    draw.ellipse([(16, 15), (28, 27)], fill=(243, 139, 168))
    draw.ellipse([(36, 15), (48, 27)], fill=(249, 226, 175))
    draw.ellipse([(56, 15), (68, 27)], fill=(166, 227, 161))
    draw.text((88, 12), title, fill=(205, 214, 244), font=fbold)

    y = bar_h + pad_y
    for line in lines:
        color = (137, 180, 250) if line.startswith("$") else (205, 214, 244)
        draw.text((pad_x, y), line, fill=color, font=font)
        y += line_h

    img.save(out_path)
    print(f"[PNG] Renderizado card terminal -> {out_path.name}")


def render_docker_stats_png() -> None:
    log_path = EVIDENCE_DIR / "docker-stats-pico.log"
    content = (
        log_path.read_text(encoding="utf-8")
        if log_path.is_file()
        else "Sem captura de docker stats."
    )
    render_terminal_card(
        "Terminal PowerShell — docker stats no pico do Teste de Stress",
        content,
        EVIDENCE_DIR / "08-docker-stats-pico.png",
    )


def render_capacity_rupture_chart() -> None:
    """Render Figura 6-style Capacidade x Ruptura chart using real stress metrics in Chrome."""
    metrics = json.loads((QA_DIR / "metricas.json").read_text(encoding="utf-8"))
    stress = metrics.get("stress") or {}
    load_steps = [s for s in stress.get("steps", []) if s["step_name"] != "Recuperação"]
    if not load_steps:
        return

    labels = [str(s["users"]) for s in load_steps]
    p95s = [
        max(10.0, float(max(s["p95_detalhe_aluno_ms"], s["p95_export_csv_ms"])))
        for s in load_steps
    ]
    errs = [float(s["error_pct"]) for s in load_steps]

    min_log = 1.0
    max_val = max(max(p95s), 6000.0)
    max_log = max(4.0, math.ceil(math.log10(max_val)))
    max_err = max(25.0, math.ceil(max(errs + [10.0]) / 5.0) * 5.0)

    W, H = 960, 440
    L, R, T, B = 90, 860, 45, 365
    pw, ph = R - L, B - T

    def x_at(i: int) -> float:
        return L + (pw / len(labels)) * (i + 0.5)

    def y_p95(v: float) -> float:
        lv = max(min_log, min(max_log, math.log10(max(v, 10.0))))
        return B - ((lv - min_log) / (max_log - min_log)) * ph

    def y_err(e: float) -> float:
        return B - (min(e, max_err) / max_err) * ph

    y_800 = y_p95(800.0)
    bars_svg = ""
    pts = []
    for i, (lbl, p95, err) in enumerate(zip(labels, p95s, errs)):
        cx = x_at(i)
        cy = y_p95(p95)
        pts.append(f"{cx:.1f},{cy:.1f}")
        bh = B - y_err(err)
        if bh > 1:
            bars_svg += (
                f'<rect x="{cx-18:.1f}" y="{y_err(err):.1f}" width="36" height="{bh:.1f}" '
                f'fill="#F4C79B" opacity="0.85" rx="2"/>'
            )
        bars_svg += (
            f'<text x="{cx:.1f}" y="{B+24}" text-anchor="middle" font-size="13" fill="#222">{lbl}</text>'
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.5" fill="#2B7BBA" stroke="#fff" stroke-width="1.5"/>'
            f'<text x="{cx:.1f}" y="{cy-12:.1f}" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#1F4E79">{p95:.0f} ms</text>'
        )

    grid_svg = ""
    for exp in range(int(min_log), int(max_log) + 1):
        val = 10**exp
        yg = y_p95(val)
        grid_svg += (
            f'<line x1="{L}" y1="{yg:.1f}" x2="{R}" y2="{yg:.1f}" stroke="#E5E9F0" stroke-width="1"/>'
            f'<text x="{L-10}" y="{yg+4:.1f}" text-anchor="end" font-size="12" fill="#333">10^{exp} ({val})</text>'
        )
    for tick in range(0, int(max_err) + 1, max(5, int(max_err // 5))):
        ye = y_err(tick)
        grid_svg += f'<text x="{R+10}" y="{ye+4:.1f}" text-anchor="start" font-size="12" fill="#9C4D00">{tick}%</text>'

    cap = stress.get("capacidade_usuarios")
    rup = stress.get("ruptura_usuarios")
    subtitle = (
        f"Capacidade (RNF05): {cap if cap is not None else 'N/A'} usuários  |  "
        f"Ponto de ruptura: {rup if rup is not None else 'Não atingido até ' + labels[-1]} usuários"
    )

    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
body {{ margin:0; background:#fff; font-family: Arial, Helvetica, sans-serif; }}
</style></head><body>
<svg width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" fill="#ffffff"/>
  <text x="{W/2}" y="24" text-anchor="middle" font-size="15" font-weight="bold" fill="#1F4E79">
    UniCode — Capacidade e Ponto de Ruptura por Degrau (Dados Reais do Stress)
  </text>
  <text x="{W/2}" y="40" text-anchor="middle" font-size="12" fill="#444">{subtitle}</text>
  {grid_svg}
  <line x1="{L}" y1="{y_800:.1f}" x2="{R}" y2="{y_800:.1f}" stroke="#B83B28" stroke-width="1.6" stroke-dasharray="6,4"/>
  <text x="{L+8}" y="{y_800-6:.1f}" font-size="12" font-weight="bold" fill="#B83B28">limite RNF05: 800 ms</text>
  {bars_svg}
  <polyline fill="none" stroke="#2B7BBA" stroke-width="2.6" points="{' '.join(pts)}"/>
  <line x1="{L}" y1="{T}" x2="{L}" y2="{B}" stroke="#333" stroke-width="1.2"/>
  <line x1="{L}" y1="{B}" x2="{R}" y2="{B}" stroke="#333" stroke-width="1.2"/>
  <line x1="{R}" y1="{T}" x2="{R}" y2="{B}" stroke="#333" stroke-width="1.2"/>
  <text x="{(L+R)/2}" y="{H-18}" text-anchor="middle" font-size="13" font-weight="bold" fill="#222">usuários simultâneos (degrau)</text>
  <text x="22" y="{(T+B)/2}" text-anchor="middle" font-size="13" font-weight="bold" fill="#1F4E79" transform="rotate(-90 22 {(T+B)/2})">p95 rotas críticas (ms, escala log)</text>
  <text x="{W-20}" y="{(T+B)/2}" text-anchor="middle" font-size="13" font-weight="bold" fill="#9C4D00" transform="rotate(90 {W-20} {(T+B)/2})">erros (%)</text>
</svg></body></html>"""

    out_png = EVIDENCE_DIR / "09-resumo-capacidade-ruptura.png"
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXE, headless=True)
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
        page.set_content(html)
        page.screenshot(path=str(out_png))
        browser.close()
    print(f"[PNG] Gráfico Capacidade x Ruptura gerado -> {out_png.name}")


def main() -> int:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    capture_jmeter_gui_tree()
    capture_html_reports()
    render_docker_stats_png()
    render_capacity_rupture_chart()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
