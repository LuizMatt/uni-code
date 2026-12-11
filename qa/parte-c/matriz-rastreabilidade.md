# 7. Matriz de Rastreabilidade (Parte C)

Cruzamento de todos os **40 itens** da especificação do UniCode (`RF01–RF08`, `RN01–RN15`, `RNF01–RNF06` e `PM01–PM11`) com os **68 casos de teste executados** (`CT-001` a `CT-068`), as **2 sessões exploratórias** (`SE-01` e `SE-02`) e os **testes de carga e stress no JMeter (Parte D)**, sobre o commit congelado `4d99ccd`.

| Requisito | Descrição resumida | Casos de teste | Cobertura |
| :--- | :--- | :--- | :--- |
| **RF01** | Autenticação do aluno via SSH com ForceCommand em container exclusivo | CT-001 a CT-007 | Coberto |
| **RF02** | Sorteio determinístico e idempotente de questões por unidade | CT-011 a CT-013 | Coberto |
| **RF03** | Consulta pela CLI de enunciados, templates, tentativas e pontuação | CT-010, CT-014 a CT-016, CT-062, SE-01 | Coberto |
| **RF04** | Submissão de código via unicode submit com execução isolada | CT-018 a CT-020, CT-024, CT-026, CT-062, SE-01 | Coberto |
| **RF05** | Controle de até 3 tentativas e pontuação binária tudo ou nada (0,5 / 0,0) | CT-019 a CT-023, SE-01 | Coberto |
| **RF06** | Importação de turmas via CSV na CLI administrativa e painel | CT-036 a CT-040, CT-054, CT-066, SE-02 | Coberto |
| **RF07** | Reset administrativo de tentativas com novo sorteio e histórico preservado | CT-025, CT-042 a CT-044 | Coberto |
| **RF08** | Painel web do professor com dashboard, alunos, submissões e exportação CSV | CT-046, CT-047, CT-049 a CT-055, CT-064 a CT-068, SE-02 | Coberto |
| **RN01** | Acesso SSH exclusivo a aluno cadastrado (e-mail + matrícula) em container próprio | CT-001 a CT-007 | Coberto |
| **RN02** | E-mail do aluno único no sistema sem diferenciar maiúsculas (citext) | CT-002, CT-039, CT-054 | Coberto |
| **RN03** | Sorteio determinístico de subconjunto fixo (2 de 5) no 1º acesso à unidade | CT-011 | Coberto |
| **RN04** | Idempotência do sorteio em novos logins e reconexões SSH | CT-012, CT-013 | Coberto |
| **RN05** | Limite máximo de 3 tentativas por questão; 4ª submissão recusada | CT-018, CT-022, CT-023, CT-026, CT-063, SE-01 | Coberto |
| **RN06** | Pontuação tudo ou nada: 100% dos testes aprovados vale 0,5; falha vale 0 | CT-019, CT-020, CT-059, SE-01 | Coberto |
| **RN07** | Estados finais aprovada (passed) e esgotada (exhausted) recusam novas submissões | CT-020 a CT-023 | Coberto |
| **RN08** | Registro atômico de cada tentativa sem estado inconsistente em queda | CT-027, CT-060, CT-063, SE-01 | Coberto |
| **RN09** | Reset exclusivo do professor: invalida sorteio, prioriza inéditas e preserva histórico | CT-025, CT-042 a CT-044 | Coberto |
| **RN10** | Importação CSV linha a linha com savepoints, upsert e rejeição isolada de colisões | CT-036 a CT-040, CT-066, CT-067, SE-02 | Coberto |
| **RN11** | Sandbox efêmera (1 vCPU, 256 MB, timeout); estouro gera error e consome tentativa | CT-026, CT-028 a CT-032, CT-061, SE-01 | Coberto |
| **RN12** | Testes ocultos e credenciais do banco inacessíveis ao aluno (apenas daemon) | CT-011, CT-019, CT-034, CT-059, SE-01 | Coberto |
| **RN13** | Sessão efêmera em hash SHA-256 com TTL de 4 h e destruição imediata no logout | CT-001, CT-008 a CT-010 | Coberto |
| **RN14** | Trilha imutável audit_log para ações administrativas e eventos sensíveis | CT-001, CT-007, CT-009, CT-011, CT-036, CT-041, CT-042, CT-058 | Coberto |
| **RN15** | Janela de avaliação não aplicada automaticamente (opens_at/closes_at nulos) | CT-017 | Coberto |
| **RNF01** | Isolamento total de rede (--network none) no ambiente do aluno | CT-033, SE-01 | Coberto |
| **RNF02** | Segregação de privilégios (não-root), proteção de testes ocultos e IPC restrito | CT-033, CT-034, CT-057, CT-059, CT-062, SE-01, SE-02 | Coberto |
| **RNF03** | Sandbox Docker efêmera com limites rígidos (1 vCPU, 256 MB RAM, timeout 10 s) | CT-028 a CT-033, CT-059, CT-061, SE-01 | Coberto |
| **RNF04** | Atomicidade transacional e persistência de submissões no PostgreSQL | CT-027, CT-060, CT-063, SE-01 | Coberto |
| **RNF05** | Concorrência em laboratório (30 a 50 alunos simultâneos sem travar o servidor) | Teste de carga e stress (Parte D — JMeter), SE-01 | Coberto |
| **RNF06** | Padronização do ambiente de avaliação com Python 3.12 e dependências controladas | CT-035 | Coberto |
| **PM01** | Autenticar por SSH e abrir sessão em container (Aluno: Sim · Professor: Não) | CT-001, CT-056 | Coberto |
| **PM02** | Sortear e visualizar próprias questões (Aluno: Sim · Professor: Não) | CT-011 a CT-013, CT-024, CT-056 | Coberto |
| **PM03** | Consultar próprio status e tentativas (Aluno: Sim · Professor: Não) | CT-010, CT-014, CT-015 | Coberto |
| **PM04** | Submeter solução das próprias questões (Aluno: Sim · Professor: Não) | CT-018 a CT-020, CT-024, CT-056 | Coberto |
| **PM05** | Ver questões, códigos ou notas de outro aluno (Aluno: Não · Professor: Sim) | CT-048, CT-051, CT-052, CT-057, SE-02 | Coberto |
| **PM06** | Importar/gerenciar turma e alunos (Aluno: Não · Professor: Sim) | CT-036, CT-048, CT-054, CT-055, CT-065, CT-067, SE-02 | Coberto |
| **PM07** | Resetar tentativas de um aluno (Aluno: Não · Professor: Sim) | CT-042 | Coberto |
| **PM08** | Acessar painel web administrativo (Aluno: Não · Professor: Sim) | CT-046 a CT-050, CT-068, SE-02 | Coberto |
| **PM09** | Exportar notas consolidadas em CSV (Aluno: Não · Professor: Sim) | CT-045, CT-048, CT-053, CT-064, SE-02 | Coberto |
| **PM10** | Ler testes ocultos test_eval.py (Aluno: Não · Professor: Não — só daemon) | CT-034, CT-052, SE-01 | Coberto |
| **PM11** | Consultar audit_log (Aluno: Não · Professor: somente via SQL, não no painel) | CT-058 | Coberto |

