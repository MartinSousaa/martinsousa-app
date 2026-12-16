"""lpv_mensal.py — o LPV e o CUSTO POR VENDA que o Studio calcula, mês a mês.

DUAS CONTAS, DOIS NOMES — conferido na planilha do dono em 05/10
------------------------------------------------------------------
Até 05/10 este arquivo chamava de "LPV" o custo OPERACIONAL ÷ vendas. A
planilha Controle MS do dono separa as duas contas por nome:

    LPV              (custo fixo + não operacional) ÷ vendas do mês
                     DIN FINANÇAS!Y53 "LPV (FIXO E N OPER.)" = C8 ÷ vendas;
                     C8 = CUSTOS FIXOS!D17 (contas, aluguéis, Léo, Renan,
                     Monique — SEM colaboradores) + D25 (PRONAMPs).
                     O dono: "Eu não disse que o LPV era o meu custo fixo
                     dividido pelo número de vendas?" (25/09).
    CUSTO POR VENDA  custo operacional do mês ÷ vendas do mês
                     BASE DE VENDAS!AO; o C.O é DIN FINANÇAS!Y69.

O C.O já sai DENTRO da margem de contribuição (coluna CUSTO OP., rateado pela
participação no faturamento). O LPV não: por isso lucro líquido por venda =
margem de contribuição por venda − LPV, e UC = margem ÷ LPV (UNI. CONT.).

No Studio o custo fixo do LPV é: a grade Custo fixo + a Folha salarial
(gestores: Léo, Renan, Monique) + Assinaturas + Não operacional, do mês. Os
colaboradores CLT ficam fora — saem da Reserva (dono, 05/10).

O CUSTO OPERACIONAL (o que este arquivo já calculava)
-----------------------------------------------------

ATÉ 02/10 O LPV ERA DIGITADO
----------------------------
O dono fazia a conta na planilha DIN FINANÇAS e digitava o resultado em
Gestão → Financeiro → LPV Mensal. A conta, conferida contra os números dele
(jan/2026: 3.610,87 + 7.614,05 + 3.262,37 = 14.487,29):

    C.O do mês = saídas por PIX que não são mercadoria
               + compras no cartão que não são mercadoria
               + (o que se pagou de Flex − o reembolso do Flex nas vendas)
    LPV        = C.O do mês ÷ número de vendas do mês

O QUE ENTRA, E DE ONDE VEM
--------------------------
- As saídas: `lancamentos`, com o cadastro de favorecidos aplicado (é a mesma
  leitura da Home). Entra quem `composicao.entra_no_lpv` disser — a regra mora
  lá, num lugar só, e não aqui.
- O reembolso do Flex e as vendas: a BASE DE VENDAS 2026 (`base_vendas.py`),
  colunas REEMBOLSO FLEX e VENDAS.
- A FATURA DO CARTÃO inteira NÃO entra: as compras dela já entram uma a uma.
  Entra só o que as compras lançadas NÃO explicam — fatura paga e ainda não
  anexada (decisão do dono, 06/10: "C.O pelo valor pago sim").

O QUE ELE NÃO SABE, E DIZ
-------------------------
Saída sem finalidade não entra na conta e sai escrita ao lado do número:
somada calada, ela inventaria custo; jogada fora calada, esconderia custo.
"""

import streamlit as st

import composicao as _comp

def calcular(lancamentos_do_mes, somas_vendas):
    """O CUSTO OPERACIONAL e o CUSTO POR VENDA de UM mês. Função pura.

    NÃO é o LPV — esse é `lpv(...)`, logo abaixo. Ver o topo do arquivo.

    `lancamentos_do_mes`: as linhas de `lancamentos` daquele mês, como
    `lancamentos.carregar` as devolve (valor float, o resto texto).
    `somas_vendas`: o dicionário que `base_vendas.somar` devolve para o mês,
    ou None quando a BASE DE VENDAS não tem o mês.
    """
    por_finalidade, flex_pago, sem_finalidade = {}, 0.0, 0.0
    desconhecidas = {}
    for l in (lancamentos_do_mes or []):
        try:
            v = float(l.get("valor") or 0)
        except (TypeError, ValueError):
            continue
        if v >= 0:
            continue                      # só SAÍDAS, como na DIN FINANÇAS
        fin = str(l.get("finalidade") or "").strip()
        if not fin:
            sem_finalidade += -v
            continue
        if _comp._chave(fin) == "FLEX":
            flex_pago += -v
            continue
        if _comp.entra_no_lpv(fin):
            por_finalidade[fin] = por_finalidade.get(fin, 0.0) + (-v)
            if _comp.lado(fin) == "desconhecida":
                desconhecidas[fin] = round(desconhecidas.get(fin, 0.0) + (-v), 2)

    # O CARTÃO PAGO QUE AS FATURAS LANÇADAS NÃO EXPLICAM. Fatura paga e não
    # anexada não tem compra lançada, e o cartão sumia do C.O. em silêncio.
    # Anexada, as compras entram pela finalidade de cada uma e o resto zera.
    # A mesma conta da meta de gastos (`lancamentos.resumo_por_finalidade`).
    import lancamentos as _lan
    _resto = round(_lan.cartao_pago(lancamentos_do_mes)
                   - _lan.cartao_detalhado(lancamentos_do_mes), 2)
    if _resto > 0:
        por_finalidade[_lan.FATURA] = por_finalidade.get(_lan.FATURA, 0.0) + _resto

    sv = somas_vendas or {}
    # O reembolso entra pelo tamanho: a coluna pode vir com sinal de entrada
    # ou de saída conforme quem preencheu, e o que importa é quanto voltou.
    reembolso = abs(float(sv.get("reembolso_flex") or 0.0))
    vendas = float(sv.get("vendas") or 0.0)
    saidas = sum(por_finalidade.values())
    flex_liquido = flex_pago - reembolso
    co = saidas + flex_liquido

    motivo = ""
    if not lancamentos_do_mes:
        motivo = "nenhum extrato lançado neste mês"
    elif vendas <= 0:
        motivo = "a BASE DE VENDAS não tem vendas neste mês"
    elif co <= 0:
        # LPV ZERO OU NEGATIVO NÃO EXISTE: é mês com saídas faltando. Em
        # setembro/2026 o reembolso do Flex (planilha) passou o Flex pago
        # (extrato incompleto), o C.O ficou negativo e a Home mostrou LPV de
        # R$ -0,20 e UC de -126 — e a Viabilidade decidiria com isso.
        motivo = ("C.O zero ou negativo — faltam saídas do mês nos extratos "
                  "(o Flex pago, provavelmente)")
    return {
        "por_finalidade": {k: round(v, 2) for k, v in
                           sorted(por_finalidade.items(),
                                  key=lambda kv: -kv[1])},
        "saidas": round(saidas, 2),
        "flex_pago": round(flex_pago, 2),
        "reembolso_flex": round(reembolso, 2),
        "flex_liquido": round(flex_liquido, 2),
        "co": round(co, 2),
        "vendas": vendas,
        # CUSTO POR VENDA (BASE DE VENDAS!AO), e não LPV — ver o topo.
        "custo_por_venda": (round(co / vendas, 2) if not motivo else None),
        "sem_finalidade": round(sem_finalidade, 2),
        # Entraram por não estarem em lista nenhuma: a tela as nomeia, para
        # o dono dizer se alguma é mercadoria, custo fixo ou imposto.
        "desconhecidas": desconhecidas,
        "motivo": motivo,
    }


