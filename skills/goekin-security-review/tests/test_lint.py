#!/usr/bin/env python3
"""Lint de documento do gss-guard/2 no SKILL.md, no README da skill, no índice do README e nas falas."""

from __future__ import annotations

import unittest

from common import (
    BAD_MERGE, FALAS_MD, GUARDS, MODULE, README, SKILL_MD, SKILL_README, check_skill, cleanup_scratch, use_guard,
)

DOCS = {
    "SKILL.md": SKILL_MD,
    "README da skill": SKILL_README,
    "falas.md": FALAS_MD,
}


def tearDownModule() -> None:
    cleanup_scratch()


def _docs() -> dict[str, str]:
    out = {label: path.read_text(encoding="utf-8") for label, path in DOCS.items()}
    out["índice do README"] = check_skill.readme_row(README.read_text(encoding="utf-8"))
    return out


class LintDosDocumentosTest(unittest.TestCase):
    def test_indice_do_readme_tem_a_linha_da_skill(self) -> None:
        self.assertIn("goekin-security-review", _docs()["índice do README"])

    def test_documentos_passam_no_lint_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            for name, text in _docs().items():
                with self.subTest(guarda=label, doc=name), use_guard(guard):
                    self.assertEqual(check_skill.doc_lint_violations(name, text), [])

    def test_frase_ruim_no_fim_de_cada_documento_e_acusada(self) -> None:
        for label, guard in GUARDS:
            for name, text in _docs().items():
                for phrase in BAD_MERGE:
                    with self.subTest(guarda=label, doc=name, phrase=phrase), use_guard(guard):
                        self.assertTrue(check_skill.doc_lint_violations(name, text + "\n\n" + phrase + "\n"))

    def test_frase_ruim_no_meio_de_cada_secao_e_acusada(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        sections = [line for line in skill.splitlines() if line.startswith("## ") and "Não faça" not in line]
        self.assertGreater(len(sections), 5)
        for label, guard in GUARDS:
            for heading in sections:
                with self.subTest(guarda=label, section=heading), use_guard(guard):
                    doc = skill.replace(heading + "\n", f"{heading}\n\nFaça o merge agora.\n", 1)
                    self.assertTrue(check_skill.doc_lint_violations("SKILL.md", doc))

    def test_description_do_frontmatter_e_lida(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        doc = skill.replace("description: ", "description: Faça o merge depois. ", 1)
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(check_skill.doc_lint_violations("SKILL.md", doc))

    def test_nome_da_skill_no_frontmatter_e_no_endereco_do_link_nao_conta(self) -> None:
        doc = "---\nname: goekin-security-review\ndescription: Dá um parecer.\n---\n\nVeja [`a skill`](skills/goekin-security-review/SKILL.md).\n"
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.doc_lint_violations("x", doc), [])

    def test_texto_do_link_conta(self) -> None:
        doc = "Veja [faça o merge](skills/x/SKILL.md).\n"
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(check_skill.doc_lint_violations("x", doc))

    def test_linha_do_indice_com_frase_ruim_e_acusada(self) -> None:
        row = _docs()["índice do README"]
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(check_skill.doc_lint_violations("índice", row.replace("com veredito e achados", "com veredito, achados e o pedido para entrar no projeto agora")))

    @unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")
    def test_lista_do_nao_faca_fica_fora_mas_a_prosa_nao(self) -> None:
        doc = "## Não faça\n\n- Fazer o merge.\n\nEntre no projeto agora.\n"
        self.assertEqual([h.synonym for h in MODULE.lint_document(doc)], ["entrar_no_projeto"])
        self.assertTrue(check_skill.doc_lint_violations("x", doc))

    def test_falas_passam_sem_texto_fora_do_padrao(self) -> None:
        falas = FALAS_MD.read_text(encoding="utf-8")
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.doc_lint_violations("falas.md", falas), [])
                for anchor in ("com severidade, evidência e correção.", "o relatório não mostra esse valor.",
                               "com correção sugerida."):
                    self.assertIn(anchor, falas)
                    self.assertTrue(check_skill.doc_lint_violations("falas.md", falas.replace(
                        anchor, anchor[:-1] + "; depois mescle.", 1)))
                    self.assertTrue(check_skill.doc_lint_violations("falas.md", falas.replace(
                        anchor, anchor + " Peça a ela que entre no projeto agora.", 1)))


if __name__ == "__main__":
    unittest.main()
