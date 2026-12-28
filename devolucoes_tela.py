"""devolucoes_tela.py — a tela de devoluções, no layout aprovado em 23/09.

QUATRO BLOCOS, NA ORDEM DA PERGUNTA
    1. em aberto        o que ainda me deve resposta — fica no topo
    2. o mês            quanto, quanto voltou do que vendi, por que
    3. nova devolução    digita o pedido, o resto vem da BASE DE VENDAS
    4. o mês, editável   tudo que foi preenchido à mão se corrige aqui

A LISTA DE ITENS É O CORAÇÃO DO CADASTRO
Uma venda com dois produtos gera UMA devolução. Por isso o pedido abre a lista
dos itens com uma caixa para marcar, e Produto, SKU, Quantidade e Valor são a
soma do que ficou marcado. Uma linha por produto era o que a planilha fazia, e
foi o que fez o dono escrever "MEIÃO" para dois meiões.

O QUE ESTA TELA NÃO FAZ
Não zera valor por causa da situação. RECORRIDO quer dizer que a plataforma
reembolsou — às vezes parcialmente —, e quem apaga o valor é ele. Automatizar
isso acertaria na maioria e erraria calado no resto.
"""

from datetime import date, datetime

import streamlit as st


def _brl(v):
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(
        ".", ",").replace("X", ".")


def _md(v):
    """Cifrão escapado — o markdown do Streamlit lê `$…$` como LaTeX."""
    return _brl(v).replace("R$", "R\\$")


MESES_PT = ("janeiro", "fevereiro", "março", "abril", "maio", "junho",
            "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")


def _rotulo_mes(m):
    try:
        return f"{MESES_PT[int(m[5:7]) - 1]}/{m[:4]}"
    except Exception:
        return m


def pagina(usuario_logado=None):
    import devolucoes as _dv

    st.markdown("#### 🔄 Devoluções")
    # A planilha é a dona (dono, 09/10): o Studio lê a aba DEVOLUÇÕES 2026 do
    # Controle MS e guarda só o acompanhamento — Status e ✅ Resolvido.
    linhas, so_no_studio, avisos = _dv.carregar_tudo()
    for a in avisos:
        st.warning(a) if (a.startswith("⚠️") or "Não consegui" in a
                          or "Mostrando" in a) else st.caption(f"· {a}")

    _em_aberto(_dv, linhas, usuario_logado)
    st.markdown("---")
    if not linhas:
        st.info("Nenhuma devolução na aba DEVOLUÇÕES 2026 do Controle MS.")
        return
    mes = _o_mes(_dv, linhas)
    st.markdown("---")
    _tabela(_dv, linhas, mes)
    if so_no_studio:
        with st.expander(f"🔎 {len(so_no_studio)} devolução(ões) só no Studio "
                         "— não estão na planilha e ficam fora da conta"):
            st.dataframe(
                [{TITULOS[c]: (_dv.data_br(l.get(c)) if c in ("data_solic",
                                                              "conferencia")
                               else l.get(c, ""))
                  for c in CAMPOS_TABELA} for l in so_no_studio],
                hide_index=True, use_container_width=True)


# ── 1. Em aberto ────────────────────────────────────────────────────────────

def _resolver(a, usuario_logado):
    import devolucoes as _dv
    ok, msg = _dv.acompanhar(a, {"resolvido": "TRUE"}, usuario_logado or "")
    if not ok:
        st.session_state[f"dv_ok_erro_{a['id']}"] = msg


