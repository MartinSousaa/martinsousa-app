"""pausar_anuncios.py — pausar anúncios em massa e reativá-los numa data marcada.

O PEDIDO (dono, 15/12)
----------------------
Os fornecedores param esta semana e voltam em 04/01/2027. O dono marca N na
coluna «Manter ativo? (S/N)» da planilha consolidada (ML1 a ML4, SHP1, SHP2);
o Studio pausa esses anúncios e os reativa sozinho na data e hora marcadas.
S, vazio ou qualquer outra coisa = manter: na dúvida o anúncio fica no ar.

AS TRAVAS
---------
1. Conferir antes: lê cada anúncio na conta dele. Nada muda neste passo.
2. Teste com 5 antes do resto (como `excluir_anuncios_ml`).
3. Memória: cada anúncio que o Studio pausou vai para a aba `anuncios_pausados`
   da planilha do Studio, com o status de ANTES. A reativação liga só o que
   está ali e estava `active` antes — nunca um anúncio que já estava pausado.
4. O ML pausa o ANÚNCIO inteiro. Anúncio com uma variação N e outra S não é
   pausado: aparece na tela como «parcial».
5. Só `paused` / `active`. Nunca `closed` nem `deleted`.

A SHOPEE (doc oficial v2, trazida pela Triagem em 15/12): lê por
`get_item_base_info` (50 por vez; NORMAL = no ar, UNLIST = fora) e tira/põe
por `unlist_item` (POST, 50 por vez, {item_id, unlist}). A resposta traz
`success_list` e `failure_list`, e a failure_list se lê SEMPRE: item em
promoção não sai do ar (error_cannt_unlisted_in_promotion) — e as duas lojas
têm uma promoção geral até 30/04. Medir com 1 item real antes do lote.

O ACESSO QUE CAI NO MEIO (15/12, a exclusão do ML): conta sem token vira erro
por anúncio na tela, nunca silêncio; e a memória é gravada aos pedaços.

REDE
----
A pausa roda numa thread por conta. A thread não lê `st.session_state`:
recebe o token pronto e escreve em `_ANDAMENTO`, global do módulo. Se o
Studio reiniciar no meio, «Conferir» de novo mostra o que já foi pausado.
A reativação agendada roda em `fechar_expediente` (fora do Studio).
"""
import threading
from datetime import datetime

import ml_api as _ml

ABA = "anuncios_pausados"
# `lote` é o NOME DA OPERAÇÃO que o dono digita (17/12). `pausar_em` (17/12)
# fica no FIM para não mudar a letra das colunas que já existiam.
# `variacao` e `estoque_antes` (18/12, Processo #): a VARIAÇÃO zerada, e o
# estoque que ela tinha — a reativação devolve esse número.
COLUNAS = ("lote", "plataforma", "conta", "item", "titulo", "status_antes",
           "pausado_em", "quem", "reativar_em", "reativado_em", "resultado", "pausar_em",
           "variacao", "estoque_antes")
TESTE = 1                 # 17/12: «Testar com 1»
FORMATO = "%d/%m/%Y %H:%M"

_TRAVA = threading.Lock()
_ANDAMENTO = {}           # conta -> {"total", "feitos", "resultados", "rodando", "acao"}


# ── Puras ─────────────────────────────────────────────────────────────────────
def _cab(txt):
    return " ".join(str(txt or "").strip().lower().split())


CONTAS = {"ml1": "ml1", "ml2": "ml2", "ml3": "ml3", "ml4": "ml4",
          "shp1": "shp1", "shp2": "shp2"}
PAUSAR = ("n", "nao", "não")
MANTER = ("", "s", "sim")


def marca(valor):
    """'pausar' | 'manter' | 'estranho'. Só N/não pausa."""
    v = str(valor if valor is not None else "").strip().lower()
    if v in PAUSAR:
        return "pausar"
    return "manter" if v in MANTER else "estranho"


def _coluna(cab, *nomes):
    for n in nomes:
        if n in cab:
            return cab.index(n)
    return None


def ler_linhas(linhas):
    """([anúncio], [avisos]). Um anúncio por (conta, item), com a decisão:
    {conta, item, titulo, linhas, decisao: 'pausar'|'manter'|'parcial'}.

    As colunas se acham pelo NOME. A primeira linha é o cabeçalho."""
    linhas = list(linhas)
    if not linhas:
        return [], ["a planilha está vazia"]
    cab = [_cab(c) for c in linhas[0]]
    i_c = _coluna(cab, "conta")
    i_i = _coluna(cab, "id do anúncio", "id do anuncio")
    i_m = _coluna(cab, "manter ativo? (s/n)", "manter ativo?", "manter ativo")
    i_t = _coluna(cab, "título", "titulo")
    i_v = _coluna(cab, "variação", "variacao")
    faltam = [n for n, i in (("Conta", i_c), ("ID do anúncio", i_i),
                             ("Manter ativo? (S/N)", i_m)) if i is None]
    if faltam:
        return [], ["faltam as colunas: " + ", ".join(faltam)]
    grupos, ordem, avisos, estranhos = {}, [], [], {}
    for n, r in enumerate(linhas[1:], 2):
        r = list(r) + [None] * (len(cab) - len(r))
        conta = CONTAS.get(_cab(r[i_c]).replace(" ", ""))
        item = str(r[i_i] if r[i_i] is not None else "").strip().upper()
        if isinstance(r[i_i], float) and r[i_i].is_integer():
            item = str(int(r[i_i]))
        m = marca(r[i_m])
        if m == "estranho":
            v = str(r[i_m]).strip()
            estranhos[v] = estranhos.get(v, 0) + 1
            m = "manter"
        if not item:
            continue
        if conta is None:
            if m == "pausar":
                avisos.append(f"linha {n}: conta «{r[i_c]}» não é ML1–ML4 nem SHP1–SHP2 — fica")
            continue
        k = (conta, item)
        if k not in grupos:
            grupos[k] = {"conta": conta, "item": item, "linhas": [], "marcas": set(),
                         "titulo": str(r[i_t] or "") if i_t is not None else "",
                         "variacoes_n": []}
            ordem.append(k)
        g = grupos[k]
        g["linhas"].append(n)
        g["marcas"].add(m)
        if m == "pausar" and i_v is not None and r[i_v]:
            g["variacoes_n"].append(str(r[i_v]))
    if estranhos:
        avisos.append("a coluna «Manter ativo?» tem valores que o Studio não entende e "
                      "deixou ATIVOS: " + ", ".join(f"«{v}» em {q}" for v, q in
                                                   sorted(estranhos.items())[:8]))
    fora = []
    for k in ordem:
        g = grupos.pop(k)
        mk = g.pop("marcas")
        g["decisao"] = ("parcial" if mk == {"pausar", "manter"}
                        else "pausar" if mk == {"pausar"} else "manter")
        fora.append(g)
    return fora, avisos


def ler_planilha(dados):
    """Bytes do .xlsx → ler_linhas() da primeira aba que tem as colunas."""
    import planilha_xlsx
    wb = planilha_xlsx.abrir(dados)
    try:
        ultimo = ([], ["a planilha não tem aba"])
        for ws in wb.worksheets:
            r = ler_linhas(ws.iter_rows(values_only=True))
            if r[0] or not r[1] or not r[1][0].startswith("faltam"):
                return r
            ultimo = r
        return ultimo
    finally:
        wb.close()


# ── FULL: nunca pausar, tirar só o Flex (dono, 18/12) ───────────────────────
# Anúncio do ML no Full (logistic_type fulfillment) continua ATIVO: pausar
# tiraria o estoque do Full de venda. O que sai é a opção de envio FLEX
# (self_service), que venderia do estoque FÍSICO — que não temos. Na
# reativação o Flex volta só se estava ligado antes (`status_antes` = "flex").
#
# Endpoint OFICIAL (doc «Envios Flex» do ML, colada pelo dono via Triagem,
# 18/12): `/flex/sites/MLB/items/{id}/v2` — GET → {"has_flex": bool},
# DELETE tira (204), POST liga (204; 400 «item is already in flex»). A prova
# é medida em cada anúncio: GET antes, o pedido, GET depois — e o resultado
# leva a evidência. A primeira vez em produção, «Testar com 1».
FLEX = "/flex/sites/MLB/items/{}/v2"
# Ligado em 18/12 (2º #). Com False, o Full não é pausado NEM tem o Flex
# mexido — vira «Full: não mexido».
FLEX_DISPONIVEL = True
FULL_NAO_MEXIDO = "Full: não mexido — tirar Flex ainda não disponível"
ANTES_FLEX = "flex"                      # status_antes de quem perdeu só o Flex
NADA_FULL = "no Full, sem Flex — nada mudou"


def eh_full(b):
    return str(((b or {}).get("shipping") or {}).get("logistic_type") or "") == "fulfillment"


def ler_flex(conta, tok, item, req):
    """(True | False | None, evidência) pelo GET oficial. None = não deu
    para saber: quem chama NÃO mexe."""
    r, erro = req("GET", conta, tok, FLEX.format(item), None)
    if erro:
        return None, f"não sei se o Flex está ligado ({erro[:120]})"
    v = (r or {}).get("has_flex") if isinstance(r, dict) else None
    if not isinstance(v, bool):
        return None, f"não sei se o Flex está ligado (GET devolveu {str(r)[:80]})"
    return v, f"has_flex={str(v).lower()}"


def flex_ativo(b, conta, tok, req):
    return ler_flex(conta, tok, (b or {}).get("id"), req)


# 18/12, a 1ª desativação do dono: dezenas de «has_flex=true depois do
# pedido» — o DELETE tinha sido ACEITO (sem erro, `ml_api.requisitar` só
# devolve erro fora do 2xx) e o GET veio logo em seguida. O ML confirma com
# atraso: a releitura espera e tenta de novo antes de dar falha. E o 409
# («não mande pedidos ao mesmo item ao mesmo tempo», doc) tenta uma vez mais.
ESPERAS_FLEX = (3, 8)         # s entre as releituras do has_flex
FLEX_PENDENTE = "flex_pendente"   # status_antes de quem ficou com Flex (o «Tentar de novo» lê)


def _dormir(s):
    import time as _time
    _time.sleep(s)


def mudar_flex(conta, tok, item, ligar, req):
    """(ok, mensagem): DELETE tira, POST liga; depois RELÊ pelo GET — com
    espera — e só diz ok se o ML confirma (has_flex do lado pedido)."""
    metodo = "POST" if ligar else "DELETE"
    _r, erro = req(metodo, conta, tok, FLEX.format(item), None)
    if erro and "respondeu 409" in erro:
        _dormir(ESPERAS_FLEX[0])
        _r, erro = req(metodo, conta, tok, FLEX.format(item), None)
    if erro and not (ligar and "already in flex" in erro.lower()):
        ja, prova = ler_flex(conta, tok, item, req)
        if ja is ligar:                    # recusou, mas já está como pedido
            return True, ("Flex já tinha saído" if not ligar else "Flex já estava ligado") + \
                f" · {prova} (o ML respondeu: {erro[:80]})"
        return False, f"Flex: {erro}"
    depois, prova = ler_flex(conta, tok, item, req)
    for s in ESPERAS_FLEX:
        if depois is ligar:
            break
        _dormir(s)
        depois, prova = ler_flex(conta, tok, item, req)
    if depois is None:
        return False, f"pedi, mas não consegui conferir: {prova}"
    if depois != ligar:
        return False, (f"o ML aceitou o pedido, mas ainda mostra {prova} "
                       f"{sum(ESPERAS_FLEX)} s depois")
    return True, ("Flex religado (Full)" if ligar else "Flex removido (Full)") + f" · {prova}"


def linha_flex_pendente(lote, conta, it, quem, agora, reativar_em, msg):
    """Linha da memória de quem FICOU com Flex: não se reativa (o Flex não
    saiu), e o «Tentar de novo» a encontra mesmo depois de um deploy."""
    l = linha_da_memoria(lote, conta, {**it, "status_antes": FLEX_PENDENTE}, quem, agora,
                         reativar_em)
    l[COLUNAS.index("pausado_em")] = ""
    l[COLUNAS.index("resultado")] = str(msg)[:200]
    return l


def linha_de_falha(lote, conta, it, quem, agora, reativar_em, msg):
    """Toda linha que NÃO mudou vai para a memória (18/12: a tela mostrava
    300 de 406). Full sem Flex ganha `full_sem_flex` — a reativação religa;
    quem ficou com Flex, `flex_pendente`; o resto fica só com o motivo."""
    if it.get("acao") == "flex":
        return linha_flex_pendente(lote, conta, it, quem, agora, reativar_em, msg)
    st_ = FULL_SEM_FLEX if str(msg).startswith(NADA_FULL) else ""
    l = linha_da_memoria(lote, conta, {**it, "status_antes": st_}, quem, agora, reativar_em)
    l[COLUNAS.index("pausado_em")] = agora.strftime(FORMATO) if st_ else ""
    l[COLUNAS.index("resultado")] = str(msg)[:200]
    return l


# ── ZERAR VARIAÇÃO (dono, 18/12, Processo #) ─────────────────────────────────
# O ML não pausa uma variação: pausa o anúncio inteiro. Linha com «ID da
# variação» ZERA o estoque daquela variação, e guarda o que ela tinha.
# Endpoint por variação (`/items/{id}/variations/{vid}`), e NÃO o PUT do
# anúncio com a lista `variations`: esse apaga as variações que não vão na
# lista. Depois de mudar, RELÊ: estoque certo e o mesmo número de variações.
ANTES_ESTOQUE = "estoque"                # status_antes da variação zerada
SHOPEE_FULL = "Shopee Full: não mexido — estoque no armazém da Shopee"


# ── SHOPEE: zerar variação (18/12, Processo #) ───────────────────────────────
# Doc oficial v2.product.update_stock (colada pela Triagem): 1 item por
# chamada, stock_list com o model_id, `seller_stock` [{stock}] — location_id
# SÓ se o modelo tiver armazém. A resposta traz success_list E failure_list
# por model_id; com promoção (as duas lojas até 30/04) o zero pode ser
# recusado por estoque reservado: o failed_reason vai para a tela. Depois de
# mudar, RELÊ o get_model_list e só diz ok se o estoque bate.
def modelos_shopee(cred, item, chamar):
    """({model_id: modelo}, erro)."""
    r, erro = chamar(cred, "/api/v2/product/get_model_list", {"item_id": int(item)})
    if erro:
        return {}, erro
    return {str(m.get("model_id")): m for m in ((r or {}).get("response") or {}).get("model") or []}, ""


def _estoques(m):
    si = (m or {}).get("stock_info_v2") or {}
    return list(si.get("seller_stock") or []), list(si.get("shopee_stock") or [])


def _soma(lista):
    return sum(int(float(x.get("stock") or 0)) for x in lista)


ACEITO = "pedido aceito pela Shopee"
SEM_EFEITO_VELHO = "a Shopee mostra estoque"     # o texto de antes de 18/12 (as 1.999)


def medida_update_stock(corpo, resp, seller_antes, shopee_antes, seller_depois, shopee_depois,
                        info_depois=None):
    """O texto da prova: pedido, resposta (success/failure/warning) e o
    estoque por armazém antes e depois. Compacto (vai na célula). Pura."""
    import json as _js

    def arm(xs):
        return [{k: x.get(k) for k in ("location_id", "stock", "reserved_stock") if k in x}
                for x in xs or []]
    r = {k: resp.get(k) for k in ("success_list", "failure_list", "warning") if k in (resp or {})}
    extra = sorted(k for k in (info_depois or {}) if k not in ("seller_stock", "shopee_stock"))
    return (f"pedido {_js.dumps(corpo.get('stock_list'), ensure_ascii=False)} · "
            f"resposta {_js.dumps(r, ensure_ascii=False)[:400]} · "
            f"seller antes {arm(seller_antes)} depois {arm(seller_depois)} · "
            f"shopee antes {arm(shopee_antes)} depois {arm(shopee_depois)}"
            + (f" · outras chaves {extra}" if extra else ""))


def mudar_estoque_shopee(cred, item, variacao, qtd, escrever, chamar):
    """(ok, mensagem): update_stock de UMA variação, e relê."""
    ms, erro = modelos_shopee(cred, item, chamar)
    if erro:
        return False, f"variação {variacao}: não consegui ler ({erro})"
    seller, _sh = _estoques(ms.get(str(variacao)))
    if str(variacao) not in ms:
        return False, f"a variação {variacao} não existe neste anúncio"
    linha = {"stock": int(qtd)}
    if len(seller) == 1 and str(seller[0].get("location_id") or "").strip():
        linha = {"location_id": str(seller[0]["location_id"]), "stock": int(qtd)}
    corpo = {"item_id": int(item),
             "stock_list": [{"model_id": int(variacao), "seller_stock": [linha]}]}
    r, erro = escrever(cred, "/api/v2/product/update_stock", corpo)
    if erro:
        return False, f"variação {variacao}: {erro}"
    resp = (r or {}).get("response") or {}
    ruim = next((x for x in resp.get("failure_list") or []
                 if str(x.get("model_id")) == str(variacao)), None)
    if ruim:
        return False, f"variação {variacao}: a Shopee recusou — {ruim.get('failed_reason') or ruim}"
    depois, erro = modelos_shopee(cred, item, chamar)
    if erro:
        return False, f"pedi, mas não consegui conferir a variação {variacao} ({erro})"
    if len(depois) != len(ms):
        return False, (f"ALERTA: o anúncio tinha {len(ms)} variações e agora tem {len(depois)} "
                       "— confira na Shopee")
    sel_d, shp_d = _estoques(depois.get(str(variacao)))
    agora = _soma(sel_d)
    if agora != int(qtd):
        # A MEDIDA (Triagem, 18/12): 2.400 variações da Shopee voltaram assim,
        # com a Shopee aceitando o pedido. Sem a resposta inteira não há como
        # saber se é armazém (location_id), estoque da Shopee ou reserva —
        # então ela vai junto: o que foi pedido, o que voltou, e o estoque
        # por armazém antes e depois.
        prova = medida_update_stock(corpo, resp, seller, _sh, sel_d, shp_d,
                                    (depois.get(str(variacao)) or {}).get("stock_info_v2"))
        # O DONO MEDIU (18/12, Central do Vendedor): a variação estava 0 — a
        # zeragem valeu; a releitura imediata devolve o estoque de ANTES (nas
        # 1.999 de hoje, o número relido = estoque_antes, todas). Pedido
        # ACEITO vale como feito: a memória guarda a zeragem e o estoque de
        # antes, e a rotina (`conferir_aceitos`) relê depois e confirma — ou
        # devolve para o «Tentar de novo» com o estoque real.
        log_railway(f"Shopee update_stock: releitura ainda velha {item}/{variacao}: {prova}")
        return True, (f"{ACEITO}: variação {variacao} — a releitura ainda mostrava {agora} "
                      f"(a rotina confere) · {prova}")
    return True, (f"variação {variacao} zerada" if not int(qtd)
                  else f"variação {variacao} voltou a {int(qtd)}")


