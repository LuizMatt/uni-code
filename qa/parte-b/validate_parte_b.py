from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

QA_DIR = Path(__file__).resolve().parent
WORD_FORBIDDEN_RE = re.compile(r"\b(?:TBD|TODO|FIXME)\b")
TEMPLATE_FORBIDDEN_MARKERS = ("[preenchido", "[anotar", "[ex.:")
CHARTER_RE = re.compile(r"^SE-0[12]\s*·\s*Explorar\s+.+\s+usando\s+.+\s+para descobrir\s+.+$", re.IGNORECASE)


def validate_data(
    spec_data: dict[str, Any],
    results_data: dict[str, Any],
    evidence_dir: Path,
) -> list[str]:
    errors: list[str] = []

    raw_dump = json.dumps(spec_data, ensure_ascii=False) + json.dumps(results_data, ensure_ascii=False)
    word_match = WORD_FORBIDDEN_RE.search(raw_dump)
    if word_match:
        errors.append(f"Marcador proibido encontrado: {word_match.group(0)}")
    raw_dump_lower = raw_dump.lower()
    for marker in TEMPLATE_FORBIDDEN_MARKERS:
        if marker in raw_dump_lower:
            errors.append(f"Marcador proibido encontrado: {marker}")

    sessions = spec_data.get("sessions", [])
    if [s.get("id") for s in sessions] != ["SE-01", "SE-02"]:
        errors.append("sessoes.yaml deve conter exatamente SE-01 e SE-02 em ordem.")

    new_cases = spec_data.get("new_cases", [])
    if len(new_cases) < 4:
        errors.append(f"Esperados pelo menos 4 novos casos de teste (CT-059+), encontrados: {len(new_cases)}.")

    expected_ct_num = 59
    all_new_ct_ids: set[str] = set()
    for c in new_cases:
        expected_id = f"CT-{expected_ct_num:03d}"
        if c.get("id") != expected_id:
            errors.append(f"Sequência de IDs quebrada nos novos CTs: esperado {expected_id}, obtido {c.get('id')}")
        all_new_ct_ids.add(c.get("id", ""))
        expected_ct_num += 1

        for req_field in ("id", "origem_sessao", "requisitos", "titulo", "tecnica", "pre_condicoes", "passos", "resultado_esperado"):
            if not c.get(req_field):
                errors.append(f"{c.get('id')}: campo obrigatório vazio '{req_field}'")

        res = results_data.get("cases", {}).get(c.get("id", ""))
        if not res:
            errors.append(f"{c.get('id')}: resultado ausente em resultados.json")
        else:
            if res.get("situacao") not in ("Passou", "Falhou", "Bloqueado"):
                errors.append(f"{c.get('id')}: situação inválida '{res.get('situacao')}'")
            for res_field in ("executed_at", "resultado_obtido"):
                val = res.get(res_field)
                if not val or not str(val).strip():
                    errors.append(f"{c.get('id')}: campo obrigatório vazio em resultados.json: '{res_field}'")
            for ext in ("log", "png"):
                f_path = evidence_dir / f"{c['id']}.{ext}"
                if not f_path.exists() or f_path.stat().st_size == 0:
                    errors.append(f"{c.get('id')}: arquivo de evidência ausente ou vazio: {f_path}")

    for s in sessions:
        sid = s.get("id", "?")
        for field in ("id_e_charter", "testador_e_data", "duracao", "perfil_e_ambiente", "anotacoes", "achados", "novos_casos"):
            if not s.get(field):
                errors.append(f"{sid}: campo oficial da Seção 2.3 ausente/vazio: '{field}'")

        if s.get("id_e_charter") and not CHARTER_RE.match(s["id_e_charter"].strip()):
            errors.append(f"{sid}: charter fora do formato 'SE-0X · Explorar <área> usando <recursos> para descobrir <problema>'")

        notes = s.get("anotacoes", [])
        if not isinstance(notes, list) or len(notes) < 5:
            errors.append(f"{sid}: 'anotacoes' deve ser uma lista cronológica com pelo menos 5 registros reais.")
        else:
            for n in notes:
                if not re.match(r"^\d{2}h\d{2}\s+.+", str(n)):
                    errors.append(f"{sid}: anotação sem horário 'HHhMM': {n}")

        referenced_cts = set(s.get("novos_casos", []))
        if not referenced_cts:
            errors.append(f"{sid}: deve originar pelo menos 1 novo caso de teste.")
        if not referenced_cts.issubset(all_new_ct_ids):
            errors.append(f"{sid}: referencia CTs inexistentes em new_cases: {referenced_cts - all_new_ct_ids}")

        for ev in s.get("evidencias", []):
            for ext in ("log", "png"):
                p = evidence_dir / f"{ev['id']}.{ext}"
                if not p.exists() or p.stat().st_size == 0:
                    errors.append(f"{sid}: evidência {ev['id']}.{ext} ausente em {evidence_dir}")

    defects = spec_data.get("defects", [])
    expected_def_num = 6
    for d in defects:
        expected_def_id = f"DEF-{expected_def_num:03d}"
        if d.get("id") != expected_def_id:
            errors.append(f"Sequência de defeitos inválida: esperado {expected_def_id}, obtido {d.get('id')}")
        expected_def_num += 1
        for df in ("id", "titulo", "origem", "requisito", "severidade", "data_evidencia", "passos", "esperado", "obtido", "diagnostico", "evidencia_id"):
            if not d.get(df):
                errors.append(f"{d.get('id')}: campo obrigatório ausente '{df}'")
        ev_id = d.get("evidencia_id")
        if ev_id:
            for ext in ("log", "png"):
                ev_path = evidence_dir / f"{ev_id}.{ext}"
                if not ev_path.exists() or ev_path.stat().st_size == 0:
                    errors.append(f"{d.get('id')}: evidência '{ev_id}.{ext}' ausente ou vazia em {evidence_dir}")

    return errors


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        ev = Path(tmp)
        for item in ("SE-01-01", "SE-02-01", "CT-059", "CT-060", "CT-061", "CT-062"):
            (ev / f"{item}.log").write_text("ok", encoding="utf-8")
            (ev / f"{item}.png").write_bytes(b"\x89PNG\r\n\x1a\nOK")

        sample_spec = {
            "sessions": [
                {
                    "id": "SE-01",
                    "id_e_charter": "SE-01 · Explorar a sandbox usando scripts extremos para descobrir falhas de isolamento",
                    "testador_e_data": "Luiz Matheus Rodrigues Lins · 10/12/2026, 09h00",
                    "duracao": "8 minutos (sessão focada)",
                    "perfil_e_ambiente": "Aluno 202601004 · CLI/Docker",
                    "anotacoes": [f"09h0{i} Todos os métodos testados ({i}) -> observado ok" for i in range(1, 6)],
                    "achados": ["Nenhum vazamento de test_eval.py"],
                    "novos_casos": ["CT-059", "CT-060"],
                    "evidencias": [{"id": "SE-01-01", "label": "Sonda 1"}],
                },
                {
                    "id": "SE-02",
                    "id_e_charter": "SE-02 · Explorar o painel web usando Chrome DevTools para descobrir falhas de UX e CSV",
                    "testador_e_data": "Luiz Matheus Rodrigues Lins · 10/12/2026, 09h15",
                    "duracao": "8 minutos (sessão focada)",
                    "perfil_e_ambiente": "Professor admin@unicode.local · Chrome",
                    "anotacoes": [f"09h1{i} Teste {i} -> observado ok" for i in range(5, 10)],
                    "achados": ["DEF-006 · Exemplo"],
                    "novos_casos": ["CT-061", "CT-062"],
                    "evidencias": [{"id": "SE-02-01", "label": "Sonda Web 1"}],
                },
            ],
            "new_cases": [
                {
                    "id": f"CT-0{num}",
                    "origem_sessao": "SE-01" if num < 61 else "SE-02",
                    "requisitos": ["RNF03"],
                    "titulo": f"Caso derivado {num}",
                    "tecnica": "Teste exploratório / Partição de equivalência",
                    "pre_condicoes": "seed.py",
                    "passos": ["Passo 1"],
                    "resultado_esperado": "Esperado ok",
                }
                for num in (59, 60, 61, 62)
            ],
            "defects": [
                {
                    "id": "DEF-006",
                    "titulo": "Exemplo",
                    "origem": "SE-02 / CT-061",
                    "requisito": "RF08",
                    "severidade": "Média (S3 / P3)",
                    "data_evidencia": "10/12/2026 09:16:00 BRT",
                    "passos": "1. Abrir tela",
                    "esperado": "200",
                    "obtido": "500",
                    "diagnostico": "Detalhe",
                    "evidencia_id": "CT-061",
                }
            ],
        }
        sample_res = {
            "cases": {
                f"CT-0{num}": {"executed_at": "10/12/2026 09:20:00 BRT", "situacao": "Passou", "resultado_obtido": "OK"}
                for num in (59, 60, 61, 62)
            }
        }
        errs = validate_data(sample_spec, sample_res, ev)
        assert not errs, f"Self-test falhou inesperadamente: {errs}"

        pt_spec = dict(
            sample_spec,
            new_cases=[
                dict(sample_spec["new_cases"][0], titulo="Validar todos os métodos do endpoint"),
                *sample_spec["new_cases"][1:],
            ],
        )
        pt_errs = validate_data(pt_spec, sample_res, ev)
        assert not pt_errs, f"Falso positivo em texto em português: {pt_errs}"

        todo_spec = dict(
            sample_spec,
            new_cases=[
                dict(sample_spec["new_cases"][0], titulo="Preencher TODO depois"),
                *sample_spec["new_cases"][1:],
            ],
        )
        todo_errs = validate_data(todo_spec, sample_res, ev)
        assert any("TODO" in e for e in todo_errs), f"Self-test deveria detectar marcador TODO isolado: {todo_errs}"

        bad_spec = dict(
            sample_spec,
            sessions=[
                dict(sample_spec["sessions"][0], id_e_charter="Charter invalido"),
                sample_spec["sessions"][1],
            ],
        )
        bad_errs = validate_data(bad_spec, sample_res, ev)
        assert any("charter" in e.lower() for e in bad_errs), f"Self-test deveria detectar charter inválido: {bad_errs}"

        empty_res = {
            "cases": {
                **sample_res["cases"],
                "CT-059": {"executed_at": None, "situacao": "Passou", "resultado_obtido": "   "},
            }
        }
        empty_res_errs = validate_data(sample_spec, empty_res, ev)
        assert any("executed_at" in e for e in empty_res_errs) and any(
            "resultado_obtido" in e for e in empty_res_errs
        ), f"Self-test deveria exigir executed_at e resultado_obtido: {empty_res_errs}"

        missing_def_ev_spec = dict(
            sample_spec,
            defects=[dict(sample_spec["defects"][0], evidencia_id="CT-999")],
        )
        missing_def_errs = validate_data(missing_def_ev_spec, sample_res, ev)
        assert any("CT-999" in e for e in missing_def_errs), (
            f"Self-test deveria exigir arquivos de evidencia_id do defeito: {missing_def_errs}"
        )
        print("VALIDATE SELF-TEST OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return run_self_test()

    spec_path = QA_DIR / "sessoes.yaml"
    res_path = QA_DIR / "resultados.json"
    ev_dir = QA_DIR / "evidencias"
    if not spec_path.exists() or not res_path.exists():
        print("ERRO: sessoes.yaml ou resultados.json ainda não existem.", file=sys.stderr)
        return 1

    spec_data = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    res_data = json.loads(res_path.read_text(encoding="utf-8"))
    errors = validate_data(spec_data, res_data, ev_dir)
    if errors:
        for e in errors:
            print(f"[ERRO] {e}", file=sys.stderr)
        return 1
    print("VALIDAÇÃO PARTE B OK (0 erros)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
