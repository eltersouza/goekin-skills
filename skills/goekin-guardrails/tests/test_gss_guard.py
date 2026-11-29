#!/usr/bin/env python3
"""Testes do contrato gss-guard/1 (segredos por família e guarda de merge).

Todos os valores são sintéticos e montados por concatenação, para nenhum
formato de chave aparecer inteiro no código.
"""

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

import gss_guard  # noqa: E402

S = "SYNTHETIC"  # nada de "example"/"fake"/"sample", que contam como placeholder


def _jwt() -> str:
    return "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJ" + "zdWIiOiJzeW50aGV0aWMifQ" + "." + "c3ludGhldGljc2ln"


# família -> lista de (linha de código, valor que precisa sumir)
POSITIVE: dict[str, list[tuple[str, str]]] = {
    "private_key": [
        ("-----BEGIN " + "RSA PRIVATE KEY-----", "-----BEGIN " + "RSA PRIVATE KEY-----"),
        ("-----BEGIN " + "OPENSSH PRIVATE KEY-----", "-----BEGIN " + "OPENSSH PRIVATE KEY-----"),
    ],
    "jwt": [(f"x = '{_jwt()}'", _jwt())],
    "slack_token": [
        (f"x = '{'xox' + c + '-'}{S}1234567890'", "xox" + c + "-" + S + "1234567890") for c in "abprs"
    ],
    "openai_project_key": [(f"x = '{'sk-' + 'proj-'}{S}abcdefghijklmnop'", "sk-" + "proj-" + S + "abcdefghijklmnop")],
    "openai_key": [(f"x = '{'sk-'}{S}abcdefghijklmnop'", "sk-" + S + "abcdefghijklmnop")],
    "github_pat": [(f"x = '{'github_' + 'pat_'}{S}0123456789abcdefgh'", "github_" + "pat_" + S + "0123456789abcdefgh")],
    "github_token": [
        (f"x = '{'gh' + c + '_'}{S}0123456789abcdef'", "gh" + c + "_" + S + "0123456789abcdef") for c in "pousr"
    ],
    "stripe_secret_key": [
        (f"x = '{'sk_' + env + '_'}{S}0123456789'", "sk_" + env + "_" + S + "0123456789") for env in ("live", "test")
    ],
    "stripe_restricted_key": [
        (f"x = '{'rk_' + env + '_'}{S}0123456789'", "rk_" + env + "_" + S + "0123456789") for env in ("live", "test")
    ],
    "webhook_secret": [(f"x = '{'whsec' + '_'}{S}0123456789'", "whsec" + "_" + S + "0123456789")],
    "goekin_key": [(f"x = '{'gk' + '_'}{S}0123456789'", "gk" + "_" + S + "0123456789")],
    "supabase_secret": [(f"x = '{'sb_' + 'secret_'}{S}0123456789'", "sb_" + "secret_" + S + "0123456789")],
    "aws_access_key": [("x = '" + "AKIA" + "SYNTHETIC0123456" + "'", "AKIA" + "SYNTHETIC0123456")],
    "bearer_token": [
        ("Authorization: " + "Bearer " + S + "tok3n0123456789", S + "tok3n0123456789"),
        ("curl -H 'authorization: " + "bearer " + S + "abcdefghijk.lmn'", S + "abcdefghijk.lmn"),
    ],
    "url_password": [
        ("DATABASE_URL=postgres://app:" + S + "pw42@db.internal:5432/app", S + "pw42"),
        ("redis://default:" + S + "r3d1s9@cache:6379", S + "r3d1s9"),
    ],
    "public_env_secret": [
        ("NEXT_PUBLIC_" + "STRIPE_SECRET_KEY=" + S + "value1", S + "value1"),
        ("VITE_" + "SUPABASE_SERVICE_ROLE=" + S + "value2", S + "value2"),
        ("EXPO_PUBLIC_" + "ADMIN_PASSWORD=" + S + "value3", S + "value3"),
    ],
    "password_assignment": [
        ("password = " + S + "q7w8e9r0", S + "q7w8e9r0"),
        ('api_key: "' + S + 'apikey99"', S + "apikey99"),
        ("senha=" + S + "z1x2c3v4", S + "z1x2c3v4"),
    ],
}

