from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_jmx import build_stress_steps  # noqa: E402

CRITICAL_LABELS = (
    "05 Detalhe do Aluno (RNF05)",
    "06 Exportacao CSV de Notas (RNF05)",
)

LABEL_ORDER = (
    "01 Auth Me",
    "02 Dashboard Overview",
    "03 Lista de Alunos",
    "04 Detalhe da Unidade",
    "05 Detalhe do Aluno (RNF05)",
    "06 Exportacao CSV de Notas (RNF05)",
)


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return float(sorted_vals[f])
    return float(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f))


def _load_jtl_rows(jtl_path: Path) -> list[dict[str, str]]:
    with jtl_path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        return list(csv.DictReader(f))


def summarize_samples(
    rows: list[dict[str, str]], *, window_seconds_override: float | None = None
) -> dict[str, Any]:
    if not rows:
        return {
            "samples": 0,
            "failures": 0,
            "error_pct": 0.0,
            "avg_ms": 0.0,
            "min_ms": 0.0,
            "max_ms": 0.0,
            "median_ms": 0.0,
            "p90_ms": 0.0,
            "p95_ms": 0.0,
            "p99_ms": 0.0,
            "throughput_rps": 0.0,
            "duration_s": 0.0,
            "rnf05_ok": False,
        }

    elapsed_vals = sorted(float(r["elapsed"]) for r in rows)
    timestamps = [int(r["timeStamp"]) for r in rows]
    end_timestamps = [int(r["timeStamp"]) + int(float(r["elapsed"])) for r in rows]
    duration_s = (
        window_seconds_override
        if window_seconds_override is not None and window_seconds_override > 0
        else max((max(end_timestamps) - min(timestamps)) / 1000.0, 1.0)
    )
    failures = sum(1 for r in rows if r.get("success", "").strip().lower() != "true")
    count = len(rows)
    error_pct = (failures / count) * 100.0
    p95_ms = percentile(elapsed_vals, 95.0)
    return {
        "samples": count,
        "failures": failures,
        "error_pct": round(error_pct, 2),
        "avg_ms": round(sum(elapsed_vals) / count, 1),
        "min_ms": round(elapsed_vals[0], 1),
        "max_ms": round(elapsed_vals[-1], 1),
        "median_ms": round(percentile(elapsed_vals, 50.0), 1),
        "p90_ms": round(percentile(elapsed_vals, 90.0), 1),
        "p95_ms": round(p95_ms, 1),
        "p99_ms": round(percentile(elapsed_vals, 99.0), 1),
        "throughput_rps": round(count / duration_s, 2),
        "duration_s": round(duration_s, 1),
        "rnf05_ok": (p95_ms < 800.0) and (error_pct < 1.0),
    }


def _collect_top_errors(rows: list[dict[str, str]], limit: int = 10) -> list[dict[str, Any]]:
    counter: Counter[tuple[str, str, str]] = Counter()
    for r in rows:
        if r.get("success", "").strip().lower() != "true":
            label = r.get("label", "")
            code = r.get("responseCode", "").strip()
            msg = (r.get("failureMessage") or r.get("responseMessage") or "").strip()
            counter[(label, code, msg)] += 1
    total_samples = max(len(rows), 1)
    return [
        {
            "label": label,
            "response_code": code,
            "message": msg,
            "count": cnt,
            "pct_of_total": round((cnt / total_samples) * 100.0, 2),
        }
        for (label, code, msg), cnt in counter.most_common(limit)
    ]


def analyze_carga_jtl(jtl_path: Path) -> dict[str, Any]:
    rows = _load_jtl_rows(jtl_path)
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        grouped[r["label"]].append(r)

    ordered_labels = [lbl for lbl in LABEL_ORDER if lbl in grouped] + sorted(
        lbl for lbl in grouped if lbl not in LABEL_ORDER
    )
    by_label = {lbl: summarize_samples(grouped[lbl]) for lbl in ordered_labels}
    total = summarize_samples(rows)

    critical_ok = all(
        by_label[lbl]["rnf05_ok"] for lbl in CRITICAL_LABELS if lbl in by_label
    ) and all(lbl in by_label for lbl in CRITICAL_LABELS)

    return {
        "jtl_path": str(jtl_path),
        "users": 50,
        "total": total,
        "by_label": by_label,
        "ordered_labels": ordered_labels,
        "rnf05_atendido": critical_ok,
        "top_errors": _collect_top_errors(rows),
    }


