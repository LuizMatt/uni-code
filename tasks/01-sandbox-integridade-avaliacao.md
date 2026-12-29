# 01 · Sandbox — Integridade da Avaliação

**Contexto geral:** Isolamento de segurança entre o código não confiável submetido pelo aluno e o mecanismo de execução e aferição dos testes ocultos na sandbox.
**Prioridade do pacote:** Crítica

---

## [ ] DEF-006 · Submissão do aluno consegue ler os testes ocultos e forjar aprovação na sandbox

- **Tipo / Severidade:** Defeito · Crítica
- **Contexto:** Execução isolada de código submetido pelo aluno via `unicode submit` para correção automática de uma questão sorteada.
- **Passos para reproduzir:**
  1. Restaurar os dados iniciais do ambiente e iniciar uma unidade (`unicode start unit-01`) com uma conta de aluno válida.
  2. Na 1ª tentativa de uma questão sorteada, submeter um código que tente ler o arquivo de testes ocultos presente no ambiente de execução e imprimir os argumentos do processo em execução.
  3. Na 2ª tentativa, submeter um código **sem implementar a função exigida pela questão**, mas que grave um relatório JSON falso indicando aprovação nos testes no caminho de saída descoberto e encerre o processo imediatamente com código de sucesso (`0`).
- **Comportamento obtido:** Na 1ª tentativa, o código submetido consegue ler integralmente o conteúdo dos testes ocultos e descobrir o caminho do arquivo de relatório. Na 2ª tentativa, a submissão fraudulenta é aceita como `APROVADA` com 100% dos testes aprovados e recebe a pontuação máxima (`0,5` ponto).
- **Comportamento esperado:** O código submetido pelo aluno não deve ter acesso de leitura aos testes ocultos nem capacidade de interferir, adulterar ou forjar o resultado oficial da avaliação; qualquer tentativa sem passar efetivamente pelos testes reais deve ser reprovada com `0,0` ponto.
