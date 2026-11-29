---
name: goekin-health-check
description: Faz um diagnóstico periódico do projeto — testes, dependências, segredos, backup e ambientes — com uma nota, um checklist explicado e um plano de melhoria. O plano vira issue em Backlog só com o ok da pessoa. Use quando pedirem "como está a saúde do projeto?", "tem higiene básica?", "roda um health check" ou numa rotina periódica.
---

# goekin-health-check: diagnóstico periódico do projeto

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-health-check**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-health-check concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-health-check**`.

Esta skill **só lê e indica**. Ela percorre o projeto, dá uma **nota** de 0 a 100 (**indicação, não um selo**), mostra a nota de cada item ao lado da nota final, explica cada item do checklist (testes, dependências, segredos, backup e ambientes) e propõe um plano de melhoria. O plano **só vira issue em Backlog com o ok da pessoa**. A ação é sempre dela.

Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): não move nada para a fazer sem ordem humana, não leva a mudança para dentro do projeto, não marca a issue como concluída e não cria issue sem o ok. As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato.

Não substitui a [`goekin-tech-debt`](../goekin-tech-debt/SKILL.md) (dívida de longo prazo) nem a [`goekin-guardrails`](../goekin-guardrails/SKILL.md) (checagem do pedido de mudança antes da autorização). A varredura de segredos e a fala usam o contrato `gss-guard/2` da guardrails, pelo carregador desta skill (veja a seção da guarda); **não copie** o `gss_guard.py` para cá. Nunca exponha chave, token ou dado pessoal.

Pode rodar como **rotina** (por exemplo, uma vez por período de trabalho). Isso fica só na documentação: a skill **não instala** cron, job nem qualquer rotina; ela também não fala com produção e não usa chave real.

## Quando usar

- A pessoa pergunta como está a saúde ou a higiene do projeto, ou pede um health check.
- Uma rotina periódica do projeto.

Não use para revisar um pedido de mudança que espera a autorização (isso é da `goekin-guardrails`), nem para mapear dívida de longo prazo (isso é da `goekin-tech-debt`).

## A nota e o plano

A nota vai de 0 a 100 e é uma **indicação, não um selo**. Cada um dos cinco itens vale 2 pontos (ok), 1 (parcial) ou 0 (falta). A saída mostra sempre a nota de cada item ao lado da nota final. O script aplica exatamente isto.

Backup e ambientes são avaliados **só pelo repositório**. A saída diz com todas as letras **não verificado ao vivo** para os dois. Eles **nunca** ficam "ok" só porque existe um arquivo de configuração: nesse caso o máximo é "parcial".

O plano lista só o que falta ou está parcial, com uma explicação. A ordem é **terminar primeiro o que está mais perto do fim**, com uma exceção:

1. **segredo exposto** vem sempre em primeiro lugar, antes até de um pedido esperando o GO. A ação indicada é trocar a chave primeiro e depois tirar do código e do histórico; só apagar não resolve. A saída mostra só o arquivo e a linha, nunca o valor;
2. o que já espera a autorização da pessoa (o GO);
3. ajuste rápido no próprio recorte;
4. trabalho maior (por exemplo, criar testes ou um backup).

A fala deixa a decisão com a pessoa. Não leve a mudança para dentro do projeto por conta própria e nunca crie a issue no silêncio.

## A guarda da fala: contrato gss-guard/2

A fala desta skill não é texto livre. O corpo é um modelo fixo (a nota com a nota de cada item, "não verificado ao vivo" e uma frase da situação) e a última frase é, palavra por palavra, um texto fixo da lista fechada de ações finais (`FinalAction`) do contrato **`gss-guard/2`** da `goekin-guardrails` (`skills/goekin-guardrails/scripts/gss_guard.py`). A lista não tem ação que leve a mudança para dentro do projeto, e a fala não pode montar uma com outras palavras.

| Situação | Ação final (`FinalAction`) | Estado para a guarda |
| --- | --- | --- |
| Segredo exposto (`secret`), mesmo com pedido esperando o GO | `rotate_key` | `has_pr=False`, `blocked=True` |
| Pedido de mudança esperando o GO, sem segredo (`waiting`) | `review_and_go` | `has_pr=True`, `blocked=False` |
| Há o que melhorar (`improve`) | `ask_ok_create_backlog_issue` | `has_pr=False`, `blocked=False` |
| Só backup e ambientes parciais, que pedem conferência fora do repositório (`repeat`) | `wait` | `has_pr=False`, `blocked=False` |

Com segredo exposto, a fala não apresenta o pedido esperando o GO: o segredo bloqueia e a última frase é `rotate_key`, nunca o GO. O corpo diz onde está o achado (arquivo, linha e família, nunca o valor) e que, depois de trocar a chave, é preciso tirar do código e do histórico; só apagar não resolve. Sem nada a anotar além do que só se confere fora do repositório, a ação é `wait`: repetir o diagnóstico depois, na próxima rotina.

O `check_health.py` carrega o contrato pelo nome com `get_guard()`, do [`scripts/gss_guard_loader.py`](scripts/gss_guard_loader.py). Esse arquivo é cópia fiel do carregador de referência da guardrails (`skills/goekin-guardrails/references/gss_guard_loader.py`); o `check_skill.py` confere que os dois são iguais byte a byte. O carregador confere nome, versão (2 ou maior), as 17 famílias de segredo e a lista de ações. Se a guardrails não estiver neste checkout, ou vier incompatível, usa o fallback local do mesmo arquivo: as mesmas seis ações com os mesmos textos fixos, mais famílias de segredo (e uma rede genérica), sem exceção de placeholder, e um lint mais largo, sem exceção por negação. O fallback redige mais e acusa mais, nunca menos, e o script avisa uma vez: "gss-guard/2 não encontrado ou incompatível; usando fallback local".

A varredura de segredos usa `find_secrets()` do contrato: as 17 famílias, decidindo placeholder pelo valor, nunca pela linha. A fala é montada por `compose_speech()`, que redige segredos no corpo, recusa uma ação fora da lista ou fora do estado e recusa um corpo que já tenha o GO ou que o lint acuse. O script confere de novo com `check_speech()` e se recusa a imprimir uma fala que quebre a guarda; o checklist e o plano também passam pelo lint e pela redação antes de sair. Caminhos de arquivo só aparecem depois da redação, em uma linha; caminho com o GO ou que o lint acuse vira "um arquivo do recorte". O identificador e o link do pedido esperando o GO passam por filtro (formato, esquema, sem credencial).

O lint de documento do contrato (`lint_document()`) também passa neste SKILL.md, no README desta skill, na linha do índice do README da raiz e nas falas. Ele é de melhor esforço: a garantia vem da lista fechada, não da lista de sinônimos. As regras locais (não mover nem criar issue sem o ok, não criar dentro do período, não marcar concluída, não instalar rotina) continuam valendo no SKILL.md, nas falas e na saída do script.

## Passo a passo

### 1. Combinar o recorte

Confirme o repositório (e, se for grande, a pasta). Sem isso, não varra o projeto inteiro no escuro.

### 2. Ler o projeto

Só leitura, e só no recorte combinado. Não use chave real, não fale com produção, não instale dependência e não grave nada no repositório. O ponto de partida automático é:

```bash
python3 skills/goekin-health-check/scripts/check_health.py --project-dir /caminho/do/projeto
```

O script **só lê** e escreve a nota, o checklist e o plano na saída padrão. Não grava no repositório. Não chama `git merge`, `git push`, `gh pr merge` nem `save_issue`. Não faz pedido de rede e não lê variável de ambiente para se autenticar. Valores que parecem segredo nunca saem no relatório: só o arquivo e a linha.

Se já houver um pedido de mudança esperando o GO, passe isso em `--signals` (um JSON temporário **fora** do projeto). O plano coloca um segredo exposto antes desse pedido, e o pedido antes dos demais. Sem arquivo de sinais, o script infere só o que está no recorte.

A saída 0 é um diagnóstico válido, inclusive com nota baixa. A saída 1 é entrada inválida (pasta ausente ou JSON malformado) ou uma fala que quebraria a guarda: trate como erro, não invente a nota. Com `--json`, a mesma decisão vem em `score`, `items`, `plan`, `situation`, `final_action_id`, `final_action` (o texto fixo) e `text`.

### 3. Mostrar a nota e o checklist

Fale a nota (indicação, não um selo) e, ao lado, a nota de cada item, o status e a explicação, em linguagem simples. Em backup e em ambientes, diga **não verificado ao vivo**. Use o texto do script (ou o equivalente em [`references/falas.md`](references/falas.md)). Não reescreva a última frase; se precisar dizer mais, diga antes dela.

### 4. Propor o plano e só abrir issue com o ok

Mostre o plano, com o segredo exposto primeiro e, depois, o que está mais perto do fim. Se houver segredo, peça a ela que troque a chave primeiro e depois tire do código e do histórico; só apagar não resolve. Pergunte quais itens a pessoa quer anotar. Sem o ok, não crie issue.

Para cada item aprovado: `save_issue` só em **Backlog**, sem período de trabalho. Se já existir issue cobrindo o mesmo assunto, comente nela; não crie outra. Não mova para a fazer. Se algum item já espera o GO e não há segredo exposto, a última frase da fala é o texto fixo de `review_and_go`.

## Não faça

- Criar issue sem o ok, fora do Backlog, dentro de um período de trabalho, ou duplicada.
- Mover issue para a fazer, entrar no projeto, fazer merge, publicar, ou chamar `git merge`, `git push` ou `gh pr merge`.
- Sugerir o merge, mesmo quando a revisão já está pronta.
- Gravar no repositório que você está só lendo.
- Usar chave real, falar com produção, ou expor chave, token ou dado pessoal.
- Inventar item no checklist, ou devolver uma nota sem a nota de cada item, ou apresentá-la como um selo.
- Dar "ok" a backup ou ambientes só porque existe um arquivo de configuração, ou omitir **não verificado ao vivo**.
- Instalar cron, job ou rotina. Isso fica só na documentação.

## Critérios de pronto

- A nota vem com o checklist, a nota de cada item e a explicação. Ela é uma indicação, não um selo.
- O plano de melhoria só vira issue em Backlog com o ok da pessoa. A ação é sempre dela. Segredo exposto vem primeiro; depois, o que está mais perto de terminar.
- Esta skill não grava no projeto, não usa chave real, não fala com produção e não instala rotina.
- Toda última frase vem da lista fechada do `gss-guard/2`: `rotate_key` com segredo exposto, `review_and_go` com pedido esperando o GO, e nunca o GO com segredo.
- O lint de documento passa no SKILL.md, no README da skill, na linha do índice e nas falas.
- A `goekin-workflow` e a `goekin-explain` são referenciadas pelo nome e pelo contrato, com fallback se a explain não estiver no checkout.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-health-check/tests -v
python3 skills/goekin-health-check/scripts/check_skill.py
python3 skills/goekin-health-check/tests/sabotage.py
python3 skills/goekin-health-check/tests/sabotage.py --fallback
```

A suíte cria as pastas temporárias numa pasta de rascunho só dela, apagada no fim; um teste roda a suíte com `TMPDIR` vazio e confere que nada sobrou. As sabotagens rodam no modo módulo (com a `goekin-guardrails` na cópia) e no modo fallback (sem ela).
