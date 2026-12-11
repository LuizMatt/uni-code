from __future__ import annotations

import argparse
import base64
import csv
import io
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class StressStep:
    name: str
    threads: int
    ramp_up: int
    delay: int
    duration: int
    total_users: int


def build_stress_steps(
    max_users: int = 800,
    step_duration: int = 120,
    recovery_duration: int = 180,
) -> list[StressStep]:
    """Build cumulative JMeter ThreadGroup schedule ending with a 50-user recovery window."""
    base_totals = [50, 100, 200, 400, 600, 800]
    totals = [t for t in base_totals if t <= max_users]
    while totals[-1] < max_users:
        totals.append(totals[-1] + 200)

    peak_end = len(totals) * step_duration
    steps: list[StressStep] = []
    prev_total = 0
    for idx, total in enumerate(totals):
        added = total - prev_total
        delay = idx * step_duration
        if idx == 0:
            name = f"Degrau 1 - {total} usuarios"
            duration = peak_end + recovery_duration
        else:
            name = f"Degrau {idx + 1} - mais {added}"
            duration = peak_end - delay
        steps.append(
            StressStep(
                name=name,
                threads=added,
                ramp_up=20,
                delay=delay,
                duration=duration,
                total_users=total,
            )
        )
        prev_total = total
    return steps


DEFAULT_STRESS_STEPS = build_stress_steps(800)


def build_usuarios_csv_text() -> str:
    """Generate UTF-8 usuarios.csv with pre-encoded Basic Auth headers for UniCode."""
    entries = [
        ("admin@unicode.local", "change-me-in-prod", "TURMA-A"),
        ("ADMIN@UNICODE.LOCAL", "change-me-in-prod", "TURMA-A"),
        ("Admin@Unicode.Local", "change-me-in-prod", "TURMA-B"),
        ("admin@unicode.local", "change-me-in-prod", "TURMA-B"),
        ("ADMIN@UNICODE.LOCAL", "change-me-in-prod", "TURMA-A"),
        ("Admin@Unicode.Local", "change-me-in-prod", "TURMA-A"),
        ("admin@unicode.local", "change-me-in-prod", "TURMA-B"),
        ("ADMIN@UNICODE.LOCAL", "change-me-in-prod", "TURMA-B"),
    ]
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["email", "senha", "auth_b64", "turma"])
    for email, senha, turma in entries:
        auth_b64 = base64.b64encode(f"{email}:{senha}".encode("utf-8")).decode("ascii")
        writer.writerow([email, senha, auth_b64, turma])
    return buf.getvalue()


def _http_sampler_xml(
    name: str,
    path: str,
    *,
    method: str = "GET",
    params: list[tuple[str, str]] | None = None,
    children_xml: str = "",
) -> str:
    args_xml = ""
    for pname, pval in params or []:
        args_xml += f"""
              <elementProp name="{escape(pname)}" elementType="HTTPArgument">
                <boolProp name="HTTPArgument.always_encode">true</boolProp>
                <stringProp name="Argument.value">{escape(pval)}</stringProp>
                <stringProp name="Argument.metadata">=</stringProp>
                <boolProp name="HTTPArgument.use_equals">true</boolProp>
                <stringProp name="Argument.name">{escape(pname)}</stringProp>
              </elementProp>"""

    return f"""
        <HTTPSamplerProxy guiclass="HttpTestSampleGui" testclass="HTTPSamplerProxy" testname="{escape(name)}" enabled="true">
          <elementProp name="HTTPsampler.Arguments" elementType="Arguments" guiclass="HTTPArgumentsPanel" testclass="Arguments" testname="User Defined Variables" enabled="true">
            <collectionProp name="Arguments.arguments">{args_xml}
            </collectionProp>
          </elementProp>
          <stringProp name="HTTPSampler.domain"></stringProp>
          <stringProp name="HTTPSampler.port"></stringProp>
          <stringProp name="HTTPSampler.protocol"></stringProp>
          <stringProp name="HTTPSampler.contentEncoding">UTF-8</stringProp>
          <stringProp name="HTTPSampler.path">{escape(path)}</stringProp>
          <stringProp name="HTTPSampler.method">{escape(method)}</stringProp>
          <boolProp name="HTTPSampler.follow_redirects">true</boolProp>
          <boolProp name="HTTPSampler.auto_redirects">false</boolProp>
          <boolProp name="HTTPSampler.use_keepalive">true</boolProp>
          <boolProp name="HTTPSampler.DO_MULTIPART_POST">false</boolProp>
          <stringProp name="HTTPSampler.embedded_url_re"></stringProp>
          <stringProp name="HTTPSampler.connect_timeout"></stringProp>
          <stringProp name="HTTPSampler.response_timeout"></stringProp>
        </HTTPSamplerProxy>
        <hashTree>{children_xml}
        </hashTree>"""


