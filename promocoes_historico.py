"""promocoes_historico.py — os anúncios que estiveram em promoção nos últimos 90 dias.

O PEDIDO (dono, 02/12)
----------------------
"Preciso de uma base dos últimos 90 dias de promoções, contendo ID do anúncio
e o título dele" — para montar a lista do automático (`promo_regras`). A
plataforma não dá esse relatório retroativo.

O ML NÃO GUARDA O PASSADO DA PROMOÇÃO
-------------------------------------
A API lista o que está ativo (`promocoes_auto.py:5-6`). Então a planilha se
monta de TRÊS fontes, e cada linha diz de qual veio:

  1. VENDAS — `/orders/search` dos 90 dias: item vendido abaixo do preço cheio
     (`unit_price` < `gross_price`) foi vendido com desconto. Cobre os 90
     dias inteiros, mas só o anúncio que VENDEU.
  2. ESTUDIO — a aba `promo_vistos`, que a rotina diária grava desde 28/10:
     pega o anúncio que esteve em promoção e não vendeu. O % (maior visto)
     ela anota desde 04/12 (`promocoes_auto.atualizar_vistos`).
  3. ML — a promoção encerrada que o ML ainda devolver em
     `/seller-promotions/users/{uid}` (status finished). Se ele não devolver
     nenhuma, a aba «Leitura» diz zero, e não silêncio.

O % DE CADA ANÚNCIO (dono, 10/12: "preciso da informação assertiva")
--------------------------------------------------------------------
Vale o % OFICIAL — o preço da promoção que o próprio ML deu, lido na lista de
itens da promoção encerrada (fonte 3) ou anotado pela rotina diária (fonte 2).
A conta é uma só, `promocoes_auto._desconto`, a mesma da aba Em andamento.
Só quando nenhuma das duas trouxe preço o % sai das VENDAS (preço pago contra
preço cheio), e a coluna «De onde veio o %» diz isso. Venda com desconto por
quantidade também sai abaixo do cheio: por isso o oficial vence.

O R$ DA PROMOÇÃO: por anúncio, as vendas com desconto (cancelada fora) somam
unidades, faturado (preço pago × qtd) e desconto dado ((cheio − pago) × qtd).

ASSERTIVIDADE: o que não foi medido aparece na aba «Leitura» — pedidos lidos
contra o total que o ML anunciou, item de pedido SEM preço cheio (o campo não
veio, e não "sem desconto"), conta não lida. Desconto abaixo de 1% não conta:
é arredondamento, não promoção.

Rede só no clique; as threads só fazem rede e não tocam session_state.
"""

from datetime import datetime, timedelta

DIAS = 90
SEMANA = 7              # janela da busca de pedidos (evita offset longo)
PAGINAS_POR_JANELA = 40        # 2.000 pedidos por semana por conta; passou, a Leitura DIZ
POR_PAGINA = 50
DESCONTO_MINIMO = 1.0   # % — abaixo disso é arredondamento


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _fuso():
    import placar_core as _pc
    return _pc.FUSO


def _dia_br(iso):
    try:
        return datetime.fromisoformat(str(iso)).astimezone(_fuso()).date().isoformat()
    except (TypeError, ValueError):
        return str(iso or "")[:10]


# ── Puras ─────────────────────────────────────────────────────────────────────
def itens_com_desconto(conta, pedidos):
    """(linhas, sem_preco_cheio). Uma linha por item vendido com desconto. Pura."""
    linhas, sem = [], 0
    for p in pedidos or []:
        for it in p.get("order_items") or []:
            # O PREÇO CHEIO É `gross_price` (medido em 15/12). O ML não manda
            # mais `full_unit_price` — nem no /orders/search nem no /orders/{id}
            # —, e os 3.890 itens de 10/12 saíram TODOS "sem preço cheio". Em
            # venda feita durante a promoção, `gross_price` é o `original_price`
            # da própria promoção (MLB7937756828: 104,99; MLB2963412405: 210,31).
            # E ele é o TOTAL DA LINHA: com 21 unidades veio 3.464,79 (= 21 ×
            # 164,99), e lido como unitário dava 95% de desconto e R$ 419 mil
            # "dados" contra R$ 228 mil faturados. Por unidade, divide.
            qtd_l = _f(it.get("quantity")) or 1
            bruto, pago = _f(it.get("gross_price")), _f(it.get("unit_price"))
            cheio = round(bruto / qtd_l, 2) if bruto is not None else None
            if cheio is None or pago is None:
                sem += 1
                continue
            if cheio <= 0 or pago >= cheio:
                continue
            pct = round((cheio - pago) / cheio * 100, 1)
            if pct < DESCONTO_MINIMO:
                continue
            item = it.get("item") or {}
            qtd = qtd_l
            linhas.append({
                "conta": conta, "item": str(item.get("id") or ""),
                "titulo": item.get("title") or "", "data": _dia_br(p.get("date_created")),
                "pedido": str(p.get("pack_id") or p.get("id") or ""),
                "situacao": p.get("status") or "", "quantidade": it.get("quantity"),
                "preco_cheio": cheio, "preco_pago": pago, "desconto_pct": pct,
                "faturado": round(pago * qtd, 2),
                "desconto_rs": round((cheio - pago) * qtd, 2)})
    return linhas, sem


