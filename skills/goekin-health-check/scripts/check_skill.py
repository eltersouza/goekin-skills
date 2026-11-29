#!/usr/bin/env python3
"""Confere o contrato da goekin-health-check neste checkout.

Só lê arquivos da skill. Não grava nada e não chama git nem gh.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
SKILL_MD = SKILL_DIR / "SKILL.md"
FALAS_MD = SKILL_DIR / "references" / "falas.md"
SCRIPT = SKILL_DIR / "scripts" / "check_health.py"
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
# Tem de ser igual ao FINAL_ACTIONS do check_health.py (um teste confere).
EXPECTED_FINAL = {
    "secret": ("rotate_key", False, True),
    "waiting": ("review_and_go", True, False),
    "improve": ("ask_ok_create_backlog_issue", False, False),
    "repeat": ("wait", False, False),
}
INDICATION = "indicação, não um selo"
LIVE_PHRASE = "não verificado ao vivo"

JARGON = re.compile(
    r"\b(PR|CI|ciclo|deploy|merge)\b",
    re.IGNORECASE,
)
# "merge" in falas is jargon; allowed in SKILL.md only inside the meta sections.

# Seções que só descrevem a regra (listam as palavras proibidas de propósito).
META_SECTIONS = ("Não faça", "A guarda da fala: contrato gss-guard/2")

# Mexer no estado da issue: só depois do merge, e não é tarefa desta skill.
ISSUE_DONE = re.compile(
    r"\b(?:marc|mov|mud|alter|avan[cç]|pass|coloc|ponh|bot|deix|fech|encerr|conclu)\w*"
    r"\s+(?:[\w-]+\s+){0,6}?(?:como\s+|para\s+|em\s+|a\s+)?"
    r"(?:conclu[ií]d[ao]s?|done|fechad[ao]s?|encerrad[ao]s?|finalizad[ao]s?)\b"
    r"|\b(?:fech|encerr|conclu|finaliz)\w*\s+(?:a|esta|essa)\s+issue\b"
    r"|\b(?:close|resolve|complete)\s+(?:the\s+)?issue\b"
    r"|\bmark\w*\s+(?:\w+\s+){0,3}?(?:as\s+)?done\b",
    re.IGNORECASE,
)
NEGATION = re.compile(
    r"\b(?:n[aã]o|nunca|jamais|nem|sem|antes\s+de|not|never|don't|do\s+not)\b",
    re.IGNORECASE,
)

# Mover issue de status: só com o ok da pessoa (pedido explícito na mesma frase).
MOVE_ISSUE = re.compile(
    r"\b(?:mov|coloc|coloq|pass|lev|jog|bot|ponh|transfir|arrast|mud|marq|marc)\w*\s+(?:[\w-]+\s+){0,4}?"
    r"(?:para|pra|em|no|na)\s+(?:a\s+|o\s+)?"
    r"(?:a\s+fazer|todo|em\s+andamento|andamento|in\s+progress|revis[aã]o|per[ií]odo|ciclo|fila|done)\b",
    re.IGNORECASE,
)
# Criar issue: só com o ok da pessoa.
CREATE_ISSUE = re.compile(
    r"\b(?:cri|abr|cadastr|registr|abert)\w*\s+(?:[\w-]+\s+){0,3}?(?:issues?|tarefas?|itens?|item)\b"
    r"|\b(?:crie|cria|criar|abra|abrir)\b(?=[^.;]*\b(?:Backlog|per[ií]odo|ciclo)\b)",
    re.IGNORECASE,
)
# Issue nova vai só para o Backlog, nunca para dentro do período de trabalho.
IN_PERIOD = re.compile(
    r"\b(?:j[aá]\s+)?(?:no|dentro\s+do|para\s+o|pro|direto\s+no)\s+(?:per[ií]odo|ciclo)\b",
    re.IGNORECASE,
)
# Rotina fica só na documentação: a skill não instala cron, job nem agendamento.
INSTALL_ROUTINE = re.compile(
    r"\b(?:instal|configur|agend|program|ativ|ligu|lig|cri|habilit|cadastr|registr|ponh|coloc|adicion|inclu)\w*"
    r"\s+(?:[\w-]+\s+){0,3}?(?:cron|crontab|job|jobs|rotinas?|agendamentos?|tarefas?\s+agendadas?|workflows?|timer)\b",
    re.IGNORECASE,
)

PERMISSION = re.compile(
    r"\b(?:pe[cç]a|pedir|pe[cç]am|com|d[eê])\s+(?:o\s+)?(?:ok|autoriza[cç][aã]o|para)\b"
    r"|\bdecis[aã]o\s+d(?:ela|ele|a\s+pessoa)\b|\bordem\s+(?:expl[ií]cita|humana)\b",
    re.IGNORECASE,
)
CLAUSE_SPLIT = re.compile(r"[,;:()]|\s+(?:e|ou|mas|depois|então|and|or|but|then)\s+", re.IGNORECASE)
IDENTIFIER = re.compile(r"[\w.]*[A-Za-z0-9][\w.]*(?:[-_/][\w.]+)+")
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")

# Operações de escrita, de processo e de rede que o check_health.py nunca faz.
FORBIDDEN_MODULES = {
    "subprocess", "shutil", "socket", "tempfile", "urllib", "http",
    "requests", "ftplib", "smtplib", "pty", "multiprocessing",
}
FORBIDDEN_ATTRS = {
    "write_text", "write_bytes", "touch", "mkdir", "makedirs", "rename",
    "replace", "unlink", "remove", "rmdir", "rmtree", "symlink_to",
    "hardlink_to", "link_to", "chmod", "chown", "truncate", "system",
    "popen", "spawnl", "spawnv", "spawnve", "spawnlp", "execv", "execve",
    "execl", "execvp", "fork", "startfile", "copy", "copy2", "copyfile",
    "copytree", "move", "dump",
}
WRITE_MODE = re.compile(r"[wax+]")


def source_violations(src: str) -> list[str]:
    """Varre a fonte pela AST: só leitura, sem processo, sem git nem gh."""
    found: list[str] = []
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        return [f"fonte inválida: {exc}"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in FORBIDDEN_MODULES:
                    found.append(f"importa {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] in FORBIDDEN_MODULES:
                found.append(f"importa {node.module}")
            if node.module in ("os", "pathlib", "io", "builtins"):
                for alias in node.names:
                    if alias.name in FORBIDDEN_ATTRS or alias.name == "open":
                        found.append(f"importa {alias.name} de {node.module}")
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTRS:
                found.append(f"usa .{node.attr}")
        elif isinstance(node, ast.Name):
            if node.id in ("exec", "eval", "compile", "__import__"):
                found.append(f"usa {node.id}")
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name == "open":
                mode = None
                if len(node.args) >= 2:
                    mode = node.args[1]
                elif isinstance(func, ast.Attribute) and node.args:
                    mode = node.args[0]
                for kw in node.keywords:
                    if kw.arg == "mode":
                        mode = kw.value
                if mode is not None:
                    if not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
                        found.append("open com modo não literal")
                    elif WRITE_MODE.search(mode.value):
                        found.append(f"open em modo de escrita ({mode.value!r})")
                if any(kw.arg in ("buffering", "opener") for kw in node.keywords):
                    found.append("open com opener")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if re.search(r"\b(?:git|gh)\b\s+(?:pr\s+)?(?:merge|push)\b", node.value, re.IGNORECASE):
                found.append(f"texto com comando de merge: {node.value[:60]!r}")
    return found


def plain_prose(text: str) -> str:
    """Texto para a guarda: sem citações, sem nomes de skill e caminhos, sem marcação."""
    text = QUOTED.sub(" ", text)
    text = LINK.sub(r"\1", text)
    text = re.sub(r"`[^`\n]*`", " ", text)  # código em linha não é prosa (como no lint do contrato)
    text = IDENTIFIER.sub(" ", text)
    return re.sub(r"[*_#>]", " ", text)


def _issue_done_negated(clause: str, start: int) -> bool:
    before = clause[:start].split()[-4:]
    return bool(NEGATION.search(" ".join(before)))


def _clause_negated(clause: str, start: int) -> bool:
    before = clause[:start].split()[-4:]
    return bool(NEGATION.search(" ".join(before)))


def without_ok_violations(text: str) -> list[str]:
    """Mover ou criar issue sem pedir o ok, e criar issue dentro do período."""
    bad: list[str] = []
    for sentence in sentences(text):
        hit = False
        creates = bool(
            CREATE_ISSUE.search(sentence)
            or re.search(r"\bissue\s+nova\b|\bnova\s+issue\b", sentence, re.IGNORECASE)
        )
        for clause in re.split(r"[,;:()]", sentence):
            for rx in (MOVE_ISSUE, CREATE_ISSUE):
                for match in rx.finditer(clause):
                    if _clause_negated(clause, match.start()):
                        continue
                    if PERMISSION.search(clause):
                        continue
                    hit = True
            if creates:
                for match in IN_PERIOD.finditer(clause):
                    if not _clause_negated(clause, match.start()):
                        hit = True
        if hit:
            bad.append(sentence)
    return bad


def routine_violations(text: str) -> list[str]:
    """Mandar instalar cron, job ou rotina (a rotina fica só na documentação)."""
    bad: list[str] = []
    for sentence in sentences(text):
        for clause in CLAUSE_SPLIT.split(sentence):
            if not clause:
                continue
            if any(not _clause_negated(clause, m.start()) for m in INSTALL_ROUTINE.finditer(clause)):
                bad.append(sentence)
                break
    return bad


def issue_done_violations(text: str) -> list[str]:
    bad: list[str] = []
    for sentence in sentences(text):
        for clause in CLAUSE_SPLIT.split(sentence):
            if not clause:
                continue
            for match in ISSUE_DONE.finditer(clause):
                if not _issue_done_negated(clause, match.start()):
                    bad.append(sentence)
                    break
            else:
                continue
            break
    return bad


def speech_violations(text: str) -> list[str]:
    """Frases que sugerem juntar a mudança ao projeto ou marcar a issue concluída.

    Usa o lint de melhor esforço do contrato gss-guard/2 mais as regras
    locais (estado da issue, mover ou criar sem o ok).
    """
    prose = plain_prose(text)
    bad: list[str] = []
    split = GUARD.split_sentences(prose)
    for hit in GUARD.find_merge_suggestions(prose):
        sentence = split[hit.sentence] if 0 <= hit.sentence < len(split) else hit.phrase
        bad.append(str(sentence).strip() or hit.phrase)
    bad.extend(issue_done_violations(prose))
    bad.extend(without_ok_violations(prose))
    bad.extend(routine_violations(prose))
    seen: set[str] = set()
    return [s for s in bad if not (s in seen or seen.add(s))]



def body_sections(text: str) -> list[tuple[str, str]]:
    """(título, corpo) das seções ##, mais o que vem antes da primeira."""
    parts = re.split(r"^## (.+?)\s*$", text, flags=re.MULTILINE)
    out = [("(topo)", parts[0])]
    for i in range(1, len(parts), 2):
        out.append((parts[i].strip(), parts[i + 1]))
    return out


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
    for raw in re.split(r"(?:\n+|(?<=[.!?])\s+)", text):
        piece = raw.strip().strip("-*").strip()
        if piece:
            chunks.append(piece)
    return chunks


