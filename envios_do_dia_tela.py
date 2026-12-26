"""envios_do_dia_tela.py — 🚚 Envios do dia (Gestão › Operacional).

Dono, 25/12 (layout aprovado na Triagem): resumo por plataforma com Flex e
demais envios, a tabela por produto com o físico do cadastro, e a ordem de
separação para imprimir — uma folha por plataforma, Flex primeiro.

Nada aqui vai à rede no desenho: a leitura é `envios_do_dia.disparar` (thread),
que vale `VALIDADE_MIN` minutos para todos. A tela só filtra e soma o que já
foi lido. Os cliques são botões; a impressão é `window.print()` dentro da
própria folha — nenhum link para o Studio (Regra 12).
"""

from datetime import datetime

import streamlit as st

import envios_do_dia as E

MODALIDADES = ("Todas", "⚡ Flex", "📦 Demais envios")
AGRUPAR = ("Por plataforma", "Tudo junto")
_MOD = {"Todas": None, "⚡ Flex": E.FLEX, "📦 Demais envios": E.DEMAIS}


def _agora():
    """Com fuso (a Shopee e o ML recebem carimbo absoluto). Ver placar_core.agora_br."""
    import placar_core as _pc
    return datetime.now(_pc.FUSO)


# ── Peças puras ──────────────────────────────────────────────────────────────
def _un(p, u):
    return f"{p} pedido{'s' if p != 1 else ''} · {u} un."


def cartao_html(plataforma, r, sits_bling=(), bling_fixado=True):
    """O cartão de uma plataforma. Pura."""
    e = E._e
    linhas = [f"<div style='font-weight:700;font-size:1.05rem'>{e(plataforma)}</div>"]
    if plataforma in ("Shein", "TikTok") and not bling_fixado:
        achadas = [f"{e(n)}: {q}" for p, _s, n, q in sits_bling if p == plataforma]
        linhas.append("<div style='color:#f0c060'>aguardando confirmação da situação do Bling</div>")
        linhas.append(f"<div style='font-size:.8rem;opacity:.8'>situações encontradas: "
                      f"{' · '.join(achadas) or 'nenhum pedido em 15 dias'}</div>")
        return "<div style='border:1px solid #555;border-radius:10px;padding:10px'>" + \
            "".join(linhas) + "</div>"
    linhas.append(f"<div style='font-size:1.3rem;font-weight:700'>{_un(r['pedidos'], r['unidades'])}</div>")
    if plataforma in ("ML", "Shopee"):
        linhas.append(f"<div>⚡ Flex: {_un(*r[E.FLEX])}</div>")
    linhas.append(f"<div>📦 Demais envios: {_un(*r[E.DEMAIS])}</div>")
    for canal, (p, u) in sorted(r["canais"].items()):
        linhas.append(f"<div style='color:#f0c060'>❓ canal não reconhecido: {e(canal)} — {_un(p, u)}</div>")
    if r["prazo_hoje"]:
        linhas.append(f"<div style='color:#ff8080'>⏰ {r['prazo_hoje']} com coleta/prazo de envio hoje</div>")
    return "<div style='border:1px solid #555;border-radius:10px;padding:10px'>" + \
        "".join(linhas) + "</div>"


def total_txt(res):
    p = sum(r["pedidos"] for r in res.values())
    u = sum(r["unidades"] for r in res.values())
    return f"**Total a enviar: {_un(p, u)}**"


def chamadas_txt(ch):
    tot = sum(ch.values())
    return f"{tot} chamadas (" + " · ".join(f"{k} {v}" for k, v in sorted(ch.items())) + ")" \
        if tot else "0 chamadas"