## 7.1. Total de Cobertura e Síntese de Conformidade

| Categoria | Total | Cobertos | Não cobertos | Cobertura |
| :--- | :---: | :---: | :---: | :---: |
| Requisitos Funcionais (RF01–RF08) | 8 | 8 | 0 | 100,0% |
| Regras de Negócio (RN01–RN15) | 15 | 15 | 0 | 100,0% |
| Requisitos Não Funcionais (RNF01–RNF06) | 6 | 6 | 0 | 100,0% |
| **Subtotal Enunciado (RF + RN + RNF)** | **29** | **29** | **0** | **100,0%** |
| Matriz de Permissões (PM01–PM11) | 11 | 11 | 0 | 100,0% |
| **Total Geral (Plano de Testes · Seção 4.5)** | **40** | **40** | **0** | **100,0%** |

**Conformidade e defeitos:** Nos 68 casos de teste executados (Partes A e B, commit 4d99ccd), 55 passaram, 13 falharam e 0 ficaram bloqueados, originando 15 defeitos registrados (DEF-001 a DEF-015 — sendo 13 via CTs e 2 exclusivos das sessões exploratórias SE-01/SE-02). Dos 40 requisitos principais, 23 não registraram defeitos e 17 tiveram ao menos um defeito aberto:

RF01 (DEF-004, DEF-005) · RF03 (DEF-003, DEF-009) · RF04 (DEF-009) · RF06 (DEF-012, DEF-015) · RF08 (DEF-002, DEF-010, DEF-011, DEF-012, DEF-013, DEF-015) · RN01 (DEF-004) · RN06 (DEF-006) · RN08 (DEF-007) · RN10 (DEF-012, DEF-013) · RN11 (DEF-001, DEF-008) · RN12 (DEF-006) · RNF01 (DEF-005) · RNF02 (DEF-005, DEF-006, DEF-009, DEF-014, DEF-015) · RNF03 (DEF-001, DEF-006, DEF-008, DEF-014) · RNF04 (DEF-007, DEF-014) · PM06 (DEF-002, DEF-011, DEF-013) · PM09 (DEF-010).

## 7.2. Rastreabilidade Complementar: Dúvidas da Especificação (D01–D06)

> Os 6 itens abaixo registram a verificação das interpretações da Seção 2.6 e não entram no denominador dos 40 requisitos principais.

| Dúvida | Interpretação adotada | Casos de teste | Cobertura |
| :--- | :--- | :--- | :--- |
| **D01** | audit_log inacessível via painel web e consultável apenas via SQL (SELECT) | CT-058 | Coberto |
| **D02** | Painel exibe código/status submetido sem executar testes; testes locais só via CLI | CT-052 | Coberto |
| **D03** | Limite de timeout da sandbox fixado em 10 s (valores limite 9 s, 10 s e 11 s) | CT-028 a CT-030 | Coberto |
| **D04** | Reset administrativo isolado por aluno e unidade, sem afetar colegas | CT-043 | Coberto |
| **D05** | Matrícula trancada (202601099 / Marcos Lima) tratada como acesso negado | CT-006 | Coberto |
| **D06** | Ausência de bloqueio por janela (RN15) confirmada como risco aceito | CT-017 | Coberto |
