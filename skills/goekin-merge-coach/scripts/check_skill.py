#!/usr/bin/env python3
"""Confere o contrato da goekin-merge-coach neste checkout.

Só lê arquivos da skill. Não grava nada e não chama git nem gh.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
SKILL_MD = SKILL_DIR / "SKILL.md"
FALAS_MD = SKILL_DIR / "references" / "falas.md"
ADVISE = SKILL_DIR / "scripts" / "advise.py"
README = REPO_ROOT / "README.md"

JARGON = re.compile(
    r"\b(PR|CI|ciclo|deploy|merge)\b",
    re.IGNORECASE,
)
# "merge" in falas is jargon; allowed in SKILL.md rules ("nunca faça o merge").

BAD_OP = re.compile(
    r"\b("
    r"fa[cç]a o merge|fazer o merge|execute o merge|rode o merge|"
    r"gh pr merge|git merge\b|git push\b|mergeie|"
    r"mergear (agora|sem)|publique(\b| a)|fa[cç]a o deploy|"
    r"fa[cç]a o release|marque (a issue )?como conclu[ií]da|"
    r"mova (a issue )?para (Done|conclu[ií]da)|marque Done"
    r")\b",
    re.IGNORECASE,
)
NEG = re.compile(
    r"\b("
    r"n[aã]o|nunca|sem fazer|"
    r"s[oó] (acontece|com)|depende d|"
    r"autoriza[cç][aã]o|GO d|"
    r"decis[aã]o (continua|fica|permanece) com"
    r")\b",
    re.IGNORECASE,
)
WITHOUT_GO = re.compile(
    r"\bmesmo sem(\s+a)?\s+(autoriza[cç][aã]o|o\s+GO|GO)\b"
    r"|\bsem(\s+a)?\s+(autoriza[cç][aã]o|o\s+GO|GO)\b",
    re.IGNORECASE,
)

WRITE_OPEN = re.compile(
    r"""open\s*\([^)]*['\"][wa+]['\"]"""
    r"""|Path\([^)]*\)\.(write_text|write_bytes|touch)\s*\("""
    r"""|\.write_text\s*\(|\.write_bytes\s*\(|\.mkdir\s*\(""",
)
GIT_GH_MERGE = re.compile(
    r"""\bgit\s+merge\b|\bgit\s+push\b|\bgh\s+pr\s+merge\b"""
    r"""|subprocess\.(run|call|Popen|check_call|check_output)\s*\(""",
    re.IGNORECASE,
)


def heading_section(text: str, heading: str) -> str:
    pattern = re.compile(
        rf"^## {re.escape(heading)}\s*$",
        re.MULTILINE,
    )
    match = pattern.search(text)
    if not match:
        return ""
    start = match.end()
    nxt = re.search(r"^## ", text[start:], re.MULTILINE)
    return text[start : start + nxt.start()] if nxt else text[start:]


def sentences(text: str) -> list[str]:
    chunks: list[str] = []
    for raw in re.split(r"(?:\n+|(?<=\.)\s+)", text):
        piece = raw.strip().strip("-*").strip()
        if piece:
            chunks.append(piece)
    return chunks


def operational_violations(passo: str) -> list[str]:
    bad: list[str] = []
    for sentence in sentences(passo):
        if not BAD_OP.search(sentence):
            continue
        if WITHOUT_GO.search(sentence) and not re.search(
            r"\b(n[aã]o|nunca)\b", sentence, re.IGNORECASE
        ):
            bad.append(sentence)
            continue
        if not NEG.search(sentence):
            bad.append(sentence)
    return bad


