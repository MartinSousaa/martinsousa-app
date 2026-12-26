"""dre.py — a DRE do período, em forma de funil (dono, 09/11).

O PEDIDO
--------
Uma aba de DRE "automática, auditável, didática", do faturamento ao lucro
líquido, em funil, com valor e margem, e a origem de cada número. Margens
sobre a RECEITA LÍQUIDA; receita líquida zero → "não se aplica".

REGIME DE COMPETÊNCIA: A VENDA, E NÃO O EXTRATO
-----------------------------------------------
As etapas 1 a 4 saem da BASE DE VENDAS, venda a venda, pelo mês da venda
(`base_vendas._mes_da_linha`, a mesma leitura das outras telas):

    receita bruta        FAT TOTAL
    devoluções           DEVOLUÇÃO
    tributos s/ venda    NF — o Simples (dono, 09/11: "sim")
    CMV                  CUSTO TOTAL
    comissões            COMISSÃO
    frete                FRETE + CUSTO FLEX (como `produtos_analise`)
    custo operacional    CUSTO OP. — o RATEIO do C.O. do mês por venda
                         (`lpv_mensal.py:17`): embalagem, logística, ADS,
                         cross docking e Flex líquido JÁ estão aqui dentro.

NADA CONTADO DUAS VEZES
-----------------------
- ADS, embalagem e "outras despesas" NÃO têm linha própria: estão no CUSTO
  OP. Uma linha de ADS somada embaixo pagaria o ADS duas vezes.
- O imposto pago no extrato (IMPOSTO/DAS) NÃO entra: é a NF da venda.
- IRPJ/CSLL: zero. No Simples eles estão dentro do DAS, que é a NF.
- A etapa 5 traz só o que o C.O. não tem — folha, custo fixo e assinaturas
  (`composicao.entra_no_lpv` os tira do C.O.), pelas MESMAS funções do
  previsto (`previsto._custo_fixo`, `_folha`, `custo_real.total_assinaturas`).
- O RESULTADO FINANCEIRO fica abaixo do EBIT (dono, 18/12): (+) rendimento
  de aplicação e (−) juros, multas e IOF, lidos no extrato pela descrição, e
  (−) as parcelas do PRONAMP. O que o extrato marcou como custo fixo, tarifa,
  folha ou não operacional NÃO entra aqui: já está numa linha acima.
- O PRONAMP ainda sai INTEIRO, juros e principal juntos. O principal não é
  despesa, mas o Studio não tem como separá-lo: guarda só a parcela, o saldo de
  hoje e uma taxa que não reproduz as parcelas (`nao_operacional.py:37`), e o
  extrato traz "PARCELA GIRO 15/48" numa linha só. Separar seria estimar. Falta
  a TABELA DE AMORTIZAÇÃO de cada contrato; até ela chegar, a tela diz que o
  lucro líquido está MENOR que o real pelo valor do principal.

A CONFERÊNCIA
-------------
A margem de contribuição é a conta das linhas acima dela, e a coluna
MARGEM C. da planilha é conferida contra ela: diferença maior que R$ 1 vira
linha à vista ("diferença para a MARGEM C."), e não ajuste escondido.
"""
import re
import unicodedata

import streamlit as st

MESES = ("JAN", "FEV", "MAR", "ABR", "MAI", "JUN",
         "JUL", "AGO", "SET", "OUT", "NOV", "DEZ")
TOLERANCIA_MC = 1.0


def _r2(v):
    """Dinheiro em centavos, meio centavo para cima (`folha_mes.reais` faz o
    mesmo com minutos): float somado acumula resto, e o funil tem de fechar."""
    from decimal import Decimal, ROUND_HALF_UP
    return float(Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def vendas(registros, colunas, ano, meses):
    """{campo: soma} das vendas do período, e quantas linhas sem custo. Pura.

    `registros`/`colunas`: a BASE DE VENDAS como `controle_ms.ler` devolve.
    `meses`: os meses (1–12) do período, no `ano`.
    """
    import base_vendas as _bv
    import produtos_analise as _pa
    m = _pa._mapa(colunas)
    col_data, col_ma = m.get("data"), m.get("mes_ano")
    tot = {k: 0.0 for k in ("fat", "dev", "nf", "ct", "com", "fr", "co", "mc")}
    plat, sem_custo, sem_mc, n = {}, 0, 0, 0
    for r in registros or []:
        a, mes = _bv._mes_da_linha(r, col_data, col_ma)
        if a != int(ano) or mes not in meses:
            continue
        g = lambda k: r.get(m[k]) if k in m else None
        fat = _bv._num(g("fat"))
        if not fat and not _bv._num(g("dev")):
            continue
        n += 1
        for k in ("fat", "dev", "nf", "ct", "com", "co", "mc"):
            tot[k] += _bv._num(g(k))
        tot["fr"] += _bv._num(g("fr")) + _bv._num(g("cflex"))
        sem_custo += fat > 0 and not _bv._num(g("ct"))
        sem_mc += g("mc") in (None, "")
        import home_gestao as _hg
        p = _hg.plataforma_do_canal(g("plataforma")) or "Outros"
        plat[p] = plat.get(p, 0.0) + fat
    return ({k: _r2(v) for k, v in tot.items()}, {k: _r2(v) for k, v in plat.items()},
            {"linhas": n, "sem_custo": sem_custo, "sem_mc": sem_mc})


def fixos(ano, meses, fontes=None):
    """{"folha", "custo_fixo", "assinaturas", "nao_operacional"} somados nos
    meses, e os erros. As funções são as do previsto — uma resposta só.
    `fontes` troca as funções (auto-teste)."""
    import previsto as _pv
    f = fontes or {
        "folha": _pv._folha, "custo_fixo": _pv._custo_fixo,
        "nao_operacional": _pv._nao_operacional, "assinaturas": _assinaturas}
    fora, erros = {k: 0.0 for k in f}, []
    for mes in meses:
        for k, fn in f.items():
            try:
                fora[k] += float(fn(int(ano), int(mes)) or 0.0)
            except Exception as e:
                erros.append(f"{k} {mes:02d}/{ano}: {type(e).__name__}")
    return {k: _r2(v) for k, v in fora.items()}, erros


# O RESULTADO FINANCEIRO QUE O EXTRATO TRAZ (18/12). Pela descrição, porque o
# Studio não tem finalidade de juros nem de rendimento: em novembro de 2026 o
# rendimento veio como "RENDIMENTOS REND PAGO APLIC AUT MAIS" (finalidade
# APLICACAO) e o IOF como "IOF" (finalidade OUTROS).
_RX_RENDIMENTO = re.compile(r"RENDIMENT")
_RX_JUROS = re.compile(r"\bJUROS\b|\bMULTA\b|\bENCARGO|\bIOF\b|\bMORA\b")
# JÁ CONTADOS NUMA LINHA DA DRE — pelo MAPA do Studio (`composicao.lado`), e
# não por uma lista daqui. Até 21/12 era uma lista própria, e ela esqueceu o
# OUTROS: o IOF da conta (marcado OUTROS) entrava no C.O. pela BASE E no
# resultado financeiro — R$ 19,80 duas vezes em nov/2026. Um mapa, uma
# resposta (Forma 5). Só entra aqui o que não tem linha: `fora` ou sem
# finalidade/desconhecida.
_SEM_LINHA_NA_DRE = ("fora", "desconhecida")


def _chave(txt):
    t = unicodedata.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.upper()).strip()


def _sem_linha(finalidade):
    """A saída com esta finalidade NÃO está em linha nenhuma da DRE?"""
    import composicao as _cp
    if not str(finalidade or "").strip():
        return True
    return _cp.lado(finalidade) in _SEM_LINHA_NA_DRE


def financeiro(lancamentos):
    """{"rendimento", "juros", "n_rendimento", "n_juros", "itens"} do extrato. Pura.

    Rendimento é ENTRADA com "RENDIMENT" na descrição; juros é SAÍDA com
    juros, multa, encargo, mora ou IOF — fora o que o extrato já marcou com uma
    finalidade que a DRE já conta em outra linha (`composicao.lado`)."""
    rend = juros = retirada = cheques = 0.0
    n_r = n_j = n_ch = 0
    itens = []
    for l in lancamentos or []:
        try:
            v = float(l.get("valor") or 0)
        except (TypeError, ValueError):
            continue
        d = _chave(l.get("descricao"))
        fin = _chave(l.get("finalidade"))
        # PELA FINALIDADE PRIMEIRO (dono, 21/12): o que a equipe marcou manda.
        if v < 0 and fin == "JUROS E IOF":
            juros += -v
            n_j += 1
            itens.append(("juros", l))
            continue
        if v < 0 and fin in ("RETIRADA DE SOCIOS",):
            retirada += -v
            itens.append(("retirada", l))
            continue
        if v < 0 and fin == "CHEQUES":
            cheques += -v
            n_ch += 1
        if v > 0 and _RX_RENDIMENTO.search(d):
            rend += v
            n_r += 1
            itens.append(("rendimento", l))
        elif v < 0 and _RX_JUROS.search(d) and _sem_linha(l.get("finalidade")):
            juros += -v
            n_j += 1
            itens.append(("juros", l))
    return {"rendimento": _r2(rend), "juros": _r2(juros), "n_rendimento": n_r,
            "n_juros": n_j, "itens": itens, "retirada": _r2(retirada),
            "cheques_sem_destino": _r2(cheques), "n_cheques": n_ch}


def aliquota_por_mes(registros, colunas):
    """{(ano, mês): NF ÷ FAT TOTAL} da BASE, numa passada só. Pura.

    A alíquota do Simples do mês — a torneira 1 cobra o imposto da venda
    devolvida por ela. Mês sem faturamento fica de fora (e não vira 0%)."""
    import base_vendas as _bv
    import produtos_analise as _pa
    m = _pa._mapa(colunas)
    col_data, col_ma = m.get("data"), m.get("mes_ano")
    fat, nf = {}, {}
    for r in registros or []:
        a, mes = _bv._mes_da_linha(r, col_data, col_ma)
        if not a or not mes:
            continue
        g = lambda k: r.get(m[k]) if k in m else None
        fat[(a, mes)] = fat.get((a, mes), 0.0) + _bv._num(g("fat"))
        nf[(a, mes)] = nf.get((a, mes), 0.0) + _bv._num(g("nf"))
    return {k: nf.get(k, 0.0) / v for k, v in fat.items() if v > 0}


def _devolucoes():
    """As devoluções do Controle MS. Levanta quando a planilha não respondeu:
    o `carregar` cai, calado, para as poucas linhas gravadas no Studio (18/12:
    3 linhas, contra o mês inteiro), e uma torneira somada sobre isso pareceria
    o mês todo (Regra 11)."""
    import devolucoes as _dv
    linhas, _so, avisos = _dv.carregar_tudo()
    if any("Não consegui ler" in str(a) for a in avisos or []):
        raise RuntimeError("a planilha DEVOLUÇÕES não respondeu")
    return linhas


def _movs_estoque():
    import estoque as _es
    return _es.carregar()[1]


def torneiras_do_periodo(regs, cols, ano, meses, lancs_ant, fin):
    """(atual, total do período anterior, erros). As fontes leem aqui."""
    import estoque as _es
    import torneiras as _tn
    erros = []
    try:
        devs = _devolucoes()
    except Exception as e:
        devs = None
        erros.append(f"Devoluções: {e}")
    try:
        movs = _movs_estoque()
    except Exception as e:
        movs, _ = None, erros.append(f"Estoque: {type(e).__name__}")
    aliq = aliquota_por_mes(regs, cols)
    per = {(int(ano), m) for m in meses}
    ant = set(_tn.periodo_anterior(int(ano), min(meses), max(meses)))
    bx = (lambda p: [_es.baixas_do_mes(movs, a, m) for a, m in sorted(p)]) if movs is not None else None
    # Fonte que não leu: as torneiras dela viram falta, e não a soma de nada.
    sem = {}
    if bx is None:
        sem[6] = "não li o Estoque"
    if devs is None:
        sem.update({n: "não li as Devoluções (Controle MS)" for n in (1, 2, 9)})

    def _faltas(lista):
        return [dict(t, valor=None, falta=sem[t["n"]]) if t["n"] in sem else t for t in lista]
    atual = _faltas(_tn.montar(devs or [], per, aliq, bx(per) if bx else None,
                               None if fin is None else fin["juros"]))
    if fin is not None:
        for t in atual:
            if t["n"] == 7:
                t["lancamentos"] = [l for k, l in fin.get("itens") or [] if k == "juros"]
    f_ant = financeiro(lancs_ant) if lancs_ant is not None else None
    anterior = _faltas(_tn.montar(devs or [], ant, aliq, bx(ant) if bx else None,
                                  None if f_ant is None else f_ant["juros"]))
    return atual, _tn.total(anterior), erros


def _lancamentos(ano, meses):
    """Os lançamentos dos Extratos nos meses, com o cadastro aplicado."""
    import lancamentos as _lc
    return [l for m in meses for l in _lc.do_mes(int(ano), int(m))]


def _assinaturas(ano, mes):
    import assinaturas as _as
    import custo_real as _cr
    return _cr.total_assinaturas(_as.carregar() or [], ano, mes, _cr.carregar())


