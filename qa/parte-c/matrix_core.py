from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

EXPECTED_MAIN_IDS: set[str] = {
    *(f"RF{i:02d}" for i in range(1, 9)),
    *(f"RN{i:02d}" for i in range(1, 16)),
    *(f"RNF{i:02d}" for i in range(1, 7)),
    *(f"PM{i:02d}" for i in range(1, 12)),
}
EXPECTED_DOUBT_IDS: set[str] = {f"D{i:02d}" for i in range(1, 7)}
CATEGORY_LABELS: tuple[tuple[str, str], ...] = (
    ("RF", "Requisitos Funcionais (RF01–RF08)"),
    ("RN", "Regras de Negócio (RN01–RN15)"),
    ("RNF", "Requisitos Não Funcionais (RNF01–RNF06)"),
    ("PM", "Matriz de Permissões (PM01–PM11)"),
)
_CT_NUM_RE = re.compile(r"^CT-(\d+)$")
_DEF_HEADER_RE = re.compile(r"^##\s+(DEF-\d{3})\s*·\s*(.+?)\s*$")
_REQ_TOKEN_RE = re.compile(r"\b(?:RNF\d{2}|RF\d{2}|RN\d{2}|PM\d{2}|D\d{2})\b")


@dataclass(frozen=True)
class DefectInfo:
    id: str
    title: str
    origin: str
    requirements: tuple[str, ...]
    severity: str


@dataclass(frozen=True)
class MatrixRow:
    id: str
    categoria: str
    descricao: str
    ct_ids: tuple[str, ...]
    extras: tuple[str, ...]
    casos_formatados: str
    cobertura: str
    justificativa: str | None
    passed_cts: int
    failed_cts: int
    blocked_cts: int
    defects: tuple[str, ...]


@dataclass(frozen=True)
class CategorySummary:
    label: str
    key: str
    total: int
    covered: int
    uncovered: int
    pct: float


@dataclass(frozen=True)
class MatrixBundle:
    metadata: dict[str, Any]
    rows: tuple[MatrixRow, ...]
    doubt_rows: tuple[MatrixRow, ...]
    categories: tuple[CategorySummary, ...]
    subtotal_enunciado: CategorySummary
    total_geral: CategorySummary
    total_cts: int
    passed_cts: int
    failed_cts: int
    blocked_cts: int
    defects: tuple[DefectInfo, ...]


def _ct_sort_key(ct_id: str) -> int:
    match = _CT_NUM_RE.match(ct_id)
    if not match:
        raise ValueError(f"ID de caso de teste inválido: {ct_id!r}")
    return int(match.group(1))


def format_ct_list(ct_ids: list[str], extras: list[str] | None = None) -> str:
    """Ordena CT-NNN e compacta sequências de >= 3 consecutivos em 'CT-XXX a CT-YYY'."""
    unique_sorted = sorted(set(ct_ids), key=_ct_sort_key)
    parts: list[str] = []

    idx = 0
    n = len(unique_sorted)
    while idx < n:
        start = idx
        start_num = _ct_sort_key(unique_sorted[idx])
        while idx + 1 < n and _ct_sort_key(unique_sorted[idx + 1]) == start_num + (idx + 1 - start):
            idx += 1
        run_len = idx - start + 1
        if run_len >= 3:
            parts.append(f"{unique_sorted[start]} a {unique_sorted[idx]}")
        else:
            for pos in range(start, idx + 1):
                parts.append(unique_sorted[pos])
        idx += 1

    for extra in extras or []:
        if extra and extra not in parts:
            parts.append(extra)

    return ", ".join(parts) if parts else "—"


def parse_defects_markdown(path: Path) -> list[DefectInfo]:
    """Extrai fichas DEF-NNN (origem, requisitos violados e severidade) de defeitos.md."""
    if not path.exists():
        return []

    defects: list[DefectInfo] = []
    cur_id: str | None = None
    cur_title = ""
    cur_origin = ""
    cur_reqs: list[str] = []
    cur_sev = ""

    def flush() -> None:
        if cur_id is not None:
            defects.append(
                DefectInfo(
                    id=cur_id,
                    title=cur_title,
                    origin=cur_origin,
                    requirements=tuple(dict.fromkeys(cur_reqs)),
                    severity=cur_sev,
                )
            )

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        header = _DEF_HEADER_RE.match(line)
        if header:
            flush()
            cur_id = header.group(1)
            cur_title = header.group(2)
            cur_origin = ""
            cur_reqs = []
            cur_sev = ""
            continue
        if cur_id is None:
            continue
        if line.startswith("- **Origem:**"):
            cur_origin = line.split(":**", 1)[1].strip().strip("`")
        elif line.startswith("- **Requisito violado:**"):
            cur_reqs = _REQ_TOKEN_RE.findall(line.split(":**", 1)[1])
        elif line.startswith("- **Severidade / Prioridade:**"):
            cur_sev = line.split(":**", 1)[1].strip()

    flush()
    return sorted(defects, key=lambda d: int(d.id.split("-")[1]))


