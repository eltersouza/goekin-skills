#!/usr/bin/env python3
"""Checagem automática antes de uma mudança entrar no projeto.

Só lê o repositório e imprime um relatório. Nunca faz merge e nunca imprime
o valor de um segredo encontrado.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULTS_PATH = SKILL_DIR / "references" / "defaults.json"
PROJECT_CONFIG_CANDIDATES = (".goekin/guardrails.json", "guardrails.json")

# Padrões de valor, não de nome de variável. O relatório nunca ecoa o match.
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
            r"""(?i)(?:api[_-]?key|secret|token|password|passwd|access[_-]?key)\s*[:=]\s*(?:['\"][^'\"\s]{12,}['\"]|[^\s'\"#]{12,})"""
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
    "<",
    "$",
    "process.env",
    "os.environ",
    "getenv",
)


@dataclass
class Finding:
    check: str
    why: str
    how: str
    path: str | None = None
    line: int | None = None


@dataclass
class Report:
    blocked: bool
    findings: list[Finding] = field(default_factory=list)
    passed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "blocked": self.blocked,
            "findings": [asdict(item) for item in self.findings],
            "passed": self.passed,
            "skipped": self.skipped,
            "warnings": self.warnings,
        }


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _read_override(path: Path) -> dict:
    try:
        return load_json(path)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"arquivo de configuração inválido: {path} (JSON malformado)") from exc


def load_config(project_dir: Path, config_path: Path | None) -> dict:
    config = load_json(DEFAULTS_PATH)
    if config_path is not None:
        if not config_path.is_file():
            raise RuntimeError(f"arquivo de configuração não encontrado: {config_path}")
        return deep_merge(config, _read_override(config_path))
    for rel in PROJECT_CONFIG_CANDIDATES:
        candidate = project_dir / rel
        if candidate.is_file():
            return deep_merge(config, _read_override(candidate))
    return config


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip() or "comando git falhou"
        raise RuntimeError(message)
    return completed.stdout


