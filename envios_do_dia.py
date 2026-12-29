"""envios_do_dia.py — os pedidos A ENVIAR de cada plataforma, e a ordem de separação.

POR QUE ELE EXISTE
------------------
Dono, 25/12: "uma tela resumo para visualizar os pedidos a enviar por
plataforma e opção de gerar uma ordem de separação para imprimir com os
produtos e quantidades por plataforma (...) a quantidade na modalidade Flex e
nos demais envios." A tela é `envios_do_dia_tela.py` (Gestão › Operacional).

«A ENVIAR» = PAGO E AINDA NÃO DESPACHADO
---------------------------------------
    ML        envio em `ready_to_ship`, FORA o Full (`logistic_type`
              fulfillment, que sai do armazém do ML). Flex = `self_service`.
              O `handling` (pago, o vendedor ainda não pode despachar) NÃO
              entra, e é contado à parte — nada some calado.
    Shopee    READY_TO_SHIP e PROCESSED, fora o Full da Shopee
              (`fulfillment_flag` fulfilled_by_shopee).
    Shein,    pelo Bling. A situação do Bling é configurável por conta
    TikTok    (`bling_api.py:587`): o nome não se chumba no chute.

O QUE AINDA NÃO ESTÁ FIXADO (Triagem, 25/12 — confirmar pelo dado de produção)
------------------------------------------------------------------------------
`CANAIS_FLEX_SHOPEE`, `CANAIS_DEMAIS_SHOPEE` e `SITUACOES_A_ENVIAR_BLING`
nascem VAZIOS. Enquanto vazios: o pedido da Shopee aparece como «canal não
reconhecido: <nome real>» (nunca calado em «demais»), e Shein/TikTok dizem
«aguardando confirmação da situação». O bloco «Conferência das fontes» da
tela mostra os nomes reais que chegaram — é dali que se fixam.

CUSTO (passo 8 do @)
--------------------
Nada aqui roda no desenho da tela: `disparar` põe a leitura numa thread, e o
resultado vale `VALIDADE_MIN` minutos para todo mundo. Cada atualização conta
as próprias chamadas (`chamadas` no resultado). O ML exige 1 chamada de envio
por pedido: o envio que já saiu (shipped/delivered/cancelled) fica em
`_ENVIO_FINAL` e não se relê, e o teto `MAX_ENVIOS_ML` por conta é avisado em
voz alta quando bate.
"""

import html as _html
import io
import threading
from datetime import datetime, timedelta

PLATAFORMAS = ("ML", "Shopee", "Shein", "TikTok")
FLEX, DEMAIS = "flex", "demais"
ROTULO_MOD = {FLEX: "⚡ Flex", DEMAIS: "📦 Demais envios"}
NAO_RECONHECIDO = "?"            # modalidade "?<canal>": canal não reconhecido

# ── O que conta como Flex / a enviar (a confirmar pelo dado; ver topo) ───────
CANAIS_FLEX_SHOPEE = ()          # nomes EXATOS de shipping_carrier que são Flex
CANAIS_DEMAIS_SHOPEE = ()        # nomes EXATOS que são os demais envios
SITUACOES_A_ENVIAR_BLING = ()    # nomes (maiúsculo) das situações «a enviar»

DIAS_ML = 5                      # pedidos pagos dos últimos N dias (fim de semana + feriado)
DIAS_SHOPEE = 15                 # a janela máxima do get_order_list
DIAS_BLING = 15
JANELA_ML = 50
DETALHE_SHOPEE = 50
MAX_ENVIOS_ML = 400              # chamadas de envio por conta e por atualização
VALIDADE_MIN = 5                 # o resultado vale para todos por N minutos

ML_A_ENVIAR = ("ready_to_ship",)
ML_FULL = "fulfillment"
ML_FLEX = "self_service"
ML_FINAIS = ("shipped", "delivered", "not_delivered", "cancelled")
SHOPEE_A_ENVIAR = ("READY_TO_SHIP", "PROCESSED")
SHOPEE_FULL = "fulfilled_by_shopee"

_TRAVA = threading.Lock()
_LEITURA = {}         # {"rodando", "inicio", "resultado", "erro", "fim"}
_ENVIO_FINAL = {}     # {(conta, shipment_id): status final} — não se relê


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _txt(v):
    return " ".join(str(v if v is not None else "").split())


def _fuso():
    import placar_core as _pc
    return _pc.FUSO


def _dia_do_iso(txt, fz):
    """A data local de um '2026-12-25T10:00:00.000-03:00' (ou None)."""
    t = str(txt or "").strip()
    if not t:
        return None
    try:
        d = datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d.astimezone(fz) if d.tzinfo else d).date()


def _item(sku, titulo, variacao, item, var_id, qtd):
    return {"sku": _txt(sku).upper(), "titulo": _txt(titulo), "variacao": _txt(variacao),
            "item": str(item or ""), "var_id": str(var_id or ""), "qtd": int(round(_f(qtd)))}


# ── Mercado Livre ────────────────────────────────────────────────────────────
def prazo_ml(envio, fz):
    """A data-limite de despacho que o ML informa, ou None. Lida de mais de um
    lugar porque o formato do envio varia (a conferir com um envio real)."""
    so = (envio or {}).get("shipping_option") or {}
    lt = (envio or {}).get("lead_time") or {}
    for bloco in (so, lt):
        lim = bloco.get("estimated_handling_limit") if isinstance(bloco, dict) else None
        if isinstance(lim, dict) and lim.get("date"):
            return _dia_do_iso(lim["date"], fz)
    return None


def logistica_ml(envio):
    e = envio or {}
    return str(e.get("logistic_type") or (e.get("logistic") or {}).get("type") or "")


