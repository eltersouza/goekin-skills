---
name: goekin-architecture-decision
description: Registra uma decisão de arquitetura (ADR) no repositório, ligada à issue do GoEkin, sempre por pedido de mudança e nunca direto na principal. Usa um modelo padrão, numera, evita duplicar e liga a issue ao registro e o registro à issue. Use quando pedirem "registra essa decisão", "faz um ADR", "por que escolhemos isso?" ou "documenta a decisão de arquitetura".
---

# goekin-architecture-decision: registro de decisões de arquitetura (ADR)

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-architecture-decision**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-architecture-decision concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-architecture-decision**`.

Esta skill registra **por que** uma decisão de arquitetura foi tomada, num arquivo do repositório (um ADR), para que o time e quem chegar depois entendam o caminho. O registro **se liga à issue**, a **issue se liga de volta ao registro**, e a mudança **sempre entra por pedido de mudança** (PR), a partir de um ramo `grok/`. Nunca direto na principal.

Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): o GO do pedido de mudança é sempre da pessoa, a skill não marca a issue como concluída, não cria issue sem o ok e não move nada para a fazer sem ordem humana. O pedido de mudança segue a [`goekin-implement-issue`](../goekin-implement-issue/SKILL.md) (ramo `grok/`, commit com `Via: GSS`, corpo com a linha da GSS). As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato.

As convenções (pasta `docs/adr/`, arquivos numerados, ciclo de vida do status) vêm da skill de biblioteca `architecture-decision-records`. Esta skill só as referencia pelo nome: não copia arquivos dela e não depende dela para funcionar.

Nunca use chave real, nunca fale com produção e nunca ponha chave, token ou dado pessoal no texto do registro.

## Quando usar

- A pessoa decidiu algo que muda a estrutura do sistema (banco, serviço, biblioteca, padrão) e quer deixar isso registrado.
- Alguém pergunta "por que foi feito assim?" e a resposta ainda não está escrita.
- Uma decisão aceita mudou e precisa de um registro novo que a substitua.

Não use para documentação geral (isso é da `goekin-docs`) nem para decidir no lugar da pessoa. A decisão e o aceite são dela.

## O modelo do registro

O arquivo fica em `docs/adr/NNNN-titulo-em-minusculas.md`, com número de quatro dígitos que sobe de um em um. Cabeçalho e seções:

- `# ADR-NNNN: Título`
- `- Status:` `Proposed`, `Accepted`, `Deprecated` ou `Superseded by ADR-NNNN`
- `- Data:` AAAA-MM-DD
- `- Issue:` o link da issue do GoEkin (o registro **linka a issue**)
- `- Substitui:` e `- Relacionados:`, só quando houver
- seções `## Contexto`, `## Decisão`, `## Alternativas consideradas` e `## Consequências`

O ciclo de vida do status: nasce `Proposed`; vira `Accepted` quando a pessoa decide; pode virar `Deprecated`; e vira `Superseded by ADR-NNNN` quando outro registro o substitui. Um registro aceito **não se reescreve**: quem muda de ideia escreve um novo, com `Substitui:`, e no antigo só a linha de status muda. Registro aceito não se apaga.

Um registro **só nasce `Accepted` se a pessoa disse que a decisão está tomada** (`--person-ok`). Sem isso, nasce `Proposed`. Título repetido é recusado, e o texto **nunca é inventado**: faltando contexto, decisão, alternativas ou consequências, o script pede e não preenche.

As **alternativas são obrigatórias**: o valor do registro está em mostrar o que foi descartado e por quê. Seção vazia ou faltando faz o `check` falhar. Marcadores vazios, como N/A, "Nenhuma.", um traço (—, –, -), "TBD", "a definir" ou "não se aplica", não valem como alternativa. "Nenhuma alternativa" (ou "não há alternativa", "sem alternativas") só vale com o motivo na mesma frase, e o motivo precisa dizer algo: um conector ("porque", "pois", "já que") seguido de pelo menos duas palavras com conteúdo, por exemplo "Nenhuma alternativa viável, porque o prazo não permite". "Porque sim" ou "porque N/A" não contam.

**Todo campo é sanitizado.** Campos de uma linha (título, issue, status, data, substituição, relacionados, `--pr-url`, `--issue-base` e `--adr-dir`) não aceitam quebra de linha nem caractere de controle, inclusive as quebras Unicode e o tab: o `draft` recusa, sem mostrar o valor, porque uma quebra de linha no título poderia forjar a linha de status. No texto livre (contexto, decisão, alternativas e consequências), as quebras viram quebra comum, os controles saem e uma linha que começaria com `#` ganha uma barra invertida, para não forjar cabeçalho nem seção. Na linha do índice, os colchetes do título são escapados. A pasta dos registros precisa ficar dentro do projeto. O `check` lê o arquivo separando linhas só pela quebra comum e aponta a linha com quebra ou controle fora do padrão.

