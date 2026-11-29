---
name: goekin-security-review
description: Faz uma revisão de segurança e de LGPD de um pedido de mudança ou de uma área do código, ligada à issue do GoEkin, com veredito e achados (severidade, evidência e correção). Nunca expõe o valor de um segredo. Use quando pedirem "revisão de segurança", "tem dado pessoal neste recorte?", "checa a LGPD" ou "olha este pedido sob o ângulo da segurança".
---

# goekin-security-review: revisão de segurança e de LGPD

## Anuncie que esta skill está em uso

- **Ao começar**, a primeira linha da resposta é `**GSS · goekin-security-review**`, seguida de uma frase com o que vai fazer. Assim a pessoa sabe qual skill da suíte está ativa, mesmo sem tê-la chamado pelo nome.
- **Ao terminar, ou ao passar para outra skill**, diga `GSS · goekin-security-review concluída` e, se houver, a próxima (`Próxima: <skill>`).
- Os comentários que postar no GoEkin levam a assinatura `**<Agente>, via GSS · goekin-security-review**`.

Esta skill **só lê e indica**. Ela revisa um recorte (um pedido de mudança ou uma área do código), aponta achados de segurança e de LGPD — cada um com **severidade**, **evidência** (só o arquivo e a linha) e **correção sugerida** — e registra o veredito na issue ligada. O parecer é uma **indicação, não um selo**. Os achados **só viram issue em Backlog com o ok da pessoa**. A ação é sempre dela.

Segue a [`goekin-workflow`](../goekin-workflow/SKILL.md): não move nada para a fazer sem ordem humana, não entra no projeto, não marca a issue como concluída e não cria issue sem o ok. As falas seguem o contrato da [`goekin-explain`](../goekin-explain/SKILL.md): frases curtas, sem jargão, uma próxima ação. Se a explain ainda não estiver neste checkout, mantenha o mesmo contrato.

Não substitui a [`goekin-guardrails`](../goekin-guardrails/SKILL.md) (checagem automática antes de entrar no projeto) nem a [`goekin-health-check`](../goekin-health-check/SKILL.md) (diagnóstico periódico). A detecção de segredos referencia a guardrails **pelo nome e pelo contrato** (nunca ecoar o valor; só o arquivo e a linha; as mesmas famílias de chave). Se a guardrails ainda não estiver neste checkout, use o fallback desta skill. **Não copie** os arquivos dela para cá e não empilhe o PR.

Nunca use chave real, nunca fale com produção e nunca exponha chave, token ou dado pessoal.

## Quando usar

- A pessoa pede uma revisão de segurança ou de LGPD de um pedido de mudança ou de uma área do código.
- Depois de um parecer da `goekin-guardrails`, quando couber ir além da checagem automática.

Não use para autorizar a entrada no projeto, nem para fazer o merge. Não use como diagnóstico periódico geral (isso é da `goekin-health-check`).

## Os achados e o plano

Cada achado traz severidade (`critica`, `alta`, `media` ou `baixa`), evidência e correção. A evidência de um segredo ou de um dado pessoal mostra **só o arquivo e a linha**, nunca o valor.

O parecer é uma **indicação, não um selo**. Não há escala numérica. No topo da saída aparece só a **contagem de achados por severidade** (por exemplo, "2 críticos, 1 alto, 3 médios"). Nada fica "ok" sem verificação real. O que não foi checado ao vivo (varredura de dependências e conversa com serviços) vem marcado com todas as letras como **não verificado ao vivo**, e o máximo nesses itens é "parcial".

A busca é **por padrões** e **não garante que o projeto esteja livre de vulnerabilidades**. Além dos padrões já cobertos (eval, pickle.loads, shell=True, chamada insegura ao sistema, HTML sem filtro, certificado desligado), entram como críticos:

- SQL montado por concatenação ou interpolação de string com entrada da pessoa (consulta parametrizada não entra);
- migration do Supabase ou do Postgres que cria tabela sem habilitar RLS (CREATE TABLE sem `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`; tabela temporária ou com RLS habilitada não entra);
- chave `service_role` ou outra chave secreta em código do cliente ou em variável pública (`NEXT_PUBLIC_*`, `VITE_*`, `EXPO_PUBLIC_*`; chave anon pública não entra);
- rota de API que altera dados (POST, PUT, PATCH ou DELETE) sem nenhuma checagem de autenticação (rota com auth não entra);
- CORS com `"*"` junto com credenciais (origem restrita, ou `"*"` sem credenciais, não entra).

A ordem do plano:

