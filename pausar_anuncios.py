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

import streamlit as st

import ml_api as _ml

ABA = "anuncios_pausados"
COLUNAS = ("lote", "plataforma", "conta", "item", "titulo", "status_antes",
           "pausado_em", "quem", "reativar_em", "reativado_em", "resultado")
TESTE = 5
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


def conferir_ml(conta, tok, uid, itens, req):
    """{"pausar": [...], "ja": [...], "erros": [(item, motivo)]}. Não muda nada."""
    fora = {"pausar": [], "ja": [], "erros": []}
    por_id = {i["item"]: i for i in itens}
    lidos, falhas = _ml.ler_anuncios(conta, tok, list(por_id), "id,status,seller_id", req)
    for i, it in por_id.items():
        if i not in lidos:
            fora["erros"].append((i, falhas.get(i) or "o ML não achou este anúncio"))
            continue
        b = lidos[i]
        if uid and str(b.get("seller_id")) != str(uid):
            fora["erros"].append((i, f"não é da {conta.upper()}"))
        elif b.get("status") == "paused":
            fora["ja"].append(it)
        elif b.get("status") == "active":
            fora["pausar"].append({**it, "status_antes": "active"})
        else:
            fora["erros"].append((i, f"situação «{b.get('status')}» — não mexo"))
    if fora["pausar"]:
        erro = testar_escrita_ml(conta, tok, fora["pausar"][0]["item"], req)
        if erro:
            fora["erros"] += [(i["item"], f"o app NÃO pode escrever na {conta.upper()}: {erro}")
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
LOTE_SHOPEE = 50


def conferir_shopee(loja, cred, itens, chamar):
    """Mesmo formato de `conferir_ml`. `chamar` = shopee_api.chamar. Só lê."""
    fora = {"pausar": [], "ja": [], "erros": []}
    por_id = {str(i["item"]): i for i in itens}
    ids = list(por_id)
    lidos = {}
    for k in range(0, len(ids), LOTE_SHOPEE):
        lote = ids[k:k + LOTE_SHOPEE]
        corpo, erro = chamar(cred, "/api/v2/product/get_item_base_info",
                             {"item_id_list": ",".join(lote)})
        if erro:
            fora["erros"].extend((i, f"não consegui ler: {erro}") for i in lote)
            continue
        for b in ((corpo or {}).get("response") or {}).get("item_list") or []:
            lidos[str(b.get("item_id"))] = b
    for i, it in por_id.items():
        if any(e[0] == i for e in fora["erros"]):
            continue
        b = lidos.get(i)
        if b is None:
            fora["erros"].append((i, f"a {loja.upper()} não tem este anúncio"))
        elif b.get("item_status") == "UNLIST":
            fora["ja"].append(it)
        elif b.get("item_status") == "NORMAL":
            fora["pausar"].append({**it, "status_antes": "NORMAL"})
        else:
            fora["erros"].append((i, f"situação «{b.get('item_status')}» — não mexo"))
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


def a_reativar(registros, agora):
    """As linhas da memória cuja hora chegou e que ainda não foram reativadas.
    Só o que o Studio pausou e estava ativo antes. Pura."""
    fora = []
    for i, r in enumerate(registros, 2):
        if str(r.get("reativado_em") or "").strip():
            continue
        if str(r.get("status_antes") or "") not in ANTES_NO_AR:
            continue
        quando = str(r.get("reativar_em") or "").strip()
        try:
            hora = datetime.strptime(quando, FORMATO).replace(tzinfo=agora.tzinfo)
        except ValueError:
            continue
        if hora <= agora:
            fora.append({**r, "_linha": i})
    return fora


def pendentes(registros):
    """O que o Studio pausou e ainda não reativou (para «Reativar agora»)."""
    return [{**r, "_linha": i} for i, r in enumerate(registros, 2)
            if str(r.get("status_antes") or "") in ANTES_NO_AR
            and not str(r.get("reativado_em") or "").strip()]


def linha_da_memoria(lote, conta, it, quem, agora, reativar_em):
    plat = "ML" if conta.startswith("ml") else "Shopee"
    return [lote, plat, conta, it["item"], it.get("titulo", "")[:120],
            it.get("status_antes", ""), agora.strftime(FORMATO), quem,
            reativar_em, "", ""]


# ── Memória (planilha do Studio) ──────────────────────────────────────────────
def _aba():
    import gspread
    import sheets as _sh
    pl = _sh.planilha()
    try:
        return pl.worksheet(ABA)
    except gspread.exceptions.WorksheetNotFound:
        a = pl.add_worksheet(title=ABA, rows=10, cols=len(COLUNAS))
        a.append_row(list(COLUNAS), value_input_option="RAW")
        return a


def memoria():
    return _aba().get_all_records(value_render_option="UNFORMATTED_VALUE")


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


def marcar_reativados(marcas, agora):
    if marcas:
        _aba().batch_update(faixas_reativado(marcas, agora), value_input_option="RAW")


# ── Threads ───────────────────────────────────────────────────────────────────
ANOTAR_A_CADA = 20     # memória gravada aos poucos: reinício não a perde inteira


def executor(conta, credencial, status, req=None, escrever=None):
    """A função que muda UM lote desta conta: [it] → [(it, ok, msg)]."""
    if conta.startswith("ml"):
        req = req or _ml.requisitar

        def f(lote):
            return [(it, *mudar_ml(conta, credencial, it["item"], status, req)) for it in lote]
        return f, 1
    import shopee_api as _sp
    escrever = escrever or _sp.escrever
    return (lambda lote: mudar_shopee(credencial, lote, status == "paused", escrever)), LOTE_SHOPEE


def _trabalhar(conta, tok, itens, status, req, ao_terminar, escrever=None):
    """`ao_terminar([(it, ok, msg)])` recebe os resultados em pedaços de
    ANOTAR_A_CADA — uma escrita na planilha por pedaço, não por anúncio."""
    buf = []

    def _descarregar():
        if not buf:
            return
        try:
            ao_terminar(list(buf))
        except Exception as e:
            with _TRAVA:
                _ANDAMENTO[conta]["resultados"].extend(
                    (it["item"], "", False, f"mudou no ML, mas não anotei: {type(e).__name__}")
                    for it, okk, _m in buf if okk)
        buf.clear()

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
        print(f"Pausar {conta.upper()}: {_ANDAMENTO[conta]['feitos']}/{len(itens)}")
    _descarregar()
    with _TRAVA:
        _ANDAMENTO[conta]["rodando"] = False


def sem_acesso(conta, itens, erro, status="paused"):
    """Conta sem token/credencial vira ERRO por anúncio — nunca silêncio."""
    with _TRAVA:
        _ANDAMENTO[conta] = {"total": len(itens), "feitos": len(itens), "rodando": False,
                             "acao": status,
                             "resultados": [(i["item"], i.get("titulo", ""), False,
                                             f"não mexi: sem acesso ({erro})") for i in itens]}


def disparar(por_conta, tokens, status, ao_terminar, req=None, escrever=None):
    """`tokens`: {conta: token do ML | credencial da Shopee}, buscados na
    thread da tela. Conta com itens e sem acesso vira erro (`sem_acesso`)."""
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
                                   escrever),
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
def rodar_agendado(agora, log, simular=False, req=None, escrever=None):
    """Reativa o que venceu. Síncrono: roda fora do Studio. Devolve (ok, falhas)."""
    try:
        venc = a_reativar(memoria(), agora)
    except Exception as e:
        log(f"Pausas: não li a memória ({type(e).__name__}).")
        return 0, 0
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


