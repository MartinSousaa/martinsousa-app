"""checar_jornadas.py — a ROTINA da equipe, num navegador de verdade (25/12).

POR QUE EXISTE
--------------
Dono, 25/12, depois de achar no uso três defeitos do bipe no Estoque: «Tem
como mapear esses tipos de problema no sistema antes deles acontecerem?».

Os outros verificadores medem a tela desenhada (`checar_tela`) e o clique
isolado (`checar_navegador`) — e o `checar_navegador` CLICA NA BARRA antes de
cada bipe e espera 2,5 s, que é exatamente o que a equipe NÃO faz. Nenhum
percorria a rotina do jeito que ela trabalha: o leitor digitando a < 40 ms
por tecla, um bipe atrás do outro, trocar de modo no meio, campo aberto. É a
Forma 11 (o duplo não vê o navegador) aplicada à JORNADA.

O QUE MEDE, A CADA PASSO
------------------------
  (a) tempo até a tela aceitar a próxima ação (a passada acabou E o cursor
      está onde o próximo bipe precisa dele);
  (b) onde está o foco;
  (c) se o modo/tela continua onde a pessoa deixou;
  (d) zero recargas de página;
  (e) quantas gravações saíram (bipe = 1, nem 0 nem 2).

O dado tem o TAMANHO DA PRODUÇÃO (689 produtos e ~5 mil movimentos na
leitura de 25/12): tela rápida com 3 produtos e lenta com 700 é a lentidão
que só aparece no uso. Só a planilha e o Drive são trocados.

Sem Chromium ou Playwright, ele diz PULADO em voz alta — e não finge verde.
"""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.abspath(__file__))
CHROMIUM = "/opt/pw-browsers/chromium"
# Os limites da Triagem (25/12): entre um bipe e o próximo, a tela aceita em
# menos de meio segundo, contado do Enter (`tempo_do_bipe`). Medido pela MEDIANA dos bipes da jornada, e o pior
# com folga de 3×: uma passada lenta isolada (o coletor de lixo, a máquina
# carregada pela mutação) não é a rotina; dez lentas são.
LIMITE_BIPE_S = 0.5
FOLGA_PIOR = 3.0
N_PRODUTOS = 689
N_MOVIMENTOS = 5000
N_BIPES = 10
N_ANUNCIOS = 12327
LAT_GRAVA = 0.9     # s por gravação na planilha (Testador, 25/12)
LAT_LEITURA = 0.9   # s por leitura fresca (carregar_agora); a em cache não espera
N_ENVIOS = 400     # pedidos a enviar de UM canal num dia cheio (x2: ML e Shopee)
NOME_REAL = "Porta 2 Relógio + Jóias"

