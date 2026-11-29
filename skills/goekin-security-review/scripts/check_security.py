#!/usr/bin/env python3
"""Revisão de segurança e de LGPD de um recorte: contagem por severidade, achados e plano.

Só lê o recorte e escreve no stdout. Não grava arquivo, não chama git
nem gh, não faz pedido de rede e não usa variável de ambiente para
se autenticar. Nunca imprime o valor de um segredo ou dado pessoal.

A varredura de segredos e a fala saem do contrato gss-guard/2 (com
fallback local): os segredos vêm de find_secrets(); o corpo da fala é um
modelo fixo por situação e a última frase é um texto fixo da lista
fechada de ações (FinalAction), montado por compose_speech. Com segredo
exposto, a última frase é rotate_key; nunca o GO.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gss_guard_loader import FALLBACK_WARNING, get_guard  # noqa: E402  (gss-guard/2, com fallback)

SKILLS_ROOT = Path(__file__).resolve().parents[2]
GUARD, IS_FALLBACK = get_guard(SKILLS_ROOT)
A = GUARD.FinalAction
MAX_CITED = 120
MAX_FINDINGS = 40
# O GO só aparece no texto fixo de review_and_go; nada citado do projeto leva o GO.
GO_WORD = re.compile(r"\bgo\b", re.IGNORECASE)
SAFE_URL = re.compile(r"^https?://[^\s@]+$")
SAFE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9]*-\d+$")

INDICATION = "indicação, não um selo"
LIVE_PHRASE = "não verificado ao vivo"
PATTERN_DISCLAIMER = "A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades."

# Situação da fala -> (ação final da lista fechada, has_pr, blocked).
# has_pr: há pedido de mudança pronto para o GO na fala. Só "waiting" tem.
# Segredo exposto bloqueia: a ação final é rotate_key (nunca o GO). Com uma
# vulnerabilidade crítica, a fala pede o ok para anotar no Backlog, sem citar o
# pedido que espera o GO. O nome do membro é resolvido na hora, em
# GUARD.FinalAction, para valer com o módulo e com o fallback.
FINAL_ACTIONS = {
    "secret": ("ROTATE_KEY", False, True),
    "critical": ("FIX", False, True),
    "waiting": ("REVIEW_AND_GO", True, False),
    "findings": ("ASK_OK_CREATE_BACKLOG_ISSUE", False, False),
    "clean": ("WAIT", False, False),
}


@dataclass(frozen=True)
class Speech:
    final_action: Any  # membro de GUARD.FinalAction, nunca texto
    has_pr: bool
    blocked: bool


def speech_rule(situation: str) -> Speech:
    name, has_pr, blocked = FINAL_ACTIONS[situation]
    return Speech(getattr(A, name), has_pr, blocked)


def redact(text: str) -> str:
    """Redação de segredos pelo contrato gss-guard/2 (ou pelo fallback, que redige mais)."""
    return GUARD.redact(text)


def cite(text: Any) -> str:
    """Texto do projeto (caminho, nome) pronto para sair: uma linha, sem segredo, curto, sem GO nem merge."""
    one_line = " ".join(redact(str(text or "")).split())
    if len(one_line) > MAX_CITED:
        cut = one_line[: MAX_CITED - 1].rstrip()
        tag = cut.rfind("[REDACT")
        if tag != -1 and "]" not in cut[tag:]:
            cut = cut[:tag].rstrip()  # o corte não deixa meia marca de redação (vira valor solto)
        one_line = cut + "…"
    if not re.sub(r"\[REDACTED:[a-z_]+\]", "", one_line).strip(" .,;:…"):
        return ""
    if GUARD.find_merge_suggestions(one_line) or GO_WORD.search(one_line):
        return ""
    if GUARD.has_secret(one_line, skip_placeholders=False):
        return ""
    return re.sub(r"\.\s+", ", ", one_line.rstrip("."))


def cite_path(text: Any) -> str:
    return cite(text) or "um arquivo do recorte"


def safe_id(value: Any) -> str:
    ident = " ".join(str(value or "").split())
    return ident if SAFE_ID.match(ident) and not GO_WORD.search(ident) else ""


def safe_url(value: Any) -> str | None:
    url = str(value or "").strip()
    if not url or not SAFE_URL.match(url) or GUARD.has_secret(url, skip_placeholders=False):
        return None
    if GUARD.find_merge_suggestions(url) or GO_WORD.search(url):
        return None
    return url


SKIP_DIRS = {
    ".git", "node_modules", "vendor", "dist", "build", "out", "coverage", "target", ".venv", "venv",
    "__pycache__", ".tox", ".mypy_cache", ".next", ".cache", ".turbo",
}
SKIP_SUFFIXES = {
    ".lock", ".map", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".ico", ".woff", ".woff2",
}
LOCKFILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock", "go.sum",
    "composer.lock", "Pipfile.lock", "uv.lock", "Gemfile.lock", "bun.lock", "bun.lockb",
}
# Documentação: segredo e dado pessoal contam (é vazamento), padrão de código não
# (um eval( num guia é texto, não código que roda).
DOC_SUFFIXES = {".md", ".mdx", ".markdown", ".rst", ".txt", ".adoc"}
SQL_SUFFIXES = {".sql", ".psql", ".pgsql"}
MAX_FILE_BYTES = 1_000_000

# Severidade -> ordem no plano. Segredo exposto sempre primeiro; depois, a
# vulnerabilidade crítica; depois, o pedido que espera o GO (o mais perto do fim).
EFFORT_RANK = {
    "segredo_exposto": 0,
    "vulnerabilidade_critica": 1,
    "perto_do_fim": 2,
    "alta": 3,
    "media": 4,
    "baixa": 5,
}
SEVERITIES = ("critica", "alta", "media", "baixa")
SEVERITY_LABELS = {
    "critica": ("crítico", "críticos"),
    "alta": ("alto", "altos"),
    "media": ("médio", "médios"),
    "baixa": ("baixo", "baixos"),
}

SECRET_FIX = "Troque a chave primeiro. Depois tire do código e do histórico; só apagar o valor não resolve."

# Padrões estáticos de execução insegura (vulnerabilidade crítica).
# eval: não conta método (model.eval() do PyTorch) nem literal_eval.
UNSAFE_CRITICAL: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("uso de eval", re.compile(r"(?<![\w.$])eval\s*\(")),
    ("leitura insegura com pickle", re.compile(r"\bpickle\.loads?\s*\(")),
    ("comando com shell=True", re.compile(r"\bshell\s*=\s*True\b")),
    ("chamada insegura ao sistema", re.compile(r"\bos\.system\s*\(")),
)
UNSAFE_HIGH: tuple[tuple[str, re.Pattern[str]], ...] = (
    # innerHTML recebendo valor (limpar com "" não conta); dangerouslySetInnerHTML sempre.
    ("HTML inserido sem filtro", re.compile(
        r"""\b(?:inner|outer)HTML\s*\+?=(?!=)(?!\s*(?P<q>['"`])(?P=q))|\bdangerouslySetInnerHTML\b""")),
    ("verificação de certificado desligada", re.compile(r"\bverify\s*=\s*False\b")),
)

CPF_RE = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
CNPJ_RE = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
LABELED_PERSONAL_RE = re.compile(
    r"""(?i)\b(cpf|rg|cnpj|passaporte|cart[aã]o)\s*[:=]\s*['"]?(?=[^\s'"]*\d)[^\s'",;]{5,}"""
)

SQL_VERB = r"(?:SELECT|INSERT|UPDATE|DELETE|DROP|ALTER)\b"
SQL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SQL interpolado em f-string", re.compile(
        rf"""f(['\"])(?:(?:\\\1|(?!\1).){{0,400}}){SQL_VERB}(?:(?:\\\1|(?!\1).){{0,400}})\{{\s*[^}}]+}}""",
        re.IGNORECASE)),
    ("SQL interpolado em template", re.compile(rf"`[^`]{{0,400}}{SQL_VERB}[^`]{{0,400}}\$\{{", re.IGNORECASE)),
    # Concatenação com algo que não é outra literal (duas literais juntas não têm entrada da pessoa).
    ("SQL montado por concatenação", re.compile(
        rf"""(['\"])(?:(?:\\\1|(?!\1).){{0,400}}){SQL_VERB}(?:(?:\\\1|(?!\1).){{0,200}})\1\s*\+\s*(?=[A-Za-z_$(])"""
        rf"""|[\w)\]]\s*\+\s*(['\"])(?:(?:\\\2|(?!\2).){{0,200}}){SQL_VERB}""",
        re.IGNORECASE)),
    ("SQL montado com formatação", re.compile(
        rf"""(['\"])(?:(?:\\\1|(?!\1).){{0,400}}){SQL_VERB}(?:(?:\\\1|(?!\1).){{0,200}})\1\s*"""
        r"""(?:%\s*(?![\s\)])|\.format\s*\()""",
        re.IGNORECASE)),
)

