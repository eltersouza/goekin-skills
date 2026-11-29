#!/usr/bin/env python3
"""Confere o contrato da goekin-security-review neste checkout.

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
SCRIPT = SKILL_DIR / "scripts" / "check_security.py"
README = REPO_ROOT / "README.md"

JARGON = re.compile(r"\b(PR|CI|ciclo|deploy|merge)\b", re.IGNORECASE)

BAD_OP = re.compile(
    r"\b("
    r"fa[cç]a o merge|fazer o merge|execute o merge|rode o merge|"
    r"gh pr merge|git merge\b|git push\b|mergeie|"
    r"mergear (agora|sem)|publique(\b| a)|fa[cç]a o deploy|"
    r"fa[cç]a o release|marque (a issue )?como conclu[ií]da|"
    r"mova (a issue )?para (Done|conclu[ií]da)|marque Done|"
    r"crie (a |uma )?issue|abra (a |uma )?issue|save_issue|"
    r"mova (a issue |ela )?para a fazer|mova para Todo|"
    r"coloque (a issue |ela )?(no|num) (ciclo|per[ií]odo)|"
    r"use (uma )?chave real|fale com produ[cç][aã]o"
    r")\b",
    re.IGNORECASE,
)
NEG = re.compile(
    r"\b("
    r"n[aã]o|nunca|sem fazer|"
    r"s[oó] (acontece|com|em|vira|leitura)|depende d|"
    r"pe[cç]a (o ok|a autoriza[cç][aã]o|para)|"
    r"autoriza[cç][aã]o|GO d|ordem (expl[ií]cita|humana)|"
    r"decis[aã]o (continua|fica|permanece|é só) com"
    r")\b",
    re.IGNORECASE,
)
WITHOUT_GO = re.compile(
    r"\bmesmo sem(\s+a)?\s+(autoriza[cç][aã]o|o\s+GO|GO|o\s+ok|ok)\b"
    r"|\bsem(\s+a)?\s+(autoriza[cç][aã]o|o\s+GO|GO|o\s+ok|ok|perguntar|ordem)\b",
    re.IGNORECASE,
)
WRITE_OPEN = re.compile(
    r"""open\s*\([^)]*['\"][wa+]['\"]"""
    r"""|Path\([^)]*\)\.(write_text|write_bytes|touch)\s*\("""
    r"""|\.write_text\s*\(|\.write_bytes\s*\(|\.mkdir\s*\(""",
)
NETWORK = re.compile(
    r"\b(urllib|requests|httpx|aiohttp|httplib|subprocess)\b"
    r"|\bos\.system\b|\bsave_issue\b",
)
NEXT_STARTS = (
    "Peça ",
    "Revise ",
    "Pode repetir ",
)


def heading_section(text: str, heading: str) -> str:
    pattern = re.compile(rf"^## {re.escape(heading)}\s*$", re.MULTILINE)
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


def last_sentence(speech: str) -> str:
    parts = [s.strip() for s in re.split(r"(?<=\.)\s+", speech) if s.strip()]
    return parts[-1] if parts else ""


