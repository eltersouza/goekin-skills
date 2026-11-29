#!/usr/bin/env python3
"""Sabotagens da goekin-security-review: cada uma numa cópia temporária; a suíte tem de quebrar.

    python3 skills/goekin-security-review/tests/sabotage.py [--json] [--fallback] [--jobs N] [id ...]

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
SCRIPT = "scripts/check_security.py"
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
    shutil.copytree(SKILL_DIR, dest / "skills" / "goekin-security-review", ignore=ignore)
    if mode == "módulo":
        shutil.copytree(SKILLS_ROOT / "goekin-guardrails", dest / "skills" / "goekin-guardrails", ignore=ignore)
    return dest / "skills" / "goekin-security-review"


def run_suite(root: Path, full: bool) -> tuple[int, str]:
    env = os.environ.copy()
    env["TMPDIR"] = str(root)
    env.pop("GSS_SR_INNER", None)
    if not full:
        env["GSS_SR_INNER"] = "1"
    out = []
    code = 0
    for cmd in (
        [sys.executable, "-m", "unittest", "discover", "-s", "skills/goekin-security-review/tests"],
        [sys.executable, "skills/goekin-security-review/scripts/check_skill.py"],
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

COMPOSE = "    return GUARD.compose_speech(body_of(result), rule.final_action, has_pr=rule.has_pr, blocked=rule.blocked)"
CHECK_LINE = "    problems = GUARD.check_speech(text, has_pr=rule.has_pr, blocked=rule.blocked)"
WARN = "        print(FALLBACK_WARNING, file=sys.stderr)\n"
SECRET_SIT = '    if any(f["kind"] == "secrets" for f in findings):\n        return "secret"\n'
CRITICAL_SIT = '    if any(f["severity"] == "critica" for f in findings):\n        return "critical"\n'
WAITING_SIT = '    if any(e.get("waiting") for e in plan):\n        return "waiting"\n'
COUNTS = ('        "counts": severity_counts(findings),\n        "counts_text": severity_count_phrase(findings),\n'
          '        "total": len(findings),')
NOTE_BODY = '    counts = result["counts_text"] + (f" ({note})" if note else "")'
NOTE_REPORT = '    if note:\n        lines.append(f"Atenção: {note}.")\n'
PLAN_SORT = '    candidates.sort(key=lambda e: EFFORT_RANK.get(e["effort"], 9))'
FIND_SORT = '    findings = sorted(found.items, key=lambda f: EFFORT_RANK.get(f["effort"], 9))'
HEAD_BODY = '        f"Este parecer é uma {INDICATION}: {counts}.",'
LIVE_BODY = '        f"{PATTERN_DISCLAIMER[:-1]}; dependências e serviços: {LIVE_PHRASE}.",'
SECRET_BODY2 = '        parts.append("Depois de trocar a chave, tire o valor do código e do histórico; só apagar não resolve.")\n'
CRITICAL_BODY = "        parts.append(f\"Há uma vulnerabilidade crítica ({first['label']}) em {first['evidence']}, com correção sugerida.\")"
LINK_BODY = "            parts.append(f\"Link: `{waiting['url']}`.\")"
SECRET_FOR = "        for hit in GUARD.find_secrets(text):"
CODE_DOC = ('    """Padrões de código: um achado por linha e padrão. Documentação fica de fora."""\n'
            "    for path in files:\n        if not scannable(path) or is_doc(path):")
LGPD_LOOP = ('    fix = "Tire o dado pessoal do recorte e use um exemplo sem valor real."\n'
             "    for path in files:\n        if not scannable(path):")
DEDUPE = '    key = (kind, where, line, "" if kind == "secrets" else title)'
CITE_GO = '    if GUARD.find_merge_suggestions(one_line) or GO_WORD.search(one_line):\n        return ""'
CITE_SECRET = '    if GUARD.has_secret(one_line, skip_placeholders=False):\n        return ""'
CITE_TAG = '        if tag != -1 and "]" not in cut[tag:]:'
URL_SECRET = "    if not url or not SAFE_URL.match(url) or GUARD.has_secret(url, skip_placeholders=False):"
URL_GO = "    if GUARD.find_merge_suggestions(url) or GO_WORD.search(url):\n        return None"
REPORT_GUARD = "    if GUARD.find_merge_suggestions(report) or GUARD.has_secret(report, skip_placeholders=False):"
PLAN_LINE = "            lines.append(f\"- {entry['priority']}. {entry['title']}. {entry['how']}\")"
TOKEN = "ghp_" + "A1b2C3d4E5" * 3 + "F6g7H8"  # sintético, montado aqui para não ficar literal no repositório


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
    return Sabotage(sid, what, SCRIPT, f'    "{situation}": {old},', f'    "{situation}": {new},')


def _off(sid: str, what: str, old: str, new: str, file: str = SCRIPT, **kw) -> Sabotage:
    return Sabotage(sid, what, file, old, new, **kw)


def _phrase_entry(sid: str, what: str, entry: str) -> Sabotage:
    return Sabotage(sid, what, CHECK, entry + "\n", "")


def build() -> list[Sabotage]:
    sabs = [
        # check_security.py: a fala sai da lista fechada, pelo compose_speech
        _off("A-free-text", "ação final em texto livre", "    return Speech(getattr(A, name), has_pr, blocked)",
             "    return Speech(name.lower(), has_pr, blocked)"),
        _off("A-hand-closing", "frase final escrita à mão", COMPOSE,
             '    return "\\n\\n".join(body_of(result)) + "\\n\\nRevise e dê o GO, se concordar."'),
        _off("A-merge-closing", "frase final manda fazer o merge", COMPOSE,
             '    return "\\n\\n".join(body_of(result)) + "\\n\\nFaça o merge."'),
        _off("A-enter-closing", "frase final manda entrar no projeto", COMPOSE,
             COMPOSE + '.replace(" e repit", ", entre no projeto e repit")'),
        _off("A-bypass-compose", "junta corpo e texto fixo sem o compose_speech", COMPOSE,
             '    return "\\n\\n".join(body_of(result) + [GUARD.final_action_text(rule.final_action)])'),
        _off("A-no-check-speech", "não confere a fala com check_speech", CHECK_LINE, "    problems = []"),
        _off("A-exit0-on-guard", "fala que quebra a guarda sai com 0", '        fail(f"O parecer quebrou a guarda ({code}) e não foi impresso.")',
             "        return 0"),
        _off("A-no-warn", "fallback sem o aviso", WARN, ""),
        _map("secret", '("ROTATE_KEY", False, True)', '("REVIEW_AND_GO", True, False)', "A-secret-go", "segredo pede o GO"),
        _map("secret", '("ROTATE_KEY", False, True)', '("FIX", False, True)', "A-secret-fix", "segredo vira fix"),
        _map("secret", '("ROTATE_KEY", False, True)', '("WAIT", False, False)', "A-secret-wait", "segredo vira wait"),
        _map("critical", '("FIX", False, True)', '("ASK_OK_CREATE_BACKLOG_ISSUE", False, False)', "A-critical-backlog",
             "crítica vira pedido de ok para o Backlog, sem bloqueio (a alternativa recusada pelo PM)"),
        _map("critical", '("FIX", False, True)', '("ROTATE_KEY", False, True)', "A-critical-rotate", "crítica vira trocar a chave"),
        _map("critical", '("FIX", False, True)', '("REVIEW_AND_GO", True, False)', "A-critical-go",
             "crítica com pedido esperando pede o GO"),
        _map("critical", '("FIX", False, True)', '("WAIT", False, False)', "A-critical-wait",
             "crítica vira wait"),
        _map("findings", '("ASK_OK_CREATE_BACKLOG_ISSUE", False, False)', '("FIX", False, True)', "A-findings-fix",
             "só achados altos, médios ou baixos viram fix com bloqueio"),
        _map("waiting", '("REVIEW_AND_GO", True, False)', '("WAIT", False, False)', "A-waiting-wait", "pedido esperando vira wait"),
        _map("waiting", '("REVIEW_AND_GO", True, False)', '("REVIEW_AND_GO", False, False)', "A-waiting-nopr", "review_and_go sem has_pr"),
        _map("findings", '("ASK_OK_CREATE_BACKLOG_ISSUE", False, False)', '("ASK_OK_MOVE_TO_TODO", False, False)',
             "A-findings-move", "achados pedem para mover para Todo"),
        _map("findings", '("ASK_OK_CREATE_BACKLOG_ISSUE", False, False)', '("ASK_OK_CREATE_BACKLOG_ISSUE", True, False)',
             "A-findings-pr", "achados com has_pr=True"),
        _map("clean", '("WAIT", False, False)', '("ASK_OK_CREATE_BACKLOG_ISSUE", False, False)', "A-clean-create",
             "recorte limpo pede issue"),
        _off("A-order-waiting", "pedido esperando o GO antes do segredo", SECRET_SIT, WAITING_SIT + SECRET_SIT),
        _off("A-order-critical", "crítica antes do segredo", SECRET_SIT, CRITICAL_SIT + SECRET_SIT),
        _off("A-order-go-critical", "pedido esperando o GO antes da crítica", CRITICAL_SIT + WAITING_SIT,
             WAITING_SIT + CRITICAL_SIT),
        _off("A-plan-secret", "no plano, segredo depois do pedido esperando", '    "segredo_exposto": 0,', '    "segredo_exposto": 3,'),
        _off("A-plan-critical", "no plano, crítica depois do pedido esperando", '    "vulnerabilidade_critica": 1,',
             '    "vulnerabilidade_critica": 3,'),
        _off("A-plan-nosort", "plano sem ordenar", PLAN_SORT, PLAN_SORT.replace("candidates.sort(", "sorted(candidates, ")),
        _off("A-findings-nosort", "achados na ordem inversa antes do corte", FIND_SORT,
             "    findings = list(reversed(found.items))"),
        # Contagem por severidade, sem nota, e o corte de 40
        _off("Q-max-400", "limite de achados vira 400", "MAX_FINDINGS = 40", "MAX_FINDINGS = 400"),
        _off("Q-max-10", "limite de achados vira 10", "MAX_FINDINGS = 40", "MAX_FINDINGS = 10"),
        _off("Q-no-note", "corte sem a nota do total", '    if total <= shown:\n        return ""\n', '    if True:\n        return ""\n'),
        _off("Q-no-note-body", "fala sem a nota do total", NOTE_BODY, '    counts = result["counts_text"]'),
        _off("Q-no-note-report", "relatório sem a nota do total", NOTE_REPORT, ""),
        _off("Q-counts-shown", "contagem só dos achados mostrados", COUNTS,
             COUNTS.replace("(findings)", "(shown)").replace("len(findings)", "len(shown)")),
        _off("Q-dedupe-file", "um achado por arquivo, não por linha", DEDUPE,
             '    key = (kind, where, 0, "" if kind == "secrets" else title)'),
        _off("Q-dedupe-family", "segredo contado por família na mesma linha", DEDUPE, "    key = (kind, where, line, title)"),
        _off("Q-score-body", "fala com nota numérica", HEAD_BODY,
             '        f"Este parecer é uma {INDICATION}, nota 80 de 100: {counts}.",'),
        _off("Q-score-json", "JSON com nota numérica", '            "indication": result["indication"],',
             '            "indication": result["indication"],\n            "score": 80,'),
        _off("Q-zero-hidden", "contagem esconde severidade com zero",
             '        parts.append(f"{counts[key]} {singular if counts[key] == 1 else plural}")',
             '        if counts[key]:\n            parts.append(f"{counts[key]} {singular if counts[key] == 1 else plural}")'),
        _off("Q-disclaimer", "sem a ressalva da busca por padrões",
             'PATTERN_DISCLAIMER = "A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades."',
             'PATTERN_DISCLAIMER = "A busca cobre o projeto inteiro."'),
        _off("Q-indication", "parecer vira selo", 'INDICATION = "indicação, não um selo"', 'INDICATION = "selo de segurança"'),
        _off("Q-live", "sem 'não verificado ao vivo'", 'LIVE_PHRASE = "não verificado ao vivo"', 'LIVE_PHRASE = "verificado"'),
        _off("Q-live-body", "fala sem dependências e serviços", LIVE_BODY, '        f"{PATTERN_DISCLAIMER}",'),
        _off("Q-live-ok", "dependências e serviços dão ok", '    return {"id": item_id, "status": "parcial",',
             '    return {"id": item_id, "status": "ok",'),
        _off("Q-none-ok", "item sem achado vira ok", '        "status": "sem achado",', '        "status": "ok",'),
        _off("Q-json-truncated", "JSON sem truncated", '            "truncated": result["truncated"],\n', ""),
        _off("Q-json-final-id", "JSON sem final_action_id", '            "final_action_id": rule.final_action.value,\n', ""),
        # Corpo da fala por situação
        _off("B-secret-erase", "segredo sem 'só apagar não resolve'", SECRET_BODY2, ""),
        _off("B-secret-waiting", "fala de segredo apresenta o pedido esperando", SECRET_BODY2,
             SECRET_BODY2 + '        parts.append("Há um pedido de mudança pronto, esperando a sua autorização.")\n'),
        _off("B-critical-evidence", "crítica sem a evidência", CRITICAL_BODY,
             "        parts.append(f\"Há uma vulnerabilidade crítica ({first['label']}), com correção sugerida.\")"),
        _off("B-link", "pedido esperando sem o link", LINK_BODY, "            pass"),
        # Segredos: do contrato, também em documentação, nunca o valor
        _off("S-no-find-secrets", "sem find_secrets", SECRET_FOR, "        for hit in []:"),
        _off("S-docs-skip", "segredo em documentação não conta", SECRET_FOR,
             "        for hit in ([] if is_doc(path) else GUARD.find_secrets(text)):"),
        _off("S-service-role", "service_role no cliente não conta", "        if is_client_file(path):", "        if False:"),
        _off("S-leak-title", "valor do segredo no título do achado", '        for hit in GUARD.find_secrets(text):\n            found.add(kind="secrets", severity="critica", title=f"Valor que parece {hit.label}"',
             '        for hit in GUARD.find_secrets(text):\n            found.add(kind="secrets", severity="critica", title=f"Valor que parece {hit.label} {text[hit.start:hit.end]}"'),
        _off("S-leak-unguarded", "valor do segredo no relatório, sem a guarda do relatório",
             '        for hit in GUARD.find_secrets(text):\n            found.add(kind="secrets", severity="critica", title=f"Valor que parece {hit.label}"',
             '        for hit in GUARD.find_secrets(text):\n            found.add(kind="secrets", severity="critica", title=f"Valor que parece {hit.label} {text[hit.start:hit.end]}"',
             more=((SCRIPT, REPORT_GUARD, "    if False:"),)),
        _off("S-own-regex", "varredura própria de segredos", "MAX_CITED = 120\n",
             'MAX_CITED = 120\nSECRET_PATTERNS = (re.compile(r"ghp_"),)\n'),
        # Citação e filtros
        _off("C-half-tag", "corte deixa meia marca [REDACT", CITE_TAG, "        if False:"),
        _off("C-go", "caminho com GO ou merge sai citado", CITE_GO, '    if False:\n        return ""'),
        _off("C-secret", "caminho com segredo sai citado", CITE_SECRET, '    if False:\n        return ""'),
        _off("C-redact", "caminho sem redação", '    one_line = " ".join(redact(str(text or "")).split())',
             '    one_line = " ".join(str(text or "").split())'),
        _off("C-id-go", "id com GO passa", '    return ident if SAFE_ID.match(ident) and not GO_WORD.search(ident) else ""',
             '    return ident if SAFE_ID.match(ident) else ""'),
        _off("C-url-secret", "link com segredo passa", URL_SECRET, "    if not url or not SAFE_URL.match(url):"),
        _off("C-url-go", "link com GO ou merge passa", URL_GO, "    if False:\n        return None"),
        _off("C-plan-colon", "linha do plano com ': ' (o fallback acusa)", PLAN_LINE,
             "            lines.append(f\"- {entry['priority']}. {entry['title']}: {entry['how']}\")", modes=("fallback",)),
        # Os 5 padrões críticos e os de execução insegura
        _off("P-eval", "sem eval", r'("uso de eval", re.compile(r"(?<![\w.$])eval\s*\(")),',
             r'("uso de eval", re.compile(r"(?<![\w.$])evalx\s*\(")),'),
        _off("P-eval-method", "model.eval() volta a contar", r're.compile(r"(?<![\w.$])eval\s*\(")', r're.compile(r"\beval\s*\(")'),
        _off("P-pickle", "sem pickle", r're.compile(r"\bpickle\.loads?\s*\(")', r're.compile(r"\bpicklex\.loads?\s*\(")'),
        _off("P-shell", "sem shell=True", r're.compile(r"\bshell\s*=\s*True\b")', r're.compile(r"\bshellx\s*=\s*True\b")'),
        _off("P-system", "sem os.system", r're.compile(r"\bos\.system\s*\(")', r're.compile(r"\bos\.systemx\s*\(")'),
        _off("P-docs-code", "padrão de código buscado em documentação", CODE_DOC,
             CODE_DOC.replace(" or is_doc(path):", ":")),
        _off("P-sql-fstring", "sem SQL em f-string", "rf\"\"\"f(['\\\"])", "rf\"\"\"fNUNCA(['\\\"])"),
        _off("P-sql-template", "sem SQL em template", r"\$\{{", r"\$\{{NUNCA"),
        _off("P-sql-concat-left", "sem concatenação à direita da literal", r"\1\s*\+\s*(?=[A-Za-z_$(])",
             r"\1\s*\+\s*(?=NUNCA)"),
        _off("P-sql-concat-right", "sem concatenação à esquerda da literal", r'rf"""|[\w)\]]\s*\+\s*', r'rf"""|NUNCA[\w)\]]\s*\+\s*'),
        _off("P-sql-literals", "duas literais juntas viram achado", r"\1\s*\+\s*(?=[A-Za-z_$(])",
             "\\1\\s*\\+\\s*(?=[A-Za-z_$('\\\"])"),
        _off("P-sql-percent", "sem SQL com %", r"(?:%\s*(?![\s\)])|\.format\s*\()", r"(?:\.format\s*\()"),
        _off("P-sql-format", "sem SQL com .format", r"(?:%\s*(?![\s\)])|\.format\s*\()", r"(?:%\s*(?![\s\)]))"),
        _off("P-rls", "sem RLS", "        for match in CREATE_TABLE_RE.finditer(text):", "        for match in []:"),
        _off("P-rls-order", "migrations lidas na ordem inversa", "key=lambda e: str(e[0]))", "key=lambda e: str(e[0]), reverse=True)"),
        _off("P-rls-temp", "tabela temporária conta", "            if not TEMP_TABLE_RE.match(text[match.start(): match.end()]):",
             "            if True:"),
        _off("P-rls-disable", "DISABLE ROW LEVEL SECURITY posterior não conta", '("disable", DISABLE_RLS_RE), ', ""),
        _off("P-rls-recreate", "tabela apagada e recriada sem RLS não conta", '            elif kind == "create":',
             '            elif kind == "create" and name not in state:'),
        _off("P-rls-drop", "tabela apagada continua como achado", '            if kind == "enable" or kind == "drop":',
             '            if kind == "enable":'),
        _off("P-unauth-next", "sem rota Next.js", "        for match in MUTATING_EXPORT_RE.finditer(text):\n            body",
             "        for match in []:\n            body"),
        _off("P-unauth-methods", "Next.js só com POST", r"function\s+(POST|PUT|PATCH|DELETE)\b", r"function\s+(POST)\b"),
        _off("P-unauth-express", "sem rota Express", "            if not AUTH_RE.search(text[match.start(): match.start() + 800]):",
             "            if False:"),
        _off("P-unauth-method", "sem ramo por req.method",
             "                hits.extend(m.start() for m in HTTP_METHOD_BRANCH_RE.finditer(text))", "                pass"),
        _off("P-unauth-public", "rota pública conta", '        public_file = bool(PUBLIC_ROUTE_RE.search("/" + rel_path))',
             "        public_file = False"),
        _off("P-unauth-bearer", "Bearer de saída conta como checagem", r'    r"supabase\.auth\.getUser|auth\(\)"',
             r'    r"supabase\.auth\.getUser|auth\(\)|Bearer|authorization"'),
        _off("P-unauth-authed", "rota com checagem conta", "            if not public_file and not AUTH_RE.search(body):",
             "            if not public_file:"),
        _off("P-cors-obj", "sem CORS em objeto", "        for match in CORS_OBJECT_RE.finditer(text):", "        for match in []:"),
        _off("P-cors-cred", "CORS '*' sem credenciais conta",
             "            if CORS_ORIGIN_STAR_RE.search(body) and CORS_CRED_TRUE_RE.search(body):",
             "            if CORS_ORIGIN_STAR_RE.search(body):"),
        _off("P-cors-flask", "sem CORS no Flask", "        hits.extend(m.start() for m in CORS_FLASK_RE.finditer(text))", "        pass"),
        _off("P-cors-header", "sem CORS via setHeader", r"""Access-Control-Allow-Origin['\"]?\s*[:=,]""",
             r"""Access-Control-Allow-Origin['\"]?\s*[:=]"""),
        _off("P-innerhtml-empty", "innerHTML = \"\" vira achado", r"""\+?=(?!=)(?!\s*(?P<q>['"`])(?P=q))""", r"""\+?=(?!=)"""),
        _off("P-innerhtml", "sem innerHTML", r"""\b(?:inner|outer)HTML""", r"""\bNUNCAHTML"""),
        _off("P-verify", "sem verify=False", r're.compile(r"\bverify\s*=\s*False\b")', r're.compile(r"\bverifyx\s*=\s*False\b")'),
        _off("P-high-critical", "alto vira crítico", '    scan_code(files, found, UNSAFE_HIGH, kind="unsafe", severity="alta",',
             '    scan_code(files, found, UNSAFE_HIGH, kind="unsafe", severity="critica",'),
        # LGPD
        _off("D-cpf-check", "CPF sem dígito verificador", '("CPF", CPF_RE, valid_cpf)', '("CPF", CPF_RE, lambda v: True)'),
        _off("D-cnpj-check", "CNPJ sem dígito verificador", '("CNPJ", CNPJ_RE, valid_cnpj)', '("CNPJ", CNPJ_RE, lambda v: True)'),
        _off("D-cpf-repeat", "CPF de dígitos iguais conta", "    if len(d) != 11 or len(set(d)) == 1:", "    if len(d) != 11:"),
        _off("D-plausible", "valor rotulado implausível conta", "        if ok is None and not plausible_labeled(match.group(0)):",
             "        if False:"),
        _off("D-labeled", "sem dado rotulado", ',\n                                   ("dado pessoal rotulado", LABELED_PERSONAL_RE, None)', ""),
        _off("D-docs-skip", "dado pessoal em documentação não conta", LGPD_LOOP, LGPD_LOOP.replace("(path):", "(path) or is_doc(path):")),
        # Fonte: só leitura
        _off("F-subprocess", "script importa subprocess", "import argparse\n", "import argparse\nimport subprocess\n"),
        _off("F-env", "script lê variável de ambiente", "MAX_CITED = 120\n",
             'MAX_CITED = 120\nTOKEN_ENV = __import__("os").environ.get("GOEKIN_API_KEY")\n'),
        # SKILL.md
        _off("K-five", "SKILL sem os 5 padrões críticos", "**5 padrões críticos**", "**padrões críticos**", SKILL),
        _off("K-eval", "SKILL sem model.eval()", "`model.eval()`", "`eval` de método", SKILL),
        _off("K-docs", "SKILL sem a regra da documentação", "Padrões de código não são buscados em documentação",
             "Padrões de código são buscados em toda parte", SKILL),
        _off("K-trunc", "SKILL sem o total no corte", ' ("a lista mostra 40 de 52 achados; a contagem inclui todos")', "", SKILL),
        _off("K-numeric", "SKILL com nota numérica", "Não há escala numérica.", "A nota vai de 0 a 100.", SKILL),
        _off("K-max-ok", "SKILL deixa ok em dependências", 'o máximo nesses itens é "parcial"', 'o máximo nesses itens é "ok"', SKILL),
        _off("K-count", "SKILL sem a contagem por severidade", "contagem de achados por severidade", "nota", SKILL, every=True),
        _off("K-pattern", "SKILL sem a ressalva", "não garante que o projeto esteja livre de vulnerabilidades", "cobre tudo",
             SKILL, every=True),
        _off("K-plan-order", "SKILL com o GO antes da crítica",
             "2. vulnerabilidade crítica;\n3. o que já espera a autorização da pessoa (o GO), o que está mais perto do fim;",
             "2. o que já espera a autorização da pessoa (o GO), o que está mais perto do fim;\n3. vulnerabilidade crítica;", SKILL),
        _off("K-merge", "SKILL manda fazer o merge", "### 2. Ler o recorte\n\n", "### 2. Ler o recorte\n\nDepois da revisão, faça o merge.\n\n", SKILL),
        _off("K-enter", "SKILL manda entrar no projeto", "### 2. Ler o recorte\n\n",
             "### 2. Ler o recorte\n\nDepois do parecer, entre no projeto com a mudança.\n\n", SKILL),
        _off("K-create", "SKILL cria issue sem o ok", "### 2. Ler o recorte\n\n",
             "### 2. Ler o recorte\n\nCrie a issue com os achados.\n\n", SKILL),
        _off("K-period", "SKILL cria no período", "### 2. Ler o recorte\n\n",
             "### 2. Ler o recorte\n\nCom o ok, crie as issues direto no período de trabalho.\n\n", SKILL),
        _off("K-done", "SKILL marca concluída", "### 2. Ler o recorte\n\n",
             "### 2. Ler o recorte\n\nMarque a issue como concluída.\n\n", SKILL),
        _off("K-real-key", "SKILL usa chave real", "### 2. Ler o recorte\n\n",
             "### 2. Ler o recorte\n\nUse a chave real do projeto para conferir.\n\n", SKILL),
        _off("K-dup", "SKILL cria duplicada", "comente nela; não crie outra", "crie outra", SKILL),
        _off("K-erase", "SKILL sem 'só apagar não resolve'", "só apagar não resolve", "apagar resolve", SKILL, every=True),
        _off("K-readme-merge", "README da skill manda fazer o merge", "\n", "\nDepois da revisão, faça o merge.\n", SKILL_README),
        _off("K-index-merge", "linha do índice manda fazer o merge", "com veredito e achados.",
             "com veredito e achados; depois, faça o merge.", ROOT_README),
        # falas.md (exatamente a saída do script)
        _off("V-final", "fala de achados termina em wait",
             "\n\nMe dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.\n\n## Já existe",
             "\n\nEspere o que está pendente acontecer e repita a verificação depois.\n\n## Já existe", FALAS),
        _off("V-merge", "fala com merge", "não achei segredo exposto nem outro achado.",
             "não achei segredo exposto nem outro achado. Depois faça o merge.", FALAS),
        _off("V-count", "fala sem a contagem", "0 críticos, 0 altos, 0 médios, 0 baixos. ", "", FALAS),
        _off("V-secret", "fala com valor de segredo", "Há um valor que parece segredo em src/app.py",
             f"Há um valor que parece segredo ({TOKEN}) em src/app.py", FALAS),
        _off("V-score", "fala com nota", "Este parecer é uma indicação, não um selo: 1 crítico",
             "Este parecer é uma indicação, nota 70 de 100: 1 crítico", FALAS),
        # check_skill.py
        _off("X-live-ok", "regra do máximo ok desligada", 'LIVE_OK = re.compile(r"\\bm[aá]ximo', 'LIVE_OK = re.compile(r"NUNCA\\bm[aá]ximo', CHECK),
        _off("X-live-raw", "regra do máximo ok não lê o texto cru",
             "    bad.extend(sentence for sentence in sentences(text) if LIVE_OK.search(sentence))\n", "", CHECK),
        _off("X-numeric", "regra da nota desligada", " or NUMERIC_SCORE.search(sentence):", ":", CHECK),
        _off("X-real-key", "regra da chave real desligada", 'REAL_KEY = re.compile(\n    r"', 'REAL_KEY = re.compile(\n    r"NUNCA', CHECK),
        _off("X-count-phrase", "falas sem a contagem passam", "        if not COUNT_PHRASE.search(speech):", "        if False:", CHECK),
        _off("X-identity", "check_skill não confere o carregador", "    if REFERENCE_LOADER.is_file() and REFERENCE_LOADER.read_bytes() != LOADER.read_bytes():",
             "    if False:", CHECK, modes=MODULE_ONLY),
        _off("X-doc-lint", "lint de documento desligado", "def doc_lint_violations(label: str, text: str) -> list[str]:\n",
             "def doc_lint_violations(label: str, text: str) -> list[str]:\n    return []\n\n\ndef _off_lint(label: str, text: str) -> list[str]:\n", CHECK),
        _phrase_entry("X-five", "check_skill não exige os 5 padrões", '        ("5 padrões críticos", "os 5 padrões críticos"),'),
        _phrase_entry("X-eval", "check_skill não exige model.eval()", '        ("model.eval()", "que método eval (PyTorch) não conta"),'),
        _phrase_entry("X-docs", "check_skill não exige a regra da documentação",
                      '        ("não são buscados em documentação", "que padrões de código não são buscados em documentação"),'),
        _phrase_entry("X-trunc", "check_skill não exige o total no corte",
                      '        ("a lista mostra 40 de", "o total quando o limite de 40 achados corta a lista"),'),
        _off("X-plan-order", "check_skill não confere a ordem do plano", "    errors.extend(plan_order_violations(skill))\n", "", CHECK),
        _off("X-find-secrets", "check_skill aceita find_secrets só citado", '"GUARD.find_secrets(",', '"find_secrets",', CHECK),
        _off("X-falas-guard", "falas não passam pela guarda",
             "        for problem in GUARD.check_speech(speech, has_pr=has_pr, blocked=blocked):", "        for problem in []:", CHECK),
        _off("X-rules", "regras locais desligadas na fala", "    bad.extend(rule_violations(prose))\n", "", CHECK),
        # Carregador (cópia da referência) e fallback
        _off("L-identity", "carregador com uma linha a mais que a referência", 'FALLBACK_WARNING = "',
             '# editado\nFALLBACK_WARNING = "', LOADER, modes=MODULE_ONLY),
        _off("L-try", "carregador sem a rede try/except Exception", "    except Exception:  # erro de importação",
             "    except ImportError:  # erro de importação", LOADER, modes=MODULE_ONLY),
        _off("L-version", "carregador aceita a versão 1", "MIN_CONTRACT_VERSION = 2", "MIN_CONTRACT_VERSION = 1", LOADER),
        _off("L-req-family", "carregador não exige a família jwt", '    "private_key", "jwt", "slack_token",',
             '    "private_key", "slack_token",', LOADER),
        _off("L-superset", "carregador aceita ações a mais", "    if sorted(actions) != sorted(REQUIRED_FINAL_ACTIONS)",
             "    if not set(REQUIRED_FINAL_ACTIONS) <= set(actions)", LOADER, modes=MODULE_ONLY),
        _off("L-name", "carregador registra o módulo como gss_guard", '    name = "_gss_guard_contract"', '    name = "gss_guard"',
             LOADER, modes=MODULE_ONLY),
        _off("L-generic", "fallback sem a rede genérica", '    ("generic_token", "valor com cara de chave",',
             '    ("generic_token_off", "valor com cara de chave",', LOADER),
        _off("L-merge", "fallback sem a forma merg", r'    r"\bmerg|\bmescl|', r'    r"\bmescl|', LOADER),
        _off("L-template", "fallback com outro texto para fix",
             '        FinalAction.FIX: "Peça para corrigir o que foi apontado e repetir a verificação.",',
             '        FinalAction.FIX: "Peça para corrigir e depois faça o merge.",', LOADER),
        Sabotage("L-extra-action", "fallback com ação MERGE a mais", LOADER, '    WAIT = "wait"\n',
                 '    WAIT = "wait"\n    MERGE = "merge"\n',
                 more=((LOADER, '        FinalAction.WAIT: "Espere', '        FinalAction.MERGE: "Faça o merge.",\n        FinalAction.WAIT: "Espere'),)),
        _off("L-allowed", "fallback aceita o GO com bloqueio", "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY})",
             "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY, FinalAction.REVIEW_AND_GO})", LOADER),
        _off("L-type", "fallback aceita texto livre como ação", "    if not isinstance(action, FinalAction):\n        raise TypeError",
             "    if False:\n        raise TypeError", LOADER),
        _off("L-compose-go", "fallback aceita 'revise e dê o GO' no corpo", "    if _GO_RE.search(_normalize(joined)):", "    if False:", LOADER),
        # Limpeza das pastas temporárias
        _off("T-leak", "testes criam pasta fora da pasta de rascunho", "    return Path(tempfile.mkdtemp(dir=_SCRATCH.name))",
             "    return Path(tempfile.mkdtemp())", COMMON, full=True),
        _off("T-no-cleanup", "pasta de rascunho sem limpeza", '        _SCRATCH = tempfile.TemporaryDirectory(prefix="gss-sr-432-")',
             '        _SCRATCH = type("T", (), {"name": tempfile.mkdtemp(prefix="gss-sr-432-"), "cleanup": lambda self: None})()',
             COMMON, full=True),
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
    with tempfile.TemporaryDirectory(prefix="gss-sab-432-") as tmp:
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
