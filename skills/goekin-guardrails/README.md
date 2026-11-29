# goekin-guardrails

Checagem automática antes da mudança seguir (segredo, falta de teste, mudança grande sem revisão). Como usar a skill: [`SKILL.md`](SKILL.md).

Esta skill também é a **fonte** do contrato compartilhado **`gss-guard/1`**, que as outras skills da GSS usam para duas regras:

1. detectar e redigir segredos **por família**, nunca ecoando o valor;
2. barrar fala que sugira merge **pela ação**, não pela palavra, e exigir "revise e dê o GO" quando houver PR.

## Contrato `gss-guard/1`

- **Nome:** `gss-guard/1` (constante `CONTRACT`).
- **Módulo:** `skills/goekin-guardrails/scripts/gss_guard.py`. Só biblioteca padrão do Python 3.10+.
- **Versão:** o número depois da barra muda só se uma função, um formato ou um id existente mudar de sentido. Acrescentar família ou sinônimo não muda a versão.

### Segredos

| Nome | Tipo | Contrato |
|---|---|---|
| `SECRET_FAMILIES` | `tuple[SecretFamily]` | Cada família tem `id` (estável), `label` (leigo, em português) e `pattern`. |
| `FAMILY_IDS` | `tuple[str]` | Os ids, na ordem. |
| `find_secrets(text, *, skip_placeholders=True)` | `list[SecretHit]` | Cada hit tem `family`, `label`, `line`, `start` e `end`. **Não tem o valor.** Linhas com cara de placeholder (`example`, `changeme`, `<...>`, `$VAR`, `process.env`…) são puladas, exceto na família `public_env_secret`. |
| `has_secret(text, *, skip_placeholders=True)` | `bool` | Atalho de `find_secrets`. |
| `redact(text)` | `str` | Troca **só o valor** de cada segredo por `[REDACTED:<id da família>]` (constante `REDACTION_FORMAT`). Nunca deixa prefixo nem sufixo do valor. Na redação, placeholder **não** é pulado: na dúvida, esconde. É idempotente, e um texto já redigido não acusa segredo em `find_secrets`. |

Famílias (ids): `private_key`, `jwt`, `slack_token` (`xox[abprs]-`), `openai_project_key` (`sk-proj-`), `openai_key` (`sk-`), `github_pat` (`github_pat_`), `github_token` (`ghp_`, `gho_`, `ghs_`, `ghu_`, `ghr_`), `stripe_secret_key` (`sk_live_`, `sk_test_`), `stripe_restricted_key` (`rk_live_`, `rk_test_`), `webhook_secret` (`whsec_`), `goekin_key` (`gk_`), `supabase_secret` (`sb_secret_`), `aws_access_key` (`AKIA…`), `bearer_token` (`Authorization: Bearer <token>`), `url_password` (`scheme://user:senha@host`, redige só a senha), `public_env_secret` (`NEXT_PUBLIC_*_SECRET_KEY` e qualquer `SECRET`, `PRIVATE`, `SERVICE_ROLE` ou `PASSWORD` em variável pública `NEXT_PUBLIC_`, `NUXT_PUBLIC_`, `EXPO_PUBLIC_`, `VITE_`, `REACT_APP_`, `GATSBY_`, `PUBLIC_`), `password_assignment` (`password = …`, `token: …`, `senha=…`, com ou sem aspas).

### Guarda de merge