def quadro(linhas, junto):
    """O DataFrame da tabela por produto (com a foto em URL). Pura."""
    import pandas as pd
    import gdrive
    cols = ([] if junto else list(E.COLUNAS_TABELA)) + ["Total"]
    df = pd.DataFrame([{
        # Vazio, e não None: a tabela de verdade escreve «None» na célula (navegador, 25/12).
        "Foto": gdrive.url_thumbnail(l["foto"], 300) if l["foto"] else "",
        "Produto": ("⚠️ sem cadastro · " if l["sem_cadastro"] else "") + l["produto"],
        "SKU": l["sku"] or "—", "Variação": l["variacao"],
        **{c: l.get(c, 0) for c in cols},
        "Físico": ("⚠️ " if l["falta"] else "") + (str(l["fisico"]) if l["fisico"] is not None else "—"),
    } for l in linhas])
    return df


def _cor(df, linhas):
    """Físico vermelho quando falta; linha sem cadastro em amarelo. Pura."""
    def linha(row):
        l = linhas[row.name]
        base = "background-color: rgba(240,192,96,.25)" if l["sem_cadastro"] else ""
        return [("background-color: rgba(255,80,80,.35); color: #ff6060; font-weight: 700"
                 if c == "Físico" and l["falta"] else base) for c in row.index]
    return df.style.apply(linha, axis=1)


# ── Callbacks ────────────────────────────────────────────────────────────────
def _ao_atualizar():
    ss = st.session_state
    if not E.disparar(_agora()):
        ss["ev_aviso"] = "uma leitura já está em andamento — aguarde"


def _visiveis():
    ss = st.session_state
    res = (E.leitura().get("resultado") or {})
    plats = ss.get("ev_plat")
    # Antes de o filtro existir (1ª passada) são todas; depois, a lista
    # escolhida — vazia é NENHUMA (Testador, 25/12).
    return E.filtrar(res.get("envios") or [], list(E.PLATAFORMAS) if plats is None else list(plats),
                     _MOD[ss.get("ev_mod") or "Todas"]), res.get("cadastro") or {}


def _ao_mudar_filtro():
    """O FILTRO MUDOU: a ordem e o Excel prontos eram do filtro ANTERIOR
    (Testador, 25/12: gerada com «Todas», trocada para «⚡ Flex», a ordem velha
    com a Shopee continuava pronta para imprimir). Some tudo o que foi gerado;
    quem quer, gera de novo — refazer sozinho imprimiria sem ninguém pedir."""
    ss = st.session_state
    for k in ("ev_ordem", "ev_xlsx", "ev_aviso"):
        ss.pop(k, None)


def _ao_ordem(usuario):
    ss = st.session_state
    evs, cad = _visiveis()
    junto = (ss.get("ev_agrupar") or AGRUPAR[0]) == "Tudo junto"
    ss["ev_ordem"] = E.ordem_html(evs, cad, usuario, _agora(), junto) if evs else ""
    ss["ev_aviso"] = "" if evs else "nada a enviar com estes filtros"


def _ao_xlsx():
    ss = st.session_state
    evs, cad = _visiveis()
    junto = (ss.get("ev_agrupar") or AGRUPAR[0]) == "Tudo junto"
    ss["ev_xlsx"] = E.xlsx(E.tabela(evs, cad, junto), junto)


# ── O desenho ────────────────────────────────────────────────────────────────
def _progresso():
    """Pulso de 2 s SÓ enquanto lê; terminou, redesenha a página uma vez."""
    lei = E.leitura()
    if lei.get("rodando"):
        st.info("⏳ Lendo os pedidos a enviar nas plataformas (ML, Shopee e Bling)…")
        return
    ss = st.session_state
    if ss.get("ev_esperando") and ss.get("ev_visto") != lei.get("inicio"):
        ss["ev_esperando"] = False
        ss["ev_visto"] = lei.get("inicio")
        st.rerun(scope="app")


