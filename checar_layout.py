"""checar_layout.py — botão desalinhado do campo ao lado.

O DEFEITO (dono, 30/12, com print da tela 📣 Anúncios)
------------------------------------------------------
«O botão Buscar está desalinhado com a barra de escrita, mais acima. E o botão
abaixo dele também.» Causa: numa linha `c1, c2 = st.columns(...)`, o campo com
RÓTULO visível (text_input, selectbox, date_input…) é mais alto que o botão, e o
Streamlit alinha as colunas pelo TOPO. O botão sobe, e o rótulo do campo fica
sozinho no alto. A correção é `vertical_alignment="bottom"` (ou "center") no
`st.columns`, ou o espaçador antigo (`<div style='height:28px'>`) antes do botão.

Na varredura de 30/12 eram 13 linhas sem nada disso, em 7 arquivos: corrigidas.
Esta guarda reprova linha NOVA com o mesmo defeito, em qualquer tela (ALCANCE).

POR AST, E NÃO POR TEXTO: o campo e o botão de uma mesma linha vêm dos nomes
desembrulhados do `st.columns`. Campo com `label_visibility="collapsed"` não
conta (não tem rótulo, não fica mais alto).

EXCEÇÕES, com motivo (a lista só desce):
"""

import ast
import glob
import os
import sys

ENTRADAS = {"text_input", "number_input", "selectbox", "file_uploader", "date_input",
            "multiselect", "text_area", "time_input"}
BOTOES = {"button", "download_button", "form_submit_button"}

# (arquivo, função) -> motivo. Linha não entra: ela muda a cada edição.
EXCECOES = {
    ("relogio_ponto.py", "_secao_paradas"): (
        "a coluna do motivo tem campo + legenda «Parada de Xh» embaixo; alinhar pela "
        "base deixaria o botão na altura da legenda. Precisa de desenho próprio"),
    ("estoque_tela.py", "_edicao_do_bipe"): (
        "estoque_tela.py está com a Operacional (lentidão do Estoque, 30/12); entra "
        "junto com a Entrada compacta (trabalho/estoque-entrada-compacta)"),
    ("estoque_tela.py", "_criar_kit"): (
        "o «no kit» ao lado do «✕» é defeito real; mesmo motivo da linha acima: entra "
        "na branch da Entrada compacta, depois da Operacional"),
}


def _tem_espacador(n):
    """`<div style='height:NNpx'>` passado a markdown: o espaçador antigo."""
    if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr == "markdown" and n.args):
        return False
    a = n.args[0]
    txt = a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else ""
    return "height:" in txt.replace(" ", "") or txt.strip() == "&nbsp;"


def desalinhados(fonte, arquivo="?"):
    """[(arquivo, linha, função)] das linhas campo-com-rótulo + botão sem alinhamento."""
    try:
        arv = ast.parse(fonte)
    except SyntaxError:
        return []
    saida = []
    for fn in ast.walk(arv):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        nos = list(ast.walk(fn))
        for n in nos:
            if not (isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
                    and getattr(n.value.func, "attr", "") == "columns"):
                continue
            if any(k.arg == "vertical_alignment" for k in n.value.keywords):
                continue
            alvo = n.targets[0]
            nomes = ({e.id for e in alvo.elts if isinstance(e, ast.Name)}
                     if isinstance(alvo, ast.Tuple) else set())
            if not nomes:
                continue
            # SÓ ATÉ OS NOMES SEREM REUSADOS: `c1, c2 = st.columns(...)` aparece
            # várias vezes na mesma função (estoque_tela._criar_kit), e o botão
            # de uma linha não é vizinho do campo de outra.
            fim = min([x.lineno for x in nos if isinstance(x, ast.Assign) and x is not n
                       and x.lineno > n.lineno
                       and any(isinstance(t, ast.Name) and t.id in nomes
                               for alvo2 in x.targets
                               for t in (alvo2.elts if isinstance(alvo2, ast.Tuple) else [alvo2]))]
                      or [10 ** 9])
            tipos = {}
            for m in nos:
                if not (isinstance(m, ast.Call) and isinstance(m.func, ast.Attribute)
                        and isinstance(m.func.value, ast.Name) and m.func.value.id in nomes
                        and n.lineno <= m.lineno < fim):
                    continue
                col = m.func.value.id
                lv = [k for k in m.keywords if k.arg == "label_visibility"]
                oculto = bool(lv) and isinstance(lv[0].value, ast.Constant) \
                    and lv[0].value.value in ("collapsed", "hidden")
                if m.func.attr in ENTRADAS and not oculto:
                    tipos.setdefault(col, set()).add("campo")
                elif m.func.attr in BOTOES:
                    tipos.setdefault(col, set()).add("botao")
                elif _tem_espacador(m):
                    tipos.setdefault(col, set()).add("espacador")
            tem_campo = any("campo" in v for v in tipos.values())
            botao_solto = any("botao" in v and "campo" not in v and "espacador" not in v
                              for v in tipos.values())
            if tem_campo and botao_solto and (arquivo, fn.name) not in EXCECOES:
                saida.append((arquivo, n.lineno, fn.name))
    return saida


