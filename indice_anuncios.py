"""indice_anuncios.py — o índice próprio dos anúncios das seis contas.

O PEDIDO (dono, 17/12, Processo #)
----------------------------------
A busca da tela 📣 Anúncios lia uma planilha consolidada que não está no
Controle MS — e o dono não quer manter planilha atualizada. Agora o Studio
monta o índice pela API (ML1–ML4, Shopee 1 e 2), uma linha por VARIAÇÃO
(cada variação tem o SKU dela), e guarda na aba `anuncios_indice` da
planilha do Studio: um deploy não zera.

ATUALIZAÇÃO
-----------
- RÁPIDA (toda vez que o dono abre a tela, em segundo plano): ML lista os
  códigos (`/users/{id}/items/search`, search_type=scan) e lê só o que é
  NOVO; Shopee lista o que mudou desde o último `update_time` gravado
  (`get_item_list` com update_time_from) e lê só esses. E relê o STATUS
  de TODOS pelas listas filtradas (ML active/paused, Shopee NORMAL/UNLIST):
  anúncio que saiu do ar fora do Studio deixa de constar como ativo (18/12).
- AÇÃO DO STUDIO (desativar, zerar variação, reativar): a linha do índice
  muda na hora (`registrar_acao`, chamada por `pausar_anuncios`).
- COMPLETA (madrugada, pela rotina 24 h, e o botão «🔄 Atualizar agora»):
  relê tudo de todas as contas.
Uma conta por vez, com a espera longa no 429 (#348). Conta que falha vira
erro DA CONTA na tela, e as linhas antigas dela ficam — nunca silêncio, e
nunca índice zerado por um token que caiu.

O QUE NÃO SE SABE SEM MEDIR (declarado): se o scan do ML traz anúncio
fechado (por padrão o Studio pede todos os status); se o SKU de variação do
ML vem em `seller_custom_field` ou no atributo SELLER_SKU — lê os dois.
"""
import threading
import time
from datetime import datetime

ABA = "anuncios_indice"
COLUNAS = ("Plataforma", "Conta", "ID do anúncio", "ID da variação", "Título", "Variação",
           "SKU da plataforma", "Status", "Estoque", "Preço",
           "Código do produto no Studio (corrigir)", "atualizado", "lido_em", "Foto")
SEM_FOTO = "-"               # leu e o anúncio não tem foto (não relê toda vez)
CEL_DIA = "P1"               # o dia da última completa, fora das colunas
COLS_ABA = 16                # A..P
CONTAS = ("ml1", "ml2", "ml3", "ml4", "shp1", "shp2")
NOME = {"ml1": "ML1", "ml2": "ML2", "ml3": "ML3", "ml4": "ML4", "shp1": "SHP1", "shp2": "SHP2"}
ATRIB_ML = ("id,title,status,price,available_quantity,seller_custom_field,attributes,"
            "variations,last_updated,thumbnail,secure_thumbnail,pictures,shipping,inventory_id")
STATUS_SHOPEE = ("NORMAL", "UNLIST", "BANNED", "REVIEWING")
PAGINA_SHOPEE = 100
FORMATO = "%d/%m/%Y %H:%M"
HORA_COMPLETA = 3            # a rotina 24 h faz a completa às 3h (uma vez)

_TRAVA = threading.Lock()
_ESTADO = {"rodando": False, "modo": "", "contas": {}, "novos": 0, "fim": "",
           "geracao": 0, "inicio": 0.0}
LIMITE_SKU_S = 180           # a tabela de SKU (Controle MS) não pode segurar o índice
TRAVADA_MIN = 60             # rodando há mais que isto = parada; a próxima começa por cima
LOTE_ML = 100                # leitura do ML em pedaços: o andamento anda na tela
_INDICE = {"linhas": None, "lido": ""}     # a cópia em memória (a aba é a fonte)
# AÇÕES DO STUDIO NO ÍNDICE (Triagem, 18/12, Processo #): pausar, zerar
# variação e reativar mudam a linha do índice NA HORA. A rápida que já estava
# rodando leu a aba antes e a regravaria velha — então ela reaplica as ações
# recentes nas linhas que não releu.
_ACOES = []                  # [(monotonic, conta, [(item, var, coluna, valor)])]
ACOES_VALEM_MIN = 15
_TRAVA_ESCRITA = threading.Lock()   # ler-mudar-gravar da aba, uma thread por vez
STATUS_RELIDOS_ML = ("active", "paused")
STATUS_RELIDOS_SHOPEE = ("NORMAL", "UNLIST")


# ── Puras ─────────────────────────────────────────────────────────────────────
def _sku_ml(obj):
    sku = str(obj.get("seller_custom_field") or "").strip()
    if sku:
        return sku
    for a in obj.get("attributes") or []:
        if a.get("id") == "SELLER_SKU":
            return str(a.get("value_name") or "").strip()
    return ""


def foto_ml(b):
    """A capa do anúncio do ML: secure_thumbnail, thumbnail, ou a 1ª foto. Sem
    foto = SEM_FOTO. Nada de baixar: só a URL, que o navegador carrega."""
    u = str(b.get("secure_thumbnail") or b.get("thumbnail") or "").strip()
    if not u:
        ps = b.get("pictures") or []
        u = str((ps[0] or {}).get("secure_url") or (ps[0] or {}).get("url") or "") if ps else ""
    if u.startswith("http://"):
        u = "https://" + u[7:]
    return u or SEM_FOTO


def foto_shopee(b):
    us = (b.get("image") or {}).get("image_url_list") or []
    return str(us[0] or "").strip() if us and us[0] else SEM_FOTO


def linhas_ml(conta, b, codigo_de, agora_txt):
    """As linhas de UM anúncio do ML (uma por variação)."""
    base = [
        "Mercado Livre", NOME[conta], str(b.get("id") or ""), "", str(b.get("title") or ""), "",
        _sku_ml(b), str(b.get("status") or ""), b.get("available_quantity", ""),
        b.get("price", ""), "", str(b.get("last_updated") or ""), agora_txt, foto_ml(b)]
    var = b.get("variations") or []
    if not var:
        base[10] = codigo_de(base[6])
        return [base]
    fora = []
    for v in var:
        r = list(base)
        r[3] = str(v.get("id") or "")
        r[5] = " / ".join(str(c.get("value_name") or "") for c in v.get("attribute_combinations") or [])
        r[6] = _sku_ml(v) or base[6]
        r[8] = v.get("available_quantity", base[8])
        r[9] = v.get("price", base[9])
        r[10] = codigo_de(r[6])
        fora.append(r)
    return fora


def linhas_shopee(conta, b, modelos, codigo_de, agora_txt):
    """As linhas de UM anúncio da Shopee. `modelos` = resposta de
    get_model_list (ou None, quando o anúncio não tem variação)."""
    def preco(x):
        p = (x.get("price_info") or [{}])
        return (p[0] or {}).get("current_price", "") if p else ""

    def estoque(x):
        return (((x.get("stock_info_v2") or {}).get("summary_info") or {})
                .get("total_available_stock", ""))
    base = ["Shopee", NOME[conta], str(b.get("item_id") or ""), "", str(b.get("item_name") or ""),
            "", str(b.get("item_sku") or "").strip(), str(b.get("item_status") or ""),
            estoque(b), preco(b), "", str(b.get("update_time") or ""), agora_txt, foto_shopee(b)]
    ms = (modelos or {}).get("model") or []
    if not ms:
        base[10] = codigo_de(base[6])
        return [base]
    tiers = (modelos or {}).get("tier_variation") or []
    fora = []
    for m in ms:
        r = list(base)
        r[3] = str(m.get("model_id") or "")
        nomes = []
        for k, ix in enumerate(m.get("tier_index") or []):
            try:
                nomes.append(str(tiers[k]["option_list"][ix]["option"]))
            except (IndexError, KeyError, TypeError):
                pass
        r[5] = " / ".join(nomes)
        r[6] = str(m.get("model_sku") or "").strip() or base[6]
        r[8] = estoque(m) if estoque(m) != "" else base[8]
        r[9] = preco(m) if preco(m) != "" else base[9]
        r[10] = codigo_de(r[6])
        fora.append(r)
    return fora


