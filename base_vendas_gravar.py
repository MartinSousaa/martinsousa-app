"""base_vendas_gravar.py — o Studio grava a BASE DE VENDAS 2026 (dono, 15/12 e 18/12).

O QUE ELE FAZ
-------------
Lê a BASE pela Graph (a última linha com Pedido, os pedidos que ela já tem e
as fórmulas da última linha), lê as vendas das plataformas dia a dia
(`vendas_base_tela.ler_dia`) e separa o que é NOVO. Grava por botão, em
blocos, embaixo do último pedido, e relê o que gravou para conferir as
fórmulas.

NUNCA PULAR UMA VENDA CALADO (dono, 18/12)
-----------------------------------------
Toda venda lida cai em UMA destas listas, e a tela mostra todas:

    novas            vão para a BASE — com SKU ou sem (G vazio)
    sem_sku          as novas que entraram com G vazio, para completar depois
    ja_na_base       o pedido já está na BASE: não duplica
    outro_item       o pedido está na BASE, mas ESTE item não (nome diferente
                     ou item que faltou): não grava — gravar quebraria o
                     pedido em linhas separadas (X, AP–AR dependem delas
                     seguidas) — e a tela lista para conferir à mão
    canceladas       cancelada na plataforma: não grava, e a tela lista

O PEDIDO, E NÃO SÓ O ITEM, DIZ "JÁ ESTÁ NA BASE"
------------------------------------------------
A chave do dono é Plataforma + Pedido + Produto. Mas o nome do produto que a
equipe colou pode não ser o título que a API devolve hoje; só com a chave de
três partes, o mesmo pedido entraria de novo com outro nome. Então o pedido
que já existe (pelo número ou pelo alternativo, o pack do ML) não grava nada.

O SKU (coluna G)
----------------
1. a aba HISTÓRICO SKU do Controle MS (dono, 15/12), lida PELO CABEÇALHO:
   Plataforma + Produto → SKU. Produto com dois SKUs diferentes ali é
   ambíguo e não serve. Ninguém aqui viu o cabeçalho dela (Triagem, 18/12):
   a prévia diz que colunas leu, e se não achou, diz e segue para o 2;
2. o histórico da própria BASE: o SKU que a equipe deu à mesma Plataforma +
   Produto, a linha mais nova vencendo;
3. o SKU do anúncio, SE ele existe na aba PREÇO DE CUSTO. (o M faz VLOOKUP
   nela: SKU que não está lá não dá custo, então não serve);
4. nenhum: G fica VAZIO e a venda entra na lista «sem SKU».
Nunca se inventa SKU.

THREAD
------
A leitura de 40 dias leva perto de uma hora: roda em thread, com o estado num
global de módulo sob `_TRAVA` (thread não lê session_state). Um deploy no meio
perde a leitura — a BASE não, porque nada foi gravado ainda.
"""

import threading
import time
from datetime import date, timedelta

import vendas_plataformas as V

ABA = "BASE DE VENDAS 2026"
LINHAS_POR_LEITURA = 5000      # C:H, 6 colunas: 30 mil células por chamada
LINHAS_POR_PATCH = 200         # 200 × 44 = 8.800 células por PATCH
TETO_LINHAS = 200000           # a varredura para no primeiro bloco sem pedido
TETO_DIAS = 62                 # período maior que isso a tela recusa
COL_F = 3                      # F dentro de C:H

_TRAVA = threading.Lock()
_ESTADO = {"rodando": False, "acao": "", "etapa": "", "feitos": 0, "total": 0,
           "resultado": None, "gravacao": None, "erro": "", "geracao": 0}


def estado():
    with _TRAVA:
        return dict(_ESTADO)


def _marcar(**kw):
    with _TRAVA:
        _ESTADO.update(**kw)