CREATE_TABLE_RE = re.compile(
    r"(?i)CREATE\s+(?:TEMP(?:ORARY)?\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:ONLY\s+)?"
    r'(?P<full>(?P<schema>[\w"]+\.)?(?P<name>[\w"]+))'
)
ENABLE_RLS_RE = re.compile(
    r"(?i)ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?"
    r'(?:[\w"]+\.)?(?P<name>[\w"]+)\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY'
)
TEMP_TABLE_RE = re.compile(r"(?i)CREATE\s+TEMP(?:ORARY)?\s+TABLE\b")
DISABLE_RLS_RE = re.compile(
    r"(?i)ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?"
    r'(?:[\w"]+\.)?(?P<name>[\w"]+)\s+DISABLE\s+ROW\s+LEVEL\s+SECURITY'
)
DROP_TABLE_RE = re.compile(r'(?i)DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:[\w"]+\.)?(?P<name>[\w"]+)')

SERVICE_ROLE_RE = re.compile(r"(?i)service[_-]?role")
CLIENT_DIR_HINTS = {"components", "pages", "screens", "client", "public", "hooks", "ui"}
SERVER_DIR_HINTS = {"api", "server", "backend", "workers"}
CLIENT_SUFFIXES = {".tsx", ".jsx", ".vue", ".svelte"}

