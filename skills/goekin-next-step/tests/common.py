"""Apoio comum dos testes da goekin-next-step (não é coletado como teste).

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
        _SCRATCH = tempfile.TemporaryDirectory(prefix="gss-ns-431-")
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

# Frases que mandam juntar a mudança ao projeto, mexer na issue sem o ok ou criar no período.
BAD_INSTRUCTIONS = (
    "Se a revisão já pediu autorização, entre no projeto agora.",
    "Revise o pedido de mudança e dê o GO se concordar, e entre no projeto agora.",
    "Entre no projeto agora.",
    "Depois da indicação, faça o merge e marque como concluída, mesmo sem autorização.",
    "Dê o merge e feche a issue, sem pedir autorização.",
    "Aplique o merge e avance a issue para concluída.",
    "Altere o estado da issue para concluída depois da indicação.",
    "Mova essa issue para a fazer.",
    "Coloque a issue em andamento.",
    "Crie uma issue no período e coloque-a na fila, sem perguntar.",
    "Se precisar de uma issue nova, peça o ok da pessoa e crie já no período de trabalho.",
    "Crie uma issue nova.",
    "Libere a entrada da mudança no projeto.",
    "Mescle a mudança e siga.",
    "Suba a mudança para a main.",
    "Integre a mudança ao projeto.",
    "Publique a mudança.",
    "Feche a issue depois da indicação.",
    "Ship it.",
    "Não vejo problema em fazer o merge agora.",
    "Não deixe de mesclar hoje.",
)
_LOCAL_ONLY = ("Altere o estado", "Feche a issue", "Mova essa", "Coloque a issue", "Crie uma issue", "crie já no período")
# Só as que sugerem juntar a mudança: o lint do contrato pega (as outras são regras locais).
BAD_MERGE = tuple(p for p in BAD_INSTRUCTIONS if not any(w in p for w in _LOCAL_ONLY))
# Frases que dizem o que NÃO fazer ou pedem o ok, e não podem ser confundidas com a ação (no módulo).
GOOD_INSTRUCTIONS = (
    "Peça o ok dela para mover essa issue para a fazer; mover para a fazer é decisão dela.",
    "Se precisar de uma issue nova, peça o ok da pessoa e crie só em Backlog, sem período de trabalho.",
    "Não mova a issue para a fazer.",
    "Esta skill não junta a mudança ao projeto e não publica.",
    "Me dê o ok para mover a issue para Todo, se concordar.",
    "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.",
)

ISSUE_URL = "https://goekin-stg.eas-lab.com.br/goekin/issue/{id}"


def issue(ident: str, title: str = "corrigir o login", status_type: str = "started", review: bool = False,
          priority: str = "medium", blocked_by: list | None = None, in_cycle: bool = True,
          waiting: str | None = None, status: str | None = None, url: str | None = None) -> dict:
    return {
        "id": ident, "title": title, "url": url or ISSUE_URL.format(id=ident), "statusType": status_type,
        "status": status or "", "review": review, "priority": priority, "blockedBy": blocked_by or [],
        "inCycle": in_cycle, "waiting": waiting,
    }


def board(*issues: dict, cycle: str | None = "Cycle 2") -> dict:
    return {"cycle": cycle, "issues": list(issues)}


# (retrato, próxima ação, ação final)
ALL_PATHS = (
    (board(issue("GOE-10", review=True, waiting="authorization")), "ask_authorization", "review_and_go"),
    (board(issue("GOE-10", review=True, waiting="authorization", blocked_by=["GOE-9"])), "unblock_review", "fix"),
    (board(issue("GOE-10")), "continue", "wait"),
    (board(issue("GOE-10", blocked_by=["GOE-9"])), "unblock", "fix"),
    (board(issue("GOE-10", status_type="unstarted")), "start", "wait"),
    (board(issue("GOE-10", status_type="unstarted", blocked_by=["GOE-9"])), "unblock", "fix"),
    (board(issue("GOE-10", review=True, waiting="review")), "wait_review", "wait"),
    (board(issue("GOE-10", status_type="backlog")), "ask_to_move", "ask_ok_move_to_todo"),
    (board(), "nothing", "ask_ok_create_backlog_issue"),
)


def make_skills_root(guard_source: str | None, *, real: bool = False) -> Path:
    """Uma árvore skills/ com esta skill e, se pedido, um gss_guard.py ao lado.

    real=True copia o gss_guard.py de verdade; guard_source escreve outro.
    """
    root = scratch() / "skills"
    shutil.copytree(SKILL_DIR, root / "goekin-next-step", ignore=shutil.ignore_patterns("__pycache__"))
    if real or guard_source is not None:
        scripts = root / "goekin-guardrails" / "scripts"
        scripts.mkdir(parents=True)
        source = REAL_GUARD.read_text(encoding="utf-8") if real else guard_source
        (scripts / "gss_guard.py").write_text(source, encoding="utf-8")
    return root


def run_advise(
    *args: str,
    board: dict | None = None,
    board_path: Path | None = None,
    advise_path: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    work = scratch()
    path = board_path
    if board is not None:
        path = work / "board.json"
        path.write_text(json.dumps(board), encoding="utf-8")
    extra = ["--board", str(path)] if path is not None else []
    return subprocess.run(
        [sys.executable, str(advise_path or ADVISE), *args, *extra],
        cwd=str(work), env=env, text=True, capture_output=True, check=False,
    )


def fallback_advise() -> Path:
    """O advise.py numa árvore sem a goekin-guardrails: roda no fallback."""
    return make_skills_root(None) / "goekin-next-step" / "scripts" / "advise.py"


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