def _json_extractor_xml(
    name: str,
    var_name: str,
    json_path: str,
    match_no: str,
    default_val: str,
) -> str:
    return f"""
          <JSONPostProcessor guiclass="JSONPostProcessorGui" testclass="JSONPostProcessor" testname="{escape(name)}" enabled="true">
            <stringProp name="JSONPostProcessor.referenceNames">{escape(var_name)}</stringProp>
            <stringProp name="JSONPostProcessor.jsonPathExprs">{escape(json_path)}</stringProp>
            <stringProp name="JSONPostProcessor.match_numbers">{escape(match_no)}</stringProp>
            <stringProp name="JSONPostProcessor.defaultValues">{escape(default_val)}</stringProp>
          </JSONPostProcessor>
          <hashTree/>"""


def _thread_group_xml(
    name: str,
    *,
    threads: int,
    ramp_up: int,
    duration: int,
    delay: int = 0,
) -> str:
    sampler_01 = _http_sampler_xml("01 Auth Me", "/api/auth/me")
    sampler_02 = _http_sampler_xml(
        "02 Dashboard Overview",
        "/api/overview",
        children_xml=_json_extractor_xml(
            "Pegar unidade",
            "unitCode",
            "$.units[*].code",
            "1",
            "UNIT_NAO_ENCONTRADA",
        ),
    )
    sampler_03 = _http_sampler_xml(
        "03 Lista de Alunos",
        "/api/students",
        params=[("unit", "${unitCode}")],
        children_xml=_json_extractor_xml(
            "Pegar aluno ao acaso",
            "studentReg",
            "$.students[*].registration",
            "0",
            "ALUNO_NAO_ENCONTRADO",
        ),
    )
    sampler_04 = _http_sampler_xml("04 Detalhe da Unidade", "/api/units/${unitCode}")
    sampler_05 = _http_sampler_xml(
        "05 Detalhe do Aluno (RNF05)", "/api/students/${studentReg}"
    )
    sampler_06 = _http_sampler_xml(
        "06 Exportacao CSV de Notas (RNF05)",
        "/api/export.csv",
        params=[("unit", "${unitCode}")],
    )

    return f"""
      <ThreadGroup guiclass="ThreadGroupGui" testclass="ThreadGroup" testname="{escape(name)}" enabled="true">
        <stringProp name="ThreadGroup.on_sample_error">continue</stringProp>
        <elementProp name="ThreadGroup.main_controller" elementType="LoopController" guiclass="LoopControlPanel" testclass="LoopController" testname="Loop Controller" enabled="true">
          <boolProp name="LoopController.continue_forever">false</boolProp>
          <intProp name="LoopController.loops">-1</intProp>
        </elementProp>
        <stringProp name="ThreadGroup.num_threads">{threads}</stringProp>
        <stringProp name="ThreadGroup.ramp_time">{ramp_up}</stringProp>
        <boolProp name="ThreadGroup.scheduler">true</boolProp>
        <stringProp name="ThreadGroup.duration">{duration}</stringProp>
        <stringProp name="ThreadGroup.delay">{delay}</stringProp>
        <boolProp name="ThreadGroup.same_user_on_next_iteration">true</boolProp>
      </ThreadGroup>
      <hashTree>
        <OnceOnlyController guiclass="OnceOnlyControllerGui" testclass="OnceOnlyController" testname="Autenticacao (uma vez por usuario)" enabled="true"/>
        <hashTree>{sampler_01}
        </hashTree>{sampler_02}{sampler_03}{sampler_04}{sampler_05}{sampler_06}
        <UniformRandomTimer guiclass="UniformRandomTimerGui" testclass="UniformRandomTimer" testname="Pausa do usuario (1 a 3 s)" enabled="true">
          <stringProp name="ConstantTimer.delay">1000</stringProp>
          <stringProp name="RandomTimer.range">2000.0</stringProp>
        </UniformRandomTimer>
        <hashTree/>
        <ResponseAssertion guiclass="AssertionGui" testclass="ResponseAssertion" testname="Status deve ser 200" enabled="true">
          <collectionProp name="Asserion.test_strings">
            <stringProp name="49586">200</stringProp>
          </collectionProp>
          <stringProp name="Assertion.custom_message"></stringProp>
          <stringProp name="Assertion.test_field">Assertion.response_code</stringProp>
          <boolProp name="Assertion.assume_success">false</boolProp>
          <intProp name="Assertion.test_type">8</intProp>
        </ResponseAssertion>
        <hashTree/>
      </hashTree>"""


