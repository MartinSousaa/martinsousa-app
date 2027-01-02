"""pouco_estoque.py — Produtos de pouco estoque (dono, 21/12).

O PEDIDO (Triagem, 21/12)
-------------------------
Muitos anúncios estão fora do ar com estoque físico pequeno (2, 3, 5, 10).
O dono busca o produto, marca os anúncios dele (ML e Shopee, todas as
contas), e o Studio põe o FÍSICO nos melhores anúncios — a soma das cotas
é igual ao físico restante (MODELO DIVIDIR: nunca 3+3+3, porque o Studio
não tem webhook e a rodada de 15 min deixaria vender o que não existe).

- RANKING: vendas em 30 dias; sem venda, 60 dias; sem venda, o total do
  anúncio. Depois de aplicado, a venda DENTRO DO GRUPO pesa primeiro.
- REMANEJAR: vendeu, o restante diminui, e a divisão é refeita — a unidade
  parada no anúncio de ranking menor passa para o que vende.
- CANCELAMENTO devolve a unidade.
- RESTANTE 0: todos saem do ar juntos.
- FULL: fora (o estoque é do Full).
- MUDOU FORA DO STUDIO (estoque acima da cota): registra «ESTOQUE VOLTOU»,
  avisa na tela do grupo e NÃO briga — o grupo para de remanejar até um
  humano «Ajustar físico» (que refaz a divisão).

AS DUAS ABAS
------------
`pouco_estoque`: uma linha por anúncio (ou variação) de cada grupo — o
estado. `pouco_estoque_log`: tudo o que aconteceu (venda, cancelamento,
cota posta, remanejamento, saída do ar, mudança de fora). O VENDIDO não é
coluna do estado: é a soma do log (um nome, uma resposta — Forma 5).

O ANÚNCIO EM GRUPO NÃO VOLTA PELA REATIVAÇÃO PROGRAMADA
-------------------------------------------------------
A operação de fim de ano guarda o estoque FICTÍCIO (100, 1000) para
devolver em 01/01. Num anúncio controlado aqui isso venderia o que não
existe. `sob_controle` dá as chaves dos grupos ativos (acompanhando ou
acabou); `pausar_anuncios.rodar_agendado` e a tela da Reativação as tiram.
Só «Encerrar» devolve o anúncio às outras rotinas.
"""
import threading
from datetime import datetime, timedelta

ABA = "pouco_estoque"
COLUNAS = ("grupo", "produto", "fisico_inicial", "conta", "item", "variacao", "titulo",
           "cota", "base_vendido", "estoque_antes", "status_antes", "vendas_ref", "criterio",
           "status", "quem", "quando", "conferido_em", "aviso")
ABA_LOG = "pouco_estoque_log"
COLUNAS_LOG = ("quando", "grupo", "produto", "conta", "item", "variacao", "acao", "pedido",
               "qtd", "de", "para", "resultado", "quem")
FORMATO = "%d/%m/%Y %H:%M:%S"

ACOMPANHANDO = "acompanhando"
ACABOU = "acabou"
ENCERRADO = "encerrado"
CONTROLADOS = (ACOMPANHANDO, ACABOU)

VENDA = "Venda"
CANCELOU = "Cancelamento"
COTA = "Cota posta"
TESTE = "Teste com 1"
REMANEJOU = "Remanejou"
SAIU = "Saiu do ar (acabou)"
FORA = "ESTOQUE VOLTOU"
FISICO = "Ajustou físico"
ENCERROU = "Encerrou"
FALHOU = "Falhou"

FULL = "Full — fora do controle"
PLATAFORMAS = ("ml1", "ml2", "ml3", "ml4", "shp1", "shp2")
MARGEM_MIN = 10            # a rodada relê os pedidos desde a última conferência menos isto
JANELA_SHOPEE_DIAS = 15    # get_order_list aceita no máximo 15 dias por chamada


def _int(v, padrao=0):
    try:
        return int(float(str(v).strip()))
    except (TypeError, ValueError):
        return padrao


def _txt(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v if v is not None else "").strip()


def chave(r):
    """(conta, nº, variação) — texto, porque a planilha devolve o nº como int."""
    return (_txt(r.get("conta")).lower(), _txt(r.get("item")), _txt(r.get("variacao")))


# ── Ranking e divisão (puras) ─────────────────────────────────────────────────
NIVEL = {"30d": 0, "60d": 1, "total": 2}


def criterio(v30, v60, total):
    """(vendas, etiqueta): 30 dias; sem venda, 60; sem venda, o total. Pura."""
    if _int(v30) > 0:
        return _int(v30), "30d"
    if _int(v60) > 0:
        return _int(v60), "60d"
    return _int(total), "total"


def chave_ranking(a):
    """Quem vende DENTRO do grupo vem primeiro; depois o critério (30d antes
    de 60d antes de total) e o número de vendas. Empate: conta e nº, para a
    ordem não mudar de uma rodada para a outra. Pura."""
    return (-_int(a.get("vendido_grupo")), NIVEL.get(a.get("criterio"), 3),
            -_int(a.get("vendas_ref")), chave(a))


def ranquear(anuncios):
    """Os anúncios em ordem de ranking, com «ranking» 1..n. O Full fica de
    fora (sem ranking). Pura."""
    vivos = sorted((a for a in anuncios if not a.get("full")), key=chave_ranking)
    for i, a in enumerate(vivos, 1):
        a["ranking"] = i
    for a in anuncios:
        if a.get("full"):
            a["ranking"] = None
    return vivos


def pesos(anuncios):
    """{chave: peso} — as vendas do critério MAIS FORTE presente no grupo
    (30d; sem ninguém com 30d, 60d; senão o total), mais a venda dentro do
    grupo. Quem só tem venda num critério mais fraco pesa 0 (o total de
    anos não divide com quem vende este mês). Ninguém vendeu nada: pesos
    iguais. Pura."""
    vivos = [a for a in anuncios if not a.get("full")]
    com = [NIVEL.get(a.get("criterio"), 3) for a in vivos if _int(a.get("vendas_ref")) > 0]
    melhor = min(com) if com else None
    w = {chave(a): _int(a.get("vendido_grupo"))
         + (_int(a.get("vendas_ref")) if NIVEL.get(a.get("criterio"), 3) == melhor else 0)
         for a in vivos}
    if vivos and not any(w.values()):
        w = {k: 1 for k in w}
    return w


def sugerir(fisico, anuncios):
    """{chave: cota} com a soma == físico (MODELO DIVIDIR — o adendo do
    dono, 21/12: QUEM DECIDE É O STUDIO). A cota é proporcional ao peso
    (`pesos`), arredondada pelo MAIOR RESTO; anúncio cuja parte daria menos
    de 1 fica com 0 e não entra (a parte dele volta para os outros). Pode
    concentrar tudo num só. Se ninguém chega a 1 (pouco físico para muitos
    iguais), 1 para cada um na ordem do ranking. Full: fora. Pura."""
    ordem = ranquear([dict(a) for a in anuncios])
    cotas = {chave(a): 0 for a in ordem}
    n = max(0, _int(fisico))
    if not n or not ordem:
        return cotas
    w = pesos(ordem)
    eleg = [a for a in ordem if w[chave(a)] > 0]
    while True:
        tot = sum(w[chave(a)] for a in eleg)
        parte = {chave(a): n * w[chave(a)] / tot for a in eleg}
        fica = [a for a in eleg if parte[chave(a)] >= 1]
        if not fica:
            for a in eleg[:n]:
                cotas[chave(a)] = 1
            return cotas
        if len(fica) == len(eleg):
            break
        eleg = fica
    for a in eleg:
        cotas[chave(a)] = int(parte[chave(a)])
    sobra = n - sum(cotas.values())
    resto = sorted(eleg, key=lambda a: (-(parte[chave(a)] - int(parte[chave(a)])), a["ranking"]))
    for a in resto[:sobra]:
        cotas[chave(a)] += 1
    return cotas


def porque(anuncios, cotas, fisico):
    """{chave: texto} — o PORQUÊ da cota, para a tela. Pura."""
    vivos = [a for a in anuncios if not a.get("full")]
    w = pesos(vivos)
    tot = sum(w.values()) or 1
    fora = {}
    for a in vivos:
        k = chave(a)
        pct = round(100 * w.get(k, 0) / tot)
        crit = a.get("criterio") or "total"
        base = (f"vende {pct}% do grupo ({crit})" if w.get(k) else
                f"sem venda no critério mais forte do grupo")
        q = _int(cotas.get(k))
        fora[k] = (f"{base} → {q} de {_int(fisico)}" if q else f"{base} → fica fora (parte menor que 1)")
    for a in anuncios:
        if a.get("full"):
            fora[chave(a)] = FULL
    return fora


def movimentos(atual, alvo):
    """[(chave, de, para)] — os que DIMINUEM primeiro: no meio do caminho a
    soma nas plataformas nunca passa do físico. Pura."""
    mud = [(k, _int(atual.get(k)), _int(q)) for k, q in alvo.items() if _int(atual.get(k)) != _int(q)]
    return sorted(mud, key=lambda m: (m[2] > m[1], m[0]))


# ── O log: vendido e cancelado (puras) ────────────────────────────────────────
def pedidos_no_log(log, grupo):
    """{(conta, pedido, item, variação): {"qtd", "cancelado"}} do grupo. Pura."""
    fora = {}
    for r in log:
        if _txt(r.get("grupo")) != grupo or r.get("acao") not in (VENDA, CANCELOU):
            continue
        k = (_txt(r.get("conta")).lower(), _txt(r.get("pedido")), _txt(r.get("item")),
             _txt(r.get("variacao")))
        p = fora.setdefault(k, {"qtd": 0, "cancelado": False})
        if r["acao"] == VENDA:
            p["qtd"] = _int(r.get("qtd"))
        else:
            p["cancelado"] = True
    return fora


def vendido_por_anuncio(log, grupo):
    """{chave: unidades vendidas e não canceladas} dentro do grupo. Pura."""
    fora = {}
    for (conta, _ped, item, var), p in pedidos_no_log(log, grupo).items():
        if not p["cancelado"]:
            fora[(conta, item, var)] = fora.get((conta, item, var), 0) + p["qtd"]
    return fora


def restante(fisico_inicial, vendido):
    return max(0, _int(fisico_inicial) - sum(vendido.values()))


def novos_eventos(pedidos, conhecidos, inicio):
    """[(acao, pedido)] — a venda nova (não cancelada, criada depois do
    início do grupo) e o cancelamento de venda já contada. Venda que já
    nasce cancelada não conta. Pura."""
    fora = []
    for p in pedidos:
        k = (p["conta"], p["pedido"], p["item"], p["variacao"])
        visto = conhecidos.get(k)
        if p["cancelado"]:
            if visto and not visto["cancelado"]:
                fora.append((CANCELOU, p))
        elif visto is None and (p.get("criado") is None or inicio is None or p["criado"] >= inicio):
            fora.append((VENDA, p))
    return fora


# ── Os grupos (puras) ─────────────────────────────────────────────────────────
def grupos(estado):
    """{grupo: [linha + _linha]} na ordem da aba. Pura."""
    fora = {}
    for i, r in enumerate(estado, 2):
        g = _txt(r.get("grupo"))
        if g:
            fora.setdefault(g, []).append({**r, "_linha": i})
    return fora


def status_do_grupo(linhas):
    return _txt(linhas[0].get("status")) if linhas else ""


