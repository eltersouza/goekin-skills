# goekin-guardrails

Checagem automática antes do GO (segredo, falta de teste, mudança grande sem revisão). Como usar a skill: [`SKILL.md`](SKILL.md).

Esta skill também é a **fonte** do contrato compartilhado **`gss-guard/2`**, que as outras skills da GSS usam para duas regras:

1. **Garantia:** toda fala gerada por script termina numa ação de uma **lista fechada**, com texto fixo. O `merge` não está na lista e não pode ser montado.
2. detectar e redigir segredos **por família**, nunca ecoando o valor.

E uma rede extra, de **melhor esforço**: o lint de sinônimos de `merge`, aplicado às falas, ao `SKILL.md` e a este README.

## Contrato `gss-guard/2`

- **Nome e versão:** `CONTRACT = "gss-guard/2"`, `CONTRACT_NAME = "gss-guard"`, `CONTRACT_VERSION = 2`.
- **Módulo:** `skills/goekin-guardrails/scripts/gss_guard.py`. Só biblioteca padrão do Python 3.10+.
- **Quando a versão muda:** quando uma função, um formato, um id ou a lista fechada de ações muda de sentido. Acrescentar família ou sinônimo não muda a versão. Mudar a lista de ações sempre muda.

### Mudanças da versão 1 para a 2

| O que mudou | Por quê |
|---|---|
| Lista fechada de ações finais (`FinalAction`, `FINAL_ACTION_TEMPLATES`, `compose_speech`, `final_action_of`, `allowed_final_actions`) | A garantia deixa de depender de uma lista de palavras. |
| `check_speech` exige que a última frase seja **exatamente** um texto fixo. Códigos novos: `unknown_final_action` e `action_not_allowed`. Com bloqueio, o GO em **qualquer** frase é `go_while_blocked`. | Decisão do PM: com bloqueio, a ação é corrigir e o GO ali é erro. |
| `"no"` saiu das negações; dupla negação e negação com "problema", "motivo", "deixe de"… não negam | "no" é preposição em português ("entre no projeto"). Na dúvida, conta como sugestão. |
| `find_secrets` decide placeholder pelo **valor**; marca na linha (`$`, `todo`, `example`…) só rebaixa `confidence` para `"low"` | Um segredo real numa linha com `# todo` sumia. |
| `url_password` aceita senha com `@` e `/` e endereço sem usuário (`redis://:senha@host`) | A redação deixava sobra da senha. |
| `password_assignment` cobre `SECRET_KEY=`, `*_SECRET_KEY=`, `PRIVATE_KEY=`, `SUPABASE_SERVICE_ROLE_KEY=` com valor cru, mínimo de 8 caracteres | Valores crus escapavam. |
| `lint_document` e a CLI `lint-doc` | O lint passa a valer para `SKILL.md` e README. |
| Normalização Unicode (NFKC, sem caractere de largura zero) antes do lint | Letras largas e espaço invisível escapavam. |
| Seis sinônimos novos | Formas que o QA achou fora da lista. |
| Carregador de referência com `try/except`, versão mínima e famílias mínimas | Ver "Como outra skill usa". |

Uma skill que só aceite `gss-guard/1` passa a cair no fallback até ser atualizada para o carregador desta versão.

### Garantia: lista fechada de ações finais

| Id (`FinalAction`) | Texto fixo (`FINAL_ACTION_TEMPLATES`) | Vale quando |
|---|---|---|
| `review_and_go` | Revise e dê o GO, se estiver de acordo. | Há PR e não há bloqueio (aí é a única) |
| `fix` | Peça para corrigir o que foi apontado e repetir a verificação. | Há bloqueio, ou não há PR |
| `ask_ok_move_to_todo` | Me dê o ok para mover a issue para Todo, se concordar. | Não há PR nem bloqueio |
| `ask_ok_create_backlog_issue` | Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar. | Não há PR nem bloqueio |
| `rotate_key` | Peça para trocar a chave exposta e repetir a verificação. | Há bloqueio por segredo, ou não há PR |
| `wait` | Espere o que está pendente acontecer e repita a verificação depois. | Não há PR nem bloqueio |

