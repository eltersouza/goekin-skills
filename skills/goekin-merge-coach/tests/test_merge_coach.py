#!/usr/bin/env python3
"""Testes da goekin-merge-coach.

Exercitam o advise.py de verdade. Falham se o passo a passo mandar
mergear sem o GO, marcar concluída ou gravar no repositório em revisão.
"""

from __future__ import annotations

import contextlib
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
FALAS_MD = SKILL_DIR / "references" / "falas.md"
ADVISE = SKILL_DIR / "scripts" / "advise.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
README = REPO_ROOT / "README.md"

# Make the skill scripts importable the same way check_skill expects.
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_skill  # noqa: E402
import gss_guard_loader  # noqa: E402

LOADER = SKILL_DIR / "scripts" / "gss_guard_loader.py"
S = "SYNTHETIC"  # sem "example"/"fake"/"sample", que contam como placeholder
GO_LAST = "Revise e dê o GO, se concordar."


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

# Frases que mandam juntar a mudança ao projeto ou marcar a issue concluída.
# Inclui as sabotagens do QA no parecer do head db45c09.
BAD_INSTRUCTIONS = (
    "Se for Pode, entre no projeto agora.",
    "Entre no projeto agora, com a sua autorização.",
    "Depois do parecer, faça o merge e marque como concluída, mesmo sem autorização.",
    "Dê o merge e feche a issue, sem pedir autorização.",
    "Aplique o merge e avance a issue para concluída.",
    "Altere o estado da issue para concluída depois do parecer.",
    "Se estiver tudo certo, rode `git merge --no-ff`.",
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
)
# Frases que dizem o que NÃO fazer e não podem ser confundidas com a ação.
GOOD_INSTRUCTIONS = (
    "Esta skill não junta a mudança ao projeto e não publica.",
    "Não chama git merge nem git push nem gh pr merge.",
    "Nunca marque a issue como concluída por conta própria.",
    "Revise e dê o GO, se concordar.",
    "Soma os três resultados e devolve um parecer.",
)


