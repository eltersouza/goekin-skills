#!/usr/bin/env python3
"""Valida o contrato da goekin-tech-debt e as falas leigas."""

from __future__ import annotations

import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SKILL = SKILL_DIR / "SKILL.md"
FALAS = SKILL_DIR / "references" / "falas.md"

# Mesmo contrato da goekin-explain, sem vendorar o jargon.md (PR #3).
JARGON = (
    (r"\bPRs?\b", "PR"),
    (r"\bpull request", "pull request"),
    (r"\bmerge\b", "merge"),
    (r"\bCI\b", "CI"),
    (r"\bciclo\b", "ciclo"),
    (r"\bsprint\b", "sprint"),
    (r"\bbacklog\b", "backlog"),
    (r"\bburn-?down\b", "burn-down"),
    (r"\brefactor\b", "refactor"),
    (r"\bcommit\b", "commit"),
    (r"\bbranch\b", "branch"),
)

SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text: str) -> list[str]:
    body = " ".join(text.split())
    return [part.strip() for part in SENTENCE_RE.split(body) if part.strip()]


def parse_falas() -> list[tuple[str, str]]:
    raw = FALAS.read_text(encoding="utf-8")
    chunks = re.split(r"^## ", raw, flags=re.MULTILINE)
    falas: list[tuple[str, str]] = []
    for chunk in chunks[1:]:
        lines = chunk.strip().splitlines()
        slug = lines[0].strip()
        body = " ".join(line.strip() for line in lines[1:] if line.strip())
        falas.append((slug, body))
    return falas


def check_fala(slug: str, body: str) -> list[str]:
    errors: list[str] = []
    sentences = split_sentences(body)
    if not (2 <= len(sentences) <= 5):
        errors.append(f"{slug}: precisa ter de 2 a 5 frases (tem {len(sentences)})")
    lower = body.lower()
    for pattern, label in JARGON:
        flags = 0 if label in {"PR", "CI"} else re.IGNORECASE
        if re.search(pattern, body, flags=flags):
            errors.append(f"{slug}: jargão ({label})")
    if slug.startswith("achado-") and slug != "achado-ja-anotado":
        if "risco" not in lower:
            errors.append(f"{slug}: falta o risco")
        if "adiar" not in lower and "depois" not in lower:
            errors.append(f"{slug}: falta o custo de adiar")
    last = sentences[-1] if sentences else ""
    if not re.match(r"^(Pode|Peça|Decida)\b", last):
        errors.append(f"{slug}: a última frase precisa ser a próxima ação (Pode/Peça/Decida)")
    return errors


def check_skill_text() -> list[str]:
    text = SKILL.read_text(encoding="utf-8")
    required = [
        ("**GSS · goekin-tech-debt**", "anúncio GSS"),
        ("goekin-workflow", "referência à workflow"),
        ("goekin-explain", "referência à explain"),
        ("ainda não estiver neste checkout", "fallback se a explain não estiver no checkout"),
        ("Backlog", "issues só em Backlog"),
        ("sem ciclo", "não coloca a issue num ciclo"),
        ("duplicat", "não duplica"),
        ("contexto", "pede contexto antes de criar"),
        ("linguagem simples", "linguagem simples"),
        ("custo de adiar", "custo de adiar"),
        ("risco", "risco"),
        ("antes de criar", "mostra antes de criar"),
        ("prioridade é só sugestão", "prioridade é sugestão"),
    ]
    errors: list[str] = []
    lower = text.lower()
    for needle, label in required:
        if needle.lower() not in lower:
            errors.append(f"SKILL.md: falta {label} ({needle})")
    for name in ("install_gss.py", "jargon.md", "check_examples.py"):
        if name in text:
            errors.append(f"SKILL.md não deve vender arquivo da outra skill: {name}")
    return errors


def check_all() -> list[str]:
    errors = check_skill_text()
    for slug, body in parse_falas():
        errors.extend(check_fala(slug, body))
    return errors


if __name__ == "__main__":
    found = check_all()
    if found:
        print("\n".join(found))
        raise SystemExit(1)
    print("contrato ok")
