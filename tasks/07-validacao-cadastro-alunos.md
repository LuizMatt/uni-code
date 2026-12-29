# 07 · Painel e API — Validação no Cadastro de Alunos

**Contexto geral:** Regras de validação dos dados cadastrais de alunos (matrícula, nome, e-mail e turma) no formulário manual e na API, e integridade das rotas e tabelas dependentes.
**Prioridade do pacote:** Alta

---

## [ ] DEF-013 · Aceitação de matrícula não numérica (`2026/01`) e nome sem limite quebra tabela, edição e Histórico

- **Tipo / Severidade:** Defeito · Alta
- **Contexto:** Criação e edição manual de aluno pelo modal `Novo Aluno` em `/alunos` e pelos endpoints `POST /api/students` e `PUT /api/students/{registration}`.
- **Passos para reproduzir:**
  1. Autenticar no painel web como professor, acessar `/alunos` e clicar em `Novo Aluno`.
  2. Cadastrar um aluno informando matrícula `2026/01`, nome com `320` caracteres, e-mail válido e turma válida.
  3. Observar o layout horizontal da listagem em `/alunos`.
  4. Na linha do aluno `2026/01`, clicar em `Editar` e tentar salvar; em seguida clicar em `Histórico`.
- **Comportamento obtido:** O cadastro é aceito com `HTTP 201 Created`; o nome extenso estoura horizontalmente a largura da tabela; tentar salvar uma edição retorna `HTTP 405 Method Not Allowed` (tornando o registro ineditável); clicar em `Histórico` navega para `/alunos/2026/01`, que falha no roteamento da aplicação e redireciona de volta para `/`.
- **Comportamento esperado:** Tanto o formulário quanto a API devem validar formato estritamente numérico da matrícula e comprimentos máximos razoáveis para os campos (rejeitando entradas inválidas com `HTTP 400` e mensagem clara), além de preservar o layout da tabela sem estouro horizontal.
