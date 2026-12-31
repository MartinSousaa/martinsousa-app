"""checar_navegador.py — o verificador que abre um navegador de verdade (27/10).

POR QUE EXISTE
--------------
Os outros verificadores desenham a tela num Streamlit de mentira. Eles
conferiam que o ranking de Produtos tinha um link, e o link estava lá — só
que link RECARREGA a página, e isso nenhum duplo vê: a navegação acontece no
navegador. O defeito foi a produção por uma semana, com ~9 s por clique, a
sub-aba voltando para o Painel e o login sendo pedido de novo (diagnóstico
do dono pela extensão do Chrome, 27/10).

O QUE MEDE
----------
Sobe um Streamlit de verdade com o `clique.py` de verdade, abre no Chromium e
clica nos alvos. Exige: (1) nenhuma navegação de página depois da primeira,
(2) o alvo certo aberto, (3) a sub-aba preservada.

Sem Chromium ou Playwright na máquina, ele diz que PULOU, em voz alta — e
não finge verde.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.abspath(__file__))
CHROMIUM = "/opt/pw-browsers/chromium"

APP = '''
import sys
sys.path.insert(0, {raiz!r})
import streamlit as st
import clique
# O CRONÔMETRO DE VERDADE (29/12): o começo e o fim da passada são as MESMAS
# funções do app.py (`zerar`, `medir_pagina`, `fim_da_passada`). O log de
# produção não tinha BIPE_TEMPO nenhum, e o bloco do app.py nunca tinha sido
# visto rodar num Streamlit de verdade.
import cronometro
cronometro.zerar()
aba = st.radio("Home", ["Painel", "Produtos", "Metas", "Fila", "Estoque", "Envios", "Demandas", "Promoções", "Lenta"], horizontal=True, key="home_aba")
# O RESTO DA TELA ANTERIOR (30/12): a MESMA regra do `_navegar`, na passada da
# troca de aba. A «Lenta» leva 4 s, como a Apuração do mês num dia ruim.
if st.session_state.get("_aba_desenhada") not in (None, aba):
    clique.esconder_resto_da_tela_anterior()
st.session_state["_aba_desenhada"] = aba
if aba == "Painel":
    # O PAINEL TEM CLIQUE PRÓPRIO, como a Home de verdade (28/10). Sem isto o
    # verificador não via o defeito: a escuta nascia na caixinha do Painel,
    # morria quando ele saía da tela, e em Produtos nenhum clique abria.
    st.markdown("<div " + clique.alvo("hg", "X") + ">Quadro X</div>", unsafe_allow_html=True)
    clique.botoes("hg", ["X"])
    # A TABELA (30/10): a regra geral de tabela do app.py de VERDADE, lida do
    # arquivo, e a tabela do Balanço headcount e a do holerite como elas são
    # desenhadas. O que se mede é o que o Chromium calcula.
    import re, headcount, holerite
    _css = re.search(r"/\* ── TABELAS.*?(?=tr:last-child)",
                     open({raiz!r} + "/app.py", encoding="utf-8").read(), re.S).group(0)
    st.markdown("<style>" + _css + "</style>", unsafe_allow_html=True)
    st.markdown(headcount._tabela_html(["Colaborador", "Cargo", "Salário"],
                                       [["Bia", "Aux", "2.006,58"]], esquerda=2),
                unsafe_allow_html=True)
    st.markdown(holerite._tab(["Data", "Valor"], [[("07/10", ""), ("− R$ 100,00", "color:#E34948;")]],
                              ["left", "right"]), unsafe_allow_html=True)
if aba == "Produtos":
    st.markdown("<div>" + "".join(
        f'<div ' + clique.alvo("pa", f"PRODUTO {{i}}") + f' style="padding:10px">Linha {{i}}</div>'
        for i in range(4)) + "</div>", unsafe_allow_html=True)
    ab = clique.botoes("pa", [f"PRODUTO {{i}}" for i in range(4)])
    if ab:
        st.session_state["aberto"] = ab
    if st.session_state.get("aberto"):
        st.write("ABERTO=" + st.session_state["aberto"])
if aba == "Metas":
    # AS COLUNAS DO TRELLO (30/10): a `_secao_colunas` de verdade. So o que vai
    # ao Trello e a planilha e trocado. Cada setinha fora de formulario refazia
    # a pagina inteira (~5 s) e a linha recolhia no meio da edicao.
    import placar_core as _pc, colunas_config as _cc, analise_metas as _am
    _pc.colunas_do_board = lambda: ["VÍDEO IA TIKTOK", "Porta 2 Relógio + Jóias (2)?"]
    _cc.carregar = lambda: {{}}
    _cc.ocultas = lambda: set()
    _grav = st.session_state.setdefault("grav", [])
    _cc.salvar = lambda *a: _grav.append(a)
    st.session_state["passadas"] = st.session_state.get("passadas", 0) + 1
    st.markdown(f"PASSADAS={{st.session_state['passadas']}} GRAVOU={{len(_grav)}}")
    _am._secao_colunas([{{"tempo_lista": {{"VÍDEO IA TIKTOK": [80, 90]}}}}])
if aba == "Fila":
    # A FILA DE NOMES SEM FINALIDADE (dono, 03/11): salvou, e os nomes
    # continuavam na tabela. So o Google e trocado; a fila de verdade sai
    # do que ficou sem gravar.
    import extratos_tela as _et
    _gr = st.session_state.setdefault("fila_gravados", set())
    class _FV:
        @staticmethod
        def salvar_varios(resp, u):
            _gr.update(f for f, _fin, _tp in resp)
            return len(resp), ""
    _et._finalidades_conhecidas = lambda fv: ["CONSUMO INTERNO", "MERCADORIA"]
    _et._fixos_cadastrados = lambda: ([], [])
    _nomes = [f"Porta 2 Relógio + Jóias {{i}}" for i in range(6)]
    _fila = [{{"favorecido": n, "sentido": "saida", "n": 1, "total": 10.0, "conta": "cartão",
              "itens": [{{"data": "2026-10-2%d" % i, "descricao": n, "valor": -10.0, "conta": "cartão"}}],
              "datas": ["2026-10-20"]}} for i, n in enumerate(_nomes) if n not in _gr]
    st.markdown(f"FILA={{len(_fila)}}")
    _et._avisos_da_fila()
    if _fila:
        _et._perguntar(_fila, _FV, "teste")
if aba == "Estoque":
    # O BIPE (dono, 11/11): o leitor e um teclado, e digita onde estiver o
    # cursor. So a planilha e o Drive sao trocados; a tela e a escuta do
    # bipe sao as de verdade. O nome tem simbolo, como o da equipe.
    import estoque as _E, estoque_tela as _ET
    _db = st.session_state.setdefault("est_db", {{"p": [], "m": [], "c": []}})
    if not _db["p"]:
        _db["p"] = (_E.linhas_de_produto("7891234567895", "MBLN-06", "Bailarina (P/M) + base", 18.4,
                                         [("Braço para cima", ""), ("Sentada", "")], "t", "11/11/2026 10:00",
                                         sku="MBLN-06")
                    + _E.linhas_de_produto("5901234123457", "S2017", "Embaralhador automático", 42,
                                           [("", "")], "t", "11/11/2026 10:00", sku="EMB-01"))
        _db["c"] = [_E.linha_de_codigo("2000000000015", "quantidade", "Kit com 2 (1 de cada)",
                                       "7891234567895", {{_db["p"][0]["id"]: 1, _db["p"][1]["id"]: 1}},
                                       "t", "x")]
    _E.carregar = lambda: (list(_db["p"]), list(_db["m"]), list(_db["c"]))
    _E.gravar_produtos = lambda l: _db["p"].extend(l) or len(l)
    _E.gravar_movimentos = lambda l: _db["m"].extend(l) or len(l)
    # GRAVAÇÃO LENTA SÓ NO CENÁRIO DOS BIPES RÁPIDOS (26/12): com a marca
    # `lento` na pasta deste app, cada gravação leva 0,8 s — toda passada fica
    # longa, e o bipe a 250 ms cai no meio dela em qualquer máquina. Sem isto
    # o cenário dependia da carga: com o defeito de volta, passava por sorte.
    import os as _os_l, time as _t_l
    _LENTO = _os_l.path.join(_os_l.path.dirname(_os_l.path.abspath(__file__)), "lento")
    _grav_rapido = _E.gravar_movimentos
    _E.gravar_movimentos = lambda l: (_t_l.sleep(0.8) if _os_l.path.exists(_LENTO) else None) or _grav_rapido(l)
    # A Saída grava pela fila (25/12); aqui a fila é o mesmo duplo, síncrono.
    _E.enfileirar_movimentos = _E.gravar_movimentos
    _E.gravar_codigo = lambda l: _db["c"].append(l) or 1
    _E.atualizar_produtos = lambda m: [p.update(m.get(p["id"], {{}})) for p in _db["p"]] and 1
    _E.salvar_foto = lambda d, n: ("", None)
    _E.atualizar_codigos = lambda m: [k.update(m.get(k["codigo"], {{}})) for k in _db["c"]] and 1
    _db.setdefault("cmp", [])
    _E.compras = lambda: list(_db["cmp"])
    _E.marcar_comprado = lambda pid, q, w: _db["cmp"].append({{"produto_id": pid, "marcado_em": w}}) or 1
    _db.setdefault("tr", [])
    _E.trocas = _E.trocas_agora = lambda: [dict(x) for x in _db["tr"]]
    _E.gravar_trocas = lambda l: _db["tr"].extend(l) or len(l)
    _db.setdefault("cg", [])
    _db.setdefault("ct", [])
    _E.contagem = lambda: (list(_db["cg"]), list(_db["ct"]))
    _E.abrir_contagem = lambda q, w: _db["cg"].append({{"id": "C1", "aberta_em": w, "aberta_por": q,
                                                        "fechada_em": ""}}) or "C1"
    _E.gravar_contado = lambda c, pid, qt, onde, q, w: _db["ct"].append(
        {{"contagem": c, "produto_id": pid, "qtd": str(qt), "onde": onde, "quem": q}}) or 1
    _E.fechar_contagem = lambda c, q, w: [x.update(fechada_em=w) for x in _db["cg"] if x["id"] == c] and 1
    _db.setdefault("sk", [])
    _E.skus = lambda: list(_db["sk"])
    _E.skus.clear = lambda: None
    _E.gravar_sku = lambda l: _db["sk"].append(l) or 1
    # A aba HISTORICO SKU do Controle MS (12/11): um SKU de unidade e um de
    # PACOTE de 3, que o cadastro tem de recusar.
    _E.tabela_de_sku_da_planilha = lambda: ({{"MS-3500": {{"custo": 35.0, "qtd": 1, "produto": "Caneca"}},
                                              "MS-9000": {{"custo": 90.0, "qtd": 3, "produto": "Pacote"}}}}, "")
    st.markdown("CUSTO=" + ";".join(f'{{p["nome"]}}§{{p.get("custo")}}§{{p.get("sku", "")}}' for p in _db["p"]))
    st.markdown("ORIG=" + ";".join(f'{{p["nome"]}}§{{o}}§{{q}}' for (pid, loc, o), q in
                                   _E.saldos_por_origem(_db["m"]).items() for p in _db["p"]
                                   if p["id"] == pid and q and loc == "fisico"))
    import auth as _au
    _au.eh_gestor = lambda u: True
    st.markdown("KITS=" + ";".join(k["nome"] for k in _db["c"] if k["tipo"] == "kit"))
    _s = _E.saldos(_db["m"])
    st.markdown("SALDO=" + ",".join(f'{{p["variacao"] or p["nome"]}}:{{_s.get((p["id"], "fisico"), 0)}}'
                                    + (f'/{{_E.no_full(_s, p["id"])}}' if any(
                                        k[0] == p["id"] and _E.eh_full(k[1]) for k in _s) else "")
                                    for p in _db["p"]))
    def _pg_est():
        # A PASSADA CORTADA POR st.rerun() (29/12): ela não chega ao fim do
        # app; a SEGUINTE chega, e tem de sair no log com a página medida.
        if st.button("forçar rerun", key="crono_rr"):
            st.session_state["crono_rr_n"] = int(st.session_state.get("crono_rr_n") or 0) + 1
            st.rerun()
        _ET.pagina("t")
    cronometro.medir_pagina(_pg_est)

if aba == "Envios":
    # ENVIOS DO DIA (dono, 25/12): a tela de verdade, com a leitura já pronta
    # e montada pela CADEIA real (`ml_a_enviar`/`shopee_a_enviar`), nome com
    # símbolo. Só a rede é trocada: «Atualizar» lê do duplo, nunca do ML.
    import envios_do_dia as _EV, envios_do_dia_tela as _EVT, placar_core as _pcv
    from datetime import datetime as _dt
    _ag = _dt.now(_pcv.FUSO)
    _nm = "Porta 2 Relógio + Jóias"
    _ml, _f1 = _EV.ml_a_enviar("ml1", [{{"id": 1, "status": "paid", "tags": [], "shipping": {{"id": 9}},
        "order_items": [{{"quantity": 3, "item": {{"id": "MLB1", "title": _nm, "seller_sku": "MS-1"}}}}]}}],
        {{"9": {{"status": "ready_to_ship", "logistic_type": "self_service"}}}}, _ag.date(), _ag.tzinfo)
    _sh, _f2 = _EV.shopee_a_enviar("shp1", [{{"order_sn": "A", "order_status": "READY_TO_SHIP",
        "shipping_carrier": "Entrega Diária", "ship_by_date": int(_ag.timestamp()),
        "item_list": [{{"item_name": _nm, "model_sku": "MS-1", "model_quantity_purchased": 2}}]}}],
        _ag.date(), _ag.tzinfo)
    _res = {{"envios": _ml + _sh, "fora": {{"ML1": _f1}}, "bling_sits": [], "fontes": {{"ML1": ""}},
            "avisos": [], "chamadas": {{"ML": 2}}, "cadastro": {{"MS-1": {{"nome": _nm, "foto": "", "fisico": 1}}}}}}
    _EV.ler_tudo = lambda agora, *a, **k: dict(_res)
    if not _EV.leitura().get("resultado"):
        with _EV._TRAVA:
            _EV._LEITURA.update({{"rodando": False, "inicio": _ag, "fim": _ag, "resultado": _res}})
    st.session_state["envios_passadas"] = st.session_state.get("envios_passadas", 0) + 1
    _EVT.pagina("Léo")

if aba == "Demandas":
    # DEMANDAS (dono, 28/12): a página de verdade, com as linhas REAIS da
    # Fila (a amostra do Analista) mais 18 tarefas «Esperando você» — 21,
    # como a aba «Com você» de 28/12 —, pela cadeia `ler` → `pagina`. Só a
    # rede é trocada. A seta ▸ e o «Ver todos» têm de abrir SEM passada nova.
    import copy as _cpD, json as _jsD, auth as _auD, demandas as _DM, demandas_tela as _DMT
    _auD.eh_dono = lambda u: True
    _dD = _cpD.deepcopy(_DM.AMOSTRA_REAL)
    _dD["linhas"] += [dict(_DM.AMOSTRA_REAL["linhas"][3], demanda=f"Tarefa {{i}} 🙂 + ({{i}})")
                      for i in range(18)]
    _cD = _jsD.dumps(_dD, ensure_ascii=False).encode("utf-8")
    _DMT._ler_com_cache = lambda: _DM.ler(env={{"RETRATO_GITHUB_TOKEN": "x"}},
                                          req=lambda u, c: (200, _cD)) + (None,)
    st.session_state["dem_passadas"] = st.session_state.get("dem_passadas", 0) + 1
    st.markdown(f"DEM_PASSADAS={{st.session_state['dem_passadas']}}")
    _DMT.pagina("Léo")

if aba == "Promoções":
    # 🏷️ PROMOÇÕES (dono, 30/12): Mercado Livre e Shopee no mesmo campo. A
    # página de verdade com as duas telas de verdade; nada vai à rede (as
    # leituras são botões que aqui não se clicam).
    import auth as _auP, shopee_api as _spP, promocoes_tela as _PT
    _auP.eh_dono = lambda u: True
    _spP.configurado = lambda: True
    st.session_state["promo_passadas"] = st.session_state.get("promo_passadas", 0) + 1
    st.markdown(f"PROMO_PASSADAS={{st.session_state['promo_passadas']}}")
    _PT.pagina("Léo")
if aba == "Lenta":
    import time as _t_len
    st.markdown("TOPO_LENTA")
    _t_len.sleep(4)
    st.markdown("FIM_LENTA")

# ── A URL GUARDA ONDE A PESSOA ESTA (dono, 15/12) ────────────────────────
#
# "Por que algumas vezes que eu atualizo a tela ela vai para outra tela, nada
# a ver com onde eu estava?". A cadeia de verdade tem tres niveis — SECAO
# (botao), ABA e SUB-ABA (seletores) — e cada um guarda a escolha num
# parametro proprio da URL. Aqui ela e montada com a MESMA regra do app:
# comparar com a URL A CADA PASSADA e escrever quando ela discordar.
#
# O que se mede nao e "o parametro existe": e a RECARGA. O duplo do
# `checar_tela` ve o HTML e nao ve a pagina recarregando (Forma 11).
# SÓ COM `?nav=1`, E POR UM MOTIVO MEDIDO: desenhada sempre, esta cadeia
# somava três rádios a TODAS as telas — a busca por "o rádio marcado" passou a
# achar três, e as escritas na URL contaram como navegação de quadro, fazendo
# o cenário do Estoque acusar 3 recargas que não existiram. Cenário que
# atrapalha o vizinho ensina a ignorar o verificador.
if str(st.query_params.get("nav", "")) == "1":
 _SECOES_T = ["Indicadores", "Gestao"]
 _ABAS_T = {{"Gestao": ["Home", "Operacional"], "Indicadores": ["Painel", "Metas"]}}
 _SUB_T = {{"Operacional": ["Devolucoes", "Excluir"], "Home": ["Painel"],
           "Painel": ["Geral"], "Metas": ["Configuracao"]}}

 if "sec_t" not in st.session_state:
     _u = str(st.query_params.get("secao_t", ""))
     st.session_state["sec_t"] = _u if _u in _SECOES_T else _SECOES_T[0]
 if str(st.query_params.get("secao_t", "")) != st.session_state["sec_t"]:
     st.query_params["secao_t"] = st.session_state["sec_t"]

 def _ir(destino):
     st.session_state["sec_t"] = destino

 _c1, _c2 = st.columns(2)
 for _col, _sec in zip((_c1, _c2), _SECOES_T):
     _col.button(_sec, key="secbtn_" + _sec, on_click=_ir, args=(_sec,))

 _sec_t = st.session_state["sec_t"]
 _rot_t = _ABAS_T[_sec_t]
 if "aba_t" not in st.session_state or st.session_state["aba_t"] not in _rot_t:
     _u = str(st.query_params.get("aba_t", ""))
     st.session_state["aba_t"] = _u if _u in _rot_t else _rot_t[0]
 _aba_t = st.radio("aba", _rot_t, horizontal=True, key="aba_t")
 if str(st.query_params.get("aba_t", "")) != _aba_t:
     st.query_params["aba_t"] = _aba_t

 _subs = _SUB_T[_aba_t]
 if "sub_t" not in st.session_state or st.session_state["sub_t"] not in _subs:
     _u = str(st.query_params.get("sub_t", ""))
     st.session_state["sub_t"] = _u if _u in _subs else _subs[0]
 _sub_t = st.radio("sub", _subs, horizontal=True, key="sub_t")
 if str(st.query_params.get("sub_t", "")) != _sub_t:
     st.query_params["sub_t"] = _sub_t

 st.markdown("ONDE=" + _sec_t + ">" + _aba_t + ">" + _sub_t)
cronometro.fim_da_passada("nav > " + str(aba) + " > " + str(st.session_state.get("est_modo") or "-"))
'''


def _bipar(pg, codigo):
    """O LEITOR USB: as teclas do código e o Enter numa tarefa só da página
    (28/12). O `keyboard.type` espera cada tecla ser processada; com a máquina
    carregada (as 4 cópias da mutação) ele espaçava as teclas além de 60 ms,
    a escuta do bipe cortava o código, e dois testes do Estoque caíam sem
    defeito nenhum no Studio — reproduzido travando a página 90 ms a cada 100.
    O leitor de verdade entrega a rajada inteira; aqui também."""
    pg.evaluate("""(cod) => { const a = document.activeElement || document.body;
        for (const ch of cod) a.dispatchEvent(new KeyboardEvent('keydown', {key: ch, bubbles: true}));
        a.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); }""", codigo)


def _ate(pg, js, ms):
    """A condicao JA vale? Se nao, espera por ela ate `ms`. Booleano.

    Complemento da espera fixa, nunca substituto: a espera de antes continua
    ali, e isto so da tolerancia a maquina carregada."""
    try:
        if pg.evaluate(js):
            return True
        pg.wait_for_function(js, timeout=ms)
        return True
    except Exception:
        return False


def _porta_livre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("PULADO: sem Playwright nesta máquina — o clique NÃO foi medido.")
        return 0
    if not os.path.exists(CHROMIUM):
        print(f"PULADO: sem Chromium em {CHROMIUM} — o clique NÃO foi medido.")
        return 0
    pasta = tempfile.mkdtemp(prefix="checar_nav_")
    caminho = os.path.join(pasta, "app.py")
    with open(caminho, "w", encoding="utf-8") as fh:
        fh.write(APP.format(raiz=RAIZ))
    porta = _porta_livre()
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", caminho, "--server.port", str(porta),
         "--server.headless", "true", "--browser.gatherUsageStats", "false"],
        stdout=open(os.path.join(pasta, "servidor.log"), "w"), stderr=subprocess.DEVNULL, cwd=pasta)
    _log_srv = lambda: open(os.path.join(pasta, "servidor.log"), encoding="utf-8", errors="replace").read()
    falhas = 0
    try:
        time.sleep(6)
        with sync_playwright() as p:
            nav = p.chromium.launch(executable_path=CHROMIUM)
            pg = nav.new_page()
            navegou = []
            pg.on("framenavigated", lambda f: navegou.append(f.url) if f == pg.main_frame else None)
            pg.goto(f"http://127.0.0.1:{porta}")
            # ESPERA A TABELA, e não um tempo fixo (11/11): com a máquina
            # ocupada, o primeiro desenho passava dos 3,5 s e os dois testes
            # de tabela reprovavam sem defeito nenhum na tela.
            pg.wait_for_selector("th", timeout=30000)
            pg.wait_for_timeout(500)
            # O TÍTULO SOBRE O VALOR (30/10): o 3º título do Balanço no centro
            # como o valor, o da coluna de valor do holerite à direita, e a
            # cor do desconto vermelha — calculados pelo navegador.
            _al = pg.eval_on_selector_all("th", "e => e.map(x => getComputedStyle(x).textAlign)")
            ok = len(_al) >= 5 and _al[2] == "center" and _al[4] == "right"
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"título da coluna alinhado com o valor ({_al})")
            _cor = pg.eval_on_selector_all("td span", "e => e.map(x => getComputedStyle(x).color)")
            ok = "rgb(227, 73, 72)" in _cor
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"o desconto do holerite sai vermelho ({_cor})")
            pg.get_by_text("Produtos", exact=True).click()
            pg.wait_for_timeout(1500)
            for i in (2, 0, 3):
                pg.get_by_text(f"Linha {i}", exact=True).click()
                pg.wait_for_timeout(2000)
                aberto = " ".join(pg.locator("text=ABERTO=").all_inner_texts())
                ok = f"ABERTO=PRODUTO {i}" in aberto
                falhas += not ok
                print(("ok    " if ok else "FALHA ") + f"clicar na linha {i} abre o produto {i}  ({aberto or 'nada'})")
            ok = len(navegou) == 1
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"nenhum clique recarregou a página ({len(navegou) - 1} recarga(s))")
            marcada = pg.locator("input[type=radio]:checked").evaluate("e => e.parentElement.innerText")
            ok = "Produtos" in marcada
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"a sub-aba continua em Produtos ({marcada.strip()})")
            # A LINHA DA COLUNA NAO RECOLHE E NAO RECARREGA A CADA SETINHA (30/10).
            import re as _re
            pg.get_by_text("Metas", exact=True).click()
            pg.wait_for_timeout(2500)
            _placar = lambda: _re.search(r"PASSADAS=(\d+) GRAVOU=(\d+)", pg.inner_text("body")).groups()
            _antes = _placar()
            pg.locator("summary").first.click()
            pg.wait_for_timeout(800)
            for _ in range(3):
                pg.locator("[data-testid=stNumberInputStepUp]").nth(1).click()
                pg.wait_for_timeout(1200)
            _depois = _placar()
            _aberta = pg.evaluate("document.querySelector('details').open")
            ok = _depois == _antes and _aberta
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"3 setinhas na coluna: nenhuma passada nova e a linha aberta "
                  f"(passadas {_antes[0]}→{_depois[0]}, aberta={_aberta})")
            pg.get_by_role("button", name="Salvar").first.click()
            pg.wait_for_timeout(3000)
            ok = _placar()[1] == "1"
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"o Salvar grava uma vez (gravou={_placar()[1]})")
            # SALVOU, SAIU DA TABELA (03/11): marca duas linhas, escolhe a
            # finalidade em cima e salva. Os dois nomes somem da tabela, o
            # aviso fica ACIMA dela e nenhuma marca cai em outro nome.
            pg.get_by_text("Fila", exact=True).click()
            pg.wait_for_timeout(2500)
            _tab = pg.locator("[data-testid=stDataFrameResizable]").first
            _bx = _tab.bounding_box()
            for _r in (0, 1):
                pg.mouse.click(_bx["x"] + 37, _bx["y"] + 36 + 35 * _r + 17)
                pg.wait_for_timeout(500)
            pg.locator("[data-testid=stSelectbox]").first.click()
            pg.wait_for_timeout(500)
            pg.get_by_role("option", name="CONSUMO INTERNO").click()
            pg.wait_for_timeout(500)
            pg.get_by_role("button", name=_re.compile("Salvar")).click()
            pg.wait_for_timeout(4000)
            _fl = _re.search(r"FILA=(\d+)", pg.inner_text("body")).group(1)
            _txt_tab = _tab.inner_text() if _tab.count() else ""
            _acima = pg.evaluate("(()=>{const a=document.querySelector('[data-testid=stAlertContentSuccess]');"
                                 "const t=document.querySelector('[data-testid=stDataFrameResizable]');"
                                 "return !!(a&&t&&a.getBoundingClientRect().top<t.getBoundingClientRect().top)})()")
            ok = _fl == "4" and "Jóias 0" not in _txt_tab and "Jóias 1" not in _txt_tab and _acima
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"salvar a fila tira os nomes da tabela e avisa acima dela "
                  f"(fila={_fl}, aviso acima={_acima})")
            # O BIPE CAI NA BARRA, ESTEJA O CURSOR ONDE ESTIVER (11/11). Com o
            # cursor na QUANTIDADE, o leitor escreveria o código dentro dela
            # (6 → 64006381333931) e o Enter confirmaria a entrada.
            pg.get_by_text("Estoque", exact=True).click()
            pg.wait_for_timeout(3000)
            _sal = lambda: _re.search(r"SALDO=([^\n]*)", pg.inner_text("body")).group(1)
            # OS 3 s DE ANTES E MAIS UMA TOLERANCIA (11/12): com a mutacao
            # rodando em 4 copias, o foco chegou depois dos 3 s e a
            # pre-conferencia acusou o navegador sem defeito nenhum. Quem
            # passava continua passando no MESMO instante; quem demora ganha
            # ate 12 s, e o defeito de verdade (o foco nunca chega) segue
            # vermelho.
            _js_foco = "document.activeElement === document.querySelector('.st-key-est_bipe input')"
            _barra_foco = _ate(pg, _js_foco, 12000)
            _bipar(pg, "7891234567895")
            pg.wait_for_timeout(2500)
            _ficha = _ate(pg, "document.body.innerText.includes('CONFIRMAR ENTRADA')", 12000)
            ok = _barra_foco and _ficha
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: o cursor nasce na barra e o bipe abre a ficha "
                  f"(foco={_barra_foco}, ficha={_ficha})")
            _q = pg.locator("[class*=st-key-est_q_] input")
            _q.nth(0).fill("6")
            _q.nth(1).fill("2")
            pg.keyboard.press("Tab")
            pg.wait_for_timeout(1500)
            _q.nth(0).click()
            pg.wait_for_timeout(300)
            _bipar(pg, "4006381333931")
            pg.wait_for_timeout(3000)
            _txt = pg.inner_text("body")
            ok = "Cadastrar como produto novo?" in _txt and "4006381333931" in _txt
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + "estoque: bipe com o cursor na quantidade vai para a barra "
                  f"(pergunta={'Cadastrar como produto novo?' in _txt})")
            pg.get_by_role("button", name="NÃO, BIPEI ERRADO").click()
            pg.wait_for_timeout(2000)
            _bipar(pg, "7891234567895")
            pg.wait_for_timeout(2500)
            _q.nth(0).fill("6")
            _q.nth(1).fill("2")
            pg.keyboard.press("Tab")
            pg.wait_for_timeout(1500)
            # «Esta compra é» vem SEM nada marcado (dono, 15/12): escolhe-se.
            pg.locator(".st-key-est_origem_entra").get_by_text("Varejo", exact=True).click()
            pg.wait_for_timeout(1500)
            pg.get_by_role("button", name="CONFIRMAR ENTRADA").click()
            pg.wait_for_timeout(2500)
            _depois = _sal()
            pg.get_by_role("button", name="✖ excluir").first.click()
            pg.wait_for_timeout(2500)
            _desf = _sal()
            ok = (_depois == "Braço para cima:6,Sentada:2,Embaralhador automático:0"
                  and _desf == "Braço para cima:0,Sentada:0,Embaralhador automático:0"
                  and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: confirmar soma, desfazer devolve, nada recarrega "
                  f"({_depois} → {_desf}, recargas={len(navegou) - 1})")
            # A SAÍDA (Parte 2, 11/11): cada bipe é 1 unidade, sem perguntar;
            # código com vários modelos abre a janela; o código do kit tira
            # os dois; o envio ao Full tira do físico e soma no Full.
            pg.get_by_text("Saída", exact=True).click()
            pg.wait_for_timeout(2500)
            for _c in ("5901234123457", "5901234123457", "7891234567895"):
                _bipar(pg, _c)
                pg.wait_for_timeout(2500)
            _jan = pg.get_by_role("button", name="SAIU ESTE").count()
            pg.get_by_role("button", name="SAIU ESTE").nth(1).click()
            pg.wait_for_timeout(2500)
            _bipar(pg, "2000000000015")
            pg.wait_for_timeout(2500)
            # VÁRIOS MODELOS DE UMA VEZ (dono, 26/11): na janela, 2 de um e 1
            # do outro, «DAR SAÍDA» — sai tudo num lote só, sem recarregar; e
            # o «✖ excluir» do bipe devolve os dois.
            _vant = _sal()
            pg.locator(".st-key-est_bipe input").click()
            _bipar(pg, "7891234567895")
            pg.wait_for_timeout(2500)
            pg.locator("[class*=st-key-est_jq_] input").nth(0).fill("2")
            pg.keyboard.press("Tab")
            pg.wait_for_timeout(1200)
            pg.locator("[class*=st-key-est_jq_] input").nth(1).fill("1")
            pg.keyboard.press("Tab")
            pg.wait_for_timeout(1500)
            pg.get_by_role("button", name=_re.compile("DAR SAÍDA · 2 modelo")).click()
            pg.wait_for_timeout(2500)
            _vm = _sal()
            _jan_fechou = pg.get_by_role("button", name="SAIU ESTE").count() == 0
            pg.get_by_role("button", name="✖ excluir").first.click()
            pg.wait_for_timeout(2500)
            _vd = _sal()
            _num = lambda t: {k: int(v.split("/")[0]) for k, v in (x.rsplit(":", 1) for x in t.split(","))}
            _dif = {k: _num(_vm)[k] - _num(_vant)[k] for k in _num(_vant)}
            ok = (_dif == {"Braço para cima": -2, "Sentada": -1, "Embaralhador automático": 0}
                  and _jan_fechou and _vd == _vant and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: janela com vários modelos e quantidades sai num "
                  f"clique só, e o excluir devolve ({_vm} → {_vd}, recargas={len(navegou) - 1})")
            pg.get_by_text("Envio para o Full").click()
            pg.wait_for_timeout(2000)
            # UM FULL POR CONTA (11/11): sem escolher qual, o bipe não sai.
            pg.locator(".st-key-est_bipe input").click()
            _bipar(pg, "5901234123457")
            pg.wait_for_timeout(2500)
            _sem_full = "Escolha PARA QUAL Full" in pg.inner_text("body")
            pg.get_by_text("Full ML1", exact=True).click()
            pg.wait_for_timeout(2000)
            pg.locator(".st-key-est_bipe input").click()
            _bipar(pg, "5901234123457")
            pg.wait_for_timeout(2500)
            _sai = _sal()
            ok = (_jan == 2 and _sai == "Braço para cima:-1,Sentada:-2,Embaralhador automático:-3/1"
                  and _sem_full and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: saída por bipe, janela de modelos, kit e Full "
                  f"(janela={_jan} modelos, {_sai}, sem Full recusou={_sem_full}, recargas={len(navegou) - 1})")
            # O CRONÔMETRO NO LOG (Triagem, 29/12: «zero BIPE_TEMPO a manhã
            # inteira, e pagina=0ms em todas»). Os bipes acima foram pela
            # cadeia real; o log do servidor tem de trazer as duas linhas.
            _lg = _log_srv().splitlines()
            _bt = [l for l in _lg if l.startswith("BIPE_TEMPO ")]
            _pb = [l for l in _lg if l.startswith("PASSADA ") and "gatilho=bipe" in l and "tela=nav_>_Estoque" in l]
            ok = bool(_bt) and bool(_pb) and all("pagina=0ms" not in l for l in _pb)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"cronômetro no log: bipe pela cadeia real dá BIPE_TEMPO e "
                  f"PASSADA com a página medida ({len(_bt)} BIPE_TEMPO, {len(_pb)} PASSADA de bipe; "
                  f"ex.: {(_pb or ['nenhuma'])[-1][:90]!r})")
            _n_antes = len([l for l in _lg if l.startswith("PASSADA ")])
            pg.get_by_role("button", name="forçar rerun").click()
            pg.wait_for_timeout(2500)
            _pr = [l for l in _log_srv().splitlines() if l.startswith("PASSADA ")][_n_antes:]
            ok = bool(_pr) and all("pagina=0ms" not in l for l in _pr if "tela=nav_>_Estoque" in l) \
                and any("tela=nav_>_Estoque" in l for l in _pr)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"cronômetro no log: a passada cortada por st.rerun() é "
                  f"seguida de uma PASSADA com a página medida ({_pr[-1][:90] if _pr else 'nenhuma'!r})")
            # ENTRADA DIRETO NO FULL, SEM BIPAR (11/11): o produto já está no
            # Full da Shopee e não há peça para bipar.
            pg.get_by_text("Entrada", exact=True).click()
            pg.wait_for_timeout(2500)
            pg.get_by_text("🔎 Produto que não dá para bipar").click()
            pg.wait_for_timeout(800)
            pg.get_by_label("Nome ou código").fill("embaralhador")
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2500)
            pg.get_by_role("button", name=_re.compile("Embaralhador automático", _re.I)).click()
            pg.wait_for_timeout(2500)
            pg.get_by_text("Full Shopee 2", exact=True).click()
            pg.wait_for_timeout(1500)
            pg.locator("[class*=st-key-est_q_] input").first.fill("4")
            pg.keyboard.press("Tab")
            pg.wait_for_timeout(1500)
            # «Esta compra é» vem SEM nada marcado (dono, 15/12): escolhe-se.
            pg.locator(".st-key-est_origem_entra").get_by_text("Varejo", exact=True).click()
            pg.wait_for_timeout(1500)
            pg.get_by_role("button", name="CONFIRMAR ENTRADA").click()
            pg.wait_for_timeout(2500)
            _ef = _sal()
            ok = _ef.endswith("Embaralhador automático:-3/5")
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: entrada direto no Full da conta, sem bipar ({_ef})")
            # QUEBRA · DEVOLUÇÃO (Parte 3, 11/11): a quebra tira do físico; a
            # devolução que voltou RUIM não mexe no estoque (a peça já tinha
            # saído na venda) e conta como perda; a observação com símbolo
            # do jeito que a equipe escreve.
            pg.get_by_text("Quebra · Descarte · Devolução", exact=True).click()
            pg.wait_for_timeout(2500)
            _bipar(pg, "5901234123457")
            pg.wait_for_timeout(2500)
            pg.get_by_role("button", name="CONFIRMAR").click()
            pg.wait_for_timeout(3000)
            pg.get_by_text("Devolução", exact=True).click()
            pg.wait_for_timeout(2000)
            _bipar(pg, "7891234567895")
            pg.wait_for_timeout(2500)
            pg.get_by_text("✖ RUIM · descarte").click()
            pg.get_by_label("Observação").fill("Porta 2 Relógio + Jóias (caixa) ?")
            pg.get_by_role("button", name="CONFIRMAR").click()
            pg.wait_for_timeout(3000)
            _bx = _sal()
            _perda = _re.search(r"perda a custo: ([^\n]*)", pg.inner_text("body"))
            ok = (_bx == "Braço para cima:-1,Sentada:-2,Embaralhador automático:-4/5"
                  and _perda and _perda.group(1) == "R$ 60,40" and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: quebra tira do físico, devolução ruim só é perda "
                  f"({_bx}, perda={_perda.group(1) if _perda else '?'}, recargas={len(navegou) - 1})")
            # KITS (Parte 4, 11/11): bipa o embaralhador duas vezes (vira 2),
            # escolhe a posição da bailarina, salva; a lista de kits aparece
            # mesmo com o kit novo vazio; e o código do kit, bipado na Saída,
            # tira 2 + 1.
            pg.get_by_text("Kits", exact=True).click()
            pg.wait_for_timeout(2500)
            for _c in ("5901234123457", "5901234123457", "7891234567895"):
                _bipar(pg, _c)
                pg.wait_for_timeout(2500)
            pg.get_by_role("button", name="Sentada").click()
            pg.wait_for_timeout(2000)
            pg.get_by_label("Nome do kit").fill("Kit Embaralhador + Bailarina (P/M)")
            pg.get_by_role("button", name="SALVAR E GERAR CÓDIGO").click()
            pg.wait_for_timeout(3500)
            _ktxt = pg.inner_text("body")
            _kcod = _re.search(r"código (20\d{11})", _ktxt)
            _lista = "Kits cadastrados" in _ktxt and "KITS=Kit Embaralhador + Bailarina (P/M)" in _ktxt
            pg.get_by_text("Saída", exact=True).click()
            pg.wait_for_timeout(2500)
            # O «Venda» do «Saída para», e não o do seletor do histórico
            # (dono, 11/12: o histórico ganhou [Venda | Full] com o mesmo rótulo).
            pg.locator(".st-key-est_dest").get_by_text("Venda", exact=True).click()
            pg.wait_for_timeout(1500)
            if _kcod:
                _bipar(pg, _kcod.group(1))
                pg.wait_for_timeout(2500)
            _kv = _sal()
            ok = (_lista and _kcod is not None
                  and _kv == "Braço para cima:-1,Sentada:-3,Embaralhador automático:-6/5"
                  and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: kit montado por bipe, listado, e vendido tira a receita "
                  f"(lista={_lista}, código={_kcod.group(1) if _kcod else None}, {_kv})")
            # PAINEL (Parte 5, 11/11): a venda sem estoque cai na lista do
            # Renan sozinha, o "comprado" fica gravado, e a busca acha o nome
            # com símbolo como TEXTO.
            # A lista do Renan mora na aba «📈 Painel» desde 17/11 (dono).
            pg.get_by_text("Painel", exact=True).last.click()
            pg.wait_for_timeout(3500)
            _ptxt = pg.inner_text("body")
            _renan = "vendeu sem estoque" in _ptxt
            pg.get_by_role("button", name="marcar comprado").first.click()
            pg.wait_for_timeout(3000)
            _cmp = "✓ comprado" in pg.inner_text("body")
            pg.get_by_text("Estoque cadastrado", exact=True).click()
            pg.wait_for_timeout(3500)
            pg.get_by_placeholder("🔎 nome, código ou bipe").fill("bailarina (p/m) + base")
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2500)
            # A tabela é desenhada em canvas: o texto das células não chega ao
            # inner_text. Conta-se pela legenda que a tela escreve embaixo.
            _achou = _re.search(r"(\d+) produto\(s\) com «bailarina", pg.inner_text("body"))
            # UMA LINHA POR PRODUTO (dono, 17/11): as duas variações da Bailarina
            # viram uma linha só — eram 2.
            ok = _renan and _cmp and _achou is not None and _achou.group(1) == "1"
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: painel põe a venda sem estoque na lista do Renan, "
                  f"grava o comprado e busca o nome com símbolo (renan={_renan}, comprado={_cmp}, "
                  f"busca={_achou.group(1) if _achou else None})")
            # INVENTÁRIO (era a Contagem; dono, 15/12): o mesmo produto
            # bipado 3 vezes conta 3, o CONFIRMAR corrige o estoque NA HORA, e
            # o produto que ninguém contou NÃO muda.
            pg.get_by_text("Inventário", exact=True).click()
            pg.wait_for_timeout(2500)
            for _ in range(3):
                pg.locator(".st-key-est_bipe input").click()
                _bipar(pg, "5901234123457")
                pg.wait_for_timeout(2500)
            _qct = pg.locator(".st-key-est_ct_q input").input_value()
            pg.get_by_role("button", name="CONFIRMAR E PRÓXIMO").click()
            pg.wait_for_timeout(3000)
            _ct = _sal()
            ok = (_qct == "3" and _ct.startswith("Braço para cima:-1,Sentada:-3,Embaralhador automático:3")
                  and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: inventário soma o bipe repetido, corrige na hora e "
                  f"não zera o não contado (bipes={_qct}, {_ct})")
            # CÓDIGO DESCONHECIDO FORA DA ENTRADA (dono, 11/11, pelo iPhone):
            # a Contagem dizia "não está cadastrado" e não oferecia cadastrar.
            # Agora o botão abre o cadastro e, salvo, volta para o Inventário.
            pg.locator(".st-key-est_bipe input").click()
            _bipar(pg, "7908045147038")
            pg.wait_for_timeout(2500)
            pg.get_by_role("button", name="➕ Cadastrar este código").click()
            pg.wait_for_timeout(2500)
            # Widget com default E valor escrito pelo código (13/11): o aviso
            # amarelo empurrava o cadastro e o clique de salvar se perdia.
            _aviso_w = "created with a default value" in pg.inner_text("body")
            pg.get_by_label("Produto", exact=True).fill("Porta 2 Relógio + Jóias (P/M)")
            pg.get_by_label("Custo varejo (R$)").fill("31,50")
            pg.get_by_role("button", name="CADASTRAR E DAR ENTRADA").click()
            pg.wait_for_timeout(3500)
            _txt_d = pg.inner_text("body")
            ok = ("Porta 2 Relógio + Jóias (P/M):0" in _txt_d and "Onde você vai contar" in _txt_d
                  and not _aviso_w and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + "estoque: código desconhecido no Inventário oferece cadastrar "
                  f"e volta para o Inventário (cadastrado={'Porta 2 Relógio + Jóias (P/M):0' in _txt_d}, "
                  f"voltou={'Onde você vai contar' in _txt_d}, aviso_do_widget={_aviso_w})" + ("" if ok else " DEBUG:" + _txt_d[-900:].replace("\n", " | ")))
            # "É O KIT?" NA SAÍDA (dono, 12/11): o produto que também vai em
            # kit sai como UNIDADE na hora; o botão troca pelo kit inteiro, e
            # quem não clica e bipa o próximo deixa a unidade como está.
            pg.get_by_text("Saída", exact=True).click()
            pg.wait_for_timeout(2500)
            # O «Venda» do «Saída para», e não o do seletor do histórico
            # (dono, 11/12: o histórico ganhou [Venda | Full] com o mesmo rótulo).
            pg.locator(".st-key-est_dest").get_by_text("Venda", exact=True).click()
            pg.wait_for_timeout(1500)
            pg.locator(".st-key-est_bipe input").click()
            _bipar(pg, "5901234123457")
            pg.wait_for_timeout(2500)
            _un = _sal()
            _perg = "Era um kit?" in pg.inner_text("body")
            pg.get_by_role("button", name=_re.compile("É o Kit Embaralhador")).click()
            pg.wait_for_timeout(2500)
            _ek = _sal()
            pg.locator(".st-key-est_bipe input").click()
            _bipar(pg, "5901234123457")
            pg.wait_for_timeout(2500)
            _bipar(pg, "2000000000015")
            pg.wait_for_timeout(2500)
            _fica = _sal()
            _sumiu = "Era um kit?" not in pg.inner_text("body")
            ok = (_perg and _un.startswith("Braço para cima:-1,Sentada:-3,Embaralhador automático:2")
                  and _ek.startswith("Braço para cima:-1,Sentada:-4,Embaralhador automático:1")
                  and _fica.startswith("Braço para cima:-2,Sentada:-5,Embaralhador automático:0")
                  and _sumiu and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: a unidade sai na hora, «É o kit?» troca pelo kit, "
                  f"e o próximo bipe deixa a unidade (pergunta={_perg}, {_un} → {_ek} → {_fica}, "
                  f"fechou={_sumiu})")
            # SKU E ATACADO (dono, 12/11): o custo vem da planilha pelo SKU
            # digitado como a equipe digita (minúscula, espaço); o SKU de
            # PACOTE é recusado; a entrada de atacado fica marcada como tal.
            pg.get_by_text("Entrada", exact=True).click()
            pg.wait_for_timeout(2500)
            pg.locator(".st-key-est_bipe input").click()
            _bipar(pg, "7891000100103")
            pg.wait_for_timeout(2500)
            pg.get_by_role("button", name="SIM, CADASTRAR").click()
            pg.wait_for_timeout(2500)
            pg.get_by_label("Produto", exact=True).fill("Caneca (P) + tampa")
            # NA HORA (dono, 12/11): digitou o SKU e apertou Enter, o custo se
            # preenche e a tela diz se achou — antes de salvar.
            pg.get_by_label("SKU (varejo)").fill("XX-404")
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2500)
            _nao_achou = "SKU XX-404 ainda não está" in pg.inner_text("body")
            pg.get_by_label("SKU (varejo)").fill("  ms-3500 ")
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2500)
            _ao_vivo = ("MS-3500 achado na planilha" in pg.inner_text("body")
                        and pg.get_by_label("Custo varejo (R$)").input_value() == "35,00")
            pg.get_by_label("SKU (varejo)").fill("MS-9000")
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2500)
            pg.get_by_role("button", name="CADASTRAR E DAR ENTRADA").click()
            pg.wait_for_timeout(3000)
            _pacote = "pacote de 3" in pg.inner_text("body")
            pg.get_by_label("Produto", exact=True).fill("Caneca (P) + tampa")
            pg.get_by_label("SKU (varejo)").fill("  ms-3500 ")
            # Duas quantidades no lugar do «Esta compra é» (dono, 12/11).
            pg.get_by_label("Qtd atacado").fill("4")
            # Entrada de atacado sem SKU e custo de atacado é recusada (dono,
            # 25/11): a Caneca entra no atacado com os dois preenchidos.
            pg.get_by_label("SKU atacado").fill("MS-3500")
            pg.get_by_label("Custo atacado (R$)").fill("35,00")
            pg.keyboard.press("Tab")
            pg.wait_for_timeout(1500)
            pg.get_by_role("button", name="CADASTRAR E DAR ENTRADA").click()
            pg.wait_for_timeout(3500)
            _btxt = pg.inner_text("body")
            _custo = "Caneca (P) + tampa§35.00§MS-3500" in _btxt
            _org = "Caneca (P) + tampa§atacado§4" in _btxt
            pg.get_by_text("Estoque cadastrado", exact=True).click()
            pg.wait_for_timeout(3500)
            _alerta = _re.search(r"PRODUTOS SEM SKU · (\d+)", pg.inner_text("body"))
            ok = (_pacote and _custo and _org and _alerta is not None and _alerta.group(1) == "1"
                  and _nao_achou and _ao_vivo and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: SKU traz o custo da planilha, pacote é recusado, "
                  f"atacado fica marcado e o Painel lista os sem SKU (na hora: achou={_ao_vivo}, "
                  f"não achou={_nao_achou}, pacote={_pacote}, custo={_custo}, "
                  f"atacado={_org}, sem SKU={_alerta.group(1) if _alerta else None})")
            # SAÍDA MANUAL (dono, 12/11): o produto que saiu sem bipe é lançado
            # depois pelo nome — o pior nome da equipe, com + e ( ) —, sai a
            # quantidade digitada e, passando do estoque, fica NEGATIVO.
            pg.get_by_text("Saída", exact=True).click()
            pg.wait_for_timeout(2500)
            pg.get_by_text("✍️ Saída manual").click()
            pg.wait_for_timeout(800)
            pg.locator(".st-key-est_busca_sai input").fill("caneca (p) + tampa")
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2500)
            pg.locator(".st-key-est_sm_obs input").fill("ML 2000012345678 · saiu em 10/11")
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(1500)
            pg.locator("[class*=st-key-est_sm_q_] input").first.fill("6")
            pg.keyboard.press("Tab")
            pg.wait_for_timeout(1500)
            _antes_m = _sal()
            pg.get_by_role("button", name="Dar saída").first.click()
            pg.wait_for_timeout(2500)
            _depois_m = _sal()
            _btxt = pg.inner_text("body")
            _visto = "saída manual · ML 2000012345678" in _btxt
            ok = ("Caneca (P) + tampa:4" in _antes_m and "Caneca (P) + tampa:-2" in _depois_m
                  and _visto and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: saída manual pelo nome (com + e parênteses) "
                  f"sai a quantidade e deixa negativo, sem travar ({_antes_m} → {_depois_m}, "
                  f"observação na tela={_visto}, recargas={len(navegou) - 1})")
            # A BARRA TAMBÉM PROCURA (dono, 12/11): o SKU digitado como a equipe
            # digita acha o produto, e o clique nele age como o bipe.
            pg.locator(".st-key-est_bipe input").click()
            pg.keyboard.type("  ms-3500 ", delay=8)
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2500)
            # Achados em cartão, com «Escolher» (dono, 25/11): o SKU vem no
            # cartão, e o botão é um por achado.
            _achou_b = (pg.get_by_role("button", name="Escolher").count()
                        if "MS-3500" in pg.inner_text("body") else 0)
            pg.get_by_role("button", name="Escolher").first.click()
            pg.wait_for_timeout(2500)
            _depois_b = _sal()
            pg.locator(".st-key-est_bipe input").click()
            pg.keyboard.type("nada disso existe", delay=8)
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2500)
            _nada = "Nada encontrado com «nada disso existe»" in pg.inner_text("body")
            ok = (_achou_b == 1 and "Caneca (P) + tampa:-3" in _depois_b and _nada and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: a barra procura pelo SKU e o clique age como o "
                  f"bipe; o que não existe é dito (achou={_achou_b}, {_depois_b[-30:]}, nada={_nada})")
            # PRODUTOS SEM EAN (dono, 12/11): a lista acha pela palavra, desenha
            # o código grande, e o código lido da tela sai como um bipe.
            pg.get_by_role("button", name=_re.compile("Produtos sem EAN")).click()
            pg.wait_for_timeout(2000)
            _vazio = "Nenhum produto sem EAN" in pg.inner_text("body")
            pg.get_by_text("Mostrar também os com EAN de fábrica").click()
            pg.wait_for_timeout(1500)
            pg.locator(".st-key-est_sem_ean_busca input").fill("embaralhador")
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2500)
            _lista = pg.inner_text("body")
            _um = "1 de" in _lista and pg.locator("mark").count() >= 1 and pg.locator("svg").count() >= 1
            _antes_e = _sal()
            pg.locator(".st-key-est_bipe input").click()
            _bipar(pg, "5901234123457")
            pg.wait_for_timeout(2500)
            _depois_e = _sal()
            _n0 = int(_re.search(r"Embaralhador automático:(-?\d+)", _antes_e).group(1))
            _n1 = int(_re.search(r"Embaralhador automático:(-?\d+)", _depois_e).group(1))
            ok = _vazio and _um and _n1 == _n0 - 1 and len(navegou) == 1
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: Produtos sem EAN acha pela palavra, desenha o código "
                  f"e o código lido sai como bipe (vazio={_vazio}, achou={_um}, {_n0} → {_n1})")
            # TROCA COM VÁRIOS MODELOS (dono, 26/11): bipa o código de dois
            # modelos, 2 de um e 1 do outro, um ENVIAR só.
            pg.get_by_text("Troca no fornecedor", exact=True).click()
            pg.wait_for_timeout(2500)
            _ta = _sal()
            pg.locator(".st-key-est_bipe input").click()
            _bipar(pg, "7891234567895")
            pg.wait_for_timeout(2500)
            pg.locator("[class*=st-key-est_tr_q_] input").nth(0).fill("2")
            pg.locator("[class*=st-key-est_tr_q_] input").nth(1).fill("1")
            pg.get_by_role("button", name="ENVIAR PARA TROCA").click()
            pg.wait_for_timeout(2500)
            _td = _sal()
            _num = lambda t: {k: int(v.split("/")[0]) for k, v in (x.rsplit(":", 1) for x in t.split(","))}
            _tdif = {k: _num(_td)[k] - _num(_ta)[k] for k in _num(_ta)}
            _tlista = "No fornecedor · 3 peça(s)" in pg.inner_text("body")
            ok = ({k: v for k, v in _tdif.items() if v} == {"Braço para cima": -2, "Sentada": -1}
                  and _tlista and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: troca com vários modelos e quantidades num envio só "
                  f"({_tdif}, lista={_tlista}, recargas={len(navegou) - 1})")
            # BIPES RÁPIDOS NÃO SE PERDEM (Triagem, 25/12). Medido no Chromium
            # com o código de antes: bipe que chegava com a passada do
            # anterior rodando, ou com a barra mudando de lugar (o aviso
            # aparecendo em cima), sumia — 6 de 10 gravados. 20 bipes a 4 por
            # segundo têm de dar 20 saídas, nem 19 nem 21 (12 passavam por sorte
            # com o defeito de volta, na máquina carregada da mutação). E o tempo do Enter
            # até a tela pronta para o próximo, medido.
            # Por ÚLTIMO no Estoque: 13 saídas mudam o saldo que os de cima conferem.
            pg.get_by_text("Saída", exact=True).click()
            pg.wait_for_timeout(2500)
            pg.get_by_role("button", name=_re.compile(r"Venda$")).first.click()
            pg.wait_for_timeout(2000)
            _emb = lambda: int(_re.search(r"Embaralhador automático:(-?\d+)", _sal()).group(1))
            _e0 = _emb()
            # SEM AVISO NA TELA ao começar (a troca de destino o apagou): o
            # 1º bipe faz o aviso aparecer em cima da barra — é nessa troca
            # de lugar que o 2º se perdia.
            pg.locator(".st-key-est_bipe input").click()
            _lento = os.path.join(pasta, "lento")
            open(_lento, "w").close()
            try:
                # A RAJADA NUMA TAREFA SÓ DA PÁGINA (26/12): o leitor USB entrega
                # as 13 teclas juntas. O `keyboard.type` espera cada tecla ser
                # processada e, com a máquina carregada (a mutação), espaçava
                # as teclas além de 60 ms — a escuta cortava o código, e o
                # código BOM perdia 2 de 20. Aqui, ninguém espaça nada.
                for _k in range(20):
                    _bipar(pg, "5901234123457")
                    pg.wait_for_timeout(250)
                _ate(pg, f"/Embaralhador automático:{_e0 - 20}[^0-9]/.test(document.body.innerText)", 45000)
                pg.wait_for_timeout(3000)
            finally:
                os.remove(_lento)
            _e12 = _emb()
            _t_b = time.time()
            _bipar(pg, "5901234123457")
            _ate(pg, f"/Embaralhador automático:{_e12 - 1}[^0-9]/.test(document.body.innerText)", 15000)
            _ms_b = round((time.time() - _t_b) * 1000)
            pg.wait_for_timeout(1500)
            _e1 = _emb()
            ok = _e0 - _e12 == 20 and _e12 - _e1 == 1 and _ms_b < 1500 and len(navegou) == 1
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: 20 bipes a 4/s viram 20 saídas, nenhum perdido "
                  f"({_e0 - _e12} de 20; Enter→saldo novo na tela {_ms_b} ms; recargas={len(navegou) - 1})")
            # O CURSOR VOLTA SOZINHO (dono, 25/12: «não tá ficando pronto para
            # bipar o próximo, tenho que clicar na linha de novo»): 10 bipes
            # sem clique nenhum, com o cartão do bipe aberto e a pergunta do
            # kit na tela, e depois de cada um o cursor está na barra.
            _foco_ok, _e_f0 = [], _emb()
            for _k in range(10):
                _antes_f = _emb()
                _bipar(pg, "5901234123457")
                _ate(pg, f"/Embaralhador automático:{_antes_f - 1}[^0-9]/.test(document.body.innerText)", 15000)
                pg.wait_for_timeout(900)
                _foco_ok.append(pg.evaluate(
                    "document.activeElement === document.querySelector('.st-key-est_bipe input')"))
            _e_f1 = _emb()
            ok = all(_foco_ok) and _e_f0 - _e_f1 == 10 and len(navegou) == 1
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: 10 bipes sem clique = 10 saídas, e o cursor na barra "
                  f"depois de cada um ({_e_f0 - _e_f1} saídas, foco={sum(_foco_ok)}/10, recargas={len(navegou) - 1})")
            # BIPE E LOGO UM CLIQUE EM OUTRO MODO (Testador, 25/12: em menos de
            # 0,8 s o bipe se perdia; dono: «clico em Estoque cadastrado, vai,
            # pensa, volta para a tela de antes»). O bipe grava, e o modo
            # novo fica — conferido 3 s depois.
            _e_m0 = _emb()
            _bipar(pg, "5901234123457")
            pg.wait_for_timeout(100)
            pg.get_by_text("Estoque cadastrado", exact=True).click()
            pg.wait_for_timeout(3000)
            _modo_m = pg.evaluate("""() => { const b = [...document.querySelectorAll('button[kind*="segmented_controlActive"], button[aria-checked="true"], [data-testid*="stBaseButton-segmented_controlActive"]')];
                                             return b.map(x => x.innerText).join('|'); }""")
            pg.wait_for_timeout(3000)
            _modo_m2 = pg.evaluate("""() => { const b = [...document.querySelectorAll('button[kind*="segmented_controlActive"], button[aria-checked="true"], [data-testid*="stBaseButton-segmented_controlActive"]')];
                                              return b.map(x => x.innerText).join('|'); }""")
            _e_m1 = _emb()
            ok = (_e_m0 - _e_m1 == 1 and "Estoque cadastrado" in _modo_m and "Estoque cadastrado" in _modo_m2
                  and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: bipe e clique em outro modo 0,1 s depois — o bipe grava "
                  f"e o modo fica ({_e_m0 - _e_m1} saída, modo={_modo_m!r}→{_modo_m2!r}, recargas={len(navegou) - 1})")
            # CAMPO DE CÓDIGO FICA COM O BIPE (Testador, 25/12): no Inventário,
            # bipar em «Incluir outro código de barras» mandava o código à
            # barra, fechava o quadro e CONFIRMAVA a contagem do anterior.
            pg.get_by_text("Inventário", exact=True).click()
            pg.wait_for_timeout(2500)
            for _ in range(2):
                pg.locator(".st-key-est_bipe input").click()
                _bipar(pg, "5901234123457")
                pg.wait_for_timeout(2500)
            _s_ce = _sal()
            pg.get_by_text("✎ Editar este produto").click()
            pg.wait_for_timeout(2500)
            pg.get_by_text("🔢 Códigos de barras", exact=False).first.click()
            pg.wait_for_timeout(1500)
            _campo_ce = pg.get_by_label("Incluir outro código de barras").first
            _campo_ce.click()
            pg.keyboard.type("7891234567895", delay=4)
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(3000)
            _v_ce = _campo_ce.input_value() if _campo_ce.count() else None
            _q_ce = pg.locator(".st-key-est_ct_q input").input_value()
            ok = (_v_ce == "7891234567895" and _campo_ce.is_visible() and _sal() == _s_ce
                  and _q_ce == "2" and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: bipe no campo «Incluir outro código» fica no campo, o "
                  f"quadro não fecha e nada é contado (campo={_v_ce}, contando={_q_ce}, "
                  f"saldo igual={_sal() == _s_ce}, recargas={len(navegou) - 1})")
            pg.get_by_text("✎ Editar este produto").click()
            pg.wait_for_timeout(2000)
            # CLICAR NO MODO JÁ MARCADO (Testador, 25/12): o seletor desmarcava,
            # a tela caía na Entrada sem nada aceso e o próximo bipe virava
            # ENTRADA. Continua marcado, e a tela é a mesma.
            pg.get_by_text("Inventário", exact=True).click()
            pg.wait_for_timeout(2500)
            _ativo_sel = lambda: pg.evaluate(
                "() => [...document.querySelectorAll('.st-key-est_modo [data-testid$=\"segmented_controlActive\"]')]"
                ".map(x => x.innerText).join('|')")
            _sel_ok = "Inventário" in _ativo_sel() and "inventariando hoje" in pg.inner_text("body")
            ok = _sel_ok and len(navegou) == 1
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"estoque: clicar no modo já marcado não desmarca nem troca de "
                  f"tela (ativo={_ativo_sel()!r}, recargas={len(navegou) - 1})")
            # ── ENVIOS DO DIA (dono, 25/12): a sub-aba e o botão de imprimir ─
            # A ordem de separação se imprime DENTRO da folha (window.print):
            # mede-se que o clique imprime e que nada recarrega o Studio.
            pg.get_by_text("Envios", exact=True).first.click()
            _ate(pg, "document.body.innerText.includes('Total a enviar')", 20000)
            _b = pg.inner_text("body")
            ok = ("Total a enviar: 2 pedidos · 5 un." in _b and "canal não reconhecido: Entrega Diária" in _b
                  and "⚡ Flex: 1 pedido · 3 un." in _b and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"envios: a sub-aba abre com os cartões e o canal não "
                  f"reconhecido à vista (recargas={len(navegou) - 1})")
            pg.get_by_role("button", name="🖨 Gerar ordem de separação").click()
            _fr = None
            for _ in range(40):
                pg.wait_for_timeout(500)
                _fr = next((f for f in pg.frames if "ORDEM DE SEPARAÇÃO" in (f.content() if f != pg.main_frame
                                                                             else "")), None)
                if _fr:
                    break
            _fol = _fr.inner_text("body") if _fr else ""
            ok = (_fr is not None and "ORDEM DE SEPARAÇÃO — ML" in _fol and "Porta 2 Relógio + Jóias" in _fol
                  and _fol.index("ORDEM DE SEPARAÇÃO — ML") < _fol.index("ORDEM DE SEPARAÇÃO — SHOPEE")
                  and _fr.locator("a").count() == 0 and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"envios: «Gerar ordem» abre a folha (ML antes da Shopee, nome "
                  f"real, sem link) sem recarregar (folha={_fr is not None}, recargas={len(navegou) - 1})")
            _imp = False
            if _fr:
                # Embrulhado numa função que devolve `true`: expressão que termina
                # numa função o Playwright CHAMA — e contaria uma impressão a mais.
                _fr.evaluate("(() => { window.__imprimiu = 0; "
                             "window.print = () => { window.__imprimiu += 1 }; return true })()")
                _fr.get_by_role("button", name="🖨 Imprimir").click()
                pg.wait_for_timeout(800)
                _imp = _fr.evaluate("window.__imprimiu") == 1
            ok = _imp and len(navegou) == 1
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"envios: o botão 🖨 Imprimir IMPRIME a folha e não navega "
                  f"(imprimiu={_imp}, recargas={len(navegou) - 1})")
            pg.get_by_role("button", name="🔄 Atualizar").click()
            pg.wait_for_timeout(3000)
            pg.get_by_text("⚡ Flex", exact=True).first.click()
            pg.wait_for_timeout(2500)
            _b = pg.inner_text("body")
            ok = "Atualizado às" in _b and len(navegou) == 1 and "Session State" not in _b
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"envios: Atualizar e o filtro Flex não recarregam a página "
                  f"nem dão aviso amarelo (recargas={len(navegou) - 1})")
            # ── DEMANDAS: A SETA ▸ E O «VER TODOS» ABREM, E NÃO NAVEGAM (28/12)
            #
            # São <details>: quem abre é o navegador, sem passada do
            # Streamlit. Mede-se o EFEITO (o conteúdo aparece) e o custo
            # (nenhuma passada nova, nenhuma recarga) — não a presença.
            pg.get_by_text("Demandas", exact=True).first.click()
            _ate(pg, "document.body.innerText.includes('DEM_PASSADAS=')", 15000)
            pg.wait_for_timeout(1500)
            _dp = lambda: _re.search(r"DEM_PASSADAS=(\d+)", pg.inner_text("body")).group(1)
            _dp0 = _dp()
            _lin = pg.locator("details.dem-linha").first
            _prev_antes = _lin.get_by_text("Previsão de conclusão:").is_visible()
            _lin.locator("summary").click()
            pg.wait_for_timeout(1200)
            _prev = _lin.get_by_text("Previsão de conclusão:").is_visible()
            _falta = _lin.get_by_text("Seu ok no layout").is_visible()
            _seta = _lin.locator(".dem-seta").evaluate("e => getComputedStyle(e).transform")
            pg.get_by_text("Ver todos (21)").click()
            pg.wait_for_timeout(1200)
            _todos = pg.get_by_text("Tarefa 17 🙂 + (17)").is_visible()
            _dp1 = _dp()
            ok = (not _prev_antes and _prev and _falta and _seta not in ("none", "")
                  and _todos and _dp1 == _dp0 and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"demandas: a seta abre a previsão e «O que falta», "
                  f"«Ver todos» abre os 21, sem passada nova e sem recarga (fechada antes={not _prev_antes}, "
                  f"abriu={_prev}, falta={_falta}, seta={_seta}, todos={_todos}, passadas {_dp0}→{_dp1}, "
                  f"recargas={len(navegou) - 1})")
            pg.locator(".st-key-dem_f_area").click()
            pg.wait_for_timeout(500)
            pg.get_by_role("option", name="Operacional (Gestão) 3").click()
            pg.wait_for_timeout(2500)
            _ln = pg.locator("details.dem-linha").count()
            _b = pg.inner_text("body")
            ok = _ln == 1 and "Saída↔Entrada" in _b and len(navegou) == 1 and "Session State" not in _b
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"demandas: o filtro por área com «( )» no nome deixa 1 "
                  f"linha, sem recarga nem aviso amarelo (linhas={_ln}, recargas={len(navegou) - 1})")
            # SAIR DE DEMANDAS TROCA A TELA (dono, 29/12, Processo #): com
            # Demandas aberta, o clique em Operacional trocou no servidor e o
            # navegador continuou mostrando Demandas. Aqui se sai dela pelo
            # seletor e se exige que ela SUMA da tela, sem recarga.
            pg.get_by_text("Painel", exact=True).first.click()
            _ate(pg, "!document.body.innerText.includes('DEM_PASSADAS=')", 15000)
            pg.wait_for_timeout(1500)
            _b = pg.inner_text("body")
            ok = ("DEM_PASSADAS=" not in _b and "Em desenvolvimento" not in _b
                  and "Parado com você" not in _b and len(navegou) == 1)
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"demandas: sair dela para outra aba troca a tela "
                  f"no navegador, sem recarga (sumiu={'DEM_PASSADAS=' not in _b}, "
                  f"recargas={len(navegou) - 1})")
            # ── 🏷️ PROMOÇÕES: O SELETOR TROCA A PLATAFORMA SEM RECARREGAR (30/12)
            #
            # Mede-se o EFEITO: clicar Shopee desenha as promoções da Shopee
            # (e não as do ML), voltar desenha o ML, clicar na plataforma já
            # escolhida não apaga a tela — e nada recarrega.
            pg.get_by_text("Promoções", exact=True).first.click()
            _ate(pg, "document.body.innerText.includes('Promoções — Mercado Livre')", 45000)   # 1ª abertura da aba: sob carga (4 cópias do @), 15 s não bastava (31/12)
            _ml0 = "Promoções — Mercado Livre" in pg.inner_text("body")
            _seg = lambda n: pg.locator(".st-key-promo_plat button").filter(has_text=n).first
            _seg("Shopee").click()
            # Espera a passada TERMINAR (o resto do ML, marcado velho, sai no
            # fim dela): sob carga, o título novo chega antes de o velho sair.
            _ate(pg, "document.body.innerText.includes('Promoções — Shopee')"
                     " && !document.body.innerText.includes('Promoções — Mercado Livre')", 45000)
            _b = pg.inner_text("body")
            _shp = ("Promoções — Shopee" in _b and "Ler as promoções das duas lojas" in _b
                    and "Promoções — Mercado Livre" not in _b)
            _seg("Shopee").click()
            pg.wait_for_timeout(2000)
            # Sob carga a passada do 2º clique ainda pode estar no meio: espera
            # o título voltar (apagar de vez continua reprovando) (31/12).
            _ate(pg, "document.body.innerText.includes('Promoções — Shopee')", 15000)
            _b = pg.inner_text("body")
            _fica = "Promoções — Shopee" in _b and "Session State" not in _b
            _seg("Mercado Livre").click()
            _ate(pg, "document.body.innerText.includes('Promoções — Mercado Livre')"
                     " && !document.body.innerText.includes('Promoções — Shopee')", 45000)
            _volta = "Promoções — Shopee" not in pg.inner_text("body")
            ok = _ml0 and _shp and _fica and _volta and len(navegou) == 1
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"promoções: o seletor troca Mercado Livre ↔ Shopee, "
                  f"clicar na já escolhida não apaga, e nada recarrega (ML={_ml0}, Shopee={_shp}, "
                  f"fica={_fica}, volta={_volta}, recargas={len(navegou) - 1})")
            # Volta às Demandas para medir a troca a partir de uma tela cheia.
            pg.get_by_text("Demandas", exact=True).first.click()
            _ate(pg, "document.body.innerText.includes('DEM_PASSADAS=')", 15000)
            pg.wait_for_timeout(1500)
            # ── O RESTO DA TELA ANTERIOR SOME NA TROCA (dono, 30/12) ─────
            #
            # Das Demandas (21 linhas) para uma tela de 4 s: no meio da troca,
            # nenhuma linha das Demandas pode estar visível — e a tela nova,
            # sim. Depois, um clique na MESMA tela não esconde nada.
            _vis = lambda js: pg.evaluate(js)
            _JS_DEM = ("[...document.querySelectorAll('details.dem-linha')]"
                       ".filter(e => e.offsetParent !== null).length")
            _dem0 = _vis(_JS_DEM)
            pg.get_by_text("Lenta", exact=True).first.click()
            _ate(pg, "document.body.innerText.includes('TOPO_LENTA')", 15000)
            pg.wait_for_timeout(800)
            _dem_meio = _vis(_JS_DEM)
            _fim_meio = "FIM_LENTA" in pg.inner_text("body")
            _ate(pg, "document.body.innerText.includes('FIM_LENTA')", 15000)
            ok = _dem0 > 0 and _dem_meio == 0 and not _fim_meio and len(navegou) == 1
            falhas += not ok
            print(("ok    " if ok else "FALHA ") + f"troca de tela: o resto da tela anterior some no meio da "
                  f"troca (Demandas visíveis antes={_dem0}, no meio={_dem_meio}, a nova ainda carregando="
                  f"{not _fim_meio}, recargas={len(navegou) - 1})")
            # ── A RECARGA VOLTA PARA A MESMA TELA (dono, 15/12) ──────────
            #
            # O caminho do print dele: estava em Gestão > Operacional >
            # Excluir, recarregou e caiu em outra seção — porque a URL
            # guardava a SEÇÃO de uma visita anterior. Aqui se navega os três
            # níveis, recarrega de verdade, e se exige a MESMA tela.
            def _onde():
                return (pg.inner_text("body").split("ONDE=")[1]
                        .split("\n")[0].strip())

            pg.goto(f"http://127.0.0.1:{porta}/?nav=1")
            pg.wait_for_timeout(2500)
            pg.get_by_text("Indicadores", exact=True).first.click()
            pg.wait_for_timeout(1200)
            pg.get_by_text("Gestao", exact=True).first.click()
            pg.wait_for_timeout(1200)
            pg.get_by_text("Operacional", exact=True).first.click()
            pg.wait_for_timeout(1200)
            pg.get_by_text("Excluir", exact=True).first.click()
            pg.wait_for_timeout(1200)
            _antes = _onde()
            _url_antes = pg.url
            pg.reload()
            pg.wait_for_timeout(3000)
            _depois = _onde()
            ok = _antes == "Gestao>Operacional>Excluir" and _depois == _antes
            falhas += not ok
            print(("ok    " if ok else "FALHA ")
                  + f"navegação: recarregar volta para a MESMA tela "
                    f"(antes={_antes}, depois={_depois})")
            # E A URL CARREGA OS TRÊS NÍVEIS: sem isso a recarga acerta por
            # sorte, pelo `session_state` que ainda não morreu.
            ok = all(f"{_k}={_v}" in _url_antes for _k, _v in
                     (("secao_t", "Gestao"), ("aba_t", "Operacional"),
                      ("sub_t", "Excluir")))
            falhas += not ok
            print(("ok    " if ok else "FALHA ")
                  + f"navegação: seção, aba e sub-aba estão todas na URL "
                    f"({_url_antes.split('?')[-1][:90]})")
            nav.close()
    except Exception as e:
        falhas += 1
        print(f"FALHA o navegador não completou o teste: {type(e).__name__}: {str(e)[:200]}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        shutil.rmtree(pasta, ignore_errors=True)
    print(f"\nfalhas: {falhas}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
