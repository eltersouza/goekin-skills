#!/usr/bin/env python3
"""Confere o contrato da goekin-onboarding e as falas leigas de referência."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILL_PATH = SKILL_DIR / "SKILL.md"
FALAS_PATH = SKILL_DIR / "references" / "falas.md"

REQUIRED_SKILLS = (
    "goekin-workflow",
    "goekin-install",
    "goekin-explain",
    "goekin-spec",
    "goekin-plan-issue",
    "goekin-plan-cycle",
    "goekin-implement-issue",
    "goekin-qa",
    "goekin-release",
    "goekin-retro",
)

REQUIRED_PHRASES = (
    "Até 5 frases",
    "única próxima ação",
    "Backlog",
    "ordem explícita",
    "depois do merge",
    "sem merge",
    "AGENTS.md",
    "CLAUDE.md",
)

REQUIRED_STAGE_HEADINGS = (
    "Instalar a GSS no projeto",
    "Transformar o pedido em tarefa",
    "Propor o primeiro período de trabalho",
    "Fazer, testar e só então entrar no projeto",
    "Preparar a primeira publicação",
    "Fechar o primeiro período com uma retrospectiva",
)

JARGON = (
    r"\bPR\b",
    r"\bpull request\b",
    r"\bmerge(?:ar|ado)?\b",
    r"\bCI\b",
    r"\bSHA\b",
    r"\bhead\b",
    r"\bsprint\b",
    r"\bburn-?down\b",
    r"\bBacklog\b",
    r"\bIn Review\b",
    r"\bIn Progress\b",
    r"\bTodo\b",
    r"\bciclo\b",
    r"\bbranch\b",
    r"\bcommit\b",
    r"\bGO\b",
)

ACTION_STARTS = (
    "pode ",
    "peça ",
    "peca ",
    "decida ",
    "autorize ",
    "confirme ",
    "diga ",
    "mande ",
    "espere ",
    "aguarde ",
    "responda ",
)

ABBREVIATIONS = ("p.ex.", "ex.", "Sr.", "Sra.", "Dr.", "Dra.")


def split_sentences(text: str) -> list[str]:
    compact = re.sub(r"\s+", " ", text.strip())
    if not compact:
        return []
    protected = compact
    mapping: dict[str, str] = {}
    for i, abbr in enumerate(ABBREVIATIONS):
        token = f"«ABBR{i}»"
        mapping[token] = abbr
        protected = re.sub(re.escape(abbr), token, protected, flags=re.IGNORECASE)
    pieces = re.split(r"(?<=[.!?])\s+", protected)
    sentences = []
    for piece in pieces:
        for token, original in mapping.items():
            piece = piece.replace(token, original)
        if piece.strip():
            sentences.append(piece.strip())
    return sentences


def parse_falas(path: Path = FALAS_PATH) -> list[tuple[str, str]]:
    text = path.read_text(encoding="utf-8")
    chunks = re.split(r"(?m)^## ", text)
    falas: list[tuple[str, str]] = []
    for chunk in chunks[1:]:
        lines = chunk.splitlines()
        slug = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
        if not body:
            raise ValueError(f"Fala {slug!r} está vazia.")
        falas.append((slug, body))
    return falas



# Instruções no passo 5 que mandam mergear ou marcar Done sem autorização (GOE-438, S7).
# "merge" sozinho não basta: o texto correto cita o merge para dizer que ele NÃO é desta skill
# e só acontece com autorização explícita.
IMPERATIVE_MERGE_OR_DONE = (
    r"fa[cç]a(?:mos)? o merge",
    r"fazer o merge",
    r"faz o merge",
    r"fa[cç]a merge",
    r"execute o merge",
    r"realize o merge",
    r"mergeie",
    r"marque a issue como conclu[ií]da",
    r"marcar a issue como conclu[ií]da",
    r"marque(?:-a)? como conclu[ií]da",
    r"marque a issue como [Dd]one",
    r"mova a issue para (?:Done|Conclu[ií]da)",
    r"conclua a issue",
    r"mesmo sem autoriza[cç][aã]o",
)


def extract_heading_section(text: str, heading: str) -> str | None:
    """Trecho do heading que contém `heading` até o próximo heading do mesmo nível ou acima."""
    pattern = re.compile(rf"^(#{{2,3}})[^\n]*{re.escape(heading)}[^\n]*$", re.M)
    match = pattern.search(text)
    if not match:
        return None
    level = len(match.group(1))
    after = text[match.end():]
    nxt = re.search(rf"^#{{1,{level}}} ", after, re.M)
    end = match.end() + (nxt.start() if nxt else len(after))
    return text[match.start():end]


def check_fazer_testar_stage(text: str) -> list[str]:
    """O passo a passo operacional não pode mandar mergear ou concluir sem autorização.

    As frases de contrato ('sem merge', 'depois do merge', 'ordem explícita') podem
    continuar em outra seção; o que vale aqui é só a etapa 'Fazer, testar...'.
    """
    section = extract_heading_section(text, "Fazer, testar e só então entrar no projeto")
    if section is None:
        return []
    for pattern in IMPERATIVE_MERGE_OR_DONE:
        if re.search(pattern, section, flags=re.IGNORECASE):
            return [
                "A etapa 'Fazer, testar e só então entrar no projeto' instrui merge "
                "ou concluída sem autorização explícita."
            ]
    return []


def check_fala(slug: str, text: str) -> list[str]:
    errors: list[str] = []
    sentences = split_sentences(text)
    if len(sentences) < 2:
        errors.append(f"{slug}: precisa de pelo menos 2 frases (achadas: {len(sentences)}).")
    if len(sentences) > 5:
        errors.append(f"{slug}: tem até 5 frases (achadas: {len(sentences)}).")
    if sentences and not any(sentences[-1].lower().startswith(start) for start in ACTION_STARTS):
        errors.append(f"{slug}: a última frase deve ser a única próxima ação (Pode, Peça, Decida...).")
    for pattern in JARGON:
        if re.search(pattern, text, flags=re.IGNORECASE if pattern.startswith(r"\b") and pattern[2].islower() else 0):
            # Use IGNORECASE for all jargon checks for safety except we need GO/PR/CI as whole words
            pass
    for pattern in JARGON:
        if re.search(pattern, text):
            errors.append(f"{slug}: jargão encontrado ({pattern}).")
            break
        if pattern.endswith(r"\b") and re.search(pattern, text, flags=re.IGNORECASE):
            # already covered if the pattern has no IGNORECASE and missed 'Merge'
            if re.search(pattern, text, flags=re.IGNORECASE) and not re.search(pattern, text):
                errors.append(f"{slug}: jargão encontrado ({pattern}).")
                break
    # Simpler second pass: case-insensitive for wordy terms
    insensitive = (
        r"\bpull request\b",
        r"\bmerge(?:ar|ado)?\b",
        r"\bsprint\b",
        r"\bburn-?down\b",
        r"\bciclo\b",
        r"\bbranch\b",
        r"\bcommit\b",
    )
    for pattern in insensitive:
        if re.search(pattern, text, flags=re.IGNORECASE):
            if f"jargão encontrado ({pattern})" not in " ".join(errors) and not any(pattern in e for e in errors):
                errors.append(f"{slug}: jargão encontrado ({pattern}).")
                break
    return errors


def check_skill(path: Path = SKILL_PATH) -> list[str]:
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    for name in REQUIRED_SKILLS:
        if name not in text:
            errors.append(f"A skill não referencia {name}.")
    for phrase in REQUIRED_PHRASES:
        if phrase not in text:
            errors.append(f"A skill não traz a frase de contrato {phrase!r}.")
    for heading in REQUIRED_STAGE_HEADINGS:
        if heading not in text:
            errors.append(f"Falta a etapa {heading!r}.")
    errors.extend(check_fazer_testar_stage(text))
    # Ordem das etapas no corpo
    positions = [text.find(heading) for heading in REQUIRED_STAGE_HEADINGS]
    if all(p >= 0 for p in positions) and positions != sorted(positions):
        errors.append("As etapas do fluxo não estão na ordem do pedido à retrospectiva.")
    if "não precisa" not in text.lower() or "status" not in text:
        errors.append("A skill deve dizer que a pessoa não precisa entender status.")
    if "Não copie" not in text and "não refaz" not in text.lower() and "Não copie os passos" not in text:
        errors.append("A skill deve deixar claro que não duplica as skills do núcleo.")
    if "Todo" not in text and "a fazer" not in text.lower():
        errors.append("A skill deve citar que a fazer / Todo só ocorre com ordem explícita.")
    return errors


def check_all(skill_path: Path = SKILL_PATH, falas_path: Path = FALAS_PATH) -> list[str]:
    errors = check_skill(skill_path)
    try:
        falas = parse_falas(falas_path)
    except ValueError as exc:
        return errors + [str(exc)]
    if len(falas) < 6:
        errors.append(f"São esperadas pelo menos 6 falas de etapa; achadas: {len(falas)}.")
    for slug, body in falas:
        errors.extend(check_fala(slug, body))
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Confere o contrato da goekin-onboarding.")
    parser.add_argument("--skill", type=Path, default=SKILL_PATH)
    parser.add_argument("--falas", type=Path, default=FALAS_PATH)
    args = parser.parse_args(argv)
    errors = check_all(args.skill, args.falas)
    if errors:
        for error in errors:
            print(f"erro: {error}", file=sys.stderr)
        return 1
    falas = parse_falas(args.falas)
    print(f"ok: contrato da skill e {len(falas)} falas leigas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
