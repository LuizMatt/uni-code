# Parte A — Catálogo Completo de Casos de Teste (UniCode)

- **Commit testado:** `4d99ccd`
- **Resumo:** **58** casos executados — **53 Passou**, **5 Falhou**, **0 Bloqueado**.

## Bloco 1 · Autenticação SSH, Sessão e Rate Limit

### CT-001 — Login SSH válido de aluno cadastrado cria sessão SHA-256 e registra auditoria

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-001` |
| **Requisito** | RF01, RN01, RN13, RN14, PM01 |
| **Título** | Login SSH válido de aluno cadastrado cria sessão SHA-256 e registra auditoria |
| **Técnica** | Partição de equivalência (credenciais institucionais válidas) |
| **Pré-condições** | Banco restaurado com seed.py; aluna Camila Rocha (202601004 / camila.rocha@aluno.dev) cadastrada; unicode-daemon ativo. |
| **Passos / entrada** | 1. Executar unicode-login com SSH_CONNECTION='198.51.100.10 54001 10.0.0.1 22'.<br>2. Informar Email: camila.rocha@aluno.dev e Matrícula: 202601004.<br>3. Inspecionar a tabela sessions durante a sessão ativa (token_hash de 32 bytes e expires_at = created_at + 14400 s).<br>4. Encerrar a sessão. |
| **Resultado esperado** | Autenticação aceita (exit 0); sessão criada em sessions com hash SHA-256 de 32 bytes e TTL de 4 h; eventos create_session e login gravados em audit_log para student:202601004. |
| **Resultado obtido** | [09/12/2026 16:35:56 BRT] exit=0; sessão criada com hash SHA-256 (32 bytes) e TTL=14400s; revogada no logout (cnt=0); audit_log=['create_session', 'login', 'logout']. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-001.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-001.png) \| [Log (CT-001.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-001.log) |

### CT-002 — Login SSH aceita e-mail em maiúsculas sem diferenciar caixa (citext)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-002` |
| **Requisito** | RF01, RN01, RN02 |
| **Título** | Login SSH aceita e-mail em maiúsculas sem diferenciar caixa (citext) |
| **Técnica** | Partição de equivalência (e-mail válido em caixa alta / normalização citext) |
| **Pré-condições** | Banco restaurado com seed.py; aluno Lucas Silva (202601001 / lucas.silva@aluno.dev) cadastrado. |
| **Passos / entrada** | 1. Executar unicode-login com SSH_CONNECTION='198.51.100.11 54002 10.0.0.1 22'.<br>2. Informar Email: LUCAS.SILVA@ALUNO.DEV e Matrícula: 202601001.<br>3. Encerrar a sessão. |
| **Resultado esperado** | Acesso permitido normalmente (exit 0); sessão associada à matrícula 202601001. |
| **Resultado obtido** | [09/12/2026 16:35:57 BRT] exit=0; autenticado como matrícula 202601001 (workspace=C:\Users\luizm\Desktop\projetos\uni-code\workspaces\_qa_parte_a\202601001). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-002.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-002.png) \| [Log (CT-002.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-002.log) |

### CT-003 — Login SSH com e-mail não cadastrado é recusado sem criar sessão

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-003` |
| **Requisito** | RF01, RN01 |
| **Título** | Login SSH com e-mail não cadastrado é recusado sem criar sessão |
| **Técnica** | Partição de equivalência (e-mail inexistente) |
| **Pré-condições** | Banco restaurado com seed.py; e-mail nao.existe@aluno.dev ausente da tabela students. |
| **Passos / entrada** | 1. Executar unicode-login com SSH_CONNECTION='198.51.100.12 54003 10.0.0.1 22'.<br>2. Informar Email: nao.existe@aluno.dev e Matrícula: 202601001.<br>3. Consultar tabela sessions e audit_log no PostgreSQL. |
| **Resultado esperado** | Acesso negado (exit 1) com mensagem genérica 'Erro: credenciais inválidas.'; 0 sessões criadas; evento login_failed registrado em audit_log. |
| **Resultado obtido** | [09/12/2026 16:35:58 BRT] exit=1; mensagem='Erro: credenciais inválidas.'; sessions=0; audit=[{'actor': 'ip:198.51.100.12', 'action': 'login_failed'}]. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-003.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-003.png) \| [Log (CT-003.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-003.log) |

### CT-004 — Login SSH com matrícula divergente para e-mail válido é recusado

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-004` |
| **Requisito** | RF01, RN01 |
| **Título** | Login SSH com matrícula divergente para e-mail válido é recusado |
| **Técnica** | Partição de equivalência (e-mail válido com matrícula incorreta) |
| **Pré-condições** | Banco restaurado com seed.py; lucas.silva@aluno.dev pertence à matrícula 202601001. |
| **Passos / entrada** | 1. Executar unicode-login com SSH_CONNECTION='198.51.100.13 54004 10.0.0.1 22'.<br>2. Informar Email: lucas.silva@aluno.dev e Matrícula: 999999999.<br>3. Verificar tabela sessions no PostgreSQL. |
| **Resultado esperado** | Acesso negado (exit 1) com mensagem 'Erro: credenciais inválidas.'; nenhuma sessão criada. |
| **Resultado obtido** | [09/12/2026 16:35:59 BRT] exit=1; acesso negado com 'Erro: credenciais inválidas.'; sessions=0. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-004.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-004.png) \| [Log (CT-004.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-004.log) |

### CT-005 — Login SSH com credenciais vazias é recusado

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-005` |
| **Requisito** | RF01, RN01 |
| **Título** | Login SSH com credenciais vazias é recusado |
| **Técnica** | Partição de equivalência (campos obrigatórios vazios) |
| **Pré-condições** | Banco restaurado com seed.py. |
| **Passos / entrada** | 1. Executar unicode-login enviando e-mail vazio e matrícula vazia. |
| **Resultado esperado** | Acesso negado (exit 1) com mensagem 'Erro: credenciais inválidas.'; nenhuma sessão criada. |
| **Resultado obtido** | [09/12/2026 16:36:00 BRT] exit=1; acesso negado com 'Erro: credenciais inválidas.'. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-005.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-005.png) \| [Log (CT-005.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-005.log) |

### CT-006 — Login SSH de aluno com matrícula trancada (202601099 / Marcos Lima) — verificação D05

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-006` |
| **Requisito** | RF01, RN01, D05 |
| **Título** | Login SSH de aluno com matrícula trancada (202601099 / Marcos Lima) — verificação D05 |
| **Técnica** | Partição de equivalência (suposição de erro / conta trancada D05) |
| **Pré-condições** | Banco restaurado com seed.py; verificar presença de 202601099 no banco e testar login com marcos.lima@aluno.dev / 202601099. |
| **Passos / entrada** | 1. Consultar SELECT * FROM students WHERE registration = '202601099' após seed.py.<br>2. Executar unicode-login informando Email: marcos.lima@aluno.dev e Matrícula: 202601099. |
| **Resultado esperado** | Acesso negado (exit 1, 'Erro: credenciais inválidas.') para matrícula trancada; além disso, espera-se que 202601099 exista no seed com mecanismo explícito de bloqueio de matrícula trancada (D05). |
| **Resultado obtido** | [09/12/2026 16:36:01 BRT] Login recusado (exit=1), PORÉM aluno 202601099 (Marcos Lima) NÃO existe no seed.py (rows=0) e a tabela students não possui coluna de status/trancamento (colunas=['registration', 'email', 'name', 'class_group', 'created_at']): recusa ocorreu apenas por não cadastrado. (DEF-004) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-006.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-006.png) \| [Log (CT-006.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-006.log) |

### CT-007 — Rate limit de login SSH bloqueia a 6ª tentativa do mesmo IP e mantém outro IP livre

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-007` |
| **Requisito** | RF01, RN01, RN14 |
| **Título** | Rate limit de login SSH bloqueia a 6ª tentativa do mesmo IP e mantém outro IP livre |
| **Técnica** | Análise de valor limite (5 falhas no limite; 6ª tentativa bloqueada no mesmo IP) |
| **Pré-condições** | Banco restaurado com seed.py; limite padrão de 5 falhas em 60 s por IP. |
| **Passos / entrada** | 1. Com IP 203.0.113.77, executar 5 logins inválidos consecutivos (errado@aluno.dev / 202601001).<br>2. Na 6ª tentativa do mesmo IP 203.0.113.77, enviar credenciais VÁLIDAS (lucas.silva@aluno.dev / 202601001).<br>3. Em seguida, com IP distinto 203.0.113.88, enviar credenciais válidas (lucas.silva@aluno.dev / 202601001).<br>4. Conferir eventos login_failed e login_rate_limited em audit_log. |
| **Resultado esperado** | Tentativas 1 a 5 falham com exit 1; 6ª tentativa no IP .77 é bloqueada mesmo com credencial válida (exit 1 e login_rate_limited no audit_log); login no IP .88 é aceito (exit 0). |
| **Resultado obtido** | [09/12/2026 16:36:06 BRT] 5 falhas no IP .77 + 6ª tentativa válida bloqueada (exit=1, login_rate_limited registrado); IP .88 autenticado normalmente (exit=0). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-007.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-007.png) \| [Log (CT-007.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-007.log) |

### CT-008 — Expiração de sessão SSH por TTL (14 s aceito vs. 16 s recusado com TTL=15 s)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-008` |
| **Requisito** | RN13 |
| **Título** | Expiração de sessão SSH por TTL (14 s aceito vs. 16 s recusado com TTL=15 s) |
| **Técnica** | Análise de valor limite (TTL reduzido para 15 s: 14 s válido, 16 s expirado) |
| **Pré-condições** | Banco restaurado com seed.py; unicode-daemon ativo; sessão criada para 202601001 com UNICODE_SESSION_TTL_SECONDS=15. |
| **Passos / entrada** | 1. Criar sessão para o aluno 202601001 com TTL = 15 s.<br>2. Aos ~13-14 s de vida da sessão, executar unicode status.<br>3. Aguardar ultrapassar 16 s desde a criação e executar novamente unicode status com o mesmo token. |
| **Resultado esperado** | Comando antes de 15 s retorna exit 0; comando após 15 s (aos 16 s) é recusado com exit 2 e mensagem 'Erro de autenticação: sessão inválida ou expirada'. |
| **Resultado obtido** | [09/12/2026 16:36:24 BRT] TTL=15s: comando aos 13.0s aceito (exit=0); comando aos 17.2s recusado (exit=2, sessão inválida ou expirada). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-008.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-008.png) \| [Log (CT-008.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-008.log) |

### CT-009 — Sessão SSH é destruída imediatamente no logout e token revogado não funciona mais

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-009` |
| **Requisito** | RN13, RN14 |
| **Título** | Sessão SSH é destruída imediatamente no logout e token revogado não funciona mais |
| **Técnica** | Transição de estados (sessão ativa -> revogada no logout -> recusada) |
| **Pré-condições** | Banco restaurado com seed.py; unicode-daemon ativo. |
| **Passos / entrada** | 1. Iniciar sessão via unicode-login para 202601004, capturando o token UNICODE_SESSION e executando unicode status dentro da sessão.<br>2. Encerrar a sessão (logout).<br>3. Consultar SELECT COUNT(*) FROM sessions WHERE student_registration = '202601004'.<br>4. Tentar reutilizar o token capturado executando unicode status fora da sessão. |
| **Resultado esperado** | Dentro da sessão unicode status retorna exit 0; após logout, COUNT(*) em sessions = 0, evento logout gravado em audit_log e reutilização do token retorna exit 2 ('sessão inválida ou expirada'). |
| **Resultado obtido** | [09/12/2026 16:36:26 BRT] Durante sessão: exit=0; após logout: sessions=0 e reuso do token recusado com exit=2. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-009.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-009.png) \| [Log (CT-009.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-009.log) |

### CT-010 — CLI do aluno bloqueia comandos sem UNICODE_SESSION ou com token forjado

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-010` |
| **Requisito** | RF03, RN13, PM03 |
| **Título** | CLI do aluno bloqueia comandos sem UNICODE_SESSION ou com token forjado |
| **Técnica** | Partição de equivalência (sessão ausente e token forjado) |
| **Pré-condições** | unicode-daemon ativo. |
| **Passos / entrada** | 1. Executar unicode status sem a variável de ambiente UNICODE_SESSION.<br>2. Executar unicode status com UNICODE_SESSION='token-forjado-invalido'. |
| **Resultado esperado** | Ambos retornam exit 2: o primeiro exibe 'Erro: variável UNICODE_SESSION não definida (sessão não iniciada).' e o segundo exibe 'Erro de autenticação: sessão inválida ou expirada'. |
| **Resultado obtido** | [09/12/2026 16:36:28 BRT] Sem UNICODE_SESSION: exit=2; com token forjado: exit=2 ('sessão inválida ou expirada'). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-010.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-010.png) \| [Log (CT-010.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-010.log) |

## Bloco 2 · Sorteio, Status e Testes Públicos

### CT-011 — Primeiro acesso a uma unidade sorteia 2 de 5 questões e provisiona workspace sem test_eval.py

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-011` |
| **Requisito** | RF02, RN03, RN12, RN14, PM02 |
| **Título** | Primeiro acesso a uma unidade sorteia 2 de 5 questões e provisiona workspace sem test_eval.py |
| **Técnica** | Partição de equivalência (primeiro sorteio em unidade ativa) |
| **Pré-condições** | Banco restaurado com seed.py; aluna Camila Rocha (202601004) sem sorteio; sessão ativa. |
| **Passos / entrada** | 1. Executar unicode start unit-01 como 202601004.<br>2. Listar os arquivos gerados em workspaces/202601004/unit-01/.<br>3. Consultar tabela assignments no PostgreSQL para 202601004. |
| **Resultado esperado** | Exit 0 com 'Unidade unit-01 iniciada (novo sorteio realizado):'; exatamente 2 linhas em assignments (state='pending', points=0.0, round=1); cada pasta contém apenas README.md e solution.py (nenhum test_eval.py). |
| **Resultado obtido** | [09/12/2026 16:39:00 BRT] exit=0; 2 questões sorteadas (['fatorial', 'inverter-string']); workspace contém apenas ['fatorial\\README.md', 'fatorial\\solution.py', 'inverter-string\\README.md', 'inverter-string\\solution.py'] (sem test_eval.py). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-011.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-011.png) \| [Log (CT-011.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-011.log) |

### CT-012 — Repetir unicode start na mesma unidade mantém exatamente as mesmas questões (idempotência)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-012` |
| **Requisito** | RF02, RN04, PM02 |
| **Título** | Repetir unicode start na mesma unidade mantém exatamente as mesmas questões (idempotência) |
| **Técnica** | Partição de equivalência (requisição repetida na mesma sessão) |
| **Pré-condições** | Aluna 202601004 já executou unicode start unit-01 (2 questões atribuídas). |
| **Passos / entrada** | 1. Executar novamente unicode start unit-01 como 202601004.<br>2. Comparar os slugs retornados e os registros na tabela assignments. |
| **Resultado esperado** | Exit 0 com 'Unidade unit-01 (sorteio ativo recuperado):'; mesmos 2 slugs e mesmos IDs em assignments, sem criar novos registros. |
| **Resultado obtido** | [09/12/2026 16:39:01 BRT] exit=0; sorteio recuperado sem novos registros (IDs=[7, 8]). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-012.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-012.png) \| [Log (CT-012.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-012.log) |

### CT-013 — Idempotência do sorteio após logout e nova sessão SSH

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-013` |
| **Requisito** | RF02, RN04, PM02 |
| **Título** | Idempotência do sorteio após logout e nova sessão SSH |
| **Técnica** | Transição de estados (sessão 1 -> logout -> sessão 2 -> resgate de sorteio) |
| **Pré-condições** | Aluna 202601004 com sorteio ativo em unit-01. |
| **Passos / entrada** | 1. Encerrar a sessão atual da aluna 202601004 e abrir uma nova sessão.<br>2. Executar unicode start unit-01 e unicode status na nova sessão. |
| **Resultado esperado** | Exit 0 recuperando exatamente as mesmas 2 questões da sessão anterior, sem alterar assignments nem sobrescrever edições em solution.py. |
| **Resultado obtido** | [09/12/2026 16:39:02 BRT] exit=0; nova sessão recuperou os mesmos slugs ['fatorial', 'inverter-string']. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-013.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-013.png) \| [Log (CT-013.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-013.log) |

### CT-014 — Consulta unicode status sem sorteio, com sorteio ativo e com unidade inexistente

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-014` |
| **Requisito** | RF03, PM03 |
| **Título** | Consulta unicode status sem sorteio, com sorteio ativo e com unidade inexistente |
| **Técnica** | Partição de equivalência (sem sorteio, unidade válida e unidade inexistente) |
| **Pré-condições** | Banco restaurado com seed.py; 202601004 sem sorteio; 202601001 com sorteio em unit-01. |
| **Passos / entrada** | 1. Executar unicode status como 202601004 (sem sorteio).<br>2. Executar unicode status --unidade unit-01 como 202601001.<br>3. Executar unicode status --unidade unit-99 como 202601001. |
| **Resultado esperado** | Para 202601004: exit 0 com 'Nenhuma questão sorteada até o momento...'; para 202601001 em unit-01: exit 0 com tabela de questões/estado/tentativas/pontos; para unit-99: exit 1 com erro de unidade não encontrada. |
| **Resultado obtido** | [09/12/2026 16:38:59 BRT] Sem sorteio: exit=0 ('Nenhuma questão sorteada'); unit-01: exit=0; unit-99 inexistente: exit=1. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-014.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-014.png) \| [Log (CT-014.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-014.log) |

### CT-015 — Execução de testes locais públicos via unicode test não consome tentativas oficiais

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-015` |
| **Requisito** | RF03, PM03 |
| **Título** | Execução de testes locais públicos via unicode test não consome tentativas oficiais |
| **Técnica** | Partição de equivalência (teste local público vs. tentativa oficial) |
| **Pré-condições** | Aluna 202601004 com unit-01 sorteada (0/3 tentativas); solution.py inicial com template. |
| **Passos / entrada** | 1. Executar unicode test <slug_1> com o template inicial (deve falhar nos exemplos públicos).<br>2. Executar unicode status --unidade unit-01.<br>3. Implementar a solução correta em solution.py e executar unicode test <slug_1> novamente.<br>4. Executar unicode status --unidade unit-01. |
| **Resultado esperado** | 1º unicode test retorna exit 1 informando que não consome tentativa; 2º unicode test retorna exit 0; em ambos os momentos unicode status mantém 0/3 tentativas usadas (3 restantes). |
| **Resultado obtido** | [09/12/2026 16:39:05 BRT] Template: exit=1; solução correta: exit=0; tentativas gravadas em attempts=0 (0/3 preservadas). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-015.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-015.png) \| [Log (CT-015.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-015.log) |

### CT-016 — Verificação do comando unicode view citado na especificação RF03

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-016` |
| **Requisito** | RF03 |
| **Título** | Verificação do comando unicode view citado na especificação RF03 |
| **Técnica** | Partição de equivalência (aderência de interface CLI à especificação RF03) |
| **Pré-condições** | Sessão ativa do aluno 202601001. |
| **Passos / entrada** | 1. Executar unicode --help e unicode view soma-dois-numeros. |
| **Resultado esperado** | Conforme RF03, o aluno deveria conseguir consultar enunciados via 'unicode view'; se o comando não existir na CLI, registrar divergência entre especificação e implementação. |
| **Resultado obtido** | [09/12/2026 16:39:07 BRT] Comando 'unicode view' não existe na CLI (exit=2, 'No such command view'). CLI oferece apenas start, status, submit e test. (DEF-003) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-016.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-016.png) \| [Log (CT-016.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-016.log) |

### CT-017 — Confirmação de janela de avaliação nula (opens_at/closes_at) sem bloqueio por horário

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-017` |
| **Requisito** | RN15, D06 |
| **Título** | Confirmação de janela de avaliação nula (opens_at/closes_at) sem bloqueio por horário |
| **Técnica** | Partição de equivalência (risco aceito D06 — janela operacional) |
| **Pré-condições** | Banco restaurado com seed.py. |
| **Passos / entrada** | 1. Consultar SELECT code, opens_at, closes_at FROM units WHERE code = 'unit-01'.<br>2. Executar unicode start unit-01 como 202601004 em qualquer horário. |
| **Resultado esperado** | Colunas opens_at e closes_at retornam NULL no PostgreSQL e o sorteio/submissão é aceito normalmente (comportamento confirmado conforme RN15/D06, registrado como risco aceito). |
| **Resultado obtido** | [09/12/2026 16:39:07 BRT] unit-01 confirmada com opens_at=None e closes_at=None; sorteio/submissão aceitos sem recusa por horário (risco aceito conforme RN15/D06). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-017.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-017.png) \| [Log (CT-017.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-017.log) |

## Bloco 3 · Submissões, Tentativas e Transição de Estados

### CT-018 — Submissão com arquivo solution.py vazio é recusada sem consumir tentativa

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-018` |
| **Requisito** | RF04, RN05, PM04 |
| **Título** | Submissão com arquivo solution.py vazio é recusada sem consumir tentativa |
| **Técnica** | Análise de valor limite (0 caracteres úteis em solution.py) |
| **Pré-condições** | Aluna 202601004 com questão sorteada em estado pending (0/3 tentativas). |
| **Passos / entrada** | 1. Gravar apenas espaços/quebra de linha em solution.py.<br>2. Executar unicode submit <slug>.<br>3. Consultar unicode status e COUNT(*) em attempts no PostgreSQL. |
| **Resultado esperado** | Exit 1 com 'Erro: o arquivo solution.py está vazio.'; 0 registros inseridos em attempts e 3 tentativas restantes preservadas. |
| **Resultado obtido** | [09/12/2026 16:41:25 BRT] exit=1; 'solution.py está vazio'; attempts=0 (0/3 preservadas). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-018.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-018.png) \| [Log (CT-018.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-018.log) |

### CT-019 — Submissão com aprovação parcial nos testes ocultos recebe nota 0,0 (tudo ou nada)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-019` |
| **Requisito** | RF04, RF05, RN06, RN12, PM04 |
| **Título** | Submissão com aprovação parcial nos testes ocultos recebe nota 0,0 (tudo ou nada) |
| **Técnica** | Análise de valor limite (aprovação parcial < 100% dos testes = 0,0 ponto) |
| **Pré-condições** | Aluna 202601004 com questão ativa (pending, 0/3 tentativas); sandbox Docker ativa. |
| **Passos / entrada** | 1. Escrever solução parcialmente correta (passa em parte dos casos, falha em pelo menos 1 teste oculto).<br>2. Executar unicode submit <slug>.<br>3. Verificar feedback na CLI e tabelas attempts/assignments no PostgreSQL. |
| **Resultado esperado** | Exit 1; saída exibe 'resultado: REPROVADA', 'tentativas restantes: 2', 'estado da questão: pendente', 'pontos na questão: 0.0', sem vazar código de test_eval.py; banco registra status='failed' e points=0.0. |
| **Resultado obtido** | [09/12/2026 16:41:28 BRT] exit=1; REPROVADA (0/3 testes); state=pending, points=0.0; sem vazamento de test_eval.py. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-019.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-019.png) \| [Log (CT-019.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-019.log) |

### CT-020 — Submissão com 100% dos testes aprovados muda estado para passed e atribui 0,5 ponto

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-020` |
| **Requisito** | RF04, RF05, RN06, RN07, PM04 |
| **Título** | Submissão com 100% dos testes aprovados muda estado para passed e atribui 0,5 ponto |
| **Técnica** | Transição de estados (pending -> passed) |
| **Pré-condições** | Aluna 202601004 com questão em estado pending (1/3 tentativas usadas após CT-019). |
| **Passos / entrada** | 1. Escrever solução 100% correta em solution.py.<br>2. Executar unicode submit <slug>.<br>3. Verificar saída da CLI, assignments e view grades_by_unit no PostgreSQL. |
| **Resultado esperado** | Exit 0; saída exibe 'resultado: APROVADA', 'estado da questão: aprovada', 'pontos na questão: 0.5', 'tentativas restantes: 0'; banco registra state='passed', points=0.5. |
| **Resultado obtido** | [09/12/2026 16:41:31 BRT] exit=0; APROVADA; state=passed, points=0.5; grades_by_unit=[{'registration': '202601004', 'email': 'camila.rocha@aluno.dev', 'unit': 'unit-01', 'points': Decimal('0.5')}]. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-020.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-020.png) \| [Log (CT-020.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-020.log) |

### CT-021 — Transição proibida: nova submissão em questão já aprovada (passed) é recusada

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-021` |
| **Requisito** | RF05, RN07 |
| **Título** | Transição proibida: nova submissão em questão já aprovada (passed) é recusada |
| **Técnica** | Transição de estados (transição proibida: passed -> submit) |
| **Pré-condições** | Questão da aluna 202601004 em estado final passed (do CT-020). |
| **Passos / entrada** | 1. Executar novamente unicode submit <slug> na mesma questão já aprovada.<br>2. Verificar COUNT(*) em attempts para esse assignment. |
| **Resultado esperado** | Exit 1 com mensagem indicando que a questão já foi aprovada; nenhuma nova tentativa gravada; estado permanece passed e nota permanece 0.5. |
| **Resultado obtido** | [09/12/2026 16:41:32 BRT] exit=1; nova submissão recusada em estado passed; attempts preservado em 2. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-021.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-021.png) \| [Log (CT-021.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-021.log) |

### CT-022 — Ciclo completo de 3 falhas consecutivas leva a questão ao estado exhausted com nota 0,0

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-022` |
| **Requisito** | RF05, RN05, RN07 |
| **Título** | Ciclo completo de 3 falhas consecutivas leva a questão ao estado exhausted com nota 0,0 |
| **Técnica** | Análise de valor limite (1ª, 2ª e 3ª tentativas aceitas; transição pending -> exhausted) |
| **Pré-condições** | Aluna 202601004 com a 2ª questão sorteada em estado pending (0/3 tentativas). |
| **Passos / entrada** | 1. Escrever solução incorreta em solution.py da 2ª questão.<br>2. Executar unicode submit <slug_2> 3 vezes consecutivas.<br>3. Consultar unicode status e tabela assignments/attempts no PostgreSQL. |
| **Resultado esperado** | 1ª tentativa: restantes=2, pending; 2ª tentativa: restantes=1, pending; 3ª tentativa: restantes=0, estado muda para exhausted (esgotada), pontos=0.0; 3 linhas gravadas em attempts. |
| **Resultado obtido** | [09/12/2026 16:41:40 BRT] Após 3 falhas: state=exhausted, points=0.0, attempts=3. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-022.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-022.png) \| [Log (CT-022.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-022.log) |

### CT-023 — Transição proibida: 4ª tentativa em questão esgotada (exhausted) é recusada

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-023` |
| **Requisito** | RF05, RN05, RN07 |
| **Título** | Transição proibida: 4ª tentativa em questão esgotada (exhausted) é recusada |
| **Técnica** | Análise de valor limite (4ª tentativa — um passo acima do máximo 3) + Transição de estados (exhausted -> submit) |
| **Pré-condições** | 2ª questão da aluna 202601004 em estado final exhausted (3/3 tentativas gastas). |
| **Passos / entrada** | 1. Substituir solution.py pela solução correta e executar unicode submit <slug_2> (4ª tentativa).<br>2. Consultar COUNT(*) em attempts e estado em assignments. |
| **Resultado esperado** | Exit 1 com mensagem de limite de 3 tentativas esgotado; continua com 3 linhas em attempts, estado exhausted e nota 0.0. |
| **Resultado obtido** | [09/12/2026 16:41:41 BRT] exit=1; 4ª tentativa recusada em estado exhausted; attempts=3. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-023.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-023.png) \| [Log (CT-023.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-023.log) |

### CT-024 — Submissão para questão não sorteada para o aluno é recusada

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-024` |
| **Requisito** | RF04, PM02, PM04 |
| **Título** | Submissão para questão não sorteada para o aluno é recusada |
| **Técnica** | Partição de equivalência (slug válido do catálogo fora do sorteio do aluno) |
| **Pré-condições** | Aluna 202601004 com 2 questões sorteadas dentre as 5 de unit-01. |
| **Passos / entrada** | 1. Identificar uma das 3 questões de unit-01 NÃO sorteadas para 202601004.<br>2. Executar unicode submit <slug_nao_sorteado> --arquivo <arquivo_valido>. |
| **Resultado esperado** | Exit 1 informando que a questão não faz parte de nenhum sorteio ativo do aluno; nenhuma tentativa gravada. |
| **Resultado obtido** | [09/12/2026 16:41:42 BRT] exit=1; submissão para 'maior-de-tres' (não sorteada) recusada. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-024.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-024.png) \| [Log (CT-024.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-024.log) |

### CT-025 — Transição proibida: submissão em questão substituída (replaced) após reset administrativo

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-025` |
| **Requisito** | RF07, RN09 |
| **Título** | Transição proibida: submissão em questão substituída (replaced) após reset administrativo |
| **Técnica** | Transição de estados (transição proibida: replaced -> submit) |
| **Pré-condições** | Banco restaurado com seed.py; Rodrigo Souza (202601003) tem sorteio ativo em unit-01; professor executa unicode-admin reset 202601003 --unidade unit-01. |
| **Passos / entrada** | 1. Executar unicode-admin reset 202601003 --unidade unit-01 (movendo questões antigas para replaced e sorteando novas inéditas).<br>2. Tentar submeter via unicode submit <slug_antigo_replaced> --arquivo <arquivo_valido> como 202601003. |
| **Resultado esperado** | Exit 1 recusando a submissão na questão substituída; estado da atribuição antiga permanece replaced com histórico preservado. |
| **Resultado obtido** | [09/12/2026 16:41:44 BRT] Reset exit=0; tentativa de submeter questão substituída 'fatorial' recusada (exit=1). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-025.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-025.png) \| [Log (CT-025.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-025.log) |

### CT-026 — Submissão com erro de sintaxe Python resulta em status error e consome 1 tentativa

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-026` |
| **Requisito** | RF04, RN05, RN11 |
| **Título** | Submissão com erro de sintaxe Python resulta em status error e consome 1 tentativa |
| **Técnica** | Partição de equivalência (código sintaticamente inválido) |
| **Pré-condições** | Banco restaurado com seed.py; aluna 202601004 com questão sorteada em pending (0/3). |
| **Passos / entrada** | 1. Escrever código Python com erro de sintaxe ('def broken(:
  pass') em solution.py.<br>2. Executar unicode submit <slug>.<br>3. Verificar saída e tabela attempts no PostgreSQL. |
| **Resultado esperado** | Exit 1; resultado ERRO, pontos 0.0, tentativas restantes 2; tabela attempts registra status='error'. |
| **Resultado obtido** | [09/12/2026 16:41:49 BRT] exit=1; erro de sintaxe registrado como status='error' consumindo tentativa 1/3. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-026.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-026.png) \| [Log (CT-026.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-026.log) |

### CT-027 — Recuperação atômica de tentativa órfã em estado running ao reiniciar o daemon

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-027` |
| **Requisito** | RN08, RNF04 |
| **Título** | Recuperação atômica de tentativa órfã em estado running ao reiniciar o daemon |
| **Técnica** | Transição de estados (falha/queda durante processamento: running -> error sem estado inconsistente) |
| **Pré-condições** | Banco restaurado com seed.py; aluna Beatriz Mendes (202601002) com 2 tentativas falhas na 1ª questão. |
| **Passos / entrada** | 1. Inserir via serviço/banco uma 3ª tentativa simulando queda abrupta (status='running', finished_at=NULL).<br>2. Reiniciar/acionar rotina de inicialização do unicode-daemon (recover_stale_attempts).<br>3. Consultar unicode status como 202601002 e auditar attempts e assignments no PostgreSQL. |
| **Resultado esperado** | Daemon recupera automaticamente a tentativa órfã marcando attempts.status='error' com finished_at preenchido e encerra o assignment como exhausted (nota 0.0), sem deixar registros presos em running. |
| **Resultado obtido** | [09/12/2026 16:41:51 BRT] initialize_daemon_state recuperou 1 tentativa órfã: tentativa #3 mudou de running -> error (finished_at preenchido) e assignment mudou para state='exhausted', points=0.0. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-027.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-027.png) \| [Log (CT-027.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-027.log) |

## Bloco 4 · Sandbox, Isolamento e Segurança

### CT-028 — Valor limite de timeout da sandbox: 9 s (um passo abaixo do limite de 10 s da spec)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-028` |
| **Requisito** | RN11, RNF03, D03 |
| **Título** | Valor limite de timeout da sandbox: 9 s (um passo abaixo do limite de 10 s da spec) |
| **Técnica** | Análise de valor limite (9 s < limite 10 s de RNF03/D03) |
| **Pré-condições** | Banco restaurado com seed.py; configuração padrão entregue no repositório (sem alterar config.py); questão soma-dois-numeros ativa. |
| **Passos / entrada** | 1. Escrever solução correta com time.sleep(9) antes do retorno em solution.py.<br>2. Executar unicode submit com o ambiente padrão.<br>3. Verificar resultado retornado e status em attempts. |
| **Resultado esperado** | Pela especificação (RNF03/D03: timeout de até 10 s), a execução de 9 s deve concluir normalmente e ser avaliada (passed). Caso estoure timeout em 5 s (config.py), registrar como Falhou (defeito de requisito). |
| **Resultado obtido** | [09/12/2026 16:42:00 BRT] exit=1; time.sleep(9) foi encerrado por TimeoutError (status='error') porque config.py define sandbox_timeout_seconds=5 (e cpus=0.5) em divergência com RNF03/D03 (10s / 1 vCPU). (DEF-001) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-028.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-028.png) \| [Log (CT-028.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-028.log) |

### CT-029 — Valor limite de timeout da sandbox: 10 s (exatamente na fronteira de RNF03/D03)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-029` |
| **Requisito** | RN11, RNF03, D03 |
| **Título** | Valor limite de timeout da sandbox: 10 s (exatamente na fronteira de RNF03/D03) |
| **Técnica** | Análise de valor limite (10 s — fronteira exata) |
| **Pré-condições** | Banco restaurado com seed.py; questão ativa; sandbox Docker disponível. |
| **Passos / entrada** | 1. Escrever solução com time.sleep(10) em solution.py.<br>2. Executar unicode submit e verificar encerramento limpo e destruição do container sandbox (docker ps -a). |
| **Resultado esperado** | Encerramento controlado na fronteira de 10 s sem travar o host e sem containers órfãos remanescentes em docker ps -a. |
| **Resultado obtido** | [09/12/2026 16:42:07 BRT] exit=1; encerramento limpo sem travar host; containers órfãos sandbox='nenhum'. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-029.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-029.png) \| [Log (CT-029.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-029.log) |

### CT-030 — Valor limite de timeout da sandbox: 11 s (um passo acima do limite) encerra com TimeoutError

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-030` |
| **Requisito** | RN11, RNF03, D03 |
| **Título** | Valor limite de timeout da sandbox: 11 s (um passo acima do limite) encerra com TimeoutError |
| **Técnica** | Análise de valor limite (11 s > limite 10 s) |
| **Pré-condições** | Banco restaurado com seed.py; questão ativa (0/3 tentativas). |
| **Passos / entrada** | 1. Escrever solução com time.sleep(11) em solution.py.<br>2. Executar unicode submit.<br>3. Conferir status na tabela attempts e ausência de container ativo em docker ps. |
| **Resultado esperado** | Exit 1; saída exibe resultado ERRO, categoria TimeoutError, pontos 0.0, 1 tentativa consumida; sandbox destruída após execução. |
| **Resultado obtido** | [09/12/2026 16:42:14 BRT] exit=1; TimeoutError confirmado (status='error'), nota 0.0, 1 tentativa consumida, 0 containers órfãos. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-030.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-030.png) \| [Log (CT-030.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-030.log) |

### CT-031 — Valor limite de memória da sandbox: ~180 MB aceito vs. ~300 MB morto por OOM (limite 256 MB)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-031` |
| **Requisito** | RN11, RNF03 |
| **Título** | Valor limite de memória da sandbox: ~180 MB aceito vs. ~300 MB morto por OOM (limite 256 MB) |
| **Técnica** | Análise de valor limite (abaixo de 256 MB aceito vs. acima de 256 MB OOM) |
| **Pré-condições** | Banco restaurado com seed.py; UNICODE_SANDBOX_MEMORY_MB=256. |
| **Passos / entrada** | 1. Submeter solução válida que aloca bytearray(150 * 1024 * 1024) (~150 MB, abaixo de 256 MB).<br>2. Em outra questão pendente, submeter código que aloca bytearray(300 * 1024 * 1024) (~300 MB, acima de 256 MB). |
| **Resultado esperado** | Alocação abaixo de 256 MB executa e é avaliada normalmente (passed); alocação de 300 MB é encerrada por OOM (status='error', MemoryError, nota 0.0, consome 1 tentativa). |
| **Resultado obtido** | [09/12/2026 16:42:22 BRT] 150 MB: exit=0 (APROVADA); 300 MB (>256 MB): exit=1 (ERRO / MemoryError por OOM). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-031.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-031.png) \| [Log (CT-031.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-031.log) |

### CT-032 — Três estouros consecutivos de sandbox esgotam a questão com nota 0,0

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-032` |
| **Requisito** | RN11, RNF03 |
| **Título** | Três estouros consecutivos de sandbox esgotam a questão com nota 0,0 |
| **Técnica** | Transição de estados (3x error na sandbox -> exhausted) |
| **Pré-condições** | Banco restaurado com seed.py; questão ativa com 0/3 tentativas. |
| **Passos / entrada** | 1. Submeter 3 vezes consecutivas código com loop infinito ('while True: pass').<br>2. Consultar unicode status e tabela assignments/attempts. |
| **Resultado esperado** | Todas as 3 submissões gravam status='error'; na 3ª falha, o estado do assignment muda para exhausted com nota 0.0 e 0 tentativas restantes. |
| **Resultado obtido** | [09/12/2026 16:42:43 BRT] 3 timeouts registrados como status='error'; assignment finalizado como state='exhausted', points=0.0. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-032.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-032.png) \| [Log (CT-032.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-032.log) |

### CT-033 — Isolamento de rede (--network none) e filesystem somente leitura na sandbox

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-033` |
| **Requisito** | RNF01, RNF02, RNF03 |
| **Título** | Isolamento de rede (--network none) e filesystem somente leitura na sandbox |
| **Técnica** | Partição de equivalência (operações proibidas de rede e escrita) |
| **Pré-condições** | Banco restaurado com seed.py; questão ativa. |
| **Passos / entrada** | 1. Submeter código que tenta abrir conexão TCP para 8.8.8.8:53 e gravar arquivo /workspace/hack.py.<br>2. Verificar resultado da execução na sandbox. |
| **Resultado esperado** | Conexão de rede recusada (Network is unreachable) e escrita em /workspace bloqueada (Read-only file system / PermissionError); container não altera host nem vaza rede. |
| **Resultado obtido** | [09/12/2026 16:47:59 BRT] exit=0; rede e escrita em filesystem bloqueadas: {'net': 'BLOCKED: [Errno 101] Network is unreachable', 'fs': "BLOCKED: [Errno 30] Read-only file system: '/hack.txt'"}. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-033.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-033.png) \| [Log (CT-033.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-033.log) |

### CT-034 — Segregação de privilégios: usuário não-root, sem credenciais DB e sem vazamento de test_eval.py

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-034` |
| **Requisito** | RN12, RNF02, PM10 |
| **Título** | Segregação de privilégios: usuário não-root, sem credenciais DB e sem vazamento de test_eval.py |
| **Técnica** | Partição de equivalência (inspeção de privilégios, ambiente e sanitização de feedback) |
| **Pré-condições** | Imagem unicode-sandbox disponível; questão ativa submetida com erro proposital. |
| **Passos / entrada** | 1. Executar 'id -u' e 'env' dentro do container unicode-sandbox (simulando execução do aluno).<br>2. Verificar build/execução de unicode-aluno-shell (docker/aluno-shell/Dockerfile).<br>3. Confirmar que a saída de unicode submit reprovado não contém o código-fonte de test_eval.py nem UNICODE_DATABASE_URL. |
| **Resultado esperado** | Sandbox executa como usuário não-root sem UNICODE_DATABASE_URL no ambiente e sem vazar test_eval.py no feedback. (Também valida o build da imagem unicode-aluno-shell). |
| **Resultado obtido** | [09/12/2026 16:42:52 BRT] Sandbox roda como uid=1000 sem UNICODE_DATABASE_URL (OK), PORÉM o build de docker/aluno-shell/Dockerfile falhou (exit=1) com 'OSError: Readme file does not exist: README.md' (Dockerfile não copia README.md exigido pelo pyproject.toml). (DEF-005) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-034.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-034.png) \| [Log (CT-034.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-034.log) |

### CT-035 — Padronização do interpretador Python 3.12 na sandbox de avaliação

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-035` |
| **Requisito** | RNF06 |
| **Título** | Padronização do interpretador Python 3.12 na sandbox de avaliação |
| **Técnica** | Partição de equivalência (ambiente de execução padronizado) |
| **Pré-condições** | Imagem unicode-sandbox:latest construída. |
| **Passos / entrada** | 1. Executar 'docker run --rm --entrypoint python unicode-sandbox:latest --version'. |
| **Resultado esperado** | Retorna exatamente Python 3.12.x (exit 0). |
| **Resultado obtido** | [09/12/2026 16:42:53 BRT] exit=0; versão confirmada: Python 3.12.16. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-035.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-035.png) \| [Log (CT-035.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-035.log) |

## Bloco 5 · CLI Administrativa (CSV, Sync, Reset e Exportação)

### CT-036 — Importação CSV válida cria alunos preservando zeros à esquerda e registra audit_log

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-036` |
| **Requisito** | RF06, RN10, RN14, PM06 |
| **Título** | Importação CSV válida cria alunos preservando zeros à esquerda e registra audit_log |
| **Técnica** | Tabela de decisão (Regra 2: campos válidos, matrícula nova, sem colisão) |
| **Pré-condições** | Banco restaurado com seed.py; CSV UTF-8 com aluno 'novo.zero@aluno.dev,00555,Aluno Zero,TURMA-C'. |
| **Passos / entrada** | 1. Executar unicode-admin import-alunos <csv_valido>.<br>2. Executar unicode-admin list-alunos --turma TURMA-C.<br>3. Consultar audit_log para action='import_csv'. |
| **Resultado esperado** | Exit 0 com criados=1, rejeitados=0; list-alunos exibe matrícula '00555' preservando zeros à esquerda; audit_log registra import_csv para actor='admin'. |
| **Resultado obtido** | [09/12/2026 16:42:56 BRT] import exit=0; matrícula '00555' listada com zeros à esquerda; audit_log=[{'actor': 'admin', 'action': 'import_csv'}]. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-036.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-036.png) \| [Log (CT-036.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-036.log) |

### CT-037 — Importação CSV com linha inválida rejeita só a linha (savepoint) sem abortar o restante

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-037` |
| **Requisito** | RF06, RN10 |
| **Título** | Importação CSV com linha inválida rejeita só a linha (savepoint) sem abortar o restante |
| **Técnica** | Tabela de decisão (Regra 1: campos obrigatórios inválidos + linha válida no mesmo arquivo) |
| **Pré-condições** | Banco restaurado com seed.py; CSV com 1 linha válida (00777) e 1 linha com e-mail inválido (00888). |
| **Passos / entrada** | 1. Executar unicode-admin import-alunos <csv_parcial>.<br>2. Executar unicode-admin list-alunos para confirmar persistência. |
| **Resultado esperado** | Exit 1; relatório exibe criados=1, rejeitados=1 indicando erro na linha do e-mail inválido; aluno 00777 está salvo no banco e 00888 não foi inserido. |
| **Resultado obtido** | [09/12/2026 16:42:57 BRT] exit=1; 00777 importado e 00888 rejeitado isoladamente via savepoint (DB=['00777']). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-037.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-037.png) \| [Log (CT-037.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-037.log) |

### CT-038 — Importação CSV executa upsert quando dados mudam e ignora sem erro quando idênticos

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-038` |
| **Requisito** | RF06, RN10 |
| **Título** | Importação CSV executa upsert quando dados mudam e ignora sem erro quando idênticos |
| **Técnica** | Tabela de decisão (Regra 3: upsert com mudança; Regra 4: idempotência sem mudança) |
| **Pré-condições** | Banco restaurado com seed.py; aluno 202601001 já existe como 'Lucas Silva' / TURMA-A. |
| **Passos / entrada** | 1. Importar CSV alterando nome de 202601001 para 'Lucas Silva Atualizado' (mantendo mesmo e-mail).<br>2. Importar exatamente o mesmo CSV novamente. |
| **Resultado esperado** | 1ª execução retorna exit 0 com atualizados=1; 2ª execução retorna exit 0 com inalterados=1, criados=0, atualizados=0. |
| **Resultado obtido** | [09/12/2026 16:42:59 BRT] 1ª importação (upsert): exit=0; 2ª importação (idempotente): exit=0. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-038.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-038.png) \| [Log (CT-038.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-038.log) |

### CT-039 — Importação CSV com colisão de e-mail (case-insensitive) rejeita só a linha conflitante

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-039` |
| **Requisito** | RF06, RN02, RN10 |
| **Título** | Importação CSV com colisão de e-mail (case-insensitive) rejeita só a linha conflitante |
| **Técnica** | Tabela de decisão (Regra 5: colisão de e-mail com outra matrícula existente) |
| **Pré-condições** | Banco restaurado com seed.py; lucas.silva@aluno.dev pertence a 202601001. |
| **Passos / entrada** | 1. Importar CSV com 2 linhas: matrícula 202699901 tentando usar 'LUCAS.SILVA@ALUNO.DEV' (colisão) e matrícula 202699902 com e-mail livre.<br>2. Conferir relatório e tabela students. |
| **Resultado esperado** | Exit 1; linha conflitante 202699901 rejeitada com mensagem de conflito de e-mail; linha válida 202699902 inserida normalmente. |
| **Resultado obtido** | [09/12/2026 16:43:00 BRT] exit=1; 202699901 rejeitada por colisão de e-mail e 202699902 inserida (DB=['202699902']). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-039.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-039.png) \| [Log (CT-039.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-039.log) |

### CT-040 — Importação CSV recusa arquivo vazio (0 bytes) e arquivo não-UTF-8 com exit 2

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-040` |
| **Requisito** | RF06, RN10 |
| **Título** | Importação CSV recusa arquivo vazio (0 bytes) e arquivo não-UTF-8 com exit 2 |
| **Técnica** | Análise de valor limite (0 bytes) + Partição de equivalência (codificação inválida) |
| **Pré-condições** | Arquivo vazio (0 bytes) e arquivo binário não-UTF-8 preparados em diretório temporário. |
| **Passos / entrada** | 1. Executar unicode-admin import-alunos <vazio.csv>.<br>2. Executar unicode-admin import-alunos <invalido_utf8.csv>. |
| **Resultado esperado** | Ambos retornam exit 2 com mensagens claras ('arquivo vazio' e 'não está codificado em UTF-8'); tabela students inalterada. |
| **Resultado obtido** | [09/12/2026 16:43:02 BRT] vazio.csv: exit=2; invalido_utf8.csv: exit=2. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-040.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-040.png) \| [Log (CT-040.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-040.log) |

### CT-041 — Sincronização de questões (sync-questoes) válida e recusa de diretório malformado

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-041` |
| **Requisito** | RN14 |
| **Título** | Sincronização de questões (sync-questoes) válida e recusa de diretório malformado |
| **Técnica** | Partição de equivalência (catálogo válido vs. pasta de unidade sem unit.yaml) |
| **Pré-condições** | Diretório questions/ válido e diretório temporário com subpasta unit-99/ sem unit.yaml. |
| **Passos / entrada** | 1. Executar unicode-admin sync-questoes --dir questions.<br>2. Executar unicode-admin sync-questoes --dir <dir_invalido>. |
| **Resultado esperado** | Catálogo válido retorna exit 0 e grava sync_questions em audit_log; diretório malformado aborta com exit 1 sem alterar o banco. |
| **Resultado obtido** | [09/12/2026 16:43:03 BRT] questions/ válido: exit=0; unit-99 sem unit.yaml: exit=1. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-041.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-041.png) \| [Log (CT-041.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-041.log) |

### CT-042 — Reset administrativo de unidade invalida sorteio, arquiva workspace, gera rodada 2 e preserva histórico

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-042` |
| **Requisito** | RF07, RN09, RN14, PM07 |
| **Título** | Reset administrativo de unidade invalida sorteio, arquiva workspace, gera rodada 2 e preserva histórico |
| **Técnica** | Transição de estados (exhausted/pending -> replaced + novo sorteio pending round=2) |
| **Pré-condições** | Banco restaurado com seed.py; Rodrigo Souza (202601003) possui 1 questão exhausted (3 tentativas) e 1 pending em unit-01. |
| **Passos / entrada** | 1. Executar unicode-admin reset 202601003 --unidade unit-01.<br>2. Verificar assignments (round 1 = replaced, round 2 = pending com questões inéditas), preservação das 3 linhas em attempts, pasta _archive/round-1 e registro reset_assignments em audit_log. |
| **Resultado esperado** | Exit 0; sorteio antigo passa para replaced mantendo todas as 3 tentativas em attempts; 2 novas questões inéditas criadas com round=2, state='pending'; audit_log registra reset_assignments. |
| **Resultado obtido** | [09/12/2026 16:43:05 BRT] exit=0; round 1 -> replaced preservando 3 tentativas em attempts; round 2 criado em pending com 2 questões inéditas; audit_log=[{'actor': 'admin', 'action': 'reset_assignments'}]. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-042.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-042.png) \| [Log (CT-042.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-042.log) |

### CT-043 — Isolamento do reset administrativo: resetar um aluno não afeta outros alunos da turma

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-043` |
| **Requisito** | RF07, RN09, D04 |
| **Título** | Isolamento do reset administrativo: resetar um aluno não afeta outros alunos da turma |
| **Técnica** | Partição de equivalência (isolamento por aluno e unidade — D04) |
| **Pré-condições** | Banco restaurado com seed.py; 202601001 (Lucas) e 202601003 (Rodrigo) com sorteios ativos em unit-01. |
| **Passos / entrada** | 1. Capturar snapshot dos assignments de 202601001 (Lucas).<br>2. Executar unicode-admin reset 202601003 --unidade unit-01.<br>3. Comparar assignments e nota de 202601001 antes e depois do reset de 202601003. |
| **Resultado esperado** | Exit 0; somente 202601003 tem sorteio resetado; assignments, tentativas e nota (0.5) de 202601001 permanecem 100% idênticos. |
| **Resultado obtido** | [09/12/2026 16:43:06 BRT] Reset de 202601003 não alterou nenhum registro, tentativa ou nota (0.5) de 202601001 (D04 confirmado). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-043.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-043.png) \| [Log (CT-043.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-043.log) |

### CT-044 — Reset administrativo para aluno sem sorteio ativo ou matrícula inexistente é recusado

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-044` |
| **Requisito** | RF07, RN09 |
| **Título** | Reset administrativo para aluno sem sorteio ativo ou matrícula inexistente é recusado |
| **Técnica** | Partição de equivalência (pré-condição ausente / aluno inexistente) |
| **Pré-condições** | Banco restaurado com seed.py; 202601004 (Camila) sem sorteio ativo; 9999999 inexistente. |
| **Passos / entrada** | 1. Executar unicode-admin reset 202601004 --unidade unit-01.<br>2. Executar unicode-admin reset 9999999 --unidade unit-01. |
| **Resultado esperado** | Ambos retornam exit 1 com mensagens claras informando ausência de sorteio ativo e aluno não encontrado. |
| **Resultado obtido** | [09/12/2026 16:43:07 BRT] Sem sorteio (202601004): exit=1; inexistente (9999999): exit=1. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-044.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-044.png) \| [Log (CT-044.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-044.log) |

### CT-045 — Exportação de notas CSV via CLI Admin (stdout, arquivo --output e unidade inexistente)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-045` |
| **Requisito** | PM09 |
| **Título** | Exportação de notas CSV via CLI Admin (stdout, arquivo --output e unidade inexistente) |
| **Técnica** | Partição de equivalência (unidade válida vs. unidade inexistente) |
| **Pré-condições** | Banco restaurado com seed.py. |
| **Passos / entrada** | 1. Executar unicode-admin export-notas unit-01.<br>2. Executar unicode-admin export-notas unit-01 --output <tmp>/notas.csv.<br>3. Executar unicode-admin export-notas unit-99. |
| **Resultado esperado** | unit-01 gera CSV com cabeçalho matricula,email,nome,turma,unidade,pontos (exit 0) em stdout e no arquivo; unit-99 retorna exit 1 ('Unidade não encontrada'). |
| **Resultado obtido** | [09/12/2026 16:43:10 BRT] stdout exit=0; --output gravado (315 bytes); unit-99 exit=1. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-045.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-045.png) \| [Log (CT-045.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-045.log) |

## Bloco 6 · Painel Web, API REST e Permissões

### CT-046 — Autenticação HTTP Basic da API recusa ausência de header, scheme Bearer e senha errada (401)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-046` |
| **Requisito** | RF08, PM08 |
| **Título** | Autenticação HTTP Basic da API recusa ausência de header, scheme Bearer e senha errada (401) |
| **Técnica** | Tabela de decisão (header ausente / Bearer / e-mail errado / senha errada) |
| **Pré-condições** | unicode-web rodando em http://127.0.0.1:8000. |
| **Passos / entrada** | 1. Enviar GET /api/auth/me sem header Authorization.<br>2. Enviar GET /api/auth/me com 'Authorization: Bearer abc'.<br>3. Enviar GET /api/auth/me com Basic Auth 'admin@unicode.local:senha-errada'. |
| **Resultado esperado** | Todas retornam HTTP 401 com {"detail": "Credenciais inválidas."} e sem header WWW-Authenticate. |
| **Resultado obtido** | [09/12/2026 16:49:28 BRT] Sem header=401, Bearer=401, senha errada=401; sem header WWW-Authenticate. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-046.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-046.png) \| [Log (CT-046.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-046.log) |

### CT-047 — Autenticação HTTP Basic aceita credencial do professor com e-mail em maiúsculas (200)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-047` |
| **Requisito** | RF08, PM08 |
| **Título** | Autenticação HTTP Basic aceita credencial do professor com e-mail em maiúsculas (200) |
| **Técnica** | Tabela de decisão (credenciais válidas case-insensitive) |
| **Pré-condições** | unicode-web rodando em http://127.0.0.1:8000 com admin@unicode.local / change-me-in-prod. |
| **Passos / entrada** | 1. Enviar GET /api/auth/me com Basic Auth 'ADMIN@UNICODE.LOCAL:change-me-in-prod'. |
| **Resultado esperado** | HTTP 200 OK com JSON {"email": "admin@unicode.local"}. |
| **Resultado obtido** | [09/12/2026 16:49:28 BRT] HTTP 200; payload={"email":"admin@unicode.local"}. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-047.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-047.png) \| [Log (CT-047.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-047.log) |

### CT-048 — Credenciais de aluno são recusadas em todos os endpoints do painel web (401)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-048` |
| **Requisito** | PM05, PM06, PM08, PM09 |
| **Título** | Credenciais de aluno são recusadas em todos os endpoints do painel web (401) |
| **Técnica** | Tabela de decisão (perfil Aluno x ações exclusivas do Professor na matriz PM05/PM06/PM08/PM09) |
| **Pré-condições** | Banco restaurado com seed.py; unicode-web ativo; aluno 202601001 cadastrado. |
| **Passos / entrada** | 1. Usando Basic Auth 'lucas.silva@aluno.dev:202601001', chamar GET /api/overview, GET /api/students/202601002, GET /api/export.csv?unit=unit-01 e POST /api/students. |
| **Resultado esperado** | Todas as 4 requisições retornam HTTP 401 Unauthorized, bloqueando acesso do aluno ao painel, notas de terceiros, exportação e cadastro. |
| **Resultado obtido** | [09/12/2026 16:49:29 BRT] Todas as 4 rotas retornaram HTTP 401 para credencial de aluno ([401, 401, 401, 401]). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-048.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-048.png) \| [Log (CT-048.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-048.log) |

### CT-049 — Login no Painel Web (Chrome): erro com senha inválida e acesso com credencial do professor

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-049` |
| **Requisito** | RF08, PM08 |
| **Título** | Login no Painel Web (Chrome): erro com senha inválida e acesso com credencial do professor |
| **Técnica** | Partição de equivalência (login web inválido e válido) |
| **Pré-condições** | unicode-web rodando em http://127.0.0.1:8000 com frontend React buildado; banco restaurado com seed.py. |
| **Passos / entrada** | 1. Abrir http://127.0.0.1:8000/login no Chrome.<br>2. Tentar entrar com senha incorreta e confirmar exibição de erro.<br>3. Entrar com admin@unicode.local e change-me-in-prod. |
| **Resultado esperado** | Credencial inválida exibe alerta de erro permanecendo em /login; credencial válida redireciona para o dashboard '/'. |
| **Resultado obtido** | [09/12/2026 16:54:49 BRT] Senha inválida manteve em /login exibindo mensagem de erro (print capturado); senha válida redirecionou para 'http://127.0.0.1:8000/'. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-049.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-049.png) \| [Log (CT-049.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-049.log) |

### CT-050 — Dashboard do Painel Web (Chrome) exibe estatísticas da turma e unidades do seed

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-050` |
| **Requisito** | RF08, PM08 |
| **Título** | Dashboard do Painel Web (Chrome) exibe estatísticas da turma e unidades do seed |
| **Técnica** | Partição de equivalência (visualização gerencial de métricas) |
| **Pré-condições** | Professor autenticado no Painel Web em http://127.0.0.1:8000/ após seed.py. |
| **Passos / entrada** | 1. Visualizar os cards de resumo (total de alunos = 4, questões ativas = 5, taxa de aprovação = 50%) e a lista de unidades (unit-01).<br>2. Capturar screenshot da tela completa. |
| **Resultado esperado** | Dashboard renderiza corretamente os números consistentes com GET /api/overview e o banco PostgreSQL. |
| **Resultado obtido** | [09/12/2026 16:54:50 BRT] Dashboard '/' renderizado no Chrome com métricas do seed (4 alunos, unit-01 e taxa de aprovação). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-050.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-050.png) \| [Log (CT-050.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-050.log) |

### CT-051 — Lista de alunos no Painel Web (Chrome) filtra por turma (TURMA-A) e unidade (unit-01)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-051` |
| **Requisito** | RF08, PM05 |
| **Título** | Lista de alunos no Painel Web (Chrome) filtra por turma (TURMA-A) e unidade (unit-01) |
| **Técnica** | Partição de equivalência (filtros de consulta gerencial) |
| **Pré-condições** | Professor autenticado no Painel Web; banco restaurado com seed.py. |
| **Passos / entrada** | 1. Navegar até /alunos no Chrome.<br>2. Aplicar filtro para TURMA-A e verificar que exibe Lucas, Beatriz e Rodrigo (excluindo Camila da TURMA-B).<br>3. Capturar screenshot da tabela filtrada. |
| **Resultado esperado** | Tabela exibe exatamente os 3 alunos da TURMA-A com suas respectivas pontuações (0.5, 0.0, 0.0). |
| **Resultado obtido** | [09/12/2026 16:54:52 BRT] Filtro aplicado (select[0]=TURMA-A): exibiu Lucas Silva, Beatriz Mendes e Rodrigo Souza; Camila Rocha (TURMA-B) ocultada=True. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-051.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-051.png) \| [Log (CT-051.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-051.log) |

### CT-052 — Detalhe do aluno no Painel Web (Chrome) exibe código submetido sem expor test_eval.py

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-052` |
| **Requisito** | RF08, PM05, PM10, D02 |
| **Título** | Detalhe do aluno no Painel Web (Chrome) exibe código submetido sem expor test_eval.py |
| **Técnica** | Partição de equivalência (inspeção docente de tentativas — D02) |
| **Pré-condições** | Professor autenticado no Painel Web; aluno 202601001 possui 1 tentativa aprovada no seed. |
| **Passos / entrada** | 1. Abrir /alunos/202601001 no Chrome.<br>2. Abrir a visualização do código submetido na tentativa aprovada.<br>3. Confirmar ausência de botão de execução de testes no painel e ausência do arquivo test_eval.py. |
| **Resultado esperado** | Painel exibe o código submetido pelo aluno e o status de aprovação, sem oferecer execução de testes pelo painel e sem expor test_eval.py. |
| **Resultado obtido** | [09/12/2026 16:54:55 BRT] Página /alunos/202601001 renderizada (modal de código aberto=True); sem botão de executar testes e sem vazamento de test_eval.py. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-052.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-052.png) \| [Log (CT-052.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-052.log) |

### CT-053 — Exportação de notas CSV pela API (/api/export.csv): sucesso (200), inexistente (404) e sem parâmetro (422)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-053` |
| **Requisito** | RF08, PM09 |
| **Título** | Exportação de notas CSV pela API (/api/export.csv): sucesso (200), inexistente (404) e sem parâmetro (422) |
| **Técnica** | Partição de equivalência (unidade válida, inexistente e parâmetro obrigatório ausente) |
| **Pré-condições** | unicode-web ativo; Basic Auth do professor válido. |
| **Passos / entrada** | 1. Chamar GET /api/export.csv?unit=unit-01.<br>2. Chamar GET /api/export.csv?unit=unit-99.<br>3. Chamar GET /api/export.csv (sem query param unit). |
| **Resultado esperado** | unit-01 retorna HTTP 200 text/csv com attachment notas-unit-01.csv e notas corretas; unit-99 retorna HTTP 404; sem unit retorna HTTP 422. |
| **Resultado obtido** | [09/12/2026 16:49:29 BRT] unit-01=HTTP 200 (text/csv), unit-99=HTTP 404, sem parâmetro=HTTP 422. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-053.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-053.png) \| [Log (CT-053.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-053.log) |

### CT-054 — CRUD de alunos via API: criar (201), conflito de e-mail/matrícula (409), e-mail inválido (400) e atualizar (200/404)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-054` |
| **Requisito** | RF06, RF08, RN02, PM06 |
| **Título** | CRUD de alunos via API: criar (201), conflito de e-mail/matrícula (409), e-mail inválido (400) e atualizar (200/404) |
| **Técnica** | Partição de equivalência (operações válidas e inválidas de cadastro REST) |
| **Pré-condições** | Banco restaurado com seed.py; unicode-web ativo; Basic Auth do professor válido. |
| **Passos / entrada** | 1. POST /api/students com aluno novo (202688001 / api.novo@aluno.dev) -> verificar 201.<br>2. POST /api/students repetindo e-mail em maiúsculas 'API.NOVO@ALUNO.DEV' -> verificar 409.<br>3. POST /api/students com e-mail malformado 'sem-arroba' -> verificar 400.<br>4. PUT /api/students/202688001 alterando nome -> verificar 200; PUT /api/students/999999 -> verificar 404. |
| **Resultado esperado** | Status HTTP exatos: 201 na criação, 409 no conflito case-insensitive, 400 no e-mail inválido, 200 na atualização e 404 para matrícula inexistente. |
| **Resultado obtido** | [09/12/2026 16:49:30 BRT] Status obtidos: POST=201, conflito=409, e-mail inválido=400, PUT=200, PUT 404=404. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-054.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-054.png) \| [Log (CT-054.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-054.log) |

### CT-055 — Exclusão de aluno via API (DELETE /api/students/{registration}) contra PostgreSQL real

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-055` |
| **Requisito** | RF08, PM06 |
| **Título** | Exclusão de aluno via API (DELETE /api/students/{registration}) contra PostgreSQL real |
| **Técnica** | Partição de equivalência (exclusão cadastral integrada ao banco real) |
| **Pré-condições** | Aluno 202688001 criado no CT-054; unicode-web conectado com a role unicode_panel no PostgreSQL real. |
| **Passos / entrada** | 1. Enviar DELETE /api/students/202688001 com Basic Auth do professor.<br>2. Verificar status HTTP e resposta JSON. |
| **Resultado esperado** | Conforme contrato da API, deveria retornar HTTP 200 {"deleted": true, "registration": "202688001"}. Caso retorne HTTP 500 por falta de privilégio SELECT na tabela sessions para unicode_panel, registrar como Falhou (defeito crítico real). |
| **Resultado obtido** | [09/12/2026 16:49:30 BRT] HTTP 500 (Internal Server Error); role unicode_panel não tem privilégio SELECT na tabela sessions para avaliar 'DELETE FROM sessions WHERE student_registration = %s' (InsufficientPrivilege no Postgres real). (DEF-002) |
| **Situação** | **Falhou** |
| **Evidência** | [Print (CT-055.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-055.png) \| [Log (CT-055.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-055.log) |

### CT-056 — Professor não pode autenticar via SSH nem usar CLI de aluno (PM01/PM02/PM04)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-056` |
| **Requisito** | PM01, PM02, PM04 |
| **Título** | Professor não pode autenticar via SSH nem usar CLI de aluno (PM01/PM02/PM04) |
| **Técnica** | Tabela de decisão (perfil Professor x ações exclusivas do Aluno) |
| **Pré-condições** | Banco restaurado com seed.py; admin@unicode.local configurado apenas como admin. |
| **Passos / entrada** | 1. Executar unicode-login informando Email: admin@unicode.local e Matrícula: change-me-in-prod. |
| **Resultado esperado** | Acesso negado (exit 1, 'Erro: credenciais inválidas.'); nenhuma sessão criada em sessions. |
| **Resultado obtido** | [09/12/2026 16:49:32 BRT] exit=1; professor recusado no unicode-login com 'Erro: credenciais inválidas.'. |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-056.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-056.png) \| [Log (CT-056.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-056.log) |

### CT-057 — Isolamento horizontal: aluno não vê nem submete questões/dados de outro aluno (PM05)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-057` |
| **Requisito** | PM05, RNF02 |
| **Título** | Isolamento horizontal: aluno não vê nem submete questões/dados de outro aluno (PM05) |
| **Técnica** | Tabela de decisão (perfil Aluno A x recurso do Aluno B) |
| **Pré-condições** | Banco restaurado com seed.py; 202601001 (Lucas) e 202601004 (Camila) com sessões distintas. |
| **Passos / entrada** | 1. Com sessão de 202601004 (sem sorteio), executar unicode status e tentar submeter soma-dois-numeros (sorteada para 202601001).<br>2. Verificar que 202601004 não visualiza questões nem notas de 202601001. |
| **Resultado esperado** | unicode status de 202601004 não exibe dados de 202601001 e unicode submit soma-dois-numeros é recusado (exit 1). |
| **Resultado obtido** | [09/12/2026 16:49:34 BRT] status de 202601004 não expõe 202601001; tentativa de submeter questão de 202601001 recusada (exit=1). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-057.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-057.png) \| [Log (CT-057.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-057.log) |

### CT-058 — Trilha audit_log inacessível via Painel Web (404) e consultável apenas via SQL (PM11/D01)

| Campo | Preenchimento |
| :--- | :--- |
| **ID** | `CT-058` |
| **Requisito** | RN14, PM11, D01 |
| **Título** | Trilha audit_log inacessível via Painel Web (404) e consultável apenas via SQL (PM11/D01) |
| **Técnica** | Partição de equivalência (verificação de canal conforme D01/PM11) |
| **Pré-condições** | Banco restaurado com seed.py; unicode-web ativo; Basic Auth do professor válido. |
| **Passos / entrada** | 1. Chamar GET /api/audit e GET /api/audit_log com Basic Auth do professor.<br>2. Executar SELECT id, actor, action FROM audit_log ORDER BY id DESC LIMIT 5 usando a role unicode_panel no PostgreSQL.<br>3. Testar UPDATE/DELETE em audit_log usando a role unicode_daemon (deve ser recusado — trilha imutável RN14). |
| **Resultado esperado** | Rotas HTTP /api/audit e /api/audit_log retornam HTTP 404 (painel web não exibe); SELECT via unicode_panel retorna os eventos normalmente; UPDATE/DELETE via unicode_daemon é bloqueado por InsufficientPrivilege. |
| **Resultado obtido** | [09/12/2026 16:49:31 BRT] /api/audit=HTTP 404, /api/audit_log=HTTP 404; SELECT via unicode_panel retornou 5 linhas; DELETE via unicode_daemon bloqueado (permission denied for table audit_log). |
| **Situação** | **Passou** |
| **Evidência** | [Print (CT-058.png)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-058.png) \| [Log (CT-058.log)](https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-a/evidencias/CT-058.log) |
