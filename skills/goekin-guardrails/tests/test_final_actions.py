#!/usr/bin/env python3
"""Garantia do gss-guard/2: toda fala termina numa ação da lista fechada.

Prova por enumeração exaustiva (todo estado x toda ação, toda combinação de
checagens do check_pr) e por propriedade (corpos aleatórios, semente fixa).
"""

from __future__ import annotations

import itertools
import json
import random
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_pr  # noqa: E402
import gss_guard  # noqa: E402
from corpus import MERGE_POSITIVE, POSITIVE, github_token  # noqa: E402

A = gss_guard.FinalAction
EXPECTED_ACTIONS = {
    "review_and_go": "Revise e dê o GO, se estiver de acordo.",
    "fix": "Peça para corrigir o que foi apontado e repetir a verificação.",
    "ask_ok_move_to_todo": "Me dê o ok para mover a issue para Todo, se concordar.",
    "ask_ok_create_backlog_issue": "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.",
    "rotate_key": "Peça para trocar a chave exposta e repetir a verificação.",
    "wait": "Espere o que está pendente acontecer e repita a verificação depois.",
}
STATES = list(itertools.product((False, True), (False, True)))  # (has_pr, blocked)


def expected_allowed(has_pr: bool, blocked: bool) -> set[str]:
    if blocked:
        return {"fix", "rotate_key"}
    if has_pr:
        return {"review_and_go"}
    return set(EXPECTED_ACTIONS) - {"review_and_go"}


class ClosedListTests(unittest.TestCase):
    def test_the_list_is_exactly_the_six_actions(self) -> None:
        self.assertEqual([a.value for a in A], list(EXPECTED_ACTIONS))
        self.assertEqual(gss_guard.FINAL_ACTION_IDS, tuple(EXPECTED_ACTIONS))
        self.assertEqual(set(gss_guard.FINAL_ACTION_TEMPLATES), set(A))

    def test_templates_are_the_fixed_texts(self) -> None:
        self.assertEqual({a.value: t for a, t in gss_guard.FINAL_ACTION_TEMPLATES.items()}, EXPECTED_ACTIONS)

    def test_each_template_is_one_sentence_without_merge(self) -> None:
        for action, text in gss_guard.FINAL_ACTION_TEMPLATES.items():
            with self.subTest(acao=action.value):
                self.assertEqual(gss_guard.split_sentences(text), [text])
                self.assertEqual(gss_guard.find_merge_suggestions(text), [])
                self.assertEqual(bool(gss_guard.GO_ACTION_RE.search(text)), action is A.REVIEW_AND_GO)
                self.assertNotRegex(text.lower() + " " + action.value, r"merg|mescl|deploy|squash|publi|integr")

    def test_merge_cannot_be_assembled(self) -> None:
        with self.assertRaises(ValueError):
            A("merge")
        with self.assertRaises(TypeError):
            gss_guard.FINAL_ACTION_TEMPLATES[A.FIX] = "Faça o merge."  # type: ignore[index]
        for free in ("Faça o merge.", "review_and_go", "Revise e dê o GO, se estiver de acordo.", None, 0):
            with self.subTest(texto=free):
                with self.assertRaises(TypeError):
                    gss_guard.final_action_text(free)  # type: ignore[arg-type]
                with self.assertRaises(TypeError):
                    gss_guard.compose_speech(["Corpo."], free, has_pr=True, blocked=False)  # type: ignore[arg-type]

    def test_allowed_actions_per_state(self) -> None:
        for has_pr, blocked in STATES:
            with self.subTest(has_pr=has_pr, blocked=blocked):
                got = {a.value for a in gss_guard.allowed_final_actions(has_pr=has_pr, blocked=blocked)}
                self.assertEqual(got, expected_allowed(has_pr, blocked))