def sob_controle(estado):
    """{(conta, nº, variação)} dos grupos ATIVOS (acompanhando ou acabou):
    a reativação programada não pode devolver o estoque fictício neles.
    Anúncio inteiro no grupo (sem variação) leva também a chave sem
    variação. Pura."""
    fora = set()
    for linhas in grupos(estado).values():
        if status_do_grupo(linhas) in CONTROLADOS:
            fora.update(chave(r) for r in linhas)
    return fora


def fora_do_controle(registro, controlados):
    """O registro da memória de pausas mexe num anúncio controlado aqui?
    Variação: a chave dela, ou o anúncio inteiro no grupo. Anúncio inteiro:
    qualquer variação dele no grupo. Pura."""
    k = chave(registro)
    if k in controlados or (k[0], k[1], "") in controlados:
        return True
    return not k[2] and any(c[0] == k[0] and c[1] == k[1] for c in controlados)


def tirar_controlados(registros, estado):
    """(os registros da memória de pausas que NÃO mexem em anúncio de grupo
    ativo, quantos saíram). A rotina e a tela da Reativação usam esta — uma
    regra só. Pura."""
    ctrl = sob_controle(estado)
    livres = [r for r in registros if not fora_do_controle(r, ctrl)]
    return livres, len(registros) - len(livres)


def esperado(linha, vendido):
    """O estoque que a plataforma deve mostrar: a cota posta menos o que
    vendeu DESDE que ela foi posta. Pura."""
    return _int(linha.get("cota")) - (_int(vendido.get(chave(linha))) - _int(linha.get("base_vendido")))


DIVERGIU = "divergiu"


def divergentes(linhas, atual, vendido):
    """[(linha, estoque, esperado)] das leituras que NÃO batem com o
    esperado. Uma vez pode ser venda ou cancelamento no meio da rodada
    (entre ler pedidos e ler estoque); duas seguidas é mudança de fora. Pura."""
    return [(l, atual[chave(l)], esperado(l, vendido)) for l in linhas
            if atual.get(chave(l)) is not None and atual[chave(l)] != esperado(l, vendido)]


def texto_fora(l, q, esp):
    """O aviso da mudança de fora. Acima do esperado é o «ESTOQUE VOLTOU»
    de `pausar_anuncios` (a integração/a mão que põe estoque). Pura."""
    if q > esp:
        return (f"{FORA}: {_nome(l)} está com {q}, e o Studio esperava {esp} — "
                "mudou fora do Studio")
    return f"ESTOQUE MUDOU: {_nome(l)} está com {q}, e o Studio esperava {esp} — mudou fora do Studio"


def parado(l):
    return _txt(l.get("aviso")).startswith((FORA, "ESTOQUE MUDOU"))


def alvo_da_rodada(linhas, vendido):
    """{chave: cota} da divisão de agora. Pura."""
    anuncios = [{**l, "vendido_grupo": vendido.get(chave(l), 0)} for l in linhas]
    return sugerir(restante(linhas[0].get("fisico_inicial"), vendido), anuncios)


def decidir(linhas, log, atual):
    """O que a rodada faz com UM grupo: {"acao": nada | remanejar | acabou |
    fora | esperar, "movs", "fora", "marcar", "limpar", "restante"}. Pura —
    a rotina só executa.

    Divergência pela 1ª vez: marca e ESPERA. Pela 2ª seguida: é mudança de
    fora — aviso, e o grupo para (não briga). Grupo parado continua parado
    até um humano «Ajustar físico»."""
    g = _txt(linhas[0].get("grupo"))
    vend = vendido_por_anuncio(log, g)
    rest = restante(linhas[0].get("fisico_inicial"), vend)
    div = divergentes(linhas, atual, vend)
    na_2a = [(l, q, e) for l, q, e in div if _txt(l.get("aviso")).startswith(DIVERGIU)]
    novas = [(l, q, e) for l, q, e in div if not _txt(l.get("aviso"))]
    em_div = {l["_linha"] for l, _q, _e in div}
    limpar = [l for l in linhas if _txt(l.get("aviso")).startswith(DIVERGIU)
              and l["_linha"] not in em_div]
    base = {"movs": [], "fora": [] if any(parado(l) for l in linhas) else na_2a,
            "marcar": novas, "limpar": limpar, "restante": rest, "vendido": vend}
    if any(parado(l) for l in linhas) or na_2a:
        return {**base, "acao": "fora", "marcar": []}
    if rest == 0:
        return {**base, "acao": "acabou"}
    if div:
        return {**base, "acao": "esperar"}
    movs = movimentos(atual, alvo_da_rodada(linhas, vend))
    return {**base, "acao": "remanejar" if movs else "nada", "movs": movs}


def situacao(linhas, log):
    """O texto da coluna Situação da tela. Pura."""
    st_ = status_do_grupo(linhas)
    if st_ == ENCERRADO:
        return "Encerrado"
    if any(parado(l) for l in linhas):
        return "⚠ Estoque mudou fora do Studio — remanejamento parado (Ajustar físico retoma)"
    if st_ == ACABOU:
        return f"Acabou: {len(linhas)} anúncio(s) desativado(s)"
    g = _txt(linhas[0].get("grupo"))
    ult = [r for r in log if _txt(r.get("grupo")) == g and r.get("acao") == REMANEJOU]
    if ult:
        mesma = [r for r in ult if r.get("quando") == ult[-1].get("quando")]
        subiu = [r for r in mesma if _int(r.get("para"), -1) < 0]          # «para» = o nome de quem ganhou
        saiu = [_nome(r) for r in mesma if _int(r.get("para"), -1) == 0]
        txt = (f"Remanejado: {subiu[-1].get('de')} → {subiu[-1].get('para')}" if subiu
               else "Remanejado")
        return txt + (f"; {', '.join(saiu)} desativado" if saiu else "")
    return "Acompanhando"


def resumo_grupo(linhas, log):
    """A linha da tabela «Em acompanhamento». Pura."""
    g = _txt(linhas[0].get("grupo"))
    vend = vendido_por_anuncio(log, g)
    no_ar = [l for l in linhas if _int(l.get("cota")) > 0]
    return {"grupo": g, "produto": _txt(linhas[0].get("produto")),
            "fisico": _int(linhas[0].get("fisico_inicial")), "vendido": sum(vend.values()),
            "restante": restante(linhas[0].get("fisico_inicial"), vend),
            "no_ar": ", ".join(f"{_nome(l)} ({_int(l.get('cota'))})" for l in no_ar) or "—",
            "conferido": max((_txt(l.get("conferido_em")) for l in linhas), default=""),
            "situacao": situacao(linhas, log), "status": status_do_grupo(linhas)}


def _nome(l):
    nomes = {"ml1": "ML1", "ml2": "ML2", "ml3": "ML3", "ml4": "ML4", "shp1": "Shopee 1",
             "shp2": "Shopee 2"}
    k = chave(l)
    return f"{nomes.get(k[0], k[0])} {k[1]}" + (f"/{k[2]}" if k[2] else "")


def linhas_do_grupo(grupo, produto, fisico, escolhidos, cotas, quem, agora):
    """As linhas da aba de estado de um grupo novo. Pura."""
    q = agora.strftime(FORMATO)
    return [[grupo, produto, int(fisico), a["conta"], _txt(a["item"]), _txt(a.get("variacao")),
             a.get("titulo", ""), int(cotas.get(chave(a), 0)), 0, _int(a.get("estoque")),
             a.get("status", ""), _int(a.get("vendas_ref")), a.get("criterio", ""),
             ACOMPANHANDO, quem, q, "", ""] for a in escolhidos]


def linha_log(agora, grupo, produto, k, acao, pedido="", qtd="", de="", para="", resultado="",
              quem="rotina"):
    return [agora.strftime(FORMATO), grupo, produto, k[0], k[1], k[2], acao, pedido, qtd,
            de, para, resultado, quem]


def variacoes_soltas(modelos, no_grupo):
    """[(variação, estoque)] das variações do anúncio FORA do grupo e com
    estoque > 0: religar o anúncio inteiro as poria à venda com o estoque
    fictício. Pura."""
    return [(v, q) for v, q in modelos.items() if v not in no_grupo and _int(q) > 0]


# ── Plataformas (rede) ────────────────────────────────────────────────────────
def _pa():
    import pausar_anuncios as pa
    return pa


def ler_anuncios(conta, cred, alvos, req=None, chamar=None):
    """{chave: {"estoque", "status", "full", "total", "modelos"}} de agora.
    None no estoque = não deu para ler. Só lê."""
    pa = _pa()
    fora = {}
    itens = sorted({_txt(a["item"]) for a in alvos})
    if conta.startswith("ml"):
        import ml_api as _ml
        req = req or pa.req_de_fundo(conta)
        lidos, _f = _ml.ler_anuncios(conta, cred, itens, "id,status,available_quantity,sold_quantity,"
                                     "variations,shipping", req)
        for a in alvos:
            b = lidos.get(_txt(a["item"])) or {}
            vs = b.get("variations") or []
            mods = {_txt(x.get("id")): _int(x.get("available_quantity")) for x in vs}
            var = _txt(a.get("variacao"))
            if var:
                v = next((x for x in vs if _txt(x.get("id")) == var), None)
                est = None if v is None else _int(v.get("available_quantity"))
                tot = None if v is None else _int(v.get("sold_quantity"), _int(b.get("sold_quantity")))
            else:
                est = _int(b.get("available_quantity")) if b else None
                tot = _int(b.get("sold_quantity")) if b else None
            fora[chave(a)] = {"estoque": est, "status": _txt(b.get("status")),
                              "full": pa.eh_full(b), "total": tot, "modelos": mods}
        return fora
    import shopee_api as _sp
    chamar = chamar or _sp.chamar
    base, _e = pa.ler_shopee(cred, itens, chamar)
    extra = {}
    for k in range(0, len(itens), pa.LOTE_SHOPEE):
        r, erro = chamar(cred, "/api/v2/product/get_item_extra_info",
                         {"item_id_list": ",".join(itens[k:k + pa.LOTE_SHOPEE])})
        if not erro:
            for x in ((r or {}).get("response") or {}).get("item_list") or []:
                extra[_txt(x.get("item_id"))] = _int(x.get("sale"))
    modelos = {}
    for a in alvos:
        i, var = _txt(a["item"]), _txt(a.get("variacao"))
        b = base.get(i)
        if b is not None and b.get("has_model") and i not in modelos:
            modelos[i] = pa.modelos_shopee(cred, i, chamar)
        ms, erro = modelos.get(i, ({}, ""))
        mods = {v: pa._soma(pa._estoques(m)[0]) for v, m in ms.items()}
        if var:
            m = ms.get(var)
            est = None if erro or m is None else pa._soma(pa._estoques(m)[0])
            full = bool(m and pa._soma(pa._estoques(m)[1]))
        else:
            est = None if b is None else pa._soma(pa._estoques(b)[0])
            full = bool(b and pa._soma(pa._estoques(b)[1]))
        fora[chave(a)] = {"estoque": est, "status": _txt((b or {}).get("item_status")),
                          "full": full, "total": extra.get(i), "modelos": mods}
    return fora