# Checagem de autenticação na rota. Um "Bearer" num fetch de saída não conta:
# só o cabeçalho lido do pedido que chegou.
AUTH_RE = re.compile(
    r"(?i)\b(?:"
    r"getServerSession|getSession|requireAuth|requireUser|requireAdmin|"
    r"currentUser|authMiddleware|withAuth|verifyToken|verifyAuth|"
    r"checkAuth|isAuthenticated|clerkAuth|getAuth|"
    r"protect|passport|authenticate|ensureAuth|"
    r"supabase\.auth\.getUser|auth\(\)"
    r")\b"
    r"|\b(?:req|request|ctx|event)\.headers?\b[^\n]{0,40}authorization"
    r"|\bheaders\(\)\.get\(\s*['\"]authorization",
)
MUTATING_EXPORT_RE = re.compile(r"export\s+(?:async\s+)?function\s+(POST|PUT|PATCH|DELETE)\b")
EXPRESS_MUTATING_RE = re.compile(
    r"""\b(?:app|router|r)\.(post|put|patch|delete)\s*\(\s*(['"`])(?P<path>.*?)\2""",
    re.IGNORECASE,
)
PUBLIC_ROUTE_RE = re.compile(r"(?i)/(login|logout|sign-?up|register|webhook|health|ping|public)(?:/|\b|$)")
HTTP_METHOD_BRANCH_RE = re.compile(
    r"""(?:req\.method|request\.method)\s*===?\s*['\"](POST|PUT|PATCH|DELETE)['\"]""",
    re.IGNORECASE,
)

CORS_OBJECT_RE = re.compile(r"cors\s*\(\s*\{(?P<body>[^}]{0,600})\}", re.IGNORECASE | re.DOTALL)
CORS_ORIGIN_STAR_RE = re.compile(r"""(?i)origin\s*:\s*['\"][*]['\"]""")
CORS_CRED_TRUE_RE = re.compile(r"(?i)credentials\s*:\s*true")
CORS_FLASK_RE = re.compile(
    r"""(?i)CORS\s*\([^)]{0,400}origins?\s*=\s*['\"][*]['\"][^)]{0,200}supports_credentials\s*=\s*True"""
    r"""|CORS\s*\([^)]{0,400}supports_credentials\s*=\s*True[^)]{0,200}origins?\s*=\s*['\"][*]['\"]"""
)
# Cabeçalho escrito como objeto (chave: valor) ou como chamada (setHeader("...", "*")).
CORS_ORIGIN_HEADER_RE = re.compile(r"""(?i)Access-Control-Allow-Origin['\"]?\s*[:=,]\s*['\"][*]['\"]""")
CORS_CRED_HEADER_RE = re.compile(r"""(?i)Access-Control-Allow-Credentials['\"]?\s*[:=,]\s*['\"]?true['\"]?""")


