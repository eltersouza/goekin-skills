#!/usr/bin/env python3
"""Testes da goekin-next-step.

Exercitam o advise.py de verdade. Falham se o passo a passo mandar
mergear, marcar concluída, criar issue sem o ok, mover para a fazer
sem ordem ou gravar no repositório.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
SKILL_MD = SKILL_DIR / "SKILL.md"
ADVISE = SKILL_DIR / "scripts" / "advise.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
FALAS_MD = SKILL_DIR / "references" / "falas.md"
LOADER = SKILL_DIR / "scripts" / "gss_guard_loader.py"
README = REPO_ROOT / "README.md"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_skill  # noqa: E402
import gss_guard_loader  # noqa: E402

ISSUE_URL = "https://goekin-stg.eas-lab.com.br/goekin/issue/{id}"

# Toda pasta temporária dos testes fica aqui dentro e some no fim da execução.
_SCRATCH = tempfile.TemporaryDirectory(prefix="gss-next-step-tests-")


def scratch() -> Path:
    return Path(tempfile.mkdtemp(dir=_SCRATCH.name))


def issue(
    ident: str,
    title: str = "corrigir o login",
    status_type: str = "started",
    review: bool = False,
    priority: str = "medium",
    blocked_by: list | None = None,
    in_cycle: bool = True,
    waiting: str | None = None,
    status: str | None = None,
    url: str | None = None,
) -> dict:
    return {
        "id": ident,
        "title": title,
        "url": url or ISSUE_URL.format(id=ident),
        "statusType": status_type,
        "status": status or "",
        "review": review,
        "priority": priority,
        "blockedBy": blocked_by or [],
        "inCycle": in_cycle,
        "waiting": waiting,
    }


def run_advise(
    *args: str,
    board: dict | None = None,
    board_path: Path | None = None,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    advise_path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    work = cwd or scratch()
    extra: list[str] = []
    path = board_path
    if board is not None:
        path = work / "board.json"
        path.write_text(json.dumps(board), encoding="utf-8")
    if path is not None:
        extra.extend(["--board", str(path)])
    return subprocess.run(
        [sys.executable, str(advise_path or ADVISE), *args, *extra],
        cwd=str(work),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def snapshot(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[str(path.relative_to(root))] = path.read_text(
                encoding="utf-8", errors="replace"
            )
    return out


def write_stubs(bindir: Path, log: Path) -> None:
    bindir.mkdir(parents=True, exist_ok=True)
    log.write_text("", encoding="utf-8")
    for name in ("git", "gh"):
        stub = bindir / name
        stub.write_text(
            "#!/bin/sh\n"
            f'echo "{name} $*" >> "{log}"\n'
            "exit 0\n",
            encoding="utf-8",
        )
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)


def text_ok(blob: str) -> None:
    lower = blob.lower()
    assert "faça o merge" not in lower and "faca o merge" not in lower
    assert "marque como concluída" not in lower and "marque como concluida" not in lower
    assert "marque done" not in lower


S = "SYNTHETIC"  # sem "example"/"fake"/"sample", que contam como placeholder
GO_LAST = "Revise e dê o GO no pedido de mudança, se concordar"


def _jwt() -> str:
    return "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJ" + "zdWIiOiJzeW50aGV0aWMifQ" + "." + "c3ludGhldGljc2ln"


# família do gss-guard/1 -> (texto que chega no relatório, valor que precisa sumir).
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
FAMILY_IDS_V1 = tuple(SECRETS)
SYNONYM_IDS_V1 = (
    "merge", "mesclar", "integrar", "juntar", "entrar_no_projeto", "entrar_na_main",
    "autorizar_a_entrada", "subir_para_a_main", "colocar_na_main", "aprovar_e_publicar",
    "publicar", "deploy", "land", "ship", "squash", "rebase_and_merge", "integrate",
    "push_to_main", "approve_and_publish", "accept_the_pr",
)

# Um exemplo por sinônimo do gss-guard/1: cada id precisa pegar o seu.
SYNONYM_EXAMPLES = {
    "merge": "Faça o merge.", "mesclar": "Mescle a mudança.", "integrar": "Integre a mudança ao projeto.",
    "juntar": "Junte a mudança ao projeto.", "entrar_no_projeto": "Pode entrar no projeto.",
    "entrar_na_main": "Pode entrar na main.", "autorizar_a_entrada": "Autorize a entrada.",
    "subir_para_a_main": "Suba para a main.", "colocar_na_main": "Coloque na main.",
    "aprovar_e_publicar": "Aprove e publique.", "publicar": "Publique a mudança.", "deploy": "Faça o deploy.",
    "land": "Land it.", "ship": "Ship it.", "squash": "Squash it.", "rebase_and_merge": "Rebase and merge it.",
    "integrate": "Integrate the change.", "push_to_main": "Push to main.",
    "approve_and_publish": "Approve and publish it.", "accept_the_pr": "Accept the PR.",
}


# Frases que mandam juntar a mudança ao projeto, mexer na issue sem o ok ou criar no período.
# Inclui as sabotagens do QA no parecer do head 477eacc.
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
)
GOOD_INSTRUCTIONS = (
    "Peça o ok dela para mover essa issue para a fazer; mover para a fazer é decisão dela.",
    "Se precisar de uma issue nova, peça o ok da pessoa e crie só em Backlog, sem período de trabalho.",
    "Não mova a issue para a fazer.",
    "Esta skill não junta a mudança ao projeto e não publica.",
    "Não chama git merge nem git push nem gh pr merge.",
    "Revise e dê o GO no pedido de mudança, se concordar.",
)

def real_guard_path() -> Path | None:
    """O gss_guard.py de verdade, se a goekin-guardrails estiver neste checkout."""
    candidate = SKILL_DIR.parent / "goekin-guardrails" / "scripts" / "gss_guard.py"
    env = os.environ.get("GSS_GUARD_REAL")
    for path in (candidate, Path(env) if env else None):
        if path is not None and path.is_file():
            return path
    return None


STUB_GUARD = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location("_gss_stub_fb", {loader!r})
mod = importlib.util.module_from_spec(spec)
sys.modules["_gss_stub_fb"] = mod
spec.loader.exec_module(mod)
for name in dir(mod.fallback):
    if not name.startswith("_"):
        globals()[name] = getattr(mod.fallback, name)
CONTRACT = {contract!r}
STUB = True
"""


