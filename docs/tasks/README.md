# Backlog de Correções e Melhorias (QA)

Esta pasta reúne os defeitos (`DEF-001` a `DEF-015`) e as oportunidades de melhoria (`MEL-001` a `MEL-008`) identificados durante a bateria de testes funcionais, exploratórios e de carga/stress do **UniCode**.

## Como utilizar este backlog

- **Isolamento de contexto:** Cada arquivo agrupa de **1 a 4 itens do mesmo fluxo funcional**, pensados para serem atacados juntos sem sobrecarregar o contexto.
- **Formato caixa-preta:** Os itens descrevem apenas o **problema observável**, os **passos de reprodução** e o **comportamento esperado**, sem pré-definir a solução técnica (que deve ser desenhada no momento de resolver cada arquivo).
- **Acompanhamento:** Marque os checkboxes `[x]` neste índice e dentro de cada arquivo conforme os pacotes forem concluídos.

---

## Ordem sugerida de execução

|  #  | Status | Pacote                                                                       | Contexto Funcional                                                    | Itens                                      | Prioridade |
| :-: | :----: | :--------------------------------------------------------------------------- | :-------------------------------------------------------------------- | :----------------------------------------- | :--------- |
| 01  |  [x]   | [01-sandbox-integridade-avaliacao.md](./01-sandbox-integridade-avaliacao.md) | Isolamento entre o código do aluno e a correção pelos testes ocultos  | `DEF-006`                                  | Crítica    |
| 02  |  [x]   | [02-sandbox-limites-e-diagnostico.md](./02-sandbox-limites-e-diagnostico.md) | Limites de tempo, recursos, tamanho de saída e diagnóstico na sandbox | `DEF-001`, `DEF-008`, `MEL-001`            | Alta       |
| 03  |  [x]   | [03-submissoes-e-daemon.md](./03-submissoes-e-daemon.md)                     | Processamento de submissões e resiliência do servidor de avaliação    | `DEF-007`, `DEF-014`                       | Crítica    |
| 04  |  [x]   | [04-ambiente-ssh-e-acesso-aluno.md](./04-ambiente-ssh-e-acesso-aluno.md)     | Imagem do ambiente SSH do aluno e bloqueio de matrícula trancada      | `DEF-005`, `DEF-004`                       | Crítica    |
| 05  |  [x]   | [05-cli-do-aluno.md](./05-cli-do-aluno.md)                                   | Validação de caminhos e comandos disponíveis na CLI do aluno          | `DEF-009`, `DEF-003`                       | Alta       |
| 06  |  [ ]   | [06-exclusao-alunos-e-turmas.md](./06-exclusao-alunos-e-turmas.md)           | Exclusão individual de alunos e exclusão de turmas inteiras           | `DEF-002`, `DEF-011`                       | Crítica    |
| 07  |  [ ]   | [07-validacao-cadastro-alunos.md](./07-validacao-cadastro-alunos.md)         | Validação de campos no cadastro de aluno e impacto em rotas/tabela    | `DEF-013`                                  | Alta       |
| 08  |  [ ]   | [08-importacao-e-exportacao-csv.md](./08-importacao-e-exportacao-csv.md)     | Importação de alunos via CSV e exportação segura de notas em CSV      | `DEF-012`, `DEF-010`, `DEF-015A`           | Alta       |
| 09  |  [ ]   | [09-seguranca-painel-e-api.md](./09-seguranca-painel-e-api.md)               | Restrição de acesso à documentação da API e sessão no navegador       | `DEF-015B`, `MEL-002`                      | Média      |
| 10  |  [ ]   | [10-melhorias-ux-painel.md](./10-melhorias-ux-painel.md)                     | Ajustes de usabilidade, navegação 404 e confirmação no painel web     | `MEL-003`, `MEL-004`, `MEL-005`, `MEL-006` | Melhoria   |
| 11  |  [ ]   | [11-melhoria-capacidade-api.md](./11-melhoria-capacidade-api.md)             | Escalabilidade da API web sob alta concorrência acima da meta nominal | `MEL-007`                                  | Melhoria   |
| 12  |  [ ]   | [12-automacao-migrations-deploy.md](./12-automacao-migrations-deploy.md)     | Automação de migrations Alembic no deploy sem expor `unicode_owner`   | `MEL-008`                                  | Melhoria   |
