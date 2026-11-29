<!-- GSS:START -->
## Goekin's Skills Suite (GSS)

Este projeto usa a [Goekin's Skills Suite (GSS)](https://goekin.com), suíte de skills do [GoEkin](https://goekin.com) para agentes de LLM.

- **Versão instalada:** {{VERSION}}
- **Fonte:** {{SOURCE_URL}} (commit `{{SOURCE_SHA}}`)

### O que o agente deve fazer

- Antes de qualquer ação específica, carregue a skill da GSS que se aplica. O índice está no README da fonte. Não espere a pessoa chamar a skill pelo nome.
- Siga a skill `goekin-workflow` (status, comentários assinados, branch e PR).
- A chave do GoEkin vem da variável de ambiente `GOEKIN_API_KEY`. Nunca escreva chave, token ou segredo em arquivo, log, comentário, commit ou mensagem.

### Atualizar ou desinstalar

- **Atualizar:** rode de novo a skill `goekin-install` neste projeto. Ela substitui somente este bloco e preserva o restante do arquivo.
- **Desinstalar:** rode a skill `goekin-install` pedindo para desinstalar, ou apague exatamente o trecho entre `<!-- GSS:START -->` e `<!-- GSS:END -->` (inclusive) neste arquivo e no outro (`AGENTS.md` ou `CLAUDE.md`).

O versionamento oficial por tags ainda será definido; até lá, a versão é o commit da fonte.
<!-- GSS:END -->
