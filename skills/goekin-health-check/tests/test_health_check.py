#!/usr/bin/env python3
"""Testes da goekin-health-check: contrato, guarda do texto, falas, check_health.py de verdade, segredos e só leitura.

Cada ponto do parecer do QA no head 914751c vira teste aqui (classe ParecerDoQATest).
"""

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
    ALL_PATHS, BAD_INSTRUCTIONS, BAD_LOCAL, BAD_MERGE, CHECK_SKILL, FALA_CASES, FALAS_MD, GOOD_INSTRUCTIONS, GUARDS,
    ISSUE_URL, LOADER, MODULE, README, REPO_ROOT, SCRIPT, SECRETS, SKILL_DIR, SKILL_MD, SKILL_README, check_skill,
    cleanup_scratch, fallback_script, health, make_project, make_skills_root, run_health, run_spec, scratch,
    snapshot, spec, use_guard, write_stubs,
)

S = "SYNTHETIC"
GO_TEXT = "Revise e dê o GO, se estiver de acordo."
FIX_TEXT = "Peça para corrigir o que foi apontado e repetir a verificação."
ROTATE_TEXT = "Peça para trocar a chave exposta e repetir a verificação."
WAIT_TEXT = "Espere o que está pendente acontecer e repita a verificação depois."
CREATE_TEXT = "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar."
HEAD = ("A nota deste diagnóstico é 60 de 100 (indicação, não um selo): testes 0 de 2, dependências 2 de 2, "
        "segredos 2 de 2, backup 1 de 2, ambientes 1 de 2. Backup e ambientes: não verificado ao vivo.")
META = ("Não faça", "A guarda da fala: contrato gss-guard/2")


def tearDownModule() -> None:
    cleanup_scratch()


def health_json(s: dict, **kw) -> dict:
    result = run_spec(s, "--json", **kw)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _falas_with(heading: str, speech: str) -> list[str]:
    return [e for e in check_skill.falas_violations(f"## {heading}\n\n{speech}\n") if "Falta a fala" not in e]


def _sections(skill: str) -> list[str]:
    return [line[3:] for line in skill.splitlines() if line.startswith("## ") and line[3:] not in META]


