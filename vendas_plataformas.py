"""vendas_plataformas.py — a venda de cada plataforma no formato da BASE DE VENDAS.

POR QUE ELE EXISTE
------------------
Dono, 01/12: o Studio tem de preencher a BASE DE VENDAS 2026 sozinho, a partir
das plataformas. Hoje ela é colada à mão de relatórios — e o relatório colado
já trouxe pedido em duas linhas iguais com o total pela metade.

QUEM DÁ CADA VENDA (dono, 01/12)
-------------------------------
    ML 1 a 4        API do Mercado Livre   ("esquece o Bling")
    Shopee 1 e 2    API da Shopee
    Shein, TikTok   Bling — a Shein não tem API ligada ao Studio

O QUE ELE PREENCHE
------------------
Só as colunas que vêm da venda: Data, Situação, Plataforma, Pedido, Produto,
Quantidade, Preço unitário, Total dos Produtos, Desconto, Taxa de Comissão,
Custo de Frete e Reembolso Flex. O SKU sai do cadastro (produto × plataforma)
e o custo pelo SKU — as demais colunas da BASE são fórmula.

ETAPA 1: MEDIR ANTES DE GRAVAR
------------------------------
Os campos de cada API saíram da documentação, não de uma venda nossa: daqui do
desenvolvimento não se alcança token nenhum. Então a primeira coisa que este
módulo faz NÃO é gravar — é ler os pedidos de um dia que JÁ está na BASE e
comparar coluna por coluna com o que a equipe digitou (`comparar`). Coluna que
não bate se corrige aqui antes de existir botão de gravar.

Coluna que a fonte não traz fica `None`, nunca 0: zero é um valor, e um frete
zerado que na verdade não foi lido passaria pela comparação como "frete grátis".

REDE
----
As funções `linhas_*` e `comparar` são puras. As de leitura recebem a função de
rede de fora (`ler`), para o auto-teste rodar sem rede, e não tocam
`st.session_state`: rodam em thread.
"""

from datetime import datetime, timedelta

# Conta do Studio -> nome na coluna Plataforma da BASE.
# Shopee 1 é a loja da MS e Shopee 2 a da LG (`shopee_api.NOME_DA_LOJA`).
PLATAFORMA_ML = {"ml1": "MercadoLivre1", "ml2": "MercadoLivre2",
                 "ml3": "MercadoLivre3", "ml4": "MercadoLivre4"}
PLATAFORMA_SHOPEE = {"shp1": "Shopee1", "shp2": "Shopee2"}
# Bling: a LG tem Shein 1 e TikTok 1, a MS Shein 2 e TikTok 2
# (`bling_api.py:19-20`). O canal se acha pelo NOME que a conta dá a ele.
# "TikTok1/2" ainda não aparece na BASE: o nome é proposta, a conferir.
PLATAFORMA_BLING = {"lg": {"shein": "Shein1", "tiktok": "TikTok1"},
                    "ms": {"shein": "Shein2", "tiktok": "TikTok2"}}

# As colunas da BASE que a venda preenche, na ordem da planilha.
COLUNAS = ("data", "situacao", "plataforma", "pedido", "produto", "qtd",
           "preco", "total", "desconto", "comissao", "frete", "reembolso_flex")
ROTULO = {"data": "Data", "situacao": "Situação", "plataforma": "Plataforma",
          "pedido": "Pedido", "produto": "Produto", "qtd": "Quantidade",
          "preco": "Preço unitário", "total": "Total dos Produtos",
          "desconto": "Desconto", "comissao": "Taxa de Comissão",
          "frete": "Custo de Frete", "reembolso_flex": "Reembolso Flex",
          "sku": "SKU"}
# O que a comparação confere, somado por pedido.
SOMAVEIS = ("qtd", "total", "desconto", "comissao", "frete", "reembolso_flex")
TOLERANCIA = 0.02

JANELA_ML = 50          # pedidos por página na busca do ML
DETALHE_SHOPEE = 50     # order_sn por chamada de detalhe


def _f(v):
    """float ou None. Texto vazio e lixo viram None — não zero."""
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def _fuso():
    import placar_core as _pc
    return _pc.FUSO


def _data_br(texto_iso):
    """'2026-11-04T23:10:00.000-04:00' -> date no horário de Brasília.

    O ML devolve a hora no fuso da conta; a BASE é por dia de Brasília, e uma
    venda às 23h30 de Manaus é do dia seguinte aqui.
    """
    t = str(texto_iso or "").strip()
    if not t:
        return None
    try:
        d = datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        return d.date()
    return d.astimezone(_fuso()).date()


def _ratear(valor, pesos):
    """Divide `valor` proporcional aos pesos, fechando a soma no centavo.

    É como a BASE já reparte o frete de um pedido com dois produtos: 18,31 e
    4,14 para 167,97 e 37,99 (pedido 2000010991639029). None continua None.
    """
    if valor is None:
        return [None] * len(pesos)
    tot = sum(p for p in pesos if p) or 0.0
    if not pesos:
        return []
    if not tot:
        partes = [round(valor / len(pesos), 2)] * len(pesos)
    else:
        partes = [round(valor * (p or 0) / tot, 2) for p in pesos]
    partes[-1] = round(valor - sum(partes[:-1]), 2)
    return partes


# ── Mercado Livre ────────────────────────────────────────────────────────────
SITUACAO_ML_ENVIO = {"delivered": "Entregue", "shipped": "A caminho",
                     "ready_to_ship": "A enviar", "handling": "A enviar",
                     "pending": "A enviar", "not_delivered": "Não entregue",
                     "cancelled": "Cancelado"}


def situacao_ml(pedido, envio=None):
    if str(pedido.get("status") or "") == "cancelled":
        return "Cancelado"
    st_envio = str((envio or {}).get("status") or "")
    return SITUACAO_ML_ENVIO.get(st_envio, str(pedido.get("status") or ""))


