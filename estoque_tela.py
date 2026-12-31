"""estoque_tela.py — a tela do Estoque (Operacional › 📦 Estoque), 11/11.

O dono aprovou seis layouts, um por vez. Esta é a PARTE 1 — Entrada e
cadastro. As outras partes têm o lugar delas no seletor de cima e dizem, na
própria tela, que ainda estão sendo construídas — aba vazia calada seria
pior que aviso.

O FLUXO DA ENTRADA, COMO O DONO DESENHOU
----------------------------------------
1. A tela abre só com a barra, e o cursor já nasce nela.
2. Bipou um código CADASTRADO → abre a ficha: foto, as variações (cada uma
   com o nome que ele escreveu e o quanto está entrando) e as variações de
   quantidade. Confirmou → volta para a barra.
3. Bipou um código que NÃO existe → "Cadastrar como produto novo?".
   Sim abre o cadastro com o código já preenchido; Não volta para a barra.
4. Produto sem código (óculos) → o Studio gera o código e a etiqueta.
5. Bipou de novo o MESMO código com a ficha aberta → abre "nova variação":
   é assim que se cadastram as três posições da bailarina.
"""
import html as _html

import streamlit as st

import estoque as E

# A TROCA NO FORNECEDOR entre a Saída e a Quebra (dono, 25/11). Os índices
# abaixo saíram de MODOS[n] para o NOME: inserir uma aba não muda mais qual
# tela cada índice abre.
MODO_TROCA = "🔁 Troca no fornecedor"
MODO_BAIXA = "✖ Quebra · Descarte · Devolução"
MODO_CADASTRADO = "📊 Estoque cadastrado"
MODO_PAINEL = "📈 Painel"
# A CONTAGEM VIROU INVENTÁRIO (dono, 15/12): corrige o estoque NA HORA. E o
# SKU ganhou aba própria, antes do Painel. Os dois pelo NOME, como os outros.
MODO_INVENTARIO = "📱 Inventário"
MODO_SKU = "🏷️ SKU"
MODOS = ("⬇ Entrada", "⬆ Saída", MODO_TROCA, MODO_BAIXA,
         "🧩 Kits", MODO_CADASTRADO, MODO_INVENTARIO, MODO_SKU, MODO_PAINEL)
EM_CONSTRUCAO = {}

# O BIPE VAI PARA A BARRA, ESTEJA O CURSOR ONDE ESTIVER (dono, 11/11).
#
# O leitor é um teclado: ele "digita" o código no campo que tem o cursor e
# aperta Enter. Com o cursor na QUANTIDADE, o 6 que a pessoa tinha escrito
# viraria 67891234567895 — e o Enter confirmaria. A escuta abaixo reconhece o
# bipe pela VELOCIDADE (gente não digita 6 teclas a menos de 40 ms cada),
# devolve ao campo o que ele tinha antes, e entrega o código à barra.
#
# Mora NA PÁGINA (eval do pai), como a ponte do `clique.py`: a caixinha do
# componente some quando a tela troca, e a escuta iria junto. Registra UMA
# vez, e não faz nada em tela que não tem a barra.
#
# CAMPO DE CÓDIGO FICA COM O BIPE (Testador e dono, 25/12): bipar em «Incluir
# outro código de barras» mandava o código à barra, fechava o quadro e — no
# Inventário — CONFIRMAVA a contagem do produto anterior. Campo cujo rótulo ou
# dica fala de código, EAN, SKU, pedido ou bipe é feito para receber o código:
# a escuta não toca nele. Pelo RÓTULO, e não por lista de chaves: o próximo
# campo de código nasce coberto (Forma 1). O auto-teste confere, por AST, que
# todo campo de texto do Estoque que fala disso casa com esta regra.
ROTULO_DE_CODIGO = r"c[óo]digo|\bEAN\b|\bSKU\b|pedido|bipe"
_ESCUTA = r"""
if (!window.__msBipe) { window.__msBipe = true;
  var buf = '', t0 = 0, ult = 0, alvo = null, antes = null;
  var RX_COD = new RegExp(ROTULO_JS, 'i');
  var eCodigo = function (el) {
    if (!el || (el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA')) return false;
    return RX_COD.test((el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('placeholder') || ''));
  };
  var poe = function (el, v) {
    var proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement : HTMLInputElement;
    Object.getOwnPropertyDescriptor(proto.prototype, 'value').set.call(el, v);
    el.dispatchEvent(new Event('input', {bubbles: true}));
  };
  // UM BIPE DE CADA VEZ (25/12). Medido no Chromium, com o código de antes:
  // bipe que chega com a passada do anterior ainda rodando SE PERDE — 6 de
  // 10 gravados, a um bipe por segundo. O Streamlit não junta dois envios
  // da mesma barra. Então o bipe entra numa fila AQUI, no navegador, e o
  // próximo só vai quando a passada do anterior chegou ao fim da página: a
  // marca `.ms-fim-passada` (`pagina`) muda de número. Sem marca na página,
  // vai na hora, como antes. 20 s sem a marca mudar: solta a fila (nunca
  // reenvia — reenviar o que pode ter gravado dobraria a saída).
  var fila = [], esperando = null, enviando = false;
  var marca = function () {
    var m = document.querySelector('.ms-fim-passada');
    return m ? m.getAttribute('data-n') : null;
  };
  var mandar = function () {
    if (esperando) {
      if (marca() === esperando.n && performance.now() - esperando.t < 20000) return;
      esperando = null;
    }
    var barra = document.querySelector('.st-key-est_bipe input');
    if (!fila.length || !barra) return;
    var codigo = fila.shift(), n = marca();
    esperando = n === null ? null : {n: n, t: performance.now()};
    enviando = true;
    barra.focus(); poe(barra, codigo);  // rola de propósito: a ficha do bipe abre logo abaixo da barra
    // O Enter vai DEPOIS de a barra receber o código, numa volta à parte:
    // medido no Chromium, com o Enter na mesma volta o campo que perdeu o
    // foco (a quantidade) gravava primeiro e o bipe se perdia.
    setTimeout(function () {
      var b = document.querySelector('.st-key-est_bipe input') || barra;
      if (b.value !== codigo) poe(b, codigo);
      b.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', code: 'Enter',
        keyCode: 13, which: 13, bubbles: true}));
      // E o campo perde o foco: o Streamlit grava o texto ao sair do
      // campo. Medido: com outra passada em curso (a da quantidade que
      // perdeu o foco) o Enter sintético era ignorado, e o bipe ficava
      // parado na barra. A barra volta a ter o foco na passada seguinte.
      b.blur();
      enviando = false;
    }, 60);
  };
  setInterval(mandar, 40);
  document.addEventListener('keydown', function (e) {
    var barra = document.querySelector('.st-key-est_bipe input');
    if (!barra) { buf = ''; return; }
    if (document.activeElement !== barra && eCodigo(document.activeElement)) { buf = ''; return; }
    var agora = performance.now();
    if (e.key === 'Enter') {
      var bipe = buf.length >= 6 && (ult - t0) / Math.max(buf.length - 1, 1) < 40;
      // TAMBÉM COM O CURSOR NA BARRA (25/12): com a Saída respondendo em
      // ~0,2 s, a limpeza da barra (a passada do bipe anterior) chegava NO
      // MEIO do próximo código — medido no Chromium, a 4 bipes/s: um bipe
      // virou "00048" (cortado) e outro dois códigos grudados. O código é o
      // que veio na rajada do leitor, e não o que sobrou no campo.
      if (bipe) {
        e.preventDefault(); e.stopPropagation();
        if (alvo && alvo !== barra && antes !== null && 'value' in alvo) poe(alvo, antes);
        fila.push(buf); mandar();
      }
      buf = ''; return;
    }
    if (!e.key || e.key.length !== 1) return;
    // BIPE EM ANDAMENTO: a tecla não entra na barra, só no código que está
    // chegando (25/12). Medido no Chromium: o leitor digitava o PRÓXIMO
    // código na barra enquanto o anterior ia, e o `blur` gravava o pedaço
    // ("789000000", desconhecido).
    if ((esperando || enviando || fila.length) && document.activeElement === barra) e.preventDefault();
    if (agora - ult > 60) {
      buf = ''; t0 = agora; alvo = document.activeElement;
      antes = (alvo && 'value' in alvo) ? alvo.value : null;
    }
    buf += e.key; ult = agora;
  }, true);
}
"""

# Parte 3: o motivo da baixa.
MOTIVOS = {"💔 Quebra": E.QUEBRA, "🗑 Descarte": E.DESCARTE, "🎁 Doação": E.DOACAO,
           "↩ Devolução": E.DEVOLUCAO}
NOME_MOTIVO = {E.QUEBRA: "Quebra", E.DESCARTE: "Descarte", E.DOACAO: "Doação",
               E.DEVOLUCAO: "Devolução"}

# Saída (Parte 2): para onde vai o que foi bipado.
DESTINOS = {"🛒 Venda": E.VENDA, "🚚 Envio para o Full": E.ENVIO_FULL}

import json as _json_rx
_ESCUTA = _ESCUTA.replace("ROTULO_JS", _json_rx.dumps(ROTULO_DE_CODIGO))

_FOCO = """<script>
// O cursor volta para a barra de bipe depois de cada passada — a não ser que
// a pessoa esteja digitando em outro campo (a quantidade, o nome). Roubar o
// foco de quem digita trocaria o número que ela estava escrevendo.
(function () {
  try { window.parent.eval(ESCUTA); } catch (err) {}
  // O foco se dá NA PÁGINA (eval do pai), e não daqui: medido no Chromium
  // (04/12), o foco pedido de dentro da caixinha do componente, sem
  // clique, é ignorado em silêncio — o cursor ficava no menu e a barra
  // nascia sem foco. Pela página ele pega, como a escuta acima.
  try { window.parent.eval(FOCAR); } catch (err) {}
})();
/*NONCE*/
</script>"""

_FOCAR = r"""
(function () {
  const d = document;
  setTimeout(function () {
    const i = d.querySelector('.st-key-est_bipe input');
    const a = d.activeElement;
    // Radio, caixinha e botão não são "digitar": o seletor de modo fica com
    // o foco depois do clique, e a barra precisa voltar a tê-lo.
    const texto = ['text', 'number', 'search', 'email', 'tel', 'password', ''];
    const digitando = a && a !== d.body && ((a.tagName === 'INPUT' &&
                      texto.indexOf(a.type || '') >= 0 && a !== i) ||
                      a.tagName === 'TEXTAREA' || a.isContentEditable);
    // preventScroll (dono, 13/11): o foco voltava e o navegador rolava a
    // tela até a barra — digitar a quantidade lá embaixo e clicar fora
    // jogava a pessoa para o topo. O leitor digita na barra do mesmo jeito.
    if (i && !digitando) i.focus({preventScroll: true});
  }, 40);
})();
"""


# ── peças puras de desenho ───────────────────────────────────────────────────

def _esc(t):
    return _html.escape(str(t or ""))


def foto_html(foto_id, lado=64):
    """A miniatura do Drive, ou o quadrado vazio. Pura."""
    import gdrive
    url = gdrive.url_thumbnail(foto_id, 300) if foto_id else None
    base = (f"width:{lado}px;height:{lado}px;border-radius:10px;flex:none;"
            f"background:#555;object-fit:cover")
    if url:
        return f'<img src="{_esc(url)}" style="{base}">'
    return (f'<div style="{base};display:flex;align-items:center;justify-content:center;'
            f'font-size:10px;color:#ccc">sem foto</div>')


def cabecalho_html(variacoes, saldo, codigo):
    """O topo da ficha: foto, nome, código do fornecedor, custo, registro. Pura."""
    p = variacoes[0]
    total = sum(saldo.get((v["id"], E.FISICO), 0) for v in variacoes)
    n = len(variacoes)
    var_txt = f" · {n} variações" if n > 1 or str(p.get("variacao") or "").strip() else ""
    custo = f'{E.numero(p.get("custo")):,.2f}'.replace(",", "X").replace(".", ",").replace("X", ".")
    sku = E.normalizar_sku(p.get("sku"))
    sku_txt = (f' · SKU {_esc(sku)}' if sku else ' · <span style="color:#f0c060">sem SKU</span>')
    if E.normalizar_sku(p.get("sku_atacado")):
        sku_txt += (f' · atacado {_esc(E.normalizar_sku(p.get("sku_atacado")))} '
                    f'{_rs(E.custo_de(p, E.ATACADO))}')
    forn_txt = f' · {_esc(p.get("fornecedor"))}' if str(p.get("fornecedor") or "").strip() else ""
    return (f'<div style="display:flex;gap:14px;align-items:center;margin:4px 0 10px">'
            f'{foto_html(E.foto_principal(p), 88)}<div>'
            f'<div style="font-size:11px;color:#4CC38A;font-weight:800;letter-spacing:.12em">'
            f'✓ JÁ CADASTRADO · {_esc(codigo)}</div>'
            f'<div style="font-size:20px;font-weight:800">{_esc(p.get("nome"))}</div>'
            f'<div style="font-size:13px;color:#9AA3AE">{_esc(p.get("codigo_fornecedor") or "—")}'
            f'{forn_txt} · custo R$ {custo}{sku_txt}{var_txt} · em estoque: {total}</div>'
            f'<div style="font-size:13px;color:#9AA3AE">registrado em '
            f'{_esc(str(p.get("registrado_em") or "")[:10])} · '
            f'<span style="color:#f0c060">a idade conta daqui</span></div></div></div>')


def estoque_txt(saldo, pid):
    """'em estoque: físico 4 · Full ML1 2 · Full Shopee 1 1'. Pura."""
    partes = [f"físico {saldo.get((pid, E.FISICO), 0)}"]
    partes += [f"{nome} {saldo[(pid, loc)]}" for loc, nome in E.FULLS.items() if saldo.get((pid, loc))]
    return "em estoque: " + " · ".join(partes)


def receita_txt(k, por_id):
    """'1× Braço para cima · 1× Sentada' de um código gerado. Pura."""
    return " · ".join(f'{q}× {E.nome_completo(por_id.get(pid, {})) or "?"}'
                      for pid, q in E.itens_do_codigo(k).items())


# ── estado ───────────────────────────────────────────────────────────────────

# ── O CRONÔMETRO DO BIPE (Triagem, 28/12) ───────────────────────────────────
# Dono: «estou dando baixa e ainda está extremamente lento». A bancada dizia
# 0,2-0,3 s; em produção ninguém tinha medido. Cada bipe escreve UMA linha no
# stdout (o log do Railway), do início do callback ao FIM da passada — a
# página inteira, com o menu e o chat, porque quem fecha é o fim do `app.py`
# (`fechar_cronometro`). Sem dado pessoal: tempos e o modo. Só registra; não
# muda nada do que o bipe faz.
import time as _tm_crono

CHAVE_CRONO_BIPE = "_est_crono_bipe"


def _crono_inicio():
    import cronometro as _cr
    st.session_state[_cr.CHAVE_GATILHO] = "bipe"
    st.session_state[CHAVE_CRONO_BIPE] = {"t0": _tm_crono.perf_counter(), "etapas": {},
                                         "modo": str(st.session_state.get("est_modo") or "")}


class _etapa:
    """`with _etapa("carregar"):` — soma o tempo no bipe em curso (se houver)."""

    def __init__(self, nome):
        self.nome = nome

    def __enter__(self):
        self.t = _tm_crono.perf_counter()
        return self

    def __exit__(self, *_e):
        cr = st.session_state.get(CHAVE_CRONO_BIPE)
        if isinstance(cr, dict) and "t_cb" not in cr:
            cr["etapas"][self.nome] = cr["etapas"].get(self.nome, 0.0) + _tm_crono.perf_counter() - self.t
        return False


ETAPAS_DO_BIPE = ("carregar", "itens", "enfileirar", "saldos", "aviso")


def _modo_no_log(modo):
    """O modo numa palavra só: o log é `chave=valor` separado por espaço, e
    «⬆ Saída» partiria a linha em dois campos. Pura."""
    return "_".join(str(modo or "-").split()) or "-"


def linha_do_bipe(cr, t_fim):
    """A linha do log de um bipe. Pura. render = do fim do callback ao fim da
    passada (o redesenho da página inteira)."""
    ms = lambda s: int(round(max(s, 0.0) * 1000))
    t_cb = cr.get("t_cb", t_fim)
    partes = [f"total={ms(t_fim - cr['t0'])}ms"]
    partes += [f"{e}={ms(cr['etapas'].get(e, 0.0))}ms" for e in ETAPAS_DO_BIPE]
    partes += [f"render={ms(t_fim - t_cb)}ms", f"modo={_modo_no_log(cr.get('modo'))}"]
    return "BIPE_TEMPO " + " ".join(partes)


def fechar_cronometro(t0_passada=None):
    """No FIM do app.py: imprime a linha do bipe desta passada (o detalhe; a
    passada de qualquer tela tem a linha PASSADA, do app.py). Nunca levanta."""
    try:
        cr = st.session_state.pop(CHAVE_CRONO_BIPE, None)
        if isinstance(cr, dict) and cr.get("visto"):
            print(linha_do_bipe(cr, _tm_crono.perf_counter()), flush=True)
    except Exception:
        pass


def _ao_bipar():
    """O leitor terminou o bipe (Enter). Guarda o código e limpa a barra.

    Roda como callback, ANTES de a barra ser desenhada de novo — é o único
    momento em que o Streamlit deixa trocar o valor dela.

    A BARRA TAMBÉM PROCURA (dono, 12/11: "em todas as opções de estoque seja
    possível procurar o produto por qualquer informação"). Código cadastrado
    age como bipe, igual antes. Qualquer outra coisa — nome, SKU, código do
    fornecedor, pedaço do código de barras — vira busca, e o produto achado
    é ESCOLHIDO com um clique (`_escolheu`), que age como o bipe dele.
    """
    ss = st.session_state
    bruto = " ".join(str(ss.get("est_bipe", "")).split())
    ss["est_bipe"] = ""
    ss.pop("est_procura", None)
    cod = E.limpar_codigo(bruto)
    if not cod:
        return
    _crono_inicio()
    try:
        _ao_bipar_cod(ss, bruto, cod)
    finally:
        cr = ss.get(CHAVE_CRONO_BIPE)
        if isinstance(cr, dict):
            cr["t_cb"] = _tm_crono.perf_counter()


def _ao_bipar_cod(ss, bruto, cod):
    try:
        with _etapa("carregar"):
            lido = E.carregar()
        prods, _m, codigos = lido
    except Exception:
        lido, prods, codigos = None, None, []
    if prods is not None and not eh_codigo_cadastrado(prods, codigos, cod) and procurar(bruto):
        # A tela vai junto: o resultado vale só onde foi procurado.
        ss["est_procura"] = {"texto": bruto, "modo": ss.get("est_modo"),
                             "eans": [p.get("ean") for p in buscar_produtos(prods, bruto)]}
        return
    _despachar(cod, lido)


def procurar(bruto):
    """Este texto é BUSCA (e não um código novo para cadastrar)? Pura.

    Código de barras de verdade é só número e tem 8 dígitos ou mais: esse,
    desconhecido, continua oferecendo o cadastro. Letra, espaço, hífen ou
    número curto é busca.
    """
    c = E.limpar_codigo(bruto)
    return bool(c) and not (c.isdigit() and len(c) >= 8)


def eh_codigo_cadastrado(prods, codigos, cod):
    """O código é de um produto ou de um código gerado (kit, quantidade)? Pura."""
    return bool(E.do_codigo(prods, cod) or E.codigo_gerado(codigos, cod))


def _escolheu(ean):
    """Clique num produto achado pela busca da barra: age como o bipe dele."""
    st.session_state.pop("est_procura", None)
    _despachar(E.limpar_codigo(ean))


def _despachar(cod, lido=None):
    """O que o bipe faz, em cada tela. `lido`: o `E.carregar()` que quem
    chamou já fez NESTA passada (o bipe da Saída não lê duas vezes)."""
    ss = st.session_state
    # Qualquer bipe, em qualquer modo, encerra a pergunta do kit: ela vale só
    # para a unidade que acabou de sair.
    ss.pop("est_kit_pergunta", None)
    if ss.get("est_modo") == "⬆ Saída":
        _bipe_na_saida(cod, lido)
        return
    if ss.get("est_modo") == MODO_TROCA:
        ss["est_tr_cod"] = cod
        ss.pop("est_tr_var", None)
        return
    if ss.get("est_modo") == MODO_BAIXA:
        ss["est_bx_cod"] = cod
        ss.pop("est_bx_var", None)
        return
    if ss.get("est_modo") == "🧩 Kits":
        _bipe_no_kit(cod)
        return
    if ss.get("est_modo") == MODO_INVENTARIO:
        _bipe_na_contagem(cod)
        return
    if cod == ss.get("est_lido") and not ss.get("est_cadastrar"):
        ss["est_nova_var"] = True        # bipou de novo o mesmo: nova variação
        return
    _limpar_ficha()
    ss["est_lido"] = cod


def _limpar_ficha():
    ss = st.session_state
    for k in [k for k in ss.keys() if str(k).startswith(("est_q_", "est_n_", "est_cq_", "est_cad_s",
                                                         "est_cad_c", "est_ed_", "est_cad_forn",
                                                         "est_cad_n", "est_cad_q", "est_cad_t",
                                                         "est_cad_v", "est_cad_m"))]:
        del ss[k]
    # «Esta compra é» volta a vir SEM nada marcado a cada produto (15/12).
    for k in ("est_lido", "est_cadastrar", "est_sem_codigo", "est_nova_var",
              "est_imprimir", "est_origem_entra"):
        ss.pop(k, None)


def _voltar():
    _limpar_ficha()
    _voltar_ao_modo()


# CÓDIGO DESCONHECIDO EM QUALQUER TELA (dono, 11/11, pelo iPhone): a Contagem
# dizia "não está cadastrado" e parava — o cadastro só existia na Entrada. Agora
# toda tela que bipa oferece cadastrar ali mesmo, e volta para onde estava.
def _ir_cadastrar(cod):
    ss = st.session_state
    volta = ss.get("est_modo")
    _limpar_ficha()
    if volta and volta != MODOS[0]:
        ss["est_volta_modo"] = volta
    ss["est_modo"] = MODOS[0]
    ss["est_lido"] = cod
    ss["est_cadastrar"] = True


def _voltar_ao_modo():
    """Depois do cadastro (ou do cancelar), volta para a tela de onde veio.

    O seletor de modo já foi desenhado quando o cadastro grava: trocar o valor
    dele agora o Streamlit recusa. Fica pendente e é aplicado no começo da
    próxima passada, antes de o seletor existir.
    """
    ss = st.session_state
    volta = ss.pop("est_volta_modo", None)
    if volta:
        ss["est_modo_pendente"] = volta


def _mostrar_procura():
    """Os produtos achados pelo texto digitado na barra. Clique = bipe."""
    ss = st.session_state
    pr = ss.get("est_procura")
    if not pr or pr.get("modo") != ss.get("est_modo"):
        return
    try:
        prods = E.carregar()[0]
    except Exception:
        return
    por_ean = {E.limpar_codigo(p.get("ean")): p for p in E.ativos(prods)}
    achados = [por_ean[E.limpar_codigo(e)] for e in pr["eans"] if E.limpar_codigo(e) in por_ean]
    if not achados:
        st.warning(f"Nada encontrado com «{pr['texto']}» — procure por nome, SKU, código do "
                   "fornecedor ou código de barras.")
        return
    st.caption(f"Achados com «{pr['texto']}» — clique em «Escolher» (age como o bipe dele):")
    # EM CARTÕES, TRÊS POR LINHA, COM FOTO E SKU (dono, 25/11): a faixa da
    # largura toda mostrava só o texto — sem a peça na mão, a foto é o que
    # confirma que é ela.
    for i in range(0, len(achados), ACHADOS_POR_LINHA):
        cols = st.columns(ACHADOS_POR_LINHA)
        for c, p in zip(cols, achados[i:i + ACHADOS_POR_LINHA]):
            with c.container(border=True):
                st.markdown(cartao_achado_html(p), unsafe_allow_html=True)
                st.button("Escolher", key=f"est_pr_{E.limpar_codigo(p.get('ean'))}", on_click=_escolheu,
                          args=(p.get("ean"),), use_container_width=True)


ACHADOS_POR_LINHA = 3


def cartao_achado_html(p):
    """Foto, nome, SKU (varejo e atacado) e códigos do produto achado. Pura."""
    skus = " · ".join(f"{r} <b>{_esc(v)}</b>" for r, v in
                      (("SKU", E.normalizar_sku(p.get("sku"))), ("SKU at.", E.normalizar_sku(p.get("sku_atacado"))))
                      if v) or '<span style="color:#E5534B">sem SKU</span>'
    cods = " · ".join(_esc(x) for x in (str(p.get("codigo_fornecedor") or "").strip(),
                                         E.limpar_codigo(p.get("ean"))) if x)
    return (f'<div style="display:flex;gap:10px;align-items:center">{foto_html(E.foto_principal(p), 64)}'
            f'<div style="min-width:0;line-height:1.35"><div style="font-weight:800;font-size:14px">'
            f'{_esc(E.capitalizar(p.get("nome")))}</div>'
            f'<div style="font-size:12px">{skus}</div>'
            f'<div style="font-size:11px;color:#9AA3AE">{cods}</div></div></div>')


def _mostrar_desconhecido():
    ss = st.session_state
    _mostrar_procura()
    cod = ss.pop("est_desconhecido", None)
    if not cod:
        return
    st.error(f"Código {cod} não está cadastrado.")
    st.button("➕ Cadastrar este código", key="est_cad_desc", type="primary",
              on_click=_ir_cadastrar, args=(cod,))


def _avisar(msg, erro=False):
    st.session_state["est_aviso"] = (msg, erro)


def foto_da_tela(foto, nome):
    """(foto_id, aviso) de um campo de foto. O aviso NÃO vai para st.warning:
    toda gravação aqui termina em st.rerun(), que apagava o aviso — sobrava
    só o «✓ salvo», e a foto que o Drive recusou parecia salva (17/11). Quem
    chama junta o aviso à mensagem de `_avisar`, que sobrevive ao rerun."""
    if foto is None:
        return "", ""
    fid, erro = E.salvar_foto(foto.getvalue(), nome)
    if not erro:
        return fid or "", ""
    return fid or "", ("⚠ FOTO: " + erro) if fid else ("⚠ A FOTO NÃO FOI SALVA: " + erro)


def _com_foto(msg, aviso_foto):
    """Junta o aviso da foto à mensagem e põe a mensagem em vermelho. Pura."""
    return (msg + " · " + aviso_foto, True) if aviso_foto else (msg, False)


def _quando():
    import placar_core as _pc
    return _pc.agora_br().strftime("%d/%m/%Y %H:%M")


# ── ações (callbacks) ────────────────────────────────────────────────────────

def _local_da_entrada():
    nome = st.session_state.get("est_onde_entra") or "Físico"
    return next((k for k, v in E.FULLS.items() if v == nome), E.FISICO)


FALTA_ORIGEM = "Escolha se esta compra é Varejo ou Atacado (logo abaixo da quantidade): nada foi gravado."


def origem_escolhida():
    """A pessoa clicou em Varejo ou Atacado no «Esta compra é»?"""
    return st.session_state.get("est_origem_entra") in ("Varejo", "Atacado")


def _origem_da_entrada():
    return E.ATACADO if st.session_state.get("est_origem_entra") == "Atacado" else E.VAREJO


def origem_provavel(variacoes, movs):
    """«Varejo» ou «Atacado»: de onde vêm as peças que o produto TEM. Pura.
    Só atacado em estoque → Atacado; o resto → Varejo (o de sempre)."""
    ids = {v.get("id") for v in variacoes}
    q = {E.VAREJO: 0, E.ATACADO: 0}
    for (pid, _loc, o), n in E.saldos_por_origem(movs or []).items():
        if pid in ids and o in q:
            q[o] += n
    return "Atacado" if q[E.ATACADO] > 0 and q[E.VAREJO] <= 0 else "Varejo"


def _origem_da_variacao_nova(propria):
    """A origem das peças da variação nova. Na ficha da Entrada vale o «Esta
    compra é» de cima; no Estoque cadastrado e no «✎ editar» da Entrada,
    que não têm esse campo, vale o do próprio quadro (dono, 26/11: «está
    acusando não ter SKU de varejo, mas cadê a opção de varejo ou atacado?»)."""
    if not propria:
        return _origem_da_entrada()
    return E.ATACADO if st.session_state.get("est_var_origem") == "Atacado" else E.VAREJO


def renomeacoes(variacoes, digitados):
    """{id: {"variacao": nome}} só das variações cujo nome a pessoa MUDOU. Pura.

    O campo MOSTRA o nome capitalizado (dono, 13/11). Comparar o que está no
    campo com o gravado cru renomeava a variação na planilha a cada
    CONFIRMAR, sem ninguém ter mexido no nome (o @ pegou: «Braço para cima»
    virou «Braço para Cima»). Renomear é o texto diferente do que a tela
    mostrou."""
    out = {}
    for v in variacoes:
        mostrado = E.capitalizar(str(v.get("variacao") or "").strip())
        novo = str(digitados.get(v["id"]) if digitados.get(v["id"]) is not None else mostrado).strip()
        if novo and novo != mostrado:
            out[v["id"]] = {"variacao": novo}
    return out


def entrada_sem_preco(itens, origem):
    """A frase que BLOQUEIA a entrada, ou "" (dono, 25/11: sem SKU e custo
    da origem, o estoque não tem preço). `itens` = [(variação, qtd)]. Pura."""
    faltas = [(v, E.falta_preco(v, origem)) for v, q in itens if int(q or 0) > 0]
    faltas = [(v, f) for v, f in faltas if f]
    if not faltas:
        return ""
    outra = E.ATACADO if origem == E.VAREJO else E.VAREJO
    return ("Entrada BLOQUEADA — sem preço no " + origem + ": "
            + "; ".join(f"«{E.nome_completo(v)}» não tem {f}" for v, f in faltas)
            + f". Cadastre no produto (Estoque cadastrado ou ✎ editar) e dê a entrada de novo"
            + f" — ou, se a peça é de {outra}, troque a entrada para {outra}.")


def _confirmar_entrada(variacoes, quem):
    ss = st.session_state
    import cronometro as _cr
    ss[_cr.CHAVE_GATILHO] = "entrada_manual"       # a linha PASSADA do log (28/12)
    try:
        itens = [(v, int(ss.get(f"est_q_{v['id']}", 0) or 0)) for v in variacoes]
        renomes = renomeacoes(variacoes, {v["id"]: ss.get(f"est_n_{v['id']}") for v in variacoes})
        local = _local_da_entrada()
        if any(q for _v, q in itens) and not origem_escolhida():
            _avisar(FALTA_ORIGEM, True)
            return
        origem = _origem_da_entrada()
        trava = entrada_sem_preco(itens, origem)
        if trava:
            _avisar(trava, True)
            return
        linhas = E.linhas_de_entrada(itens, quem, _quando(), local=local, origem=origem)
        if not linhas and not renomes:
            _avisar("Nada para gravar: todas as quantidades estão em zero.", True)
            return
        E.atualizar_produtos(renomes)
        E.enfileirar_movimentos(linhas)
        total = sum(q for _v, q in itens)
        _avisar(f"✓ Entrada gravada no {E.NOME_LOCAL[local]}: {total} peça(s) de {variacoes[0].get('nome')}"
                f" · {origem}."
                if linhas else "✓ Nomes das variações atualizados.")
        _limpar_ficha()
    except Exception as e:
        _avisar(f"Não gravei a entrada — a planilha respondeu: {e}", True)


def _desfazer(lote, quem):
    try:
        _p, movs, _c = E.carregar()
        linhas = E.linhas_que_desfazem(lote, movs, quem, _quando())
        if not linhas:
            _avisar("Isso já tinha sido desfeito.", True)
            return
        # Sempre pela fila (29/12): o lote desfeito pode estar nela, e o
        # desfazer vai ATRÁS dele — direto, chegaria à planilha antes.
        E.enfileirar_movimentos(linhas)
        _avisar("↶ Desfeito: o estoque voltou ao que era antes.")
    except Exception as e:
        _avisar(f"Não desfiz — a planilha respondeu: {e}", True)


# ── blocos da tela ───────────────────────────────────────────────────────────

def _barra(saida=False, camera_ao_lado=False):
    # A CÂMERA EM TODA TELA QUE BIPA (dono, 11/11: "está acrescentando o
    # scanner pelo celular na aba de entrada?"). Ela morava só na Contagem —
    # a Forma 1 desta base. Mora aqui, junto da barra, e a chave é uma só:
    # ligada numa tela, continua ligada ao trocar de tela.
    # NA SAÍDA A CÂMERA FICA PEQUENA, À DIREITA DA BARRA, na mesma linha
    # (dono, 11/12, layout aprovado) — `_camera_da_saida`. Nas outras telas,
    # em cima, como era.
    if camera_ao_lado:
        return _barra_da_saida()
    if st.toggle("📷 Usar a câmera do celular", key="est_cam"):
        import streamlit.components.v1 as _comp
        _comp.html(_CAMERA, height=330)
    _campo_do_bipe(False)


def _barra_da_saida():
    """A barra da Saída com a câmera pequena à direita (dono, 11/12). O campo
    e a escuta do bipe são os MESMOS da `_barra` (`_campo_do_bipe`)."""
    c2 = _campo_do_bipe(True)
    if c2.toggle("📷 câmera do celular", key="est_cam"):
        import streamlit.components.v1 as _comp
        _comp.html(_CAMERA, height=330)


def _campo_do_bipe(saida):
    """O campo do bipe e a escuta que devolve o cursor a ele. Um só, para a
    barra de todas as telas. Devolve a coluna da direita."""
    c1, c2 = st.columns([4, 1.3], vertical_alignment="center")
    with c1:
        st.text_input("Bipe ou digite o código de barras", key="est_bipe",
                      on_change=_ao_bipar,
                      placeholder=("🟢 pronto para bipar — não precisa clicar aqui" if saida
                                   else "▌ bipe o código…"),
                      label_visibility="collapsed")
    with c2:
        if not saida and st.button("➕ Produto sem código", key="est_btn_semcod", use_container_width=True,
                     help="Óculos e o que mais vier sem código: o Studio gera e imprime."):
            _limpar_ficha()
            st.session_state["est_sem_codigo"] = True
            st.session_state["est_cadastrar"] = True
    try:
        import streamlit.components.v1 as _comp
        st.session_state["_est_nonce"] = st.session_state.get("_est_nonce", 0) + 1
        import json as _json
        _comp.html(_FOCO.replace("NONCE", str(st.session_state["_est_nonce"]))
                   .replace("ESCUTA", _json.dumps(_ESCUTA))
                   .replace("FOCAR", _json.dumps(_FOCAR)), height=0)
    except Exception:
        pass
    return c2


def _rot_col(txt):
    """O rótulo de uma coluna da lista de variações. Pura."""
    return f'<div style="font-size:12px;color:#9AA3AE;font-weight:700">{_esc(txt)}</div>'


def _abrir_nova_variacao(onde=True):
    """`onde` = de QUEM é o quadro aberto: True na ficha e no Estoque
    cadastrado (como sempre); o prefixo do produto no «✎ editar» da Entrada
    (25/11). Um quadro aberto num lugar não é gravado pelo Salvar do outro."""
    st.session_state["est_nova_var"] = onde


def _ficha(variacoes, saldo, codigos, por_id, quem, movs=None):
    """A ficha do produto JÁ cadastrado (dono, 13/11): abre como o bipe da
    vez da saída — o quadro grande à esquerda, as últimas entradas à direita."""
    cod = st.session_state["est_lido"]
    principal, lateral = st.columns([1.15, 1])
    with lateral:
        with st.container(border=True):
            _ultimas(movs or [], por_id, quem)
    with principal:
        _ficha_principal(variacoes, saldo, codigos, por_id, quem, cod)


def _ficha_principal(variacoes, saldo, codigos, por_id, quem, cod):
    st.markdown(ficha_entrada_html(variacoes, saldo, cod), unsafe_allow_html=True)
    # LOGO ABAIXO DO QUADRO (dono, 16/11): «não tem botão para editar o SKU,
    # incluir SKU de varejo… foto e tudo mais». Tinha — no fim da página,
    # depois do CONFIRMAR, fora da tela. Edição que ninguém acha não existe.
    _editar_produto(variacoes, quem)
    sem_nome = len(variacoes) == 1 and not str(variacoes[0].get("variacao") or "").strip()
    # ALINHADO (dono, 13/11): os rótulos ficam numa linha de cabeçalho só, e
    # cada linha tem um campo de UMA altura por coluna — com o rótulo
    # «entrando» em cima do número, ele descia e não batia com o nome.
    larg = [0.7, 3, 1.3, 1.4]
    # Respiro (dono, 13/11): o cabeçalho colava no quadro verde.
    st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
    cab = st.columns(larg)
    cab[1].markdown(_rot_col("Variação" if not sem_nome else "Produto"), unsafe_allow_html=True)
    cab[2].markdown(_rot_col("Em estoque"), unsafe_allow_html=True)
    cab[3].markdown(_rot_col("Entrando"), unsafe_allow_html=True)
    for v in variacoes:
        c0, c1, c2, c3 = st.columns(larg, vertical_alignment="center")
        c0.markdown(foto_html(v.get("foto_id"), 54), unsafe_allow_html=True)
        if sem_nome:
            c1.markdown(f'**{_esc(E.capitalizar(v.get("nome")))}**')
        else:
            c1.text_input("Nome da variação", value=E.capitalizar(str(v.get("variacao") or "")),
                          key=f"est_n_{v['id']}", label_visibility="collapsed")
        c2.markdown(_esc(estoque_txt(saldo, v["id"]).replace("em estoque: ", "")))
        c3.number_input("entrando", min_value=0, step=1, value=None,
                        key=f"est_q_{v['id']}", label_visibility="collapsed")
    # VAREJO OU ATACADO LOGO ABAIXO DA QUANTIDADE (dono, 25/11): lá embaixo,
    # depois do «Onde está entrando», passava sem ninguém trocar — e a peça
    # entrava no tipo errado. Fica colado no número, alinhado à direita.
    _, c_or = st.columns([larg[0] + larg[1], larg[2] + larg[3]])
    # SEM NADA MARCADO (dono, 15/12): o «Varejo» que já vinha escolhido
    # passava sem ninguém olhar. Sem escolher, a entrada não grava e avisa.
    c_or.segmented_control("Esta compra é", ["Varejo", "Atacado"], key="est_origem_entra",
                           help="Cada uma tem o seu SKU e o seu custo. Na saída, o varejo sai primeiro.")
    # Logo abaixo da última variação (dono, 13/11), e o quadro dela abre ali
    # — com respiro: o botão encostava na foto da última linha.
    st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)
    st.button("➕ Nova variação", key="est_nova_var_b", on_click=_abrir_nova_variacao)
    _nova_variacao(variacoes, quem)
    st.segmented_control("Onde está entrando", ["Físico"] + list(E.FULLS.values()), default="Físico",
                         key="est_onde_entra",
                         help="Produto que JÁ está no Full e não dá para bipar: escolha o Full e digite a quantidade.")
    total = sum(int(st.session_state.get(f"est_q_{v['id']}", 0) or 0) for v in variacoes)
    valor = sum(int(st.session_state.get(f"est_q_{v['id']}", 0) or 0) * E.custo_de(v, _origem_da_entrada())
                for v in variacoes)
    st.markdown(f"total entrando: **{total} peça(s) · R\\$ "
                f"{valor:,.2f}**".replace(",", "X").replace(".", ",").replace("X", "."))
    c2, c3 = st.columns([2, 1])
    c2.button("CONFIRMAR ENTRADA", key="est_confirmar", type="primary",
              use_container_width=True, on_click=_confirmar_entrada,
              args=(variacoes, quem))
    c3.button("Voltar", key="est_voltar", use_container_width=True, on_click=_voltar)

    _variacoes_de_quantidade(variacoes, codigos, por_id, quem)


def blocos_de_variacao(blocos):
    """([(nome, qtd, foto)], erro) dos quadros de variação nova. Pura.

    Quadro todo vazio é ignorado (o «➕» a mais que ninguém preencheu).
    Quadro com quantidade ou foto e sem nome é erro: a peça não tem para
    onde ir. Nome repetido entre os quadros também.
    """
    fora, vistos = [], set()
    for n, (nome, qtd, foto) in enumerate(blocos, start=1):
        nome = " ".join(str(nome or "").split())
        qtd = int(qtd or 0)
        if not nome:
            if qtd or foto is not None:
                return [], f"Variação {n}: falta o nome."
            continue
        if nome.lower() in vistos:
            return [], f"A variação «{nome}» está escrita duas vezes."
        vistos.add(nome.lower())
        fora.append((nome, qtd, foto))
    if not fora:
        return [], "Escreva o nome da variação."
    return fora, ""


def _ch_var(campo, i):
    """A chave do quadro `i`. A rodada (`est_var_k`) muda ao salvar: os
    quadros nascem vazios, inclusive o da foto, que não se apaga à mão."""
    return f"est_var_{campo}_{st.session_state.get('est_var_k', 0)}_{i}"


def _mais_um_quadro_de_variacao():
    st.session_state["est_var_n"] = int(st.session_state.get("est_var_n") or 1) + 1


def pai_sem_nome(variacoes):
    """A linha SEM nome de um produto que tem variações com nome — o
    «produto em si», que não é peça de verdade. None se não há. Pura."""
    sem = [v for v in variacoes if not str(v.get("variacao") or "").strip()]
    com = [v for v in variacoes if str(v.get("variacao") or "").strip()]
    return sem[0] if len(sem) == 1 and (com or len(variacoes) == 1) else None


def _zerar_pai(pai, quem):
    """Zera o produto sem nome e o tira da lista: o estoque passa a ser o das
    variações. Devolve o aviso. Efeito: grava. Produto que entra num kit não
    é tocado — o kit tiraria peça de uma linha que sumiu."""
    _p, movs, codigos = E.carregar()
    if E.kits_com(codigos, pai["id"]):
        return (f"«{E.nome_completo(pai)}» entra num kit: o estoque dele NÃO foi zerado — "
                "troque o kit para as variações primeiro.")
    zera = E.linhas_de_zerar(pai, movs, quem, _quando(), "zerado: o estoque passou para as variações")
    if zera:
        E.enfileirar_movimentos(zera)
    E.atualizar_produtos({pai["id"]: {"ativo": "0"}})
    n = -sum(int(m["qtd"]) for m in zera)
    return f"o produto sem variação foi zerado ({n} peça(s)) — o estoque agora é o das variações"


def _zerar_pai_agora(pai, quem):
    try:
        _avisar("✓ " + _zerar_pai(pai, quem))
    except Exception as e:
        _avisar(f"Não zerei — a planilha respondeu: {e}", erro=True)


def _fechar_nova_variacao():
    ss = st.session_state
    ss.pop("est_nova_var", None)
    ss.pop("est_var_origem", None)
    ss["est_var_n"] = 1
    ss["est_var_k"] = int(ss.get("est_var_k") or 0) + 1


def _nova_variacao(variacoes, quem, sufixo_ed="", botoes=True, onde=True, origem_propria=False):
    # Abre pelo botão «➕ Nova variação» ou bipando o mesmo código de novo.
    ss = st.session_state
    if ss.get("est_nova_var") != onde:
        return
    with st.container(border=True):
        st.markdown("**➕ Nova variação** — escreva o nome e tire a foto")
        # VÁRIAS DE UMA VEZ (dono, 17/11: «cadastrei a primeira, tem que ter
        # um botão Nova Variação para já cadastrar a próxima sem ter que
        # salvar e abrir novamente»). Sem `st.form`: o «➕» acrescenta um
        # quadro sem perder o que foi digitado nos outros. Um campo de nome
        # só: «a primeira já é a variação» — o produto que existe fica igual.
        n = int(ss.get("est_var_n") or 1)
        for i in range(n):
            c1, c2, c3 = st.columns([2, 1, 2], vertical_alignment="bottom")
            c1.text_input("Nome da variação (posição, cor…)" if i == 0 else f"Variação {i + 1}",
                          key=_ch_var("nome", i))
            c2.number_input("Quantidade entrando", min_value=0, step=1, value=None, key=_ch_var("qtd", i))
            c3.file_uploader("Foto", type=None, key=_ch_var("foto", i))
        st.button("➕ Mais uma variação", key="est_var_mais", on_click=_mais_um_quadro_de_variacao)
        if origem_propria:
            # VAREJO OU ATACADO AQUI MESMO (dono, 26/11): fora da ficha da
            # Entrada não há o «Esta compra é» de cima. Nasce de onde o
            # produto já tem peça; a trava cobra o SKU e o custo DESTA origem.
            try:
                _pv = origem_provavel(variacoes, E.carregar()[1])
            except Exception:
                _pv = "Varejo"
            ss.setdefault("est_var_origem", _pv)
            st.segmented_control("Esta compra é", ["Varejo", "Atacado"], key="est_var_origem",
                                 help="De qual compra vieram as peças das variações novas. A entrada "
                                      "exige o SKU e o custo desta origem no produto.")
        if not botoes:            # dentro do quadro do produto: o «Salvar tudo» grava
            return
        a, b = st.columns(2)
        a.button("Salvar variação" if n == 1 else f"Salvar as {n} variações", key="est_var_salvar",
                 type="primary", use_container_width=True,
                 on_click=_salvar_produto, args=(variacoes, quem, sufixo_ed))
        # Clicou errado (dono, 17/11): sair sem salvar.
        b.button("Cancelar", key="est_var_cancelar", use_container_width=True,
                 on_click=_fechar_nova_variacao)


def _fechar_ed_entrada():
    """Fecha o «✎ editar» da entrada (Cancelar, ou depois de salvar)."""
    st.session_state["est_ent_ed"] = None


def _pf_ed(variacoes, sufixo):
    """O prefixo das chaves do «✎ Editar» deste produto nesta tela."""
    return f"est_ed_{E.limpar_codigo(variacoes[0].get('ean'))}{sufixo}_"


def _iniciais_ed(p0):
    """O que os campos do «✎ Editar» mostram ao abrir, como texto. Pura."""
    return {"sku": str(p0.get("sku") or ""),
            # Só atacado (dono, 16/11): o custo base É o do atacado; mostrado
            # como «Custo varejo», parecia cadastrado sozinho.
            "custo": ("" if E.so_atacado(p0) else f'{E.numero(p0.get("custo")):.2f}'.replace(".", ",")),
            "sku_at": str(p0.get("sku_atacado") or ""),
            "custo_at": (f'{E.numero(p0.get("custo_atacado")):.2f}'.replace(".", ",")
                         if str(p0.get("custo_atacado") or "").strip() else ""),
            "nome": str(p0.get("nome") or ""), "fornecedor": str(p0.get("fornecedor") or ""),
            "forn": str(p0.get("codigo_fornecedor") or "")}


def edicao_mudou(iniciais, digitados, tem_foto):
    """O «✎ Editar» tem alguma coisa para gravar? Pura. Sem mudança, o
    «Salvar» das variações não regrava o produto (nem cobra SKU dele)."""
    return tem_foto or any(str(digitados.get(k) or "").strip() != str(v or "").strip()
                           for k, v in iniciais.items())


def sem_variacao(variacoes):
    """O produto é UMA peça sem nome de variação? Pura."""
    return len(variacoes) == 1 and not str(variacoes[0].get("variacao") or "").strip()


def _ch_foto_ed(pf):
    return f"{pf}foto_{st.session_state.get(pf + 'k', 0)}"


def _editar_produto(variacoes, quem, sufixo="", aberto=False, fechar=False, saldo=None, entrada=None):
    """O cadastro inteiro do produto. `sufixo` separa as chaves: o mesmo
    produto pode estar aberto na ficha E no «✎ editar» das últimas entradas
    na mesma tela (dono, 17/11) — chave repetida derruba a tela.

    SEM `st.form` (dono, 17/11: «coloquei a foto do produto e das variações
    e cliquei em salvar, só salvou o da variação»). Dentro de um form o que
    se digita só existe depois do botão DELE; agora os campos ficam na
    sessão e os dois «Salvar» (este e o das variações) gravam tudo."""
    ss = st.session_state
    # NO ESTOQUE CADASTRADO, UM QUADRO SÓ (dono, 17/11: «tem que estar tudo
    # em um quadrado só para alterar tudo que preciso e salvar uma vez só no
    # final»): produto, foto de capa, cada variação (nome e foto) e as
    # variações novas — um «Salvar tudo».
    painel = saldo is not None
    # A QUANTIDADE DA ENTRADA DENTRO DO QUADRO (dono, 18/11: «abre o campo de
    # estoque em cima… eu desço para o campo das informações e não acho o
    # estoque»): no «✎ editar» da Entrada, quantidade e produto num quadro só,
    # com um «Salvar» só.
    caixa = (st.container(border=True) if painel or entrada else
             st.expander("✎ Editar produto — SKU varejo e atacado, custo, nome, fornecedor, foto",
                         expanded=aberto))
    with caixa:
        p0 = variacoes[0]
        pf = _pf_ed(variacoes, sufixo)
        ss[pf + "painel"] = painel
        if entrada:
            _quantidades_da_entrada(entrada)
        if painel:
            st.markdown("**✎ Produto** — altere o que precisar e salve tudo de uma vez no fim")
            # O CÓDIGO À VISTA (dono, 17/11: «cadastrei sem código, o sistema
            # gerou um, preciso vê-lo… preciso gerar um kit com ele»).
            _cod = E.limpar_codigo(p0.get("ean"))
            c_a, c_b = st.columns([3, 1], vertical_alignment="center")
            c_a.markdown(f"Código de barras **{_esc(_cod)}**"
                         + (" · gerado pelo Studio" if eh_codigo_do_studio(_cod) else ""))
            if c_b.toggle("🖨 Etiqueta", key=f"{pf}etq"):
                _etiqueta(_cod, E.capitalizar(p0.get("nome")))
            _codigos_do_painel(p0, pf)
            _acoes_do_produto(variacoes, pf, quem, saldo)
        ini = _iniciais_ed(p0)
        # A chave leva o código: dois produtos abertos em seguida não dividem
        # o que foi digitado em um.
        for k in ("nome", "fornecedor", "forn"):
            ss.setdefault(pf + k, ini[k])
        ss[pf + "ini"] = ini
        # A mesma linha do cadastro, 30% · 40% · 30% (dono, 23/11).
        e1, e2, e3 = st.columns([3, 4, 3])
        e1.text_input("Código do fornecedor", key=pf + "forn")
        e2.text_input("Produto", key=pf + "nome")
        e3.text_input("Fornecedor", key=pf + "fornecedor", placeholder="nome do fornecedor")
        # SKU e custo embaixo da linha do produto, como no cadastro. SEM
        # variação, o estoque varejo/atacado vai NA LINHA DO SKU (dono, 15/12);
        # com variação, cada uma tem a sua linha embaixo.
        estoques = None
        if painel and sem_variacao(variacoes):
            v0 = variacoes[0]
            try:
                _so = E.saldos_por_origem(E.carregar()[1])
            except Exception:
                _so = {(pid, loc, E.VAREJO): q for (pid, loc), q in saldo.items()}
            ss.setdefault(_ch_vq(pf, v0["id"]), int(_so.get((v0["id"], E.FISICO, E.VAREJO), 0)))
            ss.setdefault(_ch_vqa(pf, v0["id"]), int(_so.get((v0["id"], E.FISICO, E.ATACADO), 0)))
            estoques = {"sku": _ch_vq(pf, v0["id"]), "sku_at": _ch_vqa(pf, v0["id"])}
        _campos_sku(pf, {k: ini[k] for k in ("sku", "custo", "sku_at", "custo_at")}, estoques=estoques)
        if painel:
            # SÓ O BOTÃO (dono, 15/12): sem a caixa grande de arrastar.
            st.markdown(CSS_UPLOAD_COMPACTO.replace("{chave}", _ch_foto_ed(pf))
                        + CSS_UPLOAD_COMPACTO.replace(".st-key-{chave}", f"[class*='st-key-{pf}vf_']"),
                        unsafe_allow_html=True)
            st.file_uploader("Trocar foto do produto (a que aparece na lista)", type=None, key=_ch_foto_ed(pf))
            if str(p0.get("foto_produto") or "").strip():
                st.checkbox("🗑 Tirar a foto do produto (salvar sem ela)", key=_ch_rmcapa(pf))
            _variacoes_do_painel(variacoes, saldo, quem, pf)
        elif len(variacoes) > 1:
            # COM VARIAÇÕES, TODAS AS FOTOS À VISTA (dono, 23/11: «cadê a
            # opção de editar as fotos quando dou entrada e clico em editar»):
            # a capa e a de cada variação, como no cadastro — não mais um
            # «trocar a foto de» que troca uma por vez.
            _fotos_por_variacao_ed(variacoes, pf)
        else:
            st.file_uploader("Nova foto (opcional)", type=None, key=_ch_foto_ed(pf))
            if str(p0.get("foto_id") or "").strip():
                st.checkbox("🗑 Tirar a foto atual (salvar sem ela)", key=_ch_rmcapa(pf))
        if entrada:
            # VARIAÇÃO NOVA NO «✎ editar» DA ENTRADA (dono, 25/11: cadastrou,
            # clicou em editar e não tinha como pôr variação). O mesmo quadro
            # da ficha, gravado pelo «Salvar alterações» daqui.
            st.button("➕ Nova variação", key=f"{pf}nova_var", on_click=_abrir_nova_variacao, args=(pf,))
            _nova_variacao(variacoes, quem, sufixo, botoes=False, onde=pf, origem_propria=True)
        a, b = st.columns(2)
        a.button("💾 Salvar tudo" if painel else "Salvar alterações", key=f"{pf}salvar", type="primary",
                 use_container_width=True,
                 on_click=_salvar_produto, args=(variacoes, quem, sufixo, fechar, entrada))
        # Cancelar (dono, 17/11): os campos voltam ao que está gravado.
        b.button("Cancelar", key=f"{pf}cancelar", use_container_width=True,
                 on_click=_cancelar_edicao, args=(pf, fechar))


def _fotos_por_variacao_ed(variacoes, pf):
    """A capa e uma linha por variação (foto atual · nome · anexar), no
    «✎ editar» da Entrada. As chaves são as do Estoque cadastrado
    (`_ch_foto_ed`, `_ch_vf`): `_salvar_produto` grava as duas do mesmo jeito."""
    p0 = variacoes[0]
    # Os anexos numa linha só, como no cadastro: com 3+ variações a caixa de
    # arrastar de cada uma empurrava o «Salvar» para longe.
    st.markdown(CSS_UPLOAD_COMPACTO.replace(".st-key-{chave}", f"[class*='st-key-{pf}']"),
                unsafe_allow_html=True)
    c0, c1 = st.columns([0.6, 4.8], vertical_alignment="center")
    c0.markdown(foto_html(E.foto_principal(p0), 44), unsafe_allow_html=True)
    c1.file_uploader("Foto do produto (capa, a que aparece na lista)", type=None, key=_ch_foto_ed(pf))
    if str(p0.get("foto_produto") or "").strip():
        c1.checkbox("🗑 Tirar a foto do produto (salvar sem ela)", key=_ch_rmcapa(pf))
    for v in variacoes:
        c0, c1, c2 = st.columns([0.6, 2.4, 2.4], vertical_alignment="center")
        c0.markdown(foto_html(v.get("foto_id"), 44), unsafe_allow_html=True)
        c1.markdown(_esc(str(v.get("variacao") or E.nome_completo(v))))
        c2.file_uploader("Foto da variação", type=None, key=_ch_vf(pf, v["id"]),
                         label_visibility="collapsed")
        if str(v.get("foto_id") or "").strip():
            c2.checkbox("🗑 tirar a foto", key=_ch_vrm(pf, v["id"]))


def _ch_cod(pf, campo):
    """As chaves dos códigos de barras do produto no Estoque cadastrado. A
    rodada (`pf + "k"`) muda ao salvar: os campos nascem vazios."""
    return f"{pf}cod_{campo}_{st.session_state.get(pf + 'k', 0)}"


def _codigos_do_painel(p0, pf):
    """Trocar o código de barras e ter OUTROS códigos para o mesmo produto
    (dono, 25/11: fornecedor com dois CNPJs traz a mesma peça com outro
    código). Grava no «💾 Salvar tudo», com o resto do produto."""
    extras = E.extras_do_produto(p0)
    with st.expander(f"🔢 Códigos de barras — trocar ou incluir outro ({1 + len(extras)} hoje)",
                     expanded=bool(extras)):
        st.text_input("Trocar o código de barras principal por", key=_ch_cod(pf, "novo"),
                      placeholder="bipe ou digite o código certo — vazio mantém o atual")
        if extras:
            st.markdown("**Outros códigos deste produto** — bipar qualquer um cai aqui")
            for x in extras:
                a, b = st.columns([4, 1], vertical_alignment="center")
                a.markdown(f"`{_esc(x['ean'])}`" + (f" · código do fornecedor **{_esc(x['forn'])}**"
                                                     if x["forn"] else ""))
                b.checkbox("tirar", key=_ch_cod(pf, "rm_" + x["ean"]))
        # QUANTOS QUISER (dono, 26/11: «tenho que poder clicar em incluir mais
        # um EAN» — uma cor, um código, um cadastro só). Cada clique abre mais
        # uma linha; tudo grava junto no «💾 Salvar tudo».
        for i in range(_linhas_de_ean(pf, st.session_state.get)):
            a, b = st.columns(2)
            a.text_input("Incluir outro código de barras", key=_ch_cod(pf, _campo_ean("extra", i)),
                         placeholder="bipe ou digite o código", label_visibility="visible" if i == 0 else "collapsed")
            b.text_input("Código do fornecedor desse código", key=_ch_cod(pf, _campo_ean("forn", i)),
                         placeholder="opcional", label_visibility="visible" if i == 0 else "collapsed")
        st.button("➕ Incluir mais um EAN", key=_ch_cod(pf, "mais_btn"), on_click=_mais_um_ean, args=(pf,))


def _campo_ean(campo, i):
    """A 1ª linha guarda a chave de sempre; as do «➕» ganham o número."""
    return campo if i == 0 else f"{campo}{i}"


def _linhas_de_ean(pf, ler):
    return max(1, int(ler(_ch_cod(pf, "n_ean")) or 1))


def _mais_um_ean(pf):
    st.session_state[_ch_cod(pf, "n_ean")] = _linhas_de_ean(pf, st.session_state.get) + 1


def codigos_digitados(p0, pf, ler):
    """(novo principal, novo extra, código do fornecedor, [a tirar], [(extra,
    fornecedor) das linhas do «➕»]) como a tela deixou. Pura (`ler` =
    session_state.get)."""
    mais = [(ler(_ch_cod(pf, _campo_ean("extra", i))) or "", ler(_ch_cod(pf, _campo_ean("forn", i))) or "")
            for i in range(1, _linhas_de_ean(pf, ler))]
    return (ler(_ch_cod(pf, "novo")) or "", ler(_ch_cod(pf, "extra")) or "",
            ler(_ch_cod(pf, "forn")) or "",
            [x["ean"] for x in E.extras_do_produto(p0) if ler(_ch_cod(pf, "rm_" + x["ean"]))],
            [m for m in mais if any(str(c or "").strip() for c in m)])


def _ch_qe(lote, i):
    return f"est_ent_q_{lote}_{i}"


def _quantidades_da_entrada(entrada):
    """As quantidades desta entrada, no topo do quadro do produto."""
    lote, linhas = entrada
    st.markdown("**✎ Quantidade que entrou** — 0 tira a linha da entrada")
    for i, m, p in linhas:
        onde = E.NOME_LOCAL.get(m.get("local"), "físico") if m.get("local") != E.FISICO else "físico"
        a, b = st.columns([3, 1.2], vertical_alignment="center")
        a.markdown(f'{_esc(E.nome_completo(p) or "produto apagado")} · {_esc(onde)} · '
                   f'{_esc(E.origem_de(m))}')
        b.number_input("quantidade certa", min_value=0, step=1, value=E.inteiro(m.get("qtd")),
                       key=_ch_qe(lote, i), label_visibility="collapsed")
    st.markdown("**✎ Produto**")


def quantidades_mudadas(linhas, digitados):
    """{índice: nova} só das linhas cuja quantidade digitada mudou. Pura.
    Campo que não está na tela não entra: ausente NÃO é zero (zero tira a
    linha da entrada)."""
    return {i: int(digitados[i]) for i, m, _p in linhas
            if digitados.get(i) is not None and int(digitados[i]) != E.inteiro(m.get("qtd"))}


def _cancelar_edicao(pf, fechar=False):
    """Desfaz o digitado no «✎ Editar»: as chaves saem e renascem do gravado."""
    ss = st.session_state
    rodada = int(ss.get(pf + "k") or 0) + 1        # lida ANTES: ela também sai abaixo
    for k in [k for k in ss.keys() if str(k).startswith(pf)]:
        del ss[k]
    ss[pf + "k"] = rodada
    if fechar:
        _fechar_ed_entrada()
    _fechar_nova_variacao()
    ss.pop("est_pn_excluir", None)


def edicoes_de_variacao(variacoes, nomes, fotos):
    """({id: {"variacao": novo}}, [(v, foto)], erro) do que mudou NAS
    variações que já existem. `nomes`/`fotos` = {id: digitado}. Pura."""
    mud, com_foto = {}, []
    for v in variacoes:
        if v["id"] in nomes:
            novo = " ".join(str(nomes[v["id"]] or "").split())
            velho = str(v.get("variacao") or "").strip()
            if novo != velho:
                if velho and not novo:
                    return {}, [], f"o nome da variação «{E.nome_completo(v)}» ficou vazio."
                mud[v["id"]] = {"variacao": novo}
        if fotos.get(v["id"]) is not None:
            com_foto.append((v, fotos[v["id"]]))
    novos = [" ".join(str(nomes.get(v["id"], v.get("variacao")) or "").split()).lower() for v in variacoes]
    novos = [n for n in novos if n]
    if len(novos) != len(set(novos)):
        return {}, [], "duas variações ficaram com o mesmo nome."
    return mud, com_foto, ""


def _ch_vq(pf, pid):
    return f"{pf}vq_{pid}"


def _ch_vqa(pf, pid):
    """O físico de ATACADO da variação (o de varejo é `_ch_vq`)."""
    return f"{pf}vqa_{pid}"


def _ch_vfull(pf, pid, loc):
    """O Full de UMA conta da variação (dono, 09/12)."""
    return f"{pf}vfl_{loc}_{pid}"


def ajustes_de_full(variacoes, digitado, saldo):
    """[(variação, local_full, diferença)] do Full digitado em CADA conta
    contra o saldo dela. `digitado` = {(pid, local): n}; `saldo` =
    estoque.saldos. Pura."""
    fora = []
    for v in variacoes:
        for loc in E.FULLS:
            dig = digitado.get((v["id"], loc))
            if dig is None:
                continue
            dif = int(dig) - int(saldo.get((v["id"], loc), 0))
            if dif:
                fora.append((v, loc, dif))
    return fora


def ajustes_de_quantidade(variacoes, dig_varejo, dig_atacado, saldo_o):
    """[(variação, origem, diferença)] do físico digitado em CADA origem
    contra o que existe nela (dono, 26/11: dois campos, varejo e atacado).
    `saldo_o` = estoque.saldos_por_origem. Pura."""
    fora = []
    for v in variacoes:
        for origem, dig in ((E.VAREJO, dig_varejo), (E.ATACADO, dig_atacado)):
            if v["id"] not in dig or dig[v["id"]] is None:
                continue
            dif = int(dig[v["id"]]) - int(saldo_o.get((v["id"], E.FISICO, origem), 0))
            if dif:
                fora.append((v, origem, dif))
    return fora


def _ch_vn(pf, pid):
    return f"{pf}vn_{pid}"


def _ch_vrm(pf, pid):
    """«Tirar a foto» da variação. Leva a rodada: depois de salvar, desmarca."""
    return f"{pf}vrm_{pid}_{st.session_state.get(pf + 'k', 0)}"


def _ch_rmcapa(pf):
    """«Tirar a foto» do produto (capa, ou a única de produto sem variação)."""
    return f"{pf}rmcapa_{st.session_state.get(pf + 'k', 0)}"


def fotos_a_tirar(variacoes, por_var, ler, pf):
    """{id: {campo: ""}} das fotos marcadas para SAIR (dono, 25/11: «tenho
    que poder excluir a que tem lá e salvar sem foto»). Pura.

    Com variações, a do produto é a capa (`foto_produto`, em todas); sem
    variação, a do produto é a `foto_id` da única linha. A de cada
    variação é a `foto_id` dela."""
    fora = {}
    if ler(_ch_rmcapa(pf)):
        campo = "foto_produto" if por_var else "foto_id"
        alvo = variacoes if por_var else variacoes[:1]
        for v in alvo:
            fora.setdefault(v["id"], {})[campo] = ""
    if por_var:
        for v in variacoes:
            if ler(_ch_vrm(pf, v["id"])):
                fora.setdefault(v["id"], {})["foto_id"] = ""
    return fora


def _ch_vf(pf, pid):
    return f"{pf}vf_{pid}_{st.session_state.get(pf + 'k', 0)}"


def _edicao_pendente(variacoes, sufixo):
    """(mud, avisos, foto, erro) do «✎ Editar» como está na tela agora.
    mud = None quando nada mudou. Efeito: lê a planilha de SKU se mudou."""
    ss = st.session_state
    pf = _pf_ed(variacoes, sufixo)
    ini = ss.get(pf + "ini")
    if not ini:                       # o editar deste produto não está na tela
        return None, [], None, ""
    dig = {k: ss.get(pf + k, "") for k in ini}
    foto = ss.get(_ch_foto_ed(pf))
    if not edicao_mudou(ini, dig, foto is not None):
        return None, [], None, ""
    custos, erro_c, avisos_c = _custos_do_formulario(dig["sku"], dig["custo"], dig["sku_at"], dig["custo_at"])
    if erro_c:
        return None, [], None, erro_c
    nome = " ".join(str(dig["nome"]).split())
    if not nome:
        return None, [], None, "Falta o nome do produto."
    mud = {v["id"]: {"nome": nome, "codigo_fornecedor": str(dig["forn"]).strip(),
                     "fornecedor": " ".join(str(dig["fornecedor"]).split()), **custos}
           for v in variacoes}
    return mud, avisos_c, foto, ""


def _salvar_produto(variacoes, quem, sufixo="", fechar=False, entrada=None):
    """UM «Salvar» para tudo do produto (dono, 17/11): o que mudou no «✎
    Editar» E as variações novas que estiverem escritas. Callback."""
    ss = st.session_state
    p0 = variacoes[0]
    mud, avisos, foto, erro = _edicao_pendente(variacoes, sufixo)
    if erro:
        _avisar(f"Nada foi gravado — {erro}", erro=True)
        return
    pf = _pf_ed(variacoes, sufixo)
    painel = bool(ss.get(pf + "painel"))
    # Capa e foto por variação: no Estoque cadastrado E no «✎ editar» da
    # Entrada de produto com variações (dono, 23/11).
    por_var = painel or len(variacoes) > 1
    var_mud, var_fotos = {}, []
    if por_var:
        var_mud, var_fotos, erro_e = edicoes_de_variacao(
            variacoes, {v["id"]: ss[_ch_vn(pf, v["id"])] for v in variacoes if _ch_vn(pf, v["id"]) in ss},
            {v["id"]: ss.get(_ch_vf(pf, v["id"])) for v in variacoes})
        if erro_e:
            _avisar(f"Nada foi gravado — {erro_e}", erro=True)
            return
    ajustes, ajustes_full, movs_ag = [], [], []
    if painel:
        _pp, movs_ag, _cc = E.carregar()
        ajustes = ajustes_de_quantidade(
            variacoes, {v["id"]: ss.get(_ch_vq(pf, v["id"])) for v in variacoes if _ch_vq(pf, v["id"]) in ss},
            {v["id"]: ss.get(_ch_vqa(pf, v["id"])) for v in variacoes if _ch_vqa(pf, v["id"]) in ss},
            E.saldos_por_origem(movs_ag))
        # O FULL DE CADA CONTA (dono, 09/12): os mesmos campos, um por conta.
        ajustes_full = ajustes_de_full(
            variacoes, {(v["id"], loc): ss.get(_ch_vfull(pf, v["id"], loc)) for v in variacoes
                        for loc in E.FULLS if _ch_vfull(pf, v["id"], loc) in ss},
            E.saldos(movs_ag))
    blocos = []
    # O quadro de variação nova é DESTE Salvar? Aberto no «✎ editar» da
    # Entrada, ele tem o prefixo do produto; aberto na ficha ou no Estoque
    # cadastrado, é True — e o «✎ editar» da Entrada não o grava.
    _onde = ss.get("est_nova_var")
    if (_onde == pf) or (_onde is True and not entrada):
        lidos = [(ss.get(_ch_var("nome", i)), ss.get(_ch_var("qtd", i)), ss.get(_ch_var("foto", i)))
                 for i in range(int(ss.get("est_var_n") or 1))]
        if any(str(n or "").strip() or q or f is not None for n, q, f in lidos):
            blocos, erro_v = blocos_de_variacao(lidos)
            if erro_v:
                _avisar(f"Nada foi gravado — {erro_v}", erro=True)
                return
    if blocos:
        # A planilha de AGORA, não a da tela: o segundo clique precisa ver
        # o que o primeiro acabou de gravar.
        ja = nomes_ja_cadastrados(E.carregar_agora()[0], p0.get("ean"))
        rep = [n for n, _q, _f in blocos if n.lower() in ja]
        if rep:
            _avisar("Nada foi gravado — " + ", ".join(f"«{n}»" for n in rep)
                    + (" já está cadastrada" if len(rep) == 1 else " já estão cadastradas")
                    + " neste produto. Se acabou de salvar, ela já entrou: confira a lista.", erro=True)
            return
    if blocos and not (painel or entrada) and any(q for _n, q, _f in blocos) and not origem_escolhida():
        _avisar("Nada foi gravado — " + FALTA_ORIGEM.split(":")[0] + ".", erro=True)
        return
    if blocos:
        _base_t = {**p0, **(mud or {}).get(p0["id"], {})}
        trava = entrada_sem_preco([(_base_t, sum(q or 0 for _n, q, _f in blocos))],
                                  _origem_da_variacao_nova(painel or bool(entrada)))
        if trava:
            _avisar(f"Nada foi gravado — {trava}", erro=True)
            return
    if ajustes or ajustes_full:
        # Peça a MAIS numa origem sem SKU e custo dela fica sem preço — a
        # mesma trava da entrada (25/11), com o produto já editado. A peça a
        # mais no Full entra como VAREJO (`linhas_de_ajuste_full`).
        _base_a = {**p0, **(mud or {}).get(p0["id"], {})}
        for _o in E.ORIGENS:
            _mais = sum(d for _v, o, d in ajustes if o == _o and d > 0)
            if _o == E.VAREJO:
                _mais += sum(d for _v, _l, d in ajustes_full if d > 0)
            trava = entrada_sem_preco([(_base_a, _mais)], _o)
            if trava:
                _avisar(f"Nada foi gravado — {trava}", erro=True)
                return
    qtd_ent = {}
    if entrada:
        qtd_ent = quantidades_mudadas(entrada[1], {i: ss.get(_ch_qe(entrada[0], i)) for i, _m, _p in entrada[1]})
    # CÓDIGOS DE BARRAS (dono, 25/11): conferidos contra a planilha de AGORA —
    # outra pessoa pode ter cadastrado o mesmo código há um minuto.
    cod_mud, cod_gerados = {}, {}
    if painel:
        dig_c = codigos_digitados(p0, pf, ss.get)
        if any(dig_c[:3]) or dig_c[3] or dig_c[4]:
            _pa, _ma, _ca = E.carregar_agora()
            cod_mud, cod_gerados, erro_cod = E.mudanca_de_codigos(variacoes, _pa, _ca, *dig_c)
            if erro_cod:
                _avisar(f"Nada foi gravado — {erro_cod}", erro=True)
                return
    tirar = fotos_a_tirar(variacoes, por_var, ss.get, pf)
    if (mud is None and not blocos and not var_mud and not var_fotos and not ajustes and not ajustes_full
            and not qtd_ent
            and not cod_mud and not tirar):
        _avisar("Nada para gravar: nenhum campo mudou.", erro=True)
        return
    try:
        partes, avisos_f = [], []
        tudo = {}
        if qtd_ent:
            _pc, movs_c, _cc = E.carregar()
            lin_c, novo_c = linhas_da_correcao(entrada[0], movs_c, qtd_ent, quem, _quando())
            if not lin_c:
                _avisar("Nada foi gravado — essa entrada já tinha sido excluída.", erro=True)
                return
            E.enfileirar_movimentos(lin_c)
            tot = sum(E.inteiro(m["qtd"]) for m in lin_c if str(m.get("lote")) == str(novo_c))
            partes.append(f"✎ Entrada corrigida: agora {tot} peça(s)." if novo_c else
                          "↶ Entrada excluída: todas as quantidades ficaram zero.")
        if mud is not None:
            foto_id, af = foto_da_tela(foto, E.limpar_codigo(p0.get("ean")))
            if af:
                avisos_f.append(af)
            if foto_id and por_var:
                # A foto de CAPA vai em todas as variações: a lista mostra
                # a primeira, e a primeira pode ser excluída.
                for m in mud.values():
                    m["foto_produto"] = foto_id
            elif foto_id:
                alvo = ss.get(f"{pf}alvo_{len(variacoes)}")
                nomes = [E.nome_completo(x) for x in variacoes]
                v = variacoes[nomes.index(alvo) if alvo in nomes else 0]
                mud[v["id"]]["foto_id"] = foto_id
            tudo = {k: dict(v) for k, v in mud.items()}
            partes.append("✓ Produto atualizado. O custo novo vale para as próximas entradas."
                          + "".join(f" · {a}" for a in avisos))
        for vid, m in var_mud.items():
            tudo.setdefault(vid, {}).update(m)
        for vid, m in cod_mud.items():
            tudo.setdefault(vid, {}).update(m)
        # A foto tirada sai — a não ser que uma nova tenha sido anexada no
        # mesmo lugar: aí vale a nova.
        n_tir = 0
        for vid, m in tirar.items():
            for campo, val in m.items():
                if not str(tudo.get(vid, {}).get(campo) or "").strip():
                    tudo.setdefault(vid, {})[campo] = val
                    n_tir += 1
        if n_tir:
            partes.append("✓ Foto retirada." if n_tir == 1 or "foto_produto" in str(tirar)
                          else f"✓ {n_tir} foto(s) retirada(s).")
        if cod_mud:
            if cod_gerados:
                E.atualizar_codigos(cod_gerados)
            _n_ex = len(E.extras_do_produto(next(iter(cod_mud.values()))))
            partes.append(f"✓ Códigos de barras: principal {next(iter(cod_mud.values()))['ean']}"
                          + (f" + {_n_ex} outro(s)." if _n_ex else ".")
                          + (f" {len(cod_gerados)} variação(ões) de quantidade acompanharam." if cod_gerados else ""))
        for v, fv in var_fotos:
            foto_id, af = foto_da_tela(fv, E.limpar_codigo(p0.get("ean")))
            if af:
                avisos_f.append(f"{E.nome_completo(v)}: {af}")
            if foto_id:
                tudo.setdefault(v["id"], {})["foto_id"] = foto_id
        if var_mud or var_fotos:
            partes.append(f"✓ {len(set(var_mud) | {v['id'] for v, _f in var_fotos})} variação(ões) atualizada(s).")
        if ajustes:
            E.enfileirar_movimentos(E.linhas_de_ajuste_origem(ajustes, quem, _quando(),
                                                          "ajuste no Estoque cadastrado"))
            partes.append("✓ Quantidade corrigida: " + ", ".join(
                f"{E.nome_completo(v)} {'+' if d > 0 else ''}{d} no {o}" for v, o, d in ajustes) + ".")
            # Os campos de quantidade renascem do saldo novo.
            for v, _o, _d in ajustes:
                ss.pop(_ch_vq(pf, v["id"]), None)
                ss.pop(_ch_vqa(pf, v["id"]), None)
        if ajustes_full:
            E.enfileirar_movimentos(E.linhas_de_ajuste_full(ajustes_full, quem, _quando(),
                                                        "ajuste no Estoque cadastrado", movs=movs_ag))
            partes.append("✓ Full corrigido: " + ", ".join(
                f"{E.nome_completo(v)} {'+' if d > 0 else ''}{d} no {E.FULLS[loc]}"
                for v, loc, d in ajustes_full) + ".")
            for v, loc, _d in ajustes_full:
                ss.pop(_ch_vfull(pf, v["id"], loc), None)
        if tudo:
            E.atualizar_produtos(tudo)
            # Os campos voltam ao que foi gravado; as fotos nascem vazias.
            ss[pf + "k"] = int(ss.get(pf + "k") or 0) + 1
        if blocos:
            # A variação nova nasce com o produto JÁ editado (nome, custo…).
            base = {**p0, **(mud or {}).get(p0["id"], {}), **cod_mud.get(p0["id"], {})}
            linhas, ent = [], []
            for nome, qtd, fv in blocos:
                foto_id, af = foto_da_tela(fv, E.limpar_codigo(p0.get("ean")))
                if af:
                    avisos_f.append(f"{nome}: {af}")
                nv = E.linhas_de_produto(base.get("ean"), base.get("codigo_fornecedor"), base.get("nome"),
                                         E.numero(base.get("custo")), [(nome, foto_id)], quem, _quando(),
                                         sku=base.get("sku", ""), sku_atacado=base.get("sku_atacado", ""),
                                         custo_atacado=base.get("custo_atacado", ""),
                                         fornecedor=base.get("fornecedor", ""))
                if base.get("foto_produto"):
                    nv[0]["foto_produto"] = base["foto_produto"]
                if base.get("eans_extras"):
                    # Os outros códigos do produto vão junto (dono, 25/11).
                    nv[0]["eans_extras"] = base["eans_extras"]
                linhas += nv
                ent += E.linhas_de_entrada([(nv[0], qtd)], quem, _quando(),
                                           origem=_origem_da_variacao_nova(painel or bool(entrada)))
            E.gravar_produtos(linhas)
            if ent:
                E.enfileirar_movimentos(ent)
            pai = pai_sem_nome(variacoes)
            if pai is not None:
                avisos_z = _zerar_pai(pai, quem)
            else:
                avisos_z = ""
            pecas = sum(q for _n, q, _f in blocos)
            nomes = ", ".join(f"«{n}»" for n, _q, _f in blocos)
            plural = len(blocos) > 1
            partes.append(f"✓ {'Variações' if plural else 'Variação'} {nomes} {'criadas' if plural else 'criada'}"
                          + (f", com {pecas} peça(s)." if pecas else ".")
                          + (f" · {avisos_z}" if avisos_z else ""))
            _fechar_nova_variacao()
        _avisar(*_com_foto(" ".join(partes), " · ".join(avisos_f)))
        # Salvou: o «✎ editar» da entrada recolhe (dono, 17/11).
        if fechar:
            _fechar_ed_entrada()
    except Exception as e:
        _avisar(f"Não gravei — a planilha respondeu: {e}", erro=True)


def _etiqueta(codigo, nome, sub=""):
    """A etiqueta para imprimir: o iframe imprime só ele mesmo."""
    import streamlit.components.v1 as _comp
    svg = E.svg_ean13(codigo, modulo=2, altura=56)
    _comp.html(
        f'<div style="font-family:sans-serif;background:#fff;color:#000;padding:8px;'
        f'display:inline-block;border-radius:6px"><div style="font-weight:700;font-size:13px">'
        f'{_esc(nome)}</div><div style="font-size:11px">{_esc(sub)}</div>{svg}</div>'
        f'<div><button onclick="window.print()" style="margin-top:6px;padding:6px 12px">'
        f'🖨 Imprimir etiqueta</button></div>', height=170)


def _variacoes_de_quantidade(variacoes, codigos, por_id, quem):
    ean = E.limpar_codigo(variacoes[0].get("ean"))
    meus = [k for k in codigos if E.limpar_codigo(k.get("produto_ean")) == ean
            and k.get("tipo") == "quantidade"]
    st.markdown("**Variações de quantidade · como é vendido (não mexe no estoque)**")
    if not meus:
        st.caption("Nenhuma ainda. Ex.: «Kit com 3, 1 de cada posição», «Pacote com 2».")
    for k in meus:
        c1, c2, c3 = st.columns([3, 2.4, 1])
        c1.markdown(f'**{_esc(k.get("nome"))}**  \n{_esc(receita_txt(k, por_id))}')
        c2.markdown(E.svg_ean13(k["codigo"], modulo=1, altura=34), unsafe_allow_html=True)
        if c3.button("🖨", key=f"est_pr_{k['codigo']}", help="Imprimir a etiqueta"):
            st.session_state["est_imprimir"] = k["codigo"]
        if st.session_state.get("est_imprimir") == k["codigo"]:
            _etiqueta(k["codigo"], k.get("nome"), receita_txt(k, por_id))
    with st.expander("➕ Adicionar variação de quantidade"):
        with st.form("est_form_qtd", clear_on_submit=True):
            nome = st.text_input("Nome (como aparece na venda)", placeholder="Kit com 3 (1 de cada posição)")
            st.caption("Quantas peças de cada variação saem com UM bipe deste código:")
            qts = {}
            for v in variacoes:
                qts[v["id"]] = st.number_input(E.nome_completo(v), min_value=0, step=1,
                                               value=1 if len(variacoes) == 1 else 0,
                                               key=f"est_cq_{v['id']}")
            enviar = st.form_submit_button("Salvar e gerar código", type="primary")
        if not enviar:
            return
        if not str(nome).strip() or not any(int(q) > 0 for q in qts.values()):
            st.error("Escreva o nome e ponha a quantidade de pelo menos uma variação.")
            return
        try:
            prods, _m, cods = E.carregar()
            novo = E.novo_codigo_interno(E.todos_os_codigos(prods, cods))
            E.gravar_codigo(E.linha_de_codigo(novo, "quantidade", nome, ean, qts, quem, _quando()))
            _avisar(f"✓ Código {novo} criado para «{str(nome).strip()}». Imprima pelo 🖨.")
            st.rerun()
        except Exception as e:
            st.error(f"Não gravei — a planilha respondeu: {e}")


def resolver_custo(sku, digitado, tabela, erro_planilha=""):
    """O custo que o cadastro grava, a partir do SKU e do que foi digitado. Pura.

    Devolve (custo ou None, erro, info). Dono, 12/11: o SKU acha o custo na
    aba PREÇO DE CUSTO. Achou: vale o da planilha ("mesmo SKU quer dizer
    mesmo preço de custo"). SKU de PACOTE não entra: o custo dele é do pacote
    inteiro. Não achou, ou sem SKU: vale o digitado, e o produto vai para a
    lista «Produtos sem SKU» só quando não tem SKU nenhum (17/11).
    """
    c = E.consulta_sku(tabela or {}, sku)
    sem_planilha = (f" (não consegui ler o Controle MS: {erro_planilha})" if erro_planilha else "")
    if c["achou"] and c["aviso"]:
        return None, c["aviso"], ""
    if c["achou"]:
        dig = E.numero(digitado, -1)
        nota = (f" — o digitado ({_rs(dig)}) foi trocado pelo da planilha" if dig >= 0 and
                str(digitado).strip() and abs(dig - c["custo"]) > 0.004 else "")
        return c["custo"], "", f"custo da planilha pelo SKU: {_rs(c['custo'])}{nota}"
    if not str(digitado or "").strip():
        motivo = ("o SKU não está na planilha" if E.normalizar_sku(sku) else "o produto está sem SKU")
        return None, f"Falta o preço de custo — {motivo}{sem_planilha}.", ""
    dig = E.numero(digitado, -1)
    if dig < 0:
        return None, "O preço de custo precisa ser um número.", ""
    info = ("sem SKU — o produto entra na lista «Produtos sem SKU»" if not E.normalizar_sku(sku)
            else c["aviso"] + sem_planilha)
    return dig, "", info


def _tabela_sku():
    """(tabela, erro) da planilha, pelo cache de 10 min. Nunca levanta."""
    try:
        return E.tabela_de_sku_da_planilha()
    except Exception as e:
        return None, str(e)[:140]


def situacao_sku(sku, tabela, erro_planilha=""):
    """O que a tela diz ENQUANTO o SKU é digitado (dono, 12/11). Pura.

    (tipo, mensagem, custo em texto ou None). tipo: "" (vazio), "ok",
    "erro" (pacote ou não encontrado) ou "aviso" (planilha ilegível).
    O custo achado volta escrito como a equipe digita ("35,00"), para
    preencher o campo de custo sozinho.
    """
    n = E.normalizar_sku(sku)
    if not n:
        return "", "", None
    if tabela is None:
        return ("aviso", f"Não consegui ler o Controle MS agora ({erro_planilha or 'sem resposta'}). "
                         "Digite o custo à mão.", None)
    c = E.consulta_sku(tabela, n)
    if c["achou"] and c["aviso"]:
        return "erro", c["aviso"], None
    if c["achou"]:
        prod = str((tabela.get(n) or {}).get("produto") or "").strip()
        txt = f'{c["custo"]:.2f}'.replace(".", ",")
        return ("ok", f"✓ {n} achado na planilha" + (f" ({prod})" if prod else "")
                + f" · custo R$ {txt}", txt)
    return ("aviso", f"SKU {n} ainda não está na aba {E.ABA_SKU} do Controle MS — digite o custo "
                     "e salve: vale o digitado.", None)


RELER_SKU_SEG = 30


def precisa_reler_sku(sku, tabela, relidos, agora):
    """O SKU digitado não está na cópia guardada: vale ler a planilha de
    novo? Pura. Uma vez por SKU a cada RELER_SKU_SEG — são ~24 MB, e o
    mesmo SKU errado não pode baixar a planilha a cada Enter."""
    n = E.normalizar_sku(sku)
    if not n or tabela is None or n in tabela:
        return False
    return agora - float((relidos or {}).get(n, 0)) >= RELER_SKU_SEG


def _ao_mudar_sku(chave_sku, chave_custo):
    """Digitou o SKU: achou na planilha, o custo se preenche sozinho. NÃO
    achou: lê a planilha de novo na hora, uma vez — o SKU acabou de ser
    cadastrado lá e a cópia guardada tem até 10 min (dono, 18/11)."""
    import time as _t_sku
    ss = st.session_state
    tab, err = _tabela_sku()
    relidos = ss.setdefault("est_sku_relidos", {})
    agora = _t_sku.time()
    if precisa_reler_sku(ss.get(chave_sku, ""), tab, relidos, agora):
        relidos[E.normalizar_sku(ss.get(chave_sku, ""))] = agora
        try:
            tab, err = E.tabela_de_sku_agora()
        except Exception as e:
            tab, err = None, str(e)[:140]
    _t, _m, custo = situacao_sku(ss.get(chave_sku, ""), tab, err)
    if custo is not None:
        ss[chave_custo] = custo


LADOS_SKU = ("Varejo", "Atacado")


def css_lado_sku(prefixo, lado, qtd_chaves):
    """O verde do lado ESCOLHIDO na consulta (dono, 15/12: «nada vem marcado;
    a cor verde só acende quando a pessoa clica»): o botão escolhido e os
    campos de SKU, custo e quantidade DAQUELE lado. Sem lado, um <style>
    vazio — o elemento existe sempre, e o expander não muda de lugar. Pura."""
    if lado not in LADOS_SKU:
        return "<style></style>"
    k = ("sku", "custo") if lado == "Varejo" else ("sku_at", "custo_at")
    chaves = [prefixo + x for x in k] + [c for c in (qtd_chaves or {}).get(lado, ()) if c]
    campos = ",".join(f".st-key-{c} [data-baseweb='input'],.st-key-{c} [data-baseweb='base-input']"
                      for c in chaves)
    seg = (f".st-key-{prefixo}cs_lado [data-testid='stBaseButton-segmented_controlActive'],"
           f".st-key-{prefixo}cs_lado button[aria-checked='true']")
    return (f"<style>{campos}{{border-color:#4CC38A!important;box-shadow:0 0 0 1px #4CC38A!important}}"
            f"{seg}{{background:#1f5f3f!important;border-color:#4CC38A!important;color:#fff!important}}</style>")


def _preencher_sku(prefixo, lado, sku, custo):
    """Põe o SKU e o custo no lado escolhido. Callback (antes do desenho)."""
    ss = st.session_state
    k, kc = ("sku", "custo") if lado == "Varejo" else ("sku_at", "custo_at")
    ss[prefixo + k] = sku
    ss[prefixo + kc] = f"{float(custo):.2f}".replace(".", ",")


def _skus_do_studio(agora=False):
    """(linhas da aba estoque_skus, erro). Nunca levanta."""
    try:
        if agora:
            try:
                E.skus.clear()
            except Exception:
                pass
        return E.skus(), ""
    except Exception as e:
        return [], str(e)[:140]


def _consultar_sku(prefixo):
    """🔎 Consultar: PELO CUSTO, por clique — nunca no desenho (Regra 8)."""
    ss = st.session_state
    lado = ss.get(prefixo + "cs_lado")
    if lado not in LADOS_SKU:
        ss[prefixo + "cs_resp"] = {"tipo": "erro", "msg": "Escolha Varejo ou Atacado antes de consultar."}
        return
    tab, err = _tabela_sku()
    linhas, err2 = _skus_do_studio()
    r = E.consulta_por_custo(tab or {}, linhas, ss.get(prefixo + "cs_custo"))
    r["lado"] = lado
    if r["tipo"] == "erro":
        r["msg"] = "Digite o custo da unidade (ex.: 19,80)."
    elif tab is None:
        # Sem o Controle MS o código calculado pode já existir lá: criar às
        # cegas daria dois produtos com o mesmo SKU.
        r = {"tipo": "erro", "msg": f"Não consegui ler o Controle MS agora ({err or 'sem resposta'}): "
                                    "consulte de novo em instantes."}
    elif r["tipo"] == "achou":
        _preencher_sku(prefixo, lado, r["sku"], r["custo"])
    if err2 and r["tipo"] != "erro":
        r["aviso"] = f"(a aba de SKUs do Studio não respondeu: {err2})"
    ss[prefixo + "cs_resp"] = r


def _criar_sku(prefixo, chave_nome):
    """➕ Criar: grava na aba do Studio (nunca no Controle MS) e preenche."""
    ss = st.session_state
    r = dict(ss.get(prefixo + "cs_resp") or {})
    nome = " ".join(str(ss.get(chave_nome) or "").split())
    if not nome:
        r["msg_nome"] = "Escreva o nome do produto antes de criar o SKU."
        ss[prefixo + "cs_resp"] = r
        return
    lado = r.get("lado")
    tab, err = _tabela_sku()
    linhas, err2 = _skus_do_studio(agora=True)      # outro pode ter criado agora
    if tab is None or err2:
        ss[prefixo + "cs_resp"] = {"tipo": "erro", "msg": f"Não criei: a planilha não respondeu "
                                                          f"({err or err2}). Tente de novo."}
        return
    r2 = E.consulta_por_custo(tab, linhas, r.get("custo"))
    r2["lado"] = lado
    if r2["tipo"] == "achou":
        _preencher_sku(prefixo, lado, r2["sku"], r2["custo"])
        ss[prefixo + "cs_resp"] = r2
        return
    try:
        E.gravar_sku(E.linha_de_sku_nova(r2["novo"], nome, r2["custo"],
                                         E.VAREJO if lado == "Varejo" else E.ATACADO,
                                         ss.get("est_quem", ""), _quando()))
    except Exception as e:
        ss[prefixo + "cs_resp"] = {"tipo": "erro", "msg": f"Não criei — a planilha respondeu: {str(e)[:140]}"}
        return
    _preencher_sku(prefixo, lado, r2["novo"], r2["custo"])
    ss[prefixo + "cs_resp"] = {"tipo": "criado", "sku": r2["novo"], "custo": r2["custo"], "lado": lado}


def resposta_sku(r):
    """(cor, texto, código do botão Criar ou "") da consulta. UMA resposta por vez. Pura."""
    if not r:
        return "", "", ""
    t = r.get("tipo")
    if t == "achou":
        return "ok", f"✓ {r['sku']} já existe · {r.get('produto') or 'sem nome'} · preenchido", ""
    if t == "criado":
        return "ok", f"✓ {r['sku']} criado com {_rs(r['custo'])} · preenchido", ""
    if t == "criar":
        return "aviso", f"Não existe com {_rs(r['custo'])}", r["novo"]
    if t == "pacote":
        return "erro", f"{r['sku']} é de pacote ({r['pacote']} un)", r["novo"]
    return "erro", r.get("msg", ""), ""


def _consulta_sku(prefixo, chave_nome, qtd_chaves=None):
    """🔎 CONSULTAR / CRIAR SKU (dono, 15/12). UM bloco, dentro de
    `_campos_sku`: a Entrada, o editor do Estoque cadastrado e o do
    Inventário usam o mesmo — nada de cópia por tela."""
    ss = st.session_state
    st.markdown(css_lado_sku(prefixo, ss.get(prefixo + "cs_lado"), qtd_chaves), unsafe_allow_html=True)
    with st.expander("🔎 Consultar / criar SKU", expanded=False):
        a, b, c, d = st.columns([1.3, 1, 0.9, 2.8], vertical_alignment="bottom")
        a.segmented_control("Compra", LADOS_SKU, key=prefixo + "cs_lado", label_visibility="collapsed")
        b.text_input("Custo da unidade", key=prefixo + "cs_custo", placeholder="19,80")
        c.button("🔎 Consultar", key=prefixo + "cs_ir", on_click=_consultar_sku, args=(prefixo,),
                 use_container_width=True)
        r = ss.get(prefixo + "cs_resp")
        cor, txt, novo = resposta_sku(r)
        with d:
            if txt:
                {"ok": st.success, "aviso": st.warning, "erro": st.error}[cor](txt)
            if novo:
                st.button(f"➕ Criar {novo}", key=prefixo + "cs_criar", on_click=_criar_sku,
                          args=(prefixo, chave_nome))
            if r and r.get("msg_nome"):
                st.error(r["msg_nome"])
            if r and r.get("aviso"):
                st.caption(r["aviso"])


def _campos_sku(prefixo, inicial=None, qtds=False, chave_nome=None, estoques=None):
    """SKU varejo, custo varejo, SKU atacado e custo atacado, NUMA LINHA e
    FORA de `st.form`: dentro de um form nada acontece até salvar, e a busca
    na planilha tem de responder na hora. O mesmo bloco no cadastro e na
    edição — a mesma capacidade nos dois irmãos. (sku, custo, sku_at, custo_at).

    COMPACTO E SIMÉTRICO (dono, 15/12): VAREJO | ATACADO na MESMA linha,
    separados por uma barra; cada lado SKU · Custo · Qtd (`qtds`, a Entrada
    sem variação) ou Estoque (`estoques` = {"sku": chave, "sku_at": chave},
    o Estoque cadastrado sem variação). Campo do tamanho da informação."""
    ss = st.session_state
    for k, v in (inicial or {}).items():
        ss.setdefault(prefixo + k, v)
    campos = (("SKU (varejo)", "sku", "Custo varejo (R$)", "custo"),
              ("SKU atacado", "sku_at", "Custo atacado (R$)", "custo_at"))
    qtd = {"sku": ("Qtd varejo", "est_cad_qv", "Peças desta entrada que vieram da compra de VAREJO."),
           "sku_at": ("Qtd atacado", "est_cad_qa", "Peças desta entrada que vieram da compra de ATACADO.")}
    est = {"sku": ("Estoque varejo", "Peças de VAREJO no físico. Mude para corrigir: grava um ajuste."),
           "sku_at": ("Estoque atacado", "Peças de ATACADO no físico. Mude para corrigir: grava um ajuste.")}
    terceiro = {k: (qtd[k][1] if qtds else (estoques or {}).get(k, "")) for k in ("sku", "sku_at")}
    _consulta_sku(prefixo, chave_nome or prefixo + "nome",
                  {"Varejo": (terceiro["sku"],), "Atacado": (terceiro["sku_at"],)})
    tem3 = bool(qtds or estoques)
    larg = ([1.1, 1, 0.8, 0.12, 1.1, 1, 0.8] if tem3 else [1.1, 1, 0.12, 1.1, 1]) + [1.2]
    cols = st.columns(larg, vertical_alignment="bottom")
    n = 3 if tem3 else 2
    cols[n].markdown('<div style="border-left:2px solid #555;height:58px;margin:0 auto;width:0"></div>',
                     unsafe_allow_html=True)
    for j, (rot, k, rot_c, kc) in enumerate(campos):
        lado = cols[j * (n + 1):j * (n + 1) + n]
        lado[0].text_input(rot, key=prefixo + k, placeholder="MS-3500" if k == "sku" else "MS-2800",
                           on_change=_ao_mudar_sku, args=(prefixo + k, prefixo + kc),
                           help="Digite e aperte Enter: o Studio busca o custo na aba "
                                "PREÇO DE CUSTO do Controle MS.")
        lado[1].text_input(rot_c, key=prefixo + kc, placeholder="R$")
        if qtds:
            rq, kq, hq = qtd[k]
            lado[2].number_input(rq, min_value=0, step=1, value=None, key=kq, help=hq)
        elif estoques and estoques.get(k):
            lado[2].number_input(est[k][0], step=1, key=estoques[k], help=est[k][1])
    vals = []
    for rot, k, rot_c, kc in campos:
        sku = ss.get(prefixo + k, "")
        if E.normalizar_sku(sku):
            tab, err = _tabela_sku()
            tipo, msg, _c = situacao_sku(sku, tab, err)
            {"ok": st.success, "erro": st.error, "aviso": st.warning}.get(tipo, st.caption)(msg)
        vals += [sku, ss.get(prefixo + kc, "")]
    return tuple(vals)


def _ch(base, i):
    """A chave do campo da variação `i`. A primeira usa a chave de sempre."""
    return base if i == 0 else f"{base}_{i}"


def _mais_variacao():
    ss = st.session_state
    ss["est_cad_nvar"] = int(ss.get("est_cad_nvar") or 1) + 1


def _ch_vfoto(i):
    """A chave do anexo da variação `i`. Começa com `est_cad_v`:
    `_limpar_ficha` apaga junto com o resto da ficha."""
    return f"est_cad_vfoto_{i}"


def _linhas_de_variacao():
    """Uma linha por variação no cadastro: nome, qtd varejo, qtd atacado e a
    FOTO dela (dono, 23/11: antes só dava para pôr a foto da variação depois
    de salvar, abrindo o produto cadastrado). TODA variação tem a sua, a
    primeira inclusive: a do quadro ao lado é a do PRODUTO, a capa (dono,
    23/11: «a principal é outra imagem»)."""
    ss = st.session_state
    n = int(ss.get("est_cad_nvar") or 1)
    for i in range(n):
        a, b, c, d = st.columns([2, 1, 1, 1.2])
        a.text_input(f"Variação {i + 1}", key=_ch("est_cad_var", i),
                     placeholder="Braço para cima" if i == 0 else "Sentada",
                     label_visibility="visible" if i == 0 else "collapsed")
        b.number_input("Qtd varejo", min_value=0, step=1, value=None, key=_ch("est_cad_qv", i),
                       label_visibility="visible" if i == 0 else "collapsed")
        c.number_input("Qtd atacado", min_value=0, step=1, value=None, key=_ch("est_cad_qa", i),
                       label_visibility="visible" if i == 0 else "collapsed")
        d.file_uploader("Foto da variação", type=None, key=_ch_vfoto(i),
                        label_visibility="visible" if i == 0 else "collapsed")
    st.button("➕ Adicionar outra variação", key="est_cad_mais_var", on_click=_mais_variacao)


def variacoes_do_cadastro(lidas, tem_var):
    """[(nome, qtd_varejo, qtd_atacado)] limpas, ou (None, erro). Pura.

    Linha de variação toda vazia é ignorada (clicou «adicionar» a mais);
    quantidade sem nome é erro — a peça não pode entrar sem dizer qual é.
    Nome repetido também: duas linhas iguais no cadastro viram dois produtos
    que ninguém distingue na saída."""
    out = []
    for nome, qv, qa in lidas:
        nome = " ".join(str(nome or "").split())
        qv, qa = int(qv or 0), int(qa or 0)
        if tem_var and not nome:
            if qv or qa:
                return None, "Tem quantidade numa variação sem nome."
            continue
        out.append((nome if tem_var else "", qv, qa))
    if tem_var and not out:
        return None, "Falta o nome da variação."
    nomes = [n.casefold() for n, _a, _b in out]
    if len(set(nomes)) != len(nomes):
        return None, "Duas variações com o mesmo nome."
    return out, None


def entrada_das_variacoes(novas, var_ok, quem, quando):
    """A entrada de TODAS as variações do cadastro num lote só: um «excluir»
    desfaz o cadastro inteiro. Pura."""
    lin = []
    for p, (_n, qv, qa) in zip(novas, var_ok):
        lin += linhas_da_entrada_nova(p, qv, qa, quem, quando)
    for l in lin:
        l["lote"] = lin[0]["lote"]
    return lin


def linhas_da_entrada_nova(p, q_varejo, q_atacado, quem, quando):
    """A entrada do cadastro, com as peças de varejo e as de atacado no MESMO
    lote: um «desfazer» desfaz as duas. Pura."""
    lin = (E.linhas_de_entrada([(p, int(q_varejo or 0))], quem, quando, origem=E.VAREJO)
           + E.linhas_de_entrada([(p, int(q_atacado or 0))], quem, quando, origem=E.ATACADO))
    for l in lin:
        l["lote"] = lin[0]["lote"]
    return lin


def _custos_do_formulario(sku, custo, sku_at, custo_at):
    """(mudanças, erro, avisos) do SKU de varejo e do de atacado. Efeito: lê a planilha.

    Basta UM dos dois (dono, 12/11: "eu não tenho esse produto na compra por
    varejo, somente atacado"). Só atacado: o custo do produto passa a ser o
    do atacado, e o SKU de varejo fica vazio.
    """
    tem_v = bool(E.normalizar_sku(sku) or str(custo or "").strip())
    tem_a = bool(E.normalizar_sku(sku_at) or str(custo_at or "").strip())
    if not tem_v and not tem_a:
        return None, "Falta o SKU ou o custo — de varejo ou de atacado.", []
    tab, err = _tabela_sku()
    avisos, cv, ca = [], None, ""
    if tem_v:
        cv, e1, i1 = resolver_custo(sku, custo, tab, err)
        if e1:
            return None, "Varejo: " + e1, []
        if i1:
            avisos.append(i1)
    if tem_a:
        ca, e2, i2 = resolver_custo(sku_at, custo_at, tab, err)
        if e2:
            return None, "Atacado: " + e2, []
        if i2:
            avisos.append("Atacado: " + i2)
    return ({"sku": E.normalizar_sku(sku), "custo": f"{(cv if cv is not None else ca):.2f}",
             "sku_atacado": E.normalizar_sku(sku_at),
             "custo_atacado": f"{ca:.2f}" if ca != "" else ""}, "", avisos)


def _pergunta(cod):
    st.markdown(
        f'<div style="padding:14px;border-radius:12px;background:#4a3a1a;margin:6px 0 10px">'
        f'<div style="color:#f0c060;font-weight:800">Este código não está cadastrado: {_esc(cod)}</div>'
        f'<div style="color:#E8EAED;font-weight:600;margin-top:4px">Cadastrar como produto novo?</div></div>',
        unsafe_allow_html=True)
    c1, c2, _ = st.columns([1.3, 1.3, 3])
    # Callback (varredura de 13/11): o `if botão: … st.rerun()` desenhava a
    # tela duas vezes por clique.
    c1.button("SIM, CADASTRAR", key="est_sim", type="primary", use_container_width=True,
              on_click=lambda: st.session_state.update(est_cadastrar=True))
    c2.button("NÃO, BIPEI ERRADO", key="est_nao", use_container_width=True, on_click=_voltar)


# O upload sem a caixa de arrastar (dono, 23/11): o seletor é da chave do
# campo (`st-key-…`), então só o campo citado muda.
CSS_UPLOAD_COMPACTO = (
    "<style>.st-key-{chave} [data-testid='stFileUploaderDropzone']{padding:6px 10px;}"
    ".st-key-{chave} [data-testid='stFileUploaderDropzoneInstructions']{display:none;}"
    "</style>")


def quadro_da_foto(b64=""):
    """O quadrado grande da foto, como o quadro da rosca na Visão Financeira. Pura."""
    dentro = (f'<img src="data:image/jpeg;base64,{b64}" style="width:100%;height:100%;'
              f'object-fit:contain">' if b64 else
              '<div style="text-align:center;color:#9AA3AE;font-size:13px">📷<br>sem foto ainda</div>')
    # Altura fixa (dono, 13/11): o quadrado em 1:1 descia muito abaixo do
    # último campo da esquerda («Tem variações com este código»). Com o upload
    # numa linha só (23/11), 272 px leva o fundo do quadro até o fundo desse
    # campo — medido no navegador; a foto se encaixa sem cortar.
    return ('<div style="height:272px;width:100%;border-radius:18px;border:1px solid #3a3f45;'
            'background:#2c2c2c;display:flex;align-items:center;justify-content:center;'
            f'overflow:hidden;margin-top:6px">{dentro}</div>')


def _miniatura(arq):
    """A foto anexada reduzida a 600 px, UMA vez por arquivo: a tela redesenha
    a cada tecla, e mandar a foto inteira ao navegador a cada passada pesaria
    megabytes por tecla."""
    if arq is None:
        return ""
    ss = st.session_state
    chave = f"{getattr(arq, 'file_id', '')}|{getattr(arq, 'size', '')}"
    guardada = ss.get("est_cad_mini")
    if guardada and guardada[0] == chave:
        return guardada[1]
    try:
        import base64
        import io
        from PIL import Image
        dados = arq.getvalue()
        try:
            im = Image.open(io.BytesIO(dados)).convert("RGB")
        except Exception:
            # HEIC do iPhone e afins: o conversor que o Studio já tem.
            import imagem as _img
            im = Image.open(io.BytesIO(_img.normalizar_imagem(dados)[0])).convert("RGB")
        im.thumbnail((600, 600))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=80)
        b64 = base64.b64encode(out.getvalue()).decode()
    except Exception:
        b64 = ""
    ss["est_cad_mini"] = (chave, b64)
    return b64


def fotos_das_variacoes(lidas, var_ok, ler):
    """O anexo de cada variação que SOBROU, na ordem de `var_ok`. Pura.

    `variacoes_do_cadastro` descarta a linha toda vazia: se a linha 2 ficou
    em branco e a 3 tem nome e foto, a foto da 3 tem de ir para a 3, não
    para a 2. Por isso o anexo segue o NOME, e não a posição."""
    pos = {}
    for i, (v, _a, _b) in enumerate(lidas):
        chave = " ".join(str(v or "").split()).casefold()
        pos.setdefault(chave, i)
    saida = []
    for v, _a, _b in var_ok:
        i = pos.get(" ".join(str(v or "").split()).casefold(), 0)
        saida.append(ler(_ch_vfoto(i)))
    return saida


def foto_sem_nome(lidas, ler):
    """Erro se alguma variação tem foto anexada e não tem nome. Pura.

    `variacoes_do_cadastro` descarta a linha sem nome e sem quantidade — e
    a foto dela sumiria em silêncio."""
    for i, (v, _a, _b) in enumerate(lidas):
        if not str(v or "").strip() and ler(_ch_vfoto(i)) is not None:
            return f"A variação {i + 1} tem foto e não tem nome."
    return None


def _abrir_ficha_cadastrado(cod, msg, erro=False):
    """Sai do cadastro e abre a ficha do produto que JÁ está na planilha,
    com o aviso. Usado quando o cadastro foi gravado (no clique anterior,
    ou agora sem a entrada)."""
    ss = st.session_state
    _limpar_ficha()
    ss["est_lido"] = cod
    _avisar(msg, erro)
    st.rerun()


def _cadastro(quem):
    ss = st.session_state
    sem_codigo = bool(ss.get("est_sem_codigo"))
    cod = ss.get("est_lido", "")
    titulo = ("PRODUTO SEM CÓDIGO · o Studio gera o código ao salvar" if sem_codigo
              else f"NÃO CADASTRADO · {cod}")
    st.markdown(f'<div style="font-size:11px;color:#f0c060;font-weight:800;letter-spacing:.12em">'
                f'{_esc(titulo)}</div>', unsafe_allow_html=True)
    # UM QUADRO SÓ, sem `st.form` (dono, 12/11): o SKU busca o custo na
    # hora, e isso não acontece dentro de um form.
    # Upload em uma linha só (dono, 23/11): só o botão, sem a caixa de
    # arrastar — o espaço vai para o quadro da foto. FORA do quadro: dentro
    # da coluna o <style> ocupa uma linha e a foto descia em relação aos campos.
    st.markdown(CSS_UPLOAD_COMPACTO.replace("{chave}", "est_cad_foto")
                + CSS_UPLOAD_COMPACTO.replace(".st-key-{chave}", "[class*='st-key-est_cad_vfoto_']"),
                unsafe_allow_html=True)
    with st.container(border=True):
        esq, dir_ = st.columns([2, 1])
        with esq:
            # 30% · 40% · 30% (dono, 23/11).
            c1, c2, c3 = st.columns([3, 4, 3])
            forn = c1.text_input("Código do fornecedor", placeholder="TRES-B131", key="est_cad_forn")
            nome = c2.text_input("Produto", placeholder="Mini Yoga · conjunto", key="est_cad_nome")
            fornecedor = c3.text_input("Fornecedor", placeholder="nome do fornecedor", key="est_cad_fornecedor")
            # Com variações (dono, 13/11), cada uma tem a sua quantidade: a
            # coluna de quantidade fica vazia e as linhas das variações entram.
            sku, custo, sku_at, custo_at = _campos_sku("est_cad_", qtds=not ss.get("est_cad_tv"),
                                                        chave_nome="est_cad_nome")
            tem_var = st.checkbox("Tem variações com este código", key="est_cad_tv",
                                  help="Marcado: uma linha por variação, cada uma com a sua "
                                       "quantidade e a sua foto. A foto ao lado é a do produto (capa).")
            if tem_var:
                _linhas_de_variacao()
        with dir_:
            foto = st.file_uploader("Foto do produto", type=None, key="est_cad_foto")
            st.markdown(quadro_da_foto(_miniatura(foto)), unsafe_allow_html=True)
        enviar = st.button("CADASTRAR E DAR ENTRADA", type="primary", key="est_cad_ok")
    st.button("Cancelar", key="est_cancelar", on_click=_voltar)
    if not enviar:
        return
    if not str(nome).strip():
        st.error("Falta o nome do produto.")
        return
    lidas = [(ss.get(_ch("est_cad_var", i), ""), ss.get(_ch("est_cad_qv", i), 0),
              ss.get(_ch("est_cad_qa", i), 0))
             for i in range(int(ss.get("est_cad_nvar") or 1) if tem_var else 1)]
    if not tem_var:
        lidas = [("", lidas[0][1], lidas[0][2])]
    var_ok, erro_v = variacoes_do_cadastro(lidas, tem_var)
    if not erro_v and tem_var:
        erro_v = foto_sem_nome(lidas, ss.get)
    if erro_v:
        st.error(erro_v)
        return
    custos, erro_c, avisos_c = _custos_do_formulario(sku, custo, sku_at, custo_at)
    if erro_c:
        st.error(erro_c)
        return
    # A TRAVA DE PREÇO (25/11) ANTES de gravar e antes de mandar foto ao Drive.
    _cp = {"nome": nome, **custos}
    trava = (entrada_sem_preco([(_cp, sum(x[1] for x in var_ok))], E.VAREJO)
             or entrada_sem_preco([(_cp, sum(x[2] for x in var_ok))], E.ATACADO))
    if trava:
        st.error(trava.replace("dê a entrada de novo", "cadastre de novo"))
        return
    # «Gravando…» na tela (25/11): a foto vai ao Drive e a planilha leva
    # segundos; sem nada mudando, o segundo clique parecia necessário.
    with st.spinner("Gravando o cadastro… não clique de novo."):
        try:
            prods, _m, cods = E.carregar()
            if sem_codigo:
                cod = E.novo_codigo_interno(E.todos_os_codigos(prods, cods))
            elif E.do_codigo(prods, cod):
                # O CLIQUE ANTERIOR JÁ GRAVOU (dono, 25/11: «clico em cadastrar,
                # a tela não muda e quando clico de novo diz que já cadastrou»).
                # Era um beco: a mensagem mandava bipar de novo e os campos
                # ficavam. Agora abre a FICHA do produto, onde a entrada se dá.
                _abrir_ficha_cadastrado(cod, "«" + nome.strip() + "» já está cadastrado (o clique anterior "
                                        "gravou). Abri a ficha: confira em «Últimas entradas» se as peças "
                                        "entraram — se não, dê a entrada aqui.")
                return
            foto_id, af = foto_da_tela(foto, cod)
            avisos_f = [af] if af else []
            if tem_var:
                # Com variações, a foto do quadro é a CAPA (`foto_produto`, a
                # mesma da edição) e cada variação grava a sua (dono, 23/11).
                ids_var = []
                for f in fotos_das_variacoes(lidas, var_ok, ss.get):
                    fid, a = foto_da_tela(f, cod)
                    ids_var.append(fid)
                    if a:
                        avisos_f.append(a)
            else:
                ids_var = [foto_id]
            novas = E.linhas_de_produto(cod, forn, nome, E.numero(custos["custo"]),
                                        [(v, ids_var[i]) for i, (v, _a, _b) in enumerate(var_ok)],
                                        quem, _quando(),
                                        sku=custos["sku"], sku_atacado=custos["sku_atacado"],
                                        custo_atacado=custos["custo_atacado"],
                                        fornecedor=fornecedor)
            if tem_var and foto_id:
                for r in novas:
                    r["foto_produto"] = foto_id
            E.gravar_produtos(novas)
            entrada = entrada_das_variacoes(novas, var_ok, quem, _quando())
            if entrada:
                try:
                    E.enfileirar_movimentos(entrada)
                except Exception as e_m:
                    # O produto JÁ está gravado: ficar no cadastro só leva ao
                    # «já cadastrado» do próximo clique. Vai para a ficha dele.
                    _abrir_ficha_cadastrado(cod, f"«{nome.strip()}» foi CADASTRADO, mas a ENTRADA das peças "
                                            f"NÃO foi gravada — a planilha respondeu: {e_m}. Abri a ficha: "
                                            "dê a entrada aqui.", erro=True)
                    return
            _limpar_ficha()
            q_var = sum(x[1] for x in var_ok)
            q_at = sum(x[2] for x in var_ok)
            _pecas = " e ".join(f"{int(q)} de {o}" for q, o in ((q_var, E.VAREJO), (q_at, E.ATACADO)) if q)
            _nv = f" · {len(var_ok)} variações" if len(var_ok) > 1 else ""
            _avisar(*_com_foto(f"✓ «{nome.strip()}» cadastrado{_nv}" + (f" com {_pecas}." if _pecas else ".")
                               + "".join(f" · {a}" for a in avisos_c), " · ".join(avisos_f)))
            if sem_codigo:
                ss["est_etiqueta_nova"] = (cod, nome.strip())
            _voltar_ao_modo()
            st.rerun()
        except Exception as e:
            st.error(f"Não gravei o cadastro — a planilha respondeu: {e}")


PASSO_ENTRADAS = 5


def resumo_da_entrada(lt, por_id):
    """O que a lista de entradas mostra de um CONFIRMAR. Pura.

    Mesmo desenho da saída (dono, 13/11), com uma diferença: a entrada é de
    TODO MUNDO, então quem deu a entrada vai na linha de baixo."""
    lin = lt["linhas"]
    pids = list(dict.fromkeys(str(m.get("produto_id")) for m in lin))
    p = por_id.get(pids[0], {}) if pids else {}
    varias = len(pids) > 1
    nome = (" · ".join(f'{E.nome_completo(por_id.get(str(m.get("produto_id")), {})) or "produto apagado"}'
                       f' +{E.inteiro(m.get("qtd"))}' for m in lin) if varias
            else (E.nome_completo(p) or "produto apagado"))
    return {"nome": nome, "p": p, "q": sum(E.inteiro(m.get("qtd")) for m in lin),
            "ean": "" if varias else E.limpar_codigo(p.get("ean")),
            "sku": "" if varias else E.normalizar_sku(p.get("sku")),
            "quem": str(lt.get("quem") or ""), "hora": str(lt.get("quando") or "")[-5:],
            "desfeito": lt["desfeito"]}


def linha_entrada_html(r):
    """Uma linha das últimas entradas — a de `linha_bipada_html`, em verde. Pura."""
    nome = f"<s>{_esc(r['nome'])}</s>" if r["desfeito"] else _esc(r["nome"])
    sub = " · ".join(x for x in (r["hora"], r["ean"], f"SKU {r['sku']}" if r["sku"] else "",
                                 r["quem"], "excluída" if r["desfeito"] else "") if x)
    return (f'<div style="display:flex;align-items:center;gap:12px;padding:8px 0;'
            f'opacity:{0.45 if r["desfeito"] else 1}">{foto_html(r["p"].get("foto_id"), 56)}'
            f'<div style="flex:1"><div style="font-size:16px;font-weight:800">{nome}</div>'
            f'<div style="font-size:12px;color:#9AA3AE;margin-top:2px">{_esc(sub)}</div></div>'
            f'<div style="font-size:20px;font-weight:800;color:#7fd18b">+{r["q"]}</div></div>')


def linhas_da_correcao(lote, movs, novas, quem, quando):
    """Corrige as quantidades de uma ENTRADA (dono, 13/11). Pura.

    `novas` = {índice da linha no lote: quantidade nova}. Grava o lote ao
    contrário (o desfazer de sempre) e um lote novo com as quantidades
    certas — cada linha mantém produto, local, origem e custo da original:
    corrigir o número não pode trocar a peça de Full nem de compra.
    Quantidade 0 tira a linha. Lote já desfeito devolve [].
    Devolve (linhas, lote_novo)."""
    lote = str(lote)
    orig = [m for m in movs if str(m.get("lote")) == lote and m.get("tipo") != E.DESFEITO]
    volta = E.linhas_que_desfazem(lote, movs, quem, quando)
    if not volta:
        return [], None
    novo = E._id("L")
    certas = []
    for i, m in enumerate(orig):
        q = int(novas.get(i, E.inteiro(m.get("qtd"))) or 0)
        if q > 0:
            certas.append({**m, "id": E._id("M"), "lote": novo, "qtd": str(q), "quem": quem,
                           "obs": f"corrige {lote}"})
    return volta + certas, (novo if certas else None)


def _alternar_ed_entrada(lote):
    ss = st.session_state
    ss["est_ent_ed"] = None if ss.get("est_ent_ed") == lote else lote


def _salvar_correcao(lote, quem, n):
    ss = st.session_state
    try:
        _p, movs, _c = E.carregar()
        novas = {i: ss[_ch_qe(lote, i)] for i in range(n) if ss.get(_ch_qe(lote, i)) is not None}
        linhas, novo = linhas_da_correcao(lote, movs, novas, quem, _quando())
        if not linhas:
            _avisar("Essa entrada já tinha sido excluída.", True)
            return
        E.enfileirar_movimentos(linhas)
        ss["est_ent_ed"] = None
        tot = sum(E.inteiro(m["qtd"]) for m in linhas if str(m.get("lote")) == str(novo))
        _avisar(f"✎ Entrada corrigida: agora {tot} peça(s)." if novo else
                "↶ Entrada excluída: todas as quantidades ficaram zero.")
    except Exception as e:
        _avisar(f"Não corrigi — a planilha respondeu: {e}", True)


def _edicao_da_entrada(lt, por_id, quem):
    """A entrada aberta: cada produto dela num quadro com a QUANTIDADE e o
    cadastro juntos (dono, 18/11). Linha de produto apagado (sem código)
    fica num quadro só de quantidade."""
    linhas = [m for m in lt["linhas"] if m.get("tipo") != E.DESFEITO]
    todos = list(por_id.values())
    por_ean, soltas = {}, []
    for i, m in enumerate(linhas):
        p = por_id.get(str(m.get("produto_id")), {})
        e = E.limpar_codigo(p.get("ean"))
        vs = E.do_codigo(todos, e) if e else []
        if vs:
            por_ean.setdefault(e, (vs, []))[1].append((i, m, p))
        else:
            soltas.append((i, m, p))
    for e, (vs, lin) in por_ean.items():
        _editar_produto(vs, quem, sufixo=f"_lt{lt['lote']}", aberto=True, fechar=True,
                        entrada=(lt["lote"], lin))
    if soltas:
        with st.container(border=True):
            for i, m, p in soltas:
                a, b = st.columns([3, 1.2], vertical_alignment="center")
                a.markdown(f'{_esc(E.nome_completo(p) or "produto apagado")} · {_esc(E.origem_de(m))}')
                b.number_input("quantidade certa", min_value=0, step=1, value=E.inteiro(m.get("qtd")),
                               key=_ch_qe(lt["lote"], i), label_visibility="collapsed")
            # Cancelar (dono, 17/11): abriu o produto errado, fecha sem gravar.
            s1, s2, _s3 = st.columns([1.3, 1, 2])
            s1.button("Salvar quantidade", key=f"est_ent_sv_{lt['lote']}", type="primary",
                      on_click=_salvar_correcao, args=(lt["lote"], quem, len(linhas)))
            s2.button("Cancelar", key=f"est_ent_cx_{lt['lote']}", on_click=_fechar_ed_entrada)


def _mais_entradas():
    ss = st.session_state
    ss["est_ent_n"] = int(ss.get("est_ent_n") or PASSO_ENTRADAS) + PASSO_ENTRADAS


def entradas_visiveis(movs, n):
    """As últimas `n` entradas que valem — sem as excluídas/corrigidas. Pura."""
    return [lt for lt in E.ultimos_lotes(movs, E.ENTRADA, len(movs) + 1) if not lt["desfeito"]][:n]


def _ultimas(movs, por_id, quem):
    n = int(st.session_state.get("est_ent_n") or PASSO_ENTRADAS)
    # Um a mais do que mostra: é assim que se sabe se a seta tem o que abrir.
    # SEM OS RISCADOS (dono, 17/11): entrada excluída ou corrigida não
    # aparece — o «✎ editar» grava um lote novo e desfaz o velho, e o velho
    # riscado na lista parecia entrada a mais.
    lotes = entradas_visiveis(movs, n + 1)
    if not lotes:
        return
    st.markdown(f'<div style="font-size:12px;letter-spacing:.14em;font-weight:800;color:#9AA3AE">'
                f'ÚLTIMAS {min(n, len(lotes))} ENTRADAS</div>', unsafe_allow_html=True)
    for lt in lotes[:n]:
        # 4:2.2 e não 6:1: ao lado da ficha a coluna é estreita, e o
        # «✖ excluir» quebrava em duas linhas (visto no navegador, 13/11).
        c1, c2 = st.columns([4, 2.2], vertical_alignment="center")
        c1.markdown(linha_entrada_html(resumo_da_entrada(lt, por_id)), unsafe_allow_html=True)
        if not lt["desfeito"]:
            # ✎ editar (dono, 13/11): «eram 2 e entraram 3» se corrige sem
            # excluir e bipar tudo de novo. Os dois botões lado a lado,
            # como na saída.
            b1, b2 = c2.columns(2)
            b1.button("✎ editar", key=f"est_ent_ed_{lt['lote']}", on_click=_alternar_ed_entrada,
                      args=(lt["lote"],), use_container_width=True)
            b2.button("✖ excluir", key=f"est_desf_{lt['lote']}", on_click=_desfazer,
                      args=(lt["lote"], quem), use_container_width=True)
            if st.session_state.get("est_ent_ed") == lt["lote"]:
                _edicao_da_entrada(lt, por_id, quem)
    if len(lotes) > n:
        st.button("▾ mostrar mais 5", key="est_ent_mais", on_click=_mais_entradas)


# ── SAÍDA (Parte 2) ──────────────────────────────────────────────────────────

def _baixar(itens, destino, quem, rotulo, full=None, movs=None):
    """Grava a saída de um bipe e deixa o aviso com o que saiu. Levanta erro.

    PELA FILA (Triagem, 25/12): `E.enfileirar_movimentos` volta na hora e o
    gravador manda à planilha em ~1 s. `movs`: os movimentos que quem chamou
    já leu nesta passada, com o que ele mesmo acabou de enfileirar."""
    if movs is None:
        _p, movs, _c = E.carregar()
    if destino == E.ENVIO_FULL and full is None:
        full = _full_escolhido()
        if not full:
            _avisar("Escolha PARA QUAL Full está indo, antes de bipar.", True)
            return None
    linhas = E.linhas_de_saida(itens, destino, quem, _quando(), obs=rotulo, full=full or "", movs=movs)
    if not linhas:
        return None
    with _etapa("enfileirar"):
        E.enfileirar_movimentos(linhas)
    lote = linhas[0]["lote"]
    st.session_state.setdefault("est_sessao", []).append(lote)
    with _etapa("saldos"):
        saldo = E.saldos(movs + linhas)
    zerados = [E.nome_completo(p) for p, _q in itens if saldo.get((p["id"], E.FISICO), 0) <= 0]
    para = f" → {E.NOME_LOCAL.get(full, 'Full')}" if destino == E.ENVIO_FULL else ""
    msg = f"✓ Saiu{para}: {rotulo}"
    if zerados:
        msg += " · ⚠️ estoque físico ZEROU: " + ", ".join(zerados)
    with _etapa("aviso"):
        _avisar(msg, False)
    return lote


DEMORA_DA_FILA_S = 5      # antes disso o bipe ainda está indo — nada a dizer


def aviso_da_fila(sit, saida=True):
    """(texto, é_erro) do que ainda não chegou à planilha, ou None. Pura.
    O erro NÃO SOME: fica até um envio passar (`E.fila_situacao`). Pendente
    há pouco é o normal (o gravador manda em ~1 s) e não vira aviso.
    Fora da Saída (29/12: entrada, inventário, baixa… também vão pela fila)
    o que espera é «lançamento», não «bipe»."""
    n = int(sit.get("bipes") or 0)
    oque = "bipe(s)" if saida else "lançamento(s)"
    if sit.get("erro"):
        return (f"🔴 {n} {oque} AINDA NÃO GRAVARAM na planilha — ela respondeu: {sit['erro']}. "
                "O Studio tenta de novo sozinho; o saldo da tela já conta com eles. "
                + ("Não feche o Studio nem bipe de novo o que já saiu." if saida else
                   "Não feche o Studio nem lance de novo o que já foi lançado."), True)
    if n and float(sit.get("espera_s") or 0) >= DEMORA_DA_FILA_S:
        return (f"⏳ {n} {oque} esperando a planilha responder…", False)
    return None


def _situacao_da_fila(saida=True):
    """A linha da fila, na passada da tela. SEM `st.fragment(run_every)`, e
    por um motivo medido (25/12, Chromium): a passada do fragmento leva ao
    servidor o valor VELHO da barra, antes de a limpeza chegar ao navegador,
    e o servidor dispara o bipe de novo — saída DOBRADA, e um bipe perdido,
    em 20 bipes rápidos. Sem fragmento: 21 de 21."""
    av = aviso_da_fila(E.fila_situacao(), saida)
    if av:
        (st.error if av[1] else st.caption)(av[0])


def _destino():
    return DESTINOS.get(st.session_state.get("est_dest") or "🛒 Venda", E.VENDA)


def _full_escolhido():
    """O Full escolhido na Saída, pelo nome na tela → a chave. Ou ''."""
    nome = st.session_state.get("est_full_dest") or ""
    return next((k for k, v in E.FULLS.items() if v == nome), "")


MARCA_CORRECAO = "correção:"


def como_correcao(linhas, txt):
    """As linhas do DESFEITO marcadas como CORREÇÃO (dono, 11/12: «Salvar
    quantidade» desfaz e regrava, e não pode aparecer como excluído). A
    marca vai no `obs`, depois do «desfaz <tipo>» de sempre. Pura."""
    return [dict(m, obs=f'{m.get("obs") or ""} · {MARCA_CORRECAO} {txt}') for m in linhas]


def correcao_de(linhas_desfeito):
    """O texto da correção gravada nas linhas do DESFEITO, ou "" (foi
    exclusão de verdade). Pura."""
    for m in linhas_desfeito:
        obs = str(m.get("obs") or "")
        if MARCA_CORRECAO in obs:
            return obs.split(MARCA_CORRECAO, 1)[1].strip()
    return ""


def multiplicar_itens(itens, n):
    """[(produto, qtd × n)] — o bipe de 1 vira n; o de kit, n kits. Pura."""
    return [(p, int(q) * int(n)) for p, q in itens]


def _bipe_na_saida(cod, lido=None):
    """Um bipe na Saída. Callback: roda antes de a tela ser desenhada.
    `lido`: o `E.carregar()` que a barra acabou de fazer (um só por bipe)."""
    ss = st.session_state
    quem = ss.get("est_quem", "")
    # O PRÓXIMO BIPE FECHA A PERGUNTA DO KIT: não clicou, a unidade fica.
    ss.pop("est_kit_pergunta", None)
    try:
        prods, movs, codigos = lido or E.carregar()
        with _etapa("itens"):
            itens, variacoes = E.itens_do_bipe(prods, codigos, cod)
        if variacoes:
            ss["est_janela"] = cod           # vários modelos: a tela pergunta qual
            return
        if not itens:
            ss["est_desconhecido"] = cod
            return
        k = E.codigo_gerado(codigos, cod)
        rotulo = (k.get("nome") if k else E.nome_completo(itens[0][0]))
        corr = ss.pop("est_corrigir", None)
        if corr:
            desf = como_correcao(E.linhas_que_desfazem(corr, movs, quem, _quando()), "trocado pelo código certo")
            E.enfileirar_movimentos(desf)
            movs = movs + desf
        # CADA BIPE É 1 (dono, 11/12: a «Quantidade» de cima saiu). Mais peças:
        # «Quantidade que saiu» + «Salvar quantidade», no cartão do bipe.
        lote = _baixar(itens, _destino(), quem, rotulo + (" (no lugar do bipe errado)" if corr else ""),
                       movs=movs)
        ss.pop("est_janela", None)
        if lote and not k:
            _perguntar_kit(lote, itens[0][0]["id"], codigos)
    except Exception as e:
        _avisar(f"Não gravei a saída — a planilha respondeu: {e}", True)


def _saiu_modelo(pid, quem):
    """Clique num modelo da janela: sai 1 dele."""
    ss = st.session_state
    try:
        prods, movs, _c = E.carregar()
        p = next(x for x in prods if x["id"] == pid)
        corr = ss.pop("est_corrigir", None)
        if corr:
            E.enfileirar_movimentos(como_correcao(E.linhas_que_desfazem(corr, movs, quem, _quando()),
                                                  "trocado pelo código certo"))
        ss.pop("est_kit_pergunta", None)
        lote = _baixar([(p, 1)], _destino(), quem, E.nome_completo(p))
        ss.pop("est_janela", None)
        if lote:
            _perguntar_kit(lote, pid, _c)
    except Exception as e:
        _avisar(f"Não gravei a saída — a planilha respondeu: {e}", True)


def _ch_jq(pid):
    return f"est_jq_{pid}"


def itens_da_janela(variacoes, ler, chave=None):
    """[(variação, peças)] dos modelos com quantidade digitada. Pura (`ler` =
    session_state.get; `chave(id)` = a chave do campo, a da janela da Saída
    por padrão — a Troca usa a mesma conta com a chave dela). Vazio ou 0 não
    entra."""
    chave = chave or _ch_jq
    fora = []
    for v in variacoes:
        try:
            n = int(ler(chave(v["id"])) or 0)
        except (TypeError, ValueError):
            n = 0
        if n > 0:
            fora.append((v, n))
    return fora


def _saiu_varios(ids, quem):
    """«DAR SAÍDA» da janela (dono, 26/11: kit com 4 modelos diferentes — a
    colaboradora marca a quantidade de cada um e sai tudo de uma vez, sem
    bipar de novo). Um lote só: o «excluir» do bipe desfaz tudo junto."""
    ss = st.session_state
    try:
        prods, movs, _c = E.carregar()
        por_id = {p["id"]: p for p in prods}
        itens = itens_da_janela([por_id[i] for i in ids if i in por_id], ss.get)
        if not itens:
            _avisar("Digite a quantidade de pelo menos um modelo antes de dar saída.", True)
            return
        corr = ss.pop("est_corrigir", None)
        if corr:
            E.enfileirar_movimentos(como_correcao(E.linhas_que_desfazem(corr, movs, quem, _quando()),
                                                  "trocado pelo código certo"))
        ss.pop("est_kit_pergunta", None)
        rotulo = ", ".join(f"{n}× {E.nome_completo(p)}" for p, n in itens)
        lote = _baixar(itens, _destino(), quem, rotulo)
        if lote:
            ss.pop("est_janela", None)
            for i in ids:
                ss.pop(_ch_jq(i), None)
    except Exception as e:
        _avisar(f"Não gravei a saída — a planilha respondeu: {e}", True)


def _perguntar_kit(lote, pid, codigos):
    ks = E.kits_com(codigos, pid)
    if ks:
        st.session_state["est_kit_pergunta"] = {"lote": lote, "codigos": [k["codigo"] for k in ks]}


def _era_kit(codigo, quem):
    """Clique em "É o Kit X?": a unidade volta e o kit inteiro sai no lugar."""
    ss = st.session_state
    perg = ss.pop("est_kit_pergunta", None)
    if not perg:
        return
    try:
        prods, movs, codigos = E.carregar()
        k = E.codigo_gerado(codigos, codigo)
        itens, _v = E.itens_do_bipe(prods, codigos, codigo)
        if not k or not itens:
            _avisar("Esse kit não existe mais — a unidade ficou como saiu.", True)
            return
        E.enfileirar_movimentos(como_correcao(E.linhas_que_desfazem(perg["lote"], movs, quem, _quando()),
                                              "trocado pelo kit"))
        _baixar(itens, _destino(), quem, f'{k.get("nome")} (no lugar da unidade)')
    except Exception as e:
        _avisar(f"Não troquei pelo kit — a planilha respondeu: {e}", True)


def _pergunta_kit(codigos, por_id, quem, movs):
    perg = st.session_state.get("est_kit_pergunta")
    if not perg or perg["lote"] in E.lotes_desfeitos(movs):
        return
    ks = [k for k in codigos if k.get("codigo") in perg["codigos"]]
    if not ks:
        return
    with st.container(border=True):
        st.markdown("**Saiu 1 unidade. Era um kit?** — se não for, é só bipar o próximo.")
        for k in ks:
            c1, c2 = st.columns([3, 1.6])
            c1.markdown(f'**{_esc(k.get("nome"))}**  \n{_esc(receita_txt(k, por_id))}')
            c2.button(f"É o {k.get('nome')}?", key=f"est_ek_{k['codigo']}", type="primary",
                      use_container_width=True, on_click=_era_kit, args=(k["codigo"], quem))


def _fechar_janela():
    st.session_state.pop("est_janela", None)


def _corrigir(lote):
    st.session_state["est_corrigir"] = lote
    _avisar("Bipe agora o código CERTO: o errado volta ao estoque e o certo sai no lugar.")


def _mudar_qtd(lote, quem, campo=None):
    """Troca quantas vezes aquele bipe saiu: desfaz e grava de novo, vezes N."""
    ss = st.session_state
    try:
        n = int(ss.get(campo or f"est_mq_{lote}", 1) or 0)
        prods, movs, _c = E.carregar()
        por_id = {p["id"]: p for p in prods}
        linhas = [m for m in movs if str(m.get("lote")) == lote and m.get("local") == E.FISICO]
        if not linhas:
            return
        destino = linhas[0].get("tipo")
        full = next((m.get("local") for m in movs if str(m.get("lote")) == lote
                     and E.eh_full(m.get("local"))), None)
        _antes = sum(-E.inteiro(m["qtd"]) for m in linhas if m.get("tipo") != E.DESFEITO)
        desf = E.linhas_que_desfazem(lote, movs, quem, _quando())
        E.enfileirar_movimentos(como_correcao(desf, f"quantidade {_antes} → {_antes * n}") if n > 0 else desf)
        if n > 0:
            itens = [(por_id[m["produto_id"]], -E.inteiro(m["qtd"]) * n) for m in linhas
                     if m["produto_id"] in por_id]
            _baixar(itens, destino, quem, f"{n}× " + ", ".join(E.nome_completo(p) for p, _q in itens),
                    full=full)
        else:
            _avisar("↶ Desfeito: o estoque voltou ao que era antes.")
    except Exception as e:
        _avisar(f"Não gravei — a planilha respondeu: {e}", True)


def rotulo_do_lote(linhas_fisico, por_id):
    """O nome do que saiu: o do kit quando foi kit, senão o do produto. Pura.

    O kit grava o nome dele em `obs` (`_baixar`); sem isso a lista mostrava
    «Bailarina · Braço para cima, Bailarina · Sentada» para um bipe só.
    """
    if not linhas_fisico:
        return "?"
    obs = str(linhas_fisico[0].get("obs") or "").replace(" (no lugar do bipe errado)", "").strip()
    if len(linhas_fisico) > 1 and obs:
        return obs
    return ", ".join(E.nome_completo(por_id.get(m.get("produto_id"), {})) or "?" for m in linhas_fisico)


def janela_html(variacoes, saldo):
    """O título da janela de modelos. Pura."""
    return (f'<div style="font-size:11px;font-weight:800;letter-spacing:.14em;color:#f0c060">'
            f'ESTE CÓDIGO TEM MAIS DE UM MODELO · BIPE NA TELA OU CLIQUE NO QUE ESTÁ SAINDO</div>'
            f'<div style="font-size:18px;font-weight:800;margin:4px 0 8px">'
            f'{_esc(variacoes[0].get("nome"))} <span style="color:#9AA3AE;font-size:13px">'
            f'{_esc(variacoes[0].get("codigo_fornecedor"))}</span></div>')


def _janela(variacoes, saldo, codigos, por_id, quem):
    with st.container(border=True):
        st.markdown(janela_html(variacoes, saldo), unsafe_allow_html=True)
        for v in variacoes:
            c0, c1, cq, c2 = st.columns([0.7, 3.0, 1.0, 1.6], vertical_alignment="center")
            c0.markdown(foto_html(v.get("foto_id"), 54), unsafe_allow_html=True)
            c1.markdown(f'**{_esc(v.get("variacao") or v.get("nome"))}**  \nem estoque: '
                        f'{saldo.get((v["id"], E.FISICO), 0)}')
            cq.number_input("quantas saem", min_value=0, step=1, value=None, key=_ch_jq(v["id"]),
                            placeholder="qtd", label_visibility="collapsed")
            c2.button("SAIU ESTE", key=f"est_sv_{v['id']}", use_container_width=True,
                      on_click=_saiu_modelo, args=(v["id"], quem))
        _marcados = itens_da_janela(variacoes, st.session_state.get)
        _pecas = sum(n for _v, n in _marcados)
        st.button(f"✅ DAR SAÍDA · {len(_marcados)} modelo(s), {_pecas} peça(s)" if _marcados
                  else "✅ DAR SAÍDA — digite a quantidade de cada modelo que está saindo",
                  key="est_jan_varios", type="primary", use_container_width=True,
                  disabled=not _marcados, on_click=_saiu_varios,
                  args=([v["id"] for v in variacoes], quem))
        for k in E.codigos_da_janela(variacoes, codigos):
            c1, c2 = st.columns([3, 2.4])
            c1.markdown(f'**{_esc(k.get("nome"))}**  \n{_esc(receita_txt(k, por_id))}')
            c2.markdown(E.svg_ean13(k["codigo"], modulo=2, altura=44), unsafe_allow_html=True)
        st.caption("Um modelo só: «SAIU ESTE» (sai 1; mais peças, mude no cartão do bipe). "
                   "Vários modelos, ou várias peças de cada: digite a quantidade de cada um e «DAR SAÍDA».")
        st.button("Fechar", key="est_fecha_jan", on_click=_fechar_janela)


# ── O LAYOUT DA SAÍDA (dono, 12/11, aprovado no mockup) ──────────────────────
# Quadro roxo à esquerda: o bipe da vez, grande — foto, nome, código de
# barras, fornecedor, SKU, quanto saiu, quanto fica e o custo considerado,
# com «editar» e «excluir». À direita, os 5 anteriores. A saída manual vai
# embaixo de tudo.

def resumo_do_lote(lt, por_id, saldo):
    """O que a tela mostra de um bipe. Pura.

    {nome, p (o produto da foto), ean, forn, sku, q, origens, custo, fica,
     destino, hora, desfeito, kit}
    """
    fis = [m for m in lt["linhas"] if m.get("local") == E.FISICO]
    pids = list(dict.fromkeys(m.get("produto_id") for m in fis))
    p = por_id.get(pids[0], {}) if pids else {}
    q = sum(-E.inteiro(m["qtd"]) for m in fis)
    valor = sum(-E.inteiro(m["qtd"]) * E.numero(m.get("custo_unit")) for m in fis)
    full = next((m.get("local") for m in lt["linhas"] if E.eh_full(m.get("local"))), "")
    kit = len(pids) > 1
    return {"nome": rotulo_do_lote(fis, por_id), "p": p,
            "ean": "" if kit else E.limpar_codigo(p.get("ean")),
            "forn": "" if kit else str(p.get("codigo_fornecedor") or ""),
            "sku": "" if kit else E.normalizar_sku(p.get("sku")),
            "q": q, "origens": sorted({E.origem_de(m) for m in fis}),
            "custo": (valor / q) if q and not kit else valor,
            "fica": None if kit else saldo.get((p.get("id"), E.FISICO), 0),
            "destino": (E.NOME_LOCAL.get(full, "Full") if full else "Venda"),
            "hora": str(lt.get("quando") or "")[-5:], "desfeito": lt["desfeito"], "kit": kit,
            "quem": str(lt.get("quem") or "")}


def _barras_html(ean):
    try:
        return E.svg_ean13(ean, modulo=2, altura=44) if len(ean) == 13 and ean.isdigit() else ""
    except Exception:
        return ""


def quadro_grande_html(titulo, cor, nome, linhas, rotulo_custo, custo, foto_id, ean):
    """O quadro grande do produto bipado — o da saída (roxo) e o da entrada
    (verde, dono 13/11). Um desenho só para os dois: com duas cópias, uma
    muda e a outra fica para trás. Pura. Sem linha em branco: o HTML passa
    pelo markdown do Streamlit."""
    cinza = "#9AA3AE"
    import gdrive
    url = gdrive.url_thumbnail(foto_id, 600) if foto_id else None
    # Python 3.11: sem barra invertida dentro da f-string — pré-calculado.
    barras = _barras_html(ean).replace("<svg ", "<svg style='max-width:100%;height:auto' ", 1)
    # A foto ocupa 38% do quadro, sempre quadrada: lado fixo em pixel
    # espremia o texto em coluna estreita (visto no navegador, 12/11).
    foto = (f'<img src="{_esc(url)}" style="width:100%;aspect-ratio:1/1;object-fit:cover;'
            f'border-radius:16px">' if url else
            '<div style="width:100%;aspect-ratio:1/1;border-radius:16px;background:#444;display:flex;'
            'align-items:center;justify-content:center;color:#9AA3AE;font-size:13px">sem foto</div>')
    return (f'<div style="border:2px solid {cor};border-radius:20px;padding:20px;background:#2f2f2f;'
            'color:#E8EAED">'
            f'<div style="font-size:12px;letter-spacing:.14em;font-weight:800;color:{cor};'
            f'margin-bottom:12px">{titulo}</div>'
            '<div style="display:flex;flex-wrap:wrap;gap:20px;align-items:flex-start">'
            f'<div style="flex:0 0 38%;min-width:150px">{foto}</div>'
            f'<div style="flex:1;min-width:200px;overflow-wrap:anywhere"><div style="font-size:26px;'
            f'font-weight:800;line-height:1.15">{_esc(nome)}</div>'
            + "".join(f'<div style="font-size:15px;color:{cinza};margin-top:7px">{x}</div>' for x in linhas)
            + f'<div style="margin-top:12px;font-size:21px;font-weight:800;color:#4cc38a">'
              f'{rotulo_custo}: {_rs(custo)}</div>'
            + (f'<div style="margin-top:10px;max-width:100%;overflow:hidden">{barras}</div>'
               if barras else "")
            + '</div></div></div>')


def bipe_atual_html(r):
    """O quadro roxo do bipe da vez. Pura."""
    chip = "".join(f'<span style="display:inline-block;padding:3px 10px;border-radius:999px;'
                   f'background:#1f3a5a;color:#7cb8ff;font-size:12px;font-weight:700;'
                   f'margin-left:6px">{_esc(o)}</span>' for o in r["origens"])
    lin = []
    if r["ean"]:
        lin.append(f'Código de barras <b style="color:#E8EAED">{_esc(r["ean"])}</b>')
    if r["forn"] or r["sku"]:
        lin.append(" · ".join(x for x in (
            f'Cód. fornecedor <b style="color:#E8EAED">{_esc(r["forn"])}</b>' if r["forn"] else "",
            f'SKU <b style="color:#E8EAED">{_esc(r["sku"])}</b>' if r["sku"] else
            '<span style="color:#f0c060">sem SKU</span>') if x) + chip)
    lin.append(f'Saiu <b style="color:#E8EAED">{r["q"]}</b>'
               + (f' · fica no físico <b style="color:#E8EAED">{r["fica"]}</b>' if r["fica"] is not None else ""))
    return quadro_grande_html(f'✓ SAIU AGORA · {_esc(r["hora"])} · {_esc(r["destino"]).upper()}',
                              "#a78bfa", r["nome"], lin,
                              "custo do kit" if r["kit"] else "custo considerado",
                              r["custo"], r["p"].get("foto_id"), r["ean"])


def ficha_entrada_html(variacoes, saldo, codigo):
    """O quadro verde do produto bipado na ENTRADA (dono, 13/11): o mesmo
    desenho do bipe da vez da saída. Pura."""
    p = variacoes[0]
    b = lambda x: f'<b style="color:#E8EAED">{_esc(x)}</b>'
    ean = E.limpar_codigo(codigo)
    lin = [f'Código de barras {b(ean)}']
    sku = E.normalizar_sku(p.get("sku"))
    forn = str(p.get("codigo_fornecedor") or "").strip()
    nome_forn = str(p.get("fornecedor") or "").strip()
    lin.append(" · ".join(x for x in (
        f'Fornecedor {b(nome_forn)}' if nome_forn else "",
        f'Cód. fornecedor {b(forn)}' if forn else "",
        f'SKU {b(sku)}' if sku else ("só atacado" if E.so_atacado(p) else
                                     '<span style="color:#f0c060">sem SKU</span>')) if x))
    sku_at = E.normalizar_sku(p.get("sku_atacado"))
    if sku_at:
        lin.append(f'Atacado {b(sku_at)} · {_rs(E.custo_de(p, E.ATACADO))}')
    total = sum(saldo.get((v["id"], E.FISICO), 0) for v in variacoes)
    n = len(variacoes)
    var_txt = f' · {n} variações' if n > 1 or str(p.get("variacao") or "").strip() else ""
    lin.append(f'Em estoque no físico <b style="color:#E8EAED">{total}</b>{var_txt}')
    lin.append(f'Registrado em {_esc(str(p.get("registrado_em") or "")[:10])} · '
               '<span style="color:#f0c060">a idade conta daqui</span>')
    return quadro_grande_html(f'✓ JÁ CADASTRADO · {_esc(ean)}', "#4cc38a", E.capitalizar(p.get("nome")), lin,
                              "custo atacado" if E.so_atacado(p) else "custo varejo",
                              E.custo_de(p, E.VAREJO), E.foto_principal(p), ean)


def etiqueta_destino_html(destino):
    """A etiqueta colorida do destino (dono, 11/12): 🛒 VENDA em azul,
    🚚 FULL ML1 em laranja. Pura."""
    venda = str(destino or "Venda") == "Venda"
    cor, fundo = ("#7cb8ff", "#1f3a5a") if venda else ("#f0a050", "#4a3018")
    txt = "🛒 VENDA" if venda else "🚚 " + str(destino).upper()
    return (f'<span style="display:inline-block;padding:2px 8px;border-radius:999px;background:{fundo};'
            f'color:{cor};font-size:11px;font-weight:800;letter-spacing:.04em">{_esc(txt)}</span>')


def linha_bipada_html(r, extra=""):
    """Uma linha do histórico de saída (dono, 11/12): foto, etiqueta do
    destino, nome, «hh:mm · quem bipou» e a quantidade em vermelho. `extra`
    troca a linha de baixo (a dos excluídos). Pura."""
    nome = f"<s>{_esc(r['nome'])}</s>" if r["desfeito"] else _esc(r["nome"])
    sub = extra or " · ".join(x for x in (r["hora"], r.get("quem", ""), "kit" if r["kit"] else "",
                                          "excluído" if r["desfeito"] else "") if x)
    return (f'<div style="display:flex;align-items:center;gap:12px;padding:8px 0;'
            f'opacity:{0.55 if r["desfeito"] else 1}">{foto_html(r["p"].get("foto_id"), 56)}'
            f'<div style="flex:1;min-width:0">{etiqueta_destino_html(r["destino"])}'
            f'<div style="font-size:16px;font-weight:800;margin-top:3px">{nome}</div>'
            f'<div style="font-size:12px;color:#9AA3AE;margin-top:2px">{_esc(sub)}</div></div>'
            f'<div style="font-size:20px;font-weight:800;color:#f08a84">−{r["q"]}</div></div>')


def _alternar_edicao(lote, chave=""):
    """Abre o «editar» SÓ na cópia clicada: o mesmo bipe pode estar no Bipe
    da vez e no histórico, e abrir os dois repetiria as chaves."""
    ss = st.session_state
    ss["est_sai_ed"] = None if ss.get("est_sai_ed") == (chave, lote) else (chave, lote)


def _edicao_do_bipe(lote, quem, chave=""):
    """Os controles do «editar»: trocar pelo código certo, ou mudar a quantidade.
    `chave` separa as cópias: o mesmo bipe pode estar no «Bipe da vez» e no
    histórico ao mesmo tempo (dono, 11/12)."""
    st.button("🔁 Trocar pelo código certo", key=f"est_tr_{chave}_{lote}", on_click=_corrigir,
              args=(lote,), use_container_width=True)
    c1, c2 = st.columns([1, 1.3], vertical_alignment="bottom")
    c1.number_input("Vezes", min_value=0, step=1, value=1, key=f"est_mq_{lote}" if not chave
                    else f"est_mq_{chave}_{lote}",
                    help="Quantas vezes este bipe saiu. 0 = exclui.")
    c2.button("Salvar quantidade", key=f"est_sq_{chave}_{lote}", on_click=_mudar_qtd,
              args=(lote, quem, f"est_mq_{chave}_{lote}" if chave else f"est_mq_{lote}"),
              use_container_width=True)


def _botoes_do_bipe(lote, quem, chave):
    """✎ editar e ✖ excluir, lado a lado."""
    b1, b2 = st.columns(2)
    b1.button("✎ editar", key=f"est_ed_b_{chave}_{lote}", on_click=_alternar_edicao,
              args=(lote, chave), use_container_width=True)
    b2.button("✖ excluir", key=f"est_desf_s_{chave}_{lote}", on_click=_desfazer,
              args=(lote, quem), use_container_width=True)
    ss = st.session_state
    if ss.get("est_sai_ed") == (chave, lote) or (ss.get("est_corrigir") == lote and chave == "a"):
        _edicao_do_bipe(lote, quem, chave)


def _lotes_de_quem(movs, quem, n=6):
    # O BIPE DA VEZ É SÓ DE QUEM ESTÁ NA TELA: com duas pessoas empacotando,
    # o cartão grande mostra o último bipe de cada uma. O HISTÓRICO, ao lado,
    # mostra TODOS, com ✎ editar e ✖ excluir para todos (dono, 11/12, opção
    # B) — `historico_saida`.
    return E.ultimos_lotes([m for m in movs if m.get("quem") == quem or m.get("tipo") == E.DESFEITO],
                           (E.VENDA, E.ENVIO_FULL), n)


def _bipe_atual(lotes, por_id, saldo, quem):
    vivo = next((lt for lt in lotes if not lt["desfeito"]), None)
    if not vivo:
        st.caption("Bipe o produto: ele sai na hora e aparece aqui, grande.")
        return None
    st.markdown(bipe_atual_html(resumo_do_lote(vivo, por_id, saldo)), unsafe_allow_html=True)
    _quantidade_do_bipe(vivo, quem)
    _botoes_do_bipe(vivo["lote"], quem, "a")
    return vivo["lote"]


def pecas_do_lote(lt):
    """(produto_id, peças) se o bipe tirou UM produto só; senão None. Pura."""
    lin = [m for m in lt["linhas"] if m.get("local") == E.FISICO and m.get("tipo") != E.DESFEITO]
    pids = {str(m.get("produto_id")) for m in lin}
    if len(pids) != 1:
        return None
    return next(iter(pids)), sum(-E.inteiro(m.get("qtd")) for m in lin)


def _quantidade_do_bipe(lt, quem):
    """A QUANTIDADE À VISTA NO BIPE (dono, 25/11: «tem que ter o campo para
    salvar essa quantidade e o sistema dar saída, hoje não tem»). Existia,
    escondida no «✎ editar» e contada em «vezes». Aqui é em PEÇAS e fica no
    cartão. Kit (vários produtos) continua pelo «✎ editar»."""
    pp = pecas_do_lote(lt)
    if pp is None:
        return
    ch = f"est_mp_{lt['lote']}"
    st.session_state.setdefault(ch, pp[1])
    a, b = st.columns([1, 1.3], vertical_alignment="bottom")
    a.number_input("Quantidade que saiu", min_value=0, step=1, key=ch,
                   help="Mude e salve: o Studio acerta a saída para esse número. 0 = exclui.")
    b.button("💾 Salvar quantidade", key=f"est_sp_{lt['lote']}", type="primary", use_container_width=True,
             on_click=_salvar_pecas, args=(lt["lote"], quem))


def _salvar_pecas(lote, quem):
    """Acerta a saída do bipe para N PEÇAS: desfaz e grava de novo. Callback."""
    ss = st.session_state
    try:
        n = int(ss.get(f"est_mp_{lote}") or 0)
        prods, movs, _c = E.carregar()
        por_id = {p["id"]: p for p in prods}
        linhas = [m for m in movs if str(m.get("lote")) == lote and m.get("local") == E.FISICO]
        if not linhas or linhas[0]["produto_id"] not in por_id:
            return
        _antes = sum(-E.inteiro(m["qtd"]) for m in linhas if m.get("tipo") != E.DESFEITO)
        if n == _antes:
            _avisar("Nada mudou: a saída já é de " + str(n) + " peça(s).")
            return
        destino = linhas[0].get("tipo")
        full = next((m.get("local") for m in movs if str(m.get("lote")) == lote
                     and E.eh_full(m.get("local"))), None)
        # MUDAR A QUANTIDADE NÃO É EXCLUIR (dono, 11/12): o desfazer vai
        # marcado como correção, e os Excluídos o mostram como tal.
        desf = E.linhas_que_desfazem(lote, movs, quem, _quando())
        E.enfileirar_movimentos(como_correcao(desf, f"quantidade {_antes} → {n}") if n > 0 else desf)
        ss.pop(f"est_mp_{lote}", None)
        if n > 0:
            p = por_id[linhas[0]["produto_id"]]
            _baixar([(p, n)], destino, quem, f"{n}× {E.nome_completo(p)}", full=full)
        else:
            _avisar("↶ Desfeito: o estoque voltou ao que era antes.")
    except Exception as e:
        _avisar(f"Não gravei — a planilha respondeu: {e}", True)


HIST_DESTINOS = {"🛒 Venda": E.VENDA, "🚚 Full": E.ENVIO_FULL}
HIST_PASSO, HIST_TETO = 5, 50


def historico_saida(movs, tipo, n):
    """O histórico de saída de TODOS os usuários (dono, 11/12): os `n`
    últimos lotes VIVOS daquele destino, e quantos vivos existem. Pura."""
    vivos = [lt for lt in E.ultimos_lotes(movs, tipo, None) if not lt["desfeito"]]
    return vivos[:n], len(vivos)


def excluidos_saida(movs, tipo):
    """Os lotes daquele destino que foram desfeitos, do mais novo ao mais
    velho, com QUEM excluiu e QUANDO, e o texto da correção quando não foi
    exclusão («Salvar quantidade», troca de código, troca pelo kit). Pura.
    [{lt, excluiu, quando, correcao}]"""
    desf = {}
    for m in movs:
        if m.get("tipo") == E.DESFEITO and str(m.get("desfaz") or "").strip():
            desf.setdefault(str(m["desfaz"]), []).append(m)
    fora = []
    for lt in E.ultimos_lotes(movs, tipo, None):
        if not lt["desfeito"]:
            continue
        lin = desf.get(lt["lote"], [])
        fora.append({"lt": lt, "excluiu": str(lin[0].get("quem") or "") if lin else "",
                     "quando": str(lin[0].get("quando") or "")[-5:] if lin else "",
                     "correcao": correcao_de(lin)})
    return fora


def texto_excluido(r, x):
    """«bipou A 14:02 · excluiu B 14:05», ou «quantidade 1 → 4 por B 14:05». Pura."""
    if x["correcao"]:
        return f'{x["correcao"]} por {x["excluiu"]} {x["quando"]}'.strip()
    return f'bipou {r.get("quem", "")} {r["hora"]} · excluiu {x["excluiu"]} {x["quando"]}'.strip()


def _mostrar_mais():
    ss = st.session_state
    ss["est_hist_n"] = min(int(ss.get("est_hist_n") or HIST_PASSO) + HIST_PASSO, HIST_TETO)


def _lateral_saida(movs, por_id, saldo, quem):
    """O HISTÓRICO DE SAÍDA (dono, 11/12, layout aprovado): Venda ou Full, de
    todos os usuários, com «Mostrar mais 5», as peças da sessão e, no pé, os
    Excluídos numa caixa fechada."""
    ss = st.session_state
    import clique as _clq
    ss.setdefault("est_hist_dest", "🛒 Venda")
    dest = st.segmented_control("Histórico de saída", list(HIST_DESTINOS), key="est_hist_dest",
                                label_visibility="collapsed", on_change=_clq.repor_selecao,
                                args=("est_hist_dest", ss.get("est_hist_dest") or "🛒 Venda")) or "🛒 Venda"
    tipo = HIST_DESTINOS[dest]
    n = int(ss.get("est_hist_n") or HIST_PASSO)
    lotes, total = historico_saida(movs, tipo, n)
    st.markdown('<div style="font-size:12px;letter-spacing:.14em;font-weight:800;color:#9AA3AE">'
                f'ÚLTIMAS {len(lotes)} · {"VENDA" if tipo == E.VENDA else "FULL"}</div>',
                unsafe_allow_html=True)
    if not lotes:
        st.caption("Nenhuma saída " + ("de venda." if tipo == E.VENDA else "para o Full."))
    for lt in lotes:
        st.markdown(linha_bipada_html(resumo_do_lote(lt, por_id, saldo)), unsafe_allow_html=True)
        _botoes_do_bipe(lt["lote"], quem, "l")
    if total > len(lotes) and n < HIST_TETO:
        st.button(f"⬇ Mostrar mais {HIST_PASSO}", key="est_hist_mais", on_click=_mostrar_mais,
                  use_container_width=True)
    sess = set(ss.get("est_sessao", []))
    desf = E.lotes_desfeitos(movs)
    das = [m for m in movs if str(m.get("lote")) in sess and str(m.get("lote")) not in desf
           and m.get("local") == E.FISICO]
    pecas = sum(-E.inteiro(m["qtd"]) for m in das)
    custo = sum(-E.inteiro(m["qtd"]) * E.numero(m.get("custo_unit")) for m in das)
    st.markdown(f"**{pecas}** peça(s) nesta sessão · **R\\$ {custo:,.0f}** a custo"
                .replace(",", "."))
    exc = excluidos_saida(movs, tipo)
    _n_exc = sum(1 for x in exc if not x["correcao"])
    with st.expander(f"🗑 Excluídos ({_n_exc})" + (f" · {len(exc) - _n_exc} correção(ões)"
                                                  if len(exc) > _n_exc else "")):
        if not exc:
            st.caption("Nada excluído " + ("na venda." if tipo == E.VENDA else "no Full."))
        for x in exc[:HIST_TETO]:
            r = resumo_do_lote(x["lt"], por_id, saldo)
            st.markdown(linha_bipada_html(r, texto_excluido(r, x)), unsafe_allow_html=True)


def rotulo_manual(p, q, obs=""):
    """O texto que fica no movimento da saída manual. Pura.

    "manual" fica escrito para o histórico separar o que foi bipado do que
    foi lançado depois, e a observação (pedido, data real) vai junto."""
    obs = " ".join(str(obs or "").split())
    return f"{int(q)}× {E.nome_completo(p)} · saída manual" + (f" · {obs}" if obs else "")


def _saiu_manual(pid, quem):
    """Botão «Dar saída» da busca manual: sai a quantidade digitada daquele modelo."""
    ss = st.session_state
    try:
        q = int(ss.get(f"est_sm_q_{pid}", 1) or 0)
        if q <= 0:
            _avisar("Digite quantas peças saíram (1 ou mais).", True)
            return
        prods, _m, _c = E.carregar()
        p = next((x for x in prods if x["id"] == pid), None)
        if p is None:
            _avisar("Esse produto não está mais no cadastro.", True)
            return
        ss.pop("est_kit_pergunta", None)
        if _baixar([(p, q)], _destino(), quem, rotulo_manual(p, q, ss.get("est_sm_obs"))):
            ss["est_busca_sai"] = ""
    except Exception as e:
        _avisar(f"Não gravei a saída — a planilha respondeu: {e}", True)


def _saida_manual(prods, saldo, quem):
    """Saída sem bipe (dono, 12/11): o produto que saiu antes de ter cadastro,
    ou que não dá para bipar, é lançado depois pelo nome. Usa o mesmo destino
    escolhido acima (Venda ou Full) e o mesmo `_baixar` do bipe — e, como no
    bipe, sem estoque ele fica negativo em vez de travar."""
    with st.expander("✍️ Saída manual — produto sem bipe, buscar pelo nome"):
        txt = st.text_input("Nome ou código", key="est_busca_sai", placeholder="Embaralhador, MBLN-06…")
        st.text_input("Observação (pedido, data em que saiu de verdade)", key="est_sm_obs",
                      placeholder="ML · 2000012345678 · saiu em 10/11")
        achados = buscar_produtos(prods, txt)
        if txt and not achados:
            st.caption("Nenhum produto com esse nome. Cadastre primeiro: bipe ou digite o código "
                       "de barras na barra acima, e volte aqui.")
        for p0 in achados:
            for v in E.do_codigo(prods, p0.get("ean")) or [p0]:
                c1, c2, c3 = st.columns([3, 1, 1.2])
                c1.markdown(f"{_esc(E.nome_completo(v))} · em estoque: "
                            f"{saldo.get((v['id'], E.FISICO), 0)}")
                c2.number_input("qtd", min_value=1, step=1, value=1, key=f"est_sm_q_{v['id']}",
                                label_visibility="collapsed")
                c3.button("Dar saída", key=f"est_sm_b_{v['id']}", on_click=_saiu_manual,
                          args=(v["id"], quem), use_container_width=True)
        st.caption("Sai na hora em que você clica. A data real vai na observação.")


# ── PRODUTOS SEM EAN (dono, 12/11, layout aprovado) ─────────────────────────
# O produto que veio sem código de barras de fábrica ganhou um código do
# Studio (20…). Sem etiqueta na peça, a colaboradora acha o produto pelo nome
# e escaneia o código NA TELA — e a saída acontece como um bipe.

VISTAS_SAIDA = ("📦 Bipe da vez", "🏷️ Produtos sem EAN", "✍️ Saída manual")
MAX_SEM_EAN = 30


def eh_codigo_do_studio(ean):
    """O código foi gerado pelo Studio (sem EAN de fábrica)? Pura."""
    c = E.limpar_codigo(ean)
    return c.startswith(E.PREFIXO_INTERNO) and len(c) == 13 and c.isdigit()


def lista_sem_ean(prods, saldo, busca="", todos=False):
    """Um produto por código, em ordem alfabética, filtrado pela palavra como
    TEXTO (nome, variação, SKU, código do fornecedor ou código). Pura.

    [{p, ean, nome, modelos, sku, custo, estoque}]
    """
    b = " ".join(str(busca or "").lower().split())
    por = {}
    for p in E.ativos(prods):
        ean = E.limpar_codigo(p.get("ean"))
        if not ean or (not todos and not eh_codigo_do_studio(ean)):
            continue
        d = por.setdefault(ean, {"p": p, "ean": ean, "nome": str(p.get("nome") or ""), "modelos": 0,
                                 "sku": E.normalizar_sku(p.get("sku")), "custo": E.numero(p.get("custo")),
                                 "estoque": 0, "alvo": ""})
        d["modelos"] += 1
        d["estoque"] += saldo.get((p["id"], E.FISICO), 0)
        d["alvo"] += " " + " ".join(str(x or "").lower() for x in (
            p.get("nome"), p.get("variacao"), p.get("sku"), p.get("sku_atacado"),
            p.get("codigo_fornecedor"), ean))
    fora = [d for d in por.values() if not b or b in " ".join(d["alvo"].split())]
    return sorted(fora, key=lambda d: E._sem_acento(d["nome"]))


def _destacar(nome, busca):
    """O nome escapado, com a palavra buscada destacada. Pura."""
    b = " ".join(str(busca or "").split())
    i = nome.lower().find(b.lower()) if b else -1
    if i < 0:
        return _esc(nome)
    return (_esc(nome[:i]) + '<mark style="background:#f0c06055;color:inherit;border-radius:4px">'
            + _esc(nome[i:i + len(b)]) + "</mark>" + _esc(nome[i + len(b):]))


def linha_sem_ean_html(d, busca=""):
    """Uma linha: foto, nome, SKU, custo, estoque e o código GRANDE à direita. Pura."""
    try:
        barras = E.svg_ean13(d["ean"], modulo=3, altura=70).replace(
            "<svg ", "<svg style='max-width:100%;height:auto' ", 1)
    except Exception:
        barras = f'<div style="color:#000;font-size:22px;font-family:monospace">{_esc(d["ean"])}</div>'
    cor_q = "#f08a84" if d["estoque"] < 0 else "#E8EAED"
    sub = f'{d["modelos"]} modelos' if d["modelos"] > 1 else ""
    return ('<div style="display:grid;grid-template-columns:72px 1.6fr .8fr .7fr .5fr 300px;gap:14px;'
            'align-items:center;padding:10px 0;border-bottom:1px solid #3a3f45;color:#E8EAED">'
            f'{foto_html(d["p"].get("foto_id"), 72)}'
            f'<div><div style="font-size:18px;font-weight:800">{_destacar(d["nome"], busca)}</div>'
            f'<div style="font-size:12px;color:#9AA3AE">{_esc(sub)}</div></div>'
            f'<div style="font-weight:700">{_esc(d["sku"]) or "<span style=color:#f0c060>sem SKU</span>"}</div>'
            f'<div style="font-weight:700">{_rs(d["custo"])}</div>'
            f'<div style="font-size:22px;font-weight:800;color:{cor_q}">{d["estoque"]}</div>'
            f'<div style="background:#fff;border-radius:10px;padding:8px;text-align:center">{barras}</div>'
            '</div>')


def _sem_ean(prods, saldo):
    st.markdown('<div style="font-size:13px;letter-spacing:.14em;font-weight:800;color:#f0c060">'
                '🏷️ PRODUTOS SEM EAN · ESCANEIE O CÓDIGO NA TELA</div>', unsafe_allow_html=True)
    c1, c2 = st.columns([4, 1.2])
    busca = c1.text_input("Buscar", key="est_sem_ean_busca", label_visibility="collapsed",
                          placeholder="🔎 uma palavra do nome, SKU ou código do fornecedor")
    todos = c2.toggle("Mostrar também os com EAN de fábrica", key="est_sem_ean_todos")
    lista = lista_sem_ean(prods, saldo, busca, todos)
    total = len(lista_sem_ean(prods, saldo, "", todos))
    st.caption(f"Ordem alfabética · {len(lista)} de {total} produto(s)"
               + (f" · mostrando os {MAX_SEM_EAN} primeiros — digite mais para afunilar"
                  if len(lista) > MAX_SEM_EAN else ""))
    if not lista:
        st.info("Nenhum produto sem EAN com essa palavra." if busca else
                "Nenhum produto sem EAN cadastrado. Quem não tem código entra pelo botão "
                "«Produto sem código» na Entrada, e o Studio gera um.")
        return
    st.markdown("".join(linha_sem_ean_html(d, busca) for d in lista[:MAX_SEM_EAN]),
                unsafe_allow_html=True)
    st.caption("O leitor lê o código direto da tela: a saída acontece como um bipe e aparece "
               "em «📦 Bipe da vez», com editar e excluir.")


MODOS_BUSCA_SAIDA = ("Código", "Nome")


def _busca_por_nome_saida(prods, saldo):
    """«Buscar produto por: Código ou nome» logo abaixo da barra (dono, 17/11):
    o produto TEM código, mas a etiqueta não está na caixa. Escolher o produto
    é o mesmo que bipar o código dele — `_bipe_na_saida`, com a janela de
    modelos, o kit e o «Bipe da vez» com editar e excluir."""
    # O seletor «Buscar produto por» mora na linha do «Saída para» (dono,
    # 11/12); aqui só o campo e os achados, logo abaixo da barra.
    if (st.session_state.get("est_sai_modo") or "Código") != "Nome":
        return
    txt = st.text_input("Nome do produto", key="est_sai_nome", label_visibility="collapsed",
                        placeholder="🔎 nome, SKU ou código do fornecedor do produto sem etiqueta")
    achados = [p for p in buscar_produtos(prods, txt) if E.limpar_codigo(p.get("ean"))]
    if len(" ".join(str(txt or "").split())) >= 2 and not achados:
        st.caption("Nenhum produto com esse nome.")
    for p in achados:
        ean = E.limpar_codigo(p.get("ean"))
        mods = E.do_codigo(prods, ean) or [p]
        est = sum(saldo.get((v["id"], E.FISICO), 0) for v in mods)
        c0, c1, c2 = st.columns([0.6, 3.4, 1.3], vertical_alignment="center")
        c0.markdown(foto_html(p.get("foto_id"), 44), unsafe_allow_html=True)
        c1.markdown(f"**{_esc(E.capitalizar(p.get('nome')))}** · {_esc(ean)} · em estoque {est}"
                    + (f" · {len(mods)} modelos" if len(mods) > 1 else ""))
        c2.button("Dar saída", key=f"est_sai_nm_{ean}", on_click=_bipe_na_saida, args=(ean,),
                  use_container_width=True)


# OS DOIS QUADROS COM A MESMA ALTURA (dono, 11/12: «simetria, sem espaço
# vazio»). A altura é a do Bipe da vez: o histórico fica posto por cima da
# coluna dele (absolute) e rola por dentro, então a linha cresce só com o
# quadro da esquerda. Sem bipe nenhum, os dois têm um mínimo.
CSS_SAIDA = ("<style>[data-testid='stHorizontalBlock']:has(.st-key-est_hist_caixa){align-items:stretch}"
             "[data-testid='stColumn']:has(.st-key-est_hist_caixa){position:relative;min-height:420px}"
             ".st-key-est_hist_caixa{position:absolute;inset:0;overflow-y:auto;padding:1rem;"
             "border:1px solid rgba(128,128,128,.35);border-radius:.5rem}</style>")


def _saida(quem):
    ss = st.session_state
    # 1) AS VISTAS SOBEM PARA O TOPO (dono, 11/12, layout aprovado).
    import clique as _clq
    ss.setdefault("est_sai_vista", VISTAS_SAIDA[0])
    vista = st.segmented_control("Ver", VISTAS_SAIDA, key="est_sai_vista", label_visibility="collapsed",
                                 on_change=_clq.repor_selecao,
                                 args=("est_sai_vista", ss.get("est_sai_vista") or VISTAS_SAIDA[0])
                                 ) or VISTAS_SAIDA[0]
    # 2) «Saída para» e «Buscar produto por» na MESMA linha.
    c_d, c_b = st.columns(2)
    c_d.segmented_control("Saída para", list(DESTINOS), default="🛒 Venda", key="est_dest")
    c_b.segmented_control("Buscar produto por", MODOS_BUSCA_SAIDA, default="Código", key="est_sai_modo")
    if _destino() == E.ENVIO_FULL:
        st.segmented_control("Para qual Full?", list(E.FULLS.values()), key="est_full_dest")
        if not _full_escolhido():
            st.warning("Escolha para qual Full está indo — cada conta tem o seu estoque.")
    # OS AVISOS NUM QUADRO SÓ, SEMPRE PRESENTE (25/12): eles aparecem e somem
    # a cada bipe, e a barra, logo abaixo, mudava de posição na página. O
    # Streamlit refaz o campo que mudou de posição, e o bipe que estava
    # chegando ia junto (medido no Chromium: o 2º de 20 bipes rápidos sumia).
    with st.container(key="est_sai_avisos"):
        aviso = ss.pop("est_aviso", None)
        if aviso:
            (st.error if aviso[1] else st.success)(aviso[0])
        _situacao_da_fila()
        _mostrar_desconhecido()
        if ss.get("est_corrigir"):
            st.warning("🔁 Corrigindo um bipe: **bipe o código certo** (ou clique no modelo). ")
    try:
        prods, movs, codigos = E.carregar()
    except Exception as e:
        st.error(f"Não consegui ler o estoque na planilha: {e}")
        return
    # 3) A barra, com a câmera pequena à direita. A «Quantidade» que ficava
    # aqui saiu (dono, 11/12): cada bipe é 1, e mais peças se acertam em
    # «Quantidade que saiu», no cartão do bipe. Só a Saída leva a câmera ao
    # lado: Troca, Quebra, Kits e Contagem ficam como eram.
    _barra(saida=True, camera_ao_lado=True)
    por_id = {p["id"]: p for p in prods}
    saldo = E.saldos(movs)
    lotes = _lotes_de_quem(movs, quem)
    _busca_por_nome_saida(prods, saldo)
    # A janela de modelos e a pergunta do kit valem em qualquer vista: o
    # código escaneado na tela dos sem EAN também pode ter vários modelos.
    jan = ss.get("est_janela")
    variacoes = E.do_codigo(prods, jan) if jan else []
    if vista == VISTAS_SAIDA[1]:
        if variacoes:
            _janela(variacoes, saldo, codigos, por_id, quem)
        _sem_ean(prods, saldo)
        return
    if vista == VISTAS_SAIDA[2]:
        # A janela de modelos também aqui: «Dar saída» pela busca por nome
        # vale em qualquer vista.
        if variacoes:
            _janela(variacoes, saldo, codigos, por_id, quem)
        _saida_manual(prods, saldo, quem)
        return
    # 4) Os dois quadros, 1:1 e com a mesma altura.
    principal, lateral = st.columns(2)
    with principal:
        with st.container(border=True, key="est_bipe_caixa"):
            if variacoes:
                _janela(variacoes, saldo, codigos, por_id, quem)
            elif ss.get("est_kit_pergunta") and ss.get("est_kit_pergunta", {}).get("lote") not in E.lotes_desfeitos(movs):
                _pergunta_kit(codigos, por_id, quem, movs)
            _bipe_atual(lotes, por_id, saldo, quem)
    with lateral:
        # A borda vem do CSS: a do `border=True` fica num invólucro FORA do
        # quadro posto por cima, e virava uma faixa solta no topo (navegador, 11/12).
        with st.container(key="est_hist_caixa"):
            st.markdown(CSS_SAIDA, unsafe_allow_html=True)
            _lateral_saida(movs, por_id, saldo, quem)
    st.caption("Cada bipe é 1 unidade e sai na hora; mais peças: mude «Quantidade que saiu» e salve. "
               "Código com mais de um modelo abre a "
               "janela para escolher. Código de kit ou de quantidade tira todos os itens dele.")
    _saida_manual(prods, saldo, quem)


# ── QUEBRA · DESCARTE · DOAÇÃO · DEVOLUÇÃO (Parte 3) ────────────────────────

def _rs(v):
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def linha_baixa_txt(linhas, por_id):
    """'11/11 · Bailarina · Sentada · Devolução → voltou ao estoque · +1 · — · my'. Pura."""
    m0 = linhas[0]
    p = por_id.get(m0.get("produto_id"), {})
    perda = [m for m in linhas if m.get("tipo") in E.PERDAS]
    if m0.get("tipo") == E.DEVOLUCAO:
        mot = "Devolução → descarte" if perda else "Devolução → voltou ao estoque"
    else:
        mot = NOME_MOTIVO.get(m0.get("tipo"), m0.get("tipo"))
        if E.eh_full(m0.get("local")):
            mot += f' ({E.NOME_LOCAL.get(m0.get("local"), "Full")})'
    q = (-sum(E.inteiro(m["qtd"]) for m in perda) if perda
         else sum(E.inteiro(m["qtd"]) for m in linhas))
    sinal = "−" if perda else "+"
    valor = sum(-E.inteiro(m["qtd"]) * E.numero(m.get("custo_unit")) for m in perda)
    obs = str(m0.get("obs") or "").replace("devolução que voltou ruim.", "").strip()
    return (f'{str(m0.get("quando") or "")[:5]} · {E.nome_completo(p) or "?"} · {mot}'
            + (f" · {obs}" if obs else "") + f" · {sinal}{q} · "
            + (_rs(valor) if perda else "—") + f' · {m0.get("quem", "")}')


def quadros_perda_html(bm):
    """Os quatro quadros do mês, em grade 2×2 — `st.metric` cortava o valor
    em «R…» na coluna estreita (visto no navegador, 11/11). Pura."""
    q = [(rot, _rs(bm["por_motivo"][m]), "#E5534B") for rot, m in MOTIVOS.items() if m in E.PERDAS]
    q.append(("↩ Voltou ao estoque", f"{bm['voltaram']} peça(s)", "#4CC38A"))
    return ('<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:6px 0 10px">'
            + "".join(f'<div style="padding:10px;border-radius:10px;background:#2c2c2c">'
                      f'<div style="font-size:11px;color:#9AA3AE">{r}</div>'
                      f'<div style="font-size:18px;font-weight:800;color:{c}">{v}</div></div>'
                      for r, v, c in q) + "</div>")


def _gravar_baixa(p, motivo, quem, q, volta, local, obs, pedido, foto):
    foto_id, af = foto_da_tela(foto, f"baixa_{E.limpar_codigo(p.get('ean'))}")
    _p, movs, _c = E.carregar()
    linhas = E.linhas_de_baixa(p, q, motivo, quem, _quando(), local=local, volta=volta,
                               obs=obs, pedido=pedido, foto_id=foto_id, movs=movs)
    E.enfileirar_movimentos(linhas)
    return linhas, af


def _baixas(quem):
    ss = st.session_state
    rot = st.segmented_control("Motivo", list(MOTIVOS), default="💔 Quebra", key="est_motivo")
    motivo = MOTIVOS.get(rot or "💔 Quebra", E.QUEBRA)
    aviso = ss.pop("est_aviso", None)
    if aviso:
        (st.error if aviso[1] else st.success)(aviso[0])
    _mostrar_desconhecido()
    try:
        prods, movs, codigos = E.carregar()
    except Exception as e:
        st.error(f"Não consegui ler o estoque na planilha: {e}")
        return
    _barra(saida=True)
    por_id = {p["id"]: p for p in prods}
    saldo = E.saldos(movs)
    esq, dir_ = st.columns([1.2, 1])
    with esq:
        cod = ss.get("est_bx_cod")
        var = E.do_codigo(prods, cod) if cod else []
        if cod and not var:
            ss.pop("est_bx_cod", None)
            ss["est_desconhecido"] = cod
            _mostrar_desconhecido()
        elif not var:
            st.caption("Bipe o produto. Abre a ficha com quantidade, foto do estado e observação.")
        else:
            _ficha_baixa(var, motivo, saldo, quem)
    with dir_:
        _perdas_do_mes(movs, por_id, quem)


# ── TROCA NO FORNECEDOR (dono, 25/11) ───────────────────────────────────────

def _ch_tr(campo, tid):
    return f"est_tr_{campo}_{tid}_{st.session_state.get('est_tr_k', 0)}"


def _trocas(quem):
    ss = st.session_state
    aviso = ss.pop("est_aviso", None)
    if aviso:
        (st.error if aviso[1] else st.success)(aviso[0])
    _mostrar_desconhecido()
    try:
        prods, movs, _codigos = E.carregar()
        trocas = E.trocas()
    except Exception as e:
        st.error(f"Não consegui ler o estoque na planilha: {e}")
        return
    _barra(saida=True)
    por_id = {p["id"]: p for p in prods}
    saldo = E.saldos(movs)
    esq, dir_ = st.columns([1, 1.3])
    with esq:
        cod = ss.get("est_tr_cod")
        var = E.do_codigo(prods, cod) if cod else []
        if cod and not var:
            ss.pop("est_tr_cod", None)
            ss["est_desconhecido"] = cod
            _mostrar_desconhecido()
        elif not var:
            st.caption("Bipe o produto que vai para o fornecedor. Ele SAI do estoque agora; "
                       "volta quando a troca for feita.")
        else:
            _ficha_troca(var, saldo, quem)
    with dir_:
        _lista_trocas(trocas, por_id, quem)


def _ch_trq(pid):
    return f"est_tr_q_{pid}"


def _gravar_troca(itens, obs, quem):
    """Manda [(produto, peças)] ao fornecedor. Devolve True se gravou."""
    if not itens:
        _avisar("Digite a quantidade de pelo menos um modelo antes de enviar.", True)
        return False
    _p, movs, _c = E.carregar()
    regs, mv = [], []
    for p, n in itens:
        r, m = E.linhas_de_troca(p, int(n), quem, _quando(), obs, movs + mv)
        regs += r
        mv += m
    E.gravar_trocas(regs)
    E.enfileirar_movimentos(mv)
    _avisar("✓ Troca: " + ", ".join(f"{int(n)}× {E.nome_completo(p)}" for p, n in itens)
            + " foi para o fornecedor e saiu do estoque.")
    return True


def _ficha_troca(var, saldo, quem):
    ss = st.session_state
    if len(var) > 1:
        # VÁRIOS MODELOS DE UMA VEZ (dono, 26/11: «estou com alguns modelos
        # dessas variações… a quantidade de cada um para cadastrar como troca
        # de uma vez só»): a quantidade de cada um, e um ENVIAR só.
        _ficha_troca_varios(var, saldo, quem)
        return
    p = var[0]
    st.markdown(
        f'<div style="display:flex;gap:12px;align-items:center;margin:6px 0">'
        f'{foto_html(E.foto_principal(p), 72)}<div><div style="font-size:11px;font-weight:800;'
        f'letter-spacing:.12em;color:#f0c060">BIPADO · TROCA NO FORNECEDOR</div>'
        f'<div style="font-size:18px;font-weight:800">{_esc(E.nome_completo(p))}</div>'
        f'<div style="font-size:13px;color:#9AA3AE">{_esc(p.get("fornecedor") or p.get("codigo_fornecedor") or "—")}'
        f' · físico {saldo.get((p["id"], E.FISICO), 0)}</div></div></div>', unsafe_allow_html=True)
    with st.form("est_form_tr", clear_on_submit=True):
        q = st.number_input("Quantidade", min_value=1, step=1, value=1)
        obs = st.text_area("Dano e motivo da troca (opcional)", height=80,
                           placeholder="tampa trincada · veio sem a base · cor errada")
        enviar = st.form_submit_button("ENVIAR PARA TROCA", type="primary")
    if not enviar:
        return
    try:
        if _gravar_troca([(p, int(q))], obs, quem):
            ss.pop("est_tr_cod", None)
        st.rerun()
    except Exception as e:
        st.error(f"Não gravei a troca — a planilha respondeu: {e}")


def _ficha_troca_varios(var, saldo, quem):
    ss = st.session_state
    st.markdown(
        f'<div style="font-size:11px;font-weight:800;letter-spacing:.12em;color:#f0c060">'
        f'BIPADO · TROCA NO FORNECEDOR · {len(var)} MODELOS</div>'
        f'<div style="font-size:18px;font-weight:800;margin:2px 0 6px">{_esc(var[0].get("nome"))}</div>',
        unsafe_allow_html=True)
    with st.form("est_form_tr_v", clear_on_submit=True):
        st.caption("Digite quantas peças de cada modelo vão para o fornecedor — vazio não vai.")
        for v in var:
            c0, c1, c2 = st.columns([0.6, 3.2, 1.2], vertical_alignment="center")
            c0.markdown(foto_html(v.get("foto_id") or E.foto_principal(v), 40), unsafe_allow_html=True)
            c1.markdown(f'**{_esc(str(v.get("variacao") or "").strip() or E.nome_completo(v))}** · '
                        f'físico {saldo.get((v["id"], E.FISICO), 0)}')
            c2.number_input("quantas vão", min_value=0, step=1, value=None, key=_ch_trq(v["id"]),
                            placeholder="qtd", label_visibility="collapsed")
        obs = st.text_area("Dano e motivo da troca (opcional)", height=80,
                           placeholder="tampa trincada · veio sem a base · cor errada")
        enviar = st.form_submit_button("ENVIAR PARA TROCA", type="primary")
    if not enviar:
        return
    try:
        if _gravar_troca(itens_da_janela(var, ss.get, _ch_trq), obs, quem):
            ss.pop("est_tr_cod", None)
        st.rerun()
    except Exception as e:
        st.error(f"Não gravei a troca — a planilha respondeu: {e}")


def linhas_da_lista_trocas(trocas, por_id):
    """As trocas ainda no fornecedor, a mais antiga em cima. Pura."""
    fora = []
    for t in trocas:
        falta = E.pendente_da_troca(t)
        if falta:
            fora.append({"t": t, "p": por_id.get(str(t.get("produto_id")), {}), "falta": falta})
    return fora


def _lista_trocas(trocas, por_id, quem):
    ss = st.session_state
    lista = linhas_da_lista_trocas(trocas, por_id)
    st.markdown(f"**No fornecedor · {sum(l['falta'] for l in lista)} peça(s)**")
    if not lista:
        st.caption("Nada esperando o fornecedor.")
        return
    for l in lista:
        t, p = l["t"], l["p"]
        with st.container(border=True):
            c0, c1, c2 = st.columns([0.35, 0.7, 4], vertical_alignment="center")
            c0.checkbox("marcar", key=_ch_tr("sel", t["id"]), label_visibility="collapsed")
            c1.markdown(foto_html(E.foto_principal(p), 44), unsafe_allow_html=True)
            c2.markdown(f"**{_esc(E.nome_completo(p) or 'produto apagado')}** · {l['falta']} peça(s) · "
                        f"{_esc(t.get('origem') or '')}  \n"
                        f"<span style='font-size:12px;color:#9AA3AE'>{_esc(str(t.get('quando') or '')[:16])}"
                        f"{' · ' + _esc(t.get('obs')) if t.get('obs') else ''}</span>",
                        unsafe_allow_html=True)
            with st.expander("Resolver só parte (trocou umas, reembolsou ou não trocou outras)"):
                a, b, c = st.columns([1, 2.2, 1.2], vertical_alignment="bottom")
                a.number_input("Quantas", min_value=1, max_value=l["falta"], step=1, value=l["falta"],
                               key=_ch_tr("n", t["id"]))
                b.segmented_control("Como", list(COMO_TROCA), default=list(COMO_TROCA)[0],
                                    key=_ch_tr("como", t["id"]))
                c.button("Aplicar", key=_ch_tr("ok", t["id"]), on_click=_resolver_parte,
                         args=(t["id"], quem), use_container_width=True)
    a, b = st.columns(2)
    a.button("✓ Troca realizada", key="est_tr_massa_tr", type="primary", use_container_width=True,
             on_click=_resolver_em_massa, args=(E.TROCADO, quem))
    b.button("💰 Valor reembolsado", key="est_tr_massa_re", use_container_width=True,
             on_click=_resolver_em_massa, args=(E.REEMBOLSADO, quem))
    st.caption("Marque os quadrados e clique: TODAS as peças das trocas marcadas. Trocada volta "
               "ao estoque; reembolsada some e o valor soma no Painel; «não trocado» vai para a Quebra.")


COMO_TROCA = {"✓ Trocado": E.TROCADO, "💰 Reembolsado": E.REEMBOLSADO, "✖ Não trocado": E.NAO_TROCADO}
NOME_COMO = {E.TROCADO: "trocada(s)", E.REEMBOLSADO: "reembolsada(s)", E.NAO_TROCADO: "não trocada(s) → Quebra"}


def _gravar_resolucoes(pedidos, quem):
    """`pedidos` = [(id da troca, n, como)]. Lê a aba de AGORA (dois cliques
    não resolvem a mesma peça duas vezes) e grava tudo ou nada. Callback."""
    try:
        atuais = {str(t["id"]): t for t in E.trocas_agora()}
        _p, _m, _c = E.carregar()
        por_id = {p["id"]: p for p in _p}
        muds, movs, feitos, erros = {}, [], [], []
        quando = _quando()
        for tid, n, como in pedidos:
            t = atuais.get(str(tid))
            if t is None:
                erros.append("uma troca não foi achada (recarregue)")
                continue
            mud, mv, erro = E.resolver_troca(t, n, como, quem, quando)
            if erro:
                erros.append(f"{E.nome_completo(por_id.get(str(t['produto_id']), {}))}: {erro}")
                continue
            muds[str(tid)] = mud
            movs += mv
            feitos.append(f"{int(n)}× {E.nome_completo(por_id.get(str(t['produto_id']), {}))} {NOME_COMO[como]}")
        if erros:
            _avisar("Nada foi gravado — " + "; ".join(erros) + ".", True)
            return
        if not muds:
            _avisar("Marque pelo menos uma troca.", True)
            return
        if movs:
            E.gravar_movimentos(movs)
        E.atualizar_trocas(muds)
        st.session_state["est_tr_k"] = int(st.session_state.get("est_tr_k") or 0) + 1
        _avisar("✓ " + " · ".join(feitos) + ".")
    except Exception as e:
        _avisar(f"Não gravei — a planilha respondeu: {e}", True)


def _resolver_em_massa(como, quem):
    ss = st.session_state
    lista = linhas_da_lista_trocas(E.trocas(), {})
    pedidos = [(l["t"]["id"], l["falta"], como) for l in lista if ss.get(_ch_tr("sel", l["t"]["id"]))]
    _gravar_resolucoes(pedidos, quem)


def _resolver_parte(tid, quem):
    ss = st.session_state
    como = COMO_TROCA.get(ss.get(_ch_tr("como", tid)) or list(COMO_TROCA)[0])
    _gravar_resolucoes([(tid, int(ss.get(_ch_tr("n", tid)) or 0), como)], quem)


def _ficha_baixa(var, motivo, saldo, quem):
    ss = st.session_state
    if len(var) > 1:
        nomes = [str(v.get("variacao") or "").strip() or E.nome_completo(v) for v in var]
        esc = st.radio("Qual modelo?", nomes, key="est_bx_var", horizontal=True)
        p = var[nomes.index(esc)] if esc in nomes else var[0]
    else:
        p = var[0]
    fis, full = saldo.get((p["id"], E.FISICO), 0), E.no_full(saldo, p["id"])
    st.markdown(
        f'<div style="display:flex;gap:12px;align-items:center;margin:6px 0">'
        f'{foto_html(p.get("foto_id"), 72)}<div><div style="font-size:11px;font-weight:800;'
        f'letter-spacing:.12em;color:#f0c060">BIPADO · {NOME_MOTIVO[motivo].upper()}</div>'
        f'<div style="font-size:18px;font-weight:800">{_esc(E.nome_completo(p))}</div>'
        f'<div style="font-size:13px;color:#9AA3AE">{_esc(p.get("codigo_fornecedor") or "—")} · custo '
        f'{_rs(E.numero(p.get("custo")))} · físico {fis} · Full {full}</div></div></div>',
        unsafe_allow_html=True)
    with st.form("est_form_bx", clear_on_submit=True):
        volta, local = False, E.FISICO
        if motivo == E.DEVOLUCAO:
            r = st.radio("O produto voltou…", ["✓ BOM · volta ao estoque", "✖ RUIM · descarte"],
                         horizontal=True)
            volta = r.startswith("✓")
            st.caption("Bom: soma no físico e não é perda. Ruim: a peça já tinha saído na venda — "
                       "o estoque não muda, e ela conta como perda.")
        else:
            lr = st.selectbox("Saiu de qual estoque?", ["físico"] + list(E.FULLS.values()))
            local = next((k for k, v in E.FULLS.items() if v == lr), E.FISICO)
        c1, c2 = st.columns([1, 2])
        q = c1.number_input("Quantidade", min_value=1, step=1, value=1)
        pedido = c2.text_input("Plataforma / pedido (opcional)", placeholder="Mercado Livre · 2000012345678")
        c3, c4 = st.columns([1, 2])
        foto = c3.file_uploader("Foto do estado (opcional)", type=None, key="est_bx_foto")
        obs = c4.text_input("Observação", placeholder="caixa amassada, peça inteira")
        enviar = st.form_submit_button("CONFIRMAR", type="primary")
    if not enviar:
        return
    try:
        _lb, af = _gravar_baixa(p, motivo, quem, int(q), volta, local, obs.strip(), pedido.strip(), foto)
        oque = ("voltou ao estoque" if motivo == E.DEVOLUCAO and volta else
                f"perda de {_rs(int(q) * E.numero(p.get('custo')))}")
        _avisar(*_com_foto(f"✓ {NOME_MOTIVO[motivo]}: {int(q)}× {E.nome_completo(p)} — {oque}.", af))
        ss.pop("est_bx_cod", None)
        st.rerun()
    except Exception as e:
        st.error(f"Não gravei — a planilha respondeu: {e}")


def _perdas_do_mes(movs, por_id, quem):
    import placar_core as _pc
    hoje = _pc.agora_br()
    bm = E.baixas_do_mes(movs, hoje.year, hoje.month)
    meses = ("", "JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO",
             "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO")
    st.markdown(f"**{meses[hoje.month].capitalize()} · perda a custo: {_rs(bm['perda'])}**"
                .replace("$", "\\$"))
    st.markdown(quadros_perda_html(bm), unsafe_allow_html=True)
    if not bm["lotes"]:
        st.caption("Nenhuma baixa neste mês.")
    for linhas in bm["lotes"][:30]:
        lote = str(linhas[0]["lote"])
        with st.expander(linha_baixa_txt(linhas, por_id)):
            m0 = linhas[0]
            if m0.get("foto_id"):
                st.markdown(foto_html(m0["foto_id"], 120), unsafe_allow_html=True)
            if m0.get("pedido"):
                st.caption(f"Pedido: {m0['pedido']}")
            st.button("↶ desfazer esta baixa", key=f"est_desf_b_{lote}", on_click=_desfazer,
                      args=(lote, quem))


# ── KITS (Parte 4) ───────────────────────────────────────────────────────────

def _bipe_no_kit(cod):
    """Bipe montando um kit: entra o item; bipou de novo, vira 2."""
    ss = st.session_state
    try:
        prods, _m, codigos = E.carregar()
    except Exception as e:
        _avisar(f"Não consegui ler o estoque: {e}", True)
        return
    if E.codigo_gerado(codigos, cod):
        _avisar("Esse é um código de kit/quantidade. No kit, bipe o código de cada PRODUTO.", True)
        return
    var = E.do_codigo(prods, cod)
    if not var:
        ss["est_desconhecido"] = cod
    elif len(var) == 1:
        _somar_no_kit(var[0]["id"])
    else:
        ss["est_kit_escolha"] = cod       # vários modelos: a tela pergunta qual


def _somar_no_kit(pid):
    ss = st.session_state
    kit = ss.setdefault("est_kit", {})
    kit[pid] = kit.get(pid, 0) + 1
    ss[f"est_kq_{pid}"] = kit[pid]
    ss.pop("est_kit_escolha", None)


def _tirar_do_kit(pid):
    ss = st.session_state
    ss.setdefault("est_kit", {}).pop(pid, None)
    ss.pop(f"est_kq_{pid}", None)


def _limpar_kit():
    ss = st.session_state
    for pid in list(ss.get("est_kit", {})):
        ss.pop(f"est_kq_{pid}", None)
    for k in ("est_kit", "est_kit_escolha", "est_kit_nome"):
        ss.pop(k, None)


def kit_card_html(k, por_id, saldo):
    """O kit cadastrado: foto, nome, itens e quantos dá para montar. Pura."""
    itens = E.itens_do_codigo(k)
    n, faltam = E.da_para_montar(itens, saldo)
    lista = " · ".join((f"{q}× " if q > 1 else "") + E.nome_completo(por_id.get(pid, {}))
                       for pid, q in itens.items())
    falta_txt = (" · falta " + ", ".join(E.nome_completo(por_id.get(pid, {})) for pid in faltam)
                 if faltam else "")
    cor = "#E5534B" if n == 0 else "#E8EAED"
    # O código de barras vai à DIREITA do nome, no mesmo cartão (dono, 23/11):
    # embaixo ele dobrava a altura de cada kit.
    barras = E.svg_ean13(k.get("codigo"), modulo=1, altura=30) if k.get("codigo") else ""
    return (f'<div style="display:flex;gap:10px;align-items:center">{foto_html(k.get("foto_id"), 52)}'
            f'<div style="min-width:0;flex:1"><b>{_esc(k.get("nome"))}</b>'
            f'<div style="font-size:12px;color:#9AA3AE">{_esc(lista)}</div>'
            f'<div style="font-size:12px;color:{cor}">dá para montar: {n}{_esc(falta_txt)} · custo '
            f'{_rs(E.custo_da_receita(itens, por_id))}</div></div>'
            f'<div style="flex-shrink:0;line-height:0">{barras}</div></div>')


KITS_NA_TELA = 3


def kits_a_mostrar(kits, todos=False, abertos=()):
    """Os kits da lista: os últimos KITS_NA_TELA criados, o mais novo em cima. Pura.

    A ordem da aba é a ordem de criação (cada kit novo é uma linha nova no
    fim). O kit que está sendo editado ou impresso fica, mesmo sendo antigo —
    senão o editor some no meio do trabalho.
    """
    novos = list(reversed(kits))
    if todos:
        return novos
    topo = novos[:KITS_NA_TELA]
    return topo + [k for k in novos[KITS_NA_TELA:] if k.get("codigo") in abertos]


def _kits(quem):
    ss = st.session_state
    aviso = ss.pop("est_aviso", None)
    if aviso:
        (st.error if aviso[1] else st.success)(aviso[0])
    _mostrar_desconhecido()
    nova = ss.pop("est_etiqueta_nova", None)
    try:
        prods, movs, codigos = E.carregar()
    except Exception as e:
        st.error(f"Não consegui ler o estoque na planilha: {e}")
        return
    _barra(saida=True)
    por_id = {p["id"]: p for p in prods}
    saldo = E.saldos(movs)
    esq, dir_ = st.columns([1.2, 1])
    with esq:
        _criar_kit(prods, codigos, por_id, saldo, nova, quem)
    with dir_:
        _kits_cadastrados(codigos, por_id, saldo, prods)


def _criar_kit(prods, codigos, por_id, saldo, nova, quem):
    # Função própria, e não bloco dentro do `with`: o `return` do kit vazio
    # saía da tela INTEIRA e a lista de kits cadastrados sumia (navegador, 11/11).
    ss = st.session_state
    st.markdown("**Criar kit · 1) bipe os itens  2) nome e foto  3) gerar código**")
    if nova:
        st.markdown("**Kit criado — imprima a etiqueta:**")
        _etiqueta(nova[0], nova[1])
        # Errou o nome? Abre o editor do kit que acabou de nascer — ele é o
        # primeiro da lista ao lado (dono, 23/11).
        st.button("✎ editar este kit", key="est_kit_novo_ed", on_click=_abrir_ed_kit, args=(nova[0],))
    esc = ss.get("est_kit_escolha")
    var = E.do_codigo(prods, esc) if esc else []
    if var:
        st.warning("Este código tem mais de um modelo. Qual vai no kit?")
        for v in var:
            st.button(str(v.get("variacao") or E.nome_completo(v)), key=f"est_ke_{v['id']}",
                      on_click=_somar_no_kit, args=(v["id"],))
    kit = ss.get("est_kit", {})
    for pid in list(kit):
        p = por_id.get(pid)
        if not p:
            continue
        c0, c1, c2, c3 = st.columns([0.7, 3, 1.2, 0.5], vertical_alignment="bottom")
        c0.markdown(foto_html(p.get("foto_id"), 44), unsafe_allow_html=True)
        c1.markdown(f"**{_esc(E.nome_completo(p))}**  \nEm estoque: {saldo.get((pid, E.FISICO), 0)}")
        kit[pid] = int(c2.number_input("No kit", min_value=1, step=1, key=f"est_kq_{pid}"))
        c3.button("✕", key=f"est_kx_{pid}", on_click=_tirar_do_kit, args=(pid,), help="Tirar do kit")
    if not kit:
        st.caption("Bipe o primeiro item do kit. Bipou o mesmo de novo: vira 2 no kit.")
        return
    nome = st.text_input("Nome do kit", key="est_kit_nome", placeholder="Kit Embaralhador + 2 baralhos")
    foto = st.file_uploader("Foto do kit (anexar)", type=None, key="est_kit_foto")
    n, _f = E.da_para_montar(kit, saldo)
    st.caption(f"custo do kit: {_rs(E.custo_da_receita(kit, por_id))} · dá para montar: {n} · "
               "o kit NÃO entra no estoque: ele é só a receita.".replace("$", "\\$"))
    c1, c2 = st.columns([1.6, 1])
    salvar = c1.button("SALVAR E GERAR CÓDIGO", type="primary", key="est_kit_salvar",
                       use_container_width=True)
    c2.button("Cancelar", key="est_kit_cancelar", on_click=_limpar_kit, use_container_width=True)
    if salvar:
        if not str(nome).strip():
            st.error("Escreva o nome do kit.")
        else:
            try:
                novo = E.novo_codigo_interno(E.todos_os_codigos(prods, codigos))
                foto_id, af = foto_da_tela(foto, f"kit_{novo}")
                E.gravar_codigo(E.linha_de_codigo(novo, "kit", nome, "", dict(kit), quem,
                                                  _quando(), foto_id=foto_id))
                ss["est_etiqueta_nova"] = (novo, str(nome).strip())
                _avisar(*_com_foto(f"✓ Kit «{str(nome).strip()}» criado com o código {novo}.", af))
                _limpar_kit()
                st.rerun()
            except Exception as e:
                st.error(f"Não gravei o kit — a planilha respondeu: {e}")


def _kits_cadastrados(codigos, por_id, saldo, prods=()):
    ss = st.session_state
    st.markdown("**Kits cadastrados**")
    kits = [k for k in codigos if k.get("tipo") == "kit"]
    if not kits:
        st.caption("Nenhum kit ainda.")
    todos = len(kits) > KITS_NA_TELA and st.toggle(
        f"Ver todos os {len(kits)} kits", key="est_kits_todos")
    abertos = (ss.get("est_kit_ed"), ss.get("est_imprimir"))
    for k in kits_a_mostrar(kits, todos, abertos):
        with st.container(border=True):
            st.markdown(kit_card_html(k, por_id, saldo), unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            if c1.button("🖨 imprimir", key=f"est_kp_{k['codigo']}", use_container_width=True):
                ss["est_imprimir"] = k["codigo"]
            c2.button("✎ editar", key=f"est_ke_ab_{k['codigo']}", use_container_width=True,
                      on_click=_abrir_ed_kit, args=(k["codigo"],))
            if ss.get("est_kit_ed") == k["codigo"]:
                _editar_kit(k, por_id, prods)
            if ss.get("est_imprimir") == k["codigo"]:
                _etiqueta(k["codigo"], k.get("nome"), " · ".join(
                    E.nome_completo(por_id.get(pid, {})) for pid in E.itens_do_codigo(k)))


def _abrir_ed_kit(codigo):
    st.session_state["est_kit_ed"] = codigo


def _fechar_ed_kit():
    ss = st.session_state
    ss.pop("est_kit_ed", None)
    ss["est_kit_ek"] = int(ss.get("est_kit_ek") or 0) + 1      # campos e foto nascem limpos


def _ch_kit(campo, codigo, extra=""):
    return f"est_ked_{campo}_{st.session_state.get('est_kit_ek', 0)}_{codigo}{extra}"


def receita_editada(atual, digitados, novo_pid="", novo_q=0):
    """({produto_id: qtd}, erro) da receita depois do ✎ editar do kit. Pura.

    Quantidade 0 tira o item; o item novo soma ao que já existir dele."""
    fora = {}
    for pid in atual:
        q = int(digitados.get(pid, atual[pid]) or 0)
        if q > 0:
            fora[pid] = q
    if novo_pid and int(novo_q or 0) > 0:
        fora[novo_pid] = fora.get(novo_pid, 0) + int(novo_q)
    if not fora:
        return {}, "o kit ficou sem item nenhum."
    return fora, ""


def _salvar_kit(codigo, atual, opcoes):
    """Callback: nome, foto e itens do kit, de uma vez."""
    import json as _json
    ss = st.session_state
    nome = " ".join(str(ss.get(_ch_kit("nome", codigo)) or "").split())
    if not nome:
        _avisar("Nada foi gravado — falta o nome do kit.", True)
        return
    rec, erro = receita_editada(atual, {pid: ss.get(_ch_kit("q", codigo, f"_{pid}")) for pid in atual},
                                opcoes.get(ss.get(_ch_kit("novo", codigo)) or "", ""),
                                ss.get(_ch_kit("novo_q", codigo)) or 0)
    if erro:
        _avisar(f"Nada foi gravado — {erro}", True)
        return
    try:
        mud = {"nome": nome, "itens": _json.dumps(rec, ensure_ascii=False)}
        foto_id, af = foto_da_tela(ss.get(_ch_kit("foto", codigo)), f"kit_{codigo}")
        if foto_id:
            mud["foto_id"] = foto_id
        E.atualizar_codigos({codigo: mud})
        _avisar(*_com_foto("✓ Kit atualizado.", af))
        _fechar_ed_kit()
    except Exception as e:
        _avisar(f"Não gravei — a planilha respondeu: {e}", True)


def _editar_kit(k, por_id, prods):
    """O ✎ editar do kit INTEIRO (dono, 17/11: «e para editar a foto do kit?
    Eu tenho que falar absolutamente tudo?»): nome, foto e itens — quanto de
    cada, tirar (0) e pôr um novo — com um Salvar e um Cancelar."""
    ss = st.session_state
    cod = k["codigo"]
    atual = E.itens_do_codigo(k)
    with st.container(border=True):
        ss.setdefault(_ch_kit("nome", cod), str(k.get("nome") or ""))
        st.text_input("Nome do kit", key=_ch_kit("nome", cod))
        st.file_uploader("Foto do kit", type=None, key=_ch_kit("foto", cod))
        st.markdown("**Itens** — 0 tira do kit")
        for pid, q in atual.items():
            a, b = st.columns([3, 1], vertical_alignment="center")
            a.markdown(_esc(E.nome_completo(por_id.get(pid, {})) or "?"))
            ss.setdefault(_ch_kit("q", cod, f"_{pid}"), int(q))
            b.number_input("Qtd", min_value=0, step=1, key=_ch_kit("q", cod, f"_{pid}"),
                           label_visibility="collapsed")
        opcoes = {E.nome_completo(p): p["id"] for p in sorted(
            E.ativos(prods), key=lambda p: E._sem_acento(E.nome_completo(p))) if p["id"] not in atual}
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        a.selectbox("Pôr mais um item", [""] + list(opcoes), key=_ch_kit("novo", cod),
                    format_func=lambda x: x or "— escolha um produto —")
        b.number_input("Qtd", min_value=0, step=1, value=1, key=_ch_kit("novo_q", cod))
        c1, c2 = st.columns(2)
        c1.button("Salvar kit", key=f"est_ked_ok_{cod}", type="primary", use_container_width=True,
                  on_click=_salvar_kit, args=(cod, atual, opcoes))
        c2.button("Cancelar", key=f"est_ked_cx_{cod}", use_container_width=True, on_click=_fechar_ed_kit)


# ── PAINEL (Parte 5) ─────────────────────────────────────────────────────────

def _r0(v):
    return f"R$ {v:,.0f}".replace(",", ".")


def _por_conta_txt(pn):
    """' · ML1 3 · Shopee 1 2': as peças de cada Full, somadas. Pura."""
    t = {}
    for l in pn["linhas"]:
        for loc, q in l.get("por_full", {}).items():
            t[loc] = t.get(loc, 0) + max(q, 0)
    return "".join(f' · {E.FULLS[loc].replace("Full ", "")} {q}' for loc, q in t.items() if q)


def topo_painel_html(pn):
    """Os quatro quadros do topo. Pura."""
    pct = (pn["valor_parado"] / pn["valor"] * 100) if pn["valor"] else 0
    q = [("VALOR EM ESTOQUE", _r0(pn["valor"]), f'a custo · {pn["pecas_fisico"] + pn["pecas_full"]} peças · '
          f'{pn["produtos"]} produtos', "#E8EAED"),
         ("ESTOQUE FÍSICO", _r0(pn["valor_fisico"]), f'{pn["pecas_fisico"]} peças', "#E8EAED"),
         ("ESTOQUE FULL", _r0(pn["valor_full"]), f'{pn["pecas_full"]} peças' + _por_conta_txt(pn),
          "#7db4ec"),
         ("PARADO HÁ MAIS DE 3 MESES", _r0(pn["valor_parado"]), f'{len(pn["parados"])} produtos · '
          f'{pct:.1f}% do valor'.replace(".", ","), "#f0c060")]
    return ('<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:8px 0">'
            + "".join(f'<div style="padding:12px;border-radius:12px;background:#2c2c2c">'
                      f'<div style="font-size:11px;color:#9AA3AE;letter-spacing:.1em">{t}</div>'
                      f'<div style="font-size:22px;font-weight:800;color:{c}">{v}</div>'
                      f'<div style="font-size:12px;color:#9AA3AE">{d}</div></div>' for t, v, d, c in q)
            + "</div>")


def faixas_html(pn):
    """As três faixas de idade, com barra proporcional ao valor. Pura."""
    tot = sum(pn["faixas"].values()) or 1
    rot = [("ok", "até 3 meses", "#4CC38A"), ("atencao", "3 a 5 meses · atenção", "#f0c060"),
           ("critico", "mais de 5 meses · crítico", "#E5534B")]
    return "".join(
        f'<div style="margin-top:8px"><div style="display:flex;justify-content:space-between;font-size:13px">'
        f'<span>{r}</span><b style="color:{c}">{_r0(pn["faixas"][f])}</b></div>'
        f'<div style="height:8px;border-radius:4px;background:#222;margin-top:4px">'
        f'<div style="width:{pn["faixas"][f] / tot * 100:.0f}%;height:8px;border-radius:4px;background:{c}">'
        f'</div></div></div>' for f, r, c in rot)


def _meses_txt(dias):
    if dias is None:
        return "—"
    m = dias // 30
    return f"{m} mês" if m == 1 else (f"{m} meses" if m else f"{dias} dias")


def _marcar(pid, quem):
    try:
        E.marcar_comprado(pid, quem, _quando())
        _avisar("✓ Marcado como comprado.")
    except Exception as e:
        _avisar(f"Não gravei — a planilha respondeu: {e}", True)


def sem_sku_html(lista):
    """A lista «Produtos sem SKU», para pôr o SKU depois (dono, 12/11). Pura."""
    if not lista:
        return ""
    itens = "".join(f'<div style="font-size:13px;margin-top:4px"><b>{_esc(E.nome_completo(p))}</b> '
                    f'<span style="color:#9AA3AE">· {_esc(p.get("codigo_fornecedor") or p.get("ean"))}'
                    f' · {_esc(m)}</span></div>' for p, m in lista)
    return (f'<div style="padding:12px 14px;border-radius:12px;background:#4a3a1a;margin:8px 0">'
            f'<div style="color:#f0c060;font-weight:800">⚠️ PRODUTOS SEM SKU · {len(lista)}</div>'
            f'<div style="color:#E8EAED;font-size:12px">sem o SKU, o custo não vem do Controle MS. '
            f'Bipe o produto na Entrada → ✎ Editar produto.</div>{itens}</div>')


def _alerta_sem_sku(prods):
    tab, erro = _tabela_sku()
    lista = E.sem_sku(prods, tab)
    if lista:
        st.markdown(sem_sku_html(lista), unsafe_allow_html=True)
    if erro:
        st.caption(f"Não consegui ler a aba {E.ABA_SKU} do Controle MS ({erro}): a lista acima só "
                   "mostra quem está SEM SKU, e não confere se o SKU existe na planilha.")


def agrupar_por_produto(linhas):
    """UMA linha por produto, as variações dentro dela (dono, 17/11: «não é
    para cada variação duplicar a linha… vai poluir demais»). Pura.

    Junta pelo código de barras (sem código, cada linha é dela mesma). Soma
    peças e valor; a idade é a da variação mais antiga, a última saída é a
    mais recente. `produto` é a primeira variação (foto, código, SKU), e
    `variacoes` traz os ids de todas — o histórico e a ficha usam as todas.
    """
    grupos, ordem = {}, []
    for l in linhas:
        p = l["produto"]
        chave = E.limpar_codigo(p.get("ean")) or p["id"]
        if chave not in grupos:
            grupos[chave] = []
            ordem.append(chave)
        grupos[chave].append(l)
    fora = []
    for ch in ordem:
        ls = grupos[ch]
        if len(ls) == 1:
            fora.append({**ls[0], "variacoes": [ls[0]["produto"]["id"]], "n_var": 1})
            continue
        p0 = ls[0]["produto"]
        por_full = {}
        for l in ls:
            for k, q in l.get("por_full", {}).items():
                por_full[k] = por_full.get(k, 0) + q
        dias = [l["dias"] for l in ls if l.get("dias") is not None]
        saidas = [l["ultima_saida"] for l in ls if l.get("ultima_saida")]
        custos = sorted({round(float(l.get("custo") or 0), 2) for l in ls})
        fora.append({
            "produto": p0, "variacoes": [l["produto"]["id"] for l in ls], "n_var": len(ls),
            "fisico": sum(l.get("fisico", 0) for l in ls), "full": sum(l.get("full", 0) for l in ls),
            "varejo": sum(l.get("varejo", 0) for l in ls), "atacado": sum(l.get("atacado", 0) for l in ls),
            "por_full": por_full, "custo": custos[0], "custo_max": custos[-1],
            "valor": sum(l.get("valor", 0) for l in ls),
            "dias": max(dias) if dias else None,
            "ultima_saida": max(saidas) if saidas else None})
    return fora


def nome_da_linha(g):
    """«Jogo de Dardo 46cm · 2 variações», ou o nome com a variação quando é uma só. Pura."""
    if g.get("n_var", 1) > 1:
        return f'{E.capitalizar(g["produto"].get("nome"))} · {g["n_var"]} variações'
    return E.nome_completo(g["produto"])


def tabela_produtos(linhas, busca=""):
    """As linhas da tabela, filtradas pela busca como TEXTO (passo 13). Pura.

    Busca por nome, variação, código do fornecedor ou código de barras. O
    "+" de "Porta 2 Relógio + Jóias" é letra, não padrão.
    """
    b = " ".join(str(busca or "").lower().split())
    fora = []
    for l in linhas:
        p = l["produto"]
        alvo = " ".join(str(x or "").lower() for x in (p.get("nome"), p.get("variacao"),
                                                       p.get("codigo_fornecedor"), p.get("ean"),
                                                       p.get("sku"), p.get("sku_atacado"),
                                                       p.get("fornecedor")))
        if b and b not in " ".join(alvo.split()) and E.limpar_codigo(b) != E.limpar_codigo(p.get("ean")):
            continue
        fora.append(l)
    # ORDEM ALFABÉTICA (dono, 17/11), sem acento e sem maiúscula: «Álbum»
    # junto de «album», antes de «Caixa». Era pelo valor. A busca vale para
    # cada variação, e o agrupamento vem depois: «preto» acha o produto.
    return sorted(agrupar_por_produto(fora), key=lambda l: E._sem_acento(nome_da_linha(l)))


def assinatura_da_lista(linhas):
    """Muda quando QUALQUER coisa que a tabela mostra muda. Pura.

    O Streamlit desmarca a tabela quando o DADO muda, não só quando muda a
    lista: a variação nova troca «Embaralhador» por «Embaralhador · 2
    variações» na mesma linha, e o produto fechava (17/11)."""
    import hashlib
    txt = "|".join(repr((l["produto"]["id"], nome_da_linha(l), l.get("fisico"), l.get("full"),
                         l.get("varejo"), l.get("atacado"), l.get("valor"), l.get("custo"),
                         l.get("custo_max"), sorted(l.get("por_full", {}).items()),
                         l.get("ultima_saida"), l.get("dias"),
                         *(l["produto"].get(k) for k in ("foto_id", "sku", "codigo_fornecedor",
                                                         "ean", "fornecedor"))))
                   for l in linhas)
    return hashlib.md5(txt.encode()).hexdigest()[:10]


def produto_escolhido(linhas, sel, guardado, desmarcou, ean_guardado=""):
    """O id do produto aberto no Estoque cadastrado. Pura.

    Linha marcada: ela. `desmarcou` (a MESMA tabela tinha marcação e agora
    não tem): fechou. Tabela desmarcada por ter nascido de novo (variação
    nova, excluída, busca): fica aberto o produto guardado, se ainda está
    na lista. Tratar «sem marcação» como «desmarcou» fechava o produto no
    clique seguinte — o «+ Nova variação» que não abria (17/11).
    """
    ids = [l["produto"]["id"] for l in linhas]
    if sel and sel[0] < len(ids):
        return ids[sel[0]]
    if desmarcou or not guardado:
        return None
    if guardado in ids:
        return guardado
    # A variação aberta foi excluída: fica aberta outra do mesmo produto.
    return next((l["produto"]["id"] for l in linhas
                 if ean_guardado and E.limpar_codigo(l["produto"].get("ean")) == ean_guardado), None)


def opcoes_fornecedor_em_massa(prods):
    """{rótulo: [ids das variações]} — UM produto por código, em ordem
    alfabética, com o fornecedor que já tem. Pura."""
    por = {}
    for p in E.ativos(prods):
        ch = E.limpar_codigo(p.get("ean")) or p["id"]
        por.setdefault(ch, []).append(p)
    fora = {}
    for vs in sorted(por.values(), key=lambda vs: E._sem_acento(E.capitalizar(vs[0].get("nome")))):
        f = str(vs[0].get("fornecedor") or "").strip()
        cod = vs[0].get("codigo_fornecedor") or vs[0].get("ean") or ""
        rot = f'{E.capitalizar(vs[0].get("nome"))} · {cod}' + (f" — {f}" if f else " — sem fornecedor")
        while rot in fora:                   # dois produtos com o mesmo nome e código
            rot += " "
        fora[rot] = [v["id"] for v in vs]
    return fora


def mudancas_fornecedor(opcoes, escolhidos, fornecedor):
    """({id: {"fornecedor": nome}}, erro) do preenchimento em massa. Pura."""
    nome = " ".join(str(fornecedor or "").split())
    if not escolhidos:
        return {}, "Escolha ao menos um produto."
    if not nome:
        return {}, "Escreva o fornecedor."
    return {pid: {"fornecedor": nome} for r in escolhidos for pid in opcoes.get(r, [])}, ""


def opcoes_das_marcadas(marcadas):
    """{nome da linha: ids de todas as variações} das linhas marcadas. Pura."""
    fora = {}
    for l in marcadas:
        rot = nome_da_linha(l)
        while rot in fora:
            rot += " "
        fora[rot] = list(l.get("variacoes") or [l["produto"]["id"]])
    return fora


def _salvar_fornecedor_em_massa(opcoes):
    ss = st.session_state
    k = int(ss.get("est_fm_k") or 0)
    mud, erro = mudancas_fornecedor(opcoes, list(opcoes), ss.get(f"est_fm_nome_{k}"))
    if erro:
        _avisar(f"Nada foi gravado — {erro}", erro=True)
        return
    try:
        E.atualizar_produtos(mud)
        nome = next(iter(mud.values()))["fornecedor"]
        _avisar(f"✓ Fornecedor «{nome}» gravado em {len(opcoes)} produto(s).")
        ss["est_fm_k"] = k + 1                      # o campo nasce limpo
    except Exception as e:
        _avisar(f"Não gravei — a planilha respondeu: {e}", erro=True)


def _fornecedor_em_massa(marcadas):
    """Fornecedor de vários produtos de uma vez (dono, 17/11): os MARCADOS
    nas caixinhas da lista (a do cabeçalho marca todos)."""
    k = int(st.session_state.get("est_fm_k") or 0)
    if len(marcadas) < 2:
        st.caption("🏷 Para preencher o fornecedor de vários de uma vez, marque as caixinhas "
                   "na lista (a do cabeçalho marca todos).")
        return
    opcoes = opcoes_das_marcadas(marcadas)
    with st.container(border=True):
        st.markdown(f"**🏷 Fornecedor dos {len(marcadas)} produtos marcados**")
        st.text_input("Fornecedor", key=f"est_fm_nome_{k}", placeholder="nome do fornecedor")
        st.button(f"Salvar fornecedor nos {len(marcadas)} marcados", key=f"est_fm_ok_{k}", type="primary",
                  on_click=_salvar_fornecedor_em_massa, args=(opcoes,))


def variacao_pode_excluir(v, saldo, codigos=()):
    """(pode, aviso). Pura. Dono, 17/11: «preciso poder excluir a quantidade
    sem ter que dar baixa» — variação COM peça sai, e as peças saem junto
    como ajuste de contagem (o aviso diz quantas). Só a que entra num kit
    não sai: o kit tiraria peça de uma linha que sumiu."""
    if E.kits_com(codigos, v.get("id")):
        return False, "entra num kit — troque o kit antes de excluir"
    q = sum(n for (pid, _loc), n in saldo.items() if pid == v.get("id"))
    if q:
        return True, f"as {q} peça(s) dela saem do estoque como ajuste de contagem, sem baixa"
    return True, ""


def nomes_ja_cadastrados(prods, ean):
    """Os nomes de variação (minúsculos) já ATIVOS neste código. Pura.
    Salvar duas vezes — clique duplo, ou de novo depois de um erro da
    planilha no meio — duplicava todas as variações (dono, 17/11)."""
    ean = E.limpar_codigo(ean)
    return {" ".join(str(p.get("variacao") or "").split()).lower() for p in prods
            if E.limpar_codigo(p.get("ean")) == ean and str(p.get("ativo", "1")).strip() != "0"}


def _pedir_exclusao(pid):
    st.session_state["est_pn_excluir"] = pid


def _cancelar_exclusao():
    st.session_state.pop("est_pn_excluir", None)


def _excluir_variacao(pid, nome, quem=""):
    """Zera as peças (ajuste de contagem) e desativa (ativo=0): some do
    estoque e das buscas; o histórico fica. Lê a planilha na hora: o saldo
    da tela pode ter 2 minutos."""
    try:
        prods, movs, codigos = E.carregar_agora()
        p = next((x for x in prods if x.get("id") == pid), None)
        if p is None:
            _avisar(f"Não achei «{nome}» na planilha — nada foi excluído.", erro=True)
            return
        pode, motivo = variacao_pode_excluir(p, E.saldos(movs), codigos)
        if not pode:
            _avisar(f"«{nome}» {motivo}. Nada foi excluído.", erro=True)
            return
        zera = E.linhas_de_zerar(p, movs, quem, _quando(), "variação excluída no Estoque cadastrado")
        if zera:
            E.enfileirar_movimentos(zera)
        E.atualizar_produtos({pid: {"ativo": "0"}})
        n = -sum(int(m["qtd"]) for m in zera)
        _avisar(f"✓ Variação «{nome}» excluída" + (f" — {n} peça(s) saíram do estoque." if n else "."))
    except Exception as e:
        _avisar(f"Não excluí — a planilha respondeu: {e}", erro=True)
    st.session_state.pop("est_pn_excluir", None)


def _acoes_do_produto(variacoes, pf, quem, saldo):
    """📄 Duplicar e 🗑 Excluir o PRODUTO inteiro (dono, 25/11: «preciso
    excluir esse produto, cadê o botão?»). Excluir pede confirmação."""
    ss = st.session_state
    p0 = variacoes[0]
    ean = E.limpar_codigo(p0.get("ean"))
    nome = E.capitalizar(p0.get("nome"))
    c1, c2, _c3 = st.columns([1.2, 1.4, 4])
    c1.button("📄 Duplicar", key=f"{pf}duplicar", on_click=_duplicar_produto, args=(ean, quem),
              help="Cria uma cópia com « - CÓPIA» no nome e código de barras novo, já aberta para editar. "
                   "SKU, códigos extras e estoque não são copiados.")
    c2.button("🗑 Excluir produto", key=f"{pf}excluir_prod", on_click=_pedir_exclusao_produto, args=(ean,))
    if ss.get("est_pn_excl_prod") == ean:
        ids = {v["id"] for v in variacoes}
        q = sum(n for (pid, _loc), n in (saldo or {}).items() if pid in ids)
        st.warning(f"Excluir **{_esc(nome)}**" + (f" e as {len(variacoes)} variações" if len(variacoes) > 1 else "")
                   + "? " + (f"As {q} peça(s) saem do estoque como ajuste de contagem, sem baixa. " if q else "")
                   + "O histórico fica guardado.")
        a1, a2, _a3 = st.columns([1.2, 1, 4])
        a1.button("Sim, excluir", key=f"{pf}excluir_ok", type="primary", on_click=_excluir_produto,
                  args=(ean, nome, quem))
        a2.button("Cancelar", key=f"{pf}excluir_nao", on_click=_cancelar_exclusao_produto)


def _pedir_exclusao_produto(ean):
    st.session_state["est_pn_excl_prod"] = ean


def _cancelar_exclusao_produto():
    st.session_state.pop("est_pn_excl_prod", None)


def _excluir_produto(ean, nome, quem=""):
    """Todas as variações do produto: zera as peças (ajuste de contagem) e
    desativa (ativo=0) — o mesmo caminho do ✕ da variação, para o produto
    inteiro. Lê a planilha na hora. Produto que entra num kit não sai."""
    ss = st.session_state
    try:
        prods, movs, codigos = E.carregar_agora()
        vs = [p for p in E.ativos(prods) if E.limpar_codigo(p.get("ean")) == E.limpar_codigo(ean)]
        if not vs:
            _avisar(f"Não achei «{nome}» na planilha — nada foi excluído.", erro=True)
            return
        kits = {k.get("nome") or k.get("codigo") for v in vs for k in E.kits_com(codigos, v["id"])}
        if kits:
            _avisar(f"«{nome}» entra em {', '.join(sorted(map(str, kits)))} — troque ou exclua o kit "
                    "antes. Nada foi excluído.", erro=True)
            return
        zera = [m for v in vs for m in E.linhas_de_zerar(v, movs, quem, _quando(),
                                                         "produto excluído no Estoque cadastrado")]
        if zera:
            E.enfileirar_movimentos(zera)
        E.atualizar_produtos({v["id"]: {"ativo": "0"} for v in vs})
        n = -sum(int(m["qtd"]) for m in zera)
        for k in ("est_pn_pid", "est_pn_ean"):
            ss.pop(k, None)
        _avisar(f"✓ Produto «{nome}» excluído" + (f" — {n} peça(s) saíram do estoque." if n else "."))
    except Exception as e:
        _avisar(f"Não excluí — a planilha respondeu: {e}", erro=True)
    finally:
        ss.pop("est_pn_excl_prod", None)


def _duplicar_produto(ean, quem=""):
    """Grava a cópia (estoque.linhas_da_copia) e a deixa ABERTA no quadro
    para editar (dono, 25/11). A busca passa a ser o nome da cópia: ela
    aparece sozinha na lista, sem confundir com o original."""
    ss = st.session_state
    try:
        prods, _movs, cods = E.carregar_agora()
        vs = E.do_codigo(prods, ean)
        if not vs:
            _avisar("Não achei o produto na planilha — nada foi duplicado.", erro=True)
            return
        novo = E.novo_codigo_interno(E.todos_os_codigos(prods, cods))
        copia = E.linhas_da_copia(vs, novo, quem, _quando())
        E.gravar_produtos(copia)
        ss["est_pn_pid"], ss["est_pn_ean"], ss["est_pn_sel"] = copia[0]["id"], novo, False
        ss["est_busca"] = copia[0]["nome"]
        ss.pop("est_pn_excl_prod", None)
        _avisar(f"✓ Cópia criada: «{E.capitalizar(copia[0]['nome'])}» · código {novo} — aberta abaixo "
                "para editar. Preencha o SKU dela (não é copiado: um SKU é de um produto só).")
    except Exception as e:
        _avisar(f"Não dupliquei — a planilha respondeu: {e}", erro=True)


def _variacoes_do_painel(variacoes, saldo, quem, pf):
    """As variações DENTRO do quadro do produto (dono, 17/11): nome e foto
    de cada uma editáveis ali mesmo, ✕ para excluir (com confirmação) e ➕
    Nova variação — tudo gravado pelo «Salvar tudo» do quadro."""
    ss = st.session_state
    st.markdown("**Variações**")
    # DOIS CAMPOS DE ESTOQUE (dono, 26/11: «um nomeado como atacado e outro
    # varejo… fica fácil sabermos onde cada quantidade está cadastrada»).
    try:
        saldo_o = E.saldos_por_origem(E.carregar()[1])
    except Exception:
        saldo_o = {(pid, loc, E.VAREJO): q for (pid, loc), q in saldo.items()}
    h = st.columns([0.6, 2.4, 1.1, 1.1, 2.4, 0.5])
    h[1].caption("Nome")
    if not sem_variacao(variacoes):
        h[2].caption("**Estoque VAREJO**")
        h[3].caption("**Estoque ATACADO**")
    h[4].caption("Foto")
    for v in variacoes:
        c0, c1, c2, c2a, c3, c4 = st.columns([0.6, 2.4, 1.1, 1.1, 2.4, 0.5], vertical_alignment="center")
        c0.markdown(foto_html(v.get("foto_id"), 44), unsafe_allow_html=True)
        ss.setdefault(_ch_vn(pf, v["id"]), str(v.get("variacao") or ""))
        c1.text_input("Nome da variação", key=_ch_vn(pf, v["id"]), label_visibility="collapsed",
                      placeholder="nome da variação")
        # A QUANTIDADE (dono, 17/11: «se eu coloquei errado e precisar
        # editar?»): o físico de cada variação; mudou, o «Salvar tudo» grava
        # a diferença como ajuste — o mesmo caminho da Contagem.
        ss.setdefault(_ch_vq(pf, v["id"]), int(saldo_o.get((v["id"], E.FISICO, E.VAREJO), 0)))
        ss.setdefault(_ch_vqa(pf, v["id"]), int(saldo_o.get((v["id"], E.FISICO, E.ATACADO), 0)))
        _full = sum(q for (pid, loc), q in saldo.items() if pid == v["id"] and E.eh_full(loc))
        _fx = f" No Full: {_full}." if _full else ""
        if not sem_variacao(variacoes):      # sem variação, eles estão na linha do SKU
            c2.number_input("Estoque varejo", step=1, key=_ch_vq(pf, v["id"]), label_visibility="collapsed",
                            help="Peças de VAREJO no físico. Mude para corrigir: grava um ajuste." + _fx)
            c2a.number_input("Estoque atacado", step=1, key=_ch_vqa(pf, v["id"]), label_visibility="collapsed",
                             help="Peças de ATACADO no físico. Mude para corrigir: grava um ajuste." + _fx)
        c3.file_uploader("Foto da variação", type=None, key=_ch_vf(pf, v["id"]),
                         label_visibility="collapsed")
        if str(v.get("foto_id") or "").strip():
            c3.checkbox("🗑 tirar a foto", key=_ch_vrm(pf, v["id"]))
        # A última não tem ✕: excluir a única variação é excluir o produto.
        if len(variacoes) > 1:
            c4.button("✕", key=f"est_pn_x_{v['id']}", help="Excluir esta variação",
                      on_click=_pedir_exclusao, args=(v["id"],))
    _ids = {v["id"] for v in variacoes}
    _tv = sum(q for (pid, loc, o), q in saldo_o.items() if pid in _ids and loc == E.FISICO and o == E.VAREJO)
    _ta = sum(q for (pid, loc, o), q in saldo_o.items() if pid in _ids and loc == E.FISICO and o == E.ATACADO)
    _tf = sum(q for (pid, loc), q in saldo.items() if pid in _ids and E.eh_full(loc))
    st.caption(f"Total do produto no físico: **{_tv} no varejo · {_ta} no atacado**"
               + (f" · {_tf} no Full" if _tf else ""))
    # O FULL DE CADA CONTA, EDITÁVEL (dono, 09/12: «não aparece a opção de
    # alterar o estoque Full, nem o estoque aparece… cada produto precisa ter
    # o estoque disponível para modificações, tanto o físico quanto full»).
    # Um campo por conta; mudou, o «Salvar tudo» grava a diferença como ajuste.
    st.markdown("**Estoque Full** — por conta")
    _lf = [0.6 + 2.4] + [1] * len(E.FULLS)
    hf = st.columns(_lf)
    for i, nome_f in enumerate(E.FULLS.values(), 1):
        hf[i].caption(nome_f.replace("Full ", ""))
    for v in variacoes:
        cf = st.columns(_lf, vertical_alignment="center")
        cf[0].markdown(_esc(E.capitalizar(str(v.get("variacao") or "")) or E.capitalizar(v.get("nome"))))
        for i, (loc, nome_f) in enumerate(E.FULLS.items(), 1):
            ss.setdefault(_ch_vfull(pf, v["id"], loc), int(saldo.get((v["id"], loc), 0)))
            cf[i].number_input(nome_f, step=1, key=_ch_vfull(pf, v["id"], loc), label_visibility="collapsed",
                               help=f"Peças no {nome_f}. Mude para corrigir: grava um ajuste.")
    _sem_conta = sum(q for (pid, loc), q in saldo.items() if pid in _ids and loc == E.FULL)
    if _sem_conta:
        st.caption(f"{_sem_conta} peça(s) no Full sem conta (gravadas antes da separação por conta) "
                   "ficam fora destes campos.")
    # O QUE JÁ FOI CADASTRADO ANTES (17/11): produto sem nome COM estoque ao
    # lado das variações — as peças contam duas vezes. Um clique arruma.
    pai = pai_sem_nome(variacoes) if len(variacoes) > 1 else None
    if pai is not None:
        q_pai = sum(n for (pid, _l), n in saldo.items() if pid == pai["id"])
        st.warning(f"«{E.nome_completo(pai)}» (sem variação) ainda tem {q_pai} peça(s) somando com as "
                   "variações. Com variações, o estoque é só o delas.")
        st.button(f"Zerar «{E.nome_completo(pai)}» e tirar da lista", key="est_pn_zerar_pai",
                  on_click=_zerar_pai_agora, args=(pai, quem))
    alvo = next((v for v in variacoes if v["id"] == ss.get("est_pn_excluir")), None)
    if alvo is not None:
        nome = E.nome_completo(alvo)
        pode, motivo = variacao_pode_excluir(alvo, saldo, E.carregar()[2])
        if not pode:
            st.warning(f"«{nome}» {motivo}.")
            st.button("Ok", key="est_pn_x_ok", on_click=_cancelar_exclusao)
        else:
            st.warning(f"Excluir a variação «{nome}»? Ela some do estoque; o histórico fica."
                       + (f" {motivo[0].upper()}{motivo[1:]}." if motivo else ""))
            a, b = st.columns(2)
            a.button("Sim, excluir", key="est_pn_x_sim", type="primary", use_container_width=True,
                     on_click=_excluir_variacao, args=(alvo["id"], nome, quem))
            b.button("Cancelar", key="est_pn_x_nao", use_container_width=True, on_click=_cancelar_exclusao)
    st.button("➕ Nova variação", key="est_pn_nova_var", on_click=_abrir_nova_variacao)
    _nova_variacao(variacoes, quem, sufixo_ed="_pn", botoes=False, origem_propria=True)


def quadro_trocas_html(trocas):
    """O reembolsado pelo fornecedor e o que ainda está com ele (25/11). Pura."""
    if trocas is None:
        return ('<div style="color:#E5534B;font-size:13px">Não consegui ler as trocas no fornecedor '
                '— o reembolsado não está somado aqui.</div>')
    pend = sum(E.pendente_da_troca(t) for t in trocas)
    val_pend = sum(E.pendente_da_troca(t) * E.numero(t.get("custo_unit")) for t in trocas)
    return (f'<div style="display:flex;gap:12px;margin:10px 0">'
            f'<div style="flex:1;background:#2b2f36;border-radius:12px;padding:12px 16px">'
            f'<div style="font-size:11px;color:#9AA3AE;letter-spacing:.1em">💰 REEMBOLSADO PELO FORNECEDOR · TOTAL</div>'
            f'<div style="font-size:24px;font-weight:800">{_rs(E.total_reembolsado(trocas))}</div></div>'
            f'<div style="flex:1;background:#2b2f36;border-radius:12px;padding:12px 16px">'
            f'<div style="font-size:11px;color:#9AA3AE;letter-spacing:.1em">🔁 NO FORNECEDOR AGORA</div>'
            f'<div style="font-size:24px;font-weight:800">{pend} peça(s) · {_rs(val_pend)}</div></div></div>')


def _painel_resumo(quem):
    """A aba «📈 Painel» (dono, 17/11): os quadros de valor, o tempo parado e
    a lista do Renan saíram do Estoque cadastrado — «o painel ainda vamos
    desenvolver o que quero ver», então ficam aqui por enquanto."""
    import placar_core as _pc
    ss = st.session_state
    aviso = ss.pop("est_aviso", None)
    if aviso:
        (st.error if aviso[1] else st.success)(aviso[0])
    try:
        prods, movs, codigos = E.carregar()
        marcados = E.marcados_de(E.compras())
    except Exception as e:
        st.error(f"Não consegui ler o estoque na planilha: {e}")
        return
    pn = E.painel(prods, movs, _pc.agora_br().date())
    st.markdown(topo_painel_html(pn), unsafe_allow_html=True)
    try:
        _trs = E.trocas()
    except Exception:
        _trs = None
    st.markdown(quadro_trocas_html(_trs), unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Tempo parado · conta desde o registro**")
        st.markdown(faixas_html(pn), unsafe_allow_html=True)
        for l in pn["parados"][:5]:
            p = l["produto"]
            cor = "#E5534B" if l["faixa"] == "critico" else "#f0c060"
            st.markdown(f'<div style="display:flex;gap:8px;align-items:center;font-size:13px;margin-top:6px">'
                        f'{foto_html(p.get("foto_id"), 30)}<b style="flex:1">{_esc(E.nome_completo(p))}</b>'
                        f'<span style="color:{cor};font-weight:800">{_meses_txt(l["dias"])}</span>'
                        f'<span>{max(l["fisico"], 0) + max(l["full"], 0)} un</span>'
                        f'<b>{_r0(l["valor"])}</b></div>', unsafe_allow_html=True)
        if len(pn["parados"]) > 5:
            st.caption(f'+ {len(pn["parados"]) - 5} — estão todos na tabela abaixo, pela coluna "No estoque há".')
    with c2:
        st.markdown("**Lista de compra do Renan**")
        lista = E.lista_de_compra(prods, movs, codigos, marcados)
        if not lista:
            st.caption("Nada faltando.")
        for i in lista:
            p = i["produto"]
            a, b = st.columns([3, 1.2])
            a.markdown(f'**{_esc(E.nome_completo(p))}**  \n:red[{_esc(i["motivo"])}]')
            if i["comprado"]:
                b.markdown(":green[✓ comprado]")
            else:
                b.button("marcar comprado", key=f"est_cmp_{p['id']}", on_click=_marcar,
                         args=(p["id"], quem), use_container_width=True)
        st.caption("Entra sozinho quando vende sem estoque ou um kit trava. Sai sozinho quando a "
                   "mercadoria dá entrada.")


def nome_do_excel(agora):
    """estoque_studio_AAAA-MM-DD_HHMM.xlsx (dono, 15/12). Pura."""
    return f"estoque_studio_{agora:%Y-%m-%d_%H%M}.xlsx"


def _gerar_excel():
    """Gera o .xlsx SÓ NO CLIQUE (Regra 8): no desenho da tela ele rodaria a
    cada tecla da busca. O saldo é o da tela (E.carregar, o mesmo cache)."""
    import placar_core as _pc
    ss = st.session_state
    try:
        prods, movs, _c = E.carregar()
        agora = _pc.agora_br()
        linhas = E.linhas_do_excel(prods, movs, agora.date())
        ss["est_xlsx"] = (nome_do_excel(agora), E.xlsx_do_estoque(linhas), len(linhas))
    except Exception as e:
        ss.pop("est_xlsx", None)
        _avisar(f"Não gerei a planilha — {e}", True)


def _baixar_estoque():
    """⬇ Baixar estoque (Excel), no topo do Estoque cadastrado, discreto."""
    pronto = st.session_state.get("est_xlsx")
    _, a, b = st.columns([4, 1.6, 2.2], vertical_alignment="center")
    a.button("⬇ Baixar estoque (Excel)", key="est_xlsx_gerar", on_click=_gerar_excel,
             use_container_width=True, help="Uma linha por produto/variação, com estoque zero inclusive.")
    if pronto:
        b.download_button(f"💾 {pronto[0]} ({pronto[2]} linhas)", data=pronto[1], file_name=pronto[0],
                          mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                          key="est_xlsx_baixar", use_container_width=True)


def _painel(quem):
    import gdrive
    import pandas as pd
    import placar_core as _pc
    ss = st.session_state
    aviso = ss.pop("est_aviso", None)
    if aviso:
        (st.error if aviso[1] else st.success)(aviso[0])
    _mostrar_desconhecido()
    try:
        prods, movs, codigos = E.carregar()
    except Exception as e:
        st.error(f"Não consegui ler o estoque na planilha: {e}")
        return
    pn = E.painel(prods, movs, _pc.agora_br().date())
    _baixar_estoque()
    _alerta_sem_sku(prods)
    pendentes = E.sem_preco_no_estoque(prods, movs)
    _alerta_sem_preco(pendentes)
    st.markdown("**Todos os produtos**")
    c_b, c_f = st.columns([3, 1.3], vertical_alignment="center")
    busca = c_b.text_input("Buscar", key="est_busca", placeholder="🔎 nome, código ou bipe",
                           label_visibility="collapsed")
    # O FILTRO DOS PENDENTES (dono, 25/11): só quem tem peça numa origem sem
    # SKU e custo dela — a lista do alerta, para corrigir um a um.
    so_pend = c_f.toggle(f"Só pendentes de SKU/custo ({len(pendentes)})", key="est_so_pend",
                         disabled=not pendentes)
    linhas = filtrar_pendentes(tabela_produtos(pn["linhas"], busca), pendentes, so_pend)
    df = pd.DataFrame([{
        "foto": (gdrive.url_thumbnail(E.foto_principal(l["produto"]), 120)
                 if E.foto_principal(l["produto"]) else ""),
        "Produto": nome_da_linha(l),
        "Código": l["produto"].get("codigo_fornecedor") or "—",
        "Código de barras": E.limpar_codigo(l["produto"].get("ean")) or "—",
        "Fornecedor": l["produto"].get("fornecedor") or "—",
        "SKU": E.normalizar_sku(l["produto"].get("sku")) or "—",
        "Físico": l["fisico"], "Full": l["full"],
        "Varejo · atacado": f'{l.get("varejo", 0)} · {l.get("atacado", 0)}',
        "Full por conta": " · ".join(f'{E.FULLS[k].replace("Full ", "")} {q}'
                                     for k, q in l.get("por_full", {}).items()) or "—",
        "Custo": (_rs(l["custo"]) if l.get("custo_max", l["custo"]) == l["custo"]
                  else f'{_rs(l["custo"])} a {_rs(l["custo_max"])}'), "Valor": _r0(l["valor"]),
        "No estoque há": _meses_txt(l["dias"]),
        "Última saída": l["ultima_saida"].strftime("%d/%m") if l["ultima_saida"] else "—",
    } for l in linhas])
    if df.empty:
        st.caption("Nenhum produto" + (" com essa busca." if busca else " cadastrado ainda."))
        return
    # O PRODUTO ESCOLHIDO NÃO SOME (dono, 17/11: «clico em + nova variação
    # e não abre»). Salvar uma variação põe uma linha nova na lista, e o
    # Streamlit desmarca a tabela — o produto, o botão e as variações sumiam.
    # Lista nova = tabela nova (a chave leva a assinatura) e o produto
    # escolhido vem do que foi guardado; lista igual, vale o clique.
    sig = assinatura_da_lista(linhas)
    ev = st.dataframe(df, hide_index=True, use_container_width=True, on_select="rerun",
                      selection_mode="multi-row", key=f"est_tab_{sig}",
                      column_config={"foto": st.column_config.ImageColumn("", width="small")})
    st.caption(f"{len(linhas)} produto(s)" + (f" com «{busca.strip()}»" if busca.strip() else "")
               + (" · só os pendentes de SKU/custo" if so_pend else ""))
    # VÁRIAS MARCADAS (dono, 17/11: «selecionar os produtos nas caixinhas, na
    # lista, para colocar o fornecedor em massa»): uma marcada abre o
    # produto; duas ou mais (ou a caixinha de todos) abrem o fornecedor.
    marcadas = [linhas[i] for i in (getattr(getattr(ev, "selection", None), "rows", []) or [])
                if i < len(linhas)]
    _fornecedor_em_massa(marcadas)
    sel = [linhas.index(marcadas[0])] if len(marcadas) == 1 else []
    if len(marcadas) > 1:
        ss["est_pn_sig"], ss["est_pn_pid"], ss["est_pn_sel"] = sig, None, True
        return
    desmarcou = ss.get("est_pn_sig") == sig and bool(ss.get("est_pn_sel")) and not sel
    pid = produto_escolhido(linhas, sel, ss.get("est_pn_pid"), desmarcou, ss.get("est_pn_ean", ""))
    p = next((l["produto"] for l in linhas if l["produto"]["id"] == pid), None)
    ss["est_pn_sig"], ss["est_pn_pid"], ss["est_pn_sel"] = sig, pid, bool(sel)
    ss["est_pn_ean"] = E.limpar_codigo(p.get("ean")) if p else ""
    if p:
        # ✎ EDITAR NO ESTOQUE CADASTRADO (dono, 17/11: «cadê o botão de
        # editar? preciso pôr foto»). O mesmo editor da Entrada, com todos
        # os campos; sufixo próprio nas chaves.
        _vs_pn = E.do_codigo(prods, p.get("ean")) or [p]
        _editar_produto(_vs_pn, quem, sufixo="_pn", saldo=E.saldos(movs))
        # Uma linha por produto: o histórico é o de TODAS as variações dele.
        _ids_pn = {v["id"]: v for v in _vs_pn}
        _multi = len(_vs_pn) > 1
        st.markdown(f"**Histórico · {_esc(E.capitalizar(p.get('nome')) if _multi else E.nome_completo(p))}**")
        hist = [m for m in movs if m.get("produto_id") in _ids_pn][-30:]
        st.dataframe(pd.DataFrame([{**({"Variação": E.capitalizar(str(_ids_pn[m["produto_id"]].get("variacao")
                                                                    or "—"))} if _multi else {}),
                                    "Quando": m.get("quando"), "O quê": m.get("tipo"),
                                    "Onde": E.NOME_LOCAL.get(m.get("local"), m.get("local")),
                                    "Qtd": E.inteiro(m.get("qtd")), "Quem": m.get("quem"),
                                    "Obs": m.get("obs")} for m in reversed(hist)]),
                     hide_index=True, use_container_width=True)
    else:
        st.caption("Clique numa linha para ✎ editar o produto (foto, SKU, custo, nome…) "
                   "e ver o histórico de entradas e saídas.")


# ── CONTAGEM (Parte 6) ───────────────────────────────────────────────────────

# A CÂMERA DO CELULAR. O Safari do iPhone não lê código de barras sozinho
# (não tem BarcodeDetector): a leitura vem da biblioteca html5-qrcode, que
# traz o decodificador dela. O código lido é entregue à MESMA barra do
# leitor USB — um caminho só para o bipe, venha de onde vier.
_CAMERA = """<div id="leitor" style="width:100%;max-width:420px;margin:auto"></div>
<div id="msg" style="font:13px sans-serif;color:#9AA3AE;text-align:center;margin-top:4px"></div>
<script src="https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js"></script>
<script>
(function () {
  var W = window.parent, ultimo = '', visto = 0;
  function entrega(cod) {
    // A MESMA ETIQUETA PARADA NA FRENTE não conta de novo: a câmera lê dez
    // vezes por segundo. Só volta a contar depois que ela SAIU da imagem
    // (mais de 1,2 s sem ser vista) — para contar duas iguais, tira e põe.
    var agora = Date.now();
    var parada = (cod === ultimo && agora - visto < 1200);
    visto = agora; ultimo = cod;
    if (parada) return;
    var b = W.document.querySelector('.st-key-est_bipe input');
    if (!b) return;
    Object.getOwnPropertyDescriptor(W.HTMLInputElement.prototype, 'value').set.call(b, cod);
    b.dispatchEvent(new Event('input', {bubbles: true}));
    b.focus();  // rola de propósito: o código lido abre a ficha logo abaixo da barra
    setTimeout(function () { b.blur(); }, 60);
    if (navigator.vibrate) navigator.vibrate(80);
    document.getElementById('msg').textContent = 'lido: ' + cod;
  }
  try {
    var F = Html5QrcodeSupportedFormats;
    var h = new Html5Qrcode('leitor', {formatsToSupport: [F.EAN_13, F.EAN_8, F.UPC_A, F.UPC_E, F.CODE_128]});
    h.start({facingMode: 'environment'}, {fps: 10, qrbox: {width: 260, height: 110}}, entrega,
            function () {}).catch(function (e) {
      document.getElementById('msg').textContent = 'Câmera não abriu: ' + e + ' — permita a câmera no navegador.';
    });
  } catch (e) {
    document.getElementById('msg').textContent = 'Leitor da câmera não carregou: ' + e;
  }
})();
</script>"""


def _bipe_na_contagem(cod):
    """Cada bipe do mesmo produto soma 1; bipou outro, o anterior é gravado."""
    ss = st.session_state
    try:
        prods, _m, codigos = E.carregar()
    except Exception as e:
        _avisar(f"Não consegui ler o estoque: {e}", True)
        return
    var = E.do_codigo(prods, cod)
    if not var:
        if E.codigo_gerado(codigos, cod):
            _avisar("Esse é um código de kit/quantidade: no inventário, bipe cada PRODUTO.", True)
        else:
            ss["est_desconhecido"] = cod
        return
    if len(var) > 1:
        ss["est_ct_escolha"] = cod
        return
    _contar(var[0]["id"])


def lado_do_bipe(p):
    """Para onde vai o bipe do inventário: o produto SÓ de atacado conta no
    atacado; o resto, no varejo (o de sempre). Pura."""
    return E.ATACADO if E.so_atacado(p) else E.VAREJO


def _contar(pid):
    """O bipe soma 1 no lado do produto. O OUTRO lado nasce com o que o
    sistema tem dele: sem ninguém mexer, ele não muda (o atacado que ninguém
    contou não pode virar zero)."""
    ss = st.session_state
    ss.pop("est_ct_escolha", None)
    atual = ss.get("est_ct")
    if atual and atual["pid"] == pid:
        if atual.get("lado") == E.ATACADO:
            ss["est_ct_qa"] = int(ss.get("est_ct_qa", 0) or 0) + 1
            return
        ss["est_ct_q"] = int(ss.get("est_ct_q", 0) or 0) + 1
        return
    if atual:
        _gravar_contado()
    try:
        prods, movs, _c = E.carregar()
    except Exception as e:
        _avisar(f"Não consegui ler o estoque: {e}", True)
        return
    p = next((x for x in prods if x["id"] == pid), {"id": pid})
    so = E.saldos_por_origem(movs)
    lado = lado_do_bipe(p)
    ss["est_ct"] = {"pid": pid, "lado": lado}
    ss["est_ct_q"] = 1 if lado == E.VAREJO else int(so.get((pid, E.FISICO, E.VAREJO), 0))
    ss["est_ct_qa"] = 1 if lado == E.ATACADO else int(so.get((pid, E.FISICO, E.ATACADO), 0))


def contado_invalido(qv, qa, sis_v, sis_a):
    """A frase que barra o CONFIRMAR, ou "". Pura.

    Contagem negativa não existe. Mas o lado que ninguém mexeu chega com o
    saldo do sistema, e ele PODE ser negativo (vendeu sem peça): esse passa,
    e fica como está — só o negativo que alguém DIGITOU é barrado."""
    for nome, q, sis in (("varejo", qv, sis_v), ("atacado", qa, sis_a)):
        if q is not None and int(q) < 0 and int(q) != int(sis):
            return f"Contado {nome} não pode ser negativo ({int(q)}): nada foi gravado."
    return ""


def _gravar_contado():
    """CONFIRMAR E PRÓXIMO (dono, 15/12): o confirmado VIRA o físico de varejo
    e de atacado do produto, NA HORA — o mesmo ajuste do Estoque cadastrado,
    com quem e quando. E fica o registro do que foi contado, onde, para o
    aviso de «já inventariado em outro lugar». Callback."""
    ss = st.session_state
    atual = ss.get("est_ct")
    if not atual:
        return
    qv, qa = ss.get("est_ct_q"), ss.get("est_ct_qa")
    try:
        # SEM REDE NO CALLBACK DO BIPE (Triagem/Testador, 31/12): este é o
        # callback da troca de produto no Inventário. Com `carregar_agora` e
        # o contado gravado aqui, a passada esperava ~1,5 s de planilha e os
        # bipes da rajada que chegavam nela SUMIAM (5,4,4 e 4 no lugar de 5).
        # O saldo é o do PROCESSO — a leitura + o que este Studio acabou de
        # gravar + o que está na fila (`com_anexadas`/`com_pendentes`):
        # todo bipe daqui entra; só edição à mão na planilha nos últimos
        # 2 min fica de fora.
        prods, movs, _c = E.carregar()
        p = next((x for x in prods if x["id"] == atual["pid"]), None)
        if p is None:
            _avisar("Não achei o produto no estoque — bipe de novo.", True)
            return
        onde = " ".join(str(ss.get("est_ct_onde") or "").split())
        quem, quando = ss.get("est_quem", ""), _quando()
        so = E.saldos_por_origem(movs)
        erro = contado_invalido(qv, qa, so.get((p["id"], E.FISICO, E.VAREJO), 0),
                                so.get((p["id"], E.FISICO, E.ATACADO), 0))
        if erro:
            _avisar(erro, True)
            return
        linhas = E.linhas_de_inventario(p, qv, qa, so, quem, quando, onde)
        E.enfileirar_movimentos(linhas)
        E.enfileirar_contado(E.INVENTARIO, p["id"], int(qv or 0) + int(qa or 0), onde, quem, quando)
        antes = (int(so.get((p["id"], E.FISICO, E.VAREJO), 0)), int(so.get((p["id"], E.FISICO, E.ATACADO), 0)))
        _avisar(f"✓ Inventário de «{E.nome_completo(p)}»: varejo {antes[0]} → {int(qv or 0)} · "
                f"atacado {antes[1]} → {int(qa or 0)}"
                + ("" if linhas else " (bateu, nada a ajustar)") + f" · por {quem or '—'}.")
        for k in ("est_ct", "est_ct_q", "est_ct_qa"):
            ss.pop(k, None)
    except Exception as e:
        _avisar(f"Não gravei o inventário — a planilha respondeu: {e}", True)


def _ajustar(cid, quem):
    # O FECHAMENTO ESPERA A FILA (31/12): ele lê o contado e grava o ajuste
    # SÍNCRONO; com contado ou movimento ainda na fila, fecharia contra uma
    # planilha que não tem tudo.
    if E.fila_situacao().get("bipes"):
        _avisar("Ainda há lançamento indo para a planilha — espere o aviso sumir e feche de novo.", True)
        return
    try:
        prods, movs, _c = E.carregar()
        _cs, contados = E.contagem()
        fech = E.fechamento(prods, movs, contados, cid)
        E.gravar_movimentos(E.linhas_de_ajuste(fech, quem, _quando(), cid, movs=movs))
        E.fechar_contagem(cid, quem, _quando())
        _avisar(f"✓ Contagem antiga fechada: {fech['diferenca']} produto(s) ajustado(s), "
                f"{fech['bateu']} bateram.")
    except Exception as e:
        _avisar(f"Não fechei — a planilha respondeu: {e}", True)


def _contagem(quem):
    """O INVENTÁRIO (dono, 15/12). Não abre nem fecha nada: cada produto
    confirmado já corrige o estoque.

    A CONTAGEM ANTIGA QUE FICOU ABERTA: o que foi contado nela ainda não
    mexeu no estoque. Ela some da frente, mas o gestor a fecha por aqui, do
    jeito de antes — o histórico não se perde e nada é aplicado duas vezes (o
    Inventário grava com a contagem `INVENTARIO`, que o fechamento não lê)."""
    import auth
    ss = st.session_state
    aviso = ss.pop("est_aviso", None)
    if aviso:
        (st.error if aviso[1] else st.success)(aviso[0])
    _mostrar_desconhecido()
    try:
        prods, movs, _c = E.carregar()
        contagens, contados = E.contagem()
    except Exception as e:
        st.error(f"Não consegui ler o estoque na planilha: {e}")
        return
    por_id = {p["id"]: p for p in prods}
    _tela_contar(por_id, contados, prods, movs, quem)
    aberta = E.contagem_aberta(contagens)
    if aberta and auth.eh_gestor(quem):
        with st.expander(f'📋 Contagem antiga aberta em {str(aberta.get("aberta_em"))[:10]} '
                         f'por {aberta.get("aberta_por")} — fechar (gestor)'):
            st.caption("O que foi contado nela ainda NÃO mexeu no estoque. Feche para aplicar, "
                       "como antes; o Inventário de agora já corrige na hora e não entra aqui.")
            _tela_fechar(prods, movs, contados, aberta["id"], quem)


def inventario_html(p, so):
    """O produto bipado no Inventário (layout de 15/12): a foto grande e
    quadrada na altura do quadro, e à direita nome, códigos e os quadrinhos
    de varejo e atacado. Pura. Sem linha em branco (markdown do Streamlit)."""
    import gdrive
    fid = E.foto_principal(p)
    url = gdrive.url_thumbnail(fid, 600) if fid else None
    foto = (f'<img src="{_esc(url)}" style="width:230px;height:230px;object-fit:cover;border-radius:14px;'
            'flex:none">' if url else
            '<div style="width:230px;height:230px;border-radius:14px;background:#444;flex:none;display:flex;'
            'align-items:center;justify-content:center;color:#9AA3AE;font-size:13px">Sem foto</div>')
    pid = str(p.get("id"))

    def _qd(rot, val):
        return (f'<div style="flex:1;min-width:90px;padding:6px 10px;border-radius:10px;background:#263b30">'
                f'<div style="font-size:11px;color:#9AA3AE">{rot}</div>'
                f'<div style="font-weight:700">{_esc(val)}</div></div>')

    def _linha(nome, sku, custo, origem):
        return ('<div style="display:flex;gap:6px;margin-top:6px">'
                + _qd(f"SKU {nome}", E.normalizar_sku(sku) or "—")
                + _qd(f"Custo {nome}", _rs(E.numero(custo)) if E.numero(custo) > 0 else "—")
                + _qd(f"No sistema {nome}", int(so.get((pid, E.FISICO, origem), 0)))
                + '</div>')
    custo_v = "" if E.so_atacado(p) else p.get("custo")
    return ('<div style="display:flex;gap:16px;padding:12px;border-radius:16px;background:#1f3a2c;'
            'color:#E8EAED;margin:8px 0;align-items:stretch">' + foto
            + '<div style="flex:1;min-width:0;overflow-wrap:anywhere">'
            f'<div style="font-size:22px;font-weight:800">{_esc(E.nome_completo(p))}</div>'
            f'<div style="font-size:13px;color:#9AA3AE;margin-top:4px">Código de barras '
            f'{_esc(E.limpar_codigo(p.get("ean")) or "—")} · Cód. fornecedor '
            f'{_esc(p.get("codigo_fornecedor") or "—")}</div>'
            + _linha("varejo", p.get("sku"), custo_v, E.VAREJO)
            + _linha("atacado", p.get("sku_atacado"), p.get("custo_atacado"), E.ATACADO)
            + '</div></div>')


def _tela_contar(por_id, contados, prods, movs, quem=""):
    ss = st.session_state
    st.text_input("Onde você vai contar", key="est_ct_onde", placeholder="Prateleira B")
    _barra(saida=True)
    esc = ss.get("est_ct_escolha")
    var = E.do_codigo(prods, esc) if esc else []
    if var:
        st.warning("Este código tem mais de um modelo. Qual você está contando?")
        for v in var:
            st.button(str(v.get("variacao") or E.nome_completo(v)), key=f"est_cte_{v['id']}",
                      on_click=_contar, args=(v["id"],), use_container_width=True)
    atual = ss.get("est_ct")
    if atual and atual["pid"] in por_id:
        p = por_id[atual["pid"]]
        so = E.saldos_por_origem(movs)
        st.markdown(inventario_html(p, so), unsafe_allow_html=True)
        # O RISCO (dono, 15/12): contar só uma prateleira e apagar a outra.
        # Avisa, NÃO bloqueia.
        outros = E.inventariado_hoje_em_outro_lugar(contados, p["id"], ss.get("est_ct_onde"),
                                                    _quando()[:10])
        if outros:
            st.warning("⚠️ Já inventariado hoje em outro lugar — "
                       + "; ".join(f'na {o["onde"] or "sem lugar"}: {o["qtd"]} (por {o["quem"]})' for o in outros)
                       + ". Confirmar aqui põe o físico no que você contar AQUI: some os lugares antes.")
        sv = int(so.get((p["id"], E.FISICO, E.VAREJO), 0))
        sa = int(so.get((p["id"], E.FISICO, E.ATACADO), 0))
        # ENTER CONFIRMA (dono, 15/12): dentro de um form, o Enter num número envia.
        with st.form("est_ct_form", border=False):
            c1, c2, c3, c4 = st.columns([1.2, 1.2, 0.9, 1.6], vertical_alignment="bottom")
            # SEM min_value (Subida, 15/12: «The value -2 is less than the
            # min_value 0» derrubou o Inventário). O lado não contado nasce
            # com o saldo do sistema, que pode ser NEGATIVO (venda sem peça);
            # quem barra o negativo DIGITADO é o `_gravar_contado`.
            c1.number_input(f"Contado varejo · no sistema {sv}", step=1, key="est_ct_q")
            c2.number_input(f"Contado atacado · no sistema {sa}", step=1, key="est_ct_qa")
            dif = int(ss.get("est_ct_q") or 0) + int(ss.get("est_ct_qa") or 0) - sv - sa
            c3.markdown(f'<div style="padding-bottom:8px">Diferença<br><b style="font-size:18px;color:'
                        f'{"#4CC38A" if not dif else "#E5534B"}">{dif:+d}</b></div>', unsafe_allow_html=True)
            c4.form_submit_button("CONFIRMAR E PRÓXIMO", type="primary", on_click=_gravar_contado,
                                  use_container_width=True)
        # O MESMO EDITOR DO ESTOQUE CADASTRADO (dono, 15/12): foto, código,
        # SKU, custo, estoque e variação nova. Sufixo próprio nas chaves.
        variacoes = [v for v in E.ativos(prods)
                     if E.limpar_codigo(v.get("ean")) == E.limpar_codigo(p.get("ean"))] or [p]
        if st.toggle("✎ Editar este produto", key="est_ct_editar"):
            _editar_produto(variacoes, quem, sufixo="_inv", saldo=E.saldos(movs))
    elif not var:
        st.caption("Bipe o produto. Cada bipe do mesmo produto soma 1; bipou outro, o anterior é "
                   "confirmado e o estoque é corrigido na hora.")
    st.markdown("**Quem está inventariando hoje**")
    qc = E.quem_contou([c for c in contados if str(c.get("quando") or "").startswith(_quando()[:10])],
                       E.INVENTARIO)
    if not qc:
        st.caption("Ninguém inventariou nada hoje ainda.")
    for (q, onde), n in sorted(qc.items(), key=lambda kv: -kv[1]):
        st.markdown(f"{_esc(q)} · {_esc(onde or 'sem lugar')} · **{n} peças**")


def _tela_fechar(prods, movs, contados, cid, quem):
    import pandas as pd
    fech = E.fechamento(prods, movs, contados, cid)
    c1, c2, c3 = st.columns(3)
    c1.markdown(f'<div style="padding:10px;border-radius:10px;background:#2c2c2c"><div style="font-size:11px;'
                f'color:#9AA3AE">BATEU</div><b style="color:#4CC38A;font-size:20px">{fech["bateu"]}</b></div>',
                unsafe_allow_html=True)
    c2.markdown(f'<div style="padding:10px;border-radius:10px;background:#2c2c2c"><div style="font-size:11px;'
                f'color:#9AA3AE">DIFERENÇA</div><b style="color:#E5534B;font-size:20px">{fech["diferenca"]}</b>'
                f'</div>', unsafe_allow_html=True)
    c3.markdown(f'<div style="padding:10px;border-radius:10px;background:#2c2c2c"><div style="font-size:11px;'
                f'color:#9AA3AE">VALOR</div><b style="color:{"#E5534B" if fech["valor"] < 0 else "#4CC38A"};'
                f'font-size:20px">{_rs(fech["valor"])}</b></div>', unsafe_allow_html=True)
    if fech["linhas"]:
        st.dataframe(pd.DataFrame([{"Produto": E.nome_completo(l["produto"]), "Sistema": l["sistema"],
                                    "Contado": l["contado"],
                                    "Diferença": ("ok" if not l["dif"] else f'{l["dif"]:+d}')}
                                   for l in fech["linhas"]]), hide_index=True, use_container_width=True)
    if fech["nao_contados"]:
        st.warning(f'{len(fech["nao_contados"])} produto(s) com estoque no Studio que ninguém contou: '
                   f'ficam como estão, nunca viram zero sozinhos.')
        with st.expander("Ver os não contados"):
            st.markdown("  \n".join(f'{_esc(E.nome_completo(n["produto"]))} · Studio: {n["sistema"]}'
                                     for n in fech["nao_contados"]))
    st.button("AJUSTAR O ESTOQUE PELA CONTAGEM E FECHAR", type="primary", key="est_ct_fechar",
              on_click=_ajustar, args=(cid, quem), use_container_width=True)
    st.caption("O ajuste fica no histórico de cada produto como «contagem», com quem fechou.")


# ── 🏷️ SKU (dono, 15/12) ────────────────────────────────────────────────────

COLUNAS_SKU = ("SKU", "Produto", "Quantidade", "Preço de custo da planilha", "Preço de custo varejo",
               "Preço de custo atacado", "Criado por", "Criado em")


def filtrar_skus(linhas, busca=""):
    """As linhas da aba `estoque_skus` que batem com a busca, da mais nova
    para a mais velha. A busca é TEXTO, nunca padrão (Regra 13: «Porta 2
    Relógio + Jóias»); sem acento, sem caixa, sem espaço duplo. Pura."""
    b = E._sem_acento_ord(" ".join(str(busca or "").split()))
    fora = []
    for r in reversed(list(linhas or [])):
        alvo = E._sem_acento_ord(" ".join(f'{r.get("sku", "")} {r.get("produto", "")}'.split()))
        if not b or b in alvo:
            fora.append(dict(zip(COLUNAS_SKU, (E.normalizar_sku(r.get("sku")), r.get("produto", ""),
                                               r.get("qtd", ""), r.get("custo_planilha", ""),
                                               r.get("custo_varejo", ""), r.get("custo_atacado", ""),
                                               r.get("criado_por", ""), r.get("criado_em", "")))))
    return fora


def _aba_sku(quem):
    """Os SKUs que o Studio criou (a aba `estoque_skus` da planilha do
    Studio — o Controle MS NÃO é tocado). Criar é no «🔎 Consultar / criar
    SKU» de cada cadastro: um bloco só."""
    import pandas as pd
    st.caption("Os SKUs criados pelo Studio. Para criar: «🔎 Consultar / criar SKU», acima dos campos de "
               "SKU na Entrada, no Estoque cadastrado e no Inventário.")
    linhas, err = _skus_do_studio()
    if err:
        st.error(f"Não consegui ler a aba de SKUs: {err}")
        return
    busca = st.text_input("Buscar SKU", key="est_sku_busca", placeholder="🔎 SKU ou nome do produto",
                          label_visibility="collapsed")
    achados = filtrar_skus(linhas, busca)
    if not achados:
        st.info("Nenhum SKU encontrado." if busca else "Nenhum SKU criado pelo Studio ainda.")
        return
    st.dataframe(pd.DataFrame(achados, columns=list(COLUNAS_SKU)), hide_index=True, use_container_width=True)
    st.caption(f"{len(achados)} SKU(s)" + (f" com «{busca.strip()}»" if busca else ""))


# ── a página ─────────────────────────────────────────────────────────────────

def alerta_sem_preco_md(lista, mostrar=12):
    """O alerta do topo: quem tem peça numa origem sem SKU/custo dela. Pura."""
    if not lista:
        return ""
    linhas = [f"- **{_esc(E.nome_completo(p))}** · {o} · {q} peça(s) · falta {f}"
              for p, o, f, q in lista[:mostrar]]
    resto = len(lista) - mostrar
    return (f"⚠️ **{len(lista)} variação(ões) com estoque SEM PREÇO** — sem o SKU e o custo da "
            "origem, o estoque não tem valor. Corrija em **Estoque cadastrado** (ou no ✎ editar):\n\n"
            + "\n".join(linhas) + (f"\n- … e mais {resto}" if resto > 0 else ""))


def _alerta_sem_preco(pendentes):
    """SÓ no Estoque cadastrado (dono, 25/11: «é para aparecer somente na aba
    de produtos cadastrados e não em todas»): é lá que se corrige."""
    md = alerta_sem_preco_md(pendentes)
    if md:
        st.warning(md)


def filtrar_pendentes(linhas, pendentes, ligado):
    """Só as variações com peça numa origem sem SKU e custo, se `ligado`. Pura."""
    if not ligado:
        return linhas
    ids = {str(p["id"]) for p, _o, _f, _q in pendentes}
    return [l for l in linhas if str(l["produto"]["id"]) in ids]


def _crono_na_pagina():
    """O cronômetro (28/12): bipe aberto e ainda não visto é DESTA passada;
    já visto é de uma passada interrompida, e sai sem virar linha de log."""
    _cr = st.session_state.get(CHAVE_CRONO_BIPE)
    if isinstance(_cr, dict):
        if _cr.get("visto"):
            st.session_state.pop(CHAVE_CRONO_BIPE, None)
        else:
            _cr["visto"] = True


def pagina(usuario_logado=None):
    _crono_na_pagina()
    _pagina_do_modo(usuario_logado)
    # A MARCA DO FIM DA PASSADA (25/12): a escuta do bipe (`_ESCUTA`) só
    # manda o próximo bipe quando este número muda — a passada do anterior
    # terminou. Fica DEPOIS de tudo, em todo modo. Passada que estourou não
    # chega aqui: a escuta espera até 20 s e solta.
    n = st.session_state["_est_fim"] = st.session_state.get("_est_fim", 0) + 1
    st.markdown(f'<span class="ms-fim-passada" data-n="{n}"></span>', unsafe_allow_html=True)


def _pagina_do_modo(usuario_logado=None):
    quem = str(usuario_logado or "").strip()
    st.session_state["est_quem"] = quem      # os callbacks do bipe gravam o nome
    st.markdown("### 📦 Estoque")
    if st.session_state.get("est_modo_pendente"):
        st.session_state["est_modo"] = st.session_state.pop("est_modo_pendente")
    # O valor inicial vem do session_state, e NÃO de `default=` (13/11): o
    # `_ir_cadastrar` escreve `est_modo`, e widget com default E valor escrito
    # pelo código põe um aviso amarelo na tela uma passada só — os campos do
    # cadastro mudam de posição, o Streamlit os recria e o clique em
    # «CADASTRAR E DAR ENTRADA» vindo da Contagem se perdia.
    st.session_state.setdefault("est_modo", MODOS[0])
    import clique as _clq
    modo = st.segmented_control("Modo", MODOS, key="est_modo", label_visibility="collapsed",
                                on_change=_clq.repor_selecao,
                                args=("est_modo", st.session_state.get("est_modo") or MODOS[0])) or MODOS[0]
    if modo in EM_CONSTRUCAO:
        st.info(f"**{modo}** é a {EM_CONSTRUCAO[modo]} do Estoque: o layout está aprovado "
                f"(11/11) e ela está sendo construída. Por enquanto, só a Entrada funciona.")
        return
    if modo == "⬆ Saída":
        _saida(quem)
        return
    # A FILA EM TODO O ESTOQUE (Triagem, 29/12): entrada, inventário, baixa,
    # troca, cadastro e exclusão gravam pela fila — o erro dela aparece em
    # toda tela, e não só na Saída (que o mostra no próprio lugar dos avisos).
    _situacao_da_fila(saida=False)
    if modo == MODO_TROCA:
        _trocas(quem)
        return
    if modo == MODO_BAIXA:
        _baixas(quem)
        return
    if modo == "🧩 Kits":
        _kits(quem)
        return
    if modo == MODO_CADASTRADO:  # «Estoque cadastrado», antes «Painel» (dono, 17/11)
        _painel(quem)
        return
    if modo == MODO_INVENTARIO:
        _contagem(quem)
        return
    if modo == MODO_SKU:
        _aba_sku(quem)
        return
    if modo == MODO_PAINEL:
        _painel_resumo(quem)
        return
    _entrada(quem)


def _entrada(quem):
    ss = st.session_state
    aviso = ss.pop("est_aviso", None)
    if aviso:
        (st.error if aviso[1] else st.success)(aviso[0])
    _mostrar_desconhecido()
    nova = ss.pop("est_etiqueta_nova", None)
    if nova:
        st.markdown("**Código gerado — imprima a etiqueta e cole no produto:**")
        _etiqueta(nova[0], nova[1])

    try:
        prods, movs, codigos = E.carregar()
    except Exception as e:
        st.error(f"Não consegui ler o estoque na planilha: {e}")
        return
    _barra()
    por_id = {p["id"]: p for p in prods}
    saldo = E.saldos(movs)
    cod = ss.get("est_lido")
    ficha_aberta = False

    if ss.get("est_cadastrar"):
        _cadastro(quem)
    elif cod:
        variacoes = E.do_codigo(prods, cod)
        gerado = E.codigo_gerado(codigos, cod)
        if variacoes:
            _ficha(variacoes, saldo, codigos, por_id, quem, movs)
            ficha_aberta = True
        elif gerado:
            st.warning(f"**{gerado.get('nome')}** é um código de VENDA ({receita_txt(gerado, por_id)}). "
                       f"Na entrada, bipe o código do produto.")
            st.button("Voltar", key="est_voltar_g", on_click=_voltar)
        else:
            _pergunta(cod)
    else:
        st.caption("Bipe um código. Já cadastrado: abre a ficha. Não cadastrado: o Studio "
                   "pergunta se é produto novo.")
        _busca_sem_bipe(prods)
    if not ficha_aberta:      # com a ficha aberta, a lista está ao lado dela
        _ultimas(movs, por_id, quem)


def _abrir_ficha(ean):
    _limpar_ficha()
    st.session_state["est_lido"] = ean


def buscar_produtos(prods, texto, limite=8):
    """Um produto por código de barras, achado pelo nome, variação, código do
    fornecedor, código de barras ou SKU (varejo e atacado), como TEXTO (o "+" e o "(" da equipe são letra). Pura."""
    # Sem acento (dono, 17/11): a equipe digita «relogio» para «Relógio».
    b = " ".join(E._sem_acento(str(texto or "")).lower().split())
    if len(b) < 2:
        return []
    vistos, fora = set(), []
    for p in E.ativos(prods):
        alvo = " ".join(E._sem_acento(" ".join(str(x or "") for x in (
            p.get("nome"), p.get("variacao"), p.get("codigo_fornecedor"), p.get("ean"),
            p.get("sku"), p.get("sku_atacado"), p.get("fornecedor")))).lower().split())
        ean = E.limpar_codigo(p.get("ean"))
        if b in alvo and ean not in vistos:
            vistos.add(ean)
            fora.append(p)
    return fora[:limite]


def _busca_sem_bipe(prods):
    """Produto que não dá para bipar — o que já está no Full (dono, 11/11)."""
    with st.expander("🔎 Produto que não dá para bipar (já está no Full) — buscar pelo nome"):
        txt = st.text_input("Nome ou código", key="est_busca_ent", placeholder="Embaralhador, MBLN-06…")
        achados = buscar_produtos(prods, txt)
        if txt and not achados:
            st.caption("Nenhum produto com esse nome. Cadastre primeiro: bipe ou digite o código "
                       "de barras na barra acima.")
        for p in achados:
            st.button(f'{p.get("nome")} · {p.get("codigo_fornecedor") or p.get("ean")}',
                      key=f"est_be_{p['id']}", on_click=_abrir_ficha, args=(p.get("ean"),),
                      use_container_width=True)
        st.caption("Abre a ficha: em «Onde está entrando», escolha o Full e digite a quantidade.")


if __name__ == "__main__":
    # A FILA DESTE TESTE É SÓ DELE (26/12): com a fila do disco, os testes em
    # paralelo (a mutação, as jornadas) comiam o bipe um do outro.
    import tempfile as _tf_iso, os as _os_iso
    E.ARQUIVO_FILA = _os_iso.path.join(_tf_iso.mkdtemp(prefix="fila_teste_"), "fila.json")
    _ENF_REAL = E.enfileirar_movimentos   # a Saída grava pela fila (25/12): os duplos trocam as duas
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    prods = E.linhas_de_produto("7891234567895", "MBLN-06", "Bailarina <resina> + base",
                                18.4, [("Braço para cima", ""), ("Sentada", "")], "leo",
                                "11/11/2026 14:02")
    ent = E.linhas_de_entrada([(prods[0], 6), (prods[1], 2)], "leo", "11/11/2026 14:03")
    por_id = {p["id"]: p for p in prods}
    _tb = {"MS-3500": {"custo": 35.0, "qtd": 1, "produto": "Caneca (P) + tampa"},
           "MS-9000": {"custo": 90.0, "qtd": 3, "produto": "Pacote"}}
    ok("situacao_sku: achou — diz o produto e devolve o custo como a equipe digita",
       situacao_sku("  ms-3500 ", _tb) == ("ok", "✓ MS-3500 achado na planilha (Caneca (P) + tampa) · custo R$ 35,00", "35,00"))
    ok("situacao_sku: não achou — avisa (não é erro: vale o digitado, 17/11) e não inventa custo",
       situacao_sku("MS-1", _tb)[0] == "aviso" and "ainda não está" in situacao_sku("MS-1", _tb)[1]
       and situacao_sku("MS-1", _tb)[2] is None)
    ok("situacao_sku: pacote é recusado sem custo", situacao_sku("ms-9000", _tb)[0] == "erro"
       and "pacote" in situacao_sku("ms-9000", _tb)[1] and situacao_sku("ms-9000", _tb)[2] is None)
    ok("situacao_sku: planilha ilegível manda digitar, vazio fica calado",
       situacao_sku("MS-3500", None, "403")[0] == "aviso" and situacao_sku("  ", _tb) == ("", "", None))
    _en = linhas_da_entrada_nova(prods[0], 2, 3, "leo", "x")
    ok("linhas_da_entrada_nova: varejo e atacado no mesmo lote, cada um com a sua origem",
       sorted((l["origem"], l["qtd"]) for l in _en) == [(E.ATACADO, "3"), (E.VAREJO, "2")]
       and len({l["lote"] for l in _en}) == 1)
    ok("linhas_da_entrada_nova: quantidade zero não grava linha",
       [l["origem"] for l in linhas_da_entrada_nova(prods[0], 0, 4, "l", "x")] == [E.ATACADO]
       and linhas_da_entrada_nova(prods[0], 0, 0, "l", "x") == [])
    _g_tab = _tabela_sku
    _tabela_sku = lambda: ({"MS-2768": {"custo": 27.68, "qtd": 1, "produto": "JOGO DE DARDO"}}, "")
    _so_at = _custos_do_formulario("", "", "MS-2768", "")
    ok("_custos_do_formulario: só atacado salva, e o custo do produto é o do atacado (dono, 12/11)",
       _so_at[1] == "" and _so_at[0]["custo"] == "27.68" and _so_at[0]["sku"] == ""
       and _so_at[0]["sku_atacado"] == "MS-2768")
    ok("_custos_do_formulario: sem nenhum dos dois, diz o que falta",
       "varejo ou de atacado" in _custos_do_formulario("", "", "", "")[1])
    _tabela_sku = _g_tab
    ok("quadro_da_foto: altura fixa (não desce além do último campo), com a foto ou o aviso",
       "height:272px" in quadro_da_foto("") and "aspect-ratio" not in quadro_da_foto("")
       and "sem foto" in quadro_da_foto("")
       and "data:image/jpeg;base64,QUJD" in quadro_da_foto("QUJD"))
    _sv = E.linhas_de_saida([(prods[1], 2)], E.VENDA, "leo", "12/11/2026 15:47", movs=ent)
    _lt = E.ultimos_lotes(ent + _sv, E.VENDA)[0]
    _r = resumo_do_lote(_lt, por_id, E.saldos(ent + _sv))
    ok("resumo_do_lote: nome, código, quanto saiu, quanto fica e o custo por peça (cadeia real)",
       _r["nome"] == E.nome_completo(prods[1]) and _r["ean"] == "7891234567895" and _r["q"] == 2
       and _r["fica"] == 0 and abs(_r["custo"] - 18.4) < 0.01 and _r["hora"] == "15:47")
    _hb = bipe_atual_html(_r)
    ok("bipe_atual_html: quadro roxo com nome escapado, custo considerado e sem linha em branco",
       "#a78bfa" in _hb and "&lt;resina&gt;" in _hb and "custo considerado: R$ 18,40" in _hb
       and "\n" not in _hb)
    ok("linha_bipada_html: excluído sai riscado", "<s>" in linha_bipada_html(dict(_r, desfeito=True)))
    ok("procurar: código de barras de 8+ dígitos não é busca (oferece cadastro)",
       not procurar("7891234567895") and not procurar(" 7891 2345 ") and not procurar(""))
    ok("procurar: nome, SKU, código do fornecedor e número curto são busca",
       procurar("caneca (p) + tampa") and procurar("MS-3500") and procurar("MBLN-06") and procurar("4567"))
    _cods = [E.linha_de_codigo("2000000000015", "quantidade", "Kit", prods[0]["ean"], {prods[0]["id"]: 2}, "l", "x")]
    ok("eh_codigo_cadastrado: produto e código gerado contam, o resto não",
       eh_codigo_cadastrado(prods, _cods, "7891234567895") and eh_codigo_cadastrado(prods, _cods, "2000000000015")
       and not eh_codigo_cadastrado(prods, _cods, "MS-3500"))
    _ps = [dict(prods[0], sku="MS-3500", sku_atacado="MS-2800")]
    ok("buscar_produtos: acha pelo SKU de varejo e pelo de atacado, sem diferença de caixa",
       buscar_produtos(_ps, "ms-3500") == _ps and buscar_produtos(_ps, "MS-2800") == _ps)
    _int = E.linhas_de_produto(E.novo_codigo_interno([]), "", "ESTÁTUA LIVRO + base", 18.9,
                               [("", "")], "l", "x", sku="MS-1890")
    _int2 = E.linhas_de_produto("2000000000022", "", "Abajur (P)", 5, [("A", ""), ("B", "")], "l", "x")
    _todos_p = prods + _int + _int2
    _ls = lista_sem_ean(_todos_p, E.saldos(ent))
    ok("lista_sem_ean: só os de código do Studio, em ordem alfabética, um por código",
       [d["nome"] for d in _ls] == ["Abajur (P)", "ESTÁTUA LIVRO + base"] and _ls[0]["modelos"] == 2)
    ok("lista_sem_ean: a palavra filtra como TEXTO (+, parênteses, acento) e pelo SKU",
       [d["nome"] for d in lista_sem_ean(_todos_p, {}, "livro + base")] == ["ESTÁTUA LIVRO + base"]
       and [d["nome"] for d in lista_sem_ean(_todos_p, {}, "ms-1890")] == ["ESTÁTUA LIVRO + base"]
       and [d["nome"] for d in lista_sem_ean(_todos_p, {}, "(p)")] == ["Abajur (P)"])
    ok("lista_sem_ean: com «todos», o de EAN de fábrica entra",
       any(d["ean"] == "7891234567895" for d in lista_sem_ean(_todos_p, {}, "", True)))
    _hl = linha_sem_ean_html(_ls[1], "livro")
    ok("linha_sem_ean_html: código desenhado, palavra destacada, sem linha em branco",
       "<svg" in _hl and "<mark" in _hl and "\n" not in _hl and "R$ 18,90" in _hl)
    ok("rotulo_manual: quantidade, nome, a marca de manual e a observação limpa",
       rotulo_manual(prods[1], 3, "  ML  123 ") == "3× Bailarina <resina> + Base · Sentada · saída manual · ML 123"
       and rotulo_manual(prods[1], 1).endswith("saída manual"))
    cab = cabecalho_html(prods, E.saldos(ent), "7891234567895")
    ok("cabecalho_html: nome escapado, total do estoque, custo em reais",
       "&lt;resina&gt;" in cab and "em estoque: 8" in cab and "R$ 18,40" in cab
       and "2 variações" in cab)
    lt = E.ultimos_lotes(ent, E.ENTRADA)[0]
    # CADASTRO COM VARIAÇÕES (dono, 13/11): várias de uma vez, num lote só.
    _vo, _ve = variacoes_do_cadastro([("Braço  para cima ", "2", 1), ("", 0, 0), ("Sentada (P/M) + base", 3, 0)], True)
    ok("variacoes_do_cadastro: limpa o nome, ignora a linha vazia, mantém a ordem",
       _ve is None and _vo == [("Braço para cima", 2, 1), ("Sentada (P/M) + base", 3, 0)])
    ok("variacoes_do_cadastro: quantidade sem nome, nome repetido e nenhuma variação são recusados",
       variacoes_do_cadastro([("", 1, 0)], True)[0] is None
       and "mesmo nome" in variacoes_do_cadastro([("Azul", 1, 0), ("azul", 0, 1)], True)[1]
       and variacoes_do_cadastro([("", 0, 0)], True)[0] is None)
    ok("variacoes_do_cadastro: sem variação, uma linha sem nome com as quantidades",
       variacoes_do_cadastro([("", 4, 0)], False) == ([("", 4, 0)], None))
    _nv = E.linhas_de_produto("7891234567895", "PR-2", "Porta 2 Relógio + Jóias", 10,
                              [(v, "F1" if i == 0 else "") for i, (v, _a, _b) in enumerate(_vo)], "myrella", "x")
    _ev = entrada_das_variacoes(_nv, _vo, "myrella", "2026-11-13 16:00")
    _lt_ev = E.ultimos_lotes(_ev, E.ENTRADA)
    ok("entrada_das_variacoes: as duas variações num lote só, com as quantidades de cada origem",
       len(_lt_ev) == 1 and sorted((m["produto_id"], m["qtd"], m.get("origem")) for m in _ev)
       == sorted([(_nv[0]["id"], "2", E.VAREJO), (_nv[0]["id"], "1", E.ATACADO), (_nv[1]["id"], "3", E.VAREJO)]))
    _fe = ficha_entrada_html(_nv, E.saldos(_ev), "7891234567895")
    ok("ficha_entrada_html: quadro verde, nome escapado, estoque somado das variações, sem linha em branco",
       "#4cc38a" in _fe and "JÁ CADASTRADO" in _fe and "Relógio + Jóias" in _fe
       and "físico <b style=\"color:#E8EAED\">6</b> · 2 variações" in _fe and "\n" not in _fe
       and "PR-2" in _fe)
    ok("renomeacoes: o nome como a tela mostra NÃO renomeia; texto mudado renomeia; vazio não apaga",
       renomeacoes(prods, {prods[0]["id"]: "Braço para Cima", prods[1]["id"]: None}) == {}
       and renomeacoes(prods, {prods[0]["id"]: "Braço erguido"}) == {prods[0]["id"]: {"variacao": "Braço erguido"}}
       and renomeacoes(prods, {prods[0]["id"]: "  "}) == {})
    # ✎ EDITAR A ENTRADA (dono, 13/11): «eram 2 e entraram 3». Lote real,
    # com varejo e atacado e um Full, como a tela grava.
    _lc = (E.linhas_de_entrada([(prods[0], 1), (prods[1], 2)], "MartinSousa", "13/11/2026 16:19")
           + E.linhas_de_entrada([(prods[1], 4)], "MartinSousa", "13/11/2026 16:19",
                                 local="full_shp2", origem=E.ATACADO))
    for _l in _lc:
        _l["lote"] = _lc[0]["lote"]
    _cor, _novo = linhas_da_correcao(_lc[0]["lote"], _lc, {1: 1}, "leo", "13/11/2026 16:30")
    _sc = E.saldos(_lc + _cor)
    ok("linhas_da_correcao: só a linha corrigida muda; Full, origem e custo das outras ficam",
       _sc.get((prods[0]["id"], E.FISICO)) == 1 and _sc.get((prods[1]["id"], E.FISICO)) == 1
       and _sc.get((prods[1]["id"], "full_shp2")) == 4 and _novo
       and [m.get("origem") for m in _cor if m["lote"] == _novo] == [E.VAREJO, E.VAREJO, E.ATACADO]
       and all(m["custo_unit"] == o["custo_unit"] for m, o in zip([m for m in _cor if m["lote"] == _novo], _lc)))
    ok("linhas_da_correcao: o lote antigo fica desfeito e o novo aparece nas últimas entradas",
       _lc[0]["lote"] in E.lotes_desfeitos(_lc + _cor)
       and E.ultimos_lotes(_lc + _cor, E.ENTRADA)[0]["lote"] == _novo)
    _cz, _nz = linhas_da_correcao(_lc[0]["lote"], _lc, {0: 0, 1: 0, 2: 0}, "leo", "x")
    ok("linhas_da_correcao: tudo zero vira exclusão; corrigir duas vezes o mesmo lote não dobra",
       _nz is None and all(v == 0 for v in E.saldos(_lc + _cz).values())
       and linhas_da_correcao(_lc[0]["lote"], _lc + _cor, {1: 5}, "leo", "x") == ([], None))
    _re = resumo_da_entrada(lt, por_id)
    ok("resumo_da_entrada: cada variação com a quantidade, o total, a hora e quem (lote real)",
       _re["nome"] == "Bailarina <resina> + Base · Braço para Cima +6 · "
                      "Bailarina <resina> + Base · Sentada +2"
       and _re["q"] == 8 and _re["hora"] == "14:03" and _re["quem"] == "leo" and _re["ean"] == "")
    _le = linha_entrada_html(_re)
    ok("linha_entrada_html: nome escapado, +N em verde, quem na linha de baixo, sem linha em branco",
       "&lt;resina&gt;" in _le and "+8</div>" in _le and "#7fd18b" in _le and "leo" in _le
       and "\n" not in _le)
    _lt1 = E.ultimos_lotes(E.linhas_de_entrada([(prods[0], 3)], "myrella", "2026-11-13 15:54"),
                           E.ENTRADA)[0]
    _r1 = resumo_da_entrada(_lt1, por_id)
    ok("resumo_da_entrada: um modelo só mostra o nome, o EAN e o +N do lote",
       _r1["q"] == 3 and _r1["ean"] == "7891234567895" and "+" not in _r1["nome"].split("Base")[-1])
    ok("linha_entrada_html: entrada excluída fica riscada e marcada",
       "<s>" in linha_entrada_html({**_r1, "desfeito": True})
       and "excluída" in linha_entrada_html({**_r1, "desfeito": True}))
    k = E.linha_de_codigo("2000000000015", "quantidade", "Kit com 2", "7891234567895",
                          {prods[0]["id"]: 1, prods[1]["id"]: 1}, "leo", "x")
    ok("receita_txt: as peças de um código gerado",
       receita_txt(k, por_id).startswith("1× Bailarina <resina> + Base · Braço para Cima"))
    ok("foto_html: sem foto vira quadrado, com foto vira miniatura do Drive",
       "sem foto" in foto_html("") and "thumbnail?id=abc" in foto_html("abc"))
    ok("o foco não rouba o campo de quem está digitando",
       "digitando" in _FOCAR and "est_bipe" in _FOCAR and "location" not in _FOCO + _FOCAR)
    # 04/12: o focus() chamado de dentro da caixinha era ignorado pelo
    # Chromium; ele roda NA PÁGINA. O checar_navegador mede o efeito.
    ok("o foco roda na página, e não dentro da caixinha do componente",
       "window.parent.eval(FOCAR)" in _FOCO and ".focus(" not in _FOCO)
    import inspect as _insp
    ok("câmera em TODA tela que bipa: a barra tem a câmera, e as cinco telas usam a barra",
       "_CAMERA" in _insp.getsource(_barra)
       and all("_barra(" in _insp.getsource(f) for f in (_entrada, _saida, _baixas, _kits, _tela_contar)))
    ok("modos: as partes aprovadas e prontas, a Troca entre a Saída e a Quebra (25/11)",
       len(MODOS) == 9 and EM_CONSTRUCAO == {}
       and MODOS.index(MODO_SKU) == MODOS.index(MODO_PAINEL) - 1 == MODOS.index(MODO_INVENTARIO) + 1
       and not any("Contagem" in m for m in MODOS)
       and MODOS.index(MODO_TROCA) == MODOS.index("⬆ Saída") + 1 == MODOS.index(MODO_BAIXA) - 1
       and "MODOS[" not in _insp.getsource(_pagina_do_modo).replace("MODOS[0]", ""))
    # O PAINEL À PARTE (dono, 17/11): quadros, tempo parado e lista do Renan
    # saem do Estoque cadastrado e vão para a última aba.
    _src_pr = _insp.getsource(_painel_resumo)
    _src_pc = _insp.getsource(_painel)
    ok("Painel: aba última; quadros, tempo parado e lista do Renan nela e NÃO no Estoque cadastrado",
       MODOS[-1] == "📈 Painel" and "_painel_resumo(quem)" in _insp.getsource(_pagina_do_modo)
       and all(t in _src_pr for t in ("topo_painel_html(pn)", "faixas_html(pn)", "E.lista_de_compra("))
       and not any(t in _src_pc for t in ("topo_painel_html(", "faixas_html(", "E.lista_de_compra(")))
    ok("câmera: entrega o código à MESMA barra do leitor, e não repete a etiqueta parada",
       ".st-key-est_bipe input" in _CAMERA and "agora - visto < 1200" in _CAMERA and "location" not in _CAMERA
       and "html5-qrcode@2.3.8" in _CAMERA)
    ok("destinos da saída: venda e envio ao Full",
       set(DESTINOS.values()) == {E.VENDA, E.ENVIO_FULL})
    _kit = E.linhas_de_saida([(prods[0], 1), (prods[1], 1)], E.VENDA, "leo", "x", obs="Kit com 2")
    ok("rotulo_do_lote: kit pelo nome do kit; produto pelo nome dele",
       rotulo_do_lote(_kit, por_id) == "Kit com 2"
       and rotulo_do_lote(_kit[:1], por_id) == "Bailarina <resina> + Base · Braço para Cima")
    _bx = E.linhas_de_baixa(prods[1], 1, E.DEVOLUCAO, "my", "11/11/2026 15:00", volta=False,
                            obs="arranhado")
    ok("linha_baixa_txt: devolução ruim é descarte, com valor e obs",
       linha_baixa_txt(_bx, por_id) == "11/11 · Bailarina <resina> + Base · Sentada · Devolução → "
                                       "descarte · arranhado · −1 · R$ 18,40 · my")
    _bx2 = E.linhas_de_baixa(prods[0], 2, E.DEVOLUCAO, "my", "11/11/2026 15:00", volta=True)
    _bx3 = E.linhas_de_baixa(prods[0], 1, E.QUEBRA, "leo", "11/11/2026 15:00", local="full_ml1")
    ok("linha_baixa_txt: devolução boa soma sem valor; quebra do Full diz Full",
       " · Devolução → voltou ao estoque · +2 · — · my" in linha_baixa_txt(_bx2, por_id)
       and "Quebra (Full ML1) · −1 · R$ 18,40" in linha_baixa_txt(_bx3, por_id))
    _sx = E.saldos(ent + E.linhas_de_entrada([(prods[0], 3)], "l", "x", local="full_shopee1"))
    ok("estoque_txt: físico e cada Full com peça, pelo nome da conta",
       estoque_txt(_sx, prods[0]["id"]) == "em estoque: físico 6 · Full Shopee 1 3"
       and estoque_txt(_sx, "nada") == "em estoque: físico 0")
    _qh = quadros_perda_html({"por_motivo": {E.QUEBRA: 42.0, E.DESCARTE: 0.0, E.DOACAO: 9.8},
                              "voltaram": 1})
    ok("quadros_perda_html: os quatro quadros, com o valor inteiro",
       _qh.count("border-radius:10px") == 4 and "R$ 42,00" in _qh and "R$ 9,80" in _qh
       and "1 peça(s)" in _qh)
    _kk = E.linha_de_codigo("2000000000022", "kit", "Kit <A>", "", {prods[0]["id"]: 1, prods[1]["id"]: 2},
                            "leo", "x")
    _sk = {(prods[0]["id"], E.FISICO): 5, (prods[1]["id"], E.FISICO): 1}
    _kc = kit_card_html(_kk, por_id, _sk)
    ok("kit_card_html: nome escapado, 2× no item dobrado, não monta e diz o que falta, custo",
       "Kit &lt;A&gt;" in _kc and "2× Bailarina" in _kc and "dá para montar: 0 · falta" in _kc
       and "Sentada" in _kc.split("falta")[1] and "R$ 55,20" in _kc and "#E5534B" in _kc)
    ok("kit_card_html: o código de barras vai no cartão, à direita do nome (dono, 23/11)",
       "<svg" in _kc and _kc.index("Kit &lt;A&gt;") < _kc.index("<svg")
       and "2000000000022" in _kc and "\n" not in _kc)
    _ks = [E.linha_de_codigo(f"20000000000{i:02d}", "kit", f"K{i}", "", {prods[0]["id"]: 1}, "leo", "x")
           for i in range(1, 7)]
    _nm = lambda ls: [k["nome"] for k in ls]
    ok("kits_a_mostrar: os 3 últimos criados, o mais novo em cima; todos; o aberto antigo fica",
       _nm(kits_a_mostrar(_ks)) == ["K6", "K5", "K4"]
       and len(kits_a_mostrar(_ks, todos=True)) == 6
       and _nm(kits_a_mostrar(_ks, abertos=("2000000000001", None))) == ["K6", "K5", "K4", "K1"]
       and _nm(kits_a_mostrar(_ks[:2])) == ["K2", "K1"])
    import datetime as _dtt
    _pnl = E.painel(prods, ent, _dtt.date(2026, 11, 11))
    _tp = topo_painel_html(_pnl)
    ok("topo_painel_html: os quatro quadros, valor a custo",
       _tp.count("border-radius:12px") == 4 and "R$ 147" in _tp and "ESTOQUE FULL" in _tp)
    ok("faixas_html: três faixas", faixas_html(_pnl).count("height:8px;border-radius:4px;background:#222") == 3)
    _real = E.linhas_de_produto("9", "PRJ-2", "Porta 2 Relógio + Jóias", 31.5, [("", "")], "l", "x")
    _linhas = [{"produto": p, "valor": 1.0} for p in prods + _real]
    ok("tabela_produtos: busca o nome REAL com + como texto, e por código bipado",
       [l["produto"]["nome"] for l in tabela_produtos(_linhas, "relógio + jóias")] == ["Porta 2 Relógio + Jóias"]
       and len(tabela_produtos(_linhas, "7891 234567895")) == 1 and len(tabela_produtos(_linhas, "")) == 2
       and tabela_produtos(_linhas, "(P/M) ?") == [])
    _bp = (E.linhas_de_produto("5901234123457", "S2017", "Embaralhador automático", 42, [("", "")], "l", "x")
           + E.linhas_de_produto("9", "PRJ-2", "Porta 2 Relógio + Jóias", 31.5, [("", "")], "l", "x"))
    ok("buscar_produtos: nome real com + como texto, um por código, e as 3 posições viram 1",
       [p["nome"] for p in buscar_produtos(prods + _bp, "relógio + jóias")] == ["Porta 2 Relógio + Jóias"]
       and len(buscar_produtos(prods + _bp, "bailarina")) == 1 and buscar_produtos(prods, "b") == []
       and [p["nome"] for p in buscar_produtos(_bp, "s2017")] == ["Embaralhador automático"])
    _pnf = {"linhas": [{"por_full": {"full_ml1": 3}}, {"por_full": {"full_ml1": 1, "full_shopee1": 2}}]}
    ok("_por_conta_txt: soma cada Full entre os produtos", _por_conta_txt(_pnf) == " · ML1 4 · Shopee 1 2")
    ok("janela_html: nome escapado e o aviso de vários modelos",
       "&lt;resina&gt;" in janela_html(prods, {}) and "MAIS DE UM MODELO" in janela_html(prods, {}))
    # SKU (dono, 12/11). A tabela vem de `E.tabela_de_sku`, a mesma função
    # que lê a planilha — e não de um dicionário escrito à mão (passo 6).
    _tb = E.tabela_de_sku(["DATA", "SKU", "PRODUTO", "QUANTIDADE", "CUSTO"],
                          [{"SKU": "MS-3500", "PRODUTO": "Porta 2 Relógio + Jóias", "QUANTIDADE": 1, "CUSTO": 35.0},
                           {"SKU": "MS-9000", "PRODUTO": "Kit (3)", "QUANTIDADE": 3, "CUSTO": 90.0}])
    _r1 = resolver_custo(" ms-3500", "", _tb)
    ok("resolver_custo: SKU achado traz o custo da planilha", _r1[0] == 35.0 and not _r1[1] and "35,00" in _r1[2])
    _r2 = resolver_custo("MS-3500", "30", _tb)
    ok("resolver_custo: o da planilha vence o digitado, e diz", _r2[0] == 35.0 and "trocado" in _r2[2])
    _r3 = resolver_custo("MS-9000", "30", _tb)
    ok("resolver_custo: SKU de pacote é recusado", _r3[0] is None and "pacote de 3" in _r3[1])
    _r4 = resolver_custo("MS-0001", "", _tb)
    ok("resolver_custo: SKU desconhecido sem custo digitado pede o custo", _r4[0] is None and "não está na planilha" in _r4[1])
    _r5 = resolver_custo("", "12,90", _tb)
    ok("resolver_custo: sem SKU, vale o digitado e avisa da lista", _r5[0] == 12.9 and "Produtos sem SKU" in _r5[2])
    _r6 = resolver_custo("MS-3500", "", None, "sem permissão")
    ok("resolver_custo: planilha ilegível diz por quê", _r6[0] is None and "sem permissão" in _r6[1])
    ok("resolver_custo: custo que não é número é recusado", resolver_custo("", "abc", _tb)[0] is None)
    _sh = sem_sku_html([({"nome": "Porta <2> + Jóias", "ean": "9"}, "sem SKU")])
    ok("sem_sku_html: conta, escapa o nome e diz onde pôr o SKU",
       "PRODUTOS SEM SKU · 1" in _sh and "&lt;2&gt;" in _sh and "Editar produto" in _sh and sem_sku_html([]) == "")
    _cs = cabecalho_html([{**prods[0], "sku": "ms-3500", "sku_atacado": "MS-2800", "custo_atacado": "28"}], {}, "1")
    ok("cabecalho_html: mostra o SKU, o do atacado e o custo dele; sem SKU avisa",
       "SKU MS-3500" in _cs and "atacado MS-2800 R$ 28,00" in _cs and "sem SKU" in cabecalho_html(prods, {}, "1"))
    ok("tabela_produtos: busca pelo SKU também",
       len(tabela_produtos([{"produto": {**prods[0], "sku": "MS-3500"}, "valor": 1}], "ms-3500")) == 1)

    # SÓ ATACADO (dono, 16/11): «cadastrou valor de varejo sozinho, copiou o
    # de atacado». Cadeia real: o cadastro grava pelo _custos_do_formulario,
    # e o quadro e o «sem SKU» leem o produto que ele gravou.
    _orig_tab = _tabela_sku
    try:
        _tabela_sku = lambda: ({}, "")
        _mud, _err, _av = _custos_do_formulario("", "", "MS-3949", "39,49")
    finally:
        _tabela_sku = _orig_tab
    _pat = {**prods[0], **(_mud or {})}
    _fe_at = ficha_entrada_html([_pat], {}, "7908045146994")
    ok("só atacado: o cadastro grava o custo base = atacado e sem SKU de varejo (a regra de 12/11 fica)",
       not _err and _mud["sku"] == "" and _mud["custo"] == "39.49" and _mud["custo_atacado"] == "39.49")
    ok("só atacado: o quadro diz «custo atacado» e «só atacado», nunca «custo varejo»/«sem SKU»",
       "custo atacado" in _fe_at and "só atacado" in _fe_at and "custo varejo" not in _fe_at
       and "sem SKU" not in _fe_at)
    ok("só atacado: fica fora da lista «Produtos sem SKU»; sem SKU nenhum continua entrando",
       E.sem_sku([_pat], None) == [] and len(E.sem_sku([{**_pat, "sku_atacado": ""}], None)) == 1)
    ok("só atacado: com custo de varejo digitado diferente, volta a ser «custo varejo»",
       "custo varejo" in ficha_entrada_html([{**_pat, "custo": "45"}], {}, "1"))

    # ✎ EDITAR DA ENTRADA ABRE O CADASTRO INTEIRO (dono, 17/11). Por AST: a
    # edição da entrada chama _editar_produto aberto e com sufixo; e as
    # chaves do editor levam o sufixo (ficha + entrada na mesma tela).
    _src_ee = _insp.getsource(_edicao_da_entrada)
    _src_ep = _insp.getsource(_editar_produto)
    ok("editar entrada: abre o cadastro inteiro (_editar_produto), já aberto e recolhe ao salvar",
       "_editar_produto(vs, quem, sufixo=" in _src_ee and "aberto=True" in _src_ee
       and "fechar=True" in _src_ee and "args=(variacoes, quem, sufixo, fechar, entrada)" in _src_ep
       and "if fechar:\n            _fechar_ed_entrada()" in _insp.getsource(_salvar_produto))
    # Cancelar: o botão existe e FECHA de verdade (o callback, rodado).
    _ss_cx = {"est_ent_ed": "L1"}
    _orig_ss = st.session_state
    try:
        st.session_state = _ss_cx
        _fechar_ed_entrada()
    finally:
        st.session_state = _orig_ss
    ok("editar entrada: «Cancelar» chama _fechar_ed_entrada, e ela fecha",
       'on_click=_fechar_ed_entrada' in _src_ee and _ss_cx["est_ent_ed"] is None
       and "if fechar:\n        _fechar_ed_entrada()" in _insp.getsource(_cancelar_edicao))
    # SKU RECÉM-CADASTRADO NA PLANILHA (dono, 18/11). Pela cadeia: a cópia
    # guardada não tem o SKU, a planilha de agora tem — o callback relê UMA
    # vez e preenche o custo; o mesmo SKU de novo em 30 s não baixa de novo.
    ok("precisa_reler_sku: só quando falta, uma vez a cada 30 s, nome real normalizado",
       precisa_reler_sku(" ms-1430 ", {"MS-2800": {}}, {}, 1000.0)
       and not precisa_reler_sku("MS-1430", {"MS-1430": {}}, {}, 1000.0)
       and not precisa_reler_sku("MS-1430", {}, {"MS-1430": 990.0}, 1000.0)
       and precisa_reler_sku("MS-1430", {}, {"MS-1430": 960.0}, 1000.0)
       and not precisa_reler_sku("MS-1430", None, {}, 1000.0) and not precisa_reler_sku("  ", {}, {}, 1.0))
    _velha_sku = E.tabela_de_sku(["SKU", "PRODUTO", "QUANTIDADE", "CUSTO"],
                                 [{"SKU": "MS-2800", "PRODUTO": "X", "QUANTIDADE": 1, "CUSTO": 10}])
    _nova_sku = E.tabela_de_sku(["SKU", "PRODUTO", "QUANTIDADE", "CUSTO"],
                                [{"SKU": "MS-2800", "PRODUTO": "X", "QUANTIDADE": 1, "CUSTO": 10},
                                 {"SKU": "MS-1430", "PRODUTO": "BANCO INFANTIL UNITÁRIO", "QUANTIDADE": 1,
                                  "CUSTO": 14.3}])
    _releu = []
    _orig_sk = (E.tabela_de_sku_da_planilha, E.tabela_de_sku_agora, st.session_state)
    try:
        E.tabela_de_sku_da_planilha = lambda: (_velha_sku, "")
        E.tabela_de_sku_agora = lambda: _releu.append(1) or (_nova_sku, "")
        st.session_state = {"k_sku": "ms-1430", "k_custo": ""}
        _ao_mudar_sku("k_sku", "k_custo")
        _custo_1 = st.session_state["k_custo"]
        st.session_state["k_custo"] = ""
        E.tabela_de_sku_agora = lambda: _releu.append(1) or (_velha_sku, "")
        _ao_mudar_sku("k_sku", "k_custo")
    finally:
        E.tabela_de_sku_da_planilha, E.tabela_de_sku_agora, st.session_state = _orig_sk
    ok("SKU que não está na cópia guardada: relê a planilha uma vez e preenche o custo (14,30)",
       _custo_1 == "14,30" and len(_releu) == 1)
    # QUANTIDADE DENTRO DO QUADRO (dono, 18/11). Pela CADEIA: a entrada de
    # verdade (linhas_de_entrada), o quadro passa a entrada, e o «Salvar»
    # do produto grava a correção — mesmo sem nada do produto mudar.
    _pq = E.linhas_de_produto("7908045165056", "PR-2", "Porta 2 Relógio + Jóias", 10,
                              [("Rosa", ""), ("Azul", "")], "l", "x")
    _eq = E.linhas_de_entrada([(_pq[0], 6), (_pq[1], 18)], "l", "x")
    _lote_q = _eq[0]["lote"]
    _lin_q = [(i, m, _pq[i]) for i, m in enumerate(_eq)]
    ok("quantidades_mudadas: só a que mudou; campo ausente NÃO vira zero",
       quantidades_mudadas(_lin_q, {0: 6, 1: 24}) == {1: 24}
       and quantidades_mudadas(_lin_q, {1: None}) == {} and quantidades_mudadas(_lin_q, {0: 0}) == {0: 0})
    _db_q = {"m": list(_eq)}
    _av_q, _orig_q = [], (E.carregar, E.gravar_movimentos, _avisar, st.session_state)
    try:
        E.carregar = lambda: (list(_pq), list(_db_q["m"]), [])
        E.gravar_movimentos = lambda l: _db_q["m"].extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        globals()["_avisar"] = lambda msg, erro=False: _av_q.append((msg, erro))
        _pf_q = _pf_ed(_pq, f"_lt{_lote_q}")
        st.session_state = {**{_pf_q + k: v for k, v in _iniciais_ed(_pq[0]).items()},
                            _ch_qe(_lote_q, 1): 24, "est_ent_ed": _lote_q}
        _salvar_produto(_pq, "leo", f"_lt{_lote_q}", True, (_lote_q, _lin_q))
        _ss_q = st.session_state
    finally:
        E.carregar, E.gravar_movimentos = _orig_q[:2]
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _orig_q[2]
        st.session_state = _orig_q[3]
    _sq = E.saldos(_db_q["m"])
    ok("editar entrada: o «Salvar» do quadro grava a quantidade (Rosa 6, Azul 18→24) e fecha",
       _sq.get((_pq[0]["id"], E.FISICO)) == 6 and _sq.get((_pq[1]["id"], E.FISICO)) == 24
       and _av_q and not _av_q[0][1] and "agora 30 peça(s)" in _av_q[0][0] and _ss_q.get("est_ent_ed") is None)
    # FOTOS NO «✎ editar» DA ENTRADA (dono, 23/11), pela cadeia: a mesma
    # entrada de verdade, a capa e a foto da Azul anexadas, o Salvar grava.
    class _ArqF:
        def __init__(self, b): self.b = b
        def getvalue(self): return self.b
    _gr_f, _av_f = [], []
    _orig_f = (E.carregar, E.salvar_foto, E.atualizar_produtos, _avisar, st.session_state)
    try:
        E.carregar = lambda: (list(_pq), list(_eq), [])
        E.salvar_foto = lambda b, nome: ("ID-" + b.decode(), "")
        E.atualizar_produtos = lambda t: _gr_f.append(t)
        globals()["_avisar"] = lambda msg, erro=False: _av_f.append((msg, erro))
        _pf_f = _pf_ed(_pq, f"_lt{_lote_q}")
        # Como a tela deixa a sessão: os campos, o `ini` e o `painel` (False
        # no «✎ editar» da Entrada) — `_editar_produto` grava os três.
        st.session_state = {**{_pf_f + k: v for k, v in _iniciais_ed(_pq[0]).items()},
                            _pf_f + "ini": _iniciais_ed(_pq[0]), _pf_f + "painel": False,
                            "est_ent_ed": _lote_q}
        st.session_state[_ch_foto_ed(_pf_f)] = _ArqF(b"CAPA")
        st.session_state[_ch_vf(_pf_f, _pq[1]["id"])] = _ArqF(b"AZUL")
        _salvar_produto(_pq, "leo", f"_lt{_lote_q}", True, (_lote_q, _lin_q))
    finally:
        E.carregar, E.salvar_foto, E.atualizar_produtos = _orig_f[:3]
        globals()["_avisar"] = _orig_f[3]
        st.session_state = _orig_f[4]
    _tf = _gr_f[0] if _gr_f else {}
    ok("editar entrada: com variações, a capa vai em TODAS (foto_produto) e a foto da Azul só na Azul",
       _tf.get(_pq[0]["id"], {}).get("foto_produto") == "ID-CAPA"
       and _tf.get(_pq[1]["id"], {}).get("foto_produto") == "ID-CAPA"
       and _tf.get(_pq[1]["id"], {}).get("foto_id") == "ID-AZUL"
       and "foto_id" not in _tf.get(_pq[0]["id"], {}) and _av_f and not _av_f[-1][1])
    # CÓDIGOS DE BARRAS NO ESTOQUE CADASTRADO (dono, 25/11), pela cadeia:
    # o painel deixa a sessão como a tela deixa, e o «💾 Salvar tudo» grava.
    _cq_t = [E.linha_de_codigo("2000000000015", "quantidade", "Pacote com 2", _pq[0]["ean"],
                               {_pq[0]["id"]: 2}, "l", "x")]
    _gp_c, _gc_c, _av_c = [], [], []
    _orig_c = (E.carregar, E.carregar_agora, E.atualizar_produtos, E.atualizar_codigos, _avisar,
               st.session_state)
    try:
        E.carregar = lambda: (list(_pq), list(_eq), list(_cq_t))
        E.carregar_agora = lambda: (list(_pq), list(_eq), list(_cq_t))
        E.atualizar_produtos = lambda t: _gp_c.append(t)
        E.atualizar_codigos = lambda t: _gc_c.append(t)
        globals()["_avisar"] = lambda msg, erro=False: _av_c.append((msg, erro))
        _pf_c = _pf_ed(_pq, "_pn")
        st.session_state = {**{_pf_c + k: v for k, v in _iniciais_ed(_pq[0]).items()},
                            _pf_c + "ini": _iniciais_ed(_pq[0]), _pf_c + "painel": True}
        st.session_state[_ch_cod(_pf_c, "novo")] = " 7908045100000 "
        st.session_state[_ch_cod(_pf_c, "extra")] = "7908045199999"
        st.session_state[_ch_cod(_pf_c, "forn")] = "PR-2 (CNPJ B)"
        # «➕ Incluir mais um EAN» clicado duas vezes (dono, 26/11): o clique
        # de verdade, pelo callback do botão, e não a chave escrita à mão.
        _mais_um_ean(_pf_c)
        _mais_um_ean(_pf_c)
        st.session_state[_ch_cod(_pf_c, _campo_ean("extra", 1))] = "7908045108466"
        st.session_state[_ch_cod(_pf_c, _campo_ean("extra", 2))] = " 7908045108459 "
        st.session_state[_ch_cod(_pf_c, _campo_ean("forn", 2))] = "AP22855-B"
        _salvar_produto(_pq, "leo", "_pn")
    finally:
        E.carregar, E.carregar_agora, E.atualizar_produtos, E.atualizar_codigos = _orig_c[:4]
        globals()["_avisar"] = _orig_c[4]
        st.session_state = _orig_c[5]
    _tc = _gp_c[0] if _gp_c else {}
    _pq_dep = [{**v, **_tc.get(v["id"], {})} for v in _pq]
    ok("Estoque cadastrado: trocar o código e incluir outro grava nas duas variações, leva a de "
       "quantidade junto, e bipar o código novo OU o extra acha o produto",
       all(_tc.get(v["id"], {}).get("ean") == "7908045100000" for v in _pq)
       and _gc_c == [{"2000000000015": {"produto_ean": "7908045100000"}}]
       and len(E.do_codigo(_pq_dep, "7908045199999")) == 2 and len(E.do_codigo(_pq_dep, "7908045100000")) == 2
       and E.do_codigo(_pq_dep, _pq[0]["ean"]) == []
       and E.extras_do_produto(_pq_dep[0]) == [{"ean": "7908045199999", "forn": "PR-2 (CNPJ B)"},
                                               {"ean": "7908045108466", "forn": ""},
                                               {"ean": "7908045108459", "forn": "AP22855-B"}]
       and len(E.do_codigo(_pq_dep, "7908045108459")) == 2
       and _av_c and not _av_c[-1][1] and "Códigos de barras" in _av_c[-1][0])
    # TIRAR A FOTO (dono, 25/11: «excluir a que tem lá e salvar sem foto»),
    # pela cadeia: produto com capa e foto na variação, Salvar do painel.
    _pf_v = [{**v, "foto_produto": "CAPA", "foto_id": f"V{i}"} for i, v in enumerate(_pq)]
    _uno = [{**_co_um, "foto_id": "UNICA"} for _co_um in E.linhas_de_produto(
        "7891234567895", "X1", "Caneca (P) + Tampa?", 5, [("", "")], "l", "x")]
    def _salva_t(vars_, suf, painel_, extra):
        _g, _a = [], []
        _o = (E.carregar, E.carregar_agora, E.atualizar_produtos, E.salvar_foto, _avisar, st.session_state)
        try:
            E.carregar = E.carregar_agora = lambda: (list(vars_), list(_eq), [])
            E.atualizar_produtos = lambda t: _g.append(t)
            E.salvar_foto = lambda b, nome: ("ID-" + b.decode(), "")
            globals()["_avisar"] = lambda msg, erro=False: _a.append((msg, erro))
            _pf_t = _pf_ed(vars_, suf)
            st.session_state = {**{_pf_t + k: v for k, v in _iniciais_ed(vars_[0]).items()},
                                _pf_t + "ini": _iniciais_ed(vars_[0]), _pf_t + "painel": painel_}
            for k, v in extra(_pf_t).items():
                st.session_state[k] = v
            _salvar_produto(vars_, "leo", suf)
        finally:
            E.carregar, E.carregar_agora, E.atualizar_produtos, E.salvar_foto = _o[:4]
            globals()["_avisar"] = _o[4]
            st.session_state = _o[5]
        return (_g[0] if _g else {}), _a
    _t1, _a1 = _salva_t(_pf_v, "_pn", True,
                        lambda pf: {_ch_rmcapa(pf): True, _ch_vrm(pf, _pf_v[1]["id"]): True})
    ok("tirar a foto: a capa sai de TODAS as variações e a da variação marcada sai só dela",
       all(_t1.get(v["id"], {}).get("foto_produto") == "" for v in _pf_v)
       and _t1.get(_pf_v[1]["id"], {}).get("foto_id") == "" and "foto_id" not in _t1.get(_pf_v[0]["id"], {})
       and _a1 and not _a1[-1][1] and "retirada" in _a1[-1][0])
    _t2, _a2 = _salva_t(_uno, "_lt9", False, lambda pf: {_ch_rmcapa(pf): True})
    ok("tirar a foto: produto sem variação (o «✎ editar» da Entrada) salva SEM foto",
       _t2 == {_uno[0]["id"]: {"foto_id": ""}} and not _a2[-1][1])
    class _ArqT:
        def getvalue(self): return b"NOVA"
    _t3, _a3 = _salva_t(_pf_v, "_pn", True, lambda pf: {_ch_rmcapa(pf): True, _ch_foto_ed(pf): _ArqT()})
    ok("tirar a foto E anexar outra no mesmo lugar: vale a NOVA",
       all(_t3.get(v["id"], {}).get("foto_produto") == "ID-NOVA" for v in _pf_v))
    # A TRAVA DE PREÇO NA ENTRADA (dono, 25/11), pela cadeia: produto só
    # atacado, o bipe dá entrada como VAREJO — nada é gravado.
    _pat_t = [{**v, "custo": "", "sku": "", "sku_atacado": "MS-5396", "custo_atacado": "53.96"}
              for v in E.linhas_de_produto("7908045161706", "AP34981-3", "Porta 3 Relógios (P) + Jóias?", 0,
                                           [("Preto", ""), ("Marrom", "")], "l", "x")]
    def _conf_t(origem):
        _g, _a = [], []
        _o = (E.gravar_movimentos, E.atualizar_produtos, _avisar, st.session_state)
        try:
            E.gravar_movimentos = lambda l: _g.extend(l); E.enfileirar_movimentos = E.gravar_movimentos
            E.atualizar_produtos = lambda t: None
            globals()["_avisar"] = lambda msg, erro=False: _a.append((msg, erro))
            st.session_state = {f"est_q_{_pat_t[0]['id']}": 20, f"est_q_{_pat_t[1]['id']}": 0,
                                "est_origem_entra": origem}
            _confirmar_entrada(_pat_t, "leo")
        finally:
            E.gravar_movimentos, E.atualizar_produtos = _o[:2]
            E.enfileirar_movimentos = _ENF_REAL
            globals()["_avisar"] = _o[2]
            st.session_state = _o[3]
        return _g, _a
    _gv, _av_v = _conf_t("Varejo")
    _ga, _av_a = _conf_t("Atacado")
    ok("trava de preço: entrada de VAREJO num produto só de atacado é BLOQUEADA e não grava nada",
       _gv == [] and _av_v and _av_v[0][1] and "BLOQUEADA" in _av_v[0][0]
       and "SKU de varejo e custo de varejo" in _av_v[0][0] and "Porta 3 Relógios" in _av_v[0][0])
    ok("trava de preço: a mesma entrada como ATACADO passa e grava as 20 peças",
       sum(int(m["qtd"]) for m in _ga) == 20 and not _av_a[0][1])
    ok("trava de preço: cadastro novo com peça de varejo e sem custo de varejo é bloqueado",
       "custo de varejo" in entrada_sem_preco([({"nome": "X", "sku": "MS-1", "custo": 0.0,
                                                  "sku_atacado": "", "custo_atacado": ""}, 3)], E.VAREJO)
       and entrada_sem_preco([({"nome": "X", "sku": "MS-1", "custo": 9.9}, 3)], E.VAREJO) == ""
       and entrada_sem_preco([({"nome": "X"}, 0)], E.VAREJO) == "")
    _md_t = alerta_sem_preco_md(E.sem_preco_no_estoque(
        _pat_t, E.linhas_de_entrada([(_pat_t[1], 3)], "l", "x", origem=E.VAREJO)))
    ok("alerta do topo: diz quem, a origem, as peças e o que falta (nome real com + ( ) ?)",
       "1 variação(ões) com estoque SEM PREÇO" in _md_t and "Porta 3 Relógios (P) + Jóias?" in _md_t
       and "varejo · 3 peça(s) · falta SKU de varejo e custo de varejo" in _md_t
       and alerta_sem_preco_md([]) == "" and "_alerta_sem_preco(" not in _insp.getsource(_pagina_do_modo)
       and "_alerta_sem_preco(pendentes)" in _insp.getsource(_painel))
    _lin_f = [{"produto": v} for v in _pat_t]
    _pend_f = E.sem_preco_no_estoque(_pat_t, E.linhas_de_entrada([(_pat_t[1], 3)], "l", "x", origem=E.VAREJO))
    # CADA BIPE É 1 (dono, 11/12: a «Quantidade» de cima saiu), pela cadeia:
    # mesmo com o campo antigo na sessão, dois bipes tiram 2.
    _sq_p = E.linhas_de_produto("2000000001456", "P07P1", "Carimbeiras (P) + Tinta?", 3.9, [("", "")], "l", "x",
                                sku="MS-390")
    _sq_db = {"m": E.linhas_de_entrada([(_sq_p[0], 120)], "l", "x")}
    _sq_av = []
    _o_sq = (E.carregar, E.gravar_movimentos, _avisar, st.session_state)
    try:
        E.carregar = lambda: (list(_sq_p), list(_sq_db["m"]), [])
        E.gravar_movimentos = lambda l: _sq_db["m"].extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        globals()["_avisar"] = lambda msg, erro=False: _sq_av.append((msg, erro))
        st.session_state = {"est_sai_qtd": 5, "est_dest": "🛒 Venda", "est_quem": "leo"}
        _bipe_na_saida("2000000001456")
        _bipe_na_saida("2000000001456")
    finally:
        E.carregar, E.gravar_movimentos = _o_sq[:2]
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _o_sq[2]
        st.session_state = _o_sq[3]
    ok("saída: sem a «Quantidade» de cima, cada bipe tira 1 (dois bipes = 2) e o campo não existe mais",
       E.saldos(_sq_db["m"]).get((_sq_p[0]["id"], E.FISICO)) == 118
       and _sq_av and "Carimbeiras" in _sq_av[0][0] and "5×" not in _sq_av[0][0] and not _sq_av[0][1]
       and "est_sai_qtd" not in _insp.getsource(_saida) and "est_sai_qtd" not in _insp.getsource(_bipe_na_saida)
       and multiplicar_itens([(_sq_p[0], 2)], 3) == [(_sq_p[0], 6)])
    # VÁRIOS MODELOS DE UMA VEZ NA JANELA (dono, 26/11), pela cadeia: o
    # xadrez com 4 modelos no mesmo código; 2 cavalos, 1 torre, 1 rei e a
    # rainha vazia → um lote só, e o «excluir» devolve tudo.
    _jv_p = E.linhas_de_produto("7908045149865", "MXDZ-04", "Xadrez 18cm (P) + Todas as cores?", 4.5,
                                [("Cavalo Preto", ""), ("Torre Preto", ""), ("Rainha Preto", ""),
                                 ("Rei Preto", "")], "l", "x")
    _jv_db = {"m": E.linhas_de_entrada([(v, 10) for v in _jv_p], "l", "x")}
    _jv_av = []
    _o_jv = (E.carregar, E.gravar_movimentos, _avisar, st.session_state)
    try:
        E.carregar = lambda: (list(_jv_p), list(_jv_db["m"]), [])
        E.gravar_movimentos = lambda l: _jv_db["m"].extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        globals()["_avisar"] = lambda msg, erro=False: _jv_av.append((msg, erro))
        st.session_state = {"est_dest": "🛒 Venda", "est_quem": "leo",
                            "est_janela": "x", _ch_jq(_jv_p[0]["id"]): 2, _ch_jq(_jv_p[1]["id"]): 1,
                            _ch_jq(_jv_p[2]["id"]): None, _ch_jq(_jv_p[3]["id"]): 1}
        _saiu_varios([v["id"] for v in _jv_p], "leo")
        _jv_ss = dict(st.session_state)
        _saiu_varios([v["id"] for v in _jv_p], "leo")          # nada digitado: não sai nada
        _jv_sal = E.saldos(_jv_db["m"])
        _jv_lt = E.ultimos_lotes(_jv_db["m"], (E.VENDA, E.ENVIO_FULL), 5)
        E.gravar_movimentos(E.linhas_que_desfazem(_jv_lt[0]["lote"], _jv_db["m"], "leo", "x"))
        _jv_volta = E.saldos(_jv_db["m"])
    finally:
        E.carregar, E.gravar_movimentos = _o_jv[:2]
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _o_jv[2]
        st.session_state = _o_jv[3]
    ok("janela: vários modelos com quantidade saem num lote só (2+1+1, a vazia fica), a janela fecha, "
       "e excluir o bipe devolve tudo",
       [_jv_sal.get((v["id"], E.FISICO)) for v in _jv_p] == [8, 9, 10, 9]
       and len(_jv_lt) == 1 and "est_janela" not in _jv_ss and _ch_jq(_jv_p[0]["id"]) not in _jv_ss
       and "2× Xadrez" in _jv_av[0][0] and not _jv_av[0][1] and _jv_av[1][1]
       and [_jv_volta.get((v["id"], E.FISICO)) for v in _jv_p] == [10, 10, 10, 10]
       and itens_da_janela(_jv_p, {_ch_jq(_jv_p[0]["id"]): "abc"}.get) == [])
    # SALVAR A QUANTIDADE NO CARTÃO DO BIPE (dono, 25/11), pela cadeia: o
    # bipe de 1 que saiu de verdade; muda para 4 e salva — saem 4, não 5.
    _sp_db = {"m": E.linhas_de_entrada([(_sq_p[0], 120)], "l", "x")}
    _sp_av = []
    _o_sp = (E.carregar, E.gravar_movimentos, _avisar, st.session_state)
    try:
        E.carregar = lambda: (list(_sq_p), list(_sp_db["m"]), [])
        E.gravar_movimentos = lambda l: _sp_db["m"].extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        globals()["_avisar"] = lambda msg, erro=False: _sp_av.append((msg, erro))
        st.session_state = {"est_dest": "🛒 Venda", "est_quem": "leo"}
        _bipe_na_saida("2000000001456")
        _lt_sp = E.ultimos_lotes(_sp_db["m"], (E.VENDA, E.ENVIO_FULL), 1)[0]
        _pp_sp = pecas_do_lote(_lt_sp)
        st.session_state[f"est_mp_{_lt_sp['lote']}"] = 4
        _salvar_pecas(_lt_sp["lote"], "leo")
        _sp_av4 = list(_sp_av)
        # O HISTÓRICO PARA TODOS E OS EXCLUÍDOS (dono, 11/12), pela mesma
        # cadeia: a Myrella bipa «Porta 2 Relógio + Jóias» para o Full ML1, o
        # Léo exclui; o «Salvar quantidade» de antes é CORREÇÃO, não exclusão.
        _hp = E.linhas_de_produto("7908045100099", "PR2", "Porta 2 Relógio + Jóias", 12.5, [("", "")], "l", "x",
                                  sku="MS-1250")
        _sq_p.extend(_hp)
        _sp_db["m"].extend(E.linhas_de_entrada([(_hp[0], 10)], "l", "x"))
        st.session_state.update({"est_dest": "🚚 Envio para o Full", "est_full_dest": "Full ML1",
                                 "est_quem": "myrella"})
        _bipe_na_saida("7908045100099")
        _lt_full = E.ultimos_lotes(_sp_db["m"], E.ENVIO_FULL, 1)[0]
        _desfazer(_lt_full["lote"], "leo")
    finally:
        E.carregar, E.gravar_movimentos = _o_sp[:2]
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _o_sp[2]
        st.session_state = _o_sp[3]
    _hv, _hv_n = historico_saida(_sp_db["m"], E.VENDA, 5)
    _hf, _hf_n = historico_saida(_sp_db["m"], E.ENVIO_FULL, 5)
    _ev = excluidos_saida(_sp_db["m"], E.VENDA)
    _ef = excluidos_saida(_sp_db["m"], E.ENVIO_FULL)
    _por_sp = {p["id"]: p for p in _sq_p}
    _rf = resumo_do_lote(_ef[0]["lt"], _por_sp, E.saldos(_sp_db["m"])) if _ef else {}
    ok("histórico: Venda e Full separados, de TODOS; o «Salvar quantidade» é correção «1 → 4», e a exclusão "
       "diz quem bipou e quem excluiu",
       _hv_n == 1 and resumo_do_lote(_hv[0], _por_sp, {})["q"] == 4 and _hf_n == 0
       and len(_ev) == 1 and _ev[0]["correcao"] == "quantidade 1 → 4" and _ev[0]["excluiu"] == "leo"
       and len(_ef) == 1 and _ef[0]["correcao"] == "" and _ef[0]["excluiu"] == "leo"
       and _rf.get("quem") == "myrella" and _rf.get("destino") == "Full ML1"
       and texto_excluido(_rf, _ef[0]).startswith("bipou myrella ") and " · excluiu leo " in texto_excluido(_rf, _ef[0])
       and "Porta 2 Relógio + Jóias" in linha_bipada_html(_rf, texto_excluido(_rf, _ef[0]))
       and "🚚 FULL ML1" in linha_bipada_html(_rf) and "🛒 VENDA" in etiqueta_destino_html("Venda")
       and "myrella" in linha_bipada_html(dict(_rf, desfeito=False)))
    # MOSTRAR MAIS 5 (dono, 11/12): 5 → 10 → 15, com teto; e o histórico
    # corta no n pedido, contando só os vivos.
    _o_mm = st.session_state
    try:
        st.session_state = {}
        _mostrar_mais(); _mm1 = st.session_state["est_hist_n"]
        _mostrar_mais(); _mm2 = st.session_state["est_hist_n"]
        st.session_state["est_hist_n"] = 48
        _mostrar_mais(); _mm3 = st.session_state["est_hist_n"]
    finally:
        st.session_state = _o_mm
    _src_lat = _insp.getsource(_lateral_saida)
    ok("mostrar mais: soma 5 a cada clique (on_click, sem rerun), para em 50, e o botão some quando acaba",
       (_mm1, _mm2, _mm3) == (10, 15, 50) and "on_click=_mostrar_mais" in _src_lat
       and "st.rerun" not in _src_lat and "total > len(lotes)" in _src_lat
       and historico_saida(_sp_db["m"], E.VENDA, 0) == ([], 1)
       and "_botoes_do_bipe(lt[\"lote\"], quem, \"l\")" in _src_lat)
    ok("saída: o mesmo bipe no Bipe da vez e no histórico não repete chave do «editar»",
       "est_tr_{chave}_{lote}" in _insp.getsource(_edicao_do_bipe)
       and "est_sq_{chave}_{lote}" in _insp.getsource(_edicao_do_bipe)
       and "(chave, lote)" in _insp.getsource(_alternar_edicao))
    _src_sai = _insp.getsource(_saida)
    ok("saída: vistas no topo, «Saída para» e «Buscar por» na mesma linha, colunas 1:1 com o CSS de altura",
       _src_sai.index("VISTAS_SAIDA") < _src_sai.index("est_dest") < _src_sai.index("est_sai_modo")
       < _src_sai.index("_barra(saida=True, camera_ao_lado=True)") and "st.columns(2)" in _src_sai
       and all("camera_ao_lado" not in _insp.getsource(f) for f in (_baixas, _kits, _tela_contar))
       and "est_hist_caixa" in CSS_SAIDA and "position:absolute" in CSS_SAIDA
       and "\n" not in CSS_SAIDA)
    ok("saída: o cartão do bipe mostra as PEÇAS e «Salvar quantidade» acerta para 4 (não 1+4)",
       _pp_sp == (_sq_p[0]["id"], 1) and E.saldos(_sp_db["m"]).get((_sq_p[0]["id"], E.FISICO)) == 116
       and "4× Carimbeiras" in _sp_av4[-1][0] and not _sp_av4[-1][1]
       and "_quantidade_do_bipe(vivo, quem)" in _insp.getsource(_bipe_atual))
    # VARIAÇÃO NOVA NO «✎ editar» DA ENTRADA (dono, 25/11), pela cadeia: o
    # produto sem variação que acabou de entrar; o quadro aberto AQUI é
    # gravado pelo Salvar daqui — e o aberto na ficha (True), não.
    _nv_p = E.linhas_de_produto("7896652600094", "TCMC-09", "Yoga 11CM Rose (P) + Kit?", 17.8, [("", "")],
                                "l", "x", sku="MS-1780")
    _nv_e = E.linhas_de_entrada([(_nv_p[0], 2)], "l", "x")
    _nv_lote = _nv_e[0]["lote"]
    _nv_lin = [(i, m, _nv_p[i]) for i, m in enumerate(_nv_e)]
    def _salva_nv(onde):
        _db = {"p": list(_nv_p), "m": list(_nv_e)}
        _a = []
        _o = (E.carregar, E.carregar_agora, E.gravar_produtos, E.gravar_movimentos, E.atualizar_produtos,
              _avisar, st.session_state)
        try:
            E.carregar = E.carregar_agora = lambda: (list(_db["p"]), list(_db["m"]), [])
            E.gravar_produtos = lambda l: _db["p"].extend(l)
            E.gravar_movimentos = lambda l: _db["m"].extend(l); E.enfileirar_movimentos = E.gravar_movimentos
            E.atualizar_produtos = lambda t: None
            globals()["_avisar"] = lambda msg, erro=False: _a.append((msg, erro))
            _pf = _pf_ed(_nv_p, f"_lt{_nv_lote}")
            st.session_state = {**{_pf + k: v for k, v in _iniciais_ed(_nv_p[0]).items()},
                                _pf + "ini": _iniciais_ed(_nv_p[0]), _pf + "painel": False,
                                "est_nova_var": _pf if onde == "aqui" else True, "est_var_n": 1,
                                "est_var_k": 0, "est_origem_entra": "Varejo"}
            st.session_state[_ch_var("nome", 0)] = "Dourada (G)"
            st.session_state[_ch_var("qtd", 0)] = 3
            _salvar_produto(_nv_p, "leo", f"_lt{_nv_lote}", True, (_nv_lote, _nv_lin))
        finally:
            (E.carregar, E.carregar_agora, E.gravar_produtos, E.gravar_movimentos,
             E.atualizar_produtos) = _o[:5]
            E.enfileirar_movimentos = _ENF_REAL
            globals()["_avisar"] = _o[5]
            st.session_state = _o[6]
        return _db, _a
    _nv_db, _nv_av = _salva_nv("aqui")
    _nv_db2, _nv_av2 = _salva_nv("ficha")
    _nv_novas = [p for p in _nv_db["p"] if p["variacao"] == "Dourada (G)"]
    ok("editar da Entrada: «➕ Nova variação» aberto AQUI grava a variação com as 3 peças; o da ficha não",
       len(_nv_novas) == 1 and E.saldos(_nv_db["m"]).get((_nv_novas[0]["id"], E.FISICO)) == 3
       and not _nv_av[-1][1] and len(_nv_db2["p"]) == 1
       and "_nova_variacao(variacoes, quem, sufixo, botoes=False, onde=pf, origem_propria=True)" in _insp.getsource(_editar_produto))
    _src_fp = _insp.getsource(_ficha_principal)
    ok("entrada: «Esta compra é» (varejo/atacado) logo abaixo da quantidade, antes do «Nova variação» (25/11)",
       _src_fp.count('key="est_origem_entra"') == 1
       and _src_fp.index('key=f"est_q_{v[\'id\']}"') < _src_fp.index('key="est_origem_entra"')
       < _src_fp.index('"➕ Nova variação"'))
    _src_cd = _insp.getsource(_cadastro)
    ok("cadastro: o 2º clique e a entrada que falhou abrem a FICHA do produto já gravado, nunca um beco (25/11)",
       _src_cd.count("_abrir_ficha_cadastrado(cod,") == 2 and "Bipe de novo" not in _src_cd
       and 'with st.spinner("Gravando o cadastro' in _src_cd
       and "_limpar_ficha()" in _insp.getsource(_abrir_ficha_cadastrado)
       and 'ss["est_lido"] = cod' in _insp.getsource(_abrir_ficha_cadastrado))
    ok("filtro dos pendentes: ligado mostra só a variação sem preço; desligado, todas (dono, 25/11)",
       [l["produto"]["id"] for l in filtrar_pendentes(_lin_f, _pend_f, True)] == [_pat_t[1]["id"]]
       and filtrar_pendentes(_lin_f, _pend_f, False) == _lin_f)
    # TROCA NO FORNECEDOR NA TELA (dono, 25/11), pela cadeia: duas trocas de
    # verdade (linhas_de_troca); em massa e uma parte resolvida à mão.
    _tq = E.linhas_de_produto("7908045161706", "AP34981-3", "Porta 3 Relógios (P) + Jóias?", 40,
                              [("Preto", ""), ("Marrom", "")], "l", "x", sku="MS-1")
    _tqm = E.linhas_de_entrada([(_tq[0], 5), (_tq[1], 5)], "l", "x")
    _tr_a, _mv_a = E.linhas_de_troca(_tq[0], 3, "leo", "25/11/2026 10:00", "trincado", movs=_tqm)
    _tr_b, _mv_b = E.linhas_de_troca(_tq[1], 4, "leo", "25/11/2026 10:00", "", movs=_tqm)
    _db_t = {"t": [dict(x) for x in _tr_a + _tr_b], "m": list(_tqm + _mv_a + _mv_b)}
    _av_t = []
    def _aplica_t(muds):
        for t in _db_t["t"]:
            t.update(muds.get(str(t["id"]), {}))
    _o_t = (E.trocas, E.trocas_agora, E.carregar, E.gravar_movimentos, E.atualizar_trocas, _avisar,
            st.session_state)
    try:
        E.trocas = E.trocas_agora = lambda: [dict(x) for x in _db_t["t"]]
        E.carregar = lambda: (list(_tq), list(_db_t["m"]), [])
        E.gravar_movimentos = lambda l: _db_t["m"].extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        E.atualizar_trocas = _aplica_t
        globals()["_avisar"] = lambda msg, erro=False: _av_t.append((msg, erro))
        # Como a tela: a rodada (`est_tr_k`) está na sessão desde o início.
        _kt = lambda campo, tid: f"est_tr_{campo}_{tid}_0"
        st.session_state = {"est_tr_k": 0, _kt("sel", _tr_a[0]["id"]): True}
        _resolver_em_massa(E.TROCADO, "leo")                      # A: as 3 voltam
        st.session_state = {"est_tr_k": 0, _kt("n", _tr_b[0]["id"]): 1, _kt("como", _tr_b[0]["id"]): "✖ Não trocado"}
        _resolver_parte(_tr_b[0]["id"], "leo")                    # B: 1 não trocada
        st.session_state = {"est_tr_k": 0, _kt("n", _tr_b[0]["id"]): 3, _kt("como", _tr_b[0]["id"]): "💰 Reembolsado"}
        _resolver_parte(_tr_b[0]["id"], "leo")                    # B: 3 reembolsadas
        st.session_state = {"est_tr_k": 0, _kt("n", _tr_b[0]["id"]): 1, _kt("como", _tr_b[0]["id"]): "💰 Reembolsado"}
        _resolver_parte(_tr_b[0]["id"], "leo")                    # B: nada mais pendente
    finally:
        E.trocas, E.trocas_agora, E.carregar, E.gravar_movimentos, E.atualizar_trocas = _o_t[:5]
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _o_t[5]
        st.session_state = _o_t[6]
    _st_t = E.saldos(_db_t["m"])
    ok("troca na tela: em massa as 3 do Preto voltam; do Marrom 1 vira Quebra e 3 são reembolsadas",
       _st_t.get((_tq[0]["id"], E.FISICO)) == 5 and _st_t.get((_tq[1]["id"], E.FISICO)) == 1
       and E.total_reembolsado(_db_t["t"]) == 120.0
       and linhas_da_lista_trocas(_db_t["t"], {}) == []
       and [e for _m, e in _av_t] == [False, False, False, True]
       and "Nada foi gravado" in _av_t[3][0] and "Quebra" in _av_t[1][0])
    # VÁRIOS MODELOS NA TROCA (dono, 26/11), pela cadeia: 2 do Preto e 1 do
    # Marrom no mesmo envio; o campo vazio não vai.
    _tv_db = {"t": [], "m": list(_tqm)}
    _tv_av = []
    _o_tv = (E.carregar, E.gravar_movimentos, E.gravar_trocas, _avisar)
    try:
        E.carregar = lambda: (list(_tq), list(_tv_db["m"]), [])
        E.gravar_movimentos = lambda l: _tv_db["m"].extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        E.gravar_trocas = lambda l: _tv_db["t"].extend(l)
        globals()["_avisar"] = lambda msg, erro=False: _tv_av.append((msg, erro))
        _tv_dig = {_ch_trq(_tq[0]["id"]): 2, _ch_trq(_tq[1]["id"]): 1}
        _tv_ok = _gravar_troca(itens_da_janela(_tq, _tv_dig.get, _ch_trq), "", "leo")
        _tv_nada = _gravar_troca(itens_da_janela(_tq, {_ch_trq(_tq[0]["id"]): None}.get, _ch_trq), "", "leo")
    finally:
        E.carregar, E.gravar_movimentos, E.gravar_trocas = _o_tv[:3]
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _o_tv[3]
    _tv_s = E.saldos(_tv_db["m"])
    ok("troca: vários modelos com quantidade vão num envio só (2 Preto + 1 Marrom); nada digitado não grava",
       _tv_ok and not _tv_nada and _tv_s.get((_tq[0]["id"], E.FISICO)) == 3
       and _tv_s.get((_tq[1]["id"], E.FISICO)) == 4
       and sorted(int(t["qtd"]) for t in _tv_db["t"]) == [1, 2]
       and len(linhas_da_lista_trocas(_tv_db["t"], {})) == 2 and _tv_av[-1][1]
       and "_ficha_troca_varios(var, saldo, quem)" in _insp.getsource(_ficha_troca))
    _qt = quadro_trocas_html(_db_t["t"])
    ok("Painel: o reembolsado pelo fornecedor e o que ainda está com ele",
       "R$ 120,00" in _qt and "0 peça(s)" in _qt and "Não consegui ler" in quadro_trocas_html(None)
       and "quadro_trocas_html(_trs)" in _insp.getsource(_painel_resumo))
    ok("editar entrada: a quantidade mora DENTRO do quadro do produto (antes era um quadro em cima)",
       "        if entrada:\n            _quantidades_da_entrada(entrada)\n" in _src_ep
       and "entrada=(lt[\"lote\"], lin)" in _insp.getsource(_edicao_da_entrada)
       and "on_click=_salvar_correcao" in _insp.getsource(_edicao_da_entrada).split("if soltas:")[1])
    ok("editar produto: toda chave com o prefixo do produto E do sufixo — sem chave repetida com a ficha",
       "pf = _pf_ed(variacoes, sufixo)" in _src_ep and "{sufixo}_" in _insp.getsource(_pf_ed)
       and "st.form(" not in __import__("ast").unparse(__import__("ast").parse(_src_ep.lstrip()))
       and all("key=pf" in ln or "key=f'{pf}" in ln or "key=_ch_foto_ed(pf)" in ln or "key=f\"{pf}" in ln
               or "key=_ch_rmcapa(pf)" in ln
               for ln in _src_ep.splitlines() if "key=" in ln)
       and _ch_rmcapa("est_ed_X_pn_").startswith("est_ed_X_pn_"))

    # ORDEM ALFABÉTICA do Estoque cadastrado (dono, 17/11), com nome da
    # planilha (acento, maiúscula) e valor invertido de propósito.
    _alf = [{"produto": {**prods[0], "id": f"A{v}", "ean": f"78900000{v:05d}", "nome": n, "variacao": ""},
             "valor": v}
            for n, v in (("Caixa para 12 Relógios", 900), ("álbum Pequeno", 10), ("Álbum Grande", 5),
                         ("Globo Azul 14cm", 50))]
    ok("estoque cadastrado: ordem alfabética, sem olhar acento, maiúscula ou valor",
       [l["produto"]["nome"] for l in tabela_produtos(_alf, "")]
       == ["Álbum Grande", "álbum Pequeno", "Caixa para 12 Relógios", "Globo Azul 14cm"])

    # SEM OS RISCADOS (dono, 17/11). Cadeia real: uma entrada corrigida pelo
    # ✎ editar (linhas_da_correcao) e outra excluída (linhas_que_desfazem).
    _mv_e = E.linhas_de_entrada([(prods[0], 2)], "my", "16/11/2026 10:00")
    _lt_a = str(_mv_e[0]["lote"])
    _corr, _novo = linhas_da_correcao(_lt_a, _mv_e, {0: 3}, "my", "16/11/2026 10:05")
    _mv_e = _mv_e + _corr
    _vis = entradas_visiveis(_mv_e, 5)
    ok("últimas entradas: a corrigida some, só a nova aparece (sem riscado)",
       [lt["lote"] for lt in _vis] == [str(_novo)] and not any(lt["desfeito"] for lt in _vis))
    _mv_x = _mv_e + E.linhas_que_desfazem(str(_novo), _mv_e, "my", "16/11/2026 10:06")
    ok("últimas entradas: a excluída também some", entradas_visiveis(_mv_x, 5) == [])

    # ✎ EDITAR NO ESTOQUE CADASTRADO (dono, 17/11): a linha escolhida abre o
    # MESMO _editar_produto, com sufixo próprio.
    ok("estoque cadastrado: a linha escolhida abre o ✎ Editar produto (com sufixo)",
       '_vs_pn = E.do_codigo(prods, p.get("ean")) or [p]' in _insp.getsource(_painel)
       and '_editar_produto(_vs_pn, quem, sufixo="_pn", saldo=E.saldos(movs))' in _insp.getsource(_painel))

    # BUSCAR POR NOME NA SAÍDA (dono, 17/11; layout de 11/12). Por AST: o
    # «Ver» vem no topo, e o campo do nome logo depois da barra; o botão
    # chama o MESMO _bipe_na_saida.
    import ast as _ast_sn
    _ch_sn = sorted((n.lineno, _ast_sn.unparse(n.func)) for n in
                    _ast_sn.walk(_ast_sn.parse(_insp.getsource(_saida).lstrip()))
                    if isinstance(n, _ast_sn.Call))
    _ln = lambda f: [l for l, x in _ch_sn if x == f]
    ok("saída: «Ver» no topo e o campo do nome logo depois da barra (layout de 11/12)",
       _ln("_busca_por_nome_saida") and _ln("st.segmented_control")[0] < _ln("_barra")[0]
       < _ln("_busca_por_nome_saida")[0])
    _src_sn = _insp.getsource(_busca_por_nome_saida)
    ok("saída por nome: o botão dá saída pelo MESMO caminho do bipe",
       "on_click=_bipe_na_saida" in _src_sn and "args=(ean,)" in _src_sn
       and MODOS_BUSCA_SAIDA == ("Código", "Nome"))
    # O pior nome real, digitado como a equipe digita: sem acento, minúscula.
    _pj = [{**prods[0], "id": "PJ", "ean": "7908045165056", "nome": "Porta 2 Relógio + Jóias"}]
    ok("buscar_produtos: «relogio + joias» acha «Porta 2 Relógio + Jóias» (símbolo e acento)",
       [p["id"] for p in buscar_produtos(_pj, "relogio + joias")] == ["PJ"]
       and [p["id"] for p in buscar_produtos(_pj, "RELÓGIO  +")] == ["PJ"]
       and buscar_produtos(_pj, "ouro") == [])

    # ✎ EDITAR À VISTA (dono, 16/11): a edição existia no fim da página e o
    # dono disse que não tinha. Por AST, no bloco: o «✎ Editar produto» é
    # chamado ANTES da lista de variações e do CONFIRMAR — não só «existe».
    import ast as _ast_ed
    _arv_ed = _ast_ed.parse(_insp.getsource(_ficha_principal).lstrip())
    _ch_ed = sorted((n.lineno, _ast_ed.unparse(n.func)) for n in _ast_ed.walk(_arv_ed)
                    if isinstance(n, _ast_ed.Call))
    _l_ed = [ln for ln, f in _ch_ed if f == "_editar_produto"]
    _l_tela = [ln for ln, f in _ch_ed if f in ("st.columns", "st.button", "c2.button")]
    ok("ficha: ✎ Editar produto aparece logo abaixo do quadro, antes das variações e do CONFIRMAR",
       len(_l_ed) == 1 and _l_tela and _l_ed[0] < min(_l_tela))

    # VARIAÇÃO NO ESTOQUE CADASTRADO (dono, 17/11): ➕ e ✕ ao lado do editar.
    _vx = E.linhas_de_produto("7908045165056", "PR-2", "Porta 2 Relógio + Jóias", 10,
                              [("Preto", ""), ("Branco (P)", "")], "l", "x")
    _sx = E.saldos(E.linhas_de_entrada([(_vx[0], 3)], "l", "x")
                   + E.linhas_de_entrada([(_vx[1], 2)], "l", "x", local=list(E.FULLS)[0]))
    # Dono, 17/11: «preciso poder excluir a quantidade sem ter que dar baixa».
    _kx = [{"codigo": "K1", "tipo": "kit", "itens": E.json.dumps({_vx[1]["id"]: 1})}]
    ok("variação: com peça (físico OU Full) EXCLUI e o aviso diz quantas saem; em kit não exclui",
       variacao_pode_excluir(_vx[0], _sx) == (True, "as 3 peça(s) dela saem do estoque como ajuste de contagem, sem baixa")
       and variacao_pode_excluir(_vx[1], _sx)[0] and "2 peça" in variacao_pode_excluir(_vx[1], _sx)[1]
       and not variacao_pode_excluir(_vx[1], _sx, _kx)[0]
       and variacao_pode_excluir(_vx[1], E.saldos([])) == (True, ""))
    # PELA CADEIA: o ✕ de verdade, com a planilha de mentira — zera as peças
    # (todas as origens e locais) e desativa.
    _db_x = {"p": [dict(x) for x in _vx], "m": E.linhas_de_entrada([(_vx[0], 3)], "l", "x")
             + E.linhas_de_entrada([(_vx[0], 2)], "l", "x", local=list(E.FULLS)[0]), "c": []}
    _gm, _ap, _av = [], {}, []
    _orig_x = (E.carregar_agora, E.gravar_movimentos, E.atualizar_produtos, _avisar)
    try:
        E.carregar_agora = lambda: (_db_x["p"], _db_x["m"], _db_x["c"])
        E.gravar_movimentos = lambda l: _gm.extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        E.atualizar_produtos = lambda d: _ap.update(d)
        globals()["_avisar"] = lambda msg, erro=False: _av.append((msg, erro))
        _excluir_variacao(_vx[0]["id"], "Preto", "leo")
        _sobra = E.saldos(_db_x["m"] + _gm)
    finally:
        E.carregar_agora, E.gravar_movimentos, E.atualizar_produtos = _orig_x[:3]
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _orig_x[3]
    ok("✕ com peça: grava ajuste que ZERA físico e Full, desativa, e diz quantas saíram",
       not any(q for (pid, _l), q in _sobra.items() if pid == _vx[0]["id"])
       and all(m["tipo"] == E.AJUSTE_CONTAGEM for m in _gm) and len(_gm) == 2
       and _ap == {_vx[0]["id"]: {"ativo": "0"}} and _av and "5 peça(s)" in _av[0][0] and not _av[0][1])
    # 🗑 EXCLUIR PRODUTO e 📄 DUPLICAR (dono, 25/11), pela cadeia: as duas
    # variações zeram e saem; a que entra num kit trava tudo; a cópia grava
    # com código novo e fica aberta, com a busca no nome dela.
    _db_e = {"p": [dict(x) for x in _vx], "m": E.linhas_de_entrada([(_vx[0], 3)], "l", "x")
             + E.linhas_de_entrada([(_vx[1], 2)], "l", "x", local=list(E.FULLS)[0]), "c": []}
    _gm_e, _ap_e, _av_e, _gp_e = [], {}, [], []
    _orig_e = (E.carregar_agora, E.gravar_movimentos, E.atualizar_produtos, E.gravar_produtos, _avisar)
    try:
        E.carregar_agora = lambda: (_db_e["p"], _db_e["m"], _db_e["c"])
        E.gravar_movimentos = lambda l: _gm_e.extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        E.atualizar_produtos = lambda d: _ap_e.update(d)
        E.gravar_produtos = lambda l: _gp_e.extend(l)
        globals()["_avisar"] = lambda msg, erro=False: _av_e.append((msg, erro))
        st.session_state["est_pn_excl_prod"] = _vx[0]["ean"]
        _excluir_produto(" " + _vx[0]["ean"], "Porta 2 Relógio + Jóias", "leo")
        _sobra_e = E.saldos(_db_e["m"] + _gm_e)
        _excl_ok = (not any(_sobra_e.values()) and len(_gm_e) == 2
                    and _ap_e == {v["id"]: {"ativo": "0"} for v in _vx}
                    and "5 peça(s)" in _av_e[-1][0] and not _av_e[-1][1]
                    and "est_pn_excl_prod" not in st.session_state)
        _db_e["c"] = [{"codigo": "K9", "nome": "Kit Natal", "tipo": "kit",
                       "itens": E.json.dumps({_vx[1]["id"]: 1})}]
        _ap_e.clear()
        _excluir_produto(_vx[0]["ean"], "Porta 2 Relógio + Jóias", "leo")
        _kit_trava = _ap_e == {} and _av_e[-1][1] and "Kit Natal" in _av_e[-1][0]
        _duplicar_produto(_vx[0]["ean"], "leo")
        _dup_ok = (len(_gp_e) == len(_vx) and _gp_e[0]["ean"] != _vx[0]["ean"]
                   and _gp_e[0]["nome"].endswith(" - CÓPIA")
                   and st.session_state.get("est_pn_ean") == _gp_e[0]["ean"]
                   and st.session_state.get("est_busca") == _gp_e[0]["nome"]
                   and not _av_e[-1][1] and _gp_e[0]["ean"] in _av_e[-1][0])
    finally:
        (E.carregar_agora, E.gravar_movimentos, E.atualizar_produtos, E.gravar_produtos) = _orig_e[:4]
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _orig_e[4]
        for _k in ("est_pn_excl_prod", "est_pn_pid", "est_pn_ean", "est_pn_sel", "est_busca"):
            st.session_state.pop(_k, None)
    ok("🗑 excluir produto: zera físico e Full de TODAS as variações, desativa e diz quantas saíram",
       _excl_ok)
    ok("🗑 excluir produto: variação num kit trava o produto inteiro e diz qual kit", _kit_trava)
    ok("📄 duplicar: grava a cópia com código novo e « - CÓPIA», e deixa ela aberta", _dup_ok)
    # SALVAR DUAS VEZES (dono, 17/11: «duplicou as variações sozinho»). O
    # segundo clique lê a planilha de AGORA e não grava de novo.
    ok("nomes já cadastrados: só os ATIVOS deste código, com espaço e maiúscula normalizados",
       nomes_ja_cadastrados(_vx + [{**_vx[0], "variacao": "Rosa", "ativo": "0"},
                                   {**_vx[0], "ean": "1", "variacao": "Azul"}], " 7908045165056")
       == {"preto", "branco (p)"})
    # Com SKU e custo de varejo: desde 25/11 a variação nova com peça e sem
    # preço é BLOQUEADA — e este teste é sobre salvar duas vezes, não sobre a trava.
    _vxs = [{**v, "sku": "MS-2"} for v in _vx]
    _db_s = {"p": [dict(x) for x in _vxs], "m": [], "c": []}
    _gp, _av2 = [], []
    _orig_s = (E.carregar_agora, E.gravar_produtos, E.gravar_movimentos, _avisar, st.session_state)
    try:
        E.carregar_agora = lambda: (_db_s["p"], _db_s["m"], _db_s["c"])
        def _grava(l):
            _gp.extend(l)
            _db_s["p"] += l
        E.gravar_produtos = _grava
        E.gravar_movimentos = lambda l: _db_s["m"].extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        globals()["_avisar"] = lambda msg, erro=False: _av2.append((msg, erro))
        for _clique in range(2):
            st.session_state = {"est_nova_var": True, "est_var_n": 2, "est_var_k": 0, "est_origem_entra": "Varejo",
                                "est_var_nome_0_0": "Porta 2  Relógio + Jóias (G)", "est_var_qtd_0_0": 4,
                                "est_var_nome_0_1": "Azul", "est_var_qtd_0_1": 1}
            _salvar_produto(_vxs, "leo", "_pn")
        st.session_state = {"est_nova_var": True, "est_var_n": 1, "est_var_k": 0, "est_origem_entra": "Varejo",
                            "est_var_nome_0_0": "PRETO", "est_var_qtd_0_0": 2}
        _salvar_produto(_vxs, "leo", "_pn")
    finally:
        E.carregar_agora, E.gravar_produtos, E.gravar_movimentos, _ = _orig_s[:4]
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _orig_s[3]
        st.session_state = _orig_s[4]
    ok("salvar 2× seguidas: as variações novas entram UMA vez; nome que já existe não grava nada",
       len(_gp) == 2 and sorted(x["variacao"] for x in _gp) == ["Azul", "Porta 2 Relógio + Jóias (G)"]
       and not _av2[0][1] and _av2[1][1] and "já estão cadastradas" in _av2[1][0]
       and _av2[2][1] and "«PRETO» já está cadastrada" in _av2[2][0]
       and sum(int(m["qtd"]) for m in _db_s["m"]) == 5)
    # VAREJO OU ATACADO NA VARIAÇÃO NOVA DO ESTOQUE CADASTRADO (dono, 26/11:
    # «Calcinha Unitária», 0 · 60 — tudo atacado — e a trava cobrava o SKU de
    # VAREJO, sem ter onde escolher). Pela cadeia: o produto com preço só no
    # atacado e peças de atacado; o quadro nasce em Atacado e grava assim.
    _cal = E.linhas_de_produto("2000000001616", "", "Calcinha Unitária", 3.75,
                               [("Tamanho P", ""), ("Tamanho M", "")], "l", "x",
                               sku_atacado="MS-375", custo_atacado=3.75, fornecedor="SAARA")
    _mv_cal = E.linhas_de_entrada([(_cal[0], 12), (_cal[1], 12)], "l", "x", origem=E.ATACADO)
    ok("origem provável: só atacado em estoque → Atacado; com varejo, ou vazio → Varejo",
       origem_provavel(_cal, _mv_cal) == "Atacado" and origem_provavel(_cal, []) == "Varejo"
       and origem_provavel(_cal, _mv_cal + E.linhas_de_entrada([(_cal[0], 1)], "l", "x")) == "Varejo")
    _pf_cal = _pf_ed(_cal, "_pn")
    _res_cal = {}
    for _org in ("Atacado", "Varejo"):
        _db_c = {"p": [dict(x) for x in _cal], "m": list(_mv_cal), "c": []}
        _av_c = []
        _orig_c = (E.carregar_agora, E.carregar, E.gravar_produtos, E.gravar_movimentos, _avisar,
                   st.session_state)
        try:
            E.carregar_agora = E.carregar = lambda: (_db_c["p"], _db_c["m"], _db_c["c"])
            E.gravar_produtos = lambda l: _db_c["p"].extend(l)
            E.gravar_movimentos = lambda l: _db_c["m"].extend(l); E.enfileirar_movimentos = E.gravar_movimentos
            globals()["_avisar"] = lambda msg, erro=False: _av_c.append((msg, erro))
            st.session_state = {"est_nova_var": True, "est_var_n": 1, "est_var_k": 0,
                                _pf_cal + "painel": True, "est_var_origem": _org,
                                "est_var_nome_0_0": "INFANTIL TAMANHO G", "est_var_qtd_0_0": 1}
            _salvar_produto(_cal, "leo", "_pn")
        finally:
            (E.carregar_agora, E.carregar, E.gravar_produtos, E.gravar_movimentos) = _orig_c[:4]
            E.enfileirar_movimentos = _ENF_REAL
            globals()["_avisar"] = _orig_c[4]
            st.session_state = _orig_c[5]
        _res_cal[_org] = (_av_c, [m for m in _db_c["m"] if m not in _mv_cal])
    _ok_at = (not any(e for _m, e in _res_cal["Atacado"][0]) and len(_res_cal["Atacado"][1]) == 1
              and _res_cal["Atacado"][1][0]["origem"] == E.ATACADO
              and _res_cal["Atacado"][1][0]["custo_unit"] == "3.75")
    _ok_vr = (not _res_cal["Varejo"][1] and _res_cal["Varejo"][0]
              and "sem preço no varejo" in _res_cal["Varejo"][0][-1][0])
    ok("variação nova no Estoque cadastrado: Atacado grava como atacado; Varejo sem SKU de varejo trava",
       _ok_at and _ok_vr)
    if not (_ok_at and _ok_vr):
        print("      ", str(_res_cal)[:400])
    _src_pn = _insp.getsource(_painel)
    _src_vp = _insp.getsource(_variacoes_do_painel)
    ok("Estoque cadastrado: a linha escolhida mostra ✕ e ➕ Nova variação",
       "_variacoes_do_painel(variacoes, saldo, quem, pf)" in _insp.getsource(_editar_produto)
       and '_nova_variacao(variacoes, quem, sufixo_ed="_pn", botoes=False, origem_propria=True)' in _src_vp
       and "on_click=_excluir_variacao" in _src_vp and '"ativo": "0"' in _insp.getsource(_excluir_variacao))

    # FORNECEDOR (dono, 17/11): o NOME de quem vende, ao lado do código dele.
    # Pela CADEIA: o mesmo `linhas_de_produto` que o cadastro chama, com o
    # pior nome (símbolo, acento, espaço duplo) e depois a tela que lê.
    _fz = E.linhas_de_produto("7908045165056", "TRES-B131", "Porta 2 Relógio + Jóias", 31.5,
                              [("", "")], "leo", "x", fornecedor="  Três  Irmãos (SP) + Cia ")
    ok("fornecedor: gravado pelo cadastro, com espaço limpo, numa coluna da aba",
       "fornecedor" in E.COL_PRODUTOS and _fz[0]["fornecedor"] == "Três Irmãos (SP) + Cia")
    _ffe = ficha_entrada_html(_fz, {}, "7908045165056")
    ok("fornecedor: a ficha da entrada mostra o NOME e o código separado",
       "Fornecedor <b" in _ffe and "Três Irmãos (SP) + Cia" in _ffe and "Cód. fornecedor" in _ffe
       and "TRES-B131" in _ffe)
    ok("fornecedor: a busca acha pelo nome dele, sem acento e com símbolo",
       [p["id"] for p in buscar_produtos(_fz, "tres irmaos (sp) +")] == [_fz[0]["id"]]
       and len(tabela_produtos([{"produto": _fz[0]}], "irmãos (sp) + cia")) == 1)
    _sc, _se, _sv = (_insp.getsource(x) for x in (_cadastro, _editar_produto, _salvar_produto))
    _se += _insp.getsource(_edicao_pendente)
    ok("fornecedor: cadastro, edição e nova variação levam o campo até a gravação",
       '"Fornecedor"' in _sc and "fornecedor=fornecedor" in _sc
       and '"Fornecedor"' in _se and '"fornecedor": " ".join(str(dig["fornecedor"]).split())' in _se
       and 'fornecedor=base.get("fornecedor"' in _sv)

    # A FOTO QUE «NÃO SALVOU» (dono, 17/11). O aviso do Drive ia para
    # st.warning e o st.rerun() logo depois o apagava: sobrava «✓ salvo».
    class _Up:
        def getvalue(self):
            return b"x"
    _real_sf = E.salvar_foto
    try:
        E.salvar_foto = lambda d, n: ("", "o Drive recusou (cota)")
        _f1 = foto_da_tela(_Up(), "1")
        E.salvar_foto = lambda d, n: ("F1", "a foto foi gravada, mas o Drive não deixou ela pública")
        _f2 = foto_da_tela(_Up(), "1")
        E.salvar_foto = lambda d, n: ("F1", None)
        _f3 = foto_da_tela(_Up(), "1")
    finally:
        E.salvar_foto = _real_sf
    ok("foto: recusada, gravada sem ser pública, e boa — cada uma diz o que houve",
       _f1 == ("", "⚠ A FOTO NÃO FOI SALVA: o Drive recusou (cota)") and _f2[0] == "F1"
       and _f2[1].startswith("⚠ FOTO:") and _f3 == ("F1", "") and foto_da_tela(None, "1") == ("", ""))
    ok("foto: o aviso entra na mensagem que sobrevive ao rerun, em vermelho",
       _com_foto("✓ Produto atualizado.", _f1[1]) == ("✓ Produto atualizado. · " + _f1[1], True)
       and _com_foto("✓ ok", "") == ("✓ ok", False))
    # Todo campo de foto do estoque passa por foto_da_tela, e quem chama põe
    # o aviso em _com_foto — os cinco irmãos, não só a edição (Forma 1).
    import ast as _ast_ft
    _arv_ft = _ast_ft.parse(open(__file__, encoding="utf-8").read())
    _fun_ft = {n.name: _ast_ft.unparse(n) for n in _arv_ft.body if isinstance(n, _ast_ft.FunctionDef)}
    _sf = [k for k, v in _fun_ft.items() if "E.salvar_foto(" in v]
    _usa = [k for k, v in _fun_ft.items() if "foto_da_tela(" in v and k != "foto_da_tela"]
    _sem = [k for k in _usa if "_com_foto(" not in _fun_ft[k]
            and not (k == "_gravar_baixa" and "_com_foto(" in _fun_ft["_ficha_baixa"]
                                                        and "_gravar_baixa(" in _fun_ft["_ficha_baixa"])]
    _warn = [k for k in _usa if "st.warning(" in _fun_ft[k] and "foto" in _fun_ft[k].split("st.warning(")[1][:60]]
    # O aviso não pode ser trocado no caminho: todo `af` nasce do Drive.
    _af_ruim = [n.name for n in _arv_ft.body if isinstance(n, _ast_ft.FunctionDef)
                for x in _ast_ft.walk(n) if isinstance(x, (_ast_ft.Assign, _ast_ft.AugAssign))
                and "af" in _ast_ft.unparse(x.targets[0] if isinstance(x, _ast_ft.Assign) else x.target)
                .replace(" ", "").split(",")
                and not (isinstance(x.value, _ast_ft.Call)
                         and _ast_ft.unparse(x.value.func) in ("foto_da_tela", "_gravar_baixa"))]
    ok(f"foto: só foto_da_tela chama o Drive, e os {len(_usa)} campos avisam pela mensagem "
       f"({_sem}, {_warn}, {_af_ruim})",
       _sf == ["foto_da_tela"] and len(_usa) == 5 and not _sem and not _warn and not _af_ruim)

    # O PRODUTO ESCOLHIDO NÃO SOME (dono, 17/11). Pela cadeia: as linhas
    # vêm de tabela_produtos, como na tela, antes e depois da variação nova.
    _pe = E.linhas_de_produto("5901234123457", "S2017", "Embaralhador automático", 42, [("", "")], "l", "x")
    _pb = E.linhas_de_produto("7891234567895", "MBLN-06", "Álbum + base", 18, [("", "")], "l", "x")
    _ln = lambda ps: tabela_produtos([{"produto": q, "valor": 0} for q in ps])
    _antes = _ln(_pe + _pb)
    # Agora a variação nova não muda a lista (uma linha por produto); quem
    # muda é um produto novo — e a ✕ de uma variação que abre a linha.
    _nova = E.linhas_de_produto("7890000000017", "CX", "Caixa nova", 42, [("", "")], "l", "x")
    _depois = _ln(_pe + _pb + _nova)
    _i = [l["produto"]["id"] for l in _antes].index(_pe[0]["id"])
    _esc1 = produto_escolhido(_antes, [_i], None, False)
    _esc2 = produto_escolhido(_depois, [], _esc1, False, "5901234123457")
    ok("produto escolhido: lista mudou (variação nova) e ele continua aberto, mesmo com a tabela desmarcada",
       _esc1 == _pe[0]["id"] and assinatura_da_lista(_antes) != assinatura_da_lista(_depois)
       and _esc2 == _pe[0]["id"])
    ok("produto escolhido: e continua no CLIQUE SEGUINTE (o + Nova variação que não abria)",
       produto_escolhido(_depois, [], _esc2, False, "5901234123457") == _pe[0]["id"])
    _ir = E.linhas_de_produto("5901234123457", "S2017", "Embaralhador automático", 42, [("Preto", "")], "l", "x")
    ok("produto escolhido: desmarcou fecha; a excluída deixa aberta a irmã",
       produto_escolhido(_antes, [], _esc1, True) is None
       and produto_escolhido(_ln(_pb + _ir), [], _esc1, False, "5901234123457") == _ir[0]["id"])
    _comvar = _ln(_pe + _pb + E.linhas_de_produto("5901234123457", "S2017", "Embaralhador automático", 42,
                                                  [("Preto", "")], "l", "x"))
    _foto = _ln([{**_pe[0], "foto_id": "F1"}] + _pb)
    ok("produto escolhido: variação nova ou foto nova na MESMA linha também trocam a tabela",
       [l["produto"]["id"] for l in _comvar] == [l["produto"]["id"] for l in _antes]
       and len({assinatura_da_lista(x) for x in (_antes, _comvar, _foto)}) == 3)
    _src_pn2 = _insp.getsource(_painel)
    ok("produto escolhido: a tabela troca de chave quando a lista muda",
       'key=f"est_tab_{sig}"' in _src_pn2 and "produto_escolhido(" in _src_pn2
       and 'desmarcou = ss.get("est_pn_sig") == sig and bool(ss.get("est_pn_sel")) and not sel' in _src_pn2)
    _src_nv = _insp.getsource(_nova_variacao)
    ok("nova variação: um campo de nome só, e Cancelar",
       "JÁ existe" not in _src_nv and "nome_antigo" not in _src_nv
       and "on_click=_fechar_nova_variacao" in _src_nv)

    # UMA LINHA POR PRODUTO (dono, 17/11). Pela cadeia: E.painel monta as
    # linhas por variação, como na tela, e tabela_produtos agrupa.
    import datetime as _dt_g
    _gv = E.linhas_de_produto("7908045165056", "APBL17018", "Jogo de Dardo Magnético 46cm", 75.68,
                              [("Creme", ""), ("Branco (P)", "")], "l", "10/11/2026 10:00")
    _gs = E.linhas_de_produto("7891234567895", "AP3012", "Álbum + base", 38.4, [("", "")], "l", "15/11/2026 10:00")
    _gm = (E.linhas_de_entrada([(_gv[0], 4), (_gv[1], 2), (_gs[0], 1)], "l", "15/11/2026 11:00")
           + E.linhas_de_entrada([(_gv[1], 3)], "l", "15/11/2026 11:00", origem=E.ATACADO))
    _gp = E.painel(_gv + _gs, _gm, _dt_g.date(2026, 11, 17))
    _gt = tabela_produtos(_gp["linhas"])
    _gd = next(g for g in _gt if g["n_var"] == 2)
    ok("lista: uma linha por produto, as variações somadas dentro dela",
       len(_gt) == 2 and [nome_da_linha(g) for g in _gt]
       == ["Álbum + Base", "Jogo de Dardo Magnético 46cm · 2 variações"]
       and _gd["fisico"] == 9 and _gd["varejo"] == 6 and _gd["atacado"] == 3
       and abs(_gd["valor"] - sum(l["valor"] for l in _gp["linhas"] if l["produto"]["ean"] == "7908045165056")) < 0.01
       and set(_gd["variacoes"]) == {_gv[0]["id"], _gv[1]["id"]} and _gd["dias"] == 7)
    _gb = tabela_produtos(_gp["linhas"], "branco (p)")
    ok("lista: a busca pelo nome da VARIAÇÃO acha o produto (uma linha só)",
       len(_gb) == 1 and _gb[0]["produto"]["ean"] == "7908045165056")
    _src_hist = _insp.getsource(_painel)
    ok("lista: o histórico do produto aberto é o de todas as variações",
       'm.get("produto_id") in _ids_pn' in _src_hist and '"Produto": nome_da_linha(l)' in _src_hist)

    # VÁRIAS VARIAÇÕES DE UMA VEZ (dono, 17/11), com o pior nome real.
    _bv, _be = blocos_de_variacao([("  Porta 2 Relógio + Jóias (P) ", 2, None), ("", None, None),
                                   ("Verde", 0, "foto")])
    ok("variações: os quadros preenchidos entram, o vazio é ignorado",
       _be == "" and _bv == [("Porta 2 Relógio + Jóias (P)", 2, None), ("Verde", 0, "foto")])
    ok("variações: sem nome com peça, nome repetido e nada escrito são recusados",
       blocos_de_variacao([("", 3, None)])[1] == "Variação 1: falta o nome."
       and "duas vezes" in blocos_de_variacao([("Verde", 0, None), ("verde", 1, None)])[1]
       and blocos_de_variacao([("", None, None)])[1] == "Escreva o nome da variação.")
    import ast as _ast_nv
    _src_nv2 = _ast_nv.unparse(_ast_nv.parse(_insp.getsource(_nova_variacao)))   # sem comentário
    ok("variações: «➕ Mais uma variação» no quadro, sem st.form, salvar por callback",
       "on_click=_mais_um_quadro_de_variacao" in _src_nv2 and "st.form" not in _src_nv2
       and "on_click=_salvar_produto" in _src_nv2 and "st.rerun" not in _src_nv2)

    # UM SALVAR PARA TUDO (dono, 17/11: «coloquei a foto do produto e das
    # variações, só salvou o da variação»).
    _ini = _iniciais_ed({**prods[0], "sku": "MS-3500", "fornecedor": "Três Irmãos"})
    ok("salvar tudo: sem mudança o produto não é regravado; nome, SKU ou foto mudados são",
       not edicao_mudou(_ini, dict(_ini), False)
       and not edicao_mudou(_ini, {**_ini, "nome": " " + _ini["nome"] + " "}, False)
       and edicao_mudou(_ini, {**_ini, "nome": "Outro"}, False)
       and edicao_mudou(_ini, {**_ini, "sku": "MS-9"}, False) and edicao_mudou(_ini, dict(_ini), True))
    ok("salvar tudo: o «Salvar» do editar e o das variações são o MESMO, e ele lê os dois quadros",
       "on_click=_salvar_produto" in _insp.getsource(_editar_produto)
       and "on_click=_salvar_produto" in _insp.getsource(_nova_variacao)
       and "_edicao_pendente(variacoes, sufixo)" in _insp.getsource(_salvar_produto)
       and "blocos_de_variacao(lidos)" in _insp.getsource(_salvar_produto))

    # COM VARIAÇÃO, O ESTOQUE É SÓ O DELAS (dono, 17/11): o caso da tela —
    # «Jogo de Dardo 34cm» com 10, Marrom 9 e Verde 1 somavam 20.
    _jd = E.linhas_de_produto("7908045100001", "AP3017", "Jogo de Dardo Magnético 34cm", 46.32,
                              [("", "")], "l", "x", custo_atacado="46.32")
    _jv = E.linhas_de_produto("7908045100001", "AP3017", "Jogo de Dardo Magnético 34cm", 46.32,
                              [("Marrom", ""), ("Verde", "")], "l", "x")
    _jm = (E.linhas_de_entrada([(_jd[0], 7)], "l", "x") + E.linhas_de_entrada([(_jd[0], 3)], "l", "x", origem=E.ATACADO)
           + E.linhas_de_entrada([(_jd[0], 2)], "l", "x", local=list(E.FULLS)[0])
           + E.linhas_de_entrada([(_jv[0], 9), (_jv[1], 1)], "l", "x"))
    _jz = E.linhas_de_zerar(_jd[0], _jm, "l", "x", "zerado")
    _js = E.saldos(_jm + _jz)
    ok("zerar: o produto sem nome vai a zero no físico E no Full, origem a origem; as variações ficam",
       sum(q for (pid, _l), q in _js.items() if pid == _jd[0]["id"]) == 0
       and _js.get((_jv[0]["id"], E.FISICO)) == 9 and _js.get((_jv[1]["id"], E.FISICO)) == 1
       and len(_jz) == 3 and all(m["obs"] == "zerado" for m in _jz))
    ok("zerar: o produto sem nome só é «pai» quando é UM, e ao lado de variações com nome",
       pai_sem_nome(_jd + _jv) == _jd[0] and pai_sem_nome(_jd) == _jd[0] and pai_sem_nome(_jv) is None
       and pai_sem_nome(_jd + [{**_jd[0], "id": "X"}] + _jv) is None)
    ok("zerar: salvar variação nova zera o pai, e o Estoque cadastrado oferece o clique para o antigo",
       "_zerar_pai(pai, quem)" in _insp.getsource(_salvar_produto)
       and "on_click=_zerar_pai_agora" in _insp.getsource(_variacoes_do_painel)
       and 'E.atualizar_produtos({pai["id"]: {"ativo": "0"}})' in _insp.getsource(_zerar_pai)
       and "E.kits_com(codigos, pai[\"id\"])" in _insp.getsource(_zerar_pai))

    # ✎ DA VARIAÇÃO e CANCELAR (dono, 17/11).
    _orig_ss2 = st.session_state
    try:
        st.session_state = {"est_ed_1_pn_nome": "x", "est_ed_1_pn_k": 3, "est_ed_1_pn_foto_3": "F", "outra": 1}
        _cancelar_edicao("est_ed_1_pn_")
        _cx = dict(st.session_state)
    finally:
        st.session_state = _orig_ss2
    ok("cancelar edição: o digitado sai e a foto nasce vazia (rodada nova)",
       _cx == {"outra": 1, "est_ed_1_pn_k": 4, "est_var_n": 1, "est_var_k": 1})
    _src_vp2 = _insp.getsource(_variacoes_do_painel)
    ok("variação: no MESMO quadro, cada uma com nome, quantidade e foto; um Salvar tudo e Cancelar",
       "key=_ch_vn(pf, v[\"id\"])" in _src_vp2 and "key=_ch_vq(pf, v[\"id\"])" in _src_vp2
       and "key=_ch_vf(pf, v[\"id\"])" in _src_vp2
       and "on_click=_salvar_produto" in _insp.getsource(_editar_produto)
       and "on_click=_cancelar_edicao" in _insp.getsource(_editar_produto))
    # As edições das variações e a quantidade, pela cadeia (linhas_de_produto
    # → linhas_de_entrada → saldos → linhas_de_ajuste).
    _qv = E.linhas_de_produto("7908045100001", "AP3017", "Jogo", 46, [("Marrom", ""), ("Verde", "")], "l", "x")
    _qm = E.linhas_de_entrada([(_qv[0], 9), (_qv[1], 1)], "l", "x")
    _qs = E.saldos(_qm)
    _qa = ajustes_de_quantidade(_qv, {_qv[0]["id"]: 8, _qv[1]["id"]: 1}, {}, E.saldos_por_origem(_qm))
    _qz = E.linhas_de_ajuste_origem(_qa, "l", "x", "aj")
    ok("quantidade: o digitado vira ajuste da diferença, e o saldo fica no digitado",
       [(v["id"], o, d) for v, o, d in _qa] == [(_qv[0]["id"], E.VAREJO, -1)]
       and E.saldos(_qm + _qz).get((_qv[0]["id"], E.FISICO)) == 8)
    # DOIS CAMPOS (dono, 26/11): Marrom 9 varejo → 7 varejo + 2 atacado.
    _qa2 = ajustes_de_quantidade(_qv, {_qv[0]["id"]: 7, _qv[1]["id"]: 1}, {_qv[0]["id"]: 2, _qv[1]["id"]: 0},
                                 E.saldos_por_origem(_qm))
    _qo = E.saldos_por_origem(_qm + E.linhas_de_ajuste_origem(_qa2, "l", "x", "aj"))
    ok("quantidade: varejo e atacado, cada campo na sua origem (9 varejo → 7 varejo + 2 atacado)",
       _qo[(_qv[0]["id"], E.FISICO, E.VAREJO)] == 7 and _qo[(_qv[0]["id"], E.FISICO, E.ATACADO)] == 2
       and _qo[(_qv[1]["id"], E.FISICO, E.VAREJO)] == 1 and len(_qa2) == 2
       and "key=_ch_vqa(pf, v[\"id\"])" in _src_vp2)
    # O FULL DE CADA CONTA (dono, 09/12), pela cadeia: Marrom 9 no físico →
    # 4 enviadas ao Full ML1 (linhas_de_saida) → digita ML1 1 e Shopee 1 3.
    _fm = _qm + E.linhas_de_saida([(_qv[0], 4)], E.ENVIO_FULL, "l", "x", full="full_ml1", movs=_qm)
    _fs = E.saldos(_fm)
    _fa = ajustes_de_full(_qv, {(_qv[0]["id"], "full_ml1"): 1, (_qv[0]["id"], "full_shopee1"): 3,
                                (_qv[1]["id"], "full_ml1"): 0}, _fs)
    _fz = E.linhas_de_ajuste_full(_fa, "l", "x", "aj", movs=_fm)
    _fd = E.saldos(_fm + _fz)
    _src_vp3 = _insp.getsource(_variacoes_do_painel)
    ok("Full: um campo por conta; o digitado vira ajuste NAQUELE Full e o físico não mexe",
       _fs.get((_qv[0]["id"], "full_ml1")) == 4
       and sorted((loc, d) for _v, loc, d in _fa) == [("full_ml1", -3), ("full_shopee1", 3)]
       and _fd.get((_qv[0]["id"], "full_ml1")) == 1 and _fd.get((_qv[0]["id"], "full_shopee1")) == 3
       and _fd.get((_qv[0]["id"], E.FISICO)) == _fs.get((_qv[0]["id"], E.FISICO)) == 5
       and all(m["tipo"] == E.AJUSTE_CONTAGEM and E.eh_full(m["local"]) for m in _fz)
       and "key=_ch_vfull(pf, v[\"id\"], loc)" in _src_vp3
       and "ajustes_full" in _insp.getsource(_salvar_produto))
    _em, _ef, _ee = edicoes_de_variacao(_qv, {_qv[0]["id"]: " Amarelo  e Verde ", _qv[1]["id"]: "Verde"},
                                        {_qv[1]["id"]: "F"})
    ok("variações: nome mudado e foto entram; vazio e repetido são recusados",
       _em == {_qv[0]["id"]: {"variacao": "Amarelo e Verde"}} and [v["id"] for v, _f in _ef] == [_qv[1]["id"]]
       and _ee == "" and edicoes_de_variacao(_qv, {_qv[0]["id"]: ""}, {})[2] != ""
       and edicoes_de_variacao(_qv, {_qv[0]["id"]: "verde"}, {})[2] != "")

    # FORNECEDOR EM MASSA (dono, 17/11): um rótulo por produto, e o nome
    # vai para TODAS as variações dele. Pela cadeia: linhas_de_produto.
    _fm = (E.linhas_de_produto("7908045100001", "AP3017", "Jogo de Dardo 34cm", 46, [("Marrom", ""), ("Verde", "")],
                               "l", "x")
           + E.linhas_de_produto("7891234567895", "PR-2", "Porta 2 Relógio + Jóias", 10, [("", "")], "l", "x",
                                 fornecedor="Três Irmãos"))
    _fo = opcoes_fornecedor_em_massa(_fm)
    _fr = list(_fo)
    _fmud, _ferr = mudancas_fornecedor(_fo, [_fr[0]], "  Wang  (SP) + Cia ")
    ok("fornecedor em massa: um por produto, e grava em todas as variações dele",
       len(_fo) == 2 and _fr[0].startswith("Jogo de Dardo 34cm") and "sem fornecedor" in _fr[0]
       and "Três Irmãos" in _fr[1] and _ferr == ""
       and _fmud == {_fm[0]["id"]: {"fornecedor": "Wang (SP) + Cia"}, _fm[1]["id"]: {"fornecedor": "Wang (SP) + Cia"}})
    ok("fornecedor em massa: sem produto ou sem nome não grava",
       mudancas_fornecedor(_fo, [], "X")[1] != "" and mudancas_fornecedor(_fo, _fr, "  ")[1] != "")
    _gm2 = tabela_produtos([{"produto": q, "valor": 0} for q in _fm])
    _om = opcoes_das_marcadas(_gm2)
    ok("fornecedor em massa: as linhas MARCADAS levam todas as variações de cada produto",
       len(_om) == 2 and sorted(sum(_om.values(), [])) == sorted(q["id"] for q in _fm)
       and len(mudancas_fornecedor(_om, list(_om), "Wang")[0]) == 3)
    ok("fornecedor em massa: caixinhas na lista (várias), e salva por callback",
       'selection_mode="multi-row"' in _insp.getsource(_painel)
       and "_fornecedor_em_massa(marcadas)" in _insp.getsource(_painel)
       and "on_click=_salvar_fornecedor_em_massa" in _insp.getsource(_fornecedor_em_massa))

    ok("foto de capa: a lista e a ficha mostram a do produto; sem ela, a da variação",
       E.foto_principal({"foto_id": "V", "foto_produto": "P"}) == "P" and E.foto_principal({"foto_id": "V"}) == "V"
       and "FCAPA" in ficha_entrada_html([{**prods[0], "foto_id": "V", "foto_produto": "FCAPA"}], {}, "1")
       and 'E.foto_principal(l["produto"])' in _insp.getsource(_painel))

    _srcc = _insp.getsource(_painel) + _insp.getsource(_editar_produto)
    ok("código de barras: coluna própria na lista e à vista no quadro, com etiqueta (17/11)",
       '"Código de barras": E.limpar_codigo(l["produto"].get("ean"))' in _srcc
       and "Código de barras **" in _srcc and "_etiqueta(_cod" in _srcc)

    # ✎ EDITAR O KIT INTEIRO (dono, 17/11): nome, foto e itens.
    ok("kit: quantidade muda, 0 tira, item novo soma; kit vazio é recusado",
       receita_editada({"A": 2, "B": 1}, {"A": 3, "B": 0}, "C", 4) == ({"A": 3, "C": 4}, "")
       and receita_editada({"A": 2}, {"A": 2}, "A", 1) == ({"A": 3}, "")
       and receita_editada({"A": 2}, {"A": 0})[1] != "")
    _sk = _insp.getsource(_editar_kit)
    ok("kit: o ✎ editar tem nome, FOTO, itens, Salvar e Cancelar",
       '"Foto do kit"' in _sk and "on_click=_salvar_kit" in _sk and "on_click=_fechar_ed_kit" in _sk
       and '"Pôr mais um item"' in _sk and "_editar_kit(k, por_id, prods)" in _insp.getsource(_kits_cadastrados))
    # A cadeia real: `lidas` como a tela monta, passada por variacoes_do_cadastro.
    _lid = [("Porta 2 Relógio + Jóias", 1, 0), ("", None, None), ("  MARROM ", 0, 29), ("preto (P)", 2, 0)]
    _vok, _ev = variacoes_do_cadastro(_lid, True)
    _anx = {_ch_vfoto(0): "foto-porta", _ch_vfoto(2): "foto-marrom", _ch_vfoto(3): "foto-preto"}
    ok("cadastro: a foto de cada variação vai para a variação dela, a 1ª inclusive, mesmo com linha vazia no meio",
       _ev is None and fotos_das_variacoes(_lid, _vok, _anx.get) == ["foto-porta", "foto-marrom", "foto-preto"])
    ok("cadastro: foto numa variação sem nome é recusada, não some em silêncio",
       foto_sem_nome([("A", 1, 0), ("", None, None)], {_ch_vfoto(1): "x"}.get)
       == "A variação 2 tem foto e não tem nome."
       and foto_sem_nome(_lid, _anx.get) is None)
    ok("cadastro: o anexo da variação é apagado com a ficha", _ch_vfoto(3).startswith("est_cad_v"))
    import inspect as _insp_c
    _src_c = _insp_c.getsource(_cadastro)
    _src_ed = _insp_c.getsource(_editar_produto)
    _src_sv = _insp_c.getsource(_salvar_produto)
    _src_fv = _insp_c.getsource(_fotos_por_variacao_ed)
    ok("editar da Entrada: produto com variações mostra a capa e a foto de CADA variação, e o Salvar grava as duas",
       "elif len(variacoes) > 1:" in _src_ed and "_fotos_por_variacao_ed(variacoes, pf)" in _src_ed
       and "_ch_vf(pf, v[\"id\"])" in _src_fv and "_ch_foto_ed(pf)" in _src_fv
       and "por_var = painel or len(variacoes) > 1" in _src_sv and "if foto_id and por_var:" in _src_sv
       and "Trocar a foto de" not in _src_ed)
    ok("cadastro: com variações, a foto do quadro é a CAPA (foto_produto), não a da 1ª variação (dono, 23/11)",
       'r["foto_produto"] = foto_id' in _src_c and "if tem_var and foto_id:" in _src_c
       and E.foto_principal({"foto_id": "foto-porta", "foto_produto": "CAPA"}) == "CAPA")
    ok("kit: o recém-criado tem ✎ editar ao lado da etiqueta, e abre o editor dele (dono, 23/11)",
       "on_click=_abrir_ed_kit, args=(nova[0],)" in _insp.getsource(_criar_kit))

    # ── 15/12: SKU pelo custo, Inventário corrigindo na hora, aba SKU ──────
    # PELA CADEIA: a tabela sai do leitor real (E.tabela_de_sku) com os tipos
    # do .xlsx, e os callbacks são os que os botões chamam.
    _tb_ch = E.tabela_de_sku(["DATA", "SKU", "PRODUTO", "QUANTIDADE", "CUSTO"], [
        {"SKU": "MS-1980", "PRODUTO": "ABACAXI COM STRASS UNIDADE", "QUANTIDADE": 1.0, "CUSTO": 19.8},
        {"SKU": "MS-3960", "PRODUTO": "ABACAXI PAR", "QUANTIDADE": 2.0, "CUSTO": 39.6}])
    _sk_db, _orig_ck = [], (E.tabela_de_sku_da_planilha, getattr(E, "skus"), E.gravar_sku, st.session_state)
    try:
        E.tabela_de_sku_da_planilha = lambda: (_tb_ch, "")
        E.skus = lambda: list(_sk_db)
        E.gravar_sku = lambda l: _sk_db.append(l) or 1
        st.session_state = {"est_quem": "myrella", "est_cad_cs_custo": "19,80"}
        _consultar_sku("est_cad_")
        _ck_sem_lado = st.session_state["est_cad_cs_resp"]["tipo"] == "erro" and not st.session_state.get("est_cad_sku")
        st.session_state["est_cad_cs_lado"] = "Varejo"
        _consultar_sku("est_cad_")
        _ck_achou = (st.session_state.get("est_cad_sku"), st.session_state.get("est_cad_custo"))
        st.session_state.update({"est_cad_cs_lado": "Atacado", "est_cad_cs_custo": "39,60"})
        _consultar_sku("est_cad_")
        _ck_pac = resposta_sku(st.session_state["est_cad_cs_resp"])
        _criar_sku("est_cad_", "est_cad_nome")
        _ck_sem_nome = (not _sk_db and "nome do produto" in st.session_state["est_cad_cs_resp"].get("msg_nome", ""))
        st.session_state["est_cad_nome"] = "Porta 2 Relógio + Jóias"
        _criar_sku("est_cad_", "est_cad_nome")
        _ck_criou = (len(_sk_db) == 1 and _sk_db[0]["sku"] == "MS-03960" and _sk_db[0]["custo_atacado"] == "39,60"
                     and _sk_db[0]["produto"] == "Porta 2 Relógio + Jóias" and _sk_db[0]["criado_por"] == "myrella"
                     and st.session_state.get("est_cad_sku_at") == "MS-03960")
        _consultar_sku("est_cad_")          # o criado é achado na consulta seguinte
        _ck_depois = st.session_state["est_cad_cs_resp"]["tipo"] == "achou"
    finally:
        E.tabela_de_sku_da_planilha, E.skus, E.gravar_sku, st.session_state = _orig_ck
    ok("consulta SKU: sem lado não consulta; R$ 19,80 preenche MS-1980 no varejo",
       _ck_sem_lado and _ck_achou == ("MS-1980", "19,80"))
    ok("consulta SKU: R$ 39,60 é pacote (vermelho) e oferece MS-03960",
       _ck_pac == ("erro", "MS-3960 é de pacote (2 un)", "MS-03960"))
    ok("criar SKU: sem nome pede o nome e não grava; com nome grava na aba do Studio e preenche o atacado",
       _ck_sem_nome and _ck_criou and _ck_depois)
    ok("o bloco de consulta mora em _campos_sku (um bloco só, nada de cópia por tela)",
       "_consulta_sku(" in _insp.getsource(_campos_sku)
       and all("_consulta_sku(" not in _insp.getsource(f) for f in (_cadastro, _editar_produto, _tela_contar)))
    _css_v = css_lado_sku("est_cad_", "Varejo", {"Varejo": ("est_cad_qv",), "Atacado": ("est_cad_qa",)})
    ok("verde só no lado clicado: nada antes; Varejo pinta SKU, custo e qtd do varejo, e não o atacado",
       css_lado_sku("est_cad_", None, {}) == "<style></style>"
       and all(f".st-key-{k} " in _css_v for k in ("est_cad_sku", "est_cad_custo", "est_cad_qv"))
       and not any(f".st-key-{k} " in _css_v for k in ("est_cad_sku_at", "est_cad_custo_at", "est_cad_qa")))
    _lin_sk = [{"sku": "MS-1980", "produto": "Abacaxi"},
               {"sku": "ms-000076", "produto": "Porta 2 Relógio + Jóias", "qtd": "1"}]
    ok("aba SKU: a busca acha o nome REAL com + (texto, não padrão), sem caixa/acento/espaço duplo",
       [r["SKU"] for r in filtrar_skus(_lin_sk, "porta 2  relogio + JOIAS")] == ["MS-000076"]
       and len(filtrar_skus(_lin_sk, "")) == 2 and filtrar_skus(_lin_sk, "(")== [])
    # INVENTÁRIO pela cadeia: bipe → CONFIRMAR grava o ajuste e o registro.
    _pinv = E.linhas_de_produto("5901234123457", "PR2", "Porta 2 Relógio + Jóias", 42, [("", "")], "t", "x",
                                sku="MS-4200")
    _patac = E.linhas_de_produto("2000000001616", "", "Calcinha Unitária", 3.75, [("", "")], "t", "x",
                                 sku_atacado="MS-375", custo_atacado=3.75)
    _minv = (E.linhas_de_entrada([(_pinv[0], 10)], "t", "x")
             + E.linhas_de_entrada([(_pinv[0], 4)], "t", "x", origem=E.ATACADO)
             + E.linhas_de_entrada([(_patac[0], 6)], "t", "x", origem=E.ATACADO))
    _gm, _gc, _avi = [], [], []
    _orig_inv = (E.carregar, E.carregar_agora, E.gravar_movimentos, E.enfileirar_contado, _avisar, st.session_state)
    try:
        E.carregar = E.carregar_agora = lambda: (_pinv + _patac, _minv + _gm, [])
        E.gravar_movimentos = lambda l: _gm.extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        E.enfileirar_contado = lambda c, pid, q, onde, quem, w: _gc.append((c, pid, q, onde, quem))
        globals()["_avisar"] = lambda m, e=False: _avi.append((m, e))
        st.session_state = {"est_quem": "myrella", "est_ct_onde": "Prateleira  B"}
        for _ in range(3):
            _contar(_pinv[0]["id"])
        _iv_q = (st.session_state["est_ct_q"], st.session_state["est_ct_qa"])
        _contar(_patac[0]["id"])            # bipou outro: o anterior é confirmado
        _iv_at = (st.session_state["est_ct_q"], st.session_state["est_ct_qa"])
    finally:
        (E.carregar, E.carregar_agora, E.gravar_movimentos, E.enfileirar_contado, _, st.session_state) = _orig_inv
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _orig_inv[4]
    _so_iv = E.saldos_por_origem(_minv + _gm)
    ok("inventário: 3 bipes contam 3 no varejo; o atacado nasce com o do sistema (4) e não muda",
       _iv_q == (3, 4))
    ok("inventário: o confirmado VIRA o físico na hora (varejo 10 → 3, atacado 4), com quem e onde",
       _so_iv[(_pinv[0]["id"], E.FISICO, E.VAREJO)] == 3 and _so_iv[(_pinv[0]["id"], E.FISICO, E.ATACADO)] == 4
       and all(m["quem"] == "myrella" and m["obs"] == "inventário · Prateleira B" for m in _gm)
       and _gc == [(E.INVENTARIO, _pinv[0]["id"], 7, "Prateleira B", "myrella")]
       and not _avi[0][1] and "varejo 10 → 3" in _avi[0][0])
    ok("inventário: produto SÓ de atacado conta o bipe no atacado (o varejo sem preço não ganha peça)",
       _iv_at == (0, 1))
    ok("inventário: Enter confirma (form) e o editor do Estoque cadastrado vem com sufixo próprio",
       'st.form("est_ct_form"' in _insp.getsource(_tela_contar)
       and 'sufixo="_inv"' in _insp.getsource(_tela_contar) and "saldo=" in _insp.getsource(_tela_contar))
    ok("entrada: «Esta compra é» sem nada marcado, e o confirmar sem escolher não grava",
       'default="Varejo", key="est_origem_entra"' not in _insp.getsource(_ficha_principal)
       and "origem_escolhida()" in _insp.getsource(_confirmar_entrada)
       and "est_origem_entra" in _insp.getsource(_limpar_ficha))
    # FÍSICO NEGATIVO NO INVENTÁRIO (Subida, 15/12, log do Railway 13:42:
    # «The value -2 is less than the min_value 0»). Pela cadeia, com o dado
    # real: produto SÓ de atacado, vendido sem peça no varejo (-2).
    _png = E.linhas_de_produto("5901234123457", "PR2", "Porta 2 Relógio + Jóias", 30, [("", "")], "t", "x",
                               sku_atacado="MS-3000", custo_atacado=30)
    _mng = E.linhas_de_entrada([(_png[0], 5)], "t", "x", origem=E.ATACADO)
    _mng += E.linhas_de_saida([(_png[0], 7)], E.VENDA, "t", "x", movs=_mng)
    _gmn, _avn = [], []
    _orig_ng = (E.carregar, E.carregar_agora, E.gravar_movimentos, E.enfileirar_contado, _avisar, st.session_state)
    try:
        E.carregar = E.carregar_agora = lambda: (_png, _mng + _gmn, [])
        E.gravar_movimentos = lambda l: _gmn.extend(l); E.enfileirar_movimentos = E.gravar_movimentos
        E.enfileirar_contado = lambda *a: None
        globals()["_avisar"] = lambda m, e=False: _avn.append((m, e))
        st.session_state = {"est_quem": "myrella", "est_ct_onde": "Prateleira B"}
        _contar(_png[0]["id"])
        _ng_ini = (st.session_state["est_ct_q"], st.session_state["est_ct_qa"])
        _gravar_contado()
        _so_ng = E.saldos_por_origem(_mng + _gmn)
        _ng_ok = (_so_ng[(_png[0]["id"], E.FISICO, E.VAREJO)], _so_ng[(_png[0]["id"], E.FISICO, E.ATACADO)])
        st.session_state.update({"est_ct": {"pid": _png[0]["id"], "lado": E.ATACADO},
                                 "est_ct_q": -1, "est_ct_qa": 3})
        _n_antes = len(_gmn)
        _gravar_contado()
        _ng_barrou = len(_gmn) == _n_antes and _avn[-1][1] and "não pode ser negativo" in _avn[-1][0]
    finally:
        (E.carregar, E.carregar_agora, E.gravar_movimentos, E.enfileirar_contado, _, st.session_state) = _orig_ng
        E.enfileirar_movimentos = _ENF_REAL
        globals()["_avisar"] = _orig_ng[4]
    # O FECHAMENTO ESPERA A FILA (31/12): `_ajustar` com um lançamento
    # ainda na fila não grava nada; com a fila vazia, fecha.
    _fech_g, _av_fe = [], []
    _o_fe = (E.fila_situacao, E.carregar, E.contagem, E.fechamento, E.gravar_movimentos,
             E.linhas_de_ajuste, E.fechar_contagem, globals()["_avisar"])
    try:
        E.carregar = lambda: ([], [], [])
        E.contagem = lambda: ([], [])
        E.fechamento = lambda *a: {"diferenca": 0, "bateu": 0}
        E.linhas_de_ajuste = lambda *a, **k: []
        E.gravar_movimentos = lambda l: _fech_g.append("mov")
        E.fechar_contagem = lambda *a: _fech_g.append("fechou")
        globals()["_avisar"] = lambda m, e=False: _av_fe.append((m, e))
        E.fila_situacao = lambda: {"bipes": 2, "erro": "", "espera_s": 0}
        _ajustar("C1", "leo")
        _fe_com_fila = list(_fech_g)
        E.fila_situacao = lambda: {"bipes": 0, "erro": "", "espera_s": 0}
        _ajustar("C1", "leo")
    finally:
        (E.fila_situacao, E.carregar, E.contagem, E.fechamento, E.gravar_movimentos,
         E.linhas_de_ajuste, E.fechar_contagem, globals()["_avisar"]) = _o_fe
    ok(f"inventário: a contagem antiga NÃO fecha com lançamento na fila, e fecha com a fila vazia "
       f"({_fe_com_fila} → {_fech_g})",
       _fe_com_fila == [] and _av_fe[0][1] and _fech_g == ["mov", "fechou"])
    _src_ng = _insp.getsource(_tela_contar)
    ok("inventário com físico NEGATIVO: o lado não contado nasce -2, os campos aceitam, e ele fica -2",
       _ng_ini == (-2, 1) and _ng_ok == (-2, 1)
       and all("min_value" not in l for l in _src_ng.splitlines() if 'key="est_ct_q' in l))
    ok("inventário: negativo DIGITADO (diferente do sistema) é barrado e não grava", _ng_barrou)
    import datetime as _dtn
    ok("exportar: nome estoque_studio_AAAA-MM-DD_HHMM.xlsx",
       nome_do_excel(_dtn.datetime(2026, 12, 15, 9, 5)) == "estoque_studio_2026-12-15_0905.xlsx")
    ok("exportar: o .xlsx nasce SÓ no clique (on_click), nunca no desenho do Estoque cadastrado",
       "xlsx_do_estoque" not in _insp.getsource(_painel) + _insp.getsource(_baixar_estoque)
       and "on_click=_gerar_excel" in _insp.getsource(_baixar_estoque)
       and "_baixar_estoque()" in _insp.getsource(_painel))
    # O BIPE NÃO ESPERA A PLANILHA (Triagem, 25/12), PELA CADEIA: a barra
    # (`_ao_bipar`) → `_bipe_na_saida` → `_baixar` → a fila de verdade → o
    # gravador → `_cabecalho_gravavel`/append. Só a ABA é um duplo, que
    # conta as idas à rede e cai no meio, DEPOIS de o Google gravar.
    import tempfile as _tf_b, time as _tm_b, os as _os_b

    class _AbaRede:
        def __init__(self, cab):
            self.vals, self.col_count, self.idas, self.falhar = [list(cab)], len(cab), 0, []

        def row_values(self, i):
            self.idas += 1
            return list(self.vals[i - 1])

        def col_values(self, i):
            self.idas += 1
            return [r[i - 1] if len(r) >= i else "" for r in self.vals]

        def get_all_values(self):
            return [list(v) for v in self.vals]

        def append_rows(self, linhas, value_input_option="RAW"):
            self.idas += 1
            self.vals += [list(l) for l in linhas]
            if self.falhar and self.falhar.pop(0):
                raise TimeoutError("o Google gravou e a resposta não voltou")
    _pb = E.linhas_de_produto("2000000001456", "P07P1", "Carimbeiras (P) + Tinta?", 3.9, [("", "")], "l", "x",
                              sku="MS-390")
    _rm = _AbaRede(E.COL_MOV)
    _rm.vals += [[str(m.get(c, "")) for c in E.COL_MOV] for m in E.linhas_de_entrada([(_pb[0], 120)], "l", "x")]
    _rp = _AbaRede(E.COL_PRODUTOS)
    _rp.vals += [[str(p.get(c, "")) for c in E.COL_PRODUTOS] for p in _pb]
    _rede_b = {E.ABA_MOV: _rm, E.ABA_PRODUTOS: _rp, E.ABA_CODIGOS: _AbaRede(E.COL_CODIGOS)}
    _o_b = (E._aba, E.carregar, E.ARQUIVO_FILA, E.ESPERA_FILA_S, E.ESPERAS_REENVIO_FILA, _avisar, st.session_state)
    _av_b = []
    try:
        E._aba = lambda nome, colunas: _rede_b[nome]
        E.carregar = lambda: E._carregar_somado(E._carregar_lido())
        E.ARQUIVO_FILA = _os_b.path.join(_tf_b.mkdtemp(), "fila.json")
        E.ESPERA_FILA_S, E.ESPERAS_REENVIO_FILA = 0.5, (0.2,)
        E._FILA.clear()
        E._FILA_ESTADO.update(erro="", carregada=True)
        globals()["_avisar"] = lambda msg, erro=False: _av_b.append((msg, erro))
        st.session_state = {"est_dest": "🛒 Venda", "est_quem": "leo", "est_modo": "⬆ Saída"}
        _rm.falhar = [False, True]          # o 1º envio passa; o 2º cai depois de gravar
        _idas_bipe = 0                       # idas à rede DENTRO dos bipes
        for _i in range(10):
            st.session_state["est_bipe"] = "2000000001456"
            _idas0 = sum(a.idas for a in _rede_b.values())
            _ao_bipar()
            _idas_bipe += sum(a.idas for a in _rede_b.values()) - _idas0
            if _i == 4:
                _tm_b.sleep(1.0)            # o gravador manda os 5 primeiros no meio dos bipes
        _t0 = _tm_b.time()
        while (E.fila_situacao()["bipes"] or E._FILA_ESTADO["erro"]) and _tm_b.time() - _t0 < 8:
            _tm_b.sleep(0.02)
        _ids_b = [r[0] for r in _rm.vals[1:] if r[E.COL_MOV.index("tipo")] == E.VENDA]
        _saldo_b = E.saldos(E.carregar()[1]).get((_pb[0]["id"], E.FISICO))
    finally:
        (E._aba, E.carregar, E.ARQUIVO_FILA, E.ESPERA_FILA_S, E.ESPERAS_REENVIO_FILA) = _o_b[:5]
        globals()["_avisar"], st.session_state = _o_b[5], _o_b[6]
        E._FILA.clear()
        E._ANEXADAS.clear()
    ok("bipe na Saída pela cadeia: a barra volta SEM ida à rede (o próximo bipe não espera a planilha)",
       _idas_bipe == 0 and all(not e for _m, e in _av_b) and len(_av_b) == 10
       and all("Carimbeiras" in m for m, _e in _av_b))
    ok("10 bipes rápidos, rede caindo DEPOIS de gravar no meio: EXATAMENTE 10 saídas na planilha",
       len(_ids_b) == 10 and len(set(_ids_b)) == 10 and _saldo_b == 110)
    ok("aviso da fila: VERMELHO com erro (e diz quantos), «esperando» só depois de 5 s, nada no normal",
       aviso_da_fila({"bipes": 2, "erro": "", "espera_s": 6}) == ("⏳ 2 bipe(s) esperando a planilha responder…", False)
       and aviso_da_fila({"bipes": 2, "erro": "", "espera_s": 1}) is None
       and "run_every" not in _insp.getsource(_situacao_da_fila).split('"""')[-1]
       and aviso_da_fila({"bipes": 3, "erro": "HTTP 503"})[1]
       and "3 bipe(s) AINDA NÃO GRAVARAM" in aviso_da_fila({"bipes": 3, "erro": "HTTP 503"})[0]
       and aviso_da_fila({"bipes": 0, "erro": ""}) is None)
    _av_fora = aviso_da_fila({"bipes": 2, "erro": "HTTP 503"}, saida=False)
    import ast as _ast_af, inspect as _insp_af
    _corpo_af = _ast_af.parse(_insp_af.getsource(_pagina_do_modo)).body[0].body
    ok("aviso da fila em TODO modo do Estoque (29/12): `_pagina_do_modo` o desenha fora de qualquer `if`",
       any(isinstance(n, _ast_af.Expr) and isinstance(n.value, _ast_af.Call)
           and getattr(n.value.func, "id", "") == "_situacao_da_fila" for n in _corpo_af))
    ok("aviso da fila FORA da Saída (29/12): vermelho, «lançamento(s)», e não manda bipar",
       _av_fora[1] and "2 lançamento(s) AINDA NÃO GRAVARAM" in _av_fora[0] and "bipe" not in _av_fora[0])
    # O bipe de cada vez, no navegador (25/12): o efeito se mede no
    # checar_navegador; aqui, que as três peças estão onde precisam.
    _src_pg = _insp.getsource(pagina)
    ok("um bipe de cada vez: a escuta enfileira e espera a marca do FIM da passada, que `pagina` põe por último",
       "fila.push(buf)" in _ESCUTA and "ms-fim-passada" in _ESCUTA
       and _src_pg.index("_pagina_do_modo(") < _src_pg.index("ms-fim-passada")
       and 'key="est_sai_avisos"' in _insp.getsource(_saida))
    # CAMPO DE CÓDIGO FICA COM O BIPE (25/12): todo campo de texto do Estoque
    # cujo rótulo fala de código casa com a regra da escuta, e os de
    # quantidade e nome não — pelo AST, lendo os rótulos que a tela desenha.
    import ast as _ast_c, re as _re_c
    _rot_c = []
    for _n in _ast_c.walk(_ast_c.parse(open(__file__, encoding="utf-8").read())):
        if (isinstance(_n, _ast_c.Call) and getattr(_n.func, "attr", "") == "text_input" and _n.args
                and isinstance(_n.args[0], _ast_c.Constant) and isinstance(_n.args[0].value, str)):
            _rot_c.append(_n.args[0].value)
    _cod_c = lambda t: bool(_re_c.search(ROTULO_DE_CODIGO, t, _re_c.I))
    ok("campo de código fica com o bipe: os campos de código do Estoque casam com a regra da escuta",
       all(r in _rot_c and _cod_c(r) for r in (
           "Código do fornecedor", "Trocar o código de barras principal por", "Incluir outro código de barras",
           "Código do fornecedor desse código", "Plataforma / pedido (opcional)", "Buscar SKU"))
       and all(_cod_c(r) for r in ("SKU (varejo)", "SKU atacado"))
       and not any(_cod_c(r) for r in ("Nome da variação", "Produto", "Fornecedor", "Observação",
                                        "Custo da unidade", "Nome do kit", "Onde você vai contar"))
       and "eCodigo(document.activeElement)" in _ESCUTA and "ROTULO_JS" not in _ESCUTA)
    # O CRONÔMETRO DO BIPE (Triagem, 28/12), pela cadeia: a barra → o callback
    # de verdade → a página → o fim do app.py. Só a planilha é trocada.
    import io as _io_c, contextlib as _ctx_c, re as _re_cr
    _pc = E.linhas_de_produto("2000000001456", "P07P1", "Carimbeiras (P) + Tinta?", 3.9, [("", "")], "l", "x")
    _o_c = (E.carregar, E.enfileirar_movimentos, st.session_state)
    _saida_c = _io_c.StringIO()
    try:
        E.carregar = lambda: (list(_pc), E.linhas_de_entrada([(_pc[0], 5)], "l", "x"), [])
        E.enfileirar_movimentos = lambda l: len(l)
        st.session_state = {"est_dest": "🛒 Venda", "est_quem": "leo", "est_modo": "⬆ Saída",
                            "est_bipe": "2000000001456"}
        _t0_c = _tm_crono.perf_counter()
        _ao_bipar()
        _crono_na_pagina()
        with _ctx_c.redirect_stdout(_saida_c):
            fechar_cronometro(_t0_c)
            fechar_cronometro(_t0_c)              # a 2ª passada não repete a linha
        _l1 = _saida_c.getvalue().strip().split("\n")
        import cronometro as _cr_t
        _gat_bipe = st.session_state.get(_cr_t.CHAVE_GATILHO)
        # passada do Estoque sem bipe: nenhuma linha BIPE_TEMPO (a PASSADA é do app.py)
        _saida_c2 = _io_c.StringIO()
        _crono_na_pagina()
        with _ctx_c.redirect_stdout(_saida_c2):
            fechar_cronometro(_tm_crono.perf_counter() - 0.25)
        # passada interrompida: o bipe que ficou aberto e já visto não vira linha
        st.session_state["est_bipe"] = "2000000001456"
        _ao_bipar()
        _crono_na_pagina()                    # a passada do bipe começou…
        _crono_na_pagina()                    # …e morreu: a próxima o descarta
        _saida_c3 = _io_c.StringIO()
        with _ctx_c.redirect_stdout(_saida_c3):
            fechar_cronometro(None)
    finally:
        E.carregar, E.enfileirar_movimentos, st.session_state = _o_c
    _campos_c = dict(x.split("=", 1) for x in _l1[0].split()[1:]) if _l1 and _l1[0] else {}
    ok(f"cronômetro: um bipe = UMA linha BIPE_TEMPO com o total e as etapas, sem dado pessoal ({_l1})",
       len(_l1) == 1 and _l1[0].startswith("BIPE_TEMPO ")
       and all(k in _campos_c for k in ("total", "carregar", "itens", "enfileirar", "saldos", "aviso", "render"))
       and all(_re_cr.fullmatch(r"\d+ms", _campos_c[k]) for k in ("total", "render"))
       and _campos_c.get("modo") == "⬆_Saída" and "leo" not in _l1[0] and "Carimbeiras" not in _l1[0]
       and int(_campos_c["total"][:-2]) >= int(_campos_c["render"][:-2]))
    ok(f"cronômetro: passada do Estoque sem bipe não escreve BIPE_TEMPO ({_saida_c2.getvalue().strip()!r}); "
       f"o bipe marca o gatilho «bipe» ({_gat_bipe!r})",
       _saida_c2.getvalue().strip() == "" and _gat_bipe == "bipe")
    _o_ce = (globals()["_avisar"], st.session_state)
    try:
        globals()["_avisar"] = lambda *a, **k: None
        st.session_state = {}
        _confirmar_entrada([], "leo")
        _gat_ent = st.session_state.get(_cr_t.CHAVE_GATILHO)
    except Exception as _e_ce:
        _gat_ent = f"erro: {_e_ce}"
    finally:
        globals()["_avisar"], st.session_state = _o_ce
    ok(f"cronômetro: a entrada manual marca o gatilho «entrada_manual» ({_gat_ent!r})",
       _gat_ent == "entrada_manual")
    ok("cronômetro: bipe de passada interrompida não vira linha de log",
       "BIPE_TEMPO" not in _saida_c3.getvalue())
    ok("cronômetro: a página marca o bipe como DESTA passada antes de desenhar",
       _insp.getsource(pagina).index("_crono_na_pagina()") < _insp.getsource(pagina).index("_pagina_do_modo("))
    ok("cronômetro: o fim do app.py fecha a conta (a página inteira, com o chat)",
       "cronometro.fim_da_passada(" in open(_os_iso.path.join(_os_iso.path.dirname(_os_iso.path.abspath(__file__)),
                                                                 "app.py"), encoding="utf-8").read())
    print("\n" + ("TUDO OK" if not falhas else f"{falhas} FALHA(S)"))
    raise SystemExit(1 if falhas else 0)