def main():
    raiz = os.path.dirname(os.path.abspath(__file__))
    achados = []
    for c in sorted(glob.glob(os.path.join(raiz, "*.py"))):
        nome = os.path.basename(c)
        if nome.startswith("checar_"):
            continue
        with open(c, encoding="utf-8") as f:
            achados += desalinhados(f.read(), nome)
    for a, l, fn in achados:
        print(f"REPROVA  {a}:{l} ({fn}): campo com rótulo ao lado de botão, sem "
              f"vertical_alignment — o botão fica mais alto que o campo")
    print(f"{len(achados)} linha(s) desalinhada(s) · {len(EXCECOES)} exceção(ões) com motivo")
    return 1 if achados else 0


def _autoteste():
    falhas = 0

    def ok(nome, cond):
        nonlocal falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # O CASO REAL do print do dono, como estava em anuncios_tela.py:1410.
    ruim = ('def f():\n    c1, c2 = st.columns([3, 1])\n'
            '    c1.text_input("Buscar no Studio", key="anu_busca")\n'
            '    c2.button("🔎 Buscar", key="anu_buscar")\n')
    ok("o Buscar dos Anúncios, como estava, reprova", len(desalinhados(ruim, "a.py")) == 1)
    ok("com vertical_alignment passa",
       desalinhados(ruim.replace("[3, 1])", '[3, 1], vertical_alignment="bottom")'), "a.py") == [])
    ok("campo sem rótulo (collapsed) não fica mais alto: passa",
       desalinhados(ruim.replace('key="anu_busca")', 'key="b", label_visibility="collapsed")'),
                    "a.py") == [])
    ok("o espaçador antigo antes do botão passa",
       desalinhados(ruim.replace('    c2.button', '    c2.markdown("<div style=\'height:28px\'></div>")\n'
                                  '    c2.button'), "a.py") == [])
    ok("botão e campo na MESMA coluna não é este defeito",
       desalinhados(ruim.replace("c2.button", "c1.button"), "a.py") == [])
    ok("exceção com motivo não reprova",
       desalinhados(ruim.replace("def f()", "def _secao_paradas()"), "relogio_ponto.py") == [])
    reuso = ('def f():\n    c1, c2 = st.columns(2)\n    c1.button("a")\n    c2.button("b")\n'
             '    c1, c2 = st.columns(2)\n    c1.text_input("Nome", key="n")\n'
             '    c2.markdown("<div style=\'height:28px\'></div>")\n    c2.button("ok")\n')
    ok("nomes reusados: a linha de botões não herda o campo da linha seguinte (estoque_tela._criar_kit)",
       desalinhados(reuso, "a.py") == [])
    ok("e a segunda linha, sem espaçador, reprova",
       len(desalinhados(reuso.replace("    c2.markdown(\"<div style='height:28px'></div>\")\n", ""),
                        "a.py")) == 1)
    ok("toda exceção tem motivo escrito", all(len(m) > 20 for m in EXCECOES.values()))
    return falhas


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        f = _autoteste()
        print("falhas:", f)
        sys.exit(1 if f else 0)
    sys.exit(main())