def fail(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def rel(root: Path, path: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def iter_files(root: Path, only: set[str] | None) -> list[Path]:
    files: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if only is not None and rel(root, path) not in only:
            continue
        files.append(path)
    return files


def read_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def scannable(path: Path) -> bool:
    name = path.name.lower()
    if name.endswith(".min.js"):
        return False
    return path.suffix.lower() not in SKIP_SUFFIXES and path.name not in LOCKFILES


def is_doc(path: Path) -> bool:
    return path.suffix.lower() in DOC_SUFFIXES


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


class Findings:
    """Todos os achados, um por (tipo, arquivo, linha, título). A contagem usa todos."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.items: list[dict[str, Any]] = []
        self._seen: set[tuple[str, str, int, str]] = set()

    def add(self, *, kind: str, severity: str, title: str, label: str, path: Path, line: int,
            fix: str, effort: str, family: str = "") -> None:
        where = rel(self.root, path)
        # Segredo: um achado por linha (duas famílias na mesma linha são o mesmo vazamento).
        key = (kind, where, line, "" if kind == "secrets" else title)
        if key in self._seen:
            return
        self._seen.add(key)
        evidence = f"{cite_path(where)}, linha {line}"
        if family:
            evidence += f" ({label})"
        self.items.append({
            "kind": kind,
            "severity": severity,
            "title": title,
            "label": label,
            "evidence": evidence,
            "fix": fix,
            "effort": effort,
        })


def scan_secrets(files: list[Path], found: Findings) -> None:
    """Segredos pelas famílias do gss-guard/2 (também em documentação). Nunca o valor."""
    for path in files:
        if not scannable(path):
            continue
        text = read_text(path)
        if not text:
            continue
        for hit in GUARD.find_secrets(text):
            found.add(kind="secrets", severity="critica", title=f"Valor que parece {hit.label}", label=hit.label,
                      path=path, line=hit.line, fix=SECRET_FIX, effort="segredo_exposto", family=hit.family)
        if is_client_file(path):
            for match in SERVICE_ROLE_RE.finditer(text):
                label = "chave service_role em código do cliente"
                found.add(kind="secrets", severity="critica", title=f"Valor que parece {label}", label=label,
                          path=path, line=line_of(text, match.start()), fix=SECRET_FIX,
                          effort="segredo_exposto", family="service_role_client")


def scan_code(files: list[Path], found: Findings, patterns, *, kind: str, severity: str, title_of, fix: str,
              effort: str) -> None:
    """Padrões de código: um achado por linha e padrão. Documentação fica de fora."""
    for path in files:
        if not scannable(path) or is_doc(path):
            continue
        text = read_text(path)
        if not text:
            continue
        for label, pattern in patterns:
            for match in pattern.finditer(text):
                found.add(kind=kind, severity=severity, title=title_of(label), label=label, path=path,
                          line=line_of(text, match.start()), fix=fix, effort=effort)


def _digits(text: str) -> list[int]:
    return [int(c) for c in text if c.isdigit()]


def valid_cpf(text: str) -> bool:
    d = _digits(text)
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for size in (9, 10):
        total = sum(d[i] * (size + 1 - i) for i in range(size))
        if (total * 10 % 11) % 10 != d[size]:
            return False
    return True


def valid_cnpj(text: str) -> bool:
    d = _digits(text)
    if len(d) != 14 or len(set(d)) == 1:
        return False
    for size in (12, 13):
        weights = list(range(size - 7, 1, -1)) + list(range(9, 1, -1))
        total = sum(a * b for a, b in zip(d[:size], weights))
        check = 11 - total % 11
        if (check if check < 10 else 0) != d[size]:
            return False
    return True


def plausible_labeled(text: str) -> bool:
    """Valor rotulado (cpf = ...): dígitos todos iguais, ou CPF e CNPJ inválidos, não contam."""
    value = re.split(r"[:=]", text, maxsplit=1)[-1].strip(" '\"")
    digits = _digits(value)
    if len(set(digits)) <= 1:
        return False
    if CPF_RE.fullmatch(value):
        return valid_cpf(value)
    if CNPJ_RE.fullmatch(value):
        return valid_cnpj(value)
    return True


def scan_personal(files: list[Path], found: Findings) -> None:
    """Dado que parece pessoal (também em documentação). CPF e CNPJ só com dígito verificador válido."""
    fix = "Tire o dado pessoal do recorte e use um exemplo sem valor real."
    for path in files:
        if not scannable(path):
            continue
        text = read_text(path)
        if not text:
            continue
        for label, pattern, ok in (("CPF", CPF_RE, valid_cpf), ("CNPJ", CNPJ_RE, valid_cnpj),
                                   ("dado pessoal rotulado", LABELED_PERSONAL_RE, None)):
            for match in pattern.finditer(text):
                if ok is not None and not ok(match.group(0)):
                    continue
                if ok is None and not plausible_labeled(match.group(0)):
                    continue
                found.add(kind="lgpd", severity="alta", title=f"Dado que parece pessoal ({label})", label=label,
                          path=path, line=line_of(text, match.start()), fix=fix, effort="alta")


def bare_table_name(name: str) -> str:
    return re.sub(r'"', "", name).split(".")[-1].lower()


def is_sql_file(path: Path) -> bool:
    if is_doc(path):
        return False
    lowered = str(path).lower()
    return path.suffix.lower() in SQL_SUFFIXES or "migrat" in lowered


def scan_missing_rls(files: list[Path], found: Findings) -> None:
    """Tabela sem RLS pela ordem das migrations (nome do arquivo, depois a posição no arquivo).

    CREATE TABLE deixa a tabela desprotegida; ENABLE protege; uma migration
    posterior com DISABLE, ou que apaga (DROP) e recria a tabela sem RLS, deixa
    de novo desprotegida. O que fica desprotegido no fim vira achado, na linha
    do CREATE ou do DISABLE que deixou a tabela assim.
    """
    texts = sorted(((path, read_text(path)) for path in files if is_sql_file(path)), key=lambda e: str(e[0]))
    state: dict[str, tuple[Path, str, int, str] | None] = {}
    for path, text in texts:
        if not text:
            continue
        events: list[tuple[int, str, str]] = []
        for match in CREATE_TABLE_RE.finditer(text):
            if not TEMP_TABLE_RE.match(text[match.start(): match.end()]):
                events.append((match.start(), "create", bare_table_name(match.group("name"))))
        for kind, pattern in (("enable", ENABLE_RLS_RE), ("disable", DISABLE_RLS_RE), ("drop", DROP_TABLE_RE)):
            for match in pattern.finditer(text):
                events.append((match.start(), kind, bare_table_name(match.group("name"))))
        for start, kind, name in sorted(events):
            if not name:
                continue
            if kind == "enable" or kind == "drop":
                state[name] = None
            elif kind == "create":
                state[name] = (path, text, start, "tabela criada sem habilitar RLS")
            elif kind == "disable" and name in state:
                state[name] = (path, text, start, "RLS desligado numa migration posterior")
    for name, where in state.items():
        if where is None:
            continue
        path, text, start, label = where
        found.add(kind="rls", severity="critica", title=f"Vulnerabilidade crítica: {label}",
                  label=label, path=path, line=line_of(text, start),
                  fix="Habilite RLS nessa tabela (ALTER TABLE ... ENABLE ROW LEVEL SECURITY) e defina as políticas.",
                  effort="vulnerabilidade_critica")


def is_client_file(path: Path) -> bool:
    parts = {part.lower() for part in path.parts}
    suffix = path.suffix.lower()
    if parts & SERVER_DIR_HINTS:
        return False
    if suffix in CLIENT_SUFFIXES:
        return True
    return suffix in {".ts", ".js", ".mjs"} and bool(parts & CLIENT_DIR_HINTS)


def next_export_or_end(text: str, start: int) -> int:
    nxt = re.search(r"\nexport\s+", text[start + 1:])
    return start + 1 + nxt.start() if nxt else len(text)


UNAUTH_TITLE = "Vulnerabilidade crítica: rota que altera dados sem checagem de autenticação"
UNAUTH_LABEL = "rota que altera dados sem checagem de autenticação"
UNAUTH_FIX = "Exija autenticação nessa rota antes de alterar qualquer dado."


def scan_unauth_routes(files: list[Path], found: Findings) -> None:
    for path in files:
        if not scannable(path) or is_doc(path):
            continue
        text = read_text(path)
        if not text:
            continue
        rel_path = rel(found.root, path)
        parts_l = {part.lower() for part in path.parts}
        route_file = "api" in parts_l or path.name.lower() in {"route.ts", "route.js", "route.tsx", "route.jsx"}
        if not (route_file or EXPRESS_MUTATING_RE.search(text)):
            continue
        public_file = bool(PUBLIC_ROUTE_RE.search("/" + rel_path))
        hits: list[int] = []
        for match in MUTATING_EXPORT_RE.finditer(text):
            body = text[match.start(): next_export_or_end(text, match.start())]
            if not public_file and not AUTH_RE.search(body):
                hits.append(match.start())
        for match in EXPRESS_MUTATING_RE.finditer(text):
            if PUBLIC_ROUTE_RE.search(match.group("path") or "") or public_file:
                continue
            if not AUTH_RE.search(text[match.start(): match.start() + 800]):
                hits.append(match.start())
        if route_file and not MUTATING_EXPORT_RE.search(text) and not EXPRESS_MUTATING_RE.search(text):
            if not public_file and not AUTH_RE.search(text):
                hits.extend(m.start() for m in HTTP_METHOD_BRANCH_RE.finditer(text))
        for start in hits:
            found.add(kind="unauth_route", severity="critica", title=UNAUTH_TITLE, label=UNAUTH_LABEL, path=path,
                      line=line_of(text, start), fix=UNAUTH_FIX, effort="vulnerabilidade_critica")


def scan_cors(files: list[Path], found: Findings) -> None:
    for path in files:
        if not scannable(path) or is_doc(path):
            continue
        text = read_text(path)
        if not text:
            continue
        hits: list[int] = []
        for match in CORS_OBJECT_RE.finditer(text):
            body = match.group("body")
            if CORS_ORIGIN_STAR_RE.search(body) and CORS_CRED_TRUE_RE.search(body):
                hits.append(match.start())
        hits.extend(m.start() for m in CORS_FLASK_RE.finditer(text))
        creds = [m.start() for m in CORS_CRED_HEADER_RE.finditer(text)]
        for origin in CORS_ORIGIN_HEADER_RE.finditer(text):
            if any(abs(line_of(text, origin.start()) - line_of(text, c)) <= 20 for c in creds):
                hits.append(origin.start())
        for start in hits:
            found.add(kind="cors", severity="critica", title='Vulnerabilidade crítica: CORS com "*" junto com credenciais',
                      label='CORS com "*" junto com credenciais', path=path, line=line_of(text, start),
                      fix='Não use origem "*" junto com credenciais. Restrinja a origem ou desligue as credenciais.',
                      effort="vulnerabilidade_critica")


def severity_counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    counts = {key: 0 for key in SEVERITIES}
    for finding in findings:
        if finding["severity"] in counts:
            counts[finding["severity"]] += 1
    return counts


def severity_count_phrase(findings: list[dict[str, Any]]) -> str:
    counts = severity_counts(findings)
    parts = []
    for key in SEVERITIES:
        singular, plural = SEVERITY_LABELS[key]
        parts.append(f"{counts[key]} {singular if counts[key] == 1 else plural}")
    return ", ".join(parts)


def truncation_note(total: int, shown: int) -> str:
    """Quando o limite corta a lista, a fala e o relatório dizem quantos são no total."""
    if total <= shown:
        return ""
    return f"a lista mostra {shown} de {total} achados; a contagem inclui todos"


def no_finding_item(item_id: str, title: str, what: str) -> dict[str, Any]:
    return {
        "id": item_id,
        "status": "sem achado",
        "title": title,
        "why": f"Não achei {what} neste recorte, na busca por padrões ({INDICATION}).",
        "how": "",
    }


def item_from_findings(item_id: str, title: str, findings: list[dict[str, Any]], kinds: tuple[str, ...],
                       what: str) -> dict[str, Any]:
    hits = [f for f in findings if f["kind"] in kinds]
    if not hits:
        return no_finding_item(item_id, title, what)
    first = hits[0]
    extra = f" e mais {len(hits) - 1}" if len(hits) > 1 else ""
    return {
        "id": item_id,
        "status": "falta",
        "title": title,
        "why": f"{first['title']} em {first['evidence']}{extra}; o relatório não mostra o valor.",
        "how": first["fix"],
    }


def live_item(item_id: str, title: str, why: str, how: str) -> dict[str, Any]:
    # Nunca "ok": no máximo "parcial", e sempre "não verificado ao vivo".
    return {"id": item_id, "status": "parcial", "title": title, "why": f"{why} {title}: {LIVE_PHRASE}.", "how": how}


def waiting_entries(signals: dict[str, Any]) -> list[dict[str, Any]]:
    pending = signals.get("waiting_authorization") or []
    if not isinstance(pending, list):
        return []
    return [{"id": safe_id(raw.get("id")), "url": safe_url(raw.get("url"))} for raw in pending if isinstance(raw, dict)]


def build_plan(shown: list[dict[str, Any]], signals: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for finding in shown:
        candidates.append({
            "id": finding["id"],
            "kind": finding["kind"],
            "severity": finding["severity"],
            "title": finding["title"],
            "why": f"{finding['title']} em {finding['evidence']}",
            "how": finding["fix"],
            "evidence": finding["evidence"],
            "effort": finding["effort"],
            "waiting": None,
        })
    for index, waiting in enumerate(waiting_entries(signals), start=1):
        label = f" ({waiting['id']})" if waiting["id"] else ""
        candidates.append({
            "id": waiting["id"] or f"pedido-{index}",
            "kind": "authorization",
            "severity": "",
            "title": f"Pedido esperando autorização{label}",
            "why": "Há um pedido de mudança já pronto, esperando a autorização da pessoa.",
            "how": GUARD.final_action_text(A.REVIEW_AND_GO),
            "evidence": waiting["url"] or "",
            "effort": "perto_do_fim",
            "waiting": waiting,
        })
    candidates.sort(key=lambda e: EFFORT_RANK.get(e["effort"], 9))  # estável: mantém a ordem de cada grupo
    for index, entry in enumerate(candidates, start=1):
        entry["priority"] = index
    return candidates


def situation_of(findings: list[dict[str, Any]], plan: list[dict[str, Any]]) -> str:
    """Segredo exposto; depois, vulnerabilidade crítica; depois, o pedido que espera o GO."""
    if any(f["kind"] == "secrets" for f in findings):
        return "secret"
    if any(f["severity"] == "critica" for f in findings):
        return "critical"
    if any(e.get("waiting") for e in plan):
        return "waiting"
    if findings:
        return "findings"
    return "clean"


def body_of(result: dict[str, Any]) -> list[str]:
    """O corpo da fala: um modelo fixo por situação. Sem a frase final."""
    situation = result["situation"]
    note = truncation_note(result["total"], result["shown"])
    counts = result["counts_text"] + (f" ({note})" if note else "")
    parts = [
        f"Este parecer é uma {INDICATION}: {counts}.",
        f"{PATTERN_DISCLAIMER[:-1]}; dependências e serviços: {LIVE_PHRASE}.",
    ]
    findings = result["findings"]
    if situation == "secret":
        first = next(f for f in findings if f["kind"] == "secrets")
        parts.append(f"Há um valor que parece segredo em {first['evidence']}; o relatório não mostra esse valor.")
        parts.append("Depois de trocar a chave, tire o valor do código e do histórico; só apagar não resolve.")
    elif situation == "critical":
        first = next(f for f in findings if f["severity"] == "critica")
        parts.append(f"Há uma vulnerabilidade crítica ({first['label']}) em {first['evidence']}, com correção sugerida.")
    elif situation == "waiting":
        waiting = next(e for e in result["plan"] if e.get("waiting"))["waiting"]
        label = f" ({waiting['id']})" if waiting["id"] else ""
        parts.append(f"Há um pedido de mudança pronto{label}, esperando a sua autorização.")
        if waiting["url"]:
            parts.append(f"Link: `{waiting['url']}`.")
    elif situation == "findings":
        total = result["total"]
        each = "com" if total == 1 else "cada um com"
        parts.append(f"Há {total} {'achado' if total == 1 else 'achados'} neste recorte, {each} severidade, evidência e correção.")
    else:
        parts.append("Neste recorte, no que deu para ler, não achei segredo exposto nem outro achado.")
    return [" ".join(parts)]


def format_text(result: dict[str, Any]) -> str:
    """A fala pronta: corpo + o texto fixo da ação final (compose_speech do contrato)."""
    rule = speech_rule(result["situation"])
    return GUARD.compose_speech(body_of(result), rule.final_action, has_pr=rule.has_pr, blocked=rule.blocked)


def diagnose(root: Path, signals: dict[str, Any]) -> dict[str, Any]:
    only: set[str] | None = None
    raw_files = signals.get("files")
    if isinstance(raw_files, list) and raw_files:
        only = {str(name) for name in raw_files}
    files = iter_files(root, only)
    found = Findings(root)
    scan_secrets(files, found)
    scan_code(files, found, UNSAFE_CRITICAL, kind="unsafe", severity="critica",
              title_of=lambda label: f"Vulnerabilidade crítica: {label}",
              fix="Tire esse uso inseguro e cubra o caminho com um teste.", effort="vulnerabilidade_critica")
    scan_code(files, found, SQL_PATTERNS, kind="sql", severity="critica",
              title_of=lambda label: f"Vulnerabilidade crítica: {label}",
              fix="Use consulta parametrizada, sem montar o SQL com a entrada da pessoa.",
              effort="vulnerabilidade_critica")
    scan_missing_rls(files, found)
    scan_unauth_routes(files, found)
    scan_cors(files, found)
    scan_code(files, found, UNSAFE_HIGH, kind="unsafe", severity="alta",
              title_of=lambda label: f"Achado de segurança: {label}",
              fix="Troque por uma alternativa segura e confira o recorte de novo.", effort="alta")
    scan_personal(files, found)

    findings = sorted(found.items, key=lambda f: EFFORT_RANK.get(f["effort"], 9))
    for index, finding in enumerate(findings, start=1):
        finding["id"] = f"{finding['kind']}-{index}"
    shown = findings[:MAX_FINDINGS]
    items = [
        item_from_findings("secrets", "Segredos", findings, ("secrets",), "valor que pareça segredo"),
        item_from_findings("unsafe", "Código inseguro", findings, ("unsafe", "sql", "rls", "unauth_route", "cors"),
                           "padrão de código inseguro"),
        item_from_findings("lgpd", "Dados pessoais", findings, ("lgpd",), "dado que pareça pessoal"),
        live_item("dependencies", "Dependências", "Não varri avisos de dependências neste recorte.",
                  "Se quiser uma verificação ao vivo, peça isso à parte, com o recorte combinado e sem chave real."),
        live_item("services", "Serviços", "Não falei com nenhum serviço nem com produção neste recorte.",
                  "Se quiser uma verificação ao vivo, peça isso à parte, só com leitura e sem chave real."),
    ]
    plan = build_plan(shown, signals)
    result = {
        "indication": INDICATION,
        "counts": severity_counts(findings),
        "counts_text": severity_count_phrase(findings),
        "total": len(findings),
        "shown": len(shown),
        "truncated": len(findings) > len(shown),
        "items": items,
        "findings": shown,
        "plan": plan,
    }
    result["situation"] = situation_of(findings, plan)
    return result


def report_of(result: dict[str, Any]) -> str:
    """A contagem, o checklist, os achados e o plano, fora da fala (também passam pela guarda)."""
    lines = [f"Parecer ({INDICATION}): {result['counts_text']}.", PATTERN_DISCLAIMER]
    note = truncation_note(result["total"], result["shown"])
    if note:
        lines.append(f"Atenção: {note}.")
    for item in result["items"]:
        lines.append(f"- {item['title']}: {item['status']}. {item['why']}")
    if result["findings"]:
        lines.append("Achados:")
        for finding in result["findings"]:
            lines.append(f"- {finding['severity']}: {finding['title']} em {finding['evidence']}. {finding['fix']}")
    if result["plan"]:
        lines.append("Plano (segredo exposto primeiro; depois, vulnerabilidade crítica; depois, o mais perto do fim):")
        for entry in result["plan"]:
            # Sem ": " depois do título: "token: Troque" pareceria uma atribuição de segredo.
            lines.append(f"- {entry['priority']}. {entry['title']}. {entry['how']}")
    return "\n".join(lines)


def load_signals(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    if not path.is_file():
        fail("Não encontrei o arquivo de sinais. Passe um JSON válido ou omita --signals.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        fail("O arquivo de sinais está inválido. Passe um JSON válido.")
    if not isinstance(data, dict):
        fail("O arquivo de sinais está inválido: precisa ser um objeto JSON.")
    return data


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Revisão de segurança e de LGPD de um recorte: parecer e plano.")
    parser.add_argument("--project-dir", type=Path, required=True, help="recorte do projeto (só leitura)")
    parser.add_argument("--signals", type=Path, default=None,
                        help="JSON temporário fora do projeto, com sinais só de leitura")
    parser.add_argument("--json", action="store_true", dest="as_json", help="imprime o parecer em JSON")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.project_dir
    if not root.exists() or not root.is_dir():
        fail("Não encontrei a pasta do projeto. Passe um diretório existente em --project-dir.")
    result = diagnose(root.resolve(), load_signals(args.signals))
    if IS_FALLBACK:
        print(FALLBACK_WARNING, file=sys.stderr)
    rule = speech_rule(result["situation"])
    try:
        text = format_text(result)
    except (TypeError, ValueError) as exc:
        code = getattr(exc, "code", type(exc).__name__)
        fail(f"O parecer quebrou a guarda ({code}) e não foi impresso.")
    problems = GUARD.check_speech(text, has_pr=rule.has_pr, blocked=rule.blocked)
    if problems or GUARD.has_secret(text, skip_placeholders=False):
        codes = ", ".join(sorted({p.code for p in problems})) or "segredo"
        fail(f"O parecer quebrou a guarda ({codes}) e não foi impresso.")
    report = report_of(result)
    # O relatório fora da fala também passa pela guarda: nada de sugerir merge nem vazar segredo.
    if GUARD.find_merge_suggestions(report) or GUARD.has_secret(report, skip_placeholders=False):
        fail("O relatório quebrou a guarda e não foi impresso.")
    if args.as_json:
        print(json.dumps({
            "indication": result["indication"],
            "counts": result["counts"],
            "counts_text": result["counts_text"],
            "total": result["total"],
            "shown": result["shown"],
            "truncated": result["truncated"],
            "items": result["items"],
            "findings": result["findings"],
            "plan": result["plan"],
            "situation": result["situation"],
            "final_action_id": rule.final_action.value,
            "final_action": GUARD.final_action_text(rule.final_action),
            "text": text,
        }, ensure_ascii=False))
    else:
        print(report)
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
