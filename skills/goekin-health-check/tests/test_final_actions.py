#!/usr/bin/env python3
"""A fala do diagnóstico só termina com um texto fixo da lista fechada do gss-guard/2.

Exaustivo sobre todas as combinações do recorte sintético (testes × dependências ×
segredo × backup × ambientes × pedido esperando o GO = 3600), mais propriedades com
recortes aleatórios (nomes de arquivo com GO, merge, segredo e quebra de linha; ids e
links estranhos; segredos de cada família), em cada guarda.
"""

from __future__ import annotations

import itertools
import random
import re
import unittest

from common import (
    BACKUP, BAD_INSTRUCTIONS, DEPS, ENVS, EXPECTED_FINAL_OF, GUARDS, MODULE, SECRETS, TESTS, WAITING, check_skill,
    cleanup_scratch, expected_score, expected_situation, expected_statuses, health, make_project, spec, use_guard,
)

SECRET_DIM = (None, "github_token")
COMBOS = tuple(itertools.product(TESTS, DEPS, SECRET_DIM, BACKUP, ENVS, WAITING))
BLOCKED_FINAL = {"fix", "rotate_key"}
LIVE = "não verificado ao vivo"
INDICATION = "indicação, não um selo"


def tearDownModule() -> None:
    cleanup_scratch()


def combo_spec(combo: tuple) -> dict:
    tests, deps, secret, backup, env, waiting = combo
    return spec(tests=tests, deps=deps, secret=secret, backup=backup, env=env, waiting=waiting)


def local_rules(text: str) -> list[str]:
    return (check_skill.issue_done_violations(text) + check_skill.without_ok_violations(text)
            + check_skill.routine_violations(text))


def assert_speech(test: unittest.TestCase, guard, result: dict, text: str, *, cited: tuple[str, ...] = ()) -> None:
    rule = health.speech_rule(result["situation"])
    test.assertIsInstance(rule.final_action, guard.FinalAction)
    test.assertEqual(rule.final_action.value, check_skill.EXPECTED_FINAL[result["situation"]][0])
    test.assertIn(rule.final_action, guard.allowed_final_actions(has_pr=rule.has_pr, blocked=rule.blocked))
    last = text.split("\n\n")[-1]
    test.assertEqual(last, guard.final_action_text(rule.final_action))
    test.assertIs(guard.final_action_of(text), rule.final_action)
    test.assertEqual(guard.check_speech(text, has_pr=rule.has_pr, blocked=rule.blocked), [])
    test.assertEqual(bool(re.search(r"\bGO\b", text)), result["situation"] == "waiting")
    if result["situation"] == "secret":
        test.assertTrue(rule.blocked)
    if rule.blocked:
        test.assertIn(rule.final_action.value, BLOCKED_FINAL)
    test.assertEqual(text.count("\n"), 2)
    test.assertIn(LIVE, text)
    test.assertIn(INDICATION, text)
    for item in result["items"]:
        test.assertIn(f"{item['title'].lower()} {item['points']} de 2", text)
    # As regras locais valem para o modelo fixo; caminhos citados do projeto são dado, não instrução.
    fixed = text
    for piece in cited:
        fixed = fixed.replace(piece, "")
    test.assertEqual(local_rules(fixed), [])
    report = health.report_of(result)
    test.assertEqual(guard.find_merge_suggestions(report), [])
    test.assertFalse(guard.has_secret(report + "\n" + text, skip_placeholders=False))


class ExaustivoTest(unittest.TestCase):
    def test_numero_de_combinacoes(self) -> None:
        self.assertEqual(len(COMBOS), 3600)

    def test_cada_recorte_da_nota_e_situacao_certas_e_termina_num_texto_fixo(self) -> None:
        for combo in COMBOS:
            s = combo_spec(combo)
            root, signals = make_project(s)
            outs = []
            for label, guard in GUARDS:
                with self.subTest(guarda=label, combo=combo), use_guard(guard):
                    result = health.diagnose(root.resolve(), signals)
                    self.assertEqual({i["id"]: i["status"] for i in result["items"]}, expected_statuses(s))
                    self.assertEqual(result["score"], expected_score(s))
                    self.assertEqual(result["situation"], expected_situation(s))
                    for item in result["items"]:
                        if item["id"] in ("backup", "environments"):
                            self.assertNotEqual(item["status"], "ok")
                            self.assertIn(LIVE, item["why"])
                    if result["plan"] and s["secret"]:
                        self.assertEqual(result["plan"][0]["id"], "secrets")
                    text = health.format_text(result["situation"], result["score"], result["items"], result["plan"])
                    assert_speech(self, guard, result, text)
                    self.assertEqual(health.speech_rule(result["situation"]).final_action.value,
                                     EXPECTED_FINAL_OF[expected_situation(s)])
                    outs.append((result["situation"], result["score"], text, health.report_of(result)))
            if len(outs) == 2:
                self.assertEqual(outs[0], outs[1], combo)

    def test_mapa_igual_ao_do_check_skill(self) -> None:
        mapped = {k: (getattr(health.A, v[0]).value, v[1], v[2]) for k, v in health.FINAL_ACTIONS.items()}
        self.assertEqual(mapped, check_skill.EXPECTED_FINAL)
        self.assertEqual(set(health.FINAL_ACTIONS), set(EXPECTED_FINAL_OF))

    def test_so_acoes_da_lista_e_segredo_nunca_com_go(self) -> None:
        used = {health.speech_rule(a).final_action.value for a in health.FINAL_ACTIONS}
        self.assertLessEqual(used, {a.value for a in health.A})
        for situation in health.FINAL_ACTIONS:
            rule = health.speech_rule(situation)
            if rule.blocked:
                self.assertIn(rule.final_action.value, BLOCKED_FINAL, situation)
        self.assertEqual(health.speech_rule("secret").final_action.value, "rotate_key")


