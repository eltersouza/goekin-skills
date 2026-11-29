---
name: goekin-guardrails
description: Antes do GO, corre uma checagem automática que bloqueia segredo no código, proposta de mudança sem teste e mudança grande sem revisão, explica cada bloqueio em linguagem simples e só recomenda (nunca faz o merge). Use quando pedirem "pode entrar no projeto?", "está seguro?", "checa antes do merge", ou quando a pessoa estiver prestes a dar o GO numa mudança.
---

# goekin-guardrails: checagem antes do GO

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-guardrails**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-guardrails concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-guardrails**`.

Esta skill é a rede de segurança do iniciante antes do GO. Ela **só recomenda**. Quem decide é a pessoa, e **ninguém** (nem esta skill, nem a [`goekin-review-pr`](../goekin-review-pr/SKILL.md), nem a [`goekin-qa`](../goekin-qa/SKILL.md)) toma essa decisão sozinho. Isso vale junto com a [`goekin-workflow`](../goekin-workflow/SKILL.md).

A [`goekin-review-pr`](../goekin-review-pr/SKILL.md) revisa o pedido e os critérios de aceite. Esta skill não substitui essa revisão: ela checa três riscos concretos, de forma automática, e explica o resultado em linguagem simples.

## Quando usar

- A pessoa pergunta se a mudança está pronta, se está segura, ou pede uma checagem antes de dar o GO.
- Depois de um parecer de teste favorável, antes do GO.

Não use para revisar critérios de aceite (isso é da `goekin-review-pr`) nem para rodar a suíte de testes do produto (isso é da `goekin-qa`).

## Como falar o resultado

Cada bloqueio diz **o porquê** e **como resolver**, em linguagem simples. Para isso, siga o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, e uma única próxima ação no fechamento, endereçada à pessoa. Se a `goekin-explain` ainda não estiver neste checkout, mantenha o mesmo contrato.

**Nunca** escreva o valor de um segredo na conversa, no comentário, no log ou no relatório. Diga só o arquivo e, se possível, a linha.

A última frase é sempre um dos textos fixos da lista fechada de ações do contrato `gss-guard/2` (abaixo). Modelos de fala estão em [`references/falas.md`](references/falas.md).

## As checagens

A lista é configurável e vem com padrões seguros em [`references/defaults.json`](references/defaults.json):

| Checagem | Padrão seguro | O que bloqueia |
|---|---|---|
| `secrets` | ligada | A mudança introduz uma chave, token ou senha no código (inclusive em pasta de teste) |
| `tests` | ligada | A mudança altera código e não traz nenhum teste |
| `large_change` | ligada, 400 linhas ou 15 arquivos | A mudança é grande e ainda não teve revisão de outra pessoa |

O projeto pode ajustar os números ou desligar uma checagem num arquivo `.goekin/guardrails.json` na raiz, ou com `--config`. Desligar a checagem de segredos é possível, mas a skill deve avisar a pessoa que essa rede foi desligada. Apertar os limites (menos linhas, mais padrões) é sempre aceitável.

## Passo a passo

### 1. Rodar o script

Na raiz do repositório de skills, apontando para o projeto e a base da proposta (em geral `main`):

```bash
python3 skills/goekin-guardrails/scripts/check_pr.py --repo-dir /caminho/do/projeto --base main
```

Se já existir uma proposta de mudança (PR) aberta, passe `--has-pr`. Se alguém já tiver revisado, passe `--reviews 1` (ou o número certo); se não souber, deixe `0`. `--json` imprime o relatório em JSON, com a próxima ação em `next_action_id` (id da lista fechada) e `next_action` (o texto fixo). `--dry-run` não existe: o script **só lê**.

### 2. Ler o relatório, sem vazar segredo

O script sai com código 0 se nada bloqueia, e 2 se há bloqueio. Cada bloqueio traz o porquê e como resolver, já em linguagem simples, **sem o valor** de nenhum segredo. Se a linha tiver cara de exemplo (`todo`, `$`, `example`), o achado continua valendo; o relatório só avisa que a linha parece exemplo.

### 3. Falar com a pessoa

A fala termina numa ação da lista fechada, escolhida pelo estado:

| Estado | Ação final (id) |
|---|---|
| Bloqueio, e o mais urgente é segredo | `rotate_key` |
| Bloqueio por outro motivo | `fix` |
| Sem bloqueio, com PR | `review_and_go` ("revise e dê o GO") |
| Sem bloqueio, sem PR | `wait` |

Com bloqueio, a ação é a correção: pedir o GO ali é erro. Mostre cada bloqueio (porquê + como resolver) e feche com o texto fixo da ação, sem trocar palavras. O script monta a fala com `compose_speech` e se recusa a imprimir uma fala que fuja da lista.

Se ela pedir registro, comente na issue, assinado, só o resumo (bloqueado ou não, e os bloqueios, sem valores).

## Contrato compartilhado: `gss-guard/2`

Esta skill é a fonte de duas regras que valem para toda a GSS. Elas ficam num módulo único, [`scripts/gss_guard.py`](scripts/gss_guard.py), que as outras skills usam **por nome e contrato**, com o carregador de referência [`references/gss_guard_loader.py`](references/gss_guard_loader.py) e fallback. O contrato completo está no [`README.md`](README.md) desta skill.

- **Garantia: a ação final vem de uma lista fechada.** `FinalAction` (enum fechado) e `FINAL_ACTION_TEMPLATES` (um texto fixo por ação): revise e dê o GO, corrigir, pedir ok para mover para Todo, pedir ok para criar issue em Backlog, trocar a chave e esperar. `compose_speech` só aceita um membro do enum, nunca texto livre; `check_speech` confere a fala pronta.
- **Segredos por família**: `SECRET_FAMILIES`, `find_secrets(text)` (diz a família, a linha e a confiança, nunca o valor) e `redact(text)`, que troca o valor por `[REDACTED:<família>]`.
- **Melhor esforço: lint de sinônimos.** `find_merge_suggestions` e `lint_document` procuram formas de sugerir `merge` nas falas, neste SKILL.md e no README. O lint **não é garantia**; a garantia é a lista fechada.

## Não faça

- Fazer merge, aprovar a proposta ou mover a issue para concluída.
- Sugerir, com qualquer palavra, que a mudança seja juntada ao projeto. Com PR e sem bloqueio, a ação é sempre "revise e dê o GO".
- Escrever a última frase à mão, fora dos textos fixos da lista.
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

O `sabotage.py` aplica, uma de cada vez e numa cópia temporária, as sabotagens da skill (ação da lista removida ou acrescentada, `merge` num texto fixo, cada família e sinônimo removidos, o "no" de volta às negações, a dupla negação liberada, cada formato de senha, o pulo de linha por placeholder, o carregador sem `try/except`, o fallback mais fraco e as da checagem) e confere que a suíte pega todas.