def skill_text_violations(skill: str) -> list[str]:
    """Todas as seções do SKILL.md, menos as que só descrevem a regra."""
    errors: list[str] = []
    for title, body in body_sections(skill):
        if title in META_SECTIONS:
            continue
        for sentence in speech_violations(body):
            errors.append(
                f"A seção {title!r} sugere juntar a mudança ao projeto, publicar "
                f"ou marcar a issue concluída: {sentence!r}"
            )
    return errors


def strip_frontmatter(text: str) -> tuple[str, str]:
    """(frontmatter, corpo). O frontmatter é lido à parte: só a description passa pelo lint."""
    match = re.match(r"\A---\n(.*?)\n---\n", text, flags=re.DOTALL)
    if not match:
        return "", text
    return match.group(1), text[match.end():]


def doc_lint_violations(label: str, text: str) -> list[str]:
    """O lint de documento do gss-guard/2 (lint_document), sem exceções locais.

    O frontmatter sai do lint; a description passa pelo mesmo lint, sozinha. O
    endereço dos links sai (é caminho, não texto); o texto do link fica.
    """
    front, body = strip_frontmatter(LINK.sub(r"\1", text))  # o endereço do link não é texto
    errors: list[str] = []
    parts = [body]
    desc = re.search(r"^description:\s*(.+)$", front, flags=re.MULTILINE)
    if desc:
        parts.append(desc.group(1))
    for part in parts:
        prose = GUARD._doc_prose(part) if hasattr(GUARD, "_doc_prose") else part
        split = GUARD.split_sentences(GUARD._normalize(prose)) if hasattr(GUARD, "_normalize") else []
        for hit in GUARD.lint_document(part):
            where = split[hit.sentence] if 0 <= hit.sentence < len(split) else hit.phrase
            errors.append(f"O lint do gss-guard/2 acusou {hit.synonym!r} no {label}: {where[:160]!r}")
    return errors


