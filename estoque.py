"""estoque.py — o estoque da mercadoria: cadastro, variações e movimentos (11/11).

O dono desenhou em seis partes, aprovadas uma a uma. Este arquivo é o
NÚCLEO das seis: o que fica gravado e a conta do saldo. A tela mora em
`estoque_tela.py`.

AS TRÊS ABAS DA PLANILHA
------------------------
`estoque_produtos`   uma linha por VARIAÇÃO. A bailarina MBLN-06 tem o
                     mesmo código de barras nas três posições: são três
                     linhas com o mesmo `ean` e `variacao` diferente.
`estoque_movimentos` TUDO o que mexe no estoque é uma linha nova, nunca uma
                     conta reescrita: entrada, saída, quebra, desfazer. O
                     saldo é a SOMA das linhas — assim o histórico explica o
                     número, e duas pessoas gravando ao mesmo tempo não
                     apagam uma à outra.
`estoque_codigos`    os códigos que o Studio GERA: variação de quantidade
                     ("kit com 3, 1 de cada posição") e kit de produtos
                     diferentes. Eles NÃO entram no estoque — são a receita
                     do que sai quando o código é bipado. Dono, 11/11: "se eu
                     der entrada nos produtos e depois dar entrada em kit, vai
                     duplicar".

O CÓDIGO DE BARRAS É TEXTO, NUNCA NÚMERO
----------------------------------------
`get_all_records` do gspread converte "0789…" em 789… e o zero da frente
some — o bipe nunca mais acharia o produto. Tudo aqui lê por
`get_all_values`, que devolve texto, e grava com RAW.
"""
import json
import secrets

ABA_PRODUTOS = "estoque_produtos"
COL_PRODUTOS = ["id", "ean", "codigo_fornecedor", "nome", "variacao", "custo",
                "foto_id", "registrado_em", "registrado_por", "ativo",
                "sku", "sku_atacado", "custo_atacado", "fornecedor",
                "foto_produto", "eans_extras"]

ABA_MOV = "estoque_movimentos"
COL_MOV = ["id", "lote", "quando", "tipo", "local", "produto_id", "qtd",
           "custo_unit", "quem", "obs", "desfaz", "pedido", "foto_id", "origem"]

# ATACADO E VAREJO (dono, 12/11): o mesmo produto chega por duas compras, cada
# uma com o seu SKU e o seu custo. A entrada diz de qual veio; TODA saída
# (venda, Full, quebra, ajuste de contagem) tira do VAREJO primeiro — "quando
# zerar as unidades cadastradas no varejo, ele volta a debitar as unidades do
# atacado". Linha antiga, sem origem, é varejo: era o único que existia.
VAREJO, ATACADO = "varejo", "atacado"
ORIGENS = (VAREJO, ATACADO)

ABA_CONTAGENS = "estoque_contagens"
COL_CONTAGENS = ["id", "aberta_em", "aberta_por", "fechada_em", "fechada_por"]
ABA_CONTADOS = "estoque_contados"
# `id` (31/12): o contado vai pela FILA, e o reenvio depois de um timeout
# confere pelo id o que a planilha já tem — a coluna entra no fim da aba.
COL_CONTADOS = ["contagem", "produto_id", "qtd", "onde", "quem", "quando", "id"]
AJUSTE_CONTAGEM = "contagem"

ABA_COMPRAS = "estoque_compras"
COL_COMPRAS = ["produto_id", "marcado_em", "quem"]

# TROCA NO FORNECEDOR (dono, 25/11): a peça com defeito vai ao fornecedor e
# SAI do estoque; volta trocada (soma de novo), é reembolsada (some, e o valor
# conta no Painel) ou não é trocada (vira QUEBRA). Uma linha por envio e
# origem; as colunas trocado/reembolsado/nao_trocado acumulam as resoluções
# parciais — o fornecedor troca umas e reembolsa outras.
ABA_TROCAS = "estoque_trocas"
COL_TROCAS = ["id", "lote", "quando", "quem", "produto_id", "qtd", "origem", "custo_unit", "obs",
              "trocado", "reembolsado", "nao_trocado", "valor_reembolsado",
              "resolvido_em", "resolvido_por"]
TROCADO, REEMBOLSADO, NAO_TROCADO = "trocado", "reembolsado", "nao_trocado"

ABA_CODIGOS = "estoque_codigos"
COL_CODIGOS = ["codigo", "tipo", "nome", "produto_ean", "itens", "foto_id",
               "criado_em", "criado_por"]

FISICO, FULL = "fisico", "full"
# UM FULL POR CONTA (dono, 11/11): "o estoque no full deve ser separado do
# físico, pois acontece de acabar o físico e ainda termos ele no full" — e
# cada conta tem o seu Full. Os nomes são os do Bling (`bling_api.py:19-20`).
# `FULL` sozinho fica só para ler linha antiga, gravada antes da separação.
FULLS = {"full_ml1": "Full ML1", "full_ml2": "Full ML2", "full_ml3": "Full ML3",
         "full_ml4": "Full ML4", "full_shopee1": "Full Shopee 1", "full_shopee2": "Full Shopee 2"}
NOME_LOCAL = {FISICO: "físico", FULL: "Full (sem conta)", **FULLS}


def eh_full(local):
    """O local é um Full (de qualquer conta)? Pura."""
    return str(local or "").startswith(FULL)


def no_full(saldo, pid):
    """O total do produto em TODOS os Full. Pura."""
    return sum(q for (p, loc), q in saldo.items() if p == pid and eh_full(loc))
ENTRADA, DESFEITO = "entrada", "desfeito"
VENDA, ENVIO_FULL = "venda", "envio_full"
QUEBRA, DESCARTE, DOACAO, DEVOLUCAO = "quebra", "descarte", "doacao", "devolucao"
TROCA_ENVIO, TROCA_VOLTA = "troca_envio", "troca_volta"
PERDAS = (QUEBRA, DESCARTE, DOACAO)

# Prefixo 2 é a faixa que o GS1 reserva para uso INTERNO: nenhum produto do
# mercado tem código começando por 20. O código que o Studio gera nunca
# colide com o de um fornecedor.
PREFIXO_INTERNO = "20"


# ── texto da planilha ────────────────────────────────────────────────────────

def limpar_codigo(txt):
    """O código como o leitor manda: sem espaço nem quebra de linha. Pura.

    O leitor termina o bipe com Enter, e quem digita à mão põe espaço no meio
    ("7 891 234…"). Os zeros da frente FICAM: o código é texto.
    """
    return "".join(str(txt or "").split())


def numero(txt, padrao=0.0):
    """'18,40', 'R$ 1.234,50', '18.4' → float. Pura."""
    s = str(txt or "").replace("R$", "").strip()
    if not s:
        return padrao
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return padrao


def inteiro(txt, padrao=0):
    try:
        return int(round(numero(txt, padrao)))
    except (TypeError, ValueError):
        return padrao


def linhas_para_dicts(valores, colunas):
    """`get_all_values` → [dict], pelo cabeçalho DA ABA. Pura.

    Lê pelo cabeçalho que está na planilha, e não pela ordem de `colunas`:
    alguém que mova uma coluna à mão não troca o custo pelo nome.
    """
    if not valores:
        return []
    cab = [str(c).strip() for c in valores[0]]
    fora = []
    for linha in valores[1:]:
        if not any(str(v).strip() for v in linha):
            continue
        d = {c: "" for c in colunas}
        for i, c in enumerate(cab):
            if c and i < len(linha):
                d[c] = str(linha[i])
        fora.append(d)
    return fora


# ── código de barras (EAN-13) ────────────────────────────────────────────────

_L = ["0001101", "0011001", "0010011", "0111101", "0100011",
      "0110001", "0101111", "0111011", "0110111", "0001011"]
_R = ["".join("1" if b == "0" else "0" for b in c) for c in _L]
_G = [c[::-1] for c in _R]
_PARIDADE = ["LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG",
             "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL"]


def digito_ean13(doze):
    """O 13º dígito (verificador) de 12 dígitos. Pura."""
    s = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(doze))
    return str((10 - s % 10) % 10)


def ean13_valido(cod):
    cod = limpar_codigo(cod)
    return len(cod) == 13 and cod.isdigit() and digito_ean13(cod[:12]) == cod[12]


def modulos_ean13(cod):
    """A sequência de barras (1) e espaços (0) do EAN-13. Pura."""
    if not ean13_valido(cod):
        raise ValueError(f"EAN-13 inválido: {cod!r}")
    par = _PARIDADE[int(cod[0])]
    esq = "".join((_L if p == "L" else _G)[int(d)] for p, d in zip(par, cod[1:7]))
    dir_ = "".join(_R[int(d)] for d in cod[7:13])
    return "101" + esq + "01010" + dir_ + "101"


def svg_ean13(cod, modulo=2, altura=60, texto=True):
    """O código desenhado em SVG, com a margem branca que o leitor exige. Pura.

    A margem (11 módulos de cada lado) não é enfeite: sem ela o leitor não
    acha onde o código começa — e o dono vai bipar NA TELA (Parte 2).
    """
    mods = modulos_ean13(cod)
    quieta = 11
    larg = (len(mods) + 2 * quieta) * modulo
    alt_txt = 16 if texto else 0
    rects = []
    i = 0
    while i < len(mods):
        if mods[i] == "1":
            j = i
            while j < len(mods) and mods[j] == "1":
                j += 1
            rects.append(f'<rect x="{(quieta + i) * modulo}" y="4" '
                         f'width="{(j - i) * modulo}" height="{altura}"/>')
            i = j
        else:
            i += 1
    legenda = (f'<text x="{larg / 2}" y="{altura + 4 + alt_txt - 2}" '
               f'font-family="monospace" font-size="14" text-anchor="middle">'
               f'{cod}</text>') if texto else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{larg}" '
            f'height="{altura + 8 + alt_txt}" viewBox="0 0 {larg} {altura + 8 + alt_txt}">'
            f'<rect width="100%" height="100%" fill="#fff"/>'
            f'<g fill="#000">{"".join(rects)}</g>{legenda}</svg>')


def novo_codigo_interno(existentes):
    """O próximo código 20…, que não colide com nenhum já usado. Pura.

    `existentes` são TODOS os códigos conhecidos (produto e gerado): um
    produto de fornecedor que por acaso comece com 20 também é evitado.
    """
    usados = {limpar_codigo(c) for c in existentes}
    maior = 0
    for c in usados:
        if c.startswith(PREFIXO_INTERNO) and len(c) == 13 and c.isdigit():
            maior = max(maior, int(c[2:12]))
    n = maior + 1
    while True:
        doze = PREFIXO_INTERNO + f"{n:010d}"
        cod = doze + digito_ean13(doze)
        if cod not in usados:
            return cod
        n += 1


# ── produtos, saldo e lotes (puras) ──────────────────────────────────────────

def ativos(produtos):
    return [p for p in produtos if str(p.get("ativo", "1")).strip() not in ("0", "nao", "não")]


def extras_do_produto(p):
    """Os OUTROS códigos de barras do produto: [{"ean", "forn"}]. Pura.

    O MESMO PRODUTO COM DOIS CÓDIGOS (dono, 25/11): fornecedor com dois CNPJs
    traz a mesma peça com código de barras (e código dele) diferente. Bipar
    qualquer um cai no mesmo produto — sem cadastro e anúncio novos. Mora na
    linha do produto (coluna `eans_extras`, JSON) para que TODO leitor que
    já passa por `do_codigo` enxergue sem mudar nada."""
    bruto = str(p.get("eans_extras") or "").strip()
    if not bruto:
        return []
    try:
        lista = json.loads(bruto)
    except Exception:
        return []
    fora = []
    for x in lista if isinstance(lista, list) else []:
        if isinstance(x, dict) and limpar_codigo(x.get("ean")):
            fora.append({"ean": limpar_codigo(x.get("ean")), "forn": str(x.get("forn") or "").strip()})
    return fora


def codigos_do_produto(p):
    """O principal e os extras, nesta ordem, sem repetir. Pura."""
    todos = [limpar_codigo(p.get("ean"))] + [x["ean"] for x in extras_do_produto(p)]
    return [c for i, c in enumerate(todos) if c and c not in todos[:i]]


def do_codigo(produtos, codigo):
    """As variações cadastradas com este código de barras — o principal OU
    um dos extras (dono, 25/11). Pura."""
    c = limpar_codigo(codigo)
    if not c:
        return []
    vivos = ativos(produtos)
    dono = next((p for p in vivos if c in codigos_do_produto(p)), None)
    if dono is None:
        return []
    # Pelo principal do dono: a variação criada depois, que não copiou os
    # extras, continua sendo do mesmo produto.
    ean = limpar_codigo(dono.get("ean"))
    return [p for p in vivos if limpar_codigo(p.get("ean")) == ean]


def codigo_gerado(codigos, codigo):
    """O código de quantidade/kit com este número, ou None. Pura."""
    c = limpar_codigo(codigo)
    for k in codigos:
        if limpar_codigo(k.get("codigo")) == c:
            return k
    return None


def itens_do_codigo(k):
    """{produto_id: qtd} da receita de um código gerado. Pura."""
    try:
        d = json.loads(k.get("itens") or "{}")
    except (TypeError, ValueError):
        return {}
    return {str(pid): inteiro(q) for pid, q in d.items() if inteiro(q) > 0}


_LIGACOES = {"a", "o", "as", "os", "e", "de", "da", "do", "das", "dos", "com", "para", "em",
             "na", "no", "nas", "nos", "por", "sem"}


def capitalizar(txt):
    """«JOGO DE DARDO MAGNÉTICO 46cm» → «Jogo de Dardo Magnético 46cm». Pura.

    Dono, 13/11: a primeira letra de cada palavra maiúscula. Palavra só de
    letras vira Maiúscula+minúsculas; a de ligação (de, e, com…) fica
    minúscula, menos no começo. Palavra com número ou símbolo (46cm,
    (P/M), MS-3500) fica como foi digitada: é medida, código ou sigla.
    Os espaços ficam como estão — não é aqui que se limpa o nome."""
    out = []
    primeira = True
    for w in str(txt or "").split(" "):
        if w.isalpha():
            low = w.lower()
            w = low if (low in _LIGACOES and not primeira) else low[:1].upper() + low[1:]
        if w:
            primeira = False
        out.append(w)
    return " ".join(out)


def foto_principal(p):
    """A foto do PRODUTO (dono, 17/11: «alterar a foto do produto principal e
    colocar a de 2 variações»): a de capa, se houver; senão a da variação."""
    return str(p.get("foto_produto") or "").strip() or p.get("foto_id")


def nome_completo(p):
    v = capitalizar(str(p.get("variacao") or "").strip())
    nome = capitalizar(p.get("nome", ""))
    return f'{nome} · {v}' if v else nome


def saldos(movs):
    """{(produto_id, local): quantidade}. A soma das linhas, e mais nada. Pura."""
    s = {}
    for m in movs:
        ch = (str(m.get("produto_id")), str(m.get("local") or FISICO))
        s[ch] = s.get(ch, 0) + inteiro(m.get("qtd"))
    return s


def origem_de(m):
    o = str(m.get("origem") or "").strip()
    return o if o in ORIGENS else VAREJO


def saldos_por_origem(movs):
    """{(produto_id, local, origem): quantidade}. Pura."""
    s = {}
    for m in movs:
        ch = (str(m.get("produto_id")), str(m.get("local") or FISICO), origem_de(m))
        s[ch] = s.get(ch, 0) + inteiro(m.get("qtd"))
    return s


def falta_preco(p, origem):
    """O que falta para precificar a peça nesta origem, ou "". Pura.

    A TRAVA DA ENTRADA (dono, 25/11): produto cadastrado só como atacado que
    chega (ou é bipado por engano) como varejo não tem SKU nem custo de
    varejo — o estoque fica sem preço. Varejo pede SKU e custo de varejo;
    atacado, SKU e custo de atacado."""
    if origem == ATACADO:
        sku, custo, nome = p.get("sku_atacado"), p.get("custo_atacado"), "atacado"
    else:
        sku, custo, nome = p.get("sku"), p.get("custo"), "varejo"
    faltam = []
    if not normalizar_sku(sku):
        faltam.append(f"SKU de {nome}")
    if numero(custo, 0) <= 0:
        faltam.append(f"custo de {nome}")
    return " e ".join(faltam)


def sem_preco_no_estoque(produtos, movs):
    """[(variação, origem, o que falta, peças)] de quem TEM peça numa origem
    sem SKU e custo dela — o alerta do topo do Estoque. Pura."""
    so = saldos_por_origem(movs)
    por = {}
    for (pid, _local, origem), q in so.items():
        por[(pid, origem)] = por.get((pid, origem), 0) + q
    fora = []
    for p in ativos(produtos):
        for origem in ORIGENS:
            q = por.get((str(p["id"]), origem), 0)
            if q and falta_preco(p, origem):
                fora.append((p, origem, falta_preco(p, origem), q))
    return sorted(fora, key=lambda x: _sem_acento_ord(nome_completo(x[0])))


def _sem_acento_ord(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(t or ""))
                   if unicodedata.category(c) != "Mn").casefold()


def custo_de(p, origem=VAREJO):
    """O custo unitário da peça pela origem. Atacado sem custo próprio usa o
    do varejo: custo zero faria o estoque valer menos do que vale. Pura."""
    if origem == ATACADO and numero(p.get("custo_atacado"), -1) > 0:
        return numero(p.get("custo_atacado"))
    return numero(p.get("custo"))


def repartir(saldo_o, pid, local, q):
    """De onde saem `q` peças: VAREJO primeiro, depois ATACADO. Pura.

    Devolve [(origem, qtd)] e ATUALIZA `saldo_o` (para o próximo item do
    mesmo lote ver o que sobrou). O que passar dos dois sai do varejo e o
    deixa negativo — a venda sem peça continua aparecendo, como sempre.
    """
    fora, resto = [], int(q)
    for o in ORIGENS:
        tem = max(saldo_o.get((pid, local, o), 0), 0)
        n = min(tem, resto)
        if n > 0:
            fora.append((o, n))
            resto -= n
    if resto > 0:
        fora.append((VAREJO, resto))
    juntos = {}
    for o, n in fora:
        juntos[o] = juntos.get(o, 0) + n
        saldo_o[(pid, local, o)] = saldo_o.get((pid, local, o), 0) - n
    return [(o, juntos[o]) for o in ORIGENS if juntos.get(o)]


def lotes_desfeitos(movs):
    return {str(m.get("desfaz")) for m in movs if str(m.get("desfaz") or "").strip()}


def ultimos_lotes(movs, tipo, n=5):
    """Os últimos `n` lotes de um tipo, do mais novo ao mais velho. Pura.

    Um lote é um CONFIRMAR: as três posições da bailarina entram juntas e se
    desfazem juntas. Devolve [{lote, quando, quem, linhas, desfeito}].
    """
    desf = lotes_desfeitos(movs)
    tipos = (tipo,) if isinstance(tipo, str) else tuple(tipo)
    por = {}
    ordem = []
    for m in movs:
        if m.get("tipo") not in tipos:
            continue
        lt = str(m.get("lote"))
        if lt not in por:
            por[lt] = {"lote": lt, "quando": m.get("quando", ""),
                       "quem": m.get("quem", ""), "linhas": [], "desfeito": lt in desf}
            ordem.append(lt)
        por[lt]["linhas"].append(m)
    return [por[lt] for lt in reversed(ordem)][:n]


def _id(prefixo):
    return prefixo + secrets.token_hex(5)


def linhas_de_produto(ean, codigo_fornecedor, nome, custo, variacoes, quem, quando,
                      sku="", sku_atacado="", custo_atacado="", fornecedor=""):
    """As linhas de `estoque_produtos` de um cadastro novo. Pura.

    `variacoes` = [(nome_da_variacao, foto_id)]; produto sem variação passa
    [("", foto_id)]. Devolve as linhas, cada uma com o seu `id`.
    """
    return [{"id": _id("P"), "ean": limpar_codigo(ean),
             "codigo_fornecedor": str(codigo_fornecedor or "").strip(),
             "nome": str(nome or "").strip(), "variacao": str(v or "").strip(),
             "custo": f"{float(custo or 0):.2f}", "foto_id": foto or "",
             "registrado_em": quando, "registrado_por": quem, "ativo": "1",
             "sku": normalizar_sku(sku), "sku_atacado": normalizar_sku(sku_atacado),
             "custo_atacado": (f"{float(custo_atacado):.2f}" if str(custo_atacado).strip() else ""),
             # O NOME do fornecedor (dono, 17/11) — o código dele já existia.
             "fornecedor": " ".join(str(fornecedor or "").split())}
            for v, foto in variacoes]


SUFIXO_COPIA = " - CÓPIA"


def nome_da_copia(nome):
    """O nome do produto duplicado, com « - CÓPIA» no fim (dono, 25/11:
    «para eu saber qual é»). Duplicar a cópia não empilha o sufixo. Pura."""
    n = " ".join(str(nome or "").split())
    return n if n.upper().endswith(SUFIXO_COPIA.upper()) else n + SUFIXO_COPIA


def linhas_da_copia(variacoes, novo_ean, quem, quando):
    """As linhas de um produto DUPLICADO (dono, 25/11). Pura.

    Copia tudo de cada variação ativa — nome, variação, fornecedor, custos,
    fotos — com id novo e o código de barras novo. NÃO copia: os códigos
    extras (um código é de um produto só), o SKU de varejo e de atacado (o
    mesmo SKU em dois produtos faz o custo e a venda caírem no errado — a
    Regra 7 já viu isso) e o estoque (a cópia nasce com zero peças).
    """
    return [{**{c: v.get(c, "") for c in COL_PRODUTOS},
             "id": _id("P"), "ean": limpar_codigo(novo_ean), "eans_extras": "",
             "sku": "", "sku_atacado": "", "nome": nome_da_copia(v.get("nome")),
             "registrado_em": quando, "registrado_por": quem, "ativo": "1"}
            for v in variacoes]


def linhas_de_entrada(itens, quem, quando, tipo=ENTRADA, local=FISICO, obs="", origem=VAREJO):
    """As linhas de movimento de um CONFIRMAR. `itens` = [(produto, qtd)]. Pura.

    `origem`: VAREJO ou ATACADO — de qual compra a peça veio, e o custo dela.

    Quantidade zero não grava linha: a posição que não entrou não aparece no
    histórico como se tivesse entrado.
    """
    lote = _id("L")
    sinal = -1 if tipo not in (ENTRADA,) else 1
    return [{"id": _id("M"), "lote": lote, "quando": quando, "tipo": tipo,
             "local": local, "produto_id": p["id"], "qtd": str(sinal * int(q)),
             "custo_unit": f'{custo_de(p, origem):.2f}', "quem": quem,
             "obs": obs, "desfaz": "", "origem": origem}
            for p, q in itens if int(q or 0) > 0]


def linhas_de_saida(itens, destino, quem, quando, obs="", full="", movs=()):
    """As linhas de um bipe na SAÍDA. `itens` = [(produto, qtd)]. Pura.

    VENDA tira do físico. ENVIO PARA O FULL tira do físico e SOMA no Full
    da conta escolhida — duas linhas no mesmo lote, e o desfazer devolve as
    duas (Parte 2, 11/11).

    `movs`: os movimentos de ANTES — é por eles que a saída sabe quanto há
    de varejo e de atacado, e tira do varejo primeiro. A peça que vai ao Full
    leva a origem com ela.
    """
    if destino not in (VENDA, ENVIO_FULL):
        raise ValueError(f"destino de saída desconhecido: {destino!r}")
    if destino == ENVIO_FULL and full not in FULLS:
        raise ValueError(f"envio ao Full sem dizer qual: {full!r}")
    lote = _id("L")
    fora = []
    saldo_o = saldos_por_origem(movs)
    for p, q in itens:
        q = int(q or 0)
        if q <= 0:
            continue
        for origem, n in repartir(saldo_o, p["id"], FISICO, q):
            base = {"lote": lote, "quando": quando, "tipo": destino, "produto_id": p["id"],
                    "custo_unit": f'{custo_de(p, origem):.2f}', "quem": quem, "obs": obs,
                    "desfaz": "", "origem": origem}
            fora.append({**base, "id": _id("M"), "local": FISICO, "qtd": str(-n)})
            if destino == ENVIO_FULL:
                fora.append({**base, "id": _id("M"), "local": full, "qtd": str(n)})
    return fora


def linhas_de_baixa(p, q, motivo, quem, quando, local=FISICO, volta=False,
                    obs="", pedido="", foto_id="", movs=()):
    """As linhas de uma quebra, descarte, doação ou devolução. Pura.

    QUEBRA, DESCARTE, DOAÇÃO: tiram do estoque (físico ou Full) e são PERDA.
    DEVOLUÇÃO que voltou BOA: soma no físico, e não é perda.
    DEVOLUÇÃO que voltou RUIM: a peça JÁ tinha saído na venda — tirar de
    novo deixaria o estoque uma peça abaixo do que existe. Ela entra e sai no
    mesmo lote (saldo não muda), e a linha de saída é a perda.
    A perda tira do VAREJO primeiro (`movs` = os movimentos de antes); a
    devolução volta como varejo.
    """
    q = int(q or 0)
    if q <= 0:
        return []
    if motivo not in PERDAS + (DEVOLUCAO,):
        raise ValueError(f"motivo desconhecido: {motivo!r}")
    lote = _id("L")
    base = {"lote": lote, "quando": quando, "produto_id": p["id"],
            "custo_unit": f'{custo_de(p):.2f}', "quem": quem, "obs": obs,
            "desfaz": "", "pedido": pedido, "foto_id": foto_id, "origem": VAREJO}
    if motivo in PERDAS:
        return [{**base, "id": _id("M"), "tipo": motivo, "local": local, "qtd": str(-n),
                 "origem": o, "custo_unit": f"{custo_de(p, o):.2f}"}
                for o, n in repartir(saldos_por_origem(movs), p["id"], local, q)]
    linhas = [{**base, "id": _id("M"), "tipo": DEVOLUCAO, "local": FISICO, "qtd": str(q)}]
    if not volta:
        linhas.append({**base, "id": _id("M"), "tipo": DESCARTE, "local": FISICO,
                       "qtd": str(-q), "obs": ("devolução que voltou ruim. " + obs).strip()})
    return linhas


