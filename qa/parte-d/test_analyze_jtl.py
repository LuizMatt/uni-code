from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from analyze_jtl import (  # noqa: E402
    analyze_carga_jtl,
    analyze_stress_jtl,
    percentile,
    summarize_docker_stats,
)


def _write_jtl(path: Path, rows: list[dict[str, object]]) -> None:
    fieldnames = [
        "timeStamp",
        "elapsed",
        "label",
        "responseCode",
        "responseMessage",
        "threadName",
        "dataType",
        "success",
        "failureMessage",
        "bytes",
        "sentBytes",
        "grpThreads",
        "allThreads",
        "URL",
        "Latency",
        "IdleTime",
        "Connect",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            full = {k: "" for k in fieldnames}
            full.update(row)
            writer.writerow(full)


def test_percentile_linear_interpolation() -> None:
    vals = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0]
    assert round(percentile(vals, 50), 2) == 55.0
    assert round(percentile(vals, 95), 2) == 95.5


def test_analyze_carga_jtl_passes_rnf05(tmp_path: Path) -> None:
    jtl = tmp_path / "carga.jtl"
    base_ts = 1_700_000_000_000
    rows = []
    for i in range(100):
        rows.append(
            {
                "timeStamp": base_ts + i * 1000,
                "elapsed": 120 + (i % 50),
                "label": "05 Detalhe do Aluno (RNF05)",
                "responseCode": "200",
                "responseMessage": "OK",
                "success": "true",
                "allThreads": "50",
            }
        )
        rows.append(
            {
                "timeStamp": base_ts + i * 1000 + 200,
                "elapsed": 180 + (i % 40),
                "label": "06 Exportacao CSV de Notas (RNF05)",
                "responseCode": "200",
                "responseMessage": "OK",
                "success": "true",
                "allThreads": "50",
            }
        )
    _write_jtl(jtl, rows)
    res = analyze_carga_jtl(jtl)
    assert res["rnf05_atendido"] is True
    assert res["total"]["samples"] == 200
    assert res["total"]["error_pct"] == 0.0
    assert res["by_label"]["05 Detalhe do Aluno (RNF05)"]["p95_ms"] < 800
    assert res["by_label"]["06 Exportacao CSV de Notas (RNF05)"]["p95_ms"] < 800


def test_analyze_stress_jtl_identifies_capacity_rupture_and_recovery(tmp_path: Path) -> None:
    jtl = tmp_path / "stress.jtl"
    base_ts = 1_700_000_000_000
    step_profiles = [
        (0, 50, 120, 0),
        (120, 100, 220, 0),
        (240, 200, 450, 0),
        (360, 400, 700, 0),
        (480, 600, 1800, 2),
        (600, 800, 6200, 15),
        (720, 50, 140, 0),
    ]
    rows = []
    for start_s, users, latency_ms, fail_count in step_profiles:
        for i in range(100):
            ok = i >= fail_count
            rows.append(
                {
                    "timeStamp": base_ts + (start_s + 10 + i) * 1000,
                    "elapsed": latency_ms,
                    "label": "05 Detalhe do Aluno (RNF05)",
                    "responseCode": "200" if ok else "Non HTTP response code: java.net.SocketTimeoutException",
                    "responseMessage": "OK" if ok else "Read timed out",
                    "success": "true" if ok else "false",
                    "failureMessage": "" if ok else "Read timed out",
                    "allThreads": str(users),
                }
            )
            rows.append(
                {
                    "timeStamp": base_ts + (start_s + 10 + i) * 1000 + 100,
                    "elapsed": int(latency_ms * 0.9),
                    "label": "06 Exportacao CSV de Notas (RNF05)",
                    "responseCode": "200" if ok else "500",
                    "responseMessage": "OK" if ok else "Internal Server Error",
                    "success": "true" if ok else "false",
                    "allThreads": str(users),
                }
            )
    _write_jtl(jtl, rows)
    res = analyze_stress_jtl(jtl, max_stress_users=800)
    assert res["capacidade_usuarios"] == 400
    assert res["ruptura_usuarios"] == 800
    assert res["recuperacao_ok"] is True
    assert len(res["steps"]) == 7
    assert res["steps"][-1]["step_name"] == "Recuperação"
    assert len(res["top_errors"]) >= 1


def test_summarize_docker_stats_parses_peak_cpu_and_mem(tmp_path: Path) -> None:
    stats_csv = tmp_path / "docker_stats.csv"
    stats_csv.write_text(
        "timestamp_brt,elapsed_s,name,cpu_pct,mem_usage,mem_pct\n"
        "10/12/2026 23:10:00 BRT,600,unicode-web-qa,185.40%,142.5MiB / 7.7GiB,1.81%\n"
        "10/12/2026 23:10:00 BRT,600,unicode-postgres-1,38.20%,95.1MiB / 7.7GiB,1.21%\n"
        "10/12/2026 23:10:05 BRT,605,unicode-web-qa,210.00%,150.0MiB / 7.7GiB,1.90%\n"
        "10/12/2026 23:10:05 BRT,605,unicode-postgres-1,44.10%,98.0MiB / 7.7GiB,1.24%\n",
        encoding="utf-8",
    )
    summary = summarize_docker_stats(stats_csv)
    assert summary["containers"]["unicode-web-qa"]["max_cpu_pct"] == 210.0
    assert summary["containers"]["unicode-postgres-1"]["max_cpu_pct"] == 44.1
