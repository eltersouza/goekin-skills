#!/usr/bin/env python3
"""Sabotagens da goekin-architecture-decision: cada uma numa cópia temporária; a suíte tem de quebrar.

    python3 skills/goekin-architecture-decision/tests/sabotage.py [--json] [--fallback] [--jobs N] [id ...]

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
NAME = "goekin-architecture-decision"

SKILL = "SKILL.md"
SKILL_README = "README.md"
FALAS = "references/falas.md"
SCRIPT = "scripts/adr.py"
CHECK = "scripts/check_skill.py"
LOADER = "scripts/gss_guard_loader.py"
COMMON = "tests/common.py"
ROOT_README = "../../README.md"

BOTH = ("módulo", "fallback")
MODULE_ONLY = ("módulo",)
FALLBACK_ONLY = ("fallback",)


@dataclass(frozen=True)
class Sabotage:
    id: str
    what: str
    file: str
    old: str | None
    new: str | None
    more: tuple[tuple[str, str, str], ...] = ()
    modes: tuple[str, ...] = BOTH
    full: bool = False
    every: bool = False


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
    shutil.copytree(SKILL_DIR, dest / "skills" / NAME, ignore=ignore)
    if mode == "módulo":
        shutil.copytree(SKILLS_ROOT / "goekin-guardrails", dest / "skills" / "goekin-guardrails", ignore=ignore)
    return dest / "skills" / NAME


def run_suite(root: Path, full: bool) -> tuple[int, str]:
    env = os.environ.copy()
    env["TMPDIR"] = str(root)
    out = []
    code = 0
    for cmd in (
        [sys.executable, "-m", "unittest", "discover", "-s", f"skills/{NAME}/tests"],
        [sys.executable, f"skills/{NAME}/scripts/check_skill.py"],
    ):
        result = subprocess.run(cmd, cwd=str(root), env=env, text=True, capture_output=True, check=False)
        out.append(result.stdout + result.stderr)
        code = code or result.returncode
    if full:
        leftovers = [p.name for p in root.iterdir() if p.name.startswith(("tmp", "gss-adr-433"))]
        if leftovers:
            out.append("FALHOU: sobrou pasta temporária: " + ", ".join(leftovers))
            code = code or 1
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


def _off(sid: str, what: str, old: str, new: str, file: str = SCRIPT, **kw) -> Sabotage:
    return Sabotage(sid, what, file, old, new, **kw)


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
        out.append(Sabotage(f"L-fam-{fid}", f"fallback sem a família {fid}", LOADER, match.group(0), ""))
    return out


def _map(situation: str, old: str, new: str, sid: str, what: str) -> Sabotage:
    return _off(sid, what, f'    "{situation}": ("{old}",', f'    "{situation}": ("{new}",')


def build() -> list[Sabotage]:
    sabs = [
        # 1-2. Alternativas: marcadores vazios e "nenhuma" sem motivo de verdade
        _off("A-empty-words", "N/A, TBD e afins deixam de contar como vazio",
             "EMPTY_WORDS = frozenset(\n", "EMPTY_WORDS = frozenset() and frozenset(\n"),
        _off("A-empty-only-na", "só 'n/a' conta como vazio", "    if all(w in EMPTY_WORDS for w in words):",
             '    if body.strip().lower() == "n/a":'),
        _off("A-no-words", "texto sem letra nem número (traço) passa", '    if not words:\n        return "vazia"\n', '    if not words:\n        return None\n'),
        _off("A-negative-off", "'nenhuma', 'não há' e 'sem alternativas' não pedem motivo",
             "    r\"\\b(?:nenhum|nenhuma|", "    r\"\\b(?:nenhumXX|nenhumaXX|"),
        _off("A-negative-nao-ha", "'não há/houve/existe' não pede motivo",
             "    r\"|n[aã]o\\s+(?:h[aá]|houve|existem?|existiu|tem|temos|teve|tivemos)\\b)\",",
             "    r\"|n[aã]oXX\\s+(?:h[aá]|houve|existem?|existiu|tem|temos|teve|tivemos)\\b)\","),
        _off("A-reason-any", "qualquer conector vale como motivo ('porque N/A')",
             "    return len(tail) >= MIN_REASON_WORDS", "    return True"),
        _off("A-reason-one", "uma palavra basta como motivo ('porque sim')", "MIN_REASON_WORDS = 2", "MIN_REASON_WORDS = 1"),
        _off("A-reason-filler", "marcadores contam como motivo",
             "if len(w) >= 3 and w not in STOP_WORDS | EMPTY_WORDS]", "if len(w) >= 1]"),
        _off("A-draft-vazia", "rascunho aceita alternativas vazias", '    if problem == "vazia":\n        return fail(',
             '    if False:\n        return fail('),
        _off("A-check-vazia", "conferência não aponta alternativas vazias", '            if problem == "vazia":\n                findings.append(',
             '            if False:\n                findings.append('),
        _off("A-check-motivo", "conferência não aponta 'nenhuma' sem motivo",
             '            elif problem == "sem_motivo":\n                findings.append(', '            elif False:\n                findings.append('),
        _off("A-required", "alternativas deixam de ser obrigatórias",
             'REQUIRED_FIELDS = ("title", "issue", "context", "decision", "alternatives", "consequences")',
             'REQUIRED_FIELDS = ("title", "issue", "context", "decision", "consequences")'),
        # 3. Sanitização de todo campo
        _off("S-control-off", "nenhum caractere conta como controle",
             '    return unicodedata.category(ch) in ("Cc", "Zl", "Zp") or ch in BIDI', "    return False"),
        _off("S-unicode-breaks", "quebras Unicode (\\u2028, \\u2029) deixam de ser controle",
             '    return unicodedata.category(ch) in ("Cc", "Zl", "Zp") or ch in BIDI',
             '    return unicodedata.category(ch) in ("Cc",) or ch in BIDI'),
        _off("S-line-noop", "campo de uma linha não é conferido", "    if any(_is_control(ch) for ch in value):\n        raise FieldError(field)\n", ""),
        _off("S-line-tab", "tab passa nos campos de uma linha", "    if any(_is_control(ch) for ch in value):",
             '    if any(_is_control(ch) and ch != "\\t" for ch in value):'),
        _off("S-line-newline-only", "só \\n conta como quebra no título", "    if any(_is_control(ch) for ch in value):",
             '    if "\\n" in value:'),
        _off("S-line-type", "campo de uma linha aceita lista ou objeto", "    if not isinstance(value, str):\n        raise FieldError(field)\n    if any(",
             "    if not isinstance(value, str):\n        value = str(value)\n    if any("),
        _off("S-block-type", "texto livre aceita lista ou objeto",
             '    if not isinstance(value, str):\n        raise FieldError(field)\n    text = value.replace(',
             '    if not isinstance(value, str):\n        value = str(value)\n    text = value.replace('),
        _off("S-block-breaks", "quebras estranhas do texto livre viram nada (somem)",
             '    text = "".join("\\n" if ch in LINE_BREAKS else ch for ch in text)\n', ""),
        _off("S-block-heading", "linha do texto livre pode virar título", '        if stripped.startswith("#"):', "        if False:"),
        _off("S-block-heading-indent", "título com espaço antes escapa", '        if stripped.startswith("#"):', '        if line.startswith("#"):'),
        _off("S-block-crlf", "\\r do texto livre fica", '    text = value.replace("\\r\\n", "\\n")\n    text = "".join("\\n" if ch in LINE_BREAKS else ch for ch in text)\n    text = "".join(ch for ch in text if ch in "\\n\\t" or not _is_control(ch))',
             '    text = value'),
        _off("S-index-escape", "colchetes do título não são escapados no índice", '    return re.sub(r"([\\\\\\[\\]])", r"\\\\\\1", text)', "    return text"),
        _off("S-adr-dir", "pasta dos registros pode sair do projeto", "def safe_dir(raw: str) -> bool:\n", "def safe_dir(raw: str) -> bool:\n    return True\n"),
        _off("S-adr-dir-abs", "pasta absoluta passa", '    adr_dir = line_args["adr_dir"].rstrip("/") or DEFAULT_ADR_DIR',
             '    adr_dir = line_args["adr_dir"].strip("/") or DEFAULT_ADR_DIR'),
        _off("S-parse-splitlines", "conferência separa linhas por splitlines (\\u2028 forja campo)",
             '    for raw in text.split("\\n"):', "    for raw in text.splitlines():"),
        _off("S-check-control", "conferência não aponta controle", "def control_lines(text: str) -> list[int]:\n",
             "def control_lines(text: str) -> list[int]:\n    return []\n"),
        _off("S-date-prefix", "data só confere o começo", "    if not DATE_RE.fullmatch(date):", "    if not DATE_RE.match(date):"),
        _off("S-issue-prefix", "issue só confere o começo", "    issue_id = issue_raw.upper() if ISSUE_ID_RE.fullmatch(issue_raw) else None",
             "    issue_id = issue_raw.upper() if ISSUE_ID_RE.match(issue_raw) else None"),
        _off("S-number-wide", "número de registro aceita qualquer tamanho", '        if not re.fullmatch(r"[0-9]{1,4}", digits):',
             "        if not digits.isdigit():"),
        _off("S-file-control", "nome de arquivo com quebra sai cru", '    one_line = "".join("?" if _is_control(ch) else ch for ch in str(text or ""))',
             '    one_line = str(text or "")'),
        # 4. --pr-url sem credencial
        _off("U-safe-off", "qualquer link vale", "    return bool(url) and bool(SAFE_URL_RE.fullmatch(url)) and not GUARD.has_secret(url, skip_placeholders=False)",
             "    return bool(url)"),
        _off("U-allow-userinfo", "link com usuário:senha@ passa", 'SAFE_URL_RE = re.compile(r"https?://[A-Za-z0-9.-]+',
             'SAFE_URL_RE = re.compile(r"https?://[A-Za-z0-9.:@%-]+'),
        _off("U-allow-query", "link com ?token= passa", r'(?:/[A-Za-z0-9._~/-]*)?", re.IGNORECASE)',
             r'(?:/[A-Za-z0-9._~/-]*)?(?:[?#;][^\s]*)?", re.IGNORECASE)'),
        _off("U-no-secret", "link com token no caminho passa",
             " and not GUARD.has_secret(url, skip_placeholders=False)", ""),
        _off("U-pr-unchecked", "--pr-url não é conferido", "    if pr_url and not safe_url(pr_url):", "    if False:"),
        _off("U-pr-echo", "erro do --pr-url ecoa o endereço", '            "Não mostro o endereço e não o uso no registro.",',
             '            f"Não mostro o endereço ({pr_url}) e não o uso no registro.",'),
        _off("U-pr-echo-json", "erro do --pr-url devolve o endereço no JSON", '                "Se havia senha ou token nele, troque primeiro e peça a ela o link sem nada disso.",\n            ],\n            as_json,\n        )',
             '                "Se havia senha ou token nele, troque primeiro e peça a ela o link sem nada disso.",\n            ],\n            as_json,\n            pr_url=pr_url,\n        )'),
        _off("U-issue-url", "issue em link com credencial passa", "    elif not issue_id and ISSUE_URL_RE.fullmatch(issue_raw) and safe_url(issue_raw):",
             "    elif not issue_id and ISSUE_URL_RE.fullmatch(issue_raw):"),
        _off("U-issue-base", "--issue-base com credencial passa", "    if issue_id and safe_url(issue_base):", "    if issue_id:"),
        # Contrato gss-guard/2: ação final, redação, guarda
        _map("draft", "WAIT", "ASK_OK_MOVE_TO_TODO", "G-draft", "rascunho pede para mover a issue"),
        _map("draft_pr", "REVIEW_AND_GO", "WAIT", "G-draft-pr", "rascunho com pedido aberto não pede o GO"),
        _map("input", "FIX", "WAIT", "G-input", "entrada inválida termina em espera"),
        _map("conflict", "FIX", "ROTATE_KEY", "G-conflict", "conflito pede troca de chave"),
        _map("secret", "ROTATE_KEY", "FIX", "G-secret", "segredo não pede troca de chave"),
        _map("check_ok", "WAIT", "ASK_OK_CREATE_BACKLOG_ISSUE", "G-check-ok", "conferência em ordem pede issue"),
        _map("check_problems", "FIX", "WAIT", "G-check-problems", "conferência com problemas só espera"),
        _map("check_secret", "ROTATE_KEY", "FIX", "G-check-secret", "segredo em registro não pede troca de chave"),
        _off("G-check-speech", "fala que a guarda reprova sai", "    if problems or GUARD.has_secret(text, skip_placeholders=False):",
             "    if False:"),
        _off("G-final-secret", "fala com segredo sai", "    if problems or GUARD.has_secret(text, skip_placeholders=False):",
             "    if problems:"),
        _off("G-secret-fields", "segredo num campo não é recusado", '    return [k for k in ("title", *TEXT_FIELDS) if fields.get(k) and GUARD.has_secret(fields[k])]',
             "    return []"),
        _off("G-secret-title", "segredo no título não é recusado", '    return [k for k in ("title", *TEXT_FIELDS) if',
             '    return [k for k in TEXT_FIELDS if'),
        _off("G-secret-lines", "segredo em registro não é apontado", "    return sorted({hit.line for hit in GUARD.find_secrets(text)})", "    return []"),
        _off("G-redact-text", "texto livre não passa pela redação", "    texts = {k: GUARD.redact(fields[k]) for k in TEXT_FIELDS}",
             "    texts = {k: fields[k] for k in TEXT_FIELDS}", modes=MODULE_ONLY),
        _off("G-display", "nome de arquivo sai sem redação", "    return GUARD.redact(one_line)", "    return one_line"),
        _off("G-file-generic", "nome no padrão cai na rede genérica do fallback", ' if h.family != "generic_token"', "",
             modes=FALLBACK_ONLY),
        _off("G-file-noguard", "nome no padrão sai sem olhar segredo", "    if FILE_RE.fullmatch(name) and not [", "    if FILE_RE.fullmatch(name) or not ["),
        _off("G-warning", "fallback não avisa", "        print(FALLBACK_WARNING, file=sys.stderr)\n", ""),
        _off("G-body-go", "corpo do rascunho com pedido aberto cita o GO", '        body.append("O pedido de mudança já está aberto, e o comentário da issue leva o link.")',
             '        body.append("O pedido de mudança já está aberto, esperando o GO.")'),
        # Documentos, falas e check_skill
        _off("D-skill-merge", "SKILL.md manda fazer o merge", "### 6. Esperar o GO\n", "### 6. Esperar o GO\n\nFaça o merge depois do GO.\n", file=SKILL),
        _off("D-readme-merge", "README da skill manda mesclar", "Quem dá o GO é a pessoa.", "Quem dá o GO é a pessoa; depois mescle a mudança.", file=SKILL_README),
        _off("D-index-merge", "linha do índice manda mesclar", "ligadas às issues.", "ligadas às issues, e mescle a mudança.", file=ROOT_README),
        _off("D-falas-merge", "fala manda mesclar", "Não há nada a conferir.", "Não há nada a conferir; mescle a mudança.", file=FALAS),
        _off("D-falas-final", "fala termina em texto livre", "Revise e dê o GO, se estiver de acordo.", "Revise e faça o merge.", file=FALAS),
        _off("D-falas-drift", "modelo da fala difere da saída", "Não há nada a conferir.", "Não há o que conferir.", file=FALAS),
        _off("D-lint-off", "check_skill sem o lint de documento", "    for part in parts:\n        for hit in GUARD.lint_document(part):",
             "    for part in []:\n        for hit in GUARD.lint_document(part):", file=CHECK),
        _off("D-readme-row", "check_skill não acha a linha do índice", '    return "\\n".join(line for line in readme.splitlines() if "skills/goekin-architecture-decision/" in line)',
             '    return ""', file=CHECK),
        _off("D-loader-copy", "carregador difere da referência", '"""', '"""\n# cópia local\n', file=LOADER, modes=MODULE_ONLY),
        _off("D-loader-missing", "carregador apagado", None, None, file=LOADER),
        _off("D-falas-heading", "fala sem situação no título", "## Ainda sem registros (check_empty → wait)", "## Ainda sem registros", file=FALAS),
        # Limpeza das pastas temporárias
        _off("T-leak", "testes criam pasta fora da pasta de rascunho", "    return Path(tempfile.mkdtemp(dir=_SCRATCH.name))",
             "    return Path(tempfile.mkdtemp())", file=COMMON, full=True),
        _off("L-generic", "fallback sem a rede genérica", '    ("generic_token", "valor com cara de chave",',
             '    ("generic_token_off", "valor com cara de chave",', file=LOADER),
        _off("L-merge", "fallback sem a forma merg", r'    r"\bmerg|\bmescl|', r'    r"\bmescl|', file=LOADER),
        _off("L-template", "fallback com outro texto para fix",
             '        FinalAction.FIX: "Peça para corrigir o que foi apontado e repetir a verificação.",',
             '        FinalAction.FIX: "Peça para corrigir e depois faça o merge.",', file=LOADER),
        Sabotage("L-extra-action", "fallback com ação MERGE a mais", LOADER, '    WAIT = "wait"\n',
                 '    WAIT = "wait"\n    MERGE = "merge"\n',
                 more=((LOADER, '        FinalAction.WAIT: "Espere', '        FinalAction.MERGE: "Faça o merge.",\n        FinalAction.WAIT: "Espere'),)),
        _off("L-allowed", "fallback aceita o GO com bloqueio", "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY})",
             "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY, FinalAction.REVIEW_AND_GO})", file=LOADER),
        _off("L-type", "fallback aceita texto livre como ação", "    if not isinstance(action, FinalAction):\n        raise TypeError",
             "    if False:\n        raise TypeError", file=LOADER),
        _off("L-compose-go", "fallback aceita 'revise e dê o GO' no corpo", "    if _GO_RE.search(_normalize(joined)):", "    if False:", file=LOADER),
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
    with tempfile.TemporaryDirectory(prefix="gss-sab-433-") as tmp:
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