def _wrap_test_plan(
    plan_name: str,
    thread_groups_xml: str,
    *,
    enable_results_tree: bool = False,
) -> str:
    vrt_enabled = "true" if enable_results_tree else "false"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<jmeterTestPlan version="1.2" properties="5.0" jmeter="5.6.3">
  <hashTree>
    <TestPlan guiclass="TestPlanGui" testclass="TestPlan" testname="{escape(plan_name)}" enabled="true">
      <stringProp name="TestPlan.comments">Plano JMeter adaptado para a API REST FastAPI do UniCode (commit 4d99ccd).</stringProp>
      <boolProp name="TestPlan.functional_mode">false</boolProp>
      <boolProp name="TestPlan.tearDown_on_shutdown">true</boolProp>
      <boolProp name="TestPlan.serialize_threadgroups">false</boolProp>
      <elementProp name="TestPlan.user_defined_variables" elementType="Arguments" guiclass="ArgumentsPanel" testclass="Arguments" testname="User Defined Variables" enabled="true">
        <collectionProp name="Arguments.arguments">
          <elementProp name="HOST" elementType="Argument">
            <stringProp name="Argument.name">HOST</stringProp>
            <stringProp name="Argument.value">localhost</stringProp>
            <stringProp name="Argument.metadata">=</stringProp>
          </elementProp>
          <elementProp name="PORTA" elementType="Argument">
            <stringProp name="Argument.name">PORTA</stringProp>
            <stringProp name="Argument.value">8000</stringProp>
            <stringProp name="Argument.metadata">=</stringProp>
          </elementProp>
        </collectionProp>
      </elementProp>
      <stringProp name="TestPlan.user_define_classpath"></stringProp>
    </TestPlan>
    <hashTree>
      <CSVDataSet guiclass="TestBeanGUI" testclass="CSVDataSet" testname="CSV Data Set Config - usuarios.csv" enabled="true">
        <stringProp name="delimiter">,</stringProp>
        <stringProp name="fileEncoding">UTF-8</stringProp>
        <stringProp name="filename">usuarios.csv</stringProp>
        <boolProp name="ignoreFirstLine">true</boolProp>
        <boolProp name="quotedData">false</boolProp>
        <boolProp name="recycle">true</boolProp>
        <stringProp name="shareMode">shareMode.all</stringProp>
        <boolProp name="stopThread">false</boolProp>
        <stringProp name="variableNames">email,senha,auth_b64,turma</stringProp>
      </CSVDataSet>
      <hashTree/>
      <ConfigTestElement guiclass="HttpDefaultsGui" testclass="ConfigTestElement" testname="HTTP Request Defaults" enabled="true">
        <elementProp name="HTTPsampler.Arguments" elementType="Arguments" guiclass="HTTPArgumentsPanel" testclass="Arguments" testname="User Defined Variables" enabled="true">
          <collectionProp name="Arguments.arguments"/>
        </elementProp>
        <stringProp name="HTTPSampler.domain">${{HOST}}</stringProp>
        <stringProp name="HTTPSampler.port">${{PORTA}}</stringProp>
        <stringProp name="HTTPSampler.protocol">http</stringProp>
        <stringProp name="HTTPSampler.contentEncoding">UTF-8</stringProp>
        <stringProp name="HTTPSampler.path"></stringProp>
        <stringProp name="HTTPSampler.concurrentPool">6</stringProp>
        <stringProp name="HTTPSampler.connect_timeout">5000</stringProp>
        <stringProp name="HTTPSampler.response_timeout">30000</stringProp>
      </ConfigTestElement>
      <hashTree/>
      <HeaderManager guiclass="HeaderPanel" testclass="HeaderManager" testname="HTTP Header Manager" enabled="true">
        <collectionProp name="HeaderManager.headers">
          <elementProp name="" elementType="Header">
            <stringProp name="Header.name">Accept</stringProp>
            <stringProp name="Header.value">application/json</stringProp>
          </elementProp>
          <elementProp name="" elementType="Header">
            <stringProp name="Header.name">Authorization</stringProp>
            <stringProp name="Header.value">Basic ${{auth_b64}}</stringProp>
          </elementProp>
        </collectionProp>
      </HeaderManager>
      <hashTree/>{thread_groups_xml}
      <ResultCollector guiclass="ViewResultsFullVisualizer" testclass="ResultCollector" testname="View Results Tree" enabled="{vrt_enabled}">
        <boolProp name="ResultCollector.error_logging">false</boolProp>
        <objProp>
          <name>saveConfig</name>
          <value class="SampleSaveConfiguration">
            <time>true</time>
            <latency>true</latency>
            <timestamp>true</timestamp>
            <success>true</success>
            <label>true</label>
            <code>true</code>
            <message>true</message>
            <threadName>true</threadName>
            <dataType>true</dataType>
            <encoding>false</encoding>
            <assertions>true</assertions>
            <subresults>true</subresults>
            <responseData>false</responseData>
            <samplerData>false</samplerData>
            <xml>false</xml>
            <fieldNames>true</fieldNames>
            <responseHeaders>false</responseHeaders>
            <requestHeaders>false</requestHeaders>
            <responseDataOnError>false</responseDataOnError>
            <saveAssertionResultsFailureMessage>true</saveAssertionResultsFailureMessage>
            <assertionsResultsToSave>0</assertionsResultsToSave>
            <bytes>true</bytes>
            <sentBytes>true</sentBytes>
            <url>true</url>
            <threadCounts>true</threadCounts>
            <idleTime>true</idleTime>
            <connectTime>true</connectTime>
          </value>
        </objProp>
        <stringProp name="filename"></stringProp>
      </ResultCollector>
      <hashTree/>
      <ResultCollector guiclass="StatVisualizer" testclass="ResultCollector" testname="Aggregate Report" enabled="false">
        <boolProp name="ResultCollector.error_logging">false</boolProp>
        <objProp>
          <name>saveConfig</name>
          <value class="SampleSaveConfiguration">
            <time>true</time>
            <latency>true</latency>
            <timestamp>true</timestamp>
            <success>true</success>
            <label>true</label>
            <code>true</code>
            <message>true</message>
            <threadName>true</threadName>
            <dataType>true</dataType>
            <encoding>false</encoding>
            <assertions>true</assertions>
            <subresults>true</subresults>
            <responseData>false</responseData>
            <samplerData>false</samplerData>
            <xml>false</xml>
            <fieldNames>true</fieldNames>
            <responseHeaders>false</responseHeaders>
            <requestHeaders>false</requestHeaders>
            <responseDataOnError>false</responseDataOnError>
            <saveAssertionResultsFailureMessage>true</saveAssertionResultsFailureMessage>
            <assertionsResultsToSave>0</assertionsResultsToSave>
            <bytes>true</bytes>
            <sentBytes>true</sentBytes>
            <url>true</url>
            <threadCounts>true</threadCounts>
            <idleTime>true</idleTime>
            <connectTime>true</connectTime>
          </value>
        </objProp>
        <stringProp name="filename"></stringProp>
      </ResultCollector>
      <hashTree/>
    </hashTree>
  </hashTree>