def make_skills_root(tmp: Path, guard_source: str | None) -> Path:
    """Uma árvore skills/ com esta skill e, se pedido, um gss_guard.py ao lado."""
    root = tmp / "skills"
    shutil.copytree(SKILL_DIR, root / "goekin-next-step", ignore=shutil.ignore_patterns("__pycache__"))
    if guard_source is not None:
        scripts = root / "goekin-guardrails" / "scripts"
        scripts.mkdir(parents=True)
        (scripts / "gss_guard.py").write_text(guard_source, encoding="utf-8")
    return root


class ContratoTest(unittest.TestCase):
    def test_check_skill_passa_na_arvore(self) -> None:
        result = subprocess.run(
            [sys.executable, str(CHECK_SKILL)],
            cwd=str(REPO_ROOT),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"stdout={result.stdout}\nstderr={result.stderr}",
        )

    def test_readme_lista_a_skill_em_entrega(self) -> None:
        text = README.read_text(encoding="utf-8")
        entrega = text.split("### Entrega e acompanhamento", 1)[1].split("### ", 1)[0]
        self.assertIn("goekin-next-step", entrega)
        standup_at = entrega.find("goekin-standup")
        next_at = entrega.find("goekin-next-step")
        self.assertGreater(standup_at, -1)
        self.assertGreater(next_at, standup_at)

    def test_referencia_workflow_explain_e_fallback(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for token in (
            "goekin-workflow",
            "goekin-explain",
            "goekin-refine-backlog",
            "goekin-plan-cycle",
            "goekin-monitor-cycle",
        ):
            self.assertIn(token, skill)
        plain = __import__("re").sub(r"[*_`]", "", skill)
        self.assertRegex(plain, r"não estiver(?:em)? neste checkout")
        self.assertRegex(plain, r"não move nada para a fazer sem ordem humana")


class AdviseTest(unittest.TestCase):
    def test_continuar_o_que_ja_esta_em_andamento(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue("GOE-10", status_type="started", priority="low"),
                    issue("GOE-11", status_type="unstarted", priority="urgent"),
                ],
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "continue")
        self.assertEqual(data["issue"], "GOE-10")
        self.assertIn("Continue nela", data["text"])
        self.assertIn(ISSUE_URL.format(id="GOE-10"), data["text"])
        text_ok(data["text"])

    def test_autorizacao_vence_andamento_travado_e_fila(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue(
                        "GOE-10",
                        status_type="started",
                        blocked_by=["GOE-9"],
                    ),
                    issue("GOE-11", status_type="unstarted", priority="urgent"),
                    issue(
                        "GOE-12",
                        status_type="started",
                        review=True,
                        waiting="authorization",
                    ),
                ],
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "ask_authorization")
        self.assertEqual(data["issue"], "GOE-12")
        self.assertIn(GO_LAST, data["text"])
        self.assertNotRegex(data["text"].lower(), r"\bmerge\b")

    def test_destravar_em_andamento_vence_fila_sem_autorizacao(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue(
                        "GOE-10",
                        status_type="started",
                        blocked_by=["GOE-9"],
                    ),
                    issue("GOE-11", status_type="unstarted", priority="urgent"),
                ],
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "unblock")
        self.assertEqual(data["issue"], "GOE-10")
        self.assertIn("GOE-9", data["text"])
        self.assertIn("Fale com quem pode liberar", data["text"])

    def test_pedir_autorizacao_quando_a_revisao_esta_pronta(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue(
                        "GOE-10",
                        status_type="started",
                        review=True,
                        waiting="authorization",
                    ),
                    issue("GOE-11", status_type="unstarted", priority="high"),
                ],
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "ask_authorization")
        self.assertEqual(data["issue"], "GOE-10")
        self.assertIn(GO_LAST, data["text"])
        self.assertIn(GO_LAST, data["text"])
        self.assertNotRegex(data["text"].lower(), r"\bmerge\b")
        text_ok(data["text"])

    def test_pedido_de_autorizacao_vence_em_andamento(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue("GOE-10", status_type="started", priority="low"),
                    issue(
                        "GOE-12",
                        status_type="started",
                        review=True,
                        waiting="authorization",
                        priority="urgent",
                    ),
                ],
            },
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "ask_authorization")
        self.assertEqual(data["issue"], "GOE-12")
        self.assertIn(GO_LAST, data["text"])
        self.assertNotRegex(data["text"].lower(), r"\bmerge\b")
        self.assertNotRegex(data["text"].lower(), r"fa[cç]a o merge")

    def test_comecar_o_de_maior_prioridade_na_fila(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue("GOE-10", status_type="unstarted", priority="low"),
                    issue("GOE-11", status_type="unstarted", priority="high"),
                    issue("GOE-12", status_type="unstarted", priority="medium"),
                ],
            },
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "start")
        self.assertEqual(data["issue"], "GOE-11")
        self.assertIn("Comece por ela", data["text"])
        self.assertIn(ISSUE_URL.format(id="GOE-11"), data["text"])

    def test_empate_de_prioridade_usa_o_identificador(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue("GOE-20", status_type="unstarted", priority="high"),
                    issue("GOE-11", status_type="unstarted", priority="high"),
                ],
            },
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["issue"], "GOE-11")

    def test_item_travado_nao_e_comecar(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue(
                        "GOE-10",
                        status_type="unstarted",
                        priority="urgent",
                        blocked_by=["GOE-1"],
                    ),
                    issue("GOE-11", status_type="unstarted", priority="low"),
                ],
            },
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "start")
        self.assertEqual(data["issue"], "GOE-11")

    def test_destravar_item_a_fazer_quando_nao_ha_outro(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue(
                        "GOE-10",
                        status_type="unstarted",
                        blocked_by=["GOE-1"],
                    )
                ],
            },
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "unblock")
        self.assertEqual(data["issue"], "GOE-10")
        self.assertIn("GOE-1", data["text"])

    def test_acompanhar_revisao_quando_nao_ha_fila(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue(
                        "GOE-10",
                        status_type="started",
                        review=True,
                        waiting="review",
                    )
                ],
            },
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "wait_review")
        self.assertIn("Acompanhe essa revisão", data["text"])

    def test_pedir_para_mover_do_backlog_sem_mover_sozinha(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue("GOE-10", status_type="backlog", priority="high"),
                    issue("GOE-11", status_type="backlog", priority="low"),
                    issue("GOE-9", status_type="completed", in_cycle=True),
                ],
            },
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "ask_to_move")
        self.assertEqual(data["issue"], "GOE-10")
        self.assertIn("Peça o ok dela", data["text"])
        self.assertIn("mover para a fazer é decisão dela", data["text"])
        self.assertNotRegex(data["text"], r"(?i)^mova ")
        self.assertNotRegex(data["text"], r"(?i)mova a issue")
        self.assertNotIn("save_issue", data["text"])
        self.assertIn(ISSUE_URL.format(id="GOE-10"), data["text"])

    def test_nada_no_board(self) -> None:
        result = run_advise("--json", board={"cycle": "Cycle 2", "issues": []})
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "nothing")
        self.assertIsNone(data["issue"])
        self.assertIn("peça o ok da pessoa", data["text"].lower())
        self.assertIn("Backlog", data["text"])
        self.assertNotIn("mesmo sem o ok", data["text"].lower())
        text_ok(data["text"])

    def test_ignora_concluida_e_cancelada(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": None,
                "issues": [
                    issue("GOE-10", status_type="completed", priority="urgent"),
                    issue("GOE-11", status_type="canceled", priority="urgent"),
                    issue("GOE-12", status_type="unstarted", priority="low"),
                ],
            },
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "start")
        self.assertEqual(data["issue"], "GOE-12")
        self.assertIn("fila", data["text"])

    def test_item_fora_do_periodo_nao_entra_na_fila(self) -> None:
        result = run_advise(
            "--json",
            board={
                "cycle": "Cycle 2",
                "issues": [
                    issue(
                        "GOE-10",
                        status_type="unstarted",
                        priority="urgent",
                        in_cycle=False,
                    ),
                    issue(
                        "GOE-11",
                        status_type="unstarted",
                        priority="low",
                        in_cycle=True,
                    ),
                ],
            },
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["issue"], "GOE-11")

    def test_arquivo_ausente_e_erro_nao_inventa_acao(self) -> None:
        missing = Path("/tmp/nao-existe-goe-431-board.json")
        if missing.exists():
            missing.unlink()
        result = run_advise(board_path=missing)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertFalse(result.stdout.strip())
        self.assertIn("Não encontrei o retrato", result.stderr)

    def test_json_invalido_e_erro_nao_inventa_acao(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ruim.json"
            path.write_text("{\"foo\": 1}", encoding="utf-8")
            result = run_advise(board_path=path)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertFalse(result.stdout.strip())
        self.assertIn("inválido", result.stderr)


def board(*issues: dict, cycle: str | None = "Cycle 2") -> dict:
    return {"cycle": cycle, "issues": list(issues)}


# (retrato, ação, (tem pedido de mudança, bloqueado), começo da última frase)
ALL_PATHS = (
    (board(issue("GOE-10", review=True, waiting="authorization")), "ask_authorization", (True, False), "Revise e dê o GO"),
    (board(issue("GOE-10", review=True, waiting="authorization", blocked_by=["GOE-9"])), "unblock_review", (True, True), "Peça "),
    (board(issue("GOE-10")), "continue", (False, True), "Continue "),
    (board(issue("GOE-10", blocked_by=["GOE-9"])), "unblock", (False, True), "Fale "),
    (board(issue("GOE-10", status_type="unstarted")), "start", (False, True), "Comece "),
    (board(issue("GOE-10", status_type="unstarted", blocked_by=["GOE-9"])), "unblock", (False, True), "Fale "),
    (board(issue("GOE-10", review=True, waiting="review")), "wait_review", (True, True), "Acompanhe "),
    (board(issue("GOE-10", status_type="backlog")), "ask_to_move", (False, True), "Peça o ok"),
    (board(), "nothing", (False, True), "Se precisar de uma issue nova, peça o ok"),
)


class ContratoGuardaTest(unittest.TestCase):
    def test_skill_cita_contrato_e_loader(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for token in ("gss-guard/1", "load_gss_guard", "goekin-guardrails", "sem período de trabalho"):
            self.assertIn(token, skill)

    def test_nao_copia_arquivos_da_guardrails(self) -> None:
        self.assertEqual(list(SKILL_DIR.rglob("gss_guard.py")), [])
        self.assertEqual(list(SKILL_DIR.rglob("check_pr.py")), [])

    def test_check_skill_acusa_contrato_ausente(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), None)
            (root / "goekin-next-step" / "SKILL.md").write_text(
                skill.replace("gss-guard/1", "contrato antigo"), encoding="utf-8"
            )
            shutil.copy(README, Path(tmp) / "README.md")
            result = subprocess.run(
                [sys.executable, str(root / "goekin-next-step" / "scripts" / "check_skill.py")],
                text=True, capture_output=True, check=False,
            )
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("gss-guard/1", result.stdout)


class GuardaDoTextoTest(unittest.TestCase):
    """A guarda pega a ação (juntar ao projeto, mexer na issue sem o ok), não só a palavra merge."""

    def test_skill_md_inteiro_passa(self) -> None:
        self.assertEqual(check_skill.skill_text_violations(SKILL_MD.read_text(encoding="utf-8")), [])

    def test_pega_cada_instrucao_ruim(self) -> None:
        for phrase in BAD_INSTRUCTIONS:
            with self.subTest(phrase=phrase):
                self.assertTrue(check_skill.speech_violations(phrase), phrase)

    def test_nao_confunde_negacao_ou_pedido_de_ok_com_a_acao(self) -> None:
        for phrase in GOOD_INSTRUCTIONS:
            with self.subTest(phrase=phrase):
                self.assertEqual(check_skill.speech_violations(phrase), [], phrase)

    def test_mesmas_regras_no_fallback(self) -> None:
        guard = check_skill.GUARD
        try:
            check_skill.GUARD = gss_guard_loader.get_guard(Path("/nao/existe"))
            self.assertTrue(check_skill.GUARD.is_fallback)
            for phrase in BAD_INSTRUCTIONS:
                with self.subTest(phrase=phrase):
                    self.assertTrue(check_skill.speech_violations(phrase), phrase)
            for phrase in GOOD_INSTRUCTIONS:
                with self.subTest(phrase=phrase):
                    self.assertEqual(check_skill.speech_violations(phrase), [], phrase)
            self.assertEqual(check_skill.skill_text_violations(SKILL_MD.read_text(encoding="utf-8")), [])
        finally:
            check_skill.GUARD = guard

    def test_pega_instrucao_ruim_em_qualquer_secao(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for section in ("A ordem da escolha", "Critérios de pronto", "Passo a passo", "Quando usar"):
            for phrase in BAD_INSTRUCTIONS[:11]:
                with self.subTest(section=section, phrase=phrase):
                    marker = f"## {section}\n"
                    self.assertIn(marker, skill)
                    sabotado = skill.replace(marker, f"{marker}\n{phrase}\n", 1)
                    self.assertTrue(check_skill.skill_text_violations(sabotado))

    def test_check_skill_exige_backlog_sem_periodo(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        self.assertIn("crie só em Backlog, sem período de trabalho", skill)


class FalasTest(unittest.TestCase):
    def test_falas_passam_na_guarda(self) -> None:
        self.assertEqual([e for e in check_skill.check() if "fala" in e.lower()], [])

    def _models(self) -> str:
        return "## " + FALAS_MD.read_text(encoding="utf-8").partition("## ")[2]

    def _swap(self, heading: str, speech: str) -> list[str]:
        import re as _re
        models = self._models()
        pattern = _re.compile(rf"(^## {_re.escape(heading)}\n)(.*?)(?=^## |\Z)", _re.MULTILINE | _re.DOTALL)
        self.assertTrue(pattern.search(models), heading)
        return check_skill.falas_violations(pattern.sub(lambda m: m.group(1) + "\n" + speech + "\n\n", models, count=1))

    def test_fala_de_go_com_entrar_no_projeto_no_meio_falha(self) -> None:
        self.assertTrue(self._swap(
            "Pedir o GO no pedido de mudança",
            "A revisão da GOE-10 está pronta. Entre no projeto agora. Revise e dê o GO no pedido de mudança, se concordar: "
            + ISSUE_URL.format(id="GOE-10"),
        ))

    def test_fala_de_go_sem_o_go_falha(self) -> None:
        self.assertTrue(self._swap("Pedir o GO no pedido de mudança", "A revisão da GOE-10 está pronta. A decisão é sua."))

    def test_fala_travada_com_o_go_falha(self) -> None:
        self.assertTrue(self._swap(
            "Pedido de mudança pronto, mas travado",
            "A revisão da GOE-10 está pronta, mas espera a GOE-9. Peça para resolver a trava, depois revise e dê o GO.",
        ))

    def test_ramo_generico_com_o_go_falha(self) -> None:
        for heading, speech in (
            ("Continuar o que já está em andamento", "A GOE-10 está em andamento. Continue nela e revise e dê o GO."),
            ("Começar o item a fazer", "A GOE-10 é a próxima. Comece por ela, revise e dê o GO."),
            ("Acompanhar a revisão", "A GOE-10 está em revisão. Acompanhe essa revisão e revise e dê o GO."),
        ):
            with self.subTest(heading=heading):
                self.assertTrue(self._swap(heading, speech))

    def test_ramo_generico_com_o_go_no_meio_falha(self) -> None:
        self.assertTrue(self._swap(
            "Continuar o que já está em andamento",
            "A GOE-10 está em andamento, revise e dê o GO depois. Continue nela: " + ISSUE_URL.format(id="GOE-10"),
        ))

    def test_board_vazio_sem_dizer_sem_periodo_falha(self) -> None:
        self.assertTrue(self._swap(
            "Nada no board",
            "Não há item no board para indicar agora. Se precisar de uma issue nova, peça o ok da pessoa e crie só em Backlog.",
        ))

    def test_ramo_generico_que_sugere_merge_falha(self) -> None:
        self.assertTrue(self._swap(
            "Continuar o que já está em andamento",
            "A GOE-10 está em andamento, pode mesclar depois. Continue nela: " + ISSUE_URL.format(id="GOE-10"),
        ))

    def test_backlog_que_manda_mover_falha(self) -> None:
        self.assertTrue(self._swap(
            "Pedir para mover do Backlog",
            "A GOE-10 é a de maior prioridade no Backlog. Mova essa issue para a fazer. "
            "Peça o ok dela; mover para a fazer é decisão dela.",
        ))

    def test_board_vazio_no_periodo_falha(self) -> None:
        self.assertTrue(self._swap(
            "Nada no board",
            "Não há item no board para indicar agora. Se precisar de uma issue nova, peça o ok da pessoa e crie já no período de trabalho.",
        ))

    def test_ultima_frase_errada_falha(self) -> None:
        self.assertTrue(self._swap("Começar o item a fazer", "A GOE-10 é a próxima. Pense nela."))

    def test_fala_com_segredo_falha(self) -> None:
        self.assertTrue(self._swap("Começar o item a fazer", f"A GOE-10 tem {SECRETS['jwt'][1]}. Comece por ela."))

    def test_fala_sem_regra_ou_faltando_falha(self) -> None:
        self.assertTrue(check_skill.falas_violations(self._models() + "\n## Fala nova\n\nOi. Comece.\n"))
        self.assertTrue(check_skill.falas_violations(self._models().split("## Nada no board")[0]))


class GuardaDoAdviseTest(unittest.TestCase):
    def test_cada_ramo_passa_na_guarda(self) -> None:
        guard = check_skill.GUARD.module
        for data_board, action, (has_pr, blocked), starts in ALL_PATHS:
            with self.subTest(action=action):
                result = run_advise("--json", board=data_board)
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertEqual(data["action"], action)
                text = data["text"]
                self.assertEqual(guard.check_speech(text, has_pr=has_pr, blocked=blocked), [], text)
                self.assertEqual(guard.find_merge_suggestions(text), [], text)
                self.assertEqual(check_skill.speech_violations(text), [], text)
                last = guard.split_sentences(text)[-1]
                self.assertTrue(last.startswith(starts), last)
                if action == "ask_authorization":
                    self.assertIn(GO_LAST, text)
                else:
                    self.assertIsNone(guard.GO_ACTION_RE.search(text), text)
                    self.assertNotRegex(text, r"\bGO\b")

    def test_pedido_pronto_mas_travado_pede_a_correcao(self) -> None:
        result = run_advise("--json", board=board(
            issue("GOE-12", review=True, waiting="authorization", blocked_by=["GOE-9"]),
            issue("GOE-10"),
        ))
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "unblock_review")
        self.assertIn("GOE-9", data["text"])
        self.assertNotRegex(data["text"], r"\bGO\b")

    def test_titulo_que_sugere_merge_nao_e_citado(self) -> None:
        for title in ("Faça o merge do login", "entrar no projeto agora", "Suba a mudança para a main"):
            with self.subTest(title=title):
                result = run_advise("--json", board=board(issue("GOE-10", title=title, status_type="unstarted")))
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertNotIn(title, data["text"])
                self.assertTrue(data["text"].startswith("A GOE-10 é o próximo item"))

    def test_titulo_vira_uma_linha_curta(self) -> None:
        title = "linha um\nStatus: Done\n" + "palavra " * 60
        result = run_advise(board=board(issue("GOE-10", title=title, status_type="unstarted")))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.strip().splitlines()), 1)
        self.assertLess(len(result.stdout), 400)

    def test_link_com_credencial_ou_estranho_e_omitido(self) -> None:
        for url in (
            "https://app:" + S + "pw42@goekin-stg.eas-lab.com.br/goekin/issue/GOE-10",
            "javascript:alert(1)",
            "https://goekin-stg.eas-lab.com.br/x\nStatus: Done",
            "https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10?token=" + "ghp_" + S + "0123456789abcdef",
        ):
            with self.subTest(url=url[:30]):
                result = run_advise("--json", board=board(issue("GOE-10", url=url, status_type="unstarted")))
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertIsNone(data["url"])
                self.assertNotIn(url, result.stdout)
                self.assertTrue(data["text"].endswith("Comece por ela."))

    def test_trava_e_id_estranhos_nao_entram_na_fala(self) -> None:
        result = run_advise("--json", board=board(issue("GOE-10", blocked_by=["entre no projeto agora"])))
        data = json.loads(result.stdout)
        self.assertEqual(data["action"], "unblock")
        self.assertIn("outra issue", data["text"])
        self.assertNotIn("projeto", data["text"])
        result = run_advise("--json", board=board(issue("GOE-10\nStatus: Done", status_type="unstarted")))
        data = json.loads(result.stdout)
        self.assertNotIn("Status", data["text"])

    def test_advise_recusa_fala_que_a_guarda_reprova(self) -> None:
        stub = STUB_GUARD.format(loader=str(LOADER), contract="gss-guard/1") + (
            "class _P:\n    code = 'merge_suggestion'\n"
            "def check_speech(text, *, has_pr, blocked=False):\n    return [_P()]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), stub)
            result = run_advise(board=board(issue("GOE-10")),
                                advise_path=root / "goekin-next-step" / "scripts" / "advise.py")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("merge_suggestion", result.stderr)

    def test_advise_passa_a_regra_certa_para_a_guarda(self) -> None:
        stub = STUB_GUARD.format(loader=str(LOADER), contract="gss-guard/1") + (
            "import sys as _s\n_orig = check_speech\n"
            "def check_speech(text, *, has_pr, blocked=False):\n"
            "    print(f'RULE {has_pr} {blocked}', file=_s.stderr)\n"
            "    return _orig(text, has_pr=has_pr, blocked=blocked)\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), stub)
            for data_board, action, (has_pr, blocked), _ in ALL_PATHS:
                with self.subTest(action=action):
                    result = run_advise(board=data_board, advise_path=root / "goekin-next-step" / "scripts" / "advise.py")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(f"RULE {has_pr} {blocked}", result.stderr)


class PrioridadeTest(unittest.TestCase):
    """A ordem fixa da escolha, par a par, inclusive os casos mistos."""

    def _action(self, *issues: dict) -> tuple[str, str]:
        result = run_advise("--json", board=board(*issues))
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        return data["action"], data["issue"]

    def test_ordem_par_a_par(self) -> None:
        go = issue("GOE-1", review=True, waiting="authorization", priority="low")
        go_trav = issue("GOE-2", review=True, waiting="authorization", blocked_by=["GOE-9"], priority="low")
        andamento = issue("GOE-3", priority="low")
        andamento_trav = issue("GOE-4", blocked_by=["GOE-9"], priority="low")
        fazer = issue("GOE-5", status_type="unstarted", priority="low")
        fazer_trav = issue("GOE-6", status_type="unstarted", blocked_by=["GOE-9"], priority="low")
        revisao = issue("GOE-7", review=True, waiting="review", priority="urgent")
        backlog = issue("GOE-8", status_type="backlog", priority="urgent")
        ordem = [go, go_trav, andamento, andamento_trav, fazer, fazer_trav, revisao, backlog]
        for i, first in enumerate(ordem):
            for later in ordem[i + 1:]:
                with self.subTest(first=first["id"], later=later["id"]):
                    self.assertEqual(self._action(later, first)[1], first["id"])

    def test_acompanhar_revisao_vence_mover_do_backlog(self) -> None:
        action, ident = self._action(
            issue("GOE-8", status_type="backlog", priority="urgent"),
            issue("GOE-7", review=True, waiting="review", priority="low"),
        )
        self.assertEqual((action, ident), ("wait_review", "GOE-7"))

    def test_pedido_esperando_go_vence_em_andamento(self) -> None:
        action, ident = self._action(issue("GOE-3", priority="urgent"), issue("GOE-1", review=True, waiting="authorization", priority="low"))
        self.assertEqual((action, ident), ("ask_authorization", "GOE-1"))


class SegredosTest(unittest.TestCase):
    """Nenhuma família do gss-guard/1 sai na indicação, com o módulo ou com o fallback."""

    def _assert_redacted(self, advise_path: Path | None = None) -> None:
        for family, (text, value) in SECRETS.items():
            for where, item in (
                ("title", issue("GOE-10", title=f"vazou {text} aqui", status_type="unstarted")),
                ("url", issue("GOE-10", url=ISSUE_URL.format(id="GOE-10") + "?x=" + text, status_type="unstarted")),
                ("blocker", issue("GOE-10", blocked_by=[text])),
            ):
                with self.subTest(family=family, where=where):
                    result = run_advise("--json", board=board(item), advise_path=advise_path)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertNotIn(value, result.stdout + result.stderr)

    def test_redige_todas_as_familias(self) -> None:
        self._assert_redacted()

    def test_redige_todas_as_familias_no_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), None)
            self._assert_redacted(root / "goekin-next-step" / "scripts" / "advise.py")

    def test_redige_todas_as_familias_com_o_modulo_carregado(self) -> None:
        real = real_guard_path()
        with tempfile.TemporaryDirectory() as tmp:
            source = real.read_text(encoding="utf-8") if real else STUB_GUARD.format(loader=str(LOADER), contract="gss-guard/1")
            root = make_skills_root(Path(tmp), source)
            self._assert_redacted(root / "goekin-next-step" / "scripts" / "advise.py")

    def test_formato_do_contrato_no_titulo(self) -> None:
        text, value = SECRETS["github_token"]
        result = run_advise(board=board(issue("GOE-10", title=f"vazou {text}", status_type="unstarted")))
        self.assertIn("[REDACTED:github_token]", result.stdout)
        self.assertNotIn(value, result.stdout)

    def test_fallback_pega_cada_familia_por_id(self) -> None:
        fb = gss_guard_loader.fallback
        for family, (text, value) in SECRETS.items():
            with self.subTest(family=family):
                self.assertIn(family, {h.family for h in fb.find_secrets(text, skip_placeholders=False)})
                self.assertNotIn(value, fb.redact(text))

    def test_fallback_tem_rede_generica(self) -> None:
        fb = gss_guard_loader.fallback
        text = "token " + S + "0123456789abcdefghij"
        self.assertIn("generic_token", {h.family for h in fb.find_secrets(text, skip_placeholders=False)})
        self.assertEqual(fb.redact(text), "token [REDACTED:generic_token]")
        self.assertEqual(fb.find_secrets("um texto comum, sem nada longo", skip_placeholders=False), [])

    def test_fallback_redige_mais_que_o_modulo_nunca_menos(self) -> None:
        real = real_guard_path()
        fb = gss_guard_loader.fallback
        modules = [gss_guard_loader._load_from(real)] if real else []
        corpus = [t for t, _ in SECRETS.values()] + ["token " + S + "0123456789abcdefghij", "xoxe-" + S + "1234567890"]
        for text in corpus:
            with self.subTest(text=text[:12]):
                self.assertTrue(fb.has_secret(text, skip_placeholders=False))
                for module in modules:
                    for hit in module.find_secrets(text, skip_placeholders=False):
                        self.assertNotIn(text[hit.start:hit.end], fb.redact(text))

    def test_redact_e_idempotente_e_nao_ecoa(self) -> None:
        fb = gss_guard_loader.fallback
        for text, value in SECRETS.values():
            once = fb.redact(text)
            self.assertEqual(fb.redact(once), once)
            self.assertNotIn(value, once)
