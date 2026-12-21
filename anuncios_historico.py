"""anuncios_historico.py — o que o Studio FEZ nos anúncios, por período.

O PEDIDO (dono, 18/12, pela Triagem)
------------------------------------
Saber EXATAMENTE o que o Studio fez em cada plataforma, para reativar só o
que o Studio desativou — nunca o que já estava inativo antes.

A FONTE é só o que o Studio gravou: a memória `anuncios_pausados`
(`pausar_anuncios.memoria`) e o registro da exclusão
(`excluir_anuncios_ml.ler_registro`). O que o Studio NÃO mudou (já estava
inativo, estoque 0, em revisão, erro) só aparece se o filtro de Situação
pedir — e nunca como «desativado».

COMO A MEMÓRIA DIZ O QUE ACONTECEU (lido em `pausar_anuncios`, não suposto)
- desativou/zerou/tirou o Flex = `pausado_em` preenchido (`faixas_pausado`
  só o preenche quando a ação valeu; `linha_de_falha` o deixa vazio, menos
  no Full sem Flex, que a reativação religa);
- reativou = `reativado_em` preenchido (`faixas_reativado` só o preenche com
  «reativado»); a reativação que falhou deixa `reativado_em` vazio e o motivo
  em `resultado`.

CUSTO: lê as duas abas UMA vez, no clique de «Carregar histórico»; os
filtros só recortam o que já está na sessão (nunca rede ao desenhar).
"""
from datetime import datetime

import streamlit as st

from excluir_anuncios_ml import FORMATO_REGISTRO as _FORMATO_REGISTRO   # idem, o registro de exclusões
from pausar_anuncios import FORMATO   # quem GRAVA a memória dita o formato da data
DESATIVOU = "Desativou anúncio"
ZEROU = "Zerou variação"
FLEX = "Tirou Flex (Full)"
REATIVOU = "Reativou"
EXCLUIU = "Excluiu"
POUCO = "Pouco estoque"           # 21/12: cota posta, remanejamento, saída do ar, aviso
ACOES_DO_FILTRO = (DESATIVOU, ZEROU, FLEX, REATIVOU, EXCLUIU, POUCO)

AGUARDANDO = "Aguardando reativação"
REATIVADO = "Reativado"
FALHOU_R = "Falhou ao reativar"
FALHOU_D = "Falhou ao desativar"
NAO_MEXIDO = "Não mexido (já estava assim)"
CONFIRMAR = "Zeragem a confirmar"     # a Shopee aceitou; a rotina relê (conferir_aceitos)
EXCLUIDO = "Excluído"
CANCELADA = "Reativação cancelada"     # reativado_em = NÃO REATIVAR (tela da Reativação, 21/12)
FALHOU_X = "Falhou ao excluir"
POUCO_FEITO = "Feito (Pouco estoque)"
POUCO_FALHOU = "Falhou (Pouco estoque)"
POUCO_AVISO = "Estoque mudou fora do Studio"
SITUACOES = (AGUARDANDO, CONFIRMAR, REATIVADO, FALHOU_R, CANCELADA, EXCLUIDO, POUCO_FEITO, POUCO_AVISO,
             FALHOU_D, FALHOU_X, POUCO_FALHOU, NAO_MEXIDO)
SITUACOES_PADRAO = (AGUARDANDO, CONFIRMAR, REATIVADO, FALHOU_R, CANCELADA, EXCLUIDO, POUCO_FEITO,
                    POUCO_AVISO, POUCO_FALHOU)   # o que o Studio FEZ (e o que ele avisou)

COLUNAS = ("Data/hora", "Operação", "Plataforma", "Conta", "Nº do anúncio", "Variação", "Título",
           "Ação", "Situação", "Estado antes", "Estoque antes", "Reativar em", "Reativado em",
           "Resultado", "Quem")
ESTADO_PT = {"active": "Ativo (ML)", "NORMAL": "Ativo (Shopee)", "estoque": "Variação com estoque",
             "flex": "Full com Flex", "full_sem_flex": "Full com Flex", "flex_pendente": "Full com Flex"}


def _txt(v):
    t = str(v if v is not None else "").strip()
    return t[:-2] if t.endswith(".0") and t[:-2].isdigit() else t


def _quando(txt, formato=FORMATO):
    try:
        return datetime.strptime(str(txt or "").strip(), formato)
    except ValueError:
        return None


