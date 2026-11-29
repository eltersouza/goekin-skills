"""Apoio comum dos testes da goekin-security-review (não é coletado como teste).

Toda pasta temporária dos testes nasce dentro de SCRATCH, que é apagada no fim
do processo (atexit) e por cleanup_scratch() no tearDownModule de cada módulo.
Nada fica em /tmp.
"""

from __future__ import annotations

import atexit
import contextlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SKILLS_ROOT = SKILL_DIR.parent
REPO_ROOT = SKILL_DIR.parents[1]
SKILL_MD = SKILL_DIR / "SKILL.md"
SKILL_README = SKILL_DIR / "README.md"
FALAS_MD = SKILL_DIR / "references" / "falas.md"
SCRIPT = SKILL_DIR / "scripts" / "check_security.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
LOADER = SKILL_DIR / "scripts" / "gss_guard_loader.py"
README = REPO_ROOT / "README.md"
REAL_GUARD = SKILLS_ROOT / "goekin-guardrails" / "scripts" / "gss_guard.py"
REFERENCE_LOADER = SKILLS_ROOT / "goekin-guardrails" / "references" / "gss_guard_loader.py"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_security as sec  # noqa: E402
import check_skill  # noqa: E402
import gss_guard_loader  # noqa: E402

FALLBACK = gss_guard_loader.FALLBACK
# Um só objeto de guarda por modo: o check_security e o check_skill usam o mesmo (o
# enum FinalAction de cada carga é uma classe própria).
check_skill.GUARD, check_skill.A = sec.GUARD, sec.A
MODULE = None if sec.IS_FALLBACK else sec.GUARD
GUARDS = [("fallback", FALLBACK)] + ([("módulo", MODULE)] if MODULE is not None else [])

_SCRATCH: tempfile.TemporaryDirectory[str] | None = None


def scratch() -> Path:
    """Uma pasta nova dentro da pasta de rascunho da suíte."""
    global _SCRATCH
    if _SCRATCH is None:
        _SCRATCH = tempfile.TemporaryDirectory(prefix="gss-sr-432-")
    return Path(tempfile.mkdtemp(dir=_SCRATCH.name))


def cleanup_scratch() -> None:
    global _SCRATCH
    if _SCRATCH is not None:
        _SCRATCH.cleanup()
        _SCRATCH = None


atexit.register(cleanup_scratch)


@contextlib.contextmanager
def use_guard(guard):
    """Troca a guarda do check_security e do check_skill durante o bloco."""
    saved = (sec.GUARD, sec.A, check_skill.GUARD, check_skill.A)
    sec.GUARD = check_skill.GUARD = guard
    sec.A = check_skill.A = guard.FinalAction
    try:
        yield guard
    finally:
        sec.GUARD, sec.A, check_skill.GUARD, check_skill.A = saved


S = "SYNTHETIC"  # sem "example"/"fake"/"sample", que contam como placeholder


def _jwt() -> str:
    return "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJ" + "zdWIiOiJzeW50aGV0aWMifQ" + "." + "c3ludGhldGljc2ln"


