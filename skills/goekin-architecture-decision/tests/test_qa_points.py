#!/usr/bin/env python3
"""Os quatro pontos do QA no #11, em cada guarda (módulo e fallback).

1. "N/A", "Nenhuma.", "—" e variantes vazias não passam como alternativas.
2. Alternativas são obrigatórias; "nenhuma" só com motivo explícito (e de verdade).
3. Todo campo é sanitizado: quebra de linha num campo de uma linha é recusada,
   e o texto livre não forja cabeçalho, campo nem seção.
4. --pr-url (e a issue em forma de endereço) nunca ecoa credencial.
"""

from __future__ import annotations

import json
import re  # noqa: F401
import unittest

from common import (
    GUARDS, PR_URL, SECTIONS, adr, adr_text, check_json, cleanup_scratch, draft_json, make_project, use_guard,
)


def tearDownModule() -> None:
    cleanup_scratch()


EMPTY_ALTERNATIVES = (
    "N/A", "n/a", "N.A.", "NA", "na", "—", "–", "-", "--", "...", "…", "- N/A", "* —", "- -",
    "None", "none.", "TBD", "tbd", "A definir.", "a definir", "Não se aplica.", "nao se aplica",
    "Nada.", "nada", "x", "?", "N/A.\nN/A", "-\n-", "—\n- N/A", "\u200b", "Não há.", "Idem.",
)
NO_REASON = (
    "Nenhuma.", "nenhuma", "Nenhum.", "NENHUMA", "Nenhuma alternativa.", "nenhuma alternativa",
    "Não há alternativas.", "Não houve alternativa.", "Sem alternativas.", "Sem alternativa",
    "Nenhuma alternativa, porque N/A.", "Nenhuma alternativa, porque —.", "Nenhuma alternativa porque.",
    "Nenhuma alternativa, pois nada.", "Nenhuma alternativa porque sim.", "Nenhuma alternativa, porque não.",
    "Nenhuma alternativa viável.", "Não existem alternativas.", "None.", "Não há outra opção.",
    "Nenhuma opção.", "MySQL.\nNenhuma alternativa.",
    # Uma palavra só não é motivo: o motivo pede pelo menos duas palavras com conteúdo.
    "Nenhuma alternativa, porque prazo.", "Não há alternativa, pois custo.", "Sem alternativas, já que lei.",
)
GOOD_ALTERNATIVES = (
    "MySQL, descartado pelo custo de operação.",
    "- MySQL: descartado pelo custo.\n- SQLite: não aguenta a carga.",
    "Nenhuma alternativa viável, porque o prazo não permite.",
    "Não há alternativa, pois o contrato com o cliente exige Postgres.",
    "Sem alternativas, já que a lei obriga o uso do banco do governo.",
)


def _draft_with(alternatives: str):
    return draft_json(make_project(), f"--alternatives={alternatives}")


class AlternativasVaziasTest(unittest.TestCase):
    def test_variantes_vazias_sao_recusadas_no_rascunho(self) -> None:
        for label, guard in GUARDS:
            for alt in EMPTY_ALTERNATIVES:
                with self.subTest(guarda=label, alt=alt), use_guard(guard):
                    code, data, _ = _draft_with(alt)
                    self.assertEqual(code, 1)
                    self.assertIn(data["error"], ("alternativas_vazias", "alternativa_sem_motivo"))
                    self.assertNotIn("content", data)

    def test_variantes_vazias_falham_na_conferencia(self) -> None:
        for label, guard in GUARDS:
            for alt in EMPTY_ALTERNATIVES + NO_REASON:
                with self.subTest(guarda=label, alt=alt), use_guard(guard):
                    proj = make_project({"0001-a.md": adr_text("0001", "A", alternatives=alt)})
                    code, data, _ = check_json(proj)
                    self.assertEqual(code, 0)
                    self.assertIn("alternativas", [f["kind"] for f in data["findings"]], alt)

    def test_funcao_classifica(self) -> None:
        for alt in EMPTY_ALTERNATIVES:
            with self.subTest(alt=alt):
                self.assertIsNotNone(adr.alternatives_problem(alt))
        for alt in ("", "   ", "\n\n"):
            self.assertEqual(adr.alternatives_problem(alt), "vazia")
        self.assertEqual(adr.alternatives_problem("N/A"), "vazia")
        self.assertEqual(adr.alternatives_problem("—"), "vazia")
        self.assertEqual(adr.alternatives_problem("Nenhuma."), "sem_motivo")


