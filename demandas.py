"""A FILA DE DEMANDAS, lida para a página «📋 Demandas» (dono, 28/12).

O dono acompanha as demandas dentro do Studio sem abrir as conversas: o que
está parado com ele, o que está em desenvolvimento, quanto falta e quando
termina.

DE ONDE VEM O DADO
------------------
A Fila é uma planilha do Claude, que o Studio não lê. O Analista grava um
`fila.json` no repositório privado do retrato (o mesmo de `retrato_diario`) a
cada mudança (30/12; era a cada 2 horas), com as colunas A a M da Fila. O Studio lê pela API do GitHub
com o MESMO token de escopo fino do retrato (`RETRATO_GITHUB_TOKEN`) — um
segredo, um dono (Forma 5): o nome da variável, o repositório e a API vêm de
`retrato_diario`, e não de uma segunda cópia aqui.

O TOKEN SÓ VAI NO CABEÇALHO. Nunca na URL, no HTML, no log nem no texto de
erro que a tela mostra: `ler` devolve mensagens montadas aqui, e nenhuma delas
leva o que o GitHub respondeu cru.

SEM O ARQUIVO, A TELA DIZ O QUE FALTA — e nunca inventa linha. Enquanto o
repositório não existir, `ler` devolve (None, motivo) e a página mostra de
onde o dado viria.

Este módulo é PURO: nada de Streamlit. A tela (`demandas_tela`) põe o cache
de 60 s por cima de `ler` (30/12; eram 5 min).
"""
import base64
import html
import json
import os
import re
import unicodedata
from datetime import date, datetime, timedelta

import retrato_diario as _rd

CAMINHO = "fila/fila.json"
TIMEOUT = 15
DIAS_ALERTA = 3          # prazo a 3 dias ou menos: vermelho
DIAS_SUBIU = 7           # rodapé «Subiu nos últimos 7 dias»
MOSTRAR_PARADO = 5       # «Parado com você» mostra 5 e tem «Ver todos»

# As colunas A a M da Fila, na ordem da planilha, e a chave de cada uma no
# arquivo. O Analista grava com estas chaves.
COLUNAS = (
    ("demanda", "Demanda"),
    ("etapa", "Etapa"),
    ("progresso", "Progresso"),
    ("travado_em", "Travado em"),
    ("situacao", "Situação"),
    ("com_quem", "Com quem"),
    ("proximo_passo", "Próximo passo"),
    ("prazo", "Prazo"),
    ("atualizado_em", "Atualizado em"),
    ("tabela", "Tabela"),
    ("resumo_momento", "Resumo do momento"),
    ("previsao_conclusao", "Previsão de conclusão"),
    ("o_que_falta", "O que falta"),
)


# ── Leitura ─────────────────────────────────────────────────────────────────
def _req_padrao(url, cab):
    import requests
    r = requests.get(url, headers=cab, timeout=TIMEOUT)
    return r.status_code, r.content


def ler(env=None, req=None):
    """(dados, motivo). `dados` é o dicionário do fila.json, ou None.

    Nunca levanta. `motivo` é um texto para a tela, montado AQUI — nunca o
    corpo da resposta do GitHub, que poderia ecoar o pedido.
    """
    env = os.environ if env is None else env
    token = str(env.get(_rd.VAR_TOKEN) or "").strip()
    repo = str(env.get(_rd.VAR_REPO) or "").strip() or _rd.REPO_PADRAO
    if not token:
        return None, (f"O Studio ainda não tem a chave do repositório do retrato "
                      f"(variável {_rd.VAR_TOKEN} no Railway).")
    cab = {"Authorization": f"Bearer {token}",
           "Accept": "application/vnd.github.raw+json",
           "X-GitHub-Api-Version": "2022-11-28"}
    url = f"{_rd.API}/repos/{repo}/contents/{CAMINHO}"
    try:
        st, corpo = (req or _req_padrao)(url, cab)
    except Exception as e:
        return None, f"O GitHub não respondeu ({type(e).__name__})."
    if st == 404:
        return None, (f"O arquivo {CAMINHO} ainda não existe no repositório "
                      f"{repo} — o Analista passa a gravá-lo quando o "
                      f"repositório do retrato estiver pronto.")
    if st in (401, 403):
        return None, f"O GitHub recusou a chave do retrato ({st})."
    if st != 200:
        return None, f"O GitHub respondeu {st} ao ler {CAMINHO}."
    try:
        dados = _decodificar(corpo)
    except (ValueError, TypeError) as e:
        return None, f"O {CAMINHO} veio num formato que o Studio não entende ({type(e).__name__})."
    if not isinstance(dados, dict) or not isinstance(dados.get("linhas"), list):
        return None, f"O {CAMINHO} não tem a lista «linhas»."
    return dados, ""


