#!/usr/bin/env python3
"""Indica a próxima ação no board, uma só, com o motivo.

Só lê o retrato em JSON e escreve no stdout. Não grava arquivo, não
chama git nem gh, e não move issue por conta própria. A fala sai do
contrato gss-guard/2: o corpo é um modelo fixo e a última frase é um texto
fixo da lista fechada de ações (FinalAction), montado por compose_speech.
Só o pedido de mudança pronto e livre termina em review_and_go; com trava, a
última frase é fix; nunca o GO.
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
# O GO só aparece no texto fixo de review_and_go; título com GO não é citado.
GO_WORD = re.compile(r"\bgo\b", re.IGNORECASE)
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


# Próxima ação no board -> (ação final da lista fechada, has_pr, blocked).
# has_pr: há pedido de mudança pronto para o GO. Só ask_authorization tem.
# Com trava, a ação final é fix (nunca o GO). O nome do membro é resolvido na
# hora, em GUARD.FinalAction, para valer com o módulo e com o fallback.
FINAL_ACTIONS: dict[str, tuple[str, bool, bool]] = {
    "ask_authorization": ("REVIEW_AND_GO", True, False),
    "unblock_review": ("FIX", True, True),
    "continue": ("WAIT", False, False),
    "unblock": ("FIX", False, True),
    "start": ("WAIT", False, False),
    "wait_review": ("WAIT", False, False),
    "ask_to_move": ("ASK_OK_MOVE_TO_TODO", False, False),
    "nothing": ("ASK_OK_CREATE_BACKLOG_ISSUE", False, False),
}


# O que o próximo passo é, em palavras simples (parte fixa do corpo).
STEPS = {
    "ask_authorization": "revisar o pedido de mudança da",
    "unblock_review": "destravar o pedido de mudança da",
    "continue": "continuar a",
    "unblock": "destravar a",
    "start": "começar a",
    "wait_review": "acompanhar a revisão da",
    "ask_to_move": "trazer do Backlog a",
}


@dataclass(frozen=True)
class Speech:
    final_action: Any  # membro de GUARD.FinalAction, nunca texto
    has_pr: bool
    blocked: bool


def speech_rule(action: str) -> Speech:
    name, has_pr, blocked = FINAL_ACTIONS[action]
    return Speech(getattr(A, name), has_pr, blocked)


def redact(text: str) -> str:
    """Redação de segredos pelo contrato gss-guard/2 (ou pelo fallback, que redige mais)."""
    return GUARD.redact(text)


def cite(text: Any) -> str:
    """Texto do board pronto para a fala: uma linha, sem segredo, curto, sem o GO e sem sugerir merge."""
    one_line = " ".join(redact(str(text or "")).split())
    if len(one_line) > MAX_CITED:
        one_line = one_line[: MAX_CITED - 1].rstrip() + "…"
    if not re.sub(r"\[REDACTED:[a-z_]+\]", "", one_line).strip(" .,;:"):
        return ""
    if GUARD.find_merge_suggestions(one_line) or GO_WORD.search(one_line):
        return ""
    return re.sub(r"\.\s+", ", ", one_line.rstrip("."))


def safe_id(value: Any) -> str:
    ident = " ".join(str(value or "").split())
    return ident if SAFE_ID.match(ident) else ""


def safe_url(value: Any) -> str | None:
    url = str(value or "").strip()
    if not url or not SAFE_URL.match(url) or GUARD.has_secret(url, skip_placeholders=False):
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
        "title": "",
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
    }


def body_of(action: str, ident: str | None, url: str | None, reason: str, title: str = "") -> list[str]:
    """O corpo da fala: um modelo fixo, igual para toda ação. Sem a frase final."""
    if action == "nothing":
        return ["Não há item no board para indicar agora."]
    label = f"{ident} ({title})" if title else (ident or "issue indicada")
    parts = [f"Próximo passo: {STEPS[action]} {label}.", f"Motivo: {reason}."]
    if url:
        parts.append(f"Link: `{url}`.")
    return [" ".join(parts)]


def format_text(result: dict[str, Any]) -> str:
    """A fala pronta: corpo + o texto fixo da ação final (compose_speech do contrato)."""
    rule = speech_rule(result["action"])
    body = body_of(result["action"], result["issue"], result["url"], result["reason"], result.get("title", ""))
    return GUARD.compose_speech(body, rule.final_action, has_pr=rule.has_pr, blocked=rule.blocked)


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
    if IS_FALLBACK:
        print(FALLBACK_WARNING, file=sys.stderr)
    rule = speech_rule(result["action"])
    try:
        text = format_text(result)
    except (TypeError, ValueError) as exc:
        code = getattr(exc, "code", type(exc).__name__)
        fail(f"A indicação quebrou a guarda ({code}) e não foi impressa.")
    problems = GUARD.check_speech(text, has_pr=rule.has_pr, blocked=rule.blocked)
    if problems or GUARD.has_secret(text, skip_placeholders=False):
        codes = ", ".join(sorted({p.code for p in problems})) or "segredo"
        fail(f"A indicação quebrou a guarda ({codes}) e não foi impressa.")
    if args.as_json:
        payload = {
            "action": result["action"],
            "issue": result["issue"],
            "url": result["url"],
            "reason": result["reason"],
            "final_action_id": rule.final_action.value,
            "final_action": GUARD.final_action_text(rule.final_action),
            "text": text,
        }
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
