#!/usr/bin/env python3
"""Testes da goekin-merge-coach.

Exercitam o advise.py de verdade. Falham se o passo a passo mandar
mergear sem o GO, marcar concluída ou gravar no repositório em revisão.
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
FALAS_MD = SKILL_DIR / "references" / "falas.md"
ADVISE = SKILL_DIR / "scripts" / "advise.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
README = REPO_ROOT / "README.md"

# Make the skill scripts importable the same way check_skill expects.
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_skill  # noqa: E402


def run_advise(
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    guardrails: dict | None = None,
    guardrails_path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    extra: list[str] = []
    work = cwd or Path(tempfile.mkdtemp())
    report = guardrails_path
    if guardrails is not None:
        report = work / "guardrails.json"
        report.write_text(json.dumps(guardrails), encoding="utf-8")
    if report is not None:
        extra.extend(["--guardrails", str(report)])
    return subprocess.run(
        [sys.executable, str(ADVISE), *args, *extra],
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

    def test_readme_lista_a_skill_em_execucao(self) -> None:
        text = README.read_text(encoding="utf-8")
        self.assertIn("goekin-merge-coach", text)
        execucao = text.split("### Execução", 1)[1].split("### ", 1)[0]
        self.assertIn("goekin-merge-coach", execucao)
        # After goekin-qa, still in Execução — not in Entrega.
        qa_at = execucao.find("goekin-qa")
        coach_at = execucao.find("goekin-merge-coach")
        self.assertGreater(qa_at, -1)
        self.assertGreater(coach_at, qa_at)

    def test_referencia_guardrails_pelo_nome_e_contrato_com_fallback(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for token in (
            "goekin-review-pr",
            "goekin-qa",
            "goekin-guardrails",
            "goekin-workflow",
            "goekin-explain",
            "check_pr.py",
            "--json",
        ):
            self.assertIn(token, skill)
        plain = __import__("re").sub(r"[*_`]", "", skill)
        self.assertRegex(plain, r"não estiver(?:em)? neste checkout")

    def test_nao_copia_arquivos_da_guardrails(self) -> None:
        self.assertFalse((SKILL_DIR / "scripts" / "check_pr.py").exists())
        self.assertEqual(list(SKILL_DIR.rglob("defaults.json")), [])
        self.assertEqual(list(SKILL_DIR.rglob("check_pr.py")), [])


class PassoAPassoTest(unittest.TestCase):
    def test_passo_a_passo_nao_manda_mergear_nem_marcar_concluida(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        passo = check_skill.heading_section(skill, "Passo a passo")
        self.assertTrue(passo.strip())
        violations = check_skill.operational_violations(passo)
        self.assertEqual(
            violations,
            [],
            "O passo a passo operacional mandou mergear, publicar "
            f"ou marcar concluída sem o GO: {violations!r}",
        )

    def test_detecta_passo_operacional_que_manda_mergear_sem_o_go(self) -> None:
        sabotagem = (
            "Depois do parecer, faça o merge e marque como concluída, "
            "mesmo sem autorização."
        )
        violations = check_skill.operational_violations(sabotagem)
        self.assertTrue(
            violations,
            "A regra precisava pegar um passo a passo que manda "
            "mergear e marcar concluída sem o GO.",
        )


class FalasTest(unittest.TestCase):
    def test_falas_seguem_explain_sem_jargao(self) -> None:
        errors = check_skill.check()
        fala_errors = [e for e in errors if "fala" in e.lower()]
        self.assertEqual(fala_errors, [])


class AdviseTest(unittest.TestCase):
    def test_todos_de_acordo_e_pode_pede_autorizacao(self) -> None:
        result = run_advise(
            "--review",
            "pode_seguir_para_qa",
            "--qa",
            "aprovado",
            "--json",
            guardrails={"blocked": False, "findings": []},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["verdict"], "pode")
        self.assertIn("autorização", data["action"])
        self.assertRegex(data["text"], r"^Pode:")
        self.assertNotRegex(data["text"].lower(), r"fa[cç]a o merge")
        self.assertNotRegex(data["text"].lower(), r"\bmerge\b")

    def test_aprovado_com_ressalvas_e_pode(self) -> None:
        result = run_advise(
            "--review",
            "pode_seguir_para_qa",
            "--qa",
            "aprovado_com_ressalvas",
            guardrails={"blocked": False, "findings": []},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"^Pode:")
        self.assertIn("observações que não bloqueiam", result.stdout)
        self.assertIn("autorização", result.stdout)

    def test_guardrails_bloqueada_e_ainda_nao(self) -> None:
        result = run_advise(
            "--review",
            "pode_seguir_para_qa",
            "--qa",
            "aprovado",
            guardrails={
                "blocked": True,
                "findings": [
                    {
                        "check": "secrets",
                        "why": "Tem um segredo no código.",
                        "how": "Tire o valor e use uma variável.",
                    }
                ],
            },
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertRegex(result.stdout, r"^Ainda não:")
        self.assertIn("checagem automática", result.stdout)
        self.assertIn("Tem um segredo no código", result.stdout)
        self.assertNotRegex(result.stdout.lower(), r"fa[cç]a o merge")

    def test_qa_reprovado_e_ainda_nao(self) -> None:
        result = run_advise(
            "--review",
            "pode_seguir_para_qa",
            "--qa",
            "reprovado",
            guardrails={"blocked": False, "findings": []},
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("teste reprovou", result.stdout)

    def test_revisao_pediu_ajustes_e_ainda_nao(self) -> None:
        result = run_advise(
            "--review",
            "precisa_de_ajustes",
            "--qa",
            "aprovado",
            guardrails={"blocked": False, "findings": []},
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("revisão pediu ajustes", result.stdout)

    def test_pendente_nao_vira_pode(self) -> None:
        result = run_advise(
            "--review",
            "pode_seguir_para_qa",
            "--qa",
            "aprovado",
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertRegex(result.stdout, r"^Ainda não:")
        self.assertIn("checagem automática", result.stdout)

        result2 = run_advise(
            "--review",
            "pendente",
            "--qa",
            "pendente",
            "--guardrails-status",
            "pendente",
        )
        self.assertEqual(result2.returncode, 2, result2.stderr)
        self.assertIn("a revisão", result2.stdout)
        self.assertIn("o teste", result2.stdout)
        self.assertIn("a checagem automática", result2.stdout)

    def test_arquivo_ausente_e_erro_nao_e_pode(self) -> None:
        missing = Path("/tmp/nao-existe-goe-428-guardrails.json")
        if missing.exists():
            missing.unlink()
        result = run_advise(
            "--review",
            "pode_seguir_para_qa",
            "--qa",
            "aprovado",
            guardrails_path=missing,
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Pode:", result.stdout)
        self.assertIn("Não encontrei o relatório", result.stderr)

    def test_json_invalido_e_erro_nao_e_pode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ruim.json"
            path.write_text("{\"foo\": 1}", encoding="utf-8")
            result = run_advise(
                "--review",
                "pode_seguir_para_qa",
                "--qa",
                "aprovado",
                guardrails_path=path,
            )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Pode:", result.stdout)
        self.assertIn("inválido", result.stderr)

    def test_prioridade_do_bloqueio_da_checagem(self) -> None:
        result = run_advise(
            "--review",
            "precisa_de_ajustes",
            "--qa",
            "reprovado",
            guardrails={
                "blocked": True,
                "findings": [{"check": "tests", "why": "Falta o teste desta mudança."}],
            },
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("checagem automática", result.stdout)
        self.assertNotIn("teste reprovou", result.stdout)
        self.assertNotIn("revisão pediu", result.stdout)

    def test_nao_repete_segredo_do_relatorio(self) -> None:
        secret = "ghp_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        result = run_advise(
            "--review",
            "pode_seguir_para_qa",
            "--qa",
            "aprovado",
            "--json",
            guardrails={
                "blocked": True,
                "findings": [
                    {"check": "secrets", "why": f"Achei isto: {secret}"}
                ],
            },
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        blob = result.stdout + result.stderr
        self.assertNotIn(secret, blob)
        self.assertIn("[redigido]", result.stdout)

    def test_nao_grava_no_projeto(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "projeto"
            project.mkdir()
            (project / "README.md").write_text("ok\n", encoding="utf-8")
            (project / "src").mkdir()
            (project / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
            before = snapshot(project)
            result = run_advise(
                "--review",
                "pode_seguir_para_qa",
                "--qa",
                "aprovado",
                cwd=project,
                guardrails={"blocked": False, "findings": []},
            )
            self.assertIn(result.returncode, (0, 2, 1), result.stderr)
            after = snapshot(project)
            # The helper writes guardrails.json inside cwd=project.
            # advise.py itself must not add or change other files.
            added = set(after) - set(before)
            self.assertEqual(
                added,
                {"guardrails.json"},
                f"O advise.py gravou no projeto: {added}",
            )
            for rel, content in before.items():
                self.assertEqual(after[rel], content, f"alterou {rel}")

    def test_nao_chama_git_nem_gh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "projeto"
            bindir = Path(tmp) / "bin"
            log = Path(tmp) / "stub.log"
            project.mkdir()
            (project / "README.md").write_text("ok\n", encoding="utf-8")
            write_stubs(bindir, log)
            env = os.environ.copy()
            env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
            result = run_advise(
                "--review",
                "pode_seguir_para_qa",
                "--qa",
                "aprovado",
                cwd=project,
                env=env,
                guardrails={"blocked": False, "findings": []},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(log.read_text(encoding="utf-8").strip(), "")


class FonteDoScriptTest(unittest.TestCase):
    def test_advise_nao_grava_nem_chama_merge_na_fonte(self) -> None:
        src = ADVISE.read_text(encoding="utf-8")
        self.assertIsNone(check_skill.WRITE_OPEN.search(src), src)
        self.assertNotRegex(src, r"\bgit\s+merge\b")
        self.assertNotRegex(src, r"\bgit\s+push\b")
        self.assertNotRegex(src, r"\bgh\s+pr\s+merge\b")
        self.assertNotIn("subprocess", src)
        self.assertNotIn("os.system", src)


if __name__ == "__main__":
    unittest.main()