def montar(v, fx, fin=None):
    """As seis etapas do funil e o que saiu entre elas. Pura.

    [{"n", "nome", "valor", "deducoes": [(rótulo, valor, fonte)]}] — cada
    etapa é a anterior menos as suas deduções, e o auto-teste confere que o
    funil fecha. Dedução NEGATIVA soma (o rendimento). As margens são
    calculadas na tela (`margem`). `fin` é o de `financeiro`; sem ele, zero.
    """
    fin = fin or {"rendimento": 0.0, "juros": 0.0}
    retirada = float(fin.get("retirada") or 0.0)
    rb = v["fat"]
    rl = _r2(rb - v["dev"] - v["nf"])
    lb = _r2(rl - v["ct"])
    mc = _r2(lb - v["com"] - v["fr"] - v["co"])
    desp = _r2(fx["folha"] + fx["custo_fixo"] + fx["assinaturas"])
    lo = _r2(mc - desp)
    ll = _r2(lo + fin["rendimento"] - fin["juros"] - fx["nao_operacional"])
    dif_mc = _r2(v["mc"] - mc)
    return [
        {"n": 1, "nome": "Receita bruta", "valor": rb, "deducoes": []},
        {"n": 2, "nome": "Receita líquida", "valor": rl, "deducoes": [
            ("Devoluções", v["dev"], "BASE DE VENDAS · DEVOLUÇÃO"),
            ("Tributos sobre a venda (Simples)", v["nf"], "BASE DE VENDAS · NF")]},
        {"n": 3, "nome": "Lucro bruto", "valor": lb, "deducoes": [
            ("CMV — custo das mercadorias vendidas", v["ct"], "BASE DE VENDAS · CUSTO TOTAL")]},
        {"n": 4, "nome": "Margem de contribuição", "valor": mc, "dif_mc": dif_mc, "deducoes": [
            ("Despesa operacional variável — comissões e tarifas dos marketplaces", v["com"],
             "BASE DE VENDAS · COMISSÃO"),
            ("Despesa operacional variável — frete pago pela empresa (inclui Flex)", v["fr"],
             "BASE DE VENDAS · FRETE + CUSTO FLEX"),
            ("Despesa operacional variável — embalagem, ADS, logística, cross docking, consumo",
             v["co"], "BASE DE VENDAS · CUSTO OP. (rateio do C.O. do mês)")]},
        {"n": 5, "nome": "Lucro operacional (EBIT)", "valor": lo, "deducoes": [
            ("Despesa operacional fixa — folha (gestores e CLT)", fx["folha"], "Studio · Folha"),
            ("Despesa operacional fixa — custo fixo (aluguel, contas, tarifas)", fx["custo_fixo"],
             "Studio · Custo fixo (cadastro + real do extrato)"),
            ("Despesa operacional fixa — assinaturas", fx["assinaturas"], "Studio · Assinaturas")]},
        {"n": 6, "nome": "Lucro líquido", "valor": ll, "deducoes": [
            ("Resultado financeiro — rendimento de aplicação", -fin["rendimento"],
             "Extratos · RENDIMENTOS"),
            ("Resultado financeiro — juros, multas e IOF", fin["juros"],
             "Extratos · JUROS / MULTA / IOF (fora do que já é custo fixo)"),
            ("Resultado financeiro — PRONAMP: parcela inteira, juros e principal juntos",
             fx["nao_operacional"], "Studio · Não operacional — falta a tabela de amortização"),
            ("IRPJ / CSLL — no Simples já estão na NF", 0.0, "não desconta de novo")]},
        # ABAIXO DO LUCRO (dono, 21/12): a retirada não é despesa da empresa;
        # é o lucro indo para o sócio. Sai depois do lucro líquido.
        {"n": 7, "nome": "Lucro que ficou na empresa", "valor": _r2(ll - retirada), "deducoes": [
            ("Retirada dos sócios", retirada, "Extratos · finalidade RETIRADA DE SÓCIOS")]},
    ]


# ── O resumo do topo (dono, 18/12) ──────────────────────────────────────────
#
# UM LUCRO, UMA CONTA: tudo aqui sai das etapas de `montar`. O cartão, as
# barras e o funil mostram o mesmo lucro líquido porque leem a mesma etapa —
# e o auto-teste confere que as barras somam a receita bruta inteira.

def cada_100(etapas):
    """[(rótulo, R$, % da bruta)] — para onde foi cada R$ 100 vendidos. Pura.

    As seis partes somam a receita bruta: a última é o lucro líquido da etapa
    6, e não uma conta à parte."""
    rb = etapas[0]["valor"]
    por = {x["n"]: {r: v for r, v, _f in x["deducoes"]} for x in etapas}

    def soma(n, *chaves):
        return _r2(sum(v for r, v in por[n].items() if any(c in r for c in chaves)))
    partes = [
        ("Impostos e devoluções", soma(2, "Devoluções", "Tributos")),
        ("CMV", soma(3, "CMV")),
        ("Plataformas, frete e ADS", soma(4, "variável")),
        ("Folha e custo fixo", soma(5, "fixa")),
        ("Financeiro", soma(6, "Resultado financeiro")),
        ("Lucro líquido", etapas[5]["valor"]),
    ]
    return [(r, v, (v / rb * 100) if rb else None) for r, v in partes]


def atencao(etapas, info=None, fin=None, erros=()):
    """Até 4 frases do que merece atenção, a mais grave primeiro. Pura."""
    rb = etapas[0]["valor"]
    fora = []
    pron = next((v for r, v, _f in etapas[5]["deducoes"] if "PRONAMP" in r), 0.0)
    if pron:
        fora.append(f"O lucro líquido está MENOR que o real: o PRONAMP sai inteiro ({_r(pron)}), "
                    "e o principal não é despesa. Falta a tabela de amortização para separar.")
    if info and info.get("sem_custo"):
        fora.append(f"{info['sem_custo']} venda(s) sem custo na planilha: o CMV está menor do que "
                    "será, e o lucro, maior.")
    if rb:
        maiores = sorted(((r, v) for r, v, _p in cada_100(etapas)[:5] if r != "CMV"),
                         key=lambda x: -x[1])
        if maiores and maiores[0][1] > 0:
            r, v = maiores[0]
            fora.append(f"Depois do CMV, o que mais pesa é «{r}»: {_pct(v / rb * 100)} de "
                        "cada venda.")
    if fin is None:
        fora.append("Não li os Extratos: o resultado financeiro está sem rendimento e sem juros.")
    elif fin.get("cheques_sem_destino"):
        fora.append(f"{fin.get('n_cheques', 0)} cheque(s) ({_r(fin['cheques_sem_destino'])}) sem dizer o "
                    "que pagaram: marque a finalidade de cada um nos Extratos para ele entrar na "
                    "linha certa.")
    elif erros:
        fora.append(f"Uma fonte não foi lida ({erros[0]}): o número abaixo está incompleto.")
    return fora[:4]


def resumo_html(etapas, info=None, fin=None, erros=(), torn=None, torn_ant=None):
    """Os cartões, o «De cada R$ 100 vendidos» e o que merece atenção. Pura."""
    import html as _h
    import visao_faturamento as _vf
    V, SEC, BOR, BOM, RUIM = _vf.VIDRO, _vf.SEC, _vf.BORDA, _vf.BOM, _vf.RUIM
    rb, rl, ll = etapas[0]["valor"], etapas[1]["valor"], etapas[5]["valor"]

    def cartao(titulo, valor, sub, cor="#E8EAED"):
        return (f'<div style="{V};padding:14px 16px;flex:1;min-width:200px">'
                f'<div style="font-size:12px;color:{SEC};font-weight:700">{titulo}</div>'
                f'<div style="font-size:26px;font-weight:800;color:{cor};margin-top:4px">{valor}</div>'
                f'<div style="font-size:12px;color:{SEC};margin-top:2px">{sub}</div></div>')
    cartoes = (cartao("Faturou", _r(rb), "Receita bruta do período")
               + cartao("Lucro líquido", _r(ll), f"{_pct(margem(ll, rl))} da receita líquida",
                        RUIM if ll < 0 else BOM))
    if torn is not None:
        import torneiras as _tn
        tt = _tn.total(torn)
        if tt is None:
            cartoes += cartao("🚰 Torneiras abertas", "falta fonte", "Nenhuma torneira medida")
        else:
            sub = (f"{_pct(tt / ll * 100)} do lucro" if ll > 0 else "Lucro zero ou negativo")
            if torn_ant is not None:
                d = tt - torn_ant
                sub += f" · {'+' if d >= 0 else '−'} {_r(abs(d))} vs período anterior"
            cartoes += cartao("🚰 Torneiras abertas", _r(tt), sub, RUIM if tt > 0 else BOM)
    barras = ""
    for rot, v, p in cada_100(etapas):
        lucro = rot == "Lucro líquido"
        cor = (RUIM if v < 0 else BOM) if lucro else "#2aa3ad"
        larg = min(max(abs(p or 0), 1), 100)
        barras += (f'<div style="display:grid;grid-template-columns:200px 1fr 90px;gap:10px;'
                   f'align-items:center;padding:3px 0"><span style="font-size:13px;color:#E8EAED;'
                   f'font-weight:{800 if lucro else 400}">{rot}</span><div><div style="width:{larg:.1f}%;'
                   f'height:16px;background:{cor};border-radius:4px"></div></div><span style="text-align:'
                   f'right;font-size:13px;font-weight:800;color:{cor if lucro else "#E8EAED"}">'
                   f'R$ {("%.2f" % ((p or 0))).replace(".", ",")}</span></div>')
    alertas = "".join(f'<div style="font-size:13px;color:#f0c060;padding:3px 0">⚠️ {_h.escape(t)}</div>'
                      for t in atencao(etapas, info, fin, erros))
    return (f'<div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:12px">{cartoes}</div>'
            f'<div style="{V};padding:14px 18px;margin-bottom:12px"><div style="font-size:12px;'
            f'font-weight:800;letter-spacing:.1em;color:{SEC};margin-bottom:6px">De cada R$ 100 vendidos'
            f'</div>{barras}</div>'
            + (f'<div style="{V};padding:12px 18px;margin-bottom:12px;border:1px solid {BOR}">'
               f'<div style="font-size:12px;font-weight:800;letter-spacing:.1em;color:{SEC};'
               f'margin-bottom:4px">O que merece atenção</div>{alertas}</div>' if alertas else ""))


def margem(valor, receita_liquida):
    """% sobre a receita líquida, ou None (não se aplica) com ela zero. Pura."""
    if not receita_liquida:
        return None
    return valor / receita_liquida * 100


@st.cache_data(ttl=600, show_spinner=False)
def trabalho_do_periodo(meses):
    """(torneira 3, torneira 4) dos meses [(ano, mes)] — DRE 2b, 25/12.

    PESADO: lê o board do Trello (`placar_core._buscar_board`, com cache
    próprio), processa cada mês e lê o ponto. Por isso só roda no clique da
    aba Torneiras, e guarda 10 min. Os mesmos passos da Análise de Metas —
    nenhuma conta nova de ociosidade, nem de valor da hora.
    """
    import analise_metas as _am
    import folha_mes as _fm
    import metas_config as _mc
    import placar_core as _pc
    import relogio_ponto as _rp
    import torneiras as _tn
    board = _pc._buscar_board()
    if not board or not board[0]:
        raise RuntimeError("não li o Trello")
    listas, cards, mm, ip, it, ii = board
    meses_d, ocio, vh = [], {}, {}
    for a, m in meses:
        ym = (int(a), int(m))
        d = _pc._processar(listas, cards, mm, ip, it, ii, filtro_mes=ym)
        meses_d.append((ym, d))
        _reg = [{"filtro_mes": ym, "tempo_membro_lista": d.get("tempo_membro_lista") or {},
                 "analise_membro_lista": d.get("analise_membro_lista") or {}}]
        o = _rp.get_ociosidade_mes(ym[0], ym[1], _am._min_em_cartoes(_reg, ym),
                                   d.get("intervalos_membro") or {})
        ocio[ym] = {u: float((r or {}).get("ociosidade_min") or 0) for u, r in o.items()}
        jor = float((_mc.carregar_config(*ym) or {}).get("jornada_diaria_min", 480) or 480)
        horas = _fm.horas_do_periodo(ym[0], ym[1], jor)
        vh[ym] = {u: _fm.valor_da_hora(sal, horas) for u, sal in _fm.salarios_do_mes(*ym).items()}
    return _tn.trabalho(meses_d, ocio, vh, lambda c: _pc.coluna_em(c, _tn.COLUNAS_RETRABALHO))


@st.cache_data(ttl=300, show_spinner=False)
def dados(ano, m_ini, m_fim):
    """Vendas e fixos do período. Cache de 5 min: a planilha é lida pelo
    `ler_planilha` (10 min) e os fixos por funções com cache próprio."""
    import controle_ms as _cms
    import visao_faturamento as _vf
    meses = list(range(int(m_ini), int(m_fim) + 1))
    df, erro = _cms.ler(_vf.ABA_BASE)
    if erro:
        raise RuntimeError(f"BASE DE VENDAS: {erro}")
    regs, cols = df.to_dict("records"), list(df.columns)
    v, plat, info = vendas(regs, cols, ano, meses)
    fx, erros = fixos(ano, meses)
    lancs = None
    try:
        lancs = _lancamentos(ano, meses)
        fin = financeiro(lancs)
    except Exception as e:
        fin = None
        erros = list(erros) + [f"Extratos (resultado financeiro): {type(e).__name__}"]
    import torneiras as _tn
    try:
        _ant = _tn.periodo_anterior(int(ano), min(meses), max(meses))
        lancs_ant = [l for a_, m_ in _ant for l in _lancamentos(a_, [m_])]
    except Exception:
        lancs_ant = None
    torn, torn_ant, erros_t = torneiras_do_periodo(regs, cols, ano, meses, lancs_ant, fin)
    fat_mes = {m: vendas(regs, cols, ano, [m])[0]["fat"] for m in meses}
    return {"vendas": v, "plataformas": plat, "info": info, "fixos": fx, "erros": erros,
            "fat_por_mes": fat_mes, "financeiro": fin,
            "torneiras": torn, "torneiras_anterior": torn_ant, "erros_torneiras": erros_t,
            "lancamentos": lancs}


