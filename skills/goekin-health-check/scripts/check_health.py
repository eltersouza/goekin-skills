#!/usr/bin/env python3
"""Diagnóstico periódico do projeto: nota, checklist e plano.

Só lê o recorte e escreve no stdout. Não grava arquivo, não chama git
nem gh, não faz pedido de rede e não usa variável de ambiente para
se autenticar. A varredura de segredos e a fala saem do contrato
gss-guard/2 (com fallback local): o corpo da fala é um modelo fixo e a
última frase é um texto fixo da lista fechada de ações (FinalAction),
montado por compose_speech. Com segredo exposto, a última frase é
rotate_key; nunca o GO.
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
# O GO só aparece no texto fixo de review_and_go; nada citado do projeto leva o GO.
GO_WORD = re.compile(r"\bgo\b", re.IGNORECASE)
SAFE_URL = re.compile(r"^https?://[^\s@]+$")
SAFE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9]*-\d+$")

# Situação da fala -> (ação final da lista fechada, has_pr, blocked).
# has_pr: há pedido de mudança pronto para o GO na fala. Só "waiting" tem.
# Segredo exposto bloqueia: a ação final é rotate_key (nunca o GO). O nome do
# membro é resolvido na hora, em GUARD.FinalAction, para valer com o módulo e
# com o fallback.
FINAL_ACTIONS = {
    "secret": ("ROTATE_KEY", False, True),
    "waiting": ("REVIEW_AND_GO", True, False),
    "improve": ("ASK_OK_CREATE_BACKLOG_ISSUE", False, False),
    "repeat": ("WAIT", False, False),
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
    return ident if SAFE_ID.match(ident) else ""


def safe_url(value: Any) -> str | None:
    url = str(value or "").strip()
    if not url or not SAFE_URL.match(url) or GUARD.has_secret(url, skip_placeholders=False):
        return None
    return url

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

LOCKFILES = (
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
)

MANIFESTS = (
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "Pipfile",
    "go.mod",
    "Cargo.toml",
    "composer.json",
    "Gemfile",
    "pom.xml",
)

TEST_FILE_RE = re.compile(
    r"(^test_.*\.py$|_test\.py$|\.test\.(t|j)sx?$|\.spec\.(t|j)sx?$"
    r"|^test/|^tests/|.*/tests?/)",
    re.IGNORECASE,
)
TEST_DIR_NAMES = {"tests", "test", "__tests__", "spec"}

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

BACKUP_NAME_RE = re.compile(r"backup|pg_dump|mysqldump|restic|borg", re.I)
ENV_NAME_RE = re.compile(r"^\.env(\..+)?$")
MAX_FILE_BYTES = 1_000_000

POINTS = {"ok": 2, "parcial": 1, "falta": 0}


def fail(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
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


def gitignore_ignores_env(root: Path) -> bool:
    gi = root / ".gitignore"
    if not gi.is_file():
        return False
    text = read_text(gi) or ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line in {".env", "*.env", ".env*", "**/.env"} or line.endswith("/.env"):
            return True
        if line.startswith(".env") or line == ".env.*":
            return True
    return False


def check_tests(root: Path, files: list[Path]) -> dict[str, Any]:
    test_files = [
        p
        for p in files
        if p.name in {"pytest.ini", "jest.config.js", "jest.config.ts"}
        or TEST_FILE_RE.search(p.name)
        or any(part.lower() in TEST_DIR_NAMES for part in p.parts)
        and p.suffix in {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs"}
    ]
    # Also count files inside tests/ even if suffix missed
    in_test_dir = [
        p
        for p in files
        if any(part.lower() in TEST_DIR_NAMES for part in p.relative_to(root).parts[:-1])
        and p.suffix in {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs"}
    ]
    found = {p for p in test_files + in_test_dir}
    if found:
        return {
            "id": "tests",
            "status": "ok",
            "title": "Testes",
            "why": f"Encontrei {len(found)} arquivo(s) de teste no recorte.",
            "how": "",
            "effort": "",
        }
    if (root / "tests").is_dir() or (root / "test").is_dir():
        return {
            "id": "tests",
            "status": "parcial",
            "title": "Testes",
            "why": "Há uma pasta de testes, mas não achei arquivo de teste nela.",
            "how": "Inclua pelo menos um teste do caminho feliz.",
            "effort": "maior",
        }
    return {
        "id": "tests",
        "status": "falta",
        "title": "Testes",
        "why": "Não achei arquivos de teste neste recorte.",
        "how": "Crie uma pasta de testes e um primeiro teste do caminho feliz.",
        "effort": "maior",
    }


def requirements_all_pinned(path: Path) -> bool:
    text = read_text(path) or ""
    lines = [
        ln.strip()
        for ln in text.splitlines()
        if ln.strip() and not ln.strip().startswith("#") and not ln.strip().startswith("-")
    ]
    if not lines:
        return False
    return all(re.search(r"(==|===|@)", ln) for ln in lines)


def check_dependencies(root: Path, files: list[Path]) -> dict[str, Any]:
    has_lock = any(p.name in LOCKFILES for p in files)
    has_manifest = any(p.name in MANIFESTS for p in files)
    reqs = [p for p in files if p.name == "requirements.txt"]
    pinned = all(requirements_all_pinned(p) for p in reqs) if reqs else False
    if has_lock:
        return {
            "id": "dependencies",
            "status": "ok",
            "title": "Dependências",
            "why": "Há um arquivo que trava as versões das dependências.",
            "how": "",
            "effort": "",
        }
    if reqs and pinned:
        return {
            "id": "dependencies",
            "status": "ok",
            "title": "Dependências",
            "why": "As dependências listadas estão com versão travada.",
            "how": "",
            "effort": "",
        }
    if has_manifest or reqs:
        return {
            "id": "dependencies",
            "status": "parcial",
            "title": "Dependências",
            "why": "Há um manifesto de dependências, mas as versões não estão todas travadas.",
            "how": "Trave as versões (arquivo de lock ou pin no manifesto).",
            "effort": "rapido",
        }
    return {
        "id": "dependencies",
        "status": "parcial",
        "title": "Dependências",
        "why": "Não achei manifesto nem trava de versões neste recorte.",
        "how": "Se este projeto tem dependências, trave as versões num arquivo de lock.",
        "effort": "rapido",
    }


def check_secrets(root: Path, files: list[Path]) -> dict[str, Any]:
    """Segredos pelas famílias do gss-guard/2. Só o arquivo, a linha e a família saem; nunca o valor."""
    hits: list[str] = []
    for path in files:
        if path.suffix in {".lock", ".map", ".min.js", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf"}:
            continue
        if path.name in LOCKFILES:
            continue
        text = read_text(path)
        if not text:
            continue
        found = GUARD.find_secrets(text)
        if found:
            first = found[0]
            hits.append(f"{cite_path(rel(root, path))}, linha {first.line} ({first.label})")
        if len(hits) >= 5:
            break
    if hits:
        where = hits[0]
        extra = f" e mais {len(hits) - 1}" if len(hits) > 1 else ""
        return {
            "id": "secrets",
            "status": "falta",
            "title": "Segredos",
            "why": (
                f"Há um valor que parece segredo em {where}{extra}; "
                "o relatório não mostra esse valor."
            ),
            "how": (
                "Troque a chave primeiro. Depois tire do código e do histórico; "
                "só apagar o valor não resolve."
            ),
            "effort": "segredo_exposto",
        }
    return {
        "id": "secrets",
        "status": "ok",
        "title": "Segredos",
        "why": "Não achei valor que pareça segredo neste recorte.",
        "how": "",
        "effort": "",
    }


def check_backup(root: Path, files: list[Path], signals: dict[str, Any]) -> dict[str, Any]:
    live = "Backup não verificado ao vivo."
    declared = str(signals.get("backup") or "").strip().lower()
    if declared == "missing":
        return {
            "id": "backup",
            "status": "falta",
            "title": "Backup",
            "why": f"O retrato informado indica que não há backup. {live}",
            "how": "Documente e automatize uma cópia de segurança, fora de produção.",
            "effort": "maior",
        }
    mentions: list[Path] = []
    if declared != "documented":
        for path in files:
            name = path.name.lower()
            if BACKUP_NAME_RE.search(name):
                mentions.append(path)
                continue
            if path.suffix.lower() in {".md", ".sh", ".yml", ".yaml", ".txt"}:
                body = read_text(path) or ""
                if BACKUP_NAME_RE.search(body) and not looks_placeholder(body[:200]):
                    mentions.append(path)
    has_evidence = declared == "documented" or bool(mentions)
    if has_evidence:
        where = ""
        if mentions:
            where = f" em {cite_path(rel(root, mentions[0]))}"
        return {
            "id": "backup",
            "status": "parcial",
            "title": "Backup",
            "why": (
                f"Há menção a cópia de segurança{where}, mas isso não basta para dar como certo. "
                f"{live}"
            ),
            "how": "Confirme se a cópia de segurança realmente existe e onde ela fica.",
            "effort": "maior",
        }
    return {
        "id": "backup",
        "status": "falta",
        "title": "Backup",
        "why": f"Não achei documentação ou script de cópia de segurança neste recorte. {live}",
        "how": "Documente como a cópia de segurança é feita e onde ela fica.",
        "effort": "maior",
    }


def check_environments(root: Path, files: list[Path]) -> dict[str, Any]:
    live = "Ambientes não verificado ao vivo."
    env_files = [
        p
        for p in files
        if ENV_NAME_RE.match(p.name) and not p.name.endswith(".example") and p.name != ".env.sample"
    ]
    examples = [
        p
        for p in files
        if p.name in {".env.example", ".env.sample", ".env.template"}
    ]
    ignored = gitignore_ignores_env(root)
    committed_env = [p for p in env_files if p.name == ".env" or p.name.startswith(".env.")]
    if committed_env and not ignored:
        return {
            "id": "environments",
            "status": "falta",
            "title": "Ambientes",
            "why": (
                f"Há um arquivo de ambiente no recorte ({cite_path(rel(root, committed_env[0]))}) "
                f"sem indicação de que ele é ignorado. {live}"
            ),
            "how": "Tire o arquivo do repositório e ignore-o. Use um exemplo sem valores reais.",
            "effort": "rapido",
        }
    if examples and (ignored or not committed_env):
        return {
            "id": "environments",
            "status": "parcial",
            "title": "Ambientes",
            "why": (
                "Há um exemplo de ambiente e o arquivo real não aparece desprotegido no recorte, "
                f"mas um arquivo de configuração não basta para dar como certo. {live}"
            ),
            "how": "Confirme, fora deste diagnóstico, se o arquivo real fica fora do repositório.",
            "effort": "rapido",
        }
    if ignored and not examples:
        return {
            "id": "environments",
            "status": "parcial",
            "title": "Ambientes",
            "why": (
                "O arquivo de ambiente é ignorado, mas não achei um exemplo sem valores reais. "
                f"{live}"
            ),
            "how": "Inclua um arquivo de exemplo, só com nomes, sem valores reais.",
            "effort": "rapido",
        }
    if examples and not ignored:
        return {
            "id": "environments",
            "status": "parcial",
            "title": "Ambientes",
            "why": (
                "Há um exemplo de ambiente, mas não achei regra para ignorar o arquivo real. "
                f"{live}"
            ),
            "how": "Ignore o arquivo de ambiente real no repositório.",
            "effort": "rapido",
        }
    return {
        "id": "environments",
        "status": "parcial",
        "title": "Ambientes",
        "why": (
            "Não achei exemplo de ambiente nem regra para ignorar segredos de ambiente. "
            f"{live}"
        ),
        "how": "Ignore o arquivo de ambiente real e deixe um exemplo sem valores reais.",
        "effort": "rapido",
    }


def waiting_for(item_id: str, signals: dict[str, Any]) -> dict[str, Any] | None:
    pending = signals.get("waiting_authorization") or []
    if not isinstance(pending, list):
        return None
    for raw in pending:
        if not isinstance(raw, dict):
            continue
        about = str(raw.get("about") or "")
        if about == item_id or item_id in about.split(","):
            return raw
    return None


def build_plan(items: list[dict[str, Any]], signals: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for item in items:
        if item["status"] == "ok":
            continue
        waiting = waiting_for(item["id"], signals)
        entry = {
            "id": item["id"],
            "title": item["title"],
            "why": item["why"],
            "how": item["how"],
            "effort": item.get("effort") or "maior",
            "waiting": None,
        }
        if item["id"] == "secrets":
            entry["effort"] = "segredo_exposto"
        if waiting:
            entry["effort"] = "segredo_exposto" if item["id"] == "secrets" else "perto_do_fim"
            entry["waiting"] = {
                "id": safe_id(waiting.get("id")),
                "url": safe_url(waiting.get("url")),
            }
        candidates.append(entry)

    rank = {"segredo_exposto": 0, "perto_do_fim": 1, "rapido": 2, "maior": 3}
    candidates.sort(key=lambda e: (rank.get(e["effort"], 9), e["id"]))
    for index, entry in enumerate(candidates, start=1):
        entry["priority"] = index
    return candidates


def score_of(items: list[dict[str, Any]]) -> int:
    total = sum(POINTS[i["status"]] for i in items)
    return int(round(100 * total / (2 * len(items)))) if items else 0


INDICATION = "indicação, não um selo"
LIVE_PHRASE = "não verificado ao vivo"


def item_scores_phrase(items: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for item in items:
        name = item["title"].lower()
        parts.append(f"{name} {item['points']} de {item['points_max']}")
    return ", ".join(parts)


def only_unverified_live(items: list[dict[str, Any]], plan: list[dict[str, Any]]) -> bool:
    leftover = [entry for entry in plan if entry["id"] not in {"backup", "environments"}]
    if leftover:
        return False
    for item in items:
        if item["id"] in {"backup", "environments"} and item["status"] == "falta":
            return False
    return True


def situation_of(items: list[dict[str, Any]], plan: list[dict[str, Any]]) -> str:
    """Qual fala: segredo exposto primeiro; depois o pedido esperando o GO; depois o plano."""
    if any(item["id"] == "secrets" and item["status"] != "ok" for item in items):
        return "secret"
    first = plan[0] if plan else None
    if first and first.get("waiting"):
        return "waiting"
    if plan and not only_unverified_live(items, plan):
        return "improve"
    return "repeat"


def body_of(
    situation: str,
    score: int,
    items: list[dict[str, Any]],
    plan: list[dict[str, Any]],
) -> list[str]:
    """O corpo da fala: um modelo fixo por situação. Sem a frase final."""
    parts = [
        f"A nota deste diagnóstico é {score} de 100 ({INDICATION}): {item_scores_phrase(items)}.",
        f"Backup e ambientes: {LIVE_PHRASE}.",
    ]
    if situation == "secret":
        secrets = next(item for item in items if item["id"] == "secrets")
        parts.append(secrets["why"])
        parts.append("Depois de trocar a chave, tire o valor do código e do histórico; só apagar não resolve.")
    elif situation == "waiting":
        waiting = plan[0]["waiting"]
        ident = waiting.get("id") or ""
        label = f" ({ident})" if ident else ""
        parts.append(f"Há um pedido de mudança pronto{label}, esperando a sua autorização.")
        if waiting.get("url"):
            parts.append(f"Link: `{waiting['url']}`.")
    elif situation == "improve":
        first = plan[0]["title"].lower()
        count = len(plan)
        noun = "item" if count == 1 else "itens"
        parts.append(f"O plano de melhoria tem {count} {noun}, começando por {first}.")
    else:
        parts.append("Só backup e ambientes ficaram parciais, porque pedem conferência fora do repositório.")
    return [" ".join(parts)]


def format_text(situation: str, score: int, items: list[dict[str, Any]], plan: list[dict[str, Any]]) -> str:
    """A fala pronta: corpo + o texto fixo da ação final (compose_speech do contrato)."""
    rule = speech_rule(situation)
    body = body_of(situation, score, items, plan)
    return GUARD.compose_speech(body, rule.final_action, has_pr=rule.has_pr, blocked=rule.blocked)


def diagnose(root: Path, signals: dict[str, Any]) -> dict[str, Any]:
    files = iter_files(root)
    items = [
        check_tests(root, files),
        check_dependencies(root, files),
        check_secrets(root, files),
        check_backup(root, files, signals),
        check_environments(root, files),
    ]
    for item in items:
        item["points"] = POINTS[item["status"]]
        item["points_max"] = 2
    score = score_of(items)
    plan = build_plan(items, signals)
    return {
        "score": score,
        "items": items,
        "plan": plan,
        "situation": situation_of(items, plan),
    }


def report_of(result: dict[str, Any]) -> str:
    """O checklist e o plano, fora da fala (também passam pela guarda antes de sair)."""
    lines = [f"Nota: {result['score']} de 100 ({INDICATION})"]
    for item in result["items"]:
        lines.append(
            f"- {item['title']}: {item['status']}, "
            f"{item['points']} de {item['points_max']}. {item['why']}"
        )
    if result["plan"]:
        lines.append("Plano (segredo exposto primeiro; depois, o mais perto do fim):")
        for entry in result["plan"]:
            lines.append(f"- {entry['priority']}. {entry['title']}: {entry['how'] or entry['why']}")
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
    parser = argparse.ArgumentParser(
        description="Diagnóstico periódico do projeto: nota, checklist e plano."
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
        help="imprime o diagnóstico em JSON",
    )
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
        text = format_text(result["situation"], result["score"], result["items"], result["plan"])
    except (TypeError, ValueError) as exc:
        code = getattr(exc, "code", type(exc).__name__)
        fail(f"O diagnóstico quebrou a guarda ({code}) e não foi impresso.")
    problems = GUARD.check_speech(text, has_pr=rule.has_pr, blocked=rule.blocked)
    if problems or GUARD.has_secret(text, skip_placeholders=False):
        codes = ", ".join(sorted({p.code for p in problems})) or "segredo"
        fail(f"O diagnóstico quebrou a guarda ({codes}) e não foi impresso.")
    report = report_of(result)
    # O relatório fora da fala também passa pela guarda: nada de sugerir merge nem vazar segredo.
    if GUARD.find_merge_suggestions(report) or GUARD.has_secret(report, skip_placeholders=False):
        fail("O relatório quebrou a guarda e não foi impresso.")
    if args.as_json:
        print(
            json.dumps(
                {
                    "score": result["score"],
                    "items": [
                        {
                            "id": i["id"],
                            "status": i["status"],
                            "title": i["title"],
                            "why": i["why"],
                            "how": i["how"],
                            "points": i["points"],
                            "points_max": i["points_max"],
                        }
                        for i in result["items"]
                    ],
                    "plan": result["plan"],
                    "situation": result["situation"],
                    "final_action_id": rule.final_action.value,
                    "final_action": GUARD.final_action_text(rule.final_action),
                    "text": text,
                },
                ensure_ascii=False,
            )
        )
    else:
        print(report)
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