def _conferencia(res):
    import pandas as pd
    with st.expander("🔎 Conferência das fontes (o que veio de cada plataforma)"):
        st.caption("Os nomes REAIS de canal e situação — é daqui que se confirma o que é Flex "
                   "na Shopee e o que é «a enviar» no Bling.")
        st.markdown("**Contas**")
        st.dataframe(pd.DataFrame([{"Conta": k, "Leitura": v or "ok",
                                    "Fora da lista (por quê: quantos)": " · ".join(
                                        f"{m}: {q}" for m, q in sorted((res["fora"].get(k) or {}).items()))
                                    or "—"} for k, v in res["fontes"].items()]),
                     hide_index=True, use_container_width=True)
        canais = {}
        for e in res["envios"]:
            if e["plataforma"] in ("ML", "Shopee"):
                k = (e["plataforma"], e["canal"] or "(vazio)", E.ROTULO_MOD.get(e["modalidade"], "❓ não reconhecido"),
                     e["substatus"])
                canais[k] = canais.get(k, 0) + 1
        st.markdown("**Canais / modalidades dos pedidos a enviar**")
        st.dataframe(pd.DataFrame([{"Plataforma": p, "Canal (nome real)": c, "Conta como": m,
                                    "Status/substatus": s, "Pedidos": q}
                                   for (p, c, m, s), q in sorted(canais.items())]),
                     hide_index=True, use_container_width=True)
        st.markdown("**Situações do Bling (Shein e TikTok, últimos 15 dias)**")
        st.dataframe(pd.DataFrame([{"Plataforma": p, "Situação": n, "ID": s, "Pedidos": q,
                                    "Conta como a enviar": "sim" if n.upper() in E.SITUACOES_A_ENVIAR_BLING
                                    else "não"} for p, s, n, q in res["bling_sits"]]),
                     hide_index=True, use_container_width=True)
        st.caption(f"Esta atualização fez {chamadas_txt(res['chamadas'])}.")