**Link sem credencial.** O `--pr-url` (e a issue, quando vem como link, e o `--issue-base`) só vale como link limpo de http ou https: esquema, host, porta e caminho. Com usuário ou senha antes do `@`, consulta (`?`), fragmento (`#`), `;`, `%` ou qualquer coisa que pareça segredo, o `draft` recusa e não ecoa o endereço em lugar nenhum, nem no texto nem no JSON. Se havia credencial no link, troque-a primeiro.

## A guarda da fala: contrato gss-guard/2

A fala desta skill não é texto livre. O corpo é um modelo fixo por situação e a última frase é, palavra por palavra, um texto fixo da lista fechada de ações finais (`FinalAction`) do contrato **`gss-guard/2`** da `goekin-guardrails` (`skills/goekin-guardrails/scripts/gss_guard.py`). A lista não tem ação que leve a mudança para dentro do projeto, e a fala não pode montar uma com outras palavras.

| Situação | Ação final (`FinalAction`) | Estado para a guarda |
| --- | --- | --- |
| Rascunho pronto, pedido de mudança ainda não aberto (`draft`) | `wait` | `has_pr=False`, `blocked=False` |
| Rascunho com o pedido de mudança já aberto (`draft_pr`, com `--pr-url` limpo) | `review_and_go` | `has_pr=True`, `blocked=False` |
| Entrada incompleta ou inválida (`input`): campo faltando, alternativas vazias ou sem motivo, campo com quebra de linha, link com credencial, issue, status, data ou número inválidos, aceite sem o ok | `fix` | `has_pr=False`, `blocked=True` |
| Conflito (`conflict`): título repetido, substituição inválida | `fix` | `has_pr=False`, `blocked=True` |
| Segredo num campo do registro (`secret`) | `rotate_key` | `has_pr=False`, `blocked=True` |
| Conferência sem registros (`check_empty`) ou em ordem (`check_ok`) | `wait` | `has_pr=False`, `blocked=False` |
| Conferência com problemas (`check_problems`) | `fix` | `has_pr=False`, `blocked=True` |
| Conferência com segredo num registro (`check_secret`) | `rotate_key` | `has_pr=False`, `blocked=True` |

O `adr.py` carrega o contrato pelo nome com `get_guard()`, do [`scripts/gss_guard_loader.py`](scripts/gss_guard_loader.py). Esse arquivo é cópia fiel do carregador de referência da guardrails (`skills/goekin-guardrails/references/gss_guard_loader.py`); o `check_skill.py` e um teste conferem que os dois são iguais byte a byte. O carregador confere nome, versão (2 ou maior), as 17 famílias de segredo e a lista de ações. Se a guardrails não estiver neste checkout, ou vier incompatível, usa o fallback local do mesmo arquivo: as mesmas seis ações com os mesmos textos fixos, mais famílias de segredo (e uma rede genérica), sem exceção de placeholder, e um lint mais largo, sem exceção por negação. O fallback redige mais e acusa mais, nunca menos; isso é aceito porque erra para o lado seguro. Um exemplo: no fallback, um nome de arquivo longo com letras e números pode sair redigido na conferência, e um texto que o módulo aceita como exemplo pode ser recusado como segredo. A saída idêntica do script nos dois modos só está provada nas entradas de teste, não em toda entrada. O script avisa uma vez: "gss-guard/2 não encontrado ou incompatível; usando fallback local".

A procura de segredo usa `find_secrets()` e `has_secret()` do contrato, nos campos do rascunho e em cada linha dos registros conferidos; o script não tem regex própria de segredo. O texto livre passa por `redact()` antes de entrar no registro, e os nomes de arquivo lidos do projeto também, antes de sair. A fala é montada por `compose_speech()`, que redige segredos no corpo, recusa uma ação fora da lista ou fora do estado e recusa um corpo que já tenha o GO ou que o lint acuse. O script confere de novo com `check_speech()` e se recusa a imprimir uma fala que quebre a guarda. A fala cita a pasta e o número do registro, não o caminho inteiro; o caminho, o ramo e o comentário para a issue vão nos campos do resultado.

O lint de documento do contrato (`lint_document()`) também passa neste SKILL.md, no README desta skill, na linha do índice do README da raiz e nas falas. Ele é de melhor esforço: a garantia vem da lista fechada, não da lista de sinônimos.

## Passo a passo

### 1. Combinar a decisão e a issue

Confirme com a pessoa o que foi decidido, o contexto, as alternativas descartadas, as consequências e a issue do GoEkin a que o registro se liga. Sem issue, não há registro: ele nasceria solto. Não preencha o que ela não disse.

