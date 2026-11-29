# Falas leigas da checagem

Modelos para o que a pessoa ouve. Seguem o contrato da `goekin-explain`: linguagem simples, e uma única próxima ação no fechamento. O relatório pode listar vários bloqueios; a ação final é a do bloqueio mais urgente (segredo primeiro).

A última frase de cada fala é sempre um texto fixo da lista fechada do contrato `gss-guard/2` (`FINAL_ACTION_TEMPLATES` em `scripts/gss_guard.py`), sem trocar palavras. Com bloqueio, a ação é a correção. Sem bloqueio e com a proposta de mudança aberta, a ação é "revise e dê o GO".

## bloqueio-segredo

A mudança traz um valor que parece uma chave ou senha num arquivo do projeto. Se isso for adiante, essa chave pode vazar. Peça para trocar a chave exposta e repetir a verificação.

## bloqueio-sem-teste

A mudança altera o funcionamento do sistema e não veio com nenhum teste. Sem isso, um problema pode passar sem ninguém perceber. Peça para corrigir o que foi apontado e repetir a verificação.

## bloqueio-mudanca-grande

A mudança é grande e ainda não foi olhada por outra pessoa. Seguir assim aumenta a chance de um problema passar despercebido. Peça para corrigir o que foi apontado e repetir a verificação.

## sem-bloqueio-com-proposta

A checagem automática não encontrou chave no código, nem falta de teste, nem mudança grande sem revisão. A decisão continua sendo sua. Revise e dê o GO, se estiver de acordo.

## sem-bloqueio-sem-proposta

A checagem automática não encontrou chave no código, nem falta de teste, nem mudança grande sem revisão. Ainda não existe a proposta de mudança para você olhar. Espere o que está pendente acontecer e repita a verificação depois.

## varios-bloqueios

A checagem encontrou mais de um problema, e o mais urgente é um valor que parece uma chave num arquivo. Os outros também precisam ser resolvidos. Peça para trocar a chave exposta e repetir a verificação.