def _pausa_valeu(res):
    """O `resultado` que a DESATIVAÇÃO deixa quando deu certo (tela: "";
    programada/«Tentar de novo»: «pausado», a mensagem do Flex ou da
    variação zerada; a conferência das zeradas: ESTOQUE VOLTOU). Pura."""
    import pausar_anuncios as _pa
    m = str(res or "").strip()
    # Full sem Flex: a linha nasce com pausado_em e o motivo («nada mudou»)
    # — espera a reativação religar o Flex, não é falha (27 do ML, 18/12).
    # «pedido aceito pela Shopee»: a zeragem que a rotina ainda confirma.
    return (m in ("", "pausado") or m.startswith(("pausado ", "Flex removido", "Flex já tinha saído",
                                                    _pa.ESTOQUE_VOLTOU, _pa.NADA_FULL,
                                                    getattr(_pa, "ACEITO", "pedido aceito pela Shopee")))
            or (m.startswith("variação ") and " zerada" in m))


def _acao(r):
    import pausar_anuncios as _pa
    antes = str(r.get("status_antes") or "")
    if antes == _pa.ANTES_ESTOQUE:
        return ZEROU
    if antes in (_pa.ANTES_FLEX,) + tuple(_pa.RELIGA_FLEX):
        return FLEX
    if antes:
        return DESATIVOU
    return ZEROU if _txt(r.get("variacao")) else DESATIVOU


def eventos_pouco(log):
    """[evento] do log do Pouco estoque — as AÇÕES do Studio (e o aviso de
    mudança de fora); venda e cancelamento são da plataforma, ficam na tela
    do grupo. Pura."""
    import pouco_estoque as _pe
    fora = []
    for r in log or ():
        acao = str(r.get("acao") or "")
        if acao in (_pe.VENDA, _pe.CANCELOU) or not acao:
            continue
        conta = str(r.get("conta") or "").strip().lower()
        res = str(r.get("resultado") or "")
        if acao == _pe.FORA:
            sit = POUCO_AVISO
        elif acao == _pe.FALHOU or res.startswith("FALHOU"):
            sit = POUCO_FALHOU
        else:
            sit = POUCO_FEITO
        de, para = _txt(r.get("de")), _txt(r.get("para"))
        fora.append({"linha": None, "operacao": f"Pouco estoque · {r.get('produto') or ''}",
                     "conta": conta, "plataforma": "Mercado Livre" if conta.startswith("ml") else "Shopee",
                     "item": _txt(r.get("item")), "variacao": _txt(r.get("variacao")), "titulo": "",
                     "estado_antes": "", "estoque_antes": "", "reativar_em": "", "reativado_em": "",
                     "resultado": f"{acao}" + (f": {de} → {para}" if de or para else "")
                                  + (f" · {res}" if res else ""),
                     "quem": str(r.get("quem") or ""), "data": _quando(r.get("quando"), _pe.FORMATO),
                     "acao": POUCO, "situacao": sit})
    return fora


def eventos(memoria, registro_exclusao=(), pouco=()):
    """[evento] — um por AÇÃO do Studio, na ordem da memória. Cada linha da
    memória rende a desativação (com a data dela) e, se houve, a reativação.
    Linha que o Studio não mudou vira evento só com a situação dela. Pura."""
    import pausar_anuncios as _pa
    dia_op = {}
    for r in memoria:                      # a data da operação, para a linha sem data
        q = _quando(r.get("pausado_em")) or _quando(r.get("pausar_em"))
        lote = str(r.get("lote") or "")
        if q and (lote not in dia_op or q < dia_op[lote]):
            dia_op[lote] = q
    fora = []
    for i, r in enumerate(memoria, 2):
        conta = str(r.get("conta") or "").strip().lower()
        base = {"linha": i, "operacao": str(r.get("lote") or ""), "conta": conta,
                "plataforma": "Mercado Livre" if conta.startswith("ml") else "Shopee",
                "item": _txt(r.get("item")), "variacao": _txt(r.get("variacao")),
                "titulo": str(r.get("titulo") or ""), "estado_antes": str(r.get("status_antes") or ""),
                "estoque_antes": _txt(r.get("estoque_antes")), "reativar_em": str(r.get("reativar_em") or ""),
                "reativado_em": str(r.get("reativado_em") or ""), "resultado": str(r.get("resultado") or ""),
                "quem": str(r.get("quem") or "")}
        pausado = _quando(r.get("pausado_em"))
        reat = _quando(r.get("reativado_em"))
        if pausado:
            if _pa.cancelada(r):
                sit = CANCELADA
            elif reat:
                sit = REATIVADO
            elif _pausa_valeu(r.get("resultado")):
                sit = AGUARDANDO
            else:
                sit = FALHOU_R
            fora.append({**base, "data": pausado, "acao": _acao(r), "situacao": sit})
            if reat:
                fora.append({**base, "data": reat, "acao": REATIVOU, "situacao": REATIVADO})
            continue
        if str(base["estado_antes"]) == _pa.FLEX_PENDENTE or (
                str(r.get("pausar_em") or "").strip() and not base["resultado"]):
            # O Flex que não saiu / a programada que ainda não rodou.
            sit = FALHOU_D if base["resultado"] else AGUARDANDO
            if not base["resultado"]:
                continue                    # programada sem rodar: o Studio ainda não fez nada
        elif base["resultado"].startswith(getattr(_pa, "SEM_EFEITO_VELHO", "a Shopee mostra estoque")):
            sit = CONFIRMAR             # 18/12: a releitura velha; a zeragem valeu (o dono mediu)
        else:
            sit = FALHOU_D if _pa.adianta_repetir(base["resultado"]) else NAO_MEXIDO
        fora.append({**base, "data": dia_op.get(base["operacao"]), "acao": _acao(r), "situacao": sit})
    for r in registro_exclusao or ():
        conta = str(r.get("conta") or "").strip().lower()
        if not conta:
            continue
        okk = str(r.get("ok") or "").strip().upper() in ("TRUE", "SIM", "S", "1", "OK", "VERDADEIRO")
        fora.append({"linha": None, "operacao": "Exclusão", "conta": conta,
                     "plataforma": "Mercado Livre" if conta.startswith("ml") else "Shopee",
                     "item": _txt(r.get("item")), "variacao": "", "titulo": str(r.get("titulo") or ""),
                     "estado_antes": "", "estoque_antes": "", "reativar_em": "", "reativado_em": "",
                     "resultado": str(r.get("mensagem") or ""), "quem": "",
                     "data": _quando(r.get("quando"), _FORMATO_REGISTRO), "acao": EXCLUIU,
                     "situacao": EXCLUIDO if okk else FALHOU_X})
    return fora + eventos_pouco(pouco)


