# 03 · Submissões e Servidor de Avaliação

**Contexto geral:** Ciclo completo de reserva, execução e finalização das tentativas do aluno e resiliência das conexões de rede recebidas pelo serviço de avaliação.
**Prioridade do pacote:** Crítica

---

## [ ] DEF-007 · Submissão que imprime caractere nulo (`\x00`) trava permanentemente novas tentativas na questão

- **Tipo / Severidade:** Defeito · Crítica
- **Contexto:** Envio e finalização de tentativa de código via `unicode submit` em uma questão pendente.
- **Passos para reproduzir:**
  1. Iniciar a unidade `unit-01` com um aluno válido.
  2. Em uma questão pendente, submeter uma solução em UTF-8 válido que escreva um caractere nulo (`\x00`) na saída padrão e encerre com erro (ou enviar código-fonte contendo byte `\x00`).
  3. Substituir o arquivo por uma solução válida normal e executar `unicode submit` novamente para a mesma questão.
- **Comportamento obtido:** A 1ª submissão retorna `Erro: erro interno no servidor` (`exit=1`) e deixa a tentativa presa como "em execução". Ao tentar enviar a 2ª submissão válida, o sistema recusa com `Erro: já existe uma submissão em execução para a questão ...`, bloqueando a questão permanentemente para o aluno.
- **Comportamento esperado:** Bytes nulos na entrada ou na saída da execução devem ser tratados/sanitizados sem provocar erro interno, garantindo que toda tentativa iniciada seja devidamente finalizada e que o aluno possa realizar suas tentativas seguintes normalmente.

---

## [ ] DEF-014 · Conexões TCP incompletas ficam abertas indefinidamente e validação consulta o disco antes de validar a questão

- **Tipo / Severidade:** Defeito · Média
- **Contexto:** Comunicação de rede com o serviço local de processamento de submissões.
- **Passos para reproduzir:**
  1. Abrir uma conexão TCP direta com a porta do serviço de submissões, enviar um trecho parcial de mensagem sem quebra de linha (`\n`) e manter a conexão ociosa aberta por vários segundos.
  2. Em outra conexão autenticada, enviar uma requisição de submissão informando identificadores de unidade/questão com segmentos de navegação relativa (`..`).
- **Comportamento obtido:** A conexão incompleta permanece aberta indefinidamente prendendo recursos do servidor; além disso, na requisição com `..`, a verificação da existência do arquivo de avaliação no disco ocorre antes da validação do formato dos identificadores e do vínculo da questão com o aluno.
- **Comportamento esperado:** Conexões ociosas ou incompletas devem ser encerradas após um tempo limite curto de leitura, e o formato dos identificadores e a permissão/existência da questão para o aluno devem ser validados antes de qualquer acesso ao sistema de arquivos.
