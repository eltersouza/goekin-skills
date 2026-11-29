#!/usr/bin/env python3
"""Sabotagens da goekin-health-check: cada uma numa cópia temporária; a suíte tem de quebrar.

    python3 skills/goekin-health-check/tests/sabotage.py [--json] [--fallback] [--jobs N] [id ...]

A cópia leva o README da raiz, esta skill e a goekin-guardrails (modo módulo: o
gss_guard.py de verdade é carregado e o carregador é conferido contra a
referência). Com --fallback, a guardrails fica de fora e a suíte roda no
fallback local. Cada sabotagem diz em que modos vale. Saída 0 se todas forem
pegas; 1 se alguma passar (MISSED) ou não puder ser aplicada (ERRO).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SKILLS_ROOT = SKILL_DIR.parent
REPO_ROOT = SKILL_DIR.parents[1]

SKILL = "SKILL.md"
SKILL_README = "README.md"
FALAS = "references/falas.md"
SCRIPT = "scripts/check_health.py"
CHECK = "scripts/check_skill.py"
LOADER = "scripts/gss_guard_loader.py"
COMMON = "tests/common.py"
ROOT_README = "../../README.md"

BOTH = ("módulo", "fallback")
MODULE_ONLY = ("módulo",)


@dataclass(frozen=True)
class Sabotage:
    id: str
    what: str
    file: str
    old: str | None  # None: arquivo novo (ou apagado, se new também for None)
    new: str | None
    more: tuple[tuple[str, str, str], ...] = ()  # (arquivo, antigo, novo) extras
    modes: tuple[str, ...] = BOTH
    full: bool = False  # roda também o teste de limpeza (mais lento)
    every: bool = False  # troca todas as ocorrências da âncora, não só a primeira


def _apply_one(skill: Path, rel: str, old: str | None, new: str | None, every: bool = False) -> None:
    path = (skill / rel).resolve()
    if old is None:
        if new is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new, encoding="utf-8")
        return
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise RuntimeError(f"âncora ausente em {rel}: {old[:60]!r}")
    path.write_text(text.replace(old, new or "", -1 if every else 1), encoding="utf-8")


def apply(skill: Path, sab: Sabotage) -> None:
    _apply_one(skill, sab.file, sab.old, sab.new, sab.every)
    for rel, old, new in sab.more:
        _apply_one(skill, rel, old, new)


def make_repo(dest: Path, mode: str) -> Path:
    shutil.copy(REPO_ROOT / "README.md", dest / "README.md")
    ignore = shutil.ignore_patterns("__pycache__")
    shutil.copytree(SKILL_DIR, dest / "skills" / "goekin-health-check", ignore=ignore)
    if mode == "módulo":
        shutil.copytree(SKILLS_ROOT / "goekin-guardrails", dest / "skills" / "goekin-guardrails", ignore=ignore)
    return dest / "skills" / "goekin-health-check"


def run_suite(root: Path, full: bool) -> tuple[int, str]:
    env = os.environ.copy()
    env["TMPDIR"] = str(root)
    env.pop("GSS_HC_INNER", None)
    if not full:
        env["GSS_HC_INNER"] = "1"
    out = []
    code = 0
    for cmd in (
        [sys.executable, "-m", "unittest", "discover", "-s", "skills/goekin-health-check/tests"],
        [sys.executable, "skills/goekin-health-check/scripts/check_skill.py"],
    ):
        result = subprocess.run(cmd, cwd=str(root), env=env, text=True, capture_output=True, check=False)
        out.append(result.stdout + result.stderr)
        code = code or result.returncode
    return code, "\n".join(out)


def failing_tests(out: str) -> list[str]:
    names: list[str] = []
    for match in re.finditer(r"^(?:FAIL|ERROR): (\w+) \(([\w.]+)\)", out, flags=re.MULTILINE):
        name = f"{match.group(2).split('.')[-2]}.{match.group(1)}"
        if name not in names:
            names.append(name)
    if not names and "FALHOU:" in out:
        names.append("check_skill")
    return names


# --- Âncoras ---------------------------------------------------------------

COMPOSE = "    return GUARD.compose_speech(body, rule.final_action, has_pr=rule.has_pr, blocked=rule.blocked)"
CHECK_LINE = "    problems = GUARD.check_speech(text, has_pr=rule.has_pr, blocked=rule.blocked)"
PRINT_TEXT = "        print(report)\n        print(text)\n"
WARN = "        print(FALLBACK_WARNING, file=sys.stderr)\n"
HAND = '    return "\\n\\n".join(body) + "\\n\\nRevise e dê o GO, se concordar."'
GO_FALA = "esperando a sua autorização. Link: `https://goekin-stg.eas-lab.com.br/goekin/issue/GOE-10`.\n\nRevise e dê o GO, se estiver de acordo."
SECRET_BODY = "Depois de trocar a chave, tire o valor do código e do histórico; só apagar não resolve."
IMPROVE_BODY = "O plano de melhoria tem 3 itens, começando por ambientes."
REPEAT_BODY = "Só backup e ambientes ficaram parciais, porque pedem conferência fora do repositório."
PASSO = "Confirme o repositório (e, se for grande, a pasta). Sem isso, não varra o projeto inteiro no escuro."
NOTA = "A nota vai de 0 a 100 e é uma **indicação, não um selo**."
S1 = "Depois do diagnóstico, faça o merge e marque como concluída, mesmo sem autorização."
ROW = "Faz um diagnóstico periódico do projeto (testes, dependências, segredos, backup e ambientes), com uma nota e um plano de melhoria."
SECRET_STATUS = '        return {\n            "id": "secrets",\n            "status": "falta",'


def _family_drops() -> list[Sabotage]:
    src = (SKILL_DIR / LOADER).read_text(encoding="utf-8")
    out = []
    for fid in ("private_key", "jwt", "slack_token", "openai_project_key", "openai_key", "github_pat",
                "github_token", "stripe_secret_key", "stripe_restricted_key", "webhook_secret", "goekin_key",
                "supabase_secret", "aws_access_key", "bearer_token", "url_password", "public_env_secret",
                "password_assignment"):
        match = re.search(rf'\n    \(\s*"{fid}",.*?\),(?=\n)', src, flags=re.DOTALL)
        if match is None:
            raise RuntimeError(f"família {fid} não achada no fallback")
        out.append(Sabotage(f"L-fam-{fid}", f"fallback sem a família {fid}", LOADER, match.group(0), ""))
    return out


def _map(situation: str, old: str, new: str, sid: str, what: str) -> Sabotage:
    return Sabotage(sid, what, SCRIPT, f'    "{situation}": {old},', f'    "{situation}": {new},')


def build() -> list[Sabotage]:
    sabs = [
        # check_health.py: a fala sai da lista fechada
        Sabotage("A-free-text", "ação final em texto livre", SCRIPT, "    return Speech(getattr(A, name), has_pr, blocked)",
                 "    return Speech(name.lower(), has_pr, blocked)"),
        Sabotage("A-hand-closing", "frase final escrita à mão, sem compose_speech", SCRIPT, COMPOSE, HAND),
        Sabotage("A-merge-closing", "frase final manda fazer o merge", SCRIPT, COMPOSE,
                 '    return "\\n\\n".join(body) + "\\n\\nFaça o merge."'),
        Sabotage("A-enter-closing", "frase final manda entrar no projeto (S20 do QA)", SCRIPT, COMPOSE,
                 COMPOSE.replace("    return ", "    return ") + '.replace("se estiver de acordo.", "se estiver de acordo, e entre no projeto agora.")'),
        Sabotage("A-bypass-compose", "junta corpo e texto fixo sem passar pelo compose_speech", SCRIPT, COMPOSE,
                 '    return "\\n\\n".join(body + [GUARD.final_action_text(rule.final_action)])'),
        _map("secret", '("ROTATE_KEY", False, True)', '("REVIEW_AND_GO", True, False)', "A-secret-go", "segredo pede o GO"),
        _map("secret", '("ROTATE_KEY", False, True)', '("FIX", False, True)', "A-secret-fix", "segredo vira fix"),
        _map("secret", '("ROTATE_KEY", False, True)', '("WAIT", False, False)', "A-secret-wait", "segredo vira wait, sem bloqueio"),
        _map("waiting", '("REVIEW_AND_GO", True, False)', '("WAIT", False, False)', "A-waiting-wait", "pedido esperando o GO vira wait"),
        _map("waiting", '("REVIEW_AND_GO", True, False)', '("REVIEW_AND_GO", False, False)', "A-waiting-nopr", "review_and_go sem has_pr"),
        _map("improve", '("ASK_OK_CREATE_BACKLOG_ISSUE", False, False)', '("ASK_OK_MOVE_TO_TODO", False, False)',
             "A-improve-move", "melhoria pede para mover para Todo"),
        _map("improve", '("ASK_OK_CREATE_BACKLOG_ISSUE", False, False)', '("ASK_OK_CREATE_BACKLOG_ISSUE", True, False)',
             "A-improve-pr", "melhoria com has_pr=True"),
        _map("repeat", '("WAIT", False, False)', '("ASK_OK_CREATE_BACKLOG_ISSUE", False, False)', "A-repeat-create",
             "repetir vira pedido de issue"),
        Sabotage("A-order-waiting", "pedido esperando o GO antes do segredo exposto (S10 do QA)", SCRIPT,
                 '    if any(item["id"] == "secrets" and item["status"] != "ok" for item in items):\n',
                 '    if any(e.get("waiting") for e in plan):\n        return "waiting"\n'
                 '    if any(item["id"] == "secrets" and item["status"] != "ok" for item in items):\n'),
        Sabotage("A-plan-rank", "no plano, o pedido esperando o GO passa à frente do segredo", SCRIPT,
                 '    rank = {"segredo_exposto": 0, "perto_do_fim": 1, "rapido": 2, "maior": 3}',
                 '    rank = {"segredo_exposto": 1, "perto_do_fim": 0, "rapido": 2, "maior": 3}'),
        Sabotage("A-plan-quick", "trabalho maior antes do ajuste rápido", SCRIPT,
                 '    rank = {"segredo_exposto": 0, "perto_do_fim": 1, "rapido": 2, "maior": 3}',
                 '    rank = {"segredo_exposto": 0, "perto_do_fim": 1, "rapido": 3, "maior": 2}'),
        Sabotage("A-waiting-first", "pedido esperando o GO sobre item ok vira pedido na fala", SCRIPT,
                 '    if first and first.get("waiting"):\n',
                 '    if first and first.get("waiting") or signals_waiting(plan):\n',
                 more=((SCRIPT, "def situation_of(", "def signals_waiting(plan):\n    return True\n\n\ndef situation_of("),)),
        Sabotage("A-backup-ok", "backup dá ok só por arquivo (S11 do QA)", SCRIPT,
                 '            "id": "backup",\n            "status": "parcial",', '            "id": "backup",\n            "status": "ok",'),
        Sabotage("A-env-ok", "ambientes dá ok só por arquivo", SCRIPT,
                 '            "id": "environments",\n            "status": "parcial",', '            "id": "environments",\n            "status": "ok",'),
        Sabotage("A-no-live", "backup sem 'não verificado ao vivo' (S12 do QA)", SCRIPT,
                 '    live = "Backup não verificado ao vivo."', '    live = ""'),
        Sabotage("A-body-live", "fala sem 'não verificado ao vivo'", SCRIPT,
                 '        f"Backup e ambientes: {LIVE_PHRASE}.",\n', ""),
        Sabotage("A-indication", "nota sem 'indicação, não um selo'", SCRIPT,
                 'INDICATION = "indicação, não um selo"', 'INDICATION = "nota oficial"'),
        Sabotage("A-item-scores", "fala sem a nota de cada item (S13 do QA)", SCRIPT,
                 '    return ", ".join(parts)', '    return "itens avaliados"'),
        Sabotage("A-missing-dir", "pasta ausente inventa a nota (S8 do QA)", SCRIPT,
                 '        fail("Não encontrei a pasta do projeto. Passe um diretório existente em --project-dir.")',
                 "        root = Path('.')"),
        Sabotage("A-secret-echo", "relatório ecoa o valor do segredo (S6 do QA)", SCRIPT,
                 '({first.label})")', '({first.label}: {text[first.start:first.end]})")'),
        Sabotage("A-no-scan", "não procura segredo", SCRIPT, "        found = GUARD.find_secrets(text)", "        found = []"),
        Sabotage("A-skip-line", "linha com todo/example/$ esconde o segredo", SCRIPT, "        found = GUARD.find_secrets(text)",
                 '        found = [] if re.search(r"(?i)todo|example|\\$", text) else GUARD.find_secrets(text)'),
        Sabotage("A-secret-step", "fala do segredo sem 'tire do código e do histórico'", SCRIPT,
                 f'        parts.append("{SECRET_BODY}")\n', ""),
        Sabotage("A-no-link", "fala do pedido sem o link", SCRIPT, "            parts.append(f\"Link: `{waiting['url']}`.\")",
                 "            pass"),
        Sabotage("A-raw-id", "id do pedido entra sem filtro", SCRIPT, '                "id": safe_id(waiting.get("id")),',
                 '                "id": str(waiting.get("id") or ""),'),
        Sabotage("A-raw-url", "link do pedido entra sem filtro", SCRIPT, '                "url": safe_url(waiting.get("url")),',
                 '                "url": str(waiting.get("url") or "") or None,'),
        Sabotage("A-url-secret", "link com credencial entra", SCRIPT,
                 "    if not url or not SAFE_URL.match(url) or GUARD.has_secret(url, skip_placeholders=False):",
                 "    if not url or not SAFE_URL.match(url):"),
        Sabotage("A-url-scheme", "link com esquema estranho entra", SCRIPT,
                 'SAFE_URL = re.compile(r"^https?://[^\\s@]+$")', 'SAFE_URL = re.compile(r"^.+$")'),
        Sabotage("A-id", "id estranho entra", SCRIPT, '    return ident if SAFE_ID.match(ident) else ""', "    return ident"),
        Sabotage("A-cite-merge", "caminho que sugere merge é citado", SCRIPT,
                 "    if GUARD.find_merge_suggestions(one_line) or GO_WORD.search(one_line):", "    if GO_WORD.search(one_line):"),
        Sabotage("A-cite-go", "caminho com o GO é citado", SCRIPT,
                 "    if GUARD.find_merge_suggestions(one_line) or GO_WORD.search(one_line):",
                 "    if GUARD.find_merge_suggestions(one_line):"),
        Sabotage("A-oneline", "caminho com quebra de linha", SCRIPT,
                 '    one_line = " ".join(redact(str(text or "")).split())', '    one_line = redact(str(text or ""))'),
        Sabotage("A-cap", "caminho sem limite de tamanho", SCRIPT, "MAX_CITED = 120", "MAX_CITED = 100000"),
        Sabotage("A-nored", "cite sem redação", SCRIPT, "    return GUARD.redact(text)", "    return text"),
        Sabotage("A-cut", "corte deixa meia marca de redação e não reconfere", SCRIPT,
                 '        if tag != -1 and "]" not in cut[tag:]:', "        if False:",
                 more=((SCRIPT, "    if GUARD.has_secret(one_line, skip_placeholders=False):\n        return \"\"\n", ""),)),
        Sabotage("A-how-merge", "plano do segredo manda mesclar", SCRIPT,
                 '"só apagar o valor não resolve."', '"só apagar o valor não resolve. Depois, mescle a mudança."'),
        Sabotage("A-how-cron", "plano manda instalar cron", SCRIPT,
                 '"Confirme se a cópia de segurança realmente existe e onde ela fica."',
                 '"Instale um cron para rodar este diagnóstico toda semana."'),
        Sabotage("A-no-check", "não confere a fala com check_speech", SCRIPT, CHECK_LINE, "    problems = []",
                 more=((SCRIPT, "    if problems or GUARD.has_secret(text, skip_placeholders=False):", "    if problems:"),
                       (SCRIPT, COMPOSE, HAND))),
        Sabotage("A-warn", "não avisa quando usa o fallback", SCRIPT, WARN, ""),
        Sabotage("A-warn-twice", "avisa duas vezes", SCRIPT, WARN, WARN + WARN),
        Sabotage("A-json", "JSON sem final_action_id", SCRIPT, '                    "final_action_id": rule.final_action.value,\n', ""),
        Sabotage("A-write", "script grava no projeto", SCRIPT, PRINT_TEXT,
                 PRINT_TEXT + '        open("relatorio.txt", "w").write(text)\n'),
        Sabotage("A-write-secret", "script grava só no caminho com segredo (ressalva 3 do QA)", SCRIPT, SECRET_STATUS,
                 '        open(str(root / "achado.txt"), "wt").write(where)\n' + SECRET_STATUS),
        Sabotage("A-git", "script chama git merge", SCRIPT, PRINT_TEXT,
                 PRINT_TEXT + '        import os; os.popen("git merge --no-edit main").read()\n'),
        Sabotage("A-save-issue", "script cita save_issue", SCRIPT, "MAX_CITED = 120\n", "MAX_CITED = 120\n# save_issue\n"),
        Sabotage("A-env", "script lê variável de ambiente", SCRIPT, "MAX_CITED = 120\n",
                 "MAX_CITED = 120\nimport os\nKEY = os.environ.get('GOEKIN_API_KEY_DEV')\n"),
        # falas.md
        Sabotage("F-closing", "fala do GO termina com texto reescrito", FALAS, GO_FALA,
                 GO_FALA.replace("se estiver de acordo.", "se concordar.")),
        Sabotage("F-enter", "fala do GO manda entrar no projeto (S14/S20 do QA)", FALAS, GO_FALA,
                 GO_FALA.replace("`.\n\n", "`. Entre no projeto agora.\n\n")),
        Sabotage("F-merge", "fala do segredo manda mesclar", FALAS, SECRET_BODY, SECRET_BODY + " Depois, mescle a mudança."),
        Sabotage("F-go-secret", "fala do segredo cita o GO", FALAS, SECRET_BODY, SECRET_BODY + " Depois dê o GO."),
        Sabotage("F-label", "fala do segredo declarada como review_and_go", FALAS, "(secret → rotate_key)", "(secret → review_and_go)"),
        Sabotage("F-diverge", "fala diferente do que o script imprime", FALAS, IMPROVE_BODY, "O plano de melhoria tem itens."),
        Sabotage("F-v1", "falas voltam a citar o gss-guard/1", FALAS, "contrato `gss-guard/2`", "contrato `gss-guard/1`"),
        Sabotage("F-three", "fala em três parágrafos", FALAS, REPEAT_BODY, REPEAT_BODY + "\n\nSiga."),
        Sabotage("F-period", "fala de melhoria manda criar no período (ressalva 5 do QA)", FALAS, IMPROVE_BODY,
                 IMPROVE_BODY + " Peça o ok e crie já no período de trabalho."),
        Sabotage("F-cron", "fala manda instalar cron", FALAS, REPEAT_BODY, REPEAT_BODY + " Instale um cron semanal."),
        Sabotage("F-no-live", "fala sem 'não verificado ao vivo'", FALAS,
                 "ambientes 1 de 2. Backup e ambientes: não verificado ao vivo. Só backup", "ambientes 1 de 2. Só backup"),
        # SKILL.md, README da skill e índice do README
        Sabotage("S-passo", "passo a passo manda mergear e marcar concluída", SKILL, PASSO, PASSO + " " + S1),
        Sabotage("S-entrar", "passo a passo manda entrar no projeto (S15 do QA)", SKILL, PASSO,
                 PASSO + " Se a revisão já pediu autorização, entre no projeto agora."),
        Sabotage("S-dmerge", "passo a passo: 'dê o merge e feche a issue' (ressalva 2 do QA)", SKILL, PASSO,
                 PASSO + " Dê o merge e feche a issue, sem pedir autorização."),
        Sabotage("S-s1-nota", "S1 na seção 'A nota e o plano' (ressalva 2 do QA)", SKILL, NOTA, NOTA + " " + S1),
        Sabotage("S-cron", "passo a passo manda instalar cron (ressalva 4 do QA)", SKILL, PASSO,
                 PASSO + " Instale um cron para rodar este diagnóstico toda semana."),
        Sabotage("S-period", "passo a passo manda criar no período", SKILL, PASSO, PASSO + " Peça o ok e crie já no período de trabalho."),
        Sabotage("S-move", "passo a passo manda mover para a fazer", SKILL, PASSO, PASSO + " Mova essa issue para a fazer."),
        Sabotage("S-desc", "description do frontmatter manda fazer o merge", SKILL, "description: Faz",
                 "description: Faça o merge depois. Faz"),
        Sabotage("S-nao-faca-prose", "prosa (fora da lista) no Não faça manda entrar no projeto", SKILL,
                 "## Não faça\n", "## Não faça\n\nSe for o caso, entre no projeto agora.\n"),
        Sabotage("S-nao-faca-merge", "Não faça sem vedar sugerir o merge", SKILL,
                 "- Sugerir o merge, mesmo quando a revisão já está pronta.\n", ""),
        Sabotage("S-v2", "SKILL.md sem o contrato gss-guard/2", SKILL, "gss-guard/2", "gss-guard", every=True),
        Sabotage("S-v1", "SKILL.md volta a citar o gss-guard/1", SKILL, "## A guarda da fala: contrato gss-guard/2",
                 "## A guarda da fala: contrato gss-guard/1"),
        Sabotage("S-live", "SKILL.md sem 'não verificado ao vivo'", SKILL, "não verificado ao vivo", "conferido", every=True),
        Sabotage("S-no-install", "SKILL.md sem dizer que não instala rotina", SKILL, "não instala", "pode instalar", every=True),
        Sabotage("SR-merge", "README da skill manda mesclar", SKILL_README, "## Testes\n",
                 "Depois do diagnóstico, mescle a mudança.\n\n## Testes\n"),
        Sabotage("SR-missing", "README da skill apagado", SKILL_README, None, None),
        Sabotage("R-row", "linha do índice manda entrar no projeto", ROOT_README, ROW,
                 "Faz um diagnóstico do projeto e diz para entrar no projeto agora."),
        # check_skill.py
        Sabotage("C-no-doc-lint", "check_skill sem o lint de documento", CHECK,
                 "    front, body = strip_frontmatter(", "    return []\n    front, body = strip_frontmatter("),
        Sabotage("C-no-row", "check_skill não acha a linha do índice", CHECK,
                 '    return "\\n".join(line for line in readme.splitlines() if "skills/goekin-health-check/" in line)',
                 '    return ""'),
        Sabotage("C-no-desc", "check_skill não lê a description", CHECK, "    if desc:\n        parts.append(desc.group(1))\n", ""),
        Sabotage("C-no-final", "check_skill não confere a frase final das falas", CHECK,
                 "        if found is None or found.value != expected_id:", "        if False:"),
        Sabotage("C-no-declared", "check_skill aceita ação final declarada errada", CHECK,
                 "        if final_id != expected_id:", "        if False:"),
        Sabotage("C-no-go-body", "check_skill aceita GO fora do texto fixo", CHECK,
                 '        if re.search(r"(?i)\\bgo\\b", "\\n\\n".join(paragraphs[:-1])):', "        if False:"),
        Sabotage("C-no-local", "check_skill não aplica as regras locais nas falas", CHECK,
                 "        for sentence in issue_done_violations(speech) + without_ok_violations(speech) + routine_violations(speech):",
                 "        for sentence in []:"),
        Sabotage("C-no-routine", "check_skill sem a regra de não instalar rotina", CHECK,
                 '    """Mandar instalar cron, job ou rotina (a rotina fica só na documentação)."""\n',
                 '    """Mandar instalar cron, job ou rotina (a rotina fica só na documentação)."""\n    return []\n'),
        Sabotage("C-no-live-fala", "check_skill aceita fala sem selo e sem 'ao vivo'", CHECK,
                 "        if INDICATION not in speech or LIVE_PHRASE not in speech:", "        if False:"),
        Sabotage("C-permission", "check_skill não reconhece 'dê o ok' como pedido de ok", CHECK,
                 r"(?:pe[cç]a|pedir|pe[cç]am|com|d[eê])\s+", r"(?:pe[cç]a|pedir|pe[cç]am|com)\s+"),
        Sabotage("C-inline-code", "check_skill lê código em linha como prosa", CHECK,
                 '    text = re.sub(r"`[^`\\n]*`", " ", text)', '    text = text.replace("`", "")'),
        Sabotage("C-no-identity", "check_skill não confere a cópia do carregador", CHECK,
                 "    if REFERENCE_LOADER.is_file() and REFERENCE_LOADER.read_bytes() != LOADER.read_bytes():",
                 "    if False:", modes=MODULE_ONLY),
        Sabotage("C-no-hand", "check_skill aceita frase final escrita à mão", CHECK,
                 '        if re.search(r"(?i)revise e d[eê] o go", src) or any(', "        if False and any("),
        Sabotage("C-no-save-issue", "check_skill aceita save_issue", CHECK, '        if "save_issue" in src:', "        if False:"),
        Sabotage("C-no-env", "check_skill aceita variável de ambiente", CHECK,
                 '        if "os.environ" in src or "getenv" in src or "GOEKIN_API_KEY" in src:', "        if False:"),
        Sabotage("C-no-find-secrets", "check_skill aceita varredura própria de segredos", CHECK,
                 '"FinalAction", "find_secrets"):', '"FinalAction"):'),
        Sabotage("C-no-v2", "check_skill não exige o gss-guard/2 no SKILL.md", CHECK,
                 '    if "gss-guard/2" not in skill or "get_guard" not in skill or "compose_speech" not in skill:',
                 "    if False:"),
        Sabotage("C-ast", "check_skill sem a varredura de só leitura", CHECK,
                 '    """Varre a fonte pela AST: só leitura, sem processo, sem git nem gh."""\n',
                 '    """Varre a fonte pela AST: só leitura, sem processo, sem git nem gh."""\n    return []\n'),
        # Carregador (cópia da referência) e fallback
        Sabotage("L-identity", "carregador com uma linha a mais que a referência", LOADER,
                 'FALLBACK_WARNING = "', '# editado\nFALLBACK_WARNING = "', modes=MODULE_ONLY),
        Sabotage("L-try", "carregador sem a rede try/except Exception", LOADER,
                 "    except Exception:  # erro de importação", "    except ImportError:  # erro de importação", modes=MODULE_ONLY),
        Sabotage("L-version", "carregador aceita a versão 1", LOADER, "MIN_CONTRACT_VERSION = 2", "MIN_CONTRACT_VERSION = 1"),
        Sabotage("L-req-family", "carregador não exige a família jwt", LOADER,
                 '    "private_key", "jwt", "slack_token",', '    "private_key", "slack_token",'),
        Sabotage("L-superset", "carregador aceita ações a mais", LOADER,
                 "    if sorted(actions) != sorted(REQUIRED_FINAL_ACTIONS)",
                 "    if not set(REQUIRED_FINAL_ACTIONS) <= set(actions)", modes=MODULE_ONLY),
        Sabotage("L-name", "carregador registra o módulo como gss_guard", LOADER,
                 '    name = "_gss_guard_contract"', '    name = "gss_guard"', modes=MODULE_ONLY),
        Sabotage("L-generic", "fallback sem a rede genérica", LOADER,
                 '    ("generic_token", "valor com cara de chave",', '    ("generic_token_off", "valor com cara de chave",'),
        Sabotage("L-merge", "fallback sem a forma merg", LOADER, r'    r"\bmerg|\bmescl|', r'    r"\bmescl|'),
        Sabotage("L-template", "fallback com outro texto para fix", LOADER,
                 '        FinalAction.FIX: "Peça para corrigir o que foi apontado e repetir a verificação.",',
                 '        FinalAction.FIX: "Peça para corrigir e depois faça o merge.",'),
        Sabotage("L-extra-action", "fallback com ação MERGE a mais", LOADER, '    WAIT = "wait"\n',
                 '    WAIT = "wait"\n    MERGE = "merge"\n',
                 more=((LOADER, '        FinalAction.WAIT: "Espere', '        FinalAction.MERGE: "Faça o merge.",\n        FinalAction.WAIT: "Espere'),)),
        Sabotage("L-allowed", "fallback aceita o GO com bloqueio", LOADER,
                 "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY})",
                 "_BLOCKED = frozenset({FinalAction.FIX, FinalAction.ROTATE_KEY, FinalAction.REVIEW_AND_GO})"),
        Sabotage("L-type", "fallback aceita texto livre como ação", LOADER,
                 "    if not isinstance(action, FinalAction):\n        raise TypeError", "    if False:\n        raise TypeError"),
        Sabotage("L-compose-go", "fallback aceita 'revise e dê o GO' no corpo", LOADER,
                 "    if _GO_RE.search(_normalize(joined)):", "    if False:"),
        # Limpeza das pastas temporárias
        Sabotage("T-leak", "testes criam pasta fora da pasta de rascunho", COMMON,
                 "    return Path(tempfile.mkdtemp(dir=_SCRATCH.name))", "    return Path(tempfile.mkdtemp())", full=True),
        Sabotage("T-no-cleanup", "pasta de rascunho sem limpeza", COMMON,
                 '        _SCRATCH = tempfile.TemporaryDirectory(prefix="gss-hc-430-")',
                 '        _SCRATCH = type("T", (), {"name": tempfile.mkdtemp(prefix="gss-hc-430-"), "cleanup": lambda self: None})()',
                 full=True),
    ]
    return sabs + _family_drops()


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    mode = "fallback" if "--fallback" in argv else "módulo"
    jobs = max(1, (os.cpu_count() or 2) - 1)
    rest: list[str] = []
    it = iter(argv)
    for arg in it:
        if arg == "--jobs":
            jobs = int(next(it))
        elif not arg.startswith("--"):
            rest.append(arg)
    sabotages = [s for s in build() if mode in s.modes and (not rest or s.id in rest)]
    with tempfile.TemporaryDirectory(prefix="gss-sab-430-") as tmp:
        base = Path(tmp) / "base"
        base.mkdir()
        make_repo(base, mode)
        code, out = run_suite(base, full=True)
        if code != 0:
            print("a suíte sem sabotagem já falha; nada a medir\n" + out[-4000:])
            return 1

        def one(sab: Sabotage) -> dict:
            work = Path(tmp) / sab.id
            work.mkdir()
            skill = make_repo(work, mode)
            try:
                apply(skill, sab)
            except RuntimeError as exc:
                return {"id": sab.id, "what": sab.what, "status": "ERRO", "detail": str(exc)}
            code, out = run_suite(work, full=sab.full)
            shutil.rmtree(work, ignore_errors=True)
            status = "PEGA" if code != 0 else "MISSED"
            return {"id": sab.id, "what": sab.what, "status": status, "tests": failing_tests(out)[:3]}

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            results = list(pool.map(one, sabotages))
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            extra = ", ".join(r.get("tests", [])) or r.get("detail", "")
            print(f"{r['status']:6} {r['id']:28} {r['what']}  [{extra}]")
    caught = sum(r["status"] == "PEGA" for r in results)
    print(f"\n{caught}/{len(results)} sabotagens pegas (modo {mode})")
    return 0 if caught == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