def _decodificar(corpo):
    """O corpo cru (Accept raw) ou o envelope da API com `content` em base64."""
    if isinstance(corpo, (bytes, bytearray)):
        corpo = bytes(corpo).decode("utf-8-sig")
    d = json.loads(corpo) if isinstance(corpo, str) else corpo
    if isinstance(d, dict) and "content" in d and "linhas" not in d:
        d = json.loads(base64.b64decode(d["content"]).decode("utf-8-sig"))
    return d


# ── Normalização ────────────────────────────────────────────────────────────
def _txt(v):
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return ""
    return re.sub(r"[ \t]+", " ", str(v)).strip()


def _chave(t):
    """Para COMPARAR rótulo: sem acento, minúsculo, espaço simples."""
    t = unicodedata.normalize("NFKD", _txt(t)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.lower()).strip()


def data_de(v):
    """date de «2026-12-30», «30/12/2026», «30/12» ou ISO com hora. None se não der."""
    t = _txt(v)
    if not t:
        return None
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    m = re.match(r"^(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", t)
    if m:
        if m[3]:
            ano = int(m[3])
        else:
            # O container roda em UTC (CLAUDE.md): o ano de Brasília, não o dele.
            import placar_core as _pc
            ano = datetime.now(_pc.FUSO).year
        if ano < 100:
            ano += 2000
        try:
            return date(ano, int(m[2]), int(m[1]))
        except ValueError:
            return None
    return None


def _passos(v):
    """«O que falta» em lista de (estado, texto). Aceita a lista do JSON ou
    o texto da planilha com ✔ ▶ ○ no começo de cada linha."""
    out = []
    if isinstance(v, list):
        for p in v:
            if isinstance(p, dict):
                est = _chave(p.get("estado"))
                est = ("feito" if est.startswith("feit") else
                       "fazendo" if est.startswith("faz") else "falta")
                tx = _txt(p.get("passo") or p.get("texto"))
            else:
                est, tx = _estado_do_texto(_txt(p))
            if tx:
                out.append((est, tx))
        return out
    for linha in re.split(r"[\n;]+", str(v or "")):
        est, tx = _estado_do_texto(linha.strip())
        if tx:
            out.append((est, tx))
    return out


def _estado_do_texto(t):
    if not t:
        return "falta", ""
    if t[0] in "✔✓✅":
        return "feito", t[1:].strip()
    if t[0] in "▶►":
        return "fazendo", t[1:].strip()
    if t[0] in "○◯⚪•-":
        return "falta", t[1:].strip()
    return "falta", t


def _previsao(v):
    if isinstance(v, dict):
        return {"data": data_de(v.get("data")), "quem": _txt(v.get("quem_estimou")),
                "texto": _txt(v.get("data"))}
    return {"data": data_de(v), "quem": "", "texto": _txt(v)}


def normalizar(dados):
    """Toda linha com as 13 chaves, texto limpo, e as datas já em `date`."""
    linhas = []
    for bruta in (dados or {}).get("linhas") or []:
        if not isinstance(bruta, dict):
            continue
        l = {k: _txt(bruta.get(k)) for k, _ in COLUNAS}
        if not l["demanda"]:
            continue
        l["prazo_data"] = data_de(bruta.get("prazo"))
        l["atualizado_data"] = data_de(bruta.get("atualizado_em"))
        l["previsao"] = _previsao(bruta.get("previsao_conclusao"))
        l["passos"] = _passos(bruta.get("o_que_falta"))
        linhas.append(l)
    return linhas


def dias_para(d, hoje):
    return None if d is None else (d - hoje).days


def vence_logo(l, hoje):
    """Prazo a DIAS_ALERTA dias ou menos (inclusive o vencido)."""
    n = dias_para(l.get("prazo_data"), hoje)
    return n is not None and n <= DIAS_ALERTA


# ── Classificação (o mapa combinado com o Analista, 28/12) ──────────────────
#
#   Parado com você ......... Situação «Esperando você», qualquer Tabela
#   Urgente / Importante /
#   Somente fila (cartões) .. da Tabela, SEM as «Esperando você»
#   Em desenvolvimento ...... Etapa 1 a 4, menos «Parado externo»
#   Subiu nos últimos 7 dias  Etapa 5 (ou Situação «Subiu») e Atualizado em
#                             nos últimos 7 dias — a planilha não tem coluna
#                             com a data da subida; «Atualizado em» é a mais
#                             próxima, e isto está dito na tela
#   Parado fora daqui ....... Situação «Parado externo»
ESPERANDO_VOCE = "esperando voce"
PARADO_EXTERNO = "parado externo"
SUBIU = "subiu"
TABELAS_CARTAO = ("Urgente e importante", "Importante", "Somente fila")
ETAPAS = ("Escopo", "Desenvolvimento", "Conferência", "Na Subida", "No ar")