def filtrar(evs, de=None, ate=None, contas=None, acoes=None, operacoes=None, situacoes=None):
    """O recorte dos filtros. `de`/`ate`: date (inclusive). Evento sem data
    só entra quando não há período. None = sem filtro. Pura."""
    fora = []
    for e in evs:
        d = e["data"].date() if e["data"] else None
        if (de or ate) and d is None:
            continue
        if de and d < de or ate and d > ate:
            continue
        if contas is not None and e["conta"] not in contas:
            continue
        if acoes is not None and e["acao"] not in acoes:
            continue
        if operacoes is not None and e["operacao"] not in operacoes:
            continue
        if situacoes is not None and e["situacao"] not in situacoes:
            continue
        fora.append(e)
    return fora


def resumo(evs):
    """[{operação, data, quem, por_conta: {conta: {contagens}}}] na ordem em
    que as operações aparecem. «desativados/zerados/flex» contam o que o
    Studio fez; «pendentes» é o que ainda espera reativação. Pura."""
    ops = {}
    for e in evs:
        o = ops.setdefault(e["operacao"], {"operacao": e["operacao"], "data": e["data"],
                                           "quem": {}, "por_conta": {}})
        if e["data"] and (o["data"] is None or e["data"] < o["data"]):
            o["data"] = e["data"]
        if e["quem"]:
            o["quem"][e["quem"]] = o["quem"].get(e["quem"], 0) + 1
        c = o["por_conta"].setdefault(e["conta"], {"desativados": 0, "zerados": 0, "flex": 0,
                                                   "reativados": 0, "pendentes": 0, "excluidos": 0,
                                                   "falhas": 0, "a_confirmar": 0, "pouco": 0})
        chave = {DESATIVOU: "desativados", ZEROU: "zerados", FLEX: "flex", REATIVOU: "reativados",
                 EXCLUIU: "excluidos", POUCO: "pouco"}[e["acao"]]
        if e["situacao"] == CONFIRMAR:
            c["a_confirmar"] += 1
        elif e["situacao"] in (FALHOU_D, FALHOU_R, FALHOU_X, POUCO_FALHOU):
            c["falhas"] += 1
            if e["situacao"] == FALHOU_R:          # desativou, e a reativação falhou
                c[chave] += 1
                c["pendentes"] += 1
        elif e["situacao"] != NAO_MEXIDO:
            c[chave] += 1
            c["pendentes"] += e["situacao"] == AGUARDANDO
    fora = []
    for o in ops.values():
        quem = max(o["quem"], key=o["quem"].get) if o["quem"] else ""
        fora.append({**o, "quem": quem})
    return fora


def linhas_da_tabela(evs, nomes_conta):
    """As linhas da tabela/Excel, na ordem de COLUNAS. Pura."""
    return [[e["data"].strftime(FORMATO) if e["data"] else "", e["operacao"], e["plataforma"],
             nomes_conta.get(e["conta"], e["conta"]), e["item"], e["variacao"], e["titulo"],
             e["acao"], e["situacao"], ESTADO_PT.get(e["estado_antes"], e["estado_antes"]),
             e["estoque_antes"], e["reativar_em"], e["reativado_em"], e["resultado"], e["quem"]]
            for e in evs]