### 2. Conferir o que já existe

Só leitura. O ponto de partida automático é:

```bash
python3 skills/goekin-architecture-decision/scripts/adr.py check --project-dir /caminho/do/projeto
```

O script não grava no projeto, não chama git, gh nem rede. Ele confere modelo, link da issue, status, numeração, substituições e segredo, e devolve o arquivo e a linha de cada problema, nunca o valor. Se achar problema em registro aceito, mostre à pessoa e não conserte por conta própria.

### 3. Preparar o rascunho

```bash
python3 skills/goekin-architecture-decision/scripts/adr.py draft --project-dir /caminho/do/projeto \
  --title "Título curto" --issue GOE-123 --context "..." --decision "..." \
  --alternatives "..." --consequences "..." [--supersedes 3] [--related 1,2] [--pr-url URL] [--json]
```

O `draft` também não grava no projeto: devolve o número, o caminho, o nome do ramo `grok/`, o texto do registro, a linha do índice, o comentário para a issue e, se houver substituição, a edição da linha de status do registro antigo. Saída 0 é um rascunho válido. Saída 1 é entrada incompleta ou inválida (faltam campos, alternativas vazias ou "nenhuma alternativa" sem motivo, campo com quebra de linha, link com credencial, issue inválida, segredo no texto, aceite sem ok): trate como erro e pergunte, não invente. Saída 2 é conflito (título repetido, substituição inválida): mostre e peça a decisão da pessoa. Se houver segredo no texto, peça que tire o valor e, se ele for real, troque a chave primeiro; só apagar não resolve.

O resultado traz a fala em `text`, a situação em `situation` e a ação final em `final_action_id` e `final_action` (o texto fixo da lista). Mostre o texto e peça o ok da pessoa antes de criar qualquer arquivo. Modelos de fala em [`references/falas.md`](references/falas.md).

### 4. Com o ok, criar o arquivo e abrir o pedido de mudança

Só depois do ok da pessoa: crie o ramo `grok/` indicado a partir da principal, grave **só** o arquivo do registro (mais a linha do índice em `docs/adr/README.md`, se ele existir, e a linha de status do registro substituído), faça o commit com `Via: GSS`, envie o ramo e abra o pedido de mudança já pronto, com a linha da GSS no corpo, como na `goekin-implement-issue`. Nunca grave direto na principal. Revisar e dar o GO é da pessoa. Não empilhe pedidos de mudança.

### 5. Ligar a issue de volta

Comente na issue, assinado, com o texto `issue_comment` do rascunho (caminho do registro e link do pedido de mudança). Assim a issue linka o registro de volta. O comentário nunca leva o valor de um segredo. Esta skill não move a issue para concluída: isso só acontece depois do GO da pessoa e da conclusão do pedido de mudança, pela `goekin-workflow`.

### 6. Esperar o GO

Quando o pedido de mudança estiver pronto, a próxima ação é da pessoa: revisar o pedido e dar o GO se concordar. Se ela decidir aceitar a decisão, a troca de `Proposed` para `Accepted` é uma única linha, feita com o ok dela no mesmo pedido, antes do GO.

### 7. Trabalho novo descoberto no caminho

Se a decisão revelar trabalho novo, ofereça anotá-lo e **só com o ok da pessoa** crie a issue. Use `save_issue` só em **Backlog**, sem período de trabalho (ciclo). Se já existir issue sobre o mesmo assunto, comente nela; não crie outra, e não mova nada para a fazer.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-architecture-decision/tests -v
python3 skills/goekin-architecture-decision/scripts/check_skill.py
python3 skills/goekin-architecture-decision/tests/sabotage.py
python3 skills/goekin-architecture-decision/tests/sabotage.py --fallback
```

A suíte cria as pastas temporárias numa pasta de rascunho só dela, apagada no fim. As sabotagens rodam no modo módulo (com a `goekin-guardrails` na cópia) e no modo fallback (sem ela).

## Não faça

- Gravar o registro direto na principal, ou sem pedido de mudança.
- Fazer o merge, sugerir o merge, mover a issue para concluída, ou chamar `git merge`, `git push` na principal ou `gh pr merge`.
- Reescrever ou apagar um registro aceito; para mudar uma decisão, escreva um novo que a substitua.
- Aceitar um registro por conta própria, ou inventar contexto, decisão, alternativas ou consequências.
- Deixar a seção de alternativas vazia, ou escrever "nenhuma alternativa" sem o motivo na mesma frase.
- Criar issue sem o ok, fora do Backlog, dentro de um ciclo, ou duplicada.
- Mover issue para a fazer, ou gravar em arquivo do projeto além do registro e das linhas de índice e de status descritas acima.
- Usar chave real, falar com produção, ou pôr chave, token ou dado pessoal no texto do registro.