</jmeterTestPlan>
"""


def build_carga_jmx_xml(
    *,
    threads: int = 50,
    ramp_up: int = 60,
    duration: int = 300,
    enable_results_tree: bool = False,
) -> str:
    tg_xml = _thread_group_xml(
        "Usuarios do painel",
        threads=threads,
        ramp_up=ramp_up,
        duration=duration,
        delay=0,
    )
    return _wrap_test_plan(
        "UniCode - Teste de Carga (RNF05)",
        tg_xml,
        enable_results_tree=enable_results_tree,
    )


def build_stress_jmx_xml(*, steps: list[StressStep] | None = None) -> str:
    active_steps = steps or DEFAULT_STRESS_STEPS
    tgs_xml = "".join(
        _thread_group_xml(
            step.name,
            threads=step.threads,
            ramp_up=step.ramp_up,
            duration=step.duration,
            delay=step.delay,
        )
        for step in active_steps
    )
    return _wrap_test_plan(
        "UniCode - Teste de Stress (degraus)",
        tgs_xml,
        enable_results_tree=False,
    )


def build_jmeter_readme() -> str:
    return """# Testes de Desempenho com Apache JMeter — UniCode (Parte D · RNF05)

Esta pasta contém os planos de teste, massa CSV, resultados brutos (`.jtl`) e relatórios HTML gerados com o **Apache JMeter 5.6.3** sobre o commit congelado **`4d99ccd`** do UniCode.

## Estrutura

```text
jmeter/
├── README.md              # Este guia
├── usuarios.csv           # Credenciais HTTP Basic (UTF-8) lidas pelo CSV Data Set Config
├── carga.jmx              # Teste de carga: 50 usuários simultâneos por 5 min (300 s)
├── stress.jmx             # Teste de stress: degraus de 2 min + 3 min de recuperação (50 usuários)
├── resultados/
│   ├── carga.jtl          # Amostras brutas do teste de carga
│   └── stress.jtl         # Amostras brutas do teste de stress
└── relatorios/
    ├── carga/index.html   # Relatório HTML do teste de carga
    └── stress/index.html  # Relatório HTML do teste de stress
```

