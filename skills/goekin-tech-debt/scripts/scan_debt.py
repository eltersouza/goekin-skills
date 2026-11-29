#!/usr/bin/env python3
"""Lista candidatos a dívida técnica num repositório. Não decide o que é dívida."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

IGNORE_DIRS = {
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
    ".next",
    ".cache",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    "htmlcov",
}

IGNORE_NAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "Cargo.lock",
    "poetry.lock",
    "uv.lock",
    "composer.lock",
}

IGNORE_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".zip",
    ".gz",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".mp4",
    ".mp3",
    ".wasm",
    ".lock",
    ".min.js",
    ".min.css",
    ".map",
}

MAX_FILE_BYTES = 512_000
SNIPPET_CHARS = 80

DEBT_RE = re.compile(r"\b(TODO|FIXME|HACK|XXX|DEPRECATED)\b", re.IGNORECASE)
SKIP_RE = re.compile(
    r"pytest\.mark\.(skip|xfail)"
    r"|unittest\.(skip|skipIf|expectedFailure)"
    r"|\bit\.skip\b|\btest\.skip\b|\bdescribe\.skip\b"
    r"|\bxit\s*\(|\bxtest\s*\(",
    re.IGNORECASE,
)

# Só para omitir o valor na saída. Não trata a linha como "dívida de segredo".
SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd|authorization)\s*[:=]\s*\S+"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}"
    r"|\bsk_live_[A-Za-z0-9]{16,}"
    r"|\bxox[baprs]-[A-Za-z0-9-]{20,}"
)


def iter_files(project_dir: Path):
    for path in project_dir.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORE_DIRS for part in path.parts):
            continue
        if path.name in IGNORE_NAMES:
            continue
        if any(path.name.endswith(suf) for suf in IGNORE_SUFFIXES):
            continue
        yield path


def classify(line: str) -> str | None:
    if SKIP_RE.search(line):
        return "skipped_test"
    if DEBT_RE.search(line):
        return "later"
    return None


def snippet_of(line: str) -> str:
    text = line.strip()
    if SECRET_RE.search(text):
        return "[redacted]"
    if len(text) > SNIPPET_CHARS:
        return text[: SNIPPET_CHARS - 1] + "…"
    return text


def scan(project_dir: Path) -> list[dict]:
    findings: list[dict] = []
    for path in iter_files(project_dir):
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size > MAX_FILE_BYTES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = path.relative_to(project_dir).as_posix()
        for i, line in enumerate(text.splitlines(), start=1):
            kind = classify(line)
            if not kind:
                continue
            findings.append(
                {
                    "path": rel,
                    "line": i,
                    "kind": kind,
                    "snippet": snippet_of(line),
                }
            )
    findings.sort(key=lambda f: (f["path"], f["line"]))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lista candidatos a dívida técnica. Não decide o que é dívida."
    )
    parser.add_argument("--project-dir", required=True, help="Raiz do repositório a varrer")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Saída em JSON (padrão). Mantido para deixar o contrato explícito.",
    )
    args = parser.parse_args(argv)
    project = Path(args.project_dir).resolve()
    if not project.is_dir():
        print(f"Diretório não encontrado: {project}", file=sys.stderr)
        return 2
    findings = scan(project)
    print(json.dumps({"findings": findings, "count": len(findings)}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