def _summarize(label: str, key: str, rows: list[MatrixRow]) -> CategorySummary:
    total = len(rows)
    covered = sum(1 for r in rows if r.cobertura == "Coberto")
    uncovered = total - covered
    pct = round((covered / total) * 100.0, 1) if total else 0.0
    return CategorySummary(
        label=label,
        key=key,
        total=total,
        covered=covered,
        uncovered=uncovered,
        pct=pct,
    )


def build_matrix_bundle(
    repo_root: Path,
    *,
    strict_expected_ids: bool = True,
) -> MatrixBundle:
    """Carrega fontes de Parte A/B/C, valida 5 regras de coerência e retorna MatrixBundle."""
    req_spec = yaml.safe_load(
        (repo_root / "qa" / "parte-c" / "requisitos.yaml").read_text(encoding="utf-8")
    )
    main_defs: list[dict[str, Any]] = req_spec.get("requirements", [])
    doubt_defs: list[dict[str, Any]] = req_spec.get("doubts", [])

    main_ids = [r["id"] for r in main_defs]
    doubt_ids = [d["id"] for d in doubt_defs]
    if len(main_ids) != len(set(main_ids)):
        raise ValueError("IDs duplicados em requisitos.yaml (requirements).")
    if len(doubt_ids) != len(set(doubt_ids)):
        raise ValueError("IDs duplicados em requisitos.yaml (doubts).")

    # Validação 1: Completude de requisitos esperados
    if strict_expected_ids:
        missing_main = sorted(EXPECTED_MAIN_IDS - set(main_ids))
        extra_main = sorted(set(main_ids) - EXPECTED_MAIN_IDS)
        if missing_main or extra_main:
            raise ValueError(
                f"Divergência nos 40 requisitos principais: faltando={missing_main}, extras={extra_main}"
            )
        missing_doubts = sorted(EXPECTED_DOUBT_IDS - set(doubt_ids))
        extra_doubts = sorted(set(doubt_ids) - EXPECTED_DOUBT_IDS)
        if missing_doubts or extra_doubts:
            raise ValueError(
                f"Divergência nas dúvidas D01–D06: faltando={missing_doubts}, extras={extra_doubts}"
            )

    known_ids = set(main_ids) | set(doubt_ids)

    # Carga de casos (Parte A + Parte B)
    part_a_cases: list[dict[str, Any]] = yaml.safe_load(
        (repo_root / "qa" / "parte-a" / "casos.yaml").read_text(encoding="utf-8")
    ).get("cases", [])
    part_b_cases: list[dict[str, Any]] = yaml.safe_load(
        (repo_root / "qa" / "parte-b" / "sessoes.yaml").read_text(encoding="utf-8")
    ).get("new_cases", [])
    all_cases = part_a_cases + part_b_cases

    # Carga de resultados (Parte A + Parte B)
    raw_ra: dict[str, Any] = json.loads(
        (repo_root / "qa" / "parte-a" / "resultados.json").read_text(encoding="utf-8")
    )
    ra_cases: dict[str, Any] = raw_ra.get("cases", raw_ra)
    rb_cases: dict[str, Any] = json.loads(
        (repo_root / "qa" / "parte-b" / "resultados.json").read_text(encoding="utf-8")
    ).get("cases", {})
    all_results: dict[str, dict[str, Any]] = {**ra_cases, **rb_cases}

    # Validação 2 & 3: Zero CT órfão e integridade referencial bidirecional
    req_to_cts: dict[str, list[str]] = {rid: [] for rid in known_ids}
    seen_case_ids: set[str] = set()
    for case in all_cases:
        cid = case["id"]
        if cid in seen_case_ids:
            raise ValueError(f"Caso de teste duplicado nos catálogos: {cid}")
        seen_case_ids.add(cid)

        reqs = case.get("requisitos") or []
        if not reqs:
            raise ValueError(f"Caso de teste órfão (sem requisito vinculado): {cid}")
        for rid in reqs:
            if rid not in known_ids:
                raise ValueError(f"{cid} referencia requisito desconhecido: {rid}")
            req_to_cts[rid].append(cid)

    missing_results = sorted(seen_case_ids - set(all_results.keys()))
    if missing_results:
        raise ValueError(f"Casos sem resultado em resultados.json: {missing_results}")

    # Carga e validação 5: Defeitos DEF-001..DEF-015
    defects_a = parse_defects_markdown(repo_root / "qa" / "parte-a" / "defeitos.md")
    defects_b = parse_defects_markdown(repo_root / "qa" / "parte-b" / "defeitos.md")
    all_defects = sorted(defects_a + defects_b, key=lambda d: int(d.id.split("-")[1]))
    defect_ids = {d.id for d in all_defects}

    req_to_defects: dict[str, list[str]] = {rid: [] for rid in known_ids}
    for d in all_defects:
        for rid in d.requirements:
            if rid not in known_ids:
                raise ValueError(f"{d.id} referencia requisito desconhecido: {rid}")
            req_to_defects[rid].append(d.id)

    for cid in seen_case_ids:
        res = all_results[cid]
        def_id = res.get("defeito_id")
        if res.get("situacao") == "Falhou" and def_id:
            if def_id not in defect_ids:
                raise ValueError(f"{cid} aponta para defeito ausente de defeitos.md: {def_id}")

    def build_row(item: dict[str, Any]) -> MatrixRow:
        rid = item["id"]
        cts = sorted(set(req_to_cts[rid]), key=_ct_sort_key)
        extras = list(item.get("extras") or [])
        cobertura = item["cobertura"]
        justificativa = item.get("justificativa")

        if cobertura == "Coberto" and not cts and not extras:
            raise ValueError(f"Requisito {rid} marcado como Coberto mas não tem CTs nem extras.")
        if cobertura != "Coberto" and not justificativa:
            raise ValueError(f"Requisito {rid} não coberto exige justificativa explícita.")

        passed = sum(1 for c in cts if all_results[c]["situacao"] == "Passou")
        failed = sum(1 for c in cts if all_results[c]["situacao"] == "Falhou")
        blocked = sum(1 for c in cts if all_results[c]["situacao"] == "Bloqueado")
        defs = tuple(sorted(set(req_to_defects[rid]), key=lambda x: int(x.split("-")[1])))

        return MatrixRow(
            id=rid,
            categoria=item["categoria"],
            descricao=item["descricao"],
            ct_ids=tuple(cts),
            extras=tuple(extras),
            casos_formatados=format_ct_list(cts, extras),
            cobertura=cobertura,
            justificativa=justificativa,
            passed_cts=passed,
            failed_cts=failed,
            blocked_cts=blocked,
            defects=defs,
        )

    main_rows = [build_row(item) for item in main_defs]
    doubt_rows = [build_row(item) for item in doubt_defs]

    categories = tuple(
        _summarize(label, key, [r for r in main_rows if r.categoria == key])
        for key, label in CATEGORY_LABELS
    )
    subtotal_enunciado = _summarize(
        "Subtotal Enunciado (RF + RN + RNF)",
        "RF+RN+RNF",
        [r for r in main_rows if r.categoria in ("RF", "RN", "RNF")],
    )
    total_geral = _summarize(
        "Total Geral (Plano de Testes · Seção 4.5)",
        "TOTAL",
        main_rows,
    )

    total_cts = len(seen_case_ids)
    passed_cts = sum(1 for c in seen_case_ids if all_results[c]["situacao"] == "Passou")
    failed_cts = sum(1 for c in seen_case_ids if all_results[c]["situacao"] == "Falhou")
    blocked_cts = sum(1 for c in seen_case_ids if all_results[c]["situacao"] == "Bloqueado")

    return MatrixBundle(
        metadata=req_spec.get("metadata", {}),
        rows=tuple(main_rows),
        doubt_rows=tuple(doubt_rows),
        categories=categories,
        subtotal_enunciado=subtotal_enunciado,
        total_geral=total_geral,
        total_cts=total_cts,
        passed_cts=passed_cts,
        failed_cts=failed_cts,
        blocked_cts=blocked_cts,
        defects=tuple(all_defects),
    )
