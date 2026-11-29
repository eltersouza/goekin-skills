# `goekin-health-check`

Faz um diagnóstico periódico do projeto (testes, dependências, segredos, backup e ambientes), com uma nota de 0 a 100, a nota de cada item, um checklist explicado e um plano de melhoria. A nota é uma indicação, não um selo. Só lê: não cria issue, não chama git nem gh, não instala rotina e não grava no repositório.

## Como a fala é montada

A última frase de toda fala é um texto fixo da lista fechada de ações finais do contrato `gss-guard/2`, da `goekin-guardrails`:

- `rotate_key`, quando há segredo exposto, mesmo que exista pedido esperando o GO; nunca o GO;
- `review_and_go`, quando há pedido de mudança esperando a autorização e nenhum segredo;
- `ask_ok_create_backlog_issue`, quando há o que melhorar, pedindo o ok da pessoa;
- `wait`, quando só backup e ambientes ficaram parciais e pedem conferência fora do repositório.

O `scripts/check_health.py` procura segredos com `find_secrets()`, monta a fala com `compose_speech()` e confere com `check_speech()`. O carregador (`scripts/gss_guard_loader.py`) é cópia fiel do de referência da guardrails, com o mesmo fallback local. Detalhes em [`SKILL.md`](SKILL.md) e modelos em [`references/falas.md`](references/falas.md).

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-health-check/tests -v
python3 skills/goekin-health-check/scripts/check_skill.py
python3 skills/goekin-health-check/tests/sabotage.py
python3 skills/goekin-health-check/tests/sabotage.py --fallback
```

O `check_skill.py` passa o lint de documento do contrato (`lint_document()`) neste README, no `SKILL.md`, na linha do índice do README da raiz e nas falas.