def mudar_estoque_variacao(conta, tok, item, variacao, qtd, req):
    """(ok, mensagem). Muda o estoque de UMA variação e confere relendo."""
    antes, _f = _ml.ler_anuncios(conta, tok, [item], "id,variations", req)
    n_antes = len((antes.get(item) or {}).get("variations") or [])
    _r, erro = req("PUT", conta, tok, f"/items/{item}/variations/{variacao}", None,
                   {"available_quantity": int(qtd)})
    if erro:
        return False, f"variação {variacao}: {erro}"
    depois, f_dep = _ml.ler_anuncios(conta, tok, [item], "id,variations", req)
    if item not in depois:
        # A RELEITURA QUE FALHA NÃO É RESULTADO (01/01): o PUT passou e a
        # releitura caiu no 401 — virava «sumiu do anúncio» / «agora tem 0
        # variações». Sem ler, não se sabe; e «não consegui conferir» é
        # repetível (o «Tentar de novo» e a rotina refazem o PUT, que é fixo).
        return False, (f"pedi, mas não consegui conferir a variação {variacao} "
                       f"({f_dep.get(item) or 'sem resposta do ML'})")
    vs = (depois.get(item) or {}).get("variations") or []
    v = next((x for x in vs if str(x.get("id")) == str(variacao)), None)
    if n_antes and len(vs) != n_antes:
        return False, f"ALERTA: o anúncio tinha {n_antes} variações e agora tem {len(vs)}"
    if v is None:
        return False, f"variação {variacao} sumiu do anúncio depois do pedido"
    if int(v.get("available_quantity") or 0) != int(qtd):
        return False, (f"o ML mostra estoque {v.get('available_quantity')} na variação "
                       f"{variacao}, e não {int(qtd)}")
    return True, (f"variação {variacao} zerada" if not int(qtd)
                  else f"variação {variacao} voltou a {int(qtd)}")


def conferir_ml(conta, tok, uid, itens, req):
    """{"pausar": [...], "ja": [...], "erros": [(item, motivo)]}. Não muda nada.

    Anúncio no FULL não vai para «pausar» como os outros: com Flex ligado,
    vai com `acao` = "flex" (o executor tira só o Flex); sem Flex, vira
    resultado «nada mudou»; sem saber, não mexe."""
    fora = {"pausar": [], "ja": [], "erros": []}
    ids = list(dict.fromkeys(str(i["item"]) for i in itens))
    lidos, falhas = _ml.ler_anuncios(conta, tok, ids, "id,status,seller_id,shipping,variations",
                                     req)
    flex_ja = set()
    for it in itens:
        i = str(it["item"])
        if i not in lidos:
            fora["erros"].append((i, falhas.get(i) or "o ML não achou este anúncio", it))
            continue
        b = lidos[i]
        var = str(it.get("variacao") or "").strip()
        if uid and str(b.get("seller_id")) != str(uid):
            fora["erros"].append((i, f"não é da {conta.upper()}", it))
        elif eh_full(b) and not FLEX_DISPONIVEL and b.get("status") == "active":
            fora["erros"].append((i, FULL_NAO_MEXIDO, it))
        elif eh_full(b) and var and b.get("status") == "active" and i in flex_ja:
            fora["erros"].append((i, f"variação {var}: o Flex deste anúncio já sai por outra linha", it))
        elif var and not eh_full(b):
            v = next((x for x in b.get("variations") or [] if str(x.get("id")) == var), None)
            if v is None:
                fora["erros"].append((i, f"a variação {var} não existe neste anúncio — não mexi", it))
            elif int(v.get("available_quantity") or 0) == 0:
                fora["erros"].append((i, f"variação {var} já estava com estoque 0 — não mexi", it))
            else:
                fora["pausar"].append({**it, "acao": "zerar", "status_antes": ANTES_ESTOQUE,
                                       "estoque_antes": int(v.get("available_quantity") or 0)})
        elif b.get("status") == "active" and eh_full(b):
            # Full (com ou sem variação na linha): o estoque do Full não se
            # toca; o que sai é o Flex do anúncio (Triagem, 18/12).
            ligado, prova = flex_ativo(b, conta, tok, req)
            if ligado:
                flex_ja.add(i)
                fora["pausar"].append({**it, "status_antes": ANTES_FLEX, "acao": "flex"})
            elif ligado is False:
                fora["erros"].append((i, f"{NADA_FULL} ({prova})", it))
            else:
                fora["erros"].append((i, f"no Full — {prova}; não mexi", it))
        elif b.get("status") == "paused":
            fora["ja"].append(it)
        elif b.get("status") == "active":
            fora["pausar"].append({**it, "status_antes": "active"})
        else:
            fora["erros"].append((i, f"situação «{b.get('status')}» — não mexo", it))
    if fora["pausar"]:
        erro = testar_escrita_ml(conta, tok, fora["pausar"][0]["item"], req)
        if erro:
            fora["erros"] += [(i["item"], f"o app NÃO pode escrever na {conta.upper()}: {erro}", i)
                              for i in fora["pausar"]]
            fora["pausar"] = []
    return fora


def testar_escrita_ml(conta, tok, item, req):
    """'' se o app PODE escrever nesta conta; senão o erro do ML.

    15/12: a exclusão deu 5 de 5 com «403: At least one policy returned
    UNAUTHORIZED» no PUT — o app não tinha permissão de escrita, e isso só
    apareceu no meio do lote. Aqui se descobre ANTES, com uma escrita que não
    muda nada: o status que o anúncio JÁ tem («active» num anúncio ativo)."""
    _r, erro = req("PUT", conta, tok, f"/items/{item}", None, {"status": "active"})
    return erro


def mudar_ml(conta, tok, item, status, req):
    """(ok, mensagem). status 'paused' ou 'active' — e só esses."""
    if status not in ("paused", "active"):
        return False, f"status «{status}» recusado"
    r, erro = req("PUT", conta, tok, f"/items/{item}", None, {"status": status})
    if erro:
        return False, erro
    novo = (r or {}).get("status")
    if novo and novo != status:
        return False, f"o ML respondeu status «{novo}»"
    return True, "pausado" if status == "paused" else "reativado"


ANTES_NO_AR = ("active", "NORMAL")     # ML e Shopee: o que estava no ar
# + o Full que perdeu só o Flex, e a variação zerada
# REGRA DO DONO (18/12): «todo anúncio do Full tem Flex, exceto quando o
# estoque físico acaba». Na reativação, o Flex de TODO Full da operação é
# religado — o que perdeu o Flex (flex), o que já estava sem (full_sem_flex)
# e o que ficou com ele (flex_pendente: o POST responde «already», ok).
FULL_SEM_FLEX = "full_sem_flex"
RELIGA_FLEX = (ANTES_FLEX, FULL_SEM_FLEX, FLEX_PENDENTE)
REATIVAVEIS = ANTES_NO_AR + (ANTES_ESTOQUE,) + RELIGA_FLEX
SEM_FISICO = "sem estoque físico — Flex não religado"
LOTE_SHOPEE = 50


def ler_shopee(cred, ids, chamar):
    """({item_id: anúncio}, {item_id: erro}) por get_item_base_info, 50 por
    vez. A ÚNICA leitura de status da Shopee (pausa e exclusão)."""
    lidos, erros = {}, {}
    ids = [str(i) for i in ids]
    for k in range(0, len(ids), LOTE_SHOPEE):
        lote = ids[k:k + LOTE_SHOPEE]
        corpo, erro = chamar(cred, "/api/v2/product/get_item_base_info",
                             {"item_id_list": ",".join(lote)})
        if erro:
            erros.update({i: f"não consegui ler: {erro}" for i in lote})
            continue
        for b in ((corpo or {}).get("response") or {}).get("item_list") or []:
            lidos[str(b.get("item_id"))] = b
    return lidos, erros


def conferir_shopee(loja, cred, itens, chamar):
    """Mesmo formato de `conferir_ml`. `chamar` = shopee_api.chamar. Só lê."""
    fora = {"pausar": [], "ja": [], "erros": []}
    com_var = [i for i in itens if str(i.get("variacao") or "").strip()]
    modelos = {}
    # TODAS AS VARIAÇÕES PEDIDAS (dono, 18/12): o anúncio sai inteiro (UNLIST),
    # em vez de ficar «ativo com estoque 0». O estoque de cada variação fica
    # guardado (só para conferência: o UNLIST não mexe nele).
    pedidas = {}
    for it in com_var:
        pedidas.setdefault(str(it["item"]), set()).add(str(it["variacao"]).strip())
    inteiros = set()
    for i, vs in pedidas.items():
        modelos[i] = modelos_shopee(cred, i, chamar)
        ms, erro = modelos[i]
        if not erro and ms and set(ms) <= vs:
            inteiros.add(i)
    base_int, erros_int = ler_shopee(cred, sorted(inteiros), chamar) if inteiros else ({}, {})
    for it in [x for x in com_var if str(x["item"]) in inteiros]:
        i, var = str(it["item"]), str(it["variacao"]).strip()
        b, ms = base_int.get(i), modelos[i][0]
        seller, shopee = _estoques(ms.get(var))
        if i in erros_int:
            fora["erros"].append((i, erros_int[i], it))
        elif b is None:
            fora["erros"].append((i, f"a {loja.upper()} não tem este anúncio", it))
        elif b.get("item_status") == "UNLIST":
            fora["ja"].append(it)
        elif any(_soma(_estoques(m)[1]) for m in ms.values()):
            fora["erros"].append((i, SHOPEE_FULL, it))
        elif b.get("item_status") == "NORMAL":
            # O estoque GUARDADO vence o de agora: a variação que o Studio já
            # zerou está em 0, e a reativação tem de devolver o de antes.
            try:
                guardado = int(float(it.get("estoque_antes") or 0))
            except (TypeError, ValueError):
                guardado = 0
            fora["pausar"].append({**it, "acao": "unlist", "status_antes": "NORMAL",
                                   "estoque_antes": guardado or _soma(seller)})
        else:
            fora["erros"].append((i, f"situação «{b.get('item_status')}» — não mexo", it))
    com_var = [x for x in com_var if str(x["item"]) not in inteiros]
    for it in com_var:
        i, var = str(it["item"]), str(it["variacao"]).strip()
        if i not in modelos:
            modelos[i] = modelos_shopee(cred, i, chamar)
        ms, erro = modelos[i]
        seller, shopee = _estoques(ms.get(var))
        if erro:
            fora["erros"].append((i, f"variação {var}: não consegui ler ({erro})", it))
        elif var not in ms:
            fora["erros"].append((i, f"a variação {var} não existe neste anúncio — não mexi", it))
        elif _soma(shopee):
            fora["erros"].append((i, SHOPEE_FULL, it))
        elif len(seller) > 1:
            fora["erros"].append((i, f"variação {var} tem estoque em {len(seller)} armazéns — não mexi", it))
        elif not _soma(seller):
            fora["erros"].append((i, f"variação {var} já estava com estoque 0 — não mexi", it))
        else:
            fora["pausar"].append({**it, "acao": "zerar", "status_antes": ANTES_ESTOQUE,
                                   "estoque_antes": _soma(seller)})
    por_id = {str(i["item"]): i for i in itens if not str(i.get("variacao") or "").strip()}
    lidos, erros = ler_shopee(cred, list(por_id), chamar)
    fora["erros"].extend((i, m, por_id.get(i)) for i, m in erros.items())
    for i, it in por_id.items():
        if i in erros:
            continue
        b = lidos.get(i)
        if b is None:
            fora["erros"].append((i, f"a {loja.upper()} não tem este anúncio", it))
        elif b.get("item_status") == "UNLIST":
            fora["ja"].append(it)
        elif _soma(_estoques(b)[1]):
            fora["erros"].append((i, SHOPEE_FULL, it))
        elif b.get("item_status") == "NORMAL":
            fora["pausar"].append({**it, "status_antes": "NORMAL"})
        else:
            fora["erros"].append((i, f"situação «{b.get('item_status')}» — não mexo", it))
    return fora


def mudar_shopee(cred, itens, tirar, escrever):
    """[(it, ok, msg)] de UM lote de até 50. Lê success_list E failure_list:
    o que não aparece em nenhuma das duas é falha, não sucesso."""
    corpo = {"item_list": [{"item_id": int(i["item"]), "unlist": bool(tirar)} for i in itens]}
    r, erro = escrever(cred, "/api/v2/product/unlist_item", corpo)
    if erro:
        return [(i, False, erro) for i in itens]
    resp = (r or {}).get("response") or {}
    oks = {str(x.get("item_id")) for x in resp.get("success_list") or []}
    ruins = {str(x.get("item_id")): ", ".join(f"{v}" for k, v in x.items() if k != "item_id")
             for x in resp.get("failure_list") or []}
    verbo = "pausado" if tirar else "reativado"
    return [(i, True, verbo) if str(i["item"]) in oks
            else (i, False, ruins.get(str(i["item"])) or "a Shopee não confirmou")
            for i in itens]


# CANCELAR A REATIVAÇÃO (dono, 21/12): a linha ganha `reativado_em` =
# «NÃO REATIVAR · data · quem» e perde `reativar_em`. Quem pergunta «vai
# reativar?» (a rotina, o «Reativar os N», a tela) deixa de pegá-la; quem
# pergunta «já voltou ao ar?» (`reativado`) continua vendo-a desativada.
NAO_REATIVAR = "NÃO REATIVAR"


def cancelada(r):
    """A reativação desta linha foi cancelada na tela. Pura."""
    return str(r.get("reativado_em") or "").strip().startswith(NAO_REATIVAR)


def reativado(r):
    """A linha VOLTOU ao ar pelo Studio (não conta a reativação cancelada). Pura."""
    return bool(str(r.get("reativado_em") or "").strip()) and not cancelada(r)


def hora_de_reativar(r, fuso):
    """Quando o Studio VAI reativar a linha — datetime — ou None (não vai:
    já reativada, cancelada, nunca esteve no ar antes, sem data válida).
    A MESMA regra da rotina (`a_reativar`) e da tela «Reativação
    programada»: se as duas discordassem, a tela mentiria. Pura."""
    if str(r.get("reativado_em") or "").strip():
        return None                      # reativada OU cancelada
    if str(r.get("status_antes") or "") not in REATIVAVEIS:
        return None                      # «já estava desativado / com estoque 0»
    try:
        return datetime.strptime(str(r.get("reativar_em") or "").strip(), FORMATO).replace(tzinfo=fuso)
    except ValueError:
        return None


def a_reativar(registros, agora):
    """As linhas da memória cuja hora chegou e que ainda não foram reativadas.
    Só o que o Studio pausou e estava ativo antes. Pura."""
    fora = []
    for i, r in enumerate(registros, 2):
        hora = hora_de_reativar(r, agora.tzinfo)
        if hora is not None and hora <= agora:
            fora.append({**r, "_linha": i})
    return fora


def pendentes(registros):
    """O que o Studio pausou e ainda não reativou (para «Reativar agora»).
    A cancelada fica de fora: «Reativar os N» não a pega."""
    return [{**r, "_linha": i} for i, r in enumerate(registros, 2)
            if str(r.get("status_antes") or "") in REATIVAVEIS
            and not str(r.get("reativado_em") or "").strip()]


def faixas_cancelar(linhas, agora, quem):
    """O corpo do batch_update que CANCELA a reativação: `reativar_em`
    vazio e `reativado_em` = NÃO REATIVAR. Nunca «vazio = agora»: na tela
    da Reativação, apagar a data reativava NA HORA. Pura."""
    ia, ib = COLUNAS.index("reativar_em"), COLUNAS.index("reativado_em")
    ca, cb = chr(ord("A") + ia), chr(ord("A") + ib)
    marca = f"{NAO_REATIVAR} · {agora.strftime(FORMATO)}" + (f" · {quem}" if quem else "")
    return [{"range": f"{ca}{l}:{cb}{l}", "values": [["", marca]]} for l in linhas]


def cancelar_reativacao(linhas, agora, quem=""):
    """Grava o cancelamento (uma escrita só para todas as linhas)."""
    if linhas:
        _aba().batch_update(faixas_cancelar(linhas, agora, quem), value_input_option="RAW")


def linha_da_memoria(lote, conta, it, quem, agora, reativar_em):
    """Anúncio que o Studio ACABOU de pausar. A reativação da linha vence a
    geral (`it["reativar_em"]`, editada por linha na tela)."""
    plat = "ML" if conta.startswith("ml") else "Shopee"
    return [lote, plat, conta, it["item"], it.get("titulo", "")[:120],
            it.get("status_antes", ""), agora.strftime(FORMATO), quem,
            it.get("reativar_em") or reativar_em, "", "", "",
            str(it.get("variacao") or ""), it.get("estoque_antes", "")]


def linha_agendada(lote, conta, it, quem, reativar_em):
    """Anúncio com desativação PROGRAMADA: ainda não foi pausado, então não
    tem status de antes. `rodar_agendado` confere e pausa na hora. Pura."""
    plat = "ML" if conta.startswith("ml") else "Shopee"
    return [lote, plat, conta, it["item"], it.get("titulo", "")[:120], "", "", quem,
            it.get("reativar_em") or reativar_em, "", "", it["desativar_em"],
            str(it.get("variacao") or ""), ""]