def analyze_stress_jtl(
    jtl_path: Path,
    *,
    max_stress_users: int = 800,
    step_duration: int = 120,
    recovery_duration: int = 180,
) -> dict[str, Any]:
    rows = _load_jtl_rows(jtl_path)
    if not rows:
        raise ValueError(f"Arquivo JTL vazio: {jtl_path}")

    t0 = min(int(r["timeStamp"]) for r in rows)
    schedule = build_stress_steps(
        max_users=max_stress_users,
        step_duration=step_duration,
        recovery_duration=recovery_duration,
    )

    windows: list[tuple[str, int, float, float]] = []
    for idx, step in enumerate(schedule):
        start_s = float(idx * step_duration)
        end_s = float((idx + 1) * step_duration)
        windows.append((f"Degrau {idx + 1}", step.total_users, start_s, end_s))
    peak_end = float(len(schedule) * step_duration)
    windows.append(("Recuperação", 50, peak_end, peak_end + float(recovery_duration) + 30.0))

    step_results: list[dict[str, Any]] = []
    for step_name, users, start_s, end_s in windows:
        w_rows = [
            r
            for r in rows
            if start_s <= ((int(r["timeStamp"]) - t0) / 1000.0) < end_s
        ]
        nominal_dur = (
            float(recovery_duration) if step_name == "Recuperação" else float(step_duration)
        )
        overall = summarize_samples(w_rows, window_seconds_override=nominal_dur)
        by_critical: dict[str, Any] = {}
        for lbl in CRITICAL_LABELS:
            c_rows = [r for r in w_rows if r["label"] == lbl]
            by_critical[lbl] = summarize_samples(c_rows, window_seconds_override=nominal_dur)

        p95_05 = by_critical[CRITICAL_LABELS[0]]["p95_ms"]
        p95_06 = by_critical[CRITICAL_LABELS[1]]["p95_ms"]
        max_critical_p95 = max(p95_05, p95_06)
        max_critical_err = max(
            by_critical[CRITICAL_LABELS[0]]["error_pct"],
            by_critical[CRITICAL_LABELS[1]]["error_pct"],
            overall["error_pct"],
        )
        rnf05_ok = (max_critical_p95 < 800.0) and (max_critical_err < 1.0) and overall["samples"] > 0
        rupture = (overall["error_pct"] > 5.0) or (max_critical_p95 > 5000.0) or (overall["p95_ms"] > 5000.0)

        step_results.append(
            {
                "step_name": step_name,
                "users": users,
                "window_s": [int(start_s), int(min(end_s, peak_end + recovery_duration))],
                "samples": overall["samples"],
                "avg_ms": overall["avg_ms"],
                "p95_geral_ms": overall["p95_ms"],
                "p95_detalhe_aluno_ms": p95_05,
                "p95_export_csv_ms": p95_06,
                "error_pct": overall["error_pct"],
                "throughput_rps": overall["throughput_rps"],
                "rnf05_ok": rnf05_ok,
                "rupture": rupture,
                "critical": by_critical,
            }
        )

    load_steps = [s for s in step_results if s["step_name"] != "Recuperação"]
    recovery_step = step_results[-1]

    capacidade_usuarios: int | None = None
    for s in load_steps:
        if s["rnf05_ok"]:
            capacidade_usuarios = s["users"]
        else:
            break

    ruptura_step = next((s for s in load_steps if s["rupture"]), None)
    ruptura_usuarios = ruptura_step["users"] if ruptura_step else None
    recuperacao_ok = recovery_step["rnf05_ok"]

    grouped_all: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        grouped_all[r["label"]].append(r)
    by_label_all = {
        lbl: summarize_samples(grouped_all[lbl])
        for lbl in LABEL_ORDER
        if lbl in grouped_all
    }
    worst_label = (
        max(by_label_all.items(), key=lambda kv: kv[1]["p95_ms"])[0]
        if by_label_all
        else None
    )

    return {
        "jtl_path": str(jtl_path),
        "max_stress_users": max_stress_users,
        "total": summarize_samples(rows),
        "by_label_overall": by_label_all,
        "worst_label": worst_label,
        "steps": step_results,
        "capacidade_usuarios": capacidade_usuarios,
        "ruptura_usuarios": ruptura_usuarios,
        "recuperacao_ok": recuperacao_ok,
        "top_errors": _collect_top_errors(rows),
    }


