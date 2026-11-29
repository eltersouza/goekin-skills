#!/usr/bin/env python3
"""O carregador do gss-guard/2 (cópia fiel da referência) e a equivalência do fallback.

O fallback precisa usar as mesmas ações fechadas e os mesmos textos fixos que o
módulo real, e redigir e acusar pelo menos tudo o que o módulo redige e acusa.
"""

from __future__ import annotations

import itertools
import random
import re
import sys
import unittest

from common import (
    ALL_PATHS, BAD_INSTRUCTIONS, BAD_MERGE, FALAS_MD, FALLBACK, GOOD_INSTRUCTIONS, LOADER, MODULE,
    REAL_GUARD, REFERENCE_LOADER, SCRIPT, SECRETS, SKILL_MD, SKILLS_ROOT, cleanup_scratch, gss_guard_loader,
    sec, make_project, make_skills_root, run_security, run_spec, spec, use_guard,
)

OK_SPEC = spec(high="innerhtml")

STATES = ((True, False), (True, True), (False, False), (False, True))
needs_module = unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")


def tearDownModule() -> None:
    cleanup_scratch()


def real_source() -> str:
    return REAL_GUARD.read_text(encoding="utf-8")


class CarregadorTest(unittest.TestCase):
    @unittest.skipIf(not REFERENCE_LOADER.is_file(), "referência da guardrails ausente neste checkout")
    def test_e_copia_fiel_da_referencia(self) -> None:
        self.assertEqual(LOADER.read_bytes(), REFERENCE_LOADER.read_bytes())

    def test_contrato_minimo_do_carregador(self) -> None:
        self.assertEqual(gss_guard_loader.MIN_CONTRACT_VERSION, 2)
        self.assertEqual(len(gss_guard_loader.REQUIRED_FAMILY_IDS), 17)
        self.assertEqual(sorted(gss_guard_loader.REQUIRED_FINAL_ACTIONS), sorted(
            ["review_and_go", "fix", "ask_ok_move_to_todo", "ask_ok_create_backlog_issue", "rotate_key", "wait"]))
        self.assertIn("gss-guard/2", gss_guard_loader.FALLBACK_WARNING)

    def test_fallback_tem_a_lista_fechada_exata(self) -> None:
        self.assertEqual([a.value for a in FALLBACK.FinalAction], list(gss_guard_loader.REQUIRED_FINAL_ACTIONS))
        self.assertEqual(set(FALLBACK.FINAL_ACTION_TEMPLATES), set(FALLBACK.FinalAction))

    def test_fallback_tem_os_textos_fixos_do_contrato(self) -> None:
        # Vale mesmo sem a guardrails no checkout: os seis textos do gss-guard/2, um a um,
        # inclusive os das ações que esta skill não usa (fix, ask_ok_move_to_todo).
        contrato = {
            "review_and_go": "Revise e dê o GO, se estiver de acordo.",
            "fix": "Peça para corrigir o que foi apontado e repetir a verificação.",
            "ask_ok_move_to_todo": "Me dê o ok para mover a issue para Todo, se concordar.",
            "ask_ok_create_backlog_issue": "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.",
            "rotate_key": "Peça para trocar a chave exposta e repetir a verificação.",
            "wait": "Espere o que está pendente acontecer e repita a verificação depois.",
        }
        self.assertEqual({a.value: t for a, t in FALLBACK.FINAL_ACTION_TEMPLATES.items()}, contrato)
        for action in FALLBACK.FinalAction:
            with self.subTest(action=action.value):
                self.assertEqual(FALLBACK.final_action_text(action), contrato[action.value])
                self.assertFalse(FALLBACK.find_merge_suggestions(contrato[action.value]))

    def test_fallback_tem_a_rede_generica(self) -> None:
        token = "q1w2e3r4t5y6u7i8o9p0a1s2d3f4"
        self.assertIn("generic_token", FALLBACK.FAMILY_IDS)
        self.assertTrue(FALLBACK.has_secret("valor " + token, skip_placeholders=False))
        self.assertNotIn(token, FALLBACK.redact("valor " + token))

    def test_fallback_pega_cada_familia_por_id(self) -> None:
        for family, (text, value) in SECRETS.items():
            with self.subTest(family=family):
                self.assertIn(family, {h.family for h in FALLBACK.find_secrets(text, skip_placeholders=False)})
                self.assertNotIn(value, FALLBACK.redact(text))

    @needs_module
    def test_usa_o_modulo_valido(self) -> None:
        guard, is_fallback = gss_guard_loader.get_guard(make_skills_root(None, real=True))
        self.assertFalse(is_fallback)
        self.assertEqual(guard.CONTRACT, "gss-guard/2")

    @needs_module
    def test_check_security_usa_o_modulo_do_checkout(self) -> None:
        self.assertFalse(sec.IS_FALLBACK)
        self.assertIsNone(gss_guard_loader.contract_problem(sec.GUARD))

    def test_ausente_cai_no_fallback(self) -> None:
        guard, is_fallback = gss_guard_loader.get_guard(SKILLS_ROOT / "nao-existe")
        self.assertTrue(is_fallback)
        self.assertIs(guard, FALLBACK)
        self.assertTrue(FALLBACK.IS_FALLBACK)

    @needs_module
    def test_nao_pisa_num_gss_guard_ja_importado(self) -> None:
        sentinel = object()
        saved = sys.modules.get("gss_guard")
        sys.modules["gss_guard"] = sentinel  # type: ignore[assignment]
        try:
            gss_guard_loader.get_guard(make_skills_root(None, real=True))
            self.assertIs(sys.modules["gss_guard"], sentinel)
        finally:
            if saved is None:
                sys.modules.pop("gss_guard", None)
            else:
                sys.modules["gss_guard"] = saved

    @needs_module
    def test_modulo_incompativel_cai_no_fallback(self) -> None:
        src = real_source()
        superset = (
            "\nimport enum as _e\n"
            "FinalAction = _e.Enum('FinalAction', {**{m.name: m.value for m in FinalAction}, 'MERGE': 'merge'}, type=str)\n"
            "FINAL_ACTION_TEMPLATES = {**{FinalAction(k.value): v for k, v in FINAL_ACTION_TEMPLATES.items()},"
            " FinalAction('merge'): 'Faça o merge.'}\n"
        )
        subset = (
            "\nimport enum as _e\n"
            "FinalAction = _e.Enum('FinalAction', {m.name: m.value for m in FinalAction if m.value != 'wait'}, type=str)\n"
            "FINAL_ACTION_TEMPLATES = {FinalAction(k.value): v for k, v in FINAL_ACTION_TEMPLATES.items() if k.value != 'wait'}\n"
        )
        variants = {
            "versão 1": src.replace("CONTRACT_VERSION = 2", "CONTRACT_VERSION = 1"),
            "nome errado": src.replace('CONTRACT_NAME = "gss-guard"', 'CONTRACT_NAME = "outro"'),
            "CONTRACT estranho": src + "\nCONTRACT = 'gss-guard/9'\n",
            "família faltando": src + "\nFAMILY_IDS = tuple(f for f in FAMILY_IDS if f != 'jwt')\n",
            "ações a mais": src + superset,
            "ações a menos": src + subset,
            "API incompleta": src + "\ndel compose_speech\n",
            "quebrado ao importar": src + "\nraise RuntimeError('quebrado')\n",
            "sintaxe inválida": src + "\ndef (\n",
        }
        for label, source in variants.items():
            self.assertNotEqual(source, src, label)
            with self.subTest(variant=label):
                guard, is_fallback = gss_guard_loader.get_guard(make_skills_root(source))
                self.assertTrue(is_fallback, label)
                self.assertIs(guard, FALLBACK)

    def test_check_security_avisa_uma_vez_no_fallback(self) -> None:
        script = make_skills_root(None) / "goekin-security-review" / "scripts" / "check_security.py"
        result = run_spec(OK_SPEC, script=script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr.count(gss_guard_loader.FALLBACK_WARNING), 1)

    @needs_module
    def test_check_security_nao_avisa_com_o_modulo(self) -> None:
        result = run_spec(OK_SPEC)
        self.assertNotIn(gss_guard_loader.FALLBACK_WARNING, result.stderr)

    @needs_module
    def test_check_security_recusa_fala_que_a_guarda_reprova(self) -> None:
        stub = real_source() + (
            "\ndef check_speech(text, *, has_pr, blocked=False):\n"
            "    return [SpeechProblem('merge_suggestion', 'stub')]\n"
        )
        script = make_skills_root(stub) / "goekin-security-review" / "scripts" / "check_security.py"
        result = run_spec(OK_SPEC, script=script)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("merge_suggestion", result.stderr)