def _hora(txt, fuso):
    try:
        return datetime.strptime(str(txt or "").strip(), FORMATO).replace(tzinfo=fuso)
    except ValueError:
        return None


def a_pausar(registros, agora):
    """Linhas programadas cuja hora chegou e que ainda não rodaram. Pura."""
    fora = []
    for i, r in enumerate(registros, 2):
        if str(r.get("pausado_em") or "").strip() or str(r.get("resultado") or "").strip():
            continue
        h = _hora(r.get("pausar_em"), agora.tzinfo)
        if h and h <= agora:
            fora.append({**r, "_linha": i, "item": str(r.get("item"))})
    return fora


def faixas_pausado(marcas, agora):
    """[(linha, status_antes, resultado[, estoque_antes])] → batch_update de F:G
    (antes, pausado em), K (resultado) e N (o estoque da variação zerada —
    18/12: sem ele o programado reativava com 0). Pausado em = status_antes
    preenchido (o Flex tirado também conta). Pura."""
    fora = []
    col_e = chr(ord("A") + COLUNAS.index("estoque_antes"))
    for m in marcas:
        l, antes, res = m[:3]
        fora.append({"range": f"F{l}:G{l}",
                     "values": [[antes, agora.strftime(FORMATO)
                                 if antes and antes != FLEX_PENDENTE else ""]]})
        fora.append({"range": f"K{l}:K{l}", "values": [[res]]})
        if len(m) > 3 and str(m[3]) != "":
            fora.append({"range": f"{col_e}{l}:{col_e}{l}", "values": [[m[3]]]})
    return fora


def operacoes(registros):
    """[(nome, n pendentes)] na ordem em que apareceram. Pura."""
    cont = {}
    for r in pendentes(registros):
        cont[str(r.get("lote") or "")] = cont.get(str(r.get("lote") or ""), 0) + 1
    return list(cont.items())


# ── Memória (planilha do Studio) ──────────────────────────────────────────────
def _aba():
    import gspread
    import sheets as _sh
    pl = _sh.planilha()
    try:
        a = pl.worksheet(ABA)
    except gspread.exceptions.WorksheetNotFound:
        a = pl.add_worksheet(title=ABA, rows=10, cols=len(COLUNAS))
        a.append_row(list(COLUNAS), value_input_option="RAW")
        return a
    if len(a.row_values(1)) < len(COLUNAS):     # aba de antes de 17/12
        fim = chr(ord("A") + len(COLUNAS) - 1)
        a.update(f"A1:{fim}1", [list(COLUNAS)], value_input_option="RAW")
    return a


def memoria():
    return __import__("sheets").para_ler(_aba).get_all_records(value_render_option="UNFORMATTED_VALUE")


def anotar(linhas):
    if linhas:
        _aba().append_rows(linhas, value_input_option="RAW")


def faixas_reativado(marcas, agora):
    """[(linha, resultado)] → o corpo do batch_update. Pura. Uma escrita para
    todas: a planilha aceita ~60 escritas por minuto, e são centenas."""
    i = COLUNAS.index("reativado_em")
    col, fim = chr(ord("A") + i), chr(ord("A") + i + 1)
    return [{"range": f"{col}{l}:{fim}{l}",
             "values": [[agora.strftime(FORMATO) if r == "reativado" else "", r]]}
            for l, r in marcas]


def marcar_pausados(marcas, agora):
    if marcas:
        _aba().batch_update(faixas_pausado(marcas, agora), value_input_option="RAW")


def mudar_reativar_em(linhas, quando):
    """Reprograma a reativação de linhas da memória (aba Reativação)."""
    i = COLUNAS.index("reativar_em")
    col = chr(ord("A") + i)
    if linhas:
        _aba().batch_update([{"range": f"{col}{l}:{col}{l}", "values": [[q]]}
                             for l, q in zip(linhas, quando)], value_input_option="RAW")


def marcar_reativados(marcas, agora):
    if marcas:
        _aba().batch_update(faixas_reativado(marcas, agora), value_input_option="RAW")


# ── Threads ───────────────────────────────────────────────────────────────────
ANOTAR_A_CADA = 20     # memória gravada aos poucos: reinício não a perde inteira


def log_railway(msg):
    """Linha no log do Railway, JÁ (stderr + flush): o print puro ficava no
    buffer e o deploy de 15/12 o perdeu (`excluir_anuncios_ml.log_railway`)."""
    import sys
    print(msg, file=sys.stderr, flush=True)


PAUSA_ITEM = 0.3      # entre um anúncio e outro do ML (o limite de 15/12)


def req_de_fundo(conta, base=None):
    """O `requisitar` da tarefa em segundo plano: espera longa no 429 (#348),
    e a tela mostra «aguardando o ML (x s)». Sem session_state."""
    def _aviso(seg):
        with _TRAVA:
            if conta in _ANDAMENTO:
                _ANDAMENTO[conta]["esperando"] = seg

    def _req(metodo, c, tok, caminho, params=None, corpo=None):
        return (base or _ml.requisitar)(metodo, c, tok, caminho, params, corpo,
                                        espera_longa=True, ao_esperar=_aviso)
    return _req


def _mudar_um_ml(conta, tok, it, status, req, fisico=None):
    """Pausa/reativa o anúncio, ou zera/devolve a variação, ou mexe no Flex —
    pelo que a conferência (ou a memória) diz que esta linha é."""
    antes = str(it.get("status_antes") or "")
    if it.get("acao") == "zerar" or (status == "active" and antes == ANTES_ESTOQUE):
        q = 0 if status == "paused" else int(float(it.get("estoque_antes") or 0))
        return mudar_estoque_variacao(conta, tok, it["item"], it.get("variacao"), q, req)
    if status == "active" and antes in RELIGA_FLEX:
        q = fisico(conta, it["item"], it.get("variacao")) if fisico else None
        if q is not None and q <= 0:
            return False, SEM_FISICO
        okk, m = mudar_flex(conta, tok, it["item"], True, req)
        return okk, m + (" · estoque físico desconhecido" if q is None else f" · estoque físico {q}")
    if it.get("acao") == "flex" or antes == ANTES_FLEX:
        return mudar_flex(conta, tok, it["item"], status == "active", req)
    return mudar_ml(conta, tok, it["item"], status, req)


def fisico_do_anuncio(indice, produtos, movs, conta, item, variacao=""):
    """O estoque FÍSICO do produto do anúncio, pelo cadastro do estoque, ou
    None quando o Studio não sabe. Pura. O anúncio vira produto pelo índice
    (SKU da plataforma = sku do cadastro; senão o código do produto), e
    anúncio sem variação na linha soma todas as variações dele."""
    import estoque as _es
    import indice_anuncios as _ix
    nome = _ix.NOME.get(conta, conta.upper())
    var = str(variacao or "").strip()
    linhas = [l for l in indice if str(l[1]).strip().upper() == nome and str(l[2]) == str(item)
              and (not var or str(l[3]) == var)]
    if not linhas:
        return None
    vivos = _es.ativos(produtos)
    saldo = _es.saldos(movs)
    total = 0
    for l in linhas:
        sku = str(l[6] or "").strip().upper()
        ps = [p for p in vivos if sku and str(p.get("sku") or "").strip().upper() == sku]
        cod = _es.limpar_codigo(l[10])
        if not ps and cod:
            ps = [p for p in vivos if cod in _es.codigos_do_produto(p)]
        if not ps:
            return None
        total += sum(saldo.get((str(p.get("id")), _es.FISICO), 0) for p in ps)
    return total


def _fisico_padrao(log=None):
    """A função (conta, item, variação) → físico | None, lida UMA vez."""
    try:
        import estoque as _es
        import indice_anuncios as _ix
        ix = _ix.ler_aba()
        prods, movs, _c = _es._carregar_sem_cache()
    except Exception as e:
        if log:
            log(f"Flex: não li o estoque físico ({type(e).__name__}) — religo e digo «desconhecido».")
        return lambda conta, item, var: None
    return lambda conta, item, var: fisico_do_anuncio(ix, prods, movs, conta, item, var)


def executor(conta, credencial, status, req=None, escrever=None, chamar=None, fisico=None):
    """A função que muda UM lote desta conta: [it] → [(it, ok, msg)]."""
    if conta.startswith("ml"):
        req = req or req_de_fundo(conta)

        caixa = {}

        def fis(c, i, v):                  # lido só se alguém religa Flex
            if "f" not in caixa:
                caixa["f"] = fisico or _fisico_padrao(log_railway)
            return caixa["f"](c, i, v)

        def f(lote):
            import time as _tm
            if PAUSA_ITEM:
                _tm.sleep(PAUSA_ITEM)
            return [(it, *_mudar_um_ml(conta, credencial, it, status, req, fis)) for it in lote]
        return f, 1
    import shopee_api as _sp
    escrever = escrever or _sp.escrever
    chamar = chamar or _sp.chamar

    feito = {}                     # item → (ok, msg): o UNLIST por variação vale UMA vez por anúncio

    def g(lote):
        inteiro = [it for it in lote if eh_unlist_inteiro(it)]
        var = [it for it in lote if str(it.get("variacao") or "").strip() and it not in inteiro]
        resto = [it for it in lote if not str(it.get("variacao") or "").strip()]
        res = {id(it): (it, ok_, m) for it, ok_, m in
               (mudar_shopee(credencial, resto, status == "paused", escrever) if resto else [])}
        novos = list({str(it["item"]): it for it in inteiro if str(it["item"]) not in feito}.values())
        for it, ok_, m in (mudar_shopee(credencial, novos, status == "paused", escrever) if novos else []):
            feito[str(it["item"])] = (ok_, m)
        for it in inteiro:
            ok_, m = feito[str(it["item"])]
            m += " (anúncio inteiro: todas as variações pedidas)" if ok_ else ""
            if ok_ and status == "active":
                # A volta devolve o estoque guardado de cada variação (o UNLIST
                # da regra nova pode ter vindo depois de uma zeragem).
                try:
                    q = int(float(it.get("estoque_antes") or 0))
                except (TypeError, ValueError):
                    q = 0
                if q > 0:
                    ok_, m2 = mudar_estoque_shopee(credencial, it["item"], it["variacao"], q,
                                                   escrever, chamar)
                    m = f"{m} · {m2}"
            res[id(it)] = (it, ok_, m)
        for it in var:
            q = 0 if status == "paused" else int(float(it.get("estoque_antes") or 0))
            res[id(it)] = (it, *mudar_estoque_shopee(credencial, it["item"], it["variacao"], q,
                                                     escrever, chamar))
        return [res[id(it)] for it in lote]
    return g, LOTE_SHOPEE


def eh_unlist_inteiro(it):
    """Linha de VARIAÇÃO da Shopee que sai pelo UNLIST do anúncio inteiro
    (todas as variações pedidas — dono, 18/12): na ida, `acao` = "unlist";
    na volta, a memória a guarda com status_antes NORMAL. Pura."""
    if not str(it.get("variacao") or "").strip():
        return False
    return it.get("acao") == "unlist" or str(it.get("status_antes") or "") == "NORMAL"


def item_do_erro(e, por_id):
    """O item (linha) de um erro da conferência. 18/12: o erro vinha só com o
    nº do anúncio, e as variações do mesmo anúncio caíam TODAS na última
    (por_id guarda uma por anúncio) — 307 linhas da Shopee com a mensagem de
    outra variação, e o «Tentar de novo» repetiria uma e pularia as outras.
    Agora a conferência devolve o próprio item como 3º elemento. Pura."""
    if len(e) > 2 and isinstance(e[2], dict):
        return e[2]
    return por_id.get(str(e[0])) or {"item": str(e[0])}


def _trabalhar(conta, tok, itens, status, req, ao_terminar, escrever=None, log=None,
               conferir=None):
    """`ao_terminar([(it, ok, msg)])` recebe os resultados em pedaços de
    ANOTAR_A_CADA — uma escrita na planilha por pedaço, não por anúncio.
    `conferir(itens)` (17/12): lê o status REAL antes de pausar, DENTRO da
    thread — o que já estava pausado ou deu erro vira resultado, não some."""
    log = log or log_railway
    verbo = "Desativar" if status == "paused" else "Reativar"
    log(f"{verbo} {conta.upper()}: começou, {len(itens)} anúncio(s)")
    buf, todos = [], []

    def _descarregar():
        if not buf:
            return
        todos.extend(buf)
        try:
            ao_terminar(list(buf))
        except Exception as e:
            with _TRAVA:
                _ANDAMENTO[conta]["resultados"].extend(
                    (it["item"], "", False, f"mudou no ML, mas não anotei: {type(e).__name__}")
                    for it, okk, _m in buf if okk)
        buf.clear()

    if conferir:
        try:
            conf = conferir(itens)
        except Exception as e:
            conf = {"pausar": [], "ja": [], "erros": [(i["item"], f"a conferência caiu: "
                                                                  f"{type(e).__name__}")
                                                       for i in itens]}
        por_id = {str(i["item"]): i for i in itens}
        with _TRAVA:
            a = _ANDAMENTO[conta]
            for it in conf["ja"]:
                a["feitos"] += 1
                a["resultados"].append((it["item"], it.get("titulo", ""), False,
                                        "já estava desativado — o Studio não mexeu"))
                buf.append((it, False, "já estava desativado — o Studio não mexeu"))
            for e in conf["erros"]:
                i, motivo = e[0], e[1]
                it = item_do_erro(e, por_id)
                a["feitos"] += 1
                a["resultados"].append((i, it.get("titulo", ""), False, motivo))
                buf.append((it, False, motivo))
        itens = conf["pausar"]
    fazer, tam = executor(conta, tok, status, req, escrever)
    for k in range(0, len(itens), tam):
        lote = itens[k:k + tam]
        try:
            res = fazer(lote)
        except Exception as e:
            res = [(it, False, f"caiu: {type(e).__name__}") for it in lote]
        for it, ok, msg in res:
            with _TRAVA:
                a = _ANDAMENTO[conta]
                a["feitos"] += 1
                a["resultados"].append((it["item"], it.get("titulo", ""), ok, msg))
            buf.append((it, ok, msg))
        if len(buf) >= ANOTAR_A_CADA:
            _descarregar()
    _descarregar()
    _no_indice(conta, status, todos, log)
    with _TRAVA:
        a = _ANDAMENTO[conta]
        a["rodando"] = False
        ruins = sum(1 for r in a["resultados"] if not r[2])
        log(f"{verbo} {conta.upper()}: TERMINOU, {a['feitos']}/{a['total']}, {ruins} sem mudar")


def _no_indice(conta, status, res, log):
    """O resultado vai para o índice de anúncios na hora (Triagem, 18/12).
    Uma escrita por conta e por rodada; nunca derruba a ação."""
    try:
        import indice_anuncios as _ix
        _ix.registrar_acao(conta, status, res, log)
    except Exception as e:
        log(f"Índice: não atualizei pela ação ({type(e).__name__}).")


def sem_acesso(conta, itens, erro, status="paused"):
    """Conta sem token/credencial vira ERRO por anúncio — nunca silêncio."""
    with _TRAVA:
        _ANDAMENTO[conta] = {"total": len(itens), "feitos": len(itens), "rodando": False,
                             "acao": status,
                             "resultados": [(i["item"], i.get("titulo", ""), False,
                                             f"não mexi: sem acesso ({erro})") for i in itens]}


def disparar(por_conta, tokens, status, ao_terminar, req=None, escrever=None, log=None,
             conferir=None):
    """`tokens`: {conta: token do ML | credencial da Shopee}, buscados na
    thread da tela. Conta com itens e sem acesso vira erro (`sem_acesso`).
    `conferir`: {conta: função(itens) → conferência} — roda na thread."""
    threads = []
    for conta, itens in por_conta.items():
        if not itens:
            continue
        if conta not in tokens:
            sem_acesso(conta, itens, "acesso não buscado", status)
            continue
        with _TRAVA:
            if (_ANDAMENTO.get(conta) or {}).get("rodando"):
                continue
            _ANDAMENTO[conta] = {"total": len(itens), "feitos": 0, "resultados": [],
                                 "rodando": True, "acao": status}
        t = threading.Thread(target=_trabalhar,
                             args=(conta, tokens[conta], itens, status, req, ao_terminar,
                                   escrever, log, (conferir or {}).get(conta)),
                             daemon=True)
        t.start()
        threads.append(t)
    return threads


def andamento():
    with _TRAVA:
        return {c: {**a, "resultados": list(a["resultados"])} for c, a in _ANDAMENTO.items()}


def acesso(conta):
    """(token do ML | credencial da Shopee, erro). Na thread da tela."""
    if conta.startswith("ml"):
        return _ml.token(conta)
    import shopee_api as _sp
    return _sp.credencial_da_loja(conta)


# ── Reativação agendada (fechar_expediente) ───────────────────────────────────
def conferidor(conta, cred, req=None, chamar=None):
    """A conferência de UMA conta: itens → {pausar, ja, erros}. Só lê (e o
    teste de escrita do ML, que não muda nada)."""
    if conta.startswith("ml"):
        uid = _uid(conta)
        return lambda its: conferir_ml(conta, cred, uid, its, req or req_de_fundo(conta))
    import shopee_api as _sp
    return lambda its: conferir_shopee(conta, cred, its, chamar or _sp.chamar)


