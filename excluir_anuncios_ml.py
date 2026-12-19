"""excluir_anuncios_ml.py — excluir no Mercado Livre os anúncios marcados na planilha.

O PEDIDO (dono, 19/11)
----------------------
O Renan preencheu a aba «Excluir» da Análise de Anúncios: coluna «EXCLUIR?»
com "s" ou "S" no que sai (ele trocou de maiúscula para minúscula na linha
413 — é a mesma marca). Em branco, fica. "Pode excluir com base nos 's' da
lista, independente se maiúsculo ou minúsculo."

O CAMINHO
---------
1. Subir a planilha. O Studio lê a aba «Excluir» (Conta, Código, Título).
2. Conferir: lê cada anúncio na conta dele (`/items?ids=`, 20 por vez) e
   separa o que já está finalizado, o que não é daquela conta e o que vai
   sair. Nada muda no ML neste passo.
3. Excluir: o dono clica, confirma, e o Studio finaliza (`status: closed`)
   e depois apaga (`deleted: true`) cada anúncio. Começa por um teste com
   5, para ver a resposta real antes dos 1.600.

A ROTA DA API NÃO FOI LIDA NA DOCUMENTAÇÃO: o site do ML recusou a leitura
automática (403, 19/11). Ela é a de sempre do `/items` — PUT com o campo
que muda —, e por isso o teste com 5 vem antes de tudo: a resposta do ML
aparece na tela, anúncio por anúncio.

A exclusão roda numa thread por conta (1.600 PUTs não cabem numa passada
da tela). A thread não lê `st.session_state`: recebe o token pronto e
escreve o andamento em `_ANDAMENTO`, global do módulo. Se o Studio
reiniciar no meio, nada se perde: «Conferir» de novo mostra o que já foi
finalizado e só sobra o resto.
"""
import threading

import streamlit as st

import ml_api as _ml

ABA = "Excluir"
LOTE = _ml.LOTE_ANUNCIOS   # o máximo do /items?ids= — um número só, o do leitor
TESTE = 5                 # o primeiro clique exclui só estes
VIVOS = ("active", "paused", "under_review", "inactive")

_TRAVA = threading.Lock()
_ANDAMENTO = {}           # conta -> {"total", "feitos", "resultados", "rodando"}

# O QUE O ACESSO QUE CAI NO MEIO ENSINOU (15/12): 1.618 marcados, 1.583 ainda
# no ar. A conta cujo token falhou era PULADA sem uma palavra, e o andamento
# só vivia em `_ANDAMENTO`: um deploy matava a thread e não sobrava rastro.
# Agora: conta sem token vira erro na tela; cada pedaço de ANOTAR_A_CADA vai
# para a aba REGISTRO da planilha do Studio e para o log do Railway.
REGISTRO = "excluir_registro"
COLUNAS_REGISTRO = ("quando", "conta", "item", "titulo", "ok", "mensagem")
ANOTAR_A_CADA = 20


# ── Puras ─────────────────────────────────────────────────────────────────────
def _cab(txt):
    return " ".join(str(txt or "").strip().lower().split())


MARCAS = ("s", "sim")      # 02/12: a planilha nova veio com «SIM» em 1.618
NAO_MARCAS = ("", "n", "nao", "não")


def marcado(valor):
    """«s» ou «sim», maiúsculo ou minúsculo, com ou sem espaço. Qualquer outra
    coisa (branco, "n", "não", "?") NÃO exclui — na dúvida o anúncio fica.

    02/12: a lista de 19/11 usava «s»; a seguinte veio com «SIM», e o Studio
    leu ZERO marcados sem dizer por quê. Por isso `marcados` agora avisa todo
    valor que não é marca nem «não»."""
    return str(valor if valor is not None else "").strip().lower() in MARCAS


def marcados(linhas):
    """[{conta, item, titulo, linha}], [avisos] — da aba «Excluir».

    `linhas` são as tuplas da planilha, a primeira é o cabeçalho. As colunas
    se acham pelo NOME, não pela posição: a planilha é refeita a cada análise.
    """
    linhas = list(linhas)
    if not linhas:
        return [], ["a aba está vazia"]
    cab = [_cab(c) for c in linhas[0]]
    faltam = [n for n in ("excluir?", "conta", "código") if n not in cab]
    if faltam:
        return [], ["faltam as colunas: " + ", ".join(faltam)]
    i_x, i_c, i_i = cab.index("excluir?"), cab.index("conta"), cab.index("código")
    i_t = cab.index("título") if "título" in cab else None
    saida, avisos, vistos = [], [], set()
    estranhos = {}
    for n, r in enumerate(linhas[1:], 2):
        r = list(r) + [None] * (len(cab) - len(r))
        if not marcado(r[i_x]):
            v = str(r[i_x] if r[i_x] is not None else "").strip()
            if v.lower() not in NAO_MARCAS:
                estranhos[v] = estranhos.get(v, 0) + 1
            continue
        conta = str(r[i_c] or "").strip().lower()
        item = str(r[i_i] or "").strip().upper()
        if conta not in _ml.CONTAS:
            avisos.append(f"linha {n}: conta «{r[i_c]}» não é ML1 a ML4 — fica")
            continue
        if not (item.startswith("MLB") and item[3:].isdigit()):
            avisos.append(f"linha {n}: código «{r[i_i]}» não é um anúncio MLB — fica")
            continue
        if (conta, item) in vistos:
            continue
        vistos.add((conta, item))
        saida.append({"conta": conta, "item": item, "linha": n,
                      "titulo": str(r[i_t] or "") if i_t is not None else ""})
    if estranhos:
        avisos.append("a coluna EXCLUIR? tem valores que o Studio NÃO entende como marca "
                      "e deixou ficar: " + ", ".join(f"«{v}» em {q}" for v, q in
                                                     sorted(estranhos.items())[:8])
                      + " — a marca é «s» ou «sim»")
    return saida, avisos


def ler_planilha(dados):
    """Os bytes do .xlsx -> marcados(). Pelo `planilha_xlsx.abrir`, que lê
    até a última linha de verdade (Forma 10)."""
    import planilha_xlsx
    wb = planilha_xlsx.abrir(dados)
    try:
        nomes = {_cab(n): n for n in wb.sheetnames}
        if _cab(ABA) not in nomes:
            return [], [f"a planilha não tem a aba «{ABA}»"]
        return marcados(wb[nomes[_cab(ABA)]].iter_rows(values_only=True))
    finally:
        wb.close()


def conferir_conta(conta, tok, uid, itens, req):
    """Lê na conta cada anúncio marcado. Não muda nada.

    {"excluir": [...], "ja": [...], "erros": [(item, motivo)]}. Anúncio de
    outro vendedor vai para erros: a planilha diz ML2 e o código é da ML1 —
    excluir pela conta errada é o ML recusar, ou pior.
    """
    fora = {"excluir": [], "ja": [], "erros": []}
    por_id = {i["item"]: i for i in itens}
    # O MESMO LEITOR DAS PROMOÇÕES (25/11): o ML recusa o lote para alguns
    # anúncios, e eles vêm um por um — `ml_api.ler_anuncios`.
    lidos, falhas = _ml.ler_anuncios(conta, tok, list(por_id), "id,status,seller_id", req)
    for i in por_id:
        if i not in lidos:
            f = falhas.get(i, "")
            fora["erros"].append((i, f"não consegui ler: {f}" if f and f != "o ML não achou este anúncio"
                                  else "o ML não achou este anúncio"))
            continue
        b = lidos[i]
        if uid and str(b.get("seller_id")) != str(uid):
            fora["erros"].append((i, f"não é da {conta.upper()}"))
        elif b.get("status") == "closed":
            fora["ja"].append(por_id[i])
        elif b.get("status") in VIVOS:
            fora["excluir"].append(por_id[i])
        else:
            fora["erros"].append((i, f"situação «{b.get('status')}»"))
    return fora


