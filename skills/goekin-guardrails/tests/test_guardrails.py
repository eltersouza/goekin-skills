#!/usr/bin/env python3
"""Testes da checagem goekin-guardrails, sobre repositórios temporários reais."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_pr  # noqa: E402
from corpus import POSITIVE  # noqa: E402

# Todos os repositórios temporários ficam aqui e somem no fim do módulo (nada vaza em /tmp).
_SCRATCH = tempfile.TemporaryDirectory(prefix="gss-guard-")


def tearDownModule() -> None:
    _SCRATCH.cleanup()


FAKE_GITHUB_TOKEN = "ghp_" + "TESTSECRETVALUE" + "0" * 16
# Valores sintéticos (GOE-443). Os testes conferem que o relatório não os ecoa.
SYNTHETIC_SK_TEST = "sk_test_" + "SYNTHETICVALUE" + "00000"
SYNTHETIC_GK = "gk_" + "SYNTHETICVALUE" + "0000000000"
SYNTHETIC_WHSEC = "whsec_" + "SYNTHETICVALUE" + "00000"
SYNTHETIC_SB = "sb_secret_" + "SYNTHETICVALUE" + "000"
SYNTHETIC_PASSWORD = "supersecretpassword123"

ALLOWED_GIT_SUBCOMMANDS = frozenset({"diff", "rev-parse", "merge-base"})


def _tree(repo: Path) -> dict[str, bytes | None]:
    """Arquivos (conteúdo) e pastas (None): pega também pasta criada vazia."""
    return {
        str(path.relative_to(repo)): (path.read_bytes() if path.is_file() else None)
        for path in repo.rglob("*")
        if ".git" not in path.relative_to(repo).parts
    }


def _head(repo: Path) -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def init_repo() -> Path:
    repo = Path(tempfile.mkdtemp(prefix="repo-", dir=_SCRATCH.name))
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Guard Test")
    _git(repo, "config", "user.email", "guard@example.com")
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "base")
    return repo


def commit_all(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)


def run_cli(repo: Path, *extra: str) -> tuple[int, str, str]:
    from contextlib import redirect_stderr, redirect_stdout
    from io import StringIO

    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = check_pr.main(["--repo-dir", str(repo), "--base", "main", *extra])
    return code, stdout.getvalue(), stderr.getvalue()


def run_cli_base(repo: Path, base: str) -> tuple[int, str, str]:
    from contextlib import redirect_stderr, redirect_stdout
    from io import StringIO

    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = check_pr.main(["--repo-dir", str(repo), "--base", base])
    return code, stdout.getvalue(), stderr.getvalue()


class GuardrailsTests(unittest.TestCase):
    def test_clean_docs_only_change_passes(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "NOTES.md").write_text("notas\n", encoding="utf-8")
        commit_all(repo, "docs")
        code, out, err = run_cli(repo)
        self.assertEqual(code, 0, err)
        self.assertIn("não encontrou os riscos", out)
        self.assertNotIn("Pode autorizar a entrada", out)
        self.assertEqual(
            out.strip().splitlines()[-1],
            "Espere o que está pendente acontecer e repita a verificação depois.",
        )
        self.assertIn("Ainda não existe a proposta de mudança", out)
        self.assertNotIn("Bloqueios:", out)
        self.assertEqual(check_pr.gss_guard.check_speech(out, has_pr=False), [])

    def test_clean_change_with_pr_always_closes_with_review_and_go(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "NOTES.md").write_text("notas\n", encoding="utf-8")
        commit_all(repo, "docs")
        code, out, err = run_cli(repo, "--has-pr")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.strip().splitlines()[-1], "Revise e dê o GO, se estiver de acordo.")
        self.assertEqual(check_pr.gss_guard.check_speech(out, has_pr=True), [])
        code, out, err = run_cli(repo, "--has-pr", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["next_action"], "Revise e dê o GO, se estiver de acordo.")
        self.assertEqual(json.loads(out)["next_action_id"], "review_and_go")

    def test_blocked_with_pr_does_not_suggest_merge_and_asks_the_fix(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("def greet():\n    return 'oi'\n", encoding="utf-8")
        commit_all(repo, "code only")
        code, out, err = run_cli(repo, "--has-pr")
        self.assertEqual(code, 2, out + err)
        self.assertEqual(check_pr.gss_guard.find_merge_suggestions(out), [])
        self.assertEqual(out.strip().splitlines()[-1], "Peça para corrigir o que foi apontado e repetir a verificação.")
        self.assertIn("Como resolver: Peça para incluir pelo menos um teste", out)
        self.assertNotIn("dê o GO", out)
        self.assertEqual(check_pr.gss_guard.check_speech(out, has_pr=True, blocked=True), [])

    def test_script_refuses_free_text_or_a_wrong_action(self) -> None:
        """A ação final só sai da lista fechada: texto livre ou ação fora do estado não é impresso."""
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "NOTES.md").write_text("notas\n", encoding="utf-8")
        commit_all(repo, "docs")
        real = check_pr.closing_action
        A = check_pr.gss_guard.FinalAction
        for bad in ("Pode autorizar a entrada desta mudança no projeto.", "Pode mesclar quando quiser.", "Tudo certo por aqui.", A.WAIT, A.FIX):
            with self.subTest(bad=bad):
                check_pr.closing_action = lambda report, has_pr, _bad=bad: _bad  # type: ignore[assignment]
                try:
                    if isinstance(bad, str) and not isinstance(bad, A):
                        with self.assertRaises(TypeError):
                            run_cli(repo, "--has-pr")
                        continue
                    code, out, err = run_cli(repo, "--has-pr")
                finally:
                    check_pr.closing_action = real  # type: ignore[assignment]
                self.assertEqual(code, 1, out + err)
                self.assertEqual(out, "")
                self.assertIn("quebrou a guarda", err)

    def test_script_refuses_body_that_suggests_merge(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "NOTES.md").write_text("notas\n", encoding="utf-8")
        commit_all(repo, "docs")
        real = check_pr.report_body
        for bad in ("Pode mesclar quando quiser.", "Com tudo no lugar entre no projeto agora.", "Revise e dê o GO já."):
            with self.subTest(bad=bad):
                check_pr.report_body = lambda report, has_pr, _bad=bad: [_bad]  # type: ignore[assignment]
                try:
                    code, out, err = run_cli(repo, "--has-pr")
                finally:
                    check_pr.report_body = real  # type: ignore[assignment]
                self.assertEqual(code, 1, out + err)
                self.assertEqual(out, "")
                self.assertIn("quebrou a guarda", err)

    def test_script_checks_the_final_speech_before_printing(self) -> None:
        """Segunda trava: mesmo que a montagem falhe, o main confere a fala pronta."""
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "NOTES.md").write_text("notas\n", encoding="utf-8")
        commit_all(repo, "docs")
        real = check_pr.format_report
        for bad in ("Pode mesclar quando quiser.\n", "Tudo certo.\n", "Resumo.\nEspere o que está pendente acontecer e repita a verificação depois.\n"):
            with self.subTest(bad=bad):
                check_pr.format_report = lambda report, has_pr=False, _bad=bad: _bad  # type: ignore[assignment]
                try:
                    code, out, err = run_cli(repo, "--has-pr")
                finally:
                    check_pr.format_report = real  # type: ignore[assignment]
                self.assertEqual(code, 1, out + err)
                self.assertEqual(out, "")

    def test_file_named_merge_is_data_not_speech(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "merge_notes.md").write_text("token = '" + FAKE_GITHUB_TOKEN + "'\n", encoding="utf-8")
        commit_all(repo, "nome com merge")
        code, out, err = run_cli(repo, "--has-pr")
        self.assertEqual(code, 2, out + err)
        self.assertIn("`merge_notes.md:1`", out)
        self.assertEqual(out.strip().splitlines()[-1], "Peça para trocar a chave exposta e repetir a verificação.")

    def test_secret_on_a_later_line_and_in_a_test_folder_blocks(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "tests").mkdir()
        (repo / "tests" / "test_app.py").write_text(
            "def test_ok():\n    assert True\n\nTOKEN = '" + FAKE_GITHUB_TOKEN + "'\n", encoding="utf-8"
        )
        (repo / "docs.md").write_text("linha 1\nlinha 2\nlinha 3\nsenha=" + SYNTHETIC_PASSWORD + "\n", encoding="utf-8")
        commit_all(repo, "segredo em linhas depois da primeira")
        code, out, err = run_cli(repo, "--json")
        self.assertEqual(code, 2, out + err)
        found = {(f["path"], f["line"], f["family"]) for f in json.loads(out)["findings"] if f["check"] == "secrets"}
        self.assertEqual(found, {("tests/test_app.py", 4, "github_token"), ("docs.md", 4, "password_assignment")})
        self.assertNotIn(FAKE_GITHUB_TOKEN, out + err)

    def test_line_with_todo_or_dollar_still_blocks(self) -> None:
        for suffix in ("  # todo remover", "  # $URL", "  # example"):
            with self.subTest(marca=suffix):
                repo = init_repo()
                _git(repo, "checkout", "-b", "feat")
                (repo / "conf.md").write_text("TOKEN = '" + FAKE_GITHUB_TOKEN + "'" + suffix + "\n", encoding="utf-8")
                commit_all(repo, "linha com marca")
                code, out, err = run_cli(repo)
                self.assertEqual(code, 2, out + err)
                self.assertIn("cara de exemplo", out)
                self.assertNotIn(FAKE_GITHUB_TOKEN, out + err)

    def test_every_family_blocks_through_the_script_without_echo(self) -> None:
        for family, cases in POSITIVE.items():
            line, value = cases[0]
            with self.subTest(family=family):
                repo = init_repo()
                _git(repo, "checkout", "-b", "feat")
                (repo / "src").mkdir()
                (repo / "src" / "app.py").write_text(line + "\n", encoding="utf-8")
                (repo / "tests").mkdir()
                (repo / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
                commit_all(repo, family)
                code, out, err = run_cli(repo, "--json")
                self.assertEqual(code, 2, out + err)
                data = json.loads(out)
                self.assertEqual([f["family"] for f in data["findings"]], [family])
                self.assertNotIn(value, out + err)

    def test_error_messages_are_redacted(self) -> None:
        repo = init_repo()
        dsn = "postgres://app:" + "SYNTHETICpw42" + "@db:5432/app"
        code, out, err = run_cli_base(repo, dsn)
        self.assertEqual(code, 1)
        self.assertNotIn("SYNTHETICpw42", out + err)
        self.assertIn("[REDACTED:url_password]", err)

    def test_secret_in_code_blocks_and_does_not_echo_value(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text(
            f'TOKEN = "{FAKE_GITHUB_TOKEN}"\n',
            encoding="utf-8",
        )
        commit_all(repo, "add token")
        code, out, err = run_cli(repo)
        self.assertEqual(code, 2, out + err)
        self.assertIn("bloqueado", out.lower())
        self.assertIn("src/app.py", out)
        self.assertIn("tirar esse valor", out)
        combined = out + err
        self.assertNotIn(FAKE_GITHUB_TOKEN, combined)
        self.assertNotIn("TESTSECRETVALUE", combined)

    def test_placeholder_is_not_a_secret(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text(
            'TOKEN = "<seu-token-do-github>"\npassword = "${DB_PASSWORD}"\n',
            encoding="utf-8",
        )
        (repo / "tests").mkdir()
        (repo / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        commit_all(repo, "placeholder")
        code, out, err = run_cli(repo)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("parece", out)

    def test_code_without_tests_blocks(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("def greet():\n    return 'oi'\n", encoding="utf-8")
        commit_all(repo, "code only")
        code, out, err = run_cli(repo)
        self.assertEqual(code, 2, out + err)
        self.assertIn("não veio com nenhum teste", out)
        self.assertIn("incluir pelo menos um teste", out)

    def test_code_with_tests_passes_tests_check(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("def greet():\n    return 'oi'\n", encoding="utf-8")
        (repo / "tests").mkdir()
        (repo / "tests" / "test_app.py").write_text(
            "from src.app import greet\n\ndef test_greet():\n    assert greet() == 'oi'\n",
            encoding="utf-8",
        )
        commit_all(repo, "code and tests")
        code, out, err = run_cli(repo)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Passou: secrets, tests, large_change", out)

    def test_large_change_without_review_blocks(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "docs").mkdir()
        for i in range(16):
            (repo / "docs" / f"p{i}.md").write_text("x\n" * 5, encoding="utf-8")
        commit_all(repo, "many files")
        code, out, err = run_cli(repo, "--reviews", "0")
        self.assertEqual(code, 2, out + err)
        self.assertIn("grande", out)
        self.assertIn("revisão", out)

    def test_large_change_with_review_passes(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "docs").mkdir()
        for i in range(16):
            (repo / "docs" / f"p{i}.md").write_text("x\n" * 5, encoding="utf-8")
        commit_all(repo, "many files")
        code, out, err = run_cli(repo, "--reviews", "1")
        self.assertEqual(code, 0, out + err)
        self.assertIn("não encontrou os riscos", out)

    def test_config_override_raises_file_limit(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "docs").mkdir()
        for i in range(16):
            (repo / "docs" / f"p{i}.md").write_text("x\n", encoding="utf-8")
        commit_all(repo, "many files")
        config = repo / "guardrails.json"
        config.write_text(
            json.dumps({"checks": {"large_change": {"max_files": 20}}}),
            encoding="utf-8",
        )
        code, out, err = run_cli(repo, "--config", str(config))
        self.assertEqual(code, 0, out + err)

    def test_disabling_secrets_skips_and_warns(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text(
            f'TOKEN = "{FAKE_GITHUB_TOKEN}"\n',
            encoding="utf-8",
        )
        (repo / "tests").mkdir()
        (repo / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        commit_all(repo, "secret")
        config = repo / "guardrails.json"
        config.write_text(
            json.dumps({"checks": {"secrets": {"enabled": False}}}),
            encoding="utf-8",
        )
        code, out, err = run_cli(repo, "--config", str(config))
        self.assertEqual(code, 0, out + err)
        self.assertIn("Desligada: secrets", out)
        self.assertIn("desligada", out.lower())
        self.assertNotIn(FAKE_GITHUB_TOKEN, out + err)


    def test_check_pr_does_not_write_or_merge(self) -> None:
        """GOE-440 / S5: exercita o script de verdade; falha se gravar ou chamar merge."""
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "NOTES.md").write_text("notas\n", encoding="utf-8")
        commit_all(repo, "docs")
        before_tree, before_head = _tree(repo), _head(repo)
        recorded: list[list[str]] = []
        real_run = check_pr.subprocess.run

        def wrapped(cmd, *args, **kwargs):
            recorded.append([str(part) for part in cmd])
            return real_run(cmd, *args, **kwargs)

        import socket

        network: list[object] = []
        real_connect = socket.socket.connect

        def no_network(sock, address):  # type: ignore[no-untyped-def]
            network.append(address)
            raise OSError("rede proibida na checagem")

        check_pr.subprocess.run = wrapped  # type: ignore[method-assign]
        socket.socket.connect = no_network  # type: ignore[method-assign]
        try:
            code, out, err = run_cli(repo)
        finally:
            check_pr.subprocess.run = real_run  # type: ignore[method-assign]
            socket.socket.connect = real_connect  # type: ignore[method-assign]
        self.assertEqual(network, [], "a checagem não pode chamar a rede (nem uma API de merge)")
        self.assertEqual(code, 0, err)
        self.assertEqual(_tree(repo), before_tree)
        self.assertEqual(_head(repo), before_head)
        self.assertTrue(recorded, "o script precisa ter chamado o git (leitura)")
        for cmd in recorded:
            prog = Path(cmd[0]).name
            if prog == "gh" or (len(cmd) >= 3 and "pr" in cmd and "merge" in cmd):
                self.fail(f"chamada proibida: {cmd}")
            if prog != "git":
                self.fail(f"comando inesperado: {cmd}")
            sub = next((arg for arg in cmd[1:] if not arg.startswith("-")), "")
            self.assertIn(
                sub,
                ALLOWED_GIT_SUBCOMMANDS,
                f"git {sub} não é leitura ({cmd})",
            )
        # O SKILL.md continuar certo não basta: o que vale é o script.
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("nunca faz o merge", skill.lower())

    def test_large_change_boundaries(self) -> None:
        """GOE-441 / S1: no limite passa; um acima bloqueia (399/400/401 e 14/15/16)."""
        for count, should_block in ((14, False), (15, False), (16, True)):
            with self.subTest(files=count):
                repo = init_repo()
                _git(repo, "checkout", "-b", "feat")
                (repo / "docs").mkdir()
                for i in range(count):
                    (repo / "docs" / f"p{i}.md").write_text("x\n", encoding="utf-8")
                commit_all(repo, f"{count} files")
                code, out, err = run_cli(repo, "--reviews", "0")
                if should_block:
                    self.assertEqual(code, 2, out + err)
                    self.assertIn("grande", out)
                else:
                    self.assertEqual(code, 0, out + err)
                    self.assertNotIn("Bloqueios:", out)
        for count, should_block in ((399, False), (400, False), (401, True)):
            with self.subTest(lines=count):
                repo = init_repo()
                _git(repo, "checkout", "-b", "feat")
                (repo / "docs").mkdir()
                (repo / "docs" / "big.md").write_text("x\n" * count, encoding="utf-8")
                commit_all(repo, f"{count} lines")
                code, out, err = run_cli(repo, "--reviews", "0")
                if should_block:
                    self.assertEqual(code, 2, out + err)
                    self.assertIn("grande", out)
                else:
                    self.assertEqual(code, 0, out + err)
                    self.assertNotIn("Bloqueios:", out)

    def test_config_limit_override_is_respected_at_its_boundary(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "docs").mkdir()
        for i in range(3):
            (repo / "docs" / f"p{i}.md").write_text("x\n", encoding="utf-8")
        commit_all(repo, "3 files")
        config = repo / "guardrails.json"
        config.write_text(json.dumps({"checks": {"large_change": {"max_files": 3}}}), encoding="utf-8")
        code, out, err = run_cli(repo, "--config", str(config))
        self.assertEqual(code, 0, out + err)
        (repo / "docs" / "p3.md").write_text("x\n", encoding="utf-8")
        commit_all(repo, "4 files")
        code, out, err = run_cli(repo, "--config", str(config))
        self.assertEqual(code, 2, out + err)
        self.assertIn("grande", out)

    def test_missing_config_fails_and_does_not_fall_back_silently(self) -> None:
        """GOE-442 / S2: --config ausente fecha em falha; não segue com o padrão."""
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "NOTES.md").write_text("ok\n", encoding="utf-8")
        commit_all(repo, "docs")
        missing = repo / "no-such-guardrails.json"
        code, out, err = run_cli(repo, "--config", str(missing))
        self.assertEqual(code, 1, out + err)
        self.assertIn("não encontrado", (out + err).lower())
        self.assertNotIn("não encontrou os riscos", out)

    def test_invalid_config_fails_with_treated_message(self) -> None:
        """GOE-442 / S2: JSON inválido fecha em falha, com mensagem tratada."""
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "NOTES.md").write_text("ok\n", encoding="utf-8")
        commit_all(repo, "docs")
        config = repo / "guardrails.json"
        config.write_text("{ isto não é json", encoding="utf-8")
        code, out, err = run_cli(repo, "--config", str(config))
        self.assertEqual(code, 1, out + err)
        combined = out + err
        self.assertIn("inválido", combined.lower())
        self.assertNotIn("JSONDecodeError", combined)
        self.assertNotIn("Traceback", combined)
        self.assertNotIn("não encontrou os riscos", out)

    def test_default_patterns_catch_suite_secrets_without_echoing(self) -> None:
        """GOE-443 / S10: gk_, sk_test_, whsec_, sb_secret_ e senha sem aspas."""
        cases = (
            ("sk_test", f'KEY = "{SYNTHETIC_SK_TEST}"\n', SYNTHETIC_SK_TEST),
            ("gk", f'KEY = "{SYNTHETIC_GK}"\n', SYNTHETIC_GK),
            ("whsec", f'KEY = "{SYNTHETIC_WHSEC}"\n', SYNTHETIC_WHSEC),
            ("sb_secret", f'KEY = "{SYNTHETIC_SB}"\n', SYNTHETIC_SB),
            ("password_unquoted", f"password = {SYNTHETIC_PASSWORD}\n", SYNTHETIC_PASSWORD),
        )
        for label, source, secret in cases:
            with self.subTest(label=label):
                repo = init_repo()
                _git(repo, "checkout", "-b", "feat")
                (repo / "src").mkdir()
                (repo / "src" / "app.py").write_text(source, encoding="utf-8")
                (repo / "tests").mkdir()
                (repo / "tests" / "test_app.py").write_text(
                    "def test_ok():\n    assert True\n", encoding="utf-8"
                )
                commit_all(repo, label)
                code, out, err = run_cli(repo)
                self.assertEqual(code, 2, out + err)
                self.assertIn("bloqueado", out.lower())
                self.assertIn("src/app.py", out)
                combined = out + err
                self.assertNotIn(secret, combined)

    def test_skill_never_merges_and_names_explain_contract(self) -> None:
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("nunca faz o merge", text.lower() + " " + text)
        self.assertIn("Nunca", text)
        self.assertIn("merge", text.lower())
        self.assertNotRegex(text, r"gh pr merge")
        self.assertNotRegex(text, r"git merge --ff")
        self.assertIn("goekin-explain", text)
        self.assertIn("defaults.json", text)
        self.assertIn(".goekin/guardrails.json", text)
        self.assertIn("goekin-review-pr", text)
        # Não empilha as outras skills
        names = {path.name for path in SKILL_DIR.rglob("*") if path.is_file()}
        self.assertNotIn("check_examples.py", names)
        self.assertNotIn("install_gss.py", names)

    def test_falas_stay_plain_and_end_with_one_action(self) -> None:
        text = (SKILL_DIR / "references" / "falas.md").read_text(encoding="utf-8")
        chunks = [c for c in text.split("## ")[1:]]
        self.assertGreaterEqual(len(chunks), 6)
        for chunk in chunks:
            lines = chunk.splitlines()
            body = "\n".join(lines[1:]).strip()
            sentences = [s.strip() for s in __import__("re").split(r"(?<=[.!?])\s+", body) if s.strip()]
            self.assertLessEqual(len(sentences), 5, chunk)
            self.assertGreaterEqual(len(sentences), 2, chunk)
            self.assertIn(sentences[-1], set(check_pr.gss_guard.FINAL_ACTION_TEMPLATES.values()), sentences[-1])
            self.assertNotRegex(body, r"\bPR\b")
            self.assertNotRegex(body, r"\bmerge\b")
            self.assertNotRegex(body, r"\bCI\b")


FALA_ACTIONS = {
    "bloqueio-segredo": ("rotate_key", True, True),
    "bloqueio-sem-teste": ("fix", True, True),
    "bloqueio-mudanca-grande": ("fix", True, True),
    "sem-bloqueio-com-proposta": ("review_and_go", True, False),
    "sem-bloqueio-sem-proposta": ("wait", False, False),
    "varios-bloqueios": ("rotate_key", True, True),
}


class FalasContractTests(unittest.TestCase):
    def test_each_fala_ends_in_its_listed_action_and_passes_the_guard(self) -> None:
        guard = check_pr.gss_guard
        text = (SKILL_DIR / "references" / "falas.md").read_text(encoding="utf-8")
        chunks = {c.partition("\n")[0].strip(): c.partition("\n")[2].strip() for c in text.split("\n## ")[1:]}
        self.assertEqual(set(chunks), set(FALA_ACTIONS))
        for title, (action_id, has_pr, blocked) in FALA_ACTIONS.items():
            body = chunks[title]
            with self.subTest(fala=title):
                self.assertEqual(guard.final_action_of(body).value, action_id)
                self.assertEqual(guard.check_speech(body, has_pr=has_pr, blocked=blocked), [])

    def test_skill_and_readme_document_the_contract(self) -> None:
        guard = check_pr.gss_guard
        for name in ("SKILL.md", "README.md"):
            text = (SKILL_DIR / name).read_text(encoding="utf-8")
            with self.subTest(arquivo=name):
                for needle in ("gss-guard/2", "gss_guard.py", "gss_guard_loader.py", "find_secrets", "redact", "compose_speech", "não é garantia", "revise e dê o GO"):
                    self.assertIn(needle, text)
        readme = (SKILL_DIR / "README.md").read_text(encoding="utf-8")
        for fid in guard.FAMILY_IDS:
            self.assertIn(f"`{fid}`", readme)
        for sid in guard.SYNONYM_IDS:
            self.assertIn(f"`{sid}`", readme)
        for action, template in guard.FINAL_ACTION_TEMPLATES.items():
            self.assertIn(f"`{action.value}`", readme)
            self.assertIn(template, readme)
        for needle in ("[REDACTED:<id", "MIN_CONTRACT_VERSION", "REQUIRED_FAMILY_IDS", "try/except", "Mudanças da versão 1 para a 2"):
            self.assertIn(needle, readme)


if __name__ == "__main__":
    unittest.main()
