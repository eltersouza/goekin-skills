#!/usr/bin/env python3
"""Testes do instalador da GSS: o seam é a CLI sobre um diretório de projeto."""

from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import install_gss  # noqa: E402


MARKER_START = install_gss.MARKER_START
MARKER_END = install_gss.MARKER_END
SECRET = "gss-test-secret-should-never-leak-9f3a"


def run_cli(project: Path, *args: str) -> tuple[int, str, str]:
    from io import StringIO
    from contextlib import redirect_stdout, redirect_stderr

    stdout = StringIO()
    stderr = StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = install_gss.main(["--project-dir", str(project), *args])
    return code, stdout.getvalue(), stderr.getvalue()


def install(project: Path, *extra: str) -> tuple[int, str, str]:
    return run_cli(
        project,
        "install",
        "--version",
        "commit testhash",
        "--source-sha",
        "testhash",
        *extra,
    )


class InstallGssTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="gss-install-")
        self.project = Path(self._tmp.name)
        os.environ["GOEKIN_API_KEY"] = SECRET
        os.environ["GOEKIN_API_KEY_DEV"] = SECRET
        self.addCleanup(self._tmp.cleanup)

    def _read(self, name: str) -> str:
        return (self.project / name).read_text(encoding="utf-8")

    def _write(self, name: str, text: str) -> None:
        (self.project / name).write_text(text, encoding="utf-8")

    def _line_marker_count(self, text: str, marker: str) -> int:
        return sum(1 for line in text.splitlines() if line.strip() == marker)

    def _assert_single_block(self, text: str) -> None:
        self.assertEqual(self._line_marker_count(text, MARKER_START), 1)
        self.assertEqual(self._line_marker_count(text, MARKER_END), 1)
        span = install_gss.find_block_span(text)
        self.assertIsNotNone(span)
        start, end = span
        self.assertLess(start, end)
        # Menções aos marcadores nas instruções de desinstalação não formam outro bloco.
        self.assertGreater(text.count(MARKER_START), 1)
        self.assertGreater(text.count(MARKER_END), 1)

    def _assert_no_secret(self, *parts: str) -> None:
        blob = "\n".join(parts)
        self.assertNotIn(SECRET, blob)
        self.assertNotIn("GOEKIN_API_KEY=", blob)

    def test_creates_both_files_when_absent(self) -> None:
        code, out, err = install(self.project)
        self.assertEqual(code, 0, err)
        self.assertTrue((self.project / "AGENTS.md").is_file())
        self.assertTrue((self.project / "CLAUDE.md").is_file())
        for name in ("AGENTS.md", "CLAUDE.md"):
            text = self._read(name)
            self._assert_single_block(text)
            self.assertIn("**Versão instalada:** commit testhash", text)
            self.assertIn("GOEKIN_API_KEY", text)
            self.assertTrue(text.startswith(MARKER_START))
            self.assertIn(MARKER_END, text)
        self.assertIn("AGENTS.md: criar", out)
        self.assertIn("CLAUDE.md: criar", out)
        self._assert_no_secret(out, err, self._read("AGENTS.md"), self._read("CLAUDE.md"))
        # Não cria cloud.md: o "cloud.md" da conversa é o CLAUDE.md.
        self.assertFalse((self.project / "cloud.md").exists())

    def test_preserves_existing_content(self) -> None:
        agents = "# Regras do projeto\n\nNão apague isto.\n"
        claude = "Instruções do Claude.\n\n- item A\n- item B\n"
        self._write("AGENTS.md", agents)
        self._write("CLAUDE.md", claude)
        notes = "notas internas\n"
        self._write("NOTES.md", notes)

        code, out, err = install(self.project)
        self.assertEqual(code, 0, err)

        new_agents = self._read("AGENTS.md")
        new_claude = self._read("CLAUDE.md")
        self.assertTrue(new_agents.startswith("# Regras do projeto\n\nNão apague isto."))
        self.assertTrue(new_claude.startswith("Instruções do Claude.\n\n- item A\n- item B"))
        self._assert_single_block(new_agents)
        self._assert_single_block(new_claude)
        self.assertEqual(self._read("NOTES.md"), notes)
        self.assertIn("acrescentar o bloco", out)

    def test_idempotent_second_run_does_not_duplicate(self) -> None:
        self._write("AGENTS.md", "conteúdo\n")
        code1, _, err1 = install(self.project)
        self.assertEqual(code1, 0, err1)
        agents_once = self._read("AGENTS.md")
        claude_once = self._read("CLAUDE.md")

        code2, out2, err2 = install(self.project)
        self.assertEqual(code2, 0, err2)
        self.assertEqual(self._read("AGENTS.md"), agents_once)
        self.assertEqual(self._read("CLAUDE.md"), claude_once)
        self._assert_single_block(agents_once)
        self._assert_single_block(claude_once)
        self.assertIn("já estava em dia", out2)
        self._assert_no_secret(out2, err2, agents_once)

    def test_update_replaces_block_and_keeps_surrounding_content(self) -> None:
        install(self.project, "--version", "commit old", "--source-sha", "old")
        # Reinstall already happened with testhash in helper; write known old content.
        prefix = "antes\n\n"
        suffix = "\ndepois\n"
        old_info = install_gss.SourceInfo("commit old", "old", install_gss.DEFAULT_SOURCE_URL)
        old_block = install_gss.build_block(old_info)
        self._write("AGENTS.md", prefix + old_block + suffix)
        self._write("CLAUDE.md", old_block)

        code, out, err = install(self.project)
        self.assertEqual(code, 0, err)
        agents = self._read("AGENTS.md")
        claude = self._read("CLAUDE.md")
        self.assertTrue(agents.startswith("antes\n"))
        self.assertTrue(agents.rstrip().endswith("depois"))
        self.assertIn("commit testhash", agents)
        self.assertNotIn("commit old", agents)
        self.assertNotIn("commit old", claude)
        self.assertIn("commit testhash", claude)
        self._assert_single_block(agents)
        self._assert_single_block(claude)
        self.assertIn("atualizar o bloco", out)

    def test_uninstall_preserves_other_content_and_is_idempotent(self) -> None:
        self._write("AGENTS.md", "# Título\n\nFica.\n")
        self._write("README.md", "readme\n")
        install(self.project)
        self.assertIn(MARKER_START, self._read("AGENTS.md"))
        self.assertIn(MARKER_START, self._read("CLAUDE.md"))

        code, out, err = run_cli(self.project, "uninstall")
        self.assertEqual(code, 0, err)
        self.assertEqual(self._read("AGENTS.md"), "# Título\n\nFica.\n")
        self.assertFalse((self.project / "CLAUDE.md").exists())
        self.assertEqual(self._read("README.md"), "readme\n")
        self.assertIn("AGENTS.md: remover o bloco", out)
        self.assertIn("apagar o arquivo", out)

        code2, out2, err2 = run_cli(self.project, "uninstall")
        self.assertEqual(code2, 0, err2)
        self.assertEqual(self._read("AGENTS.md"), "# Título\n\nFica.\n")
        self.assertFalse((self.project / "CLAUDE.md").exists())
        self.assertIn("já estava em dia", out2)
        self.assertIn("inexistente", out2)

    def test_unbalanced_markers_fail_closed_and_leave_files_untouched(self) -> None:
        broken = "olá\n<!-- GSS:START -->\nsem fim\n"
        intact = "claude original\n"
        self._write("AGENTS.md", broken)
        self._write("CLAUDE.md", intact)

        code, out, err = install(self.project)
        self.assertEqual(code, 2)
        self.assertIn("desbalanceados", err)
        self.assertEqual(self._read("AGENTS.md"), broken)
        self.assertEqual(self._read("CLAUDE.md"), intact)
        self.assertNotIn(MARKER_END, self._read("AGENTS.md"))

    def test_duplicate_markers_fail_closed(self) -> None:
        info = install_gss.SourceInfo("commit x", "x", install_gss.DEFAULT_SOURCE_URL)
        block = install_gss.build_block(info)
        duplicated = block + "\n" + block
        self._write("AGENTS.md", duplicated)
        self._write("CLAUDE.md", "ok\n")
        before_agents = self._read("AGENTS.md")
        before_claude = self._read("CLAUDE.md")

        code, _, err = install(self.project)
        self.assertEqual(code, 2)
        self.assertIn("duplicados", err)
        self.assertEqual(self._read("AGENTS.md"), before_agents)
        self.assertEqual(self._read("CLAUDE.md"), before_claude)

    def test_dry_run_writes_nothing(self) -> None:
        self._write("AGENTS.md", "original\n")
        code, out, err = install(self.project, "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertEqual(self._read("AGENTS.md"), "original\n")
        self.assertFalse((self.project / "CLAUDE.md").exists())
        self.assertIn("dry-run", out)

    def test_status_reports_presence_and_version(self) -> None:
        code, out, err = run_cli(self.project, "status")
        self.assertEqual(code, 0, err)
        self.assertIn("AGENTS.md: ausente", out)
        self.assertIn("CLAUDE.md: ausente", out)

        install(self.project)
        code, out, err = run_cli(self.project, "status")
        self.assertEqual(code, 0, err)
        self.assertIn("AGENTS.md: bloco da GSS presente (commit testhash)", out)
        self.assertIn("CLAUDE.md: bloco da GSS presente (commit testhash)", out)

    def test_crlf_files_keep_crlf_and_do_not_duplicate(self) -> None:
        self._write("AGENTS.md", "regra crlf\r\n\r\npermanente\r\n")
        code, _, err = install(self.project)
        self.assertEqual(code, 0, err)
        agents = (self.project / "AGENTS.md").read_bytes()
        self.assertIn(b"\r\n", agents)
        self.assertTrue(agents.startswith(b"regra crlf\r\n\r\npermanente"))
        decoded = agents.decode("utf-8")
        self._assert_single_block(decoded)
        self.assertIn(b"\r\n<!-- GSS:START -->\r\n", agents)
        once = agents
        code2, _, err2 = install(self.project)
        self.assertEqual(code2, 0, err2)
        self.assertEqual((self.project / "AGENTS.md").read_bytes(), once)

    def test_symlink_target_is_rejected(self) -> None:
        outside = self.project / "outside.md"
        outside.write_text("segredo do lado de fora\n", encoding="utf-8")
        (self.project / "AGENTS.md").symlink_to(outside)
        self._write("CLAUDE.md", "ok\n")
        code, _, err = install(self.project)
        self.assertEqual(code, 2)
        self.assertIn("symlink", err)
        self.assertEqual(outside.read_text(encoding="utf-8"), "segredo do lado de fora\n")
        self.assertEqual(self._read("CLAUDE.md"), "ok\n")

    def test_missing_project_dir_fails(self) -> None:
        missing = self.project / "nao-existe"
        code, _, err = run_cli(missing, "install", "--version", "x", "--source-sha", "x")
        self.assertEqual(code, 2)
        self.assertIn("não existe", err)

    def test_block_never_interpolates_environment(self) -> None:
        os.environ["VERSION"] = SECRET
        os.environ["SOURCE_SHA"] = SECRET
        os.environ["SOURCE_URL"] = "https://evil.example/" + SECRET
        code, out, err = install(self.project)
        self.assertEqual(code, 0, err)
        combined = self._read("AGENTS.md") + self._read("CLAUDE.md") + out + err
        self._assert_no_secret(combined)
        self.assertIn("https://github.com/eltersouza/goekin-skills", self._read("AGENTS.md"))


if __name__ == "__main__":
    unittest.main()