def ml_a_enviar(conta, pedidos, envios, hoje, fz):
    """(envios a enviar, contagem do que ficou de fora). Pura.

    Um ENVIO é um pedido para a separação: o carrinho (pack) põe dois pedidos
    no mesmo envio, e ele conta UMA vez, com os itens dos dois. Pedido repetido
    entre páginas da busca entra uma vez só (pelo id)."""
    vistos, por_envio, fora = set(), {}, {}
    for p in pedidos or []:
        pid = str(p.get("id") or "")
        if not pid or pid in vistos:
            continue
        vistos.add(pid)
        if str(p.get("status") or "") != "paid":
            continue
        if "delivered" in (p.get("tags") or []):
            fora["entregue"] = fora.get("entregue", 0) + 1
            continue
        sid = str((p.get("shipping") or {}).get("id") or "")
        if not sid:
            fora["sem envio (a combinar)"] = fora.get("sem envio (a combinar)", 0) + 1
            continue
        por_envio.setdefault(sid, []).append(p)
    saida = []
    for sid, grupo in por_envio.items():
        e = (envios or {}).get(sid)
        if not isinstance(e, dict):
            fora["envio não lido"] = fora.get("envio não lido", 0) + 1
            continue
        status, log = str(e.get("status") or ""), logistica_ml(e)
        if status not in ML_A_ENVIAR:
            fora[f"envio {status or '?'}"] = fora.get(f"envio {status or '?'}", 0) + 1
            continue
        if log == ML_FULL:
            fora["Full"] = fora.get("Full", 0) + 1
            continue
        itens = []
        for p in grupo:
            for it in p.get("order_items") or []:
                i = it.get("item") or {}
                var = " · ".join(f'{_txt(a.get("value_name"))}' for a in
                                 i.get("variation_attributes") or [] if a.get("value_name"))
                itens.append(_item(i.get("seller_sku") or i.get("seller_custom_field"),
                                   i.get("title"), var, i.get("id"), i.get("variation_id"),
                                   it.get("quantity")))
        saida.append({"plataforma": "ML", "conta": conta, "pedido": sid,
                      "modalidade": FLEX if log == ML_FLEX else DEMAIS, "canal": log,
                      "substatus": str(e.get("substatus") or ""),
                      "prazo_hoje": prazo_ml(e, fz) == hoje, "itens": itens})
    return saida, fora


def ler_ml(conta, tok, uid, agora, req, ja_final=None):
    """{pedidos, envios, erro, aviso}. Roda em thread: não toca session_state.
    `ja_final`: {shipment_id: status} que não se relê (já saiu)."""
    ini = agora - timedelta(days=DIAS_ML)
    pedidos, erro = [], ""
    for pagina in range(60):
        corpo, erro = req("GET", conta, tok, "/orders/search", {
            "seller": uid, "order.status": "paid",
            "order.date_created.from": ini.isoformat(timespec="milliseconds"),
            "order.date_created.to": agora.isoformat(timespec="milliseconds"),
            "limit": JANELA_ML, "offset": pagina * JANELA_ML, "sort": "date_desc"})
        if erro:
            break
        lote = (corpo or {}).get("results") or []
        pedidos.extend(lote)
        total = int(((corpo or {}).get("paging") or {}).get("total") or 0)
        if not lote or len(pedidos) >= total:
            break
    ja_final = ja_final or {}
    sids = []
    for p in pedidos:
        if str(p.get("status") or "") != "paid" or "delivered" in (p.get("tags") or []):
            continue
        sid = str((p.get("shipping") or {}).get("id") or "")
        if sid and sid not in sids and sid not in ja_final:
            sids.append(sid)
    aviso = ""
    if len(sids) > MAX_ENVIOS_ML:
        aviso = (f"{conta.upper()}: {len(sids)} envios para conferir e o teto é {MAX_ENVIOS_ML} "
                 f"— os números desta conta estão INCOMPLETOS")
        sids = sids[:MAX_ENVIOS_ML]
    envios = {sid: {"status": st} for sid, st in ja_final.items()}
    for sid in sids:
        e, e1 = req("GET", conta, tok, f"/shipments/{sid}", None)
        if not e1 and isinstance(e, dict):
            envios[sid] = e
    return {"pedidos": pedidos, "envios": envios, "erro": erro, "aviso": aviso}


# ── Shopee ───────────────────────────────────────────────────────────────────
def canal_shopee(o):
    return _txt(o.get("shipping_carrier") or o.get("checkout_shipping_carrier")
                or ((o.get("package_list") or [{}])[0] or {}).get("shipping_carrier"))


def modalidade_shopee(canal, flex=None, demais=None):
    flex = CANAIS_FLEX_SHOPEE if flex is None else flex
    demais = CANAIS_DEMAIS_SHOPEE if demais is None else demais
    if canal in flex:
        return FLEX
    if canal in demais:
        return DEMAIS
    return NAO_RECONHECIDO + (canal or "(sem canal)")


def shopee_a_enviar(loja, detalhes, hoje, fz, flex=None, demais=None):
    """(envios a enviar, contagem do que ficou de fora). Pura."""
    vistos, saida, fora = set(), [], {}
    for o in detalhes or []:
        sn = str(o.get("order_sn") or "")
        if not sn or sn in vistos:
            continue
        vistos.add(sn)
        status = str(o.get("order_status") or "")
        if status not in SHOPEE_A_ENVIAR:
            fora[status or "?"] = fora.get(status or "?", 0) + 1
            continue
        if str(o.get("fulfillment_flag") or "") == SHOPEE_FULL:
            fora["Full"] = fora.get("Full", 0) + 1
            continue
        canal = canal_shopee(o)
        try:
            prazo = datetime.fromtimestamp(int(o.get("ship_by_date")), fz).date()
        except (TypeError, ValueError, OSError):
            prazo = None
        itens = [_item(it.get("model_sku") or it.get("item_sku"), it.get("item_name"),
                       it.get("model_name"), it.get("item_id"), it.get("model_id") or "",
                       it.get("model_quantity_purchased"))
                 for it in o.get("item_list") or []]
        saida.append({"plataforma": "Shopee", "conta": loja, "pedido": sn,
                      "modalidade": modalidade_shopee(canal, flex, demais), "canal": canal,
                      "substatus": status, "prazo_hoje": prazo == hoje, "itens": itens})
    return saida, fora


def ler_shopee(credencial, agora, chamar):
    """{detalhes, erro}. Os dois status «a enviar», janela de 15 dias. Thread-safe."""
    ini = agora - timedelta(days=DIAS_SHOPEE) + timedelta(minutes=1)
    sns, erro = [], ""
    for status in SHOPEE_A_ENVIAR:
        cursor = ""
        for _ in range(40):
            corpo, erro = chamar(credencial, "/api/v2/order/get_order_list",
                                 {"time_range_field": "create_time",
                                  "time_from": int(ini.timestamp()), "time_to": int(agora.timestamp()),
                                  "page_size": 100, "cursor": cursor, "order_status": status})
            if erro:
                break
            r = (corpo or {}).get("response") or {}
            sns.extend(o.get("order_sn") for o in r.get("order_list") or [] if o.get("order_sn"))
            cursor = str(r.get("next_cursor") or "")
            if not r.get("more"):
                break
        if erro:
            break
    sns = list(dict.fromkeys(sns))
    detalhes = []
    for i in range(0, len(sns), DETALHE_SHOPEE):
        if erro:
            break
        corpo, erro = chamar(credencial, "/api/v2/order/get_order_detail",
                             {"order_sn_list": ",".join(sns[i:i + DETALHE_SHOPEE]),
                              "response_optional_fields": "item_list,shipping_carrier,"
                                                          "checkout_shipping_carrier,"
                                                          "fulfillment_flag,package_list"})
        if not erro:
            detalhes.extend(((corpo or {}).get("response") or {}).get("order_list") or [])
    return {"detalhes": detalhes, "erro": erro}