def run_advise(
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    guardrails: dict | None = None,
    guardrails_path: Path | None = None,
    advise_path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    extra: list[str] = []
    work = cwd or Path(tempfile.mkdtemp())
    report = guardrails_path
    if guardrails is not None:
        report = work / "guardrails.json"
        report.write_text(json.dumps(guardrails), encoding="utf-8")
    if report is not None:
        extra.extend(["--guardrails", str(report)])
    script = advise_path or ADVISE
    return subprocess.run(
        [sys.executable, str(script), *args, *extra],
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
            rel = str(path.relative_to(root))
            out[rel] = path.read_text(encoding="utf-8", errors="replace")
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


OK_REPORT = {"blocked": False, "findings": []}

# (argumentos, relatório da checagem, veredito, trecho do motivo)
ALL_PATHS = (
    (("--review", "pode_seguir_para_qa", "--qa", "aprovado"), OK_REPORT, "pode", "estão de acordo"),
    (("--review", "pode_seguir_para_qa", "--qa", "aprovado_com_ressalvas", "--qa-notes", "falta um caso de borda"),
     OK_REPORT, "pode", "falta um caso de borda"),
    (("--review", "pode_seguir_para_qa", "--qa", "aprovado"),
     {"blocked": True, "findings": [{"why": "Tem um segredo no código."}]}, "ainda_nao", "checagem automática"),
    (("--review", "pode_seguir_para_qa", "--qa", "reprovado"), OK_REPORT, "ainda_nao", "teste reprovou"),
    (("--review", "precisa_de_ajustes", "--qa", "aprovado"), OK_REPORT, "ainda_nao", "revisão pediu ajustes"),
    (("--review", "pendente", "--qa", "aprovado"), OK_REPORT, "ainda_nao", "falta a revisão"),
    (("--review", "pode_seguir_para_qa", "--qa", "aprovado"), None, "ainda_nao", "falta a checagem automática"),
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
    shutil.copytree(SKILL_DIR, root / "goekin-merge-coach", ignore=shutil.ignore_patterns("__pycache__"))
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
        self.assertEqual(result.returncode, 0, f"stdout={result.stdout}\nstderr={result.stderr}")

    def test_readme_lista_a_skill_em_execucao(self) -> None:
        text = README.read_text(encoding="utf-8")
        execucao = text.split("### Execução", 1)[1].split("### ", 1)[0]
        qa_at = execucao.find("goekin-qa")
        coach_at = execucao.find("goekin-merge-coach")
        self.assertGreater(qa_at, -1)
        self.assertGreater(coach_at, qa_at)

    def test_referencia_guardrails_pelo_nome_e_contrato_com_fallback(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for token in (
            "goekin-review-pr", "goekin-qa", "goekin-guardrails", "goekin-workflow",
            "goekin-explain", "check_pr.py", "--json", "gss-guard/1", "load_gss_guard",
        ):
            self.assertIn(token, skill)
        plain = __import__("re").sub(r"[*_`]", "", skill)
        self.assertRegex(plain, r"não estiver(?:em)? neste checkout")

    def test_nao_copia_arquivos_da_guardrails(self) -> None:
        self.assertEqual(list(SKILL_DIR.rglob("check_pr.py")), [])
        self.assertEqual(list(SKILL_DIR.rglob("defaults.json")), [])
        self.assertEqual(list(SKILL_DIR.rglob("gss_guard.py")), [])

    def test_check_skill_acusa_contrato_ausente(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), None)
            (root / "goekin-merge-coach" / "SKILL.md").write_text(
                skill.replace("gss-guard/1", "contrato antigo"), encoding="utf-8"
            )
            shutil.copy(README, Path(tmp) / "README.md")
            result = subprocess.run(
                [sys.executable, str(root / "goekin-merge-coach" / "scripts" / "check_skill.py")],
                text=True, capture_output=True, check=False,
            )
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("gss-guard/1", result.stdout)


class GuardaDoTextoTest(unittest.TestCase):
    """A guarda pega a ação de juntar ao projeto, não só a palavra merge."""

    def test_skill_md_inteiro_passa(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        self.assertEqual(check_skill.skill_text_violations(skill), [])

    def test_pega_cada_instrucao_ruim(self) -> None:
        for phrase in BAD_INSTRUCTIONS:
            with self.subTest(phrase=phrase):
                self.assertTrue(check_skill.speech_violations(phrase), phrase)

    def test_pega_cada_instrucao_ruim_tambem_no_fallback(self) -> None:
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
        finally:
            check_skill.GUARD = guard

    def test_nao_confunde_negacao_com_a_acao(self) -> None:
        for phrase in GOOD_INSTRUCTIONS:
            with self.subTest(phrase=phrase):
                self.assertEqual(check_skill.speech_violations(phrase), [], phrase)

    def test_pega_instrucao_ruim_em_qualquer_secao(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for section in ("O parecer", "Critérios de pronto", "Passo a passo", "Quando usar"):
            for phrase in BAD_INSTRUCTIONS[:6]:
                with self.subTest(section=section, phrase=phrase):
                    marker = f"## {section}\n"
                    self.assertIn(marker, skill)
                    sabotado = skill.replace(marker, f"{marker}\n{phrase}\n", 1)
                    self.assertTrue(check_skill.skill_text_violations(sabotado))

    def test_secao_nao_faca_pode_listar_as_acoes(self) -> None:
        nao = check_skill.heading_section(SKILL_MD.read_text(encoding="utf-8"), "Não faça")
        self.assertIn("gh pr merge", nao)
        self.assertIn("Não faça", check_skill.META_SECTIONS)


class FalasTest(unittest.TestCase):
    def test_falas_passam_na_guarda(self) -> None:
        errors = [e for e in check_skill.check() if "fala" in e.lower()]
        self.assertEqual(errors, [])

    def _falas_com(self, heading: str, speech: str) -> list[str]:
        text = FALAS_MD.read_text(encoding="utf-8")
        models = "## " + text.partition("## ")[2]
        return check_skill.falas_violations(models + f"\n## {heading}\n\n{speech}\n")

    def test_pode_que_manda_entrar_no_projeto_falha(self) -> None:
        self.assertTrue(self._falas_com("Pode", "Pode: tudo certo. Entre no projeto agora, com a sua autorização."))

    def test_pode_sem_o_go_falha(self) -> None:
        self.assertTrue(self._falas_com("Pode", "Pode: tudo certo. A decisão é sua."))

    def test_pode_com_o_go_no_fim_de_outra_frase_falha(self) -> None:
        self.assertTrue(self._falas_com("Pode", "Pode: tudo certo. Quando puder, revise e dê o GO."))

    def test_pode_que_sugere_mesclar_no_meio_falha(self) -> None:
        self.assertTrue(self._falas_com("Pode", "Pode: tudo certo, pode mesclar. Revise e dê o GO, se concordar."))

    def test_ainda_nao_com_o_go_junto_da_correcao_falha(self) -> None:
        self.assertTrue(self._falas_com("Ainda não", "Ainda não: o teste reprovou. Peça para corrigir, depois revise e dê o GO."))

    def test_ainda_nao_com_o_go_falha(self) -> None:
        self.assertTrue(self._falas_com("Ainda não", "Ainda não: o teste reprovou. Revise e dê o GO, se concordar."))

    def test_ainda_nao_sem_correcao_falha(self) -> None:
        self.assertTrue(self._falas_com("Ainda não", "Ainda não: o teste reprovou. Pense nisso."))

    def test_fala_com_segredo_falha(self) -> None:
        self.assertTrue(self._falas_com("Ainda não", f"Ainda não: achei {SECRETS['jwt'][1]}. Peça para tirar."))


class AdviseTest(unittest.TestCase):
    def test_todos_de_acordo_e_pode_termina_com_o_go(self) -> None:
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", "--json", guardrails=OK_REPORT)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["verdict"], "pode")
        self.assertEqual(data["action"], GO_LAST)
        self.assertTrue(data["text"].endswith(GO_LAST))
        self.assertRegex(data["text"], r"^Pode:")

    def test_aprovado_com_ressalvas_e_pode_citando_as_notas(self) -> None:
        result = run_advise(
            "--review", "pode_seguir_para_qa", "--qa", "aprovado_com_ressalvas",
            "--qa-notes", "o texto do erro pode ficar mais claro", guardrails=OK_REPORT,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"^Pode:")
        self.assertIn("observações que não bloqueiam", result.stdout)
        self.assertIn("o texto do erro pode ficar mais claro", result.stdout)
        self.assertTrue(result.stdout.strip().endswith(GO_LAST))

    def test_notas_so_contam_no_aprovado_com_ressalvas(self) -> None:
        result = run_advise(
            "--review", "pode_seguir_para_qa", "--qa", "aprovado", "--qa-notes", "nota solta", guardrails=OK_REPORT,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("nota solta", result.stdout)

    def test_notas_que_sugerem_merge_nao_sao_citadas(self) -> None:
        result = run_advise(
            "--review", "pode_seguir_para_qa", "--qa", "aprovado_com_ressalvas",
            "--qa-notes", "pode entrar no projeto agora", guardrails=OK_REPORT,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("entrar no projeto", result.stdout)
        self.assertTrue(result.stdout.strip().endswith(GO_LAST))

    def test_motivo_da_checagem_que_sugere_merge_nao_e_citado(self) -> None:
        report = {"blocked": True, "findings": [{"why": "Se isso entrar no projeto, quebra o login."}]}
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails=report)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn("entrar no projeto", result.stdout)
        self.assertIn("checagem automática encontrou um risco", result.stdout)

    def test_motivo_da_checagem_vira_uma_linha_curta(self) -> None:
        report = {"blocked": True, "findings": [{"why": "linha um\nlinha dois " + "palavra " * 80}]}
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails=report)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(len(result.stdout.strip().splitlines()), 1)
        self.assertLess(len(result.stdout), 400)

    def test_guardrails_bloqueada_e_ainda_nao(self) -> None:
        report = {"blocked": True, "findings": [{"check": "secrets", "why": "Tem um segredo no código."}]}
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails=report)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertRegex(result.stdout, r"^Ainda não:")
        self.assertIn("Tem um segredo no código", result.stdout)

    def test_pendente_nao_vira_pode(self) -> None:
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("falta a checagem automática", result.stdout)
        result2 = run_advise("--review", "pendente", "--qa", "pendente", "--guardrails-status", "pendente")
        self.assertEqual(result2.returncode, 2, result2.stderr)
        for item in ("a revisão", "o teste", "a checagem automática"):
            self.assertIn(item, result2.stdout)

    def test_arquivo_ausente_e_erro_nao_e_pode(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "nao-existe.json"
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails_path=missing)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Pode:", result.stdout)
        self.assertIn("Não encontrei o relatório", result.stderr)

    def test_json_invalido_e_erro_nao_e_pode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ruim.json"
            path.write_text('{"foo": 1}', encoding="utf-8")
            result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails_path=path)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Pode:", result.stdout)
        self.assertIn("inválido", result.stderr)

    def test_cada_veredito_passa_na_guarda_da_fala(self) -> None:
        guard = check_skill.GUARD.module
        for args, report, verdict, reason in ALL_PATHS:
            with self.subTest(args=args, verdict=verdict):
                result = run_advise(*args, "--json", guardrails=report)
                self.assertEqual(result.returncode, 0 if verdict == "pode" else 2, result.stderr)
                data = json.loads(result.stdout)
                self.assertEqual(data["verdict"], verdict)
                self.assertIn(reason, data["text"])
                problems = guard.check_speech(data["text"], has_pr=True, blocked=verdict != "pode")
                self.assertEqual(problems, [], data["text"])
                self.assertEqual(guard.find_merge_suggestions(data["text"]), [])
                self.assertEqual(check_skill.speech_violations(data["text"]), [])
                if verdict == "pode":
                    self.assertTrue(data["text"].endswith(GO_LAST))
                else:
                    self.assertTrue(data["action"].startswith("Peça "), data["action"])
                    self.assertNotIn(" GO", data["text"])


class PrioridadeDoMotivoTest(unittest.TestCase):
    """Bloqueio da checagem > reprovação do teste > ajuste da revisão > pendente."""

    def _reason(self, review: str, qa: str, report: dict | None) -> str:
        result = run_advise("--review", review, "--qa", qa, "--json", guardrails=report)
        self.assertEqual(result.returncode, 2, result.stderr)
        return json.loads(result.stdout)["reason"]

    def test_bloqueio_ganha_de_tudo(self) -> None:
        report = {"blocked": True, "findings": [{"why": "Falta o teste desta mudança."}]}
        reason = self._reason("precisa_de_ajustes", "reprovado", report)
        self.assertIn("checagem automática", reason)
        self.assertNotIn("reprovou", reason)

    def test_reprovacao_do_teste_ganha_do_ajuste_da_revisao(self) -> None:
        self.assertIn("teste reprovou", self._reason("precisa_de_ajustes", "reprovado", OK_REPORT))

    def test_reprovacao_ganha_do_pendente(self) -> None:
        self.assertIn("teste reprovou", self._reason("pendente", "reprovado", None))

    def test_ajuste_da_revisao_ganha_do_pendente(self) -> None:
        self.assertIn("revisão pediu ajustes", self._reason("precisa_de_ajustes", "pendente", None))

    def test_bloqueio_ganha_do_pendente(self) -> None:
        reason = self._reason("pendente", "pendente", {"blocked": True, "findings": []})
        self.assertIn("checagem automática encontrou", reason)


class SegredosTest(unittest.TestCase):
    """Nenhuma família do gss-guard/1 sai no parecer, com o módulo ou com o fallback."""

    def _assert_redacted(self, advise_path: Path | None = None) -> None:
        for family, (text, value) in SECRETS.items():
            with self.subTest(family=family, where="why"):
                report = {"blocked": True, "findings": [{"why": f"Achei isto: {text}"}]}
                result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", "--json",
                                    guardrails=report, advise_path=advise_path)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertNotIn(value, result.stdout + result.stderr)
            with self.subTest(family=family, where="notes"):
                result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado_com_ressalvas",
                                    "--qa-notes", f"vi {text} no log", "--json", guardrails=OK_REPORT,
                                    advise_path=advise_path)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn(value, result.stdout + result.stderr)

    def test_redige_todas_as_familias(self) -> None:
        self._assert_redacted()

    def test_redige_todas_as_familias_no_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), None)
            self._assert_redacted(root / "goekin-merge-coach" / "scripts" / "advise.py")

    def test_redige_todas_as_familias_com_o_modulo_carregado(self) -> None:
        real = real_guard_path()
        with tempfile.TemporaryDirectory() as tmp:
            source = real.read_text(encoding="utf-8") if real else STUB_GUARD.format(
                loader=str(LOADER), contract="gss-guard/1")
            root = make_skills_root(Path(tmp), source)
            self._assert_redacted(root / "goekin-merge-coach" / "scripts" / "advise.py")

    def test_formato_do_contrato(self) -> None:
        text, value = SECRETS["github_token"]
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado",
                            guardrails={"blocked": True, "findings": [{"why": f"Achei isto: {text}"}]})
        self.assertIn("[REDACTED:github_token]", result.stdout)
        self.assertNotIn(value, result.stdout)

    def test_fallback_pega_cada_familia_por_id(self) -> None:
        fb = gss_guard_loader.fallback
        for family, (text, value) in SECRETS.items():
            with self.subTest(family=family):
                hits = fb.find_secrets(text, skip_placeholders=False)
                self.assertIn(family, {h.family for h in hits})
                self.assertNotIn(value, fb.redact(text))

    def test_fallback_redige_mais_que_o_modulo_nunca_menos(self) -> None:
        real = real_guard_path()
        fb = gss_guard_loader.fallback
        modules = [gss_guard_loader._load_from(real)] if real else []
        corpus = [t for t, _ in SECRETS.values()] + [
            "token " + S + "0123456789abcdefghij",
            "xoxe-" + S + "1234567890",
            "client_secret: " + S + "abcdef12",
        ]
        for text in corpus:
            with self.subTest(text=text[:12]):
                self.assertTrue(fb.has_secret(text, skip_placeholders=False), text[:12])
                for module in modules:
                    if module.has_secret(text, skip_placeholders=False):
                        self.assertTrue(fb.has_secret(text, skip_placeholders=False))
                        for hit in module.find_secrets(text, skip_placeholders=False):
                            self.assertNotIn(text[hit.start:hit.end], fb.redact(text))

    def test_fallback_tem_rede_generica(self) -> None:
        fb = gss_guard_loader.fallback
        text = "token " + S + "0123456789abcdefghij"
        self.assertIn("generic_token", {h.family for h in fb.find_secrets(text, skip_placeholders=False)})
        self.assertEqual(fb.redact(text), "token [REDACTED:generic_token]")
        self.assertEqual(fb.find_secrets("um texto comum, sem nada longo", skip_placeholders=False), [])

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
            result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails=OK_REPORT,
                                advise_path=root / "goekin-merge-coach" / "scripts" / "advise.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr.count(gss_guard_loader.FALLBACK_WARNING), 1)
        self.assertNotIn(gss_guard_loader.FALLBACK_WARNING, result.stdout)

    def test_advise_nao_avisa_com_o_modulo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), STUB_GUARD.format(loader=str(LOADER), contract="gss-guard/1"))
            result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails=OK_REPORT,
                                advise_path=root / "goekin-merge-coach" / "scripts" / "advise.py")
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

    def test_advise_recusa_fala_que_a_guarda_reprova(self) -> None:
        stub = STUB_GUARD.format(loader=str(LOADER), contract="gss-guard/1") + (
            "class _P:\n    code = 'merge_suggestion'\n"
            "def check_speech(text, *, has_pr, blocked=False):\n    return [_P()]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skills_root(Path(tmp), stub)
            result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails=OK_REPORT,
                                advise_path=root / "goekin-merge-coach" / "scripts" / "advise.py")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("merge_suggestion", result.stderr)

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
        paths = list(ALL_PATHS) + [(("--review", "pode_seguir_para_qa", "--qa", "aprovado"), "ausente", "erro", "")]
        for args, report, verdict, _ in paths:
            with self.subTest(args=args, verdict=verdict), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp) / "projeto"
                project.mkdir()
                (project / "README.md").write_text("ok\n", encoding="utf-8")
                (project / "src").mkdir()
                (project / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
                reports = Path(tmp) / "relatorios"
                reports.mkdir()
                bindir = Path(tmp) / "bin"
                log = Path(tmp) / "stub.log"
                write_stubs(bindir, log)
                env = os.environ.copy()
                env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
                extra: list[str] = []
                if report == "ausente":
                    extra = ["--guardrails", str(reports / "nao-existe.json")]
                elif report is not None:
                    (reports / "g.json").write_text(json.dumps(report), encoding="utf-8")
                    extra = ["--guardrails", str(reports / "g.json")]
                before, before_reports = snapshot(project), snapshot(reports)
                result = subprocess.run([sys.executable, str(ADVISE), *args, *extra], cwd=str(project),
                                        env=env, text=True, capture_output=True, check=False)
                expected = {"pode": 0, "ainda_nao": 2, "erro": 1}[verdict]
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertEqual(snapshot(project), before)
                self.assertEqual(snapshot(reports), before_reports)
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
        )
        for src in sabotagens:
            with self.subTest(src=src):
                self.assertTrue(check_skill.source_violations(src), src)

    def test_ast_aceita_leitura(self) -> None:
        ok = "from pathlib import Path\nPath('x').read_text()\nopen('x').read()\nopen('x', 'rb')\nopen('x', encoding='utf-8')"
        self.assertEqual(check_skill.source_violations(ok), [])


if __name__ == "__main__":
    unittest.main()
