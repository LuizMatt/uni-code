# 02 · Sandbox — Limites de Recursos, Saída e Diagnóstico

**Contexto geral:** Aplicação dos limites de tempo, CPU, escrita temporária, volume de saída capturada e classificação de erros nas execuções da sandbox.
**Prioridade do pacote:** Alta

---

## [ ] DEF-001 · Tempo limite e alocação de CPU da sandbox abaixo dos valores especificados

- **Tipo / Severidade:** Defeito · Alta
- **Contexto:** Avaliação de submissões na sandbox frente aos limites especificados para as questões (`10 s` de tempo máximo e `1 vCPU`).
- **Passos para reproduzir:**
  1. Iniciar a unidade `unit-01` com um aluno válido.
  2. Editar a solução de uma questão sorteada com uma implementação correta precedida por uma espera de `9` segundos (`time.sleep(9)`).
  3. Enviar a solução com `unicode submit <questao>` usando a configuração padrão do ambiente.
- **Comportamento obtido:** A execução é interrompida prematuramente por erro de tempo esgotado aos `5` segundos (e o container opera limitado a `0,5 vCPU`, além de desconsiderar limites de tempo específicos definidos por questão), reprovando a tentativa como erro.
- **Comportamento esperado:** Os limites padrão da sandbox devem respeitar `10` segundos e `1 vCPU` (bem como eventuais limites específicos configurados na questão), aprovando normalmente uma execução válida de `9` segundos.

---

## [ ] DEF-008 · Saída massiva da submissão armazenada sem truncamento e escrita excessiva em `/dev/shm`

- **Tipo / Severidade:** Defeito · Alta
- **Contexto:** Contenção de consumo de disco/memória e volume de saída gerada por código submetido pelo aluno durante a execução na sandbox.
- **Passos para reproduzir:**
  1. Iniciar uma unidade com um aluno válido.
  2. Submeter uma solução que tente gravar `20 MB` em `/tmp`, grave `20 MB` em `/dev/shm` e imprima cerca de `10 MB` de texto na saída padrão antes de encerrar com erro.
  3. Verificar o resultado da tentativa e o tamanho da saída armazenada para a submissão.
- **Comportamento obtido:** Enquanto `/tmp` bloqueia a escrita em `16 MB`, `/dev/shm` permite gravar os `20 MB` integralmente, e os `~10 MB` impressos na saída padrão são capturados e persistidos por completo sem qualquer truncamento.
- **Comportamento esperado:** O espaço de memória compartilhada (`/dev/shm`) na sandbox deve ser restrito a um teto seguro e a saída capturada de cada tentativa deve ser truncada a um tamanho máximo razoável, evitando amplificação de memória e armazenamento.

---

## [ ] MEL-001 · Classificação de erro de memória (OOM) baseada em texto impresso na saída

- **Tipo / Severidade:** Melhoria · Baixa
- **Contexto:** Identificação do motivo de falha quando uma submissão estoura o limite de memória RAM da sandbox versus quando apenas imprime mensagens de erro comuns.
- **Passos para reproduzir:**
  1. Submeter uma solução que falhe (código de saída diferente de zero) e imprima a palavra `"MemoryError"` na saída padrão ou saída de erro, sem de fato esgotar a memória do ambiente.
  2. Observar o diagnóstico reportado para a tentativa.
- **Comportamento obtido:** A classificação de estouro de memória depende da busca textual pela palavra na saída capturada, podendo confundir mensagens impressas pelo código com encerramento real por falta de memória.
- **Comportamento esperado:** O diagnóstico de estouro de memória deve se basear em sinais confiáveis de encerramento por limite de memória do ambiente isolado, evitando falsos positivos causados pelo conteúdo textual impresso pelo aluno.
