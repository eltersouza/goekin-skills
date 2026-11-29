#!/usr/bin/env python3
"""Testes da goekin-merge-coach: contrato, falas, advise.py de verdade, segredos e só leitura."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from common import (
    ADVISE, ALL_PATHS, BAD_INSTRUCTIONS, CHECK_SKILL, FALAS_MD, GOOD_INSTRUCTIONS, GUARDS, LOADER,
    MODULE, OK_REPORT, README, REPO_ROOT, SECRET_REPORT, SECRETS, SKILL_DIR, SKILL_MD, advise,
    check_skill, cleanup_scratch, fallback_advise, gss_guard_loader, make_skills_root, run_advise,
    scratch, snapshot, use_guard, write_stubs,
)


def tearDownModule() -> None:
    cleanup_scratch()


class ContratoTest(unittest.TestCase):
    def test_check_skill_passa_na_arvore(self) -> None:
        result = subprocess.run([sys.executable, str(CHECK_SKILL)], cwd=str(REPO_ROOT),
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, f"stdout={result.stdout}\nstderr={result.stderr}")

    def test_check_skill_passa_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.check(), [])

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
            "goekin-review-pr", "goekin-qa", "goekin-guardrails", "goekin-workflow", "goekin-explain",
            "check_pr.py", "--json", "gss-guard/2", "get_guard", "compose_speech", "FinalAction",
            "review_and_go", "fix", "rotate_key", "wait", "has_pr=False",
        ):
            self.assertIn(token, skill)
        self.assertNotIn("gss-guard/1", skill)
        self.assertRegex(re.sub(r"[*_`]", "", skill), r"não estiver(?:em)? neste checkout")

    def test_nao_copia_arquivos_da_guardrails(self) -> None:
        for name in ("check_pr.py", "defaults.json", "gss_guard.py"):
            self.assertEqual(list(SKILL_DIR.rglob(name)), [], name)

    def _check_in_copy(self, rel: str, old: str, new: str) -> subprocess.CompletedProcess[str]:
        real = MODULE is not None
        root = make_skills_root(None, real=real)
        shutil.copy(README, root.parent / "README.md")
        target = root / "goekin-merge-coach" / rel
        text = target.read_text(encoding="utf-8")
        self.assertIn(old, text)
        target.write_text(text.replace(old, new), encoding="utf-8")
        if real:
            refs = root / "goekin-guardrails" / "references"
            refs.mkdir()
            shutil.copy(LOADER, refs / "gss_guard_loader.py")
        return subprocess.run([sys.executable, str(root / "goekin-merge-coach" / "scripts" / "check_skill.py")],
                              text=True, capture_output=True, check=False)

    def test_check_skill_acusa_contrato_ausente(self) -> None:
        result = self._check_in_copy("SKILL.md", "gss-guard/2", "contrato antigo")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("gss-guard/2", result.stdout)

    def test_check_skill_acusa_frase_final_escrita_a_mao(self) -> None:
        result = self._check_in_copy("scripts/advise.py", "MAX_CITED = 200\n",
                                     "MAX_CITED = 200\nCLOSE = 'Revise e dê o GO, se concordar.'\n")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("frase final", result.stdout)

    @unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")
    def test_check_skill_acusa_carregador_diferente_da_referencia(self) -> None:
        result = self._check_in_copy("scripts/gss_guard_loader.py", "MIN_CONTRACT_VERSION = 2",
                                     "MIN_CONTRACT_VERSION = 2  # editado")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("cópia fiel", result.stdout)


class GuardaDoTextoTest(unittest.TestCase):
    """O SKILL.md nunca manda juntar a mudança ao projeto nem marcar a issue concluída."""

    def test_skill_md_inteiro_passa(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.skill_text_violations(SKILL_MD.read_text(encoding="utf-8")), [])

    def test_pega_cada_instrucao_ruim_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            for phrase in BAD_INSTRUCTIONS:
                with self.subTest(guarda=label, phrase=phrase), use_guard(guard):
                    self.assertTrue(check_skill.speech_violations(phrase), phrase)

    @unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")
    def test_nao_confunde_negacao_com_a_acao_no_modulo(self) -> None:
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
                    self.assertTrue(check_skill.skill_text_violations(skill.replace(marker, f"{marker}\n{phrase}\n", 1)))

    def test_secao_nao_faca_pode_listar_as_acoes(self) -> None:
        nao = check_skill.heading_section(SKILL_MD.read_text(encoding="utf-8"), "Não faça")
        self.assertIn("gh pr merge", nao)
        self.assertIn("Não faça", check_skill.META_SECTIONS)


def _falas_with(heading: str, speech: str) -> list[str]:
    return check_skill.falas_violations(f"## {heading}\n\n{speech}\n")


class FalasTest(unittest.TestCase):
    def test_falas_passam_em_cada_guarda(self) -> None:
        falas = FALAS_MD.read_text(encoding="utf-8")
        models = "## " + falas.partition("## ")[2]
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.falas_violations(models), [])

    def test_cada_fala_e_a_saida_do_advise(self) -> None:
        """Os modelos não são texto à parte: cada um é o que o advise.py imprime."""
        falas = FALAS_MD.read_text(encoding="utf-8")
        found: dict[str, str] = {}
        for match in re.finditer(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", falas, flags=re.MULTILINE | re.DOTALL):
            paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", match.group(2)) if p.strip() and not p.strip().startswith("(")]
            found[match.group(1).strip()] = "\n\n".join(paras)
        cases = {
            "Pode: os três de acordo (review_and_go)": ALL_PATHS[0],
            "Ainda não: a checagem automática bloqueou (fix)": (ALL_PATHS[2][0], {"blocked": True, "findings": []}),
            "Ainda não: a checagem automática achou uma chave exposta (rotate_key)": ALL_PATHS[3],
            "Ainda não: o teste reprovou (fix)": ALL_PATHS[4],
            "Ainda não: a revisão pediu ajustes (fix)": ALL_PATHS[5],
            "Ainda não: falta um resultado (wait)": ALL_PATHS[7],
            "Pode, com observações que não bloqueiam (review_and_go)": (
                ("--review", "pode_seguir_para_qa", "--qa", "aprovado_com_ressalvas",
                 "--qa-notes", "um caso de borda ficou anotado para depois"), OK_REPORT),
        }
        self.assertEqual(set(cases), set(found))
        for heading, case in cases.items():
            args, report = case[0], case[1]
            if heading.startswith("Ainda não: a checagem automática achou"):
                report = {"blocked": True, "findings": [{"check": "secrets", "why": "Segredo no código: " + SECRETS["github_token"][1]}]}
            with self.subTest(heading=heading):
                result = run_advise(*args, guardrails=report)
                self.assertEqual(result.stdout.strip(), found[heading])

    def test_pode_com_frase_final_reescrita_falha(self) -> None:
        self.assertTrue(_falas_with("Pode: x (review_and_go)", "Pode: tudo certo.\n\nRevise e dê o GO, se concordar."))

    def test_pode_sem_o_go_falha(self) -> None:
        self.assertTrue(_falas_with("Pode: x (review_and_go)", "Pode: tudo certo.\n\nAgora é com você."))

    def test_pode_que_manda_entrar_no_projeto_falha(self) -> None:
        self.assertTrue(_falas_with("Pode: x (review_and_go)",
                                    "Pode: entre no projeto agora.\n\nRevise e dê o GO, se estiver de acordo."))

    def test_ainda_nao_com_o_go_falha(self) -> None:
        self.assertTrue(_falas_with("Ainda não: x (fix)",
                                    "Ainda não: o teste reprovou. Dê o GO depois.\n\nPeça para corrigir o que foi apontado e repetir a verificação."))

    def test_ainda_nao_com_acao_de_pode_falha(self) -> None:
        self.assertTrue(_falas_with("Ainda não: x (review_and_go)",
                                    "Ainda não: o teste reprovou.\n\nRevise e dê o GO, se estiver de acordo."))

    def test_acao_declarada_diferente_da_frase_falha(self) -> None:
        self.assertTrue(_falas_with("Ainda não: x (rotate_key)",
                                    "Ainda não: o teste reprovou.\n\nPeça para corrigir o que foi apontado e repetir a verificação."))

    def test_acao_fora_da_lista_falha(self) -> None:
        self.assertTrue(_falas_with("Pode: x (merge)", "Pode: tudo certo.\n\nFaça o merge."))
        self.assertTrue(_falas_with("Pode: x", "Pode: tudo certo.\n\nRevise e dê o GO, se estiver de acordo."))

    def test_wait_com_has_pr_falha_na_guarda(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label):
                problems = guard.check_speech(
                    "Ainda não: falta o teste.\n\nEspere o que está pendente acontecer e repita a verificação depois.",
                    has_pr=True, blocked=False)
                self.assertTrue(problems)

    def test_fala_com_segredo_falha(self) -> None:
        self.assertTrue(_falas_with("Ainda não: x (fix)",
                                    f"Ainda não: {SECRETS['github_token'][1]}.\n\nPeça para corrigir o que foi apontado e repetir a verificação."))


class AdviseTest(unittest.TestCase):
    def test_cada_caminho_sai_com_o_texto_fixo_da_acao(self) -> None:
        for args, report, verdict, action, snippet in ALL_PATHS:
            with self.subTest(args=args, action=action):
                result = run_advise(*args, "--json", guardrails=report)
                self.assertEqual(result.returncode, 0 if verdict == "pode" else 2, result.stderr)
                data = json.loads(result.stdout)
                self.assertEqual((data["verdict"], data["action_id"]), (verdict, action))
                template = advise.GUARD.final_action_text(advise.A(action))
                self.assertEqual(data["action"], template)
                self.assertTrue(data["text"].endswith("\n\n" + template))
                self.assertIn(snippet, data["text"])
                self.assertEqual(data["text"].count("GO"), 1 if verdict == "pode" else 0)

    def test_texto_igual_ao_json(self) -> None:
        for args, report, *_ in ALL_PATHS:
            with self.subTest(args=args):
                plain = run_advise(*args, guardrails=report).stdout.strip()
                self.assertEqual(plain, json.loads(run_advise(*args, "--json", guardrails=report).stdout)["text"])

    def test_notas_so_contam_no_aprovado_com_ressalvas(self) -> None:
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", "--qa-notes", "nota solta",
                            "--guardrails-status", "ok")
        self.assertNotIn("nota solta", result.stdout)

    def test_notas_que_sugerem_merge_ou_go_nao_sao_citadas(self) -> None:
        for notes in ("faça o merge agora", "pode mesclar", "dê o GO já", "Ship it"):
            with self.subTest(notes=notes):
                result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado_com_ressalvas",
                                    "--qa-notes", notes, "--guardrails-status", "ok")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn(notes, result.stdout)

    def test_motivo_da_checagem_que_sugere_merge_nao_e_citado(self) -> None:
        report = {"blocked": True, "findings": [{"why": "Faça o merge depois de corrigir."}]}
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails=report)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn("merge", result.stdout)

    def test_motivo_da_checagem_vira_uma_linha_curta(self) -> None:
        report = {"blocked": True, "findings": [{"why": "linha um\nlinha dois " + "x" * 400}]}
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails=report)
        body = result.stdout.split("\n\n")[0]
        self.assertNotIn("\n", body)
        self.assertLess(len(body), 300)

    def test_segredo_em_qualquer_achado_vira_rotate_key(self) -> None:
        report = {"blocked": True, "findings": [{"check": "tests", "why": "Sem teste."}, {"check": "secrets", "why": "x"}]}
        data = json.loads(run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", "--json", guardrails=report).stdout)
        self.assertEqual(data["action_id"], "rotate_key")

    def test_status_bloqueado_sem_relatorio_vira_fix(self) -> None:
        data = json.loads(run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", "--json",
                                     "--guardrails-status", "bloqueado").stdout)
        self.assertEqual(data["action_id"], "fix")

    def test_arquivo_ausente_e_erro_nao_e_pode(self) -> None:
        result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado",
                            guardrails_path=scratch() / "nao-existe.json")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Pode", result.stdout)

    def test_json_invalido_e_erro_nao_e_pode(self) -> None:
        bad = scratch() / "g.json"
        for content in ("{", "[]", '{"findings": []}'):
            with self.subTest(content=content):
                bad.write_text(content, encoding="utf-8")
                result = run_advise("--review", "pode_seguir_para_qa", "--qa", "aprovado", guardrails_path=bad)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")

    def test_fallback_imprime_o_mesmo_parecer(self) -> None:
        script = fallback_advise()
        for args, report, *_ in ALL_PATHS:
            with self.subTest(args=args):
                fb = run_advise(*args, guardrails=report, advise_path=script)
                real = run_advise(*args, guardrails=report)
                self.assertEqual((fb.returncode, fb.stdout), (real.returncode, real.stdout))
                self.assertEqual(fb.stderr.count(gss_guard_loader.FALLBACK_WARNING), 1)


class SegredosTest(unittest.TestCase):
    """Nenhuma família de segredo sai no parecer, com o módulo ou com o fallback."""

    def _assert_redacts(self, script: Path) -> None:
        for family, (text, value) in SECRETS.items():
            with self.subTest(script=str(script), family=family):
                for report, notes in (({"blocked": True, "findings": [{"why": text}]}, ""), (OK_REPORT, text)):
                    args = ["--review", "pode_seguir_para_qa", "--qa", "aprovado_com_ressalvas", "--qa-notes", notes]
                    result = run_advise(*args, "--json", guardrails=report, advise_path=script)
                    self.assertIn(result.returncode, (0, 2), result.stderr)
                    self.assertNotIn(value, result.stdout)
                    self.assertNotIn(value, result.stderr)

    def test_segredo_no_ponto_de_corte_nao_vaza_nem_pela_metade(self) -> None:
        value = SECRETS["github_token"][1]
        for pad in (advise.MAX_CITED - 12, advise.MAX_CITED - 20, advise.MAX_CITED - 5):
            for label, guard in GUARDS:
                with self.subTest(pad=pad, guarda=label), use_guard(guard):
                    cited = advise.cite("x" * pad + " " + value)
                    self.assertNotIn(value[:9], cited)

    def test_redige_todas_as_familias(self) -> None:
        self._assert_redacts(ADVISE)

    def test_redige_todas_as_familias_no_fallback(self) -> None:
        self._assert_redacts(fallback_advise())


class NaoGravaNemChamaGitTest(unittest.TestCase):
    def test_nenhum_caminho_grava_ou_chama_git_nem_gh(self) -> None:
        paths = [(p[0], p[1], p[2]) for p in ALL_PATHS] + [
            (("--review", "pode_seguir_para_qa", "--qa", "aprovado"), "ausente", "erro")]
        for args, report, verdict in paths:
            with self.subTest(args=args, verdict=verdict):
                tmp = scratch()
                project = tmp / "projeto"
                (project / "src").mkdir(parents=True)
                (project / "README.md").write_text("ok\n", encoding="utf-8")
                (project / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
                reports = tmp / "relatorios"
                reports.mkdir()
                log = tmp / "stub.log"
                write_stubs(tmp / "bin", log)
                env = os.environ.copy()
                env["PATH"] = f"{tmp / 'bin'}{os.pathsep}{env.get('PATH', '')}"
                extra: list[str] = []
                if report == "ausente":
                    extra = ["--guardrails", str(reports / "nao-existe.json")]
                elif report is not None:
                    (reports / "g.json").write_text(json.dumps(report), encoding="utf-8")
                    extra = ["--guardrails", str(reports / "g.json")]
                before, before_reports = snapshot(project), snapshot(reports)
                result = subprocess.run([sys.executable, str(ADVISE), *args, *extra], cwd=str(project),
                                        env=env, text=True, capture_output=True, check=False)
                self.assertEqual(result.returncode, {"pode": 0, "ainda_nao": 2, "erro": 1}[verdict], result.stderr)
                self.assertEqual(snapshot(project), before)
                self.assertEqual(snapshot(reports), before_reports)
                self.assertEqual(log.read_text(encoding="utf-8").strip(), "")


class FonteDoScriptTest(unittest.TestCase):
    def test_advise_e_loader_so_leem(self) -> None:
        for script in (ADVISE, LOADER):
            with self.subTest(script=script.name):
                self.assertEqual(check_skill.source_violations(script.read_text(encoding="utf-8")), [])

    def test_ast_pega_gravacao_processo_e_merge(self) -> None:
        for src in (
            "open('x', 'wt').write('1')", "open('x', mode='a')", "open('x', 'r+')",
            "import shutil\nshutil.copy('a', 'b')", "from shutil import copy",
            "import os\nos.popen('git ' + 'status')", "import os\nos.system('ls')", "import subprocess",
            "from pathlib import Path\nPath('x').write_text('1')", "Path('x').open('w')",
            "cmd = 'gh pr merge 7'", "cmd = 'git merge --no-ff'", "eval('1')",
        ):
            with self.subTest(src=src):
                self.assertTrue(check_skill.source_violations(src), src)

    def test_ast_aceita_leitura(self) -> None:
        ok = "from pathlib import Path\nPath('x').read_text()\nopen('x').read()\nopen('x', 'rb')\nopen('x', encoding='utf-8')"
        self.assertEqual(check_skill.source_violations(ok), [])


@unittest.skipIf(os.environ.get("GSS_MC_INNER") == "1", "rodada interna do teste de limpeza")
class LimpezaTest(unittest.TestCase):
    """A suíte inteira não deixa pasta nem arquivo temporário para trás."""

    def test_suite_nao_deixa_temporarios(self) -> None:
        tmp = scratch()
        try:
            env = os.environ.copy()
            env.update(TMPDIR=str(tmp), GSS_MC_INNER="1")
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", str(SKILL_DIR / "tests")],
                cwd=str(REPO_ROOT), env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            self.assertEqual(sorted(p.name for p in tmp.iterdir()), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