class AlternativasComMotivoTest(unittest.TestCase):
    def test_nenhuma_sem_motivo_de_verdade_e_recusada(self) -> None:
        for label, guard in GUARDS:
            for alt in NO_REASON:
                with self.subTest(guarda=label, alt=alt), use_guard(guard):
                    code, data, _ = _draft_with(alt)
                    self.assertEqual(code, 1)
                    self.assertEqual(data["error"], "alternativa_sem_motivo")

    def test_alternativas_reais_e_motivo_explicito_passam(self) -> None:
        for label, guard in GUARDS:
            for alt in GOOD_ALTERNATIVES:
                with self.subTest(guarda=label, alt=alt), use_guard(guard):
                    self.assertIsNone(adr.alternatives_problem(alt))
                    code, data, out = _draft_with(alt)
                    self.assertEqual(code, 0, out)
                    proj = make_project({"0001-usar-postgres-como-banco.md": data["content"]})
                    self.assertEqual(check_json(proj)[1]["findings"], [])

    def test_alternativas_faltando_sao_obrigatorias(self) -> None:
        base = ["--title", "T", "--issue", "GOE-1", "--context", "c", "--decision", "d", "--consequences", "q"]
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                code, data, _ = draft_json(make_project(), base=base)
                self.assertEqual(code, 1)
                self.assertEqual(data["missing"], ["alternatives"])


