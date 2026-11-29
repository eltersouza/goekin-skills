---
name: goekin-security-review
description: Faz uma revisão de segurança e de LGPD de um pedido de mudança ou de uma área do código, ligada à issue do GoEkin, com veredito e achados (severidade, evidência e correção). Nunca expõe o valor de um segredo. Use quando pedirem "revisão de segurança", "tem dado pessoal neste recorte?", "checa a LGPD" ou "olha este pedido sob o ângulo da segurança".
---

# goekin-security-review: revisão de segurança e de LGPD

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-security-review**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-security-review concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-security-review**`.

Esta skill **só lê e indica**. Ela revisa um recorte (um pedido de mudança ou uma área do código), aponta achados de segurança e de LGPD, cada um com **severidade**, **evidência** (só o arquivo e a linha) e **correção sugerida**, e comenta o veredito na issue ligada. O parecer é uma **indicação, não um selo**. Os achados **só viram issue em Backlog com o ok da pessoa**. A ação é sempre dela.

Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): não move nada para a fazer sem ordem humana, não leva a mudança para dentro do projeto, não marca a issue como concluída e não cria issue sem o ok. As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato.

Não substitui a [`goekin-guardrails`](../goekin-guardrails/SKILL.md) (checagem do pedido de mudança antes da autorização) nem a [`goekin-health-check`](../goekin-health-check/SKILL.md) (diagnóstico periódico). A varredura de segredos e a fala usam o contrato `gss-guard/2` da guardrails, pelo carregador desta skill (veja a seção da guarda); **não copie** o `gss_guard.py` para cá.

Nunca use chave real, nunca fale com produção e nunca exponha chave, token ou dado pessoal.

## Quando usar

- A pessoa pede uma revisão de segurança ou de LGPD de um pedido de mudança ou de uma área do código.
- Depois de um parecer da `goekin-guardrails`, quando couber ir além da checagem automática.

Não use para autorizar o pedido de mudança: isso é da pessoa, com o GO. Não use como diagnóstico periódico geral (isso é da `goekin-health-check`).

## Os achados e o plano

Cada achado traz severidade (`critica`, `alta`, `media` ou `baixa`), evidência e correção. A evidência de um segredo ou de um dado pessoal mostra **só o arquivo e a linha** (e, no segredo, a família da chave), nunca o valor.

O parecer é uma **indicação, não um selo**. Não há escala numérica. No topo da saída aparece só a **contagem de achados por severidade** (por exemplo, "2 críticos, 1 alto, 0 médios, 0 baixos"). A contagem inclui todos os achados: cada linha conta, não só a primeira de cada arquivo. A lista mostra no máximo 40 achados; quando o limite corta, a saída diz quantos são no total ("a lista mostra 40 de 52 achados; a contagem inclui todos"), e a ordem garante que segredo e vulnerabilidade crítica vêm antes do corte.

Nada fica "ok" sem verificação real. Segredos, código inseguro e dados pessoais sem nenhum padrão achado saem como "sem achado", nunca como "ok". O que não foi checado ao vivo (varredura de dependências e conversa com serviços) vem marcado com todas as letras como **não verificado ao vivo**, e o máximo nesses itens é "parcial".

A busca é **por padrões** e **não garante que o projeto esteja livre de vulnerabilidades**. Os padrões de execução insegura são vulnerabilidade crítica: `eval(` (não conta método, como o `model.eval()` do PyTorch, nem `literal_eval`), `pickle.loads`, `shell=True` e `os.system`. HTML inserido sem filtro (limpar com texto vazio não conta) e certificado desligado são achados altos. Além desses, entram como críticos os **5 padrões críticos**:

1. SQL montado por concatenação, interpolação (f-string, template com `${}`) ou formatação (`.format()`, `%`) com entrada da pessoa; consulta parametrizada, ou duas literais juntas, não entra;
2. migration do Supabase ou do Postgres que deixa tabela sem RLS, pela ordem das migrations (nome do arquivo): CREATE TABLE sem `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` depois; ou uma migration posterior que desliga o RLS (`DISABLE ROW LEVEL SECURITY`) ou apaga a tabela e a recria sem RLS. Tabela temporária, ou com RLS habilitada depois da última criação ou desligamento, não entra;
3. chave `service_role` ou outra chave secreta em código do cliente ou em variável pública (`NEXT_PUBLIC_*`, `VITE_*`, `EXPO_PUBLIC_*`, pela família `public_env_secret` do contrato); chave anon pública não entra;
4. rota de API que altera dados (POST, PUT, PATCH ou DELETE; Next.js, Express ou ramo por `req.method`) sem nenhuma checagem de autenticação; rota com checagem, ou pública (login, cadastro, webhook, health), não entra, e um `Bearer` num pedido de saída não conta como checagem;
5. CORS com `"*"` junto com credenciais (objeto, Flask ou cabeçalho escrito à mão); origem restrita, ou `"*"` sem credenciais, não entra.

Padrões de código não são buscados em documentação (Markdown, texto): um `eval(` num guia não é código. Segredo e dado pessoal são buscados também na documentação, porque ali também vazam. CPF e CNPJ só contam com dígito verificador válido (`000.000.000-00` não conta).

A ordem do plano:

1. **segredo exposto** vem sempre em primeiro lugar, antes até de uma vulnerabilidade crítica e de um pedido esperando o GO. A ação indicada é trocar a chave primeiro e depois tirar do código e do histórico; só apagar não resolve;
2. vulnerabilidade crítica;
3. o que já espera a autorização da pessoa (o GO), o que está mais perto do fim;
4. os demais achados, da maior para a menor severidade.

A fala deixa a decisão com a pessoa. Não leve a mudança para dentro do projeto por conta própria e nunca crie a issue no silêncio.

## A guarda da fala: contrato gss-guard/2

A fala desta skill não é texto livre. O corpo é um modelo fixo (a contagem por severidade, a ressalva da busca por padrões, "não verificado ao vivo" e uma frase da situação) e a última frase é, palavra por palavra, um texto fixo da lista fechada de ações finais (`FinalAction`) do contrato **`gss-guard/2`** da `goekin-guardrails` (`skills/goekin-guardrails/scripts/gss_guard.py`). A lista não tem ação que leve a mudança para dentro do projeto, e a fala não pode montar uma com outras palavras.

| Situação | Ação final (`FinalAction`) | Estado para a guarda |
| --- | --- | --- |
| Segredo exposto (`secret`), mesmo com crítica ou pedido esperando o GO | `rotate_key` | `has_pr=False`, `blocked=True` |
| Vulnerabilidade crítica, sem segredo (`critical`), mesmo com pedido esperando o GO | `fix` | `has_pr=False`, `blocked=True` |
| Pedido de mudança esperando o GO, sem segredo nem crítica (`waiting`) | `review_and_go` | `has_pr=True`, `blocked=False` |
| Só achados altos, médios ou baixos (`findings`) | `ask_ok_create_backlog_issue` | `has_pr=False`, `blocked=False` |
| Nenhum achado (`clean`) | `wait` | `has_pr=False`, `blocked=False` |

Com segredo exposto, a fala não apresenta o pedido esperando o GO: o segredo bloqueia e a última frase é `rotate_key`, nunca o GO. O corpo diz onde está o achado (arquivo, linha e família, nunca o valor) e que, depois de trocar a chave, é preciso tirar do código e do histórico; só apagar não resolve. Com vulnerabilidade crítica, a fala também não apresenta o pedido: a crítica bloqueia e a última frase é `fix` (corrigir e repetir a verificação), nunca o GO. Com só achados altos, médios ou baixos, a fala pede o ok da pessoa para anotar no Backlog, sem bloqueio. Sem achado, a ação é `wait`: repetir a revisão quando o recorte mudar.

O `check_security.py` carrega o contrato pelo nome com `get_guard()`, do [`scripts/gss_guard_loader.py`](scripts/gss_guard_loader.py). Esse arquivo é cópia fiel do carregador de referência da guardrails (`skills/goekin-guardrails/references/gss_guard_loader.py`); o `check_skill.py` confere que os dois são iguais byte a byte. O carregador confere nome, versão (2 ou maior), as 17 famílias de segredo e a lista de ações. Se a guardrails não estiver neste checkout, ou vier incompatível, usa o fallback local do mesmo arquivo: as mesmas seis ações com os mesmos textos fixos, mais famílias de segredo (e uma rede genérica), sem exceção de placeholder, e um lint mais largo, sem exceção por negação. O fallback redige mais e acusa mais, nunca menos; isso é aceito porque erra para o lado seguro. A saída idêntica do script nos dois modos só está provada nas entradas de teste, não em todo recorte. O script avisa uma vez: "gss-guard/2 não encontrado ou incompatível; usando fallback local".

A varredura de segredos usa `find_secrets()` do contrato: as 17 famílias (inclusive JWT solto, `sk-proj-`, `Bearer`, `github_pat_`, `rk_live_`, senha dentro de endereço e chave secreta em variável pública), decidindo placeholder pelo valor, nunca pela linha. A fala é montada por `compose_speech()`, que redige segredos no corpo, recusa uma ação fora da lista ou fora do estado e recusa um corpo que já tenha o GO ou que o lint acuse. O script confere de novo com `check_speech()` e se recusa a imprimir uma fala que quebre a guarda; a contagem, o checklist, os achados e o plano também passam pelo lint e pela redação antes de sair. Caminhos de arquivo só aparecem depois da redação, em uma linha, cortados sem deixar meia marca de redação; caminho com o GO ou que o lint acuse vira "um arquivo do recorte". O identificador e o link do pedido esperando o GO passam por filtro (formato, esquema, sem credencial).

O lint de documento do contrato (`lint_document()`) também passa neste SKILL.md, no README desta skill, na linha do índice do README da raiz e nas falas. Ele é de melhor esforço: a garantia vem da lista fechada, não da lista de sinônimos. As regras locais (não mover nem criar issue sem o ok, não criar dentro do período, não marcar concluída, não usar chave real, não devolver nota numérica) continuam valendo no SKILL.md, nas falas e na saída do script.

## Passo a passo

### 1. Combinar o recorte e a issue

Confirme o repositório (e, se for grande, a pasta ou os arquivos do pedido) e a issue do GoEkin em que o veredito será registrado. Sem o recorte, não varra o projeto inteiro no escuro.

### 2. Ler o recorte

Só leitura, e só no recorte combinado. Não use chave real, não fale com produção, não instale dependência e não grave nada no repositório. O ponto de partida automático é:

```bash
python3 skills/goekin-security-review/scripts/check_security.py --project-dir /caminho/do/projeto
```

O script **só lê** e escreve a contagem, o checklist, os achados e o plano na saída padrão. Não grava no repositório. Não chama `git merge`, `git push`, `gh pr merge` nem `save_issue`. Não faz pedido de rede e não lê variável de ambiente para se autenticar. Valores que parecem segredo ou dado pessoal nunca saem no relatório: só o arquivo e a linha.

Se já houver um pedido de mudança esperando o GO, ou uma lista curta de arquivos do recorte, passe isso em `--signals` (um JSON temporário **fora** do projeto, com `waiting_authorization` e `files`). O plano coloca um segredo exposto antes de uma vulnerabilidade crítica, e esta antes do pedido que espera o GO. Sem arquivo de sinais, o script infere só o que está no recorte.

A saída 0 é um parecer válido, inclusive com achados. A saída 1 é entrada inválida (pasta ausente, arquivo de sinais ausente ou JSON malformado) ou uma fala que quebraria a guarda: trate como erro, não invente um recorte limpo. Com `--json`, a mesma decisão vem em `counts`, `counts_text`, `total`, `shown`, `truncated`, `items`, `findings`, `plan`, `situation`, `final_action_id`, `final_action` (o texto fixo) e `text`.

### 3. Mostrar o parecer e registrar o veredito

Fale o parecer (indicação, não um selo), a contagem por severidade no topo e, para cada achado, a severidade, a evidência e a correção, em linguagem simples. Diga que a busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades. Em dependências e em serviços, diga **não verificado ao vivo**. Use o texto do script (ou o equivalente em [`references/falas.md`](references/falas.md)). Não reescreva a última frase; se precisar dizer mais, diga antes dela.

Registre o veredito num comentário assinado na issue ligada, **sem o valor** de nenhum segredo ou dado pessoal.

### 4. Propor o plano e só abrir issue com o ok

Mostre o plano, com o segredo exposto primeiro. Se houver segredo, peça a ela que troque a chave primeiro e depois tire do código e do histórico; só apagar não resolve. Pergunte quais achados a pessoa quer anotar. Sem o ok, não crie issue.

Para cada item aprovado: `save_issue` só em Backlog, sem período de trabalho. Se já existir issue cobrindo o mesmo assunto, comente nela; não crie outra. Não mova para a fazer. Se algum item já espera o GO e não há segredo exposto nem vulnerabilidade crítica, a última frase da fala é o texto fixo de `review_and_go`.

## Não faça

- Criar issue sem o ok, fora do Backlog, dentro de um período de trabalho, ou duplicada.
- Mover issue para a fazer, entrar no projeto, fazer merge, publicar, ou chamar `git merge`, `git push` ou `gh pr merge`.
- Sugerir o merge, mesmo quando a revisão já está pronta.
- Gravar no repositório que você está só lendo.
- Usar chave real, falar com produção, ou expor chave, token ou dado pessoal.
- Dar "ok" a dependências ou serviços sem verificação real, ou omitir **não verificado ao vivo**.
- Apresentar o parecer como um selo de segurança, ou devolver uma nota numérica.
- Omitir a contagem por severidade, a ressalva de que a busca é por padrões ou o total quando a lista é cortada.
- Copiar o `gss_guard.py` da `goekin-guardrails` para esta pasta.

## Critérios de pronto

- Cada achado tem severidade, evidência (arquivo e linha, nunca o valor) e correção sugerida.
- Os achados só viram issue em Backlog com o ok da pessoa. A ação é sempre dela. Segredo exposto vem primeiro; depois, vulnerabilidade crítica; depois, o que está mais perto de terminar.
- O parecer é uma indicação, não um selo. A saída mostra a contagem de achados por severidade, com o total quando a lista é cortada, e diz que a busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades. O que não foi checado ao vivo vem marcado como **não verificado ao vivo**.
- Toda última frase vem da lista fechada do `gss-guard/2`: `rotate_key` com segredo exposto, `fix` com vulnerabilidade crítica, `review_and_go` só com pedido esperando o GO e sem segredo nem crítica, e nunca o GO com segredo ou crítica.
- O lint de documento passa no SKILL.md, no README da skill, na linha do índice e nas falas.
- Esta skill não grava no projeto, não usa chave real e não fala com produção.
- A `goekin-workflow` e a `goekin-explain` são referenciadas pelo nome e pelo contrato, com fallback se a explain não estiver no checkout.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-security-review/tests -v
python3 skills/goekin-security-review/scripts/check_skill.py
python3 skills/goekin-security-review/tests/sabotage.py
python3 skills/goekin-security-review/tests/sabotage.py --fallback
```

A suíte cria as pastas temporárias numa pasta de rascunho só dela, apagada no fim; um teste roda a suíte com `TMPDIR` vazio e confere que nada sobrou. As sabotagens rodam no modo módulo (com a `goekin-guardrails` na cópia) e no modo fallback (sem ela).
