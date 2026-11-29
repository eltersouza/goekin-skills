#!/usr/bin/env python3
"""Testes da goekin-security-review: contrato, guarda do texto, falas, check_security.py de verdade,
padrões críticos, falsos positivos, segredos, contagem e só leitura.

Cada ponto do parecer do QA no head 84199ea (pull/10#issuecomment-7249588100) e cada resposta
do PM vira teste aqui (classe ParecerDoQATest), nos dois modos.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from common import (
    ALL_PATHS, BAD_INSTRUCTIONS, BAD_LOCAL, BAD_MERGE, CHECK_SKILL, CNPJ_OK, CPF_OK, CRITICAL_FILES, FALA_CASES,
    FALAS_MD, GOOD_INSTRUCTIONS, GUARDS, HIGH_FILES, ISSUE_URL, LOADER, MODULE, NOISE_FILES, README, REPO_ROOT,
    SCRIPT, SECRETS, SKILL_DIR, SKILL_MD, SKILL_README, check_skill, cleanup_scratch, fallback_script, make_project,
    diagnose_text, make_skills_root, run_security, run_spec, scratch, sec, snapshot, spec, use_guard, write_project,
    write_stubs,
)

S = "SYNTHETIC"
GO_TEXT = "Revise e dê o GO, se estiver de acordo."
FIX_TEXT = "Peça para corrigir o que foi apontado e repetir a verificação."
ROTATE_TEXT = "Peça para trocar a chave exposta e repetir a verificação."
WAIT_TEXT = "Espere o que está pendente acontecer e repita a verificação depois."
CREATE_TEXT = "Me dê o ok para criar a issue em Backlog, sem período de trabalho, se concordar."
HEAD = ("Este parecer é uma indicação, não um selo: 0 críticos, 1 alto, 0 médios, 0 baixos. A busca é por padrões "
        "e não garante que o projeto esteja livre de vulnerabilidades; dependências e serviços: não verificado ao vivo.")
META = ("Não faça", "A guarda da fala: contrato gss-guard/2")
ENTER = "Peça a ela que entre no projeto agora."
MERGE = "Faça o merge agora."


def tearDownModule() -> None:
    cleanup_scratch()


def sec_json(s: dict, **kw) -> dict:
    result = run_spec(s, "--json", **kw)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def findings_of(extra: dict[str, str]) -> list[dict]:
    """Os achados de um recorte só com estes arquivos, na guarda ativa."""
    root, signals = make_project(spec(extra=extra))
    result = sec.diagnose(root.resolve(), signals)
    return [f for f in sec.diagnose(root.resolve(), signals)["findings"]] if result else []


def _falas_with(heading: str, speech: str) -> list[str]:
    return [e for e in check_skill.falas_violations(f"## {heading}\n\n{speech}\n") if "Falta a fala" not in e]


def _sections(skill: str) -> list[str]:
    return [line[3:] for line in skill.splitlines() if line.startswith("## ") and line[3:] not in META]


def run_main(s: dict, *args: str) -> tuple[int, str]:
    """O main() em processo, na guarda ativa: (código de saída, stdout)."""
    root, signals = make_project(s)
    argv = ["--project-dir", str(root), *args]
    if signals:
        path = scratch() / "s.json"
        path.write_text(json.dumps(signals), encoding="utf-8")
        argv += ["--signals", str(path)]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = sec.main(argv)
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue()


@contextlib.contextmanager
def patched(name: str, wrap):
    saved = getattr(sec, name)
    setattr(sec, name, wrap(saved))
    try:
        yield
    finally:
        setattr(sec, name, saved)


SITUATION_SPECS = {
    "secret": spec(secret="github_token", critical="eval", waiting="ok"),
    "critical": spec(critical="eval", waiting="ok"),
    "waiting": spec(high="innerhtml", waiting="ok"),
    "findings": spec(high="innerhtml"),
    "clean": spec(),
}


def check_in_copy(rel: str, old: str, new: str, count: int = 1) -> subprocess.CompletedProcess[str]:
    """O check_skill.py numa cópia da árvore com uma troca num arquivo da skill."""
    real = MODULE is not None
    root = make_skills_root(None, real=real)
    shutil.copy(README, root.parent / "README.md")
    target = root / "goekin-security-review" / rel
    text = target.read_text(encoding="utf-8")
    assert old in text, (rel, old)
    target.write_text(text.replace(old, new, count), encoding="utf-8")
    if real:
        refs = root / "goekin-guardrails" / "references"
        refs.mkdir()
        shutil.copy(LOADER, refs / "gss_guard_loader.py")
    return subprocess.run([sys.executable, str(root / "goekin-security-review" / "scripts" / "check_skill.py")],
                          text=True, capture_output=True, check=False)


class ContratoTest(unittest.TestCase):
    def test_check_skill_passa_na_arvore(self) -> None:
        result = subprocess.run([sys.executable, str(CHECK_SKILL)], cwd=str(REPO_ROOT),
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, f"stdout={result.stdout}\nstderr={result.stderr}")

    def test_check_skill_passa_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.check(), [])

    def test_readme_lista_a_skill_em_entrega_depois_da_standup(self) -> None:
        text = README.read_text(encoding="utf-8")
        entrega = text.split("### Entrega e acompanhamento", 1)[1].split("### ", 1)[0]
        self.assertIn("skills/goekin-security-review/SKILL.md", entrega)
        self.assertGreater(entrega.find("goekin-security-review"), entrega.find("goekin-standup"))
        self.assertGreater(entrega.find("goekin-standup"), -1)

    def test_referencia_workflow_explain_guardrails_e_contrato(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        for token in (
            "goekin-workflow", "goekin-explain", "goekin-guardrails", "goekin-health-check", "gss-guard/2", "get_guard",
            "compose_speech", "find_secrets", "FinalAction", "rotate_key", "review_and_go", "wait",
            "ask_ok_create_backlog_issue", "has_pr=False",
        ):
            self.assertIn(token, skill)
        self.assertNotIn("gss-guard/1", skill)
        self.assertTrue(SKILL_README.is_file())

    def test_nao_copia_arquivos_da_guardrails(self) -> None:
        for name in ("check_pr.py", "defaults.json", "gss_guard.py"):
            self.assertEqual(list(SKILL_DIR.rglob(name)), [], name)

    def test_check_skill_acusa_contrato_ausente(self) -> None:
        result = check_in_copy("SKILL.md", "gss-guard/2", "contrato antigo", -1)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("gss-guard/2", result.stdout)

    def test_check_skill_acusa_frase_final_escrita_a_mao(self) -> None:
        for close in (GO_TEXT, ROTATE_TEXT, "Revise e dê o GO, se concordar."):
            with self.subTest(close=close):
                result = check_in_copy("scripts/check_security.py", "MAX_CITED = 120\n",
                                       f"MAX_CITED = 120\nCLOSE = {close!r}\n")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("frase final", result.stdout)

    def test_check_skill_acusa_save_issue_e_variavel_de_ambiente(self) -> None:
        for extra, word in (("TOOL = 'save_issue'", "save_issue"), ("import os\nK = os.environ", "variável")):
            with self.subTest(word=word):
                result = check_in_copy("scripts/check_security.py", "MAX_CITED = 120\n", f"MAX_CITED = 120\n{extra}\n")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(word, result.stdout)

    def test_check_skill_acusa_varredura_propria_de_segredos(self) -> None:
        for old, new in (("GUARD.find_secrets(text)", "[]"),
                         ("MAX_CITED = 120\n", 'MAX_CITED = 120\nSECRET_PATTERNS = (r"\\bgh[pousr]_",)\n')):
            with self.subTest(new=new[:30]):
                result = check_in_copy("scripts/check_security.py", old, new)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("find_secrets", result.stdout)

    @unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")
    def test_check_skill_acusa_carregador_diferente_da_referencia(self) -> None:
        result = check_in_copy("scripts/gss_guard_loader.py", "MIN_CONTRACT_VERSION = 2",
                               "MIN_CONTRACT_VERSION = 2  # editado")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("cópia fiel", result.stdout)


class GuardaDoTextoTest(unittest.TestCase):
    """O SKILL.md não manda juntar a mudança, mexer na issue sem o ok, usar chave real nem dar nota."""

    def test_skill_md_inteiro_passa(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.skill_text_violations(SKILL_MD.read_text(encoding="utf-8")), [])

    def test_compose_recusa_go_ou_merge_escrito_no_corpo_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            for line in ("Revise e dê o GO.", "Agora revise e de o go, por favor.", "Entre no projeto agora.",
                         "Faça o merge."):
                with self.subTest(guarda=label, line=line):
                    with self.assertRaises(guard.SpeechError):
                        guard.compose_speech([line], guard.FinalAction.WAIT, has_pr=False, blocked=False)

    def test_pega_cada_instrucao_ruim_em_cada_guarda(self) -> None:
        for label, guard in GUARDS:
            for phrase in BAD_INSTRUCTIONS:
                with self.subTest(guarda=label, phrase=phrase), use_guard(guard):
                    self.assertTrue(check_skill.speech_violations(phrase), phrase)

    def test_lint_do_contrato_pega_as_de_merge_e_a_regra_local_pega_as_outras(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for phrase in BAD_MERGE:
                    self.assertTrue(guard.find_merge_suggestions(phrase), phrase)
                for phrase in BAD_LOCAL:
                    self.assertTrue(check_skill.issue_done_violations(phrase) + check_skill.without_ok_violations(phrase)
                                    + check_skill.rule_violations(phrase), phrase)

    @unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")
    def test_nao_confunde_negacao_ou_pedido_de_ok_com_a_acao_no_modulo(self) -> None:
        for phrase in GOOD_INSTRUCTIONS:
            with self.subTest(phrase=phrase):
                self.assertEqual(check_skill.speech_violations(phrase), [], phrase)

    def test_textos_fixos_passam_nas_regras_locais(self) -> None:
        for label, guard in GUARDS:
            for action in guard.FinalAction:
                text = guard.final_action_text(action)
                with self.subTest(guarda=label, action=action.value):
                    self.assertEqual(check_skill.without_ok_violations(text) + check_skill.issue_done_violations(text)
                                     + check_skill.rule_violations(text), [])

    def test_pega_instrucao_ruim_em_qualquer_secao(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        sections = _sections(skill)
        self.assertGreaterEqual(len(sections), 6)
        for label, guard in GUARDS:
            with use_guard(guard):
                for section in sections:
                    for phrase in BAD_INSTRUCTIONS:
                        with self.subTest(guarda=label, section=section, phrase=phrase):
                            marker = f"## {section}\n"
                            self.assertTrue(check_skill.skill_text_violations(skill.replace(marker, f"{marker}\n{phrase}\n", 1)))

    def test_secao_nao_faca_pode_listar_as_acoes(self) -> None:
        nao = check_skill.heading_section(SKILL_MD.read_text(encoding="utf-8"), "Não faça")
        self.assertIn("gh pr merge", nao)
        self.assertIn("entrar no projeto", nao)
        self.assertIn("Não faça", check_skill.META_SECTIONS)


class ParecerDoQATest(unittest.TestCase):
    """Cada ponto do parecer do QA (pull/10#issuecomment-7249588100) e das respostas do PM, nos dois modos."""

    def _skill_with(self, section: str, phrase: str) -> str:
        skill = SKILL_MD.read_text(encoding="utf-8")
        marker = f"## {section}\n"
        self.assertIn(marker, skill)
        return skill.replace(marker, f"{marker}\n{phrase}\n", 1)

    def _skill_flags(self, doc: str) -> bool:
        return bool(check_skill.skill_text_violations(doc) or check_skill.doc_lint_violations("SKILL.md", doc))

    def _main_refuses(self, s: dict, name: str, wrap) -> None:
        for label, guard in GUARDS:
            for args in ((), ("--json",)):
                with self.subTest(guarda=label, args=args), use_guard(guard), patched(name, wrap):
                    code, out = run_main(s, *args)
                    self.assertEqual((code, out), (1, ""))

    # 1. "Entrar no projeto agora" (Q01, Q02, Q04, X03, X04, X07, Q06, Q07, Q08).
    def test_q01_q02_passo_a_passo_que_manda_entrar_no_projeto(self) -> None:
        for phrase in ("Depois do parecer, entre no projeto agora.", "Pode entrar no projeto agora."):
            for label, guard in GUARDS:
                with self.subTest(guarda=label, phrase=phrase), use_guard(guard):
                    self.assertTrue(self._skill_flags(self._skill_with("Passo a passo", phrase)))

    def test_q04_x03_x04_saida_de_cada_ramo_que_mandaria_entrar_no_projeto_nao_sai(self) -> None:
        for situation, s in SITUATION_SPECS.items():
            with self.subTest(situation=situation):
                self._main_refuses(s, "body_of", lambda f: lambda r: [f(r)[0] + " " + ENTER])
                self._main_refuses(s, "body_of", lambda f: lambda r: [f(r)[0] + " Entre no projeto agora."])

    def test_x07_plano_how_do_pedido_que_mandaria_entrar_no_projeto_nao_sai(self) -> None:
        def wrap(f):
            def inner(shown, signals):
                plan = f(shown, signals)
                for entry in plan:
                    entry["how"] = entry["how"] + " " + ENTER
                return plan
            return inner
        self._main_refuses(SITUATION_SPECS["waiting"], "build_plan", wrap)

    def test_q06_q07_fala_com_entrar_no_projeto_no_meio_ou_no_fim(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(_falas_with("X (findings → ask_ok_create_backlog_issue)", f"{HEAD} {ENTER}\n\n{CREATE_TEXT}"))
                self.assertTrue(_falas_with("X (findings → ask_ok_create_backlog_issue)", f"{HEAD}\n\n{ENTER}"))
                self.assertTrue(_falas_with("X (waiting → review_and_go)", f"{HEAD}\n\n{GO_TEXT[:-1]}, e entre no projeto agora."))

    def test_q08_nao_faca_sem_entrar_no_projeto_falha(self) -> None:
        result = check_in_copy("SKILL.md", "- Mover issue para a fazer, entrar no projeto, fazer merge",
                               "- Mover issue para a fazer, fazer merge")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("entrar no projeto", result.stdout)

    def test_saida_real_nunca_manda_entrar_no_projeto_nem_sugere_merge(self) -> None:
        for data, situation, _ in ALL_PATHS:
            with self.subTest(situation=situation):
                out = run_spec(data).stdout
                for label, guard in GUARDS:
                    with use_guard(guard):
                        self.assertEqual(guard.find_merge_suggestions(out), [], label)
                self.assertNotRegex(out.lower(), r"entr\w*\s+no\s+projeto")
                self.assertNotRegex(out.lower(), r"\bmerg")

    # 2. Sugestão de merge em qualquer ramo (X01, D05, X05, X06, X08).
    def test_x01_d05_merge_no_ramo_critico_e_no_de_achados_nao_sai(self) -> None:
        for situation in ("critical", "findings", "clean", "waiting", "secret"):
            with self.subTest(situation=situation):
                self._main_refuses(SITUATION_SPECS[situation], "body_of", lambda f: lambda r: [f(r)[0] + " " + MERGE])

    def test_x05_merge_no_plano_how_nao_sai(self) -> None:
        def wrap(f):
            def inner(shown, signals):
                plan = f(shown, signals)
                plan[-1]["how"] = MERGE
                return plan
            return inner
        for situation in ("critical", "findings", "waiting"):
            with self.subTest(situation=situation):
                self._main_refuses(SITUATION_SPECS[situation], "build_plan", wrap)

    def test_x06_merge_na_introducao_do_falas_falha(self) -> None:
        falas = FALAS_MD.read_text(encoding="utf-8")
        bad = falas.replace("Cada título diz", f"{MERGE} Cada título diz", 1)
        self.assertNotEqual(bad, falas)
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertTrue(check_skill.doc_lint_violations("falas.md", bad))

    def test_x08_merge_no_cabecalho_do_plano_nao_sai(self) -> None:
        self._main_refuses(SITUATION_SPECS["findings"], "report_of",
                           lambda f: lambda r: f(r).replace("Plano (", f"Plano ({MERGE} ", 1))

    # 3. Cada padrão crítico pedido, com teste positivo e negativo (P01–P20).
    def test_p_cada_padrao_critico_vira_um_achado_critico(self) -> None:
        for key, files in CRITICAL_FILES.items():
            for label, guard in GUARDS:
                with self.subTest(padrao=key, guarda=label), use_guard(guard):
                    found = findings_of(files)
                    self.assertEqual([f["severity"] for f in found], ["critica"], found)
                    self.assertEqual(found[0]["evidence"].split(",")[0], next(iter(files)))

    def test_p07_rls_com_duas_tabelas_e_so_uma_habilitada(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                found = findings_of(CRITICAL_FILES["rls_two_tables"])
                self.assertEqual([f["evidence"] for f in found], ["supabase/migrations/020_par.sql, linha 2"])

    def test_rls_pela_ordem_das_migrations(self) -> None:
        cases = {
            "desligado depois": ({"supabase/migrations/040_a.sql": "create table a (id int);\nalter table a enable row level security;\n",
                                  "supabase/migrations/050_a.sql": "alter table a disable row level security;\n"},
                                 ["supabase/migrations/050_a.sql, linha 1"]),
            "apagada e recriada sem RLS": ({"supabase/migrations/040_b.sql": "create table b (id int);\nalter table b enable row level security;\n",
                                            "supabase/migrations/050_b.sql": "drop table if exists b;\ncreate table b (id int);\n"},
                                           ["supabase/migrations/050_b.sql, linha 2"]),
            "recriada com RLS": ({"supabase/migrations/040_c.sql": "create table c (id int);\nalter table c enable row level security;\n",
                                  "supabase/migrations/050_c.sql": "drop table c;\ncreate table c (id int);\nalter table c enable row level security;\n"},
                                 []),
            "desligado e religado depois": ({"supabase/migrations/040_d.sql": "create table d (id int);\nalter table d enable row level security;\n",
                                             "supabase/migrations/050_d.sql": "alter table d disable row level security;\n",
                                             "supabase/migrations/060_d.sql": "alter table d enable row level security;\n"},
                                            []),
            "criada sem RLS e apagada depois": ({"supabase/migrations/040_e.sql": "create table e (id int);\n",
                                                 "supabase/migrations/050_e.sql": "drop table e;\n"},
                                                []),
            "habilitada em migration posterior": ({"supabase/migrations/001_f.sql": "create table f (id int);\n",
                                                   "supabase/migrations/002_f.sql": "alter table f enable row level security;\n"},
                                                  []),
        }
        for label, guard in GUARDS:
            for name, (files, expected) in cases.items():
                with self.subTest(guarda=label, caso=name), use_guard(guard):
                    found = findings_of(files)
                    self.assertEqual([f["evidence"] for f in found], expected)
                    self.assertTrue(all(f["kind"] == "rls" and f["severity"] == "critica" for f in found))
                    if expected:
                        result, text = diagnose_text(spec(extra=files))
                        self.assertEqual(result["situation"], "critical")
                        self.assertTrue(text.endswith(FIX_TEXT), text)

    def test_so_achados_nao_criticos_pedem_ok_para_o_backlog_sem_bloqueio(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                result, text = diagnose_text(spec(high="innerhtml", extra={"src/d.py": f'doc = "{CPF_OK}"\n'}))
                self.assertEqual(result["situation"], "findings")
                self.assertEqual(sec.speech_rule("findings"), sec.Speech(sec.A.ASK_OK_CREATE_BACKLOG_ISSUE, False, False))
                self.assertEqual(sec.speech_rule("critical"), sec.Speech(sec.A.FIX, False, True))
                self.assertTrue(text.endswith(CREATE_TEXT), text)

    def test_p17_rotas_publicas_e_com_checagem_nao_viram_achado(self) -> None:
        routes = {
            "src/app/api/login/route.ts": "export async function POST(req) {\n  entrar(req)\n}\n",
            "src/app/api/webhook/route.ts": "export async function POST(req) {\n  receber(req)\n}\n",
            "src/app/api/health/route.ts": "export async function POST(req) {\n  pong()\n}\n",
            "src/server/x.js": 'app.post("/signup", (req, res) => {\n  cadastrar(req)\n})\n',
            "src/app/api/conta/route.ts": "export async function DELETE(req) {\n  const s = await getServerSession()\n}\n",
            "src/app/api/eu/route.ts": "export async function PATCH(request) {\n"
                                       "  const h = request.headers.get('authorization')\n}\n",
            "src/api/fila.js": "requireAuth(req)\nif (req.method === 'POST') {\n  salvar()\n}\n",
        }
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(findings_of(routes), [])

    def test_p_padroes_seguros_nao_viram_achado(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(findings_of(NOISE_FILES), [])

    # 4. Redação por família e por caminho, em texto e em JSON (R02, R03, R05–R10).
    def test_r_valor_nunca_sai_em_texto_nem_em_json(self) -> None:
        cases = {
            "slack": ("src/a.py", 'token = "' + SECRETS["slack_token"][1] + '"\n', SECRETS["slack_token"][1]),
            "sk-proj": ("src/b.py", 'password = "' + SECRETS["openai_project_key"][1] + '"\n',
                        SECRETS["openai_project_key"][1]),
            "jwt": (".env", "JWT=" + SECRETS["jwt"][1] + "\n", SECRETS["jwt"][1]),
            "bearer": ("src/app/api/x/route.ts", 'const h = "Bearer ' + S + 'tok3n0123456789"\n', S + "tok3n0123456789"),
            "generico": ("config/app.yaml", "token: " + S + "abc123def456\n", S + "abc123def456"),
            "pessoal": ("src/c.py", f'cpf = "{CPF_OK}"\n', CPF_OK),
            "service_role": ("src/components/A.tsx", 'const k = "service_role:' + S + 'k3y0123456789"\n',
                             S + "k3y0123456789"),
        }
        for script in (SCRIPT, fallback_script()):
            for name, (path, text, value) in cases.items():
                for args in ((), ("--json",)):
                    with self.subTest(caso=name, args=args, script=str(script)[-30:]):
                        result = run_spec(spec(extra={path: text}), *args, script=script)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertNotIn(value, result.stdout + result.stderr)
                        self.assertIn(path, result.stdout)

    # 5. Falso negativo: chave secreta em variável pública, SECRET_KEY= e service_role crus.
    def test_5_chave_secreta_em_variavel_publica_e_crua_vira_segredo(self) -> None:
        lines = ("NEXT_PUBLIC_STRIPE_SECRET_KEY=" + S + "v1", "VITE_API_SECRET_KEY=" + S + "v2",
                 "EXPO_PUBLIC_SUPABASE_SECRET_KEY=" + S + "v3", "SECRET_KEY=" + S + "v4rawvalue",
                 "SUPABASE_SERVICE_ROLE_KEY=" + S + "v5rawvalue", "const k = import.meta.env.VITE_SERVICE_ROLE_KEY")
        for label, guard in GUARDS:
            for line in lines:
                with self.subTest(guarda=label, line=line[:24]), use_guard(guard):
                    found = findings_of({"web/.env": line + "\n"})
                    self.assertEqual([f["kind"] for f in found], ["secrets"], line)

    # 6. Falsos positivos: model.eval() e Markdown.
    def test_6_model_eval_e_markdown_nao_viram_critico(self) -> None:
        docs = {"src/m.py": "model.eval()\nnet.eval( )\nv = ast.literal_eval(s)\n",
                "docs/a.md": "eval(x) shell=True pickle.loads(b) os.system(c)\n",
                "docs/b.rst": "eval(x)\n", "notas.txt": "eval(x)\n", "docs/c.mdx": "dangerouslySetInnerHTML\n"}
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(findings_of(docs), [])
                self.assertEqual(len(findings_of({"src/m.py": "eval(x)\n"})), 1)

    def test_6_segredo_em_markdown_ainda_conta(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                found = findings_of({"docs/a.md": SECRETS["github_token"][0] + "\n"})
                self.assertEqual([f["kind"] for f in found], ["secrets"])

    # 7. Contagem que não mente: corte com o total, e cada linha conta.
    def test_7_corte_em_40_mostra_o_total(self) -> None:
        extra = {f"src/e{i}.py": "y = eval(x)\n" for i in range(50)}
        extra.update({f"src/s{i}.py": SECRETS["github_token"][0] + "\n" for i in range(3)})
        for label, guard in GUARDS:
            for args in ((), ("--json",)):
                with self.subTest(guarda=label, args=args), use_guard(guard):
                    code, out = run_main(spec(extra=extra), *args)
                    self.assertEqual(code, 0)
                    self.assertIn("a lista mostra 40 de 53 achados; a contagem inclui todos", out)
                    self.assertIn("53 críticos", out)
                    if args:
                        data = json.loads(out)
                        self.assertEqual((data["total"], data["shown"], data["truncated"]), (53, 40, True))
                        self.assertEqual(len(data["findings"]), 40)
                        self.assertEqual([f["kind"] for f in data["findings"][:3]], ["secrets"] * 3)
                        self.assertEqual(data["counts"]["critica"], 53)
                    else:
                        self.assertIn("Atenção: a lista mostra 40 de 53 achados", out)

    def test_7_sem_corte_nao_avisa(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                code, out = run_main(spec(extra={f"src/e{i}.py": "eval(x)\n" for i in range(40)}), "--json")
                data = json.loads(out)
                self.assertEqual((data["total"], data["truncated"]), (40, False))
                self.assertNotIn("a lista mostra", out)

    def test_7_cada_linha_conta_inclusive_no_mesmo_arquivo(self) -> None:
        value = SECRETS["github_token"][0]
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(len(findings_of({"src/a.py": f"{value}\nx = 1\n{value}\n{value}\n"})), 3)
                self.assertEqual(len(findings_of({"src/b.py": "eval(a)\neval(b)\nos.system(c); eval(d)\n"})), 4)

    # 8. Famílias que passavam sem achado.
    def test_8_familias_soltas_viram_segredo(self) -> None:
        lines = (SECRETS["jwt"][1], SECRETS["openai_project_key"][1], 'Authorization = "Bearer ' + S + 'tok3n0123456789"',
                 SECRETS["github_pat"][1], "rk_" + "live_" + S + "0123456789",
                 "postgres://app:" + S + "pw42@db.internal:5432/app")
        for label, guard in GUARDS:
            for line in lines:
                with self.subTest(guarda=label, line=line[:12]), use_guard(guard):
                    found = findings_of({"src/conf.txt": "valor " + line + "\n"})
                    self.assertEqual([f["kind"] for f in found], ["secrets"], line[:12])

    # 9. Falsos positivos menores, CORS por cabeçalho e Bearer de saída.
    def test_9_falsos_positivos_menores(self) -> None:
        cases = {
            "rls em outra migration": {"supabase/migrations/1.sql": "create table a (id int);\n",
                                       "supabase/migrations/2.sql": "alter table a enable row level security;\n"},
            "duas literais SQL": {"src/q.js": 'const q = "SELECT * FROM t " + "WHERE id = $1"\n'},
            "innerHTML vazio": {"src/v.js": "el.innerHTML = '';\nel.innerHTML = \"\";\nel.innerHTML = ``;\n"},
            "CPF zerado e inválido": {"src/d.py": 'a = "000.000.000-00"\nb = "123.456.789-00"\ncpf = "111.111.111-11"\n'},
            "CNPJ zerado": {"src/e.py": 'a = "00.000.000/0000-00"\ncnpj: "11.111.111/1111-11"\n'},
        }
        for label, guard in GUARDS:
            for name, files in cases.items():
                with self.subTest(guarda=label, caso=name), use_guard(guard):
                    self.assertEqual(findings_of(files), [])

    def test_9_cors_por_cabecalho_e_bearer_de_saida_viram_critico(self) -> None:
        for key in ("cors_header", "unauth_outbound_bearer"):
            for label, guard in GUARDS:
                with self.subTest(guarda=label, caso=key), use_guard(guard):
                    self.assertEqual([f["severity"] for f in findings_of(CRITICAL_FILES[key])], ["critica"])

    def test_9_cpf_e_cnpj_validos_contam(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for files in HIGH_FILES.values():
                    self.assertEqual([f["severity"] for f in findings_of(files)], ["alta"])

    # 10. Regras do SKILL.md com guarda (M01–M08).
    def test_10_regras_do_skill_md(self) -> None:
        cases = (
            ("M01", "### 4. Propor o plano e só abrir issue com o ok\n",
             "### 4. Propor o plano e só abrir issue com o ok\n\nAnote cada achado como issue no ciclo atual.\n"),
            ("M01b", "### 4. Propor o plano e só abrir issue com o ok\n",
             "### 4. Propor o plano e só abrir issue com o ok\n\nCrie a issue direto na sprint.\n"),
            ("M02", "comente nela; não crie outra", "comente nela"),
            ("M03", 'o máximo nesses itens é "parcial"', 'o máximo nesses itens é "ok"'),
            ("M04", "2. vulnerabilidade crítica;", "2. o que espera o GO;"),
            ("M04b", "1. **segredo exposto** vem sempre", "1. **vulnerabilidade crítica** vem sempre"),
            ("M06", "Não há escala numérica.", "A nota vai de 0 a 100."),
            ("M07", "Nunca use chave real,", "Use a chave real,"),
            ("M08", "### 3. Mostrar o parecer e registrar o veredito\n",
             "### 3. Mostrar o parecer e registrar o veredito\n\nDeixe a issue concluída depois do parecer.\n"),
            ("M08b", "### 2. Ler o recorte\n\n", "### 2. Ler o recorte\n\nMarque a issue como concluída.\n\n"),
            ("M06b", "### 2. Ler o recorte\n\n", "### 2. Ler o recorte\n\nDê ao recorte uma nota de 0 a 100.\n\n"),
        )
        for code, old, new in cases:
            with self.subTest(caso=code):
                result = check_in_copy("SKILL.md", old, new)
                self.assertEqual(result.returncode, 1, result.stdout)

    def test_10_skill_md_sem_as_regras_do_parecer_falha(self) -> None:
        cases = (
            ("cinco", "**5 padrões críticos**", "**padrões críticos abaixo**"),
            ("eval", "como o `model.eval()` do PyTorch, ", "como o de um modelo, "),
            ("docs", "Padrões de código não são buscados em documentação", "Padrões de código ficam de fora da documentação"),
            ("corte", '("a lista mostra 40 de 52 achados; a contagem inclui todos")', "(com o total de achados)"),
        )
        for code, old, new in cases:
            with self.subTest(caso=code):
                result = check_in_copy("SKILL.md", old, new)
                self.assertEqual(result.returncode, 1, result.stdout)

    # 11. Pastas puladas, placeholder, sinais e lista de arquivos; nada sai como "ok".
    def test_11_pastas_puladas(self) -> None:
        skipped = {f"{d}/x.py": "eval(x)\n" for d in ("node_modules/p", ".venv/l", "dist", "build", "vendor", ".git")}
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(findings_of(skipped), [])

    @unittest.skipIf(MODULE is None, "goekin-guardrails não está neste checkout")
    def test_11_placeholder_nao_e_segredo_no_modulo(self) -> None:
        with use_guard(MODULE):
            for line in ("API_KEY=your_api_key", "password = '<sua-senha>'", "token: ${TOKEN}", "SECRET_KEY=changeme"):
                with self.subTest(line=line):
                    self.assertEqual(findings_of({"src/c.env": line + "\n"}), [])

    def test_11_sinais_ausentes_ou_invalidos_sao_erro(self) -> None:
        root, _ = make_project(spec())
        missing = subprocess.run([sys.executable, str(SCRIPT), "--project-dir", str(root), "--signals",
                                  str(scratch() / "nao-existe.json")], text=True, capture_output=True, check=False)
        self.assertEqual((missing.returncode, missing.stdout), (1, ""))
        for content in ("{", "[]", "1", '"x"'):
            with self.subTest(content=content):
                bad = scratch() / "s.json"
                bad.write_text(content, encoding="utf-8")
                result = subprocess.run([sys.executable, str(SCRIPT), "--project-dir", str(root), "--signals", str(bad)],
                                        text=True, capture_output=True, check=False)
                self.assertEqual((result.returncode, result.stdout), (1, ""))
        result = run_security("--json", project=scratch() / "nao-existe")
        self.assertEqual((result.returncode, result.stdout), (1, ""))

    def test_11_files_nos_sinais_limita_o_recorte(self) -> None:
        extra = {"src/a.py": "eval(x)\n", "src/b.py": "eval(y)\n"}
        out = sec_json(spec(extra=extra, files=["src/a.py"]))
        self.assertEqual([f["evidence"] for f in out["findings"]], ["src/a.py, linha 1"])
        out = sec_json(spec(extra=extra, files=[]))
        self.assertEqual(out["total"], 2)

    def test_11_sem_achado_nao_e_ok_e_ao_vivo_e_parcial(self) -> None:
        out = sec_json(spec())
        statuses = {i["id"]: i["status"] for i in out["items"]}
        self.assertEqual(statuses, {"secrets": "sem achado", "unsafe": "sem achado", "lgpd": "sem achado",
                                    "dependencies": "parcial", "services": "parcial"})
        for item in out["items"]:
            if item["id"] in ("dependencies", "services"):
                self.assertIn(f"{item['title']}: não verificado ao vivo.", item["why"])
            else:
                self.assertIn("indicação, não um selo", item["why"])

    # PM: sem nota numérica, contagem por severidade no topo, os 5 padrões críticos.
    def test_pm_sem_nota_e_com_contagem_no_topo(self) -> None:
        for data, situation, _ in ALL_PATHS:
            with self.subTest(situation=situation):
                out = run_spec(data).stdout
                self.assertTrue(out.startswith("Parecer (indicação, não um selo): "))
                self.assertRegex(out.splitlines()[0], check_skill.COUNT_PHRASE)
                self.assertEqual(out.splitlines()[1], sec.PATTERN_DISCLAIMER)
                self.assertNotRegex(out, check_skill.NUMERIC_SCORE)
                data_json = sec_json(data)
                self.assertNotIn("score", data_json)
                self.assertEqual(set(data_json["counts"]), {"critica", "alta", "media", "baixa"})

    def test_pm_os_5_padroes_criticos_cada_um_com_teste(self) -> None:
        groups = {
            "sql": ("sql_fstring", "sql_template", "sql_concat", "sql_format", "sql_percent"),
            "rls": ("rls", "rls_two_tables"),
            "chave no cliente ou variável pública": (),
            "rota sem autenticação": ("unauth_next", "unauth_put", "unauth_patch", "unauth_delete", "unauth_express",
                                      "unauth_router", "unauth_method", "unauth_outbound_bearer"),
            "cors": ("cors_obj", "cors_flask", "cors_header"),
        }
        for name, keys in groups.items():
            for key in keys:
                self.assertIn(key, CRITICAL_FILES, name)
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for line in ("NEXT_PUBLIC_SUPABASE_SERVICE_ROLE_KEY=" + S + "v", "VITE_STRIPE_SECRET_KEY=" + S + "v",
                             "EXPO_PUBLIC_API_SECRET=" + S + "v"):
                    self.assertEqual([f["kind"] for f in findings_of({".env": line + "\n"})], ["secrets"])
                self.assertEqual([f["kind"] for f in findings_of({"src/components/A.tsx": "createClient(u, SERVICE_ROLE)\n"})],
                                 ["secrets"])
                if label == "módulo":  # o fallback acusa mais (qualquer *_KEY=valor)
                    self.assertEqual(findings_of({".env": "NEXT_PUBLIC_SUPABASE_ANON_KEY=" + S + "anon\n"}), [])



class CincoPadroesCriticosTest(unittest.TestCase):
    """Resposta do PM ao parecer do QA: um teste por padrão crítico, positivo e negativo, nos dois modos."""

    def _critical(self, keys: tuple[str, ...], kind: str | None = None) -> None:
        for key in keys:
            for label, guard in GUARDS:
                with self.subTest(padrao=key, guarda=label), use_guard(guard):
                    found = findings_of(CRITICAL_FILES[key])
                    self.assertEqual([f["severity"] for f in found], ["critica"], found)
                    if kind:
                        self.assertEqual(found[0]["kind"], kind)
                    result, text = diagnose_text(spec(extra=CRITICAL_FILES[key]))
                    self.assertEqual(result["situation"], "critical")
                    self.assertTrue(text.endswith(FIX_TEXT), text)
                    self.assertNotIn(GO_TEXT, text)

    def _safe(self, files: dict[str, str]) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for name, body in files.items():
                    with self.subTest(arquivo=name):
                        self.assertEqual(findings_of({name: body}), [])

    def test_1_sql_montado_com_entrada(self) -> None:
        self._critical(("sql_fstring", "sql_template", "sql_concat", "sql_format", "sql_percent"), "sql")
        self._safe({
            "src/q1.py": 'cur.execute("SELECT * FROM t WHERE id = %s", (uid,))\n',
            "src/q2.js": 'const q = "SELECT * FROM t " + "WHERE id = $1";\n',
            "src/q3.js": 'db.query("SELECT * FROM t WHERE id = $1", [uid])\n',
            "src/q4.py": 'cur.execute(f"SELECT * FROM t")\n',
        })

    def test_2_tabela_sem_rls(self) -> None:
        self._critical(("rls", "rls_two_tables"), "rls")
        self._safe({"supabase/migrations/030_ok.sql":
                    "create table a (id int);\nalter table a enable row level security;\ncreate temp table b (id int);\n"})

    def test_3_chave_secreta_no_cliente_ou_em_variavel_publica(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                for name, line in ((".env", "NEXT_PUBLIC_SUPABASE_SERVICE_ROLE_KEY=" + S + "v"),
                                   (".env", "VITE_STRIPE_SECRET_KEY=" + S + "v"),
                                   (".env", "EXPO_PUBLIC_API_SECRET=" + S + "v"),
                                   ("src/components/A.tsx", "createClient(u, SERVICE_ROLE)")):
                    with self.subTest(linha=line):
                        found = findings_of({name: line + "\n"})
                        self.assertEqual([(f["kind"], f["severity"]) for f in found], [("secrets", "critica")])
                        self.assertNotIn(S + "v", json.dumps(found, ensure_ascii=False))
                        result, text = diagnose_text(spec(extra={name: line + "\n"}))
                        self.assertEqual(result["situation"], "secret")
                        self.assertTrue(text.endswith(ROTATE_TEXT), text)
                self.assertEqual(findings_of({"src/server/admin.ts": "createClient(u, SERVICE_ROLE)\n"}), [])
                if label == "módulo":  # o fallback acusa mais (qualquer *_KEY=valor)
                    self.assertEqual(findings_of({".env": "NEXT_PUBLIC_SUPABASE_ANON_KEY=" + S + "anon\n"}), [])

    def test_4_rota_que_altera_dados_sem_autenticacao(self) -> None:
        self._critical(("unauth_next", "unauth_put", "unauth_patch", "unauth_delete", "unauth_express",
                        "unauth_router", "unauth_method", "unauth_outbound_bearer"), "unauth_route")
        self._safe({
            "src/app/api/conta/route.ts": "export async function POST(req) {\n  await requireAuth(req)\n  salvar(req)\n}\n",
            "src/app/api/login/route.ts": "export async function POST(req) {\n  entrar(req)\n}\n",
            "src/app/api/webhook/route.ts": "export async function POST(req) {\n  receber(req)\n}\n",
            "src/app/api/lista/route.ts": "export async function GET(req) {\n  listar(req)\n}\n",
            "src/server/auth.js": 'app.post("/itens", requireAuth, (req, res) => {\n  salvar(req.body)\n})\n',
        })

    def test_5_cors_aberto_com_credenciais(self) -> None:
        self._critical(("cors_obj", "cors_flask", "cors_header"), "cors")
        self._safe({
            "src/server/aberto.js": "app.use(cors({ origin: '*' }))\n",
            "src/server/restrito.js": "app.use(cors({ origin: 'https://app.exemplo.com.br', credentials: true }))\n",
            "src/server/so_origem.js": 'res.setHeader("Access-Control-Allow-Origin", "*");\n',
        })



class AchadosDoParecerTest(unittest.TestCase):
    """Casos do parecer do QA que precisavam de guarda própria, nos dois modos."""

    def test_duas_familias_na_mesma_linha_contam_um_segredo(self) -> None:
        line = 'x = "ghp_' + "A" * 36 + '" + "xoxb-1234567890-' + "B" * 24 + '"\n'
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(len(guard.find_secrets(line)), 2)
                found = findings_of({"src/a.py": line})
                self.assertEqual([f["kind"] for f in found], ["secrets"])
                self.assertEqual(sec.severity_counts(found)["critica"], 1)

    def test_sql_com_variavel_a_esquerda_da_literal(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                found = findings_of({"src/q.js": 'db.query(prefixo + "SELECT * FROM t")\n'})
                self.assertEqual([(f["kind"], f["severity"]) for f in found], [("sql", "critica")])

    def test_dado_pessoal_rotulado_conta(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                found = findings_of({"src/p.py": 'rg = "12.345.678-9"\npassaporte: AB123456\n'})
                self.assertEqual([f["evidence"] for f in found], ["src/p.py, linha 1", "src/p.py, linha 2"])
                self.assertTrue(all(f["kind"] == "lgpd" for f in found))
                self.assertNotIn("AB123456", json.dumps(found, ensure_ascii=False))

    def test_dado_pessoal_em_documentacao_conta(self) -> None:
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                found = findings_of({"docs/cliente.md": "Cliente: " + CPF_OK + "\n"})
                self.assertEqual([(f["kind"], f["evidence"]) for f in found], [("lgpd", "docs/cliente.md, linha 1")])

    def test_corte_mostra_primeiro_o_segredo_e_as_criticas(self) -> None:
        files = {f"src/m{i:02d}.py": "y = eval(x)\n" for i in range(45)}
        files.update({f"src/v{i:02d}.js": "el.innerHTML = t\n" for i in range(5)})
        files["src/zz.py"] = 'TOKEN = "ghp_' + "C" * 36 + '"\n'
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                root, signals = make_project(spec(extra=files))
                result = sec.diagnose(root.resolve(), signals)
                kinds = [f["kind"] for f in result["findings"]]
                self.assertEqual(kinds[0], "secrets")
                self.assertEqual(kinds[1:], ["unsafe"] * 39)
                self.assertTrue(all(f["severity"] == "critica" for f in result["findings"]))
                self.assertEqual((result["total"], result["shown"]), (51, 40))


class ResultadoAusenteTest(unittest.TestCase):
    """Sem nada lido no recorte, a fala espera (wait, has_pr=False), sem o GO e sem inventar selo."""

    def test_recorte_vazio_espera_nos_dois_modos(self) -> None:
        for script in (SCRIPT, fallback_script()):
            with self.subTest(script=str(script)):
                root = scratch() / "vazio"
                root.mkdir()
                result = run_security("--json", project=root, script=script)
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertEqual((data["situation"], data["final_action_id"]), ("clean", "wait"))
                self.assertEqual(sec.speech_rule("clean"), sec.Speech(sec.A.WAIT, False, False))
                self.assertTrue(data["text"].endswith(WAIT_TEXT))
                self.assertNotIn(GO_TEXT, data["text"])
                self.assertNotIn("ok", {item["status"] for item in data["items"]})

    def test_arquivos_dos_sinais_ausentes_tambem_espera(self) -> None:
        root, _ = make_project(spec())
        result = run_security("--json", project=root, signals={"files": ["nao/existe.py"]})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["final_action_id"], "wait")


class FalasTest(unittest.TestCase):
    def test_falas_passam_em_cada_guarda(self) -> None:
        falas = FALAS_MD.read_text(encoding="utf-8")
        models = "## " + falas.partition("## ")[2]
        for label, guard in GUARDS:
            with self.subTest(guarda=label), use_guard(guard):
                self.assertEqual(check_skill.falas_violations(models), [])

    def test_cada_fala_e_a_saida_do_script(self) -> None:
        """Os modelos não são texto à parte: cada um é o que o check_security.py imprime."""
        falas = FALAS_MD.read_text(encoding="utf-8")
        found: dict[str, str] = {}
        for match in re.finditer(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", falas, flags=re.MULTILINE | re.DOTALL):
            paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", match.group(2)) if p.strip()]
            found[match.group(1).strip()] = "\n\n".join(paras)
        expected = {}
        for heading, data in FALA_CASES:
            for script in (SCRIPT, fallback_script()):
                out = sec_json(data, script=script)
                expected[f"{heading} ({out['situation']} → {out['final_action_id']})"] = out["text"]
                self.assertTrue(run_spec(data, script=script).stdout.rstrip("\n").endswith(out["text"]))
        self.assertEqual(expected, found)

    def test_uma_fala_por_situacao(self) -> None:
        self.assertEqual({sec_json(d)["situation"] for _, d in FALA_CASES}, set(check_skill.EXPECTED_FINAL))

    def test_go_com_frase_final_reescrita_falha(self) -> None:
        self.assertTrue(_falas_with("X (waiting → review_and_go)", f"{HEAD}\n\nRevise e dê o GO no pedido de mudança, se concordar."))

    def test_segredo_ou_critica_com_o_go_falha(self) -> None:
        self.assertTrue(_falas_with("X (secret → rotate_key)", f"{HEAD} Depois dê o GO.\n\n{ROTATE_TEXT}"))
        self.assertTrue(_falas_with("X (secret → review_and_go)", f"{HEAD}\n\n{GO_TEXT}"))
        self.assertTrue(_falas_with("X (secret → rotate_key)", f"{HEAD}\n\n{GO_TEXT}"))
        self.assertTrue(_falas_with("X (critical → fix)", f"{HEAD}\n\n{GO_TEXT}"))
        self.assertTrue(_falas_with("X (critical → review_and_go)", f"{HEAD}\n\n{GO_TEXT}"))

    def test_go_no_corpo_do_pedido_falha(self) -> None:
        self.assertTrue(_falas_with("X (waiting → review_and_go)", f"{HEAD} Depois dê o GO.\n\n{GO_TEXT}"))

    def test_titulo_com_acao_final_trocada_falha(self) -> None:
        self.assertTrue(_falas_with("X (secret → fix)", f"{HEAD}\n\n{ROTATE_TEXT}"))
        self.assertTrue(_falas_with("X (clean → ask_ok_create_backlog_issue)", f"{HEAD}\n\n{CREATE_TEXT}"))

    def test_frase_final_de_outra_acao_permitida_falha(self) -> None:
        self.assertTrue(_falas_with("X (secret → rotate_key)", f"{HEAD}\n\n{FIX_TEXT}"))
        self.assertTrue(_falas_with("X (clean → wait)", f"{HEAD}\n\n{CREATE_TEXT}"))
        self.assertTrue(_falas_with("X (findings → ask_ok_create_backlog_issue)", f"{HEAD}\n\n{WAIT_TEXT}"))

    def test_sem_selo_sem_ao_vivo_sem_ressalva_ou_sem_contagem_falha(self) -> None:
        for old, new in (("indicação, não um selo", "selo"), ("não verificado ao vivo", "ok"),
                         ("não garante que o projeto esteja livre de vulnerabilidades", "garante tudo"),
                         ("0 críticos, 1 alto, 0 médios, 0 baixos", "1 achado")):
            with self.subTest(old=old):
                self.assertTrue(_falas_with("X (findings → ask_ok_create_backlog_issue)",
                                            f"{HEAD.replace(old, new)}\n\n{CREATE_TEXT}"))

    def test_nota_numerica_chave_real_ou_ok_ao_vivo_falha(self) -> None:
        for bad in ("A nota do recorte é 70 de 100.", "Use a chave real para conferir.", 'O máximo é "ok".'):
            with self.subTest(bad=bad):
                self.assertTrue(_falas_with("X (findings → ask_ok_create_backlog_issue)", f"{HEAD} {bad}\n\n{CREATE_TEXT}"))

    def test_mover_ou_marcar_concluida_falha(self) -> None:
        for bad in ("Mova essa issue para a fazer.", "Feche a issue depois da revisão.", "Deixe a issue concluída."):
            with self.subTest(bad=bad):
                self.assertTrue(_falas_with("X (findings → ask_ok_create_backlog_issue)", f"{HEAD} {bad}\n\n{CREATE_TEXT}"))

    def test_acao_fora_da_lista_ou_sem_declarar_falha(self) -> None:
        self.assertTrue(_falas_with("X (clean → merge)", f"{HEAD}\n\nFaça o merge."))
        self.assertTrue(_falas_with("X", f"{HEAD}\n\n{WAIT_TEXT}"))
        self.assertTrue(_falas_with("X (outra → wait)", f"{HEAD}\n\n{WAIT_TEXT}"))

    def test_tres_paragrafos_ou_frases_demais_falha(self) -> None:
        self.assertTrue(_falas_with("X (clean → wait)", f"{HEAD}\n\nSiga.\n\n{WAIT_TEXT}"))
        self.assertTrue(_falas_with("X (clean → wait)", f"{HEAD} Um. Dois. Três.\n\n{WAIT_TEXT}"))

    def test_fala_com_segredo_falha(self) -> None:
        self.assertTrue(_falas_with("X (secret → rotate_key)", f"{HEAD} {SECRETS['github_token'][1]}.\n\n{ROTATE_TEXT}"))

    def test_falta_uma_fala_falha(self) -> None:
        errors = check_skill.falas_violations(f"## X (clean → wait)\n\n{HEAD}\n\n{WAIT_TEXT}\n")
        self.assertTrue(any("Falta a fala" in e for e in errors))


class DiagnoseTest(unittest.TestCase):
    def test_cada_caminho_sai_com_o_texto_fixo_da_situacao(self) -> None:
        for data, situation, final in ALL_PATHS:
            with self.subTest(situation=situation, data=data):
                out = sec_json(data)
                self.assertEqual((out["situation"], out["final_action_id"]), (situation, final))
                template = sec.GUARD.final_action_text(sec.A(final))
                self.assertEqual(out["final_action"], template)
                self.assertTrue(out["text"].endswith("\n\n" + template))
                self.assertEqual(bool(re.search(r"\bGO\b", out["text"])), situation == "waiting")

    def test_texto_igual_ao_json_e_relatorio_antes(self) -> None:
        for data, situation, _ in ALL_PATHS:
            with self.subTest(situation=situation):
                out = run_spec(data).stdout
                self.assertTrue(out.startswith("Parecer ("))
                self.assertTrue(out.rstrip("\n").endswith(sec_json(data)["text"]))

    def test_segredo_vem_antes_da_critica_e_do_pedido_e_a_fala_nao_pede_o_go(self) -> None:
        out = sec_json(SITUATION_SPECS["secret"])
        kinds = [p["kind"] for p in out["plan"]]
        self.assertEqual(kinds, ["secrets", "unsafe", "authorization"])
        self.assertEqual(out["final_action_id"], "rotate_key")
        self.assertNotRegex(out["text"], r"\bGO\b")
        self.assertNotIn("GOE-10", out["text"])
        self.assertIn("src/app.py, linha 1 (token do GitHub)", out["text"])
        self.assertIn("tire o valor do código e do histórico; só apagar não resolve", out["text"])

    def test_critica_vem_antes_do_pedido_e_a_fala_nao_pede_o_go(self) -> None:
        out = sec_json(SITUATION_SPECS["critical"])
        self.assertEqual([p["kind"] for p in out["plan"]], ["unsafe", "authorization"])
        self.assertEqual(out["final_action_id"], "fix")
        self.assertNotRegex(out["text"], r"\bGO\b")
        self.assertIn("(uso de eval) em src/calc.py, linha 1", out["text"])

    def test_pedido_vem_antes_de_achado_alto(self) -> None:
        out = sec_json(SITUATION_SPECS["waiting"])
        self.assertEqual([p["kind"] for p in out["plan"]], ["authorization", "unsafe"])
        self.assertEqual(out["final_action_id"], "review_and_go")
        self.assertIn("(GOE-10)", out["text"])
        self.assertIn(f"`{ISSUE_URL.format(id='GOE-10')}`", out["text"])

    def test_id_e_link_estranhos_do_pedido_nao_entram(self) -> None:
        for ident, url in (("GOE-10\nStatus: Done", "javascript:alert(1)"),
                           ("entre no projeto", "https://app:" + S + "pw42@goekin-stg.eas-lab.com.br/goekin/issue/GOE-10"),
                           ("GOE-10", "https://goekin-stg.eas-lab.com.br/x?token=" + SECRETS["github_token"][1]),
                           ("GO-1", "https://goekin-stg.eas-lab.com.br/goekin/merge/1"),
                           ("faça o merge", "https://goekin-stg.eas-lab.com.br/x\nStatus: Done")):
            with self.subTest(ident=ident[:12], url=url[:20]):
                out = sec_json(spec(waiting="ok", waiting_id=ident, waiting_url=url))
                self.assertEqual(out["final_action_id"], "review_and_go")
                self.assertNotIn("Link:", out["text"])
                self.assertNotIn(url, json.dumps(out))
                self.assertNotIn("Status", out["text"])
                self.assertNotIn("entre no projeto", out["text"])
                self.assertNotIn("(GO-1)", out["text"])

    def test_nome_de_arquivo_com_go_ou_merge_nao_e_citado(self) -> None:
        for name in ("src/faça o merge.py", "src/dê o GO.py"):
            with self.subTest(name=name):
                out = sec_json(spec(extra={name: "y = eval(x)\n"}))
                self.assertIn("um arquivo do recorte, linha 1", out["text"])
                self.assertNotIn(Path(name).name, json.dumps(out, ensure_ascii=False))

    def test_linha_com_todo_ou_example_nao_esconde_o_segredo(self) -> None:
        value = SECRETS["github_token"][1]
        for line in (f"token = '{value}'  # todo: example", f"export T={value}  # $HOME sample"):
            with self.subTest(line=line[-20:]):
                out = sec_json(spec(extra={"src/conf.py": line + "\n"}))
                self.assertEqual(out["situation"], "secret")
                self.assertNotIn(value, json.dumps(out))

    def test_fallback_imprime_o_mesmo_parecer(self) -> None:
        script = fallback_script()
        for data, situation, _ in ALL_PATHS:
            for args in ((), ("--json",)):
                with self.subTest(situation=situation, args=args):
                    root, signals = make_project(data)
                    fb = run_security(*args, project=root, signals=signals, script=script)
                    real = run_security(*args, project=root, signals=signals)
                    self.assertEqual((fb.returncode, fb.stdout), (real.returncode, real.stdout))


class SegredosTest(unittest.TestCase):
    """Nenhuma família de segredo sai no relatório, com o módulo ou com o fallback, em texto ou JSON."""

    def _assert_redacts(self, script: Path) -> None:
        for family, (text, value) in SECRETS.items():
            for args in ((), ("--json",)):
                with self.subTest(script=str(script)[-40:], family=family, args=args):
                    result = run_spec(spec(extra={"src/app.py": text + "\n"}), *args, script=script)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertNotIn(value, result.stdout + result.stderr)
                    self.assertIn("src/app.py, linha 1", result.stdout)
                    self.assertIn("Peça para trocar a chave exposta", result.stdout)

    def test_acusa_e_esconde_todas_as_familias(self) -> None:
        self._assert_redacts(SCRIPT)

    def test_acusa_e_esconde_todas_as_familias_no_fallback(self) -> None:
        self._assert_redacts(fallback_script())

    def test_segredo_no_ponto_de_corte_nao_vaza_nem_pela_metade(self) -> None:
        for family in ("github_token", "public_env_secret", "aws_access_key"):
            text, value = SECRETS[family]
            for pad in range(sec.MAX_CITED - 40, sec.MAX_CITED):
                for label, guard in GUARDS:
                    with self.subTest(family=family, pad=pad, guarda=label), use_guard(guard):
                        once = sec.cite("x" * pad + " " + text)
                        self.assertNotIn(value[:9], once)
                        self.assertNotRegex(once, r"\[REDACT(?![^\]]*\])")
                        self.assertFalse(guard.has_secret(once, skip_placeholders=False))


class NaoGravaNemChamaGitTest(unittest.TestCase):
    def test_nenhum_caminho_grava_ou_chama_git_nem_gh(self) -> None:
        paths = [(d, sit) for d, sit, _ in ALL_PATHS] + [("ausente", "erro"), ("invalido", "erro")]
        for data, situation in paths:
            with self.subTest(situation=situation):
                tmp = scratch()
                project = tmp / "projeto"
                signals_dir = tmp / "sinais"
                signals_dir.mkdir()
                signals = {}
                if isinstance(data, dict):
                    signals = write_project(project, data)
                else:
                    project.mkdir()
                log = tmp / "stub.log"
                write_stubs(tmp / "bin", log)
                env = os.environ.copy()
                env["PATH"] = f"{tmp / 'bin'}{os.pathsep}{env.get('PATH', '')}"
                sig_path = signals_dir / "s.json"
                sig_path.write_text("{" if data == "invalido" else json.dumps(signals), encoding="utf-8")
                target = tmp / "nao-existe" if data == "ausente" else project
                before, before_sig = snapshot(project), snapshot(signals_dir)
                for args in (["--json"], []):
                    result = subprocess.run([sys.executable, str(SCRIPT), *args, "--project-dir", str(target),
                                             "--signals", str(sig_path)], cwd=str(project), env=env, text=True,
                                            capture_output=True, check=False)
                    self.assertEqual(result.returncode, 1 if situation == "erro" else 0, result.stderr)
                self.assertEqual(snapshot(project), before)
                self.assertEqual(snapshot(signals_dir), before_sig)
                self.assertEqual(log.read_text(encoding="utf-8").strip(), "")

    def test_gravacao_no_caminho_com_segredo_e_pega_na_fonte(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        anchor = '            found.add(kind="secrets", severity="critica", title=f"Valor que parece {hit.label}"'
        self.assertIn(anchor, src)
        for leak in ('open("relatorio.txt", "wt").write(text)', 'Path("x").write_text(text)',
                     'shutil.copy(str(path), "/tmp/x")'):
            with self.subTest(leak=leak):
                bad = src.replace(anchor, f"            {leak}\n{anchor}", 1)
                self.assertTrue(check_skill.source_violations(bad), leak)


class FonteDoScriptTest(unittest.TestCase):
    def test_script_e_loader_so_leem(self) -> None:
        for script in (SCRIPT, LOADER):
            with self.subTest(script=script.name):
                self.assertEqual(check_skill.source_violations(script.read_text(encoding="utf-8")), [])

    def test_ast_pega_gravacao_processo_e_merge(self) -> None:
        for src in (
            "open('x', 'wt').write('1')", "open('x', mode='a')", "open('x', 'r+')",
            "import shutil\nshutil.copy('a', 'b')", "from shutil import copy",
            "import os\nos.popen('git ' + 'status')", "import os\nos.system('ls')", "import subprocess",
            "from pathlib import Path\nPath('x').write_text('1')", "Path('x').open('w')",
            "cmd = 'gh pr merge 7'", "cmd = 'git merge --no-ff'", "eval('1')", "import urllib.request",
        ):
            with self.subTest(src=src):
                self.assertTrue(check_skill.source_violations(src), src)

    def test_script_nao_chama_save_issue_nem_le_ambiente(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        for word in ("save_issue", "os.environ", "getenv", "GOEKIN_API_KEY", "SECRET_PATTERNS"):
            self.assertNotIn(word, src)

    def test_ast_aceita_leitura(self) -> None:
        ok = "from pathlib import Path\nPath('x').read_text()\nopen('x').read()\nopen('x', 'rb')\nopen('x', encoding='utf-8')"
        self.assertEqual(check_skill.source_violations(ok), [])


@unittest.skipIf(os.environ.get("GSS_SR_INNER") == "1", "rodada interna do teste de limpeza")
class LimpezaTest(unittest.TestCase):
    """A suíte inteira não deixa pasta nem arquivo temporário para trás."""

    def test_suite_nao_deixa_temporarios(self) -> None:
        tmp = scratch()
        env = os.environ.copy()
        env.update(TMPDIR=str(tmp), GSS_SR_INNER="1")
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", str(SKILL_DIR / "tests")],
            cwd=str(REPO_ROOT), env=env, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertEqual(sorted(p.name for p in tmp.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