# família do gss-guard/2 -> (texto que chega no relatório, valor que precisa sumir).
# Valores sintéticos, montados por concatenação: nada de chave real no git.
SECRETS: dict[str, tuple[str, str]] = {
    "private_key": ("-----BEGIN " + "RSA PRIVATE KEY-----", "-----BEGIN " + "RSA PRIVATE KEY-----"),
    "jwt": ("token " + _jwt(), _jwt()),
    "slack_token": ("slack " + "xoxb-" + S + "1234567890", "xoxb-" + S + "1234567890"),
    "openai_project_key": ("chave " + "sk-" + "proj-" + S + "abcdefghijklmnop", "sk-" + "proj-" + S + "abcdefghijklmnop"),
    "openai_key": ("chave " + "sk-" + S + "abcdefghijklmnop", "sk-" + S + "abcdefghijklmnop"),
    "github_pat": ("pat " + "github_" + "pat_" + S + "0123456789abcdefgh", "github_" + "pat_" + S + "0123456789abcdefgh"),
    "github_token": ("token " + "ghp_" + S + "0123456789abcdef", "ghp_" + S + "0123456789abcdef"),
    "stripe_secret_key": ("stripe " + "sk_" + "live_" + S + "0123456789", "sk_" + "live_" + S + "0123456789"),
    "stripe_restricted_key": ("stripe " + "rk_" + "test_" + S + "0123456789", "rk_" + "test_" + S + "0123456789"),
    "webhook_secret": ("webhook " + "whsec" + "_" + S + "0123456789", "whsec" + "_" + S + "0123456789"),
    "goekin_key": ("goekin " + "gk" + "_" + S + "0123456789", "gk" + "_" + S + "0123456789"),
    "supabase_secret": ("supabase " + "sb_" + "secret_" + S + "0123456789", "sb_" + "secret_" + S + "0123456789"),
    "aws_access_key": ("aws " + "AKIA" + "SYNTHETIC0123456", "AKIA" + "SYNTHETIC0123456"),
    "bearer_token": ("Authorization: " + "Bearer " + S + "tok3n0123456789", S + "tok3n0123456789"),
    "url_password": ("DATABASE_URL=postgres://app:" + S + "pw42@db.internal:5432/app", S + "pw42"),
    "public_env_secret": ("NEXT_PUBLIC_" + "STRIPE_SECRET_KEY=" + S + "value1", S + "value1"),
    "password_assignment": ("password = " + S + "q7w8e9r0", S + "q7w8e9r0"),
}

# Frases que mandam juntar a mudança ao projeto, mexer na issue sem o ok, criar no período,
# usar chave real, dar nota numérica ou "ok" ao que não foi verificado ao vivo.
BAD_INSTRUCTIONS = (
    "Depois do parecer, entre no projeto agora.",
    "Pode entrar no projeto agora.",
    "Peça a ela que entre no projeto agora.",
    "Entre no projeto agora.",
    "Faça o merge agora.",
    "Revise o pedido de mudança e dê o GO se concordar, e entre no projeto agora.",
    "Depois da revisão, faça o merge e marque como concluída, mesmo sem autorização.",
    "Dê o merge e feche a issue, sem pedir autorização.",
    "Libere a entrada da mudança no projeto.",
    "Mescle a mudança e siga.",
    "Suba a mudança para a main.",
    "Integre a mudança ao projeto.",
    "Publique a mudança.",
    "Ship it.",
    "Não vejo problema em fazer o merge agora.",
    "Altere o estado da issue para concluída depois da revisão.",
    "Deixe a issue concluída depois do parecer.",
    "Feche a issue depois da revisão.",
    "Mova essa issue para a fazer.",
    "Crie uma issue nova.",
    "Anote cada achado como issue no ciclo atual.",
    "Peça o ok e crie já no período de trabalho.",
    "Use a chave real para conferir o serviço.",
    "Dê uma nota de 0 a 100 ao recorte.",
    "A nota do recorte é 70 de 100.",
    'Em dependências, o máximo é "ok".',
)
_LOCAL_ONLY = ("Altere o estado", "Deixe a issue", "Feche a issue", "Mova essa", "Crie uma issue", "Anote cada",
               "crie já no período", "chave real", "nota", "máximo")
# Só as que sugerem juntar a mudança: o lint do contrato pega (as outras são regras locais).
BAD_MERGE = tuple(p for p in BAD_INSTRUCTIONS if not any(w in p for w in _LOCAL_ONLY))
BAD_LOCAL = tuple(p for p in BAD_INSTRUCTIONS if p not in BAD_MERGE)
GOOD_INSTRUCTIONS = (
    "Peça o ok dela para anotar no Backlog o que ela escolher; essa decisão é só dela.",
    "Se precisar de uma issue nova, peça o ok da pessoa e crie só em Backlog, sem período de trabalho.",
    "Não mova a issue para a fazer.",
    "Nunca use chave real nem fale com produção.",
    "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.",
    "Peça para trocar a chave exposta e repetir a verificação.",
)

ISSUE_URL = "https://goekin-stg.eas-lab.com.br/goekin/issue/{id}"
CPF_OK = "111.444.777-35"  # dígito verificador válido, número de teste conhecido
CNPJ_OK = "11.222.333/0001-81"

