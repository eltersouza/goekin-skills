# Falas leigas da checagem

Modelos para o que a pessoa ouve. Seguem o contrato da `goekin-explain`: linguagem simples, e uma única próxima ação no fechamento. O relatório pode listar vários bloqueios; a última frase é sempre a ação mais urgente (segredo primeiro).

## bloqueio-segredo

A mudança traz um valor que parece uma chave ou senha num arquivo do projeto. Se isso entrar, essa chave pode vazar e precisa ser trocada. Peça para tirar esse valor do arquivo, guardar fora do código, e trocar a chave se ela já tiver sido compartilhada.

## bloqueio-sem-teste

A mudança altera o funcionamento do sistema e não veio com nenhum teste. Sem isso, um problema pode entrar no projeto sem ninguém perceber. Peça para incluir pelo menos um teste que cubra o que mudou, e só então repetir esta checagem.

## bloqueio-mudanca-grande

A mudança é grande e ainda não foi olhada por outra pessoa. Entrar assim aumenta a chance de um problema passar despercebido. Peça uma revisão desta mudança antes de autorizar a entrada no projeto.

## sem-bloqueio

A checagem automática não encontrou chave no código, nem falta de teste, nem mudança grande sem revisão. A entrada no projeto ainda depende da sua autorização. Pode autorizar a entrada desta mudança no projeto, se estiver de acordo.

## varios-bloqueios

A checagem encontrou mais de um problema, e o mais urgente é um valor que parece uma chave num arquivo. Os outros também precisam ser resolvidos antes de autorizar a entrada. Peça para tirar esse valor do arquivo e trocar a chave, e só então repetir esta checagem.