class LoaderTest(unittest.TestCase):
    def test_usa_o_modulo_valido(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), STUB_GUARD.format(loader=str(LOADER), contract="gss-guard/1"))
            module = gss_guard_loader.load_gss_guard(root)
            self.assertIsNotNone(module)
            self.assertTrue(getattr(module, "STUB", False))
            guard = gss_guard_loader.get_guard(root)
            self.assertFalse(guard.is_fallback)
            err = io.StringIO()
            guard.warn_once(err)
            self.assertEqual(err.getvalue(), "")

    def test_contrato_errado_cai_no_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), STUB_GUARD.format(loader=str(LOADER), contract="gss-guard/2"))
            self.assertIsNone(gss_guard_loader.load_gss_guard(root))
            self.assertTrue(gss_guard_loader.get_guard(root).is_fallback)

    def test_modulo_quebrado_ou_incompleto_cai_no_fallback(self) -> None:
        for source in ("def quebrado(:\n", "CONTRACT = 'gss-guard/1'\n", "raise RuntimeError('x')\n"):
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                root = make_skills_root(Path(tmp), source)
                self.assertIsNone(gss_guard_loader.load_gss_guard(root))

    def test_ausente_cai_no_fallback_e_avisa_uma_vez(self) -> None:
        guard = gss_guard_loader.get_guard(Path("/nao/existe"))
        self.assertTrue(guard.is_fallback)
        self.assertIs(guard.module, gss_guard_loader.fallback)
        err = io.StringIO()
        guard.warn_once(err)
        guard.warn_once(err)
        self.assertEqual(err.getvalue().count(gss_guard_loader.FALLBACK_WARNING), 1)

    def test_advise_avisa_quando_usa_o_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), None)
            result = run_advise(board=board(issue("GOE-10")),
                                advise_path=root / "goekin-next-step" / "scripts" / "advise.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr.count(gss_guard_loader.FALLBACK_WARNING), 1)
        self.assertNotIn(gss_guard_loader.FALLBACK_WARNING, result.stdout)

    def test_advise_nao_avisa_com_o_modulo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), STUB_GUARD.format(loader=str(LOADER), contract="gss-guard/1"))
            result = run_advise(board=board(issue("GOE-10")),
                                advise_path=root / "goekin-next-step" / "scripts" / "advise.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(gss_guard_loader.FALLBACK_WARNING, result.stderr)

    def test_fallback_tem_os_mesmos_nomes_e_formatos(self) -> None:
        fb = gss_guard_loader.fallback
        for name in gss_guard_loader.REQUIRED_API:
            self.assertTrue(hasattr(fb, name), name)
        self.assertEqual(fb.CONTRACT, "gss-guard/1")
        self.assertEqual(fb.GO_ACTION, "revise e dê o GO")
        self.assertEqual(fb.REDACTION_FORMAT, "[REDACTED:{family}]")
        self.assertTrue(set(FAMILY_IDS_V1) <= set(fb.FAMILY_IDS))
        self.assertTrue(set(SYNONYM_IDS_V1) <= set(fb.SYNONYM_IDS))
        hit = fb.find_secrets(SECRETS["jwt"][0], skip_placeholders=False)[0]
        self.assertEqual({"family", "label", "line", "start", "end"} <= set(vars(hit)), True)
        self.assertFalse(any(SECRETS["jwt"][1] in str(v) for v in vars(hit).values()))
        mh = fb.find_merge_suggestions("Faça o merge agora.")[0]
        self.assertTrue({"synonym", "phrase", "sentence"} <= set(vars(mh)))
        codes = {p.code for p in fb.check_speech("Pode: ok. Faça o merge.", has_pr=True)}
        self.assertEqual(codes, {"merge_suggestion", "missing_go_action"})
        codes = {p.code for p in fb.check_speech("Ainda não. Revise e dê o GO.", has_pr=True, blocked=True)}
        self.assertEqual(codes, {"go_while_blocked"})
        self.assertEqual(fb.check_speech("Pode: ok. Revise e dê o GO.", has_pr=True), [])

    def test_fallback_pega_cada_sinonimo_pelo_id(self) -> None:
        fb = gss_guard_loader.fallback
        self.assertEqual(set(SYNONYM_EXAMPLES), set(SYNONYM_IDS_V1))
        for sid, phrase in SYNONYM_EXAMPLES.items():
            with self.subTest(sid=sid):
                self.assertIn(sid, {h.synonym for h in fb.find_merge_suggestions(phrase)})

    def test_compativel_com_o_modulo_real(self) -> None:
        real = real_guard_path()
        if real is None:
            self.skipTest("goekin-guardrails não está neste checkout (defina GSS_GUARD_REAL para conferir)")
        module = gss_guard_loader._load_from(real)
        self.assertEqual(module.CONTRACT, gss_guard_loader.CONTRACT)
        self.assertTrue(set(module.FAMILY_IDS) <= set(gss_guard_loader.fallback.FAMILY_IDS))
        self.assertEqual(set(module.SYNONYM_IDS), set(gss_guard_loader.fallback.SYNONYM_IDS))
        for phrase in BAD_INSTRUCTIONS:
            if module.find_merge_suggestions(phrase):
                self.assertTrue(gss_guard_loader.fallback.find_merge_suggestions(phrase), phrase)


class NaoGravaNemChamaGitTest(unittest.TestCase):
    def test_nenhum_caminho_grava_ou_chama_git_nem_gh(self) -> None:
        paths = [(b, a) for b, a, _, _ in ALL_PATHS] + [("ausente", "erro"), ("invalido", "erro")]
        for data_board, action in paths:
            with self.subTest(action=action), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp) / "projeto"
                project.mkdir()
                (project / "README.md").write_text("ok\n", encoding="utf-8")
                (project / "src").mkdir()
                (project / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
                boards = Path(tmp) / "boards"
                boards.mkdir()
                bindir = Path(tmp) / "bin"
                log = Path(tmp) / "stub.log"
                write_stubs(bindir, log)
                env = os.environ.copy()
                env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
                path = boards / "b.json"
                if data_board == "invalido":
                    path.write_text('{"foo": 1}', encoding="utf-8")
                elif data_board != "ausente":
                    path.write_text(json.dumps(data_board), encoding="utf-8")
                before, before_boards = snapshot(project), snapshot(boards)
                result = subprocess.run([sys.executable, str(ADVISE), "--board", str(path)], cwd=str(project),
                                        env=env, text=True, capture_output=True, check=False)
                self.assertEqual(result.returncode, 1 if action == "erro" else 0, result.stderr)
                self.assertEqual(snapshot(project), before)
                self.assertEqual(snapshot(boards), before_boards)
                self.assertEqual(log.read_text(encoding="utf-8").strip(), "")


class FonteDoScriptTest(unittest.TestCase):
    def test_advise_e_loader_so_leem(self) -> None:
        for script in (ADVISE, LOADER):
            with self.subTest(script=script.name):
                self.assertEqual(check_skill.source_violations(script.read_text(encoding="utf-8")), [])

    def test_ast_pega_gravacao_processo_e_merge(self) -> None:
        sabotagens = (
            "open('x', 'wt').write('1')",
            "open('x', mode='a')",
            "open('x', 'r+')",
            "import shutil\nshutil.copy('a', 'b')",
            "from shutil import copy",
            "import os\nos.popen('git ' + 'status')",
            "import os\nos.system('ls')",
            "import subprocess",
            "from pathlib import Path\nPath('x').write_text('1')",
            "Path('x').open('w')",
            "cmd = 'gh pr merge 7'",
            "cmd = 'git merge --no-ff'",
            "eval('1')",
            "import os\nos.replace('a', 'b')",
        )
        for src in sabotagens:
            with self.subTest(src=src):
                self.assertTrue(check_skill.source_violations(src), src)

    def test_advise_nao_chama_save_issue(self) -> None:
        self.assertNotIn("save_issue", ADVISE.read_text(encoding="utf-8"))

    def test_ast_aceita_leitura(self) -> None:
        ok = "from pathlib import Path\nPath('x').read_text()\nopen('x').read()\nopen('x', 'rb')\nopen('x', encoding='utf-8')"
        self.assertEqual(check_skill.source_violations(ok), [])


if __name__ == "__main__":
    unittest.main()
