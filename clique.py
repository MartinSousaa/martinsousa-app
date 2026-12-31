"""clique.py — clique em HTML que NÃO recarrega a página (27/10).

O DEFEITO QUE ISTO TIRA
-----------------------
As linhas do ranking de Produtos e os quadrados da meta de gastos eram links
`<a href="?…" target="_self">`. Clicar um link é NAVEGAR: o navegador joga a
página fora e carrega o Studio do zero — sessão nova, ~9 s de boot, a sub-aba
volta para o Painel, às vezes pede login, e o `_s` (o token de login) ia
dentro de cada link. Diagnóstico do dono pela extensão do Chrome, 27/10.

O protocolo deixou passar: `checar_tela` usa um Streamlit de mentira e só
conferia que o link existia no HTML; navegação de página ele não vê.

COMO FUNCIONA
-------------
O HTML continua desenhado igual; o elemento clicável ganha `data-clique`.
Para cada um existe um `st.button` escondido. Um script (uma vez por página)
escuta o clique no documento e aperta o botão do mesmo id — e um botão é um
rerun do Streamlit, com a sessão inteira de pé. Conferido num Streamlit 1.46
de verdade, com navegador: nenhuma navegação de página em quatro cliques.
"""
import hashlib

_SCRIPT = """<script>
// A ESCUTA MORA NA PÁGINA, NÃO NESTA CAIXINHA (28/10). Ela nascia aqui, na
// caixinha do componente — e a caixinha some quando a tela troca (do Painel
// para Produtos). Junto ia a escuta, enquanto a marca "já registrei" ficava
// na página: a tela nova não registrava de novo, e nenhum clique abria nada.
// Agora o código é avaliado NA PÁGINA (eval do pai) e vive tanto quanto ela.
const P = window.parent;
const CODIGO = "if (!window.__msPonteClique2) { window.__msPonteClique2 = true;" +
  " document.addEventListener('click', function (e) {" +
  "   var t = e.target.closest('[data-clique]'); if (!t) return;" +
  "   var b = document.querySelector('.st-key-clk_' + t.dataset.clique + ' button');" +
  "   if (b) { e.preventDefault(); b.click(); }" +
  " }, true); }";
try { P.eval(CODIGO); } catch (err) {
  // Sem eval na página: registra daqui, e troca a cada caixinha nova.
  if (P.__msPonteCliqueFn) P.document.removeEventListener('click', P.__msPonteCliqueFn, true);
  P.__msPonteCliqueFn = function (e) {
    const t = e.target.closest('[data-clique]'); if (!t) return;
    const b = P.document.querySelector('.st-key-clk_' + t.dataset.clique + ' button');
    if (b) { e.preventDefault(); b.click(); }
  };
  P.document.addEventListener('click', P.__msPonteCliqueFn, true);
}
</script>"""


def repor_selecao(chave, antes):
    """O `on_change` de todo seletor de NAVEGAÇÃO (`st.segmented_control`).

    Clicar no que já está marcado DESMARCA, e a tela caía sem nada aceso — no
    Estoque, na Entrada, e o próximo bipe virava ENTRADA (Testador, 25/12).
    Repõe o que estava. `antes` é o valor no DESENHO: no `on_change` o
    anterior já não existe. O mesmo padrão do `app.py` (`_repor_selecao`),
    num lugar só para os nove seletores que não o tinham.

    Uso: ``st.segmented_control(..., key=k, on_change=clique.repor_selecao,
    args=(k, valor_marcado))``. Sem `default=`: a chave escrita aqui e o
    `default` juntos dão o aviso amarelo (checar_interacao).
    """
    import streamlit as st
    if not st.session_state.get(chave):
        st.session_state[chave] = antes


# O RESTO DA TELA ANTERIOR (dono, 30/12: «a parte de cima já mostrava a
# Apuração e a de baixo ainda o Operacional»). Na passada da troca, o
# Streamlit deixa os elementos da tela velha marcados `data-stale="true"`
# (apagados) até o fim da passada nova — numa tela de 78 s, 78 s de duas
# telas juntas. O `st.empty()` do `_navegar` NÃO limpava isso (medido no
# Chromium: 29 de 29 linhas antigas visíveis). Esta regra, escrita só na
# passada da TROCA, esconde o resto; nas passadas seguintes ela não é
# escrita, e um clique na mesma tela não pisca nada.
ESCONDER_RESTO = ('<style>[data-testid="stMain"] [data-stale="true"]'
                  '{display:none}</style>')