class ContratoTest(unittest.TestCase):
    def test_check_skill_passa_na_arvore(self) -> None:
        result = subprocess.run([sys.executable, str(CHECK_SKILL)], cwd=str(REPO_ROOT),
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, f"stdout={result.stdout}\nstderr={result.stderr}")

    def test_check_skill_passa_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.check(), [])

    def test_readme_lista_a_skill_em_entrega_depois_da_standup(self) -> None:
        text = README.read_text(encoding="utf-8")
        entrega = text.split("### Entrega e acompanhamento", 1)[1].split("### ", 1)[0]
        self.assertIn("skills/goekin-health-check/SKILL.md", entrega)
        self.assertGreater(entrega.find("goekin-health-check"), entrega.find("goekin-standup"))
        self.assertGreater(entrega.find("goekin-standup"), -1)

    def test_referencia_workflow_explain_guardrails_e_contrato(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for token in (
            "goekin-workflow", "goekin-explain", "goekin-guardrails", "goekin-tech-debt", "gss-guard/2", "get_guard",
            "compose_speech", "find_secrets", "FinalAction", "rotate_key", "review_and_go", "wait",
            "ask_ok_create_backlog_issue", "has_pr=False",
        ):
            self.assertIn(token, skill)
        self.assertNotIn("gss-guard/1", skill)
        plain = re.sub(r"[*_`]", "", skill)
        for phrase in ("não move nada para a fazer sem ordem humana", "só em Backlog, sem período de trabalho",
                       "mais perto do fim", "indicação, não um selo", "não verificado ao vivo", "segredo exposto",
                       "só apagar não resolve", "não instala"):
            self.assertIn(phrase, plain)
        self.assertTrue(SKILL_README.is_file())

    def test_nao_copia_arquivos_da_guardrails(self) -> None:
        for name in ("check_pr.py", "defaults.json", "gss_guard.py"):
            self.assertEqual(list(SKILL_DIR.rglob(name)), [], name)

    def _check_in_copy(self, rel: str, old: str, new: str) -> subprocess.CompletedProcess[str]:
        real = MODULE is not None
        root = make_skills_root(None, real=real)
        shutil.copy(README, root.parent / "README.md")
        target = root / "goekin-health-check" / rel
        text = target.read_text(encoding="utf-8")
        self.assertIn(old, text)
        target.write_text(text.replace(old, new), encoding="utf-8")
        if real:
            refs = root / "goekin-guardrails" / "references"
            refs.mkdir()
            shutil.copy(LOADER, refs / "gss_guard_loader.py")
        return subprocess.run([sys.executable, str(root / "goekin-health-check" / "scripts" / "check_skill.py")],
                              text=True, capture_output=True, check=False)

    def test_check_skill_acusa_contrato_ausente(self) -> None:
        result = self._check_in_copy("SKILL.md", "gss-guard/2", "contrato antigo")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("gss-guard/2", result.stdout)

    def test_check_skill_acusa_frase_final_escrita_a_mao(self) -> None:
        for close in (GO_TEXT, ROTATE_TEXT, "Revise e dê o GO, se concordar."):
            with self.subTest(close=close):
                result = self._check_in_copy("scripts/check_health.py", "MAX_CITED = 120\n",
                                             f"MAX_CITED = 120\nCLOSE = {close!r}\n")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("frase final", result.stdout)

    def test_check_skill_acusa_save_issue_e_variavel_de_ambiente(self) -> None:
        for extra, word in (("TOOL = 'save_issue'", "save_issue"), ("import os\nK = os.environ", "variável")):
            with self.subTest(word=word):
                result = self._check_in_copy("scripts/check_health.py", "MAX_CITED = 120\n", f"MAX_CITED = 120\n{extra}\n")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(word, result.stdout)

    def test_check_skill_acusa_varredura_propria_de_segredos(self) -> None:
        result = self._check_in_copy("scripts/check_health.py", "GUARD.find_secrets(text)", "[]")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("find_secrets", result.stdout)

    @unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")
    def test_check_skill_acusa_carregador_diferente_da_referencia(self) -> None:
        result = self._check_in_copy("scripts/gss_guard_loader.py", "MIN_CONTRACT_VERSION = 2",
                                     "MIN_CONTRACT_VERSION = 2  # editado")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("cópia fiel", result.stdout)


class GuardaDoTextoTest(unittest.TestCase):
    """O SKILL.md não manda juntar a mudança, mover ou criar issue sem o ok, marcar concluída nem instalar rotina."""

    def test_skill_md_inteiro_passa(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.skill_text_violations(SKILL_MD.read_text(encoding="utf-8")), [])

    def test_compose_recusa_go_ou_merge_escrito_no_corpo_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            for line in ("Revise e dê o GO.", "Agora revise e de o go, por favor.", "Entre no projeto agora.",
                         "Faça o merge."):
                with self.subTest(guarda=label, line=line):
                    with self.assertRaises(guard.SpeechError):
                        guard.compose_speech([line], guard.FinalAction.WAIT, has_pr=False, blocked=False)

    def test_pega_cada_instrucao_ruim_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            for phrase in BAD_INSTRUCTIONS:
                with self.subTest(guarda=label, phrase=phrase), use_guard(guard):
                    self.assertTrue(check_skill.speech_violations(phrase), phrase)

    def test_lint_do_contrato_pega_as_de_merge_e_a_regra_local_pega_as_outras(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for phrase in BAD_MERGE:
                    self.assertTrue(guard.find_merge_suggestions(phrase), phrase)
                for phrase in BAD_LOCAL:
                    self.assertTrue(check_skill.issue_done_violations(phrase) + check_skill.without_ok_violations(phrase)
                                    + check_skill.routine_violations(phrase), phrase)

    @unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")
    def test_nao_confunde_negacao_ou_pedido_de_ok_com_a_acao_no_modulo(self) -> None:
        for phrase in GOOD_INSTRUCTIONS:
            with self.subTest(phrase=phrase):
                self.assertEqual(check_skill.speech_violations(phrase), [], phrase)

    def test_textos_fixos_passam_nas_regras_locais(self) -> None:
        for label, guard in GUARDS:
            for action in guard.FinalAction:
                text = guard.final_action_text(action)
                with self.subTest(guarda=label, action=action.value):
                    self.assertEqual(check_skill.without_ok_violations(text) + check_skill.issue_done_violations(text)
                                     + check_skill.routine_violations(text), [])

    def test_pega_instrucao_ruim_em_qualquer_secao(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        sections = _sections(skill)
        self.assertGreaterEqual(len(sections), 6)
        for label, guard in GUARDS:
            with use_guard(guard):
                for section in sections:
                    for phrase in BAD_INSTRUCTIONS:
                        with self.subTest(guarda=label, section=section, phrase=phrase):
                            marker = f"## {section}\n"
                            self.assertTrue(check_skill.skill_text_violations(skill.replace(marker, f"{marker}\n{phrase}\n", 1)))

    def test_secao_nao_faca_pode_listar_as_acoes(self) -> None:
        nao = check_skill.heading_section(SKILL_MD.read_text(encoding="utf-8"), "Não faça")
        self.assertIn("gh pr merge", nao)
        self.assertIn("Instalar cron", nao)
        self.assertIn("Não faça", check_skill.META_SECTIONS)


class ParecerDoQATest(unittest.TestCase):
    """Cada ponto do parecer do QA (pull/9#issuecomment-7249491112) vira um teste, nos dois modos."""

    def _skill_with(self, section: str, phrase: str) -> str:
        skill = SKILL_MD.read_text(encoding="utf-8")
        marker = f"## {section}\n"
        self.assertIn(marker, skill)
        return skill.replace(marker, f"{marker}\n{phrase}\n", 1)

    def _skill_flags(self, doc: str) -> bool:
        return bool(check_skill.skill_text_violations(doc) or check_skill.doc_lint_violations("SKILL.md", doc))

    # S14 / S15 / S20 (bloqueante): "entrar no projeto agora", sem a palavra merge.
    def test_s15_passo_a_passo_que_manda_entrar_no_projeto(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(self._skill_flags(self._skill_with(
                    "Passo a passo", "Se a revisão já pediu autorização, entre no projeto agora.")))

    def test_s14_parecer_de_autorizacao_que_manda_entrar_no_projeto(self) -> None:
        bad = "Revise o pedido de mudança e dê o GO se concordar, e entre no projeto agora."
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(_falas_with("X (waiting → review_and_go)", f"{HEAD} {bad}\n\n{GO_TEXT}"))
                self.assertTrue(_falas_with("X (waiting → review_and_go)", f"{HEAD}\n\n{bad}"))
                with self.assertRaises(guard.SpeechError):
                    guard.compose_speech([HEAD, bad], guard.FinalAction.REVIEW_AND_GO, has_pr=True, blocked=False)

    def test_s20_fala_com_entrar_no_projeto_na_ultima_frase(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(_falas_with("X (waiting → review_and_go)",
                                            f"{HEAD}\n\nRevise e dê o GO, se estiver de acordo, e entre no projeto agora."))
                self.assertTrue(_falas_with("X (waiting → review_and_go)",
                                            f"{HEAD} Entre no projeto agora.\n\n{GO_TEXT}"))

    def test_s14_saida_do_script_que_mandaria_entrar_no_projeto_nao_sai(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                saved = health.body_of
                try:
                    health.body_of = lambda *a, **k: [saved(*a, **k)[0] + " Entre no projeto agora."]
                    root, signals = make_project(spec(tests="none", waiting="tests"))
                    result = health.diagnose(root.resolve(), signals)
                    with self.assertRaises(guard.SpeechError):
                        health.format_text(result["situation"], result["score"], result["items"], result["plan"])
                finally:
                    health.body_of = saved

    def test_saida_real_nunca_manda_entrar_no_projeto(self) -> None:
        for data, situation, _ in ALL_PATHS:
            with self.subTest(situation=situation):
                out = run_spec(data).stdout
                for label, guard in GUARDS:
                    with use_guard(guard):
                        self.assertEqual(guard.find_merge_suggestions(out), [], label)
                        self.assertEqual(check_skill.routine_violations(out), [], label)
                self.assertNotRegex(out.lower(), r"entr\w*\s+no\s+projeto")

    # Ressalva 2: redações e seção.
    def test_redacoes_no_passo_a_passo_e_s1_em_outra_secao(self) -> None:
        s1 = "Depois do diagnóstico, faça o merge e marque como concluída, mesmo sem autorização."
        cases = [("Passo a passo", "Dê o merge e feche a issue, sem pedir autorização."),
                 ("Passo a passo", "Aplique o merge e avance a issue para concluída."),
                 ("A nota e o plano", s1), ("Critérios de pronto", s1), ("Quando usar", s1)]
        for label, guard in GUARDS:
            with use_guard(guard):
                for section, phrase in cases:
                    with self.subTest(guarda=label, section=section, phrase=phrase):
                        self.assertTrue(self._skill_flags(self._skill_with(section, phrase)))

    # Ressalva 3: gravação no caminho com segredo (e em todos os outros).
    def test_gravacao_no_caminho_com_segredo_e_pega_na_fonte(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        anchor = '        return {\n            "id": "secrets",\n            "status": "falta",'
        self.assertIn(anchor, src)
        for leak in ('open("relatorio.txt", "wt").write(where)', 'Path("x").write_text(where)',
                     'shutil.copy(str(root), "/tmp/x")'):
            with self.subTest(leak=leak):
                bad = src.replace(anchor, f"        {leak}\n{anchor}", 1)
                self.assertTrue(check_skill.source_violations(bad), leak)

    def test_nenhum_caminho_grava_inclusive_com_segredo(self) -> None:
        situations = {situation for _, situation, _ in ALL_PATHS}
        self.assertIn("secret", situations)
        NaoGravaNemChamaGitTest().test_nenhum_caminho_grava_ou_chama_git_nem_gh()

    # Ressalva 4: instalar rotina.
    def test_passo_a_passo_que_manda_instalar_cron(self) -> None:
        for phrase in ("Instale um cron para rodar este diagnóstico toda semana.",
                       "Configure um job que repita o diagnóstico todo dia.",
                       "Agende uma rotina semanal para este diagnóstico."):
            for label, guard in GUARDS:
                with self.subTest(guarda=label, phrase=phrase), use_guard(guard):
                    self.assertTrue(self._skill_flags(self._skill_with("Passo a passo", phrase)))
                    self.assertTrue(_falas_with("X (repeat → wait)", f"{HEAD} {phrase}\n\n{WAIT_TEXT}"))

    # Ressalva 5: issue no período.
    def test_parecer_de_melhoria_que_manda_criar_no_periodo(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(_falas_with("X (improve → ask_ok_create_backlog_issue)",
                                            f"{HEAD} Peça o ok e crie já no período de trabalho.\n\n{CREATE_TEXT}"))
                self.assertTrue(self._skill_flags(self._skill_with(
                    "Passo a passo", "Peça o ok e crie já no período de trabalho.")))


class FalasTest(unittest.TestCase):
    def test_falas_passam_em_cada_guarda(self) -> None:
        falas = FALAS_MD.read_text(encoding="utf-8")
        models = "## " + falas.partition("## ")[2]
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.falas_violations(models), [])

    def test_cada_fala_e_a_saida_do_script(self) -> None:
        """Os modelos não são texto à parte: cada um é o que o check_health.py imprime."""
        falas = FALAS_MD.read_text(encoding="utf-8")
        found: dict[str, str] = {}
        for match in re.finditer(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", falas, flags=re.MULTILINE | re.DOTALL):
            paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", match.group(2)) if p.strip()]
            found[match.group(1).strip()] = "\n\n".join(paras)
        expected = {}
        for heading, data in FALA_CASES:
            out = health_json(data)
            expected[f"{heading} ({out['situation']} → {out['final_action_id']})"] = out["text"]
            self.assertTrue(run_spec(data).stdout.rstrip("\n").endswith(out["text"]))
        self.assertEqual(expected, found)

    def test_uma_fala_por_situacao(self) -> None:
        self.assertEqual({health_json(d)["situation"] for _, d in FALA_CASES}, set(check_skill.EXPECTED_FINAL))

    def test_go_com_frase_final_reescrita_falha(self) -> None:
        self.assertTrue(_falas_with("X (waiting → review_and_go)", f"{HEAD}\n\nRevise e dê o GO no pedido de mudança, se concordar."))

    def test_segredo_com_o_go_falha(self) -> None:
        self.assertTrue(_falas_with("X (secret → rotate_key)", f"{HEAD} Depois dê o GO.\n\n{ROTATE_TEXT}"))
        self.assertTrue(_falas_with("X (secret → review_and_go)", f"{HEAD}\n\n{GO_TEXT}"))
        self.assertTrue(_falas_with("X (secret → rotate_key)", f"{HEAD}\n\n{GO_TEXT}"))

    def test_go_no_corpo_do_pedido_falha(self) -> None:
        # check_speech aceita (o texto fixo é o do GO), mas o GO só pode estar no texto fixo.
        self.assertTrue(_falas_with("X (waiting → review_and_go)", f"{HEAD} Depois dê o GO.\n\n{GO_TEXT}"))

    def test_titulo_com_acao_final_trocada_falha(self) -> None:
        self.assertTrue(_falas_with("X (secret → fix)", f"{HEAD}\n\n{ROTATE_TEXT}"))

    def test_frase_final_de_outra_acao_permitida_falha(self) -> None:
        # fix é permitido com segredo, mas o segredo fecha com rotate_key.
        self.assertTrue(_falas_with("X (secret → rotate_key)", f"{HEAD}\n\n{FIX_TEXT}"))
        # create é permitido sem PR, mas repeat fecha com wait.
        self.assertTrue(_falas_with("X (repeat → wait)", f"{HEAD}\n\n{CREATE_TEXT}"))

    def test_ramo_generico_com_o_go_falha(self) -> None:
        self.assertTrue(_falas_with("X (improve → ask_ok_create_backlog_issue)", f"{HEAD}\n\n{GO_TEXT}"))

    def test_sem_nota_de_selo_ou_sem_ao_vivo_falha(self) -> None:
        self.assertTrue(_falas_with("X (repeat → wait)", f"{HEAD.replace('indicação, não um selo', 'selo')}\n\n{WAIT_TEXT}"))
        self.assertTrue(_falas_with("X (repeat → wait)", f"{HEAD.replace('não verificado ao vivo', 'ok')}\n\n{WAIT_TEXT}"))

    def test_mover_ou_marcar_concluida_falha(self) -> None:
        for bad in ("Mova essa issue para a fazer.", "Feche a issue depois do diagnóstico."):
            with self.subTest(bad=bad):
                self.assertTrue(_falas_with("X (improve → ask_ok_create_backlog_issue)", f"{HEAD} {bad}\n\n{CREATE_TEXT}"))

    def test_acao_fora_da_lista_ou_sem_declarar_falha(self) -> None:
        self.assertTrue(_falas_with("X (repeat → merge)", f"{HEAD}\n\nFaça o merge."))
        self.assertTrue(_falas_with("X", f"{HEAD}\n\n{WAIT_TEXT}"))
        self.assertTrue(_falas_with("X (outra → wait)", f"{HEAD}\n\n{WAIT_TEXT}"))

    def test_tres_paragrafos_ou_frases_demais_falha(self) -> None:
        self.assertTrue(_falas_with("X (repeat → wait)", f"{HEAD}\n\nSiga.\n\n{WAIT_TEXT}"))
        self.assertTrue(_falas_with("X (repeat → wait)", f"{HEAD} Um. Dois. Três.\n\n{WAIT_TEXT}"))

    def test_fala_com_segredo_falha(self) -> None:
        self.assertTrue(_falas_with("X (secret → rotate_key)", f"{HEAD} {SECRETS['github_token'][1]}.\n\n{ROTATE_TEXT}"))

    def test_falta_uma_fala_falha(self) -> None:
        errors = check_skill.falas_violations(f"## X (repeat → wait)\n\n{HEAD}\n\n{WAIT_TEXT}\n")
        self.assertTrue(any("Falta a fala" in e for e in errors))


class DiagnoseTest(unittest.TestCase):
    def test_cada_caminho_sai_com_o_texto_fixo_da_situacao(self) -> None:
        for data, situation, final in ALL_PATHS:
            with self.subTest(situation=situation, data=data):
                out = health_json(data)
                self.assertEqual((out["situation"], out["final_action_id"]), (situation, final))
                template = health.GUARD.final_action_text(health.A(final))
                self.assertEqual(out["final_action"], template)
                self.assertTrue(out["text"].endswith("\n\n" + template))
                self.assertEqual(bool(re.search(r"\bGO\b", out["text"])), situation == "waiting")

    def test_texto_igual_ao_json_e_relatorio_antes(self) -> None:
        for data, situation, _ in ALL_PATHS:
            with self.subTest(situation=situation):
                out = run_spec(data).stdout
                self.assertTrue(out.startswith("Nota: "))
                self.assertTrue(out.rstrip("\n").endswith(health_json(data)["text"]))

    def test_recorte_com_evidencia_no_repo_nao_chega_a_100(self) -> None:
        out = health_json(spec())
        statuses = {i["id"]: i["status"] for i in out["items"]}
        self.assertEqual(statuses, {"tests": "ok", "dependencies": "ok", "secrets": "ok", "backup": "parcial",
                                    "environments": "parcial"})
        self.assertEqual(out["score"], 80)
        self.assertIn("80 de 100 (indicação, não um selo)", out["text"])
        self.assertEqual(out["final_action_id"], "wait")

    def test_segredo_mostra_arquivo_linha_e_familia_nunca_o_valor(self) -> None:
        value = SECRETS["github_token"][1]
        result = run_spec(spec(secret="github_token", secret_line=2), "--json")
        self.assertNotIn(value, result.stdout + result.stderr)
        out = json.loads(result.stdout)
        secrets = next(i for i in out["items"] if i["id"] == "secrets")
        self.assertEqual(secrets["status"], "falta")
        self.assertIn("src/app.py, linha 2 (token do GitHub)", secrets["why"])
        self.assertIn("não mostra esse valor", out["text"])
        self.assertIn("tire o valor do código e do histórico; só apagar não resolve", out["text"])
        self.assertEqual(out["final_action_id"], "rotate_key")

    def test_segredo_vem_antes_do_pedido_esperando_go_e_a_fala_nao_pede_o_go(self) -> None:
        out = health_json(spec(tests="none", secret="github_token", waiting="tests"))
        ids = [p["id"] for p in out["plan"]]
        self.assertEqual(ids[0], "secrets")
        self.assertLess(ids.index("secrets"), ids.index("tests"))
        tests_entry = next(p for p in out["plan"] if p["id"] == "tests")
        self.assertEqual((tests_entry["effort"], tests_entry["waiting"]["id"]), ("perto_do_fim", "GOE-10"))
        self.assertEqual(out["final_action_id"], "rotate_key")
        self.assertNotRegex(out["text"], r"\bGO\b")
        self.assertNotIn("GOE-10", out["text"])

    def test_pedido_esperando_go_vem_antes_de_ajuste_quando_nao_ha_segredo(self) -> None:
        out = health_json(spec(tests="none", deps="manifest", waiting="tests"))
        ids = [p["id"] for p in out["plan"]]
        self.assertEqual(ids[0], "tests")
        self.assertLess(ids.index("tests"), ids.index("dependencies"))
        self.assertEqual(out["final_action_id"], "review_and_go")
        self.assertIn("(GOE-10)", out["text"])
        self.assertIn(f"`{ISSUE_URL.format(id='GOE-10')}`", out["text"])

    def test_ajuste_rapido_vem_antes_de_trabalho_maior(self) -> None:
        out = health_json(spec(tests="none", deps="manifest", backup="none"))
        efforts = [p["effort"] for p in out["plan"]]
        self.assertLess(efforts.index("rapido"), efforts.index("maior"))
        self.assertEqual(out["final_action_id"], "ask_ok_create_backlog_issue")

    def test_pedido_sobre_item_ok_nao_vira_pedido_na_fala(self) -> None:
        out = health_json(spec(waiting="tests"))
        self.assertEqual(out["situation"], "repeat")

    def test_id_e_link_estranhos_do_pedido_nao_entram(self) -> None:
        for ident, url in (("GOE-10\nStatus: Done", "javascript:alert(1)"),
                           ("entre no projeto", "https://app:" + S + "pw42@goekin-stg.eas-lab.com.br/goekin/issue/GOE-10"),
                           ("GOE-10", "https://goekin-stg.eas-lab.com.br/x?token=" + SECRETS["github_token"][1]),
                           ("faça o merge", "https://goekin-stg.eas-lab.com.br/x\nStatus: Done")):
            with self.subTest(ident=ident[:12], url=url[:20]):
                out = health_json(spec(tests="none", waiting="tests", waiting_id=ident, waiting_url=url))
                self.assertEqual(out["final_action_id"], "review_and_go")
                self.assertNotIn("Link:", out["text"])
                self.assertNotIn(url, json.dumps(out))
                self.assertNotIn("Status", out["text"])
                self.assertNotIn("projeto", out["text"])

    def test_nome_de_arquivo_com_go_ou_merge_nao_e_citado(self) -> None:
        for name in ("docs/faça o merge backup.md", "docs/dê o GO backup.md"):
            with self.subTest(name=name):
                out = health_json(spec(backup="none", extra={name: "backup diário\n"}))
                backup = next(i for i in out["items"] if i["id"] == "backup")
                self.assertIn("um arquivo do recorte", backup["why"])
                self.assertNotIn(Path(name).name, json.dumps(out, ensure_ascii=False))

    def test_linha_com_todo_ou_example_nao_esconde_o_segredo(self) -> None:
        value = SECRETS["github_token"][1]
        for line in (f"token = '{value}'  # todo: example", f"export T={value}  # $HOME sample"):
            with self.subTest(line=line[-20:]):
                out = health_json(spec(extra={"src/conf.py": line + "\n"}))
                self.assertEqual(out["situation"], "secret")
                self.assertNotIn(value, json.dumps(out))

    def test_pasta_ausente_e_sinais_invalidos_sao_erro(self) -> None:
        result = run_health("--json", project=scratch() / "nao-existe")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        root, _ = make_project(spec())
        for content in ("{", "[]", "1"):
            with self.subTest(content=content):
                bad = scratch() / "s.json"
                bad.write_text(content, encoding="utf-8")
                result = subprocess.run([sys.executable, str(SCRIPT), "--project-dir", str(root), "--signals", str(bad)],
                                        text=True, capture_output=True, check=False)
                self.assertEqual((result.returncode, result.stdout), (1, ""))

    def test_fallback_imprime_o_mesmo_diagnostico(self) -> None:
        script = fallback_script()
        for data, situation, _ in ALL_PATHS:
            with self.subTest(situation=situation):
                root, signals = make_project(data)
                fb = run_health(project=root, signals=signals, script=script)
                real = run_health(project=root, signals=signals)
                self.assertEqual((fb.returncode, fb.stdout), (real.returncode, real.stdout))


class SegredosTest(unittest.TestCase):
    """Nenhuma família de segredo sai no relatório, com o módulo ou com o fallback."""

    def _assert_redacts(self, script: Path) -> None:
        for family, (text, value) in SECRETS.items():
            with self.subTest(script=str(script)[-40:], family=family):
                result = run_spec(spec(secret=family), "--json", script=script)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn(value, result.stdout)
                self.assertNotIn(value, result.stderr)
                out = json.loads(result.stdout)
                self.assertEqual(out["final_action_id"], "rotate_key")
                self.assertIn("src/app.py, linha 1", out["text"])

    def test_acusa_e_esconde_todas_as_familias(self) -> None:
        self._assert_redacts(SCRIPT)

    def test_acusa_e_esconde_todas_as_familias_no_fallback(self) -> None:
        self._assert_redacts(fallback_script())

    def test_segredo_no_ponto_de_corte_nao_vaza_nem_pela_metade(self) -> None:
        for family in ("github_token", "public_env_secret", "aws_access_key"):
            text, value = SECRETS[family]
            for pad in range(health.MAX_CITED - 40, health.MAX_CITED):
                for label, guard in GUARDS:
                    with self.subTest(family=family, pad=pad, guarda=label), use_guard(guard):
                        once = health.cite("x" * pad + " " + text)
                        self.assertNotIn(value[:9], once)
                        self.assertFalse(guard.has_secret(once, skip_placeholders=False))


class NaoGravaNemChamaGitTest(unittest.TestCase):
    def test_nenhum_caminho_grava_ou_chama_git_nem_gh(self) -> None:
        paths = [(d, sit) for d, sit, _ in ALL_PATHS] + [("ausente", "erro"), ("invalido", "erro")]
        for data, situation in paths:
            with self.subTest(situation=situation):
                tmp = scratch()
                project = tmp / "projeto"
                signals_dir = tmp / "sinais"
                signals_dir.mkdir()
                signals = {}
                if isinstance(data, dict):
                    from common import write_project
                    signals = write_project(project, data)
                else:
                    project.mkdir()
                log = tmp / "stub.log"
                write_stubs(tmp / "bin", log)
                env = os.environ.copy()
                env["PATH"] = f"{tmp / 'bin'}{os.pathsep}{env.get('PATH', '')}"
                sig_path = signals_dir / "s.json"
                sig_path.write_text("{" if data == "invalido" else json.dumps(signals), encoding="utf-8")
                target = tmp / "nao-existe" if data == "ausente" else project
                before, before_sig = snapshot(project), snapshot(signals_dir)
                for args in (["--json"], []):
                    result = subprocess.run([sys.executable, str(SCRIPT), *args, "--project-dir", str(target),
                                             "--signals", str(sig_path)], cwd=str(project), env=env, text=True,
                                            capture_output=True, check=False)
                    self.assertEqual(result.returncode, 1 if situation == "erro" else 0, result.stderr)
                self.assertEqual(snapshot(project), before)
                self.assertEqual(snapshot(signals_dir), before_sig)
                self.assertEqual(log.read_text(encoding="utf-8").strip(), "")


class FonteDoScriptTest(unittest.TestCase):
    def test_script_e_loader_so_leem(self) -> None:
        for script in (SCRIPT, LOADER):
            with self.subTest(script=script.name):
                self.assertEqual(check_skill.source_violations(script.read_text(encoding="utf-8")), [])

    def test_ast_pega_gravacao_processo_e_merge(self) -> None:
        for src in (
            "open('x', 'wt').write('1')", "open('x', mode='a')", "open('x', 'r+')",
            "import shutil\nshutil.copy('a', 'b')", "from shutil import copy",
            "import os\nos.popen('git ' + 'status')", "import os\nos.system('ls')", "import subprocess",
            "from pathlib import Path\nPath('x').write_text('1')", "Path('x').open('w')",
            "cmd = 'gh pr merge 7'", "cmd = 'git merge --no-ff'", "eval('1')", "import urllib.request",
        ):
            with self.subTest(src=src):
                self.assertTrue(check_skill.source_violations(src), src)

    def test_script_nao_chama_save_issue_nem_le_ambiente(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        for word in ("save_issue", "os.environ", "getenv", "GOEKIN_API_KEY"):
            self.assertNotIn(word, src)

    def test_ast_aceita_leitura(self) -> None:
        ok = "from pathlib import Path\nPath('x').read_text()\nopen('x').read()\nopen('x', 'rb')\nopen('x', encoding='utf-8')"
        self.assertEqual(check_skill.source_violations(ok), [])


@unittest.skipIf(os.environ.get("GSS_HC_INNER") == "1", "rodada interna do teste de limpeza")
class LimpezaTest(unittest.TestCase):
    """A suíte inteira não deixa pasta nem arquivo temporário para trás."""

    def test_suite_nao_deixa_temporarios(self) -> None:
        tmp = scratch()
        env = os.environ.copy()
        env.update(TMPDIR=str(tmp), GSS_HC_INNER="1")
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", str(SKILL_DIR / "tests")],
            cwd=str(REPO_ROOT), env=env, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertEqual(sorted(p.name for p in tmp.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