def excluir_um(conta, tok, item, req, ja_finalizado=False):
    """Finaliza e depois apaga. (ok, mensagem). Só apaga o que finalizou.
    `ja_finalizado`: na repetição, o ML já disse que está «closed» — só falta
    apagar (finalizar de novo dá 400 not_modifiable)."""
    if not ja_finalizado:
        _r, erro = req("PUT", conta, tok, f"/items/{item}", None, {"status": "closed"})
        if erro:
            return (False, f"não finalizou: {erro}")
    _r, erro = req("PUT", conta, tok, f"/items/{item}", None, {"deleted": "true"})
    if erro:
        return (True, f"finalizado, mas não apagou da lista: {erro}")
    return (True, "excluído")


# A REPETIÇÃO (15/12, Processo #): a rodada das 21:03 deixou 120 — 107 por
# limite de requisições (429), 2 por conflito (409) e 11 que o ML não deixa
# mexer (400 item.status.not_modifiable). Os dois primeiros passam sozinhos
# com espera; o terceiro só se exclui à mão, no ML.
SUCESSOS = ("excluído", "já não existe no ML")
TRANSITORIOS = ("limite de requisições", "respondeu 429", "respondeu 409")
PAUSA_ITEM = 0.3        # entre um anúncio e outro, para não bater no limite
ESPERA_REPETIR = 30     # antes de repetir, no fim da rodada, os 429/409


def saiu(ok, msg):
    """O anúncio saiu da conta? Pura."""
    return bool(ok) and msg in SUCESSOS


def transitorio(msg):
    """Falha que passa com espera (429, 409). Pura."""
    return any(t in str(msg) for t in TRANSITORIOS)


def so_a_mao(msg):
    """O ML não deixa a API mexer: só se exclui à mão. Pura."""
    return "not_modifiable" in str(msg)


def situacao_atual(conta, tok, itens, req):
    """Antes de repetir, lê de novo no ML. (a_fazer, prontos): o que já
    saiu conta como sucesso; o que já está «closed» só precisa ser apagado.
    O que não deu para ler vai para a_fazer — tentar é melhor que pular."""
    lidos, falhas = _ml.ler_anuncios(conta, tok, [i["item"] for i in itens],
                                     "id,status,sub_status", req)
    fazer, prontos = [], []
    for it in itens:
        b = lidos.get(it["item"])
        if b is None:
            f = falhas.get(it["item"], "")
            if f == "o ML não achou este anúncio" or "respondeu 404" in f:
                prontos.append((it, "já não existe no ML"))
            else:
                fazer.append(it)
        elif "deleted" in (b.get("sub_status") or []):
            prontos.append((it, "excluído"))
        elif b.get("status") == "closed":
            fazer.append({**it, "finalizado": True})
        else:
            fazer.append(it)
    return fazer, prontos


def req_de_fundo(conta, base=None):
    """O `requisitar` da tarefa em segundo plano: espera longa no 429, e a
    tela fica sabendo («aguardando o ML (8 s)»). Sem session_state."""
    def _aviso(seg):
        with _TRAVA:
            if conta in _ANDAMENTO:
                _ANDAMENTO[conta]["esperando"] = seg

    def _req(metodo, c, tok, caminho, params=None, corpo=None):
        return (base or _ml.requisitar)(metodo, c, tok, caminho, params, corpo,
                                        espera_longa=True, ao_esperar=_aviso)
    return _req


def a_repetir(resumo):
    """{conta: [itens]} do que ficou e AINDA dá para a API excluir. Pura."""
    return {c: [{"item": i, "titulo": t} for i, m, t in v["ficaram"] if not so_a_mao(m)]
            for c, v in resumo.items()}


def a_mao(resumo):
    """[(conta, item, título)] que só se excluem no ML, à mão. Pura."""
    return [(c, i, t) for c, v in sorted(resumo.items()) for i, m, t in v["ficaram"] if so_a_mao(m)]


# A SHOPEE (17/12): delete_item (POST, um anúncio por vez). O acesso foi
# conferido no mesmo dia: com um item inexistente a Shopee responde
# product.error_cannot_delete_item, não erro de permissão.
NO_AR_SHOPEE = ("NORMAL", "UNLIST")
APAGADO_SHOPEE = ("SELLER_DELETE", "SHOPEE_DELETE")


def conferir_shopee(loja, cred, itens, chamar=None):
    """Mesmo formato de `conferir_conta`. NORMAL e UNLIST saem; apagado já
    saiu; banido ou em revisão a API não mexe. Só lê."""
    import pausar_anuncios as _pa
    if chamar is None:
        import shopee_api as _sp
        chamar = _sp.chamar
    fora = {"excluir": [], "ja": [], "erros": []}
    por_id = {str(i["item"]): i for i in itens}
    lidos, erros = _pa.ler_shopee(cred, list(por_id), chamar)
    for i, it in por_id.items():
        if i in erros:
            fora["erros"].append((i, erros[i]))
            continue
        b = lidos.get(i)
        stt = (b or {}).get("item_status")
        if b is None:
            fora["erros"].append((i, f"a {loja.upper()} não tem este anúncio"))
        elif stt in APAGADO_SHOPEE:
            fora["ja"].append(it)
        elif stt in NO_AR_SHOPEE:
            fora["excluir"].append(it)
        else:
            fora["erros"].append((i, f"situação «{stt}» — não mexo"))
    return fora


def excluir_shopee_um(cred, item, escrever=None):
    """(ok, mensagem). Na Shopee é um passo só."""
    if escrever is None:
        import shopee_api as _sp
        escrever = _sp.escrever
    _r, erro = escrever(cred, "/api/v2/product/delete_item", {"item_id": int(item)})
    if erro:
        return (False, f"não excluiu: {erro}")
    return (True, "excluído")


def linha_de_log(conta, feitos, total, falhas):
    """A linha do Railway por pedaço. Pura."""
    return f"Excluir {conta.upper()}: {feitos}/{total}, {falhas} falha(s)"


def _anotar_planilha(linhas):
    """Grava um pedaço do registro na planilha do Studio. Sem session_state."""
    import gspread
    import sheets as _sh
    pl = _sh.planilha()
    try:
        aba = pl.worksheet(REGISTRO)
    except gspread.exceptions.WorksheetNotFound:
        aba = pl.add_worksheet(title=REGISTRO, rows=10, cols=len(COLUNAS_REGISTRO))
        aba.append_row(list(COLUNAS_REGISTRO), value_input_option="RAW")
    aba.append_rows(linhas, value_input_option="RAW")


# A hora de cada linha do registro — o Histórico (`anuncios_historico`) lê
# com ESTE formato; mudar aqui muda lá junto (um nome, uma resposta).
FORMATO_REGISTRO = "%d/%m/%Y %H:%M:%S"


def ler_registro():
    """As linhas da aba de registro (no clique, nunca ao desenhar)."""
    import sheets as _sh
    try:
        return _sh.planilha().worksheet(REGISTRO).get_all_records(), ""
    except Exception as e:
        return [], f"não li o registro: {type(e).__name__}"


def resumo_do_registro(regs):
    """{conta: {"excluidos", "ficaram": [(item, msg, título)]}} pela ÚLTIMA
    tentativa de cada anúncio. Pura."""
    ult = {}
    for r in regs:
        ult[(str(r.get("conta")), str(r.get("item")))] = r
    fora = {}
    for (c, i), r in ult.items():
        f = fora.setdefault(c, {"excluidos": 0, "ficaram": []})
        if saiu(str(r.get("ok")).upper() in ("TRUE", "SIM", "1"), r.get("mensagem")):
            f["excluidos"] += 1
        else:
            f["ficaram"].append((i, str(r.get("mensagem") or ""), str(r.get("titulo") or "")))
    return fora