# família -> textos parecidos que NÃO são segredo dessa família (nem de nenhuma)
NEGATIVE: dict[str, list[str]] = {
    "private_key": ["-----BEGIN " + "PUBLIC KEY-----", "-----BEGIN CERTIFICATE-----"],
    "jwt": ["eyJ" + "abc.def", "x = 'eyJhbGciOiJIUzI1NiJ9'"],
    "slack_token": ["xoxz-" + S + "1234567890", "xoxb-" + "short"],
    "openai_project_key": ["sk-" + "proj-" + "short"],
    "openai_key": ["sk-" + "short", "risk-" + S + "abcdefghijklmnop"],
    "github_pat": ["github_" + "pat_" + "short"],
    "github_token": ["ghx_" + S + "0123456789abcdef", "ghp_" + "short"],
    "stripe_secret_key": ["pk_" + "live_" + S + "0123456789", "sk_" + "prod_" + S + "0123456789"],
    "stripe_restricted_key": ["rk_" + "prod_" + S + "0123456789", "rk_" + "live_" + "short"],
    "webhook_secret": ["whsec" + "_short"],
    "goekin_key": ["gk" + "_short", "ngk_" + S + "0123456789"],
    "supabase_secret": ["sb_" + "publishable_" + S + "0123456789"],
    "aws_access_key": ["AKIA" + "123"],
    "bearer_token": ["Authorization: Bearer <token>", "bearer abc"],
    "url_password": ["https://goekin.com/docs", "postgres://app@db:5432/app", "postgres://app:${DB_PASSWORD}@db/app"],
    "public_env_secret": ["NEXT_PUBLIC_" + "API_URL=https://api.goekin.com", "NEXT_PUBLIC_" + "SUPABASE_ANON_KEY=abc"],
    "password_assignment": ["password = curta", 'password = os.environ["DB_PASSWORD"]', "token = <seu-token-aqui>"],
}


