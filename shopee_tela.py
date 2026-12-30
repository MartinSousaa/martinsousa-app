"""shopee_tela.py — A tela «🛍️ Shopee», no Operacional.

Três respostas, das duas lojas, dos últimos N dias:
  1. o NOME que a Shopee mostra para cada SKU, e se o SKU existe no estoque;
  2. o gasto de ads por dia, com a venda que a Shopee atribui a ele;
  3. as promoções e cupons em andamento — desde 30/12 em Operacional ›
     🏷️ Promoções › Shopee (`pagina_promocoes`), ao lado do Mercado Livre
     (dono: «coloque Shopee e Mercado Livre dentro do mesmo campo»).

Não soma faturamento: esse vem da BASE DE VENDAS (ver `shopee_api`).
Rede só no clique do botão. Credencial buscada na thread da tela; a thread
só faz rede.
"""

from datetime import datetime, timedelta

import streamlit as st

from fatura_ml import moeda
import shopee_api as S

DIAS_PADRAO = 30


def ler_loja(credencial, de, ate, ida=None):
    """Nomes e ads de uma loja (a aba 🛍️ Shopee). Roda em thread: não toca
    session_state. As promoções têm a leitura delas: `ler_promocoes_loja`."""
    return {"pedidos": S.pedidos(credencial, de, ate, ida),
            "ads": S.ads_diario(credencial, de, ate, ida)}


def ler_promocoes_loja(credencial, de, ate, ida=None):
    """Promoções e cupons em andamento de uma loja (🏷️ Promoções › Shopee)."""
    return {"promocoes": S.promocoes(credencial, "ongoing", ida)}


def ler_todas(dias=DIAS_PADRAO, agora=None, obter=None, ida=None, ler=None):
    """{loja: {"erro": str} | o que `ler` devolve} — `ler_loja` por padrão."""
    ler = ler or ler_loja
    from concurrent.futures import ThreadPoolExecutor
    if agora is None:
        import placar_core as _pc
        agora = datetime.now(_pc.FUSO)
    obter = obter or S.credencial_da_loja
    de = agora - timedelta(days=dias)
    creds = {l: obter(l) for l in S.LOJAS}

    def _uma(l):
        cred, erro = creds[l]
        return l, ({"erro": erro} if erro else ler(cred, de, agora, ida))

    with ThreadPoolExecutor(max_workers=2) as ex:
        return dict(ex.map(_uma, S.LOJAS))


def skus_do_estoque():
    """O conjunto de SKUs cadastrados no estoque, ou None se não deu para ler."""
    try:
        import estoque as E
        produtos = E.carregar()[0]
        # Varejo E atacado: o produto tem dois SKUs (estoque.py:391), e a
        # Shopee vende os dois. Só o de varejo deixava o atacado "não está".
        return {s for p in produtos for s in (E.normalizar_sku(p.get("sku")),
                                               E.normalizar_sku(p.get("sku_atacado"))) if s}
    except Exception:
        return None


def avisos_da_loja(nome, v):
    """Todo limite e todo erro da leitura vira frase."""
    if v.get("erro"):
        return [f"**{nome}**: {v['erro']}"]
    saida = []
    p = v.get("pedidos") or {}
    if p.get("erro"):
        saida.append(f"**{nome}** · pedidos: {p['erro']}")
    if p.get("incompleto"):
        saida.append(f"**{nome}** · pedidos INCOMPLETOS: a leitura parou antes do fim "
                     f"({p.get('pedidos', 0)} pedidos lidos).")
    if (v.get("ads") or {}).get("erro"):
        saida.append(f"**{nome}** · ads: {v['ads']['erro']}")
    for tipo in ("descontos", "cupons") if "promocoes" in v else ():
        r = v["promocoes"][tipo]
        if r.get("erro"):
            saida.append(f"**{nome}** · {tipo}: {r['erro']}")
        elif r.get("incompleto"):
            saida.append(f"**{nome}** · {tipo} INCOMPLETOS: passou de {S.MAX_PAGINAS} páginas.")
    return saida


