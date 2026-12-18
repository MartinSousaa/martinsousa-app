"""vendas_base_tela.py — «🧾 Vendas → BASE», no Operacional. ETAPA 1: medir.

Dono, 01/12: o Studio vai preencher a BASE DE VENDAS 2026 a partir do ML, da
Shopee e do Bling (Shein e TikTok). Antes de gravar uma linha, esta tela lê um
dia que JÁ está na BASE e compara pedido a pedido com o que a equipe digitou
(`vendas_plataformas.comparar`). Nada é gravado na planilha daqui.

Rede só no clique. Tokens e credenciais são buscados na thread da tela; as
threads só fazem rede e não tocam session_state.
"""

import json
from datetime import timedelta

import streamlit as st

import vendas_plataformas as V

# Dado de comprador não vai para o arquivo de diagnóstico.
_PESSOAIS = ("buyer", "receiver", "recipient", "address", "billing",
             "phone", "email", "cpf", "document")


def sem_pessoais(dado):
    """Tira do dado toda chave de comprador/endereço. Pura."""
    if isinstance(dado, dict):
        return {k: ("<retirado>" if any(p in str(k).lower() for p in _PESSOAIS)
                    else sem_pessoais(v)) for k, v in dado.items()}
    if isinstance(dado, list):
        return [sem_pessoais(v) for v in dado]
    return dado


def ler_dia(dia):
    """{"linhas": [...], "fontes": {plataforma: erro|""}, "amostras": {...}}.

    Lê as 6 contas de ML e Shopee em paralelo e o Bling na thread da tela.
    """
    from concurrent.futures import ThreadPoolExecutor
    import bling_api as B
    import ml_api as M
    import shopee_api as S

    fontes, amostras, linhas = {}, {}, []
    tarefas = []
    est_ml = M.estados() if M.configurado() else {}
    for c in M.CONTAS:
        nome = V.PLATAFORMA_ML[c]
        tok, erro = M.token(c) if M.configurado() else ("", "ML sem credenciais")
        uid = str((est_ml.get(c) or {}).get("user_id") or "")
        if erro or not uid:
            fontes[nome] = erro or "conta sem user_id"
            continue
        tarefas.append(("ml", c, (tok, uid)))
    for l in S.LOJAS:
        nome = V.PLATAFORMA_SHOPEE[l]
        cred, erro = S.credencial_da_loja(l) if S.configurado(l) else (None, S.FALTA_CREDENCIAL)
        if erro:
            fontes[nome] = erro
            continue
        tarefas.append(("shp", l, cred))

    def _uma(t):
        tipo, conta, dado = t
        if tipo == "ml":
            tok, uid = dado
            return t, V.ler_ml(conta, tok, uid, dia, M.requisitar)
        return t, V.ler_shopee(dado, dia, S.chamar)

    with ThreadPoolExecutor(max_workers=6) as ex:
        futuros = ex.map(_uma, tarefas)
        # O Bling roda aqui enquanto as threads leem ML e Shopee.
        for conta in B.CONTAS:
            rotulos = "/".join(V.PLATAFORMA_BLING[conta].values())
            if not B.configurada(conta):
                fontes[rotulos] = "Bling não autorizado"
                continue
            canais, e1 = B.canais_de_venda(conta)
            sits, _e2 = B.situacoes_de_pedidos(conta)
            r = V.ler_bling(conta, dia, B.get, canais)
            erro = r["erro"] or e1
            for nome in V.PLATAFORMA_BLING[conta].values():
                fontes[nome] = erro
            amostras[f"bling_{conta}"] = r["amostra"]
            linhas += V.linhas_bling(conta, r["detalhes"], canais, sits)
        for (tipo, conta, dado), r in futuros:
            if tipo == "ml":
                nome = V.PLATAFORMA_ML[conta]
                linhas += V.linhas_ml(conta, r["pedidos"], r["envios"], dado[1])
            else:
                nome = V.PLATAFORMA_SHOPEE[conta]
                linhas += V.linhas_shopee(conta, r["detalhes"], r["escrows"])
            fontes[nome] = r["erro"]
            amostras[nome] = r["amostra"]
    return {"linhas": linhas, "fontes": fontes, "amostras": amostras}


def _tabela_colunas(por_coluna):
    return [{"Coluna": V.ROTULO[c], "Batem": v["batem"], "Diferem": v["diferem"],
             "Sem leitura": v["sem_leitura"]} for c, v in por_coluna.items()]


# ── Gravar na BASE (dono, 15/12 e 18/12) ─────────────────────────────────────
MODOS = ("Gravar na BASE", "Comparar um dia")


