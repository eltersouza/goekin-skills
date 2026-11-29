# `goekin-merge-coach`

Soma três resultados que já existem (a revisão, o teste e a checagem automática) e devolve um parecer binário, em linguagem simples: **Pode** ou **Ainda não**, com o motivo e uma próxima ação. Quem dá o GO é a pessoa. A skill não mexe no projeto, não chama git nem gh e não muda o estado da issue.

## Como a fala é montada

A última frase de toda fala é um texto fixo da lista fechada de ações finais do contrato `gss-guard/2`, da `goekin-guardrails`:

- `review_and_go`, no **Pode**;
- `fix` ou `rotate_key`, no **Ainda não** com bloqueio, reprovação ou ajuste pedido;
- `wait`, no **Ainda não** porque falta um resultado.

O `scripts/advise.py` monta a fala com `compose_speech()` e confere com `check_speech()`. O carregador (`scripts/gss_guard_loader.py`) é cópia fiel do de referência da guardrails, com o mesmo fallback local. Detalhes em [`SKILL.md`](SKILL.md) e modelos em [`references/falas.md`](references/falas.md).

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-merge-coach/tests -v
python3 skills/goekin-merge-coach/scripts/check_skill.py
python3 skills/goekin-merge-coach/tests/sabotage.py
python3 skills/goekin-merge-coach/tests/sabotage.py --fallback
```

O `check_skill.py` passa o lint de documento do contrato (`lint_document()`) neste README, no `SKILL.md`, na linha do índice do README da raiz e nas falas.