def resolve_base(repo: Path, base: str) -> str:
    # Aceita main, origin/main ou um SHA.
    for candidate in (base, f"origin/{base}"):
        done = subprocess.run(
            ["git", "rev-parse", "--verify", candidate],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        if done.returncode == 0:
            sha = done.stdout.strip()
            merge_base = subprocess.run(
                ["git", "merge-base", sha, "HEAD"],
                cwd=repo,
                capture_output=True,
                text=True,
            )
            if merge_base.returncode == 0:
                return merge_base.stdout.strip()
            return sha
    raise RuntimeError(f"não achei a base {base!r} neste repositório")


@dataclass
class DiffFile:
    path: str
    added: int
    deleted: int
    added_lines: list[tuple[int, str]]  # line number in the new file, content


def parse_numstat(text: str) -> list[tuple[str, int, int]]:
    rows: list[tuple[str, int, int]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added, deleted, path = parts[0], parts[1], parts[2]
        if added == "-" or deleted == "-":
            continue
        rows.append((path, int(added), int(deleted)))
    return rows


def parse_unified_added_lines(diff: str) -> dict[str, list[tuple[int, str]]]:
    current: str | None = None
    new_line = 0
    added: dict[str, list[tuple[int, str]]] = {}
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            added.setdefault(current, [])
            continue
        if line.startswith("+++ /dev/null"):
            current = None
            continue
        if line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            new_line = int(match.group(1)) if match else 0
            continue
        if current is None:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            added[current].append((new_line, line[1:]))
            new_line += 1
        elif line.startswith("-") and not line.startswith("---"):
            continue
        else:
            new_line += 1
    return added


def collect_diff(repo: Path, base_sha: str) -> list[DiffFile]:
    numstat = parse_numstat(git(repo, "diff", "--numstat", base_sha, "HEAD"))
    added_map = parse_unified_added_lines(git(repo, "diff", "-U0", base_sha, "HEAD"))
    files: list[DiffFile] = []
    for path, added, deleted in numstat:
        files.append(
            DiffFile(
                path=path,
                added=added,
                deleted=deleted,
                added_lines=added_map.get(path, []),
            )
        )
    return files


def looks_like_placeholder(text: str) -> bool:
    lowered = text.lower()
    return any(hint in lowered for hint in PLACEHOLDER_HINTS)


def check_secrets(files: list[DiffFile]) -> list[Finding]:
    findings: list[Finding] = []
    for item in files:
        for line_no, content in item.added_lines:
            if looks_like_placeholder(content):
                continue
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(content):
                    findings.append(
                        Finding(
                            check="secrets",
                            why=(
                                f"A mudança traz um valor que parece {label} no arquivo {item.path}"
                                + (f", na linha {line_no}" if line_no else "")
                                + ". Se isso entrar no projeto, essa chave pode vazar."
                            ),
                            how="Peça para tirar esse valor do arquivo, guardar fora do código, e trocar a chave se ela já tiver sido compartilhada.",
                            path=item.path,
                            line=line_no,
                        )
                    )
                    break
    return findings


def is_test_path(path: str, tests_cfg: dict) -> bool:
    parts = set(Path(path).parts)
    for part in tests_cfg.get("test_path_parts", []):
        if part in parts:
            return True
    regex = tests_cfg.get("test_filename_regex")
    if regex and re.search(regex, Path(path).name):
        return True
    return False


def is_code_path(path: str, tests_cfg: dict) -> bool:
    if is_test_path(path, tests_cfg):
        return False
    extensions = tuple(tests_cfg.get("code_extensions", []))
    return Path(path).suffix in extensions


def check_tests(files: list[DiffFile], tests_cfg: dict) -> list[Finding]:
    code_changed = [item.path for item in files if is_code_path(item.path, tests_cfg)]
    tests_changed = [item.path for item in files if is_test_path(item.path, tests_cfg)]
    if code_changed and not tests_changed:
        return [
            Finding(
                check="tests",
                why="A mudança altera o funcionamento do sistema e não veio com nenhum teste. Sem isso, um problema pode entrar no projeto sem ninguém perceber.",
                how="Peça para incluir pelo menos um teste que cubra o que mudou, e só então repetir esta checagem.",
            )
        ]
    return []


def check_large_change(files: list[DiffFile], cfg: dict, reviews: int) -> list[Finding]:
    ignore = re.compile(cfg.get("ignore_path_regex") or r"^\b$")
    counted = [item for item in files if not ignore.search(item.path)]
    total_lines = sum(item.added + item.deleted for item in counted)
    total_files = len(counted)
    max_lines = int(cfg.get("max_lines", 400))
    max_files = int(cfg.get("max_files", 15))
    require_review = bool(cfg.get("require_review", True))
    too_big = total_lines > max_lines or total_files > max_files
    if not too_big:
        return []
    if require_review and reviews >= 1:
        return []
    why = (
        f"A mudança é grande ({total_files} arquivos, {total_lines} linhas alteradas) "
        "e ainda não foi olhada por outra pessoa. Entrar assim aumenta a chance de um problema passar despercebido."
    )
    return [
        Finding(
            check="large_change",
            why=why,
            how="Peça uma revisão desta mudança antes de autorizar a entrada no projeto.",
        )
    ]


def run_checks(files: list[DiffFile], config: dict, reviews: int) -> Report:
    report = Report(blocked=False)
    checks = config.get("checks", {})

    secrets_cfg = checks.get("secrets", {})
    if not secrets_cfg.get("enabled", True):
        report.skipped.append("secrets")
        report.warnings.append(
            "A checagem de segredos está desligada neste projeto. Avise a pessoa que essa rede de segurança foi desligada."
        )
    else:
        found = check_secrets(files)
        if found:
            report.findings.extend(found)
            if secrets_cfg.get("severity", "block") == "block":
                report.blocked = True
        else:
            report.passed.append("secrets")

    tests_cfg = checks.get("tests", {})
    if not tests_cfg.get("enabled", True):
        report.skipped.append("tests")
    else:
        found = check_tests(files, tests_cfg)
        if found:
            report.findings.extend(found)
            if tests_cfg.get("severity", "block") == "block":
                report.blocked = True
        else:
            report.passed.append("tests")

    large_cfg = checks.get("large_change", {})
    if not large_cfg.get("enabled", True):
        report.skipped.append("large_change")
    else:
        found = check_large_change(files, large_cfg, reviews)
        if found:
            report.findings.extend(found)
            if large_cfg.get("severity", "block") == "block":
                report.blocked = True
        else:
            report.passed.append("large_change")

    return report


def contains_secret_value(text: str, files: list[DiffFile]) -> bool:
    """Usado nos testes: o relatório não pode repetir o valor encontrado."""
    for item in files:
        for _line_no, content in item.added_lines:
            if looks_like_placeholder(content):
                continue
            for _label, pattern in SECRET_PATTERNS:
                match = pattern.search(content)
                if match and match.group(0) and match.group(0) in text:
                    # '-----BEGIN...' is a marker, not the key material itself; still don't echo full PEM
                    if match.group(0).startswith("-----BEGIN"):
                        continue
                    return True
                # also catch raw assigned values
                assigned = re.search(r"""['\"]([^'\"]{12,})['\"]""", content)
                if assigned and assigned.group(1) in text and not looks_like_placeholder(assigned.group(1)):
                    for _label, pattern in SECRET_PATTERNS:
                        if pattern.search(content):
                            return True
    return False


def format_report(report: Report) -> str:
    lines: list[str] = []
    if report.blocked:
        lines.append("Resultado: bloqueado. A mudança ainda não deve entrar no projeto.")
    else:
        lines.append(
            "Resultado: a checagem automática não encontrou os riscos desta lista. "
            "A entrada no projeto ainda depende da autorização da pessoa."
        )
    if report.findings:
        lines.append("")
        lines.append("Bloqueios:")
        for index, finding in enumerate(report.findings, start=1):
            location = ""
            if finding.path:
                location = f" ({finding.path}" + (f":{finding.line}" if finding.line else "") + ")"
            lines.append(f"{index}.{location} {finding.why}")
            lines.append(f"   Como resolver: {finding.how}")
    if report.passed:
        lines.append("")
        lines.append("Passou: " + ", ".join(report.passed))
    if report.skipped:
        lines.append("Desligada: " + ", ".join(report.skipped))
    if report.warnings:
        lines.append("")
        for warning in report.warnings:
            lines.append("Aviso: " + warning)
    if report.blocked:
        first = report.findings[0]
        lines.append("")
        lines.append(first.how)
    else:
        lines.append("")
        lines.append("Pode autorizar a entrada desta mudança no projeto, se estiver de acordo.")
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Checagem automática antes do merge: segredos, testes e mudança grande. Nunca faz merge."
    )
    parser.add_argument("--repo-dir", type=Path, default=Path.cwd(), help="Repositório da mudança.")
    parser.add_argument("--base", default="main", help="Base da comparação (branch ou SHA).")
    parser.add_argument("--config", type=Path, help="JSON de configuração (sobrescreve os padrões).")
    parser.add_argument(
        "--reviews",
        type=int,
        default=0,
        help="Quantas revisões de outra pessoa a proposta já teve (padrão: 0).",
    )
    parser.add_argument("--json", action="store_true", help="Imprime o relatório em JSON.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    repo = args.repo_dir.expanduser().resolve()
    if not repo.is_dir():
        print(f"erro: diretório não existe: {repo}", file=sys.stderr)
        return 1
    if not (repo / ".git").exists():
        print("erro: o diretório não é um repositório git", file=sys.stderr)
        return 1
    try:
        config = load_config(repo, args.config)
        base_sha = resolve_base(repo, args.base)
        files = collect_diff(repo, base_sha)
        report = run_checks(files, config, args.reviews)
        text = json.dumps(report.to_dict(), ensure_ascii=False, indent=2) if args.json else format_report(report)
        if contains_secret_value(text, files):
            print("erro: o relatório tentou incluir o valor de um segredo e foi interrompido.", file=sys.stderr)
            return 1
        print(text)
        return 2 if report.blocked else 0
    except RuntimeError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
