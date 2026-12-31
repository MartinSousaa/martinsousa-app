"""pouco_estoque_tela.py — a sub-aba «Pouco estoque» de 📣 Anúncios (21/12).

Quatro blocos (layout aprovado na Triagem): 1. busca + filtro; 2. a tabela
com vendas, ranking e «Sugerido»; 3. o físico, os cartões e os botões;
4. «Em acompanhamento». A regra mora em `pouco_estoque`; aqui só a tela.

Nada de rede ao desenhar (Regra 8): a leitura das vendas e a aplicação
rodam em segundo plano (`pouco_estoque.disparar_leitura`/`disparar`), e a
planilha só se lê no clique.
"""
import streamlit as st

import anuncios_tela as _at
import pouco_estoque as _pe

LEGENDA = "Só Mercado Livre e Shopee. Anúncio do Full fica de fora."


# ── Puras ─────────────────────────────────────────────────────────────────────
def id_linha(l):
    return f"{l['conta']}|{l['item']}|{l['variacao']}"


def linhas_do_indice(indice, achados, fisico=None):
    """Uma linha por variação (ou anúncio sem variação) dos anúncios achados,
    tirada do índice. `fisico(conta, item, var)` preenche o físico do
    cadastro. Pura."""
    import indice_anuncios as _ix
    c = {n: i for i, n in enumerate(_ix.COLUNAS)}
    alvo = {(a["conta"], a["item"]): a for a in achados if a.get("conta")}
    fora = []
    for r in indice:
        r = list(r) + [""] * (len(_ix.COLUNAS) - len(r))
        conta = _at._CONTA_DO_INDICE.get(str(r[c["Conta"]]))
        item = _pe._txt(r[c["ID do anúncio"]])
        a = alvo.get((conta, item))
        if a is None:
            continue
        var = _pe._txt(r[c["ID da variação"]])
        fora.append({"marcado": False, "foto": a.get("foto") or _pe._txt(r[c["Foto"]]),
                     "plataforma": str(r[c["Plataforma"]]), "conta": conta, "item": item,
                     "variacao": var, "var_txt": _pe._txt(r[c["Variação"]]),
                     "titulo": str(r[c["Título"]]), "status": _pe._txt(r[c["Status"]]),
                     "estoque": _pe._int(r[c["Estoque"]]),
                     "fisico_cad": fisico(conta, item, var) if fisico else None,
                     "v30": None, "v60": None, "total": None, "criterio": "", "vendas_ref": 0,
                     "full": False, "lido": False, "ranking": None, "sugerido": 0})
    return fora


def com_leitura(linhas, lidos):
    """Absorve a leitura das plataformas (estoque e status DE AGORA, Full,
    vendas). O Full sai da marca. Pura (muda as linhas)."""
    for l in linhas:
        x = lidos.get(_pe.chave(l))
        if x is None:
            continue
        l.update({"v30": x.get("v30"), "v60": x.get("v60"), "total": x.get("total"),
                  "criterio": x.get("criterio", ""), "vendas_ref": x.get("vendas_ref", 0),
                  "full": bool(x.get("full")), "lido": True})
        if x.get("estoque") is not None:
            l["estoque"] = x["estoque"]
        if x.get("status"):
            l["status"] = x["status"]
        if l["full"]:
            l["marcado"] = False
            l["sugerido"] = 0
    return linhas


def sugerir_nas_linhas(linhas, fisico):
    """Põe o «Sugerido» e o ranking nos marcados (desmarcado: 0). Pura."""
    marc = [l for l in linhas if l["marcado"] and not l["full"]]
    cotas = _pe.sugerir(fisico, marc)
    rank = {_pe.chave(a): a["ranking"] for a in _pe.ranquear([dict(l) for l in marc])}
    pq = _pe.porque(marc, cotas, fisico)
    for l in linhas:
        l["sugerido"] = cotas.get(_pe.chave(l), 0)
        l["ranking"] = rank.get(_pe.chave(l))
        l["porque"] = pq.get(_pe.chave(l), "")
    return linhas