def medida_full_ml(lidos):
    """O que a API do ML devolveu sobre o Full, para o log (Triagem, 18/12:
    «medir, não supor» — a doc não abre daqui). Só contagem e nome de campo.
    Pura."""
    full = inv_item = inv_var = 0
    for b in (lidos or {}).values():
        if str(((b or {}).get("shipping") or {}).get("logistic_type") or "") == "fulfillment":
            full += 1
            inv_item += bool(b.get("inventory_id"))
            inv_var += any(v.get("inventory_id") for v in b.get("variations") or [])
    return (f"Full ML: {full} anúncio(s) com logistic_type fulfillment — inventory_id no "
            f"anúncio em {inv_item}, em alguma variação em {inv_var}")


def medida_full_shopee(det):
    """Idem, Shopee: que chaves o stock_info_v2 traz, e em quantos anúncios
    cada uma vem com estoque. Pura."""
    chaves = {}
    for base, modelos in (det or {}).values():
        partes = [base or {}] + list(((modelos or {}).get("model") or []))
        vistas = set()
        for x in partes:
            for k, v in ((x.get("stock_info_v2") or {}) if isinstance(x, dict) else {}).items():
                tem = any((isinstance(i, dict) and any(isinstance(n, (int, float)) and n > 0
                                                       for n in i.values()))
                          for i in (v if isinstance(v, list) else [v]))
                if tem:
                    vistas.add(k)
                chaves.setdefault(k, 0)
        for k in vistas:
            chaves[k] += 1
    corpo = ", ".join(f"{k} com estoque em {n}" for k, n in sorted(chaves.items())) or "nenhuma"
    return f"Full Shopee: chaves do stock_info_v2 — {corpo}"


def trocar_conta(linhas, conta, novas, so_itens=None, remover=()):
    """O índice com as linhas de `conta` trocadas. `so_itens`: troca só
    esses anúncios (atualização rápida); None = a conta inteira. `remover`:
    anúncios que saíram da conta. Ordem: as outras contas ficam onde estão."""
    nome = NOME[conta]
    tirar = set(remover)
    if so_itens is not None:
        tirar |= set(so_itens)

    def fica(r):
        if r[1] != nome:
            return True
        return so_itens is not None and r[2] not in tirar
    return [r for r in linhas if fica(r)] + list(novas)


def resumo(linhas):
    """(n anúncios, última leitura) para o topo da tela. Pura."""
    n = len({(r[1], r[2]) for r in linhas})
    datas = []
    for r in linhas:
        try:
            datas.append(datetime.strptime(str(r[12]), FORMATO))
        except ValueError:
            pass
    return n, (max(datas).strftime("%d/%m %H:%M") if datas else "")


def maior_update(linhas, conta):
    """O maior update_time da Shopee gravado para a conta (0 se nenhum)."""
    vs = [int(r[11]) for r in linhas if r[1] == NOME[conta] and str(r[11]).isdigit()]
    return max(vs) if vs else 0


def deve_completa(agora, ultima_completa):
    """A rotina 24 h faz UMA completa por dia, na primeira passada das 3h. Pura."""
    return agora.hour == HORA_COMPLETA and ultima_completa != agora.strftime("%Y-%m-%d")


# ── Leitura nas plataformas ───────────────────────────────────────────────────
def ids_ml(conta, tok, uid, req, status=None):
    """(códigos, erro) de TODOS os anúncios da conta, pelo scan. `status`:
    só os desse status (a rápida relê o status assim, 18/12)."""
    ids, scroll = [], None
    for _ in range(2000):
        p = {"search_type": "scan", "limit": 100}
        if status:
            p["status"] = status
        if scroll:
            p["scroll_id"] = scroll
        r, erro = req("GET", conta, tok, f"/users/{uid}/items/search", p)
        if erro:
            return ids, erro
        res = (r or {}).get("results") or []
        if not res:
            break
        ids += [str(x) for x in res]
        scroll = (r or {}).get("scroll_id")
        if not scroll:
            break
    return list(dict.fromkeys(ids)), ""


def ids_shopee(cred, chamar, desde=0, status=None):
    """([(item_id, update_time)], erro). `desde` > 0: só o que mudou depois.
    `status`: só os desse item_status."""
    fora, offset = [], 0
    for _ in range(2000):
        p = {"offset": offset, "page_size": PAGINA_SHOPEE,
             "item_status": [status] if status else list(STATUS_SHOPEE)}
        if desde:
            import time as _t
            p.update(update_time_from=int(desde) + 1, update_time_to=int(_t.time()))
        r, erro = chamar(cred, "/api/v2/product/get_item_list", p)
        if erro:
            return fora, erro
        resp = (r or {}).get("response") or {}
        fora += [(str(x.get("item_id")), x.get("update_time")) for x in resp.get("item") or []]
        if not resp.get("has_next_page"):
            break
        offset = resp.get("next_offset") or offset + PAGINA_SHOPEE
    return fora, ""


def detalhes_shopee(cred, ids, chamar, ao_andar=None):
    """{item_id: (base, modelos|None)}, {item_id: erro}."""
    import pausar_anuncios as _pa
    lidos, erros = _pa.ler_shopee(cred, ids, chamar)
    fora = {}
    for n, (i, b) in enumerate(lidos.items(), 1):
        mod = None
        if b.get("has_model"):
            r, e = chamar(cred, "/api/v2/product/get_model_list", {"item_id": int(i)})
            if e:
                erros[i] = f"variações: {e}"
            mod = (r or {}).get("response") or {}
        fora[i] = (b, mod)
        if ao_andar and n % 50 == 0:
            ao_andar(n)
    return fora, erros


def status_por_lista(listas):
    """{item: status} a partir de {status: [itens]}. Item que aparece em mais
    de uma lista fica de fora (ambíguo: não mexo). Pura."""
    visto = {}
    for st_, ids in listas.items():
        for i in ids:
            visto.setdefault(str(i), set()).add(st_)
    return {i: next(iter(v)) for i, v in visto.items() if len(v) == 1}


def status_atual(conta, cred, uid=None, req=None, chamar=None):
    """({item: status}, erro) — o STATUS de todos os anúncios da conta, pelas
    listas filtradas por status (uma página = 100 anúncios; o multiget do ML
    lê 20 por chamada e seria 5× mais caro)."""
    listas = {}
    if conta.startswith("ml"):
        for st_ in STATUS_RELIDOS_ML:
            ids, erro = ids_ml(conta, cred, uid, req, status=st_)
            if erro:
                return {}, f"lista {st_} do ML: {erro}"
            listas[st_] = ids
    else:
        for st_ in STATUS_RELIDOS_SHOPEE:
            lista, erro = ids_shopee(cred, chamar, status=st_)
            if erro:
                return {}, f"lista {st_} da Shopee: {erro}"
            listas[st_] = [i for i, _u in lista]
    return status_por_lista(listas), ""


def aplicar_status(linhas, conta, mapa, exceto=()):
    """(linhas, n) com o Status das linhas de `conta` trocado pelo do `mapa`
    ({item: status}); `exceto`: itens que esta passada acabou de reler
    inteiros. n = anúncios que mudaram. Pura."""
    nome, tira, fora, mudou = NOME[conta], set(exceto), [], set()
    for r in linhas:
        if r[1] == nome and r[2] not in tira and r[2] in mapa and str(r[7]) != mapa[r[2]]:
            r = list(r)
            r[7] = mapa[r[2]]
            mudou.add(r[2])
        fora.append(r)
    return fora, len(mudou)