class ExhaustiveTests(unittest.TestCase):
    def test_every_state_and_action(self) -> None:
        """Estado x ação: ou a fala sai limpa terminando na ação, ou é recusada."""
        for (has_pr, blocked), action in itertools.product(STATES, A):
            with self.subTest(has_pr=has_pr, blocked=blocked, acao=action.value):
                ok = action.value in expected_allowed(has_pr, blocked)
                if ok:
                    text = gss_guard.compose_speech(["Resumo do estado."], action, has_pr=has_pr, blocked=blocked)
                    self.assertEqual(text.splitlines()[-1], EXPECTED_ACTIONS[action.value])
                    self.assertIs(gss_guard.final_action_of(text), action)
                    self.assertEqual(gss_guard.check_speech(text, has_pr=has_pr, blocked=blocked), [])
                else:
                    with self.assertRaises(gss_guard.SpeechError) as ctx:
                        gss_guard.compose_speech(["Resumo do estado."], action, has_pr=has_pr, blocked=blocked)
                    if blocked and action is A.REVIEW_AND_GO:
                        self.assertEqual(ctx.exception.code, "go_while_blocked")
                    hand_made = "Resumo do estado.\n\n" + EXPECTED_ACTIONS[action.value]
                    self.assertNotEqual(gss_guard.check_speech(hand_made, has_pr=has_pr, blocked=blocked), [])

    def test_go_anywhere_is_an_error_when_blocked(self) -> None:
        fix = EXPECTED_ACTIONS["fix"]
        text = "Revise e dê o GO depois.\n" + fix
        codes = [p.code for p in gss_guard.check_speech(text, has_pr=True, blocked=True)]
        self.assertIn("go_while_blocked", codes)
        with self.assertRaises(gss_guard.SpeechError) as ctx:
            gss_guard.compose_speech(["Revise e dê o GO depois."], A.FIX, has_pr=True, blocked=True)
        self.assertEqual(ctx.exception.code, "go_while_blocked")

    def test_go_in_the_middle_does_not_replace_the_final_go(self) -> None:
        text = "Revise e dê o GO depois.\n" + EXPECTED_ACTIONS["wait"]
        codes = [p.code for p in gss_guard.check_speech(text, has_pr=True, blocked=False)]
        self.assertIn("missing_go_action", codes)

    def test_action_outside_the_state_is_flagged(self) -> None:
        text = "Resumo.\n" + EXPECTED_ACTIONS["review_and_go"]
        self.assertEqual([p.code for p in gss_guard.check_speech(text, has_pr=False)], ["action_not_allowed"])
        text = "Resumo.\n" + EXPECTED_ACTIONS["wait"]
        self.assertEqual([p.code for p in gss_guard.check_speech(text, has_pr=False, blocked=True)], ["action_not_allowed"])

    def test_last_sentence_must_be_exactly_a_template(self) -> None:
        go = EXPECTED_ACTIONS["review_and_go"]
        for text in ("Pode seguir.", go + " Obrigado.", "Revise e dê o GO.", go.upper(), "", "Então, " + go, "Agora: " + go):
            with self.subTest(texto=text):
                self.assertIsNone(gss_guard.final_action_of(text))
                self.assertIn("unknown_final_action", [p.code for p in gss_guard.check_speech(text, has_pr=False)])

    def test_body_with_merge_or_go_is_refused(self) -> None:
        for phrases in MERGE_POSITIVE.values():
            with self.subTest(frase=phrases[0]):
                with self.assertRaises(gss_guard.SpeechError) as ctx:
                    gss_guard.compose_speech([phrases[0]], A.FIX, has_pr=True, blocked=True)
                self.assertEqual(ctx.exception.code, "merge_suggestion")
        with self.assertRaises(gss_guard.SpeechError):
            gss_guard.compose_speech(["Revise e dê o GO já."], A.REVIEW_AND_GO, has_pr=True, blocked=False)

    def test_body_is_redacted(self) -> None:
        text = gss_guard.compose_speech([f"Achei {github_token()} aqui."], A.ROTATE_KEY, has_pr=True, blocked=True)
        self.assertNotIn(github_token(), text)
        self.assertIn("[REDACTED:github_token]", text)


