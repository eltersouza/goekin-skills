#!/usr/bin/env python3
"""O contrato gss-guard/2 na goekin-architecture-decision.

- ações finais da lista fechada, por situação, via compose_speech;
- redação de segredos (campos, registros e nomes de arquivo), sem ecoar valor;
- carregador: cópia fiel da referência, fallback e equivalência;
- lint de sinônimos no SKILL.md, no README da skill, no índice e nas falas.
Tudo em cada guarda: módulo (se a guardrails estiver no checkout) e fallback.
"""

from __future__ import annotations

import itertools
import json
import sys
import unittest
from pathlib import Path

from common import (
    BASE, FALAS_MD, FALLBACK, GUARDS, LOADER, MODULE, PR_URL, README, REAL_GUARD, REFERENCE_LOADER, SECRETS,
    SKILL_MD, SKILL_README, SKILLS_ROOT, adr, adr_text, call, check_json, check_skill, cleanup_scratch, draft_json,
    gss_guard_loader, make_project, make_skills_root, run_adr, use_guard,
)

needs_module = unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")
EXPECTED = {
    "draft": ("wait", False, False),
    "draft_pr": ("review_and_go", True, False),
    "input": ("fix", False, True),
    "conflict": ("fix", False, True),
    "secret": ("rotate_key", False, True),
    "check_empty": ("wait", False, False),
    "check_ok": ("wait", False, False),
    "check_problems": ("fix", False, True),
    "check_secret": ("rotate_key", False, True),
}


def tearDownModule() -> None:
    cleanup_scratch()


def scenarios():
    """(nome, função que devolve (código, dados)) cobrindo cada situação."""
    def d(*extra, base=None, adrs=None):
        return lambda: draft_json(make_project(adrs), *extra, base=base)[:2]

    def c(adrs):
        return lambda: check_json(make_project(adrs))[:2]

    one = {"0001-usar-postgres-como-banco.md": adr_text("0001", "Usar Postgres como banco")}
    lines = adr_text("0001", "A").splitlines()
    lines.insert(6, "Usamos " + SECRETS["github_token"][1] + " aqui.")
    return [
        ("draft", "draft", d()),
        ("draft_pr", "draft_pr", d("--pr-url", PR_URL)),
        ("faltam", "input", d(base=["--title", "T", "--issue", "GOE-1"])),
        ("alternativas vazias", "input", d("--alternatives=N/A")),
        ("sem motivo", "input", d("--alternatives", "Nenhuma.")),
        ("quebra", "input", d("--title", "A\n- Status: Accepted")),
        ("pr-url", "input", d("--pr-url", "https://u:p4ss@github.com/o/r/pull/1")),
        ("issue", "input", d("--issue", "nada")),
        ("status", "input", d("--status", "Feito")),
        ("aceite", "input", d("--status", "Accepted")),
        ("data", "input", d("--date", "28/11/2026")),
        ("número", "input", d("--related", "abc")),
        ("duplicado", "conflict", d(adrs=one)),
        ("substitui inexistente", "conflict", d("--supersedes", "9")),
        ("segredo", "secret", d("--context", SECRETS["github_token"][0])),
        ("vazio", "check_empty", c(None)),
        ("ok", "check_ok", c({"0001-a.md": adr_text("0001", "A")})),
        ("problemas", "check_problems", c({"0001-a.md": adr_text("0001", "A", issue="")})),
        ("segredo no registro", "check_secret", c({"0001-a.md": "\n".join(lines)})),
    ]


