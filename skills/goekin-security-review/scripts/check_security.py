#!/usr/bin/env python3
"""Revisão de segurança e de LGPD de um recorte.

Só lê o recorte e escreve no stdout. Não grava arquivo, não chama git
nem gh, não faz pedido de rede e não usa variável de ambiente para
se autenticar. Nunca imprime o valor de um segredo ou dado pessoal.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "out",
    "coverage",
    "target",
    ".venv",
    "venv",
    "__pycache__",
    ".tox",
    ".mypy_cache",
    ".next",
    ".cache",
    ".turbo",
}

SKIP_SUFFIXES = {
    ".lock",
    ".map",
    ".min.js",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".pdf",
    ".ico",
    ".woff",
    ".woff2",
}

LOCKFILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Cargo.lock",
    "go.sum",
    "composer.lock",
    "Pipfile.lock",
    "uv.lock",
    "Gemfile.lock",
    "bun.lock",
    "bun.lockb",
}

# Fallback do contrato da goekin-guardrails (não copie o script dela).
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("chave privada", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("token do GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("chave da AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("token do Slack", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("chave Stripe ao vivo", re.compile(r"\bsk_live_[A-Za-z0-9]{16,}\b")),
    ("chave Stripe de teste", re.compile(r"\bsk_test_[A-Za-z0-9]{16,}\b")),
    ("chave do GoEkin", re.compile(r"\bgk_[A-Za-z0-9]{16,}\b")),
    ("segredo de webhook", re.compile(r"\bwhsec_[A-Za-z0-9]{16,}\b")),
    ("segredo do Supabase", re.compile(r"\bsb_secret_[A-Za-z0-9]{16,}\b")),
    (
        "valor de senha ou token",
        re.compile(
            r"(?i)(?:api[_-]?key|secret|token|password|passwd|senha|access[_-]?key)"
            r"\s*[:=]\s*(?:['\"][^'\"\s]{12,}['\"]|[^\s'\"#]{12,})"
        ),
    ),
)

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
)

# Padrões estáticos que esta skill trata como vulnerabilidade crítica.
UNSAFE_CRITICAL: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("uso de eval", re.compile(r"\beval\s*\(")),
    ("leitura insegura com pickle", re.compile(r"\bpickle\.loads\s*\(")),
    ("comando com shell=True", re.compile(r"\bshell\s*=\s*True\b")),
    ("chamada insegura ao sistema", re.compile(r"\bos\.system\s*\(")),
)

UNSAFE_HIGH: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("HTML inserido sem filtro", re.compile(r"\b(innerHTML|dangerouslySetInnerHTML)\b")),
    ("verificação de certificado desligada", re.compile(r"\bverify\s*=\s*False\b")),
)

LGPD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CPF", re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")),
    ("CNPJ", re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")),
    (
        "dado pessoal rotulado",
        re.compile(
            r"(?i)\b(cpf|rg|cnpj|passaporte|cartao|cartão)\s*[:=]\s*\S+"
        ),
    ),
)

MAX_FILE_BYTES = 1_000_000
MAX_FINDINGS = 20
INDICATION = "indicação, não um selo"
LIVE_PHRASE = "não verificado ao vivo"

SEVERITY_RANK = {
    "segredo_exposto": 0,
    "vulnerabilidade_critica": 1,
    "perto_do_fim": 2,
    "alta": 3,
    "media": 4,
    "baixa": 5,
}


def fail(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def iter_files(root: Path, only: set[str] | None) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        rel_path = rel(root, path)
        if only is not None and rel_path not in only:
            continue
        files.append(path)
    return files


def rel(root: Path, path: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def read_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def looks_placeholder(text: str) -> bool:
    lower = text.lower()
    return any(hint in lower for hint in PLACEHOLDER_HINTS)


def line_of(text: str, index: int) -> int:
    return text[:index].count("\n") + 1


def evidence_of(root: Path, path: Path, text: str, index: int) -> str:
    return f"{rel(root, path)}, linha {line_of(text, index)}"


def scannable(path: Path) -> bool:
    if path.suffix in SKIP_SUFFIXES or path.name in LOCKFILES:
        return False
    return True


def add_finding(
    findings: list[dict[str, Any]],
    *,
    kind: str,
    severity: str,
    title: str,
    evidence: str,
    fix: str,
    effort: str,
) -> None:
    if len(findings) >= MAX_FINDINGS:
        return
    findings.append(
        {
            "id": f"{kind}-{len(findings) + 1}",
            "kind": kind,
            "severity": severity,
            "title": title,
            "evidence": evidence,
            "fix": fix,
            "effort": effort,
        }
    )


def scan_patterns(
    root: Path,
    files: list[Path],
    patterns: tuple[tuple[str, re.Pattern[str]], ...],
    findings: list[dict[str, Any]],
    *,
    kind: str,
    severity: str,
    title_of,
    fix: str,
    effort: str,
    one_per_file: bool = True,
) -> None:
    for path in files:
        if not scannable(path):
            continue
        text = read_text(path)
        if not text:
            continue
        hit_in_file = False
        for label, pattern in patterns:
            for match in pattern.finditer(text):
                if looks_placeholder(match.group(0)):
                    continue
                add_finding(
                    findings,
                    kind=kind,
                    severity=severity,
                    title=title_of(label),
                    evidence=evidence_of(root, path, text, match.start()),
                    fix=fix,
                    effort=effort,
                )
                hit_in_file = True
                break
            if hit_in_file and one_per_file:
                break


def item_from_findings(
    item_id: str,
    title: str,
    findings: list[dict[str, Any]],
    kind: str,
    empty_why: str,
) -> dict[str, Any]:
    hits = [f for f in findings if f["kind"] == kind]
    if not hits:
        return {
            "id": item_id,
            "status": "ok",
            "title": title,
            "why": empty_why,
            "how": "",
        }
    first = hits[0]
    extra = f" e mais {len(hits) - 1}" if len(hits) > 1 else ""
    return {
        "id": item_id,
        "status": "falta",
        "title": title,
        "why": f"{first['title']} em {first['evidence']}{extra}; o relatório não mostra o valor.",
        "how": first["fix"],
    }


def check_dependencies() -> dict[str, Any]:
    return {
        "id": "dependencies",
        "status": "parcial",
        "title": "Dependências",
        "why": (
            "Não varri avisos de dependências neste recorte. "
            f"Dependências {LIVE_PHRASE}."
        ),
        "how": "Se quiser uma verificação ao vivo, peça isso à parte, com o recorte combinado, sem chave real em produção.",
    }


def check_services() -> dict[str, Any]:
    return {
        "id": "services",
        "status": "parcial",
        "title": "Serviços",
        "why": (
            "Não falei com nenhum serviço nem com produção neste recorte. "
            f"Serviços {LIVE_PHRASE}."
        ),
        "how": "Se quiser uma verificação ao vivo, peça isso à parte, só com leitura e sem chave real.",
    }


def waiting_entries(signals: dict[str, Any]) -> list[dict[str, Any]]:
    pending = signals.get("waiting_authorization") or []
    if not isinstance(pending, list):
        return []
    out: list[dict[str, Any]] = []
    for raw in pending:
        if not isinstance(raw, dict):
            continue
        out.append(
            {
                "id": str(raw.get("id") or ""),
                "url": str(raw.get("url") or "") or None,
                "about": str(raw.get("about") or ""),
            }
        )
    return out


def build_plan(
    findings: list[dict[str, Any]],
    signals: dict[str, Any],
) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for finding in findings:
        effort = finding["effort"]
        if finding["kind"] == "secrets":
            effort = "segredo_exposto"
        elif finding["severity"] == "critica":
            effort = "vulnerabilidade_critica"
        candidates.append(
            {
                "id": finding["id"],
                "kind": finding["kind"],
                "severity": finding["severity"],
                "title": finding["title"],
                "why": f"{finding['title']} em {finding['evidence']}",
                "how": finding["fix"],
                "evidence": finding["evidence"],
                "effort": effort,
                "waiting": None,
            }
        )

    for waiting in waiting_entries(signals):
        ident = waiting["id"] or "o pedido"
        candidates.append(
            {
                "id": ident or "waiting",
                "kind": "authorization",
                "severity": "",
                "title": f"Pedido esperando autorização ({ident})",
                "why": "Há um pedido de mudança já pronto, esperando a autorização da pessoa.",
                "how": "Revise o pedido de mudança e dê o GO se concordar.",
                "evidence": waiting.get("url") or "",
                "effort": "perto_do_fim",
                "waiting": {"id": waiting["id"], "url": waiting["url"]},
            }
        )

    candidates.sort(
        key=lambda e: (SEVERITY_RANK.get(e["effort"], 9), e["id"])
    )
    for index, entry in enumerate(candidates, start=1):
        entry["priority"] = index
    return candidates


def format_text(
    findings: list[dict[str, Any]],
    plan: list[dict[str, Any]],
) -> str:
    head = (
        f"Este parecer é uma {INDICATION}. "
        f"Dependências e serviços: {LIVE_PHRASE}."
    )
    secrets = [f for f in findings if f["kind"] == "secrets"]
    if secrets:
        first = secrets[0]
        return (
            f"{head} "
            f"Há um valor que parece segredo em {first['evidence']}; "
            "o relatório não mostra esse valor. "
            "Peça a ela que troque a chave primeiro e depois tire do código e do histórico; "
            "só apagar não resolve."
        )
    critical = [f for f in findings if f["severity"] == "critica"]
    if critical:
        first = critical[0]
        return (
            f"{head} "
            f"Há uma vulnerabilidade crítica em {first['evidence']}, com correção sugerida. "
            "Peça o ok dela para anotar no Backlog o cuidado com esse achado; essa decisão é só dela."
        )
    waiting = next((e for e in plan if e.get("waiting")), None)
    if waiting:
        ident = waiting["waiting"].get("id") or "o pedido"
        url = waiting["waiting"].get("url") or ""
        link = f" {url}" if url else ""
        return (
            f"{head} "
            f"Há um pedido de mudança já pronto ({ident}), esperando a autorização da pessoa. "
            f"Revise o pedido de mudança e dê o GO se concordar:{link}"
        ).strip()
    if findings:
        return (
            f"{head} "
            "Há achados neste recorte, cada um com severidade, evidência e correção. "
            "Peça o ok dela para anotar no Backlog o que ela escolher; essa decisão é só dela."
        )
    return (
        f"{head} "
        "Neste recorte, no que deu para ler, não achei segredo exposto nem outro achado. "
        "Pode repetir esta revisão quando o recorte mudar."
    )


def diagnose(root: Path, signals: dict[str, Any]) -> dict[str, Any]:
    only: set[str] | None = None
    raw_files = signals.get("files")
    if isinstance(raw_files, list) and raw_files:
        only = {str(name) for name in raw_files}

    files = iter_files(root, only)
    findings: list[dict[str, Any]] = []

    scan_patterns(
        root,
        files,
        SECRET_PATTERNS,
        findings,
        kind="secrets",
        severity="critica",
        title_of=lambda label: f"Valor que parece {label}",
        fix=(
            "Troque a chave primeiro. Depois tire do código e do histórico; "
            "só apagar o valor não resolve."
        ),
        effort="segredo_exposto",
    )
    scan_patterns(
        root,
        files,
        UNSAFE_CRITICAL,
        findings,
        kind="unsafe",
        severity="critica",
        title_of=lambda label: f"Vulnerabilidade crítica: {label}",
        fix="Tire esse uso inseguro e cubra o caminho com um teste.",
        effort="vulnerabilidade_critica",
    )
    scan_patterns(
        root,
        files,
        UNSAFE_HIGH,
        findings,
        kind="unsafe",
        severity="alta",
        title_of=lambda label: f"Achado de segurança: {label}",
        fix="Troque por uma alternativa segura e confira o recorte de novo.",
        effort="alta",
    )
    scan_patterns(
        root,
        files,
        LGPD_PATTERNS,
        findings,
        kind="lgpd",
        severity="alta",
        title_of=lambda label: f"Dado que parece pessoal ({label})",
        fix="Tire o dado pessoal do recorte e use um exemplo sem valor real.",
        effort="alta",
    )

    items = [
        item_from_findings(
            "secrets",
            "Segredos",
            findings,
            "secrets",
            "Não achei valor que pareça segredo neste recorte.",
        ),
        item_from_findings(
            "unsafe",
            "Código inseguro",
            findings,
            "unsafe",
            "Não achei padrão de código inseguro neste recorte.",
        ),
        item_from_findings(
            "lgpd",
            "Dados pessoais",
            findings,
            "lgpd",
            "Não achei dado que pareça pessoal neste recorte.",
        ),
        check_dependencies(),
        check_services(),
    ]
    plan = build_plan(findings, signals)
    return {
        "indication": INDICATION,
        "items": items,
        "findings": findings,
        "plan": plan,
        "text": format_text(findings, plan),
    }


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
    parser = argparse.ArgumentParser(
        description="Revisão de segurança e de LGPD de um recorte: parecer e plano."
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        required=True,
        help="recorte do projeto (só leitura)",
    )
    parser.add_argument(
        "--signals",
        type=Path,
        default=None,
        help="JSON temporário fora do projeto, com sinais só de leitura",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="imprime o parecer em JSON",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.project_dir
    if not root.exists() or not root.is_dir():
        fail("Não encontrei a pasta do projeto. Passe um diretório existente em --project-dir.")
    result = diagnose(root.resolve(), load_signals(args.signals))
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"Parecer ({INDICATION})")
        for item in result["items"]:
            print(f"- {item['title']}: {item['status']}. {item['why']}")
        if result["findings"]:
            print("Achados:")
            for finding in result["findings"]:
                print(
                    f"- {finding['severity']}: {finding['title']} "
                    f"em {finding['evidence']}. {finding['fix']}"
                )
        if result["plan"]:
            print("Plano (segredo exposto primeiro; depois, vulnerabilidade crítica; depois, o mais perto do fim):")
            for entry in result["plan"]:
                print(f"- {entry['priority']}. {entry['title']}: {entry['how']}")
        print(result["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
