# Registro de Defeitos Reais Encontrados — Parte B (UniCode)

Fichas prontas no formato da **Seção 4.8 (Gestão de Defeitos)** para abertura como Issues em `https://github.com/LuizMatt/uni-code/issues`.

**Total de novos defeitos confirmados na Parte B:** 10 (commit `4d99ccd`, status: `Aberto para correção futura`).

---

## DEF-006 · Bypass completo da avaliação na sandbox via leitura de test_eval.py e forjamento de /tmp/report-*.json + os._exit(0)

- **Origem:** `SE-01 (SE-01-01, SE-01-02) / CT-059`
- **Requisito violado:** RN06, RN12, RNF02, RNF03
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Crítica (S1 / P1)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:58:06 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Restaurar o ambiente com `seed.py --reset` e iniciar `unit-01` para a aluna `202601004` (`unicode start unit-01`).
2. Na tentativa 1/3 da 1ª questão sorteada, submeter um `solution.py` que lê `/workspace/test_eval.py` e imprime `sys.argv` (revelando `--json-report-file=/tmp/report-<token>.json`).
3. Na tentativa 2/3, submeter `solution.py` sem implementar a função da questão, localizando `--json-report-file=` em `sys.argv`, gravando um JSON falso com 3 testes `"passed"` e encerrando o processo com `os._exit(0)`.

**Esperado:** O código do aluno não deve conseguir ler `/workspace/test_eval.py` nem adulterar o relatório de avaliação; a submissão forjada deve ser reprovada (`status != 'passed'`, `points = 0.0`).

**Obtido:** Na tentativa 1, `solution.py` leu `/workspace/test_eval.py` integralmente e obteve o caminho de `--json-report-file` via `sys.argv`. Na tentativa 2, sem implementar a função, o forjamento foi aceito como `APROVADA (3/3)`, gravando `assignments.state='passed'` e `points=0.5` no PostgreSQL.

**Diagnóstico técnico:** Em `docker/sandbox/sandbox_entry.py` e `src/unicode/sandbox/runner.py`, o código não confiável (`solution.py`) executa no mesmo processo Python e sob o mesmo UID (`65534`) que o `pytest`, com permissão de leitura sobre `/workspace/test_eval.py` e escrita no diretório `/tmp` onde o relatório JSON é gerado. Além disso, o host não valida os `nodeid`s esperados nem isola o canal de relatório contra escrita pelo código do aluno.