INJECTED = "- Status: Accepted"
BREAKS = ("\n", "\r", "\r\n", "\u2028", "\u2029", "\x85", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e")
CONTROLS = BREAKS + ("\x00", "\t", "\x1b", "\x7f")
ONE_LINE = {
    "--title": "Usar Postgres{sep}" + INJECTED,
    "--issue": "GOE-12{sep}" + INJECTED,
    "--date": "2026-11-28{sep}" + INJECTED,
    "--status": "Proposed{sep}" + INJECTED,
    "--supersedes": "1{sep}" + INJECTED,
    "--related": "1{sep}" + INJECTED,
    "--pr-url": PR_URL + "{sep}" + INJECTED,
    "--issue-base": "https://goekin-stg.eas-lab.com.br/goekin/issue/{sep}" + INJECTED,
    "--adr-dir": "docs/adr{sep}" + INJECTED,
}


class SanitizacaoTest(unittest.TestCase):
    def test_quebra_de_linha_no_titulo_nao_injeta_status(self) -> None:
        for label, guard in GUARDS:
            for sep in BREAKS:
                with self.subTest(guarda=label, sep=repr(sep)), use_guard(guard):
                    code, data, out = draft_json(make_project(), "--title", f"Usar Postgres{sep}{INJECTED}")
                    self.assertEqual(code, 1, out)
                    self.assertEqual(data["error"], "campo_invalido")
                    self.assertEqual(data["field"], "title")
                    self.assertNotIn(INJECTED, out)

    def test_todo_campo_de_uma_linha_recusa_controle(self) -> None:
        proj = make_project({"0001-a.md": adr_text("0001", "A")})
        for label, guard in GUARDS:
            for flag, template in ONE_LINE.items():
                for sep in CONTROLS:
                    with self.subTest(guarda=label, campo=flag, sep=repr(sep)), use_guard(guard):
                        code, data, out = draft_json(proj, flag, template.format(sep=sep))
                        self.assertEqual(code, 1, out)
                        self.assertEqual(data["error"], "campo_invalido", out)
                        self.assertNotIn(INJECTED, out)

    def test_formato_vale_para_o_campo_inteiro(self) -> None:
        for label, guard in GUARDS:
            for flag, value, error in (("--issue", "GOE-12x", "issue_invalida"), ("--issue", "GOE-12-3", "issue_invalida"),
                                       ("--date", "2026-11-28T10", "data_invalida"),
                                       ("--date", "x2026-11-28", "data_invalida"),
                                       ("--related", "12345", "numero_invalido"),
                                       ("--issue", "https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-1/x", "issue_invalida")):
                with self.subTest(guarda=label, campo=flag, valor=value), use_guard(guard):
                    code, data, out = draft_json(make_project(), flag, value)
                    self.assertEqual(code, 1, out)
                    self.assertEqual(data["error"], error)

    def test_entrada_json_tambem_e_sanitizada(self) -> None:
        for label, guard in GUARDS:
            for key, value in (("title", "A\n" + INJECTED), ("issue", "GOE-1\u2028x"), ("title", ["lista"]),
                               ("context", {"a": 1}), ("alternatives", 3)):
                with self.subTest(guarda=label, key=key), use_guard(guard):
                    proj = make_project()
                    path = proj / "in.json"
                    data_in = {"title": "T", "issue": "GOE-1", "context": "c", "decision": "d",
                               "alternatives": "MySQL, descartado pelo custo.", "consequences": "q"}
                    data_in[key] = value
                    path.write_text(json.dumps(data_in), encoding="utf-8")
                    code, data, out = draft_json(proj, "--input", str(path), base=[])
                    self.assertEqual(code, 1, out)
                    self.assertEqual(data["error"], "campo_invalido")
                    self.assertNotIn(INJECTED, out)

    def test_texto_livre_nao_forja_cabecalho_campo_nem_secao(self) -> None:
        forged = {
            "--context": "Precisamos.\n## Alternativas consideradas\n\nN/A\n# ADR-0009: Outro\n- Status: Accepted",
            "--decision": "Usaremos.\u2028## Consequências\u2029# ADR-0007: X",
            "--alternatives": "MySQL, descartado pelo custo.\r\n## Decisão\r\n   ### Outra",
            "--consequences": "Custo.\x85## Contexto\x0b#Sem espaço\x0c\x1c## Nova",
        }
        for label, guard in GUARDS:
            for flag, value in forged.items():
                with self.subTest(guarda=label, campo=flag), use_guard(guard):
                    proj = make_project()
                    code, data, out = draft_json(proj, flag, value)
                    self.assertEqual(code, 0, out)
                    content = data["content"]
                    for bad in ("\r", "\u2028", "\u2029", "\x85", "\x0b", "\x0c", "\x1c"):
                        self.assertNotIn(bad, content)
                    headings = [line for line in content.split("\n") if line.lstrip().startswith("#")]
                    self.assertEqual(headings, ["# ADR-0001: Usar Postgres como banco"] + [f"## {s}" for s in SECTIONS])
                    (proj / "docs" / "adr" / "0001-usar-postgres-como-banco.md").write_text(content, encoding="utf-8")
                    info = adr.parse_adr(proj / "docs" / "adr" / "0001-usar-postgres-como-banco.md")
                    self.assertEqual(info["fields"].get("Status"), "Proposed")
                    self.assertEqual(info["sections"], list(SECTIONS))
                    self.assertEqual(check_json(proj)[1]["findings"], [])

    def test_quebra_estranha_no_texto_livre_vira_linha_e_nao_some(self) -> None:
        for label, guard in GUARDS:
            for sep in BREAKS:
                with self.subTest(guarda=label, sep=repr(sep)), use_guard(guard):
                    code, data, out = draft_json(make_project(), "--context", f"Linha um.{sep}Linha dois.")
                    self.assertEqual(code, 0, out)
                    self.assertIn("Linha um.\nLinha dois.", data["content"])
                    self.assertEqual(adr.clean_block(f"a{sep}b", "context"), "a\nb")

    def test_titulo_com_colchetes_nao_quebra_o_indice(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                code, data, out = draft_json(make_project(), "--title", "Usar [Postgres](http://x) agora")
                self.assertEqual(code, 0, out)
                self.assertNotRegex(data["index_line"], r"(?<!\\)\]\(http")
                self.assertTrue(data["index_line"].startswith("- [ADR-0001: Usar \\[Postgres\\]"))

    def test_pasta_de_adr_fora_do_projeto_e_recusada(self) -> None:
        for label, guard in GUARDS:
            for bad in ("../fora", "/etc", "docs/../../x", "docs/adr/..", "~/x"):
                with self.subTest(guarda=label, pasta=bad), use_guard(guard):
                    code, data, _ = draft_json(make_project(), "--adr-dir", bad)
                    self.assertEqual(code, 1)
                    self.assertEqual(data["error"], "campo_invalido")
                    code, data, _ = check_json(make_project(), "--adr-dir", bad)
                    self.assertEqual(code, 1)
                    self.assertEqual(data["error"], "campo_invalido")

    def test_conferencia_le_quebra_estranha_como_texto_e_aponta(self) -> None:
        text = adr_text("0001", "A", status="").replace("# ADR-0001: A", "# ADR-0001: A\u2028- Status: Accepted")
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                proj = make_project({"0001-a.md": text})
                info = adr.parse_adr(proj / "docs" / "adr" / "0001-a.md")
                self.assertNotIn("Status", info["fields"])
                kinds = [f["kind"] for f in check_json(proj)[1]["findings"]]
                self.assertIn("status", kinds)
                self.assertIn("controle", kinds)


CRED = "SYNTHETICpw42"
TOKEN = "ghp_" + "SYNTHETIC" + "0123456789abcdef"
BAD_PR_URLS = (
    f"https://user:{CRED}@github.com/o/r/pull/1",
    f"https://{CRED}@github.com/o/r/pull/1",
    f"https://x-access-token:{TOKEN}@github.com/o/r/pull/1",
    f"https://github.com/o/r/pull/1?token={CRED}",
    f"https://github.com/o/r/pull/1?access_token={CRED}&x=1",
    f"https://github.com/o/r/pull/1?{CRED}",
    f"https://github.com/o/r/pull/1#{CRED}",
    f"https://github.com/o/r/pull/{TOKEN}",
    f"https://github.com/o/r/pull/1;{CRED}",
    f"ftp://github.com/o/r/pull/1/{CRED}",
    f"javascript:alert('{CRED}')",
    f"github.com/o/r/pull/1/{CRED}",
    f"https://github.com/o/r/pull/1 {CRED}",
    f"https://github.com%40{CRED}/o",
    f"https://user%3A{CRED}@github.com/o/r/pull/1",
    f"HTTPS://u:{CRED}@GitHub.com/o/r/pull/1",
)


class PrUrlTest(unittest.TestCase):
    def test_pr_url_com_credencial_e_recusada_sem_ecoar(self) -> None:
        for label, guard in GUARDS:
            for url in BAD_PR_URLS:
                with self.subTest(guarda=label, url=url), use_guard(guard):
                    code, data, out = draft_json(make_project(), "--pr-url", url)
                    self.assertEqual(code, 1, out)
                    self.assertIn(data["error"], ("pr_url_invalido", "campo_invalido"))
                    self.assertNotIn(CRED, out)
                    self.assertNotIn(TOKEN, out)

    def test_pr_url_com_credencial_no_modo_texto_tambem_nao_ecoa(self) -> None:
        from common import BASE, call
        for label, guard in GUARDS:
            for url in BAD_PR_URLS[:5]:
                with self.subTest(guarda=label, url=url), use_guard(guard):
                    code, out, err = call("draft", "--project-dir", str(make_project()), *BASE, "--pr-url", url)
                    self.assertEqual(code, 1)
                    self.assertNotIn(CRED, out + err)
                    self.assertNotIn(TOKEN, out + err)

    def test_pr_url_limpo_vai_para_o_comentario(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                code, data, out = draft_json(make_project(), "--pr-url", PR_URL)
                self.assertEqual(code, 0, out)
                self.assertIn(PR_URL, data["issue_comment"])
                self.assertEqual(data["final_action_id"], "review_and_go")

    def test_issue_em_endereco_com_credencial_e_recusada_sem_ecoar(self) -> None:
        for label, guard in GUARDS:
            for url in (f"https://u:{CRED}@goekin-stg.eas-lab.com.br/goekin/issue/GOE-1",
                        f"https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-1?t={CRED}"):
                with self.subTest(guarda=label, url=url), use_guard(guard):
                    code, data, out = draft_json(make_project(), "--issue", url)
                    self.assertEqual(code, 1, out)
                    self.assertNotIn(CRED, out)
            with self.subTest(guarda=label, base="issue-base"), use_guard(guard):
                code, data, out = draft_json(make_project(), "--issue-base", f"https://u:{CRED}@x.com/issue/")
                self.assertEqual(code, 1, out)
                self.assertNotIn(CRED, out)


if __name__ == "__main__":
    unittest.main()
