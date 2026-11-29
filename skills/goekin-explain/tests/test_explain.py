#!/usr/bin/env python3
"""Testes do contrato da goekin-explain: exemplos canônicos e contraexemplos."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import check_examples  # noqa: E402


class CanonicalExamplesTests(unittest.TestCase):
    def test_all_canonical_examples_pass(self) -> None:
        errors = check_examples.check_examples()
        self.assertEqual(errors, [], msg="\n".join(errors))

    def test_four_artifact_kinds_are_covered(self) -> None:
        examples = check_examples.parse_examples()
        kinds = {item.kind for item in examples}
        self.assertEqual(kinds, {"issue", "pr", "veredito", "ciclo"})
        self.assertGreaterEqual(len(examples), 4)

    def test_skill_states_the_contract_and_points_to_references(self) -> None:
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Até 5 frases", text)
        self.assertIn("Sem jargão", text)
        self.assertIn("única próxima ação", text)
        self.assertIn("o que aconteceu", text)
        self.assertIn("o que a pessoa faz agora", text)
        self.assertIn("references/examples.md", text)
        self.assertIn("references/jargon.md", text)
        self.assertIn("goekin-explain", text)


class CounterexampleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.terms = check_examples.load_jargon_terms()

    def _rules(self, text: str) -> set[str]:
        return {finding.rule for finding in check_examples.check_explanation(text, self.terms)}

    def test_accepts_a_valid_five_sentence_explanation(self) -> None:
        text = (
            "A correção da tela de login já foi feita. "
            "A verificação automática passou. "
            "Ela ainda não entrou no projeto. "
            "Está esperando você autorizar. "
            "Pode autorizar a entrada dessa correção no projeto."
        )
        self.assertEqual(check_examples.check_explanation(text, self.terms), [])
        self.assertEqual(len(check_examples.split_sentences(text)), 5)

    def test_rejects_six_sentences(self) -> None:
        text = (
            "A correção já foi feita. "
            "A verificação automática passou. "
            "Ela ainda não entrou no projeto. "
            "Está esperando você autorizar. "
            "Ninguém mais precisa mexer no texto. "
            "Pode autorizar a entrada dessa correção no projeto."
        )
        self.assertEqual(len(check_examples.split_sentences(text)), 6)
        self.assertIn("frases", self._rules(text))

    def test_rejects_jargon_pr_and_merge(self) -> None:
        text = (
            "O PR da tela de login está pronto. "
            "Falta fazer o merge. "
            "Pode autorizar o merge agora."
        )
        findings = check_examples.check_explanation(text, self.terms)
        jargon = [item for item in findings if item.rule == "jargao"]
        self.assertTrue(jargon, findings)
        detail = jargon[0].detail.lower()
        self.assertTrue("PR" in jargon[0].detail or "pr" in detail)
        self.assertIn("merge", detail)

    def test_rejects_missing_action_and_multiple_actions(self) -> None:
        without_action = (
            "A correção da tela de login já foi feita. "
            "A verificação automática passou."
        )
        self.assertIn("acao", self._rules(without_action))

        menu = (
            "A correção já foi feita e a verificação automática passou. "
            "Pode autorizar a entrada no projeto ou peça para esperar até sexta."
        )
        self.assertIn("acao", self._rules(menu))

        two_actions = (
            "A correção já foi feita e a verificação automática passou. "
            "Pode autorizar a entrada no projeto e também peça um relatório para o cliente."
        )
        self.assertIn("acao", self._rules(two_actions))

    def test_sentence_split_ignores_abbreviations(self) -> None:
        text = (
            "O pedido veio da reunião de ontem, p.ex. a tela de login. "
            "Ainda ninguém começou. "
            "Pode pedir para começar essa tarefa."
        )
        self.assertEqual(len(check_examples.split_sentences(text)), 3)
        self.assertEqual(check_examples.check_explanation(text, self.terms), [])


if __name__ == "__main__":
    unittest.main()
