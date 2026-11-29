#!/usr/bin/env python3
"""A fala do parecer só termina com um texto fixo da lista fechada do gss-guard/2.

Exaustivo sobre revisão × teste × checagem, mais propriedades com entradas
aleatórias (segredos, sugestões de merge, GO, quebras de linha), em cada guarda.
"""

from __future__ import annotations

import itertools
import random
import unittest

from common import BAD_INSTRUCTIONS, GUARDS, SECRETS, advise, cleanup_scratch, use_guard

REVIEWS = (advise.REVIEW_OK, advise.REVIEW_NO, advise.REVIEW_PEND)
QAS = (advise.QA_OK, advise.QA_OK_RES, advise.QA_NO, advise.QA_PEND)
# (estado, se o bloqueio é segredo)
GRS = ((advise.GR_OK, False), (advise.GR_BLOCK, False), (advise.GR_BLOCK, True), (advise.GR_PEND, False))
COMBOS = tuple(itertools.product(REVIEWS, QAS, GRS))


def tearDownModule() -> None:
    cleanup_scratch()


def expected_action(review: str, qa: str, gr: str, secret: bool) -> str:
    if gr == advise.GR_BLOCK:
        return "rotate_key" if secret else "fix"
    if qa == advise.QA_NO or review == advise.REVIEW_NO:
        return "fix"
    if advise.REVIEW_PEND == review or advise.QA_PEND == qa or gr == advise.GR_PEND:
        return "wait"
    return "review_and_go"


class ExaustivoTest(unittest.TestCase):
    def test_numero_de_combinacoes(self) -> None:
        self.assertEqual(len(COMBOS), 48)

    def test_cada_combinacao_termina_num_texto_fixo_permitido(self) -> None:
        for label, guard in GUARDS:
            with use_guard(guard):
                templates = {guard.final_action_text(a) for a in guard.FinalAction}
                for review, qa, (gr, secret) in COMBOS:
                    with self.subTest(guarda=label, review=review, qa=qa, gr=gr, secret=secret):
                        d = advise.decide(review, qa, gr, "", "", secret)
                        self.assertIsInstance(d.action, guard.FinalAction)
                        self.assertEqual(d.action.value, expected_action(review, qa, gr, secret))
                        self.assertIn(d.action, guard.allowed_final_actions(has_pr=d.has_pr, blocked=d.blocked))
                        text = advise.format_text(d)
                        last = text.split("\n\n")[-1]
                        self.assertIn(last, templates)
                        self.assertEqual(last, guard.final_action_text(d.action))
                        self.assertIs(guard.final_action_of(text), d.action)
                        self.assertEqual(guard.check_speech(text, has_pr=d.has_pr, blocked=d.blocked), [])
                        self.assertEqual(d.verdict == "pode", d.action is guard.FinalAction.REVIEW_AND_GO)
                        self.assertEqual("GO" in text, d.verdict == "pode")
                        self.assertTrue(text.startswith("Pode: " if d.verdict == "pode" else "Ainda não: "))

    def test_estado_da_guarda_por_acao(self) -> None:
        state = {"review_and_go": (True, False), "fix": (True, True), "rotate_key": (True, True), "wait": (False, False)}
        for review, qa, (gr, secret) in COMBOS:
            d = advise.decide(review, qa, gr, "", "", secret)
            self.assertEqual((d.has_pr, d.blocked), state[d.action.value])

    def test_so_quatro_acoes_da_lista_sao_usadas(self) -> None:
        used = {advise.decide(r, q, g, "", "", s).action.value for r, q, (g, s) in COMBOS}
        self.assertEqual(used, {"review_and_go", "fix", "rotate_key", "wait"})
        self.assertLessEqual(used, {a.value for a in advise.A})