def mudancas_da_acao(conta, status, res):
    """[(item, variação, coluna, valor)] que o resultado de uma ação do Studio
    faz no índice. `status`: "paused" (desativar) ou "active" (reativar);
    `res`: [(it, ok, msg)] de `pausar_anuncios`. Variação "" = todas as
    linhas do anúncio. Flex não muda status nem estoque: fica de fora. Pura."""
    import pausar_anuncios as _pa
    sp = not conta.startswith("ml")
    fora_do_ar = "UNLIST" if sp else "paused"
    no_ar = "NORMAL" if sp else "active"
    fora = []
    for it, ok_, msg in res:
        it = it or {}
        item = str(it.get("item") or "").strip()
        var = str(it.get("variacao") or "").strip()
        antes = str(it.get("status_antes") or "")
        if not item:
            continue
        if not ok_:
            # A conferência leu o anúncio já fora do ar: o índice passa a saber.
            if status == "paused" and not var and str(msg).startswith("já estava desativado"):
                fora.append((item, "", "Status", fora_do_ar))
            continue
        if sp and var and _pa.eh_unlist_inteiro(it):
            fora.append((item, "", "Status", fora_do_ar if status == "paused" else no_ar))
            continue
        if (sp and var) or it.get("acao") == "zerar" or (status == "active" and antes == _pa.ANTES_ESTOQUE):
            try:
                q = 0 if status == "paused" else int(float(it.get("estoque_antes") or 0))
            except (TypeError, ValueError):
                continue
            fora.append((item, var, "Estoque", q))
            continue
        if not sp and (it.get("acao") == "flex" or antes == _pa.ANTES_FLEX
                       or (status == "active" and antes in _pa.RELIGA_FLEX)):
            continue
        fora.append((item, "", "Status", fora_do_ar if status == "paused" else no_ar))
    return fora


def aplicar_mudancas(linhas, conta, muds):
    """(linhas, n) com as mudanças de `mudancas_da_acao`; n = linhas que
    mudaram de verdade. Pura."""
    nome = NOME[conta]
    col = {"Status": COLUNAS.index("Status"), "Estoque": COLUNAS.index("Estoque")}
    por_item = {}
    for item, var, c, v in muds:
        por_item.setdefault(item, []).append((var, col[c], v))
    fora, n = [], 0
    for r in linhas:
        ms = por_item.get(str(r[2])) if r[1] == nome else None
        if ms:
            novo = list(r)
            for var, i, v in ms:
                if not var or str(r[3]) == var:
                    novo[i] = v
            if [str(x) for x in novo] != [str(x) for x in r]:
                n += 1
                r = novo
        fora.append(r)
    return fora, n


def _acoes_recentes(conta):
    """As mudanças das ações dos últimos ACOES_VALEM_MIN, na ordem."""
    limite = time.monotonic() - ACOES_VALEM_MIN * 60
    with _TRAVA:
        _ACOES[:] = [a for a in _ACOES if a[0] >= limite]
        return [m for _t, c, ms in _ACOES if c == conta for m in ms]


def registrar_acao(conta, status, res, log=None, ler=None, gravar=None):
    """O resultado de uma ação do Studio vai para o índice NA HORA: relê a
    aba, troca as linhas e regrava. Nunca derruba a ação: erro vira log.
    Devolve quantas linhas mudaram."""
    muds = mudancas_da_acao(conta, status, res)
    if not muds:
        return 0
    with _TRAVA:
        _ACOES.append((time.monotonic(), conta, muds))
    try:
        with _TRAVA_ESCRITA:
            atual = (ler or ler_aba)()
            novo, n = aplicar_mudancas(atual, conta, muds)
            if n:
                (gravar or gravar_aba)(novo)
                with _TRAVA:
                    _INDICE["linhas"] = list(novo)
        if log:
            log(f"Índice {NOME[conta]}: {n} linha(s) atualizada(s) pela ação do Studio")
        return n
    except Exception as e:
        if log:
            log(f"Índice {NOME[conta]}: a ação foi feita, mas não atualizei o índice "
                f"({type(e).__name__}) — a próxima atualização relê o status.")
        return 0


# ── Memória (aba da planilha do Studio) ───────────────────────────────────────
def _aba():
    import gspread
    import sheets as _sh
    pl = _sh.planilha()
    try:
        return pl.worksheet(ABA)
    except gspread.exceptions.WorksheetNotFound:
        # +1 coluna: N1 guarda o dia da última completa (rodar_agendado).
        a = pl.add_worksheet(title=ABA, rows=10, cols=COLS_ABA)
        a.update("A1", [list(COLUNAS)], value_input_option="RAW")
        return a


def ler_aba():
    vals = __import__("sheets").para_ler(_aba).get_all_values()
    # A aba vai até P (P1 = dia da completa): toda linha vem com 16 células.
    return [(list(r) + [""] * len(COLUNAS))[:len(COLUNAS)] for r in vals[1:] if any(r)]


def gravar_aba(linhas):
    """Regrava a aba inteira (uma escrita). O índice é UM só arquivo."""
    a = _aba()
    corpo = [list(COLUNAS)] + [[("" if v is None else v) for v in r] for r in linhas]
    if a.row_count < len(corpo) or a.col_count < COLS_ABA:
        a.resize(rows=max(len(corpo), a.row_count), cols=max(COLS_ABA, a.col_count))
    ult = chr(ord("A") + len(COLUNAS) - 1)
    a.batch_clear([f"A{len(corpo) + 1}:{ult}{a.row_count}"]) if a.row_count > len(corpo) else None
    a.update("A1", corpo, value_input_option="RAW")


def linhas():
    """O índice em memória; lê a aba na primeira vez (no clique ou na thread)."""
    with _TRAVA:
        if _INDICE["linhas"] is not None:
            return list(_INDICE["linhas"])
    ls = ler_aba()
    with _TRAVA:
        if _INDICE["linhas"] is None:
            _INDICE["linhas"] = ls
        return list(_INDICE["linhas"])


def topo():
    """(n anúncios, última leitura) do índice em memória, ou None se ainda
    não foi carregado. Calculado uma vez por versão do índice (o topo da
    tela redesenha de 2 em 2 s)."""
    with _TRAVA:
        ls = _INDICE["linhas"]
        if ls is None:
            return None
        if _INDICE.get("rid") != id(ls):
            _INDICE["res"], _INDICE["rid"] = resumo(ls), id(ls)
        return _INDICE["res"]


def versao():
    """Muda quando o índice em memória é trocado (para o cache da busca)."""
    with _TRAVA:
        return id(_INDICE["linhas"]) if _INDICE["linhas"] is not None else 0


def estado():
    with _TRAVA:
        return {**_ESTADO, "contas": dict(_ESTADO["contas"])}


def _por_conta(conta, **kw):
    with _TRAVA:
        _ESTADO["contas"][conta] = {**_ESTADO["contas"].get(conta, {}), **kw}


# ── A atualização (thread; nada do estado da sessão) ────────────────────────────
def _codigo_de(fonte=None, log=None):
    """SKU → produto do Studio (aba PREÇO DE CUSTO, a mesma do cadastro do
    estoque). Sem vínculo = ''. `fonte` devolve (tabela, erro) — é o que
    `estoque.tabela_de_sku_da_planilha` devolve (17/12: tratei como dicionário
    e as três contas do ML caíram com AttributeError na primeira carga real)."""
    try:
        import estoque as _es
        tab, erro = (fonte or _es.tabela_de_sku_da_planilha)()
        if erro and log:
            log(f"Índice: sem a tabela de SKU ({str(erro)[:120]}); código do produto fica vazio.")
        tab = tab if isinstance(tab, dict) else {}
    except Exception as e:
        if log:
            log(f"Índice: sem a tabela de SKU ({type(e).__name__}); código do produto fica vazio.")
        return lambda sku: ""
    if log and not erro:
        log(f"Índice: tabela de SKU com {len(tab)} SKU(s).")
    norm = _es.normalizar_sku
    return lambda sku: str((tab.get(norm(sku)) or {}).get("produto") or "") if sku else ""


def _codigo_com_limite(log, limite=None, fonte=None):
    """`_codigo_de` com prazo. 17/12: em produção o índice não escreveu UMA
    linha no log em 3 h — a tabela de SKU vem do Controle MS pelo Drive, e era
    a única coisa lenta antes do primeiro log. Sem resposta no prazo, o código
    do produto fica vazio NESTA passada, e o índice segue."""
    caixa = {}
    t = threading.Thread(target=lambda: caixa.update(f=_codigo_de(fonte=fonte, log=log)), daemon=True)
    t.start()
    t.join(LIMITE_SKU_S if limite is None else limite)
    if "f" not in caixa:
        log(f"Índice: a tabela de SKU (Controle MS) não respondeu em "
            f"{LIMITE_SKU_S if limite is None else limite} s — código do produto vazio nesta passada.")
        return lambda sku: ""
    return caixa["f"]


