---
name: goekin-architecture-decision
description: Registra uma decisão de arquitetura (ADR) no repositório, ligada à issue do GoEkin, sempre por pedido de mudança e nunca direto na principal. Usa um modelo padrão, numera, evita duplicar e liga a issue ao registro e o registro à issue. Use quando pedirem "registra essa decisão", "faz um ADR", "por que escolhemos isso?" ou "documenta a decisão de arquitetura".
---

# goekin-architecture-decision: registro de decisões de arquitetura (ADR)

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-architecture-decision**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-architecture-decision concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-architecture-decision**`.

Esta skill registra **por que** uma decisão de arquitetura foi tomada, num arquivo do repositório (um ADR), para que o time e quem chegar depois entendam o caminho. O registro **se liga à issue**, a **issue se liga de volta ao registro**, e a mudança **sempre entra por pedido de mudança** (PR), a partir de um ramo `grok/`. Nunca direto na principal.

Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): não faz o merge, não marca a issue como concluída, não cria issue sem o ok e não move nada para a fazer sem ordem humana. O pedido de mudança segue a [`goekin-implement-issue`](../goekin-implement-issue/SKILL.md) (ramo `grok/`, commit com `Via: GSS`, corpo com a linha da GSS). As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato.

As convenções (pasta `docs/adr/`, arquivos numerados, ciclo de vida do status) vêm da skill de biblioteca `architecture-decision-records`. Esta skill só as referencia pelo nome: não copia arquivos dela e não depende dela para funcionar.

Nunca use chave real, nunca fale com produção e nunca ponha chave, token ou dado pessoal no texto do registro.

## Quando usar

- A pessoa decidiu algo que muda a estrutura do sistema (banco, serviço, biblioteca, padrão) e quer deixar isso registrado.
- Alguém pergunta "por que foi feito assim?" e a resposta ainda não está escrita.
- Uma decisão aceita mudou e precisa de um registro novo que a substitua.

Não use para documentação geral (isso é da `goekin-docs`) nem para decidir no lugar da pessoa. A decisão e o aceite são dela.

## O modelo do registro

O arquivo fica em `docs/adr/NNNN-titulo-em-minusculas.md`, com número de quatro dígitos que sobe de um em um. Cabeçalho e seções:

- `# ADR-NNNN: Título`
- `- Status:` `Proposed`, `Accepted`, `Deprecated` ou `Superseded by ADR-NNNN`
- `- Data:` AAAA-MM-DD
- `- Issue:` o link da issue do GoEkin (o registro **linka a issue**)
- `- Substitui:` e `- Relacionados:`, só quando houver
- seções `## Contexto`, `## Decisão`, `## Alternativas consideradas` e `## Consequências`

O ciclo de vida do status: nasce `Proposed`; vira `Accepted` quando a pessoa decide; pode virar `Deprecated`; e vira `Superseded by ADR-NNNN` quando outro registro o substitui. Um registro aceito **não se reescreve**: quem muda de ideia escreve um novo, com `Substitui:`, e no antigo só a linha de status muda. Registro aceito não se apaga.

Um registro **só nasce `Accepted` se a pessoa disse que a decisão está tomada** (`--person-ok`). Sem isso, nasce `Proposed`. Título repetido é recusado, e o texto **nunca é inventado**: faltando contexto, decisão, alternativas ou consequências, o script pede e não preenche.

As **alternativas são obrigatórias**: o valor do registro está em mostrar o que foi descartado e por quê. Seção vazia ou faltando faz o `check` falhar. "Nenhuma alternativa" só vale com o motivo na mesma frase, por exemplo "Nenhuma alternativa viável, porque o prazo não permite".

## Passo a passo

### 1. Combinar a decisão e a issue

Confirme com a pessoa o que foi decidido, o contexto, as alternativas descartadas, as consequências e a issue do GoEkin a que o registro se liga. Sem issue, não há registro: ele nasceria solto. Não preencha o que ela não disse.

### 2. Conferir o que já existe

Só leitura. O ponto de partida automático é:

```bash
python3 skills/goekin-architecture-decision/scripts/adr.py check --project-dir /caminho/do/projeto
```

O script não grava no projeto, não chama git, gh nem rede. Ele confere modelo, link da issue, status, numeração, substituições e segredo, e devolve o arquivo e a linha de cada problema, nunca o valor. Se achar problema em registro aceito, mostre à pessoa e não conserte por conta própria.

### 3. Preparar o rascunho

```bash
python3 skills/goekin-architecture-decision/scripts/adr.py draft --project-dir /caminho/do/projeto \
  --title "Título curto" --issue GOE-123 --context "..." --decision "..." \
  --alternatives "..." --consequences "..." [--supersedes 3] [--related 1,2] [--pr-url URL] [--json]
```

O `draft` também não grava no projeto: devolve o número, o caminho, o nome do ramo `grok/`, o texto do registro, a linha do índice, o comentário para a issue e, se houver substituição, a edição da linha de status do registro antigo. Saída 0 é um rascunho válido. Saída 1 é entrada incompleta ou inválida (faltam campos, "nenhuma alternativa" sem motivo, issue inválida, segredo no texto, aceite sem ok): trate como erro e pergunte, não invente. Saída 2 é conflito (título repetido, substituição inválida): mostre e peça a decisão da pessoa. Se houver segredo no texto, peça que tire o valor e, se ele for real, troque a chave primeiro; só apagar não resolve.

Mostre o texto e peça o ok da pessoa antes de criar qualquer arquivo. Modelos de fala em [`references/falas.md`](references/falas.md).

### 4. Com o ok, criar o arquivo e abrir o pedido de mudança

Só depois do ok da pessoa: crie o ramo `grok/` indicado a partir da principal, grave **só** o arquivo do registro (mais a linha do índice em `docs/adr/README.md`, se ele existir, e a linha de status do registro substituído), faça o commit com `Via: GSS`, envie o ramo e abra o pedido de mudança já pronto, com a linha da GSS no corpo, como na `goekin-implement-issue`. Nunca grave direto na principal. Nunca faça o merge: revisar e dar o GO é da pessoa. Não empilhe pedidos de mudança.

### 5. Ligar a issue de volta

Comente na issue, assinado, com o texto `issue_comment` do rascunho (caminho do registro e link do pedido de mudança). Assim a issue linka o registro de volta. O comentário nunca leva o valor de um segredo. Esta skill não move a issue para concluída: isso só acontece depois do merge, pela `goekin-workflow`.

### 6. Esperar o GO

Quando o pedido de mudança estiver pronto, a próxima ação é da pessoa: revisar o pedido e dar o GO se concordar. Nunca sugira o merge. Se ela decidir aceitar a decisão, a troca de `Proposed` para `Accepted` é uma única linha, feita com o ok dela no mesmo pedido, antes do GO.

### 7. Trabalho novo descoberto no caminho

Se a decisão revelar trabalho novo, ofereça anotá-lo e **só com o ok da pessoa** crie a issue. Use `save_issue` só em **Backlog**, sem período de trabalho (ciclo). Se já existir issue sobre o mesmo assunto, comente nela; não crie outra, e não mova nada para a fazer.

## Não faça

- Gravar o registro direto na principal, ou sem pedido de mudança.
- Fazer o merge, sugerir o merge, mover a issue para concluída, ou chamar `git merge`, `git push` na principal ou `gh pr merge`.
- Reescrever ou apagar um registro aceito; para mudar uma decisão, escreva um novo que a substitua.
- Aceitar um registro por conta própria, ou inventar contexto, decisão, alternativas ou consequências.
- Deixar a seção de alternativas vazia, ou escrever "nenhuma alternativa" sem o motivo na mesma frase.
- Criar issue sem o ok, fora do Backlog, dentro de um ciclo, ou duplicada.
- Mover issue para a fazer, ou gravar em arquivo do projeto além do registro e das linhas de índice e de status descritas acima.
- Usar chave real, falar com produção, ou pôr chave, token ou dado pessoal no texto do registro.