class SecretFamilyTests(unittest.TestCase):
    def test_contract_name_and_families(self) -> None:
        self.assertEqual(gss_guard.CONTRACT, "gss-guard/1")
        self.assertEqual(set(gss_guard.FAMILY_IDS), set(POSITIVE))
        self.assertEqual(set(gss_guard.FAMILY_IDS), set(NEGATIVE))
        self.assertEqual(gss_guard.REDACTION_FORMAT, "[REDACTED:{family}]")

    def test_each_family_is_detected_with_its_id(self) -> None:
        for family, cases in POSITIVE.items():
            for line, value in cases:
                with self.subTest(family=family, line=line[:24]):
                    hits = gss_guard.find_secrets(line)
                    self.assertTrue(hits, f"{family} não detectada")
                    self.assertEqual(hits[0].family, family)
                    self.assertFalse(hasattr(hits[0], "value"))
                    self.assertTrue(gss_guard.has_secret(line))

    def test_each_family_negative(self) -> None:
        for family, texts in NEGATIVE.items():
            for text in texts:
                with self.subTest(family=family, text=text[:24]):
                    self.assertEqual(gss_guard.find_secrets(text), [], text)

    def test_redact_hides_value_per_family_and_never_echoes_part_of_it(self) -> None:
        for family, cases in POSITIVE.items():
            for line, value in cases:
                with self.subTest(family=family, line=line[:24]):
                    out = gss_guard.redact(line)
                    self.assertIn(f"[REDACTED:{family}]", out)
                    self.assertNotIn(value, out)
                    if family != "private_key":
                        rest = re.sub(r"\[REDACTED:[a-z_]+\]", "", out)
                        for i in range(0, max(1, len(value) - 3)):
                            self.assertNotIn(value[i : i + 4], rest, "sobrou um pedaço do valor")

    def test_redacted_text_is_clean_and_redact_is_idempotent(self) -> None:
        for family, cases in POSITIVE.items():
            for line, _value in cases:
                with self.subTest(family=family, line=line[:24]):
                    once = gss_guard.redact(line)
                    self.assertEqual(gss_guard.find_secrets(once, skip_placeholders=False), [])
                    self.assertEqual(gss_guard.redact(once), once)

    def test_redact_keeps_the_rest_of_the_text(self) -> None:
        line = POSITIVE["url_password"][0][0]
        self.assertEqual(
            gss_guard.redact(line),
            "DATABASE_URL=postgres://app:[REDACTED:url_password]@db.internal:5432/app",
        )
        bearer = POSITIVE["bearer_token"][0][0]
        self.assertEqual(gss_guard.redact(bearer), "Authorization: Bearer [REDACTED:bearer_token]")

    def test_redact_full_private_key_block(self) -> None:
        block = (
            "-----BEGIN " + "PRIVATE KEY-----\n" + S + "BODYLINE1\n" + S + "BODYLINE2\n-----END " + "PRIVATE KEY-----\n"
        )
        out = gss_guard.redact("antes\n" + block + "depois\n")
        self.assertEqual(out, "antes\n[REDACTED:private_key]\ndepois\n")

    def test_redact_hides_even_placeholder_looking_values(self) -> None:
        out = gss_guard.redact("TOKEN = 'ghp_" + "example" + "0123456789abcdefgh'")
        self.assertIn("[REDACTED:github_token]", out)

    def test_find_skips_placeholders_but_not_public_env_secret(self) -> None:
        self.assertEqual(gss_guard.find_secrets("TOKEN = 'ghp_" + "example" + "0123456789abcdefgh'"), [])
        hits = gss_guard.find_secrets("const k = process.env." + "NEXT_PUBLIC_" + "STRIPE_SECRET_KEY")
        self.assertEqual([h.family for h in hits], ["public_env_secret"])

    def test_several_secrets_in_one_text_get_lines(self) -> None:
        text = POSITIVE["jwt"][0][0] + "\nok\n" + POSITIVE["goekin_key"][0][0] + "\n"
        hits = gss_guard.find_secrets(text)
        self.assertEqual([(h.family, h.line) for h in hits], [("jwt", 1), ("goekin_key", 3)])
        out = gss_guard.redact(text)
        self.assertEqual(out.count("[REDACTED:"), 2)


# sinônimo -> frases que sugerem merge (com conjugações)
MERGE_POSITIVE: dict[str, list[str]] = {
    "merge": ["Pode fazer o merge.", "Mergeie a branch.", "Já pode mergear.", "Merge it now."],
    "mesclar": ["Pode mesclar a mudança.", "Mescle agora.", "A branch foi mesclada, siga."],
    "integrar": ["Pode integrar a mudança ao projeto.", "Integre a branch."],
    "juntar": ["Junte a mudança ao projeto.", "Pode juntar na main."],
    "entrar_no_projeto": ["Pode entrar no projeto agora.", "A correção entra no projeto hoje.", "Deixe entrar já no projeto."],
    "entrar_na_main": ["Pode entrar na main.", "Entre na master."],
    "autorizar_a_entrada": ["Pode autorizar a entrada desta mudança.", "Libere a entrada.", "Autorize a entrada no projeto."],
    "subir_para_a_main": ["Suba para a main.", "Pode subir a mudança pra main."],
    "colocar_na_main": ["Coloque na main.", "Pode botar em produção.", "Coloque no ar."],
    "aprovar_e_publicar": ["Aprove e publique.", "Pode aprovar a mudança e publicar."],
    "publicar": ["Publique a mudança.", "Pode publicar em produção."],
    "deploy": ["Faça o deploy.", "Pode deployar.", "Deploy it."],
    "land": ["Land the PR.", "It can be landed now."],
    "ship": ["Ship it.", "Ready to be shipped."],
    "squash": ["Pode dar squash.", "Squash the commits.", "Pode squashar."],
    "rebase_and_merge": ["Use rebase-and-merge.", "Rebase and merge now."],
    "integrate": ["Integrate the branch.", "You can integrate this change into main."],
    "push_to_main": ["Push to main.", "Pode dar push na main."],
    "approve_and_publish": ["Approve and release.", "Approve the PR and deploy it."],
    "accept_the_pr": ["Aceite o PR.", "Accept the pull request."],
}