def cancelada(situacao):
    return str(situacao or "").lower() == "cancelled"


FONTE_PCT = {"ML": "promoção do ML", "Studio": "memória do Studio",
             "vendas": "calculado pelas vendas"}


def janelas(hoje, dias=DIAS, passo=SEMANA):
    """[(início, fim)] em datetime com fuso, cobrindo `dias` até ontem. Pura."""
    fz = _fuso()
    ini = datetime(hoje.year, hoje.month, hoje.day, tzinfo=fz) - timedelta(days=dias)
    fim_total = datetime(hoje.year, hoje.month, hoje.day, tzinfo=fz)
    saida = []
    while ini < fim_total:
        fim = min(ini + timedelta(days=passo), fim_total)
        saida.append((ini, fim - timedelta(milliseconds=1)))
        ini = fim
    return saida


def do_estudio(vistos, desde):
    """Linhas da aba `promo_vistos` vistas a partir de `desde` (AAAA-MM-DD). Pura."""
    out = []
    for v in (vistos or {}).values():
        visto = str(v.get("visto_em") or "")[:10]
        if visto and visto >= desde:
            out.append({"conta": str(v.get("conta") or ""), "item": str(v.get("item") or ""),
                        "titulo": v.get("titulo") or "", "promocao": v.get("promocao") or "",
                        "tipo": v.get("tipo") or "", "visto_em": visto,
                        "saiu_em": str(v.get("saiu_em") or "")[:10],
                        # 04/12: o % que a rotina passou a anotar; vazio antes disso
                        "maior_desconto_pct": _f(v.get("maior_desconto_pct"))})
    return out


def consolidar(vendas, estudio, ml):
    """Uma linha por conta+anúncio, com as fontes que o viram. Pura.

    «% de desconto oferecido»: o maior % OFICIAL (ML ou memória do Studio);
    sem oficial, o maior das vendas. Vazio = nenhuma fonte trouxe preço."""
    por = {}

    def _pega(conta, item, titulo):
        r = por.setdefault((conta, item), {
            "Conta": conta.upper(), "ID do anúncio": item, "Título": "",
            "Fontes": set(), "_pct": {}, "Vendas na promoção": 0,
            "Unidades vendidas": 0.0, "Faturado na promoção R$": 0.0,
            "Desconto dado R$": 0.0, "Primeira data": "", "Última data": "",
            "Promoções": set()})
        if titulo and not r["Título"]:
            r["Título"] = titulo
        return r

    def _pct(r, fonte, v):
        v = _f(v)
        if v:
            r["_pct"][fonte] = max(r["_pct"].get(fonte, 0), v)

    def _datas(r, d):
        if d:
            r["Primeira data"] = min(filter(None, [r["Primeira data"], d]))
            r["Última data"] = max(r["Última data"], d)

    for v in vendas:
        r = _pega(v["conta"], v["item"], v["titulo"])
        r["Fontes"].add("vendas")
        _datas(r, v["data"])
        # O % OFERECIDO vale mesmo na venda cancelada: o anúncio estava com
        # aquele preço. Só o R$ (faturado, desconto dado) deixa ela de fora.
        _pct(r, "vendas", v["desconto_pct"])
        if cancelada(v.get("situacao")):
            continue
        r["Vendas na promoção"] += 1
        r["Unidades vendidas"] += _f(v.get("quantidade")) or 0
        r["Faturado na promoção R$"] += v.get("faturado") or 0
        r["Desconto dado R$"] += v.get("desconto_rs") or 0
    for e in estudio:
        r = _pega(e["conta"], e["item"], e["titulo"])
        r["Fontes"].add("Studio")
        _pct(r, "Studio", e.get("maior_desconto_pct"))
        if e["promocao"]:
            r["Promoções"].add(e["promocao"])
        _datas(r, e["visto_em"])
    for m in ml:
        r = _pega(m["conta"], m["item"], m.get("titulo", ""))
        r["Fontes"].add("ML")
        _pct(r, "ML", m.get("desconto_pct"))
        if m.get("promocao"):
            r["Promoções"].add(m["promocao"])
        _datas(r, m.get("fim", ""))
    saida = []
    for r in por.values():
        pcts = r.pop("_pct")
        oficiais = [f for f in ("ML", "Studio") if f in pcts]
        usadas = oficiais or [f for f in ("vendas",) if f in pcts]
        r["% de desconto oferecido"] = max(pcts[f] for f in usadas) if usadas else None
        r["De onde veio o %"] = (" + ".join(FONTE_PCT[f] for f in usadas) if usadas
                                 else "nenhuma fonte trouxe preço — ver «Leitura»")
        for k in ("Faturado na promoção R$", "Desconto dado R$"):
            r[k] = round(r[k], 2)
        r["Fontes"] = ", ".join(sorted(r["Fontes"]))
        r["Promoções"] = "; ".join(sorted(r["Promoções"]))
        saida.append(r)
    saida.sort(key=lambda r: (r["Título"].lower(), r["Conta"], r["ID do anúncio"]))
    return saida