# ── Bling (Shein e TikTok) ───────────────────────────────────────────────────
def _id_int(v):
    v = v.get("id") if isinstance(v, dict) else v
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def situacoes_bling(conta, lista, canais, sits):
    """[(plataforma, id_situação, nome, nº de pedidos)] dos pedidos de
    Shein/TikTok da lista do Bling — a «Conferência das fontes». Pura."""
    import vendas_plataformas as _vp
    cont = {}
    for p in lista or []:
        plat = _vp.plataforma_do_canal(conta, (canais or {}).get(_id_int(p.get("loja")), ""))
        if not plat:
            continue
        sid = _id_int(p.get("situacao"))
        k = (plat.rstrip("0123456789"), sid, str((sits or {}).get(sid, "") or f"id {sid}"))
        cont[k] = cont.get(k, 0) + 1
    return sorted((p, s, n, q) for (p, s, n), q in cont.items())


def bling_a_enviar(conta, detalhes, canais, sits, a_enviar=None):
    """Envios de Shein/TikTok nas situações confirmadas como «a enviar». Pura.
    Shein e TikTok não têm Flex: tudo é «demais»."""
    import vendas_plataformas as _vp
    a_enviar = SITUACOES_A_ENVIAR_BLING if a_enviar is None else a_enviar
    saida, vistos = [], set()
    for resp in detalhes or []:
        p = resp.get("data") if isinstance((resp or {}).get("data"), dict) else resp
        if not isinstance(p, dict) or p.get("id") in vistos:
            continue
        vistos.add(p.get("id"))
        plat = _vp.plataforma_do_canal(conta, (canais or {}).get(_id_int(p.get("loja")), ""))
        nome_sit = str((sits or {}).get(_id_int(p.get("situacao")), "") or "").upper()
        if not plat or nome_sit not in a_enviar:
            continue
        itens = [_item(it.get("codigo"), it.get("descricao"), "", "", "", it.get("quantidade"))
                 for it in p.get("itens") or []]
        saida.append({"plataforma": plat.rstrip("0123456789"), "conta": conta,
                      "pedido": str(p.get("numeroLoja") or p.get("id") or ""),
                      "modalidade": DEMAIS, "canal": nome_sit.title(), "substatus": nome_sit,
                      "prazo_hoje": False, "itens": itens})
    return saida


def ler_bling(conta, agora, get, canais, sits, a_enviar=None):
    """{lista, detalhes, erro}. Detalhe (itens) só dos pedidos nas situações
    confirmadas: com a lista vazia, nenhuma chamada de detalhe."""
    import vendas_plataformas as _vp
    a_enviar = SITUACOES_A_ENVIAR_BLING if a_enviar is None else a_enviar
    lista, erro = [], ""
    for pagina in range(1, 31):
        resp, erro = get(conta, "/pedidos/vendas", {
            "dataInicial": (agora - timedelta(days=DIAS_BLING)).date().isoformat(),
            "dataFinal": agora.date().isoformat(), "pagina": pagina, "limite": 100})
        if erro:
            break
        lote = (resp or {}).get("data") or []
        lista.extend(lote)
        if len(lote) < 100:
            break
    detalhes = []
    for p in lista:
        if not _vp.plataforma_do_canal(conta, (canais or {}).get(_id_int(p.get("loja")), "")):
            continue
        if str((sits or {}).get(_id_int(p.get("situacao")), "") or "").upper() not in a_enviar:
            continue
        d, e = get(conta, f"/pedidos/vendas/{p.get('id')}", None)
        if not e:
            detalhes.append(d)
    return {"lista": lista, "detalhes": detalhes, "erro": erro}


# ── O cadastro: SKU → produto, foto e físico ─────────────────────────────────
def cadastro_por_sku(produtos, movs, indice=()):
    """{SKU: {"nome", "foto", "fisico"}} do cadastro do estoque. Pura.

    O SKU do pedido é o SKU da plataforma; ele casa com o `sku` do cadastro, e,
    pelo índice de anúncios, também o SKU da plataforma de um anúncio cujo
    «Código do produto no Studio» aponta para um produto (o mesmo caminho de
    `pausar_anuncios.fisico_do_anuncio`)."""
    import estoque as _es
    vivos = _es.ativos(produtos or [])
    saldo = _es.saldos(movs or [])
    por = {}
    for p in vivos:
        k = _es.normalizar_sku(p.get("sku"))
        if not k:
            continue
        d = por.setdefault(k, {"nome": _es.nome_completo(p), "foto": _es.foto_principal(p) or "",
                               "fisico": 0})
        d["fisico"] += int(saldo.get((str(p.get("id")), _es.FISICO), 0))
    for l in indice or ():
        k = _es.normalizar_sku(l[6] if len(l) > 6 else "")
        cod = _es.limpar_codigo(l[10] if len(l) > 10 else "")
        if not k or k in por or not cod:
            continue
        ps = [p for p in vivos if cod in _es.codigos_do_produto(p)]
        if ps:
            por[k] = {"nome": _es.nome_completo(ps[0]), "foto": _es.foto_principal(ps[0]) or "",
                      "fisico": sum(int(saldo.get((str(p.get("id")), _es.FISICO), 0)) for p in ps)}
    return por


# ── Contas: resumo e tabela por produto ──────────────────────────────────────
def coluna(plataforma, modalidade):
    """O nome da coluna da tabela: ML/Shopee separam Flex e demais."""
    if plataforma in ("ML", "Shopee"):
        if modalidade.startswith(NAO_RECONHECIDO):
            return f"{plataforma} ❓canal"
        return f"{plataforma} {'⚡Flex' if modalidade == FLEX else 'demais'}"
    return plataforma


COLUNAS_TABELA = ("ML ⚡Flex", "ML demais", "Shopee ⚡Flex", "Shopee demais", "Shopee ❓canal",
                  "Shein", "TikTok")