## Pré-requisitos

- **Java:** OpenJDK 21 ou 25 LTS (`java -version`)
- **Apache JMeter:** 5.6.3 (binários oficiais)
- **Docker:** Docker Desktop / Engine ativo

## 1. Subir o ambiente local (API + PostgreSQL em Docker)

Na raiz do repositório:

```powershell
docker compose up -d postgres
uv run alembic upgrade head
uv run python seed.py --reset
docker build -t unicode-web-qa .
docker run -d --rm --name unicode-web-qa --network unicode_default -p 127.0.0.1:8000:8000 `
  -e UNICODE_PANEL_DATABASE_URL="postgresql://unicode_panel:unicode_panel@postgres:5432/unicode" `
  unicode-web-qa
```

> Importante: nunca rode o JMeter contra a VPS de produção.

## 2. Executar o Teste de Carga (5 min)

Restaure o banco antes de executar:

```powershell
uv run python seed.py --reset
cd jmeter
C:\\Users\\luizm\\Desktop\\apache-jmeter-5.6.3\\apache-jmeter-5.6.3\\bin\\jmeter.bat -n -t carga.jmx -l resultados\\carga.jtl -f -e -o relatorios\\carga -Jjmeter.reportgenerator.overall_granularity=5000
```

Abra o relatório em `jmeter/relatorios/carga/index.html`.

## 3. Executar o Teste de Stress (degraus + recuperação)

Em um segundo terminal, abra o monitoramento dos containers:

```powershell
docker stats
```

No terminal principal, restaure o banco e execute o stress:

```powershell
uv run python seed.py --reset
cd jmeter
C:\\Users\\luizm\\Desktop\\apache-jmeter-5.6.3\\apache-jmeter-5.6.3\\bin\\jmeter.bat -n -t stress.jmx -l resultados\\stress.jtl -f -e -o relatorios\\stress -Jjmeter.reportgenerator.overall_granularity=10000
```

Abra o relatório em `jmeter/relatorios/stress/index.html`.

## Critérios avaliados (`RNF05`)

- **Carga (50 usuários):** `p95 < 800 ms` e `Error % < 1%` nas rotas críticas `05 Detalhe do Aluno (RNF05)` e `06 Exportacao CSV de Notas (RNF05)`.
- **Capacidade:** maior degrau simultâneo que ainda mantém `p95 < 800 ms` e `Error % < 1%`.
- **Ponto de ruptura:** primeiro degrau com `Error % > 5%` ou `p95 > 5.000 ms (5 s)`.
- **Recuperação:** retorno a 50 usuários nos 3 minutos finais com `p95` no patamar da carga e `Error % < 1%` sem reiniciar containers.
"""


def write_jmeter_assets(repo_root: Path, *, max_stress_users: int = 800) -> dict[str, Path]:
    jmeter_dir = repo_root / "jmeter"
    (jmeter_dir / "resultados").mkdir(parents=True, exist_ok=True)
    (jmeter_dir / "relatorios").mkdir(parents=True, exist_ok=True)

    usuarios_csv = jmeter_dir / "usuarios.csv"
    carga_jmx = jmeter_dir / "carga.jmx"
    stress_jmx = jmeter_dir / "stress.jmx"
    readme_md = jmeter_dir / "README.md"

    usuarios_csv.write_text(build_usuarios_csv_text(), encoding="utf-8", newline="\n")
    carga_jmx.write_text(build_carga_jmx_xml(), encoding="utf-8", newline="\n")
    steps = build_stress_steps(max_users=max_stress_users)
    stress_jmx.write_text(build_stress_jmx_xml(steps=steps), encoding="utf-8", newline="\n")
    readme_md.write_text(build_jmeter_readme(), encoding="utf-8", newline="\n")

    return {
        "usuarios_csv": usuarios_csv,
        "carga_jmx": carga_jmx,
        "stress_jmx": stress_jmx,
        "readme_md": readme_md,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera arquivos JMeter para o UniCode (Parte D).")
    parser.add_argument(
        "--max-stress-users",
        type=int,
        default=800,
        help="Topo de usuários simultâneos no stress.jmx (padrão: 800).",
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    created = write_jmeter_assets(repo_root, max_stress_users=args.max_stress_users)
    for label, path in created.items():
        print(f"[OK] {label}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
