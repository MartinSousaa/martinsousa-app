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


def pagina(usuario_logado=None):
    import auth
    import base_vendas as BV
    import controle_ms as CMS
    import placar_core as _pc
    if not auth.eh_dono(usuario_logado):
        st.error("Acesso restrito ao dono do Studio.")
        return
    st.markdown("### 🧾 Vendas → BASE — etapa 1: comparar antes de gravar")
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
                if n == "date_input":
                    return datetime(2026, 11, 5).date()
                if n == "spinner":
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
    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
