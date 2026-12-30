# Sandbox de Execução e Serviço de Submissão

Especificação técnica do executor isolado de testes (`unicode-sandbox` / `unicode.sandbox.runner`) e do ciclo transacional de submissões (`unicode.services.submissions`).

---

## 1. Visão Geral

Cada submissão de código passa por três fases desacopladas para garantir atomicidade contábil e isolamento de segurança:

1. **Fase A (`reserve_attempt` — Transação curta no PostgreSQL):**
   Bloqueia o sorteio ativo do aluno (`FOR UPDATE OF a`), valida elegibilidade (`state = 'pending'`, nenhuma tentativa `running` em andamento, menos de 3 tentativas realizadas) e insere a tentativa com `status = 'running'`. O `COMMIT` ocorre antes de iniciar qualquer container.
2. **Fase B (`DockerSandboxRunner.run` — Fora de transação):**
   Executa a suíte oculta `test_eval.py` contra o código submetido (`solution.py`) dentro de um container Docker efêmero e restrito, sem manter conexões ou locks abertos no PostgreSQL.
3. **Fase C (`finalize_attempt` — Transação curta no PostgreSQL):**
   Grava o resultado na tabela `attempts`, aplica a regra tudo-ou-nada na tabela `assignments` (`0.5` pontos somente se `tests_passed == tests_total` e `tests_total > 0`; `exhausted` na 3ª tentativa sem aprovação), registra auditoria em `audit_log` e retorna um `StudentFeedback` sanitizado.

---

## 2. Sandbox de Testes (`docker/sandbox/` e `src/unicode/sandbox/runner.py`)

### Construção da Imagem

```powershell
docker build -t unicode-sandbox docker/sandbox
```

### Garantias de Isolamento do Container

O host invoca `docker run -i` sem montar volumes do host (`-v`), enviando `solution_code`, `test_eval_code` e `timeout_seconds` em JSON via `stdin`.

| Flag Docker | Valor | Propósito |
|---|---|---|
| `-i` (sem `-v`) | `stdin` JSON | Entrega código e testes em memória, sem bind mount no filesystem do host |
| `--network` | `none` | Bloqueia qualquer acesso de rede externa ou local |
| `--read-only` | ativo | Raiz do container em modo somente leitura |
| `--cap-drop` / `--cap-add` | `ALL` + `SETUID`, `SETGID` | Mantém apenas troca de UID/GID no boot do container; capabilities efetivas são zeradas após `setresuid` |
| `--security-opt` | `no-new-privileges` | Impede escalonamento de privilégios via binários setuid/setgid ou `execve` |
| `--pids-limit` | `64` (`UNICODE_SANDBOX_PIDS_LIMIT`) | Previne fork bombs |
| `--memory` / `--memory-swap` | `256m` (`UNICODE_SANDBOX_MEMORY_MB`) | Limite rígido de RAM sem swap |
| `--cpus` | `0.5` (`UNICODE_SANDBOX_CPUS`) | Limite de uso de CPU |
| `--tmpfs` | `/run/eval:rw,noexec,nosuid,size=4m,mode=0700,uid=10001,gid=10001` | Diretório exclusivo do avaliador para `test_eval.py`, proxy e relatório JSON |
| `--tmpfs` | `/run/student:rw,noexec,nosuid,size=4m,mode=0700,uid=65534,gid=65534` | Diretório exclusivo do código do aluno |
| `--tmpfs` | `/tmp:rw,noexec,nosuid,size=16m,mode=1777` | Diretório temporário compartilhado com permissão restrita |

### Separação Multi-UID, IPC Tipado e Integridade do Relatório

1. **Supervisão (`sandbox_entry.py` — UID `10002`):** Lê o payload via `stdin`, cria um `socketpair(AF_UNIX, SOCK_STREAM)` anônimo e pipes unidirecionais para entregar o código do aluno e a suíte de testes sem passar segredos via `sys.argv` ou variáveis de ambiente. Inicia os processos filhos já com troca de privilégios (`os.setgroups([])`, `os.setresgid`, `os.setresuid`) e imediatamente rebaixa o próprio PID 1 de `0:0` para `10002:10002`, zerando suas capabilities efetivas.
2. **Worker do Aluno (`student_worker.py` — UID `65534`):** Executa em `/run/student` (`0700`), sem acesso de leitura a `/run/eval` (`0700` do UID `10001`) e sem acesso ao código de `test_eval.py`. Importa o módulo da submissão em processo isolado (`python -I`) e responde apenas por IPC JSON tipado (`ipc.py`, sem `pickle`).
3. **Avaliador e Proxy (`eval_runner.py` e `solution_proxy.py` — UID `10001`):** Executa o `pytest` em `/run/eval` (`0700`) com um módulo proxy `solution.py` conectado ao `socketpair`. O relatório `pytest-json-report` é gravado exclusivamente em `/run/eval/report-<token>.json` e devolvido ao supervisor via pipe privado (`result_w`), impedindo que `stdout` ou `os._exit(0)` do aluno forjem resultados.
4. **Verificação de Integridade no Host (`src/unicode/sandbox/runner.py`):** Antes de executar o container, `extract_expected_test_names` extrai via AST os nomes esperados de testes em `test_eval.py`. No retorno, `_parse_container_execution` exige que o conjunto de testes reportados coincida exatamente com a especificação da questão (rejeitando desvios com `IntegrityError`), trata `worker_exit_code` em `-9`/`137` como `oom` e remove o container no bloco `finally` com `docker rm -f <container_name>`.

---

## 3. Recuperação de Falhas (`recover_stale_attempts`)

Caso o processo do daemon sofra queda ou reinício entre a Fase A e a Fase C:
- Ao iniciar, o daemon invoca `recover_stale_attempts(conn)`.
- Tentativas presas em `status = 'running'` são marcadas como `status = 'error'` (`tests_total = 0`, `tests_passed = 0`, `finished_at = now()`), permanecendo contabilizadas.
- Se a tentativa recuperada for a 3ª tentativa (`number = 3`) de um sorteio ainda `pending`, o sorteio é atualizado para `state = 'exhausted'` (`points = 0`).

---

## 4. Feedback Sanitizado vs Diagnóstico do Professor

- **`attempts.output` (Banco de Dados):** Armazena o `diagnostic_output` completo (tracebacks curtos e erros de coleta) para consulta do professor e auditoria.
- **`StudentFeedback` (Retorno ao Aluno):** Contém exclusivamente `status`, `tests_total`, `tests_passed`, `attempt_number`, `attempts_remaining`, `assignment_state`, `points`, `first_failed_test` (apenas o nome da função de teste) e `error_category` (ex.: `SyntaxError`, `TimeoutError`, `MemoryError`), sem jamais expor o código ou valores dos asserts de `test_eval.py`.
