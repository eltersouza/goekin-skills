#!/usr/bin/env python3
"""Confere o contrato da goekin-next-step neste checkout.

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
ADVISE = SKILL_DIR / "scripts" / "advise.py"
LOADER = SKILL_DIR / "scripts" / "gss_guard_loader.py"
README = REPO_ROOT / "README.md"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
from gss_guard_loader import get_guard  # noqa: E402  (contrato gss-guard/1, com fallback)

GUARD = get_guard()

JARGON = re.compile(
    r"\b(PR|CI|ciclo|deploy|merge)\b",
    re.IGNORECASE,
)
# "merge" in falas is jargon; allowed in SKILL.md only inside the meta sections.

# Seções que só descrevem a regra (listam as palavras proibidas de propósito).
META_SECTIONS = ("Não faça", "A guarda da fala: contrato gss-guard/1")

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
PERMISSION = re.compile(
    r"\b(?:pe[cç]a|pedir|pe[cç]am|com)\s+(?:o\s+)?(?:ok|autoriza[cç][aã]o|para)\b"
    r"|\bdecis[aã]o\s+d(?:ela|ele|a\s+pessoa)\b|\bordem\s+(?:expl[ií]cita|humana)\b",
    re.IGNORECASE,
)
CLAUSE_SPLIT = re.compile(r"[,;:()]|\s+(?:e|ou|mas|depois|então|and|or|but|then)\s+", re.IGNORECASE)
IDENTIFIER = re.compile(r"[\w.]*[A-Za-z0-9][\w.]*(?:[-_/][\w.]+)+")
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")

# Operações de escrita, de processo e de rede que o advise.py nunca faz.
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
    text = text.replace("`", "")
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

    Usa a guarda do contrato gss-guard/1 (pega a ação, não a palavra) mais a
    regra local do estado da issue.
    """
    prose = plain_prose(text)
    bad: list[str] = []
    split = GUARD.module.split_sentences(prose) if hasattr(GUARD.module, "split_sentences") else None
    for hit in GUARD.module.find_merge_suggestions(prose):
        sentence = hit.sentence
        if isinstance(sentence, int) and split is not None:
            sentence = split[sentence]
        bad.append(str(sentence).strip() or hit.phrase)
    bad.extend(issue_done_violations(prose))
    bad.extend(without_ok_violations(prose))
    seen: set[str] = set()
    return [s for s in bad if not (s in seen or seen.add(s))]


def operational_violations(passo: str) -> list[str]:
    return speech_violations(passo)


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


# título da fala -> (tem pedido de mudança, bloqueado, como começa a última frase)
FALA_RULES = {
    "Continuar o que já está em andamento": (False, True, "Continue "),
    "Destravar o que está em andamento": (False, True, "Fale "),
    "Pedir o GO no pedido de mudança": (True, False, "Revise e dê o GO"),
    "Pedido de mudança pronto, mas travado": (True, True, "Peça "),
    "Começar o item a fazer": (False, True, "Comece "),
    "Acompanhar a revisão": (True, True, "Acompanhe "),
    "Pedir para mover do Backlog": (False, True, "Peça o ok"),
    "Nada no board": (False, True, "Se precisar de uma issue nova, peça o ok"),
}


def falas_violations(models: str) -> list[str]:
    """Cada modelo de fala (a partir do primeiro ##) contra a guarda."""
    errors: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", models, flags=re.MULTILINE | re.DOTALL):
        heading, block = match.group(1).strip(), match.group(2)
        speech = " ".join(
            line.strip()
            for line in block.splitlines()
            if line.strip() and not line.startswith("(")
        )
        if heading not in FALA_RULES:
            errors.append(f"A fala {heading!r} não tem regra (veja FALA_RULES).")
            continue
        seen.add(heading)
        if not speech:
            errors.append(f"A fala {heading!r} está vazia.")
            continue
        has_pr, blocked, starts = FALA_RULES[heading]
        parts = [s.strip() for s in re.split(r"(?<=\.)\s+", speech) if s.strip()]
        if len(parts) < 2 or len(parts) > 5:
            errors.append(
                f"Cada fala precisa ter 2 a 5 frases (achadas {len(parts)}): {speech!r}"
            )
        for problem in GUARD.module.check_speech(speech, has_pr=has_pr, blocked=blocked):
            errors.append(f"A fala {heading!r} quebrou a guarda ({problem.code}): {speech!r}")
        for sentence in issue_done_violations(speech) + without_ok_violations(speech):
            errors.append(f"A fala {heading!r} manda mexer na issue sem o ok: {sentence!r}")
        if GUARD.module.GO_ACTION_RE.search(speech) and (not has_pr or blocked):
            errors.append(f"A fala {heading!r} pede o GO sem pedido de mudança pronto: {speech!r}")
        last = parts[-1]
        if not last.startswith(starts):
            errors.append(
                f"A última frase da fala {heading!r} precisa começar com {starts!r}: {speech!r}"
            )
        if GUARD.module.has_secret(speech, skip_placeholders=False):
            errors.append(f"A fala {heading!r} contém um valor que parece segredo.")
    for heading in FALA_RULES:
        if heading not in seen:
            errors.append(f"Falta a fala {heading!r}.")
    nada = re.search(r"^## Nada no board\n(.*?)(?=^## |\Z)", models, flags=re.MULTILINE | re.DOTALL)
    if nada and "sem período de trabalho" not in nada.group(1):
        errors.append("A fala de board vazio precisa dizer: crie só em Backlog, sem período de trabalho.")
    return errors


