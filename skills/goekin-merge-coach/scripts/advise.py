#!/usr/bin/env python3
"""Parecer binário (pode / ainda não) a partir dos três resultados.

Só lê as entradas e escreve no stdout. Não grava arquivo, não chama git
nem gh. A fala sai do contrato gss-guard/2: o corpo é um modelo fixo e a
última frase é um texto fixo da lista fechada de ações (FinalAction), montado
por compose_speech. Com "Pode", a ação é review_and_go; com "Ainda não", é a
correção (fix ou rotate_key) ou, se falta resultado, wait.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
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
from gss_guard_loader import FALLBACK_WARNING, get_guard  # noqa: E402  (gss-guard/2, com fallback)

SKILLS_ROOT = Path(__file__).resolve().parents[2]
GUARD, IS_FALLBACK = get_guard(SKILLS_ROOT)
A = GUARD.FinalAction
MAX_CITED = 200
# O GO só aparece no texto fixo de review_and_go; citação com GO não entra no corpo.
GO_WORD = re.compile(r"\bgo\b", re.IGNORECASE)


@dataclass(frozen=True)
class Decision:
    verdict: str  # "pode" | "ainda_nao"
    reason: str
    action: Any  # membro de GUARD.FinalAction, nunca texto
    has_pr: bool  # para a guarda: há proposta pronta para o GO
    blocked: bool


def fail(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def redact(text: str) -> str:
    """Redação de segredos pelo contrato gss-guard/2 (ou pelo fallback, que redige mais)."""
    return GUARD.redact(text)


def cite(text: str) -> str:
    """Texto vindo de fora (motivo da checagem, notas do teste) pronto para entrar na fala.

    Uma linha só, sem segredo, curto, sem o GO e nunca uma sugestão de juntar a
    mudança ao projeto: se sugerir, não é citado.
    """
    one_line = " ".join(redact(str(text or "")).split())
    if len(one_line) > MAX_CITED:
        one_line = one_line[: MAX_CITED - 1].rstrip() + "…"
    if not re.sub(r"\[REDACTED:[a-z_]+\]", "", one_line).strip(" .,;:"):
        return ""
    if GUARD.find_merge_suggestions(one_line) or GO_WORD.search(one_line):
        return ""
    return one_line.rstrip(".")


def load_guardrails(path: Path | None, status: str | None) -> tuple[str, str, bool]:
    """(estado, motivo citável, se o bloqueio mais urgente é segredo)."""
    if path is not None and status is not None:
        fail("Use --guardrails ou --guardrails-status, não os dois.")
    if status is not None:
        if status not in GR_VALUES:
            fail(
                "Valor inválido em --guardrails-status. "
                "Use ok, bloqueado ou pendente."
            )
        return status, "", False
    if path is None:
        return GR_PEND, "", False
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
        secret = data.get("next_action_id") == "rotate_key"
        findings = data.get("findings") or []
        if isinstance(findings, list):
            secret = secret or any(isinstance(f, dict) and f.get("check") == "secrets" for f in findings)
        if isinstance(findings, list) and findings and isinstance(findings[0], dict):
            why = cite(findings[0].get("why") or "")
        return GR_BLOCK, why, secret
    return GR_OK, "", False


def join_pt(parts: list[str]) -> str:
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} e {parts[1]}"
    return f"{', '.join(parts[:-1])} e {parts[-1]}"


def decide(
    review: str, qa: str, gr_status: str, gr_why: str, qa_notes: str = "", gr_secret: bool = False
) -> Decision:
    """O parecer e a ação final, sempre da lista fechada. A prioridade do motivo é fixa."""
    if gr_status == GR_BLOCK:
        reason = "a checagem automática encontrou um risco"
        if gr_why:
            reason = f"a checagem automática encontrou um risco ({gr_why})"
        action = A.ROTATE_KEY if gr_secret else A.FIX
        return Decision("ainda_nao", reason, action, True, True)
    if qa == QA_NO:
        return Decision("ainda_nao", "o teste reprovou a entrega", A.FIX, True, True)
    if review == REVIEW_NO:
        return Decision("ainda_nao", "a revisão pediu ajustes", A.FIX, True, True)
    missing: list[str] = []
    if review == REVIEW_PEND:
        missing.append("a revisão")
    if qa == QA_PEND:
        missing.append("o teste")
    if gr_status == GR_PEND:
        missing.append("a checagem automática")
    if missing:
        # Ainda não há proposta pronta para o GO: a ação é esperar o que falta.
        return Decision("ainda_nao", f"falta {join_pt(missing)}", A.WAIT, False, False)
    reason = "a revisão, o teste e a checagem automática estão de acordo"
    if qa == QA_OK_RES:
        reason += ", com observações que não bloqueiam"
        if qa_notes:
            reason += f" (notas do teste: {qa_notes})"
    return Decision("pode", reason, A.REVIEW_AND_GO, True, False)


def body_of(decision: Decision) -> list[str]:
    """O corpo da fala: um modelo fixo com o motivo."""
    label = "Pode" if decision.verdict == "pode" else "Ainda não"
    return [f"{label}: {decision.reason}."]


def format_text(decision: Decision) -> str:
    """A fala pronta: corpo + o texto fixo da ação (compose_speech do contrato)."""
    return GUARD.compose_speech(body_of(decision), decision.action, has_pr=decision.has_pr, blocked=decision.blocked)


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
    gr_status, gr_why, gr_secret = load_guardrails(args.guardrails, args.guardrails_status)
    notes = cite(args.qa_notes) if args.qa == QA_OK_RES else ""
    decision = decide(args.review, args.qa, gr_status, gr_why, notes, gr_secret)
    if IS_FALLBACK:
        print(FALLBACK_WARNING, file=sys.stderr)
    try:
        text = format_text(decision)
    except (TypeError, ValueError) as exc:
        code = getattr(exc, "code", type(exc).__name__)
        fail(f"O parecer quebrou a guarda ({code}) e não foi impresso.")
    problems = GUARD.check_speech(text, has_pr=decision.has_pr, blocked=decision.blocked)
    if problems or GUARD.has_secret(text, skip_placeholders=False):
        codes = ", ".join(sorted({p.code for p in problems})) or "segredo"
        fail(f"O parecer quebrou a guarda ({codes}) e não foi impresso.")
    if args.as_json:
        print(
            json.dumps(
                {
                    "verdict": decision.verdict,
                    "reason": decision.reason,
                    "action_id": decision.action.value,
                    "action": GUARD.final_action_text(decision.action),
                    "text": text,
                },
                ensure_ascii=False,
            )
        )
    else:
        print(text)
    return 0 if decision.verdict == "pode" else 2


if __name__ == "__main__":
    raise SystemExit(main())
