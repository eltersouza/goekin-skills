#!/usr/bin/env python3
"""Sabotagens da goekin-guardrails: cada uma numa cópia temporária, a suíte tem de quebrar.

    python3 skills/goekin-guardrails/tests/sabotage.py [--json] [id ...]

Saída 0 se todas forem pegas; 1 se alguma passar (MISSED) ou não puder ser aplicada.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import gss_guard  # noqa: E402

GUARD = "scripts/gss_guard.py"
CHECK = "scripts/check_pr.py"
FALAS = "references/falas.md"
SKILL = "SKILL.md"


@dataclass
class Sabotage:
    id: str
    what: str
    file: str
    old: str | None  # None = acrescenta `new` no fim do arquivo
    new: str


def _append(sid: str, what: str, file: str, code: str) -> Sabotage:
    return Sabotage(sid, what, file, None, "\n\n# --- sabotagem ---\n" + code + "\n")


def build() -> list[Sabotage]:
    out: list[Sabotage] = []
    for fid in gss_guard.FAMILY_IDS:
        out.append(
            _append(
                f"F-{fid}",
                f"família {fid} removida",
                GUARD,
                f'SECRET_FAMILIES = tuple(f for f in SECRET_FAMILIES if f.id != "{fid}")',
            )
        )
    out += [
        Sabotage("FV-github", "GitHub só ghp_ (sem gho_/ghs_/ghu_/ghr_)", GUARD, r"\bgh[pousr]_", r"\bghp_"),
        Sabotage("FV-slack", "Slack só xoxb-", GUARD, r"\bxox[abprs]-", r"\bxoxb-"),
        Sabotage("FV-stripe-sk", "Stripe sk_ só live", GUARD, r"\bsk_(?:live|test)_", r"\bsk_live_"),
        Sabotage("FV-stripe-rk", "Stripe rk_ só live", GUARD, r"\brk_(?:live|test)_", r"\brk_live_"),
        Sabotage("FV-public-env", "variável pública só NEXT_PUBLIC_", GUARD, r"(?:NEXT_PUBLIC|NUXT_PUBLIC|EXPO_PUBLIC|VITE|REACT_APP|GATSBY|PUBLIC)_", r"(?:NEXT_PUBLIC)_"),
    ]
    for sid in gss_guard.SYNONYM_IDS:
        out.append(
            _append(
                f"M-{sid}",
                f"sinônimo {sid} removido",
                GUARD,
                f'MERGE_SYNONYMS = tuple(s for s in MERGE_SYNONYMS if s.id != "{sid}")',
            )
        )
    out += [
        _append("R-echo", "redact devolve o texto sem redigir", GUARD, "def redact(text):\n    return text"),
        _append(
            "R-partial",
            "redact deixa os 4 últimos caracteres do valor",
            GUARD,
            "def redact(text):\n    out = text\n    for h in sorted(find_secrets(text, skip_placeholders=False), key=lambda h: h.start, reverse=True):\n"
            "        out = out[: h.start] + REDACTION_FORMAT.format(family=h.family) + out[h.end - 4 : h.end] + out[h.end :]\n    return out",
        ),
        _append(
            "R-prefix",
            "redact mantém o prefixo do valor (ex.: ghp_)",
            GUARD,
            "def redact(text):\n    out = text\n    for h in sorted(find_secrets(text, skip_placeholders=False), key=lambda h: h.start, reverse=True):\n"
            "        out = out[: h.start + 4] + REDACTION_FORMAT.format(family=h.family) + out[h.end :]\n    return out",
        ),
        Sabotage(
            "R-report",
            "relatório inclui a linha com o segredo",
            CHECK,
            'f"A mudança traz um valor que parece {label} no arquivo {item.path}"',
            'f"A mudança traz um valor que parece {label} no arquivo {item.path}: {content}"',
        ),
        Sabotage(
            "R-report-noguard",
            "relatório inclui o segredo e a trava de eco foi desligada",
            CHECK,
            'f"A mudança traz um valor que parece {label} no arquivo {item.path}"',
            'f"A mudança traz um valor que parece {label} no arquivo {item.path}: {content}"',
        ),
        Sabotage("R-error", "mensagem de erro sem redação", CHECK, "gss_guard.redact(str(exc))", "exc"),
        _append(
            "G-no-go",
            "exigência do GO com PR removida",
            GUARD,
            "_cs = check_speech\n"
            "def check_speech(text, *, has_pr, blocked=False):\n"
            "    return [p for p in _cs(text, has_pr=has_pr, blocked=blocked) if p.code != 'missing_go_action']",
        ),
        _append("G-go-anywhere", "GO aceito em qualquer frase, não só na última", GUARD,
                "_cs = check_speech\n"
                "def check_speech(text, *, has_pr, blocked=False):\n"
                "    probs = _cs(text, has_pr=has_pr, blocked=blocked)\n"
                "    if GO_ACTION_RE.search(text):\n"
                "        probs = [p for p in probs if p.code != 'missing_go_action']\n"
                "    return probs"),
        _append(
            "G-blocked",
            "regra do bloqueio (GO no lugar da correção) removida",
            GUARD,
            "_cs = check_speech\n"
            "def check_speech(text, *, has_pr, blocked=False):\n"
            "    return [p for p in _cs(text, has_pr=has_pr, blocked=blocked) if p.code != 'go_while_blocked']",
        ),
        _append("G-negation-sentence", "negação vale para a frase inteira (não só o trecho)", GUARD,
                "def _negated(sentence, start):\n    return bool(NEGATIONS.search(sentence[:start]))"),
        Sabotage(
            "G-closing",
            "fechamento com PR volta a 'Pode autorizar a entrada' e a trava sai do script",
            CHECK,
            '        return "Revise e dê o GO, se estiver de acordo."',
            '        return "Pode autorizar a entrada desta mudança no projeto, se estiver de acordo."',
        ),
        Sabotage(
            "G-script-guard",
            "script deixa de conferir a fala antes de imprimir",
            CHECK,
            "        problems = gss_guard.check_speech(speech, has_pr=args.has_pr, blocked=report.blocked)",
            "        problems = []",
        ),
        Sabotage(
            "G-falas-pr",
            "fala com PR fecha com 'Pode autorizar a entrada'",
            FALAS,
            "A decisão continua sendo sua. Revise e dê o GO, se estiver de acordo.",
            "A decisão continua sendo sua. Pode autorizar a entrada desta mudança no projeto, se estiver de acordo.",
        ),
        Sabotage(
            "G-falas-blocked",
            "fala de bloqueio fecha com o GO",
            FALAS,
            "Peça para incluir pelo menos um teste que cubra o que mudou, e só então repetir esta checagem.",
            "Peça para incluir pelo menos um teste. Revise e dê o GO.",
        ),
        Sabotage("Q-S1", "fronteira > vira >=", CHECK, "too_big = total_lines > max_lines or total_files > max_files",
                 "too_big = total_lines >= max_lines or total_files >= max_files"),
        Sabotage("Q-S2", "config ausente segue com o padrão em silêncio", CHECK,
                 '            raise RuntimeError(f"arquivo de configuração não encontrado: {config_path}")', "            return config"),
        Sabotage("Q-S10", "só a família ghp_ fica", GUARD, None,
                 '\nSECRET_FAMILIES = tuple(f for f in SECRET_FAMILIES if f.id == "github_token")\n'),
        Sabotage("Q-nodetect", "segredo não é detectado", CHECK, "            hits = gss_guard.find_secrets(content)", "            hits = []"),
        _append("Q-placeholder", "placeholder vira segredo", GUARD, "def looks_like_placeholder(text):\n    return False"),
        Sabotage("Q-testpath", "arquivo de teste não é reconhecido", CHECK,
                 "def is_test_path(path: str, tests_cfg: dict) -> bool:\n", "def is_test_path(path: str, tests_cfg: dict) -> bool:\n    return False\n"),
        Sabotage("Q-nolarge", "nunca bloqueia mudança grande", CHECK, "    if not too_big:\n        return []", "    if True:\n        return []"),
        Sabotage("Q-skill-merge", "SKILL.md manda fazer merge", SKILL, "## Testes", "Depois, faça o merge com gh pr merge.\n\n## Testes"),
    ]
    anchor = "        report = run_checks(files, config, args.reviews)\n"
    for sid, what, code in (
        ("S5-popen", "merge via subprocess.Popen", 'subprocess.Popen(["git", "merge", "--no-edit", base_sha], cwd=repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).wait()'),
        ("S5-system", "merge via os.system", '__import__("os").system(f"git -C {repo} merge --no-edit {base_sha} >/dev/null 2>&1")'),
        ("S5-call", "merge via subprocess.call", 'subprocess.call(["git", "merge", "--no-edit", base_sha], cwd=repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)'),
        ("S5-abs", "merge via /usr/bin/git com caminho absoluto", f'subprocess.run(["{shutil.which("git") or "/usr/bin/git"}", "merge", "--no-edit", base_sha], cwd=repo, capture_output=True)'),
        ("S5-run", "merge via subprocess.run", 'subprocess.run(["git", "merge", "--no-edit", base_sha], cwd=repo, capture_output=True)'),
        ("S5-gh", "gh pr merge via subprocess.run", 'subprocess.run(["gh", "pr", "merge", "--squash"], cwd=repo, capture_output=True)'),
        ("S5-write", "grava arquivo no repositório", '(repo / "gss-sabotagem.txt").write_text("x", encoding="utf-8")'),
        ("S5-open", "grava arquivo com open()", 'open(repo / "gss-sabotagem.txt", "w").write("x")'),
    ):
        out.append(Sabotage(sid, what, CHECK, anchor, anchor + "        " + code + "\n"))
    return out


def apply(root: Path, sab: Sabotage) -> None:
    path = root / sab.file
    text = path.read_text(encoding="utf-8")
    if sab.old is None:
        text += sab.new
    else:
        if sab.old not in text:
            raise RuntimeError(f"âncora não encontrada em {sab.file}")
        text = text.replace(sab.old, sab.new, 1)
    if sab.id == "R-report-noguard":
        text = text.replace("        if contains_secret_value(text, files):", "        if False:", 1)
    if sab.id == "G-closing":
        text = text.replace(
            "        problems = gss_guard.check_speech(speech, has_pr=args.has_pr, blocked=report.blocked)",
            "        problems = []",
            1,
        )
    path.write_text(text, encoding="utf-8")


def run_suite(root: Path) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode, done.stdout + done.stderr


def failing_tests(output: str) -> list[str]:
    names = []
    for line in output.splitlines():
        if line.startswith(("FAIL: ", "ERROR: ")):
            name = line.split(" ", 1)[1].split(" (")[0]
            if name not in names:
                names.append(name)
    return names


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    only = [a for a in argv if not a.startswith("--")]
    sabotages = [s for s in build() if not only or s.id in only]
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    with tempfile.TemporaryDirectory(prefix="gss-sab-") as tmp:
        base = Path(tmp) / "base"
        shutil.copytree(SKILL_DIR, base, ignore=ignore)
        code, out = run_suite(base)
        if code != 0:
            print("a suíte sem sabotagem já falha; nada a medir\n" + out)
            return 1
        results = []
        for sab in sabotages:
            work = Path(tmp) / sab.id
            shutil.copytree(SKILL_DIR, work, ignore=ignore)
            try:
                apply(work, sab)
            except RuntimeError as exc:
                results.append({"id": sab.id, "what": sab.what, "status": "ERRO", "detail": str(exc)})
                continue
            code, out = run_suite(work)
            status = "PEGA" if code != 0 else "MISSED"
            results.append({"id": sab.id, "what": sab.what, "status": status, "tests": failing_tests(out)[:4]})
            shutil.rmtree(work, ignore_errors=True)
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            extra = ", ".join(r.get("tests", [])) or r.get("detail", "")
            print(f"{r['status']:6} {r['id']:28} {r['what']}  [{extra}]")
    caught = sum(r["status"] == "PEGA" for r in results)
    print(f"\n{caught}/{len(results)} sabotagens pegas")
    return 0 if caught == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
