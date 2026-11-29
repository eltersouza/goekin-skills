# Falas da goekin-architecture-decision

Siga o contrato da [`goekin-explain`](../../goekin-explain/SKILL.md): duas a cinco frases curtas, a última é a próxima ação, sem jargão. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato. Não use "merge", "PR", "CI", "ciclo" ou "deploy". Diga "registro de decisão", "pedido de mudança", "ramo separado", "autorização", "GO", "Backlog" e "a fazer".

Nenhuma fala manda entrar no projeto, sugerir o merge, marcar a issue como concluída, criar issue sem o ok ou mover para a fazer sem pedir à pessoa. A ação é sempre dela. O registro nunca é gravado direto na principal: ele sai de um ramo separado, num pedido de mudança. Um registro aceito não se reescreve; quem muda de ideia escreve outro que o substitua. O texto nunca contém segredo, e a fala nunca mostra o valor: só o arquivo e a linha.

Os modelos abaixo são exatamente o texto que o `adr.py` devolve nestes casos; os testes comparam um com o outro.

## Registro preparado

Preparei o registro de decisão ADR-0001, ligado à issue GOE-12. Ele nasce como proposta; aceitar a decisão é com a pessoa. O arquivo é docs/adr/0001-usar-postgres-como-banco.md, e entra num pedido de mudança que sai de um ramo separado, nunca direto na principal. Revise o texto e diga se posso criar o arquivo e abrir o pedido de mudança.

## Registro que substitui outro

Preparei o registro de decisão ADR-0002, ligado à issue GOE-13. Ele nasce como proposta; aceitar a decisão é com a pessoa. O arquivo é docs/adr/0002-trocar-postgres-por-outro-banco.md, e entra num pedido de mudança que sai de um ramo separado, nunca direto na principal. Ele substitui o ADR-0001, e só a linha de status do antigo muda. Revise o texto e diga se posso criar o arquivo e abrir o pedido de mudança.

## Faltam dados

Faltam o contexto, a decisão, as alternativas e as consequências do registro de decisão. Não vou inventar esse texto, porque a decisão é da pessoa. Peça a ela que conte o que falta e rode de novo.

## Alternativa sem motivo

Faltou o motivo de não haver alternativa. Um registro sem alternativas precisa dizer, na mesma frase, por que nenhuma serviu. Peça a ela que complete, por exemplo: nenhuma alternativa viável, porque o prazo não permite.

## Título repetido

Já existe o ADR-0001, com o mesmo título. Um registro não se duplica nem se reescreve depois de aceito: quem muda de ideia escreve outro que o substitua. Peça a ela que diga se esta é uma decisão nova que substitui o ADR-0001.

## Segredo no texto

Parece haver uma chave ou senha no campo contexto. Não mostro o valor e não preparo o registro. Peça a ela que tire o segredo do texto e, se ele for real, troque a chave primeiro.

## Conferência em ordem

Conferi 2 registros de decisão em docs/adr e achei tudo em ordem. Cada um tem o modelo, o link da issue e um status válido. Pode repetir a conferência depois de mudar um registro.

## Conferência com problemas

Conferi 1 registro de decisão e achei 1 problema, o primeiro em 0001-sem-issue.md. Os demais vêm na lista, cada um com arquivo e linha. Peça para corrigir os registros apontados e repita a conferência.

## Conferência com segredo

Conferi 1 registro de decisão e achei 1 problema, o primeiro em 0001-com-segredo.md, linha 7. Os demais vêm na lista, cada um com arquivo e linha. Nenhum valor de segredo aparece no resultado. Peça para trocar a chave primeiro e depois tirar do texto e do histórico; só apagar não resolve.

## Ainda sem registros

Ainda não há registros de decisão em docs/adr. Não há nada a conferir. Pode repetir a conferência depois do primeiro registro.