def atualizar(completa=False, contas=CONTAS, log=None, acesso=None, req=None, chamar=None,
              ler=None, gravar=None, agora=None, uid=None, codigo_de=None, origem="tela"):
    """Atualiza o índice, uma conta por vez. Síncrona (a tela a chama numa
    thread; a rotina 24 h, direto). Devolve o estado final.

    O LOG (Triagem, 17/12): a primeira linha sai ANTES de qualquer leitura, e
    cada etapa diz quanto levou — em produção ele ficou mudo 3 h e não havia
    como saber, por fora, se tinha rodado."""
    import pausar_anuncios as _pa
    import placar_core as _pc
    log = log or _pa.log_railway
    acesso = acesso or _pa.acesso
    ler = ler or linhas
    gravar = gravar or gravar_aba
    uid = uid or _pa._uid
    modo = "completa" if completa else "rápida"
    t0 = time.monotonic()
    with _TRAVA:
        _ESTADO["geracao"] += 1
        gen = _ESTADO["geracao"]
        _ESTADO.update(rodando=True, modo=modo, contas={}, novos=0, fim="", inicio=t0)
    log(f"Índice ({modo}, {origem}): começou")
    try:
        atual = ler()
    except Exception as e:
        log(f"Índice: ERRO — não li a aba ({type(e).__name__}: {str(e)[:120]}).")
        with _TRAVA:
            _ESTADO.update(rodando=False, fim=f"não li o índice: {type(e).__name__}")
        return estado()
    log(f"Índice: aba lida, {len(atual)} linha(s) em {time.monotonic() - t0:.0f} s")
    codigo_de = codigo_de or _codigo_com_limite(log)
    novos_total, com_erro = 0, 0
    for conta in contas:
        agora_txt = (agora or _pc.agora_br()).strftime(FORMATO)
        tc = time.monotonic()
        _por_conta(conta, fase="lendo a lista", feitos=0, total=0, erro="", novos=0)
        try:
            cred, erro = acesso(conta)
            if erro:
                raise RuntimeError(f"sem acesso ({erro})")
            nome = NOME[conta]
            ja = {r[2] for r in atual if r[1] == nome}
            # Sem foto (índice de antes da foto, 17/12): a rápida relê esses
            # também, uma vez — depois deles a foto é URL ou SEM_FOTO.
            sem_foto = {r[2] for r in atual if r[1] == nome and not str(r[13] if len(r) > 13 else "")}
            if conta.startswith("ml"):
                r_ = req or _pa.req_de_fundo(conta)
                ids, erro = ids_ml(conta, cred, uid(conta), r_)
                if erro:
                    raise RuntimeError(f"lista do ML: {erro}")
                ler_ids = ids if completa else [i for i in ids if i not in ja or i in sem_foto]
                saiu = [] if completa else [i for i in ja if i not in set(ids)]
                _por_conta(conta, fase="lendo os anúncios", total=len(ler_ids))
                import ml_api as _ml
                lidos, falhas = {}, {}
                for k in range(0, len(ler_ids), LOTE_ML):   # o andamento anda na tela
                    lo, fa = _ml.ler_anuncios(conta, cred, ler_ids[k:k + LOTE_ML], ATRIB_ML, r_)
                    lidos.update(lo)
                    falhas.update(fa)
                    _por_conta(conta, feitos=min(k + LOTE_ML, len(ler_ids)))
                novas = [l for i in ler_ids if i in lidos
                         for l in linhas_ml(conta, lidos[i], codigo_de, agora_txt)]
                log(f"Índice {nome}: " + medida_full_ml(lidos))
                if falhas:
                    _por_conta(conta, erro=f"{len(falhas)} anúncio(s) não lidos "
                                           f"(ex.: {next(iter(falhas.values()))[:80]})")
            else:
                if chamar is None:
                    import shopee_api as _sp
                    ch = _sp.chamar
                else:
                    ch = chamar
                desde = 0 if completa else maior_update(atual, conta)
                lista, erro = ids_shopee(cred, ch, desde)
                if erro:
                    raise RuntimeError(f"lista da Shopee: {erro}")
                ler_ids = [i for i, _u in lista]
                if not completa:
                    ler_ids += sorted(sem_foto - set(ler_ids))
                saiu = []
                _por_conta(conta, fase="lendo os anúncios", total=len(ler_ids))
                det, falhas = detalhes_shopee(cred, ler_ids, ch,
                                              lambda n: _por_conta(conta, feitos=n))
                novas = [l for i in ler_ids if i in det
                         for l in linhas_shopee(conta, det[i][0], det[i][1], codigo_de, agora_txt)]
                log(f"Índice {nome}: " + medida_full_shopee(det))
                if falhas:
                    _por_conta(conta, erro=f"{len(falhas)} anúncio(s) com erro "
                                           f"(ex.: {next(iter(falhas.values()))[:80]})")
            if completa and not novas and ja:
                raise RuntimeError("a leitura voltou vazia — mantive o índice anterior")
            # A RÁPIDA relê o STATUS de todos (Triagem, 18/12): anúncio que
            # saiu do ar fora do Studio não fica «ativo» até as 3h.
            n_status = 0
            if not completa:
                mapa, erro_st = status_atual(conta, cred, uid(conta) if conta.startswith("ml") else None,
                                             r_ if conta.startswith("ml") else None,
                                             None if conta.startswith("ml") else ch)
                if erro_st:
                    log(f"Índice {nome}: não reli o status ({erro_st[:120]})")
                else:
                    atual, n_status = aplicar_status(atual, conta, mapa, exceto=ler_ids)
            n_novos = len({l[2] for l in novas} - ja)
            relidos = len(set(ler_ids) & ja)
            fotos = len({l[2] for l in novas if str(l[13]).startswith("https://")})
            with _TRAVA:
                outra = _ESTADO["geracao"] != gen
            if outra:
                log(f"Índice {nome}: outra atualização começou por cima — esta para sem gravar.")
                return estado()
            atual = trocar_conta(atual, conta, novas, None if completa else ler_ids, saiu)
            if not completa:          # ação do Studio feita enquanto esta passada rodava
                ac = _acoes_recentes(conta)
                if ac:
                    relidos_ = set(ler_ids)
                    atual, _n = aplicar_mudancas(atual, conta, [m for m in ac if m[0] not in relidos_])
            gravar(atual)
            with _TRAVA:
                _INDICE["linhas"] = list(atual)
            novos_total += n_novos
            _por_conta(conta, fase="pronta", feitos=len(ler_ids), novos=n_novos)
            log(f"Índice {nome}: {len(ler_ids)} lido(s) — {n_novos} novo(s), {relidos} relido(s), "
                f"{fotos} com foto, {len(saiu)} saíram, {n_status} com status novo, "
                f"{len(falhas)} falha(s) — "
                f"{time.monotonic() - tc:.0f} s")
        except Exception as e:
            msg = str(e) if isinstance(e, RuntimeError) else f"caiu: {type(e).__name__}"
            com_erro += 1
            _por_conta(conta, fase="erro", erro=msg)
            log(f"Índice {NOME[conta]}: ERRO — {msg} — {time.monotonic() - tc:.0f} s")
    # `estado()` pega a trava: chamá-la DE DENTRO da trava travava o processo
    # inteiro (o topo da tela também a pega) — a mutação achou, 17/12.
    with _TRAVA:
        velha = _ESTADO["geracao"] != gen
        if not velha:
            _ESTADO.update(rodando=False, novos=novos_total,
                           fim=(agora or _pc.agora_br()).strftime(FORMATO))
    if velha:
        return estado()
    log(f"Índice ({modo}): TERMINOU em {(time.monotonic() - t0) / 60:.1f} min — "
        f"{novos_total} novo(s), {com_erro} conta(s) com erro")
    return estado()