def linhas_de_troca(p, q, quem, quando, obs="", movs=()):
    """(registros da troca, movimentos) de mandar `q` peças ao fornecedor. Pura.

    Sai do FÍSICO, varejo primeiro (como toda saída). Uma linha de troca por
    origem: a peça que voltar trocada volta para a origem de onde saiu."""
    q = int(q or 0)
    if q <= 0:
        return [], []
    lote = _id("L")
    regs, movs_out = [], []
    for o, n in repartir(saldos_por_origem(movs), p["id"], FISICO, q):
        cu = f"{custo_de(p, o):.2f}"
        regs.append({"id": _id("T"), "lote": lote, "quando": quando, "quem": quem,
                     "produto_id": p["id"], "qtd": str(n), "origem": o, "custo_unit": cu,
                     "obs": str(obs or "").strip(), "trocado": "0", "reembolsado": "0",
                     "nao_trocado": "0", "valor_reembolsado": "0.00",
                     "resolvido_em": "", "resolvido_por": ""})
        movs_out.append({"id": _id("M"), "lote": lote, "quando": quando, "tipo": TROCA_ENVIO,
                         "local": FISICO, "produto_id": p["id"], "qtd": str(-n), "custo_unit": cu,
                         "quem": quem, "obs": ("troca no fornecedor. " + str(obs or "")).strip(),
                         "desfaz": "", "pedido": "", "foto_id": "", "origem": o})
    return regs, movs_out


def pendente_da_troca(t):
    """Peças ainda no fornecedor, esperando resposta. Pura."""
    return max(inteiro(t.get("qtd")) - inteiro(t.get("trocado")) - inteiro(t.get("reembolsado"))
               - inteiro(t.get("nao_trocado")), 0)


def resolver_troca(t, n, como, quem, quando):
    """(mudança da linha da troca, movimentos, erro) de resolver `n` peças. Pura.

    TROCADO: as peças voltam ao físico, na origem de onde saíram.
    REEMBOLSADO: não voltam; o valor (custo × peças) soma no reembolsado.
    NÃO TROCADO: voltam e saem no mesmo lote como QUEBRA — o saldo não muda
    (a peça já tinha saído) e a perda aparece na Quebra e no Painel."""
    n = int(n or 0)
    falta = pendente_da_troca(t)
    if n <= 0:
        return {}, [], "escolha a quantidade."
    if n > falta:
        return {}, [], f"só {falta} peça(s) desta troca ainda estão no fornecedor."
    if como not in (TROCADO, REEMBOLSADO, NAO_TROCADO):
        return {}, [], f"resolução desconhecida: {como!r}"
    mud = {como: str(inteiro(t.get(como)) + n), "resolvido_em": quando, "resolvido_por": quem}
    cu = numero(t.get("custo_unit"))
    base = {"lote": _id("L"), "quando": quando, "local": FISICO, "produto_id": t["produto_id"],
            "custo_unit": f"{cu:.2f}", "quem": quem, "desfaz": "", "pedido": "", "foto_id": "",
            "origem": t.get("origem") or VAREJO}
    movs_out = []
    if como == REEMBOLSADO:
        mud["valor_reembolsado"] = f"{numero(t.get('valor_reembolsado')) + cu * n:.2f}"
    else:
        movs_out.append({**base, "id": _id("M"), "tipo": TROCA_VOLTA, "qtd": str(n),
                         "obs": "voltou do fornecedor" + (" trocada" if como == TROCADO else "")})
    if como == NAO_TROCADO:
        movs_out.append({**base, "id": _id("M"), "tipo": QUEBRA, "qtd": str(-n),
                         "obs": ("fornecedor não trocou. " + str(t.get("obs") or "")).strip()})
    return mud, movs_out, ""


def total_reembolsado(trocas):
    """O valor que o fornecedor já devolveu, somando todas as trocas. Pura."""
    return round(sum(numero(t.get("valor_reembolsado")) for t in trocas), 2)


def baixas_do_mes(movs, ano, mes):
    """As quebras, descartes, doações e devoluções do mês, sem as desfeitas. Pura.

    Devolve {"por_motivo": {motivo: valor a custo}, "voltaram": peças,
    "perda": total, "lotes": [lote mais novo primeiro]}.
    """
    chave = f"/{mes:02d}/{ano:04d}"
    desf = lotes_desfeitos(movs)
    tipos = PERDAS + (DEVOLUCAO,)
    por_motivo = {m: 0.0 for m in PERDAS}
    voltaram = 0
    lotes = {}
    for m in movs:
        if m.get("tipo") not in tipos or str(m.get("lote")) in desf:
            continue
        if chave not in str(m.get("quando") or "")[:10]:
            continue
        lotes.setdefault(str(m["lote"]), []).append(m)
    for linhas in lotes.values():
        perda = [m for m in linhas if m.get("tipo") in PERDAS]
        for m in perda:
            por_motivo[m["tipo"]] += -inteiro(m["qtd"]) * numero(m.get("custo_unit"))
        if not perda:
            voltaram += sum(inteiro(m["qtd"]) for m in linhas)
    # Mais nova em cima. No MESMO minuto, desempata pela ordem de gravação:
    # o `sorted` estável deixava a mais velha primeiro, e o "desfazer" da
    # linha de cima desfazia outra baixa (medido no navegador, 11/11).
    ordem = [ls for _i, ls in sorted(enumerate(lotes.values()),
                                     key=lambda t: (_ordem_quando(t[1][0].get("quando")), t[0]),
                                     reverse=True)]
    return {"por_motivo": por_motivo, "voltaram": voltaram,
            "perda": sum(por_motivo.values()), "lotes": ordem}


# ── PAINEL (Parte 5) ─────────────────────────────────────────────────────────

ATENCAO_DIAS, CRITICO_DIAS = 91, 152      # 3 e 5 meses (dono, 11/11)


def data_de(q):
    """'11/11/2026 14:02' → date, ou None. Pura."""
    import datetime as _dt
    try:
        return _dt.datetime.strptime(str(q or "")[:10], "%d/%m/%Y").date()
    except ValueError:
        return None


def faixa_de_idade(dias):
    """'ok', 'atencao' (3 a 5 meses) ou 'critico' (mais de 5). Pura."""
    if dias is None or dias < ATENCAO_DIAS:
        return "ok"
    return "atencao" if dias < CRITICO_DIAS else "critico"


def painel(produtos, movs, hoje):
    """Tudo o que o Painel mostra, numa passada só pelos movimentos. Pura.

    A IDADE conta do REGISTRO no Studio (dono, 11/11: "a partir do registro
    no sistema que ele irá começar a contar a vida útil"). Só entra na conta
    de parado o que ainda TEM peça: produto zerado não está parado.
    """
    saldo = saldos(movs)
    # Indexado por produto UMA vez: a tela redesenha o Painel a cada tecla
    # da busca, e varrer todos os saldos para cada produto seria P × S.
    por_pid = {}
    for (pid, loc, o), q in saldos_por_origem(movs).items():
        por_pid.setdefault(pid, []).append((loc, o, q))
    ult_saida = {}
    for m in movs:
        if m.get("tipo") in (VENDA, ENVIO_FULL) + PERDAS and inteiro(m.get("qtd")) < 0:
            d = data_de(m.get("quando"))
            pid = str(m.get("produto_id"))
            if d and (pid not in ult_saida or d > ult_saida[pid]):
                ult_saida[pid] = d
    linhas = []
    for p in ativos(produtos):
        fis = saldo.get((p["id"], FISICO), 0)
        full = no_full(saldo, p["id"])
        custo = numero(p.get("custo"))
        reg = data_de(p.get("registrado_em"))
        dias = (hoje - reg).days if reg else None
        # O VALOR é peça a peça pelo custo DA ORIGEM: 10 de varejo a R$ 35 e
        # 10 de atacado a R$ 28 valem 630, e não 700.
        meus = por_pid.get(p["id"], [])
        por_o = {o: sum(q for _l, oo, q in meus if oo == o) for o in ORIGENS}
        v_fis = sum(max(q, 0) * custo_de(p, oo) for loc, oo, q in meus if loc == FISICO)
        v_full = sum(max(q, 0) * custo_de(p, oo) for loc, oo, q in meus if eh_full(loc))
        linhas.append({"produto": p, "fisico": fis, "full": full, "custo": custo,
                       "varejo": por_o[VAREJO], "atacado": por_o[ATACADO],
                       "valor_fisico": v_fis, "valor_full": v_full,
                       "por_full": {loc: saldo.get((p["id"], loc), 0) for loc in FULLS
                                    if saldo.get((p["id"], loc), 0)},
                       "valor": v_fis + v_full,
                       "dias": dias, "faixa": faixa_de_idade(dias),
                       "ultima_saida": ult_saida.get(p["id"])})
    com_peca = [l for l in linhas if l["fisico"] > 0 or l["full"] > 0]
    faixas = {f: sum(l["valor"] for l in com_peca if l["faixa"] == f) for f in ("ok", "atencao", "critico")}
    parados = sorted([l for l in com_peca if l["faixa"] != "ok"],
                     key=lambda l: (-(l["dias"] or 0), -l["valor"]))
    total = sum(l["valor"] for l in linhas)
    return {
        "linhas": linhas, "faixas": faixas, "parados": parados, "valor": total,
        "valor_fisico": sum(l["valor_fisico"] for l in linhas),
        "valor_full": sum(l["valor_full"] for l in linhas),
        "pecas_fisico": sum(max(l["fisico"], 0) for l in linhas),
        "pecas_full": sum(max(l["full"], 0) for l in linhas),
        "produtos": len(com_peca),
        "valor_parado": faixas["atencao"] + faixas["critico"],
    }


# ── EXPORTAR O ESTOQUE (dono, 15/12) ─────────────────────────────────────────
# Os fornecedores param nesta semana: o dono pausa nas plataformas os anúncios
# sem estoque físico, cruzando com esta planilha. O saldo é o MESMO da tela —
# `painel` (físico e Fulls) e `saldos_por_origem` (varejo/atacado do físico,
# como o Estoque cadastrado) —, sem uma segunda conta.

def colunas_do_excel():
    return (["ID do produto", "Produto", "Código de barras", "Cód. fornecedor", "Fornecedor",
             "SKU varejo", "Custo varejo", "SKU atacado", "Custo atacado",
             "Estoque físico VAREJO", "Estoque físico ATACADO", "Estoque físico TOTAL"]
            + list(FULLS.values()) + ["Data de cadastro"])


def linhas_do_excel(produtos, movs, hoje=None):
    """Uma linha por produto/variação ATIVA, com estoque 0 inclusive (é o que
    interessa ao dono). [dict] na ordem de `colunas_do_excel`. Pura."""
    import datetime as _dt
    pn = painel(produtos, movs, hoje or _dt.date.today())
    so = saldos_por_origem(movs)
    saldo = saldos(movs)
    fora = []
    for l in pn["linhas"]:
        p = l["produto"]
        pid = p["id"]
        cv = "" if so_atacado(p) else numero(p.get("custo"), 0)
        ca = numero(p.get("custo_atacado"), 0) if str(p.get("custo_atacado") or "").strip() else ""
        r = {"ID do produto": pid, "Produto": nome_completo(p),
             "Código de barras": " / ".join(codigos_do_produto(p)),
             "Cód. fornecedor": str(p.get("codigo_fornecedor") or ""),
             "Fornecedor": str(p.get("fornecedor") or ""),
             "SKU varejo": normalizar_sku(p.get("sku")), "Custo varejo": cv,
             "SKU atacado": normalizar_sku(p.get("sku_atacado")), "Custo atacado": ca,
             "Estoque físico VAREJO": so.get((pid, FISICO, VAREJO), 0),
             "Estoque físico ATACADO": so.get((pid, FISICO, ATACADO), 0),
             "Estoque físico TOTAL": l["fisico"]}
        for loc, nome in FULLS.items():
            r[nome] = saldo.get((pid, loc), 0)
        r["Data de cadastro"] = str(p.get("registrado_em") or "")
        fora.append(r)
    return sorted(fora, key=lambda r: _sem_acento_ord(r["Produto"]))


def xlsx_do_estoque(linhas):
    """Os bytes do .xlsx: cabeçalho em negrito, 1ª linha congelada, filtro. Pura."""
    import io
    import openpyxl
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    cols = colunas_do_excel()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Estoque"
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in linhas:
        ws.append([r.get(c, "") for c in cols])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(len(linhas) + 1, 1)}"
    for i, c in enumerate(cols, 1):
        larg = max([len(str(c))] + [len(str(r.get(c, ""))) for r in linhas[:500]])
        ws.column_dimensions[get_column_letter(i)].width = min(max(larg + 2, 8), 60)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def lista_de_compra(produtos, movs, codigos, marcados):
    """A lista do Renan. Pura.

    Entra sozinho: (1) o que VENDEU e ficou com o físico em zero ou abaixo —
    a venda aconteceu sem peça; (2) o item que trava um kit. Sai sozinho
    quando o saldo volta a ficar positivo. `marcados` = {produto_id: data}
    de quem clicou "comprado": a marca vale enquanto ele seguir na lista.
    Devolve [{produto, motivo, comprado}].
    """
    saldo = saldos(movs)
    por_id = {p["id"]: p for p in ativos(produtos)}
    vendeu = {}
    for m in movs:
        if m.get("tipo") in (VENDA, ENVIO_FULL) and m.get("local") == FISICO and inteiro(m.get("qtd")) < 0:
            vendeu[str(m.get("produto_id"))] = vendeu.get(str(m.get("produto_id")), 0) + 1
    fora = {}
    for pid, n in vendeu.items():
        s = saldo.get((pid, FISICO), 0)
        if pid in por_id and s <= 0:
            fora[pid] = ("vendeu sem estoque" if s < 0 else "zerou na venda") + (
                f" · faltam {-s}" if s < 0 else "")
    for k in codigos:
        if k.get("tipo") != "kit":
            continue
        n, faltam = da_para_montar(itens_do_codigo(k), saldo)
        for pid in faltam:
            if pid in por_id and pid not in fora:
                fora[pid] = f'trava o kit «{k.get("nome")}»'
    return [{"produto": por_id[pid], "motivo": mot, "comprado": pid in marcados}
            for pid, mot in fora.items()]


# ── CONTAGEM (Parte 6) ───────────────────────────────────────────────────────

def contagem_aberta(contagens):
    """A contagem em andamento (sem `fechada_em`), ou None. Pura."""
    abertas = [c for c in contagens if not str(c.get("fechada_em") or "").strip()]
    return abertas[-1] if abertas else None


def contado_por_produto(contados, contagem_id):
    """{produto_id: total contado} — o mesmo produto em dois lugares SOMA. Pura."""
    t = {}
    for c in contados:
        if str(c.get("contagem")) == str(contagem_id):
            t[str(c["produto_id"])] = t.get(str(c["produto_id"]), 0) + inteiro(c.get("qtd"))
    return t


def quem_contou(contados, contagem_id):
    """{(quem, onde): peças} desta contagem, para 'quem está contando agora'. Pura."""
    t = {}
    for c in contados:
        if str(c.get("contagem")) == str(contagem_id):
            ch = (c.get("quem", ""), c.get("onde", ""))
            t[ch] = t.get(ch, 0) + inteiro(c.get("qtd"))
    return t


def fechamento(produtos, movs, contados, contagem_id):
    """O que a contagem achou contra o que o Studio diz. Pura.

    Só os CONTADOS entram no ajuste. Produto do Studio que ninguém contou
    aparece como "não contado" e NUNCA vira zero sozinho: esquecer uma
    prateleira não pode apagar o estoque dela.
    Devolve {"linhas": [{produto, sistema, contado, dif}], "nao_contados": [...],
    "bateu": n, "diferenca": n, "valor": R$ da diferença a custo}.
    """
    saldo = saldos(movs)
    cont = contado_por_produto(contados, contagem_id)
    linhas, nao = [], []
    for p in ativos(produtos):
        sis = saldo.get((p["id"], FISICO), 0)
        if p["id"] in cont:
            linhas.append({"produto": p, "sistema": sis, "contado": cont[p["id"]],
                           "dif": cont[p["id"]] - sis})
        elif sis:
            nao.append({"produto": p, "sistema": sis})
    dif = [l for l in linhas if l["dif"]]
    return {"linhas": sorted(linhas, key=lambda l: -abs(l["dif"])), "nao_contados": nao,
            "bateu": len(linhas) - len(dif), "diferenca": len(dif),
            "valor": sum(l["dif"] * numero(l["produto"].get("custo")) for l in dif)}


def linhas_de_ajuste(fech, quem, quando, contagem_id, movs=()):
    """Os movimentos que põem o físico no que foi CONTADO. Pura.

    Faltou peça: sai do VAREJO primeiro, como toda saída. Sobrou: entra como
    varejo — não há como saber de qual compra ela era.
    """
    lote = _id("L")
    saldo_o = saldos_por_origem(movs)
    fora = []
    for l in fech["linhas"]:
        if not l["dif"]:
            continue
        p = l["produto"]
        partes = ([(VAREJO, l["dif"])] if l["dif"] > 0
                  else [(o, -n) for o, n in repartir(saldo_o, p["id"], FISICO, -l["dif"])])
        fora += [{"id": _id("M"), "lote": lote, "quando": quando, "tipo": AJUSTE_CONTAGEM,
                  "local": FISICO, "produto_id": p["id"], "qtd": str(n),
                  "custo_unit": f"{custo_de(p, o):.2f}", "quem": quem,
                  "obs": f"contagem {contagem_id}", "desfaz": "", "origem": o}
                 for o, n in partes]
    return fora


# ── INVENTÁRIO (dono, 15/12): corrige NA HORA ────────────────────────────────
# A «Contagem» guardava o contado e só mexia no estoque quando o gestor
# fechava. O Inventário põe o físico no confirmado, produto a produto, pelo
# mesmo ajuste do Estoque cadastrado (`linhas_de_ajuste_origem`). O registro
# do que foi contado vai para `estoque_contados` com a contagem INVENTARIO:
# a «Fechar (gestor)» de uma contagem antiga nunca o lê, e o mesmo produto
# não é ajustado duas vezes.
INVENTARIO = "inventario"


def linhas_de_inventario(p, contado_v, contado_a, saldo_o, quem, quando, onde=""):
    """Os movimentos que põem o FÍSICO de varejo e de atacado no contado. Pura.

    `contado_*` None = não contou aquela origem: ela fica como está (o
    atacado que ninguém digitou não pode virar zero)."""
    pid = str(p["id"])
    ajustes = []
    for o, c in ((VAREJO, contado_v), (ATACADO, contado_a)):
        if c is None:
            continue
        ajustes.append((p, o, int(c) - int(saldo_o.get((pid, FISICO, o), 0))))
    obs = "inventário" + (f" · {onde}" if str(onde or "").strip() else "")
    return linhas_de_ajuste_origem(ajustes, quem, quando, obs)


def inventariado_hoje_em_outro_lugar(contados, pid, onde, hoje):
    """[{onde, qtd, quem, quando}] do MESMO produto inventariado HOJE em
    outro lugar (dono, 15/12: o risco é contar só uma prateleira e apagar a
    outra). `hoje` = "dd/mm/aaaa". Pura."""
    meu = " ".join(str(onde or "").split()).casefold()
    fora = []
    for c in contados:
        if (str(c.get("contagem")) != INVENTARIO or str(c.get("produto_id")) != str(pid)
                or not str(c.get("quando") or "").startswith(hoje)):
            continue
        lugar = " ".join(str(c.get("onde") or "").split())
        if lugar.casefold() != meu:
            fora.append({"onde": lugar, "qtd": inteiro(c.get("qtd")), "quem": c.get("quem", ""),
                         "quando": str(c.get("quando") or "")})
    return fora


def linhas_de_zerar(p, movs, quem, quando, obs):
    """Os movimentos que ZERAM um produto em todo lugar (físico e Fulls),
    origem a origem. Pura. Usado quando o produto sem nome ganha variações
    (dono, 17/11: «o estoque do produto tem que zerar e passar a considerar
    o que for informado em cada variação»)."""
    lote = _id("L")
    return [{"id": _id("M"), "lote": lote, "quando": quando, "tipo": AJUSTE_CONTAGEM,
             "local": loc, "produto_id": p["id"], "qtd": str(-q),
             "custo_unit": f"{custo_de(p, o):.2f}", "quem": quem, "obs": obs,
             "desfaz": "", "origem": o}
            for (pid, loc, o), q in saldos_por_origem(movs).items() if pid == p["id"] and q]


def pecas_por_origem(variacoes, movs):
    """{VAREJO: n, ATACADO: n} das variações, somando físico e Fulls. Pura."""
    ids = {str(v["id"]) for v in variacoes}
    q = {VAREJO: 0, ATACADO: 0}
    for (pid, _loc, o), n in saldos_por_origem(movs).items():
        if pid in ids:
            q[o] += n
    return q


def linhas_de_ajuste_origem(ajustes, quem, quando, obs):
    """O físico de cada origem no que foi DIGITADO (dono, 26/11: «2 campos de
    estoque por produto e por variação, um atacado e outro varejo»).
    `ajustes` = [(variação, origem, diferença)]. Pura. Um lote; cada linha
    com a origem e o custo dela."""
    lote = _id("L")
    return [{"id": _id("M"), "lote": lote, "quando": quando, "tipo": AJUSTE_CONTAGEM, "local": FISICO,
             "produto_id": p["id"], "qtd": str(d), "custo_unit": f"{custo_de(p, o):.2f}", "quem": quem,
             "obs": obs, "desfaz": "", "origem": o}
            for p, o, d in ajustes if d]


def linhas_de_ajuste_full(ajustes, quem, quando, obs, movs=()):
    """O Full de cada conta no que foi DIGITADO (dono, 09/12: «cada produto
    precisa ter o estoque disponível para modificações, tanto o físico quanto
    full»). `ajustes` = [(variação, local_full, diferença)]. Pura.

    Sobrou: entra como VAREJO (não há como saber de qual compra era — a mesma
    regra da Contagem). Faltou: sai VAREJO primeiro, como toda saída
    (`repartir`), na origem que existe NAQUELE Full."""
    lote = _id("L")
    saldo_o = saldos_por_origem(movs)
    fora = []
    for p, loc, d in ajustes:
        if not d or not eh_full(loc):
            continue
        partes = [(VAREJO, d)] if d > 0 else [(o, -n) for o, n in repartir(saldo_o, p["id"], loc, -d)]
        fora += [{"id": _id("M"), "lote": lote, "quando": quando, "tipo": AJUSTE_CONTAGEM, "local": loc,
                  "produto_id": p["id"], "qtd": str(n), "custo_unit": f"{custo_de(p, o):.2f}", "quem": quem,
                  "obs": obs, "desfaz": "", "origem": o}
                 for o, n in partes]
    return fora


def marcados_de(linhas):
    """{produto_id: marcado_em} da aba de compras. Pura."""
    return {str(l.get("produto_id")): l.get("marcado_em") for l in linhas if l.get("produto_id")}


def _ordem_quando(q):
    """'11/11/2026 14:02' → '2026-11-11 14:02', para ordenar. Pura."""
    q = str(q or "")
    try:
        return f"{q[6:10]}-{q[3:5]}-{q[0:2]} {q[11:16]}"
    except Exception:
        return q


