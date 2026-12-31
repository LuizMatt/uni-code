# 05 · CLI do Aluno

**Contexto geral:** Comandos disponíveis para o aluno no terminal (`unicode`) e confinamento das leituras locais à pasta de trabalho do estudante.
**Prioridade do pacote:** Alta

---

## [x] DEF-009 · Falta de confinamento à pasta de trabalho do aluno em `--arquivo` e aceitação de `..` no identificador da questão

- **Tipo / Severidade:** Defeito · Alta
- **Contexto:** Execução local de testes (`unicode test`) e envio de arquivo de solução (`unicode submit --arquivo`) pela CLI do aluno.
- **Passos para reproduzir:**
  1. Com uma sessão de aluno autenticada e uma unidade iniciada (`unit-01`), executar `unicode test ../unit-01/<questao>` a partir da pasta de trabalho do aluno.
  2. Executar `unicode submit <questao> -u unit-01 --arquivo <caminho-de-arquivo-fora-do-workspace>` (ou apontando para um atalho/link simbólico dentro do workspace que referencie um arquivo externo).
- **Comportamento obtido:** `unicode test` aceita segmentos `..` no identificador da questão e executa normalmente (`exit=0`); `unicode submit --arquivo` lê o arquivo externo (inclusive seguindo links/junctions) e envia seu conteúdo como código da tentativa.
- **Comportamento esperado:** A CLI deve rejeitar identificadores de questão contendo separadores de diretório ou `..` (`exit != 0`) e garantir que qualquer arquivo lido (mesmo após resolução de links/atalhos) esteja estritamente dentro da pasta de trabalho do aluno.

---

## [x] DEF-003 · Comando `unicode view` ausente na CLI do aluno

- **Tipo / Severidade:** Defeito · Média
- **Contexto:** Consulta do enunciado de uma questão sorteada diretamente pela linha de comando do aluno.
- **Passos para reproduzir:**
  1. Iniciar sessão válida para um aluno e sortear uma unidade.
  2. Executar `unicode --help` e `unicode view <questao>`.
- **Comportamento obtido:** A CLI retorna erro (`exit=2`, `No such command 'view'`), disponibilizando apenas os subcomandos `start`, `status`, `submit` e `test`.
- **Comportamento esperado:** O comando `unicode view <questao>` deve estar disponível na CLI do aluno para exibir no terminal o enunciado da questão sorteada conforme previsto nos requisitos funcionais.
