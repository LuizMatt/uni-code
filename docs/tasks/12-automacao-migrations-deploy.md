# 12 · Infraestrutura — Automação de Migrations no Deploy (Coolify / VPS)

**Contexto geral:** Execução automatizada de migrations Alembic (`alembic upgrade head`) durante o deploy em produção sem comprometer o isolamento de privilégios do serviço web (`unicode_panel` vs. `unicode_owner`).
**Prioridade do pacote:** Melhoria

---

## [ ] MEL-008 · Automatizar `alembic upgrade head` no deploy via serviço efêmero `migrate`

- **Tipo / Severidade:** Melhoria · Baixa
- **Contexto:** Atualmente o `Dockerfile` e o `docker-compose.prod.yml` sobem apenas os serviços `postgres` e `web` (que usa o papel `unicode_panel`, sem privilégios de DDL). Toda vez que uma nova migration Alembic é adicionada, é necessário rodar `alembic upgrade head` manualmente no host da VPS com `unicode_owner`.
- **Cenário atual:**
  1. Subir uma atualização que inclui uma nova revisão em `migrations/versions/` (ex.: `0004`, `0005`).
  2. Acionar o redeploy do stack no Coolify (`docker-compose.prod.yml`).
- **Comportamento obtido:** O container `web` sobe com o código novo antes da migration ser aplicada no PostgreSQL, exigindo intervenção manual na VPS (`uv run alembic upgrade head`) para sincronizar o schema.
- **Comportamento esperado / Pontos para análise:**
  - Avaliar a inclusão de um serviço efêmero `migrate` no `docker-compose.prod.yml` (com `restart: "no"` e `UNICODE_MIGRATIONS_DATABASE_URL` usando `unicode_owner`) que execute `alembic upgrade head` e encerre antes de o `web` iniciar (`depends_on: migrate: condition: service_completed_successfully`), mantendo o container `web` estritamente isolado com o papel `unicode_panel`.
  - Avaliar o comportamento esperado em caso de falha de migration (ex.: dados legados violando nova `CHECK` constraint) e compatibilidade com o fluxo de redeploy/healthcheck do Coolify.