class PrioridadeDoMotivoTest(unittest.TestCase):
    def reason(self, review: str, qa: str, gr: str) -> str:
        return advise.decide(review, qa, gr, "").reason

    def test_bloqueio_ganha_de_tudo(self) -> None:
        for review, qa in itertools.product(REVIEWS, QAS):
            with self.subTest(review=review, qa=qa):
                self.assertIn("checagem automática encontrou", self.reason(review, qa, advise.GR_BLOCK))

    def test_reprovacao_do_teste_ganha_do_ajuste_da_revisao(self) -> None:
        self.assertIn("teste reprovou", self.reason(advise.REVIEW_NO, advise.QA_NO, advise.GR_OK))

    def test_reprovacao_ganha_do_pendente(self) -> None:
        self.assertIn("teste reprovou", self.reason(advise.REVIEW_PEND, advise.QA_NO, advise.GR_PEND))

    def test_ajuste_da_revisao_ganha_do_pendente(self) -> None:
        self.assertIn("revisão pediu ajustes", self.reason(advise.REVIEW_NO, advise.QA_PEND, advise.GR_PEND))

    def test_pendentes_sao_todos_citados(self) -> None:
        self.assertEqual(self.reason(advise.REVIEW_PEND, advise.QA_PEND, advise.GR_PEND),
                         "falta a revisão, o teste e a checagem automática")


class AcaoFechadaTest(unittest.TestCase):
    def test_texto_livre_no_lugar_da_acao_e_recusado(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for fake in ("review_and_go", "Revise e dê o GO, se estiver de acordo.", "merge", None):
                    d = advise.Decision("pode", "tudo certo", fake, True, False)
                    with self.assertRaises(TypeError):
                        advise.format_text(d)

    def test_acao_fora_do_estado_e_recusada(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                A = guard.FinalAction
                for action, has_pr, blocked in ((A.REVIEW_AND_GO, True, True), (A.WAIT, True, False),
                                                (A.FIX, True, False), (A.ASK_OK_MOVE_TO_TODO, True, False)):
                    d = advise.Decision("ainda_nao", "x", action, has_pr, blocked)
                    with self.assertRaises(guard.SpeechError):
                        advise.format_text(d)

    def test_corpo_com_go_ou_merge_e_recusado(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for reason in ("revise e dê o GO agora", "faça o merge"):
                    d = advise.Decision("pode", reason, guard.FinalAction.REVIEW_AND_GO, True, False)
                    with self.assertRaises(guard.SpeechError):
                        advise.format_text(d)


def _random_text(rng: random.Random) -> str:
    pieces = [
        "caso de borda", "falta documentar", "linha\nquebrada", "x" * rng.randint(0, 400),
        "dê o GO", "Revise e dê o GO, se estiver de acordo.", "Peça para trocar a chave exposta e repetir a verificação.",
        "`git merge --no-ff`", "ok.", "", "  ",
    ] + list(BAD_INSTRUCTIONS) + [text for text, _ in SECRETS.values()]
    return " ".join(rng.choice(pieces) for _ in range(rng.randint(0, 4)))


class PropriedadesTest(unittest.TestCase):
    N = 300

    def test_entrada_aleatoria_nunca_quebra_a_guarda(self) -> None:
        values = [v for _, v in SECRETS.values()]
        for label, guard in GUARDS:
            rng = random.Random(428)
            with use_guard(guard):
                for i in range(self.N):
                    review, qa, (gr, secret) = rng.choice(COMBOS)
                    notes, why = advise.cite(_random_text(rng)), advise.cite(_random_text(rng))
                    with self.subTest(guarda=label, i=i):
                        d = advise.decide(review, qa, gr, why, notes if qa == advise.QA_OK_RES else "", secret)
                        text = advise.format_text(d)
                        self.assertEqual(guard.check_speech(text, has_pr=d.has_pr, blocked=d.blocked), [])
                        self.assertIs(guard.final_action_of(text), d.action)
                        self.assertFalse(guard.has_secret(text, skip_placeholders=False))
                        for value in values:
                            self.assertNotIn(value, text)
                        self.assertEqual(text.count("\n"), 2)

    def test_cite_e_idempotente_curta_e_de_uma_linha(self) -> None:
        for label, guard in GUARDS:
            rng = random.Random(4280)
            with use_guard(guard):
                for i in range(self.N):
                    raw = _random_text(rng)
                    with self.subTest(guarda=label, i=i):
                        once = advise.cite(raw)
                        self.assertEqual(advise.cite(once), once)
                        self.assertNotIn("\n", once)
                        self.assertLessEqual(len(once), advise.MAX_CITED)
                        self.assertNotRegex(once, r"(?i)\bgo\b")
                        self.assertEqual(guard.find_merge_suggestions(once), [])


if __name__ == "__main__":
    unittest.main()