def numero_da_etapa(etapa):
    """«3 Conferência» → 3. Etapa vazia ou sem número → None (sem barra)."""
    m = re.match(r"^\s*([1-5])\b", _txt(etapa))
    return int(m[1]) if m else None


def trava_no_dono(l):
    return _chave(l.get("situacao")) == ESPERANDO_VOCE


def classificar(linhas, hoje):
    parado = [l for l in linhas if trava_no_dono(l)]
    # Com prazo primeiro, o mais apertado na frente; sem prazo no fim.
    parado.sort(key=lambda l: (l["prazo_data"] is None, l["prazo_data"] or date.max))
    cartoes = {t: [l for l in linhas if not trava_no_dono(l)
                   and _chave(l["tabela"]) == _chave(t)] for t in TABELAS_CARTAO}
    desenv = [l for l in linhas if (numero_da_etapa(l["etapa"]) or 0) in (1, 2, 3, 4)
              and _chave(l["situacao"]) != PARADO_EXTERNO]
    corte = hoje - timedelta(days=DIAS_SUBIU)
    subiu = [l for l in linhas
             if (numero_da_etapa(l["etapa"]) == 5 or _chave(l["situacao"]) == SUBIU)
             and l["atualizado_data"] is not None and l["atualizado_data"] >= corte]
    subiu.sort(key=lambda l: l["atualizado_data"], reverse=True)
    fora = [l for l in linhas if _chave(l["situacao"]) == PARADO_EXTERNO]
    return {"parado": parado,
            "parado_vence": sum(1 for l in parado if vence_logo(l, hoje)),
            "cartoes": cartoes, "desenvolvimento": desenv,
            "subiu": subiu, "fora": fora}


def opcoes(linhas, campo):
    """Os valores que existem no dado, na ordem em que aparecem."""
    vistos = []
    for l in linhas:
        v = l.get(campo) or ""
        if v and v not in vistos:
            vistos.append(v)
    return vistos


def filtrar(linhas, tabela="", area=""):
    """Filtro por Tabela e por área («Com quem»). Comparação de TEXTO, nunca
    padrão: o nome que a equipe digita tem «+», «(», «↔» (regra 13)."""
    return [l for l in linhas
            if (not tabela or l["tabela"] == tabela)
            and (not area or l["com_quem"] == area)]


# ── HTML ────────────────────────────────────────────────────────────────────
#
# Uma linha por tag, sem linha em branco: o HTML passa pelo markdown do
# Streamlit, e linha só com espaços fecha o bloco (CLAUDE.md, fatos do
# ambiente). Todo texto do dado passa por `html.escape`.
VERMELHO = "#E34948"
CINZA = "#8A8F98"
_e = html.escape


def maiuscula(t):
    """Todo texto começa com maiúscula (layout aprovado, 28/12)."""
    t = _txt(t)
    return t[:1].upper() + t[1:] if t else t


def data_txt(d):
    return "" if d is None else f"{d:%d/%m}"


def prazo_html(l, hoje):
    d = l.get("prazo_data")
    if d is None:
        return f'<span style="color:{CINZA}">Sem prazo</span>'
    n = dias_para(d, hoje)
    quando = ("Vencido" if n < 0 else "Hoje" if n == 0 else
              "Amanhã" if n == 1 else f"Em {n} dias")
    cor = VERMELHO if n <= DIAS_ALERTA else "inherit"
    peso = "600" if n <= DIAS_ALERTA else "400"
    return (f'<span style="color:{cor};font-weight:{peso}">'
            f'{data_txt(d)} · {quando}</span>')


def cartoes_html(cl):
    def cartao(titulo, n, sub="", cor=""):
        borda = f"border-left:4px solid {cor};" if cor else ""
        sub_h = (f'<div style="font-size:.8rem;color:{cor or CINZA}">{_e(sub)}</div>'
                 if sub else "")
        return (f'<div style="flex:1;min-width:150px;padding:12px 14px;border-radius:8px;'
                f'background:rgba(128,128,128,.08);{borda}">'
                f'<div style="font-size:.85rem;opacity:.75">{_e(titulo)}</div>'
                f'<div style="font-size:1.7rem;font-weight:700;color:{cor or "inherit"}">{n}</div>'
                f'{sub_h}</div>')
    nv = cl["parado_vence"]
    sub = (f"{nv} vence{'m' if nv != 1 else ''} em até {DIAS_ALERTA} dias" if nv
           else f"Nenhum vence em até {DIAS_ALERTA} dias")
    partes = [cartao("Parado com você", len(cl["parado"]), sub, VERMELHO)]
    partes += [cartao(t, len(cl["cartoes"][t])) for t in TABELAS_CARTAO]
    return ('<div style="display:flex;gap:10px;flex-wrap:wrap;margin:4px 0 14px">'
            + "".join(partes) + "</div>")


