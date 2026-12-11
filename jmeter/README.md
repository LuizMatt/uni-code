# Testes de Desempenho com Apache JMeter — UniCode (Parte D · RNF05)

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
C:\Users\luizm\Desktop\apache-jmeter-5.6.3\apache-jmeter-5.6.3\bin\jmeter.bat -n -t carga.jmx -l resultados\carga.jtl -f -e -o relatorios\carga -Jjmeter.reportgenerator.overall_granularity=5000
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
C:\Users\luizm\Desktop\apache-jmeter-5.6.3\apache-jmeter-5.6.3\bin\jmeter.bat -n -t stress.jmx -l resultados\stress.jtl -f -e -o relatorios\stress -Jjmeter.reportgenerator.overall_granularity=10000
```

Abra o relatório em `jmeter/relatorios/stress/index.html`.

## Critérios avaliados (`RNF05`)

- **Carga (50 usuários):** `p95 < 800 ms` e `Error % < 1%` nas rotas críticas `05 Detalhe do Aluno (RNF05)` e `06 Exportacao CSV de Notas (RNF05)`.
- **Capacidade:** maior degrau simultâneo que ainda mantém `p95 < 800 ms` e `Error % < 1%`.
- **Ponto de ruptura:** primeiro degrau com `Error % > 5%` ou `p95 > 5.000 ms (5 s)`.
- **Recuperação:** retorno a 50 usuários nos 3 minutos finais com `p95` no patamar da carga e `Error % < 1%` sem reiniciar containers.