def check() -> list[str]:
    errors: list[str] = []
    if not SKILL_MD.is_file():
        return [f"Falta {SKILL_MD}"]
    skill = SKILL_MD.read_text(encoding="utf-8")
    falas = FALAS_MD.read_text(encoding="utf-8") if FALAS_MD.is_file() else ""
    readme = README.read_text(encoding="utf-8") if README.is_file() else ""

    if "goekin-next-step" not in skill:
        errors.append("O SKILL.md precisa se chamar goekin-next-step.")
    for dep, label in (
        ("goekin-workflow", "o fluxo"),
        ("goekin-explain", "as falas"),
        ("goekin-guardrails", "o contrato gss-guard/1"),
        ("goekin-refine-backlog", "a faxina do board"),
        ("goekin-plan-cycle", "o plano do período"),
        ("goekin-monitor-cycle", "a saúde do período"),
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
    if not re.search(r"crie só em Backlog, sem período de trabalho", plain_skill):
        errors.append("O SKILL.md precisa dizer: issue nova só em Backlog, sem período de trabalho.")

    vendor = list(SKILL_DIR.rglob("gss_guard.py")) + list(SKILL_DIR.rglob("check_pr.py"))
    if vendor:
        errors.append(
            "Esta skill não deve copiar arquivos da goekin-guardrails "
            f"({', '.join(str(p.relative_to(SKILL_DIR)) for p in vendor)})."
        )

    if "goekin-next-step" not in readme:
        errors.append("O README precisa listar a goekin-next-step no índice.")

    errors.extend(skill_text_violations(skill))

    passo = heading_section(skill, "Passo a passo")
    if not passo.strip():
        errors.append("O SKILL.md precisa da seção Passo a passo.")
    else:
        if "advise.py" not in passo:
            errors.append("O passo a passo precisa exercitar o advise.py.")
        if "não grava" not in passo.lower() and "nao grava" not in passo.lower():
            errors.append(
                "O passo a passo precisa dizer que o script não grava "
                "no repositório."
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
        errors.extend(falas_violations(models))

    if not ADVISE.is_file():
        errors.append(f"Falta {ADVISE}")
    else:
        for script in (ADVISE, LOADER):
            if not script.is_file():
                errors.append(f"Falta {script}")
                continue
            for item in source_violations(script.read_text(encoding="utf-8")):
                errors.append(f"O {script.name} só pode ler: {item}.")
        src = ADVISE.read_text(encoding="utf-8")
        if "check_speech" not in src or "get_guard" not in src:
            errors.append("O advise.py precisa passar a fala pela guarda gss-guard/1.")
        if "save_issue" in src:
            errors.append("O advise.py não pode chamar save_issue.")
        if "load_gss_guard" not in LOADER.read_text(encoding="utf-8") if LOADER.is_file() else True:
            errors.append("Falta load_gss_guard() no gss_guard_loader.py.")
    if "gss-guard/1" not in skill or "load_gss_guard" not in skill:
        errors.append("O SKILL.md precisa citar o contrato gss-guard/1 e o load_gss_guard().")

    return errors


def main() -> int:
    errors = check()
    if errors:
        for item in errors:
            print(f"FALHOU: {item}")
        return 1
    print("OK: contrato da goekin-next-step em ordem.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