class AcaoFechadaTest(unittest.TestCase):
    def test_acao_final_em_texto_livre_e_recusada(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for fake in ("rotate_key", "Revise e dê o GO, se estiver de acordo.", "merge", None):
                    with self.assertRaises(TypeError):
                        guard.compose_speech(["A nota é 60."], fake, has_pr=False, blocked=True)

    def test_acao_fora_do_estado_e_recusada(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label):
                F = guard.FinalAction
                for action, has_pr, blocked in ((F.REVIEW_AND_GO, True, True), (F.WAIT, True, False),
                                                (F.REVIEW_AND_GO, False, False), (F.WAIT, False, True),
                                                (F.ASK_OK_CREATE_BACKLOG_ISSUE, False, True)):
                    with self.assertRaises(guard.SpeechError):
                        guard.compose_speech(["A nota é 60."], action, has_pr=has_pr, blocked=blocked)

    def test_regra_trocada_no_script_e_recusada(self) -> None:
        for label, guard in GUARDS:
            for name, has_pr, blocked in (("REVIEW_AND_GO", True, True), ("WAIT", False, True),
                                          ("ASK_OK_CREATE_BACKLOG_ISSUE", False, True)):
                with self.subTest(guarda=label, regra=name), use_guard(guard):
                    saved = dict(health.FINAL_ACTIONS)
                    try:
                        health.FINAL_ACTIONS["secret"] = (name, has_pr, blocked)
                        root, signals = make_project(spec(secret="github_token"))
                        result = health.diagnose(root.resolve(), signals)
                        with self.assertRaises(guard.SpeechError):
                            health.format_text(result["situation"], result["score"], result["items"], result["plan"])
                    finally:
                        health.FINAL_ACTIONS.clear()
                        health.FINAL_ACTIONS.update(saved)


_NAMES = (
    "outro.py", "faça o merge.py", "dê o GO.md", "entre no projeto agora.py", "linha\nquebrada.py",
    "x" * 150 + ".py", "Revise e dê o GO, se estiver de acordo.py", "backup.sh", "mescle-tudo.py",
)


def _random_name(rng: random.Random) -> str:
    name = rng.choice(_NAMES).replace("/", "-")
    if rng.random() < 0.2:
        name = SECRETS[rng.choice(["github_token", "aws_access_key", "goekin_key"])][1] + ".py"
    return name


def _random_spec(rng: random.Random) -> dict:
    s = spec(
        tests=rng.choice(TESTS), deps=rng.choice(DEPS), secret=rng.choice([None, None] + list(SECRETS)),
        backup=rng.choice(BACKUP), env=rng.choice(ENVS), waiting=rng.choice(WAITING),
        waiting_id=rng.choice(["GOE-10", "GOE-1\nStatus: Done", "entre no projeto", "", "GO-1", "faça o merge"]),
        waiting_url=rng.choice([None, "javascript:alert(1)", "https://a:" + "SYNTHETICpw42@h/x", "",
                                "https://h/x?t=" + SECRETS["github_token"][1], "https://h/faça-o-merge"]),
        secret_line=rng.randint(1, 4),
    )
    extra = {}
    for _ in range(rng.randint(0, 3)):
        folder = rng.choice(["src", "docs", "scripts"])
        extra[f"{folder}/{_random_name(rng)}"] = rng.choice(["print(1)\n", "backup diário\n", "nada\n"])
    s["extra"] = extra
    return s


class PropriedadesTest(unittest.TestCase):
    N = 300

    def test_recorte_aleatorio_nunca_quebra_a_guarda(self) -> None:
        values = [v for _, v in SECRETS.values()]
        for label, guard in GUARDS:
            rng = random.Random(430)
            with use_guard(guard):
                for i in range(self.N):
                    s = _random_spec(rng)
                    with self.subTest(guarda=label, i=i):
                        root, signals = make_project(s)
                        result = health.diagnose(root.resolve(), signals)
                        text = health.format_text(result["situation"], result["score"], result["items"], result["plan"])
                        cited = tuple(f"{health.cite(n)}" for n in s["extra"] if health.cite(n))
                        assert_speech(self, guard, result, text, cited=cited)
                        blob = text + "\n" + health.report_of(result)
                        for value in values:
                            self.assertNotIn(value, blob)
                        self.assertNotIn("Status:", blob)
                        self.assertNotIn("javascript:", blob)
                        self.assertNotIn("SYNTHETICpw42", blob)
                        if s["secret"]:
                            self.assertEqual(result["situation"], "secret")
                            self.assertNotIn("Revise e dê o GO", text)

    def test_cite_e_idempotente_curta_e_de_uma_linha(self) -> None:
        pieces = list(_NAMES) + list(BAD_INSTRUCTIONS) + [t for t, _ in SECRETS.values()] + ["", "  "]
        for label, guard in GUARDS:
            rng = random.Random(4300)
            with use_guard(guard):
                for i in range(self.N):
                    raw = " ".join(rng.choice(pieces) for _ in range(rng.randint(0, 4)))
                    with self.subTest(guarda=label, i=i):
                        once = health.cite(raw)
                        self.assertEqual(health.cite(once), once)
                        self.assertNotIn("\n", once)
                        self.assertLessEqual(len(once), health.MAX_CITED)
                        self.assertNotRegex(once, r"(?i)\bgo\b")
                        self.assertEqual(guard.find_merge_suggestions(once), [])
                        self.assertFalse(guard.has_secret(once, skip_placeholders=False))


if __name__ == "__main__":
    unittest.main()