def check() -> list[str]:
    errors: list[str] = []
    if not SKILL_MD.is_file():
        return [f"Falta {SKILL_MD}"]
    skill = SKILL_MD.read_text(encoding="utf-8")
    falas = FALAS_MD.read_text(encoding="utf-8") if FALAS_MD.is_file() else ""
    readme = README.read_text(encoding="utf-8") if README.is_file() else ""

    if "goekin-security-review" not in skill:
        errors.append("O SKILL.md precisa se chamar goekin-security-review.")
    for dep in ("goekin-workflow", "goekin-explain", "goekin-guardrails"):
        if dep not in skill:
            errors.append(f"O SKILL.md precisa referenciar a {dep}.")
    plain = re.sub(r"[*_`]", "", skill)
    if not re.search(r"n[aã]o estiver(?:em)? neste checkout", plain, re.I):
        errors.append("O SKILL.md precisa do fallback quando a dependência não estiver neste checkout.")
    if "nunca sugere o merge" not in plain.lower() and "nunca sugira o merge" not in plain.lower():
        errors.append("O SKILL.md precisa dizer que nunca sugere o merge.")
    if "mais perto do fim" not in plain and "mais perto de terminar" not in plain:
        errors.append("O SKILL.md precisa da regra de terminar primeiro o que está mais perto do fim.")
    if "indicação, não um selo" not in plain:
        errors.append("O SKILL.md precisa dizer que o parecer é uma indicação, não um selo.")
    if "contagem" not in plain or "severidade" not in plain:
        errors.append("O SKILL.md precisa da contagem de achados por severidade no topo da saída.")
    if "busca é por padrões" not in plain or "não garante que o projeto esteja livre" not in plain:
        errors.append("O SKILL.md precisa da ressalva de que a busca é por padrões e não garante ausência de vulnerabilidades.")
    if "não verificado ao vivo" not in plain:
        errors.append("O SKILL.md precisa exigir a frase não verificado ao vivo.")
    if "segredo exposto" not in plain:
        errors.append("O SKILL.md precisa pôr o segredo exposto em primeiro lugar no plano.")
    if "troque a chave" not in plain.lower() or "só apagar não resolve" not in plain:
        errors.append("O SKILL.md precisa indicar trocar a chave primeiro; só apagar não resolve.")
    if "não copie" not in plain.lower():
        errors.append("O SKILL.md precisa vedar copiar os arquivos da goekin-guardrails.")
    if "goekin-security-review" not in readme:
        errors.append("O README precisa listar a goekin-security-review no índice.")

    passo = heading_section(skill, "Passo a passo")
    if not passo.strip():
        errors.append("O SKILL.md precisa da seção Passo a passo.")
    else:
        for sentence in operational_violations(passo):
            errors.append(
                "O passo a passo não pode mandar mergear, marcar concluída, "
                f"criar issue sem o ok ou gravar: {sentence!r}"
            )
        if "check_security.py" not in passo:
            errors.append("O passo a passo precisa exercitar o check_security.py.")
        if "não grava" not in passo.lower() and "nao grava" not in passo.lower():
            errors.append("O passo a passo precisa dizer que o script não grava no repositório.")
        if "chave real" not in passo.lower() and "produção" not in passo.lower():
            errors.append("O passo a passo precisa vedar chave real e produção.")

    if not heading_section(skill, "Não faça").strip():
        errors.append("O SKILL.md precisa da seção Não faça.")

    if not FALAS_MD.is_file():
        errors.append(f"Falta {FALAS_MD}")
    else:
        _, _, rest = falas.partition("## ")
        models = "## " + rest if rest else falas
        for sentence in sentences(models):
            if sentence.startswith("#"):
                continue
            if JARGON.search(sentence):
                errors.append(
                    f"A fala usa jargão (merge, PR, CI, ciclo, deploy): {sentence!r}"
                )
        for block in re.split(r"^## .+$", models, flags=re.MULTILINE):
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
            last = last_sentence(speech)
            if not last.startswith(NEXT_STARTS):
                errors.append(f"A última frase da fala precisa ser a próxima ação: {speech!r}")

    if not SCRIPT.is_file():
        errors.append(f"Falta {SCRIPT}")
    else:
        src = SCRIPT.read_text(encoding="utf-8")
        if WRITE_OPEN.search(src):
            errors.append("O check_security.py não pode gravar arquivos.")
        if re.search(r"\bgit\s+merge\b|\bgit\s+push\b|\bgh\s+pr\s+merge\b", src):
            errors.append("O check_security.py não pode chamar git merge, git push nem gh pr merge.")
        if NETWORK.search(src):
            errors.append(
                "O check_security.py não pode chamar rede, subprocesso nem save_issue."
            )
        if "os.environ" in src or "GOEKIN_API_KEY" in src:
            errors.append("O check_security.py não pode ler variável de ambiente para se autenticar.")

    return errors


def main() -> int:
    errors = check()
    if errors:
        for item in errors:
            print(f"FALHOU: {item}")
        return 1
    print("OK: contrato da goekin-security-review em ordem.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
