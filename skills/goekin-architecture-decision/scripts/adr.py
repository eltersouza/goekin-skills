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
from pathlib import Path
from typing import Any

DEFAULT_ADR_DIR = "docs/adr"
DEFAULT_ISSUE_BASE = "https://goekin-stg.eas-lab.com.br/goekin/issue/"

ISSUE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]{1,9}-\d+$")
ISSUE_URL_RE = re.compile(r"^https?://\S+/issue/[A-Za-z][A-Za-z0-9]{1,9}-\d+$")
FILE_RE = re.compile(r"^(\d{4})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")
HEADER_RE = re.compile(r"^#\s+ADR-(\d{4}):\s*(.+?)\s*$")
FIELD_RE = re.compile(r"^-\s+([^:]+):\s*(.*?)\s*$")
SUPERSEDED_RE = re.compile(r"^Superseded by ADR-(\d{4})$")
ADR_REF_RE = re.compile(r"^ADR-(\d{4})$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

STATUSES = ("Proposed", "Accepted", "Deprecated")
STATUS_PT = {
    "Proposed": "proposta",
    "Accepted": "aceita",
    "Deprecated": "aposentada",
}
SECTIONS = ("Contexto", "Decisão", "Alternativas consideradas", "Consequências")
REQUIRED_FIELDS = ("title", "issue", "context", "decision", "alternatives", "consequences")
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
NO_ALTERNATIVE_RE = re.compile(r"(?i)\bnenhuma\s+alternativa\b")
REASON_RE = re.compile(
    r"(?i)\b(porque|pois|j[aá] que|uma vez que|dado que|visto que|por causa d[eoa]s?)\b"
)

SECRET_PATTERNS = (
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{8,}"),
    re.compile(r"\bgk_[A-Za-z0-9]{12,}"),
    re.compile(r"\bwhsec_[A-Za-z0-9]{8,}"),
    re.compile(r"\bsb_secret_[A-Za-z0-9_-]{8,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{20,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{3,}"),
    re.compile(
        r"(?i)\b(?:senha|password|passwd|secret|token|api[_-]?key)\b\s*[:=]\s*"
        r"(?![$<{(])(?!process\.env)['\"]?[A-Za-z0-9/+_.-]{8,}"
    ),
)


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


def slugify(title: str) -> str:
    folded = unicodedata.normalize("NFKD", title)
    ascii_text = folded.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if len(slug) > 60:
        slug = slug[:60].rsplit("-", 1)[0] or slug[:60]
    return slug.strip("-")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def alternatives_problem(text: str) -> str | None:
    """Devolve o problema das alternativas, ou None se estiverem boas.

    Alternativas são obrigatórias. "Nenhuma alternativa" só vale com o
    motivo na mesma frase (por exemplo, "Nenhuma alternativa viável, porque ...").
    """
    body = text.strip()
    if not body:
        return "vazia"
    for sentence in split_sentences(body):
        if NO_ALTERNATIVE_RE.search(sentence) and not REASON_RE.search(sentence):
            return "sem_motivo"
    return None


def has_secret(text: str) -> bool:
    return any(p.search(text) for p in SECRET_PATTERNS)


def secret_lines(text: str) -> list[int]:
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if has_secret(line)
    ]


def parse_adr(path: Path) -> dict[str, Any]:
    """Lê um ADR e devolve metadados; nunca guarda o valor de um segredo."""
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
    match = FILE_RE.match(path.name)
    if match:
        info["file_number"] = match.group(1)
        info["file_slug"] = match.group(2)
    for line in text.splitlines():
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


def fail(payload: dict[str, Any], as_json: bool, code: int = 1) -> int:
    payload.setdefault("ok", False)
    return emit(payload, as_json, code)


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
        context.strip(),
        "",
        "## Decisão",
        "",
        decision.strip(),
        "",
        "## Alternativas consideradas",
        "",
        alternatives.strip(),
        "",
        "## Consequências",
        "",
        consequences.strip(),
        "",
    ]
    return "\n".join(lines)


