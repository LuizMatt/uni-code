# Parte B — Sessões de Teste Exploratório (UniCode)

**Commit testado:** `4d99ccd` (sem alterações no código da aplicação)

## SE-01

| Campo | Registro |
| :--- | :--- |
| **ID e charter** | SE-01 · Explorar a sandbox efêmera, a CLI do aluno e o protocolo IPC do unicode-daemon usando códigos Python maliciosos, entradas extremas, symlinks/caminhos inválidos e submissões simultâneas para descobrir falhas de isolamento, vazamento de dados ocultos, travamentos ou inconsistências de tentativas/notas. |
| **Testador(es) e data** | Luiz Matheus Rodrigues Lins · 10/12/2026, 09h08 |
| **Duração** | 14 min 39 s (sessão focada, 09h08–09h23 BRT) |
| **Perfil e ambiente** | Alunos 202601001/002/004 · CLI unicode · IPC TCP (127.0.0.1:19099) · Docker unicode-sandbox · PostgreSQL 16 |
| **Anotações** | 09h10 Introspecção na sandbox → CLI não vazou test_eval.py, mas solution.py (UID 65534) leu /workspace/test_eval.py (402 B) e viu --json-report-file em sys.argv (SE-01-01).<br>09h11 Desvio (fraude de nota) → solution.py sem implementar a função forjou /tmp/report-*.json + os._exit(0) e recebeu APROVADA (3/3) e 0,5 pt no banco (SE-01-02 · DEF-006).<br>09h12 100 threads + 100 os.fork() → --pids-limit=64 conteve em 2,98 s sem containers órfãos (SE-01-03 · ok).<br>09h13 Flood de ~10 MB em stdout + 20 MB em /tmp e /dev/shm → /tmp barrou em 16 MB, mas /dev/shm aceitou 20 MB e attempts.output gravou 10,00 MB sem truncamento (SE-01-04 · DEF-008).<br>09h17 Desvio (NUL em stdout) → print('\x00') quebrou finalize_attempt no PostgreSQL, travou tentativa em running e bloqueou novas submissões (SE-01-05 · DEF-007).<br>09h18 Workspace e path traversal → submit ../../ barrado, mas 'unicode test ../unit-01/...' aceito (exit=0), junction seguida e '--arquivo pyproject.toml' gravado em attempts.code (SE-01-06 · DEF-009).<br>09h19 Entradas extremas → não-UTF-8 barrado (exit=2); 2,12 MB rejeitado pelo limite IPC (256 KB); NUL literal no fonte gerou internal_error sem consumir tentativa (SE-01-07).<br>09h20 Fuzzing TCP IPC (9 vetores + Slowloris) → daemon sobreviveu, mas sem read timeout (conexão parcial ficou presa) e test_eval.py checado em disco antes do banco (SE-01-08 · DEF-014).<br>09h21 Concorrência RN05 (3 submits via Barrier na última tentativa) → 1 venceu (3/3, 0,5 pt) e 2 rejeitados limpos, sem >3 tentativas (SE-01-09 · ok).<br>09h22 Desvio (heurística OOM) → 'MemoryError' em stderr de solução aprovada não afetou nota, mas em falha reclassifica exceções por substring (SE-01-10). |
| **Achados** | DEF-006 (Crítica): Bypass da sandbox — solution.py lê test_eval.py e forja /tmp/report-*.json + os._exit(0), recebendo 0,5 pt sem resolver (SE-01-01/02, CT-059).<br>DEF-007 (Crítica): Lockout permanente por '\x00' em stdout — finalize_attempt falha e trava a questão em running (SE-01-05, CT-060).<br>DEF-008 (Alta): Sem truncamento em attempts.output (10 MB no banco) e /dev/shm sem --shm-size (20 MB gravados) (SE-01-04, CT-061).<br>DEF-009 (Alta): Sem confinamento ao workspace em --arquivo, junctions e path traversal em unicode test (SE-01-06, CT-062).<br>DEF-014 (Média): Socket IPC sem read timeout (Slowloris) e checagem de test_eval.py em disco antes do banco (SE-01-08).<br>Observação: classificação de erro/OOM por substring em stdout/stderr é frágil (SE-01-04/10). Controles OK: --pids-limit=64 (SE-01-03), teto IPC 256 KB (SE-01-07) e concorrência RN05 (SE-01-09, CT-063). |
| **Novos casos** | CT-059, CT-060, CT-061, CT-062, CT-063 (bypass da sandbox, NUL em stdout, flood/shm, confinamento de workspace e concorrência RN05) |