def custos_do_envio_ml(custos, uid):
    """(frete, reembolso_flex) que o VENDEDOR paga e recebe neste envio.

    `/shipments/{id}/costs` lista quem paga o quê em `senders`; o vendedor é o
    sender com o nosso user_id. O Flex devolve ao vendedor uma compensação —
    é o "Reembolso Flex" da BASE. A medir contra a BASE (etapa 1).
    """
    if not isinstance(custos, dict):
        return None, None
    meu = None
    for s in custos.get("senders") or []:
        if isinstance(s, dict) and str(s.get("user_id") or "") == str(uid or ""):
            meu = s
            break
    if meu is None:
        senders = [s for s in custos.get("senders") or [] if isinstance(s, dict)]
        meu = senders[0] if len(senders) == 1 else None
    if meu is None:
        return None, None
    return _f(meu.get("cost")), (_f(meu.get("compensation")) or 0.0)


def linhas_ml(conta, pedidos, envios, uid=""):
    """[linha] dos pedidos de UMA conta. Pura.

    `envios`: {shipment_id: {"envio": json, "custos": json}}. O pedido da BASE
    é o número da VENDA, que num carrinho é o `pack_id`; o `id` do pedido vai
    em `alternativos` para a comparação achar qualquer um dos dois.
    """
    plataforma = PLATAFORMA_ML.get(conta, conta)
    # Um envio pode levar vários pedidos (carrinho): o frete é do envio, e
    # se reparte por TODOS os itens dele, não pedido a pedido.
    por_envio = {}
    for p in pedidos or []:
        sid = str(((p.get("shipping") or {}).get("id")) or "")
        por_envio.setdefault(sid, []).append(p)
    fora = []
    for sid, grupo in por_envio.items():
        e = (envios or {}).get(sid) or {}
        frete, flex = custos_do_envio_ml(e.get("custos"), uid) if sid else (None, None)
        itens = []
        for p in grupo:
            num = str(p.get("pack_id") or p.get("id") or "")
            for it in p.get("order_items") or []:
                item = it.get("item") or {}
                qtd = _f(it.get("quantity")) or 0.0
                preco = _f(it.get("unit_price"))
                taxa = _f(it.get("sale_fee"))
                itens.append({
                    "data": _data_br(p.get("date_created")),
                    "situacao": situacao_ml(p, e.get("envio")),
                    "plataforma": plataforma, "pedido": num,
                    "alternativos": sorted({str(p.get("id") or ""), num} - {""}),
                    "sku_plataforma": str(item.get("seller_sku")
                                          or item.get("seller_custom_field") or ""),
                    "produto": str(item.get("title") or ""),
                    "qtd": qtd, "preco": preco,
                    "total": round(preco * qtd, 2) if preco is not None else None,
                    "desconto": 0.0,
                    # sale_fee é POR UNIDADE no item do pedido.
                    "comissao": round(taxa * qtd, 2) if taxa is not None else None,
                    "cancelado": str(p.get("status") or "") == "cancelled"})
        pesos = [i["total"] or 0.0 for i in itens]
        for i, fr, fl in zip(itens, _ratear(frete, pesos), _ratear(flex, pesos)):
            i["frete"], i["reembolso_flex"] = fr, fl
        fora.extend(itens)
    return fora


def ler_ml(conta, tok, uid, dia, req):
    """Pedidos de UM dia de uma conta do ML. {pedidos, envios, erro, amostra}.

    `req(metodo, conta, tok, caminho, params)` é `ml_api.requisitar`. Roda em
    thread: não toca session_state.
    """
    fz = _fuso()
    ini = datetime(dia.year, dia.month, dia.day, tzinfo=fz)
    fim = ini + timedelta(days=1) - timedelta(seconds=1)
    pedidos, erro = [], ""
    for pagina in range(40):
        corpo, erro = req("GET", conta, tok, "/orders/search", {
            "seller": uid, "order.date_created.from": ini.isoformat(timespec="milliseconds"),
            "order.date_created.to": fim.isoformat(timespec="milliseconds"),
            "limit": JANELA_ML, "offset": pagina * JANELA_ML, "sort": "date_asc"})
        if erro:
            break
        lote = (corpo or {}).get("results") or []
        pedidos.extend(lote)
        total = int(((corpo or {}).get("paging") or {}).get("total") or 0)
        if not lote or len(pedidos) >= total:
            break
    envios = {}
    for sid in sorted({str((p.get("shipping") or {}).get("id") or "") for p in pedidos} - {""}):
        e, _e1 = req("GET", conta, tok, f"/shipments/{sid}", None)
        c, _e2 = req("GET", conta, tok, f"/shipments/{sid}/costs", None)
        envios[sid] = {"envio": e if not _e1 else None, "custos": c if not _e2 else None}
    amostra = {}
    if pedidos:
        sid0 = str((pedidos[0].get("shipping") or {}).get("id") or "")
        amostra = {"pedido": pedidos[0], **(envios.get(sid0) or {})}
    return {"pedidos": pedidos, "envios": envios, "erro": erro, "amostra": amostra}


# ── Shopee ───────────────────────────────────────────────────────────────────
SITUACAO_SHOPEE = {"UNPAID": "Não pago", "READY_TO_SHIP": "A enviar",
                   "PROCESSED": "A enviar", "SHIPPED": "Enviado",
                   "TO_CONFIRM_RECEIVE": "Enviado", "COMPLETED": "Concluído",
                   "IN_CANCEL": "Cancelando", "CANCELLED": "Cancelado",
                   "TO_RETURN": "Em devolução"}


def taxas_shopee(escrow):
    """(comissao, frete, reembolso_flex) do repasse de um pedido. Pura.

    `get_escrow_detail` → `order_income`: a comissão da Shopee é a soma das
    tarifas que ela desconta (comissão, serviço e transação). Frete e Flex
    ficam None até a etapa 1 dizer qual campo bate com a BASE.
    """
    inc = ((escrow or {}).get("response") or escrow or {}).get("order_income")
    if not isinstance(inc, dict):
        return None, None, None
    partes = [_f(inc.get(k)) for k in ("commission_fee", "service_fee",
                                       "seller_transaction_fee")]
    com = round(sum(p for p in partes if p), 2) if any(p is not None for p in partes) else None
    return com, None, None