APP = r'''
import sys, random
sys.path.insert(0, {raiz!r})
import streamlit as st
import os as _os, time as _t
_TELA = str(st.query_params.get("tela", "estoque"))
def _num(chave, env, padrao):
    try:
        return float(st.query_params.get(chave, _os.environ.get(env, padrao)) or 0)
    except ValueError:
        return float(padrao)
_LAT_G = _num("latg", "JN_LAT_GRAVA", {lat_g!r})
_LAT_L = _num("latl", "JN_LAT_LEITURA", {lat_l!r})
if _TELA == "estoque":
    import estoque as _E, estoque_tela as _ET, auth as _au

    @st.cache_resource
    def _base():
        """O estoque do tamanho da produção, montado UMA vez por processo."""
        rnd = random.Random(25)
        def ean(i):
            corpo = f"789{{i:09d}}"
            s = sum(int(c) * (3 if k % 2 else 1) for k, c in enumerate(corpo))
            return corpo + str((10 - s % 10) % 10)
        p = []
        for i in range({n_prod}):
            nome = {nome!r} if i == 0 else f"Produto {{i}} (P/M) + base"
            p += _E.linhas_de_produto(ean(i), f"F{{i}}", nome, 10 + i % 50, [("", "")], "t",
                                      "01/12/2026 10:00", sku=f"MS-{{1000 + i}}")
        m = []
        for k in range({n_mov}):
            m += _E.linhas_de_entrada([(p[k % len(p)], 1 + rnd.randint(0, 5))], "t", "02/12/2026 10:00")
        return p, m, [ean(i) for i in range({n_prod})]

    @st.cache_resource
    def _plan():
        """A aba de movimentos FALSA, uma por processo (o gravador da fila é
        uma thread do processo). Não lê st.session_state: recebe o `db`."""
        class _Aba:
            col_count = len(_E.COL_MOV)
            def __init__(s):
                s.db, s.falhar_uma, s.chamadas = None, False, 0
            def worksheet(s, nome):
                if nome == _E.ABA_CONTADOS:
                    return _AbaCt(s)
                if nome != _E.ABA_MOV:
                    raise RuntimeError(f"jornada: a aba «{{nome}}» não tem duplo — só movimentos e contados")
                return s
            def add_worksheet(s, **k):
                raise RuntimeError("jornada: a fila tentou criar aba")
            def row_values(s, i):
                return list(_E.COL_MOV)
            def add_cols(s, n):
                pass
            def update(s, **k):
                pass
            def col_values(s, i):
                c = _E.COL_MOV[i - 1]
                return [c] + [str(x.get(c, "")) for x in list(s.db["m"]) + list(s.db.get("plan") or [])]
            def append_rows(s, valores, **k):
                s.chamadas += 1
                _t.sleep(_num("latf", "JN_LAT_FILA", 1.0))
                novas = _E.linhas_para_dicts([list(_E.COL_MOV)] + valores, _E.COL_MOV)
                s.db.setdefault("plan", []).extend(novas)
                s.db["plan_envios"] = s.db.get("plan_envios", 0) + 1
                _dono = s.falhar_uma
                if _dono and {{str(x.get("id")) for x in novas}} & set(_dono.get("ids_fila") or ()):
                    s.falhar_uma = False
                    raise TimeoutError("jornada: a planilha gravou e a resposta não voltou")
        class _AbaCt:
            """A aba dos CONTADOS (31/12), lenta como a dos movimentos: o
            Inventário grava o contado pela fila, e a jornada mede a rajada
            com a planilha lenta nas DUAS abas."""
            def __init__(s, pai):
                s.pai, s.col_count = pai, len(_E.COL_CONTADOS)
            def row_values(s, i):
                return list(_E.COL_CONTADOS)
            def add_cols(s, n):
                pass
            def update(s, **k):
                pass
            def col_values(s, i):
                c = _E.COL_CONTADOS[i - 1]
                return [c] + [str(x.get(c, "")) for x in s.pai.db["ct"]]
            def append_rows(s, valores, **k):
                _t.sleep(_num("latf", "JN_LAT_FILA", 1.0))
                s.pai.db["ct"].extend(_E.linhas_para_dicts([list(_E.COL_CONTADOS)] + valores, _E.COL_CONTADOS))
        return _Aba()

    _p0, _m0, _eans = _base()
    if "jn_db" not in st.session_state:
        # UMA PLANILHA POR SESSÃO, e o registro do processo junto: o
        # `_ANEXADAS` é de processo (em produção há uma planilha só); aqui,
        # o que a jornada anterior gravou não pode aparecer na seguinte.
        with _E._TRAVA_ANEXO:
            _E._ANEXADAS.clear()
    _db = st.session_state.setdefault("jn_db", {{"p": [dict(x) for x in _p0], "m": list(_m0), "c": [],
                                                "ct": [], "cg": [], "grav": 0}})
    # A LENTIDÃO DA PRODUÇÃO É PADRÃO (Triagem, 25/12: «simular a latência no
    # duplo da planilha deve ser padrão das jornadas»), no modelo de produção:
    #   · `carregar()` em cache (2 min, `estoque.py:1592`) não espera nada;
    #   · `carregar_agora()` joga o cache fora e lê de verdade: LAT_LEITURA;
    #   · cada gravação vai à rede: LAT_GRAVA (0,9 s, a medida do Testador).
    # `?latg=` e `?latl=` trocam por sessão; o total esperado fica em JN_REDE,
    # para o tempo da tela poder ser medido FORA da rede.
    def _rede(seg):
        if seg:
            _db["rede"] = _db.get("rede", 0.0) + seg
            _t.sleep(seg)
    def _grav(nome=""):
        _rede(_LAT_G)
        _db["grav"] += 1
        _db.setdefault("gn", []).append(nome)
    # A FILA DE VERDADE (Testador, 26/12): a Saída grava pelo `enfileirar`
    # REAL — thread, arquivo em disco (FILA_ESTOQUE_DIR, por processo),
    # reenvio. Só a planilha é falsa: `_PLAN` é a aba de movimentos, lenta
    # (JN_LAT_FILA, 1,0 s por gravação) e, com `?falha=timeout`, grava e
    # lança o timeout uma vez (o Google escreveu e a resposta não voltou).
    # O que a planilha TEM é `_db["m"]` (as gravações síncronas) + `_db["plan"]`
    # (o que a fila mandou).
    _PLAN = _plan()
    _PLAN.db = _db
    if st.query_params.get("falha") == "timeout" and not _db.get("falha_armada"):
        # A falha é DESTA sessão: só a gravação de um id que ela pôs na fila
        # a consome — sobra de fila de outra jornada não a gasta por acaso.
        _db["falha_armada"] = True
        _PLAN.falhar_uma = _db
    import sheets as _sh_jn
    _sh_jn.planilha = lambda *a, **k: _PLAN

    def _na_planilha():
        return list(_db["m"]) + list(_db.get("plan") or [])
    def _carregar():
        """A leitura como em produção: uma FOTO da planilha (o cache de 2 min,
        `estoque.py:1592`) somada pelo `_carregar_somado` de verdade — o que
        este processo gravou e o que ainda está na fila. Duplo que lesse a
        planilha viva a cada passada esconderia o defeito da fila (Forma 7)."""
        _db["leit"] = _db.get("leit", 0) + 1
        if "foto" not in _db:
            _db["foto"] = (_t.time(), (_db["p"], _na_planilha(), _db["c"]))
        return _E._carregar_somado(_db["foto"])
    _carregar.clear = lambda: _db.pop("foto", None)
    def _carregar_agora():
        _rede(_LAT_L)
        _db.pop("foto", None)
        return _carregar()
    _E.carregar_agora = _carregar_agora
    _E.carregar = _carregar
    _E.gravar_produtos = lambda l: _db["p"].extend(l) or _grav("gravar_produtos")
    def _gravar_mov(l):
        # como o `_anexar` real: a linha entra na planilha E no registro do
        # processo, para a foto em cache a enxergar (`com_anexadas`)
        _norm = _E._normalizar_mov(l)
        _db["m"].extend(_norm)
        _E._registrar_anexadas(_E.ABA_MOV, list(_E.COL_MOV), _E.COL_MOV,
                               [[str(x.get(c, "")) for c in _E.COL_MOV] for x in _norm], _t.time())
        _grav("gravar_movimentos")
    _E.gravar_movimentos = _gravar_mov
    # A FILA DA SAÍDA: o `enfileirar` é o DE VERDADE (volta na hora; a ida à
    # rede é a thread dele, contra o `_PLAN`). O espião só conta o pedido da
    # tela — a jornada mede «6 bipes, 6 baixas pedidas», e o que a planilha
    # recebeu ela lê em JN_PLAN/JN_LINHAS.
    if not hasattr(_E, "_ENF_JN"):
        _E._ENF_JN = _E.enfileirar_movimentos
    def _enfileirar(l):
        _db.setdefault("ids_fila", set()).update(str(x.get("id")) for x in l)
        _db["grav"] += 1
        _db.setdefault("gn", []).append("enfileirar_movimentos")
        return _E._ENF_JN(l)
    _E.enfileirar_movimentos = _enfileirar
    _E.gravar_codigo = lambda l: _db["c"].append(l) or _grav("gravar_codigo")
    _E.atualizar_produtos = lambda mp: [x.update(mp.get(x["id"], {{}})) for x in _db["p"]] and _grav("atualizar_produtos")
    _E.atualizar_codigos = lambda mp: _grav("atualizar_codigos")
    _E.salvar_foto = lambda d, n: ("", None)
    _E.compras = lambda: []
    _E.trocas = _E.trocas_agora = lambda: []
    _E.gravar_trocas = lambda l: _grav("gravar_trocas")
    # O contado da fila já aparece (31/12), como no `estoque.contagem` de verdade.
    _E.contagem = lambda: (list(_db["cg"]), _E.com_pendentes_de(_E.ABA_CONTADOS, list(_db["ct"])))
    if not hasattr(_E, "_ENF_CT_JN"):
        _E._ENF_CT_JN = _E.enfileirar_contado
    def _enfileirar_ct(*a):
        _db["grav"] += 1
        _db.setdefault("gn", []).append("enfileirar_contado")
        return _E._ENF_CT_JN(*a)
    _E.enfileirar_contado = _enfileirar_ct
    _E.abrir_contagem = lambda q, w: _db["cg"].append({{"id": "C1", "aberta_em": w, "aberta_por": q,
                                                       "fechada_em": ""}}) or "C1"
    _E.gravar_contado = lambda c, pid, qt, onde, q, w: _db["ct"].append(
        {{"contagem": c, "produto_id": pid, "qtd": str(qt), "onde": onde, "quem": q}}) or _grav("gravar_contado")
    _E.fechar_contagem = lambda c, q, w: _grav("fechar_contagem")
    _E.skus = lambda: []
    _E.skus.clear = lambda: None
    _E.gravar_sku = lambda l: _grav("gravar_sku")
    _E.tabela_de_sku_da_planilha = lambda: ({{}}, "")
    _au.eh_gestor = lambda u: True
    _ET.pagina("t")

if _TELA == "extratos":
    import checar_jornadas as _CJ, sheets as _sh, auth as _au
    def _pl():
        # UMA PLANILHA POR SESSÃO: a jornada repetida não pode achar os nomes
        # que a primeira já classificou.
        if "jn_pl" not in st.session_state:
            # O cache das leituras (favorecidos, lançamentos) é do PROCESSO:
            # sem limpar, a sessão nova herdaria o que a outra classificou.
            st.cache_data.clear()
            st.session_state["jn_pl"] = _CJ.Planilha()
        return st.session_state["jn_pl"]
    _sh.planilha = lambda *a, **k: _pl()
    _sh.cliente = lambda *a, **k: None
    _au.eh_dono = lambda u: True
    _au.eh_gestor = lambda u: True
    import extratos_tela as _ext
    _CJ._ESCRITAS["lat"] = _LAT_G
    st.session_state["jn_db"] = {{"grav": _CJ._ESCRITAS["n"], "leit": 0, "rede": _CJ._ESCRITAS.get("rede", 0.0)}}
    _ext.pagina("leo")
    st.session_state["jn_db"] = {{"grav": _CJ._ESCRITAS["n"], "leit": 0, "rede": _CJ._ESCRITAS.get("rede", 0.0)}}
    # Onde o pior nome real foi parar: a fila é um canvas, o texto dela não
    # está na página — então quem diz é a planilha.
    _nm = {nome!r}.upper()
    st.markdown("JN_NOME=" + ",".join(sorted(a.title for a in _pl().abas.values()
                if any(_nm in str(c) for r in a.linhas for c in r))) + ";")

if _TELA == "envios":
    # A LEITURA PRONTA, do tamanho de um dia cheio, montada pela CADEIA REAL
    # (`ml_a_enviar` / `shopee_a_enviar`) com a forma dos pedidos da API — o
    # mesmo molde do auto-teste da tela. Nada vai ao ML, à Shopee nem ao Bling.
    import envios_do_dia as _EV, envios_do_dia_tela as _EVT
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    @st.cache_resource
    def _leitura():
        ag = _dt.now(_tz(_td(hours=-3)))
        peds, envs, shp = [], {{}}, []
        for k in range({n_env}):
            tit = {nome!r} if k % 9 == 0 else f"Caixa relógio {{k % 120}} (P/M) + base"
            peds.append({{"id": k, "status": "paid", "tags": [], "shipping": {{"id": 10000 + k}},
                         "order_items": [{{"quantity": 1 + k % 3, "item": {{"id": f"MLB{{k}}", "title": tit,
                                                                           "seller_sku": f"MS-{{k % 120}}"}}}}]}})
            envs[str(10000 + k)] = {{"status": "ready_to_ship",
                                     "logistic_type": "self_service" if k % 2 else "cross_docking"}}
            shp.append({{"order_sn": f"S{{k}}", "order_status": "READY_TO_SHIP",
                        "shipping_carrier": "Shopee Entrega Direta" if k % 2 else "SPX",
                        "ship_by_date": int(ag.timestamp()),
                        "item_list": [{{"item_name": tit, "model_sku": f"MS-{{k % 120}}",
                                        "model_quantity_purchased": 1}}]}})
        ml, _ = _EV.ml_a_enviar("ml1", peds, envs, ag.date(), ag.tzinfo)
        sh, _ = _EV.shopee_a_enviar("shp1", shp, ag.date(), ag.tzinfo)
        cad = {{f"MS-{{i}}": {{"nome": ({nome!r} if i == 0 else f"Caixa relógio {{i}}"), "foto": "",
                              "fisico": i % 7}} for i in range(120)}}
        return ag, {{"envios": ml + sh, "cadastro": cad, "chamadas": {{"ML": 3, "Shopee": 2}},
                    "fontes": {{}}, "avisos": [], "bling_sits": []}}
    _ag, _res = _leitura()
    with _EV._TRAVA:
        if not _EV._LEITURA.get("resultado"):
            _EV._LEITURA.update({{"rodando": False, "inicio": _ag, "fim": _ag, "resultado": _res}})
    _EV.vencida = lambda *a, **k: False
    _EV.disparar = lambda *a, **k: False
    _EVT.pagina("Léo")

if _TELA == "seletor":
    # A PREMISSA DO (d), no Streamlit desta máquina: o seletor puro desmarca
    # quando se clica no já marcado; o do padrão `app.py:2024` não.
    st.segmented_control("Puro", ["A", "B"], key="jn_puro")
    def _repor():
        if not st.session_state.get("jn_rep"):
            st.session_state["jn_rep"] = st.session_state.get("jn_rep_ult") or "A"
    st.segmented_control("Com repor", ["A", "B"], key="jn_rep", on_change=_repor)
    st.session_state["jn_rep_ult"] = st.session_state.get("jn_rep")

if _TELA == "anuncios":
    # O ÍNDICE DO TAMANHO DA PRODUÇÃO (12.327 linhas na leitura de 25/12),
    # em memória como `indice_anuncios.linhas()` o guarda. Nada vai ao ML,
    # à Shopee nem à planilha.
    import indice_anuncios as _ix, anuncios_tela as _AT, auth as _au, pausar_anuncios as _pan
    @st.cache_resource
    def _indice():
        rnd = random.Random(7)
        cont = ("ML1", "ML2", "ML3", "ML4", "SHP1", "SHP2")
        rows = []
        for k in range({n_anu}):
            c = cont[k % 6]
            plat = "Mercado Livre" if c.startswith("ML") else "Shopee"
            ativo = _AT.STATUS_ATIVO[plat] if rnd.random() < 0.12 else ("paused" if plat == "Mercado Livre" else "UNLIST")
            tit = {nome!r} if k % 97 == 0 else f"Anúncio {{k}} relógio (P/M) + base"
            r = [""] * len(_ix.COLUNAS)
            cc = {{n: i for i, n in enumerate(_ix.COLUNAS)}}
            r[cc["Plataforma"]], r[cc["Conta"]], r[cc["ID do anúncio"]] = plat, c, f"MLB{{100000 + k}}"
            r[cc["Título"]], r[cc["Status"]], r[cc["Estoque"]], r[cc["Preço"]] = tit, ativo, "3", "9.9"
            r[cc["SKU da plataforma"]] = f"MS-{{k}}"
            rows.append(r)
        return rows
    with _ix._TRAVA:
        if _ix._INDICE["linhas"] is None:
            _ix._INDICE["linhas"] = _indice()
    _ix.em_fundo = lambda *a, **k: False
    _au.eh_dono = lambda u: True
    _AT.pagina("Léo")
st.session_state["jn_passadas"] = st.session_state.get("jn_passadas", 0) + 1
_dbm = st.session_state.get("jn_db") or {{}}
st.markdown(f"JN_PASSADA={{st.session_state['jn_passadas']}} JN_GRAV={{_dbm.get('grav', 0)}} JN_LEIT={{_dbm.get('leit', 0)}}")
st.markdown("JN_GN=" + ",".join((_dbm.get("gn") or [])[-6:]) + ";")
st.markdown(f"JN_REDE={{_dbm.get('rede', 0.0):.2f}};")
if _TELA == "estoque":
    _ix_s = int(st.query_params.get("saldo", "100") or 100)
    _pid_s = str(_p0[_ix_s]["id"])
    # O MARCADOR NÃO PODE PESAR NA PASSADA (27/12: a soma de 5 mil movimentos
    # duas vezes por passada pôs 0,04 s no tempo da Saída): só as linhas do
    # produto vão ao `saldos`, e a visão da tela é a mesma soma do
    # `_carregar_somado`, sem a releitura.
    def _saldo_de(movs):
        so = [x for x in movs if str(x.get("produto_id")) == _pid_s]
        return sum(v for k, v in _E.saldos(so).items() if k[1] == _E.FISICO)
    _foto = _db.get("foto")
    _vista = (_E.com_pendentes(_E.com_anexadas(_E.ABA_MOV, _E.COL_MOV, _foto[1][1], _foto[0]))
              if _foto else _na_planilha())
    _sal = _saldo_de(_vista)                              # o que a TELA vê
    _plan_sal = _saldo_de(list(_db["m"]) + list(_db.get("plan") or []))   # o que a PLANILHA tem
    _db.setdefault("saldos_vistos", []).append(_sal)
    _lin = sum(1 for x in (_db.get("plan") or []) if str(x.get("produto_id")) == _pid_s)
    st.markdown(f"JN_SALDO={{_sal}}; JN_PLAN={{_plan_sal}}; JN_LINHAS={{_lin}}; "
                f"JN_FILA={{len(_E._FILA)}}; JN_VISTOS={{','.join(map(str, _db['saldos_vistos'][-40:]))}};")
    # O INVENTÁRIO (31/12): o que a aba dos contados recebeu (pelo EAN, na
    # ordem) e o que está aberto agora — a rajada confere os dois.
    _ean_de = {{str(x["id"]): str(x.get("ean")) for x in _db["p"]}}
    _ct_ord = [f'{{_ean_de.get(str(c.get("produto_id")), "?")}}:{{c.get("qtd")}}' for c in _db["ct"]]
    _ab = st.session_state.get("est_ct") or {{}}
    st.markdown(f"JN_CT={{','.join(_ct_ord)}}; JN_CT_ABERTO={{_ean_de.get(str(_ab.get('pid')), '')}}:"
                f"{{st.session_state.get('est_ct_q', '')}};")
'''