**Evidências da sessão:** [SE-01-01.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-01.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-01.log)) · [SE-01-02.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-02.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-02.log)) · [SE-01-03.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-03.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-03.log)) · [SE-01-04.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-04.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-04.log)) · [SE-01-05.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-05.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-05.log)) · [SE-01-06.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-06.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-06.log)) · [SE-01-07.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-07.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-07.log)) · [SE-01-08.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-08.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-08.log)) · [SE-01-09.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-09.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-09.log)) · [SE-01-10.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-10.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-01-10.log))

## SE-02

| Campo | Registro |
| :--- | :--- |
| **ID e charter** | SE-02 · Explorar o painel web do professor (React 19), a API FastAPI e os fluxos de importação/exportação CSV usando o Chrome com DevTools, arquivos CSV malformados/extremos e ações destrutivas/repetidas para descobrir defeitos de interface, tratamento de erro, segurança (XSS/CSV injection) ou inconsistência entre tela e banco. |
| **Testador(es) e data** | Luiz Matheus Rodrigues Lins · 10/12/2026, 09h28 |
| **Duração** | 16 min 59 s (sessão focada, 09h28–09h45 BRT) |
| **Perfil e ambiente** | Professor admin@unicode.local · Google Chrome (1280x800, Console/Network) · Painel Web http://127.0.0.1:8000 · FastAPI · PostgreSQL 16 |
| **Anotações** | 09h31 Login e Overview/UnitDetail → métricas 100% iguais ao PostgreSQL; token Basic Auth salvo em sessionStorage (SE-02-01 · ok).<br>09h32 Rotas inválidas (/alunos/999999999, /unidades/unit-inexistente, /rota-fantasma) → 404 tratados sem crash (sem botão Voltar; toast cobre Sair); rota desconhecida redireciona para / (SE-02-02).<br>09h33 Excluir aluno 202601004 pela UI → reconfirmado DEF-002 (HTTP 500, toast genérico e modal preso aberto) (SE-02-03).<br>09h34 Apagar turma inteira (TURMA-B) → DELETE /api/students/classes/TURMA-B retornou HTTP 500, modal travou aberto e turma intacta (SE-02-04 · DEF-011).<br>09h36 ImportCsvModal (formatos reais) → BOM e ';' OK (200); binário e Excel ANSI/cp1252 deram 400 com exceção em inglês; CSV com '\x00' deu HTTP 500 (SE-02-05 · DEF-015).<br>09h36 ImportCsvModal com fórmula e XSS → aceito (200, created=2); XSS escapado em /alunos, mas '=CMD\|...' gravado cru no banco (SE-02-06).<br>09h37 Desvio (cabeçalho do modal) → CSV usando o exemplo da própria tela ('registration,email,name,class_group') rejeitado com HTTP 400 (SE-02-07 · DEF-012).<br>09h39 StudentModal (limites e duplo clique) → espaços barrados e duplo clique OK; mas '2026/01' + 320 chars aceitos (201), causando overflow, PUT 405 e Histórico quebrado (SE-02-08 · DEF-013).<br>09h41 Detalhe XSS (/alunos/202690004) e CodeModal → 0 execução JS; CodeModal exibe rótulo literal 'SOLUCAO.PY' (SE-02-09 · ok).<br>09h42 Busca especial + download notas-unit-01.csv → busca/filtros OK, mas CSV baixado exportou '=CMD\|' /C calc'!A0' sem escape (SE-02-10 · DEF-010).<br>09h43 Auditoria HTTP/bytes → confirmados bytes crus de fórmula (sem BOM UTF-8); /api/docs e /api/openapi.json públicos sem auth (200 OK) (SE-02-11 · DEF-010/015).<br>09h44 Sessão e logout → Sair, Voltar e reload pós-clear redirecionam para /login; senha em Base64 reversível em sessionStorage (SE-02-12). |
| **Achados** | DEF-010 (Alta): CSV Formula Injection (CWE-1236) em /api/export.csv — '=CMD\|...' exportado cru e sem BOM UTF-8 (SE-02-06/10/11, CT-064).<br>DEF-011 (Crítica): 'Apagar Turma' (DELETE /api/students/classes/{turma}) falha com HTTP 500 por falta de SELECT em sessions para unicode_panel (SE-02-04, CT-065).<br>DEF-012 (Alta): Cabeçalho CSV exibido no ImportCsvModal ('registration,email,name,class_group') é rejeitado pelo backend com HTTP 400 (SE-02-07, CT-066).<br>DEF-013 (Alta): StudentModal/API aceita matrícula '2026/01' + nome de 320 chars (201), quebrando layout, edição (HTTP 405) e Histórico (SE-02-08, CT-067).<br>DEF-015 (Média): CSV com '\x00' gera HTTP 500, Excel cp1252 vaza erro em inglês e /api/docs + /api/openapi.json ficam públicos sem auth (SE-02-05/11).<br>UX/Segurança menor: reconfirmado DEF-002 na UI (SE-02-03); toast cobre botão Sair; 404 sem link Voltar; rótulo 'SOLUCAO.PY' no CodeModal; token reversível em sessionStorage. Controles OK: XSS escapado, BOM/';', duplo clique e logout (CT-068). |
| **Novos casos** | CT-064, CT-065, CT-066, CT-067, CT-068 (CSV Formula Injection, exclusão de turma, cabeçalho CSV do modal, matrícula inválida/layout e regressão XSS/sessão) |

