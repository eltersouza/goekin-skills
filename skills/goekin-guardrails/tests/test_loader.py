#!/usr/bin/env python3
"""Carregador de referência (references/gss_guard_loader.py) e fallback.

- try/except: módulo quebrado cai no fallback, não derruba a skill;
- recusa contrato antigo pela versão, pelo nome, pelas famílias mínimas, pela
  lista fechada de ações e pela API;
- equivalência: o fallback redige pelo menos tudo o que o módulo real redige,
  acha merge onde o módulo acha e usa os mesmos textos fixos.
"""

from __future__ import annotations

import importlib.util
import itertools
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gss_guard  # noqa: E402
from corpus import (  # noqa: E402
    LINE_HINTS,
    MERGE_POSITIVE,
    NEGATIVE,
    NO_PREPOSITION,
    POSITIVE,
    SUSPICIOUS,
    UNICODE_EVASION,
    VALUE_PLACEHOLDERS,
    github_token,
)

_spec = importlib.util.spec_from_file_location("gss_guard_loader_ref", SKILL_DIR / "references" / "gss_guard_loader.py")
loader = importlib.util.module_from_spec(_spec)
sys.modules["gss_guard_loader_ref"] = loader
_spec.loader.exec_module(loader)
FB = loader.FALLBACK


def _secret_lines() -> list[str]:
    lines = [line for samples in POSITIVE.values() for line, _ in samples]
    lines += VALUE_PLACEHOLDERS
    lines += [f"x = '{github_token()}'  # {hint}" for hint in LINE_HINTS]
    lines += [line for samples in NEGATIVE.values() for line in samples]
    lines.append("\n".join(lines[:10]))  # várias linhas juntas
    return lines


def _merge_texts() -> list[str]:
    texts = [p for phrases in MERGE_POSITIVE.values() for p in phrases]
    return texts + NO_PREPOSITION + SUSPICIOUS + UNICODE_EVASION


class LoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="gss-loader-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.target = self.root / "goekin-guardrails" / "scripts" / "gss_guard.py"
        self.target.parent.mkdir(parents=True)
        shutil.copyfile(SKILL_DIR / "scripts" / "gss_guard.py", self.target)

    def _with(self, extra: str = "", old: str | None = None, new: str = "") -> object:
        text = self.target.read_text(encoding="utf-8")
        if old is not None:
            self.assertIn(old, text)
            text = text.replace(old, new, 1)
        self.target.write_text(text + extra, encoding="utf-8")
        return loader.load_gss_guard(self.root)

    def test_real_module_is_accepted(self) -> None:
        module = loader.load_gss_guard(self.root)
        self.assertIsNotNone(module)
        self.assertIsNone(loader.contract_problem(module))
        guard, is_fallback = loader.get_guard(self.root)
        self.assertFalse(is_fallback)
        self.assertEqual(guard.CONTRACT, "gss-guard/2")
        self.assertIs(sys.modules.get("gss_guard"), gss_guard)  # não pisa no módulo já importado

    def test_missing_module_uses_fallback(self) -> None:
        self.target.unlink()
        guard, is_fallback = loader.get_guard(self.root)
        self.assertTrue(is_fallback)
        self.assertIs(guard, FB)

    def test_broken_module_falls_back_instead_of_crashing(self) -> None:
        for broken in ("\nraise ImportError('quebrado')\n", "\ndef (:\n", "\nimport modulo_que_nao_existe\n", "\n1/0\n"):
            with self.subTest(quebra=broken.strip()):
                self.target.write_text((SKILL_DIR / "scripts" / "gss_guard.py").read_text(encoding="utf-8") + broken, encoding="utf-8")
                self.assertIsNone(loader.load_gss_guard(self.root))
                self.assertTrue(loader.get_guard(self.root)[1])

    def test_old_contract_is_refused_by_version(self) -> None:
        self.assertIsNone(self._with(old="CONTRACT_VERSION = 2", new="CONTRACT_VERSION = 1"))

    def test_contract_string_must_match_name_and_version(self) -> None:
        self.assertIsNone(self._with(extra='\nCONTRACT = "gss-guard/1"\n'))
        self.assertIsNone(self._with(extra='\nCONTRACT_NAME = "outro"\nCONTRACT = "outro/2"\n'))
        shutil.copyfile(SKILL_DIR / "scripts" / "gss_guard.py", self.target)
        self.assertIsNone(self._with(extra='\nCONTRACT_NAME = "outro"\n'))

    def test_minimum_family_list_is_required(self) -> None:
        for fid in loader.REQUIRED_FAMILY_IDS:
            with self.subTest(familia=fid):
                shutil.copyfile(SKILL_DIR / "scripts" / "gss_guard.py", self.target)
                self.assertIsNone(self._with(extra=f'\nFAMILY_IDS = tuple(f for f in FAMILY_IDS if f != "{fid}")\n'))
        self.assertEqual(tuple(loader.REQUIRED_FAMILY_IDS), gss_guard.FAMILY_IDS)

    def test_closed_action_list_must_match_exactly(self) -> None:
        self.assertEqual(tuple(loader.REQUIRED_FINAL_ACTIONS), gss_guard.FINAL_ACTION_IDS)
        self.assertIsNone(self._with(old='    WAIT = "wait"\n', new='    WAIT = "wait"\n    MERGE = "merge"\n'))
        shutil.copyfile(SKILL_DIR / "scripts" / "gss_guard.py", self.target)
        wait_line = '        FinalAction.WAIT: "Espere o que está pendente acontecer e repita a verificação depois.",\n'
        text = self.target.read_text(encoding="utf-8")
        text = text.replace('    WAIT = "wait"\n', '    WAIT = "wait"\n    MERGE = "merge"\n', 1)
        text = text.replace(wait_line, wait_line + '        FinalAction.MERGE: "Faça o merge.",\n', 1)
        self.target.write_text(text, encoding="utf-8")
        self.assertIsNone(loader.load_gss_guard(self.root), "lista maior, com texto para a ação nova, tem de ser recusada")
        shutil.copyfile(SKILL_DIR / "scripts" / "gss_guard.py", self.target)
        self.assertIsNone(
            self._with(
                old='        FinalAction.WAIT: "Espere o que está pendente acontecer e repita a verificação depois.",\n',
                new="",
            )
        )

    def test_api_must_be_complete(self) -> None:
        for name in ("compose_speech", "find_secrets", "lint_document", "FinalAction"):
            with self.subTest(nome=name):
                shutil.copyfile(SKILL_DIR / "scripts" / "gss_guard.py", self.target)
                self.assertIsNone(self._with(extra=f"\ndel {name}\n"))