def _ml_estoque_inteiro(conta, tok, item, qtd, req):
    """(ok, msg): anúncio do ML SEM variação — PUT available_quantity, e relê."""
    import ml_api as _ml
    _r, erro = req("PUT", conta, tok, f"/items/{item}", None, {"available_quantity": int(qtd)})
    if erro:
        return False, f"estoque: {erro}"
    lidos, f_rel = _ml.ler_anuncios(conta, tok, [item], "id,available_quantity", req)
    if item not in lidos:               # releitura com erro não é «o ML mostra None» (01/01)
        return False, f"pedi, mas não consegui conferir o estoque ({f_rel.get(item) or 'sem resposta do ML'})"
    q = (lidos.get(item) or {}).get("available_quantity")
    if q is None or _int(q) != int(qtd):
        return False, f"o ML mostra estoque {q}, e não {int(qtd)}"
    return True, f"estoque {int(qtd)}"


def _shopee_estoque_inteiro(cred, item, qtd, escrever, chamar):
    """(ok, msg): anúncio da Shopee SEM variação — update_stock com model_id
    0, e relê no get_item_base_info. Releitura velha = ACEITO (como a
    variação, 18/12)."""
    pa = _pa()
    base, erros = pa.ler_shopee(cred, [item], chamar)
    b = base.get(_txt(item))
    if b is None:
        return False, erros.get(_txt(item)) or "a Shopee não tem este anúncio"
    seller, _sh = pa._estoques(b)
    linha = {"stock": int(qtd)}
    if len(seller) == 1 and _txt(seller[0].get("location_id")):
        linha = {"location_id": _txt(seller[0]["location_id"]), "stock": int(qtd)}
    corpo = {"item_id": int(item), "stock_list": [{"model_id": 0, "seller_stock": [linha]}]}
    r, erro = escrever(cred, "/api/v2/product/update_stock", corpo)
    if erro:
        return False, f"estoque: {erro}"
    resp = (r or {}).get("response") or {}
    if resp.get("failure_list"):
        return False, f"a Shopee recusou — {resp['failure_list'][0].get('failed_reason')}"
    depois, e_rel = pa.ler_shopee(cred, [item], chamar)
    if _txt(item) not in depois:
        # Sem releitura, o 0 da soma vazia confirmava a ZERAGEM sem ler nada
        # (01/01). O pedido foi aceito: fica como aceito, e a rotina confere.
        return True, (f"{pa.ACEITO}: não consegui reler "
                      f"({e_rel.get(_txt(item)) or 'sem resposta da Shopee'}) (a rotina confere)")
    agora = pa._soma(pa._estoques(depois.get(_txt(item)))[0])
    if agora != int(qtd):
        return True, f"{pa.ACEITO}: a releitura ainda mostrava {agora} (a rotina confere)"
    return True, f"estoque {int(qtd)}"


def sem_estoque_no_anuncio(info, var):
    """Depois de zerar `var`, o anúncio fica sem NENHUMA variação com
    estoque? (Então ele sai do ar: nunca «ativo com 0».) Anúncio sem
    variação: sempre. Pura."""
    if not var:
        return True
    return not any(_int(q) > 0 for v, q in (info.get("modelos") or {}).items() if v != var)


def mudar_cota(conta, cred, alvo, qtd, info, req=None, escrever=None, chamar=None):
    """(ok, msg): põe `qtd` no anúncio (ou variação) e o deixa no ar se
    qtd > 0; qtd 0 tira do ar (anúncio inteiro) ou zera (variação).
    `info` = a leitura de `ler_anuncios` (status e as outras variações).

    Religar um anúncio que está FORA DO AR com outra variação dele, fora do
    grupo, com estoque: RECUSA — ela iria à venda com o estoque fictício."""
    pa = _pa()
    item, var, qtd = _txt(alvo["item"]), _txt(alvo.get("variacao")), int(qtd)
    if info.get("full"):
        return False, FULL
    no_grupo = set(alvo.get("_variacoes_do_grupo") or ([var] if var else []))
    if conta.startswith("ml"):
        req = req or pa.req_de_fundo(conta)
        if var:
            okk, m = pa.mudar_estoque_variacao(conta, cred, item, var, qtd, req)
        else:
            okk, m = _ml_estoque_inteiro(conta, cred, item, qtd, req)
        if not okk:
            return okk, m
        if qtd > 0 and info.get("status") != "active":
            soltas = variacoes_soltas(info.get("modelos") or {}, no_grupo) if var else []
            if soltas:
                return False, (f"{m}, mas NÃO religuei: variação(ões) fora do grupo com estoque "
                               f"{soltas[:3]} iriam à venda — inclua-as ou zere")
            ok2, m2 = pa.mudar_ml(conta, cred, item, "active", req)
            return ok2, f"{m} · {m2}"
        if qtd == 0 and info.get("status") == "active" and sem_estoque_no_anuncio(info, var):
            ok2, m2 = pa.mudar_ml(conta, cred, item, "paused", req)
            return ok2, f"{m} · {m2}"
        return True, m
    import shopee_api as _sp
    escrever = escrever or _sp.escrever
    chamar = chamar or _sp.chamar
    tirar = qtd == 0 and not var and info.get("status") == "NORMAL"
    if tirar:
        res = pa.mudar_shopee(cred, [{"item": item}], True, escrever)
        return res[0][1], res[0][2]
    if var and qtd == 0 and info.get("status") == "NORMAL" and sem_estoque_no_anuncio(info, var):
        # NUNCA «ativo com 0» (adendo do dono, 21/12): a última variação com
        # estoque zera E o anúncio sai (UNLIST) — a reativação devolve.
        okk, m = pa.mudar_estoque_shopee(cred, item, var, 0, escrever, chamar)
        if not okk:
            return okk, m
        res = pa.mudar_shopee(cred, [{"item": item}], True, escrever)
        return res[0][1], f"{m} · {res[0][2]}"
    if var:
        okk, m = pa.mudar_estoque_shopee(cred, item, var, qtd, escrever, chamar)
    else:
        okk, m = _shopee_estoque_inteiro(cred, item, qtd, escrever, chamar)
    if not okk:
        return okk, m
    if qtd > 0 and info.get("status") == "UNLIST":
        soltas = variacoes_soltas(info.get("modelos") or {}, no_grupo) if var else []
        if soltas:
            return False, (f"{m}, mas NÃO religuei: variação(ões) fora do grupo com estoque "
                           f"{soltas[:3]} iriam à venda — inclua-as ou zere")
        res = pa.mudar_shopee(cred, [{"item": item}], False, escrever)
        return res[0][1], f"{m} · {res[0][2]}"
    return True, m