def log_railway(msg):
    """Uma linha no log do Railway, JÁ. O `print` puro ficava no buffer da
    saída padrão: o deploy das 20:44 de 15/12 cortou a exclusão com 215 de
    1.573 e nenhuma linha dela tinha chegado ao log. stderr + flush, como o
    resto do Studio (`fechar_expediente._log`, `inter_auto`)."""
    import sys
    print(msg, file=sys.stderr, flush=True)


def linha_de_inicio(por_conta, quem):
    """A linha do começo: a Subida lê antes de reiniciar o Studio. Pura."""
    n = sum(len(v) for v in por_conta.values())
    contas = ", ".join(f"{c.upper()} {len(v)}" for c, v in sorted(por_conta.items()) if v)
    return f"Excluir: começou, {n} anúncio(s) ({contas}), por {quem or '?'}"


def linha_de_fim(conta, feitos, total, falhas):
    return f"Excluir {conta.upper()}: TERMINOU, {feitos}/{total}, {falhas} falha(s)"


def _trabalhar(conta, tok, itens, req, anotar=None, log=None, reler=False, escrever=None):
    """A thread de UMA conta. Tudo chega por argumento (Forma 6). A cada
    ANOTAR_A_CADA, o pedaço vai para o registro e para o log: um reinício
    no meio deixa rastro de até onde foi. No fim, o que caiu por 429/409 é
    relido e repetido UMA vez. `reler`: lê a situação antes da 1ª volta
    (o botão «Tentar de novo»: parte já pode ter saído)."""
    import time as _tm
    anotar = anotar or _anotar_planilha
    log = log or log_railway
    import placar_core as _pc
    buf, res = [], []

    def _falhas():
        return sum(1 for r in res if not saiu(r[2], r[3]))

    def _descarregar():
        try:
            if buf:
                anotar(list(buf))
        except Exception as e:
            log(f"Excluir {conta.upper()}: não gravei o registro ({type(e).__name__})")
        buf.clear()
        log(linha_de_log(conta, len(res), len(itens), _falhas()))

    def _guardar(k, it, ok, msg):
        r = (it["item"], it.get("titulo", ""), ok, msg)
        with _TRAVA:
            a = _ANDAMENTO[conta]
            if k is None:
                a["feitos"] += 1
                a["resultados"].append(r)
            else:
                a["resultados"][k] = r
        if k is None:
            res.append(r)
        else:
            res[k] = r
        buf.append([_pc.agora_br().strftime(FORMATO_REGISTRO), conta, it["item"],
                    it.get("titulo", "")[:100], "TRUE" if ok else "FALSE", msg[:200]])
        if len(buf) >= ANOTAR_A_CADA:
            _descarregar()

    def _um(it):
        try:
            if conta.startswith("shp"):
                return excluir_shopee_um(tok, it["item"], escrever)
            return excluir_um(conta, tok, it["item"], req, it.get("finalizado", False))
        except Exception as e:          # a thread não pode morrer calada
            return False, f"caiu: {type(e).__name__}"

    def _reler(lista):
        if conta.startswith("shp"):     # a Shopee não tem «finalizado»: repete direto
            return list(lista), []
        try:
            return situacao_atual(conta, tok, lista, req)
        except Exception as e:
            log(f"Excluir {conta.upper()}: não reli a situação ({type(e).__name__})")
            return list(lista), []

    fila, prontos = _reler(itens) if reler else (list(itens), [])
    for it, msg in prontos:
        _guardar(None, it, True, msg)
    for n, it in enumerate(fila):
        if n and PAUSA_ITEM:
            _tm.sleep(PAUSA_ITEM)
        _guardar(None, it, *_um(it))
    voltar = [k for k, r in enumerate(res) if not saiu(r[2], r[3]) and transitorio(r[3])]
    if voltar:
        log(f"Excluir {conta.upper()}: repetindo {len(voltar)} (limite/conflito do ML)")
        with _TRAVA:
            _ANDAMENTO[conta]["repetindo"] = len(voltar)
        if ESPERA_REPETIR:
            _tm.sleep(ESPERA_REPETIR)
        por_item = {res[k][0]: k for k in voltar}
        orig = {it["item"]: it for it in itens}
        fila, prontos = _reler([orig[res[k][0]] for k in voltar])
        for it, msg in prontos:
            _guardar(por_item[it["item"]], it, True, msg)
        for n, it in enumerate(fila):
            if n and PAUSA_ITEM:
                _tm.sleep(PAUSA_ITEM)
            _guardar(por_item[it["item"]], it, *_um(it))
    _descarregar()
    log(linha_de_fim(conta, len(res), len(itens), _falhas()))
    with _TRAVA:
        _ANDAMENTO[conta]["rodando"] = False
        _ANDAMENTO[conta]["repetindo"] = 0


def sem_token(conta, itens, erro):
    """A conta cujo token falhou vira ERRO na tela, item por item — antes ela
    era pulada sem uma palavra (15/12: ML2 e ML3 com zero de 873)."""
    with _TRAVA:
        _ANDAMENTO[conta] = {"total": len(itens), "feitos": len(itens), "rodando": False,
                             "resultados": [(i["item"], i.get("titulo", ""), False,
                                             f"não excluí: sem token ({erro})") for i in itens]}


def disparar(por_conta, tokens, req=None, anotar=None, quem="", log=None, reler=False,
             escrever=None):
    """Uma thread por conta. `tokens` já buscados na thread da tela. Conta
    com itens e sem token vira erro (`sem_token`), nunca silêncio. Sem `req`,
    cada conta usa `req_de_fundo` (espera longa no 429)."""
    log = log or log_railway
    if any(por_conta.values()):
        log(linha_de_inicio(por_conta, quem))
    threads = []
    for conta, itens in por_conta.items():
        if not itens:
            continue
        if conta not in tokens:
            sem_token(conta, itens, "token não buscado")
            continue
        with _TRAVA:
            if (_ANDAMENTO.get(conta) or {}).get("rodando"):
                continue            # dois cliques não disparam duas vezes
            _ANDAMENTO[conta] = {"total": len(itens), "feitos": 0,
                                 "resultados": [], "rodando": True}
        t = threading.Thread(target=_trabalhar,
                             args=(conta, tokens[conta], itens, req or req_de_fundo(conta),
                                   anotar, log, reler, escrever), daemon=True)
        t.start()
        threads.append(t)
    return threads


def andamento():
    with _TRAVA:
        return {c: {**a, "resultados": list(a["resultados"])} for c, a in _ANDAMENTO.items()}


# ── A tela ────────────────────────────────────────────────────────────────────
def _uid(conta):
    return str((_ml._ler_da_planilha(conta) or {}).get("user_id", "")).strip()


def _ao_subir():
    arq = st.session_state.get("eam_arq")
    for k in ("eam_itens", "eam_avisos", "eam_conf", "eam_armado"):
        st.session_state.pop(k, None)
    if arq is None:
        return
    try:
        itens, avisos = ler_planilha(arq.getvalue())
    except Exception as e:
        itens, avisos = [], [f"não consegui abrir a planilha: {type(e).__name__}"]
    st.session_state["eam_itens"], st.session_state["eam_avisos"] = itens, avisos


# A CONFERÊNCIA EM SEGUNDO PLANO (15/12): 1.618 marcados são ~81 lotes do
# /items, e dentro do on_click a tela ficava cinza, sem um sinal — o dono achou
# que travou e clicou de novo. Agora ela roda numa thread, conta por conta, em
# pedaços de CONFERIR_A_CADA; a tela mostra «Conferindo ML2: 240 de 446…» e
# o botão fica desligado enquanto roda. Clique repetido não dispara outra.
CONFERIR_A_CADA = 100
_CONFERINDO = {"rodando": False, "vez": 0, "por_conta": {}, "resultado": None}


