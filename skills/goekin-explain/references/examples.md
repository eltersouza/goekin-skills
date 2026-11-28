# Exemplos canônicos

Cada exemplo tem um artefato e a explicação leiga esperada. A checagem automática valida só o bloco **Explicação**. Use-os como modelo, não como texto único: a situação real manda.

## issue-pronta-para-comecar

### Artefato

Issue "Entrar no sistema com a conta do Google". Estado: já foi decidido fazer, ninguém começou. O que precisava estar pronto já está escrito: a pessoa entra com a conta do Google e, se recusar, continua com e-mail e senha.

### Explicação

Essa tarefa é para a pessoa entrar no sistema também com a conta do Google, não só com e-mail e senha. O que precisava estar pronto já foi combinado, e ainda ninguém começou. Pode pedir para começar essa tarefa.

## pr-esperando-autorizacao

### Artefato

Proposta de mudança da correção da tela de login, ainda não entrou no projeto. A verificação automática passou. A issue ligada está esperando autorização.

### Explicação

A correção da tela de login já foi feita e a verificação automática passou. Ela ainda não entrou no projeto: está esperando você autorizar. Pode autorizar a entrada dessa correção no projeto.

## veredito-reprovado

### Artefato

Parecer de teste da correção que impede uma chave de apagar a configuração de períodos de trabalho do dono do time. O código foi considerado certo, mas os testes não cobriam um caso: se alguém reenviasse só uma parte da configuração, a do dono podia ser apagada. Parecer: reprovado, só por essa falta de teste.

### Explicação

A correção da configuração do time foi testada e ainda não está boa para entrar: o código parece certo, mas um caso importante ficou sem teste. Enquanto esse teste não existir, a correção não deve entrar no projeto. Peça para incluir o teste que falta e só então autorizar a entrada.

## veredito-aprovado

### Artefato

Parecer de teste da mesma correção, depois que os testes passaram a cobrir o caso que faltava. Parecer: aprovado. A proposta ainda não entrou no projeto.

### Explicação

A correção da configuração do time foi testada de novo e agora cobre o caso que faltava. Está de acordo com o que tinha sido combinado. Falta só a sua autorização para ela entrar no projeto. Pode autorizar a entrada dessa correção no projeto.

## ciclo-atrasado

### Artefato

Período de trabalho atual, dia 12 de 14. Terminaram 8 das 13 partes combinadas; o esperado para hoje era 11. Uma tarefa grande está em andamento há 6 dias, sem atualização. No ritmo atual, parte do trabalho deve ficar para depois.

### Explicação

Neste período de trabalho, o time já terminou menos do que o combinado para hoje, e no ritmo atual uma parte deve ficar para depois. O maior risco é uma tarefa grande parada há vários dias. Decida se tira essa tarefa grande deste período para o restante caber no prazo.

## ciclo-no-ritmo

### Artefato

Período de trabalho atual, dia 7 de 14. Terminaram o que era esperado para hoje. Não há tarefa parada nem bloqueio novo. A projeção é terminar o que foi combinado no prazo.

### Explicação

Neste período de trabalho, o time está no ritmo combinado e deve dar tempo de terminar o que foi planejado. Não apareceu nada que impeça o time de avançar. Pode seguir o plano e olhar de novo no próximo acompanhamento.
