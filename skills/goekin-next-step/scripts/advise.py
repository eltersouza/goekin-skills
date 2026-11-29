#!/usr/bin/env python3
"""Indica a próxima ação no board, uma só, com o motivo.

Só lê o retrato em JSON e escreve no stdout. Não grava arquivo, não
chama git nem gh, e não move issue por conta própria. A fala passa pela
guarda do contrato gss-guard/1: com o pedido de mudança esperando o GO, a
última frase é "revise e dê o GO"; com bloqueio, é a correção.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gss_guard_loader import get_guard  # noqa: E402  (contrato gss-guard/1, com fallback)

GUARD = get_guard()
GO_CLOSING = "Revise e dê o GO no pedido de mudança, se concordar"
MAX_CITED = 120
SAFE_URL = re.compile(r"^https?://[^\s@]+$")
SAFE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9]*-\d+$")

PRIORITY_RANK = {
    "urgent": 1,
    "1": 1,
    1: 1,
    "high": 2,
    "2": 2,
    2: 2,
    "medium": 3,
    "3": 3,
    3: 3,
    "low": 4,
    "4": 4,
    4: 4,
    "none": 5,
    "0": 5,
    0: 5,
    None: 5,
}

STARTED = "started"
UNSTARTED = "unstarted"
BACKLOG = "backlog"
COMPLETED = "completed"
CANCELED = "canceled"
ACTIVE_TYPES = {STARTED, UNSTARTED, BACKLOG}

ACTIONS = (
    "continue",
    "unblock",
    "ask_authorization",
    "unblock_review",
    "start",
    "wait_review",
    "ask_to_move",
    "nothing",
)


# (tem pedido de mudança na fala, bloqueado): só o pedido pronto e livre pede o GO.
# Nos outros ramos o GO não aparece: a última frase é a próxima ação ou a correção.
SPEECH_RULES = {
    "ask_authorization": (True, False),
    "unblock_review": (True, True),
    "wait_review": (True, True),
}


def speech_rule(action: str) -> tuple[bool, bool]:
    return SPEECH_RULES.get(action, (False, True))


def redact(text: str) -> str:
    """Redação de segredos pelo contrato gss-guard/1 (ou pelo fallback, que redige mais)."""
    return GUARD.module.redact(text)


def cite(text: Any) -> str:
    """Texto do board pronto para a fala: uma linha, sem segredo, curto e sem sugerir merge."""
    one_line = " ".join(redact(str(text or "")).split())
    if len(one_line) > MAX_CITED:
        one_line = one_line[: MAX_CITED - 1].rstrip() + "…"
    if not re.sub(r"\[REDACTED:[a-z_]+\]", "", one_line).strip(" .,;:"):
        return ""
    if GUARD.module.find_merge_suggestions(one_line):
        return ""
    return re.sub(r"\.\s+", ", ", one_line.rstrip("."))


def safe_id(value: Any) -> str:
    ident = " ".join(str(value or "").split())
    return ident if SAFE_ID.match(ident) else ""


def safe_url(value: Any) -> str | None:
    url = str(value or "").strip()
    if not url or not SAFE_URL.match(url) or GUARD.module.has_secret(url, skip_placeholders=False):
        return None
    return url


def fail(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def load_board(path: Path) -> dict[str, Any]:
    if not path.is_file():
        fail(
            "Não encontrei o retrato do board. "
            "Passe um arquivo JSON válido em --board."
        )
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        fail("O retrato do board está inválido. Passe um JSON com a lista issues.")
    if not isinstance(data, dict) or "issues" not in data:
        fail("O retrato do board está inválido: falta a lista issues.")
    if not isinstance(data["issues"], list):
        fail("O retrato do board está inválido: issues precisa ser uma lista.")
    return data


def is_review(issue: dict[str, Any]) -> bool:
    if issue.get("review") is True:
        return True
    status = str(issue.get("status") or "")
    return "revis" in status.lower() or "review" in status.lower()


def is_blocked(issue: dict[str, Any]) -> bool:
    blocked = issue.get("blockedBy") or []
    return bool(blocked)


def blocker_id(issue: dict[str, Any]) -> str:
    blocked = issue.get("blockedBy") or []
    if not blocked:
        return ""
    first = blocked[0]
    if isinstance(first, dict):
        return safe_id(first.get("id") or first.get("identifier"))
    return safe_id(first)


def rank(issue: dict[str, Any]) -> tuple[int, str]:
    return (PRIORITY_RANK.get(issue.get("priority"), 5), str(issue.get("id") or ""))


def pick(issues: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not issues:
        return None
    return sorted(issues, key=rank)[0]


def classify(issue: dict[str, Any]) -> str | None:
    ident = str(issue.get("id") or "").strip()
    status_type = str(issue.get("statusType") or "").strip().lower()
    if not ident or status_type not in ACTIVE_TYPES:
        return None
    if status_type == BACKLOG:
        return "backlog"
    if status_type == UNSTARTED:
        return "todo"
    if is_review(issue):
        return "review"
    return "in_progress"


def in_period(issue: dict[str, Any], has_cycle: bool) -> bool:
    if not has_cycle:
        return True
    return bool(issue.get("inCycle"))


def decide(board: dict[str, Any]) -> dict[str, Any]:
    has_cycle = board.get("cycle") not in (None, "", False)
    buckets: dict[str, list[dict[str, Any]]] = {
        "in_progress": [],
        "review": [],
        "todo": [],
        "backlog": [],
    }
    for raw in board["issues"]:
        if not isinstance(raw, dict):
            fail("O retrato do board está inválido: cada issue precisa ser um objeto.")
        kind = classify(raw)
        if kind is None:
            continue
        buckets[kind].append(raw)

    unblocked_progress = [i for i in buckets["in_progress"] if not is_blocked(i)]
    blocked_progress = [i for i in buckets["in_progress"] if is_blocked(i)]
    waiting_go = [
        i
        for i in buckets["review"]
        if str(i.get("waiting") or "") == "authorization"
    ]
    ready = [i for i in waiting_go if not is_blocked(i)]
    ready_blocked = [i for i in waiting_go if is_blocked(i)]
    todos = [
        i
        for i in buckets["todo"]
        if in_period(i, has_cycle) and not is_blocked(i)
    ]
    blocked_todos = [
        i
        for i in buckets["todo"]
        if in_period(i, has_cycle) and is_blocked(i)
    ]
    other_review = [i for i in buckets["review"] if i not in waiting_go]

    chosen = pick(ready)
    if chosen:
        return build(
            "ask_authorization",
            chosen,
            "a revisão já está pronta e espera a sua autorização",
        )

    chosen = pick(ready_blocked)
    if chosen:
        other = blocker_id(chosen) or "outra issue"
        return build(
            "unblock_review",
            chosen,
            f"a revisão está pronta, mas o pedido de mudança espera a {other}",
        )

    chosen = pick(unblocked_progress)
    if chosen:
        return build("continue", chosen, "ela já está em andamento")

    chosen = pick(blocked_progress)
    if chosen:
        other = blocker_id(chosen) or "outra issue"
        return build(
            "unblock",
            chosen,
            f"ela está em andamento, mas espera a {other}",
        )

    chosen = pick(todos)
    if chosen:
        reason = (
            "é a de maior prioridade no período atual"
            if has_cycle
            else "é a de maior prioridade na fila"
        )
        return build("start", chosen, reason)

    chosen = pick(blocked_todos)
    if chosen:
        other = blocker_id(chosen) or "outra issue"
        return build(
            "unblock",
            chosen,
            f"ela está na fila, mas espera a {other}",
        )

    chosen = pick(other_review)
    if chosen:
        return build("wait_review", chosen, "não há outro item a fazer agora")

    chosen = pick(buckets["backlog"])
    if chosen:
        return build(
            "ask_to_move",
            chosen,
            "é a de maior prioridade no Backlog e o período atual não tem item a fazer",
        )

    return {
        "action": "nothing",
        "issue": None,
        "url": None,
        "reason": "não há item no board para indicar agora",
        "text": format_text("nothing", None, None, "não há item no board para indicar agora"),
    }


def build(action: str, issue: dict[str, Any], reason: str) -> dict[str, Any]:
    ident = safe_id(issue["id"]) or "issue indicada"
    url = safe_url(issue.get("url"))
    title = cite(issue.get("title"))
    return {
        "action": action,
        "issue": ident,
        "url": url,
        "reason": reason,
        "title": title,
        "text": format_text(action, ident, url, reason, title),
    }


def format_text(
    action: str,
    ident: str | None,
    url: str | None,
    reason: str,
    title: str = "",
) -> str:
    label = f"{ident}: {title}" if ident and title else (ident or "")

    def close(next_action: str) -> str:
        return f"{next_action}: {url}" if url else f"{next_action}."

    if action == "continue":
        return f"A {label} já está em andamento. Motivo: {reason}. " + close("Continue nela")
    if action == "unblock":
        return f"A {label} não pode seguir agora. Motivo: {reason}. " + close("Fale com quem pode liberar essa trava")
    if action == "ask_authorization":
        return f"A revisão da {label} já está pronta. Motivo: {reason}. " + close(GO_CLOSING)
    if action == "unblock_review":
        return (
            f"A revisão da {label} está pronta, mas o pedido de mudança está travado. Motivo: {reason}. "
            + close("Peça para resolver essa trava; a autorização fica para depois")
        )
    if action == "start":
        return f"A {label} é o próximo item. Motivo: {reason}. " + close("Comece por ela")
    if action == "wait_review":
        return f"A {label} está em revisão. Motivo: {reason}. " + close("Acompanhe essa revisão")
    if action == "ask_to_move":
        return (
            f"O período atual não tem item a fazer. A {label} é a de maior prioridade no Backlog. "
            + close("Peça o ok dela para mover essa issue para a fazer; mover para a fazer é decisão dela")
        )
    return (
        "Não há item no board para indicar agora. "
        "Se precisar de uma issue nova, peça o ok da pessoa e crie só em Backlog, "
        "sem período de trabalho."
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Indica a próxima ação no board, uma só, com o motivo."
    )
    parser.add_argument(
        "--board",
        type=Path,
        required=True,
        help="retrato do board em JSON (só leitura)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="imprime a decisão em JSON",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = decide(load_board(args.board))
    GUARD.warn_once()
    has_pr, blocked = speech_rule(result["action"])
    problems = GUARD.module.check_speech(result["text"], has_pr=has_pr, blocked=blocked)
    if problems or GUARD.module.has_secret(result["text"], skip_placeholders=False):
        codes = ", ".join(sorted({p.code for p in problems})) or "segredo"
        fail(f"A indicação quebrou a guarda ({codes}) e não foi impressa.")
    if args.as_json:
        payload = {
            "action": result["action"],
            "issue": result["issue"],
            "url": result["url"],
            "reason": result["reason"],
            "text": result["text"],
        }
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(result["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