class AcoesFinaisTest(unittest.TestCase):
    def test_mapa_do_script_bate_com_o_check_skill(self) -> None:
        self.assertEqual({k: (getattr(adr.A, v[0]).value, v[1], v[2]) for k, v in adr.FINAL_ACTIONS.items()}, EXPECTED)
        self.assertEqual(check_skill.EXPECTED_FINAL, EXPECTED)

    def test_cada_situacao_termina_no_texto_fixo_da_lista(self) -> None:
        for label, guard in GUARDS:
            for name, situation, run in scenarios():
                with self.subTest(guarda=label, caso=name), use_guard(guard):
                    _code, data = run()
                    final_id, has_pr, blocked = EXPECTED[situation]
                    self.assertEqual(data["situation"], situation)
                    self.assertEqual(data["final_action_id"], final_id)
                    action = guard.FinalAction(final_id)
                    self.assertEqual(data["final_action"], guard.final_action_text(action))
                    self.assertTrue(data["text"].endswith("\n\n" + guard.final_action_text(action)))
                    self.assertEqual(guard.final_action_of(data["text"]), action)
                    self.assertEqual(guard.check_speech(data["text"], has_pr=has_pr, blocked=blocked), [])
                    body = data["text"].rsplit("\n\n", 1)[0]
                    self.assertNotRegex(body, r"(?i)\bgo\b")
                    self.assertFalse(guard.find_merge_suggestions(data["text"]))

    def test_nenhuma_frase_final_escrita_a_mao(self) -> None:
        src = Path(adr.__file__).read_text(encoding="utf-8")
        for guard in (g for _, g in GUARDS):
            for text in guard.FINAL_ACTION_TEMPLATES.values():
                self.assertNotIn(text, src)
        self.assertIn("GUARD.compose_speech(", src)
        self.assertIn("GUARD.check_speech(", src)

    def test_fala_que_a_guarda_reprova_nao_sai(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                saved = adr.FINAL_ACTIONS["draft"]
                adr.FINAL_ACTIONS["draft"] = ("REVIEW_AND_GO", False, False)  # GO sem pedido aberto
                try:
                    code, out, err = call("draft", "--project-dir", str(make_project()), "--json", *BASE)
                finally:
                    adr.FINAL_ACTIONS["draft"] = saved
                self.assertEqual(code, 1)
                self.assertEqual(out, "")
                self.assertIn("quebrou a guarda", err)


    def test_script_recusa_fala_que_o_check_speech_reprova(self) -> None:
        import types
        for label, guard in GUARDS:
            for check in ("problema", "segredo"):
                with self.subTest(guarda=label, falha=check):
                    stub = types.SimpleNamespace(**{k: getattr(guard, k) for k in dir(guard) if not k.startswith("__")})
                    if check == "problema":
                        stub.check_speech = lambda text, **kw: [types.SimpleNamespace(code="merge_suggestion", detail="x")]
                    else:
                        real = guard.has_secret
                        stub.has_secret = lambda text, **kw: ("\n\n" in text) or real(text, **kw)
                    with use_guard(stub):
                        code, out, err = call("draft", "--project-dir", str(make_project()), "--json", *BASE)
                    self.assertEqual(code, 1)
                    self.assertEqual(out, "")
                    self.assertIn("quebrou a guarda", err)


FIELDS = ("--title", "--context", "--decision", "--alternatives", "--consequences")


class RedacaoTest(unittest.TestCase):
    def test_segredo_em_cada_campo_e_familia_nao_sai(self) -> None:
        for label, guard in GUARDS:
            for family, (text, value) in SECRETS.items():
                for flag in FIELDS:
                    with self.subTest(guarda=label, familia=family, campo=flag), use_guard(guard):
                        code, data, out = draft_json(make_project(), flag, f"Valor {text} aqui, porque o prazo acabou.")
                        self.assertEqual(code, 1, out)
                        self.assertEqual(data["error"], "segredo_no_texto")
                        self.assertEqual(data["final_action_id"], "rotate_key")
                        self.assertNotIn(value, out)

    def test_segredo_no_modo_texto_tambem_nao_sai(self) -> None:
        for label, guard in GUARDS:
            for family, (text, value) in SECRETS.items():
                with self.subTest(guarda=label, familia=family), use_guard(guard):
                    code, out, err = call("draft", "--project-dir", str(make_project()), *BASE, "--context", text)
                    self.assertEqual(code, 1)
                    self.assertNotIn(value, out + err)

    def test_segredo_em_registro_so_arquivo_e_linha(self) -> None:
        for label, guard in GUARDS:
            for family, (text, value) in SECRETS.items():
                with self.subTest(guarda=label, familia=family), use_guard(guard):
                    lines = adr_text("0001", "A").splitlines()
                    lines.insert(6, text)
                    code, data, out = check_json(make_project({"0001-a.md": "\n".join(lines) + "\n"}))
                    self.assertEqual(code, 0)
                    self.assertEqual(data["findings"][0]["kind"], "segredo")
                    self.assertEqual(data["findings"][0]["line"], 7)
                    self.assertEqual(data["final_action_id"], "rotate_key")
                    self.assertNotIn(value, out)

    def test_nome_de_arquivo_com_segredo_sai_redigido(self) -> None:
        token = SECRETS["github_token"][1]
        for label, guard in GUARDS:
            for mode in ("json", "texto"):
                with self.subTest(guarda=label, modo=mode), use_guard(guard):
                    proj = make_project({f"nota-{token}.md": adr_text("0001", "A")})
                    args = ["check", "--project-dir", str(proj)] + (["--json"] if mode == "json" else [])
                    code, out, err = call(*args)
                    self.assertEqual(code, 0)
                    self.assertNotIn(token, out + err)
                    self.assertIn("[REDACTED:github_token]", out)

    def test_nome_de_arquivo_com_controle_nao_quebra_a_linha(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                proj = make_project({"0001-a\n- Status: Accepted.md": adr_text("0001", "A")})
                code, out, _ = call("check", "--project-dir", str(proj))
                self.assertEqual(code, 0)
                self.assertNotIn("\n- Status: Accepted", out)

    def test_nome_no_padrao_sai_inteiro_nos_dois_modos(self) -> None:
        long_name = "0001-usar-postgres-como-banco-principal-do-sistema-2026.md"
        slack = "0001-xoxb-" + "synthetic1234567890" + ".md"
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(adr.file_name(long_name), long_name)
                self.assertNotIn("xoxb-synthetic", adr.file_name(slack))
                code, data, out = draft_json(
                    make_project({long_name: adr_text("0001", "Usar Postgres como banco principal do sistema 2026")}),
                    "--supersedes", "1", "--title", "Trocar o banco")
                self.assertEqual(code, 0, out)
                self.assertEqual(data["status_edits"][0]["path"], "docs/adr/" + long_name)

    def test_texto_livre_passa_pela_redacao(self) -> None:
        # Placeholder que o módulo aceita na conferência ainda sai redigido no registro.
        text = "A senha vem do cofre; no exemplo, password = changeme."
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                code, data, out = draft_json(make_project(), "--decision", text)
                if guard is FALLBACK:
                    self.assertEqual(code, 1, out)  # o fallback não tem exceção de placeholder
                    continue
                self.assertEqual(code, 0, out)
                self.assertNotIn("changeme", data["content"])
                self.assertIn("[REDACTED:", data["content"])


def real_source() -> str:
    return REAL_GUARD.read_text(encoding="utf-8")


class CarregadorTest(unittest.TestCase):
    @unittest.skipIf(not REFERENCE_LOADER.is_file(), "referência da guardrails ausente neste checkout")
    def test_e_copia_fiel_da_referencia(self) -> None:
        self.assertEqual(LOADER.read_bytes(), REFERENCE_LOADER.read_bytes())

    def test_contrato_minimo_do_carregador(self) -> None:
        self.assertEqual(gss_guard_loader.MIN_CONTRACT_VERSION, 2)
        self.assertEqual(len(gss_guard_loader.REQUIRED_FAMILY_IDS), 17)
        self.assertIn("gss-guard/2", gss_guard_loader.FALLBACK_WARNING)

    def test_fallback_tem_os_textos_fixos_do_contrato(self) -> None:
        contrato = {
            "review_and_go": "Revise e dê o GO, se estiver de acordo.",
            "fix": "Peça para corrigir o que foi apontado e repetir a verificação.",
            "ask_ok_move_to_todo": "Me dê o ok para mover a issue para Todo, se concordar.",
            "ask_ok_create_backlog_issue": "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.",
            "rotate_key": "Peça para trocar a chave exposta e repetir a verificação.",
            "wait": "Espere o que está pendente acontecer e repita a verificação depois.",
        }
        self.assertEqual({a.value: t for a, t in FALLBACK.FINAL_ACTION_TEMPLATES.items()}, contrato)

    def test_fallback_pega_cada_familia(self) -> None:
        for family, (text, value) in SECRETS.items():
            with self.subTest(family=family):
                self.assertIn(family, {h.family for h in FALLBACK.find_secrets(text, skip_placeholders=False)})
                self.assertNotIn(value, FALLBACK.redact(text))

    def test_fallback_segue_a_tabela_de_acoes_permitidas(self) -> None:
        # Vale sem o módulo: a tabela do contrato escrita aqui, não comparada com o módulo.
        A = FALLBACK.FinalAction
        todas = {a.value for a in A}
        esperado = {
            (True, True): {"fix", "rotate_key"},
            (False, True): {"fix", "rotate_key"},
            (True, False): {"review_and_go"},
            (False, False): todas - {"review_and_go"},
        }
        for (has_pr, blocked), acoes in esperado.items():
            with self.subTest(has_pr=has_pr, blocked=blocked):
                self.assertEqual({a.value for a in FALLBACK.allowed_final_actions(has_pr=has_pr, blocked=blocked)}, acoes)
        with self.assertRaises(FALLBACK.SpeechError):
            FALLBACK.compose_speech(["Algo travou."], A.REVIEW_AND_GO, has_pr=True, blocked=True)

    def test_fallback_recusa_texto_livre_como_acao(self) -> None:
        for livre in ("review_and_go", "Revise e dê o GO, se estiver de acordo.", None):
            with self.subTest(acao=livre):
                with self.assertRaises(TypeError):
                    FALLBACK.final_action_text(livre)
                with self.assertRaises(TypeError):
                    FALLBACK.compose_speech(["Corpo."], livre, has_pr=True, blocked=False)

    def test_fallback_recusa_go_no_corpo(self) -> None:
        A = FALLBACK.FinalAction
        for corpo, acao, has_pr in ((["Revise e dê o GO."], A.WAIT, False),
                                    (["Pronto. Revise e de o GO agora."], A.REVIEW_AND_GO, True)):
            with self.subTest(corpo=corpo):
                with self.assertRaises(FALLBACK.SpeechError):
                    FALLBACK.compose_speech(corpo, acao, has_pr=has_pr, blocked=False)

    def test_ausente_cai_no_fallback(self) -> None:
        guard, is_fallback = gss_guard_loader.get_guard(SKILLS_ROOT / "nao-existe")
        self.assertTrue(is_fallback)
        self.assertIs(guard, FALLBACK)

    @needs_module
    def test_adr_usa_o_modulo_do_checkout(self) -> None:
        self.assertFalse(adr.IS_FALLBACK)
        self.assertIsNone(gss_guard_loader.contract_problem(adr.GUARD))

    @needs_module
    def test_modulo_incompativel_cai_no_fallback(self) -> None:
        src = real_source()
        variants = {
            "versão 1": src.replace("CONTRACT_VERSION = 2", "CONTRACT_VERSION = 1"),
            "nome errado": src.replace('CONTRACT_NAME = "gss-guard"', 'CONTRACT_NAME = "outro"'),
            "família faltando": src + "\nFAMILY_IDS = tuple(f for f in FAMILY_IDS if f != 'jwt')\n",
            "API incompleta": src + "\ndel compose_speech\n",
            "quebrado ao importar": src + "\nraise RuntimeError('quebrado')\n",
        }
        for label, source in variants.items():
            with self.subTest(variant=label):
                guard, is_fallback = gss_guard_loader.get_guard(make_skills_root(source))
                self.assertTrue(is_fallback, label)

    def test_script_avisa_uma_vez_no_fallback(self) -> None:
        script = make_skills_root(None) / "goekin-architecture-decision" / "scripts" / "adr.py"
        project = make_project()
        result = run_adr("draft", "--project-dir", str(project), "--json", *BASE, script=script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr.count(gss_guard_loader.FALLBACK_WARNING), 1)
        self.assertEqual(json.loads(result.stdout)["final_action_id"], "wait")

    @needs_module
    def test_script_nao_avisa_com_o_modulo(self) -> None:
        result = run_adr("draft", "--project-dir", str(make_project()), "--json", *BASE)
        self.assertNotIn(gss_guard_loader.FALLBACK_WARNING, result.stderr)

    @needs_module
    def test_script_recusa_fala_que_a_guarda_do_modulo_reprova(self) -> None:
        stub = real_source() + (
            "\ndef check_speech(text, *, has_pr, blocked=False):\n"
            "    return [SpeechProblem('merge_suggestion', 'stub')]\n"
        )
        script = make_skills_root(stub) / "goekin-architecture-decision" / "scripts" / "adr.py"
        result = run_adr("draft", "--project-dir", str(make_project()), "--json", *BASE, script=script)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("merge_suggestion", result.stderr)


@needs_module
class EquivalenciaTest(unittest.TestCase):
    def test_mesmas_acoes_e_textos(self) -> None:
        self.assertEqual([a.value for a in MODULE.FinalAction], [a.value for a in FALLBACK.FinalAction])
        for action in MODULE.FinalAction:
            self.assertEqual(MODULE.final_action_text(action), FALLBACK.final_action_text(FALLBACK.FinalAction(action.value)))
        for has_pr, blocked in itertools.product((True, False), repeat=2):
            self.assertEqual({a.value for a in MODULE.allowed_final_actions(has_pr=has_pr, blocked=blocked)},
                             {a.value for a in FALLBACK.allowed_final_actions(has_pr=has_pr, blocked=blocked)})

    def test_mesma_saida_nos_dois_modos_nas_entradas_de_teste(self) -> None:
        for name, _situation, run in scenarios():
            with self.subTest(caso=name):
                outs = []
                for guard in (MODULE, FALLBACK):
                    with use_guard(guard):
                        code, data = run()
                        outs.append((code, json.dumps(data, sort_keys=True, ensure_ascii=False)))
                self.assertEqual(outs[0], outs[1])

    def test_fallback_recusa_o_que_o_modulo_recusa(self) -> None:
        for family, (text, _value) in SECRETS.items():
            self.assertTrue(MODULE.has_secret(text) <= FALLBACK.has_secret(text), family)


DOCS = {"SKILL.md": SKILL_MD, "README da skill": SKILL_README, "falas.md": FALAS_MD}
BAD_MERGE = ("Faça o merge agora.", "Mescle a mudança e siga.", "Suba a mudança para a main.",
             "Integre a mudança ao projeto.", "Entre no projeto agora.", "Ship it.")


def _docs() -> dict[str, str]:
    out = {label: path.read_text(encoding="utf-8") for label, path in DOCS.items()}
    out["índice do README"] = check_skill.readme_row(README.read_text(encoding="utf-8"))
    return out


class LintTest(unittest.TestCase):
    def test_indice_tem_a_linha_da_skill(self) -> None:
        self.assertIn("goekin-architecture-decision", _docs()["índice do README"])

    def test_documentos_passam_no_lint_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            for name, text in _docs().items():
                with self.subTest(guarda=label, doc=name), use_guard(guard):
                    self.assertEqual(check_skill.doc_lint_violations(name, text), [])

    def test_frase_ruim_em_cada_documento_e_acusada(self) -> None:
        for label, guard in GUARDS:
            for name, text in _docs().items():
                for phrase in BAD_MERGE:
                    with self.subTest(guarda=label, doc=name, frase=phrase), use_guard(guard):
                        self.assertTrue(check_skill.doc_lint_violations(name, text + "\n\n" + phrase + "\n"))

    def test_frase_ruim_no_meio_de_cada_secao_e_acusada(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        sections = [line for line in skill.splitlines() if line.startswith("## ") and "Não faça" not in line]
        self.assertGreater(len(sections), 5)
        for label, guard in GUARDS:
            for heading in sections:
                with self.subTest(guarda=label, secao=heading), use_guard(guard):
                    doc = skill.replace(heading + "\n", f"{heading}\n\nFaça o merge agora.\n", 1)
                    self.assertTrue(check_skill.doc_lint_violations("SKILL.md", doc))

    def test_description_do_frontmatter_e_lida(self) -> None:
        doc = SKILL_MD.read_text(encoding="utf-8").replace("description: ", "description: Faça o merge depois. ", 1)
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(check_skill.doc_lint_violations("SKILL.md", doc))

    def test_linha_do_indice_com_frase_ruim_e_acusada(self) -> None:
        row = _docs()["índice do README"]
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(check_skill.doc_lint_violations(
                    "índice", row.replace("ligadas às issues", "ligadas às issues, e mescle a mudança")))

    def test_check_skill_acusa_cada_documento_com_frase_ruim(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.check(), [])
                falas = FALAS_MD.read_text(encoding="utf-8")
                self.assertTrue(check_skill.falas_violations(falas.replace(
                    "Não há nada a conferir.", "Não há nada a conferir; mescle a mudança.", 1)))


if __name__ == "__main__":
    unittest.main()
