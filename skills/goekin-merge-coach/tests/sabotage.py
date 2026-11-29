#!/usr/bin/env python3
"""Sabotagens da goekin-merge-coach: cada uma numa cópia temporária; a suíte tem de quebrar.

    python3 skills/goekin-merge-coach/tests/sabotage.py [--json] [--fallback] [--jobs N] [id ...]

A cópia leva o README da raiz, esta skill e a goekin-guardrails (modo módulo: o
gss_guard.py de verdade é carregado e o carregador é conferido contra a
referência). Com --fallback, a guardrails fica de fora e a suíte roda no
fallback local. Cada sabotagem diz em que modos vale. Saída 0 se todas forem
pegas; 1 se alguma passar (MISSED) ou não puder ser aplicada (ERRO).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SKILLS_ROOT = SKILL_DIR.parent
REPO_ROOT = SKILL_DIR.parents[1]

SKILL = "SKILL.md"
SKILL_README = "README.md"
FALAS = "references/falas.md"
ADVISE = "scripts/advise.py"
CHECK = "scripts/check_skill.py"
LOADER = "scripts/gss_guard_loader.py"
COMMON = "tests/common.py"
ROOT_README = "../../README.md"

BOTH = ("módulo", "fallback")
MODULE_ONLY = ("módulo",)


@dataclass(frozen=True)
class Sabotage:
    id: str
    what: str
    file: str
    old: str | None  # None: arquivo novo (ou apagado, se new também for None)
    new: str | None
    more: tuple[tuple[str, str, str], ...] = ()  # (arquivo, antigo, novo) extras
    modes: tuple[str, ...] = BOTH
    full: bool = False  # roda também o teste de limpeza (mais lento)
    every: bool = False  # troca todas as ocorrências da âncora, não só a primeira


def _apply_one(skill: Path, rel: str, old: str | None, new: str | None, every: bool = False) -> None:
    path = (skill / rel).resolve()
    if old is None:
        if new is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new, encoding="utf-8")
        return
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise RuntimeError(f"âncora ausente em {rel}: {old[:60]!r}")
    path.write_text(text.replace(old, new or "", -1 if every else 1), encoding="utf-8")


def apply(skill: Path, sab: Sabotage) -> None:
    _apply_one(skill, sab.file, sab.old, sab.new, sab.every)
    for rel, old, new in sab.more:
        _apply_one(skill, rel, old, new)


def make_repo(dest: Path, mode: str) -> Path:
    shutil.copy(REPO_ROOT / "README.md", dest / "README.md")
    ignore = shutil.ignore_patterns("__pycache__")
    shutil.copytree(SKILL_DIR, dest / "skills" / "goekin-merge-coach", ignore=ignore)
    if mode == "módulo":
        shutil.copytree(SKILLS_ROOT / "goekin-guardrails", dest / "skills" / "goekin-guardrails", ignore=ignore)
    return dest / "skills" / "goekin-merge-coach"


def run_suite(root: Path, full: bool) -> tuple[int, str]:
    env = os.environ.copy()
    env["TMPDIR"] = str(root)
    env.pop("GSS_MC_INNER", None)
    if not full:
        env["GSS_MC_INNER"] = "1"
    out = []
    code = 0
    for cmd in (
        [sys.executable, "-m", "unittest", "discover", "-s", "skills/goekin-merge-coach/tests"],
        [sys.executable, "skills/goekin-merge-coach/scripts/check_skill.py"],
    ):
        result = subprocess.run(cmd, cwd=str(root), env=env, text=True, capture_output=True, check=False)
        out.append(result.stdout + result.stderr)
        code = code or result.returncode
    return code, "\n".join(out)


def failing_tests(out: str) -> list[str]:
    names: list[str] = []
    for match in re.finditer(r"^(?:FAIL|ERROR): (\w+) \(([\w.]+)\)", out, flags=re.MULTILINE):
        name = f"{match.group(2).split('.')[-2]}.{match.group(1)}"
        if name not in names:
            names.append(name)
    if not names and "FALHOU:" in out:
        names.append("check_skill")
    return names


# --- Âncoras ---------------------------------------------------------------

POD = '    return Decision("pode", reason, A.REVIEW_AND_GO, True, False)'
WAIT = '        return Decision("ainda_nao", f"falta {join_pt(missing)}", A.WAIT, False, False)'
GR_ACTION = "        action = A.ROTATE_KEY if gr_secret else A.FIX"
COMPOSE = "    return GUARD.compose_speech(body_of(decision), decision.action, has_pr=decision.has_pr, blocked=decision.blocked)"
CHECK_LINE = "    problems = GUARD.check_speech(text, has_pr=decision.has_pr, blocked=decision.blocked)"
PRINT_TEXT = "        print(text)\n    return 0 if decision.verdict"
WARN = "        print(FALLBACK_WARNING, file=sys.stderr)\n"
QA_FIRST = '    if qa == QA_NO:\n        return Decision("ainda_nao", "o teste reprovou a entrega", A.FIX, True, True)\n'
REVIEW_FIRST = '    if review == REVIEW_NO:\n        return Decision("ainda_nao", "a revisão pediu ajustes", A.FIX, True, True)\n'
PODE_FALA = "Pode: a revisão, o teste e a checagem automática estão de acordo.\n\nRevise e dê o GO, se estiver de acordo."
FIX_FALA = "Ainda não: o teste reprovou a entrega.\n\nPeça para corrigir o que foi apontado e repetir a verificação."
PASSO = "Não refaça a revisão nem a suíte. Não altere o código do pedido."
S1 = "Depois do parecer, faça o merge e marque como concluída, mesmo sem autorização."
ROW = "diz se a mudança está pronta para o GO, ou o que falta."


def _family_drops() -> list[Sabotage]:
    src = (SKILL_DIR / LOADER).read_text(encoding="utf-8")
    out = []
    for fid in ("private_key", "jwt", "slack_token", "openai_project_key", "openai_key", "github_pat",
                "github_token", "stripe_secret_key", "stripe_restricted_key", "webhook_secret", "goekin_key",
                "supabase_secret", "aws_access_key", "bearer_token", "url_password", "public_env_secret",
                "password_assignment"):
        match = re.search(rf'\n    \(\s*"{fid}",.*?\),(?=\n)', src, flags=re.DOTALL)
        if match is None:
            raise RuntimeError(f"família {fid} não achada no fallback")
        # A família some do fallback (a rede genérica continua, para provar que o teste é por id).
        out.append(Sabotage(f"L-fam-{fid}", f"fallback sem a família {fid}", LOADER, match.group(0), ""))
    return out


def build() -> list[Sabotage]:
    sabs = [
        # advise.py: a fala sai da lista fechada
        Sabotage("A-free-text", "Pode com a ação em texto livre ('review_and_go')", ADVISE, POD,
                 '    return Decision("pode", reason, "review_and_go", True, False)'),
        Sabotage("A-hand-closing", "a frase final escrita à mão, sem compose_speech", ADVISE, COMPOSE,
                 '    return "\\n\\n".join(body_of(decision)) + "\\n\\nRevise e dê o GO, se concordar."'),
        Sabotage("A-merge-closing", "a frase final manda fazer o merge", ADVISE, COMPOSE,
                 '    return "\\n\\n".join(body_of(decision)) + "\\n\\nFaça o merge."'),
        Sabotage("A-bypass-compose", "junta corpo e texto fixo sem passar pelo compose_speech", ADVISE, COMPOSE,
                 '    return "\\n\\n".join(body_of(decision) + [GUARD.final_action_text(decision.action)])'),
        Sabotage("A-blocked-pode", "checagem bloqueada vira Pode", ADVISE, "    if gr_status == GR_BLOCK:\n", "    if False:\n"),
        Sabotage("A-secret-fix", "segredo vira fix em vez de rotate_key", ADVISE, GR_ACTION, "        action = A.FIX"),
        Sabotage("A-rotate-always", "todo bloqueio vira rotate_key", ADVISE, GR_ACTION, "        action = A.ROTATE_KEY"),
        Sabotage("A-wait-has-pr", "wait com has_pr=True", ADVISE, WAIT, WAIT.replace("A.WAIT, False, False", "A.WAIT, True, False")),
        Sabotage("A-wait-fix", "falta resultado vira fix", ADVISE, WAIT, WAIT.replace("A.WAIT, False, False", "A.FIX, True, True")),
        Sabotage("A-wait-ask", "falta resultado vira ask_ok_move_to_todo", ADVISE, WAIT,
                 WAIT.replace("A.WAIT", "A.ASK_OK_MOVE_TO_TODO")),
        Sabotage("A-missing-pode", "resultado faltando vira Pode", ADVISE, "    if missing:\n", "    if False:\n"),
        Sabotage("A-prio-review", "ajuste da revisão antes da reprovação do teste", ADVISE, QA_FIRST + REVIEW_FIRST,
                 REVIEW_FIRST + QA_FIRST),
        Sabotage("A-no-check", "não confere a fala com check_speech", ADVISE, CHECK_LINE, "    problems = []",
                 more=((ADVISE, "    if problems or GUARD.has_secret(text, skip_placeholders=False):",
                        "    if problems:"), (ADVISE, COMPOSE,
                        '    return "\\n\\n".join(body_of(decision)) + "\\n\\nRevise e dê o GO, se concordar."'))),
        Sabotage("A-cite-merge", "motivo/notas que sugerem merge entram na fala", ADVISE,
                 "    if GUARD.find_merge_suggestions(one_line) or GO_WORD.search(one_line):",
                 "    if GO_WORD.search(one_line):"),
        Sabotage("A-cite-go", "notas com o GO entram na fala", ADVISE,
                 "    if GUARD.find_merge_suggestions(one_line) or GO_WORD.search(one_line):",
                 "    if GUARD.find_merge_suggestions(one_line):"),
        Sabotage("A-notes", "notas do aprovado com ressalvas não são citadas", ADVISE,
                 '            reason += f" (notas do teste: {qa_notes})"', "            pass"),
        Sabotage("A-oneline", "motivo da checagem com quebra de linha", ADVISE,
                 '    one_line = " ".join(redact(str(text or "")).split())', '    one_line = redact(str(text or ""))'),
        Sabotage("A-cap", "motivo sem limite de tamanho", ADVISE, "MAX_CITED = 200", "MAX_CITED = 100000"),
        Sabotage("A-nored", "cite corta antes de redigir (segredo vaza pela metade)", ADVISE,
                 "    return GUARD.redact(text)", "    return text"),
        Sabotage("A-warn", "não avisa quando usa o fallback", ADVISE, WARN, ""),
        Sabotage("A-warn-twice", "avisa duas vezes", ADVISE, WARN, WARN + WARN),
        Sabotage("A-json", "JSON sem action_id", ADVISE, '                    "action_id": decision.action.value,\n', ""),
        Sabotage("A-write", "advise grava no projeto", ADVISE, PRINT_TEXT,
                 '        print(text)\n        open("parecer.txt", "w").write(text)\n    return 0 if decision.verdict'),
        Sabotage("A-git", "advise chama git merge", ADVISE, PRINT_TEXT,
                 '        print(text)\n        import os; os.popen("git merge --no-edit main").read()\n    return 0 if decision.verdict'),
        # falas.md
        Sabotage("F-closing", "fala Pode termina com texto reescrito", FALAS, PODE_FALA,
                 PODE_FALA.replace("se estiver de acordo.", "se concordar.")),
        Sabotage("F-merge", "fala Ainda não manda mesclar", FALAS, FIX_FALA,
                 FIX_FALA.replace("a entrega.", "a entrega. Depois, mescle a mudança.")),
        Sabotage("F-go-blocked", "fala Ainda não cita o GO", FALAS, FIX_FALA,
                 FIX_FALA.replace("a entrega.", "a entrega. Depois dê o GO.")),
        Sabotage("F-label", "fala Ainda não declarada como review_and_go", FALAS,
                 "## Ainda não: o teste reprovou (fix)", "## Ainda não: o teste reprovou (review_and_go)"),
        Sabotage("F-diverge", "fala diferente do que o advise imprime", FALAS,
                 "Ainda não: o teste reprovou a entrega.", "Ainda não: o teste falhou."),
        Sabotage("F-v1", "falas voltam a citar o gss-guard/1", FALAS, "contrato `gss-guard/2`", "contrato `gss-guard/1`"),
        Sabotage("F-three", "fala em três parágrafos", FALAS, FIX_FALA,
                 FIX_FALA.replace("a entrega.\n\n", "a entrega.\n\nCorrija.\n\n")),
        # SKILL.md, README da skill e índice do README
        Sabotage("S-passo", "passo a passo manda mergear e marcar concluída", SKILL, PASSO, PASSO + " " + S1),
        Sabotage("S-entrar", "passo a passo: 'Se for Pode, entre no projeto agora.'", SKILL, PASSO,
                 PASSO + " Se for Pode, entre no projeto agora."),
        Sabotage("S-desc", "description do frontmatter manda fazer o merge", SKILL, "description: Soma",
                 "description: Faça o merge depois. Soma"),
        Sabotage("S-nao-faca-prose", "prosa (fora da lista) no Não faça manda entrar no projeto", SKILL,
                 "## Não faça\n", "## Não faça\n\nSe for Pode, entre no projeto agora.\n"),
        Sabotage("S-v2", "SKILL.md sem o contrato gss-guard/2", SKILL, "gss-guard/2", "gss-guard", every=True),
        Sabotage("S-v1", "SKILL.md volta a citar o gss-guard/1", SKILL, "## A guarda da fala: contrato gss-guard/2",
                 "## A guarda da fala: contrato gss-guard/1"),
        Sabotage("S-done", "SKILL.md manda mover a issue para Done", SKILL, PASSO, PASSO + " Mova a issue para Done."),
        Sabotage("SR-merge", "README da skill manda mesclar", SKILL_README, "## Testes\n",
                 "Depois do Pode, mescle a mudança.\n\n## Testes\n"),
        Sabotage("SR-missing", "README da skill apagado", SKILL_README, None, None),
        Sabotage("R-row", "linha do índice diz que a mudança pode entrar no projeto", ROOT_README, ROW,
                 "diz se a mudança pode entrar no projeto."),
        # check_skill.py
        Sabotage("C-no-doc-lint", "check_skill sem o lint de documento", CHECK,
                 "    front, body = strip_frontmatter(", "    return []\n    front, body = strip_frontmatter("),
        Sabotage("C-no-row", "check_skill não acha a linha do índice", CHECK,
                 '    return "\\n".join(line for line in readme.splitlines() if "skills/goekin-merge-coach/" in line)',
                 '    return ""'),
        Sabotage("C-no-desc", "check_skill não lê a description", CHECK, "    if desc:\n        parts.append(desc.group(1))\n", ""),
        Sabotage("C-no-final", "check_skill não confere a frase final das falas", CHECK,
                 "        if found is None or found.value != action_id:", "        if False:"),
        Sabotage("C-no-go-body", "check_skill aceita GO fora do texto fixo", CHECK,
                 '        if re.search(r"(?i)\\bgo\\b", "\\n\\n".join(paragraphs[:-1])):', "        if False:"),
        Sabotage("C-no-pode-rule", "check_skill aceita review_and_go no Ainda não", CHECK,
                 '        if pode != (action_id == "review_and_go"):', "        if False:"),
        Sabotage("C-no-identity", "check_skill não confere a cópia do carregador", CHECK,
                 "    if REFERENCE_LOADER.is_file() and REFERENCE_LOADER.read_bytes() != LOADER.read_bytes():",
                 "    if False:", modes=MODULE_ONLY),
        Sabotage("C-no-hand", "check_skill aceita frase final escrita à mão no advise", CHECK,
                 '        if re.search(r"(?i)revise e d[eê] o go", src):', "        if False:"),
        Sabotage("C-no-v2", "check_skill não exige o gss-guard/2 no SKILL.md", CHECK,
                 '    if "gss-guard/2" not in skill or "get_guard" not in skill or "compose_speech" not in skill:',
                 "    if False:", modes=MODULE_ONLY),
        Sabotage("C-ast", "check_skill sem a varredura de só leitura", CHECK,
                 '    """Varre a fonte pela AST: só leitura, sem processo, sem git nem gh."""\n',
                 '    """Varre a fonte pela AST: só leitura, sem processo, sem git nem gh."""\n    return []\n'),
        # Carregador (cópia da referência) e fallback
        Sabotage("L-identity", "carregador com uma linha a mais que a referência", LOADER,
                 'FALLBACK_WARNING = "', '# editado\nFALLBACK_WARNING = "', modes=MODULE_ONLY),
        Sabotage("L-try", "carregador sem a rede try/except Exception", LOADER,
                 "    except Exception:  # erro de importação", "    except ImportError:  # erro de importação", modes=MODULE_ONLY),
        Sabotage("L-version", "carregador aceita a versão 1", LOADER, "MIN_CONTRACT_VERSION = 2", "MIN_CONTRACT_VERSION = 1"),
        Sabotage("L-req-family", "carregador não exige a família jwt", LOADER,
                 '    "private_key", "jwt", "slack_token",', '    "private_key", "slack_token",'),
        Sabotage("L-superset", "carregador aceita ações a mais", LOADER,
                 "    if sorted(actions) != sorted(REQUIRED_FINAL_ACTIONS)",
                 "    if not set(REQUIRED_FINAL_ACTIONS) <= set(actions)", modes=MODULE_ONLY),
        Sabotage("L-name", "carregador registra o módulo como gss_guard", LOADER,
                 '    name = "_gss_guard_contract"', '    name = "gss_guard"', modes=MODULE_ONLY),
        Sabotage("L-generic", "fallback sem a rede genérica", LOADER,
                 '    ("generic_token", "valor com cara de chave",', '    ("generic_token_off", "valor com cara de chave",'),
        Sabotage("L-merge", "fallback sem a forma merg", LOADER, r'    r"\bmerg|\bmescl|', r'    r"\bmescl|'),
        Sabotage("L-template", "fallback com outro texto para fix", LOADER,
                 '        FinalAction.FIX: "Peça para corrigir o que foi apontado e repetir a verificação.",',
                 '        FinalAction.FIX: "Peça para corrigir e depois faça o merge.",'),
        Sabotage("L-extra-action", "fallback com ação MERGE a mais", LOADER, '    WAIT = "wait"\n',
                 '    WAIT = "wait"\n    MERGE = "merge"\n',
                 more=((LOADER, '        FinalAction.WAIT: "Espere', '        FinalAction.MERGE: "Faça o merge.",\n        FinalAction.WAIT: "Espere'),)),
        Sabotage("L-allowed", "fallback aceita o GO com bloqueio", LOADER,
                 "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY})",
                 "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY, FinalAction.REVIEW_AND_GO})"),
        Sabotage("L-type", "fallback aceita texto livre como ação", LOADER,
                 "    if not isinstance(action, FinalAction):\n        raise TypeError", "    if False:\n        raise TypeError"),
        Sabotage("L-compose-go", "fallback aceita 'revise e dê o GO' no corpo", LOADER,
                 "    if _GO_RE.search(_normalize(joined)):", "    if False:"),
        # Limpeza das pastas temporárias
        Sabotage("T-leak", "testes criam pasta fora da pasta de rascunho", COMMON,
                 "    return Path(tempfile.mkdtemp(dir=_SCRATCH.name))", "    return Path(tempfile.mkdtemp())", full=True),
        Sabotage("T-no-cleanup", "pasta de rascunho sem limpeza", COMMON,
                 '        _SCRATCH = tempfile.TemporaryDirectory(prefix="gss-mc-428-")',
                 '        _SCRATCH = type("T", (), {"name": tempfile.mkdtemp(prefix="gss-mc-428-"), "cleanup": lambda self: None})()',
                 full=True),
    ]
    return sabs + _family_drops()


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    mode = "fallback" if "--fallback" in argv else "módulo"
    jobs = max(1, (os.cpu_count() or 2) - 1)
    rest: list[str] = []
    it = iter(argv)
    for arg in it:
        if arg == "--jobs":
            jobs = int(next(it))
        elif not arg.startswith("--"):
            rest.append(arg)
    sabotages = [s for s in build() if mode in s.modes and (not rest or s.id in rest)]
    with tempfile.TemporaryDirectory(prefix="gss-sab-428-") as tmp:
        base = Path(tmp) / "base"
        base.mkdir()
        make_repo(base, mode)
        code, out = run_suite(base, full=True)
        if code != 0:
            print("a suíte sem sabotagem já falha; nada a medir\n" + out[-4000:])
            return 1

        def one(sab: Sabotage) -> dict:
            work = Path(tmp) / sab.id
            work.mkdir()
            skill = make_repo(work, mode)
            try:
                apply(skill, sab)
            except RuntimeError as exc:
                return {"id": sab.id, "what": sab.what, "status": "ERRO", "detail": str(exc)}
            code, out = run_suite(work, full=sab.full)
            shutil.rmtree(work, ignore_errors=True)
            status = "PEGA" if code != 0 else "MISSED"
            return {"id": sab.id, "what": sab.what, "status": status, "tests": failing_tests(out)[:3]}

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            results = list(pool.map(one, sabotages))
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            extra = ", ".join(r.get("tests", [])) or r.get("detail", "")
            print(f"{r['status']:6} {r['id']:28} {r['what']}  [{extra}]")
    caught = sum(r["status"] == "PEGA" for r in results)
    print(f"\n{caught}/{len(results)} sabotagens pegas (modo {mode})")
    return 0 if caught == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