def da_para_montar(itens, saldo):
    """Quantos kits o estoque FÍSICO monta: o item mais curto manda. Pura.

    `itens` = {produto_id: qtd no kit}. Devolve (quantos, [ids que faltam]).
    """
    if not itens:
        return 0, []
    por_item = {pid: max(saldo.get((pid, FISICO), 0), 0) // q for pid, q in itens.items() if q > 0}
    n = min(por_item.values()) if por_item else 0
    return n, [pid for pid, k in por_item.items() if k == n and n == 0]


def custo_da_receita(itens, por_id):
    """O custo de um kit: a soma dos itens, a preço de custo. Pura."""
    return sum(numero(por_id.get(pid, {}).get("custo")) * q for pid, q in itens.items())


def itens_do_bipe(produtos, codigos, codigo):
    """O que UM bipe na saída tira do estoque. Pura.

    Devolve (itens, variacoes):
      · código gerado (quantidade ou kit) → a receita inteira, e [];
      · código de UM produto só          → [(produto, 1)], e [];
      · código com vários modelos         → [], e os modelos (a tela pergunta);
      · código desconhecido               → [], [].
    Dono, 11/11: "se for 2 unidades na saída, ela vai bipar os 2" — cada bipe
    é uma unidade, sem perguntar quantidade.
    """
    k = codigo_gerado(codigos, codigo)
    if k:
        por_id = {p["id"]: p for p in produtos}
        return [(por_id[pid], q) for pid, q in itens_do_codigo(k).items() if pid in por_id], []
    var = do_codigo(produtos, codigo)
    if len(var) == 1:
        return [(var[0], 1)], []
    return [], var


def kits_com(codigos, produto_id):
    """Os códigos gerados (kit ou quantidade) que levam este produto. Pura.

    Dono, 12/11: o produto bipado sozinho sai como UNIDADE na hora; se ele
    também é vendido em kit, a tela pergunta "É o Kit X?" — e quem não clica
    e bipa o próximo deixa a unidade como está.
    """
    pid = str(produto_id)
    return [k for k in codigos if pid in itens_do_codigo(k)]


def codigos_da_janela(variacoes, codigos):
    """Os códigos de quantidade/kit do mesmo produto, para a janela. Pura."""
    if not variacoes:
        return []
    ean = limpar_codigo(variacoes[0].get("ean"))
    return [k for k in codigos if limpar_codigo(k.get("produto_ean")) == ean]


def linhas_que_desfazem(lote, movs, quem, quando):
    """O lote ao contrário: cada linha volta com o sinal trocado. Pura.

    Desfazer NÃO apaga: grava o contrário, e o histórico mostra os dois.
    Lote já desfeito devolve [] — clicar duas vezes não devolve em dobro.
    """
    lote = str(lote)
    if lote in lotes_desfeitos(movs):
        return []
    novo = _id("L")
    return [{"id": _id("M"), "lote": novo, "quando": quando, "tipo": DESFEITO,
             "local": m.get("local") or FISICO, "produto_id": m.get("produto_id"),
             "qtd": str(-inteiro(m.get("qtd"))), "custo_unit": m.get("custo_unit", ""),
             "quem": quem, "obs": f'desfaz {m.get("tipo")}', "desfaz": lote,
             "origem": origem_de(m)}
            for m in movs if str(m.get("lote")) == lote and m.get("tipo") != DESFEITO]


def linha_de_codigo(codigo, tipo, nome, produto_ean, itens, quem, quando, foto_id=""):
    """Uma linha de `estoque_codigos`. `itens` = {produto_id: qtd}. Pura."""
    return {"codigo": codigo, "tipo": tipo, "nome": str(nome or "").strip(),
            "produto_ean": limpar_codigo(produto_ean),
            "itens": json.dumps({k: int(v) for k, v in itens.items() if int(v) > 0},
                                ensure_ascii=False),
            "foto_id": foto_id, "criado_em": quando, "criado_por": quem}


def todos_os_codigos(produtos, codigos):
    """Todo código já usado: o principal e os extras de cada produto, e os
    gerados (kit, quantidade). Um número novo não pode colidir com nenhum."""
    return ([c for p in produtos for c in codigos_do_produto(p)]
            + [k.get("codigo") for k in codigos])


def mudanca_de_codigos(variacoes, produtos, codigos, novo_principal="", novo_extra="",
                       forn_extra="", remover=(), mais=()):
    """({id: mudança}, {codigo gerado: mudança}, erro) de trocar o código de
    barras principal, incluir um extra e tirar extras. Pura.

    Trocar o principal (dono, 25/11: «bipei um código e cadastrei outro
    produto e não consegui trocar só o código»): ele muda em TODAS as
    variações e também nas variações de quantidade que apontam para ele
    (`produto_ean`) — senão a de quantidade fica órfã. O código novo não
    pode ser de outro produto nem de um kit/quantidade.

    VÁRIOS DE UMA VEZ (dono, 26/11: «quantos códigos de barras eu quiser
    para o mesmo produto» — uma cor, um código, um cadastro só): `mais` são
    os outros pares (código, código do fornecedor) do «➕ Incluir mais um
    EAN», somados ao primeiro (`novo_extra`, `forn_extra`)."""
    p0 = variacoes[0]
    meus_ids = {v["id"] for v in variacoes}
    velho = limpar_codigo(p0.get("ean"))
    extras = extras_do_produto(p0)
    principal = limpar_codigo(novo_principal) or velho
    tirar = {limpar_codigo(c) for c in remover}
    extras = [x for x in extras if x["ean"] not in tirar and x["ean"] != principal]
    for bruto, forn in [(novo_extra, forn_extra), *mais]:
        novo = limpar_codigo(bruto)
        if novo:
            if novo == principal or any(x["ean"] == novo for x in extras):
                return {}, {}, f"o código {novo} já é deste produto."
            extras.append({"ean": novo, "forn": str(forn or "").strip()})
        elif str(forn or "").strip():
            return {}, {}, "escreva o código de barras do outro fornecedor."
    for c in {principal} | {x["ean"] for x in extras}:
        if c in (velho, *[x["ean"] for x in extras_do_produto(p0)]):
            continue                          # já era deste produto
        dono = [p for p in do_codigo(produtos, c) if p["id"] not in meus_ids]
        if dono:
            return {}, {}, f"o código {c} já é de «{nome_completo(dono[0])}»."
        if codigo_gerado(codigos, c):
            return {}, {}, f"o código {c} já é de um kit ou variação de quantidade."
    txt_extras = json.dumps(extras, ensure_ascii=False) if extras else ""
    if principal == velho and [x["ean"] for x in extras] == [x["ean"] for x in extras_do_produto(p0)] \
            and [x["forn"] for x in extras] == [x["forn"] for x in extras_do_produto(p0)]:
        return {}, {}, ""
    mud = {v["id"]: {"ean": principal, "eans_extras": txt_extras} for v in variacoes}
    mud_cod = ({str(k.get("codigo")): {"produto_ean": principal} for k in codigos
                if limpar_codigo(k.get("produto_ean")) == velho} if principal != velho else {})
    return mud, mud_cod, ""


# ── SKU e o custo do Controle MS (dono, 12/11) ───────────────────────────────
# "precisa procurar na minha planilha Controle MS, na aba 'Histórico SKU' na
# coluna 'B' que é 'SKU' ... e trazer o preço de custo". A aba tem B SKU,
# C PRODUTO, D QUANTIDADE, E CUSTO. "Mesmo SKU quer dizer mesmo preço de
# custo": produtos diferentes podem dividir o SKU, e isso não é erro.

# Dono, 12/11 (15:13): a aba certa é «PREÇO DE CUSTO.» — e não HISTÓRICO SKU.
ABA_SKU = "PREÇO DE CUSTO"


def normalizar_sku(t):
    """'  ms-3500 ' → 'MS-3500'. Espaço duplo vira um. Pura."""
    return " ".join(str(t or "").split()).upper()


def _sem_acento(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(t or ""))
                   if unicodedata.category(c) != "Mn").casefold().strip()


def aba_de_sku(nomes):
    """O nome real da aba, sem olhar acento, caixa, espaço duplo nem o ponto
    do fim ('PREÇO DE CUSTO.' é como a aba se chama de verdade). Pura."""
    def _n(t):
        return " ".join(_sem_acento(t).split()).rstrip(" .")
    alvo = _n(ABA_SKU)
    return next((n for n in nomes if _n(n) == alvo), "")


def _coluna_de(colunas, nome, posicao):
    """A coluna pelo NOME do cabeçalho; sem ele, pela posição (B=1, D=3, E=4)."""
    alvo = _sem_acento(nome)
    for c in colunas:
        if _sem_acento(c) == alvo:
            return c
    return colunas[posicao] if len(colunas) > posicao else None


def tabela_de_sku(colunas, registros):
    """{SKU: {"custo", "qtd", "produto"}} a partir da aba. Pura.

    `registros` = as linhas como `controle_ms.ler(...).to_dict("records")`.
    O SKU repetido fica com a ÚLTIMA linha: o histórico cresce para baixo, e
    o custo de baixo é o mais novo. Linha sem custo que dê número é pulada.
    """
    c_sku = _coluna_de(colunas, "SKU", 1)
    c_qtd = _coluna_de(colunas, "QUANTIDADE", 3)
    c_custo = _coluna_de(colunas, "CUSTO", 4)
    c_prod = _coluna_de(colunas, "PRODUTO", 2)
    t = {}
    if not c_sku or not c_custo:
        return t
    for r in registros:
        sku = normalizar_sku(r.get(c_sku))
        bruto = r.get(c_custo)
        custo = (float(bruto) if isinstance(bruto, (int, float)) and not isinstance(bruto, bool)
                 else numero(str(bruto or "").replace("R$", "").strip(), -1))
        if not sku or custo is None or custo < 0 or custo != custo:
            continue
        qb = r.get(c_qtd) if c_qtd else 1
        qtd = int(qb) if isinstance(qb, (int, float)) and not isinstance(qb, bool) and qb == qb else inteiro(qb, 1)
        # O mesmo SKU aparece em produto de UMA peça e em PACOTE (MS-3500:
        # embaralhador, 1; discos, 55). A linha de uma peça vence: o pacote
        # não pode esconder o custo da unidade.
        if sku in t and t[sku]["qtd"] == 1 and qtd > 1:
            continue
        t[sku] = {"custo": round(custo, 2), "qtd": max(qtd, 1),
                  "produto": str(r.get(c_prod) or "").strip() if c_prod else ""}
    return t


def consulta_sku(tabela, sku):
    """O que a tela diz do SKU digitado. Pura.

    Devolve {"achou", "custo", "aviso"}. O aviso existe para o SKU de PACOTE
    (QUANTIDADE > 1): o custo da linha é do pacote, e o Studio guarda custo
    POR PEÇA — usar ele contaria o pacote inteiro em cada unidade.
    """
    sku = normalizar_sku(sku)
    if not sku:
        return {"achou": False, "custo": None, "aviso": ""}
    l = tabela.get(sku)
    if not l:
        return {"achou": False, "custo": None,
                "aviso": f"O SKU {sku} ainda não está na aba {ABA_SKU} do Controle MS — "
                         "vale o custo digitado."}
    aviso = ""
    if l["qtd"] > 1:
        aviso = (f"Este SKU é de um pacote de {l['qtd']} ({l['produto'] or 'sem nome'}). "
                 "Use o SKU da UNIDADE: o custo daqui é do pacote inteiro.")
    return {"achou": True, "custo": l["custo"], "aviso": aviso}


def so_atacado(p):
    """O produto é SÓ de atacado (dono, 16/11)? Sem SKU de varejo, com SKU de
    atacado, e o custo base igual ao do atacado — que é o que o cadastro grava
    quando só o atacado foi preenchido (estoque_tela._custos_do_formulario).
    A tela não pode chamar esse custo de «varejo». Pura."""
    if normalizar_sku(p.get("sku")) or not normalizar_sku(p.get("sku_atacado")):
        return False
    return abs(numero(p.get("custo")) - custo_de(p, ATACADO)) < 0.005


def sem_sku(produtos, tabela):
    """Os produtos para a lista «Produtos sem SKU». Pura.

    Entra só quem não tem SKU NENHUM (dono, 17/11: «salvar com um SKU que
    não tenha na planilha — ela não é atualizada na hora»). SKU que a
    planilha ainda não conhece vale, com o custo digitado. `tabela` fica na
    assinatura para quem chama. Um por produto: [(produto, motivo)].
    """
    fora, vistos = [], set()
    for p in ativos(produtos):
        ch = (limpar_codigo(p.get("ean")), str(p.get("nome") or "").strip())
        if ch in vistos:
            continue
        vistos.add(ch)
        # Só atacado (dono, 16/11): o SKU que vale é o do atacado — ele não
        # entra na lista como «sem SKU».
        sku = normalizar_sku(p.get("sku")) or normalizar_sku(p.get("sku_atacado"))
        if not sku:
            fora.append((p, "sem SKU"))
    return fora


# ── SKU CRIADO NO STUDIO (dono, 15/12) ───────────────────────────────────────
# Só o dono e o Renan abrem o Controle MS, e quem conta ou dá entrada travava
# no produto que precisa de SKU novo. O Studio cria o SKU e o guarda numa aba
# DELE: o Controle MS é um .xlsx editado ao mesmo tempo pelo dono, e o
# openpyxl joga fora a formatação condicional e as formas ao salvar
# (controle_ms.py, «nunca grava»).
ABA_SKUS = "estoque_skus"
COL_SKUS = ["sku", "produto", "qtd", "custo_planilha", "custo_varejo", "custo_atacado",
            "criado_por", "criado_em"]


def codigo_do_custo(custo):
    """A «regra do 1.000» do dono: R$ 10,00 = MS-1000. Pura.

    Custo × 100, sem zero à esquerda a partir de R$ 1,00 (R$ 5,60 → MS-560);
    abaixo de R$ 1,00, zeros à esquerda até 6 dígitos (R$ 0,76 → MS-000076)."""
    cent = int(round(numero(custo, 0) * 100))
    if cent <= 0:
        return ""
    return f"MS-{cent}" if cent >= 100 else f"MS-{cent:06d}"


def _custo_txt(c):
    return f"{float(c):.2f}".replace(".", ",")


def linhas_de_sku(tabela, skus_studio):
    """As duas fontes numa lista só: [{sku, custo, qtd, produto, fonte}]. Pura.
    `tabela` = tabela_de_sku (Controle MS); `skus_studio` = a aba do Studio."""
    out = [{"sku": s, "custo": l["custo"], "qtd": l["qtd"], "produto": l["produto"],
            "fonte": "Controle MS"} for s, l in (tabela or {}).items()]
    for r in skus_studio or []:
        sku = normalizar_sku(r.get("sku"))
        c = numero(r.get("custo_planilha"), -1)
        if c < 0:
            c = max(numero(r.get("custo_varejo"), -1), numero(r.get("custo_atacado"), -1))
        if sku and c >= 0:
            out.append({"sku": sku, "custo": round(c, 2), "qtd": max(inteiro(r.get("qtd"), 1), 1),
                        "produto": str(r.get("produto") or "").strip(), "fonte": "Studio"})
    return out


def sku_livre(codigo, ocupados):
    """O código com um 0 à frente até ficar livre (MS-560 ocupado → MS-0560). Pura."""
    ocupados = {normalizar_sku(s) for s in ocupados}
    cod = normalizar_sku(codigo)
    while cod in ocupados:
        cod = "MS-0" + cod[3:]
    return cod


def consulta_por_custo(tabela, skus_studio, custo):
    """O que a consulta responde para o CUSTO DA UNIDADE digitado. Pura.

    PELO CUSTO, NUNCA PELO CÓDIGO (dono, 15/12: «e se houver cadastro de R$
    56,00 com MS-560?»): 18 de 692 SKUs do Controle MS não seguem custo × 100
    (MS-2450 = R$ 21,50). Procura as linhas de UMA peça com aquele custo.

    {"tipo": "achou"|"criar"|"pacote"|"erro", "sku", "produto", "custo",
     "novo", "pacote"}: achou → o SKU existente; senão, o código livre para criar.
    """
    c = numero(custo, -1)
    if c <= 0:
        return {"tipo": "erro", "sku": "", "produto": "", "custo": None, "novo": "", "pacote": 0}
    c = round(c, 2)
    linhas = linhas_de_sku(tabela, skus_studio)
    for l in reversed(linhas):          # o Studio vem depois: o mais novo vence
        if l["qtd"] == 1 and abs(l["custo"] - c) < 0.005:
            return {"tipo": "achou", "sku": l["sku"], "produto": l["produto"], "custo": c,
                    "novo": "", "pacote": 0}
    calc = codigo_do_custo(c)
    novo = sku_livre(calc, [l["sku"] for l in linhas])
    pac = max((l["qtd"] for l in linhas if l["sku"] == calc and l["qtd"] > 1), default=0)
    return {"tipo": "pacote" if pac else "criar", "sku": calc, "produto": "", "custo": c,
            "novo": novo, "pacote": pac}


def linha_de_sku_nova(sku, produto, custo, origem, quem, quando):
    """A linha da aba `estoque_skus`. Quantidade 1: o Studio cria SKU de UNIDADE. Pura."""
    ct = _custo_txt(numero(custo))
    return {"sku": normalizar_sku(sku), "produto": " ".join(str(produto or "").split()), "qtd": "1",
            "custo_planilha": ct, "custo_varejo": ct if origem == VAREJO else "",
            "custo_atacado": ct if origem == ATACADO else "", "criado_por": quem, "criado_em": quando}


def _tabela_de_sku_sem_cache():
    """(tabela, erro). Lê a aba do Controle MS UMA vez por TTL."""
    import controle_ms as _cms
    nomes, erro = _cms.abas()
    if erro:
        return None, erro
    aba = aba_de_sku(nomes)
    if not aba:
        return None, f"A aba «{ABA_SKU}» não existe no Controle MS."
    df, erro = _cms.ler(aba)
    if erro:
        return None, erro
    return tabela_de_sku(list(df.columns), df.to_dict("records")), ""


# ── planilha (efeito) ────────────────────────────────────────────────────────

def _aba(nome, colunas):
    import sheets as _sh
    pl = _sh.planilha()
    try:
        return pl.worksheet(nome)
    except Exception:
        a = pl.add_worksheet(title=nome, rows=500, cols=len(colunas))
        a.append_row(colunas, value_input_option="RAW")
        return a


def _ler(nome, colunas):
    # A aba guardada para LEITURA (`sheets.para_ler`, 30/12): `_aba` abria a
    # aba no Google a cada leitura — 3 idas a mais por `carregar_agora`. A
    # ESCRITA (`_anexar`, o gravador da fila) continua no `_aba`: ela lê o
    # `col_count`, e uma aba guardada traria o de antes.
    import sheets as _sh
    return linhas_para_dicts(_sh.para_ler(_aba, nome, colunas).get_all_values(), colunas)


def _carregar_sem_cache():
    return (_ler(ABA_PRODUTOS, COL_PRODUTOS), _ler(ABA_MOV, COL_MOV),
            _ler(ABA_CODIGOS, COL_CODIGOS))


# ── O BIPE NÃO RELÊ A PLANILHA (Triagem, 18/12: "bipe lento") ────────────────
# Cada gravação jogava fora o cache inteiro, e a passada seguinte relia as três
# abas (~1 s medido com a planilha real, metade do bipe). Agora a linha gravada
# por ESTE processo entra numa lista, e `carregar` devolve a leitura em cache
# MAIS o que foi gravado depois dela. A planilha continua sendo relida a cada
# 2 min (TTL) e em `carregar_agora`, como antes.
#
# Quem decide se a linha já está na leitura é o IDENTIFICADOR (id / codigo), e
# não a linha inteira: "12,5" lido de volta pode não ser o "12,5" gravado, e
# um movimento contado duas vezes dobraria a saída no saldo.
import threading as _threading
import time as _time

_TRAVA_ANEXO = _threading.Lock()
_ANEXADAS = {}            # aba -> [(instante, linha)] gravadas por este processo
FOLGA_ANEXO_S = 30        # a leitura que começou pouco antes da gravação pode já tê-la
GUARDA_ANEXO_S = 900      # depois disso a releitura (TTL 2 min) já a trouxe


def _chave_de_linha(linha, colunas):
    for c in ("id", "codigo"):
        if c in colunas and str(linha.get(c, "")).strip():
            return (c, str(linha[c]).strip())
    return ("linha", tuple(str(linha.get(c, "")) for c in colunas))


def _registrar_anexadas(nome, cab, colunas, valores, instante):
    """As linhas como `_ler` as devolveria (mesma função, mesmo cabeçalho)."""
    novas = linhas_para_dicts([cab] + valores, colunas)
    with _TRAVA_ANEXO:
        velhas = [x for x in _ANEXADAS.get(nome, []) if x[0] >= instante - GUARDA_ANEXO_S]
        _ANEXADAS[nome] = velhas + [(instante, l) for l in novas]


def com_anexadas(nome, colunas, lidas, lido_em):
    """A leitura + o que este processo gravou desde ela, sem repetir. Pura
    sobre `_ANEXADAS` (que só se lê sob a trava)."""
    with _TRAVA_ANEXO:
        extra = [l for t, l in _ANEXADAS.get(nome, []) if t >= lido_em - FOLGA_ANEXO_S]
    if not extra:
        return lidas
    ja = {_chave_de_linha(l, colunas) for l in lidas}
    fora = list(lidas)
    for l in extra:
        k = _chave_de_linha(l, colunas)
        if k not in ja:
            ja.add(k)
            fora.append(dict(l))
    return fora


def _carregar_lido():
    lido_em = _time.time()
    return lido_em, _carregar_sem_cache()


def _carregar_somado(lido):
    lido_em, (p, m, c) = lido
    retomar_fila()
    return (com_anexadas(ABA_PRODUTOS, COL_PRODUTOS, p, lido_em),
            com_pendentes(com_anexadas(ABA_MOV, COL_MOV, m, lido_em)),
            com_anexadas(ABA_CODIGOS, COL_CODIGOS, c, lido_em))


def _compras_sem_cache():
    return _ler(ABA_COMPRAS, COL_COMPRAS)


def _trocas_sem_cache():
    return _ler(ABA_TROCAS, COL_TROCAS)


def _contagem_sem_cache():
    return _ler(ABA_CONTAGENS, COL_CONTAGENS), _ler(ABA_CONTADOS, COL_CONTADOS)


def _skus_sem_cache():
    return _ler(ABA_SKUS, COL_SKUS)


try:
    import streamlit as _st
    # A PRÉ-LEITURA (Triagem, 30/12: o pior bipe do dia eram as primeiras
    # leituras, ~1 s cada — e toda leitura depois de 2 min parado chegava
    # fria). `pre_leitura.copia` é a mesma validade de 120 s, mas quem RENOVA
    # é a thread do servidor, no fundo: o clique acha a cópia pronta. As
    # camadas de cima continuam as de sempre — `com_anexadas` e
    # `com_pendentes`, em `carregar` — e o `.clear()` (`_limpar_cache`,
    # `carregar_agora`) suja a cópia: a próxima leitura vai à planilha.
    @__import__("pre_leitura").copia(120)
    def _carregar_cache():
        return _carregar_lido()

    def carregar():
        return _carregar_somado(_carregar_cache())
    carregar.clear = _carregar_cache.clear
    @__import__("pre_leitura").copia(120)
    def compras():
        return _compras_sem_cache()

    @__import__("pre_leitura").copia(120)
    def trocas():
        return _trocas_sem_cache()
    # 20 s, e não 2 min: com várias pessoas contando, o fechamento precisa
    # ver o que o celular do outro acabou de gravar.
    _contagem_cache = _st.cache_data(ttl=20, show_spinner=False)(_contagem_sem_cache)

    def contagem():
        # O contado que ainda está na FILA (31/12) já aparece: «quem está
        # inventariando» e o «já inventariado em outro lugar» não esperam a planilha.
        cg, ct = _contagem_cache()
        return cg, com_pendentes_de(ABA_CONTADOS, ct)
    contagem.clear = _contagem_cache.clear

    @__import__("pre_leitura").copia(120)
    def skus():
        return _skus_sem_cache()
    # Dez minutos, o mesmo TTL do download (`controle_ms.TTL_SEG`): sem cache
    # o Painel abriria o .xlsx de 12 MB a cada tecla.
    tabela_de_sku_da_planilha = _st.cache_data(ttl=600, show_spinner=False)(_tabela_de_sku_sem_cache)
except Exception:          # fora do Streamlit (auto-teste)
    tabela_de_sku_da_planilha = _tabela_de_sku_sem_cache
    def carregar():
        return _carregar_somado(_carregar_lido())
    carregar.clear = lambda: None
    compras = _compras_sem_cache
    trocas = _trocas_sem_cache
    def contagem():
        cg, ct = _contagem_sem_cache()
        return cg, com_pendentes_de(ABA_CONTADOS, ct)
    contagem.clear = lambda: None
    skus = _skus_sem_cache


def _limpar_cache():
    for f in (carregar, compras, trocas, contagem, skus):
        try:
            f.clear()
        except Exception:
            pass
    with _TRAVA_ANEXO:
        _ANEXADAS.clear()     # a próxima leitura traz tudo, inclusive o editado


def _limpar_cache_de(nome):
    """Depois de ANEXAR em `nome`: as abas de `carregar` não se releem (a linha
    entra por `com_anexadas`); as outras jogam fora só o cache delas."""
    if nome in (ABA_PRODUTOS, ABA_MOV, ABA_CODIGOS):
        return
    f = {ABA_COMPRAS: compras, ABA_TROCAS: trocas, ABA_CONTAGENS: contagem,
         ABA_CONTADOS: contagem, ABA_SKUS: skus}.get(nome)
    if f is None:
        _limpar_cache()
        return
    try:
        f.clear()
    except Exception:
        pass


def tabela_de_sku_agora():
    """A aba de SKU lida AGORA: joga fora as duas cópias de 10 min (a do
    arquivo e a da tabela). Para o SKU que não foi achado (dono, 18/11:
    «quando cadastro na planilha é porque já estou dando entrada»)."""
    import controle_ms as _cms
    _cms.limpar()
    try:
        tabela_de_sku_da_planilha.clear()
    except Exception:
        pass
    return tabela_de_sku_da_planilha()


def carregar_agora():
    """A planilha de AGORA (joga o cache de 2 min fora antes). Para o que
    decide se grava: o segundo clique precisa ver o que o primeiro gravou."""
    _limpar_cache()
    return carregar()


def cabecalho_completo(cab_da_aba, colunas):
    """O cabeçalho da aba com as colunas que faltam no FIM. Pura.

    A aba nasceu com as colunas daquele dia; a Parte 3 trouxe `pedido` e
    `foto_id`. Escrever pela ordem de `colunas` numa aba de cabeçalho velho
    poria o pedido embaixo de outra coluna — então a coluna nova entra no
    fim do cabeçalho, e a linha se escreve pelo cabeçalho DA ABA.
    """
    cab = [str(c).strip() for c in cab_da_aba if str(c).strip()]
    return cab + [c for c in colunas if c not in cab]


def _cabecalho_gravavel(a, colunas):
    """O cabeçalho da aba já com as colunas novas no fim (gravadas na aba, se
    faltavam). Um só para `_anexar` e para o gravador da fila."""
    atual = a.row_values(1)
    cab = cabecalho_completo(atual, colunas)
    if cab != [str(c).strip() for c in atual]:
        if a.col_count < len(cab):
            a.add_cols(len(cab) - a.col_count)
        a.update(values=[cab], range_name="A1", value_input_option="RAW")
    return cab


def _anexar(nome, colunas, linhas):
    if not linhas:
        return 0
    a = _aba(nome, colunas)
    cab = _cabecalho_gravavel(a, colunas)
    valores = [[str(l.get(c, "")) for c in cab] for l in linhas]
    instante = _time.time()
    a.append_rows(valores, value_input_option="RAW")
    _registrar_anexadas(nome, cab, colunas, valores, instante)
    _limpar_cache_de(nome)
    return len(linhas)


def gravar_produtos(linhas):
    return _anexar(ABA_PRODUTOS, COL_PRODUTOS, linhas)


def gravar_movimentos(linhas):
    return _anexar(ABA_MOV, COL_MOV, linhas)


# ── A FILA DA SAÍDA (Triagem, 25/12: "demora demais para identificar o próximo bipe") ──
# Medido na banca (Streamlit + Chromium de verdade, planilha num duplo com
# 300 ms por ida à rede, 20 mil movimentos): do Enter à barra pronta ~1,15 s,
# e ~0,9 s disso são as TRÊS idas de `_anexar` (worksheet, cabeçalho,
# append). Sem rede o bipe inteiro dá ~0,24 s. Então a Saída não espera mais
# a planilha: põe as linhas AQUI e volta; um gravador (thread) as manda em
# lote, de ESPERA_FILA_S em ESPERA_FILA_S.
#
# O que isto garante, e quem confere (auto-teste daqui e de estoque_tela):
#  1. VISÍVEL NA HORA. `carregar` soma as pendentes (`com_pendentes`): saldo,
#     cartão do bipe e «✖ excluir» veem o bipe antes de a planilha ter.
#  2. NEM 9 NEM 11. Envio que falhou PODE ter gravado (o Google escreveu e a
#     resposta não voltou). A tentativa é marcada NO DISCO antes de ir à rede;
#     a segunda tentativa lê a coluna `id` da aba e manda só o que falta.
#  3. SOBREVIVE A REINÍCIO: a fila mora num arquivo (a mesma pasta-base do
#     rascunho — no volume do Railway, se houver; senão /tmp, que um deploy
#     leva: por isso o gravador esvazia em ~1 s, e a Subida sobe depois das 19h).
#  4. FALHA NÃO SOME: o erro fica até um envio passar, e a tela mostra em vermelho.
#  5. O GRAVADOR NÃO LÊ st.session_state (Forma 6): recebe as linhas prontas.
import os as _os

