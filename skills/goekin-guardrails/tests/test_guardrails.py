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

import check_pr  # noqa: E402

FAKE_GITHUB_TOKEN = "ghp_" + "TESTSECRETVALUE" + "0" * 16
# Valores sintéticos (GOE-443). Os testes conferem que o relatório não os ecoa.
SYNTHETIC_SK_TEST = "sk_test_" + "SYNTHETICVALUE" + "00000"
SYNTHETIC_GK = "gk_" + "SYNTHETICVALUE" + "0000000000"
SYNTHETIC_WHSEC = "whsec_" + "SYNTHETICVALUE" + "00000"
SYNTHETIC_SB = "sb_secret_" + "SYNTHETICVALUE" + "000"
SYNTHETIC_PASSWORD = "supersecretpassword123"

ALLOWED_GIT_SUBCOMMANDS = frozenset({"diff", "rev-parse", "merge-base"})


def _tree(repo: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(repo)): path.read_bytes()
        for path in repo.rglob("*")
        if path.is_file() and ".git" not in path.parts
    }


def _head(repo: Path) -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def init_repo() -> Path:
    repo = Path(tempfile.mkdtemp(prefix="gss-guard-"))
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
    def tearDown(self) -> None:
        # TemporaryDirectory cleanup happens if we stored it
        pass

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
            "Peça para abrir a proposta de mudança e, quando ela estiver aberta, revise e dê o GO.",
        )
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

    def test_blocked_with_pr_does_not_suggest_merge_and_asks_the_fix(self) -> None:
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("def greet():\n    return 'oi'\n", encoding="utf-8")
        commit_all(repo, "code only")
        code, out, err = run_cli(repo, "--has-pr")
        self.assertEqual(code, 2, out + err)
        self.assertEqual(check_pr.gss_guard.find_merge_suggestions(out), [])
        self.assertTrue(out.strip().splitlines()[-1].startswith("Peça para incluir"))

    def test_script_refuses_to_print_speech_that_suggests_merge(self) -> None:
        """A guarda roda no script: se um ramo da fala sugerir merge ou perder o GO, nada é impresso."""
        repo = init_repo()
        _git(repo, "checkout", "-b", "feat")
        (repo / "NOTES.md").write_text("notas\n", encoding="utf-8")
        commit_all(repo, "docs")
        real = check_pr.closing_action
        for bad in ("Pode autorizar a entrada desta mudança no projeto.", "Pode mesclar quando quiser.", "Tudo certo por aqui."):
            with self.subTest(bad=bad):
                check_pr.closing_action = lambda report, has_pr, _bad=bad: _bad  # type: ignore[assignment]
                try:
                    code, out, err = run_cli(repo, "--has-pr")
                finally:
                    check_pr.closing_action = real  # type: ignore[assignment]
                self.assertEqual(code, 1, out + err)
                self.assertEqual(out, "")
                self.assertIn("guarda de merge", err)

    def test_every_family_blocks_through_the_script_without_echo(self) -> None:
        from test_gss_guard import POSITIVE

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
            'TOKEN = "ghp_exampleplaceholder000000000000"\n',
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

        check_pr.subprocess.run = wrapped  # type: ignore[method-assign]
        try:
            code, out, err = run_cli(repo)
        finally:
            check_pr.subprocess.run = real_run  # type: ignore[method-assign]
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
        action_starts = ("peça ", "revise e dê o go")
        for chunk in chunks:
            lines = chunk.splitlines()
            body = "\n".join(lines[1:]).strip()
            sentences = [s.strip() for s in __import__("re").split(r"(?<=[.!?])\s+", body) if s.strip()]
            self.assertLessEqual(len(sentences), 5, chunk)
            self.assertGreaterEqual(len(sentences), 2, chunk)
            self.assertTrue(sentences[-1].lower().startswith(action_starts), sentences[-1])
            self.assertNotRegex(body, r"\bPR\b")
            self.assertNotRegex(body, r"\bmerge\b")
            self.assertNotRegex(body, r"\bCI\b")


if __name__ == "__main__":
    unittest.main()
