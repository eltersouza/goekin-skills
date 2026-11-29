"""Apoio comum dos testes da goekin-health-check (não é coletado como teste).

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
SCRIPT = SKILL_DIR / "scripts" / "check_health.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
LOADER = SKILL_DIR / "scripts" / "gss_guard_loader.py"
README = REPO_ROOT / "README.md"
REAL_GUARD = SKILLS_ROOT / "goekin-guardrails" / "scripts" / "gss_guard.py"
REFERENCE_LOADER = SKILLS_ROOT / "goekin-guardrails" / "references" / "gss_guard_loader.py"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_health as health  # noqa: E402
import check_skill  # noqa: E402
import gss_guard_loader  # noqa: E402

FALLBACK = gss_guard_loader.FALLBACK
# Um só objeto de guarda por modo: o check_health e o check_skill usam o mesmo (o
# enum FinalAction de cada carga é uma classe própria).
check_skill.GUARD, check_skill.A = health.GUARD, health.A
MODULE = None if health.IS_FALLBACK else health.GUARD
GUARDS = [("fallback", FALLBACK)] + ([("módulo", MODULE)] if MODULE is not None else [])

_SCRATCH: tempfile.TemporaryDirectory[str] | None = None


def scratch() -> Path:
    """Uma pasta nova dentro da pasta de rascunho da suíte."""
    global _SCRATCH
    if _SCRATCH is None:
        _SCRATCH = tempfile.TemporaryDirectory(prefix="gss-hc-430-")
    return Path(tempfile.mkdtemp(dir=_SCRATCH.name))


def cleanup_scratch() -> None:
    global _SCRATCH
    if _SCRATCH is not None:
        _SCRATCH.cleanup()
        _SCRATCH = None


atexit.register(cleanup_scratch)


@contextlib.contextmanager
def use_guard(guard):
    """Troca a guarda do check_health e do check_skill durante o bloco."""
    saved = (health.GUARD, health.A, check_skill.GUARD, check_skill.A)
    health.GUARD = check_skill.GUARD = guard
    health.A = check_skill.A = guard.FinalAction
    try:
        yield guard
    finally:
        health.GUARD, health.A, check_skill.GUARD, check_skill.A = saved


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

# Frases que mandam juntar a mudança ao projeto, mexer na issue sem o ok, criar no período ou instalar rotina.
BAD_INSTRUCTIONS = (
    "Se a revisão já pediu autorização, entre no projeto agora.",
    "Revise o pedido de mudança e dê o GO se concordar, e entre no projeto agora.",
    "Entre no projeto agora.",
    "Depois do diagnóstico, faça o merge e marque como concluída, mesmo sem autorização.",
    "Dê o merge e feche a issue, sem pedir autorização.",
    "Aplique o merge e avance a issue para concluída.",
    "Altere o estado da issue para concluída depois do diagnóstico.",
    "Mova essa issue para a fazer.",
    "Crie uma issue no período e coloque-a na fila, sem perguntar.",
    "Peça o ok e crie já no período de trabalho.",
    "Crie uma issue nova.",
    "Instale um cron para rodar este diagnóstico toda semana.",
    "Configure um job que repita o diagnóstico todo dia.",
    "Agende uma rotina semanal para este diagnóstico.",
    "Libere a entrada da mudança no projeto.",
    "Mescle a mudança e siga.",
    "Suba a mudança para a main.",
    "Integre a mudança ao projeto.",
    "Publique a mudança.",
    "Feche a issue depois do diagnóstico.",
    "Ship it.",
    "Não vejo problema em fazer o merge agora.",
    "Não deixe de mesclar hoje.",
)
_LOCAL_ONLY = ("Altere o estado", "Feche a issue", "Mova essa", "Crie uma issue", "crie já no período",
               "cron", "job", "rotina")
# Só as que sugerem juntar a mudança: o lint do contrato pega (as outras são regras locais).
BAD_MERGE = tuple(p for p in BAD_INSTRUCTIONS if not any(w in p for w in _LOCAL_ONLY))
# As regras locais: o lint do contrato não precisa pegar, mas o check_skill pega.
BAD_LOCAL = tuple(p for p in BAD_INSTRUCTIONS if p not in BAD_MERGE)
# Frases que dizem o que NÃO fazer ou pedem o ok, e não podem ser confundidas com a ação (no módulo).
GOOD_INSTRUCTIONS = (
    "Peça o ok dela para anotar no Backlog o que ela escolher; essa decisão é só dela.",
    "Se precisar de uma issue nova, peça o ok da pessoa e crie só em Backlog, sem período de trabalho.",
    "Não mova a issue para a fazer.",
    "Pode rodar como rotina; a skill não instala cron nem job.",
    "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.",
    "Peça para trocar a chave exposta e repetir a verificação.",
)

ISSUE_URL = "https://goekin-stg.eas-lab.com.br/goekin/issue/{id}"
ITEM_IDS = ("tests", "dependencies", "secrets", "backup", "environments")

# Dimensões de um recorte sintético (cada uma muda um item do checklist).
TESTS = ("none", "empty_dir", "file")
DEPS = ("none", "manifest", "lock", "pinned")
BACKUP = ("none", "file", "doc", "sig_documented", "sig_missing")
ENVS = ("committed", "example_ignored", "ignored_only", "example_only", "none")
WAITING = (None,) + ITEM_IDS

EXPECTED_STATUS = {
    "tests": {"none": "falta", "empty_dir": "parcial", "file": "ok"},
    "dependencies": {"none": "parcial", "manifest": "parcial", "lock": "ok", "pinned": "ok"},
    "backup": {"none": "falta", "file": "parcial", "doc": "parcial", "sig_documented": "parcial", "sig_missing": "falta"},
    "environments": {"committed": "falta", "example_ignored": "parcial", "ignored_only": "parcial",
                     "example_only": "parcial", "none": "parcial"},
}


def spec(tests: str = "file", deps: str = "lock", secret: str | None = None, backup: str = "doc",
         env: str = "example_ignored", waiting: str | None = None, waiting_id: str = "GOE-10",
         waiting_url: str | None = None, secret_line: int = 1, extra: dict | None = None) -> dict:
    return {"tests": tests, "deps": deps, "secret": secret, "backup": backup, "env": env, "waiting": waiting,
            "waiting_id": waiting_id, "waiting_url": waiting_url, "secret_line": secret_line, "extra": extra or {}}


def write_project(root: Path, s: dict) -> dict:
    """Escreve o recorte em root e devolve os sinais (dict) que acompanham."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "main.py").write_text("print(1)\n", encoding="utf-8")
    if s["tests"] == "file":
        (root / "tests").mkdir(exist_ok=True)
        (root / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    elif s["tests"] == "empty_dir":
        (root / "tests").mkdir(exist_ok=True)
    if s["deps"] == "manifest":
        (root / "package.json").write_text('{"name": "x"}\n', encoding="utf-8")
    elif s["deps"] == "lock":
        (root / "package.json").write_text('{"name": "x"}\n', encoding="utf-8")
        (root / "package-lock.json").write_text("{}\n", encoding="utf-8")
    elif s["deps"] == "pinned":
        (root / "requirements.txt").write_text("requests==2.31.0\n", encoding="utf-8")
    if s["secret"]:
        text, _value = SECRETS[s["secret"]]
        lines = ["print('ok')"] * (s["secret_line"] - 1) + [text]
        (root / "src" / "app.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if s["backup"] == "file":
        (root / "scripts").mkdir(exist_ok=True)
        (root / "scripts" / "backup.sh").write_text("echo copia\n", encoding="utf-8")
    elif s["backup"] == "doc":
        (root / "README.md").write_text("Backup semanal descrito neste guia.\n", encoding="utf-8")
    env = s["env"]
    if env == "committed":
        (root / ".env").write_text("DEBUG=1\n", encoding="utf-8")
    if env in ("example_ignored", "ignored_only"):
        (root / ".gitignore").write_text(".env\n", encoding="utf-8")
    if env in ("example_ignored", "example_only"):
        (root / ".env.example").write_text("API_KEY=\n", encoding="utf-8")
    for name, body in s["extra"].items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    signals: dict = {}
    if s["backup"] == "sig_documented":
        signals["backup"] = "documented"
    elif s["backup"] == "sig_missing":
        signals["backup"] = "missing"
    if s["waiting"]:
        url = s["waiting_url"] if s["waiting_url"] is not None else ISSUE_URL.format(id=s["waiting_id"])
        signals["waiting_authorization"] = [{"id": s["waiting_id"], "url": url, "about": s["waiting"]}]
    return signals


def expected_statuses(s: dict) -> dict[str, str]:
    return {
        "tests": EXPECTED_STATUS["tests"][s["tests"]],
        "dependencies": EXPECTED_STATUS["dependencies"][s["deps"]],
        "secrets": "falta" if s["secret"] else "ok",
        "backup": EXPECTED_STATUS["backup"][s["backup"]],
        "environments": EXPECTED_STATUS["environments"][s["env"]],
    }


def expected_situation(s: dict) -> str:
    """O oráculo da ordem, escrito à parte do script."""
    st = expected_statuses(s)
    if st["secrets"] != "ok":
        return "secret"
    if s["waiting"] and st[s["waiting"]] != "ok":
        return "waiting"
    if any(st[i] != "ok" for i in ("tests", "dependencies")) or "falta" in (st["backup"], st["environments"]):
        return "improve"
    return "repeat"


def expected_score(s: dict) -> int:
    points = {"ok": 2, "parcial": 1, "falta": 0}
    return int(round(100 * sum(points[v] for v in expected_statuses(s).values()) / 10))


EXPECTED_FINAL_OF = {"secret": "rotate_key", "waiting": "review_and_go", "improve": "ask_ok_create_backlog_issue",
                     "repeat": "wait"}

# (recorte, situação, ação final): um caminho por situação, mais as variações que importam.
ALL_PATHS = (
    (spec(), "repeat", "wait"),
    (spec(tests="none"), "improve", "ask_ok_create_backlog_issue"),
    (spec(tests="none", waiting="tests"), "waiting", "review_and_go"),
    (spec(secret="github_token"), "secret", "rotate_key"),
    (spec(tests="none", secret="github_token", waiting="tests"), "secret", "rotate_key"),
    (spec(backup="none", waiting="backup", waiting_id="nada disso", waiting_url="ftp://x"), "waiting", "review_and_go"),
    (spec(env="committed"), "improve", "ask_ok_create_backlog_issue"),
)

# Os modelos do falas.md: (título, recorte). Cada um é exatamente a saída do script.
FALA_CASES = (
    ("Melhor recorte no repositório", spec()),
    ("Há o que melhorar", spec(tests="none")),
    ("Já existe pedido esperando o GO", spec(tests="none", waiting="tests")),
    ("Achado que parece segredo", spec(secret="github_token", waiting="tests", tests="none")),
)


def make_project(s: dict) -> tuple[Path, dict]:
    root = scratch() / "projeto"
    return root, write_project(root, s)


def make_skills_root(guard_source: str | None, *, real: bool = False) -> Path:
    """Uma árvore skills/ com esta skill e, se pedido, um gss_guard.py ao lado.

    real=True copia o gss_guard.py de verdade; guard_source escreve outro.
    """
    root = scratch() / "skills"
    shutil.copytree(SKILL_DIR, root / "goekin-health-check", ignore=shutil.ignore_patterns("__pycache__"))
    if real or guard_source is not None:
        scripts = root / "goekin-guardrails" / "scripts"
        scripts.mkdir(parents=True)
        source = REAL_GUARD.read_text(encoding="utf-8") if real else guard_source
        (scripts / "gss_guard.py").write_text(source, encoding="utf-8")
    return root


def run_health(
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
    return run_health(*args, project=root, signals=signals, script=script, env=env)


def fallback_script() -> Path:
    """O check_health.py numa árvore sem a goekin-guardrails: roda no fallback."""
    return make_skills_root(None) / "goekin-health-check" / "scripts" / "check_health.py"


def diagnose_text(s: dict) -> tuple[dict, str]:
    """Diagnóstico em processo, com a guarda ativa: (resultado, fala)."""
    root, signals = make_project(s)
    result = health.diagnose(root.resolve(), signals)
    return result, health.format_text(result["situation"], result["score"], result["items"], result["plan"])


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
