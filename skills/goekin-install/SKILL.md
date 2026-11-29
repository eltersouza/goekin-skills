---
name: goekin-install
description: Instala, atualiza ou desinstala a Goekin's Skills Suite (GSS) no projeto, escrevendo um bloco idempotente em AGENTS.md e em CLAUDE.md, sem apagar o que já existe e sem gravar chaves. Use quando pedirem para instalar a GSS, colocar as skills do GoEkin no projeto, atualizar ou remover o bloco da suíte, ou configurar o AGENTS.md e o CLAUDE.md para os agentes seguirem a GSS.
---

# goekin-install: instalar a GSS no projeto

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-install**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-install concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-install**`.

Esta skill deixa a GSS à mão em todas as atividades do projeto: depois da instalação, o agente carrega a skill que se aplica, sem a pessoa precisar chamar uma por uma. Ela escreve **nos dois** arquivos, `AGENTS.md` (Cursor, Grok Bot e outros agentes que leem esse arquivo) e `CLAUDE.md` (Claude Code). O "cloud.md" citado na origem desta skill é o `CLAUDE.md`; não crie nem edite um arquivo chamado `cloud.md`.

## Quando usar

- A pessoa pede para instalar a GSS, as skills do GoEkin, ou o fluxo do GoEkin no repositório.
- A pessoa pede para atualizar ou desinstalar o bloco da GSS.
- Não use esta skill para decidir se o GoEkin é o gestor único ou principal do projeto: isso continua com a [`goekin-workflow`](../goekin-workflow/SKILL.md), que pergunta uma vez se a regra ainda não existe. Este instalador não escreve a seção `## GoEkin`.

## Antes de editar

1. Confirme o diretório raiz do projeto (onde devem ficar o `AGENTS.md` e o `CLAUDE.md`).
2. **Rode o script** desta skill; não edite os arquivos à mão se o script puder rodar. Ele é idempotente, preserva o que já existe e recusa gravar se os marcadores estiverem desbalanceados ou duplicados.
3. Nunca escreva chave, token ou segredo nos arquivos. A chave do GoEkin vem da variável de ambiente `GOEKIN_API_KEY`. O script não lê essa variável e não a interpola no bloco.

O script está em `scripts/install_gss.py`, ao lado desta skill. O modelo do bloco está em `references/gss-block.md`.

## Passo a passo

### 1. Instalar ou atualizar

Na raiz do repositório de skills (ou passando o caminho completo do script):

```bash
python3 skills/goekin-install/scripts/install_gss.py install --project-dir /caminho/do/projeto
```

- Se o arquivo não existe, o script o cria só com o bloco da GSS.
- Se o arquivo já existe e não tem o bloco, o script acrescenta o bloco no fim e preserva o restante.
- Se o bloco já está lá com a mesma versão, nada muda (pode rodar duas vezes).
- Se o bloco está com outra versão, o script só troca o trecho entre `<!-- GSS:START -->` e `<!-- GSS:END -->`.

A versão gravada é a tag de git, quando houver uma no commit da fonte; caso contrário, é o commit (`commit <sha>`). O versionamento oficial por tags ainda será definido.

Mostre à pessoa o que mudou (criar, acrescentar, atualizar ou já estava em dia) e a versão instalada.

### 2. Conferir

```bash
python3 skills/goekin-install/scripts/install_gss.py status --project-dir /caminho/do/projeto
```

Os dois arquivos devem ter exatamente um bloco da GSS, com a mesma versão. O restante do conteúdo original permanece.

### 3. Desinstalar

Só com pedido explícito para desinstalar ou remover a GSS do projeto:

```bash
python3 skills/goekin-install/scripts/install_gss.py uninstall --project-dir /caminho/do/projeto
```

O script remove só o bloco. Se o arquivo tinha apenas o bloco da GSS, ele é apagado. O restante do projeto não é tocado.

### 4. Se o script não puder rodar

Edite `AGENTS.md` e `CLAUDE.md` com as mesmas regras: copie o modelo em `references/gss-block.md`, preencha versão, SHA e URL da fonte, use os marcadores em linhas próprias, não duplique o bloco, não apague o que já existe e não grave chaves. Prefira o script sempre que ele estiver disponível.

`--dry-run` mostra o que mudaria, sem gravar.

## Depois da instalação

- As skills passam a valer no projeto à medida que a pessoa interage com o agente. Comece pelo [`goekin-workflow`](../goekin-workflow/SKILL.md) quando o trabalho for de uma issue do GoEkin.
- Se o projeto ainda não tem a seção `## GoEkin`, a `goekin-workflow` pergunta se deve registrá-la (gestor único, principal, ou nenhuma regra por enquanto). Não antecipe essa pergunta aqui.
- Atualizar é rodar de novo o `install`. Desinstalar é o comando `uninstall`, ou apagar o trecho entre os marcadores nos dois arquivos.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-install/tests -v
```

## Não faça

- Escrever só em um dos dois arquivos, ou criar um `cloud.md` no lugar do `CLAUDE.md`.
- Duplicar o bloco ou reescrever o arquivo inteiro.
- Gravar `GOEKIN_API_KEY`, token ou qualquer segredo no `AGENTS.md`, no `CLAUDE.md` ou no output.
- Alterar outras skills do repositório só para instalar a suíte num projeto.
- Fazer merge ou mover issue para concluída: isso não é trabalho desta skill.