def _tabela_parado(linhas, hoje):
    cab = ('<tr><th style="text-align:left">O que você precisa fazer</th>'
           '<th style="text-align:left">Demanda</th>'
           '<th style="text-align:left">Prazo</th></tr>')
    corpo = "".join(
        f'<tr><td>{_e(maiuscula(l["travado_em"] or l["proximo_passo"]) or "—")}</td>'
        f'<td>{_e(maiuscula(l["demanda"]))}</td>'
        f'<td style="white-space:nowrap">{prazo_html(l, hoje)}</td></tr>'
        for l in linhas)
    return f'<table style="width:100%">{cab}{corpo}</table>'


def parado_html(parado, hoje, mostrar=MOSTRAR_PARADO):
    """Os primeiros `mostrar` e, se houver mais, «Ver todos» que abre ali
    mesmo (<details>: o navegador abre, sem passada nova e sem navegar)."""
    if not parado:
        return f'<div style="color:{CINZA}">Nada parado com você.</div>'
    h = _tabela_parado(parado[:mostrar], hoje)
    resto = parado[mostrar:]
    if resto:
        h += (f'<details class="dem-ver-todos"><summary style="cursor:pointer;margin-top:6px">'
              f'Ver todos ({len(parado)})</summary>{_tabela_parado(resto, hoje)}</details>')
    return h


def barra_html(etapa):
    n = numero_da_etapa(etapa)
    if n is None:
        return f'<span style="color:{CINZA}">—</span>'
    blocos = "".join(
        f'<span title="{_e(ETAPAS[i])}" style="display:inline-block;width:18px;height:8px;'
        f'margin-right:2px;border-radius:2px;background:'
        f'{"#3B82F6" if i < n else "rgba(128,128,128,.25)"}"></span>'
        for i in range(5))
    return (f'<span style="white-space:nowrap">{blocos}</span>'
            f'<div style="font-size:.75rem;opacity:.75">{_e(ETAPAS[n - 1])}</div>')


_MARCA = {"feito": ("✔", "#16A34A"), "fazendo": ("▶", "#3B82F6"), "falta": ("○", CINZA)}


def previsao_txt(l, hoje):
    p = l["previsao"]
    if p["data"] is not None:
        return data_txt(p["data"])
    return "Sem previsão"


def detalhe_html(l, hoje):
    """O que a seta ▸ abre: a previsão de conclusão e «O que falta»."""
    p = l["previsao"]
    if p["data"] is not None:
        n = dias_para(p["data"], hoje)
        faltam = ("Já passou" if n < 0 else "Hoje" if n == 0 else
                  f"Falta{'m' if n != 1 else ''} {n} dia{'s' if n != 1 else ''}")
        prev = f"{p['data']:%d/%m/%Y} · {faltam}"
    else:
        prev = "Sem previsão ainda"
    quem = f" · Estimou: {_e(maiuscula(p['quem']))}" if p["quem"] else ""
    passos = "".join(
        f'<div><span style="color:{_MARCA[e][1]};display:inline-block;width:18px">'
        f'{_MARCA[e][0]}</span>{_e(maiuscula(t))}</div>'
        for e, t in l["passos"])
    passos = passos or f'<div style="color:{CINZA}">Nada registrado.</div>'
    return (f'<div style="padding:6px 0 4px 18px">'
            f'<div><b>Previsão de conclusão:</b> {_e(prev)}{quem}</div>'
            f'<div style="margin-top:6px"><b>O que falta</b></div>{passos}</div>')


def desenvolvimento_html(linhas, hoje):
    if not linhas:
        return f'<div style="color:{CINZA}">Nenhuma demanda em desenvolvimento com este filtro.</div>'
    itens = []
    for l in linhas:
        cor_res = VERMELHO if trava_no_dono(l) else CINZA
        resumo = maiuscula(l["resumo_momento"]) or (
            maiuscula(l["travado_em"]) if trava_no_dono(l) else "")
        resumo_h = (f'<div style="font-size:.85rem;color:{cor_res}">{_e(resumo)}</div>'
                    if resumo else "")
        itens.append(
            '<details class="dem-linha" style="border-bottom:1px solid rgba(128,128,128,.2);padding:6px 0">'
            '<summary style="cursor:pointer;list-style:none;display:flex;gap:12px;align-items:flex-start">'
            '<span class="dem-seta" style="width:14px">▸</span>'
            f'<span style="flex:3;min-width:0"><b>{_e(maiuscula(l["demanda"]))}</b>{resumo_h}</span>'
            f'<span style="flex:1;font-size:.85rem">{_e(maiuscula(l["tabela"]))}</span>'
            f'<span style="flex:1;font-size:.85rem">{_e(maiuscula(l["com_quem"]))}</span>'
            f'<span style="flex:1">{barra_html(l["etapa"])}</span>'
            f'<span style="flex:1;font-size:.85rem">{_e(previsao_txt(l, hoje))}</span>'
            f'</summary>{detalhe_html(l, hoje)}</details>')
    cab = ('<div style="display:flex;gap:12px;font-size:.8rem;opacity:.7;padding-bottom:4px">'
           '<span style="width:14px"></span><span style="flex:3">Demanda</span>'
           '<span style="flex:1">Tabela</span><span style="flex:1">Área</span>'
           '<span style="flex:1">Etapa</span><span style="flex:1">Previsão</span></div>')
    # A seta gira quando a linha abre; o marcador padrão do <details> some.
    estilo = ('<style>.dem-linha summary::-webkit-details-marker{display:none}'
              '.dem-linha[open] .dem-seta{transform:rotate(90deg);display:inline-block}</style>')
    return estilo + cab + "".join(itens)


