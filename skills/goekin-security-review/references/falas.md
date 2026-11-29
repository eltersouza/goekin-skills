# Falas da goekin-security-review

Siga o contrato da [`goekin-explain`](../../goekin-explain/SKILL.md): duas a cinco frases curtas, a última é a próxima ação, sem jargão. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato. Não use `merge`, `PR`, `CI`, `ciclo` ou `deploy`. Diga "parecer", "achado", "indicação", "autorização", "GO", "Backlog" e "a fazer".

Nunca exponha chave, token ou dado pessoal: a fala mostra só o arquivo, a linha e, no segredo, a família do achado, nunca o valor. O parecer é uma indicação, não um selo, e abre com a contagem de achados por severidade; quando a lista é cortada, a contagem diz o total. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades. Dependências e serviços: não verificado ao vivo. Todas as falas seguem o contrato `gss-guard/2`: o corpo é o modelo fixo abaixo e a última frase é, palavra por palavra, um texto fixo da lista fechada de ações (`FinalAction`). O `check_security.py` monta a fala com `compose_speech`; ninguém escreve a última frase à mão. Cada título diz a situação e a ação final da lista, entre parênteses. Os exemplos usam recortes sintéticos, o pedido GOE-10, um `eval(` em `src/calc.py`, um HTML sem filtro em `src/view.js` e um token de teste em `src/app.py`, e são exatamente a saída do script.

## Nenhum achado no recorte (clean → wait)

Este parecer é uma indicação, não um selo: 0 críticos, 0 altos, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Neste recorte, no que deu para ler, não achei segredo exposto nem outro achado.

Espere o que está pendente acontecer e repita a verificação depois.

## Há o que melhorar (findings → ask_ok_create_backlog_issue)

Este parecer é uma indicação, não um selo: 0 críticos, 1 alto, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Há 1 achado neste recorte, com severidade, evidência e correção.

Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.

## Já existe pedido esperando o GO (waiting → review_and_go)

Este parecer é uma indicação, não um selo: 0 críticos, 1 alto, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Há um pedido de mudança pronto (GOE-10), esperando a sua autorização. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Revise e dê o GO, se estiver de acordo.

## Vulnerabilidade crítica (critical → ask_ok_create_backlog_issue)

Este parecer é uma indicação, não um selo: 1 crítico, 0 altos, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Há uma vulnerabilidade crítica (uso de eval) em src/calc.py, linha 1, com correção sugerida.

Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.

## Achado que parece segredo (secret → rotate_key)

Este parecer é uma indicação, não um selo: 2 críticos, 0 altos, 0 médios, 0 baixos. A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo. Há um valor que parece segredo em src/app.py, linha 1 (token do GitHub); o relatório não mostra esse valor. Depois de trocar a chave, tire o valor do código e do histórico; só apagar não resolve.

Peça para trocar a chave exposta e repetir a verificação.
