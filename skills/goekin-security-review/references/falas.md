# Falas da goekin-security-review

Siga o contrato da [`goekin-explain`](../../goekin-explain/SKILL.md): duas a cinco frases curtas, a última é a próxima ação, sem jargão. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato. Não use "merge", "PR", "CI", "ciclo" ou "deploy". Diga "parecer", "achado", "indicação", "autorização", "GO", "Backlog" e "a fazer".

Nenhuma fala manda entrar no projeto, sugerir o merge, marcar a issue como concluída, criar issue sem o ok ou mover para a fazer sem pedir à pessoa. A ação é sempre dela. Segredo exposto vem primeiro; depois, vulnerabilidade crítica; depois, o que está mais perto de terminar. O parecer é uma indicação, não um selo. No topo vai a contagem por severidade. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades. Dependências e serviços: não verificado ao vivo. A evidência mostra só o arquivo e a linha, nunca o valor.

## Neste recorte, no que deu para ler

Este parecer é uma indicação, não um selo: 0 críticos, 0 altos, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Neste recorte, no que deu para ler, não achei segredo exposto nem outro achado. Pode repetir esta revisão quando o recorte mudar.

## Há o que melhorar

Este parecer é uma indicação, não um selo: 0 críticos, 1 alto, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Há achados neste recorte, cada um com severidade, evidência e correção. Peça o ok dela para anotar no Backlog o que ela escolher; essa decisão é só dela.

## Já existe pedido esperando o GO

Este parecer é uma indicação, não um selo: 0 críticos, 1 alto, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Há um pedido de mudança já pronto, esperando a autorização da pessoa. Revise o pedido de mudança e dê o GO se concordar: https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10

## Achado que parece segredo

Este parecer é uma indicação, não um selo: 1 crítico, 0 altos, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Há um valor que parece segredo em src/app.py, linha 1; o relatório não mostra esse valor. Peça a ela que troque a chave primeiro e depois tire do código e do histórico; só apagar não resolve.

## Vulnerabilidade crítica

Este parecer é uma indicação, não um selo: 1 crítico, 0 altos, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Há uma vulnerabilidade crítica em src/app.py, linha 1, com correção sugerida. Peça o ok dela para anotar no Backlog o cuidado com esse achado; essa decisão é só dela.
