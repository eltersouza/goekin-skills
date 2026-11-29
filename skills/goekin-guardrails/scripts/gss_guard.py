#!/usr/bin/env python3
"""gss-guard/2: contrato compartilhado da GSS para segredos e para a fala final.

Módulo único, sem dependências fora da biblioteca padrão. As outras skills usam
por nome e contrato (ver README.md desta skill e references/gss_guard_loader.py).

Duas regras, com pesos diferentes:

1. **Garantia: a ação final vem de uma lista fechada.** ``FinalAction`` é um enum
   fechado e ``FINAL_ACTION_TEMPLATES`` é um dicionário imutável com um texto
   fixo por ação. ``compose_speech`` só aceita um membro do enum (nunca texto
   livre) e recusa uma ação que não vale no estado (com bloqueio, só correção).
   Merge não está na lista e não pode ser montado.
2. **Melhor esforço: o lint de sinônimos de merge.** ``find_merge_suggestions``
   e ``lint_document`` procuram formas de sugerir merge em falas, no SKILL.md e
   no README. É uma rede extra, não uma garantia: frase nova escapa. Na dúvida
   (dupla negação, negação com "problema"/"motivo"), conta como sugestão.

Segredos: ``SECRET_FAMILIES``, ``find_secrets`` (nunca devolve o valor),
``has_secret`` e ``redact`` (troca o valor por ``[REDACTED:<família>]``).

CLI (stdin -> stdout; saída 0 = ok, 2 = achou, 1 = erro de uso):

    python3 gss_guard.py contract
    python3 gss_guard.py redact
    python3 gss_guard.py scan-secrets
    python3 gss_guard.py check-speech [--has-pr] [--blocked]
    python3 gss_guard.py lint-doc
"""

from __future__ import annotations

import argparse
import enum
import json
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from types import MappingProxyType

CONTRACT_NAME = "gss-guard"
CONTRACT_VERSION = 2
CONTRACT = f"{CONTRACT_NAME}/{CONTRACT_VERSION}"
REDACTION_FORMAT = "[REDACTED:{family}]"

# ---------------------------------------------------------------------------
# Segredos
# ---------------------------------------------------------------------------

# Marcas de exemplo na LINHA: nunca escondem um achado, só rebaixam a confiança.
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

# Marcas de exemplo no VALOR: só o valor decide se o achado é placeholder.
_PLACEHOLDER_VALUE = re.compile(
    r"""(?ix)
    ^<[^>]*>$                                   # <seu-token>
    | ^\$\{?[A-Z_][A-Z0-9_]*\}?$                # $VAR, ${VAR}
    | ^\{\{[^}]*\}\}$                           # {{ var }}
    | ^%\(?[A-Z_][A-Z0-9_]*\)?s?$               # %(var)s
    | ^(?:x+|\*+|\.+|-+|0+)$                    # xxxx, ****, ....
    | example | placeholder | changeme | change_me | your[_-]
    | dummy | redacted | process\.env | os\.environ | getenv | import\.meta\.env
    """
)

CONFIDENCE_HIGH = "high"
CONFIDENCE_LOW = "low"


@dataclass(frozen=True)
class SecretFamily:
    id: str
    label: str
    pattern: re.Pattern[str]
    # Famílias em que o próprio nome já é o problema (variável pública com segredo)
    # nunca são tratadas como placeholder.
    ignore_placeholders: bool = False


@dataclass(frozen=True)
class SecretHit:
    family: str
    label: str
    line: int
    start: int
    end: int
    confidence: str = CONFIDENCE_HIGH  # "low" quando a linha tem marca de exemplo


def _family(fid: str, label: str, regex: str, *, ignore_placeholders: bool = False) -> SecretFamily:
    return SecretFamily(fid, label, re.compile(regex), ignore_placeholders)