def linhas_shopee(loja, detalhes, escrows):
    """[linha] dos pedidos de UMA loja. Pura.

    `detalhes`: os pedidos de `get_order_detail` (com item_list);
    `escrows`: {order_sn: resposta de get_escrow_detail}.
    """
    plataforma = PLATAFORMA_SHOPEE.get(loja, loja)
    fz = _fuso()
    fora = []
    for o in detalhes or []:
        sn = str(o.get("order_sn") or "")
        try:
            dia = datetime.fromtimestamp(int(o.get("create_time")), fz).date()
        except (TypeError, ValueError):
            dia = None
        status = str(o.get("order_status") or "")
        itens = []
        for it in o.get("item_list") or []:
            qtd = _f(it.get("model_quantity_purchased")) or 0.0
            preco = _f(it.get("model_discounted_price"))
            cheio = _f(it.get("model_original_price"))
            itens.append({
                "data": dia, "situacao": SITUACAO_SHOPEE.get(status, status),
                "plataforma": plataforma, "pedido": sn, "alternativos": [sn],
                "sku_plataforma": str(it.get("model_sku") or it.get("item_sku") or ""),
                "produto": str(it.get("item_name") or ""),
                "qtd": qtd, "preco": preco,
                "total": round(preco * qtd, 2) if preco is not None else None,
                "desconto": (round((cheio - preco) * qtd, 2)
                             if cheio is not None and preco is not None else None),
                "cancelado": status in ("CANCELLED", "IN_CANCEL")})
        com, frete, flex = taxas_shopee((escrows or {}).get(sn))
        pesos = [i["total"] or 0.0 for i in itens]
        for i, c, fr, fl in zip(itens, _ratear(com, pesos), _ratear(frete, pesos),
                                _ratear(flex, pesos)):
            i["comissao"], i["frete"], i["reembolso_flex"] = c, fr, fl
        fora.extend(itens)
    return fora


def ler_shopee(credencial, dia, chamar):
    """Pedidos de UM dia de uma loja. {detalhes, escrows, erro, amostra}.

    `chamar(credencial, caminho, params)` é `shopee_api.chamar`. Thread-safe.
    """
    fz = _fuso()
    ini = datetime(dia.year, dia.month, dia.day, tzinfo=fz)
    fim = ini + timedelta(days=1) - timedelta(seconds=1)
    sns, cursor, erro = [], "", ""
    for _ in range(40):
        corpo, erro = chamar(credencial, "/api/v2/order/get_order_list",
                             {"time_range_field": "create_time",
                              "time_from": int(ini.timestamp()),
                              "time_to": int(fim.timestamp()),
                              "page_size": 100, "cursor": cursor})
        if erro:
            break
        r = (corpo or {}).get("response") or {}
        sns.extend(o.get("order_sn") for o in r.get("order_list") or [] if o.get("order_sn"))
        cursor = str(r.get("next_cursor") or "")
        if not r.get("more"):
            break
    detalhes = []
    for i in range(0, len(sns), DETALHE_SHOPEE):
        if erro:
            break
        corpo, erro = chamar(credencial, "/api/v2/order/get_order_detail",
                             {"order_sn_list": ",".join(sns[i:i + DETALHE_SHOPEE]),
                              "response_optional_fields": "item_list,order_status"})
        if not erro:
            detalhes.extend(((corpo or {}).get("response") or {}).get("order_list") or [])
    escrows = {}
    for sn in sns:
        corpo, e = chamar(credencial, "/api/v2/payment/get_escrow_detail", {"order_sn": sn})
        escrows[sn] = corpo if not e else None
    amostra = {}
    if detalhes:
        sn0 = detalhes[0].get("order_sn")
        amostra = {"pedido": detalhes[0], "repasse": escrows.get(sn0)}
    return {"detalhes": detalhes, "escrows": escrows, "erro": erro, "amostra": amostra}


# ── Bling (Shein e TikTok) ───────────────────────────────────────────────────
def plataforma_do_canal(conta, nome_canal):
    """'Shein1' para o canal Shein da LG; '' se o canal não é Shein/TikTok."""
    n = str(nome_canal or "").lower()
    for chave, nome in PLATAFORMA_BLING.get(conta, {}).items():
        if chave in n:
            return nome
    return ""


def linhas_bling(conta, detalhes, canais, situacoes=None):
    """[linha] dos pedidos Shein/TikTok de UMA conta do Bling. Pura.

    `detalhes`: respostas de `/pedidos/vendas/{id}` (com `data`). Comissão e
    frete vêm de `taxas` do pedido, se o canal as manda ao Bling — a conferir.
    """
    fora = []
    for resp in detalhes or []:
        p = (resp or {}).get("data") if isinstance((resp or {}).get("data"), dict) else resp
        if not isinstance(p, dict):
            continue
        lid = (p.get("loja") or {}).get("id") if isinstance(p.get("loja"), dict) else p.get("loja")
        try:
            lid = int(lid)
        except (TypeError, ValueError):
            lid = None
        plataforma = plataforma_do_canal(conta, (canais or {}).get(lid, ""))
        if not plataforma:
            continue
        sid = (p.get("situacao") or {}).get("id") if isinstance(p.get("situacao"), dict) else None
        try:
            sid = int(sid)
        except (TypeError, ValueError):
            sid = None
        nome_sit = str((situacoes or {}).get(sid, "") or "")
        taxas = p.get("taxas") if isinstance(p.get("taxas"), dict) else {}
        num = str(p.get("numeroLoja") or "").strip()
        try:
            dia = datetime.strptime(str(p.get("data") or "")[:10], "%Y-%m-%d").date()
        except ValueError:
            dia = None
        itens = []
        for it in p.get("itens") or []:
            qtd = _f(it.get("quantidade")) or 0.0
            preco = _f(it.get("valor"))
            itens.append({
                "data": dia, "situacao": nome_sit, "plataforma": plataforma,
                "pedido": num, "alternativos": [num],
                "sku_plataforma": str(it.get("codigo") or ""),
                "produto": str(it.get("descricao") or ""),
                "qtd": qtd, "preco": preco,
                "total": round(preco * qtd, 2) if preco is not None else None,
                "desconto": _f(it.get("desconto")),
                "cancelado": "CANCEL" in nome_sit.upper()})
        pesos = [i["total"] or 0.0 for i in itens]
        for i, c, fr in zip(itens, _ratear(_f(taxas.get("taxaComissao")), pesos),
                            _ratear(_f(taxas.get("custoFrete")), pesos)):
            i["comissao"], i["frete"], i["reembolso_flex"] = c, fr, 0.0
        fora.extend(itens)
    return fora


