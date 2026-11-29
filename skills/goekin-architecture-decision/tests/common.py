"""Apoio comum dos testes da goekin-architecture-decision (não é coletado como teste).

Toda pasta temporária dos testes nasce dentro de uma pasta de rascunho só da
suíte, apagada no fim do processo (atexit) e no tearDownModule de cada módulo.
"""

from __future__ import annotations

import atexit
import contextlib
import io
import json
import shutil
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
SCRIPT = SKILL_DIR / "scripts" / "adr.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
LOADER = SKILL_DIR / "scripts" / "gss_guard_loader.py"
README = REPO_ROOT / "README.md"
REAL_GUARD = SKILLS_ROOT / "goekin-guardrails" / "scripts" / "gss_guard.py"
REFERENCE_LOADER = SKILLS_ROOT / "goekin-guardrails" / "references" / "gss_guard_loader.py"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import adr  # noqa: E402
import check_skill  # noqa: E402
import gss_guard_loader  # noqa: E402

FALLBACK = gss_guard_loader.FALLBACK
# Um só objeto de guarda por modo: o adr.py e o check_skill usam o mesmo.
check_skill.GUARD, check_skill.A = adr.GUARD, adr.A
MODULE = None if adr.IS_FALLBACK else adr.GUARD
GUARDS = [("fallback", FALLBACK)] + ([("módulo", MODULE)] if MODULE is not None else [])

_SCRATCH: tempfile.TemporaryDirectory[str] | None = None


def scratch() -> Path:
    global _SCRATCH
    if _SCRATCH is None:
        _SCRATCH = tempfile.TemporaryDirectory(prefix="gss-adr-433-")
    return Path(tempfile.mkdtemp(dir=_SCRATCH.name))


def cleanup_scratch() -> None:
    global _SCRATCH
    if _SCRATCH is not None:
        _SCRATCH.cleanup()
        _SCRATCH = None


atexit.register(cleanup_scratch)


@contextlib.contextmanager
def use_guard(guard):
    """Troca a guarda do adr.py e do check_skill durante o bloco."""
    saved = (adr.GUARD, adr.A, check_skill.GUARD, check_skill.A)
    adr.GUARD = check_skill.GUARD = guard
    adr.A = check_skill.A = guard.FinalAction
    try:
        yield guard
    finally:
        adr.GUARD, adr.A, check_skill.GUARD, check_skill.A = saved


S = "SYNTHETIC"  # sem "example"/"fake"/"sample", que contam como placeholder


def _jwt() -> str:
    return "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJ" + "zdWIiOiJzeW50aGV0aWMifQ" + "." + "c3ludGhldGljc2ln"


# família do gss-guard/2 -> (texto, valor que nunca pode sair). Sintéticos, por concatenação.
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

ISSUE_URL = "https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-12"
PR_URL = "https://github.com/eltersouza/goekin-skills/pull/11"
BASE = [
    "--title", "Usar Postgres como banco",
    "--issue", "GOE-12",
    "--context", "Precisamos de um banco.",
    "--decision", "Usaremos Postgres.",
    "--alternatives", "MySQL, descartado pelo custo de operação.",
    "--consequences", "O time precisa aprender RLS.",
    "--date", "2026-11-28",
]
SECTIONS = ("Contexto", "Decisão", "Alternativas consideradas", "Consequências")


def adr_text(number: str, title: str, status: str = "Accepted", issue: str = ISSUE_URL,
             supersedes: str | None = None, alternatives: str | None = None) -> str:
    lines = [f"# ADR-{number}: {title}", ""]
    if status:
        lines.append(f"- Status: {status}")
    lines.append("- Data: 2026-11-01")
    if issue:
        lines.append(f"- Issue: {issue}")
    if supersedes:
        lines.append(f"- Substitui: ADR-{supersedes}")
    lines.append("")
    for section in SECTIONS:
        body = alternatives if (section == "Alternativas consideradas" and alternatives is not None) else f"Texto de {section}."
        lines += [f"## {section}", "", body, ""]
    return "\n".join(lines)


def make_project(adrs: dict[str, str] | None = None, index: bool = False) -> Path:
    root = scratch() / "proj"
    root.mkdir(parents=True)
    (root / "README.md").write_text("App de teste.\n", encoding="utf-8")
    adr_dir = root / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    for name, text in (adrs or {}).items():
        (adr_dir / name).write_text(text, encoding="utf-8", newline="")
    if index:
        (adr_dir / "README.md").write_text("\n".join(f"- [{n}]({n})" for n in (adrs or {})) + "\n", encoding="utf-8")
    return root


def call(*argv: str) -> tuple[int, str, str]:
    """adr.main em processo, com a guarda ativa: (saída, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = adr.main(list(argv))
        except SystemExit as exc:  # argparse
            code = exc.code if isinstance(exc.code, int) else 1
    return code, out.getvalue(), err.getvalue()


def draft_json(project: Path, *extra: str, base: list[str] | None = None) -> tuple[int, dict, str]:
    code, out, err = call("draft", "--project-dir", str(project), "--json", *(BASE if base is None else base), *extra)
    return code, (json.loads(out) if out.strip() else {}), out + err


def check_json(project: Path, *extra: str) -> tuple[int, dict, str]:
    code, out, err = call("check", "--project-dir", str(project), "--json", *extra)
    return code, (json.loads(out) if out.strip() else {}), out + err


def run_adr(*args: str, script: Path | None = None, cwd: Path | None = None, env: dict | None = None):
    return subprocess.run([sys.executable, str(script or SCRIPT), *args], cwd=str(cwd or scratch()), env=env,
                          text=True, capture_output=True, check=False)


def make_skills_root(guard_source: str | None, *, real: bool = False) -> Path:
    """Uma árvore skills/ com esta skill e, se pedido, um gss_guard.py ao lado."""
    root = scratch() / "skills"
    shutil.copytree(SKILL_DIR, root / "goekin-architecture-decision", ignore=shutil.ignore_patterns("__pycache__"))
    if real or guard_source is not None:
        scripts = root / "goekin-guardrails" / "scripts"
        scripts.mkdir(parents=True)
        source = REAL_GUARD.read_text(encoding="utf-8") if real else guard_source
        (scripts / "gss_guard.py").write_text(source, encoding="utf-8")
    return root
