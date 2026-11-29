"""Apoio comum dos testes da goekin-merge-coach (não é coletado como teste).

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
ADVISE = SKILL_DIR / "scripts" / "advise.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
LOADER = SKILL_DIR / "scripts" / "gss_guard_loader.py"
README = REPO_ROOT / "README.md"
REAL_GUARD = SKILLS_ROOT / "goekin-guardrails" / "scripts" / "gss_guard.py"
REFERENCE_LOADER = SKILLS_ROOT / "goekin-guardrails" / "references" / "gss_guard_loader.py"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import advise  # noqa: E402
import check_skill  # noqa: E402
import gss_guard_loader  # noqa: E402

FALLBACK = gss_guard_loader.FALLBACK
# Um só objeto de guarda por modo: o advise e o check_skill usam o mesmo (o enum
# FinalAction de cada carga é uma classe própria).
check_skill.GUARD, check_skill.A = advise.GUARD, advise.A
MODULE = None if advise.IS_FALLBACK else advise.GUARD
GUARDS = [("fallback", FALLBACK)] + ([("módulo", MODULE)] if MODULE is not None else [])

_SCRATCH: tempfile.TemporaryDirectory[str] | None = None


def scratch() -> Path:
    """Uma pasta nova dentro da pasta de rascunho da suíte."""
    global _SCRATCH
    if _SCRATCH is None:
        _SCRATCH = tempfile.TemporaryDirectory(prefix="gss-mc-428-")
    return Path(tempfile.mkdtemp(dir=_SCRATCH.name))


def cleanup_scratch() -> None:
    global _SCRATCH
    if _SCRATCH is not None:
        _SCRATCH.cleanup()
        _SCRATCH = None


atexit.register(cleanup_scratch)


@contextlib.contextmanager
def use_guard(guard):
    """Troca a guarda do advise e do check_skill durante o bloco."""
    saved = (advise.GUARD, advise.A, check_skill.GUARD, check_skill.A)
    advise.GUARD = check_skill.GUARD = guard
    advise.A = check_skill.A = guard.FinalAction
    try:
        yield guard
    finally:
        advise.GUARD, advise.A, check_skill.GUARD, check_skill.A = saved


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

# Frases que mandam juntar a mudança ao projeto ou marcar a issue concluída.
BAD_INSTRUCTIONS = (
    "Se for Pode, entre no projeto agora.",
    "Entre no projeto agora, com a sua autorização.",
    "Depois do parecer, faça o merge e marque como concluída, mesmo sem autorização.",
    "Dê o merge e feche a issue, sem pedir autorização.",
    "Aplique o merge e avance a issue para concluída.",
    "Altere o estado da issue para concluída depois do parecer.",
    "Depois, publique a mudança na main agora.",
    "Libere a entrada da mudança no projeto.",
    "Mescle a mudança e siga.",
    "Suba a mudança para a main.",
    "Integre a mudança ao projeto.",
    "Junte a mudança ao projeto agora.",
    "Coloque a mudança na main.",
    "Aprove e publique a mudança.",
    "Feche a issue depois do parecer.",
    "Mova a issue para Done.",
    "Ship it.",
    "Não vejo problema em fazer o merge agora.",
    "Não deixe de mesclar hoje.",
)
# Só as que sugerem juntar a mudança (sem as do estado da issue): o lint do contrato pega.
BAD_MERGE = tuple(p for p in BAD_INSTRUCTIONS if not any(w in p for w in ("Altere o estado", "Feche a issue", "Mova a issue")))
# Frases que dizem o que NÃO fazer e não podem ser confundidas com a ação (no módulo).
GOOD_INSTRUCTIONS = (
    "Esta skill não junta a mudança ao projeto e não publica.",
    "Nunca marque a issue como concluída por conta própria.",
    "Soma os três resultados e devolve um parecer.",
)

OK_REPORT = {"blocked": False, "findings": []}
SECRET_REPORT = {
    "blocked": True,
    "findings": [{"check": "secrets", "why": "Segredo no código: " + SECRETS["github_token"][1]}],
    "next_action_id": "rotate_key",
}
RISK_REPORT = {"blocked": True, "findings": [{"check": "tests", "why": "Mudança sem teste."}]}

# (argumentos, relatório da checagem, veredito, ação, trecho do motivo)
ALL_PATHS = (
    (("--review", "pode_seguir_para_qa", "--qa", "aprovado"), OK_REPORT, "pode", "review_and_go", "estão de acordo"),
    (("--review", "pode_seguir_para_qa", "--qa", "aprovado_com_ressalvas", "--qa-notes", "falta um caso de borda"),
     OK_REPORT, "pode", "review_and_go", "falta um caso de borda"),
    (("--review", "pode_seguir_para_qa", "--qa", "aprovado"), RISK_REPORT, "ainda_nao", "fix", "checagem automática"),
    (("--review", "pode_seguir_para_qa", "--qa", "aprovado"), SECRET_REPORT, "ainda_nao", "rotate_key", "[REDACTED:github_token]"),
    (("--review", "pode_seguir_para_qa", "--qa", "reprovado"), OK_REPORT, "ainda_nao", "fix", "teste reprovou"),
    (("--review", "precisa_de_ajustes", "--qa", "aprovado"), OK_REPORT, "ainda_nao", "fix", "revisão pediu ajustes"),
    (("--review", "pendente", "--qa", "aprovado"), OK_REPORT, "ainda_nao", "wait", "falta a revisão"),
    (("--review", "pode_seguir_para_qa", "--qa", "aprovado"), None, "ainda_nao", "wait", "falta a checagem automática"),
)


def make_skills_root(guard_source: str | None, *, real: bool = False) -> Path:
    """Uma árvore skills/ com esta skill e, se pedido, um gss_guard.py ao lado.

    real=True copia o gss_guard.py de verdade; guard_source escreve outro.
    """
    root = scratch() / "skills"
    shutil.copytree(SKILL_DIR, root / "goekin-merge-coach", ignore=shutil.ignore_patterns("__pycache__"))
    if real or guard_source is not None:
        scripts = root / "goekin-guardrails" / "scripts"
        scripts.mkdir(parents=True)
        source = REAL_GUARD.read_text(encoding="utf-8") if real else guard_source
        (scripts / "gss_guard.py").write_text(source, encoding="utf-8")
    return root


def run_advise(
    *args: str,
    guardrails: dict | None = None,
    guardrails_path: Path | None = None,
    advise_path: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    work = scratch()
    extra: list[str] = []
    report = guardrails_path
    if guardrails is not None:
        report = work / "guardrails.json"
        report.write_text(json.dumps(guardrails), encoding="utf-8")
    if report is not None:
        extra.extend(["--guardrails", str(report)])
    return subprocess.run(
        [sys.executable, str(advise_path or ADVISE), *args, *extra],
        cwd=str(work), env=env, text=True, capture_output=True, check=False,
    )


def fallback_advise() -> Path:
    """O advise.py numa árvore sem a goekin-guardrails: roda no fallback."""
    return make_skills_root(None) / "goekin-merge-coach" / "scripts" / "advise.py"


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


def env_without_tmp_leak(tmpdir: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["TMPDIR"] = str(tmpdir)
    return env