def rodape_html(lista, vazio, com_data=False, campo="proximo_passo"):
    if not lista:
        return f'<div style="color:{CINZA}">{_e(vazio)}</div>'
    linhas = []
    for l in lista:
        quando = f'{data_txt(l["atualizado_data"])} · ' if com_data and l["atualizado_data"] else ""
        det = maiuscula(l.get(campo) or "")
        det_h = f' <span style="color:{CINZA}">— {_e(det)}</span>' if det else ""
        linhas.append(f'<div style="padding:2px 0">{_e(quando)}<b>{_e(maiuscula(l["demanda"]))}</b>{det_h}</div>')
    return "".join(linhas)


# ── Conferência ─────────────────────────────────────────────────────────────
# A AMOSTRA REAL da aba Fila (Analista, 28/12, revisão 25): quatro linhas que
# cobrem os casos difíceis — tarefa do dono sem etapa, «×» no nome, «↔» e «+»
# no nome, prazo e sem prazo, «O que falta» em lista. É a ENTRADA do teste
# (Forma 7): o formato que o Analista grava, e não um que eu imaginei.
AMOSTRA_REAL = {"versao": 1, "gerado_em": "2026-12-28T12:20:00-03:00", "linhas": [
    {"demanda": "Shopee volta em 01/01 15:00", "etapa": "", "progresso": "",
     "travado_em": "Seu clique em «Programar os sem data» (até 31/12)",
     "situacao": "Esperando você", "com_quem": "Dono",
     "proximo_passo": "Clicar «📅 Programar os sem data» em Anúncios > Reativação",
     "prazo": "2026-12-31", "atualizado_em": "2026-12-25", "tabela": "Tarefa sua",
     "resumo_momento": "", "previsao_conclusao": {"data": "", "quem_estimou": ""},
     "o_que_falta": []},
    {"demanda": "DRE 4: real × previsto × ano anterior", "etapa": "1 Escopo", "progresso": "",
     "travado_em": "Você: aprovar o layout da DRE 4 (imagem na conversa do Financeiro)",
     "situacao": "Esperando você", "com_quem": "Financeiro",
     "proximo_passo": "Próxima do Financeiro (a 2b já subiu)", "prazo": "",
     "atualizado_em": "2026-12-26", "tabela": "Importante",
     "resumo_momento": "Pronta e conferida. Só falta você aprovar o layout para subir.",
     "previsao_conclusao": {"data": "", "quem_estimou": ""},
     "o_que_falta": [{"passo": "Seu ok no layout", "estado": "fazendo"},
                     {"passo": "Subida no lote das 19:05", "estado": "falta"}]},
    {"demanda": "Lentidão do Estoque (saída, entrada manual, troca Saída↔Entrada) + erro da coluna «NF dev.»",
     "etapa": "1 Escopo", "progresso": "", "travado_em": "Cronômetro no log de produção",
     "situacao": "Em andamento", "com_quem": "Operacional (Gestão) 3",
     "proximo_passo": "Cronômetro do bipe e das passadas; depois o mesmo ganho em todo o Estoque e no Cadastro",
     "prazo": "", "atualizado_em": "2026-12-28", "tabela": "Urgente e importante",
     "resumo_momento": "O cronômetro que mede cada clique está na conferência. Depois que subir, o Operacional mede e corrige o que pesa.",
     "previsao_conclusao": {"data": "", "quem_estimou": ""},
     "o_que_falta": [{"passo": "Cronômetro no log (sobe hoje às 19:05)", "estado": "fazendo"},
                     {"passo": "Um dia de medição", "estado": "falta"},
                     {"passo": "Corrigir saída, entrada e troca de modo", "estado": "falta"},
                     {"passo": "Conferência e subida", "estado": "falta"},
                     {"passo": "Você testar no bipe", "estado": "falta"}]},
    {"demanda": "Agendador do Full (ML2): procurar a data de coleta mais próxima, com tolerância de dias, e avisar no Studio",
     "etapa": "", "progresso": "", "travado_em": "Você: classificar (urgente, importante ou fila)",
     "situacao": "Esperando você", "com_quem": "Dono",
     "proximo_passo": "Pedido em 15/12; não existe no código", "prazo": "",
     "atualizado_em": "2026-12-28", "tabela": "A classificar", "resumo_momento": "",
     "previsao_conclusao": {"data": "", "quem_estimou": ""}, "o_que_falta": []},
]}


