# 06 · Painel e API — Exclusão de Alunos e Turmas

**Contexto geral:** Operações administrativas de remoção individual de um aluno e remoção em lote de uma turma inteira pelo painel web e pela API.
**Prioridade do pacote:** Crítica

---

## [ ] DEF-002 · Exclusão individual de aluno retorna erro interno (`HTTP 500`)

- **Tipo / Severidade:** Defeito · Crítica
- **Contexto:** Remoção de um aluno cadastrado pelo professor na tela `/alunos` ou via endpoint `DELETE /api/students/{registration}`.
- **Passos para reproduzir:**
  1. Com o ambiente conectado ao banco de dados PostgreSQL, autenticar como professor.
  2. Selecionar um aluno existente (ou recém-cadastrado) e acionar a exclusão (`DELETE /api/students/{registration}`).
- **Comportamento obtido:** A requisição falha com `HTTP 500 Internal Server Error` e o aluno não é removido.
- **Comportamento esperado:** A exclusão deve responder `HTTP 200 OK`, removendo o aluno e seus vínculos dependentes de forma limpa e atualizando a listagem no painel.

---

## [ ] DEF-011 · Exclusão de turma inteira (`Apagar Turma`) falha com erro interno (`HTTP 500`)

- **Tipo / Severidade:** Defeito · Crítica
- **Contexto:** Remoção em lote de todos os alunos de uma turma filtrada na tela `/alunos` (`DELETE /api/students/classes/{class_group}`).
- **Passos para reproduzir:**
  1. Autenticar no painel web como professor e acessar `/alunos`.
  2. Filtrar uma turma existente (ex.: `TURMA-B`), clicar em `Apagar Turma TURMA-B` e confirmar no botão `Apagar Turma` do modal.
- **Comportamento obtido:** A chamada `DELETE /api/students/classes/TURMA-B` retorna `HTTP 500 Internal Server Error`, a interface exibe um toast genérico `Erro HTTP 500`, o modal permanece aberto e nenhum aluno da turma é removido.
- **Comportamento esperado:** A operação deve responder `HTTP 200 OK`, excluir todos os alunos pertencentes à turma selecionada (junto com seus registros dependentes), fechar o modal e atualizar a tela.