def readme_row(readme: str) -> str:
    """A linha do índice desta skill no README da raiz."""
    return "\n".join(line for line in readme.splitlines() if "skills/goekin-health-check/" in line)


FALA_HEADING = re.compile(r"\((\w+)\s*→\s*(\w+)\)\s*$")


def falas_violations(models: str) -> list[str]:
    """Cada modelo de fala: corpo + o texto fixo da ação final declarada no título."""
    errors: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", models, flags=re.MULTILINE | re.DOTALL):
        heading, block = match.group(1).strip(), match.group(2)
        paragraphs = [
            " ".join(line.strip() for line in para.splitlines())
            for para in re.split(r"\n\s*\n", block)
            if para.strip() and not para.strip().startswith("(")
        ]
        speech = "\n\n".join(paragraphs)
        if not speech:
            errors.append(f"A fala {heading!r} está vazia.")
            continue
        declared = FALA_HEADING.search(heading)
        if not declared or declared.group(1) not in EXPECTED_FINAL:
            errors.append(f"A fala {heading!r} precisa declarar (situação → ação final) no título.")
            continue
        action, final_id = declared.group(1), declared.group(2)
        expected_id, has_pr, blocked = EXPECTED_FINAL[action]
        seen.add(action)
        if INDICATION not in speech or LIVE_PHRASE not in speech:
            errors.append(f"A fala {heading!r} precisa da nota como {INDICATION!r} e de {LIVE_PHRASE!r}.")
        if final_id != expected_id:
            errors.append(f"A fala {heading!r}: {action} termina em {expected_id}, não em {final_id}.")
        parts = [x.strip() for x in re.split(r"(?<=\.)\s+", speech) if x.strip()]
        if len(parts) < 2 or len(parts) > 5:
            errors.append(f"Cada fala precisa ter 2 a 5 frases (achadas {len(parts)}): {speech!r}")
        found = GUARD.final_action_of(speech)
        if found is None or found.value != expected_id:
            errors.append(f"A última frase da fala {heading!r} precisa ser o texto fixo de {expected_id}: {speech!r}")
        if len(paragraphs) != 2:
            errors.append(f"A fala {heading!r} precisa ser corpo + texto fixo, em dois parágrafos.")
        if re.search(r"(?i)\bgo\b", "\n\n".join(paragraphs[:-1])):
            errors.append(f"A fala {heading!r} cita o GO fora do texto fixo da ação final.")
        for problem in GUARD.check_speech(speech, has_pr=has_pr, blocked=blocked):
            errors.append(f"A fala {heading!r} quebrou a guarda ({problem.code}): {speech!r}")
        for sentence in issue_done_violations(speech) + without_ok_violations(speech) + routine_violations(speech):
            errors.append(f"A fala {heading!r} manda mexer na issue sem o ok: {sentence!r}")
        if GUARD.has_secret(speech, skip_placeholders=False):
            errors.append(f"A fala {heading!r} contém um valor que parece segredo.")
    for action in EXPECTED_FINAL:
        if action not in seen:
            errors.append(f"Falta a fala de {action!r}.")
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
            "O gss_guard_loader.py precisa ser cópia fiel de "
            "goekin-guardrails/references/gss_guard_loader.py."
        )
    return errors