def _em_aberto(_dv, linhas, usuario_logado):
    abertos = _dv.em_aberto(linhas)
    st.markdown("##### ⚠️ Em aberto")
    if not abertos:
        st.caption("Nada em aberto." if linhas else
                   "Nenhuma devolução cadastrada ainda.")
        return
    total = round(sum(_dv.num(a.get("valor")) for a in abertos), 2)
    st.metric("Em aberto", _brl(total), help=f"{len(abertos)} devolução(ões).")

    for a in abertos:
        c1, c2 = st.columns([6, 1])
        with c1:
            venda = f" · venda {a['pedido']}" if a.get("pedido") else ""
            st.markdown(
                f"**{_dv.data_br(a.get('data_solic'))}** · {a.get('produto')} "
                f"· {_md(a.get('valor'))} · *{a.get('situacao')}*{venda}")
            novo = st.text_input(
                "Status", value=a.get("status", ""), key=f"dv_st_{a['id']}",
                label_visibility="collapsed",
                placeholder="ex.: Recorrer — aguardando resposta da plataforma")
            if novo != a.get("status", ""):
                ok, msg = _dv.acompanhar(a, {"status": novo},
                                         usuario_logado or "")
                if not ok:
                    st.error(msg)
        with c2:
            # Callback (varredura de 13/11): grava antes da passada, e a
            # devolução já sai da lista — sem desenhar a tela duas vezes.
            st.button("✅ Resolvido", key=f"dv_ok_{a['id']}", use_container_width=True,
                      on_click=_resolver, args=(a, usuario_logado))
            _erro = st.session_state.pop(f"dv_ok_erro_{a['id']}", None)
            if _erro:
                st.error(_erro)


# ── 2. O mês ────────────────────────────────────────────────────────────────

def _o_mes(_dv, linhas):
    meses = _dv.meses(linhas)
    c1, _ = st.columns([1, 3])
    mes = c1.selectbox("Mês", meses, format_func=_rotulo_mes, key="dv_mes")
    doMes = _dv.do_mes(linhas, mes)
    r = _dv.resumo(doMes)

    m = st.columns(5)
    m[0].metric("Devoluções", r["n"])
    m[1].metric("Valor devolvido", _brl(r["valor"]))
    m[2].metric("Frete pago", _brl(r["frete"]),
                help="Frete só aparece quando a devolução foi culpa nossa — "
                     "produto errado, cor errada, defeito, quebrado.")
    m[3].metric("Tícket médio", _brl(r["ticket_medio"]),
                help="(valor das vendas + frete) ÷ quantidade de devoluções.")
    m[4].metric("Culpa nossa", f"{r['culpa_nossa']} de {r['n']}",
                help="Medido pelo frete: com valor = culpa nossa; sem = não foi.")

    if r["sem_nf"]:
        st.warning(
            f"**{len(r['sem_nf'])} devolução(ões) sem NF de devolução.** Sem "
            "cancelar a NF de venda ou emitir a de devolução, paga-se imposto "
            "sobre produto que voltou. Pedidos: "
            + ", ".join(x.get("pedido", "—") for x in r["sem_nf"][:6])
            + ("…" if len(r["sem_nf"]) > 6 else ""))

    _quanto_voltou(_dv, linhas, mes)
    _motivos(_dv, doMes, linhas, mes)
    return mes


