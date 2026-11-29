#!/usr/bin/env python3
"""Prepara e confere registros de decisão de arquitetura (ADR).

Só lê. Não grava arquivo, não chama git, gh nem rede, não toca em issue.
Quem cria o arquivo é o agente, num ramo `grok/`, e a mudança entra por
pedido de mudança com revisão e autorização da pessoa.

Uso:
  adr.py draft --project-dir DIR --title T --issue GOE-1 --context ... --decision ... --consequences ...
  adr.py check --project-dir DIR

Saída 0: resultado válido (o `check` pode trazer problemas, em `findings`).
Saída 1: entrada inválida ou incompleta (nada é inventado nem preenchido).
Saída 2: conflito (título duplicado, substituição inválida).
Nunca ecoa o valor de segredo; mostra só o campo, o arquivo e a linha.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
import unicodedata
from pathlib import Path, PurePosixPath
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gss_guard_loader import FALLBACK_WARNING, get_guard  # noqa: E402  (gss-guard/2, com fallback)

SKILLS_ROOT = Path(__file__).resolve().parents[2]
GUARD, IS_FALLBACK = get_guard(SKILLS_ROOT)
A = GUARD.FinalAction

DEFAULT_ADR_DIR = "docs/adr"
DEFAULT_ISSUE_BASE = "https://goekin-stg.eas-lab.com.br/goekin/issue/"

ISSUE_ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9]{1,9}-\d+")
ISSUE_URL_RE = re.compile(r"https?://\S+/issue/[A-Za-z][A-Za-z0-9]{1,9}-\d+")
FILE_RE = re.compile(r"(\d{4})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md")
HEADER_RE = re.compile(r"^#\s+ADR-(\d{4}):\s*(.+?)\s*$")
FIELD_RE = re.compile(r"^-\s+([^:]+):\s*(.*?)\s*$")
SUPERSEDED_RE = re.compile(r"Superseded by ADR-(\d{4})")
ADR_REF_RE = re.compile(r"ADR-(\d{4})")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
# Link limpo: só esquema, host, porta e caminho. Sem usuário, senha, consulta,
# fragmento, ponto e vírgula, por cento ou espaço: nada disso cabe num link de
# pedido de mudança, e é onde moram as credenciais.
SAFE_URL_RE = re.compile(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~/-]*)?", re.IGNORECASE)
SAFE_DIR_RE = re.compile(r"[A-Za-z0-9._/-]+")

STATUSES = ("Proposed", "Accepted", "Deprecated")
STATUS_PT = {
    "Proposed": "proposta",
    "Accepted": "aceita",
    "Deprecated": "aposentada",
}
SECTIONS = ("Contexto", "Decisão", "Alternativas consideradas", "Consequências")
REQUIRED_FIELDS = ("title", "issue", "context", "decision", "alternatives", "consequences")
TEXT_FIELDS = ("context", "decision", "alternatives", "consequences")
FIELD_PT = {
    "title": "o título",
    "issue": "a issue",
    "context": "o contexto",
    "decision": "a decisão",
    "alternatives": "as alternativas",
    "consequences": "as consequências",
}
SECRET_FIELD_PT = {
    "title": "título",
    "context": "contexto",
    "decision": "decisão",
    "alternatives": "alternativas",
    "consequences": "consequências",
}
LINE_FIELD_PT = {
    "title": "título",
    "issue": "issue",
    "status": "status",
    "date": "data",
    "supersedes": "substituição",
    "related": "relacionados",
    "pr_url": "endereço do pedido de mudança",
    "issue_base": "endereço base da issue",
    "adr_dir": "pasta dos registros",
    "context": "contexto",
    "decision": "decisão",
    "alternatives": "alternativas",
    "consequences": "consequências",
}

# --- Alternativas ------------------------------------------------------------
# "Nenhuma alternativa" (e as formas de dizer isso) só vale com um motivo de
# verdade na mesma frase. Marcadores vazios ("N/A", "—", "TBD") nunca valem.
NO_ALTERNATIVE_RE = re.compile(
    r"\b(?:nenhum|nenhuma|nenhuns|nenhumas|none|sem\s+(?:alternativas?|op[cç](?:[aã]o|[oõ]es)|outras?)"
    r"|n[aã]o\s+(?:h[aá]|houve|existem?|existiu|tem|temos|teve|tivemos)\b)",
    re.IGNORECASE,
)
REASON_RE = re.compile(
    r"(?i)\b(?:porque|pois|j[aá]\s+que|uma\s+vez\s+que|dado\s+que|visto\s+que|por\s+causa\s+d[eoa]s?"
    r"|devido\s+[aào]s?|since|because)\b"
)
EMPTY_WORDS = frozenset(
    "n a na nd n/a nao se aplica nada none tbd todo definir x idem null nil vazio vazia nenhum nenhuma "
    "nenhuns nenhumas sem alternativa alternativas ha houve existe existem outra outras opcao opcoes "
    "viavel viaveis ainda por ver acima abaixo mesmo mesma s".split()
)
STOP_WORDS = frozenset(
    "o a os as um uma uns umas de do da dos das e que com no na nos nas em por para pra se ja nao sim "
    "isso assim tal mais menos muito pouco ele ela eles elas".split()
)
SENTENCE_END_RE = re.compile(r"[.!?;\n]+")
MIN_REASON_WORDS = 2

# --- Sanitização -------------------------------------------------------------
# Quebras de linha que o Python (splitlines) e alguns leitores aceitam.
LINE_BREAKS = "\r\n\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"
BIDI = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
ZERO_WIDTH_RE = re.compile(r"[\u00ad\u200b-\u200f\u2060\ufeff]")


class FieldError(ValueError):
    """Um campo veio com caractere de controle, quebra de linha ou tipo errado."""

    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


def _is_control(ch: str) -> bool:
    return unicodedata.category(ch) in ("Cc", "Zl", "Zp") or ch in BIDI


def clean_line(value: Any, field: str) -> str:
    """Campo de uma linha: recusa qualquer controle ou quebra (inclusive tab)."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise FieldError(field)
    if any(_is_control(ch) for ch in value):
        raise FieldError(field)
    return value.strip()