def _marcar_log(marcas, agora, log):
    try:
        marcar_reativados(marcas, agora)
    except Exception as e:
        log(f"  Pausas: reativei, mas não anotei {len(marcas)} ({type(e).__name__}) — "
            "a próxima rodada tenta de novo e o ML só confirma o que já está ativo.")
    marcas.clear()


# ── A tela ────────────────────────────────────────────────────────────────────
def _uid(conta):
    return str((_ml._ler_da_planilha(conta) or {}).get("user_id", "")).strip()


def _ao_subir():
    arq = st.session_state.get("pa_arq")
    for k in ("pa_itens", "pa_avisos", "pa_conf", "pa_armado"):
        st.session_state.pop(k, None)
    if arq is None:
        return
    try:
        itens, avisos = ler_planilha(arq.getvalue())
    except Exception as e:
        itens, avisos = [], [f"não consegui abrir a planilha: {type(e).__name__}"]
    st.session_state["pa_itens"], st.session_state["pa_avisos"] = itens, avisos


def _ao_conferir():
    itens = [i for i in st.session_state.get("pa_itens") or [] if i["decisao"] == "pausar"]
    conf = {}
    for c in sorted({i["conta"] for i in itens}):
        dela = [i for i in itens if i["conta"] == c]
        tok, erro = acesso(c)
        if erro:
            conf[c] = {"pausar": [], "ja": [], "erros": [(i["item"], erro) for i in dela]}
            continue
        if c.startswith("ml"):
            conf[c] = conferir_ml(c, tok, _uid(c), dela, _ml.requisitar)
        else:
            import shopee_api as _sp
            conf[c] = conferir_shopee(c, tok, dela, _sp.chamar)
    st.session_state["pa_conf"] = conf
    st.session_state.pop("pa_armado", None)