# O que o navegador lê. Uma linha cada, para o relatório citar.
JS_PASSADA = "(() => { const m = document.body.innerText.match(/JN_PASSADA=(\\d+) JN_GRAV=(\\d+) JN_LEIT=(\\d+)/); return m ? [+m[1], +m[2], +m[3]] : [0, 0, 0]; })()"
JS_RODANDO = "(() => { const w = document.querySelector('[data-testid=\"stStatusWidget\"]'); return !!(w && /Running|Executando/i.test(w.innerText)); })()"
JS_FOCO_BARRA = "document.activeElement === document.querySelector('.st-key-est_bipe input')"
JS_FOCO = ("(() => { const a = document.activeElement; if (!a || a === document.body) return 'nada';"
           " const k = a.closest('[class*=\"st-key-\"]'); return k ? [...k.classList].find(c => c.startsWith('st-key-')) : a.tagName; })()")
JS_MODO = ("(() => { const b = document.querySelector('.st-key-est_modo [data-testid$=\"segmented_controlActive\"]');"
           " return b ? b.innerText.replace(/\\s+/g, ' ').trim() : ''; })()")


# ── O DUPLO DA PLANILHA, para as telas que leem e gravam muitas abas ────────
# (Extratos). A fronteira é a `sheets.planilha`, como no `checar_tela`: o
# código do Studio roda inteiro, e só o que iria ao Google fica em memória.
# Ele conta cada chamada que GRAVARIA — é o «JN_GRAV» da tela.
_ESCRITAS = {"n": 0}
import gspread  # noqa: E402

class Aba:
    def __init__(self, title, rows=None):
        self.title, self.linhas = title, [list(r) for r in (rows or [])]
    @property
    def row_count(self): return max(len(self.linhas), 1000)
    @property
    def col_count(self): return max([len(r) for r in self.linhas] + [26])
    def _w(self):
        _ESCRITAS["n"] += 1
        if _ESCRITAS.get("lat"):
            _ESCRITAS["rede"] = _ESCRITAS.get("rede", 0.0) + _ESCRITAS["lat"]
            time.sleep(_ESCRITAS["lat"])
    def get_all_values(self, *a, **k): return [list(map(str, r)) for r in self.linhas]
    def get_values(self, *a, **k): return self.get_all_values()
    def get_all_records(self, *a, **k):
        if not self.linhas: return []
        cab = [str(c) for c in self.linhas[0]]
        return [dict(zip(cab, [*(r), *[""] * (len(cab) - len(r))])) for r in self.linhas[1:]]
    def row_values(self, n): return list(map(str, self.linhas[n - 1])) if n <= len(self.linhas) else []
    def col_values(self, c): return [str(r[c - 1]) if len(r) >= c else "" for r in self.linhas]
    def append_row(self, r, *a, **k): self._w(); self.linhas.append(list(r))
    def append_rows(self, rs, *a, **k): self._w(); self.linhas += [list(r) for r in rs]
    def insert_row(self, r, index=1, *a, **k): self._w(); self.linhas.insert(index - 1, list(r))
    def update_cell(self, l, c, v):
        self._w()
        while len(self.linhas) < l: self.linhas.append([])
        r = self.linhas[l - 1]
        while len(r) < c: r.append("")
        r[c - 1] = v
    def update(self, *a, **k):
        """`update(valores, "A1")` (gspread 6) e `update("A1", valores)` (5):
        escreve de verdade a partir da célula — o `favorecidos.salvar_varios`
        regrava a aba inteira por aqui, e um duplo que descartasse o conteúdo
        diria que o Salvar não salvou (Forma 7: o duplo mais pobre acusa o
        inocente)."""
        import re as _re
        self._w()
        vals = k.get("values")
        rng = k.get("range_name")
        for x in a:
            if isinstance(x, list):
                vals = x
            elif isinstance(x, str):
                rng = x
        if not vals:
            return
        m = _re.match(r"[A-Z]+(\d+)", str(rng or "A1").split("!")[-1])
        lin = int(m.group(1)) if m else 1
        col = 1
        mc = _re.match(r"([A-Z]+)", str(rng or "A1").split("!")[-1])
        if mc:
            col = 0
            for ch in mc.group(1):
                col = col * 26 + ord(ch) - 64
        for i, r in enumerate(vals):
            while len(self.linhas) < lin + i:
                self.linhas.append([])
            alvo = self.linhas[lin + i - 1]
            while len(alvo) < col - 1 + len(r):
                alvo.append("")
            alvo[col - 1:col - 1 + len(r)] = list(r)
    def batch_update(self, *a, **k): self._w()
    def delete_rows(self, a, b=None, *x, **k):
        self._w(); b = b or a; del self.linhas[a - 1:b]
    def delete_row(self, a): self.delete_rows(a)
    def add_rows(self, *a, **k): pass
    def add_cols(self, *a, **k): pass
    def resize(self, *a, **k): pass
    def clear(self, *a, **k): self._w(); self.linhas = []
    def find(self, *a, **k): return None
    def findall(self, *a, **k): return []
    def batch_get(self, rngs, *a, **k): return [self.get_all_values() for _ in rngs]
    def format(self, *a, **k): pass

class Planilha:
    def __init__(self): self.abas = {}
    def worksheet(self, nome):
        if nome not in self.abas: raise gspread.exceptions.WorksheetNotFound(nome)
        return self.abas[nome]
    def add_worksheet(self, title, rows=100, cols=10, **k):
        self.abas[title] = Aba(title); return self.abas[title]
    def worksheets(self): return list(self.abas.values())
    def values_batch_get(self, rngs, *a, **k): return {"valueRanges": []}
    def batch_update(self, *a, **k): _ESCRITAS["n"] += 1