def linhas_ponte(ponte):
    def _est(x):
        return "—" if x is None else ("✅ sim" if x else "❌ não está no estoque")
    return [{"SKU": l["sku"] or "⚠️ SEM SKU na Shopee", "Nome na Shopee": " | ".join(l["nomes"]),
             "Vendidos": l["vendidos"], "No estoque": _est(l["no_estoque"])} for l in ponte]


def linhas_ads(dias):
    saida = []
    for d in dias:
        gasto, venda = float(d.get("expense") or 0), float(d.get("broad_gmv") or 0)
        saida.append({"Dia": str(d.get("date", ""))[:5].replace("-", "/"),
                      "Gasto": moeda(gasto), "Venda atribuída": moeda(venda),
                      "ROAS": f"{venda / gasto:.1f}" if gasto else "—",
                      "Pedidos": d.get("broad_order") or 0, "Cliques": d.get("clicks") or 0})
    return saida


def _quando(epoch):
    try:
        import placar_core as _pc
        return datetime.fromtimestamp(int(epoch), _pc.FUSO).strftime("%d/%m %H:%M")
    except Exception:
        return ""


def linhas_promocoes(promo):
    saida = [{"Tipo": "Desconto", "Nome": d.get("discount_name", ""),
              "Detalhe": d.get("source", "") or "", "Início": _quando(d.get("start_time")),
              "Fim": _quando(d.get("end_time"))} for d in promo["descontos"]["lista"]]
    for c in promo["cupons"]["lista"]:
        det = (f"{c.get('percentage')}%" if c.get("reward_type") == 2
               else moeda(c.get("discount_amount") or 0))
        saida.append({"Tipo": "Cupom", "Nome": f"{c.get('voucher_name', '')} ({c.get('voucher_code', '')})",
                      "Detalhe": f"{det} · usado {c.get('current_usage', 0)}/{c.get('usage_quantity', 0)}",
                      "Início": _quando(c.get("start_time")), "Fim": _quando(c.get("end_time"))})
    return saida


def pagina(usuario_logado=None):
    import auth
    import placar_core as _pc
    if not auth.eh_dono(usuario_logado):
        st.error("Acesso restrito ao dono do Studio.")
        return
    st.markdown("### 🛍️ Shopee — nomes e ads")
    if not S.configurado():
        st.warning(f"A Shopee ainda não está ligada: {S.FALTA_CREDENCIAL}. "
                   "Depois, autorize as duas lojas em Gestão › Registros › Shopee.")
        return
    dados = st.session_state.get("shp_dados")
    if st.button(f"🔄 Ler as duas lojas (últimos {DIAS_PADRAO} dias)", key="shp_ler"):
        with st.spinner("Lendo pedidos e ads das duas lojas…"):
            lidas = ler_todas()
            estoque = skus_do_estoque()
        st.session_state["shp_dados"] = dados = {
            "lidas": lidas, "estoque": estoque, "quando": _pc.agora_br().strftime("%d/%m %H:%M")}
    if not dados:
        st.caption("A leitura passa por todos os pedidos do período e leva alguns segundos.")
        return
    st.caption(f"Lido em {dados['quando']}.")
    if dados["estoque"] is None:
        st.warning("Não consegui ler o estoque: a coluna «No estoque» ficou sem resposta.")
    for loja, v in dados["lidas"].items():
        nome = S.NOME_DA_LOJA[loja]
        st.markdown(f"#### {nome}")
        for a in avisos_da_loja(nome, v):
            st.warning(a)
        if v.get("erro"):
            continue
        ponte = S.nomes_por_sku(v["pedidos"]["itens"], dados["estoque"])
        st.markdown("**Nome na Shopee × SKU**")
        if ponte:
            st.dataframe(linhas_ponte(ponte), hide_index=True, use_container_width=True)
        else:
            st.caption("Nenhuma venda no período.")
        dias = v["ads"]["dias"]
        gasto = sum(float(d.get("expense") or 0) for d in dias)
        venda = sum(float(d.get("broad_gmv") or 0) for d in dias)
        c1, c2, c3 = st.columns(3)
        c1.metric("Ads — gasto", moeda(gasto))
        c2.metric("Venda atribuída aos ads", moeda(venda))
        c3.metric("ROAS", f"{venda / gasto:.1f}" if gasto else "—")
        if dias:
            st.dataframe(linhas_ads(dias), hide_index=True, use_container_width=True)
    st.caption("As promoções e os cupons das duas lojas estão em 🏷️ Promoções › Shopee.")


