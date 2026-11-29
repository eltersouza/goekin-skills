---
name: goekin-next-step
description: Olha o board, o período de trabalho e os pedidos de mudança, e responde "o que eu faço agora?" com uma só ação, o link da issue e o motivo. Use quando pedirem "o que eu faço agora?", "por onde começo?", "qual a próxima issue?" ou quando o quadro parecer grande demais para decidir sozinho.
---

# goekin-next-step: a próxima ação no board

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-next-step**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-next-step concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-next-step**`.

Esta skill **só lê e indica**. Ela olha o board, o período de trabalho e os pedidos de mudança, e devolve **uma** ação, com o link da issue e o motivo, em linguagem simples. Não substitui a [`goekin-refine-backlog`](../goekin-refine-backlog/SKILL.md) (faxina do board), a [`goekin-plan-cycle`](../goekin-plan-cycle/SKILL.md) (o que entra no período) nem a [`goekin-monitor-cycle`](../goekin-monitor-cycle/SKILL.md) (saúde do período). Também não é a [`goekin-standup`](../goekin-standup/SKILL.md), que resume o que andou.

Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): **não move nada para a fazer sem ordem humana**, não leva a mudança para dentro do projeto, não marca a issue como concluída e não cria issue sem o ok da pessoa. As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato.

## Quando usar

- A pessoa pergunta o que fazer agora, por onde começar, ou qual é a próxima issue.
- O board tem vários itens e ela quer uma decisão só, com motivo.

Não use para limpar o Backlog, planejar o período, diagnosticar o ritmo do time ou escrever o resumo do dia.

## A ordem da escolha

Uma ação, nunca uma lista. A regra é terminar primeiro o que está mais perto do fim. A ordem abaixo é fixa — o script aplica exatamente isto:

1. **Pedir o GO** quando a revisão já está pronta e o pedido de mudança espera a autorização. A ação é da pessoa: a última frase é o texto fixo de `review_and_go`. Se esse pedido estiver travado (espera outra issue), a última frase é o texto fixo de `fix` e o GO não aparece. Um pedido esperando o GO vem sempre antes do que está em andamento.
2. **Continuar** o que já está em andamento e não está travado (se houver mais de um, o de maior prioridade).
3. **Destravar** o que já está em andamento, mas espera outra issue.
4. **Começar** o item a fazer de maior prioridade no período atual (ou, se o time não usa período, o de maior prioridade na fila).
5. **Destravar** um item a fazer que esteja travado, se não houver outro a começar.
6. **Acompanhar a revisão**, se só houver item em revisão e nada a fazer.
7. **Pedir para mover** do Backlog para a fazer, indicando a de maior prioridade. A última frase pede o ok da pessoa (`ask_ok_move_to_todo`). Esta skill **não move sozinha**.
8. **Nada no board:** diga isso. Se precisar de issue nova, peça o ok e crie só em Backlog, sem período de trabalho; a última frase é esse pedido (`ask_ok_create_backlog_issue`).

Com o pedido de mudança pronto e livre, a última frase é o GO. Em todos os outros ramos o GO não aparece: a última frase é `fix` quando há trava, `wait` quando é seguir ou acompanhar, ou o pedido de ok.

Prioridade: urgente, alta, média, baixa, nenhuma. Empate: o identificador da issue, em ordem. Issues concluídas ou canceladas ficam de fora. Item travado não entra como "começar".

## A guarda da fala: contrato gss-guard/2

A fala desta skill não é texto livre. O corpo é um modelo fixo ("Próximo passo: …. Motivo: …. Link: …") e a última frase é, palavra por palavra, um texto fixo da lista fechada de ações finais (`FinalAction`) do contrato **`gss-guard/2`** da `goekin-guardrails` (`skills/goekin-guardrails/scripts/gss_guard.py`). A lista não tem ação que leve a mudança para dentro do projeto, e a fala não pode montar uma com outras palavras.

| Próxima ação no board | Ação final (`FinalAction`) | Estado para a guarda |
| --- | --- | --- |
| Pedir o GO (`ask_authorization`) | `review_and_go` | `has_pr=True`, `blocked=False` |
| Pedido pronto, mas travado (`unblock_review`) | `fix` | `has_pr=True`, `blocked=True` |
| Destravar (`unblock`) | `fix` | `has_pr=False`, `blocked=True` |
| Continuar (`continue`), começar (`start`), acompanhar a revisão (`wait_review`) | `wait` | `has_pr=False`, `blocked=False` |
| Pedir para mover do Backlog (`ask_to_move`) | `ask_ok_move_to_todo` | `has_pr=False`, `blocked=False` |
| Nada no board (`nothing`) | `ask_ok_create_backlog_issue` | `has_pr=False`, `blocked=False` |

Só o pedido de mudança pronto e livre conta como `has_pr=True` sem bloqueio. A revisão que ainda não pediu autorização não tem proposta pronta para o GO, por isso a guarda recebe `has_pr=False` e a ação é `wait`. A lista fechada não tem "continuar" nem "começar": o corpo diz o próximo passo e a última frase é `wait` (siga e repita a verificação depois).

O `advise.py` carrega o contrato pelo nome com `get_guard()`, do [`scripts/gss_guard_loader.py`](scripts/gss_guard_loader.py). Esse arquivo é cópia fiel do carregador de referência da guardrails (`skills/goekin-guardrails/references/gss_guard_loader.py`); o `check_skill.py` confere que os dois são iguais byte a byte. O carregador confere nome, versão (2 ou maior), as 17 famílias de segredo e a lista de ações. Se a guardrails não estiver neste checkout, ou vier incompatível, usa o fallback local do mesmo arquivo: as mesmas seis ações com os mesmos textos fixos, mais famílias de segredo (e uma rede genérica), sem exceção de placeholder, e um lint mais largo, sem exceção por negação. O fallback redige mais e acusa mais, nunca menos, e o script avisa uma vez: "gss-guard/2 não encontrado ou incompatível; usando fallback local".

A fala é montada por `compose_speech()`, que redige segredos no corpo, recusa uma ação fora da lista ou fora do estado e recusa um corpo que já tenha o GO ou que o lint acuse. O script confere de novo com `check_speech()` e se recusa a imprimir uma fala que quebre a guarda. O título, o link e as travas vindos do board só entram no corpo depois da redação de segredos, em uma linha; título com o GO ou que o lint acuse não é citado, e link com credencial é omitido.

O lint de documento do contrato (`lint_document()`) também passa neste SKILL.md, no README desta skill, na linha do índice do README da raiz e nas falas. Ele é de melhor esforço: a garantia vem da lista fechada, não da lista de sinônimos. As regras locais (não mover nem criar issue sem o ok, não criar dentro do período, não marcar concluída) continuam valendo no SKILL.md e nas falas.

## Passo a passo

### 1. Combinar o recorte

Confirme o time (e, se a pessoa pedir, o projeto). Sem time, não invente o board de outro lugar.

### 2. Ler o board

Só leitura. Monte um retrato com:

- as issues do período atual (`list_issues` com `cycle: "current"`), ou a fila a fazer se o time não usa período;
- o que está em andamento ou em revisão, mesmo que pareça fora da fila;
- o Backlog, só se não houver o que fazer no período;
- as travas (`get_issue` com `includeRelations`);
- os pedidos de mudança abertos, só para saber se a revisão já pediu autorização (`waiting: "authorization"`) ou ainda espera a revisão (`waiting: "review"`).

Não altere status, não comente, não abra issue e não grave esse retrato no repositório do projeto. Se for passar o retrato a um arquivo, use um temporário fora do projeto.

### 3. Montar a indicação

Some o retrato com o script desta skill. Ele **só lê** o JSON e escreve a resposta na saída padrão. Não grava nada no repositório. Não chama `git merge` nem `git push` nem `gh pr merge` nem `save_issue`.

```bash
python3 skills/goekin-next-step/scripts/advise.py --board /tmp/board.json
```

O JSON tem `cycle` (o nome do período, ou `null`) e `issues`. Cada issue leva `id`, `title`, `url`, `statusType` (`started`, `unstarted`, `backlog`, `completed`, `canceled`), `review` (verdadeiro na revisão), `priority` (`urgent`, `high`, `medium`, `low`, `none`), `blockedBy` (lista de ids), `inCycle` e, se couber, `waiting` (`authorization` ou `review`).

A saída 0 é uma indicação válida, inclusive "nada no board". A saída 1 é entrada inválida (arquivo ausente ou malformado) ou fala recusada pela guarda: trate como erro, não invente a próxima ação. O título, o link e as travas vindos do board só entram na fala depois da redação de segredos, em uma linha; título que quebre a guarda não é citado, e link com credencial é omitido. Com `--json`, a mesma decisão vem em `action` (a próxima ação no board), `issue`, `url`, `reason`, `final_action_id` (o id da lista fechada), `final_action` (o texto fixo) e `text`.

### 4. Falar com a pessoa

Use o texto do script (ou o equivalente em [`references/falas.md`](references/falas.md)). Uma ação, o link da issue quando houver, e o motivo. Não reescreva a última frase; se precisar dizer mais, diga antes dela.

Não comece o trabalho no silêncio, não mova a issue, não leve a mudança para dentro do projeto, não marque como concluída e não crie issue sem o ok. Se a pessoa disser para executar a ação, aí sim passe para a skill de execução (por exemplo a [`goekin-implement-issue`](../goekin-implement-issue/SKILL.md)); o status da issue fica com ela.

## Não faça

- Mover issue para a fazer, para em andamento, para revisão ou para concluída, sem ordem explícita da pessoa.
- Entrar no projeto, fazer merge, publicar, ou chamar `git merge`, `git push` ou `gh pr merge`.
- Criar issue sem o ok, fora do Backlog, dentro de um período de trabalho, ou duplicada.
- Gravar no repositório que você está só lendo.
- Inventar o estado do board, ou devolver uma lista de próximas ações.

## Critérios de pronto

- A resposta é uma única ação, com o link da issue (quando houver) e o motivo, em linguagem simples.
- Esta skill não move issue para a fazer, não leva a mudança para dentro do projeto, não marca concluída, não cria issue sem o ok e não grava no repositório.
- Com o pedido de mudança pronto e livre, a última frase é o texto fixo de `review_and_go`; com trava, é o de `fix`. Toda última frase vem da lista fechada do `gss-guard/2`.
- O lint de documento passa no SKILL.md, no README da skill, na linha do índice e nas falas.
- A `goekin-workflow` e a `goekin-explain` são referenciadas pelo nome e pelo contrato, com fallback se a explain não estiver no checkout.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-next-step/tests -v
python3 skills/goekin-next-step/scripts/check_skill.py
python3 skills/goekin-next-step/tests/sabotage.py
python3 skills/goekin-next-step/tests/sabotage.py --fallback
```

A suíte cria as pastas temporárias numa pasta de rascunho só dela, apagada no fim; um teste roda a suíte com `TMPDIR` vazio e confere que nada sobrou. As sabotagens rodam no modo módulo (com a `goekin-guardrails` na cópia) e no modo fallback (sem ela).