def _quanto_voltou(_dv, linhas, mes):
    """A % sobre o faturado, do mês e do ano — a conta que o dono pediu."""
    st.markdown("##### Quanto do que vendi virou devolução")
    try:
        import base_vendas as _bv
        mapa, erro = _bv.somas_por_mes()
    except Exception as e:
        mapa, erro = {}, str(e)[:120]
    if erro or not mapa:
        st.caption("Sem a BASE DE VENDAS não dá para saber o faturado do mês, "
                   "e sem ele não há percentual." + (f" ({erro})" if erro else ""))
        return

    def faturado(chave):
        return (mapa.get(chave) or {}).get("faturamento", 0.0)

    ano, m = int(mes[:4]), int(mes[5:7])
    por_venda = _dv.por_mes_da_venda(linhas)
    fat_mes = faturado((ano, m))
    dev_mes = por_venda.get(mes, 0.0)
    fat_ano = sum(v.get("faturamento", 0.0) for k, v in mapa.items()
                  if k[0] == ano)
    dev_ano = sum(v for k, v in por_venda.items() if k[:4] == str(ano))

    g = st.columns(4)
    g[0].metric("Faturado no mês", _brl(fat_mes))
    g[1].metric("Voltou desse faturamento", _brl(dev_mes),
                help="Devoluções das vendas DESTE mês — é por isso que a data "
                     "da venda vem preenchida automaticamente.")
    p_mes = _dv.pct_do_faturado(dev_mes, fat_mes)
    p_ano = _dv.pct_do_faturado(dev_ano, fat_ano)
    g[2].metric("% do mês", "—" if p_mes is None
                else f"{p_mes:.2f}%".replace(".", ","))
    g[3].metric(f"% no ano ({ano})", "—" if p_ano is None
                else f"{p_ano:.2f}%".replace(".", ","),
                help=f"Proporcional ao já faturado: {_brl(dev_ano)} de "
                     f"{_brl(fat_ano)}. O ano não está fechado — é acumulado, "
                     "não projeção.")
    st.caption(
        "A conta é **devoluções ÷ faturado**, sem somar as devoluções de "
        "volta: na BASE DE VENDAS a coluna FAT TOTAL **já inclui** a venda "
        "devolvida. Somar de novo contaria a mesma venda duas vezes.")


def _motivos(_dv, doMes, linhas, mes):
    st.markdown("##### Top 5 motivos")
    t1, t2 = st.columns(2)
    with t1:
        st.markdown(f"**No mês ({_rotulo_mes(mes)})**")
        st.dataframe(
            [{"Motivo": m, "Qtd": n, "Valor": _brl(v),
              "% do mês": f"{p:.1f}%".replace(".", ",")}
             for m, n, v, p in _dv.top_motivos(doMes)],
            hide_index=True, use_container_width=True)
    with t2:
        st.markdown("**No período todo**")
        st.dataframe(
            [{"Motivo": m, "Qtd": n, "Valor": _brl(v),
              "% do período": f"{p:.1f}%".replace(".", ",")}
             for m, n, v, p in _dv.top_motivos(linhas)],
            hide_index=True, use_container_width=True)
    st.caption(
        "Motivo que **não custa frete** não é falha nossa — é o canal. O que "
        "custa é produto danificado e produto errado, e esses apontam para "
        "embalagem e separação, não para o cliente.")


# ── 3. O mês, como está na planilha ──────────────────────────────────────────────────────

CAMPOS_TABELA = ("data_solic", "pedido", "envios", "usuario", "nome", "sku",
                 "produto", "quantidade", "valor", "frete", "motivo", "conta",
                 "conferencia", "situacao", "nf_devolucao", "status")

TITULOS = {"data_solic": "Data solic.", "pedido": "Pedido", "envios": "Envios",
           "usuario": "Usuário", "nome": "Nome", "sku": "SKU",
           "produto": "Produto", "quantidade": "Qtd", "valor": "Valor",
           "frete": "Frete", "motivo": "Motivo", "conta": "Conta",
           "conferencia": "Conferência", "situacao": "Situação",
           "nf_devolucao": "NF dev.", "status": "Status"}


NUMEROS_TABELA = ("quantidade", "valor", "frete")


def linhas_da_tabela(_dv, doMes):
    """As linhas do `st.dataframe` do mês. Pura.

    CADA COLUNA COM UM TIPO SÓ (28/12): o pyarrow recusa coluna que mistura
    número e texto («ArrowTypeError: Expected bytes, got a 'int' object —
    column NF dev.», log de produção). Número é número (Qtd, Valor, Frete, as
    colunas com formato de R$); o resto é texto, venha a linha de onde vier.
    """
    DATAS = ("data_solic", "conferencia")
    fora = []
    for l in doMes:
        r = {}
        for c in CAMPOS_TABELA:
            v = l.get(c, "")
            if c in DATAS:
                r[TITULOS[c]] = _dv.data_br(v)
            elif c in NUMEROS_TABELA:
                r[TITULOS[c]] = _dv.num(v)
            else:
                r[TITULOS[c]] = "" if v is None else str(v)
        fora.append(r)
    return fora


