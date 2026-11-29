#!/usr/bin/env python3
"""Confere o contrato da goekin-architecture-decision neste checkout.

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
SCRIPT = SKILL_DIR / "scripts" / "adr.py"
LOADER = SKILL_DIR / "scripts" / "gss_guard_loader.py"
SKILL_README = SKILL_DIR / "README.md"
README = REPO_ROOT / "README.md"
# O carregador desta skill é cópia fiel do de referência da goekin-guardrails.
REFERENCE_LOADER = SKILL_DIR.parent / "goekin-guardrails" / "references" / "gss_guard_loader.py"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
from gss_guard_loader import get_guard  # noqa: E402  (contrato gss-guard/2, com fallback)

GUARD, IS_FALLBACK = get_guard(SKILL_DIR.parent)
A = GUARD.FinalAction

# Situação da fala -> (ação final da lista fechada, has_pr, blocked).
# Tem de ser igual ao FINAL_ACTIONS do adr.py (um teste confere).
EXPECTED_FINAL = {
    "draft": ("wait", False, False),
    "draft_pr": ("review_and_go", True, False),
    "input": ("fix", False, True),
    "conflict": ("fix", False, True),
    "secret": ("rotate_key", False, True),
    "check_empty": ("wait", False, False),
    "check_ok": ("wait", False, False),
    "check_problems": ("fix", False, True),
    "check_secret": ("rotate_key", False, True),
}
FALA_HEADING = re.compile(r"\((\w+)\s*→\s*(\w+)\)\s*$")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")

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
    r"grave (o ADR |o registro )?(direto )?na (main|principal)|"
    r"commit(e)? (direto )?na (main|principal)|"
    r"(reescreva|edite|apague|remova|altere) (o )?(ADR|registro) aceito|"
    r"aceite (o )?(ADR|registro) (por conta|sem)|"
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
    r"""|\.write_text\s*\(|\.write_bytes\s*\(|\.mkdir\s*\(|\.touch\s*\(|\.unlink\s*\(""",
)
NETWORK = re.compile(
    r"\b(urllib|requests|httpx|aiohttp|httplib|subprocess)\b"
    r"|\bos\.system\b|\bsave_issue\b",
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


def strip_frontmatter(text: str) -> tuple[str, str]:
    """(frontmatter, corpo). Do frontmatter, só a description passa pelo lint."""
    match = re.match(r"\A---\n(.*?)\n---\n", text, flags=re.DOTALL)
    if not match:
        return "", text
    return match.group(1), text[match.end():]


def doc_lint_violations(label: str, text: str) -> list[str]:
    """O lint de documento do gss-guard/2 (lint_document), sem exceções locais.

    O endereço dos links sai (é caminho, não texto); o texto do link fica. A
    description do frontmatter passa pelo mesmo lint, sozinha.
    """
    front, body = strip_frontmatter(LINK.sub(r"\1", text))
    errors: list[str] = []
    parts = [body]
    desc = re.search(r"^description:\s*(.+)$", front, flags=re.MULTILINE)
    if desc:
        parts.append(desc.group(1))
    for part in parts:
        for hit in GUARD.lint_document(part):
            errors.append(f"O lint do gss-guard/2 acusou {hit.synonym!r} no {label}: {hit.phrase[:160]!r}")
    return errors


def readme_row(readme: str) -> str:
    """A linha do índice desta skill no README da raiz."""
    return "\n".join(line for line in readme.splitlines() if "skills/goekin-architecture-decision/" in line)


def fala_blocks(falas: str) -> list[tuple[str, list[str]]]:
    """(título, parágrafos) de cada modelo; cada parágrafo numa linha só."""
    out = []
    for match in re.finditer(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", falas, flags=re.MULTILINE | re.DOTALL):
        paragraphs = [
            " ".join(line.strip() for line in para.splitlines() if line.strip())
            for para in re.split(r"\n\s*\n", match.group(2))
            if para.strip() and not para.strip().startswith("(")
        ]
        out.append((match.group(1).strip(), paragraphs))
    return out


def falas_violations(falas: str) -> list[str]:
    """Cada modelo: corpo + o texto fixo da ação final declarada no título."""
    errors: list[str] = []
    seen: set[str] = set()
    for heading, paragraphs in fala_blocks(falas):
        speech = "\n\n".join(paragraphs)
        if not speech:
            errors.append(f"A fala {heading!r} está vazia.")
            continue
        declared = FALA_HEADING.search(heading)
        if not declared or declared.group(1) not in EXPECTED_FINAL:
            errors.append(f"A fala {heading!r} precisa declarar (situação → ação final) no título.")
            continue
        situation, final_id = declared.group(1), declared.group(2)
        expected_id, has_pr, blocked = EXPECTED_FINAL[situation]
        seen.add(situation)
        if final_id != expected_id:
            errors.append(f"A fala {heading!r}: {situation} termina em {expected_id}, não em {final_id}.")
        if len(paragraphs) != 2:
            errors.append(f"A fala {heading!r} precisa ser corpo + texto fixo, em dois parágrafos.")
        parts = [x for x in re.split(r"(?<=\.)\s+", speech) if x.strip()]
        if len(parts) < 2 or len(parts) > 5:
            errors.append(f"Cada fala precisa ter 2 a 5 frases (achadas {len(parts)}): {speech!r}")
        found = GUARD.final_action_of(speech)
        if found is None or found.value != expected_id:
            errors.append(f"A última frase da fala {heading!r} precisa ser o texto fixo de {expected_id}.")
        if re.search(r"(?i)\bgo\b", "\n\n".join(paragraphs[:-1])):
            errors.append(f"A fala {heading!r} cita o GO fora do texto fixo da ação final.")
        for problem in GUARD.check_speech(speech, has_pr=has_pr, blocked=blocked):
            errors.append(f"A fala {heading!r} quebrou a guarda ({problem.code}).")
        if GUARD.has_secret(speech, skip_placeholders=False):
            errors.append(f"A fala {heading!r} contém um valor que parece segredo.")
    for situation in EXPECTED_FINAL:
        if situation not in seen:
            errors.append(f"Falta a fala de {situation!r}.")
    return errors


def loader_violations() -> list[str]:
    """O carregador é o de referência do gss-guard/2, sem nenhuma diferença."""
    if not LOADER.is_file():
        return [f"Falta {LOADER}"]
    src = LOADER.read_text(encoding="utf-8")
    errors: list[str] = []
    for needed in ("def load_gss_guard", "def get_guard", "MIN_CONTRACT_VERSION = 2", "FALLBACK_WARNING"):
        if needed not in src:
            errors.append(f"O gss_guard_loader.py não é o carregador do gss-guard/2 (falta {needed}).")
    if REFERENCE_LOADER.is_file() and REFERENCE_LOADER.read_bytes() != LOADER.read_bytes():
        errors.append(
            "O gss_guard_loader.py precisa ser cópia fiel de goekin-guardrails/references/gss_guard_loader.py."
        )
    return errors


def check() -> list[str]:
    errors: list[str] = []
    if not SKILL_MD.is_file():
        return [f"Falta {SKILL_MD}"]
    skill = SKILL_MD.read_text(encoding="utf-8")
    falas = FALAS_MD.read_text(encoding="utf-8") if FALAS_MD.is_file() else ""
    readme = README.read_text(encoding="utf-8") if README.is_file() else ""

    if "name: goekin-architecture-decision" not in skill:
        errors.append("O SKILL.md precisa se chamar goekin-architecture-decision.")
    for dep in ("goekin-workflow", "goekin-explain", "goekin-implement-issue"):
        if dep not in skill:
            errors.append(f"O SKILL.md precisa referenciar a {dep}.")
    plain = re.sub(r"[*_`]", "", skill)
    if not re.search(r"n[aã]o estiver neste checkout", plain, re.I):
        errors.append("O SKILL.md precisa do fallback quando a explain não estiver neste checkout.")
    if "architecture-decision-records" not in plain or "não copia" not in plain.lower():
        errors.append("O SKILL.md precisa referenciar a architecture-decision-records pelo nome, sem copiar.")
    if "sugerir o merge" not in heading_section(skill, "Não faça"):
        errors.append("O Não faça do SKILL.md precisa vedar sugerir o merge.")
    for status in ("Proposed", "Accepted", "Deprecated", "Superseded by ADR-NNNN"):
        if status not in plain:
            errors.append(f"O SKILL.md precisa listar o status {status}.")
    for section in ("Contexto", "Decisão", "Alternativas consideradas", "Consequências"):
        if f"## {section}" not in skill:
            errors.append(f"O SKILL.md precisa do modelo com a seção {section}.")
    if "docs/adr/" not in plain:
        errors.append("O SKILL.md precisa dizer onde ficam os registros (docs/adr/).")
    if "linka a issue" not in plain or "de volta" not in plain:
        errors.append("O SKILL.md precisa dizer que o registro linka a issue e que a issue linka de volta.")
    if "sempre entra por pedido de mudança" not in plain or "nunca direto na principal" not in plain.lower():
        errors.append("O SKILL.md precisa dizer que a mudança sempre entra por pedido de mudança, nunca direto na principal.")
    if "não se reescreve" not in plain or "substitua" not in plain and "substitui" not in plain:
        errors.append("O SKILL.md precisa dizer que registro aceito não se reescreve; muda-se com um novo que o substitui.")
    if "--person-ok" not in plain or "só nasce `Accepted`" not in skill and "só nasce Accepted" not in plain:
        errors.append("O SKILL.md precisa dizer que o registro só nasce Accepted com o ok da pessoa.")
    if "N/A" not in plain or "não valem como alternativa" not in plain:
        errors.append("O SKILL.md precisa dizer que marcadores vazios (N/A, traço) não valem como alternativa.")
    if "quebra de linha" not in plain or "--pr-url" not in plain or "credencial" not in plain:
        errors.append("O SKILL.md precisa dizer que campos são sanitizados e que o --pr-url não leva credencial.")
    if "alternativas são obrigatórias" not in plain.lower() or "motivo na mesma frase" not in plain:
        errors.append("O SKILL.md precisa dizer que as alternativas são obrigatórias e que 'nenhuma alternativa' só vale com o motivo na mesma frase.")
    if "Nenhuma alternativa foi registrada" in skill:
        errors.append("O SKILL.md não pode ter a frase automática de alternativa.")
    if "nunca é inventado" not in plain:
        errors.append("O SKILL.md precisa dizer que o texto nunca é inventado.")
    if "troque a chave primeiro" not in plain.lower() or "só apagar não resolve" not in plain:
        errors.append("O SKILL.md precisa indicar trocar a chave primeiro; só apagar não resolve.")
    if "Via: GSS" not in plain:
        errors.append("O SKILL.md precisa pedir o commit com Via: GSS.")
    if "goekin-architecture-decision" not in readme:
        errors.append("O README precisa listar a goekin-architecture-decision no índice.")

    passo = heading_section(skill, "Passo a passo")
    if not passo.strip():
        errors.append("O SKILL.md precisa da seção Passo a passo.")
    else:
        for sentence in operational_violations(passo):
            errors.append(
                "O passo a passo não pode mandar mergear, marcar concluída, "
                "criar issue sem o ok, gravar na principal ou reescrever registro aceito: "
                f"{sentence!r}"
            )
        if "adr.py" not in passo:
            errors.append("O passo a passo precisa exercitar o adr.py.")
        if "não grava no projeto" not in passo.lower():
            errors.append("O passo a passo precisa dizer que o script não grava no projeto.")
        if "ramo `grok/`" not in passo:
            errors.append("O passo a passo precisa criar o arquivo num ramo grok/.")
        if "pedido de mudança" not in passo:
            errors.append("O passo a passo precisa abrir pedido de mudança.")
        if "ok da pessoa" not in passo.lower():
            errors.append("O passo a passo precisa do ok da pessoa antes de criar o arquivo.")
        if "backlog" not in passo.lower() or "sem período de trabalho" not in passo.lower():
            errors.append("O passo a passo precisa dizer que issue nova só em Backlog, sem período de trabalho.")
        if "chave real" not in passo.lower() and "produção" not in passo.lower():
            if "chave real" not in skill.lower():
                errors.append("O SKILL.md precisa vedar chave real e produção.")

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
                errors.append(f"A fala usa jargão (merge, PR, CI, ciclo, deploy): {sentence!r}")
        errors.extend(falas_violations(models))

    if not SCRIPT.is_file():
        errors.append(f"Falta {SCRIPT}")
    else:
        src = SCRIPT.read_text(encoding="utf-8")
        if WRITE_OPEN.search(src):
            errors.append("O adr.py não pode gravar arquivos.")
        if re.search(r"\bgit\s+merge\b|\bgit\s+push\b|\bgh\s+pr\s+merge\b", src):
            errors.append("O adr.py não pode chamar git merge, git push nem gh pr merge.")
        if NETWORK.search(src):
            errors.append("O adr.py não pode chamar rede, subprocesso nem save_issue.")
        if "os.environ" in src or "getenv" in src or "GOEKIN_API_KEY" in src:
            errors.append("O adr.py não pode ler variável de ambiente para se autenticar.")
        for needed in ("get_guard", "GUARD.compose_speech(", "GUARD.check_speech(", "GUARD.find_secrets(",
                       "GUARD.has_secret(", "GUARD.redact("):
            if needed not in src:
                errors.append(f"O adr.py precisa usar o gss-guard/2 ({needed}).")
        if re.search(r"(?i)revise e d[eê] o go", src) or any(
            str(text) in src for text in GUARD.FINAL_ACTION_TEMPLATES.values()
        ):
            errors.append("O adr.py não escreve a frase final à mão: ela vem de compose_speech.")
        if "SECRET_PATTERNS" in src or re.search(r"gh\[pousr\]|ghp_|xox\[", src):
            errors.append("O adr.py não tem regex própria de segredo: usa o find_secrets() do contrato.")
    errors.extend(loader_violations())
    if "gss-guard/2" not in skill or "get_guard" not in skill or "compose_speech" not in skill:
        errors.append("O SKILL.md precisa citar o contrato gss-guard/2, o get_guard() e o compose_speech().")

    errors.extend(doc_lint_violations("SKILL.md", skill))
    if not SKILL_README.is_file():
        errors.append(f"Falta {SKILL_README}")
    else:
        errors.extend(doc_lint_violations("README da skill", SKILL_README.read_text(encoding="utf-8")))
    errors.extend(doc_lint_violations("índice do README", readme_row(readme)))
    errors.extend(doc_lint_violations("falas.md", falas))

    return errors


def main() -> int:
    errors = check()
    if errors:
        for item in errors:
            print(f"FALHOU: {item}")
        return 1
    print("OK: contrato da goekin-architecture-decision em ordem.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