def conferindo():
    with _TRAVA:
        return {**_CONFERINDO, "por_conta": dict(_CONFERINDO["por_conta"])}


def _conferir_tudo(trabalho, req, vez):
    """A thread da conferência. `trabalho`: {conta: (tok, uid, itens)}.
    Recebe tudo por argumento, nada do estado da sessão (Forma 6)."""
    conf = {}
    for c, (tok, uid, itens) in trabalho.items():
        junto = {"excluir": [], "ja": [], "erros": []}
        for k in range(0, len(itens), CONFERIR_A_CADA):
            try:
                parte = conferir_conta(c, tok, uid, itens[k:k + CONFERIR_A_CADA], req)
            except Exception as e:
                parte = {"excluir": [], "ja": [], "erros": [
                    (i["item"], f"a conferência caiu: {type(e).__name__}")
                    for i in itens[k:k + CONFERIR_A_CADA]]}
            for chave in junto:
                junto[chave] += parte[chave]
            with _TRAVA:
                _CONFERINDO["por_conta"][c] = (min(k + CONFERIR_A_CADA, len(itens)), len(itens))
        conf[c] = junto
    with _TRAVA:
        if _CONFERINDO["vez"] == vez:
            _CONFERINDO.update(rodando=False, resultado=conf)


def conferir_em_fundo(trabalho, erros_de_token, req=None):
    """Dispara a conferência. Devolve a vez, ou 0 se já havia uma rodando."""
    req = req or _ml.requisitar
    with _TRAVA:
        if _CONFERINDO["rodando"]:
            return 0
        _CONFERINDO["vez"] += 1
        vez = _CONFERINDO["vez"]
        _CONFERINDO.update(rodando=True, resultado=None,
                           por_conta={c: (0, len(t[2])) for c, t in trabalho.items()})
    base = dict(erros_de_token)

    def _alvo():
        try:
            _conferir_tudo(trabalho, req, vez)
        finally:
            with _TRAVA:
                if _CONFERINDO["vez"] == vez:
                    _CONFERINDO["rodando"] = False
                    _CONFERINDO["resultado"] = {**base, **(_CONFERINDO["resultado"] or {})}

    threading.Thread(target=_alvo, daemon=True).start()
    return vez


def _ao_conferir():
    itens = st.session_state.get("eam_itens") or []
    trabalho, erros = {}, {}
    for c in _ml.CONTAS:
        dela = [i for i in itens if i["conta"] == c]
        if not dela:
            continue
        tok, erro = _ml.token(c)
        if erro:
            erros[c] = {"excluir": [], "ja": [], "erros": [(i["item"], erro) for i in dela]}
            continue
        trabalho[c] = (tok, _uid(c), dela)
    vez = conferir_em_fundo(trabalho, erros)
    if vez:
        st.session_state["eam_conf_vez"] = vez
        st.session_state.pop("eam_conf", None)
    st.session_state.pop("eam_armado", None)


def adotar_conferencia(estado, vez_da_sessao, ja_tem):
    """O resultado da thread é desta sessão e ainda não foi adotado? Pura."""
    return (not estado["rodando"] and estado["resultado"] is not None
            and vez_da_sessao == estado["vez"] and not ja_tem)


def _armar(qual):
    st.session_state["eam_armado"] = qual


def _desarmar():
    st.session_state.pop("eam_armado", None)


def _ao_excluir(qual, quem=""):
    conf = st.session_state.get("eam_conf") or {}
    por_conta = {c: v["excluir"] for c, v in conf.items()}
    if qual == "teste":
        sobra, corte = TESTE, {}
        for c, its in por_conta.items():
            corte[c], sobra = its[:sobra], sobra - len(its[:sobra])
        por_conta = corte
    tokens = {}
    for c, its in por_conta.items():
        if its:
            tok, erro = _ml.token(c)
            if erro:
                sem_token(c, its, erro)
            else:
                tokens[c] = tok
    disparar({c: its for c, its in por_conta.items() if c in tokens}, tokens, quem=quem)
    st.session_state.pop("eam_armado", None)
    st.session_state.pop("eam_conf", None)   # o que mudou se confere de novo


def acesso(conta):
    """(token do ML | credencial da Shopee, erro). Um dono: `pausar_anuncios`."""
    import pausar_anuncios as _pa
    return _pa.acesso(conta)


def _ao_repetir(quem=""):
    """«Tentar de novo os que ficaram»: lê o registro AGORA (no clique) e
    repete o que a API ainda pode excluir, relendo a situação antes."""
    regs, erro = ler_registro()
    if erro:
        st.session_state["eam_avisos"] = [erro]
        return
    por_conta = {c: its for c, its in a_repetir(resumo_do_registro(regs)).items() if its}
    tokens = {}
    for c, its in por_conta.items():
        tok, erro = acesso(c)
        if erro:
            sem_token(c, its, erro)
        else:
            tokens[c] = tok
    disparar({c: its for c, its in por_conta.items() if c in tokens}, tokens,
             quem=quem, reler=True)
    st.session_state.pop("eam_reg_res", None)   # o registro muda: lê de novo depois


def _ao_ler_registro():
    regs, erro = ler_registro()
    if erro:
        st.session_state["eam_avisos"] = [erro]
    st.session_state["eam_reg_res"] = resumo_do_registro(regs)


def _andamento_da_exclusao():
    a = andamento()
    if not a:
        return
    for c in sorted(a):
        v = a[c]
        bons = sum(1 for r in v["resultados"] if saiu(r[2], r[3]))
        extra = (f" · repetindo {v['repetindo']}" if v.get("repetindo") else "") + \
                (f" · aguardando o ML ({v['esperando']:.0f} s)" if v.get("esperando") else "")
        st.progress(v["feitos"] / max(v["total"], 1),
                    text=f"{c.upper()}: {v['feitos']} de {v['total']} · {bons} excluídos"
                         + extra + (" · rodando" if v["rodando"] else " · terminou"))
    ruins = [(c, r) for c in sorted(a) for r in a[c]["resultados"]
             if not saiu(r[2], r[3])]
    if ruins:
        with st.expander(f"⚠️ {len(ruins)} com problema", expanded=len(ruins) <= 10):
            for c, (item, tit, _ok, msg) in ruins[:300]:
                st.markdown(f"**{c.upper()}** · {item} · {tit[:60]} — {msg}")
    feitos = [r for c in sorted(a) for r in a[c]["resultados"] if r[3] == "excluído"]
    if feitos and len(feitos) <= TESTE:
        for item, tit, _ok, _m in feitos:
            st.caption(f"✅ {item} · {tit[:70]}")