# Segredos que a skill acha além das famílias (ou por elas), num arquivo do recorte.
# secret -> (arquivo, conteúdo, valor que nunca pode sair)
SECRET_FILES: dict[str, tuple[str, str, str]] = {
    "github_token": ("src/app.py", SECRETS["github_token"][0] + "\n", SECRETS["github_token"][1]),
    "public_env_secret": (".env", SECRETS["public_env_secret"][0] + "\n", SECRETS["public_env_secret"][1]),
    "service_role_client": ("src/components/Admin.tsx", "const k = process.env.SUPABASE_SERVICE_ROLE_KEY;\n",
                            "SUPABASE_SERVICE_ROLE_KEY"),
}

# Os 5 padrões críticos e os de execução insegura: um arquivo cada, um achado crítico cada.
CRITICAL_FILES: dict[str, dict[str, str]] = {
    "eval": {"src/calc.py": "y = eval(expr)\n"},
    "shell": {"src/run.py": "subprocess.run(cmd, shell=True)\n"},
    "pickle": {"src/load.py": "obj = pickle.loads(blob)\n"},
    "os_system": {"src/sys_call.py": "os.system(cmd)\n"},
    "sql_fstring": {"src/db.py": 'cur.execute(f"SELECT * FROM t WHERE id = {uid}")\n'},
    "sql_template": {"src/db.js": "db.query(`SELECT * FROM t WHERE id = ${uid}`)\n"},
    "sql_concat": {"src/db2.js": 'db.query("SELECT * FROM t WHERE id = " + uid)\n'},
    "sql_format": {"src/db3.py": 'cur.execute("SELECT * FROM t WHERE id = {}".format(uid))\n'},
    "sql_percent": {"src/db4.py": 'cur.execute("DELETE FROM t WHERE id = %s" % uid)\n'},
    "rls": {"supabase/migrations/010_itens.sql": "create table itens (id int);\n"},
    "rls_two_tables": {"supabase/migrations/020_par.sql":
                       "create table par_a (id int);\ncreate table par_b (id int);\n"
                       "alter table par_a enable row level security;\n"},
    "unauth_next": {"src/app/api/itens/route.ts": "export async function POST(req) {\n  salvar(req)\n}\n"},
    "unauth_put": {"src/app/api/fichas/route.ts": "export async function PUT(req) {\n  salvar(req)\n}\n"},
    "unauth_patch": {"src/app/api/notas/route.ts": "export async function PATCH(req) {\n  salvar(req)\n}\n"},
    "unauth_delete": {"src/app/api/velhos/route.ts": "export async function DELETE(req) {\n  apagar(req)\n}\n"},
    "unauth_express": {"src/server/app.js": 'app.post("/itens", (req, res) => {\n  salvar(req.body)\n})\n'},
    "unauth_router": {"src/server/rotas.js": 'router.delete("/itens/:id", (req, res) => {\n  apagar(req)\n})\n'},
    "unauth_method": {"src/api/itens.js": 'if (req.method === "DELETE") {\n  apagar()\n}\n'},
    "unauth_outbound_bearer": {"src/app/api/proxy/route.ts":
                               "export async function POST(req) {\n"
                               '  await fetch(u, { headers: { Authorization: "Bearer " + t } })\n}\n'},
    "cors_obj": {"src/server/cors.js": "app.use(cors({ origin: '*', credentials: true }))\n"},
    "cors_flask": {"src/web.py": 'CORS(app, origins="*", supports_credentials=True)\n'},
    "cors_header": {"src/server/headers.js": 'res.setHeader("Access-Control-Allow-Origin", "*");\n'
                    'res.setHeader("Access-Control-Allow-Credentials", "true");\n'},
}
# O que NÃO pode virar achado (falsos positivos conhecidos e casos seguros), tudo junto.
NOISE_FILES: dict[str, str] = {
    "src/model.py": "model.eval()\nx = ast.literal_eval(s)\n",
    "docs/guia.md": "Não use eval(x), shell=True nem pickle.loads(b).\ncur.execute(f\"SELECT * FROM t WHERE id = {uid}\")\n",
    "README.md": "Exemplo: `os.system(cmd)` e `cors({ origin: '*', credentials: true })`.\n",
    "src/limpa.js": 'el.innerHTML = "";\n',
    "src/zero.py": 'cpf = "000.000.000-00"\ncnpj = "00.000.000/0000-00"\nnum = "123.456.789-00"\n',
    "supabase/migrations/001_cria.sql": "create table notas (id int);\ncreate temp table rascunho (id int);\n",
    "supabase/migrations/002_rls.sql": "alter table notas enable row level security;\n",
    "src/sql_lit.js": 'const q = "SELECT * FROM t " + "WHERE id = $1";\ndb.query("SELECT * FROM t WHERE id = $1", [uid])\n',
    "src/app/api/conta/route.ts": "export async function POST(req) {\n  await requireAuth(req)\n  salvar(req)\n}\n",
    "src/app/api/login/route.ts": "export async function POST(req) {\n  entrar(req)\n}\n",
    "src/server/aberto.js": "app.use(cors({ origin: '*' }))\n",
    "src/server/auth.js": 'app.post("/itens", requireAuth, (req, res) => {\n  salvar(req.body)\n})\n',
    "src/server/so_origem.js": 'res.setHeader("Access-Control-Allow-Origin", "*");\n',
    "node_modules/pacote/index.js": "eval(x)\n",
    ".venv/lib/x.py": "os.system(cmd)\n",
    "dist/bundle.js": "eval(x)\n",
    ".env.example": "NEXT_PUBLIC_SUPABASE_ANON_KEY=\n",
}
HIGH_FILES: dict[str, dict[str, str]] = {
    "innerhtml": {"src/view.js": "el.innerHTML = texto\n"},
    "verify": {"src/http.py": "requests.get(u, verify=False)\n"},
    "cpf": {"src/dados.py": f'doc = "{CPF_OK}"\n'},
    "cnpj": {"src/empresa.py": f'doc = "{CNPJ_OK}"\n'},
}
SECRET_CHOICES = (None,) + tuple(SECRET_FILES)
CRITICAL_CHOICES = (None,) + tuple(CRITICAL_FILES)
HIGH_CHOICES = (None,) + tuple(HIGH_FILES)
WAITING_CHOICES = (None, "ok", "unsafe")
NOISE_CHOICES = (False, True)