def lpv(custo_fixo, folha_gerencia, assinaturas, nao_operacional, vendas):
    """O LPV de UM mês. Função pura.

    LPV = (custo fixo + folha da gerência + assinaturas + não operacional)
          ÷ vendas do mês — DIN FINANÇAS!Y53 da planilha do dono.

    Parte que não foi lida chega como None e o LPV NÃO sai: um custo fixo
    pela metade dividido pelas vendas daria um LPV baixo com cara de certo.
    """
    partes = {"custo fixo": custo_fixo, "folha da gerência": folha_gerencia,
              "assinaturas": assinaturas, "não operacional": nao_operacional}
    faltam = [k for k, v in partes.items() if v is None]
    total = round(sum(float(v or 0.0) for v in partes.values()), 2)
    vendas = float(vendas or 0.0)
    motivo = ""
    if faltam:
        motivo = ("falta: " + ", ".join(faltam)
                  + " (grade não salva ou não lida — Custos fixos)")
    elif vendas <= 0:
        motivo = "a BASE DE VENDAS não tem vendas neste mês"
    elif total <= 0:
        motivo = "custo fixo do mês em zero — as grades não estão salvas"
    return {"partes": {k: round(float(v or 0.0), 2) for k, v in partes.items()},
            "custo_fixo_total": total, "vendas": vendas,
            "lpv": round(total / vendas, 2) if not motivo else None,
            "motivo": motivo}


def _partes_do_mes(ano, mes, cache):
    """As quatro partes do custo fixo de (ano, mes), do CADASTRO do Studio.

    GRADE VAZIA É None, NÃO ZERO. Em 05/10 a grade de Colaboradores e outras
    nunca tinham sido salvas (a tela mostra a sugestão até alguém clicar em
    Salvar). Uma grade vazia somando zero daria um LPV baixo com cara de
    certo; como None, `lpv` não sai e diz qual grade falta.
    `cache` guarda as leituras que não mudam de mês para mês.
    """
    import ajustes as _aj
    import previsto as _pv
    fora = {}
    try:
        import custo_fixo as _cf
        if "cf" not in cache:
            cache["cf"] = not _cf.carregar("custo_fixo").empty
        fora["custo_fixo"] = _pv._custo_fixo(ano, mes) if cache["cf"] else None
    except Exception:
        fora["custo_fixo"] = None
    try:
        import folha_salarial as _fs
        if "fs" not in cache:
            cache["fs"] = (_fs.carregar(), _aj.carregar())
        fora["folha_gerencia"] = (
            None if cache["fs"][0].empty else
            float(_fs.total_da_folha(cache["fs"][0], ano, mes,
                                     cache["fs"][1]) or 0.0))
    except Exception:
        fora["folha_gerencia"] = None
    try:
        import assinaturas as _as
        import custo_real as _cr
        if "as" not in cache:
            cache["as"] = (_as.carregar(), _cr.carregar())
        _linhas, _mapa_real = cache["as"]
        # O mês, com o real do extrato onde veio diferente (`custo_real`).
        fora["assinaturas"] = (_cr.total_assinaturas(_linhas, ano, mes,
                                                     _mapa_real)
                               if _linhas else None)
    except Exception:
        fora["assinaturas"] = None
    try:
        import nao_operacional as _no
        if "no" not in cache:
            cache["no"] = not _no.carregar().empty
        fora["nao_operacional"] = (_pv._nao_operacional(ano, mes)
                                   if cache["no"] else None)
    except Exception:
        fora["nao_operacional"] = None
    return fora


@st.cache_data(ttl=120, show_spinner=False)
def lpv_projetado(ano, mes):
    """O LPV do MÊS CORRENTE, pela projeção de vendas. None sem projeção.

    Dono, 07/10: "só temos o total de vendas quando o mês acaba, nesse caso,
    preciso ter um campo «Projeção de vendas mensal»". As partes são as do
    mês (as mesmas de `lpv_do_ano`); só as vendas vêm da projeção, digitada
    em Financeiro › Meta de gastos.
    """
    import meta_gastos as _mg
    vendas = _mg.projecao_vendas(ano, mes)
    if vendas <= 0:
        return None
    p = _partes_do_mes(int(ano), int(mes), {})
    r = lpv(p["custo_fixo"], p["folha_gerencia"], p["assinaturas"],
            p["nao_operacional"], vendas)
    return dict(r, origem_vendas="projeção")


@st.cache_data(ttl=120, show_spinner=False)
def lpv_do_ano(ano):
    """({mes: lpv(...)}, erro). O LPV de verdade, mês a mês.

    Cache de 120s: a Home e a Viabilidade leem o LPV a cada passada, e as
    quatro grades e a BASE DE VENDAS já têm cache próprio — aqui se guarda a
    conta pronta.
    """
    import base_vendas as _bv
    somas, erro = _bv.somas_por_mes()
    cache, fora = {}, {}
    for m in range(1, 13):
        vendas = ((somas or {}).get((int(ano), m)) or {}).get("vendas") or 0.0
        if not vendas:
            fora[m] = lpv(0.0, 0.0, 0.0, 0.0, 0.0)
            continue
        p = _partes_do_mes(int(ano), m, cache)
        fora[m] = lpv(p["custo_fixo"], p["folha_gerencia"], p["assinaturas"],
                      p["nao_operacional"], vendas)
    return fora, erro


