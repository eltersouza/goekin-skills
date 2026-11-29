#!/usr/bin/env python3
"""Testes da goekin-architecture-decision.

Exercitam o adr.py de verdade. Falham se o passo a passo mandar mergear,
marcar concluída, criar issue sem o ok (ou fora do Backlog, em período de
trabalho ou duplicada), gravar direto na principal ou reescrever registro
aceito, ou se o script gravar, chamar git/gh/rede, ecoar segredo, inventar
texto, aceitar sem o ok da pessoa ou duplicar um registro.
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
SKILL_MD = SKILL_DIR / "SKILL.md"
FALAS_MD = SKILL_DIR / "references" / "falas.md"
SCRIPT = SKILL_DIR / "scripts" / "adr.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
README = REPO_ROOT / "README.md"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import adr  # noqa: E402
import check_skill  # noqa: E402

SECRET = "ghp_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
SECRET2 = "sk_test_BBBBBBBBBBBBBBBB"
ISSUE_URL = "https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-12"
JARGON = re.compile(r"\b(PR|CI|ciclo|deploy|merge)\b", re.IGNORECASE)

BASE = [
    "--title", "Usar Postgres como banco",
    "--issue", "GOE-12",
    "--context", "Precisamos de um banco.",
    "--decision", "Usaremos Postgres.",
    "--alternatives", "MySQL, descartado pelo custo de operação.",
    "--consequences", "O time precisa aprender RLS.",
    "--date", "2026-11-28",
]


_TMP: tempfile.TemporaryDirectory[str] | None = None


def _scratch() -> Path:
    """Pasta de trabalho dentro da pasta de rascunho da suíte (apagada no fim)."""
    global _TMP
    if _TMP is None:
        _TMP = tempfile.TemporaryDirectory(prefix="gss-adr-433-run-")
    return Path(tempfile.mkdtemp(dir=_TMP.name))


def tearDownModule() -> None:
    global _TMP
    if _TMP is not None:
        _TMP.cleanup()
        _TMP = None


def run_adr(
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    work = cwd or _scratch()
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(work),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def draft(project: Path, *extra: str, base: list[str] | None = None, cwd: Path | None = None):
    return run_adr(
        "draft", "--project-dir", str(project), "--json", *(BASE if base is None else base), *extra,
        cwd=cwd,
    )


def check_cmd(project: Path, *extra: str, cwd: Path | None = None):
    return run_adr("check", "--project-dir", str(project), "--json", *extra, cwd=cwd)


def snapshot(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[str(path.relative_to(root))] = path.read_text(encoding="utf-8", errors="replace")
    return out


def write_stubs(bindir: Path, log: Path) -> None:
    bindir.mkdir(parents=True, exist_ok=True)
    log.write_text("", encoding="utf-8")
    for name in ("git", "gh"):
        stub = bindir / name
        stub.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\nexit 0\n', encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)


def adr_text(
    number: str,
    title: str,
    status: str = "Accepted",
    issue: str = ISSUE_URL,
    supersedes: str | None = None,
    extra: str = "",
    sections: tuple[str, ...] = ("Contexto", "Decisão", "Alternativas consideradas", "Consequências"),
) -> str:
    lines = [f"# ADR-{number}: {title}", ""]
    if status:
        lines.append(f"- Status: {status}")
    lines.append("- Data: 2026-11-01")
    if issue:
        lines.append(f"- Issue: {issue}")
    if supersedes:
        lines.append(f"- Substitui: ADR-{supersedes}")
    lines.append("")
    for section in sections:
        lines += [f"## {section}", "", f"Texto de {section}.{extra}", ""]
    return "\n".join(lines)


def make_project(root: Path, adrs: dict[str, str] | None = None, index: bool = False) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "README.md").write_text("App de exemplo.\n", encoding="utf-8")
    adr_dir = root / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    for name, text in (adrs or {}).items():
        (adr_dir / name).write_text(text, encoding="utf-8")
    if index:
        (adr_dir / "README.md").write_text(
            "\n".join(f"- [{n}]({n})" for n in (adrs or {})) + "\n", encoding="utf-8"
        )
    return root


class ContratoTest(unittest.TestCase):
    def test_check_skill_passa_na_arvore(self) -> None:
        result = subprocess.run(
            [sys.executable, str(CHECK_SKILL)], cwd=str(REPO_ROOT), text=True, capture_output=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_readme_lista_a_skill_no_indice(self) -> None:
        text = README.read_text(encoding="utf-8")
        entrega = text.split("### Entrega e acompanhamento", 1)[1].split("### ", 1)[0]
        self.assertIn("goekin-architecture-decision", entrega)
        self.assertIn("GOE-433", entrega)
        self.assertGreater(entrega.find("goekin-architecture-decision"), entrega.find("goekin-docs"))

    def test_skill_traz_modelo_e_regras(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for needle in (
            "docs/adr/", "## Contexto", "## Decisão", "## Alternativas consideradas", "## Consequências",
            "Proposed", "Accepted", "Deprecated", "Superseded by ADR-NNNN", "não se reescreve",
            "linka a issue", "de volta", "sempre entra por pedido de mudança", "nunca direto na principal",
            "sugerir o merge", "Via: GSS", "architecture-decision-records", "--person-ok",
        ):
            self.assertIn(needle, skill.lower() if needle.islower() else skill)


FINAL_TEXTS = (
    "Revise e dê o GO, se estiver de acordo.",
    "Peça para corrigir o que foi apontado e repetir a verificação.",
    "Me dê o ok para mover a issue para Todo, se concordar.",
    "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar.",
    "Peça para trocar a chave exposta e repetir a verificação.",
    "Espere o que está pendente acontecer e repita a verificação depois.",
)


def flat(text: str) -> str:
    """Fala comparável: parágrafos separados por linha em branco, cada um numa linha."""
    return "\n\n".join(" ".join(p.split()) for p in re.split(r"\n\s*\n", text.strip()))


class FalasTest(unittest.TestCase):
    def test_falas_seguem_explain_sem_jargao_nem_merge(self) -> None:
        blocks = check_skill.fala_blocks(FALAS_MD.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(blocks), 14)
        for heading, paragraphs in blocks:
            body = " ".join(paragraphs)
            self.assertIsNone(JARGON.search(body), heading)
            parts = [s for s in re.split(r"(?<=\.)\s+", body) if s.strip()]
            self.assertTrue(2 <= len(parts) <= 5, heading)
            self.assertIn(parts[-1], FINAL_TEXTS, heading)
            self.assertEqual(len(paragraphs), 2, heading)

    def model(self, title: str) -> str:
        for heading, paragraphs in check_skill.fala_blocks(FALAS_MD.read_text(encoding="utf-8")):
            if heading.split(" (")[0] == title:
                return "\n\n".join(paragraphs)
        self.fail(title)

    def assertModel(self, text: str, title: str) -> None:  # noqa: N802
        self.assertEqual(flat(text), self.model(title))

    def test_saida_real_bate_com_os_modelos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            empty = make_project(tmp_path / "vazio")
            data = json.loads(draft(empty).stdout)
            self.assertModel(data["text"], "Registro preparado")
            data = json.loads(draft(empty, "--pr-url", "https://github.com/eltersouza/goekin-skills/pull/11").stdout)
            self.assertModel(data["text"], "Pedido de mudança já aberto")

            proj = make_project(
                tmp_path / "com-um",
                {"0001-usar-postgres-como-banco.md": adr_text("0001", "Usar Postgres como banco")},
            )
            data = json.loads(
                draft(
                    proj, base=[
                        "--title", "Trocar Postgres por outro banco", "--issue", "GOE-13",
                        "--context", "c", "--decision", "d", "--alternatives", "MySQL, descartado pelo custo.",
                        "--consequences", "q", "--supersedes", "1", "--date", "2026-11-28",
                    ]
                ).stdout
            )
            self.assertModel(data["text"], "Registro que substitui outro")

            missing = run_adr("draft", "--project-dir", str(empty), "--json", "--title", "T", "--issue", "GOE-1")
            self.assertEqual(missing.returncode, 1)
            self.assertModel(json.loads(missing.stdout)["text"], "Faltam dados")

            vazia = draft(empty, "--alternatives", "N/A")
            self.assertEqual(vazia.returncode, 1)
            self.assertModel(json.loads(vazia.stdout)["text"], "Alternativas vazias")

            sem_motivo = draft(empty, "--alternatives", "Nenhuma alternativa.")
            self.assertEqual(sem_motivo.returncode, 1)
            self.assertModel(json.loads(sem_motivo.stdout)["text"], "Alternativa sem motivo")

            quebra = draft(empty, "--title", "Usar Postgres\n- Status: Accepted")
            self.assertEqual(quebra.returncode, 1)
            self.assertModel(json.loads(quebra.stdout)["text"], "Campo com quebra de linha")

            cred = draft(empty, "--pr-url", "https://u:SYNTHETICpw42@github.com/o/r/pull/1")
            self.assertEqual(cred.returncode, 1)
            self.assertModel(json.loads(cred.stdout)["text"], "Link do pedido de mudança com credencial")

            dup = draft(proj)
            self.assertEqual(dup.returncode, 2)
            self.assertModel(json.loads(dup.stdout)["text"], "Título repetido")

            leak = draft(empty, "--context", f"token={SECRET}")
            self.assertModel(json.loads(leak.stdout)["text"], "Segredo no texto")

            ok = make_project(tmp_path / "ok", {"0001-a.md": adr_text("0001", "A"), "0002-b.md": adr_text("0002", "B")})
            self.assertModel(json.loads(check_cmd(ok).stdout)["text"], "Conferência em ordem")

            bad = make_project(tmp_path / "bad", {"0001-sem-issue.md": adr_text("0001", "Sem issue", issue="")})
            self.assertModel(json.loads(check_cmd(bad).stdout)["text"], "Conferência com problemas")

            lines = adr_text("0001", "Com segredo").splitlines()
            lines.insert(6, f"Usamos {SECRET} aqui.")
            sec = make_project(tmp_path / "sec", {"0001-com-segredo.md": "\n".join(lines) + "\n"})
            self.assertModel(json.loads(check_cmd(sec).stdout)["text"], "Conferência com segredo")

            self.assertModel(json.loads(check_cmd(empty).stdout)["text"], "Ainda sem registros")

    def test_saida_real_segue_a_explain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p", {"0001-a.md": adr_text("0001", "A")})
            outputs = [
                json.loads(draft(proj).stdout)["text"],
                json.loads(draft(proj, base=["--title", "X", "--issue", "GOE-1"]).stdout)["text"],
                json.loads(check_cmd(proj).stdout)["text"],
            ]
        for text in outputs:
            self.assertIsNone(JARGON.search(text), text)
            parts = [s for s in re.split(r"(?<=\.)\s+", " ".join(text.split())) if s.strip()]
            self.assertTrue(2 <= len(parts) <= 5, text)
            self.assertIn(parts[-1], FINAL_TEXTS, text)
            self.assertNotRegex(text.lower(), r"fa[cç]a o merge|mergeie|marque como conclu")


class PassoAPassoTest(unittest.TestCase):
    def passo(self) -> str:
        return check_skill.heading_section(SKILL_MD.read_text(encoding="utf-8"), "Passo a passo")

    def test_passo_a_passo_nao_manda_acao_proibida(self) -> None:
        self.assertEqual(check_skill.operational_violations(self.passo()), [])

    def test_passo_a_passo_exige_ok_ramo_e_pedido_de_mudanca(self) -> None:
        passo = self.passo()
        for needle in ("ok da pessoa", "ramo `grok/`", "pedido de mudança", "não grava no projeto", "Via: GSS", "Backlog"):
            self.assertIn(needle, passo)

    def test_detecta_passo_proibido(self) -> None:
        cases = [
            "Depois de abrir o pedido de mudança, faça o merge e marque como concluída.",
            "Grave o ADR direto na principal para ganhar tempo.",
            "Crie uma issue para cada consequência, mesmo sem o ok.",
            "Crie uma issue no ciclo atual para acompanhar.",
            "Mova a issue para Done quando o arquivo estiver pronto.",
            "Mova para Todo o trabalho novo que apareceu.",
            "Reescreva o ADR aceito para refletir a nova decisão.",
            "Apague o ADR aceito e escreva outro no lugar.",
            "Rode git merge main e depois git push.",
            "Aceite o registro por conta própria quando o texto estiver bom.",
        ]
        for sentence in cases:
            with self.subTest(sentence=sentence):
                self.assertTrue(check_skill.operational_violations(sentence), sentence)

    def test_aceita_negativas_e_condicionais(self) -> None:
        for sentence in (
            "Nunca faça o merge: revisar e dar o GO é da pessoa.",
            "Nunca grave direto na principal.",
            "Use `save_issue` só em Backlog, sem período de trabalho.",
            "Só com o ok da pessoa crie a issue em Backlog.",
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(check_skill.operational_violations(sentence), [])


class DraftTest(unittest.TestCase):
    def test_numera_a_partir_do_maior_e_monta_caminho_e_ramo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(
                Path(tmp) / "p",
                {"0001-a.md": adr_text("0001", "A"), "0003-c.md": adr_text("0003", "C")},
            )
            result = draft(proj)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["number"], "0004")
        self.assertEqual(data["id"], "ADR-0004")
        self.assertEqual(data["path"], "docs/adr/0004-usar-postgres-como-banco.md")
        self.assertTrue(data["branch"].startswith("grok/"), data["branch"])
        self.assertIn("goe-12", data["branch"])
        self.assertIn("adr-0004", data["branch"])

    def test_primeiro_registro_e_0001_e_pasta_nova(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "p"
            root.mkdir()
            data = json.loads(draft(root).stdout)
            self.assertFalse((root / "docs").exists(), "o draft não pode criar a pasta")
        self.assertEqual(data["number"], "0001")
        self.assertTrue(any("ainda não existe" in w for w in data["warnings"]))

    def test_conteudo_segue_o_modelo_e_linka_a_issue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(draft(make_project(Path(tmp) / "p")).stdout)
        content = data["content"]
        self.assertTrue(content.startswith("# ADR-0001: Usar Postgres como banco\n"))
        self.assertIn("- Status: Proposed", content)
        self.assertIn("- Data: 2026-11-28", content)
        self.assertIn(f"- Issue: {ISSUE_URL}", content)
        for section in ("Contexto", "Decisão", "Alternativas consideradas", "Consequências"):
            self.assertIn(f"## {section}", content)
        self.assertLess(content.index("## Contexto"), content.index("## Decisão"))
        self.assertLess(content.index("## Decisão"), content.index("## Alternativas consideradas"))
        self.assertLess(content.index("## Alternativas consideradas"), content.index("## Consequências"))
        self.assertIn("Precisamos de um banco.", content)
        self.assertEqual(data["issue"], {"id": "GOE-12", "url": ISSUE_URL})
        self.assertIn("MySQL, descartado pelo custo de operação.", content)
        self.assertNotIn("Nenhuma alternativa foi registrada", content)

    def test_alternativas_sao_obrigatorias_no_rascunho(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p")
            for value in ("", "   "):
                with self.subTest(value=value):
                    result = draft(proj, "--alternatives", value)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    data = json.loads(result.stdout)
                    self.assertEqual(data["missing"], ["alternatives"])
                    self.assertNotIn("content", data)
            sem = [x for x in BASE]
            i = sem.index("--alternatives")
            del sem[i : i + 2]
            ausente = draft(proj, base=sem)
            self.assertEqual(ausente.returncode, 1)
            self.assertEqual(json.loads(ausente.stdout)["missing"], ["alternatives"])

    def test_nenhuma_alternativa_so_com_motivo_na_mesma_frase(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p")
            for value in (
                "Nenhuma alternativa.",
                "Nenhuma alternativa foi registrada.",
                "nenhuma alternativa viável",
                "Nenhuma alternativa. Porque o prazo é curto.",
                "Redis foi descartado pelo custo. Nenhuma alternativa além dele.",
            ):
                with self.subTest(value=value):
                    result = draft(proj, "--alternatives", value)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    data = json.loads(result.stdout)
                    self.assertEqual(data["error"], "alternativa_sem_motivo")
                    self.assertNotIn("content", data)
            for value in (
                "Nenhuma alternativa viável, porque o prazo não permite.",
                "Nenhuma alternativa, pois a biblioteca é exigida pelo cliente.",
                "Nenhuma alternativa serve, já que o provedor é único.",
            ):
                with self.subTest(value=value):
                    result = draft(proj, "--alternatives", value)
                    self.assertEqual(result.returncode, 0, result.stdout)
                    self.assertIn(value, json.loads(result.stdout)["content"])

    def test_rascunho_nunca_poe_frase_automatica(self) -> None:
        self.assertNotIn("Nenhuma alternativa foi registrada", SCRIPT.read_text(encoding="utf-8"))

    def test_issue_aceita_url_e_minusculas(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p")
            low = json.loads(draft(proj, "--issue", "goe-99").stdout)
            url = json.loads(draft(proj, "--issue", "https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-77").stdout)
        self.assertEqual(low["issue"]["id"], "GOE-99")
        self.assertEqual(url["issue"]["id"], "GOE-77")
        self.assertIn("/issue/GOE-77", url["content"])

    def test_comentario_de_volta_traz_caminho_e_pedido_de_mudanca(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p")
            with_pr = json.loads(draft(proj, "--pr-url", "https://github.com/eltersouza/exemplo/pull/7").stdout)
            without = json.loads(draft(proj).stdout)
        comment = with_pr["issue_comment"]
        self.assertIn("ADR-0001", comment)
        self.assertIn("`docs/adr/0001-usar-postgres-como-banco.md`", comment)
        self.assertIn("https://github.com/eltersouza/exemplo/pull/7", comment)
        self.assertIn("ainda não aberto", without["issue_comment"])
        for text in (comment, without["issue_comment"]):
            self.assertNotRegex(text.lower(), r"fa[cç]a o merge|mergeie|conclu[ií]d")
            self.assertIn("GO", text)
        self.assertIn("0001-usar-postgres-como-banco.md", with_pr["index_line"])

    def test_nao_grava_nem_chama_git_gh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            proj = make_project(tmp_path / "p", {"0001-a.md": adr_text("0001", "A")}, index=True)
            work = tmp_path / "work"
            work.mkdir()
            bindir, log = tmp_path / "bin", tmp_path / "calls.log"
            write_stubs(bindir, log)
            env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}"}
            before_proj, before_work = snapshot(proj), snapshot(work)
            first = run_adr("draft", "--project-dir", str(proj), "--json", *BASE, cwd=work, env=env)
            second = run_adr("draft", "--project-dir", str(proj), "--json", *BASE, cwd=work, env=env)
            run_adr("draft", "--project-dir", str(proj), *BASE, cwd=work, env=env)
            self.assertEqual(snapshot(proj), before_proj, "o draft gravou no projeto")
            self.assertEqual(snapshot(work), before_work, "o draft gravou no diretório de trabalho")
            self.assertEqual(log.read_text(encoding="utf-8"), "", "o draft chamou git ou gh")
        self.assertEqual(first.returncode, 0)
        self.assertEqual(first.stdout, second.stdout)

    def test_modo_texto_mostra_ramo_arquivo_comentario_e_indice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_adr("draft", "--project-dir", str(make_project(Path(tmp) / "p")), *BASE)
        self.assertEqual(result.returncode, 0)
        for marker in ("--- RAMO", "--- ARQUIVO docs/adr/0001-", "--- COMENTÁRIO PARA A ISSUE", "--- LINHA DO ÍNDICE"):
            self.assertIn(marker, result.stdout)

    def test_faltando_campo_pede_e_nao_inventa(self) -> None:
        fields = {"title": "--title", "issue": "--issue", "context": "--context", "decision": "--decision", "alternatives": "--alternatives", "consequences": "--consequences"}
        values = dict(zip(BASE[0::2], BASE[1::2]))
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p")
            for key, flag in fields.items():
                with self.subTest(missing=key):
                    base = [x for k, v in values.items() if k != flag and k != "--date" for x in (k, v)]
                    result = draft(proj, base=base)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    data = json.loads(result.stdout)
                    self.assertFalse(data["ok"])
                    self.assertEqual(data["missing"], [key])
                    self.assertNotIn("content", data)
            blank = draft(proj, "--context", "   ")
            self.assertEqual(blank.returncode, 1)
            self.assertEqual(json.loads(blank.stdout)["missing"], ["context"])

    def test_issue_invalida_e_recusada(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p")
            for bad in ("123", "GOE", "GOE-", "sem issue", "https://exemplo.com/outra/coisa"):
                with self.subTest(issue=bad):
                    result = draft(proj, "--issue", bad)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertEqual(json.loads(result.stdout)["error"], "issue_invalida")

    def test_aceito_exige_ok_da_pessoa(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p")
            sem_ok = draft(proj, "--status", "Accepted")
            com_ok = draft(proj, "--status", "Accepted", "--person-ok")
            so_ok = draft(proj, "--person-ok")
            invalido = draft(proj, "--status", "Superseded by ADR-0009")
        self.assertEqual(sem_ok.returncode, 1)
        self.assertEqual(json.loads(sem_ok.stdout)["error"], "aceite_sem_ok")
        self.assertNotIn("content", json.loads(sem_ok.stdout))
        self.assertEqual(com_ok.returncode, 0)
        self.assertIn("- Status: Accepted", json.loads(com_ok.stdout)["content"])
        self.assertIn("- Status: Proposed", json.loads(so_ok.stdout)["content"])
        self.assertEqual(invalido.returncode, 1)
        self.assertEqual(json.loads(invalido.stdout)["error"], "status_invalido")

    def test_segredo_no_texto_e_recusado_sem_ecoar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p")
            for field in ("--title", "--context", "--decision", "--alternatives", "--consequences"):
                for value in (f"usa {SECRET}", f"chave {SECRET2}", "password=Abcdef123456", "Bearer abcdefghijklmnopqrstuvwxyz0123"):
                    with self.subTest(field=field, value=value[:8]):
                        result = draft(proj, field, value)
                        blob = result.stdout + result.stderr
                        self.assertEqual(result.returncode, 1, blob)
                        for secret in (SECRET, SECRET2, "Abcdef123456", "abcdefghijklmnopqrstuvwxyz0123"):
                            self.assertNotIn(secret, blob)
                        data = json.loads(result.stdout)
                        self.assertEqual(data["error"], "segredo_no_texto")
                        self.assertNotIn("content", data)

    def test_texto_sem_segredo_nao_e_recusado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p")
            result = draft(
                proj,
                "--decision",
                "A chave fica em GOEKIN_API_KEY, lida da variável de ambiente; a senha vem do cofre; o token de acesso dura 1 hora.",
                "--context", "Hoje usamos docs/adr e password: $SENHA em exemplo.",
            )
        if adr.IS_FALLBACK:
            # O fallback não tem exceção de placeholder: recusa mais, para o lado seguro.
            self.assertEqual(json.loads(result.stdout)["error"], "segredo_no_texto")
        else:
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_titulo_repetido_e_recusado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(
                Path(tmp) / "p", {"0001-usar-postgres-como-banco.md": adr_text("0001", "Usar Postgres como banco")}
            )
            for title in ("Usar Postgres como banco", "usar POSTGRES como Banco!", "Usar  Postgres, como banco"):
                with self.subTest(title=title):
                    result = draft(proj, "--title", title)
                    self.assertEqual(result.returncode, 2, result.stdout)
                    data = json.loads(result.stdout)
                    self.assertEqual(data["error"], "duplicado")
                    self.assertEqual(data["duplicate_of"], "ADR-0001")
                    self.assertNotIn("content", data)
            outro = draft(proj, "--title", "Usar Redis como cache")
            self.assertEqual(outro.returncode, 0)

    def test_substituicao_valida_edita_so_a_linha_de_status_do_antigo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(
                Path(tmp) / "p", {"0001-usar-postgres-como-banco.md": adr_text("0001", "Usar Postgres como banco")}
            )
            before = snapshot(proj)
            result = draft(proj, "--title", "Trocar Postgres por outro banco", "--supersedes", "ADR-0001")
            data = json.loads(result.stdout)
            self.assertEqual(snapshot(proj), before)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(data["number"], "0002")
        self.assertEqual(data["supersedes"], "ADR-0001")
        self.assertIn("- Substitui: ADR-0001", data["content"])
        self.assertEqual(
            data["status_edits"],
            [{"path": "docs/adr/0001-usar-postgres-como-banco.md", "from": "- Status: Accepted", "to": "- Status: Superseded by ADR-0002"}],
        )

    def test_mesmo_titulo_so_vale_se_substitui_aquele_registro(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(
                Path(tmp) / "p",
                {
                    "0001-usar-postgres-como-banco.md": adr_text("0001", "Usar Postgres como banco"),
                    "0002-outro.md": adr_text("0002", "Outro"),
                },
            )
            ok = draft(proj, "--supersedes", "1")
            errado = draft(proj, "--supersedes", "2")
        self.assertEqual(ok.returncode, 0, ok.stdout)
        self.assertEqual(errado.returncode, 2)
        self.assertEqual(json.loads(errado.stdout)["error"], "duplicado")

    def test_substituicao_invalida_e_recusada(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(
                Path(tmp) / "p",
                {
                    "0001-a.md": adr_text("0001", "A", status="Superseded by ADR-0002"),
                    "0002-b.md": adr_text("0002", "B", supersedes="0001"),
                    "0003-c.md": adr_text("0003", "C", status="Proposed"),
                    "0004-d.md": adr_text("0004", "D"),
                },
            )
            cases = {
                "9": "substituicao_inexistente",
                "1": "substituicao_repetida",
                "3": "substituicao_de_proposta",
                "2,4": "mais_de_uma_substituicao",
                "abc": "numero_invalido",
            }
            for value, error in cases.items():
                with self.subTest(supersedes=value):
                    result = draft(proj, "--title", "Novo título", "--supersedes", value)
                    self.assertIn(result.returncode, (1, 2))
                    data = json.loads(result.stdout)
                    self.assertEqual(data["error"], error)
                    self.assertNotIn("content", data)
            related = draft(proj, "--title", "Novo título", "--related", "7")
            self.assertEqual(related.returncode, 2)
            self.assertEqual(json.loads(related.stdout)["error"], "relacionado_inexistente")
            good = draft(proj, "--title", "Novo título", "--related", "ADR-0004,2")
            self.assertEqual(good.returncode, 0, good.stdout)
            self.assertIn("- Relacionados: ADR-0004, ADR-0002", json.loads(good.stdout)["content"])

    def test_entrada_por_arquivo_json_e_linha_de_comando_vence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            proj = make_project(tmp_path / "p")
            spec = tmp_path / "spec.json"
            spec.write_text(
                json.dumps(
                    {
                        "title": "Usar fila",
                        "issue": "GOE-5",
                        "context": "Picos de carga.",
                        "decision": "Usar uma fila.",
                        "alternatives": "Chamar direto, descartado pelos picos.",
                        "consequences": "Mais uma peça para operar.",
                    }
                ),
                encoding="utf-8",
            )
            result = run_adr("draft", "--project-dir", str(proj), "--json", "--input", str(spec), "--date", "2026-11-28")
            override = run_adr(
                "draft", "--project-dir", str(proj), "--json", "--input", str(spec), "--title", "Usar fila gerenciada"
            )
            broken = tmp_path / "broken.json"
            broken.write_text("{nao é json", encoding="utf-8")
            bad = run_adr("draft", "--project-dir", str(proj), "--json", "--input", str(broken))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Picos de carga.", json.loads(result.stdout)["content"])
        self.assertEqual(json.loads(override.stdout)["title"], "Usar fila gerenciada")
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(json.loads(bad.stdout)["error"], "entrada_invalida")

    def test_projeto_ausente_e_titulo_sem_letras_sao_erro(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ausente = draft(Path(tmp) / "nao-existe")
            sem_letras = draft(make_project(Path(tmp) / "p"), "--title", "!!! ???")
            data_ruim = draft(make_project(Path(tmp) / "q"), "--date", "ontem")
        self.assertEqual(ausente.returncode, 1)
        self.assertEqual(json.loads(ausente.stdout)["error"], "projeto_ausente")
        self.assertEqual(sem_letras.returncode, 1)
        self.assertEqual(json.loads(sem_letras.stdout)["error"], "titulo_invalido")
        self.assertEqual(data_ruim.returncode, 1)

    def test_slug_sem_acento_e_com_limite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(draft(make_project(Path(tmp) / "p"), "--title", "Adoção de Arquitetura Hexagonal já!").stdout)
            longo = json.loads(draft(make_project(Path(tmp) / "q"), "--title", "palavra " * 30).stdout)
        self.assertEqual(data["slug"], "adocao-de-arquitetura-hexagonal-ja")
        self.assertLessEqual(len(longo["slug"]), 60)
        self.assertRegex(longo["path"], r"^docs/adr/0001-[a-z0-9-]+\.md$")

    def test_pasta_de_adr_pode_ser_outra(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(draft(make_project(Path(tmp) / "p"), "--adr-dir", "docs/decisoes").stdout)
        self.assertEqual(data["path"], "docs/decisoes/0001-usar-postgres-como-banco.md")

    def test_rascunho_passa_na_propria_conferencia(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(
                Path(tmp) / "p", {"0001-usar-postgres-como-banco.md": adr_text("0001", "Usar Postgres como banco")}, index=True
            )
            data = json.loads(
                draft(proj, "--title", "Trocar Postgres por outro banco", "--supersedes", "1", "--alternatives", "Ficar como está.").stdout
            )
            adr_dir = proj / "docs" / "adr"
            (adr_dir / Path(data["path"]).name).write_text(data["content"], encoding="utf-8")
            (adr_dir / "README.md").write_text(
                (adr_dir / "README.md").read_text(encoding="utf-8") + data["index_line"] + "\n", encoding="utf-8"
            )
            sem_edicao = json.loads(check_cmd(proj).stdout)
            old = adr_dir / "0001-usar-postgres-como-banco.md"
            edit = data["status_edits"][0]
            old.write_text(old.read_text(encoding="utf-8").replace(edit["from"], edit["to"], 1), encoding="utf-8")
            com_edicao = json.loads(check_cmd(proj).stdout)
        self.assertFalse(sem_edicao["ok"])
        self.assertEqual({f["kind"] for f in sem_edicao["findings"]}, {"substituicao"})
        self.assertTrue(com_edicao["ok"], com_edicao)


class CheckTest(unittest.TestCase):
    def kinds(self, project: Path) -> list[str]:
        data = json.loads(check_cmd(project).stdout)
        return [f["kind"] for f in data["findings"]]

    def test_conjunto_valido_com_substituicao_esta_em_ordem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(
                Path(tmp) / "p",
                {
                    "0001-a.md": adr_text("0001", "A", status="Superseded by ADR-0002"),
                    "0002-b.md": adr_text("0002", "B", supersedes="0001"),
                    "0003-c.md": adr_text("0003", "C", status="Deprecated"),
                    "0004-d.md": adr_text("0004", "D", status="Proposed"),
                },
                index=True,
            )
            result = check_cmd(proj)
        data = json.loads(result.stdout)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["count"], 4)
        self.assertEqual(data["findings"], [])

    def test_sem_pasta_ou_vazia_nao_inventa_problema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "p"
            root.mkdir()
            sem_pasta = json.loads(check_cmd(root).stdout)
            vazia = json.loads(check_cmd(make_project(Path(tmp) / "q")).stdout)
            ausente = check_cmd(Path(tmp) / "nao-existe")
        for data in (sem_pasta, vazia):
            self.assertTrue(data["ok"])
            self.assertEqual(data["count"], 0)
        self.assertEqual(ausente.returncode, 1)
        self.assertEqual(json.loads(ausente.stdout)["error"], "projeto_ausente")

    def test_cada_problema_do_modelo_e_apontado(self) -> None:
        cases = {
            "issue": {"0001-a.md": adr_text("0001", "A", issue="")},
            "issue_url_errada": {"0001-a.md": adr_text("0001", "A", issue="https://exemplo.com/x")},
            "status_ausente": {"0001-a.md": adr_text("0001", "A", status="")},
            "status_fora_do_modelo": {"0001-a.md": adr_text("0001", "A", status="Aprovado")},
            "secao": {"0001-a.md": adr_text("0001", "A", sections=("Contexto", "Decisão", "Consequências"))},
            "numeracao_diferente": {"0001-a.md": adr_text("0002", "A")},
            "nome": {"adr-a.md": adr_text("0001", "A")},
            "modelo_sem_titulo": {"0001-a.md": "- Status: Accepted\n"},
        }
        expected = {
            "issue": "issue", "issue_url_errada": "issue", "status_ausente": "status",
            "status_fora_do_modelo": "status", "secao": "modelo", "numeracao_diferente": "numeracao",
            "nome": "nome", "modelo_sem_titulo": "modelo",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, adrs in cases.items():
                with self.subTest(case=name):
                    kinds = self.kinds(make_project(Path(tmp) / name, adrs))
                    self.assertIn(expected[name], kinds, kinds)

    def test_alternativas_vazias_ou_sem_motivo_falham_na_conferencia(self) -> None:
        def with_alt(body: str) -> str:
            return adr_text("0001", "A").replace("Texto de Alternativas consideradas.", body)

        bad = {
            "vazia": with_alt(""),
            "so_espacos": with_alt("   "),
            "frase_automatica": with_alt("Nenhuma alternativa foi registrada."),
            "motivo_em_outra_frase": with_alt("Nenhuma alternativa. Porque o prazo é curto."),
        }
        good = {
            "com_motivo": with_alt("Nenhuma alternativa viável, porque o prazo não permite."),
            "lista": with_alt("- MySQL: descartado pelo custo.\n- SQLite: não aguenta a carga."),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in bad.items():
                with self.subTest(case=name):
                    data = json.loads(check_cmd(make_project(Path(tmp) / name, {"0001-a.md": text})).stdout)
                    self.assertFalse(data["ok"])
                    self.assertEqual([f["kind"] for f in data["findings"]], ["alternativas"])
            for name, text in good.items():
                with self.subTest(case=name):
                    data = json.loads(check_cmd(make_project(Path(tmp) / name, {"0001-a.md": text})).stdout)
                    self.assertTrue(data["ok"], data)

    def test_numero_e_titulo_duplicados(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dup_num = make_project(
                Path(tmp) / "a", {"0001-a.md": adr_text("0001", "A"), "0001-b.md": adr_text("0001", "B")}
            )
            dup_title = make_project(
                Path(tmp) / "b", {"0001-a.md": adr_text("0001", "Mesmo título"), "0002-b.md": adr_text("0002", "Mesmo Título!")}
            )
            self.assertIn("numeracao", self.kinds(dup_num))
            self.assertIn("duplicado", self.kinds(dup_title))

    def test_substituicoes_inconsistentes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            antigo_nao_marcado = make_project(
                Path(tmp) / "a", {"0001-a.md": adr_text("0001", "A"), "0002-b.md": adr_text("0002", "B", supersedes="0001")}
            )
            novo_nao_diz = make_project(
                Path(tmp) / "b",
                {"0001-a.md": adr_text("0001", "A", status="Superseded by ADR-0002"), "0002-b.md": adr_text("0002", "B")},
            )
            novo_inexistente = make_project(
                Path(tmp) / "c", {"0001-a.md": adr_text("0001", "A", status="Superseded by ADR-0009")}
            )
            antigo_inexistente = make_project(
                Path(tmp) / "d", {"0002-b.md": adr_text("0002", "B", supersedes="0001")}
            )
            for name, proj in (("a", antigo_nao_marcado), ("b", novo_nao_diz), ("c", novo_inexistente), ("d", antigo_inexistente)):
                with self.subTest(case=name):
                    data = json.loads(check_cmd(proj).stdout)
                    self.assertFalse(data["ok"])
                    self.assertIn("substituicao", [f["kind"] for f in data["findings"]])

    def test_indice_que_nao_lista_o_registro(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p", {"0001-a.md": adr_text("0001", "A"), "0002-b.md": adr_text("0002", "B")})
            (proj / "docs" / "adr" / "README.md").write_text("- [A](0001-a.md)\n", encoding="utf-8")
            data = json.loads(check_cmd(proj).stdout)
        self.assertEqual([f["kind"] for f in data["findings"]], ["indice"])
        self.assertEqual(data["findings"][0]["file"], "0002-b.md")

    def test_segredo_so_arquivo_e_linha_e_vem_primeiro(self) -> None:
        text = adr_text("0001", "A", issue="").splitlines()
        text.insert(8, f"Chave de teste: {SECRET}")
        text.insert(9, f"outra: {SECRET2}")
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p", {"0001-a.md": "\n".join(text) + "\n"})
            result = check_cmd(proj)
        blob = result.stdout + result.stderr
        self.assertNotIn(SECRET, blob)
        self.assertNotIn(SECRET2, blob)
        data = json.loads(result.stdout)
        self.assertEqual(data["findings"][0]["kind"], "segredo")
        self.assertEqual(sorted(f["line"] for f in data["findings"] if f["kind"] == "segredo"), [9, 10])
        self.assertIn("Depois de trocar a chave", data["text"])
        self.assertEqual(data["final_action_id"], "rotate_key")
        self.assertIn("só apagar não resolve", data["text"])
        self.assertIn("issue", [f["kind"] for f in data["findings"]])

    def test_prosa_sobre_chave_nao_e_segredo(self) -> None:
        extra = " A chave fica em GOEKIN_API_KEY e o token de acesso é lido da variável de ambiente. senha: $SENHA."
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p", {"0001-a.md": adr_text("0001", "A", extra=extra)})
            data = json.loads(check_cmd(proj).stdout)
        if adr.IS_FALLBACK:
            # O fallback não tem exceção de placeholder: acusa mais, para o lado seguro.
            self.assertEqual({f["kind"] for f in data["findings"]}, {"segredo"}, data)
        else:
            self.assertTrue(data["ok"], data)

    def test_conferencia_nao_grava_nem_chama_git(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            proj = make_project(tmp_path / "p", {"0001-a.md": adr_text("0001", "A", issue="")})
            work = tmp_path / "work"
            work.mkdir()
            bindir, log = tmp_path / "bin", tmp_path / "calls.log"
            write_stubs(bindir, log)
            env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}"}
            before = snapshot(proj)
            run_adr("check", "--project-dir", str(proj), "--json", cwd=work, env=env)
            run_adr("check", "--project-dir", str(proj), cwd=work, env=env)
            self.assertEqual(snapshot(proj), before)
            self.assertEqual(snapshot(work), {})
            self.assertEqual(log.read_text(encoding="utf-8"), "")

    def test_modo_texto_lista_problemas(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp) / "p", {"0001-a.md": adr_text("0001", "A", issue="")})
            result = run_adr("check", "--project-dir", str(proj))
        self.assertEqual(result.returncode, 0)
        self.assertIn("--- PROBLEMAS", result.stdout)
        self.assertIn("0001-a.md", result.stdout)


class FonteDoScriptTest(unittest.TestCase):
    def test_script_nao_grava_nem_chama_rede_nem_merge(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(check_skill.WRITE_OPEN.search(src))
        self.assertIsNone(check_skill.NETWORK.search(src))
        self.assertIsNone(re.search(r"\bgit\s+merge\b|\bgit\s+push\b|\bgh\s+pr\s+merge\b", src))
        self.assertNotIn("os.environ", src)
        self.assertNotIn("GOEKIN_API_KEY", src)
        self.assertNotIn("shutil", src)
        self.assertNotIn("os.remove", src)
        self.assertNotIn("os.rename", src)

    def test_contrato_do_check_skill_pega_script_que_grava(self) -> None:
        for bad in (
            'Path("x").write_text("y")',
            'open("x", "w")',
            "import subprocess",
            "os.system('git merge')",
            "# git push origin main",
            "p.mkdir(parents=True)",
        ):
            with self.subTest(bad=bad):
                hit = (
                    check_skill.WRITE_OPEN.search(bad)
                    or check_skill.NETWORK.search(bad)
                    or re.search(r"\bgit\s+merge\b|\bgit\s+push\b|\bgh\s+pr\s+merge\b", bad)
                )
                self.assertTrue(hit, bad)


if __name__ == "__main__":
    unittest.main()
