#!/usr/bin/env python3
"""Parecer binário (pode / ainda não) a partir dos três resultados.

Só lê as entradas e escreve no stdout. Não grava arquivo, não chama git
nem gh. A fala passa pela guarda do contrato gss-guard/1: com "Pode", a
última frase é "revise e dê o GO"; com "Ainda não", é a correção.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REVIEW_OK = "pode_seguir_para_qa"
REVIEW_NO = "precisa_de_ajustes"
REVIEW_PEND = "pendente"
REVIEW_VALUES = (REVIEW_OK, REVIEW_NO, REVIEW_PEND)

QA_OK = "aprovado"
QA_OK_RES = "aprovado_com_ressalvas"
QA_NO = "reprovado"
QA_PEND = "pendente"
QA_VALUES = (QA_OK, QA_OK_RES, QA_NO, QA_PEND)

GR_OK = "ok"
GR_BLOCK = "bloqueado"
GR_PEND = "pendente"
GR_VALUES = (GR_OK, GR_BLOCK, GR_PEND)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gss_guard_loader import get_guard  # noqa: E402  (contrato gss-guard/1, com fallback)

GUARD = get_guard()
GO_CLOSING = "Revise e dê o GO, se concordar."
MAX_CITED = 200


def fail(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def redact(text: str) -> str:
    """Redação de segredos pelo contrato gss-guard/1 (ou pelo fallback, que redige mais)."""
    return GUARD.module.redact(text)


def cite(text: str) -> str:
    """Texto vindo de fora (motivo da checagem, notas do teste) pronto para entrar na fala.

    Uma linha só, sem segredo, curto, e nunca uma sugestão de juntar a mudança ao
    projeto: se sugerir, não é citado.
    """
    one_line = " ".join(redact(str(text or "")).split())
    if len(one_line) > MAX_CITED:
        one_line = one_line[: MAX_CITED - 1].rstrip() + "…"
    if not re.sub(r"\[REDACTED:[a-z_]+\]", "", one_line).strip(" .,;:"):
        return ""
    if GUARD.module.find_merge_suggestions(one_line):
        return ""
    return one_line.rstrip(".")


def load_guardrails(path: Path | None, status: str | None) -> tuple[str, str]:
    if path is not None and status is not None:
        fail("Use --guardrails ou --guardrails-status, não os dois.")
    if status is not None:
        if status not in GR_VALUES:
            fail(
                "Valor inválido em --guardrails-status. "
                "Use ok, bloqueado ou pendente."
            )
        return status, ""
    if path is None:
        return GR_PEND, ""
    if not path.is_file():
        fail(
            "Não encontrei o relatório da checagem automática. "
            "Passe um arquivo JSON válido ou --guardrails-status pendente."
        )
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        fail(
            "O relatório da checagem automática está inválido. "
            "Passe um JSON com o campo blocked."
        )
    if not isinstance(data, dict) or "blocked" not in data:
        fail(
            "O relatório da checagem automática está inválido: "
            "falta o campo blocked."
        )
    if data["blocked"]:
        why = ""
        findings = data.get("findings") or []
        if isinstance(findings, list) and findings and isinstance(findings[0], dict):
            why = cite(findings[0].get("why") or "")
        return GR_BLOCK, why
    return GR_OK, ""


def join_pt(parts: list[str]) -> str:
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} e {parts[1]}"
    return f"{', '.join(parts[:-1])} e {parts[-1]}"


def decide(
    review: str, qa: str, gr_status: str, gr_why: str, qa_notes: str = ""
) -> tuple[str, str, str]:
    if gr_status == GR_BLOCK:
        reason = "a checagem automática encontrou um risco"
        if gr_why:
            reason = f"a checagem automática encontrou um risco ({gr_why})"
        action = (
            "Peça para corrigir o que a checagem apontou e repetir a verificação."
        )
        return "ainda_nao", reason, action
    if qa == QA_NO:
        return (
            "ainda_nao",
            "o teste reprovou a entrega",
            "Peça para corrigir o que o teste apontou e repetir a verificação.",
        )
    if review == REVIEW_NO:
        return (
            "ainda_nao",
            "a revisão pediu ajustes",
            "Peça para fazer os ajustes da revisão e pedir uma nova olhada.",
        )
    missing: list[str] = []
    if review == REVIEW_PEND:
        missing.append("a revisão")
    if qa == QA_PEND:
        missing.append("o teste")
    if gr_status == GR_PEND:
        missing.append("a checagem automática")
    if missing:
        return (
            "ainda_nao",
            f"falta {join_pt(missing)}",
            "Peça para completar o que falta antes de decidir.",
        )
    reason = "a revisão, o teste e a checagem automática estão de acordo"
    if qa == QA_OK_RES:
        reason += ", com observações que não bloqueiam"
        if qa_notes:
            reason += f" (notas do teste: {qa_notes})"
    return ("pode", reason, GO_CLOSING)


def format_text(verdict: str, reason: str, action: str) -> str:
    label = "Pode" if verdict == "pode" else "Ainda não"
    return f"{label}: {reason}. {action}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Junta os três pareceres e diz se a mudança está pronta para o GO."
        )
    )
    parser.add_argument(
        "--review",
        required=True,
        help="pode_seguir_para_qa, precisa_de_ajustes ou pendente",
    )
    parser.add_argument(
        "--qa",
        required=True,
        help="aprovado, aprovado_com_ressalvas, reprovado ou pendente",
    )
    parser.add_argument(
        "--guardrails",
        type=Path,
        default=None,
        help="JSON no contrato da goekin-guardrails (campo blocked)",
    )
    parser.add_argument(
        "--guardrails-status",
        default=None,
        help="ok, bloqueado ou pendente, quando não houver arquivo",
    )
    parser.add_argument(
        "--qa-notes",
        default="",
        help="as observações do teste aprovado com ressalvas, para citar no parecer",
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
    if args.review not in REVIEW_VALUES:
        fail(
            "Valor inválido em --review. "
            "Use pode_seguir_para_qa, precisa_de_ajustes ou pendente."
        )
    if args.qa not in QA_VALUES:
        fail(
            "Valor inválido em --qa. "
            "Use aprovado, aprovado_com_ressalvas, reprovado ou pendente."
        )
    gr_status, gr_why = load_guardrails(args.guardrails, args.guardrails_status)
    notes = cite(args.qa_notes) if args.qa == QA_OK_RES else ""
    verdict, reason, action = decide(args.review, args.qa, gr_status, gr_why, notes)
    text = format_text(verdict, reason, action)
    GUARD.warn_once()
    problems = GUARD.module.check_speech(text, has_pr=True, blocked=verdict != "pode")
    if problems or GUARD.module.has_secret(text, skip_placeholders=False):
        codes = ", ".join(sorted({p.code for p in problems})) or "segredo"
        fail(f"O parecer quebrou a guarda ({codes}) e não foi impresso.")
    if args.as_json:
        print(
            json.dumps(
                {
                    "verdict": verdict,
                    "reason": reason,
                    "action": action,
                    "text": text,
                },
                ensure_ascii=False,
            )
        )
    else:
        print(text)
    return 0 if verdict == "pode" else 2


if __name__ == "__main__":
    raise SystemExit(main())
