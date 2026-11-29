---
name: goekin-guardrails
description: Antes do merge, corre uma checagem automática que bloqueia segredo no código, proposta de mudança sem teste e mudança grande sem revisão, explica cada bloqueio em linguagem simples e só recomenda — nunca faz o merge. Use quando pedirem "pode entrar no projeto?", "está seguro?", "checa antes do merge", ou quando a pessoa estiver prestes a autorizar a entrada de uma mudança.
---

# goekin-guardrails: checagem antes de entrar no projeto

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-guardrails**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-guardrails concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-guardrails**`.

Esta skill é a rede de segurança do iniciante antes da mudança entrar no projeto. Ela **só recomenda**. Quem autoriza é a pessoa, e **ninguém** (nem esta skill, nem a [`goekin-review-pr`](../goekin-review-pr/SKILL.md), nem a [`goekin-qa`](../goekin-qa/SKILL.md)) faz o merge sozinho. Isso vale junto com a [`goekin-workflow`](../goekin-workflow/SKILL.md).

A [`goekin-review-pr`](../goekin-review-pr/SKILL.md) revisa o pedido e os critérios de aceite. Esta skill não substitui essa revisão: ela checa três riscos concretos, de forma automática, e explica o resultado em linguagem simples.

## Quando usar

- A pessoa pergunta se a mudança pode entrar no projeto, se está segura, ou pede uma checagem antes de autorizar.
- Depois de um parecer de teste favorável, antes do GO.

Não use para revisar critérios de aceite (isso é da `goekin-review-pr`) nem para rodar a suíte de testes do produto (isso é da `goekin-qa`). Não use para fazer o merge.

## Como falar o resultado

Cada bloqueio diz **o porquê** e **como resolver**, em linguagem simples. Para isso, siga o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, e uma única próxima ação no fechamento, endereçada à pessoa. Se a `goekin-explain` ainda não estiver neste checkout, mantenha o mesmo contrato.

**Nunca** escreva o valor de um segredo na conversa, no comentário, no log ou no relatório. Diga só o arquivo e, se possível, a linha.

Modelos de fala estão em [`references/falas.md`](references/falas.md).

## As checagens

A lista é configurável e vem com padrões seguros em [`references/defaults.json`](references/defaults.json):

| Checagem | Padrão seguro | O que bloqueia |
|---|---|---|
| `secrets` | ligada | A mudança introduz uma chave, token ou senha no código |
| `tests` | ligada | A mudança altera código e não traz nenhum teste |
| `large_change` | ligada, 400 linhas ou 15 arquivos | A mudança é grande e ainda não teve revisão de outra pessoa |

O projeto pode ajustar os números ou desligar uma checagem num arquivo `.goekin/guardrails.json` na raiz, ou com `--config`. Desligar a checagem de segredos é possível, mas a skill deve avisar a pessoa que essa rede foi desligada. Apertar os limites (menos linhas, mais padrões) é sempre aceitável.

## Passo a passo

### 1. Rodar o script

Na raiz do repositório de skills, apontando para o projeto e a base da proposta (em geral `main`):

```bash
python3 skills/goekin-guardrails/scripts/check_pr.py --repo-dir /caminho/do/projeto --base main
```

Se já existir uma proposta de mudança (PR) aberta, passe `--has-pr`. Se alguém já tiver revisado, passe `--reviews 1` (ou o número certo); se não souber, deixe `0`. `--json` imprime o relatório em JSON, com a próxima ação em `next_action`. `--dry-run` não existe: o script **só lê**.

### 2. Ler o relatório, sem vazar segredo

O script sai com código 0 se nada bloqueia, e 2 se há bloqueio. Cada bloqueio traz o porquê e como resolver, já em linguagem simples, **sem o valor** de nenhum segredo.

### 3. Falar com a pessoa

- Se houver bloqueio: mostre cada um (porquê + como resolver) e feche com **uma** próxima ação (a mais urgente; segredo vem primeiro).
- Se não houver bloqueio e houver PR: diga que a checagem automática não encontrou esses três riscos, que a decisão continua sendo dela, e feche **sempre** com "revise e dê o GO".
- Se não houver bloqueio e ainda não houver PR: feche pedindo para abrir a proposta de mudança e, com ela aberta, "revise e dê o GO".
- Em nenhum ramo (nem no genérico, nem no "deu tudo certo") a fala sugere juntar a mudança ao projeto, com qualquer palavra: a guarda `check_speech` do contrato abaixo confere isso, e o script se recusa a imprimir uma fala que quebre a guarda.

Se ela pedir registro, comente na issue, assinado, só o resumo (bloqueado ou não, e os bloqueios, sem valores).

## Contrato compartilhado: `gss-guard/1`

Esta skill é a fonte de duas regras que valem para toda a GSS. Elas ficam num módulo único, [`scripts/gss_guard.py`](scripts/gss_guard.py), que as outras skills usam **por nome e contrato**, com fallback. O contrato completo (funções, formatos, saída da CLI e como fazer o fallback) está no [`README.md`](README.md) desta skill.

- **Segredos por família**, não por exemplo isolado: `SECRET_FAMILIES`, `find_secrets(text)` (diz a família e a linha, nunca o valor) e `redact(text)`, que troca o valor por `[REDACTED:<família>]`. Cobre JWT, Slack (`xox[abprs]-`), OpenAI (`sk-proj-`, `sk-`), GitHub (`github_pat_`, `gh[pousr]_`), Stripe (`sk_`/`rk_` live e test, `whsec_`), `Authorization: Bearer`, senha em endereço (`scheme://user:senha@host`), chave secreta em variável pública (`NEXT_PUBLIC_*_SECRET_KEY` e afins), `gk_`, `sb_secret_`, chave da AWS, chave privada e senha atribuída sem aspas.
- **Guarda de merge pela ação, não pela palavra**: `MERGE_SYNONYMS` (português e inglês, com conjugações: mesclar, integrar, juntar, entrar no projeto, entrar na main, subir para a main, autorizar a entrada, aprovar e publicar, merge, land, ship, squash, rebase-and-merge e outros), `find_merge_suggestions(text)` e `check_speech(text, has_pr=..., blocked=...)`. Com PR e sem bloqueio, a última frase tem de ser `GO_ACTION` = "revise e dê o GO"; com bloqueio, é a correção, nunca o GO.

## Não faça

- Fazer merge, aprovar a proposta ou mover a issue para concluída.
- Sugerir, com qualquer palavra, que a mudança seja juntada ao projeto. Com PR, a ação é sempre "revise e dê o GO".
- Imprimir, colar ou commitar o valor de um segredo encontrado.
- Inventar um bloqueio que o script não apontou, nem ignorar um bloqueio de segredo.
- Empilhar, neste PR, os arquivos da `goekin-explain` ou de outras skills ainda em PR.
- Substituir a `goekin-review-pr` ou a `goekin-qa`.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-guardrails/tests -v
python3 skills/goekin-guardrails/tests/sabotage.py
```

O `sabotage.py` aplica, uma de cada vez e numa cópia temporária, as sabotagens da skill (cada família removida, cada sinônimo removido, a redação que ecoa o valor, a exigência do GO removida e as da checagem) e confere que a suíte pega todas.
