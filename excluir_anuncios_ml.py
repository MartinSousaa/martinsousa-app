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


def excluir_um(conta, tok, item, req):
    """Finaliza e depois apaga. (ok, mensagem). Só apaga o que finalizou."""
    _r, erro = req("PUT", conta, tok, f"/items/{item}", None, {"status": "closed"})
    if erro:
        return (False, f"não finalizou: {erro}")
    _r, erro = req("PUT", conta, tok, f"/items/{item}", None, {"deleted": "true"})
    if erro:
        return (True, f"finalizado, mas não apagou da lista: {erro}")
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


def ler_registro():
    """As linhas da aba de registro (no clique, nunca ao desenhar)."""
    import sheets as _sh
    try:
        return _sh.planilha().worksheet(REGISTRO).get_all_records(), ""
    except Exception as e:
        return [], f"não li o registro: {type(e).__name__}"


def resumo_do_registro(regs):
    """{conta: {"excluidos", "ficaram": [(item, msg)]}} pela ÚLTIMA tentativa
    de cada anúncio. Pura."""
    ult = {}
    for r in regs:
        ult[(str(r.get("conta")), str(r.get("item")))] = r
    fora = {}
    for (c, i), r in ult.items():
        f = fora.setdefault(c, {"excluidos": 0, "ficaram": []})
        if str(r.get("ok")).upper() in ("TRUE", "SIM", "1") and r.get("mensagem") == "excluído":
            f["excluidos"] += 1
        else:
            f["ficaram"].append((i, str(r.get("mensagem") or "")))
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


def _trabalhar(conta, tok, itens, req, anotar=None, log=None):
    """A thread de UMA conta. Tudo chega por argumento (Forma 6). A cada
    ANOTAR_A_CADA, o pedaço vai para o registro e para o log: um reinício
    no meio deixa rastro de até onde foi."""
    anotar = anotar or _anotar_planilha
    log = log or log_railway
    import placar_core as _pc
    buf, falhas, feitos = [], 0, 0

    def _descarregar():
        try:
            if buf:
                anotar(list(buf))
        except Exception as e:
            log(f"Excluir {conta.upper()}: não gravei o registro ({type(e).__name__})")
        buf.clear()
        log(linha_de_log(conta, feitos, len(itens), falhas))

    for it in itens:
        try:
            ok, msg = excluir_um(conta, tok, it["item"], req)
        except Exception as e:          # a thread não pode morrer calada
            ok, msg = False, f"caiu: {type(e).__name__}"
        feitos += 1
        falhas += (not ok) or msg != "excluído"
        with _TRAVA:
            a = _ANDAMENTO[conta]
            a["feitos"] += 1
            a["resultados"].append((it["item"], it["titulo"], ok, msg))
        buf.append([_pc.agora_br().strftime("%d/%m/%Y %H:%M:%S"), conta, it["item"],
                    it.get("titulo", "")[:100], "TRUE" if ok else "FALSE", msg[:200]])
        if len(buf) >= ANOTAR_A_CADA:
            _descarregar()
    _descarregar()
    log(linha_de_fim(conta, feitos, len(itens), falhas))
    with _TRAVA:
        _ANDAMENTO[conta]["rodando"] = False


def sem_token(conta, itens, erro):
    """A conta cujo token falhou vira ERRO na tela, item por item — antes ela
    era pulada sem uma palavra (15/12: ML2 e ML3 com zero de 873)."""
    with _TRAVA:
        _ANDAMENTO[conta] = {"total": len(itens), "feitos": len(itens), "rodando": False,
                             "resultados": [(i["item"], i.get("titulo", ""), False,
                                             f"não excluí: sem token ({erro})") for i in itens]}


def disparar(por_conta, tokens, req=None, anotar=None, quem="", log=None):
    """Uma thread por conta. `tokens` já buscados na thread da tela. Conta
    com itens e sem token vira erro (`sem_token`), nunca silêncio."""
    req = req or _ml.requisitar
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
                             args=(conta, tokens[conta], itens, req, anotar, log), daemon=True)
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
        bons = sum(1 for r in v["resultados"] if r[2])
        st.progress(v["feitos"] / max(v["total"], 1),
                    text=f"{c.upper()}: {v['feitos']} de {v['total']} · {bons} excluídos"
                         + (" · rodando" if v["rodando"] else " · terminou"))
    ruins = [(c, r) for c in sorted(a) for r in a[c]["resultados"]
             if not r[2] or r[3] != "excluído"]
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
    st.button("📜 O que ficou da última exclusão (lê o registro)", key="eam_reg",
              on_click=_ao_ler_registro)
    for c, v in sorted((st.session_state.get("eam_reg_res") or {}).items()):
        st.markdown(f"**{c.upper()}**: {v['excluidos']} excluídos · ficaram {len(v['ficaram'])}")
        if v["ficaram"]:
            with st.expander(f"Por que ficaram ({c.upper()})"):
                for item, msg in v["ficaram"][:300]:
                    st.markdown(f"{item} — {msg}")
    st.file_uploader("Planilha (.xlsx)", type=["xlsx"], key="eam_arq", on_change=_ao_subir)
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
       _rs["ml1"]["excluidos"] == 1 and _rs["ml1"]["ficaram"] == [("B", "não finalizou: 403 promoção")])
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