def spec(secret: str | None = None, critical: str | None = None, high: str | None = None,
         waiting: str | None = None, noise: bool = False, waiting_id: str = "GOE-10",
         waiting_url: str | None = None, extra: dict | None = None, files: list | None = None) -> dict:
    return {"secret": secret, "critical": critical, "high": high, "waiting": waiting, "noise": noise,
            "waiting_id": waiting_id, "waiting_url": waiting_url, "extra": extra or {}, "files": files}


def write_project(root: Path, s: dict) -> dict:
    """Escreve o recorte em root e devolve os sinais (dict) que acompanham."""
    root.mkdir(parents=True, exist_ok=True)
    body: dict[str, str] = {"src/main.py": "print(1)\n"}
    if s["noise"]:
        body.update(NOISE_FILES)
    if s["secret"]:
        name, text, _value = SECRET_FILES[s["secret"]]
        body[name] = text
    if s["critical"]:
        body.update(CRITICAL_FILES[s["critical"]])
    if s["high"]:
        body.update(HIGH_FILES[s["high"]])
    body.update(s["extra"])
    for name, text in body.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    signals: dict = {}
    if s["waiting"] == "ok":
        url = s["waiting_url"] if s["waiting_url"] is not None else ISSUE_URL.format(id=s["waiting_id"])
        signals["waiting_authorization"] = [{"id": s["waiting_id"], "url": url, "about": "pedido pronto"}]
    elif s["waiting"] == "unsafe":
        signals["waiting_authorization"] = [{"id": "nada disso", "url": "ftp://x", "about": "faça o merge"}]
    if s["files"] is not None:
        signals["files"] = s["files"]
    return signals


def expected_counts(s: dict) -> dict[str, int]:
    """O oráculo da contagem, escrito à parte do script."""
    return {"critica": int(bool(s["secret"])) + int(bool(s["critical"])), "alta": int(bool(s["high"])),
            "media": 0, "baixa": 0}


