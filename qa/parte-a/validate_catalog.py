from __future__ import annotations

import sys
from pathlib import Path

import yaml

REQUIRED_REQS = {
    *(f"RF{i:02d}" for i in range(1, 9)),
    *(f"RN{i:02d}" for i in range(1, 16)),
    "RNF01",
    "RNF02",
    "RNF03",
    "RNF04",
    "RNF06",
    *(f"PM{i:02d}" for i in range(1, 12)),
    *(f"D{i:02d}" for i in range(1, 7)),
}
REQUIRED_TECHNIQUES = (
    "Partição de equivalência",
    "Análise de valor limite",
    "Tabela de decisão",
    "Transição de estados",
)
FORBIDDEN_MARKERS = ("TBD", "TODO", "[preenchido", "FIXME")
VALID_CHANNELS = {
    "cli_login",
    "cli_student",
    "cli_admin",
    "sandbox",
    "api",
    "web_chrome",
    "sql",
}


def main() -> int:
    path = Path(__file__).parent / "casos.yaml"
    if not path.exists():
        print(f"ERRO: arquivo não encontrado: {path}")
        return 1

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = data.get("cases", [])
    assert len(cases) == 58, f"Esperado 58 casos, encontrado {len(cases)}"

    ids = [c["id"] for c in cases]
    expected_ids = [f"CT-{i:03d}" for i in range(1, 59)]
    assert ids == expected_ids, "IDs devem ser sequenciais de CT-001 a CT-058"

    covered_reqs: set[str] = set()
    covered_techs: set[str] = set()
    for c in cases:
        for field in (
            "id",
            "bloco",
            "requisitos",
            "titulo",
            "tecnica",
            "pre_condicoes",
            "passos",
            "resultado_esperado",
            "canal",
        ):
            assert c.get(field), f"{c['id']}: campo obrigatório '{field}' vazio"
        assert c["canal"] in VALID_CHANNELS, f"{c['id']}: canal inválido '{c['canal']}'"
        blob = yaml.safe_dump(c, allow_unicode=True)
        for marker in FORBIDDEN_MARKERS:
            assert marker not in blob, f"{c['id']}: contém placeholder proibido '{marker}'"
        covered_reqs.update(c["requisitos"])
        for t in REQUIRED_TECHNIQUES:
            if c["tecnica"].startswith(t):
                covered_techs.add(t)

    missing_reqs = sorted(REQUIRED_REQS - covered_reqs)
    assert not missing_reqs, f"Requisitos sem cobertura no catálogo: {missing_reqs}"
    missing_techs = sorted(set(REQUIRED_TECHNIQUES) - covered_techs)
    assert not missing_techs, f"Técnicas obrigatórias ausentes: {missing_techs}"

    print(
        f"OK: {len(cases)} casos validados, {len(REQUIRED_REQS)} requisitos cobertos, "
        f"4 técnicas obrigatórias presentes."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
