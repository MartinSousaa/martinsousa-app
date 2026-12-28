"""lembretes.py — os pagamentos que NÃO são débito automático, no topo da Home.

O PEDIDO, NAS PALAVRAS DO DONO (15/10)
--------------------------------------
"Precisa estar na aba Home, logo acima em destaque, os pagamentos (...) onde
não são débito automático com base no dia dos seus vencimentos, só lembrete
sem informar valor". Layout escolhido: a opção A (cartões dos próximos 7 dias
e o resto numa linha), com um botão para sumir "conforme eu faça, para não
ficar lá o dia inteiro".

DE ONDE VEM CADA LEMBRETE
-------------------------
    Bling                todo dia 10                          REGRAS
    Salários             todo dia 30 (fevereiro: o último)    REGRAS
    Bônus headcount      5º dia útil — seg a sex, sem feriado REGRAS
    TM Logística         dias 05 e 20                         REGRAS
    DAS                  dia 20; sem dia útil, o ANTERIOR     REGRAS
    Demais impostos      dia 20; sem dia útil, o SEGUINTE     REGRAS
    Boletos              os em aberto da aba Boletos          `cheques`
    Não operacional      o dia do débito de cada contrato     `nao_operacional`
                         ativo no mês, com a conta de onde ele sai

Dia útil é de segunda a sexta, sem feriado nacional (dono, 15/10).

O "FEITO" É GRAVADO NA PLANILHA, E NÃO NA SESSÃO
-------------------------------------------------
Quem marca é uma pessoa e quem olha pode ser outra, noutro computador, depois
de um deploy. Gravado na sessão, o lembrete voltaria a cada reinício — que é o
defeito da Forma 9. Cada marca vale para UMA data: o Bling feito em outubro
volta em novembro.

QUANTO TEMPO UM LEMBRETE FICA
-----------------------------
Até alguém marcar Feito. O que passou da data e não foi marcado fica como
ATRASADO por até `DIAS_PARA_TRAS` dias; mais velho que isso some sozinho, para
o primeiro dia no ar não despejar meses de lembretes que ninguém marcou.
"""

import re
from datetime import date, datetime, timedelta

import streamlit as st

ABA = "lembretes_feitos"
COLUNAS = ["chave", "vencimento", "feito_em", "feito_por"]
DIAS_PARA_FRENTE = 31
DIAS_PARA_TRAS = 5

# (id, nome, regra, detalhe). A regra: ("dia", n) | ("dia_util", n)
# | ("dia_antecipa", n) | ("dia_adia", n) — o dia n, ou, quando ele não é dia
# útil, o dia útil anterior / seguinte.
REGRAS = [
    ("bling", "Bling", ("dia", 10), "todo dia 10"),
    ("salarios", "Salários", ("dia", 30), "todo dia 30"),
    ("bonus_headcount", "Bônus headcount", ("dia_util", 5), "5º dia útil"),
    ("tm_05", "TM Logística", ("dia", 5), "dias 05 e 20"),
    ("tm_20", "TM Logística", ("dia", 20), "dias 05 e 20"),
    # Dono, 20/10: "não me alertou sobre o pagamento dos impostos mensais que
    # vencem todo dia 20". Faltava na lista desde o dia em que ela nasceu.
    # Dono, 20/10, de novo: "o DAS antecipa para o dia anterior, porém o
    # restante dos impostos caem para o dia seguinte".
    ("das_20", "DAS", ("dia_antecipa", 20), "dia 20 · sem dia útil, antecipa"),
    ("impostos_20", "Demais impostos", ("dia_adia", 20), "dia 20 · sem dia útil, adia"),
]


