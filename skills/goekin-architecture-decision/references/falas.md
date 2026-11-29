# Falas da goekin-architecture-decision

Siga o contrato da [`goekin-explain`](../../goekin-explain/SKILL.md): duas a cinco frases curtas, a última é a próxima ação, sem jargão. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato. Não use `merge`, `PR`, `CI`, `ciclo` ou `deploy`. Diga "registro de decisão", "pedido de mudança", "ramo separado", "autorização", "GO", "Backlog" e "a fazer".

Nenhuma fala manda sugerir a entrada da mudança, marcar a issue como concluída, criar issue sem o ok ou mover para a fazer sem pedir à pessoa. A ação é sempre dela. O registro sai de um ramo separado, num pedido de mudança. Um registro aceito não se reescreve; quem muda de ideia escreve outro que o substitua. O texto nunca contém segredo, e a fala nunca mostra o valor: só o campo, o arquivo e a linha.

Todas as falas seguem o contrato `gss-guard/2`: o corpo é o modelo fixo abaixo e a última frase é, palavra por palavra, um texto fixo da lista fechada de ações (`FinalAction`). O `adr.py` monta a fala com `compose_speech`; ninguém escreve a última frase à mão. Cada título diz a situação e a ação final da lista, entre parênteses. Os modelos abaixo são exatamente o texto que o `adr.py` devolve nestes casos, com a issue GOE-12 (ou GOE-13) e a pasta `docs/adr`; os testes comparam um com o outro.

## Registro preparado (draft → wait)

Preparei o registro de decisão ADR-0001, ligado à issue GOE-12, como proposta; aceitar a decisão é com a pessoa. O arquivo fica em docs/adr, com o número 0001, e sai de um ramo separado num pedido de mudança, nunca direto na principal. Mostre o texto à pessoa e só crie o arquivo e abra o pedido de mudança com o ok dela.

Espere o que está pendente acontecer e repita a verificação depois.

## Registro que substitui outro (draft → wait)

Preparei o registro de decisão ADR-0002, ligado à issue GOE-13, como proposta; aceitar a decisão é com a pessoa. O arquivo fica em docs/adr, com o número 0002, e sai de um ramo separado num pedido de mudança, nunca direto na principal. Ele substitui o ADR-0001, e só a linha de status do antigo muda. Mostre o texto à pessoa e só crie o arquivo e abra o pedido de mudança com o ok dela.

Espere o que está pendente acontecer e repita a verificação depois.

## Pedido de mudança já aberto (draft_pr → review_and_go)

Preparei o registro de decisão ADR-0001, ligado à issue GOE-12, como proposta; aceitar a decisão é com a pessoa. O arquivo fica em docs/adr, com o número 0001, e sai de um ramo separado num pedido de mudança, nunca direto na principal. O pedido de mudança já está aberto, e o comentário da issue leva o link.

Revise e dê o GO, se estiver de acordo.

## Faltam dados (input → fix)

Faltam o contexto, a decisão, as alternativas e as consequências do registro de decisão. Não vou inventar esse texto, porque a decisão é da pessoa. Peça a ela que conte o que falta.

Peça para corrigir o que foi apontado e repetir a verificação.

## Alternativas vazias (input → fix)

As alternativas vieram vazias ou só com um marcador, como N/A ou um traço. O registro precisa mostrar o que foi descartado e por quê. Peça a ela as alternativas ou, se não houve nenhuma, o motivo.

Peça para corrigir o que foi apontado e repetir a verificação.

## Alternativa sem motivo (input → fix)

Faltou o motivo de não haver alternativa. Um registro sem alternativas precisa dizer, na mesma frase, por que nenhuma serviu. Peça a ela que complete, por exemplo: nenhuma alternativa viável, porque o prazo não permite.

Peça para corrigir o que foi apontado e repetir a verificação.

## Campo com quebra de linha (input → fix)

O campo título veio com quebra de linha, caractere de controle ou formato que não é texto. Não mostro o valor e não preparo o registro, porque isso poderia mudar o modelo. Peça a ela o campo numa linha só.

Peça para corrigir o que foi apontado e repetir a verificação.

## Link do pedido de mudança com credencial (input → fix)

O endereço do pedido de mudança não é um link limpo: traz usuário, senha, token ou parâmetros. Não mostro o endereço e não o uso no registro. Se havia senha ou token nele, troque primeiro e peça a ela o link sem nada disso.

Peça para corrigir o que foi apontado e repetir a verificação.

## Título repetido (conflict → fix)

Já existe o ADR-0001, com o mesmo título. Um registro não se duplica nem se reescreve depois de aceito: quem muda de ideia escreve outro que o substitua. Peça a ela que diga se esta é uma decisão nova que substitui o ADR-0001.

Peça para corrigir o que foi apontado e repetir a verificação.

## Segredo no texto (secret → rotate_key)

Parece haver uma chave ou senha no campo contexto. Não mostro o valor e não preparo o registro. Depois de trocar a chave, peça a ela que tire o segredo do texto.

Peça para trocar a chave exposta e repetir a verificação.

## Conferência em ordem (check_ok → wait)

Conferi 2 registros de decisão em docs/adr e achei tudo em ordem. Cada um tem o modelo, o link da issue e um status válido.

Espere o que está pendente acontecer e repita a verificação depois.

## Conferência com problemas (check_problems → fix)

Conferi 1 registro de decisão e achei 1 problema, o primeiro em 0001-sem-issue.md. Os demais vêm na lista, cada um com arquivo e linha.

Peça para corrigir o que foi apontado e repetir a verificação.

## Conferência com segredo (check_secret → rotate_key)

Conferi 1 registro de decisão e achei 1 problema, o primeiro em 0001-com-segredo.md, linha 7. Os demais vêm na lista, cada um com arquivo e linha. Nenhum valor de segredo aparece no resultado. Depois de trocar a chave, tire o valor do texto e do histórico; só apagar não resolve.

Peça para trocar a chave exposta e repetir a verificação.

## Ainda sem registros (check_empty → wait)

Ainda não há registros de decisão em docs/adr. Não há nada a conferir.

Espere o que está pendente acontecer e repita a verificação depois.
