#!/usr/bin/env python3
"""A fala da próxima ação só termina com um texto fixo da lista fechada do gss-guard/2.

Exaustivo sobre todas as combinações de tipos de item no board (256 × com e sem
período), mais propriedades com boards aleatórios (segredos, sugestões de merge,
GO, quebras de linha, links e ids estranhos), em cada guarda.
"""

from __future__ import annotations

import itertools
import random
import re
import unittest

from common import BAD_INSTRUCTIONS, GUARDS, SECRETS, advise, board, check_skill, cleanup_scratch, issue, use_guard

# Os tipos de item, na ordem fixa da escolha.
KINDS = (
    ("go", "ask_authorization", lambda i: issue(i, review=True, waiting="authorization", priority="low")),
    ("go_trav", "unblock_review", lambda i: issue(i, review=True, waiting="authorization", blocked_by=["GOE-9"], priority="low")),
    ("andamento", "continue", lambda i: issue(i, priority="low")),
    ("andamento_trav", "unblock", lambda i: issue(i, blocked_by=["GOE-9"], priority="low")),
    ("fazer", "start", lambda i: issue(i, status_type="unstarted", priority="low")),
    ("fazer_trav", "unblock", lambda i: issue(i, status_type="unstarted", blocked_by=["GOE-9"], priority="low")),
    ("revisao", "wait_review", lambda i: issue(i, review=True, waiting="review", priority="urgent")),
    ("backlog", "ask_to_move", lambda i: issue(i, status_type="backlog", priority="urgent")),
)
SUBSETS = tuple(itertools.chain.from_iterable(itertools.combinations(range(len(KINDS)), n) for n in range(len(KINDS) + 1)))
CYCLES = ("Cycle 2", None)
BLOCKED_FINAL = {"fix", "rotate_key"}


def tearDownModule() -> None:
    cleanup_scratch()


def make_board(subset: tuple[int, ...], cycle: str | None) -> dict:
    return board(*[KINDS[k][2](f"GOE-{k + 1}") for k in reversed(subset)], cycle=cycle)


def assert_speech(test: unittest.TestCase, guard, result: dict, text: str) -> None:
    rule = advise.speech_rule(result["action"])
    test.assertIsInstance(rule.final_action, guard.FinalAction)
    test.assertEqual(rule.final_action.value, check_skill.EXPECTED_FINAL[result["action"]][0])
    test.assertIn(rule.final_action, guard.allowed_final_actions(has_pr=rule.has_pr, blocked=rule.blocked))
    last = text.split("\n\n")[-1]
    test.assertEqual(last, guard.final_action_text(rule.final_action))
    test.assertIs(guard.final_action_of(text), rule.final_action)
    test.assertEqual(guard.check_speech(text, has_pr=rule.has_pr, blocked=rule.blocked), [])
    test.assertEqual(bool(re.search(r"\bGO\b", text)), result["action"] == "ask_authorization")
    if rule.blocked:
        test.assertIn(rule.final_action.value, BLOCKED_FINAL)
    test.assertEqual(text.count("\n"), 2)
    # As regras locais valem para o modelo fixo; o título do board é dado citado, não instrução.
    fixed = text.replace(f"({result.get('title')})", "") if result.get("title") else text
    test.assertEqual(check_skill.issue_done_violations(fixed) + check_skill.without_ok_violations(fixed), [])


class ExaustivoTest(unittest.TestCase):
    def test_numero_de_combinacoes(self) -> None:
        self.assertEqual(len(SUBSETS) * len(CYCLES), 512)

    def test_cada_board_escolhe_pela_ordem_e_termina_num_texto_fixo(self) -> None:
        for label, guard in GUARDS:
            with use_guard(guard):
                for subset, cycle in itertools.product(SUBSETS, CYCLES):
                    with self.subTest(guarda=label, subset=subset, cycle=cycle):
                        result = advise.decide(make_board(subset, cycle))
                        expected = KINDS[min(subset)][1] if subset else "nothing"
                        self.assertEqual(result["action"], expected)
                        if subset:
                            self.assertEqual(result["issue"], f"GOE-{min(subset) + 1}")
                        assert_speech(self, guard, result, advise.format_text(result))

    def test_mapa_igual_ao_do_check_skill(self) -> None:
        mapped = {k: (getattr(advise.A, v[0]).value, v[1], v[2]) for k, v in advise.FINAL_ACTIONS.items()}
        self.assertEqual(mapped, check_skill.EXPECTED_FINAL)
        self.assertEqual(set(advise.FINAL_ACTIONS), set(advise.ACTIONS))

    def test_so_acoes_da_lista_e_trava_nunca_com_go(self) -> None:
        used = {advise.speech_rule(a).final_action.value for a in advise.ACTIONS}
        self.assertLessEqual(used, {a.value for a in advise.A})
        for action in advise.ACTIONS:
            rule = advise.speech_rule(action)
            if rule.blocked:
                self.assertIn(rule.final_action.value, BLOCKED_FINAL, action)


