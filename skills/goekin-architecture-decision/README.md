# `goekin-architecture-decision`

Registra uma decisão de arquitetura (ADR) no repositório, ligada à issue do GoEkin, sempre por pedido de mudança, num ramo separado, e nunca direto na principal. O `scripts/adr.py` só lê: o `draft` prepara o texto do registro, o ramo, a linha do índice e o comentário para a issue; o `check` confere os registros que já existem. Quem dá o GO é a pessoa.

## Como a fala é montada

A última frase de toda fala é um texto fixo da lista fechada de ações finais do contrato `gss-guard/2`, da `goekin-guardrails`:

- `wait`, no rascunho pronto sem pedido de mudança aberto e na conferência em ordem ou sem registros;
- `review_and_go`, no rascunho com o pedido de mudança já aberto (`--pr-url` limpo);
- `fix`, em entrada incompleta ou inválida, em conflito e na conferência com problemas;
- `rotate_key`, quando há segredo num campo ou num registro.

O `adr.py` monta a fala com `compose_speech()` e confere com `check_speech()`. Os segredos saem do `find_secrets()` do contrato, e o texto livre passa por `redact()`. O carregador (`scripts/gss_guard_loader.py`) é cópia fiel do de referência da guardrails, com o mesmo fallback local. Alternativas vazias (N/A, traço, "Nenhuma.") e "nenhuma alternativa" sem motivo são recusadas; todo campo é sanitizado; o `--pr-url` não aceita credencial. Detalhes em [`SKILL.md`](SKILL.md) e modelos em [`references/falas.md`](references/falas.md).

## Testes

Na raiz deste repositório:

```bash
python3 -m unittest discover -s skills/goekin-architecture-decision/tests -v
python3 skills/goekin-architecture-decision/scripts/check_skill.py
python3 skills/goekin-architecture-decision/tests/sabotage.py
python3 skills/goekin-architecture-decision/tests/sabotage.py --fallback
```

O `check_skill.py` passa o lint de documento do contrato (`lint_document()`) neste README, no `SKILL.md`, na linha do índice do README da raiz e nas falas.
