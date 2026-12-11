from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from matrix_core import (  # noqa: E402
    build_matrix_bundle,
    format_ct_list,
    parse_defects_markdown,
)


def test_format_ct_list_compacts_runs_of_three_or_more() -> None:
    assert (
        format_ct_list(["CT-001", "CT-002", "CT-003", "CT-004", "CT-007"])
        == "CT-001 a CT-004, CT-007"
    )
    assert format_ct_list(["CT-012", "CT-013"]) == "CT-012, CT-013"
    assert (
        format_ct_list(
            ["CT-028", "CT-029", "CT-030", "CT-031", "CT-032", "CT-061"],
            extras=["SE-01"],
        )
        == "CT-028 a CT-032, CT-061, SE-01"
    )
    assert (
        format_ct_list([], extras=["Teste de carga e stress (Parte D — JMeter)", "SE-01"])
        == "Teste de carga e stress (Parte D — JMeter), SE-01"
    )
    assert format_ct_list([], extras=[]) == "—"


def test_parse_defects_markdown_extracts_all_15_real_defects() -> None:
    part_a = parse_defects_markdown(REPO_ROOT / "qa" / "parte-a" / "defeitos.md")
    part_b = parse_defects_markdown(REPO_ROOT / "qa" / "parte-b" / "defeitos.md")
    all_defects = {d.id: d for d in part_a + part_b}
    assert set(all_defects.keys()) == {f"DEF-{i:03d}" for i in range(1, 16)}
    assert "RNF03" in all_defects["DEF-001"].requirements
    assert "RNF02" in all_defects["DEF-014"].requirements
    assert "RF08" in all_defects["DEF-015"].requirements


def test_build_matrix_bundle_rejects_orphan_ct(tmp_path: Path) -> None:
    (tmp_path / "qa" / "parte-a").mkdir(parents=True)
    (tmp_path / "qa" / "parte-b").mkdir(parents=True)
    (tmp_path / "qa" / "parte-c").mkdir(parents=True)

    (tmp_path / "qa" / "parte-c" / "requisitos.yaml").write_text(
        yaml.safe_dump(
            {
                "metadata": {"sistema": "UniCode", "commit_testado": "4d99ccd"},
                "requirements": [
                    {
                        "id": "RF01",
                        "categoria": "RF",
                        "descricao": "Login",
                        "extras": [],
                        "cobertura": "Coberto",
                        "justificativa": None,
                    }
                ],
                "doubts": [],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (tmp_path / "qa" / "parte-a" / "casos.yaml").write_text(
        yaml.safe_dump(
            {
                "cases": [
                    {"id": "CT-001", "requisitos": ["RF01"]},
                    {"id": "CT-002", "requisitos": []},
                ]
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "qa" / "parte-a" / "resultados.json").write_text(
        json.dumps(
            {
                "CT-001": {"situacao": "Passou", "defeito_id": None},
                "CT-002": {"situacao": "Passou", "defeito_id": None},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "qa" / "parte-a" / "defeitos.md").write_text("", encoding="utf-8")
    (tmp_path / "qa" / "parte-b" / "sessoes.yaml").write_text(
        yaml.safe_dump({"sessions": [], "new_cases": []}), encoding="utf-8"
    )
    (tmp_path / "qa" / "parte-b" / "resultados.json").write_text(
        json.dumps({"cases": {}}), encoding="utf-8"
    )
    (tmp_path / "qa" / "parte-b" / "defeitos.md").write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="CT-002"):
        build_matrix_bundle(tmp_path, strict_expected_ids=False)


def test_build_matrix_bundle_rejects_unknown_requirement_in_ct(tmp_path: Path) -> None:
    (tmp_path / "qa" / "parte-a").mkdir(parents=True)
    (tmp_path / "qa" / "parte-b").mkdir(parents=True)
    (tmp_path / "qa" / "parte-c").mkdir(parents=True)

    (tmp_path / "qa" / "parte-c" / "requisitos.yaml").write_text(
        yaml.safe_dump(
            {
                "metadata": {"sistema": "UniCode", "commit_testado": "4d99ccd"},
                "requirements": [
                    {
                        "id": "RF01",
                        "categoria": "RF",
                        "descricao": "Login",
                        "extras": [],
                        "cobertura": "Coberto",
                        "justificativa": None,
                    }
                ],
                "doubts": [],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (tmp_path / "qa" / "parte-a" / "casos.yaml").write_text(
        yaml.safe_dump({"cases": [{"id": "CT-001", "requisitos": ["RF01", "RF99"]}]}),
        encoding="utf-8",
    )
    (tmp_path / "qa" / "parte-a" / "resultados.json").write_text(
        json.dumps({"CT-001": {"situacao": "Passou", "defeito_id": None}}),
        encoding="utf-8",
    )
    (tmp_path / "qa" / "parte-a" / "defeitos.md").write_text("", encoding="utf-8")
    (tmp_path / "qa" / "parte-b" / "sessoes.yaml").write_text(
        yaml.safe_dump({"sessions": [], "new_cases": []}), encoding="utf-8"
    )
    (tmp_path / "qa" / "parte-b" / "resultados.json").write_text(
        json.dumps({"cases": {}}), encoding="utf-8"
    )
    (tmp_path / "qa" / "parte-b" / "defeitos.md").write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="RF99"):
        build_matrix_bundle(tmp_path, strict_expected_ids=False)


def test_build_matrix_bundle_real_repo_coherence() -> None:
    bundle = build_matrix_bundle(REPO_ROOT)

    assert len(bundle.rows) == 40
    assert len(bundle.doubt_rows) == 6
    assert bundle.subtotal_enunciado.total == 29
    assert bundle.subtotal_enunciado.covered == 29
    assert bundle.subtotal_enunciado.pct == 100.0
    assert bundle.total_geral.total == 40
    assert bundle.total_geral.covered == 40
    assert bundle.total_geral.pct == 100.0

    assert bundle.total_cts == 68
    assert bundle.passed_cts == 55
    assert bundle.failed_cts == 13
    assert bundle.blocked_cts == 0
    assert len(bundle.defects) == 15

    rnf05 = next(r for r in bundle.rows if r.id == "RNF05")
    assert "Parte D" in rnf05.casos_formatados
    assert rnf05.cobertura == "Coberto"

    # Todos os 68 CTs devem aparecer em pelo menos uma linha (requisitos ou dúvidas)
    mapped_cts = {ct for row in (*bundle.rows, *bundle.doubt_rows) for ct in row.ct_ids}
    assert mapped_cts == {f"CT-{i:03d}" for i in range(1, 69)}
