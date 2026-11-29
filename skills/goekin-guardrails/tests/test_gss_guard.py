#!/usr/bin/env python3
"""Testes do contrato gss-guard/2: segredos por família, redação, contrato e CLI."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gss_guard  # noqa: E402
from corpus import (  # noqa: E402
    LINE_HINTS,
    NEGATIVE,
    POSITIVE,
    S,
    VALUE_PLACEHOLDERS,
    github_token,
)

EXPECTED_FAMILIES = (
    "private_key", "jwt", "slack_token", "openai_project_key", "openai_key", "github_pat", "github_token",
    "stripe_secret_key", "stripe_restricted_key", "webhook_secret", "goekin_key", "supabase_secret",
    "aws_access_key", "bearer_token", "url_password", "public_env_secret", "password_assignment",
)


def _leftovers(value: str, line: str, out: str) -> list[str]:
    """Pedaços do valor (4 caracteres) que sobraram na saída além do que já havia fora do valor."""
    context = line.replace(value, "")
    clean = re.sub(r"\[REDACTED:[a-z_]+\]", "", out)
    pieces = {value[i : i + 4] for i in range(0, max(len(value) - 3, 0))}
    return sorted(p for p in pieces if clean.count(p) > context.count(p))


class ContractTests(unittest.TestCase):
    def test_name_version_and_families(self) -> None:
        self.assertEqual(gss_guard.CONTRACT, "gss-guard/2")
        self.assertEqual(gss_guard.CONTRACT_NAME, "gss-guard")
        self.assertEqual(gss_guard.CONTRACT_VERSION, 2)
        self.assertEqual(gss_guard.FAMILY_IDS, EXPECTED_FAMILIES)
        self.assertEqual(gss_guard.REDACTION_FORMAT, "[REDACTED:{family}]")

    def test_contract_dict_codes(self) -> None:
        data = gss_guard.contract()
        self.assertEqual(data["contract"], "gss-guard/2")
        self.assertEqual(data["version"], 2)
        self.assertEqual(data["exit_codes"], {"ok": 0, "usage_error": 1, "found": 2})
        self.assertEqual(
            data["speech_codes"],
            ["merge_suggestion", "missing_go_action", "go_while_blocked", "unknown_final_action", "action_not_allowed"],
        )
        self.assertEqual(data["merge_lint"], "best_effort")
        self.assertEqual(data["blocked_actions"], ["fix", "rotate_key"])
        self.assertEqual([a["id"] for a in data["final_actions"]], list(gss_guard.FINAL_ACTION_IDS))


class SecretFamilyTests(unittest.TestCase):
    def test_each_family_is_detected_with_its_id(self) -> None:
        self.assertEqual(set(POSITIVE), set(EXPECTED_FAMILIES))
        for family, samples in POSITIVE.items():
            for line, _value in samples:
                with self.subTest(familia=family, linha=line):
                    self.assertIn(family, [h.family for h in gss_guard.find_secrets(line)])

    def test_each_family_negative(self) -> None:
        for family, samples in NEGATIVE.items():
            for line in samples:
                with self.subTest(familia=family, linha=line):
                    self.assertEqual(gss_guard.find_secrets(line), [])

    def test_redact_hides_value_per_family_and_never_echoes_part_of_it(self) -> None:
        for family, samples in POSITIVE.items():
            for line, value in samples:
                with self.subTest(familia=family, linha=line):
                    out = gss_guard.redact(line)
                    self.assertNotIn(value, out)
                    self.assertIn(f"[REDACTED:{family}]", out)
                    if family != "private_key":
                        self.assertEqual(_leftovers(value, line, out), [], out)

    def test_url_password_with_at_slash_and_without_user_leaves_nothing(self) -> None:
        cases = {
            "postgres://app:" + "Ab" + "cd@ef" + "ghQ@db:5432/x": "postgres://app:[REDACTED:url_password]@db:5432/x",
            "postgres://app:" + "pa/ss" + "w0rd@db/x": "postgres://app:[REDACTED:url_password]@db/x",
            "redis://:" + "pw" + "1234@cache:6379": "redis://:[REDACTED:url_password]@cache:6379",
        }
        for line, expected in cases.items():
            with self.subTest(linha=expected):
                self.assertEqual(gss_guard.redact(line), expected)

    def test_url_password_minimum_is_three(self) -> None:
        self.assertEqual(gss_guard.URL_PASSWORD_MIN, 3)
        self.assertTrue(gss_guard.has_secret("redis://:" + "abc" + "@h"))
        self.assertFalse(gss_guard.has_secret("redis://:" + "ab" + "@h"))

    def test_password_minimum_is_eight_and_case_insensitive(self) -> None:
        self.assertEqual(gss_guard.PASSWORD_MIN, 8)
        self.assertTrue(gss_guard.has_secret("PASSWORD=" + "Ab3dE5g7"))
        self.assertTrue(gss_guard.has_secret("password=" + "Ab3dE5g7"))
        self.assertFalse(gss_guard.has_secret("password=" + "Ab3dE5g"))

    def test_raw_secret_key_and_service_role_key(self) -> None:
        for name in ("SECRET_KEY", "SUPABASE_SERVICE_ROLE_KEY", "STRIPE_SECRET_KEY", "PRIVATE_KEY", "DJANGO_SECRET_KEY"):
            line = f"{name}=" + S + "raw0value"
            with self.subTest(nome=name):
                self.assertEqual(gss_guard.redact(line), f"{name}=[REDACTED:password_assignment]")

    def test_redacted_text_is_clean_and_redact_is_idempotent(self) -> None:
        for samples in POSITIVE.values():
            for line, _value in samples:
                once = gss_guard.redact(line)
                with self.subTest(linha=line):
                    self.assertEqual(gss_guard.redact(once), once)
                    self.assertEqual(gss_guard.find_secrets(once, skip_placeholders=False), [])

    def test_redact_keeps_the_rest_of_the_text(self) -> None:
        text = "antes\nx = '" + github_token() + "'\ndepois"
        self.assertEqual(gss_guard.redact(text), "antes\nx = '[REDACTED:github_token]'\ndepois")

    def test_redact_full_private_key_block(self) -> None:
        block = "-----BEGIN " + "PRIVATE KEY-----\nMIIBVQIBADANBgkq\n-----END " + "PRIVATE KEY-----"
        out = gss_guard.redact("k = '''" + block + "'''")
        self.assertNotIn("MIIBVQIBADANBgkq", out)
        self.assertIn("[REDACTED:private_key]", out)

    def test_several_secrets_in_one_text_get_lines(self) -> None:
        text = "a\nx = '" + github_token() + "'\nb\nAuthorization: Bearer " + S + "tok3n0123456789\n"
        hits = gss_guard.find_secrets(text)
        self.assertEqual([(h.family, h.line) for h in hits], [("github_token", 2), ("bearer_token", 4)])


class PlaceholderTests(unittest.TestCase):
    """Placeholder decide-se pelo VALOR; marca na linha só rebaixa a confiança (QA, ressalva 5)."""

    def test_each_line_hint_keeps_the_hit_with_low_confidence(self) -> None:
        self.assertEqual(gss_guard.PLACEHOLDER_HINTS, LINE_HINTS)
        for hint in LINE_HINTS:
            line = f"x = '{github_token()}'  # {hint} remover"
            with self.subTest(marca=hint):
                hits = gss_guard.find_secrets(line)
                self.assertEqual([(h.family, h.confidence) for h in hits], [("github_token", "low")])

    def test_line_without_hint_is_high_confidence(self) -> None:
        hits = gss_guard.find_secrets(f"x = '{github_token()}'")
        self.assertEqual([h.confidence for h in hits], ["high"])

    def test_todo_dollar_and_lt_lines_do_not_hide_real_secrets(self) -> None:
        cases = [
            (f"x = '{github_token()}'  # todo remover", "github_token"),
            ("curl $URL -H 'Authorization: Bearer " + S + "tok3n0123456789'", "bearer_token"),
            ("<li>" + "AKIA" + "SYNTHETIC0123456" + "</li>", "aws_access_key"),
            ("todo o código usa password=" + S + "abc12345", "password_assignment"),
        ]
        for line, family in cases:
            with self.subTest(linha=family):
                self.assertIn(family, [h.family for h in gss_guard.find_secrets(line)])

    def test_value_placeholders_are_skipped_but_redacted(self) -> None:
        for line in VALUE_PLACEHOLDERS:
            with self.subTest(linha=line):
                self.assertEqual(gss_guard.find_secrets(line), [])
                self.assertIn("[REDACTED:", gss_guard.redact(line))

    def test_public_env_secret_is_never_a_placeholder(self) -> None:
        line = "NEXT_PUBLIC_" + "SECRET_KEY=<sua-chave>"
        self.assertEqual([h.family for h in gss_guard.find_secrets(line)], ["public_env_secret"])


def _cli(*args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "gss_guard.py"), *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


class CliTests(unittest.TestCase):
    def test_contract_command(self) -> None:
        done = _cli("contract")
        self.assertEqual(done.returncode, 0, done.stderr)
        data = json.loads(done.stdout)
        self.assertEqual(data, json.loads(json.dumps(gss_guard.contract(), ensure_ascii=False)))
        self.assertEqual(data["contract"], "gss-guard/2")
        self.assertEqual(data["go_action"], "revise e dê o GO")

    def test_redact_and_scan_never_echo(self) -> None:
        line, value = POSITIVE["github_pat"][0]
        done = _cli("redact", stdin=line + "\n")
        self.assertEqual(done.returncode, 0)
        self.assertNotIn(value, done.stdout + done.stderr)
        self.assertIn("[REDACTED:github_pat]", done.stdout)
        scan = _cli("scan-secrets", stdin=line + "\n")
        self.assertEqual(scan.returncode, 2)
        self.assertNotIn(value, scan.stdout + scan.stderr)
        self.assertEqual(
            json.loads(scan.stdout),
            [{"family": "github_pat", "label": "token pessoal do GitHub", "line": 1, "confidence": "high"}],
        )
        self.assertEqual(_cli("scan-secrets", stdin="nada aqui\n").returncode, 0)

    def test_check_speech_command(self) -> None:
        go = gss_guard.FINAL_ACTION_TEMPLATES[gss_guard.FinalAction.REVIEW_AND_GO]
        fix = gss_guard.FINAL_ACTION_TEMPLATES[gss_guard.FinalAction.FIX]
        self.assertEqual(_cli("check-speech", "--has-pr", stdin="Tudo certo.\n" + go).returncode, 0)
        bad = _cli("check-speech", "--has-pr", stdin="Pode seguir.")
        self.assertEqual(bad.returncode, 2)
        self.assertEqual({p["code"] for p in json.loads(bad.stdout)}, {"unknown_final_action", "missing_go_action"})
        self.assertEqual(_cli("check-speech", "--has-pr", "--blocked", stdin="Falta teste.\n" + fix).returncode, 0)
        blocked = _cli("check-speech", "--has-pr", "--blocked", stdin=go)
        self.assertIn("go_while_blocked", [p["code"] for p in json.loads(blocked.stdout)])
        merge = _cli("check-speech", stdin="Pode entrar no projeto agora.\n" + fix)
        self.assertEqual(merge.returncode, 2)
        self.assertEqual(json.loads(merge.stdout)[0]["code"], "merge_suggestion")
        line, value = POSITIVE["jwt"][0]
        leak = _cli("check-speech", stdin="Pode mesclar " + line)
        self.assertNotIn(value, leak.stdout + leak.stderr)

    def test_lint_doc_command(self) -> None:
        self.assertEqual(_cli("lint-doc", stdin="# T\n\nRode os testes.\n").returncode, 0)
        bad = _cli("lint-doc", stdin="# T\n\nDepois, mescle a mudança.\n")
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(json.loads(bad.stdout)[0]["synonym"], "mesclar")
        self.assertEqual(_cli("frobnicate").returncode, 2)  # argparse: uso errado


if __name__ == "__main__":
    unittest.main()