def extrato_itau(n=60, nome=None):
    """O `.xlsx` do Itaú no formato do arquivo de verdade (`extrato_itau.py:17`):
    nove linhas de cabeçalho, a tabela na 10ª, e o SALDO ANTERIOR que não é
    lançamento. Um nome em cada dez é o pior nome real (Regra 13)."""
    import io
    import openpyxl
    nome = nome or NOME_REAL.upper()
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in [["Atualização:", "25/12/2026"], ["Nome:", "LITTLE GLASS"], ["Agência:", "0000"],
              ["Conta:", "0099659-5"], ["Período:", "01/12/2026 até 25/12/2026"], [], [], [], []]:
        ws.append(r)
    ws.append(["Data", "Lançamento", "Razão Social", "CPF/CNPJ", "Valor (R$)", "Saldo (R$)"])
    ws.append(["01/12/2026", "SALDO ANTERIOR", "", "", "", 1000.0])
    for i in range(n):
        quem = nome if i % 10 == 0 else f"FORNECEDOR {i % 7}"
        ws.append([f"{(i % 24) + 1:02d}/12/2026", f"PIX ENVIADO {quem}", quem, "",
                   -round(10 + i * 1.37, 2), ""])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _porta_livre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Jornada:
    """O caderno de uma jornada: cada passo com tempo, foco, modo e gravações."""

    def __init__(self, pg, nome, navegou):
        self.pg, self.nome, self.navegou = pg, nome, navegou
        self.passos, self.falhas = [], []
        self.recargas0 = len(navegou)

    def estado(self):
        return self.pg.evaluate(JS_PASSADA)

    def rede(self):
        """Segundos de rede SIMULADA até agora (JN_REDE): o tempo da tela se
        mede sem ela — a latência é padrão, e o limite é do que o Studio faz."""
        return self.pg.evaluate("(() => { const m = document.body.innerText.match(/JN_REDE=([\\d.]+);/);"
                                " return m ? +m[1] : 0; })()")

    def esperar(self, antes, ms=8000, foco_barra=False):
        """Segundos até a passada nova acabar (e, se pedido, o foco voltar à
        barra). None quando não acontece dentro de `ms`."""
        t0 = time.perf_counter()
        fim = t0 + ms / 1000
        while time.perf_counter() < fim:
            p = self.estado()[0]
            if p > antes[0] and not self.pg.evaluate(JS_RODANDO):
                if not foco_barra or self.pg.evaluate(JS_FOCO_BARRA):
                    return time.perf_counter() - t0
            self.pg.wait_for_timeout(15)
        return None

    def ultimas_gravacoes(self, n):
        """Os nomes das últimas `n` funções que gravaram — para a falha dizer
        QUAL escrita sobrou, e não só quantas."""
        g = self.pg.evaluate("(() => { const m = document.body.innerText.match(/JN_GN=([^;]*);/);"
                             " return m && m[1] ? m[1].split(',') : []; })()")
        return g[-n:] if n > 0 else []

    def bipe(self, codigo, rotulo, foco_barra=True, grav_esperada=1):
        """O leitor: 8 ms por tecla e o Enter, SEM clicar em nada antes.
        O tempo do bipe conta DO ENTER (`tempo_do_bipe`): a digitação é do
        leitor, não do Studio."""
        antes, r0 = self.estado(), self.rede()
        t0 = time.perf_counter()
        self.pg.keyboard.type(codigo, delay=8)
        self.pg.keyboard.press("Enter")
        t_enter = time.perf_counter()
        dt = self.esperar(antes, ms=8000 + int(8 * LAT_GRAVA * 1000), foco_barra=foco_barra)
        t_fim = time.perf_counter() if dt is not None else None
        depois, rede = self.estado(), self.rede() - r0
        s, s_rede = tempo_do_bipe(t0, t_enter, t_fim, rede)
        passo = {"passo": rotulo, "s": s, "s_com_rede": s_rede, "rede": round(rede, 2),
                 "digitar": round(t_enter - t0, 3),
                 "foco": self.pg.evaluate(JS_FOCO), "modo": self.pg.evaluate(JS_MODO),
                 "gravacoes": depois[1] - antes[1],
                 "leituras": depois[2] - antes[2], "passadas": depois[0] - antes[0]}
        self.passos.append(passo)
        if grav_esperada is not None and passo["gravacoes"] != grav_esperada:
            self.falhas.append(f"{rotulo}: {passo['gravacoes']} gravação(ões), esperava {grav_esperada}"
                               f" ({', '.join(self.ultimas_gravacoes(passo['gravacoes'])) or 'nenhuma'})")
        return passo

    def esperar_sinal(self, js, antes, ms=8000):
        """Para o clique DENTRO DE UM `st.fragment`: ele redesenha só o
        pedaço, e o contador da passada inteira não anda. O sinal é o que o
        fragmento muda na tela (o «N marcados»)."""
        t0 = time.perf_counter()
        fim = t0 + ms / 1000
        while time.perf_counter() < fim:
            if self.pg.evaluate(js) != antes and not self.pg.evaluate(JS_RODANDO):
                return time.perf_counter() - t0
            self.pg.wait_for_timeout(15)
        return None

    def clique(self, alvo, rotulo, modo_esperado=None, ms=8000, sinal=None):
        antes, r0 = self.estado(), self.rede()
        s0 = self.pg.evaluate(sinal) if sinal else None
        t0 = time.perf_counter()
        alvo.click()
        ms = ms + int(8 * LAT_GRAVA * 1000)
        dt = self.esperar_sinal(sinal, s0, ms=ms) if sinal else self.esperar(antes, ms=ms)
        total = time.perf_counter() - t0
        rede = self.rede() - r0
        self.pg.wait_for_timeout(400)   # o que muda DEPOIS da passada (o «voltou sozinho»)
        passo = {"passo": rotulo, "s": None if dt is None else round(max(total - rede, 0), 3),
                 "s_com_rede": None if dt is None else round(total, 3), "rede": round(rede, 2),
                 "foco": self.pg.evaluate(JS_FOCO), "modo": self.pg.evaluate(JS_MODO)}
        self.passos.append(passo)
        if modo_esperado and _sem_espaco(passo["modo"]) != _sem_espaco(modo_esperado):
            self.falhas.append(f"{rotulo}: o modo ficou «{passo['modo']}», a pessoa pediu «{modo_esperado}»")
        return passo

    def tempos(self, prefixo):
        ts = [p["s"] for p in self.passos if p["passo"].startswith(prefixo)]
        if any(t is None for t in ts):
            self.falhas.append(f"{prefixo}: {sum(t is None for t in ts)} passo(s) a tela não aceitou "
                               f"a próxima ação em 8 s")
        ts = sorted(t for t in ts if t is not None)
        if not ts:
            return None, None
        med, pior = ts[len(ts) // 2], ts[-1]
        if med > LIMITE_BIPE_S:
            self.falhas.append(f"{prefixo}: mediana {med:.2f} s entre bipes (limite {LIMITE_BIPE_S} s)")
        if pior > LIMITE_BIPE_S * FOLGA_PIOR:
            self.falhas.append(f"{prefixo}: o pior bipe levou {pior:.2f} s (limite {LIMITE_BIPE_S * FOLGA_PIOR:.1f} s)")
        return med, pior

    def fechar(self):
        rec = len(self.navegou) - self.recargas0
        if rec:
            self.falhas.append(f"{rec} recarga(s) de página")
        return {"jornada": self.nome, "ok": not self.falhas, "falhas": self.falhas,
                "recargas": rec, "passos": self.passos}


def _sem_espaco(t):
    return re.sub(r"\s+", "", str(t or ""))


def _ir_modo(j, rotulo_modo):
    # O botão desenha o emoji e o nome em pedaços («⬇» e «Entrada»): procura
    # pelo nome, e compara o modo sem espaços.
    nome = rotulo_modo.split(" ", 1)[-1]
    btn = j.pg.locator(".st-key-est_modo button").filter(has_text=nome).first
    return j.clique(btn, f"modo {rotulo_modo}", modo_esperado=rotulo_modo)


def jornada_saida(pg, navegou, eans):
    """Saída com 10 bipes seguidos, de produtos diferentes, sem tocar na tela."""
    j = Jornada(pg, "Saída: 10 bipes seguidos", navegou)
    _ir_modo(j, "⬆ Saída")
    pg.wait_for_timeout(800)
    for i in range(N_BIPES):
        p = j.bipe(eans[1 + i], f"bipe {i + 1}")
        if not p["foco"].endswith("est_bipe"):
            j.falhas.append(f"bipe {i + 1}: o cursor ficou em «{p['foco']}», não na barra")
        if _sem_espaco(p["modo"]) != _sem_espaco("⬆ Saída"):
            j.falhas.append(f"bipe {i + 1}: o modo virou «{p['modo']}»")
    j.med, j.pior = j.tempos("bipe")
    conferir_planilha(j, _saldo(pg), "saída")
    return j.fechar()


def jornada_rajada(pg, navegou, eans, n=6, intervalo_ms=600):
    """(b) do Testador, 25/12: o leitor não espera a tela. SEIS bipes do
    MESMO produto a cada 0,6 s, com a gravação levando 0,9 s (a latência
    padrão). Têm de virar 6 gravações e o saldo cair 6 — bipe perdido some
    da baixa sem aviso, e é a provável explicação do «cursor não volta»."""
    j = Jornada(pg, f"Saída: rajada de {n} bipes do mesmo produto a cada {intervalo_ms / 1000:.1f} s", navegou)
    _ir_modo(j, "⬆ Saída")
    pg.wait_for_timeout(800)
    antes, s0 = j.estado(), _saldo(pg)
    t0 = time.perf_counter()
    for i in range(n):
        pg.keyboard.type(eans[100], delay=8)
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(intervalo_ms)
    fim = time.perf_counter() + 8 + n * 2 * LAT_GRAVA
    while time.perf_counter() < fim and (pg.evaluate(JS_RODANDO) or j.estado()[1] - antes[1] < n):
        pg.wait_for_timeout(100)
    pg.wait_for_timeout(1500)
    depois, s1 = j.estado(), _saldo(pg)
    gr = depois[1] - antes[1]
    j.passos.append({"passo": "rajada", "s_com_rede": round(time.perf_counter() - t0, 2), "gravacoes": gr,
                     "saldo": [s0, s1], "foco": pg.evaluate(JS_FOCO), "modo": pg.evaluate(JS_MODO),
                     "barra": pg.locator(".st-key-est_bipe input").input_value()})
    if gr != n:
        j.falhas.append(f"{n} bipes viraram {gr} gravação(ões) — bipe perdido ou dobrado")
    if s0 is not None and s1 is not None and s1 - s0 != -n:
        j.falhas.append(f"o saldo foi de {s0} a {s1} ({s1 - s0:+d}); {n} bipes de saída pedem {-n:+d}")
    if not pg.evaluate(JS_FOCO_BARRA):
        j.falhas.append(f"depois da rajada o cursor ficou em «{pg.evaluate(JS_FOCO)}», não na barra")
    m = conferir_planilha(j, s1, "rajada")
    if m["linhas"] != n:
        j.falhas.append(f"a planilha recebeu {m['linhas']} linha(s) do produto; {n} bipes pedem {n}")
    return j.fechar()


def jornada_fila_timeout(pg, navegou, eans):
    """Achado do Testador (26/12): a planilha GRAVA e o timeout volta. A fila
    reenvia — e tem de conferir pelo `id`, sem dobrar. Um bipe: o saldo cai 1
    em TODAS as passadas (nem volta, nem cai 2) e a planilha fica com 1 linha."""
    j = Jornada(pg, "Saída: a planilha grava e o timeout volta (fila de verdade)", navegou)
    _ir_modo(j, "⬆ Saída")
    pg.wait_for_timeout(800)
    s0 = _saldo(pg)
    j.bipe(eans[100], "bipe com timeout depois de gravar")
    m = esperar_fila(j, ms=20000)
    vistos = _marcas(pg)["vistos"]
    depois_do_bipe = vistos[vistos.index(s0 - 1):] if (s0 - 1) in vistos else vistos[-6:]
    j.passos.append({"passo": "depois", "saldo0": s0, **{k: m[k] for k in ("plan", "linhas", "fila")},
                     "vistos": depois_do_bipe})
    errados = sorted({v for v in depois_do_bipe if v != s0 - 1})
    if errados:
        j.falhas.append(f"o saldo passou por {errados} — com 1 bipe ele é {s0 - 1} em todas as passadas")
    if m["fila"]:
        j.falhas.append(f"a fila não esvaziou depois do timeout ({m['fila']} parado(s))")
    if m["linhas"] != 1:
        j.falhas.append(f"a planilha ficou com {m['linhas']} linha(s) do bipe — esperava 1")
    if m["plan"] != s0 - 1:
        j.falhas.append(f"a planilha ficou com saldo {m['plan']}; esperava {s0 - 1}")
    return j.fechar()


def _marcas(pg):
    """{"saldo", "plan", "linhas", "fila", "vistos"} da última passada."""
    return pg.evaluate("(() => { const t = document.body.innerText;"
                       " const g = (r) => { const m = t.match(r); return m ? m[1] : null; };"
                       " return {saldo: +g(/JN_SALDO=(-?\\d+);/), plan: +g(/JN_PLAN=(-?\\d+);/),"
                       " linhas: +g(/JN_LINHAS=(\\d+);/), fila: +g(/JN_FILA=(\\d+);/),"
                       " vistos: (g(/JN_VISTOS=([-\\d,]*);/) || '').split(',').filter(x => x !== '').map(Number)}; })()")


def _cutucar(j):
    """Uma passada sem efeito (o modo já aceso repõe a si mesmo): os
    marcadores só mudam quando a página se redesenha."""
    antes = j.estado()
    j.pg.locator(".st-key-est_modo [data-testid$='segmented_controlActive']").first.click()
    j.esperar(antes, ms=8000)


def esperar_fila(j, ms=15000):
    """Cutuca até a FILA DE VERDADE esvaziar (o gravador manda em ~0,8 s +
    a gravação). Devolve as marcas; `fila` > 0 = não esvaziou."""
    fim = time.perf_counter() + ms / 1000
    m = _marcas(j.pg)
    while time.perf_counter() < fim:
        j.pg.wait_for_timeout(500)
        _cutucar(j)
        m = _marcas(j.pg)
        if not m["fila"]:
            break
    return m


def conferir_planilha(j, saldo_tela, rotulo):
    """O que a TELA mostrou tem de ser o que a PLANILHA recebeu, depois que a
    fila de verdade esvazia — bipe que só existe na fila não é baixa."""
    m = esperar_fila(j)
    j.passos.append({"passo": f"planilha ({rotulo})", **{k: m[k] for k in ("saldo", "plan", "linhas", "fila")}})
    if m["fila"]:
        j.falhas.append(f"{rotulo}: a fila não esvaziou ({m['fila']} envio(s) parados)")
    elif m["plan"] != saldo_tela:
        j.falhas.append(f"{rotulo}: a tela mostrou saldo {saldo_tela} e a planilha ficou com {m['plan']}")
    return m


def _saldo(pg):
    v = pg.evaluate("(() => { const m = document.body.innerText.match(/JN_SALDO=(-?\\d+);/);"
                    " return m ? +m[1] : null; })()")
    return v


def jornada_trocas(pg, navegou, eans, modos):
    """Da Saída, com um bipe feito, para cada um dos outros modos — e o modo
    escolhido tem de ficar (o «📊 Estoque cadastrado voltava para a Saída»)."""
    j = Jornada(pg, "Saída → cada outro modo", navegou)
    for m in modos:
        if m == "⬆ Saída":
            continue
        _ir_modo(j, "⬆ Saída")
        j.bipe(eans[20], f"bipe antes de {m}", foco_barra=False, grav_esperada=None)
        _ir_modo(j, m)
        pg.wait_for_timeout(1200)
        fica = pg.evaluate(JS_MODO)
        if _sem_espaco(fica) != _sem_espaco(m):
            j.falhas.append(f"{m}: 1,2 s depois o modo voltou sozinho para «{fica}»")
    return j.fechar()


def jornada_desconhecido(pg, navegou, eans, modos):
    """O CÓDIGO DESCONHECIDO NO MEIO DA SAÍDA: bipa um código sem cadastro, a
    tela oferece cadastrar, a pessoa desiste e vai a outro modo — e USA o
    modo (bipa ou busca). O modo escolhido tem de ficar; o «voltar para onde
    estava» do cadastro não pode sequestrar a tela depois."""
    j = Jornada(pg, "Saída → código desconhecido → outro modo", navegou)
    desconhecido = "7908045147038"
    for m in modos:
        if m in ("⬆ Saída", "⬇ Entrada"):
            continue
        _ir_modo(j, "⬆ Saída")
        j.bipe(desconhecido, f"desconhecido antes de {m}", foco_barra=False, grav_esperada=0)
        cad = pg.get_by_role("button", name="➕ Cadastrar este código")
        if cad.count():
            j.clique(cad.first, f"cadastrar (antes de {m})")
        _ir_modo(j, m)
        # Usa o modo: bipa um produto (se há barra) e espera duas passadas.
        if pg.locator(".st-key-est_bipe input").count():
            j.bipe(eans[30], f"bipe em {m}", foco_barra=False, grav_esperada=None)
        else:
            busca = pg.get_by_placeholder("🔎 nome, código ou bipe")
            if busca.count():
                antes = j.estado()
                busca.fill("produto 1")
                busca.press("Enter")
                j.esperar(antes)
        pg.wait_for_timeout(1200)
        fica = pg.evaluate(JS_MODO)
        if _sem_espaco(fica) != _sem_espaco(m):
            j.falhas.append(f"{m}: depois de usar a tela, o modo voltou sozinho para «{fica}»")
        # Limpa o que ficou pendurado para o próximo modo começar igual.
        pg.goto(pg.url)
        pg.wait_for_function("document.body.innerText.includes('JN_PASSADA=')", timeout=90000)
        j.recargas0 = len(navegou)
    return j.fechar()


def jornada_clique_no_meio(pg, navegou, eans, modos):
    """O CLIQUE ANTES DE A TELA TERMINAR: a pessoa bipa na Saída e, sem
    esperar a passada do bipe acabar, clica em outro modo. Com a leitura da
    planilha lenta (JN_LATENCIA), é o que acontece em produção."""
    j = Jornada(pg, "Saída: bipe e troca de modo sem esperar", navegou)
    for m in modos:
        if m == "⬆ Saída":
            continue
        _ir_modo(j, "⬆ Saída")
        g0 = j.estado()[1]
        avisos0 = pg.locator('[data-testid="stAlert"]').count()
        pg.keyboard.type(eans[25], delay=8)
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(100)
        nome = m.split(" ", 1)[-1]
        pg.locator(".st-key-est_modo button").filter(has_text=nome).first.click()
        antes = j.estado()
        j.esperar((antes[0], 0), ms=10000 + int(4 * LAT_GRAVA * 1000))
        pg.wait_for_timeout(2500)
        fica = pg.evaluate(JS_MODO)
        gr = j.estado()[1] - g0
        aviso = pg.locator('[data-testid="stAlert"]').count() > avisos0
        j.passos.append({"passo": f"bipe + {m}", "modo": fica, "foco": pg.evaluate(JS_FOCO),
                         "gravacoes": gr, "aviso": aviso})
        if _sem_espaco(fica) != _sem_espaco(m):
            j.falhas.append(f"{m}: clicado durante a passada do bipe, o modo ficou «{fica}»")
        # (c) do Testador: o bipe vira UMA baixa, ou a tela AVISA que não virou.
        if gr != 1 and not aviso:
            j.falhas.append(f"{m}: o bipe antes do clique virou {gr} gravação(ões) e nada avisou")
    return j.fechar()


def jornada_entrada(pg, navegou, eans):
    """Entrada com 10 bipes: cada bipe abre a ficha do produto; o cursor tem
    de estar na barra para o próximo. Nada grava sem o CONFIRMAR."""
    j = Jornada(pg, "Entrada: 10 bipes", navegou)
    # A Entrada é o modo em que a tela abre (`estoque_tela.py:4859`): clicar
    # nela de novo é OUTRA jornada (`modo_ativo`), com defeito próprio.
    if _sem_espaco(pg.evaluate(JS_MODO)) != _sem_espaco("⬇ Entrada"):
        _ir_modo(j, "⬇ Entrada")
        pg.wait_for_timeout(800)
    for i in range(N_BIPES):
        p = j.bipe(eans[40 + i], f"bipe {i + 1}", grav_esperada=0)
        if not p["foco"].endswith("est_bipe"):
            j.falhas.append(f"bipe {i + 1}: o cursor ficou em «{p['foco']}», não na barra")
    j.med, j.pior = j.tempos("bipe")
    return j.fechar()


def jornada_modo_ativo(pg, navegou, eans):
    """Clicar no modo que JÁ está escolhido (a pessoa confere onde está).
    O segmented_control DESMARCA, e a tela fica sem modo aceso — o `app.py`
    já repõe a seleção nas abas dele (`app.py:2024`, `_repor_selecao`)."""
    j = Jornada(pg, "Clicar no modo que já está aceso", navegou)
    _ir_modo(j, "⬆ Saída")
    pg.wait_for_timeout(500)
    _ir_modo(j, "⬆ Saída")
    p = j.bipe(eans[2], "bipe depois")
    if _sem_espaco(p["modo"]) != _sem_espaco("⬆ Saída"):
        j.falhas.append(f"bipe depois: o modo ficou «{p['modo']}»")
    return j.fechar()


def jornada_inventario(pg, navegou, eans):
    """Inventário: 3 bipes do mesmo produto somam 3; bipar o próximo confirma
    o anterior (1 gravação) e o cursor fica na barra."""
    j = Jornada(pg, "Inventário: bipes seguidos", navegou)
    _ir_modo(j, "📱 Inventário")
    pg.wait_for_timeout(800)
    for i in range(3):
        j.bipe(eans[60], f"bipe {i + 1} do mesmo", grav_esperada=0)
    q = pg.locator(".st-key-est_ct_q input")
    if not q.count() or q.input_value() != "3":
        j.falhas.append(f"3 bipes do mesmo produto contaram {q.input_value() if q.count() else 'nada'}")
    # DUAS escritas, por desenho (dono, 15/12; `estoque_tela.py:4595-4596`): o
    # ajuste do físico (movimentos) e o registro do que foi contado (aba da
    # contagem). Uma terceira seria defeito; uma só perderia o registro.
    p = j.bipe(eans[61], "bipe do próximo", grav_esperada=2)
    if not p["foco"].endswith("est_bipe"):
        j.falhas.append(f"bipe do próximo: o cursor ficou em «{p['foco']}»")
    j.med, j.pior = j.tempos("bipe")
    return j.fechar()


JS_CT = ("(() => { const t = document.body.innerText; const a = t.match(/JN_CT=([^;]*);/); "
         "const b = t.match(/JN_CT_ABERTO=([^;]*);/); const f = t.match(/JN_FILA=(\\d+);/); "
         "return [a ? a[1] : '', b ? b[1] : '', f ? +f[1] : -1]; })()")


def jornada_inventario_rajada(pg, navegou, eans, n=5, intervalo_ms=600):
    """O achado ALTO do Testador (31/12): no Inventário, os bipes que chegam
    enquanto ele troca de produto SUMIAM e o Confirmar corrigia o físico
    para MENOS. A×5, B×5, A×5, B×5, um bipe a cada 0,6 s, com a planilha
    lenta nas duas abas (movimentos e contados): a aba dos contados tem de
    receber A:5, B:5, A:5, e o aberto tem de ser B com 5."""
    j = Jornada(pg, f"Inventário: rajada A×{n}, B×{n}, A×{n}, B×{n} a cada {intervalo_ms / 1000:.1f} s", navegou)
    _ir_modo(j, "📱 Inventário")
    pg.wait_for_timeout(800)
    a, b = eans[62], eans[63]
    t0 = time.perf_counter()
    for cod in [a] * n + [b] * n + [a] * n + [b] * n:
        pg.keyboard.type(cod, delay=8)
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(intervalo_ms)
    esperado = [f"{a}:{n}", f"{b}:{n}", f"{a}:{n}"]
    fim = time.perf_counter() + 20 + 4 * 2 * LAT_GRAVA
    ct = pg.evaluate(JS_CT)
    while time.perf_counter() < fim and (pg.evaluate(JS_RODANDO) or ct[0].split(",") != esperado
                                         or ct[2] != 0):
        pg.wait_for_timeout(200)
        ct = pg.evaluate(JS_CT)
    j.passos.append({"passo": "rajada do inventário", "s_com_rede": round(time.perf_counter() - t0, 2),
                     "contados": ct[0], "aberto": ct[1], "fila": ct[2], "foco": pg.evaluate(JS_FOCO)})
    if ct[0].split(",") != esperado:
        j.falhas.append(f"a aba dos contados recebeu {ct[0] or 'nada'}; a rajada pede {','.join(esperado)} "
                        "— bipe perdido na troca de produto")
    if ct[1] != f"{b}:{n}":
        j.falhas.append(f"o produto aberto ficou {ct[1] or 'nada'}; a rajada pede {b}:{n}")
    if not pg.evaluate(JS_FOCO_BARRA):
        j.falhas.append(f"depois da rajada o cursor ficou em «{pg.evaluate(JS_FOCO)}», não na barra")
    return j.fechar()


def jornada_ean(pg, navegou, eans):
    """Incluir EAN num produto: no Inventário, abre o editor, clica no campo
    «Incluir outro código de barras» e BIPA nele. O código tem de ficar NO
    CAMPO, o quadro dos códigos aberto, e nada contado nem gravado."""
    j = Jornada(pg, "Incluir EAN (bipe no campo)", navegou)
    _ir_modo(j, "📱 Inventário")
    pg.wait_for_timeout(800)
    # (a) do Testador: conta o produto A DUAS vezes antes de abrir o editor.
    # A página abre com `saldo=80` (URL_DA_JORNADA): o JN_SALDO é o de A.
    saldo_a0 = _saldo(pg)
    g_a0 = j.estado()[1]
    j.bipe(eans[80], "bipe do produto (1)", grav_esperada=0)
    j.bipe(eans[80], "bipe do produto (2)", grav_esperada=0)
    j.clique(pg.get_by_text("✎ Editar este produto"), "abrir o editor")
    pg.get_by_text(re.compile("Códigos de barras — trocar ou incluir")).first.click()
    pg.wait_for_timeout(600)
    campo = pg.get_by_label("Incluir outro código de barras").first
    if not campo.count():
        j.falhas.append("o campo «Incluir outro código de barras» não abriu")
        return j.fechar()
    campo.click()
    novo = "7898765432104"
    antes = j.estado()
    pg.keyboard.type(novo, delay=8)
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(1500)
    depois = j.estado()
    barra = pg.locator(".st-key-est_bipe input").input_value()
    no_campo = pg.get_by_label("Incluir outro código de barras").first
    valor = no_campo.input_value() if no_campo.count() else None
    aberto = no_campo.count() > 0 and no_campo.is_visible()
    j.passos.append({"passo": "bipe no campo do EAN", "campo": valor, "barra": barra,
                     "quadro_aberto": aberto, "gravacoes": depois[1] - antes[1],
                     "foco": pg.evaluate(JS_FOCO)})
    if valor != novo:
        j.falhas.append(f"o código não ficou no campo do EAN (campo={valor!r}, barra={barra!r})")
    if not aberto:
        j.falhas.append("o quadro dos códigos de barras fechou")
    saldo_a1 = _saldo(pg)
    j.passos[-1].update({"saldo_a": [saldo_a0, saldo_a1], "gravacoes_desde_o_inicio": depois[1] - g_a0})
    if saldo_a0 is not None and saldo_a1 != saldo_a0:
        j.falhas.append(f"o saldo de A mudou ({saldo_a0} → {saldo_a1}): o bipe de B confirmou a contagem de A")
    if depois[1] - g_a0:
        j.falhas.append(f"{depois[1] - g_a0} contagem(ns) gravada(s) — o Testador exige 0")
    if depois[1] != antes[1]:
        j.falhas.append(f"o bipe no campo do EAN gravou {depois[1] - antes[1]} vez(es) "
                        f"({', '.join(j.ultimas_gravacoes(depois[1] - antes[1]))}) — contou como inventário")
    return j.fechar()


def _cobrar_clique(j, passo, seg):
    """Clique que NUNCA respondeu (seg None) é falha de conteúdo — o sinal não
    chegou —, e não lentidão: sob a mutação, só a lentidão deixa de ser
    cobrada (26/12: a mutação de Anúncios só reprovava pelo «None s (limite»)."""
    if seg is None:
        j.falhas.append(f"{passo}: o clique não respondeu (o sinal da tela não chegou)")
    elif seg > LIMITE_CLIQUE_S:
        j.falhas.append(f"{passo}: {seg} s (limite {LIMITE_CLIQUE_S} s)")


LIMITE_CLIQUE_S = 1.0     # clique comum (buscar, marcar): o limite do medidor em produção
JS_SUB_ANU = ("(() => { const r = document.querySelector('.st-key-anu_sub input:checked');"
              " return r ? r.closest('label').innerText.trim() : ''; })()")


JS_MARCADOS = ("(() => { const m = document.body.innerText.match(/(\\d+) ativos marcados/);"
               " return m ? m[1] : ''; })()")


def jornada_anuncios(pg, navegou):
    """Anúncios: buscar o nome real (com + e acento) e «☑ Marcar só os
    ativos», num índice de 12.327 linhas. A sub-aba não pode sair da
    Desativação, nada recarrega, e cada clique responde em < 1 s."""
    j = Jornada(pg, "Anúncios: busca e marcar só os ativos", navegou)
    pg.locator(".st-key-anu_busca input").fill(NOME_REAL)
    p = j.clique(pg.get_by_role("button", name="🔎 Buscar"), "clique buscar")
    txt = pg.inner_text("body")
    if "nada achado" in txt:
        j.falhas.append(f"a busca pelo nome real «{NOME_REAL}» não achou nada")
    p2 = j.clique(pg.get_by_role("button", name="☑ Marcar só os ativos"), "clique marcar só ativos",
                  sinal=JS_MARCADOS)
    if p2["s"] is not None and not pg.evaluate(JS_MARCADOS):
        j.falhas.append("«Marcar só os ativos» não mostrou quantos marcou")
    for q in (p, p2):
        _cobrar_clique(j, q["passo"], q["s"])
    sub = pg.evaluate(JS_SUB_ANU)
    if sub != "Desativação":
        j.falhas.append(f"a sub-aba virou «{sub}»")
    j.passos.append({"passo": "fim", "sub": sub})
    return j.fechar()


JS_FILA_EXT = ("(() => { const m = document.body.innerText.match(/(\\d+) nome\\(s\\) sem finalidade/);"
               " return m ? +m[1] : 0; })()")


JS_NOME_EXT = ("(() => { const m = document.body.innerText.match(/JN_NOME=([^;]*);/);"
               " return m && m[1] ? m[1].split(',') : []; })()")


def jornada_extratos(pg, navegou, pasta):
    """Extratos: arrastar o extrato do Itaú (60 lançamentos, o pior nome
    real), marcar os nomes novos, escolher a finalidade de todos e Salvar.

    Mede: o arquivo vira fila em < 1 s; os 60 gravam em LOTE (poucas
    escritas, não uma por lançamento); a passada seguinte, com o arquivo
    ainda anexado, NÃO grava de novo; o Salvar esvazia a fila; nada recarrega."""
    j = Jornada(pg, "Extratos: arrastar o arquivo e completar a finalidade", navegou)
    arq = os.path.join(pasta, "itau_dez.xlsx")
    with open(arq, "wb") as fh:
        fh.write(extrato_itau())
    antes, r0 = j.estado(), j.rede()
    t0 = time.perf_counter()
    pg.locator(".st-key-ext_up input[type=file]").set_input_files(arq)
    dt = j.esperar(antes, ms=30000)
    depois = j.estado()
    rede = j.rede() - r0
    s_up = None if dt is None else round(max(time.perf_counter() - t0 - rede, 0), 3)
    fila = pg.evaluate(JS_FILA_EXT)
    j.passos.append({"passo": "arrastar o extrato", "s": s_up, "rede": round(rede, 2),
                     "gravacoes": depois[1] - antes[1],
                     "fila": fila})
    _cobrar_clique(j, "arrastar o extrato", s_up)
    if not fila:
        j.falhas.append("o extrato com nomes novos não virou fila de perguntas")
    if depois[1] - antes[1] > 10:
        j.falhas.append(f"60 lançamentos viraram {depois[1] - antes[1]} escritas — "
                        "a gravação não está em lote")
    abas_up = pg.evaluate(JS_NOME_EXT)
    j.passos[-1]["abas_com_o_nome"] = abas_up
    if not abas_up:
        j.falhas.append(f"o pior nome real «{NOME_REAL.upper()}» não foi gravado com o extrato")
    # Marcar os nomes: a tabela é um canvas — clique na célula, e espaço.
    ed = pg.locator(".st-key-ext_fila_ed")
    # CADA MARCA ESPERA A SUA PASSADA (27/12: sob a carga do conferir, a
    # marca seguinte saía antes de a anterior chegar ao servidor, uma se
    # perdia, e a jornada acusava «1 nome sem finalidade» — o defeito era do
    # leitor, não do Extratos).
    for k in range(fila):
        antes_m = j.estado()
        ed.click(position={"x": 37, "y": 35 + 17 + 35 * k})
        pg.keyboard.press(" ")
        j.esperar(antes_m, ms=8000)
    antes_m = j.estado()
    pg.locator(".st-key-ext_fila_massa").click()
    pg.keyboard.type("MERCADORIA", delay=20)
    pg.keyboard.press("Enter")
    j.esperar(antes_m, ms=8000)
    g_antes = j.estado()[1]
    p = j.clique(pg.get_by_role("button", name="💾 Salvar").first, "clique salvar", ms=30000)
    fila2 = pg.evaluate(JS_FILA_EXT)
    p.update({"gravacoes": j.estado()[1] - g_antes, "fila": fila2})
    _cobrar_clique(j, "salvar", p["s"])
    if fila2:
        j.falhas.append(f"depois do Salvar ainda há {fila2} nome(s) sem finalidade")
    abas_sv = pg.evaluate(JS_NOME_EXT)
    p["abas_com_o_nome"] = abas_sv
    if not (set(abas_sv) - set(abas_up)):
        j.falhas.append(f"o Salvar não gravou a finalidade do pior nome real «{NOME_REAL.upper()}»")
    # A passada seguinte, com o arquivo ainda anexado, não pode gravar de novo.
    g_antes = j.estado()[1]
    p3 = j.clique(pg.get_by_text("Conferir cada lançamento").first if fila2 else
                  pg.locator(".st-key-ext_up button").last, "outra passada com o arquivo anexado", ms=30000)
    p3["gravacoes"] = j.estado()[1] - g_antes
    if p3["gravacoes"]:
        j.falhas.append(f"uma passada com o arquivo anexado gravou {p3['gravacoes']} vez(es) de novo")
    return j.fechar()


JS_ORDEM = ("(() => { const f = [...document.querySelectorAll('iframe')].find(x => "
            "(x.srcdoc || '').includes('ORDEM DE SEPARAÇÃO')); return f ? f.srcdoc : ''; })()")


def _esperar_ordem(pg, cond, ms=10000):
    """A ordem da tela quando `cond(ordem)` vale, ou a última vista em `ms`.
    ESPERA O CONTEÚDO, e não um tempo fixo (30/12): com 300 ms a jornada lia
    a ordem no meio da passada sob a carga da mutação, e «mudou ou não» dava
    qualquer resposta — a guarda pegava o defeito do filtro só às vezes."""
    t_fim = _time_ord.time() + ms / 1000
    o = pg.evaluate(JS_ORDEM)
    while not cond(o) and _time_ord.time() < t_fim:
        pg.wait_for_timeout(150)
        o = pg.evaluate(JS_ORDEM)
    return o


import time as _time_ord
SEC_FLEX, SEC_DEMAIS = "<h2>⚡ Flex —", "<h2>📦 Demais envios —"


def jornada_envios(pg, navegou):
    """Envios do dia: «🖨 Gerar ordem de separação» com 800 pedidos na tela,
    depois só o Flex e gerar de novo. A ordem abre em < 1 s, traz o pior
    nome real, respeita o filtro, e nada recarrega."""
    j = Jornada(pg, "Envios do dia: gerar a ordem de separação", navegou)
    p = j.clique(pg.get_by_role("button", name="🖨 Gerar ordem de separação"), "clique gerar ordem")
    o = _esperar_ordem(pg, bool)
    _cobrar_clique(j, "gerar ordem", p["s"])
    if not o:
        j.falhas.append("a ordem de separação não abriu")
    elif NOME_REAL not in o:
        j.falhas.append(f"a ordem não traz o pior nome real «{NOME_REAL}»")
    # O CONTEÚDO (30/12): com «Todas», a folha tem as duas seções — a leitura
    # da jornada tem Flex e demais nas duas plataformas.
    if o and not (SEC_FLEX in o and SEC_DEMAIS in o):
        j.falhas.append("com «Todas», a ordem não trouxe as seções Flex E Demais envios")
    # 1 (Testador, 25/12): mudar o filtro com a ordem aberta — a ordem velha
    # (com a Shopee e os «demais») não pode ficar pronta para imprimir.
    j.clique(pg.locator(".st-key-ev_mod label").filter(has_text="Flex").first, "filtro só Flex")
    o_velha = _esperar_ordem(pg, lambda x: x != o)
    if o_velha and o_velha == o:
        j.falhas.append("mudou o filtro para o Flex e a ordem VELHA continuou na tela, pronta para imprimir")
    p2 = j.clique(pg.get_by_role("button", name="🖨 Gerar ordem de separação"), "clique gerar ordem só Flex")
    o2 = _esperar_ordem(pg, lambda x: bool(x) and SEC_DEMAIS not in x)
    _cobrar_clique(j, "gerar ordem só Flex", p2["s"])
    # A ordem do Flex é SÓ Flex: nenhuma seção «Demais envios», e a do Flex
    # presente. É isto que o defeito (a ordem ignorando o filtro) quebra.
    if not o2:
        j.falhas.append("filtrar só o Flex: a ordem de separação não abriu")
    elif SEC_DEMAIS in o2 or SEC_FLEX not in o2:
        j.falhas.append("filtrar só o Flex: a ordem trouxe a seção «📦 Demais envios» (ignorou o filtro)"
                        if SEC_DEMAIS in o2 else "filtrar só o Flex: a ordem veio sem a seção Flex")
    # 2: o Excel baixado com o Flex não pode ser o que se salva depois de
    # trocar o filtro.
    j.clique(pg.get_by_role("button", name="⬇ Baixar Excel"), "clique baixar Excel (Flex)")
    pg.wait_for_timeout(300)
    if not pg.get_by_role("button", name="💾 Salvar o arquivo").count():
        j.falhas.append("«⬇ Baixar Excel» não ofereceu o «💾 Salvar o arquivo»")
    j.clique(pg.locator(".st-key-ev_mod label").filter(has_text="Todas").first, "filtro Todas")
    pg.wait_for_timeout(300)
    if pg.get_by_role("button", name="💾 Salvar o arquivo").count():
        j.falhas.append("trocou o filtro e o «💾 Salvar o arquivo» continuou com o Excel do filtro anterior")
    # 3: tirar TODAS as plataformas do filtro é nenhuma, não todas.
    while pg.locator(".st-key-ev_plat [data-baseweb='tag'] [role='presentation']").count():
        antes = j.estado()
        pg.locator(".st-key-ev_plat [data-baseweb='tag'] [role='presentation']").first.click()
        j.esperar(antes, ms=8000)
        pg.wait_for_timeout(200)
    txt = pg.inner_text("body")
    gerar = pg.get_by_role("button", name="🖨 Gerar ordem de separação")
    j.passos.append({"passo": "sem plataforma", "nada": "Nada a enviar com estes filtros" in txt,
                     "gerar_desligado": gerar.count() > 0 and gerar.is_disabled()})
    if "Nada a enviar com estes filtros" not in txt:
        j.falhas.append("sem plataforma nenhuma no filtro, a tela continuou mostrando pedidos")
    if not (gerar.count() and gerar.is_disabled()):
        j.falhas.append("sem plataforma nenhuma no filtro, o «Gerar ordem» continuou ligado")
    return j.fechar()


def _aceso(pg, chave):
    return pg.evaluate("(k) => { const b = document.querySelector('.st-key-' + k + "
                       "' [data-testid=\"stBaseButton-segmented_controlActive\"]'); "
                       "return b ? b.innerText.trim() : ''; }", chave)


def jornada_seletor(pg, navegou):
    """(d): clicar DUAS vezes no mesmo botão do seletor. O puro desmarca (a
    premissa da regra — se um dia não desmarcar, a lista pode sair); o com
    `on_change` continua marcado (o padrão que a regra manda usar)."""
    j = Jornada(pg, "Seletor: clicar no já marcado", navegou)
    for k in ("jn_puro", "jn_rep"):
        for _ in range(2):
            j.clique(pg.locator(f".st-key-{k} button").filter(has_text="B").first, f"clique B em {k}")
            pg.wait_for_timeout(300)
    puro, rep = _aceso(pg, "jn_puro"), _aceso(pg, "jn_rep")
    j.passos.append({"passo": "fim", "puro": puro, "com_repor": rep})
    if rep != "B":
        j.falhas.append(f"o seletor com on_change (padrão do app.py:2024) ficou «{rep}», não «B»")
    if puro == "B":
        j.falhas.append("o seletor puro NÃO desmarcou: a premissa da regra (d) mudou — "
                        "SEGMENTADOS_PENDENTES pode ser revista")
    return j.fechar()


JORNADAS_ESTOQUE = ("saida", "rajada", "trocas", "desconhecido", "clique_no_meio", "entrada", "inventario",
                    "inventario_rajada",
                    "ean", "modo_ativo", "fila_timeout")
JORNADAS = JORNADAS_ESTOQUE + ("anuncios", "extratos", "envios", "seletor")
URL_DA_JORNADA = {"ean": "&saldo=80", "fila_timeout": "&falha=timeout",
                  # A RAJADA DO INVENTÁRIO COM A PLANILHA MAIS LENTA (31/12): com
                  # 0,9 s o defeito (rede no callback) sumia às vezes sob a carga
                  # das fatias — guarda que pega só às vezes já reprovou. Com 2,5 s
                  # por ida a troca de produto do código antigo dura ~5 s, e os
                  # bipes de 0,6 s caem nela SEMPRE. O código certo não espera rede.
                  "inventario_rajada": "&latg=2.5&latl=2.5"}    # o saldo do produto A que a jornada bipa
TELA_DA_JORNADA = {"anuncios": "anuncios", "extratos": "extratos", "envios": "envios", "seletor": "seletor"}


# AS VERMELHAS CONHECIDAS: o defeito existe na main e a correção está numa
# branch que ainda não subiu. Ela aparece, com o motivo, e NÃO reprova — senão
# o @ de toda conversa ficaria vermelho pelo defeito de outra. Ficou verde:
# o verificador avisa para sair daqui (a lista só desce).
VERMELHAS_CONHECIDAS = {}   # 27/12: fila_timeout ficou verde com a fila-timeout do Operacional (PR #385);
# 26/12: as quatro (ean, rajada, clique_no_meio, modo_ativo) ficaram
# verdes com o lote do bipe do Operacional; agora reprovam de verdade


# (d) do Testador, 25/12: «todo segmented_control de navegação: clicar no modo
# já marcado → continua marcado, mesma tela». O Streamlit DESMARCA (a jornada
# `seletor` prova no navegador), e quem repõe é um `on_change` — o padrão do
# `app.py:2024` (`_repor_selecao`). Todo seletor sem `on_change` está numa das
# duas listas, com motivo; um seletor NOVO fora delas reprova.
SEGMENTADOS_PENDENTES = {}  # 26/12: os nove repõem (trabalho/segmented-reselecao); a base chegou a zero
SEGMENTADOS_ESCOLHA = {     # campo de escolha, não navegação: fora do (d)
    "estoque_tela.py:'est_origem_entra'": "dono, 15/12: nasce SEM nada marcado de propósito",
    "estoque_tela.py:'est_var_origem'": "Varejo/Atacado das variações novas: escolha de quem preenche",
    "estoque_tela.py:'est_onde_entra'": "Físico ou Full: escolha de quem preenche",
    "estoque_tela.py:'est_dest'": "destino da Saída: escolha de quem preenche",
    "estoque_tela.py:'est_sai_modo'": "buscar por código ou nome: escolha de quem preenche",
    "estoque_tela.py:'est_full_dest'": "qual Full: escolha de quem preenche",
    "estoque_tela.py:'est_motivo'": "motivo da baixa: escolha de quem preenche",
    "estoque_tela.py:prefixo + 'cs_lado'": "lado do SKU: escolha de quem preenche",
    "estoque_tela.py:_ch_tr('como', t['id'])": "como trocar: escolha de quem preenche",
    "relogio_ponto.py:'pt_p_modo'": "tipo de parada: escolha de quem preenche",
}


def segmentados(raiz=RAIZ):
    """[(id, linha, tem_on_change)] de todo `segmented_control` do Studio. Por
    AST: comentário e docstring ficam de fora."""
    import ast
    import warnings
    warnings.simplefilter("ignore", SyntaxWarning)
    fora = []
    for nome in sorted(os.listdir(raiz)):
        if not nome.endswith(".py") or nome.startswith("checar_"):
            continue
        try:
            with open(os.path.join(raiz, nome), encoding="utf-8") as fh:
                arv = ast.parse(fh.read())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for n in ast.walk(arv):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and n.func.attr == "segmented_control"):
                kw = {k.arg: k.value for k in n.keywords}
                if "selection_mode" in kw and ast.unparse(kw["selection_mode"]) != "'single'":
                    continue
                chave = ast.unparse(kw["key"]) if "key" in kw else "(sem key)"
                fora.append((f"{nome}:{chave}", n.lineno, "on_change" in kw))
    return fora