def ler_bling(conta, dia, get, canais):
    """Pedidos Shein/TikTok de UM dia. {detalhes, erro, amostra}.

    Lista o dia inteiro (todos os canais) e só busca o DETALHE dos pedidos de
    canal Shein/TikTok — os de ML e Shopee vêm da própria plataforma.
    """
    txt = dia.isoformat()
    lista, erro = [], ""
    for pagina in range(1, 31):
        resp, erro = get(conta, "/pedidos/vendas", {"dataInicial": txt, "dataFinal": txt,
                                                    "pagina": pagina, "limite": 100})
        if erro:
            break
        lote = (resp or {}).get("data") or []
        lista.extend(lote)
        if len(lote) < 100:
            break
    detalhes = []
    for p in lista:
        lid = (p.get("loja") or {}).get("id") if isinstance(p.get("loja"), dict) else None
        try:
            lid = int(lid)
        except (TypeError, ValueError):
            continue
        if not plataforma_do_canal(conta, (canais or {}).get(lid, "")):
            continue
        d, e = get(conta, f"/pedidos/vendas/{p.get('id')}", None)
        if not e:
            detalhes.append(d)
    return {"detalhes": detalhes, "erro": erro,
            "amostra": {"pedido": detalhes[0]} if detalhes else {}}


# ── Comparação com a BASE ────────────────────────────────────────────────────
def _num_base(v):
    import base_vendas as _bv
    return _bv._num(v, None)