ESPERA_FILA_S = 0.8                     # junta os bipes deste intervalo num envio
ESPERAS_REENVIO_FILA = (2, 5, 10, 30, 60)  # e repete para sempre, no último
ARQUIVO_FILA = ""                        # vazio = ao lado do rascunho (testes trocam)

_TRAVA_FILA = _threading.RLock()
_FILA = []                               # [{"linhas": [dict], "tentativas": n}], em ordem
_FILA_ESTADO = {"erro": "", "erro_em": 0.0, "carregada": False, "gravador": None, "arquivo": "",
                "trinco": None, "adotou_em": 0.0, "vigia": None, "vigia_para": None}
_ACORDA_FILA = _threading.Event()


NOME_ARQUIVO_FILA = "ms_studio_fila_estoque.json"
VOLUME_DO_RAILWAY = "/dados"     # o volume do serviço (Triagem conferiu na API, 25/12)


def escolher_pasta_da_fila(rascunho_dir, gravavel):
    """A pasta da fila: RASCUNHO_DIR, se gravável; senão o volume /dados, se
    gravável; só então /tmp — que um deploy leva junto. Pura (`gravavel` é
    quem testa o disco)."""
    for pasta in (rascunho_dir, VOLUME_DO_RAILWAY):
        if pasta and gravavel(pasta):
            return pasta
    return "/tmp"


def _gravavel(pasta):
    """A pasta EXISTE e grava? Nunca a cria (26/12): criar o /dados fazia os
    testes de um container sem volume dividirem a mesma pasta."""
    try:
        if not _os.path.isdir(pasta):
            return False
        teste = _os.path.join(pasta, ".fila_escrita")
        with open(teste, "w") as f:
            f.write("ok")
        _os.remove(teste)
        return True
    except Exception:
        return False


# UMA FILA POR PROCESSO (Subida, 26/12). Com um arquivo fixo, os auto-testes,
# as 4 cópias da mutação e as jornadas gravavam e esvaziavam a MESMA fila no
# /dados — um processo comia o bipe do outro, e o @ reprovou só em paralelo. E
# era o mesmo defeito em produção num deploy sobreposto: dois Studios no mesmo
# volume dividindo a fila. Agora cada processo tem a SUA (pid + instante no
# nome) e segura um trinco (`flock`) nela enquanto vive. A fila de quem MORREU
# tem o trinco livre: o processo vivo a ADOTA (`adotar_orfas`), de 30 em 30 s.
PREFIXO_FILA = "ms_studio_fila_estoque_"
ADOTAR_A_CADA_S = 30


def _pasta_base_da_fila():
    """FILA_ESTOQUE_DIR (teste e jornada isolam por processo) → RASCUNHO_DIR
    → /dados → /tmp."""
    env = str(_os.environ.get("FILA_ESTOQUE_DIR") or "").strip()
    if env:
        _os.makedirs(env, exist_ok=True)
        return env
    import rascunho as _ras
    rd = "" if _ras.PASTA_BASE == _ras._PADRAO else _os.path.dirname(_ras.PASTA_BASE)
    return escolher_pasta_da_fila(rd, _gravavel)


def _arquivo_fila():
    if ARQUIVO_FILA:
        return ARQUIVO_FILA
    if not _FILA_ESTADO.get("arquivo"):
        import fcntl as _fcntl
        pasta = _pasta_base_da_fila()
        base = _os.path.join(pasta, f"{PREFIXO_FILA}{_os.getpid()}_{int(_time.time() * 1000)}")
        trinco = open(base + ".lock", "w")
        _fcntl.flock(trinco, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
        _FILA_ESTADO.update(trinco=trinco, arquivo=base + ".json")
    return _FILA_ESTADO["arquivo"]


def adotar_orfas(pasta, meu_arquivo):
    """As entradas das filas de processos MORTOS nesta pasta (o trinco delas
    está livre), que saem do disco. A fila de processo vivo não é tocada.
    Toda entrada adotada confere pelo id antes de ir (`tentativas` ≥ 1): o
    morto pode ter mandado e não ter apagado."""
    import fcntl as _fcntl
    import glob as _glob
    fora = []
    meu_trinco = (_os.path.splitext(meu_arquivo)[0] + ".lock") if meu_arquivo else ""
    for trinco in sorted(_glob.glob(_os.path.join(pasta, PREFIXO_FILA + "*.lock"))):
        if trinco == meu_trinco:
            continue
        try:
            fd = open(trinco, "a")
        except OSError:
            continue
        try:
            _fcntl.flock(fd, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
        except OSError:
            fd.close()                       # vivo: a fila é dele
            continue
        js = trinco[:-len(".lock")] + ".json"
        try:
            with open(js, encoding="utf-8") as f:
                velhas = json.load(f)
        except FileNotFoundError:
            velhas = []
        except Exception:
            fd.close()                       # ilegível: fica no disco para alguém ler
            continue
        fora += [dict(e, tentativas=max(1, int(e.get("tentativas") or 0)))
                 for e in velhas if isinstance(e, dict) and e.get("linhas")]
        fora.append({"_apagar": (js, trinco, fd)})
    return fora


def pasta_da_fila():
    """Onde a fila está gravando (para a tela de saúde). Não cria a fila."""
    try:
        if ARQUIVO_FILA or _FILA_ESTADO.get("arquivo"):
            return _os.path.dirname(_arquivo_fila())
        return _pasta_base_da_fila()
    except Exception as e:
        return f"(não consegui escolher: {type(e).__name__})"


def _salvar_fila():
    """Grava a fila inteira (sob a trava). Troca atômica: o arquivo nunca fica
    pela metade."""
    cam = _arquivo_fila()
    tmp = cam + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_FILA, f, ensure_ascii=False)
    _os.replace(tmp, cam)


def retomar_fila():
    """O que ficou na fila de um processo que morreu volta e segue para a
    planilha. Com ARQUIVO_FILA (teste), é o arquivo dele, lido uma vez; sem
    ele, as filas órfãs da pasta, de ADOTAR_A_CADA_S em ADOTAR_A_CADA_S."""
    agora = _time.time()
    if ARQUIVO_FILA:
        if _FILA_ESTADO["carregada"]:
            return
    elif agora - float(_FILA_ESTADO.get("adotou_em") or 0) < ADOTAR_A_CADA_S:
        return
    with _TRAVA_FILA:
        if ARQUIVO_FILA:
            if _FILA_ESTADO["carregada"]:
                return
            _FILA_ESTADO["carregada"] = True
            try:
                if not _os.path.exists(ARQUIVO_FILA):
                    return
                with open(ARQUIVO_FILA, encoding="utf-8") as f:
                    velhas = json.load(f)
                _FILA[:0] = [e for e in velhas if isinstance(e, dict) and e.get("linhas")]
            except Exception as e:
                _FILA_ESTADO.update(erro=f"a fila guardada no disco não abriu: {e}", erro_em=_time.time())
                return
        else:
            _FILA_ESTADO["adotou_em"] = agora
            try:
                # Procurar órfã NÃO cria a minha fila (27/12): só quem enfileira
                # tem arquivo e trinco. Antes, todo processo que lia o estoque
                # deixava um trinco — 573 no /dados de testes num dia.
                meu = _FILA_ESTADO.get("arquivo") or ""
                achadas = adotar_orfas(_os.path.dirname(meu) if meu else _pasta_base_da_fila(), meu)
            except Exception as e:
                _FILA_ESTADO.update(erro=f"não consegui ler as filas guardadas no disco: {e}",
                                    erro_em=_time.time())
                return
            novas = [e for e in achadas if "_apagar" not in e]
            if novas:
                _FILA.extend(novas)
                try:
                    _salvar_fila()           # na MINHA, antes de apagar a do morto
                except Exception as e:
                    _FILA_ESTADO.update(erro=f"a fila adotada não gravou no disco: {e}", erro_em=_time.time())
                    del _FILA[-len(novas):]
                    for e in achadas:
                        if "_apagar" in e:
                            e["_apagar"][2].close()
                    return
            for e in achadas:
                if "_apagar" in e:
                    js, trinco, fd = e["_apagar"]
                    for cam in (js, trinco):
                        try:
                            _os.remove(cam)
                        except OSError:
                            pass
                    fd.close()
    if _FILA:
        _garantir_gravador()
        _ACORDA_FILA.set()


def _normalizar_mov(linhas):
    """As linhas como `_ler` as devolveria (a mesma função, o mesmo cabeçalho)."""
    return linhas_para_dicts([COL_MOV] + [[str(l.get(c, "")) for c in COL_MOV] for l in linhas], COL_MOV)


def _aba_da_entrada(e):
    """A aba de uma entrada da fila. As de antes de 31/12 não dizem: movimento."""
    return e.get("aba") or ABA_MOV


_COLUNAS_DA_FILA = {ABA_MOV: COL_MOV, ABA_CONTADOS: COL_CONTADOS}


def enfileirar_movimentos(linhas):
    """Grava movimentos SEM esperar a planilha. Volta na hora; o gravador manda.

    Disco que não grava cai no caminho de antes (`gravar_movimentos`,
    síncrono): mais lento, mas nunca uma saída que só existe na memória."""
    return _enfileirar(ABA_MOV, linhas)


def enfileirar_contado(contagem_id, produto_id, qtd, onde, quem, quando):
    """O registro do que foi contado, PELA FILA (Triagem, 31/12: o Inventário
    gravava o contado dentro do callback do bipe, e os bipes que chegavam
    nessa espera sumiam). Mesma linha de `gravar_contado`, com `id`."""
    return _enfileirar(ABA_CONTADOS, [{"contagem": contagem_id, "produto_id": produto_id,
                                       "qtd": str(int(qtd)), "onde": onde, "quem": quem,
                                       "quando": quando, "id": _id("C")}])


def _enfileirar(aba, linhas):
    if not linhas:
        return 0
    retomar_fila()
    cols = _COLUNAS_DA_FILA[aba]
    norm = linhas_para_dicts([cols] + [[str(l.get(c, "")) for c in cols] for l in linhas], cols)
    entrada = {"linhas": norm, "tentativas": 0, "desde": _time.time()}
    if aba != ABA_MOV:
        entrada["aba"] = aba
    with _TRAVA_FILA:
        _FILA.append(entrada)
        try:
            _salvar_fila()
            no_disco = True
        except Exception:
            _FILA.remove(entrada)
            no_disco = False
    if not no_disco:
        return _anexar(aba, cols, linhas)
    _garantir_gravador()
    _ACORDA_FILA.set()
    return len(linhas)


def com_pendentes(movs):
    """Os movimentos + os que ainda estão na fila, sem repetir (pelo `id`)."""
    return com_pendentes_de(ABA_MOV, movs)


def com_pendentes_de(aba, linhas_lidas):
    """As linhas lidas de `aba` + as da fila para ela, sem repetir (pelo `id`)."""
    movs = linhas_lidas
    with _TRAVA_FILA:
        pend = [l for e in _FILA if _aba_da_entrada(e) == aba for l in e["linhas"]]
    if not pend:
        return movs
    ja = {str(m.get("id", "")).strip() for m in movs}
    fora = list(movs)
    for l in pend:
        k = str(l.get("id", "")).strip()
        if k not in ja:
            ja.add(k)
            fora.append(dict(l))
    return fora


def lote_na_fila(lote):
    with _TRAVA_FILA:
        return any(str(l.get("lote")) == str(lote) for e in _FILA
                   if _aba_da_entrada(e) == ABA_MOV for l in e["linhas"])


def fila_situacao():
    """{"bipes", "erro", "erro_em", "espera_s"} — o que a tela mostra.
    `espera_s`: há quanto tempo o mais velho da fila espera."""
    with _TRAVA_FILA:
        desde = min((float(e.get("desde") or 0) for e in _FILA), default=0.0)
        return {"bipes": len(_FILA), "erro": _FILA_ESTADO["erro"], "erro_em": _FILA_ESTADO["erro_em"],
                "espera_s": (_time.time() - desde) if _FILA and desde else 0.0}


def _enviar_da_fila(lote):
    """Manda as entradas `lote` (as primeiras da fila) numa gravação só."""
    with _TRAVA_FILA:
        for e in lote:
            e["tentativas"] = int(e.get("tentativas") or 0) + 1
        _salvar_fila()                       # MARCA ANTES DE IR À REDE (garantia 2)
        conferir = any(e["tentativas"] > 1 for e in lote)
    linhas, _ids = [], set()
    for l in (l for e in lote for l in e["linhas"]):
        k = str(l.get("id", "")).strip()
        if k and k in _ids:
            continue
        _ids.add(k)
        linhas.append(l)
    aba = _aba_da_entrada(lote[0])
    cols = _COLUNAS_DA_FILA[aba]
    a = _aba(aba, cols)
    cab = _cabecalho_gravavel(a, cols)
    todas = list(linhas)
    if conferir:
        ja = {str(x).strip() for x in a.col_values(cab.index("id") + 1)}
        linhas = [l for l in linhas if str(l.get("id", "")).strip() not in ja]
    valores = [[str(l.get(c, "")) for c in cab] for l in linhas]
    instante = _time.time()
    if valores:
        a.append_rows(valores, value_input_option="RAW")
    # TODAS vão para _ANEXADAS, inclusive as que a planilha JÁ tinha (Testador,
    # 26/12): depois de um timeout em que o Google gravou, o reenvio não as
    # manda de novo (certo) — mas, sem o registro, a fila as apagava e a
    # leitura em cache (feita ANTES da gravação) não as tinha: o bipe sumia do
    # saldo por até 2 min, e a pessoa bipava de novo. Não dobra: a soma
    # confere pelo id (`com_anexadas`).
    if todas:
        _registrar_anexadas(aba, cab, cols,
                            [[str(l.get(c, "")) for c in cab] for l in todas], instante)
        if aba != ABA_MOV:
            _limpar_cache_de(aba)      # a contagem relê: o contado aparece na próxima leitura
    with _TRAVA_FILA:
        for e in lote:
            if e in _FILA:
                _FILA.remove(e)
        try:
            _salvar_fila()
        except Exception:
            pass       # o disco ainda as tem: a volta confere pelo id e não duplica
    return len(valores)


def esvaziar_fila():
    """Manda tudo o que está na fila, agora. Erro sobe. Quantas linhas foram.
    Uma gravação por ABA, na ordem da fila: as primeiras entradas da mesma
    aba vão juntas; a seguinte, de outra aba, vai na volta seguinte."""
    total = 0
    while True:
        with _TRAVA_FILA:
            if not _FILA:
                return total
            aba = _aba_da_entrada(_FILA[0])
            lote = []
            for e in _FILA:
                if _aba_da_entrada(e) != aba:
                    break
                lote.append(e)
        total += _enviar_da_fila(lote)


def _gravador():
    """Dorme até um bipe; junta os que chegarem em ESPERA_FILA_S; manda.
    Falhou: espera e repete, até passar — a fila nunca é jogada fora."""
    falhas = 0
    while True:
        _ACORDA_FILA.wait()
        _time.sleep(ESPERA_FILA_S)
        _ACORDA_FILA.clear()
        while True:
            with _TRAVA_FILA:
                if not _FILA:
                    break
            try:
                esvaziar_fila()
            except Exception as e:
                with _TRAVA_FILA:
                    _FILA_ESTADO.update(erro=f"{type(e).__name__}: {str(e)[:160]}",
                                        erro_em=_time.time())
                _time.sleep(ESPERAS_REENVIO_FILA[min(falhas, len(ESPERAS_REENVIO_FILA) - 1)])
                falhas += 1
                continue
            falhas = 0
            with _TRAVA_FILA:
                _FILA_ESTADO.update(erro="", erro_em=0.0)


VIGIA_A_CADA_S = 180


def vigiar_fila(a_cada=None):
    """A VIGIA (Triagem, 27/12): a fila de um processo que morreu só era adotada
    quando alguém ABRIA o Estoque (`retomar_fila` mora em `carregar`). Sem
    ninguém no Estoque, o bipe de um Studio que caiu esperava. Esta thread
    adota as órfãs sozinha, logo ao nascer e de VIGIA_A_CADA_S em
    VIGIA_A_CADA_S. Uma por processo; chamá-la de novo não abre outra. Quem a
    liga é o BOOT do servidor (`servidor.py`, 30/12; o `app.py` chama de
    novo, sem abrir outra), e não o `import`: os testes importam este módulo
    e não podem adotar fila alheia."""
    with _TRAVA_FILA:
        v = _FILA_ESTADO.get("vigia")
        if v is not None and v.is_alive():
            return v
        para = _threading.Event()

        def _vigia():
            while True:
                try:
                    _FILA_ESTADO["adotou_em"] = 0.0
                    retomar_fila()
                except Exception:
                    pass             # a vigia nunca derruba ninguém; o erro fica em fila_situacao
                if para.wait(a_cada or VIGIA_A_CADA_S):
                    return
        v = _threading.Thread(target=_vigia, daemon=True, name="fila-estoque-vigia")
        _FILA_ESTADO.update(vigia=v, vigia_para=para)
        v.start()
        return v


def _garantir_gravador():
    with _TRAVA_FILA:
        t = _FILA_ESTADO["gravador"]
        if t is None or not t.is_alive():
            t = _threading.Thread(target=_gravador, daemon=True, name="fila-estoque")
            _FILA_ESTADO["gravador"] = t
            t.start()


def abrir_contagem(quem, quando):
    cid = _id("C")
    _anexar(ABA_CONTAGENS, COL_CONTAGENS, [{"id": cid, "aberta_em": quando, "aberta_por": quem}])
    return cid


def fechar_contagem(contagem_id, quem, quando):
    return _atualizar(ABA_CONTAGENS, COL_CONTAGENS, "id",
                      {contagem_id: {"fechada_em": quando, "fechada_por": quem}})


def gravar_contado(contagem_id, produto_id, qtd, onde, quem, quando):
    return _anexar(ABA_CONTADOS, COL_CONTADOS, [{"contagem": contagem_id, "produto_id": produto_id,
                                                 "qtd": str(int(qtd)), "onde": onde, "quem": quem,
                                                 "quando": quando, "id": _id("C")}])


def gravar_sku(linha):
    """Grava o SKU criado na aba do Studio (NUNCA no Controle MS)."""
    return _anexar(ABA_SKUS, COL_SKUS, [linha])


def marcar_comprado(produto_id, quem, quando):
    return _anexar(ABA_COMPRAS, COL_COMPRAS,
                   [{"produto_id": produto_id, "marcado_em": quando, "quem": quem}])


def trocas_agora():
    """A aba de trocas de AGORA, sem o cache de 2 min: resolver duas vezes a
    mesma peça tem de ver o que o primeiro clique gravou."""
    try:
        trocas.clear()
    except Exception:
        pass
    return trocas()


def gravar_trocas(linhas):
    return _anexar(ABA_TROCAS, COL_TROCAS, linhas)


def atualizar_trocas(mudancas):
    """`mudancas` = {id da troca: {coluna: valor}}."""
    return _atualizar(ABA_TROCAS, COL_TROCAS, "id", mudancas)


def gravar_codigo(linha):
    return _anexar(ABA_CODIGOS, COL_CODIGOS, [linha])


def atualizar_produtos(mudancas):
    """`mudancas` = {produto_id: {coluna: valor}}. Reescreve só as células."""
    return _atualizar(ABA_PRODUTOS, COL_PRODUTOS, "id", mudancas)


def atualizar_codigos(mudancas):
    """`mudancas` = {codigo: {coluna: valor}} — renomear um kit (Parte 4)."""
    return _atualizar(ABA_CODIGOS, COL_CODIGOS, "codigo", mudancas)


def _atualizar(nome, colunas, chave, mudancas):
    """Reescreve só as células mudadas, achando a linha pela `chave`.

    Lê a aba na hora (e não do cache): outra pessoa pode ter cadastrado
    alguma coisa desde a última leitura, e a linha certa é a de AGORA.
    """
    if not mudancas:
        return 0
    a = _aba(nome, colunas)
    valores = a.get_all_values()
    cab = [str(c).strip() for c in valores[0]] if valores else colunas
    # A COLUNA QUE A ABA AINDA NÃO TEM (12/11): o SKU nasceu depois da aba.
    # Antes, a mudança numa coluna ausente era PULADA em silêncio — o SKU
    # digitado na edição sumiria. Agora ela entra no fim do cabeçalho.
    novas = [c for m in mudancas.values() for c in m if c in colunas and c not in cab]
    if novas:
        cab2 = cabecalho_completo(cab, [c for c in colunas if c in cab or c in novas])
        if a.col_count < len(cab2):
            a.add_cols(len(cab2) - a.col_count)
        a.update(values=[cab2], range_name="A1", value_input_option="RAW")
        cab = cab2
    i_id = cab.index(chave)
    celulas = []
    import gspread.utils as _gu
    for n, linha in enumerate(valores[1:], start=2):
        pid = linha[i_id] if i_id < len(linha) else ""
        for col, val in mudancas.get(pid, {}).items():
            if col in cab:
                celulas.append({"range": _gu.rowcol_to_a1(n, cab.index(col) + 1),
                                "values": [[str(val)]]})
    if celulas:
        a.batch_update(celulas, value_input_option="RAW")
    _limpar_cache()
    return len(celulas)


def salvar_foto(dados, nome):
    """A foto no Drive, já convertida e reduzida. Devolve (file_id, erro).

    Qualquer formato entra (HEIC do iPhone inclusive) — `imagem.normalizar_imagem`
    é a porta única do Studio para isso. Depois, reduz para 800 px: a foto
    aparece pequena na tela, e uma de 10 MB atrasaria cada bipe.
    """
    import io
    import gdrive
    import imagem
    try:
        b, _mime, _ext = imagem.normalizar_imagem(dados)
        from PIL import Image
        im = Image.open(io.BytesIO(b))
        im.thumbnail((800, 800))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, format="JPEG", quality=85)
        b = buf.getvalue()
    except Exception as e:
        return "", f"não consegui abrir a foto ({e})"
    info, erro = gdrive.upload(b, f"estoque_{nome}.jpg", gdrive.pasta_estoque_id(),
                               mimetype="image/jpeg")
    if erro:
        return "", erro
    # GRAVOU, MAS NINGUÉM VÊ (dono, 17/11: «salvei a foto e não salvou»):
    # sem leitura pública o Drive não serve a miniatura, e a tela mostrava o
    # quadrado vazio sem dizer por quê. O id fica; o aviso sobe junto.
    if info.get("publico") is False:
        return info["id"], ("a foto foi gravada, mas o Drive não deixou ela pública — "
                            "a miniatura não aparece na tela")
    return info["id"], None