# ── Rede (roda em thread) ─────────────────────────────────────────────────────
def ler_vendas(conta, tok, uid, hoje, req):
    """{"linhas", "lidos", "anunciados", "sem_preco_cheio", "avisos"} de UMA conta."""
    linhas, lidos, anunciados, sem, avisos = [], 0, 0, 0, []
    for ini, fim in janelas(hoje):
        pedidos, total = [], 0
        for pagina in range(PAGINAS_POR_JANELA):
            corpo, erro = req("GET", conta, tok, "/orders/search", {
                "seller": uid,
                "order.date_created.from": ini.isoformat(timespec="milliseconds"),
                "order.date_created.to": fim.isoformat(timespec="milliseconds"),
                "limit": POR_PAGINA, "offset": pagina * POR_PAGINA, "sort": "date_asc"})
            if erro:
                avisos.append(f"pedidos de {ini:%d/%m} a {fim:%d/%m}: parou em "
                              f"{len(pedidos)} — {erro}")
                break
            lote = (corpo or {}).get("results") or []
            pedidos.extend(lote)
            total = int(((corpo or {}).get("paging") or {}).get("total") or 0)
            if not lote or len(pedidos) >= total:
                break
        else:
            avisos.append(f"pedidos de {ini:%d/%m} a {fim:%d/%m}: cortado em "
                          f"{len(pedidos)} de {total}")
        lidos += len(pedidos)
        anunciados += max(total, len(pedidos))
        l, s = itens_com_desconto(conta, pedidos)
        linhas += l
        sem += s
    return {"linhas": linhas, "lidos": lidos, "anunciados": anunciados,
            "sem_preco_cheio": sem, "avisos": avisos}


def ler_finalizadas_ml(conta, tok, uid, desde, req):
    """(linhas, avisos, quantas): as promoções encerradas que o ML ainda lista.

    O % de cada item sai do preço que o ML manda nele (`price` contra
    `original_price`), pela MESMA conta da aba Em andamento
    (`promocoes_auto._desconto`). Item sem preço fica com % vazio, e a Leitura
    conta quantos."""
    from promocoes_auto import _desconto
    resp, erro = req("GET", conta, tok, f"/seller-promotions/users/{uid}",
                     {"app_version": "v2"})
    if erro:
        return [], [f"promoções: {erro}"], 0
    promos = resp.get("results") if isinstance(resp, dict) else resp
    fins = [p for p in promos or [] if isinstance(p, dict) and p.get("id")
            and p.get("status") == "finished"
            and str(p.get("finish_date") or "9999")[:10] >= desde]
    linhas, avisos = [], []
    for p in fins:
        nome = p.get("name") or p.get("type") or p["id"]
        depois = None
        for _ in range(PAGINAS_POR_JANELA):
            params = {"promotion_type": p.get("type", ""), "app_version": "v2",
                      "limit": POR_PAGINA, **({"search_after": depois} if depois else {})}
            r, e = req("GET", conta, tok, f"/seller-promotions/promotions/{p['id']}/items",
                       params)
            if e:
                avisos.append(f"{nome}: itens não lidos — {e}")
                break
            r = r if isinstance(r, dict) else {}
            for it in r.get("results") or []:
                if isinstance(it, dict) and it.get("id"):
                    linhas.append({"conta": conta, "item": str(it["id"]), "promocao": nome,
                                   "fim": str(p.get("finish_date") or "")[:10],
                                   "desconto_pct": _desconto(it)[2]})
            pag = r.get("paging") if isinstance(r.get("paging"), dict) else {}
            depois = pag.get("searchAfter") or pag.get("search_after")
            if not depois or not r.get("results"):
                break
    return linhas, avisos, len(fins)


