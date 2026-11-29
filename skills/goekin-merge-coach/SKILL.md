---
name: goekin-merge-coach
description: Soma os pareceres da revisão, do teste e da checagem automática e diz, em uma frase, se a mudança está pronta para o GO ou ainda não — e o que falta. Quem decide é a pessoa, com o GO. Use quando pedirem "pode entrar?", "está pronto para o GO?", "dá para mergear?" ou depois do parecer de revisão, de teste e da goekin-guardrails.
---

# goekin-merge-coach: o parecer antes do GO

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-merge-coach**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-merge-coach concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-merge-coach**`.

Esta skill **não junta a mudança ao projeto, não publica e não marca a issue como concluída**. Ela só soma três resultados já existentes e devolve um parecer binário, em linguagem simples: **Pode** ou **Ainda não**, com o motivo. Quem dá o GO é a pessoa.

Os três resultados vêm da [`goekin-review-pr`](../goekin-review-pr/SKILL.md), da [`goekin-qa`](../goekin-qa/SKILL.md) e da [`goekin-guardrails`](../goekin-guardrails/SKILL.md). Esta skill não refaz o trabalho delas e não copia os arquivos da guardrails. Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): a issue permanece em **revisão** até a mudança fazer parte do projeto, e só então vai para concluída, por quem cuida do fluxo. As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ou a guardrails ainda não estiverem neste checkout, mantenha o mesmo contrato; não invente o resultado que falta.

## Quando usar

- A pessoa pergunta se a mudança está pronta para o GO, ou se "dá para mergear".
- A revisão, o teste e a checagem automática (quando existir) já têm parecer, e alguém precisa de uma resposta só, em uma frase.

Não use para revisar o código (isso é da `goekin-review-pr`), para testar a entrega (isso é da `goekin-qa`), para rodar a checagem de risco (isso é da `goekin-guardrails`) nem para cuidar da publicação ou do changelog (isso é da `goekin-release`).

## O parecer

A resposta é uma de duas, nunca um meio-termo escondido:

- **Pode:** a revisão recomendou seguir, o teste aprovou (ou aprovou com observações que não bloqueiam, e aí o parecer cita as notas) e a checagem automática não bloqueou. "Pode" cobre só a decisão sobre esta mudança; a publicação continua com a `goekin-release`. A última frase é sempre **"Revise e dê o GO"**.
- **Ainda não:** falta um dos três, a revisão pediu ajustes, o teste reprovou, ou a checagem automática bloqueou. Sem a guardrails no checkout, a checagem fica pendente e a resposta é **Ainda não**. A última frase é a correção, nunca o GO.

Prioridade do motivo, quando houver mais de um: primeiro o bloqueio da checagem automática, depois a reprovação do teste, depois o ajuste pedido na revisão, depois o que ainda estiver pendente.

Fale como a [`goekin-explain`](../goekin-explain/SKILL.md). Modelos estão em [`references/falas.md`](references/falas.md). Evite jargão: diga "autorização", "GO", "revisão", "teste" e "checagem automática". Nunca exponha chave, token ou dado pessoal.

## A guarda da fala: contrato gss-guard/1

Nenhuma fala desta skill sugere juntar a mudança ao projeto, com nenhuma palavra (mesclar, integrar, subir para a main, liberar a entrada, aprovar e publicar, land, ship, squash e as demais formas do contrato). Com "Pode", a última frase é "revise e dê o GO"; com "Ainda não", é a correção.

A regra vem do contrato **`gss-guard/1`** da `goekin-guardrails` (`skills/goekin-guardrails/scripts/gss_guard.py`). Esta skill carrega o módulo pelo nome, com `load_gss_guard()` em [`scripts/gss_guard_loader.py`](scripts/gss_guard_loader.py), e confere o contrato. Se a guardrails não estiver neste checkout, usa o fallback local do mesmo arquivo: mesmos nomes e formatos (`redact` devolve `[REDACTED:<família>]`, `check_speech` devolve `merge_suggestion`, `missing_go_action` ou `go_while_blocked`), mais restritivo, e avisa "gss-guard/1 não encontrado; usando fallback local". O fallback redige mais, nunca menos.

O `advise.py` passa toda fala pela guarda e se recusa a imprimir uma que a quebre. O motivo vindo da checagem e as notas do teste só entram na fala depois da redação de segredos e se não sugerirem juntar a mudança ao projeto.

## Contrato da goekin-guardrails (sem empilhar o PR)

Quando a skill estiver neste checkout, a checagem se roda assim:

```bash
python3 skills/goekin-guardrails/scripts/check_pr.py --repo-dir /caminho/do/repo --base main --json --has-pr
```

Contrato que esta skill consome, e só isso:

- saída 0: nada bloqueia; saída 2: há bloqueio; saída 1: erro ao rodar.
- com `--json`, o relatório tem `blocked` (verdadeiro ou falso) e `findings` (lista). Cada item pode ter `check`, `why` e `how`.
- o script **só lê**. Não precisa de `--dry-run`. Ele não grava no repositório.

Se a `goekin-guardrails` **não** estiver neste checkout, não invente o resultado e não copie `check_pr.py` nem a configuração dela para cá. Marque a checagem como pendente: o parecer fica **Ainda não**.

## Passo a passo

### 1. Reunir os três resultados

Leia o que já está na issue e no pedido de mudança:

- **Revisão** (`goekin-review-pr`): *pode seguir para QA* ou *precisa de ajustes*. Se ainda não houver parecer, fica pendente.
- **Teste** (`goekin-qa`): *aprovado*, *aprovado com ressalvas* ou *reprovado*. Se ainda não houver veredito, fica pendente. Com ressalvas, guarde as notas para citar.
- **Checagem automática** (`goekin-guardrails`): rode o `check_pr.py` como no contrato acima, se a skill estiver no checkout, e use o JSON. Se a skill não estiver, ou se o relatório não puder ser lido, a checagem fica pendente.

Não refaça a revisão nem a suíte. Não altere o código do pedido.

### 2. Montar o parecer

Some os três resultados com o script desta skill. Ele **só lê** as entradas e escreve a resposta na saída padrão. Não grava nada no repositório em revisão, não chama git e não chama gh.

```bash
python3 skills/goekin-merge-coach/scripts/advise.py \
  --review pode_seguir_para_qa \
  --qa aprovado_com_ressalvas \
  --qa-notes "as notas do teste" \
  --guardrails /caminho/do/relatorio.json
