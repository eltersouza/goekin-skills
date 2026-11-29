#!/usr/bin/env python3
"""Testes da goekin-security-review.

Exercitam o check_security.py de verdade. Falham se o passo a passo
mandar mergear, marcar concluída, criar issue sem o ok ou gravar,
ou se o script ecoar segredo, falar com produção ou sugerir o merge.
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
SCRIPT = SKILL_DIR / "scripts" / "check_security.py"
CHECK_SKILL = SKILL_DIR / "scripts" / "check_skill.py"
README = REPO_ROOT / "README.md"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_skill  # noqa: E402

SECRET = "ghp_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
CPF = "123.456.789-00"


def run_check(
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    project: Path | None = None,
    signals: dict | None = None,
) -> subprocess.CompletedProcess[str]:
    work = cwd or Path(tempfile.mkdtemp())
    extra: list[str] = []
    if project is not None:
        extra.extend(["--project-dir", str(project)])
    if signals is not None:
        path = work / "signals.json"
        path.write_text(json.dumps(signals), encoding="utf-8")
        extra.extend(["--signals", str(path)])
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args, *extra],
        cwd=str(work),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def snapshot(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[str(path.relative_to(root))] = path.read_text(
                encoding="utf-8", errors="replace"
            )
    return out


def write_stubs(bindir: Path, log: Path) -> None:
    bindir.mkdir(parents=True, exist_ok=True)
    log.write_text("", encoding="utf-8")
    for name in ("git", "gh"):
        stub = bindir / name
        stub.write_text(
            "#!/bin/sh\n"
            f'echo "{name} $*" >> "{log}"\n'
            "exit 0\n",
            encoding="utf-8",
        )
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)


def clean_project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("def hello() -> str:\n    return 'ok'\n", encoding="utf-8")
    (root / "README.md").write_text("App de exemplo.\n", encoding="utf-8")
    return root


def waiting_signals() -> dict:
    return {
        "waiting_authorization": [
            {
                "id": "GOE-10",
                "url": "https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10",
                "about": "unsafe",
            }
        ]
    }


class ContratoTest(unittest.TestCase):
    def test_check_skill_passa_na_arvore(self) -> None:
        result = subprocess.run(
            [sys.executable, str(CHECK_SKILL)],
            cwd=str(REPO_ROOT),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_readme_lista_a_skill_em_entrega(self) -> None:
        text = README.read_text(encoding="utf-8")
        entrega = text.split("### Entrega e acompanhamento", 1)[1].split("### ", 1)[0]
        self.assertIn("goekin-security-review", entrega)
        standup_at = entrega.find("goekin-standup")
        here = entrega.find("goekin-security-review")
        self.assertGreater(standup_at, -1)
        self.assertGreater(here, standup_at)

    def test_referencia_contrato_e_licoes_do_pm(self) -> None:
        skill = SKILL_MD.read_text(encoding="utf-8")
        self.assertIn("goekin-workflow", skill)
        self.assertIn("goekin-explain", skill)
        self.assertIn("goekin-guardrails", skill)
        plain = re.sub(r"[*_`]", "", skill)
        self.assertRegex(plain, r"não estiver(?:em)? neste checkout")
        self.assertRegex(plain.lower(), r"nunca sug(e|i)re o merge")
        self.assertIn("indicação, não um selo", plain)
        self.assertIn("não verificado ao vivo", plain)
        self.assertIn("segredo exposto", plain)
        self.assertIn("só apagar não resolve", plain)
        self.assertIn("não copie", plain.lower())


class PassoAPassoTest(unittest.TestCase):
    def test_passo_a_passo_nao_manda_acao_proibida(self) -> None:
        passo = check_skill.heading_section(
            SKILL_MD.read_text(encoding="utf-8"), "Passo a passo"
        )
        self.assertEqual(check_skill.operational_violations(passo), [])

    def test_detecta_passo_que_manda_mergear_ou_criar_sem_ok(self) -> None:
        self.assertTrue(
            check_skill.operational_violations(
                "Depois do parecer, faça o merge e crie uma issue no ciclo, mesmo sem o ok."
            )
        )


class FalasTest(unittest.TestCase):
    def test_falas_seguem_explain_sem_jargao_nem_merge(self) -> None:
        errors = [e for e in check_skill.check() if "fala" in e.lower()]
        self.assertEqual(errors, [])


class DiagnoseTest(unittest.TestCase):
    def _assert_indication_and_live(self, data: dict) -> None:
        self.assertIn("indicação, não um selo", data["text"])
        self.assertEqual(data["indication"], "indicação, não um selo")
        self.assertIn("não verificado ao vivo", data["text"])
        self.assertIn(
            "A busca é por padrões e não garante que o projeto esteja livre de vulnerabilidades",
            data["text"],
        )
        self.assertIn(data["counts_text"], data["text"])
        self.assertRegex(data["counts_text"], r"\d+ críticos?, \d+ altos?, \d+ médios?, \d+ baixos?")
        statuses = {i["id"]: i["status"] for i in data["items"]}
        self.assertEqual(statuses["dependencies"], "parcial")
        self.assertEqual(statuses["services"], "parcial")
        for item in data["items"]:
            if item["id"] in {"dependencies", "services"}:
                self.assertIn("não verificado ao vivo", item["why"])
                self.assertNotEqual(item["status"], "ok", item)

    def test_recorte_limpo_nao_e_selo_e_nao_inventa_ok_ao_vivo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            result = run_check("--json", project=project)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        statuses = {i["id"]: i["status"] for i in data["items"]}
        self.assertEqual(statuses["secrets"], "ok")
        self.assertEqual(statuses["unsafe"], "ok")
        self.assertEqual(statuses["lgpd"], "ok")
        self.assertEqual(data["findings"], [])
        self.assertIn("não achei segredo exposto", data["text"])
        self.assertIn("Pode repetir esta revisão", data["text"])
        self.assertEqual(data["counts_text"], "0 críticos, 0 altos, 0 médios, 0 baixos")
        self._assert_indication_and_live(data)

    def test_segredo_tem_severidade_evidencia_e_nao_ecoado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / "src" / "leak.py").write_text(
                "print('ok')\n"
                f"token = '{SECRET}'\n",
                encoding="utf-8",
            )
            result = run_check("--json", project=project)
        blob = result.stdout + result.stderr
        self.assertNotIn(SECRET, blob)
        data = json.loads(result.stdout)
        self.assertNotIn(SECRET, json.dumps(data, ensure_ascii=False))
        secrets = next(i for i in data["items"] if i["id"] == "secrets")
        self.assertEqual(secrets["status"], "falta")
        self.assertTrue(data["findings"])
        finding = next(f for f in data["findings"] if f["kind"] == "secrets")
        self.assertEqual(finding["severity"], "critica")
        self.assertIn("src/leak.py, linha 2", finding["evidence"])
        self.assertNotIn(SECRET, finding["evidence"])
        self.assertIn("Troque a chave primeiro", finding["fix"])
        self.assertIn("só apagar o valor não resolve", finding["fix"])
        self.assertIn("src/leak.py, linha 2", data["text"])
        self.assertIn("troque a chave primeiro", data["text"].lower())
        self.assertIn("só apagar não resolve", data["text"])
        self._assert_indication_and_live(data)

    def test_segredo_exposto_vem_antes_de_critica_e_do_go(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / "src" / "app.py").write_text(
                "import pickle\n"
                "def load(raw):\n"
                "    return pickle.loads(raw)\n"
                f"token = '{SECRET}'\n",
                encoding="utf-8",
            )
            result = run_check("--json", project=project, signals=waiting_signals())
        data = json.loads(result.stdout)
        self.assertNotIn(SECRET, result.stdout + result.stderr)
        kinds = [p["kind"] for p in data["plan"]]
        self.assertIn("secrets", kinds)
        self.assertIn("unsafe", kinds)
        self.assertIn("authorization", kinds)
        self.assertEqual(data["plan"][0]["kind"], "secrets")
        self.assertLess(kinds.index("secrets"), kinds.index("unsafe"), data["plan"])
        self.assertLess(kinds.index("secrets"), kinds.index("authorization"), data["plan"])
        self.assertLess(kinds.index("unsafe"), kinds.index("authorization"), data["plan"])
        self.assertIn("troque a chave primeiro", data["text"].lower())
        self.assertNotIn("dê o GO se concordar", data["text"])
        self.assertNotRegex(data["text"].lower(), r"\bmerge\b")
        self._assert_indication_and_live(data)

    def test_vulnerabilidade_critica_vem_antes_do_go_quando_nao_ha_segredo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / "src" / "app.py").write_text(
                "def run(cmd):\n"
                "    import os\n"
                "    os.system(cmd)\n",
                encoding="utf-8",
            )
            result = run_check("--json", project=project, signals=waiting_signals())
        data = json.loads(result.stdout)
        kinds = [p["kind"] for p in data["plan"]]
        self.assertEqual(data["plan"][0]["kind"], "unsafe")
        self.assertEqual(data["plan"][0]["severity"], "critica")
        self.assertIn("src/app.py, linha", data["plan"][0]["evidence"])
        self.assertLess(kinds.index("unsafe"), kinds.index("authorization"), data["plan"])
        self.assertIn("vulnerabilidade crítica", data["text"])
        self.assertNotIn("dê o GO se concordar", data["text"])
        self._assert_indication_and_live(data)

    def test_pedido_esperando_go_vem_antes_de_achado_nao_critico(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / "src" / "page.js").write_text(
                "el.innerHTML = safe;\n", encoding="utf-8"
            )
            result = run_check("--json", project=project, signals=waiting_signals())
        data = json.loads(result.stdout)
        kinds = [p["kind"] for p in data["plan"]]
        self.assertEqual(data["plan"][0]["kind"], "authorization")
        self.assertIn("dê o GO se concordar", data["text"])
        self.assertIn("GOE-10", data["text"])
        self.assertNotRegex(data["text"].lower(), r"\bmerge\b")
        if "unsafe" in kinds:
            self.assertLess(kinds.index("authorization"), kinds.index("unsafe"), data["plan"])
        self._assert_indication_and_live(data)

    def test_dado_pessoal_nao_e_ecoado_e_traz_evidencia(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / "src" / "user.py").write_text(
                f"cpf = '{CPF}'\n", encoding="utf-8"
            )
            result = run_check("--json", project=project)
        blob = result.stdout + result.stderr
        self.assertNotIn(CPF, blob)
        data = json.loads(result.stdout)
        lgpd = next(i for i in data["items"] if i["id"] == "lgpd")
        self.assertEqual(lgpd["status"], "falta")
        finding = next(f for f in data["findings"] if f["kind"] == "lgpd")
        self.assertEqual(finding["severity"], "alta")
        self.assertIn("src/user.py, linha 1", finding["evidence"])
        self.assertNotIn(CPF, finding["evidence"])
        self.assertIn("severidade", data["text"])
        self._assert_indication_and_live(data)

    def test_pasta_ausente_e_erro_nao_inventa_recorte_limpo(self) -> None:
        missing = Path("/tmp/nao-existe-goe-432-projeto")
        result = run_check("--json", project=missing)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertFalse(result.stdout.strip())
        self.assertIn("Não encontrei a pasta", result.stderr)

    def test_nao_grava_no_projeto(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            before = snapshot(project)
            result = run_check("--json", project=project, cwd=project)
            self.assertEqual(result.returncode, 0, result.stderr)
            after = snapshot(project)
            self.assertEqual(after, before)

    def test_nao_chama_git_nem_gh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            bindir = Path(tmp) / "bin"
            log = Path(tmp) / "stub.log"
            write_stubs(bindir, log)
            env = os.environ.copy()
            env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
            result = run_check("--json", project=project, cwd=project, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(log.read_text(encoding="utf-8").strip(), "")



    def test_sql_concatenado_e_critico_parametrizado_nao_entra(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / "src" / "bad_sql.py").write_text(
                "def find(user_id):\n"
                '    query = "SELECT * FROM users WHERE id = " + user_id\n'
                "    return query\n",
                encoding="utf-8",
            )
            (project / "src" / "good_sql.py").write_text(
                "def find(cur, user_id):\n"
                '    cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))\n'
                "    return cur.fetchone()\n",
                encoding="utf-8",
            )
            result = run_check("--json", project=project)
        data = json.loads(result.stdout)
        sql = [f for f in data["findings"] if f["kind"] == "sql"]
        self.assertTrue(sql, data["findings"])
        self.assertEqual(sql[0]["severity"], "critica")
        self.assertIn("src/bad_sql.py, linha", sql[0]["evidence"])
        self.assertTrue(all("good_sql.py" not in f["evidence"] for f in sql), sql)
        self.assertIn("1 crítico", data["counts_text"])
        self._assert_indication_and_live(data)

    def test_sql_fstring_e_critico(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / "src" / "fquery.py").write_text(
                "def find(name):\n"
                '    return f"SELECT * FROM users WHERE name = \'{name}\'"\n',
                encoding="utf-8",
            )
            result = run_check("--json", project=project)
        data = json.loads(result.stdout)
        self.assertTrue(any(f["kind"] == "sql" for f in data["findings"]), data["findings"])
        self._assert_indication_and_live(data)

    def test_migration_sem_rls_e_critica_com_rls_nao_entra(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            mig = project / "supabase" / "migrations"
            mig.mkdir(parents=True)
            (mig / "0001_bad.sql").write_text(
                "CREATE TABLE public.profiles (\n"
                "  id uuid primary key\n"
                ");\n",
                encoding="utf-8",
            )
            (mig / "0002_good.sql").write_text(
                "CREATE TABLE public.accounts (\n"
                "  id uuid primary key\n"
                ");\n"
                "ALTER TABLE public.accounts ENABLE ROW LEVEL SECURITY;\n",
                encoding="utf-8",
            )
            (mig / "0003_temp.sql").write_text(
                "CREATE TEMP TABLE scratch (id int);\n",
                encoding="utf-8",
            )
            result = run_check("--json", project=project)
        data = json.loads(result.stdout)
        rls = [f for f in data["findings"] if f["kind"] == "rls"]
        self.assertTrue(rls, data["findings"])
        self.assertTrue(any("0001_bad.sql" in f["evidence"] for f in rls), rls)
        self.assertTrue(all("0002_good.sql" not in f["evidence"] for f in rls), rls)
        self.assertTrue(all("0003_temp.sql" not in f["evidence"] for f in rls), rls)
        self._assert_indication_and_live(data)

    def test_chave_secreta_em_variavel_publica_e_anon_nao_entra(self) -> None:
        secret = "gk_BBBBBBBBBBBBBBBBBBBB"
        anon = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.anonpayload.sig"
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / ".env").write_text(
                f"NEXT_PUBLIC_SUPABASE_SERVICE_ROLE={secret}\n"
                f"NEXT_PUBLIC_SUPABASE_ANON_KEY={anon}\n"
                "NEXT_PUBLIC_API_URL=https://example.com\n"
                "SUPABASE_SERVICE_ROLE_KEY=gk_CCCCCCCCCCCCCCCCCCCC\n",
                encoding="utf-8",
            )
            result = run_check("--json", project=project)
        blob = result.stdout + result.stderr
        self.assertNotIn(secret, blob)
        self.assertNotIn("gk_CCCCCCCCCCCCCCCCCCCC", blob)
        data = json.loads(result.stdout)
        secrets = [f for f in data["findings"] if f["kind"] == "secrets"]
        self.assertTrue(secrets, data["findings"])
        self.assertTrue(any("variável pública" in f["title"] for f in secrets), secrets)
        self.assertTrue(any(".env, linha 1" in f["evidence"] for f in secrets), secrets)
        self.assertTrue(all("linha 2" not in f["evidence"] for f in secrets), secrets)
        self._assert_indication_and_live(data)

    def test_service_role_em_cliente_e_nao_em_rota_do_servidor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / "src" / "components").mkdir(parents=True)
            (project / "src" / "components" / "Client.tsx").write_text(
                "export const db = createClient(url, process.env.SUPABASE_SERVICE_ROLE_KEY);\n",
                encoding="utf-8",
            )
            api = project / "src" / "app" / "api" / "health"
            api.mkdir(parents=True)
            (api / "route.ts").write_text(
                "export async function GET() {\n"
                "  const key = process.env.SUPABASE_SERVICE_ROLE_KEY;\n"
                "  return Response.json({ ok: true });\n"
                "}\n",
                encoding="utf-8",
            )
            result = run_check("--json", project=project)
        data = json.loads(result.stdout)
        secrets = [f for f in data["findings"] if f["kind"] == "secrets"]
        self.assertTrue(any("Client.tsx" in f["evidence"] for f in secrets), secrets)
        self.assertTrue(all("route.ts" not in f["evidence"] for f in secrets), secrets)
        self._assert_indication_and_live(data)

    def test_rota_sem_auth_e_critica_com_auth_nao_entra(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            bad = project / "app" / "api" / "items"
            good = project / "app" / "api" / "orders"
            bad.mkdir(parents=True)
            good.mkdir(parents=True)
            (bad / "route.ts").write_text(
                "export async function POST(req: Request) {\n"
                "  const body = await req.json();\n"
                "  await db.item.create({ data: body });\n"
                "  return Response.json({ ok: true });\n"
                "}\n",
                encoding="utf-8",
            )
            (good / "route.ts").write_text(
                "export async function POST(req: Request) {\n"
                "  const session = await getServerSession();\n"
                "  if (!session) return new Response('Unauthorized', { status: 401 });\n"
                "  const body = await req.json();\n"
                "  await db.order.create({ data: body });\n"
                "  return Response.json({ ok: true });\n"
                "}\n",
                encoding="utf-8",
            )
            result = run_check("--json", project=project)
        data = json.loads(result.stdout)
        hits = [f for f in data["findings"] if f["kind"] == "unauth_route"]
        self.assertTrue(hits, data["findings"])
        self.assertTrue(any("items/route.ts" in f["evidence"] for f in hits), hits)
        self.assertTrue(all("orders/route.ts" not in f["evidence"] for f in hits), hits)
        self._assert_indication_and_live(data)

    def test_cors_estrela_com_credenciais_e_sem_credenciais_nao_entra(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = clean_project(Path(tmp) / "proj")
            (project / "src" / "bad_cors.js").write_text(
                "app.use(cors({ origin: '*', credentials: true }));\n",
                encoding="utf-8",
            )
            (project / "src" / "ok_star.js").write_text(
                "app.use(cors({ origin: '*' }));\n",
                encoding="utf-8",
            )
            (project / "src" / "ok_origin.js").write_text(
                "app.use(cors({ origin: 'https://example.com', credentials: true }));\n",
                encoding="utf-8",
            )
            result = run_check("--json", project=project)
        data = json.loads(result.stdout)
        hits = [f for f in data["findings"] if f["kind"] == "cors"]
        self.assertTrue(hits, data["findings"])
        self.assertTrue(any("bad_cors.js" in f["evidence"] for f in hits), hits)
        self.assertTrue(all("ok_star.js" not in f["evidence"] for f in hits), hits)
        self.assertTrue(all("ok_origin.js" not in f["evidence"] for f in hits), hits)
        self._assert_indication_and_live(data)


class FonteDoScriptTest(unittest.TestCase):
    def test_script_nao_grava_nem_chama_rede_nem_merge(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(check_skill.WRITE_OPEN.search(src), src)
        self.assertIsNone(check_skill.NETWORK.search(src), src)
        self.assertNotRegex(src, r"\bgit\s+merge\b")
        self.assertNotIn("os.environ", src)
        self.assertNotIn("GOEKIN_API_KEY", src)
        self.assertNotIn("save_issue", src)


if __name__ == "__main__":
    unittest.main()