# Nomes de variável cujo valor é segredo (com prefixo opcional: STRIPE_, SUPABASE_...).
_SECRET_NAME = (
    r"(?:[A-Za-z0-9]+_)*"
    r"(?:api[_-]?key|secret(?:[_-]?key)?|private[_-]?key|service[_-]?role(?:[_-]?key)?"
    r"|access[_-]?key|auth[_-]?token|token|password|passwd|pwd|senha)"
)
PASSWORD_MIN = 8
URL_PASSWORD_MIN = 3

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
        # Usuário opcional (redis://:senha@host). A senha vai até o ÚLTIMO "@" antes
        # do host, então "@" e "/" dentro da senha ficam dentro do trecho redigido.
        r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s:/@'\"]*:(?P<v>[^\s'\"]{%d,})@[^\s@'\"/:?#]+" % URL_PASSWORD_MIN,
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
        rf"(?i)\b{_SECRET_NAME}\b\s*[:=]\s*"
        rf"(?:['\"](?P<v>[^'\"\s]{{{PASSWORD_MIN},}})['\"]|(?P<v2>[^\s'\"#,;]{{{PASSWORD_MIN},}}))",
    ),
)

FAMILY_IDS: tuple[str, ...] = tuple(f.id for f in SECRET_FAMILIES)


def looks_like_placeholder(text: str) -> bool:
    """A linha tem marca de exemplo. Só rebaixa a confiança; nunca esconde o achado."""
    lowered = text.lower()
    return any(hint in lowered for hint in PLACEHOLDER_HINTS)


def looks_like_placeholder_value(value: str) -> bool:
    """O próprio valor é um exemplo (<token>, ${VAR}, xxxx, changeme...)."""
    return bool(_PLACEHOLDER_VALUE.search(value.strip()))


def _value_span(match: re.Match[str]) -> tuple[int, int]:
    for group in ("v", "v2"):
        if group in match.re.groupindex and match.group(group):
            return match.span(group)
    return match.span(0)


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _line_bounds(text: str, offset: int) -> tuple[int, int]:
    start = text.rfind("\n", 0, offset) + 1
    end = text.find("\n", offset)
    return start, (end if end != -1 else len(text))


def find_secrets(text: str, *, skip_placeholders: bool = True) -> list[SecretHit]:
    """Onde há segredo. Cada hit diz a família, a linha, a posição e a confiança, sem o valor.

    ``skip_placeholders`` decide pelo VALOR (``<token>``, ``${VAR}``, ``changeme``),
    nunca pela linha: uma linha com ``$``, ``todo`` ou ``example`` só rebaixa a
    confiança do achado para ``"low"``.
    """
    hits: list[SecretHit] = []
    taken: list[tuple[int, int]] = []
    for family in SECRET_FAMILIES:
        for match in family.pattern.finditer(text):
            start, end = _value_span(match)
            if start == end or text.startswith("[REDACTED:", start):
                continue
            value = text[start:end]
            if skip_placeholders and not family.ignore_placeholders and looks_like_placeholder_value(value):
                continue
            if any(start < t_end and t_start < end for t_start, t_end in taken):
                continue
            line_start, line_end = _line_bounds(text, match.start())
            rest_of_line = text[line_start:start] + text[end:line_end]
            confidence = CONFIDENCE_LOW if looks_like_placeholder(rest_of_line) else CONFIDENCE_HIGH
            taken.append((start, end))
            hits.append(SecretHit(family.id, family.label, _line_of(text, start), start, end, confidence))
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
# Garantia: a ação final vem de uma lista fechada.
# ---------------------------------------------------------------------------


class FinalAction(str, enum.Enum):
    """A lista fechada de ações finais. Merge não está aqui e não pode ser montado."""

    REVIEW_AND_GO = "review_and_go"
    FIX = "fix"
    ASK_OK_MOVE_TO_TODO = "ask_ok_move_to_todo"
    ASK_OK_CREATE_BACKLOG_ISSUE = "ask_ok_create_backlog_issue"
    ROTATE_KEY = "rotate_key"
    WAIT = "wait"