@st.cache_data(ttl=120, show_spinner=False)
def custo_operacional_do_ano(ano):
    """({mes: calcular(...)}, erro). Uma leitura de cada fonte para o ano todo.

    Cache de 120s, o mesmo de `lancamentos.carregar`: a tela de LPV redesenha
    a cada tecla digitada nos campos do mês, e reaplicar o cadastro de
    favorecidos ao ano inteiro a cada tecla seria trabalho jogado fora.
    """
    import lancamentos as _lan
    import base_vendas as _bv
    prefixo = f"{int(ano):04d}-"
    # `mes_de`, e não a data: a compra do cartão pesa no mês em que a fatura
    # é paga — o mesmo mês que a meta de gastos usa.
    do_ano_todo = _lan.aplicar_cadastro(
        [l for l in _lan.carregar() if _lan.mes_de(l).startswith(prefixo)])
    somas, erro = _bv.somas_por_mes()
    fora = {}
    for m in range(1, 13):
        alvo = f"{int(ano):04d}-{m:02d}"
        do_mes = [l for l in do_ano_todo if _lan.mes_de(l) == alvo]
        fora[m] = calcular(do_mes, (somas or {}).get((int(ano), m)))
    return fora, erro


# ── C.O. POR VENDA PROPORCIONAL AO PREÇO (dono, 07/10) ──────────────────────
#
# "C.O. por venda proporcional ao ticket". A planilha já faz assim: a coluna
# CUSTO OP. da BASE DE VENDAS rateia o C.O do mês pela participação de cada
# venda no faturamento — o que é o mesmo que uma taxa sobre o preço. A
# Viabilidade usava R$ 8,13 fixos por venda: o mesmo custo para um produto
# de R$ 20 e um de R$ 400.
#
# A taxa é a dos últimos meses FECHADOS em que o C.O pôde ser calculado:
# soma do C.O ÷ soma do faturamento, e não a média das taxas — mês de
# faturamento pequeno não pesa igual a mês grande. Mês com `motivo` (extrato
# faltando, C.O negativo) fica de fora, e a tela diz quais meses entraram.
MESES_DA_TAXA = 3


def taxa_do_co(calculos, somas, chaves):
    """(taxa, meses usados). Função pura.

    `calculos`: {(ano, mes): calcular(...)}; `somas`: {(ano, mes):
    base_vendas.somar(...)}; `chaves`: os meses candidatos, do mais recente ao
    mais antigo. Usa os primeiros `MESES_DA_TAXA` que têm C.O e faturamento.
    Sem nenhum, (None, []).
    """
    usados, co, fat = [], 0.0, 0.0
    for k in chaves:
        c = calculos.get(k) or {}
        f = float((somas.get(k) or {}).get("faturamento") or 0.0)
        if c.get("motivo") or float(c.get("co") or 0.0) <= 0 or f <= 0:
            continue
        usados.append(k)
        co += float(c["co"])
        fat += f
        if len(usados) == MESES_DA_TAXA:
            break
    if not usados:
        return None, []
    return co / fat, usados


def meses_antes(hoje, quantos=12):
    """[(ano, mes)] dos meses fechados antes de `hoje`, do mais recente."""
    a, m = hoje.year, hoje.month
    fora = []
    for _ in range(int(quantos)):
        m -= 1
        if m == 0:
            a, m = a - 1, 12
        fora.append((a, m))
    return fora


def taxa_co_recente(hoje):
    """(taxa ou None, meses usados, erro) — a taxa que a Viabilidade usa."""
    import base_vendas as _bv
    chaves = meses_antes(hoje)
    calculos, erro = {}, ""
    for ano in sorted({a for a, _m in chaves}):
        do_ano, e = custo_operacional_do_ano(ano)
        erro = erro or e
        for m, c in (do_ano or {}).items():
            calculos[(ano, m)] = c
    somas, e2 = _bv.somas_por_mes()
    taxa, usados = taxa_do_co(calculos, somas or {}, chaves)
    return taxa, usados, (erro or e2)


def co_do_mes_corrente(taxa, fat_ate_hoje, dia, dias_mes, co_real):
    """O C.O. do mês que ainda está correndo: o real + o previsto do que falta.

    Dono, 20/10: "conforme o mês for acontecendo e os gastos reais forem
    ocorrendo, ele vai reajustando". No dia 1º é só previsão; a cada extrato
    lançado o real cresce e a previsão encolhe na proporção dos dias que
    faltam. Nunca fica abaixo do real. Função pura.

    `taxa`: C.O ÷ faturamento dos últimos meses fechados (`taxa_co_recente`).
    `fat_ate_hoje`: faturamento do mês até hoje (Bling). Projetado pelo ritmo.
    """
    dia = max(1, min(int(dia), int(dias_mes)))
    real = max(0.0, float(co_real or 0.0))
    fat_mes = float(fat_ate_hoje or 0.0) / dia * dias_mes
    previsto = float(taxa or 0.0) * fat_mes
    falta = previsto * (dias_mes - dia) / dias_mes
    valor = max(real, real + falta)
    return {"fat_estimado": round(fat_mes, 2), "previsto_mes": round(previsto, 2),
            "real": round(real, 2), "previsto_restante": round(falta, 2),
            "valor": round(valor, 2),
            "status": "previsto" if real <= 0 else "parcial",
            "sem_taxa": not taxa}