def cartoes(linhas, fisico):
    """(marcados, soma do sugerido, ficam fora do ar). Pura."""
    marc = [l for l in linhas if l["marcado"]]
    return len(marc), sum(_pe._int(l["sugerido"]) for l in marc), sum(
        1 for l in marc if not _pe._int(l["sugerido"]))


def fisico_sugerido(linhas):
    """(físico | None, aviso) dos marcados pelo cadastro: um valor só, se
    todos concordam; senão None e o porquê. Pura."""
    vals = {l["fisico_cad"] for l in linhas if l["marcado"]}
    if not vals:
        return None, ""
    if None in vals:
        return None, "algum anúncio marcado não está ligado a um produto do cadastro — digite o físico"
    if len(vals) > 1:
        return None, (f"os marcados apontam para produtos com físicos diferentes ({sorted(vals)}) — "
                      "confira se são o mesmo produto e digite o físico")
    return vals.pop(), ""


def pode_aplicar(linhas, fisico, controlados):
    """(True, "") ou (False, o motivo). Soma acima do físico bloqueia. Pura."""
    marc = [l for l in linhas if l["marcado"]]
    if not marc:
        return False, "marque os anúncios do produto"
    if fisico is None or _pe._int(fisico) < 1:
        return False, "digite o estoque físico (1 ou mais)"
    if any(not l["lido"] for l in marc):
        return False, "clique em ✨ Sugerir divisão: o Studio lê o estoque e as vendas de agora antes"
    if any(l["full"] for l in marc):
        return False, "anúncio do Full marcado — fica fora do controle"
    em_grupo = [l for l in marc if _pe.fora_do_controle(l, controlados)]
    if em_grupo:
        return False, (f"{len(em_grupo)} marcado(s) já estão em outro grupo em acompanhamento — "
                       "encerre aquele grupo antes")
    soma = sum(_pe._int(l["sugerido"]) for l in marc)
    if soma > _pe._int(fisico):
        return False, f"a soma do sugerido ({soma}) passa do físico ({_pe._int(fisico)})"
    if not soma:
        return False, "nenhum anúncio com sugerido maior que 0"
    return True, ""


# ── Cliques ───────────────────────────────────────────────────────────────────
def _agora():
    import placar_core as _pc
    return _pc.agora_br()


def _dono():
    """A sessão que pediu a leitura: o resultado (que mora no processo, de
    todos) só entra na tela de quem pediu."""
    ss = st.session_state
    if not ss.get("pe_dono"):
        import uuid
        ss["pe_dono"] = uuid.uuid4().hex
    return ss["pe_dono"]


def _versao():
    st.session_state["pe_v"] = st.session_state.get("pe_v", 0) + 1


def _ao_buscar():
    ss = st.session_state
    texto = str(ss.get("pe_busca") or "").strip()
    if not texto:
        ss["pe_aviso"] = "digite o nome do produto, SKU ou nº do anúncio"
        return
    anuncios, aba, erro = _at._base()
    if erro:
        ss["pe_aviso"] = erro
        return
    achados = [a for a in _at.buscar(anuncios, texto) if a.get("conta")]
    import indice_anuncios as _ix
    fis = _pa_fisico()
    ss["pe_linhas"] = linhas_do_indice(_ix.linhas(), achados, fis)
    ss["pe_aviso"] = "" if ss["pe_linhas"] else f"nada achado no {aba} para «{texto}»"
    ss["pe_produto"] = texto
    ss["pe_fisico"] = None                        # o produto novo traz o físico dele
    ss.pop("pe_armado", None)
    try:
        ss["pe_estado"] = _pe.ler_estado()
    except Exception as e:
        ss["pe_estado"] = None
        ss["pe_aviso"] = f"não li os grupos do Pouco estoque ({type(e).__name__}) — o Aplicar fica travado"
    _versao()


def _pa_fisico():
    import pausar_anuncios as _pa
    return _pa._fisico_padrao()