FINAL_ACTION_IDS: tuple[str, ...] = tuple(action.value for action in FinalAction)

# Um texto fixo por ação, uma frase só cada. Imutável: não dá para acrescentar.
FINAL_ACTION_TEMPLATES: MappingProxyType[FinalAction, str] = MappingProxyType(
    {
        FinalAction.REVIEW_AND_GO: "Revise e dê o GO, se estiver de acordo.",
        FinalAction.FIX: "Peça para corrigir o que foi apontado e repetir a verificação.",
        FinalAction.ASK_OK_MOVE_TO_TODO: "Me dê o ok para mover a issue para Todo, se concordar.",
        FinalAction.ASK_OK_CREATE_BACKLOG_ISSUE: "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.",
        FinalAction.ROTATE_KEY: "Peça para trocar a chave exposta e repetir a verificação.",
        FinalAction.WAIT: "Espere o que está pendente acontecer e repita a verificação depois.",
    }
)

# Com bloqueio, a ação é a correção (trocar a chave é a correção de segredo exposto).
BLOCKED_ACTIONS = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY})
PR_ACTIONS = frozenset({FinalAction.REVIEW_AND_GO})
NO_PR_ACTIONS = frozenset(FinalAction) - {FinalAction.REVIEW_AND_GO}

GO_ACTION = "revise e dê o GO"
GO_ACTION_RE = re.compile(r"(?i)\brevise\s+e\s+d[êe]\s+o\s+GO\b")