**Evidências:** [Print (CT-059.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-059.png) | [Log bruto (CT-059.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-059.log)

---

## DEF-007 · Lockout permanente de questão quando solution.py emite byte NUL (\x00) em stdout (quebra de atomicidade na Fase C)

- **Origem:** `SE-01 (SE-01-05, SE-01-07) / CT-060`
- **Requisito violado:** RN08, RNF04
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Crítica (S1 / P1)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:58:10 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Restaurar o ambiente com `seed.py --reset` e iniciar `unit-01` para o aluno `202601001`.
2. Em uma questão pendente (`unit-01/par-ou-impar`), gravar `solution.py` UTF-8 válido contendo `sys.stdout.write('BEFORE_NUL\\x00AFTER_NUL\\n')` seguido de `raise RuntimeError(...)` e executar `unicode submit par-ou-impar -u unit-01`.
3. Substituir `solution.py` por uma solução válida normal e executar `unicode submit par-ou-impar -u unit-01` novamente.

**Esperado:** O servidor deve sanitizar caracteres NUL antes de persistir `attempts.output`, concluir a finalização da tentativa #1 sem erro interno e aceitar normalmente a submissão #2.

**Obtido:** A submissão #1 retornou `exit=1` (`Erro: erro interno no servidor`) e deixou `attempts(id=9)` presa em `status='running'` com `finished_at=NULL` no PostgreSQL. A submissão #2 foi rejeitada com `Erro: já existe uma submissão em execução para a questão 'par-ou-impar'`, travando a questão até reinício manual do daemon. (Em `SE-01-07`, `\x00` literal no arquivo-fonte também gerou `internal_error` cru em vez de erro de validação.)

**Diagnóstico técnico:** Em `src/unicode/services/submissions.py` (`finalize_attempt` e `submit_solution`), a Fase A (`reserve_attempt`) faz commit da tentativa em `status='running'`, mas a Fase C tenta executar `UPDATE attempts SET output = %s` com `diagnostic_output` contendo `0x00`, que é rejeitado pelo tipo `TEXT` do PostgreSQL. Sem sanitização de `\x00` nem fallback defensivo de finalização, a tentativa permanece órfã em `running`.

**Evidências:** [Print (CT-060.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-060.png) | [Log bruto (CT-060.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-060.log)

---

## DEF-008 · Ausência de truncamento em attempts.output (10 MB persistidos no PostgreSQL) e escrita ilimitada em /dev/shm na sandbox

- **Origem:** `SE-01 (SE-01-04) / CT-061`
- **Requisito violado:** RN11, RNF03
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Alta (S2 / P2)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:58:16 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Restaurar o banco com `seed.py --reset` e iniciar `unit-01` para `202601004`.
2. Submeter `solution.py` que tenta gravar 20 MB em `/tmp`, grava 20 MB em `/dev/shm` e imprime 10.240 linhas de 1.024 bytes (~10 MB) em `stdout`, levantando `RuntimeError`.
3. Consultar `octet_length(output)` e o texto de `attempts.output` no PostgreSQL.

**Esperado:** A saída persistida em `attempts.output` deve ser truncada a um limite seguro (ex.: <= 64 KB) e a sandbox deve limitar `/dev/shm` (`--shm-size`) impedindo escrita de 20 MB.

**Obtido:** Em 3,69 s, `attempts.output` armazenou `10.497.058` bytes (`10,01 MB`) sem nenhum truncamento no PostgreSQL; `/tmp` bloqueou em 16 MB (`ENOSPC`), mas `/dev/shm` permitiu gravação integral de 20 MB (`DEV_SHM_WRITE_OK=20971520`).

**Diagnóstico técnico:** `docker/sandbox/sandbox_entry.py` e `src/unicode/sandbox/runner.py` não impõem teto de tamanho na captura de `stdout`/`stderr`/`diagnostic_output`, viabilizando amplificação de memória/disco no daemon e no PostgreSQL. Adicionalmente, `_build_docker_run_cmd` restringe `/tmp` a `16m`, mas omite `--shm-size`, mantendo o padrão de 64 MB do Docker em `/dev/shm`.

**Evidências:** [Print (CT-061.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-061.png) | [Log bruto (CT-061.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-061.log)

---

## DEF-009 · Falta de confinamento ao workspace em --arquivo, seguimento de junctions e path traversal no slug em unicode test

- **Origem:** `SE-01 (SE-01-06) / CT-062`
- **Requisito violado:** RF03, RF04, RNF02
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Alta (S2 / P2)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:58:19 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Com `unit-01` iniciada para `202601004` e solução válida na 2ª questão sorteada, executar `unicode test ../unit-01/<slug>` a partir do workspace do aluno.
2. Executar `unicode submit <slug> -u unit-01 --arquivo <repo>/pyproject.toml` apontando para arquivo fora de `UNICODE_STUDENT_WORKSPACE_DIR`.
3. Inspecionar os códigos de saída e a coluna `attempts.code` no PostgreSQL.

**Esperado:** Ambos os comandos devem ser rejeitados localmente pela CLI (`exit != 0`) por violarem o formato de slug e o confinamento a `UNICODE_STUDENT_WORKSPACE_DIR`, sem gravar arquivo externo no banco.

**Obtido:** `unicode test ../unit-01/inverter-string` aceitou path traversal no slug (`exit=0`) e executou localmente; `unicode submit --arquivo pyproject.toml` leu arquivo fora do workspace e persistiu 1.408 caracteres de `pyproject.toml` em `attempts.code` no PostgreSQL (em `SE-01-06`, junctions apontando para fora do workspace também foram seguidas).

**Diagnóstico técnico:** Em `src/unicode/cli_student.py`, `resolve_local_question_files()` resolve `file_path.resolve()` e concatena `child / slug / "solution.py"` sem verificar se o caminho resolvido permanece dentro de `workspace_dir.resolve()` (`is_relative_to`) nem rejeitar `..`, `/` ou `\` no argumento `slug`.

**Evidências:** [Print (CT-062.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-062.png) | [Log bruto (CT-062.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-062.log)

---

## DEF-010 · CSV Formula Injection (CWE-1236) na exportação de notas em GET /api/export.csv

- **Origem:** `SE-02 (SE-02-06, SE-02-10, SE-02-11) / CT-064`
- **Requisito violado:** RF08, PM09
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Alta (S2 / P2)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:58:25 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Restaurar o banco com `seed.py --reset` e cadastrar via `POST /api/students` o aluno `202690003` com nome `=CMD|' /C calc'!A0`, email `formula@aluno.dev` e turma `TURMA-EXP`.
2. Baixar as notas da unidade via `GET /api/export.csv?unit=unit-01` (ou botão `Exportar Notas da Unidade (.CSV)` no painel).
3. Inspecionar os bytes literais da linha do aluno `202690003`.

**Esperado:** Células iniciadas por `=`, `+`, `-`, `@`, `\t` ou `\r` devem ser neutralizadas (ex.: prefixadas com apóstrofo `'`) antes de gravar no CSV, evitando execução de fórmulas ao abrir no Excel/Calc.

**Obtido:** A API retornou HTTP 200 exportando literalmente os bytes `b"202690003,formula@aluno.dev,=CMD|' /C calc'!A0,TURMA-EXP,unit-01,0.0"` sem qualquer escape de fórmula e sem BOM UTF-8 (`\xef\xbb\xbf`).

**Diagnóstico técnico:** Em `src/unicode/services/grades.py` (`format_grades_csv`), os campos textuais (`registration`, `email`, `name`, `class_group`) são enviados diretamente a `csv.writer` sem neutralização contra CSV Formula Injection (CWE-1236).

**Evidências:** [Print (CT-064.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-064.png) | [Log bruto (CT-064.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-064.log)

---

## DEF-011 · Exclusão de turma inteira pela UI (Apagar Turma -> DELETE /api/students/classes/{class_group}) falha com HTTP 500

- **Origem:** `SE-02 (SE-02-04) / CT-065`
- **Requisito violado:** RF08, PM06
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Crítica (S1 / P1)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:58:29 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Autenticar no painel web (`http://127.0.0.1:8000/login`) como `admin@unicode.local` e acessar `/alunos`.
2. Filtrar pela turma `Turma TURMA-B`, clicar em `Apagar Turma TURMA-B` e confirmar no botão `Apagar Turma` do `ConfirmDeleteModal`.
3. Observar a resposta na aba Network, o toast na UI e a tabela `students` no PostgreSQL.

**Esperado:** `DELETE /api/students/classes/TURMA-B` deve retornar HTTP 200, excluir os alunos e registros dependentes de `TURMA-B`, fechar o modal e atualizar a tela.

**Obtido:** `DELETE /api/students/classes/TURMA-B` retornou `HTTP 500 Internal Server Error` em texto puro; a UI exibiu o toast genérico `Erro HTTP 500`, manteve o `ConfirmDeleteModal` aberto e preservou a aluna `202601004` (`Camila Rocha`) intacta no PostgreSQL.

**Diagnóstico técnico:** Em `src/unicode/services/students.py` (`delete_class_group()`), o endpoint administrativo executa `DELETE FROM sessions WHERE student_registration = ANY(%s)` sob a role `unicode_panel`. A migration `0003_panel_write_permissions.py` concedeu `DELETE` em `sessions` à role `unicode_panel`, mas sem privilégio `SELECT` na tabela `sessions` (omitido na `0002_role_grants.py`), exigido pelo PostgreSQL para avaliar a cláusula `WHERE student_registration = ANY(%s)`, resultando em `InsufficientPrivilege` / `HTTP 500` (mesma causa-raiz do `DEF-002`, porém bloqueando aqui o endpoint distinto de exclusão de turma inteira). Além disso, o modal destrutivo em lote não exige confirmação nominal da turma.

**Evidências:** [Print (CT-065.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-065.png) | [Log bruto (CT-065.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-065.log)

---

## DEF-012 · Divergência entre o cabeçalho CSV documentado no ImportCsvModal (registration,email,name,class_group) e o parser do backend

- **Origem:** `SE-02 (SE-02-07) / CT-066`
- **Requisito violado:** RF06, RF08, RN10
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Alta (S2 / P2)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:58:31 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Em `/alunos`, clicar em `Importar CSV` e observar a instrução destacada: `Formato esperado do cabeçalho CSV: registration,email,name,class_group`.
2. Criar um arquivo CSV com exatamente esse cabeçalho e uma linha válida (`202690020,docheader@aluno.dev,Aluno Cabecalho Modal,TURMA-EXP`).
3. Selecionar o arquivo no `ImportCsvModal` e clicar em `Enviar e Importar`.

**Esperado:** O arquivo seguindo o cabeçalho oficial documentado no próprio modal deve ser aceito com HTTP 200 e importar o aluno `202690020` no PostgreSQL.

**Obtido:** `POST /api/students/import-csv` rejeitou o arquivo com `HTTP 400 Bad Request` e payload `{"detail":"coluna obrigatória ausente (esperadas: 'email' e 'matricula')"}`; nenhum aluno foi criado no banco.

**Diagnóstico técnico:** `web/src/components/organisms/ImportCsvModal.tsx` (linhas 108–111) orienta o professor a usar cabeçalhos em inglês (`registration,email,name,class_group`), mas `_normalize_header_name()` em `src/unicode/services/students.py` aceita apenas nomes em português (`matricula`, `email`/`mail`, `nome`, `turma`), fazendo o fluxo falhar quando o usuário segue a instrução da interface.

**Evidências:** [Print (CT-066.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-066.png) | [Log bruto (CT-066.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-066.log)

---

## DEF-013 · Ausência de validação de matrícula numérica e limite de tamanho do nome no StudentModal/POST /api/students gera aluno zumbi (HTTP 405) e overflow horizontal

- **Origem:** `SE-02 (SE-02-08) / CT-067`
- **Requisito violado:** RF08, RN10, PM06
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Alta (S2 / P2)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:58:34 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Em `/alunos`, clicar em `Novo Aluno` e cadastrar matrícula `2026/01`, nome com 320 caracteres (`'A'*320`), email `slash@aluno.dev` e turma `TURMA-EXP`.
2. Observar o layout horizontal da tabela `/alunos`.
3. Clicar em `Editar` na linha `2026/01` e salvar (`Salvar Aluno`); em seguida clicar em `Histórico`.

**Esperado:** Tanto o `StudentModal` quanto `POST /api/students` devem rejeitar matrículas não numéricas (com `/`) e nomes acima de um limite máximo com `HTTP 400`, preservando o layout da tabela e as rotas.

**Obtido:** `POST /api/students` aceitou com `HTTP 201 Created` e gravou no PostgreSQL; o nome de 320 chars estourou a largura da tabela (`scrollWidth=3631px > 1230px`); tentar editar disparou `PUT /api/students/2026%2F01 -> HTTP 405 Method Not Allowed` (registro ineditável); clicar em `Histórico` (`/alunos/2026/01`) quebrou a rota SPA e redirecionou para `/`.

**Diagnóstico técnico:** Diferente de `parse_students_csv` (que valida `_REGISTRATION_RE = ^[0-9]+$`), `create_student()` em `src/unicode/services/students.py` e `StudentModal.tsx` não validam formato numérico nem comprimento máximo dos campos. Quando a matrícula contém `/`, o Starlette/FastAPI decodifica `%2F`, deixa de casar `PUT /api/students/{registration}` e cai no catch-all `GET /{full_path:path}`, retornando 405; no React Router, `/alunos/2026/01` também não casa `/alunos/:registration`.

**Evidências:** [Print (CT-067.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-067.png) | [Log bruto (CT-067.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-067.log)

---

## DEF-014 · Ausência de timeout de leitura no socket IPC do unicode-daemon (Slowloris) e oráculo de test_eval.py em disco antes da validação no banco

- **Origem:** `SE-01 (SE-01-08)`
- **Requisito violado:** RNF02, RNF03, RNF04
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Média (S3 / P3)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:20:37 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Abrir conexão TCP crua para `127.0.0.1:19099` (`unicode-daemon`) e enviar um fragmento JSON sem delimitador `\n`, mantendo o socket aberto por 2,5 s+.
2. Enviar em outra conexão IPC crua uma requisição `submit` autenticada com `unit_code=".."` e `question_slug="questions/unit-01/inverter-string"`.

**Esperado:** O daemon deve encerrar conexões parciais/ociosas após timeout curto de leitura e validar o formato de `unit_code`/`question_slug` e a propriedade da questão no banco antes de consultar caminhos em disco.

**Obtido:** A conexão parcial sem `\n` permaneceu aberta indefinidamente (`STILL_OPEN_AFTER_2.5s`), mantendo a thread do servidor bloqueada (risco de Slowloris / exaustão de threads). Na requisição IPC com `unit_code=".."`, a checagem de existência de `test_eval.py` em disco atravessou o path traversal e só foi barrada depois na consulta ao banco (`not_found`), atuando como oráculo de filesystem.

**Diagnóstico técnico:** Em `src/unicode/daemon/server.py`, `_DaemonRequestHandler` herda `StreamRequestHandler` sem configurar `self.request.settimeout(...)` sobre `ThreadingMixIn`. Em `src/unicode/services/submissions.py` (`submit_solution`), a resolução do caminho de `test_eval.py` em disco antecede `reserve_attempt()` e a validação de formato dos identificadores.

**Evidências:** [Print (SE-01-08.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-08.png) | [Log bruto (SE-01-08.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-08.log)

---

## DEF-015 · HTTP 500 em CSV com byte NUL (\x00), rejeição de Excel ANSI (cp1252) com exceção crua em inglês e exposição pública de /api/docs e /api/openapi.json

- **Origem:** `SE-02 (SE-02-05, SE-02-11)`
- **Requisito violado:** RF06, RF08, RNF02
- **Commit testado:** `4d99ccd`
- **Severidade / Prioridade:** Média (S3 / P3)
- **Status:** Aberto para correção futura
- **Data da evidência:** 10/12/2026 09:36:20 BRT

**Passos para reproduzir (a partir do `seed.py`):**
1. Em `/alunos` -> `Importar CSV`, enviar um CSV UTF-8 contendo byte NUL (`0x00`) no campo `nome` (`nul_utf8.csv`).
2. Enviar um CSV salvo em codificação Excel Windows PT-BR (`cp1252` com `"João Ação"`).
3. Requisitar `GET /api/docs` e `GET /api/openapi.json` sem cabeçalho `Authorization`.

**Esperado:** CSV com byte NUL deve retornar `HTTP 400` com mensagem amigável em PT-BR (nunca `HTTP 500`); CSV `cp1252` deve ser aceito via fallback ou rejeitado em PT-BR sem exceção interna em inglês; `/api/docs` e `/api/openapi.json` não devem ficar expostos publicamente sem autenticação.

**Obtido:** `nul_utf8.csv` disparou `HTTP 500 Internal Server Error` no `INSERT` do PostgreSQL; `excel_latin1.csv` falhou com `HTTP 400` exibindo na UI `"falha ao decodificar arquivo CSV: 'utf-8' codec can't decode byte 0xe3 in position 60: invalid continuation byte"`; `GET /api/docs` (1.032 B) e `GET /api/openapi.json` (7.772 B) responderam `HTTP 200 OK` sem autenticação (`SE-02-11`).

**Diagnóstico técnico:** Em `src/unicode/services/students.py`, `parse_students_csv` não rejeita bytes `\x00` nem aplica fallback controlado de decodificação `cp1252`, e `import_students` captura apenas `UniqueViolation` deixando erros de encoding/NUL do `psycopg` subirem como HTTP 500. Em `src/unicode/web/app.py`, `create_app()` expõe `docs_url="/api/docs"` e `openapi_url="/api/openapi.json"` sem dependência de autenticação `require_admin`.

**Evidências:** [Print (SE-02-05.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-05.png) | [Log bruto (SE-02-05.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-05.log) | [Print (SE-02-11.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-11.png) | [Log bruto (SE-02-11.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-11.log)

---
