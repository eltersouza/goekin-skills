# Falas da goekin-merge-coach

Siga o contrato da [`goekin-explain`](../../goekin-explain/SKILL.md): duas a cinco frases curtas, a última é a próxima ação, sem jargão. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato. Não use "merge", "PR", "CI", "ciclo" ou "deploy". Diga "autorização", "GO", "revisão", "teste" e "checagem automática".

Nunca exponha chave, token ou dado pessoal. Todas as falas passam na guarda do contrato `gss-guard/1`: nenhuma sugere juntar a mudança ao projeto; com "Pode", a última frase é "Revise e dê o GO"; com "Ainda não", é a correção.

## Pode (os três de acordo)

Pode: a revisão, o teste e a checagem automática estão de acordo. Revise e dê o GO, se concordar.

## Pode, com observações que não bloqueiam

Pode: a revisão, o teste e a checagem automática estão de acordo, com observações que não bloqueiam (notas do teste: um caso de borda ficou anotado para depois). Revise e dê o GO, se concordar.

## Ainda não: a checagem automática bloqueou

Ainda não: a checagem automática encontrou um risco. Peça para corrigir o que a checagem apontou e repetir a verificação.

## Ainda não: o teste reprovou

Ainda não: o teste reprovou a entrega. Peça para corrigir o que o teste apontou e repetir a verificação.

## Ainda não: a revisão pediu ajustes

Ainda não: a revisão pediu ajustes. Peça para fazer os ajustes da revisão e pedir uma nova olhada.

## Ainda não: falta um resultado

Ainda não: falta a checagem automática. Peça para completar o que falta antes de decidir.

(Troque "a checagem automática" por "a revisão", "o teste", ou junte o que estiver pendente.)