class FallbackEquivalenceTests(unittest.TestCase):
    """O fallback é mais restritivo, nunca menos."""

    def test_fallback_redacts_at_least_what_the_module_redacts(self) -> None:
        for text in _secret_lines():
            real = gss_guard.find_secrets(text, skip_placeholders=False)
            fallback = FB.find_secrets(text)
            covered = [(h.start, h.end) for h in fallback]
            with self.subTest(texto=text[:60]):
                for hit in real:
                    self.assertTrue(
                        any(s <= hit.start and hit.end <= e for s, e in covered),
                        f"fallback não cobre {hit.family}",
                    )
                    self.assertNotIn(text[hit.start : hit.end], FB.redact(text))
                self.assertEqual(FB.find_secrets(FB.redact(text)), [])

    def test_fallback_finds_merge_wherever_the_module_does(self) -> None:
        for text in _merge_texts():
            if gss_guard.find_merge_suggestions(text):
                with self.subTest(frase=ascii(text)):
                    self.assertNotEqual(FB.find_merge_suggestions(text), [])

    def test_fallback_document_lint_is_at_least_as_strict(self) -> None:
        for name in ("SKILL.md", "README.md"):
            text = (SKILL_DIR / name).read_text(encoding="utf-8")
            for phrase in ("Depois, mescle a mudança.", "Com tudo no lugar, faça o merge."):
                with self.subTest(arquivo=name, frase=phrase):
                    self.assertNotEqual(FB.lint_document(text + "\n" + phrase + "\n"), [])

    def test_same_closed_list_and_texts(self) -> None:
        self.assertEqual([a.value for a in FB.FinalAction], [a.value for a in gss_guard.FinalAction])
        self.assertEqual(
            {a.value: t for a, t in FB.FINAL_ACTION_TEMPLATES.items()},
            {a.value: t for a, t in gss_guard.FINAL_ACTION_TEMPLATES.items()},
        )
        with self.assertRaises(TypeError):
            FB.final_action_text("Faça o merge.")

    def test_same_decisions_for_every_state_and_action(self) -> None:
        for (has_pr, blocked), real_action in itertools.product(itertools.product((False, True), repeat=2), gss_guard.FinalAction):
            fb_action = FB.FinalAction(real_action.value)
            with self.subTest(has_pr=has_pr, blocked=blocked, acao=real_action.value):
                real_allowed = {a.value for a in gss_guard.allowed_final_actions(has_pr=has_pr, blocked=blocked)}
                fb_allowed = {a.value for a in FB.allowed_final_actions(has_pr=has_pr, blocked=blocked)}
                self.assertEqual(real_allowed, fb_allowed)
                text = "Resumo.\n\n" + gss_guard.FINAL_ACTION_TEMPLATES[real_action]
                self.assertEqual(
                    bool(gss_guard.check_speech(text, has_pr=has_pr, blocked=blocked)),
                    bool(FB.check_speech(text, has_pr=has_pr, blocked=blocked)),
                )
                if real_action.value in real_allowed:
                    self.assertEqual(
                        FB.compose_speech(["Resumo."], fb_action, has_pr=has_pr, blocked=blocked),
                        gss_guard.compose_speech(["Resumo."], real_action, has_pr=has_pr, blocked=blocked),
                    )
                else:
                    with self.assertRaises(ValueError):
                        FB.compose_speech(["Resumo."], fb_action, has_pr=has_pr, blocked=blocked)

    def test_fallback_has_the_generic_net(self) -> None:
        value = "valor" + "a1b2" * 6
        self.assertEqual(gss_guard.find_secrets(value, skip_placeholders=False), [])
        self.assertEqual(FB.redact(value), "[REDACTED:generic_token]")
        self.assertEqual(FB.redact("password = " + "${DB_PASSWORD}"), "password = [REDACTED:password_assignment]")

    def test_fallback_contract_shape(self) -> None:
        for name in loader.REQUIRED_API:
            with self.subTest(nome=name):
                self.assertTrue(hasattr(FB, name))
        for fid in loader.REQUIRED_FAMILY_IDS:
            self.assertIn(fid, FB.FAMILY_IDS)
        self.assertTrue(FB.IS_FALLBACK)


if __name__ == "__main__":
    unittest.main()
