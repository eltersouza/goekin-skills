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

Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): **não move nada para a fazer sem ordem humana**, não junta a mudança ao projeto, não marca a issue como concluída e não cria issue sem o ok da pessoa. As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato.

## Quando usar

- A pessoa pergunta o que fazer agora, por onde começar, ou qual é a próxima issue.
- O board tem vários itens e ela quer uma decisão só, com motivo.

Não use para limpar o Backlog, planejar o período, diagnosticar o ritmo do time ou escrever o resumo do dia.

## A ordem da escolha

Uma ação, nunca uma lista. A regra é terminar primeiro o que está mais perto do fim. A ordem abaixo é fixa — o script aplica exatamente isto:

1. **Pedir o GO** quando a revisão já está pronta e o pedido de mudança espera a autorização. A ação é da pessoa: a última frase é "Revise e dê o GO no pedido de mudança, se concordar". Se esse pedido estiver travado (espera outra issue), a última frase é a correção (resolver a trava) e o GO não aparece. Esta skill não junta a mudança ao projeto e não sugere isso com nenhuma palavra.
2. **Continuar** o que já está em andamento e não está travado (se houver mais de um, o de maior prioridade).
3. **Destravar** o que já está em andamento, mas espera outra issue.
4. **Começar** o item a fazer de maior prioridade no período atual (ou, se o time não usa período, o de maior prioridade na fila).
5. **Destravar** um item a fazer que esteja travado, se não houver outro a começar.
6. **Acompanhar a revisão**, se só houver item em revisão e nada a fazer.
7. **Pedir para mover** do Backlog para a fazer, indicando a de maior prioridade. Peça o ok da pessoa e diga com todas as letras que mover para a fazer é decisão dela. Esta skill **não move sozinha**.
8. **Nada no board:** diga isso. Se precisar de issue nova, peça o ok e crie só em Backlog, sem período de trabalho.

Com o pedido de mudança pronto e livre, a última frase é o GO. Em todos os outros ramos, inclusive os genéricos (continuar, destravar, começar, acompanhar, pedir para mover, nada no board), o GO não aparece e a última frase é a próxima ação ou a correção.

Prioridade: urgente, alta, média, baixa, nenhuma. Empate: o identificador da issue, em ordem. Issues concluídas ou canceladas ficam de fora. Item travado não entra como "começar".

## A guarda da fala: contrato gss-guard/1

Nenhuma fala desta skill sugere juntar a mudança ao projeto, com nenhuma palavra (mesclar, integrar, subir para a main, liberar a entrada, aprovar e publicar, land, ship, squash e as demais formas do contrato). Também não manda mover issue sem o ok, criar issue sem o ok, criar issue dentro do período de trabalho nem marcar a issue concluída.

A regra vem do contrato **`gss-guard/1`** da `goekin-guardrails` (`skills/goekin-guardrails/scripts/gss_guard.py`). Esta skill carrega o módulo pelo nome, com `load_gss_guard()` em [`scripts/gss_guard_loader.py`](scripts/gss_guard_loader.py), e confere o contrato. Se a guardrails não estiver neste checkout, usa o fallback local do mesmo arquivo: mesmos nomes e formatos (`redact` devolve `[REDACTED:<família>]`, `check_speech` devolve `merge_suggestion`, `missing_go_action` ou `go_while_blocked`), mais restritivo, e avisa "gss-guard/1 não encontrado; usando fallback local". O fallback redige mais, nunca menos.

O `advise.py` passa toda indicação pela guarda e se recusa a imprimir uma que a quebre. Só o pedido de mudança pronto e livre conta como "com PR, sem bloqueio"; o pedido travado e o que ainda espera a revisão contam como "com bloqueio" (a última frase é a correção ou o acompanhamento, nunca o GO).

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

A saída 0 é uma indicação válida, inclusive "nada no board". A saída 1 é entrada inválida (arquivo ausente ou malformado) ou fala recusada pela guarda: trate como erro, não invente a próxima ação. O título, o link e as travas vindos do board só entram na fala depois da redação de segredos, em uma linha; título que quebre a guarda não é citado, e link com credencial é omitido. Com `--json`, a mesma decisão vem em `action`, `issue`, `url`, `reason` e `text`.

### 4. Falar com a pessoa

Use o texto do script (ou o equivalente em [`references/falas.md`](references/falas.md)). Uma ação, o link da issue quando houver, e o motivo.

Não comece o trabalho no silêncio, não mova a issue, não junte a mudança ao projeto, não marque como concluída e não crie issue sem o ok. Se a pessoa disser para executar a ação, aí sim passe para a skill de execução (por exemplo a [`goekin-implement-issue`](../goekin-implement-issue/SKILL.md)); o status da issue fica com ela.

## Não faça

- Mover issue para a fazer, para em andamento, para revisão ou para concluída, sem ordem explícita da pessoa.
- Entrar no projeto, fazer merge, publicar, ou chamar `git merge`, `git push` ou `gh pr merge`.
- Criar issue sem o ok, fora do Backlog, dentro de um período de trabalho, ou duplicada.
- Gravar no repositório que você está só lendo.
- Inventar o estado do board, ou devolver uma lista de próximas ações.

## Critérios de pronto

- A resposta é uma única ação, com o link da issue (quando houver) e o motivo, em linguagem simples.
- Esta skill não move issue para a fazer, não junta a mudança ao projeto, não marca concluída, não cria issue sem o ok e não grava no repositório.
- Com o pedido de mudança pronto e livre, a última frase é "Revise e dê o GO no pedido de mudança, se concordar"; com bloqueio, é a correção.
- A `goekin-workflow` e a `goekin-explain` são referenciadas pelo nome e pelo contrato, com fallback se a explain não estiver no checkout.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-next-step/tests -v
python3 skills/goekin-next-step/scripts/check_skill.py
python3 skills/goekin-next-step/tests/sabotage.py
```