def collect_fields(args: argparse.Namespace) -> dict[str, str]:
    data: dict[str, Any] = {}
    if args.input:
        raw = Path(args.input).read_text(encoding="utf-8")
        loaded = json.loads(raw)
        if not isinstance(loaded, dict):
            raise ValueError("O arquivo de entrada precisa ser um objeto JSON.")
        data.update(loaded)
    for key in (
        "title",
        "issue",
        "context",
        "decision",
        "alternatives",
        "consequences",
    ):
        value = getattr(args, key)
        if value is not None:
            data[key] = value
    return {k: str(v).strip() for k, v in data.items() if v is not None}


def normalize_numbers(raw: str | None) -> list[str]:
    if not raw:
        return []
    out = []
    for part in re.split(r"[,\s]+", raw.strip()):
        if not part:
            continue
        digits = re.sub(r"(?i)^adr-", "", part)
        if not digits.isdigit():
            raise ValueError(part)
        out.append(f"{int(digits):04d}")
    return out


def draft(args: argparse.Namespace) -> int:
    as_json = args.as_json
    project = Path(args.project_dir)
    if not project.is_dir():
        return fail(
            {
                "error": "projeto_ausente",
                "text": (
                    "Não encontrei a pasta do projeto. Sem ela não sei onde ficam os registros. "
                    "Peça a ela o caminho certo e rode de novo."
                ),
            },
            as_json,
        )
    try:
        fields = collect_fields(args)
    except (OSError, ValueError, json.JSONDecodeError):
        return fail(
            {
                "error": "entrada_invalida",
                "text": (
                    "Não consegui ler o arquivo com os dados do registro. "
                    "Nada foi preenchido nem criado. Peça a ela um arquivo JSON válido e rode de novo."
                ),
            },
            as_json,
        )

    missing = [k for k in REQUIRED_FIELDS if not fields.get(k)]
    if missing:
        names = [FIELD_PT[k] for k in missing]
        listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " e " + names[-1]
        return fail(
            {
                "error": "faltam_campos",
                "missing": missing,
                "text": (
                    f"Faltam {listed} do registro de decisão. "
                    "Não vou inventar esse texto, porque a decisão é da pessoa. "
                    "Peça a ela que conte o que falta e rode de novo."
                ),
            },
            as_json,
        )

    if alternatives_problem(fields["alternatives"]) == "sem_motivo":
        return fail(
            {
                "error": "alternativa_sem_motivo",
                "text": (
                    "Faltou o motivo de não haver alternativa. "
                    "Um registro sem alternativas precisa dizer, na mesma frase, por que nenhuma serviu. "
                    "Peça a ela que complete, por exemplo: nenhuma alternativa viável, porque o prazo não permite."
                ),
            },
            as_json,
        )

    issue_raw = fields["issue"]
    issue_id = issue_raw.upper() if ISSUE_ID_RE.match(issue_raw) else None
    if issue_id:
        issue_url = args.issue_base.rstrip("/") + "/" + issue_id
    elif ISSUE_URL_RE.match(issue_raw):
        issue_url = issue_raw
        issue_id = issue_raw.rsplit("/", 1)[-1].upper()
    else:
        return fail(
            {
                "error": "issue_invalida",
                "text": (
                    "A issue informada não parece um identificador do GoEkin, como GOE-123. "
                    "Sem ela o registro não fica ligado a nada. "
                    "Peça a ela o número da issue e rode de novo."
                ),
            },
            as_json,
        )

    status = args.status
    if status not in STATUSES:
        return fail(
            {
                "error": "status_invalido",
                "text": (
                    "O status pedido não existe no modelo. Um registro novo nasce como proposto ou, "
                    "se a pessoa já decidiu, como aceito. "
                    "Peça a ela que diga qual dos dois vale e rode de novo."
                ),
            },
            as_json,
        )
    if status == "Accepted" and not args.person_ok:
        return fail(
            {
                "error": "aceite_sem_ok",
                "text": (
                    "Um registro só nasce aceito se a pessoa disse que a decisão está tomada. "
                    "Isso não ficou claro, então ele continua como proposto. "
                    "Peça a ela o ok para aceitar, ou rode de novo sem pedir o status aceito."
                ),
            },
            as_json,
        )

    secret_fields = [
        k
        for k in ("title", "context", "decision", "alternatives", "consequences")
        if fields.get(k) and has_secret(fields[k])
    ]
    if secret_fields:
        names = [SECRET_FIELD_PT[k] for k in secret_fields]
        listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " e " + names[-1]
        where = "no campo" if len(names) == 1 else "nos campos"
        return fail(
            {
                "error": "segredo_no_texto",
                "fields": secret_fields,
                "text": (
                    f"Parece haver uma chave ou senha {where} {listed}. "
                    "Não mostro o valor e não preparo o registro. "
                    "Peça a ela que tire o segredo do texto e, se ele for real, troque a chave primeiro."
                ),
            },
            as_json,
        )

    adr_dir = args.adr_dir.strip("/") or DEFAULT_ADR_DIR
    adr_path = project / adr_dir
    existing = load_adrs(adr_path)
    by_number = {adr_number(a): a for a in existing if adr_number(a) is not None}

    try:
        supersedes_list = normalize_numbers(args.supersedes)
        related = normalize_numbers(args.related)
    except ValueError:
        return fail(
            {
                "error": "numero_invalido",
                "text": (
                    "Um número de registro informado não é válido. Use o formato ADR-0003 ou 3. "
                    "Peça a ela o número certo e rode de novo."
                ),
            },
            as_json,
        )
    if len(supersedes_list) > 1:
        return fail(
            {
                "error": "mais_de_uma_substituicao",
                "text": (
                    "Um registro substitui um único registro anterior. "
                    "Para mais de um, cada decisão nova precisa do seu. "
                    "Peça a ela que escolha qual registro este substitui."
                ),
            },
            as_json,
            2,
        )
    supersedes = supersedes_list[0] if supersedes_list else None

    old: dict[str, Any] | None = None
    if supersedes:
        old = by_number.get(int(supersedes))
        if old is None:
            return fail(
                {
                    "error": "substituicao_inexistente",
                    "text": (
                        f"Não existe o ADR-{supersedes} para ser substituído. "
                        "Sem ele a ligação ficaria solta. "
                        "Peça a ela o número do registro que esta decisão troca."
                    ),
                },
                as_json,
                2,
            )
        old_status = old["fields"].get("Status", "")
        if old_status == "Proposed":
            return fail(
                {
                    "error": "substituicao_de_proposta",
                    "text": (
                        f"O ADR-{supersedes} ainda é uma proposta, então ainda dá para editá-lo. "
                        "Substituir só vale para uma decisão já aceita. "
                        "Peça a ela que escolha entre ajustar a proposta e esperar o aceite."
                    ),
                },
                as_json,
                2,
            )
        if old_status.startswith("Superseded"):
            return fail(
                {
                    "error": "substituicao_repetida",
                    "text": (
                        f"O ADR-{supersedes} já foi substituído por outro registro. "
                        "Substituir de novo deixaria duas decisões no lugar de uma. "
                        "Peça a ela que escolha o registro que está valendo hoje."
                    ),
                },
                as_json,
                2,
            )
    for number in related:
        if int(number) not in by_number:
            return fail(
                {
                    "error": "relacionado_inexistente",
                    "text": (
                        f"O ADR-{number} citado como relacionado não existe. "
                        "Sem ele a ligação ficaria solta. "
                        "Peça a ela o número certo e rode de novo."
                    ),
                },
                as_json,
                2,
            )

    slug = slugify(fields["title"])
    if not slug:
        return fail(
            {
                "error": "titulo_invalido",
                "text": (
                    "O título não tem letras nem números para formar o nome do arquivo. "
                    "Peça a ela um título curto e rode de novo."
                ),
            },
            as_json,
        )
    for other in existing:
        other_slug = other["file_slug"] or slugify(other["title"] or "")
        other_number = adr_number(other)
        if other_slug == slug and f"{other_number:04d}" != supersedes:
            return fail(
                {
                    "error": "duplicado",
                    "duplicate_of": f"ADR-{other_number:04d}",
                    "text": (
                        f"Já existe o ADR-{other_number:04d}, com o mesmo título. "
                        "Um registro não se duplica nem se reescreve depois de aceito: "
                        "quem muda de ideia escreve outro que o substitua. "
                        f"Peça a ela que diga se esta é uma decisão nova que substitui o ADR-{other_number:04d}."
                    ),
                },
                as_json,
                2,
            )

    date = args.date or datetime.date.today().isoformat()
    if not DATE_RE.match(date):
        return fail(
            {
                "error": "data_invalida",
                "text": (
                    "A data informada não está no formato AAAA-MM-DD. "
                    "Peça a ela a data certa e rode de novo."
                ),
            },
            as_json,
        )

    next_number = (max(by_number) if by_number else 0) + 1
    number = f"{next_number:04d}"
    rel_path = f"{adr_dir}/{number}-{slug}.md"
    branch = f"grok/{issue_id.lower()}-adr-{number}-{slug}"
    if len(branch) > 80:
        branch = branch[:80].rstrip("-")
    content = render_adr(
        number,
        fields["title"],
        status,
        date,
        issue_url,
        supersedes,
        related,
        fields["context"],
        fields["decision"],
        fields["alternatives"],
        fields["consequences"],
    )
    index_line = f"- [ADR-{number}: {fields['title']}]({number}-{slug}.md): {status}"
    pr_url = args.pr_url.strip() if args.pr_url else ""
    pr_line = pr_url if pr_url else "ainda não aberto"
    issue_comment = (
        f"Registrei a decisão ADR-{number}: {fields['title']} (status: {status}).\n\n"
        f"- Arquivo: `{rel_path}`\n"
        f"- Pedido de mudança: {pr_line}\n\n"
        "A decisão só passa a valer depois que a pessoa revisar o pedido de mudança e der o GO."
    )
    status_edits = []
    if old is not None:
        old_rel = f"{adr_dir}/{old['file']}"
        status_edits.append(
            {
                "path": old_rel,
                "from": f"- Status: {old['fields'].get('Status', '')}",
                "to": f"- Status: Superseded by ADR-{number}",
            }
        )
    warnings = []
    if (adr_path / "README.md").is_file():
        warnings.append(f"Acrescente a linha do índice em {adr_dir}/README.md.")
    elif not adr_path.is_dir():
        warnings.append(f"A pasta {adr_dir} ainda não existe: ela nasce junto com o arquivo.")

    sentences = [
        f"Preparei o registro de decisão ADR-{number}, ligado à issue {issue_id}.",
        (
            "Ele já vem como aceito, porque a pessoa disse que a decisão está tomada."
            if status == "Accepted"
            else f"Ele nasce como {STATUS_PT[status]}; aceitar a decisão é com a pessoa."
        ),
        f"O arquivo é {rel_path}, e entra num pedido de mudança que sai de um ramo separado, nunca direto na principal.",
    ]
    if old is not None:
        sentences.append(
            f"Ele substitui o ADR-{supersedes}, e só a linha de status do antigo muda."
        )
    sentences.append("Revise o texto e diga se posso criar o arquivo e abrir o pedido de mudança.")
    payload = {
        "ok": True,
        "id": f"ADR-{number}",
        "number": number,
        "title": fields["title"],
        "slug": slug,
        "path": rel_path,
        "branch": branch,
        "status": status,
        "date": date,
        "issue": {"id": issue_id, "url": issue_url},
        "supersedes": f"ADR-{supersedes}" if supersedes else None,
        "related": [f"ADR-{n}" for n in related],
        "content": content,
        "index_line": index_line,
        "issue_comment": issue_comment,
        "status_edits": status_edits,
        "warnings": warnings,
        "text": " ".join(sentences),
        "sections": [
            (f"ARQUIVO {rel_path}", content),
            ("COMENTÁRIO PARA A ISSUE (sem assinatura)", issue_comment),
            ("LINHA DO ÍNDICE", index_line),
        ],
    }
    if not as_json:
        payload["sections"].insert(0, ("RAMO", branch))
    if as_json:
        payload = {k: v for k, v in payload.items() if k != "sections"}
    return emit(payload, as_json, 0)