def _ao_sugerir():
    ss = st.session_state
    linhas = ss.get("pe_linhas") or []
    marc = [l for l in linhas if l["marcado"]]
    if not marc:
        ss["pe_aviso"] = "marque os anúncios do produto"
        return
    falta = [l for l in marc if not l["lido"]]
    if falta:
        if _pe.disparar_leitura([{k: l[k] for k in ("conta", "item", "variacao")} for l in falta],
                                _agora(), _dono()):
            ss["pe_lendo"] = True
        else:
            ss["pe_aviso"] = "uma leitura já está em andamento (de outra pessoa?) — aguarde"
        return
    f = ss.get("pe_fisico")
    if f is None:
        ss["pe_aviso"] = "digite o estoque físico"
        return
    sugerir_nas_linhas(linhas, _pe._int(f))
    _versao()


def _ao_armar(qual):
    ss = st.session_state
    linhas = ss.get("pe_linhas") or []
    marc = [dict(l) for l in linhas if l["marcado"]]
    ss["pe_armado"] = (qual, marc, _pe._int(ss.get("pe_fisico")),
                       str(ss.get("pe_produto") or "").strip() or marc[0]["titulo"])


def _desarmar():
    st.session_state.pop("pe_armado", None)


def _ao_confirmar(quem):
    ss = st.session_state
    qual, marc, fisico, produto = ss.pop("pe_armado")
    agora = _agora()
    grupo = f"PE-{agora:%Y%m%d%H%M%S}"
    cotas = {_pe.chave(l): _pe._int(l["sugerido"]) for l in marc}
    if _pe.disparar(_pe.aplicar, grupo, produto, fisico, marc, cotas, quem, agora,
                    teste=(qual == "teste")):
        ss["pe_lendo"] = True
    else:
        ss["pe_aviso"] = "uma aplicação já está em andamento — aguarde"


def _ao_carregar_grupos():
    ss = st.session_state
    try:
        ss["pe_estado"] = _pe.ler_estado()
        ss["pe_log"] = _pe.ler_log()
        ss["pe_aviso_g"] = ""
    except Exception as e:
        ss["pe_aviso_g"] = f"não li os grupos: {type(e).__name__}"


def _grupo_escolhido():
    ss = st.session_state
    gs = _pe.grupos(ss.get("pe_estado") or [])
    return gs.get(ss.get("pe_grupo")) or []


def _ao_ajustar(quem):
    ss = st.session_state
    ls = _grupo_escolhido()
    if not ls:
        return
    novo = _pe._int(ss.get("pe_novo_fisico"), -1)
    if novo < 0:
        ss["pe_aviso_g"] = "digite o físico novo (0 ou mais)"
        return
    if _pe.disparar(_pe.ajustar, ls, ss.get("pe_log") or [], novo, quem, _agora()):
        ss["pe_lendo"] = True
    else:
        ss["pe_aviso_g"] = "uma aplicação já está em andamento — aguarde"


def _ao_encerrar(quem):
    ss = st.session_state
    ls = _grupo_escolhido()
    ss.pop("pe_enc_armado", None)
    if not ls:
        return
    try:
        _pe.encerrar(ls, quem, _agora())
    except Exception as e:
        ss["pe_aviso_g"] = f"não encerrei: {type(e).__name__}"
        return
    _ao_carregar_grupos()


def _ao_ver_historico():
    import anuncios_historico as _ah
    ss = st.session_state
    ls = _grupo_escolhido()
    _ah._ao_carregar()
    if ls:
        # Só a Operação (multiselect SEM default): Ação e Situação têm default
        # e o Streamlit avisa na tela se o valor vier pelo session_state
        # (medido no navegador, 21/12). Os padrões delas já trazem o Pouco estoque.
        ss["anh_ops"] = [f"Pouco estoque · {ls[0].get('produto') or ''}"]
    ss["anu_sub"] = "Histórico"


def marcar_visiveis(linhas, visiveis, marcar):
    """Marca (ou desmarca) as linhas do filtro; o Full nunca é marcado. Pura."""
    ids = {id_linha(l) for l in visiveis}
    for l in linhas:
        if id_linha(l) in ids:
            l["marcado"] = bool(marcar) and not l["full"]
    return linhas


