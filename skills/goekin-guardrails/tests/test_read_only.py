#!/usr/bin/env python3
"""GOE-447: o check_pr.py só lê. A guarda não depende de como o processo é aberto.

Duas camadas:
1. Execução real do script num processo à parte, com `git` e `gh` falsos no PATH
   que registram cada chamada (pega subprocess.run, Popen, call, os.system...).
2. Leitura do código (AST): só `subprocess.run` com lista literal de git de
   leitura, nada de os.system/popen/exec/spawn, nada de gravação em arquivo.
"""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
ALLOWED_GIT = {"diff", "rev-parse", "merge-base"}
FORBIDDEN_SUBPROCESS = {"Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"}
FORBIDDEN_OS = {"system", "popen", "remove", "unlink", "rename", "replace", "rmdir", "removedirs", "makedirs", "mkdir"}
ALLOWED_IMPORTS = {"__future__", "argparse", "json", "re", "subprocess", "sys", "dataclasses", "pathlib", "gss_guard"}
FORBIDDEN_NAMES = {"__import__", "importlib", "exec", "eval", "compile", "getattr", "globals", "open_new", "urllib", "socket", "http"}
FORBIDDEN_METHODS = {"write_text", "write_bytes", "unlink", "rename", "touch", "mkdir", "rmdir", "symlink_to"}


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


_SCRATCH = tempfile.TemporaryDirectory(prefix="gss-ro-")


def tearDownModule() -> None:
    _SCRATCH.cleanup()


def _repo() -> Path:
    repo = Path(tempfile.mkdtemp(prefix="repo-", dir=_SCRATCH.name))
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "RO Test")
    _git(repo, "config", "user.email", "ro@test.invalid")
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "base")
    _git(repo, "checkout", "-b", "feat")
    (repo / "NOTES.md").write_text("notas\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "docs")
    return repo


class ReadOnlyProcessTests(unittest.TestCase):
    def test_real_process_only_calls_read_only_git(self) -> None:
        real_git = shutil.which("git")
        self.assertIsNotNone(real_git)
        shim = Path(tempfile.mkdtemp(prefix="shim-", dir=_SCRATCH.name))
        log = shim / "calls.log"
        (shim / "git").write_text(
            f'#!/bin/sh\nprintf "git %s\\n" "$*" >> "{log}"\nexec "{real_git}" "$@"\n', encoding="utf-8"
        )
        (shim / "gh").write_text(f'#!/bin/sh\nprintf "gh %s\\n" "$*" >> "{log}"\nexit 0\n', encoding="utf-8")
        for name in ("git", "gh"):
            (shim / name).chmod(0o755)
        repo = _repo()
        before = subprocess.check_output([real_git, "rev-parse", "HEAD"], cwd=repo, text=True)
        status_before = subprocess.check_output([real_git, "status", "--porcelain"], cwd=repo, text=True)
        env = {**os.environ, "PATH": f"{shim}{os.pathsep}{os.environ.get('PATH', '')}"}
        done = subprocess.run(
            [sys.executable, str(SCRIPTS / "check_pr.py"), "--repo-dir", str(repo), "--base", "main", "--has-pr"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        self.assertTrue(calls, "o script precisa ter chamado o git (leitura)")
        for call in calls:
            parts = call.split()
            self.assertEqual(parts[0], "git", f"chamada proibida: {call}")
            sub = next((p for p in parts[1:] if not p.startswith("-")), "")
            self.assertIn(sub, ALLOWED_GIT, f"git {sub} não é leitura ({call})")
        self.assertEqual(subprocess.check_output([real_git, "rev-parse", "HEAD"], cwd=repo, text=True), before)
        self.assertEqual(subprocess.check_output([real_git, "status", "--porcelain"], cwd=repo, text=True), status_before)


class ReadOnlySourceTests(unittest.TestCase):
    def _calls(self, path: Path) -> list[ast.Call]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        return [node for node in ast.walk(tree) if isinstance(node, ast.Call)]

    def test_check_pr_source_only_runs_read_only_git(self) -> None:
        path = SCRIPTS / "check_pr.py"
        for call in self._calls(path):
            func = call.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            owner = func.value.id if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) else ""
            with self.subTest(linha=call.lineno, chamada=f"{owner}.{name}"):
                if owner == "subprocess":
                    self.assertNotIn(name, FORBIDDEN_SUBPROCESS)
                    self.assertEqual(name, "run")
                    first = call.args[0] if call.args else None
                    self.assertIsInstance(first, ast.List, "subprocess.run precisa de lista literal")
                    self.assertIsInstance(first.elts[0], ast.Constant)
                    self.assertEqual(first.elts[0].value, "git")
                    second = first.elts[1]
                    if isinstance(second, ast.Constant):
                        self.assertIn(second.value, ALLOWED_GIT)
                    else:
                        self.assertIsInstance(second, ast.Starred)
                if owner == "os":
                    self.assertNotIn(name, FORBIDDEN_OS)
                    self.assertFalse(name.startswith(("exec", "spawn", "posix_spawn")), name)
                if owner in {"shutil", "pty", "commands"}:
                    self.fail(f"{owner}.{name} não é permitido")
                if isinstance(func, ast.Attribute):
                    self.assertNotIn(name, FORBIDDEN_METHODS)
                if name == "git" and isinstance(func, ast.Name):
                    sub = call.args[1] if len(call.args) > 1 else None
                    self.assertIsInstance(sub, ast.Constant)
                    self.assertIn(sub.value, ALLOWED_GIT)
                if name == "open":
                    modes = [a.value for a in call.args[1:2] if isinstance(a, ast.Constant)]
                    modes += [k.value.value for k in call.keywords if k.arg == "mode" and isinstance(k.value, ast.Constant)]
                    for mode in modes:
                        self.assertFalse(set(str(mode)) & set("wax+"), f"open com modo de escrita: {mode}")

    def test_check_pr_imports_only_allowlisted_modules(self) -> None:
        """Rede (urllib, http, socket) e sistema de arquivos (os, shutil) não entram nem por import."""
        tree = ast.parse((SCRIPTS / "check_pr.py").read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertLessEqual(imported, ALLOWED_IMPORTS, imported - ALLOWED_IMPORTS)

    def test_check_pr_has_no_dynamic_import_or_eval(self) -> None:
        tree = ast.parse((SCRIPTS / "check_pr.py").read_text(encoding="utf-8"))
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        attrs = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertFalse(names & FORBIDDEN_NAMES, names & FORBIDDEN_NAMES)
        self.assertFalse(attrs & (FORBIDDEN_OS | {"urlopen", "Request", "connect", "request"}), attrs & FORBIDDEN_OS)

    def test_guard_module_runs_nothing(self) -> None:
        tree = ast.parse((SCRIPTS / "gss_guard.py").read_text(encoding="utf-8"))
        imported = {
            alias.name.split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in (node.names if isinstance(node, ast.Import) else [ast.alias(name=node.module or "")])
        }
        self.assertFalse(imported & {"subprocess", "os", "shutil", "socket", "urllib", "http", "pty"}, imported)


if __name__ == "__main__":
    unittest.main()