def filtrar(envios, plataformas=None, modalidade=None):
    """plataformas: None (todas) ou a lista escolhida — LISTA VAZIA É NENHUMA
    (Testador, 25/12: tirar todas do filtro mostrava todas). modalidade: None
    (todas), FLEX ou DEMAIS (o «?canal» só aparece em Todas)."""
    return [e for e in envios or []
            if (plataformas is None or e["plataforma"] in plataformas)
            and (modalidade is None or e["modalidade"] == modalidade)]


def resumo(envios):
    """{plataforma: {pedidos, unidades, flex:(p,u), demais:(p,u), canais:{nome:(p,u)},
    prazo_hoje}}. Pura."""
    out = {p: {"pedidos": 0, "unidades": 0, FLEX: [0, 0], DEMAIS: [0, 0], "canais": {},
               "prazo_hoje": 0} for p in PLATAFORMAS}
    for e in envios or []:
        r = out.setdefault(e["plataforma"], {"pedidos": 0, "unidades": 0, FLEX: [0, 0],
                                             DEMAIS: [0, 0], "canais": {}, "prazo_hoje": 0})
        u = sum(i["qtd"] for i in e["itens"])
        r["pedidos"] += 1
        r["unidades"] += u
        r["prazo_hoje"] += 1 if e.get("prazo_hoje") else 0
        if e["modalidade"] in (FLEX, DEMAIS):
            r[e["modalidade"]][0] += 1
            r[e["modalidade"]][1] += u
        else:
            c = r["canais"].setdefault(e["modalidade"][len(NAO_RECONHECIDO):], [0, 0])
            c[0] += 1
            c[1] += u
    return out


def tabela(envios, cadastro, junto=False):
    """[linha por produto]: foto, produto, SKU, variação, colunas, Total,
    Físico, sem_cadastro, falta. Com cadastro primeiro (por nome), SKU sem
    cadastro no FIM. `junto`: só Total (sem as colunas por plataforma). Pura."""
    por = {}
    for e in envios or []:
        col = coluna(e["plataforma"], e["modalidade"])
        for i in e["itens"]:
            cad = (cadastro or {}).get(i["sku"])
            k = i["sku"] if cad else (i["sku"], i["titulo"], i["variacao"])
            l = por.setdefault(k, {
                "foto": (cad or {}).get("foto", ""),
                "produto": (cad or {}).get("nome") or i["titulo"],
                "sku": i["sku"], "variacao": "" if cad else i["variacao"],
                "fisico": (cad or {}).get("fisico"), "sem_cadastro": not cad,
                **{c: 0 for c in COLUNAS_TABELA}, "Total": 0})
            l[col] = l.get(col, 0) + i["qtd"]
            l["Total"] += i["qtd"]
    linhas = sorted(por.values(), key=lambda l: (l["sem_cadastro"], l["produto"].casefold(), l["sku"]))
    for l in linhas:
        l["falta"] = l["fisico"] is not None and l["fisico"] < l["Total"]
        if junto:
            for c in COLUNAS_TABELA:
                l.pop(c, None)
    return linhas


# ── A ordem de separação (A4, uma folha por plataforma, Flex primeiro) ──────
def _e(t):
    return _html.escape(str(t if t is not None else ""))


def blocos_da_ordem(envios, cadastro, junto=False):
    """[(título da folha, [(seção, [linha])])]: por plataforma (ou tudo junto),
    Flex primeiro, depois os demais, e por fim cada canal não reconhecido —
    que precisa sair também, e não pode sumir da folha. Pura."""
    grupos = [("TODAS AS PLATAFORMAS", list(envios or []))] if junto else \
        [(p.upper(), [e for e in envios or [] if e["plataforma"] == p]) for p in PLATAFORMAS]
    folhas = []
    for titulo, evs in grupos:
        if not evs:
            continue
        secoes = []
        for mod in (FLEX, DEMAIS):
            sub = [e for e in evs if e["modalidade"] == mod]
            if sub:
                secoes.append((ROTULO_MOD[mod], sub))
        for mod in sorted({e["modalidade"] for e in evs} - {FLEX, DEMAIS}):
            secoes.append((f"⚠️ Canal não reconhecido: {mod[len(NAO_RECONHECIDO):]}",
                           [e for e in evs if e["modalidade"] == mod]))
        folhas.append((titulo, [(s, tabela(sub, cadastro, junto=True), sub) for s, sub in secoes]))
    return folhas


def _ped_txt(n):
    return f"{n} pedido{'' if n == 1 else 's'}"


def ordem_html(envios, cadastro, usuario, agora, junto=False):
    """O HTML de impressão: A4, uma folha por plataforma. Sem link nenhum —
    o botão de imprimir chama `window.print()` dentro da própria folha. Pura."""
    css = ("@page{size:A4;margin:12mm}body{font-family:Arial,sans-serif;color:#000;margin:0}"
           ".folha{page-break-after:always;padding:4px}.folha:last-child{page-break-after:auto}"
           "h1{font-size:18px;margin:0 0 2px}.sub{font-size:11px;margin:0 0 10px;color:#333}"
           "h2{font-size:14px;margin:14px 0 4px;border-bottom:2px solid #000}"
           "table{width:100%;border-collapse:collapse;font-size:12px}"
           "th,td{border:1px solid #888;padding:4px 6px;text-align:left}"
           "td.q,th.q{text-align:right;width:48px;font-weight:bold}td.c{width:18px}"
           ".rod{margin-top:22px;font-size:12px}"
           ".bt{margin:8px 0;padding:6px 14px;font-size:14px;cursor:pointer}"
           "@media print{.bt{display:none}}")
    partes = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Ordem de separação"
              f"</title><style>{css}</style></head><body>"
              "<button class='bt' type='button' onclick='window.print()'>🖨 Imprimir</button>"]
    quando = agora.strftime("%d/%m %H:%M")
    for titulo, secoes in blocos_da_ordem(envios, cadastro, junto):
        evs = [e for _s, _l, sub in secoes for e in sub]
        un = sum(i["qtd"] for e in evs for i in e["itens"])
        partes.append(f"<div class='folha'><h1>ORDEM DE SEPARAÇÃO — {_e(titulo)}</h1>"
                      f"<p class='sub'>Gerada em {_e(quando)} · por {_e(usuario or '—')} · "
                      f"{_ped_txt(len(evs))} · {un} unidades</p>")
        for sec, linhas, sub in secoes:
            u_sec = sum(l["Total"] for l in linhas)
            partes.append(f"<h2>{_e(sec)} — {_ped_txt(len(sub))} · {u_sec} un.</h2><table><tr>"
                          "<th class='c'>☐</th><th>Produto</th><th>SKU</th><th>Variação</th>"
                          "<th class='q'>Qtd</th></tr>")
            for l in linhas:
                partes.append(f"<tr><td class='c'>☐</td><td>{_e(l['produto'])}</td>"
                              f"<td>{_e(l['sku'] or '—')}</td><td>{_e(l['variacao'])}</td>"
                              f"<td class='q'>{l['Total']}</td></tr>")
            partes.append("</table>")
        partes.append("<p class='rod'>Separado por ______________________ · "
                      "Conferido por ______________________ · Hora ________</p></div>")
    partes.append("</body></html>")
    return "".join(partes)