def pausar_agendados(regs, agora, log, simular=False, req=None, escrever=None, chamar=None):
    """Desativa o que estava PROGRAMADO e venceu: confere o status de agora,
    pausa o que está no ar, e grava o status de antes. (ok, falhas)."""
    venc = a_pausar(regs, agora)
    if not venc:
        return 0, 0
    oks = falhas = 0
    marcas = []
    por_conta = {}
    for r in venc:
        por_conta.setdefault(str(r.get("conta")), []).append(r)
    for conta, its in por_conta.items():
        if simular:
            log(f"  [simulado] desativaria {len(its)} anúncio(s) da {conta.upper()}")
            continue
        cred, erro = acesso(conta)
        if erro:
            marcas += [(r["_linha"], "", f"sem acesso ({erro})") for r in its]
            falhas += len(its)
            continue
        conf = conferidor(conta, cred, req, chamar)(its)
        marcas += [(r["_linha"], "paused" if conta.startswith("ml") else "UNLIST",
                    "já estava desativado") for r in conf["ja"]]
        por_id = {r["item"]: r for r in its}
        for e in conf["erros"]:
            r = item_do_erro(e, por_id)
            if "_linha" in r:
                m = e[1]
                marcas.append((r["_linha"], FULL_SEM_FLEX if str(m).startswith(NADA_FULL) else "", m))
        falhas += len(conf["erros"])
        fazer, tam = executor(conta, cred, "paused", req, escrever)
        feitos = [(r, False, "já estava desativado") for r in conf["ja"]]
        for k in range(0, len(conf["pausar"]), tam):
            for r, ok, msg in fazer(conf["pausar"][k:k + tam]):
                feitos.append((r, ok, msg))
                marcas.append((r["_linha"], r["status_antes"] if ok
                               else FLEX_PENDENTE if r.get("acao") == "flex" else "",
                               ("pausado" if r.get("acao") != "flex" else msg) if ok else msg,
                               r.get("estoque_antes", "") if ok else ""))
                oks += ok
                falhas += not ok
        _no_indice(conta, "paused", feitos, log)
    try:
        marcar_pausados(marcas, agora)
    except Exception as e:
        log(f"  Pausas: desativei, mas não anotei {len(marcas)} ({type(e).__name__}).")
    log(f"Pausas programadas: {oks} desativado(s), {falhas} sem mudar.")
    return oks, falhas


# ── ESTOQUE QUE VOLTOU SOZINHO (Triagem, 18/12) ─────────────────────────────
# O dono não confirmou se o Bling (ou outra integração) sincroniza estoque
# com ML/Shopee. A cada rodada, a variação zerada e não reativada é RELIDA;
# estoque > 0 vira aviso na memória (coluna resultado) e no log — UMA vez,
# e o Studio NÃO zera de novo (zerar em laço brigaria com a integração).
ESTOQUE_VOLTOU = "ESTOQUE VOLTOU"
TETO_ZERADAS = 200            # leituras por rodada (a Shopee lê 1 anúncio por chamada)
RODADA_MIN = 15               # o cron do Fim de Expediente (*/15)