| Nome | Tipo | Contrato |
|---|---|---|
| `MERGE_SYNONYMS` | `tuple[MergeSynonym]` | Cada forma tem `id` (estável), `lang` e `pattern` (com conjugações). |
| `SYNONYM_IDS` | `tuple[str]` | Os ids, na ordem. |
| `find_merge_suggestions(text)` | `list[MergeHit]` | Cada hit tem `synonym` (id), `phrase` e `sentence` (índice). Todas as formas que casarem são devolvidas. Uma negação no mesmo trecho, até 4 palavras antes ("nunca faça o merge", "não deve entrar no projeto", "sem mesclar"), não conta. |
| `GO_ACTION` | `str` | `"revise e dê o GO"`. |
| `check_speech(text, *, has_pr, blocked=False)` | `list[SpeechProblem]` | Cada problema tem `code` e `detail`. Códigos: `merge_suggestion` (alguma forma de sugerir merge, em qualquer ramo), `missing_go_action` (há PR, não há bloqueio e a **última frase** não traz "revise e dê o GO") e `go_while_blocked` (há bloqueio e a última frase pede o GO em vez da correção). Lista vazia = fala ok. |

Sinônimos (ids): `merge` (merge, mergear, mergeie, merged…), `mesclar`, `integrar` (com objeto: a mudança, a branch, a main, o projeto…), `juntar` (idem), `entrar_no_projeto`, `entrar_na_main`, `autorizar_a_entrada`, `subir_para_a_main`, `colocar_na_main` (colocar/botar na main, em produção, no ar), `aprovar_e_publicar`, `publicar` (com objeto), `deploy`, `land`, `ship`, `squash`, `rebase_and_merge`, `integrate`, `push_to_main`, `approve_and_publish`, `accept_the_pr`.

A guarda vale para **toda fala** que vai para a pessoa: os ramos genéricos do script (inclusive o "deu tudo certo"), as `references/falas.md` e os comentários. Não se aplica a texto de instrução para o agente que **proíbe** merge (por exemplo, a lista "Não faça").

### CLI

Lê de stdin e escreve em stdout. Saída `0` = ok, `2` = achou, `1` = erro de uso.

```bash
python3 skills/goekin-guardrails/scripts/gss_guard.py contract             # JSON: nome, ids, formato, GO_ACTION
python3 skills/goekin-guardrails/scripts/gss_guard.py redact               # texto redigido
python3 skills/goekin-guardrails/scripts/gss_guard.py scan-secrets         # JSON [{family, label, line}], sem valores
python3 skills/goekin-guardrails/scripts/gss_guard.py check-speech --has-pr [--blocked]  # JSON [{code, detail}]
```

## Como outra skill usa (por nome e contrato, com fallback)

Os PRs da GSS não são empilhados: uma skill pode estar num checkout em que a `goekin-guardrails` ainda não existe. Então a skill **não copia** o `gss_guard.py`; ela procura pelo nome e confere o contrato:

```python
import importlib.util
from pathlib import Path

def load_gss_guard():
    """Devolve o módulo gss-guard/1 da goekin-guardrails, ou None (aí vale o fallback)."""
    path = Path(__file__).resolve().parents[2] / "goekin-guardrails" / "scripts" / "gss_guard.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("gss_guard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module if getattr(module, "CONTRACT", "") == "gss-guard/1" else None
```

Regras do fallback (quando `load_gss_guard()` devolve `None`):

- Avisar, uma vez, na saída: `gss-guard/1 não encontrado; usando fallback local`.
- Manter os mesmos nomes de função e o mesmo formato (`redact` devolve `[REDACTED:<id>]`, `check_speech` devolve `merge_suggestion` / `missing_go_action` / `go_while_blocked`), para os testes da skill rodarem igual nos dois casos.
- Ser **mais** restritivo, nunca menos: na dúvida, redigir (por exemplo, qualquer sequência de 20 ou mais letras, dígitos, `_` ou `-` e qualquer senha em `scheme://user:senha@host`) e recusar a fala que tenha qualquer forma de merge.
- Quando a `goekin-guardrails` estiver no checkout, o fallback não é usado e as famílias e sinônimos vêm só daqui. Família ou sinônimo novo entra **aqui**, não na skill consumidora.

## Testes e sabotagens

```bash
python3 -m unittest discover -s skills/goekin-guardrails/tests -v
python3 skills/goekin-guardrails/tests/sabotage.py
```