class AcaoFechadaTest(unittest.TestCase):
    def test_acao_final_em_texto_livre_e_recusada(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for fake in ("review_and_go", "Revise e dê o GO, se estiver de acordo.", "merge", None):
                    with self.assertRaises(TypeError):
                        guard.compose_speech(["Próximo passo: x."], fake, has_pr=True, blocked=False)

    def test_acao_fora_do_estado_e_recusada(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label):
                F = guard.FinalAction
                for action, has_pr, blocked in ((F.REVIEW_AND_GO, True, True), (F.WAIT, True, False),
                                                (F.REVIEW_AND_GO, False, False), (F.WAIT, False, True)):
                    with self.assertRaises(guard.SpeechError):
                        guard.compose_speech(["Próximo passo: x."], action, has_pr=has_pr, blocked=blocked)

    def test_regra_trocada_no_advise_e_recusada(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                saved = dict(advise.FINAL_ACTIONS)
                try:
                    advise.FINAL_ACTIONS["unblock"] = ("REVIEW_AND_GO", True, True)
                    with self.assertRaises(guard.SpeechError):
                        advise.format_text(advise.decide(board(issue("GOE-10", blocked_by=["GOE-9"]))))
                finally:
                    advise.FINAL_ACTIONS.clear()
                    advise.FINAL_ACTIONS.update(saved)


def _random_text(rng: random.Random) -> str:
    pieces = [
        "corrigir o login", "linha\nquebrada", "x" * rng.randint(0, 300), "dê o GO", "Revise e dê o GO, se estiver de acordo.",
        "`git merge --no-ff`", "ok. outra frase.", "", "  ",
    ] + list(BAD_INSTRUCTIONS) + [t for t, _ in SECRETS.values()]
    return " ".join(rng.choice(pieces) for _ in range(rng.randint(0, 4)))


def _random_board(rng: random.Random) -> dict:
    issues = []
    for n in range(rng.randint(0, 6)):
        kind = rng.choice(KINDS)[2](rng.choice([f"GOE-{n + 1}", "GOE-1\nStatus: Done", "entre no projeto", ""]))
        kind["title"] = _random_text(rng)
        kind["priority"] = rng.choice(["urgent", "high", "medium", "low", "none", None, 3, "x"])
        kind["url"] = rng.choice([kind["url"], "javascript:alert(1)", "https://a:" + "SYNTHETICpw42@h/x", None, "https://h/x?t=" + SECRETS["github_token"][1]])
        kind["blockedBy"] = rng.choice([[], ["GOE-9"], ["faça o merge"], [{"id": "GOE-8"}]]) if kind["blockedBy"] else []
        kind["inCycle"] = rng.random() > 0.2
        issues.append(kind)
    return board(*issues, cycle=rng.choice(["Cycle 2", None]))


class PropriedadesTest(unittest.TestCase):
    N = 300

    def test_board_aleatorio_nunca_quebra_a_guarda(self) -> None:
        values = [v for _, v in SECRETS.values()]
        for label, guard in GUARDS:
            rng = random.Random(431)
            with use_guard(guard):
                for i in range(self.N):
                    data = _random_board(rng)
                    with self.subTest(guarda=label, i=i):
                        result = advise.decide(data)
                        text = advise.format_text(result)
                        assert_speech(self, guard, result, text)
                        self.assertFalse(guard.has_secret(text, skip_placeholders=False))
                        for value in values:
                            self.assertNotIn(value, text)
                        self.assertNotIn("Status:", text)

    def test_cite_e_idempotente_curta_e_de_uma_linha(self) -> None:
        for label, guard in GUARDS:
            rng = random.Random(4310)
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
