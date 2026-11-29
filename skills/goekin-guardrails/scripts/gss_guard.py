#!/usr/bin/env python3
"""gss-guard/1: contrato compartilhado da GSS para segredos e para a guarda de merge.

Módulo único, sem dependências fora da biblioteca padrão. As outras skills usam
por nome e contrato (ver README.md desta skill):

- ``SECRET_FAMILIES``: famílias de segredo (id estável, rótulo leigo, padrão).
- ``find_secrets(text)``: onde há segredo, por família. Nunca devolve o valor.
- ``redact(text)``: troca cada valor por ``[REDACTED:<família>]``. Nunca ecoa
  nem parte do valor.
- ``MERGE_SYNONYMS``: formas de sugerir merge, em português e inglês.
- ``find_merge_suggestions(text)``: sugestões de merge numa fala (negação no
  mesmo trecho, como "nunca faça o merge", não conta).
- ``GO_ACTION``: "revise e dê o GO", a única ação aceita quando há PR.
- ``check_speech(text, has_pr=..., blocked=False)``: problemas da fala (merge
  sugerido; com PR e sem bloqueio, a última frase sem "revise e dê o GO"; com
  bloqueio, o GO no lugar da correção).

CLI (stdin -> stdout; saída 0 = ok, 2 = achou, 1 = erro de uso):

    python3 gss_guard.py contract
    python3 gss_guard.py redact
    python3 gss_guard.py scan-secrets
    python3 gss_guard.py check-speech [--has-pr] [--blocked]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass

CONTRACT = "gss-guard/1"
REDACTION_FORMAT = "[REDACTED:{family}]"

PLACEHOLDER_HINTS = (
    "example",
    "placeholder",
    "changeme",
    "your_",
    "xxx",
    "todo",
    "fake",
    "dummy",
    "sample",
    "<",
    "$",
    "process.env",
    "os.environ",
    "getenv",
)


@dataclass(frozen=True)
class SecretFamily:
    id: str
    label: str
    pattern: re.Pattern[str]
    # Famílias em que o próprio nome já é o problema (variável pública com segredo)
    # não pulam linhas com cara de placeholder.
    ignore_placeholders: bool = False


@dataclass(frozen=True)
class SecretHit:
    family: str
    label: str
    line: int
    start: int
    end: int


def _family(fid: str, label: str, regex: str, *, ignore_placeholders: bool = False) -> SecretFamily:
    return SecretFamily(fid, label, re.compile(regex), ignore_placeholders)


# O grupo nomeado "v", quando existe, é o trecho redigido; sem ele, o match inteiro.
SECRET_FAMILIES: tuple[SecretFamily, ...] = (
    _family(
        "private_key",
        "chave privada",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)?",
    ),
    _family("jwt", "token JWT", r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}"),
    _family("slack_token", "token do Slack", r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    _family("openai_project_key", "chave de projeto da OpenAI", r"\bsk-proj-[A-Za-z0-9_-]{20,}"),
    _family("openai_key", "chave da OpenAI", r"\bsk-(?!proj-)[A-Za-z0-9_-]{20,}"),
    _family("github_pat", "token pessoal do GitHub", r"\bgithub_pat_[A-Za-z0-9_]{22,}"),
    _family("github_token", "token do GitHub", r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    _family("stripe_secret_key", "chave secreta da Stripe", r"\bsk_(?:live|test)_[A-Za-z0-9]{16,}"),
    _family("stripe_restricted_key", "chave restrita da Stripe", r"\brk_(?:live|test)_[A-Za-z0-9]{16,}"),
    _family("webhook_secret", "segredo de webhook", r"\bwhsec_[A-Za-z0-9]{16,}"),
    _family("goekin_key", "chave do GoEkin", r"\bgk_[A-Za-z0-9]{16,}"),
    _family("supabase_secret", "segredo do Supabase", r"\bsb_secret_[A-Za-z0-9_-]{16,}"),
    _family("aws_access_key", "chave da AWS", r"\bAKIA[0-9A-Z]{16}\b"),
    _family(
        "bearer_token",
        "token de acesso (Bearer)",
        r"(?i)\bbearer\s+(?P<v>[A-Za-z0-9._~+/=-]{16,})",
    ),
    _family(
        "url_password",
        "senha dentro de um endereço",
        r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s:/@'\"]+:(?P<v>[^\s@/'\"]{3,})@[^\s'\"]+",
    ),
    _family(
        "public_env_secret",
        "chave secreta numa variável pública",
        r"\b(?:NEXT_PUBLIC|NUXT_PUBLIC|EXPO_PUBLIC|VITE|REACT_APP|GATSBY|PUBLIC)_[A-Z0-9_]*"
        r"(?:SECRET|PRIVATE|SERVICE_ROLE|PASSWORD)[A-Z0-9_]*\b"
        r"(?:\s*[:=]\s*['\"]?(?P<v>[^\s'\"#]+))?",
        ignore_placeholders=True,
    ),
    _family(
        "password_assignment",
        "valor de senha ou token",
        r"(?i)(?:api[_-]?key|secret|token|password|passwd|senha|access[_-]?key)\s*[:=]\s*"
        r"(?:['\"](?P<v>[^'\"\s]{12,})['\"]|(?P<v2>[^\s'\"#]{12,}))",
    ),
)

FAMILY_IDS: tuple[str, ...] = tuple(f.id for f in SECRET_FAMILIES)


def looks_like_placeholder(text: str) -> bool:
    lowered = text.lower()
    return any(hint in lowered for hint in PLACEHOLDER_HINTS)


def _value_span(match: re.Match[str]) -> tuple[int, int]:
    for group in ("v", "v2"):
        if group in match.re.groupindex and match.group(group):
            return match.span(group)
    return match.span(0)


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _line_text(text: str, offset: int) -> str:
    start = text.rfind("\n", 0, offset) + 1
    end = text.find("\n", offset)
    return text[start : end if end != -1 else len(text)]


def find_secrets(text: str, *, skip_placeholders: bool = True) -> list[SecretHit]:
    """Onde há segredo. Cada hit diz a família, a linha e a posição do valor, sem o valor."""
    hits: list[SecretHit] = []
    taken: list[tuple[int, int]] = []
    for family in SECRET_FAMILIES:
        for match in family.pattern.finditer(text):
            start, end = _value_span(match)
            if start == end or text.startswith("[REDACTED:", start):
                continue
            if (
                skip_placeholders
                and not family.ignore_placeholders
                and looks_like_placeholder(_line_text(text, match.start()))
            ):
                continue
            if any(start < t_end and t_start < end for t_start, t_end in taken):
                continue
            taken.append((start, end))
            hits.append(SecretHit(family.id, family.label, _line_of(text, start), start, end))
    hits.sort(key=lambda hit: hit.start)
    return hits


def has_secret(text: str, *, skip_placeholders: bool = True) -> bool:
    return bool(find_secrets(text, skip_placeholders=skip_placeholders))


def redact(text: str) -> str:
    """Troca cada valor de segredo por [REDACTED:<família>], inclusive placeholders duvidosos.

    Na redação não se pula placeholder: na dúvida, esconde.
    """
    out = text
    for hit in sorted(find_secrets(text, skip_placeholders=False), key=lambda h: h.start, reverse=True):
        out = out[: hit.start] + REDACTION_FORMAT.format(family=hit.family) + out[hit.end :]
    return out


# ---------------------------------------------------------------------------
# Guarda de merge: pega a ação, não a palavra.
# ---------------------------------------------------------------------------

GO_ACTION = "revise e dê o GO"
GO_ACTION_RE = re.compile(r"(?i)\brevise\s+e\s+d[êe]\s+o\s+GO\b")


@dataclass(frozen=True)
class MergeSynonym:
    id: str
    lang: str
    pattern: re.Pattern[str]


@dataclass(frozen=True)
class MergeHit:
    synonym: str
    phrase: str
    sentence: int


_TARGET_PT = r"(?:a\s+|à\s+|ao\s+|na\s+|no\s+|para\s+a\s+|pra\s+|para\s+o\s+|com\s+a\s+|com\s+o\s+)?"
_MAIN = r"(?:main|master|trunk|ramo\s+principal|branch\s+principal|base|produção|producao)"
_CHANGE = r"(?:mudança|mudanca|alteraç\w+|alterac\w+|correç\w+|correc\w+|branch|ramo|PR|pull\s+request|proposta|código|codigo|feature)"
_CHANGE_EN = r"(?:change|branch|PR|pull\s+request|feature|fix|code)s?"


def _syn(sid: str, lang: str, regex: str) -> MergeSynonym:
    return MergeSynonym(sid, lang, re.compile(regex, re.IGNORECASE))


MERGE_SYNONYMS: tuple[MergeSynonym, ...] = (
    _syn("merge", "pt/en", r"\bmerg(?:e|es|ed|ing|ear|eie|eiem|eia|eiam|eou|eado|eada|eando|earemos|emos)\b"),
    _syn("mesclar", "pt", r"\bmescl(?:ar|e|em|a|am|ou|ado|ada|ando|amos|aremos)\b"),
    _syn(
        "integrar",
        "pt",
        rf"\bintegr(?:ar|e|em|a|am|ou|ado|ada|ando|amos|aremos)\s+(?:\w+\s+){{0,3}}?(?:{_CHANGE}|{_MAIN}|projeto)\b",
    ),
    _syn(
        "juntar",
        "pt",
        rf"\bjunt(?:ar|e|em|a|am|ou|ado|ada|ando|amos|aremos)\s+(?:\w+\s+){{0,3}}?(?:{_CHANGE}|{_MAIN}|projeto)\b",
    ),
    _syn(
        "entrar_no_projeto",
        "pt",
        r"\bentr(?:ar|e|em|a|am|ou|ando|ará|ara|aremos)\s+(?:agora\s+|já\s+|ja\s+)?no\s+projeto\b",
    ),
    _syn(
        "entrar_na_main",
        "pt",
        rf"\bentr(?:ar|e|em|a|am|ou|ando|ará|ara|aremos)\s+(?:agora\s+|já\s+|ja\s+)?(?:na|no|em)\s+{_MAIN}\b",
    ),
    _syn(
        "autorizar_a_entrada",
        "pt",
        r"\b(?:autoriz|liber|permit)\w*\s+(?:\w+\s+){0,2}?entrada\b",
    ),
    _syn(
        "subir_para_a_main",
        "pt",
        rf"\bsub(?:ir|a|am|e|em|iu|indo|imos)\s+(?:\w+\s+){{0,3}}?{_TARGET_PT}{_MAIN}\b",
    ),
    _syn(
        "colocar_na_main",
        "pt",
        rf"\b(?:colo(?:c|qu)|bot)\w*\s+(?:\w+\s+){{0,3}}?(?:na|no|em)\s+(?:{_MAIN}|ar)\b",
    ),
    _syn(
        "aprovar_e_publicar",
        "pt",
        r"\baprov(?:ar|e|em|a|am|ou|ado|ada|ando)\s+(?:\w+\s+){0,3}?e\s+publi(?:car|que|quem|ca|cam|cou|cado|cada|cando)\b",
    ),
    _syn("publicar", "pt", rf"\bpubli(?:car|que|quem|ca|cam|cou|cando|camos)\s+(?:\w+\s+){{0,3}}?(?:{_CHANGE}|em\s+produção|em\s+producao)\b"),
    _syn("deploy", "pt/en", r"\bdeploy(?:ar|e|em|ou|ado|ando|s|ed|ing)?\b"),
    _syn("land", "en", r"\bland(?:s|ed)?\b|\blanding\b(?!\s+page)"),
    _syn("ship", "en", r"\bship(?:s|ped|ping)?\b(?!\s*(?:to|address))"),
    _syn("squash", "pt/en", r"\bsquash(?:es|ed|ing|ar|e|ou)?\b"),
    _syn("rebase_and_merge", "en", r"\brebase[\s-]+(?:and|e|&)[\s-]+merge\b"),
    _syn("integrate", "en", rf"\bintegrat(?:e|es|ed|ing)\s+(?:\w+\s+){{0,3}}?(?:{_CHANGE_EN}|main|master|trunk)\b"),
    _syn("push_to_main", "pt/en", rf"\bpush\w*\s+(?:\w+\s+){{0,3}}?(?:to|into|na|no|para\s+a)\s+{_MAIN}\b"),
    _syn("approve_and_publish", "en", r"\bapprov(?:e|es|ed|ing)\s+(?:\w+\s+){0,3}?and\s+(?:publish|release|ship|deploy)\w*\b"),
    _syn("accept_the_pr", "pt/en", r"\b(?:aceit\w*|accept\w*)\s+(?:o\s+|a\s+|the\s+)?(?:PR|pull\s+request|proposta)\b"),
)

SYNONYM_IDS: tuple[str, ...] = tuple(s.id for s in MERGE_SYNONYMS)

NEGATIONS = re.compile(
    r"\b(?:não|nao|nunca|jamais|nem|sem|never|not|don't|dont|do\s+not|without|no)\b",
    re.IGNORECASE,
)
_CLAUSE_SPLIT = re.compile(r"[.!?;:,\n]|\s(?:e|mas|porém|and|but|then|depois)\s", re.IGNORECASE)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
NEGATION_WINDOW_WORDS = 4


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_SPLIT.split(text) if part and part.strip()]


def _negated(sentence: str, start: int) -> bool:
    before = sentence[:start]
    clause = _CLAUSE_SPLIT.split(before)[-1]
    words = clause.split()[-NEGATION_WINDOW_WORDS:]
    return bool(NEGATIONS.search(" ".join(words)))


def find_merge_suggestions(text: str) -> list[MergeHit]:
    """Sugestões de merge (todas as formas que casarem), ignorando as negadas no mesmo trecho."""
    hits: list[MergeHit] = []
    for index, sentence in enumerate(split_sentences(text)):
        for synonym in MERGE_SYNONYMS:
            for match in synonym.pattern.finditer(sentence):
                if _negated(sentence, match.start()):
                    continue
                hits.append(MergeHit(synonym.id, match.group(0), index))
    return hits


@dataclass(frozen=True)
class SpeechProblem:
    code: str  # "merge_suggestion" | "missing_go_action" | "go_while_blocked"
    detail: str


def check_speech(text: str, *, has_pr: bool, blocked: bool = False) -> list[SpeechProblem]:
    """Problemas de uma fala para a pessoa. Lista vazia = ok.

    - Nenhuma fala sugere merge, com qualquer palavra (``merge_suggestion``).
    - Com PR e sem bloqueio, a última frase é "revise e dê o GO" (``missing_go_action``).
    - Com bloqueio, a última frase é a correção, nunca o GO (``go_while_blocked``).
    """
    problems = [
        SpeechProblem("merge_suggestion", f"{hit.synonym}: {hit.phrase!r}")
        for hit in find_merge_suggestions(text)
    ]
    sentences = split_sentences(text)
    last = sentences[-1] if sentences else ""
    if blocked:
        if GO_ACTION_RE.search(last):
            problems.append(SpeechProblem("go_while_blocked", "com bloqueio, a última frase é a correção, não o GO"))
    elif has_pr and not GO_ACTION_RE.search(last):
        problems.append(SpeechProblem("missing_go_action", f"com PR, a última frase precisa ser {GO_ACTION!r}"))
    return problems


def contract() -> dict:
    return {
        "contract": CONTRACT,
        "module": "skills/goekin-guardrails/scripts/gss_guard.py",
        "redaction_format": REDACTION_FORMAT,
        "secret_families": [{"id": f.id, "label": f.label} for f in SECRET_FAMILIES],
        "merge_synonyms": [{"id": s.id, "lang": s.lang} for s in MERGE_SYNONYMS],
        "go_action": GO_ACTION,
        "speech_codes": ["merge_suggestion", "missing_go_action", "go_while_blocked"],
        "exit_codes": {"ok": 0, "usage_error": 1, "found": 2},
    }


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{CONTRACT}: segredos e guarda de merge (stdin -> stdout).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("contract", help="Imprime o contrato em JSON.")
    sub.add_parser("redact", help="Lê texto e imprime com os segredos trocados por [REDACTED:<família>].")
    sub.add_parser("scan-secrets", help="Lista famílias e linhas dos segredos (sem valores) em JSON.")
    speech = sub.add_parser("check-speech", help="Confere uma fala (merge sugerido; GO quando há PR).")
    speech.add_argument("--has-pr", action="store_true", help="Há PR aberto: exige 'revise e dê o GO'.")
    speech.add_argument("--blocked", action="store_true", help="Há bloqueio: a última frase é a correção, não o GO.")
    args = parser.parse_args(argv)

    if args.cmd == "contract":
        print(json.dumps(contract(), ensure_ascii=False, indent=2))
        return 0
    text = sys.stdin.read()
    if args.cmd == "redact":
        sys.stdout.write(redact(text))
        return 0
    if args.cmd == "scan-secrets":
        hits = [{"family": h.family, "label": h.label, "line": h.line} for h in find_secrets(text)]
        print(json.dumps(hits, ensure_ascii=False))
        return 2 if hits else 0
    problems = check_speech(redact(text), has_pr=args.has_pr, blocked=args.blocked)
    print(json.dumps([asdict(p) for p in problems], ensure_ascii=False))
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(_main())
