"""Carregador de referência do contrato gss-guard/2, com fallback local.

Cada skill consumidora copia este arquivo para ``scripts/gss_guard_loader.py``
(é o único trecho copiado; o ``gss_guard.py`` nunca é copiado). Uso:

    from gss_guard_loader import get_guard
    guard, is_fallback = get_guard(Path(__file__).resolve().parents[2])

Regras (testadas em goekin-guardrails/tests/test_loader.py):

- ``load_gss_guard`` nunca derruba a skill: qualquer erro ao importar cai no
  fallback (``try/except Exception``).
- Recusa contrato antigo ou estranho pelo nome, pela versão
  (``MIN_CONTRACT_VERSION``), pela lista mínima de famílias
  (``REQUIRED_FAMILY_IDS``), pela lista fechada de ações (tem de ser igual a
  ``REQUIRED_FINAL_ACTIONS``, nem mais nem menos) e pela API mínima.
- O fallback redige **pelo menos** tudo o que o módulo real redige (mesmas 17
  famílias e uma rede genérica a mais), usa a mesma lista fechada de ações com
  os mesmos textos e trata toda forma de merge como sugestão, sem exceção por
  negação. O teste de equivalência prova isso num corpus compartilhado.
"""

from __future__ import annotations

import enum
import importlib.util
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType, ModuleType, SimpleNamespace

EXPECTED_CONTRACT_NAME = "gss-guard"
MIN_CONTRACT_VERSION = 2
REQUIRED_FAMILY_IDS = (
    "private_key", "jwt", "slack_token", "openai_project_key", "openai_key", "github_pat",
    "github_token", "stripe_secret_key", "stripe_restricted_key", "webhook_secret", "goekin_key",
    "supabase_secret", "aws_access_key", "bearer_token", "url_password", "public_env_secret",
    "password_assignment",
)
REQUIRED_FINAL_ACTIONS = (
    "review_and_go", "fix", "ask_ok_move_to_todo", "ask_ok_create_backlog_issue", "rotate_key", "wait",
)
REQUIRED_API = (
    "CONTRACT", "CONTRACT_NAME", "CONTRACT_VERSION", "FAMILY_IDS", "FinalAction", "FINAL_ACTION_TEMPLATES",
    "find_secrets", "has_secret", "redact", "compose_speech", "final_action_text", "final_action_of",
    "allowed_final_actions", "check_speech", "find_merge_suggestions", "lint_document", "SpeechError",
)
FALLBACK_WARNING = "gss-guard/2 não encontrado ou incompatível; usando fallback local"


def contract_problem(module: object) -> str | None:
    """Por que o módulo não serve (texto curto), ou None se serve."""
    missing = [name for name in REQUIRED_API if not hasattr(module, name)]
    if missing:
        return "API incompleta: " + ", ".join(missing)
    if getattr(module, "CONTRACT_NAME", None) != EXPECTED_CONTRACT_NAME:
        return "nome de contrato diferente"
    version = getattr(module, "CONTRACT_VERSION", 0)
    if not isinstance(version, int) or version < MIN_CONTRACT_VERSION:
        return f"versão antiga do contrato: {version!r}"
    if getattr(module, "CONTRACT", None) != f"{EXPECTED_CONTRACT_NAME}/{version}":
        return "CONTRACT não confere com nome e versão"
    absent = [fid for fid in REQUIRED_FAMILY_IDS if fid not in tuple(module.FAMILY_IDS)]
    if absent:
        return "faltam famílias: " + ", ".join(absent)
    actions = tuple(action.value for action in module.FinalAction)
    if sorted(actions) != sorted(REQUIRED_FINAL_ACTIONS) or set(module.FINAL_ACTION_TEMPLATES) != set(module.FinalAction):
        return "a lista de ações finais não é a lista fechada do contrato"
    return None


def _load_from(path: Path) -> ModuleType | None:
    name = "_gss_guard_contract"  # nome próprio: não pisa num "gss_guard" já importado
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(name)
    sys.modules[name] = module  # dataclasses precisam do módulo registrado
    try:
        spec.loader.exec_module(module)
    except BaseException:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
        raise
    return module


def load_gss_guard(skills_root: Path) -> ModuleType | None:
    """O módulo gss-guard/2 da goekin-guardrails, ou None (aí vale o fallback). Nunca levanta."""
    try:
        path = Path(skills_root) / "goekin-guardrails" / "scripts" / "gss_guard.py"
        if not path.is_file():
            return None
        module = _load_from(path)
        if module is None or contract_problem(module) is not None:
            return None
        return module
    except Exception:  # erro de importação, sintaxe, atributo: cai no fallback
        return None


# ---------------------------------------------------------------------------
# Fallback local: mais restritivo, nunca menos.
# ---------------------------------------------------------------------------