def _pascoa(ano):
    """Domingo de Páscoa (algoritmo de Meeus). Para a Sexta-feira Santa."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mes = (h + l_ - 7 * m + 114) // 31
    dia = ((h + l_ - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def feriados_nacionais(ano):
    fixos = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15),
             (11, 20), (12, 25)]
    return {date(ano, m, d) for m, d in fixos} | {_pascoa(ano) - timedelta(days=2)}


def dia_util(ano, mes, n):
    """O n-ésimo dia útil do mês: seg a sex, sem feriado nacional."""
    fer = feriados_nacionais(ano)
    d, conta = date(ano, mes, 1), 0
    while d.month == mes:
        if d.weekday() < 5 and d not in fer:
            conta += 1
            if conta == n:
                return d
        d += timedelta(days=1)
    return None


def _dia_no_mes(ano, mes, dia):
    """O dia `dia` do mês, ou o último quando o mês é mais curto."""
    prox = date(ano + (mes == 12), mes % 12 + 1, 1)
    ultimo = (prox - timedelta(days=1)).day
    return date(ano, mes, min(max(int(dia), 1), ultimo))


def _meses(inicio, fim):
    a, m = inicio.year, inicio.month
    while (a, m) <= (fim.year, fim.month):
        yield a, m
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)


def das_regras(inicio, fim):
    """[{chave, data, nome, detalhe}] das REGRAS fixas entre `inicio` e `fim`."""
    fora = []
    for a, m in _meses(inicio, fim):
        for id_, nome, (tipo, n), det in REGRAS:
            if tipo == "dia_util":
                d = dia_util(a, m, n)
            else:
                d = _dia_no_mes(a, m, n)
                if tipo == "dia_antecipa":
                    d = dia_util_anterior(d)
                elif tipo == "dia_adia":
                    d = dia_util_seguinte(d)
            if d and inicio <= d <= fim:
                fora.append({"chave": f"{id_}|{d.isoformat()}", "data": d,
                             "nome": nome, "detalhe": det})
    return fora


def dos_boletos(linhas, inicio, fim):
    """Os boletos em aberto da aba Boletos, pelo vencimento. Pura."""
    import cheques as _ch
    fora = []
    for c in (linhas or []):
        if not (_ch.eh_tipo(c, "BOLETO") and _ch.esta_aberto(c)):
            continue
        try:
            d = date.fromisoformat(_ch.texto_data(c.get("vencimento"))[:10])
        except ValueError:
            continue
        if inicio <= d <= fim:
            quem = str(c.get("favorecido") or "").strip() or "sem beneficiário"
            ident = str(c.get("id") or c.get("numero") or quem).strip()
            fora.append({"chave": f"boleto:{ident}|{d.isoformat()}", "data": d,
                         "nome": f"Boleto · {quem}",
                         "detalhe": "importado no sistema",
                         "valor": round(_ch._num(c.get("valor")), 2) or None})
    return fora


def do_nao_operacional(linhas, inicio, fim):
    """Cada contrato ativo, no dia do débito dele, com a conta. Pura."""
    import nao_operacional as _no
    fora = []
    for a, m in _meses(inicio, fim):
        for r in (linhas or []):
            dia = int(_no._num(r.get("dia_debito"), 0))
            if not dia or not _no.esta_ativo(r, a, m):
                continue
            d = _dia_no_mes(a, m, dia)
            if not inicio <= d <= fim:
                continue
            prog = str(r.get("programa") or "").strip() or "contrato"
            conta = str(r.get("conta_aporte") or "").strip()
            try:
                import pandas as _pd_no
                parcela = float(_no.total_no_mes(_pd_no.DataFrame([r]), a, m) or 0)
            except Exception:
                parcela = 0.0
            fora.append({"chave": f"naoop:{prog}|{d.isoformat()}", "data": d,
                         "nome": f"Não operacional · {prog}",
                         "detalhe": f"conta {conta}" if conta else "conta do débito",
                         "conta": conta,
                         "valor": round(parcela, 2)})
    return fora


def pendentes(hoje, feitos, boletos=(), nao_op=()):
    """Os lembretes que valem hoje, do mais atrasado ao mais longe. Pura.

    `feitos` é o conjunto de chaves já marcadas. Cada um ganha `dias`
    (negativo = atrasado).
    """
    inicio = hoje - timedelta(days=DIAS_PARA_TRAS)
    fim = hoje + timedelta(days=DIAS_PARA_FRENTE)
    todos = (das_regras(inicio, fim) + dos_boletos(boletos, inicio, fim)
             + do_nao_operacional(nao_op, inicio, fim))
    fora = []
    for x in todos:
        if x["chave"] in feitos:
            continue
        x["dias"] = (x["data"] - hoje).days
        fora.append(x)
    return sorted(fora, key=lambda x: (x["data"], x["nome"]))


def _eh_util(d):
    return d.weekday() < 5 and d not in feriados_nacionais(d.year)


def dia_util_anterior(d):
    """`d` se for dia útil; senão o último dia útil ANTES dele."""
    while not _eh_util(d):
        d -= timedelta(days=1)
    return d


def dia_util_seguinte(d):
    """`d` se for dia útil; senão o primeiro dia útil DEPOIS dele."""
    while not _eh_util(d):
        d += timedelta(days=1)
    return d


# ── JÁ PAGO? O EXTRATO RESPONDE (dono, 23/10) ─────────────────────────────────
# "O sistema precisa identificar no extrato se já foi pago ou debitado; se
# constar lá, deve automaticamente marcar como pago e retirar do lembrete."
#
# Como cada lembrete aparece no extrato. Os nomes vêm do cadastro de
# favorecidos (`favorecidos.py:98,199,245`) — o DAS sai como RECEITA FEDERAL
# no Inter e SIMPLES NACIONAL no Itaú. O BLING não tem exemplo no cadastro:
# é o nome do serviço, e se não casar o lembrete só continua manual.
# O bônus headcount fica de fora: no extrato ele é igual a um salário.
NOMES_DAS = ("RECEITA FEDERAL", "SIMPLES NACIONAL")
COMO_ACHAR = {
    "bling": ("nome", ("BLING",)),
    "tm_05": ("nome", ("TM LOGISTICA",)),
    "tm_20": ("nome", ("TM LOGISTICA",)),
    "das_20": ("nome", NOMES_DAS),
    # Pela finalidade OU pelo nome (23/12): o DARF de 18/12 foi gravado sem
    # finalidade, como "RECEITA FED-DARF NUMERADO-CB". O DAS fica de fora.
    "impostos_20": ("finalidade", "IMPOSTO"),
    "salarios": ("folha", None),
}
# Pago até 10 dias antes conta (paga-se adiantado); até 5 depois também
# (o extrato do banco às vezes registra no dia útil seguinte). Mais largo que
# isso, o TM do dia 05 casaria com o pagamento do dia 20.
JANELA_ANTES, JANELA_DEPOIS = 10, 5
NOMES_DEMAIS_IMPOSTOS = ("DARF", "RECEITA FED")
# A parcela do contrato no extrato (23/12). O valor do cadastro é calculado
# pela taxa e não reproduz a parcela real (R$ 3.304,86 previsto, 3.532,63
# debitado): o valor vira conferência, e quem casa é o texto + a conta + a data.
_RX_PARCELA = re.compile(r"(?<![A-Z])(GIRO|PRONAMP)(?![A-Z])")


def _banco_empresa_do_contrato(conta_aporte):
    """("itau"|"inter"|"", "LG"|"MS"|"") de "Itaú LG", "Inter MS"… Pura."""
    import assinaturas as _as
    t = " " + " ".join(re.sub(r"[^A-Z0-9]+", " ", _as._chave(conta_aporte)).split()) + " "
    banco = "itau" if " ITAU " in t else ("inter" if " INTER " in t else "")
    emp = "LG" if " LG " in t else ("MS" if " MS " in t else "")
    return banco, emp


def _banco_empresa_do_lanc(conta):
    """A conta gravada ("itau-0099659-5") no mesmo par. A empresa vem da
    lista de contas LG que já existe (`visao_geral.BANCOS_LG`): conta do
    banco que não está lá é da MS. Pura."""
    import visao_geral as _vg
    c = str(conta or "").strip().lower()
    banco = "itau" if c.startswith("itau") else ("inter" if c.startswith("inter") else "")
    if not banco:
        return "", ""
    return banco, ("LG" if _vg.banco_da_conta(c) else "MS")


def casar_contratos(contratos, lancs):
    """{chave do lembrete: lançamento} das parcelas de contrato. Pura.

    Um a um: cada débito serve a UM contrato. Cinco contratos do Itaú LG
    vencem entre 17 e 23 — "PARCELA GIRO 08/48" sai em 17/12 e em 22/12, de
    contratos diferentes. Casa o par de data mais próxima primeiro, na mesma
    conta (banco e empresa), entre os débitos com GIRO/PRONAMP na descrição.
    """
    pares = []
    for x in contratos or []:
        d = x.get("data")
        if not isinstance(d, date) or not str(x.get("chave", "")).startswith("naoop:"):
            continue
        banco, emp = _banco_empresa_do_contrato(x.get("conta"))
        alvo = float(x.get("valor") or 0)
        for i, l in enumerate(lancs or []):
            dl = _data_do_lanc(l)
            if _saida(l) <= 0 or dl is None or not (
                    d - timedelta(days=JANELA_ANTES) <= dl <= d + timedelta(days=JANELA_DEPOIS)):
                continue
            import assinaturas as _as
            if not _RX_PARCELA.search(_as._chave(l.get("descricao"))):
                continue
            bl, el = _banco_empresa_do_lanc(l.get("conta"))
            if (banco and bl and banco != bl) or (emp and el and emp != el):
                continue
            pares.append((abs((dl - d).days), abs(_saida(l) - alvo), x["chave"], i))
    fora, usados = {}, set()
    for _dd, _dv, ch, i in sorted(pares):
        if ch in fora or i in usados:
            continue
        fora[ch] = lancs[i]
        usados.add(i)
    return fora


def _data_do_lanc(l):
    """A data do lançamento pela MESMA leitura de `lancamentos.mes_de`."""
    import lancamentos as _lan
    try:
        return date.fromisoformat(_lan._txt_data(l.get("data"))[:10])
    except (ValueError, TypeError):
        return None


def _saida(l):
    try:
        v = float(str(l.get("valor") or 0).replace(",", "."))
    except ValueError:
        return 0.0
    return -v if v < 0 else 0.0


def pago_no_extrato(item, lancs, folha_falta=None, contratos=None):
    """(pago, como_soube). Pura.

    `lancs`: lançamentos na forma de `lancamentos.do_mes` (data, valor
    negativo na saída, favorecido, descricao, finalidade). `folha_falta`:
    {(ano, mes): quanto de FOLHA ainda vai sair} de `previsto.combinar`.
    """
    import assinaturas as _as
    d = item.get("data")
    if not isinstance(d, date):
        return False, ""
    ini, fim = d - timedelta(days=JANELA_ANTES), d + timedelta(days=JANELA_DEPOIS)
    na_janela = [l for l in (lancs or []) if _saida(l) > 0
                 and (_data_do_lanc(l) or date.min) >= ini and (_data_do_lanc(l) or date.max) <= fim]
    id_ = str(item.get("chave", "")).split("|", 1)[0]

    def achou(l):
        return True, f"visto no extrato {_data_do_lanc(l):%d/%m} · R$ {_saida(l):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    if id_.startswith("naoop:"):
        alvo = float(item.get("valor") or 0)
        par = (casar_contratos([item], lancs) if contratos is None else contratos).get(item.get("chave"))
        if par is not None:
            def _br(v, f):
                return format(v, f).replace(",", "X").replace(".", ",").replace("X", ".")
            prev = (f" · previsto R$ {_br(alvo, ',.2f')}, diferença R$ "
                    f"{_br(_saida(par) - alvo, '+,.2f')}") if alvo > 0 else ""
            return True, achou(par)[1] + prev
        # Sem GIRO/PRONAMP no texto (o Inter): o valor, como antes.
        for l in na_janela:
            if alvo > 0 and abs(_saida(l) - alvo) <= max(1.0, alvo * 0.01):
                return achou(l)
        return False, ""
    tipo, arg = COMO_ACHAR.get(id_, (None, None))
    if tipo == "nome":
        for l in na_janela:
            if any(_as._casa(l, {"favorecido": n}) for n in arg):
                return achou(l)
    elif tipo == "finalidade":
        for l in na_janela:
            if ((str(l.get("finalidade") or "").strip().upper() == arg
                 or any(_as._casa(l, {"favorecido": n}) for n in NOMES_DEMAIS_IMPOSTOS))
                    and not any(_as._casa(l, {"favorecido": n}) for n in NOMES_DAS)):
                return achou(l)
    elif tipo == "folha":
        falta = (folha_falta or {}).get((d.year, d.month))
        if falta is not None and falta <= 0.005:
            return True, "folha do mês toda paga no extrato"
    return False, ""


def separar_pagos(itens, lancs, folha_falta=None, contratos=None):
    """(a_mostrar, retirados) — retirados = [(item, como_soube)]. Pura.

    `contratos`: TODOS os contratos da janela, e não só os que vão para a
    Home — o débito de um contrato que não está no quadro não pode ser dado
    ao vizinho. None = os contratos que estão em `itens`."""
    fica, sai = [], []
    mapa = casar_contratos(contratos if contratos is not None else itens, lancs)
    for x in itens:
        pago, como = pago_no_extrato(x, lancs, folha_falta, mapa)
        (sai.append((x, como)) if pago else fica.append(x))
    return fica, sai


def proximo_dia_util(d):
    """O primeiro dia útil DEPOIS de `d`: seg a sex, sem feriado nacional."""
    d += timedelta(days=1)
    while d.weekday() >= 5 or d in feriados_nacionais(d.year):
        d += timedelta(days=1)
    return d


def para_mostrar(itens, hoje):
    """O que vai para a Home (dono, 16/10). Pura.

    "Somente é para aparecer quando o vencimento for no dia seguinte" —
    "sempre considerando dia útil": aparece no dia útil anterior. Na sexta,
    entra o que vence no sábado, no domingo e na segunda.
    O que vence hoje, ou venceu e ninguém marcou Feito, "continua".
    """
    limite = proximo_dia_util(hoje)
    return [x for x in itens if x["data"] <= limite]


def quando(dias):
    if dias < 0:
        return f"atrasado {-dias} dia(s)"
    return "hoje" if dias == 0 else ("amanhã" if dias == 1 else f"em {dias} dias")


# ── Planilha ─────────────────────────────────────────────────────────────────

def _aba():
    import gspread
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet(ABA)
    except gspread.exceptions.WorksheetNotFound:
        aba = planilha.add_worksheet(title=ABA, rows=500, cols=len(COLUNAS))
        aba.append_row(COLUNAS, value_input_option="RAW")
        return aba


@st.cache_data(ttl=120, show_spinner=False)
def carregar_feitos():
    """(chaves marcadas, erro). Falha não apaga a tela: volta vazio e diz."""
    try:
        regs = __import__("sheets").para_ler(_aba).get_all_records()
    except Exception as e:
        return frozenset(), type(e).__name__
    return frozenset(str(r.get("chave") or "").strip() for r in regs
                     if str(r.get("chave") or "").strip()), ""


def marcar_feito(item, usuario=""):
    """Grava o Feito. (ok, erro)."""
    import placar_core as _pc
    agora = datetime.now(_pc.FUSO).strftime("%Y-%m-%d %H:%M")
    try:
        _aba().append_row([item["chave"], item["data"].isoformat(), agora,
                           str(usuario or "")], value_input_option="RAW")
    except Exception as e:
        return False, type(e).__name__
    carregar_feitos.clear()
    return True, ""


# ── Tela ─────────────────────────────────────────────────────────────────────

AMBAR, VERMELHO, SEC, TILE = "#E0A13A", "#E5534B", "#9AA3AE", "#2c2c2c"


def _cor(dias):
    return VERMELHO if dias <= 0 else AMBAR


def _rs(v):
    return "R$ " + f"{float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# O VALOR NO CARTÃO (dono, 09/11): "acrescente o valor do custo à frente da
# data de vencimento, pequeno ali em cima" — muda a decisão de 15/10 ("só
# lembrete sem informar valor"). Cada valor vem de quem já sabe o número;
# o que ninguém sabe fica sem valor, e não com zero.
def valor_txt(x):
    """' · R$ 1.234,56' (com '/mês' quando o cadastro é mensal e o lembrete
    é uma de duas datas), ou '' sem valor. Pura."""
    v = x.get("valor")
    if not v:
        return ""
    return f" · {_rs(v)}" + ("/mês" if x.get("valor_mensal") else "")


def _do_cadastro(nome, a, m, linhas_cf, linhas_as, por_item_aj):
    """O valor do mês do item do Custo fixo ou das Assinaturas cujo nome
    contém `nome` (sem acento, palavra inteira). None quando não acha. Pura."""
    import ajustes as _aj
    import assinaturas as _as
    import re as _re
    alvo = _as._chave(nome)
    padrao = r"(?<![A-Z0-9])" + _re.escape(alvo) + r"(?![A-Z0-9])"
    for l in linhas_cf or []:
        if _re.search(padrao, _as._chave(l.get("item"))):
            return float(_aj.valor_no_mes(l.get("valor_mensal"), l.get("vigente_desde"),
                                          por_item_aj.get(("custo_fixo", str(l.get("item")).strip())),
                                          a, m) or 0) or None
    for l in linhas_as or []:
        if _re.search(padrao, _as._chave(l.get("item"))):
            return _as.custo_mensal(l) or None
    return None


def com_valores(itens, fontes=None):
    """Os cartões com `valor` onde o Studio sabe o número. Não muda a lista
    de entrada. `fontes` troca as leituras (auto-teste).

        boleto e não operacional   já vêm com valor (`dos_boletos`, `do_nao_operacional`)
        salários                   a folha do mês (`previsto._folha`)
        bônus headcount            as metas a pagar do mês anterior, já com os
                                   descontos do dono (`meu_desempenho.resumo_do_mes`)
        DAS                        a NF das vendas do mês anterior (`dre.dados`)
        Bling, TM e outros         o item do Custo fixo/Assinaturas com o nome
        demais impostos            sem valor: ninguém no Studio sabe
    """
    f = fontes or {}
    fora, cache = [], {}

    def _vez(k, fn):
        if k not in cache:
            try:
                cache[k] = fn()
            except Exception:
                cache[k] = None
        return cache[k]
    for x in itens or []:
        x = dict(x)
        tipo = str(x.get("chave", "")).split("|")[0]
        a, m = x["data"].year, x["data"].month
        pa, pm = (a - 1, 12) if m == 1 else (a, m - 1)
        if x.get("valor"):
            pass
        elif tipo == "salarios":
            x["valor"] = _vez(("folha", a, m), lambda: (f.get("folha") or _folha)(a, m))
        elif tipo == "bonus_headcount":
            x["valor"] = _vez(("bonus", pa, pm), lambda: (f.get("bonus") or _bonus)(pa, pm))
        elif tipo == "das_20":
            x["valor"] = _vez(("das", pa, pm), lambda: (f.get("das") or _das)(pa, pm))
        elif tipo != "impostos_20":
            cad = _vez("cadastro", f.get("cadastro") or _cadastro)
            if cad:
                x["valor"] = _do_cadastro(x["nome"], a, m, *cad)
                x["valor_mensal"] = bool(x["valor"]) and tipo.startswith("tm_")
        fora.append(x)
    return fora


def _folha(a, m):
    import previsto as _pv
    return round(float(_pv._folha(a, m) or 0), 2) or None


def _bonus(a, m):
    import meu_desempenho as _md
    res = _md.resumo_do_mes(a, m) or {}
    tot = sum(float((r.get("dinheiro") or {}).get("metas_pagar", (r.get("dinheiro") or {})
                                                     .get("metas_valor", 0)) or 0)
              for r in res.values() if r.get("dinheiro"))
    return round(tot, 2) or None


def _das(a, m):
    import dre as _dre
    return round(float(_dre.dados(a, m, m)["vendas"]["nf"] or 0), 2) or None


def _cadastro():
    import ajustes as _aj
    import assinaturas as _as
    import custo_fixo as _cf
    g = _cf.carregar("custo_fixo")
    return ((g.fillna("").to_dict("records") if not g.empty else []),
            _as.carregar() or [], _aj.por_item(_aj.carregar()))


def _cartao(x):
    return (f'<div style="background:{TILE};border-left:4px solid {_cor(x["dias"])};'
            f'border-radius:10px;padding:10px 12px;">'
            f'<div style="font-size:11px;font-weight:800;color:{_cor(x["dias"])};">'
            f'{quando(x["dias"]).upper()} · {x["data"]:%d/%m}'
            f'<span style="color:#E8EAED;font-weight:700;">{valor_txt(x)}</span></div>'
            f'<div style="font-size:15px;font-weight:700;">{x["nome"]}</div>'
            f'<div style="font-size:11px;color:{SEC};">{x["detalhe"]}</div></div>')


def mostrar(st_, usuario, hoje):
    """O quadro do topo da Home: o que vence amanhã, em cartões com ✓ Feito.
    Nada vencendo amanhã, nada aparece. Nada de valor — só lembrete."""
    import cheques as _ch
    import nao_operacional as _no
    feitos, erro = carregar_feitos()
    try:
        bol = _ch.carregar()
    except Exception:
        bol = []
    try:
        _df = _no.carregar()
        nao_op = _df.to_dict("records") if not _df.empty else []
    except Exception:
        nao_op = []
    perto = para_mostrar(pendentes(hoje, feitos, bol, nao_op), hoje)
    # O QUE O EXTRATO JÁ MOSTRA PAGO SAI DAQUI (dono, 23/10). Só lê — cache
    # de `lancamentos.carregar` (2 min) e de `previsto.do_mes` (5 min).
    retirados = []
    erro_conferencia = ""
    if perto:
        try:
            import lancamentos as _lan
            import previsto as _pv
            meses = sorted({(x["data"].year, x["data"].month) for x in perto}
                           | {((x["data"] - timedelta(days=JANELA_ANTES)).year,
                               (x["data"] - timedelta(days=JANELA_ANTES)).month) for x in perto})
            lancs = [l for a, m in meses for l in _lan.do_mes(a, m)]
            folha = {}
            if any(str(x["chave"]).startswith("salarios|") for x in perto):
                for a, m in {(x["data"].year, x["data"].month) for x in perto
                             if str(x["chave"]).startswith("salarios|")}:
                    _lm = _lan.do_mes(a, m)
                    _prev, _e = _pv.do_mes(a, m)
                    _comb, _t = _pv.combinar(_lan.resumo_por_finalidade(_lm) if _lm else {},
                                             _prev, _lan.cartao_detalhado(_lm))
                    folha[(a, m)] = sum(c["falta_sair"] for c in _comb if c["finalidade"] == "FOLHA")
            # Todo contrato que poderia disputar um débito dos que estão na
            # janela de algum cartão do quadro.
            _larg = timedelta(days=JANELA_ANTES + JANELA_DEPOIS)
            _ini = min(x["data"] for x in perto) - _larg
            _fim = max(x["data"] for x in perto) + _larg
            perto, retirados = separar_pagos(perto, lancs, folha,
                                             do_nao_operacional(nao_op, _ini, _fim))
        except Exception as _e_conf:
            # O extrato fora do ar não esconde lembrete: mostra todos — e DIZ
            # (23/12). Era `pass`, e erro na conferência parecia "não pago".
            erro_conferencia = f"{type(_e_conf).__name__}: {str(_e_conf)[:120]}"
    if not perto:
        return          # nada vence amanhã: a Home não mostra o quadro
    perto = com_valores(perto)
    with st_.container(border=True):
        st_.markdown(f'<div style="font-size:12px;font-weight:800;letter-spacing:.08em;'
                     f'color:{AMBAR};">🔔 PAGAMENTOS A FAZER · ATÉ O PRÓXIMO DIA ÚTIL</div>',
                     unsafe_allow_html=True)
        if erro:
            st_.caption(f"Não consegui ler o que já foi marcado como feito "
                        f"({erro}) — mostrando todos.")
        if erro_conferencia:
            st_.caption(f"⚠️ Não consegui conferir no extrato: {erro_conferencia} — "
                        "mostrando todos.")
        if retirados:
            st_.caption("✓ Já pagos, retirados pelo extrato: "
                        + " · ".join(f"{x['nome']} ({como})" for x, como in retirados))
        for i in range(0, len(perto), 4):
            cols = st_.columns(4)
            for col, x in zip(cols, perto[i:i + 4]):
                with col:
                    st_.markdown(_cartao(x), unsafe_allow_html=True)
                    # O CALLBACK grava antes do redesenho: o cartão já some
                    # nesta passada, sem `st.rerun()` (que apagava a tela).
                    st_.button("✓ Feito", key=f"lem_{x['chave']}",
                               on_click=marcar_feito, args=(x, usuario),
                               use_container_width=True)


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    ok("5º dia útil de novembro/2026 é 09/11 (02/11 é Finados, sábado não conta)",
       dia_util(2026, 11, 5) == date(2026, 11, 9))
    ok("5º dia útil de outubro/2026 é 07/10",
       dia_util(2026, 10, 5) == date(2026, 10, 7))
    ok("Sexta-feira Santa de 2026 é feriado (03/04)",
       date(2026, 4, 3) in feriados_nacionais(2026))
    ok("salário em fevereiro cai no último dia",
       _dia_no_mes(2026, 2, 30) == date(2026, 2, 28))

    _hoje = date(2026, 10, 15)
    _p = pendentes(_hoje, frozenset())
    _nomes = [(x["data"], x["nome"]) for x in _p]
    ok("os fixos do dono, a partir de 15/10",
       (date(2026, 10, 20), "TM Logística") in _nomes
       and (date(2026, 10, 30), "Salários") in _nomes
       and (date(2026, 11, 9), "Bônus headcount") in _nomes
       and (date(2026, 11, 10), "Bling") in _nomes
       and (date(2026, 11, 5), "TM Logística") in _nomes)
    ok(f"o que passou há mais de {DIAS_PARA_TRAS} dias some (o Bling de 10/10 fica, o 7/10 não)",
       (date(2026, 10, 10), "Bling") in _nomes
       and (date(2026, 10, 7), "Bônus headcount") not in _nomes)
    ok("atrasado tem dias negativos e diz que atrasou",
       quando([x for x in _p if x["nome"] == "Bling"][0]["dias"]) == "atrasado 5 dia(s)")

    # A ENTRADA VEM DO SISTEMA: o boleto na forma das colunas de `cheques`,
    # e o contrato pela normalização de verdade de `nao_operacional`.
    import cheques as _ch_t
    import nao_operacional as _no_t
    _bol = [dict({c: "" for c in _ch_t.COLUNAS}, id="b1", tipo="BOLETO",
                 vencimento="2026-10-22", favorecido="Fornecedor X",
                 situacao="EM ABERTO", valor=500.0),
            dict({c: "" for c in _ch_t.COLUNAS}, id="b2", tipo="BOLETO",
                 vencimento="2026-10-18", favorecido="Pago Ltda",
                 situacao="PAGO", valor=80.0)]
    _contr = _no_t._normalizar([{
        "programa": "PRONAMP 1", "conta_aporte": "Itaú 99275-0",
        "data_contratacao": "2025-01-10", "carencia_meses": 6,
        "prazo_meses": 36, "aporte": 100000, "dia_debito": 18}])
    _p2 = pendentes(_hoje, frozenset(), _bol, _contr)
    _n2 = {(x["data"], x["nome"], x["detalhe"]) for x in _p2}
    ok("boleto em aberto entra pelo vencimento; o pago não",
       (date(2026, 10, 22), "Boleto · Fornecedor X", "importado no sistema") in _n2
       and not any("Pago Ltda" in x["nome"] for x in _p2))
    ok("o não operacional entra no dia do débito, com a conta",
       (date(2026, 10, 18), "Não operacional · PRONAMP 1",
        "conta Itaú 99275-0") in _n2)

    # O FEITO PELA CADEIA: o que `marcar_feito` grava é o que `carregar_feitos`
    # lê e o que `pendentes` deixa de mostrar.
    _linhas = []

    class _Aba:
        def append_row(self, r, value_input_option=None):
            _linhas.append(dict(zip(COLUNAS, r)))

        def get_all_records(self):
            return list(_linhas)
    _g = _aba
    try:
        globals()["_aba"] = lambda: _Aba()
        _tm = [x for x in _p if x["data"] == date(2026, 10, 20)][0]
        _ok, _err = marcar_feito(_tm, "leo")
        _feitos, _e2 = carregar_feitos()
        ok("Feito grava e o lembrete sai",
           _ok and not _err and _tm["chave"] in _feitos
           and all(x["chave"] != _tm["chave"]
                   for x in pendentes(_hoje, _feitos)))
        ok("e só daquela data: a TM de 05/11 continua",
           any(x["data"] == date(2026, 11, 5) and x["nome"] == "TM Logística"
               for x in pendentes(_hoje, _feitos)))
    finally:
        globals()["_aba"] = _g
        carregar_feitos.clear()
    # 09/11: O VALOR À FRENTE DA DATA (decisão nova do dono; a de 15/10 era
    # "sem valor"). Pela cadeia: os boletos de `dos_boletos` e as regras de
    # `das_regras`, com as leituras trocadas por números conhecidos.
    _vb = dos_boletos([{"id": 7, "tipo": "BOLETO", "favorecido": "APEXIMP", "vencimento": "2026-11-07",
                        "situacao": "EM ABERTO", "valor": "1234,5"}],
                      date(2026, 11, 1), date(2026, 11, 30))
    ok("boleto leva o valor dele, e o cartão o mostra à frente da data",
       _vb and _vb[0]["valor"] == 1234.5
       and "07/11<span" in _cartao(dict(_vb[0], dias=0)) and "R$ 1.234,50" in _cartao(dict(_vb[0], dias=0)))
    _rg = das_regras(date(2026, 11, 1), date(2026, 11, 30))
    _cf9 = [{"item": "Bling ERP", "valor_mensal": 450, "vigente_desde": "2026-01"},
            {"item": "TM Logística", "valor_mensal": 900, "vigente_desde": "2026-01"}]
    _cv = {x["nome"] + ("" if x["nome"] in ("DAS", "Demais impostos") else x["data"].isoformat()): x
           for x in com_valores(_rg, {
        "folha": lambda a, m: 32000.0, "bonus": lambda a, m: 2550.0 if (a, m) == (2026, 10) else None,
        "das": lambda a, m: 1800.0 if (a, m) == (2026, 10) else None,
        "cadastro": lambda: (_cf9, [], {})})}
    ok("salários = a folha do mês; bônus = as metas do mês ANTERIOR; DAS = NF do mês anterior",
       _cv["Salários2026-11-30"]["valor"] == 32000.0
       and _cv["Bônus headcount2026-11-09"]["valor"] == 2550.0
       and _cv["DAS"]["valor"] == 1800.0)
    ok("Bling e TM pelo cadastro; TM marcada como valor do mês (são duas datas)",
       _cv["Bling2026-11-10"]["valor"] == 450.0
       and valor_txt(_cv["TM Logística2026-11-05"]) == " · R$ 900,00/mês")
    ok("demais impostos: sem valor, e o cartão não inventa zero",
       not _cv["Demais impostos"].get("valor")
       and "R$" not in _cartao(dict(_cv["Demais impostos"], dias=0)))
    _q = com_valores(_rg[:1], {"cadastro": lambda: 1 / 0})
    ok("leitura que quebra deixa o cartão sem valor, e não derruba o quadro",
       len(_q) == 1 and not _q[0].get("valor"))
    ok("o nome do item casa por palavra inteira (TM não pega 'TMX')",
       _do_cadastro("TM Logística", 2026, 11, [{"item": "TMX Logística", "valor_mensal": 1}], [], {}) is None)
    # 16/10, o dono: só o que vence no próximo dia útil; o de hoje e o
    # atrasado sem Feito continuam.
    _qui, _sex = date(2026, 10, 15), date(2026, 10, 16)
    _it = [{"data": _qui + timedelta(days=k), "dias": k, "nome": str(k)} for k in (-3, 0, 1, 2, 3, 4, 5)]
    ok("quinta: aparece o atrasado, o de hoje e o de sexta — o de sábado não",
       [x["dias"] for x in para_mostrar(_it, _qui)] == [-3, 0, 1])
    ok("sexta: entram sábado, domingo e segunda (o próximo dia útil)",
       [x["data"] for x in para_mostrar(_it, _sex)][-1] == date(2026, 10, 19)
       and date(2026, 10, 20) not in [x["data"] for x in para_mostrar(_it, _sex)])
    ok("dia comum: ter 10/11 → qua 11/11",
       proximo_dia_util(date(2026, 11, 10)) == date(2026, 11, 11))
    ok("feriado no meio: sex 13/11 → seg 16/11 (15/11 é domingo)",
       proximo_dia_util(date(2026, 11, 13)) == date(2026, 11, 16))
    ok("feriado no dia útil seguinte: qui 19/11 → seg 23/11 (20/11 é feriado)",
       proximo_dia_util(date(2026, 11, 19)) == date(2026, 11, 23))
    ok("pela cadeia: em 09/10 (sex) aparece o Bling de 10/10 (sáb) e nada da TM de 20/10",
       [(x["data"], x["nome"]) for x in para_mostrar(pendentes(date(2026, 10, 9), frozenset()), date(2026, 10, 9))]
       == [(date(2026, 10, 5), "TM Logística"), (date(2026, 10, 7), "Bônus headcount"), (date(2026, 10, 10), "Bling")])
    # IMPOSTOS DO DIA 20 (20/10): na segunda 19/10 o próximo dia útil é a
    # terça 20/10, e o lembrete dos impostos tem de estar na Home.
    _imp = [x for x in para_mostrar(pendentes(date(2026, 10, 19), frozenset()), date(2026, 10, 19))
            if x["nome"] in ("DAS", "Demais impostos")]
    ok("os impostos do dia 20 aparecem no dia útil anterior (DAS e demais)",
       sorted(x["nome"] for x in _imp) == ["DAS", "Demais impostos"]
       and all(x["data"] == date(2026, 10, 20) for x in _imp))
    # FIM DE SEMANA (20/10): 20/12/2026 é domingo. O DAS antecipa para a
    # sexta 18/12; os demais adiam para a segunda 21/12. Pela cadeia das REGRAS.
    _dez = {x["nome"]: x["data"] for x in das_regras(date(2026, 12, 1), date(2026, 12, 31))
            if x["nome"] in ("DAS", "Demais impostos")}
    ok("dia 20 no domingo: DAS antecipa para sex 18/12, demais adiam para seg 21/12",
       _dez == {"DAS": date(2026, 12, 18), "Demais impostos": date(2026, 12, 21)})
    ok("dia 20 em dia útil não mexe: ter 20/10 fica 20/10 nos dois sentidos",
       dia_util_anterior(date(2026, 10, 20)) == dia_util_seguinte(date(2026, 10, 20)) == date(2026, 10, 20))
    ok("feriado também desloca: sex 20/11 (Consciência Negra) → DAS qui 19/11, demais seg 23/11",
       (dia_util_anterior(date(2026, 11, 20)), dia_util_seguinte(date(2026, 11, 20)))
       == (date(2026, 11, 19), date(2026, 11, 23)))

    # ══ JÁ PAGO NO EXTRATO (dono, 23/10) ═════════════════════════════════
    # Os lembretes saem da cadeia (`das_regras`); os lançamentos na forma de
    # `lancamentos.do_mes`: saída negativa, favorecido, descrição, finalidade.
    _out = {x["chave"].split("|")[0]: x for x in das_regras(date(2026, 10, 1), date(2026, 10, 31))}
    _L = lambda d, v, fav, fin="", desc="": {"data": d, "valor": v, "favorecido": fav,
                                           "descricao": desc, "finalidade": fin}
    _lancs = [_L("2026-10-19", -1520.33, "RECEITA FEDERAL", "IMPOSTO"),
              _L("2026-10-20", -880.0, "TM LOGISTICA", "FLEX"),
              _L("2026-10-09", -89.9, "", "SERVIÇO", "PIX BLING SISTEMAS"),
              _L("2026-10-21", -300.0, "PREFEITURA MUNICIPAL", "IMPOSTO"),
              _L("2026-10-04", 900.0, "TM LOGISTICA", "FLEX")]   # ENTRADA não conta
    ok("DAS: a RECEITA FEDERAL de 19/10 tira o lembrete do dia 20",
       pago_no_extrato(_out["das_20"], _lancs)[0])
    ok("TM do dia 05 NÃO casa com o pagamento do dia 20, nem com a entrada do dia 04",
       not pago_no_extrato(_out["tm_05"], _lancs)[0] and pago_no_extrato(_out["tm_20"], _lancs)[0])
    ok("Bling pelo nome na descrição; 'BLINGO' não seria Bling",
       pago_no_extrato(_out["bling"], _lancs)[0]
       and not pago_no_extrato(_out["bling"], [_L("2026-10-09", -50.0, "BLINGO LTDA")])[0])
    ok("demais impostos: IMPOSTO que não é DAS conta; só o DAS não basta",
       pago_no_extrato(_out["impostos_20"], _lancs)[0]
       and not pago_no_extrato(_out["impostos_20"], _lancs[:1])[0])
    ok("salários: só sai quando a folha do mês está toda paga",
       pago_no_extrato(_out["salarios"], [], {(2026, 10): 0.0})[0]
       and not pago_no_extrato(_out["salarios"], [], {(2026, 10): 150.0})[0]
       and not pago_no_extrato(_out["salarios"], [], {})[0])
    ok("bônus headcount nunca é retirado pelo extrato (é igual a um salário lá)",
       not pago_no_extrato(_out["bonus_headcount"], _lancs, {(2026, 10): 0.0})[0])
    _no_item = {"chave": "naoop:PRONAMPE|2026-10-15", "data": date(2026, 10, 15), "valor": 2350.0}
    ok("não operacional: casa pelo valor da parcela, dentro da janela",
       pago_no_extrato(_no_item, [_L("2026-10-15", -2350.0, "DEB AUTOMATICO")])[0]
       and not pago_no_extrato(_no_item, [_L("2026-10-15", -2100.0, "DEB AUTOMATICO")])[0])
    _fica, _sai = separar_pagos(list(_out.values()), _lancs)
    ok("separar_pagos: tira os pagos, diz como soube, mantém os outros",
       {x["chave"].split("|")[0] for x, _c in _sai} == {"das_20", "tm_20", "bling", "impostos_20"}
       and all("visto no extrato" in c for _x, c in _sai)
       and "bonus_headcount" in {x["chave"].split("|")[0] for x in _fica})

    # ── 23/12: OS 7 CARTÕES QUE FICARAM NA HOME, PELA CADEIA INTEIRA ──────
    # O dono importou os extratos Itaú LG e MS de 01 a 23/12 e nenhum cartão
    # saiu. As linhas são as dos arquivos reais (Extrato_LG/MS_23-12-2026,
    # transcritas na Triagem e conferidas com o gravado na aba): .xlsx no
    # layout do Itaú → `extrato_itau.ler` → `favorecidos.classificar` →
    # `lancamentos.gravar` numa aba falsa → `carregar`. Os contratos são os 7
    # da aba real (programa, conta, dia do débito) e as parcelas previstas
    # que o quadro mostrava.
    import io as _io
    import openpyxl as _ox
    import extrato_itau as _ei
    import favorecidos as _fv
    import lancamentos as _lan_t

    # Os dois arquivos REAIS, célula por célula (openpyxl, na Triagem). Ficam
    # só os CNPJs das NOSSAS empresas (a regra do grupo lê o CNPJ); o resto da
    # coluna sai, e as pessoas físicas viram PESSOA A, B… — dado de banco de
    # gente não vai para o repositório. O LG vem do mais novo para o mais velho; o MS, ao
    # contrário. Os GIRO trazem "ITAU UNIBANCO S/A" na Razão Social — e o de
    # 07/12, nada: o casamento é pela descrição.
    _REAIS = """=== Extrato_LG_23-12-2026.xlsx ===