def pagina(usuario_logado=None):
    ss = st.session_state
    st.markdown("### 🚚 Envios do dia")
    agora = _agora()
    lei = E.leitura()
    if E.vencida(lei, agora) and E.disparar(agora):
        ss["ev_esperando"] = True
        lei = E.leitura()
    if lei.get("rodando"):
        ss["ev_esperando"] = True
    frag = st.fragment(_progresso, run_every=2 if lei.get("rodando") else None)
    frag()
    if ss.get("ev_aviso"):
        st.warning(ss["ev_aviso"])
    res = lei.get("resultado")
    a1, a2 = st.columns([3, 1])
    if lei.get("erro"):
        st.error(f"A última leitura falhou: {lei['erro']}")
    if not res:
        a2.button("🔄 Atualizar", key="ev_atualizar", on_click=_ao_atualizar,
                  disabled=bool(lei.get("rodando")))
        return
    a1.caption(f"Atualizado às {lei['fim']:%H:%M} · {chamadas_txt(res['chamadas'])} · "
               f"vale {E.VALIDADE_MIN} min para todos")
    a2.button("🔄 Atualizar", key="ev_atualizar", on_click=_ao_atualizar,
              disabled=bool(lei.get("rodando")))
    for erro in [f"{k}: {v}" for k, v in res["fontes"].items() if v]:
        st.warning(f"⚠️ {erro} — os números desta conta ficaram de fora")
    for av in res["avisos"]:
        st.warning(f"⚠️ {av}")

    # 1. Resumo
    rs = E.resumo(res["envios"])
    fixado = bool(E.SITUACOES_A_ENVIAR_BLING)
    cs = st.columns(4)
    for c, p in zip(cs, E.PLATAFORMAS):
        c.markdown(cartao_html(p, rs[p], res["bling_sits"], fixado), unsafe_allow_html=True)
    st.markdown(total_txt(rs))
    st.caption("Anúncio do Full não entra. «A enviar» = pago e ainda não despachado.")

    # 2. Tabela por produto
    f1, f2, f3 = st.columns([3, 2, 2])
    f1.multiselect("Plataformas", list(E.PLATAFORMAS), default=list(E.PLATAFORMAS), key="ev_plat",
                   on_change=_ao_mudar_filtro)
    f2.radio("Modalidade", MODALIDADES, key="ev_mod", horizontal=True, on_change=_ao_mudar_filtro)
    f3.radio("Agrupar", AGRUPAR, key="ev_agrupar", horizontal=True, on_change=_ao_mudar_filtro)
    evs, cad = _visiveis()
    junto = (ss.get("ev_agrupar") or AGRUPAR[0]) == "Tudo junto"
    linhas = E.tabela(evs, cad, junto)
    if not linhas:
        st.caption("Nada a enviar com estes filtros.")
    else:
        df = quadro(linhas, junto)
        st.dataframe(_cor(df, linhas), hide_index=True, use_container_width=True,
                     column_config={"Foto": st.column_config.ImageColumn("Foto", width="small")})
        st.caption(f"{len(linhas)} produto(s) · físico em vermelho = menos que o total a enviar · "
                   "SKU sem cadastro no fim, em amarelo")
    b1, b2, b3 = st.columns(3)
    b1.button("🖨 Gerar ordem de separação", key="ev_gerar", on_click=_ao_ordem,
              args=(str(usuario_logado or ""),), disabled=not linhas, type="primary")
    b2.button("⬇ Baixar Excel", key="ev_xlsx_b", on_click=_ao_xlsx, disabled=not linhas)
    if ss.get("ev_xlsx"):
        b3.download_button("💾 Salvar o arquivo", data=ss["ev_xlsx"], key="ev_xlsx_salvar",
                           file_name=f"envios_do_dia_{agora:%d-%m_%Hh%M}.xlsx", on_click="ignore",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # 3. A ordem de separação
    if ss.get("ev_ordem"):
        import streamlit.components.v1 as _cmp
        st.markdown("#### 🖨 Ordem de separação")
        o1, o2 = st.columns(2)
        o1.download_button("⬇ Baixar a ordem (abre no navegador para imprimir)", data=ss["ev_ordem"],
                           file_name=f"ordem_separacao_{agora:%d-%m_%Hh%M}.html", mime="text/html",
                           key="ev_ordem_salvar", on_click="ignore")
        o2.button("Fechar a ordem", key="ev_ordem_fechar", on_click=lambda: ss.pop("ev_ordem", None))
        _cmp.html(ss["ev_ordem"], height=720, scrolling=True)

    _conferencia(res)


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import timedelta, timezone
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    NOME = "Porta 2 Relógio + Jóias"
    AG = datetime(2026, 12, 25, 9, 30, tzinfo=timezone(timedelta(hours=-3)))
    # A cadeia real: o envio sai de `ml_a_enviar`/`shopee_a_enviar`, não escrito à mão.
    _peds = [{"id": 1, "status": "paid", "tags": [], "shipping": {"id": 9},
              "order_items": [{"quantity": 3, "item": {"id": "MLB1", "title": NOME, "seller_sku": "MS-1"}}]}]
    _ml, _ = E.ml_a_enviar("ml1", _peds, {"9": {"status": "ready_to_ship", "logistic_type": "self_service"}},
                           AG.date(), AG.tzinfo)
    _sh, _ = E.shopee_a_enviar("shp1", [{"order_sn": "A", "order_status": "READY_TO_SHIP",
                                         "shipping_carrier": "Entrega Diária", "ship_by_date": int(AG.timestamp()),
                                         "item_list": [{"item_name": NOME, "model_sku": "XX-9",
                                                        "model_quantity_purchased": 2}]}], AG.date(), AG.tzinfo)
    EVS = _ml + _sh
    RS = E.resumo(EVS)
    c_ml = cartao_html("ML", RS["ML"])
    c_sh = cartao_html("Shopee", RS["Shopee"])
    ok("cartão ML: pedidos, unidades, Flex e demais", "1 pedido · 3 un." in c_ml and "⚡ Flex: 1 pedido · 3 un." in c_ml
       and "📦 Demais envios: 0 pedidos · 0 un." in c_ml)
    ok("cartão Shopee: o canal não reconhecido aparece com o NOME REAL, e o prazo de hoje",
       "❓ canal não reconhecido: Entrega Diária — 1 pedido · 2 un." in c_sh and "⏰ 1 com coleta" in c_sh)
    c_si = cartao_html("Shein", RS["Shein"], [("Shein", 6, "Em aberto", 4)], bling_fixado=False)
    ok("cartão Shein sem situação confirmada: diz que aguarda e mostra as encontradas",
       "aguardando confirmação" in c_si and "Em aberto: 4" in c_si)
    ok("total e chamadas", total_txt(RS) == "**Total a enviar: 2 pedidos · 5 un.**"
       and chamadas_txt({"ML": 3, "Shopee": 2}) == "5 chamadas (ML 3 · Shopee 2)")
    _cad = {"MS-1": {"nome": NOME, "foto": "F1", "fisico": 1}}
    _l = E.tabela(EVS, _cad)
    df = quadro(_l, False)
    ok("quadro: foto em URL do Drive, físico com ⚠️ quando falta, sem cadastro marcado",
       df.loc[0, "Foto"].startswith("https://drive.google.com/thumbnail?id=F1")
       and df.loc[0, "Físico"] == "⚠️ 1" and df.loc[1, "Produto"].startswith("⚠️ sem cadastro")
       and df.loc[1, "Físico"] == "—" and list(df.columns)[-2:] == ["Total", "Físico"])
    _html = _cor(df, _l).to_html()
    ok("quadro: físico em VERMELHO quando falta, linha sem cadastro em amarelo",
       "rgba(255,80,80,.35)" in _html and "rgba(240,192,96,.25)" in _html and ">None<" not in _html and df.loc[1, "Foto"] == "")
    ok("quadro «tudo junto»: sem as colunas por plataforma", "ML ⚡Flex" not in quadro(E.tabela(EVS, _cad, True), True))

    # Os callbacks, com a leitura pronta e o nome real.
    class _SS(dict):
        def __getattr__(self, k):
            return self[k]
    ss = _SS()
    st.session_state = ss
    with E._TRAVA:
        E._LEITURA.clear()
        E._LEITURA.update({"rodando": False, "inicio": AG, "fim": AG,
                           "resultado": {"envios": EVS, "cadastro": _cad}})
    ss["ev_plat"], ss["ev_mod"], ss["ev_agrupar"] = ["ML", "Shopee"], "⚡ Flex", "Por plataforma"
    _ao_ordem("Léo")
    ok("gerar ordem: respeita o filtro (só Flex → só o ML) e leva o usuário",
       "ORDEM DE SEPARAÇÃO — ML" in ss["ev_ordem"] and "SHOPEE" not in ss["ev_ordem"]
       and "por Léo" in ss["ev_ordem"] and NOME in ss["ev_ordem"])
    ss["ev_mod"] = "📦 Demais envios"
    _ao_ordem("Léo")
    ok("gerar ordem sem nada no filtro: avisa, e não abre folha vazia", ss["ev_ordem"] == ""
       and "nada a enviar" in ss["ev_aviso"])
    ss["ev_mod"] = "Todas"
    _ao_xlsx()
    ok("baixar Excel: gera o arquivo do que está na tela", ss["ev_xlsx"][:2] == b"PK")
    # OS FILTROS (Testador, 25/12), pela cadeia dos callbacks.
    ss["ev_mod"] = "⚡ Flex"
    _ao_ordem("Léo")
    _ao_xlsx()
    _ao_mudar_filtro()
    ok("mudar o filtro: a ordem e o Excel do filtro anterior somem (não se imprime o velho)",
       "ev_ordem" not in ss and "ev_xlsx" not in ss)
    ss["ev_plat"] = []
    _evs_v, _ = _visiveis()
    _ao_ordem("Léo")
    ok("nenhuma plataforma no filtro: nada a enviar, e a ordem não abre",
       _evs_v == [] and ss["ev_ordem"] == "" and "nada a enviar" in ss["ev_aviso"])
    del ss["ev_plat"]
    ss["ev_mod"] = "Todas"
    ok("antes de o filtro existir: todas as plataformas", len(_visiveis()[0]) == len(EVS))
    with E._TRAVA:
        E._LEITURA.clear()
        E._LEITURA["rodando"] = True
    _ao_atualizar()
    ok("atualizar com uma leitura rodando: avisa, não começa outra", "em andamento" in ss["ev_aviso"])
    with E._TRAVA:
        E._LEITURA.clear()
    print(f"{falhas} falha(s)")
    sys.exit(1 if falhas else 0)