| Nome | Contrato |
|---|---|
| `FinalAction` | Enum fechado com os seis ids. `FinalAction("merge")` levanta `ValueError`. |
| `FINAL_ACTION_TEMPLATES` | `MappingProxyType` (imutável): um texto, uma frase, por ação. |
| `allowed_final_actions(*, has_pr, blocked)` | Com bloqueio: `fix` e `rotate_key`. Com PR sem bloqueio: só `review_and_go`. Sem PR: as outras cinco. |
| `GO_ACTION` | `"revise e dê o GO"`, a ação de `review_and_go`. |
| `final_action_text(action)` | O texto fixo. Qualquer coisa que não seja membro do enum (inclusive o texto) levanta `TypeError`. |
| `compose_speech(body, action, *, has_pr, blocked)` | Corpo redigido + linha em branco + texto fixo. `TypeError` se a ação não for do enum; `SpeechError(code)` se a ação não valer no estado, se o corpo pedir o GO ou se o lint achar `merge` no corpo. |
| `final_action_of(text)` | A ação da última frase se ela for exatamente um texto fixo; senão `None`. |
| `check_speech(text, *, has_pr, blocked=False)` | Lista de `SpeechProblem(code, detail)`. Códigos (`SPEECH_CODES`): `merge_suggestion`, `missing_go_action`, `go_while_blocked`, `unknown_final_action`, `action_not_allowed`. Lista vazia = ok. |

Os testes provam a garantia por enumeração exaustiva (todo estado × toda ação; toda combinação de checagem, severidade, achado e PR no `check_pr.py`) e por propriedade (600 corpos aleatórios com semente fixa): toda fala que sai termina numa ação da lista, e toda fala fora da lista é recusada.

### Segredos

| Nome | Tipo | Contrato |
|---|---|---|
| `SECRET_FAMILIES` | `tuple[SecretFamily]` | Cada família tem `id` (estável), `label` (leigo, em português) e `pattern`. |
| `FAMILY_IDS` | `tuple[str]` | Os ids, na ordem. |
| `find_secrets(text, *, skip_placeholders=True)` | `list[SecretHit]` | Cada hit tem `family`, `label`, `line`, `start`, `end` e `confidence` (`"high"` ou `"low"`). **Não tem o valor.** Placeholder é decidido pelo **valor** (`<token>`, `${VAR}`, `xxxx`, `changeme`, `your_…`, `process.env…`), e só ele é pulado. Marca de exemplo na **linha** (`example`, `todo`, `$`, `<`, `fake`…) nunca esconde o achado: só rebaixa `confidence` para `"low"`. A família `public_env_secret` nunca é placeholder. |
| `has_secret(text, *, skip_placeholders=True)` | `bool` | Atalho de `find_secrets`. |
| `redact(text)` | `str` | Troca **só o valor** de cada segredo por `[REDACTED:<id da família>]` (constante `REDACTION_FORMAT`). Nunca deixa prefixo nem sufixo do valor (inclusive senha com `@` ou `/` em endereço). Na redação, placeholder **não** é pulado: na dúvida, esconde. É idempotente. |

Famílias (ids): `private_key`, `jwt`, `slack_token` (`xox[abprs]-`), `openai_project_key` (`sk-proj-`), `openai_key` (`sk-`), `github_pat` (`github_pat_`), `github_token` (`ghp_`, `gho_`, `ghs_`, `ghu_`, `ghr_`), `stripe_secret_key` (`sk_live_`, `sk_test_`), `stripe_restricted_key` (`rk_live_`, `rk_test_`), `webhook_secret` (`whsec_`), `goekin_key` (`gk_`), `supabase_secret` (`sb_secret_`), `aws_access_key` (`AKIA…`), `bearer_token` (`Authorization: Bearer <token>`), `url_password` (`scheme://user:senha@host` e `scheme://:senha@host`, senha de 3 ou mais caracteres, pode ter `@` e `/`; redige só a senha), `public_env_secret` (qualquer `SECRET`, `PRIVATE`, `SERVICE_ROLE` ou `PASSWORD` em variável `NEXT_PUBLIC_`, `NUXT_PUBLIC_`, `EXPO_PUBLIC_`, `VITE_`, `REACT_APP_`, `GATSBY_`, `PUBLIC_`), `password_assignment` (`password = …`, `TOKEN: …`, `senha=…`, `SECRET_KEY=…`, `STRIPE_SECRET_KEY=…`, `PRIVATE_KEY=…`, `SUPABASE_SERVICE_ROLE_KEY=…`, com ou sem aspas, maiúsculas ou minúsculas, valor de 8 ou mais caracteres).

Fora das 17 famílias (anotado, sem cobertura nesta versão): `xoxe-`, `AIza…`, `SG.…`, `npm_…`, `ASIA…` e bloco PGP. O fallback já redige `ASIA…` e qualquer sequência longa com letra e dígito.

### Melhor esforço: lint de sinônimos de merge

**O lint não é garantia.** Frase nova escapa de qualquer lista de palavras. Ele existe para pegar, cedo, texto escrito à mão em falas, `SKILL.md` e README. A garantia é a lista fechada acima.