_REDACTION = "[REDACTED:{family}]"
_FAMILIES = (
    ("private_key", "chave privada", r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)?"),
    ("jwt", "token JWT", r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}"),
    ("slack_token", "token do Slack", r"\bxox[a-z]-[A-Za-z0-9-]{8,}"),
    ("openai_project_key", "chave de projeto da OpenAI", r"\bsk-proj-[A-Za-z0-9_-]{16,}"),
    ("openai_key", "chave da OpenAI", r"\bsk-[A-Za-z0-9_-]{16,}"),
    ("github_pat", "token pessoal do GitHub", r"\bgithub_pat_[A-Za-z0-9_]{16,}"),
    ("github_token", "token do GitHub", r"\bgh[a-z]_[A-Za-z0-9]{16,}"),
    ("stripe_secret_key", "chave secreta da Stripe", r"\bsk_[a-z]+_[A-Za-z0-9]{12,}"),
    ("stripe_restricted_key", "chave restrita da Stripe", r"\brk_[a-z]+_[A-Za-z0-9]{12,}"),
    ("webhook_secret", "segredo de webhook", r"\bwhsec_[A-Za-z0-9]{12,}"),
    ("goekin_key", "chave do GoEkin", r"\bgk_[A-Za-z0-9]{12,}"),
    ("supabase_secret", "segredo do Supabase", r"\bsb_secret_[A-Za-z0-9_-]{12,}"),
    ("aws_access_key", "chave da AWS", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("bearer_token", "token de acesso (Bearer)", r"(?i)\bbearer\s+(?P<v>[A-Za-z0-9._~+/=-]{8,})"),
    ("url_password", "senha dentro de um endereço", r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s:/@'\"]*:(?P<v>[^\s'\"]+)@[^\s@'\"/:?#]+"),
    (
        "public_env_secret",
        "chave secreta numa variável pública",
        r"\b(?:[A-Z0-9]+_)*(?:PUBLIC|VITE|REACT_APP|GATSBY)_[A-Z0-9_]*(?:SECRET|PRIVATE|SERVICE_ROLE|PASSWORD|TOKEN)[A-Z0-9_]*\b"
        r"(?:\s*[:=]\s*['\"]?(?P<v>[^\s'\"#]+))?",
    ),
    (
        "password_assignment",
        "valor de senha ou token",
        r"(?i)\b(?:[A-Za-z0-9]+_)*(?:api[_-]?key|secret|private[_-]?key|service[_-]?role|access[_-]?key|key|token|password|passwd|pwd|senha)"
        r"(?:[_-]?key)?\b\s*[:=]\s*(?:['\"](?P<v>[^'\"\s]{4,})['\"]|(?P<v2>[^\s'\"#,;]{4,}))",
    ),
    # Rede genérica: qualquer sequência longa com letra e dígito.
    ("generic_token", "valor com cara de chave", r"\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{24,}\b"),
)
_FAMILY_RES = tuple((fid, label, re.compile(rx)) for fid, label, rx in _FAMILIES)


@dataclass(frozen=True)
class _Hit:
    family: str
    label: str
    line: int
    start: int
    end: int
    confidence: str = "high"


def _span(match: re.Match[str]) -> tuple[int, int]:
    for group in ("v", "v2"):
        if group in match.re.groupindex and match.group(group):
            return match.span(group)
    return match.span(0)


def _find_secrets(text: str, *, skip_placeholders: bool = True) -> list[_Hit]:
    # O fallback não pula placeholder nenhum: na dúvida, acusa.
    hits: list[_Hit] = []
    taken: list[tuple[int, int]] = []
    for fid, label, pattern in _FAMILY_RES:
        for match in pattern.finditer(text):
            start, end = _span(match)
            if start == end or text.startswith("[REDACTED:", start):
                continue
            if any(start < t_end and t_start < end for t_start, t_end in taken):
                continue
            taken.append((start, end))
            hits.append(_Hit(fid, label, text.count("\n", 0, start) + 1, start, end))
    hits.sort(key=lambda hit: hit.start)
    return hits


def _redact(text: str) -> str:
    out = text
    for hit in sorted(_find_secrets(text), key=lambda h: h.start, reverse=True):
        out = out[: hit.start] + _REDACTION.format(family=hit.family) + out[hit.end :]
    return out


class FinalAction(str, enum.Enum):
    REVIEW_AND_GO = "review_and_go"
    FIX = "fix"
    ASK_OK_MOVE_TO_TODO = "ask_ok_move_to_todo"
    ASK_OK_CREATE_BACKLOG_ISSUE = "ask_ok_create_backlog_issue"
    ROTATE_KEY = "rotate_key"
    WAIT = "wait"


FINAL_ACTION_TEMPLATES = MappingProxyType(
    {
        FinalAction.REVIEW_AND_GO: "Revise e dê o GO, se estiver de acordo.",
        FinalAction.FIX: "Peça para corrigir o que foi apontado e repetir a verificação.",
        FinalAction.ASK_OK_MOVE_TO_TODO: "Me dê o ok para mover a issue para Todo, se concordar.",
        FinalAction.ASK_OK_CREATE_BACKLOG_ISSUE: "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.",
        FinalAction.ROTATE_KEY: "Peça para trocar a chave exposta e repetir a verificação.",
        FinalAction.WAIT: "Espere o que está pendente acontecer e repita a verificação depois.",
    }
)
_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY})
_GO_RE = re.compile(r"(?i)\brevise\s+e\s+d[êe]\s+o\s+GO\b")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_INLINE_CODE = re.compile(r"`[^`\n]*`")
# Sem exceção por negação: qualquer forma conta (mais restritivo que o módulo).
_MERGE_RE = re.compile(
    r"\bmerg|\bmescl|\bintegr\w*\s+(?:[\w-]+\s+){0,3}?(?:mudan|altera|corre|branch|ramo|pr\b|pull|proposta|c[óo]digo|feature|vers|main|master|trunk|produ|base|projeto)"
    r"|\bjunt\w*\s+(?:[\w-]+\s+){0,3}?(?:mudan|altera|corre|branch|ramo|pr\b|pull|proposta|c[óo]digo|feature|vers|main|master|trunk|produ|base|projeto)"
    r"|\bentr\w*\s+(?:\w+\s+)?(?:no|na|em)\s+(?:projeto|main|master|trunk|ramo|branch|base|produ)"
    r"|\b(?:autoriz|liber|permit)\w*\s+(?:\w+\s+){0,2}?entrada|\bsub\w*\s+(?:[\w-]+\s+){0,4}?(?:main|master|trunk|produ|ramo\s+principal|branch\s+principal|base)\b"
    r"|\b(?:colo[cq]|bot)\w*\s+(?:\w+\s+){0,3}?(?:na|no|em)\s+(?:main|master|trunk|produ|ar\b|base|ramo|branch)"
    r"|\baprov\w*\s+(?:\w+\s+){0,3}?e\s+publi|\bpubli\w*\s+(?:[\w-]+\s+){0,3}?(?:mudan|altera|corre|branch|ramo|pr\b|pull|proposta|c[óo]digo|feature|vers|em\s+produ)"
    r"|\bdeploy|\bland(?:s|ed|ing)?\b|\bship|\bsquash|\brebase|\bintegrat|\bpush\w*\s+(?:\w+\s+){0,3}?(?:to|into|na|no|para\s+a|pra)\s+(?:main|master|trunk|produ|base|ramo|branch)"
    r"|\bapprov\w*\s+(?:\w+\s+){0,3}?and\s+(?:publish|release|ship|deploy)|\b(?:aceit|accept)\w*\s+(?:o\s+|a\s+|the\s+)?(?:pr\b|pull|proposta)"
    r"|\breleas|\blan[çc]\w*\s+(?:[\w-]+\s+){0,3}?(?:mudan|altera|corre|branch|ramo|pr\b|pull|proposta|c[óo]digo|feature|vers|release)"
    r"|\b(?:fech|close)\w*\s+(?:o\s+|a\s+|the\s+)?(?:pr\b|pull|proposta)"
    r"|\b(?:lev|mand|mov|envi)\w*\s+(?:\w+\s+){0,3}?(?:para\s+a|para\s+o|pra|pra\s+a|à|ao|na|no)\s+(?:main|master|trunk|produ|base|ramo\s+principal|branch\s+principal)"
    r"|\bincorpor|\b(?:ok|aval|sinal\s+verde)\s+(?:\w+\s+){0,2}?para\s+(?:entrar|subir|seguir)"
    r"|\bliber\w*\s+(?:\w+\s+){0,3}?(?:para|pra|em)\s+(?:a\s+)?(?:produ|main)",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    return re.sub(r"[\u00ad\u200b-\u200f\u2060\ufeff]", "", unicodedata.normalize("NFKC", text))


def _split(text: str) -> list[str]:
    return [p.strip() for p in _SENTENCE_SPLIT.split(text) if p and p.strip()]


def _find_merge(text: str) -> list[SimpleNamespace]:
    return [
        SimpleNamespace(synonym="fallback", phrase=m.group(0), sentence=i)
        for i, sentence in enumerate(_split(_normalize(text)))
        for m in _MERGE_RE.finditer(sentence)
    ]


def _lint_document(text: str) -> list[SimpleNamespace]:
    # Mesmos trechos pulados que o módulo (código, aspas, "Não faça", gss-lint:off),
    # senão não daria para documentar a proibição; o resto conta sem exceção por negação.
    text = re.sub(r"<!--\s*gss-lint:off\s*-->.*?(?:<!--\s*gss-lint:on\s*-->|\Z)", "\n", text, flags=re.DOTALL)
    text = re.sub(r"```.*?```", "\n", text, flags=re.DOTALL)
    kept, skipping = [], False
    for line in text.splitlines():
        heading = re.match(r"^#{1,6}\s+(.*)$", line)
        if heading:
            skipping = heading.group(1).strip().lower().startswith(("não faça", "nao faça", "nao faca"))
            continue
        if not (skipping and re.match(r"^\s*(?:[-*+]|\d+[.)])\s", line)):
            kept.append(line)
    prose = _INLINE_CODE.sub(" ", "\n".join(kept))
    prose = re.sub(r"\"[^\"\n]*\"|“[^”\n]*”", " ", prose)
    return _find_merge(prose)


class _SpeechError(ValueError):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _allowed(*, has_pr: bool, blocked: bool) -> frozenset:
    if blocked:
        return _BLOCKED
    if has_pr:
        return frozenset({FinalAction.REVIEW_AND_GO})
    return frozenset(FinalAction) - {FinalAction.REVIEW_AND_GO}


def _final_action_text(action: FinalAction) -> str:
    if not isinstance(action, FinalAction):
        raise TypeError("a ação final precisa ser um membro de FinalAction, nunca texto livre")
    return FINAL_ACTION_TEMPLATES[action]


def _final_action_of(text: str) -> FinalAction | None:
    sentences = _split(text)
    if not sentences:
        return None
    last = " ".join(_normalize(sentences[-1]).split())
    return next((a for a, t in FINAL_ACTION_TEMPLATES.items() if t == last), None)


def _compose_speech(body, action: FinalAction, *, has_pr: bool, blocked: bool) -> str:
    template = _final_action_text(action)
    if action not in _allowed(has_pr=has_pr, blocked=blocked):
        raise _SpeechError("go_while_blocked" if blocked else "action_not_allowed", action.value)
    joined = "\n".join(_redact(str(line)) for line in body)
    if _GO_RE.search(_normalize(joined)):
        raise _SpeechError("go_while_blocked" if blocked else "action_not_allowed", "GO fora do texto fixo")
    if _find_merge(_INLINE_CODE.sub(" ", joined)):
        raise _SpeechError("merge_suggestion", "fallback")
    return (joined + "\n\n" if joined.strip() else "") + template


def _check_speech(text: str, *, has_pr: bool, blocked: bool = False) -> list[SimpleNamespace]:
    problems = [SimpleNamespace(code="merge_suggestion", detail="fallback") for _ in _find_merge(_INLINE_CODE.sub(" ", text))]
    action = _final_action_of(text)
    if action is None:
        problems.append(SimpleNamespace(code="unknown_final_action", detail="fallback"))
    if blocked and _GO_RE.search(_normalize(text)):
        problems.append(SimpleNamespace(code="go_while_blocked", detail="fallback"))
    elif has_pr and not blocked and action is not FinalAction.REVIEW_AND_GO:
        problems.append(SimpleNamespace(code="missing_go_action", detail="fallback"))
    elif action is not None and action not in _allowed(has_pr=has_pr, blocked=blocked):
        problems.append(SimpleNamespace(code="action_not_allowed", detail="fallback"))
    return problems


FALLBACK = SimpleNamespace(
    CONTRACT="gss-guard/2 (fallback)",
    CONTRACT_NAME=EXPECTED_CONTRACT_NAME,
    CONTRACT_VERSION=MIN_CONTRACT_VERSION,
    IS_FALLBACK=True,
    REDACTION_FORMAT=_REDACTION,
    FAMILY_IDS=tuple(fid for fid, _l, _r in _FAMILIES),
    FinalAction=FinalAction,
    FINAL_ACTION_TEMPLATES=FINAL_ACTION_TEMPLATES,
    SpeechError=_SpeechError,
    find_secrets=_find_secrets,
    has_secret=lambda text, *, skip_placeholders=True: bool(_find_secrets(text)),
    redact=_redact,
    compose_speech=_compose_speech,
    final_action_text=_final_action_text,
    final_action_of=_final_action_of,
    allowed_final_actions=_allowed,
    check_speech=_check_speech,
    find_merge_suggestions=_find_merge,
    lint_document=_lint_document,
    split_sentences=_split,
)


def get_guard(skills_root: Path) -> tuple[object, bool]:
    """(módulo real ou FALLBACK, True se for o fallback)."""
    module = load_gss_guard(skills_root)
    if module is None:
        return FALLBACK, True
    return module, False