def _data_ml(txt):
    try:
        return datetime.fromisoformat(str(txt).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def pedidos_ml(conta, tok, uid, itens, desde, ate, req, campo="date_last_updated"):
    """[pedido] dos anúncios `itens` no período, um por item de pedido:
    {"conta","pedido","item","variacao","qtd","cancelado","criado"}. Busca
    por anúncio (`item=`), e CONFERE o anúncio no próprio pedido — se o
    filtro não valer, nenhum pedido de outro anúncio entra na conta."""
    fora, alvo = [], {_txt(i) for i in itens}
    for item in sorted(alvo):
        vistos = 0
        for pagina in range(40):
            corpo, erro = req("GET", conta, tok, "/orders/search", {
                "seller": uid, "item": item,
                f"order.{campo}.from": desde.isoformat(timespec="milliseconds"),
                f"order.{campo}.to": ate.isoformat(timespec="milliseconds"),
                "limit": 50, "offset": pagina * 50, "sort": "date_asc"})
            if erro:
                raise RuntimeError(f"{conta.upper()} pedidos de {item}: {erro}")
            lote = (corpo or {}).get("results") or []
            for p in lote:
                for it in p.get("order_items") or []:
                    b = it.get("item") or {}
                    if _txt(b.get("id")) not in alvo:
                        continue
                    fora.append({"conta": conta, "pedido": _txt(p.get("id")), "item": _txt(b.get("id")),
                                 "variacao": _txt(b.get("variation_id")),
                                 "qtd": _int(it.get("quantity")),
                                 "cancelado": _txt(p.get("status")) in ("cancelled", "invalid"),
                                 "criado": _data_ml(p.get("date_created"))})
            vistos += len(lote)
            total = _int(((corpo or {}).get("paging") or {}).get("total"))
            if not lote or vistos >= total:
                break
    return fora


def pedidos_shopee(loja, cred, desde, ate, chamar, campo="update_time", itens=None):
    """[pedido] da loja no período (janelas de 15 dias), só dos `itens` (todos
    se None). Mesmo formato de `pedidos_ml`."""
    import placar_core as _pc
    alvo = None if itens is None else {_txt(i) for i in itens}
    sns, ini = [], desde
    while ini < ate:
        fim = min(ate, ini + timedelta(days=JANELA_SHOPEE_DIAS) - timedelta(seconds=1))
        cursor = ""
        for _ in range(200):
            corpo, erro = chamar(cred, "/api/v2/order/get_order_list",
                                 {"time_range_field": campo, "time_from": int(ini.timestamp()),
                                  "time_to": int(fim.timestamp()), "page_size": 100,
                                  "cursor": cursor})
            if erro:
                raise RuntimeError(f"{loja.upper()} lista de pedidos: {erro}")
            r = (corpo or {}).get("response") or {}
            sns.extend(o.get("order_sn") for o in r.get("order_list") or [] if o.get("order_sn"))
            cursor = _txt(r.get("next_cursor"))
            if not r.get("more"):
                break
        ini = fim + timedelta(seconds=1)
    fora = []
    sns = list(dict.fromkeys(sns))
    for k in range(0, len(sns), 50):
        corpo, erro = chamar(cred, "/api/v2/order/get_order_detail",
                             {"order_sn_list": ",".join(sns[k:k + 50]),
                              "response_optional_fields": "item_list,order_status"})
        if erro:
            raise RuntimeError(f"{loja.upper()} detalhe dos pedidos: {erro}")
        for o in ((corpo or {}).get("response") or {}).get("order_list") or []:
            try:
                criado = datetime.fromtimestamp(int(o.get("create_time")), _pc.FUSO)
            except (TypeError, ValueError):
                criado = None
            for it in o.get("item_list") or []:
                i = _txt(it.get("item_id"))
                if alvo is not None and i not in alvo:
                    continue
                mid = _txt(it.get("model_id"))
                fora.append({"conta": loja, "pedido": _txt(o.get("order_sn")), "item": i,
                             "variacao": "" if mid in ("", "0") else mid,
                             "qtd": _int(it.get("model_quantity_purchased")),
                             "cancelado": _txt(o.get("order_status")) == "CANCELLED",
                             "criado": criado})
    return fora


def vendas_por_janela(pedidos, agora):
    """{chave: (30d, 60d)} dos pedidos não cancelados. Anúncio sem variação
    no grupo soma todas as variações dele (chave com variação vazia). Pura."""
    fora = {}
    for p in pedidos:
        if p["cancelado"] or p.get("criado") is None:
            continue
        dias = (agora - p["criado"]).days
        for k in {(p["conta"], p["item"], p["variacao"]), (p["conta"], p["item"], "")}:
            a, b = fora.get(k, (0, 0))
            fora[k] = (a + (p["qtd"] if dias < 30 else 0), b + (p["qtd"] if dias < 60 else 0))
    return fora


# ── A leitura do «Sugerir divisão» (thread: a tela não espera a rede) ─────────
_TRAVA = threading.Lock()
_LEITURA = {}         # {"rodando", "feitos", "total", "resultado", "erro", "pedido"}


def leitura():
    with _TRAVA:
        return dict(_LEITURA)


def ler_para_sugerir(alvos, agora, acesso=None, uid=None, req=None, chamar=None):
    """{chave: {"estoque","status","full","v30","v60","total","vendas_ref","criterio"}}
    dos anúncios marcados. Síncrono — `disparar_leitura` o põe numa thread."""
    pa = _pa()
    acesso = acesso or pa.acesso
    uid = uid or pa._uid
    fora, erros = {}, []
    por_conta = {}
    for a in alvos:
        por_conta.setdefault(a["conta"], []).append(a)
    for conta, als in por_conta.items():
        cred, erro = acesso(conta)
        if erro:
            erros.append(f"{conta.upper()}: sem acesso ({erro})")
            continue
        try:
            info = ler_anuncios(conta, cred, als, req, chamar)
        except Exception as e:
            erros.append(f"{conta.upper()}: {type(e).__name__}: {str(e)[:160]}")
            continue
        try:
            if conta.startswith("ml"):
                peds = pedidos_ml(conta, cred, uid(conta), [a["item"] for a in als],
                                  agora - timedelta(days=60), agora, req or pa.req_de_fundo(conta),
                                  campo="date_created")
            else:
                import shopee_api as _sp
                peds = pedidos_shopee(conta, cred, agora - timedelta(days=60), agora,
                                      chamar or _sp.chamar, campo="create_time",
                                      itens=[a["item"] for a in als])
        except Exception as e:
            # Sem os pedidos, o ranking desce para o total (dito na tela) —
            # o estoque e o status lidos valem: o Aplicar não trava por isso.
            peds = []
            erros.append(f"{conta.upper()}: vendas de 30/60 dias não lidas ({type(e).__name__}: "
                         f"{str(e)[:120]}) — o ranking usa o total")
        jan = vendas_por_janela(peds, agora)
        for a in als:
            k = chave(a)
            v30, v60 = jan.get(k, (0, 0))
            i = info.get(k) or {}
            ref, crit = criterio(v30, v60, i.get("total"))
            fora[k] = {**i, "v30": v30, "v60": v60, "vendas_ref": ref, "criterio": crit}
        with _TRAVA:
            _LEITURA["feitos"] = _LEITURA.get("feitos", 0) + 1
    return fora, erros


def disparar_leitura(alvos, agora, pedido):
    """Começa a leitura em segundo plano. False se já há uma rodando."""
    with _TRAVA:
        if _LEITURA.get("rodando"):
            return False
        _LEITURA.clear()
        _LEITURA.update({"rodando": True, "feitos": 0, "pedido": pedido,
                         "total": len({a["conta"] for a in alvos})})

    def _rodar():
        try:
            res, erros = ler_para_sugerir(alvos, agora)
        except Exception as e:
            res, erros = {}, [f"{type(e).__name__}: {str(e)[:160]}"]
        with _TRAVA:
            _LEITURA.update({"rodando": False, "resultado": res, "erro": "; ".join(erros)})
    threading.Thread(target=_rodar, daemon=True).start()
    return True


# ── Memória (planilha do Studio) ──────────────────────────────────────────────
def _aba(nome, colunas):
    import gspread
    import sheets as _sh
    pl = _sh.planilha()
    try:
        return pl.worksheet(nome)
    except gspread.exceptions.WorksheetNotFound:
        a = pl.add_worksheet(title=nome, rows=10, cols=len(colunas))
        a.append_row(list(colunas), value_input_option="RAW")
        return a


def ler_estado():
    return __import__("sheets").para_ler(_aba, ABA, COLUNAS).get_all_records(value_render_option="UNFORMATTED_VALUE")


def ler_log():
    return __import__("sheets").para_ler(_aba, ABA_LOG, COLUNAS_LOG).get_all_records(value_render_option="UNFORMATTED_VALUE")


def anotar_log(linhas):
    if linhas:
        _aba(ABA_LOG, COLUNAS_LOG).append_rows(linhas, value_input_option="RAW")


def anotar_estado(linhas):
    if linhas:
        _aba(ABA, COLUNAS).append_rows(linhas, value_input_option="RAW")


def faixas(mudancas):
    """[(linha, coluna, valor)] → o corpo do batch_update. Pura."""
    def letra(c):
        return chr(ord("A") + COLUNAS.index(c))
    return [{"range": f"{letra(c)}{l}", "values": [[v]]} for l, c, v in mudancas]


def gravar_estado(mudancas):
    if mudancas:
        _aba(ABA, COLUNAS).batch_update(faixas(mudancas), value_input_option="RAW")


# ── Aplicar (tela, em thread) e a rodada (Fim de Expediente) ─────────────────
_APLICANDO = {}       # {"rodando", "resultados", "grupo", "erro"}


def aplicando():
    with _TRAVA:
        return {**_APLICANDO, "resultados": list(_APLICANDO.get("resultados") or [])}


def executar_cotas(itens, acesso=None, req=None, escrever=None, chamar=None, ler=None):
    """[(alvo, de, para, ok, msg)] — as cotas, na ordem de `movimentos` (os
    que diminuem primeiro). Relê o anúncio antes de mexer (status e Full).
    Se uma diminuição falha, NÃO aumenta nada (a soma passaria do físico)."""
    pa = _pa()
    acesso = acesso or pa.acesso
    ler = ler or ler_anuncios
    fora, falhou_baixa = [], False
    creds = {}
    for alvo, de, para in itens:
        conta = alvo["conta"]
        if para > de and falhou_baixa:
            fora.append((alvo, de, para, False, "não aumentei: uma diminuição antes falhou"))
            continue
        if conta not in creds:
            creds[conta] = acesso(conta)
        cred, erro = creds[conta]
        if erro:
            okk, msg = False, f"sem acesso ({erro})"
        else:
            try:
                info = (ler(conta, cred, [alvo], req, chamar) or {}).get(chave(alvo)) or {}
                okk, msg = mudar_cota(conta, cred, alvo, para, info, req, escrever, chamar)
            except Exception as e:
                okk, msg = False, f"{type(e).__name__}: {str(e)[:160]}"
        if not okk and para < de:
            falhou_baixa = True
        fora.append((alvo, de, para, okk, msg))
    return fora


def plano_inicial(escolhidos, cotas):
    """[(alvo, de, para)] de um grupo novo: o estoque de agora → a cota.
    Também os que ficam com 0 (saem do ar). Diminui primeiro. Pura."""
    por = {chave(a): a for a in escolhidos}
    no_grupo = {}
    for a in escolhidos:
        no_grupo.setdefault((a["conta"], _txt(a["item"])), []).append(_txt(a.get("variacao")))
    atual = {chave(a): _int(a.get("estoque")) for a in escolhidos}
    alvo = {chave(a): _int(cotas.get(chave(a), 0)) for a in escolhidos}
    plano = []
    for k, de, para in movimentos(atual, alvo):
        a = {**por[k], "_variacoes_do_grupo": no_grupo[(k[0], k[1])]}
        plano.append((a, de, para))
    # O anúncio que já tem a cota mas está fora do ar também precisa ser religado.
    for k, a in por.items():
        if alvo[k] > 0 and atual[k] == alvo[k] and not _ativo(a):
            plano.append(({**a, "_variacoes_do_grupo": no_grupo[(k[0], k[1])]}, atual[k], alvo[k]))
    return plano


def _ativo(a):
    return _txt(a.get("status")) in ("active", "NORMAL")


def aplicar(grupo, produto, fisico, escolhidos, cotas, quem, agora, teste=False,
            executar=None, anotar=None, anotar_e=None):
    """Põe as cotas e grava o grupo (teste: só o primeiro anúncio com cota,
    e o grupo NÃO é gravado — o log guarda o teste). Devolve os resultados."""
    executar = executar or executar_cotas
    anotar = anotar or anotar_log
    anotar_e = anotar_e or anotar_estado
    plano = plano_inicial(escolhidos, cotas)
    if teste:
        plano = [p for p in plano if p[2] > 0][:1]
    res = executar(plano)
    acao = TESTE if teste else COTA
    anotar([linha_log(agora, grupo, produto, chave(a), acao, de=de, para=para,
                      resultado=("ok · " if okk else "FALHOU · ") + msg, quem=quem)
            for a, de, para, okk, msg in res])
    if not teste:
        # O que falhou entra no grupo com a cota que FICOU (o estoque lido):
        # a soma real é a que a rotina confere — nunca a que eu queria.
        cot = dict(cotas)
        for a, de, _p, okk, _m in res:
            if not okk:
                cot[chave(a)] = de
        anotar_e(linhas_do_grupo(grupo, produto, fisico, escolhidos, cot, quem, agora))
    return res


def ajustar(linhas, log, novo_fisico, quem, agora, acesso=None, ler=None, executar=None,
            gravar=None, anotar=None):
    """«Ajustar físico»: o físico novo, e a divisão REFEITA agora (é a ação
    humana que tira o grupo do «mudou fora» — e religa o que acabou).
    Lê o estoque de agora; o restante = físico novo − vendido."""
    pa = _pa()
    acesso = acesso or pa.acesso
    ler = ler or ler_anuncios
    executar = executar or executar_cotas
    g, prod = _txt(linhas[0].get("grupo")), _txt(linhas[0].get("produto"))
    vend = vendido_por_anuncio(log, g)
    base = [{**l, "fisico_inicial": int(novo_fisico)} for l in linhas]
    atual, info = {}, {}
    for conta in sorted({chave(l)[0] for l in base}):
        cred, erro = acesso(conta)
        if erro:
            raise RuntimeError(f"{conta.upper()}: sem acesso ({erro})")
        lidos = ler(conta, cred, [l for l in base if chave(l)[0] == conta]) or {}
        info.update(lidos)
        atual.update({k: v.get("estoque") for k, v in lidos.items()})
    if any(atual.get(chave(l)) is None for l in base):
        raise RuntimeError("não consegui ler o estoque de todos os anúncios — nada mexido")
    alvo = alvo_da_rodada(base, vend)
    no_grupo = {}
    for l in base:
        no_grupo.setdefault((chave(l)[0], chave(l)[1]), []).append(chave(l)[2])
    por = {chave(l): {**l, "_variacoes_do_grupo": no_grupo[(chave(l)[0], chave(l)[1])]} for l in base}
    plano = [(por[k], de, para) for k, de, para in movimentos(atual, alvo)]
    plano += [(por[k], q, q) for k, q in alvo.items()
              if q > 0 and atual[k] == q and _txt((info.get(k) or {}).get("status")) not in ("active", "NORMAL")]
    res = executar(plano)
    novo = [linha_log(agora, g, prod, ("", "", ""), FISICO, de=_int(linhas[0].get("fisico_inicial")),
                      para=int(novo_fisico), resultado=f"restante {restante(novo_fisico, vend)}", quem=quem)]
    novo += [linha_log(agora, g, prod, chave(a), COTA if okk else FALHOU, de=de, para=para,
                       resultado=("ok · " if okk else "FALHOU · ") + msg, quem=quem)
             for a, de, para, okk, msg in res]
    feito = {chave(a): para for a, _de, para, okk, _m in res if okk}
    mud = []
    for l in linhas:
        k = chave(l)
        mud += [(l["_linha"], "fisico_inicial", int(novo_fisico)), (l["_linha"], "aviso", ""),
                (l["_linha"], "status", ACOMPANHANDO),
                (l["_linha"], "cota", feito.get(k, atual[k])),
                (l["_linha"], "base_vendido", vend.get(k, 0)),
                (l["_linha"], "conferido_em", agora.strftime(FORMATO))]
    (anotar or anotar_log)(novo)
    (gravar or gravar_estado)(mud)
    return res


def encerrar(linhas, quem, agora, gravar=None, anotar=None):
    """«Encerrar»: o grupo sai do controle (os anúncios ficam como estão, e
    voltam às outras rotinas, inclusive a reativação programada)."""
    g, prod = _txt(linhas[0].get("grupo")), _txt(linhas[0].get("produto"))
    (anotar or anotar_log)([linha_log(agora, g, prod, ("", "", ""), ENCERROU, quem=quem)])
    (gravar or gravar_estado)([(l["_linha"], "status", ENCERRADO) for l in linhas])


def disparar(funcao, *args, **kw):
    """Roda `funcao` em segundo plano (aplicar, ajustar): a tela acompanha
    por `aplicando()`. False se já há uma rodando."""
    with _TRAVA:
        if _APLICANDO.get("rodando"):
            return False
        _APLICANDO.clear()
        _APLICANDO.update({"rodando": True, "resultados": [], "teste": kw.get("teste", False),
                           "nome": getattr(funcao, "__name__", "")})

    def _rodar():
        try:
            res, erro = funcao(*args, **kw), ""
        except Exception as e:
            res, erro = [], f"{type(e).__name__}: {str(e)[:200]}"
        with _TRAVA:
            _APLICANDO.update({"rodando": False, "resultados": res, "erro": erro})
    threading.Thread(target=_rodar, daemon=True).start()
    return True


def _data(txt):
    try:
        import placar_core as _pc
        return datetime.strptime(_txt(txt), FORMATO).replace(tzinfo=_pc.FUSO)
    except (TypeError, ValueError):
        return None


def ler_pedidos_do_grupo(conta, cred, linhas, desde, ate, uid=None, req=None, chamar=None):
    pa = _pa()
    itens = sorted({_txt(l.get("item")) for l in linhas})
    if conta.startswith("ml"):
        return pedidos_ml(conta, cred, (uid or pa._uid)(conta), itens, desde, ate,
                          req or pa.req_de_fundo(conta))
    import shopee_api as _sp
    return pedidos_shopee(conta, cred, desde, ate, chamar or _sp.chamar, itens=itens)


def rodada_do_grupo(linhas, log, agora, acesso, ler_pedidos, ler, executar, novo_log):
    """Uma rodada de UM grupo: pedidos novos → estoque de agora → decisão
    → execução. Devolve as mudanças do estado [(linha, coluna, valor)] e
    acrescenta ao `novo_log`. Tudo injetável (o teste usa a cadeia inteira)."""
    g, prod = _txt(linhas[0].get("grupo")), _txt(linhas[0].get("produto"))
    inicio = _data(linhas[0].get("quando"))
    conf = [d for d in (_data(l.get("conferido_em")) for l in linhas) if d]
    desde = (min(conf) if conf else inicio or agora) - timedelta(minutes=MARGEM_MIN)
    mud = []
    conhecidos = pedidos_no_log(log, g)
    por_conta = {}
    for l in linhas:
        por_conta.setdefault(chave(l)[0], []).append(l)
    creds, atual = {}, {}
    for conta, ls in por_conta.items():
        cred, erro = acesso(conta)
        creds[conta] = (cred, erro)
        if erro:
            continue
        no_grupo = {chave(l) for l in ls}
        inteiros = {(k[0], k[1]) for k in no_grupo if not k[2]}
        for acao, p in novos_eventos([p for p in ler_pedidos(conta, cred, ls, desde, agora)
                                      if (p["conta"], p["item"], p["variacao"]) in no_grupo
                                      or (p["conta"], p["item"]) in inteiros],
                                     conhecidos, inicio):
            k = (p["conta"], p["item"], p["variacao"])
            if k not in no_grupo:
                k = (p["conta"], p["item"], "")
            novo_log.append(linha_log(agora, g, prod, k, acao, pedido=p["pedido"], qtd=p["qtd"]))
        atual.update({k: v.get("estoque") for k, v in (ler(conta, cred, ls) or {}).items()})
    todo_log = list(log) + [dict(zip(COLUNAS_LOG, x)) for x in novo_log]
    if any(creds[c][1] for c in creds):
        for l in linhas:
            mud.append((l["_linha"], "conferido_em", _txt(l.get("conferido_em"))))
        return [m for m in mud if m[2]], "sem acesso a uma das contas — nada mexido"
    d = decidir(linhas, todo_log, atual)
    for l, q, esp in d["fora"]:
        msg = texto_fora(l, q, esp)
        mud.append((l["_linha"], "aviso", msg))
        novo_log.append(linha_log(agora, g, prod, chave(l), FORA, de=esp, para=q, resultado=msg))
    for l, q, esp in d["marcar"]:
        mud.append((l["_linha"], "aviso", f"{DIVERGIU} {agora.strftime(FORMATO)}: {q} (esperado {esp})"))
    for l in d["limpar"]:
        mud.append((l["_linha"], "aviso", ""))
    if d["acao"] == "acabou" and status_do_grupo(linhas) != ACABOU:
        plano = [(l, _int(atual.get(chave(l))), 0) for l in linhas]
        res = executar(plano)
        for a, de, _p, okk, msg in res:
            novo_log.append(linha_log(agora, g, prod, chave(a), SAIU, de=de, para=0,
                                      resultado=("ok · " if okk else "FALHOU · ") + msg))
            if okk:
                mud.append((a["_linha"], "cota", 0))
        if all(r[3] for r in res):
            mud += [(l["_linha"], "status", ACABOU) for l in linhas]
    elif d["acao"] == "remanejar":
        por = {chave(l): l for l in linhas}
        res = executar([(por[k], de, para) for k, de, para in d["movs"]])
        baixas = [a for a, de, para, okk, _m in res if okk and para < de]
        for a, de, para, okk, msg in res:
            novo_log.append(linha_log(agora, g, prod, chave(a), REMANEJOU if okk else FALHOU,
                                      de=_nome(baixas[0]) if (okk and para > de and baixas) else de,
                                      para=_nome(a) if (okk and para > de) else para,
                                      resultado=msg))
            if okk:
                mud.append((a["_linha"], "cota", para))
                mud.append((a["_linha"], "base_vendido", d["vendido"].get(chave(a), 0)))
    if d["acao"] in ("nada", "remanejar"):
        # Cota que não mudou também ganha a base de agora: o «esperado»
        # da próxima rodada começa do estoque conferido.
        for l in linhas:
            if not any(m[0] == l["_linha"] and m[1] == "cota" for m in mud):
                q = atual.get(chave(l))
                if q is not None:
                    mud.append((l["_linha"], "cota", q))
                    mud.append((l["_linha"], "base_vendido", d["vendido"].get(chave(l), 0)))
    mud += [(l["_linha"], "conferido_em", agora.strftime(FORMATO)) for l in linhas]
    return mud, d["acao"]


def rodar(agora, log, simular=False, ler_e=None, ler_l=None, acesso=None, ler_pedidos=None,
          ler=None, executar=None, gravar=None, anotar=None):
    """A rodada de 15 min (Fim de Expediente): só os grupos acompanhando."""
    pa = _pa()
    try:
        estado = (ler_e or ler_estado)()
    except Exception as e:
        log(f"Pouco estoque: não li o estado ({type(e).__name__}).")
        return 0
    gs = {g: ls for g, ls in grupos(estado).items() if status_do_grupo(ls) == ACOMPANHANDO}
    if not gs:
        return 0
    if simular:
        log(f"Pouco estoque: [simulado] {len(gs)} grupo(s) acompanhando.")
        return 0
    try:
        historico = (ler_l or ler_log)()
    except Exception as e:
        log(f"Pouco estoque: não li o log ({type(e).__name__}) — sem ele não sei o vendido.")
        return 0
    acesso = acesso or pa.acesso
    ler_pedidos = ler_pedidos or ler_pedidos_do_grupo
    ler = ler or ler_anuncios
    executar = executar or executar_cotas
    feitos = 0
    for g, ls in gs.items():
        novo = []
        try:
            mud, acao = rodada_do_grupo(ls, historico, agora, acesso, ler_pedidos, ler, executar, novo)
        except Exception as e:
            log(f"Pouco estoque {g}: caiu ({type(e).__name__}: {str(e)[:120]}).")
            continue
        try:
            (anotar or anotar_log)(novo)
            (gravar or gravar_estado)(mud)
        except Exception as e:
            log(f"Pouco estoque {g}: mexi, mas não anotei ({type(e).__name__}) — CONFIRA na tela.")
            continue
        historico = list(historico) + [dict(zip(COLUNAS_LOG, x)) for x in novo]
        feitos += 1
        log(f"Pouco estoque {g} ({ls[0].get('produto')}): {acao}.")
    return feitos


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import timezone
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    fz = timezone(timedelta(hours=-3))
    T0 = datetime(2026, 12, 21, 10, 0, tzinfo=fz)

    # Critério e ranking.
    ok("critério: 30d, senão 60d, senão total",
       criterio(3, 5, 90) == (3, "30d") and criterio(0, 5, 90) == (5, "60d")
       and criterio(0, 0, 90) == (90, "total") and criterio(0, 0, None) == (0, "total"))
    A = {"conta": "ml2", "item": "MLB1", "variacao": "", "vendas_ref": 2, "criterio": "30d"}
    B = {"conta": "shp1", "item": "22", "variacao": "7", "vendas_ref": 9, "criterio": "60d"}
    C = {"conta": "ml3", "item": "MLB3", "variacao": "", "vendas_ref": 500, "criterio": "total"}
    F = {"conta": "ml1", "item": "MLB9", "variacao": "", "vendas_ref": 999, "criterio": "30d",
         "full": True}
    r = ranquear([dict(x) for x in (C, B, A, F)])
    ok("ranking: 30d vence 60d vence total; Full fora", [x["item"] for x in r] == ["MLB1", "22", "MLB3"])
    ok("ranking: venda no grupo passa na frente",
       [x["item"] for x in ranquear([dict(A), {**C, "vendido_grupo": 1}])] == ["MLB3", "MLB1"])

    # SUGERIR (adendo do dono, 21/12): quem decide é o Studio — proporcional
    # ao peso, maior resto, parte < 1 fica fora; soma == físico sempre.
    def _an(i, v, crit="30d", **k):
        return {"conta": "ml1" if i % 2 else "shp1", "item": f"I{i}", "variacao": "",
                "vendas_ref": v, "criterio": crit, **k}
    seis = [_an(1, 14), _an(2, 4), _an(3, 2), _an(4, 0), _an(5, 9, "60d"), _an(6, 300, "total")]
    s7 = sugerir(7, seis)
    ok("7 un. / 6 anúncios: 5+2 nos que vendem em 30d, os outros fora (soma 7)",
       [s7[chave(a)] for a in seis] == [5, 2, 0, 0, 0, 0] and sum(s7.values()) == 7)
    iguais = [_an(i, 1) for i in range(1, 7)]
    s2 = sugerir(2, iguais)
    _top2 = {chave(a) for a in ranquear([dict(x) for x in iguais])[:2]}
    ok("2 un. / 6 anúncios iguais: 1 para os 2 primeiros do ranking (soma 2)",
       sum(s2.values()) == 2 and {k for k, q in s2.items() if q} == _top2 and max(s2.values()) == 1)
    ok("concentra tudo no que vende muito mais", sugerir(7, [_an(1, 30), _an(2, 1)])
       == {("ml1", "I1", ""): 7, ("shp1", "I2", ""): 0})
    ok("Full nunca entra", sugerir(3, [A, F]) == {("ml2", "MLB1", ""): 3})
    ok("ninguém vendeu nada: partes iguais", sorted(sugerir(3, [_an(i, 0, "total") for i in (1, 2, 3)]).values()) == [1, 1, 1])
    ok("sugerir 0: ninguém no ar", sum(sugerir(0, [A, B]).values()) == 0)
    ok("o critério mais forte manda: 30d vence o total de anos",
       sugerir(4, [A, C]) == {("ml2", "MLB1", ""): 4, ("ml3", "MLB3", ""): 0})
    # A SOMA NUNCA PASSA DO RESTANTE EM NENHUMA PASSADA: de cada divisão para
    # a seguinte (uma venda por vez), aplicando os movimentos na ordem.
    _max = 0
    for _cj in (seis, iguais):
        for _f in (7, 2):
            _at = {k: 0 for k in sugerir(_f, _cj)}
            for _r in range(_f, -1, -1):
                _alvo = sugerir(_r, _cj)
                _soma = sum(_at.values())
                for _k, _de, _para in movimentos(_at, _alvo):
                    _soma += _para - _de
                    _max = max(_max, _soma - max(_r, sum(_at.values())))
                _at = _alvo
    ok("a soma nunca passa do restante no meio do caminho (7 e 2 un., 6 anúncios)", _max <= 0)
    _pq = porque(seis, s7, 7)
    ok("o porquê: «vende 70% do grupo (30d) → 5 de 7» e «fica fora»",
       _pq[chave(seis[0])] == "vende 70% do grupo (30d) → 5 de 7" and "fica fora" in _pq[chave(seis[3])])

    # Movimentos: diminui antes de aumentar.
    mv = movimentos({"a": 1, "b": 0, "c": 1}, {"a": 0, "b": 1, "c": 1})
    ok("movimentos: o que diminui vem antes", mv == [("a", 1, 0), ("b", 0, 1)])

    # Pedidos → log → vendido (a cadeia: novos_eventos → linha_log → pedidos_no_log).
    grupo = "PE-1"
    k1 = ("ml2", "MLB1", "")
    ped = {"conta": "ml2", "pedido": "200", "item": "MLB1", "variacao": "", "qtd": 1,
           "cancelado": False, "criado": T0 + timedelta(minutes=5)}
    velho = {**ped, "pedido": "100", "criado": T0 - timedelta(days=1)}
    ev = novos_eventos([ped, velho], {}, T0)
    ok("venda nova conta; venda de antes do grupo não", [e[1]["pedido"] for e in ev] == ["200"]
       and [e[0] for e in ev] == [VENDA])
    LOG = [dict(zip(COLUNAS_LOG, linha_log(T0, grupo, "Gato", k1, a, pedido=p["pedido"], qtd=p["qtd"])))
           for a, p in ev]
    ok("vendido pelo log", vendido_por_anuncio(LOG, grupo) == {k1: 1})
    ok("mesma venda relida não conta duas vezes",
       novos_eventos([ped], pedidos_no_log(LOG, grupo), T0) == [])
    ev2 = novos_eventos([{**ped, "cancelado": True}], pedidos_no_log(LOG, grupo), T0)
    LOG2 = LOG + [dict(zip(COLUNAS_LOG, linha_log(T0, grupo, "Gato", k1, a, pedido=p["pedido"])))
                  for a, p in ev2]
    ok("cancelamento devolve a unidade", vendido_por_anuncio(LOG2, grupo) == {}
       and [e[0] for e in ev2] == [CANCELOU])
    ok("o log grava a hora no FORMATO e ela volta", LOG[0]["quando"] == T0.strftime(FORMATO)
       and _data(LOG[0]["quando"]).replace(tzinfo=None) == T0.replace(tzinfo=None))
    ok("venda que nasce cancelada não conta",
       novos_eventos([{**ped, "pedido": "300", "cancelado": True}], {}, T0) == [])

    # Sob controle: a reativação programada não pega anúncio de grupo ativo.
    ESTADO = [dict(zip(COLUNAS, l)) for l in
              linhas_do_grupo("PE-1", "Gato", 2, [{**A, "estoque": 100, "status": "paused"},
                                                  {**B, "estoque": 50, "status": "NORMAL"}],
                              {k1: 1, ("shp1", "22", "7"): 1}, "Léo", T0)]
    ok("linhas do grupo: chaves e cotas", [chave(r) for r in ESTADO] == [k1, ("shp1", "22", "7")]
       and [r["cota"] for r in ESTADO] == [1, 1] and ESTADO[0]["estoque_antes"] == 100)
    ctrl = sob_controle(ESTADO)
    ok("sob controle: variação, anúncio inteiro e o anúncio da variação",
       fora_do_controle({"conta": "ml2", "item": 1 and "MLB1", "variacao": ""}, ctrl)
       and fora_do_controle({"conta": "shp1", "item": 22, "variacao": 7}, ctrl)
       and fora_do_controle({"conta": "shp1", "item": "22", "variacao": ""}, ctrl)
       and not fora_do_controle({"conta": "shp1", "item": "22", "variacao": "8"}, ctrl)
       and not fora_do_controle({"conta": "ml2", "item": "MLB2", "variacao": ""}, ctrl))
    _regs = [{"conta": "ml2", "item": "MLB1", "variacao": ""}, {"conta": "ml4", "item": "MLB5", "variacao": ""}]
    ok("tirar controlados: o do grupo sai, o resto fica",
       tirar_controlados(_regs, ESTADO) == ([_regs[1]], 1))
    ok("encerrado sai do controle",
       sob_controle([{**r, "status": ENCERRADO} for r in ESTADO]) == set())

    # Variação fora do grupo com estoque: religar recusa.
    ok("variações soltas", variacoes_soltas({"7": 1, "8": 100, "9": 0}, {"7"}) == [("8", 100)])

    # A CADEIA INTEIRA (Forma 7): aplicar → venda → rodada remaneja → venda →
    # acabou → todos saem. Plataforma de mentira, que muda de estoque e status.
    class Plat:
        def __init__(self, est):
            self.est = dict(est)          # chave -> (estoque, status)
            self.chamadas = []

        def ler(self, conta, cred, alvos, req=None, chamar=None):
            return {chave(a): {"estoque": self.est[chave(a)][0], "status": self.est[chave(a)][1],
                               "full": False, "modelos": {}} for a in alvos}

        def executar(self, itens):
            fora = []
            for a, de, para in itens:
                k = chave(a)
                st_ = ("active" if k[0].startswith("ml") else "NORMAL") if para > 0 else (
                    "paused" if k[0].startswith("ml") else "UNLIST")
                self.est[k] = (para, st_ if not k[2] else self.est[k][1])
                self.chamadas.append((k, de, para))
                fora.append((a, de, para, True, f"estoque {para}"))
            return fora

        def vender(self, k, n=1):
            q, s = self.est[k]
            self.est[k] = (q - n, s)

    kA, kB, kC = ("ml2", "MLB1", ""), ("shp1", "22", "7"), ("ml3", "MLB3", "")
    plat = Plat({kA: (100, "paused"), kB: (50, "NORMAL"), kC: (0, "paused")})
    esc = [{**A, "vendas_ref": 1, "estoque": 100, "status": "paused", "titulo": "Porta 2 Relógio + Jóias"},
           {**B, "vendas_ref": 1, "criterio": "30d", "estoque": 50, "status": "NORMAL",
            "titulo": "Porta 2 Relógio + Jóias"},
           {**C, "estoque": 0, "status": "paused", "titulo": "Porta 2 Relógio + Jóias"}]
    cot = sugerir(2, esc)                                   # MLB1 e 22 (30d, 1 cada)
    est_g, log_g = [], []
    aplicar("PE-2", "Porta 2 Relógio + Jóias", 2, esc, cot, "Léo", T0,
            executar=plat.executar, anotar=log_g.extend, anotar_e=est_g.extend)
    ok("aplicar: as cotas na plataforma (soma 2) e o fictício guardado",
       plat.est[kA][0] == 1 and plat.est[kB][0] == 1 and plat.est[kC][0] == 0
       and [r[COLUNAS.index("estoque_antes")] for r in est_g] == [100, 50, 0])
    ok("aplicar: o log diz «Cota posta»", {x[COLUNAS_LOG.index("acao")] for x in log_g} == {COTA}
       and status_do_grupo([dict(zip(COLUNAS, l)) for l in est_g]) == ACOMPANHANDO)
    ok("aplicar: diminuiu antes de aumentar",
       [c[2] < c[1] for c in plat.chamadas] == sorted([c[2] < c[1] for c in plat.chamadas], reverse=True))
    ok("aplicar: o anúncio fora do ar com a cota certa também é religado",
       any(c[0] == kA for c in plat.chamadas) and plat.est[kA][1] == "active")
    estado = [dict(zip(COLUNAS, l)) for l in est_g]
    log = [dict(zip(COLUNAS_LOG, l)) for l in log_g]
    pedidos = []

    def ler_ped(conta, cred, ls, desde, ate):
        return [p for p in pedidos if p["conta"] == conta]

    def rodada(t):
        novo = []
        gs = grupos(estado)
        mud, acao = rodada_do_grupo(gs["PE-2"], log, t, lambda c: ("tok", ""), ler_ped,
                                    plat.ler, plat.executar, novo)
        log.extend(dict(zip(COLUNAS_LOG, x)) for x in novo)
        for l, c, v in mud:
            estado[l - 2][c] = v
        return acao

    ok("rodada sem venda: nada", rodada(T0 + timedelta(minutes=15)) == "nada")
    # Vende 1 no 22 (Shopee): restante 1. O 22 vendeu no grupo → passa à frente,
    # mas está com 0; o MLB1 tem 1 → remaneja MLB1 → 22.
    plat.vender(kB)
    pedidos.append({"conta": "shp1", "pedido": "SN1", "item": "22", "variacao": "7", "qtd": 1,
                    "cancelado": False, "criado": T0 + timedelta(minutes=20)})
    ok("venda: remaneja para quem vendeu", rodada(T0 + timedelta(minutes=30)) == "remanejar"
       and plat.est[kA][0] == 0 and plat.est[kB][0] == 1)
    ok("venda: a soma nas plataformas = restante",
       sum(v[0] for v in plat.est.values()) == 1)
    ok("situação: Remanejado A → B",
       situacao(grupos(estado)["PE-2"], log) == "Remanejado: ML2 MLB1 → Shopee 1 22/7; ML2 MLB1 desativado"
       and plat.est[kA][1] == "paused")
    ok("rodada seguinte: nada (a base acompanhou)", rodada(T0 + timedelta(minutes=45)) == "nada")
    # Cancelamento devolve: a Shopee devolve o estoque e o restante volta a 2.
    pedidos[0] = {**pedidos[0], "cancelado": True}
    plat.vender(kB, -1)
    ac = rodada(T0 + timedelta(minutes=60))
    ok("cancelamento: devolve e redivide (soma 2)",
       ac == "remanejar" and sum(v[0] for v in plat.est.values()) == 2)
    # Vende as 2: acabou → todos saem do ar.
    for k, sn in ((kA, "P2"), (kB, "SN2")):
        if plat.est[k][0] > 0:
            plat.vender(k)
            pedidos.append({"conta": k[0], "pedido": sn, "item": k[1], "variacao": k[2], "qtd": 1,
                            "cancelado": False, "criado": T0 + timedelta(minutes=70)})
    plat.vender(kC, 0)
    ok("acabou: restante 0 → todos saem", rodada(T0 + timedelta(minutes=75)) == "acabou"
       and all(r["status"] == ACABOU for r in estado)
       and plat.est[kA][1] == "paused" and plat.est[kC][1] == "paused")
    ok("acabou: resumo", resumo_grupo(grupos(estado)["PE-2"], log)["restante"] == 0
       and situacao(grupos(estado)["PE-2"], log).startswith("Acabou"))

    # MUDOU FORA DO STUDIO: estoque acima da cota → aviso, e não briga.
    plat2 = Plat({kA: (1, "active"), kB: (1, "NORMAL")})
    est2 = [dict(zip(COLUNAS, l)) for l in linhas_do_grupo("PE-3", "Gato", 2,
            [{**A, "estoque": 100}, {**B, "estoque": 50}], {kA: 1, kB: 1}, "Léo", T0)]
    log2 = []
    plat2.est[kA] = (100, "active")                       # alguém pôs 100 na Central
    novo = []
    mud, acao = rodada_do_grupo(grupos(est2)["PE-3"], log2, T0 + timedelta(minutes=15),
                                lambda c: ("tok", ""), lambda *a: [], plat2.ler, plat2.executar, novo)
    ok("divergência na 1ª rodada: marca e espera, sem mexer",
       acao == "esperar" and plat2.chamadas == []
       and any(c == "aviso" and str(v).startswith(DIVERGIU) for _l, c, v in mud) and novo == [])
    for l, c, v in mud:
        est2[l - 2][c] = v
    novo = []
    mud, acao = rodada_do_grupo(grupos(est2)["PE-3"], log2, T0 + timedelta(minutes=20),
                                lambda c: ("tok", ""), lambda *a: [], plat2.ler, plat2.executar, novo)
    ok("estoque acima na 2ª seguida: ESTOQUE VOLTOU no aviso e no log, sem mexer",
       acao == "fora" and plat2.chamadas == []
       and any(c == "aviso" and str(v).startswith(FORA) for _l, c, v in mud)
       and any(x[COLUNAS_LOG.index("acao")] == FORA for x in novo))
    for l, c, v in mud:
        est2[l - 2][c] = v
    _n2 = []
    ok("depois do aviso: continua sem brigar (não repete o aviso)",
       rodada_do_grupo(grupos(est2)["PE-3"], log2, T0 + timedelta(minutes=30), lambda c: ("tok", ""),
                       lambda *a: [], plat2.ler, plat2.executar, _n2)[1] == "fora"
       and plat2.chamadas == [] and _n2 == [])

    # AJUSTAR FÍSICO tira do «mudou fora» e refaz a divisão com o estoque de agora.
    _g2, _l2 = [], []
    for l, c, v in mud:
        est2[l - 2][c] = v
    ajustar(grupos(est2)["PE-3"], log2, 3, "Léo", T0 + timedelta(hours=1), acesso=lambda c: ("tok", ""),
            ler=plat2.ler, executar=plat2.executar, gravar=_g2.extend, anotar=_l2.extend)
    ok("ajustar físico: soma = físico novo, aviso limpo, acompanhando",
       sum(v[0] for v in plat2.est.values()) == 3
       and ("aviso" in {c for _l, c, _v in _g2}) and all(v == "" for _l, c, v in _g2 if c == "aviso")
       and any(x[COLUNAS_LOG.index("acao")] == FISICO for x in _l2))
    _g3 = []
    encerrar(grupos(est2)["PE-3"], "Léo", T0, gravar=_g3.extend, anotar=[].extend)
    ok("encerrar: status encerrado em todas as linhas", {v for _l, c, v in _g3} == {ENCERRADO}
       and len(_g3) == 2)

    # Leitura no meio de uma venda: não remaneja nesta rodada.
    plat3 = Plat({kA: (1, "active"), kB: (1, "NORMAL")})
    est3 = [dict(zip(COLUNAS, l)) for l in linhas_do_grupo("PE-4", "Gato", 2,
            [{**A, "estoque": 1, "status": "active"}, {**B, "estoque": 1, "status": "NORMAL"}],
            {kA: 1, kB: 1}, "Léo", T0)]
    plat3.vender(kA)                                     # vendeu, e o pedido ainda não apareceu
    ok("venda ainda sem pedido: espera (não põe de volta)",
       rodada_do_grupo(grupos(est3)["PE-4"], [], T0 + timedelta(minutes=15), lambda c: ("tok", ""),
                       lambda *a: [], plat3.ler, plat3.executar, [])[1] == "esperar"
       and plat3.chamadas == [])

    _n3 = []
    m3, _a3 = rodada_do_grupo(grupos(est3)["PE-4"], [], T0 + timedelta(minutes=15), lambda c: ("tok", ""),
                              lambda *a: [], plat3.ler, plat3.executar, _n3)
    for l, c, v in m3:
        est3[l - 2][c] = v
    _p3 = [{"conta": "ml2", "pedido": "77", "item": "MLB1", "variacao": "", "qtd": 1,
            "cancelado": False, "criado": T0 + timedelta(minutes=14)}]
    _log3 = []
    m3, a3 = rodada_do_grupo(grupos(est3)["PE-4"], _log3, T0 + timedelta(minutes=30),
                             lambda c: ("tok", ""), lambda conta, *a: [p for p in _p3 if p["conta"] == conta],
                             plat3.ler, plat3.executar, _n3)
    ok("o pedido apareceu na rodada seguinte: limpa a marca e remaneja (não vira aviso)",
       a3 == "remanejar" and any(c == "aviso" and v == "" for _l, c, v in m3)
       and not any(x[COLUNAS_LOG.index("acao")] == FORA for x in _n3))

    # Sem acesso a uma conta: nada mexido.
    ok("sem acesso: nada mexido",
       "sem acesso" in rodada_do_grupo(grupos(est3)["PE-4"], [], T0, lambda c: ("", "token vencido"),
                                       lambda *a: [], plat3.ler, plat3.executar, [])[1])

    # Diminuição que falha: não aumenta (a soma passaria do físico).
    def _ac(c):
        return ("tok", "")

    def _ler_x(conta, cred, alvos, req=None, chamar=None):
        return {chave(a): {"status": "active", "modelos": {}} for a in alvos}
    _ord = []

    def _mudar_falha(conta, cred, alvo, qtd, info, req=None, escrever=None, chamar=None):
        _ord.append(alvo["item"])
        return (False, "recusou") if qtd == 0 else (True, "ok")
    _orig = mudar_cota
    mudar_cota = _mudar_falha
    rx = executar_cotas([({"conta": "ml2", "item": "X"}, 1, 0), ({"conta": "ml3", "item": "Y"}, 0, 1)],
                        acesso=_ac, ler=_ler_x)
    mudar_cota = _orig
    ok("diminuição falhou: o aumento não acontece", _ord == ["X"] and not rx[1][3])

    # mudar_cota: Full recusa; religar com variação solta com estoque recusa.
    ok("mudar_cota: Full não é mexido",
       mudar_cota("ml2", "tok", {"item": "MLB1"}, 1, {"full": True}) == (False, FULL))
    _pa_ = _pa()
    _o = (_pa_.mudar_estoque_variacao, _pa_.mudar_ml)
    _chamou = []
    _pa_.mudar_estoque_variacao = lambda *a: (True, "variação 7 voltou a 1")
    _pa_.mudar_ml = lambda *a: (_chamou.append(a), (True, "reativado"))[1]
    r1 = mudar_cota("ml2", "tok", {"item": "MLB1", "variacao": "7"}, 1,
                    {"status": "paused", "modelos": {"7": 0, "8": 100}}, req=lambda *a: (None, ""))
    r2 = mudar_cota("ml2", "tok", {"item": "MLB1", "variacao": "7", "_variacoes_do_grupo": ["7", "8"]}, 1,
                    {"status": "paused", "modelos": {"7": 0, "8": 0}}, req=lambda *a: (None, ""))
    _pa_.mudar_estoque_variacao, _pa_.mudar_ml = _o
    # NUNCA «ATIVO COM 0» (adendo, 21/12): a última variação com estoque que
    # zera tira o anúncio do ar; com uma irmã vendendo, só zera.
    _ch2 = []
    _o2 = (_pa_.mudar_estoque_variacao, _pa_.mudar_ml, _pa_.mudar_estoque_shopee, _pa_.mudar_shopee)
    _pa_.mudar_estoque_variacao = lambda *a: (True, "variação zerada")
    _pa_.mudar_ml = lambda c, t, i, st_, r: (_ch2.append(("ml", st_)), (True, st_))[1]
    _pa_.mudar_estoque_shopee = lambda *a: (True, "variação zerada")
    _pa_.mudar_shopee = lambda cred, its, tirar, esc: (_ch2.append(("shp", tirar)), [(its[0], True, "pausado")])[1]
    _z1 = mudar_cota("ml2", "tok", {"item": "MLB1", "variacao": "7"}, 0,
                     {"status": "active", "modelos": {"7": 1, "8": 0}}, req=lambda *a: (None, ""))
    _z2 = mudar_cota("ml2", "tok", {"item": "MLB1", "variacao": "7"}, 0,
                     {"status": "active", "modelos": {"7": 1, "8": 2}}, req=lambda *a: (None, ""))
    _z3 = mudar_cota("shp1", {}, {"item": "22", "variacao": "7"}, 0,
                     {"status": "NORMAL", "modelos": {"7": 1, "8": 0}}, escrever=lambda *a: ({}, ""),
                     chamar=lambda *a: ({}, ""))
    _z4 = mudar_cota("ml2", "tok", {"item": "MLB2"}, 0, {"status": "active"},
                     req=lambda m, c, t, cam, p=None, corpo=None: (
                         ([{"code": 200, "body": {"id": "MLB2", "available_quantity": 0}}], "")
                         if m == "GET" else ({}, "")))
    (_pa_.mudar_estoque_variacao, _pa_.mudar_ml, _pa_.mudar_estoque_shopee, _pa_.mudar_shopee) = _o2
    ok("cota 0 nunca fica ativa: pausa no ML, UNLIST na Shopee, anúncio inteiro pausa",
       _ch2 == [("ml", "paused"), ("shp", True), ("ml", "paused")] and _z1[0] and _z2[0] and _z3[0] and _z4[0])
    ok("religar recusa com variação fora do grupo em estoque; aceita sem ela",
       not r1[0] and "NÃO religuei" in r1[1] and r2[0] and len(_chamou) == 1)

    # Pedidos do ML: só o anúncio pedido entra, mesmo que o filtro não valha.
    def _req_ml(met, conta, tok, cam, params=None, corpo=None):
        return {"results": [{"id": 1, "status": "paid", "date_created": "2026-12-21T10:00:00.000-03:00",
                             "order_items": [{"item": {"id": "MLB1", "variation_id": None}, "quantity": 2}]},
                            {"id": 2, "status": "cancelled", "date_created": "2026-12-21T10:00:00.000-03:00",
                             "order_items": [{"item": {"id": "MLBOUTRO"}, "quantity": 5}]}],
                "paging": {"total": 2}}, ""
    pm = pedidos_ml("ml2", "tok", "u", ["MLB1"], T0, T0 + timedelta(hours=1), _req_ml)
    ok("pedidos ML: só o anúncio do grupo", [(p["item"], p["qtd"], p["variacao"]) for p in pm] == [("MLB1", 2, "")])

    # Pedidos da Shopee: janelas de 15 dias, model 0 = sem variação, filtro por item.
    _janelas = []

    def _chamar_shp(cred, cam, params):
        if cam.endswith("get_order_list"):
            _janelas.append((params["time_from"], params["time_to"]))
            return {"response": {"order_list": [{"order_sn": "SN9"}], "more": False}}, ""
        return {"response": {"order_list": [{"order_sn": "SN9", "order_status": "COMPLETED",
                                             "create_time": int(T0.timestamp()),
                                             "item_list": [{"item_id": 22, "model_id": 0,
                                                            "model_quantity_purchased": 1},
                                                           {"item_id": 23, "model_id": 5,
                                                            "model_quantity_purchased": 1}]}]}}, ""
    ps = pedidos_shopee("shp1", {}, T0 - timedelta(days=60), T0, _chamar_shp, itens=["22"])
    ok("pedidos Shopee: 60 dias em janelas de até 15, e só o item do grupo",
       len(_janelas) == 4 and all(b - a < 15 * 86400 for a, b in _janelas)
       and [(p["item"], p["variacao"]) for p in ps] == [("22", "")])
    ok("vendas por janela: 30d e 60d",
       vendas_por_janela([{**ped, "criado": T0 - timedelta(days=10)},
                          {**ped, "pedido": "9", "criado": T0 - timedelta(days=45)}], T0)[k1] == (1, 2))

    # TESTE COM 1: só o primeiro com cota, e o grupo NÃO é gravado.
    _pt = Plat({kA: (100, "paused"), kB: (50, "NORMAL"), kC: (0, "paused")})
    _eg, _lg = [], []
    aplicar("PE-T", "Gato", 2, esc, cot, "Léo", T0, teste=True, executar=_pt.executar,
            anotar=_lg.extend, anotar_e=_eg.extend)
    ok("testar com 1: um anúncio só, log «Teste com 1», sem grupo",
       len(_pt.chamadas) == 1 and _pt.chamadas[0][2] > 0 and _eg == []
       and [x[COLUNAS_LOG.index("acao")] for x in _lg] == [TESTE])

    # PLANO INICIAL: diminui primeiro; o que já tem a cota mas está fora do ar religa.
    _pi = plano_inicial([{**A, "estoque": 1, "status": "paused"}, {**B, "estoque": 9, "status": "NORMAL"}],
                        {k1: 1, ("shp1", "22", "7"): 0})
    ok("plano inicial: zera o 22 (antes) e religa o MLB1 com a cota certa",
       [(chave(a), de, para) for a, de, para in _pi] == [(("shp1", "22", "7"), 9, 0), (k1, 1, 1)])

    # Remanejamento que FALHA vai ao log como «Falhou».
    _pf = Plat({kA: (1, "active"), kB: (0, "NORMAL")})
    _ef = [dict(zip(COLUNAS, l)) for l in linhas_do_grupo("PE-F", "Gato", 2,
           [{**A, "estoque": 1}, {**B, "estoque": 0}], {kA: 1, kB: 0}, "Léo", T0)]
    _lf = [dict(zip(COLUNAS_LOG, linha_log(T0, "PE-F", "Gato", kB, VENDA, pedido="1", qtd=1)))]
    _ef[0]["cota"], _ef[1]["cota"], _ef[1]["base_vendido"] = 1, 1, 0      # o 22 vendeu a dele
    _nf = []
    rodada_do_grupo(grupos(_ef)["PE-F"], _lf, T0, lambda c: ("tok", ""), lambda *a: [], _pf.ler,
                    lambda it: [(a, de, para, False, "403") for a, de, para in it], _nf)
    ok("remanejamento recusado: «Falhou» no log, cota mantida",
       FALHOU in [x[COLUNAS_LOG.index("acao")] for x in _nf])

    # Segundo plano: a leitura e a aplicação, threads de verdade, uma por vez.
    import time as _tm
    _orig_l = ler_para_sugerir

    def _lento(alvos, agora):
        _tm.sleep(0.3)
        return {chave(alvos[0]): {"v30": 1}}, []
    ler_para_sugerir = _lento
    _ok1 = disparar_leitura([{"conta": "ml2", "item": "MLB1", "variacao": ""}], T0, "sessão-A")
    _ok2 = disparar_leitura([{"conta": "ml2", "item": "MLB1", "variacao": ""}], T0, "sessão-B")
    for _ in range(50):
        if not leitura().get("rodando"):
            break
        _tm.sleep(0.05)
    ler_para_sugerir = _orig_l
    ok("leitura em segundo plano: a segunda é recusada, o resultado leva o dono",
       _ok1 and not _ok2 and leitura()["pedido"] == "sessão-A" and leitura()["resultado"] == {k1: {"v30": 1}}
       and _LEITURA is not None and _TRAVA is not None)
    disparar(lambda: [("x", 1, 0, True, "ok")])
    for _ in range(50):
        if not aplicando().get("rodando"):
            break
        _tm.sleep(0.05)
    ok("aplicação em segundo plano: o resultado chega em aplicando()",
       aplicando()["resultados"] == [("x", 1, 0, True, "ok")])

    # A planilha: aba nova nasce com o cabeçalho; leitura UNFORMATTED (o nº vem int).
    import gspread as _gs
    import sheets as _sh

    class _Aba:
        def __init__(self):
            self.linhas, self.render = [], None

        def append_row(self, l, value_input_option=None):
            self.linhas.append(l)

        def get_all_records(self, value_render_option=None):
            self.render = value_render_option
            return []

    class _Pl:
        def __init__(self):
            self.abas = {}

        def worksheet(self, nome):
            if nome not in self.abas:
                raise _gs.exceptions.WorksheetNotFound(nome)
            return self.abas[nome]

        def add_worksheet(self, title, rows, cols):
            self.abas[title] = _Aba()
            return self.abas[title]
    _pl = _Pl()
    _o_pl = _sh.planilha
    _sh.planilha = lambda: _pl
    try:
        ler_estado()
        ler_log()
        _a = _aba(ABA, COLUNAS)
    finally:
        _sh.planilha = _o_pl
    ok("abas: nascem com o cabeçalho e leem sem formatar",
       _pl.abas[ABA].linhas == [list(COLUNAS)] and _pl.abas[ABA_LOG].linhas == [list(COLUNAS_LOG)]
       and _pl.abas[ABA].render == "UNFORMATTED_VALUE" and _a is _pl.abas[ABA])

    # ler_anuncios do ML: estoque da variação, Full e vendas totais.
    def _req_it(met, conta, tok, cam, params=None, corpo=None):
        return [{"code": 200, "body": {"id": "MLB1", "status": "paused", "available_quantity": 7,
                                       "sold_quantity": 40, "shipping": {"logistic_type": "fulfillment"},
                                       "variations": [{"id": 5, "available_quantity": 3,
                                                       "sold_quantity": 12}]}}], ""
    _li = ler_anuncios("ml2", "tok", [{"conta": "ml2", "item": "MLB1", "variacao": "5"},
                                      {"conta": "ml2", "item": "MLB1", "variacao": ""}], _req_it)
    ok("ler_anuncios ML: variação, anúncio inteiro e Full",
       _li[("ml2", "MLB1", "5")]["estoque"] == 3 and _li[("ml2", "MLB1", "5")]["total"] == 12
       and _li[("ml2", "MLB1", "")]["estoque"] == 7 and _li[("ml2", "MLB1", "")]["full"]
       and _li[("ml2", "MLB1", "")]["modelos"] == {"5": 3})

    def _chamar_it(cred, cam, params):
        if cam.endswith("get_item_base_info"):
            return {"response": {"item_list": [{"item_id": 22, "item_status": "UNLIST", "has_model": True}]}}, ""
        if cam.endswith("get_item_extra_info"):
            return {"response": {"item_list": [{"item_id": 22, "sale": 31}]}}, ""
        return {"response": {"model": [
            {"model_id": 7, "stock_info_v2": {"seller_stock": [{"stock": 2}], "shopee_stock": []}},
            {"model_id": 8, "stock_info_v2": {"seller_stock": [{"stock": 100}], "shopee_stock": []}}]}}, ""
    _ls = ler_anuncios("shp1", {}, [{"conta": "shp1", "item": "22", "variacao": "7"}], chamar=_chamar_it)
    ok("ler_anuncios Shopee: estoque do modelo, status, vendas e as outras variações",
       _ls[("shp1", "22", "7")] == {"estoque": 2, "status": "UNLIST", "full": False, "total": 31,
                                    "modelos": {"7": 2, "8": 100}})

    # Pedidos que não vêm: o estoque lido vale, e o ranking desce para o total.
    def _req_quebra(met, conta, tok, cam, params=None, corpo=None):
        if cam == "/orders/search":
            return None, "400: invalid filter"
        return _req_it(met, conta, tok, cam, params, corpo)
    _rs, _es = ler_para_sugerir([{"conta": "ml2", "item": "MLB1", "variacao": "5"}], T0,
                                acesso=lambda c: ("tok", ""), uid=lambda c: "u", req=_req_quebra)
    ok("sem os pedidos: lê o estoque, ranking pelo total, e diz",
       _rs[("ml2", "MLB1", "5")]["estoque"] == 3 and _rs[("ml2", "MLB1", "5")]["criterio"] == "total"
       and _rs[("ml2", "MLB1", "5")]["vendas_ref"] == 12 and "o ranking usa o total" in _es[0])

    # Faixas: coluna certa.
    ok("faixas: cota na coluna H", faixas([(5, "cota", 2)]) == [{"range": "H5", "values": [[2]]}])

    # A RELEITURA COM ERRO NÃO É RESULTADO (01/01), pela porta de verdade
    # (`mudar_cota`). ML, anúncio sem variação: o PUT passa e a releitura cai
    # no 401 — antes, «o ML mostra estoque None».
    _vis401 = []
    def _req_401(met, conta, tok, cam, params=None, corpo=None):
        _vis401.append(met)
        if met == "PUT":
            return {"id": "MLB1"}, ""
        return None, "Mercado Livre recusou o token da ML2 (401)"
    _ok4, _m4 = mudar_cota("ml2", "tok", {"item": "MLB1", "variacao": ""}, 3,
                           {"status": "active", "full": False, "modelos": {}}, req=_req_401)
    ok("ML sem variação, releitura 401 depois do PUT: «não consegui conferir», nunca «o ML mostra None»",
       _ok4 is False and "não consegui conferir" in _m4 and "401" in _m4 and "None" not in _m4
       and "PUT" in _vis401)
    # Shopee, anúncio sem variação, ZERAR: a releitura falha — antes a soma
    # vazia dava 0 e a zeragem saía CONFIRMADA sem ler nada.
    _n_base = []
    def _chamar_rel(cred, cam, params):
        if cam.endswith("get_item_base_info"):
            _n_base.append(1)
            if len(_n_base) == 1:
                return {"response": {"item_list": [{"item_id": 22, "item_status": "UNLIST",
                                                    "stock_info_v2": {"seller_stock": [{"stock": 4}]}}]}}, ""
            return None, "a Shopee não respondeu (timeout)"
        return {"response": {}}, ""
    _ok5, _m5 = mudar_cota("shp1", {}, {"item": "22", "variacao": ""}, 0,
                           {"status": "UNLIST", "full": False, "modelos": {}},
                           escrever=lambda c, cam, corpo: ({"response": {"success_list": [{"model_id": 0}]}}, ""),
                           chamar=_chamar_rel)
    ok("Shopee sem variação, zerar com a releitura falhando: fica ACEITO (a rotina confere), nunca «estoque 0»",
       _ok5 is True and _m5.startswith(_pa().ACEITO) and "não consegui reler" in _m5
       and "estoque 0" not in _m5 and len(_n_base) == 2)

    print(f"\n{falhas} falha(s)")
    sys.exit(1 if falhas else 0)
