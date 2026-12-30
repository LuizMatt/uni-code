# 08 · Painel e API — Importação e Exportação CSV

**Contexto geral:** Fluxos de importação em lote de alunos por arquivo CSV e exportação consolidada de notas da unidade em CSV.
**Prioridade do pacote:** Alta

---

## [ ] DEF-012 · Cabeçalho CSV instruído na janela de importação é rejeitado pela própria API

- **Tipo / Severidade:** Defeito · Alta
- **Contexto:** Importação de alunos via modal `Importar CSV` na tela `/alunos` (`POST /api/students/import-csv`).
- **Passos para reproduzir:**
  1. Em `/alunos`, clicar em `Importar CSV` e observar a instrução exibida na janela: `Formato esperado do cabeçalho CSV: registration,email,name,class_group`.
  2. Montar um arquivo CSV válido utilizando exatamente esse cabeçalho e uma linha de aluno válida.
  3. Enviar o arquivo pelo modal clicando em `Enviar e Importar`.
- **Comportamento obtido:** A requisição é rejeitada com `HTTP 400 Bad Request` e mensagem `coluna obrigatória ausente (esperadas: 'email' e 'matricula')`, sem importar nenhum aluno.
- **Comportamento esperado:** A instrução exibida na interface e o validador de importação devem estar alinhados — aceitando o formato documentado na própria tela (podendo aceitar ambos os padrões PT-BR e EN de forma consistente).

---

## [ ] DEF-010 · Exportação de notas em CSV vulnerável a Formula Injection e sem marcador UTF-8 (BOM)

- **Tipo / Severidade:** Defeito · Alta
- **Contexto:** Download da planilha consolidada de notas pelo botão `Exportar Notas da Unidade (.CSV)` ou `GET /api/export.csv?unit=<unidade>`.
- **Passos para reproduzir:**
  1. Cadastrar ou importar um aluno cujo nome (ou turma) inicie com caractere de fórmula de planilha, como `=CMD|' /C calc'!A0` (ou prefixos `+`, `-`, `@`).
  2. Baixar o CSV de notas da unidade (`GET /api/export.csv?unit=unit-01`).
  3. Inspecionar os bytes do arquivo gerado.
- **Comportamento obtido:** A API retorna `HTTP 200` gravando literalmente o valor `=CMD|' /C calc'!A0` na célula sem qualquer neutralização e sem cabeçalho BOM UTF-8, permitindo interpretação como fórmula executável ao abrir no Excel/LibreOffice Calc e risco de acentuação quebrada no Excel Windows.
- **Comportamento esperado:** Campos textuais iniciados por caracteres disparadores de fórmula (`=`, `+`, `-`, `@`, tabulação ou retorno de carro) devem ser neutralizados na exportação CSV, e o arquivo deve ser compatível com abertura direta em softwares de planilha com acentuação UTF-8 correta.

---

## [ ] DEF-015A · Importação de CSV com byte nulo (`\x00`) gera `HTTP 500` e arquivo Excel ANSI (`cp1252`) exibe exceção técnica em inglês

- **Tipo / Severidade:** Defeito · Média
- **Contexto:** Tratamento de arquivos malformados ou salvos em codificação padrão do Excel Windows PT-BR durante a importação de alunos em `/alunos` -> `Importar CSV`.
- **Passos para reproduzir:**
  1. Enviar no modal `Importar CSV` um arquivo UTF-8 contendo um byte nulo (`\x00`) em um dos campos (ex.: nome do aluno).
  2. Enviar um arquivo CSV com nomes acentuados (ex.: `"João Ação"`) salvo na codificação padrão do Excel em português no Windows (`ANSI / cp1252`).
- **Comportamento obtido:** O arquivo com byte nulo causa falha não tratada `HTTP 500 Internal Server Error`; o arquivo `cp1252` é rejeitado com `HTTP 400` exibindo na interface a mensagem crua em inglês `'utf-8' codec can't decode byte ...: invalid continuation byte`.
- **Comportamento esperado:** Arquivos contendo bytes inválidos/nulos nunca devem gerar `HTTP 500` (devendo retornar erro `HTTP 400` amigável em português), e arquivos salvos em `cp1252` pelo Excel devem ser decodificados adequadamente ou rejeitados com orientação clara em português sem vazar mensagens internas de exceção.
