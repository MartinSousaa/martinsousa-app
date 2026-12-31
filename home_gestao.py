"""home_gestao.py — A primeira tela da Gestão: o mês contra o que ele precisa ser.

A FORMA
-------
Sete indicadores, e todos fazem a mesma pergunta: **o realizado contra o
necessário**. Isso não é gráfico de série — é medida única contra alvo. A forma
certa é a barra com marcador, que é exatamente o que o Painel de Metas já usa
para ociosidade e pontuação. Quem abre esta tela já sabe ler essa barra.

Nada aqui é gráfico de linha, pizza ou barra empilhada: não há série temporal
nem composição para mostrar. Uma pizza de seis fatias responderia pior a única
pergunta que a tela tem.

COR NUNCA SOZINHA
-----------------
As três cores são estado, não identidade: verde acima do necessário, amarelo a
menos de 8% dele, vermelho abaixo. Toda barra carrega o veredito **escrito** ao
lado — quem não distingue as cores lê a frase. O vermelho do Studio tem 2,79:1
de contraste no fundo escuro, abaixo dos 3:1: é por isso que o texto nunca
depende dele, e o selo do ritmo é preenchido com tinta escura por cima.

O PONTO DE EQUILÍBRIO VEM PRIMEIRO
----------------------------------
Foi decisão do gestor: "meta de faturamento é secundário, o principal é
alcançarmos o ponto de equilíbrio". Por isso o faturamento ocupa a tela inteira
no topo, com as DUAS linhas — Operacional (a operação se paga) e Não
operacional (a operação se paga E as parcelas do PRONAMP saem) —, a meta do
mês e o ritmo do dia; os outros seis vêm embaixo, em cartões menores.

O QUE NÃO ENTRA AQUI
--------------------
O desempenho por canal de venda viveu um tempo embaixo dos cartões e saiu por
decisão do gestor: "não é tão importante para estar na aba de resumo". Está
inteiro em `operacional_gestao.py`, esperando a aba dele. Esta tela responde
uma pergunta só — o mês está onde precisa estar? —, e o que não responde essa
pergunta cobra o preço de quem abre para decidir em dez segundos.

UMA PROJEÇÃO SÓ
---------------
Tudo que a tela chama de projeção sai do mesmo lugar: o ritmo médio dos dias
já corridos, esticado até o fim do mês. Duas projeções discordando na mesma
tela não informam — escolhem pelo gestor, e escondem qual método escolheu.

OS NÚMEROS DESTA TELA SÃO DE EXEMPLO
------------------------------------
`EXEMPLO` é um dicionário de valores fictícios, marcado como tal na tela. Ele
existe para o layout ser aprovado antes de haver de onde ler os dados reais —
LPV, UC e os lucros dependem de campos que ainda são preenchidos à mão durante a
venda. Trocar a fonte é trocar o dicionário por uma leitura; a tela não muda.
"""

import calendar
from datetime import datetime

import streamlit as st

import rotulos as _rot

_MESES_HOME = ("janeiro", "fevereiro", "março", "abril", "maio", "junho",
               "julho", "agosto", "setembro", "outubro", "novembro",
               "dezembro")

# Estado, não identidade. As três nunca aparecem lado a lado disputando
# significado: cada barra mostra uma só, e sempre com a frase ao lado.
VERDE = "#1BAF7A"
AMARELO = "#EDA100"
VERMELHO = "#E34948"


def _brl(v, casas=2):
    return "R$ " + f"{float(v):,.{casas}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def _num(v, casas=2, sufixo=""):
    return f"{float(v):,.{casas}f}".replace(",", "§").replace(".", ",").replace("§", ".") + sufixo


# ── Dados de exemplo ─────────────────────────────────────────────────────────
# Setembro de 2026, dia 14. Números fictícios, coerentes entre si: a projeção
# sai da curva medida em três anos (financeiro_historico) e as duas linhas de
# equilíbrio saem da margem medida em 17.793 vendas (financeiro_equilibrio).
EXEMPLO = {
    "dia": 14, "mes": 9, "ano": 2026,
    "faturamento": {
        "realizado": 148_320.00,
        # A meta ILUSTRADA e a conta de verdade, com os numeros de
        # jun-ago/2026: R$ 170.000 de meta de gastos divididos pelos 65,2%
        # que sobram depois de comissao, frete, NF e devolucao. Exemplo com
        # numero redondo inventado ensinaria a conta errada a quem abre o
        # arquivo para entender a tela.
        "meta_de_gastos": 170_000.00,
        "taxa_de_entrada": 0.6524,
        "meta": round(170_000.00 / 0.6524, 2),
        "descontos": [
            {"nome": "comissão", "valor": 127_512.06, "pct": 16.4},
            {"nome": "frete", "valor": 60_045.61, "pct": 7.7},
            {"nome": "NF / imposto", "valor": 60_879.32, "pct": 7.8},
            {"nome": "devoluções", "valor": 21_471.76, "pct": 2.8},
        ],
        "operacional": 131_918.00, "nao_operacional": 183_940.00,
    },
    # Três por linha: bruto em cima, líquido embaixo, e cada valor em R$ ao
    # lado da sua própria margem em %. O mesmo fato lido nas duas unidades —
    # por isso o R$ aqui é a margem vezes o faturado, e a conferência trava
    # os dois juntos: se um dia discordarem, a tela mente em dois cartões
    # vizinhos.
    "cards": [
        {"rotulo": "Lucro bruto", "sub": "no mês",
         "realizado": 102_340.80, "necessario": 94_924.80, "fmt": "brl0",
         "maior_melhor": True, "acumula": True},
        {"rotulo": "Margem bruta", "sub": "sobre o faturado",
         "realizado": 69.0, "necessario": 64.0, "fmt": "pct",
         "maior_melhor": True, "acumula": False},
        {"rotulo": "LPV", "sub": "lucro por venda",
         "realizado": 19.86, "necessario": 17.50, "fmt": "brl",
         "maior_melhor": True, "acumula": False},
        {"rotulo": "Lucro líquido", "sub": "no mês",
         "realizado": 41_974.56, "necessario": 35_596.80, "fmt": "brl0",
         "maior_melhor": True, "acumula": True},
        {"rotulo": "Margem líquida", "sub": "sobre o faturado",
         "realizado": 28.3, "necessario": 24.0, "fmt": "pct",
         "maior_melhor": True, "acumula": False},
        {"rotulo": "UC", "sub": "unidade de contribuição, média por venda",
         "realizado": 1.8, "necessario": 1.5, "fmt": "razao",
         "maior_melhor": True, "acumula": False},
    ],
}


def _fmt(valor, como):
    if como == "razao":
        # Unidade de contribuicao e quantas unidades saem por venda: le-se
        # "1,8 para 1", nao um valor em real.
        return _num(valor, 1) + "/1"
    if como == "pct":
        return _num(valor, 1, "%")
    if como == "brl0":
        return _brl(valor, 0)
    return _brl(valor)


# Quanto do faturamento pode virar devolução antes de virar problema. É TETO,
# não meta: o cartão fica vermelho quando PASSA disto. Em jan–ago/2026 o real
# foi 2,54% (R$ 46.989,61 de R$ 1.852.806,88).
TETO_DEVOLUCAO_PCT = 3.0


def ritmo(d):
    """Meta gradual e ritmo médio: o mês repartido pelos dias que já passaram.

    Devolve (alvo_ate_hoje, por_dia, projecao, dia, dias).

    A meta se reparte em partes iguais pelos dias CORRIDOS — é o dia do
    calendário que faz o cheque vencer, não o dia útil. A curva de venda não é
    reta (o mês tem picos), mas fingir uma curva sem ter a medida seria pior
    que a reta honesta: quando `financeiro_historico` entregar a curva medida,
    troca-se esta função e a tela não muda.

    A projeção é o ritmo médio vezes os dias do mês — UM método só, porque
    duas projeções discordando na mesma tela não informam, escolhem por você.
    """
    import equilibrio_caixa as _ec
    f = d["faturamento"]
    dias = int(d.get("dias_mes") or calendar.monthrange(d["ano"], d["mes"])[1])
    dia = min(max(int(d["dia"]), 1), dias)
    # A FRAÇÃO INCLUI A HORA DE HOJE — pedido do dono: "22 dias fechados e
    # mais 17h do dia de hoje". Cobrar o dia inteiro assim que ele começa
    # fazia a tela dizer que a manhã estava atrasada todo santo dia; às 9h
    # do dia 1º ela já cobrava um dia de faturamento que não teve como
    # acontecer. `agora` chega de fora nos testes; na tela é o relógio.
    fracao = _ec.fracao_do_mes(d.get("agora"), dias)
    if not fracao:                       # primeiro instante do mês
        fracao = dia / dias
    alvo = f.get("meta", 0.0) * fracao
    por_dia = f["realizado"] / dia
    return alvo, por_dia, f["realizado"] / fracao, dia, dias


# ── Home de 19/10 (layout aprovado): chance, dia do alvo e plataformas ─────
DIAS_MINIMOS_PARA_CHANCE = 5