def pagina_promocoes(usuario_logado=None):
    """🏷️ Promoções › Shopee: promoções e cupons em andamento das duas lojas.
    Rede só no clique; a leitura é só a das promoções (`ler_promocoes_loja`)."""
    import auth
    import placar_core as _pc
    if not auth.eh_dono(usuario_logado):
        st.error("Acesso restrito ao dono do Studio.")
        return
    st.markdown("### 🏷️ Promoções — Shopee")
    if not S.configurado():
        st.warning(f"A Shopee ainda não está ligada: {S.FALTA_CREDENCIAL}. "
                   "Depois, autorize as duas lojas em Gestão › Registros › Shopee.")
        return
    dados = st.session_state.get("shp_promo")
    if st.button("🔄 Ler as promoções das duas lojas", key="shp_promo_ler"):
        with st.spinner("Lendo promoções e cupons das duas lojas…"):
            lidas = ler_todas(ler=ler_promocoes_loja)
        st.session_state["shp_promo"] = dados = {
            "lidas": lidas, "quando": _pc.agora_br().strftime("%d/%m %H:%M")}
    if not dados:
        st.caption("Promoções e cupons em andamento nas duas lojas — a leitura vai à Shopee no clique.")
        return
    st.caption(f"Lido em {dados['quando']}.")
    for loja, v in dados["lidas"].items():
        nome = S.NOME_DA_LOJA[loja]
        st.markdown(f"#### {nome}")
        for a in avisos_da_loja(nome, v):
            st.warning(a)
        if v.get("erro"):
            continue
        promo = linhas_promocoes(v["promocoes"])
        st.markdown(f"**Promoções em andamento: {len(promo)}**")
        if promo:
            st.dataframe(promo, hide_index=True, use_container_width=True)


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    from datetime import timezone
    import threading
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    BR = timezone(timedelta(hours=-3))
    AGORA = datetime(2026, 11, 12, 13, 0, tzinfo=BR)

    def ida(metodo, caminho, params, corpo=None):
        if caminho.endswith("get_order_list"):
            return ({"error": "", "response": {"more": False, "next_cursor": "",
                                               "order_list": [{"order_sn": "A1"}]}}, "")
        if caminho.endswith("get_order_detail"):
            return ({"error": "", "response": {"order_list": [{
                "order_sn": "A1", "order_status": "COMPLETED", "create_time": 1700000000,
                "item_list": [{"item_name": "Porta 2 Relógio + Jóias", "item_sku": "pr-2",
                               "model_name": "", "model_sku": "", "model_quantity_purchased": 1}]}]}}, "")
        if caminho.endswith("daily_performance"):
            return ({"error": "", "response": [{"date": params["start_date"], "expense": 10.0,
                                                "broad_gmv": 45.0, "broad_order": 1, "clicks": 7}]}, "")
        if caminho.endswith("get_discount_list"):
            return ({"error": "", "response": {"more": False, "discount_list": [
                {"discount_name": "Black", "start_time": 1700000000, "end_time": 1700086400}]}}, "")
        return ({"error": "", "response": {"more": False, "voucher_list": [
            {"voucher_name": "DEZ", "voucher_code": "DEZOFF", "reward_type": 2, "percentage": 10,
             "usage_quantity": 100, "current_usage": 3}]}}, "")

    _thr = []

    def obter(l):
        _thr.append(threading.current_thread() is threading.main_thread())
        return ((None, "Shopee 2 (LG) ainda não foi autorizada") if l == "shp2"
                else (("1", "k", "t", "77"), ""))

    lidas = ler_todas(30, AGORA, obter, ida)
    ok("credencial buscada na thread da tela", _thr and all(_thr))
    ok("loja sem autorização volta com o erro dela", lidas["shp2"] == {"erro": "Shopee 2 (LG) ainda não foi autorizada"})
    ok("e a outra traz nomes e ads — as promoções têm a leitura delas (30/12)",
       set(lidas["shp1"]) == {"pedidos", "ads"})
    _cam = []
    _ida_c = lambda m, c, p, corpo=None: (_cam.append(c), ida(m, c, p, corpo))[1]
    lidas_p = ler_todas(30, AGORA, obter, _ida_c, ler=ler_promocoes_loja)
    ok("🏷️ Promoções › Shopee lê SÓ promoções e cupons: nenhum pedido, nenhum ads",
       set(lidas_p["shp1"]) == {"promocoes"} and _cam
       and not any("order" in c or "performance" in c for c in _cam)
       and lidas_p["shp2"] == {"erro": "Shopee 2 (LG) ainda não foi autorizada"})
    ok("os avisos da leitura só de promoções não quebram sem pedidos/ads",
       avisos_da_loja("L", lidas_p["shp1"]) == [])
    ok("o aviso da loja sem autorização é dito",
       avisos_da_loja("Shopee 2 (LG)", lidas["shp2"]) == ["**Shopee 2 (LG)**: Shopee 2 (LG) ainda não foi autorizada"])
    ponte = S.nomes_por_sku(lidas["shp1"]["pedidos"]["itens"], {"PR-2"})
    lp = linhas_ponte(ponte)
    ok("o SKU minúsculo da Shopee casa com o do estoque",
       lp[0]["SKU"] == "PR-2" and lp[0]["No estoque"] == "✅ sim"
       and lp[0]["Nome na Shopee"] == "Porta 2 Relógio + Jóias")
    import estoque as _E
    _carr = _E.carregar
    try:
        _prods = _E.linhas_de_produto("7908045137473", "AP508K", "Compasso", 10, [("", "")], "leo", "x",
                                      sku="ms-3300", sku_atacado=" ms-3300-at ")
        _E.carregar = lambda *a, **k: (_prods, [], [])
        ok("o SKU de ATACADO do estoque também casa com a Shopee (23/11)",
           skus_do_estoque() == {"MS-3300", "MS-3300-AT"})
    finally:
        _E.carregar = _carr
    ok("SKU vazio é chamado pelo nome", linhas_ponte([{"sku": "", "nomes": ["X"], "vendidos": 1,
                                                        "no_estoque": None}])[0]["SKU"].startswith("⚠️"))
    la = linhas_ads(lidas["shp1"]["ads"]["dias"])
    ok("ads em reais, com ROAS", la[0]["Gasto"] == "R$ 10,00" and la[0]["ROAS"] == "4.5")
    lpr = linhas_promocoes(lidas_p["shp1"]["promocoes"])
    ok("desconto e cupom na mesma tabela",
       [l["Tipo"] for l in lpr] == ["Desconto", "Cupom"] and "10%" in lpr[1]["Detalhe"]
       and "3/100" in lpr[1]["Detalhe"])
    _v = {"pedidos": {"erro": "", "incompleto": True, "pedidos": 4},
          "ads": {"erro": "Shopee: ads.rate_limit.exceed_api"},
          "promocoes": {"descontos": {"erro": "", "incompleto": True}, "cupons": {"erro": "x"}}}
    _av = " ".join(avisos_da_loja("L", _v))
    ok("todo limite vira frase: pedidos, ads, descontos e cupons",
       "INCOMPLETOS" in _av and "rate_limit" in _av and "descontos INCOMPLETOS" in _av and "cupons: x" in _av)
    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