def make_finding(kind: str, file: str, message: str, line: int | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {"kind": kind, "file": file, "message": message}
    if line is not None:
        item["line"] = line
    return item


def check(args: argparse.Namespace) -> int:
    as_json = args.as_json
    project = Path(args.project_dir)
    if not project.is_dir():
        return fail(
            {
                "error": "projeto_ausente",
                "text": (
                    "Não encontrei a pasta do projeto. Sem ela não há o que conferir. "
                    "Peça a ela o caminho certo e rode de novo."
                ),
            },
            as_json,
        )
    adr_dir = args.adr_dir.strip("/") or DEFAULT_ADR_DIR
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
        lines = secret_lines(adr["text"])
        for line in lines:
            findings.append(
                make_finding(
                    "segredo",
                    name,
                    "Parece haver uma chave ou senha nesta linha; o valor não é mostrado.",
                    line,
                )
            )
        if adr["file_number"] is None:
            findings.append(
                make_finding("nome", name, "O nome do arquivo deve ser NNNN-titulo-em-minusculas.md.")
            )
        if adr["number"] is None:
            findings.append(
                make_finding("modelo", name, "Falta a primeira linha no formato `# ADR-NNNN: Título`.", 1)
            )
        elif adr["file_number"] and adr["number"] != adr["file_number"]:
            findings.append(
                make_finding("numeracao", name, "O número no título não bate com o do nome do arquivo.", 1)
            )
        fields = adr["fields"]
        status = fields.get("Status", "")
        if not status:
            findings.append(make_finding("status", name, "Falta a linha `- Status:`."))
        elif status not in STATUSES and not SUPERSEDED_RE.match(status):
            findings.append(
                make_finding(
                    "status",
                    name,
                    "Status fora do modelo. Use Proposed, Accepted, Deprecated ou Superseded by ADR-NNNN.",
                )
            )
        date = fields.get("Data", "")
        if not DATE_RE.match(date):
            findings.append(make_finding("modelo", name, "Falta a linha `- Data:` no formato AAAA-MM-DD."))
        issue = fields.get("Issue", "")
        if not ISSUE_URL_RE.match(issue):
            findings.append(
                make_finding("issue", name, "Falta o link da issue na linha `- Issue:`.")
            )
        for section in SECTIONS:
            if section not in adr["sections"]:
                findings.append(make_finding("modelo", name, f"Falta a seção `## {section}`."))
        if "Alternativas consideradas" in adr["section_bodies"]:
            body = "\n".join(adr["section_bodies"]["Alternativas consideradas"])
            problem = alternatives_problem(body)
            if problem == "vazia":
                findings.append(
                    make_finding("alternativas", name, "A seção de alternativas está vazia; ela é obrigatória.")
                )
            elif problem == "sem_motivo":
                findings.append(
                    make_finding(
                        "alternativas",
                        name,
                        "\"Nenhuma alternativa\" precisa vir com o motivo na mesma frase.",
                    )
                )
        if adr["number"] and adr["title"]:
            key = slugify(adr["title"])
            if key in seen_titles:
                findings.append(
                    make_finding("duplicado", name, f"Mesmo título de {seen_titles[key]}.")
                )
            else:
                seen_titles[key] = name

        match = SUPERSEDED_RE.match(status)
        if match:
            newer = by_number.get(int(match.group(1)), [])
            if not newer:
                findings.append(
                    make_finding("substituicao", name, f"Diz ser substituído pelo ADR-{match.group(1)}, que não existe.")
                )
            elif newer[0]["fields"].get("Substitui") != f"ADR-{adr['number'] or adr['file_number']}":
                findings.append(
                    make_finding(
                        "substituicao",
                        name,
                        f"O ADR-{match.group(1)} não diz que substitui este.",
                    )
                )
        replaces = fields.get("Substitui", "")
        if replaces:
            ref = ADR_REF_RE.match(replaces)
            older = by_number.get(int(ref.group(1)), []) if ref else []
            if not ref:
                findings.append(
                    make_finding("substituicao", name, "A linha `- Substitui:` precisa ter o formato ADR-NNNN.")
                )
            elif not older:
                findings.append(
                    make_finding("substituicao", name, f"Diz substituir o {replaces}, que não existe.")
                )
            else:
                expected = f"Superseded by ADR-{adr['number'] or adr['file_number']}"
                if older[0]["fields"].get("Status") != expected:
                    findings.append(
                        make_finding(
                            "substituicao",
                            name,
                            f"O {replaces} deveria estar com `- Status: {expected}`.",
                        )
                    )

    for number, group in sorted(by_number.items()):
        if len(group) > 1:
            for adr in group[1:]:
                findings.append(
                    make_finding("numeracao", adr["file"], f"O número {number:04d} já é de {group[0]['file']}.")
                )

    readme = adr_path / "README.md"
    if readme.is_file():
        index_text = readme.read_text(encoding="utf-8", errors="replace")
        for adr in adrs:
            if adr["file"] not in index_text:
                findings.append(
                    make_finding("indice", adr["file"], f"Não consta no índice {adr_dir}/README.md.")
                )

    order = {"segredo": 0}
    findings.sort(key=lambda f: order.get(f["kind"], 1))
    count = len(adrs)
    has_secret_finding = any(f["kind"] == "segredo" for f in findings)

    if count == 0:
        text = (
            f"Ainda não há registros de decisão em {adr_dir}. "
            "Não há nada a conferir. "
            "Pode repetir a conferência depois do primeiro registro."
        )
    elif not findings:
        text = (
            f"Conferi {plural(count, 'registro', 'registros')} de decisão em {adr_dir} e achei tudo em ordem. "
            "Cada um tem o modelo, o link da issue e um status válido. "
            "Pode repetir a conferência depois de mudar um registro."
        )
    else:
        first = findings[0]
        where = first["file"] + (f", linha {first['line']}" if "line" in first else "")
        parts = [
            f"Conferi {plural(count, 'registro', 'registros')} de decisão e achei {plural(len(findings), 'problema', 'problemas')}, o primeiro em {where}.",
            "Os demais vêm na lista, cada um com arquivo e linha.",
        ]
        if has_secret_finding:
            parts.append("Nenhum valor de segredo aparece no resultado.")
            parts.append(
                "Peça para trocar a chave primeiro e depois tirar do texto e do histórico; só apagar não resolve."
            )
        else:
            parts.append("Peça para corrigir os registros apontados e repita a conferência.")
        text = " ".join(parts)

    payload = {
        "ok": not findings,
        "adr_dir": adr_dir,
        "count": count,
        "findings": findings,
        "text": text,
    }
    if not as_json and findings:
        payload["sections"] = [
            (
                "PROBLEMAS",
                "\n".join(
                    f"- [{f['kind']}] {f['file']}"
                    + (f", linha {f['line']}" if "line" in f else "")
                    + f": {f['message']}"
                    for f in findings
                ),
            )
        ]
    return emit(payload, as_json, 0)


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
    d.add_argument("--status", default="Proposed")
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
    if args.command == "draft":
        return draft(args)
    return check(args)


if __name__ == "__main__":
    raise SystemExit(main())