def co_previsto_agora(hoje):
    """(co_do_mes_corrente(...), erro) com os dados de agora: taxa recente,
    faturamento do Bling até hoje e o C.O real já lançado nos extratos."""
    import calendar
    try:
        taxa, _usados, erro = taxa_co_recente(hoje)
        import bling_api as _bl
        total, _avisos = _bl.faturamento_do_mes_total(hoje.year, hoje.month)
        fat = float((total or {}).get("liquido") or 0.0)
        do_ano, e = custo_operacional_do_ano(hoje.year)
        real = float(((do_ano or {}).get(hoje.month) or {}).get("co") or 0.0)
        dias = calendar.monthrange(hoje.year, hoje.month)[1]
        return co_do_mes_corrente(taxa, fat, hoje.day, dias, real), (erro or e)
    except Exception as ex:
        return None, f"Não consegui prever o C.O do mês: {type(ex).__name__}: {str(ex)[:160]}"


def co_por_venda(preco, taxa):
    """O C.O de UMA venda: a taxa sobre o preço dela."""
    return float(preco or 0.0) * float(taxa or 0.0)


def mes_fechado(ano, mes, hoje):
    """O mês já terminou? Mês corrente tem LPV parcial e não se grava."""
    return (int(ano), int(mes)) < (hoje.year, hoje.month)


# ── O MÊS EM ANDAMENTO, PELAS DATAS DE PAGAMENTO (dono, 12/11) ───────────────
# "Ainda tenho 18 dias de faturamento": no mês corrente o lucro líquido não
# pode descontar o custo do mês inteiro contra as vendas de 12 dias. Conta o
# compromisso cujo dia de débito JÁ CHEGOU. Assinatura (cobrada no fim do mês)
# entra pela média dos 3 meses anteriores, dia a dia. Item sem dia de débito
# entra proporcional aos dias passados, e a tela diz quais são.

def compromissos_pelas_datas(itens, corte, dias_no_mes, assinatura_media):
    """O que já venceu até o dia `corte`. Pura.

    `itens`: [(parte, nome, valor do mês, dia de débito)]. Dia 0 = sem dia.
    Devolve {"partes": {parte: R$}, "total", "sem_dia": [nomes], "corte"}.
    """
    corte, dias = int(corte), max(int(dias_no_mes), 1)
    frac = min(max(corte, 0), dias) / dias
    partes = {"custo fixo": 0.0, "folha da gerência": 0.0, "não operacional": 0.0,
              "assinaturas": round(float(assinatura_media or 0.0) * frac, 2)}
    sem_dia = []
    for parte, nome, valor, dia in itens:
        v, d = float(valor or 0.0), int(dia or 0)
        if d <= 0:
            partes[parte] += v * frac
            sem_dia.append(nome)
        elif d <= corte:
            partes[parte] += v
    partes = {k: round(v, 2) for k, v in partes.items()}
    return {"partes": partes, "total": round(sum(partes.values()), 2),
            "sem_dia": sem_dia, "corte": corte}


def _itens_com_dia(ano, mes):
    """[(parte, nome, valor do mês, dia)] do cadastro — os mesmos valores
    de `_partes_do_mes` (ajustes e o real do extrato), item a item."""
    import ajustes as _aj
    import custo_fixo as _cf
    import custo_real as _cr
    import folha_salarial as _fs
    import nao_operacional as _no
    ajustes = _aj.carregar()
    por_item = _aj.por_item(ajustes)
    real = _cr.carregar()
    itens = []
    for _, r in _cf.carregar("custo_fixo").iterrows():
        nome = str(r.get("item", "") or "").strip()
        if not nome:
            continue
        cad = _aj.valor_no_mes(r.get("valor_mensal"), r.get("vigente_desde"),
                               por_item.get(("custo_fixo", nome)), ano, mes)
        itens.append(("custo fixo", nome, _cr.valor_do_mes("custo_fixo", nome, ano, mes, cad, real),
                      _cf._num(r.get("dia_debito"), 0)))
    for _, r in _fs.carregar().iterrows():
        nome = str(r.get("pessoa", "") or "").strip()
        if nome:
            itens.append(("folha da gerência", nome,
                          _fs.custo_no_mes(r, ano, mes, por_item.get((_fs.ABA_NOME, nome))),
                          _fs._num(r.get("dia_debito"), 0)))
    for _, r in _no.carregar().iterrows():
        if _no.esta_ativo(r, ano, mes):
            itens.append(("não operacional", str(r.get("programa", "") or "").strip(),
                          _no._num(r.get("parcela")), _no._num(r.get("dia_debito"), 0)))
    return itens


def _assinatura_media(ano, mes):
    """A média das assinaturas nos 3 meses ANTERIORES (com o real do extrato)."""
    import assinaturas as _as
    import custo_real as _cr
    linhas, real = _as.carregar(), _cr.carregar()
    tot = []
    for k in range(1, 4):
        a, m = (ano, mes - k) if mes - k >= 1 else (ano - 1, mes - k + 12)
        tot.append(_cr.total_assinaturas(linhas, a, m, real))
    return round(sum(tot) / 3.0, 2)


@st.cache_data(ttl=120, show_spinner=False)
def compromissos_ate(ano, mes, corte):
    """(resultado de `compromissos_pelas_datas`, erro). Cache de 120 s, como
    `lpv_do_ano`: a tela redesenha a cada clique."""
    import calendar
    try:
        dias = calendar.monthrange(int(ano), int(mes))[1]
        return compromissos_pelas_datas(_itens_com_dia(int(ano), int(mes)), int(corte), dias,
                                        _assinatura_media(int(ano), int(mes))), ""
    except Exception as e:
        return None, f"{type(e).__name__}: {str(e)[:120]}"


