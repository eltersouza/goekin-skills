---
name: goekin-explain
description: Traduz issue, PR, veredito de QA ou burn-down de ciclo do GoEkin e do GitHub para linguagem leiga, em até 5 frases, e termina com uma única próxima ação. Use quando pedirem para explicar uma tarefa, um parecer de teste, uma proposta de mudança ou como está o período de trabalho, ou quando outra skill da GSS (por exemplo a de onboarding) precisar falar com alguém não técnico. Também use quando a pessoa perguntar "o que aconteceu?" ou "o que eu faço agora?".
---

# goekin-explain: traduz para linguagem leiga

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-explain**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-explain concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Se outra skill chamar esta no meio do trabalho, anuncie a troca: `GSS · <skill anterior> concluída. Próxima: goekin-explain`.
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-explain**`.

Esta skill não muda status, não abre PR e não faz merge. Ela só explica. Outras skills da GSS devem usá-la quando a pessoa precisar da versão leiga da saída (é o caso previsto da onboarding). Esta skill não altera aquelas; elas passam a apontar para cá quando forem atualizadas.

## Quando usar

- A pessoa pede para explicar uma issue, uma proposta de mudança, um veredito de teste ou o andamento do período de trabalho.
- A pessoa pergunta o que aconteceu ou o que ela faz agora, diante de um desses artefatos.
- Outra skill precisa falar com alguém não técnico.

Não use para planejar, implementar, testar ou acompanhar o ciclo: nesses casos use a skill própria e, se a pessoa for leiga, traduza o resultado com esta.

## O contrato da explicação

Toda resposta desta skill — e toda saída leiga que outra skill montar a partir dela — segue estas regras:

1. **Até 5 frases.** Sem lista, tabela ou título no bloco leigo. Detalhes técnicos ficam de fora; só entre se a pessoa pedir depois.
2. **Sem jargão.** Diga em português o que a coisa faz na vida da pessoa. Se um termo técnico for inevitável, troque-o pela forma leiga da tabela abaixo; não o deixe passar.
3. **Duas perguntas, nesta ordem:** o que aconteceu (as primeiras frases) e o que a pessoa faz agora (a **última** frase).
4. **Uma única próxima ação**, na última frase, concreta e endereçada à pessoa. Não ofereça um menu de opções, não peça duas coisas, não diga o que o agente vai fazer no lugar dela.

A tabela de jargão e os exemplos canônicos estão em [`references/jargon.md`](references/jargon.md) e [`references/examples.md`](references/examples.md). Leia os exemplos antes de escrever a primeira explicação nesta conversa.

## Como obter o artefato

Não invente estado, número nem parecer. Se o artefato não veio no pedido, leia-o:

| Tipo | Onde ler |
|---|---|
| Issue | `get_issue` e `list_comments` |
| Proposta de mudança (PR) | O PR no GitHub (título, estado, se a verificação automática passou, se já pode entrar no projeto) e a issue ligada, se houver |
| Veredito | O comentário de QA na issue (`list_comments`), com o parecer e o que foi testado |
| Ciclo / burn-down | `get_cycle` com `current` e as issues do ciclo (`list_issues` com `cycle: "current"`). Se a [`goekin-monitor-cycle`](../goekin-monitor-cycle/SKILL.md) já tiver um diagnóstico, traduza-o; não refaça a conta sem necessidade |

Se faltar um dado essencial para a próxima ação, faça **uma** pergunta e só então explique. Não complete o buraco com suposição.

## Como escolher a próxima ação

A ação é o passo da pessoa, não do agente. Use o estado do artefato:

- Issue ainda não decidida: peça que ela diga se quer que isso seja feito.
- Issue pronta para começar: peça que ela mande começar.
- Trabalho em andamento: diga para aguardar, ou para responder a uma pergunta que esteja travando.
- Proposta pronta e testes ok: peça a autorização dela para entrar no projeto.
- Veredito reprovado: peça que ela mande corrigir o que ainda falha.
- Veredito aprovado: peça a autorização dela para entrar no projeto.
- Período de trabalho no ritmo: diga para seguir o plano.
- Período atrasado ou em risco: peça **uma** decisão (por exemplo, tirar a tarefa que não cabe). Não liste três saídas.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-explain/tests -v
python3 skills/goekin-explain/scripts/check_examples.py
```

## Não faça

- Passar de 5 frases, ou terminar com mais de uma ação.
- Deixar jargão (veja [`references/jargon.md`](references/jargon.md)).
- Inventar o estado do artefato ou expor chave, token ou dado pessoal.
- Mover issue, abrir PR, fazer merge ou concluir trabalho só porque explicou.
