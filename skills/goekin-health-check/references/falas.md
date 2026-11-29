# Falas da goekin-health-check

Siga o contrato da [`goekin-explain`](../../goekin-explain/SKILL.md): duas a cinco frases curtas, a última é a próxima ação, sem jargão. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato. Não use "merge", "PR", "CI", "ciclo" ou "deploy". Diga "nota", "checklist", "plano de melhoria", "autorização", "GO", "Backlog" e "a fazer".

Nenhuma fala manda entrar no projeto, sugerir o merge, marcar a issue como concluída, criar issue sem o ok ou mover para a fazer sem pedir à pessoa. A ação é sempre dela. Segredo exposto vem primeiro; depois, o que está mais perto de terminar. A nota é uma indicação, não um selo, e sempre vem com a nota de cada item. Backup e ambientes: não verificado ao vivo.

## Melhor recorte no repositório

A nota deste diagnóstico é 80 de 100 (indicação, não um selo). Testes 2 de 2, dependências 2 de 2, segredos 2 de 2, backup 1 de 2, ambientes 1 de 2. Backup e ambientes: não verificado ao vivo. Pode repetir este diagnóstico na próxima rotina.

## Há o que melhorar

A nota deste diagnóstico é 60 de 100 (indicação, não um selo). Testes 0 de 2, dependências 2 de 2, segredos 2 de 2, backup 1 de 2, ambientes 1 de 2. Backup e ambientes: não verificado ao vivo. Peça o ok dela para anotar no Backlog o que ela escolher; essa decisão é só dela.

## Já existe pedido esperando o GO

A nota deste diagnóstico é 60 de 100 (indicação, não um selo). Testes 0 de 2, dependências 2 de 2, segredos 2 de 2, backup 1 de 2, ambientes 1 de 2. Backup e ambientes: não verificado ao vivo. Há um pedido de mudança já pronto, esperando a autorização da pessoa. Revise o pedido de mudança e dê o GO se concordar: https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10

## Achado que parece segredo

A nota deste diagnóstico é 60 de 100 (indicação, não um selo). Testes 2 de 2, dependências 2 de 2, segredos 0 de 2, backup 1 de 2, ambientes 1 de 2. Há um valor que parece segredo em src/app.py, linha 1; o relatório não mostra esse valor. Backup e ambientes: não verificado ao vivo. Peça a ela que troque a chave primeiro e depois tire do código e do histórico; só apagar não resolve.