if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    import base_vendas as _bv
    from datetime import datetime as _dt, date as _date

    # A ENTRADA VEM DO SISTEMA. As vendas saem de `base_vendas.somar` com os
    # nomes de coluna da BASE DE VENDAS; as saídas, no formato que
    # `lancamentos.carregar` devolve (valor float, data "AAAA-MM-DD").
    COLS = ["MÊS", "MÊS/ANO", "Data", "FAT TOTAL", "VENDAS", "REEMBOLSO FLEX"]
    BASE = [{"Data": _dt(2026, 1, 5), "MÊS/ANO": "jan2026", "FAT TOTAL": 100,
             "VENDAS": 400, "REEMBOLSO FLEX": 1442.77},
            {"Data": _dt(2026, 1, 20), "MÊS/ANO": "jan2026", "FAT TOTAL": 100,
             "VENDAS": 379, "REEMBOLSO FLEX": 2000.00},
            {"Data": _dt(2026, 2, 1), "MÊS/ANO": "fev2026", "FAT TOTAL": 100,
             "VENDAS": 999, "REEMBOLSO FLEX": 9999}]
    _sv_jan = _bv.somar(BASE, COLS, 2026, 1)
    ok("base_vendas soma o reembolso do Flex do mês",
       round(_sv_jan["reembolso_flex"], 2) == 3442.77)

    def L(valor, fin, data="2026-01-10"):
        return {"id": f"{fin}{valor}", "data": data, "valor": float(valor),
                "finalidade": fin, "favorecido": "TESTE LPV", "fixada": "",
                "descricao": "", "observacao": ""}

    # JANEIRO DO DONO: PIX 3.610,87 + cartão 7.614,05 + Flex pago 6.705,14
    # menos reembolso 3.442,77 = C.O 14.487,29 (o print da DIN FINANÇAS).
    # O cartão de 7.614,05 são as compras da fatura ANEXADA (conta do cartão):
    # elas explicam o pagamento inteiro, e a FATURA DO CARTÃO não soma.
    _ads_cartao = {**L(-7614.05, "ADS"), "conta": "cartão · jan.pdf"}
    JAN = [L(-3610.87, "OUTROS"), _ads_cartao, L(-6705.14, "FLEX"),
           L(-50000.00, "MERCADORIA"), L(-900.00, "COMPRA DE MERCADORIA"),
           L(-2500.00, "CUSTO FIXO"), L(-300.00, "SERVIÇO"),
           L(-1200.00, "IMPOSTO"), L(-90000.00, "TRANSFERENCIA ENTRE CONTAS"),
           L(-7614.05, "FATURA DO CARTÃO"), L(-4000.00, "FOLHA"),
           L(5000.00, "MERCADO LIVRE"), L(-12.34, ""),
           # Estorno de ADS: ENTRADA com finalidade que entra no LPV. A
           # DIN FINANÇAS soma só SAÍDAS — ele não abate o custo.
           L(500.00, "ADS")]
    r = calcular(JAN, _sv_jan)
    ok("o C.O de janeiro bate com a planilha do dono (14.487,29)",
       r["co"] == 14487.29)
    ok("flex líquido = pago − reembolso", r["flex_liquido"] == 3262.37)
    ok("as vendas vêm da BASE DE VENDAS", r["vendas"] == 779)
    ok("custo por venda = C.O ÷ vendas", r["custo_por_venda"] == round(14487.29 / 779, 2))
    ok("mercadoria (as duas grafias), custo fixo, assinatura, imposto, "
       "folha, transferência e fatura inteira ficam fora",
       set(r["por_finalidade"]) == {"OUTROS", "ADS"})
    _sem_fat = calcular([x for x in JAN if x is not _ads_cartao], _sv_jan)
    ok("fatura paga e não anexada entra no C.O pelo valor pago",
       _sem_fat["co"] == 14487.29
       and _sem_fat["por_finalidade"].get("FATURA DO CARTÃO") == 7614.05)
    ok("entrada (mesmo com finalidade do LPV) não reduz o custo",
       r["saidas"] == 11224.92)
    ok("saída sem finalidade não entra, e sai escrita",
       r["sem_finalidade"] == 12.34)

    r2 = calcular([L(-99.0, "PÁGINA DO ML"), L(-10.0, "BOLETO"),
                   L(-2.5, "TARIFA BANCÁRIA")], {"vendas": 10})
    # 19/10, o dono: "boleto bancário, quase sempre será compra de
    # mercadoria" — e mercadoria não entra no C.O.
    ok("página do ML e tarifa bancária entram; o boleto (mercadoria) não",
       r2["co"] == 101.5)
    r3 = calcular([L(-100.0, "FLEX")], {"vendas": 10,
                                        "reembolso_flex": -300.0})
    ok("reembolso maior que o pago deixa o Flex negativo, como em março",
       r3["flex_liquido"] == -200.0 and r3["co"] == -200.0)
    _r_nova = calcular([L(-50.0, "MOTOBOY")], {"vendas": 10})
    ok("finalidade nova entra no C.O e sai nomeada",
       _r_nova["co"] == 50.0 and _r_nova["desconhecidas"] == {"MOTOBOY": 50.0})
    ok("mês sem venda não inventa LPV",
       calcular([L(-1.0, "ADS")], {"vendas": 0})["custo_por_venda"] is None)
    ok("mês sem extrato não inventa LPV",
       calcular([], _sv_jan)["custo_por_venda"] is None)
    ok("C.O negativo (extrato incompleto) não vira LPV negativo",
       calcular([L(-100.0, "FLEX")], {"vendas": 10, "reembolso_flex": 900.0})
       ["custo_por_venda"] is None)
    ok("e diz por quê", "negativo" in calcular(
        [L(-100.0, "FLEX")], {"vendas": 10, "reembolso_flex": 900.0})["motivo"])
    ok("mês fora da BASE DE VENDAS não inventa LPV",
       calcular([L(-1.0, "ADS")], None)["custo_por_venda"] is None)

    # A CADEIA INTEIRA: `custo_operacional_do_ano` lê `lancamentos.carregar`, aplica o cadastro
    # de favorecidos de verdade e lê `base_vendas.somas_por_mes`. Só as duas
    # leituras de planilha são trocadas.
    import lancamentos as _lan
    import favorecidos as _fv
    _g = (_lan.carregar, _bv.somas_por_mes, _fv._aba)

    def _sem_planilha():
        raise RuntimeError("sem planilha no auto-teste")

    # A parcela de cartão comprada em 2025 e paga na fatura de fevereiro/2026
    # pesa em fevereiro: o mês do caixa, o mesmo da meta de gastos.
    _parc = {**L(-3.0, "ADS", "2025-11-17"), "tipo": "fatura 2026-02"}
    _lan.carregar = lambda: JAN + [L(-1.0, "ADS", "2025-12-31"),
                                   L(-7.0, "ADS", "2026-02-03"), _parc]
    _bv.somas_por_mes = lambda: ({(2026, 1): _sv_jan,
                                  (2026, 2): _bv.somar(BASE, COLS, 2026, 2)},
                                 "")
    _fv._aba = _sem_planilha
    try:
        _fv.carregar.clear()
        custo_operacional_do_ano.clear()
        _ano, _erro = custo_operacional_do_ano(2026)
        ok("pela cadeia, janeiro dá o mesmo C.O", _ano[1]["co"] == 14487.29)
        ok("e o ano anterior não vaza para janeiro",
           _ano[1]["por_finalidade"].get("ADS") == 7614.05)
        ok("fevereiro sai separado, com a parcela do cartão paga nele",
           _ano[2]["saidas"] == 10.0)
        ok("mês sem nada diz por quê", _ano[5]["custo_por_venda"] is None
           and "extrato" in _ano[5]["motivo"])
    finally:
        _lan.carregar, _bv.somas_por_mes, _fv._aba = _g
        _fv.carregar.clear()
        custo_operacional_do_ano.clear()

    # ── O LPV DE VERDADE: (custo fixo + não operacional) ÷ vendas ────────
    # Os números da planilha do dono: CUSTOS FIXOS!D17 = 22.842 (com Léo,
    # Renan e Monique) + D25 = 15.512,93; setembro com LPV 20,41
    # (DIN FINANÇAS!Y61) dá 1.879 vendas.
    _l = lpv(22842.0 - 15900.0, 15900.0, 0.0, 15512.93, 1879)
    ok("LPV = (custo fixo + gerência + assinaturas + não operacional) ÷ vendas",
       _l["lpv"] == round((22842.0 + 15512.93) / 1879, 2))
    ok("e bate com a planilha do dono (setembro, 20,41)",
       abs(_l["lpv"] - 20.41) < 0.01)
    ok("parte não lida não vira zero: o LPV não sai",
       lpv(None, 1.0, 1.0, 1.0, 100)["lpv"] is None
       and "custo fixo" in lpv(None, 1.0, 1.0, 1.0, 100)["motivo"]
       and "não salva" in lpv(None, 1.0, 1.0, 1.0, 100)["motivo"])
    ok("mês sem venda não tem LPV", lpv(1.0, 1.0, 1.0, 1.0, 0)["lpv"] is None)
    ok("grades em zero não dão LPV zero",
       lpv(0.0, 0.0, 0.0, 0.0, 100)["lpv"] is None)
    ok("o custo operacional NÃO entra no LPV",
       "custo_por_venda" not in lpv(1.0, 1.0, 1.0, 1.0, 10))

    # A CADEIA DO LPV: as grades de verdade (`folha_salarial.total_da_folha`
    # sobre as SUGESTÕES do código, `assinaturas.total_mensal`), só a leitura
    # de planilha trocada. Os colaboradores CLT não entram em lugar nenhum.
    import pandas as _pd_t
    import previsto as _pv_t
    import folha_salarial as _fs_t
    import assinaturas as _as_t
    import ajustes as _aj_t
    import custo_fixo as _cf_t
    import nao_operacional as _no_t
    import custo_real as _cr_t
    _g2 = (_pv_t._custo_fixo, _pv_t._nao_operacional, _fs_t.carregar,
           _as_t.carregar, _aj_t.carregar, _bv.somas_por_mes,
           _cf_t.carregar, _no_t.carregar, _cr_t.carregar)
    _gest = _pd_t.DataFrame([{**{v: 0.0 for v in _fs_t.VERBAS},
                              **_fs_t.VERBAS_GESTOR, "vigente_desde": "",
                              **p} for p in _fs_t.SUGESTOES])
    try:
        _pv_t._custo_fixo = lambda a, m: 6942.0
        _pv_t._nao_operacional = lambda a, m: 15512.93
        _fs_t.carregar = lambda: _gest
        _as_t.carregar = lambda: _as_t.sugestoes_como_linhas()
        _aj_t.carregar = lambda: _pd_t.DataFrame(columns=_aj_t.COLUNAS)
        _bv.somas_por_mes = lambda: ({(2026, 9): {"vendas": 1879.0}}, "")
        _cf_t.carregar = lambda aba: _pd_t.DataFrame([{"item": "Luz"}],
                                                     columns=_cf_t.COLUNAS)
        _no_t.carregar = lambda: _pd_t.DataFrame([{"programa": "PRONAMP 1"}],
                                                 columns=_no_t.COLUNAS)
        # As assinaturas saem de DUAS fontes (`_partes_do_mes`, linha 203): o
        # cadastro (`assinaturas.carregar`) e o real do extrato
        # (`custo_real.carregar`). Faltava o duplo do segundo, e ele ia à
        # PLANILHA DE VERDADE: `custo_real.carregar` engole a falha e devolve
        # `{}` (custo_real.py:240-242), então SEM as chaves o teste passava e
        # COM elas as divergências gravadas mudavam o número — o resultado
        # dependia do ambiente, não do código. `{}` é a forma fiel de
        # "nenhuma divergência gravada": o mesmo tipo que a aba devolve.
        _cr_t.carregar = lambda: {}
        lpv_do_ano.clear()
        _a9 = lpv_do_ano(2026)[0][9]
        _ger = _fs_t.total_da_folha(_gest, 2026, 9, _aj_t.carregar())
        ok("pela cadeia: a folha da gerência é Léo + Renan + Monique",
           _a9["partes"]["folha da gerência"] == round(_ger, 2)
           and _ger == 7700.0 + 8100.0 + 2400.0)
        ok("e o LPV de setembro soma as quatro partes ÷ vendas",
           _a9["lpv"] == round((6942.0 + _ger
                                + _as_t.total_mensal(_as_t.sugestoes_como_linhas())
                                + 15512.93) / 1879, 2))
        ok("as partes do mês saem das quatro grades",
           set(_partes_do_mes(2026, 9, {})) == {"custo_fixo", "folha_gerencia",
                                                 "assinaturas", "nao_operacional"})
        ok("mês sem vendas na BASE DE VENDAS diz por quê",
           lpv_do_ano(2026)[0][10]["lpv"] is None)
        # E O REAL DO EXTRATO CHEGA AO LPV — senão o duplo acima estaria
        # cegando o teste em vez de corrigi-lo (Forma 2). A divergência vem
        # na forma que `custo_real.carregar` devolve, {(grade, item,
        # 'AAAA-MM'): valor}, e o item é o do cadastro DE VERDADE: a primeira
        # medição deste defeito usou "Canva" e ficou verde à toa, porque na
        # planilha ele se chama "Canva PRO" (Forma 7).
        # E o item não é o primeiro da lista: é o PIOR nome REAL do cadastro
        # (passo 13) — "Anthropic (API)" tem parênteses e espaço. Aqui a busca
        # é por CHAVE de dicionário (`custo_real.valor_do_mes`) e não por
        # regex, mas quem tem de garantir isso é o teste, não a minha leitura.
        _linhas_as = _as_t.sugestoes_como_linhas()
        _pior_as = max(_linhas_as, key=lambda l: sum(
            (not c.isalnum()) and (not c.isspace())
            for c in str(l.get("item") or "")))
        _item_real = _pior_as["item"]
        _mensal_item = _as_t.custo_mensal(_pior_as)
        _cr_t.carregar = lambda: {("assinaturas", _item_real, "2026-09"): 500.0}
        lpv_do_ano.clear()
        ok("o real do extrato vence o cadastro da assinatura (" + _item_real + ")",
           lpv_do_ano(2026)[0][9]["partes"]["assinaturas"]
           == round(_as_t.total_mensal(_linhas_as) - _mensal_item + 500.0, 2))
        _cr_t.carregar = lambda: {}
        lpv_do_ano.clear()
        # Folha salarial NÃO SALVA: o LPV não sai como se a gerência fosse 0.
        _fs_t.carregar = lambda: _pd_t.DataFrame(columns=_fs_t.COLUNAS)
        lpv_do_ano.clear()
        _a9v = lpv_do_ano(2026)[0][9]
        ok("folha da gerência não salva: o LPV não sai, e diz qual grade",
           _a9v["lpv"] is None and "folha da gerência" in _a9v["motivo"])
    finally:
        (_pv_t._custo_fixo, _pv_t._nao_operacional, _fs_t.carregar,
         _as_t.carregar, _aj_t.carregar, _bv.somas_por_mes,
         _cf_t.carregar, _no_t.carregar, _cr_t.carregar) = _g2
        _cr_t.carregar.clear()
        lpv_do_ano.clear()

    ok("setembro está fechado em outubro",
       mes_fechado(2026, 9, _date(2026, 10, 2)))
    ok("o mês corrente não está fechado",
       not mes_fechado(2026, 10, _date(2026, 10, 2)))

    # ── O LPV DO MÊS CORRENTE, PELA PROJEÇÃO DE VENDAS (07/10) ──────────
    import meta_gastos as _mg_p
    _g_proj, _g_partes = _mg_p.projecao_vendas, globals()["_partes_do_mes"]
    globals()["_partes_do_mes"] = lambda a, m, c: {
        "custo_fixo": 22842.0 - 15900.0, "folha_gerencia": 15900.0,
        "assinaturas": 0.0, "nao_operacional": 15512.93}
    try:
        _mg_p.projecao_vendas = lambda a, m, cadastro=None: 1879.0
        lpv_projetado.clear()
        _lp = lpv_projetado(2026, 10)
        ok("com projeção, o LPV do mês corrente sai pela projeção",
           _lp["lpv"] == round((22842.0 + 15512.93) / 1879, 2)
           and _lp["origem_vendas"] == "projeção" and _lp["vendas"] == 1879.0)
        _mg_p.projecao_vendas = lambda a, m, cadastro=None: 0.0
        lpv_projetado.clear()
        ok("sem projeção, não inventa LPV do mês", lpv_projetado(2026, 10) is None)
    finally:
        _mg_p.projecao_vendas = _g_proj
        globals()["_partes_do_mes"] = _g_partes
        lpv_projetado.clear()

    # ── C.O. PROPORCIONAL AO PREÇO (dono, 07/10) ───────────────────────
    # PELA CADEIA: o C.O de `calcular` sobre os lançamentos de janeiro, e o
    # faturamento de `base_vendas.somar` — as duas formas que a tela recebe.
    _fat_jan = _sv_jan["faturamento"]
    ok("o faturamento da BASE DE VENDAS chega à taxa", _fat_jan > 0)
    _tx, _us = taxa_do_co({(2026, 1): r}, {(2026, 1): _sv_jan}, [(2026, 1)])
    ok("taxa = C.O do mês ÷ faturamento do mês",
       _us == [(2026, 1)] and abs(_tx - r["co"] / _fat_jan) < 1e-9)
    ok("o C.O da venda cresce com o preço",
       abs(co_por_venda(400.0, 0.07) - 28.0) < 1e-9
       and abs(co_por_venda(20.0, 0.07) - 1.4) < 1e-9
       and co_por_venda(None, 0.07) == 0.0)
    # Mês sem extrato (motivo) não entra, e não para a busca: o anterior
    # entra no lugar dele.
    _vazio = calcular([], _sv_jan)
    _tx2, _us2 = taxa_do_co(
        {(2026, 2): _vazio, (2026, 1): r},
        {(2026, 2): _sv_jan, (2026, 1): _sv_jan}, [(2026, 2), (2026, 1)])
    ok("mês com C.O incalculável fica de fora, e o anterior entra",
       bool(_vazio["motivo"]) and _us2 == [(2026, 1)] and _tx2 == _tx)
    # Soma ÷ soma, e não média das taxas: 100 em 1.000 e 900 em 9.000 dão
    # 10% — a média das taxas também daria; 100 em 1.000 e 100 em 9.000 dão
    # 2%, e a média das taxas daria 5,6%.
    _c = lambda co: {"co": co, "motivo": ""}
    _f = lambda fat: {"faturamento": fat}
    _tx3, _ = taxa_do_co({(1, 1): _c(100), (1, 2): _c(100)},
                         {(1, 1): _f(1000), (1, 2): _f(9000)},
                         [(1, 1), (1, 2)])
    ok("a taxa pesa o mês pelo faturamento", abs(_tx3 - 0.02) < 1e-12)
    _tx4, _us4 = taxa_do_co({(1, m): _c(10) for m in range(1, 6)},
                            {(1, m): _f(100) for m in range(1, 6)},
                            [(1, m) for m in range(5, 0, -1)])
    ok(f"usa só os {MESES_DA_TAXA} meses mais recentes",
       _us4 == [(1, 5), (1, 4), (1, 3)][:MESES_DA_TAXA])
    ok("sem mês válido, não inventa taxa",
       taxa_do_co({}, {}, [(2026, 1)]) == (None, []))
    ok("os meses fechados atravessam o ano",
       meses_antes(_date(2026, 2, 10), 3) == [(2026, 1), (2025, 12),
                                              (2025, 11)])

    # C.O DO MÊS CORRENTE (20/10): previsto no dia 1º, real + previsto do
    # que falta no meio do mês, e nunca abaixo do real.
    _c1 = co_do_mes_corrente(0.065, 10000.0, 1, 31, 0.0)
    ok("dia 1º: só previsão, pelo ritmo do faturamento",
       _c1["status"] == "previsto" and abs(_c1["valor"] - 0.065 * 310000 * 30 / 31) < 0.02)
    _c2 = co_do_mes_corrente(0.065, 200000.0, 20, 31, 9000.0)
    ok("dia 20: real lançado + previsão só dos 11 dias que faltam",
       _c2["status"] == "parcial"
       and abs(_c2["valor"] - (9000 + 0.065 * 200000 / 20 * 31 * 11 / 31)) < 0.02)
    _c3 = co_do_mes_corrente(0.065, 200000.0, 31, 31, 15000.0)
    ok("último dia: só o real, nunca abaixo dele", _c3["valor"] == 15000.0)
    ok("sem taxa (sem meses fechados com C.O): avisa e fica no real",
       co_do_mes_corrente(None, 1000.0, 5, 30, 300.0)["sem_taxa"]
       and co_do_mes_corrente(None, 1000.0, 5, 30, 300.0)["valor"] == 300.0)

    # ── 12/11: o mês em andamento pelas DATAS de pagamento ─────────────────
    _it = [("custo fixo", "Aluguel", 5000.0, 5), ("custo fixo", "Luz", 450.0, 25),
           ("custo fixo", "Contador", 300.0, 0), ("folha da gerência", "Léo", 8000.0, 30),
           ("não operacional", "PRONAMPE", 2000.0, 12)]
    _c = compromissos_pelas_datas(_it, 12, 30, 900.0)
    ok("dia 12: entra o que venceu (aluguel 5, PRONAMPE 12), não a luz (25) nem a folha (30)",
       _c["partes"]["custo fixo"] == round(5000 + 300 * 12 / 30, 2)
       and _c["partes"]["folha da gerência"] == 0.0 and _c["partes"]["não operacional"] == 2000.0)
    ok("assinatura: média dos 3 meses, dia a dia (900 × 12/30)", _c["partes"]["assinaturas"] == 360.0)
    ok("item sem dia entra proporcional e é nomeado", _c["sem_dia"] == ["Contador"])
    ok("o total é a soma das partes", _c["total"] == round(sum(_c["partes"].values()), 2))
    _fim = compromissos_pelas_datas(_it, 30, 30, 900.0)
    ok("no último dia, é o mês inteiro (o mesmo número do LPV × vendas)",
       _fim["total"] == round(5000 + 450 + 300 + 8000 + 2000 + 900, 2))

    # A cadeia real: as grades na forma em que `carregar` devolve (DataFrame
    # com dia_debito numérico), e o mês passando pelos ajustes e pelo real.
    import pandas as _pd_t
    import custo_fixo as _cf_t, folha_salarial as _fs_t, nao_operacional as _no_t
    import ajustes as _aj_t, custo_real as _cr_t, assinaturas as _as_t
    _g = (_cf_t.carregar, _fs_t.carregar, _no_t.carregar, _aj_t.carregar, _cr_t.carregar,
          _as_t.carregar, _no_t.esta_ativo)
    try:
        _cf_t.carregar = lambda aba: _pd_t.DataFrame([
            {"item": "Aluguel", "valor_mensal": 5000.0, "vigente_desde": "", "dia_debito": 5},
            {"item": "Luz", "valor_mensal": 450.0, "vigente_desde": "", "dia_debito": 25}])
        _fs_t.carregar = lambda: _pd_t.DataFrame([{"pessoa": "Léo", "salario": 8000.0,
                                                   "vigente_desde": "", "dia_debito": 30}])
        _no_t.carregar = lambda: _pd_t.DataFrame([{"programa": "PRONAMPE", "parcela": 2000.0,
                                                   "dia_debito": 12}])
        _no_t.esta_ativo = lambda r, a, m: True
        _aj_t.carregar = lambda: _pd_t.DataFrame()
        _cr_t.carregar = lambda: {}
        _as_t.carregar = lambda: [{"item": "Canva", "valor_mensal": 90.0, "periodicidade": "mensal"}]
        _it2 = _itens_com_dia(2026, 11)
        _c2 = compromissos_pelas_datas(_it2, 12, 30, _assinatura_media(2026, 11))
        ok("cadeia real: aluguel e PRONAMPE já venceram no dia 12, luz não",
           _c2["partes"]["custo fixo"] == 5000.0 and _c2["partes"]["não operacional"] == 2000.0)
        ok("cadeia real: a assinatura do cadastro entra pela média, dia a dia",
           _c2["partes"]["assinaturas"] == round(90.0 * 12 / 30, 2))
        _ca, _ea = compromissos_ate(2026, 11, 12)
        ok("compromissos_ate: novembro tem 30 dias e devolve a mesma conta, sem erro",
           _ea == "" and _ca["total"] == _c2["total"] and _ca["corte"] == 12)
        _cf_t.carregar = lambda aba: (_ for _ in ()).throw(RuntimeError("planilha fora"))
        _cx, _ex = compromissos_ate(2026, 11, 13)
        ok("compromissos_ate: grade ilegível vira erro dito, não zero", _cx is None and "planilha fora" in _ex)
    finally:
        (_cf_t.carregar, _fs_t.carregar, _no_t.carregar, _aj_t.carregar, _cr_t.carregar,
         _as_t.carregar, _no_t.esta_ativo) = _g

    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
