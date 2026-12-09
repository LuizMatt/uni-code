# Registro de Defeitos Reais Encontrados — Parte A (UniCode)

Fichas prontas no formato da **Seção 4.8 (Gestão de Defeitos)** para abertura como Issues em `https://github.com/LuizMatt/uni-code/issues`.

**Total de defeitos confirmados:** 5 (commit `4d99ccd`, status: `Aberto para correção futura`).

---

## DEF-004 · Aluno com matrícula trancada (202601099 / Marcos Lima) ausente do seed.py e sem coluna de status/bloqueio no banco

- **Origem:** `CT-006`
- **Requisito violado:** RF01, RN01, D05
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Média (S3 / P3)
- **Status:** Aberto para correção futura
- **Data da evidência:** 09/12/2026 16:36:01 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Executar `uv run python seed.py --reset`.
2. Consultar `SELECT * FROM students WHERE registration = '202601099'` e as colunas da tabela `students`.
3. Tentar login via `unicode-login` com `marcos.lima@aluno.dev` / `202601099`.

**Esperado:** Existência do perfil `202601099` no seed com mecanismo explícito de bloqueio para matrícula trancada (D05).

**Obtido:** Login recusado (exit=1), PORÉM aluno 202601099 (Marcos Lima) NÃO existe no seed.py (rows=0) e a tabela students não possui coluna de status/trancamento (colunas=['registration', 'email', 'name', 'class_group', 'created_at']): recusa ocorreu apenas por não cadastrado.

**Diagnóstico técnico:** A tabela `students` possui apenas `(registration, email, name, class_group, created_at)` sem coluna de status/ativo, e `seed.py` não insere `202601099`. O login falha apenas por usuário inexistente.

**Evidências:** [Print (CT-006.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-006.png) | [Log bruto (CT-006.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-006.log)

---

## DEF-003 · Comando `unicode view` especificado em RF03 não existe na CLI do aluno

- **Origem:** `CT-016`
- **Requisito violado:** RF03
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Média (S3 / P3)
- **Status:** Aberto para correção futura
- **Data da evidência:** 09/12/2026 16:39:07 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Abrir sessão válida para o aluno `202601001`.
2. Executar `unicode --help` e `unicode view soma-dois-numeros`.

**Esperado:** Comando `unicode view <questao>` disponível para consultar enunciado conforme descrito no RF03.

**Obtido:** Comando 'unicode view' não existe na CLI (exit=2, 'No such command view'). CLI oferece apenas start, status, submit e test.

**Diagnóstico técnico:** A CLI `src/unicode/cli_student.py` implementa apenas `start`, `status`, `submit` e `test`; o enunciado fica apenas no arquivo local `README.md` do workspace.

**Evidências:** [Print (CT-016.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-016.png) | [Log bruto (CT-016.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-016.log)

---

## DEF-001 · Sandbox encerra execução com TimeoutError aos 5 s (e 0.5 vCPU) em vez dos 10 s (e 1 vCPU) especificados

- **Origem:** `CT-028`
- **Requisito violado:** RN11, RNF03, D03
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Alta (S2 / P2)
- **Status:** Aberto para correção futura
- **Data da evidência:** 09/12/2026 16:42:00 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Restaurar o ambiente com `uv run python seed.py --reset`.
2. Iniciar a unidade `unit-01` com `unicode start unit-01` (aluna 202601004).
3. Editar `solution.py` com solução correta precedida por `import time; time.sleep(9)`.
4. Submeter via `unicode submit <slug>` com a configuração padrão do commit `4d99ccd`.

**Esperado:** Conforme RNF03/D03 (limite de 10 s e 1 vCPU), a execução de 9 s deveria concluir normalmente e aprovar a submissão.

**Obtido:** exit=1; time.sleep(9) foi encerrado por TimeoutError (status='error') porque config.py define sandbox_timeout_seconds=5 (e cpus=0.5) em divergência com RNF03/D03 (10s / 1 vCPU).

**Diagnóstico técnico:** Em `src/unicode/config.py`, `sandbox_timeout_seconds` está definido como `5` e `sandbox_cpus` como `0.5`; além disso, `timeout_seconds` de `question.yaml` não é repassado ao `DockerSandboxRunner`.

**Evidências:** [Print (CT-028.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-028.png) | [Log bruto (CT-028.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-028.log)

---

## DEF-005 · Build da imagem Docker `docker/aluno-shell/Dockerfile` falha por ausência do arquivo README.md

- **Origem:** `CT-034`
- **Requisito violado:** RF01, RNF01, RNF02
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Crítica (S1 / P1)
- **Status:** Aberto para correção futura
- **Data da evidência:** 09/12/2026 16:42:52 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Na raiz do repositório (commit `4d99ccd`), executar `docker build -t unicode-aluno-shell -f docker/aluno-shell/Dockerfile .`.

**Esperado:** Construção bem-sucedida da imagem `unicode-aluno-shell` (exit 0) para isolar cada sessão SSH de aluno.

**Obtido:** Sandbox roda como uid=1000 sem UNICODE_DATABASE_URL (OK), PORÉM o build de docker/aluno-shell/Dockerfile falhou (exit=1) com 'OSError: Readme file does not exist: README.md' (Dockerfile não copia README.md exigido pelo pyproject.toml).

**Diagnóstico técnico:** `docker/aluno-shell/Dockerfile` copia apenas `pyproject.toml` e `CLAUDE.md` para `/opt/unicode/`, mas `pyproject.toml` declara `readme = "README.md"`, causando `OSError: Readme file does not exist: README.md` durante o `pip install`.

**Evidências:** [Print (CT-034.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-034.png) | [Log bruto (CT-034.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-034.log)

---

## DEF-002 · DELETE /api/students/{registration} retorna HTTP 500 (InsufficientPrivilege em sessions) no PostgreSQL real

- **Origem:** `CT-055`
- **Requisito violado:** RF08, PM06
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Crítica (S1 / P1)
- **Status:** Aberto para correção futura
- **Data da evidência:** 09/12/2026 16:49:30 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Restaurar o ambiente com `uv run python seed.py --reset` e subir `unicode-web` conectado ao PostgreSQL real.
2. Criar um aluno via `POST /api/students` (ex.: `202688001`) com Basic Auth do professor.
3. Executar `DELETE /api/students/202688001` com Basic Auth do professor.

**Esperado:** HTTP 200 OK com `{"deleted": true, "registration": "202688001"}` e exclusão do aluno.

**Obtido:** HTTP 500 (Internal Server Error); role unicode_panel não tem privilégio SELECT na tabela sessions para avaliar 'DELETE FROM sessions WHERE student_registration = %s' (InsufficientPrivilege no Postgres real).

**Diagnóstico técnico:** A migration `0003_panel_write_permissions.py` concedeu `DELETE` na tabela `sessions` para a role `unicode_panel`, mas sem `SELECT` na coluna `student_registration` usada na cláusula `WHERE` de `DELETE FROM sessions WHERE student_registration = %s`.

**Evidências:** [Print (CT-055.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-055.png) | [Log bruto (CT-055.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-055.log)

---