def esconder_resto_da_tela_anterior(st_mod=None):
    """Chamar ANTES de desenhar a tela nova, e só na passada em que ela mudou."""
    if st_mod is None:
        import streamlit as st_mod
    st_mod.markdown(ESCONDER_RESTO, unsafe_allow_html=True)


def ident(grupo, chave):
    """O id do alvo: só letras e números, o que vira classe CSS sem susto. Pura."""
    return grupo + hashlib.md5(str(chave).encode("utf-8")).hexdigest()[:10]


def alvo(grupo, chave):
    """O atributo que torna um elemento HTML clicável. Pura."""
    return f'data-clique="{ident(grupo, chave)}"'


def botoes(grupo, chaves):
    """Desenha os botões escondidos do grupo e a ponte. A chave clicada, ou None.

    Chamar DEPOIS do HTML que tem os alvos, uma vez por grupo e por passada.
    O `streamlit` é buscado na hora, e não no import: quem troca o módulo
    (a conferência da tela) troca para todos.
    """
    import streamlit as st
    st.markdown('<style>[class*="st-key-clk_"]{display:none !important}</style>',
                unsafe_allow_html=True)
    clicada = None
    for ch in dict.fromkeys(chaves):
        i = ident(grupo, ch)
        with st.container(key=f"clk_{i}"):
            if st.button(i, key=f"bt_{i}"):
                clicada = ch
    _ponte()
    return clicada


def _ponte():
    """O script, numa caixinha de altura zero. Separado para a conferência
    da tela (sem navegador) poder trocá-lo."""
    try:
        import streamlit.components.v1 as _comp
        _comp.html(_SCRIPT, height=0)
    except Exception:
        pass   # sem a ponte o clique não abre, mas a tela não cai


