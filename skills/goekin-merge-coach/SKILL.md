---
name: goekin-merge-coach
description: Junta os pareceres da revisão, do teste e da checagem automática e diz, em uma frase, se a mudança pode entrar no projeto ou ainda não — e o que falta. A decisão de entrar continua com a pessoa. Use quando pedirem "pode entrar?", "está pronto para o GO?", "dá para mergear?" ou depois do parecer de revisão, de teste e da goekin-guardrails.
---

# goekin-merge-coach: o parecer de entrar no projeto

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-merge-coach**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-merge-coach concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-merge-coach**`.

Esta skill **não entra no projeto, não publica e não marca a issue como concluída**. Ela só junta três resultados já existentes e devolve um parecer binário, em linguagem simples: **Pode** ou **Ainda não**, com o motivo. Quem autoriza a entrada (o GO) é a pessoa.

Os três resultados vêm da [`goekin-review-pr`](../goekin-review-pr/SKILL.md), da [`goekin-qa`](../goekin-qa/SKILL.md) e da [`goekin-guardrails`](../goekin-guardrails/SKILL.md). Esta skill não refaz o trabalho delas e não copia os arquivos da guardrails. Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): a issue permanece em **revisão** até o merge, e **concluída** só depois do merge. As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ou a guardrails ainda não estiverem neste checkout, mantenha o mesmo contrato; não invente o resultado que falta.

## Quando usar

- A pessoa pergunta se a mudança pode entrar no projeto, se está pronta para o GO, ou se "dá para mergear".
- A revisão, o teste e a checagem automática (quando existir) já têm parecer, e alguém precisa de uma resposta só, em uma frase.

Não use para revisar o código (isso é da `goekin-review-pr`), para testar a entrega (isso é da `goekin-qa`), para rodar a checagem de risco (isso é da `goekin-guardrails`) nem para publicar ou escrever o changelog (isso é da `goekin-release`).

## O parecer

A resposta é uma de duas, nunca um meio-termo escondido:

- **Pode:** a revisão recomendou seguir, o teste aprovou (ou aprovou com observações que não bloqueiam) e a checagem automática não bloqueou. O texto pede a autorização da pessoa. Não diga para entrar no projeto agora.
- **Ainda não:** falta um dos três, a revisão pediu ajustes, o teste reprovou, ou a checagem automática bloqueou. O texto diz o que falta e a próxima ação.

Prioridade do motivo, quando houver mais de um: primeiro o bloqueio da checagem automática, depois a reprovação do teste, depois o ajuste pedido na revisão, depois o que ainda estiver pendente.

Fale como a [`goekin-explain`](../goekin-explain/SKILL.md). Modelos estão em [`references/falas.md`](references/falas.md). Evite jargão: diga "entrar no projeto", "autorização", "revisão", "teste" e "checagem automática" — não "merge", "PR" ou "CI". Nunca exponha chave, token ou dado pessoal.

## Contrato da goekin-guardrails (sem empilhar o PR)

Quando a skill estiver neste checkout, a checagem se roda assim:

```bash
python3 skills/goekin-guardrails/scripts/check_pr.py --repo-dir /caminho/do/repo --base main --json
```

Contrato que esta skill consome, e só isso:

- saída 0: nada bloqueia; saída 2: há bloqueio; saída 1: erro ao rodar.
- com `--json`, o relatório tem `blocked` (verdadeiro ou falso) e `findings` (lista). Cada item pode ter `check`, `why` e `how`.
- o script **só lê**. Não precisa de `--dry-run`. Ele não grava no repositório e não faz merge.

Se a `goekin-guardrails` **não** estiver neste checkout, não invente o resultado e não copie `check_pr.py` nem a configuração dela para cá. Marque a checagem como pendente: o parecer fica **Ainda não**.

## Passo a passo

### 1. Juntar os três resultados

Leia o que já está na issue e no pedido de mudança:

- **Revisão** (`goekin-review-pr`): *pode seguir para QA* ou *precisa de ajustes*. Se ainda não houver parecer, fica pendente.
- **Teste** (`goekin-qa`): *aprovado*, *aprovado com ressalvas* ou *reprovado*. Se ainda não houver veredito, fica pendente.
- **Checagem automática** (`goekin-guardrails`): rode o `check_pr.py` como no contrato acima, se a skill estiver no checkout, e use o JSON. Se a skill não estiver, ou se o relatório não puder ser lido, a checagem fica pendente.

Não refaça a revisão nem a suíte. Não altere o código do pedido.

### 2. Montar o parecer

Some os três resultados com o script desta skill. Ele **só lê** as entradas e escreve a resposta na saída padrão. Não grava nada no repositório em revisão. Não chama `git merge`, `git push` nem `gh pr merge`.

```bash
python3 skills/goekin-merge-coach/scripts/advise.py \
  --review pode_seguir_para_qa \
  --qa aprovado \
  --guardrails /caminho/do/relatorio.json
```

Valores aceitos:

- `--review`: `pode_seguir_para_qa`, `precisa_de_ajustes` ou `pendente`.
- `--qa`: `aprovado`, `aprovado_com_ressalvas`, `reprovado` ou `pendente`.
- `--guardrails`: arquivo JSON no contrato da guardrails. Sem arquivo, use `--guardrails-status ok`, `bloqueado` ou `pendente`. Sem os dois, a checagem é tratada como pendente (o parecer não vira "Pode" no silêncio).

A saída 0 é **Pode**. A saída 2 é **Ainda não**. A saída 1 é entrada inválida (arquivo ausente ou malformado, valor fora da lista): trate como erro, não como "Pode". Com `--json`, a mesma decisão vem em `verdict`, `reason`, `action` e `text`.

### 3. Falar com a pessoa

Use o texto do script (ou o equivalente em [`references/falas.md`](references/falas.md)). Uma resposta binária, com o motivo, e uma próxima ação.

- Se for **Pode**: peça a autorização. A entrada no projeto só acontece com o GO da pessoa. Não entre no projeto, não publique e não marque a issue como concluída.
- Se for **Ainda não**: diga o que falta. Não entre no projeto mesmo assim.

### 4. Registrar, se o fluxo pedir

Se a pessoa pedir para anotar, ou se o fluxo da issue exigir registro, deixe um comentário assinado com o parecer e o motivo. A issue permanece em **revisão**. Não a mova para concluída.

## Não faça

- Entrar no projeto, fazer merge, publicar, fazer deploy ou chamar `git merge`, `git push` ou `gh pr merge`.
- Marcar a issue como concluída, ou movê-la para concluída, antes do merge.
- Aprovar o pedido no GitHub, ou alterar o código por conta própria.
- Inventar o resultado da revisão, do teste ou da checagem automática.
- Copiar os arquivos da `goekin-guardrails` para esta skill.
- Expor chave, token ou dado pessoal.
- Ligar flag ou fazer deploy.

## Critérios de pronto

- O parecer é binário (Pode / Ainda não), com um motivo e uma próxima ação, em linguagem simples.
- "Pode" só sai quando os três resultados estão de acordo, e o texto pede a autorização da pessoa.
- Nada nesta skill entra no projeto, publica, marca a issue como concluída ou grava no repositório em revisão.
- A `goekin-guardrails` é referenciada pelo nome e pelo contrato, com fallback se ela não estiver no checkout. Os arquivos dela não vêm neste PR.