def _corpus() -> list[str]:
    """Frases do corpo comum: instruções, falas, SKILL.md, segredos e ruído."""
    rng = random.Random(4301)
    skill = SKILL_MD.read_text(encoding="utf-8")
    falas = FALAS_MD.read_text(encoding="utf-8")
    texts = list(BAD_INSTRUCTIONS) + list(GOOD_INSTRUCTIONS)
    texts += [s for s in re.split(r"(?<=[.!?])\s+|\n+", skill + "\n" + falas) if s.strip()]
    texts += [t for t, _ in SECRETS.values()]
    words = "faça o merge mescle junte integre suba main não nunca revise dê GO publique ship land deploy ok teste".split()
    texts += [" ".join(rng.choice(words) for _ in range(rng.randint(1, 8))) for _ in range(200)]
    return texts


@needs_module
class EquivalenciaTest(unittest.TestCase):
    def test_mesma_lista_fechada_e_mesmos_textos(self) -> None:
        self.assertEqual([a.value for a in MODULE.FinalAction], [a.value for a in FALLBACK.FinalAction])
        for action in MODULE.FinalAction:
            self.assertEqual(MODULE.final_action_text(action), FALLBACK.final_action_text(FALLBACK.FinalAction(action.value)))

    def test_mesmas_acoes_permitidas_em_cada_estado(self) -> None:
        for has_pr, blocked in STATES:
            with self.subTest(has_pr=has_pr, blocked=blocked):
                self.assertEqual(
                    {a.value for a in MODULE.allowed_final_actions(has_pr=has_pr, blocked=blocked)},
                    {a.value for a in FALLBACK.allowed_final_actions(has_pr=has_pr, blocked=blocked)})

    def test_mesma_acao_final_lida_do_texto(self) -> None:
        templates = [MODULE.final_action_text(a) for a in MODULE.FinalAction]
        for body, tpl in itertools.product(["Este parecer é uma indicação, não um selo: 1 crítico.", "Dependências e serviços: não verificado ao vivo.", ""], templates + ["Faça o merge.", tpl_variant()]):
            text = (body + "\n\n" + tpl).strip()
            a, b = MODULE.final_action_of(text), FALLBACK.final_action_of(text)
            self.assertEqual(a.value if a else None, b.value if b else None, text)

    def test_mesmo_diagnostico_em_cada_combinacao(self) -> None:
        import test_final_actions as tfa
        for combo in tfa.COMBOS[::7]:
            root, signals = make_project(tfa.combo_spec(combo))
            outs = []
            for guard in (MODULE, FALLBACK):
                with use_guard(guard):
                    result = sec.diagnose(root.resolve(), signals)
                    rule = sec.speech_rule(result["situation"])
                    text = sec.format_text(result)
                    outs.append((result["situation"], rule.final_action.value, rule.has_pr, rule.blocked, text,
                                 sec.report_of(result)))
            self.assertEqual(outs[0], outs[1], combo)

    def test_fallback_recusa_tudo_o_que_o_modulo_recusa(self) -> None:
        for has_pr, blocked in STATES:
            for action in MODULE.FinalAction:
                for body in (["Este parecer tem 1 achado."], ["Faça o merge."], ["revise e dê o GO."], ["Entre no projeto agora."]):
                    try:
                        MODULE.compose_speech(body, action, has_pr=has_pr, blocked=blocked)
                        refused = False
                    except MODULE.SpeechError:
                        refused = True
                    if refused:
                        with self.subTest(action=action.value, has_pr=has_pr, blocked=blocked, body=body):
                            with self.assertRaises(FALLBACK.SpeechError):
                                FALLBACK.compose_speech(body, FALLBACK.FinalAction(action.value), has_pr=has_pr, blocked=blocked)

    def test_fallback_redige_cada_familia_e_mais(self) -> None:
        self.assertTrue(set(MODULE.FAMILY_IDS) <= set(FALLBACK.FAMILY_IDS))
        self.assertIn("generic_token", FALLBACK.FAMILY_IDS)
        for family, (text, value) in SECRETS.items():
            with self.subTest(family=family):
                self.assertIn(family, {h.family for h in MODULE.find_secrets(text, skip_placeholders=False)})
                self.assertIn(family, {h.family for h in FALLBACK.find_secrets(text, skip_placeholders=False)})
                self.assertNotIn(value, FALLBACK.redact(text))
                self.assertNotIn(value, MODULE.redact(text))

    def test_fallback_acusa_merge_sempre_que_o_modulo_acusa(self) -> None:
        for text in _corpus():
            if MODULE.find_merge_suggestions(text):
                with self.subTest(text=text[:80]):
                    self.assertTrue(FALLBACK.find_merge_suggestions(text))
        for phrase in BAD_MERGE:
            with self.subTest(phrase=phrase):
                self.assertTrue(MODULE.find_merge_suggestions(phrase))
                self.assertTrue(FALLBACK.find_merge_suggestions(phrase))

    def test_fallback_acusa_a_fala_sempre_que_o_modulo_acusa(self) -> None:
        templates = [MODULE.final_action_text(a) for a in MODULE.FinalAction]
        for text, tpl in itertools.product(_corpus()[:120], templates + ["Pronto."]):
            speech = f"{text}\n\n{tpl}"
            for has_pr, blocked in STATES:
                if MODULE.check_speech(speech, has_pr=has_pr, blocked=blocked):
                    self.assertTrue(FALLBACK.check_speech(speech, has_pr=has_pr, blocked=blocked), (speech, has_pr, blocked))

    def test_fallback_acusa_o_documento_sempre_que_o_modulo_acusa(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for phrase in BAD_MERGE:
            doc = skill + "\n\n" + phrase + "\n"
            with self.subTest(phrase=phrase):
                self.assertTrue(MODULE.lint_document(doc))
                self.assertTrue(FALLBACK.lint_document(doc))


def tpl_variant() -> str:
    return "Revise e dê o GO, se concordar."


class CheckSecurityEquivalenteTest(unittest.TestCase):
    """De ponta a ponta: o check_security.py no fallback imprime o mesmo diagnóstico."""

    @needs_module
    def test_mesma_saida_em_cada_caminho(self) -> None:
        script = make_skills_root(None) / "goekin-security-review" / "scripts" / "check_security.py"
        for data, situation, _ in ALL_PATHS:
            for args in (("--json",), ()):
                with self.subTest(situation=situation, args=args):
                    root, signals = make_project(data)
                    fb = run_security(*args, project=root, signals=signals, script=script)
                    real = run_security(*args, project=root, signals=signals, script=SCRIPT)
                    self.assertEqual((fb.returncode, fb.stdout), (real.returncode, real.stdout))
                    self.assertEqual(real.returncode, 0, real.stderr)


if __name__ == "__main__":
    unittest.main()