# A BASE ATRASADA (dono, 09/11: "ainda não tinha colocado o restante das
# vendas de outubro" — e a DRE de outubro saiu com R$ 81.838). A planilha é
# preenchida de tempos em tempos; o Bling é agora. A DRE avisa quando a BASE
# tem menos do que o Bling — e quanto falta —, em vez de parecer completa.
MAX_MESES_BLING = 3
TOLERANCIA_BLING = 0.03


def faltas_na_base(fat_base, fat_bling):
    """[(mês, base, bling)] dos meses em que a BASE tem menos de 97% do que o
    Bling faturou. Mês sem leitura do Bling fica de fora. Pura."""
    fora = []
    for m, b in sorted((fat_base or {}).items()):
        bl = (fat_bling or {}).get(m)
        if bl and float(b or 0) < float(bl) * (1 - TOLERANCIA_BLING):
            fora.append((m, round(float(b or 0), 2), round(float(bl), 2)))
    return fora


def _bling(ano, meses):
    """{mês: faturamento líquido no Bling}. Leitura com cache do próprio Bling."""
    import bling_api as _bl
    fora = {}
    for m in meses:
        tot, _av = _bl.faturamento_do_mes_total(int(ano), int(m))
        if (tot or {}).get("pedidos"):
            fora[m] = float(tot.get("liquido") or 0)
    return fora


# ── Tela ─────────────────────────────────────────────────────────────────────

def _r(v):
    return ("− " if v < 0 else "") + "R$ " + f"{abs(v):,.0f}".replace(",", ".")


def _txt(t):
    """Texto da equipe dentro do HTML: escapado, e o "$" também — dois "$"
    na mesma linha viram fórmula no markdown do Streamlit."""
    import html as _h
    return _h.escape(str(t or "")).replace("$", "&#36;")


def linha_lancamento(l, conta=False):
    """Uma linha de extrato no detalhe: data · descrição · valor · o que é.
    Pura. Sem justificativa onde ela é exigida, diz "⚠️ falta justificar"
    (dono, 21/12) — e não esconde a linha."""
    import lancamentos as _lc
    j = " ".join(str(l.get("justificativa") or "").split())
    if j:
        oq = f' · <i style="color:#9fd3d8">{_txt(j[:120])}</i>'
    elif _lc.exige_justificativa(l):
        oq = ' · <span style="color:#f0c060">⚠️ falta justificar</span>'
    else:
        oq = ""
    onde = f'{_txt(l.get("conta", ""))} · ' if conta else ""
    return (f'<div style="padding-left:18px;font-size:12px;color:#c9ced4">'
            f'{_txt(l.get("data", ""))} · {onde}{_txt(str(l.get("descricao", ""))[:50])} · '
            f'{_r(abs(float(l.get("valor") or 0)))}{oq}</div>')


MAX_LINHAS_JUSTIFICATIVA = 150


def justificativas_html(lancs):
    """A DRE detalhada: o que é cada saída do período. Pura.

    Só as saídas que têm justificativa ou que a exigem (`lancamentos.
    exige_justificativa`) — transferência, folha, custo fixo e as outras
    isentas ficam de fora, como na regra. Maior primeiro."""
    import lancamentos as _lc
    ls = [l for l in (lancs or []) if float(l.get("valor") or 0) < 0
          and (str(l.get("justificativa") or "").strip() or _lc.exige_justificativa(l))]
    if not ls:
        return ""
    falta = _lc.falta_justificar(ls)
    ls = sorted(ls, key=lambda l: float(l.get("valor") or 0))
    det = "".join(linha_lancamento(l, conta=True) for l in ls[:MAX_LINHAS_JUSTIFICATIVA])
    mais = (f'<div style="padding-left:18px;font-size:11px;color:#9aa0a6">… e mais '
            f'{len(ls) - MAX_LINHAS_JUSTIFICATIVA}</div>' if len(ls) > MAX_LINHAS_JUSTIFICATIVA else "")
    aviso = (f' · <span style="color:#f0c060">⚠️ falta justificar: {len(falta)} saída(s), '
             f'{_r(sum(-float(l.get("valor") or 0) for l in falta))}</span>' if falta else "")
    return (f'<details style="border-top:1px solid rgba(255,255,255,.08);padding:8px 0;margin-top:12px">'
            f'<summary style="cursor:pointer;font-size:13px;font-weight:800;color:#9aa0a6">📝 O QUE É '
            f'CADA GASTO · {len(ls) - len(falta)} justificado(s){aviso}</summary>{det}{mais}</details>')


def _pct(p):
    return "não se aplica" if p is None else f"{p:.1f}%".replace(".", ",")


def html(etapas, titulo, plataformas=None, info=None, erros=(), lancs=None):
    """O funil e o que saiu entre as etapas. Uma linha só de HTML. Pura."""
    import html as _h
    import visao_faturamento as _vf
    V, SEC, MUT, BOR, BOM, RUIM, AMB = (_vf.VIDRO, _vf.SEC, _vf.MUTED, _vf.BORDA,
                                        _vf.BOM, _vf.RUIM, "#f0c060")
    rb = etapas[0]["valor"]
    rl = etapas[1]["valor"]
    fun = ""
    for i, e in enumerate(etapas):
        v = e["valor"]
        neg = v < 0
        larg = max(abs(v) / rb * 100, 9) if rb else 9
        # Barras ESCURAS e texto branco (dono, 09/11, print): o texto escuro da
        # barra clara saía claro no Studio, e o % sumia.
        cor = RUIM if neg else ("#2aa3ad" if i % 2 == 0 else "#1f7f87")
        dentro = _pct(v / rb * 100) if rb else "—"
        sub = "100%" if i == 0 else f"{_pct(margem(v, rl))} da líquida"
        fun += (f'<div style="display:grid;grid-template-columns:300px 1fr 170px;align-items:center;gap:14px;'
                f'padding:5px 0;border-bottom:1px solid {BOR}">'
                f'<div style="font-size:15px;font-weight:{800 if i % 2 else 500};color:#E8EAED">'
                f'({e["n"]}) {e["nome"]}</div>'
                f'<div style="display:flex;justify-content:center"><div style="width:{min(larg, 100):.1f}%;'
                f'height:40px;background:{cor};border-radius:6px;display:flex;align-items:center;'
                f'justify-content:center;color:#ffffff;font-weight:800;font-size:15px">{dentro}</div></div>'
                f'<div style="text-align:right"><div style="font-size:16px;font-weight:800;'
                f'color:{RUIM if neg else (BOM if i else "#E8EAED")}">{_r(v)}</div>'
                f'<div style="font-size:11px;color:{SEC}">{sub}</div></div></div>')
    det = ""
    for e in etapas:
        lins = ""
        if e["n"] == 1 and plataformas:
            lins = "".join(
                f'<div style="display:grid;grid-template-columns:1fr 130px 1fr;gap:10px;padding:4px 0 4px 22px;'
                f'font-size:13px;color:#c9ced4"><span>{_h.escape(str(p))}</span><span style="text-align:right">'
                f'{_r(x)}</span><span style="font-size:11px;color:{MUT}">{_pct(x / rb * 100) if rb else "—"} da bruta'
                f'</span></div>' for p, x in sorted(plataformas.items(), key=lambda kv: -kv[1]))
        for rot, x, fonte in e["deducoes"]:
            sinal = "(+)" if x < 0 else "(−)"
            lins += (f'<div style="display:grid;grid-template-columns:1fr 130px 1fr;gap:10px;padding:4px 0 4px 22px;'
                     f'font-size:13px;color:#c9ced4"><span>{sinal} {rot}</span><span style="text-align:right">'
                     f'{_r(-x) if x else "R$ 0"}</span><span style="font-size:11px;color:{MUT}">{fonte}</span></div>')
        if abs(e.get("dif_mc") or 0) > TOLERANCIA_MC:
            lins += (f'<div style="padding:4px 0 4px 22px;font-size:12px;color:{AMB}">⚠️ A coluna MARGEM C. da '
                     f'planilha soma {_r(e["valor"] + e["dif_mc"])} — diferença de {_r(e["dif_mc"])} para a conta '
                     f'das linhas acima. A DRE segue a conta; a diferença está na planilha.</div>')
        det += (f'<details style="border-top:1px solid {BOR};padding:8px 0"><summary style="cursor:pointer;'
                f'font-size:13px;font-weight:800;color:{SEC}">({e["n"]}) {e["nome"].upper()}: {_r(e["valor"])}'
                f'{"" if e["n"] == 1 else " · margem " + _pct(margem(e["valor"], rl))}</summary>{lins}</details>')
    avisos = ""
    if info and info.get("sem_custo"):
        avisos += (f'<div style="font-size:12px;color:{AMB};margin-top:8px">⏳ {info["sem_custo"]} venda(s) sem '
                   f'CUSTO TOTAL na planilha: o CMV está menor do que será, e o lucro, maior.</div>')
    for er in erros or ():
        avisos += f'<div style="font-size:12px;color:{AMB};margin-top:4px">⚠️ não li: {_h.escape(er)}</div>'
    return (f'<div style="background:radial-gradient(1200px 400px at 20% 0%,#454545 0%,{_vf.FUNDO} 60%);'
            f'border-radius:18px;padding:22px;border:1px solid {BOR}">'
            f'<div style="font-size:22px;font-weight:300;letter-spacing:.42em">MARTINSOUSA</div>'
            f'<div style="font-size:12px;color:{SEC};letter-spacing:.14em;margin:2px 0 16px">DRE · '
            f'{_h.escape(titulo)} · CONSOLIDADO · REGIME DE COMPETÊNCIA</div>'
            f'<div style="{V};padding:18px 20px"><div style="font-size:12px;font-weight:800;letter-spacing:.14em;'
            f'color:{SEC};margin-bottom:8px">O FUNIL · % DENTRO DA BARRA = QUANTO SOBRA DA RECEITA BRUTA</div>'
            f'{fun}</div><div style="{V};padding:16px 20px;margin-top:12px"><div style="font-size:12px;'
            f'font-weight:800;letter-spacing:.14em;color:{SEC};margin-bottom:4px">O QUE SAIU ENTRE UMA ETAPA E '
            f'OUTRA · CLIQUE PARA ABRIR</div>{det}{justificativas_html(lancs)}</div>{avisos}'
            f'<div style="font-size:12px;color:{SEC};margin-top:10px">Margens à direita sobre a RECEITA LÍQUIDA. '
            f'As DESPESAS OPERACIONAIS são tudo o que a empresa gasta para funcionar, entre o lucro bruto e o '
            f'lucro operacional: as VARIÁVEIS (crescem com a venda) saem antes da margem de contribuição, e as '
            f'FIXAS depois dela. O financeiro e o imposto sobre o lucro ficam fora do operacional. O imposto '
            f'pago no extrato é a NF da venda e não entra de novo.</div></div>')


# ── FASE 4 (25/12): A DRE EM TABELA, E OS MESES LADO A LADO ────────────────
#
# UMA LISTA DE LINHAS, lida pelas duas telas: a Tabela e o Mês a mês saem de
# `linhas(etapas)`, que lê as MESMAS etapas do funil (um lucro, uma conta).

def linhas(etapas):
    """[(tipo, rótulo, valor)] na ordem da DRE: etapa, deduções, etapa... Pura.

    `tipo` é "etapa" ou "deducao"; a dedução vem com o valor que SAI (o
    rendimento, que soma, vem negativo — como em `montar`)."""
    fora = []
    for e in etapas or []:
        for rot, x, _fonte in e.get("deducoes") or []:
            fora.append(("deducao", rot, float(x or 0)))
        fora.append(("etapa", f'({e["n"]}) {e["nome"]}', float(e["valor"] or 0)))
    return fora


# Previsto e ano anterior linha a linha dependem de fonte que a Triagem ainda
# decide (25/12): sem ela, "—" com o motivo — nunca zero.
FALTA_PREVISTO = ("previsto só na régua do faturado (a meta); as linhas fixas não têm previsto "
                  "separado do real (decisão de 25/12)")
FALTA_ANTERIOR = "ano anterior linha a linha: falta a BASE de 2025 com as mesmas colunas"


def _var(real, outro, custo):
    """(texto, cor) da variação. Verde = melhor; vermelho = custo que piorou."""
    if outro is None:
        return "—", "#9aa0a6"
    d = real - outro
    if abs(d) < 0.005:
        return "R$ 0", "#9aa0a6"
    melhor = (d < 0) if custo else (d > 0)
    return (("+ " if d > 0 else "") + _r(d)), ("#7cc68a" if melhor else "#e57373")