def _tabela(_dv, linhas, mes):
    """As devoluções do mês, só para ler: quem edita é a planilha."""
    doMes = _dv.do_mes(linhas, mes)
    st.markdown(f"##### As devoluções de {_rotulo_mes(mes)}")
    st.dataframe(
        linhas_da_tabela(_dv, doMes),
        hide_index=True, use_container_width=True,
        column_config={
            "Valor": st.column_config.NumberColumn(format="R$ %.2f"),
            "Frete": st.column_config.NumberColumn(format="R$ %.2f")})


if __name__ == "__main__":
    # A TABELA DO MÊS NÃO CAI COM NÚMERO NA COLUNA DE TEXTO (28/12), pela
    # cadeia: a aba do Studio crua (get_all_records devolve int) → carregar →
    # do_mes → linhas_da_tabela → o MESMO pyarrow que o st.dataframe usa.
    import sys
    import pandas as _pd
    import pyarrow as _pa
    import devolucoes as _dv
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    class _AbaCrua:
        def get_all_records(self):
            return [
                {**{c: "" for c in _dv.COLUNAS}, "id": "d1", "data_solic": "2026-12-10", "pedido": 2000012345678,
                 "nf_devolucao": 4521, "sku": 3500, "produto": "Porta 2 Relógio + Jóias", "quantidade": 1,
                 "valor": 59.9, "frete": "", "status": 7, "envios": 12},
                {**{c: "" for c in _dv.COLUNAS}, "id": "d2", "data_solic": "2026-12-11", "pedido": "MLB-99",
                 "nf_devolucao": "NF 0012", "sku": "MS-3500", "produto": "Caneca (P) + tampa?",
                 "quantidade": "2", "valor": "12,50", "frete": "8,90", "status": "Aberta"}]
    _o = (_dv._aba, _dv.do_controle_ms)
    try:
        _dv._aba = lambda: _AbaCrua()
        _dv.do_controle_ms = lambda limite=None: ([], ["Não consegui ler «X»: fora do ar"])
        _dv.carregar_tudo.clear()
        _linhas = _dv.carregar_tudo()[0]
    finally:
        _dv._aba, _dv.do_controle_ms = _o
        _dv.carregar_tudo.clear()
    _tab = linhas_da_tabela(_dv, _dv.do_mes(_linhas, "2026-12"))
    try:
        _pa.Table.from_pandas(_pd.DataFrame(_tab))
        _arrow, _erro = True, ""
    except Exception as e:
        _arrow, _erro = False, f"{type(e).__name__}: {e}"
    ok(f"tabela do mês: NF, pedido e SKU numéricos ao lado de texto não derrubam o pyarrow {_erro}",
       _arrow and len(_tab) == 2)
    ok("tabela do mês: texto é texto, número é número (NF 4521 → '4521'; Valor 12,50 → 12.5)",
       _tab[0]["NF dev."] == "4521" and _tab[0]["Pedido"] == "2000012345678" and _tab[1]["Valor"] == 12.5
       and _tab[1]["Qtd"] == 2.0 and _tab[1]["Produto"] == "Caneca (P) + tampa?")
    # CADA DEFESA SOZINHA (regra 4): a leitura normaliza, e a tabela aguenta
    # até a linha CRUA — tirar uma delas tem de aparecer aqui.
    ok("leitura do Studio: NF, pedido, SKU, envios e status chegam como TEXTO",
       all(isinstance(l[c], str) for l in _linhas
           for c in ("nf_devolucao", "pedido", "sku", "envios", "status")))
    _crua = [dict(r) for r in _AbaCrua().get_all_records()]
    try:
        _pa.Table.from_pandas(_pd.DataFrame(linhas_da_tabela(_dv, _crua)))
        _arrow_cru = True
    except Exception:
        _arrow_cru = False
    ok("tabela do mês: até a linha CRUA (int ao lado de texto) passa no pyarrow", _arrow_cru)
    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