def clean_block(value: Any, field: str) -> str:
    """Texto livre: quebras viram \\n, controles saem e nenhuma linha vira título."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise FieldError(field)
    text = value.replace("\r\n", "\n")
    text = "".join("\n" if ch in LINE_BREAKS else ch for ch in text)
    text = "".join(ch for ch in text if ch in "\n\t" or not _is_control(ch))
    lines = []
    for line in text.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("#"):
            line = line[: len(line) - len(stripped)] + "\\" + stripped
        lines.append(line.rstrip())
    return "\n".join(lines).strip()


def safe_url(url: str) -> bool:
    """Link limpo de http(s), sem credencial e sem nada que pareça segredo."""
    return bool(url) and bool(SAFE_URL_RE.fullmatch(url)) and not GUARD.has_secret(url, skip_placeholders=False)


def safe_dir(raw: str) -> bool:
    if not raw or not SAFE_DIR_RE.fullmatch(raw) or raw.startswith(("/", "~")):
        return False
    parts = PurePosixPath(raw).parts
    return bool(parts) and ".." not in parts


def display(text: Any) -> str:
    """Texto do projeto (nome de arquivo) pronto para sair: uma linha, sem segredo."""
    one_line = "".join("?" if _is_control(ch) else ch for ch in str(text or ""))
    return GUARD.redact(one_line)


def file_name(name: str) -> str:
    """Nome de um registro, para sair e para editar.

    Um nome no padrão NNNN-titulo.md (só minúsculas, dígitos e hífens) sai como
    está, se a guarda não achar nele uma família de segredo conhecida: a rede
    genérica do fallback ("valor com cara de chave") não vale aqui, senão o
    caminho de um título longo viraria [REDACTED] e a edição da linha de status
    apontaria para um arquivo que não existe. Qualquer outro nome passa por display().
    """
    if FILE_RE.fullmatch(name) and not [
        h for h in GUARD.find_secrets(name, skip_placeholders=False) if h.family != "generic_token"
    ]:
        return name
    return display(name)


def emit(payload: dict[str, Any], as_json: bool, code: int) -> int:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(payload["text"])
        for title, body in payload.get("sections", ()):
            print(f"\n--- {title}\n{body}")
    return code


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " e " + names[-1]


def slugify(title: str) -> str:
    folded = unicodedata.normalize("NFKD", title)
    ascii_text = folded.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if len(slug) > 60:
        slug = slug[:60].rsplit("-", 1)[0] or slug[:60]
    return slug.strip("-")


def _words(text: str) -> list[str]:
    folded = unicodedata.normalize("NFKD", ZERO_WIDTH_RE.sub("", text))
    ascii_text = folded.encode("ascii", "ignore").decode("ascii").lower()
    return re.findall(r"[a-z0-9]+", ascii_text)


def _real_reason(sentence: str) -> bool:
    match = REASON_RE.search(sentence)
    if not match:
        return False
    tail = [w for w in _words(sentence[match.end():]) if len(w) >= 3 and w not in STOP_WORDS | EMPTY_WORDS]
    return len(tail) >= MIN_REASON_WORDS


def alternatives_problem(text: str) -> str | None:
    """None se as alternativas estão boas; senão "vazia" ou "sem_motivo".

    Alternativas são obrigatórias. Marcador vazio ("N/A", "—", "TBD", "a
    definir") conta como vazia. "Nenhuma alternativa" (ou "não há", "sem
    alternativas", "nenhuma.") só vale com um motivo de verdade na mesma frase:
    um conector ("porque", "pois", "já que"...) seguido de pelo menos duas
    palavras com conteúdo.
    """
    body = ZERO_WIDTH_RE.sub("", text or "")
    words = _words(body)
    if not words:
        return "vazia"
    for sentence in SENTENCE_END_RE.split(body):
        if NO_ALTERNATIVE_RE.search(sentence) and not _real_reason(sentence):
            return "sem_motivo"
    if all(w in EMPTY_WORDS for w in words):
        return "vazia"
    return None


def secret_fields(fields: dict[str, str]) -> list[str]:
    return [k for k in ("title", *TEXT_FIELDS) if fields.get(k) and GUARD.has_secret(fields[k])]


def secret_lines(text: str) -> list[int]:
    return sorted({hit.line for hit in GUARD.find_secrets(text)})


def control_lines(text: str) -> list[int]:
    """Linhas com controle ou quebra fora do padrão (o \\r de fim de linha é aceito)."""
    out = []
    for number, line in enumerate(text.split("\n"), start=1):
        body = line[:-1] if line.endswith("\r") else line
        if any(_is_control(ch) and ch != "\t" for ch in body):
            out.append(number)
    return out


# --- Fala --------------------------------------------------------------------
# Situação -> (ação final da lista fechada, has_pr, blocked). O nome do membro é
# resolvido na hora em GUARD.FinalAction, para valer no módulo e no fallback.
FINAL_ACTIONS = {
    "draft": ("WAIT", False, False),
    "draft_pr": ("REVIEW_AND_GO", True, False),
    "input": ("FIX", False, True),
    "conflict": ("FIX", False, True),
    "secret": ("ROTATE_KEY", False, True),
    "check_empty": ("WAIT", False, False),
    "check_ok": ("WAIT", False, False),
    "check_problems": ("FIX", False, True),
    "check_secret": ("ROTATE_KEY", False, True),
}


class GuardRefused(RuntimeError):
    pass


def speak(body: list[str], situation: str) -> tuple[str, Any]:
    """Corpo (redigido) + o texto fixo da ação final, conferido pela guarda."""
    name, has_pr, blocked = FINAL_ACTIONS[situation]
    action = getattr(A, name)
    try:
        text = GUARD.compose_speech(body, action, has_pr=has_pr, blocked=blocked)
    except (TypeError, ValueError) as exc:
        raise GuardRefused(getattr(exc, "code", type(exc).__name__)) from exc
    problems = GUARD.check_speech(text, has_pr=has_pr, blocked=blocked)
    if problems or GUARD.has_secret(text, skip_placeholders=False):
        raise GuardRefused(", ".join(sorted({p.code for p in problems})) or "segredo")
    return text, action


def finish(payload: dict[str, Any], body: list[str], situation: str, as_json: bool, code: int) -> int:
    try:
        text, action = speak(body, situation)
    except GuardRefused as exc:
        print(f"A fala quebrou a guarda ({exc}) e não foi impressa.", file=sys.stderr)
        return 1
    payload["text"] = text
    payload["situation"] = situation
    payload["final_action_id"] = action.value
    payload["final_action"] = GUARD.final_action_text(action)
    return emit(payload, as_json, code)


def fail(error: str, body: list[str], as_json: bool, code: int = 1, situation: str = "input", **extra: Any) -> int:
    payload: dict[str, Any] = {"ok": False, "error": error, **extra}
    return finish(payload, body, situation, as_json, code)


def parse_adr(path: Path) -> dict[str, Any]:
    """Lê um ADR e devolve metadados; nunca guarda o valor de um segredo.

    As linhas são separadas só por \\n (o \\r de fim de linha sai): uma quebra
    estranha (\\u2028, \\x85, \\x0b...) fica dentro da linha e não forja campo.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    info: dict[str, Any] = {
        "file": path.name,
        "text": text,
        "number": None,
        "title": None,
        "fields": {},
        "sections": [],
        "section_bodies": {},
        "file_number": None,
        "file_slug": None,
    }
    match = FILE_RE.fullmatch(path.name)
    if match:
        info["file_number"] = match.group(1)
        info["file_slug"] = match.group(2)
    for raw in text.split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        header = HEADER_RE.match(line)
        if header and info["number"] is None:
            info["number"] = header.group(1)
            info["title"] = header.group(2)
            continue
        field = FIELD_RE.match(line)
        if field and field.group(1) not in info["fields"] and not info["sections"]:
            info["fields"][field.group(1)] = field.group(2)
            continue
        if line.startswith("## "):
            info["sections"].append(line[3:].strip())
            info["section_bodies"][line[3:].strip()] = []
            continue
        if info["sections"]:
            info["section_bodies"][info["sections"][-1]].append(line)
    return info


def load_adrs(adr_path: Path) -> list[dict[str, Any]]:
    if not adr_path.is_dir():
        return []
    items = []
    for path in sorted(adr_path.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        items.append(parse_adr(path))
    return items


def adr_number(info: dict[str, Any]) -> int | None:
    value = info["file_number"] or info["number"]
    return int(value) if value else None


def render_adr(
    number: str,
    title: str,
    status: str,
    date: str,
    issue_url: str,
    supersedes: str | None,
    related: list[str],
    context: str,
    decision: str,
    alternatives: str,
    consequences: str,
) -> str:
    lines = [
        f"# ADR-{number}: {title}",
        "",
        f"- Status: {status}",
        f"- Data: {date}",
        f"- Issue: {issue_url}",
    ]
    if supersedes:
        lines.append(f"- Substitui: ADR-{supersedes}")
    if related:
        lines.append("- Relacionados: " + ", ".join(f"ADR-{n}" for n in related))
    lines += [
        "",
        "## Contexto",
        "",
        context,
        "",
        "## Decisão",
        "",
        decision,
        "",
        "## Alternativas consideradas",
        "",
        alternatives,
        "",
        "## Consequências",
        "",
        consequences,
        "",
    ]
    return "\n".join(lines)


ONE_LINE_ARGS = ("title", "issue", "status", "date", "supersedes", "related", "pr_url", "issue_base", "adr_dir")


def collect_fields(args: argparse.Namespace) -> dict[str, str]:
    """Lê o JSON (se houver) e a linha de comando, que vence. Todo campo é sanitizado.

    Levanta FieldError (campo com controle, quebra ou tipo errado) ou
    OSError/ValueError (arquivo ilegível).
    """
    data: dict[str, Any] = {}
    if args.input:
        raw = Path(args.input).read_text(encoding="utf-8")
        loaded = json.loads(raw)
        if not isinstance(loaded, dict):
            raise ValueError("O arquivo de entrada precisa ser um objeto JSON.")
        data.update({k: v for k, v in loaded.items() if k in REQUIRED_FIELDS})
    for key in REQUIRED_FIELDS:
        value = getattr(args, key)
        if value is not None:
            data[key] = value
    out: dict[str, str] = {}
    for key in REQUIRED_FIELDS:
        value = data.get(key)
        if key in TEXT_FIELDS:
            out[key] = clean_block(value, key)
        else:
            out[key] = clean_line(value, key)
    return out


def normalize_numbers(raw: str | None) -> list[str]:
    if not raw:
        return []
    out = []
    for part in re.split(r"[,\s]+", raw.strip()):
        if not part:
            continue
        digits = re.sub(r"(?i)^adr-", "", part)
        if not re.fullmatch(r"[0-9]{1,4}", digits):
            raise ValueError(part)
        out.append(f"{int(digits):04d}")
    return out


def escape_md(text: str) -> str:
    """Título dentro do link do índice: colchetes e barra invertida escapados."""
    return re.sub(r"([\\\[\]])", r"\\\1", text)


def draft(args: argparse.Namespace) -> int:
    as_json = args.as_json
    try:
        line_args = {key: clean_line(getattr(args, key, None), key) for key in ONE_LINE_ARGS}
        fields = collect_fields(args)
    except FieldError as exc:
        return fail(
            "campo_invalido",
            [
                f"O campo {LINE_FIELD_PT.get(exc.field, 'informado')} veio com quebra de linha, caractere de controle ou formato que não é texto.",
                "Não mostro o valor e não preparo o registro, porque isso poderia mudar o modelo.",
                "Peça a ela o campo numa linha só.",
            ],
            as_json,
            field=exc.field,
        )
    except (OSError, ValueError):
        return fail(
            "entrada_invalida",
            [
                "Não consegui ler o arquivo com os dados do registro.",
                "Nada foi preenchido nem criado.",
                "Peça a ela um arquivo JSON válido.",
            ],
            as_json,
        )

    project = Path(args.project_dir)
    if not project.is_dir():
        return fail(
            "projeto_ausente",
            ["Não encontrei a pasta do projeto.", "Sem ela não sei onde ficam os registros.", "Peça a ela o caminho certo."],
            as_json,
        )
    adr_dir = line_args["adr_dir"].rstrip("/") or DEFAULT_ADR_DIR
    if not safe_dir(adr_dir):
        return fail(
            "campo_invalido",
            [
                "A pasta dos registros precisa ficar dentro do projeto, com um caminho simples.",
                "Não mostro o valor e não preparo o registro.",
                "Peça a ela a pasta certa, como docs/adr.",
            ],
            as_json,
            field="adr_dir",
        )

    missing = [k for k in REQUIRED_FIELDS if not fields.get(k)]
    if missing:
        names = [FIELD_PT[k] for k in missing]
        return fail(
            "faltam_campos",
            [
                f"Faltam {listed(names)} do registro de decisão.",
                "Não vou inventar esse texto, porque a decisão é da pessoa.",
                "Peça a ela que conte o que falta.",
            ],
            as_json,
            missing=missing,
        )

    problem = alternatives_problem(fields["alternatives"])
    if problem == "vazia":
        return fail(
            "alternativas_vazias",
            [
                "As alternativas vieram vazias ou só com um marcador, como N/A ou um traço.",
                "O registro precisa mostrar o que foi descartado e por quê.",
                "Peça a ela as alternativas ou, se não houve nenhuma, o motivo.",
            ],
            as_json,
        )
    if problem == "sem_motivo":
        return fail(
            "alternativa_sem_motivo",
            [
                "Faltou o motivo de não haver alternativa.",
                "Um registro sem alternativas precisa dizer, na mesma frase, por que nenhuma serviu.",
                "Peça a ela que complete, por exemplo: nenhuma alternativa viável, porque o prazo não permite.",
            ],
            as_json,
        )

    secret = secret_fields(fields)
    if secret:
        names = [SECRET_FIELD_PT[k] for k in secret]
        where = "no campo" if len(names) == 1 else "nos campos"
        return fail(
            "segredo_no_texto",
            [
                f"Parece haver uma chave ou senha {where} {listed(names)}.",
                "Não mostro o valor e não preparo o registro.",
                "Depois de trocar a chave, peça a ela que tire o segredo do texto.",
            ],
            as_json,
            situation="secret",
            fields=secret,
        )

    issue_base = line_args["issue_base"] or DEFAULT_ISSUE_BASE
    issue_raw = fields["issue"]
    issue_id = issue_raw.upper() if ISSUE_ID_RE.fullmatch(issue_raw) else None
    if issue_id and safe_url(issue_base):
        issue_url = issue_base.rstrip("/") + "/" + issue_id
    elif not issue_id and ISSUE_URL_RE.fullmatch(issue_raw) and safe_url(issue_raw):
        issue_url = issue_raw
        issue_id = issue_raw.rsplit("/", 1)[-1].upper()
    else:
        return fail(
            "issue_invalida",
            [
                "A issue informada não é um identificador do GoEkin, como GOE-123, nem um link limpo dela.",
                "Sem ela o registro não fica ligado a nada, e um link com usuário, senha ou token não entra no texto.",
                "Peça a ela o número da issue.",
            ],
            as_json,
        )

    pr_url = line_args["pr_url"]
    if pr_url and not safe_url(pr_url):
        return fail(
            "pr_url_invalido",
            [
                "O endereço do pedido de mudança não é um link limpo: traz usuário, senha, token ou parâmetros.",
                "Não mostro o endereço e não o uso no registro.",
                "Se havia senha ou token nele, troque primeiro e peça a ela o link sem nada disso.",
            ],
            as_json,
        )

    status = line_args["status"] or "Proposed"
    if status not in STATUSES:
        return fail(
            "status_invalido",
            [
                "O status pedido não existe no modelo.",
                "Um registro novo nasce como proposto ou, se a pessoa já decidiu, como aceito.",
                "Peça a ela que diga qual dos dois vale.",
            ],
            as_json,
        )
    if status == "Accepted" and not args.person_ok:
        return fail(
            "aceite_sem_ok",
            [
                "Um registro só nasce aceito se a pessoa disse que a decisão está tomada.",
                "Isso não ficou claro, então ele continua como proposto.",
                "Peça a ela o ok para aceitar, ou rode de novo sem pedir o status aceito.",
            ],
            as_json,
        )

    adr_path = project / adr_dir
    existing = load_adrs(adr_path)
    by_number = {adr_number(a): a for a in existing if adr_number(a) is not None}

    try:
        supersedes_list = normalize_numbers(line_args["supersedes"])
        related = normalize_numbers(line_args["related"])
    except ValueError:
        return fail(
            "numero_invalido",
            ["Um número de registro informado não é válido.", "Use o formato ADR-0003 ou 3.", "Peça a ela o número certo."],
            as_json,
        )
    if len(supersedes_list) > 1:
        return fail(
            "mais_de_uma_substituicao",
            [
                "Um registro substitui um único registro anterior.",
                "Para mais de um, cada decisão nova precisa do seu.",
                "Peça a ela que escolha qual registro este substitui.",
            ],
            as_json,
            2,
            situation="conflict",
        )
    supersedes = supersedes_list[0] if supersedes_list else None

    old: dict[str, Any] | None = None
    if supersedes:
        old = by_number.get(int(supersedes))
        if old is None:
            return fail(
                "substituicao_inexistente",
                [
                    f"Não existe o ADR-{supersedes} para ser substituído.",
                    "Sem ele a ligação ficaria solta.",
                    "Peça a ela o número do registro que esta decisão troca.",
                ],
                as_json,
                2,
                situation="conflict",
            )
        old_status = old["fields"].get("Status", "")
        if old_status == "Proposed":
            return fail(
                "substituicao_de_proposta",
                [
                    f"O ADR-{supersedes} ainda é uma proposta, então ainda dá para editá-lo.",
                    "Substituir só vale para uma decisão já aceita.",
                    "Peça a ela que escolha entre ajustar a proposta e esperar o aceite.",
                ],
                as_json,
                2,
                situation="conflict",
            )
        if old_status.startswith("Superseded"):
            return fail(
                "substituicao_repetida",
                [
                    f"O ADR-{supersedes} já foi substituído por outro registro.",
                    "Substituir de novo deixaria duas decisões no lugar de uma.",
                    "Peça a ela que escolha o registro que está valendo hoje.",
                ],
                as_json,
                2,
                situation="conflict",
            )
    for number in related:
        if int(number) not in by_number:
            return fail(
                "relacionado_inexistente",
                [
                    f"O ADR-{number} citado como relacionado não existe.",
                    "Sem ele a ligação ficaria solta.",
                    "Peça a ela o número certo.",
                ],
                as_json,
                2,
                situation="conflict",
            )

    title = GUARD.redact(fields["title"])
    slug = slugify(title)
    if not slug:
        return fail(
            "titulo_invalido",
            ["O título não tem letras nem números para formar o nome do arquivo.", "Peça a ela um título curto."],
            as_json,
        )
    for other in existing:
        other_slug = other["file_slug"] or slugify(other["title"] or "")
        other_number = adr_number(other)
        if other_number is not None and other_slug == slug and f"{other_number:04d}" != supersedes:
            return fail(
                "duplicado",
                [
                    f"Já existe o ADR-{other_number:04d}, com o mesmo título.",
                    "Um registro não se duplica nem se reescreve depois de aceito: quem muda de ideia escreve outro que o substitua.",
                    f"Peça a ela que diga se esta é uma decisão nova que substitui o ADR-{other_number:04d}.",
                ],
                as_json,
                2,
                situation="conflict",
                duplicate_of=f"ADR-{other_number:04d}",
            )

    date = line_args["date"] or datetime.date.today().isoformat()
    if not DATE_RE.fullmatch(date):
        return fail(
            "data_invalida",
            ["A data informada não está no formato AAAA-MM-DD.", "Peça a ela a data certa."],
            as_json,
        )

    texts = {k: GUARD.redact(fields[k]) for k in TEXT_FIELDS}
    next_number = (max(by_number) if by_number else 0) + 1
    number = f"{next_number:04d}"
    rel_path = f"{adr_dir}/{number}-{slug}.md"
    branch = f"grok/{issue_id.lower()}-adr-{number}-{slug}"
    if len(branch) > 80:
        branch = branch[:80].rstrip("-")
    content = render_adr(
        number, title, status, date, issue_url, supersedes, related,
        texts["context"], texts["decision"], texts["alternatives"], texts["consequences"],
    )
    index_line = f"- [ADR-{number}: {escape_md(title)}]({number}-{slug}.md): {status}"
    pr_line = pr_url if pr_url else "ainda não aberto"
    issue_comment = (
        f"Registrei a decisão ADR-{number}: {title} (status: {status}).\n\n"
        f"- Arquivo: `{rel_path}`\n"
        f"- Pedido de mudança: {pr_line}\n\n"
        "A decisão só passa a valer depois que a pessoa revisar o pedido de mudança e der o GO."
    )
    status_edits = []
    if old is not None:
        old_rel = f"{adr_dir}/{file_name(old['file'])}"
        status_edits.append(
            {
                "path": old_rel,
                "from": f"- Status: {display(old['fields'].get('Status', ''))}",
                "to": f"- Status: Superseded by ADR-{number}",
            }
        )
    warnings = []
    if (adr_path / "README.md").is_file():
        warnings.append(f"Acrescente a linha do índice em {adr_dir}/README.md.")
    elif not adr_path.is_dir():
        warnings.append(f"A pasta {adr_dir} ainda não existe: ela nasce junto com o arquivo.")

    state = (
        "já como aceita, porque a pessoa disse que a decisão está tomada"
        if status == "Accepted"
        else f"como {STATUS_PT[status]}; aceitar a decisão é com a pessoa"
    )
    body = [
        f"Preparei o registro de decisão ADR-{number}, ligado à issue {issue_id}, {state}.",
        f"O arquivo fica em {adr_dir}, com o número {number}, e sai de um ramo separado num pedido de mudança, nunca direto na principal.",
    ]
    if old is not None:
        body.append(f"Ele substitui o ADR-{supersedes}, e só a linha de status do antigo muda.")
    if pr_url:
        body.append("O pedido de mudança já está aberto, e o comentário da issue leva o link.")
        situation = "draft_pr"
    else:
        body.append("Mostre o texto à pessoa e só crie o arquivo e abra o pedido de mudança com o ok dela.")
        situation = "draft"
    payload: dict[str, Any] = {
        "ok": True,
        "id": f"ADR-{number}",
        "number": number,
        "title": title,
        "slug": slug,
        "path": rel_path,
        "branch": branch,
        "status": status,
        "date": date,
        "issue": {"id": issue_id, "url": issue_url},
        "pr_url": pr_url or None,
        "supersedes": f"ADR-{supersedes}" if supersedes else None,
        "related": [f"ADR-{n}" for n in related],
        "content": content,
        "index_line": index_line,
        "issue_comment": issue_comment,
        "status_edits": status_edits,
        "warnings": warnings,
    }
    if not as_json:
        payload["sections"] = [
            ("RAMO", branch),
            (f"ARQUIVO {rel_path}", content),
            ("COMENTÁRIO PARA A ISSUE (sem assinatura)", issue_comment),
            ("LINHA DO ÍNDICE", index_line),
        ]
    return finish(payload, body, situation, as_json, 0)


def make_finding(kind: str, file: str, message: str, line: int | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {"kind": kind, "file": file_name(file), "message": message}
    if line is not None:
        item["line"] = line
    return item


def check(args: argparse.Namespace) -> int:
    as_json = args.as_json
    try:
        raw_dir = clean_line(args.adr_dir, "adr_dir")
    except FieldError:
        raw_dir = None
    adr_dir = (raw_dir or "").rstrip("/") or DEFAULT_ADR_DIR
    if raw_dir is None or not safe_dir(adr_dir):
        return fail(
            "campo_invalido",
            [
                "A pasta dos registros precisa ficar dentro do projeto, com um caminho simples.",
                "Não mostro o valor e não confiro nada fora do projeto.",
                "Peça a ela a pasta certa, como docs/adr.",
            ],
            as_json,
            field="adr_dir",
        )
    project = Path(args.project_dir)
    if not project.is_dir():
        return fail(
            "projeto_ausente",
            ["Não encontrei a pasta do projeto.", "Sem ela não há o que conferir.", "Peça a ela o caminho certo."],
            as_json,
        )
    adr_path = project / adr_dir
    adrs = load_adrs(adr_path)
    findings: list[dict[str, Any]] = []
    by_number: dict[int, list[dict[str, Any]]] = {}
    for adr in adrs:
        number = adr_number(adr)
        if number is not None:
            by_number.setdefault(number, []).append(adr)

    seen_titles: dict[str, str] = {}
    for adr in adrs:
        name = adr["file"]
        for line in secret_lines(adr["text"]):
            findings.append(
                make_finding("segredo", name, "Parece haver uma chave ou senha nesta linha; o valor não é mostrado.", line)
            )
        for line in control_lines(adr["text"]):
            findings.append(
                make_finding("controle", name, "Há quebra de linha ou caractere de controle fora do padrão nesta linha.", line)
            )
        if adr["file_number"] is None:
            findings.append(make_finding("nome", name, "O nome do arquivo deve ser NNNN-titulo-em-minusculas.md."))
        if adr["number"] is None:
            findings.append(make_finding("modelo", name, "Falta a primeira linha no formato `# ADR-NNNN: Título`.", 1))
        elif adr["file_number"] and adr["number"] != adr["file_number"]:
            findings.append(make_finding("numeracao", name, "O número no título não bate com o do nome do arquivo.", 1))
        fields = adr["fields"]
        status = fields.get("Status", "")
        if not status:
            findings.append(make_finding("status", name, "Falta a linha `- Status:`."))
        elif status not in STATUSES and not SUPERSEDED_RE.fullmatch(status):
            findings.append(
                make_finding(
                    "status", name, "Status fora do modelo. Use Proposed, Accepted, Deprecated ou Superseded by ADR-NNNN."
                )
            )
        if not DATE_RE.fullmatch(fields.get("Data", "")):
            findings.append(make_finding("modelo", name, "Falta a linha `- Data:` no formato AAAA-MM-DD."))
        issue = fields.get("Issue", "")
        if not (ISSUE_URL_RE.fullmatch(issue) and safe_url(issue)):
            findings.append(make_finding("issue", name, "Falta o link limpo da issue na linha `- Issue:`."))
        for section in SECTIONS:
            if section not in adr["sections"]:
                findings.append(make_finding("modelo", name, f"Falta a seção `## {section}`."))
        if "Alternativas consideradas" in adr["section_bodies"]:
            problem = alternatives_problem("\n".join(adr["section_bodies"]["Alternativas consideradas"]))
            if problem == "vazia":
                findings.append(
                    make_finding(
                        "alternativas", name,
                        "A seção de alternativas está vazia ou só tem um marcador (N/A, traço); ela é obrigatória.",
                    )
                )
            elif problem == "sem_motivo":
                findings.append(
                    make_finding("alternativas", name, "\"Nenhuma alternativa\" precisa vir com o motivo na mesma frase.")
                )
        if adr["number"] and adr["title"]:
            key = slugify(adr["title"])
            if key in seen_titles:
                findings.append(make_finding("duplicado", name, f"Mesmo título de {file_name(seen_titles[key])}."))
            else:
                seen_titles[key] = name

        match = SUPERSEDED_RE.fullmatch(status)
        if match:
            newer = by_number.get(int(match.group(1)), [])
            if not newer:
                findings.append(
                    make_finding("substituicao", name, f"Diz ser substituído pelo ADR-{match.group(1)}, que não existe.")
                )
            elif newer[0]["fields"].get("Substitui") != f"ADR-{adr['number'] or adr['file_number']}":
                findings.append(make_finding("substituicao", name, f"O ADR-{match.group(1)} não diz que substitui este."))
        replaces = fields.get("Substitui", "")
        if replaces:
            ref = ADR_REF_RE.fullmatch(replaces)
            older = by_number.get(int(ref.group(1)), []) if ref else []
            if not ref:
                findings.append(make_finding("substituicao", name, "A linha `- Substitui:` precisa ter o formato ADR-NNNN."))
            elif not older:
                findings.append(make_finding("substituicao", name, f"Diz substituir o {replaces}, que não existe."))
            else:
                expected = f"Superseded by ADR-{adr['number'] or adr['file_number']}"
                if older[0]["fields"].get("Status") != expected:
                    findings.append(
                        make_finding("substituicao", name, f"O {replaces} deveria estar com `- Status: {expected}`.")
                    )

    for number, group in sorted(by_number.items()):
        if len(group) > 1:
            for adr in group[1:]:
                findings.append(
                    make_finding("numeracao", adr["file"], f"O número {number:04d} já é de {file_name(group[0]['file'])}.")
                )

    readme = adr_path / "README.md"
    if readme.is_file():
        index_text = readme.read_text(encoding="utf-8", errors="replace")
        for adr in adrs:
            if adr["file"] not in index_text:
                findings.append(make_finding("indice", adr["file"], f"Não consta no índice {adr_dir}/README.md."))

    order = {"segredo": 0}
    findings.sort(key=lambda f: order.get(f["kind"], 1))
    count = len(adrs)
    has_secret_finding = any(f["kind"] == "segredo" for f in findings)

    if count == 0:
        situation = "check_empty"
        body = [f"Ainda não há registros de decisão em {adr_dir}.", "Não há nada a conferir."]
    elif not findings:
        situation = "check_ok"
        body = [
            f"Conferi {plural(count, 'registro', 'registros')} de decisão em {adr_dir} e achei tudo em ordem.",
            "Cada um tem o modelo, o link da issue e um status válido.",
        ]
    else:
        first = findings[0]
        where = first["file"] + (f", linha {first['line']}" if "line" in first else "")
        body = [
            f"Conferi {plural(count, 'registro', 'registros')} de decisão e achei "
            f"{plural(len(findings), 'problema', 'problemas')}, o primeiro em {where}.",
            "Os demais vêm na lista, cada um com arquivo e linha.",
        ]
        if has_secret_finding:
            situation = "check_secret"
            body.append("Nenhum valor de segredo aparece no resultado.")
            body.append("Depois de trocar a chave, tire o valor do texto e do histórico; só apagar não resolve.")
        else:
            situation = "check_problems"

    payload: dict[str, Any] = {"ok": not findings, "adr_dir": adr_dir, "count": count, "findings": findings}
    if not as_json and findings:
        payload["sections"] = [
            (
                "PROBLEMAS",
                "\n".join(
                    f"- [{f['kind']}] {f['file']}" + (f", linha {f['line']}" if "line" in f else "") + f": {f['message']}"
                    for f in findings
                ),
            )
        ]
    return finish(payload, body, situation, as_json, 0)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project-dir", required=True)
    common.add_argument("--adr-dir", default=DEFAULT_ADR_DIR)
    common.add_argument("--json", dest="as_json", action="store_true")

    d = sub.add_parser("draft", parents=[common], help="prepara um ADR sem gravar nada")
    d.add_argument("--input", help="arquivo JSON com os campos do registro")
    d.add_argument("--title")
    d.add_argument("--issue")
    d.add_argument("--context")
    d.add_argument("--decision")
    d.add_argument("--alternatives")
    d.add_argument("--consequences")
    d.add_argument("--status")
    d.add_argument("--person-ok", action="store_true", help="a pessoa disse que a decisão está tomada")
    d.add_argument("--supersedes")
    d.add_argument("--related")
    d.add_argument("--date")
    d.add_argument("--pr-url")
    d.add_argument("--issue-base", default=DEFAULT_ISSUE_BASE)

    sub.add_parser("check", parents=[common], help="confere os ADRs existentes")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if IS_FALLBACK:
        print(FALLBACK_WARNING, file=sys.stderr)
    if args.command == "draft":
        return draft(args)
    return check(args)


if __name__ == "__main__":
    raise SystemExit(main())