# A RÉGUA DA META (decisão da Triagem por delegação do dono, 25/12): a META do
# Controle MS e o ano anterior do FAT. CONSOLIDADO — os dois medem o faturado
# SEM devoluções (FAT − DEV), como a tela de Faturamento (`visao_faturamento.
# realizado_por_mes`). A Receita bruta da DRE é o FAT TOTAL; comparar os dois
# seria bruto contra líquido. Por isso a comparação vai numa linha própria.
ROTULO_REGUA = "Faturado sem devoluções (FAT − DEV) — a régua da meta e de 2025"


def comparacao_receita(v, plan, ano, meses, hoje):
    """{"real", "meta", "anterior", "notas"} do período. Pura.

    `v`: as vendas de `vendas` (FAT − DEV = fat − dev); `plan`: o de
    `visao_faturamento.ler_planilha`. MÊS ABERTO: a meta e o mesmo mês de
    2025 vão só até o dia, pela curva do mês (`financeiro_historico.
    fracao_ate_o_dia`) — meio mês contra o mês inteiro seria vermelho sempre.
    Sem meta ou sem o mês em 2025: None, e a nota diz."""
    import financeiro_historico as _fh
    import visao_faturamento as _vf
    cons = _vf.consolidado((plan or {}).get("consolidado"))
    metas = (_vf.metas_da_dinamica((plan or {}).get("dinamica"), ano)
             or _vf.metas_do_melhor_ano(cons, ano))
    ant = cons.get(int(ano) - 1) or {}
    meta, anterior, notas = 0.0, 0.0, []
    for m in meses:
        aberto = int(ano) == hoje.year and int(m) == hoje.month
        f = _fh.fracao_ate_o_dia(hoje.day) if aberto else 1.0
        mm = _vf.meta_do_mes(metas, m)
        if mm is None:
            meta = None
        elif meta is not None:
            meta += mm * f
        a = (ant.get(int(m)) or (None,))[0]
        if not a:
            anterior = None
        elif anterior is not None:
            anterior += float(a) * f
        if aberto:
            notas.append(f"{MESES[int(m) - 1].title()} aberto: meta e {int(ano) - 1} até o dia {hoje.day}, pela curva do mês")
    if meta is None:
        notas.append("sem meta na DINAMICA nem ano completo para usar")
    if anterior is None:
        notas.append(f"falta mês de {int(ano) - 1} no FAT. CONSOLIDADO")
    return {"real": _r2(v["fat"] - v["dev"]), "meta": None if meta is None else _r2(meta),
            "anterior": None if anterior is None else _r2(anterior), "notas": notas}


def _sinal(custo, v):
    """"(−) " na dedução que sai; "(+) " na que soma (o rendimento). Pura."""
    return ("(−) " if v >= 0 else "(+) ") if custo else ""


