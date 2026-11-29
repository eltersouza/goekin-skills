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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gss_guard  # noqa: E402  (contrato gss-guard/1, nesta mesma pasta)

# As famílias de segredo e a guarda de merge vêm do contrato gss-guard/1.
SECRET_FAMILIES = gss_guard.SECRET_FAMILIES
looks_like_placeholder = gss_guard.looks_like_placeholder


@dataclass
class Finding:
    check: str
    why: str
    how: str
    path: str | None = None
    line: int | None = None
    family: str | None = None


@dataclass
class Report:
    blocked: bool
    findings: list[Finding] = field(default_factory=list)
    passed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    blocking: list[str] = field(default_factory=list)  # checagens que bloquearam, na ordem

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


def check_secrets(files: list[DiffFile]) -> list[Finding]:
    findings: list[Finding] = []
    for item in files:
        for line_no, content in item.added_lines:
            hits = gss_guard.find_secrets(content)
            if not hits:
                continue
            label = hits[0].label
            low = all(hit.confidence == gss_guard.CONFIDENCE_LOW for hit in hits)
            findings.append(
                Finding(
                    check="secrets",
                    why=(
                        f"A mudança traz um valor que parece {label} no arquivo `{item.path}`"
                        + (f", na linha {line_no}" if line_no else "")
                        + ". Se isso for adiante, essa chave pode vazar."
                        + (" A linha tem cara de exemplo, mas o valor tem formato de chave de verdade." if low else "")
                    ),
                    how="Peça para tirar esse valor do arquivo, guardar fora do código, e trocar a chave se ela já tiver sido compartilhada.",
                    path=item.path,
                    line=line_no,
                    family=hits[0].family,
                )
            )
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
                why="A mudança altera o funcionamento do sistema e não veio com nenhum teste. Sem isso, um problema pode passar sem ninguém perceber.",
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
            how="Peça uma revisão desta mudança a outra pessoa, e só então repita esta checagem.",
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
                report.blocking.append(found[0].check)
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
                report.blocking.append(found[0].check)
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
                report.blocking.append(found[0].check)
        else:
            report.passed.append("large_change")

    return report


def contains_secret_value(text: str, files: list[DiffFile]) -> bool:
    """O relatório não pode repetir nenhum valor encontrado, nem conter segredo algum."""
    if gss_guard.has_secret(text, skip_placeholders=False):
        return True
    for item in files:
        for _line_no, content in item.added_lines:
            for hit in gss_guard.find_secrets(content):
                if content[hit.start : hit.end] in text:
                    return True
    return False


def closing_action(report: Report, has_pr: bool) -> gss_guard.FinalAction:
    """A única próxima ação, sempre um membro da lista fechada ``FinalAction`` (gss-guard/2).

    Com bloqueio, é a correção: trocar a chave se o bloqueio mais urgente for segredo,
    corrigir nos outros casos. Sem bloqueio e com PR, o GO. Sem PR, esperar.
    """
    if report.blocked:
        first = next((f for f in report.findings if f.check in report.blocking), report.findings[0])
        if first.check == "secrets":
            return gss_guard.FinalAction.ROTATE_KEY
        return gss_guard.FinalAction.FIX
    if has_pr:
        return gss_guard.FinalAction.REVIEW_AND_GO
    return gss_guard.FinalAction.WAIT


def report_body(report: Report, has_pr: bool) -> list[str]:
    lines: list[str] = []
    if report.blocked:
        lines.append("Resultado: bloqueado. A mudança ainda não deve seguir.")
    else:
        lines.append(
            "Resultado: a checagem automática não encontrou os riscos desta lista. "
            "A decisão continua sendo da pessoa."
        )
        if not has_pr:
            lines.append("Ainda não existe a proposta de mudança aberta para revisar.")
    if report.findings:
        lines.append("")
        lines.append("Bloqueios:" if report.blocked else "Avisos da checagem:")
        for index, finding in enumerate(report.findings, start=1):
            location = ""
            if finding.path:
                location = f" (`{finding.path}" + (f":{finding.line}" if finding.line else "") + "`)"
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
    return lines


def format_report(report: Report, has_pr: bool = False) -> str:
    """A fala: corpo de modelos fixos + o texto fixo da ação final (gss_guard.compose_speech)."""
    action = closing_action(report, has_pr)
    return gss_guard.compose_speech(report_body(report, has_pr), action, has_pr=has_pr, blocked=report.blocked) + "\n"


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
    parser.add_argument(
        "--has-pr",
        action="store_true",
        help="Já existe uma proposta de mudança (PR) aberta: o fechamento é sempre 'revise e dê o GO'.",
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
        speech = format_report(report, args.has_pr)
        if args.json:
            data = report.to_dict()
            action = closing_action(report, args.has_pr)
            data["next_action_id"] = action.value
            data["next_action"] = gss_guard.final_action_text(action)
            text = json.dumps(data, ensure_ascii=False, indent=2)
        else:
            text = speech
        if contains_secret_value(text, files):
            print("erro: o relatório tentou incluir o valor de um segredo e foi interrompido.", file=sys.stderr)
            return 1
        problems = gss_guard.check_speech(speech, has_pr=args.has_pr, blocked=report.blocked)
        if problems:
            codes = ", ".join(sorted({problem.code for problem in problems}))
            print(f"erro: a fala do relatório quebrou a guarda de merge ({codes}) e foi interrompida.", file=sys.stderr)
            return 1
        print(text)
        return 2 if report.blocked else 0
    except gss_guard.SpeechError as exc:
        print(f"erro: a fala do relatório quebrou a guarda ({exc.code}) e foi interrompida.", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"erro: {gss_guard.redact(str(exc))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
