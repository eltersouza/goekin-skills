# `goekin-next-step`

Responde "o que eu faço agora?" com uma só ação no board, o link da issue e o motivo, em linguagem simples. Só lê: não move issue, não cria issue, não chama git nem gh e não grava no repositório.

## Como a fala é montada

A última frase de toda fala é um texto fixo da lista fechada de ações finais do contrato `gss-guard/2`, da `goekin-guardrails`:

- `review_and_go`, quando o pedido de mudança está pronto e espera a autorização;
- `fix`, quando há trava (inclusive no pedido pronto, mas travado), nunca o GO;
- `wait`, para seguir no que está em andamento, começar o próximo item ou acompanhar a revisão;
- `ask_ok_move_to_todo` e `ask_ok_create_backlog_issue`, que pedem o ok da pessoa.

O `scripts/advise.py` monta a fala com `compose_speech()` e confere com `check_speech()`. O carregador (`scripts/gss_guard_loader.py`) é cópia fiel do de referência da guardrails, com o mesmo fallback local. Detalhes em [`SKILL.md`](SKILL.md) e modelos em [`references/falas.md`](references/falas.md).

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-next-step/tests -v
python3 skills/goekin-next-step/scripts/check_skill.py
python3 skills/goekin-next-step/tests/sabotage.py
python3 skills/goekin-next-step/tests/sabotage.py --fallback
```

O `check_skill.py` passa o lint de documento do contrato (`lint_document()`) neste README, no `SKILL.md`, na linha do índice do README da raiz e nas falas.
