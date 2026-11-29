# Falas leigas da checagem

Modelos para o que a pessoa ouve. Seguem o contrato da `goekin-explain`: linguagem simples, e uma única próxima ação no fechamento. O relatório pode listar vários bloqueios; a última frase é sempre a ação mais urgente (segredo primeiro).

Todas passam na guarda de merge do contrato `gss-guard/1` (`scripts/gss_guard.py`): nenhuma fala sugere juntar a mudança ao projeto. Quando já existe a proposta de mudança aberta, a última frase é sempre "revise e dê o GO".

## bloqueio-segredo

A mudança traz um valor que parece uma chave ou senha num arquivo do projeto. Se isso for adiante, essa chave pode vazar e precisa ser trocada. Peça para tirar esse valor do arquivo, guardar fora do código, e trocar a chave se ela já tiver sido compartilhada.

## bloqueio-sem-teste

A mudança altera o funcionamento do sistema e não veio com nenhum teste. Sem isso, um problema pode passar sem ninguém perceber. Peça para incluir pelo menos um teste que cubra o que mudou, e só então repetir esta checagem.

## bloqueio-mudanca-grande

A mudança é grande e ainda não foi olhada por outra pessoa. Seguir assim aumenta a chance de um problema passar despercebido. Peça uma revisão desta mudança a outra pessoa, e só então repita esta checagem.

## sem-bloqueio-com-proposta

A checagem automática não encontrou chave no código, nem falta de teste, nem mudança grande sem revisão. A decisão continua sendo sua. Revise e dê o GO, se estiver de acordo.

## sem-bloqueio-sem-proposta

A checagem automática não encontrou chave no código, nem falta de teste, nem mudança grande sem revisão. Ainda não existe a proposta de mudança para você olhar. Peça para abrir a proposta de mudança e, quando ela estiver aberta, revise e dê o GO.

## varios-bloqueios

A checagem encontrou mais de um problema, e o mais urgente é um valor que parece uma chave num arquivo. Os outros também precisam ser resolvidos. Peça para tirar esse valor do arquivo e trocar a chave, e só então repetir esta checagem.