def ler_tudo(hoje, vistos, contas=None, req=None):
    """As quatro contas em paralelo. Token e user_id buscados AQUI (thread da tela)."""
    from concurrent.futures import ThreadPoolExecutor
    import ml_api as _ml
    req = req or _ml.requisitar
    desde = (hoje - timedelta(days=DIAS)).isoformat()
    leitura, prontas, vendas, ml = [], {}, [], []
    for c in (contas or _ml.CONTAS):
        uid = str((_ml._ler_da_planilha(c) or {}).get("user_id", "")).strip()
        tok, erro = _ml.token(c) if uid else ("", "ainda não foi autorizada")
        if erro:
            leitura.append({"Conta": c.upper(), "O quê": "conta", "Resultado": f"NÃO LIDA — {erro}"})
        else:
            prontas[c] = (tok, uid)

    def _uma(c):
        tok, uid = prontas[c]
        return c, ler_vendas(c, tok, uid, hoje, req), ler_finalizadas_ml(c, tok, uid, desde, req)

    with ThreadPoolExecutor(max_workers=4) as ex:
        for c, v, (fl, fav, nfin) in ex.map(_uma, list(prontas)):
            vendas += v["linhas"]
            ml += fl
            leitura += [
                {"Conta": c.upper(), "O quê": "pedidos lidos",
                 "Resultado": f"{v['lidos']} de {v['anunciados']} que o ML anunciou"},
                {"Conta": c.upper(), "O quê": "itens vendidos com desconto",
                 "Resultado": str(len(v["linhas"]))},
                {"Conta": c.upper(), "O quê": "itens SEM preço cheio (não medidos)",
                 "Resultado": str(v["sem_preco_cheio"])},
                {"Conta": c.upper(), "O quê": "promoções encerradas que o ML ainda lista",
                 "Resultado": f"{nfin} ({len(fl)} anúncio(s))"},
                {"Conta": c.upper(), "O quê": "anúncios de promoção encerrada SEM preço (ML não mandou)",
                 "Resultado": str(sum(1 for x in fl if _f(x.get("desconto_pct")) is None))}]
            leitura += [{"Conta": c.upper(), "O quê": "AVISO", "Resultado": a}
                        for a in v["avisos"] + fav]
    estudio = do_estudio(vistos, desde)
    leitura.append({"Conta": "—", "O quê": "anúncios na memória do Studio (promo_vistos)",
                    "Resultado": str(len(estudio))})
    # Nome que só a venda ou a memória deram completa o da promoção do ML.
    nomes = {(v["conta"], v["item"]): v["titulo"] for v in vendas + estudio if v["titulo"]}
    for m in ml:
        m["titulo"] = nomes.get((m["conta"], m["item"]), "")
    return {"resumo": consolidar(vendas, estudio, ml), "vendas": vendas,
            "leitura": leitura, "desde": desde, "ate": (hoje - timedelta(days=1)).isoformat()}


def planilha(res):
    """Os bytes do .xlsx: Resumo por anúncio, Vendas com desconto, Leitura."""
    import io
    import pandas as pd
    b = io.BytesIO()
    with pd.ExcelWriter(b, engine="openpyxl") as w:
        pd.DataFrame(res["resumo"], columns=[
            "Conta", "ID do anúncio", "Título", "% de desconto oferecido",
            "De onde veio o %", "Vendas na promoção", "Unidades vendidas",
            "Faturado na promoção R$", "Desconto dado R$", "Primeira data",
            "Última data", "Promoções", "Fontes"]
        ).to_excel(w, sheet_name="Resumo por anúncio", index=False)
        pd.DataFrame(res["vendas"], columns=[
            "conta", "item", "titulo", "data", "pedido", "situacao", "quantidade",
            "preco_cheio", "preco_pago", "desconto_pct", "faturado", "desconto_rs"]
        ).to_excel(w, sheet_name="Vendas com desconto", index=False)
        pd.DataFrame(res["leitura"], columns=["Conta", "O quê", "Resultado"]
                     ).to_excel(w, sheet_name="Leitura", index=False)
    return b.getvalue()