def _armar(qual):
    st.session_state["pa_armado"] = qual


def _desarmar():
    st.session_state.pop("pa_armado", None)


def _ao_pausar(qual, quem):
    import placar_core as _pc
    conf = st.session_state.get("pa_conf") or {}
    por_conta = {c: v["pausar"] for c, v in conf.items()}
    if qual == "teste":
        sobra, corte = TESTE, {}
        for c, its in por_conta.items():
            corte[c], sobra = its[:sobra], sobra - len(its[:sobra])
        por_conta = corte
    d, h = st.session_state.get("pa_dia"), st.session_state.get("pa_hora")
    reativar_em = f"{d:%d/%m/%Y} {h:%H:%M}" if d and h else ""
    agora = _pc.agora_br()
    lote = agora.strftime("%Y%m%d-%H%M")
    tokens = {}
    for c, its in por_conta.items():
        if its:
            tok, erro = acesso(c)
            if erro:
                sem_acesso(c, its, erro)
            else:
                tokens[c] = tok

    def _anota(conta):
        def f(res):
            anotar([linha_da_memoria(lote, conta, it, quem, agora, reativar_em)
                    for it, okk, _m in res if okk])
        return f

    for c, its in por_conta.items():
        if c in tokens:
            disparar({c: its}, tokens, "paused", _anota(c))
    st.session_state.pop("pa_armado", None)
    st.session_state.pop("pa_conf", None)


def _ao_reativar_agora():
    regs = memoria()
    pend = pendentes(regs)
    tokens, por_conta = {}, {}
    for r in pend:
        por_conta.setdefault(str(r.get("conta")), []).append({**r, "item": str(r.get("item"))})
    for c, its in por_conta.items():
        tok, erro = acesso(c)
        if erro:
            sem_acesso(c, its, erro, "active")
        else:
            tokens[c] = tok
    import placar_core as _pc
    agora = _pc.agora_br()

    def _marca(res):
        marcar_reativados([(it["_linha"], "reativado" if okk else m) for it, okk, m in res],
                          agora)

    disparar({c: v for c, v in por_conta.items() if c in tokens}, tokens, "active", _marca)


@st.fragment(run_every="3s")
def _andamento_ao_vivo():
    a = andamento()
    for c in sorted(a):
        v = a[c]
        bons = sum(1 for r in v["resultados"] if r[2])
        verbo = "pausados" if v["acao"] == "paused" else "reativados"
        st.progress(v["feitos"] / max(v["total"], 1),
                    text=f"{c.upper()}: {v['feitos']} de {v['total']} · {bons} {verbo}"
                         + (" · rodando" if v["rodando"] else " · terminou"))
    ruins = [(c, r) for c in sorted(a) for r in a[c]["resultados"] if not r[2]]
    if ruins:
        with st.expander(f"⚠️ {len(ruins)} com problema", expanded=len(ruins) <= 10):
            for c, (item, tit, _ok, msg) in ruins[:300]:
                st.markdown(f"**{c.upper()}** · {item} · {tit[:60]} — {msg}")