def xlsx(linhas):
    """Bytes do .xlsx (modo rápido). Texto é texto: ID longo não vira 2,29E+10."""
    import io
    import openpyxl
    from openpyxl.cell import WriteOnlyCell
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet("Histórico")
    ws.append(list(COLUNAS))
    for r in linhas:
        cels = []
        for v in r:
            cel = WriteOnlyCell(ws, value=v)
            if isinstance(v, str):
                cel.data_type = "s"
            cels.append(cel)
        ws.append(cels)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def para_reativacao(evs, operacoes_pendentes):
    """(rótulo da operação na Reativação, {chave: (marcado, reativar_em)}, erro, operação)
    — os eventos filtrados que AINDA esperam reativação, se forem de UMA
    operação (a Reativação mostra uma operação por vez). `operacoes_pendentes`
    = `pausar_anuncios.operacoes(memória)`. Pura."""
    alvo = [e for e in evs if e["situacao"] in (AGUARDANDO, FALHOU_R) and e["acao"] != REATIVOU]
    if not alvo:
        return "", {}, "Nenhum anúncio aguardando reativação no filtro.", ""
    ops = {e["operacao"] for e in alvo}
    if len(ops) > 1:
        return "", {}, f"O filtro tem {len(ops)} operações — escolha uma no filtro «Operação».", ""
    op = ops.pop()
    n = dict(operacoes_pendentes).get(op)
    if n is None:
        return "", {}, f"A operação «{op or '(sem nome)'}» não tem pendentes na Reativação.", op
    return (f"{op or '(sem nome)'} · {n} anúncio(s)",
            {(e["conta"], e["item"], e["variacao"]): (True, e["reativar_em"]) for e in alvo}, "", op)


# ── A tela ───────────────────────────────────────────────────────────────────
def _ao_carregar():
    import excluir_anuncios_ml as _exc
    import pausar_anuncios as _pa
    ss = st.session_state
    try:
        mem = _pa.memoria()
    except Exception as e:
        ss["anh_aviso"] = f"Não li a memória dos anúncios: {type(e).__name__}"
        return
    reg, erro = _exc.ler_registro()
    avisos = [f"Sem as exclusões: {erro}"] if erro else []
    try:
        import pouco_estoque as _pe
        pouco = _pe.ler_log()
    except Exception as e:
        pouco = []
        avisos.append(f"Sem o Pouco estoque: {type(e).__name__}")
    ss["anh_mem"] = mem
    ss["anh_evs"] = eventos(mem, reg, pouco)
    ss["anh_aviso"] = " · ".join(avisos)
    ss.pop("anh_xlsx", None)


def _filtros_atuais():
    ss = st.session_state
    import anuncios_tela as _at
    contas = [c for c, n in _at.NOMES_CONTA.items() if n in (ss.get("anh_contas") or [])]
    return dict(de=ss.get("anh_de"), ate=ss.get("anh_ate"), contas=contas,
                acoes=list(ss.get("anh_acoes") or []), operacoes=list(ss.get("anh_ops") or []) or None,
                situacoes=list(ss.get("anh_sit") or []))


def _ao_gerar_xlsx():
    import anuncios_tela as _at
    ss = st.session_state
    evs = filtrar(ss.get("anh_evs") or [], **_filtros_atuais())
    ss["anh_xlsx"] = {"dados": xlsx(linhas_da_tabela(evs, _at.NOMES_CONTA)), "n": len(evs),
                      "chave": repr(_filtros_atuais())}


def _ao_ir_reativacao():
    import pausar_anuncios as _pa
    ss = st.session_state
    mem = ss.get("anh_mem") or []
    evs = filtrar(ss.get("anh_evs") or [], **_filtros_atuais())
    rot, marcas, erro, op = para_reativacao(evs, _pa.operacoes(mem))
    if erro:
        # PERTO do botão (19/12, navegador real): no topo da seção o aviso ficava
        # fora da tela e o clique parecia não fazer nada.
        ss["anh_aviso_ir"] = (erro, repr(_filtros_atuais()))
        return
    pend = [r for r in _pa.pendentes(mem) if str(r.get("lote") or "") == op]
    import anuncios_tela as _at
    ss["anu_mem"] = mem
    ss["anu_op"] = rot
    ss["anu_marc_r"] = {_at._chave_r(r): marcas.get(_at._chave_r(r),
                                                    (False, str(r.get("reativar_em") or "")))
                        for r in pend}
    ss["anu_sub"] = "Reativação"
    ss["anh_aviso"] = ""
    ss.pop("anh_aviso_ir", None)


