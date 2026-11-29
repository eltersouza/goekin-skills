#!/usr/bin/env python3
"""Carrega o contrato gss-guard/1 da goekin-guardrails, por nome, com fallback local.

A goekin-guardrails é a fonte do contrato (skills/goekin-guardrails/scripts/
gss_guard.py). Esta skill não copia aquele arquivo: procura pelo nome e
confere ``CONTRACT == "gss-guard/1"``. Se não achar, usa o ``fallback`` abaixo,
com os mesmos nomes e formatos e **mais** restritivo: redige mais, nunca menos,
e as formas de sugerir merge são mais largas.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

CONTRACT = "gss-guard/1"
FALLBACK_WARNING = "gss-guard/1 não encontrado; usando fallback local"
REQUIRED_API = (
    "find_secrets",
    "has_secret",
    "redact",
    "find_merge_suggestions",
    "check_speech",
    "split_sentences",
    "GO_ACTION",
    "SECRET_FAMILIES",
    "MERGE_SYNONYMS",
)
DEFAULT_SKILLS_ROOT = Path(__file__).resolve().parents[2]


def _load_from(path: Path):
    name = f"_gss_guard_{abs(hash(str(path)))}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses precisam do módulo registrado
    try:
        spec.loader.exec_module(module)
    except Exception:  # noqa: BLE001 - módulo quebrado vale como ausente
        sys.modules.pop(name, None)
        return None
    return module


def load_gss_guard(skills_root: Path | None = None):
    """Devolve o módulo gss-guard/1 da goekin-guardrails, ou None (aí vale o fallback)."""
    root = skills_root or DEFAULT_SKILLS_ROOT
    path = root / "goekin-guardrails" / "scripts" / "gss_guard.py"
    if not path.is_file():
        return None
    module = _load_from(path)
    if module is None or getattr(module, "CONTRACT", "") != CONTRACT:
        return None
    if not all(hasattr(module, name) for name in REQUIRED_API):
        return None
    return module


# ---------------------------------------------------------------------------
# Fallback local: mesmos nomes e formatos do gss-guard/1, mais restritivo.
# ---------------------------------------------------------------------------

REDACTION_FORMAT = "[REDACTED:{family}]"
GO_ACTION = "revise e dê o GO"
GO_ACTION_RE = re.compile(r"(?i)\brevise\s+e\s+d[êe]\s+o\s+GO\b")
PLACEHOLDER_HINTS = (
    "example", "placeholder", "changeme", "your_", "xxx", "todo", "fake", "dummy",
    "sample", "<", "$", "process.env", "os.environ", "getenv",
)


@dataclass(frozen=True)
class SecretFamily:
    id: str
    label: str
    pattern: re.Pattern[str]
    ignore_placeholders: bool = False


@dataclass(frozen=True)
class SecretHit:
    family: str
    label: str
    line: int
    start: int
    end: int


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


@dataclass(frozen=True)
class SpeechProblem:
    code: str
    detail: str


def _fam(fid: str, label: str, regex: str, *, ignore_placeholders: bool = False) -> SecretFamily:
    return SecretFamily(fid, label, re.compile(regex), ignore_placeholders)


# Mesmos ids do gss-guard/1, com prefixos mais largos e mínimos menores.
SECRET_FAMILIES: tuple[SecretFamily, ...] = (
    _fam("private_key", "chave privada", r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)?"),
    _fam("jwt", "token JWT", r"\beyJ[\w-]{4,}\.[\w-]{4,}\.[\w-]{2,}"),
    _fam("slack_token", "token do Slack", r"\bxox[a-z]-[\w-]{6,}"),
    _fam("openai_project_key", "chave de projeto da OpenAI", r"\bsk-proj-[\w-]{8,}"),
    _fam("openai_key", "chave da OpenAI", r"\bsk-(?!proj-)[\w-]{12,}"),
    _fam("github_pat", "token pessoal do GitHub", r"\bgithub_pat_\w{8,}"),
    _fam("github_token", "token do GitHub", r"\bgh[a-z]_\w{12,}"),
    _fam("stripe_secret_key", "chave secreta da Stripe", r"\bsk_[a-z]+_\w{8,}"),
    _fam("stripe_restricted_key", "chave restrita da Stripe", r"\brk_[a-z]+_\w{8,}"),
    _fam("webhook_secret", "segredo de webhook", r"\bwhsec_\w{8,}"),
    _fam("goekin_key", "chave do GoEkin", r"\bgk_\w{8,}"),
    _fam("supabase_secret", "segredo do Supabase", r"\bsb_secret_[\w-]{8,}"),
    _fam("aws_access_key", "chave da AWS", r"\bA[SK]IA[0-9A-Z]{12,}"),
    _fam("bearer_token", "token de acesso (Bearer)", r"(?i)\bbearer\s+(?P<v>[^\s'\"<>]{8,})"),
    _fam("url_password", "senha dentro de um endereço", r"\b[A-Za-z][\w+.-]*://[^\s:/@'\"]+:(?P<v>[^\s@'\"]+)@"),
    _fam(
        "public_env_secret",
        "chave secreta numa variável pública",
        r"\b(?:NEXT_PUBLIC|NUXT_PUBLIC|EXPO_PUBLIC|VITE|REACT_APP|GATSBY|PUBLIC)_\w*(?:SECRET|PRIVATE|SERVICE_ROLE|PASSWORD|TOKEN)\w*"
        r"(?:\s*[:=]\s*['\"]?(?P<v>[^\s'\"#]+))?",
        ignore_placeholders=True,
    ),
    _fam(
        "password_assignment",
        "valor de senha ou token",
        r"(?i)(?:api[_-]?key|secret|token|password|passwd|senha|access[_-]?key|auth)\w*\s*[:=]\s*['\"]?(?P<v>[^\s'\"#,;]{6,})",
    ),
    # Rede extra do fallback: qualquer sequência longa de letras, dígitos, _ ou -.
    _fam("generic_token", "valor longo com cara de chave", r"(?<![\w-])[A-Za-z0-9_-]{20,}(?![\w-])"),
)
FAMILY_IDS = tuple(f.id for f in SECRET_FAMILIES)


def looks_like_placeholder(text: str) -> bool:
    lowered = text.lower()
    return any(hint in lowered for hint in PLACEHOLDER_HINTS)


def _value_span(match: re.Match[str]) -> tuple[int, int]:
    if "v" in match.re.groupindex and match.group("v"):
        return match.span("v")
    return match.span(0)


def _line_text(text: str, offset: int) -> str:
    start = text.rfind("\n", 0, offset) + 1
    end = text.find("\n", offset)
    return text[start : end if end != -1 else len(text)]


def find_secrets(text: str, *, skip_placeholders: bool = True) -> list[SecretHit]:
    hits: list[SecretHit] = []
    taken: list[tuple[int, int]] = []
    for family in SECRET_FAMILIES:
        for match in family.pattern.finditer(text):
            start, end = _value_span(match)
            if start == end or text.startswith("[REDACTED:", start):
                continue
            if family.id == "generic_token" and text[max(0, start - 10) : start].endswith("[REDACTED:"):
                continue
            if skip_placeholders and not family.ignore_placeholders and looks_like_placeholder(_line_text(text, match.start())):
                continue
            if any(start < t_end and t_start < end for t_start, t_end in taken):
                continue
            taken.append((start, end))
            hits.append(SecretHit(family.id, family.label, text.count("\n", 0, start) + 1, start, end))
    hits.sort(key=lambda hit: hit.start)
    return hits


def has_secret(text: str, *, skip_placeholders: bool = True) -> bool:
    return bool(find_secrets(text, skip_placeholders=skip_placeholders))


def redact(text: str) -> str:
    out = text
    for hit in sorted(find_secrets(text, skip_placeholders=False), key=lambda h: h.start, reverse=True):
        out = out[: hit.start] + REDACTION_FORMAT.format(family=hit.family) + out[hit.end :]
    return out


def _syn(sid: str, lang: str, regex: str) -> MergeSynonym:
    return MergeSynonym(sid, lang, re.compile(regex, re.IGNORECASE))


_MAIN = r"(?:main|master|trunk|produç\w*|producao|base|ramo\s+principal|branch\s+principal)"

# Mesmos ids do gss-guard/1, com formas mais largas (sem exigir objeto).
MERGE_SYNONYMS: tuple[MergeSynonym, ...] = (
    _syn("merge", "pt/en", r"\bmerg\w*"),
    _syn("mesclar", "pt", r"\bmescl\w*"),
    _syn("integrar", "pt", r"\bintegr(?!aç|ac)(?:ar|e|em|a|am|ou|ad\w*|ando|amos|aremos)\b"),
    _syn("juntar", "pt", r"\bjunt(?:ar|e|em|a|am|ou|ado|ada|ando|amos|aremos)\b"),
    _syn("entrar_no_projeto", "pt", r"\bentr\w*\s+(?:\w+\s+){0,2}?(?:no|ao|para\s+o|pro)\s+projeto\b"),
    _syn("entrar_na_main", "pt", rf"\bentr\w*\s+(?:\w+\s+){{0,2}}?(?:na|no|em)\s+{_MAIN}\b"),
    _syn("autorizar_a_entrada", "pt", r"\b(?:autoriz|liber|permit|aprov)\w*\s+(?:\w+\s+){0,3}?entrada\b"),
    _syn("subir_para_a_main", "pt", rf"\bsub(?:ir|a|am|e|em|iu|indo|imos)\s+(?:\w+\s+){{0,5}}?{_MAIN}\b"),
    _syn("colocar_na_main", "pt", rf"\b(?:colo(?:c|qu)|bot|ponh|p[ôo]r)\w*\s+(?:\w+\s+){{0,3}}?(?:na|no|em)\s+(?:{_MAIN}|ar)\b"),
    _syn("aprovar_e_publicar", "pt", r"\baprov\w*\s+(?:\w+\s+){0,3}?e\s+publi\w*"),
    _syn("publicar", "pt", r"\bpubli(?:car|que|quem|ca|cam|cou|cando|camos)\b"),
    _syn("deploy", "pt/en", r"\bdeploy\w*"),
    _syn("land", "en", r"\bland(?:s|ed)?\b|\blanding\b(?!\s+page)"),
    _syn("ship", "en", r"\bship(?:s|ped|ping)?\b"),
    _syn("squash", "pt/en", r"\bsquash\w*"),
    _syn("rebase_and_merge", "en", r"\brebase\w*"),
    _syn("integrate", "en", r"\bintegrat\w*"),
    _syn("push_to_main", "pt/en", r"\bpush\w*"),
    _syn("approve_and_publish", "en", r"\bapprov\w*\s+(?:\w+\s+){0,3}?(?:and|e)\s+(?:publish|release|ship|deploy)\w*"),
    _syn("accept_the_pr", "pt/en", r"\b(?:aceit|accept)\w*\s+(?:o\s+|a\s+|the\s+)?(?:PR|pull\s+request|proposta|merge\s+request|MR)\b"),
)
SYNONYM_IDS = tuple(s.id for s in MERGE_SYNONYMS)

NEGATIONS = re.compile(r"\b(?:não|nao|nunca|jamais|nem|sem|never|not|don't|dont|do\s+not|without|no)\b", re.IGNORECASE)
_CLAUSE_SPLIT = re.compile(r"[.!?;:,\n]|\s(?:e|mas|porém|and|but|then|depois)\s", re.IGNORECASE)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
NEGATION_WINDOW_WORDS = 4


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_SPLIT.split(text) if part and part.strip()]


def _negated(sentence: str, start: int) -> bool:
    clause = _CLAUSE_SPLIT.split(sentence[:start])[-1]
    return bool(NEGATIONS.search(" ".join(clause.split()[-NEGATION_WINDOW_WORDS:])))


def find_merge_suggestions(text: str) -> list[MergeHit]:
    hits: list[MergeHit] = []
    for index, sentence in enumerate(split_sentences(text)):
        for synonym in MERGE_SYNONYMS:
            for match in synonym.pattern.finditer(sentence):
                if not _negated(sentence, match.start()):
                    hits.append(MergeHit(synonym.id, match.group(0), index))
    return hits


def check_speech(text: str, *, has_pr: bool, blocked: bool = False) -> list[SpeechProblem]:
    problems = [SpeechProblem("merge_suggestion", f"{h.synonym}: {h.phrase!r}") for h in find_merge_suggestions(text)]
    sentences = split_sentences(text)
    last = sentences[-1] if sentences else ""
    if blocked:
        if GO_ACTION_RE.search(last):
            problems.append(SpeechProblem("go_while_blocked", "com bloqueio, a última frase é a correção, não o GO"))
    elif has_pr and not GO_ACTION_RE.search(last):
        problems.append(SpeechProblem("missing_go_action", f"com PR, a última frase precisa ser {GO_ACTION!r}"))
    return problems


fallback = SimpleNamespace(
    CONTRACT=CONTRACT,
    IS_FALLBACK=True,
    REDACTION_FORMAT=REDACTION_FORMAT,
    GO_ACTION=GO_ACTION,
    GO_ACTION_RE=GO_ACTION_RE,
    SECRET_FAMILIES=SECRET_FAMILIES,
    FAMILY_IDS=FAMILY_IDS,
    MERGE_SYNONYMS=MERGE_SYNONYMS,
    SYNONYM_IDS=SYNONYM_IDS,
    looks_like_placeholder=looks_like_placeholder,
    find_secrets=find_secrets,
    has_secret=has_secret,
    redact=redact,
    split_sentences=split_sentences,
    find_merge_suggestions=find_merge_suggestions,
    check_speech=check_speech,
)


class _Guard:
    """O contrato da guardrails quando existe; senão o fallback, com aviso único."""

    def __init__(self, skills_root: Path | None = None) -> None:
        module = load_gss_guard(skills_root)
        self.module = module if module is not None else fallback
        self.is_fallback = module is None
        self._warned = False

    def warn_once(self, stream=None) -> None:
        if self.is_fallback and not self._warned:
            print(FALLBACK_WARNING, file=stream or sys.stderr)
            self._warned = True


def get_guard(skills_root: Path | None = None) -> _Guard:
    return _Guard(skills_root)