def pagina(usuario_logado=None):
    import auth
    import placar_core as _pc
    if not auth.eh_dono(usuario_logado):
        st.error("Acesso restrito ao dono do Studio: esta tela pausa anúncios.")
        return
    st.markdown("### ⏸ Pausar anúncios — Mercado Livre e Shopee")
    st.caption("Sobe a planilha. Pausa só o que tem **N** em «Manter ativo? (S/N)»; "
               "S, vazio ou outro valor fica ativo.")
    _andamento_ao_vivo()
    st.file_uploader("Planilha (.xlsx)", type=["xlsx"], key="pa_arq", on_change=_ao_subir)
    for a in st.session_state.get("pa_avisos") or []:
        st.warning(a)
    itens = st.session_state.get("pa_itens")
    if itens:
        n = {d: sum(1 for i in itens if i["decisao"] == d) for d in ("pausar", "manter", "parcial")}
        st.markdown(f"**{n['pausar']}** a pausar · {n['manter']} ficam · "
                    f"{n['parcial']} parciais (não pausam)")
        parc = [i for i in itens if i["decisao"] == "parcial"]
        if parc:
            with st.expander(f"⚠️ {len(parc)} anúncio(s) com variação N e S — o ML pausa o "
                             "anúncio inteiro, então NÃO pausam"):
                for i in parc[:300]:
                    st.markdown(f"{i['conta'].upper()} · {i['item']} · {i['titulo'][:60]} · "
                                f"N em: {', '.join(i['variacoes_n'])[:80]}")
        st.button("🔎 Conferir nas contas", key="pa_conferir", on_click=_ao_conferir)
    conf = st.session_state.get("pa_conf")
    if conf:
        st.dataframe([{"Conta": c.upper(), "Vai pausar": len(v["pausar"]),
                       "Já pausado": len(v["ja"]), "Erro": len(v["erros"])}
                      for c, v in sorted(conf.items())], hide_index=True)
        erros = [(c, e) for c, v in sorted(conf.items()) for e in v["erros"]]
        if erros:
            with st.expander(f"⚠️ {len(erros)} não serão pausados"):
                for c, (item, motivo) in erros[:300]:
                    st.markdown(f"**{c.upper()}** · {item} — {motivo}")
        if any(c.startswith("shp") and v["pausar"] for c, v in conf.items()):
            st.info("Shopee: item em PROMOÇÃO não sai do ar (a Shopee recusa). As duas lojas "
                    "têm promoção geral até 30/04 — o teste com 5 mostra a resposta real.")
        hoje = _pc.agora_br().date()
        c1, c2 = st.columns(2)
        c1.date_input("Reativar em", min_value=hoje, format="DD/MM/YYYY", key="pa_dia")
        c2.time_input("Hora (Brasília)", key="pa_hora", step=900)
        total = sum(len(v["pausar"]) for v in conf.values())
        armado = st.session_state.get("pa_armado")
        if total and not armado:
            st.button(f"⏸ Pausar só {min(TESTE, total)} (teste)", key="pa_t",
                      on_click=_armar, args=("teste",))
            st.button(f"⏸ Pausar os {total}", key="pa_tudo", on_click=_armar, args=("tudo",))
        if armado:
            st.warning("Confirma? Pausar tira o anúncio da venda até a reativação.")
            st.button("Sim, pausar", key="pa_sim", on_click=_ao_pausar,
                      args=(armado, str(usuario_logado or "")))
            st.button("Cancelar", key="pa_nao", on_click=_desarmar)
    st.divider()
    st.button("▶️ Reativar agora tudo o que o Studio pausou", key="pa_reat",
              on_click=_ao_reativar_agora)


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import timezone, timedelta
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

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
    try:
        _log = []
        _r = rodar_agendado(_ag, _log.append, req=lambda *a, **k: ({"status": "active"}, ""))
    finally:
        globals()["memoria"], globals()["marcar_reativados"] = _g["memoria"], _g["marcar_reativados"]
        _ml.token = _tk
    ok("agendado: reativa A e marca a linha 2", _r == (1, 0) and _marc == [(2, "reativado")])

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

    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