```

Valores aceitos:

- `--review`: `pode_seguir_para_qa`, `precisa_de_ajustes` ou `pendente`.
- `--qa`: `aprovado`, `aprovado_com_ressalvas`, `reprovado` ou `pendente`. `--qa-notes` traz as notas do aprovado com ressalvas.
- `--guardrails`: arquivo JSON no contrato da guardrails. Sem arquivo, use `--guardrails-status ok`, `bloqueado` ou `pendente`. Sem os dois, a checagem é tratada como pendente (o parecer não vira "Pode" no silêncio).

A saída 0 é **Pode**. A saída 2 é **Ainda não**. A saída 1 é entrada inválida (arquivo ausente ou malformado, valor fora da lista) ou fala recusada pela guarda: trate como erro, não como "Pode". Com `--json`, a mesma decisão vem em `verdict`, `reason`, `action` e `text`.

### 3. Falar com a pessoa

Use o texto do script (ou o equivalente em [`references/falas.md`](references/falas.md)). Uma resposta binária, com o motivo, e uma próxima ação.

- Se for **Pode**: termine com "Revise e dê o GO, se concordar." A decisão é da pessoa.
- Se for **Ainda não**: diga o que falta e termine com a correção.

### 4. Registrar, se o fluxo pedir

Se a pessoa pedir para anotar, ou se o fluxo da issue exigir registro, deixe um comentário assinado com o parecer e o motivo. A issue permanece em **revisão**.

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
- "Pode" só sai quando os três resultados estão de acordo, e a última frase é "revise e dê o GO".
- Nada nesta skill grava no repositório em revisão, chama git ou gh, ou mexe no estado da issue.
- A `goekin-guardrails` é referenciada pelo nome e pelo contrato, com fallback se ela não estiver no checkout. Os arquivos dela não vêm neste PR.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-merge-coach/tests -v
python3 skills/goekin-merge-coach/scripts/check_skill.py
python3 skills/goekin-merge-coach/tests/sabotage.py
```
