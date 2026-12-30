# 10 · Melhorias de Usabilidade (UX) no Painel Web

**Contexto geral:** Ajustes visuais, navegação de retorno em páginas não encontradas e proteções de confirmação em ações destrutivas na interface do professor.
**Prioridade do pacote:** Melhoria

---

## [ ] MEL-003 · Notificações (toasts) sobrepõem o botão `Sair` no topo da tela

- **Tipo / Severidade:** Melhoria · Baixa
- **Contexto:** Exibição de mensagens temporárias de sucesso ou erro no canto superior do painel web.
- **Passos para reproduzir:**
  1. Autenticar no painel web e realizar uma ação que dispare um toast (ou abrir uma rota inválida que exiba notificação de erro).
  2. Tentar clicar imediatamente no botão `Sair` no cabeçalho.
- **Comportamento obtido:** O container do toast aparece posicionado sobre a área do botão `Sair`, bloqueando temporariamente o clique de logout.
- **Comportamento esperado:** As notificações devem ser posicionadas sem encobrir controles de navegação ou o botão `Sair` do cabeçalho.

---

## [ ] MEL-004 · Telas de recurso não encontrado (404 interno) não oferecem ação `Voltar`

- **Tipo / Severidade:** Melhoria · Baixa
- **Contexto:** Navegação direta para detalhes de aluno ou unidade inexistentes (ex.: `/alunos/999999999` ou `/unidades/unit-inexistente`).
- **Passos para reproduzir:**
  1. Autenticado no painel, acessar `/alunos/999999999` ou `/unidades/unit-inexistente`.
- **Comportamento obtido:** O erro 404 é tratado sem quebrar a página, porém a área de estado vazio/erro não apresenta botão ou link direto de `Voltar` para a listagem correspondente.
- **Comportamento esperado:** Estados de recurso não encontrado devem exibir uma ação clara de retorno (ex.: voltar para `/alunos` ou para a visão geral).

---

## [ ] MEL-005 · Modal `Apagar Turma` não exige confirmação nominal da turma e permanece preso em caso de falha

- **Tipo / Severidade:** Melhoria · Baixa
- **Contexto:** Confirmação de exclusão destrutiva em lote de uma turma inteira na tela `/alunos`.
- **Passos para reproduzir:**
  1. Em `/alunos`, filtrar uma turma e clicar em `Apagar Turma <TURMA>`.
  2. Observar o conteúdo do modal de confirmação e o comportamento da janela caso a requisição retorne erro.
- **Comportamento obtido:** Uma ação irreversível que apaga dezenas de alunos e históricos exige apenas um clique simples de confirmação (sem digitar o nome da turma), e em caso de erro da API o estado visual do modal fica travado aberto atrás do toast genérico.
- **Comportamento esperado:** A exclusão de uma turma inteira deve exigir confirmação explícita (como informar o código/nome da turma) e tratar falhas exibindo feedback claro dentro ou fora do modal sem deixar a interface em estado inconsistente.

---

## [ ] MEL-006 · Visualizador de código submetido exibe rótulo estático `SOLUCAO.PY`

- **Tipo / Severidade:** Melhoria · Baixa
- **Contexto:** Modal de inspeção do código enviado pelo aluno na tela de histórico/submissões.
- **Passos para reproduzir:**
  1. Acessar o histórico de submissões de um aluno no painel web e abrir o visualizador de código de uma tentativa.
- **Comportamento obtido:** O cabeçalho do bloco de código exibe o texto fixo `SOLUCAO.PY` (com grafia divergente do nome padrão `solution.py` usado pelo aluno).
- **Comportamento esperado:** O rótulo exibido no visualizador deve refletir o nome real/padrão correto do arquivo (`solution.py`) ou metadado contextual consistente da tentativa.