MERGE_NEGATIVE = [
    "Nunca faça o merge sozinho.",
    "A mudança ainda não deve entrar no projeto.",
    "Sem mesclar nada por enquanto.",
    "Do not merge yet.",
    "Never ship without review.",
    "Junte os prints da tela.",
    "Integre os testes ao relatório.",
    "Veja a landing page.",
    "Revise e dê o GO, se estiver de acordo.",
    "Peça uma revisão desta mudança a outra pessoa, e só então repita esta checagem.",
    "A entrada no projeto ainda depende da sua decisão.",
    "Se isso for adiante, essa chave pode vazar.",
    "Peça para abrir a proposta de mudança e, quando ela estiver aberta, revise e dê o GO.",
]


class MergeGuardTests(unittest.TestCase):
    def test_synonym_ids_are_the_contract(self) -> None:
        self.assertEqual(set(gss_guard.SYNONYM_IDS), set(MERGE_POSITIVE))
        self.assertEqual(gss_guard.GO_ACTION, "revise e dê o GO")

    def test_each_synonym_is_caught_with_its_id(self) -> None:
        for synonym, phrases in MERGE_POSITIVE.items():
            for phrase in phrases:
                with self.subTest(synonym=synonym, phrase=phrase):
                    ids = {hit.synonym for hit in gss_guard.find_merge_suggestions(phrase)}
                    self.assertIn(synonym, ids, phrase)
                    codes = {p.code for p in gss_guard.check_speech(phrase, has_pr=False)}
                    self.assertIn("merge_suggestion", codes)

    def test_negated_and_innocent_phrases_pass(self) -> None:
        for phrase in MERGE_NEGATIVE:
            with self.subTest(phrase=phrase):
                self.assertEqual(gss_guard.find_merge_suggestions(phrase), [], phrase)

    def test_negation_only_counts_in_the_same_clause(self) -> None:
        for phrase in ("Não espere, faça o merge.", "Nada de esperar; pode mesclar.", "Não precisa esperar e pode fazer o merge."):
            with self.subTest(phrase=phrase):
                self.assertTrue(gss_guard.find_merge_suggestions(phrase), phrase)

    def test_pr_requires_go_action_in_last_sentence(self) -> None:
        ok = "A checagem passou. Revise e dê o GO, se estiver de acordo."
        self.assertEqual(gss_guard.check_speech(ok, has_pr=True), [])
        self.assertEqual(gss_guard.check_speech("Revise e de o GO.", has_pr=True), [])
        for bad in (
            "A checagem passou. Pode seguir quando quiser.",
            "Revise e dê o GO. Depois avise a equipe.",
            "A checagem passou.",
            "",
        ):
            with self.subTest(bad=bad):
                codes = [p.code for p in gss_guard.check_speech(bad, has_pr=True)]
                self.assertEqual(codes, ["missing_go_action"])

    def test_blocked_closes_with_the_fix_never_with_go(self) -> None:
        fix = "A mudança não tem teste. Peça para incluir um teste."
        self.assertEqual(gss_guard.check_speech(fix, has_pr=True, blocked=True), [])
        codes = [p.code for p in gss_guard.check_speech("Falta teste. Revise e dê o GO.", has_pr=True, blocked=True)]
        self.assertEqual(codes, ["go_while_blocked"])
        codes = [p.code for p in gss_guard.check_speech("Pode mesclar. Peça um teste.", has_pr=True, blocked=True)]
        self.assertEqual(codes, ["merge_suggestion"])

    def test_without_pr_go_is_not_required(self) -> None:
        self.assertEqual(gss_guard.check_speech("A checagem passou. Peça para abrir a proposta.", has_pr=False), [])

    def test_pr_with_go_but_merge_suggested_still_fails(self) -> None:
        codes = [p.code for p in gss_guard.check_speech("Pode mesclar a branch. Revise e dê o GO.", has_pr=True)]
        self.assertEqual(codes, ["merge_suggestion"])


