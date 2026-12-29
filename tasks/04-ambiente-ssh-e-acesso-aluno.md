# 04 · Ambiente SSH e Elegibilidade de Acesso do Aluno

**Contexto geral:** Construção da imagem isolada usada nas sessões SSH dos alunos e controle de acesso conforme a situação cadastral da matrícula.
**Prioridade do pacote:** Crítica

---

## [ ] DEF-005 · Falha na construção da imagem Docker do ambiente de sessão SSH do aluno

- **Tipo / Severidade:** Defeito · Crítica
- **Contexto:** Construção da imagem de container `unicode-aluno-shell` destinada a isolar cada sessão SSH de aluno.
- **Passos para reproduzir:**
  1. Na raiz do projeto, executar o comando de build da imagem Docker do shell do aluno (`unicode-aluno-shell`).
- **Comportamento obtido:** O processo de build falha (`exit=1`) durante a instalação do pacote com o erro `OSError: Readme file does not exist: README.md`, impedindo a geração da imagem.
- **Comportamento esperado:** O build da imagem do ambiente SSH do aluno deve concluir com sucesso (`exit=0`) a partir da raiz do repositório.

---

## [ ] DEF-004 · Ausência de bloqueio explícito para matrícula trancada e falta do perfil correspondente nos dados iniciais

- **Tipo / Severidade:** Defeito · Média
- **Contexto:** Autenticação do aluno (`unicode-login`) e carga inicial de dados de teste para validação de matrículas ativas versus trancadas.
- **Passos para reproduzir:**
  1. Reiniciar a carga inicial de dados de desenvolvimento/teste.
  2. Consultar os alunos cadastrados procurando pela matrícula `202601099` (`Marcos Lima` / `marcos.lima@aluno.dev`) e verificar se existe controle de situação cadastral (ativa vs. trancada/bloqueada).
  3. Tentar autenticar com `marcos.lima@aluno.dev` e matrícula `202601099`.
- **Comportamento obtido:** O login é recusado apenas porque o aluno `202601099` não existe nos dados iniciais; não há distinção cadastral nem mecanismo explícito de bloqueio para aluno existente com matrícula trancada.
- **Comportamento esperado:** O sistema deve suportar a distinção de aluno com matrícula trancada/inativa (recusando explicitamente seu acesso mesmo estando cadastrado) e incluir o perfil `202601099` (`Marcos Lima`) como matrícula trancada na carga inicial de testes.
