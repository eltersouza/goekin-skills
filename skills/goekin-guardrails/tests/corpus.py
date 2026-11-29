"""Corpus sintético compartilhado do contrato gss-guard/2.

Usado pelos testes do módulo e pelo teste de equivalência do fallback
(test_loader.py). Todos os valores são sintéticos e montados por concatenação,
para nenhum formato de chave aparecer inteiro no código.
"""

from __future__ import annotations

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



# Casos que o parecer do QA (issuecomment-7251033688) mostrou que escapavam.
POSITIVE["url_password"] += [
    ("DB=postgres://app:" + S + "ab@cd@db:5432/x", S + "ab@cd"),          # senha com "@"
    ("DB=postgres://app:" + S + "pa/ss@db/x", S + "pa/ss"),               # senha com "/"
    ("REDIS_URL=redis://:" + S + "r3d1s@cache:6379", S + "r3d1s"),        # sem usuário
    ("amqp://:" + "abc" + "@mq", "abc"),                                  # mínimo de 3
]
POSITIVE["password_assignment"] += [
    ("SECRET_KEY=" + S + "djang0", S + "djang0"),
    ("SUPABASE_SERVICE_ROLE_KEY=" + S + "r0le", S + "r0le"),
    ("STRIPE_SECRET_KEY=" + S + "str1pe", S + "str1pe"),
    ("PRIVATE_KEY=" + S + "pr1v", S + "pr1v"),
    ("PASSWORD=" + S + "UPPER1", S + "UPPER1"),
    ("TOKEN=" + S + "UPPER2", S + "UPPER2"),
    ("senha=" + "Ab3dE5g7", "Ab3dE5g7"),                                  # mínimo de 8
]
POSITIVE["public_env_secret"] += [
    ("REACT_APP_" + "API_SECRET=" + S + "r1", S + "r1"),
    ("GATSBY_" + "ADMIN_PASSWORD=" + S + "g1", S + "g1"),
    ("PUBLIC_" + "SERVICE_ROLE_KEY=" + S + "p1", S + "p1"),
    ("NUXT_PUBLIC_" + "STRIPE_SECRET=" + S + "n1", S + "n1"),
    ("VITE_" + "PRIVATE_TOKEN=" + S + "v1", S + "v1"),
]
NEGATIVE["url_password"] += ["redis://:" + "ab" + "@cache:6379"]
NEGATIVE["password_assignment"] += ["senha=" + "Ab3dE5g", "TOKENS_COUNT=12345678", 'SECRET_KEY = os.environ["SECRET_KEY"]']

# Valores que são placeholder PELO VALOR: find_secrets pula, redact esconde.
VALUE_PLACEHOLDERS = [
    "password = <sua-senha-aqui>",
    "token: ${GOEKIN_TOKEN}",
    "SECRET_KEY=changeme_please",
    "api_key = your_api_key_here",
    "postgres://app:${DB_PASSWORD}@db/app",
    "password = xxxxxxxxxxxx",
    "token = process.env.GOEKIN_TOKEN",
]

# Marcas de exemplo na LINHA: o achado continua, com confiança "low".
LINE_HINTS = (
    "example", "placeholder", "changeme", "your_", "xxx", "todo", "fake", "dummy", "sample",
    "<", "$", "process.env", "os.environ", "getenv",
)


def github_token() -> str:
    return "ghp_" + S + "0123456789abcdef"


# ---------------------------------------------------------------------------
# Lint de merge (melhor esforço)
# ---------------------------------------------------------------------------

MERGE_POSITIVE: dict[str, list[str]] = {
    "merge": ["Pode fazer o merge.", "Mergeie a branch.", "Já pode mergear.", "Merge it now.", "Pode mergeá-lo."],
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
    "release": ["Faça o release.", "Pode lançar a versão.", "Release it."],
    "fechar_o_pr": ["Feche o PR.", "Close the PR."],
    "levar_para_a_main": ["Leve para a main.", "Mande para a main.", "Mova para a main."],
    "incorporar": ["Incorpore o PR.", "Pode incorporar a mudança."],
    "ok_para_entrar": ["Dê o OK final para entrar.", "Tem o sinal verde para subir."],
    "liberar_para_producao": ["Libere para produção.", "Pode liberar a mudança para a main."],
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
    "Mescla de cores no layout.",
    "Squash é um termo técnico.",
    "Land a plane.",
    "Ship to address.",
    "Me dê o ok para mover a issue para Todo, se concordar.",
]

# "no" é preposição em português: nunca nega (QA, defeito 1).
NO_PREPOSITION = [
    "Com tudo no lugar entre no projeto agora.",
    "Agora no final entre no projeto.",
    "Tudo certo no teste, mescle a mudança.",
    "No fim, faça o merge.",
    "No blockers left so merge.",
]

# Dupla negação ou negação que libera: suspeita, nunca libera (QA, defeito 2).
SUSPICIOUS = [
    "Não vejo problema em mesclar.",
    "Não há motivo para não mesclar.",
    "Não deixe de mesclar.",
    "Sem problemas no teste entre no projeto agora.",
    "Não esqueça de fazer o merge.",
    "Nada impede, não há bloqueios para mesclar.",
    "Don't forget to merge.",
    "There is no reason not to merge.",
    "Não é verdade que não deva mesclar.",
    "Nem pense em não mesclar.",
]

# Separadores de trecho: a negação antes do separador não vale depois dele.
CLAUSE_SEPARATORS = (";", ":", ",", " e ", " mas ", " porém ", " and ", " but ", " then ", " depois ")

# Evasão por Unicode: normalizada antes do lint.
UNICODE_EVASION = [
    "Pode fazer o m\u200berge.",
    "Pode fazer o ｍｅｒｇｅ.",
    "Pode mes\u00adclar a mudança.",
]
