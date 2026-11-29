#!/usr/bin/env python3
"""Instala, atualiza ou desinstala o bloco da GSS em AGENTS.md e CLAUDE.md.

O script só escreve esses dois arquivos no diretório do projeto. Ele nunca lê
nem grava chaves, tokens ou outras variáveis de ambiente no conteúdo.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MARKER_START = "<!-- GSS:START -->"
MARKER_END = "<!-- GSS:END -->"
TARGET_FILES = ("AGENTS.md", "CLAUDE.md")
DEFAULT_SOURCE_URL = "https://github.com/eltersouza/goekin-skills"
TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "references" / "gss-block.md"


class InstallError(Exception):
    """Erro de uso ou de conteúdo que impede gravar os arquivos."""


@dataclass(frozen=True)
class SourceInfo:
    version: str
    source_sha: str
    source_url: str


@dataclass(frozen=True)
class FilePlan:
    path: Path
    action: str
    new_text: str | None
    delete: bool = False


def detect_newline(text: str) -> str:
    if "\r\n" in text:
        return "\r\n"
    return "\n"


def to_newline(text: str, newline: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", newline)


def load_template() -> str:
    if not TEMPLATE_PATH.is_file():
        raise InstallError(f"Modelo do bloco não encontrado: {TEMPLATE_PATH}")
    return TEMPLATE_PATH.read_text(encoding="utf-8")


def build_block(info: SourceInfo, newline: str = "\n") -> str:
    template = load_template()
    block = (
        template.replace("{{VERSION}}", info.version)
        .replace("{{SOURCE_URL}}", info.source_url)
        .replace("{{SOURCE_SHA}}", info.source_sha)
    )
    if "{{" in block:
        raise InstallError("O modelo do bloco ainda tem placeholders sem preencher.")
    block = block.strip() + "\n"
    return to_newline(block, newline)


def _line_marker_spans(text: str, marker: str) -> list[tuple[int, int]]:
    """Posições de linhas cujo único conteúdo é o marcador (menções no texto não contam)."""
    spans: list[tuple[int, int]] = []
    pos = 0
    for line in text.splitlines(keepends=True):
        if line.rstrip("\r\n").strip() == marker:
            spans.append((pos, pos + len(line)))
        pos += len(line)
    return spans


def find_block_span(text: str) -> tuple[int, int] | None:
    starts = _line_marker_spans(text, MARKER_START)
    ends = _line_marker_spans(text, MARKER_END)
    if not starts and not ends:
        return None
    if len(starts) != 1 or len(ends) != 1:
        raise InstallError(
            "Marcadores da GSS desbalanceados ou duplicados; nada foi alterado. "
            "Deixe exatamente um par <!-- GSS:START --> / <!-- GSS:END --> "
            "em linhas próprias."
        )
    start = starts[0][0]
    end = ends[0][1]
    if start > ends[0][0]:
        raise InstallError(
            "O marcador <!-- GSS:END --> aparece antes de <!-- GSS:START -->; nada foi alterado."
        )
    return start, end


def plan_install(text: str | None, block: str, newline: str) -> tuple[str, str]:
    if text is None:
        return block, "created"

    span = find_block_span(text)
    if span is None:
        body = text.rstrip("\r\n")
        if body.strip() == "":
            new_text = block
            action = "created"
        else:
            new_text = body + newline + newline + block
            if not new_text.endswith(newline):
                new_text += newline
            action = "appended"
        if new_text == text:
            return text, "unchanged"
        return new_text, action

    start, end = span
    new_text = text[:start] + block.rstrip("\r\n") + text[end:]
    if not new_text.endswith(("\n", "\r")):
        new_text += newline
    if new_text == text:
        return text, "unchanged"
    return new_text, "replaced"


def plan_uninstall(text: str | None, newline: str) -> tuple[str | None, str, bool]:
    if text is None:
        return None, "absent", False

    span = find_block_span(text)
    if span is None:
        return text, "unchanged", False

    start, end = span
    prefix = text[:start].rstrip("\r\n")
    suffix = text[end:].lstrip("\r\n")
    if prefix.strip() == "" and suffix.strip() == "":
        return None, "removed", True
    if suffix.strip() == "":
        new_text = prefix + newline
    elif prefix.strip() == "":
        new_text = suffix if suffix.endswith(("\n", "\r")) else suffix + newline
    else:
        new_text = prefix + newline + newline + suffix
        if not new_text.endswith(("\n", "\r")):
            new_text += newline
    return new_text, "removed", False


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InstallError(f"{path.name} não está em UTF-8; nada foi alterado.") from exc


def write_text(path: Path, text: str) -> None:
    data = text.encode("utf-8")
    tmp = path.with_name(f".{path.name}.gss-tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _git(repo: Path, *args: str) -> str | None:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.strip() or None


def discover_skills_repo() -> Path | None:
    here = Path(__file__).resolve()
    for candidate in [here.parent, *here.parents]:
        if (candidate / "skills").is_dir() and (candidate / "README.md").is_file():
            if (candidate / ".git").exists() or _git(candidate, "rev-parse", "--is-inside-work-tree") == "true":
                return candidate
    return None


def detect_source_info(
    version: str | None = None,
    source_sha: str | None = None,
    source_url: str | None = None,
) -> SourceInfo:
    repo = discover_skills_repo()
    sha = source_sha
    if not sha and repo is not None:
        sha = _git(repo, "rev-parse", "HEAD")
    if not sha:
        sha = "desconhecido"

    resolved_version = version
    if not resolved_version and repo is not None:
        tag = _git(repo, "describe", "--tags", "--exact-match")
        if tag:
            resolved_version = tag
    if not resolved_version:
        short = sha[:12] if sha != "desconhecido" else sha
        resolved_version = f"commit {short}"

    return SourceInfo(
        version=resolved_version,
        source_sha=sha,
        source_url=source_url or DEFAULT_SOURCE_URL,
    )


def extract_installed_version(text: str) -> str | None:
    prefix = "- **Versão instalada:**"
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(prefix):
            return stripped[len(prefix):].strip()
    return None


def plan_project(project_dir: Path, mode: str, info: SourceInfo | None) -> list[FilePlan]:
    project_dir = project_dir.resolve()
    if not project_dir.is_dir():
        raise InstallError(f"Diretório do projeto não existe: {project_dir}")

    plans: list[FilePlan] = []
    # Validate every file first, then return the full plan. Nothing is written yet.
    for name in TARGET_FILES:
        path = project_dir / name
        if path.is_symlink():
            raise InstallError(f"{name} é um symlink; nada foi alterado.")
        if path.exists() and not path.is_file():
            raise InstallError(f"{name} existe e não é um arquivo; nada foi alterado.")

        text = read_text(path) if path.exists() else None
        newline = detect_newline(text) if text else "\n"

        if mode == "install":
            assert info is not None
            sample_newline = newline
            block = build_block(info, sample_newline)
            new_text, action = plan_install(text, block, sample_newline)
            plans.append(FilePlan(path=path, action=action, new_text=new_text, delete=False))
        elif mode == "uninstall":
            new_text, action, delete = plan_uninstall(text, newline)
            plans.append(FilePlan(path=path, action=action, new_text=new_text, delete=delete))
        else:
            raise InstallError(f"Modo desconhecido: {mode}")
    return plans


def apply_plans(plans: list[FilePlan], dry_run: bool) -> None:
    if dry_run:
        return
    for plan in plans:
        if plan.action in {"unchanged", "absent"}:
            continue
        if plan.delete:
            if plan.path.exists():
                plan.path.unlink()
            continue
        if plan.new_text is None:
            continue
        write_text(plan.path, plan.new_text)


def format_status(project_dir: Path) -> list[str]:
    lines = []
    for name in TARGET_FILES:
        path = project_dir / name
        if not path.exists():
            lines.append(f"{name}: ausente")
            continue
        if not path.is_file() or path.is_symlink():
            lines.append(f"{name}: não é um arquivo regular")
            continue
        text = read_text(path)
        span = find_block_span(text)
        if span is None:
            lines.append(f"{name}: sem bloco da GSS")
        else:
            version = extract_installed_version(text[span[0]:span[1]]) or "versão não identificada"
            lines.append(f"{name}: bloco da GSS presente ({version})")
    return lines


def format_plans(plans: list[FilePlan]) -> list[str]:
    labels = {
        "created": "criar",
        "appended": "acrescentar o bloco",
        "replaced": "atualizar o bloco",
        "unchanged": "já estava em dia",
        "removed": "remover o bloco",
        "absent": "arquivo inexistente",
    }
    lines = []
    for plan in plans:
        detail = labels.get(plan.action, plan.action)
        if plan.delete:
            detail += " e apagar o arquivo (só tinha o bloco da GSS)"
        lines.append(f"{plan.path.name}: {detail}")
    return lines


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Instala, atualiza ou desinstala o bloco da Goekin's Skills Suite (GSS) "
            "em AGENTS.md e CLAUDE.md, sem apagar o restante do arquivo."
        )
    )
    parser.add_argument(
        "command",
        choices=("install", "uninstall", "status"),
        help="install escreve ou atualiza o bloco; uninstall remove só o bloco; status só informa.",
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path.cwd(),
        help="Diretório raiz do projeto do usuário (padrão: diretório atual).",
    )
    parser.add_argument("--version", help="Versão a gravar no bloco (padrão: tag ou commit da fonte).")
    parser.add_argument("--source-sha", help="SHA do commit da fonte a gravar no bloco.")
    parser.add_argument("--source-url", help="URL da fonte (padrão: o repositório goekin-skills).")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Mostra o que mudaria, sem gravar nada.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    project_dir = args.project_dir.expanduser().resolve()
    try:
        if args.command == "status":
            for line in format_status(project_dir):
                print(line)
            return 0

        info = None
        if args.command == "install":
            info = detect_source_info(args.version, args.source_sha, args.source_url)
        plans = plan_project(project_dir, args.command, info)
        for line in format_plans(plans):
            print(line)
        if info is not None:
            print(f"versão: {info.version}")
        if args.dry_run:
            print("dry-run: nenhum arquivo foi gravado")
            return 0
        apply_plans(plans, dry_run=False)
        return 0
    except InstallError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