def secao():
    """A sub-aba Histórico."""
    import anuncios_tela as _at
    ss = st.session_state
    st.button("📂 Carregar histórico", key="anh_carregar", on_click=_ao_carregar,
              help="Lê o que o Studio gravou (desativações, reativações e exclusões)")
    if ss.get("anh_aviso"):
        st.warning(ss["anh_aviso"])
    evs = ss.get("anh_evs")
    if evs is None:
        return
    datas = [e["data"].date() for e in evs if e["data"]]
    c1, c2, c3 = st.columns([1, 1, 3])
    c1.date_input("De", value=min(datas) if datas else None, key="anh_de", format="DD/MM/YYYY")
    c2.date_input("Até", value=max(datas) if datas else None, key="anh_ate", format="DD/MM/YYYY")
    c3.pills("Plataforma/Conta", list(_at.NOMES_CONTA.values()), selection_mode="multi",
             default=list(_at.NOMES_CONTA.values()), key="anh_contas")
    ops = list(dict.fromkeys(e["operacao"] for e in evs))
    c4, c5, c6 = st.columns(3)
    c4.multiselect("Ação", ACOES_DO_FILTRO, default=list(ACOES_DO_FILTRO), key="anh_acoes")
    c5.multiselect("Operação", ops, key="anh_ops", placeholder="Todas")
    c6.multiselect("Situação", SITUACOES, default=list(SITUACOES_PADRAO), key="anh_sit",
                   help="Acrescente «Falhou ao desativar» e «Não mexido» para ver o que o Studio pulou")
    sel = filtrar(evs, **_filtros_atuais())
    res = resumo(sel)
    if res:
        st.markdown("**Resumo por operação**")
        st.dataframe([{"Operação": o["operacao"] or "(sem nome)",
                       "Data": o["data"].strftime(FORMATO) if o["data"] else "", "Quem": o["quem"],
                       "Conta": _at.NOMES_CONTA.get(c, c), "Desativados": n["desativados"],
                       "Variações zeradas": n["zerados"], "Flex tirados": n["flex"],
                       "Reativados": n["reativados"], "Pendentes": n["pendentes"],
                       "Excluídos": n["excluidos"], "Pouco estoque": n["pouco"],
                       "Zeragens a confirmar": n["a_confirmar"],
                       "Falhas": n["falhas"]}
                      for o in res for c, n in sorted(o["por_conta"].items())],
                     hide_index=True, use_container_width=True)
    pg, _p = _at._pagina(sel, "anh_pag")
    st.dataframe([dict(zip(COLUNAS, l)) for l in linhas_da_tabela(pg, _at.NOMES_CONTA)],
                 hide_index=True, use_container_width=True,
                 column_config={"Nº do anúncio": st.column_config.TextColumn(),
                                "Variação": st.column_config.TextColumn()})
    b1, b2, b3 = st.columns([1, 1, 2])
    b1.button("⬇ Baixar histórico (Excel)", key="anh_gerar", on_click=_ao_gerar_xlsx)
    b2.button("↪ Ir para a Reativação com estes", key="anh_ir", on_click=_ao_ir_reativacao,
              help="Leva os do filtro que aguardam reativação, já marcados (uma operação por vez)")
    av_ir = ss.get("anh_aviso_ir")
    if av_ir and av_ir[1] == repr(_filtros_atuais()):     # some quando o filtro muda
        st.warning(av_ir[0])
    bx = ss.get("anh_xlsx")
    if bx and bx["chave"] == repr(_filtros_atuais()):
        b3.download_button(f"💾 Salvar o arquivo — {bx['n']} linha(s)", data=bx["dados"],
                           file_name="historico_anuncios.xlsx", key="anh_salvar", on_click="ignore",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           type="primary")


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import io
    import sys
    from datetime import date
    import openpyxl
    import pausar_anuncios as _pa
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # A memória na forma REAL: as linhas montadas pelas funções que a gravam
    # (`linha_da_memoria`, `linha_de_falha`, `linha_flex_pendente`) e as
    # marcas pelas funções que a atualizam (`faixas_pausado`/`faixas_reativado`)
    # — e lidas como o gspread devolve (UNFORMATTED: ID da Shopee int).
    ag = datetime(2026, 12, 18, 20, 5)
    tit = "Porta 2 Relógio + Jóias"
    linhas = [
        _pa.linha_da_memoria("Shopee desativação fim de ano 2026", "shp1",
                             {"item": "22912345678", "titulo": tit, "status_antes": "NORMAL"},
                             "MartinSousa", ag, "01/01/2027 15:00"),
        _pa.linha_da_memoria("Shopee desativação fim de ano 2026", "shp2",
                             {"item": "58219968914", "titulo": "Kit + (2)", "status_antes": "NORMAL"},
                             "MartinSousa", ag, "01/01/2027 15:00"),
        _pa.linha_de_falha("Shopee desativação fim de ano 2026", "shp2",
                           {"item": "58219968914", "variacao": "238815246668", "titulo": "Kit + (2)"},
                           "MartinSousa", ag, "01/01/2027 15:00",
                           "a Shopee mostra estoque 100 na variação 238815246668, e não 0"),
        _pa.linha_de_falha("Shopee desativação fim de ano 2026", "shp1",
                           {"item": "777", "titulo": "Já fora"}, "MartinSousa", ag, "",
                           "já estava desativado — o Studio não mexeu"),
        _pa.linha_da_memoria("Natal", "ml1", {"item": "MLB1", "variacao": "11", "titulo": tit,
                                               "status_antes": "estoque", "estoque_antes": 7},
                             "Léo", datetime(2026, 12, 10, 9, 0), "17/12/2026 08:00"),
        _pa.linha_da_memoria("Natal", "ml2", {"item": "MLB2", "titulo": "Xadrez",
                                               "status_antes": "flex"}, "Léo",
                             datetime(2026, 12, 10, 9, 0), "17/12/2026 08:00"),
        _pa.linha_flex_pendente("Natal", "ml2", {"item": "MLB3", "titulo": "Full", "acao": "flex"},
                                "Léo", datetime(2026, 12, 10, 9, 0), "", "has_flex=true 11 s depois"),
    ]
    mem = [dict(zip(_pa.COLUNAS, l)) for l in linhas]
    mem[0]["item"] = 22912345678                  # o gspread devolve número
    mem[4]["reativado_em"], mem[4]["resultado"] = "17/12/2026 08:01", "reativado"   # faixas_reativado
    mem[5]["resultado"] = "o ML não deixou: item under_review"                       # reativação falhou
    ok("a forma das marcas de reativação é a de faixas_reativado",
       _pa.faixas_reativado([(6, "reativado")], datetime(2026, 12, 17, 8, 1))[0]["values"]
       == [["17/12/2026 08:01", "reativado"]])
    import excluir_anuncios_ml as _exc_t
    _q_reg = datetime(2026, 12, 15, 10, 0, 37).strftime(_exc_t.FORMATO_REGISTRO)   # como o registro GRAVA
    reg = [{"quando": _q_reg, "conta": "ml4", "item": "MLB9", "titulo": "Velho",
            "ok": "TRUE", "mensagem": "excluído"},
           {"quando": _q_reg, "conta": "ml4", "item": "MLB8", "titulo": "X",
            "ok": "FALSE", "mensagem": "401"}]
    _fsf = _pa.linha_de_falha("Natal", "ml3", {"item": "MLB5", "titulo": "Full"}, "Léo",
                              datetime(2026, 12, 10, 9, 0), "", f"{_pa.NADA_FULL} (has_flex=false)")
    ok("Full sem Flex (pausado_em + motivo) aguarda a reativação, não é «falhou»",
       eventos([dict(zip(_pa.COLUNAS, _fsf))])[0]["situacao"] == AGUARDANDO
       and _acao(dict(zip(_pa.COLUNAS, _fsf))) == FLEX)
    evs = eventos(mem, reg)
    ok("a exclusão tem DATA (o registro grava com segundos; 0 de 1.635 eram lidas em 19/12)",
       all(e["data"] == datetime(2026, 12, 15, 10, 0, 37) for e in evs if e["acao"] == EXCLUIU)
       and sum(1 for e in evs if e["acao"] == EXCLUIU) == 2)
    por = {(e["item"], e["variacao"], e["acao"]): e["situacao"] for e in evs}
    ok("desativou (pausado_em) aguarda; o ID da Shopee volta como texto",
       por[("22912345678", "", DESATIVOU)] == AGUARDANDO)
    ok("zerou variação e reativou: dois eventos, cada um com a sua data",
       por[("MLB1", "11", ZEROU)] == REATIVADO and por[("MLB1", "11", REATIVOU)] == REATIVADO
       and [e["data"] for e in evs if e["item"] == "MLB1"] == [datetime(2026, 12, 10, 9, 0),
                                                              datetime(2026, 12, 17, 8, 1)])
    ok("Flex tirado com reativação que falhou: «Falhou ao reativar»",
       por[("MLB2", "", FLEX)] == FALHOU_R)
    ok("o que o Studio NÃO mudou nunca vira «desativado»: falha e já-inativo têm a situação deles",
       por[("58219968914", "238815246668", ZEROU)] == CONFIRMAR
       and por[("777", "", DESATIVOU)] == NAO_MEXIDO and por[("MLB3", "", FLEX)] == FALHOU_D)
    ok("exclusão: do registro, excluído e falhou",
       por[("MLB9", "", EXCLUIU)] == EXCLUIDO and por[("MLB8", "", EXCLUIU)] == FALHOU_X)
    ok("linha sem data própria recebe a data da operação (para o filtro de período)",
       next(e for e in evs if e["item"] == "777")["data"] == ag)
    padrao = filtrar(evs, situacoes=SITUACOES_PADRAO)
    ok("filtro padrão: só o que o Studio FEZ (sem falha de desativar nem «não mexido»)",
       {e["situacao"] for e in padrao} == {AGUARDANDO, CONFIRMAR, REATIVADO, FALHOU_R, EXCLUIDO})
    ok("período: 18/12 pega só a operação da Shopee; contas e ação recortam",
       {e["operacao"] for e in filtrar(evs, de=date(2026, 12, 18), ate=date(2026, 12, 18))}
       == {"Shopee desativação fim de ano 2026"}
       and {e["item"] for e in filtrar(evs, contas=["ml1"], acoes=[REATIVOU])} == {"MLB1"})
    rs = {o["operacao"]: o for o in resumo(padrao)}
    ok("resumo: por operação e conta, quem, desativados/pendentes",
       rs["Shopee desativação fim de ano 2026"]["por_conta"]["shp1"]["desativados"] == 1
       and rs["Shopee desativação fim de ano 2026"]["por_conta"]["shp2"]["desativados"] == 1
       and rs["Shopee desativação fim de ano 2026"]["por_conta"]["shp2"]["a_confirmar"] == 1
       and rs["Shopee desativação fim de ano 2026"]["quem"] == "MartinSousa"
       and rs["Natal"]["por_conta"]["ml1"] == {"desativados": 0, "zerados": 1, "flex": 0, "reativados": 1,
                                               "pendentes": 0, "excluidos": 0, "falhas": 0,
                                               "a_confirmar": 0, "pouco": 0}
       and rs["Natal"]["por_conta"]["ml2"]["flex"] == 1 and rs["Natal"]["por_conta"]["ml2"]["pendentes"] == 1)
    ok("resumo com tudo: a zeragem a confirmar conta à parte, nunca como desativado",
       {o["operacao"]: o for o in resumo(evs)}["Shopee desativação fim de ano 2026"]["por_conta"]["shp2"]
       == {"desativados": 1, "zerados": 0, "flex": 0, "reativados": 0, "pendentes": 1, "excluidos": 0,
           "falhas": 0, "a_confirmar": 1, "pouco": 0})
    import anuncios_tela as _at
    tab = linhas_da_tabela(padrao, _at.NOMES_CONTA)
    x = list(openpyxl.load_workbook(io.BytesIO(xlsx(tab))).active.iter_rows(values_only=True))
    ok("Excel: colunas do pedido, ID como texto, título real com símbolo",
       x[0] == COLUNAS and x[1][4] == "22912345678" and x[1][6] == tit and x[1][3] == "Shopee 1"
       and x[1][9] == "Ativo (Shopee)")
    # «Ir para a Reativação»: só uma operação, marcando só os do filtro.
    ops_p = _pa.operacoes(mem)
    rot, marcas, erro, _op = para_reativacao(filtrar(evs, operacoes=["Shopee desativação fim de ano 2026"],
                                                contas=["shp1"], situacoes=SITUACOES_PADRAO), ops_p)
    ok("Ir para a Reativação: rótulo igual ao da Reativação e só os do filtro marcados",
       rot == "Shopee desativação fim de ano 2026 · 2 anúncio(s)"
       and marcas == {("shp1", "22912345678", ""): (True, "01/01/2027 15:00")} and not erro)
    ok("Ir para a Reativação: o rótulo é o mesmo que a Reativação monta",
       any(f"{n or '(sem nome)'} · {q} anúncio(s)" == rot for n, q in ops_p))
    ok("Ir para a Reativação: duas operações no filtro → pede para escolher uma",
       "escolha uma" in para_reativacao(padrao, ops_p)[2])
    ok("a chave das marcas é a da Reativação (_chave_r)",
       _at._chave_r({**mem[0], "item": mem[0]["item"]}) == ("shp1", "22912345678", ""))
    import inspect
    fonte = inspect.getsource(secao)
    ok("desenhar não lê planilha (só o clique de Carregar)",
       "memoria()" not in fonte and "ler_registro" not in fonte)
    # «Ir para a Reativação» que não pode ir: o aviso vai para PERTO do botão
    # (19/12, navegador real: no topo da seção ficava fora da tela, e o clique
    # parecia não fazer nada). E some quando o filtro muda.
    _ss = st.session_state
    for _k in list(_ss.keys()):
        del _ss[_k]
    _ss["anh_mem"], _ss["anh_evs"] = [], []
    _ao_ir_reativacao()
    ok("«Ir para a Reativação» recusado avisa ao lado do botão, não no topo",
       "aguardando" in (_ss.get("anh_aviso_ir") or ("",))[0] and not _ss.get("anh_aviso")
       and _ss.get("anu_sub") != "Reativação")
    ok("o aviso do «Ir» é do filtro em que foi dado",
       _ss["anh_aviso_ir"][1] == repr(_filtros_atuais()))
    # Reativação CANCELADA (21/12): a linha ganha a marca de `faixas_cancelar`
    # e o Histórico diz «Reativação cancelada» — nem «aguardando», nem «reativado».
    _lc = _pa.linha_da_memoria("Natal", "ml2", {"item": "MLB30", "titulo": "Banco + (2)", "variacao": "7",
                                                "status_antes": _pa.ANTES_ESTOQUE, "estoque_antes": 1},
                               "Léo", datetime(2026, 12, 18, 15, 42), "01/01/2027 15:00")
    _rc = dict(zip(_pa.COLUNAS, _lc))
    _fc = _pa.faixas_cancelar([2], datetime(2026, 12, 21, 10, 0), "Léo")[0]["values"][0]
    _rc["reativar_em"], _rc["reativado_em"] = _fc
    ok("reativação cancelada aparece como «Reativação cancelada», uma vez",
       [(e["acao"], e["situacao"]) for e in eventos([_rc])] == [(ZEROU, CANCELADA)])
    # POUCO ESTOQUE (21/12): o log gravado pela função que grava de verdade.
    import pouco_estoque as _pe
    _t = datetime(2026, 12, 21, 10, 0)
    _lg = [dict(zip(_pe.COLUNAS_LOG, x)) for x in (
        _pe.linha_log(_t, "PE-1", "Porta 2 Relógio + Jóias", ("ml2", "MLB1", ""), _pe.COTA, de=100,
                      para=1, resultado="ok · estoque 1", quem="Léo"),
        _pe.linha_log(_t, "PE-1", "Porta 2 Relógio + Jóias", ("ml2", "MLB1", ""), _pe.VENDA,
                      pedido="9", qtd=1),
        _pe.linha_log(_t, "PE-1", "Porta 2 Relógio + Jóias", ("shp1", "22", "7"), _pe.FORA, de=0,
                      para=100, resultado="ESTOQUE VOLTOU: ..."),
        _pe.linha_log(_t, "PE-1", "Porta 2 Relógio + Jóias", ("ml3", "MLB3", ""), _pe.SAIU, de=1,
                      para=0, resultado="FALHOU · 403"))]
    _ep = eventos([], (), _lg)
    ok("Pouco estoque no Histórico: as ações do Studio, sem a venda",
       [(e["acao"], e["situacao"]) for e in _ep]
       == [(POUCO, POUCO_FEITO), (POUCO, POUCO_AVISO), (POUCO, POUCO_FALHOU)]
       and _ep[0]["operacao"] == "Pouco estoque · Porta 2 Relógio + Jóias"
       and _ep[0]["data"] == _t and _ep[0]["quem"] == "Léo")
    _rs = resumo(_ep)
    ok("Pouco estoque no resumo: conta e falha", _rs[0]["por_conta"]["ml2"]["pouco"] == 1
       and _rs[0]["por_conta"]["ml3"]["falhas"] == 1)
    ok("Pouco estoque no filtro padrão", all(e["situacao"] in SITUACOES_PADRAO for e in _ep)
       and POUCO in ACOES_DO_FILTRO)
    # «Carregar histórico» lê o log do Pouco estoque; sem ele, avisa e segue.
    import excluir_anuncios_ml as _exc
    _o = (_pa.memoria, _exc.ler_registro, _pe.ler_log)
    _pa.memoria, _exc.ler_registro, _pe.ler_log = (lambda: []), (lambda: ([], "")), (lambda: _lg)
    try:
        _ao_carregar()
        _ok_c = [e["acao"] for e in _ss["anh_evs"]] == [POUCO] * 3 and not _ss["anh_aviso"]

        def _sem():
            raise RuntimeError("fora")
        _pe.ler_log = _sem
        _ao_carregar()
        _ok_s = _ss["anh_evs"] == [] and "Pouco estoque" in _ss["anh_aviso"]
    finally:
        _pa.memoria, _exc.ler_registro, _pe.ler_log = _o
    ok("Carregar histórico: traz o Pouco estoque; sem ele, avisa", _ok_c and _ok_s)
    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
