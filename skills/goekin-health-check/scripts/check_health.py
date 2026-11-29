#!/usr/bin/env python3
"""Diagnóstico periódico do projeto: nota, checklist e plano.

Só lê o recorte e escreve no stdout. Não grava arquivo, não chama git
nem gh, não faz pedido de rede e não usa variável de ambiente para
se autenticar.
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


def line_of(text: str, index: int) -> int:
    return text[:index].count("\n") + 1


def check_secrets(root: Path, files: list[Path]) -> dict[str, Any]:
    hits: list[str] = []
    for path in files:
        if path.suffix in {".lock", ".map", ".min.js", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf"}:
            continue
        if path.name in LOCKFILES:
            continue
        text = read_text(path)
        if not text:
            continue
        for label, pattern in SECRET_PATTERNS:
            found = False
            for match in pattern.finditer(text):
                if looks_placeholder(match.group(0)):
                    continue
                place = rel(root, path)
                hits.append(f"{place}, linha {line_of(text, match.start())} ({label})")
                found = True
                break
            if found:
                break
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
            where = f" em {rel(root, mentions[0])}"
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
                f"Há um arquivo de ambiente no recorte ({rel(root, committed_env[0])}) "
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
                "id": str(waiting.get("id") or ""),
                "url": str(waiting.get("url") or "") or None,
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
    for index, item in enumerate(items):
        name = item["title"] if index == 0 else item["title"].lower()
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


def format_text(
    score: int,
    items: list[dict[str, Any]],
    plan: list[dict[str, Any]],
) -> str:
    head = (
        f"A nota deste diagnóstico é {score} de 100 ({INDICATION}). "
        f"{item_scores_phrase(items)}. "
        f"Backup e ambientes: {LIVE_PHRASE}."
    )
    secrets = next((item for item in items if item["id"] == "secrets" and item["status"] != "ok"), None)
    if secrets:
        return (
            f"{head} "
            f"{secrets['why']} "
            "Peça a ela que troque a chave primeiro e depois tire do código e do histórico; "
            "só apagar não resolve."
        )
    first = plan[0] if plan else None
    if first and first.get("waiting") and first["id"] != "secrets":
        ident = first["waiting"].get("id") or "o pedido"
        url = first["waiting"].get("url") or ""
        link = f" {url}" if url else ""
        return (
            f"{head} "
            f"Há um pedido de mudança já pronto ({ident}), esperando a autorização da pessoa. "
            f"Revise o pedido de mudança e dê o GO se concordar:{link}"
        ).strip()
    if plan and not only_unverified_live(items, plan):
        return (
            f"{head} "
            "Peça o ok dela para anotar no Backlog o que ela escolher; essa decisão é só dela."
        )
    return f"{head} Pode repetir este diagnóstico na próxima rotina."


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
        "text": format_text(score, items, plan),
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
                    "text": result["text"],
                },
                ensure_ascii=False,
            )
        )
    else:
        print(f"Nota: {result['score']} de 100 ({INDICATION})")
        for item in result["items"]:
            print(
                f"- {item['title']}: {item['status']}, "
                f"{item['points']} de {item['points_max']}. {item['why']}"
            )
        if result["plan"]:
            print("Plano (segredo exposto primeiro; depois, o mais perto do fim):")
            for entry in result["plan"]:
                print(f"- {entry['priority']}. {entry['title']}: {entry['how'] or entry['why']}")
        print(result["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