def _ao_marcar(marcar):
    ss = st.session_state
    linhas = ss.get("pe_linhas") or []
    contas = tuple(c for c in _at.NOMES_CONTA if _at.NOMES_CONTA[c] in (ss.get("pe_f_contas") or []))
    marcar_visiveis(linhas, _at.filtrar_linhas(linhas, _at._mapa_ativos(), ss.get("pe_f_status") or "Todos",
                                               contas), marcar)
    _versao()


def _absorver(l, cols):
    if "☐" in cols:
        quer = bool(cols["☐"])
        if quer and l["full"]:
            st.session_state["pe_aviso"] = f"{l['item']}: {_pe.FULL}"
            l["marcado"] = False
            return True
        l["marcado"] = quer
    if "Sugerido" in cols:
        novo = max(0, _pe._int(cols["Sugerido"]))
        if novo != _pe._int(l["sugerido"]):
            l["sugerido"] = novo
            l["porque"] = "ajustado à mão"
            return True                   # o «Por quê» muda: refaz a tabela
    return False


# ── O desenho ─────────────────────────────────────────────────────────────────
def _progresso():
    """O andamento da leitura/aplicação: pulso de 2 s só enquanto roda."""
    ss = st.session_state
    lei, apl = _pe.leitura(), _pe.aplicando()
    if lei.get("rodando"):
        st.info(f"⏳ Lendo estoque e vendas de 60 dias nas plataformas… "
                f"{lei.get('feitos', 0)} de {lei.get('total', 0)} conta(s)")
        return
    if apl.get("rodando"):
        st.info("⏳ Mexendo no estoque dos anúncios… (cada anúncio é relido depois)")
        return
    if ss.pop("pe_lendo", False):
        if lei.get("resultado") is not None and lei.get("pedido") == _dono():
            com_leitura(ss.get("pe_linhas") or [], lei["resultado"])
            sugerir_nas_linhas(ss.get("pe_linhas") or [], _pe._int(ss.get("pe_fisico")))
            ss["pe_aviso"] = f"leitura com erro: {lei['erro']}" if lei.get("erro") else ""
            with _pe._TRAVA:
                _pe._LEITURA["pedido"] = "absorvida"      # a mesma leitura não entra duas vezes
            _versao()
        else:
            ss["pe_recarregar"] = True            # aplicou/ajustou: relê os grupos uma vez
        st.rerun(scope="app")


def secao(usuario_logado):
    ss = st.session_state
    quem = str(usuario_logado or "")
    lei, apl = _pe.leitura(), _pe.aplicando()
    if ss.pop("pe_recarregar", False):
        _ao_carregar_grupos()                     # UMA leitura, depois de uma aplicação
    vivo = bool(lei.get("rodando") or apl.get("rodando") or ss.get("pe_lendo"))
    st.fragment(_progresso, run_every="2s" if vivo else None)()
    # 1. Busca + filtro.
    st.caption(LEGENDA)
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    c1.text_input("Buscar o produto", key="pe_busca",
                  placeholder="nome do produto, SKU ou nº do anúncio (ex.: gato da sorte)")
    c2.button("🔎 Buscar", key="pe_buscar", on_click=_ao_buscar)
    f1, f2 = st.columns([2, 5])
    f1.radio("Mostrar", _at.FILTROS_BX, key="pe_f_status", horizontal=True, index=2,
             help=_at.ROTULO_INATIVOS)
    f2.pills("Contas", list(_at.NOMES_CONTA.values()), selection_mode="multi",
             default=list(_at.NOMES_CONTA.values()), key="pe_f_contas")
    if ss.get("pe_aviso"):
        st.warning(ss["pe_aviso"])
    linhas = ss.get("pe_linhas") or []
    if linhas:
        _tabela(linhas, quem)
    st.divider()
    _acompanhamento(quem)