def fatia_da_rodada(alvo, agora, teto=TETO_ZERADAS):
    """(fatia, nº da fatia, total de fatias). O RODÍZIO (Triagem, 01/01): com
    3.418 a conferir e teto de 200, `alvo[:200]` relia as MESMAS 200 a cada
    rodada — a que segue em 0 não é marcada — e as outras ~3.200 nunca eram
    conferidas. A fatia sai do relógio (cada rodada de 15 min pega a
    seguinte), sem gravar nada e sem chamada a mais: continua ≤ `teto`.
    Rodada pulada (a anterior ainda rodando) pula a fatia dela, que volta no
    ciclo seguinte. Pura."""
    if len(alvo) <= teto:
        return alvo, 1, 1
    n = -(-len(alvo) // teto)
    k = int(agora.timestamp() // (RODADA_MIN * 60)) % n
    return alvo[k * teto:(k + 1) * teto], k + 1, n


def _aviso_fatia(rotulo, total, k, n):
    return (f"{rotulo}: {total} a conferir; confiro a fatia {k} de {n} nesta rodada "
            f"(todas em ~{n * RODADA_MIN / 60:.1f} h).")


def zeradas_a_conferir(registros, agora=None):
    """[registro + _linha] das variações zeradas, não reativadas e ainda sem
    aviso. Pura.

    A QUE JÁ VENCEU fica de fora (01/01): passada a hora de reativar, quem
    devolve o estoque é o PRÓPRIO Studio. Na reativação de 01/01, nove
    variações da ML2 voltaram pelo Studio, a releitura caiu no 401 e, na
    rodada seguinte, esta conferência acusou «alguma integração»."""
    def venceu(r):
        h = hora_de_reativar(r, agora.tzinfo) if agora is not None else None
        return h is not None and h <= agora
    return [{**r, "_linha": i, "item": str(r.get("item"))} for i, r in enumerate(registros, 2)
            if str(r.get("status_antes") or "") == ANTES_ESTOQUE
            and str(r.get("variacao") or "").strip()
            and not reativado(r)
            and not str(r.get("resultado") or "").startswith((ESTOQUE_VOLTOU, ACEITO))
            and not venceu(r)]


def aceitos_a_conferir(registros):
    """[registro + _linha] das variações da Shopee cuja zeragem a Shopee
    ACEITOU sem a releitura confirmar: as de hoje (texto antigo, gravadas
    como falha) e as novas (gravadas como zeradas, «pedido aceito»). Só as
    que têm o estoque de antes guardado. Pura."""
    fora = []
    for i, r in enumerate(registros, 2):
        res = str(r.get("resultado") or "")
        antes = str(r.get("status_antes") or "")
        if (not str(r.get("conta") or "").startswith("shp") or not str(r.get("variacao") or "").strip()
                or reativado(r)):
            continue
        try:
            guardado = int(float(r.get("estoque_antes") or 0))
        except (TypeError, ValueError):
            guardado = 0
        velho = (res.startswith(SEM_EFEITO_VELHO) and not antes
                 and not str(r.get("pausado_em") or "").strip())
        novo = res.startswith(ACEITO) and antes == ANTES_ESTOQUE
        if guardado > 0 and (velho or novo):
            fora.append({**r, "_linha": i, "item": str(r.get("item")), "_guardado": guardado})
    return fora


def marcas_dos_aceitos(alvo, atual):
    """[(linha, status_antes, resultado, estoque_antes)] para `faixas_pausado`:
    0 agora → zerada (pausado em = agora); > 0 → volta a ser falha que o
    «Tentar de novo» repete, com o estoque guardado; sem leitura → nada. Pura."""
    fora = []
    for r in alvo:
        q = atual.get((r["item"], str(r["variacao"])))
        if q is None:
            continue
        if q == 0:
            fora.append((r["_linha"], ANTES_ESTOQUE,
                         f"variação {r['variacao']} zerada (a rotina conferiu)", r["_guardado"]))
        else:
            fora.append((r["_linha"], "",
                         f"a rotina conferiu: a variação {r['variacao']} continua com {q} — não zerou",
                         r["_guardado"]))
    return fora


def conferir_aceitos(regs, agora, log, chamar=None, marcar=None):
    """Relê as zeragens aceitas e confirma (ou devolve). Nº de linhas marcadas."""
    marcar = marcar or marcar_pausados
    alvo = aceitos_a_conferir(regs)
    if not alvo:
        return 0
    if len(alvo) > TETO_ZERADAS:
        total = len(alvo)
        alvo, k, n = fatia_da_rodada(alvo, agora)
        log(_aviso_fatia("Zeragens aceitas", total, k, n))
    marcas = []
    por_conta = {}
    for r in alvo:
        por_conta.setdefault(str(r.get("conta")), []).append(r)
    for conta, rs in por_conta.items():
        cred, erro = acesso(conta)
        if erro:
            log(f"Zeragens aceitas {conta.upper()}: sem acesso ({erro}).")
            continue
        marcas += marcas_dos_aceitos(rs, estoque_atual(conta, cred, rs, chamar=chamar))
    if marcas:
        marcar(marcas, agora)
    ok_ = sum(1 for m in marcas if m[1] == ANTES_ESTOQUE)
    log(f"Zeragens aceitas: {ok_} confirmada(s) em 0, {len(marcas) - ok_} ainda com estoque.")
    return len(marcas)


def aviso_voltou(variacao, qtd):
    return (f"{ESTOQUE_VOLTOU}: a variação {variacao} está com {qtd} sem o Studio reativar — "
            "alguma integração está sincronizando")


def estoque_atual(conta, cred, regs, req=None, chamar=None):
    """{(item, variação): estoque | None} de agora. None = não deu para ler."""
    fora = {}
    if conta.startswith("ml"):
        req = req or req_de_fundo(conta)
        lidos, _f = _ml.ler_anuncios(conta, cred, sorted({r["item"] for r in regs}),
                                     "id,variations", req)
        for r in regs:
            v = next((x for x in (lidos.get(r["item"]) or {}).get("variations") or []
                      if str(x.get("id")) == str(r["variacao"])), None)
            fora[(r["item"], str(r["variacao"]))] = (None if v is None
                                                     else int(v.get("available_quantity") or 0))
        return fora
    import shopee_api as _sp
    chamar = chamar or _sp.chamar
    lidos = {}
    for r in regs:
        if r["item"] not in lidos:
            lidos[r["item"]] = modelos_shopee(cred, r["item"], chamar)
        ms, erro = lidos[r["item"]]
        m = ms.get(str(r["variacao"]))
        fora[(r["item"], str(r["variacao"]))] = (None if erro or m is None
                                                 else _soma(_estoques(m)[0]))
    return fora


def conferir_zeradas(regs, log, req=None, chamar=None, marcar=None, agora=None):
    """Relê as variações zeradas; o estoque que voltou vira aviso. Nº de avisos."""
    marcar = marcar or marcar_resultado
    alvo = zeradas_a_conferir(regs, agora)          # sem `agora`, ninguém sai por vencido
    if len(alvo) > TETO_ZERADAS:
        total = len(alvo)
        if agora is None:
            import placar_core as _pc
            agora = _pc.agora_br()
        alvo, k, n = fatia_da_rodada(alvo, agora)
        log(_aviso_fatia("Variações zeradas", total, k, n))
    por_conta = {}
    for r in alvo:
        por_conta.setdefault(str(r.get("conta")), []).append(r)
    marcas = []
    for conta, rs in por_conta.items():
        cred, erro = acesso(conta)
        if erro:
            continue
        atual = estoque_atual(conta, cred, rs, req, chamar)
        for r in rs:
            q = atual.get((r["item"], str(r["variacao"])))
            if q:
                msg = aviso_voltou(r["variacao"], q)
                log(f"  {conta.upper()} {r['item']}: {msg}")
                marcas.append((r["_linha"], msg))
    if marcas:
        marcar(marcas)
    return len(marcas)


def marcar_resultado(marcas):
    col = chr(ord("A") + COLUNAS.index("resultado"))
    _aba().batch_update([{"range": f"{col}{l}:{col}{l}", "values": [[m]]} for l, m in marcas],
                        value_input_option="RAW")


# ── REFAZER SÓ OS QUE DERAM ERRO (dono, 18/12) ───────────────────────────────
# O motivo vem gravado na memória (`resultado`). O que não adianta repetir
# fica de fora — repetir só gastaria chamada e encheria a lista.
NAO_REPETE = ("under_review", "closed", "já estava desativado", "já estava com estoque 0",
              "not_modifiable", "não existe", "não é da", "não tem este anúncio", NADA_FULL,
              "não mexido", "não mexo", "situação «", SEM_FISICO, "nada mudou", ESTOQUE_VOLTOU,
              SEM_EFEITO_VELHO)       # esperam a conferência da rotina (conferir_aceitos)


def adianta_repetir(motivo):
    m = str(motivo or "").strip().lower()
    return bool(m) and not any(p.lower() in m for p in NAO_REPETE)


def erros_da_desativacao(registros):
    """(nome da última operação com erro, [registro + _linha]) — as linhas que
    NÃO mudaram ao desativar (tela ou programado) e que adianta repetir. Pura."""
    fora = [{**r, "_linha": i, "item": str(r.get("item"))} for i, r in enumerate(registros, 2)
            if str(r.get("status_antes") or "") in ("", FLEX_PENDENTE)
            and not str(r.get("pausado_em") or "").strip()
            and not str(r.get("reativado_em") or "").strip()
            and adianta_repetir(r.get("resultado"))]
    if not fora:
        return "", []
    ultima = str(fora[-1].get("lote") or "")
    return ultima, [r for r in fora if str(r.get("lote") or "") == ultima]


def erros_da_reativacao(pendentes_):
    """As pendentes cuja última tentativa de reativar falhou e adianta repetir. Pura."""
    return [r for r in pendentes_ if adianta_repetir(r.get("resultado"))]


def rodar_agendado(agora, log, simular=False, req=None, escrever=None):
    """Desativa e reativa o que venceu. Síncrono: roda fora do Studio.
    Devolve (ok, falhas) da reativação."""
    try:
        regs = memoria()
    except Exception as e:
        log(f"Pausas: não li a memória ({type(e).__name__}).")
        return 0, 0
    try:
        pausar_agendados(regs, agora, log, simular, req, escrever)
    except Exception as e:
        log(f"Pausas programadas: caíram ({type(e).__name__}).")
    # POUCO ESTOQUE (21/12): o anúncio de um grupo ativo tem o estoque posto
    # pelo próprio Studio. A reativação o devolveria com o estoque FICTÍCIO
    # (venderia o que não existe); as conferências de zeragem o acusariam
    # de «ESTOQUE VOLTOU» e o mandariam ao «Tentar de novo». As três o tiram
    # — e, sem ler os grupos, as três esperam a próxima rodada (15 min).
    try:
        import pouco_estoque as _pe
        estado_pe = _pe.ler_estado()
    except Exception as e:
        log(f"Pausas: não li o Pouco estoque ({type(e).__name__}) — reativação e conferências adiadas.")
        return 0, 0
    livres, tirados = _pe.tirar_controlados(regs, estado_pe)
    no_grupo = {id(r) for r in regs} - {id(r) for r in livres}
    if not simular:
        try:
            conferir_aceitos(_sem_linhas(regs, no_grupo), agora, log)
        except Exception as e:
            log(f"Zeragens aceitas: não conferi ({type(e).__name__}).")
        try:
            conferir_zeradas(_sem_linhas(regs, no_grupo), log, req, agora=agora)
        except Exception as e:
            log(f"Variações zeradas: não conferi ({type(e).__name__}).")
    try:
        venc = a_reativar(_sem_linhas(regs, no_grupo), agora)
        presos = len(a_reativar(regs, agora)) - len(venc) if tirados else 0
    except Exception as e:
        log(f"Pausas: não li a memória ({type(e).__name__}).")
        return 0, 0
    if presos:
        log(f"Pausas: {presos} linha(s) no Pouco estoque — não reativo (o grupo controla o estoque).")
    if not venc:
        return 0, 0
    oks = falhas = 0
    marcas = []
    por_conta = {}
    for r in venc:
        por_conta.setdefault(str(r.get("conta")), []).append({**r, "item": str(r.get("item"))})
    for conta, regs in por_conta.items():
        if simular:
            log(f"  [simulado] reativaria {len(regs)} anúncio(s) da {conta.upper()}")
            continue
        cred, erro = acesso(conta)
        if erro:
            res = [(r, False, f"sem acesso ({erro})") for r in regs]
        else:
            fazer, tam = executor(conta, cred, "active", req, escrever)
            res = []
            for k in range(0, len(regs), tam):
                res += fazer(regs[k:k + tam])
            _no_indice(conta, "active", res, log)
        for r, ok, msg in res:
            marcas.append((r["_linha"], "reativado" if ok else msg))
            oks += ok
            falhas += not ok
            if not ok:
                log(f"  Pausas: FALHOU {conta} {r.get('item')}: {msg}")
            if len(marcas) >= 50:
                _marcar_log(marcas, agora, log)
    _marcar_log(marcas, agora, log)
    log(f"Pausas: {oks} reativado(s), {falhas} falha(s).")
    return oks, falhas


def _sem_linhas(regs, fora):
    """A memória com as linhas de `fora` (ids) APAGADAS — no lugar, não
    removidas: as funções de conferência numeram a linha da planilha pela
    posição (`enumerate(registros, 2)`). Pura."""
    return [{} if id(r) in fora else r for r in regs]


def _marcar_log(marcas, agora, log):
    try:
        marcar_reativados(marcas, agora)
    except Exception as e:
        log(f"  Pausas: reativei, mas não anotei {len(marcas)} ({type(e).__name__}) — "
            "a próxima rodada tenta de novo e o ML só confirma o que já está ativo.")
    marcas.clear()


def _uid(conta):
    return str((_ml._ler_da_planilha(conta) or {}).get("user_id", "")).strip()


# A tela é `anuncios_tela.py` (17/12: Desativação · Reativação · Exclusão).


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import timezone, timedelta
    falhas = 0
    # O auto-teste NUNCA lê a planilha (checar_autoteste): a reativação do
    # Flex lê o estoque físico por `_fisico_padrao` — aqui, um duplo que não
    # sabe (None). O teste da leitura de verdade troca `ler_aba` e
    # `_carregar_sem_cache` e chama a original (`_FISICO_REAL`).
    _FISICO_REAL = _fisico_padrao
    _fisico_padrao = lambda log=None: (lambda conta, item, var: None)
    # Idem o índice de anúncios (18/12): a ação vai para `_no_indice`, que lê
    # e regrava a aba — aqui ele só anota, e a cadeia é medida abaixo com a
    # aba trocada.
    _NO_INDICE = []
    _no_indice = lambda conta, status, res, log: _NO_INDICE.append((conta, status, list(res)))

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    PAUSA_ITEM = 0
    # A planilha consolidada da Triagem: cabeçalho e marcas como o dono digita.

    _cab_real = ["Plataforma", "Conta", "ID do anúncio", "ID da variação", "Título",
                 "Variação", "SKU da plataforma", "EAN", "Status", "Estoque na plataforma",
                 "Estoque no Full", "Preço", "Produto do Studio", "Estoque físico",
                 "Manter ativo? (S/N)", "Código do produto no Studio (corrigir)"]

    def _l(conta, item, marca_, var="", tit="Porta 2 Relógio + Jóias  (Kit)"):
        return ["ML", conta, item, "", tit, var, "", "", "active", 1, 0, 9.9, "", 0, marca_, ""]

    _rows = [_cab_real,
             _l("ML1", "MLB111", "N"), _l("ML1", "MLB222", "n"),
             _l("ML2", "MLB333", "S"), _l("ML2", "MLB444", None),
             _l("ML3", "MLB555", "N", "Azul"), _l("ML3", "MLB555", "S", "Rosa"),
             _l("ML4", "MLB666", "talvez"), _l("SHP1", 123456789.0, "N"),
             _l("XPTO", "MLB777", "N")]
    _it, _av = ler_linhas(_rows)
    _d = {i["item"]: i["decisao"] for i in _it}
    ok("N e n pausam", _d["MLB111"] == _d["MLB222"] == "pausar")
    ok("S e vazio ficam", _d["MLB333"] == _d["MLB444"] == "manter")
    ok("variação N com variação S = parcial (o ML pausa o anúncio inteiro)",
       _d["MLB555"] == "parcial")
    ok("valor estranho fica ativo, e avisa", _d["MLB666"] == "manter"
       and any("talvez" in a for a in _av))
    ok("ID numérico da Shopee vira texto sem .0", _d.get("123456789") == "pausar")
    ok("conta desconhecida avisa e fica", "MLB777" not in _d
       and any("XPTO" in a for a in _av))
    ok("título com símbolo passa inteiro",
       next(i for i in _it if i["item"] == "MLB111")["titulo"] == "Porta 2 Relógio + Jóias  (Kit)")
    ok("sem a coluna de marca, nada pausa",
       ler_linhas([["Conta", "ID do anúncio"], ["ML1", "MLB1"]])[0] == [])

    # Pela CADEIA: bytes de um .xlsx de verdade → ler_planilha.
    import io
    import openpyxl
    _wb = openpyxl.Workbook()
    _ws = _wb.active
    for _r in _rows:
        _ws.append(_r)
    _buf = io.BytesIO()
    _wb.save(_buf)
    ok("cadeia: .xlsx → ler_planilha dá as mesmas decisões",
       {i["item"]: i["decisao"] for i in ler_planilha(_buf.getvalue())[0]} == _d)

    # Conferir: status como o ML devolve em /items?ids=.
    _orig_la = _ml.ler_anuncios
    _ml.ler_anuncios = lambda c, t, ids, at, req=None: (
        {"MLB111": {"status": "active", "seller_id": 9},
         "MLB222": {"status": "paused", "seller_id": 9},
         "MLB888": {"status": "active", "seller_id": 7},
         "MLB999": {"status": "closed", "seller_id": 9}}, {})
    try:
        _escritas = []
        _cf = conferir_ml("ml1", "t", "9", [{"item": x, "titulo": ""} for x in
                                            ("MLB111", "MLB222", "MLB888", "MLB999", "MLB000")],
                          lambda *a, **k: (_escritas.append(a), ({}, ""))[1])
        _cf403 = conferir_ml("ml1", "t", "9", [{"item": "MLB111", "titulo": ""}],
                             lambda *a, **k: (None, "o aplicativo não tem permissão para isto "
                                                    "na ML1 (403: At least one policy returned "
                                                    "UNAUTHORIZED.)"))
    finally:
        _ml.ler_anuncios = _orig_la
    ok("conferir testa a escrita ANTES, com o status que o anúncio já tem",
       [(a[0], a[3], a[5]) for a in _escritas] == [("PUT", "/items/MLB111", {"status": "active"})])
    ok("sem permissão de escrita (403 de 15/12): nada vai para pausar, e a tela diz por quê",
       not _cf403["pausar"] and "NÃO pode escrever" in _cf403["erros"][0][1]
       and "UNAUTHORIZED" in _cf403["erros"][0][1])
    ok("conferir: ativo vai pausar, com status de antes",
       [(i["item"], i["status_antes"]) for i in _cf["pausar"]] == [("MLB111", "active")])
    ok("conferir: já pausado NÃO entra (e não será reativado)",
       [i["item"] for i in _cf["ja"]] == ["MLB222"])
    ok("conferir: de outra conta, fechado e sumido viram erro",
       {e[0] for e in _cf["erros"]} == {"MLB888", "MLB999", "MLB000"})

    _puts = []
    _req = lambda m, c, t, cam, p=None, corpo=None: (_puts.append((m, cam, corpo)),
                                                      ({"status": corpo["status"]}, ""))[1]
    ok("pausar: PUT /items/{id} com status paused",
       mudar_ml("ml1", "t", "MLB111", "paused", _req) == (True, "pausado")
       and _puts[-1] == ("PUT", "/items/MLB111", {"status": "paused"}))
    ok("closed e deleted são recusados sem chamar o ML",
       mudar_ml("ml1", "t", "MLB1", "closed", _req)[0] is False and len(_puts) == 1)
    ok("ML respondendo outro status é falha",
       mudar_ml("ml1", "t", "X", "paused", lambda *a: ({"status": "active"}, ""))[0] is False)
    ok("erro do ML chega por anúncio",
       mudar_ml("ml1", "t", "X", "paused", lambda *a: (None, "403 promo"))[1] == "403 promo")

    _fz = timezone(timedelta(hours=-3))
    _ag = datetime(2027, 1, 4, 8, 0, tzinfo=_fz)
    _mem = [{"conta": "ml1", "item": "A", "status_antes": "active", "reativar_em": "04/01/2027 08:00",
             "reativado_em": ""},
            {"conta": "ml1", "item": "B", "status_antes": "active", "reativar_em": "04/01/2027 08:15",
             "reativado_em": ""},
            {"conta": "ml1", "item": "C", "status_antes": "active", "reativar_em": "04/01/2027 07:00",
             "reativado_em": "04/01/2027 07:00"},
            {"conta": "ml1", "item": "D", "status_antes": "paused", "reativar_em": "01/01/2027 08:00",
             "reativado_em": ""}]
    ok("agendado: só o vencido, não reativado, e que estava ativo antes",
       [(r["item"], r["_linha"]) for r in a_reativar(_mem, _ag)] == [("A", 2)])
    ok("reativar agora: tudo o que o Studio pausou e não voltou",
       [r["item"] for r in pendentes(_mem)] == ["A", "B"])
    ok("memória: a linha tem as colunas na ordem",
       len(linha_da_memoria("L", "ml1", {"item": "A", "status_antes": "active"}, "léo", _ag,
                            "04/01/2027 08:00")) == len(COLUNAS))

    # Thread de verdade: anota só o que deu certo, sem session_state.
    _anot = []
    _th = disparar({"ml1": [{"item": "A"}, {"item": "B"}]}, {"ml1": "t"}, "paused",
                   lambda res: _anot.extend((it["item"], okk) for it, okk, _m in res),
                   req=lambda m, c, t, cam, p=None, corpo=None:
                   ((None, "403") if cam.endswith("B") else ({"status": "paused"}, "")))
    for _t in _th:
        _t.join(5)
    _a = andamento()["ml1"]
    ok("thread: anda, termina e devolve cada resultado",
       not _a["rodando"] and _a["feitos"] == 2 and [r[2] for r in _a["resultados"]] == [True, False])
    ok("thread: o anotador recebe ok e falha", _anot == [("A", True), ("B", False)])

    # Agendado pela cadeia: memória → a_reativar → mudar_ml → marcar.
    _marc = []
    _g = dict(globals())
    globals()["memoria"] = lambda: _mem
    globals()["marcar_reativados"] = lambda ms, a: _marc.extend(ms)
    _tk = _ml.token
    _ml.token = lambda c: ("t", "")
    import pouco_estoque as _pe
    _le = _pe.ler_estado
    _pe.ler_estado = lambda: []
    try:
        _log = []
        _r = rodar_agendado(_ag, _log.append, req=lambda *a, **k: ({"status": "active"}, ""))
        # POUCO ESTOQUE (21/12): o MESMO anúncio num grupo ativo não volta
        # (a memória devolveria o estoque fictício) — o estado vem de
        # `linhas_do_grupo`, a função que grava o grupo de verdade.
        _pe.ler_estado = lambda: [dict(zip(_pe.COLUNAS, l)) for l in _pe.linhas_do_grupo(
            "PE-1", "Gato", 2, [{"conta": "ml1", "item": "A", "variacao": ""}], {("ml1", "A", ""): 1},
            "Léo", _ag)]
        _marc2, _log2, _cz, _ca = [], [], [], []
        globals()["marcar_reativados"] = lambda ms, a: _marc2.extend(ms)
        _gz, _ga = conferir_zeradas, conferir_aceitos
        globals()["conferir_zeradas"] = lambda regs, log, req=None, **k: _cz.append(regs)
        globals()["conferir_aceitos"] = lambda regs, agora, log: _ca.append(regs)
        try:
            _r2 = rodar_agendado(_ag, _log2.append, req=lambda *a, **k: ({"status": "active"}, ""))
        finally:
            globals()["conferir_zeradas"], globals()["conferir_aceitos"] = _gz, _ga

        def _quebra():
            raise RuntimeError("planilha fora")
        _pe.ler_estado = _quebra
        _marc3 = []
        globals()["marcar_reativados"] = lambda ms, a: _marc3.extend(ms)
        _r3 = rodar_agendado(_ag, [].append, req=lambda *a, **k: ({"status": "active"}, ""))
    finally:
        globals()["memoria"], globals()["marcar_reativados"] = _g["memoria"], _g["marcar_reativados"]
        _ml.token = _tk
        _pe.ler_estado = _le
    ok("agendado: reativa A e marca a linha 2", _r == (1, 0) and _marc == [(2, "reativado")])
    ok("agendado: anúncio no Pouco estoque NÃO volta com o estoque guardado",
       _r2 == (0, 0) and _marc2 == [] and any("Pouco estoque" in x for x in _log2))
    ok("agendado: as conferências de zeragem recebem a linha do grupo APAGADA (e as outras no lugar)",
       _cz and _ca and _cz[0][0] == {} and _ca[0][0] == {} and len(_cz[0]) == len(_mem)
       and _cz[0][1] == _mem[1])
    ok("agendado: sem ler o Pouco estoque, não reativa nada (adia)", _r3 == (0, 0) and _marc3 == [])
    # As conferências de zeragem também não olham o anúncio do grupo — e a
    # linha seguinte mantém o número dela na planilha.
    _mz = [dict(zip(COLUNAS, linha_da_memoria("Fim de ano", c, {"item": i, "variacao": v,
                                                             "status_antes": ANTES_ESTOQUE,
                                                             "estoque_antes": 100}, "Léo", _ag, "")))
           for c, i, v in (("ml1", "A", "7"), ("ml2", "B", "8"))]
    _ez = [dict(zip(_pe.COLUNAS, l)) for l in _pe.linhas_do_grupo(
        "PE-1", "Gato", 2, [{"conta": "ml1", "item": "A", "variacao": "7"}], {("ml1", "A", "7"): 2},
        "Léo", _ag)]
    _lz, _tz = _pe.tirar_controlados(_mz, _ez)
    _sz = _sem_linhas(_mz, {id(r) for r in _mz} - {id(r) for r in _lz})
    ok("zeradas: a variação do grupo não é conferida, e a outra fica na linha 3",
       _tz == 1 and [(r["item"], r["_linha"]) for r in zeradas_a_conferir(_sz)] == [("B", 3)])

    ok("marcar: uma escrita com todas as linhas, data só no que voltou",
       faixas_reativado([(2, "reativado"), (5, "403")], _ag)
       == [{"range": "J2:K2", "values": [["04/01/2027 08:00", "reativado"]]},
           {"range": "J5:K5", "values": [["", "403"]]}])
    _lotes = []
    _th = disparar({"ml2": [{"item": str(i)} for i in range(45)]}, {"ml2": "t"}, "paused",
                   lambda res: _lotes.append(len(res)),
                   req=lambda *a, **k: ({"status": "paused"}, ""))
    for _t in _th:
        _t.join(5)
    ok("thread: memória anotada em pedaços de 20, não por anúncio", _lotes == [20, 20, 5])

    # SHOPEE, na forma da doc v2 (get_item_base_info / unlist_item).
    _vistos = []

    def _chamar(cred, cam, params=None):
        _vistos.append((cam, params))
        ids = params["item_id_list"].split(",")
        st_ = {"1": "NORMAL", "2": "UNLIST", "3": "BANNED"}
        return {"response": {"item_list": [{"item_id": int(i), "item_status": st_[i]}
                                           for i in ids if i in st_]}}, ""
    _cs = conferir_shopee("shp1", ("p", "k", "t", "s"),
                          [{"item": str(i), "titulo": ""} for i in (1, 2, 3, 4)], _chamar)
    ok("Shopee: NORMAL pausa, UNLIST já está fora, BANNED e sumido são erro",
       [i["item"] for i in _cs["pausar"]] == ["1"] and [i["item"] for i in _cs["ja"]] == ["2"]
       and {e[0] for e in _cs["erros"]} == {"3", "4"} and _cs["pausar"][0]["status_antes"] == "NORMAL")
    _vistos.clear()
    conferir_shopee("shp1", None, [{"item": str(i)} for i in range(120)], _chamar)
    ok("Shopee: lê 50 por vez", [len(p["item_id_list"].split(",")) for _c, p in _vistos] == [50, 50, 20])
    _env = []

    def _escrever(cred, cam, corpo):
        _env.append((cam, corpo))
        return {"response": {
            "success_list": [{"item_id": 1, "unlist": True}],
            "failure_list": [{"item_id": 5, "failed_reason": "error_cannt_unlisted_in_promotion"}]}}, ""
    _rs = mudar_shopee(None, [{"item": "1"}, {"item": "5"}, {"item": "9"}], True, _escrever)
    ok("Shopee: POST unlist_item com item_id inteiro e unlist true",
       _env[0] == ("/api/v2/product/unlist_item",
                   {"item_list": [{"item_id": 1, "unlist": True}, {"item_id": 5, "unlist": True},
                                  {"item_id": 9, "unlist": True}]}))
    ok("Shopee: a failure_list chega por anúncio (promoção), e o que não voltou é falha",
       [(r[1], r[2]) for r in _rs] == [(True, "pausado"),
                                       (False, "error_cannt_unlisted_in_promotion"),
                                       (False, "a Shopee não confirmou")])
    ok("Shopee: reativar manda unlist false",
       mudar_shopee(None, [{"item": "1"}], False, _escrever) and _env[-1][1]["item_list"][0]["unlist"] is False)
    ok("Shopee: erro da chamada vira erro em cada anúncio do lote",
       [r[1:] for r in mudar_shopee(None, [{"item": "1"}, {"item": "2"}], True,
                                    lambda *a: (None, "Shopee: error_auth"))]
       == [(False, "Shopee: error_auth")] * 2)
    _lot = []
    _th = disparar({"shp2": [{"item": str(i)} for i in range(120)]}, {"shp2": ("p", "k", "t", "s")},
                   "paused", lambda res: None,
                   escrever=lambda c, cam, corpo: (_lot.append(len(corpo["item_list"])), (
                       {"response": {"success_list": corpo["item_list"]}}, ""))[1])
    for _t in _th:
        _t.join(5)
    ok("thread Shopee: lotes de 50 e todos contados",
       _lot == [50, 50, 20] and andamento()["shp2"]["feitos"] == 120)
    # O ACESSO QUE CAI NO MEIO: conta sem acesso vira erro, não silêncio.
    disparar({"ml3": [{"item": "MLB1", "titulo": "t"}]}, {}, "paused", lambda r: None)
    ok("conta com itens e sem acesso vira erro por anúncio",
       andamento()["ml3"]["resultados"][0][2] is False
       and "sem acesso" in andamento()["ml3"]["resultados"][0][3])
    ok("memória: status de antes da Shopee (NORMAL) também é reativado",
       [r["item"] for r in pendentes([{"conta": "shp1", "item": "1", "status_antes": "NORMAL"},
                                      {"conta": "shp1", "item": "2", "status_antes": "UNLIST"}])]
       == ["1"])
    import shopee_api as _sp
    _ida = []
    _sp.escrever(("1", "k", "tok", "9"), "/api/v2/product/unlist_item", {"a": 1},
                 ida=lambda m, c, p, corpo=None: (_ida.append((m, c, p, corpo)), ({}, ""))[1])
    ok("shopee_api.escrever: POST assinado de loja, corpo no JSON",
       _ida[0][0] == "POST" and _ida[0][3] == {"a": 1}
       and _ida[0][2]["shop_id"] == 9 and _ida[0][2]["access_token"] == "tok"
       and _ida[0][2]["sign"] == _sp.assinar("k", "1", "/api/v2/product/unlist_item",
                                             _ida[0][2]["timestamp"], "tok", "9"))

    # A PROGRAMAÇÃO (17/12): a linha agendada não tem status de antes; o
    # agendador confere na hora, pausa só o que está no ar e grava o antes.
    _lin = linha_agendada("Férias fornecedor", "ml1", {"item": "MLB5", "titulo": "Porta 2 Relógio + Jóias",
                                                       "desativar_em": "20/12/2026 19:00",
                                                       "reativar_em": "04/01/2027 08:00"}, "léo", "")
    _mem2 = [dict(zip(COLUNAS, _lin)),
             dict(zip(COLUNAS, linha_agendada("X", "ml1", {"item": "MLB6", "desativar_em": "21/12/2026 19:00"},
                                              "léo", ""))),
             dict(zip(COLUNAS, linha_agendada("X", "ml1", {"item": "MLB7", "desativar_em": "20/12/2026 08:00"},
                                              "léo", ""))),
             dict(zip(COLUNAS, linha_agendada("X", "shp1", {"item": "77", "desativar_em": "20/12/2026 08:00"},
                                              "léo", "")))]
    _mem2[2]["resultado"] = "já estava desativado"
    _ag2 = datetime(2026, 12, 20, 19, 5, tzinfo=_fz)
    ok("programado: a linha tem as colunas na ordem; pausar_em na letra L e o novo só DEPOIS dela",
       len(_lin) == len(COLUNAS) and COLUNAS.index("pausar_em") == 11
       and _lin[11] == "20/12/2026 19:00" and COLUNAS[12:] == ("variacao", "estoque_antes")
       and _lin[5] == "" and _lin[8] == "04/01/2027 08:00")
    ok("programado: vence só o que chegou a hora e ainda não rodou",
       [(r["item"], r["_linha"]) for r in a_pausar(_mem2, _ag2)] == [("MLB5", 2), ("77", 5)])
    ok("programado não entra em «Reativar» antes de ser pausado",
       pendentes(_mem2) == [] and a_reativar(_mem2, datetime(2027, 1, 5, tzinfo=_fz)) == [])
    ok("faixas_pausado: status de antes, hora e resultado nas colunas certas",
       faixas_pausado([(2, "active", "pausado")], _ag2)
       == [{"range": "F2:G2", "values": [["active", "20/12/2026 19:05"]]},
           {"range": "K2:K2", "values": [["pausado"]]}]
       and COLUNAS.index("status_antes") == 5 and COLUNAS.index("resultado") == 10)
    _marc2, _log2 = [], []
    _tk = _ml.token
    _ml.token = lambda c: ("t", "")
    _g2 = dict(globals())
    globals()["marcar_pausados"] = lambda ms, a: _marc2.extend(ms)
    globals()["_uid"] = lambda c: "9"
    globals()["acesso"] = lambda c: ("t", "") if c.startswith("ml") else (None, "Shopee 1 sem token")
    _orig_la = _ml.ler_anuncios
    _ml.ler_anuncios = lambda c, t, ids, at, req=None: ({"MLB5": {"status": "active", "seller_id": 9}}, {})
    try:
        _r2 = pausar_agendados(_mem2, _ag2, _log2.append,
                               req=lambda m, c, t, cam, p=None, corpo=None: ({"status": corpo["status"]}, ""))
    finally:
        _ml.token, _ml.ler_anuncios = _tk, _orig_la
        for _k in ("marcar_pausados", "_uid", "acesso"):
            globals()[_k] = _g2[_k]
    ok("programado pela cadeia: confere, pausa, grava o antes; loja sem acesso vira erro anotado",
       _r2 == (1, 1) and sorted(_marc2) == [(2, "active", "pausado", ""),
                                             (5, "", "sem acesso (Shopee 1 sem token)")])
    ok("faixas_pausado: a variação programada grava o estoque de antes (coluna N)",
       faixas_pausado([(7, "estoque", "pausado", 5)], _ag2)[-1]
       == {"range": "N7:N7", "values": [[5]]}
       and faixas_pausado([(8, "flex", "Flex removido (Full) · has_flex=false", "")], _ag2)[0]
       == {"range": "F8:G8", "values": [["flex", "20/12/2026 19:05"]]})

    # A conferência DENTRO da thread (17/12): o que já estava pausado e o erro
    # viram resultado — nada some.
    _ANDAMENTO.clear()
    _an3, _lg3 = [], []
    for _t in disparar({"ml1": [{"item": "A", "titulo": "a"}, {"item": "B", "titulo": "b"},
                                {"item": "C", "titulo": "c"}]}, {"ml1": "t"}, "paused",
                       lambda res: _an3.extend(it["item"] for it, okk, _m in res if okk),
                       req=lambda *a, **k: ({"status": "paused"}, ""), log=_lg3.append,
                       conferir={"ml1": lambda its: {"pausar": [{**its[0], "status_antes": "active"}],
                                                     "ja": [its[1]], "erros": [("C", "não é da ML1")]}}):
        _t.join(5)
    _a3 = andamento()["ml1"]
    ok("conferir na thread: pausa só o ativo; já pausado e erro aparecem com o motivo",
       _an3 == ["A"] and _a3["feitos"] == 3 and _a3["total"] == 3
       and sorted((r[0], r[2]) for r in _a3["resultados"]) == [("A", True), ("B", False), ("C", False)])
    # PELA CADEIA (Triagem, 18/12): o resultado da thread vai ao índice — o
    # pausado e o «já estava» saem do ar; o erro não mexe.
    import indice_anuncios as _ixa
    _r3 = [x for x in _NO_INDICE if x[0] == "ml1" and x[1] == "paused"]
    _idx3 = [["Mercado Livre", "ML1", i, "", "t", "", "", "active", 3, 1, "", "", "", ""]
             for i in ("A", "B", "C")] + [["Mercado Livre", "ML2", "A", "", "t", "", "", "active",
                                            3, 1, "", "", "", ""]]
    _gr3 = []
    _n3 = _ixa.registrar_acao("ml1", "paused", _r3[-1][2] if _r3 else [], ler=lambda: [list(r) for r in _idx3],
                              gravar=_gr3.append) if _r3 else 0
    ok("CADEIA: a ação da thread chega ao índice — pausado e «já estava» viram paused, "
       "erro e outra conta ficam",
       _n3 == 2 and [(r[1], r[2], r[7]) for r in _gr3[-1]]
       == [("ML1", "A", "paused"), ("ML1", "B", "paused"), ("ML1", "C", "active"), ("ML2", "A", "active")])
    ok("log: começo e TERMINOU no Railway",
       _lg3[0] == "Desativar ML1: começou, 3 anúncio(s)" and _lg3[-1] == "Desativar ML1: TERMINOU, 3/3, 2 sem mudar")
    ok("operações: nome e quantos ainda pausados",
       operacoes([{"lote": "Natal", "status_antes": "active"}, {"lote": "Natal", "status_antes": "NORMAL"},
                  {"lote": "X", "status_antes": "active", "reativado_em": "01/01/2027 08:00"}])
       == [("Natal", 2)])
    # PELA CADEIA: sem req, o ML vai com a espera LONGA do #348.
    _orig_rq, _kw = _ml.requisitar, []

    def _rq_f(m, c, t, cam, p=None, corpo=None, cabecalhos=None, espera_longa=False, ao_esperar=None):
        _kw.append(espera_longa)
        if ao_esperar:
            ao_esperar(4)
        return {"status": "paused"}, ""
    _ANDAMENTO.clear()
    _ml.requisitar = _rq_f
    try:
        for _t in disparar({"ml4": [{"item": "Z"}]}, {"ml4": "t"}, "paused", lambda r: None,
                           log=lambda m: None):
            _t.join(5)
    finally:
        _ml.requisitar = _orig_rq
    ok("sem req: toda ida ao ML com espera_longa, e o aviso chega ao andamento",
       _kw == [True] and andamento()["ml4"].get("esperando") == 4)

    # FULL (18/12), pela cadeia: conferidor → disparar → executor → memória →
    # reativação, com um ML falso que guarda o Flex de cada anúncio e responde
    # como a API (multiget com code/body; 404 no GET do Flex desligado).
    _flex = {"F1": True, "F2": False, "N1": False}
    _teimoso = set()                     # anúncios em que o ML não obedece o DELETE
    _status = {"F1": "active", "F2": "active", "N1": "active", "FX": "active"}
    _chamadas_f = []

    def _anuncio(i):
        sh = {"logistic_type": "fulfillment" if i.startswith("F") else "cross_docking"}
        return {"id": i, "status": _status[i], "seller_id": "55", "shipping": sh}

    def _req_f(metodo, conta, tok, caminho, params=None, corpo=None):
        _chamadas_f.append((metodo, caminho))
        if caminho == "/items" and metodo == "GET":
            return [{"code": 200, "body": _anuncio(i)} for i in params["ids"].split(",")], ""
        if caminho.startswith("/items/") and metodo == "PUT":
            i = caminho.split("/")[2]
            _status[i] = corpo["status"]
            return {"status": corpo["status"]}, ""
        if caminho.startswith("/flex/sites/MLB/items/") and caminho.endswith("/v2"):
            i = caminho.split("/")[5]
            if metodo == "GET":
                if _flex.get(i) is None:
                    return None, "Mercado Livre respondeu 500: erro"
                return {"has_flex": _flex[i]}, ""
            if i == "FX":
                return None, "Mercado Livre respondeu 500: erro"
            if metodo == "POST" and _flex.get(i):
                return None, 'Mercado Livre respondeu 400: {"message":"item is already in flex"}'
            if i not in _teimoso:
                _flex[i] = metodo == "POST"
            return {}, ""
        return None, "inesperado " + caminho

    globals()["FLEX_DISPONIVEL"] = True        # o Flex medido: a lógica pronta
    _g_dormir = globals()["_dormir"]
    _ANDAMENTO.clear()
    _mem = []
    _its = [{"item": "F1", "titulo": "Caneca + Pires (2)  Full"}, {"item": "F2", "titulo": "Full sem Flex"},
            {"item": "N1", "titulo": "Normal"}]
    _orig_uid = globals()["_uid"]
    globals()["_uid"] = lambda c: "55"
    try:
        for _t in disparar({"ml1": _its}, {"ml1": "t"}, "paused",
                           lambda res: _mem.extend(linha_da_memoria("Op", "ml1", it, "Léo",
                                                                    datetime(2026, 12, 18, 10, 0),
                                                                    "19/12/2026 08:00")
                                                   for it, okk, _m in res if okk),
                           req=_req_f, log=lambda m: None,
                           conferir={"ml1": conferidor("ml1", "t", _req_f)}):
            _t.join(5)
    finally:
        globals()["_uid"] = _orig_uid
    _res = {r[0]: (r[2], r[3]) for r in andamento()["ml1"]["resultados"]}
    ok("Full com Flex: continua ATIVO e perde só o Flex",
       _status["F1"] == "active" and _flex["F1"] is False
       and _res["F1"][0] and _res["F1"][1].startswith("Flex removido (Full)"))
    ok("Full sem Flex: nada muda, e a tela diz por quê",
       _status["F2"] == "active" and not _res["F2"][0] and _res["F2"][1].startswith(NADA_FULL))
    ok("anúncio fora do Full: pausado como antes", _status["N1"] == "paused" and _res["N1"][0])
    ok("nenhum PUT de status em anúncio do Full",
       not any(m == "PUT" and c.startswith("/items/F") and c != "/items/F1" for m, c in _chamadas_f)
       and not any(m == "PUT" and c == "/items/F1" and _status["F1"] != "active" for m, c in _chamadas_f))
    _regs = [dict(zip(COLUNAS, l)) for l in _mem]
    ok("memória: o Full guarda status_antes «flex», o normal «active»",
       sorted((r["item"], r["status_antes"]) for r in _regs) == [("F1", "flex"), ("N1", "active")])
    _venc = a_reativar(_regs, datetime(2026, 12, 19, 9, 0))
    ok("reativação vê o Full que perdeu o Flex", sorted(r["item"] for r in _venc) == ["F1", "N1"])
    _fz, _tm = executor("ml1", "t", "active", _req_f)
    _r2 = {it["item"]: (okk, m) for it, okk, m in _fz(_venc)}
    ok("reativar: religa o Flex do Full (POST) e reativa o normal",
       _flex["F1"] is True and _status["N1"] == "active"
       and _r2["F1"][0] and _r2["F1"][1].startswith("Flex religado (Full)"))
    ok("erro do ML ao tirar o Flex vira falha com o motivo",
       mudar_flex("ml1", "t", "FX", False, _req_f) == (False, "Flex: Mercado Livre respondeu 500: erro"))
    _flex["F1"] = None
    _amb = conferir_ml("ml1", "t", "55", [{"item": "F1"}],
                       lambda m, c, t, cam, p=None, co=None: (
                           _req_f(m, c, t, cam, p, co) if "/flex/" not in cam
                           else (None, "Mercado Livre respondeu 400: ?")))
    ok("Full sem saber do Flex: não mexe e diz",
       not _amb["pausar"] and "não mexi" in _amb["erros"][0][1])
    _flex["F1"] = True
    _teimoso.add("F1")
    _sonos = []
    globals()["_dormir"] = _sonos.append
    ok("reler depois: o ML aceita o DELETE e o GET segue has_flex=true → falha, depois de esperar",
       mudar_flex("ml1", "t", "F1", False, _req_f)
       == (False, "o ML aceitou o pedido, mas ainda mostra has_flex=true 11 s depois")
       and _sonos == [3, 8])
    _teimoso.clear()
    # O caso de 18/12: o ML confirma o DELETE com ATRASO (2 leituras depois).
    _atraso = {"n": 0}

    def _req_lento(m, c, t, cam, p=None, co=None):
        if m == "GET" and "/flex/" in cam:
            _atraso["n"] += 1
            return {"has_flex": _atraso["n"] < 3}, ""
        if m == "DELETE":
            return {}, ""
        return _req_f(m, c, t, cam, p, co)
    ok("ML que confirma com atraso: a releitura espera e dá ok (antes: falha na hora)",
       mudar_flex("ml1", "t", "F9", False, _req_lento)
       == (True, "Flex removido (Full) · has_flex=false"))
    _c409 = []

    def _req_409(m, c, t, cam, p=None, co=None):
        if m == "DELETE":
            _c409.append(1)
            return (None, "Mercado Livre respondeu 409: can't activate item") if len(_c409) == 1 else ({}, "")
        return {"has_flex": len(_c409) < 2}, ""
    ok("409 (conflito): tenta de novo uma vez e confirma",
       mudar_flex("ml1", "t", "F8", False, _req_409)[0] and len(_c409) == 2)
    ok("DELETE recusado, mas o Flex JÁ tinha saído: ok, e diz por quê",
       mudar_flex("ml1", "t", "F7", False, lambda m, c, t, cam, p=None, co=None: (
           (None, "Mercado Livre respondeu 403: item down") if m == "DELETE" else ({"has_flex": False}, "")))
       [1].startswith("Flex já tinha saído"))
    # Quem ficou com Flex vai para a memória e o «Tentar de novo» o acha.
    _pend = [dict(zip(COLUNAS, linha_flex_pendente("Natal + (2)", "ml1", {"item": "F1", "titulo": "Caneca + Pires"},
                                                    "Léo", datetime(2026, 12, 18, 15, 0), "", "o ML aceitou…")))]
    _nome_t, _tent0 = erros_da_desativacao(_pend)
    ok("ficou com Flex: memória sem pausado_em, na Reativação (religa) e no «Tentar de novo»",
       _pend[0]["pausado_em"] == "" and _pend[0]["status_antes"] == FLEX_PENDENTE
       and [x["item"] for x in pendentes(_pend)] == ["F1"]     # 18/12: a reativação religa (regra do dono)
       and _nome_t == "Natal + (2)" and [(x["item"], x["_linha"]) for x in _tent0] == [("F1", 2)])
    _flex["F1"] = True
    _tent = conferir_ml("ml1", "t", "55", _tent0, _req_f)["pausar"]   # o «Tentar de novo» confere de novo
    _ft, _ = executor("ml1", "t", "paused", _req_f)
    _rt = _ft(_tent)
    ok("«Tentar de novo» pela cadeia: tira o Flex e a linha vira «flex» com hora (a reativação religa)",
       _rt[0][1] and _flex["F1"] is False
       and faixas_pausado([(2, _rt[0][0]["status_antes"], _rt[0][2])], datetime(2026, 12, 18, 16, 0))[0]
       == {"range": "F2:G2", "values": [["flex", "18/12/2026 16:00"]]}
       and faixas_pausado([(3, FLEX_PENDENTE, "x")], datetime(2026, 12, 18, 16, 0))[0]
       == {"range": "F3:G3", "values": [[FLEX_PENDENTE, ""]]})
    globals()["_dormir"] = _g_dormir
    ok("religar quem já tem Flex (400 «already in flex») conta como religado",
       mudar_flex("ml1", "t", "F1", True, _req_f)[0])
    ok("o endpoint é o da doc oficial", FLEX.format("MLB1") == "/flex/sites/MLB/items/MLB1/v2")
    _flex["F1"], _teimoso_ = True, None
    _cfv = conferir_ml("ml1", "t", "55", [{"item": "F1", "variacao": "11"}, {"item": "F1", "variacao": "12"}],
                       _req_f)
    ok("Full com variação na linha: tira o Flex do anúncio UMA vez; a outra linha diz por quê",
       [(x["item"], x["acao"]) for x in _cfv["pausar"]] == [("F1", "flex")]
       and "já sai por outra linha" in _cfv["erros"][0][1])

    # COMO SOBE (Processo #, 18/12): Flex DESLIGADO — o Full não é pausado
    # nem tem o Flex mexido; vira «Full: não mexido».
    globals()["FLEX_DISPONIVEL"] = False
    _flex["F1"], _status["F1"] = True, "active"
    _chamadas_f.clear()
    _cf = conferir_ml("ml1", "t", "55", [{"item": "F1"}, {"item": "N1"}], _req_f)
    ok("Flex desligado: Full fica como está, e a tela diz «Full: não mexido»",
       [x["item"] for x in _cf["pausar"]] == ["N1"]
       and [e[:2] for e in _cf["erros"]] == [("F1", FULL_NAO_MEXIDO)]
       and not any("/flex/" in c for _m, c in _chamadas_f))
    globals()["FLEX_DISPONIVEL"] = True

    # ZERAR VARIAÇÃO (Processo #, 18/12): o ML falso tem variações com estoque.
    _vars = {"V1": {"id": 101, "available_quantity": 7}, "V2": {"id": 102, "available_quantity": 3}}
    _put_var = []

    def _req_v(metodo, conta, tok, caminho, params=None, corpo=None):
        if caminho == "/items" and metodo == "GET":
            return [{"code": 200, "body": {"id": "MV", "status": "active", "seller_id": "55",
                                           "shipping": {"logistic_type": "cross_docking"},
                                           "variations": [dict(v) for v in _vars.values()]}}], ""
        if caminho.startswith("/items/MV/variations/") and metodo == "PUT":
            vid = int(caminho.rsplit("/", 1)[1])
            _put_var.append((vid, corpo))
            for v in _vars.values():
                if v["id"] == vid:
                    v["available_quantity"] = corpo["available_quantity"]
            return {}, ""
        if caminho.startswith("/items/") and metodo == "PUT":
            _put_var.append(("ANUNCIO", corpo))
            return {"status": corpo.get("status")}, ""
        return None, "inesperado " + caminho
    _cv = conferir_ml("ml2", "t", "55", [{"item": "MV", "variacao": "101", "titulo": "Kit + (2)"},
                                         {"item": "MV", "variacao": "999"}], _req_v)
    ok("variação: vai para zerar com o estoque de antes guardado",
       [(x["variacao"], x["estoque_antes"], x["acao"]) for x in _cv["pausar"]] == [("101", 7, "zerar")]
       and "não existe" in _cv["erros"][0][1])
    _fv, _ = executor("ml2", "t", "paused", _req_v)
    _rv = _fv(_cv["pausar"])
    ok("variação: só ESSA variação vai a 0, o anúncio não é pausado",
       _rv[0][1] and _vars["V1"]["available_quantity"] == 0 and _vars["V2"]["available_quantity"] == 3
       and ("ANUNCIO", {"status": "active"}) in _put_var      # o teste de escrita de antes
       and not any(c == "ANUNCIO" and b.get("status") == "paused" for c, b in _put_var))
    _lm = dict(zip(COLUNAS, linha_da_memoria("Op", "ml2", _cv["pausar"][0], "Léo",
                                            datetime(2026, 12, 18, 10, 0), "19/12/2026 08:00")))
    ok("variação: a memória guarda a variação e o estoque de antes",
       _lm["variacao"] == "101" and _lm["estoque_antes"] == 7 and _lm["status_antes"] == "estoque")
    _fr, _ = executor("ml2", "t", "active", _req_v)
    _rr = _fr(a_reativar([_lm], datetime(2026, 12, 19, 9, 0)))
    ok("reativar: a variação volta ao estoque que tinha (7)",
       _rr and _rr[0][1] and _vars["V1"]["available_quantity"] == 7)
    _vars["V2"]["available_quantity"] = 0
    ok("variação que já estava em 0: não mexe e diz",
       "já estava com estoque 0" in conferir_ml("ml2", "t", "55", [{"item": "MV", "variacao": "102"}],
                                                 _req_v)["erros"][0][1])
    _vars.pop("V2")
    ok("ALERTA se o número de variações mudou depois do pedido",
       not mudar_estoque_variacao("ml2", "t", "MV", "101", 0,
                                  lambda m, c, t, cam, p=None, co=None: (
                                      ([{"code": 200, "body": {"id": "MV", "variations": (
                                          [dict(v) for v in _vars.values()] if m == "GET" and not _put_var2
                                          else [])}}], "") if cam == "/items"
                                      else (_put_var2.append(1), ({}, ""))[1]))[0]
       if (_put_var2 := []) == [] else False)
    # SHOPEE: zerar variação, pela cadeia (conferir → executor → memória →
    # reativar), com uma Shopee falsa na forma da doc v2.
    _mods = {"77": {"model_id": 77, "stock_info_v2": {"seller_stock": [{"stock": 5}]}},
             "78": {"model_id": 78, "stock_info_v2": {"seller_stock": [{"location_id": "BRZ", "stock": 3}]}},
             "79": {"model_id": 79, "stock_info_v2": {"seller_stock": [{"stock": 0}]}},
             "80": {"model_id": 80, "stock_info_v2": {"seller_stock": [{"stock": 2}],
                                                      "shopee_stock": [{"stock": 9}]}},
             "81": {"model_id": 81, "stock_info_v2": {"seller_stock": [{"stock": 4}]}},
             # uma variação NÃO pedida: o pedido é parcial (zera); pedir todas = UNLIST
             "83": {"model_id": 83, "stock_info_v2": {"seller_stock": [{"stock": 1}]}}}
    _env_s, _recusa, _surda = [], {"81": "error_busi_update_stock_failed: reserved promotion stock"}, set()

    def _chamar_s(cred, cam, params=None):
        if cam == "/api/v2/product/get_model_list":
            return {"response": {"model": [dict(m) for m in _mods.values()]}}, ""
        return {"response": {"item_list": []}}, ""

    def _escrever_s(cred, cam, corpo):
        _env_s.append((cam, corpo))
        sl = corpo["stock_list"][0]
        mid = str(sl["model_id"])
        if mid in _recusa:
            return {"response": {"failure_list": [{"model_id": int(mid), "failed_reason": _recusa[mid]}],
                                 "success_list": []}}, ""
        if mid not in _surda:
            _mods[mid]["stock_info_v2"]["seller_stock"][0]["stock"] = sl["seller_stock"][0]["stock"]
        return {"response": {"failure_list": [], "success_list": [{"model_id": int(mid)}]}}, ""
    _its_s = [{"item": "9", "variacao": v, "titulo": "Porta 2 Relógio + Jóias"}
              for v in ("77", "78", "79", "80", "81", "99")]
    _cs2 = conferir_shopee("shp1", ("p",), _its_s, _chamar_s)
    ok("Shopee: variação com estoque vai zerar e guarda o estoque; 0, Full e inexistente não mexem",
       [(x["variacao"], x["estoque_antes"], x["acao"]) for x in _cs2["pausar"]]
       == [("77", 5, "zerar"), ("78", 3, "zerar"), ("81", 4, "zerar")]
       and [e[1] for e in _cs2["erros"]][1] == SHOPEE_FULL
       and any("79 já estava com estoque 0" in e[1] for e in _cs2["erros"])
       and any("99 não existe" in e[1] for e in _cs2["erros"]))
    _fs, _ = executor("shp1", ("p",), "paused", escrever=_escrever_s, chamar=_chamar_s)
    _rs2 = {it["variacao"]: (okk, m) for it, okk, m in _fs(_cs2["pausar"])}
    ok("Shopee: update_stock na forma da doc — location_id só quando o modelo tem armazém",
       _env_s[0] == ("/api/v2/product/update_stock",
                     {"item_id": 9, "stock_list": [{"model_id": 77, "seller_stock": [{"stock": 0}]}]})
       and _env_s[1][1]["stock_list"][0]["seller_stock"] == [{"location_id": "BRZ", "stock": 0}])
    ok("Shopee: zerou 77 e 78; a recusa da promoção chega com o failed_reason",
       _rs2["77"][0] and _rs2["78"][0] and not _rs2["81"][0]
       and "reserved promotion stock" in _rs2["81"][1]
       and _estoques(_mods["77"])[0][0]["stock"] == 0)
    _regs_s = [dict(zip(COLUNAS, linha_da_memoria("Op", "shp1", it, "Léo", datetime(2026, 12, 18, 10, 0), "")))
               for it in _cs2["pausar"] if _rs2[it["variacao"]][0]]
    _fr2, _ = executor("shp1", ("p",), "active", escrever=_escrever_s, chamar=_chamar_s)
    _back = {it["variacao"]: okk for it, okk, _m in _fr2(pendentes(_regs_s))}
    ok("Shopee PELA MEMÓRIA: reativar devolve o estoque guardado de cada variação",
       _back == {"77": True, "78": True}
       and _estoques(_mods["77"])[0][0]["stock"] == 5 and _estoques(_mods["78"])[0][0]["stock"] == 3)
    _surda.add("77")
    _ac = mudar_estoque_shopee(("p",), "9", "77", 0, _escrever_s, _chamar_s)
    ok("Shopee aceitou e a releitura ainda mostra o de antes (o dono mediu: estava 0) → feito, "
       "«pedido aceito», a rotina confere",
       _ac[0] is True and _ac[1].startswith(ACEITO + ": variação 77 — a releitura ainda mostrava 5"))
    _rec = mudar_estoque_shopee(("p",), "9", "81", 0, _escrever_s, _chamar_s)
    ok("a recusa da Shopee (failure_list) continua falha", _rec[0] is False and "recusou" in _rec[1])
    _mz = mudar_estoque_shopee(("p",), "9", "77", 0, _escrever_s, _chamar_s)[1]
    ok("Shopee sem efeito: a mensagem leva o pedido, a resposta e o estoque por armazém antes/depois",
       '"model_id": 77' in _mz and '"success_list": [{"model_id": 77}]' in _mz
       and "seller antes [{'stock': 5}] depois [{'stock': 5}]" in _mz and "shopee antes [] depois []" in _mz)
    # TODAS AS VARIAÇÕES PEDIDAS → UNLIST DO ANÚNCIO (dono, 18/12), pela
    # cadeia: conferência → executor → memória → reativação.
    _m50 = {"1": {"model_id": 1, "stock_info_v2": {"seller_stock": [{"stock": 4}]}},
            "2": {"model_id": 2, "stock_info_v2": {"seller_stock": [{"stock": 0}]}}}
    _env50 = []

    def _ch50(cred, cam, params=None):
        if cam == "/api/v2/product/get_model_list":
            return {"response": {"model": [dict(m) for m in _m50.values()]}}, ""
        if cam == "/api/v2/product/get_item_base_info":
            return {"response": {"item_list": [{"item_id": 50, "item_status": "NORMAL"}]}}, ""
        return {}, "?"

    def _es50(cred, cam, corpo):
        _env50.append((cam, corpo))
        if cam.endswith("unlist_item"):
            return {"response": {"success_list": [{"item_id": x["item_id"]} for x in corpo["item_list"]],
                                 "failure_list": []}}, ""
        sl = corpo["stock_list"][0]
        _m50[str(sl["model_id"])]["stock_info_v2"]["seller_stock"][0]["stock"] = sl["seller_stock"][0]["stock"]
        return {"response": {"success_list": [{"model_id": sl["model_id"]}], "failure_list": []}}, ""
    _its50 = [{"item": "50", "variacao": "1", "titulo": "Kit + (2)"},
              {"item": "50", "variacao": "2", "titulo": "Kit + (2)", "estoque_antes": 6}]   # 2: já zerada, 6 guardado
    _c50 = conferir_shopee("shp1", ("p",), _its50, _ch50)
    ok("todas as variações pedidas: UNLIST do anúncio, status_antes NORMAL, estoque GUARDADO vence o de agora",
       [(x["variacao"], x["acao"], x["status_antes"], x["estoque_antes"]) for x in _c50["pausar"]]
       == [("1", "unlist", "NORMAL", 4), ("2", "unlist", "NORMAL", 6)] and not _c50["erros"])
    _g50, _ = executor("shp1", ("p",), "paused", escrever=_es50, chamar=_ch50)
    _r50 = _g50(_c50["pausar"][:1]) + _g50(_c50["pausar"][1:])      # dois lotes: um UNLIST só
    ok("UNLIST uma vez por anúncio, mesmo com as variações em lotes diferentes",
       [c for c, _b in _env50] == ["/api/v2/product/unlist_item"] and all(r[1] for r in _r50)
       and "anúncio inteiro" in _r50[0][2])
    _mem50 = [dict(zip(COLUNAS, linha_da_memoria("Regra", "shp1", it, "Léo", datetime(2026, 12, 18, 21, 0), "")))
              for it, okk, _m in _r50]
    _env50.clear()
    _b50, _ = executor("shp1", ("p",), "active", escrever=_es50, chamar=_ch50)
    _rb50 = _b50(pendentes(_mem50))
    ok("PELA MEMÓRIA: a volta tira do UNLIST uma vez e devolve o estoque guardado de cada variação",
       [c for c, _b in _env50].count("/api/v2/product/unlist_item") == 1
       and _env50[0][1]["item_list"] == [{"item_id": 50, "unlist": False}]
       and _estoques(_m50["1"])[0][0]["stock"] == 4 and _estoques(_m50["2"])[0][0]["stock"] == 6
       and all(r[1] for r in _rb50))
    _m50["3"] = {"model_id": 3, "stock_info_v2": {"seller_stock": [{"stock": 2}]}}
    ok("variação parcial (falta uma) continua zerando, sem UNLIST",
       [x["acao"] for x in conferir_shopee("shp1", ("p",), _its50, _ch50)["pausar"]] == ["zerar", "zerar"])
    # AS ZERAGENS ACEITAS (18/12): a rotina relê e confirma, ou devolve.
    _ag3 = datetime(2026, 12, 18, 21, 30)
    _velha = linha_de_falha("Shopee", "shp2", {"item": "58219968914", "variacao": "238815246668",
                                               "estoque_antes": 100, "titulo": "Kit C/10"}, "Léo", _ag3, "",
                            "a Shopee mostra estoque 100 na variação 238815246668, e não 0")
    _nova = linha_da_memoria("Shopee", "shp2", {"item": "58219968914", "variacao": "238815246669",
                                                "estoque_antes": 7, "status_antes": ANTES_ESTOQUE},
                             "Léo", _ag3, "")
    _nova[COLUNAS.index("resultado")] = ACEITO + ": variação 238815246669 — a releitura ainda mostrava 7"
    _memA = [dict(zip(COLUNAS, l)) for l in (_velha, _nova)]
    _memA[0]["item"], _memA[0]["variacao"] = 58219968914, 238815246668      # gspread: número
    _alvo = aceitos_a_conferir(_memA)
    ok("aceitos a conferir: a velha (falha com o texto antigo) e a nova, com o estoque guardado",
       [(r["_linha"], r["_guardado"]) for r in _alvo] == [(2, 100), (3, 7)])
    _mk = marcas_dos_aceitos(_alvo, {("58219968914", "238815246668"): 0, ("58219968914", "238815246669"): 3})
    ok("0 agora → zerada com o estoque de antes; > 0 → volta a falha repetível, estoque guardado",
       _mk == [(2, ANTES_ESTOQUE, "variação 238815246668 zerada (a rotina conferiu)", 100),
               (3, "", "a rotina conferiu: a variação 238815246669 continua com 3 — não zerou", 7)]
       and faixas_pausado(_mk[:1], _ag3)[0] == {"range": "F2:G2", "values": [[ANTES_ESTOQUE, "18/12/2026 21:30"]]}
       and adianta_repetir(_mk[1][2]))
    ok("«Tentar de novo» espera a rotina: o texto antigo não se repete; a zerada aceita não vira «estoque voltou»",
       not adianta_repetir(_velha[COLUNAS.index("resultado")])
       and not zeradas_a_conferir([dict(zip(COLUNAS, _nova))]))
    _acesso_real, _mc = acesso, []
    acesso = lambda c: (("p",), "")
    try:
        _n = conferir_aceitos(_memA, _ag3, lambda m: None, marcar=lambda m, a: _mc.extend(m),
                              chamar=lambda cred, cam, params=None: ({"response": {"model": [
                                  {"model_id": 238815246668, "stock_info_v2": {"seller_stock": [{"stock": 0}]}},
                                  {"model_id": 238815246669, "stock_info_v2": {"seller_stock": [{"stock": 3}]}}]}}, ""))
    finally:
        acesso = _acesso_real
    ok("PELA CADEIA: conferir_aceitos lê a Shopee e marca as duas", _n == 2 and _mc == _mk)
    # O ERRO NA VARIAÇÃO CERTA (18/12): três variações do MESMO anúncio com
    # erros diferentes, pela thread de verdade com a conferência de verdade.
    _ANDAMENTO.clear()
    _buf_v = []
    for _t in disparar({"shp1": [{"item": "9", "variacao": v, "titulo": "Porta 2 Relógio + Jóias"}
                                 for v in ("79", "80", "99")]}, {"shp1": ("p",)}, "paused",
                       _buf_v.extend, escrever=_escrever_s, log=lambda m: None,
                       conferir={"shp1": lambda its: conferir_shopee("shp1", ("p",), its, _chamar_s)}):
        _t.join(5)
    _por_var = {it.get("variacao"): m for it, okk, m in _buf_v if not okk}
    ok("cada variação recebe o SEU erro (antes: todas caíam na última)",
       sorted(_por_var) == ["79", "80", "99"] and "79 já estava com estoque 0" in _por_var["79"]
       and _por_var["80"] == SHOPEE_FULL and "99 não existe" in _por_var["99"])
    ok("item_do_erro: com o item, ele; sem (formato antigo), pelo nº do anúncio",
       item_do_erro(("9", "x", {"item": "9", "variacao": "79"}), {"9": {"item": "9", "variacao": "99"}})["variacao"] == "79"
       and item_do_erro(("9", "x"), {"9": {"item": "9", "_linha": 4}})["_linha"] == 4
       and item_do_erro(("8", "x"), {}) == {"item": "8"})
    ok("Shopee Full (anúncio sem variação com estoque no armazém da Shopee): não pausa",
       conferir_shopee("shp1", ("p",), [{"item": "5"}],
                       lambda *a: ({"response": {"item_list": [{"item_id": 5, "item_status": "NORMAL",
                                    "stock_info_v2": {"shopee_stock": [{"stock": 3}]}}]}}, ""))
       == {"pausar": [], "ja": [], "erros": [("5", SHOPEE_FULL, {"item": "5"})]})

    # ESTOQUE QUE VOLTOU (18/12), pela memória de verdade: a variação 77 foi
    # zerada pela cadeia acima; uma integração devolve 6 a ela.
    _mem_z = [dict(zip(COLUNAS, linha_da_memoria("Op", "shp1", dict(it, status_antes=ANTES_ESTOQUE),
                                                   "Léo", datetime(2026, 12, 18, 10, 0), "")))
              for it in _cs2["pausar"][:2]]
    _mods["77"]["stock_info_v2"]["seller_stock"][0]["stock"] = 6
    _mods["78"]["stock_info_v2"]["seller_stock"][0]["stock"] = 0
    _av, _lz = [], []
    _g3 = dict(globals())
    globals()["acesso"] = lambda c: (("p",), "")
    try:
        _nz = conferir_zeradas(_mem_z, _lz.append, chamar=_chamar_s, marcar=_av.extend)
    finally:
        globals()["acesso"] = _g3["acesso"]
    ok("estoque que voltou sozinho: avisa a 77 (6), não a 78 (0), e não zera de novo",
       _nz == 1 and _av == [(2, aviso_voltou("77", 6))] and "sincronizando" in _lz[0]
       and _estoques(_mods["77"])[0][0]["stock"] == 6)
    _mem_z[0]["resultado"] = _av[0][1]
    ok("o aviso sai UMA vez; reativada não é conferida",
       [r["variacao"] for r in zeradas_a_conferir(_mem_z)] == ["78"]
       and zeradas_a_conferir([dict(_mem_z[1], reativado_em="19/12/2026 08:00")]) == [])
    _ml_z = {"MV": {"id": "MV", "variations": [{"id": 101, "available_quantity": 3}]}}
    ok("estoque que voltou, ML: lê a variação pelo multiget",
       estoque_atual("ml2", "t", [{"item": "MV", "variacao": "101"}, {"item": "MV", "variacao": "9"}],
                     req=lambda m, c, t, cam, p=None, co=None: (
                         [{"code": 200, "body": _ml_z[i]} for i in p["ids"].split(",")], ""))
       == {("MV", "101"): 3, ("MV", "9"): None})

    # O RODÍZIO (Triagem, 01/01), pela cadeia: 450 variações zeradas na
    # memória de verdade (`linha_da_memoria`), três rodadas seguidas de 15 min.
    # Antes, `alvo[:200]` relia as MESMAS 200 sempre — as outras 250 nunca.
    _FZ = __import__("datetime").timezone(__import__("datetime").timedelta(hours=-3))
    _mem_r = [dict(zip(COLUNAS, linha_da_memoria(
        "Fim de ano", "ml2", {"item": f"MZ{n}", "variacao": str(9000 + n), "titulo": "Porta 2 Relógio + Jóias",
                              "status_antes": ANTES_ESTOQUE, "estoque_antes": 5},
        "Léo", datetime(2026, 12, 20, 10, 0, tzinfo=_FZ), "04/01/2027 08:00"))) for n in range(450)]
    _lidos_r, _log_r = [], []
    def _req_r(m, c, t, cam, p=None, co=None):
        ids = p["ids"].split(",")
        _lidos_r[-1].update(ids)
        return [{"code": 200, "body": {"id": i, "variations": [{"id": 9000 + int(i[2:]),
                                                               "available_quantity": 0}]}} for i in ids], ""
    _g_r = dict(globals())
    globals()["acesso"] = lambda c: ("t", "")
    try:
        for _min in (0, 15, 30):
            _lidos_r.append(set())
            conferir_zeradas(_mem_r, _log_r.append, req=_req_r, marcar=lambda m: None,
                             agora=datetime(2027, 1, 1, 15, _min, tzinfo=_FZ))
    finally:
        globals()["acesso"] = _g_r["acesso"]
    ok("rodízio: cada rodada lê no máximo 200, as três rodadas cobrem as 450, nenhuma repete a outra",
       all(len(x) <= TETO_ZERADAS for x in _lidos_r)
       and set().union(*_lidos_r) == {f"MZ{n}" for n in range(450)}
       and not (_lidos_r[0] & _lidos_r[1]) and "fatia" in _log_r[0])
    # O MESMO RODÍZIO nas zeragens aceitas da Shopee (o irmão, Forma 1).
    _mem_a = [dict(r, conta="shp2", item=str(70000 + n), resultado=f"{ACEITO}: variação {9000 + n}")
              for n, r in enumerate(_mem_r)]
    _lidos_a = []
    def _chamar_a(cred, cam, params):
        _lidos_a[-1].add(str(params.get("item_id")))
        return {"response": {"model": [{"model_id": 9000 + int(params["item_id"]) - 70000,
                                        "stock_info_v2": {"seller_stock": [{"stock": 0}]}}]}}, ""
    globals()["acesso"] = lambda c: (("p",), "")
    try:
        for _min in (0, 15, 30):
            _lidos_a.append(set())
            conferir_aceitos(_mem_a, datetime(2027, 1, 1, 15, _min, tzinfo=_FZ), lambda m: None,
                             chamar=_chamar_a, marcar=lambda m, a: None)
    finally:
        globals()["acesso"] = _g_r["acesso"]
    ok("rodízio nas zeragens aceitas: ≤ 200 por rodada, as três rodadas cobrem as 450",
       all(len(x) <= TETO_ZERADAS for x in _lidos_a)
       and set().union(*_lidos_a) == {str(70000 + n) for n in range(450)})
    # A QUE JÁ VENCEU não é conferida: o estoque dela é o próprio Studio que
    # devolve (01/01, os nove da ML2 acusados de «integração»).
    _venc = dict(_mem_r[0], reativar_em="01/01/2027 15:00")
    ok("vencida (hora de reativar já passou) fica fora da conferência das zeradas; a futura, dentro",
       zeradas_a_conferir([_venc], datetime(2027, 1, 1, 16, 45, tzinfo=_FZ)) == []
       and len(zeradas_a_conferir([_mem_r[1]], datetime(2027, 1, 1, 16, 45, tzinfo=_FZ))) == 1)

    # A RELEITURA COM ERRO NÃO É RESULTADO (01/01), pela cadeia da reativação:
    # `executor` → `_mudar_um_ml` → `mudar_estoque_variacao`, com a linha da
    # memória. O PUT é aceito; a releitura cai no 401 (o token da ML2 caiu às
    # 15:33 no meio da rodada) — antes virava «sumiu do anúncio».
    _chamadas_4 = []
    def _req_401(m, c, t, cam, p=None, co=None):
        _chamadas_4.append(m)
        if m == "PUT":
            return {"id": 9000}, ""
        if "PUT" in _chamadas_4:
            return None, "Mercado Livre recusou o token da ML2 (401)"
        ids = (p or {}).get("ids", cam.rsplit("/", 1)[-1]).split(",")
        corpo = [{"code": 200, "body": {"id": i, "variations": [{"id": 9000, "available_quantity": 0},
                                                              {"id": 9001, "available_quantity": 0}]}}
                 for i in ids]
        return (corpo if p and "ids" in p else corpo[0]["body"]), ""
    _fz4, _tam4 = executor("ml2", "t", "active", _req_401)
    _res4 = _fz4([dict(_mem_r[0], item="MZ0", variacao="9000")])
    _msg4 = _res4[0][2] if _res4 else ""
    ok("releitura 401 depois do PUT aceito: «não consegui conferir» (repetível), nunca «sumiu» nem «agora tem 0»",
       _res4 and _res4[0][1] is False and "não consegui conferir" in _msg4 and "401" in _msg4
       and "sumiu" not in _msg4 and "agora tem" not in _msg4 and adianta_repetir(_msg4)
       and "PUT" in _chamadas_4)

    # REGRA DO DONO (18/12): reativar religa o Flex de TODO Full da operação,
    # menos quando o estoque físico acabou.
    import indice_anuncios as _ixt
    _ix_l = []
    for _it, _var, _sku in (("MLB7", "", "PRJ-2+J"), ("MLB8", "11", "CXR (5)"), ("MLB8", "12", "CXR (6)"),
                            ("MLB9", "", "SEMCAD")):
        _l = [""] * len(_ixt.COLUNAS)
        _l[0], _l[1], _l[2], _l[3], _l[4], _l[6] = "Mercado Livre", "ML1", _it, _var, "Porta 2 Relógio + Jóias", _sku
        _ix_l.append(_l)
    _prods = [{"id": "P1", "sku": "prj-2+j ", "ean": "789", "ativo": "1"},
              {"id": "P2", "sku": "CXR (5)", "ean": "790", "ativo": "1"},
              {"id": "P3", "sku": "CXR (6)", "ean": "791", "ativo": "1"}]
    _movs = [{"produto_id": "P1", "local": "fisico", "qtd": "4"}, {"produto_id": "P1", "local": "full_ml1", "qtd": "9"},
             {"produto_id": "P2", "local": "fisico", "qtd": "0"}, {"produto_id": "P3", "local": "fisico", "qtd": "2"},
             {"produto_id": "P3", "local": "fisico", "qtd": "-2"}]
    ok("estoque físico pelo cadastro: SKU com símbolo e maiúscula; o Full não conta; sem cadastro = None",
       fisico_do_anuncio(_ix_l, _prods, _movs, "ml1", "MLB7") == 4
       and fisico_do_anuncio(_ix_l, _prods, _movs, "ml1", "MLB8") == 0
       and fisico_do_anuncio(_ix_l, _prods, _movs, "ml1", "MLB8", "12") == 0
       and fisico_do_anuncio(_ix_l, _prods, _movs, "ml1", "MLB9") is None
       and fisico_do_anuncio(_ix_l, _prods, _movs, "ml2", "MLB7") is None)
    # A LEITURA de verdade do estoque (Subida, 18/12): `_fisico_padrao` lê o
    # índice e `estoque._carregar_sem_cache` — sem o cache de 2 min da tela
    # nem as linhas anexadas pelo bipe (`lentidao-bipe`): a planilha de agora.
    import estoque as _est
    _orig_cs, _orig_la2 = _est._carregar_sem_cache, _ixt.ler_aba
    _log_f = []
    try:
        _est._carregar_sem_cache = lambda: (_prods, _movs + [{"produto_id": "P1", "local": "fisico", "qtd": "1"}], [])
        _ixt.ler_aba = lambda: _ix_l
        _fp = _FISICO_REAL(_log_f.append)
        _ok_le = _fp("ml1", "MLB7", "") == 5 and _fp("ml1", "MLB9", "") is None

        def _cai():
            raise ConnectionError("planilha fora")
        _est._carregar_sem_cache = _cai
        _fp2 = _FISICO_REAL(_log_f.append)
        _ok_cai = _fp2("ml1", "MLB7", "") is None and "desconhecido" in (_log_f[-1] if _log_f else "")
    finally:
        _est._carregar_sem_cache, _ixt.ler_aba = _orig_cs, _orig_la2
    ok("_fisico_padrao lê estoque._carregar_sem_cache (a planilha de agora, com o bipe novo); "
       "planilha fora = desconhecido, e diz",
       _ok_le and _ok_cai)
    _post = []

    def _req_r(m, c, t, cam, p=None, co=None):
        if m == "POST":
            _post.append(cam.split("/")[5])
            return {}, ""
        return {"has_flex": cam.split("/")[5] in _post}, ""
    _regs_r = [dict(zip(COLUNAS, linha_de_falha("Natal + (2)", "ml1", {"item": i, "titulo": "Porta 2 Relógio + Jóias"},
                                                 "Léo", datetime(2026, 12, 18, 15, 0), "",
                                                 f"{NADA_FULL} (has_flex=false)"))) for i in ("MLB7", "MLB8", "MLB9")]
    _fr_r, _ = executor("ml1", "t", "active", _req_r,
                        fisico=lambda c, i, v: fisico_do_anuncio(_ix_l, _prods, _movs, c, i, v))
    _out_r = {it["item"]: (okk, m) for it, okk, m in _fr_r(pendentes(_regs_r))}
    ok("reativar PELA MEMÓRIA: Full sem Flex religa; físico 0 não religa e diz; desconhecido religa e diz",
       [r["status_antes"] for r in _regs_r] == [FULL_SEM_FLEX] * 3
       and _out_r["MLB7"][0] and _out_r["MLB7"][1].endswith("estoque físico 4")
       and _out_r["MLB8"] == (False, SEM_FISICO)
       and _out_r["MLB9"][0] and _out_r["MLB9"][1].endswith("estoque físico desconhecido")
       and sorted(_post) == ["MLB7", "MLB9"])
    # A conferência dentro da thread: o que não mudou também chega à memória.
    _ANDAMENTO.clear()
    _chegou = []
    for _t in disparar({"ml3": [{"item": "A1", "titulo": "Kit + (2)"}, {"item": "A2"}]}, {"ml3": "t"}, "paused",
                       _chegou.extend, req=lambda *a, **k: ({"status": "paused"}, ""), log=lambda m: None,
                       conferir={"ml3": lambda its: {"pausar": [], "ja": [its[0]],
                                                     "erros": [("A2", f"{NADA_FULL} (has_flex=false)")]}}):
        _t.join(5)
    ok("toda falha da conferência chega à memória (antes: só a tela, cortada em 300)",
       [(it["item"], okk) for it, okk, _m in _chegou] == [("A1", False), ("A2", False)]
       and _chegou[1][2].startswith(NADA_FULL))

    # «Tentar de novo os que deram erro» (18/12): só o que adianta repetir, da
    # última operação com erro.
    _ag_e = datetime(2026, 12, 18, 15, 0)
    _mem_e = [dict(zip(COLUNAS, linha_de_falha(n, c, {"item": i, "titulo": "Porta 2 Relógio + Jóias"}, "Léo",
                                               _ag_e, "", m)))
              for n, c, i, m in (("Antiga", "ml1", "A0", "Mercado Livre respondeu 429: x"),
                                 ("Natal + (2)", "ml1", "B1", "Mercado Livre respondeu 409: can't"),
                                 ("Natal + (2)", "ml2", "B2", "situação «under_review» — não mexo"),
                                 ("Natal + (2)", "ml2", "B3", "já estava desativado — o Studio não mexeu"),
                                 ("Natal + (2)", "shp1", "B4", "variação 7: a Shopee recusou — error_busi"),
                                 ("Natal + (2)", "ml1", "B5", f"{NADA_FULL} (has_flex=false)"),
                                 ("Natal + (2)", "ml3", "B6", "variação 9 já estava com estoque 0 — não mexi"))]
    _mem_e.append(dict(zip(COLUNAS, linha_da_memoria("Natal + (2)", "ml1", {"item": "B7", "status_antes": "active"},
                                                     "Léo", _ag_e, ""))))
    _ne, _ee = erros_da_desativacao(_mem_e)
    ok("refazer: só a última operação, e só o que adianta repetir (409, Shopee recusou)",
       _ne == "Natal + (2)" and [r["item"] for r in _ee] == ["B1", "B4"])
    ok("refazer na reativação: falha de reativar repete; sem estoque físico não",
       [r["item"] for r in erros_da_reativacao([{"item": "R1", "resultado": "Mercado Livre respondeu 500: x"},
                                                {"item": "R2", "resultado": SEM_FISICO},
                                                {"item": "R3", "resultado": ""}])] == ["R1"])

    # ── REATIVAÇÃO PROGRAMADA E CANCELAR (dono, 21/12) ──
    # A memória pelos ESCRITORES reais, lida como o gspread devolve (dict por
    # coluna, ID da Shopee int), com a variação REPETIDA (duas linhas, como as
    # 4 do Banco Retrátil na ML2) e o «já estava desativado» da desativação.
    _fz = timezone(timedelta(hours=-3))
    _ag = datetime(2026, 12, 18, 15, 42, tzinfo=_fz)
    _op = "Desativação fim de ano 2026"
    _lin = [linha_da_memoria(_op, "ml2", {"item": "MLB3000272545", "titulo": "Banco Retrátil + (2)",
                                          "variacao": "175929942766", "status_antes": ANTES_ESTOQUE,
                                          "estoque_antes": 1}, "Léo", _ag, "01/01/2027 15:00"),
            linha_da_memoria(_op, "ml2", {"item": "MLB3000272545", "titulo": "Banco Retrátil + (2)",
                                          "variacao": "175929942766", "status_antes": ANTES_ESTOQUE,
                                          "estoque_antes": 1}, "Léo", _ag, "01/01/2027 15:00"),
            linha_da_memoria(_op, "shp1", {"item": "22912345678", "titulo": "Porta 2 Relógio + Jóias",
                                           "status_antes": "NORMAL"}, "Léo", _ag, "01/01/2027 15:00"),
            linha_de_falha(_op, "shp2", {"item": "58219968914", "titulo": "Dados Coloridos"}, "Léo", _ag,
                           "01/01/2027 15:00", "já estava desativado — o Studio não mexeu"),
            linha_de_falha(_op, "ml1", {"item": "MLB77", "variacao": "9", "titulo": "Kit"}, "Léo", _ag,
                           "01/01/2027 15:00", "variação 9 já estava com estoque 0 — não mexi")]
    _mrp = [dict(zip(COLUNAS, l)) for l in _lin]
    _mrp[2]["item"] = 22912345678                      # o gspread devolve número
    _fim = datetime(2027, 1, 1, 15, 0, tzinfo=_fz)
    ok("vai reativar: a regra da tela (hora_de_reativar) é a da rotina (a_reativar), sem o corte da hora",
       [r["_linha"] for r in a_reativar(_mrp, _fim)]
       == [i for i, r in enumerate(_mrp, 2) if hora_de_reativar(r, _fz)] == [2, 3, 4])
    ok("vai reativar: «já estava desativado» e «já estava com estoque 0» NÃO voltam",
       hora_de_reativar(_mrp[3], _fz) is None and hora_de_reativar(_mrp[4], _fz) is None)
    ok("vai reativar: antes da hora, a rotina não pega", a_reativar(_mrp, _fim - timedelta(minutes=1)) == [])

    def _aplica(mem, corpo):
        """O batch_update da planilha, numa cópia da memória (A1:B1 → colunas)."""
        mem = [dict(r) for r in mem]
        for f in corpo:
            ini, fim_ = f["range"].split(":")
            c0, c1 = ord(ini[0]) - ord("A"), ord(fim_[0]) - ord("A")
            for j, v in enumerate(f["values"][0][:c1 - c0 + 1]):
                mem[int(ini[1:]) - 2][COLUNAS[c0 + j]] = v
        return mem
    _cx = _aplica(_mrp, faixas_cancelar([2, 3], datetime(2027, 1, 1, 14, 59, tzinfo=_fz), "Léo"))
    ok("cancelar às 14:59: a rodada das 15:00 NÃO reativa, e o «Reativar os N» não pega",
       [r["_linha"] for r in a_reativar(_cx, _fim)] == [4]
       and [r["_linha"] for r in pendentes(_cx)] == [4])
    ok("cancelar: as duas linhas repetidas da variação, e a linha continua DESATIVADA (não «reativada»)",
       all(cancelada(_cx[i]) and not reativado(_cx[i]) and not str(_cx[i]["reativar_em"]) for i in (0, 1))
       and _cx[0]["reativado_em"].startswith("NÃO REATIVAR · 01/01/2027 14:59 · Léo"))
    ok("cancelar: a conferência das zeradas continua vigiando a variação cancelada",
       [r["_linha"] for r in zeradas_a_conferir(_cx)] == [2, 3])
    # A ESCRITA do cancelar: uma batch_update só, com o corpo de faixas_cancelar
    # (a aba trocada por um duplo — o auto-teste nunca toca a planilha).
    _gravou = []

    class _AbaDupla:
        def batch_update(self, corpo, value_input_option=None):
            _gravou.append((corpo, value_input_option))
    _aba_real, _aba = _aba, (lambda: _AbaDupla())
    cancelar_reativacao([], _fim, "Léo")
    cancelar_reativacao([7, 9], _fim, "Léo")
    _aba = _aba_real
    ok("cancelar_reativacao: nada a cancelar não escreve; senão UMA escrita, RAW, com o NÃO REATIVAR",
       _gravou == [(faixas_cancelar([7, 9], _fim, "Léo"), "RAW")]
       and _gravou[0][0][1]["values"][0][1].startswith(NAO_REATIVAR))
    ok("reativado: o que voltou de verdade (faixas_reativado) é reativado e não cancelado",
       reativado(_aplica(_mrp, faixas_reativado([(4, "reativado")], _fim))[2])
       and not cancelada(_aplica(_mrp, faixas_reativado([(4, "reativado")], _fim))[2]))
    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