def _parse_pct(raw: str) -> float:
    cleaned = raw.strip().rstrip("%").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def summarize_docker_stats(csv_path: Path) -> dict[str, Any]:
    if not csv_path.is_file():
        return {"containers": {}, "sample_count": 0}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        grouped[r["name"]].append(r)

    containers: dict[str, Any] = {}
    for name, c_rows in grouped.items():
        cpus = [_parse_pct(r["cpu_pct"]) for r in c_rows]
        mems = [_parse_pct(r["mem_pct"]) for r in c_rows]
        peak_row = max(c_rows, key=lambda r: _parse_pct(r["cpu_pct"]))
        containers[name] = {
            "samples": len(c_rows),
            "avg_cpu_pct": round(sum(cpus) / len(cpus), 2),
            "max_cpu_pct": round(max(cpus), 2),
            "max_mem_pct": round(max(mems), 2),
            "peak_mem_usage": peak_row["mem_usage"],
            "peak_timestamp_brt": peak_row["timestamp_brt"],
            "peak_elapsed_s": int(float(peak_row.get("elapsed_s", "0") or 0)),
        }
    return {"containers": containers, "sample_count": len(rows)}


def build_metrics_bundle(repo_root: Path, *, max_stress_users: int = 800) -> dict[str, Any]:
    qa_dir = repo_root / "qa" / "parte-d"
    ev_dir = qa_dir / "evidencias"
    env_path = ev_dir / "ambiente.json"
    env_info = json.loads(env_path.read_text(encoding="utf-8")) if env_path.is_file() else {}

    carga_jtl = repo_root / "jmeter" / "resultados" / "carga.jtl"
    stress_jtl = repo_root / "jmeter" / "resultados" / "stress.jtl"
    docker_csv = ev_dir / "docker_stats.csv"

    bundle = {
        "ambiente": env_info,
        "carga": analyze_carga_jtl(carga_jtl) if carga_jtl.is_file() else None,
        "stress": (
            analyze_stress_jtl(stress_jtl, max_stress_users=max_stress_users)
            if stress_jtl.is_file()
            else None
        ),
        "docker_stats": summarize_docker_stats(docker_csv),
    }

    out_path = qa_dir / "metricas.json"
    out_path.write_text(
        json.dumps(bundle, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return bundle


def main() -> int:
    parser = argparse.ArgumentParser(description="Analisa JTLs e docker stats da Parte D.")
    parser.add_argument("--max-stress-users", type=int, default=800)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    bundle = build_metrics_bundle(repo_root, max_stress_users=args.max_stress_users)
    print(f"[OK] metricas.json atualizado em {repo_root / 'qa' / 'parte-d' / 'metricas.json'}")
    if bundle["carga"]:
        print(f"  Carga RNF05 atendido: {bundle['carga']['rnf05_atendido']}")
    if bundle["stress"]:
        print(
            f"  Stress -> capacidade={bundle['stress']['capacidade_usuarios']}, "
            f"ruptura={bundle['stress']['ruptura_usuarios']}, "
            f"recuperacao_ok={bundle['stress']['recuperacao_ok']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