def _pedido_txt(v):
    """O número do pedido como texto. A planilha guarda 38 deles como número,
    e um float grande viraria '2.000011032061653e+15'."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v if v is not None else "").strip()


def linhas_da_base(registros, dia):
    """[linha] da BASE de um dia, nas mesmas chaves do leitor. Pura.

    `registros`: dicionários com os nomes de coluna da planilha.
    """
    fora = []
    for r in registros or []:
        d = r.get("Data")
        d = d.date() if hasattr(d, "date") else d
        if d != dia:
            continue
        fora.append({"data": d, "situacao": str(r.get("Situação") or ""),
                     "plataforma": str(r.get("Plataforma") or "").strip(),
                     "pedido": _pedido_txt(r.get("Pedido")),
                     "sku": str(r.get("SKU") or ""),
                     "produto": str(r.get("Produto") or ""),
                     "qtd": _num_base(r.get("Quantidade")),
                     "preco": _num_base(r.get("Preço unitário")),
                     "total": _num_base(r.get("Total dos Produtos")),
                     "desconto": _num_base(r.get("Desconto")),
                     "comissao": _num_base(r.get("Taxa de Comissão")),
                     "frete": _num_base(r.get("Custo de Frete")),
                     "reembolso_flex": _num_base(r.get("Reembolso Flex"))})
    return fora


def _somar(linhas):
    """{coluna: soma | None}: None quando NENHUMA linha tem a coluna lida."""
    fora = {}
    for c in SOMAVEIS:
        vals = [l.get(c) for l in linhas]
        lidos = [v for v in vals if v is not None]
        fora[c] = round(sum(lidos), 2) if lidos else None
    return fora


def comparar(base, lidas, plataformas):
    """Pedido a pedido, o que a BASE tem contra o que a plataforma deu. Pura.

    Só entram as `plataformas` que foram lidas: a BASE tem Shein, e se o Bling
    não respondeu, a Shein não pode aparecer como "faltando no Studio".

    {"por_coluna": {col: {"batem", "diferem", "sem_leitura"}},
     "so_na_base": [...], "so_na_plataforma": [...], "diferencas": [...],
     "pedidos": n}
    """
    alvo = set(plataformas)
    b = {}
    for l in base:
        if l["plataforma"] in alvo:
            b.setdefault((l["plataforma"], l["pedido"]), []).append(l)
    p, apelido = {}, {}
    for l in lidas:
        if l["plataforma"] not in alvo:
            continue
        chave = (l["plataforma"], l["pedido"])
        p.setdefault(chave, []).append(l)
        for alt in l.get("alternativos") or []:
            apelido[(l["plataforma"], alt)] = chave
    por_coluna = {c: {"batem": 0, "diferem": 0, "sem_leitura": 0} for c in SOMAVEIS}
    diferencas, so_base, casados = [], [], set()
    for chave, linhas_b in sorted(b.items()):
        ch_p = chave if chave in p else apelido.get(chave)
        if ch_p is None:
            so_base.append({"plataforma": chave[0], "pedido": chave[1],
                            "produto": linhas_b[0]["produto"],
                            "total": _somar(linhas_b)["total"]})
            continue
        casados.add(ch_p)
        sb, sp = _somar(linhas_b), _somar(p[ch_p])
        for c in SOMAVEIS:
            if sp[c] is None:
                por_coluna[c]["sem_leitura"] += 1
            elif abs((sb[c] or 0.0) - sp[c]) <= TOLERANCIA:
                por_coluna[c]["batem"] += 1
            else:
                por_coluna[c]["diferem"] += 1
                diferencas.append({"plataforma": chave[0], "pedido": chave[1],
                                   "coluna": ROTULO[c], "base": sb[c], "studio": sp[c]})
    so_plat = [{"plataforma": k[0], "pedido": k[1], "produto": v[0]["produto"],
                "situacao": v[0]["situacao"], "total": _somar(v)["total"]}
               for k, v in sorted(p.items()) if k not in casados]
    return {"por_coluna": por_coluna, "so_na_base": so_base,
            "so_na_plataforma": so_plat, "diferencas": diferencas,
            "pedidos": len(b)}


# ── Gravação na BASE (dono, 15/12) ───────────────────────────────────────────
# Onde cada coluna da venda mora na BASE DE VENDAS 2026. As demais colunas
# (A, B, Q–AF, AH, AJ–AR, e K, M, AG, AI se a última linha tiver fórmula
# nelas) recebem a fórmula da última linha preenchida, em R1C1.
LETRA = {"data": "C", "situacao": "D", "plataforma": "E", "pedido": "F",
         "sku": "G", "produto": "H", "qtd": "I", "preco": "J", "total": "K",
         "desconto": "L", "comissao": "N", "frete": "O", "reembolso_flex": "P"}
ULTIMA_COLUNA = "AR"
# Fora das listas do dono: fórmula na última linha estende; valor fica vazio,
# e a prévia avisa. K é a exceção: "Total dos Produtos" é coluna da venda
# (01/12, no topo deste arquivo) — sem fórmula, recebe o total lido.
FORA_DAS_LISTAS = ("K", "M", "AG", "AI")
DIAS_POR_BLOCO = 7


def _indice(letra):
    n = 0
    for ch in letra:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _letra(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


N_COLUNAS = _indice(ULTIMA_COLUNA) + 1


def _norm_txt(t):
    """Chave de texto: sem espaço duplo, sem caixa. O nome com '+' e '()'
    passa como está — é texto, não padrão."""
    return " ".join(str(t if t is not None else "").split()).casefold()


def chave_venda(plataforma, pedido, produto):
    """Plataforma + Pedido + Produto: o que diz que a venda JÁ está na BASE."""
    return (_norm_txt(plataforma), _norm_txt(_pedido_txt(pedido)), _norm_txt(produto))


def ultima_linha_com_pedido(coluna, primeira=1):
    """Número da linha (1-based) da última célula de Pedido preenchida.

    `coluna`: a matriz de uma coluna que a Graph devolve ([[v], [v], ...]),
    começando na linha `primeira`. O tamanho declarado não conta (Forma 10):
    vale a última célula que TEM pedido."""
    ult = 0
    for i, cel in enumerate(coluna or []):
        v = cel[0] if isinstance(cel, (list, tuple)) and cel else cel
        if str(v if v is not None else "").strip():
            ult = i
    return primeira + ult if coluna else 0


def chaves_existentes(linhas):
    """{chave} das linhas da BASE. `linhas`: [[plataforma, pedido, sku, produto]]
    (as colunas E:H como a Graph devolve)."""
    return {chave_venda(l[0], l[1], l[3]) for l in linhas or []
            if len(l) >= 4 and str(l[1] if l[1] is not None else "").strip()}


def vendas_novas(lidas, existentes):
    """As vendas lidas que a BASE não tem, sem repetir dentro da própria
    leitura, na ordem data → plataforma → pedido. Itens do mesmo pedido saem
    em linhas seguidas."""
    vistas, fora = set(existentes), []
    for l in sorted(lidas, key=lambda x: (str(x.get("data") or ""), x["plataforma"],
                                           x["pedido"])):
        k = chave_venda(l["plataforma"], l["pedido"], l["produto"])
        if k in vistas:
            continue
        vistas.add(k)
        fora.append(l)
    return fora


def data_serial(d):
    """date → número de série do Excel (o que a célula de data guarda)."""
    from datetime import date
    return (d - date(1899, 12, 30)).days


def modelo_da_linha(formulas_r1c1, formatos):
    """Do que a última linha preenchida tem, o que cada linha nova recebe.

    {"formulas": {i: "=..."}, "formatos": [..], "avisos": [...]}. Pura."""
    f = list(formulas_r1c1 or [])[:N_COLUNAS] + [""] * N_COLUNAS
    fmt = list(formatos or [])[:N_COLUNAS] + ["General"] * N_COLUNAS
    venda = {_indice(x) for x in LETRA.values()}
    formulas, avisos = {}, []
    for i in range(N_COLUNAS):
        txt = f[i] if isinstance(f[i], str) else ""
        letra = _letra(i)
        if txt.startswith("="):
            if i in venda and letra != "K":
                avisos.append(f"{letra} tem fórmula na última linha, mas é coluna da "
                              "venda: o Studio grava o valor.")
                continue
            formulas[i] = txt
        elif i not in venda and str(f[i] if f[i] is not None else "").strip():
            avisos.append(f"{letra} tem VALOR (não fórmula) na última linha: fica vazia "
                          "nas linhas novas.")
    return {"formulas": formulas, "formatos": fmt[:N_COLUNAS], "avisos": avisos}


def _texto_celula(v):
    """Texto que a Graph não pode reinterpretar. Pedido de 16 dígitos virando
    número perde o último (o Excel guarda 15); nome começando com = + - @
    virando fórmula quebra a linha. O apóstrofo diz "é texto" ao Excel."""
    t = str(v if v is not None else "")
    if t[:1] in ("=", "+", "-", "@") or (t.strip().isdigit() and len(t.strip()) > 15):
        return "'" + t
    return t


def linha_da_base(venda, modelo, sku=""):
    """A linha da matriz (A..AR) de uma venda: valor nas colunas da venda,
    fórmula onde o modelo tem, "" no resto. Pura."""
    lin = [""] * N_COLUNAS
    for i, txt in modelo["formulas"].items():
        lin[i] = txt
    for campo, letra in LETRA.items():
        i = _indice(letra)
        if campo == "total" and i in modelo["formulas"]:
            continue
        if campo == "sku":
            v = sku or ""
        elif campo == "data":
            v = data_serial(venda["data"]) if venda.get("data") else ""
        else:
            v = venda.get(campo)
        if campo in ("situacao", "plataforma", "pedido", "sku", "produto"):
            v = _texto_celula(v)
        lin[i] = "" if v is None else v
    return lin


def blocos_de_dias(inicio, fim, dias=DIAS_POR_BLOCO):
    """[(ini, fim)] de no máximo `dias` dias, de `inicio` a `fim`."""
    fora, d = [], inicio
    while d <= fim:
        f = min(d + timedelta(days=dias - 1), fim)
        fora.append((d, f))
        d = f + timedelta(days=1)
    return fora


def texto_previa(novas, inicio, fim, sem_sku):
    return (f"{len(novas)} venda(s) nova(s) de {inicio:%d/%m} a {fim:%d/%m} · "
            f"{len(sem_sku)} sem SKU no histórico")


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import date
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # O RATEIO É O DA BASE: pedido 2000010991639029 (MercadoLivre3) tem dois
    # produtos, 167,97 e 37,99, e a BASE repartiu o frete 22,45 em 18,31 e 4,14.
    ok("rateio do frete igual ao da BASE",
       _ratear(22.45, [167.97, 37.99]) == [18.31, 4.14])
    ok("rateio fecha no centavo", round(sum(_ratear(10.0, [1, 1, 1])), 2) == 10.0)
    ok("rateio de None continua None", _ratear(None, [1, 2]) == [None, None])

    # ML: um carrinho (pack) com dois pedidos no MESMO envio, Flex.
    # Forma da resposta: /orders/search e /shipments/{id}/costs, como a
    # documentação do ML descreve — a etapa 1 mede contra a BASE de verdade.
    _peds = [
        {"id": 2000011032061001, "pack_id": 2000011032061653, "status": "paid",
         "date_created": "2026-11-04T23:30:00.000-04:00", "shipping": {"id": 777},
         "order_items": [{"item": {"title": "Kit A", "seller_sku": "MS-1656"},
                          "quantity": 1, "unit_price": 59.99, "sale_fee": 7.0}]},
        {"id": 2000011032061002, "pack_id": 2000011032061653, "status": "paid",
         "date_created": "2026-11-04T23:30:00.000-04:00", "shipping": {"id": 777},
         "order_items": [{"item": {"title": "Kit B", "seller_sku": "MS-220"},
                          "quantity": 1, "unit_price": 24.99, "sale_fee": 3.0}]}]
    _env = {"777": {"envio": {"status": "delivered"},
                    "custos": {"senders": [{"user_id": 55, "cost": 0,
                                            "compensation": 10.9}]}}}
    _ml = linhas_ml("ml4", _peds, _env, uid="55")
    ok("ML: uma linha por item", len(_ml) == 2)
    ok("ML: pedido é o pack, como na BASE",
       {l["pedido"] for l in _ml} == {"2000011032061653"})
    ok("ML: o id do pedido vai como alternativo",
       "2000011032061001" in _ml[0]["alternativos"])
    ok("ML: plataforma pelo nome da BASE", _ml[0]["plataforma"] == "MercadoLivre4")
    ok("ML: 23h30 de Manaus é o dia seguinte em Brasília",
       _ml[0]["data"] == date(2026, 11, 5))
    ok("ML: Flex rateado pelos dois itens, como a BASE (7,69 + 3,21)",
       [l["reembolso_flex"] for l in _ml] == [7.69, 3.21])
    ok("ML: situação pelo envio", _ml[0]["situacao"] == "Entregue")
    _ml_sem = linhas_ml("ml1", _peds[:1], {"777": {"envio": None, "custos": None}}, uid="55")
    ok("ML: custo de envio não lido fica None, não zero",
       _ml_sem[0]["frete"] is None and _ml_sem[0]["reembolso_flex"] is None)
    _canc = linhas_ml("ml1", [{**_peds[0], "status": "cancelled"}], _env, uid="55")
    ok("ML: cancelado marcado", _canc[0]["cancelado"] and _canc[0]["situacao"] == "Cancelado")

    # Shopee: nome do pior tipo que existe na BASE (acento, símbolo, espaço duplo).
    _det = [{"order_sn": "261105FRBRY195", "create_time": 1762311600,
             "order_status": "COMPLETED",
             "item_list": [{"item_name": "Carimbo Para Chá De Bebê  Revelação + KIT (2)",
                            "model_sku": "MS-624", "model_quantity_purchased": 1,
                            "model_discounted_price": 37.79,
                            "model_original_price": 41.99}]}]
    _esc = {"261105FRBRY195": {"response": {"order_income": {
        "commission_fee": 6.98, "service_fee": 4.0, "seller_transaction_fee": 0}}}}
    _sh = linhas_shopee("shp1", _det, _esc)
    ok("Shopee: plataforma", _sh[0]["plataforma"] == "Shopee1")
    ok("Shopee: comissão = soma das tarifas do repasse", _sh[0]["comissao"] == 10.98)
    ok("Shopee: desconto = cheio − pago", _sh[0]["desconto"] == 4.2)
    ok("Shopee: nome com símbolo passa inteiro",
       _sh[0]["produto"] == "Carimbo Para Chá De Bebê  Revelação + KIT (2)")
    ok("Shopee: frete ainda sem leitura fica None", _sh[0]["frete"] is None)
    ok("Shopee: sem repasse, comissão None",
       linhas_shopee("shp1", _det, {})[0]["comissao"] is None)

    # Bling: só Shein/TikTok, pelo nome do canal; ML no Bling é ignorado.
    _canais = {10: "Shein LG", 11: "Mercado Livre LG"}
    _bl = linhas_bling("lg", [
        {"data": {"numeroLoja": "GSH19J313002XUC", "data": "2026-11-01",
                  "loja": {"id": 10}, "situacao": {"id": 9},
                  "taxas": {"taxaComissao": 9.9, "custoFrete": 4},
                  "itens": [{"codigo": "MS-1957", "descricao": "Produto",
                             "quantidade": 1, "valor": 54.99, "desconto": 0}]}},
        {"data": {"numeroLoja": "2000", "data": "2026-11-01", "loja": {"id": 11},
                  "itens": [{"codigo": "X", "quantidade": 1, "valor": 1}]}}],
        _canais, {9: "Atendido"})
    ok("Bling: só o canal Shein entra", len(_bl) == 1 and _bl[0]["plataforma"] == "Shein1")
    ok("Bling: comissão e frete das taxas do pedido",
       _bl[0]["comissao"] == 9.9 and _bl[0]["frete"] == 4.0)
    ok("Bling: canal da MS vira Shein2", plataforma_do_canal("ms", "SHEIN MS") == "Shein2")

    # Comparação: a entrada da BASE vem na forma de `controle_ms.ler`
    # (nomes de coluna da planilha, números como o openpyxl devolve).
    _reg = [{"Data": datetime(2026, 11, 5), "Situação": "Entregue",
             "Plataforma": "MercadoLivre4", "Pedido": "2000011032061653",
             "SKU": "MS-1656", "Produto": "Kit A", "Quantidade": 1,
             "Preço unitário": 59.99, "Total dos Produtos": 59.99, "Desconto": 0,
             "Taxa de Comissão": 7.0, "Custo de Frete": 0, "Reembolso Flex": 7.69},
            {"Data": datetime(2026, 11, 5), "Situação": "Entregue",
             "Plataforma": "MercadoLivre4", "Pedido": "2000011032061653",
             "SKU": "MS-220", "Produto": "Kit B", "Quantidade": 1,
             "Preço unitário": 24.99, "Total dos Produtos": 24.99, "Desconto": 0,
             "Taxa de Comissão": 3.0, "Custo de Frete": 0, "Reembolso Flex": 3.21},
            {"Data": datetime(2026, 11, 5), "Plataforma": "Shein1", "Pedido": "GSH1",
             "Total dos Produtos": 10},
            {"Data": datetime(2026, 11, 5), "Plataforma": "MercadoLivre4",
             "Pedido": "999", "Produto": "Só na BASE", "Total dos Produtos": 5}]
    _b = linhas_da_base(_reg, date(2026, 11, 5))
    _c = comparar(_b, _ml, ["MercadoLivre4"])
    ok("comparar: pedido do carrinho casa e todas as colunas batem",
       _c["por_coluna"]["reembolso_flex"]["batem"] == 1 and not _c["diferencas"])
    ok("comparar: plataforma não lida (Shein) não vira 'faltando'",
       all(x["plataforma"] == "MercadoLivre4" for x in _c["so_na_base"]))
    ok("comparar: pedido só na BASE aparece", [x["pedido"] for x in _c["so_na_base"]] == ["999"])
    _ml_dif = [dict(l, comissao=l["comissao"] + 1) for l in _ml]
    _c2 = comparar(_b, _ml_dif, ["MercadoLivre4"])
    ok("comparar: comissão diferente é apontada com os dois valores",
       _c2["diferencas"] and _c2["diferencas"][0]["coluna"] == "Taxa de Comissão"
       and _c2["diferencas"][0]["base"] == 10.0 and _c2["diferencas"][0]["studio"] == 12.0)
    _c4 = comparar(_b, [dict(l, frete=None) for l in _ml], ["MercadoLivre4"])
    ok("comparar: frete None é 'sem leitura'",
       _c4["por_coluna"]["frete"]["sem_leitura"] == 1
       and _c4["por_coluna"]["frete"]["batem"] == 0)
    ok("comparar: pedido com Pedido numérico (int na planilha) casa",
       linhas_da_base([{**_reg[0], "Pedido": 2000011032061653}],
                      date(2026, 11, 5))[0]["pedido"] == "2000011032061653"
       and _pedido_txt(2000011032061653.0) == "2000011032061653")

    # OS NOMES SÃO OS DA BASE, e as contas são as que o Studio tem ligadas.
    # Os nomes da BASE saíram da cópia de 16/11 (contagem da coluna E).
    import bling_api as _B
    import ml_api as _M
    import shopee_api as _S
    _na_base = {"MercadoLivre1", "MercadoLivre2", "MercadoLivre3", "MercadoLivre4",
                "Shopee1", "Shopee2", "Shein1", "Shein2"}
    ok("contas do ML = as do Studio, com os nomes da BASE",
       set(PLATAFORMA_ML) == set(_M.CONTAS)
       and set(PLATAFORMA_ML.values()) <= _na_base)
    ok("lojas da Shopee = as do Studio, com os nomes da BASE",
       set(PLATAFORMA_SHOPEE) == set(_S.LOJAS)
       and set(PLATAFORMA_SHOPEE.values()) <= _na_base)
    ok("Bling: contas do Studio, e a Shein com os nomes da BASE",
       set(PLATAFORMA_BLING) == set(_B.CONTAS)
       and {v["shein"] for v in PLATAFORMA_BLING.values()} == {"Shein1", "Shein2"})
    ok("toda coluna somável tem rótulo e é coluna da venda",
       set(SOMAVEIS) <= set(COLUNAS) and all(c in ROTULO for c in SOMAVEIS))

    # A CADEIA INTEIRA, com a rede trocada: ler_* → linhas_* → comparar.
    _chamadas = []

    def _req(metodo, conta, tok, caminho, params):
        _chamadas.append(caminho)
        if caminho == "/orders/search":
            pag = params["offset"] // JANELA_ML
            lote = _peds if pag == 0 else []
            return {"results": lote, "paging": {"total": len(_peds)}}, ""
        if caminho.endswith("/costs"):
            return _env["777"]["custos"], ""
        if caminho.startswith("/shipments/"):
            return _env["777"]["envio"], ""
        return None, "inesperado"

    _lm = ler_ml("ml4", "tok", "55", date(2026, 11, 5), _req)
    ok("ler_ml: uma página e para no total",
       _chamadas.count("/orders/search") == 1 and len(_lm["pedidos"]) == 2)
    ok("ler_ml: um envio lido uma vez só (o carrinho divide o envio)",
       _chamadas.count("/shipments/777") == 1 and _chamadas.count("/shipments/777/costs") == 1)
    _cadeia = linhas_ml("ml4", _lm["pedidos"], _lm["envios"], "55")
    ok("cadeia ML → comparar: tudo bate com a BASE",
       not comparar(_b, _cadeia, ["MercadoLivre4"])["diferencas"])
    ok("ler_ml: erro da API vira erro, sem quebrar",
       ler_ml("ml4", "t", "55", date(2026, 11, 5),
              lambda *a: (None, "401"))["erro"] == "401")

    def _chamar(cred, caminho, params=None):
        _chamadas.append(caminho)
        if caminho.endswith("get_order_list"):
            return {"response": {"order_list": [{"order_sn": "261105FRBRY195"}],
                                 "more": False}}, ""
        if caminho.endswith("get_order_detail"):
            return {"response": {"order_list": _det}}, ""
        if caminho.endswith("get_escrow_detail"):
            return _esc[params["order_sn"]], ""
        return None, "inesperado"

    _ls = ler_shopee(("p", "k", "t", "s"), date(2026, 11, 5), _chamar)
    _sh2 = linhas_shopee("shp1", _ls["detalhes"], _ls["escrows"])
    ok("cadeia Shopee: o repasse lido chega à comissão",
       _sh2 and _sh2[0]["comissao"] == 10.98 and _ls["amostra"]["repasse"])

    _gets = []

    def _get(conta, caminho, params=None):
        _gets.append(caminho)
        if caminho == "/pedidos/vendas":
            return {"data": [{"id": 1, "loja": {"id": 10}},
                             {"id": 2, "loja": {"id": 11}}]}, ""
        return {"data": {"numeroLoja": f"P{caminho[-1]}", "data": "2026-11-05",
                         "loja": {"id": 10 if caminho.endswith("1") else 11},
                         "itens": [{"quantidade": 1, "valor": 10}]}}, ""

    _lb = ler_bling("lg", date(2026, 11, 5), _get, _canais)
    ok("ler_bling: só busca o detalhe do pedido Shein, não o do ML",
       "/pedidos/vendas/1" in _gets and "/pedidos/vendas/2" not in _gets)
    ok("cadeia Bling: o pedido Shein vira linha Shein1",
       [l["plataforma"] for l in linhas_bling("lg", _lb["detalhes"], _canais)] == ["Shein1"])

    # ── Gravação na BASE: a entrada vem da cadeia (linhas_ml / linhas_shopee).
    ok("ULTIMA_COLUNA: a BASE vai até AR, 44 colunas",
       ULTIMA_COLUNA == "AR" and _indice(ULTIMA_COLUNA) + 1 == N_COLUNAS == 44)
    ok("_norm_txt: espaço duplo e caixa não contam; + ( ) seguem como texto",
       _norm_txt("Carimbo  Para + KIT (2)") == "carimbo para + kit (2)"
       and _norm_txt(None) == "" and _norm_txt(" A ") == "a")
    ok("letras: A=0, P=15, AR=43", _indice("A") == 0 and _indice("P") == 15
       and _indice("AR") == 43 and _letra(43) == "AR" and N_COLUNAS == 44)
    _colF = [["Pedido"], ["1"], [2000011032061653], [""], ["X9"], [None], [""]]
    ok("última linha com Pedido ignora o vazio do fim (Forma 10)",
       ultima_linha_com_pedido(_colF, 1) == 5)
    ok("coluna vazia: linha 0", ultima_linha_com_pedido([], 1) == 0)
    _exist = chaves_existentes([["Shopee1", "261105FRBRY195", "MS-624",
                                 "Carimbo Para Chá De Bebê  Revelação + KIT (2)"],
                                ["MercadoLivre4", 2000011032061653.0, "", "Kit A"]])
    _lidas = _sh2 + _cadeia
    _nv = vendas_novas(_lidas, _exist)
    ok("já na BASE não volta: o nome real com + ( ) e espaço duplo casa",
       [l["produto"] for l in _nv] == ["Kit B"])
    ok("rodar de novo não grava nada",
       vendas_novas(_lidas, _exist | {chave_venda(l["plataforma"], l["pedido"], l["produto"])
                                      for l in _nv}) == [])
    ok("a mesma venda lida duas vezes entra uma vez",
       len(vendas_novas(_cadeia + _cadeia, set())) == 2)
    ok("data em número de série do Excel", data_serial(date(2026, 11, 5)) == 46331)
    _mod_f = [""] * 44
    _mod_f[0] = "=MONTH(RC[2])"
    _mod_f[10] = "=RC[-2]*RC[-1]"
    _mod_f[12] = "=IFERROR(VLOOKUP(RC[-6],'PREÇO DE CUSTO.'!C2:C5,4,0),0)"
    _mod_f[32] = "123"
    _mod_f[16] = "=RC[-6]-RC[-5]"
    _mod_f[2] = "=TODAY()"
    _mod = modelo_da_linha(_mod_f, ["dd/mm/yyyy"] * 44)
    ok("modelo: fórmula de A, K, M e Q estende",
       set(_mod["formulas"]) == {0, 10, 12, 16})
    ok("modelo: valor em AG e fórmula em coluna da venda (C) viram aviso",
       any(a.startswith("AG ") for a in _mod["avisos"])
       and any(a.startswith("C ") for a in _mod["avisos"]))
    _lin = linha_da_base(_nv[0], _mod, sku="MS-220")
    ok("linha: valores da venda nas letras da BASE",
       _lin[_indice("E")] == "MercadoLivre4" and _lin[_indice("G")] == "MS-220"
       and _lin[_indice("H")] == "Kit B" and _lin[_indice("I")] == 1.0
       and _lin[_indice("C")] == 46331 and _lin[_indice("P")] == 3.21)
    ok("linha: pedido de 16 dígitos vai como TEXTO (o Excel guarda 15)",
       _lin[_indice("F")] == "'2000011032061653")
    ok("linha: K com fórmula fica com a fórmula; sem fórmula recebe o total",
       _lin[10] == "=RC[-2]*RC[-1]"
       and linha_da_base(_nv[0], modelo_da_linha([""] * 44, None))[10] == 24.99)
    ok("linha: produto que começa com + ou = não vira fórmula",
       linha_da_base({**_nv[0], "produto": "+ KIT (2)"}, _mod)[7] == "'+ KIT (2)"
       and linha_da_base({**_nv[0], "produto": "= X"}, _mod)[7] == "'= X")
    ok("linha: SKU não achado fica vazio, frete não lido fica vazio",
       linha_da_base({**_nv[0], "frete": None}, _mod)[_indice("G")] == ""
       and linha_da_base({**_nv[0], "frete": None}, _mod)[_indice("O")] == "")
    ok("linha: 44 colunas, coluna sem fórmula nem venda fica vazia",
       len(_lin) == 44 and _lin[_indice("AI")] == "" and _lin[_indice("AG")] == "")
    ok("blocos de 7 dias cobrem o período sem buraco",
       blocos_de_dias(date(2026, 11, 5), date(2026, 11, 20))
       == [(date(2026, 11, 5), date(2026, 11, 11)), (date(2026, 11, 12), date(2026, 11, 18)),
           (date(2026, 11, 19), date(2026, 11, 20))])
    ok("prévia no formato do dono",
       texto_previa([1, 2], date(2026, 11, 5), date(2026, 11, 6), [1])
       == "2 venda(s) nova(s) de 05/11 a 06/11 · 1 sem SKU no histórico")

    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