def _tabela(linhas, quem):
    import pandas as pd
    ss = st.session_state
    contas = tuple(c for c in _at.NOMES_CONTA if _at.NOMES_CONTA[c] in (ss.get("pe_f_contas") or []))
    fs = ss.get("pe_f_status") or "Todos"
    vis = _at.filtrar_linhas(linhas, _at._mapa_ativos(), fs, contas)
    # 2. A tabela.
    sig = f"{fs}_{'-'.join(contas)}"

    def montar(ls):
        return pd.DataFrame([{
            "☐": l["marcado"], "Foto": l.get("foto") or "",
            "Conta": _at.NOMES_CONTA.get(l["conta"], l["conta"]), "Nº do anúncio": l["item"],
            "Variação": l["var_txt"] or l["variacao"], "Título": l["titulo"], "Status": l["status"],
            "30d": l["v30"], "60d": l["v60"], "Total": l["total"],
            "Critério": l["criterio"] if l["criterio"] in ("60d", "total") else (l["criterio"] or ""),
            "Estoque no anúncio": l["estoque"], "Físico (cadastro)": l["fisico_cad"],
            "Ranking": l["ranking"], "Sugerido": int(l["sugerido"]), "Por quê": l.get("porque", ""),
            "Situação": _pe.FULL if l["full"] else ("" if l["lido"] else "não lido ainda")}
            for l in ls])
    if vis:
        _at._editor_por_id("pe_ed_cong", f"pe_ed_{ss.get('pe_v', 0)}_{sig}", vis, id_linha, montar,
                           ("☐", "Sugerido"),
                           {"Sugerido": st.column_config.NumberColumn(min_value=0, step=1),
                            "Nº do anúncio": st.column_config.TextColumn(),
                            "Variação": st.column_config.TextColumn()},
                           _absorver)
    else:
        st.info(f"Nenhum anúncio em «{fs}» nas contas escolhidas.")
    k1, k2 = st.columns(2)
    k1.button("☑ Marcar todos do filtro", key="pe_marcar_todos", on_click=_ao_marcar, args=(True,),
              help="o Full nunca é marcado")
    k2.button("☐ Desmarcar todos do filtro", key="pe_desmarcar", on_click=_ao_marcar, args=(False,))
    # 3. Físico, cartões e botões.
    fis, aviso_f = fisico_sugerido(linhas)
    if ss.get("pe_fisico") is None and fis is not None:
        ss["pe_fisico"] = int(fis)                # antes do widget: o cadastro preenche
    a1, a2 = st.columns([1, 2])
    a1.number_input("Estoque físico (cadastro do Studio)", min_value=0, step=1, key="pe_fisico",
                    help="vem do cadastro de produtos; pode ser editado à mão")
    a2.text_input("Nome do produto (aparece no acompanhamento e no Histórico)", key="pe_produto")
    if aviso_f:
        st.caption(f"⚠️ {aviso_f}")
    elif fis is not None and ss.get("pe_fisico") is not None and _pe._int(ss["pe_fisico"]) != fis:
        st.caption(f"O cadastro diz {fis}; está valendo o digitado.")
    fisico = ss.get("pe_fisico")
    n, soma, fora = cartoes(linhas, fisico)
    m1, m2, m3 = st.columns(3)
    m1.metric("Marcados", n)
    m2.metric("Soma do sugerido", f"{soma} de {_pe._int(fisico) if fisico is not None else '—'}")
    m3.metric("Ficam fora do ar", fora)
    est = ss.get("pe_estado")
    if est is None:
        pode, motivo = False, "não li os grupos do Pouco estoque — busque de novo"
    else:
        pode, motivo = pode_aplicar(linhas, fisico, _pe.sob_controle(est))
    armado = ss.get("pe_armado")
    if armado:
        qual, marc, fisico_a, produto = armado
        plano = _pe.plano_inicial(marc, {_pe.chave(l): _pe._int(l["sugerido"]) for l in marc})
        if qual == "teste":
            plano = [p for p in plano if p[2] > 0][:1]
        st.warning(f"Confirma? **{produto}** · físico {fisico_a} · "
                   + ("TESTE: só o primeiro anúncio (o grupo não é criado)" if qual == "teste"
                      else f"{len(marc)} anúncio(s) entram em acompanhamento") + ". Confira:")
        st.dataframe(pd.DataFrame([{"Conta": _at.NOMES_CONTA.get(a["conta"], a["conta"]),
                                    "Nº do anúncio": a["item"], "Variação": a.get("var_txt") or a["variacao"],
                                    "Estoque agora": de, "Fica com": para,
                                    "Ação": "sai do ar" if para == 0 else (
                                        "religa" if a.get("status") not in ("active", "NORMAL") else "muda o estoque"),
                                    "Título": a["titulo"]} for a, de, para in plano]),
                     hide_index=True, column_config={"Nº do anúncio": st.column_config.TextColumn()})
        b1, b2 = st.columns(2)
        b1.button("✅ Confirmar", key="pe_sim", type="primary", on_click=_ao_confirmar, args=(quem,))
        b2.button("Cancelar", key="pe_nao", on_click=_desarmar)
    else:
        b1, b2, b3 = st.columns(3)
        b1.button("✨ Sugerir divisão", key="pe_sugerir", on_click=_ao_sugerir,
                  help="lê estoque, status e vendas de agora nas plataformas e divide o físico")
        b2.button("🧪 Testar com 1", key="pe_testar", on_click=_ao_armar, args=("teste",),
                  disabled=not pode)
        b3.button("▶ Aplicar e acompanhar", key="pe_aplicar", type="primary", on_click=_ao_armar,
                  args=("aplicar",), disabled=not pode)
        if not pode:
            st.caption(f"Aplicar: {motivo}")
    apl = _pe.aplicando()
    if apl.get("resultados") or apl.get("erro"):
        if apl.get("erro"):
            st.error(f"Parou: {apl['erro']}")
        res = apl.get("resultados") or []
        ok_ = sum(1 for r in res if r[3])
        st.markdown(f"**Último resultado** ({'teste' if apl.get('teste') else apl.get('nome')}): "
                    f"{ok_} ok, {len(res) - ok_} falha(s)")
        st.dataframe(pd.DataFrame([{"Anúncio": _pe._nome(a), "De": de, "Para": para,
                                    "Ok": "sim" if okk else "NÃO", "Mensagem": msg}
                                   for a, de, para, okk, msg in res]), hide_index=True)


