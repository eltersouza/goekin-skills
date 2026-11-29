# Falas da goekin-next-step

Siga o contrato da [`goekin-explain`](../../goekin-explain/SKILL.md): duas a cinco frases curtas, a última é a próxima ação, sem jargão. Não use `merge`, `PR`, `CI`, `ciclo` ou `deploy`. Diga "pedido de mudança", "autorização", "GO", "revisão", "período atual", "a fazer" e "em andamento".

Nunca exponha chave, token ou dado pessoal. Todas as falas seguem o contrato `gss-guard/2`: o corpo é o modelo fixo abaixo e a última frase é, palavra por palavra, um texto fixo da lista fechada de ações (`FinalAction`). O `advise.py` monta a fala com `compose_speech`; ninguém escreve a última frase à mão. Cada título diz a próxima ação no board e a ação final da lista, entre parênteses. Os exemplos usam a GOE-10 ("corrigir o login") e a trava GOE-9, e são exatamente a saída do script.

## Pedir o GO no pedido de mudança (ask_authorization → review_and_go)

Próximo passo: revisar o pedido de mudança da GOE-10 (corrigir o login). Motivo: a revisão já está pronta e espera a sua autorização. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Revise e dê o GO, se estiver de acordo.

## Pedido de mudança pronto, mas travado (unblock_review → fix)

Próximo passo: destravar o pedido de mudança da GOE-10 (corrigir o login). Motivo: a revisão está pronta, mas o pedido de mudança espera a GOE-9. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Peça para corrigir o que foi apontado e repetir a verificação.

## Continuar o que já está em andamento (continue → wait)

Próximo passo: continuar a GOE-10 (corrigir o login). Motivo: ela já está em andamento. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Espere o que está pendente acontecer e repita a verificação depois.

## Destravar o que está em andamento (unblock → fix)

Próximo passo: destravar a GOE-10 (corrigir o login). Motivo: ela está em andamento, mas espera a GOE-9. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Peça para corrigir o que foi apontado e repetir a verificação.

## Começar o item a fazer (start → wait)

Próximo passo: começar a GOE-10 (corrigir o login). Motivo: é a de maior prioridade no período atual. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Espere o que está pendente acontecer e repita a verificação depois.

## Destravar o item a fazer (unblock → fix)

Próximo passo: destravar a GOE-10 (corrigir o login). Motivo: ela está na fila, mas espera a GOE-9. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Peça para corrigir o que foi apontado e repetir a verificação.

## Acompanhar a revisão (wait_review → wait)

Próximo passo: acompanhar a revisão da GOE-10 (corrigir o login). Motivo: não há outro item a fazer agora. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Espere o que está pendente acontecer e repita a verificação depois.

## Pedir para mover do Backlog (ask_to_move → ask_ok_move_to_todo)

Próximo passo: trazer do Backlog a GOE-10 (corrigir o login). Motivo: é a de maior prioridade no Backlog e o período atual não tem item a fazer. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.

Me dê o ok para mover a issue para Todo, se concordar.

## Nada no board (nothing → ask_ok_create_backlog_issue)

Não há item no board para indicar agora.

Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.