if __name__ == "__main__":
    _aba_real, _ler_real = _aba, _ler         # a pré-leitura pela cadeia usa os de verdade
    # A FILA DESTE TESTE É SÓ DELE (26/12): com a fila do disco, os testes em
    # paralelo (a mutação, as jornadas) comiam o bipe um do outro.
    import tempfile as _tf_iso, os as _os_iso
    globals()["ARQUIVO_FILA"] = _os_iso.path.join(_tf_iso.mkdtemp(prefix="fila_teste_"), "fila.json")
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # QUEM MAIS LÊ `_carregar_sem_cache` (18/12): a reativação do Flex
    # (`pausar_anuncios._fisico_padrao`) — a planilha de AGORA, sem o cache
    # da tela. O formato (produtos, movimentos, códigos) é o contrato dela.
    import estoque as _es_cs              # o módulo que pausar_anuncios importa (não o __main__)
    _orig_ler_cs = _es_cs._ler
    _es_cs._ler = lambda nome, cols: {
        ABA_PRODUTOS: [{"id": "P1", "sku": "PRJ-2+J", "ean": "789", "ativo": "1"}],
        ABA_MOV: [{"produto_id": "P1", "local": FISICO, "qtd": "3"},
                  {"produto_id": "P1", "local": "full_ml1", "qtd": "9"}],
        ABA_CODIGOS: []}.get(nome, [])
    try:
        import pausar_anuncios as _pa_cs
        import indice_anuncios as _ix_cs
        _l_cs = [""] * len(_ix_cs.COLUNAS)
        _l_cs[1], _l_cs[2], _l_cs[6] = "ML1", "MLB7", "prj-2+j"
        _orig_la_cs = _ix_cs.ler_aba
        _ix_cs.ler_aba = lambda: [_l_cs]
        _cs = _es_cs._carregar_sem_cache()
        _fis_cs = _pa_cs._fisico_padrao()("ml1", "MLB7", "")
    finally:
        _es_cs._ler = _orig_ler_cs
        _ix_cs.ler_aba = _orig_la_cs
    ok("_carregar_sem_cache: (produtos, movimentos, códigos), e a reativação do Flex lê o físico "
       "por ele (o Full não conta)",
       len(_cs) == 3 and _cs[0][0]["id"] == "P1" and _fis_cs == 3)

    # Código de barras: os zeros da frente ficam, o espaço sai.
    ok("limpar_codigo: tira espaço, mantém o zero da frente",
       limpar_codigo(" 0789 1234\n") == "07891234")
    ok("numero: formato brasileiro e com R$",
       numero("R$ 1.234,50") == 1234.5 and numero("18,40") == 18.4 and numero("18.4") == 18.4
       and numero("") == 0.0)

    # EAN-13: o dígito verificador confere com códigos REAIS de mercado (os
    # dois primeiros são de livros com ISBN impresso; o terceiro é o
    # exemplo da norma GS1).
    ok("digito_ean13: confere com códigos reais",
       ean13_valido("9788535902778") and ean13_valido("9780306406157")
       and ean13_valido("4006381333931") and not ean13_valido("4006381333932"))
    m = modulos_ean13("4006381333931")
    ok("modulos_ean13: 95 módulos, guardas nas pontas e no meio",
       len(m) == 95 and m.startswith("101") and m.endswith("101") and m[45:50] == "01010")
    # Cada dígito tem 2 barras e 2 espaços, e 7 módulos: a regra que todo
    # leitor usa para se achar. Se a tabela tivesse um dígito errado, um
    # deles sairia com 1 ou 3 barras.
    def _barras(c):
        return sum(1 for i, b in enumerate(c) if b == "1" and (i == 0 or c[i - 1] == "0"))
    ok("modulos_ean13: todo dígito tem 2 barras em 7 módulos",
       all(_barras(c) == 2 and len(c) == 7 for c in _L + _G + _R))
    ok("svg_ean13: com margem e com o número embaixo",
       svg_ean13("4006381333931").startswith("<svg") and ">4006381333931<" in svg_ean13("4006381333931"))
    try:
        svg_ean13("123")
        ok("svg_ean13: recusa código inválido", False)
    except ValueError:
        ok("svg_ean13: recusa código inválido", True)

    c1 = novo_codigo_interno([])
    c2 = novo_codigo_interno([c1, "7891234567895"])
    ok("novo_codigo_interno: prefixo 20, válido, e o seguinte não repete",
       c1.startswith("20") and ean13_valido(c1) and ean13_valido(c2) and c2 != c1
       and int(c2[2:12]) == int(c1[2:12]) + 1)

    # A planilha lida como TEXTO: o zero da frente sobrevive, e a coluna
    # movida à mão não troca um campo pelo outro.
    vals = [["nome", "id", "ean", "custo"], ["Bailarina", "P1", "0789000000017", "18.40"],
            ["", "", "", ""]]
    d = linhas_para_dicts(vals, COL_PRODUTOS)
    ok("linhas_para_dicts: lê pelo cabeçalho da aba, mantém o zero, pula linha vazia",
       len(d) == 1 and d[0]["ean"] == "0789000000017" and d[0]["nome"] == "Bailarina"
       and d[0]["variacao"] == "")

    # A LEITURA DE VERDADE (`_ler`), com uma aba que se comporta como o
    # gspread: `get_all_records` converte o código em número e o zero some.
    class _AbaFalsa:
        def get_all_values(self):
            return [["id", "ean"], ["P1", "0789000000011"]]

        def get_all_records(self):
            return [{"id": "P1", "ean": 789000000011}]
    _real_aba = globals()["_aba"]
    globals()["_aba"] = lambda nome, colunas: _AbaFalsa()
    try:
        _lido = _ler(ABA_PRODUTOS, COL_PRODUTOS)
    except Exception:
        _lido = []
    finally:
        globals()["_aba"] = _real_aba
    ok("_ler: o código chega da planilha com o zero da frente",
       len(_lido) == 1 and _lido[0]["ean"] == "0789000000011")

    # A GRAVAÇÃO DE VERDADE, numa aba falsa que guarda o que recebeu: as
    # colunas na ordem do cabeçalho, RAW (o código não vira número), e a
    # célula certa na edição — a linha 3 é a do segundo produto.
    class _AbaGrava:
        def __init__(self, valores):
            self.valores, self.anexado, self.celulas, self.modo = valores, [], [], None

        def get_all_values(self):
            return self.valores

        def row_values(self, n):
            return list(self.valores[n - 1]) if len(self.valores) >= n else []

        col_count = 11

        def add_cols(self, n):
            self.col_count += n

        def update(self, values=None, range_name=None, value_input_option=None):
            valores = values
            self.cabecalho_novo = valores[0]
            self.valores[0] = list(valores[0])

        def append_rows(self, linhas, value_input_option=None):
            self.anexado += linhas
            self.modo = value_input_option

        def batch_update(self, celulas, value_input_option=None):
            self.celulas += celulas
            self.modo = value_input_option
    _ab = _AbaGrava([COL_PRODUTOS, ["P1"] + [""] * 9, ["P2"] + [""] * 9])
    globals()["_aba"] = lambda nome, colunas: _ab
    try:
        _n1 = gravar_produtos([{"id": "P3", "ean": "0789000000011", "nome": "Óculos"}])
        _n2 = gravar_movimentos([])
        _n3 = atualizar_produtos({"P2": {"variacao": "Sentada"}, "PX": {"nome": "x"}})
        _n4 = gravar_codigo({"codigo": "2000000000015"})
    finally:
        globals()["_aba"] = _real_aba
    ok("gravar_produtos: na ordem das colunas, como texto (RAW)",
       _n1 == 1 and _ab.anexado[0][:2] == ["P3", "0789000000011"] and _ab.anexado[0][3] == "Óculos")
    ok("gravar_movimentos: lista vazia não toca a planilha", _n2 == 0)
    _abc = _AbaGrava([list(COL_COMPRAS)])
    globals()["_aba"] = lambda nome, colunas: _abc
    try:
        marcar_comprado("P9", "renan", "11/11/2026 16:00")
    finally:
        globals()["_aba"] = _real_aba
    _abg = _AbaGrava([list(COL_CONTAGENS)])
    _abd = _AbaGrava([list(COL_CONTADOS)])
    globals()["_aba"] = lambda nome, colunas: _abg if nome == ABA_CONTAGENS else _abd
    try:
        _cid = abrir_contagem("leo", "11/11/2026 08:00")
        _abg.valores.append(_abg.anexado[0])
        _fz = fechar_contagem(_cid, "leo", "11/11/2026 18:00")
        gravar_contado(_cid, "P1", 3.0, "Prateleira B", "my", "11/11/2026 09:00")
    finally:
        globals()["_aba"] = _real_aba
    ok("abrir_contagem / fechar_contagem / gravar_contado: grava, acha a linha (D2, E2) e a quantidade inteira",
       _cid.startswith("C") and _fz == 2
       and [c["range"] for c in _abg.celulas] == ["D2", "E2"]
       and _abd.anexado[0][:6] == [_cid, "P1", "3", "Prateleira B", "my", "11/11/2026 09:00"]
       and _abd.anexado[0][6].startswith("C"))
    ok("marcar_comprado: grava produto, quando e quem, e marcados_de lê de volta",
       _abc.anexado == [["P9", "11/11/2026 16:00", "renan"]]
       and marcados_de([dict(zip(COL_COMPRAS, _abc.anexado[0]))]) == {"P9": "11/11/2026 16:00"})
    ok("atualizar_produtos: só a célula da variação do P2 (E3), e id desconhecido não grava",
       _n3 == 1 and _ab.celulas == [{"range": "E3", "values": [["Sentada"]]}] and _ab.modo == "RAW")
    _abk = _AbaGrava([COL_CODIGOS, ["2000000000015", "kit", "Kit velho"] + [""] * 5])
    globals()["_aba"] = lambda nome, colunas: _abk
    try:
        _nk = atualizar_codigos({"2000000000015": {"nome": "Kit Embaralhador + 2 baralhos"}})
    finally:
        globals()["_aba"] = _real_aba
    ok("atualizar_codigos: acha o kit pelo código e troca só o nome (C2)",
       _nk == 1 and _abk.celulas == [{"range": "C2", "values": [["Kit Embaralhador + 2 baralhos"]]}])
    ok("gravar_codigo: uma linha", _n4 == 1 and "2000000000015" in _ab.anexado[-1])
    # A ABA VELHA: o cabeçalho de 11/11 manhã, sem `pedido` e `foto_id`. A
    # linha nova se escreve pelo cabeçalho DA ABA, e as colunas entram no fim.
    # E com duas colunas trocadas à mão (lote antes de id): escrever pela
    # ordem do código poria o id embaixo de «lote».
    _velho = ["lote", "id", "quando", "tipo", "local", "produto_id", "qtd",
              "custo_unit", "quem", "obs", "desfaz"]
    _abm = _AbaGrava([list(_velho)])
    globals()["_aba"] = lambda nome, colunas: _abm
    try:
        gravar_movimentos([{"id": "M1", "tipo": "quebra", "qtd": "-1", "pedido": "ML 9", "foto_id": "F"}])
    finally:
        globals()["_aba"] = _real_aba
    ok("_anexar: aba de cabeçalho velho ganha as colunas no fim, e a linha cai embaixo delas",
       _abm.valores[0] == _velho + ["pedido", "foto_id", "origem"] and _abm.col_count == 14
       and _abm.anexado[0][1] == "M1" and _abm.anexado[0][0] == "" and _abm.anexado[0][6] == "-1"
       and _abm.anexado[0][11:] == ["ML 9", "F", ""])
    ok("todos_os_codigos: os de produto e os gerados, para o gerador não repetir",
       todos_os_codigos([{"ean": "A"}], [{"codigo": "B"}]) == ["A", "B"])

    # A FOTO: qualquer formato entra pela porta única (`normalizar_imagem`),
    # sai JPEG de no máximo 800 px e vai para a pasta do ESTOQUE.
    import io as _io_t
    import sys as _sys_t
    import types as _types_t
    from PIL import Image as _Im
    _png = _io_t.BytesIO()
    _Im.new("RGB", (2400, 1200), (200, 30, 30)).save(_png, format="PNG")
    _enviado = {}
    _f_img = _types_t.ModuleType("imagem")
    _f_img.normalizar_imagem = lambda b: (_enviado.setdefault("normalizou", True) and b, "image/png", "png")
    _f_gd = _types_t.ModuleType("gdrive")
    _f_gd.pasta_estoque_id = lambda: "PASTA_ESTOQUE"
    _f_gd.upload = lambda b, nome, pasta, mimetype=None: (
        _enviado.update(b=b, nome=nome, pasta=pasta) or ({"id": "F1"}, None))
    _reais = {k: _sys_t.modules.get(k) for k in ("imagem", "gdrive")}
    _sys_t.modules.update(imagem=_f_img, gdrive=_f_gd)
    try:
        _fid, _err = salvar_foto(_png.getvalue(), "0789")
    finally:
        for k, v in _reais.items():
            if v is None:
                _sys_t.modules.pop(k, None)
            else:
                _sys_t.modules[k] = v
    # Gravou mas não ficou pública: o id fica e o aviso sobe (17/11).
    _f_gd.upload = lambda b, nome, pasta, mimetype=None: ({"id": "F2", "publico": False}, None)
    _sys_t.modules.update(imagem=_f_img, gdrive=_f_gd)
    try:
        _fid2, _err2 = salvar_foto(_png.getvalue(), "0789")
    finally:
        for k, v in _reais.items():
            if v is None:
                _sys_t.modules.pop(k, None)
            else:
                _sys_t.modules[k] = v
    ok("salvar_foto: gravada sem leitura pública devolve o id E o aviso",
       _fid2 == "F2" and "não deixou ela pública" in str(_err2))
    _sai = _Im.open(_io_t.BytesIO(_enviado.get("b", b"")))
    ok("salvar_foto: passa pelo conversor, sai JPEG de até 800 px, na pasta do estoque",
       _fid == "F1" and _err is None and _enviado.get("normalizou") and _sai.format == "JPEG"
       and max(_sai.size) == 800 and _enviado["pasta"] == "PASTA_ESTOQUE")

    # O caminho inteiro de um cadastro com três posições, uma entrada e o
    # desfazer — com o NOME REAL que a equipe digita (passo 13).
    prods = linhas_de_produto("7899999000061", "MBLN-06", "Bailarina  de resina (P/M) + base",
                              "18,40".replace(",", "."), [("Braço para cima", "f1"),
                                                          ("Perna estendida", ""), ("Sentada", "")],
                              "leo", "11/11/2026 14:02")
    ok("linhas_de_produto: uma linha por variação, mesmo código, ids diferentes",
       len(prods) == 3 and len({p["id"] for p in prods}) == 3
       and all(p["ean"] == "7899999000061" for p in prods) and prods[0]["custo"] == "18.40")
    ok("do_codigo: o bipe acha as três posições, com espaço no meio do bipe",
       len(do_codigo(prods, "7899 9990 00061")) == 3 and do_codigo(prods, "") == [])
    # DUPLICAR (dono, 25/11), com o nome real da equipe e extras/SKU no original.
    _orig_d = [{**x, "sku": "MBLN-06", "sku_atacado": "AT-06", "custo_atacado": "15.00",
                "eans_extras": '[{"ean": "789123", "forn": "x"}]', "fornecedor": "SAARA"}
               for x in prods]
    _cp = linhas_da_copia(_orig_d, " 2000000000046", "myrella", "25/11/2026 18:00")
    ok("duplicar: uma linha por variação, ids e código novos, « - CÓPIA», sem SKU nem extras",
       len(_cp) == 3 and not ({c["id"] for c in _cp} & {x["id"] for x in prods})
       and all(c["ean"] == "2000000000046" and c["eans_extras"] == "" and c["sku"] == ""
               and c["sku_atacado"] == "" for c in _cp)
       and _cp[0]["nome"] == "Bailarina de resina (P/M) + base - CÓPIA"
       and [c["variacao"] for c in _cp] == ["Braço para cima", "Perna estendida", "Sentada"]
       and _cp[0]["foto_id"] == "f1" and _cp[0]["custo"] == "18.40" and _cp[0]["custo_atacado"] == "15.00"
       and _cp[0]["fornecedor"] == "SAARA" and _cp[0]["registrado_por"] == "myrella"
       and set(_cp[0]) == set(COL_PRODUTOS)
       and nome_da_copia(_cp[0]["nome"]) == _cp[0]["nome"]
       and do_codigo(prods + _cp, "2000000000046") == _cp)
    # TROCA NO FORNECEDOR (dono, 25/11), pela cadeia: produto e entrada de
    # verdade; 5 vão ao fornecedor; volta 2 trocada, 2 reembolsadas, 1 não.
    _tp = linhas_de_produto("7908045161706", "AP34981-3", "Porta 3 Relógios (P) + Jóias?", 40,
                            [("Preto", "")], "l", "x", sku="MS-1", custo_atacado=30)
    _tm = (linhas_de_entrada([(_tp[0], 3)], "l", "x")
           + linhas_de_entrada([(_tp[0], 4)], "l", "x", origem=ATACADO))
    _tr, _tmv = linhas_de_troca(_tp[0], 5, "leo", "25/11/2026 10:00", "tampa trincada", movs=_tm)
    _s0 = saldos(_tm + _tmv)
    ok("troca: as 5 saem do físico, varejo primeiro (3 varejo + 2 atacado), uma linha por origem",
       _s0.get((_tp[0]["id"], FISICO)) == 2 and [(t["origem"], t["qtd"]) for t in _tr]
       == [(VAREJO, "3"), (ATACADO, "2")] and all(t["obs"] == "tampa trincada" for t in _tr)
       and all(m["tipo"] == TROCA_ENVIO for m in _tmv))
    _t1 = dict(_tr[0])
    _mu1, _mv1, _e1 = resolver_troca(_t1, 2, TROCADO, "leo", "x")
    _t1.update(_mu1)
    _mu2, _mv2, _e2 = resolver_troca(_t1, 1, NAO_TROCADO, "leo", "25/11/2026 11:00")
    _t1.update(_mu2)
    _t2 = dict(_tr[1])
    _mu3, _mv3, _e3 = resolver_troca(_t2, 2, REEMBOLSADO, "leo", "x")
    _t2.update(_mu3)
    _s1 = saldos(_tm + _tmv + _mv1 + _mv2 + _mv3)
    _bx = baixas_do_mes(_tm + _tmv + _mv1 + _mv2 + _mv3, 2026, 11)
    ok("troca: trocada VOLTA ao físico; não trocada não muda o saldo e é QUEBRA; reembolsada some",
       not (_e1 or _e2 or _e3) and _s1.get((_tp[0]["id"], FISICO)) == 4
       and [m["tipo"] for m in _mv2] == [TROCA_VOLTA, QUEBRA] and _mv3 == []
       and pendente_da_troca(_t1) == 0 and pendente_da_troca(_t2) == 0
       and total_reembolsado([_t1, _t2]) == 60.0 and abs(_bx["por_motivo"][QUEBRA] - 40.0) < 0.01)
    ok("troca: não deixa resolver mais do que está no fornecedor, nem zero",
       resolver_troca(_tr[0], 4, TROCADO, "l", "x")[2] == "só 3 peça(s) desta troca ainda estão no fornecedor."
       and resolver_troca(_tr[0], 0, TROCADO, "l", "x")[2] == "escolha a quantidade.")
    # A troca vai para a aba DELA, e a resolução reescreve a linha pelo id.
    _abt = _AbaGrava([list(COL_TROCAS)])
    _abt2 = _AbaGrava([list(COL_TROCAS), [_tr[0].get(c, "") for c in COL_TROCAS]])
    _nomes_t = []
    _real_aba_t = globals()["_aba"]
    try:
        globals()["_aba"] = lambda nome, colunas: (_nomes_t.append(nome) or _abt)
        _nt = gravar_trocas(_tr)
        globals()["_aba"] = lambda nome, colunas: (_nomes_t.append(nome) or _abt2)
        _ut = atualizar_trocas({_tr[0]["id"]: {"trocado": "2"}})
    finally:
        globals()["_aba"] = _real_aba_t
    ok("gravar_trocas / atualizar_trocas: na aba estoque_trocas; a resolução acha a linha pelo id",
       _nt == 2 and len(_abt.anexado) == 2 and _abt.anexado[0][0] == _tr[0]["id"]
       and _nomes_t == [ABA_TROCAS, ABA_TROCAS] and _ut == 1
       and {"range": f"{chr(65 + COL_TROCAS.index('trocado'))}2", "values": [["2"]]} in _abt2.celulas)
    # A TRAVA DE PREÇO (dono, 25/11), pela cadeia: produto cadastrado só como
    # atacado (linhas_de_produto com SKU e custo de atacado, sem os de varejo).
    _pa_t = linhas_de_produto("7908045161706", "AP34981-3", "Porta 3 Relógios (P) + Jóias?", 0,
                              [("Preto", ""), ("Marrom", "")], "l", "x",
                              sku_atacado="ms-5396", custo_atacado=53.96)
    _pa_t = [{**v, "custo": ""} for v in _pa_t]
    ok("falta_preco: só atacado → varejo falta SKU e custo; atacado completo passa",
       falta_preco(_pa_t[0], VAREJO) == "SKU de varejo e custo de varejo"
       and falta_preco(_pa_t[0], ATACADO) == ""
       and falta_preco({**_pa_t[0], "sku": "MS-1", "custo": "0"}, VAREJO) == "custo de varejo")
    _ma_t = (linhas_de_entrada([(_pa_t[0], 20), (_pa_t[1], 29)], "l", "x", origem=ATACADO)
             + linhas_de_entrada([(_pa_t[1], 3)], "l", "x", origem=VAREJO))
    _al_t = sem_preco_no_estoque(_pa_t, _ma_t)
    ok("sem_preco_no_estoque: acusa só a variação que TEM peça na origem sem preço",
       [(nome_completo(p), o, q) for p, o, _f, q in _al_t] == [(nome_completo(_pa_t[1]), VAREJO, 3)])
    # O MESMO PRODUTO COM DOIS CÓDIGOS (dono, 25/11), pela cadeia: produto de
    # verdade (linhas_de_produto), variação de quantidade de verdade.
    _cp = linhas_de_produto("7908045137473", "AP508K", "Porta 2 Relógio + Jóias", 10,
                            [("Rosa", ""), ("Azul (G)", "")], "l", "x")
    _co = linhas_de_produto("7891234567895", "X1", "Outro", 5, [("", "")], "l", "x")
    _cq = [linha_de_codigo("2000000000015", "quantidade", "Pacote com 2", "7908045137473",
                           {_cp[0]["id"]: 2}, "l", "x")]
    _todos_c = _cp + _co
    _m1, _q1, _e1 = mudanca_de_codigos(_cp, _todos_c, _cq, novo_extra=" 7908 0451 99999 ",
                                       forn_extra="AP508K-B")
    _cp2 = [{**v, **_m1[v["id"]]} for v in _cp]
    ok("código extra: grava nas DUAS variações, com o código do fornecedor, e o bipe dele acha o produto",
       not _e1 and _q1 == {} and len(do_codigo(_cp2 + _co, "7908045199999")) == 2
       and len(do_codigo(_cp2 + _co, "7908045137473")) == 2
       and extras_do_produto(_cp2[1]) == [{"ean": "7908045199999", "forn": "AP508K-B"}]
       and "7908045199999" in todos_os_codigos(_cp2 + _co, _cq))
    _sem = linhas_de_produto("7908045137473", "AP508K", "Porta 2 Relógio + Jóias", 10, [("Verde", "")], "l", "x")
    ok("código extra: a variação criada DEPOIS, sem os extras, também vem no bipe do extra",
       len(do_codigo(_cp2 + _co + _sem, "7908045199999")) == 3)
    _m2, _q2, _e2 = mudanca_de_codigos(_cp2, _cp2 + _co, _cq, novo_principal="7908045100000")
    ok("trocar o principal: muda nas variações, mantém o extra e leva junto a variação de quantidade",
       not _e2 and all(m["ean"] == "7908045100000" for m in _m2.values())
       and _q2 == {"2000000000015": {"produto_ean": "7908045100000"}}
       and "7908045199999" in _m2[_cp[0]["id"]]["eans_extras"])
    ok("código de OUTRO produto ou de kit/quantidade é recusado, e o produto não muda",
       mudanca_de_codigos(_cp, _todos_c, _cq, novo_extra="7891234567895")[2]
       == "o código 7891234567895 já é de «Outro»."
       and "kit ou variação de quantidade" in mudanca_de_codigos(_cp, _todos_c, _cq, novo_principal="2000000000015")[2]
       and mudanca_de_codigos(_cp, _todos_c, _cq, novo_extra="7908045137473")[2]
       == "o código 7908045137473 já é deste produto.")
    _m3, _q3, _e3 = mudanca_de_codigos(_cp2, _cp2 + _co, _cq, remover=["7908045199999"])
    _m4, _q4, _e4 = mudanca_de_codigos(_cp2, _cp2 + _co, _cq, novo_principal="7908045199999")
    ok("tirar o extra volta a um código só; promover o extra a principal não duplica",
       not _e3 and all(m["eans_extras"] == "" for m in _m3.values())
       and not _e4 and _m4[_cp[0]["id"]] == {"ean": "7908045199999", "eans_extras": ""}
       and mudanca_de_codigos(_cp, _todos_c, _cq) == ({}, {}, "")
       and extras_do_produto({"eans_extras": "lixo"}) == [])
    # VÁRIOS DE UMA VEZ (dono, 26/11): uma cor, um código, todos no mesmo cadastro.
    _m5, _q5, _e5 = mudanca_de_codigos(_cp, _todos_c, _cq, novo_extra="7908045108466",
                                       mais=[("7908045108459", ""), (" 7908045108442 ", "AP22855-C"), ("", "")])
    _cp5 = [{**v, **_m5[v["id"]]} for v in _cp] if _m5 else _cp
    ok("vários códigos extras no mesmo salvar: todos gravam, e bipar QUALQUER um acha o produto",
       not _e5 and [x["ean"] for x in extras_do_produto(_cp5[0])]
       == ["7908045108466", "7908045108459", "7908045108442"]
       and all(len(do_codigo(_cp5 + _co, c)) == 2 for c in ("7908045108466", "7908045108459", "7908045108442")))
    ok("vários de uma vez: o mesmo código repetido na lista é recusado, e nada muda",
       mudanca_de_codigos(_cp, _todos_c, _cq, novo_extra="7908045108466",
                          mais=[("7908045108466", "")]) == ({}, {}, "o código 7908045108466 já é deste produto."))
    ent = linhas_de_entrada([(prods[0], 6), (prods[1], 0), (prods[2], 6)], "leo", "11/11/2026 14:03")
    ok("linhas_de_entrada: quantidade zero não grava, o lote é um só",
       len(ent) == 2 and len({e["lote"] for e in ent}) == 1 and ent[0]["qtd"] == "6")
    s = saldos(ent)
    ok("saldos: soma por produto e por local",
       s[(prods[0]["id"], FISICO)] == 6 and (prods[1]["id"], FISICO) not in s)
    des = linhas_que_desfazem(ent[0]["lote"], ent, "leo", "11/11/2026 14:05")
    s2 = saldos(ent + des)
    ok("linhas_que_desfazem: devolve tudo, e não apaga a entrada",
       len(des) == 2 and s2[(prods[0]["id"], FISICO)] == 0 and s2[(prods[2]["id"], FISICO)] == 0)
    ok("linhas_que_desfazem: desfazer duas vezes não devolve em dobro",
       linhas_que_desfazem(ent[0]["lote"], ent + des, "leo", "x") == [])
    ok("lotes_desfeitos: o lote da entrada, e só ele",
       lotes_desfeitos(ent + des) == {ent[0]["lote"]} and lotes_desfeitos(ent) == set())
    lt = ultimos_lotes(ent + des, ENTRADA)
    ok("ultimos_lotes: o lote desfeito aparece marcado",
       len(lt) == 1 and lt[0]["desfeito"] and len(lt[0]["linhas"]) == 2)

    k = linha_de_codigo(c1, "quantidade", "Kit com 3 (1 de cada)", "7899999000061",
                        {p["id"]: 1 for p in prods}, "leo", "x")
    ok("codigo gerado: a receita volta igual, e não é produto",
       itens_do_codigo(k) == {p["id"]: 1 for p in prods}
       and codigo_gerado([k], c1) is k and do_codigo(prods, c1) == [])
    ok("nome_completo: nome · variação",
       nome_completo(prods[0]) == "Bailarina  de Resina (P/M) + Base · Braço para Cima")
    # Dono, 13/11: primeira letra maiúscula. Os nomes reais da equipe.
    ok("capitalizar: caixa alta vira Título, a ligação fica minúscula, medida e sigla ficam",
       capitalizar("JOGO DE DARDO MAGNÉTICO 46cm") == "Jogo de Dardo Magnético 46cm"
       and capitalizar("MARROM E VERDE") == "Marrom e Verde"
       and capitalizar("porta 2 relógio + jóias") == "Porta 2 Relógio + Jóias"
       and capitalizar("Mini Yoga · conjunto (P/M) MS-3500") == "Mini Yoga · Conjunto (P/M) MS-3500"
       and capitalizar("de pé") == "De Pé" and capitalizar("") == "")

    # SAÍDA (Parte 2): cada bipe é uma unidade; o código com vários modelos
    # pergunta; o código gerado tira a receita; o Full soma do outro lado.
    _k3 = linha_de_codigo("2000000000022", "quantidade", "Kit com 3", "7899999000061",
                          {p["id"]: 1 for p in prods}, "leo", "x")
    _it, _var = itens_do_bipe(prods, [_k3], "2000000000022")
    ok("itens_do_bipe: código gerado tira 1 de cada posição, sem perguntar",
       sorted(q for _p, q in _it) == [1, 1, 1] and _var == [])
    _it, _var = itens_do_bipe(prods, [_k3], "7899999000061")
    ok("itens_do_bipe: código com 3 modelos não tira nada e devolve os modelos",
       _it == [] and len(_var) == 3)
    _um = linhas_de_produto("4006381333931", "", "Embaralhador", 42, [("", "")], "leo", "x")
    _it, _var = itens_do_bipe(_um, [], "4006381333931")
    ok("itens_do_bipe: código de um produto só tira 1", _it == [(_um[0], 1)] and _var == [])
    ok("itens_do_bipe: desconhecido não tira nada", itens_do_bipe(_um, [], "123") == ([], []))
    _v = linhas_de_saida([(_um[0], 2)], VENDA, "leo", "x")
    _f = linhas_de_saida([(_um[0], 1)], ENVIO_FULL, "leo", "x", full="full_ml1")
    _s = saldos(linhas_de_entrada([(_um[0], 10)], "leo", "x") + _v + _f)
    ok("linhas_de_saida: venda tira do físico; Full tira do físico e soma no Full",
       _s[(_um[0]["id"], FISICO)] == 7 and _s[(_um[0]["id"], "full_ml1")] == 1
       and len(_f) == 2 and len({l["lote"] for l in _f}) == 1)
    _d = linhas_que_desfazem(_f[0]["lote"], _f, "leo", "y")
    _s2 = saldos(_f + _d)
    ok("desfazer o envio ao Full devolve os dois lados",
       _s2[(_um[0]["id"], FISICO)] == 0 and _s2[(_um[0]["id"], "full_ml1")] == 0)
    try:
        linhas_de_saida([(_um[0], 1)], ENVIO_FULL, "leo", "x")
        ok("linhas_de_saida: envio ao Full sem dizer qual é recusado", False)
    except ValueError:
        ok("linhas_de_saida: envio ao Full sem dizer qual é recusado", True)
    _s4 = saldos(linhas_de_saida([(_um[0], 2)], ENVIO_FULL, "l", "x", full="full_ml1")
                 + linhas_de_saida([(_um[0], 3)], ENVIO_FULL, "l", "x", full="full_shopee2")
                 + linhas_de_entrada([(_um[0], 4)], "l", "x", local="full_ml4"))
    ok("no_full: soma os Full de todas as contas, e cada um fica separado do físico",
       no_full(_s4, _um[0]["id"]) == 9 and _s4[(_um[0]["id"], FISICO)] == -5
       and _s4[(_um[0]["id"], "full_shopee2")] == 3 and eh_full("full_shopee1") and not eh_full(FISICO))
    ok("codigos_da_janela: os códigos gerados do mesmo produto",
       codigos_da_janela(prods, [_k3]) == [_k3] and codigos_da_janela(_um, [_k3]) == [])

    # QUEBRA · DESCARTE · DOAÇÃO · DEVOLUÇÃO (Parte 3).
    _e = linhas_de_entrada([(_um[0], 10)], "leo", "05/11/2026 09:00")
    _qb = linhas_de_baixa(_um[0], 1, QUEBRA, "leo", "11/11/2026 14:00", obs="caiu")
    _dv_bom = linhas_de_baixa(_um[0], 2, DEVOLUCAO, "my", "11/11/2026 15:00", volta=True, pedido="ML 1")
    _dv_ruim = linhas_de_baixa(_um[0], 1, DEVOLUCAO, "my", "10/11/2026 15:00", volta=False)
    _doa_full = linhas_de_baixa(_um[0], 1, DOACAO, "leo", "09/11/2026 10:00", local="full_ml2")
    _s3 = saldos(_e + _qb + _dv_bom + _dv_ruim + _doa_full)
    ok("linhas_de_baixa: quebra tira, devolução boa soma, devolução ruim não mexe, doação do Full",
       _s3[(_um[0]["id"], FISICO)] == 10 - 1 + 2 and _s3[(_um[0]["id"], "full_ml2")] == -1)
    _bm = baixas_do_mes(_e + _qb + _dv_bom + _dv_ruim + _doa_full
                        + linhas_de_baixa(_um[0], 5, QUEBRA, "leo", "30/10/2026 10:00"), 2026, 11)
    ok("baixas_do_mes: perda a custo por motivo, só do mês, devolução boa conta peças",
       _bm["por_motivo"] == {QUEBRA: 42.0, DESCARTE: 42.0, DOACAO: 42.0} and _bm["voltaram"] == 2
       and _bm["perda"] == 126.0 and len(_bm["lotes"]) == 4
       and _bm["lotes"][0][0]["quando"] == "11/11/2026 15:00")
    _mesmo_min = [linhas_de_baixa(_um[0], 1, QUEBRA, "leo", "11/11/2026 14:00", obs=str(i))
                  for i in range(3)]
    ok("baixas_do_mes: no mesmo minuto, a gravada por último fica em cima",
       [ls[0]["obs"] for ls in baixas_do_mes(sum(_mesmo_min, []), 2026, 11)["lotes"]] == ["2", "1", "0"])
    _dz = linhas_que_desfazem(_qb[0]["lote"], _qb, "leo", "x")
    ok("baixas_do_mes: a quebra desfeita sai da perda",
       baixas_do_mes(_qb + _dz, 2026, 11)["perda"] == 0)
    # KITS (Parte 4): o item mais curto manda, e o que zerou é o que falta.
    _sk = {("A", FISICO): 11, ("B", FISICO): 30, ("C", FISICO): 1}
    ok("da_para_montar: o item mais curto manda (2 de C por kit, só 1 em estoque → 0, falta C)",
       da_para_montar({"A": 1, "B": 2}, _sk) == (11, []) and da_para_montar({"A": 1, "C": 2}, _sk) == (0, ["C"])
       and da_para_montar({}, _sk) == (0, []) and da_para_montar({"Z": 1}, _sk) == (0, ["Z"]))
    ok("custo_da_receita: soma a custo",
       custo_da_receita({"A": 1, "B": 2}, {"A": {"custo": "42.00"}, "B": {"custo": "4,90"}}) == 51.8)
    # PAINEL (Parte 5): idade do registro, faixas, Full separado, e a lista
    # do Renan entrando e saindo sozinha.
    import datetime as _dtp
    _hoje = _dtp.date(2026, 11, 11)
    _pp = (linhas_de_produto("1", "", "Óculos aviador", 15, [("", "")], "l", "01/05/2026 10:00")
           + linhas_de_produto("2", "", "Glass Chess", 60, [("", "")], "l", "20/07/2026 10:00")
           + linhas_de_produto("3", "", "Leão", 10, [("", "")], "l", "05/11/2026 10:00")
           + linhas_de_produto("4", "", "Mini Yoga", 12.9, [("", "")], "l", "05/11/2026 10:00"))
    _mm = (linhas_de_entrada([(_pp[0], 40), (_pp[1], 9), (_pp[2], 3), (_pp[3], 1)], "l", "05/11/2026 10:00")
           + linhas_de_saida([(_pp[2], 1)], ENVIO_FULL, "l", "06/11/2026 10:00", full="full_shopee1")
           + linhas_de_saida([(_pp[3], 2)], VENDA, "l", "10/11/2026 10:00"))
    _pn = painel(_pp, _mm, _hoje)
    ok("painel: valor físico e Full a custo; o Mini Yoga negativo não entra no valor",
       _pn["valor_fisico"] == 40 * 15 + 9 * 60 + 2 * 10 and _pn["valor_full"] == 10
       and _pn["pecas_full"] == 1 and _pn["produtos"] == 3
       and [l["por_full"] for l in _pn["linhas"] if l["produto"]["nome"] == "Leão"] == [{"full_shopee1": 1}])
    ok("painel: 6 meses é crítico, 4 meses é atenção, e o recém-chegado não está parado",
       _pn["faixas"] == {"ok": 30.0, "atencao": 540.0, "critico": 600.0}
       and [l["produto"]["nome"] for l in _pn["parados"]] == ["Óculos aviador", "Glass Chess"]
       and _pn["valor_parado"] == 1140.0)
    ok("painel: última saída por produto",
       {l["produto"]["nome"]: l["ultima_saida"] for l in _pn["linhas"]}["Mini Yoga"] == _dtp.date(2026, 11, 10))
    _kp = linha_de_codigo("2000000000039", "kit", "Kit Pôquer", "", {_pp[1]["id"]: 10}, "l", "x")
    _lc = lista_de_compra(_pp, _mm, [_kp], {})
    ok("lista_de_compra: vendeu sem estoque (faltam 1) e o item que trava o kit",
       {(l["produto"]["nome"], l["motivo"]) for l in _lc}
       == {("Mini Yoga", "vendeu sem estoque · faltam 1"), ("Glass Chess", "trava o kit «Kit Pôquer»")})
    _mm2 = _mm + linhas_de_entrada([(_pp[3], 5)], "l", "11/11/2026 09:00")
    _lc2 = lista_de_compra(_pp, _mm2, [], marcados_de([{"produto_id": _pp[3]["id"], "marcado_em": "x"}]))
    ok("lista_de_compra: a entrada tira o produto da lista sozinha", _lc2 == [])
    ok("lista_de_compra: a marca de comprado aparece enquanto está na lista",
       lista_de_compra(_pp, _mm, [], {_pp[3]["id"]: "x"})[0]["comprado"])
    ok("faixa_de_idade: as bordas de 3 e 5 meses",
       [faixa_de_idade(d) for d in (None, 90, 91, 151, 152)] == ["ok", "ok", "atencao", "atencao", "critico"])
    # CONTAGEM (Parte 6): duas pessoas, o mesmo produto em dois lugares soma;
    # o que ninguém contou não zera; o ajuste põe o físico no contado.
    _cc = [{"id": "C1", "fechada_em": "x"}, {"id": "C2", "fechada_em": ""}]
    ok("contagem_aberta: a sem data de fechamento", contagem_aberta(_cc)["id"] == "C2"
       and contagem_aberta(_cc[:1]) is None)
    _ct = [{"contagem": "C2", "produto_id": _pp[0]["id"], "qtd": "30", "onde": "A", "quem": "leo"},
           {"contagem": "C2", "produto_id": _pp[0]["id"], "qtd": "6", "onde": "B", "quem": "my"},
           {"contagem": "C2", "produto_id": _pp[1]["id"], "qtd": "9", "onde": "B", "quem": "my"},
           {"contagem": "C1", "produto_id": _pp[1]["id"], "qtd": "99", "onde": "B", "quem": "my"}]
    ok("contado_por_produto: soma os dois lugares, e só desta contagem",
       contado_por_produto(_ct, "C2") == {_pp[0]["id"]: 36, _pp[1]["id"]: 9})
    ok("quem_contou: por pessoa e lugar", quem_contou(_ct, "C2")[("my", "B")] == 15)
    _fc = fechamento(_pp, _mm, _ct, "C2")
    ok("fechamento: óculos 40 → 36 é diferença; Glass Chess bateu; os outros não foram contados",
       _fc["bateu"] == 1 and _fc["diferenca"] == 1 and _fc["valor"] == -60.0
       and {l["produto"]["nome"] for l in _fc["nao_contados"]} == {"Leão", "Mini Yoga"})
    _aj = linhas_de_ajuste(_fc, "leo", "11/11/2026 18:00", "C2")
    _sa = saldos(_mm + _aj)
    ok("linhas_de_ajuste: o físico vira o contado, e o não contado fica como estava",
       len(_aj) == 1 and _sa[(_pp[0]["id"], FISICO)] == 36 and _sa[(_pp[2]["id"], FISICO)] == 2
       and _sa[(_pp[3]["id"], FISICO)] == -1)
    ok("FULLS e NOME_LOCAL: as seis contas do Bling, todas Full, e o nome de cada local",
       list(FULLS) == ["full_ml1", "full_ml2", "full_ml3", "full_ml4", "full_shopee1", "full_shopee2"]
       and all(eh_full(k) for k in FULLS) and NOME_LOCAL[FISICO] == "físico"
       and NOME_LOCAL["full_shopee2"] == "Full Shopee 2" and NOME_LOCAL[FULL] == "Full (sem conta)")
    ok("ativos: o produto desativado sai, o sem coluna fica",
       [p["id"] for p in ativos([{"id": "a", "ativo": "1"}, {"id": "b", "ativo": "0"}, {"id": "c"}])] == ["a", "c"])
    ok("PERDAS: quebra, descarte e doação — devolução NÃO é perda por si",
       PERDAS == (QUEBRA, DESCARTE, DOACAO) and DEVOLUCAO not in PERDAS)
    ok("cabecalho_completo: coluna nova entra no fim, a ordem velha fica",
       cabecalho_completo(["id", "lote", "x"], ["id", "pedido", "lote"]) == ["id", "lote", "x", "pedido"])
    try:
        linhas_de_baixa(_um[0], 1, "roubo", "leo", "x")
        ok("linhas_de_baixa: motivo desconhecido é recusado", False)
    except ValueError:
        ok("linhas_de_baixa: motivo desconhecido é recusado", True)

    # ── ATACADO E VAREJO (dono, 12/11) ──────────────────────────────────────
    # 2 de varejo a R$ 35 e 5 de atacado a R$ 28. A venda de 3 tira os 2 do
    # varejo e 1 do atacado — "quando zerar as unidades cadastradas no
    # varejo, ele volta a debitar as unidades do atacado".
    _pa = linhas_de_produto("789", "AT-1", "Porta 2 Relógio + Jóias", 35, [("", "")], "l", "x",
                            sku="ms-3500", sku_atacado="MS-2800", custo_atacado="28")[0]
    ok("linhas_de_produto: SKU normalizado e custo do atacado",
       _pa["sku"] == "MS-3500" and _pa["sku_atacado"] == "MS-2800" and _pa["custo_atacado"] == "28.00")
    ok("custo_de: varejo, atacado, e atacado sem custo cai no do varejo",
       custo_de(_pa) == 35 and custo_de(_pa, ATACADO) == 28
       and custo_de({**_pa, "custo_atacado": ""}, ATACADO) == 35)
    _ea = (linhas_de_entrada([(_pa, 2)], "l", "x")
           + linhas_de_entrada([(_pa, 5)], "l", "x", origem=ATACADO))
    ok("linhas_de_entrada: a origem e o custo DELA vão na linha",
       [(m["origem"], m["custo_unit"]) for m in _ea] == [(VAREJO, "35.00"), (ATACADO, "28.00")])
    _sv = linhas_de_saida([(_pa, 3)], VENDA, "l", "x", movs=_ea)
    ok("linhas_de_saida: VAREJO primeiro, depois atacado, cada um com o seu custo",
       sorted((m["origem"], m["qtd"], m["custo_unit"]) for m in _sv)
       == [(ATACADO, "-1", "28.00"), (VAREJO, "-2", "35.00")])
    _so = saldos_por_origem(_ea + _sv)
    ok("saldos_por_origem: sobra 0 de varejo e 4 de atacado; o total segue em saldos",
       _so[(_pa["id"], FISICO, VAREJO)] == 0 and _so[(_pa["id"], FISICO, ATACADO)] == 4
       and saldos(_ea + _sv)[(_pa["id"], FISICO)] == 4)
    _sv2 = linhas_de_saida([(_pa, 2)], VENDA, "l", "x", movs=_ea + _sv)
    ok("linhas_de_saida: varejo zerado, a próxima venda sai toda do atacado",
       [(m["origem"], m["qtd"]) for m in _sv2] == [(ATACADO, "-2")])
    _sf = linhas_de_saida([(_pa, 3)], ENVIO_FULL, "l", "x", full="full_ml1", movs=_ea)
    _sof = saldos_por_origem(_ea + _sf)
    ok("linhas_de_saida (Full): a peça leva a origem para o Full",
       _sof[(_pa["id"], "full_ml1", VAREJO)] == 2 and _sof[(_pa["id"], "full_ml1", ATACADO)] == 1)
    _sd = linhas_que_desfazem(_sv[0]["lote"], _ea + _sv, "l", "y")
    _sod = saldos_por_origem(_ea + _sv + _sd)
    ok("linhas_que_desfazem: o desfazer devolve cada peça à SUA origem",
       _sod[(_pa["id"], FISICO, VAREJO)] == 2 and _sod[(_pa["id"], FISICO, ATACADO)] == 5)
    ok("linhas_de_saida: sem estoque nenhum, sai do varejo e ele fica negativo",
       [(m["origem"], m["qtd"]) for m in linhas_de_saida([(_pa, 1)], VENDA, "l", "x")] == [(VAREJO, "-1")])
    _sk = linhas_de_saida([(_pa, 1), (_pa, 2)], VENDA, "l", "x", movs=_ea)
    ok("linhas_de_saida: o mesmo produto duas vezes no lote vê o que o primeiro já tirou",
       sorted((m["origem"], m["qtd"]) for m in _sk) == [(ATACADO, "-1"), (VAREJO, "-1"), (VAREJO, "-1")])
    _bq = linhas_de_baixa(_pa, 3, QUEBRA, "l", "x", movs=_ea)
    ok("linhas_de_baixa: a quebra tira do varejo primeiro, e a perda vale pelo custo de cada um",
       sorted((m["origem"], m["qtd"], m["custo_unit"]) for m in _bq)
       == [(ATACADO, "-1", "28.00"), (VAREJO, "-2", "35.00")]
       and baixas_do_mes([{**m, "quando": "12/11/2026 10:00"} for m in _bq], 2026, 11)["perda"] == 98.0)
    _aj2 = linhas_de_ajuste({"linhas": [{"produto": _pa, "dif": -3}]}, "l", "x", "C9", movs=_ea)
    ok("linhas_de_ajuste: faltou na contagem, sai do varejo primeiro",
       sorted((m["origem"], m["qtd"]) for m in _aj2) == [(ATACADO, "-1"), (VAREJO, "-2")])
    import datetime as _dta
    _pn2 = painel([_pa], _ea, _dta.date(2026, 11, 12))
    ok("painel: o valor é peça a peça pelo custo da origem (2×35 + 5×28 = 210)",
       _pn2["valor"] == 210 and _pn2["linhas"][0]["varejo"] == 2 and _pn2["linhas"][0]["atacado"] == 5)
    ok("origem_de: linha antiga sem origem é varejo", origem_de({"qtd": "1"}) == VAREJO)

    # ── SKU: a CADEIA REAL (passo 6 do @) ────────────────────────────────────
    # Um .xlsx de verdade, lido por `controle_ms.ler` — o mesmo caminho da
    # produção. O custo chega como NÚMERO do openpyxl, e uma linha com texto
    # "R$ 12,90" mostra que os dois tipos entram. O SKU da equipe vem com
    # minúscula e espaço sobrando, e o produto é o nome real com + e acento.
    import io as _io
    import openpyxl as _ox
    import controle_ms as _cms
    _wb = _ox.Workbook()
    _ws = _wb.active
    _ws.title = "PREÇO DE CUSTO."
    _ws.append(["DATA", "SKU", "PRODUTO", "QUANTIDADE", "CUSTO"])
    _ws.append(["01/10/2026", "MS-3500", "Porta 2 Relógio + Jóias", 1, 35.0])
    _ws.append(["02/10/2026", "MS-9000", "Kit (3) baralhos?", 3, 90])
    _ws.append(["03/10/2026", " ms-1290 ", "Álbum  de fotos", 1, "R$ 12,90"])
    _ws.append(["04/10/2026", "MS-3500", "Porta 2 Relógio + Jóias", 1, 36.5])
    _ws.append(["05/10/2026", "", "linha sem SKU", 1, 10])
    _bf = _io.BytesIO()
    _wb.save(_bf)
    _bytes_real = _cms._bytes_do_arquivo
    _cms._bytes_do_arquivo = lambda: (_bf.getvalue(), "")
    try:
        _tab, _err = _tabela_de_sku_sem_cache()
    finally:
        _cms._bytes_do_arquivo = _bytes_real
    ok("tabela_de_sku (cadeia real, .xlsx → controle_ms.ler): número e texto, SKU repetido fica com o de baixo",
       not _err and _tab.get("MS-3500", {}).get("custo") == 36.5 and _tab["MS-1290"]["custo"] == 12.9
       and _tab["MS-9000"]["qtd"] == 3 and "" not in _tab and len(_tab) == 3)
    ok("consulta_sku: acha com minúscula e espaço, e traz o custo",
       consulta_sku(_tab, "  ms-3500") == {"achou": True, "custo": 36.5, "aviso": ""})
    _pac = consulta_sku(_tab, "MS-9000")
    ok("consulta_sku: SKU de PACOTE avisa para usar o da unidade",
       _pac["achou"] and "pacote de 3" in _pac["aviso"] and "UNIDADE" in _pac["aviso"])
    _nao = consulta_sku(_tab, "MS-0001")
    ok("consulta_sku: SKU que a planilha ainda não tem vale com o custo digitado",
       not _nao["achou"] and "vale o custo digitado" in _nao["aviso"])
    ok("aba_de_sku: aceita com e sem acento, maiúscula ou não",
       aba_de_sku(["X", "PRECO  DE CUSTO"]) == "PRECO  DE CUSTO" and aba_de_sku(["HISTÓRICO SKU", "PREÇO DE CUSTO."]) == "PREÇO DE CUSTO."
       and aba_de_sku(["SKU"]) == "")
    _ss = sem_sku([{**_pa, "sku": "", "sku_atacado": ""},
                   {**_pa, "id": "P2", "variacao": "b", "sku": "", "sku_atacado": ""},
                   {**_pa, "id": "P3", "ean": "1", "sku": "MS-0001"},
                   {**_pa, "id": "P4", "ean": "2", "sku": "MS-3500"}], _tab)
    ok("sem_sku: só o sem SKU entra, uma vez (variações dividem); SKU que a planilha não tem NÃO entra (17/11)",
       [(p["id"], m) for p, m in _ss] == [(_pa["id"], "sem SKU")])
    ok("sem_sku: sem conseguir ler a planilha, só o vazio entra (não acusa SKU que pode estar lá)",
       [m for _p, m in sem_sku([{**_pa, "sku": "MS-0001"}, {**_pa, "ean": "9", "sku": "", "sku_atacado": ""}],
                               None)] == ["sem SKU"])
    # Só atacado (dono, 16/11): o SKU do atacado é o que vale — achado, fora
    # da lista; desconhecido, entra dizendo qual.
    ok("sem_sku: só atacado, com SKU achado ou não, fica fora",
       sem_sku([{**_pa, "sku": "", "sku_atacado": "MS-3500"}], _tab) == []
       and sem_sku([{**_pa, "sku": "", "sku_atacado": "MS-0001"}], _tab) == [])
    ok("so_atacado: sem varejo, com atacado e custo igual; varejo ou custo diferente não",
       so_atacado({"sku": "", "sku_atacado": "MS-1", "custo": "39.49", "custo_atacado": "39.49"})
       and not so_atacado({"sku": "MS-2", "sku_atacado": "MS-1", "custo": "39.49", "custo_atacado": "39.49"})
       and not so_atacado({"sku": "", "sku_atacado": "MS-1", "custo": "45", "custo_atacado": "39.49"})
       and not so_atacado({"sku": "", "sku_atacado": "", "custo": "10"}))
    ok("normalizar_sku: maiúscula, sem espaço sobrando, espaço duplo vira um",
       normalizar_sku("  ms-35  00 ") == "MS-35 00" and normalizar_sku(None) == "")
    _dup = tabela_de_sku(["A", "SKU", "PRODUTO", "QUANTIDADE", "CUSTO"],
                         [{"SKU": "MS-3500", "PRODUTO": "EMBARALHADOR", "QUANTIDADE": 1, "CUSTO": 35.0},
                          {"SKU": "MS-3500", "PRODUTO": "DISCOS 35MM", "QUANTIDADE": 55, "CUSTO": 35.0}])
    ok("tabela_de_sku: SKU de uma peça e de pacote — a linha de uma peça vence",
       _dup["MS-3500"]["qtd"] == 1 and consulta_sku(_dup, "ms-3500")["aviso"] == "")
    ok("ABA_SKU: o nome da aba que o dono deu", ABA_SKU == "PREÇO DE CUSTO" and aba_de_sku([ABA_SKU]) == ABA_SKU
       and aba_de_sku(["HISTÓRICO SKU"]) == "")
    _kc = [linha_de_codigo("2000000000015", "kit", "Kit A", "", {"P1": 2, "P2": 1}, "l", "x"),
           linha_de_codigo("2000000000022", "quantidade", "Kit com 3", "", {"P1": 3}, "l", "x"),
           linha_de_codigo("2000000000039", "kit", "Kit B", "", {"P3": 1}, "l", "x")]
    ok("kits_com: os kits E as quantidades que levam o produto, e só eles",
       [k["nome"] for k in kits_com(_kc, "P1")] == ["Kit A", "Kit com 3"] and kits_com(_kc, "P9") == [])
    # A coluna que a aba velha não tem: o SKU digitado na edição não pode sumir.
    # A aba velha não tem NENHUMA das colunas que nasceram depois — a dos
    # códigos extras (25/11) inclusive.
    _velhoP = [c for c in COL_PRODUTOS if c not in ("sku", "sku_atacado", "custo_atacado", "fornecedor",
                                                     "foto_produto", "eans_extras")]
    _abp = _AbaGrava([list(_velhoP), ["P1"] + [""] * (len(_velhoP) - 1)])
    globals()["_aba"] = lambda nome, colunas: _abp
    try:
        _nsk = atualizar_produtos({"P1": {"sku": "MS-3500", "nome": "x"}})
    finally:
        globals()["_aba"] = _real_aba
    ok("_atualizar: a coluna que a aba ainda não tem entra no fim, e o SKU é gravado nela",
       _abp.valores[0] == _velhoP + ["sku"] and _nsk == 2
       and {"range": "K2", "values": [["MS-3500"]]} in _abp.celulas)
    # O FORNECEDOR (17/11) nasceu depois da aba, igual ao SKU: a aba da
    # produção não tem a coluna, e o nome digitado na edição não pode sumir.
    _abf = _AbaGrava([list(_velhoP), ["P1"] + [""] * (len(_velhoP) - 1)])
    globals()["_aba"] = lambda nome, colunas: _abf
    try:
        _nf = atualizar_produtos({"P1": {"fornecedor": "Três Irmãos (SP) + Cia"}})
    finally:
        globals()["_aba"] = _real_aba
    ok("_atualizar: o fornecedor numa aba sem a coluna entra no fim e é gravado",
       _abf.valores[0] == _velhoP + ["fornecedor"] and _nf == 1
       and {"range": "K2", "values": [["Três Irmãos (SP) + Cia"]]} in _abf.celulas)

    # ZERAR (17/11): o produto sem nome que ganhou variações vai a zero em
    # todo lugar, origem a origem, e só ele.
    _zp = linhas_de_produto("7908045100001", "AP3017", "Jogo", 46.32, [("", ""), ("Verde", "")], "l", "x",
                            custo_atacado="40")
    _zm = (linhas_de_entrada([(_zp[0], 7), (_zp[1], 1)], "l", "x")
           + linhas_de_entrada([(_zp[0], 3)], "l", "x", origem=ATACADO)
           + linhas_de_entrada([(_zp[0], 2)], "l", "x", local=list(FULLS)[0]))
    _zz = linhas_de_zerar(_zp[0], _zm, "l", "x", "zerado")
    _zs = saldos(_zm + _zz)
    ok("linhas_de_zerar: zera físico e Full, varejo e atacado, e não toca na variação",
       sum(q for (pid, _l), q in _zs.items() if pid == _zp[0]["id"]) == 0
       and _zs.get((_zp[1]["id"], FISICO)) == 1 and len(_zz) == 3
       and {m["custo_unit"] for m in _zz if m["origem"] == ATACADO} == {"40.00"})
    # DOIS CAMPOS (26/11): varejo 7→5 e atacado 3→5 no físico; o Full fica.
    _ao = linhas_de_ajuste_origem([(_zp[0], VAREJO, -2), (_zp[0], ATACADO, 2), (_zp[1], VAREJO, 0)], "l", "x", "aj")
    _so = saldos_por_origem(_zm + _ao)
    ok("linhas_de_ajuste_origem: cada origem vai ao digitado, com o custo dela; zero não grava",
       _so[(_zp[0]["id"], FISICO, VAREJO)] == 5 and _so[(_zp[0]["id"], FISICO, ATACADO)] == 5
       and _so[(_zp[0]["id"], list(FULLS)[0], VAREJO)] == 2 and len(_ao) == 2
       and len({m["lote"] for m in _ao}) == 1
       and {m["custo_unit"] for m in _ao if m["origem"] == ATACADO} == {"40.00"}
       and pecas_por_origem(_zp, _zm) == {VAREJO: 10, ATACADO: 3})
    # O FULL DE CADA CONTA (dono, 09/12): 2 no primeiro Full → 5; a variação
    # ganha 1 no segundo; zero e o FÍSICO não gravam; o físico não mexe.
    _f1, _f2 = list(FULLS)[0], list(FULLS)[1]
    _af = linhas_de_ajuste_full([(_zp[0], _f1, 3), (_zp[1], _f2, 1), (_zp[0], _f2, 0), (_zp[0], FISICO, 4)],
                                "l", "x", "aj", movs=_zm)
    _sf = saldos(_zm + _af)
    _af2 = linhas_de_ajuste_full([(_zp[0], _f1, -2)], "l", "x", "aj", movs=_zm)
    ok("linhas_de_ajuste_full: cada Full vai ao digitado, sobra como varejo, falta zera; físico intocado",
       _sf[(_zp[0]["id"], _f1)] == 5 and _sf[(_zp[1]["id"], _f2)] == 1
       and _sf[(_zp[0]["id"], FISICO)] == 10 and len(_af) == 2
       and all(m["origem"] == VAREJO and m["tipo"] == AJUSTE_CONTAGEM for m in _af)
       and len({m["lote"] for m in _af}) == 1
       and saldos(_zm + _af2).get((_zp[0]["id"], _f1)) == 0
       and all(m["local"] == _f1 for m in _af2))
    ok("foto_principal: a de capa vence; sem ela, a da variação; vazia não conta",
       foto_principal({"foto_id": "V", "foto_produto": "P"}) == "P"
       and foto_principal({"foto_id": "V", "foto_produto": "  "}) == "V" and foto_principal({}) is None)
    # carregar_agora: o cache sai ANTES da leitura (o 2º clique do «Salvar»
    # vê o que o 1º gravou — dono, 17/11, variações duplicadas).
    _ordem_ca = []
    _orig_ca = (globals()["_limpar_cache"], globals()["carregar"])
    try:
        globals()["_limpar_cache"] = lambda: _ordem_ca.append("limpa")
        globals()["carregar"] = lambda: _ordem_ca.append("le") or ("P", "M", "C")
        _r_ca = carregar_agora()
    finally:
        globals()["_limpar_cache"], globals()["carregar"] = _orig_ca
    ok("carregar_agora: limpa o cache e só DEPOIS lê", _ordem_ca == ["limpa", "le"] and _r_ca == ("P", "M", "C"))
    # trocas_agora: o mesmo para a troca — o 2º clique de «Troca realizada»
    # não pode resolver de novo as peças que o 1º já resolveu (25/11).
    _ordem_ta = []
    class _TrocasFalsas:
        def clear(self):
            _ordem_ta.append("limpa")
        def __call__(self):
            _ordem_ta.append("le")
            return ["T"]
    _orig_ta = globals()["trocas"]
    try:
        globals()["trocas"] = _TrocasFalsas()
        _r_ta = trocas_agora()
    finally:
        globals()["trocas"] = _orig_ta
    ok("trocas_agora: limpa o cache e só DEPOIS lê", _ordem_ta == ["limpa", "le"] and _r_ta == ["T"])
    # tabela_de_sku_agora: as DUAS cópias saem antes da leitura (18/11).
    import controle_ms as _cms_t
    _ord_sk = []
    _orig_sk = (_cms_t.limpar, globals()["tabela_de_sku_da_planilha"])
    class _Cache:
        def clear(self):
            _ord_sk.append("tabela")
        def __call__(self):
            _ord_sk.append("le")
            return ({}, "")
    try:
        _cms_t.limpar = lambda: _ord_sk.append("arquivo")
        globals()["tabela_de_sku_da_planilha"] = _Cache()
        tabela_de_sku_agora()
    finally:
        _cms_t.limpar, globals()["tabela_de_sku_da_planilha"] = _orig_sk
    ok("tabela_de_sku_agora: limpa o arquivo E a tabela, e só DEPOIS lê", _ord_sk == ["arquivo", "tabela", "le"])
    # SKU PELO CUSTO (dono, 15/12). A tabela sai do MESMO leitor da aba real
    # (tabela_de_sku), com os tipos que o pandas entrega do .xlsx: custo e
    # quantidade em float. Os casos são os medidos no arquivo do dono.
    _tb15 = tabela_de_sku(["DATA", "SKU", "PRODUTO", "QUANTIDADE", "CUSTO"], [
        {"SKU": "MS-1980", "PRODUTO": "ABACAXI COM STRASS UNIDADE", "QUANTIDADE": 1.0, "CUSTO": 19.8},
        {"SKU": "MS-3960", "PRODUTO": "ABACAXI COM STRASS PAR", "QUANTIDADE": 2.0, "CUSTO": 39.6},
        {"SKU": "MS-2450", "PRODUTO": "FORA DO PADRÃO", "QUANTIDADE": 1.0, "CUSTO": 21.5},
        {"SKU": "MS-560", "PRODUTO": "CADASTRO DE R$ 56", "QUANTIDADE": 1.0, "CUSTO": 56.0},
        {"SKU": "MS-0060", "PRODUTO": "SEIS REAIS", "QUANTIDADE": 1.0, "CUSTO": 6.0}])
    ok("codigo_do_custo: a regra do 1.000 (R$ 5,60 → MS-560 · R$ 19,80 → MS-1980 · R$ 10 → MS-1000)",
       (codigo_do_custo("5,60"), codigo_do_custo(19.8), codigo_do_custo("10")) == ("MS-560", "MS-1980", "MS-1000"))
    ok("codigo_do_custo: abaixo de R$ 1,00, zeros até 6 dígitos (0,76 → MS-000076 · 0,05 → MS-000005)",
       (codigo_do_custo("0,76"), codigo_do_custo("0,05"), codigo_do_custo("0")) == ("MS-000076", "MS-000005", ""))
    _c1 = consulta_por_custo(_tb15, [], "19,80")
    ok("consulta_por_custo: R$ 19,80 ACHA o MS-1980 (abacaxi unidade)",
       _c1["tipo"] == "achou" and _c1["sku"] == "MS-1980" and _c1["produto"] == "ABACAXI COM STRASS UNIDADE")
    _c2 = consulta_por_custo(_tb15, [], "39,60")
    ok("consulta_por_custo: R$ 39,60 NÃO acha o MS-3960 (é pacote de 2) e oferece o MS-03960",
       _c2["tipo"] == "pacote" and _c2["pacote"] == 2 and _c2["novo"] == "MS-03960")
    _c3 = consulta_por_custo(_tb15, [], "21,50")
    ok("consulta_por_custo: pelo CUSTO, nunca pelo código — R$ 21,50 acha o MS-2450 (fora do padrão)",
       _c3["tipo"] == "achou" and _c3["sku"] == "MS-2450")
    _c4 = consulta_por_custo(_tb15, [], "5,60")
    ok("consulta_por_custo: R$ 5,60 com o MS-560 ocupado por R$ 56,00 → cria o MS-0560",
       _c4["tipo"] == "criar" and _c4["novo"] == "MS-0560")
    ok("consulta_por_custo: R$ 0,76 cria o MS-000076",
       consulta_por_custo(_tb15, [], "0,76")["novo"] == "MS-000076")
    _st15 = [linha_de_sku_nova("ms-0560", "Porta 2 Relógio  + Jóias", "5,60", ATACADO, "renan", "15/12/2026 10:00")]
    ok("linha_de_sku_nova: qtd 1, custo na coluna do lado (atacado), nome sem espaço duplo",
       _st15[0]["qtd"] == "1" and _st15[0]["custo_atacado"] == "5,60" and not _st15[0]["custo_varejo"]
       and _st15[0]["sku"] == "MS-0560" and _st15[0]["produto"] == "Porta 2 Relógio + Jóias")
    # gravar_sku: vai para a aba DO STUDIO, nunca para a do Controle MS.
    _gs = []
    _orig_anx = globals()["_anexar"]
    try:
        globals()["_anexar"] = lambda nome, colunas, linhas: _gs.append((nome, colunas, linhas)) or len(linhas)
        gravar_sku(_st15[0])
    finally:
        globals()["_anexar"] = _orig_anx
    ok("gravar_sku: grava UMA linha na aba estoque_skus do Studio (não na PREÇO DE CUSTO do Controle MS)",
       _gs == [(ABA_SKUS, COL_SKUS, [_st15[0]])] and ABA_SKUS != ABA_SKU)
    _c5 = consulta_por_custo(_tb15, _st15, "5,60")
    ok("consulta_por_custo: o SKU criado no Studio é achado na consulta seguinte (as DUAS fontes)",
       _c5["tipo"] == "achou" and _c5["sku"] == "MS-0560" and _c5["produto"] == "Porta 2 Relógio + Jóias")
    ok("sku_livre: põe 0 à frente até ficar livre", sku_livre("MS-560", ["MS-560", "ms-0560"]) == "MS-00560")
    # INVENTÁRIO: corrige o físico NA HORA, origem a origem.
    _pi = {"id": "PI", "nome": "Porta 2 Relógio + Jóias", "custo": "5,60", "custo_atacado": "4,00"}
    _soi = {("PI", FISICO, VAREJO): 5, ("PI", FISICO, ATACADO): 2, ("PI", "full_ml1", VAREJO): 9}
    _li = linhas_de_inventario(_pi, 3, None, _soi, "myrella", "15/12/2026 10:00", "Prateleira B")
    ok("linhas_de_inventario: varejo 5 → 3 (−2); atacado sem número fica como está; Full não é tocado",
       [(l["origem"], l["qtd"], l["local"]) for l in _li] == [(VAREJO, "-2", FISICO)]
       and _li[0]["tipo"] == AJUSTE_CONTAGEM and _li[0]["quem"] == "myrella"
       and _li[0]["obs"] == "inventário · Prateleira B")
    _li2 = linhas_de_inventario(_pi, 5, 4, _soi, "leo", "15/12/2026 10:00")
    ok("linhas_de_inventario: bateu não grava; atacado 2 → 4 entra como atacado",
       [(l["origem"], l["qtd"]) for l in _li2] == [(ATACADO, "2")])
    _cont = [{"contagem": INVENTARIO, "produto_id": "PI", "qtd": "3", "onde": "Prateleira C",
              "quem": "renan", "quando": "15/12/2026 09:00"},
             {"contagem": INVENTARIO, "produto_id": "PI", "qtd": "1", "onde": "prateleira  b",
              "quem": "renan", "quando": "15/12/2026 09:10"},
             {"contagem": INVENTARIO, "produto_id": "PI", "qtd": "7", "onde": "Depósito",
              "quem": "renan", "quando": "14/12/2026 09:00"},
             {"contagem": "C123", "produto_id": "PI", "qtd": "8", "onde": "Loja",
              "quem": "renan", "quando": "15/12/2026 09:00"}]
    _oh = inventariado_hoje_em_outro_lugar(_cont, "PI", "Prateleira B", "15/12/2026")
    ok("inventariado_hoje_em_outro_lugar: só HOJE, só inventário, e outro lugar (sem caixa/espaço)",
       [(x["onde"], x["qtd"]) for x in _oh] == [("Prateleira C", 3)])
    # EXPORTAR (15/12): pela cadeia — produtos de linhas_de_produto, saldo de
    # movimentos reais (entrada varejo/atacado, envio ao Full, venda).
    _px = (linhas_de_produto("5901234123457", "PR2", "Porta 2 Relógio + Jóias", 42,
                             [("", "")], "myrella", "15/12/2026 09:00", sku="MS-4200",
                             sku_atacado="MS-3000", custo_atacado=30, fornecedor="SAARA")
           + linhas_de_produto("7891234567895", "MBLN-06", "Bailarina (P/M) + base", 18.4,
                               [("Braço para cima", ""), ("Sentada", "")], "t", "11/11/2026 10:00"))
    _px[0]["eans_extras"] = json.dumps([{"ean": "7908045147038", "forn": "X"}])
    _mx = (linhas_de_entrada([(_px[0], 10), (_px[1], 3)], "t", "x")
           + linhas_de_entrada([(_px[0], 4)], "t", "x", origem=ATACADO))
    _mx += linhas_de_saida([(_px[0], 2)], ENVIO_FULL, "t", "x", full="full_ml1", movs=_mx)
    _mx += linhas_de_saida([(_px[1], 5)], VENDA, "t", "x", movs=_mx)
    import datetime as _dtx
    _lx = linhas_do_excel(_px, _mx, _dtx.date(2026, 12, 15))
    _rx = {r["ID do produto"]: r for r in _lx}
    _pnx = {l["produto"]["id"]: l for l in painel(_px, _mx, _dtx.date(2026, 12, 15))["linhas"]}
    ok("exportar: uma linha por variação, estoque 0 inclusive, nome com símbolo intacto",
       len(_lx) == 3 and _rx[_px[2]["id"]]["Estoque físico TOTAL"] == 0
       and _rx[_px[0]["id"]]["Produto"] == "Porta 2 Relógio + Jóias")
    ok("exportar: o saldo é o da tela (físico do painel; varejo/atacado do físico; Full por conta)",
       all(_rx[k]["Estoque físico TOTAL"] == _pnx[k]["fisico"] for k in _rx)
       and (_rx[_px[0]["id"]]["Estoque físico VAREJO"], _rx[_px[0]["id"]]["Estoque físico ATACADO"],
            _rx[_px[0]["id"]]["Estoque físico TOTAL"], _rx[_px[0]["id"]]["Full ML1"]) == (8, 4, 12, 2)
       and _rx[_px[1]["id"]]["Estoque físico TOTAL"] == -2)
    ok("exportar: todos os códigos de barras com « / », SKU, custo e fornecedor",
       _rx[_px[0]["id"]]["Código de barras"] == "5901234123457 / 7908045147038"
       and (_rx[_px[0]["id"]]["SKU atacado"], _rx[_px[0]["id"]]["Custo atacado"], _rx[_px[0]["id"]]["Fornecedor"])
       == ("MS-3000", 30.0, "SAARA"))
    import io as _iox, openpyxl as _oxx
    _wbx = _oxx.load_workbook(_iox.BytesIO(xlsx_do_estoque(_lx)))["Estoque"]
    _vx = [[c.value for c in r] for r in _wbx.iter_rows()]
    ok("exportar: o .xlsx tem cabeçalho em negrito, 1ª linha congelada, filtro e as linhas",
       _vx[0] == colunas_do_excel() and _wbx["A1"].font.bold and _wbx.freeze_panes == "A2"
       and _wbx.auto_filter.ref == f"A1:{_oxx.utils.get_column_letter(len(colunas_do_excel()))}4"
       and any(r[1] == "Porta 2 Relógio + Jóias" and r[11] == 12 for r in _vx[1:]))
    # O BIPE NÃO RELÊ A PLANILHA (18/12), pela cadeia: `_anexar` de verdade
    # numa aba falsa → `carregar` de verdade. A aba guarda o que recebe, e a
    # leitura conta quantas vezes a planilha foi lida.
    class _AbaFalsa:
        def __init__(self, cab):
            self.vals, self.col_count = [cab], len(cab)

        def row_values(self, i):
            return list(self.vals[i - 1])

        def append_rows(self, linhas, value_input_option="RAW"):
            self.vals += [list(l) for l in linhas]

        def get_all_values(self):
            return [list(v) for v in self.vals]
    _abas = {ABA_PRODUTOS: _AbaFalsa(COL_PRODUTOS), ABA_MOV: _AbaFalsa(COL_MOV),
             ABA_CODIGOS: _AbaFalsa(COL_CODIGOS), ABA_COMPRAS: _AbaFalsa(COL_COMPRAS)}
    _leituras = []
    _orig_bipe = (_aba, _ler, carregar)
    globals()["_aba"] = lambda nome, colunas: _abas[nome]
    globals()["_ler"] = lambda nome, colunas: (_leituras.append(nome),
                                               _orig_bipe[1](nome, colunas))[1]
    _cache = {}

    def _carregar_cacheado():          # o cache_data, sem Streamlit
        if "v" not in _cache:
            _cache["v"] = _carregar_lido()
        return _carregar_somado(_cache["v"])
    _carregar_cacheado.clear = lambda: _cache.clear()
    globals()["carregar"] = _carregar_cacheado
    try:
        _ANEXADAS.clear()
        carregar()
        _n0 = len(_leituras)
        _mv = {"id": "M1", "lote": "L1", "tipo": "saida", "produto_id": "P1", "qtd": "-1",
               "custo_unit": "12,5", "obs": "Caneca + Pires (2)  Azul"}
        _anexar(ABA_MOV, COL_MOV, [_mv])
        _p, _m, _c = carregar()
        ok("bipe: a saída gravada aparece SEM reler a planilha",
           len(_leituras) == _n0 and [x["id"] for x in _m] == ["M1"])
        ok("bipe: a linha somada tem a forma da lida (mesma função, todas as colunas)",
           _m[0] == linhas_para_dicts(_abas[ABA_MOV].get_all_values(), COL_MOV)[0])
        _anexar(ABA_MOV, COL_MOV, [{**_mv, "id": "M2"}])
        ok("bipe: dois bipes, duas linhas", [x["id"] for x in carregar()[1]] == ["M1", "M2"])
        _cache.clear()                   # o TTL venceu: a planilha já tem as duas
        ok("releitura que já tem a linha não a conta duas vezes (o saldo não dobra)",
           [x["id"] for x in carregar()[1]] == ["M1", "M2"])
        _abas[ABA_MOV].vals[1][COL_MOV.index("custo_unit")] = "12.5"  # a planilha devolveu outro texto
        _cache.clear()
        ok("a chave é o id: texto relido diferente não duplica",
           [x["id"] for x in carregar()[1]] == ["M1", "M2"])
        _limpar_cache()
        with _TRAVA_ANEXO:
            ok("limpar o cache (edição de linha) esquece as gravadas", not _ANEXADAS)
        carregar()                       # a releitura depois da limpeza
        _n1 = len(_leituras)
        _anexar(ABA_COMPRAS, COL_COMPRAS, [{"id": "C9"}])
        carregar()
        ok("gravar em outra aba não relê as três do bipe", len(_leituras) == _n1)
    finally:
        globals()["_aba"], globals()["_ler"], globals()["carregar"] = _orig_bipe
        _ANEXADAS.clear()

    # ── A FILA DA SAÍDA (25/12): a cadeia de verdade — enfileirar, o
    # gravador (thread), `_cabecalho_gravavel`, `_anexar` do lado da aba — com
    # SÓ a aba trocada por um duplo que falha quando mandado.
    import tempfile as _tf_f
    import inspect as _insp_f

    class _AbaQueFalha(_AbaFalsa):
        def __init__(self, cab):
            super().__init__(cab)
            self.col_count, self.idas, self.falhar = len(cab), 0, []   # "antes" | "depois"

        def row_values(self, i):
            self.idas += 1
            return super().row_values(i)

        def col_values(self, i):
            self.idas += 1
            return [r[i - 1] if len(r) >= i else "" for r in self.vals]

        def append_rows(self, linhas, value_input_option="RAW"):
            self.idas += 1
            modo = self.falhar.pop(0) if self.falhar else ""
            if modo == "antes":
                raise ConnectionError("rede caiu antes de gravar")
            super().append_rows(linhas)
            if modo == "depois":
                raise TimeoutError("o Google gravou e a resposta não voltou")

    _af = _AbaQueFalha(COL_MOV)
    _abas_f = {ABA_PRODUTOS: _AbaFalsa(COL_PRODUTOS), ABA_MOV: _af, ABA_CODIGOS: _AbaFalsa(COL_CODIGOS)}
    _dir_f = _tf_f.mkdtemp()
    _orig_f = (_aba, _ler, carregar, ARQUIVO_FILA, ESPERA_FILA_S, ESPERAS_REENVIO_FILA)
    globals()["_aba"] = lambda nome, colunas: _abas_f[nome]
    globals()["_ler"] = lambda nome, colunas: linhas_para_dicts(_abas_f[nome].get_all_values(), colunas)
    globals()["carregar"] = lambda: _carregar_somado(_carregar_lido())
    globals().update(ARQUIVO_FILA=_os.path.join(_dir_f, "fila.json"), ESPERA_FILA_S=0.3,
                     ESPERAS_REENVIO_FILA=(0.4,))
    _FILA.clear()
    _FILA_ESTADO.update(erro="", erro_em=0.0, carregada=True)
    _ANEXADAS.clear()

    def _ids_na_aba():
        return [r[COL_MOV.index("id")] for r in _af.vals[1:]]

    def _esperar(cond, limite=8.0):
        t = _time.time()
        while not cond() and _time.time() - t < limite:
            _time.sleep(0.02)
        return cond()
    try:
        _pf = linhas_de_produto("7890000000017", "F1", "Porta 2 Relógio + Jóias", 10, [("", "")],
                                "t", "x")[0]
        _bipes = [linhas_de_saida([(_pf, 1)], VENDA, "leo", "25/12/2026 10:00") for _ in range(10)]
        for _b in _bipes:
            enfileirar_movimentos(_b)
        ok("fila: 10 bipes voltam SEM ir à rede (a tela não espera a planilha)", _af.idas == 0)
        ok("fila: o lote pendente está na fila (o «excluir» vai atrás dele), e a pasta é a configurada",
           lote_na_fila(_bipes[3][0]["lote"]) and not lote_na_fila("L-que-nao-existe")
           and pasta_da_fila() == _dir_f)
        _pm = carregar()[1]
        ok("fila: o bipe pendente já está no saldo e no histórico (carregar soma a fila)",
           len(_pm) == 10 and saldos(_pm).get((_pf["id"], FISICO)) == -10
           and _pm[0] == linhas_para_dicts([COL_MOV] + [[str(_bipes[0][0].get(c, "")) for c in COL_MOV]],
                                           COL_MOV)[0])
        ok("fila: 10 bipes rápidos = EXATAMENTE 10 saídas na planilha, num envio só",
           _esperar(lambda: not fila_situacao()["bipes"]) and len(_ids_na_aba()) == 10
           and len(set(_ids_na_aba())) == 10 and _af.idas == 2)
        ok("fila: gravada, a linha não conta duas vezes (fila + aba + releitura)",
           len(carregar()[1]) == 10 and not lote_na_fila(_bipes[3][0]["lote"]))
        # A REDE CAI NO MEIO, DEPOIS de o Google gravar: o reenvio confere pelo id.
        _af.falhar = ["depois"]
        for _ in range(5):
            enfileirar_movimentos(linhas_de_saida([(_pf, 1)], VENDA, "leo", "25/12/2026 10:01"))
        ok("fila: a falha aparece (erro guardado) enquanto não passa",
           _esperar(lambda: fila_situacao()["erro"] != "") and fila_situacao()["bipes"] == 5)
        ok("fila: falha DEPOIS de gravar + reenvio = 15, nem 14 nem 20",
           _esperar(lambda: not fila_situacao()["bipes"]) and len(_ids_na_aba()) == 15
           and len(set(_ids_na_aba())) == 15)
        ok("fila: passou, o erro some", fila_situacao()["erro"] == "")
        # A REDE CAI ANTES de gravar: o reenvio manda tudo.
        _af.falhar = ["antes", "antes"]
        for _ in range(5):
            enfileirar_movimentos(linhas_de_saida([(_pf, 1)], VENDA, "leo", "25/12/2026 10:02"))
        ok("fila: falha ANTES de gravar (duas vezes) + reenvio = 20",
           _esperar(lambda: not fila_situacao()["bipes"]) and len(_ids_na_aba()) == 20
           and len(set(_ids_na_aba())) == 20 and saldos(carregar()[1])[(_pf["id"], FISICO)] == -20)
        # TIMEOUT EM QUE O GOOGLE GRAVOU, VISTO PELA TELA (Testador, 26/12): a
        # leitura em cache é de ANTES do bipe (TTL de 2 min). Depois do reenvio,
        # o bipe tem de continuar no saldo — uma vez só — em toda passada.
        _lido_antes = _carregar_lido()
        _s0 = saldos(_carregar_somado(_lido_antes)[1]).get((_pf["id"], FISICO), 0)
        _af.falhar = ["depois"]
        _bt = linhas_de_saida([(_pf, 1)], VENDA, "leo", "x")
        enfileirar_movimentos(_bt)
        _esperar(lambda: not fila_situacao()["bipes"] and not fila_situacao()["erro"])
        _passadas = [_carregar_somado(_lido_antes)[1] for _ in range(3)]
        ok("fila: timeout em que o Google gravou — o bipe fica no saldo, UMA vez, em toda passada até o TTL",
           all(saldos(m).get((_pf["id"], FISICO), 0) == _s0 - 1 for m in _passadas)
           and all(sum(1 for x in m if x["id"] == _bt[0]["id"]) == 1 for m in _passadas)
           and _ids_na_aba().count(_bt[0]["id"]) == 1)
        # REINÍCIO NO MEIO DO ENVIO: o disco tem uma entrada que JÁ foi (tentativa 1)
        # e uma que não foi. O processo novo manda só a que falta.
        _ja = _normalizar_mov(linhas_de_saida([(_pf, 1)], VENDA, "leo", "x"))
        _nao = _normalizar_mov(linhas_de_saida([(_pf, 1)], VENDA, "leo", "x"))
        _af.vals.append([str(_ja[0].get(c, "")) for c in COL_MOV])
        with open(ARQUIVO_FILA, "w", encoding="utf-8") as _f:
            json.dump([{"linhas": _ja, "tentativas": 1}, {"linhas": _nao, "tentativas": 0}], _f)
        _FILA.clear()
        _FILA_ESTADO["carregada"] = False
        carregar()                       # o Estoque abriu no processo novo
        ok("fila: reinício — volta do disco e manda SÓ o que faltava (23, sem repetir)",
           _esperar(lambda: not fila_situacao()["bipes"]) and len(_ids_na_aba()) == 23
           and len(set(_ids_na_aba())) == 23)
        with open(ARQUIVO_FILA, encoding="utf-8") as _f:
            ok("fila: vazia, o disco também fica vazio", json.load(_f) == [])
        # DISCO QUE NÃO GRAVA: cai no caminho de antes, síncrono — nunca uma
        # saída que só existe na memória.
        globals()["ARQUIVO_FILA"] = _os.path.join(_dir_f, "nao", "existe", "fila.json")
        enfileirar_movimentos(linhas_de_saida([(_pf, 1)], VENDA, "leo", "x"))
        ok("fila: disco sem escrita grava direto na planilha (24), e a fila fica vazia",
           len(_ids_na_aba()) == 24 and not fila_situacao()["bipes"])
        _tem = lambda *ok_: (lambda p: p in ok_)
        ok("fila: a pasta é RASCUNHO_DIR → /dados → /tmp, cada uma só se grava",
           escolher_pasta_da_fila("/vol/x", _tem("/vol/x", "/dados")) == "/vol/x"
           and escolher_pasta_da_fila("/vol/x", _tem("/dados")) == "/dados"
           and escolher_pasta_da_fila("", _tem("/dados")) == "/dados"
           and escolher_pasta_da_fila("/vol/x", _tem()) == "/tmp"
           and escolher_pasta_da_fila("", _tem()) == "/tmp")
        # DOIS PROCESSOS NA MESMA PASTA (Subida, 26/12: o @ em paralelo, e o
        # deploy sobreposto em produção): a fila do vivo é só dele; a do morto
        # é adotada e vai UMA vez. Processos de verdade (subprocess + kill).
        import subprocess as _sp_f, signal as _sig_f, sys as _sys_f
        _dir_p = _tf_f.mkdtemp(prefix="fila_procs_")
        _filho = _sp_f.Popen([_sys_f.executable, "-c", (
            "import estoque as E, time\n"
            "def _caiu(*a):\n    raise ConnectionError('sem rede')\n"
            "E._aba = _caiu\nE.ESPERA_FILA_S = 0.05\nE.ESPERAS_REENVIO_FILA = (0.2,)\n"
            "p = E.linhas_de_produto('7890000000017', 'F', 'Porta 2 Relógio + Jóias', 1, [('', '')], 't', 'x')[0]\n"
            "E.enfileirar_movimentos(E.linhas_de_saida([(p, 1)], E.VENDA, 'filho', 'x'))\n"
            "print('PRONTO', flush=True)\ntime.sleep(120)\n")],
            cwd=_os.path.dirname(_os.path.abspath(__file__)), stdout=_sp_f.PIPE, stderr=_sp_f.DEVNULL,
            env=dict(_os.environ, FILA_ESTOQUE_DIR=_dir_p), text=True)
        _pronto = _filho.stdout.readline().strip() == "PRONTO"
        _env_antes = _os.environ.get("FILA_ESTOQUE_DIR")
        _estado_antes = dict(_FILA_ESTADO)
        try:
            _os.environ["FILA_ESTOQUE_DIR"] = _dir_p
            globals()["ARQUIVO_FILA"] = ""
            _FILA.clear()
            _FILA_ESTADO.update(arquivo="", trinco=None, adotou_em=0.0)
            _n_antes = len(_ids_na_aba())
            retomar_fila()
            _vivo_intacto = (not fila_situacao()["bipes"]
                             and any(f.endswith(".json") and str(_filho.pid) in f for f in _os.listdir(_dir_p)))
            _filho.send_signal(_sig_f.SIGKILL)
            _filho.wait(10)
            _FILA_ESTADO["adotou_em"] = 0.0
            retomar_fila()
            _adotou = fila_situacao()["bipes"] == 1
            _esperar(lambda: not fila_situacao()["bipes"])
            _novos = [r for r in _af.vals[1:][_n_antes:] if r[COL_MOV.index("quem")] == "filho"]
            _sobrou = [f for f in _os.listdir(_dir_p) if str(_filho.pid) in f]
        finally:
            if _filho.poll() is None:
                _filho.kill()
            if _env_antes is None:
                _os.environ.pop("FILA_ESTOQUE_DIR", None)
            else:
                _os.environ["FILA_ESTOQUE_DIR"] = _env_antes
            if _FILA_ESTADO.get("trinco"):
                _FILA_ESTADO["trinco"].close()
            _FILA_ESTADO.update(arquivo=_estado_antes["arquivo"], trinco=None, adotou_em=0.0)
            globals()["ARQUIVO_FILA"] = _orig_f[3]
        # A VIGIA (Triagem, 27/12): kill -9 num processo com 3 bipes na fila;
        # NINGUÉM abre o Estoque (nada chama carregar) — a vigia adota e manda.
        _dir_v = _tf_f.mkdtemp(prefix="fila_vigia_")
        _filho_v = _sp_f.Popen([_sys_f.executable, "-c", (
            "import estoque as E, time\n"
            "def _caiu(*a):\n    raise ConnectionError('sem rede')\n"
            "E._aba = _caiu\nE.ESPERA_FILA_S = 0.05\nE.ESPERAS_REENVIO_FILA = (0.2,)\n"
            "p = E.linhas_de_produto('7890000000048', 'F', 'Caneca (P) + tampa?', 1, [('', '')], 't', 'x')[0]\n"
            "for _ in range(3): E.enfileirar_movimentos(E.linhas_de_saida([(p, 1)], E.VENDA, 'vigia', 'x'))\n"
            "print('PRONTO', flush=True)\ntime.sleep(120)\n")],
            cwd=_os.path.dirname(_os.path.abspath(__file__)), stdout=_sp_f.PIPE, stderr=_sp_f.DEVNULL,
            env=dict(_os.environ, FILA_ESTOQUE_DIR=_dir_v), text=True)
        _pronto_v = _filho_v.stdout.readline().strip() == "PRONTO"
        _filho_v.send_signal(_sig_f.SIGKILL)
        _filho_v.wait(10)
        _env_v, _est_v = _os.environ.get("FILA_ESTOQUE_DIR"), dict(_FILA_ESTADO)
        _n_v0 = len(_ids_na_aba())
        try:
            _os.environ["FILA_ESTOQUE_DIR"] = _dir_v
            globals()["ARQUIVO_FILA"] = ""
            _FILA.clear()
            _FILA_ESTADO.update(arquivo="", trinco=None, adotou_em=0.0, vigia=None, vigia_para=None)
            _leu = []
            _carregar_antes_v = globals()["carregar"]
            globals()["carregar"] = lambda: _leu.append(1) or _carregar_antes_v()
            vigiar_fila(a_cada=0.2)
            _v2 = vigiar_fila(a_cada=0.2)
            _esperar(lambda: sum(1 for r in _af.vals[1:][_n_v0:] if r[COL_MOV.index("quem")] == "vigia") >= 3
                     and not fila_situacao()["bipes"], limite=15)
            _time.sleep(0.6)               # mais duas voltas da vigia: nada pode repetir
            _vig = [r[COL_MOV.index("id")] for r in _af.vals[1:][_n_v0:] if r[COL_MOV.index("quem")] == "vigia"]
            _uma_vigia = _v2 is _FILA_ESTADO["vigia"]
        finally:
            if _FILA_ESTADO.get("vigia_para"):
                _FILA_ESTADO["vigia_para"].set()
                _FILA_ESTADO["vigia"].join(5)
            globals()["carregar"] = _carregar_antes_v
            if _env_v is None:
                _os.environ.pop("FILA_ESTOQUE_DIR", None)
            else:
                _os.environ["FILA_ESTOQUE_DIR"] = _env_v
            if _FILA_ESTADO.get("trinco"):
                _FILA_ESTADO["trinco"].close()
            _FILA_ESTADO.update(arquivo=_est_v["arquivo"], trinco=None, adotou_em=0.0, vigia=None, vigia_para=None)
            globals()["ARQUIVO_FILA"] = _orig_f[3]
        ok(f"fila: a VIGIA adota a fila de um processo morto (kill -9, 3 bipes) sem ninguém abrir o "
           f"Estoque — 3 gravados, nenhum repetido ({len(_vig)} gravados, carregar chamado {len(_leu)}×)",
           _pronto_v and len(_vig) == 3 and len(set(_vig)) == 3 and not _leu and _uma_vigia)
        import ast as _ast_v
        _chamadas_app = [n for n in _ast_v.walk(_ast_v.parse(open(_os.path.join(
            _os.path.dirname(_os.path.abspath(__file__)), "app.py"), encoding="utf-8").read()))
            if isinstance(n, _ast_v.Call) and getattr(n.func, "attr", "") == "vigiar_fila"]
        _paradas_app = [n.lineno for n in _ast_v.walk(_ast_v.parse(open(_os.path.join(
            _os.path.dirname(_os.path.abspath(__file__)), "app.py"), encoding="utf-8").read()))
            if isinstance(n, _ast_v.Call) and getattr(n.func, "attr", "") == "stop"]
        # ANTES DE QUALQUER st.stop() (Testador, 29/12): a TV (`?tv=`) e o login
        # param o script; com só a TV aberta depois de um deploy, a vigia não
        # nascia e a fila órfã esperava alguém entrar no Studio.
        ok(f"fila: o servidor do Studio (app.py) liga a vigia ANTES de qualquer st.stop() "
           f"(vigia na linha {[n.lineno for n in _chamadas_app]}, 1º stop na {min(_paradas_app or [0])})",
           len(_chamadas_app) == 1 and _paradas_app and _chamadas_app[0].lineno < min(_paradas_app))
        # QUEM SÓ LÊ NÃO DEIXA ARQUIVO (27/12): um processo que abre o estoque e
        # procura órfãs, sem bipar, não cria fila nem trinco na pasta.
        _dir_l = _tf_f.mkdtemp(prefix="fila_leitor_")
        _r_l = _sp_f.run([_sys_f.executable, "-c",
                          "import estoque as E\nE._FILA_ESTADO['adotou_em'] = 0.0\nE.retomar_fila()\n"
                          "print(E.pasta_da_fila())\n"],
                         cwd=_os.path.dirname(_os.path.abspath(__file__)), capture_output=True, text=True,
                         env=dict(_os.environ, FILA_ESTOQUE_DIR=_dir_l), timeout=120)
        ok(f"fila: o processo que só lê não cria fila nem trinco ({_os.listdir(_dir_l)})",
           _r_l.returncode == 0 and _r_l.stdout.strip() == _dir_l and _os.listdir(_dir_l) == [])
        ok("fila: dois processos na mesma pasta — a fila do VIVO não é tocada",
           _pronto and _vivo_intacto)
        ok("fila: o processo morreu — a fila dele é adotada, vai UMA vez, e sai do disco",
           _adotou and len(_novos) == 1 and not _sobrou)
        ok("fila: o volume que não existe não é criado (o /dados de mentira dividia os testes)",
           not _gravavel(_os.path.join(_dir_p, "nao_existe")) and not _os.path.exists(_os.path.join(_dir_p, "nao_existe")))
        # DUAS SESSÕES NO MESMO PROCESSO (Triagem, 26/12): o Streamlit atende
        # cada pessoa numa thread, e as duas dividem a fila do processo.
        _n_t0 = len(_ids_na_aba())
        _pt = linhas_de_produto("7890000000024", "F2", "Caneca (P) + tampa", 5, [("", "")], "t", "x")[0]
        _tr = [_threading.Thread(target=lambda q=q: [enfileirar_movimentos(
                   linhas_de_saida([(_pt, 1)], VENDA, q, "x")) for _ in range(20)]) for q in ("pc", "celular")]
        import sys as _sys_t
        _troca = _sys_t.getswitchinterval()
        _sys_t.setswitchinterval(1e-6)     # as threads se alternam o tempo todo: a disputa aparece
        try:
            for _t in _tr:
                _t.start()
            for _t in _tr:
                _t.join()
        finally:
            _sys_t.setswitchinterval(_troca)
        _esperar(lambda: not fila_situacao()["bipes"])
        _ids_t = _ids_na_aba()[_n_t0:]
        with open(ARQUIVO_FILA, encoding="utf-8") as _f:
            _arq_ok = json.load(_f) == []
        ok("fila: 2 sessões (threads) × 20 bipes ao mesmo tempo = 40 gravados, nenhum repetido",
           len(_ids_t) == 40 and len(set(_ids_t)) == 40 and _arq_ok)
        # DOIS PROCESSOS AO MESMO TEMPO, cada um com 2 threads × 10 bipes, na
        # mesma pasta e gravando na mesma «planilha» (um arquivo com trinco).
        _dir_2p = _tf_f.mkdtemp(prefix="fila_2proc_")
        _planilha_2p = _os.path.join(_dir_2p, "planilha.jsonl")
        _script_2p = (
            "import estoque as E, json, fcntl, sys, time, threading\n"
            "ARQ = sys.argv[1]\n"
            "class A:\n"
            "    col_count = len(E.COL_MOV)\n"
            "    def row_values(self, i): return list(E.COL_MOV)\n"
            "    def update(self, **k): pass\n"
            "    def col_values(self, i):\n"
            "        try: return [''] + [json.loads(l)[i - 1] for l in open(ARQ)]\n"
            "        except FileNotFoundError: return ['']\n"
            "    def append_rows(self, vals, value_input_option=None):\n"
            "        with open(ARQ, 'a') as f:\n"
            "            fcntl.flock(f, fcntl.LOCK_EX)\n"
            "            for v in vals: f.write(json.dumps(v) + '\\n')\n"
            "E._aba = lambda n, c: A()\nE.ESPERA_FILA_S = 0.05\n"
            "p = E.linhas_de_produto('7890000000031', 'F', 'Porta 2 Relógio + Jóias', 1, [('', '')], 't', 'x')[0]\n"
            "ts = [threading.Thread(target=lambda: [E.enfileirar_movimentos(E.linhas_de_saida([(p, 1)], E.VENDA, 'x', 'x'))"
            " for _ in range(10)]) for _ in range(2)]\n"
            "[t.start() for t in ts]; [t.join() for t in ts]\n"
            "t0 = time.time()\n"
            "while E.fila_situacao()['bipes'] and time.time() - t0 < 150: time.sleep(0.05)\n"
            "print('FIM', E.fila_situacao()['bipes'], flush=True)\n")
        _procs = [_sp_f.Popen([_sys_f.executable, "-c", _script_2p, _planilha_2p],
                              cwd=_os.path.dirname(_os.path.abspath(__file__)), stdout=_sp_f.PIPE,
                              stderr=_sp_f.DEVNULL, text=True,
                              env=dict(_os.environ, FILA_ESTOQUE_DIR=_dir_2p)) for _ in range(2)]
        _saidas = [pr.communicate(timeout=300)[0].strip() for pr in _procs]
        with open(_planilha_2p, encoding="utf-8") as _f:
            _ids_2p = [json.loads(l)[COL_MOV.index("id")] for l in _f]
        _filas_2p = []
        for _nome in _os.listdir(_dir_2p):
            if _nome.startswith(PREFIXO_FILA) and _nome.endswith(".json"):
                with open(_os.path.join(_dir_2p, _nome), encoding="utf-8") as _f:
                    _filas_2p.append(json.load(_f))      # corrompido explodiria aqui
        ok("fila: 2 PROCESSOS × 20 bipes ao mesmo tempo, na mesma pasta = 40 gravados, nenhum repetido, "
           f"e toda fila no disco é JSON inteiro e vazio (saídas={_saidas}, gravados={len(_ids_2p)}, "
           f"distintos={len(set(_ids_2p))}, filas={[len(f) for f in _filas_2p]})",
           _saidas == ["FIM 0", "FIM 0"] and len(_ids_2p) == 40 and len(set(_ids_2p)) == 40
           # 1 ou 2 arquivos: o processo que acaba depois pode ADOTAR a fila
           # (vazia) do que acabou antes e apagá-la — é a regra, e sob carga
           # acontece (Subida, 26/12). O que não pode: fila sobrando com bipe.
           and 1 <= len(_filas_2p) <= 2 and all(f == [] for f in _filas_2p))
        ok("fila: o gravador não lê st.session_state (Forma 6: a thread recebe tudo pronto)",
           not any("session_state" in _insp_f.getsource(f)
                   for f in (_gravador, esvaziar_fila, _enviar_da_fila, enfileirar_movimentos)))
    finally:
        (globals()["_aba"], globals()["_ler"], globals()["carregar"], globals()["ARQUIVO_FILA"],
         globals()["ESPERA_FILA_S"], globals()["ESPERAS_REENVIO_FILA"]) = _orig_f
        _FILA.clear()
        _ANEXADAS.clear()
    # ── O CONTADO PELA FILA (Triagem/Testador, 31/12) ──────────────────────
    # A fila de verdade (`_enfileirar`, `esvaziar_fila`, `_enviar_da_fila`),
    # só a aba é um duplo: movimento e contado alternados vão cada um à SUA
    # aba, na ordem; o contado pendente já aparece em `contagem()`; e o
    # reenvio depois de um timeout em que o Google gravou não duplica.
    class _AbaFc:
        def __init__(self, cab):
            self.vals, self.col_count, self.falhar = [list(cab)], len(cab) + 3, 0
        def row_values(self, i):
            return list(self.vals[i - 1])
        def update(self, **k):
            self.vals[0] = list(k["values"][0])
        def add_cols(self, n):
            self.col_count += n
        def col_values(self, i):
            return [r[i - 1] if len(r) >= i else "" for r in self.vals]
        def append_rows(self, linhas, value_input_option="RAW"):
            self.vals += [list(l) for l in linhas]
            if self.falhar:
                self.falhar -= 1
                raise TimeoutError("o Google gravou e a resposta não voltou")
    _abas_fc = {ABA_MOV: _AbaFc(COL_MOV), ABA_CONTADOS: _AbaFc(COL_CONTADOS[:-1])}   # aba velha, sem `id`
    _o_fc = (globals()["_aba"], globals().get("_contagem_cache"), globals()["_garantir_gravador"])
    try:
        globals()["_aba"] = lambda nome, colunas: _abas_fc[nome]
        globals()["_contagem_cache"] = lambda: ([], linhas_para_dicts(_abas_fc[ABA_CONTADOS].vals, COL_CONTADOS))
        globals()["_garantir_gravador"] = lambda: None       # quem manda é o teste
        with _TRAVA_FILA:
            _FILA.clear()
        _pfc = {"id": "PFC1"}
        enfileirar_movimentos([{"id": "MFC1", "lote": "L1", "tipo": "saida", "produto_id": "PFC1", "qtd": "-1"}])
        enfileirar_contado(INVENTARIO, "PFC1", 5, "Prateleira B", "my", "31/12/2026 09:00")
        enfileirar_movimentos([{"id": "MFC2", "lote": "L2", "tipo": "saida", "produto_id": "PFC1", "qtd": "-1"}])
        enfileirar_contado(INVENTARIO, "PFC2", 4, "Prateleira B", "my", "31/12/2026 09:01")
        _pend_ct = [c["qtd"] for c in contagem()[1]]
        _mov_pend = [m.get("id") for m in com_pendentes([])]
        _ct_pend = [c.get("produto_id") for c in com_pendentes_de(ABA_CONTADOS, [])]
        _abas_fc[ABA_CONTADOS].falhar = 1                    # o 1º envio do contado: timeout com gravação
        _n_env = 0
        for _ in range(6):
            try:
                _n_env += esvaziar_fila()
                break
            except TimeoutError:
                continue
        with _TRAVA_FILA:
            _sobrou = len(_FILA)
        _mv_ids = [r[COL_MOV.index("id")] for r in _abas_fc[ABA_MOV].vals[1:]]
        _cab_ct = _abas_fc[ABA_CONTADOS].vals[0]
        _ct_rows = [dict(zip(_cab_ct, r)) for r in _abas_fc[ABA_CONTADOS].vals[1:]]
        _depois_ct = [c["qtd"] for c in contagem()[1]]
    finally:
        globals()["_aba"], globals()["_contagem_cache"], globals()["_garantir_gravador"] = _o_fc
        with _TRAVA_FILA:
            _FILA.clear()
        with _TRAVA_ANEXO:
            _ANEXADAS.clear()
    ok(f"contado na fila: já aparece em contagem() antes da planilha ({_pend_ct})", _pend_ct == ["5", "4"])
    ok(f"contado na fila: com_pendentes (os MOVIMENTOS) não leva o contado, e com_pendentes_de leva só o da "
       f"aba ({_mov_pend}, {_ct_pend})", _mov_pend == ["MFC1", "MFC2"] and _ct_pend == ["PFC1", "PFC2"])
    ok(f"contado na fila: movimento e contado vão cada um à SUA aba, na ordem ({_mv_ids}, "
       f"{[c['qtd'] for c in _ct_rows]}), e a fila esvazia ({_sobrou})",
       _mv_ids == ["MFC1", "MFC2"] and [c["produto_id"] for c in _ct_rows] == ["PFC1", "PFC2"] and _sobrou == 0)
    ok(f"contado na fila: a aba velha ganha a coluna `id` no fim, e o reenvio depois do timeout NÃO duplica "
       f"({_cab_ct[-1]!r}, {len(_ct_rows)} linhas)",
       _cab_ct[-1] == "id" and len(_ct_rows) == 2 and all(c["id"].startswith("C") for c in _ct_rows))
    ok(f"contado na fila: depois de gravado, aparece UMA vez ({_depois_ct})", _depois_ct == ["5", "4"])
    # ── A PRÉ-LEITURA PELA CADEIA (30/12) ──────────────────────────────────
    # A cópia de VERDADE (`pre_leitura.copia`), o `_aba`/`_ler` de verdade e o
    # `sheets.para_ler` de verdade; só a planilha é um duplo que conta as idas
    # à rede. O relógio da cópia anda à mão.
    import sheets as _sh_pl, pre_leitura as _pl_t
    class _WsPl:
        def __init__(self, cab):
            self.vals, self.col_count = [list(cab)], len(cab) + 5
        def get_all_values(self):
            _idas_pl.append("ler"); return [list(v) for v in self.vals]
        def row_values(self, i):
            return list(self.vals[i - 1])
        def append_rows(self, linhas, value_input_option="RAW"):
            self.vals += [list(l) for l in linhas]
        def update(self, **k):
            pass
    _abas_pl = {ABA_PRODUTOS: _WsPl(COL_PRODUTOS), ABA_MOV: _WsPl(COL_MOV), ABA_CODIGOS: _WsPl(COL_CODIGOS)}
    _idas_pl = []
    class _PlPl:
        def worksheet(self, nome):
            _idas_pl.append("abrir"); return _abas_pl[nome]
    _eh_copia = isinstance(_carregar_cache, _pl_t.Copia)
    ok("pré-leitura: a leitura do `carregar` é uma cópia da pré-leitura (a thread do servidor renova)",
       _eh_copia)
    if not _eh_copia:                                  # a cadeia abaixo não tem o que medir
        print("\n" + f"{falhas} FALHA(S)")
        raise SystemExit(1)
    _orig_pl = (_sh_pl.planilha, _pl_t._agora, globals()["_aba"], globals()["_ler"])
    _relogio = {"t": 1_000_000.0}
    try:
        globals()["_aba"], globals()["_ler"] = _aba_real, _ler_real
        _sh_pl.planilha = lambda: _PlPl()
        _pl_t._agora = lambda: _relogio["t"]
        _carregar_cache._entradas.clear()
        with _TRAVA_ANEXO:
            _ANEXADAS.clear()
        _cr = lambda: _carregar_somado(_carregar_cache())
        _cr()
        _i1 = list(_idas_pl); _idas_pl.clear()
        _cr()
        _i2 = list(_idas_pl); _idas_pl.clear()
        _limpar_cache(); _cr()                         # o carregar_agora
        _i3 = list(_idas_pl); _idas_pl.clear()
        _anexar(ABA_MOV, COL_MOV, [{"id": "PL1", "lote": "L", "tipo": "saida", "produto_id": "P1", "qtd": "-1"}])
        _idas_pl.clear()
        _m_dep = [x["id"] for x in _cr()[1]]
        _i4 = list(_idas_pl); _idas_pl.clear()
        _relogio["t"] += 200                           # a validade venceu; a thread renova no fundo
        _n_ren = _carregar_cache.renovar_vencidas(agora=_relogio["t"])
        _i5 = list(_idas_pl); _idas_pl.clear()
        _m_ren = [x["id"] for x in _cr()[1]]
        _i6 = list(_idas_pl); _idas_pl.clear()
    finally:
        _sh_pl.planilha, _pl_t._agora, globals()["_aba"], globals()["_ler"] = _orig_pl
        _carregar_cache._entradas.clear()
        with _TRAVA_ANEXO:
            _ANEXADAS.clear()
    ok(f"pré-leitura: a 1ª leitura abre e lê as 3 abas ({_i1})", _i1.count("abrir") == 3 and _i1.count("ler") == 3)
    ok(f"pré-leitura: dentro da validade, a cópia serve SEM rede ({_i2})", _i2 == [])
    ok(f"pré-leitura: o carregar_agora relê as 3 abas SEM reabri-las — sheets.para_ler ({_i3})",
       _i3.count("ler") == 3 and "abrir" not in _i3)
    ok(f"pré-leitura: o gravado aparece sem reler ({_m_dep}, {_i4})", _m_dep == ["PL1"] and _i4 == [])
    ok(f"pré-leitura: vencida, a RENOVAÇÃO lê no fundo ({_n_ren}, {_i5}) e o clique acha pronta ({_i6})",
       _n_ren == 1 and _i5.count("ler") == 3 and _i6 == [])
    ok(f"pré-leitura: depois da renovação o gravado aparece UMA vez ({_m_ren})", _m_ren == ["PL1"])

    print("\n" + ("TUDO OK" if not falhas else f"{falhas} FALHA(S)"))
    raise SystemExit(1 if falhas else 0)