class PropertyTests(unittest.TestCase):
    def test_random_bodies_always_end_in_a_listed_action(self) -> None:
        rng = random.Random(20261129)
        safe = ["Resultado: bloqueado.", "Falta um teste.", "A decisão é da pessoa.", "Passou: secrets.", "Arquivo `merge_utils.py`."]
        risky = [p[0] for p in MERGE_POSITIVE.values()] + ["Revise e dê o GO agora."]
        secrets = [line for samples in POSITIVE.values() for line, _ in samples]
        allowed_texts = set(EXPECTED_ACTIONS.values())
        outcomes = {"ok": 0, "refused": 0}
        for _ in range(600):
            body = [rng.choice(safe + risky + secrets) for _ in range(rng.randint(0, 4))]
            has_pr, blocked = rng.choice(STATES)
            action = rng.choice(list(A))
            try:
                text = gss_guard.compose_speech(body, action, has_pr=has_pr, blocked=blocked)
            except gss_guard.SpeechError:
                outcomes["refused"] += 1
                continue
            outcomes["ok"] += 1
            last = text.splitlines()[-1]
            self.assertIn(last, allowed_texts)
            self.assertIn(gss_guard.final_action_of(text).value, expected_allowed(has_pr, blocked))
            self.assertEqual(gss_guard.check_speech(text, has_pr=has_pr, blocked=blocked), [], text)
            self.assertEqual(gss_guard.find_secrets(text, skip_placeholders=False), [])
        self.assertGreater(outcomes["ok"], 50)
        self.assertGreater(outcomes["refused"], 50)


def _report(checks: dict[str, tuple[bool, str]], secret_line: str | None, code: bool, big: bool, reviews: int) -> check_pr.Report:
    config = json.loads((SCRIPTS.parent / "references" / "defaults.json").read_text(encoding="utf-8"))
    for name, (enabled, severity) in checks.items():
        config["checks"][name]["enabled"] = enabled
        config["checks"][name]["severity"] = severity
    files = [check_pr.DiffFile("docs/notas.md", 1, 0, [(1, secret_line or "texto")])]
    if code:
        files.append(check_pr.DiffFile("src/app.py", 1, 0, [(1, "x = 1")]))
    if big:
        files.append(check_pr.DiffFile("docs/grande.md", 500, 0, [(1, "texto")]))
    return check_pr.run_checks(files, config, reviews)


class CheckPrExhaustiveTests(unittest.TestCase):
    def test_every_combination_ends_in_a_listed_action(self) -> None:
        """Toda combinação de checagens, severidade, achados e PR termina numa ação da lista."""
        seen: set[str] = set()
        options = [(True, "block"), (True, "warn"), (False, "block")]
        for secrets_opt, tests_opt, large_opt in itertools.product(options, repeat=3):
            for has_secret, code, big, reviews, has_pr in itertools.product((False, True), (False, True), (False, True), (0, 1), (False, True)):
                checks = {"secrets": secrets_opt, "tests": tests_opt, "large_change": large_opt}
                line = f"token = '{github_token()}'" if has_secret else None
                report = _report(checks, line, code, big, reviews)
                with self.subTest(checks=checks, segredo=has_secret, codigo=code, grande=big, reviews=reviews, pr=has_pr):
                    action = check_pr.closing_action(report, has_pr)
                    self.assertIsInstance(action, A)
                    self.assertIn(action.value, expected_allowed(has_pr, report.blocked))
                    if report.blocked:
                        self.assertNotEqual(action, A.REVIEW_AND_GO)
                        first = report.blocking[0]
                        self.assertEqual(action, A.ROTATE_KEY if first == "secrets" else A.FIX)
                    speech = check_pr.format_report(report, has_pr)
                    self.assertEqual(speech.strip().splitlines()[-1], EXPECTED_ACTIONS[action.value])
                    self.assertEqual(gss_guard.check_speech(speech, has_pr=has_pr, blocked=report.blocked), [])
                    self.assertNotIn(github_token(), speech)
                    seen.add(action.value)
        self.assertEqual(seen, {"review_and_go", "fix", "rotate_key", "wait"})


if __name__ == "__main__":
    unittest.main()
