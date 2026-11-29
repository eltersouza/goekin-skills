# `goekin-security-review`

Faz uma revisão de segurança e de LGPD de um pedido de mudança ou de uma área do código, ligada à issue do GoEkin, com a contagem de achados por severidade e cada achado com severidade, evidência (só o arquivo e a linha) e correção. Não há nota numérica: o parecer é uma indicação, não um selo, e a busca é por padrões. Só lê: não cria issue, não chama git nem gh e não grava no repositório.

## Como a fala é montada

A última frase de toda fala é um texto fixo da lista fechada de ações finais do contrato `gss-guard/2`, da `goekin-guardrails`:

- `rotate_key`, quando há segredo exposto, mesmo que exista crítica ou pedido esperando o GO; nunca o GO;
- `fix`, quando há vulnerabilidade crítica (sem segredo), mesmo que exista pedido esperando o GO; nunca o GO;
- `ask_ok_create_backlog_issue`, quando há só achados altos, médios ou baixos, pedindo o ok da pessoa;
- `review_and_go`, quando há pedido de mudança esperando a autorização, sem segredo nem crítica;
- `wait`, quando não há achado no recorte.

O `scripts/check_security.py` procura segredos com `find_secrets()`, monta a fala com `compose_speech()` e confere com `check_speech()`. O carregador (`scripts/gss_guard_loader.py`) é cópia fiel do de referência da guardrails, com o mesmo fallback local. Detalhes em [`SKILL.md`](SKILL.md) e modelos em [`references/falas.md`](references/falas.md).

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-security-review/tests -v
python3 skills/goekin-security-review/scripts/check_skill.py
python3 skills/goekin-security-review/tests/sabotage.py
python3 skills/goekin-security-review/tests/sabotage.py --fallback
```

O `check_skill.py` passa o lint de documento do contrato (`lint_document()`) neste README, no `SKILL.md`, na linha do índice do README da raiz e nas falas.