Atualização:|23/12/2026 11:11:23||||
Nome:|LITTLE GLASS||||
Agência:|8136||||
Conta:|0099659-5||||
Lançamentos|||||
Periodo:|01/12/2026 até 23/12/2026||||
Data|Lançamento|Razão Social|CPF/CNPJ|Valor (R$)|Saldo (R$)
23/12/2026|SALDO EM CONTA CORRENTE||||48467.79
23/12/2026|PIX ENVIADO|MARTINSOUSA|42.831.536/0001-07|-1200.0|
23/12/2026|PIX RECEBIDO MARTINS23/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|1574.7|
23/12/2026|PIX RECEBIDO MARTINS23/12|MARTINSOUSA|42.831.536/0001-07|7696.93|
23/12/2026|PIX RECEBIDO LITTLE 23/12|LITTLE GLASS|40.669.811/0001-02|6076.88|
23/12/2026|PIX RECEBIDO LITTLE 23/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|3086.76|
23/12/2026|PARCELA GIRO 14/48|ITAU UNIBANCO S/A||-1350.14|
22/12/2026|SALDO TOTAL DISPONÍVEL DIA||||32582.25
22/12/2026|REND PAGO APLIC AUT APR|||0.03|
22/12/2026|PARCELA GIRO 08/48|ITAU UNIBANCO S/A||-1977.35|
22/12/2026|SISPAG VISA CD0004058194|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||35.99|
22/12/2026|SISPAG MAST CD0004058194|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||21.99|
21/12/2026|SALDO TOTAL DISPONÍVEL DIA||||34501.59
21/12/2026|CH COMPENSADO 341 000620|||-940.55|
21/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.12|
21/12/2026|PIX RECEBIDO MARTINS21/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|1827.36|
21/12/2026|PIX RECEBIDO MARTINS21/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|6261.75|
21/12/2026|PIX RECEBIDO LITTLE 21/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|3437.95|
21/12/2026|TED RECEBIDA 745.0001.MODA M B I|MODA MUNDIAL BRASIL INTERMEDIACAO DE MEIOS ELETRON||38.69|
21/12/2026|PAGAMENTOS|DAS-SIMPLES NACIONAL-COD BARRAS||-9423.91|
21/12/2026|PAGAMENTOS|DAS-SIMPLES NACIONAL-COD BARRAS||-10883.78|
18/12/2026|SALDO TOTAL DISPONÍVEL DIA||||44183.96
18/12/2026|SABESP 0212932284|||-163.96|
18/12/2026|RESGATE CDB|||3591.63|
18/12/2026|CH COMPENSADO 341 000606|||-1664.09|
18/12/2026|CH COMPENSADO 341 000608|||-1348.81|
18/12/2026|PIX ENVIADO|APEXIMP||-3364.8|
18/12/2026|SISPAG SALARIOS|||-1250.0|
18/12/2026|PAGAMENTOS|RECEITA FED-DARF NUMERADO-CB||-356.62|
18/12/2026|SISPAG SALARIOS|||-1350.0|
18/12/2026|SISPAG SALARIOS|||-668.86|
18/12/2026|SISPAG SALARIOS|||-334.43|
18/12/2026|SISPAG SALARIOS|||-334.43|
18/12/2026|BOLETO PAGO|TM LOGISTICA||-1408.44|
18/12/2026|PIX ENVIADO|PESSOA A||-1003.29|
18/12/2026|PIX RECEBIDO MARTINS18/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|1902.19|
18/12/2026|PIX RECEBIDO LITTLE 18/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|656.7|
18/12/2026|PIX RECEBIDO MARTINS18/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|4630.53|
18/12/2026|PIX RECEBIDO LITTLE 18/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|3820.33|
17/12/2026|SALDO TOTAL DISPONÍVEL DIA||||42830.31
17/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.04|
17/12/2026|PARCELA GIRO 08/48|ITAU UNIBANCO S/A||-971.13|
16/12/2026|SALDO TOTAL DISPONÍVEL DIA||||43801.4
16/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.14|
16/12/2026|PARCELA GIRO 27/48|ITAU UNIBANCO S/A||-3532.63|
15/12/2026|SALDO TOTAL DISPONÍVEL DIA||||47333.89
15/12/2026|PAGAMENTOS|IFOOD.COM AGENCIA DE RESTAURANTES ONLINE S.A.||-60.02|
15/12/2026|SISPAG VISA CD0004058194|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||24.69|
15/12/2026|SISPAG MAST CD0004058194|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||24.69|
14/12/2026|SALDO TOTAL DISPONÍVEL DIA||||47344.53
14/12/2026|PIX RECEBIDO MARTINS14/12|MARTINSOUSA|42.831.536/0001-07|16664.68|
14/12/2026|PIX RECEBIDO LITTLE 14/12|LITTLE GLASS|40.669.811/0001-02|8000.0|
14/12/2026|PIX RECEBIDO MARTINS14/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|2467.65|
14/12/2026|PIX RECEBIDO LITTLE 14/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|8599.83|
14/12/2026|PIX RECEBIDO MARTINS14/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|6697.46|
14/12/2026|TED RECEBIDA 745.0001.MODA M B I|MODA MUNDIAL BRASIL INTERMEDIACAO DE MEIOS ELETRON||145.17|
11/12/2026|SALDO TOTAL DISPONÍVEL DIA||||4769.74
11/12/2026|BUSINESS 4004-7311|||-5.2|
11/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.04|
11/12/2026|BOLETO PAGO|TRES AO CUBO CONSULTORIA CONTABIL L||-1813.64|
11/12/2026|BOLETO PAGO|LWSA S A||-200.0|
11/12/2026|TAR CH VALOR SUP 000586|ITAU UNIBANCO S/A||-51.0|
11/12/2026|PIX ENVIADO|PESSOA B||-150.0|
10/12/2026|SALDO TOTAL DISPONÍVEL DIA||||6989.54
10/12/2026|CH COMPENSADO 077 000586|||-5302.45|
10/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.02|
10/12/2026|PIX RECEBIDO MARTINS10/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|4233.76|
09/12/2026|SALDO TOTAL DISPONÍVEL DIA||||8058.21
09/12/2026|CH COMPENSADO 001 000597|||-1202.05|
09/12/2026|CH COMPENSADO 001 000605|||-1456.37|
09/12/2026|CH COMPENSADO 001 000598|||-1619.46|
09/12/2026|CH COMPENSADO 001 000603|||-1245.61|
09/12/2026|CH COMPENSADO 001 000596|||-1174.29|
09/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.5|
09/12/2026|PIX RECEBIDO LITTLE 09/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|2819.57|
09/12/2026|PIX ENVIADO|BEELINE BRASIL||-11555.0|
08/12/2026|SALDO TOTAL DISPONÍVEL DIA||||23490.92
08/12/2026|CH COMPENSADO 001 000593|||-1745.4|
08/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.08|
08/12/2026|PIX ENVIADO|MARTINSOUSA|42.831.536/0001-07|-2000.0|
08/12/2026|PIX ENVIADO|PESSOA A||-274.32|
08/12/2026|SISPAG SALARIOS|||-254.93|
08/12/2026|SISPAG SALARIOS|||-361.18|
08/12/2026|SISPAG SALARIOS|||-601.97|
08/12/2026|SISPAG SALARIOS|||-89.79|
08/12/2026|PIX RECEBIDO MARTINS08/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|4147.28|
08/12/2026|SISPAG VISA CD0004058194|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||35.99|
08/12/2026|SISPAG MAST CD0004058194|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||24.69|
07/12/2026|SALDO TOTAL DISPONÍVEL DIA||||24610.47
07/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.25|
07/12/2026|PARCELA GIRO 16/48|||-4980.36|
07/12/2026|SISPAG SALARIOS|||-1500.0|
07/12/2026|SISPAG SALARIOS|||-3000.0|
07/12/2026|PIX RECEBIDO LITTLE 07/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|4017.86|
07/12/2026|RECEBIMENTOS|MARTINS E SOUSA IMPORTACAO E REPRESENTACAO LTDA||2000.0|
04/12/2026|SALDO TOTAL DISPONÍVEL DIA||||28072.72
04/12/2026|CH COMPENSADO 001 000591|||-1450.25|
04/12/2026|CH COMPENSADO 001 000592|||-1332.43|
04/12/2026|CH COMPENSADO 341 000590|||-2571.95|
04/12/2026|BOLETO PAGO|TM LOGISTICA||-1429.48|
04/12/2026|PIX RECEBIDO LITTLE 04/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|1000.0|
04/12/2026|PIX RECEBIDO MARTINS04/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|3389.29|
04/12/2026|PIX RECEBIDO LITTLE 04/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|2708.41|
03/12/2026|SALDO TOTAL DISPONÍVEL DIA||||27759.13
03/12/2026|CH COMPENSADO 237 000585|||-2651.22|
03/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.14|
02/12/2026|SALDO TOTAL DISPONÍVEL DIA||||30410.21
02/12/2026|DA VIVO FIXO 924889|||-99.99|
02/12/2026|IOF|||-0.4|
02/12/2026|RESGATE CDB|||14617.47|
02/12/2026|SISPAG SALARIOS|||-1350.0|
02/12/2026|PIX ENVIADO|GRUPO GARCIA IMOBILIARIA||-1340.0|
02/12/2026|PIX ENVIADO|GRUPO GARCIA IMOBILIARIA||-1360.0|
02/12/2026|PIX ENVIADO|PESSOA C||-200.0|
01/12/2026|SALDO TOTAL DISPONÍVEL DIA||||20143.13
01/12/2026|CH COMPENSADO 001 000578|||-1661.6|
01/12/2026|CH COMPENSADO 001 000580|||-1505.69|
01/12/2026|BUSINESS 6202-5907|||-14870.94|
01/12/2026|BUSINESS 4005-0759|||-1538.7|
01/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||1.32|
01/12/2026|SISPAG VISA CD0004058194|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||85.37|
01/12/2026|SISPAG MAST CD0004058194|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||52.39|
30/11/2026|SALDO ANTERIOR||||39580.98
=== Extrato_MS_23-12-2026.xlsx ===
Atualização:|23/12/2026 11:13:06||||
Nome:|MARTINSOUSA||||
Agência:|8136||||
Conta:|0099275-0||||
Lançamentos|||||
Periodo:|01/12/2026 até 23/12/2026||||
Data|Lançamento|Razão Social|CPF/CNPJ|Valor (R$)|Saldo (R$)
30/11/2026|SALDO ANTERIOR||||94.76
01/12/2026|SISPAG MAST CD0004325826|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||69.79|
01/12/2026|SALDO TOTAL DISPONÍVEL DIA||||164.55
02/12/2026|IOF|||-34.18|
02/12/2026|SALDO TOTAL DISPONÍVEL DIA||||130.37
04/12/2026|PIX RECEBIDO BYTEDAN04/12|BYTEDANCE BRASIL TECNOLOGIA LTDA.||611.65|
04/12/2026|PIX RECEBIDO BRUNO C04/12|PESSOA D||849.0|
04/12/2026|PIX RECEBIDO LITTLE 04/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|260.85|
04/12/2026|SISPAG FORNECEDORES|||-1637.59|
04/12/2026|SALDO TOTAL DISPONÍVEL DIA||||214.28
07/12/2026|TED RECEBIDA 745.0001.MODA M B I|MODA MUNDIAL BRASIL INTERMEDIACAO DE MEIOS ELETRON||28.69|
07/12/2026|TED RECEBIDA 745.0001.MODA M B I|MODA MUNDIAL BRASIL INTERMEDIACAO DE MEIOS ELETRON||68.79|
07/12/2026|SISPAG FORNECEDORES|||-2132.36|
07/12/2026|JUROS LIMITE DA CONTA|||-179.44|
07/12/2026|SALDO TOTAL DISPONÍVEL DIA||||-2000.04
08/12/2026|SISPAG MAST CD0004325826|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||16.5|
08/12/2026|RECEBIMENTOS|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|2000.0|
08/12/2026|SALDO TOTAL DISPONÍVEL DIA||||16.46
10/12/2026|PIX RECEBIDO LITTLE 10/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|584.14|
10/12/2026|SISPAG FORNECEDORES PAG TIT 794456539000|||-200.0|
10/12/2026|SALDO TOTAL DISPONÍVEL DIA||||400.6
11/12/2026|PIX RECEBIDO BYTEDAN11/12|BYTEDANCE BRASIL TECNOLOGIA LTDA.||974.09|
11/12/2026|SALDO TOTAL DISPONÍVEL DIA||||1374.69
14/12/2026|TED RECEBIDA 745.0001.MODA M B I|MODA MUNDIAL BRASIL INTERMEDIACAO DE MEIOS ELETRON||79.29|
14/12/2026|SALDO TOTAL DISPONÍVEL DIA||||1453.98
15/12/2026|SISPAG MAST CD0004325826|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||122.18|
15/12/2026|SISPAG VISA CD0004325826|SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA||68.79|
15/12/2026|SALDO TOTAL DISPONÍVEL DIA||||1644.95
18/12/2026|PIX RECEBIDO BYTEDAN18/12|BYTEDANCE BRASIL TECNOLOGIA LTDA.||1056.95|
18/12/2026|SISPAG FORNECEDORES|||-1604.02|
18/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.01|
18/12/2026|SALDO TOTAL DISPONÍVEL DIA||||1097.89
21/12/2026|TED RECEBIDA 745.0001.MODA M B I|MODA MUNDIAL BRASIL INTERMEDIACAO DE MEIOS ELETRON||69.79|
21/12/2026|PARCELA GIRO 22/48|ITAU UNIBANCO S/A||-3475.47|
21/12/2026|RENDIMENTOS REND PAGO APLIC AUT MAIS|||0.02|
21/12/2026|SALDO TOTAL DISPONÍVEL DIA||||-2307.77
23/12/2026|PIX RECEBIDO MARTINS23/12|MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA|42.831.536/0001-07|624.85|
23/12/2026|PIX RECEBIDO LITTLE 23/12|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|564.62|
23/12/2026|RECEBIMENTOS|LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA|40.669.811/0001-02|1200.0|
23/12/2026|SALDO EM CONTA CORRENTE||||81.7"""

    def _xlsx(bloco):
        wb = _ox.Workbook()
        ws = wb.active
        for lin in bloco.split("\n")[1:]:
            cel = lin.split("|")
            ws.append([(float(v) if k in (4, 5) and v and v[0] in "-0123456789" else (v or None))
                       for k, v in enumerate(cel)])
        b = _io.BytesIO()
        wb.save(b)
        return b.getvalue()
    _LG, _MS = [_xlsx(b) for b in _REAIS.split("=== ")[1:]]

    # ── 25/12 (3b): O SALDO QUE O BANCO ESCREVE, do arquivo real ─────────
    # Saldo de 30/11 + tudo o que o Studio LEU de 01 a 22/12 tem de dar o
    # saldo que o banco escreveu em 22/12 — é a prova de que o leitor não
    # perdeu linha (Forma 10), com a conta do próprio banco.
    _lg_l, _lg_cab, _ = _ei.ler(_LG)
    _ms_l, _ms_cab, _ = _ei.ler(_MS)
    _sd = {d: (v, f) for d, v, f in _lg_cab["saldos"]}
    _mov = round(sum(l["valor"] for l in _lg_l if str(l["data"]) <= "2026-12-22"), 2)
    ok("3b: o leitor do Itaú guarda os saldos do arquivo (30/11 fechado, 23/12 parcial)",
       _sd.get("2026-11-30") == (39580.98, True) and _sd.get("2026-12-22") == (32582.25, True)
       and _sd.get("2026-12-23") == (48467.79, False)
       and dict((d, v) for d, v, f in _ms_cab["saldos"]).get("2026-12-21") == -2307.77)
    ok("3b: saldo de 30/11 + o que o Studio leu = saldo do banco em 22/12 (LG, real)",
       round(39580.98 + _mov, 2) == 32582.25)
    ok("3b: o SALDO EM CONTA CORRENTE não conta mais como linha não lida",
       _lg_cab["_linhas_nao_lidas"] == 0 and _ms_cab["_linhas_nao_lidas"] == 0)

    class _AbaT:
        def __init__(self):
            self.linhas = [_lan_t.COLUNAS]
        def get_all_records(self):
            return [dict(zip(self.linhas[0], l)) for l in self.linhas[1:]]
        def append_rows(self, ls, **kw):
            self.linhas += [[str(c) for c in l] for l in ls]
    _at = _AbaT()
    _g_at = _lan_t._aba
    try:
        _lan_t._aba = lambda: _at
        _lan_t.carregar.clear()
        for _arq in (_LG, _MS):
            _ls, _cab, _err = _ei.ler(_arq)
            _cl, _fila = _fv.classificar(_ls, {})
            _lan_t.gravar(_cl, f"itau-{_cab.get('conta', '?')}", "leo")
        _lan_t.carregar.clear()
        _grav = _lan_t.carregar()
    finally:
        _lan_t._aba = _g_at
        _lan_t.carregar.clear()
    ok("23/12: o arquivo real inteiro entra (105 no LG, 27 no MS), sem duplicar",
       len(_grav) == 132 and len({l["id"] for l in _grav}) == 132)
    ok("23/12: o nome do Itaú (Razão Social) chega ao favorecido gravado",
       any(l["favorecido"] == "TM LOGISTICA" for l in _grav)
       and any(l["favorecido"] == "RECEITA FED-DARF NUMERADO-CB" for l in _grav))

    # 25/12: ENTRADA DE EMPRESA DO GRUPO NO ITAÚ é transferência, mesmo com o
    # cadastro dizendo MERCADO LIVRE para o nome (que é o certo no Inter).
    # O cadastro abaixo é o da aba real para esses nomes (medido em 25/12).
    _cad_real = {(_fv.chave(n), "entrada"): {"favorecido": n, "finalidade": "MERCADO LIVRE",
                                             "tipo": "entrada"}
                 for n in ("LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA",
                           "MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA",
                           "MARTINSOUSA")}
    _do_grupo = [l for l in _grav if l["valor"] > 0
                 and l["descricao"].upper().startswith(("PIX RECEBIDO LITTLE", "PIX RECEBIDO MARTINS"))]
    _g_cad_t = _fv.carregar
    try:
        _fv.carregar = lambda: _cad_real
        _lidas = _lan_t.aplicar_cadastro([dict(l) for l in _do_grupo])
        # Na IMPORTAÇÃO também: o arquivo real do LG classificado com o
        # cadastro real — o nome diz MERCADO LIVRE, a trava do grupo vence.
        _imp = [l for l in _fv.classificar(_ei.ler(_LG)[0], _cad_real)[0]
                if l["valor"] > 0 and l["descricao"].upper().startswith(
                    ("PIX RECEBIDO LITTLE", "PIX RECEBIDO MARTINS"))]
        _cl_inter, _ = _fv.classificar([{"data": "2026-10-01", "valor": 900.0,
                                         "descricao": 'Pix recebido: "Cp :10573521-LITTLE GLASS COMERCIO DE AROMATI',
                                         "favorecido": "LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA"}],
                                       _cad_real)
    finally:
        _fv.carregar = _g_cad_t
    ok("25/12: os 27 Pix do grupo que entram no Itaú (LITTLE e MARTINS, linhas reais) "
       "são transferência — gravados e relidos, com o cadastro dizendo MERCADO LIVRE",
       len(_do_grupo) == 27
       and len(_imp) == 23
       and all(l["finalidade"] == "TRANSFERENCIA ENTRE CONTAS" for l in _do_grupo + _lidas + _imp))
    ok("25/12: o mesmo nome no INTER (vindo do Mercado Pago) continua MERCADO LIVRE",
       _cl_inter[0]["finalidade"] == "MERCADO LIVRE")

    _contratos = [
        {"programa": p_, "conta_aporte": c_, "dia_debito": d_, "parcela": v_,
         "data_contratacao": "2025-06-01", "carencia_meses": 0, "prazo_meses": 48}
        for p_, c_, d_, v_ in (("PRONAMP LG", "Itaú LG", 18, 3304.86),
                               ("PRONAMP LG2", "Itaú LG", 23, 1263.80),
                               ("PRONAMP MS", "Itaú MS", 20, 3254.01),
                               ("PRONAMP MS2", "Inter MS", 26, 2000.00),
                               ("PRONAMP LG3", "Itaú LG", 17, 900.00),
                               ("PRONAMP LG4", "Itaú LG", 22, 1754.30),
                               ("PRONAMP LG5", "Itaú LG", 7, 800.00))]
    _hoje = date(2026, 12, 23)
    _sete = [x for x in pendentes(_hoje, set(), [], _contratos)
             if x["data"] <= date(2026, 12, 23)
             and x["chave"].split("|")[0] in ("tm_20", "das_20", "impostos_20",
                                              "naoop:PRONAMP LG", "naoop:PRONAMP MS",
                                              "naoop:PRONAMP LG4", "naoop:PRONAMP LG2")]
    _todos = do_nao_operacional(_contratos, date(2026, 11, 20), date(2027, 1, 10))
    _f7, _s7 = separar_pagos(_sete, _grav, None, _todos)
    _como = {x["chave"].split("|")[0]: c for x, c in _s7}
    ok("23/12: os 7 cartões da Home saem pelo extrato real, nenhum fica",
       len(_sete) == 7 and not _f7 and len(_s7) == 7, )
    ok("23/12: cada contrato pega o SEU débito, um a um (LG3 fica com 17/12; LG com 16/12)",
       "16/12 · R$ 3.532,63" in _como.get("naoop:PRONAMP LG", "")
       and "21/12 · R$ 3.475,47" in _como.get("naoop:PRONAMP MS", "")
       and "22/12 · R$ 1.977,35" in _como.get("naoop:PRONAMP LG4", "")
       and "23/12 · R$ 1.350,14" in _como.get("naoop:PRONAMP LG2", ""))
    ok("23/12: o contrato mostra previsto × debitado",
       "previsto R$ 3.304,86, diferença R$ +227,77" in _como.get("naoop:PRONAMP LG", ""))
    ok("23/12: TM pelo nome, DAS pelo nome, o DARF sem finalidade pelo nome (e não o DAS)",
       "18/12 · R$ 1.408,44" in _como.get("tm_20", "")
       and "21/12" in _como.get("das_20", "")
       and "18/12 · R$ 356,62" in _como.get("impostos_20", ""))
    ok("23/12: débito da MS não serve a contrato da LG",
       not casar_contratos([x for x in _todos if "PRONAMP LG|" in x["chave"]
                            and x["data"] == date(2026, 12, 18)],
                           [l for l in _grav if l["conta"] == "itau-0099275-0"]))

    print(f"\nfalhas: {falhas}")
    sys.exit(1 if falhas else 0)