def _em_thread(completa, origem):
    """O alvo da thread: nada escapa sem deixar linha no log."""
    import pausar_anuncios as _pa
    try:
        atualizar(completa=completa, origem=origem)
    except Exception as e:
        _pa.log_railway(f"Índice: ERRO — a atualização caiu ({type(e).__name__}: {str(e)[:160]})")
        with _TRAVA:
            _ESTADO.update(rodando=False, fim="")


def em_fundo(completa=False, intervalo_min=2, origem="tela", log=None):
    """Dispara a atualização numa thread, se nenhuma estiver rodando e a
    última rápida tiver mais de `intervalo_min`. Sem rede aqui: só a thread.

    Uma que está «rodando» há mais de TRAVADA_MIN é dada como PARADA: a nova
    começa, e a velha, se acordar, não grava (`geracao`). Antes, uma thread
    presa travava o índice até o próximo deploy — inclusive o «Atualizar agora»."""
    import placar_core as _pc
    import pausar_anuncios as _pa
    log = log or _pa.log_railway
    with _TRAVA:
        if _ESTADO["rodando"]:
            parada = (time.monotonic() - _ESTADO["inicio"]) / 60 if _ESTADO["inicio"] else 0
            if parada < TRAVADA_MIN:
                return False
            log(f"Índice: a atualização anterior está parada há {parada:.0f} min — começo outra.")
        elif not completa and _ESTADO["fim"]:
            try:
                ult = datetime.strptime(_ESTADO["fim"], FORMATO)   # agora_br é sem fuso
                if (_pc.agora_br() - ult).total_seconds() < intervalo_min * 60:
                    return False
            except ValueError:
                pass
        _ESTADO["rodando"] = True
        _ESTADO["inicio"] = time.monotonic()
    threading.Thread(target=_em_thread, args=(completa, origem), daemon=True).start()
    return True


