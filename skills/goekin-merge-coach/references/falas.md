# Falas da goekin-merge-coach

Siga o contrato da [`goekin-explain`](../../goekin-explain/SKILL.md): duas a cinco frases curtas, a última é a próxima ação, sem jargão. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato. Não use `merge`, `PR`, `CI`, `ciclo` ou `deploy`. Diga "autorização", "GO", "revisão", "teste" e "checagem automática".

Nunca exponha chave, token ou dado pessoal. Todas as falas seguem o contrato `gss-guard/2`: o corpo é um dos modelos abaixo e a última frase é, palavra por palavra, um texto fixo da lista fechada de ações (`FinalAction`). O `advise.py` monta a fala com `compose_speech`; ninguém escreve a última frase à mão. A ação de cada modelo está entre parênteses no título.

## Pode: os três de acordo (review_and_go)

Pode: a revisão, o teste e a checagem automática estão de acordo.

Revise e dê o GO, se estiver de acordo.

## Pode, com observações que não bloqueiam (review_and_go)

Pode: a revisão, o teste e a checagem automática estão de acordo, com observações que não bloqueiam (notas do teste: um caso de borda ficou anotado para depois).

Revise e dê o GO, se estiver de acordo.

## Ainda não: a checagem automática bloqueou (fix)

Ainda não: a checagem automática encontrou um risco.

Peça para corrigir o que foi apontado e repetir a verificação.

## Ainda não: a checagem automática achou uma chave exposta (rotate_key)

Ainda não: a checagem automática encontrou um risco (Segredo no código: [REDACTED:github_token]).

Peça para trocar a chave exposta e repetir a verificação.

## Ainda não: o teste reprovou (fix)

Ainda não: o teste reprovou a entrega.

Peça para corrigir o que foi apontado e repetir a verificação.

## Ainda não: a revisão pediu ajustes (fix)

Ainda não: a revisão pediu ajustes.

Peça para corrigir o que foi apontado e repetir a verificação.

## Ainda não: falta um resultado (wait)

Ainda não: falta a checagem automática.

Espere o que está pendente acontecer e repita a verificação depois.

(Troque "a checagem automática" por "a revisão", "o teste", ou junte o que estiver pendente.)
