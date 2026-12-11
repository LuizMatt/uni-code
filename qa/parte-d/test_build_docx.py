from __future__ import annotations

import json
import sys
from pathlib import Path

import docx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_docx import build_all  # noqa: E402


def _create_dummy_png(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (600, 300), (240, 245, 250)).save(path)


def test_build_docx_enforces_arial_and_all_sections(tmp_path: Path) -> None:
    qa_d = tmp_path / "qa" / "parte-d"
    ev = qa_d / "evidencias"
    qa_c = tmp_path / "qa" / "parte-c"
    ev.mkdir(parents=True)
    qa_c.mkdir(parents=True)

    for name in (
        "01-arvore-jmeter.png",
        "02-carga-statistics.png",
        "03-stress-active-threads.png",
        "04-stress-response-times.png",
        "05-stress-percentiles-over-time.png",
        "06-stress-total-tps.png",
        "07-stress-response-codes.png",
        "08-docker-stats-pico.png",
        "09-resumo-capacidade-ruptura.png",
    ):
        _create_dummy_png(ev / name)

    (qa_c / "resumo-cobertura.json").write_text(
        json.dumps(
            {
                "total_cts": 68,
                "passed_cts": 55,
                "failed_cts": 13,
                "blocked_cts": 0,
                "total_defects": 15,
            }
        ),
        encoding="utf-8",
    )

    sample_metrics = {
        "ambiente": {
            "cpu": "AMD Ryzen 5",
            "cores": 6,
            "logical_processors": 12,
            "ram_gb": 16.0,
            "os": "Microsoft Windows 11",
            "java_version": 'openjdk version "25.0.4.1" 2026-08-18 LTS',
            "jmeter_version": "Apache JMeter 5.6.3",
            "docker_version": "Docker version 29.9.2",
            "api_mode": "docker",
            "commit_testado": "4d99ccd",
        },
        "carga": {
            "users": 50,
            "rnf05_atendido": True,
            "ordered_labels": [
                "01 Auth Me",
                "05 Detalhe do Aluno (RNF05)",
                "06 Exportacao CSV de Notas (RNF05)",
            ],
            "total": {
                "samples": 3000,
                "avg_ms": 42.0,
                "p95_ms": 110.0,
                "error_pct": 0.0,
                "throughput_rps": 10.0,
                "rnf05_ok": True,
            },
            "by_label": {
                "01 Auth Me": {"samples": 50, "avg_ms": 12.0, "p95_ms": 25.0, "error_pct": 0.0, "throughput_rps": 0.2, "rnf05_ok": True},
                "05 Detalhe do Aluno (RNF05)": {"samples": 1475, "avg_ms": 45.0, "p95_ms": 115.0, "error_pct": 0.0, "throughput_rps": 4.9, "rnf05_ok": True},
                "06 Exportacao CSV de Notas (RNF05)": {"samples": 1475, "avg_ms": 41.0, "p95_ms": 108.0, "error_pct": 0.0, "throughput_rps": 4.9, "rnf05_ok": True},
            },
            "top_errors": [],
        },
        "stress": {
            "max_stress_users": 800,
            "capacidade_usuarios": 400,
            "ruptura_usuarios": 800,
            "recuperacao_ok": True,
            "worst_label": "05 Detalhe do Aluno (RNF05)",
            "steps": [
                {"step_name": "Degrau 1", "users": 50, "samples": 500, "avg_ms": 30.0, "p95_geral_ms": 90.0, "p95_detalhe_aluno_ms": 95.0, "p95_export_csv_ms": 88.0, "error_pct": 0.0, "throughput_rps": 4.2, "rnf05_ok": True, "rupture": False},
                {"step_name": "Degrau 4", "users": 400, "samples": 4000, "avg_ms": 310.0, "p95_geral_ms": 650.0, "p95_detalhe_aluno_ms": 690.0, "p95_export_csv_ms": 640.0, "error_pct": 0.2, "throughput_rps": 33.3, "rnf05_ok": True, "rupture": False},
                {"step_name": "Degrau 6", "users": 800, "samples": 5000, "avg_ms": 3100.0, "p95_geral_ms": 6100.0, "p95_detalhe_aluno_ms": 6400.0, "p95_export_csv_ms": 5900.0, "error_pct": 14.5, "throughput_rps": 41.6, "rnf05_ok": False, "rupture": True},
                {"step_name": "Recuperação", "users": 50, "samples": 750, "avg_ms": 35.0, "p95_geral_ms": 100.0, "p95_detalhe_aluno_ms": 105.0, "p95_export_csv_ms": 96.0, "error_pct": 0.0, "throughput_rps": 4.1, "rnf05_ok": True, "rupture": False},
            ],
            "top_errors": [{"label": "05 Detalhe do Aluno (RNF05)", "response_code": "500", "message": "PoolTimeout", "count": 120, "pct_of_total": 2.4}],
        },
        "docker_stats": {
            "sample_count": 100,
            "containers": {
                "unicode-web-qa": {"avg_cpu_pct": 95.0, "max_cpu_pct": 140.0, "max_mem_pct": 2.1, "peak_mem_usage": "160MiB / 7.7GiB", "peak_timestamp_brt": "10/12/2026 23:30:00 BRT", "peak_elapsed_s": 630},
                "unicode-postgres-1": {"avg_cpu_pct": 22.0, "max_cpu_pct": 42.0, "max_mem_pct": 1.3, "peak_mem_usage": "98MiB / 7.7GiB", "peak_timestamp_brt": "10/12/2026 23:30:00 BRT", "peak_elapsed_s": 630},
            },
        },
    }
    (qa_d / "metricas.json").write_text(json.dumps(sample_metrics), encoding="utf-8")

    docx_path, md_path = build_all(tmp_path)
    assert docx_path.is_file()
    assert md_path.is_file()

    doc = docx.Document(str(docx_path))
    assert doc.styles["Normal"].font.name == "Arial"
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "8. Testes de Carga e Stress com o Apache JMeter (Parte D)" in full_text
    assert "9. Conclusão e Parecer de Liberação" in full_text
    assert "10. Referências e Links" in full_text
    assert "TBD" not in full_text and "TODO" not in full_text

    for p in doc.paragraphs:
        for run in p.runs:
            if run.text.strip():
                assert run.font.name == "Arial", f"Run fora de Arial: {run.text!r} ({run.font.name})"
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    for run in p.runs:
                        if run.text.strip():
                            assert run.font.name == "Arial"

    assert len(doc.inline_shapes) == 9
