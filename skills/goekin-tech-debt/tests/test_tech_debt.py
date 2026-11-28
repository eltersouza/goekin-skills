#!/usr/bin/env python3
"""Testes da goekin-tech-debt: contrato, falas leigas e varredura auxiliar."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import check_skill  # noqa: E402
import scan_debt  # noqa: E402

FAKE_GITHUB_TOKEN = "ghp_" + "TESTSECRETVALUE" + "0" * 16


def make_project() -> Path:
    root = Path(tempfile.mkdtemp(prefix="gss-debt-"))
    (root / "src").mkdir()
    (root / "tests").mkdir()
    (root / "src" / "pay.py").write_text(
        "def charge():\n    # TODO: tratar tempo esgotado\n    return 1\n",
        encoding="utf-8",
    )
    (root / "src" / "legacy.py").write_text(
        "def old():\n    # DEPRECATED: usar charge()\n    return 0\n",
        encoding="utf-8",
    )
    (root / "tests" / "test_login.py").write_text(
        "import pytest\n\n@pytest.mark.skip(reason='quebra no provedor')\n"
        "def test_login():\n    assert True\n",
        encoding="utf-8",
    )
    (root / "src" / "clean.py").write_text("def ok():\n    return True\n", encoding="utf-8")
    (root / "node_modules" / "pkg").mkdir(parents=True)
    (root / "node_modules" / "pkg" / "index.js").write_text(
        "// TODO: isto não deve aparecer\n",
        encoding="utf-8",
    )
    (root / "package-lock.json").write_text('{"TODO": "não varrer lock"}\n', encoding="utf-8")
    (root / "src" / "secrets.py").write_text(
        f'# TODO: tirar o token do código\nTOKEN = "{FAKE_GITHUB_TOKEN}"\n',
        encoding="utf-8",
    )
    return root


def run_cli(project: Path) -> tuple[int, dict]:
    from contextlib import redirect_stderr, redirect_stdout
    from io import StringIO

    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = scan_debt.main(["--project-dir", str(project)])
    out = stdout.getvalue()
    data = json.loads(out) if out.strip() else {}
    return code, data


class ContractTests(unittest.TestCase):
    def test_skill_and_falas_pass_the_contract(self) -> None:
        errors = check_skill.check_all()
        self.assertEqual(errors, [], msg="\n".join(errors))

    def test_does_not_vendor_explain_or_install_files(self) -> None:
        names = {path.name for path in SKILL_DIR.rglob("*") if path.is_file()}
        self.assertNotIn("install_gss.py", names)
        self.assertNotIn("gss-block.md", names)
        self.assertNotIn("jargon.md", names)
        self.assertNotIn("examples.md", names)
        self.assertNotIn("check_examples.py", names)

    def test_mentions_fallback_if_explain_is_missing(self) -> None:
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("ainda não estiver neste checkout", text)
        self.assertIn("goekin-explain", text)
        self.assertIn("goekin-workflow", text)

    def test_creates_only_in_backlog_after_ok(self) -> None:
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Backlog", text)
        self.assertIn("sem ciclo", text)
        self.assertIn("só com o ok", text.lower())
        self.assertRegex(text.lower(), r"duplicat")


class FalaTests(unittest.TestCase):
    def test_each_fala_fits_explain_contract(self) -> None:
        falas = check_skill.parse_falas()
        self.assertGreaterEqual(len(falas), 4)
        for slug, body in falas:
            with self.subTest(slug=slug):
                self.assertEqual(check_skill.check_fala(slug, body), [])
                sentences = check_skill.split_sentences(body)
                self.assertGreaterEqual(len(sentences), 2)
                self.assertLessEqual(len(sentences), 5)

    def test_rejects_jargon_and_missing_risk(self) -> None:
        jargon = "O PR já está pronto. Pode pedir o merge."
        errors = check_skill.check_fala("ruim", jargon)
        self.assertTrue(any("jargão" in error for error in errors), errors)

        no_risk = (
            "Tem um atalho no pagamento. "
            "Adiar fica mais caro depois. "
            "Pode dizer se quer anotar."
        )
        errors = check_skill.check_fala("achado-sem-risco", no_risk)
        self.assertTrue(any("risco" in error for error in errors), errors)


class ScanTests(unittest.TestCase):
    def test_finds_later_markers_and_skipped_tests(self) -> None:
        project = make_project()
        findings = { (f["path"], f["kind"]) for f in scan_debt.scan(project) }
        self.assertIn(("src/pay.py", "later"), findings)
        self.assertIn(("src/legacy.py", "later"), findings)
        self.assertIn(("tests/test_login.py", "skipped_test"), findings)
        self.assertIn(("src/secrets.py", "later"), findings)
        self.assertNotIn(("src/clean.py", "later"), findings)

    def test_ignores_vendor_and_lockfiles(self) -> None:
        project = make_project()
        paths = { f["path"] for f in scan_debt.scan(project) }
        self.assertTrue(all(not p.startswith("node_modules/") for p in paths))
        self.assertNotIn("package-lock.json", paths)

    def test_redacts_secret_in_snippet_and_does_not_echo_value(self) -> None:
        project = make_project()
        # A linha do TODO não tem o token; colocamos os dois na mesma linha
        (project / "src" / "secrets.py").write_text(
            f'# TODO: tirar TOKEN={FAKE_GITHUB_TOKEN}\n',
            encoding="utf-8",
        )
        code, data = run_cli(project)
        self.assertEqual(code, 0)
        dumped = json.dumps(data)
        self.assertNotIn(FAKE_GITHUB_TOKEN, dumped)
        secret_hits = [f for f in data["findings"] if f["path"] == "src/secrets.py"]
        self.assertEqual(len(secret_hits), 1)
        self.assertEqual(secret_hits[0]["snippet"], "[redacted]")

    def test_skips_binary_and_oversized_files(self) -> None:
        project = make_project()
        (project / "src" / "blob.bin").write_bytes(b"\x00\xffTODO\x00")
        (project / "src" / "huge.py").write_text(
            "# TODO: arquivo grande\n" + ("x" * (scan_debt.MAX_FILE_BYTES + 10)),
            encoding="utf-8",
        )
        paths = { f["path"] for f in scan_debt.scan(project) }
        self.assertNotIn("src/blob.bin", paths)
        self.assertNotIn("src/huge.py", paths)

    def test_cli_missing_dir_fails(self) -> None:
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO

        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = scan_debt.main(["--project-dir", "/tmp/nao-existe-gss-debt-xyz"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