def pagina(usuario_logado=None):
    import auth
    if not auth.eh_dono(usuario_logado):
        st.error("Acesso restrito ao dono do Studio: esta tela exclui anúncios no Mercado Livre.")
        return
    st.markdown("### 🗑️ Excluir anúncios — Mercado Livre")
    st.caption("Sobe a Análise de Anúncios. Sai só o que tem «s» ou «sim» na coluna EXCLUIR? da aba "
               "Excluir (maiúsculo ou minúsculo); o resto fica.")
    reg = st.session_state.get("eam_reg_res") or {}
    n_rep = sum(len(v) for v in a_repetir(reg).values())
    b1, b2 = st.columns(2)
    b1.button("📜 O que ficou da última exclusão (lê o registro)", key="eam_reg",
              on_click=_ao_ler_registro)
    if n_rep:
        b2.button(f"🔁 Tentar de novo os que ficaram ({n_rep})", key="eam_repetir",
                  on_click=_ao_repetir, args=(str(usuario_logado or ""),),
                  disabled=any(v["rodando"] for v in andamento().values()))
    # O FRAGMENTO PELA POSIÇÃO (17/12): o Streamlit identifica o `_painel`
    # pelo LUGAR dele na página (`runtime/fragment.py`, o delta path). Conteúdo
    # que aparece e some ACIMA dele mudava esse lugar, e o navegador ficava
    # pedindo, de 2 em 2 s, um fragmento que não existia mais — o mesmo aviso
    # da tela branca de 15/12. Todo conteúdo variável daqui para cima fica
    # num `st.container()`, que conta sempre como UM elemento.
    with st.container():
        for c, v in sorted(reg.items()):
            st.markdown(f"**{c.upper()}**: {v['excluidos']} excluídos · ficaram {len(v['ficaram'])}")
            if v["ficaram"]:
                with st.expander(f"Por que ficaram ({c.upper()})"):
                    for item, msg, _tit in v["ficaram"][:300]:
                        st.markdown(f"{item} — {msg}")
        mao = a_mao(reg)
        if mao:
            with st.expander(f"⚠️ Excluir à mão no ML ({len(mao)})"):
                st.caption("O Mercado Livre não deixa a API mexer nestes (not_modifiable).")
                for c, item, tit in mao:
                    st.markdown(f"**{c.upper()}** · {item} · {tit[:80]}")
    st.file_uploader("Planilha (.xlsx)", type=["xlsx"], key="eam_arq", on_change=_ao_subir)
    with st.container():
        for a in st.session_state.get("eam_avisos") or []:
            st.warning(a)
    st.session_state["eam_quem"] = str(usuario_logado or "")
    _painel()


# A TELA BRANCA DE 15/12 (20:36): havia DOIS fragmentos com run_every, um
# deles dentro de um caminho que mudava ao terminar, e o que acompanhava a
# conferência chamava st.rerun() ao fim. O navegador ficou pedindo, a cada
# 1-2 s, um fragmento que o rerun completo tinha removido — e a tela não
# voltou. Agora é UM fragmento, chamado SEMPRE no mesmo lugar da página, sem
# condição antes dele, e nenhum st.rerun: o resultado da conferência é
# adotado aqui dentro, na passada seguinte do próprio fragmento.
@st.fragment(run_every="2s")
def _painel():
    _andamento_da_exclusao()
    itens = st.session_state.get("eam_itens")
    if not itens:
        if itens is not None:
            st.info("Nenhum anúncio marcado com «s» ou «sim».")
        return
    cont = {c: sum(1 for i in itens if i["conta"] == c) for c in _ml.CONTAS}
    st.markdown(f"**{len(itens)} marcados** · " +
                " · ".join(f"{c.upper()} {n}" for c, n in cont.items() if n))
    c_ = conferindo()
    if adotar_conferencia(c_, st.session_state.get("eam_conf_vez"),
                          bool(st.session_state.get("eam_conf"))):
        st.session_state["eam_conf"] = c_["resultado"]
    st.button("🔎 Conferir no Mercado Livre (não muda nada)", key="eam_conferir",
              on_click=_ao_conferir, disabled=c_["rodando"])
    if c_["rodando"]:
        for conta, (feitos, total) in sorted(c_["por_conta"].items()):
            st.progress(feitos / max(total, 1),
                        text=f"Conferindo {conta.upper()}: {feitos} de {total}…")
        return
    conf = st.session_state.get("eam_conf")
    if not conf:
        return
    n_exc = sum(len(v["excluir"]) for v in conf.values())
    n_ja = sum(len(v["ja"]) for v in conf.values())
    erros = [(c, e) for c, v in conf.items() for e in v["erros"]]
    st.markdown(f"**Vão sair: {n_exc}** · já finalizados: {n_ja} · com problema: {len(erros)}")
    if erros:
        with st.expander(f"⚠️ {len(erros)} que o Studio NÃO vai mexer"):
            for c, (item, motivo) in erros[:300]:
                st.markdown(f"**{c.upper()}** · {item} — {motivo}")
    if not n_exc:
        return
    armado = st.session_state.get("eam_armado")
    if armado:
        n = min(TESTE, n_exc) if armado == "teste" else n_exc
        st.warning(f"Confirma? Isto finaliza e apaga **{n}** anúncio(s) no Mercado Livre "
                   "agora. Não tem volta.")
        c1, c2 = st.columns(2)
        c1.button("✅ Confirmar", key="eam_sim", type="primary",
                  on_click=_ao_excluir, args=(armado, st.session_state.get("eam_quem", "")))
        c2.button("Cancelar", key="eam_nao", on_click=_desarmar)
        return
    c1, c2 = st.columns(2)
    c1.button(f"🧪 Excluir {min(TESTE, n_exc)} primeiro (teste)", key="eam_teste",
              on_click=_armar, args=("teste",))
    c2.button(f"🗑️ Excluir os {n_exc}", key="eam_todos", type="primary",
              on_click=_armar, args=("todos",))