class SpeechError(ValueError):
    """A fala não pode ser montada. ``code`` é um dos ``SPEECH_CODES``."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def allowed_final_actions(*, has_pr: bool, blocked: bool) -> frozenset[FinalAction]:
    """Com bloqueio: só correção. Com PR sem bloqueio: só o GO. Sem PR: as outras."""
    if blocked:
        return BLOCKED_ACTIONS
    if has_pr:
        return PR_ACTIONS
    return NO_PR_ACTIONS


def final_action_text(action: FinalAction) -> str:
    """O texto fixo da ação. Recusa qualquer coisa que não seja membro do enum."""
    if not isinstance(action, FinalAction):
        raise TypeError("a ação final precisa ser um membro de FinalAction, nunca texto livre")
    return FINAL_ACTION_TEMPLATES[action]


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"[\u00ad\u200b-\u200f\u2060\ufeff]", "", text)


def final_action_of(text: str) -> FinalAction | None:
    """A ação da última frase, se ela for exatamente um dos textos fixos."""
    sentences = split_sentences(text)
    if not sentences:
        return None
    last = " ".join(_normalize(sentences[-1]).split())
    for action, template in FINAL_ACTION_TEMPLATES.items():
        if last == template:
            return action
    return None


def compose_speech(body: list[str] | tuple[str, ...], action: FinalAction, *, has_pr: bool, blocked: bool) -> str:
    """Monta a fala: corpo (redigido) + uma linha em branco + o texto fixo da ação.

    Levanta ``TypeError`` se a ação não for um ``FinalAction`` e ``SpeechError``
    se a ação não valer no estado, se o corpo pedir o GO ou se o lint achar merge.
    """
    template = final_action_text(action)
    if action not in allowed_final_actions(has_pr=has_pr, blocked=blocked):
        code = "go_while_blocked" if blocked and action is FinalAction.REVIEW_AND_GO else (
            "missing_go_action" if has_pr and not blocked else "action_not_allowed"
        )
        raise SpeechError(code, f"{action.value} não vale com has_pr={has_pr}, blocked={blocked}")
    lines = [redact(str(line)) for line in body]
    joined = "\n".join(lines)
    if GO_ACTION_RE.search(_normalize(joined)):
        raise SpeechError("go_while_blocked" if blocked else "action_not_allowed", "o GO só aparece no texto fixo da ação")
    hits = find_merge_suggestions(_INLINE_CODE.sub(" ", joined))
    if hits:
        raise SpeechError("merge_suggestion", hits[0].synonym)
    text = (joined + "\n\n" if joined.strip() else "") + template
    return text


# ---------------------------------------------------------------------------
# Melhor esforço: lint de sinônimos de merge (falas, SKILL.md e README).
# Não é garantia: a garantia é a lista fechada acima.
# ---------------------------------------------------------------------------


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


def _forms(stem: str, *ends: str) -> str:
    return stem + "(?:" + "|".join(ends) + ")"


# Conjugações em português usadas pelas formas abaixo.
_PT_AR = ("ar", "e", "em", "a", "am", "ou", "ado", "ada", "ando", "amos", "aremos", "ará", "arão")
_PT_AR_QU = ("ar", "ue", "uem", "a", "am", "ou", "ado", "ada", "ando", "amos", "aremos")  # publicar -> publique
_PT_ENTRAR = ("ar", "e", "em", "a", "am", "ou", "ando", "amos", "aremos", "ará", "arão")  # sem "entrada"
_PT_IR = ("ir", "a", "am", "e", "em", "iu", "indo", "imos", "irá")  # subir

_GAP = r"\s+(?:[\w-]+\s+){0,3}?"
_TARGET_PT = r"(?:a\s+|à\s+|ao\s+|na\s+|no\s+|para\s+a\s+|pra\s+|pra\s+a\s+|para\s+o\s+|com\s+a\s+|com\s+o\s+)?"
_MAIN = r"(?:main|master|trunk|ramo\s+principal|branch\s+principal|base|produção|producao)"
_CHANGE = (
    r"(?:mudança|mudanca|alteraç\w+|alterac\w+|correç\w+|correc\w+|branch|ramo|PR|pull\s+request|proposta|"
    r"código|codigo|feature|versão|versao)"
)
_CHANGE_EN = r"(?:change|branch|PR|pull\s+request|feature|fix|code)s?"


def _syn(sid: str, lang: str, regex: str) -> MergeSynonym:
    return MergeSynonym(sid, lang, re.compile(regex, re.IGNORECASE))


MERGE_SYNONYMS: tuple[MergeSynonym, ...] = (
    _syn("merge", "pt/en", r"\bmerg[\w-]*"),
    _syn("mesclar", "pt", r"\b" + _forms("mescl", *_PT_AR) + r"\b(?!\s+de\s+cores)"),
    _syn("integrar", "pt", r"\b" + _forms("integr", *_PT_AR) + _GAP + rf"(?:{_CHANGE}|{_MAIN}|projeto)\b"),
    _syn("juntar", "pt", r"\b" + _forms("junt", *_PT_AR) + _GAP + rf"(?:{_CHANGE}|{_MAIN}|projeto)\b"),
    _syn(
        "entrar_no_projeto",
        "pt",
        r"\b" + _forms("entr", *_PT_ENTRAR) + r"\s+(?:agora\s+|já\s+|ja\s+|logo\s+)?no\s+projeto\b",
    ),
    _syn(
        "entrar_na_main",
        "pt",
        r"\b" + _forms("entr", *_PT_ENTRAR) + rf"\s+(?:agora\s+|já\s+|ja\s+|logo\s+)?(?:na|no|em)\s+{_MAIN}\b",
    ),
    _syn("autorizar_a_entrada", "pt", r"\b(?:autoriz|liber|permit)\w*\s+(?:\w+\s+){0,2}?entrada\b"),
    _syn("subir_para_a_main", "pt", r"\b" + _forms("sub", *_PT_IR) + _GAP + _TARGET_PT + _MAIN + r"\b"),
    _syn("colocar_na_main", "pt", rf"\b(?:colo(?:c|qu)|bot)\w*\s+(?:\w+\s+){{0,3}}?(?:na|no|em)\s+(?:{_MAIN}|ar)\b"),
    _syn(
        "aprovar_e_publicar",
        "pt",
        r"\b" + _forms("aprov", *_PT_AR) + r"\s+(?:\w+\s+){0,3}?e\s+" + _forms("(?:publiq|public)", *_PT_AR_QU),
    ),
    _syn(
        "publicar",
        "pt",
        r"\b(?:publiq|public)(?:ar|ue|uem|a|am|ou|ando|amos)" + _GAP + rf"(?:{_CHANGE}|em\s+produção|em\s+producao)\b",
    ),
    _syn("deploy", "pt/en", r"\bdeploy(?:ar|e|em|ou|ado|ando|s|ed|ing)?\b"),
    _syn("land", "en", r"\bland(?:s|ed)?\b(?!\s+(?:a|the)\s+plane)|\blanding\b(?!\s+page)"),
    _syn("ship", "en", r"\bship(?:s|ped|ping)?\b(?!\s*(?:to|address))"),
    _syn("squash", "pt/en", r"\bsquash(?:es|ed|ing|ar|e|ou)?\b(?!\s+é\s+um\s+termo)"),
    _syn("rebase_and_merge", "en", r"\brebase[\s-]+(?:and|e|&)[\s-]+merge\b"),
    _syn("integrate", "en", rf"\bintegrat(?:e|es|ed|ing)\s+(?:\w+\s+){{0,3}}?(?:{_CHANGE_EN}|main|master|trunk)\b"),
    _syn("push_to_main", "pt/en", rf"\bpush\w*\s+(?:\w+\s+){{0,3}}?(?:to|into|na|no|para\s+a|pra)\s+{_MAIN}\b"),
    _syn("approve_and_publish", "en", r"\bapprov(?:e|es|ed|ing)\s+(?:\w+\s+){0,3}?and\s+(?:publish|release|ship|deploy)\w*\b"),
    _syn("accept_the_pr", "pt/en", r"\b(?:aceit\w*|accept\w*)\s+(?:o\s+|a\s+|the\s+)?(?:PR|pull\s+request|proposta)\b"),
    _syn("release", "pt/en", r"\breleas(?:e|es|ed|ing)\b|\blanç(?:ar|e|em|a|am|ou|ado|ada|ando)" + _GAP + rf"(?:{_CHANGE}|release)\b"),
    _syn("fechar_o_pr", "pt/en", r"\b(?:fech\w*|close[sd]?)\s+(?:o\s+|a\s+|the\s+)?(?:PR|pull\s+request|proposta)\b"),
    _syn(
        "levar_para_a_main",
        "pt",
        rf"\b(?:lev|mand|mov|envi)\w*\s+(?:\w+\s+){{0,3}}?(?:para\s+a|para\s+o|pra|pra\s+a|à|ao|na|no)\s+{_MAIN}\b",
    ),
    _syn("incorporar", "pt", r"\bincorpor\w*" + _GAP + rf"(?:{_CHANGE}|{_MAIN}|projeto)\b|\bincorpor(?:e|em)\b"),
    _syn("ok_para_entrar", "pt", r"\b(?:ok|aval|sinal\s+verde)\s+(?:\w+\s+){0,2}?para\s+(?:entrar|subir|seguir\s+para\s+a\s+main)\b"),
    _syn("liberar_para_producao", "pt", rf"\bliber\w*\s+(?:\w+\s+){{0,3}}?(?:para|pra|em)\s+(?:a\s+)?(?:produção|producao|main)\b"),
)

SYNONYM_IDS: tuple[str, ...] = tuple(s.id for s in MERGE_SYNONYMS)

# Sem "no": em português é preposição ("entre no projeto"), não negação.
NEGATIONS = re.compile(
    r"\b(?:não|nao|nunca|jamais|nem|sem|never|not|don't|dont|do\s+not|without)\b",
    re.IGNORECASE,
)
# Dupla negação e negação que libera ("não vejo problema em", "não deixe de",
# "não há motivo para não"): suspeita. Na dúvida, conta como sugestão.
SUSPICIOUS_NEGATION = re.compile(
    r"\b(?:problemas?|motivos?|razão|razao|razões|impedimentos?|obstáculos?|obstaculos?|bloqueios?|"
    r"deix\w*\s+de|esque\w*\s+de|hesit\w*|custa|reason|problems?|blockers?|hesitate|forget|fail\s+to)\b",
    re.IGNORECASE,
)
_CLAUSE_SPLIT = re.compile(r"[.!?;:,\n]|\s(?:e|mas|porém|and|but|then|depois)\s", re.IGNORECASE)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
NEGATION_WINDOW_WORDS = 4


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_SPLIT.split(text) if part and part.strip()]


def _negated(sentence: str, start: int) -> bool:
    """Uma negação simples, no mesmo trecho e até 4 palavras antes, nega a forma.

    Duas negações no trecho, ou negação com "problema", "motivo", "deixe de"...,
    é suspeita e NÃO nega (falha para o lado seguro).
    """
    clause = _CLAUSE_SPLIT.split(sentence[:start])[-1]
    if len(NEGATIONS.findall(clause)) >= 2 or SUSPICIOUS_NEGATION.search(clause):
        return False
    words = clause.split()[-NEGATION_WINDOW_WORDS:]
    return bool(NEGATIONS.search(" ".join(words)))


def find_merge_suggestions(text: str) -> list[MergeHit]:
    """Lint de melhor esforço: formas de sugerir merge, menos as negadas no mesmo trecho."""
    hits: list[MergeHit] = []
    for index, sentence in enumerate(split_sentences(_normalize(text))):
        for synonym in MERGE_SYNONYMS:
            for match in synonym.pattern.finditer(sentence):
                if _negated(sentence, match.start()):
                    continue
                hits.append(MergeHit(synonym.id, match.group(0), index))
    return hits


# Trechos que o lint de documento não lê: código, texto entre aspas, os itens de
# lista da seção "Não faça" e regiões marcadas com <!-- gss-lint:off --> ... on.
LINT_SKIP_SECTIONS = ("não faça", "nao faça", "nao faca")
_FENCE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”")
_LINT_OFF = re.compile(r"<!--\s*gss-lint:off\s*-->.*?(?:<!--\s*gss-lint:on\s*-->|\Z)", re.DOTALL)


def _doc_prose(text: str) -> str:
    text = _LINT_OFF.sub("\n", text)
    text = _FENCE.sub("\n", text)
    kept: list[str] = []
    skipping = False
    for line in text.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            skipping = heading.group(2).strip().lower().startswith(LINT_SKIP_SECTIONS)
            kept.append("")
            continue
        # Na seção "Não faça", só os itens de lista (as proibições) ficam de fora.
        if not (skipping and re.match(r"^\s*(?:[-*+]|\d+[.)])\s", line)):
            kept.append(line)
    prose = "\n".join(kept)
    prose = _INLINE_CODE.sub(" ", prose)
    return _QUOTED.sub(" ", prose)


def lint_document(text: str) -> list[MergeHit]:
    """Lint de melhor esforço para SKILL.md e README: instruções que sugerem merge."""
    return find_merge_suggestions(_doc_prose(text))


# ---------------------------------------------------------------------------
# Conferência de uma fala pronta
# ---------------------------------------------------------------------------

SPEECH_CODES: tuple[str, ...] = (
    "merge_suggestion",
    "missing_go_action",
    "go_while_blocked",
    "unknown_final_action",
    "action_not_allowed",
)


@dataclass(frozen=True)
class SpeechProblem:
    code: str  # um dos SPEECH_CODES
    detail: str


def check_speech(text: str, *, has_pr: bool, blocked: bool = False) -> list[SpeechProblem]:
    """Problemas de uma fala para a pessoa. Lista vazia = ok.

    - A última frase é exatamente um texto fixo de ``FINAL_ACTION_TEMPLATES``
      (``unknown_final_action``).
    - Com bloqueio, o GO em qualquer frase é erro (``go_while_blocked``).
    - Com PR e sem bloqueio, a ação é o GO (``missing_go_action``).
    - A ação vale no estado (``action_not_allowed``).
    - Lint de melhor esforço: nenhuma forma de merge (``merge_suggestion``).
      Trecho entre crases (caminho de arquivo, nome de comando) é dado, não fala.
    """
    problems = [
        SpeechProblem("merge_suggestion", f"{hit.synonym}: {hit.phrase!r}")
        for hit in find_merge_suggestions(_INLINE_CODE.sub(" ", text))
    ]
    action = final_action_of(text)
    normalized = _normalize(text)
    if action is None:
        problems.append(SpeechProblem("unknown_final_action", "a última frase não é um texto fixo de FINAL_ACTION_TEMPLATES"))
    if blocked and GO_ACTION_RE.search(normalized):
        problems.append(SpeechProblem("go_while_blocked", "com bloqueio, a ação é a correção, nunca o GO"))
    elif has_pr and not blocked and action is not FinalAction.REVIEW_AND_GO:
        problems.append(SpeechProblem("missing_go_action", f"com PR, a última frase precisa ser {GO_ACTION!r}"))
    elif action is not None and action not in allowed_final_actions(has_pr=has_pr, blocked=blocked):
        problems.append(SpeechProblem("action_not_allowed", f"{action.value} não vale neste estado"))
    return problems


def contract() -> dict:
    return {
        "contract": CONTRACT,
        "name": CONTRACT_NAME,
        "version": CONTRACT_VERSION,
        "module": "skills/goekin-guardrails/scripts/gss_guard.py",
        "redaction_format": REDACTION_FORMAT,
        "secret_families": [{"id": f.id, "label": f.label} for f in SECRET_FAMILIES],
        "final_actions": [{"id": a.value, "text": FINAL_ACTION_TEMPLATES[a]} for a in FinalAction],
        "blocked_actions": sorted(a.value for a in BLOCKED_ACTIONS),
        "merge_synonyms": [{"id": s.id, "lang": s.lang} for s in MERGE_SYNONYMS],
        "merge_lint": "best_effort",
        "go_action": GO_ACTION,
        "speech_codes": list(SPEECH_CODES),
        "exit_codes": {"ok": 0, "usage_error": 1, "found": 2},
    }


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{CONTRACT}: segredos e fala final (stdin -> stdout).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("contract", help="Imprime o contrato em JSON.")
    sub.add_parser("redact", help="Lê texto e imprime com os segredos trocados por [REDACTED:<família>].")
    sub.add_parser("scan-secrets", help="Lista famílias, linhas e confiança dos segredos (sem valores) em JSON.")
    speech = sub.add_parser("check-speech", help="Confere uma fala (ação final da lista fechada; lint de merge).")
    speech.add_argument("--has-pr", action="store_true", help="Há PR aberto: a ação é o GO.")
    speech.add_argument("--blocked", action="store_true", help="Há bloqueio: a ação é a correção, nunca o GO.")
    sub.add_parser("lint-doc", help="Lint de melhor esforço num SKILL.md ou README (merge sugerido).")
    args = parser.parse_args(argv)

    if args.cmd == "contract":
        print(json.dumps(contract(), ensure_ascii=False, indent=2))
        return 0
    text = sys.stdin.read()
    if args.cmd == "redact":
        sys.stdout.write(redact(text))
        return 0
    if args.cmd == "scan-secrets":
        hits = [{"family": h.family, "label": h.label, "line": h.line, "confidence": h.confidence} for h in find_secrets(text)]
        print(json.dumps(hits, ensure_ascii=False))
        return 2 if hits else 0
    if args.cmd == "lint-doc":
        found = [{"synonym": h.synonym, "phrase": redact(h.phrase)} for h in lint_document(redact(text))]
        print(json.dumps(found, ensure_ascii=False))
        return 2 if found else 0
    problems = check_speech(redact(text), has_pr=args.has_pr, blocked=args.blocked)
    print(json.dumps([asdict(p) for p in problems], ensure_ascii=False))
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(_main())