def xlsx(linhas, junto=False):
    """Bytes do .xlsx da tabela por produto (modo de escrita rápida). Pura."""
    import openpyxl
    from openpyxl.cell import WriteOnlyCell
    cols = ["Produto", "SKU", "Variação"] + ([] if junto else list(COLUNAS_TABELA)) + ["Total", "Físico"]
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet("Envios do dia")
    ws.append(cols)
    for l in linhas:
        vals = [l["produto"], l["sku"], l["variacao"]] + \
               ([] if junto else [l.get(c, 0) for c in COLUNAS_TABELA]) + \
               [l["Total"], l["fisico"] if l["fisico"] is not None else "sem cadastro"]
        cels = []
        for v in vals:
            c = WriteOnlyCell(ws, value=v)
            if isinstance(v, str):
                c.data_type = "s"          # «=Caneca» e SKU numérico continuam texto
            cels.append(c)
        ws.append(cels)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


# ── A leitura (thread) ───────────────────────────────────────────────────────
def leitura():
    with _TRAVA:
        return dict(_LEITURA)


def vencida(lei, agora):
    """A leitura precisa ser refeita? Nunca TENTADA, ou tentada há mais de
    VALIDADE_MIN. Conta do INÍCIO, e não do fim: uma leitura que falha não pode
    virar uma nova a cada passada da tela."""
    ini = lei.get("inicio")
    return not lei.get("rodando") and (ini is None or agora - ini > timedelta(minutes=VALIDADE_MIN))


def _contador(fn, caixa, chave):
    def f(*a, **k):
        with _TRAVA:
            caixa[chave] = caixa.get(chave, 0) + 1
        return fn(*a, **k)
    return f


def ler_tudo(agora, M=None, S=None, B=None, cadastro=None):
    """{envios, fora, bling_sits, fontes, avisos, chamadas, cadastro}. Síncrono —
    `disparar` o põe numa thread. Os módulos de rede vêm de fora no teste."""
    if M is None:
        import ml_api as M
    if S is None:
        import shopee_api as S
    if B is None:
        import bling_api as B
    fz, hoje = agora.tzinfo, agora.date()
    chamadas, envios, fora, fontes, avisos, sits_b = {}, [], {}, {}, [], []
    req = _contador(M.requisitar, chamadas, "ML")
    chamar = _contador(S.chamar, chamadas, "Shopee")
    get = _contador(B.get, chamadas, "Bling")
    est_ml = M.estados() if M.configurado() else {}
    for c in M.CONTAS:
        nome = c.upper()
        try:
            tok, erro = M.token(c) if M.configurado() else ("", "ML sem credenciais")
            uid = str((est_ml.get(c) or {}).get("user_id") or "")
            if erro or not uid:
                fontes[nome] = erro or "conta sem user_id"
                continue
            with _TRAVA:
                ja = {sid: st for (cc, sid), st in _ENVIO_FINAL.items() if cc == c}
            r = ler_ml(c, tok, uid, agora, req, ja)
            evs, fo = ml_a_enviar(c, r["pedidos"], r["envios"], hoje, fz)
            with _TRAVA:
                for sid, e in r["envios"].items():
                    if str((e or {}).get("status") or "") in ML_FINAIS:
                        _ENVIO_FINAL[(c, sid)] = str(e["status"])
            envios += evs
            fora[nome] = fo
            fontes[nome] = r["erro"]
            if r["aviso"]:
                avisos.append(r["aviso"])
        except Exception as e:
            fontes[nome] = f"{type(e).__name__}: {str(e)[:160]}"
    for l in S.LOJAS:
        nome = "Shopee " + l[-1]
        try:
            cred, erro = S.credencial_da_loja(l) if S.configurado(l) else (None, S.FALTA_CREDENCIAL)
            if erro:
                fontes[nome] = erro
                continue
            r = ler_shopee(cred, agora, chamar)
            evs, fo = shopee_a_enviar(l, r["detalhes"], hoje, fz)
            envios += evs
            fora[nome] = fo
            fontes[nome] = r["erro"]
        except Exception as e:
            fontes[nome] = f"{type(e).__name__}: {str(e)[:160]}"
    for conta in B.CONTAS:
        nome = f"Bling {conta.upper()}"
        try:
            if not B.configurada(conta):
                fontes[nome] = "Bling não autorizado"
                continue
            canais, e1 = B.canais_de_venda(conta)
            sits, e2 = B.situacoes_de_pedidos(conta)
            r = ler_bling(conta, agora, get, canais, sits)
            sits_b += situacoes_bling(conta, r["lista"], canais, sits)
            envios += bling_a_enviar(conta, r["detalhes"], canais, sits)
            fontes[nome] = r["erro"] or e1 or e2
        except Exception as e:
            fontes[nome] = f"{type(e).__name__}: {str(e)[:160]}"
    if cadastro is None:
        try:
            import estoque as _es
            import indice_anuncios as _ix
            prods, movs, _c = _es._carregar_sem_cache()
            cadastro = cadastro_por_sku(prods, movs, _ix.linhas())
        except Exception as e:
            cadastro = {}
            avisos.append(f"não li o cadastro do estoque ({type(e).__name__}) — "
                          "produto e físico ficam em branco")
    return {"envios": envios, "fora": fora, "bling_sits": sits_b, "fontes": fontes,
            "avisos": avisos, "chamadas": dict(chamadas), "cadastro": cadastro}


def disparar(agora, ler=None):
    """Começa a leitura em segundo plano. False se já há uma rodando."""
    with _TRAVA:
        if _LEITURA.get("rodando"):
            return False
        _LEITURA.update({"rodando": True, "inicio": agora})

    def _rodar():
        try:
            res, erro = (ler or ler_tudo)(agora), ""
        except Exception as e:
            res, erro = None, f"{type(e).__name__}: {str(e)[:160]}"
        with _TRAVA:
            if res is not None:
                _LEITURA["resultado"] = res
            _LEITURA.update({"rodando": False, "erro": erro, "fim": agora if res is not None
                             else _LEITURA.get("fim")})
    threading.Thread(target=_rodar, daemon=True).start()
    return True


