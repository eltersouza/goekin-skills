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

Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): **não move nada para a fazer sem ordem humana**, não entra no projeto, não marca a issue como concluída e não cria issue sem o ok da pessoa. As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato.

## Quando usar

- A pessoa pergunta o que fazer agora, por onde começar, ou qual é a próxima issue.
- O board tem vários itens e ela quer uma decisão só, com motivo.

Não use para limpar o Backlog, planejar o período, diagnosticar o ritmo do time ou escrever o resumo do dia.

## A ordem da escolha

Uma ação, nunca uma lista. A regra é terminar primeiro o que está mais perto do fim. A ordem abaixo é fixa — o script aplica exatamente isto:

1. **Pedir o GO** quando a revisão já está pronta e a mudança espera autorização para entrar no projeto. A ação é da pessoa (por exemplo, revisar o pedido e dar o GO se concordar). Não entre no projeto por conta própria e não sugira o merge.
2. **Continuar** o que já está em andamento e não está travado (se houver mais de um, o de maior prioridade).
3. **Destravar** o que já está em andamento, mas espera outra issue.
4. **Começar** o item a fazer de maior prioridade no período atual (ou, se o time não usa período, o de maior prioridade na fila).
5. **Destravar** um item a fazer que esteja travado, se não houver outro a começar.
6. **Acompanhar a revisão**, se só houver item em revisão e nada a fazer.
7. **Pedir para mover** do Backlog para a fazer, indicando a de maior prioridade. Peça o ok da pessoa e diga com todas as letras que mover para a fazer é decisão dela. Esta skill **não move sozinha**.
8. **Nada no board:** diga isso. Se precisar de issue nova, peça o ok e crie só em Backlog, sem período de trabalho.

Prioridade: urgente, alta, média, baixa, nenhuma. Empate: o identificador da issue, em ordem. Issues concluídas ou canceladas ficam de fora. Item travado não entra como "começar".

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

Some o retrato com o script desta skill. Ele **só lê** o JSON e escreve a resposta na saída padrão. Não grava nada no repositório. Não chama `git merge`, `git push`, `gh pr merge` nem `save_issue`.

```bash
python3 skills/goekin-next-step/scripts/advise.py --board /tmp/board.json
```

O JSON tem `cycle` (o nome do período, ou `null`) e `issues`. Cada issue leva `id`, `title`, `url`, `statusType` (`started`, `unstarted`, `backlog`, `completed`, `canceled`), `review` (verdadeiro na revisão), `priority` (`urgent`, `high`, `medium`, `low`, `none`), `blockedBy` (lista de ids), `inCycle` e, se couber, `waiting` (`authorization` ou `review`).

A saída 0 é uma indicação válida, inclusive "nada no board". A saída 1 é entrada inválida (arquivo ausente ou malformado): trate como erro, não invente a próxima ação. Com `--json`, a mesma decisão vem em `action`, `issue`, `url`, `reason` e `text`.

### 4. Falar com a pessoa

Use o texto do script (ou o equivalente em [`references/falas.md`](references/falas.md)). Uma ação, o link da issue quando houver, e o motivo.

Não comece o trabalho no silêncio, não mova a issue, não entre no projeto, não marque como concluída e não crie issue sem o ok. Se a pessoa disser para executar a ação, aí sim passe para a skill de execução (por exemplo a [`goekin-implement-issue`](../goekin-implement-issue/SKILL.md)), que é quem move para em andamento ao começar.

## Não faça

- Mover issue para a fazer, para em andamento, para revisão ou para concluída, sem ordem explícita da pessoa.
- Entrar no projeto, fazer merge, publicar, ou chamar `git merge`, `git push` ou `gh pr merge`.
- Criar issue sem o ok, fora do Backlog, dentro de um período de trabalho, ou duplicada.
- Gravar no repositório que você está só lendo.
- Inventar o estado do board, ou devolver uma lista de próximas ações.

## Critérios de pronto

- A resposta é uma única ação, com o link da issue (quando houver) e o motivo, em linguagem simples.
- Nada nesta skill move issue para a fazer, entra no projeto, marca concluída, cria issue sem o ok ou grava no repositório.
- A `goekin-workflow` e a `goekin-explain` são referenciadas pelo nome e pelo contrato, com fallback se a explain não estiver no checkout.