# ── Leitura da BASE (pura, com a rede de fora) ───────────────────────────────
def data_de_serial(v):
    """Célula de data como a Graph devolve → date | None. Número de série ou
    texto dd/mm/aaaa (a coluna já teve os dois)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return date(1899, 12, 30) + timedelta(days=int(v)) if v > 0 else None
    t = str(v or "").strip()[:10]
    for sep in ("/", "-"):
        p = t.split(sep)
        if len(p) == 3:
            try:
                d, m, a = (p if sep == "/" else (p[2], p[1], p[0]))
                return date(int(a), int(m), int(d))
            except ValueError:
                return None
    return None


def ler_base(link, ler_faixa):
    """({ultima, ultima_data, pedidos, chaves, sku_hist, modelo, avisos}, erro).

    `ler_faixa` é `excel_ms.ler_faixa`. A última linha é a última com Pedido
    de verdade (Forma 10): lê C:H em blocos até um bloco sem pedido nenhum."""
    linhas, ini = [], 1
    while ini <= TETO_LINHAS:
        fim = ini + LINHAS_POR_LEITURA - 1
        fx, erro = ler_faixa(link, ABA, f"C{ini}:H{fim}", "values")
        if erro:
            return None, f"não li a BASE (C{ini}:H{fim}): {erro}"
        bloco = (fx or {}).get("values") or []
        tem = any(len(r) > COL_F and str(r[COL_F] if r[COL_F] is not None else "").strip()
                  for r in bloco)
        linhas.extend(bloco)
        if not tem or len(bloco) < LINHAS_POR_LEITURA:
            break
        ini = fim + 1
    ultima = V.ultima_linha_com_pedido([[r[COL_F] if len(r) > COL_F else ""] for r in linhas], 1)
    pedidos, chaves, sku_hist, datas = set(), set(), {}, []
    for r in linhas[1:ultima]:               # linha 1 é o cabeçalho
        r = list(r) + [""] * (6 - len(r))
        dt, plat, ped, sku, prod = r[0], r[2], r[3], r[4], r[5]
        if not str(ped if ped is not None else "").strip():
            continue
        pedidos.add((V._norm_txt(plat), chave_pedido(ped)))
        chaves.add(V.chave_venda(plat, ped, prod))
        s = str(sku if sku is not None else "").strip()
        if s:
            sku_hist[(V._norm_txt(plat), V._norm_txt(prod))] = s
        d = data_de_serial(dt)
        if d:
            datas.append(d)
    if ultima < 2:
        return None, "a BASE não tem nenhum pedido: sem linha-modelo para as fórmulas."
    fx, erro = ler_faixa(link, ABA, f"A{ultima}:{V.ULTIMA_COLUNA}{ultima}",
                         "formulasR1C1,numberFormat")
    if erro:
        return None, f"não li as fórmulas da linha {ultima}: {erro}"
    f = ((fx or {}).get("formulasR1C1") or [[]])[0]
    fmt = ((fx or {}).get("numberFormat") or [[]])[0]
    modelo = V.modelo_da_linha(f, fmt)
    return {"ultima": ultima, "ultima_data": max(datas) if datas else None,
            "pedidos": pedidos, "chaves": chaves, "sku_hist": sku_hist,
            "modelo": modelo, "avisos": modelo["avisos"]}, ""


def chave_pedido(pedido):
    """O número do pedido como chave. Pedido só de dígitos com mais de 15 vira
    os 15 primeiros + o tamanho: o Excel guarda 15 dígitos, e a BASE tem
    pedido digitado como NÚMERO (2000011032061653 lá é ...650). Sem isso o
    pedido que já está na BASE não se reconhece e entra de novo. Pura."""
    t = V._norm_txt(V._pedido_txt(pedido)).lstrip("'")
    return f"{t[:15]}~{len(t)}" if t.isdigit() and len(t) > 15 else t


# ── A aba HISTÓRICO SKU (pura, com a leitura de fora) ────────────────────────
ABA_HIST = "HISTÓRICO SKU"
# Os nomes que cada coluna pode ter no cabeçalho, sem acento e em minúscula.
CAB_HIST = {"plataforma": ("plataforma", "canal", "loja", "marketplace"),
            "produto": ("produto", "titulo", "titulo do anuncio", "anuncio", "descricao",
                        "nome do produto", "nome"),
            "sku": ("sku", "codigo sku", "sku do produto")}


def _sem_acento(t):
    import unicodedata
    t = unicodedata.normalize("NFD", str(t if t is not None else ""))
    return " ".join("".join(c for c in t if unicodedata.category(c) != "Mn").casefold().split())


def aba_historico(nomes):
    """O nome real da aba (acento, caixa e espaço não contam). Pura."""
    alvo = _sem_acento(ABA_HIST)
    return next((n for n in nomes if _sem_acento(n).rstrip(" .") == alvo), "")


def mapa_historico(colunas, registros):
    """({(plataforma, produto): sku}, info). Pura.

    As colunas se acham pelo CABEÇALHO. `info` diz o que foi lido, para a
    prévia: {"colunas": {campo: nome}, "linhas", "ambiguos", "erro"}."""
    achadas = {}
    for campo, nomes in CAB_HIST.items():
        for nome in nomes:
            c = next((c for c in colunas if _sem_acento(c) == nome), None)
            if c is not None:
                achadas[campo] = c
                break
    info = {"colunas": achadas, "linhas": 0, "ambiguos": 0, "erro": ""}
    falta = [c for c in CAB_HIST if c not in achadas]
    if falta:
        info["erro"] = (f"não achei no cabeçalho: {', '.join(falta)} (cabeçalho lido: "
                        + ", ".join(str(c) for c in list(colunas)[:12]) + ")")
        return {}, info
    vistos = {}
    for r in registros or []:
        sku = str(r.get(achadas["sku"]) if r.get(achadas["sku"]) is not None else "").strip()
        k = (V._norm_txt(r.get(achadas["plataforma"])), V._norm_txt(r.get(achadas["produto"])))
        if not sku or not k[0] or not k[1]:
            continue
        info["linhas"] += 1
        vistos.setdefault(k, set()).add(" ".join(sku.split()).upper())
    mapa = {k: next(iter(v)) for k, v in vistos.items() if len(v) == 1}
    info["ambiguos"] = sum(1 for v in vistos.values() if len(v) > 1)
    return mapa, info


def ler_historico(fonte=None, limite=None):
    """(mapa, info) da HISTÓRICO SKU, com prazo (o download do Controle MS
    é de 12 MB). Qualquer falha vira `info["erro"]`, e o SKU segue pelo
    histórico da BASE."""
    caixa = {}

    def _ler():
        try:
            if fonte:
                caixa["r"] = fonte()
                return
            import controle_ms as _cms
            nomes, erro = _cms.abas()
            if erro:
                caixa["r"] = ({}, {"colunas": {}, "linhas": 0, "ambiguos": 0, "erro": erro})
                return
            aba = aba_historico(nomes)
            if not aba:
                caixa["r"] = ({}, {"colunas": {}, "linhas": 0, "ambiguos": 0,
                                   "erro": f"a aba «{ABA_HIST}» não existe no Controle MS"})
                return
            df, erro = _cms.ler(aba)
            if erro:
                caixa["r"] = ({}, {"colunas": {}, "linhas": 0, "ambiguos": 0, "erro": erro})
                return
            caixa["r"] = mapa_historico(list(df.columns), df.to_dict("records"))
        except Exception as e:
            caixa["r"] = ({}, {"colunas": {}, "linhas": 0, "ambiguos": 0,
                               "erro": f"{type(e).__name__}: {str(e)[:120]}"})
    t = threading.Thread(target=_ler, daemon=True)
    t.start()
    t.join(LIMITE_SKU_S if limite is None else limite)
    return caixa.get("r") or ({}, {"colunas": {}, "linhas": 0, "ambiguos": 0,
                                   "erro": "a leitura passou do prazo"})


# ── Separar o que é novo (pura) ──────────────────────────────────────────────
def separar(lidas, base, skus_validos=frozenset(), hist=None):
    """Toda venda lida cai numa lista — nenhuma some. Pura.

    {"novas", "sem_sku", "ja_na_base", "outro_item", "canceladas"}; cada nova
    ganha "sku" e "origem_sku"."""
    import estoque as _E
    validos = {_E.normalizar_sku(s) for s in skus_validos}
    fora = {"novas": [], "sem_sku": [], "ja_na_base": [], "outro_item": [], "canceladas": []}
    vistas = set()
    ordem = sorted(lidas, key=lambda x: (str(x.get("data") or ""), x["plataforma"],
                                          V._pedido_txt(x["pedido"])))
    for l in ordem:
        k = V.chave_venda(l["plataforma"], l["pedido"], l["produto"])
        if k in vistas:
            continue                          # a mesma venda lida duas vezes
        vistas.add(k)
        if l.get("cancelado"):
            fora["canceladas"].append(l)
            continue
        plat = V._norm_txt(l["plataforma"])
        nums = {chave_pedido(n) for n in [l["pedido"], *(l.get("alternativos") or [])]}
        if any((plat, n) in base["pedidos"] for n in nums):
            fora["ja_na_base" if k in base["chaves"] else "outro_item"].append(l)
            continue
        prod = V._norm_txt(l["produto"])
        sku = (hist or {}).get((plat, prod), "")
        origem = "HISTÓRICO SKU" if sku else ""
        if not sku:
            sku = base["sku_hist"].get((plat, prod), "")
            origem = "histórico da BASE" if sku else ""
        if not sku:
            s = _E.normalizar_sku(l.get("sku_plataforma"))
            if s and s in validos:
                sku, origem = s, "anúncio (está na PREÇO DE CUSTO.)"
        nova = {**l, "sku": sku, "origem_sku": origem}
        fora["novas"].append(nova)
        if not sku:
            fora["sem_sku"].append(nova)
    return fora


def previa(sep, inicio, fim):
    """O texto do dono e a tabela por plataforma × semana. Pura."""
    novas = sep["novas"]
    txt = (f"{len(novas)} venda(s) nova(s) de {inicio:%d/%m} a {fim:%d/%m} · "
           f"{len(sep['sem_sku'])} sem SKU")
    tab = {}
    for l in novas:
        d = l.get("data")
        seg = (d - timedelta(days=d.weekday())) if d else None
        chave = (l["plataforma"], seg)
        t = tab.setdefault(chave, {"Plataforma": l["plataforma"],
                                   "Semana de": f"{seg:%d/%m}" if seg else "—",
                                   "Vendas": 0, "Sem SKU": 0, "Total R$": 0.0})
        t["Vendas"] += 1
        t["Sem SKU"] += 0 if l["sku"] else 1
        t["Total R$"] = round(t["Total R$"] + (l.get("total") or 0.0), 2)
    return txt, [tab[k] for k in sorted(tab, key=lambda k: (k[0], str(k[1])))]


def dias_ate(novas, ultimo_dia):
    """As novas até `ultimo_dia` (inclusive). As linhas já estão em ordem de
    data, então é um prefixo: o pedido nunca se parte."""
    return [l for l in novas if l.get("data") and l["data"] <= ultimo_dia]


def matriz(novas, modelo):
    """(linhas A..AR, formatos) das vendas, na ordem. Pura."""
    lin = [V.linha_da_base(l, modelo, sku=l.get("sku", "")) for l in novas]
    return lin, [list(modelo["formatos"]) for _ in lin]


def erros_nas_formulas(valores, modelo):
    """{letra: n} das colunas de fórmula que deram erro (#VALUE!, #SPILL!…)
    nas linhas gravadas. É a conferência de que a fórmula estendida calcula
    — a de matriz (R, S, T, U, AJ, AK, AR) inclusive. Pura."""
    fora = {}
    for r in valores or []:
        for i in modelo["formulas"]:
            v = r[i] if i < len(r) else ""
            if isinstance(v, str) and v.startswith("#"):
                fora[V._letra(i)] = fora.get(V._letra(i), 0) + 1
    return fora


# ── Os trabalhos em thread ───────────────────────────────────────────────────
LIMITE_SKU_S = 180


def _skus_validos(limite=None, fonte=None):
    """Os SKUs da PREÇO DE CUSTO., com prazo: essa leitura já ficou presa
    (o índice de anúncios tem o mesmo prazo, `indice_anuncios.LIMITE_SKU_S`).
    Estourou: segue sem eles — o SKU sai só do histórico da BASE."""
    caixa = {}

    def _ler():
        try:
            if fonte:
                caixa["t"] = fonte()
            else:
                import estoque as _E
                caixa["t"] = _E.tabela_de_sku_da_planilha()[0]
        except Exception:
            caixa["t"] = {}
    t = threading.Thread(target=_ler, daemon=True)
    t.start()
    t.join(LIMITE_SKU_S if limite is None else limite)
    return set(caixa.get("t") or {})


def ler_periodo(link, inicio, fim, ler_faixa=None, ler_dia=None, skus=None, gen=None,
                historico=None):
    """Síncrona: lê a BASE e as plataformas, dia a dia, e deixa o resultado
    em `_ESTADO`. A tela a chama numa thread."""
    if ler_faixa is None:
        import excel_ms as _xm
        ler_faixa = _xm.ler_faixa
    if ler_dia is None:
        import vendas_base_tela as _vt
        ler_dia = _vt.ler_dia
    _marcar(etapa="lendo a BASE", feitos=0, total=0)
    base, erro = ler_base(link, ler_faixa)
    if erro:
        _marcar(rodando=False, erro=erro, etapa="")
        return
    aviso = ""
    if inicio is None:
        # O ÚLTIMO dia da BASE, e não o seguinte: se a equipe digitou metade
        # dele, a outra metade entra — o pedido que já está lá não duplica.
        inicio = base["ultima_data"] or fim
    if (fim - inicio).days + 1 > TETO_DIAS:
        fim = inicio + timedelta(days=TETO_DIAS - 1)
        aviso = f"período cortado em {TETO_DIAS} dias: lido até {fim:%d/%m}. Leia de novo para o resto."
    dias = [inicio + timedelta(days=i) for i in range((fim - inicio).days + 1)]
    _marcar(total=len(dias))
    lidas, fontes = [], {}
    for i, d in enumerate(dias):
        _marcar(etapa=f"lendo as plataformas: {d:%d/%m}", feitos=i)
        r = ler_dia(d)
        lidas += r["linhas"]
        for nome, e in r["fontes"].items():
            if e:
                fontes.setdefault(nome, []).append(f"{d:%d/%m}: {e}")
    # O Bling lista o dia pela data dele; o que cair fora do período não entra.
    lidas = [l for l in lidas if not l.get("data") or inicio <= l["data"] <= fim]
    _marcar(etapa="lendo a HISTÓRICO SKU e a PREÇO DE CUSTO.")
    hist, info_hist = historico if historico is not None else ler_historico()
    sep = separar(lidas, base, _skus_validos() if skus is None else skus, hist)
    txt, tab = previa(sep, inicio, fim)
    res = {"inicio": inicio, "fim": fim, "base": base, "sep": sep, "fontes": fontes,
           "texto": txt, "tabela": tab, "lidas": len(lidas), "aviso": aviso,
           "historico": info_hist}
    with _TRAVA:
        if gen is None or _ESTADO["geracao"] == gen:
            _ESTADO.update(rodando=False, resultado=res, etapa="", feitos=len(dias), erro="")


def gravar(link, res, ultimo_dia, ler_faixa=None, gravar_bloco=None, gen=None):
    """Síncrona: grava as novas até `ultimo_dia` embaixo do último pedido.

    Antes de cada PATCH confere que a linha de cima tem pedido e as de baixo
    estão vazias — alguém pode estar digitando na BASE agora. Depois relê os
    valores das linhas gravadas e conta erro de fórmula."""
    import excel_ms as _xm
    ler_faixa = ler_faixa or _xm.ler_faixa
    gravar_bloco = gravar_bloco or _xm.gravar_bloco
    base = res["base"]
    novas = dias_ate(res["sep"]["novas"], ultimo_dia)
    lin, fmts = matriz(novas, base["modelo"])
    primeira = base["ultima"] + 1
    feitas, erro = 0, ""
    _marcar(etapa="gravando", feitos=0, total=len(lin))
    for i in range(0, len(lin), LINHAS_POR_PATCH):
        a, b = primeira + i, primeira + min(i + LINHAS_POR_PATCH, len(lin)) - 1
        fx, erro = ler_faixa(link, ABA, f"F{a - 1}:F{b}", "values")
        if erro:
            break
        col = [(c[0] if c else "") for c in (fx or {}).get("values") or []]
        if not col or not str(col[0] if col[0] is not None else "").strip() or any(
                str(c if c is not None else "").strip() for c in col[1:]):
            erro = (f"a BASE mudou enquanto o Studio gravava (linhas {a}–{b} não estão "
                    "vazias embaixo do último pedido). Parei; leia de novo.")
            break
        erro = gravar_bloco(link, ABA, f"A{a}:{V.ULTIMA_COLUNA}{b}",
                            lin[i:i + LINHAS_POR_PATCH], fmts[i:i + LINHAS_POR_PATCH])
        if erro:
            break
        feitas = b - primeira + 1
        _marcar(feitos=feitas)
    erros_f = {}
    if feitas:
        fx, e2 = ler_faixa(link, ABA, f"A{primeira}:{V.ULTIMA_COLUNA}{primeira + feitas - 1}",
                           "values")
        erros_f = erros_nas_formulas((fx or {}).get("values"), base["modelo"]) if not e2 else {}
        if e2:
            erros_f = {"(não relidas)": e2}
    g = {"feitas": feitas, "pedidas": len(lin), "erro": erro, "primeira": primeira,
         "ultimo_dia": ultimo_dia, "erros_formula": erros_f,
         "sem_sku": [primeira + k for k, l in enumerate(novas[:feitas]) if not l.get("sku")]}
    with _TRAVA:
        if gen is None or _ESTADO["geracao"] == gen:
            # O que foi lido deixa de valer: a BASE mudou. Lê de novo.
            _ESTADO.update(rodando=False, gravacao=g, resultado=None, etapa="",
                           erro=erro)


def iniciar(acao, alvo, *args):
    """Uma thread por vez. False se já há uma rodando."""
    with _TRAVA:
        if _ESTADO["rodando"]:
            return False
        _ESTADO["geracao"] += 1
        gen = _ESTADO["geracao"]
        _ESTADO.update(rodando=True, acao=acao, etapa="começando", feitos=0, total=0,
                       erro="", **({"gravacao": None} if acao == "ler" else {}))

    def _rodar():
        try:
            alvo(*args, gen=gen)
        except Exception as e:
            _marcar(rodando=False, etapa="", erro=f"{type(e).__name__}: {str(e)[:160]}")
    threading.Thread(target=_rodar, daemon=True).start()
    return True


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    falhas = []

    def ok(nome, cond):
        print(("ok    " if cond else "FALHA ") + nome)
        if not cond:
            falhas.append(nome)

    ok("data: série do Excel e texto dd/mm/aaaa",
       data_de_serial(46331) == date(2026, 11, 5) and data_de_serial("05/11/2026") == date(2026, 11, 5)
       and data_de_serial("") is None and data_de_serial(True) is None)

    # A BASE como a Graph devolve: C:H com cabeçalho, pedido de 16 dígitos
    # como número, o nome real da equipe com + ( ) e espaço duplo, e linhas
    # vazias no fim (o tamanho declarado não conta — Forma 10).
    _NOME = "Carimbo Para Chá De Bebê  Revelação + KIT (2)"
    _C = [["Data", "Situação", "Plataforma", "Pedido", "SKU", "Produto"],
          [46330, "Entregue", "MercadoLivre4", 2000011032061653, "MS-1656", "Kit A"],
          [46331, "Enviado", "Shopee1", "261105FRBRY195", "MS-624", _NOME],
          ["", "", "", "", "", ""], ["", "", "", "", "", ""]]
    _f44 = [""] * 44
    _f44[0], _f44[12] = "=MONTH(RC[2])", "=IFERROR(VLOOKUP(RC[-6],'PREÇO DE CUSTO.'!C2:C5,4,0),0)"
    _f44[17] = "=SUM(RC[-9]:RC[-8])"
    _faixas = []

    def _lf(link, aba, end, campos="values"):
        _faixas.append(end)
        if end.startswith("C1:"):
            return {"values": _C}, ""
        if end.startswith("A3:"):
            return {"formulasR1C1": [_f44], "numberFormat": [["General"] * 44]}, ""
        return {"values": []}, ""

    _b, _e = ler_base("lnk", _lf)
    ok("BASE: última linha é a última COM pedido, não a declarada",
       not _e and _b["ultima"] == 3 and _b["ultima_data"] == date(2026, 11, 5))
    ok("BASE: lê as fórmulas da última linha com pedido", "A3:AR3" in _faixas)
    ok("BASE: modelo estende A, M e R", set(_b["modelo"]["formulas"]) == {0, 12, 17})
    ok("BASE: histórico de SKU por Plataforma + Produto (nome real)",
       _b["sku_hist"][("shopee1", V._norm_txt(_NOME))] == "MS-624")
    ok("BASE vazia: recusa, sem linha-modelo",
       ler_base("l", lambda *a, **k: ({"values": [_C[0]]}, ""))[0] is None)
    ok("BASE: erro da Graph vira erro", ler_base("l", lambda *a, **k: (None, "HTTP 423"))[1].endswith("HTTP 423"))

    # A CADEIA de verdade: ler_ml → linhas_ml, como a tela faz (Forma 7).
    def _req(metodo, conta, tok, caminho, params):
        if caminho == "/orders/search":
            return {"results": _peds if params["offset"] == 0 else [],
                    "paging": {"total": len(_peds)}}, ""
        return None, "sem envio"

    def _ped(pid, pack, titulo, sku, status="paid", dia=6):
        return {"id": pid, "pack_id": pack, "status": status,
                "date_created": f"2026-11-0{dia}T10:00:00.000-03:00", "shipping": {},
                "order_items": [{"item": {"title": titulo, "seller_sku": sku},
                                 "quantity": 1, "unit_price": 30.0, "sale_fee": 5.0}]}
    _peds = [_ped(1, None, "Kit A", "MS-1656"),                       # histórico: MS-1656
             _ped(2, None, "Caneca + Pires (2)  Azul", "MS-3500"),   # anúncio na PREÇO DE CUSTO.
             _ped(3, None, "Produto Novo", "XX-1"),                  # nada: sem SKU
             _ped(4, None, "Kit C", "", status="cancelled"),         # cancelada
             _ped(2000011032061653, None, "Kit A", "MS-1656", dia=5),  # já na BASE
             _ped(2000011032061653, None, "Kit A outro nome", "", dia=5)]  # pedido na BASE, item não
    _lm = V.ler_ml("ml4", "t", "55", date(2026, 11, 6), _req)
    _lidas = V.linhas_ml("ml4", _lm["pedidos"], _lm["envios"], "55")
    _s = separar(_lidas + _lidas, _b, {"ms-3500"})
    ok("cadeia: toda venda lida cai numa lista (nenhuma some)",
       sum(len(v) for k, v in _s.items() if k != "sem_sku") == 6)
    ok("SKU 1º do histórico da BASE",
       [(l["produto"], l["sku"]) for l in _s["novas"]][0] == ("Kit A", "MS-1656"))
    ok("SKU 2º do anúncio, só se estiver na PREÇO DE CUSTO.",
       any(l["sku"] == "MS-3500" and l["origem_sku"].startswith("anúncio") for l in _s["novas"]))
    ok("sem SKU: entra mesmo assim (dono, 18/12), com G vazio, e vai para a lista",
       [l["produto"] for l in _s["sem_sku"]] == ["Produto Novo"]
       and any(l["produto"] == "Produto Novo" for l in _s["novas"]))
    ok("cancelada não grava e é listada", [l["pedido"] for l in _s["canceladas"]] == ["4"])
    ok("pedido já na BASE (16 dígitos, número na planilha) não volta",
       [l["produto"] for l in _s["ja_na_base"]] == ["Kit A"])
    ok("pedido na BASE com item de outro nome: não grava, lista para conferir",
       [l["produto"] for l in _s["outro_item"]] == ["Kit A outro nome"])
    # HISTÓRICO SKU pelo cabeçalho, com o nome real (+ ( ) e espaço duplo).
    _hm, _hi = mapa_historico(["Plataforma", "Título do anúncio", "Quantidade", "SKU"], [
        {"Plataforma": "MercadoLivre4", "Título do anúncio": "Caneca + Pires (2) Azul",
         "Quantidade": 1, "SKU": "ms-777"},
        {"Plataforma": "MercadoLivre4", "Título do anúncio": "Kit A", "Quantidade": 1, "SKU": "MS-1"},
        {"Plataforma": "MercadoLivre4", "Título do anúncio": "Kit A", "Quantidade": 2, "SKU": "MS-2"}])
    ok("HISTÓRICO: colunas achadas pelo cabeçalho, e ditas para a prévia",
       _hi["colunas"] == {"plataforma": "Plataforma", "produto": "Título do anúncio", "sku": "SKU"}
       and _hi["linhas"] == 3 and _hi["ambiguos"] == 1 and not _hi["erro"])
    ok("HISTÓRICO: produto com dois SKUs é ambíguo e não serve",
       (V._norm_txt("MercadoLivre4"), V._norm_txt("Kit A")) not in _hm)
    _sh = separar(_lidas, _b, {"ms-3500"}, _hm)
    ok("HISTÓRICO vem antes do anúncio; o ambíguo cai no histórico da BASE",
       {l["produto"]: (l["sku"], l["origem_sku"]) for l in _sh["novas"]}
       == {"Kit A": ("MS-1656", "histórico da BASE"),
           "Caneca + Pires (2)  Azul": ("MS-777", "HISTÓRICO SKU"),
           "Produto Novo": ("", "")})
    _hm2, _hi2 = mapa_historico(["Col1", "Col2"], [{"Col1": 1}])
    ok("HISTÓRICO sem o cabeçalho esperado: diz o que leu, e não usa nada",
       _hm2 == {} and "plataforma" in _hi2["erro"] and "Col1" in _hi2["erro"])
    ok("HISTÓRICO: a aba se acha sem acento/caixa", aba_historico(["X", "HISTORICO  SKU"]) == "HISTORICO  SKU")
    ok("HISTÓRICO: leitura presa passa do prazo e vira erro",
       ler_historico(lambda: time.sleep(2), 0.2)[1]["erro"] == "a leitura passou do prazo")
    _t, _tab = previa(_s, date(2026, 11, 5), date(2026, 11, 6))
    ok("prévia no formato do dono", _t == "3 venda(s) nova(s) de 05/11 a 06/11 · 1 sem SKU")
    ok("prévia por plataforma × semana",
       _tab == [{"Plataforma": "MercadoLivre4", "Semana de": "02/11", "Vendas": 3,
                 "Sem SKU": 1, "Total R$": 90.0}])
    _lin, _fm = matriz(_s["novas"], _b["modelo"])
    ok("matriz: 44 colunas, G vazio no sem SKU, fórmula de M estendida",
       len(_lin) == 3 and all(len(r) == 44 for r in _lin)
       and [r[6] for r in _lin] == ["MS-1656", "MS-3500", ""] and _lin[0][12].startswith("=IFERROR"))
    ok("1 dia para conferência é um prefixo da lista",
       dias_ate(_s["novas"], date(2026, 11, 5)) == []
       and len(dias_ate(_s["novas"], date(2026, 11, 6))) == 3)
    ok("erro de fórmula nas linhas gravadas é contado por coluna",
       erros_nas_formulas([[""] * 17 + ["#SPILL!"] + [""] * 26, [0] * 44], _b["modelo"]) == {"R": 1})

    # O período automático começa no ÚLTIMO dia da BASE; a cadeia inteira na thread.
    _dias = []
    _ESTADO["geracao"] = 3
    ler_periodo("lnk", None, date(2026, 11, 6), _lf,
                lambda d: _dias.append(d) or {"linhas": _lidas if d == date(2026, 11, 6) else [],
                                              "fontes": {"Shein1": "Bling não autorizado"}},
                skus={"MS-3500"}, gen=3, historico=({}, {"erro": "x"}))
    _r = estado()["resultado"]
    ok("período automático: do último dia da BASE (05/11) até o fim",
       _dias == [date(2026, 11, 5), date(2026, 11, 6)] and _r["inicio"] == date(2026, 11, 5))
    ok("período: a fonte que falhou fica registrada por dia",
       _r["fontes"] == {"Shein1": ["05/11: Bling não autorizado", "06/11: Bling não autorizado"]})
    ok("período: a mesma separação da cadeia", len(_r["sep"]["novas"]) == 3)
    _dias.clear()
    ler_periodo("lnk", date(2026, 1, 1), date(2026, 12, 1), _lf,
                lambda d: _dias.append(d) or {"linhas": [], "fontes": {}}, skus=set(), gen=3,
                historico=({}, {"erro": "x"}))
    ok("período maior que o teto é cortado, e a tela diz", len(_dias) == TETO_DIAS
       and "cortado" in estado()["resultado"]["aviso"])

    ok("pedido de 16 dígitos casa com o número que o Excel guardou (15)",
       chave_pedido("2000011032061653") == chave_pedido(2000011032061650)
       and chave_pedido("2000011032061653") != chave_pedido("2000011032061753")
       and chave_pedido("261105FRBRY195") == "261105frbry195"
       and chave_pedido("'2000011032061653") == chave_pedido("2000011032061653"))
    _b15 = {**_b, "pedidos": {("mercadolivre4", chave_pedido(2000011032061650))}, "chaves": set()}
    ok("pedido que o Excel cortou não entra de novo",
       not separar([{**_lidas[0], "pedido": "2000011032061653", "alternativos": []}],
                   _b15, set())["novas"])
    ok("SKUs da PREÇO DE CUSTO. com prazo: presa, segue sem eles",
       _skus_validos(0.2, lambda: time.sleep(2) or {"X": 1}) == set()
       and _skus_validos(1, lambda: {"MS-1": {}}) == {"MS-1"})

    # Gravar: PATCH embaixo do último pedido, confere antes, relê depois.
    _patches = []

    def _lf2(link, aba, end, campos="values"):
        if end == "F3:F6":
            return {"values": [["261105FRBRY195"], [""], [""], [""]]}, ""
        if end.startswith("A4:"):
            return {"values": [[1] * 44] * 3}, ""
        return None, "inesperado " + end

    _res = {"base": _b, "sep": _s}
    _ESTADO["geracao"] = 7
    gravar("lnk", _res, date(2026, 11, 6), _lf2,
           lambda l, a, end, f, fm: _patches.append((end, len(f))) or "", gen=7)
    _g = estado()["gravacao"]
    ok("gravar: um PATCH em A4:AR6, logo abaixo do último pedido",
       _patches == [("A4:AR6", 3)] and _g["feitas"] == 3 and not _g["erro"])
    ok("gravar: as linhas sem SKU saem com o número da linha", _g["sem_sku"] == [6])
    ok("gravar: o resultado lido deixa de valer (a BASE mudou)", estado()["resultado"] is None)
    _patches.clear()
    gravar("lnk", _res, date(2026, 11, 6),
           lambda l, a, end, c="values": ({"values": [["x"], ["ALGUÉM"], [""], [""]]}, ""),
           lambda *a: _patches.append(a) or "", gen=7)
    ok("gravar: alguém digitou embaixo → não grava e diz por quê",
       _patches == [] and "BASE mudou" in estado()["gravacao"]["erro"])

    # A thread: o resultado chega ao estado; segunda chamada com uma rodando recusa.
    _fim = threading.Event()

    def _alvo(x, gen=None):
        _fim.wait(2)
        _marcar(rodando=False, etapa="", resultado={"x": x})
    _ESTADO["rodando"] = False
    ok("iniciar: começa", iniciar("ler", _alvo, 1))
    ok("iniciar: segunda com uma rodando recusa", not iniciar("ler", _alvo, 2))
    _fim.set()
    for _ in range(50):
        if not estado()["rodando"]:
            break
        time.sleep(0.05)
    ok("iniciar: o resultado da thread chega ao estado", estado()["resultado"] == {"x": 1})

    print(f"\nfalhas: {len(falhas)}")
    sys.exit(1 if falhas else 0)
