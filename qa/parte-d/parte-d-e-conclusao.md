# Parte D (JMeter), Conclusão e Referências — UniCode

## 8. Testes de Carga e Stress com o Apache JMeter (Parte D)

- **Ambiente:** AMD Ryzen 5 5500 | 31.9 GB RAM | Microsoft Windows 11 Pro (10.0.26300) | openjdk version "25.0.4.1" 2026-08-18 LTS | Apache JMeter 5.6.3 | Docker version 29.9.2, build a82e528
- **Teste de Carga (50 usuários, 5 min):** RNF05 atendido = `True` | p95 geral = `5,0 ms` | erros = `0,00%`
- **Teste de Stress:** Capacidade = `600` usuários | Ponto de ruptura = `None` usuários | Recuperação OK = `True`
- **Gargalo:** O principal gargalo concentrou-se na camada da API FastAPI/Uvicorn (unicode-web-qa: pico de 147,3% de CPU e 69.53MiB / 15.57GiB), enquanto o PostgreSQL (unicode-postgres-1) permaneceu em 29,7% de CPU (57.82MiB / 15.57GiB). A requisição que mais degradou sob alta concorrência foi '05 Detalhe do Aluno (RNF05)', pressionando o worker único do Uvicorn e o pool fixo de 10 conexões (psycopg_pool: max_size=10).
- **Erros:** Nenhum erro HTTP ou timeout foi registrado durante os degraus executados.

## 9. Conclusão e Parecer de Liberação

**Parecer:** NÃO APROVADO para liberação em laboratório na versão `4d99ccd` até correção dos defeitos críticos (`DEF-002`, `DEF-006`, `DEF-007`, `DEF-011`) e altos (`DEF-001`, `DEF-005`, `DEF-008`–`DEF-010`, `DEF-012`, `DEF-013`).

## 10. Referências e Links

- **Repositório oficial do UniCode (código, evidências QA e pasta jmeter/):** https://github.com/LuizMatt/uni-code
- **Registro de defeitos do projeto (GitHub Issues — DEF-001 a DEF-015+):** https://github.com/LuizMatt/uni-code/issues
- **ISO/IEC/IEEE 29119-3 — Software Testing: Test Documentation:** https://www.iso.org/standard/79429.html
- **Apache JMeter 5.6.3 — User's Manual:** https://jmeter.apache.org/usermanual/index.html
- **Apache JMeter — Generating Report Dashboard:** https://jmeter.apache.org/usermanual/generating-dashboard.html
- **Eclipse Adoptium (Temurin OpenJDK LTS):** https://adoptium.net/
- **Docker & Docker Compose Documentation:** https://docs.docker.com/
- **FastAPI Documentation:** https://fastapi.tiangolo.com/
- **PostgreSQL 16 Official Documentation:** https://www.postgresql.org/docs/16/
- **psycopg 3 & psycopg_pool Documentation:** https://www.psycopg.org/psycopg3/docs/
- **pytest Documentation:** https://docs.pytest.org/
- **React 19 Official Documentation:** https://react.dev/
- **Playwright for Python Documentation:** https://playwright.dev/python/
- **OWASP — CSV Injection (CWE-1236):** https://owasp.org/www-community/attacks/CSV_Injection
- **OWASP — Cross Site Scripting Prevention Cheat Sheet:** https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html