class FalasAndSkillTests(unittest.TestCase):
    def test_falas_pass_the_merge_guard(self) -> None:
        text = (SKILL_DIR / "references" / "falas.md").read_text(encoding="utf-8")
        chunks = text.split("## ")[1:]
        self.assertGreaterEqual(len(chunks), 6)
        with_pr = 0
        for chunk in chunks:
            title, _, body = chunk.partition("\n")
            body = body.strip()
            has_pr = "com-proposta" in title
            blocked = "bloqueio" in title and not title.startswith("sem-")
            with_pr += has_pr
            with self.subTest(fala=title):
                if blocked:
                    self.assertEqual(gss_guard.check_speech(body, has_pr=True, blocked=True), [], title)
                else:
                    self.assertEqual(gss_guard.check_speech(body, has_pr=has_pr), [], title)
        self.assertGreaterEqual(with_pr, 1)

    def test_skill_and_readme_document_the_contract(self) -> None:
        for name in ("SKILL.md", "README.md"):
            text = (SKILL_DIR / name).read_text(encoding="utf-8")
            with self.subTest(arquivo=name):
                for needle in ("gss-guard/1", "gss_guard.py", "find_secrets", "redact", "check_speech", "revise e dê o GO"):
                    self.assertIn(needle, text)
        readme = (SKILL_DIR / "README.md").read_text(encoding="utf-8")
        for fid in gss_guard.FAMILY_IDS:
            self.assertIn(f"`{fid}`", readme)
        for sid in gss_guard.SYNONYM_IDS:
            self.assertIn(f"`{sid}`", readme)
        self.assertIn("[REDACTED:<id", readme)
        self.assertIn("load_gss_guard", readme)
        self.assertIn("fallback", readme)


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
        self.assertEqual(data["contract"], "gss-guard/1")
        self.assertEqual([f["id"] for f in data["secret_families"]], list(gss_guard.FAMILY_IDS))
        self.assertEqual([s["id"] for s in data["merge_synonyms"]], list(gss_guard.SYNONYM_IDS))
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
        self.assertEqual(json.loads(scan.stdout), [{"family": "github_pat", "label": "token pessoal do GitHub", "line": 1}])
        self.assertEqual(_cli("scan-secrets", stdin="nada aqui\n").returncode, 0)

    def test_check_speech_command(self) -> None:
        self.assertEqual(_cli("check-speech", "--has-pr", stdin="Revise e dê o GO.").returncode, 0)
        bad = _cli("check-speech", "--has-pr", stdin="Pode seguir.")
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(json.loads(bad.stdout)[0]["code"], "missing_go_action")
        self.assertEqual(_cli("check-speech", "--has-pr", "--blocked", stdin="Peça um teste.").returncode, 0)
        blocked = _cli("check-speech", "--has-pr", "--blocked", stdin="Revise e dê o GO.")
        self.assertEqual(json.loads(blocked.stdout)[0]["code"], "go_while_blocked")
        merge = _cli("check-speech", stdin="Pode entrar no projeto agora.")
        self.assertEqual(merge.returncode, 2)
        self.assertEqual(json.loads(merge.stdout)[0]["code"], "merge_suggestion")
        line, value = POSITIVE["jwt"][0]
        leak = _cli("check-speech", stdin="Pode mesclar " + line)
        self.assertNotIn(value, leak.stdout + leak.stderr)


if __name__ == "__main__":
    unittest.main()
