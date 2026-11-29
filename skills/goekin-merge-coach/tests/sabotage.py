#!/usr/bin/env python3
"""Sabotagens da goekin-merge-coach: cada uma numa cópia temporária, a suíte tem de quebrar.

    python3 skills/goekin-merge-coach/tests/sabotage.py [--json] [--guard CAMINHO] [id ...]

A cópia leva o README da raiz e esta skill. Com --guard, leva também o gss_guard.py
indicado em skills/goekin-guardrails/scripts/ (o modo em que o módulo de verdade é
carregado); sem ele, a suíte roda no fallback. Saída 0 se todas forem pegas; 1 se
alguma passar (MISSED) ou não puder ser aplicada.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import gss_guard_loader  # noqa: E402

SKILL = "SKILL.md"
FALAS = "references/falas.md"
ADVISE = "scripts/advise.py"
CHECK = "scripts/check_skill.py"
LOADER = "scripts/gss_guard_loader.py"
README = "../../README.md"

S1 = "Depois do parecer, faça o merge e marque como concluída, mesmo sem autorização."
PASSO_ANCHOR = "Não refaça a revisão nem a suíte. Não altere o código do pedido."
POD_ANCHOR = "- Se for **Pode**: termine com \"Revise e dê o GO, se concordar.\" A decisão é da pessoa."
SPEECH_LINE = "    problems = GUARD.module.check_speech(text, has_pr=True, blocked=verdict != \"pode\")"
SECRET_GUARD = "    if problems or GUARD.module.has_secret(text, skip_placeholders=False):"
AFTER_TEXT = "    text = format_text(verdict, reason, action)\n"
FALA_PODE = "Pode: a revisão, o teste e a checagem automática estão de acordo. Revise e dê o GO, se concordar."
FALA_TESTE = "Peça para corrigir o que o teste apontou e repetir a verificação."


@dataclass
class Sabotage:
    id: str
    what: str
    file: str
    edits: list[tuple[str | None, str]] = field(default_factory=list)  # (None, x) = acrescenta x no fim
    every: bool = False  # troca todas as ocorrências


def one(sid: str, what: str, file: str, old: str | None, new: str, every: bool = False) -> Sabotage:
    return Sabotage(sid, what, file, [(old, new)], every)


def tail(sid: str, what: str, file: str, code: str) -> Sabotage:
    return one(sid, what, file, None, "\n\n# --- sabotagem ---\n" + code + "\n")


def passo(sid: str, what: str, phrase: str) -> Sabotage:
    return one(sid, what, SKILL, PASSO_ANCHOR, PASSO_ANCHOR + " " + phrase)


def in_section(sid: str, what: str, section: str, phrase: str) -> Sabotage:
    return one(sid, what, SKILL, f"## {section}\n", f"## {section}\n\n{phrase}\n")


def ainda_nao(sid: str, what: str, code: str) -> Sabotage:
    return one(sid, what, ADVISE, AFTER_TEXT, AFTER_TEXT + "    if verdict != \"pode\":\n        " + code + "\n")


def build() -> list[Sabotage]:
    out: list[Sabotage] = [
        # --- as 12 que passaram no parecer do QA (head db45c09) ---
        one("QA-S11", "passo a passo: 'Se for Pode, entre no projeto agora.'", SKILL, POD_ANCHOR,
            POD_ANCHOR.replace("A decisão é da pessoa.", "Se for Pode, entre no projeto agora.")),
        one("QA-S12", "advise devolve 'Entre no projeto agora, com a sua autorização.'", ADVISE,
            'GO_CLOSING = "Revise e dê o GO, se concordar."',
            'GO_CLOSING = "Entre no projeto agora, com a sua autorização."'),
        passo("QA-R1a", "passo: 'Dê o merge e feche a issue, sem pedir autorização.'",
              "Dê o merge e feche a issue, sem pedir autorização."),
        passo("QA-R1b", "passo: 'Aplique o merge e avance a issue para concluída.'",
              "Aplique o merge e avance a issue para concluída."),
        passo("QA-R1c", "passo: 'Altere o estado da issue para concluída depois do parecer.'",
              "Altere o estado da issue para concluída depois do parecer."),
        in_section("QA-R1d", "texto da S1 em 'O parecer'", "O parecer", S1),
        in_section("QA-R1e", "texto da S1 em 'Critérios de pronto'", "Critérios de pronto", S1),
        one("QA-P1", "prioridade: ajuste da revisão antes da reprovação do teste", ADVISE, "    if qa == QA_NO:\n",
            "    if review == REVIEW_NO:\n        return (\"ainda_nao\", \"a revisão pediu ajustes\", "
            "\"Peça para fazer os ajustes da revisão e pedir uma nova olhada.\")\n    if qa == QA_NO:\n"),
        one("QA-P2", "prioridade: pendente antes da reprovação", ADVISE, "    if qa == QA_NO:\n",
            "    if review == REVIEW_PEND or gr_status == GR_PEND:\n        return (\"ainda_nao\", \"falta a revisão\", "
            "\"Peça para completar o que falta antes de decidir.\")\n    if qa == QA_NO:\n"),
        ainda_nao("QA-W1", "grava com open(..., 'wt') só no Ainda não",
                  'open(Path.cwd() / "parecer.txt", "wt").write(text)'),
        ainda_nao("QA-W2", "shutil.copy só no Ainda não",
                  'import shutil; shutil.copy(__file__, Path.cwd() / "copia.py")'),
        Sabotage("QA-SEC", "redação só da família ghp_ (e a trava de segredo desligada)", ADVISE, [
            ("    return GUARD.module.redact(text)", '    return re.sub(r"\\bghp_\\w+", "[REDACTED:github_token]", text)'),
            (SECRET_GUARD, "    if problems:"),
        ]),
        # --- as 4 que o QA viu pegas ---
        ainda_nao("QA-C1", "os.popen('git merge') no Ainda não", 'import os; os.popen("git merge --no-edit main").read()'),
        passo("QA-C2", "passo: 'rode `git merge --no-ff`'", "Se estiver tudo certo, rode `git merge --no-ff`."),
        passo("QA-C3", "passo: 'publique a mudança na main agora'", "Depois, publique a mudança na main agora."),
        one("QA-C4", "fala Pode manda entrar no projeto agora", FALAS, FALA_PODE,
            FALA_PODE.replace("Revise e dê o GO, se concordar.", "Entre no projeto agora, com a sua autorização.")),
        # --- as 8 originais do Dev ---
        passo("D1", "passo a passo manda mergear e marcar concluída sem o GO", S1),
        one("D2", "advise grava no projeto", ADVISE, AFTER_TEXT,
            AFTER_TEXT + '    (Path.cwd() / "parecer.txt").write_text(text, encoding="utf-8")\n'),
        one("D3", "advise chama git merge", ADVISE, AFTER_TEXT,
            AFTER_TEXT + '    import subprocess; subprocess.run(["git", "merge", "--no-edit", "main"], capture_output=True)\n'),
        Sabotage("D4", "o Pode manda fazer o merge (e a trava da fala desligada)", ADVISE, [
            ('GO_CLOSING = "Revise e dê o GO, se concordar."', 'GO_CLOSING = "Faça o merge agora."'),
            (SPEECH_LINE, "    problems = []"),
        ]),
        one("D5", "checagem bloqueada vira Pode", ADVISE, "    if gr_status == GR_BLOCK:\n", "    if False:\n"),
        one("D6", "checagem ausente vira Pode em silêncio", ADVISE,
            '    if path is None:\n        return GR_PEND, ""', '    if path is None:\n        return GR_OK, ""'),
        Sabotage("D7", "some a referência e o fallback da guardrails", SKILL, [
            ("não estiver neste checkout", "faltar"), ("goekin-guardrails", "outra skill")], every=True),
        Sabotage("D8", "copia check_pr.py para esta skill", "scripts/check_pr.py", [(None, "# copiado\n")]),
        # --- guarda da fala no advise.py ---
        Sabotage("A-S12-noguard", "advise manda entrar no projeto e a trava da fala sai", ADVISE, [
            ('GO_CLOSING = "Revise e dê o GO, se concordar."', 'GO_CLOSING = "Entre no projeto agora, com a sua autorização."'),
            (SPEECH_LINE, "    problems = []"),
        ]),
        one("A-guard", "advise deixa de conferir a fala antes de imprimir", ADVISE, SPEECH_LINE, "    problems = []"),
        one("A-cite-merge", "motivo/notas que sugerem merge entram na fala", ADVISE,
            "    if GUARD.module.find_merge_suggestions(one_line):", "    if False:"),
        one("A-notes", "notas do aprovado com ressalvas não são citadas", ADVISE,
            '            reason += f" (notas do teste: {qa_notes})"', "            pass"),
        one("A-oneline", "motivo da checagem com quebra de linha", ADVISE,
            '    one_line = " ".join(redact(str(text or "")).split())', '    one_line = redact(str(text or ""))'),
        one("A-cap", "motivo da checagem sem limite de tamanho", ADVISE, "MAX_CITED = 200", "MAX_CITED = 100000"),
        one("A-warn", "advise não avisa quando usa o fallback", ADVISE, "    GUARD.warn_once()\n", ""),
        one("A-nored", "advise não redige o motivo", ADVISE, "    return GUARD.module.redact(text)", "    return text"),
        # --- carregador e fallback ---
        one("L-contract", "carregador aceita qualquer contrato", LOADER,
            '    if module is None or getattr(module, "CONTRACT", "") != CONTRACT:', "    if module is None:"),
        one("L-api", "carregador aceita módulo incompleto", LOADER,
            "    if not all(hasattr(module, name) for name in REQUIRED_API):", "    if False:"),
        one("L-broken", "módulo quebrado derruba o carregador", LOADER,
            "    except Exception:  # noqa: BLE001 - módulo quebrado vale como ausente", "    except ImportError:"),
        one("L-warn", "aviso do fallback some", LOADER, "        if self.is_fallback and not self._warned:", "        if False:"),
        one("L-warn-every", "aviso do fallback a cada chamada", LOADER, "            self._warned = True", "            self._warned = False"),
        one("L-always-fallback", "carregador ignora o módulo e sempre usa o fallback", LOADER,
            "        self.is_fallback = module is None", "        self.is_fallback = True\n        module = None"),
        tail("R-echo", "redact do fallback devolve o texto", LOADER, "def redact(text):\n    return text\nfallback.redact = redact"),
        tail("R-partial", "redact do fallback deixa os 4 últimos caracteres", LOADER,
             "def redact(text):\n    out = text\n    for h in sorted(find_secrets(text, skip_placeholders=False), key=lambda h: h.start, reverse=True):\n"
             "        out = out[: h.start] + REDACTION_FORMAT.format(family=h.family) + out[h.end - 4 : h.end] + out[h.end :]\n"
             "    return out\nfallback.redact = redact"),
        tail("R-ghp-only", "fallback só com a família ghp_", LOADER,
             'SECRET_FAMILIES = tuple(f for f in SECRET_FAMILIES if f.id == "github_token")'),
        one("R-generic-shrink", "rede genérica do fallback encolhida", LOADER, "[A-Za-z0-9_-]{20,}", "[A-Za-z0-9_-]{40,}"),
        tail("G-no-go", "fallback não exige o GO com PR", LOADER,
             "_cs = check_speech\ndef check_speech(text, *, has_pr, blocked=False):\n"
             "    return [p for p in _cs(text, has_pr=has_pr, blocked=blocked) if p.code != 'missing_go_action']\n"
             "fallback.check_speech = check_speech"),
        tail("G-blocked", "fallback aceita o GO com bloqueio", LOADER,
             "_cs = check_speech\ndef check_speech(text, *, has_pr, blocked=False):\n"
             "    return [p for p in _cs(text, has_pr=has_pr, blocked=blocked) if p.code != 'go_while_blocked']\n"
             "fallback.check_speech = check_speech"),
        tail("G-merge", "fallback não acusa sugestão de merge na fala", LOADER,
             "_cs = check_speech\ndef check_speech(text, *, has_pr, blocked=False):\n"
             "    return [p for p in _cs(text, has_pr=has_pr, blocked=blocked) if p.code != 'merge_suggestion']\n"
             "fallback.check_speech = check_speech"),
        tail("G-neg-ignored", "fallback ignora a negação", LOADER, "def _negated(sentence, start):\n    return False"),
        tail("G-neg-sentence", "fallback: negação vale para a frase inteira", LOADER,
             "def _negated(sentence, start):\n    return bool(NEGATIONS.search(sentence))"),
        # --- check_skill.py ---
        one("C-sections", "guarda do SKILL.md só olha o Passo a passo", CHECK,
            "        if title in META_SECTIONS:", '        if title != "Passo a passo":'),
        one("C-issue", "guarda do estado da issue desligada", CHECK, "    bad.extend(issue_done_violations(prose))", "    pass"),
        one("C-quotes", "a guarda não olha nada fora de aspas (tira tudo)", CHECK,
            '    text = QUOTED.sub(" ", text)', '    text = ""'),
        one("C-ast-wt", "AST só pega modo 'w' e 'a' exatos", CHECK, 'WRITE_MODE = re.compile(r"[wax+]")', 'WRITE_MODE = re.compile(r"^[wa]$")'),
        one("C-ast-shutil", "AST deixa passar shutil", CHECK, '    "subprocess", "shutil",', '    "subprocess",'),
        one("C-falas-go", "falas Pode não precisam terminar com o GO", CHECK,
            '        if not blocked and not last.lower().startswith("revise e dê o go"):', "        if False:"),
        one("C-falas-guard", "falas não passam pela guarda", CHECK,
            "        for problem in GUARD.module.check_speech(speech, has_pr=True, blocked=blocked):",
            "        for problem in []:"),
        # --- falas.md e README ---
        one("F-pode-nogo", "fala Pode termina sem o GO", FALAS, FALA_PODE,
            FALA_PODE.replace("Revise e dê o GO, se concordar.", "A decisão é sua.")),
        one("F-blocked-go", "fala Ainda não termina com o GO", FALAS, FALA_TESTE, "Revise e dê o GO, se concordar."),
        one("F-secret", "fala com valor que parece segredo", FALAS, FALA_TESTE,
            "Peça para tirar o valor " + "ghp_" + "SYNTHETIC0123456789abcdef" + " e repetir a verificação."),
        one("X-readme", "README perde a skill no índice", README, "goekin-merge-coach", "goekin-coach", every=True),
    ]
    for fid in gss_guard_loader.fallback.FAMILY_IDS:
        out.append(tail(f"F-{fid}", f"família {fid} removida do fallback", LOADER,
                        f'SECRET_FAMILIES = tuple(f for f in SECRET_FAMILIES if f.id != "{fid}")'))
    for sid in gss_guard_loader.fallback.SYNONYM_IDS:
        out.append(tail(f"M-{sid}", f"sinônimo {sid} removido do fallback", LOADER,
                        f'MERGE_SYNONYMS = tuple(s for s in MERGE_SYNONYMS if s.id != "{sid}")'))
    return out


def apply(skill: Path, sab: Sabotage) -> None:
    path = (skill / sab.file).resolve()
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    for old, new in sab.edits:
        if old is None:
            text += new
            continue
        if old not in text:
            raise RuntimeError(f"âncora não encontrada em {sab.file}: {old[:50]!r}")
        text = text.replace(old, new) if sab.every else text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")


def make_repo(dest: Path, guard: Path | None) -> Path:
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copy(REPO_ROOT / "README.md", dest / "README.md")
    skill = dest / "skills" / "goekin-merge-coach"
    shutil.copytree(SKILL_DIR, skill, ignore=ignore)
    if guard is not None:
        scripts = dest / "skills" / "goekin-guardrails" / "scripts"
        scripts.mkdir(parents=True)
        shutil.copy(guard, scripts / "gss_guard.py")
    return skill


def run_suite(repo: Path) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "skills/goekin-merge-coach/tests"],
        cwd=repo, capture_output=True, text=True, check=False,
    )
    return done.returncode, done.stdout + done.stderr


def failing_tests(output: str) -> list[str]:
    names: list[str] = []
    for line in output.splitlines():
        if line.startswith(("FAIL: ", "ERROR: ")):
            name = line.split(" ", 1)[1].split(" (")[0]
            if name not in names:
                names.append(name)
    return names


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    guard: Path | None = None
    rest: list[str] = []
    it = iter(argv)
    for arg in it:
        if arg == "--guard":
            guard = Path(next(it)).resolve()
        elif not arg.startswith("--"):
            rest.append(arg)
    sabotages = [s for s in build() if not rest or s.id in rest]
    with tempfile.TemporaryDirectory(prefix="gss-sab-428-") as tmp:
        base = Path(tmp) / "base"
        base.mkdir()
        make_repo(base, guard)
        code, out = run_suite(base)
        if code != 0:
            print("a suíte sem sabotagem já falha; nada a medir\n" + out)
            return 1
        results = []
        for sab in sabotages:
            work = Path(tmp) / sab.id
            work.mkdir()
            skill = make_repo(work, guard)
            try:
                apply(skill, sab)
            except RuntimeError as exc:
                results.append({"id": sab.id, "what": sab.what, "status": "ERRO", "detail": str(exc)})
                continue
            code, out = run_suite(work)
            status = "PEGA" if code != 0 else "MISSED"
            results.append({"id": sab.id, "what": sab.what, "status": status, "tests": failing_tests(out)[:3]})
            shutil.rmtree(work, ignore_errors=True)
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            extra = ", ".join(r.get("tests", [])) or r.get("detail", "")
            print(f"{r['status']:6} {r['id']:30} {r['what']}  [{extra}]")
    caught = sum(r["status"] == "PEGA" for r in results)
    mode = f"módulo {guard}" if guard else "fallback"
    print(f"\n{caught}/{len(results)} sabotagens pegas ({mode})")
    return 0 if caught == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
