# 09 · Segurança do Painel Web e da API

**Contexto geral:** Controle de exposição pública das rotas de documentação da API e armazenamento da credencial administrativa no navegador.
**Prioridade do pacote:** Média

---

## [ ] DEF-015B · Documentação interativa (`/api/docs`) e esquema OpenAPI (`/api/openapi.json`) expostos sem autenticação

- **Tipo / Severidade:** Defeito · Média
- **Contexto:** Acesso HTTP externo às rotas de documentação automática da API web.
- **Passos para reproduzir:**
  1. Sem enviar qualquer credencial de autenticação, realizar requisições `GET /api/docs` e `GET /api/openapi.json`.
- **Comportamento obtido:** Ambas as rotas respondem `HTTP 200 OK` publicamente, expondo todos os endpoints administrativos, parâmetros e modelos de dados a usuários não autenticados.
- **Comportamento esperado:** As rotas de documentação e especificação da API devem exigir autenticação administrativa ou ficar desabilitadas em ambiente padrão/produção.

---

## [ ] MEL-002 · Credencial administrativa armazenada em Base64 reversível no `sessionStorage`

- **Tipo / Severidade:** Melhoria · Baixa
- **Contexto:** Persistência da sessão autenticada do professor no navegador após login em `/login`.
- **Passos para reproduzir:**
  1. Realizar login válido no painel web como professor.
  2. Inspecionar o `sessionStorage` da aba nas ferramentas de desenvolvedor do navegador.
- **Comportamento obtido:** O token de autenticação Basic Auth (`usuario:senha` codificado em Base64) fica gravado em texto facilmente reversível via JavaScript no `sessionStorage`.
- **Comportamento esperado:** Avaliar um mecanismo de sessão mais seguro para o painel web (como cookie `HttpOnly` com expiração ou token de sessão opaco/temporário), evitando manter a senha original reversível acessível via script no navegador.
