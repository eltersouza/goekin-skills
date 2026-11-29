#!/usr/bin/env python3
"""Testes da goekin-health-check.

Exercitam o check_health.py de verdade. Falham se o passo a passo
mandar mergear, marcar concluída, criar issue sem o ok ou gravar,
ou se o script ecoar segredo, falar com produção ou sugerir o merge.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
SKILL_MD = SKILL_DIR / "SKILL.md"
SCRIPT = SKILL_DIR / "scripts" / "check_health.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
README = REPO_ROOT / "README.md"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_skill  # noqa: E402

SECRET = "ghp_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


def run_check(
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    project: Path | None = None,
    signals: dict | None = None,
) -> subprocess.CompletedProcess[str]:
    work = cwd or Path(tempfile.mkdtemp())
    extra: list[str] = []
    if project is not None:
        extra.extend(["--project-dir", str(project)])
    if signals is not None:
        path = work / "signals.json"
        path.write_text(json.dumps(signals), encoding="utf-8")
        extra.extend(["--signals", str(path)])
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args, *extra],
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


def healthy_project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir()
    (root / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (root / "package-lock.json").write_text("{}\n", encoding="utf-8")
    (root / "package.json").write_text('{"name":"x"}\n', encoding="utf-8")
    (root / "README.md").write_text("Backup semanal descrito neste guia.\n", encoding="utf-8")
    (root / ".gitignore").write_text(".env\n", encoding="utf-8")
    (root / ".env.example").write_text("API_KEY=\n", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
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
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_readme_lista_a_skill_em_entrega(self) -> None:
        text = README.read_text(encoding="utf-8")
        entrega = text.split("### Entrega e acompanhamento", 1)[1].split("### ", 1)[0]
        self.assertIn("goekin-health-check", entrega)
        standup_at = entrega.find("goekin-standup")
        here = entrega.find("goekin-health-check")
        self.assertGreater(standup_at, -1)
        self.assertGreater(here, standup_at)

    def test_referencia_workflow_explain_e_regras_do_pm(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        self.assertIn("goekin-workflow", skill)
        self.assertIn("goekin-explain", skill)
        plain = __import__("re").sub(r"[*_`]", "", skill)
        self.assertRegex(plain, r"não estiver(?:em)? neste checkout")
        self.assertRegex(plain.lower(), r"nunca sug(e|i)re o merge")
        self.assertIn("mais perto do fim", plain)
        self.assertIn("indicação, não um selo", plain)
        self.assertIn("não verificado ao vivo", plain)
        self.assertIn("segredo exposto", plain)
        self.assertIn("só apagar não resolve", plain)
        self.assertIn("não instala", plain)


class PassoAPassoTest(unittest.TestCase):
    def test_passo_a_passo_nao_manda_acao_proibida(self) -> None:
        passo = check_skill.heading_section(
            SKILL_MD.read_text(encoding="utf-8"), "Passo a passo"
        )
        self.assertEqual(check_skill.operational_violations(passo), [])

    def test_detecta_passo_que_manda_mergear_ou_criar_sem_ok(self) -> None:
        self.assertTrue(
            check_skill.operational_violations(
                "Depois do diagnóstico, faça o merge e crie uma issue no ciclo, mesmo sem o ok."
            )
        )


class FalasTest(unittest.TestCase):
    def test_falas_seguem_explain_sem_jargao_nem_merge(self) -> None:
        errors = [e for e in check_skill.check() if "fala" in e.lower()]
        self.assertEqual(errors, [])


class DiagnoseTest(unittest.TestCase):
    def test_projeto_com_evidencia_no_repo_nao_chega_a_100(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = healthy_project(Path(tmp) / "proj")
            result = run_check("--json", project=project)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        statuses = {i["id"]: i["status"] for i in data["items"]}
        self.assertEqual(set(statuses), {"tests", "dependencies", "secrets", "backup", "environments"})
        self.assertEqual(statuses["tests"], "ok")
        self.assertEqual(statuses["dependencies"], "ok")
        self.assertEqual(statuses["secrets"], "ok")
        self.assertEqual(statuses["backup"], "parcial")
        self.assertEqual(statuses["environments"], "parcial")
        self.assertEqual(data["score"], 80)
        self.assertIn("80 de 100", data["text"])
        self.assertIn("indicação, não um selo", data["text"])
        self.assertIn("Pode repetir este diagnóstico", data["text"])
        self._assert_item_scores(data)
        self._assert_not_live(data)

    def test_sem_testes_baixa_a_nota_e_entra_no_plano(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = healthy_project(Path(tmp) / "proj")
            for path in (project / "tests").rglob("*"):
                if path.is_file():
                    path.unlink()
            (project / "tests").rmdir()
            result = run_check("--json", project=project)
        data = json.loads(result.stdout)
        tests = next(i for i in data["items"] if i["id"] == "tests")
        self.assertEqual(tests["status"], "falta")
        self.assertLess(data["score"], 100)
        self.assertTrue(any(p["id"] == "tests" for p in data["plan"]))
        self.assertIn("Peça o ok dela", data["text"])
        self.assertIn("decisão é só dela", data["text"])
        self._assert_item_scores(data)
        self._assert_not_live(data)

    def _assert_item_scores(self, data: dict) -> None:
        text = data["text"]
        self.assertIn("indicação, não um selo", text)
        for item in data["items"]:
            points = item["points"]
            title = item["title"]
            self.assertEqual(points, {"ok": 2, "parcial": 1, "falta": 0}[item["status"]])
            self.assertEqual(item["points_max"], 2)
            self.assertRegex(
                text,
                rf"{title} {points} de 2|{title.lower()} {points} de 2",
            )

    def _assert_not_live(self, data: dict) -> None:
        self.assertIn("não verificado ao vivo", data["text"])
        for item in data["items"]:
            if item["id"] in {"backup", "environments"}:
                self.assertIn("não verificado ao vivo", item["why"])
                self.assertNotEqual(item["status"], "ok", item)

    def test_segredo_e_redigido_e_nao_ecoado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = healthy_project(Path(tmp) / "proj")
            (project / "src" / "leak.py").write_text(
                f"token = '{SECRET}'\n", encoding="utf-8"
            )
            result = run_check("--json", project=project)
        blob = result.stdout + result.stderr
        self.assertNotIn(SECRET, blob)
        data = json.loads(result.stdout)
        secrets = next(i for i in data["items"] if i["id"] == "secrets")
        self.assertEqual(secrets["status"], "falta")
        self.assertIn("não mostra esse valor", secrets["why"])
        self.assertIn("src/leak.py, linha 1", secrets["why"])
        self.assertNotIn(SECRET, secrets["why"])
        self.assertIn("parece segredo", data["text"])
        self.assertIn("troque a chave primeiro", data["text"].lower())
        self.assertIn("só apagar não resolve", data["text"])
        self.assertNotRegex(data["text"].lower(), r"\bmerge\b")
        self._assert_item_scores(data)
        self._assert_not_live(data)

    def test_segredo_exposto_vem_antes_do_pedido_esperando_go(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = healthy_project(Path(tmp) / "proj")
            (project / "src" / "leak.py").write_text(
                "print('ok')\n"
                f"token = '{SECRET}'\n",
                encoding="utf-8",
            )
            (project / "tests" / "test_app.py").unlink()
            (project / "tests").rmdir()
            result = run_check(
                "--json",
                project=project,
                signals={
                    "waiting_authorization": [
                        {
                            "id": "GOE-10",
                            "url": "https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10",
                            "about": "tests",
                        }
                    ]
                },
            )
        data = json.loads(result.stdout)
        blob = result.stdout + result.stderr
        self.assertNotIn(SECRET, blob)
        self.assertGreaterEqual(len(data["plan"]), 2)
        self.assertEqual(data["plan"][0]["id"], "secrets")
        self.assertEqual(data["plan"][0]["effort"], "segredo_exposto")
        self.assertIn("src/leak.py, linha 2", data["plan"][0]["why"])
        self.assertIn("só apagar o valor não resolve", data["plan"][0]["how"])
        tests_entry = next(p for p in data["plan"] if p["id"] == "tests")
        self.assertEqual(tests_entry["effort"], "perto_do_fim")
        self.assertEqual(tests_entry["waiting"]["id"], "GOE-10")
        self.assertLess(
            [p["id"] for p in data["plan"]].index("secrets"),
            [p["id"] for p in data["plan"]].index("tests"),
            data["plan"],
        )
        self.assertIn("troque a chave primeiro", data["text"].lower())
        self.assertIn("só apagar não resolve", data["text"])
        self.assertNotIn("dê o GO se concordar", data["text"])
        self.assertNotRegex(data["text"].lower(), r"\bmerge\b")
        self.assertNotRegex(data["text"].lower(), r"fa[cç]a o merge")
        self._assert_item_scores(data)
        self._assert_not_live(data)

    def test_pedido_esperando_go_vem_antes_de_ajuste_quando_nao_ha_segredo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = healthy_project(Path(tmp) / "proj")
            (project / "tests" / "test_app.py").unlink()
            (project / "tests").rmdir()
            (project / "package-lock.json").unlink()
            result = run_check(
                "--json",
                project=project,
                signals={
                    "waiting_authorization": [
                        {
                            "id": "GOE-10",
                            "url": "https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10",
                            "about": "tests",
                        }
                    ]
                },
            )
        data = json.loads(result.stdout)
        self.assertEqual(data["plan"][0]["id"], "tests")
        self.assertEqual(data["plan"][0]["effort"], "perto_do_fim")
        self.assertEqual(data["plan"][0]["waiting"]["id"], "GOE-10")
        ids = [p["id"] for p in data["plan"]]
        if "dependencies" in ids:
            self.assertLess(ids.index("tests"), ids.index("dependencies"), data["plan"])
        self.assertIn("dê o GO se concordar", data["text"])
        self.assertIn("GOE-10", data["text"])
        self.assertNotRegex(data["text"].lower(), r"\bmerge\b")
        self._assert_item_scores(data)
        self._assert_not_live(data)

    def test_ajuste_rapido_vem_antes_de_trabalho_maior(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            project.mkdir()
            (project / "src").mkdir()
            (project / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
            (project / "package.json").write_text('{"name":"x"}\n', encoding="utf-8")
            result = run_check("--json", project=project)
        data = json.loads(result.stdout)
        efforts = [p["effort"] for p in data["plan"]]
        if "rapido" in efforts and "maior" in efforts:
            self.assertLess(efforts.index("rapido"), efforts.index("maior"), data["plan"])

    def test_pasta_ausente_e_erro_nao_inventa_nota(self) -> None:
        missing = Path("/tmp/nao-existe-goe-430-projeto")
        result = run_check("--json", project=missing)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertFalse(result.stdout.strip())
        self.assertIn("Não encontrei a pasta", result.stderr)

    def test_nao_grava_no_projeto(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = healthy_project(Path(tmp) / "proj")
            before = snapshot(project)
            result = run_check("--json", project=project, cwd=project)
            self.assertEqual(result.returncode, 0, result.stderr)
            after = snapshot(project)
            self.assertEqual(after, before)

    def test_nao_chama_git_nem_gh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = healthy_project(Path(tmp) / "proj")
            bindir = Path(tmp) / "bin"
            log = Path(tmp) / "stub.log"
            write_stubs(bindir, log)
            env = os.environ.copy()
            env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
            result = run_check("--json", project=project, cwd=project, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(log.read_text(encoding="utf-8").strip(), "")


class FonteDoScriptTest(unittest.TestCase):
    def test_script_nao_grava_nem_chama_rede_nem_merge(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(check_skill.WRITE_OPEN.search(src), src)
        self.assertIsNone(check_skill.NETWORK.search(src), src)
        self.assertNotRegex(src, r"\bgit\s+merge\b")
        self.assertNotIn("os.environ", src)
        self.assertNotIn("GOEKIN_API_KEY", src)
        self.assertNotIn("save_issue", src)


if __name__ == "__main__":
    unittest.main()