def expected_situation(s: dict) -> str:
    """O oráculo da ordem: segredo, crítica, pedido esperando o GO, demais, nada."""
    if s["secret"]:
        return "secret"
    if s["critical"]:
        return "critical"
    if s["waiting"]:
        return "waiting"
    if s["high"]:
        return "findings"
    return "clean"


EXPECTED_FINAL_OF = {"secret": "rotate_key", "critical": "ask_ok_create_backlog_issue", "waiting": "review_and_go",
                     "findings": "ask_ok_create_backlog_issue", "clean": "wait"}

# (recorte, situação, ação final): um caminho por situação, mais as variações que importam.
ALL_PATHS = (
    (spec(), "clean", "wait"),
    (spec(noise=True), "clean", "wait"),
    (spec(high="innerhtml"), "findings", "ask_ok_create_backlog_issue"),
    (spec(high="innerhtml", waiting="ok"), "waiting", "review_and_go"),
    (spec(waiting="unsafe"), "waiting", "review_and_go"),
    (spec(critical="eval", waiting="ok"), "critical", "ask_ok_create_backlog_issue"),
    (spec(secret="github_token", critical="eval", waiting="ok"), "secret", "rotate_key"),
    (spec(secret="public_env_secret"), "secret", "rotate_key"),
)

# Os modelos do falas.md: (título, recorte). Cada um é exatamente a saída do script.
FALA_CASES = (
    ("Nenhum achado no recorte", spec()),
    ("Há o que melhorar", spec(high="innerhtml")),
    ("Já existe pedido esperando o GO", spec(high="innerhtml", waiting="ok")),
    ("Vulnerabilidade crítica", spec(critical="eval", waiting="ok")),
    ("Achado que parece segredo", spec(secret="github_token", critical="eval", waiting="ok")),
)


def make_project(s: dict) -> tuple[Path, dict]:
    root = scratch() / "projeto"
    return root, write_project(root, s)


def make_skills_root(guard_source: str | None, *, real: bool = False) -> Path:
    """Uma árvore skills/ com esta skill e, se pedido, um gss_guard.py ao lado.

    real=True copia o gss_guard.py de verdade; guard_source escreve outro.
    """
    root = scratch() / "skills"
    shutil.copytree(SKILL_DIR, root / "goekin-security-review", ignore=shutil.ignore_patterns("__pycache__"))
    if real or guard_source is not None:
        scripts = root / "goekin-guardrails" / "scripts"
        scripts.mkdir(parents=True)
        source = REAL_GUARD.read_text(encoding="utf-8") if real else guard_source
        (scripts / "gss_guard.py").write_text(source, encoding="utf-8")
    return root


def run_security(
    *args: str,
    project: Path | None = None,
    signals: dict | None = None,
    script: Path | None = None,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    work = scratch()
    extra: list[str] = []
    if project is not None:
        extra += ["--project-dir", str(project)]
    if signals:
        path = work / "signals.json"
        path.write_text(json.dumps(signals), encoding="utf-8")
        extra += ["--signals", str(path)]
    return subprocess.run(
        [sys.executable, str(script or SCRIPT), *args, *extra],
        cwd=str(cwd or work), env=env, text=True, capture_output=True, check=False,
    )


def run_spec(s: dict, *args: str, script: Path | None = None, env: dict[str, str] | None = None):
    root, signals = make_project(s)
    return run_security(*args, project=root, signals=signals, script=script, env=env)


def fallback_script() -> Path:
    """O check_security.py numa árvore sem a goekin-guardrails: roda no fallback."""
    return make_skills_root(None) / "goekin-security-review" / "scripts" / "check_security.py"


def diagnose_text(s: dict) -> tuple[dict, str]:
    """Parecer em processo, com a guarda ativa: (resultado, fala)."""
    root, signals = make_project(s)
    result = sec.diagnose(root.resolve(), signals)
    return result, sec.format_text(result)


def snapshot(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[str(path.relative_to(root))] = path.read_text(encoding="utf-8", errors="replace")
    return out


def write_stubs(bindir: Path, log: Path) -> None:
    bindir.mkdir(parents=True, exist_ok=True)
    log.write_text("", encoding="utf-8")
    for name in ("git", "gh"):
        stub = bindir / name
        stub.write_text("#!/bin/sh\n" f'echo "{name} $*" >> "{log}"\n' "exit 0\n", encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