def _ao_ler():
    import base_vendas_gravar as G
    import controle_ms as CMS
    ss = st.session_state
    ini = None if ss.get("vbg_auto", True) else ss.get("vbg_ini")
    G.iniciar("ler", G.ler_periodo, CMS.link_configurado(), ini, ss.get("vbg_fim"))


def _ao_gravar(ultimo_dia):
    import base_vendas_gravar as G
    import controle_ms as CMS
    res = G.estado()["resultado"]
    if res:
        G.iniciar("gravar", G.gravar, CMS.link_configurado(), res, ultimo_dia)


def _andamento(vivo=False):
    """Fragmento com run_every só enquanto a thread roda; ao terminar, UMA
    passada da página mostra o resultado e tira o pulso."""
    import base_vendas_gravar as G
    e = G.estado()
    if e["rodando"]:
        txt = f"⏳ {e['etapa'] or 'começando'}"
        if e["total"]:
            txt += f" — {e['feitos']} de {e['total']}"
        st.progress(e["feitos"] / max(e["total"], 1), text=txt)
    if vivo and not e["rodando"]:
        st.rerun(scope="app")              # terminou: a página mostra o resultado


def _lista(titulo, linhas, campos=("data", "plataforma", "pedido", "produto", "total")):
    if not linhas:
        return
    with st.expander(f"{titulo} ({len(linhas)})"):
        st.dataframe([{c: l.get(c) for c in campos} for l in linhas[:500]],
                     hide_index=True, use_container_width=True)


def _gravar_na_base():
    import base_vendas_gravar as G
    import excel_ms as _xm
    import controle_ms as CMS
    import placar_core as _pc
    falta = _xm.configurado()
    if falta:
        st.error(falta)
        return
    if not _xm.eh_da_empresa(CMS.link_configurado()):
        st.error("O `CONTROLE_MS_URL` do Railway não é o link do OneDrive da empresa: "
                 "a Graph não alcança a BASE para gravar.")
        return
    st.caption("Lê as vendas das plataformas no período, mostra a prévia e só grava "
               "pelo botão — embaixo do último pedido da BASE, com as fórmulas da "
               "última linha. Pedido que já está na BASE não entra de novo.")
    ontem = _pc.agora_br().date() - timedelta(days=1)
    c1, c2, c3 = st.columns([2, 2, 2])
    c1.checkbox("Começar no último dia que está na BASE", value=True, key="vbg_auto",
                help="O último dia é relido: se a equipe digitou só parte dele, o resto entra.")
    c2.date_input("Início", value=ontem, max_value=ontem, format="DD/MM/YYYY",
                  key="vbg_ini", disabled=st.session_state.get("vbg_auto", True))
    c3.date_input("Fim", value=ontem, max_value=ontem, format="DD/MM/YYYY", key="vbg_fim")
    e = G.estado()
    st.button("🔎 Ler as vendas e montar a prévia", key="vbg_ler", on_click=_ao_ler,
              disabled=e["rodando"], help="Cerca de 1 a 2 minutos por dia, em segundo plano.")
    vivo = bool(e["rodando"])
    st.fragment(_andamento, run_every="2s" if vivo else None)(vivo)
    if vivo:
        return
    if e["erro"]:
        st.error(f"Parou: {e['erro']}")
    g = e["gravacao"]
    if g:
        if g["feitas"]:
            st.success(f"{g['feitas']} linha(s) gravada(s) na BASE, da linha {g['primeira']} "
                       f"à {g['primeira'] + g['feitas'] - 1} (até {g['ultimo_dia']:%d/%m}).")
        if g["erros_formula"]:
            st.error("Fórmula com erro nas linhas gravadas — confira na planilha: "
                     + ", ".join(f"{k}: {v}" for k, v in g["erros_formula"].items()))
        elif g["feitas"]:
            st.caption("As fórmulas das linhas gravadas calcularam sem erro.")
        if g["sem_sku"]:
            st.warning(f"**{len(g['sem_sku'])} venda(s) sem SKU** gravadas com a coluna G vazia "
                       "— complete na planilha: linhas " + ", ".join(map(str, g["sem_sku"][:200])))
    res = e["resultado"]
    if not res:
        return
    base, sep = res["base"], res["sep"]
    st.markdown(f"**{res['texto']}**")
    st.caption(f"Lidas {res['lidas']} linha(s) de venda · a BASE termina na linha "
               f"{base['ultima']} · último dia nela: "
               + (f"{base['ultima_data']:%d/%m/%Y}" if base["ultima_data"] else "—"))
    if res.get("aviso"):
        st.warning(res["aviso"])
    h = res.get("historico") or {}
    if h.get("erro"):
        st.warning(f"**HISTÓRICO SKU não usada:** {h['erro']}. O SKU veio do histórico "
                   "da BASE e do anúncio; o resto fica sem SKU.")
    else:
        st.caption("HISTÓRICO SKU — colunas lidas: "
                   + ", ".join(f"{k} = «{v}»" for k, v in (h.get("colunas") or {}).items())
                   + f" · {h.get('linhas', 0)} linha(s) · {h.get('ambiguos', 0)} produto(s) "
                   "com mais de um SKU (não usados)")
    por_origem = {}
    for l in sep["novas"]:
        o = l.get("origem_sku") or "sem SKU"
        por_origem[o] = por_origem.get(o, 0) + 1
    if por_origem:
        st.caption("SKU das novas: " + " · ".join(f"{n} de {o}" for o, n in sorted(por_origem.items())))
    for a in base["avisos"]:
        st.caption(f"ℹ️ {a}")
    for nome, erros in sorted(res["fontes"].items()):
        st.warning(f"**{nome}** não foi lida em {len(erros)} dia(s): " + "; ".join(erros[:5])
                   + ". As vendas dela nesses dias ficam FORA desta gravação.")
    if res["tabela"]:
        st.dataframe(res["tabela"], hide_index=True, use_container_width=True)
    _lista("Sem SKU — entram com a coluna G vazia", sep["sem_sku"])
    _lista("Pedido já na BASE, item com outro nome — NÃO grava, confira à mão",
           sep["outro_item"])
    _lista("Canceladas na plataforma — NÃO grava", sep["canceladas"],
           ("data", "plataforma", "pedido", "produto", "situacao", "total"))
    if sep["ja_na_base"]:
        st.caption(f"{len(sep['ja_na_base'])} venda(s) já estavam na BASE: não entram de novo.")
    novas = sep["novas"]
    if not novas:
        st.info("Nada novo para gravar neste período.")
        return
    ok_fontes = True
    if res["fontes"]:
        ok_fontes = st.checkbox("Gravar mesmo assim, sem as plataformas que não foram lidas",
                                key="vbg_sem_fontes")
    dia1 = min(l["data"] for l in novas if l.get("data"))
    n1 = len(G.dias_ate(novas, dia1))
    b1, b2 = st.columns(2)
    b1.button(f"✍️ Gravar só {dia1:%d/%m} ({n1}) — conferência", key="vbg_gravar_1",
              on_click=_ao_gravar, args=(dia1,), disabled=not ok_fontes)
    b2.button(f"✍️ Gravar as {len(novas)} vendas", key="vbg_gravar_tudo", type="primary",
              on_click=_ao_gravar, args=(res["fim"],), disabled=not ok_fontes)