1. **segredo exposto** vem sempre em primeiro lugar, antes até de uma vulnerabilidade crítica e de um pedido esperando o GO. A ação indicada é trocar a chave primeiro e depois tirar do código e do histórico; só apagar não resolve;
2. vulnerabilidade crítica;
3. o que já espera a autorização da pessoa (o GO) — o que está mais perto do fim;
4. os demais achados, da maior para a menor severidade.

A fala deixa a decisão com a pessoa. Nunca sugira o merge, nunca entre no projeto por conta própria e nunca crie a issue no silêncio.

## Passo a passo

### 1. Combinar o recorte e a issue

Confirme o repositório (e, se for grande, a pasta ou os arquivos do pedido) e a issue do GoEkin em que o veredito será registrado. Sem o recorte, não varra o projeto inteiro no escuro.

### 2. Ler o recorte

Só leitura, e só no recorte combinado. Não use chave real, não fale com produção, não instale dependência e não grave nada no repositório. O ponto de partida automático é:

```bash
python3 skills/goekin-security-review/scripts/check_security.py --project-dir /caminho/do/projeto
```

O script **só lê** e escreve o parecer, o checklist e o plano na saída padrão. Não grava no repositório. Não chama `git merge`, `git push`, `gh pr merge` nem `save_issue`. Não faz pedido de rede e não lê variável de ambiente para se autenticar. Valores que parecem segredo ou dado pessoal nunca saem no relatório: só o arquivo e a linha.

Se já houver um pedido de mudança esperando o GO, ou uma lista curta de arquivos do recorte, passe isso em `--signals` (um JSON temporário **fora** do projeto). O plano coloca um segredo exposto antes de uma vulnerabilidade crítica, e esta antes do pedido que espera o GO. Sem arquivo de sinais, o script infere só o que está no recorte.

A saída 0 é um parecer válido, inclusive com achados. A saída 1 é entrada inválida (pasta ausente ou JSON malformado): trate como erro, não invente um recorte limpo. Com `--json`, a mesma decisão vem em `items`, `findings`, `plan` e `text`.

### 3. Mostrar o parecer e registrar o veredito

Fale o parecer (indicação, não um selo), a contagem por severidade no topo, e, para cada achado, a severidade, a evidência e a correção, em linguagem simples. Diga que a busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades. Em dependências e em serviços, diga **não verificado ao vivo**. Modelos estão em [`references/falas.md`](references/falas.md).

Registre o veredito num comentário assinado na issue ligada, **sem o valor** de nenhum segredo ou dado pessoal.

### 4. Propor o plano e só abrir issue com o ok

Mostre o plano, com o segredo exposto primeiro. Se houver segredo, peça a ela que troque a chave primeiro e depois tire do código e do histórico; só apagar não resolve. Pergunte quais achados a pessoa quer anotar. Sem o ok, não crie issue.

Para cada item aprovado: `save_issue` só em **Backlog**, sem período de trabalho. Se já existir issue cobrindo o mesmo assunto, comente nela; não crie outra. Não mova para a fazer. Se algum item já espera o GO, a próxima ação da pessoa é revisar o pedido e dar o GO se concordar — nunca sugerir o merge.

## Não faça

- Criar issue sem o ok, fora do Backlog, dentro de um período de trabalho, ou duplicada.
- Mover issue para a fazer, entrar no projeto, fazer merge, publicar, ou chamar `git merge`, `git push` ou `gh pr merge`.
- Sugerir o merge, mesmo quando a revisão já está pronta.
- Gravar no repositório que você está só lendo.
- Usar chave real, falar com produção, ou expor chave, token ou dado pessoal.
- Dar "ok" a dependências ou serviços sem verificação real, ou omitir **não verificado ao vivo**.
- Apresentar o parecer como um selo de segurança, ou devolver uma nota numérica.
- Omitir a contagem por severidade ou a ressalva de que a busca é por padrões.
- Copiar os arquivos da `goekin-guardrails` para esta pasta.

## Critérios de pronto

- Cada achado tem severidade, evidência (arquivo e linha, nunca o valor) e correção sugerida.
- Os achados só viram issue em Backlog com o ok da pessoa. A ação é sempre dela. Segredo exposto vem primeiro; depois, vulnerabilidade crítica; depois, o que está mais perto de terminar. A skill nunca sugere o merge.
- O parecer é uma indicação, não um selo. A saída mostra a contagem de achados por severidade e diz que a busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades. O que não foi checado ao vivo vem marcado como **não verificado ao vivo**.
- Nada nesta skill grava no projeto, usa chave real ou fala com produção.
- A `goekin-workflow`, a `goekin-explain` e a `goekin-guardrails` são referenciadas pelo nome e pelo contrato, com fallback se ainda não estiverem no checkout.