def rodar_agendado(agora, log, simular=False):
    """A completa da madrugada, pela rotina 24 h (`fechar_expediente`)."""
    try:
        import sheets as _sh
        meta = _sh.planilha().worksheet(ABA).acell(CEL_DIA).value or ""
    except Exception:
        meta = ""
    if not deve_completa(agora, meta):
        return None
    if simular:
        log("  [simulado] atualizaria o índice de anúncios (completa)")
        return None
    # Anota o dia ANTES de rodar: a completa leva minutos, e a passada das
    # 3h15 (outro processo) não pode começar uma segunda por cima.
    try:
        a = _aba()
        if a.col_count < COLS_ABA:
            a.resize(cols=COLS_ABA)
        a.update(CEL_DIA, [[agora.strftime("%Y-%m-%d")]], value_input_option="RAW")
    except Exception as e:
        log(f"Índice: não anotei o dia da completa ({type(e).__name__}) — não rodei, para não repetir.")
        return None
    return atualizar(completa=True, log=log, agora=agora, origem="rotina das 3h")


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import timezone, timedelta
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    cod = {"PRJ-01": "Porta Relógio 2", "XAD-1": "Xadrez Medieval"}.get
    ag = "17/12/2026 10:00"
    # O ML na forma do /items?ids= (variações com attribute_combinations).
    b_ml = {"id": "MLB111", "title": "Porta 2 Relógio + Jóias", "status": "active", "price": 89.9,
            "available_quantity": 7, "last_updated": "2026-12-17T10:00:00.000Z",
            "variations": [
                {"id": 1, "attribute_combinations": [{"value_name": "Preto"}], "seller_custom_field": "PRJ-01",
                 "available_quantity": 3, "price": 89.9},
                {"id": 2, "attribute_combinations": [{"value_name": "Marrom"}],
                 "attributes": [{"id": "SELLER_SKU", "value_name": "PRJ-02"}], "available_quantity": 4,
                 "price": 92.0}]}
    lm = linhas_ml("ml1", b_ml, lambda s: cod(s) or "", ag)
    ok("ML: uma linha por variação, SKU de seller_custom_field ou de SELLER_SKU, código pelo SKU",
       [(r[3], r[5], r[6], r[8], r[10]) for r in lm]
       == [("1", "Preto", "PRJ-01", 3, "Porta Relógio 2"), ("2", "Marrom", "PRJ-02", 4, "")]
       and all(len(r) == len(COLUNAS) for r in lm))
    lm2 = linhas_ml("ml2", {"id": "MLB9", "title": "Xadrez", "status": "paused",
                            "attributes": [{"id": "SELLER_SKU", "value_name": "XAD-1"}]}, lambda s: cod(s) or "", ag)
    ok("ML sem variação: uma linha, SKU do atributo", lm2[0][6] == "XAD-1" and lm2[0][10] == "Xadrez Medieval")
    # A Shopee na forma da doc v2 (get_item_base_info + get_model_list).
    b_sp = {"item_id": 22912345678, "item_name": "Tabuleiro de Xadrez", "item_status": "NORMAL",
            "item_sku": "", "has_model": True, "update_time": 1766000000}
    mods = {"tier_variation": [{"name": "Cor", "option_list": [{"option": "Preto"}, {"option": "Branco"}]}],
            "model": [{"model_id": 5, "model_sku": "XAD-1", "tier_index": [1],
                       "price_info": [{"current_price": 120.0}],
                       "stock_info_v2": {"summary_info": {"total_available_stock": 2}}}]}
    ls = linhas_shopee("shp2", b_sp, mods, lambda s: cod(s) or "", ag)
    ok("Shopee: variação pelo tier_index, SKU do modelo, preço e estoque do modelo",
       ls == [["Shopee", "SHP2", "22912345678", "5", "Tabuleiro de Xadrez", "Branco", "XAD-1", "NORMAL",
               2, 120.0, "Xadrez Medieval", "1766000000", ag, SEM_FOTO]])
    # A FOTO DE CAPA (dono, 17/12): só a URL, sem chamada a mais.
    ok("foto ML: secure_thumbnail; http vira https; sem ela, a 1ª foto; sem nada, SEM_FOTO",
       foto_ml({"secure_thumbnail": "https://a/1.jpg", "thumbnail": "http://a/2.jpg"}) == "https://a/1.jpg"
       and foto_ml({"thumbnail": "http://a/2.jpg"}) == "https://a/2.jpg"
       and foto_ml({"pictures": [{"secure_url": "https://a/3.jpg"}]}) == "https://a/3.jpg"
       and foto_ml({"pictures": []}) == SEM_FOTO and foto_ml({}) == SEM_FOTO)
    ok("foto Shopee: image.image_url_list[0]; vazia, SEM_FOTO",
       foto_shopee({"image": {"image_url_list": ["https://cf.shopee/x", "y"]}}) == "https://cf.shopee/x"
       and foto_shopee({"image": {"image_url_list": []}}) == SEM_FOTO and foto_shopee({}) == SEM_FOTO)
    ok("o multiget do ML pede a foto (sem chamada extra)",
       all(c in ATRIB_ML.split(",") for c in ("thumbnail", "secure_thumbnail", "pictures")))
    _lf = linhas_ml("ml1", {"id": "MLB5", "secure_thumbnail": "https://f/5.jpg",
                            "variations": [{"id": 1}, {"id": 2}]}, lambda s: "", ag)
    ok("foto vai em toda variação, na coluna Foto", [r[13] for r in _lf] == ["https://f/5.jpg"] * 2
       and COLUNAS[13] == "Foto")
    # A cadeia até a BUSCA da tela (anuncios_tela.anuncios_da_base + buscar).
    import anuncios_tela as _at
    base = _at.anuncios_da_base(list(COLUNAS), lm + lm2 + ls)
    ok("PELA CADEIA: o índice vira a base da busca; «Xadrez» acha ML e Shopee",
       sorted(a["conta"] for a in _at.buscar(base, "xadrez")) == ["ml2", "shp2"])
    ok("PELA CADEIA: «Porta 2 Relógio + Jóias» acha a si mesmo, e pelo SKU da variação",
       [a["item"] for a in _at.buscar(base, "Porta 2 Relógio + Jóias")] == ["MLB111"]
       and [a["item"] for a in _at.buscar(base, "prj-02")] == ["MLB111"])
    _bf = _at.anuncios_da_base(list(COLUNAS), _lf + lm2)
    ok("PELA CADEIA: a foto do índice chega à linha da tela; SEM_FOTO vira célula vazia",
       _at.linha_da_tela(_bf[0])["foto"] == "https://f/5.jpg" and _at.linha_da_tela(_bf[1])["foto"] == ""
       and _at.fotos_por_anuncio(_bf) == {("ml1", "MLB5"): "https://f/5.jpg"})
    # trocar_conta: rápida troca só os itens lidos; completa troca a conta.
    idx = lm + lm2 + ls
    t1 = trocar_conta(idx, "ml1", [["Mercado Livre", "ML1", "MLB777"] + [""] * 10], ["MLB777"])
    ok("rápida: anúncio novo entra, os outros da conta ficam",
       {r[2] for r in t1 if r[1] == "ML1"} == {"MLB111", "MLB777"} and len(t1) == len(idx) + 1)
    t2 = trocar_conta(idx, "ml1", [], ["MLB777"], remover=["MLB111"])
    ok("rápida: o que saiu da conta sai do índice", not any(r[1] == "ML1" for r in t2))
    t3 = trocar_conta(idx, "shp2", [["Shopee", "SHP2", "1"] + [""] * 10])
    ok("completa: a conta inteira é trocada, as outras ficam",
       [r[2] for r in t3 if r[1] == "SHP2"] == ["1"] and sum(1 for r in t3 if r[1] == "ML1") == 2)
    ok("resumo: anúncios (não variações) e a última leitura",
       resumo(idx) == (3, "17/12 10:00"))
    ok("maior update da Shopee por conta", maior_update(idx, "shp2") == 1766000000
       and maior_update(idx, "shp1") == 0)
    fz = timezone(timedelta(hours=-3))
    ok("completa da madrugada: às 3h, uma vez por dia",
       deve_completa(datetime(2026, 12, 18, 3, 0, tzinfo=fz), "2026-12-17")
       and not deve_completa(datetime(2026, 12, 18, 3, 15, tzinfo=fz), "2026-12-18")
       and not deve_completa(datetime(2026, 12, 18, 14, 0, tzinfo=fz), ""))

    # A atualização inteira, com a rede dublada. A RÁPIDA traz de volta um
    # anúncio que foi tirado do índice à mão (o teste real que a Triagem pediu).
    gravados, logs = [], []
    idx_sem = [r for r in idx if r[2] != "MLB9"]     # tirei o «Xadrez» do ML2 à mão

    def _req(m, c, t, cam, p=None, corpo=None):
        if cam.endswith("/items/search"):
            if c == "ml2":
                return ({"results": ["MLB9"], "scroll_id": "S"} if not p.get("scroll_id")
                        else {"results": []}), ""
            return {"results": [] if c != "ml1" else ["MLB111"]}, ""
        if cam == "/items":
            return [{"code": 200, "body": {**lm2_body, "id": i}} for i in p["ids"].split(",")], ""
        return None, "?"
    lm2_body = {"id": "MLB9", "title": "Xadrez", "status": "paused",
                "attributes": [{"id": "SELLER_SKU", "value_name": "XAD-1"}]}

    def _chamar(cred, cam, p=None):
        if cam.endswith("get_item_list"):
            return {"response": {"item": [], "has_next_page": False}}, ""
        return {"response": {"item_list": []}}, ""
    _ESTADO.update(rodando=False)
    _INDICE["linhas"] = None
    e = atualizar(contas=("ml1", "ml2", "ml3", "shp2"), log=logs.append,
                  acesso=lambda c: (None, "Mercado Livre recusou o token da ML3 (401)") if c == "ml3" else ("T", ""),
                  req=_req, chamar=_chamar, ler=lambda: list(idx_sem), gravar=lambda l: gravados.append(list(l)),
                  agora=datetime(2026, 12, 17, 11, 0, tzinfo=fz), uid=lambda c: "7",
                  codigo_de=lambda s: cod(s) or "")
    ok("rápida: o anúncio tirado à mão VOLTA, e a tela sabe quantos novos",
       any(r[2] == "MLB9" and r[1] == "ML2" for r in gravados[-1]) and e["novos"] == 1
       and e["contas"]["ml2"]["novos"] == 1)
    ok("rápida: nada do que já estava é relido (ML1 só lista)",
       e["contas"]["ml1"]["feitos"] == 0 and e["contas"]["ml1"]["fase"] == "pronta")
    ok("token que cai: erro DA CONTA, e as linhas dela ficam no índice",
       e["contas"]["ml3"]["fase"] == "erro" and "401" in e["contas"]["ml3"]["erro"]
       and any("ML3: ERRO" in l for l in logs))
    ok("log: começo (com a origem) e TERMINOU com duração, novos e contas com erro",
       logs[0] == "Índice (rápida, tela): começou"
       and logs[-1].startswith("Índice (rápida): TERMINOU em ")
       and logs[-1].endswith("1 novo(s), 1 conta(s) com erro"))
    _l2 = next((l for l in logs if l.startswith("Índice ML2:") and "lido(s)" in l), "")
    ok("log por conta: a medida do Full sai junto, antes do resumo",
       any(l.startswith("Índice ML2: Full ML:") for l in logs))
    ok("log por conta: lidos, novos, relidos, fotos, saíram, falhas e tempo",
       all(x in _l2 for x in ("1 lido(s)", "1 novo(s)", "0 relido(s)", "com foto", "0 saíram",
                               "0 falha(s)", " s")))
    # O 1º log sai ANTES de qualquer leitura (17/12: 3 h mudo em produção).
    _lg = []
    atualizar(contas=(), log=_lg.append, ler=lambda: (_ for _ in ()).throw(RuntimeError("cota")),
              codigo_de=lambda s: "")
    ok("aba que não abre: o log já disse que começou, e diz o erro",
       _lg[0] == "Índice (rápida, tela): começou" and "ERRO" in _lg[1] and "cota" in _lg[1]
       and not _ESTADO["rodando"])
    # A tabela de SKU que não responde não segura o índice.
    _lg = []
    _t0 = time.monotonic()
    _cl = _codigo_com_limite(_lg.append, limite=0.3, fonte=lambda: (time.sleep(3), ({}, ""))[1])
    ok("tabela de SKU sem resposta: segue em segundos, código vazio, e avisa no log",
       time.monotonic() - _t0 < 2 and _cl("X") == "" and "não respondeu" in _lg[0])
    # Outra atualização começou por cima: a velha não grava.
    _gv = []

    def _ler_e_alguem_comeca():
        with _TRAVA:
            _ESTADO["geracao"] += 1
        return list(idx)
    _lg = []
    atualizar(contas=("ml1",), log=_lg.append, acesso=lambda c: ("T", ""), req=_req, chamar=_chamar,
              ler=_ler_e_alguem_comeca, gravar=_gv.append, uid=lambda c: "7", codigo_de=lambda s: "")
    # A velha que termina com contas sem erro chega ao fim com outra rodando:
    # não pode travar (estado() dentro da trava = processo parado).
    def _ler_e_outra():
        with _TRAVA:
            _ESTADO["geracao"] += 1
        return list(idx)
    _fim = threading.Event()
    threading.Thread(target=lambda: (atualizar(contas=("ml3",), log=lambda m: None,
                                               acesso=lambda c: (None, "x"), ler=_ler_e_outra,
                                               codigo_de=lambda s: ""), _fim.set()), daemon=True).start()
    ok("a velha chega ao fim sem travar o processo", _fim.wait(5) and _TRAVA.acquire(timeout=1)
       and (_TRAVA.release() or True))
    ok("a atualização velha que acorda depois da nova NÃO grava, e diz no log",
       not _gv and any("por cima" in l for l in _lg))
    ok("a memória do processo passa a ter o índice novo", any(r[2] == "MLB9" for r in _INDICE["linhas"]))
    # Índice de ANTES da foto (13 colunas): a rápida relê esses uma vez.
    _velho = [r[:13] for r in idx]
    _lidos_sp = []

    def _chamar2(cred, cam, p=None):
        if cam.endswith("get_item_list"):
            return {"response": {"item": [], "has_next_page": False}}, ""
        if cam.endswith("get_item_base_info"):
            _lidos_sp.extend(p["item_id_list"].split(","))
            return {"response": {"item_list": [{**b_sp, "has_model": False,
                                                "image": {"image_url_list": ["https://cf/x"]}}]}}, ""
        return {"response": {}}, ""
    gravados.clear()
    e3 = atualizar(contas=("ml2", "shp2"), log=lambda m: None, acesso=lambda c: ("T", ""),
                   req=_req, chamar=_chamar2, ler=lambda: list(_velho), gravar=lambda l: gravados.append(list(l)),
                   agora=datetime(2026, 12, 17, 11, 0, tzinfo=fz), uid=lambda c: "7", codigo_de=lambda s: "")
    _g = gravados[-1]
    ok("rápida relê quem está SEM FOTO (ML e Shopee), e não conta como novo",
       e3["contas"]["ml2"]["feitos"] == 1 and _lidos_sp == ["22912345678"]
       and [r[13] for r in _g if r[2] == "22912345678"] == ["https://cf/x"]
       and [r[13] for r in _g if r[2] == "MLB9"] == [SEM_FOTO] and e3["novos"] == 0)
    # O STATUS RELIDO NA RÁPIDA (Triagem, 18/12): o anúncio que saiu do ar
    # fora do Studio deixa de constar «active»/«NORMAL» — sem reler o anúncio.
    _pedidos_st = []

    def _req_st(m, c, t, cam, p=None, corpo=None):
        if cam.endswith("/items/search"):
            _pedidos_st.append(p.get("status"))
            return {"results": {"paused": ["MLB111"], "active": [], None: ["MLB111"]}[p.get("status")]}, ""
        return None, "não devia reler o anúncio"

    def _ch_st(cred, cam, p=None):
        if cam.endswith("get_item_list"):
            un = p["item_status"] == ["UNLIST"]
            return {"response": {"item": [{"item_id": 22912345678, "update_time": 1}] if un else [],
                                 "has_next_page": False}}, ""
        return {"response": {"item_list": []}}, ""
    _idx_st = [["Mercado Livre", "ML1", "MLB111", v, "Porta 2 Relógio + Jóias", "", "", "active", 3, 1, "",
                "", ag, "https://f"] for v in ("1", "2")] + [
               ["Shopee", "SHP2", "22912345678", "5", "Tabuleiro", "", "", "NORMAL", 2, 1, "", "1766000000",
                ag, "https://f"]]
    gravados.clear()
    _lg_st = []
    e4 = atualizar(contas=("ml1", "shp2"), log=_lg_st.append, acesso=lambda c: ("T", ""), req=_req_st,
                   chamar=_ch_st, ler=lambda: [list(r) for r in _idx_st],
                   gravar=lambda l: gravados.append(list(l)), uid=lambda c: "7", codigo_de=lambda s: "")
    _g4 = gravados[-1] if gravados else []
    ok("rápida relê o STATUS: ML pausado fora do Studio vira paused (as 2 variações), Shopee vira "
       "UNLIST — sem reler o anúncio",
       [r[7] for r in _g4] == ["paused", "paused", "UNLIST"] and e4["contas"]["ml1"]["feitos"] == 0
       and e4["contas"]["ml1"]["fase"] == "pronta" and e4["contas"]["shp2"]["fase"] == "pronta")
    ok("rápida pede as listas por status (active e paused) ao ML",
       {"active", "paused"} <= set(_pedidos_st))
    ok("log: quantos mudaram de status", any("ML1:" in l and "1 com status novo" in l for l in _lg_st))
    ok("item em duas listas (ambíguo) não muda; o que esta passada releu também não",
       status_por_lista({"active": ["A", "B"], "paused": ["B"]}) == {"A": "active"}
       and aplicar_status([["x", "ML1", "A", "", "", "", "", "paused"]], "ml1", {"A": "active"},
                          exceto=["A"])[1] == 0)
    # A ação do Studio no índice (Triagem, 18/12) — a forma do `it` é a da
    # tela/memória: item, variacao, status_antes, estoque_antes, acao.
    _muds = mudancas_da_acao("shp1", "paused", [
        ({"item": "22912345678", "variacao": "5", "estoque_antes": 4}, True, "ok"),
        ({"item": "777", "status_antes": "NORMAL"}, True, "ok"),
        ({"item": "888"}, False, "a Shopee não confirmou")])
    ok("Shopee: variação zerada → Estoque 0 só dela; anúncio → UNLIST; erro não mexe",
       _muds == [("22912345678", "5", "Estoque", 0), ("777", "", "Status", "UNLIST")])
    ok("ML: zerar/devolver variação mexe no estoque; Flex não mexe; reativar → active",
       mudancas_da_acao("ml2", "active", [
           ({"item": "MLB1", "variacao": 9, "status_antes": "estoque", "estoque_antes": "3"}, True, ""),
           ({"item": "MLB2", "status_antes": "full_sem_flex"}, True, ""),
           ({"item": "MLB3", "status_antes": "active"}, True, "")])
       == [("MLB1", "9", "Estoque", 3), ("MLB3", "", "Status", "active")]
       and mudancas_da_acao("ml2", "paused", [({"item": "MLB4", "acao": "flex"}, True, "")]) == [])
    ok("Shopee: variação que saiu pelo UNLIST do anúncio inteiro muda o STATUS, não o estoque",
       mudancas_da_acao("shp1", "paused", [({"item": "50", "variacao": "1", "acao": "unlist",
                                             "status_antes": "NORMAL", "estoque_antes": 4}, True, "")])
       == [("50", "", "Status", "UNLIST")]
       and mudancas_da_acao("shp1", "active", [({"item": "50", "variacao": "1", "status_antes": "NORMAL",
                                                 "estoque_antes": 4}, True, "")])
       == [("50", "", "Status", "NORMAL")])
    _sp_idx = [["Shopee", "SHP1", "22912345678", v, "t", "", "", "NORMAL", 4, 1, "", "", "", "https://f"]
               for v in ("5", "6")]
    _ap, _nap = aplicar_mudancas(_sp_idx, "shp1", _muds)
    ok("aplicar: só a variação 5 vai a 0; a 6 fica com 4",
       [(r[3], r[8]) for r in _ap] == [("5", 0), ("6", 4)] and _nap == 1)
    # Ação feita ENQUANTO a rápida rodava: a rápida não a desfaz.
    with _TRAVA:
        _ACOES.clear()
        _ACOES.append((time.monotonic(), "shp1", [("22912345678", "6", "Estoque", 0)]))

    def _ch_vazio(cred, cam, p=None):
        if cam.endswith("get_item_list"):
            return {"response": {"item": [], "has_next_page": False}}, ""
        return {"response": {"item_list": []}}, ""
    gravados.clear()
    atualizar(contas=("shp1",), log=lambda m: None, acesso=lambda c: ("T", ""), chamar=_ch_vazio,
              ler=lambda: [list(r) for r in _sp_idx], gravar=lambda l: gravados.append(list(l)),
              codigo_de=lambda s: "")
    ok("rápida que leu a aba antes da ação reaplica a ação ao gravar",
       [(r[3], r[8]) for r in gravados[-1]] == [("5", 4), ("6", 0)])
    with _TRAVA:
        _ACOES.clear()
    _lr = []
    ok("registrar_acao: aba que não abre vira log, nunca exceção",
       registrar_acao("shp1", "paused", [({"item": "1"}, True, "")], log=_lr.append,
                      ler=lambda: (_ for _ in ()).throw(RuntimeError("cota"))) == 0
       and "não atualizei o índice" in _lr[0])
    with _TRAVA:
        _ACOES.clear()
    # Completa que volta vazia NÃO zera a conta.
    gravados.clear()
    e2 = atualizar(completa=True, contas=("shp2",), log=lambda m: None, acesso=lambda c: ("T", ""),
                   chamar=_chamar, ler=lambda: list(idx), gravar=lambda l: gravados.append(l),
                   agora=datetime(2026, 12, 17, 11, 0, tzinfo=fz), codigo_de=lambda s: "")
    ok("completa vazia não apaga a conta (mantém o índice anterior, com erro)",
       not gravados and e2["contas"]["shp2"]["fase"] == "erro")
    # O código do produto pela CADEIA real (Forma 7): o leitor de verdade do
    # estoque, com só a planilha trocada. Ele devolve (tabela, erro).
    import types as _ty
    import pandas as _pd
    import estoque as _es
    _cms_fake = _ty.ModuleType("controle_ms")
    _cms_fake.abas = lambda: (["PREÇO DE CUSTO."], "")
    _cms_fake.ler = lambda aba: (_pd.DataFrame({"DATA": ["1"], "SKU": [" prj-01 "], "PRODUTO": ["Porta 2 Relógio + Jóias"],
                                                "QUANTIDADE": [1], "CUSTO": ["R$ 12,50"]}), "")
    _cms_real = sys.modules.get("controle_ms")
    sys.modules["controle_ms"] = _cms_fake
    try:
        _cd = _codigo_de(fonte=_es._tabela_de_sku_sem_cache)
        ok("código do produto pela cadeia real: SKU da plataforma acha o produto",
           _cd("PRJ-01") == "Porta 2 Relógio + Jóias" and _cd("XX") == "" and _cd("") == "")
        _l = linhas_ml("ml1", {"id": "MLB1", "title": "T", "status": "active",
                               "seller_custom_field": "prj-01", "variations": []}, _cd, ag)
        ok("e chega à linha do índice", _l and _l[0][10] == "Porta 2 Relógio + Jóias")
        _cms_fake.abas = lambda: ([], "sem rede")
        _lg = []
        ok("sem a tabela: código vazio, avisado, e não derruba",
           _codigo_de(fonte=_es._tabela_de_sku_sem_cache, log=_lg.append)("PRJ-01") == "" and _lg)
    finally:
        if _cms_real is not None:
            sys.modules["controle_ms"] = _cms_real
        else:
            sys.modules.pop("controle_ms", None)
    # A completa das 3h: uma por dia, o dia anotado ANTES, e a aba criada
    # com 13 colunas ganha a 14ª (N1 fora da grade = erro do Sheets).
    class _Ws:
        col_count = len(COLUNAS) - 1
        n1 = ""
        def acell(self, c): return _ty.SimpleNamespace(value=self.n1)
        def resize(self, rows=None, cols=None): self.col_count = cols or self.col_count
        def update(self, rng, v, value_input_option=None):
            if rng == CEL_DIA:
                if self.col_count < COLS_ABA:
                    raise RuntimeError("exceeds grid limits")
                self.n1 = v[0][0]
    _ws = _Ws()
    _sh_real, _aba_real, _at_real = sys.modules.get("sheets"), _aba, atualizar
    sys.modules["sheets"] = _ty.SimpleNamespace(planilha=lambda: _ty.SimpleNamespace(worksheet=lambda n: _ws))
    _aba = lambda: _ws
    _visto = []
    atualizar = lambda **k: _visto.append(_ws.n1) or "rodou"
    try:
        _d = datetime(2026, 12, 18, 3, 0, tzinfo=fz)
        r1 = rodar_agendado(_d, lambda m: None)
        r2 = rodar_agendado(_d.replace(minute=15), lambda m: None)
        r3 = rodar_agendado(datetime(2026, 12, 19, 4, 0, tzinfo=fz), lambda m: None)
        ok("3h: roda uma vez, com o dia já anotado; 3h15 e 4h não rodam",
           r1 == "rodou" and _visto == ["2026-12-18"] and r2 is None and r3 is None)
    finally:
        _aba, atualizar = _aba_real, _at_real
        if _sh_real is not None:
            sys.modules["sheets"] = _sh_real
        else:
            sys.modules.pop("sheets", None)
    # em_fundo pela CADEIA: a 2ª abertura da tela compara com a hora de
    # verdade (`agora_br`, sem fuso). 17/12: com fuso colado, a 2ª abertura
    # da tela caía com TypeError — quem viu foi o navegador.
    import placar_core as _pc2
    import time
    _at_real, _rodou = atualizar, []
    atualizar = lambda completa=False, origem="": _rodou.append(completa)
    try:
        with _TRAVA:
            _ESTADO.update(rodando=False, fim="")
        a1 = em_fundo()
        time.sleep(0.2)
        with _TRAVA:
            _ESTADO.update(rodando=False, fim=_pc2.agora_br().strftime(FORMATO))
        a2 = em_fundo()
        a3 = em_fundo(completa=True, intervalo_min=0)
        time.sleep(0.2)
        ok("em_fundo: 1ª dispara, 2ª em menos de 2 min não (e não cai), «Atualizar agora» dispara",
           a1 and not a2 and a3 and _rodou == [False, True])
        # Rodando há mais de TRAVADA_MIN: dada como parada, a nova começa.
        _lg = []
        with _TRAVA:
            _ESTADO.update(rodando=True, inicio=time.monotonic() - 5 * 60)
        b1 = em_fundo(log=_lg.append)
        with _TRAVA:
            _ESTADO.update(rodando=True, inicio=time.monotonic() - (TRAVADA_MIN + 1) * 60)
        b2 = em_fundo(log=_lg.append)
        time.sleep(0.2)
        ok("thread presa há mais de 1 h não trava o índice: a próxima começa, e o log diz",
           not b1 and b2 and any("parada há" in l for l in _lg))
    finally:
        atualizar = _at_real
        with _TRAVA:
            _ESTADO.update(rodando=False, fim="")
    # A thread não lê session_state.
    import inspect
    fonte = inspect.getsource(sys.modules[__name__]).split("# ── Conferência")[0]
    ok("o índice não lê session_state (roda em thread)", "session_state" not in fonte)
    # O Full medido (18/12): o log diz o que veio, sem supor o formato.
    ok("Full ML: conta fulfillment e onde está o inventory_id",
       medida_full_ml({"A": {"shipping": {"logistic_type": "fulfillment"}, "inventory_id": "X1"},
                       "B": {"shipping": {"logistic_type": "fulfillment"},
                             "variations": [{"inventory_id": "V1"}]},
                       "C": {"shipping": {"logistic_type": "cross_docking"}}, "D": None})
       == "Full ML: 2 anúncio(s) com logistic_type fulfillment — inventory_id no anúncio em 1, "
          "em alguma variação em 1")
    ok("Full ML: os campos novos são pedidos ao ML", "shipping" in ATRIB_ML and "inventory_id" in ATRIB_ML)
    ok("Full Shopee: as chaves que vieram, e em quantos anúncios com estoque",
       medida_full_shopee({1: ({"stock_info_v2": {"summary_info": {"total_available_stock": 3},
                                                  "seller_stock": [{"stock": 3}],
                                                  "shopee_stock": [{"stock": 0}]}}, None),
                           2: ({}, {"model": [{"stock_info_v2": {"shopee_stock": [{"stock": 5}]}}]})})
       == "Full Shopee: chaves do stock_info_v2 — seller_stock com estoque em 1, "
          "shopee_stock com estoque em 1, summary_info com estoque em 1")
    # LER DUAS VEZES, ABRIR A ABA UMA (29/12, `sheets.para_ler`): a tela e o
    # `pausar_anuncios` releem o índice; cada releitura ia 1× ao worksheet.
    import sheets as _sh_ix
    _ab_ix, _orig_ab_ix = [], _aba

    class _WsIx:
        def get_all_values(self):
            return [list(COLUNAS), ["ml1", "MLB1"] + [""] * (len(COLUNAS) - 2)]
    _aba = lambda: (_ab_ix.append(1), _WsIx())[1]
    try:
        _sh_ix._ABAS_LEITURA.clear()
        _l1, _l2 = ler_aba(), ler_aba()
    finally:
        _aba = _orig_ab_ix
        _sh_ix._ABAS_LEITURA.clear()
    ok(f"ler_aba: duas leituras, UMA abertura da aba ({len(_ab_ix)}), e a linha lida nas duas",
       len(_ab_ix) == 1 and _l1 == _l2 and _l1 and _l1[0][:2] == ["ml1", "MLB1"])
    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