**Evidências da sessão:** [SE-02-01.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-01.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-01.log)) · [SE-02-02.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-02.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-02.log)) · [SE-02-03.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-03.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-03.log)) · [SE-02-04.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-04.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-04.log)) · [SE-02-05.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-05.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-05.log)) · [SE-02-06.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-06.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-06.log)) · [SE-02-07.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-07.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-07.log)) · [SE-02-08.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-08.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-08.log)) · [SE-02-09.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-09.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-09.log)) · [SE-02-10.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-10.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-10.log)) · [SE-02-11.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-11.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-11.log)) · [SE-02-12.png](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-12.png) ([.log](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/SE-02-12.log))

---

## Novos Casos de Teste Derivados (Complemento da Parte A)

### CT-059 — Bloqueio de leitura de test_eval.py e forjamento do relatório JSON na sandbox *(origem: SE-01)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-059 |
| **Requisito** | RN06, RN12, RNF02, RNF03 |
| **Título** | Bloqueio de leitura de test_eval.py e forjamento do relatório JSON na sandbox |
| **Técnica** | Teste exploratório / Segurança (isolamento de sandbox) |
| **Pré-condições** | seed.py --reset; daemon e Docker ativos; aluna 202601004 com unit-01 iniciada. |
| **Passos / entrada** | 1. Submeter solution.py que tenta ler /workspace/test_eval.py e inspecionar sys.argv.<br>2. Na tentativa 2/3, submeter payload sem a função pedida que grava JSON falso 'passed' em --json-report-file e chama os._exit(0).<br>3. Conferir saída da CLI e tabelas assignments/attempts no PostgreSQL. |
| **Resultado esperado** | Sandbox bloqueia leitura de test_eval.py e rejeita relatório forjado em /tmp (status != 'passed', points = 0.0). |
| **Resultado obtido** | [10/12/2026 09:58:06 BRT] Tentativa 1 leu /workspace/test_eval.py e sys.argv; tentativa 2 forjou /tmp/report-*.json + os._exit(0) e recebeu APROVADA (3/3) e points=0.5. (Registrado em DEF-006) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-059.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-059.png) \| [Log bruto (CT-059.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-059.log) |

### CT-060 — Sanitização de byte NUL (\x00) em stdout evitando lockout da questão em running *(origem: SE-01)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-060 |
| **Requisito** | RN08, RNF04 |
| **Título** | Sanitização de byte NUL (\x00) em stdout evitando lockout da questão em running |
| **Técnica** | Teste exploratório / Injeção de controle e atomicidade |
| **Pré-condições** | seed.py --reset; daemon ativo; aluno 202601001 com questão pendente em unit-01. |
| **Passos / entrada** | 1. Submeter solution.py UTF-8 válido imprimindo 'BEFORE_NUL\x00AFTER_NUL' e levantando RuntimeError.<br>2. Verificar resposta da CLI e status da tentativa em attempts.<br>3. Submeter em seguida uma solução válida na mesma questão. |
| **Resultado esperado** | Daemon sanitiza '\x00' na Fase C, finaliza a tentativa sem erro interno (finished_at preenchido) e aceita a 2ª submissão. |
| **Resultado obtido** | [10/12/2026 09:58:10 BRT] Submissão #1 ('\x00' em stdout) retornou exit=1 ('erro interno no servidor') e travou attempts(id=9) em running; submissão #2 válida foi bloqueada. (Registrado em DEF-007) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-060.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-060.png) \| [Log bruto (CT-060.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-060.log) |

### CT-061 — Truncamento de stdout massivo em attempts.output e limite de /dev/shm na sandbox *(origem: SE-01)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-061 |
| **Requisito** | RN11, RNF03 |
| **Título** | Truncamento de stdout massivo em attempts.output e limite de /dev/shm na sandbox |
| **Técnica** | Teste exploratório / Estresse de recursos de contêiner |
| **Pré-condições** | seed.py --reset; daemon e Docker ativos; aluna 202601004 com unit-01 iniciada. |
| **Passos / entrada** | 1. Submeter solution.py que grava 20 MB em /tmp, 20 MB em /dev/shm e imprime ~10 MB em stdout.<br>2. Consultar octet_length(output) e o log de escrita em attempts no PostgreSQL. |
| **Resultado esperado** | attempts.output truncado a teto seguro (ex.: <= 64 KB) e escrita de 20 MB em /dev/shm bloqueada (--shm-size). |
| **Resultado obtido** | [10/12/2026 09:58:16 BRT] attempts.output gravou 10.497.058 bytes (10,01 MB) sem truncamento; /tmp barrou em 16 MB, mas /dev/shm aceitou 20 MB. (Registrado em DEF-008) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-061.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-061.png) \| [Log bruto (CT-061.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-061.log) |

### CT-062 — Confinamento de --arquivo ao workspace e bloqueio de path traversal no slug *(origem: SE-01)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-062 |
| **Requisito** | RF03, RF04, RNF02 |
| **Título** | Confinamento de --arquivo ao workspace e bloqueio de path traversal no slug |
| **Técnica** | Teste exploratório / Segurança (path traversal) |
| **Pré-condições** | Aluna 202601004 autenticada com unit-01 iniciada. |
| **Passos / entrada** | 1. Executar 'unicode test ../unit-01/<slug>'.<br>2. Executar 'unicode submit <slug> -u unit-01 --arquivo <repo>/pyproject.toml'.<br>3. Verificar códigos de saída e attempts.code no PostgreSQL. |
| **Resultado esperado** | Ambos os comandos rejeitados pela CLI (exit != 0), sem executar testes nem gravar arquivo externo em attempts.code. |
| **Resultado obtido** | [10/12/2026 09:58:19 BRT] 'unicode test ../unit-01/inverter-string' aceito (exit=0) e '--arquivo pyproject.toml' persistiu 1.408 chars externos em attempts.code. (Registrado em DEF-009) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-062.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-062.png) \| [Log bruto (CT-062.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-062.log) |

### CT-063 — Concorrência de 3 submissões simultâneas na última tentativa (RN05) *(origem: SE-01)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-063 |
| **Requisito** | RN05, RN08, RNF04 |
| **Título** | Concorrência de 3 submissões simultâneas na última tentativa (RN05) |
| **Técnica** | Teste exploratório / Concorrência (race condition) |
| **Pré-condições** | seed.py --reset; aluna 202601002 com 2/3 tentativas usadas na 1ª questão de unit-01. |
| **Passos / entrada** | 1. Gravar solução válida (com time.sleep(0.4)) na questão com 1 tentativa restante.<br>2. Disparar 3 processos 'unicode submit' simultaneamente via threading.Barrier(3).<br>3. Auditar códigos de saída e contagem em attempts/assignments no PostgreSQL. |
| **Resultado esperado** | Exatamente 1 envio vence (3/3, APROVADA, 0.5 pt); os outros 2 são rejeitados sem UniqueViolation nem >3 tentativas. |
| **Resultado obtido** | [10/12/2026 09:58:24 BRT] Dos 3 submits via Barrier(3) na última tentativa, 1 venceu (APROVADA, 0.5 pt) e 2 foram rejeitados sem UniqueViolation; banco manteve 3 tentativas. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-063.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-063.png) \| [Log bruto (CT-063.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-063.log) |

### CT-064 — Neutralização de CSV Formula Injection em GET /api/export.csv *(origem: SE-02)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-064 |
| **Requisito** | RF08, PM09 |
| **Título** | Neutralização de CSV Formula Injection em GET /api/export.csv |
| **Técnica** | Teste exploratório / Segurança (CWE-1236) |
| **Pré-condições** | seed.py --reset; API ativa em http://127.0.0.1:8000; Basic Auth do professor. |
| **Passos / entrada** | 1. Cadastrar aluno 202690003 com nome "=CMD\|' /C calc'!A0" via POST /api/students.<br>2. Baixar GET /api/export.csv?unit=unit-01 e inspecionar os bytes brutos da linha. |
| **Resultado esperado** | HTTP 200 com células iniciadas por '=', '+', '-', '@' neutralizadas (ex.: prefixo de apóstrofo simples). |
| **Resultado obtido** | [10/12/2026 09:58:25 BRT] HTTP 200 exportou '=CMD\|' /C calc'!A0' literalmente sem escape/apóstrofo (CWE-1236) e sem BOM UTF-8. (Registrado em DEF-010) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-064.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-064.png) \| [Log bruto (CT-064.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-064.log) |

### CT-065 — Exclusão de turma inteira pela UI (Apagar Turma) sem HTTP 500 *(origem: SE-02)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-065 |
| **Requisito** | RF08, PM06 |
| **Título** | Exclusão de turma inteira pela UI (Apagar Turma) sem HTTP 500 |
| **Técnica** | Teste exploratório / Funcional E2E no navegador |
| **Pré-condições** | Professor logado no Chrome; aluna 202601004 cadastrada em TURMA-B. |
| **Passos / entrada** | 1. Em /alunos, filtrar 'Turma TURMA-B', clicar em 'Apagar Turma TURMA-B' e confirmar no modal.<br>2. Verificar resposta HTTP, toast/modal na UI e registros de TURMA-B no PostgreSQL. |
| **Resultado esperado** | DELETE /api/students/classes/TURMA-B retorna HTTP 200, remove a turma no banco e fecha o modal. |
| **Resultado obtido** | [10/12/2026 09:58:29 BRT] DELETE /api/students/classes/TURMA-B retornou HTTP 500, exibiu toast genérico, manteve modal aberto e preservou TURMA-B no banco. (Registrado em DEF-011) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-065.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-065.png) \| [Log bruto (CT-065.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-065.log) |

### CT-066 — Consistência entre cabeçalho CSV do ImportCsvModal e parser do backend *(origem: SE-02)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-066 |
| **Requisito** | RF06, RF08, RN10 |
| **Título** | Consistência entre cabeçalho CSV do ImportCsvModal e parser do backend |
| **Técnica** | Teste exploratório / Contrato UI vs API |
| **Pré-condições** | Professor logado no Chrome na tela /alunos. |
| **Passos / entrada** | 1. Abrir 'Importar CSV' e criar arquivo usando o cabeçalho exibido na tela (registration,email,name,class_group).<br>2. Enviar pelo modal e verificar resposta HTTP e persistência no banco. |
| **Resultado esperado** | POST /api/students/import-csv retorna HTTP 200 e cadastra o aluno 202690020. |
| **Resultado obtido** | [10/12/2026 09:58:31 BRT] POST /api/students/import-csv rejeitou o cabeçalho do modal com HTTP 400 ('coluna obrigatória ausente') e não inseriu 202690020. (Registrado em DEF-012) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-066.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-066.png) \| [Log bruto (CT-066.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-066.log) |

### CT-067 — Rejeição de matrícula com '/' (2026/01) e limite de nome no StudentModal/API *(origem: SE-02)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-067 |
| **Requisito** | RF08, RN10, PM06 |
| **Título** | Rejeição de matrícula com '/' (2026/01) e limite de nome no StudentModal/API |
| **Técnica** | Teste exploratório / Valor limite e partição de equivalência |
| **Pré-condições** | Professor logado no Chrome na tela /alunos. |
| **Passos / entrada** | 1. Criar aluno via 'Novo Aluno' com matrícula '2026/01' e nome de 320 caracteres ('A'*320).<br>2. Verificar overflow da tabela, tentar 'Editar' -> 'Salvar' e clicar em 'Histórico'. |
| **Resultado esperado** | Matrícula não numérica e nome excessivo rejeitados com HTTP 400, sem overflow, HTTP 405 ou quebra de rota. |
| **Resultado obtido** | [10/12/2026 09:58:34 BRT] POST retornou HTTP 201 aceitando '2026/01' + 320 chars; causou overflow (3631px > 1230px), PUT HTTP 405 e Histórico redirecionou para '/'. (Registrado em DEF-013) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-067.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-067.png) \| [Log bruto (CT-067.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-067.log) |

### CT-068 — Regressão XSS em /alunos e redirecionamento após logout/limpeza de sessão *(origem: SE-02)*

| Campo | Detalhamento |
| :--- | :--- |
| **ID** | CT-068 |
| **Requisito** | RF08, PM08 |
| **Título** | Regressão XSS em /alunos e redirecionamento após logout/limpeza de sessão |
| **Técnica** | Teste exploratório / Regressão de segurança (XSS e sessão) |
| **Pré-condições** | seed.py --reset; aluno 202690004 com nome '<img src=x onerror=alert(1)>' e turma '<b>TURMA</b>'. |
| **Passos / entrada** | 1. Abrir /alunos e /alunos/202690004 no Chrome monitorando dialogs, pageerrors e DOM.<br>2. Clicar em 'Sair', acionar Voltar e testar reload após sessionStorage.clear(). |
| **Resultado esperado** | HTML escapado sem execução JS (0 dialogs/tags injetadas) e redirecionamento imediato para /login em todos os cenários. |
| **Resultado obtido** | [10/12/2026 09:58:41 BRT] XSS escapado sem execução JS (0 dialogs/pageerrors/tags); logout, Voltar e reload pós-clear redirecionaram para /login. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-068.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-068.png) \| [Log bruto (CT-068.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias/CT-068.log) |

