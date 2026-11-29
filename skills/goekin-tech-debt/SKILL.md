---
name: goekin-tech-debt
description: Lê o código e as issues, aponta a dívida técnica e o risco de longo prazo em linguagem simples, e abre issues só em Backlog — sem duplicar as que já existem — explicando o custo de deixar para depois. Use quando pedirem "qual a dívida técnica?", "o que vai doer depois?", "abre issues disso que estamos adiando" ou numa revisão periódica de como o projeto está sendo construído.
---

# goekin-tech-debt: dívida técnica e o custo de adiar

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-tech-debt**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-tech-debt concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-tech-debt**`.

Esta skill cuida do longo prazo: o que está sendo empurrado para depois, o risco disso, e o custo de continuar adiando. Ela **propõe** e só abre issue com o ok da pessoa. Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): issue nova em **Backlog**, sem período de trabalho, contexto perguntado antes de criar. Não substitui a [`goekin-backlog-hygiene`](../goekin-backlog-hygiene/SKILL.md), que limpa o board; aqui o objeto é o código e o modo de construir.

## Quando usar

- A pessoa pergunta qual é a dívida, o que vai doer depois, ou pede para anotar o que está sendo adiado.
- Uma revisão periódica do projeto (por exemplo, no fim de um período de trabalho).

Não use para faxina de board (isso é da `goekin-backlog-hygiene`), nem para checar se uma mudança pode entrar agora (isso é da [`goekin-guardrails`](../goekin-guardrails/SKILL.md)).

## Como falar cada achado

Cada achado traz, em linguagem simples, **o risco** e **o custo de adiar**. Siga o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato. Modelos estão em [`references/falas.md`](references/falas.md).

A lista de achados pode ter vários itens (o critério pede que cada um traga risco e custo). O fechamento para a pessoa é **uma** próxima ação: pedir que ela diga quais quer anotar.

Cite a origem de cada achado (arquivo e, se fizer sentido, a issue já existente). Não invente dívida que você não conseguiu apontar no código ou nas issues. Nunca exponha chave, token ou dado pessoal.

## Passo a passo

### 1. Combinar o recorte

Confirme o repositório (e, se for grande, a pasta). Sem isso, não varra o projeto inteiro no escuro.

### 2. Ler as issues que já existem

`list_issues` do time ou projeto, com `query` em palavras como dívida, refactor, risco, "depois", "adiar", "pagamento", "atalho". Abra as que parecerem o mesmo assunto (`get_issue`). O que já está anotado não vira issue nova: no máximo um comentário com evidência nova.

### 3. Ler o código

Caminhe pelo repositório. Um ponto de partida automático (não substitui a leitura) é:

```bash
python3 skills/goekin-tech-debt/scripts/scan_debt.py --project-dir /caminho/do/projeto
```

O script lista candidatos como marcações de "depois" no código, testes pulados e avisos de recurso antigo. Ele **não** decide o que é dívida: isso é seu. Ignore o que for ruído, exemplo ou arquivo gerado. Se uma linha parecer um segredo, não a copie; o script já evita imprimir esses valores.

Olhe também, com julgamento, o que o script não vê: atalho que já quebrou duas vezes, trecho que só uma pessoa entende, dependência parada, teste importante que não existe.

### 4. Montar os achados

Para cada achado que você sustenta com evidência:

- **O que é**, em uma frase.
- **Risco**, em linguagem simples (o que pode acontecer se ninguém cuidar).
- **Custo de adiar**, em linguagem simples (por que fica mais caro ou mais difícil depois).
- **Origem** (arquivo, issue já existente).

Mostre a lista à pessoa **antes** de criar qualquer issue. Não crie no silêncio.

### 5. Abrir issues, só com o ok e só em Backlog

Pergunte quais achados ela quer anotar e o contexto que o workflow exige (time, projeto, milestone, épico pai). A prioridade é só sugestão.

Para cada item aprovado:

1. Procure de novo duplicata (`list_issues` com as palavras do achado). Se já existir, **comente nela** com a evidência nova; não crie outra.
2. Se for nova: `save_issue` em **Backlog**, **sem ciclo**. Título que diga o que fazer. Descrição com o risco, o custo de adiar e a origem. Relacione com a issue de origem, se houver (`relatedTo`).

Se ninguém puder responder o contexto, crie em Backlog sem projeto nem milestone e diga isso no comentário. Não invente projeto, não coloque a issue num período de trabalho e não a mova para a fazer.

## Não faça

- Criar issue fora de Backlog, dentro de um ciclo, ou sem perguntar o contexto.
- Duplicar uma issue que já cobre o mesmo assunto.
- Inventar dívida sem evidência, ou falar com jargão para um iniciante.
- Expor chave, token ou dado pessoal.
- Arquivar, cancelar, fazer merge ou mover status por conta desta skill.
- Empilhar, neste PR, os arquivos da `goekin-explain` ou de outras skills ainda em PR.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-tech-debt/tests -v
```