| Nome | Contrato |
|---|---|
| `MERGE_SYNONYMS`, `SYNONYM_IDS` | Formas de sugerir `merge`, em português e inglês, com conjugações. |
| `find_merge_suggestions(text)` | `list[MergeHit(synonym, phrase, sentence)]`. Texto normalizado (NFKC, sem caractere invisível) antes. Uma negação simples no mesmo trecho, até 4 palavras antes ("nunca faça o merge", "não deve entrar no projeto"), nega. **Dupla negação** ou negação que libera ("não vejo problema em", "não há motivo para não", "não deixe de") é suspeita e **não** nega. `"no"` não é negação. Trecho = até `.`, `!`, `?`, `;`, `:`, `,`, quebra de linha ou os conectivos `e`, `mas`, `porém`, `and`, `but`, `then`, `depois`. |
| `lint_document(text)` | O mesmo lint para `SKILL.md` e README, pulando blocos de código, código entre crases, texto entre aspas, os itens de lista da seção "Não faça" (um parágrafo solto nessa seção é lido) e regiões entre `<!-- gss-lint:off -->` e `<!-- gss-lint:on -->`. |

<!-- gss-lint:off -->
Sinônimos (ids): `merge`, `mesclar`, `integrar`, `juntar`, `entrar_no_projeto`, `entrar_na_main`, `autorizar_a_entrada`, `subir_para_a_main`, `colocar_na_main`, `aprovar_e_publicar`, `publicar`, `deploy`, `land`, `ship`, `squash`, `rebase_and_merge`, `integrate`, `push_to_main`, `approve_and_publish`, `accept_the_pr`, `release`, `fechar_o_pr`, `levar_para_a_main`, `incorporar`, `ok_para_entrar`, `liberar_para_producao`.

Falsos positivos conhecidos (falham para o lado seguro, de propósito): "convide a Maria para entrar no projeto", "o deploy de ontem falhou". Já não são acusados: "mescla de cores", "squash é um termo técnico", "land a plane", "ship to address", "a entrada no projeto".
<!-- gss-lint:on -->

### CLI

Lê de stdin e escreve em stdout. Saída `0` = ok, `2` = achou, `1` = erro de uso.

```bash
python3 skills/goekin-guardrails/scripts/gss_guard.py contract             # JSON: nome, versão, ids, ações, códigos
python3 skills/goekin-guardrails/scripts/gss_guard.py redact               # texto redigido
python3 skills/goekin-guardrails/scripts/gss_guard.py scan-secrets         # JSON [{family, label, line, confidence}], sem valores
python3 skills/goekin-guardrails/scripts/gss_guard.py check-speech --has-pr [--blocked]  # JSON [{code, detail}]
python3 skills/goekin-guardrails/scripts/gss_guard.py lint-doc < SKILL.md  # JSON [{synonym, phrase}]
```

## Como outra skill usa (por nome e contrato, com fallback)

Os PRs da GSS não são empilhados: uma skill pode estar num checkout em que a `goekin-guardrails` ainda não existe. A skill **não copia** o `gss_guard.py`. Ela copia só o carregador de referência, [`references/gss_guard_loader.py`](references/gss_guard_loader.py), para `scripts/gss_guard_loader.py`, e usa:

```python
from gss_guard_loader import get_guard
guard, is_fallback = get_guard(Path(__file__).resolve().parents[2])
speech = guard.compose_speech(body_lines, guard.FinalAction.FIX, has_pr=True, blocked=True)
```

O carregador (`load_gss_guard`):

- envolve tudo em `try/except Exception`: um `gss_guard.py` com erro de importação cai no fallback, não derruba a skill;
- recusa contrato antigo ou estranho: nome diferente de `gss-guard`, `CONTRACT_VERSION` menor que `MIN_CONTRACT_VERSION` (2), `CONTRACT` que não confere, falta de qualquer família de `REQUIRED_FAMILY_IDS` (as 17), lista de ações diferente de `REQUIRED_FINAL_ACTIONS` (nem mais, nem menos) ou API incompleta (`REQUIRED_API`).

O fallback (`FALLBACK`):

- usa a mesma lista fechada, com os mesmos textos, e as mesmas funções e formatos;
- redige **pelo menos** tudo o que o módulo redige: as 17 famílias com limites mais largos, mais uma rede genérica (`generic_token`) e nenhum pulo de placeholder;
- trata toda forma de `merge` como sugestão, sem exceção por negação.

O teste de equivalência (`tests/test_loader.py`) roda o corpus compartilhado (`tests/corpus.py`) no módulo e no fallback e exige: tudo o que o módulo redige o fallback redige; toda frase em que o módulo acha `merge` o fallback também acha; os textos fixos são iguais. Família ou sinônimo novo entra **aqui** e no fallback de referência, nunca só na skill consumidora.

## Testes e sabotagens

```bash
python3 -m unittest discover -s skills/goekin-guardrails/tests -v
python3 skills/goekin-guardrails/tests/sabotage.py
```