def _acompanhamento(quem):
    import pandas as pd
    ss = st.session_state
    st.markdown("#### Em acompanhamento")
    st.button("📂 Carregar grupos", key="pe_carregar", on_click=_ao_carregar_grupos,
              help="Lê os grupos e o que a rotina de 15 min registrou")
    if ss.get("pe_aviso_g"):
        st.warning(ss["pe_aviso_g"])
    estado, log = ss.get("pe_estado"), ss.get("pe_log")
    if estado is None or log is None:
        return
    st.checkbox("Mostrar os encerrados", key="pe_ver_enc")
    gs = {g: ls for g, ls in _pe.grupos(estado).items()
          if ss.get("pe_ver_enc") or _pe.status_do_grupo(ls) != _pe.ENCERRADO}
    if not gs:
        st.info("Nenhum grupo em acompanhamento.")
        return
    res = [_pe.resumo_grupo(ls, log) for ls in gs.values()]
    st.dataframe(pd.DataFrame([{"Produto": r["produto"], "Físico inicial": r["fisico"],
                                "Vendido": r["vendido"], "Restante": r["restante"],
                                "Anúncios no ar (cota)": r["no_ar"],
                                "Última conferência": r["conferido"] or "—",
                                "Situação": r["situacao"]} for r in res]),
                 hide_index=True, use_container_width=True)
    rot = {f"{r['produto']} · {r['grupo']}": r["grupo"] for r in res}
    esc = st.selectbox("Grupo", list(rot), key="pe_grupo_rot")
    ss["pe_grupo"] = rot.get(esc)
    ls = gs.get(ss["pe_grupo"]) or []
    avisos = [l for l in ls if _pe.parado(l)]
    for l in avisos:
        st.warning(f"⚠️ {l.get('aviso')}")
    vend = _pe.vendido_por_anuncio(log, ss["pe_grupo"])
    with st.expander("Anúncios do grupo e vendas", expanded=bool(avisos)):
        st.dataframe(pd.DataFrame([{"Anúncio": _pe._nome(l), "Título": l.get("titulo"),
                                    "Cota": _pe._int(l.get("cota")), "Vendido no grupo": vend.get(_pe.chave(l), 0),
                                    "Estoque de antes (fictício)": l.get("estoque_antes"),
                                    "Aviso": l.get("aviso")} for l in ls]), hide_index=True)
        evs = [r for r in log if _pe._txt(r.get("grupo")) == ss["pe_grupo"]]
        st.dataframe(pd.DataFrame([{k: r.get(k) for k in ("quando", "acao", "conta", "item", "variacao",
                                                          "pedido", "qtd", "de", "para", "resultado")}
                                   for r in evs[-200:]]), hide_index=True)
    g1, g2, g3, g4 = st.columns([1, 1, 1, 1], vertical_alignment="bottom")
    g1.number_input("Físico novo", min_value=0, step=1, key="pe_novo_fisico", value=None)
    g2.button("Ajustar físico", key="pe_ajustar", on_click=_ao_ajustar, args=(quem,),
              help="Grava o físico novo e refaz a divisão AGORA (também retoma o grupo parado)")
    if ss.get("pe_enc_armado") == ss["pe_grupo"]:
        g3.button("✅ Confirmar encerrar", key="pe_enc_sim", type="primary", on_click=_ao_encerrar,
                  args=(quem,))
    else:
        g3.button("Encerrar", key="pe_encerrar", on_click=lambda: ss.__setitem__("pe_enc_armado", ss["pe_grupo"]),
                  help="O Studio para de acompanhar; os anúncios ficam como estão")
    g4.button("Ver no Histórico", key="pe_hist", on_click=_ao_ver_historico)


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    import indice_anuncios as _ix
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # O índice com o pior nome real (Regra 13), uma linha por variação.
    def lin(plat, conta, item, var, tit, status, est, sku=""):
        r = [""] * len(_ix.COLUNAS)
        c = {n: i for i, n in enumerate(_ix.COLUNAS)}
        r[c["Plataforma"]], r[c["Conta"]], r[c["ID do anúncio"]] = plat, conta, item
        r[c["ID da variação"]], r[c["Título"]], r[c["Status"]], r[c["Estoque"]] = var, tit, status, est
        r[c["SKU da plataforma"]] = sku
        return r
    TIT = "Porta 2 Relógio + Jóias"
    IX = [lin("Mercado Livre", "ML2", 4000000001, "", TIT, "paused", 100, "PRJ"),
          lin("Shopee", "SHP1", 22, 7, TIT + " Preto", "NORMAL", 50, "PRJ-P"),
          lin("Shopee", "SHP1", 22, 8, TIT + " Rosa", "NORMAL", 0, "PRJ-R"),
          lin("Mercado Livre", "ML3", "MLB55", "", "Outro produto", "active", 3)]
    base = _at.anuncios_da_base(list(_ix.COLUNAS), IX)
    achados = _at.buscar(base, TIT)
    ls = linhas_do_indice(IX, achados, lambda c, i, v: 3)
    ok("busca com o nome real acha e abre por variação",
       [(l["conta"], l["item"], l["variacao"]) for l in ls]
       == [("ml2", "4000000001", ""), ("shp1", "22", "7"), ("shp1", "22", "8")])
    ok("físico do cadastro: um valor só", fisico_sugerido([{**l, "marcado": True} for l in ls]) == (3, ""))
    ok("físico do cadastro: valores diferentes pedem para digitar",
       fisico_sugerido([{**ls[0], "marcado": True}, {**ls[1], "marcado": True, "fisico_cad": 5}])[0] is None)
    for l in ls[:2]:
        l["marcado"] = True
    ok("aplicar trava antes de ler as plataformas", not pode_aplicar(ls, 3, set())[0])
    lidos = {("ml2", "4000000001", ""): {"estoque": 100, "status": "paused", "full": False, "v30": 2,
                                          "v60": 2, "total": 10, "vendas_ref": 2, "criterio": "30d"},
             ("shp1", "22", "7"): {"estoque": 50, "status": "NORMAL", "full": False, "v30": 0, "v60": 0,
                                   "total": 40, "vendas_ref": 40, "criterio": "total"},
             ("shp1", "22", "8"): {"estoque": 0, "status": "NORMAL", "full": True, "v30": 0, "v60": 0,
                                   "total": 0, "vendas_ref": 0, "criterio": "total"}}
    ls[2]["marcado"] = True
    com_leitura(ls, lidos)
    ok("leitura: Full sai da marca", not ls[2]["marcado"] and ls[2]["full"])
    sugerir_nas_linhas(ls, 3)
    ok("sugerir: soma = físico, quem vende em 30d leva, o porquê na linha",
       [l["sugerido"] for l in ls] == [3, 0, 0] and ls[0]["ranking"] == 1
       and ls[0]["porque"] == "vende 100% do grupo (30d) → 3 de 3" and "fica fora" in ls[1]["porque"])
    ok("cartões: o que fica com 0 é contado como fora do ar", cartoes(ls, 3) == (2, 3, 1))
    ok("aplicar liberado", pode_aplicar(ls, 3, set()) == (True, ""))
    ls[1]["sugerido"] = 3
    ok("soma acima do físico bloqueia", not pode_aplicar(ls, 3, set())[0]
       and "passa do físico" in pode_aplicar(ls, 3, set())[1])
    ls[1]["sugerido"] = 0
    ok("anúncio já em grupo ativo bloqueia",
       not pode_aplicar(ls, 3, {("ml2", "4000000001", "")})[0])
    ok("Full marcado à mão não entra", _absorver(ls[2], {"☐": True}) and not ls[2]["marcado"])
    marcar_visiveis(ls, ls, True)
    ok("marcar todos do filtro: o Full fica de fora", [l["marcado"] for l in ls] == [True, True, False])
    marcar_visiveis(ls, ls[:1], False)
    ok("desmarcar só os do filtro", [l["marcado"] for l in ls] == [False, True, False])
    # Os cliques, com o session_state de verdade (modo sem servidor).
    ss = st.session_state
    _o = (_at._base, _ix.linhas, _pa_fisico, _pe.ler_estado)
    _at._base = lambda: (base, "índice", "")
    _ix.linhas = lambda: IX
    globals()["_pa_fisico"] = lambda: (lambda c, i, v: 3)
    _pe.ler_estado = lambda: []
    try:
        ss["pe_busca"] = "porta 2 relógio + jóias"        # minúsculo e com o «+» (Regra 13)
        ss["pe_fisico"] = 9
        _ao_buscar()
        _ok_b = (len(ss["pe_linhas"]) == 3 and ss["pe_estado"] == [] and ss["pe_fisico"] is None
                 and ss["pe_produto"] == "porta 2 relógio + jóias" and not ss["pe_aviso"])

        def _quebra():
            raise RuntimeError("fora")
        _pe.ler_estado = _quebra
        _ao_buscar()
        _ok_q = ss["pe_estado"] is None and "travado" in ss["pe_aviso"]
    finally:
        _at._base, _ix.linhas, _pe.ler_estado = _o[0], _o[1], _o[3]
        globals()["_pa_fisico"] = _o[2]
    ok("Buscar: acha pelo nome real, zera o físico e lê os grupos", _ok_b)
    ok("Buscar: sem ler os grupos, o Aplicar trava", _ok_q)
    v0 = ss.get("pe_v", 0)
    _versao()
    ss["pe_armado"] = ("teste", [], 1, "x")
    _desarmar()
    ok("versão sobe; desarmar limpa", ss["pe_v"] == v0 + 1 and "pe_armado" not in ss)
    ss["pe_dono"] = ""
    d1 = _dono()
    ok("dono: um por sessão, estável", d1 and _dono() == d1)
    print(f"\n{falhas} falha(s)")
    sys.exit(1 if falhas else 0)