def conferir_segmentados(lista=None):
    """(falhas, avisos) da regra (d). Pura sobre a lista."""
    falhas, avisos = [], []
    for ident, linha, repoe in (segmentados() if lista is None else lista):
        if repoe:
            if ident in SEGMENTADOS_PENDENTES:
                avisos.append(f"{ident} já repõe a seleção — tire de SEGMENTADOS_PENDENTES")
            continue
        if ident not in SEGMENTADOS_PENDENTES and ident not in SEGMENTADOS_ESCOLHA:
            falhas.append(f"{ident.split(':')[0]}:{linha} — seletor sem repor a seleção: clicar no já "
                          "marcado desmarca. Use on_change como app.py:2024 (`_repor_selecao`), ou "
                          "ponha em SEGMENTADOS_ESCOLHA com o motivo")
    return falhas, avisos


def so_tempo(falhas):
    """A jornada falhou SÓ por tempo? Pura."""
    return bool(falhas) and all("(limite" in f or "não aceitou" in f or "não respondeu" in f for f in falhas)


def tempo_do_bipe(t0, t_enter, t_fim, rede):
    """(s, s_com_rede) de um bipe. Pura. Conta DO ENTER, e não da primeira
    tecla (29/12): o Playwright digita o código a ~11 ms por tecla (0,15 s
    nos 13 dígitos), e o leitor de verdade em ~20 ms o código inteiro. Contar
    a digitação punha 0,13 s do leitor na conta do Studio — a Entrada passava
    com 2 a 6% de folga e derrubou o lote da Subida em 29/12 (mediana 0,56 s,
    com 0,15 s de digitação). `t_fim` None = a tela não aceitou."""
    if t_fim is None:
        return None, None
    total = t_fim - t_enter
    return round(max(total - rede, 0), 3), round(total, 3)