if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    ok("ident: estável, curto e só com letras e números",
       ident("pa", "CANECA TÉRMICA") == ident("pa", "CANECA TÉRMICA")
       and ident("hg", "fin:MERCADORIA").isalnum() and len(ident("hg", "x")) == 12)
    ok("ident: grupos diferentes não se confundem", ident("pa", "x") != ident("hg", "x"))
    ok("alvo: o atributo que o script procura", alvo("hg", "saldo").startswith('data-clique="hg'))
    ok("o script aperta o botão do mesmo id, e não navega",
       "st-key-clk_" in _SCRIPT and "preventDefault" in _SCRIPT and "location" not in _SCRIPT)
    # botoes: um botão escondido por chave, e devolve a que foi apertada. O
    # Streamlit é trocado por um duplo que aperta o botão de "B"; a ponte
    # (o navegador) é medida de verdade em `checar_navegador.py`.
    import contextlib
    import sys as _sys_c
    import types as _types_c
    _chaves_vistas = []
    _st_falso = _types_c.ModuleType("streamlit")
    _st_falso.markdown = lambda *a, **k: None
    _st_falso.container = lambda key=None: (_chaves_vistas.append(key), contextlib.nullcontext())[1]
    _st_falso.button = lambda rot, key=None: key == "bt_" + ident("pa", "B")
    _real_st = _sys_c.modules.get("streamlit")
    _real_ponte = globals()["_ponte"]
    _sys_c.modules["streamlit"] = _st_falso
    globals()["_ponte"] = lambda: None
    try:
        _ap = botoes("pa", ["A", "B", "A"])
    finally:
        if _real_st is not None:
            _sys_c.modules["streamlit"] = _real_st
        globals()["_ponte"] = _real_ponte
    ok("botoes: devolve a chave apertada, um botão por chave (repetida não duplica)",
       _ap == "B" and len(_chaves_vistas) == 2)

    # NENHUM LINK PARA O PRÓPRIO STUDIO, em arquivo nenhum. Um `<a href>` com
    # `target="_self"` recarrega a página — o defeito de 27/10, que passou
    # pelo protocolo porque nenhum verificador abria navegador. Por AST, só
    # nos textos que o código MONTA: docstring e comentário que contam a
    # história não são o defeito.
    import ast as _ast_c
    import glob as _glob_c
    _achados = []
    _alvo_c = "target=" + '"_self"'   # em duas partes: a guarda não se acha
    for _arq in sorted(_glob_c.glob("*.py")):
        if _arq.startswith("checar_"):
            continue
        try:
            _arv = _ast_c.parse(open(_arq, encoding="utf-8").read())
        except SyntaxError:
            continue
        _docs = {id(n.value) for n in _ast_c.walk(_arv)
                 if isinstance(n, _ast_c.Expr) and isinstance(n.value, _ast_c.Constant)}
        for n in _ast_c.walk(_arv):
            if (isinstance(n, _ast_c.Constant) and isinstance(n.value, str)
                    and id(n) not in _docs and _alvo_c in n.value):
                _achados.append(f"{_arq}:{n.lineno}")
    ok(f"nenhum link que recarrega o Studio (target=_self): {_achados or 'nenhum'}",
       not _achados)
    # OS NOVE SELETORES DE NAVEGAÇÃO REPÕEM A SELEÇÃO (Testador, 25/12), por
    # AST: o `segmented_control` de cada chave tem `on_change=…repor_selecao`
    # e o 1º argumento é a MESMA chave; e repor de verdade, com a sessão.
    import ast as _ast_s, os
    _raiz = os.path.dirname(os.path.abspath(__file__))
    _nav = {"analise_metas.py": ["am_aba_sel"], "estoque_tela.py": ["est_modo", "est_sai_vista", "est_hist_dest"],
            "placar.py": ["pl_cartoes_vista"], "produtos_analise.py": ["pa_periodo", "pa_plat"],
            "promocoes_ml.py": ["pml_aba"], "relogio_ponto.py": ["ponto_aba"],
            "promocoes_tela.py": ["promo_plat"]}
    _sem = []
    for _arq, _chs in _nav.items():
        _arv = _ast_s.parse(open(os.path.join(_raiz, _arq), encoding="utf-8").read())
        _vistos = {}
        for n in _ast_s.walk(_arv):
            if isinstance(n, _ast_s.Call) and getattr(n.func, "attr", "") == "segmented_control":
                kw = {k.arg: k.value for k in n.keywords}
                if "key" in kw and isinstance(kw["key"], _ast_s.Constant):
                    _rep = ("repor_selecao" in _ast_s.unparse(kw.get("on_change", _ast_s.Constant(None)))
                            and "args" in kw and _ast_s.unparse(kw["args"]).startswith(f"({kw['key'].value!r},"))
                    _vistos[kw["key"].value] = _rep and "default" not in kw
        _sem += [f"{_arq}:{c}" for c in _chs if not _vistos.get(c)]
    ok(f"os 10 seletores de navegação repõem a seleção, sem default= (faltam: {_sem or 'nenhum'})", not _sem)
    import streamlit as _st_s
    _o_ss = getattr(_st_s, "session_state", None)
    try:
        _st_s.session_state = {"est_modo": None}
        repor_selecao("est_modo", "⬆ Saída")
        _r1 = _st_s.session_state["est_modo"]
        _st_s.session_state = {"est_modo": "📊 Estoque cadastrado"}
        repor_selecao("est_modo", "⬆ Saída")
        _r2 = _st_s.session_state["est_modo"]
    finally:
        if _o_ss is None:
            del _st_s.session_state
        else:
            _st_s.session_state = _o_ss
    ok("repor_selecao: clique no marcado (vazio) volta ao de antes; troca de verdade fica",
       _r1 == "⬆ Saída" and _r2 == "📊 Estoque cadastrado")
    # O RESTO DA TELA ANTERIOR (30/12): o `_navegar` do app chama a regra na
    # passada da TROCA, antes de desenhar a página — e só nela. (O efeito no
    # navegador mede o `checar_navegador`.)
    _arv_n = _ast_s.parse(open(os.path.join(_raiz, "app.py"), encoding="utf-8").read())
    _fn_n = next(n for n in _ast_s.walk(_arv_n) if isinstance(n, _ast_s.FunctionDef) and n.name == "_navegar")
    _src_n = _ast_s.unparse(_fn_n)
    ok("o _navegar esconde o resto da tela anterior só na troca, antes de desenhar a nova",
       "esconder_resto_da_tela_anterior" in _src_n
       and _src_n.index("esconder_resto_da_tela_anterior") < _src_n.index("medir_pagina")
       and "if _trocou" in _src_n)
    _md_n = []
    esconder_resto_da_tela_anterior(type("S", (), {"markdown": lambda *a, **k: _md_n.append((a, k))}))
    ok("a regra esconde SÓ o que o Streamlit marcou como resto, e só na área da página",
       _md_n and '[data-testid="stMain"] [data-stale="true"]' in _md_n[0][0][0]
       and "display:none" in _md_n[0][0][0] and _md_n[0][1].get("unsafe_allow_html") is True)
    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