# ── Conferência ──────────────────────────────────────────────────────────────
# O formato de cada resposta segue a documentação de cada API (daqui não se
# alcança token nenhum de produção — Triagem, 25/12): o teste percorre a
# CADEIA INTEIRA (ler_* → *_a_enviar → tabela → ordem), com os nomes reais.
if __name__ == "__main__":
    import sys
    import time as _tm
    from datetime import timezone
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    fz = timezone(timedelta(hours=-3))
    AG = datetime(2026, 12, 25, 9, 30, tzinfo=fz)
    HOJE = AG.date()
    NOME = "Porta 2 Relógio + Jóias"

    # ── ML: a busca devolve pedidos; o envio diz status, logística e prazo ──
    def _ped(pid, sid, sku, qtd, titulo=NOME, status="paid", tags=("paid", "not_delivered"),
             pack=None, var=None):
        return {"id": pid, "status": status, "tags": list(tags), "pack_id": pack,
                "shipping": {"id": sid} if sid else {},
                "order_items": [{"quantity": qtd, "unit_price": 50.0,
                                 "item": {"id": "MLB1", "title": titulo, "seller_sku": sku,
                                          "variation_id": var,
                                          "variation_attributes": [{"value_name": "Preto"}] if var else []}}]}
    PEDS = [_ped(1, 900, "ms-3500", 2, pack=77), _ped(2, 900, "MS-3501", 1, pack=77),   # carrinho
            _ped(1, 900, "ms-3500", 2, pack=77),                                        # repetido na página
            _ped(3, 901, "MS-3500", 1), _ped(4, 902, "MS-3500", 5),
            _ped(5, 903, "MS-3500", 1), _ped(6, 904, "MS-3500", 1, status="cancelled"),
            _ped(7, 905, "MS-3500", 1, tags=("paid", "delivered")), _ped(8, None, "MS-3500", 1),
            _ped(9, 906, "MS-3500", 3)]
    ENV = {"900": {"status": "ready_to_ship", "substatus": "ready_to_print", "logistic_type": "self_service",
                   "shipping_option": {"estimated_handling_limit": {"date": "2026-12-25T23:59:00.000-03:00"}}},
           "901": {"status": "ready_to_ship", "substatus": "printed", "logistic_type": "cross_docking"},
           "902": {"status": "ready_to_ship", "logistic_type": "fulfillment"},
           "903": {"status": "handling", "logistic_type": "xd_drop_off"},
           "906": {"status": "shipped", "logistic_type": "cross_docking"}}
    evs_ml, fora_ml = ml_a_enviar("ml1", PEDS, ENV, HOJE, fz)
    ok("ML: o carrinho é UM envio com os itens dos dois pedidos; o pedido repetido entra uma vez",
       [(e["pedido"], sum(i["qtd"] for i in e["itens"])) for e in evs_ml] == [("900", 3), ("901", 1)])
    ok("ML: Flex = self_service; demais = o resto; prazo de hoje marcado",
       [(e["modalidade"], e["prazo_hoje"]) for e in evs_ml] == [(FLEX, True), (DEMAIS, False)])
    ok("ML: Full, handling, cancelado, entregue, sem envio e já despachado ficam FORA, contados",
       fora_ml == {"Full": 1, "envio handling": 1, "entregue": 1, "sem envio (a combinar)": 1,
                   "envio shipped": 1})
    ok("ML: SKU normalizado (minúsculo vira maiúsculo)", evs_ml[0]["itens"][0]["sku"] == "MS-3500")

    _cham = []

    def _req(metodo, conta, tok, caminho, params):
        _cham.append(caminho)
        if caminho == "/orders/search":
            off = params["offset"]
            return {"results": PEDS[off:off + JANELA_ML], "paging": {"total": len(PEDS)}}, ""
        sid = caminho.rsplit("/", 1)[-1]
        return ENV.get(sid, {"status": "ready_to_ship", "logistic_type": "cross_docking"}), ""
    r = ler_ml("ml1", "tok", "123", AG, _req, ja_final={"906": "shipped"})
    ok("ML: busca só pedidos PAGOS da janela, e o envio que já saiu não se relê",
       _cham.count("/orders/search") == 1 and "/shipments/906" not in _cham
       and len([c for c in _cham if c.startswith("/shipments/")]) == 4 and r["envios"]["906"]["status"] == "shipped")
    _cham.clear()
    _o = MAX_ENVIOS_ML
    MAX_ENVIOS_ML = 2
    r = ler_ml("ml1", "tok", "123", AG, _req)
    ok("ML: o teto de envios por conta AVISA que os números ficaram incompletos",
       "INCOMPLETOS" in r["aviso"] and len([c for c in _cham if c.startswith("/shipments/")]) == 2)
    MAX_ENVIOS_ML = _o

    # ── Shopee ──
    def _o_shp(sn, status, canal, sku, qtd, ship=None, full=None):
        return {"order_sn": sn, "order_status": status, "shipping_carrier": canal,
                "fulfillment_flag": full or "fulfilled_by_local_seller",
                "ship_by_date": int((ship or AG + timedelta(days=2)).timestamp()),
                "item_list": [{"item_id": 5, "model_id": 6, "item_name": NOME, "model_name": "Preto",
                               "model_sku": sku, "item_sku": "", "model_quantity_purchased": qtd}]}
    DET = [_o_shp("A", "READY_TO_SHIP", "Entrega Rápida", "MS-3500", 2, ship=AG),
           _o_shp("B", "PROCESSED", "Shopee Xpress", "MS-3500", 1),
           _o_shp("B", "PROCESSED", "Shopee Xpress", "MS-3500", 1),
           _o_shp("C", "SHIPPED", "Shopee Xpress", "MS-3500", 1),
           _o_shp("D", "READY_TO_SHIP", "Shopee Xpress", "MS-3500", 4, full="fulfilled_by_shopee")]
    evs_s, fora_s = shopee_a_enviar("shp1", DET, HOJE, fz)
    ok("Shopee: canal ainda não confirmado NÃO cai calado em «demais» — vira «?<nome real>»",
       [(e["pedido"], e["modalidade"]) for e in evs_s] == [("A", "?Entrega Rápida"), ("B", "?Shopee Xpress")])
    ok("Shopee: Full da Shopee e o já despachado ficam fora, contados", fora_s == {"SHIPPED": 1, "Full": 1})
    evs_s2, _f2 = shopee_a_enviar("shp1", DET, HOJE, fz, flex=("Entrega Rápida",), demais=("Shopee Xpress",))
    ok("Shopee: com o canal confirmado, Flex e demais; prazo de envio hoje marcado",
       [(e["modalidade"], e["prazo_hoje"]) for e in evs_s2] == [(FLEX, True), (DEMAIS, False)])
    _ps = []

    def _chamar(cred, caminho, params=None):
        _ps.append((caminho, dict(params or {})))
        if caminho.endswith("get_order_list"):
            return {"response": {"order_list": [{"order_sn": "A"}, {"order_sn": "B"}], "more": False}}, ""
        return {"response": {"order_list": DET[:2]}}, ""
    r = ler_shopee({"x": 1}, AG, _chamar)
    lst = [p for c, p in _ps if c.endswith("get_order_list")]
    ok("Shopee: lista os DOIS status «a enviar», na janela de 15 dias, e pede canal e Full no detalhe",
       [p["order_status"] for p in lst] == list(SHOPEE_A_ENVIAR)
       and all(p["time_to"] - p["time_from"] < 15 * 86400 for p in lst)
       and "shipping_carrier" in _ps[-1][1]["response_optional_fields"]
       and "fulfillment_flag" in _ps[-1][1]["response_optional_fields"]
       and _ps[-1][1]["order_sn_list"] == "A,B")

    # ── Bling ──
    CANAIS = {10: "Shein LG", 11: "TikTok Shop", 12: "Mercado Livre"}
    SITS = {6: "Em aberto", 15: "Em andamento", 9: "Atendido"}
    LISTA = [{"id": 1, "loja": {"id": 10}, "situacao": {"id": 6}},
             {"id": 2, "loja": {"id": 10}, "situacao": {"id": 6}},
             {"id": 3, "loja": {"id": 11}, "situacao": {"id": 15}},
             {"id": 4, "loja": {"id": 12}, "situacao": {"id": 6}},
             {"id": 5, "loja": {"id": 11}, "situacao": {"id": 9}}]
    ok("Bling: a conferência conta Shein/TikTok por situação real (o ML do Bling não entra)",
       situacoes_bling("lg", LISTA, CANAIS, SITS)
       == [("Shein", 6, "Em aberto", 2), ("TikTok", 9, "Atendido", 1), ("TikTok", 15, "Em andamento", 1)])
    _gs = []

    def _get(conta, caminho, params=None):
        _gs.append(caminho)
        if caminho == "/pedidos/vendas":
            return {"data": LISTA}, ""
        pid = int(caminho.rsplit("/", 1)[-1])
        p = next(x for x in LISTA if x["id"] == pid)
        return {"data": {**p, "numeroLoja": f"SH{pid}", "itens": [{"codigo": "MS-3500", "descricao": NOME,
                                                                  "quantidade": 2}]}}, ""
    r = ler_bling("lg", AG, _get, CANAIS, SITS)
    ok("Bling: sem situação confirmada, NENHUMA chamada de detalhe e nenhum pedido «a enviar»",
       _gs == ["/pedidos/vendas"] and bling_a_enviar("lg", r["detalhes"], CANAIS, SITS) == [])
    _gs.clear()
    r = ler_bling("lg", AG, _get, CANAIS, SITS, a_enviar=("EM ABERTO",))
    evs_b = bling_a_enviar("lg", r["detalhes"], CANAIS, SITS, a_enviar=("EM ABERTO",))
    ok("Bling: com a situação confirmada, só os pedidos dela (Shein), tudo em «demais»",
       _gs.count("/pedidos/vendas/1") == 1 and len(_gs) == 3
       and [(e["plataforma"], e["pedido"], e["modalidade"]) for e in evs_b]
       == [("Shein", "SH1", DEMAIS), ("Shein", "SH2", DEMAIS)])

    # ── O cadastro: SKU → produto/foto/físico, e pelo índice ──
    import estoque as _es
    PRODS = [{"id": "p1", "ean": "789", "nome": NOME, "variacao": "Preto", "sku": "ms-3500",
              "foto_id": "F1", "ativo": "1"},
             {"id": "p2", "ean": "790", "nome": "Caneca", "variacao": "", "sku": "", "ativo": "1"}]
    MOVS = [{"produto_id": "p1", "local": "fisico", "qtd": "4"},
            {"produto_id": "p1", "local": "full_ml1", "qtd": "50"},
            {"produto_id": "p2", "local": "fisico", "qtd": "9"}]
    IX = [["ML", "ML1", "MLB9", "", "Caneca", "", "CAN-01", "active", "1", "10", "790"]]
    CAD = cadastro_por_sku(PRODS, MOVS, IX)
    ok("cadastro: o SKU do cadastro (normalizado) e o do índice acham o produto; o Full não é físico",
       CAD["MS-3500"]["fisico"] == 4 and CAD["MS-3500"]["nome"] == _es.nome_completo(PRODS[0])
       and CAD["CAN-01"]["fisico"] == 9 and "Porta 2 Relógio + Jóias" in CAD["MS-3500"]["nome"])

    # ── Tabela, resumo e ordem ──
    EVS = evs_ml + evs_s + evs_b
    T = tabela(EVS, CAD)
    ok("tabela: por produto, cada coluna a sua modalidade; o total soma tudo",
       T[0]["sku"] == "MS-3500" and T[0]["ML ⚡Flex"] == 2 and T[0]["ML demais"] == 1
       and T[0]["Shopee ❓canal"] == 3 and T[0]["Shein"] == 4 and T[0]["Total"] == 10)
    ok("tabela: físico 4 < 10 a enviar → falta; SKU sem cadastro vai para o FIM",
       T[0]["falta"] is True and T[-1]["sem_cadastro"] and T[-1]["sku"] == "MS-3501"
       and T[-1]["fisico"] is None and T[-1]["falta"] is False)
    ok("tabela «tudo junto»: só o Total", "ML ⚡Flex" not in tabela(EVS, CAD, junto=True)[0])
    RS = resumo(EVS)
    ok("resumo: ML 2 pedidos/4 un. (Flex 1/3, demais 1/1); Shopee com o canal não reconhecido à vista",
       (RS["ML"]["pedidos"], RS["ML"]["unidades"], RS["ML"][FLEX], RS["ML"][DEMAIS]) == (2, 4, [1, 3], [1, 1])
       and RS["Shopee"]["canais"] == {"Entrega Rápida": [1, 2], "Shopee Xpress": [1, 1]}
       and RS["Shopee"]["prazo_hoje"] == 1 and RS["TikTok"]["pedidos"] == 0)
    ok("filtrar: só Flex não traz o canal não reconhecido; plataforma filtra",
       {e["plataforma"] for e in filtrar(EVS, None, FLEX)} == {"ML"}
       and {e["plataforma"] for e in filtrar(EVS, ["Shopee"])} == {"Shopee"})
    ok("filtrar: nenhuma plataforma escolhida é NENHUMA, não todas", filtrar(EVS, []) == []
       and len(filtrar(EVS, None)) == len(EVS))
    H = ordem_html(EVS, CAD, "Léo", AG)
    ok("ordem: uma folha por plataforma, com cabeçalho, pedidos e unidades",
       H.count("class='folha'") == 3 and "ORDEM DE SEPARAÇÃO — ML" in H
       and "Gerada em 25/12 09:30 · por Léo · 2 pedidos · 4 unidades" in H)
    _ml = H[H.index("ORDEM DE SEPARAÇÃO — ML"):H.index("ORDEM DE SEPARAÇÃO — SHOPEE")]
    ok("ordem: singular quando é um pedido", "⚡ Flex — 1 pedido · 3 un." in H and "1 pedidos" not in H)
    ok("ordem: FLEX PRIMEIRO, depois os demais",
       _ml.index("⚡ Flex") < _ml.index("📦 Demais envios"))
    ok("ordem: o canal não reconhecido também sai na folha (não some)",
       "Canal não reconhecido: Entrega Rápida" in H and "Canal não reconhecido: Shopee Xpress" in H)
    ok("ordem: o nome real com símbolo sai escapado e inteiro; sem link nenhum; imprime na própria folha",
       "Porta 2 Relógio + Jóias" in H and "<a " not in H and "href" not in H
       and "window.print()" in H and "Separado por" in H)
    ok("ordem «tudo junto»: uma folha só", ordem_html(EVS, CAD, "Léo", AG, junto=True).count("class='folha'") == 1)
    import openpyxl as _opx
    _rows = list(_opx.load_workbook(io.BytesIO(xlsx(tabela([{**evs_ml[0], "itens": [
        {**evs_ml[0]["itens"][0], "sku": "00123", "titulo": "=Caneca"}]}], {})))).active.iter_rows(values_only=True))
    ok("Excel: SKU numérico e título com = continuam texto", _rows[1][1] == "00123" and _rows[1][0] == "=Caneca")

    # ── A leitura inteira, com as três APIs em duplo ──
    class _M:
        CONTAS = ("ml1", "ml2")
        requisitar = staticmethod(_req)
        configurado = staticmethod(lambda: True)
        estados = staticmethod(lambda: {"ml1": {"user_id": 1}, "ml2": {"user_id": 2}})

        @staticmethod
        def token(c):
            if c == "ml2":
                raise RuntimeError("planilha fora")
            return "t", ""

    class _S:
        LOJAS = ("shp1",)
        FALTA_CREDENCIAL = "falta"
        chamar = staticmethod(_chamar)
        configurado = staticmethod(lambda l=None: True)
        credencial_da_loja = staticmethod(lambda l: ({"x": 1}, ""))

    class _B:
        CONTAS = ("lg",)
        get = staticmethod(_get)
        configurada = staticmethod(lambda c: True)
        canais_de_venda = staticmethod(lambda c: (CANAIS, ""))
        situacoes_de_pedidos = staticmethod(lambda c: (SITS, ""))
    _ENVIO_FINAL.clear()
    R = ler_tudo(AG, _M, _S, _B, cadastro=CAD)
    ok("leitura: uma conta que quebra não derruba as outras, e diz por quê",
       "RuntimeError" in R["fontes"]["ML2"] and R["fontes"]["ML1"] == "" and R["fontes"]["Shopee 1"] == ""
       and {e["plataforma"] for e in R["envios"]} == {"ML", "Shopee"})
    ok("leitura: conta as chamadas de cada API", R["chamadas"]["ML"] == 6 and R["chamadas"]["Shopee"] == 3
       and R["chamadas"]["Bling"] == 1)
    ok("leitura: o envio que já saiu fica guardado e a próxima atualização não o relê",
       _ENVIO_FINAL.get(("ml1", "906")) == "shipped"
       and ler_tudo(AG, _M, _S, _B, cadastro=CAD)["chamadas"]["ML"] == 5)

    ok("o que nasce VAZIO até a Triagem confirmar pelo dado: canais da Shopee e situação do Bling",
       CANAIS_FLEX_SHOPEE == () and CANAIS_DEMAIS_SHOPEE == () and SITUACOES_A_ENVIAR_BLING == ())
    ok("as quatro plataformas e as colunas da tabela, na ordem do layout aprovado",
       PLATAFORMAS == ("ML", "Shopee", "Shein", "TikTok")
       and COLUNAS_TABELA[:4] == ("ML ⚡Flex", "ML demais", "Shopee ⚡Flex", "Shopee demais")
       and all(c in COLUNAS_TABELA for c in {coluna(e["plataforma"], e["modalidade"]) for e in EVS}))
    ok("a ordem usa os rótulos de ROTULO_MOD", ROTULO_MOD[FLEX] in H and ROTULO_MOD[DEMAIS] in H)

    # ── A thread: falhou, não recomeça a cada passada ──
    _LEITURA.clear()
    ok("vencida: nunca lida → lê", vencida(leitura(), AG))

    def _quebra(ag):
        raise RuntimeError("fora do ar")
    disparar(AG, _quebra)
    for _ in range(100):
        if not leitura().get("rodando"):
            break
        _tm.sleep(0.02)
    L = leitura()
    ok("thread: a falha chega à tela e NÃO vira leitura nova a cada passada (só depois de 5 min)",
       "RuntimeError" in L["erro"] and L.get("resultado") is None
       and not vencida(L, AG + timedelta(minutes=VALIDADE_MIN - 1))
       and vencida(L, AG + timedelta(minutes=VALIDADE_MIN + 1)) and VALIDADE_MIN == 5)
    disparar(AG, lambda ag: {"envios": []})
    for _ in range(100):
        if not leitura().get("rodando"):
            break
        _tm.sleep(0.02)
    ok("thread: o resultado chega com a hora; duas ao mesmo tempo não rodam",
       leitura()["resultado"] == {"envios": []} and leitura()["fim"] == AG)
    _LEITURA["rodando"] = True
    ok("thread: com uma rodando, disparar recusa (a _TRAVA guarda o estado)",
       disparar(AG) is False and _TRAVA.acquire(timeout=1) and (_TRAVA.release() or True))
    _LEITURA.clear()

    print(f"{falhas} falha(s)")
    sys.exit(1 if falhas else 0)
