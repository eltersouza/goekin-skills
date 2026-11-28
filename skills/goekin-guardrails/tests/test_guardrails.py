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
        self.assertIn("Pode autorizar a entrada", out)
        self.assertNotIn("Bloqueios:", out)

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
        self.assertGreaterEqual(len(chunks), 4)
        action_starts = ("peça ", "pode ")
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
