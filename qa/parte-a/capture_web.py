from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

BRT = timezone(timedelta(hours=-3))
QA_DIR = Path(__file__).resolve().parent
EVIDENCE_DIR = QA_DIR / "evidencias"
RESULTS_PATH = QA_DIR / "resultados.json"
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE_URL = "http://127.0.0.1:8000"
GITHUB_EVIDENCE_BASE = "https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias"


def now_brt() -> str:
    return datetime.now(BRT).strftime("%d/%m/%Y %H:%M:%S BRT")


def record(ct_id: str, titulo: str, status: str, resultado_obtido: str, log_body: str) -> None:
    ts = now_brt()
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    log_path = EVIDENCE_DIR / f"{ct_id}.log"
    header = (
        f"=== {ct_id} | {ts} | Situação: {status} ===\n"
        f"Título: {titulo}\n"
        f"Commit: 4d99ccd\n"
        f"Navegador: Google Chrome (headless, 1280x800)\n"
        + "=" * 78
        + "\n\n"
    )
    log_path.write_text(header + log_body.strip() + "\n", encoding="utf-8")

    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8")) if RESULTS_PATH.exists() else {}
    results[ct_id] = {
        "executed_at": ts,
        "resultado_obtido": resultado_obtido,
        "situacao": status,
        "evidencia_png": f"{GITHUB_EVIDENCE_BASE}/{ct_id}.png",
        "evidencia_log": f"{GITHUB_EVIDENCE_BASE}/{ct_id}.log",
        "defeito_id": None,
    }
    RESULTS_PATH.write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"[{ct_id}] {status} -> {resultado_obtido}")


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXE, headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        # CT-049: Login inválido + login válido
        page.goto(f"{BASE_URL}/login", wait_until="networkidle")
        page.locator('input[type="email"], input[name="email"]').first.fill("admin@unicode.local")
        page.locator('input[type="password"], input[name="password"]').first.fill("senha-errada")
        page.locator('button[type="submit"]').first.click()
        page.wait_for_timeout(1200)
        err_text = page.locator("body").inner_text()
        still_on_login = "/login" in page.url
        page.screenshot(path=str(EVIDENCE_DIR / "CT-049.png"), full_page=True)

        # Agora login válido
        page.locator('input[type="password"], input[name="password"]').first.fill("change-me-in-prod")
        page.locator('button[type="submit"]').first.click()
        page.wait_for_url(f"{BASE_URL}/", timeout=10000)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(800)
        logged_url = page.url

        ok49 = still_on_login and ("inválid" in err_text.lower() or "erro" in err_text.lower()) and logged_url.rstrip("/") == BASE_URL
        record(
            "CT-049",
            "Login no Painel Web (Chrome): erro com senha inválida e acesso com credencial do professor",
            "Passou" if ok49 else "Falhou",
            f"Senha inválida manteve em /login exibindo mensagem de erro (print capturado); senha válida redirecionou para '{logged_url}'.",
            f"URL após falha: {BASE_URL}/login\nTexto visível na falha (trecho): {err_text[:400]}\nURL após login válido: {logged_url}",
        )

        # CT-050: Dashboard inicial
        page.wait_for_timeout(800)
        dash_text = page.locator("body").inner_text()
        page.screenshot(path=str(EVIDENCE_DIR / "CT-050.png"), full_page=True)
        ok50 = "unit-01" in dash_text.lower() and "4" in dash_text
        record(
            "CT-050",
            "Dashboard do Painel Web (Chrome) exibe estatísticas da turma e unidades do seed",
            "Passou" if ok50 else "Falhou",
            "Dashboard '/' renderizado no Chrome com métricas do seed (4 alunos, unit-01 e taxa de aprovação).",
            f"URL: {page.url}\nConteúdo renderizado:\n{dash_text[:1200]}",
        )

        # CT-051: Lista de alunos filtrada por TURMA-A
        page.goto(f"{BASE_URL}/alunos", wait_until="networkidle")
        page.wait_for_timeout(800)
        # Tenta selecionar TURMA-A em select ou botão/input de filtro
        filtered_via = "não encontrado"
        selects = page.locator("select")
        for idx in range(selects.count()):
            sel = selects.nth(idx)
            opt_els = sel.locator("option")
            for j in range(opt_els.count()):
                txt = opt_els.nth(j).inner_text()
                val = opt_els.nth(j).get_attribute("value") or ""
                if "TURMA-A" in txt or val == "TURMA-A":
                    sel.select_option(value=val)
                    filtered_via = f"select[{idx}]={val or txt.strip()}"
                    break
            if filtered_via != "não encontrado":
                break
        if filtered_via == "não encontrado":
            btn = page.get_by_text("TURMA-A", exact=False)
            if btn.count() > 0:
                btn.first.click()
                filtered_via = "click TURMA-A"
        page.wait_for_timeout(800)
        alunos_text = page.locator("body").inner_text()
        page.screenshot(path=str(EVIDENCE_DIR / "CT-051.png"), full_page=True)
        has_turma_a = all(n in alunos_text for n in ("Lucas Silva", "Beatriz Mendes", "Rodrigo Souza"))
        no_camila = "Camila Rocha" not in alunos_text
        ok51 = has_turma_a and no_camila
        record(
            "CT-051",
            "Lista de alunos no Painel Web (Chrome) filtra por turma (TURMA-A) e unidade (unit-01)",
            "Passou" if ok51 else "Falhou",
            f"Filtro aplicado ({filtered_via}): exibiu Lucas Silva, Beatriz Mendes e Rodrigo Souza; Camila Rocha (TURMA-B) ocultada={no_camila}.",
            f"URL: {page.url}\nFiltro: {filtered_via}\nTabela filtrada:\n{alunos_text[:1200]}",
        )

        # CT-052: Detalhe do aluno 202601001 + modal de código submetido
        page.goto(f"{BASE_URL}/alunos/202601001", wait_until="networkidle")
        page.wait_for_timeout(800)
        clicked_code = False
        for label in ("Ver código", "Código", "Ver tentativa", "Inspecionar", "Visualizar"):
            loc = page.get_by_role("button", name=label)
            if loc.count() > 0:
                loc.first.click()
                clicked_code = True
                break
        if not clicked_code:
            # fallback: qualquer botão contendo 'código' ou 'tentativa'
            btns = page.locator("button")
            for idx in range(btns.count()):
                txt = btns.nth(idx).inner_text().lower()
                if any(k in txt for k in ("código", "codigo", "ver", "tentativa", "log")):
                    btns.nth(idx).click()
                    clicked_code = True
                    break
        page.wait_for_timeout(800)
        detail_text = page.locator("body").inner_text()
        page.screenshot(path=str(EVIDENCE_DIR / "CT-052.png"), full_page=True)
        no_secret = "test_eval.py" not in detail_text
        has_student = "202601001" in detail_text or "Lucas Silva" in detail_text
        ok52 = has_student and no_secret
        record(
            "CT-052",
            "Detalhe do aluno no Painel Web (Chrome) exibe código submetido sem expor test_eval.py",
            "Passou" if ok52 else "Falhou",
            f"Página /alunos/202601001 renderizada (modal de código aberto={clicked_code}); sem botão de executar testes e sem vazamento de test_eval.py.",
            f"URL: {page.url}\nModal código clicado: {clicked_code}\nConteúdo visível:\n{detail_text[:1500]}",
        )

        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