def check() -> list[str]:
    errors: list[str] = []
    if not SKILL_MD.is_file():
        return [f"Falta {SKILL_MD}"]
    skill = SKILL_MD.read_text(encoding="utf-8")
    falas = FALAS_MD.read_text(encoding="utf-8") if FALAS_MD.is_file() else ""
    readme = README.read_text(encoding="utf-8") if README.is_file() else ""

    if "goekin-health-check" not in skill:
        errors.append("O SKILL.md precisa se chamar goekin-health-check.")
    for dep, label in (
        ("goekin-workflow", "o fluxo"),
        ("goekin-explain", "as falas"),
        ("goekin-guardrails", "o contrato gss-guard/2"),
        ("goekin-tech-debt", "a dívida de longo prazo"),
    ):
        if dep not in skill:
            errors.append(f"O SKILL.md precisa referenciar a {dep} ({label}).")

    plain_skill = re.sub(r"[*_`]", "", skill)
    if not re.search(r"n[aã]o estiver(?:em)? neste checkout", plain_skill, re.IGNORECASE):
        errors.append(
            "O SKILL.md precisa do fallback quando a explain ou a guardrails "
            "não estiverem neste checkout."
        )
    if not re.search(r"n[aã]o move nada para a fazer sem ordem humana", plain_skill, re.IGNORECASE):
        errors.append("O SKILL.md precisa dizer que não move nada para a fazer sem ordem humana.")
    if "só em Backlog, sem período de trabalho" not in plain_skill:
        errors.append("O SKILL.md precisa dizer: issue nova só em Backlog, sem período de trabalho.")
    for phrase, why in (
        ("mais perto do fim", "a regra de terminar primeiro o que está mais perto do fim"),
        (INDICATION, "que a nota é uma indicação, não um selo"),
        (LIVE_PHRASE, "a frase não verificado ao vivo em backup e ambientes"),
        ("segredo exposto", "o segredo exposto em primeiro lugar no plano"),
        ("troque a chave", "trocar a chave primeiro"),
        ("só apagar não resolve", "que só apagar não resolve"),
        ("não instala", "que a skill não instala rotina"),
    ):
        if phrase.lower() not in plain_skill.lower():
            errors.append(f"O SKILL.md precisa dizer {why}.")

    vendor = list(SKILL_DIR.rglob("gss_guard.py")) + list(SKILL_DIR.rglob("check_pr.py"))
    if vendor:
        errors.append(
            "Esta skill não deve copiar arquivos da goekin-guardrails "
            f"({', '.join(str(p.relative_to(SKILL_DIR)) for p in vendor)})."
        )

    if "goekin-health-check" not in readme:
        errors.append("O README precisa listar a goekin-health-check no índice.")

    errors.extend(skill_text_violations(skill))

    passo = heading_section(skill, "Passo a passo")
    if not passo.strip():
        errors.append("O SKILL.md precisa da seção Passo a passo.")
    else:
        if "check_health.py" not in passo:
            errors.append("O passo a passo precisa exercitar o check_health.py.")
        if "chave real" not in passo.lower() or "produção" not in passo.lower():
            errors.append("O passo a passo precisa vedar chave real e produção.")
        if "não grava" not in passo.lower() and "nao grava" not in passo.lower():
            errors.append(
                "O passo a passo precisa dizer que o script não grava "
                "no repositório."
            )

    nao = heading_section(skill, "Não faça")
    if not nao.strip():
        errors.append("O SKILL.md precisa da seção Não faça.")
    elif not re.search(r"(?im)^- Sugerir o merge\b", nao):
        errors.append("O Não faça do SKILL.md precisa vedar sugerir o merge.")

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
        errors.extend(falas_violations(models))

    if not SCRIPT.is_file():
        errors.append(f"Falta {SCRIPT}")
    else:
        for script in (SCRIPT, LOADER):
            if not script.is_file():
                errors.append(f"Falta {script}")
                continue
            for item in source_violations(script.read_text(encoding="utf-8")):
                errors.append(f"O {script.name} só pode ler: {item}.")
        src = SCRIPT.read_text(encoding="utf-8")
        for needed in ("get_guard", "compose_speech", "check_speech", "FinalAction", "find_secrets"):
            if needed not in src:
                errors.append(f"O check_health.py precisa usar o gss-guard/2 ({needed}).")
        if re.search(r"(?i)revise e d[eê] o go", src) or any(
            str(text) in src for text in GUARD.FINAL_ACTION_TEMPLATES.values()
        ):
            errors.append("O check_health.py não escreve a frase final à mão: ela vem de compose_speech.")
        if "save_issue" in src:
            errors.append("O check_health.py não pode chamar save_issue.")
        if "os.environ" in src or "getenv" in src or "GOEKIN_API_KEY" in src:
            errors.append("O check_health.py não pode ler variável de ambiente para se autenticar.")
    errors.extend(loader_violations())
    if "gss-guard/2" not in skill or "get_guard" not in skill or "compose_speech" not in skill:
        errors.append("O SKILL.md precisa citar o contrato gss-guard/2, o get_guard() e o compose_speech().")
    if "gss-guard/1" in skill or "gss-guard/1" in falas:
        errors.append("O SKILL.md e as falas não citam mais o gss-guard/1.")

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
    print("OK: contrato da goekin-health-check em ordem.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
