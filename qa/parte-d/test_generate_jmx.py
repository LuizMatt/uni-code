from __future__ import annotations

import base64
import csv
import io
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from generate_jmx import (  # noqa: E402
    build_carga_jmx_xml,
    build_stress_jmx_xml,
    build_stress_steps,
    build_usuarios_csv_text,
    write_jmeter_assets,
)


def test_usuarios_csv_has_valid_base64_and_case_variations() -> None:
    text = build_usuarios_csv_text()
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) >= 6
    assert set(rows[0].keys()) == {"email", "senha", "auth_b64", "turma"}
    for row in rows:
        decoded = base64.b64decode(row["auth_b64"]).decode("utf-8")
        assert decoded == f"{row['email']}:{row['senha']}"
        assert row["email"].lower() == "admin@unicode.local"
        assert row["senha"] == "change-me-in-prod"
        assert row["turma"] in {"TURMA-A", "TURMA-B"}


def test_carga_jmx_structure_matches_unicode_and_guide() -> None:
    xml_text = build_carga_jmx_xml()
    root = ET.fromstring(xml_text)
    assert root.tag == "jmeterTestPlan"
    assert root.attrib["jmeter"] == "5.6.3"

    args = {
        el.findtext("./stringProp[@name='Argument.name']"): el.findtext(
            "./stringProp[@name='Argument.value']"
        )
        for el in root.findall(".//TestPlan//elementProp[@elementType='Argument']")
    }
    assert args["HOST"] == "localhost"
    assert args["PORTA"] == "8000"

    csv_cfg = root.find(".//CSVDataSet")
    assert csv_cfg is not None
    assert csv_cfg.findtext("./stringProp[@name='filename']") == "usuarios.csv"
    assert csv_cfg.findtext("./stringProp[@name='fileEncoding']") == "UTF-8"
    assert csv_cfg.findtext("./boolProp[@name='recycle']") == "true"
    assert csv_cfg.findtext("./boolProp[@name='stopThread']") == "false"

    defaults = root.find(".//ConfigTestElement[@guiclass='HttpDefaultsGui']")
    assert defaults is not None
    assert defaults.findtext("./stringProp[@name='HTTPSampler.connect_timeout']") == "5000"
    assert defaults.findtext("./stringProp[@name='HTTPSampler.response_timeout']") == "30000"

    headers = {
        el.findtext("./stringProp[@name='Header.name']"): el.findtext(
            "./stringProp[@name='Header.value']"
        )
        for el in root.findall(".//HeaderManager//elementProp[@elementType='Header']")
    }
    assert headers["Authorization"] == "Basic ${auth_b64}"

    tg = root.find(".//ThreadGroup")
    assert tg is not None
    assert tg.findtext("./stringProp[@name='ThreadGroup.num_threads']") == "50"
    assert tg.findtext("./stringProp[@name='ThreadGroup.ramp_time']") == "60"
    assert tg.findtext("./stringProp[@name='ThreadGroup.duration']") == "300"

    samplers = [s.attrib["testname"] for s in root.findall(".//HTTPSamplerProxy")]
    assert samplers == [
        "01 Auth Me",
        "02 Dashboard Overview",
        "03 Lista de Alunos",
        "04 Detalhe da Unidade",
        "05 Detalhe do Aluno (RNF05)",
        "06 Exportacao CSV de Notas (RNF05)",
    ]

    extractors = {
        ex.findtext("./stringProp[@name='JSONPostProcessor.referenceNames']"): (
            ex.findtext("./stringProp[@name='JSONPostProcessor.jsonPathExprs']"),
            ex.findtext("./stringProp[@name='JSONPostProcessor.match_numbers']"),
        )
        for ex in root.findall(".//JSONPostProcessor")
    }
    assert extractors["unitCode"] == ("$.units[*].code", "1")
    assert extractors["studentReg"] == ("$.students[*].registration", "0")

    timer = root.find(".//UniformRandomTimer")
    assert timer is not None
    assert timer.findtext("./stringProp[@name='ConstantTimer.delay']") == "1000"
    assert timer.findtext("./stringProp[@name='RandomTimer.range']") == "2000.0"

    assertion = root.find(".//ResponseAssertion")
    assert assertion is not None
    assert assertion.findtext(".//collectionProp[@name='Asserion.test_strings']/stringProp") == "200"

    vrt = root.find(".//ResultCollector[@guiclass='ViewResultsFullVisualizer']")
    agg = root.find(".//ResultCollector[@guiclass='StatVisualizer']")
    assert vrt is not None and vrt.attrib["enabled"] == "false"
    assert agg is not None and agg.attrib["enabled"] == "false"


def test_stress_jmx_has_six_cumulative_thread_groups_with_recovery() -> None:
    xml_text = build_stress_jmx_xml()
    root = ET.fromstring(xml_text)
    tgs = root.findall(".//ThreadGroup")
    assert len(tgs) == 6
    schedule = [
        (
            int(tg.findtext("./stringProp[@name='ThreadGroup.num_threads']") or "0"),
            int(tg.findtext("./stringProp[@name='ThreadGroup.ramp_time']") or "0"),
            int(tg.findtext("./stringProp[@name='ThreadGroup.delay']") or "0"),
            int(tg.findtext("./stringProp[@name='ThreadGroup.duration']") or "0"),
        )
        for tg in tgs
    ]
    assert schedule == [
        (50, 20, 0, 900),
        (50, 20, 120, 600),
        (100, 20, 240, 480),
        (200, 20, 360, 360),
        (200, 20, 480, 240),
        (200, 20, 600, 120),
    ]
    for _, _, delay, dur in schedule[1:]:
        assert delay + dur == 720
    assert schedule[0][2] + schedule[0][3] == 900


def test_build_stress_steps_supports_extended_levels() -> None:
    steps = build_stress_steps(max_users=1200)
    assert [s.total_users for s in steps] == [50, 100, 200, 400, 600, 800, 1000, 1200]
    peak_end = len(steps) * 120
    assert steps[0].duration == peak_end + 180
    for s in steps[1:]:
        assert s.delay + s.duration == peak_end


def test_write_jmeter_assets_creates_expected_files(tmp_path: Path) -> None:
    created = write_jmeter_assets(tmp_path)
    for key in ("usuarios_csv", "carga_jmx", "stress_jmx", "readme_md"):
        assert created[key].is_file()
    assert (tmp_path / "jmeter" / "resultados").is_dir()
    assert (tmp_path / "jmeter" / "relatorios").is_dir()
