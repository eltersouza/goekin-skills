---
name: goekin-onboarding
description: Guia um iniciante (vibe coder) do pedido até a primeira retrospectiva, em linguagem leiga, recomendando as skills certas em cada etapa e sem exigir que a pessoa entenda status, PR ou ciclo. Use quando pedirem para começar no GoEkin, no modo iniciante, "me guia", "não sei por onde começar", ou quando a pessoa quiser ir da ideia à primeira publicação com acompanhamento. Também use quando o onboarding tiver sido instalado no projeto e um usuário novo precisar desse caminho.
---

# goekin-onboarding: modo iniciante, do pedido à retrospectiva

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-onboarding**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-onboarding concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Quando passar o trabalho para uma skill do núcleo, anuncie a troca. Ao voltar para falar com a pessoa, anuncie de novo a `goekin-onboarding` e, se for explicar um artefato, `Próxima: goekin-explain`.
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-onboarding**`.

Esta skill é a **porta de entrada**. Ela não refaz o trabalho das outras: carrega a skill certa em cada etapa e traduz o resultado para a pessoa. O fluxo que vale sempre é o da [`goekin-workflow`](../goekin-workflow/SKILL.md).

## Quando usar

- A pessoa é iniciante, vibe coder, ou pede para ser guiada da ideia até a primeira versão publicada.
- Um projeto acabou de receber a GSS e alguém precisa desse caminho.

Não use quando a pessoa já souber a etapa e pedir uma skill específica (`faz o QA`, `implementa a GOE-123`): vá direto a essa skill. Não use para instalar a suíte sozinha (isso é da [`goekin-install`](../goekin-install/SKILL.md)) nem só para traduzir um artefato (isso é da [`goekin-explain`](../goekin-explain/SKILL.md)).

## Como falar com a pessoa

A pessoa **não precisa** entender status, proposta de mudança ou período de trabalho. Você acompanha essas peças; ela só ouve o que aconteceu e o que faz agora.

Toda fala sua para ela segue o contrato da [`goekin-explain`](../goekin-explain/SKILL.md):

1. Até 5 frases, sem lista, tabela ou jargão.
2. Primeiro o que aconteceu; a **última** frase é a única próxima ação, endereçada a ela.
3. Se a skill do núcleo devolver um texto técnico, traduza antes de mostrar. Detalhes técnicos só entram se ela pedir.

Exemplos de fala estão em [`references/falas.md`](references/falas.md). Leia-os antes da primeira etapa nesta conversa.

Se a `goekin-explain` ainda não estiver neste checkout, não invente jargão no lugar dela: mantenha o mesmo contrato (até 5 frases, uma ação, linguagem simples).

## Como usar as outras skills

Carregue a skill e siga o `SKILL.md` dela. Não copie os passos para cá. A tabela é o mapa, não o manual:

| Etapa | Skill | O que você faz aqui | O que a pessoa ouve |
|---|---|---|---|
| Instalar a suíte no projeto | [`goekin-install`](../goekin-install/SKILL.md) | Grava o bloco da GSS em `AGENTS.md` e `CLAUDE.md`, se ela quiser | Que as instruções dos agentes ficam no projeto, sem apagar o que já existia |
| Entender o pedido | [`goekin-spec`](../goekin-spec/SKILL.md) (ou [`goekin-intake`](../goekin-intake/SKILL.md) se ela colar um texto pronto) | Entrevista ou transforma o texto; a issue nasce em **Backlog** | O resumo do que foi combinado, para ela confirmar |
| Deixar a tarefa pronta | [`goekin-plan-issue`](../goekin-plan-issue/SKILL.md) | Completa a issue; **não** muda o status | Que a tarefa está clara o bastante para começar, quando ela mandar |
| Montar o primeiro período | [`goekin-plan-cycle`](../goekin-plan-cycle/SKILL.md) | Propõe o que cabe; **só aplica** com ordem explícita dela | Quais tarefas cabem, e o pedido de ela escolher |
| Fazer a mudança | [`goekin-implement-issue`](../goekin-implement-issue/SKILL.md) | Branch, código, PR; **sem merge** | Que a mudança foi feita e ainda não entrou no projeto |
| Testar | [`goekin-qa`](../goekin-qa/SKILL.md) | Veredito; a issue vai para revisão, nunca para concluída | O parecer em linguagem simples e a próxima ação |
| Preparar a publicação | [`goekin-release`](../goekin-release/SKILL.md) | Changelog e notas em **rascunho**; não publica | O rascunho, para ela revisar antes de ir ao ar |
| Olhar para trás | [`goekin-retro`](../goekin-retro/SKILL.md) | Aprendizados; ações só viram issue em **Backlog** com o ok dela | O que funcionou, o que mudar, e se ela quer registrar as ações |

Se `goekin-install` ainda não estiver neste checkout, não invente um instalador: siga o restante do fluxo e deixe a instalação para quando a skill estiver disponível.

## Passo a passo

Siga **uma etapa por vez**. No fim de cada uma, pare e use o contrato da explain (uma ação). Não antecipe a etapa seguinte sem o ok dela.

### 1. Acolher e combinar o caminho

Diga, em poucas frases, que você vai do que ela quer construir até a primeira versão publicada, e que em cada passo ela só precisa decidir uma coisa. Pergunte o que ela quer construir agora.

### 2. Instalar a GSS no projeto

Se o projeto ainda não tem o bloco da GSS, ofereça instalá-lo com a `goekin-install` (os dois arquivos, `AGENTS.md` e `CLAUDE.md`). Só rode com o ok dela. Se a regra do GoEkin como gestor ainda não existe, a `goekin-workflow` pergunta uma vez (único, principal ou nenhuma); não antecipe essa pergunta no lugar dela.

### 3. Transformar o pedido em tarefa

Passe para a `goekin-spec` (ou a `goekin-intake`). Pergunte o contexto que o workflow exige (time, projeto, milestone) **antes** de criar. A issue entra em **Backlog**, sem período de trabalho. Volte e explique o que ficou combinado.

Se a issue estiver rasa, use a `goekin-plan-issue` para completá-la, ainda sem mudar o status.

### 4. Propor o primeiro período de trabalho

Use a `goekin-plan-cycle` para montar a proposta. Mostre em linguagem leiga o que cabe e o que fica para depois. **Não coloque tarefa no período nem a mova para a fazer** enquanto ela não disser, com ordem explícita, o que entra.

Se o time não usa período de trabalho, diga isso em linguagem simples e siga pela ordem das tarefas, ainda assim só começando com ordem dela.

### 5. Fazer, testar e só então entrar no projeto

Com a ordem de começar uma tarefa, use a `goekin-implement-issue`. Depois, a `goekin-qa`. Traduza o parecer. O merge **não** é desta skill nem da de implementação: só acontece com a autorização explícita dela (o GO). Se o parecer for reprovado, a próxima ação é ela mandar corrigir; a issue permanece em revisão até o humano decidir.

### 6. Preparar a primeira publicação

Quando houver algo autorizado e já no projeto, use a `goekin-release` para o rascunho. Nada vai ao ar, e nada vai a um cliente, sem a revisão dela.

### 7. Fechar o primeiro período com uma retrospectiva

No fim do período, use a `goekin-retro`. As ações que ela aceitar viram issues em **Backlog**. Encerrar o período (`complete_cycle`) é só dela, com ordem direta.

## Regras que esta skill nunca quebra

- Issue nova entra em **Backlog**, sem período, e o contexto é perguntado antes de criar.
- **A fazer (Todo)** só com ordem explícita da pessoa, à mão ou mandando você mover. A proposta do período não é essa ordem.
- **Concluída (Done)** só com ordem explícita, e só depois do merge.
- Não faça merge, não publique, não envie nada a cliente e não exponha chave, token ou dado pessoal.
- Não peça que a pessoa escolha um status pelo nome técnico, nem que ela aprenda o que é PR, ciclo ou burn-down.

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-onboarding/tests -v
python3 skills/goekin-onboarding/scripts/check_skill.py
```

A checagem confirma o contrato desta skill (etapas, skills apontadas, regras de status e falas leigas). **Não substitui** uma sessão com um vibe coder de verdade.

## Não faça

- Duplicar a entrevista, o plano, o código, o veredito, as notas ou a retro: carregue a skill do núcleo.
- Mover issue para a fazer, para concluída ou para um período sem ordem explícita.
- Fazer merge, publicar ou falar com a pessoa em jargão.
- Empilhar, neste PR, os arquivos da `goekin-install` ou da `goekin-explain`.
