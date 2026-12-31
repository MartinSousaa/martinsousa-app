"""promocoes_tela.py — Operacional › 🏷️ Promoções (dono, 30/12).

«Se ali é para as promoções, coloque Shopee e Mercado Livre dentro do mesmo
campo. Não nomeie o campo como Promoções ML, nomeie como Promoções. E lá
dentro coloque a opção de Mercado Livre e Shopee.»

Um seletor no topo, e cada plataforma desenha a tela que já existia:
  Mercado Livre → `promocoes_ml.pagina` (a antiga aba «🏷️ Promoções ML»);
  Shopee        → `shopee_tela.pagina_promocoes` (a parte 3 da aba «🛍️ Shopee»).
Nenhum dado novo: só reorganizar. Só a plataforma escolhida roda (nada de
`st.tabs`, que roda todas a cada clique — checar_interacao). Rede só nos
botões de leitura de cada uma.
"""
import importlib

import streamlit as st

# {rótulo do seletor: (módulo, função)} — a ordem é a do seletor.
PLATAFORMAS = {
    "Mercado Livre": ("promocoes_ml", "pagina"),
    "Shopee": ("shopee_tela", "pagina_promocoes"),
}
CHAVE = "promo_plat"


def pagina(usuario_logado=None):
    import clique
    ss = st.session_state
    if ss.get(CHAVE) not in PLATAFORMAS:  # ANTES do widget: escrever depois derruba a tela
        ss[CHAVE] = next(iter(PLATAFORMAS))
    # Clicar na plataforma já escolhida desmarca: `clique.repor_selecao` repõe
    # (o mesmo dos outros seletores de navegação — um nome, uma resposta).
    # A chave por extenso (e não CHAVE): a guarda dos seletores de navegação
    # (`clique.py`, por AST) confere a chave do widget e a do repor_selecao.
    esc = st.segmented_control("Plataforma", list(PLATAFORMAS), key="promo_plat",
                               on_change=clique.repor_selecao, args=("promo_plat", ss[CHAVE]),
                               label_visibility="collapsed") or ss[CHAVE]
    modulo, funcao = PLATAFORMAS[esc]
    getattr(importlib.import_module(modulo), funcao)(usuario_logado)


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__" and "--autoteste" in __import__("sys").argv:
    import sys
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    import gestao as _ge
    import promocoes_ml as _pml
    import shopee_tela as _sht
    ok("o seletor aponta para as telas que existem (ML e Shopee)",
       all(callable(getattr(importlib.import_module(m), f, None)) for m, f in PLATAFORMAS.values())
       and list(PLATAFORMAS) == ["Mercado Livre", "Shopee"])
    ok("o menu do Operacional chama «🏷️ Promoções», e «Promoções ML» saiu",
       "🏷️ Promoções" in _ge.SUBTELAS_OPERACIONAL
       and not any("Promoções ML" in r for r in _ge.SUBTELAS_OPERACIONAL)
       and "🛍️ Shopee" in _ge.SUBTELAS_OPERACIONAL)

    # A PÁGINA DE VERDADE num duplo: o que cada plataforma desenha.
    class _St:
        def __init__(s, clicado=None):
            s.session_state, s.query_params, s.clicado, s.feito = {}, {}, clicado, []
        def segmented_control(s, rot, opcoes, key=None, **k):
            s.feito.append(("seletor", tuple(opcoes)))
            if s.clicado is not None:
                s.session_state[key] = s.clicado
            return s.session_state.get(key)
        def __getattr__(s, nome):
            return lambda *a, **k: s.feito.append((nome, str(a[0]) if a else ""))
    _orig = (st, _pml.st, _sht.st, _pml.pagina, _sht.pagina_promocoes)
    _chamou = []
    try:
        _pml.pagina = lambda u: _chamou.append(("ML", u))
        _sht.pagina_promocoes = lambda u: _chamou.append(("Shopee", u))
        _d = _St()
        globals()["st"] = _d
        pagina("Léo")
        ok("sem escolha: nasce no Mercado Livre (o que a aba antiga mostrava)", _chamou == [("ML", "Léo")])
        _d.clicado = "Shopee"
        pagina("Léo")
        ok("clicar Shopee desenha SÓ as promoções da Shopee", _chamou[-1] == ("Shopee", "Léo") and len(_chamou) == 2)
        import clique as _clq
        _d.clicado = None
        _orig[0].session_state[CHAVE] = None    # o segmented_control desmarcado…
        _clq.repor_selecao(CHAVE, "Shopee")     # …e o on_change dele, com o valor do desenho
        _d.session_state[CHAVE] = _orig[0].session_state[CHAVE]
        pagina("Léo")
        ok("clicar na plataforma já escolhida não a desmarca (fica na Shopee)",
           _chamou[-1] == ("Shopee", "Léo") and _d.session_state[CHAVE] == "Shopee")
    finally:
        globals()["st"] = _orig[0]
        _pml.pagina, _sht.pagina_promocoes = _orig[3], _orig[4]

    # O LINK SALVO (aba_op=🏷️ Promoções ML) cai na aba nova — pela função de
    # verdade do Operacional, com o `navegar` recebendo o que o app recebe.
    _g = _ge.st
    try:
        for antiga in ("🏷️ Promoções ML", "🏷️ Promoções"):
            _d = _St()
            # O link salvo entra pelo update (o teste não é tela: não grava navegação).
            _d.query_params.update(aba_op=antiga)
            _ge.st = _d
            _rec = {}
            _ge.pagina_operacional("Léo", navegar=lambda pags, chave: _rec.update(pags=pags, chave=chave))
            ok(f"link com «{antiga}» abre «🏷️ Promoções»",
               _d.query_params["aba_op"] == "🏷️ Promoções" and _d.query_params["aba_op"] in _rec["pags"]
               and _rec["chave"] == "aba_op")
        _d = _St()
        _d.session_state["_nav_aba_op"] = _d.session_state["_nav_aba_op__widget"] = "🏷️ Promoções ML"
        _ge.st = _d
        _ge.pagina_operacional("Léo", navegar=lambda pags, chave: None)
        ok("sessão aberta na aba antiga também passa para a nova (antes do seletor)",
           _d.session_state["_nav_aba_op"] == _d.session_state["_nav_aba_op__widget"] == "🏷️ Promoções")
        _d = _St()
        _d.query_params.update(aba_op="🛍️ Shopee")
        _ge.st = _d
        _ge.pagina_operacional("Léo", navegar=lambda pags, chave: None)
        ok("os outros links do Operacional ficam como estão", _d.query_params["aba_op"] == "🛍️ Shopee")
    finally:
        _ge.st = _g
    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