def sem_tempo(falhas):
    """As falhas que NÃO são de tempo. Pura. «não aceitou» fica: é bipe
    perdido, não lentidão."""
    return [f for f in falhas if "(limite" not in f]


def sob_mutacao():
    """Rodando DENTRO do `checar_mutacao` (4 cópias + auto-testes ao mesmo
    tempo na máquina)? Ali o tempo mede a carga, não o Studio (Operacional,
    26/12: saida 0,56 s e extratos 1,1 s só sob as fatias; sozinhas, 0,38 s e
    0,31 s). As mutações daqui reprovam por CONTAGEM e CONTEÚDO — o tempo é
    cobrado no `conferir`, onde a jornada roda sem as fatias."""
    # CHECAR_MUTACAO_EM_CURSO (26/12): o `_roda` do checar_mutacao — pré-checagem
    # e cada mutação — NÃO passa CHECAR_MUTACAO_NIVEL (ele é a marca de «não abra
    # processo», e mudá-la mexeria nos outros verificadores). Sem esta marca,
    # a regra acima nunca ligava na mutação de verdade: saida reprovou na
    # pré-checagem com mediana 0,51 s.
    return bool(os.environ.get("CHECAR_MUTACAO_NIVEL") or os.environ.get("CHECAR_MUTACAO_EM_CURSO"))


