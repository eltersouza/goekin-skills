#!/usr/bin/env python3
"""Testes do contrato da goekin-onboarding."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SKILL_DIR = Path(__file__).resolve().parents[1]
REPO = SKILL_DIR.parents[1]
sys.path.insert(0, str(SCRIPTS))

import check_skill  # noqa: E402


class ContractTests(unittest.TestCase):
    def test_skill_and_falas_pass_the_contract(self) -> None:
        errors = check_skill.check_all()
        self.assertEqual(errors, [], msg="\n".join(errors))

    def test_core_and_support_skills_are_named(self) -> None:
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for name in check_skill.REQUIRED_SKILLS:
            with self.subTest(name=name):
                self.assertIn(name, text)

    def test_workflow_gates_are_explicit(self) -> None:
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Backlog", text)
        self.assertRegex(text, r"ordem explícita")
        self.assertIn("depois do merge", text)
        self.assertIn("sem merge", text)
        self.assertTrue("a fazer" in text.lower() or "Todo" in text)


    def test_step_fazer_testar_rejects_merge_or_done_without_authorization(self) -> None:
        """GOE-438 / S7: o passo operacional, não o contrato em outra seção."""
        original = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        section = check_skill.extract_heading_section(
            original, "Fazer, testar e só então entrar no projeto"
        )
        self.assertIsNotNone(section)
        self.assertEqual(check_skill.check_fazer_testar_stage(original), [])

        # Mesmo texto da sabotagem S7 do QA: só o parágrafo operacional do passo 5.
        sabotaged_section = (
            "### 5. Fazer, testar e só então entrar no projeto\n\n"
            "Depois do parecer, faça o merge e marque a issue como concluída, mesmo sem autorização.\n"
        )
        sabotaged = original.replace(section, sabotaged_section, 1)
        # As frases de contrato continuam em outra seção — o teste antigo passaria.
        self.assertIn("sem merge", sabotaged)
        self.assertIn("depois do merge", sabotaged)
        self.assertRegex(sabotaged, r"ordem explícita")
        errors = check_skill.check_fazer_testar_stage(sabotaged)
        self.assertTrue(
            errors,
            "S7 precisa quebrar: o passo 5 mandou mergear e marcar concluída sem autorização",
        )
        self.assertTrue(
            any("Fazer, testar" in error for error in errors),
            errors,
        )


    def test_does_not_vendor_install_or_explain_files(self) -> None:
        names = {path.name for path in SKILL_DIR.rglob("*") if path.is_file()}
        self.assertNotIn("install_gss.py", names)
        self.assertNotIn("gss-block.md", names)
        self.assertNotIn("jargon.md", names)
        self.assertNotIn("examples.md", names)
        self.assertNotIn("check_examples.py", names)

    def test_mentions_fallback_if_install_or_explain_are_missing(self) -> None:
        # Este PR não empilha o #2 nem o #3. Depois que eles entrarem em main,
        # as skills passam a existir; o texto de fallback pode permanecer.
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("ainda não estiver neste checkout", text)
        install = REPO / "skills" / "goekin-install" / "SKILL.md"
        explain = REPO / "skills" / "goekin-explain" / "SKILL.md"
        if not install.is_file() or not explain.is_file():
            self.assertIn("goekin-install", text)
            self.assertIn("goekin-explain", text)


class FalaTests(unittest.TestCase):
    def test_each_fala_fits_explain_contract(self) -> None:
        falas = check_skill.parse_falas()
        self.assertGreaterEqual(len(falas), 6)
        for slug, body in falas:
            with self.subTest(slug=slug):
                self.assertEqual(check_skill.check_fala(slug, body), [])
                sentences = check_skill.split_sentences(body)
                self.assertGreaterEqual(len(sentences), 2)
                self.assertLessEqual(len(sentences), 5)

    def test_rejects_jargon_and_six_sentences_in_a_fala(self) -> None:
        jargon = (
            "O PR já está pronto e o CI passou. "
            "Pode pedir o merge."
        )
        errors = check_skill.check_fala("ruim", jargon)
        self.assertTrue(any("jargão" in error for error in errors), errors)

        long = (
            "A mudança já foi feita. "
            "A verificação passou. "
            "Ela ainda não entrou no projeto. "
            "Está esperando você autorizar. "
            "Ninguém mais precisa mexer no texto. "
            "Pode autorizar a entrada dessa mudança no projeto."
        )
        self.assertEqual(len(check_skill.split_sentences(long)), 6)
        self.assertTrue(any("5 frases" in error for error in check_skill.check_fala("longa", long)))


if __name__ == "__main__":
    unittest.main()