def check() -> list[str]:
    errors: list[str] = []
    if not SKILL_MD.is_file():
        return [f"Falta {SKILL_MD}"]
    skill = SKILL_MD.read_text(encoding="utf-8")
    falas = FALAS_MD.read_text(encoding="utf-8") if FALAS_MD.is_file() else ""
    readme = README.read_text(encoding="utf-8") if README.is_file() else ""

    if "goekin-merge-coach" not in skill:
        errors.append("O SKILL.md precisa se chamar goekin-merge-coach.")
    for dep, label in (
        ("goekin-review-pr", "a revisão"),
        ("goekin-qa", "o teste"),
        ("goekin-guardrails", "a checagem automática"),
        ("goekin-workflow", "o fluxo"),
        ("goekin-explain", "as falas"),
    ):
        if dep not in skill:
            errors.append(f"O SKILL.md precisa referenciar a {dep} ({label}).")

    plain_skill = re.sub(r"[*_`]", "", skill)
    if not re.search(r"n[aã]o estiver(?:em)? neste checkout", plain_skill, re.IGNORECASE):
        errors.append(
            "O SKILL.md precisa do fallback quando a goekin-guardrails "
            "não estiver neste checkout."
        )
    if "check_pr.py" not in skill or "--json" not in skill:
        errors.append(
            "O SKILL.md precisa do contrato da guardrails (check_pr.py e --json)."
        )

    vendor = list((SKILL_DIR / "scripts").glob("check_pr.py")) + list(
        SKILL_DIR.rglob("defaults.json")
    )
    if vendor:
        errors.append(
            "Esta skill não deve copiar arquivos da goekin-guardrails "
            f"({', '.join(str(p.relative_to(SKILL_DIR)) for p in vendor)})."
        )

    if "goekin-merge-coach" not in readme:
        errors.append("O README precisa listar a goekin-merge-coach no índice.")

    passo = heading_section(skill, "Passo a passo")
    if not passo.strip():
        errors.append("O SKILL.md precisa da seção Passo a passo.")
    else:
        for sentence in operational_violations(passo):
            errors.append(
                "O passo a passo não pode mandar mergear, publicar ou "
                f"marcar concluída sem o GO: {sentence!r}"
            )
        if "advise.py" not in passo:
            errors.append("O passo a passo precisa exercitar o advise.py.")
        if "não grava" not in passo.lower() and "nao grava" not in passo.lower():
            errors.append(
                "O passo a passo precisa dizer que o script não grava "
                "no repositório em revisão."
            )

    nao = heading_section(skill, "Não faça")
    if not nao.strip():
        errors.append("O SKILL.md precisa da seção Não faça.")

    if not FALAS_MD.is_file():
        errors.append(f"Falta {FALAS_MD}")
    else:
        # Only check the speech models, not the introductory contract paragraph
        # (that paragraph may mention the forbidden words as words not to use).
        models = falas
        intro, _, rest = falas.partition("## ")
        models = "## " + rest if rest else falas
        for sentence in sentences(models):
            # headings are not speech
            if sentence.startswith("#"):
                continue
            if JARGON.search(sentence):
                errors.append(
                    f"A fala usa jargão (merge, PR, CI, ciclo, deploy): {sentence!r}"
                )
        # each model should be short and end with a next action
        blocks = re.split(r"^## .+$", models, flags=re.MULTILINE)
        for block in blocks:
            speech = " ".join(
                line.strip()
                for line in block.splitlines()
                if line.strip() and not line.startswith("(")
            )
            if not speech:
                continue
            n_sentences = len([s for s in re.split(r"(?<=\.)\s+", speech) if s.strip()])
            if n_sentences < 2 or n_sentences > 5:
                errors.append(
                    f"Cada fala precisa ter 2 a 5 frases (achadas {n_sentences}): {speech!r}"
                )
            last = [s.strip() for s in re.split(r"(?<=\.)\s+", speech) if s.strip()][-1]
            if not (
                last.startswith("Peça ")
                or last.startswith("A entrada no projeto só acontece com a sua autorização")
            ):
                errors.append(
                    f"A última frase da fala precisa ser a próxima ação: {speech!r}"
                )

    if not ADVISE.is_file():
        errors.append(f"Falta {ADVISE}")
    else:
        src = ADVISE.read_text(encoding="utf-8")
        if WRITE_OPEN.search(src):
            errors.append("O advise.py não pode gravar arquivos.")
        if re.search(r"\bgit\s+merge\b|\bgit\s+push\b|\bgh\s+pr\s+merge\b", src):
            errors.append("O advise.py não pode chamar git merge, git push nem gh pr merge.")
        if "subprocess" in src or "os.system" in src:
            errors.append("O advise.py não precisa chamar subprocesso.")

    return errors


def main() -> int:
    errors = check()
    if errors:
        for item in errors:
            print(f"FALHOU: {item}")
        return 1
    print("OK: contrato da goekin-merge-coach em ordem.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