# ── Auto-teste ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import io
    import time
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # A ENTRADA VEM DA FORMA REAL (Forma 7): o cabeçalho copiado da aba
    # «Excluir» que o dono mandou em 19/11, as duas grafias do Renan, e o
    # pior título real (vírgula, acento, símbolo).
    CAB = ('EXCLUIR?', 'Conta', 'Código', 'Título', 'Preço', 'Situação', 'Motivo',
           'Visitas (ML)', 'Vendas (ML)', 'Unid. (ML)', 'Conversão', '1ª venda (base)',
           'Última venda (base)', 'Unid. no ano (base)', 'Unid. últimos 3 meses',
           'Faturamento no ano (base)', 'Outros números ruins',
           'Anúncio parecido vendendo melhor')
    LIN = [
        ("S", "ML3", "MLB111", "03 Fitas Banana Dupla Face 2,4cm X 5m Adesivo"),
        ("s", "ML1", "MLB222", "Álbum Pequeno Para Scrapbook (Cor Azul) + Fotos?"),
        (" s ", "ML2", "MLB333", "Cinzeiro"),
        (None, "ML4", "MLB444", "fica: em branco"),
        ("n", "ML4", "MLB555", "fica: n"),
        ("SIM", "ML4", "MLB556", "sai: a marca da planilha de 02/12"),
        ("talvez", "ML4", "MLB557", "fica, e vira aviso"),
        ("s", "ML9", "MLB666", "conta errada"),
        ("s", "ML4", "123", "código errado"),
        ("S", "ML3", "MLB111", "repetido"),
        ("s", "ML4", "mlb777", "minúsculo no código"),
    ]
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.title = "Resumo"
    ws = wb.create_sheet("Excluir")
    ws.append(CAB)
    for x, c, i, t in LIN:
        ws.append([x, c, i, t, 64.99, "RUIM", "nenhuma venda em 2026"] + [0] * 11)
    buf = io.BytesIO()
    wb.save(buf)

    # PELA CADEIA: bytes -> planilha_xlsx.abrir -> marcados
    itens, avisos = ler_planilha(buf.getvalue())
    ids = [(i["conta"], i["item"]) for i in itens]
    ok("sai o «s» e o «SIM», maiúsculo, minúsculo ou com espaço",
       ids == [("ml3", "MLB111"), ("ml1", "MLB222"), ("ml2", "MLB333"),
               ("ml4", "MLB556"), ("ml4", "MLB777")])
    ok("branco, «n» e valor estranho ficam",
       not any(i in ("MLB444", "MLB555", "MLB557") for _c, i in ids))
    ok("conta e código inválidos viram aviso, não exclusão",
       len(avisos) == 3 and "ML9" in avisos[0] and "123" in avisos[1])
    ok("valor que não é marca nem «não» vira aviso com a contagem (02/12: SIM lido como nada)",
       "«talvez» em 1" in avisos[2] and "«n»" not in avisos[2])
    ok("o título com símbolo chega inteiro",
       itens[1]["titulo"] == "Álbum Pequeno Para Scrapbook (Cor Azul) + Fotos?")
    ok("a linha da planilha vai junto", itens[0]["linha"] == 2)
    wb2 = openpyxl.Workbook()
    b2 = io.BytesIO()
    wb2.save(b2)
    ok("sem a aba Excluir, diz", ler_planilha(b2.getvalue())[1][0].startswith("a planilha não tem"))
    ok("colunas pelo nome: falta Código, diz",
       "código" in marcados([("EXCLUIR?", "Conta", "Titulo")])[1][0])

    # Conferir: o ML dublado no formato code/body do /items?ids=
    chamadas = []

    def rede(metodo, conta, tok, caminho, params=None, corpo=None):
        chamadas.append((metodo, conta, caminho, params, corpo))
        if metodo == "GET" and caminho != "/items":
            return {"message": "not found"}, ""     # o um por um: o ML não acha
        if metodo == "GET":
            base = {"MLB1": "active", "MLB2": "closed", "MLB3": "paused", "MLB5": "active"}
            out = []
            for i in params["ids"].split(","):
                if i in base:
                    out.append({"code": 200, "body": {"id": i, "status": base[i],
                                "seller_id": 99 if i == "MLB5" else 7}})
                else:
                    out.append({"code": 404, "body": {"message": "not found"}})
            return out, ""
        if corpo == {"status": "closed"} and caminho.endswith("MLB9"):
            return None, "Mercado Livre respondeu 400: x"
        return {}, ""

    its = [{"conta": "ml1", "item": f"MLB{n}", "titulo": f"t{n}", "linha": n} for n in (1, 2, 3, 4, 5)]
    cf = conferir_conta("ml1", "T", "7", its, rede)
    ok("ativo e pausado saem", [i["item"] for i in cf["excluir"]] == ["MLB1", "MLB3"])
    ok("já finalizado não se mexe", [i["item"] for i in cf["ja"]] == ["MLB2"])
    ok("o que o ML não acha e o de outro vendedor ficam de fora",
       dict(cf["erros"]) == {"MLB4": "o ML não achou este anúncio", "MLB5": "não é da ML1"})
    ok("conferir só lê", all(c[0] == "GET" for c in chamadas))
    chamadas.clear()
    conferir_conta("ml1", "T", "7", [{"conta": "ml1", "item": f"MLB{n}", "titulo": "", "linha": n}
                                     for n in range(45)], rede)
    _lotes = [c for c in chamadas if c[2] == "/items"]
    ok("lê 20 por vez; o que o lote não trouxe vem um por um",
       len(_lotes) == 3 and all(len(c[3]["ids"].split(",")) <= LOTE for c in _lotes)
       and sorted(c[2] for c in chamadas if c[2] != "/items")
       == sorted(f"/items/MLB{n}" for n in range(45) if n not in (1, 2, 3, 5)))

    # Excluir: finaliza ANTES de apagar, e não apaga o que não finalizou
    chamadas.clear()
    ok("excluído", excluir_um("ml1", "T", "MLB1", rede) == (True, "excluído"))
    ok("finaliza e depois apaga", [c[4] for c in chamadas] == [{"status": "closed"},
                                                                 {"deleted": "true"}])
    chamadas.clear()
    r = excluir_um("ml1", "T", "MLB9", rede)
    ok("não finalizou: não tenta apagar", not r[0] and len(chamadas) == 1)

    # A thread de verdade, e o que ela GRAVOU (Forma 6): sem session_state
    chamadas.clear()
    _ANDAMENTO.clear()
    _anot = []
    th = disparar({"ml1": cf["excluir"], "ml2": []}, {"ml1": "T"}, req=rede,
                  anotar=_anot.extend)
    for t in th:
        t.join(5)
    a = andamento()
    ok("a thread terminou e contou tudo", a["ml1"]["feitos"] == 2 and not a["ml1"]["rodando"])
    ok("o resultado gravado tem item, título e mensagem",
       a["ml1"]["resultados"][0] == ("MLB1", "t1", True, "excluído"))
    ok("conta sem item não dispara", "ml2" not in a)
    ok("o pedaço vai para o registro: item, ok e mensagem",
       [(l[2], l[4], l[5]) for l in _anot] == [("MLB1", "TRUE", "excluído"),
                                                ("MLB3", "TRUE", "excluído")])
    # A hora que a thread GRAVOU, lida pelo Histórico (19/12: 0 de 1.635 tinham data,
    # porque ele lia sem os segundos que esta linha escreve — FORMATO_REGISTRO).
    import anuncios_historico as _hist
    _evs = _hist.eventos([], [dict(zip(("quando", "conta", "item", "titulo", "ok", "mensagem"), l))
                              for l in _anot])
    ok("o Histórico lê a hora que o registro grava (FORMATO_REGISTRO)",
       len(_evs) == 2 and all(e["data"] for e in _evs))
    # O ACESSO QUE CAI NO MEIO (15/12): conta sem token NÃO some calada.
    _ANDAMENTO.clear()
    disparar({"ml2": [{"item": "MLB7", "titulo": "x"}]}, {}, req=rede, anotar=_anot.extend)
    ok("conta com itens e sem token vira erro por anúncio, não silêncio",
       andamento()["ml2"]["resultados"][0][2] is False
       and "sem token" in andamento()["ml2"]["resultados"][0][3])
    _ANDAMENTO.clear()
    _orig_tk = _ml.token
    st.session_state["eam_conf"] = {"ml3": {"excluir": [{"item": "MLB8", "titulo": "y"}],
                                            "ja": [], "erros": []}}
    _ml.token = lambda c: ("", "Mercado Livre recusou o token da ML3 (401)")
    try:
        _ao_excluir("todos")
    finally:
        _ml.token = _orig_tk
    ok("pela tela: token recusado chega ao andamento com o motivo do ML",
       "401" in andamento()["ml3"]["resultados"][0][3])
    _ANDAMENTO.clear()
    # O PROCESSO QUE REINICIA NO MEIO: o registro guarda até onde foi.
    _log, _anot2 = [], []
    _ANDAMENTO["ml4"] = {"total": 45, "feitos": 0, "resultados": [], "rodando": True}
    _trabalhar("ml4", "T", [{"item": f"MLB1{n}", "titulo": ""} for n in range(45)],
               lambda *a, **k: ({}, ""), anotar=lambda l: _anot2.append(len(l)), log=_log.append)
    ok("fim: linha TERMINOU no log", _log[-1] == "Excluir ML4: TERMINOU, 45/45, 0 falha(s)")
    _log = _log[:-1]
    ok("registro em pedaços de 20 e uma linha de log por pedaço",
       _anot2 == [20, 20, 5] and _log[-1] == "Excluir ML4: 45/45, 0 falha(s)")
    _li = []
    _ANDAMENTO.clear()
    for _t in disparar({"ml1": [{"item": "MLB1", "titulo": ""}], "ml2": []}, {"ml1": "T"},
                       req=lambda *a, **k: ({}, ""), anotar=lambda l: None, quem="léo",
                       log=_li.append):
        _t.join(5)
    ok("início: uma linha com o total, as contas e quem disparou, ANTES das outras",
       _li[0] == "Excluir: começou, 1 anúncio(s) (ML1 1), por léo"
       and _li[-1].startswith("Excluir ML1: TERMINOU"))
    import io as _io, contextlib as _cl
    _err = _io.StringIO()
    with _cl.redirect_stderr(_err):
        log_railway("x")
    ok("o log vai para stderr (o print puro ficava no buffer e o deploy o perdia)",
       _err.getvalue() == "x\n")
    _ANDAMENTO.clear()
    _rs = resumo_do_registro([{"conta": "ml1", "item": "A", "ok": "FALSE", "mensagem": "400"},
                              {"conta": "ml1", "item": "A", "ok": "TRUE", "mensagem": "excluído"},
                              {"conta": "ml1", "item": "B", "ok": "FALSE",
                               "mensagem": "não finalizou: 403 promoção"}])
    ok("resumo: vale a última tentativa, e o que ficou vem com o motivo",
       _rs["ml1"]["excluidos"] == 1 and _rs["ml1"]["ficaram"] == [("B", "não finalizou: 403 promoção", "")])

    # A REPETIÇÃO (15/12, Processo #): as mensagens REAIS da rodada das 21:03,
    # como `excluir_um` + `ml_api.requisitar` as escrevem.
    _M429 = "não finalizou: Mercado Livre: limite de requisições, mesmo após esperar"
    _M409 = "não finalizou: Mercado Livre respondeu 409: {\"message\":\"conflict\"}"
    _M400 = ("não finalizou: Mercado Livre respondeu 400: {\"message\":\"item.status.not_modifiable\","
             "\"error\":\"validation_error\"}")
    _rr = resumo_do_registro(
        [{"conta": "ml2", "item": "MLB1", "ok": "FALSE", "mensagem": _M429, "titulo": "Porta 2 Relógio + Jóias"},
         {"conta": "ml2", "item": "MLB2", "ok": "FALSE", "mensagem": _M400, "titulo": "Álbum (Azul) ?"},
         {"conta": "ml3", "item": "MLB3", "ok": "FALSE", "mensagem": _M409, "titulo": "c"},
         {"conta": "ml3", "item": "MLB4", "ok": "TRUE", "mensagem": "já não existe no ML", "titulo": "d"}])
    ok("resumo: «já não existe no ML» conta como saiu",
       _rr["ml3"]["excluidos"] == 1 and len(_rr["ml3"]["ficaram"]) == 1)
    ok("tentar de novo: 429 e 409 voltam, not_modifiable NÃO",
       a_repetir(_rr) == {"ml2": [{"item": "MLB1", "titulo": "Porta 2 Relógio + Jóias"}],
                          "ml3": [{"item": "MLB3", "titulo": "c"}]})
    ok("à mão: só o not_modifiable, com conta e título inteiro",
       a_mao(_rr) == [("ml2", "MLB2", "Álbum (Azul) ?")])
    ok("transitorio: 429 e 409 sim; 400 e 403 não",
       transitorio(_M429) and transitorio(_M409) and not transitorio(_M400)
       and not transitorio("não finalizou: o aplicativo não tem permissão (403)"))

    def _rede_sit(metodo, conta, tok, caminho, params=None, corpo=None):
        if caminho == "/items":
            base = {"MLB1": {"status": "active"}, "MLB2": {"status": "closed", "sub_status": ["deleted"]},
                    "MLB3": {"status": "closed", "sub_status": []}}
            return [{"code": 200, "body": {"id": i, **base[i]}} if i in base else {"code": 404, "body": {}}
                    for i in params["ids"].split(",")], ""
        if caminho.endswith("MLB4"):
            return None, "Mercado Livre respondeu 404: {}"
        return None, "Mercado Livre: limite de requisições, mesmo após esperar"
    _fz, _pr = situacao_atual("ml1", "T", [{"item": f"MLB{n}", "titulo": ""} for n in (1, 2, 3, 4, 5)],
                              _rede_sit)
    ok("reler: ativo refaz; fechado só apaga; não leu tenta mesmo assim",
       [(i["item"], i.get("finalizado", False)) for i in _fz]
       == [("MLB1", False), ("MLB3", True), ("MLB5", False)])
    ok("reler: já apagado e 404 contam como saiu",
       [(i["item"], m) for i, m in _pr] == [("MLB2", "excluído"), ("MLB4", "já não existe no ML")])
    chamadas.clear()
    ok("já finalizado: só o passo de apagar",
       excluir_um("ml1", "T", "MLB1", rede, True) == (True, "excluído")
       and [c[4] for c in chamadas] == [{"deleted": "true"}])

    # A thread, de ponta a ponta: 1ª volta com 429/409/400; no fim, relê e
    # repete só os dois que passam — o 400 fica.
    PAUSA_ITEM, ESPERA_REPETIR = 0, 0
    _volta, _pedidos = [0], []

    def _rede_rodada(metodo, conta, tok, caminho, params=None, corpo=None):
        _pedidos.append((metodo, caminho, corpo))
        if metodo == "GET":
            _volta[0] += 1
            st_ = {"MLB1": "active", "MLB2": "closed"}
            return [{"code": 200, "body": {"id": i, "status": st_[i]}}
                    for i in params["ids"].split(",")], ""
        if _volta[0] == 0 and corpo == {"status": "closed"}:
            if caminho.endswith("MLB1"):
                return None, "Mercado Livre: limite de requisições, mesmo após esperar"
            if caminho.endswith("MLB3"):
                return None, "Mercado Livre respondeu 400: item.status.not_modifiable"
        if _volta[0] == 0 and corpo == {"deleted": "true"} and caminho.endswith("MLB2"):
            return None, "Mercado Livre respondeu 409: conflict"
        return {}, ""
    _ANDAMENTO.clear()
    _ANDAMENTO["ml1"] = {"total": 4, "feitos": 0, "resultados": [], "rodando": True}
    _lr, _an = [], []
    _trabalhar("ml1", "T", [{"item": f"MLB{n}", "titulo": f"t{n}"} for n in (1, 2, 3, 4)],
               _rede_rodada, anotar=_an.extend, log=_lr.append)
    _a = andamento()["ml1"]
    ok("repetição: 429 e 409 saem na 2ª volta; o 400 fica; nada conta em dobro",
       [(r[0], saiu(r[2], r[3])) for r in _a["resultados"]]
       == [("MLB1", True), ("MLB2", True), ("MLB3", False), ("MLB4", True)]
       and _a["feitos"] == 4 and not _a["rodando"])
    ok("repetição: o 409 já fechado só é apagado (sem finalizar de novo)",
       [c for m, cam, c in _pedidos if cam.endswith("MLB2")][-1:] == [{"deleted": "true"}]
       and sum(1 for m, cam, c in _pedidos if cam.endswith("MLB2") and c == {"status": "closed"}) == 1)
    ok("repetição: o log diz que repetiu, e o fim conta 1 falha",
       "Excluir ML1: repetindo 2 (limite/conflito do ML)" in _lr
       and _lr[-1] == "Excluir ML1: TERMINOU, 4/4, 1 falha(s)")
    ok("repetição: o registro guarda a 2ª tentativa (o resumo lê a última)",
       resumo_do_registro([dict(zip(COLUNAS_REGISTRO, l)) for l in _an])["ml1"]["ficaram"]
       == [("MLB3", "não finalizou: Mercado Livre respondeu 400: item.status.not_modifiable", "t3")])

    # A SHOPEE (17/12): status da doc v2; delete_item um por vez; a thread
    # de verdade, com a resposta de erro que a Shopee deu no teste real.
    def _chamar_sp(cred, cam, params=None):
        st_ = {"1": "NORMAL", "2": "UNLIST", "3": "SELLER_DELETE", "4": "BANNED"}
        return {"response": {"item_list": [{"item_id": int(i), "item_status": st_[i]}
                                           for i in params["item_id_list"].split(",") if i in st_]}}, ""
    _csp = conferir_shopee("shp1", None, [{"item": str(i), "titulo": ""} for i in (1, 2, 3, 4, 5)], _chamar_sp)
    ok("Shopee: NORMAL e UNLIST saem; apagado já saiu; banido e sumido ficam com o motivo",
       [i["item"] for i in _csp["excluir"]] == ["1", "2"] and [i["item"] for i in _csp["ja"]] == ["3"]
       and dict(_csp["erros"]) == {"4": "situação «BANNED» — não mexo", "5": "a SHP1 não tem este anúncio"})
    _env_sp = []

    def _escr_sp(cred, cam, corpo):
        _env_sp.append((cam, corpo))
        if corpo["item_id"] == 2:
            return None, "Shopee: product.error_cannot_delete_item — Delete item failed. please try later."
        return {"response": {}}, ""
    _ANDAMENTO.clear()
    _an_sp = []
    for _t in disparar({"shp2": [{"item": "1", "titulo": "Kit Licoreira Caveira"}, {"item": "2", "titulo": "b"}]},
                       {"shp2": ("p", "k", "t", "s")}, anotar=_an_sp.extend, log=lambda m: None,
                       escrever=_escr_sp):
        _t.join(5)
    _asp = andamento()["shp2"]
    ok("Shopee pela thread: POST delete_item com item_id inteiro, um por vez, e o erro dela por anúncio",
       _env_sp == [("/api/v2/product/delete_item", {"item_id": 1}), ("/api/v2/product/delete_item", {"item_id": 2})]
       and [(r[0], saiu(r[2], r[3])) for r in _asp["resultados"]] == [("1", True), ("2", False)]
       and "error_cannot_delete_item" in _asp["resultados"][1][3])
    ok("Shopee: o registro guarda a conta shp2 (o «Tentar de novo» pega a loja certa)",
       [(l[1], l[2], l[4]) for l in _an_sp] == [("shp2", "1", "TRUE"), ("shp2", "2", "FALSE")])
    _ANDAMENTO.clear()

    # PELA CADEIA: sem `req`, a exclusão usa a espera LONGA do ml_api, e a
    # tela fica sabendo que está esperando.
    _orig_rq, _kw = _ml.requisitar, []

    def _rq_fundo(m, c, t, cam, p=None, corpo=None, cabecalhos=None, espera_longa=False, ao_esperar=None):
        _kw.append(espera_longa)
        if ao_esperar:
            ao_esperar(8)
        return {}, ""
    _ANDAMENTO.clear()
    _ml.requisitar = _rq_fundo
    try:
        for _t in disparar({"ml4": [{"item": "MLB1", "titulo": ""}]}, {"ml4": "T"},
                           anotar=lambda l: None, log=lambda m: None):
            _t.join(5)
    finally:
        _ml.requisitar = _orig_rq
    ok("disparar sem req: toda ida ao ML com espera_longa, e o aviso chega ao andamento",
       _kw and all(_kw) and andamento()["ml4"].get("esperando") == 8)
    _ANDAMENTO.clear()
    _ANDAMENTO.clear()
    _ANDAMENTO["ml1"] = {"total": 1, "feitos": 0, "resultados": [], "rodando": True}
    ok("dois cliques não disparam duas vezes",
       disparar({"ml1": cf["excluir"]}, {"ml1": "T"}, req=rede) == [])
    _ANDAMENTO.clear()

    # A CONFERÊNCIA EM SEGUNDO PLANO (15/12): progresso por conta, um clique só.
    import time as _tm
    _lento = []

    def _rede_lenta(*a, **k):
        _lento.append(1)
        _tm.sleep(0.01)
        return rede(*a, **k)
    _its = [{"conta": "ml2", "item": f"MLB{n}", "titulo": "", "linha": n} for n in (1, 2, 3)] * 1
    _its = _its + [{"conta": "ml2", "item": f"MLB{n}", "titulo": "", "linha": n}
                   for n in range(100, 250)]
    _v1 = conferir_em_fundo({"ml2": ("T", "7", _its)},
                            {"ml4": {"excluir": [], "ja": [], "erros": [("MLB9", "401")]}},
                            req=_rede_lenta)
    _v2 = conferir_em_fundo({"ml2": ("T", "7", _its)}, {}, req=_rede_lenta)
    ok("clique repetido não dispara outra conferência", _v1 and _v2 == 0)
    ok("enquanto roda, a tela tem o total por conta", conferindo()["por_conta"]["ml2"][1] == 153)
    for _ in range(500):
        if not conferindo()["rodando"]:
            break
        _tm.sleep(0.02)
    _c = conferindo()
    ok("terminou: progresso completo e resultado com o erro de token junto",
       _c["por_conta"]["ml2"] == (153, 153) and _c["resultado"]["ml4"]["erros"] == [("MLB9", "401")]
       and [i["item"] for i in _c["resultado"]["ml2"]["excluir"]] == ["MLB1", "MLB3"])
    ok("a tela adota o resultado só da SUA conferência, e uma vez",
       adotar_conferencia(_c, _v1, False) and not adotar_conferencia(_c, _v1 - 1, False)
       and not adotar_conferencia(_c, _v1, True))
    import inspect as _insp
    ok("a conferência não lê session_state",
       "session_state" not in _insp.getsource(_conferir_tudo)
       and "session_state" not in _insp.getsource(conferir_em_fundo))

    # A TELA BRANCA (15/12): UM fragmento ao vivo, chamado sem condição antes
    # dele, e nenhum st.rerun no módulo (por AST: comentário não conta).
    import ast as _ast
    _arv = _ast.parse(open(__file__, encoding="utf-8").read())
    _frag = [f.name for f in _arv.body if isinstance(f, _ast.FunctionDef)
             and any("fragment" in _ast.unparse(d) for d in f.decorator_list)]
    _reruns = [n for n in _ast.walk(_arv) if isinstance(n, _ast.Call)
               and _ast.unparse(n.func).endswith("st.rerun")]
    ok("um fragmento ao vivo só, e nenhum st.rerun", _frag == ["_painel"] and not _reruns)
    _pag = next(f for f in _arv.body if isinstance(f, _ast.FunctionDef) and f.name == "pagina")
    _ult = _pag.body[-1]
    # O FRAGMENTO PELA POSIÇÃO (17/12): antes do painel, nada que mude a
    # CONTAGEM de elementos — laço e if no nível da página, só dentro de um
    # container (o `if n_rep` desenha numa coluna que já existe).
    _soltos = [n for n in _pag.body[2:] if isinstance(n, (_ast.For, _ast.While))
               or (isinstance(n, _ast.If) and not all(
                   _ast.unparse(x).startswith(("b2.", "b1.")) for x in n.body))]
    ok("antes do painel, conteúdo variável só dentro de container (o id do fragmento é a posição)",
       not _soltos)
    ok("o painel é a última coisa da página, sem if nem return antes dele",
       isinstance(_ult, _ast.Expr) and _ast.unparse(_ult) == "_painel()"
       and not any(isinstance(n, _ast.Return) for st_ in _pag.body[2:]
                   for n in _ast.walk(st_)))

    # A tela: nenhum botão chama rede fora de on_click (custo por passada)
    import inspect
    fonte = inspect.getsource(pagina)
    ok("a tela não chama a API ao se desenhar",
       "_ml.token(" not in fonte and "requisitar" not in fonte and "conferir_conta(" not in fonte)
    ok("o primeiro clique é um teste de 5", "TESTE" in inspect.getsource(_ao_excluir)
       and TESTE == 5)
    ok("a thread não lê session_state",
       "session_state" not in inspect.getsource(_trabalhar)
       and "session_state" not in inspect.getsource(excluir_um))

    print(f"\n{'OK' if not falhas else 'FALHAS: ' + str(falhas)}")
    raise SystemExit(1 if falhas else 0)