def dia_do_alvo(alvo, real, por_dia, dias):
    """Em que dia o faturamento chega em `alvo` no ritmo de hoje. Pura.

    "Atingido" quando já chegou; "Não chega no mês" quando o ritmo não
    alcança; "—" sem alvo ou sem ritmo. É a mesma conta para o equilíbrio da
    meta e para o equilíbrio real — uma regra, as duas caixas.
    """
    alvo, real = float(alvo or 0.0), float(real or 0.0)
    if not alvo:
        return "—"
    if real >= alvo:
        return "Atingido"
    if not por_dia or por_dia <= 0:
        return "—"
    d = int(-(-alvo // por_dia))
    return f"Dia {d}" if d <= dias else "Não chega no mês"


def chance_de_chegar(real, alvo, por_dia, serie, dia, dias, fracao):
    """(texto, pct ou None, supera) — a chance de o mês chegar em `alvo`. Pura.

    Dono, 19/10: "% de chance de alcançar ou se irá superar", pela variação
    do faturamento dia a dia. A média é o ritmo da projeção (`ritmo`), para a
    tela não ter dois; a oscilação é o desvio dos DIAS FECHADOS (`serie`, o
    líquido de cada dia do Bling). Faturamento do resto do mês ~ normal com
    média `por_dia × n` e desvio `σ × √n`, n = dias que faltam.

    Projeção já acima do alvo: "Vai superar em R$ X", sem porcentagem.
    Menos de `DIAS_MINIMOS_PARA_CHANCE` dias fechados: a chance não sai —
    três dias não medem oscilação nenhuma.
    """
    import math
    alvo, real = float(alvo or 0.0), float(real or 0.0)
    if not alvo:
        return "", None, False
    proj = real / fracao if fracao else real
    if proj >= alvo:
        return f"Vai superar em {_brl(proj - alvo, 0)}", None, True
    valores = [float(v) for v in (serie or [])][:max(int(dia) - 1, 0)]
    if len(valores) < DIAS_MINIMOS_PARA_CHANCE:
        return "Poucos dias fechados para medir a chance", None, False
    media = sum(valores) / len(valores)
    sigma = math.sqrt(sum((v - media) ** 2 for v in valores) / len(valores))
    n = max(dias - fracao * dias, 0.0)
    if n <= 0 or sigma <= 0:
        return "", (100.0 if proj >= alvo else 0.0), False
    z = (alvo - real - por_dia * n) / (sigma * math.sqrt(n))
    pct = round((1 - 0.5 * (1 + math.erf(z / math.sqrt(2)))) * 100)
    return f"{pct}% de chance de chegar", float(pct), False


def serie_do_mes(por_dia, ano, mes, dias):
    """[líquido do dia 1, do dia 2, …] a partir do `por_dia` do Bling. Pura.

    Dia sem venda entra como ZERO — ele aconteceu, e não vender também é
    oscilação. As duas contas do Bling chegam somadas.
    """
    return [float((por_dia or {}).get(f"{int(ano):04d}-{int(mes):02d}-{d:02d}", 0.0))
            for d in range(1, int(dias) + 1)]


PLATAFORMA_POR_NOME = (("MERCADO", "Mercado Livre"), ("ML", "Mercado Livre"),
               ("SHOPEE", "Shopee"), ("SHEIN", "Shein"),
               ("TIKTOK", "TikTok Shop"), ("TIK TOK", "TikTok Shop"))


def plataforma_do_canal(nome):
    """"ML1", "Mercado Livre 2", "SHOPEE 1" → a plataforma. Pura.

    "ML" só vale como começo de palavra seguido de número ou fim ("ML1",
    "ML 2"), para não pegar um canal que apenas contenha as duas letras.
    """
    import re
    k = str(nome or "").upper().strip()
    for chave, plat in PLATAFORMA_POR_NOME:
        if chave == "ML":
            if re.match(r"^ML(\s*\d+|$|\b)", k):
                return plat
        elif chave in k:
            return plat
    return str(nome or "Sem loja").strip() or "Sem loja"


def faturamento_por_plataforma(total):
    """[(plataforma, valor, [(canal, valor), …])], do maior para o menor. Pura.

    `total` é o que `bling_api.faturamento_do_mes_total` devolve: cada conta
    com `por_loja` e `nomes_loja`. O valor é LÍQUIDO de cancelado — o mesmo
    do número grande da Home, para as porcentagens fecharem em 100%.
    """
    import bling_api as _bl
    plats = {}
    for _conta, res in ((total or {}).get("por_conta") or {}).items():
        nomes = res.get("nomes_loja") or {}
        for lid, d in (res.get("por_loja") or {}).items():
            canal = _bl.nome_do_canal(nomes, lid)
            v = float(d.get("total") or 0.0) - float(d.get("cancelado") or 0.0)
            if not v:
                continue
            p = plats.setdefault(plataforma_do_canal(canal), {})
            p[canal] = p.get(canal, 0.0) + v
    fora = [(plat, round(sum(c.values()), 2),
             sorted(((k, round(v, 2)) for k, v in c.items()), key=lambda t: -t[1]))
            for plat, c in plats.items()]
    return sorted(fora, key=lambda t: -t[1])


def projetar(valor, dia, dias, acumula):
    """Onde este indicador fecha o mês se o ritmo de hoje se mantiver.

    Quem ACUMULA (lucro em R$) se estica pelos dias que faltam. Quem já é
    média (margem, LPV, UC) fecha onde está: esticar uma razão pelo tempo
    daria um número sem significado.
    """
    return valor / dia * dias if acumula else valor


def _de_onde_vem_a_meta(f):
    """A conta da meta, escrita ao lado dela.

    Numero sem origem e numero que ninguem confere — e esta meta ja esteve
    errada por meses (R$ 34.865 num mes de R$ 270 mil) sem ninguem saber de
    onde ela saia. Agora a frase diz: meta de gastos / o que cai na conta.
    """
    gastos = f.get("meta_de_gastos") or 0.0
    taxa = f.get("taxa_de_entrada")
    if not gastos or not taxa:
        return ""
    return (f' <span style="opacity:.8;">= meta de gastos '
            f'{_brl(gastos, 0)} ÷ {taxa * 100:.1f}% que cai na conta</span>')


# ── A PALETA DA HOME (layout aprovado em 05/10) ─────────────────────────────
# Só a Home usa. Os nomes viram cor tanto em f-string quanto em texto comum
# (`_pintado`, logo abaixo). O FUNDO é o cinza do Studio (`--ms-fundo`,
# app.py:70): o azul-escuro do layout foi trocado pelo dono em 05/10 — "o
# fundo cinza ficará melhor". Os cartões são um tom abaixo dele.
FUNDO, CARTAO, BORDA, TILE = "#3c3c3c", "#333333", "#4a4a4a", "#2c2c2c"
TEXTO, SEC = "#E8EAED", "#9AA3AE"
VERDE, AMBAR, AZUL, VERMELHO = "#4CC38A", "#E0A13A", "#7FB8F0", "#E5534B"
# O equilíbrio real no gráfico (15/10): uma cor que não é a da projeção.
LILAS = "#B9A2FF"
_PALETA = {"FUNDO": FUNDO, "CARTAO": CARTAO, "BORDA": BORDA, "TILE": TILE,
           "TEXTO": TEXTO, "SEC": SEC, "VERDE": VERDE, "AMBAR": AMBAR,
           "AZUL": AZUL, "VERMELHO": VERMELHO}


def _pintado(fn):
    """O HTML do quadro com a paleta da Home no lugar dos nomes `{COR}`."""
    import functools

    @functools.wraps(fn)
    def _f(*a, **k):
        h = fn(*a, **k)
        for nome, cor in _PALETA.items():
            h = h.replace("{" + nome + "}", cor)
        return h
    return _f


def rotulo_da_linha(nome, alvo, real):
    """"Ponto de equilíbrio R$ 201.990 · falta R$ 57.908" — ou "· atingido". Pura."""
    falta = float(alvo or 0) - float(real or 0)
    resto = f"falta {_brl(falta, 0)}" if falta > 0 else "atingido"
    return f"{nome} {_brl(alvo, 0)} · {resto}"


def _espalhar(ys, folga=17.0):
    """As alturas dos nomes, afastadas `folga` px sem trocar a ordem. Pura.

    Equilíbrio, equilíbrio real e meta costumam estar a poucos reais um do
    outro — no gráfico, a 4 px. Sem afastar, os três nomes viram um borrão.
    """
    ordem = sorted(range(len(ys)), key=lambda i: ys[i])
    fora = list(ys)
    for k in range(1, len(ordem)):
        if fora[ordem[k]] - fora[ordem[k - 1]] < folga:
            fora[ordem[k]] = fora[ordem[k - 1]] + folga
    return fora


@_pintado
def _html_faturamento(d):
    """O balanço mensal do layout aprovado (05/10): número, curva e faltas.

    A curva vai do dia 1º até hoje (realizado) e daí até o fim do mês no
    ritmo médio (projeção, tracejada), cortada pela linha do ponto de
    equilíbrio e pela da meta. Embaixo, as três perguntas do dono: quanto
    falta para o equilíbrio, em que dia ele chega no ritmo de hoje, e quanto
    falta para a meta. As contas são as de `ritmo` — um método só.
    """
    f = d["faturamento"]
    alvo, _por_dia_cru, proj, dia, dias = ritmo(d)
    # UM RITMO SÓ NA TELA: o mesmo da projeção (com a hora de hoje), e não
    # realizado ÷ dia cheio. Com dois, às 8h do dia 5 a tela dizia "fecha
    # acima do equilíbrio" e, ao lado, "não chega no mês" (revisão de 05/10).
    por_dia = proj / dias if dias else 0.0
    real = float(f.get("realizado") or 0.0)
    meta = float(f.get("meta") or 0.0)
    eq = float(f.get("operacional") or 0.0)
    eq2 = float(f.get("nao_operacional") or 0.0)
    # O EQUILÍBRIO REAL NO GRÁFICO (layout de 13/10): a mesma conta do bloco
    # "Gastos reais" (`_linha_do_real`), ao lado da linha da meta.
    import equilibrio_caixa as _ec_g
    eq_real = float(_ec_g.ponto_de_equilibrio(
        f.get("comprometido"), (f.get("eq_conta") or {}).get("margem_bruta"))
        or 0.0) if f.get("comprometido") is not None else 0.0
    # SÓ OS GASTOS DE VERDADE (dono, 09/11): "a meta de faturamento que
    # tenho que preencher está ficando fora do que está sendo realizado (...)
    # deixar somente com base nos gastos atuais". Com o extrato do Inter em
    # tempo real, o equilíbrio REAL (gastos do mês ÷ lucro bruto) é a régua;
    # a meta digitada e o equilíbrio dela saem do gráfico e da tela.
    meta = eq = eq2 = 0.0
    teto = max(proj, real, eq_real, 1.0) * 1.08
    # A OPÇÃO C (dono, 15/10): as três linhas ficavam a poucos pixels uma da
    # outra, com os nomes por cima da projeção. Agora a faixa entre o
    # equilíbrio e a meta é sombreada, cada linha tem uma cor, e os nomes
    # moram numa coluna à esquerda (`LW`), afastados por `_espalhar`.
    # LW maior (20/10): o nome agora leva o valor e quanto falta.
    W, H, base, LW = 900.0, 190.0, 172.0, 335.0
    PW = W - LW

    def X(dd):
        return dd / dias * PW

    def Y(v):
        return base - v / teto * 150.0
    hx, hy = X(dia), Y(real)
    curva = (f'<path d="M0,{base:.1f} Q{hx * 0.6:.1f},{base - (base - hy) * 0.25:.1f} '
             f'{hx:.1f},{hy:.1f} L{hx:.1f},{base:.1f} Z" fill="{VERDE}" fill-opacity="0.18"/>'
             f'<path d="M0,{base:.1f} Q{hx * 0.6:.1f},{base - (base - hy) * 0.25:.1f} '
             f'{hx:.1f},{hy:.1f}" fill="none" stroke="{VERDE}" stroke-width="3" stroke-linecap="round"/>'
             f'<path d="M{hx:.1f},{hy:.1f} L{PW:.1f},{Y(proj):.1f}" fill="none" stroke="{VERDE}" '
             f'stroke-width="2" stroke-dasharray="5 7" stroke-opacity="0.7"/>'
             f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="5" fill="{VERDE}"/>')
    linhas, marcas = "", []
    if eq and meta > eq:
        linhas += (f'<rect x="0" y="{Y(meta):.1f}" width="{PW:.0f}" '
                   f'height="{Y(eq) - Y(meta):.1f}" fill="{AMBAR}" fill-opacity="0.10"/>')
    if eq:
        linhas += (f'<line x1="0" y1="{Y(eq):.1f}" x2="{PW:.0f}" y2="{Y(eq):.1f}" '
                   f'stroke="{AMBAR}" stroke-width="1.5"/>')
        marcas.append((Y(eq), "Ponto de equilíbrio", AMBAR, eq))
    if eq_real:
        linhas += (f'<line x1="0" y1="{Y(eq_real):.1f}" x2="{PW:.0f}" y2="{Y(eq_real):.1f}" '
                   f'stroke="{LILAS}" stroke-width="1.5" stroke-dasharray="1 4" '
                   f'stroke-linecap="round"/>')
        marcas.append((Y(eq_real), "Equilíbrio real", LILAS, eq_real))
    if meta:
        linhas += (f'<line x1="0" y1="{Y(meta):.1f}" x2="{PW:.0f}" y2="{Y(meta):.1f}" '
                   f'stroke="{AZUL}" stroke-width="1.5"/>')
        marcas.append((Y(meta), "Meta do mês", AZUL, meta))
    _ys = _espalhar([m[0] for m in marcas])
    # O VALOR DE CADA ALVO E QUANTO FALTA (dono, 20/10: "preciso ver os
    # valores para atingir cada meta"). Desfaz o "só o nome" de 19/10.
    rotulos = "".join(
        f'<text x="{LW - 10:.0f}" y="{y + 4:.1f}" fill="{c}" font-size="11.5" '
        f'font-weight="700" text-anchor="end">{rotulo_da_linha(t, v, real)}</text>'
        for (_, t, c, v), y in zip(marcas, _ys))
    svg = (f'<svg viewBox="0 0 {W:.0f} {H:.0f}" width="100%" height="{H:.0f}" '
           f'aria-label="Faturamento do mês contra equilíbrio e meta" '
           f'style="font-family:inherit;">' + rotulos
           + f'<g transform="translate({LW:.0f},0)">'
           f'<line x1="0" y1="{base}" x2="{PW:.0f}" y2="{base}" stroke="{BORDA}"/>'
           + linhas + curva +
           # O QUE É CADA TRAÇO (dono, 20/10).
           f'<text x="0" y="10" fill="{SEC}" font-size="10.5"><tspan fill="{VERDE}">━</tspan> faturado'
           f' &#160; <tspan fill="{VERDE}">┅</tspan> projeção no ritmo atual</text>' +
           f'<text x="{hx:.1f}" y="{H - 2:.0f}" fill="{SEC}" font-size="11" text-anchor="middle">Hoje</text>'
           f'<text x="{PW:.0f}" y="{H - 2:.0f}" fill="{SEC}" font-size="11" text-anchor="end">Dia {dias}</text>'
           '</g></svg>')
    # o selo: contra o ritmo da meta, quando há meta; sem meta, não há ritmo
    if meta:
        dif = real - alvo
        selo = (f'<span style="font-size:12px;font-weight:700;color:#0F2A1E;background:{VERDE};'
                f'padding:4px 10px;border-radius:999px;">▲ {_brl(dif, 0)} acima do ritmo</span>'
                if dif >= 0 else
                f'<span style="font-size:12px;font-weight:700;color:#fff;background:{VERMELHO};'
                f'padding:4px 10px;border-radius:999px;">▼ {_brl(-dif, 0)} abaixo do ritmo</span>')
    elif eq_real:
        dif = proj - eq_real
        selo = (f'<span style="font-size:12px;font-weight:700;color:#0F2A1E;background:{VERDE};'
                f'padding:4px 10px;border-radius:999px;">no ritmo fecha ▲ {_brl(dif, 0)} acima '
                f'do equilíbrio real</span>'
                if dif >= 0 else
                f'<span style="font-size:12px;font-weight:700;color:#fff;background:{VERMELHO};'
                f'padding:4px 10px;border-radius:999px;">no ritmo fecha ▼ {_brl(-dif, 0)} abaixo '
                f'do equilíbrio real</span>')
    else:
        selo = (f'<span style="font-size:12px;color:{SEC};">sem gastos do mês lidos — '
                f'sem equilíbrio real</span>')
    # OS TEXTOS DE CIMA SAÍRAM (dono, 19/10: "se já tiver em baixo tire de
    # cima"): o ritmo médio, o "fecha em" e os valores das linhas moram nos
    # cartões das duas caixas. Em cima ficam o número, o selo e o gráfico.
    return (
        '<div style="background:{CARTAO};border:1px solid {BORDA};'
        'border-radius:14px;padding:18px 22px;display:flex;flex-direction:column;gap:10px;flex:1;box-sizing:border-box;">'
        '<div><div style="font-size:12px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;'
        'color:{SEC};">Balanço mensal · faturamento em tempo real</div>'
        '<div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">'
        f'<span style="font-size:40px;font-weight:800;letter-spacing:-.02em;line-height:1.1;">{_brl(real, 0)}</span>'
        f'{selo}</div></div>'
        + svg
        + _linha_do_real(d, proj) +
        '</div>')


def _tile_caixa(rot, val, sub="", cor=None, chance=None):
    """O cartão das duas caixas: rótulo, valor, a conta embaixo e — no da
    falta — a barra da chance ou o "Vai superar"."""
    extra = ""
    if chance is not None:
        txt, pct, supera = chance
        c = VERDE if (supera or cor == VERDE) else (cor or AMBAR)
        if pct is not None:
            extra = (f'<div style="margin-top:6px;">{_bar(pct, c, 6)}</div>'
                     f'<div style="font-size:11px;font-weight:700;color:{c};margin-top:3px;">{txt}</div>')
        elif txt:
            extra = (f'<div style="font-size:11px;font-weight:700;margin-top:6px;'
                     f'color:{VERDE if supera else SEC};">{txt}</div>')
    return (f'<div style="background:{TILE};border-radius:10px;padding:9px 12px;">'
            f'<div style="font-size:11px;color:{SEC};">{rot}</div>'
            f'<div style="font-size:16px;font-weight:700;{"color:" + cor + ";" if cor else ""}">{val}</div>'
            + (f'<div style="font-size:10.5px;color:{SEC};margin-top:2px;">{sub}</div>' if sub else "")
            + extra + '</div>')


def _caixa(titulo, cor):
    return (f'<div style="border:1.5px solid {cor};border-radius:12px;'
            'padding:12px;display:flex;flex-direction:column;gap:8px;">'
            '<div style="font-size:11px;font-weight:700;letter-spacing:.08em;'
            f'text-transform:uppercase;color:{cor};">{titulo}</div>')


# `_bloco_faturamento` (a régua antiga) saiu em 05/10: o balanço mensal é
# `_html_faturamento`, o layout aprovado. Ninguém mais o chamava.


def _marcas_da_regua(x, op, cx, meta):
    """Os marcadores que existem — e só eles. [(posição, nome)].

    Sem custo fixo cadastrado não há ponto de equilíbrio, e a tela recebia
    `0.0` no lugar. Um marcador desenhado no zero não diz "não sei": diz que
    a operação se paga com R$ 0 faturado. Some o marcador, fica o aviso.
    """
    return [(x(v), nome) for v, nome in
            ((op, "Operacional"), (cx, "Não operacional"), (meta, "Meta"))
            if v]


def _rotulo(pos, texto):
    # NO FIM DA REGUA, CENTRAR TRANSBORDA O CARTAO. "▲ Meta" mora em ~95% e
    # metade dele cai fora da borda direita; no comeco acontece o espelho.
    desloc = "0" if pos <= 6 else ("-100%" if pos >= 94 else "-50%")
    return (f'<span style="position:absolute;left:{pos:.1f}%;'
            f'transform:translateX({desloc});font-size:9px;font-weight:700;'
            f'white-space:nowrap;color:var(--ms-texto);">▲ {texto}</span>')


def _rotulos(marcas, limiar=9.0):
    """Os rótulos da régua, e nenhum por cima do outro.

    O DEFEITO QUE ELE CORRIGE
    -------------------------
    Em 25/09 a tela imprimiu "▲ Nãopoperacionall" — "▲ Operacional" e "▲ Não
    operacional" no MESMO ponto, um sobre o outro, ilegíveis. Não era acaso:
    o equilíbrio Não operacional é `equilibrio(num_hoje + segunda_linha, m)`
    (`composicao.py:273`), então ele É o Operacional sempre que o mês não tem
    parcela de PRONAMP classificada. Ou seja, todo mês sem PRONAMP na conta
    cai aqui.

    Dois rótulos no mesmo lugar não informam nenhum dos dois — viram sujeira
    em cima do único gráfico da tela. Juntos numa frase só, informam os dois
    E dizem o fato novo: as duas linhas coincidem.

    `limiar` em 9% da largura porque perto também se toca: numa barra de
    1.600px isso são 144px, e "Não operacional" a 9px ocupa uns 110px.
    """
    grupos = []
    for pos, txt in sorted(marcas, key=lambda m: m[0]):
        if grupos and pos - grupos[-1][-1][0] <= limiar:
            grupos[-1].append((pos, txt))
        else:
            grupos.append([(pos, txt)])
    return "".join(
        _rotulo(sum(p for p, _ in g) / len(g), " = ".join(t for _, t in g))
        for g in grupos)


def _projecao_contra_a_meta(proj, meta, cor):
    """Quanto falta (ou sobra) para a meta, no ritmo de agora.

    A tela dizia onde o mês fecha — R$ 233.725 — e deixava a subtração para
    quem lê: "isso é acima ou abaixo da meta, e por quanto?". O número que
    decide é a DISTÂNCIA, e ele não estava escrito em lugar nenhum.
    """
    if not meta:
        return ""
    d = proj - meta
    return (f'<span style="display:block;font-size:10.5px;font-weight:700;'
            f'color:{cor};">{"▲" if d >= 0 else "▼"} {_brl(abs(d), 0)} '
            f'{"acima" if d >= 0 else "abaixo"} da meta</span>')


def _linha_do_equilibrio(d=None):
    """A conta do ponto de equilíbrio, com os números — ou o que falta.

    Dono, 07/10: "onde eu confiro exatamente o que está sendo considerado
    para esse valor?". Aqui, embaixo da barra: a meta, a margem e o período.
    """
    f = (d or {}).get("faturamento") or {}
    c = f.get("eq_conta") or {}
    meta = float(c.get("meta_gastos") or 0.0)
    mb = c.get("margem_bruta")
    if not meta:
        return ("Ponto de equilíbrio: cadastre a meta de gastos do mês em "
                "Financeiro › Meta de gastos — ele é a meta ÷ o lucro bruto "
                "médio dos 3 últimos meses")
    if not mb:
        return ("Ponto de equilíbrio: falta o lucro bruto dos meses fechados "
                "(BASE DE VENDAS)")
    _mb_txt = f"{float(mb):.1f}".replace(".", ",")
    # Texto curto (layout aprovado em 13/10); o valor do equilíbrio está no
    # gráfico, e o período no rodapé das fontes, no topo da Home.
    return f"Equilíbrio da meta: {_brl(meta, 0)} ÷ lucro bruto {_mb_txt}%"


def _linha_do_real(d, proj):
    """O bloco "Gastos reais" do balanço: o equilíbrio pelos gastos REAIS do
    mês contra o faturamento real.

    Dono, 10/10: embaixo do ponto de equilíbrio da meta, "a projeção com
    base nos gastos atuais, reais, e considerando o faturamento real". Era
    uma linha de 11px, e em 13/10 ele não a achava: virou bloco, com os
    tiles do mesmo tamanho dos de cima (layout aprovado em 13/10, textos
    curtos). A conta é a do acompanhamento da Meta de gastos
    (`equilibrio_caixa.acompanhamento`): comprometido ÷ lucro bruto médio.
    O comprometido é o `total` do quadro de gastos desta mesma tela — o que
    já saiu mais o que está provisionado (`previsto.combinar`) —, e o "fecha
    em" é a projeção do balanço (`ritmo`), para a tela não ter duas.
    """
    import equilibrio_caixa as _ec
    f = (d or {}).get("faturamento") or {}
    comp = f.get("comprometido")
    mb = (f.get("eq_conta") or {}).get("margem_bruta")
    caixa = _caixa("Real · pelos gastos do mês", VERDE)
    if comp is None:
        return (caixa + f'<div style="font-size:12px;color:{SEC};">Não '
                'consegui ler os gastos do mês</div></div>')
    eq_real = _ec.ponto_de_equilibrio(comp, mb)
    if not eq_real:
        return (caixa + f'<div style="font-size:12px;color:{SEC};">'
                + ("Nenhum gasto do mês lido ainda" if not comp else
                   "Falta o lucro bruto dos meses fechados (BASE DE VENDAS)")
                + '</div></div>')
    _mb_txt = f"{float(mb):.1f}".replace(".", ",")
    real = float(f.get("realizado") or 0.0)
    if (d or {}).get("ano") and f.get("realizado") is not None:
        _, _, _, dia, dias = ritmo(d)
        por_dia = float(proj or 0.0) / dias if dias else 0.0
        fracao = _ec.fracao_do_mes(d.get("agora"), dias) or (dia / dias)
        ch = chance_de_chegar(real, eq_real, por_dia, f.get("serie"), dia, dias, fracao)
    else:                     # sem o mês não há ritmo: os cartões sem o dia
        dia, dias, por_dia, ch = 1, 1, 0.0, None
    return (caixa
            + '<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;">'
            + _tile_caixa("Gastos do mês", _brl(comp, 0),
                          "Já gasto + provisionado (cheques, boletos, fixos)")
            + _tile_caixa("Equilíbrio no ritmo atual", dia_do_alvo(eq_real, real, por_dia, dias),
                          f"Equilíbrio real: {_brl(eq_real, 0)} (gastos ÷ lucro bruto {_mb_txt}%)")
            + _tile_caixa("Falta para o equilíbrio real", _brl(max(eq_real - real, 0.0), 0),
                          f"Faturado até hoje {_brl(real, 0)}", VERDE, ch)
            + '</div></div>')


def _marcador(pos):
    return (f'<div style="position:absolute;top:-6px;bottom:-6px;'
            f'left:{pos:.1f}%;width:3px;margin-left:-1.5px;border-radius:2px;'
            f'background:var(--ms-texto);"></div>')


def atingiu(c):
    """Bateu o necessário? A direção é do cartão, não da tela."""
    r, n = float(c["realizado"]), float(c["necessario"])
    return r >= n if c["maior_melhor"] else r <= n


def _card_sem_regua(c, dia=1, dias=1):
    """O cartão de quem ainda não tem meta: só o número, a origem e a projeção.

    `estimado` marca o que foi CALCULADO a partir do faturamento de agora e da
    margem dos meses fechados, em vez de medido. Número que parece medido e
    não é, é o que faz decisão errada — e aqui ele aparece com a palavra
    "estimado" do lado, não escondido numa legenda.
    """
    r = float(c["realizado"])
    fecha = projetar(r, dia, dias, c.get("acumula", False))
    selo = ""
    if c.get("estimado"):
        selo = ('<span style="font-size:9px;font-weight:700;'
                'color:var(--ms-texto-sec);border:1px solid '
                'var(--ms-metric-bd);border-radius:4px;padding:1px 4px;'
                'margin-left:6px;">estimado</span>')
    return (
        f'<div style="background:var(--ms-metric-bg);'
        f'border:1px solid var(--ms-metric-bd);border-radius:10px;'
        f'padding:12px 14px;height:100%;">'
        f'<div style="font-size:11.5px;font-weight:700;'
        f'color:var(--ms-texto);letter-spacing:.2px;">{c["rotulo"]}{selo}</div>'
        f'<div style="font-size:9px;color:var(--ms-texto-sec);'
        f'margin-bottom:6px;">{c["sub"]}</div>'
        f'<div style="font-size:26px;font-weight:700;color:var(--ms-texto);'
        f'line-height:1.1;">{_fmt(r, c["fmt"])}</div>'
        f'<div style="margin-top:10px;padding-top:6px;'
        f'border-top:1px solid var(--ms-metric-bd);font-size:9.5px;'
        f'color:var(--ms-texto-sec);">'
        f'{c.get("rodape") or ("No ritmo, fecha em <b style=color:var(--ms-texto);>" + _fmt(fecha, c["fmt"]) + "</b>" if c.get("acumula") else "Sem meta definida para este indicador.")}'
        f'</div></div>')


def _card(c, dia=1, dias=1):
    """Um indicador: realizado contra necessário, e onde ele fecha o mês.

    `maior_melhor` existe porque nem todos apontam para o mesmo lado: em LPV,
    nos lucros e na unidade de contribuição, mais é melhor; num custo, menos.
    Sem isso, a mesma cor diria coisas opostas em cartões vizinhos.
    """
    r = float(c["realizado"])
    # SEM RÉGUA NÃO HÁ VEREDITO.
    #
    # Quatro cartões passavam o próprio valor como "necessário" e diziam
    # "✔ R$ 0 acima do necessário" para sempre — nunca podiam ficar
    # vermelhos. Eram dados de exemplo que ficaram. Agora, cartão sem régua
    # mostra o NÚMERO e de quando ele é, sem barra e sem veredito: barra que
    # não pode apontar para baixo é enfeite que finge informar.
    if c.get("necessario") is None:
        return _card_sem_regua(c, dia, dias)
    n = float(c["necessario"])
    bateu = atingiu(c)
    perto = abs(r - n) / (abs(n) or 1) <= 0.08
    cor = VERDE if bateu else (AMARELO if perto else VERMELHO)
    falta = (n - r) if c["maior_melhor"] else (r - n)
    # QUEM TEM TETO SE LÊ AO CONTRÁRIO. A frase era sempre "acima do
    # necessário" quando batia — e num cartão de teto, bater é estar ABAIXO
    # dele. A tela dizia "✔ R$ 929 acima do necessário" para R$ 4.429 de
    # devolução contra um teto de R$ 5.359.
    if c["maior_melhor"]:
        verbo = "acima do necessário" if bateu else "abaixo do necessário"
    else:
        verbo = "abaixo do teto" if bateu else "ACIMA DO TETO"
    # Diferenca entre duas porcentagens e ponto percentual, nao porcentagem:
    # "1,9%" ao lado de "48,0%" faz o olho ler 1,9% DE 48, que e outro numero.
    dif = (_num(abs(falta), 1, " p.p.") if c["fmt"] == "pct"
           else _num(abs(falta), 1) if c["fmt"] == "razao"
           else _fmt(abs(falta), c["fmt"]))
    fecha = projetar(r, dia, dias, c.get("acumula", False))
    nota = ("soma o mês inteiro no ritmo de hoje" if c.get("acumula")
            else "já é média: fecha onde está")
    escala = max(r, n) * 1.25 or 1
    return (
        f'<div style="background:var(--ms-metric-bg);'
        f'border:1px solid var(--ms-metric-bd);border-radius:10px;'
        f'padding:12px 14px;height:100%;">'
        f'<div style="font-size:11.5px;font-weight:700;'
        f'color:var(--ms-texto);letter-spacing:.2px;">{c["rotulo"]}</div>'
        f'<div style="font-size:9px;color:var(--ms-texto-sec);'
        f'margin-bottom:6px;">{c["sub"]}</div>'
        f'<div style="font-size:26px;font-weight:700;color:var(--ms-texto);'
        f'line-height:1.1;">{_fmt(r, c["fmt"])}</div>'
        f'<div style="height:10px;border-radius:5px;'
        f'background:var(--ms-metric-bd);margin:10px 0 4px;position:relative;">'
        f'<div style="position:absolute;left:0;top:0;height:100%;'
        f'width:{min(r / escala * 100, 100):.1f}%;background:{cor};'
        f'border-radius:5px;"></div>'
        f'<div style="position:absolute;top:-4px;bottom:-4px;'
        f'left:{min(n / escala * 100, 100):.1f}%;width:3px;margin-left:-1.5px;'
        f'border-radius:2px;background:var(--ms-texto);"></div></div>'
        f'<div style="font-size:9.5px;color:var(--ms-texto-sec);">'
        f'{"Teto" if not c["maior_melhor"] else "Necessário"} '
        f'<b style="color:var(--ms-texto);">'
        f'{_fmt(n, c["fmt"])}</b></div>'
        f'<div style="font-size:10.5px;font-weight:700;color:{cor};'
        f'margin-top:4px;">{"✔" if bateu else "▸"} {dif} {verbo}</div>'
        f'<div style="margin-top:7px;padding-top:6px;'
        f'border-top:1px solid var(--ms-metric-bd);font-size:9.5px;'
        f'color:var(--ms-texto-sec);">No ritmo, fecha em '
        f'<b style="color:var(--ms-texto);">{_fmt(fecha, c["fmt"])}</b>'
        f'<br><span style="opacity:.75;">{nota}</span></div>'
        f'</div>')


def _bloco_gastos(usuario_logado=None, d=None):
    """Os gastos do mês, abaixo dos seis indicadores. Aprovado em layout 17/09.

    Lê a meta que o gestor digitou e os lançamentos que vieram dos extratos, e
    responde a pergunta que ele faz olhando para cá: *dá para comprar?*

    Três blocos, e a ordem é a da decisão:
      1. meta, realizado e saldo — o número que decide
      2. por finalidade — onde o dinheiro foi
      3. o que falta abrir e o que falta classificar — a dívida de trabalho

    Cheque, fatura e boleto ficam separados de propósito: são COMO se pagou,
    não O QUE se comprou. Somados com "mercadoria", contariam a mesma compra
    duas vezes.
    """
    from datetime import datetime
    import placar_core as _pc
    import meta_gastos as _mg
    import lancamentos as _lan

    st.markdown("---")
    st.markdown("#### 💰 Gastos do mês")

    hoje = datetime.now(_pc.FUSO).date()
    _ano_ref = int((d or {}).get("ano") or hoje.year)
    _mes_ref = int((d or {}).get("mes") or hoje.month)

    # O mês se escolhe aqui, e não fica preso ao da Home.
    #
    # O bloco nasceu mostrando só o mês de referência, e no dia 17 de setembro
    # isso são dois lançamentos: o gasto do mês mal começou. Os números que o
    # gestor quer olhar estão no mês fechado, e obrigá-lo a mudar a Home
    # inteira para ver agosto é pedir quatro cliques para uma pergunta.
    _cm, _cy, _ = st.columns([1, 1, 3])
    mes = _cm.selectbox(
        "Mês", list(range(1, 13)), index=_mes_ref - 1, key="hg_gasto_mes",
        format_func=lambda m: ["janeiro", "fevereiro", "março", "abril",
                               "maio", "junho", "julho", "agosto", "setembro",
                               "outubro", "novembro", "dezembro"][m - 1])
    ano = _cy.number_input("Ano", 2020, 2100, _ano_ref, 1, key="hg_gasto_ano")

    try:
        linha = _mg.linha_do_mes(ano, mes)
        lancs = _lan.do_mes(ano, mes)
    except Exception as e:
        st.caption(f"Não consegui ler os gastos: {str(e)[:140]}")
        return

    # ── 1. o número que decide ───────────────────────────────────────────
    #
    # E ele é o COMPROMETIDO, não o que já bateu na conta.
    #
    # Mostrar só o extrato dizia, em 17/09, "13% da meta consumida" — e a
    # decisão que sai disso é "dá para comprar à vontade". Não dá: o aluguel,
    # a luz, a folha e as parcelas do mês já estão devidos, só não passaram
    # ainda. O Studio conhece os três, e não precisa que ninguém digite.
    import pandas as pd
    import previsto as _pv

    res = _lan.resumo_por_finalidade(lancs) if lancs else {}
    prev, _erros_prev = _pv.do_mes(ano, mes)
    combinado, total_comp = _pv.combinar(res, prev,
                                         _lan.cartao_detalhado(lancs))
    a_sair = round(sum(x["falta_sair"] for x in combinado), 2)

    if not lancs and not linha["meta"] and not total_comp:
        st.info(
            "Sem meta, sem lançamentos e sem nada provisionado neste mês. A "
            "meta se digita em **Financeiro › 🎯 Meta de gastos**; os "
            "lançamentos entram sozinhos quando você sobe o extrato em "
            "**Financeiro › 💳 Extratos**.")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Já saiu", _brl(linha["realizado"]),
              help=f"o que o extrato mostra · origem: {linha['origem']}")
    c2.metric("Ainda vai sair", _brl(a_sair),
              help="custo fixo, folha e não operacional do mês que ainda não "
                   "apareceram no extrato. Sai das grades do Studio, sem "
                   "ninguém digitar nada.")
    c3.metric("Comprometido", _brl(total_comp),
              help="o que já saiu mais o que falta sair. É este o número que "
                   "decide se dá para comprar.")
    if linha["meta"]:
        _saldo = round(linha["meta"] - total_comp, 2)
        _pct = total_comp / linha["meta"] * 100
        c4.metric("Sobra da meta", _brl(_saldo),
                  delta=f"{_pct:.0f}% comprometido", delta_color="inverse")
        st.progress(min(_pct / 100, 1.0),
                    text=f"{_pct:.0f}% da meta comprometida"
                         f" · já saiu {linha['pct']:.0f}%")
    else:
        c4.metric("Sobra da meta", "—")
        st.caption("Sem meta digitada para este mês — a sobra não tem como "
                   "existir. Digite em **Financeiro › 🎯 Meta de gastos**.")
    if _erros_prev:
        st.caption("⚠️ Não consegui ler: " + " · ".join(_erros_prev)
                   + ". O previsto dessas está como zero, e não como "
                     "«não existe».")

    st.markdown(f"**O mês inteiro** · {_brl(total_comp)}")
    st.dataframe(
        pd.DataFrame([{"finalidade": x["finalidade"], "já saiu": x["realizado"],
                       "ainda vai sair": x["falta_sair"],
                       "conta no mês": x["conta"]} for x in combinado]),
        use_container_width=True, hide_index=True,
        column_config={**_rot.config(["finalidade", "valor", "% do mês", "forma", "já saiu", "ainda vai sair", "conta no mês"], st), 
            "já saiu": st.column_config.NumberColumn(format="R$ %.2f"),
            "ainda vai sair": st.column_config.NumberColumn(format="R$ %.2f"),
            "conta no mês": st.column_config.NumberColumn(format="R$ %.2f"),
        })
    st.caption(
        "Custo fixo, folha e não operacional entram **provisionados** desde o "
        "dia 1º, pelas grades do Studio. Quando o débito aparece no extrato, "
        "ele confere o valor — e o que saiu a mais manda. Somar os dois "
        "contaria o mesmo aluguel duas vezes."
    )

    if not lancs:
        st.caption("Nenhum extrato carregado neste mês — acima está só o "
                   "provisionado.")
        return

    # ── o "Já gasto" lançamento a lançamento ─────────────────────────────
    # Dono, 07/10: "o que é esse Já gasto? Onde eu consigo visualizar?".
    _itens = itens_ja_saidos(lancs)
    if _itens:
        st.markdown(f"**Já saiu, lançamento a lançamento** · "
                    f"{_brl(sum(i['valor'] for i in _itens))}")
        st.dataframe(
            pd.DataFrame(_itens), use_container_width=True, hide_index=True,
            column_config={"valor": st.column_config.NumberColumn(
                format="R$ %.2f")})
        st.caption("Saídas do extrato e compras das faturas anexadas, com a "
                   "finalidade de cada uma; reembolso entra negativo. O "
                   "pagamento da fatura não aparece aqui: ele conta só pelo "
                   "que as compras anexadas não explicam, na linha FATURA DO "
                   "CARTÃO acima.")

    # ── 2. onde o dinheiro foi ───────────────────────────────────────────
    FORMAS = {"CHEQUES", "FATURA DO CARTÃO", "BOLETO"}
    por_fin = {k: v for k, v in res.items()
               if k not in FORMAS and k != "SEM CLASSIFICAÇÃO"}
    if por_fin:
        st.markdown(f"**Por finalidade** · {_brl(sum(por_fin.values()))}")
        st.dataframe(
            pd.DataFrame([{"finalidade": k, "valor": v,
                           "% do mês": v / sum(res.values()) * 100}
                          for k, v in por_fin.items()]),
            use_container_width=True, hide_index=True,
            column_config={**_rot.config(["finalidade", "valor", "% do mês", "forma", "já saiu", "ainda vai sair", "conta no mês"], st), 
                "valor": st.column_config.NumberColumn(format="R$ %.2f"),
                "% do mês": st.column_config.ProgressColumn(
                    format="%.1f%%", min_value=0.0,
                    max_value=max(v / sum(res.values()) * 100
                                  for v in por_fin.values())),
            })

    # ── 3. a dívida de trabalho ──────────────────────────────────────────
    formas = {k: v for k, v in res.items() if k in FORMAS}
    if formas:
        st.markdown(f"**Falta abrir** · {_brl(sum(formas.values()))}")
        st.caption(
            "Cheque, fatura e boleto são **como** você pagou, não **o que** "
            "comprou. Enquanto não forem abertos, o valor conta na meta mas "
            "não tem finalidade.")
        st.dataframe(
            pd.DataFrame([{"forma": k, "valor": v} for k, v in formas.items()]),
            use_container_width=True, hide_index=True,
            column_config={**_rot.config(["finalidade", "valor", "% do mês", "forma", "já saiu", "ainda vai sair", "conta no mês"], st), "valor": st.column_config.NumberColumn(
                format="R$ %.2f")})

    sem = res.get("SEM CLASSIFICAÇÃO", 0.0)
    if sem:
        st.warning(
            f"**{_brl(sem)} sem classificação.** Cada nome respondido uma vez "
            f"nunca mais aparece — em **Financeiro › 🏷️ Finalidades**.")

    st.caption("Fora da conta: transferência entre contas, aplicação, entrada "
               "de empréstimo e repasse de plataforma. Nenhum dos quatro é "
               "gasto.")


# ── Os números de verdade ────────────────────────────────────────────────────
#
# DUAS FONTES, CADA UMA NO QUE ELA SABE. É a ordem que o dono deu:
#
#     "ele precisa computar o faturamento em tempo real considerando as vendas
#      que caem no Bling, agora, as demais informações precisa buscar na
#      planilha conforme elas forem sendo atualizadas por nós"
#
# E a razão é dele também: "não temos os custos cadastrados no Bling para que o
# sistema obtenha esses números". O Bling sabe o que VENDEU; quanto cada peça
# custou está na BASE DE VENDAS, digitado por eles.
#
# Os dois faturamentos não vão bater — a planilha é de tempos em tempos, o
# Bling é agora. A tela diz de onde veio cada número, porque número sem origem
# é número que ninguém consegue conferir.

# A meta por quadrimestre, como a planilha dele calcula: percentual sobre o
# faturamento do ano anterior. Os valores estão na aba DINAMICA, no bloco
# "REF. ANO ANTERIOR" — foram LIDOS de lá, não arbitrados aqui.
#
# Ficam no código porque a aba é uma tabela dinâmica, e ler tabela dinâmica por
# fora do Excel devolve o cache dela, não a conta. Quando a meta mudar, muda
# aqui — e é por isso que este comentário diz de onde ela veio.
META_POR_QUADRIMESTRE = {1: 211_283.28, 2: 219_222.19, 3: 250_831.99}


def meta_do_mes(mes):
    """A meta de faturamento daquele mês. None quando não se sabe."""
    try:
        return META_POR_QUADRIMESTRE.get((int(mes) - 1) // 4 + 1)
    except (TypeError, ValueError):
        return None


def _faturamento_bling(ano, mes):
    """(realizado, avisos) — a soma dos dois CNPJs, líquida de cancelados.

    Quem soma as duas contas é `bling_api.faturamento_do_mes_total`, que já
    existe e já trata conta não configurada, erro por conta e o aviso de
    leitura incompleta. Reescrever a soma aqui seria a segunda resposta para a
    mesma pergunta — e duas respostas para a mesma pergunta passam a discordar,
    a questão é só quando.
    """
    try:
        import bling_api as _bl
        total, avisos = _bl.faturamento_do_mes_total(int(ano), int(mes))
    except Exception as e:
        return None, [f"Bling indisponível: {type(e).__name__}"]
    if not total or not total.get("por_conta"):
        return None, avisos or ["Nenhuma conta do Bling respondeu."]
    return float(total.get("liquido") or 0.0), avisos


@st.cache_data(ttl=300, show_spinner=False)
def _partes_fixas(ano, mes):
    """(custo fixo, assinaturas, gerência, headcount, avisos) do mês.

    Cacheada por cinco minutos porque são QUATRO leituras de planilha e esta é
    a tela de entrada do Studio. Sem cache, cada clique na Home pagaria as
    quatro de novo — e foi lentidão de tela que já derrubou sessão aqui.

    Cada parte falha sozinha: planilha de colaboradores fora do ar não pode
    apagar o custo fixo que já foi lido. O que faltar vira aviso, e o aviso
    aparece na tela — número incompleto sem aviso é número errado.
    """
    avisos, cf, assin, ger, head = [], 0.0, 0.0, 0.0, 0.0

    try:
        import previsto as _pv
        cf = _pv._custo_fixo(ano, mes)
    except Exception as e:
        avisos.append(f"Custo fixo não lido ({type(e).__name__}) — "
                      "o equilíbrio está por baixo.")
    try:
        import assinaturas as _as
        import custo_real as _cr
        # O mês, com o real do extrato onde veio diferente (`custo_real`).
        assin = _cr.total_assinaturas(_as.carregar(), ano, mes, _cr.carregar())
        if not assin:
            avisos.append("Nenhuma assinatura cadastrada — cadastre em "
                          "**Gestão › Assinaturas** para o equilíbrio ficar "
                          "completo.")
    except Exception as e:
        avisos.append(f"Assinaturas não lidas ({type(e).__name__}).")
    try:
        import ajustes as _aj
        import folha_salarial as _fs
        ger = float(_fs.total_da_folha(_fs.carregar(), ano, mes,
                                       _aj.carregar()) or 0.0)
    except Exception as e:
        avisos.append(f"Folha Gerência não lida ({type(e).__name__}).")
    try:
        import ajustes as _aj2
        import colaboradores as _co
        import custo_time as _ct
        clt = _co.folha_clt(_co.carregar(), ano, mes, _co.carregar_taxas(),
                            _aj2.carregar())
        head = _ct.headcount(clt)["total"]
    except Exception as e:
        avisos.append(f"Folha Headcount não lida ({type(e).__name__}).")

    return cf, assin, ger, head, avisos


@st.cache_data(ttl=300, show_spinner=False)
def _gastos_por_finalidade(ano, mes):
    """({finalidade: total}, aviso) do mês, dos lançamentos já classificados.

    Cacheada à parte das outras leituras porque é a mais cara das quatro: ela
    varre TODOS os lançamentos e filtra pelo mês. `lancamentos.carregar` tem
    cache de 120s, mas o filtro e a aplicação do cadastro rodavam de novo a
    cada clique na Home — e a Home é a tela de entrada do Studio.
    """
    try:
        import lancamentos as _lan
        return _lan.resumo_por_finalidade(_lan.do_mes(ano, mes)), ""
    except Exception as e:
        return {}, (f"Lançamentos do mês não lidos ({type(e).__name__}) — "
                    "o custo operacional ficou de fora da margem.")


def grades_zeradas(custo_fixo, gerencia):
    """Avisos de grade em ZERO — que é diferente de "tudo vazio".

    05/10: o equilíbrio de produção fechava com ~R$ 13 mil de custo fixo, que
    é o teto padrão de outros (R$ 9.500) mais as assinaturas — o Custo fixo e
    a Folha nunca tinham sido salvos (a tela mostra a SUGESTÃO até alguém
    clicar em Salvar). O aviso de "cadastro vazio" só disparava com TUDO em
    zero, e as assinaturas o seguravam calado. Cada grade avisa por si.
    """
    fora = []
    if not custo_fixo:
        fora.append("**Custo fixo do mês em zero** — a grade Custos fixos › "
                    "Operacional não está salva (ou não foi lida). O ponto de "
                    "equilíbrio e o lucro líquido estão sem ele.")
    if not gerencia:
        fora.append("**Folha da gerência em zero** — a grade Custos fixos › "
                    "Folha salarial (gestores) não está salva (ou não foi "
                    "lida). O ponto de equilíbrio e o lucro líquido estão sem ela.")
    return fora


def composicao_do_mes(ano, mes, faturamento):
    """(composição, avisos) — o ponto de equilíbrio com os números do cadastro.

    Aqui morava `linhas_de_equilibrio()` sem argumento, que usa as constantes
    chumbadas de 2026. O dono perguntou "quais custos o sistema está
    considerando... se é com base no meu preenchimento" — e não era.
    """
    import composicao as _cp
    import financeiro_equilibrio as _eq

    cf, assin, ger, head, avisos = _partes_fixas(ano, mes)
    avisos = list(avisos) + grades_zeradas(cf, ger)
    resumo, aviso_lan = _gastos_por_finalidade(ano, mes)
    if aviso_lan:
        avisos.append(aviso_lan)

    comp = _cp.montar(resumo, faturamento, _eq.TAXAS_VARIAVEIS,
                      custo_fixo=cf, assinaturas=assin, gerencia=ger,
                      headcount=head,
                      teto_outros=_eq.TETO_OUTROS_PADRAO)
    for nome, valor in comp.get("desconhecidas", [])[:3]:
        avisos.append(
            f"A finalidade **{nome}** ({_rot.brl(valor)}) não está classificada "
            "e ficou FORA da conta. Diga se ela é custo fixo ou variável.")
    # O CADASTRO MANDA, O EXTRATO CONFERE — e é o cadastro que se corrige.
    #
    # Este aviso já disse o contrário: que o equilíbrio estava sendo
    # calculado pelo extrato e que "o número está certo". Não estava: a
    # conta passava a depender de o mês já ter acontecido, e com extrato
    # pendente ela ficava menor do que a realidade.
    if comp.get("cadastro_vazio"):
        avisos.append(
            "**Não dá para calcular o ponto de equilíbrio:** o custo fixo "
            "do mês não está cadastrado. Preencha em Gestão → Financeiro "
            "(custo fixo, assinaturas e folha). Até lá a barra do Balanço "
            "Mensal fica sem as linhas de equilíbrio — melhor um espaço em "
            "branco do que uma linha que ninguém consegue conferir.")
    elif comp.get("extrato_passou_o_cadastro"):
        avisos.append(
            f"**O cadastro do custo fixo está desatualizado.** Já saíram da "
            f"conta {_rot.brl(comp.get('saiu_no_extrato', 0))} em custo fixo, "
            f"serviços e folha, e o cadastro soma "
            f"{_rot.brl(comp.get('cadastro_do_mes', 0))}. O equilíbrio "
            "continua sendo calculado pelo cadastro — corrija nele os itens "
            "que vieram diferentes no extrato ou na fatura.")
    return comp, avisos


def _do_financeiro():
    """O LPV vigente, de que mês ele é e quantos meses está atrasado.

    Uma leitura só: ela alimenta o cartão de LPV e a UC.
    Ler três vezes abriria a porta para os três discordarem entre si no
    mesmo instante — que é o defeito que esta tela acabou de corrigir.
    """
    try:
        import financeiro as _fin
        _df = _fin.carregar_dados()
        valor, origem = _fin.lpv_vigente(_df)
        return valor, origem, _fin.meses_de_atraso_lpv(_df)
    except Exception:
        return None, "Financeiro não respondeu", 0


def _lpv_card(ind, de_onde, lpv=None, origem="", atraso=0):
    """O LPV — o custo OPERACIONAL médio por venda, calculado em LPV Mensal.

    Até 05/10 este docstring dizia "custo fixo, digitado em Financeiro". O
    dono definiu em 02/10 que custo fixo fica FORA, e em 05/10 que vale o
    último calculado pelo Studio (`financeiro.lpv_vigente`).

    O DEFEITO QUE ELE CORRIGE
    -------------------------
    Este cartão mostrava R$ 82,24 chamando de LPV o lucro bruto ÷ nº de
    vendas. O dono corrigiu na tela: *"Eu não disse que o LPV era o meu custo
    fixo dividido pelo número de vendas?"*. Disse — e está escrito no
    repositório desde antes desta Home existir:

        `financeiro.py:261`     "Informe o LPV que você já calculou"
        `chat_assistente.py:115` "LPV = custo fixo médio por venda"
        `app.py:1533`           a Viabilidade decide com `lpv_vigente`
        `ferramentas_chat.py:210` o assistente responde o mesmo número

    O Studio inteiro concordava com a definição dele. Só esta tela discordava,
    e mostrava outro número sob o mesmo nome — do lado de fora ninguém tem
    como saber qual dos dois está lendo.

    O lucro por venda não se perde: desce para o rodapé do cartão, com o nome
    que ele tem. Dois números com nomes certos informam; um número com o nome
    do outro decide errado.

    DEVOLVE UMA ESPECIFICAÇÃO, E NÃO HTML
    -------------------------------------
    Esta função já devolveu o cartão JÁ RENDERIZADO, e isso derrubou a Home
    em produção: `pagina` monta a grade com `_card(c, dia, dias)` para cada
    item de `d["cards"]`, e um item que já era texto chegava ao renderizador
    como string — `c["realizado"]` num str é `TypeError: string indices must
    be integers`. Todos os outros itens da lista são dicionários; este era o
    único que não era. Quem entra na lista de cartões entra como dicionário.
    """
    # Financeiro fora do ar não derruba os outros cartões: `_do_financeiro`
    # devolve None e o cartão diz o que fazer.
    valor = lpv
    lucro_venda = ind.get("lucro_por_venda")
    rodape = (f'Lucro por venda{de_onde}: <b style="color:var(--ms-texto);">'
              f'{_brl(lucro_venda)}</b>' if lucro_venda else "")

    if valor is None:
        return {
            "rotulo": "LPV", "sub": "custo fixo + não operacional por venda · Financeiro",
            "realizado": 0.0, "necessario": None, "fmt": "brl",
            "maior_melhor": False, "acumula": False, "estimado": False,
            "rodape": ("Nenhum LPV informado — preencha em "
                       f"Gestão → Financeiro. {rodape}")}

    sub = f"custo fixo + não operacional por venda · Financeiro · {origem}"
    if atraso:
        sub += f" · {atraso} mês(es) atrasado"
    return {
        "rotulo": "LPV", "sub": sub, "realizado": valor, "necessario": None,
        "fmt": "brl", "maior_melhor": False, "acumula": False,
        "estimado": False, "rodape": rodape}


def _painel(ind, realizado, lucro_bruto, mb, mc_venda, ll_venda, vendas,
            lpv, lpv_origem, lpv_atraso, uc, dev_valor, dev_sub, dev_teto,
            dev_mes, dev_todas, periodo):
    """Os números do painel de uma tela. Só reúne: nenhuma conta nova.

    Os dois % que não existiam saem das contas que já existem:
      lucro líquido %  = lucro líquido ÷ faturado líquido (o mesmo período
                         e a mesma base da margem bruta, `base_vendas:188`);
      devoluções %     = `devolucoes.pct_do_faturado` — o dono dela.
    """
    import devolucoes as _dv
    _ll_medio = (ll_venda * vendas) if ll_venda is not None else None
    base = ind.get("faturamento_liquido") or 0.0
    ll_pct = (round(_ll_medio / base * 100, 1)
              if (_ll_medio is not None and base) else None)
    # O MESMO RELÓGIO DO LUCRO BRUTO: o mês de agora, estimado pela margem
    # dos meses fechados. Antes o bruto era o mês corrente e o líquido a
    # média de 3 meses, lado a lado — no dia 5 o líquido saía MAIOR que o
    # bruto (R$ 53 mil contra R$ 23 mil, print de 05/10).
    ll = round(realizado * ll_pct / 100.0, 2) if ll_pct is not None else None
    # SÓ O MÊS (dono, 05/10): valor, % e top 5 do mês corrente. Mês sem
    # devolução cadastrada fica em zero e diz isso — nada de média nem de
    # "últimos 3 meses" fingindo ser o mês.
    dev_pct = _dv.pct_do_faturado(dev_valor, realizado)
    linhas_top, sub_top = (dev_mes or []), "no mês"
    # Top 5 pela QUANTIDADE, que é o que o dono pediu ("o número de
    # devoluções desses motivos"); `top_motivos` ordena por valor.
    _top = sorted(_dv.top_motivos(linhas_top, 50),
                  key=lambda t: (-t[1], -t[2]))[:5]
    # A linha do quadro: devolvido por mês, os 6 últimos meses com devolução,
    # do mais velho ao mais novo — pela aba `devolucoes`, a mesma do valor.
    _ms = sorted(_dv.meses(dev_todas)[:6])
    _serie = [(m, _dv.resumo(_dv.do_mes(dev_todas, m))["valor"]) for m in _ms]
    return {
        "lucro_bruto": lucro_bruto, "lucro_bruto_pct": mb,
        "lucro_liquido": ll, "lucro_liquido_pct": ll_pct,
        "ll_venda": ll_venda, "mc_venda": mc_venda,
        "lpv": lpv, "lpv_origem": lpv_origem, "lpv_atraso": lpv_atraso,
        "uc": uc, "uc_necessario": 1.0,
        "devolucao": dev_valor, "devolucao_pct": dev_pct,
        "devolucao_sub": dev_sub, "devolucao_teto": dev_teto,
        "top_motivos": _top, "top_sub": sub_top, "serie_dev": _serie,
        "periodo": periodo,
    }


MERCADORIA = ("MERCADORIA", "COMPRA DE MERCADORIA")


def montar_resumo_gastos(meta, res, prev, cheques_do_mes, cartao_detalhado=0.0):
    """O quadro da meta de gastos. Função pura.

    `res` = `lancamentos.resumo_por_finalidade` do mês; `prev` =
    `previsto.do_mes`; `cheques_do_mes` = `cheques.do_mes` já com a situação.
    As contas são as do bloco de gastos (`previsto.combinar`) — um número só
    para "comprometido", nesta tela e no detalhe.

    MERCADORIA, que o dono pediu em destaque:
      já gasta       = extrato com finalidade MERCADORIA (as duas grafias)
                       + a parte ESTOQUE dos cheques do mês já compensados;
      comprometida   = a parte ESTOQUE dos cheques do mês ainda em aberto.
    A fatura do cartão (aba CARTÕES) chega como total, sem finalidade: a
    mercadoria dentro dela não se separa daqui, e o quadro diz isso.
    """
    import cheques as _ch
    import previsto as _pv
    combinado, total = _pv.combinar(res, prev, cartao_detalhado)
    falta = {x["finalidade"]: x["falta_sair"] for x in combinado}
    cheq_cart = round(falta.get("CHEQUES", 0.0)
                      + falta.get("FATURA DO CARTÃO", 0.0), 2)
    fixos = round(falta.get("CUSTO FIXO", 0.0) + falta.get("FOLHA", 0.0)
                  + falta.get("NÃO OPERACIONAL", 0.0), 2)
    # BOLETO A PAGAR (13/10) também ainda vai sair: fora do "já gasto".
    boletos = round(falta.get("BOLETOS", 0.0), 2)
    ja_saiu = round(total - cheq_cart - boletos - fixos, 2)
    # Do que é feito o "Já gasto" (dono, 07/10: "o que é esse Já gasto?"):
    # por finalidade, o que já saiu de cada uma — a conta menos o que falta.
    ja_por = sorted(((x["finalidade"], round(x["conta"] - x["falta_sair"], 2))
                     for x in combinado
                     if round(x["conta"] - x["falta_sair"], 2) != 0),
                    key=lambda t: -t[1])
    est_aberto = round(sum(_ch._num(c.get("estoque"))
                           for c in cheques_do_mes if _ch.esta_aberto(c)), 2)
    est_boletos = round(sum(_ch._num(c.get("estoque")) for c in cheques_do_mes
                            if _ch.esta_aberto(c) and _ch.eh_tipo(c, "BOLETO")),
                        2)
    est_pago = round(sum(_ch._num(c.get("estoque"))
                         for c in cheques_do_mes if not _ch.esta_aberto(c)), 2)
    merc_extrato = round(sum(float((res or {}).get(m, 0.0)) for m in MERCADORIA), 2)
    return {
        "meta": float(meta or 0.0),
        "ja_saiu": ja_saiu, "cheques_cartoes": cheq_cart, "fixos": fixos,
        "cheques": round(falta.get("CHEQUES", 0.0), 2),
        "boletos": boletos,
        # A mercadoria comprometida, por onde ela vai sair.
        "merc_cheques": round(est_aberto - est_boletos, 2),
        "merc_boletos": est_boletos,
        "cartoes": round(falta.get("FATURA DO CARTÃO", 0.0), 2),
        "ja_por": ja_por,
        "total": total,
        "saldo": round(float(meta or 0.0) - total, 2) if meta else None,
        "pct": round(total / float(meta) * 100, 1) if meta else None,
        "merc_gasta": round(merc_extrato + est_pago, 2),
        "merc_comprometida": est_aberto,
        "merc_cartao": bool(falta.get("FATURA DO CARTÃO")),
    }


def _resumo_gastos(ano, mes):
    """(quadro, erros) do mês corrente, lendo as mesmas fontes do detalhe."""
    import cheques as _ch
    import lancamentos as _lan
    import meta_gastos as _mg
    import previsto as _pv
    linha = _mg.linha_do_mes(ano, mes)
    lancs = _lan.do_mes(ano, mes)
    res = _lan.resumo_por_finalidade(lancs) if lancs else {}
    prev, erros = _pv.do_mes(ano, mes)
    q = montar_resumo_gastos(linha.get("meta"), res, prev,
                             _ch.do_mes(_ch.carregar(), ano, mes),
                             _lan.cartao_detalhado(lancs))
    return q, erros


def _bar(pct, cor, altura=6):
    p = max(0.0, min(float(pct or 0), 100.0))
    return (f'<div style="height:{altura}px;border-radius:999px;'
            f'background:{BORDA};overflow:hidden;">'
            f'<div style="width:{p:.0f}%;height:100%;background:{cor};"></div></div>')


@_pintado
def _grade_painel(faturamento, indicadores, gastos, devolucoes,
                  titulo="", fontes=""):
    """Os quatro quadros numa GRADE SÓ, alinhados como um retângulo.

    Eram duas fileiras de `st.columns`, e cada quadro tinha a altura do
    próprio conteúdo: o dos lucros saía mais alto que o balanço ao lado, e o
    conjunto não fechava (dono, 05/10). Numa grade CSS, os quadros da mesma
    fileira têm a mesma altura e as bordas caem na mesma linha.
    """
    def celula(html):
        return f'<div style="display:flex;flex-direction:column;min-width:0;">{html}</div>'
    cab = ""
    if titulo or fontes:
        cab = ('<div style="display:flex;justify-content:space-between;align-items:baseline;'
               'gap:16px;margin-bottom:16px;">'
               f'<div style="font-size:22px;font-weight:800;letter-spacing:-.02em;">{titulo}</div>'
               f'<div style="font-size:12px;color:{{SEC}};text-align:right;">{fontes}</div></div>')
    return ('<div class="ms-painel-fundo" style="background:{FUNDO};color:{TEXTO};'
            "font-family:Manrope,system-ui,sans-serif;border-radius:20px;padding:0;\">"
            + cab +
            # O QUADRADO (dono, 20/10, com print): à esquerda o balanço e,
            # embaixo dele, a META DE GASTOS; à direita os indicadores e,
            # embaixo deles, as DEVOLUÇÕES. As duas fileiras fecham juntas.
            '<div class="ms-painel" style="display:grid;'
            'grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);'
            'grid-template-areas:\'fat ind\' \'gas dev\';'
            'gap:16px;align-items:stretch;">'
            + "".join(f'<div style="grid-area:{a};display:flex;flex-direction:column;min-width:0;">{h}</div>'
                      for a, h in (("fat", faturamento), ("ind", indicadores),
                                   ("gas", gastos), ("dev", devolucoes)))
            + '</div></div>')


COR_PLATAFORMA = {"Mercado Livre": "#4F93D6", "Shopee": "#C2801C",
                  "Shein": "#9579E0", "TikTok Shop": "#E8EAED"}


def _html_plataformas(plats):
    """O faturamento por plataforma, embaixo dos indicadores (dono, 19/10):
    valor, % do total e as contas de venda de cada uma. "" sem dado."""
    total = sum(v for _, v, _ in (plats or []))
    if not total:
        return ""
    pct = lambda v: _fmt(v / total * 100, "pct")
    linhas = ""
    for nome, valor, canais in plats:
        cor = COR_PLATAFORMA.get(nome, "#6b737c")
        linhas += (
            '<div style="margin-top:9px;">'
            '<div style="display:flex;justify-content:space-between;font-size:13px;">'
            f'<span><span style="display:inline-block;width:9px;height:9px;border-radius:50%;'
            f'background:{cor};margin-right:7px;"></span><b>{_esc(nome)}</b></span>'
            f'<span><b>{_brl(valor, 0)}</b><span style="color:{SEC};margin-left:8px;">{pct(valor)}</span></span></div>'
            f'<div style="margin-top:4px;">{_bar(valor / total * 100, cor, 6)}</div>'
            f'<div style="font-size:11px;color:{SEC};margin-top:3px;">'
            + " · ".join(f"{_esc(c)} {_brl(v, 0)} ({pct(v)})" for c, v in canais)
            + '</div></div>')
    return ('<div style="border-top:1px solid {BORDA};margin-top:12px;padding-top:12px;">'
            '<div style="display:flex;justify-content:space-between;align-items:baseline;">'
            '<span style="font-size:12px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;'
            'color:{SEC};">Faturamento por plataforma</span>'
            f'<span style="font-size:12px;color:{SEC};">Total {_brl(total, 0)}</span></div>'
            + linhas + '</div>')


@_pintado
def _html_indicadores(p, plats=None):
    """Lucro bruto, lucro líquido, LPV e UC num quadro 2×2 — e, embaixo, o
    faturamento por plataforma (19/10)."""
    def bloco(rot, valor, linha, sub, cor="{TEXTO}", borda=False):
        b = "border-top:1px solid {BORDA};padding-top:12px;" if borda else "padding-bottom:12px;"
        # NO TOPO, E NÃO NO MEIO (dono, 09/11: "deixar os gráficos todos
        # alinhados"): centrado, o bloco de texto mais curto descia, e o
        # "Lucro líquido" ficava 9px acima do "Lucro bruto" ao lado.
        return (f'<div style="display:flex;flex-direction:column;justify-content:flex-start;gap:4px;{b}">'
                f'<div style="font-size:12px;color:{SEC};font-weight:600;">{rot}</div>'
                f'<div style="font-size:26px;font-weight:800;color:{cor};">{valor}</div>'
                f'{linha}<div style="font-size:11px;color:{SEC};">{sub}</div></div>')
    def pct_linha(pct):
        if pct is None:
            return '<div style="font-size:12px;color:{SEC};">— do faturado</div>'
        return (f'<div style="display:flex;align-items:center;gap:8px;">'
                f'<div style="flex:1;">{_bar(pct, "{VERDE}")}</div>'
                f'<span style="font-size:13px;font-weight:700;">{_fmt(pct, "pct")}'
                f'<span style="font-size:11px;font-weight:400;color:{SEC};"> do faturado</span></span></div>')
    ll = p.get("lucro_liquido")
    uc = p.get("uc")
    lpv_sub = (f'Custo fixo + não operacional por venda · {p.get("lpv_origem") or "—"}'
               + (f' · {p["lpv_atraso"]} mês(es) atrasado' if p.get("lpv_atraso") else ""))
    uc_cor = "{VERDE}" if (uc is not None and uc >= p["uc_necessario"]) else "{VERMELHO}"
    return (
        '<div style="background:{CARTAO};border:1px solid {BORDA};'
        'border-radius:14px;padding:18px 20px;flex:1;box-sizing:border-box;">'
        '<div style="display:grid;'
        'grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr));'
        'column-gap:20px;">'
        + bloco("Lucro bruto", _brl(p.get("lucro_bruto"), 0),
                pct_linha(p.get("lucro_bruto_pct")),
                f'Estimado · margem de {p.get("periodo") or "—"}')
        + bloco("Lucro líquido", _brl(ll, 0) if ll is not None else "—",
                pct_linha(p.get("lucro_liquido_pct")),
                (f'{_brl(p.get("ll_venda"))} por venda, já sem '
                 f'{_brl(p.get("lpv"))} de LPV'
                 if (ll is not None and p.get("lpv"))
                 else "Falta o LPV — Gestão → Financeiro"))
        + bloco("LPV", _brl(p.get("lpv")) if p.get("lpv") else "—", "", lpv_sub,
                borda=True)
        + bloco("UC", (_fmt(uc, "razao") if uc is not None else "—"), "",
                (f'Necessário {_fmt(p["uc_necessario"], "razao")}' if uc is not None
                 else "Falta o LPV"), cor=uc_cor, borda=True)
        + '</div>' + _html_plataformas(plats) + '</div>')


def saldo_do_mes(q, real, eq_real):
    """(valor, cor) do cartão "Saldo do mês" (dono, 19/10). Pura.

    Dentro da meta: meta − (gastos + provisionado). Gastos passaram da meta:
    no lugar do negativo da meta, o faturamento real contra o equilíbrio real
    — negativo quando falta, e "eu já vou saber". Sem o equilíbrio real, o
    saldo da meta como era.
    """
    saldo = (q or {}).get("saldo")
    if saldo is None:
        return None, None
    if saldo >= 0 or not eq_real:
        return float(saldo), (VERDE if saldo >= 0 else VERMELHO)
    v = round(float(real or 0.0) - float(eq_real), 2)
    return v, (VERDE if v >= 0 else VERMELHO)


LINHAS_DO_QUADRO = {
    "saldo": "Saldo do mês", "merc_gasta": "Mercadoria já gasta",
    "merc_comp": "Mercadoria comprometida", "ja": "Já gasto",
    "cheques": "Comprometido · cheques a compensar",
    "boletos": "Comprometido · boletos a pagar",
    "cartoes": "Comprometido · cartões (fatura a pagar)",
    "fixos": "Comprometido · fixos, folha e não operacional",
}


@_pintado
def _html_gastos(q, erros=None, saldo=None):
    """A meta de gastos: saldo e mercadoria em cima, o descritivo embaixo.

    `saldo` = (valor, cor) de `saldo_do_mes`; sem ele, o saldo da meta.
    CADA QUADRADO E CADA LINHA ABREM O CONSOLIDADO DELA (dono, 20/10:
    "quando eu clicar nos quadrados dos gastos é para abrir o resumo do
    consolidado"). Era link `<a target="_self">`, e link RECARREGA a página
    (27/10); agora é alvo de `clique`, que vira um rerun."""
    import clique as _clq
    def a(chave):
        return f'<span {_clq.alvo("hg", chave)} style="display:contents;cursor:pointer;">'
    if q is None:
        return ('<div style="background:{CARTAO};border:1px solid {BORDA};'
                'border-radius:14px;padding:18px 20px;font-size:13px;color:{SEC};">'
                'Não consegui ler os gastos do mês.</div>')
    ambar, ambar_bg = "{AMBAR}", "rgba(224,161,58,0.12)"
    def tile(rot, valor, destaque=False, cor=None, chave=None):
        bg = f"background:{ambar_bg};border:1px solid rgba(224,161,58,0.45);" if destaque else "background:{TILE};"
        cr = ambar if destaque else "{SEC}"
        cv = cor or (ambar if destaque else "{TEXTO}")
        return ((a(chave) if chave else "")
                + f'<div style="{bg}border-radius:10px;padding:10px 14px;cursor:pointer;">'
                f'<div style="font-size:11px;font-weight:700;color:{cr};">{rot}</div>'
                f'<div style="font-size:19px;font-weight:800;color:{cv};white-space:nowrap;">{valor}</div></div>'
                + ("</span>" if chave else ""))
    meta = q["meta"]
    _sv, _sc = saldo if saldo else (q["saldo"], None)
    saldo_txt = _brl(_sv, 0) if _sv is not None else "Sem meta"
    def linha_t(rot, total, merc, cor, forte=False, chave=None):
        w = "800" if forte else "700"
        bt = "{SEC}" if forte else "{BORDA}"
        return ((a(chave) if chave else "")
                + f'<span style="display:flex;align-items:center;gap:8px;padding:7px 0;border-top:1px solid {bt};'
                f'font-weight:{"700" if forte else "500"};">'
                + (f'<span style="width:9px;height:9px;border-radius:3px;background:{cor};"></span>' if cor else "")
                + f'{rot}</span>'
                f'<span style="text-align:right;font-weight:{w};padding:7px 0;border-top:1px solid {bt};">{total}</span>'
                f'<span style="text-align:right;font-weight:{w};color:{ambar};padding:7px 0;border-top:1px solid {bt};">{merc}</span>'
                + ("</span>" if chave else ""))
    pct = q["pct"]
    cart = (' · cartão sem separação de mercadoria' if q["merc_cartao"] else "")
    aviso = (f'<div style="font-size:11px;color:{VERMELHO};">Não li: '
             f'{" · ".join(_esc(e).replace(chr(10), " ") for e in erros)}</div>'
             if erros else "")
    return (
        '<div style="background:{CARTAO};border:1px solid {BORDA};'
        'border-radius:14px;padding:18px 22px;display:flex;flex-direction:column;gap:10px;flex:1;box-sizing:border-box;">'
        '<div style="display:flex;justify-content:space-between;align-items:baseline;">'
        '<span style="font-size:12px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:{SEC};">Meta de gastos</span>'
        f'<span style="font-size:13px;color:{SEC};">Meta do mês <b style="color:{TEXTO};">{_brl(meta, 0) if meta else "não cadastrada"}</b></span></div>'
        '<div style="display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr) minmax(0,1fr);gap:10px;">'
        + tile("Saldo do mês", saldo_txt, cor=_sc, chave="saldo")
        + tile("Mercadoria já gasta", _brl(q["merc_gasta"], 0), True, chave="merc_gasta")
        + tile("Mercadoria comprometida", _brl(q["merc_comprometida"], 0), True, chave="merc_comp")
        + '</div>'
        + (_bar(pct, "{AMBAR}" if pct < 100 else "{VERMELHO}", 10)
           + f'<div style="display:flex;justify-content:space-between;font-size:11px;color:{SEC};">'
             f'<span>{_fmt(pct, "pct")} da meta comprometida</span><span>{_fmt(max(100 - pct, 0), "pct")} livre</span></div>'
           if pct is not None else "")
        + '<div style="display:grid;grid-template-columns:minmax(0,1fr) 130px 130px;column-gap:18px;font-size:13px;">'
        '<span style="font-size:11px;color:{SEC};padding-bottom:4px;">Linha</span>'
        '<span style="font-size:11px;color:{SEC};text-align:right;">Total</span>'
        f'<span style="font-size:11px;color:{ambar};text-align:right;font-weight:700;">Mercadoria</span>'
        + linha_t("Já gasto", _brl(q["ja_saiu"], 0), _brl(q["merc_gasta"], 0), ambar, chave="ja")
        + _composicao(q.get("ja_por"))
        + linha_t("Comprometido · cheques a compensar", _brl(q["cheques"], 0),
                  _brl(q.get("merc_cheques", q["merc_comprometida"]), 0),
                  "#8A6A33", chave="cheques")
        + (linha_t("Comprometido · boletos a pagar", _brl(q["boletos"], 0),
                   _brl(q.get("merc_boletos", 0.0), 0), "#3F7F6A", chave="boletos")
           if q.get("boletos") else "")
        + linha_t("Comprometido · cartões (fatura a pagar)", _brl(q["cartoes"], 0),
                  "—", "#6E5A8A", chave="cartoes")
        + linha_t("Comprometido · fixos, folha e não operacional", _brl(q["fixos"], 0), "—", "#5B6573",
                  chave="fixos")
        + linha_t("Total do mês", _brl(q["total"], 0),
                  _brl(q["merc_gasta"] + q["merc_comprometida"], 0), "", forte=True)
        + '</div>'
        + f'<div style="font-size:11px;color:{SEC};">Mercadoria: extrato + estoque dos cheques{cart}. '
          'Clique num quadrado ou numa linha para ver o consolidado dela.</div>'
        + aviso + '</div>')


def devolucoes_nao_lidas(linhas, avisos_do_leitor):
    """O aviso para a tela quando o leitor não trouxe NENHUMA devolução e
    reclamou de algo. "" quando leu. Pura.

    Ler nada não é "nenhuma cadastrada" (15/10): com o cabeçalho da planilha
    fora do lugar, a DEVOLUÇÕES 2026 cheia virava zero e a Home afirmava que
    não havia devolução no mês.
    """
    if linhas or not avisos_do_leitor:
        return ""
    return ("Devoluções: " + " · ".join(str(a) for a in avisos_do_leitor))[:220]


def boletos_em_aberto(linhas, hoje):
    """Os boletos ainda não pagos, do vencimento mais perto ao mais longe.
    Pura. [{"vencimento", "beneficiário", "valor", "situação"}] — o tópico
    "Boletos" da Home (dono, 13/10), que só aparece quando houver."""
    import cheques as _ch
    from datetime import date as _d_b
    fora = []
    for c in (linhas or []):
        if not (_ch.eh_tipo(c, "BOLETO") and _ch.esta_aberto(c)):
            continue
        t = _ch.texto_data(c.get("vencimento"))
        try:
            v = _d_b.fromisoformat(t[:10])
        except ValueError:
            continue
        dias = (v - hoje).days
        fora.append({"vencimento": v.strftime("%d/%m/%Y"),
                     "beneficiário": str(c.get("favorecido") or "—"),
                     "valor": round(_ch._num(c.get("valor")), 2),
                     "situação": ("vence hoje" if dias == 0 else
                                  f"vence em {dias} dia(s)" if dias > 0 else
                                  f"⚠️ vencido há {-dias} dia(s)"),
                     "_ord": v})
    fora.sort(key=lambda x: x["_ord"])
    for x in fora:
        x.pop("_ord")
    return fora


def itens_ja_saidos(lancs):
    """Os lançamentos que formam o "Já gasto", um por linha. Pura.

    A mesma regra de `lancamentos.resumo_por_finalidade` — e lida DELA, não
    reescrita: cada lançamento passa sozinho pelo resumo e entra com o que o
    resumo contar dele. Assim esta lista não discorda do total de cima. Fica
    fora só o pagamento da fatura, que o resumo conta pelo RESTO do mês
    inteiro, e não lançamento a lançamento.
    """
    import lancamentos as _lan
    saida = []
    for l in (lancs or []):
        if _lan.cartao_pago([l]):
            continue
        r = _lan.resumo_por_finalidade([l])
        v = round(sum(r.values()), 2)
        if not v:
            continue
        saida.append({"data": str(l.get("data") or "")[:10],
                      "favorecido": str(l.get("favorecido")
                                        or l.get("descricao") or "")[:60],
                      "finalidade": next(iter(r)),
                      "valor": v,
                      "conta": str(l.get("conta") or "")})
    return sorted(saida, key=lambda i: (i["data"], -i["valor"]))


def consolidado_da_linha(chave, lancs, combinado, cheques_do_mes):
    """(título, [linhas], nota) do que forma uma linha do quadro de gastos.
    Pura. As MESMAS fontes do quadro: `itens_ja_saidos` (o "Já gasto",
    lido do resumo e não reescrito), `previsto.combinar` e os cheques do mês.
    Chave desconhecida devolve título vazio."""
    import cheques as _ch
    itens = itens_ja_saidos(lancs)

    def cheq(filtro, campo="valor"):
        return [{"tipo": str(c.get("tipo") or ""), "folha": str(c.get("folha") or ""),
                 "favorecido": str(c.get("favorecido") or ""),
                 "vencimento": _ch.texto_data(c.get("vencimento"))[:10],
                 "valor": round(_ch._num(c.get(campo)), 2)}
                for c in (cheques_do_mes or []) if filtro(c) and round(_ch._num(c.get(campo)), 2)]

    def comb(nomes=None):
        return [{"finalidade": x["finalidade"], "já saiu": x["realizado"],
                 "ainda vai sair": x["falta_sair"], "conta no mês": x["conta"]}
                for x in (combinado or []) if nomes is None or x["finalidade"] in nomes]

    if chave == "ja":
        return LINHAS_DO_QUADRO[chave], itens, "Saídas do extrato e compras das faturas anexadas."
    if chave.startswith("fin:"):
        f = chave[4:]
        return f"Já gasto · {f.title()}", [i for i in itens if i["finalidade"] == f], ""
    if chave == "merc_gasta":
        return (LINHAS_DO_QUADRO[chave],
                [i for i in itens if i["finalidade"] in MERCADORIA]
                + cheq(lambda c: not _ch.esta_aberto(c), "estoque"),
                "Extrato com finalidade mercadoria + a parte de estoque dos cheques já compensados.")
    if chave == "merc_comp":
        return (LINHAS_DO_QUADRO[chave], cheq(_ch.esta_aberto, "estoque"),
                "A parte de estoque dos cheques e boletos do mês ainda em aberto.")
    if chave == "cheques":
        return (LINHAS_DO_QUADRO[chave],
                cheq(lambda c: _ch.esta_aberto(c) and not _ch.eh_tipo(c, "BOLETO")), "")
    if chave == "boletos":
        return (LINHAS_DO_QUADRO[chave],
                cheq(lambda c: _ch.esta_aberto(c) and _ch.eh_tipo(c, "BOLETO")), "")
    if chave == "cartoes":
        return LINHAS_DO_QUADRO[chave], comb({"FATURA DO CARTÃO"}), "O que a fatura do mês ainda vai cobrar."
    if chave == "fixos":
        return (LINHAS_DO_QUADRO[chave], comb({"CUSTO FIXO", "FOLHA", "NÃO OPERACIONAL"}),
                "Provisionados desde o dia 1º pelas grades do Studio; item a item em Financeiro › Resumo Mensal.")
    if chave == "saldo":
        return "O mês inteiro", comb(), "Já saiu + ainda vai sair, por finalidade."
    return "", [], ""


def _abrir_linha_gastos(chave, ano, mes):
    """O consolidado de uma linha do quadro, num diálogo (dono, 20/10)."""
    import pandas as pd
    import cheques as _ch
    import lancamentos as _lan
    import previsto as _pv
    try:
        lancs = _lan.do_mes(ano, mes)
        res = _lan.resumo_por_finalidade(lancs) if lancs else {}
        prev, _e = _pv.do_mes(ano, mes)
        combinado, _t = _pv.combinar(res, prev, _lan.cartao_detalhado(lancs))
        tit, linhas, nota = consolidado_da_linha(chave, lancs, combinado,
                                                 _ch.do_mes(_ch.carregar(), ano, mes))
    except Exception as e:
        st.error(f"Não consegui montar o consolidado: {str(e)[:140]}")
        return
    if not tit:
        return

    @st.dialog(tit, width="large")
    def _d():
        if not linhas:
            st.info("Nada nesta linha no mês.")
        else:
            col_v = next((c for c in ("valor", "conta no mês") if c in linhas[0]), None)
            if col_v:
                st.markdown(f"**Total** · {_brl(sum(float(x.get(col_v) or 0) for x in linhas), 2)}")
            st.dataframe(pd.DataFrame(linhas), use_container_width=True, hide_index=True,
                         column_config={c: st.column_config.NumberColumn(format="R$ %.2f")
                                        for c in ("valor", "já saiu", "ainda vai sair", "conta no mês")})
        if nota:
            st.caption(nota)
    _d()


def _composicao(ja_por, n=5):
    """A linha miúda sob "Já gasto": as finalidades que o compõem.

    Ocupa as três colunas da grade. As cinco maiores pelo nome; o resto vira
    "outras", para a soma da linha bater com o "Já gasto" de cima.
    """
    ja_por = list(ja_por or [])
    if not ja_por:
        return ""
    # Cada finalidade abre o consolidado dela (dono, 20/10).
    import clique as _clq
    partes = [f'<span {_clq.alvo("hg", "fin:" + f)} '
              f'style="cursor:pointer;text-decoration:underline dotted;">{_esc(f.title())}</span> {_brl(v, 0)}'
              for f, v in ja_por[:n]]
    resto = round(sum(v for _f, v in ja_por[n:]), 2)
    if resto:
        partes.append(f"outras {_brl(resto, 0)}")
    return ('<span style="grid-column:1 / -1;font-size:11px;color:{SEC};'
            'padding:0 0 6px 17px;">' + " · ".join(partes) + "</span>")


def _esc(t):
    """Texto digitado pela equipe vira texto, nunca HTML da tela."""
    import html as _h
    return _h.escape(str(t or ""))


@_pintado
def _html_devolucoes(p):
    """Devoluções: valor, % e a linha dos meses em cima; top 5 embaixo."""
    pct = p.get("devolucao_pct")
    teto = p.get("devolucao_teto")
    acima = teto and p.get("devolucao", 0) > teto
    top = p.get("top_motivos") or []
    maior = max((t[1] for t in top), default=0) or 1
    serie = [v for _m, v in (p.get("serie_dev") or [])]
    if len(serie) >= 2:
        alto = max(serie + [teto or 0]) * 1.1 or 1.0
        pts = " ".join(f"{i / (len(serie) - 1) * 300:.1f},{62 - v / alto * 56:.1f}"
                       for i, v in enumerate(serie))
        y_teto = 62 - (teto or 0) / alto * 56
        linha = (f'<svg viewBox="0 0 300 70" width="100%" height="64" '
                 f'aria-label="Devoluções por mês">'
                 f'<text x="0" y="9" fill="{{SEC}}" font-size="10">por mês · últimos {len(serie)}</text>'
                 f'<polyline points="{pts}" fill="none" stroke="{{VERMELHO}}" '
                 f'stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>'
                 + (f'<line x1="0" y1="{y_teto:.1f}" x2="300" y2="{y_teto:.1f}" '
                    f'stroke="{{AMBAR}}" stroke-dasharray="2 5"/>'
                    f'<text x="300" y="{min(y_teto + 10, 69):.1f}" fill="{{AMBAR}}" '
                    f'font-size="10" text-anchor="end">teto {_brl(teto, 0)}</text>'
                    if teto else "")
                 + '</svg>')
    else:
        linha = ('<div style="font-size:11px;color:{SEC};text-align:right;">'
                 'sem meses suficientes para a linha</div>')
    itens = "".join(
        f'<div style="display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr) 34px;'
        f'gap:12px;align-items:center;font-size:12px;">'
        f'<span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{_esc(m)}</span>'
        f'{_bar(n / maior * 100, "{VERMELHO}", 8)}'
        f'<b style="text-align:right;">{n}</b></div>'
        for m, n, _v, _p in top) or (
        '<div style="font-size:12px;color:{SEC};">Nenhuma devolução cadastrada no mês.</div>')
    return (
        '<div style="background:{CARTAO};border:1px solid {BORDA};'
        'border-radius:18px;padding:20px 24px;display:flex;flex-direction:column;'
        'gap:12px;flex:1;box-sizing:border-box;">'
        '<div style="display:grid;grid-template-columns:minmax(0,0.9fr) minmax(0,1.1fr);'
        'gap:16px;align-items:center;">'
        '<div><div style="font-size:12px;color:{SEC};font-weight:600;">Devoluções</div>'
        '<div style="display:flex;align-items:baseline;gap:10px;">'
        f'<span style="font-size:28px;font-weight:800;">{_brl(p.get("devolucao"), 0)}</span>'
        f'<span style="font-size:16px;font-weight:800;color:{{VERMELHO}};">'
        f'{_fmt(pct, "pct") if pct is not None else "—"}</span></div>'
        f'<div style="font-size:11px;color:{{SEC}};">do faturamento · {p.get("devolucao_sub") or ""}'
        + (' · <b style="color:{VERMELHO};">acima do teto</b>' if acima else "")
        + '</div></div>'
        + linha + '</div>'
        '<div style="border-top:1px solid {BORDA};padding-top:10px;display:flex;'
        'flex-direction:column;gap:14px;flex:1;">'
        '<div style="display:flex;justify-content:space-between;font-size:11px;color:{SEC};font-weight:600;">'
        f'<span>Top 5 motivos · {p.get("top_sub") or ""}</span><span>devoluções</span></div>'
        + itens + '</div></div>')


def dados_reais(ano, mes, dia):
    """O dicionário que `pagina` desenha, montado das fontes de verdade.

    (dados, avisos). `dados` None quando nem a planilha respondeu — aí a tela
    diz o que faltou em vez de mostrar zero, que passaria por dado.
    """
    import base_vendas as _bv
    avisos = []

    # ── TRÊS RELÓGIOS DIFERENTES NA MESMA TELA ───────────────────────────
    #
    # O dono definiu cada um, e misturá-los dá número errado em silêncio:
    #
    #   faturamento  -> Bling, AGORA. A venda cai lá na hora.
    #   lucro/margem -> MÉDIA DOS 3 ÚLTIMOS MESES LANÇADOS na planilha.
    #                   O mês corrente ainda não foi digitado — em 22/09 a
    #                   BASE DE VENDAS ia até agosto —, e mês pela metade não
    #                   descreve o negócio.
    #   gastos       -> o MÊS CORRENTE, dos extratos.
    #
    # A ARMADILHA, e é por isso que `ano`/`mes` continuam sendo os de HOJE:
    # se a Home passasse a dizer que o mês de referência é agosto (que é de
    # onde vêm as margens), o bloco de gastos herdaria agosto — ele lê
    # `d["mes"]` — e o dono olharia gasto de mês fechado achando que é o de
    # agora. O período da média vai num campo PRÓPRIO, e aparece escrito ao
    # lado dos indicadores.
    ind, erro_bv = _bv.media_recente(ano, mes, quantos=3)
    if erro_bv:
        avisos.append(f"BASE DE VENDAS: {erro_bv}")

    fat_bling, avisos_bl = _faturamento_bling(ano, mes)
    avisos.extend(f"Bling: {a}" for a in (avisos_bl or []))

    # O FATURAMENTO DA TELA É O DO BLING QUANDO ELE RESPONDE.
    # Sem ele, o da planilha — e a tela diz que é o da planilha, porque a
    # diferença entre "agora" e "até onde atualizaram" muda a leitura de tudo.
    # UMA FONTE FORA DO AR NÃO DERRUBA A TELA INTEIRA.
    #
    # A Home bebe de TRÊS fontes independentes — Bling, BASE DE VENDAS e os
    # extratos — e recusava desenhar qualquer coisa se uma falhasse. Foi o
    # que aconteceu no ambiente de testes: o Drive não entregou o Controle
    # MS e a tela virou uma caixa vermelha, escondendo o faturamento e o
    # bloco de gastos, que estavam inteiros. Perder um pedaço é perder um
    # pedaço; perder a tela é outra coisa.
    if not ind and fat_bling is None:
        return None, avisos
    if not ind:
        return {"dia": dia, "mes": mes, "ano": ano,
                "fonte_faturamento": "Bling, em tempo real",
                "sem_indicadores": True,
                "faturamento": {"realizado": fat_bling, "meta": 0.0,
                                "operacional": 0.0, "nao_operacional": 0.0},
                "cards": []}, avisos

    realizado = fat_bling if fat_bling is not None else ind["faturamento_liquido"]
    fonte_fat = "Bling, em tempo real" if fat_bling is not None         else "BASE DE VENDAS (o Bling não respondeu)"

    import financeiro_equilibrio as _eq
    comp, avisos_comp = composicao_do_mes(ano, mes, realizado)
    avisos.extend(avisos_comp)

    def _card(rotulo, sub, valor, necessario, fmt, acumula,
              maior_melhor=True, estimado=False, rodape=""):
        return {"rotulo": rotulo, "sub": sub, "realizado": valor,
                "necessario": necessario, "fmt": fmt,
                "maior_melhor": maior_melhor, "acumula": acumula,
                "estimado": estimado, "rodape": rodape}

    # ── A META DE FATURAMENTO ────────────────────────────────────────────
    # Ela não sai dos indicadores da planilha, e sim da META DE GASTOS que o
    # dono cadastra. Por isso é montada aqui e não dentro de `composicao`:
    # são duas perguntas diferentes e elas não podem virar o mesmo número.
    import equilibrio_caixa as _ec
    import meta_gastos as _mg
    try:
        _linha_meta = _mg.linha_do_mes(ano, mes)
        _meta_gastos = _linha_meta.get("meta", 0.0)
    except Exception as e:
        _meta_gastos = 0.0
        avisos.append(f"Meta de gastos: {str(e)[:100]}")
    quadro_meta, _av_meta = _ec.montar(_meta_gastos, ind.get("somas"),
                                       realizado, dias_mes=None)
    avisos.extend(_av_meta or [])

    _mb = ind["margem_bruta"]
    _ml = ind["margem_contribuicao_pct"]
    # O PONTO DE EQUILÍBRIO (dono, 07/10): meta de gastos ÷ lucro bruto médio
    # dos 3 últimos meses fechados. Era custo fixo ÷ margem com a taxa
    # operacional dos dias já passados do mês — no dia 7 ela inflava e o
    # equilíbrio de outubro saiu R$ 602.149.
    _eq_meta = _ec.ponto_de_equilibrio(_meta_gastos, _mb)

    _periodo_curto = ind.get("periodo", "") or "período lançado"
    _sub_media = f"média de {_periodo_curto}"
    # A ORIGEM VAI NO CARTAO, NAO SO NO RODAPE.
    #
    # "De onde saiu esse LPV de R$ 82,24? Que conta foi feita?" — perguntado
    # olhando para a tela. A conta esta em `base_vendas.py:188`, e o rodape
    # dizia apenas que o numero vem da BASE DE VENDAS. Qual conta, nao dizia.
    # Numero sem conta escrita e numero que ninguem confere sozinho.
    _de = f" · BASE DE VENDAS · {_periodo_curto}"

    # ── MARGEM DE CONTRIBUIÇÃO, LPV, LUCRO LÍQUIDO E UC — A PLANILHA ───────
    #
    # Conferido nas fórmulas do Controle MS do dono em 05/10:
    #     MARGEM C. (col. Y) = faturamento − custo do produto − comissão
    #                          − frete − NF − CUSTO OP. (o custo operacional
    #                          do mês, rateado pela participação da venda)
    #     LPV (col. AA)      = (custo fixo + não operacional) ÷ vendas do mês
    #                          (DIN FINANÇAS!Y53) — `lpv_mensal.lpv`
    #     UNI. CONT. (AB)    = MARGEM C. ÷ LPV  → é a UC
    # E o dono, 25/09: "considere a coluna de margem de contribuição e
    # subtraia o LPV, o que sobrar é lucro líquido".
    #
    #     lucro líquido por venda = MC por venda − LPV
    #     UC                      = MC por venda ÷ LPV
    #
    # Não conta nada duas vezes: o que já saiu na MARGEM C. é o custo
    # OPERACIONAL; o LPV é o custo FIXO. Até 05/10 o Studio chamava de LPV o
    # operacional (e o lucro líquido tirava outro custo fixo, com o teto de
    # R$ 9.500 e sem os PRONAMPs) — duas respostas para o mesmo nome.
    #
    # OS DOIS LADOS VÊM DE RELÓGIOS DIFERENTES, e isso sai escrito: a MC é a
    # média dos meses lançados, o LPV é o do mês vigente do Financeiro.
    _lpv, _lpv_origem, _lpv_atraso = _do_financeiro()
    _vendas = ind.get("vendas") or 0.0
    _mc_venda = (ind.get("margem_contribuicao") or 0.0) / _vendas if _vendas else None
    _ll_venda = (_mc_venda - _lpv) if (_mc_venda is not None and _lpv) else None
    _uc_paga = (_mc_venda / _lpv) if (_mc_venda is not None and _lpv) else None
    _de_lpv = (f" · LPV de {_lpv_origem}" if _lpv_origem and _lpv else "")
    # ── O QUE DÁ PARA SABER DO MÊS CORRENTE ──────────────────────────────
    #
    # A planilha só recebe o mês depois que ele acaba, e o dono disse que o
    # preenchimento diário "provavelmente não teremos". Então o mês corrente
    # é ESTIMADO: a margem dos meses fechados aplicada ao faturamento que o
    # Bling já sabe. Estimado sai escrito na tela — número que parece medido
    # e não é, é o que faz decisão errada.
    _lucro_estimado = round(realizado * (_mb or 0.0) / 100.0, 2)
    _sub_estimado = (f"faturado de agora × margem bruta de {_periodo_curto}"
                     if _mb else _sub_media)

    # As devoluções do mês vêm da aba `devolucoes`, preenchida no dia a dia —
    # esta é a única do bloco que é MEDIDA e não estimada.
    #
    # SÓ O MÊS, pedido do dono em 05/10: "eu quero saber o resumo do mês e
    # não dos últimos meses". Antes, mês sem devolução cadastrada caía na
    # média da BASE DE VENDAS e no top dos últimos 3 meses — e a tela parecia
    # falar do mês. Agora mês sem cadastro diz que não tem cadastro.
    _nome_mes = f"{_MESES_HOME[mes - 1]}/{ano}"
    _dev_valor, _sub_dev = 0.0, f"nenhuma cadastrada em {_nome_mes}"
    _dev_linhas_mes, _dev_todas = [], []
    try:
        import devolucoes as _dv
        _dev_todas, _, _av_dev = _dv.carregar_tudo()
        # LER NADA NÃO É "NENHUMA CADASTRADA" (15/10): com o cabeçalho fora
        # do lugar, a planilha cheia virava zero e a tela afirmava que não
        # havia devolução. Sem nenhuma linha e com aviso do leitor, a tela
        # diz que não leu.
        _nao_leu = devolucoes_nao_lidas(_dev_todas, _av_dev)
        if _nao_leu:
            _sub_dev = "não consegui ler as devoluções do Controle MS"
            avisos.append(_nao_leu)
        _do_mes = _dv.do_mes(_dev_todas, f"{ano:04d}-{mes:02d}")
        _dev_linhas_mes = _do_mes
        if _do_mes:
            _dev_valor = _dv.resumo(_do_mes)["valor"]
            _sub_dev = (f"{_nome_mes} · {len(_do_mes)} devolução(ões) "
                        "cadastrada(s)")
    except Exception as e:
        avisos.append(f"Devoluções: {str(e)[:100]}")

    # O TETO, e não um piso: devolver menos é melhor. 3% do faturado é a
    # régua que o dono citou; em jan–ago/2026 o real foi 2,54%.
    _dev_teto = round(realizado * TETO_DEVOLUCAO_PCT / 100.0, 2) or None
    return {
        # HOJE — e é isto que o bloco de gastos e o ritmo do faturamento usam.
        "dia": dia, "mes": mes, "ano": ano,
        "fonte_faturamento": fonte_fat,
        # O período da MÉDIA, que é outro. Ele existe para o número não ficar
        # sem origem: "margem de 70%" sem dizer de quando não dá para conferir.
        "periodo_indicadores": ind.get("periodo", ""),
        "meses_na_media": ind.get("meses", 0),
        "linhas_base_vendas": ind.get("linhas", 0),
        "faturamento": {
            "realizado": realizado,
            # A META É A META DE GASTOS DIVIDIDA PELO QUE CAI NA CONTA.
            #
            # Ditada pelo dono: "se eu coloquei como meta de gastos 170k…
            # tenho os custos fixos, cheques, os parciais dos cartões… o que
            # ainda será gasto consumirá da meta". A meta de gastos é TUDO o
            # que sai no mês, então a pergunta é de CAIXA, e o divisor é a
            # fatia do faturamento que sobrevive até o banco — 65,2% em
            # jun–ago/2026, depois de comissão, frete, NF e devolução.
            #
            # A conta anterior dividia pela margem de contribuição do
            # cadastro e devolvia R$ 34.865 num mês de R$ 270 mil faturados:
            # a tela dizia "R$ 151 mil acima do ritmo" quando o certo era
            # R$ 18 mil ABAIXO. Era essa leitura que decidia comprar.
            "meta": (quadro_meta or {}).get("meta") or 0.0,
            "taxa_de_entrada": (quadro_meta or {}).get("taxa_de_entrada"),
            "descontos": (quadro_meta or {}).get("descontos") or [],
            "meta_de_gastos": (quadro_meta or {}).get("meta_de_gastos") or 0.0,
            # O equilíbrio do cadastro continua vindo junto, agora como
            # SEGUNDA leitura e com nome próprio. Ele responde outra
            # pergunta — quanto custa operar — e some se for apagado daqui.
            "operacional": _eq_meta,
            "nao_operacional": _eq_meta,
            # A conta, para a tela mostrar com os números dela.
            "eq_conta": {"meta_gastos": float(_meta_gastos or 0.0),
                         "margem_bruta": _mb,
                         "periodo": ind.get("periodo", "") or ""},
        },
        "equilibrio": comp,
        "cards": [
            # ESTIMADO: a margem dos meses fechados aplicada ao faturamento
            # de AGORA. A planilha só recebe o mês corrente depois que ele
            # acaba; sem isto o cartão mostraria a média de três meses
            # atrás com cara de "hoje".
            _card("Lucro bruto", _sub_estimado, _lucro_estimado,
                  None, "brl0", False, estimado=True),
            # A régua daqui era a margem de CONTRIBUIÇÃO (29%) comparada
            # com a margem BRUTA (75%): "46 p.p. acima do necessário", com
            # duas réguas diferentes. Margem bruta não tem meta própria.
            _card("Margem bruta", "lucro bruto ÷ faturado líquido" + _de,
                  _mb or 0.0, None, "pct", False),
            _lpv_card(ind, _de, _lpv, _lpv_origem, _lpv_atraso),
            # NAO EXISTE META DE MARGEM DE CONTRIBUICAO. O dono: "mas desde
            # quando tenho meta de margem de contribuição?". A regua vinha de
            # `composicao.margem` — que e a margem USADA no calculo do ponto
            # de equilibrio, nao um alvo que alguem definiu. O cartao dizia
            # "8,8 p.p. abaixo do necessário" contra um necessario inventado.
            _card("Margem de contribuição",
                  "margem de contribuição ÷ faturado líquido" + _de, _ml or 0.0,
                  None, "pct", False),
            # LUCRO LIQUIDO = MC − LPV (dono, 25/09; planilha, col. Y e AA):
            # o que sobra da venda depois de o custo fixo dela ser pago.
            _card("Lucro líquido",
                  "(margem de contribuição por venda − LPV) × nº de vendas"
                  + _de + _de_lpv,
                  _ll_venda * _vendas if _ll_venda is not None else 0.0,
                  None, "brl0", False,
                  rodape=(f'Por venda: <b style="color:var(--ms-texto);">'
                          f'{_brl(_ll_venda)}</b> = {_brl(_mc_venda)} de margem '
                          f'− {_brl(_lpv)} de LPV'
                          if _ll_venda is not None else
                          "Falta o LPV — Gestão → Financeiro → LPV Mensal.")),
            # UC = quantas vezes a venda paga o custo fixo dela. E a mesma
            # conta da Viabilidade (`app.py:979`), e o UC_MINIMO de la e a
            # regua: abaixo de 1,0 a venda nao paga o proprio custo fixo.
            _card("UC", "margem de contribuição por venda ÷ LPV"
                  + _de + _de_lpv,
                  _uc_paga if _uc_paga is not None else 0.0,
                  1.0 if _uc_paga is not None else None, "razao", False,
                  rodape="" if _uc_paga is not None else
                  "Falta o LPV — preencha em Gestão → Financeiro."),
            # DEVOLVER MAIS É PIOR. O cartão estava marcado como "maior é
            # melhor": com uma régua de verdade, ele ficaria verde no mês em
            # que mais produto voltou.
            _card("Devoluções", _sub_dev, _dev_valor, _dev_teto, "brl0",
                  False, maior_melhor=False),
            # "Peças por pedido" (unidades ÷ vendas) SAIU em 05/10: o dono
            # não usava. O nome "UC" continua sendo só o da Viabilidade.
        ],
        # O PAINEL DE UMA TELA (layout aprovado em 05/10): os mesmos números
        # dos cartões acima, com os % que o dono pediu ao lado dos R$.
        "painel": _painel(ind, realizado, _lucro_estimado, _mb, _mc_venda,
                          _ll_venda, _vendas, _lpv, _lpv_origem, _lpv_atraso,
                          _uc_paga, _dev_valor, _sub_dev, _dev_teto,
                          _dev_linhas_mes, _dev_todas, _periodo_curto,
                          ),
    }, avisos


def pagina(usuario_logado=None, dados=None):
    # A HOME TEM A FONTE E A PALETA DO LAYOUT APROVADO (05/10), sobre o
    # cinza do Studio. O fundo da página NÃO é mais trocado: o dono pediu de
    # volta o cinza do sistema.
    st.markdown(
        "<style>@import url('https://fonts.googleapis.com/css2?family=Manrope:"
        "wght@400;500;600;700;800&display=swap');</style>",
        unsafe_allow_html=True)
    # SEM TÍTULO "Home" NEM LEGENDA (dono, 06/10): "não precisa estar escrito
    # Home ali, já estou na home" — e os gráficos sobem o máximo possível.
    # O painel já abre com o mês e a fonte dos números, que é o que orienta.

    # OS NÚMEROS DE VERDADE, sem ninguém pedir.
    #
    # A tela nasceu com dados de exemplo, para aprovar o layout, e o layout foi
    # aprovado há tempo. Manter o exemplo depois disso é pior do que não ter
    # tela: o número inventado é plausível, fica bonito ao lado dos outros, e
    # alguém decide em cima dele.
    # OS LEMBRETES DE PAGAMENTO, NO TOPO (dono, 15/10): antes de tudo, e
    # fora da leitura do Bling — indicador fora do ar não esconde o que
    # vence hoje.
    try:
        import lembretes as _lem
        import placar_core as _pc_lem
        _lem.mostrar(st, usuario_logado, datetime.now(_pc_lem.FUSO).date())
    except Exception as _e_lem:
        st.warning(f"Não consegui montar os lembretes de pagamento: "
                   f"{type(_e_lem).__name__}")

    # AS INTEGRAÇÕES, LOGO ABAIXO (dono, 30/12: «tudo o que pode parar de
    # funcionar vai para URGENTES»). Só lê o que a conferência diária guardou;
    # a rede roda numa thread (saude_integracoes.py).
    try:
        import saude_integracoes as _si
        import placar_core as _pc_si
        _si.faixa(st, datetime.now(_pc_si.FUSO))
    except Exception as _e_si:
        st.caption(f"Não consegui mostrar a conferência das integrações: "
                   f"{type(_e_si).__name__}")

    _avisos = []
    if dados is None:
        import placar_core as _pc
        _agora = datetime.now(_pc.FUSO)
        with st.spinner("Lendo o Bling e a BASE DE VENDAS…"):
            dados, _avisos = dados_reais(_agora.year, _agora.month, _agora.day)

    if dados is None:
        st.error(
            "**Não consegui montar os indicadores.** Eles vêm do Bling (o "
            "faturamento de agora) e da aba BASE DE VENDAS do Controle MS "
            "(lucro, margem e UC). Enquanto uma das duas não responde, a "
            "tela prefere não mostrar número nenhum a mostrar um número que "
            "parece certo.")
        for _a in (_avisos or []):
            st.caption(f"· {_a}")
        return

    d = dados

    if d.get("sem_indicadores"):
        st.warning(
            "**Os indicadores estão fora do ar, o resto não.** Lucro, margem, "
            "UC e a meta de faturamento vêm da aba BASE DE VENDAS do "
            "Controle MS, e ela não respondeu. O faturamento de agora e o "
            "bloco de gastos continuam valendo.")
        for _a in (_avisos or []):
            st.caption(f"· {_a}")
        st.metric("Faturado no mês", _brl(d["faturamento"]["realizado"], 0))
        st.markdown("---")
        _bloco_gastos(usuario_logado, d)
        return

    _, _, _, dia, dias = ritmo(d)
    # UMA TELA SÓ (layout aprovado pelo dono em 05/10): tudo o que decide o
    # mês aparece sem rolar. Em cima, faturamento e os indicadores; embaixo,
    # a meta de gastos (mercadoria em destaque) e as devoluções. O detalhe
    # dos gastos continua inteiro, num expander logo abaixo.
    p = d.get("painel") or {}
    try:
        _q, _err_g = _resumo_gastos(int(d["ano"]), int(d["mes"]))
    except Exception as e:
        _q, _err_g = None, [str(e)[:120]]
    # O comprometido do quadro de gastos vai também ao balanço: é ele que
    # dá o equilíbrio REAL embaixo do da meta (`_linha_do_real`).
    d["faturamento"]["comprometido"] = (_q or {}).get("total")
    _MESES_H = ("Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
                "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro")
    _titulo = (f'{_MESES_H[int(d["mes"]) - 1]} {d["ano"]} '
               f'<span style="font-size:13px;font-weight:500;color:{SEC};">'
               f'· Dia {dia} de {dias} · Atualizado agora</span>')
    _fontes = (f'Faturamento: {d.get("fonte_faturamento") or "Bling"} · Margens: '
               f'média {d.get("periodo_indicadores") or "—"} da BASE DE VENDAS')
    # AS PLATAFORMAS E O DIA A DIA (19/10), da MESMA leitura do Bling que deu
    # o faturamento acima: `faturamento_do_mes_total` guarda 5 min por conta,
    # então esta chamada não vai à rede de novo na mesma passada.
    _plats = []
    try:
        import bling_api as _bl_h
        _tot_b, _ = _bl_h.faturamento_do_mes_total(int(d["ano"]), int(d["mes"]))
        _plats = faturamento_por_plataforma(_tot_b)
        _pd = {}
        for _r in ((_tot_b or {}).get("por_conta") or {}).values():
            for _k, _v in (_r.get("por_dia") or {}).items():
                _pd[_k] = _pd.get(_k, 0.0) + float(_v or 0.0)
        d["faturamento"]["serie"] = serie_do_mes(_pd, d["ano"], d["mes"], dias)
    except Exception:
        pass
    import equilibrio_caixa as _ec_s
    _eq_r = (_ec_s.ponto_de_equilibrio(
        d["faturamento"].get("comprometido"),
        (d["faturamento"].get("eq_conta") or {}).get("margem_bruta"))
        if d["faturamento"].get("comprometido") is not None else None)
    _saldo = saldo_do_mes(_q, d["faturamento"].get("realizado"), _eq_r)
    st.markdown(_grade_painel(_html_faturamento(d), _html_indicadores(p, _plats),
                              _html_gastos(_q, _err_g, _saldo), _html_devolucoes(p),
                              titulo=_titulo, fontes=_esc(_fontes)),
                unsafe_allow_html=True)
    # O CLIQUE NUM QUADRADO OU NUMA LINHA DOS GASTOS: um botão escondido por
    # alvo, apertado pela ponte de `clique` — rerun, sem recarregar a página.
    # Endereço antigo (`?hg_abrir=`, de quando eram links) só é limpo.
    try:
        if "hg_abrir" in st.query_params:
            del st.query_params["hg_abrir"]
    except Exception:
        pass
    import clique as _clq_h
    _abrir = _clq_h.botoes("hg", list(LINHAS_DO_QUADRO) + [
        "fin:" + f for f, _v in ((_q or {}).get("ja_por") or [])[:5]])
    if _abrir:
        _abrir_linha_gastos(_abrir, d["ano"], d["mes"])

    # DE ONDE VEIO CADA NÚMERO. Sem isto, os dois faturamentos que não batem
    # viram uma discussão sem saída — a planilha é de tempos em tempos, o
    # Bling é agora, e os dois estão certos no que cada um mede.
    if d.get("fonte_faturamento"):
        _per = d.get("periodo_indicadores") or ""
        _n = d.get("meses_na_media") or 0
        st.caption(
            f"**Faturamento:** {d['fonte_faturamento']}.  \n"
            f"**Lucro, margem e UC:** média de "
            f"{_n} mês(es) — **{_per}** — da aba BASE DE VENDAS do Controle MS"
            + (f", {d['linhas_base_vendas']} venda(s)"
               if d.get("linhas_base_vendas") else "")
            + ". O mês corrente ainda não foi lançado lá; um mês pela metade "
              "não descreve o negócio.  \n"
            "**LPV:** (custo fixo + folha da gerência + assinaturas + não "
            "operacional) ÷ vendas, do último mês fechado — "
            "Gestão → Financeiro → LPV Mensal; o digitado só vale quando não "
            "há cálculo.  \n"
            f"**Gastos:** o mês corrente, dos extratos — detalhe abaixo.")
    for _a in (_avisos or []):
        st.warning(_a)

    st.caption(
        f"Mês de referência {d['mes']:02d}/{d['ano']}, fechado no dia "
        f"{dia} de {dias}. O **ritmo** reparte a meta em partes iguais pelos "
        "dias corridos do mês, e a **projeção** é o ritmo médio vezes os "
        "dias do mês — um método só, porque duas projeções discordando na "
        "mesma tela não informam, escolhem por você.")

    # BOLETOS, QUANDO HOUVER (dono, 13/10). Mesma leitura dos cheques que o
    # quadro de gastos acabou de fazer — `cheques.carregar` tem cache.
    try:
        import cheques as _ch_h
        import placar_core as _pc_h
        _bols = boletos_em_aberto(_ch_h.carregar(),
                                  datetime.now(_pc_h.FUSO).date())
    except Exception:
        _bols = []
    if _bols:
        st.markdown(f"#### 🧾 Boletos · {_brl(sum(b['valor'] for b in _bols), 0)}"
                    f" em aberto")
        st.dataframe(_bols, use_container_width=True, hide_index=True,
                     column_config=_rot.config(
                         ["vencimento", "beneficiário", "valor", "situação"],
                         st, tipos={"valor": "brl"}))



# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import inspect
    s_home = open(__file__, encoding="utf-8").read()
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    ok("real sai no formato brasileiro", _brl(148320, 0) == "R$ 148.320")
    ok("porcentagem sai com uma casa", _fmt(12.4, "pct") == "12,4%")
    ok("a unidade de contribuição sai como razão", _fmt(1.8, "razao") == "1,8/1")
    ok("o exemplo tem os seis cartões", len(EXEMPLO["cards"]) == 6)
    ok("todo cartão diz para que lado é melhor e se acumula",
       all("maior_melhor" in c and "acumula" in c for c in EXEMPLO["cards"]))
    ok("todo rótulo começa com maiúscula",
       all(c["rotulo"][0].isupper() for c in EXEMPLO["cards"]))
    ok("no exemplo ilustrado, todo cartão bate o necessário",
       all(atingiu(c) for c in EXEMPLO["cards"]))
    ok("o não operacional é sempre maior que o operacional",
       EXEMPLO["faturamento"]["nao_operacional"]
       > EXEMPLO["faturamento"]["operacional"])
    ok("a meta do mês fica acima do não operacional",
       EXEMPLO["faturamento"]["meta"]
       > EXEMPLO["faturamento"]["nao_operacional"])
    # A meta ilustrada tem que ser COERENTE com a conta nova, senao o
    # exemplo ensina errado quem abre o arquivo para entender a tela.
    ok("no exemplo, meta = meta de gastos ÷ taxa de entrada",
       abs(EXEMPLO["faturamento"]["meta"]
           - EXEMPLO["faturamento"].get("meta_de_gastos", 0.0)
           / (EXEMPLO["faturamento"].get("taxa_de_entrada") or 1)) < 1.0)

    # As margens em % e os lucros em R$ sao o MESMO fato em duas unidades: se
    # um dia discordarem, a tela mente em dois cartoes vizinhos.
    _c = {c["rotulo"]: c for c in EXEMPLO["cards"]}
    _fat = EXEMPLO["faturamento"]["realizado"]
    for _lucro, _margem in (("Lucro bruto", "Margem bruta"),
                            ("Lucro líquido", "Margem líquida")):
        for _campo in ("realizado", "necessario"):
            _esperado = _c[_lucro][_campo] / _fat * 100
            ok(f"{_margem} bate com {_lucro} ({_campo})",
               abs(_esperado - _c[_margem][_campo]) < 0.06)

    # Ritmo: meta repartida pelos dias CORRIDOS, e a projecao saindo do
    # proprio ritmo — nunca de um numero escrito a mao em outro lugar.
    # `agora` entra de fora para o teste nao depender do relogio — sem ele a
    # fracao do mes seria a de hoje e a conferencia daria resultado diferente
    # a cada execucao, que e o teste que nao serve para nada.
    from datetime import datetime as _dt
    import equilibrio_caixa as _eq_c
    _MEIO = _dt(2026, 9, 14, 12, 0, tzinfo=_eq_c.FUSO)     # dia 14, meio-dia
    _EX = dict(EXEMPLO, agora=_MEIO)
    _alvo, _dia_a_dia, _proj, _dia, _dias = ritmo(_EX)
    ok("setembro tem 30 dias", _dias == 30)
    # 13 dias fechados + meio dia = 13,5/30, e NAO 14/30. A diferenca e meio
    # dia de meta que a tela cobrava antes de o dia acontecer.
    _f = (13 + 0.5) / 30
    _meta_ex = EXEMPLO["faturamento"]["meta"]
    ok("o ritmo do dia 14 ao meio-dia é 13,5/30 da meta",
       abs(_alvo - _meta_ex * _f) < 0.01)
    ok("e NAO é 14/30 — isso cobrava o dia inteiro logo que ele comecava",
       abs(_alvo - _meta_ex * 14 / 30) > 1_000)
    ok("o ritmo médio é o faturado dividido pelos dias corridos",
       abs(_dia_a_dia - 148_320 / 14) < 0.01)
    ok("a projeção é o realizado esticado pela fração do mês",
       abs(_proj - 148_320 / _f) < 0.01)
    _FIM = _dt(2026, 9, 30, 23, 59, 59, tzinfo=_eq_c.FUSO)
    ok("no último instante do mês, o alvo encontra a meta",
       abs(ritmo(dict(EXEMPLO, dia=30, agora=_FIM))[0] - _meta_ex) < 60)
    ok("e a projeção encontra o realizado",
       abs(ritmo(dict(EXEMPLO, dia=30, agora=_FIM))[2] - 148_320) < 60)
    ok("um dia além do fim do mês não estica a projeção",
       abs(ritmo(dict(EXEMPLO, dia=44, agora=_FIM))[2] - 148_320) < 60)

    # O que ACUMULA se estica; o que ja e media fecha onde esta. Esticar uma
    # razao pelo tempo daria um numero sem significado.
    ok("o lucro em R$ se estica pelos dias que faltam",
       abs(projetar(102_340.80, 14, 30, True) - 102_340.80 / 14 * 30) < 0.01)
    ok("a margem em % fecha onde está",
       projetar(69.0, 14, 30, False) == 69.0)
    ok("só os lucros em R$ acumulam",
       [c["rotulo"] for c in EXEMPLO["cards"] if c["acumula"]]
       == ["Lucro bruto", "Lucro líquido"])

    # As tres cores sao ESTADO: cada barra mostra uma so, e sempre com frase.
    ok("as três cores de estado são distintas",
       len({VERDE, AMARELO, VERMELHO}) == 3)

    # ── A meta por quadrimestre, como a planilha dele calcula ────────────
    ok("janeiro a abril sao o 1o quadrimestre",
       all(meta_do_mes(m) == 211_283.28 for m in (1, 2, 3, 4)))
    ok("maio a agosto, o 2o",
       all(meta_do_mes(m) == 219_222.19 for m in (5, 6, 7, 8)))
    ok("setembro a dezembro, o 3o",
       all(meta_do_mes(m) == 250_831.99 for m in (9, 10, 11, 12)))
    ok("mes que nao existe nao inventa meta", meta_do_mes(13) is None)
    ok("nem texto", meta_do_mes("setembro") is None)

    # ── OS TRES RELOGIOS NAO PODEM SE MISTURAR ───────────────────────────
    #
    # A Home usa a media dos 3 ultimos meses LANCADOS para lucro e margens,
    # mas `ano`/`mes` tem de continuar sendo os de HOJE: o bloco de gastos le
    # `d["mes"]`, e se ele herdasse o mes da media o dono olharia gasto de mes
    # fechado achando que e o de agora — numero errado em silencio, que e o
    # erro mais caro que existe nesta tela.
    import ast as _ast_home
    _fonte_home = open(__file__, encoding="utf-8").read()
    _arv_home = _ast_home.parse(_fonte_home)
    _dr = next(n for n in _ast_home.walk(_arv_home)
               if isinstance(n, _ast_home.FunctionDef) and n.name == "dados_reais")
    _chaves = set()
    for _n in _ast_home.walk(_dr):
        if isinstance(_n, _ast_home.Dict):
            for _k in _n.keys:
                if isinstance(_k, _ast_home.Constant) and isinstance(_k.value, str):
                    _chaves.add(_k.value)
    ok("a Home devolve dia/mes/ano, que sao os de HOJE",
       {"dia", "mes", "ano"} <= _chaves)
    ok("e o periodo da media vai num campo PROPRIO, separado",
       "periodo_indicadores" in _chaves and "meses_na_media" in _chaves)

    # `dados_reais` pede a MEDIA, e nao um mes so.
    _corpo = _fonte_home[_fonte_home.index("def dados_reais"):
                         _fonte_home.index("def pagina(")]
    ok("os indicadores vem da media recente", "media_recente" in _corpo)
    ok("e nao de um mes solto", "_bv.do_mes(" not in _corpo)

    # O bloco de gastos continua no mes de hoje.
    _bg = _fonte_home[_fonte_home.index("def _bloco_gastos"):]
    # ── A META E O PONTO DE EQUILIBRIO, E ELE VEM DO CADASTRO ───────────
    #
    # O defeito: `linhas_de_equilibrio()` sem argumento usa as constantes
    # chumbadas de 2026. O que o dono cadastra nao chegava a conta.
    _corpo_dr = inspect.getsource(dados_reais)
    ok("a Home nao usa mais as constantes de equilibrio",
       "linhas_de_equilibrio()" not in _corpo_dr)
    ok("ela monta a composicao do mes", "composicao_do_mes(" in _corpo_dr)
    # A META DE FATURAMENTO SAI DA META DE GASTOS, e nao mais da margem de
    # contribuicao do cadastro. A conta velha devolvia R$ 34.865 num mes de
    # R$ 270 mil faturados, e a tela dizia "R$ 151 mil acima do ritmo"
    # quando o certo era R$ 18 mil ABAIXO. Se alguem religar a meta na
    # composicao, esta linha reprova.
    ok("a meta vem da meta de gastos cadastrada",
       "meta_gastos" in _corpo_dr and "linha_do_mes(" in _corpo_dr)
    ok("dividida pelo que cai na conta", "equilibrio_caixa" in _corpo_dr)
    ok("e NAO mais pela margem de contribuicao do cadastro",
       '"meta": comp.get("equilibrio' not in _corpo_dr)
    # O equilibrio do cadastro continua vindo — como SEGUNDA leitura, nao
    # como meta. Apagar isto tiraria da tela quanto custa operar.
    ok("o equilibrio do cadastro continua na tela, com nome proprio",
       "composicao_do_mes(" in _corpo_dr and "operacional" in _corpo_dr)

    # ── CARTAO SEM REGUA NAO DA VEREDITO ────────────────────────────────
    #
    # Quatro cartoes passavam o proprio valor como "necessario" e diziam
    # "acima do necessario" para sempre. Eram dados de exemplo que ficaram.
    _corpo_cards = inspect.getsource(dados_reais)
    ok("nenhum cartao usa o proprio valor como regua",
       'ind["lucro_bruto"],\n                  ind["lucro_bruto"]' not in _corpo_cards
       and 'ind["uc"] or 0.0, ind["uc"] or 0.0' not in _corpo_cards
       and 'ind["lpv"] or 0.0,\n                  ind["lpv"] or 0.0' not in _corpo_cards)
    ok("devolver MAIS nao conta como bom",
       "maior_melhor=False" in _corpo_cards)
    ok("o lucro do mes corrente sai marcado como estimado",
       "estimado=True" in _corpo_cards)
    ok("e a regua de devolucao e um TETO sobre o faturado",
       "TETO_DEVOLUCAO_PCT" in _corpo_cards)

    _sem = {"rotulo": "LPV", "sub": "x", "realizado": 84.73,
            "necessario": None, "fmt": "brl", "maior_melhor": True,
            "acumula": False}
    _html = _card(_sem, 14, 30)
    ok("cartao sem regua nao desenha barra nem veredito",
       "necessário" not in _html.lower() and "✔" not in _html)
    ok("mas mostra o numero", "84,73" in _html)
    ok("e diz que nao ha meta", "Sem meta definida" in _html)
    ok("com 'estimado', a palavra aparece no cartao",
       "estimado" in _card(dict(_sem, estimado=True), 14, 30))

    # CARTAO DE TETO SE LE AO CONTRARIO. Devolucao de R$ 4.429 contra um teto
    # de R$ 5.359 esta ABAIXO do teto — e a tela dizia "acima do necessario".
    _teto = {"rotulo": "Devoluções", "sub": "x", "realizado": 4_429.10,
             "necessario": 5_359.00, "fmt": "brl0", "maior_melhor": False,
             "acumula": False}
    _h = _card(_teto, 23, 30)
    ok("dentro do teto, o cartao diz ABAIXO do teto",
       "abaixo do teto" in _h and "acima do necessário" not in _h)
    ok("e chama a regua de Teto, nao de Necessario",
       "Teto" in _h and "Necessário" not in _h)
    _h2 = _card(dict(_teto, realizado=9_000.0), 23, 30)
    ok("passando do teto, ele grita", "ACIMA DO TETO" in _h2)
    ok("e fica vermelho", VERMELHO in _h2)

    # UMA FONTE FORA DO AR NAO DERRUBA A TELA. No ambiente de testes o Drive
    # nao entregou o Controle MS e a Home virou uma caixa vermelha, escondendo
    # o faturamento e o bloco de gastos, que estavam inteiros.
    _dr = inspect.getsource(dados_reais)
    ok("sem BASE DE VENDAS, a tela ainda entrega o que tem",
       '"sem_indicadores": True' in _dr)
    ok("so devolve None quando as DUAS fontes falham",
       "if not ind and fat_bling is None:" in _dr)
    _pg = inspect.getsource(pagina)
    ok("e a pagina desenha os gastos mesmo sem indicadores",
       'd.get("sem_indicadores")' in _pg and "_bloco_gastos(" in _pg)

    _corpo_cp = inspect.getsource(composicao_do_mes)
    ok("a composicao le o custo fixo, as assinaturas e as duas folhas",
       "_partes_fixas(" in _corpo_cp)
    # O resumo por finalidade saiu daqui para uma funcao cacheada a parte —
    # e a mais cara das quatro leituras, e rodava a cada clique na Home.
    ok("e os gastos por finalidade do mes",
       "_gastos_por_finalidade(" in _corpo_cp)
    ok("que sao lidos uma vez e guardados",
       "cache_data" in s_home.split("def _gastos_por_finalidade")[0][-200:])
    ok("finalidade nao classificada vira aviso, e nao some",
       "desconhecidas" in _corpo_cp)

    _corpo_pf = inspect.getsource(_partes_fixas)
    ok("cada leitura de planilha falha sozinha",
       _corpo_pf.count("except Exception") >= 4)
    ok("e a que falha vira aviso", _corpo_pf.count("avisos.append") >= 4)
    ok("as quatro leituras sao cacheadas",
       "cache_data" in s_home.split("def _partes_fixas")[0][-200:])

    ok("os gastos continuam saindo do mes de referencia da Home",
       'd or {}).get("mes")' in _bg)

    # ── DOIS ROTULOS NO MESMO PONTO NAO INFORMAM NENHUM DOS DOIS ────────
    #
    # Em 25/09 a tela imprimiu "▲ Nãopoperacionall": Operacional e Não
    # operacional caem no MESMO x sempre que o mes nao tem PRONAMP
    # classificado, e um foi impresso por cima do outro.
    _r_junto = _rotulos([(14.5, "Operacional"), (14.5, "Não operacional"),
                         (94.3, "Meta")])
    ok("dois marcadores no mesmo ponto viram UM rótulo",
       _r_junto.count("<span") == 2)
    ok("e a frase mostra os dois nomes",
       "Operacional = Não operacional" in _r_junto)
    ok("o ▲ aparece uma vez por rótulo, e não por nome",
       _r_junto.count("▲") == 2)
    _r_longe = _rotulos([(10.0, "Operacional"), (40.0, "Não operacional"),
                         (90.0, "Meta")])
    ok("marcadores separados continuam separados",
       _r_longe.count("<span") == 3 and " = " not in _r_longe)
    ok("rótulo no fim da régua não transborda",
       "translateX(-100%)" in _rotulos([(97.0, "Meta")]))
    ok("nem no começo", "translateX(0)" in _rotulos([(1.0, "Meta")]))
    ok("e no meio ele continua centrado",
       "translateX(-50%)" in _rotulos([(50.0, "Meta")]))

    # E O RODAPE EXPLICA A COINCIDENCIA, em vez de repetir o numero duas
    # vezes como se fosse erro de leitura.
    # 07/10: o rodapé mostra a conta do equilíbrio com os números dela.
    _txt = _linha_do_equilibrio({"faturamento": {
        "operacional": 201884.25,
        "eq_conta": {"meta_gastos": 150000.0, "margem_bruta": 74.3,
                     "periodo": "jul-set/2026"}}})
    # Texto curto (layout aprovado em 13/10): a meta e o lucro bruto.
    ok("o rodapé mostra meta ÷ lucro bruto, curto",
       _txt == "Equilíbrio da meta: R$ 150.000 ÷ lucro bruto 74,3%")

    # ── ONDE O MES FECHA CONTRA A META ──────────────────────────────────
    #
    # A tela dizia "fecha em R$ 233.725" e deixava a subtracao para quem le.
    _abaixo = _projecao_contra_a_meta(233_725.0, 265_542.0, VERMELHO)
    ok("abaixo da meta, a distância sai escrita",
       "31.817" in _abaixo and "abaixo da meta" in _abaixo)
    ok("e com a seta para baixo", "▼" in _abaixo and "▲" not in _abaixo)
    _acima = _projecao_contra_a_meta(280_000.0, 265_542.0, VERDE)
    ok("acima, o texto inverte", "acima da meta" in _acima and "▲" in _acima)
    ok("sem meta, não inventa comparação",
       _projecao_contra_a_meta(200_000.0, 0.0, VERDE) == "")

    # ── O CADASTRO MANDA, O EXTRATO CONFERE ─────────────────────────────
    #
    # Dito pelo dono em 25/09: "por que o sistema esta utilizando os gastos
    # via extrato para calcular meu custo fixo se ja montamos o que ele
    # compoe? O extrato e somente para conferir". Com extrato pendente, a
    # regra antiga (`max`) fazia o mes mal comecado mandar no numero.
    _corpo_comp = inspect.getsource(composicao_do_mes)
    ok("sem custo fixo cadastrado, a tela diz que falta cadastrar",
       "cadastro_vazio" in _corpo_comp)
    ok("e o aviso manda preencher, em vez de dizer que o número está certo",
       "não está cadastrado" in _corpo_comp
       and "O número está certo" not in _corpo_comp)
    ok("extrato acima do cadastro vira pedido de correção DO CADASTRO",
       "extrato_passou_o_cadastro" in _corpo_comp
       and "desatualizado" in _corpo_comp)

    # E A BARRA NAO DESENHA O QUE NAO EXISTE. Um marcador no zero nao diz
    # "nao sei": diz que a operacao se paga com R$ 0 faturado.
    _x = lambda v: min(max(v / 300_000.0 * 100, 0), 100)
    ok("sem equilíbrio, só a meta é marcada",
       _marcas_da_regua(_x, 0.0, 0.0, 265_542.0) == [(_x(265_542.0), "Meta")])
    ok("com equilíbrio, os três aparecem",
       len(_marcas_da_regua(_x, 40_834.0, 60_000.0, 265_542.0)) == 3)
    # 07/10: os rótulos não podem encostar nas linhas vizinhas — o do
    # equilíbrio vai para baixo da linha, o da meta para a esquerda.
    _src_fat = inspect.getsource(_html_faturamento)
    # 15/10 (opção C): os nomes numa coluna à esquerda, afastados.
    ok("nomes perto um do outro ficam afastados, na mesma ordem",
       _espalhar([30.0, 34.0, 31.0]) == [30.0, 64.0, 47.0]
       and _espalhar([10.0, 60.0]) == [10.0, 60.0])
    ok("o gráfico usa o afastamento e a coluna dos nomes",
       "_espalhar([m[0] for m in marcas])" in _src_fat
       and 'translate({LW:.0f},0)' in _src_fat)
    ok("e sem meta o rodapé diz onde cadastrar a meta de gastos",
       "cadastre a meta de gastos" in _linha_do_equilibrio({}))
    _dr_comp = inspect.getsource(dados_reais)
    ok("o equilíbrio é meta de gastos ÷ lucro bruto, e ausente chega como None",
       '"operacional": _eq_meta,' in _dr_comp
       and "_ec.ponto_de_equilibrio(_meta_gastos, _mb)" in _dr_comp
       and "_eq_meta or 0.0" not in _dr_comp)

    # ── O BALANÇO MENSAL (layout aprovado em 05/10) ─────────────────────
    # Desenhado de verdade, com o EXEMPLO do módulo no formato que
    # `dados_reais` monta — e não procurando texto no código da função.
    _d_fat = {**EXEMPLO, "dia": 5, "mes": 10, "ano": 2026}
    _h_fat = _html_faturamento(_d_fat)
    ok("o quadro do topo se chama Balanço mensal e diz que é tempo real",
       "Balanço mensal · faturamento em tempo real" in _h_fat)
    ok("e não mais pelo nome antigo",
       ("Faturamento × ponto" + " de equilíbrio × meta") not in _h_fat)
    # 20/10: cada linha com o VALOR do alvo e quanto falta (desfaz o "só o
    # nome" de 19/10, a pedido do dono).
    # 09/11: SÓ OS GASTOS DE VERDADE. A meta digitada e o equilíbrio dela
    # saíram do gráfico e da tela; a régua é o equilíbrio real.
    # Os gastos do mês na forma de `dados_reais` (comprometido e a margem
    # bruta dos meses fechados) — os números do print do dono de 09/11.
    _h_fat = _html_faturamento({**_d_fat, "faturamento": {
        **_d_fat["faturamento"], "realizado": 58747.0, "comprometido": 155442.0,
        "eq_conta": {**(_d_fat["faturamento"].get("eq_conta") or {}), "margem_bruta": 74.27}}})
    ok("o gráfico traz só o equilíbrio real, com o valor e quanto falta (dono, 09/11)",
       ">Equilíbrio real R$ " in _h_fat and ">Meta do mês" not in _h_fat
       and ">Ponto de equilíbrio" not in _h_fat
       and (" · falta R$ " in _h_fat or " · atingido" in _h_fat))
    ok("rotulo_da_linha: falta quando abaixo, atingido quando passou",
       rotulo_da_linha("Meta do mês", 235331, 144082) == f"Meta do mês {_brl(235331, 0)} · falta {_brl(91249, 0)}"
       and rotulo_da_linha("Ponto de equilíbrio", 100000, 144082).endswith("· atingido"))
    ok("a caixa da meta de gastos saiu; fica a do real",
       "Projeção · pela meta de gastos" not in _h_fat and "Real · pelos gastos" in _h_fat
       and "Falta para a meta" not in _h_fat)
    ok("o selo diz se o ritmo fecha acima ou abaixo do equilíbrio real",
       "do equilíbrio real</span>" in _h_fat and "sem meta cadastrada" not in _h_fat)
    ok("_caixa abre a caixa com o título na cor dela (a do real continua)",
       _caixa("Real · pelos gastos do mês", VERDE).endswith(
           f'color:{VERDE};">Real · pelos gastos do mês</div>')
       and _h_fat.count("Real · pelos gastos do mês") == 1)
    ok("sem gastos lidos, o selo diz isso em vez de inventar",
       "sem gastos do mês lidos" in _html_faturamento(
           {**_d_fat, "faturamento": {**_d_fat["faturamento"], "comprometido": None}}))
    ok("o balanço não tem quebra de linha (markdown fecharia o HTML)",
       "\n" not in _h_fat)
    ok("a legenda não explica a filosofia do painel",
       "ponto de equilíbrio vem primeiro" not in _pg)

    # ── CADA CARTAO CARREGA A CONTA E A FONTE ───────────────────────────
    #
    # "De onde saiu esse LPV de R$ 82,24? Que conta foi feita?" — a resposta
    # esta em `base_vendas.py:188` e agora esta tambem no cartao.
    # (O LPV saiu desta lista: ele nao e uma razao da BASE DE VENDAS. Ver o
    # bloco proprio dele, logo abaixo.)
    ok("a margem de contribuição diz a conta dela",
       "margem de contribuição ÷ faturado líquido" in _corpo_cards)
    ok("e a margem bruta", "lucro bruto ÷ faturado líquido" in _corpo_cards)
    # "Peças por pedido" (unidades ÷ vendas) saiu em 05/10, a pedido do dono.
    ok("o cartão de peças por pedido saiu",
       "unidades ÷ nº de vendas" not in _corpo_cards)
    # `\b` porque "+ _de" tambem casa dentro de "+ _de_lpv", e a guarda
    # contaria o mesmo cartao duas vezes.
    import re as _re_home
    ok("todo cartão da BASE DE VENDAS diz de que aba e período vem",
       len(_re_home.findall(r"\+ _de\b", _corpo_cards)) == 4
       and "BASE DE VENDAS · " in _corpo_cards)

    # ── O LPV E O CUSTO FIXO POR VENDA, E SO ELE ────────────────────────
    #
    # A Home mostrava R$ 82,24 — lucro bruto ÷ vendas — com o nome LPV.
    # O dono: "Eu nao disse que o LPV era o meu custo fixo dividido pelo
    # numero de vendas?". Disse, e esta no repositorio desde antes desta
    # tela: financeiro.py:261, chat_assistente.py:115, app.py:1533.
    _corpo_fin = inspect.getsource(_do_financeiro)
    _corpo_lpv = inspect.getsource(_lpv_card)
    ok("o LPV vem do Financeiro", "lpv_vigente(" in _corpo_fin)
    ok("e é lido UMA vez para os três cartões que dependem dele",
       _corpo_cards.count("_do_financeiro()") == 1
       and "lpv_vigente(" not in _corpo_cards)
    ok("e NÃO do lucro por venda da BASE DE VENDAS",
       'ind["lucro_por_venda"]' not in _corpo_cards
       and ("ind[" + '"lpv"]') not in _corpo_cards)
    # O LPV É CUSTO FIXO + NÃO OPERACIONAL ÷ VENDAS (planilha do dono,
    # DIN FINANÇAS!Y53, conferida em 05/10). O C.O é outra conta.
    # O RÓTULO QUE A TELA MOSTRA, e não o código-fonte: o docstring cita a
    # definição antiga para contar a história, e a guarda se acharia nele.
    _sub_lpv = (_lpv_card({}, "", 19.47, "Setembro/2026 · calculado", 0)["sub"]
                + " " + _lpv_card({}, "", None, "", 0)["sub"])
    # 05/10, na planilha do dono: LPV = (custo fixo + não operacional) ÷
    # vendas. O cartão dizia "custo operacional" — a outra conta.
    ok("o cartão diz que o LPV é custo fixo + não operacional por venda",
       "custo fixo + não operacional por venda" in _sub_lpv
       and "custo operacional" not in _sub_lpv)
    ok("diz de que mês o LPV veio", "origem" in _corpo_lpv)
    ok("e avisa quando ele está atrasado",
       "meses_de_atraso_lpv(" in _corpo_fin and "atrasado" in _corpo_lpv)
    ok("o lucro por venda não some — desce para o rodapé",
       "Lucro por venda" in _corpo_lpv)
    ok("Financeiro fora do ar não derruba a tela",
       "except Exception" in _corpo_fin
       and "Gestão → Financeiro" in _corpo_lpv)
    # ── O QUE ENTRA NA LISTA DE CARTOES ENTRA COMO DICIONARIO ───────────
    #
    # ISTO DERRUBOU A HOME EM PRODUCAO, em 25/09. `_lpv_card` devolvia o
    # cartao JA RENDERIZADO, e `pagina` monta a grade com `_card(c, ...)`
    # para cada item de `d["cards"]`. O item que ja era texto chegava ao
    # renderizador como string: `c["realizado"]` num str e
    # "TypeError: string indices must be integers, not 'str'".
    #
    # Os auto-testes nao pegaram porque conferiam o HTML de `_lpv_card`
    # isolado — o unico lugar onde o tipo errado parecia certo. A guarda
    # agora confere o TIPO e atravessa o renderizador de verdade.
    _esp_lpv = _lpv_card({"lucro_por_venda": 82.24},
                         " · BASE DE VENDAS · jun-ago/2026", 19.68,
                         "Junho/2026", 3)
    ok("o cartão de LPV é uma especificação, e não HTML",
       isinstance(_esp_lpv, dict))
    ok("com todas as chaves que o renderizador lê",
       {"rotulo", "sub", "realizado", "necessario", "fmt", "maior_melhor",
        "acumula"} <= set(_esp_lpv))
    ok("e sem LPV também", isinstance(_lpv_card({}, "", None, "", 0), dict))
    _h_lpv = _card(_esp_lpv, 25, 30)          # como a pagina faz
    ok("o número grande do cartão é o LPV do Financeiro", "19,68" in _h_lpv)
    ok("e os R$ 82,24 aparecem como LUCRO por venda, no rodapé",
       "82,24" in _h_lpv and "Lucro por venda" in _h_lpv)
    ok("o atraso do LPV sai escrito", "3 mês(es) atrasado" in _h_lpv)
    ok("sem LPV, o cartão manda preencher",
       "Gestão → Financeiro" in _card(_lpv_card({}, "", None, "", 0), 25, 30))

    # E A LISTA INTEIRA: todo item de `cards` tem de ser dicionario. A lista
    # e montada em `dados_reais`, que precisa de planilha — entao a guarda
    # le a ARVORE: cada item ou e uma chamada a `_card`/`_lpv_card`, e os
    # dois sao conferidos acima como devolvendo dicionario.
    _arv_dr = _ast_home.parse(_fonte_home)
    _f_dr = next(n for n in _ast_home.walk(_arv_dr)
                 if isinstance(n, _ast_home.FunctionDef) and n.name == "dados_reais")
    # Sao DUAS listas de cartoes: a de verdade e a vazia do caminho
    # "sem indicadores". A guarda olha as duas, e exige item de construtor
    # em todas — a vazia passa sozinha, e a cheia e a que importa.
    _listas_cards = []
    for _n in _ast_home.walk(_f_dr):
        if isinstance(_n, _ast_home.Dict):
            for _k, _v in zip(_n.keys, _n.values):
                if (isinstance(_k, _ast_home.Constant) and _k.value == "cards"
                        and isinstance(_v, _ast_home.List)):
                    _listas_cards.append(_v)
    _nomes_card = set()
    for _lista in _listas_cards:
        for _item in _lista.elts:
            _nomes_card.add(_item.func.id if isinstance(_item, _ast_home.Call)
                            and isinstance(_item.func, _ast_home.Name) else "?")
    ok("a lista de cartões foi encontrada na árvore, e não está vazia",
       _listas_cards and any(l.elts for l in _listas_cards))
    ok("e todo item dela sai de um construtor de cartão, nunca de HTML",
       _nomes_card and _nomes_card <= {"_card", "_lpv_card"})

    # A legenda do rodape nao pode continuar dizendo que o LPV vem da
    # BASE DE VENDAS — era ela que sustentava o numero errado.
    ok("o rodapé da página não atribui mais o LPV à BASE DE VENDAS",
       ("Lucro, margem, " + "LPV e UC") not in _pg)
    ok("e diz onde o LPV mora", "Gestão → Financeiro" in _pg)

    # ── MC, LPV, LUCRO LIQUIDO E UC — AS COLUNAS Y, AA E AB DA PLANILHA ──
    #
    # Conferido nas formulas do Controle MS em 05/10. A cadeia inteira e
    # conferida em `checar_tela._lucro_liquido_custo_fixo`.
    ok("não existe mais régua de margem de contribuição",
       "margem de contribuição ÷ faturado líquido" in _corpo_cards
       and "_eq.margem_de_contribuicao()) * 100.0" not in _corpo_cards)
    ok("o lucro líquido é margem de contribuição menos LPV (planilha, col. Y − AA)",
       "_ll_venda = (_mc_venda - _lpv)" in _corpo_cards
       and "_cf_venda" not in _corpo_cards
       and "numerador_hoje" not in _corpo_cards)
    ok("a UC é margem de contribuição por venda dividida pelo LPV",
       "_uc_paga = (_mc_venda / _lpv)" in _corpo_cards)
    ok("e a régua da UC é 1,0 — abaixo disso a venda não se paga",
       "1.0 if _uc_paga is not None else None" in _corpo_cards)
    # O QUE SE CHAMAVA UC NA HOME ERA OUTRA COISA — o mesmo defeito do LPV.
    ok("unidades ÷ vendas não se chama mais UC — e nem aparece",
       '_card("Peças por pedido"' not in _corpo_cards
       and '_card("UC", "unidades' not in _corpo_cards)

    # ── O PAINEL DE UMA TELA (05/10) ─────────────────────────────────────
    # A ENTRADA VEM DO SISTEMA: `res` sai de `lancamentos.resumo_por_
    # finalidade` sobre linhas no formato de `carregar`; `prev` tem as chaves
    # de `previsto.do_mes`; os cheques passam por `cheques.normalizar`.
    import lancamentos as _lan_t
    import cheques as _ch_t
    _lancs_t = [
        {"valor": -10000.0, "finalidade": "MERCADORIA"},
        {"valor": -500.0, "finalidade": "COMPRA DE MERCADORIA"},
        {"valor": -2000.0, "finalidade": "ADS"},
        {"valor": -1500.0, "finalidade": "CUSTO FIXO"},
        {"valor": -3000.0, "finalidade": "CHEQUES"},
    ]
    _res_t = _lan_t.resumo_por_finalidade(_lancs_t)
    _prev_t = {"CUSTO FIXO": 6000.0, "FOLHA": 20000.0,
               "NÃO OPERACIONAL": 4000.0, "CHEQUES": 5000.0,
               "FATURA DO CARTÃO": 8000.0}
    _cheq_t = [_ch_t.normalizar({"vencimento": "2026-10-10", "valor": 5000.0,
                                 "envio": 1000.0, "situacao": "EM ABERTO"}),
               _ch_t.normalizar({"vencimento": "2026-10-02", "valor": 3000.0,
                                 "envio": 500.0, "situacao": "COMPENSADO"})]
    _q_t = montar_resumo_gastos(170000.0, _res_t, _prev_t, _cheq_t)
    import previsto as _pv_t
    _tot_t = _pv_t.combinar(_res_t, _prev_t)[1]
    ok("o total da meta de gastos é o mesmo comprometido do detalhe",
       _q_t["total"] == _tot_t)
    ok("já gasto + cheques/cartões + fixos fecham o total",
       round(_q_t["ja_saiu"] + _q_t["cheques_cartoes"] + _q_t["boletos"]
             + _q_t["fixos"], 2)
       == _q_t["total"])
    ok("mercadoria já gasta = extrato (as duas grafias) + estoque compensado",
       _q_t["merc_gasta"] == 10000.0 + 500.0 + 2500.0)
    ok("mercadoria comprometida = estoque dos cheques em aberto",
       _q_t["merc_comprometida"] == 4000.0)
    ok("o saldo é a meta menos o comprometido",
       _q_t["saldo"] == round(170000.0 - _tot_t, 2))
    ok("sem meta, o saldo não vira número",
       montar_resumo_gastos(0, _res_t, _prev_t, _cheq_t)["saldo"] is None)
    # O CARTÃO UMA VEZ: compra de fatura já lançada (MERCADORIA 1.000) está
    # dentro do previsto do cartão (1.500). O comprometido é 1.500, e não 2.500.
    ok("o quadro da meta desconta do cartão as compras já lançadas",
       montar_resumo_gastos(170000.0, {"MERCADORIA": 1000.0},
                            {"FATURA DO CARTÃO": 1500.0}, [],
                            1000.0)["total"] == 1500.0)
    import inspect as _insp_c
    ok("as duas leituras da Home passam as compras do cartão ao combinar",
       "_lan.cartao_detalhado(lancs)" in _insp_c.getsource(_resumo_gastos)
       and "_lan.cartao_detalhado(lancs)" in _insp_c.getsource(_bloco_gastos))
    ok("a tela avisa que o cartão não separa mercadoria",
       _q_t["merc_cartao"] and "cartão sem separação" in _html_gastos(_q_t))
    # Dono, 07/10: "eu preciso ver separadamente os valores comprometidos de
    # cheque e de cartões" — e "o que é esse Já gasto?".
    ok("cheques e cartões comprometidos saem separados, e somam a linha antiga",
       _q_t["cheques"] == 5000.0 and _q_t["cartoes"] == 8000.0
       and round(_q_t["cheques"] + _q_t["cartoes"], 2) == _q_t["cheques_cartoes"])
    _h_t = _html_gastos(_q_t)
    ok("o quadro mostra cheques e cartões em linhas próprias",
       "cheques a compensar" in _h_t and "cartões (fatura a pagar)" in _h_t
       and "cheques e cartões" not in _h_t)
    ok("o Já gasto diz do que é feito, e as partes fecham o total dele",
       round(sum(v for _f, v in _q_t["ja_por"]), 2) == _q_t["ja_saiu"]
       and _q_t["ja_por"][0] == ("MERCADORIA", 10000.0)
       and ">Mercadoria</span> R$" in _h_t)
    ok("a composição junta o que passa de cinco em «outras»",
       "outras R$" in _composicao([("A", 6.0), ("B", 5.0), ("C", 4.0),
                                   ("D", 3.0), ("E", 2.0), ("F", 1.0)])
       and _composicao([]) == "")
    # A lista item a item parte de lançamentos de verdade (a forma que
    # `lancamentos.do_mes` devolve) e fecha com o "Já gasto" do resumo.
    _li_t = _lancs_t + [
        {"valor": 440.0, "finalidade": "REEMBOLSO", "data": "2026-10-03"},
        {"valor": 900.0, "finalidade": "TRANSFERENCIA ENTRE CONTAS"},
    ]
    _it_t = itens_ja_saidos(_li_t)
    ok("a lista item a item soma o mesmo que o resumo por finalidade",
       round(sum(i["valor"] for i in _it_t), 2)
       == round(sum(_lan_t.resumo_por_finalidade(_li_t).values()), 2))
    ok("reembolso entra negativo e transferência fica fora da lista",
       any(i["valor"] == -440.0 for i in _it_t)
       and not any(i["finalidade"].startswith("TRANSF") for i in _it_t))
    _fat_t = [{"valor": -1000.0, "finalidade": "FATURA DO CARTÃO"},
              {"valor": -300.0, "finalidade": "ADS", "conta": "cartão · Inter"}]
    ok("o pagamento da fatura não entra item a item",
       all(i["finalidade"] != "FATURA DO CARTÃO"
           for i in itens_ja_saidos(_fat_t)))

    import base_vendas as _bv_t
    _ind_t = _bv_t.indicadores({"faturamento": 100000.0, "fat_liquido": 90000.0,
                                "lucro_bruto": 60000.0, "vendas": 1000.0,
                                "margem_contribuicao": 25000.0,
                                "devolucao": 3000.0, "unidades": 1300.0})
    _dv_rows = [{"data_solic": "2026-10-01", "motivo": "<b>Quebrado</b>",
                 "valor": 50.0},
                {"data_solic": "2026-10-02", "motivo": "Quebrado", "valor": 40.0},
                {"data_solic": "2026-10-03", "motivo": "Desistência",
                 "valor": 30.0}]
    _p_t = _painel(_ind_t, 30000.0, 22000.0, _ind_t["margem_bruta"], 25.0,
                   5.0, 1000.0, 20.0, "Setembro/2026 · calculado", 0, 1.25,
                   120.0, "medido no mês", 900.0, _dv_rows, _dv_rows, "jul–set")
    ok("lucro líquido % = lucro líquido médio ÷ faturado líquido",
       _p_t["lucro_liquido_pct"] == round(5000 / 90000 * 100, 1))
    ok("lucro líquido em R$ é do mesmo relógio do bruto: faturado de agora × %",
       _p_t["lucro_liquido"] == round(30000.0 * _p_t["lucro_liquido_pct"] / 100, 2)
       and _p_t["lucro_liquido"] < _p_t["lucro_bruto"])
    ok("devolução do mês % = devolvido ÷ faturado do mês (dono: pct_do_faturado)",
       _p_t["devolucao_pct"] == round(120 / 30000 * 100, 2))
    ok("top motivos é ordenado pela QUANTIDADE de devoluções",
       [t[1] for t in _p_t["top_motivos"]][:1] == [1] and
       _painel(_ind_t, 30000.0, 22000.0, _ind_t["margem_bruta"], 25.0, 5.0,
               1000.0, 20.0, "x", 0, 1.25, 120.0, "m", 900.0,
               _dv_rows + [{"data_solic": "2026-10-04", "motivo": "Desistência",
                            "valor": 1.0}], _dv_rows, "p")["top_motivos"][0][0]
       == "Desistência")
    _p_sem = _painel(_ind_t, 30000.0, 22000.0, _ind_t["margem_bruta"], 25.0,
                     5.0, 1000.0, 20.0, "x", 0, 1.25, 0.0, "nenhuma", 900.0,
                     [], _dv_rows, "jul–set")
    ok("custo fixo em zero avisa, mesmo com assinaturas segurando o total",
       len(grades_zeradas(0.0, 5000.0)) == 1
       and "Custo fixo" in grades_zeradas(0.0, 5000.0)[0])
    ok("folha da gerência em zero avisa", len(grades_zeradas(100.0, 0.0)) == 1)
    ok("com as duas, nenhum aviso", grades_zeradas(100.0, 5000.0) == [])
    ok("e a composição do mês passa os avisos adiante",
       "grades_zeradas(cf, ger)" in inspect.getsource(composicao_do_mes))
    # 05/10: "eu quero saber o resumo do mês e não dos últimos meses".
    ok("sem devolução no mês, o top 5 fica vazio — não puxa meses passados",
       _p_sem["top_motivos"] == [] and _p_sem["top_sub"] == "no mês")
    ok("e o % é do mês (zero), não a média da BASE DE VENDAS",
       _p_sem["devolucao_pct"] == __import__('devolucoes').pct_do_faturado(0.0, 30000.0))
    ok("o teto é 3% do faturado do mês",
       _p_sem["devolucao_teto"] == 900.0)
    _corpo_dr_dev = inspect.getsource(dados_reais)
    ok("o valor do cartão não cai mais na média dos meses fechados",
       '_dev_valor, _sub_dev = ind["devolucao"]' not in _corpo_dr_dev
       and "_dev_valor, _sub_dev = 0.0" in _corpo_dr_dev)
    ok("erro de leitura com HTML ou quebra de linha não quebra o quadro",
       "<x>" not in _html_gastos(_q_t, ["falhou <x>\nlinha 2"])
       and "\n" not in _html_gastos(_q_t, ["falhou <x>\nlinha 2"]))
    _h_dv = _html_devolucoes(_p_t)
    ok("motivo digitado com HTML aparece escapado, não interpretado",
       "&lt;b&gt;Quebrado&lt;/b&gt;" in _h_dv and "<b>Quebrado</b>" not in _h_dv)
    _h_ind = _html_indicadores(_p_t)
    # 09/11, medido no Chromium com o Streamlit real: com o texto centrado o
    # "Lucro líquido" subia 9px em relação ao "Lucro bruto"; no topo, os
    # quatro títulos e os quatro valores caem na mesma linha.
    ok("os quatro blocos dos indicadores começam no topo (alinhados lado a lado)",
       _h_ind.count("justify-content:flex-start") == 4
       and "justify-content:center" not in _h_ind)
    ok("o quadro de indicadores traz lucros em R$ e %, LPV e UC",
       all(x in _h_ind for x in ("Lucro bruto", "Lucro líquido", "LPV", "UC",
                                 _fmt(_p_t["lucro_liquido_pct"], "pct"))))
    ok("nenhum bloco do painel tem quebra de linha (markdown fecharia o HTML)",
       all("\n" not in h for h in (_h_ind, _h_dv, _html_gastos(_q_t))))
    _grade = _grade_painel("<i>F</i>", "<i>I</i>", "<i>G</i>", "<i>D</i>")
    # 19/10: o quadrado — balanço à esquerda, indicadores e meta de gastos
    # empilhados à direita, devoluções na faixa de baixo.
    ok("os quatro quadros numa grade só: meta de gastos embaixo do balanço, devoluções embaixo dos indicadores",
       _grade.count("display:grid") == 1
       and "'fat ind' 'gas dev'" in _grade
       and "grid-area:gas" in _grade and "grid-area:ind" in _grade
       and "align-items:stretch" in _grade
       and [_grade.index(x) for x in ("<i>F</i>", "<i>I</i>", "<i>G</i>", "<i>D</i>")]
       == sorted(_grade.index(x) for x in ("<i>F</i>", "<i>I</i>", "<i>G</i>", "<i>D</i>")))
    ok("cada quadro cresce até a altura da célula",
       all("flex:1" in h for h in (_h_ind, _h_dv, _html_gastos(_q_t),
                                   _html_faturamento(_d_fat))))
    _g_cor = _grade_painel(_h_ind, _h_dv, _html_gastos(_q_t),
                           _html_faturamento(_d_fat), titulo="Outubro 2026",
                           fontes="Bling")
    ok("o painel sai na paleta aprovada: fundo, cartão e cores, sem variável do tema",
       FUNDO in _g_cor and CARTAO in _g_cor and VERDE in _g_cor
       and "var(--ms-" not in _g_cor
       and not any("{" + k + "}" in _g_cor for k in _PALETA))
    # 05/10: "o fundo cinza ficará melhor que o azul... volte para o fundo
    # cinza do sistema".
    # 06/10: "Não precisa estar escrito Home ali ... Quero que os gráficos
    # subam o máximo possível".
    ok("a Home não tem título nem legenda acima do painel",
       '"### 🏠 Home"' not in _pg and "Faturamento do mês contra" not in _pg)
    ok("o painel não gasta espaço com moldura vazia em cima",
       "padding:0;" in _grade and "padding:24px 28px" not in _grade)
    ok("a Home não troca mais o fundo da página",
       '[data-testid="stMain"]' not in _pg and "_grade_painel(" in _pg)
    ok("o fundo do painel é o cinza do Studio, não o azul-escuro",
       FUNDO.lower() == "#3c3c3c" and "#101317" not in _g_cor)
    _p_ser = dict(_p_t, serie_dev=[("2026-08", 100.0), ("2026-09", 300.0),
                                   ("2026-10", 120.0)])
    ok("devoluções têm a linha dos meses e o top 5 embaixo",
       "<polyline" in _html_devolucoes(_p_ser) and "Top 5 motivos" in _html_devolucoes(_p_ser))
    # O QUE CADA TRAÇO MEDE (dono, 20/10).
    ok("o gráfico do balanço diz o que é a curva e o tracejado",
       "faturado" in _h_fat and "projeção no ritmo atual" in _h_fat)
    ok("a linha das devoluções diz que é por mês e de quantos meses",
       "por mês · últimos 3" in _html_devolucoes(_p_ser))
    ok("o % do lucro bruto e do líquido diz que é do faturado",
       _h_ind.count(" do faturado</span>") >= 2)
    ok("a página não volta a montar os quadros em colunas soltas",
       "st.columns([1.6, 1])" not in _pg and "_grade_painel(" in _pg)
    # 20/10: a lista de baixo saiu ("pode remover a lista de baixo"); o
    # detalhe abre pelo clique no quadro.
    ok("a página desenha o painel, sem a lista de gastos embaixo, e abre o consolidado pelo clique",
       "_html_gastos(" in _pg and "_html_devolucoes(" in _pg
       and "_html_indicadores(" in _pg and "Detalhe dos gastos do mês" not in _pg
       and "_abrir_linha_gastos(_abrir" in _pg)
    ok("sem LPV, o lucro líquido não finge ser a margem",
       "Falta o LPV — Gestão" in _corpo_cards)

    print("\nfalhas:", falhas)

    # O CODIGO DE SAIDA. Sem ele, quem le `returncode` ve este modulo como
    # aprovado SEMPRE — e o `conferir.py` e o `checar_mutacao.py` leem
    # exatamente isso. Era assim que as entradas apontadas para ca ficavam
    # verdes por acidente, medindo nada.
    # ── O EQUILÍBRIO REAL NO BALANÇO DA HOME (dono, 10/10) ──────────────
    # PELA CADEIA: o comprometido é o `total` de `montar_resumo_gastos` — o
    # mesmo quadro de gastos da tela —, e não um número escrito aqui.
    _comp_t = _q_t["total"]
    _d_real = {"faturamento": {"comprometido": _comp_t, "eq_conta": {
        "meta_gastos": 170000.0, "margem_bruta": 32.0}}}
    _eq_t = round(_comp_t / 0.32, 2)
    _l_sobra = _linha_do_real(_d_real, _eq_t + 10000.0)
    _l_falta = _linha_do_real(_d_real, _eq_t - 5000.0)
    ok("o equilíbrio real é o comprometido da tela ÷ o lucro bruto médio",
       _brl(_eq_t, 0) in _l_sobra and _brl(_comp_t, 0) in _l_sobra
       and "32,0%" in _l_sobra)
    ok("o bloco se chama Real · pelos gastos do mês e tem os três cartões de 19/10",
       "Real · pelos gastos do mês" in _l_sobra and "Gastos do mês" in _l_sobra
       and "Equilíbrio no ritmo atual" in _l_sobra
       and "Falta para o equilíbrio real" in _l_sobra)
    # O gráfico desenha a linha do equilíbrio real, com a mesma conta.
    _d_g = {"dia": 13, "mes": 10, "ano": 2026, "dias_mes": 31,
            "faturamento": {"realizado": 94145.0, "meta": 235553.0,
                            "operacional": 201493.0, "nao_operacional": 0.0,
                            "comprometido": 124557.0,
                            "eq_conta": {"meta_gastos": 150000.0,
                                         "margem_bruta": 74.4}}}
    _h_g = _html_faturamento(_d_g)
    ok("o gráfico traz a linha do equilíbrio real, e o valor vai no cartão",
       ">Equilíbrio real R$ " in _h_g
       and _brl(round(124557.0 / 0.744, 2), 0) in _h_g
       and "Real · pelos gastos do mês" in _h_g)
    _d_g2 = {**_d_g, "faturamento": {**_d_g["faturamento"],
                                      "comprometido": None}}
    ok("sem gastos lidos, o gráfico não inventa a linha",
       ">Equilíbrio real " not in _html_faturamento(_d_g2))
    ok("sem os gastos lidos, diz que não leu — não some calado",
       "Não consegui ler os gastos" in _linha_do_real(
           {"faturamento": {"eq_conta": {"margem_bruta": 32.0}}}, 1.0))
    ok("sem lucro bruto, diz o que falta",
       "Falta o lucro bruto" in _linha_do_real(
           {"faturamento": {"comprometido": 5000.0, "eq_conta": {}}}, 1.0))
    # O "fecha em" é a MESMA projeção do balanço: uma só na tela.
    _src_hf = inspect.getsource(_html_faturamento.__wrapped__
                                if hasattr(_html_faturamento, "__wrapped__")
                                else _html_faturamento)
    ok("o balanço desenha a linha do real com a projeção dele",
       "_linha_do_real(d, proj)" in _src_hf)
    _src_pg = inspect.getsource(pagina)
    ok("a Home passa o comprometido do quadro de gastos ao balanço",
       'd["faturamento"]["comprometido"] = (_q or {}).get("total")' in _src_pg
       and _src_pg.index('d["faturamento"]["comprometido"]')
       < _src_pg.index("_html_faturamento(d)"))

    # ── BOLETOS NO QUADRO E NO TÓPICO DA HOME (13/10) ───────────────────
    # PELA CADEIA: o boleto na forma de `cheques.normalizar` (tipo BOLETO,
    # estoque = valor), o previsto de `cheques.a_vencer` por tipo.
    import cheques as _ch_b
    from datetime import date as _date_b
    _bol_b = _ch_b.normalizar({"tipo": "BOLETO", "favorecido": "VIDROS SA",
                               "vencimento": "2026-10-20", "valor": 2000.0,
                               "situacao": "EM ABERTO",
                               "observacao": "LD:" + "3" * 47})
    _chq_b = _ch_b.normalizar({"tipo": "CHEQUE", "folha": "77", "valor": 500.0,
                               "envio": 100.0, "vencimento": "2026-10-25",
                               "situacao": "EM ABERTO"})
    _lin_b = [_bol_b, _chq_b]
    _prev_b = {"CHEQUES": _ch_b.a_vencer(_lin_b, 2026, 10, "CHEQUE"),
               "BOLETOS": _ch_b.a_vencer(_lin_b, 2026, 10, "BOLETO")}
    _q_b = montar_resumo_gastos(150000.0, {"MERCADORIA": 1000.0}, _prev_b,
                                _lin_b)
    ok("o boleto a pagar entra no comprometido, e não no já gasto",
       _q_b["boletos"] == 2000.0 and _q_b["ja_saiu"] == 1000.0
       and _q_b["total"] == 3500.0)
    ok("a mercadoria do boleto sai na linha do boleto",
       _q_b["merc_boletos"] == 2000.0 and _q_b["merc_cheques"] == 400.0
       and _q_b["merc_comprometida"] == 2400.0)
    _h_b = _html_gastos(_q_b, [])
    ok("o quadro desenha a linha dos boletos quando há",
       "boletos a pagar" in _h_b
       and "boletos a pagar" not in _html_gastos(
           montar_resumo_gastos(150000.0, {}, {"CHEQUES": 400.0}, [_chq_b]),
           []))
    # DEVOLUÇÕES NÃO LIDAS (15/10), pela cadeia: uma planilha cujo cabeçalho
    # o leitor não acha passa por `devolucoes.do_controle_ms` de verdade, e
    # o aviso dele tem de virar "não consegui ler", e não "nenhuma".
    import io as _io_dv
    import openpyxl as _ox_dv
    import controle_ms as _cms_dv
    import devolucoes as _dv_dv
    _wb_dv = _ox_dv.Workbook()
    _wb_dv.active.title = "DEVOLUÇÕES 2026"
    _wb_dv.active.append(["DATA", "QUALQUER"])
    _wb_dv.active.append(["06/10/2026", "x"])
    _b_dv = _io_dv.BytesIO()
    _wb_dv.save(_b_dv)
    _g_dv = _cms_dv._bytes_do_arquivo
    try:
        _cms_dv._bytes_do_arquivo = lambda: (_b_dv.getvalue(), "")
        _l_dv, _av_dv = _dv_dv.do_controle_ms()
    finally:
        _cms_dv._bytes_do_arquivo = _g_dv
    ok("devolução não lida: a Home diz que não leu, e por quê",
       _l_dv == [] and "não achei" in devolucoes_nao_lidas(_l_dv, _av_dv))
    ok("devolução lida: nenhum aviso",
       devolucoes_nao_lidas([{"valor": 1.0}], ["5 reconstruídas"]) == "")
    ok("a Home usa o aviso do leitor",
       "devolucoes_nao_lidas(_dev_todas, _av_dev)"
       in inspect.getsource(dados_reais))
    _top = boletos_em_aberto(_lin_b, _date_b(2026, 10, 13))
    ok("o tópico lista só os boletos em aberto, com o prazo",
       _top == [{"vencimento": "20/10/2026", "beneficiário": "VIDROS SA",
                 "valor": 2000.0, "situação": "vence em 7 dia(s)"}])
    ok("boleto pago some do tópico", boletos_em_aberto(
        [dict(_bol_b, situacao="PAGO")], _date_b(2026, 10, 13)) == [])
    ok("a Home desenha o tópico só quando há boleto",
       "if _bols:" in inspect.getsource(pagina))

    # ── A HOME DE 19/10 (layout aprovado) ───────────────────────────────
    # PELA CADEIA: o Bling chega no formato de `bling_api.somar_pedidos`
    # (por_loja com total/cancelado, por_dia) e com os nomes de
    # `canais_de_venda` — o mesmo dicionário que `faturamento_do_mes_total`
    # monta para a tela.
    import bling_api as _bl_t
    _ped = [{"total": 100.0, "loja": {"id": 1}, "data": "2026-10-01", "situacao": {"id": 6}},
            {"total": 300.0, "loja": {"id": 2}, "data": "2026-10-02", "situacao": {"id": 6}},
            {"total": 50.0, "loja": {"id": 2}, "data": "2026-10-02", "situacao": {"id": 12}},
            {"total": 100.0, "loja": {"id": 3}, "data": "2026-10-03", "situacao": {"id": 6}}]
    _res_lg = dict(_bl_t.somar_pedidos(_ped, {12}), nomes_loja={1: "ML1", 2: "Mercado Livre 3", 3: "SHOPEE 2"})
    _res_ms = dict(_bl_t.somar_pedidos([{"total": 500.0, "loja": {"id": 9}, "data": "2026-10-03",
                                         "situacao": {"id": 6}}], set()), nomes_loja={9: "TikTok 2"})
    _tot_t = {"por_conta": {"lg": _res_lg, "ms": _res_ms}}
    _pl = faturamento_por_plataforma(_tot_t)
    ok("plataformas pela cadeia do Bling: agrupa as contas, líquido de cancelado, maior primeiro",
       [(n, v) for n, v, _ in _pl] == [("TikTok Shop", 500.0), ("Mercado Livre", 400.0), ("Shopee", 100.0)]
       and dict(_pl[1][2]) == {"Mercado Livre 3": 300.0, "ML1": 100.0})
    _h_pl = _html_indicadores(_p_t, _pl)
    ok("o quadro dos indicadores traz as plataformas, com % do total, sem quebra de linha",
       "Faturamento por plataforma" in _h_pl and "TikTok Shop" in _h_pl
       and "50,0%" in _h_pl and "\n" not in _h_pl)
    ok("sem plataforma lida, o quadro não ganha um título vazio",
       "Faturamento por plataforma" not in _html_indicadores(_p_t, []))
    ok("'ML' só vale como canal do Mercado Livre, não como pedaço de nome",
       plataforma_do_canal("ML 4") == "Mercado Livre"
       and plataforma_do_canal("HTML Site") == "HTML Site")
    _ser = serie_do_mes(_res_lg["por_dia"], 2026, 10, 31)
    ok("a série tem um valor por dia do mês, e o dia sem venda é zero",
       len(_ser) == 31 and _ser[:4] == [100.0, 300.0, 100.0, 0.0])
    ok("dia do alvo: atingido, o dia, ou não chega",
       dia_do_alvo(100, 150, 10, 31) == "Atingido"
       and dia_do_alvo(201950, 134032, 7262, 31) == "Dia 28"
       and dia_do_alvo(300000, 134032, 7262, 31) == "Não chega no mês")
    _sv = [7262.0 + (900 if i % 2 else -900) for i in range(18)]
    _pdia = 134032 / 18.5        # o ritmo da projeção: realizado ÷ dias decorridos
    _t1, _p1, _s1 = chance_de_chegar(134032, 235331, _pdia, _sv, 19, 31, 18.5 / 31)
    _t2, _p2, _s2 = chance_de_chegar(134032, 226000, _pdia, _sv, 19, 31, 18.5 / 31)
    ok("projeção acima do alvo: 'Vai superar em', sem porcentagem",
       chance_de_chegar(134032, 200000, 7262, _sv, 19, 31, 18.5 / 31)[0].startswith("Vai superar em")
       and chance_de_chegar(134032, 200000, 7262, _sv, 19, 31, 18.5 / 31)[1] is None)
    ok("abaixo do alvo: a chance cai quanto mais longe o alvo está",
       _p1 is not None and _p2 is not None and 0 <= _p1 < _p2 < 50 and "de chance de chegar" in _t2)
    ok("com menos de 5 dias fechados a chance não sai",
       chance_de_chegar(30000, 235331, 7262, [7000] * 3, 4, 31, 3.5 / 31)[1] is None)
    ok("saldo do mês: dentro da meta é o saldo; passou da meta, faturamento − equilíbrio real",
       saldo_do_mes({"saldo": 12542.0}, 134032, 211991) == (12542.0, VERDE)
       and saldo_do_mes({"saldo": -7458.0}, 134032, 211991) == (-77959.0, VERMELHO)
       and saldo_do_mes({"saldo": -7458.0}, 230000, 211991) == (18009.0, VERDE)
       and saldo_do_mes({"saldo": None}, 1, 1) == (None, None))
    _hg_neg = _html_gastos(_q_t, None, (-77959.0, VERMELHO))
    ok("o cartão Saldo do mês mostra o negativo em vermelho, sem frase",
       "R$ -77.959" in _hg_neg and VERMELHO in _hg_neg and "Faltam" not in _hg_neg)
    ok("a página passa as plataformas e o saldo novo aos quadros",
       "_html_indicadores(p, _plats)" in inspect.getsource(pagina)
       and "_html_gastos(_q, _err_g, _saldo)" in inspect.getsource(pagina))
    # CLICAR ABRE O CONSOLIDADO (dono, 20/10). As linhas na forma de
    # `previsto.combinar` e os lançamentos na de `lancamentos.do_mes`.
    import clique as _clq_t
    _hl = _html_gastos(_q_t, None, None)
    ok("cada quadrado e cada linha dos gastos é alvo de clique, e não link "
       "(link recarrega a página e levava o token de login, 27/10)",
       all(_clq_t.alvo("hg", k) in _hl for k in ("saldo", "merc_gasta", "merc_comp", "ja",
                                                "cheques", "cartoes", "fixos"))
       and _clq_t.alvo("hg", "fin:MERCADORIA") in _hl and "<a " not in _hl and "href" not in _hl)
    _comb_t = [{"finalidade": "CUSTO FIXO", "realizado": 100.0, "falta_sair": 900.0, "conta": 1000.0},
               {"finalidade": "FATURA DO CARTÃO", "realizado": 0.0, "falta_sair": 800.0, "conta": 800.0},
               {"finalidade": "MERCADORIA", "realizado": 500.0, "falta_sair": 0.0, "conta": 500.0}]
    _ch_t = [{"tipo": "CHEQUE", "folha": "12", "favorecido": "FORN", "vencimento": "2026-10-25",
              "valor": 300.0, "estoque": 300.0, "status": ""},
             {"tipo": "BOLETO", "folha": "", "favorecido": "BOL", "vencimento": "2026-10-28",
              "valor": 200.0, "estoque": 0.0, "status": ""}]
    _t_f, _l_f, _ = consolidado_da_linha("fixos", [], _comb_t, _ch_t)
    _t_c, _l_c, _ = consolidado_da_linha("cheques", [], _comb_t, _ch_t)
    _t_s, _l_s, _ = consolidado_da_linha("saldo", [], _comb_t, _ch_t)
    ok("consolidado: fixos só com custo fixo/folha/não op; cheques só os cheques; saldo o mês inteiro",
       [x["finalidade"] for x in _l_f] == ["CUSTO FIXO"]
       and [x["favorecido"] for x in _l_c] == ["FORN"] and len(_l_s) == 3
       and consolidado_da_linha("xpto", [], _comb_t, _ch_t)[0] == "")

    __import__("sys").exit(1 if falhas else 0)
