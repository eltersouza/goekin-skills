#!/usr/bin/env python3
"""Confere se uma explicação leiga da goekin-explain cumpre o contrato.

Regras: até 5 frases, sem jargão da tabela, e a última frase é a única próxima ação.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
EXAMPLES_PATH = SKILL_DIR / "references" / "examples.md"
JARGON_PATH = SKILL_DIR / "references" / "jargon.md"

ABBREVIATIONS = (
    "p.ex.",
    "ex.",
    "Sr.",
    "Sra.",
    "Dr.",
    "Dra.",
    "Prof.",
    "nº",
    "n.º",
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
    "autorise ",
    "aceite ",
    "recuse ",
    "escolha ",
)

MULTI_ACTION_MARKERS = (
    " e também ",
    " e tambem ",
    " primeiro ",
    " depois,",
    " em seguida ",
)


@dataclass(frozen=True)
class Example:
    slug: str
    kind: str
    artifact: str
    explanation: str


@dataclass(frozen=True)
class Finding:
    rule: str
    detail: str


def _protect(text: str) -> tuple[str, dict[str, str]]:
    mapping: dict[str, str] = {}
    protected = text
    for i, abbr in enumerate(ABBREVIATIONS):
        token = f"«ABBR{i}»"
        mapping[token] = abbr
        protected = re.sub(re.escape(abbr), token, protected, flags=re.IGNORECASE)
    def repl_decimal(match: re.Match[str]) -> str:
        token = f"«DEC{len(mapping)}»"
        mapping[token] = match.group(0)
        return token
    protected = re.sub(r"\d+[.,]\d+", repl_decimal, protected)
    return protected, mapping


def _restore(text: str, mapping: dict[str, str]) -> str:
    for token, original in mapping.items():
        text = text.replace(token, original)
    return text


def split_sentences(text: str) -> list[str]:
    compact = re.sub(r"\s+", " ", text.strip())
    if not compact:
        return []
    protected, mapping = _protect(compact)
    pieces = re.split(r"(?<=[.!?])\s+", protected)
    sentences = [_restore(piece, mapping).strip() for piece in pieces if piece.strip()]
    return sentences


def load_jargon_terms(path: Path = JARGON_PATH) -> list[str]:
    terms: list[str] = []
    in_table = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| Não use |"):
            in_table = True
            continue
        if in_table and line.startswith("|---"):
            continue
        if in_table and line.startswith("|"):
            cell = line.split("|")[1].strip()
            for raw in cell.split(","):
                term = raw.strip()
                if term:
                    terms.append(term)
        elif in_table and line.strip() == "":
            break
    return terms


def _term_pattern(term: str) -> re.Pattern[str]:
    escaped = re.escape(term)
    if " " in term or "-" in term:
        return re.compile(escaped, re.IGNORECASE)
    if term.isupper() or len(term) <= 3:
        return re.compile(rf"\b{escaped}\b")
    return re.compile(rf"\b{escaped}\b", re.IGNORECASE)


def find_jargon(text: str, terms: list[str] | None = None) -> list[str]:
    terms = terms if terms is not None else load_jargon_terms()
    found: list[str] = []
    seen: set[str] = set()
    for term in terms:
        if _term_pattern(term).search(text) and term.lower() not in seen:
            found.append(term)
            seen.add(term.lower())
    return found


def check_explanation(text: str, terms: list[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    body = text.strip()
    if not body:
        return [Finding("vazio", "A explicação está vazia.")]

    if re.search(r"(?m)^(?:[-*] |\d+\. )", body) or "|" in body and "---" in body:
        findings.append(Finding("formato", "A explicação leiga não deve trazer lista ou tabela."))

    sentences = split_sentences(body)
    if len(sentences) < 2:
        findings.append(
            Finding(
                "frases",
                f"A explicação precisa de pelo menos 2 frases (o que aconteceu e o que fazer). Achadas: {len(sentences)}.",
            )
        )
    if len(sentences) > 5:
        findings.append(
            Finding(
                "frases",
                f"A explicação tem até 5 frases. Achadas: {len(sentences)}.",
            )
        )

    jargon = find_jargon(body, terms)
    if jargon:
        findings.append(
            Finding("jargao", "Jargão encontrado: " + ", ".join(jargon) + ".")
        )

    if sentences:
        last = sentences[-1]
        last_norm = last.lower()
        if not any(last_norm.startswith(start) for start in ACTION_STARTS):
            findings.append(
                Finding(
                    "acao",
                    "A última frase deve ser a única próxima ação, começando com um verbo endereçado à pessoa (Pode, Peça, Decida...).",
                )
            )
        lowered_all_but_last = " ".join(sentences[:-1]).lower()
        if any(lowered_all_but_last.startswith(start) or f". {start}" in f". {lowered_all_but_last}" for start in ACTION_STARTS):
            # also flag if an earlier sentence starts with an action verb
            earlier_actions = [s for s in sentences[:-1] if s.lower().startswith(ACTION_STARTS)]
            if earlier_actions:
                findings.append(
                    Finding(
                        "acao",
                        "A ação deve aparecer só na última frase. Ação antecipada: " + earlier_actions[0],
                    )
                )
        for marker in MULTI_ACTION_MARKERS:
            if marker in last_norm:
                findings.append(
                    Finding("acao", f"A última frase parece pedir mais de uma ação ({marker.strip()}).")
                )
                break
        if re.search(r"\bou\b", last_norm) and re.search(
            r"\b(pode|peça|peca|decida|autorize|mande|diga|escolha)\b.*\bou\b.*\b(pode|peça|peca|decida|autorize|mande|diga|escolha|aumente|espere)\b",
            last_norm,
        ):
            findings.append(Finding("acao", "A última frase oferece um menu de ações; deixe só uma."))

    return findings


def parse_examples(path: Path = EXAMPLES_PATH) -> list[Example]:
    text = path.read_text(encoding="utf-8")
    chunks = re.split(r"(?m)^## ", text)
    examples: list[Example] = []
    for chunk in chunks[1:]:
        lines = chunk.splitlines()
        slug = lines[0].strip()
        body = "\n".join(lines[1:])
        if "### Explicação" not in body or "### Artefato" not in body:
            raise ValueError(f"Exemplo {slug!r} precisa de Artefato e Explicação.")
        artifact, explanation = body.split("### Explicação", 1)
        artifact = artifact.split("### Artefato", 1)[1].strip()
        explanation = explanation.strip()
        if slug.startswith("issue-"):
            kind = "issue"
        elif slug.startswith("pr-"):
            kind = "pr"
        elif slug.startswith("veredito-"):
            kind = "veredito"
        elif slug.startswith("ciclo-"):
            kind = "ciclo"
        else:
            raise ValueError(
                f"Exemplo {slug!r}: o nome deve começar com issue-, pr-, veredito- ou ciclo-."
            )
        examples.append(Example(slug=slug, kind=kind, artifact=artifact, explanation=explanation))
    return examples


def check_examples(path: Path = EXAMPLES_PATH) -> list[str]:
    terms = load_jargon_terms()
    examples = parse_examples(path)
    errors: list[str] = []
    kinds = {example.kind for example in examples}
    missing = {"issue", "pr", "veredito", "ciclo"} - kinds
    if missing:
        errors.append("Faltam exemplos dos tipos: " + ", ".join(sorted(missing)) + ".")
    for example in examples:
        findings = check_explanation(example.explanation, terms)
        for finding in findings:
            errors.append(f"{example.slug} ({finding.rule}): {finding.detail}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Confere as explicações canônicas da goekin-explain.")
    parser.add_argument(
        "--examples",
        type=Path,
        default=EXAMPLES_PATH,
        help="Arquivo de exemplos (padrão: references/examples.md).",
    )
    args = parser.parse_args(argv)
    try:
        errors = check_examples(args.examples)
    except ValueError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    if errors:
        for error in errors:
            print(f"erro: {error}", file=sys.stderr)
        return 1
    examples = parse_examples(args.examples)
    print(f"ok: {len(examples)} exemplos no contrato")
    return 0


if __name__ == "__main__":
    sys.exit(main())