def _rodar_uma(nav, nome, porta, eans, pasta, _ET):
    # UMA SESSÃO POR JORNADA: o que uma deixou aberto não vira a condição da
    # seguinte.
    pg = nav.new_page(viewport={"width": 1400, "height": 1000})
    navegou = []
    pg.on("framenavigated", lambda f, pg=pg, n=navegou: n.append(f.url) if f == pg.main_frame else None)
    try:
        pg.goto(f"http://127.0.0.1:{porta}/?tela={TELA_DA_JORNADA.get(nome, 'estoque')}"
                + URL_DA_JORNADA.get(nome, ""))
        pg.wait_for_function("document.body.innerText.includes('JN_PASSADA=')", timeout=90000)
        pg.wait_for_timeout(1500)
        if nome == "saida":
            return jornada_saida(pg, navegou, eans)
        if nome == "rajada":
            return jornada_rajada(pg, navegou, eans)
        if nome == "desconhecido":
            return jornada_desconhecido(pg, navegou, eans, _ET.MODOS)
        if nome == "clique_no_meio":
            return jornada_clique_no_meio(pg, navegou, eans, _ET.MODOS)
        if nome == "trocas":
            return jornada_trocas(pg, navegou, eans, _ET.MODOS)
        if nome == "entrada":
            return jornada_entrada(pg, navegou, eans)
        if nome == "fila_timeout":
            return jornada_fila_timeout(pg, navegou, eans)
        if nome == "modo_ativo":
            return jornada_modo_ativo(pg, navegou, eans)
        if nome == "inventario":
            return jornada_inventario(pg, navegou, eans)
        if nome == "inventario_rajada":
            return jornada_inventario_rajada(pg, navegou, eans)
        if nome == "extratos":
            return jornada_extratos(pg, navegou, pasta)
        if nome == "seletor":
            return jornada_seletor(pg, navegou)
        if nome == "envios":
            return jornada_envios(pg, navegou)
        if nome == "anuncios":
            return jornada_anuncios(pg, navegou)
        if nome == "ean":
            return jornada_ean(pg, navegou, eans)
        return {"jornada": nome, "ok": False, "falhas": [f"jornada desconhecida: {nome}"],
                "recargas": None, "passos": []}
    except Exception as e:
        return {"jornada": nome, "ok": False,
                "falhas": [f"a jornada quebrou: {type(e).__name__}: {str(e)[:200]}"],
                "recargas": None, "passos": []}
    finally:
        if nome in JORNADAS_ESTOQUE:
            # A FILA DE VERDADE ESVAZIA ANTES DA PRÓXIMA: o gravador é do
            # processo, e envio que sobrasse cairia na planilha da jornada
            # seguinte (ou gastaria a falha armada dela).
            try:
                esperar_fila(Jornada(pg, "esvaziar a fila", []), ms=20000)
            except Exception:
                pass
        pg.close()


