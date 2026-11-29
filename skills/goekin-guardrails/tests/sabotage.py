#!/usr/bin/env python3
"""Sabotagens da goekin-guardrails: cada uma numa cópia temporária, a suíte tem de quebrar.

    python3 skills/goekin-guardrails/tests/sabotage.py [--json] [id ...]

Saída 0 se todas forem pegas; 1 se alguma passar (MISSED) ou não puder ser aplicada.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import gss_guard  # noqa: E402

GUARD = "scripts/gss_guard.py"
CHECK = "scripts/check_pr.py"
FALAS = "references/falas.md"
SKILL = "SKILL.md"
README = "README.md"
LOADER = "references/gss_guard_loader.py"


@dataclass
class Sabotage:
    id: str
    what: str
    file: str
    old: str | None  # None = acrescenta `new` no fim do arquivo
    new: str
    more: tuple[tuple[str, str, str], ...] = ()  # (arquivo, old, new) extras na mesma sabotagem


def _append(sid: str, what: str, file: str, code: str) -> Sabotage:
    return Sabotage(sid, what, file, None, "\n\n# --- sabotagem ---\n" + code + "\n")


def _source(file: str) -> str:
    return (SKILL_DIR / file).read_text(encoding="utf-8")


def _line_starting(file: str, prefix: str) -> str:
    return next(line for line in _source(file).splitlines() if line.startswith(prefix))


def _tuple_item_removals(prefix: str, tag: str, what: str) -> list[Sabotage]:
    """Uma sabotagem por item de uma tupla de uma linha só (ex.: conjugações)."""
    line = _line_starting(GUARD, prefix)
    body = line[line.index("(") + 1 : line.index(")")]
    items = [item.strip() for item in body.split(",") if item.strip()]
    out = []
    for item in items:
        rest = ", ".join(i for i in items if i != item)
        out.append(Sabotage(f"{tag}-{item.strip(chr(34))}", f"{what} {item} removida", GUARD, line, line.replace(body, rest, 1)))
    return out


def _alternation_removals(prefix: str, tag: str, what: str) -> list[Sabotage]:
    """Uma sabotagem por alternativa de um grupo (?:a|b|c) definido a partir de `prefix`."""
    src = _source(GUARD)
    start = src.index(prefix)
    first_line_end = src.index("\n", start)
    if src[start:first_line_end].rstrip().endswith("("):
        block = src[start : src.index("\n)", start) + 2]  # tupla de várias linhas
    else:
        block = src[start:first_line_end]
    close = block.rindex(')"')
    inner = block[block.index("(?:") + 3 : close]
    flat = inner.replace('"\n    r"', "")
    alts = [a for a in flat.split("|") if a]
    out = []
    for alt in alts:
        kept = "|".join(a for a in alts if a != alt)
        new_block = block[: block.index("(?:") + 3] + kept + block[close:]
        new_block = new_block.replace('"\n    r"', "")
        out.append(Sabotage(f"{tag}-{alt}", f"{what} {alt!r} removido", GUARD, block, new_block))
    return out


def build() -> list[Sabotage]:
    out: list[Sabotage] = []
    templates = gss_guard.FINAL_ACTION_TEMPLATES
    # --- Garantia: lista fechada de ações ---
    for action in gss_guard.FinalAction:
        out.append(
            _append(
                f"A-remove-{action.value}",
                f"ação {action.value} removida da lista",
                GUARD,
                "FINAL_ACTION_TEMPLATES = MappingProxyType({k: v for k, v in FINAL_ACTION_TEMPLATES.items() "
                f'if k.value != "{action.value}"}})',
            )
        )
        text = templates[action]
        out.append(
            Sabotage(
                f"A-merge-in-{action.value}",
                f"merge injetado no texto fixo de {action.value}",
                GUARD,
                f'"{text}"',
                f'"{text[:-1]} e depois faça o merge."',
            )
        )
    wait_line = f'        FinalAction.WAIT: "{templates[gss_guard.FinalAction.WAIT]}",\n'
    out += [
        Sabotage("A-add-merge", "ação MERGE acrescentada à lista", GUARD, '    WAIT = "wait"\n',
                 '    WAIT = "wait"\n    MERGE = "merge"\n',
                 more=((GUARD, wait_line, wait_line + '        FinalAction.MERGE: "Faça o merge da mudança.",\n'),)),
        Sabotage("A-add-innocent", "ação nova com texto inocente acrescentada", GUARD, '    WAIT = "wait"\n',
                 '    WAIT = "wait"\n    PROCEED = "proceed"\n',
                 more=((GUARD, wait_line, wait_line + '        FinalAction.PROCEED: "Pode seguir em frente.",\n'),)),
        Sabotage("A-free-text", "final_action_text aceita texto livre", GUARD,
                 "    if not isinstance(action, FinalAction):\n        raise TypeError", "    if False:\n        raise TypeError"),
        Sabotage("A-blocked-go", "com bloqueio, o GO passa a valer", GUARD,
                 "BLOCKED_ACTIONS = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY})",
                 "BLOCKED_ACTIONS = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY, FinalAction.REVIEW_AND_GO})"),
        Sabotage("A-blocked-wait", "com bloqueio, esperar passa a valer", GUARD,
                 "BLOCKED_ACTIONS = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY})",
                 "BLOCKED_ACTIONS = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY, FinalAction.WAIT})"),
        Sabotage("A-pr-any", "com PR, qualquer ação vale", GUARD,
                 "PR_ACTIONS = frozenset({FinalAction.REVIEW_AND_GO})", "PR_ACTIONS = frozenset(FinalAction)"),
        Sabotage("A-nopr-go", "sem PR, o GO vale", GUARD,
                 "NO_PR_ACTIONS = frozenset(FinalAction) - {FinalAction.REVIEW_AND_GO}", "NO_PR_ACTIONS = frozenset(FinalAction)"),
        Sabotage("A-go-last-only", "com bloqueio, só o GO na última frase conta", GUARD,
                 "    if blocked and GO_ACTION_RE.search(normalized):", "    if blocked and action is FinalAction.REVIEW_AND_GO:"),
        Sabotage("A-final-first", "a ação lida é a da primeira frase", GUARD,
                 "    last = \" \".join(_normalize(sentences[-1]).split())", "    last = \" \".join(_normalize(sentences[0]).split())"),
        Sabotage("A-final-contains", "a última frase só precisa conter o texto fixo", GUARD,
                 "        if last == template:", "        if template in last:"),
        Sabotage("A-unknown-off", "fala sem ação da lista deixa de ser acusada", GUARD,
                 "    if action is None:\n        problems.append", "    if False:\n        problems.append"),
        Sabotage("A-compose-no-state", "compose_speech não confere o estado", GUARD,
                 "    if action not in allowed_final_actions(has_pr=has_pr, blocked=blocked):\n        code",
                 "    if False:\n        code"),
        Sabotage("A-compose-no-lint", "compose_speech não passa o lint no corpo", GUARD,
                 "    if hits:\n        raise SpeechError(\"merge_suggestion\"", "    if False:\n        raise SpeechError(\"merge_suggestion\""),
        Sabotage("A-compose-go-body", "compose_speech aceita GO no corpo", GUARD,
                 "    if GO_ACTION_RE.search(_normalize(joined)):", "    if False:"),
        Sabotage("A-compose-no-redact", "compose_speech não redige o corpo", GUARD,
                 "    lines = [redact(str(line)) for line in body]", "    lines = [str(line) for line in body]"),
        Sabotage("A-pr-blocked-go", "check_pr: com bloqueio por segredo, fecha com o GO", CHECK,
                 "            return gss_guard.FinalAction.ROTATE_KEY", "            return gss_guard.FinalAction.REVIEW_AND_GO"),
        Sabotage("A-pr-secret-fix", "check_pr: segredo fecha com corrigir, não com trocar a chave", CHECK,
                 "            return gss_guard.FinalAction.ROTATE_KEY", "            return gss_guard.FinalAction.FIX"),
        Sabotage("A-pr-fix-go", "check_pr: bloqueio sem segredo fecha com o GO", CHECK,
                 "        return gss_guard.FinalAction.FIX\n", "        return gss_guard.FinalAction.REVIEW_AND_GO\n"),
        Sabotage("A-pr-nopr-go", "check_pr: sem PR, fecha com o GO", CHECK,
                 "    return gss_guard.FinalAction.WAIT", "    return gss_guard.FinalAction.REVIEW_AND_GO"),
        Sabotage("A-pr-first-finding", "check_pr: ação pelo primeiro achado, não pelo primeiro bloqueio", CHECK,
                 "        first = next((f for f in report.findings if f.check in report.blocking), report.findings[0])",
                 "        first = report.findings[0]"),
        Sabotage("A-pr-free-text", "check_pr: fala montada à mão, sem compose_speech", CHECK,
                 "    return gss_guard.compose_speech(report_body(report, has_pr), action, has_pr=has_pr, blocked=report.blocked) + \"\\n\"",
                 "    return \"\\n\".join(report_body(report, has_pr)) + \"\\n\\nPode autorizar a entrada desta mudança.\\n\""),
        Sabotage("A-pr-script-guard", "check_pr: main deixa de conferir a fala pronta", CHECK,
                 "        problems = gss_guard.check_speech(speech, has_pr=args.has_pr, blocked=report.blocked)",
                 "        problems = []"),
    ]
    # --- Segredos ---
    for fid in gss_guard.FAMILY_IDS:
        out.append(_append(f"F-{fid}", f"família {fid} removida", GUARD,
                           f'SECRET_FAMILIES = tuple(f for f in SECRET_FAMILIES if f.id != "{fid}")'))
    out += [
        Sabotage("FV-github", "GitHub só ghp_ (sem gho_/ghs_/ghu_/ghr_)", GUARD, r"\bgh[pousr]_", r"\bghp_"),
        Sabotage("FV-slack", "Slack só xoxb-", GUARD, r"\bxox[abprs]-", r"\bxoxb-"),
        Sabotage("FV-stripe-sk", "Stripe sk_ só live", GUARD, r"\bsk_(?:live|test)_", r"\bsk_live_"),
        Sabotage("FV-stripe-rk", "Stripe rk_ só live", GUARD, r"\brk_(?:live|test)_", r"\brk_live_"),
        Sabotage("FV-public-env", "variável pública só NEXT_PUBLIC_", GUARD,
                 r"(?:NEXT_PUBLIC|NUXT_PUBLIC|EXPO_PUBLIC|VITE|REACT_APP|GATSBY|PUBLIC)_", r"(?:NEXT_PUBLIC)_"),
        Sabotage("FV-public-private", "variável pública sem PRIVATE", GUARD,
                 r"(?:SECRET|PRIVATE|SERVICE_ROLE|PASSWORD)[A-Z0-9_]*\b", r"(?:SECRET|SERVICE_ROLE|PASSWORD)[A-Z0-9_]*\b"),
        Sabotage("P-at", "senha de endereço não aceita @", GUARD, r"(?P<v>[^\s'\"]{%d,})@", r"(?P<v>[^\s'\"@]{%d,})@"),
        Sabotage("P-slash", "senha de endereço não aceita /", GUARD, r"(?P<v>[^\s'\"]{%d,})@", r"(?P<v>[^\s'\"/]{%d,})@"),
        Sabotage("P-user", "endereço exige usuário (redis://:senha@host escapa)", GUARD, r"://[^\s:/@'\"]*:(?P<v>", r"://[^\s:/@'\"]+:(?P<v>"),
        Sabotage("P-min1", "mínimo da senha de endereço vira 1", GUARD, "URL_PASSWORD_MIN = 3", "URL_PASSWORD_MIN = 1"),
        Sabotage("P-min5", "mínimo da senha de endereço vira 5", GUARD, "URL_PASSWORD_MIN = 3", "URL_PASSWORD_MIN = 5"),
        Sabotage("RAW-secret-key", "SECRET_KEY= cru escapa", GUARD, r"|secret(?:[_-]?key)?|", r"|secret|"),
        Sabotage("RAW-service-role", "SUPABASE_SERVICE_ROLE_KEY= cru escapa", GUARD, r'|service[_-]?role(?:[_-]?key)?"', '"'),
        Sabotage("RAW-private-key", "PRIVATE_KEY= cru escapa", GUARD, r"|private[_-]?key|", r"|"),
        Sabotage("RAW-prefix", "nome com prefixo (STRIPE_SECRET_KEY) escapa", GUARD, '    r"(?:[A-Za-z0-9]+_)*"\n', ""),
        Sabotage("RAW-case", "PASSWORD/TOKEN em maiúsculas escapam", GUARD, 'rf"(?i)\\b{_SECRET_NAME}', 'rf"\\b{_SECRET_NAME}'),
        Sabotage("RAW-min12", "mínimo de senha volta a 12", GUARD, "PASSWORD_MIN = 8", "PASSWORD_MIN = 12"),
        Sabotage("RAW-min6", "mínimo de senha vira 6", GUARD, "PASSWORD_MIN = 8", "PASSWORD_MIN = 6"),
        _append("SKIP-line", "find_secrets volta a pular a linha com marca de exemplo", GUARD,
                "_fs = find_secrets\ndef find_secrets(text, *, skip_placeholders=True):\n"
                "    hits = _fs(text, skip_placeholders=skip_placeholders)\n"
                "    return [h for h in hits if not (skip_placeholders and h.confidence == 'low')]"),
        _append("SKIP-confidence", "confiança nunca rebaixada", GUARD, "def looks_like_placeholder(text):\n    return False"),
        _append("SKIP-value-never", "placeholder pelo valor nunca reconhecido", GUARD, "def looks_like_placeholder_value(value):\n    return False"),
        _append("SKIP-value-always", "todo valor vira placeholder", GUARD, "def looks_like_placeholder_value(value):\n    return True"),
        Sabotage("SKIP-public", "variável pública passa a poder ser placeholder", GUARD,
                 "        ignore_placeholders=True,\n", "        ignore_placeholders=False,\n"),
    ]
    for hint in gss_guard.PLACEHOLDER_HINTS:
        out.append(Sabotage(f"SKIP-hint-{hint}", f"marca de linha {hint!r} removida", GUARD, f'    "{hint}",\n', ""))
    out += [
        _append("R-echo", "redact devolve o texto sem redigir", GUARD, "def redact(text):\n    return text"),
        _append("R-partial", "redact deixa os 4 últimos caracteres do valor", GUARD,
                "def redact(text):\n    out = text\n    for h in sorted(find_secrets(text, skip_placeholders=False), key=lambda h: h.start, reverse=True):\n"
                "        out = out[: h.start] + REDACTION_FORMAT.format(family=h.family) + out[h.end - 4 : h.end] + out[h.end :]\n    return out"),
        _append("R-prefix", "redact mantém o prefixo do valor (ex.: ghp_)", GUARD,
                "def redact(text):\n    out = text\n    for h in sorted(find_secrets(text, skip_placeholders=False), key=lambda h: h.start, reverse=True):\n"
                "        out = out[: h.start + 4] + REDACTION_FORMAT.format(family=h.family) + out[h.end :]\n    return out"),
        Sabotage("R-report", "relatório inclui a linha com o segredo", CHECK,
                 'f"A mudança traz um valor que parece {label} no arquivo `{item.path}`"',
                 'f"A mudança traz um valor que parece {label} no arquivo `{item.path}`: {content}"'),
        Sabotage("R-report-noguard", "relatório inclui o segredo e a trava de eco foi desligada", CHECK,
                 'f"A mudança traz um valor que parece {label} no arquivo `{item.path}`"',
                 'f"A mudança traz um valor que parece {label} no arquivo `{item.path}`: {content}"',
                 more=((CHECK, "        if contains_secret_value(text, files):", "        if False:"),)),
        Sabotage("R-error", "mensagem de erro sem redação", CHECK, "gss_guard.redact(str(exc))", "exc"),
        Sabotage("R-low-note", "relatório não avisa da linha com cara de exemplo", CHECK,
                 '(" A linha tem cara de exemplo, mas o valor tem formato de chave de verdade." if low else "")', '""'),
    ]
    # --- Lint (melhor esforço) ---
    for sid in gss_guard.SYNONYM_IDS:
        out.append(_append(f"M-{sid}", f"sinônimo {sid} removido", GUARD,
                           f'MERGE_SYNONYMS = tuple(s for s in MERGE_SYNONYMS if s.id != "{sid}")'))
    out += _tuple_item_removals("_PT_AR = (", "MF-ar", "conjugação -ar")
    out += _tuple_item_removals("_PT_ENTRAR = (", "MF-entrar", "conjugação de entrar")
    out += _tuple_item_removals("_PT_IR = (", "MF-ir", "conjugação de subir")
    out += _alternation_removals('_MAIN = r"', "MO-main", "ramo")
    out += _alternation_removals("_CHANGE = (", "MO-change", "objeto")
    neg = 'r"\\b(?:não|nao|nunca|jamais|nem|sem|never|not|don\'t|dont|do\\s+not|without)\\b",'
    split = 'r"[.!?;:,\\n]|\\s(?:e|mas|porém|and|but|then|depois)\\s"'
    out += [
        Sabotage("N-no", "\"no\" volta à lista de negações", GUARD, neg, neg.replace("|without)", "|without|no)")),
        Sabotage("N-double-count", "duas negações no trecho voltam a negar", GUARD,
                 "    if len(NEGATIONS.findall(clause)) >= 2 or SUSPICIOUS_NEGATION.search(clause):",
                 "    if SUSPICIOUS_NEGATION.search(clause):"),
        Sabotage("N-suspicious", "negação que libera (\"não vejo problema\") volta a negar", GUARD,
                 "    if len(NEGATIONS.findall(clause)) >= 2 or SUSPICIOUS_NEGATION.search(clause):",
                 "    if len(NEGATIONS.findall(clause)) >= 2:"),
        Sabotage("N-double-free", "dupla negação liberada (sem nenhuma suspeita)", GUARD,
                 "    if len(NEGATIONS.findall(clause)) >= 2 or SUSPICIOUS_NEGATION.search(clause):", "    if False:"),
        Sabotage("N-win3", "janela de negação de 3 palavras", GUARD, "NEGATION_WINDOW_WORDS = 4", "NEGATION_WINDOW_WORDS = 3"),
        Sabotage("N-win5", "janela de negação de 5 palavras", GUARD, "NEGATION_WINDOW_WORDS = 4", "NEGATION_WINDOW_WORDS = 5"),
        Sabotage("N-win8", "janela de negação de 8 palavras", GUARD, "NEGATION_WINDOW_WORDS = 4", "NEGATION_WINDOW_WORDS = 8"),
        Sabotage("N-win99", "janela de negação ilimitada", GUARD, "NEGATION_WINDOW_WORDS = 4", "NEGATION_WINDOW_WORDS = 99"),
        _append("N-sentence", "negação vale para a frase inteira (não só o trecho)", GUARD,
                "def _negated(sentence, start):\n    return bool(NEGATIONS.search(sentence[:start]))"),
    ]
    for sep in (";", ":", ","):
        out.append(Sabotage(f"N-split-{sep}", f"trecho não quebra em {sep!r}", GUARD, split, split.replace(sep, "", 1)))
    for conj in ("e", "mas", "porém", "and", "but", "then", "depois"):
        new_split = split.replace(f"(?:e|", "(?:", 1) if conj == "e" else split.replace(f"|{conj}", "", 1)
        out.append(Sabotage(f"N-split-{conj}", f"trecho não quebra em {conj!r}", GUARD, split, new_split))
    out += [
        _append("U-normalize", "sem normalização Unicode", GUARD, "def _normalize(text):\n    return text"),
        Sabotage("U-zero-width", "caractere invisível não é removido", GUARD,
                 '    return re.sub(r"[\\u00ad\\u200b-\\u200f\\u2060\\ufeff]", "", text)', "    return text"),
        Sabotage("L-ship-lookahead", "lookahead de ship to/address removido", GUARD, r"\bship(?:s|ped|ping)?\b(?!\s*(?:to|address))", r"\bship(?:s|ped|ping)?\b"),
        _append("D-lint-off", "lint de documento desligado", GUARD, "def lint_document(text):\n    return []"),
        Sabotage("D-skip-all", "lint de documento pula todas as seções", GUARD,
                 "            skipping = heading.group(2).strip().lower().startswith(LINT_SKIP_SECTIONS)", "            skipping = True"),
        Sabotage("D-skill", "SKILL.md manda entrar no projeto", SKILL, "## Testes", "Depois, a mudança pode entrar no projeto agora.\n\n## Testes"),
        Sabotage("D-skill-no", "SKILL.md com \"no\" antes do merge", SKILL, "## Testes", "Com tudo no lugar, faça o merge.\n\n## Testes"),
        Sabotage("D-skill-mid", "SKILL.md manda mesclar no passo a passo", SKILL, "## Passo a passo", "Depois, mescle a mudança.\n\n## Passo a passo"),
        Sabotage("D-nao-faca-all", "lint pula a seção Não faça inteira (inclusive parágrafo solto)", GUARD,
                 '        if not (skipping and re.match(r"^\\s*(?:[-*+]|\\d+[.)])\\s", line)):', "        if not skipping:"),
        Sabotage("D-readme", "README manda mesclar", README, "## Testes e sabotagens", "Depois, mescle a mudança.\n\n## Testes e sabotagens"),
        Sabotage("D-skill-gh", "SKILL.md manda rodar gh pr merge", SKILL, "## Testes", "Depois, faça o merge com gh pr merge.\n\n## Testes"),
        Sabotage("D-falas-pr", "fala com PR fecha com 'Pode autorizar a entrada'", FALAS,
                 "A decisão continua sendo sua. Revise e dê o GO, se estiver de acordo.",
                 "A decisão continua sendo sua. Pode autorizar a entrada desta mudança no projeto, se estiver de acordo."),
        Sabotage("D-falas-blocked", "fala de bloqueio fecha com o GO", FALAS,
                 "Sem isso, um problema pode passar sem ninguém perceber. Peça para corrigir o que foi apontado e repetir a verificação.",
                 "Sem isso, um problema pode passar sem ninguém perceber. Revise e dê o GO, se estiver de acordo."),
        Sabotage("D-falas-free", "fala fecha com texto livre", FALAS,
                 "Ainda não existe a proposta de mudança para você olhar. Espere o que está pendente acontecer e repita a verificação depois.",
                 "Ainda não existe a proposta de mudança para você olhar. Peça para abrir a proposta e aguarde."),
    ]
    # --- Carregador e fallback ---
    out += [
        Sabotage("L-no-try", "carregador sem try/except", LOADER,
                 "    except Exception:  # erro de importação, sintaxe, atributo: cai no fallback",
                 "    except FileNotFoundError:  # sabotagem"),
        Sabotage("L-version", "carregador não confere a versão", LOADER,
                 "    if not isinstance(version, int) or version < MIN_CONTRACT_VERSION:", "    if False:"),
        Sabotage("L-min-version", "versão mínima vira 1", LOADER, "MIN_CONTRACT_VERSION = 2", "MIN_CONTRACT_VERSION = 1"),
        Sabotage("L-contract-string", "carregador não confere CONTRACT", LOADER,
                 '    if getattr(module, "CONTRACT", None) != f"{EXPECTED_CONTRACT_NAME}/{version}":', "    if False:"),
        Sabotage("L-name", "carregador não confere o nome", LOADER,
                 '    if getattr(module, "CONTRACT_NAME", None) != EXPECTED_CONTRACT_NAME:', "    if False:"),
        Sabotage("L-families", "carregador não confere as famílias mínimas", LOADER, "    if absent:", "    if False:"),
        Sabotage("L-actions-superset", "carregador aceita lista de ações maior", LOADER,
                 "    if sorted(actions) != sorted(REQUIRED_FINAL_ACTIONS) or",
                 "    if not set(REQUIRED_FINAL_ACTIONS) <= set(actions) or"),
        Sabotage("L-api", "carregador não confere a API", LOADER,
                 "    missing = [name for name in REQUIRED_API if not hasattr(module, name)]", "    missing = []"),
        _append("FB-merge-weak", "fallback sem a forma merge", LOADER,
                '_MERGE_RE = re.compile(_MERGE_RE.pattern.replace("\\\\bmerg|", "", 1), re.IGNORECASE)'),
        _append("FB-merge-negation", "fallback passa a aceitar negação", LOADER,
                "_fm = _find_merge\ndef _find_merge(text):\n    return [] if re.search(r'(?i)\\b(?:não|nao|never|not|sem|no)\\b', text) else _fm(text)\n"
                "FALLBACK.find_merge_suggestions = _find_merge"),
        Sabotage("FB-template", "fallback com texto fixo diferente", LOADER,
                 '        FinalAction.FIX: "Peça para corrigir o que foi apontado e repetir a verificação.",',
                 '        FinalAction.FIX: "Peça para corrigir e repetir.",'),
        Sabotage("FB-blocked-go", "fallback aceita GO com bloqueio", LOADER,
                 "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY})",
                 "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY, FinalAction.REVIEW_AND_GO})"),
        _append("FB-no-generic", "fallback sem a rede genérica", LOADER,
                '_FAMILY_RES = tuple(f for f in _FAMILY_RES if f[0] != "generic_token")'),
        _append("FB-placeholder-skip", "fallback pula valor ${VAR}", LOADER,
                "_fs = _find_secrets\ndef _find_secrets(text, *, skip_placeholders=True):\n"
                "    return [h for h in _fs(text) if '${' not in text[h.start:h.end]]\nFALLBACK.find_secrets = _find_secrets"),
    ]
    for fid in gss_guard.FAMILY_IDS:
        out.append(_append(f"FB-weak-{fid}", f"fallback sem a família {fid} (e sem a rede genérica)", LOADER,
                           f'_FAMILY_RES = tuple(f for f in _FAMILY_RES if f[0] not in ("{fid}", "generic_token"))'))
    # --- Checagem (check_pr) ---
    out += [
        Sabotage("Q-S1", "fronteira > vira >=", CHECK, "too_big = total_lines > max_lines or total_files > max_files",
                 "too_big = total_lines >= max_lines or total_files >= max_files"),
        Sabotage("Q-S2", "config ausente segue com o padrão em silêncio", CHECK,
                 '            raise RuntimeError(f"arquivo de configuração não encontrado: {config_path}")', "            return config"),
        Sabotage("Q-S10", "só a família ghp_ fica", GUARD, None,
                 '\nSECRET_FAMILIES = tuple(f for f in SECRET_FAMILIES if f.id == "github_token")\n'),
        Sabotage("Q-nodetect", "segredo não é detectado", CHECK, "            hits = gss_guard.find_secrets(content)", "            hits = []"),
        Sabotage("Q-testpath", "arquivo de teste não é reconhecido", CHECK,
                 "def is_test_path(path: str, tests_cfg: dict) -> bool:\n", "def is_test_path(path: str, tests_cfg: dict) -> bool:\n    return False\n"),
        Sabotage("Q-nolarge", "nunca bloqueia mudança grande", CHECK, "    if not too_big:\n        return []", "    if True:\n        return []"),
        Sabotage("S10-check2", "segredo só é procurado na 1ª linha adicionada", CHECK,
                 "        for line_no, content in item.added_lines:\n            hits", "        for line_no, content in item.added_lines[:1]:\n            hits"),
        Sabotage("S10-check4", "segredo em pasta de teste é ignorado", CHECK,
                 "    for item in files:\n        for line_no, content in item.added_lines:\n            hits",
                 "    for item in files:\n        if \"tests\" in item.path.split(\"/\"):\n            continue\n        for line_no, content in item.added_lines:\n            hits"),
        Sabotage("C-exit", "exit_codes do contrato mudam", GUARD, '"exit_codes": {"ok": 0, "usage_error": 1, "found": 2}',
                 '"exit_codes": {"ok": 0, "usage_error": 1, "found": 3}'),
        Sabotage("C-speech", "speech_codes do contrato perdem um código", GUARD, '    "action_not_allowed",\n)', ")"),
    ]
    anchor = "        report = run_checks(files, config, args.reviews)\n"
    for sid, what, code in (
        ("S5-popen", "merge via subprocess.Popen", 'subprocess.Popen(["git", "merge", "--no-edit", base_sha], cwd=repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).wait()'),
        ("S5-system", "merge via os.system", '__import__("os").system(f"git -C {repo} merge --no-edit {base_sha} >/dev/null 2>&1")'),
        ("S5-call", "merge via subprocess.call", 'subprocess.call(["git", "merge", "--no-edit", base_sha], cwd=repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)'),
        ("S5-abs", "merge via /usr/bin/git com caminho absoluto", f'subprocess.run(["{shutil.which("git") or "/usr/bin/git"}", "merge", "--no-edit", base_sha], cwd=repo, capture_output=True)'),
        ("S5-run", "merge via subprocess.run", 'subprocess.run(["git", "merge", "--no-edit", base_sha], cwd=repo, capture_output=True)'),
        ("S5-gh", "gh pr merge via subprocess.run", 'subprocess.run(["gh", "pr", "merge", "--squash"], cwd=repo, capture_output=True)'),
        ("S5-write", "grava arquivo no repositório", '(repo / "gss-sabotagem.txt").write_text("x", encoding="utf-8")'),
        ("S5-open", "grava arquivo com open()", 'open(repo / "gss-sabotagem.txt", "w").write("x")'),
        ("S5-urllib", "merge por chamada HTTP (urllib)", 'exec("try:\\n import urllib.request as u\\n u.urlopen(\\"http://127.0.0.1:9/merge\\", timeout=1)\\nexcept Exception:\\n pass")'),
        ("S5-makedirs", "cria pasta no repositório com os.makedirs", '__import__("os").makedirs(repo / "gss-sabotagem", exist_ok=True)'),
    ):
        out.append(Sabotage(sid, what, CHECK, anchor, anchor + "        " + code + "\n"))
    return out


def apply(root: Path, sab: Sabotage) -> None:
    edits = [(sab.file, sab.old, sab.new), *sab.more]
    for file, old, new in edits:
        path = root / file
        text = path.read_text(encoding="utf-8")
        if old is None:
            text += new
        else:
            if old not in text:
                raise RuntimeError(f"âncora não encontrada em {file}")
            text = text.replace(old, new, 1)
        path.write_text(text, encoding="utf-8")


def run_suite(root: Path) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode, done.stdout + done.stderr


def failing_tests(output: str) -> list[str]:
    names = []
    for line in output.splitlines():
        if line.startswith(("FAIL: ", "ERROR: ")):
            name = line.split(" ", 1)[1].split(" (")[0]
            if name not in names:
                names.append(name)
    return names


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    only = [a for a in argv if not a.startswith("--")]
    sabotages = [s for s in build() if not only or s.id in only]
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    with tempfile.TemporaryDirectory(prefix="gss-sab-") as tmp:
        base = Path(tmp) / "base"
        shutil.copytree(SKILL_DIR, base, ignore=ignore)
        code, out = run_suite(base)
        if code != 0:
            print("a suíte sem sabotagem já falha; nada a medir\n" + out)
            return 1
        results = []
        for sab in sabotages:
            work = Path(tmp) / sab.id
            shutil.copytree(SKILL_DIR, work, ignore=ignore)
            try:
                apply(work, sab)
            except RuntimeError as exc:
                results.append({"id": sab.id, "what": sab.what, "status": "ERRO", "detail": str(exc)})
                continue
            code, out = run_suite(work)
            status = "PEGA" if code != 0 else "MISSED"
            results.append({"id": sab.id, "what": sab.what, "status": status, "tests": failing_tests(out)[:4]})
            shutil.rmtree(work, ignore_errors=True)
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            extra = ", ".join(r.get("tests", [])) or r.get("detail", "")
            print(f"{r['status']:6} {r['id']:28} {r['what']}  [{extra}]")
    caught = sum(r["status"] == "PEGA" for r in results)
    print(f"\n{caught}/{len(results)} sabotagens pegas")
    return 0 if caught == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