if __name__ == "__main__":
    import sys
    import copy
    falhas = []

    def ok(nome, cond, det=""):
        if not cond:
            falhas.append(nome)
        print(("ok    " if cond else "FALHA ") + nome + (f"\n      {det}" if det and not cond else ""))

    hoje = date(2026, 12, 28)
    TOK = "github_pat_SEGREDO_123"
    ENV = {_rd.VAR_TOKEN: TOK}
    corpo_real = json.dumps(AMOSTRA_REAL, ensure_ascii=False).encode("utf-8")
    pedidos = []

    def gh(st, corpo=b"", explode=None):
        def req(url, cab):
            pedidos.append((url, dict(cab)))
            if explode:
                raise explode
            return st, corpo
        return req

    # ── a leitura, com o GitHub de mentira (só a rede é trocada) ──
    d, m = ler(env=ENV, req=gh(200, corpo_real))
    ok("leitura: 200 com o arquivo cru devolve as 4 linhas reais",
       d is not None and len(d["linhas"]) == 4 and m == "", m)
    url, cab = pedidos[-1]
    ok("leitura: o caminho é fila/fila.json no repositório do retrato, pela API do retrato_diario",
       url == f"{_rd.API}/repos/{_rd.REPO_PADRAO}/contents/fila/fila.json", url)
    ok("leitura: o token vai SÓ no cabeçalho, nunca na URL",
       cab.get("Authorization") == f"Bearer {TOK}" and TOK not in url)
    env_b64 = json.dumps({"content": base64.b64encode(corpo_real).decode()}).encode()
    d2, _ = ler(env=ENV, req=gh(200, env_b64))
    ok("leitura: o envelope da API (content em base64) também é lido",
       d2 is not None and d2["linhas"][2]["demanda"].startswith("Lentidão do Estoque"))
    casos = {"sem token": ler(env={}, req=gh(200, corpo_real)),
             "404": ler(env=ENV, req=gh(404, b'{"message":"Not Found"}')),
             "401": ler(env=ENV, req=gh(401, ('{"message":"Bad credentials ' + TOK + '"}').encode())),
             "500": ler(env=ENV, req=gh(500, TOK.encode())),
             "rede": ler(env=ENV, req=gh(0, explode=ConnectionError("x " + TOK))),
             "lixo": ler(env=ENV, req=gh(200, b"<html>" + TOK.encode())),
             "sem linhas": ler(env=ENV, req=gh(200, b'{"versao":1}'))}
    ok("leitura: toda falha devolve (None, motivo) e não levanta",
       all(v[0] is None and v[1] for v in casos.values()), str(casos))
    ok("leitura: nenhum motivo de falha leva o token (nem o eco do GitHub)",
       not any(TOK in v[1] for v in casos.values()), str(casos))
    ok("leitura: sem token não chama a rede e diz qual variável falta",
       _rd.VAR_TOKEN in casos["sem token"][1])
    ok("leitura: 404 diz que o arquivo ainda não existe (o aviso honesto da tela)",
       "ainda não existe" in casos["404"][1])

    # ── a classificação, pela CADEIA: ler → normalizar → classificar ──
    linhas = normalizar(d)
    cl = classificar(linhas, hoje)
    nomes = lambda ls: [l["demanda"][:12] for l in ls]
    ok("parado com você: as 3 «Esperando você», a de prazo na frente",
       nomes(cl["parado"]) == ["Shopee volta", "DRE 4: real ", "Agendador do"], nomes(cl["parado"]))
    ok("parado com você: a do prazo 31/12 (3 dias) conta como «vence em até 3 dias»",
       cl["parado_vence"] == 1, cl["parado_vence"])
    ok("cartões: Urgente conta a do Estoque; Importante NÃO conta a DRE (está com você)",
       len(cl["cartoes"]["Urgente e importante"]) == 1 and len(cl["cartoes"]["Importante"]) == 0
       and len(cl["cartoes"]["Somente fila"]) == 0)
    ok("em desenvolvimento: etapa 1 a 4 — DRE e Estoque, e não as tarefas sem etapa",
       nomes(cl["desenvolvimento"]) == ["DRE 4: real ", "Lentidão do "], nomes(cl["desenvolvimento"]))
    ok("etapa: «1 Escopo» → 1, «5 No ar» → 5, vazia → sem barra",
       numero_da_etapa("1 Escopo") == 1 and numero_da_etapa("5 No ar") == 5
       and numero_da_etapa("") is None and barra_html("").count("display:inline-block") == 0)
    ok("o que falta: a lista do JSON vira ▶ e ○, na ordem",
       linhas[2]["passos"][:2] == [("fazendo", "Cronômetro no log (sobe hoje às 19:05)"),
                                    ("falta", "Um dia de medição")])
    ok("o que falta: o texto da planilha (✔/▶/○ e \\n) também é lido",
       _passos("✔ Escopo\n▶ Código\n○ Subida") ==
       [("feito", "Escopo"), ("fazendo", "Código"), ("falta", "Subida")])

    # rodapé: subiu (etapa 5, atualizado nos 7 dias) e parado externo
    extra = copy.deepcopy(AMOSTRA_REAL)
    extra["linhas"] += [
        dict(extra["linhas"][2], demanda="Subiu ontem + (PR #377)", etapa="5 No ar",
             situacao="Subiu", atualizado_em="2026-12-27"),
        dict(extra["linhas"][2], demanda="Subiu há 10 dias", etapa="5 No ar",
             situacao="Subiu", atualizado_em="2026-12-18"),
        dict(extra["linhas"][2], demanda="Itaú: extrato ↔ conciliação", etapa="2 Desenvolvimento",
             situacao="Parado externo", com_quem="Itaú", travado_em="Esperando o banco"),
    ]
    cl2 = classificar(normalizar(extra), hoje)
    ok("subiu nos últimos 7 dias: entra a de ontem e não a de 10 dias atrás",
       nomes(cl2["subiu"]) == ["Subiu ontem "], nomes(cl2["subiu"]))
    ok("a janela do rodapé é a do layout aprovado: 7 dias, e o prazo vermelho a 3",
       DIAS_SUBIU == 7 and DIAS_ALERTA == 3 and MOSTRAR_PARADO == 5)
    ok("parado fora daqui: «Parado externo», e ela sai do «Em desenvolvimento»",
       nomes(cl2["fora"]) == ["Itaú: extrat"]
       and "Itaú: extrat" not in nomes(cl2["desenvolvimento"]))

    # ── filtro com o nome real (regra 13): «+ ( ) ↔» é texto, não padrão ──
    dev = cl["desenvolvimento"]
    ok("filtro por área «Operacional (Gestão) 3» acha a linha (parênteses não viram padrão)",
       nomes(filtrar(dev, area="Operacional (Gestão) 3")) == ["Lentidão do "])
    ok("filtro por tabela e área juntos, e vazio = todas",
       filtrar(dev, "Importante", "Financeiro")[0]["demanda"].startswith("DRE")
       and len(filtrar(dev)) == 2 and filtrar(dev, "Importante", "Dono") == [])
    ok("opções do filtro saem do dado, na ordem, sem repetir",
       opcoes(dev, "com_quem") == ["Financeiro", "Operacional (Gestão) 3"])

    # ── o HTML ──
    h_dev = desenvolvimento_html(dev, hoje)
    ok("desenvolvimento: «×», «↔», «+» e «»» saem escapados e inteiros",
       "real × previsto × ano anterior" in h_dev and "Saída↔Entrada" in h_dev
       and "+ erro da coluna «NF dev.»" in h_dev)
    ok("desenvolvimento: a linha que trava no dono tem o resumo em vermelho; a outra, não",
       h_dev.split("Pronta e conferida")[0].rsplit("<div", 1)[1].count(VERMELHO) == 1
       and VERMELHO not in h_dev.split("O cronômetro que mede")[0].rsplit("<div", 1)[1])
    ok("desenvolvimento: cada linha é <details> com a seta ▸ e abre previsão e «O que falta»",
       h_dev.count('<details class="dem-linha"') == 2 and h_dev.count("▸") == 2
       and "Previsão de conclusão:" in h_dev and "Sem previsão ainda" in h_dev
       and "Um dia de medição" in h_dev)
    ok("nenhum link na página: nada de <a, href nem target (regra 12)",
       not any(x in (h_dev + parado_html(cl["parado"], hoje) + cartoes_html(cl))
               for x in ("<a ", "href=", "target=")))
    hostil = dict(extra["linhas"][2], demanda='<script>alert(1)</script> "x" & y',
                  resumo_momento="<img src=x onerror=1>")
    h_h = desenvolvimento_html(normalizar({"linhas": [hostil]}), hoje)
    ok("texto do dado é escapado (nada de tag vinda da planilha)",
       "<script>" not in h_h and "<img" not in h_h and "&lt;script&gt;" in h_h)
    ok("o HTML não tem linha em branco nem quebra de linha (o markdown fecharia o bloco)",
       all("\n" not in x for x in (h_dev, parado_html(cl["parado"], hoje), cartoes_html(cl),
                                    rodape_html(cl2["subiu"], "", True))))
    ok("prazo: 31/12 a 3 dias sai vermelho; sem prazo diz «Sem prazo»",
       VERMELHO in prazo_html(linhas[0], hoje) and "Em 3 dias" in prazo_html(linhas[0], hoje)
       and "Sem prazo" in prazo_html(linhas[1], hoje))
    ok("cartões: «Parado com você» com 3 e «1 vence em até 3 dias»",
       ">3</div>" in cartoes_html(cl) and "1 vence em até 3 dias" in cartoes_html(cl))
    ok("todo texto começa com maiúscula, inclusive o que veio minúsculo",
       maiuscula("cronômetro no log") == "Cronômetro no log" and maiuscula("") == "")

    # ── «Ver todos»: 21 parados, como a aba «Com você» de 28/12 ──
    muitos = copy.deepcopy(AMOSTRA_REAL)
    muitos["linhas"] = [dict(AMOSTRA_REAL["linhas"][3], demanda=f"Tarefa {i} 🙂 + ({i})",
                             prazo=("" if i % 3 else f"2026-12-{29 + i % 3:02d}"))
                        for i in range(21)]
    clm = classificar(normalizar(muitos), hoje)
    hp = parado_html(clm["parado"], hoje)
    ok("parado com você: 21 itens mostram 5 e um «Ver todos (21)» com os outros 16",
       len(clm["parado"]) == 21 and hp.count("<tr><td>") == 21
       and hp.split("<details")[0].count("<tr><td>") == 5 and "Ver todos (21)" in hp)
    ok("parado com você: os com prazo vêm antes dos sem prazo",
       all(l["prazo_data"] is not None for l in clm["parado"][:7])
       and clm["parado"][-1]["prazo_data"] is None)
    ok("datas: «30/12/2026», «30/12» e ISO com hora são lidas; lixo vira None",
       data_de("30/12/2026") == date(2026, 12, 30) and data_de("2026-12-30T10:00:00") == date(2026, 12, 30)
       and data_de("31/02/2026") is None and data_de("amanhã") is None and data_de(None) is None)
    ok("normalizar: linha sem demanda é descartada; campo dict não vira texto",
       len(normalizar({"linhas": [{"demanda": ""}, {"demanda": "A", "tabela": {"x": 1}}]})) == 1
       and normalizar({"linhas": [{"demanda": "A", "tabela": {"x": 1}}]})[0]["tabela"] == "")

    # ── rede no desenho: a tela SÓ lê pelo cache (60 s) ──
    # Por AST, no arquivo da tela (sem importar o Streamlit): `ler` só pode
    # ser chamado dentro de `_ler_com_cache`, e ela tem de ter o
    # `@st.cache_data(ttl=...)`. Sem isto, cada tecla no filtro iria ao GitHub.
    import ast as _ast
    _arv = _ast.parse(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "demandas_tela.py"), encoding="utf-8").read())
    _fns = {f.name: f for f in _arv.body if isinstance(f, _ast.FunctionDef)}
    _quem_le = sorted({fn.name for fn in _fns.values() for c in _ast.walk(fn)
                       if isinstance(c, _ast.Call) and isinstance(c.func, _ast.Attribute)
                       and c.func.attr == "ler"})
    _cache = _fns.get("_ler_com_cache")
    _deco = [_ast.unparse(d) for d in (_cache.decorator_list if _cache else [])]
    ok("a tela lê o GitHub SÓ dentro de `_ler_com_cache`, e ela tem cache com ttl",
       _quem_le == ["_ler_com_cache"] and any("cache_data" in d and "ttl" in d for d in _deco),
       f"quem chama ler: {_quem_le}; decoradores: {_deco}")
    # «NA HORA» (dono, 30/12): o Estagiário grava a cada mudança, e o cache
    # é de 60 s — nem 5 min (o dono olhando dado velho), nem 0 (rede por tecla).
    _cache_s = [n.value.value for n in _arv.body if isinstance(n, _ast.Assign)
                and any(getattr(t, "id", "") == "CACHE_S" for t in n.targets)
                and isinstance(n.value, _ast.Constant)]
    ok("o cache da página é de 60 s e o ttl usa CACHE_S", _cache_s == [60]
       and any("ttl=CACHE_S" in d for d in _deco), f"CACHE_S={_cache_s}; decoradores: {_deco}")
    _pag = _fns.get("pagina")
    _chama = {c.func.id for c in _ast.walk(_pag) if isinstance(c, _ast.Call)
              and isinstance(c.func, _ast.Name)} if _pag else set()
    ok("a página chama `_ler_com_cache` dentro de um try (a falha não derruba a tela)",
       _pag is not None and "_ler_com_cache" in _chama and any(
           isinstance(t, _ast.Try) and any(isinstance(c, _ast.Call) and isinstance(c.func, _ast.Name)
                                           and c.func.id == "_ler_com_cache" for c in _ast.walk(t))
           for t in _ast.walk(_pag)))

    print(f"\nfalhas: {len(falhas)}")
    sys.exit(1 if falhas else 0)
