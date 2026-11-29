# Falas da goekin-health-check

Siga o contrato da [`goekin-explain`](../../goekin-explain/SKILL.md): duas a cinco frases curtas, a última é a próxima ação, sem jargão. Não use `merge`, `PR`, `CI`, `ciclo` ou `deploy`. Diga "nota", "checklist", "plano de melhoria", "autorização", "GO", "Backlog" e "a fazer".

Nunca exponha chave, token ou dado pessoal: a fala mostra só o arquivo, a linha e a família do achado, nunca o valor. A nota é uma indicação, não um selo, e sempre vem com a nota de cada item. Backup e ambientes: não verificado ao vivo. Todas as falas seguem o contrato `gss-guard/2`: o corpo é o modelo fixo abaixo e a última frase é, palavra por palavra, um texto fixo da lista fechada de ações (`FinalAction`). O `check_health.py` monta a fala com `compose_speech`; ninguém escreve a última frase à mão. Cada título diz a situação e a ação final da lista, entre parênteses. Os exemplos usam recortes sintéticos, o pedido GOE-10 e um token de teste em `src/app.py`, e são exatamente a saída do script.

## Melhor recorte no repositório (repeat → wait)

A nota deste diagnóstico é 80 de 100 (indicação, não um selo): testes 2 de 2, dependências 2 de 2, segredos 2 de 2, backup 1 de 2, ambientes 1 de 2. Backup e ambientes: não verificado ao vivo. Só backup e ambientes ficaram parciais, porque pedem conferência fora do repositório.

Espere o que está pendente acontecer e repita a verificação depois.

## Há o que melhorar (improve → ask_ok_create_backlog_issue)

A nota deste diagnóstico é 60 de 100 (indicação, não um selo): testes 0 de 2, dependências 2 de 2, segredos 2 de 2, backup 1 de 2, ambientes 1 de 2. Backup e ambientes: não verificado ao vivo. O plano de melhoria tem 3 itens, começando por ambientes.

Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.

## Já existe pedido esperando o GO (waiting → review_and_go)

A nota deste diagnóstico é 60 de 100 (indicação, não um selo): testes 0 de 2, dependências 2 de 2, segredos 2 de 2, backup 1 de 2, ambientes 1 de 2. Backup e ambientes: não verificado ao vivo. Há um pedido de mudança pronto (GOE-10), esperando a sua autorização. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Revise e dê o GO, se estiver de acordo.

## Achado que parece segredo (secret → rotate_key)

A nota deste diagnóstico é 40 de 100 (indicação, não um selo): testes 0 de 2, dependências 2 de 2, segredos 0 de 2, backup 1 de 2, ambientes 1 de 2. Backup e ambientes: não verificado ao vivo. Há um valor que parece segredo em src/app.py, linha 1 (token do GitHub); o relatório não mostra esse valor. Depois de trocar a chave, tire o valor do código e do histórico; só apagar não resolve.

Peça para trocar a chave exposta e repetir a verificação.
