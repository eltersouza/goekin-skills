#!/usr/bin/env python3
"""Indica a próxima ação no board, uma só, com o motivo.

Só lê o retrato em JSON e escreve no stdout. Não grava arquivo, não
chama git nem gh, e não move issue por conta própria.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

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
    "start",
    "wait_review",
    "ask_to_move",
    "nothing",
)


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
        return str(first.get("id") or first.get("identifier") or "")
    return str(first)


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
    ready = [
        i
        for i in buckets["review"]
        if str(i.get("waiting") or "") == "authorization"
    ]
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
    other_review = [i for i in buckets["review"] if i not in ready]

    chosen = pick(ready)
    if chosen:
        return build(
            "ask_authorization",
            chosen,
            "a revisão já está pronta e espera a sua autorização",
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

    chosen = pick(other_review) or pick(ready)
    if chosen:
        return build("wait_review", chosen, "não há outro item a fazer agora")

    chosen = pick(buckets["backlog"])
    if chosen:
        return build(
            "ask_to_move",
            chosen,
            "é a de maior prioridade no Backlog, e o período atual não tem item a fazer",
        )

    return {
        "action": "nothing",
        "issue": None,
        "url": None,
        "reason": "não há item no board para indicar agora",
        "text": format_text("nothing", None, None, "não há item no board para indicar agora"),
    }


def build(action: str, issue: dict[str, Any], reason: str) -> dict[str, Any]:
    ident = str(issue["id"])
    url = str(issue.get("url") or "").strip() or None
    return {
        "action": action,
        "issue": ident,
        "url": url,
        "reason": reason,
        "title": str(issue.get("title") or "").strip(),
        "text": format_text(action, ident, url, reason, str(issue.get("title") or "").strip()),
    }


def format_text(
    action: str,
    ident: str | None,
    url: str | None,
    reason: str,
    title: str = "",
) -> str:
    label = f"{ident}: {title}" if ident and title else (ident or "")
    link = f" {url}" if url else ""
    if action == "continue":
        return (
            f"A {label} já está em andamento. Motivo: {reason}. "
            f"Continue nela:{link}"
        ).strip()
    if action == "unblock":
        return (
            f"A {label} não pode seguir agora. Motivo: {reason}. "
            f"Fale com quem pode liberar essa trava:{link}"
        ).strip()
    if action == "ask_authorization":
        return (
            f"A revisão da {label} já está pronta. Motivo: {reason}. "
            f"Revise o pedido de mudança e dê o GO se concordar:{link}"
        ).strip()
    if action == "start":
        return (
            f"A {label} é o próximo item. Motivo: {reason}. "
            f"Comece por ela:{link}"
        ).strip()
    if action == "wait_review":
        return (
            f"A {label} está em revisão. Motivo: {reason}. "
            f"Acompanhe essa revisão:{link}"
        ).strip()
    if action == "ask_to_move":
        return (
            f"O período atual não tem item a fazer. Motivo: {reason}. "
            f"Peça o ok dela para mover essa issue para a fazer; mover para a fazer é decisão dela:{link}"
        ).strip()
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
