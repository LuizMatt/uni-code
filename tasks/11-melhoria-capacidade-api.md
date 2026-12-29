# 11 · Melhoria de Capacidade e Concorrência da API Web

**Contexto geral:** Comportamento de desempenho e escalabilidade da API do painel sob concorrência elevada observada nos testes de stress com Apache JMeter.
**Prioridade do pacote:** Melhoria

---

## [ ] MEL-007 · Saturação de CPU em processo único da API e contenção de conexões sob stress extremo

- **Tipo / Severidade:** Melhoria · Baixa
- **Contexto:** Execução da bateria de stress na API web escalando além da carga nominal de laboratório (50 usuários simultâneos atendidos com `p95 = 5 ms` e `0%` de erro) até faixas de centenas de usuários simultâneos (`600` usuários).
- **Passos para reproduzir:**
  1. Subir os serviços da aplicação e executar o plano de stress progressivo no JMeter monitorando o consumo de CPU/memória dos containers e a latência por endpoint.
- **Comportamento obtido:** Sob alta concorrência, o banco de dados permanece com folga (~30% de CPU), enquanto o serviço da API web atinge saturação de CPU em processo único e sofre contenção na fila de conexões simultâneas ao banco, degradando principalmente o tempo de resposta da consulta de detalhe completo do aluno.
- **Comportamento esperado:** Dimensionar a execução da API e o gerenciamento de conexões/consultas de detalhe para aproveitar melhor múltiplos núcleos e reduzir o enfileiramento sob picos de acesso simultâneo.