def tabela_html(etapas, previsto=None, anterior=None, receita=None):
    """A visão «Tabela» da DRE detalhada. Pura.

    Colunas: Real · % da líquida · Previsto · vs previsto · Ano anterior · vs
    ano anterior. `previsto`/`anterior`: etapas na forma de `montar`, ou None
    (a coluna mostra "—" e a nota diz o motivo)."""
    import visao_faturamento as _vf
    V, SEC, BOR = _vf.VIDRO, _vf.SEC, _vf.BORDA
    rl = etapas[1]["valor"] if len(etapas) > 1 else 0.0
    lp = linhas(previsto) if previsto else None
    la = linhas(anterior) if anterior else None
    cab = ("<tr>" + "".join(f'<th style="text-align:{al};padding:6px 8px;font-size:12px;color:{SEC}">{t}</th>'
                            for t, al in (("Linha", "left"), ("Real", "right"), ("% da líquida", "right"),
                                          ("Previsto", "right"), ("vs previsto", "right"),
                                          ("Ano anterior", "right"), ("vs ano anterior", "right")))
           + "</tr>")
    corpo = ""
    for i, (tipo, rot, v) in enumerate(linhas(etapas)):
        if i == 1 and receita is not None:
            corpo += _linha_regua(receita, BOR, SEC)
        custo = tipo == "deducao"
        pv = lp[i][2] if lp and i < len(lp) else None
        av = la[i][2] if la and i < len(la) else None
        tp, cp = _var(v, pv, custo)
        ta, ca = _var(v, av, custo)
        peso = 800 if tipo == "etapa" else 400
        pad = "8px" if tipo == "etapa" else "22px"
        pct = _pct(abs(v) / rl * 100 if custo else v / rl * 100) if rl else "—"
        sinal = _sinal(custo, v)
        corpo += (f'<tr style="border-top:1px solid {BOR}"><td style="padding:5px 8px 5px {pad};font-size:13px;'
                  f'font-weight:{peso};color:#E8EAED">{sinal}{_txt(rot)}</td>'
                  f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:13px;font-weight:{peso};color:#E8EAED">'
                  f'{_r(abs(v) if custo else v)}</td>'
                  f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{SEC}">{pct}</td>'
                  f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{SEC}">'
                  f'{"—" if pv is None else _r(abs(pv) if custo else pv)}</td>'
                  f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{cp}">{tp}</td>'
                  f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{SEC}">'
                  f'{"—" if av is None else _r(abs(av) if custo else av)}</td>'
                  f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{ca}">{ta}</td></tr>')
    notas = " · ".join([n for n, falta in ((FALTA_PREVISTO, previsto is None),
                                          (FALTA_ANTERIOR, anterior is None)) if falta]
                       + list((receita or {}).get("notas") or []))
    return (f'<div style="{V};padding:14px 16px;overflow-x:auto"><table style="width:100%;'
            f'border-collapse:collapse">{cab}{corpo}</table>'
            + (f'<div style="font-size:11px;color:#f0c060;margin-top:8px">«—» = {_txt(notas)}</div>' if notas else "")
            + '</div>')


def _linha_regua(rc, BOR, SEC):
    """A linha informativa da régua (FAT − DEV × meta × 2025), fora das somas."""
    tp, cp = _var(rc["real"], rc.get("meta"), False)
    ta, ca = _var(rc["real"], rc.get("anterior"), False)
    pct_a = (f' ({_pct((rc["real"] / rc["anterior"] - 1) * 100)})' if rc.get("anterior") else "")
    return (f'<tr style="border-top:1px solid {BOR};background:rgba(240,192,96,.06)">'
            f'<td style="padding:5px 8px 5px 22px;font-size:12px;font-style:italic;color:#c9ced4">'
            f'↳ {_txt(ROTULO_REGUA)}</td>'
            f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:#c9ced4">{_r(rc["real"])}</td>'
            f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{SEC}">—</td>'
            f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{SEC}">'
            f'{"—" if rc.get("meta") is None else _r(rc["meta"])}</td>'
            f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{cp}">{tp}</td>'
            f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{SEC}">'
            f'{"—" if rc.get("anterior") is None else _r(rc["anterior"])}</td>'
            f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;color:{ca}">{ta}{pct_a}</td></tr>')


def mes_a_mes_html(por_mes):
    """Os meses lado a lado: uma coluna por mês e o total. Pura.

    `por_mes`: [(rótulo do mês, etapas)]. As linhas são as de `linhas` — a
    mesma ordem e os mesmos valores da Tabela de cada mês."""
    import visao_faturamento as _vf
    V, SEC, BOR = _vf.VIDRO, _vf.SEC, _vf.BORDA
    if not por_mes:
        return f'<div style="{V};padding:14px 16px;color:{SEC}">Nenhum mês no período.</div>'
    cols = [(rot, linhas(et)) for rot, et in por_mes]
    base = cols[0][1]
    cab = (f'<tr><th style="text-align:left;padding:6px 8px;font-size:12px;color:{SEC}">Linha</th>'
           + "".join(f'<th style="text-align:right;padding:6px 8px;font-size:12px;color:{SEC}">{_txt(r)}</th>'
                     for r, _l in cols)
           + f'<th style="text-align:right;padding:6px 8px;font-size:12px;color:{SEC}">Total</th></tr>')
    corpo = ""
    for i, (tipo, rot, _v) in enumerate(base):
        custo = tipo == "deducao"
        vals = [l[i][2] if i < len(l) else 0.0 for _r_, l in cols]
        tot = _r2(sum(vals))
        peso = 800 if tipo == "etapa" else 400
        pad = "8px" if tipo == "etapa" else "22px"
        corpo += (f'<tr style="border-top:1px solid {BOR}"><td style="padding:5px 8px 5px {pad};font-size:13px;'
                  f'font-weight:{peso};color:#E8EAED;white-space:nowrap">{_sinal(custo, tot)}{_txt(rot)}</td>'
                  + "".join(f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;font-weight:{peso};'
                            f'color:#E8EAED">{_r(abs(x) if custo else x)}</td>' for x in vals)
                  + f'<td style="text-align:right;white-space:nowrap;padding:5px 8px;font-size:12px;font-weight:800;color:#E8EAED">'
                    f'{_r(abs(tot) if custo else tot)}</td></tr>')
    return (f'<div style="{V};padding:14px 16px;overflow-x:auto"><table style="width:100%;'
            f'border-collapse:collapse">{cab}{corpo}</table></div>')


def torneiras_html(lista, torn_ant=None):
    """A aba 🚰 Torneiras abertas: maior primeiro, «O que fecha», e o que falta
    fonte escrito como falta — nunca R$ 0. Pura."""
    import html as _h
    import torneiras as _tn
    import visao_faturamento as _vf
    V, SEC, BOR, RUIM = _vf.VIDRO, _vf.SEC, _vf.BORDA, _vf.RUIM
    tt = _tn.total(lista)
    lin = ""
    for t in lista:
        if t["valor"] is None:
            val = f'<span style="color:#f0c060">{_h.escape(t["falta"])}</span>'
        else:
            val = (f'<b style="color:{"#9aa0a6" if t["informativo"] else RUIM}">{_r(t["valor"])}</b>'
                   + (f'<div style="font-size:11px;color:#f0c060">{_h.escape(t["falta"])}</div>'
                      if t["falta"] else ""))
        det = ""
        d = t.get("detalhe")
        if isinstance(d, dict) and d:
            det = "".join(f'<div style="padding-left:18px;font-size:12px;color:#c9ced4">'
                          f'{_h.escape(str(k))}: {_r(v)}</div>' for k, v in d.items() if v)
        elif isinstance(d, list) and d:
            det = "".join(f'<div style="padding-left:18px;font-size:12px;color:#c9ced4">'
                          f'Pedido {_h.escape(p)} · {_h.escape(pr[:40])} · {_r(v)} × '
                          f'{_pct(a * 100)} = {_r(i)}</div>' for p, pr, v, a, i in d)
        # As linhas do extrato por trás da torneira, com o que é cada uma.
        det += "".join(linha_lancamento(l, conta=True) for l in (t.get("lancamentos") or [])[:60])
        lin += (f'<details style="border-top:1px solid {BOR};padding:8px 0"><summary style="cursor:'
                f'pointer;display:grid;grid-template-columns:1fr 260px;gap:12px;font-size:14px;'
                f'color:#E8EAED">{t["n"]}. {_h.escape(t["nome"])}<span style="text-align:right">'
                f'{val}</span></summary><div style="font-size:12px;color:{SEC};padding:4px 0 4px 18px">'
                f'O que fecha: {_h.escape(t["fecha"])}</div>{det}</details>')
    topo = ("Nenhuma torneira medida" if tt is None else
            f"Total medido: {_r(tt)}" + ("" if torn_ant is None else f" · período anterior: {_r(torn_ant)}"))
    return (f'<div style="{V};padding:16px 20px"><div style="font-size:12px;font-weight:800;'
            f'letter-spacing:.1em;color:{SEC};margin-bottom:6px">🚰 Torneiras abertas · o que foi '
            f'gasto e podia ser evitado · {topo}</div>{lin}</div>')


def fluxo_html(f, lucro, sd=None, conf=None):
    """A aba Fluxo de caixa (fase 3a; saldo na 3b). Pura.

    `sd`: `saldos.do_periodo`; `conf`: `fluxo_caixa.conferencia_saldo`."""
    import html as _h
    import fluxo_caixa as _fc
    import visao_faturamento as _vf
    V, SEC, BOR, BOM, RUIM = _vf.VIDRO, _vf.SEC, _vf.BORDA, _vf.BOM, _vf.RUIM
    AMB = "#f0c060"
    var = round(f["entrou"] - f["saiu"], 2)

    def cartao(t, v, cor="#E8EAED", sub=""):
        return (f'<div style="{V};padding:12px 14px;flex:1;min-width:150px"><div style="font-size:12px;'
                f'color:{SEC};font-weight:700">{t}</div><div style="font-size:22px;font-weight:800;'
                f'color:{cor}">{v}</div><div style="font-size:11px;color:{SEC}">{sub}</div></div>')
    def _saldo(lado, titulo):
        v = (sd or {}).get(lado)
        if v is not None:
            return cartao(titulo, _r(v), "#E8EAED", "fim do dia, como o banco escreve")
        faltam = (sd or {}).get(f"faltam_{lado}") or []
        sub = ("falta o saldo de: " + ", ".join(faltam)[:90]) if faltam else "falta: nenhum saldo guardado"
        return cartao(titulo, "—", AMB, _h.escape(sub))
    topo = (_saldo("inicio", "Saldo no início") + cartao("Entrou", _r(f["entrou"]), BOM)
            + cartao("Saiu", _r(f["saiu"]), RUIM)
            + cartao("Variação", _r(var), BOM if var >= 0 else RUIM, "Entrou − saiu")
            + _saldo("fim", "Saldo no fim"))
    if conf is not None:
        v_b, mov, dif = conf
        ok_c = abs(dif) < 0.01
        topo += (f'<div style="{V};padding:10px 14px;flex-basis:100%;font-size:13px;color:'
                 f'{"#E8EAED" if ok_c else AMB}">{"✅" if ok_c else "⚠️"} Saldo do banco variou {_r(v_b)} · '
                 f'o Studio leu {_r(mov)} em lançamentos (com as transferências entre contas) · '
                 + ("bate." if ok_c else f'<b>diferença de {_r(dif)}</b>: há lançamento no banco que o '
                    f'Studio não tem — suba o extrato que falta.') + '</div>')

    def lista(lado, titulo, d):
        lin = ""
        for rot, v in d.items():
            cor = AMB if rot == _fc.SEM_FINALIDADE else "#E8EAED"
            ls = f["linhas"].get((lado, rot), [])
            det = "".join(linha_lancamento(l, conta=True) for l in ls[:60])
            mais = (f'<div style="padding-left:18px;font-size:11px;color:{SEC}">… e mais {len(ls) - 60}</div>'
                    if len(ls) > 60 else "")
            lin += (f'<details style="border-top:1px solid {BOR};padding:6px 0"><summary style="cursor:'
                    f'pointer;display:grid;grid-template-columns:1fr 140px;font-size:13px;color:{cor}">'
                    f'{_h.escape(rot)}<span style="text-align:right;font-weight:800">{_r(v)}</span>'
                    f'</summary>{det}{mais}</details>')
        return (f'<div style="{V};padding:12px 16px;flex:1;min-width:280px"><div style="font-size:12px;'
                f'font-weight:800;color:{SEC};margin-bottom:4px">{titulo}</div>{lin or "—"}</div>')
    gera, dif, onde = _fc.lucro_x_caixa(lucro, f)
    onde_txt = "".join(f'<div style="font-size:12px;color:#c9ced4;padding-left:12px">'
                       f'{_h.escape(r)}: {_r(v)}</div>' for r, v in onde)
    lxc = (f'<div style="{V};padding:12px 16px;margin-top:12px"><div style="font-size:12px;font-weight:800;'
           f'color:{SEC}">Lucro da DRE × geração de caixa</div><div style="font-size:14px;color:#E8EAED;'
           f'margin-top:4px">Lucro líquido {_r(lucro)} · Geração de caixa {_r(gera)} · Diferença '
           f'<b>{_r(dif)}</b></div><div style="font-size:12px;color:{SEC};margin-top:4px">A diferença não é '
           f'erro: é venda ainda não recebida (a receber), mercadoria paga e ainda não vendida (estoque), o '
           f'principal do empréstimo e a retirada dos sócios. Do que o extrato mostra:</div>{onde_txt}</div>')
    mm = "".join(f'<div style="display:grid;grid-template-columns:90px 1fr 1fr 1fr;gap:8px;font-size:13px;'
                 f'color:#E8EAED;padding:3px 0"><span>{m}</span><span style="color:{BOM}">{_r(d["entrou"])}</span>'
                 f'<span style="color:{RUIM}">{_r(d["saiu"])}</span><span>{_r(d["entrou"] - d["saiu"])}</span></div>'
                 for m, d in f["por_mes"].items())
    mes = (f'<div style="{V};padding:12px 16px;margin-top:12px"><div style="font-size:12px;font-weight:800;'
           f'color:{SEC};margin-bottom:4px">Mês a mês · entrou · saiu · variação</div>{mm}</div>')
    pc = "".join(f'<div style="display:grid;grid-template-columns:1fr 130px 130px;gap:8px;font-size:13px;'
                 f'color:#E8EAED;padding:2px 0"><span>{_h.escape(c)}</span><span style="color:{BOM}">'
                 f'{_r(d["entrou"])}</span><span style="color:{RUIM}">{_r(d["saiu"])}</span></div>'
                 for c, d in f["por_conta"].items())
    return (f'<div style="display:flex;gap:10px;flex-wrap:wrap">{topo}</div>'
            f'<div style="{V};padding:10px 16px;margin-top:12px"><div style="font-size:12px;font-weight:800;'
            f'color:{SEC}">Por conta · entrou · saiu</div>{pc}</div>'
            f'<div style="display:flex;gap:12px;flex-wrap:wrap;margin-top:12px">'
            f'{lista("entrada", "De onde veio", f["origem"])}{lista("saida", "Para onde foi", f["destino"])}'
            f'</div>{lxc}{mes}<div style="font-size:12px;color:{SEC};margin-top:8px">Fora do fluxo: '
            f'transferência entre contas próprias, aplicação e resgate (dinheiro mudando de bolso) e as '
            f'compras do cartão (o caixa sai no pagamento da fatura). {f["fora"]} lançamento(s) fora.</div>')


MODOS = ["Mês", "Período", "Meses lado a lado"]
ABAS = ["DRE detalhada", "🚰 Torneiras abertas", "Fluxo de caixa", "Mês a mês"]


def chave_trabalho(ano, m_ini, m_fim):
    return f"dre_trab_{int(ano)}_{int(m_ini)}_{int(m_fim)}"


def _medir_trabalho(chave):
    """O clique de «Medir ociosidade e retrabalho». Callback: marca antes do
    redesenho, e o resumo do topo já sai medido nesta passada."""
    st.session_state[chave] = True


def _com_trabalho_medido(ano, m_ini, m_fim, torn, torn_ant):
    """(lista, total do período anterior) com as torneiras 3 e 4 medidas.
    Falha de leitura vira falta com o motivo — nunca R$ 0."""
    import torneiras as _tn
    meses = tuple((int(ano), m) for m in range(int(m_ini), int(m_fim) + 1))
    try:
        with st.spinner("Lendo o Trello e o ponto…"):
            tr = trabalho_do_periodo(meses)
            tra = trabalho_do_periodo(tuple(_tn.periodo_anterior(int(ano), int(m_ini), int(m_fim))))
    except Exception as e:
        motivo = f"não consegui medir: {type(e).__name__}: {str(e)[:100]}"
        falha = {"valor": None, "falta": motivo, "detalhe": {}}
        return _tn.com_trabalho(torn or [], (falha, falha)), torn_ant
    if torn_ant is not None:
        torn_ant = _r2(torn_ant + sum(float(t["valor"] or 0) for t in tra))
    return _tn.com_trabalho(torn or [], tr), torn_ant


def pagina(ano, hoje):
    """A aba DRE da Visão Geral."""
    padrao = (hoje.month - 1 if int(ano) == hoje.year else 12) - 1
    # FASE 4 (18/12): [Mês | Período | Meses lado a lado]. O seletor do
    # Studio (radio), e não st.tabs.
    modo = st.radio("Como ver", MODOS, horizontal=True, key="dre_modo",
                    label_visibility="collapsed")
    if modo == "Mês":
        ini = fim = st.selectbox("Mês", list(MESES), index=max(padrao, 0), key="dre_mes")
    else:
        c1, c2 = st.columns(2)
        ini = c1.selectbox("De", list(MESES), index=max(padrao, 0), key="dre_ini")
        fim = c2.selectbox("Até", list(MESES), index=max(padrao, 0), key="dre_fim")
    m_ini, m_fim = MESES.index(ini) + 1, MESES.index(fim) + 1
    if m_fim < m_ini:
        st.warning("O mês final vem antes do inicial.")
        return
    with st.spinner("Montando a DRE…"):
        try:
            d = dados(int(ano), m_ini, m_fim)
        except Exception as e:
            st.error(f"Não consegui montar a DRE: {e}")
            return
    titulo = f"{ini} {ano}" if m_ini == m_fim else f"{ini} A {fim} {ano}"
    if int(ano) == hoje.year and m_fim >= hoje.month:
        st.caption("O mês corrente ainda está aberto: vendas até hoje, custo operacional previsto "
                   "e custos fixos do mês inteiro.")
    if m_fim - m_ini + 1 <= MAX_MESES_BLING:
        try:
            for m, b, bl in faltas_na_base(d.get("fat_por_mes"), _bling(ano, range(m_ini, m_fim + 1))):
                st.warning(f"⚠️ {MESES[m - 1]}: a BASE DE VENDAS tem {_r(b)} e o Bling faturou {_r(bl)} — "
                           f"faltam {_r(bl - b)} em vendas na planilha. A DRE deste mês está incompleta."
                           .replace("$", "\\$"))
        except Exception as e:
            st.caption(f"Não conferi a BASE com o Bling: {type(e).__name__}")
    else:
        st.caption(f"A conferência com o Bling roda para até {MAX_MESES_BLING} meses de uma vez.")
    etapas = montar(d["vendas"], d["fixos"], d.get("financeiro"))
    erros = list(d["erros"]) + list(d.get("erros_torneiras") or [])
    # OCIOSIDADE E RETRABALHO (2b): só depois do clique, que marca o período
    # (`_medir_trabalho`, callback — o resumo do topo já sai com elas).
    _k_trab = chave_trabalho(ano, m_ini, m_fim)
    torn, torn_ant = d.get("torneiras"), d.get("torneiras_anterior")
    if st.session_state.get(_k_trab):
        torn, torn_ant = _com_trabalho_medido(ano, m_ini, m_fim, torn, torn_ant)
    st.markdown(resumo_html(etapas, d["info"], d.get("financeiro"), erros, torn,
                            torn_ant), unsafe_allow_html=True)
    # O seletor de sub-aba do Studio, e não st.tabs: as abas do st.tabs rodam
    # todas a cada clique e a escolhida volta para a primeira (checar_interacao).
    aba = st.radio("Detalhe", ABAS, horizontal=True, key="dre_aba", label_visibility="collapsed")
    # MESES LADO A LADO: a DRE detalhada já sai com um mês por coluna.
    if aba == "Mês a mês" or (aba == "DRE detalhada" and modo == "Meses lado a lado"):
        por_mes = []
        with st.spinner("Montando mês a mês…"):
            for m in range(m_ini, m_fim + 1):
                try:
                    dm = dados(int(ano), m, m)
                    por_mes.append((f"{MESES[m - 1][:3].title()}/{int(ano) % 100:02d}",
                                    montar(dm["vendas"], dm["fixos"], dm.get("financeiro"))))
                except Exception as e:
                    st.caption(f"{MESES[m - 1]}: não montei — {type(e).__name__}")
        st.markdown(mes_a_mes_html(por_mes), unsafe_allow_html=True)
        return
    if aba == "Fluxo de caixa":
        import fluxo_caixa as _fc
        lancs = d.get("lancamentos")
        if lancs is None:
            st.warning("Não li os Extratos: o fluxo de caixa sai deles.")
            return
        todas = _fc.contas(lancs)
        escolha = st.multiselect("Contas", todas, key="dre_fc_contas",
                                 placeholder="Todas as contas")
        # O SALDO (3b): o que o banco escreveu, guardado na importação e pelo
        # inter_auto. Só lê (cache de 5 min) — a busca nunca roda aqui.
        sel = list(escolha) if escolha else todas
        try:
            import saldos as _sd
            _ini, _fim = _fc.periodo(ano, m_ini, m_fim, hoje)
            sd = _sd.do_periodo(_sd.carregar(), sel, _ini, _fim)
        except Exception:
            sd = None
        st.markdown(fluxo_html(_fc.fluxo(lancs, set(escolha) if escolha else None),
                               etapas[5]["valor"], sd, _fc.conferencia_saldo(lancs, sel, sd)),
                    unsafe_allow_html=True)
    elif aba == "🚰 Torneiras abertas":
        if not st.session_state.get(_k_trab):
            st.button("📏 Medir ociosidade e retrabalho", key="dre_trab_medir",
                      on_click=_medir_trabalho, args=(_k_trab,),
                      help="Lê o Trello e o ponto do período (leva alguns segundos). "
                           "Fica guardado 10 minutos.")
        st.markdown(torneiras_html(torn or [], torn_ant), unsafe_allow_html=True)
    else:
        visao = st.radio("Visão", ["Funil", "Tabela"], horizontal=True, key="dre_visao",
                         label_visibility="collapsed")
        if visao == "Tabela":
            # A régua da meta: a planilha do Faturamento (cache de 10 min).
            try:
                import visao_faturamento as _vf_t
                plan, _av = _vf_t.ler_planilha()
                rc = comparacao_receita(d["vendas"], plan, int(ano), range(m_ini, m_fim + 1), hoje)
            except Exception as e:
                rc = {"real": _r2(d["vendas"]["fat"] - d["vendas"]["dev"]), "meta": None, "anterior": None,
                      "notas": [f"não li a meta: {type(e).__name__}"]}
            st.markdown(tabela_html(etapas, receita=rc), unsafe_allow_html=True)
        else:
            st.markdown(html(etapas, titulo, d["plataformas"], d["info"], erros,
                             d.get("lancamentos")), unsafe_allow_html=True)
    st.caption("Ainda não entra: a taxa de antecipação do Mercado Pago (o Studio não lê). A "
               "retirada dos sócios sai do que estiver marcado RETIRADA DE SÓCIOS nos Extratos.")


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import inspect as _insp
    from datetime import datetime as _dt
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # O EXEMPLO DA ESPECIFICAÇÃO, fechando: 100.000 − 2.000 − 3.000 − 10.000.
    ok("margem sobre a receita líquida; zero não se aplica",
       round(margem(40000, 85000), 2) == 47.06 and margem(1, 0) is None)

    # A ENTRADA VEM DO SISTEMA: linhas com os títulos da BASE DE VENDAS do
    # dono (os de `produtos_analise.CAMPOS`), lidos pelo mapa de verdade.
    _cols = ["Data", "MÊS/ANO", "Plataforma", "SKU", "Produto", "Quantidade", "FAT TOTAL",
             "CUSTO TOTAL", "COMISSÃO", "FRETE", "CUSTO FLEX", "NF", "CUSTO OP.", "DEVOLUÇÃO",
             "MARGEM C."]

    def V(dia, fat, ct, com, fr, nf, co, dev=0, mc=None, flex=0, plat="MercadoLivre1",
          prod="Porta 2 Relógio + Jóias"):
        mc = fat - dev - nf - (ct or 0) - com - fr - flex - co if mc is None else mc
        return dict(zip(_cols, [_dt(2026, 10, dia), "out2026", plat, "MS-1", prod, 1, fat, ct, com,
                                fr, flex, nf, co, dev, mc]))
    _reg = [V(3, 200.0, 80.0, 30.0, 10.0, 12.0, 8.0, flex=5.0),
            V(5, 100.0, 40.0, 15.0, 0.0, 6.0, 4.0, plat="Shopee1"),
            V(9, 50.0, 20.0, 7.5, 0.0, 3.0, 2.0, dev=50.0, plat="Shopee1"),
            V(12, 60.0, "", 9.0, 0.0, 3.6, 2.4),
            dict(V(3, 999.0, 1, 1, 1, 1, 1), Data=_dt(2026, 9, 30), **{"MÊS/ANO": "set2026"})]
    _v, _pl, _info = vendas(_reg, _cols, 2026, [10])
    ok("só o período: a venda de setembro fica fora", _v["fat"] == 410.0)
    ok("frete soma o CUSTO FLEX (como produtos_analise)", _v["fr"] == 15.0)
    ok("devolução e NF lidas da linha", _v["dev"] == 50.0 and _v["nf"] == 24.6)
    ok("venda sem CUSTO TOTAL é contada e avisada", _info["sem_custo"] == 1)
    ok("faturamento por plataforma", _pl.get("Shopee") == 150.0 or sum(_pl.values()) == 410.0)
    _fx = {"folha": 100.0, "custo_fixo": 30.0, "assinaturas": 10.0, "nao_operacional": 20.0}
    _e = montar(_v, _fx)
    _val = [x["valor"] for x in _e]

    def _fecha(e):
        return all(abs(e[i - 1]["valor"] - sum(x for _r_, x, _f in e[i]["deducoes"]) - e[i]["valor"]) < 0.005
                   for i in range(1, len(e)))
    ok("o funil fecha: cada etapa é a anterior menos o que saiu entre elas", _fecha(_e))
    ok("receita líquida = bruta − devoluções − tributos",
       _val[1] == round(410.0 - 50.0 - 24.6, 2))
    ok("a margem de contribuição bate com a MARGEM C. da planilha (sem diferença)",
       abs(_e[3]["dif_mc"]) < 0.005)
    _reg2 = _reg[:-1] + [dict(_reg[0], **{"MARGEM C.": 999.0})]
    _e2 = montar(vendas(_reg2, _cols, 2026, [10])[0], _fx)
    ok("planilha com MARGEM C. diferente: a diferença aparece, e a DRE segue a conta",
       abs(_e2[3]["dif_mc"]) > 1 and _e2[3]["valor"] == round(
           _e2[2]["valor"] - sum(x for _r_, x, _f in _e2[3]["deducoes"]), 2)
       and "diferença de" in html(_e2, "OUT 2026"))
    _txt_ded = " ".join(r for e in _e for r, _x, _f in e["deducoes"])
    ok("ADS e imposto do extrato NÃO têm linha própria (estão no C.O. e na NF)",
       "Publicidade" not in _txt_ded and "(ADS)" not in _txt_ded
       and "IMPOSTO" not in _txt_ded.upper().replace("IMPOSTOS SOBRE", ""))
    ok("IRPJ/CSLL é zero no Simples", any("IRPJ" in r and x == 0.0 for r, x, _f in _e[5]["deducoes"]))
    ok("os fixos são os do previsto — uma resposta só",
       "_pv._folha" in _insp.getsource(fixos) and "_pv._custo_fixo" in _insp.getsource(fixos)
       and "_pv._nao_operacional" in _insp.getsource(fixos)
       and "total_assinaturas(" in _insp.getsource(_assinaturas))
    ok("e NÃO passa por previsto.do_mes (abre a planilha de 11 MB a cada mês)",
       "do_mes(" not in _insp.getsource(fixos))
    _fz, _erz = fixos(2026, [9, 10], {"folha": lambda a, m: 50.0,
                                      "custo_fixo": lambda a, m: 1 / 0})
    ok("fixos somam os meses; fonte que quebra vira aviso, e não zero calado",
       _fz["folha"] == 100.0 and len(_erz) == 2 and "custo_fixo" in _erz[0])
    # Prejuízo e receita zero.
    _pre = montar(_v, dict(_fx, folha=10000.0))
    _hp = html(_pre, "OUT 2026")
    ok("prejuízo fica negativo e vermelho", _pre[5]["valor"] < 0 and "#E5534B" in _hp)
    _zero = montar({k: 0.0 for k in _v}, _fx)
    _hz = html(_zero, "OUT 2026")
    ok("receita zero: margem 'não se aplica', sem dividir por zero", "não se aplica" in _hz)
    _h = html(_e, "OUT 2026", _pl, _info, ["folha 10/2026: KeyError"])
    ok("o HTML não tem linha só de espaço e nada navega (Regra 12)",
       all(l.strip() for l in _h.split("\n")) and "<a " not in _h and "href" not in _h)
    ok("as seis etapas, o detalhe clicável, o aviso de venda sem custo e o erro de fonte",
       all(f"({i})" in _h for i in range(1, 7)) and "<details" in _h
       and "sem CUSTO TOTAL" in _h and "não li: folha" in _h)
    ok("o resumo do detalhe não junta travessão com o sinal de menos (print do dono)",
       "— −" not in _hp and "(6) LUCRO LÍQUIDO: − R$" in _hp)
    ok("o % da barra é branco sobre barra escura", "color:#ffffff;font-weight:800" in _h
       and "#7fd8e0" not in _h)
    ok("BASE atrasada em relação ao Bling vira aviso; dentro de 3% não; sem Bling, fora",
       faltas_na_base({10: 81838.0, 9: 199000.0, 8: 150000.0}, {10: 214000.0, 9: 200000.0})
       == [(10, 81838.0, 214000.0)])
    ok("o faturamento por mês sai da MESMA leitura das vendas",
       "vendas(regs, cols, ano, [m])" in _insp.getsource(dados))
    ok("nome de plataforma vai escapado", "&lt;b&gt;" in html(_e, "X", {"<b>": 1.0}))
    # ── RESULTADO FINANCEIRO (18/12), com lançamentos REAIS de novembro/2026 ──
    # Campos e valores copiados dos Extratos (lancamentos.do_mes(2026, 11)),
    # e não escritos à mão (Forma 7): o rendimento vem como entrada com
    # finalidade APLICACAO, o IOF da conta como OUTROS, o IOF do cartão já
    # marcado CUSTO FIXO, e o PRONAMP como "PARCELA GIRO" em NÃO OPERACIONAL.
    _NOV = [
        {"conta": "itau-0099659-5", "data": "2026-11-30", "valor": 0.66,
         "descricao": "RENDIMENTOS REND PAGO APLIC AUT MAIS", "finalidade": "APLICACAO"},
        {"conta": "itau-0099659-5", "data": "2026-11-25", "valor": 0.33,
         "descricao": "RENDIMENTOS REND PAGO APLIC AUT MAIS", "finalidade": "APLICACAO"},
        {"conta": "itau-0099275-0", "data": "2026-11-04", "valor": -10.07,
         "descricao": "IOF", "finalidade": "OUTROS"},
        {"conta": "itau-0099659-5", "data": "2026-11-04", "valor": -9.73,
         "descricao": "IOF", "finalidade": "OUTROS"},
        {"conta": "cartão · FaturacartaoBusiness_031120260935.pdf", "data": "10-15", "valor": -20.52,
         "descricao": "IOF COMPRA INTERNACIONA", "finalidade": "CUSTO FIXO"},
        {"conta": "itau-0099659-5", "data": "2026-11-09", "valor": -4980.36,
         "descricao": "PARCELA GIRO 15/48", "finalidade": "NÃO OPERACIONAL"},
        {"conta": "itau-0099659-5", "data": "2026-11-04", "valor": 40.99,
         "descricao": "SISPAG ELO CD0004058194", "finalidade": "OUTROS"},
        {"conta": "itau-0099659-5", "data": "2026-11-10", "valor": 98017.32,
         "descricao": "RESGATE APLIC AUT MAIS", "finalidade": "APLICACAO"},
    ]
    _fin = financeiro(_NOV)
    ok("rendimento: só a ENTRADA com RENDIMENT na descrição (o resgate não é rendimento)",
       _fin["rendimento"] == 0.99 and _fin["n_rendimento"] == 2)
    ok("juros e IOF: o marcado OUTROS já está no C.O. e NÃO entra de novo (21/12: R$ 19,80 "
       "contados duas vezes em nov); o do cartão já é custo fixo", _fin["juros"] == 0.0)
    _fin_sem = financeiro(_NOV + [{"conta": "itau-0099275-0", "data": "2026-11-28", "valor": -7.50,
                                   "descricao": "JUROS LIMITE", "finalidade": ""}])
    ok("juro SEM finalidade não tem linha na DRE: entra no resultado financeiro",
       _fin_sem["juros"] == 7.50 and _fin_sem["n_juros"] == 1)
    ok("a parcela do PRONAMP no extrato não vira juros (ela vem pelo Não operacional)",
       all(l["descricao"] != "PARCELA GIRO 15/48" for _k, l in _fin["itens"]))
    _ef = montar(_v, _fx, _fin)
    ok("com o financeiro, o funil continua fechando (o rendimento soma)", _fecha(_ef))
    ok("lucro líquido = EBIT + rendimento − juros − PRONAMP",
       _ef[5]["valor"] == round(_ef[4]["valor"] + 0.99 - _fin["juros"] - _fx["nao_operacional"], 2))
    ok("sem financeiro, o lucro é o de antes (nada muda para quem não lê o extrato)",
       montar(_v, _fx)[5]["valor"] == _e[5]["valor"])
    _hf = html(_ef, "NOV 2026")
    ok("o rendimento aparece como (+), e o PRONAMP diz que vai inteiro",
       "(+) Resultado financeiro — rendimento" in _hf and "falta a tabela de amortização" in _hf)
    # UM LUCRO, UMA CONTA: o resumo lê as mesmas etapas do funil.
    _c100 = cada_100(_ef)
    ok("De cada R$ 100: as seis partes somam a receita bruta inteira",
       abs(sum(v for _r_, v, _p in _c100) - _ef[0]["valor"]) < 0.02
       and abs(sum(p for _r_, _v_, p in _c100) - 100) < 0.01)
    ok("e a última parte É o lucro líquido do funil", _c100[-1][1] == _ef[5]["valor"])
    _rh = resumo_html(_ef, _info, _fin)
    ok("o cartão do lucro mostra o MESMO número do funil",
       _r(_ef[5]["valor"]) in _rh and _r(_ef[5]["valor"]) in _hf)
    _at = atencao(_ef, _info, _fin, ["folha 10/2026: KeyError"])
    ok("o que merece atenção: no máximo 4, e o PRONAMP inteiro é o primeiro",
       len(_at) <= 4 and "PRONAMP" in _at[0])
    ok("extrato não lido vira alerta, e não financeiro zero calado",
       any("Não li os Extratos" in t for t in atencao(_ef, _info, None)))
    ok("o resumo não tem linha só de espaço e nada navega (Regra 12)",
       all(l.strip() for l in _rh.split("\n")) and "<a " not in _rh and "href" not in _rh)

    # ── TORNEIRAS (18/12, fase 2a) ─────────────────────────────────────────
    # A alíquota sai da MESMA BASE das vendas, mês a mês, numa passada.
    _alq = aliquota_por_mes(_reg, _cols)
    ok("alíquota do mês = NF ÷ FAT TOTAL da BASE (out/26: 24,6 ÷ 410)",
       abs(_alq[(2026, 10)] - 24.6 / 410.0) < 1e-9 and (2026, 9) in _alq)
    _g_t = (_devolucoes, _movs_estoque)
    try:
        # Devolução na forma de `devolucoes.normalizar`; movimento na de estoque.
        globals()["_devolucoes"] = lambda: [
            {"data_solic": "2026-10-20", "data_venda": "2026-10-03", "valor": 200.0, "frete": 25.0,
             "nf_devolucao": "", "motivo": "PRODUTO DANIFICADO", "pedido": "2000014591099729",
             "produto": "Porta 2 Relógio + Jóias"}]
        globals()["_movs_estoque"] = lambda: [
            {"lote": "L1", "tipo": "quebra", "qtd": "-2", "custo_unit": "15.00",
             "quando": "12/10/2026 10:00"}]
        _tor, _tor_ant, _er_t = torneiras_do_periodo(_reg, _cols, 2026, [10], [], _fin)
    finally:
        globals()["_devolucoes"], globals()["_movs_estoque"] = _g_t
    _n = {t["n"]: t for t in _tor}
    ok("pela cadeia: imposto da devolução sem NF pela alíquota de out/26",
       abs(_n[1]["valor"] - round(200.0 * 24.6 / 410.0, 2)) < 0.005)
    ok("pela cadeia: culpa nossa é o frete, perda de estoque é a quebra a custo",
       _n[2]["valor"] == 25.0 and _n[6]["valor"] == 30.0 and not _er_t)
    ok("a torneira 7 é o MESMO juro do resultado financeiro", _n[7]["valor"] == _fin["juros"])
    _ht = torneiras_html(_tor, _tor_ant)
    ok("torneira sem fonte aparece como falta, nunca R$ 0",
       "falta fonte" in _ht and "Medir ociosidade e retrabalho" in _ht)
    ok("o informativo aparece, e o total não o soma",
       "Informativo" in _ht and "Total medido" in _ht)
    _rt = resumo_html(_ef, _info, _fin, (), _tor, _tor_ant)
    ok("o cartão 🚰 mostra o total medido", "🚰 Torneiras abertas" in _rt)
    ok("a aba de torneiras não navega e não tem linha só de espaço",
       all(l.strip() for l in _ht.split("\n")) and "<a " not in _ht)
    _g_t2 = _movs_estoque
    try:
        # As DUAS fontes trocadas: a que não muda vai ao duplo, e não à
        # planilha (checar_autoteste, 18/12).
        globals()["_movs_estoque"] = lambda: 1 / 0
        globals()["_devolucoes"] = lambda: []
        _tor2, _a2, _er2 = torneiras_do_periodo(_reg, _cols, 2026, [10], [], _fin)
    finally:
        globals()["_movs_estoque"] = _g_t2
        globals()["_devolucoes"] = _g_t[0]
    ok("Estoque que não lê: a perda é falta, e não zero, e o erro aparece",
       {t["n"]: t for t in _tor2}[6]["valor"] is None and any("Estoque" in e for e in _er2))
    # 18/12, medido: com o Controle MS fora, `devolucoes.carregar` devolveu 3
    # linhas (as do Studio) em vez do mês. As torneiras de devolução viram falta.
    import devolucoes as _dv_t
    _g_ct = _dv_t.carregar_tudo
    _g_me = _movs_estoque
    try:
        globals()["_movs_estoque"] = lambda: []
        _dv_t.carregar_tudo = lambda: ([{"data_solic": "2026-10-20", "valor": 9.0}], [],
                                       ["Não consegui ler a aba DEVOLUÇÕES 2026: x",
                                        "Mostrando o que está gravado no Studio até a planilha responder."])
        _tor3, _a3, _er3 = torneiras_do_periodo(_reg, _cols, 2026, [10], [], _fin)
    finally:
        _dv_t.carregar_tudo = _g_ct
        globals()["_movs_estoque"] = _g_me
    _n3 = {t["n"]: t for t in _tor3}
    ok("Controle MS fora: as torneiras de devolução são falta, e não a soma das linhas do Studio",
       all(_n3[k]["valor"] is None for k in (1, 2, 9)) and any("Devoluções" in e for e in _er3))

    # ── FINALIDADES NOVAS (dono, 21/12) ───────────────────────────────────
    _fin_n = financeiro([
        {"valor": -12.40, "descricao": "DEBITO AUTOMATICO BANCO", "finalidade": "JUROS E IOF"},
        {"valor": -9.73, "descricao": "IOF", "finalidade": "OUTROS"},
        {"valor": -151.19, "descricao": "OBA HORTIFRU-CT BITIRA", "finalidade": "RETIRADA DE SÓCIOS"},
        {"valor": -1605.80, "descricao": "CH COMPENSADO 001 000504", "finalidade": "CHEQUES"}])
    ok("JUROS E IOF conta pela FINALIDADE, mesmo sem a palavra na descrição; OUTROS segue no C.O.",
       _fin_n["juros"] == 12.40 and _fin_n["n_juros"] == 1)
    _e7 = montar(_v, _fx, _fin_n)
    ok("a retirada sai DEPOIS do lucro líquido: (7) Lucro que ficou na empresa",
       len(_e7) == 7 and _e7[6]["valor"] == round(_e7[5]["valor"] - 151.19, 2) and _fecha(_e7))
    ok("a retirada NÃO mexe no lucro líquido nem no «De cada R$ 100»",
       _e7[5]["valor"] == montar(_v, _fx, dict(_fin_n, retirada=0.0))[5]["valor"]
       and cada_100(_e7)[-1][1] == _e7[5]["valor"])
    ok("cheque ainda CHEQUES vira alerta de quanto falta dizer o que pagou",
       any("cheque(s)" in t and "sem dizer o que pagaram" in t for t in atencao(_e7, _info, _fin_n)))

    # ── FLUXO DE CAIXA (18/12, fase 3a) ───────────────────────────────────
    import fluxo_caixa as _fc_t
    _lfc = [{"conta": "itau-0099659-5", "data": "2026-11-03", "valor": 5000.0,
             "descricao": "PIX RECEBIDO MERCADO PAGO", "finalidade": "MERCADO LIVRE"},
            {"conta": "itau-0099275-0", "data": "2026-11-16", "valor": 88.10,
             "descricao": "PIX RECEBIDO", "finalidade": ""},
            {"conta": "itau-0099275-0", "data": "2026-11-15", "valor": -1200.0,
             "descricao": "PIX ENVIADO FORNECEDOR", "finalidade": "MERCADORIA"}]
    _hfc = fluxo_html(_fc_t.fluxo(_lfc), _ef[5]["valor"])
    ok("fluxo: o saldo que o Studio não guarda aparece como falta, e não como zero",
       "falta: nenhum saldo guardado" in _hfc and "R$ 0" not in _hfc.split("Entrou")[0])
    # 3b (25/12): com o saldo do banco, o fluxo mostra início e fim e confere
    # o banco contra o que o Studio leu. A conta é a do extrato real de dez
    # do LG: 30/11 R$ 39.580,98 e 22/12 R$ 32.582,25.
    import saldos as _sd_t
    # O início é o fim de 02/11; o fim, o de 16/11 (sem movimento depois de 15/11 no LG).
    _sdl = _sd_t._normalizar([{"conta": "itau-0099275-0", "data": "2026-11-01", "saldo": 1000.0, "fechado": "sim"},
                              {"conta": "itau-0099275-0", "data": "2026-11-16",
                               "saldo": round(1000.0 + 88.10 - 1200.0, 2), "fechado": "sim"},
                              {"conta": "itau-0099659-5", "data": "2026-11-02", "saldo": 0.0, "fechado": "sim"},
                              {"conta": "itau-0099659-5", "data": "2026-11-15", "saldo": 5000.0, "fechado": "sim"}])
    _contas_t = _fc_t.contas(_lfc)
    _sdp = _sd_t.do_periodo(_sdl, _contas_t, "2026-11-03", "2026-11-16")
    _cf = _fc_t.conferencia_saldo(_lfc, _contas_t, _sdp)
    _hs = fluxo_html(_fc_t.fluxo(_lfc), _ef[5]["valor"], _sdp, _cf)
    ok("3b: o fluxo mostra o saldo de início e de fim, e o banco bate com o lido",
       _sdp["inicio"] == 1000.0 and _sdp["fim"] == round(5000.0 + 1000.0 + 88.10 - 1200.0, 2)
       and _cf == (round(_sdp["fim"] - 1000.0, 2), round(5000.0 + 88.10 - 1200.0, 2), 0.0)
       and "✅ Saldo do banco variou" in _hs and "bate." in _hs)
    _cf2 = _fc_t.conferencia_saldo(_lfc[:2], _contas_t, _sdp)
    _hs2 = fluxo_html(_fc_t.fluxo(_lfc[:2]), _ef[5]["valor"], _sdp, _cf2)
    ok("3b: faltando lançamento, o fluxo diz a diferença e manda subir o extrato",
       _cf2[2] == -1200.0 and "diferença de − R$ 1.200" in _hs2 and "Studio não tem" in _hs2)
    _hs3 = fluxo_html(_fc_t.fluxo(_lfc), _ef[5]["valor"],
                      _sd_t.do_periodo(_sdl, _contas_t + ["inter-116183837"], "2026-11-03", "2026-11-16"), None)
    ok("3b: conta sem saldo é dita pelo nome, e o total não sai menor",
       "falta o saldo de: inter-116183837" in _hs3 and "✅" not in _hs3)
    ok("fluxo: o sem finalidade aparece em amarelo",
       "⚠️ Sem finalidade" in _hfc and "#f0c060" in _hfc)
    ok("fluxo: o lucro do lucro × caixa é o MESMO do funil", _r(_ef[5]["valor"]) in _hfc)
    ok("fluxo: nada navega e nenhuma linha só de espaço",
       all(l.strip() for l in _hfc.split("\n")) and "<a " not in _hfc)

    # ── JUSTIFICATIVA (dono, 21/12) ───────────────────────────────────────
    # As linhas na forma de `lancamentos.carregar` (13 colunas, texto; valor
    # float), passando por `lancamentos.gravar` numa aba falsa: a mesma
    # cadeia que a tela lê.
    import lancamentos as _lc_j
    class _AbaJ:
        def __init__(self):
            self.linhas = [_lc_j.COLUNAS]
        def get_all_records(self):
            return [dict(zip(self.linhas[0], l)) for l in self.linhas[1:]]
        def append_rows(self, ls, **kw):
            self.linhas += [[str(c) for c in l] for l in ls]
    _aj = _AbaJ()
    _g_aba_j = _lc_j._aba
    try:
        _lc_j._aba = lambda: _aj
        _lc_j.carregar.clear()
        _lc_j.gravar([
            {"data": "2026-12-22", "valor": -350.0, "descricao": "PIX ENVIADO FORNECEDOR",
             "finalidade": "MERCADORIA", "justificativa": "Canecas <b>R$ 3,50</b> e $ 2"},
            {"data": "2026-12-23", "valor": -180.0, "descricao": "PIX ENVIADO GRAFICA",
             "finalidade": "SERVIÇO"},
            {"data": "2026-12-23", "valor": -400.0, "descricao": "CH COMPENSADO 001 000610",
             "finalidade": "CHEQUES"},
            {"data": "2026-12-23", "valor": -500.0, "descricao": "TED MESMA TITULARIDADE",
             "finalidade": "TRANSFERENCIA ENTRE CONTAS"},
            {"data": "2026-12-23", "valor": -19.8, "descricao": "IOF ADICIONAL",
             "finalidade": "JUROS E IOF"},
            {"data": "2026-11-10", "valor": -60.0, "descricao": "POSTO SHELL",
             "finalidade": "OUTROS"}], "itau-0099275-0", "leo")
        _lc_j.carregar.clear()
        _lj = _lc_j.carregar()
    finally:
        _lc_j._aba = _g_aba_j
        _lc_j.carregar.clear()
    _hj = justificativas_html(_lj)
    ok("justificativa: a DRE detalhada mostra o que é, escapado (tag e $)",
       "Canecas &lt;b&gt;R&#36; 3,50&lt;/b&gt; e &#36; 2" in _hj and "<b>R$" not in _hj)
    # 25/12: só onde pesa na DRE — o juro/IOF (fora do operacional) não pede.
    ok("justificativa: a que falta aparece com ⚠️ e a contagem (o serviço e o cheque; o IOF não)",
       "⚠️ falta justificar: 2 saída(s)" in _hj and _hj.count("⚠️ falta justificar</span>") == 2
       and "IOF ADICIONAL" not in _hj)
    ok("justificativa: a transferência (isenta) e o passado (antes de 22/12) ficam fora",
       "TED MESMA" not in _hj and "POSTO SHELL" not in _hj)
    ok("justificativa: a DRE detalhada leva o bloco quando recebe os lançamentos",
       "O QUE É CADA GASTO" in html(_ef, "DEZ 2026", lancs=_lj)
       and "O QUE É CADA GASTO" not in html(_ef, "DEZ 2026"))
    _hfj = fluxo_html(_fc_t.fluxo(_lj), _ef[5]["valor"])
    ok("justificativa: o fluxo de caixa mostra o que é cada saída",
       "Canecas &lt;b&gt;" in _hfj and "⚠️ falta justificar" in _hfj)
    _fin_j = financeiro(_lj)
    _g_tj = (_devolucoes, _movs_estoque)
    try:
        globals()["_devolucoes"] = lambda: []
        globals()["_movs_estoque"] = lambda: []
        _tj, _, _ = torneiras_do_periodo(_reg, _cols, 2026, [12], [], _fin_j)
    finally:
        globals()["_devolucoes"], globals()["_movs_estoque"] = _g_tj
    _htj = torneiras_html(_tj)
    ok("justificativa: a torneira de juros lista as linhas do extrato (o juro não pede justificativa)",
       "IOF ADICIONAL" in _htj and "⚠️ falta justificar" not in _htj
       and all(l.strip() for l in _htj.split("\n")))

    # ── 2b (25/12): OCIOSIDADE E RETRABALHO, pela cadeia ──────────────────
    # O `d` sai de `placar_core.contar_cartoes` (o miolo do `_processar`) com
    # cartões nas duas colunas de correção e um de edição; o valor da hora,
    # de `folha_mes` com o período de verdade de dezembro.
    import placar_core as _pc_t
    import folha_mes as _fm_t
    import torneiras as _tn_t
    import colunas_config as _cc_t
    _g_cc_t = _cc_t.carregar
    _cc_t.carregar = lambda *a, **k: {}          # a configuração editada na planilha
    _g_mb_t = dict(_pc_t.MEMBROS_ATIVOS)
    _pc_t.MEMBROS_ATIVOS.clear()
    _pc_t.MEMBROS_ATIVOS.update({"nicollas1": "Nicollas", "beatriz51": "Beatriz"})
    try:
        _cd = lambda i, l, u: {"id": i, "idList": l, "idMembers": [u], "dueComplete": True,
                               "name": i, "labels": [], "idLabels": [], "customFieldItems": [],
                               "dateLastActivity": "2026-12-10T10:00:00.000Z"}
        _d_t = _pc_t.contar_cartoes(
            {"LR": "CORREÇÕES/RETRABALHOS: 0 PONTOS", "LF": "CORREÇÃO DE FOTOS: 0 PONTOS",
             "LE": "EDIÇÃO"},
            [_cd("r1", "LR", "nicollas1"), _cd("f1", "LF", "beatriz51"), _cd("e1", "LE", "nicollas1")],
            {"nicollas1": "Nicollas", "beatriz51": "Beatriz"}, "idp", "idt", "idi", None,
            tempos={"r1": {"total": 120.0, "por_membro": {"nicollas1": 120.0}},
                    "f1": {"total": 60.0, "por_membro": {"beatriz51": 60.0}},
                    "e1": {"total": 300.0, "por_membro": {"nicollas1": 300.0}}},
            conclusoes={}, janela_ini=None, entradas={},
            prioridade_de=lambda nl: 5, regra_placar=False)
    finally:
        _pc_t.MEMBROS_ATIVOS.clear()
        _pc_t.MEMBROS_ATIVOS.update(_g_mb_t)
        _cc_t.carregar = _g_cc_t
    _ym = (2026, 12)
    _vh_n = _fm_t.valor_da_hora(2200.0, _fm_t.horas_do_periodo(2026, 12))
    _t3, _t4 = _tn_t.trabalho([(_ym, _d_t)], {_ym: {"nicollas1": 90.0, "beatriz51": 30.0}},
                              {_ym: {"nicollas1": _vh_n, "beatriz51": 0.0}},
                              lambda c: _pc_t.coluna_em(c, _tn_t.COLUNAS_RETRABALHO))
    ok("2b: ociosidade acima da folga × valor da hora do holerite (90 min do Nicollas)",
       _t3["valor"] == round(90 / 60 * _vh_n, 2) and set(_t3["detalhe"]) == {"nicollas1"})
    ok("2b: retrabalho = só as colunas de correção (120 min), e não a EDIÇÃO",
       _t4["valor"] == round(120 / 60 * _vh_n, 2)
       and list(_t4["detalhe"]) == ["CORREÇÕES/RETRABALHOS: 0 PONTOS · nicollas1"])
    _t4b = _tn_t.trabalho([(_ym, _d_t)], {}, {_ym: {"nicollas1": _vh_n, "beatriz51": _vh_n}},
                          lambda c: _pc_t.coluna_em(c, _tn_t.COLUNAS_RETRABALHO))[1]
    ok("2b: a CORREÇÃO DE FOTOS também é retrabalho, em linha própria",
       sorted(_t4b["detalhe"]) == ["CORREÇÃO DE FOTOS: 0 PONTOS · beatriz51",
                                   "CORREÇÕES/RETRABALHOS: 0 PONTOS · nicollas1"]
       and _t4b["valor"] == round(round(120 / 60 * _vh_n, 2) + round(60 / 60 * _vh_n, 2), 2))
    ok("2b: quem está sem salário fica fora da soma e é dito pelo nome",
       "beatriz51" in _t3["falta"] and "beatriz51" in _t4["falta"])
    ok("2b: o valor da hora é o do holerite (salário ÷ horas do período 30→29)",
       abs(_vh_n - 2200.0 / (_fm_t.horas_do_periodo(2026, 12) / 60)) < 1e-9
       and _fm_t.apurar(2200.0, 0, 0, 0, horas_do_mes_min=_fm_t.horas_do_periodo(2026, 12))["valor_hora"]
       == round(_vh_n, 4))
    _lista_t = _tn_t.montar([], {(2026, 12)}, {}, [], 19.8)
    _com_t = _tn_t.com_trabalho(_lista_t, (_t3, _t4))
    ok("2b: medidas entram no lugar da falta, maior primeiro, e a lista do cache não muda",
       [t["n"] for t in _com_t if t["valor"] is not None][:2] == sorted(
           [3, 4, 7], key=lambda n: -{3: _t3["valor"], 4: _t4["valor"], 7: 19.8}[n])[:2]
       and next(t for t in _lista_t if t["n"] == 3)["valor"] is None)
    _ht_t = torneiras_html(_com_t)
    ok("2b: a aba mostra o valor e quem ficou de fora; antes do clique, o convite",
       _r(_t3["valor"]) in _ht_t and "sem salário cadastrado" in _ht_t
       and _tn_t.NO_CLIQUE in torneiras_html(_lista_t))
    # A LEITURA NO CLIQUE, com as fontes trocadas por duplos: a ligação entre
    # o board, o ponto, a folha e a conta (chaves e formatos).
    import analise_metas as _am_t
    import metas_config as _mc_t
    import relogio_ponto as _rp_t
    _g2 = (_pc_t._buscar_board, _pc_t._processar, _rp_t.get_ociosidade_mes,
           _fm_t.salarios_do_mes, _mc_t.carregar_config)
    try:
        _pc_t._buscar_board = lambda: ({"x": "y"}, [], {}, "p", "t", "i")
        _pc_t._processar = lambda *a, **k: _d_t
        _rp_t.get_ociosidade_mes = lambda a, m, tc, iv: {"nicollas1": {"ociosidade_min": 90.0},
                                                        "beatriz51": {"ociosidade_min": 0.0}}
        _fm_t.salarios_do_mes = lambda a, m: {"nicollas1": 2200.0}
        _mc_t.carregar_config = lambda a, m: {"jornada_diaria_min": 480}
        trabalho_do_periodo.clear()
        _w3, _w4 = trabalho_do_periodo(((2026, 12),))
    finally:
        (_pc_t._buscar_board, _pc_t._processar, _rp_t.get_ociosidade_mes,
         _fm_t.salarios_do_mes, _mc_t.carregar_config) = _g2
        trabalho_do_periodo.clear()
    ok("2b: a leitura no clique chega ao mesmo número da conta pura",
       (_w3["valor"], _w4["valor"]) == (_t3["valor"], _t4["valor"]))

    # ── FASE 4 (25/12): A TABELA E OS MESES LADO A LADO ──────────────────
    # Pelas MESMAS vendas da BASE (`_reg`: set/2026 e out/2026), pela mesma
    # `vendas` e a mesma `montar`: um lucro, uma conta.
    _fx0 = {"folha": 100.0, "custo_fixo": 30.0, "assinaturas": 10.0, "nao_operacional": 20.0}
    _e_set = montar(vendas(_reg, _cols, 2026, [9])[0], _fx0)
    _e_out = montar(vendas(_reg, _cols, 2026, [10])[0], _fx0)
    _e_per = montar(vendas(_reg, _cols, 2026, [9, 10])[0], {k: 2 * v for k, v in _fx0.items()})
    _ln = linhas(_e_out)
    ok("fase 4: as linhas da Tabela são as do funil, na ordem, e fecham etapa a etapa",
       [v for t, _r_, v in _ln if t == "etapa"] == [e["valor"] for e in _e_out]
       and all(abs(_ln[i][2] - (_ln[j][2] - sum(v for t, _r_, v in _ln[j + 1:i]))) < 0.005
               for j, i in zip([k for k, x in enumerate(_ln) if x[0] == "etapa"][:-1],
                               [k for k, x in enumerate(_ln) if x[0] == "etapa"][1:])))
    _tb = tabela_html(_e_out)
    ok("fase 4: sem fonte, previsto e ano anterior são «—» com o motivo, nunca R$ 0",
       FALTA_PREVISTO in _tb and FALTA_ANTERIOR in _tb and _tb.count(">—<") >= 4 * len(_ln))
    _v_out = vendas(_reg, _cols, 2026, [10])[0]
    _e_meio = montar({k: (v / 2 if isinstance(v, (int, float)) else v) for k, v in _v_out.items()},
                     {k: v / 2 for k, v in _fx0.items()})
    _tb2 = tabela_html(_e_out, anterior=_e_meio)
    _lin_tb2 = {r.split("</td>")[0].split(">")[-1]: r for r in _tb2.split("<tr")[1:]}
    _cmv = next(v for k, v in _lin_tb2.items() if k.startswith("(−) CMV"))
    _rb = next(v for k, v in _lin_tb2.items() if k == "(1) Receita bruta")
    ok("fase 4: com o ano anterior, o CMV que subiu é vermelho e a receita que subiu é verde",
       "#e57373" in _cmv and "#7cc68a" not in _cmv and "#7cc68a" in _rb and "#e57373" not in _rb
       and FALTA_ANTERIOR not in _tb2)
    _mm = mes_a_mes_html([("Set/26", _e_set), ("Out/26", _e_out)])
    _tot_ll = _e_per[5]["valor"]
    ok("fase 4: o total do mês a mês é a DRE do período inteiro (lucro líquido igual)",
       abs(_e_set[5]["valor"] + _e_out[5]["valor"] - _tot_ll) < 0.005 and _r(_tot_ll) in _mm
       and "Set/26" in _mm and "Out/26" in _mm and "Total" in _mm)
    _e_rend = montar(vendas(_reg, _cols, 2026, [10])[0], _fx0, {"rendimento": 5.0, "juros": 0.0})
    ok("fase 4: o rendimento SOMA — «(+)» na Tabela e no Mês a mês",
       "(+) Resultado financeiro — rendimento" in mes_a_mes_html([("Out/26", _e_rend)])
       and "(+) Resultado financeiro — rendimento" in tabela_html(_e_rend))
    ok("fase 4: as telas novas não navegam e não têm linha só de espaço",
       all(l.strip() for l in (_tb + _mm).split("\n")) and "<a " not in _tb + _mm)

    # A RÉGUA DA META, pela cadeia: `visao_faturamento.consolidado` e
    # `metas_da_dinamica` sobre linhas e células no formato da planilha.
    from datetime import date as _dt4
    _plan4 = {"consolidado": [{"FAT": "OUT", "2025": 300.0, "2025_2": 10},
                              {"FAT": "NOV", "2025": 260952.0, "2025_2": 900}],
              "dinamica": [(1, 2, 2026), (1, 11, "META 2026"), (1, 12, 2700000)]
              + [(3 + q, 16, f"{q + 1}º Trimestre") for q in range(4)]
              + [(3 + q, 18, 600000.0 + q * 30000) for q in range(4)]
              + [(10 + q, 16, f"{q + 1}º Trimestre") for q in range(4)]
              + [(10 + q, 18, 9000.0) for q in range(4)]}
    _v_out4 = vendas(_reg, _cols, 2026, [10])[0]
    _rc = comparacao_receita(_v_out4, _plan4, 2026, [10], _dt4(2026, 12, 23))
    ok("fase 4: a régua compara o FAT − DEV com a meta do mês (trimestre ÷ 3) e com 2025",
       _rc["real"] == _r2(_v_out4["fat"] - _v_out4["dev"]) and _rc["meta"] == _r2(690000.0 / 3)
       and _rc["anterior"] == 300.0 and not _rc["notas"])
    import financeiro_historico as _fh4
    _rc_ab = comparacao_receita(_v_out4, _plan4, 2026, [11], _dt4(2026, 11, 15))
    ok("fase 4: mês aberto — meta e 2025 só até o dia, pela curva do mês, e a nota diz",
       _rc_ab["meta"] == _r2(690000.0 / 3 * _fh4.fracao_ate_o_dia(15))
       and _rc_ab["anterior"] == _r2(260952.0 * _fh4.fracao_ate_o_dia(15))
       and any("até o dia 15" in n for n in _rc_ab["notas"]))
    _rc_sem = comparacao_receita(_v_out4, {"consolidado": [], "dinamica": []}, 2026, [10], _dt4(2026, 12, 23))
    ok("fase 4: sem meta e sem 2025 é «—» com o motivo, e não zero",
       _rc_sem["meta"] is None and _rc_sem["anterior"] is None and len(_rc_sem["notas"]) == 2)
    _tb4 = tabela_html(_e_out, receita=_rc)
    _lin_r = next(r for r in _tb4.split("<tr")[1:] if "régua da meta" in r)
    ok("fase 4: a régua é uma linha à parte, logo abaixo da Receita bruta, fora das somas",
       _tb4.index("(1) Receita bruta") < _tb4.index("régua da meta") < _tb4.index("Devoluções")
       and _r(_rc["meta"]) in _lin_r and "#e57373" in _lin_r
       and [v for t, _r_, v in linhas(_e_out) if t == "etapa"] == [e["valor"] for e in _e_out])

    print(f"\nfalhas: {falhas}")
    raise SystemExit(1 if falhas else 0)