def main(so=None):
    _fs, _as = conferir_segmentados()
    # Pura: sob a mutação só o TEMPO sai; gravação, conteúdo e bipe perdido ficam.
    _f = ["salvar: 1.16 s (limite 1.0 s)", "60 lançamentos viraram 11 escritas",
          "saida: 2 passo(s) a tela não aceitou o bipe"]
    if sem_tempo(_f) != _f[1:]:
        _fs = _fs + ["sem_tempo() tirou mais (ou menos) que o tempo: " + str(sem_tempo(_f))]
    # Digitou em 1,0 s, a tela respondeu 0,2 s depois do Enter, 0,05 s de rede:
    # o bipe custou 0,15 s ao Studio. Contar da primeira tecla daria 1,15.
    if tempo_do_bipe(10.0, 11.0, 11.2, 0.05) != (0.15, 0.2) or tempo_do_bipe(1, 2, None, 0) != (None, None):
        _fs = _fs + ["tempo_do_bipe() não conta do Enter: " + str(tempo_do_bipe(10.0, 11.0, 11.2, 0.05))]
    print(("ok    " if not _fs else "FALHA ") + f"seletores: {len(segmentados())} segmented_control, "
          f"{len(SEGMENTADOS_PENDENTES)} de navegação ainda desmarcam (a base só desce)")
    for f in _fs + _as:
        print(f"        {f}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("PULADO: sem Playwright nesta máquina — as jornadas NÃO foram medidas.")
        return 1 if _fs else 0
    if not os.path.exists(CHROMIUM):
        print(f"PULADO: sem Chromium em {CHROMIUM} — as jornadas NÃO foram medidas.")
        return 1 if _fs else 0
    pasta = os.environ.get("JN_PASTA") or tempfile.mkdtemp(prefix="checar_jn_")
    caminho = os.path.join(pasta, "app.py")
    with open(caminho, "w", encoding="utf-8") as fh:
        fh.write(APP.format(raiz=RAIZ, n_prod=N_PRODUTOS, n_mov=N_MOVIMENTOS, nome=NOME_REAL, n_anu=N_ANUNCIOS, n_env=N_ENVIOS, lat_g=LAT_GRAVA, lat_l=LAT_LEITURA))
    porta = _porta_livre()
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", caminho, "--server.port", str(porta),
         "--server.headless", "true", "--browser.gatherUsageStats", "false",
         "--server.fileWatcherType", "none"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=pasta,
        env=dict(os.environ, FILA_ESTOQUE_DIR=os.path.join(pasta, "fila")))
    resultados = []
    try:
        sys.path.insert(0, RAIZ)
        import estoque_tela as _ET
        eans = []
        for i in range(N_PRODUTOS):
            corpo = f"789{i:09d}"
            s = sum(int(c) * (3 if k % 2 else 1) for k, c in enumerate(corpo))
            eans.append(corpo + str((10 - s % 10) % 10))
        with sync_playwright() as p:
            nav = p.chromium.launch(executable_path=CHROMIUM)
            for nome in (so or JORNADAS):
                r = _rodar_uma(nav, nome, porta, eans, pasta, _ET)
                if not r["ok"] and sob_mutacao():
                    r["tempo_sob_carga"] = [f for f in r["falhas"] if f not in sem_tempo(r["falhas"])]
                    r["falhas"] = sem_tempo(r["falhas"])
                    r["ok"] = not r["falhas"]
                if not r["ok"] and so_tempo(r["falhas"]):
                    # FALHA SÓ DE TEMPO SE REPETE UMA VEZ: o `conferir` roda os
                    # verificadores em paralelo, e uma passada lenta por carga
                    # da máquina não é defeito. Lenta duas vezes, reprova —
                    # com os dois tempos à vista.
                    r2 = _rodar_uma(nav, nome, porta, eans, pasta, _ET)
                    r2["primeira"] = r["falhas"]
                    r = r2
                r["chave"] = nome
                resultados.append(r)
            nav.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
    falhas = 0
    for r in resultados:
        ts = [p["s"] for p in r["passos"] if p.get("s") is not None and p["passo"].startswith("bipe")]
        num = (f" · bipes: mediana {sorted(ts)[len(ts) // 2]:.2f} s, pior {max(ts):.2f} s" if ts else "")
        cl = [f"{p['passo'].replace('clique ', '')} {p['s']:.2f} s" for p in r["passos"]
              if p.get("s") is not None and (p["passo"].startswith("clique") or p["passo"].startswith("arrastar"))]
        num += (" · " + ", ".join(cl)) if cl and not ts else ""
        conhecida = VERMELHAS_CONHECIDAS.get(r.get("chave"))
        if conhecida and not r["ok"]:
            print(f"CONHEC jornada {r['jornada']}{num} — vermelha conhecida: {conhecida}")
        else:
            print(("ok    " if r["ok"] else "FALHA ") + f"jornada {r['jornada']}{num}")
            falhas += not r["ok"]
        if conhecida and r["ok"]:
            print(f"        AVISO: ficou VERDE — a correção subiu; tire «{r['chave']}» de "
                  "VERMELHAS_CONHECIDAS")
        for f in r["falhas"]:
            print(f"        {f}")
        if r.get("tempo_sob_carga"):
            print("        (tempo não cobrado sob a mutação: " + "; ".join(r["tempo_sob_carga"]) + ")")
        if r.get("primeira"):
            print("        (repetida: na 1ª vez, " + "; ".join(r["primeira"]) + ")")
    if "--json" in sys.argv:
        print("JSON=" + json.dumps(resultados, ensure_ascii=False))
    print(f"\n{len(resultados)} jornada(s) · {falhas} com falha")
    return 1 if falhas or _fs else 0


if __name__ == "__main__":
    _so = [a for a in sys.argv[1:] if not a.startswith("--")]
    sys.exit(main(_so or None))