def pagina(usuario_logado=None):
    import auth
    if not auth.eh_dono(usuario_logado):
        st.error("Acesso restrito ao dono do Studio.")
        return
    st.markdown("### 🧾 Vendas → BASE DE VENDAS 2026")
    modo = st.radio("Modo", MODOS, key="vb_modo", horizontal=True,
                    label_visibility="collapsed")
    if modo == MODOS[0]:
        _gravar_na_base()
    else:
        _comparar()


def _comparar():
    import base_vendas as BV
    import controle_ms as CMS
    import placar_core as _pc
    st.markdown("#### Comparar um dia que já está na BASE")
    st.caption("Lê um dia que já está na BASE DE VENDAS, busca os mesmos pedidos "
               "no ML, na Shopee e no Bling (Shein/TikTok) e mostra coluna por "
               "coluna o que bate. **Nada é gravado na planilha.**")
    ontem = _pc.agora_br().date() - timedelta(days=1)
    dia = st.date_input("Dia a comparar", value=ontem, max_value=ontem,
                        format="DD/MM/YYYY", key="vb_dia")
    res = st.session_state.get("vb_res")
    if st.button("🔎 Ler o dia nas plataformas e comparar", key="vb_ler"):
        with st.spinner("Lendo a BASE e as 8 contas… pode levar um a dois minutos."):
            df, erro_base = CMS.ler(BV.ABA)
            base = [] if erro_base else V.linhas_da_base(df.to_dict("records"), dia)
            lido = ler_dia(dia)
        lidas = [p for p, e in lido["fontes"].items() if not e and "/" not in p]
        st.session_state["vb_res"] = res = {
            "dia": dia, "erro_base": erro_base, "base": len(base),
            "fontes": lido["fontes"], "amostras": lido["amostras"],
            "comparacao": V.comparar(base, lido["linhas"], lidas),
            "quando": _pc.agora_br().strftime("%d/%m %H:%M")}
    if not res:
        return
    st.caption(f"Comparado em {res['quando']} · dia {res['dia']:%d/%m/%Y} · "
               f"{res['base']} linha(s) na BASE nesse dia.")
    if res["erro_base"]:
        st.error(f"Não li a BASE: {res['erro_base']}")
    for nome, erro in sorted(res["fontes"].items()):
        if erro:
            st.warning(f"**{nome}** não foi lida: {erro}. Fica fora da comparação.")
    c = res["comparacao"]
    st.markdown(f"**{c['pedidos']} pedido(s) da BASE comparados**")
    st.dataframe(_tabela_colunas(c["por_coluna"]), hide_index=True,
                 use_container_width=True)
    st.caption("«Sem leitura»: a plataforma não deu esse número — a coluna ainda "
               "não pode ser preenchida pelo Studio.")
    if c["diferencas"]:
        st.markdown(f"**Diferenças ({len(c['diferencas'])})**")
        st.dataframe(c["diferencas"][:300], hide_index=True, use_container_width=True)
    if c["so_na_base"]:
        st.markdown(f"**Na BASE e não achados na plataforma ({len(c['so_na_base'])})**")
        st.dataframe(c["so_na_base"][:300], hide_index=True, use_container_width=True)
    if c["so_na_plataforma"]:
        st.markdown(f"**Na plataforma e não na BASE ({len(c['so_na_plataforma'])})**")
        st.dataframe(c["so_na_plataforma"][:300], hide_index=True,
                     use_container_width=True)
    import ml_api as M
    diag = {"dia": str(res["dia"]), "fontes": res["fontes"],
            "comparacao": c,
            "amostras": M.encurtar(M.limpar(sem_pessoais(res["amostras"])))}
    st.download_button("⬇️ Baixar o diagnóstico (.json) para o Claude",
                       json.dumps(diag, ensure_ascii=False, indent=1, default=str),
                       file_name=f"vendas_base_{res['dia']}.json",
                       mime="application/json", key="vb_baixar")


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    _d = sem_pessoais({"pedido": {"id": 1, "buyer": {"nickname": "X"},
                                  "shipping": {"receiver_address": {"rua": "Y"},
                                               "id": 7}}})
    ok("dado de comprador sai do diagnóstico",
       _d["pedido"]["buyer"] == "<retirado>"
       and _d["pedido"]["shipping"]["receiver_address"] == "<retirado>"
       and _d["pedido"]["shipping"]["id"] == 7)
    ok("tabela de colunas tem as seis somáveis",
       [r["Coluna"] for r in _tabela_colunas(
           {k: {"batem": 0, "diferem": 0, "sem_leitura": 0} for k in V.SOMAVEIS})]
       == [V.ROTULO[k] for k in V.SOMAVEIS])

    # A tela inteira num Streamlit de mentira: o botão lê, a comparação aparece.
    # A leitura das plataformas é trocada (rede), a BASE vem na forma de
    # `controle_ms.ler` (um DataFrame com os nomes de coluna da planilha).
    import types
    from datetime import datetime
    import pandas as pd
    import controle_ms as _cms
    import auth as _auth
    _vistos = []

    class _St:
        session_state = {}

        def __getattr__(self, n):
            def f(*a, **k):
                _vistos.append((n, a))
                if n == "button":
                    return True
                if n == "radio":
                    return a[1][1]
                if n == "date_input":
                    return datetime(2026, 11, 5).date()
                if n == "columns":
                    return [self] * (a[0] if isinstance(a[0], int) else len(a[0]))
                if n == "fragment":
                    return a[0]
                if n in ("spinner", "expander"):
                    import contextlib
                    return contextlib.nullcontext()
                return None
            return f

    _orig = (st, _cms.ler, _auth.eh_dono, ler_dia)
    globals()["st"] = _St()
    _cms.ler = lambda aba, limite=None: (pd.DataFrame([{
        "Data": datetime(2026, 11, 5), "Plataforma": "Shopee1",
        "Pedido": "261105FRBRY195", "Produto": "Carimbo", "Quantidade": 1,
        "Total dos Produtos": 37.79, "Taxa de Comissão": 10.98}]), "")
    _auth.eh_dono = lambda u: True
    globals()["ler_dia"] = lambda dia: {
        "linhas": V.linhas_shopee("shp1", [{
            "order_sn": "261105FRBRY195", "create_time": 1793925600,
            "order_status": "COMPLETED",
            "item_list": [{"item_name": "Carimbo", "model_quantity_purchased": 1,
                           "model_discounted_price": 37.79}]}],
            {"261105FRBRY195": {"response": {"order_income": {
                "commission_fee": 6.98, "service_fee": 4.0}}}}),
        "fontes": {"Shopee1": "", "Shopee2": "não autorizada"},
        "amostras": {"Shopee1": {"pedido": {"buyer_username": "x"}}}}
    try:
        pagina("dono")
        _r = _St.session_state.get("vb_res") or {}
        _pc_ = (_r.get("comparacao") or {}).get("por_coluna", {})
        ok("tela: o dia 05/11 da BASE casa com a Shopee 1",
           _r.get("base") == 1 and _pc_.get("comissao", {}).get("batem") == 1)
        ok("tela: loja não lida vira aviso, não 'faltando'",
           any(n == "warning" and "Shopee2" in str(a) for n, a in _vistos)
           and not _r["comparacao"]["so_na_base"])
        ok("tela: diagnóstico oferecido para baixar",
           any(n == "download_button" for n, a in _vistos))
    finally:
        globals()["st"], _cms.ler, _auth.eh_dono, _ld = _orig
        globals()["ler_dia"] = _ld
    # A aba Gravar: o resultado vem da CADEIA (ler_periodo com a BASE na
    # forma da Graph e a venda na forma do leitor), não de um dicionário à mão.
    import base_vendas_gravar as G
    import excel_ms as _xm
    _C = [["Data", "Situação", "Plataforma", "Pedido", "SKU", "Produto"],
          [46331, "Enviado", "Shopee1", "261105FRBRY195", "MS-624", "Carimbo + Kit (2)"]]

    def _lf(link, aba, end, campos="values"):
        if end.startswith("C1:"):
            return {"values": _C}, ""
        return {"formulasR1C1": [[""] * 44], "numberFormat": [["General"] * 44]}, ""

    def _dia(d):
        if d != datetime(2026, 11, 6).date():
            return {"linhas": [], "fontes": {}}
        return {"linhas": V.linhas_shopee("shp1", [{
            "order_sn": "X1", "create_time": 1794012000, "order_status": "COMPLETED",
            "item_list": [{"item_name": "Carimbo + Kit (2)", "model_quantity_purchased": 1,
                           "model_discounted_price": 37.79}]}, {
            "order_sn": "X2", "create_time": 1794012000, "order_status": "COMPLETED",
            "item_list": [{"item_name": "Nunca Vendido", "model_quantity_purchased": 1,
                           "model_discounted_price": 10.0}]}], {}),
            "fontes": {"Shein1": "Bling não autorizado"}}
    G.ler_periodo("lnk", None, datetime(2026, 11, 6).date(), _lf, _dia, skus=set(),
                  historico=G.mapa_historico(["Plataforma", "Produto", "SKU"], []))
    _vistos.clear()
    _orig2 = (st, _xm.configurado, _xm.eh_da_empresa, _cms.link_configurado)
    globals()["st"] = _St()
    _St.session_state = {}
    _xm.configurado, _xm.eh_da_empresa = (lambda: ""), (lambda l: True)
    _cms.link_configurado = lambda: "lnk"
    try:
        _gravar_na_base()
        _txt = " | ".join(str(a) for n, a in _vistos)
        ok("gravar: prévia no formato do dono",
           "2 venda(s) nova(s) de 05/11 a 06/11 · 1 sem SKU" in _txt)
        ok("gravar: o SKU do histórico entra, o sem SKU é listado",
           G.estado()["resultado"]["sep"]["novas"][0]["sku"] == "MS-624"
           and any(n == "expander" and "Sem SKU" in str(a) for n, a in _vistos))
        ok("gravar: plataforma não lida vira aviso de que fica FORA",
           any(n == "warning" and "Shein1" in str(a) and "FORA" in str(a) for n, a in _vistos))
        _bts = [a[0] for n, a in _vistos if n == "button"]
        ok("gravar: a prévia diz que colunas da HISTÓRICO SKU leu",
           "colunas lidas: plataforma = «Plataforma»" in _txt)
        ok("gravar: a prévia diz de onde veio cada SKU",
           "1 de histórico da BASE · 1 de sem SKU" in _txt)
        ok("gravar: os dois botões (1 dia e tudo) aparecem",
           any("Gravar só 06/11" in b for b in _bts) and any("Gravar as 2" in b for b in _bts))
    finally:
        globals()["st"], _xm.configurado, _xm.eh_da_empresa, _cms.link_configurado = _orig2
    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