def bloco(st):
    """O expander na tela 🏷️ Promoções › Mercado Livre. Rede só no clique."""
    import placar_core as _pc
    with st.expander("📜 Promoções dos últimos 90 dias — baixar planilha"):
        st.caption("O ML não guarda promoção encerrada. A planilha junta: vendas com "
                   "desconto dos 90 dias, a memória do Studio (desde 28/10; o % de cada anúncio "
                   "desde 04/12) e as encerradas que o ML ainda lista. O % vem do preço da "
                   "promoção que o ML deu; só sem ele sai das vendas — a coluna «De onde veio "
                   "o %» diz qual. A aba «Leitura» diz o que foi e o que não foi lido.")
        if st.button("📜 Montar a planilha (1 a 3 minutos)", key="pml_hist_ler"):
            with st.spinner("Lendo 90 dias de pedidos das 4 contas…"):
                import promocoes_auto as _pa
                res = ler_tudo(_pc.agora_br().date(), _pa.carregar_vistos())
            st.session_state["pml_hist"] = {"xlsx": planilha(res), "n": len(res["resumo"]),
                                            "desde": res["desde"], "ate": res["ate"],
                                            "avisos": [l for l in res["leitura"]
                                                       if l["O quê"] in ("AVISO", "conta")]}
        h = st.session_state.get("pml_hist")
        if not h:
            return
        for a in h["avisos"]:
            st.warning(f"{a['Conta']}: {a['Resultado']}")
        st.download_button(f"⬇️ Baixar ({h['n']} anúncios, {h['desde']} a {h['ate']})",
                           h["xlsx"], file_name=f"promocoes_90_dias_{h['ate']}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument."
                                "spreadsheetml.sheet", key="pml_hist_baixar")


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import date
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    _ped = {"id": 1, "pack_id": None, "status": "paid",
            "date_created": "2026-11-04T23:30:00.000-04:00",
            "order_items": [
                {"item": {"id": "MLB1", "title": "Porta 2 Relógio + Jóias (Kit)"},
                 "quantity": 1, "unit_price": 89.9, "gross_price": 99.9},
                {"item": {"id": "MLB2", "title": "Sem desconto"},
                 "quantity": 1, "unit_price": 50.0, "gross_price": 50.0},
                {"item": {"id": "MLB3", "title": "Centavo"},
                 "quantity": 1, "unit_price": 99.5, "gross_price": 99.9},
                {"item": {"id": "MLB4", "title": "Sem campo"},
                 "quantity": 1, "unit_price": 10.0}]}
    _ped2 = {"id": 2, "pack_id": None, "status": "paid",
             "date_created": "2026-11-06T10:00:00.000-03:00",
             "order_items": [{"item": {"id": "MLB1", "title": "Porta 2 Relógio + Jóias (Kit)"},
                              "quantity": 3, "unit_price": 79.9, "gross_price": 299.7}]}
    _ped3 = {"id": 3, "pack_id": None, "status": "cancelled",
             "date_created": "2026-11-06T11:00:00.000-03:00",
             "order_items": [{"item": {"id": "MLB1", "title": "Porta 2 Relógio + Jóias (Kit)"},
                              "quantity": 5, "unit_price": 79.9, "gross_price": 499.5}]}
    _l, _s = itens_com_desconto("ml1", [_ped])
    ok("desconto: só o item vendido abaixo do cheio", [x["item"] for x in _l] == ["MLB1"])
    ok("desconto: % certo (89,90 de 99,90 = 10%)", _l[0]["desconto_pct"] == 10.0)
    ok("desconto: abaixo de 1% é arredondamento, fica fora",
       all(x["item"] != "MLB3" for x in _l))
    ok("item sem preço cheio é contado como NÃO MEDIDO, não como sem desconto", _s == 1)
    # A LINHA DE VÁRIAS UNIDADES (15/12), com os números de um pedido real da
    # ML4: 21 unidades a 164,99, `gross_price` 3.464,79 — o total da linha.
    _ped21 = {"id": 9, "status": "paid", "date_created": "2026-12-01T10:00:00.000-03:00",
              "order_items": [{"item": {"id": "MLB21", "title": "21 unidades"},
                               "quantity": 21, "unit_price": 164.99, "gross_price": 3464.79}]}
    ok("gross_price é o total da linha: 21 × 164,99 sem desconto não vira 95%",
       itens_com_desconto("ml4", [_ped21]) == ([], 0))
    ok("23h30 de Manaus é o dia seguinte em Brasília", _l[0]["data"] == "2026-11-05")

    _j = janelas(date(2026, 12, 2))
    ok("janelas cobrem 90 dias sem buraco nem sobra",
       _j[0][0].date() == date(2026, 9, 3) and _j[-1][1].date() == date(2026, 12, 1)
       and all((_j[i + 1][0] - _j[i][1]).total_seconds() < 0.01 for i in range(len(_j) - 1)))

    # CADEIA: ler_tudo -> ler_vendas/ler_finalizadas_ml -> consolidar -> planilha,
    # com a rede trocada e o resto (contas, token, fuso) de verdade onde dá.
    import ml_api as _mlr
    _o = (_mlr._ler_da_planilha, _mlr.token)
    _mlr._ler_da_planilha = lambda c: {"user_id": "55"} if c != "ml4" else {}
    _mlr.token = lambda c: ("tok", "")
    _chamadas = []

    def _req(metodo, conta, tok, caminho, params=None, corpo=None):
        _chamadas.append((conta, caminho))
        if caminho == "/orders/search":
            if conta == "ml1" and params["order.date_created.from"].startswith("2026-11-0"):
                return {"results": [_ped, _ped2, _ped3], "paging": {"total": 3}}, ""
            if conta == "ml2":
                return None, "500 Internal"
            return {"results": [], "paging": {"total": 0}}, ""
        if caminho.startswith("/seller-promotions/users/"):
            return {"results": [{"id": "P-OLD", "type": "DEAL", "status": "finished",
                                 "name": "Black (velha)", "finish_date": "2026-11-30T00:00:00"},
                                {"id": "P-ANTIGA", "type": "DEAL", "status": "finished",
                                 "finish_date": "2026-01-01T00:00:00"},
                                {"id": "P-NOVA", "type": "DEAL", "status": "started"}]}, ""
        if "/P-OLD/items" in caminho:
            # O formato do item é o que `promocoes_ml.py:259-271` já lê da
            # MESMA rota nas promoções ativas: price (na promoção) e original_price.
            return {"results": [{"id": "MLB1", "status": "finished", "price": 80.0,
                                 "original_price": 100.0},
                                {"id": "MLB9", "status": "finished"}], "paging": {}}, ""
        return None, "inesperado"

    _vis = {"ml3|MLB7": {"conta": "ml3", "item": "MLB7", "titulo": "Caneca ( ? * )",
                         "promocao": "Desconto 10%", "visto_em": "2026-11-20", "saiu_em": ""},
            "ml3|MLB8": {"conta": "ml3", "item": "MLB8", "titulo": "Velha",
                         "visto_em": "2026-08-01"}}
    try:
        _r = ler_tudo(date(2026, 12, 2), _vis, req=_req)
    finally:
        _mlr._ler_da_planilha, _mlr.token = _o
    _ids = {(x["Conta"], x["ID do anúncio"]): x for x in _r["resumo"]}
    ok("cadeia: venda com desconto entra com título", _ids[("ML1", "MLB1")]["Título"]
       == "Porta 2 Relógio + Jóias (Kit)")
    ok("cadeia: anúncio visto nas duas fontes vira UMA linha com as duas",
       _ids[("ML1", "MLB1")]["Fontes"] == "ML, vendas")
    ok("cadeia: memória do Studio entra (nome com símbolo intacto)",
       _ids[("ML3", "MLB7")]["Título"] == "Caneca ( ? * )")
    ok("cadeia: memória de antes dos 90 dias fica fora", ("ML3", "MLB8") not in _ids)
    ok("cadeia: encerrada antiga e promoção ativa não entram",
       not any("P-ANTIGA" in c or "P-NOVA" in c for _c, c in _chamadas))
    ok("cadeia: conta sem autorização aparece como NÃO LIDA",
       any(l["Conta"] == "ML4" and "NÃO LIDA" in l["Resultado"] for l in _r["leitura"]))
    ok("cadeia: erro da API vira AVISO, não zero calado",
       any(l["Conta"] == "ML2" and l["O quê"] == "AVISO" for l in _r["leitura"]))
    ok("cadeia: item sem preço cheio aparece na Leitura",
       any(l["Conta"] == "ML1" and "SEM preço cheio" in l["O quê"] and l["Resultado"] == "1"
           for l in _r["leitura"]))
    _m1 = _ids[("ML1", "MLB1")]
    ok("% OFICIAL vence o das vendas: 80 de 100 na promoção do ML = 20%",
       _m1["% de desconto oferecido"] == 20.0 and _m1["De onde veio o %"] == "promoção do ML")
    ok("anúncio de promoção encerrada sem preço: % vazio, e a coluna diz por quê",
       _ids[("ML1", "MLB9")]["% de desconto oferecido"] is None
       and "nenhuma fonte" in _ids[("ML1", "MLB9")]["De onde veio o %"])
    ok("Leitura conta o anúncio de promoção encerrada SEM preço",
       any(l["Conta"] == "ML1" and "SEM preço (ML" in l["O quê"] and l["Resultado"] == "1"
           for l in _r["leitura"]))
    # R$: 1×89,90 + 3×79,90 = 329,60 faturado; 1×10 + 3×20 = 70 de desconto.
    # O cancelado (5 unidades) fica fora das somas.
    _so_cancel = consolidar([dict(x, situacao="cancelled")
                             for x in itens_com_desconto("ml1", [_ped])[0]], [], [])[0]
    ok("venda cancelada: o % oferecido aparece, o R$ não soma",
       _so_cancel["% de desconto oferecido"] == 10.0 and _so_cancel["Desconto dado R$"] == 0
       and _so_cancel["Vendas na promoção"] == 0)
    ok("R$ da promoção: faturado e desconto somam só o que não foi cancelado",
       _m1["Vendas na promoção"] == 2 and _m1["Unidades vendidas"] == 4
       and _m1["Faturado na promoção R$"] == 329.6 and _m1["Desconto dado R$"] == 70.0)
    _so_vendas = consolidar(itens_com_desconto("ml1", [_ped])[0], [], [])[0]
    ok("sem preço oficial, o % sai das vendas e a coluna diz isso",
       _so_vendas["% de desconto oferecido"] == 10.0
       and _so_vendas["De onde veio o %"] == "calculado pelas vendas")
    import io
    import pandas as pd
    _x = pd.read_excel(io.BytesIO(planilha(_r)), sheet_name=None)
    ok("planilha: três abas, resumo com ID e título",
       list(_x) == ["Resumo por anúncio", "Vendas com desconto", "Leitura"]
       and {"ID do anúncio", "Título", "% de desconto oferecido", "De onde veio o %",
            "Faturado na promoção R$", "Desconto dado R$"} <= set(_x["Resumo por anúncio"].columns))
    # O % DA MEMÓRIA CHEGA À PLANILHA (04/12) — pela cadeia: a rotina grava
    # (`atualizar_vistos`), a planilha guarda TEXTO (`_gravar_vistos` faz
    # str()), e a leitura volta com o texto. Nada de número escrito no meio.
    import promocoes_auto as _pa
    _mem = _pa.atualizar_vistos({}, [{"conta": "ml2", "item": "MLB77", "titulo": "Globo",
                                      "nome": "Black Friday 2026", "tipo": "DEAL", "fim": "",
                                      "price": 75.0, "original_price": 100.0}], "2026-12-04")
    _gravado = {k: {c: str(v.get(c, "")) for c in _pa.COLUNAS_VISTOS} for k, v in _mem.items()}
    _res = consolidar([], do_estudio(_gravado, "2026-09-05"), [])
    ok("o % que a rotina anotou vira «% de desconto oferecido» na planilha (25%)",
       len(_res) == 1 and _res[0]["% de desconto oferecido"] == 25.0
       and _res[0]["De onde veio o %"] == "memória do Studio")
    _velho = {k: dict(v, maior_desconto_pct="") for k, v in _gravado.items()}
    ok("linha de antes de 04/12 (sem %): fica vazia, não 0",
       consolidar([], do_estudio(_velho, "2026-09-05"), [])[0]["% de desconto oferecido"] is None)

    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
