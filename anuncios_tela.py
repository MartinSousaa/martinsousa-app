"""anuncios_tela.py — Anúncios: Desativação · Reativação · Exclusão (ML + Shopee).

O PEDIDO (dono, 17/12, layout aprovado na Triagem)
--------------------------------------------------
Um lugar só para os anúncios das seis contas (ML1–ML4, Shopee 1 e 2):

- DESATIVAÇÃO: busca no Studio (título, palavra, SKU, nº do anúncio, código)
  ou planilha; marca; desativa agora ou programa por linha; reativação
  programada opcional; «Nome da operação» obrigatório.
- REATIVAÇÃO: escolhe a operação gravada, todos marcados, reativa agora ou
  programa. Só o que o Studio desativou e estava no ar antes.
- EXCLUSÃO: a tela de `excluir_anuncios_ml` (sempre na hora).

A BASE DA BUSCA (17/12) é o índice próprio montado pela API
(`indice_anuncios`), guardado na planilha do Studio. Ao abrir a tela, uma
atualização rápida roda em segundo plano (anúncio novo aparece); de
madrugada, a completa. A busca filtra na memória: digitar não custa rede
(Regra 8). É TEXTO, nunca padrão (Regra 13): sem acento, sem maiúscula,
todas as palavras em qualquer ordem. A consolidada fica só como opção no
«Ou subir planilha».

QUEM EXECUTA: agora → threads de `pausar_anuncios` (conferem o status real
antes); programado → linha na memória `anuncios_pausados`, e o Fim de
Expediente (`rodar_agendado`) roda no horário do cron dele, que a tela mostra.
"""
import io
import unicodedata
from datetime import datetime, timedelta

import streamlit as st

import pausar_anuncios as _pa

FORMATO = _pa.FORMATO
CABECALHOS_BASE = ("plataforma", "conta", "id do anuncio", "titulo")
NOMES_CONTA = {"ml1": "ML1", "ml2": "ML2", "ml3": "ML3", "ml4": "ML4",
               "shp1": "Shopee 1", "shp2": "Shopee 2"}
COLUNAS_MODELO = ("Plataforma", "Conta", "Nº do anúncio", "ID da variação", "Ação", "Data", "Hora")
# A leitura é pelo NOME da coluna: o modelo de antes (sem «ID da variação»)
# continua valendo.
_CHAVE_MODELO = {"Plataforma": "plataforma", "Conta": "conta", "Nº do anúncio": "item",
                 "ID da variação": "variacao", "Ação": "acao", "Data": "data", "Hora": "hora"}
OBRIGATORIAS_MODELO = ("Plataforma", "Conta", "Nº do anúncio", "Ação")
ACOES = {"desativar": "paused", "reativar": "active", "excluir": "excluir"}
SUBABAS = ("Desativação", "Reativação", "Exclusão", "Histórico", "Pouco estoque")
# O cron do Fim de Expediente (Railway, mudado e lido de volta em 17/12, com
# o sim do dono): «*/15 * * * *» = de 15 em 15 min, 24 h, todos os dias. Era
# «*/15 12-23 * * 1-5» (9h–20h45 seg–sex); a trava dessa janela passou para
# `fechar_expediente.na_janela_de_antes`, e os anúncios rodam a qualquer hora.
CRON_PASSO = 15


# ── Puras ─────────────────────────────────────────────────────────────────────
def norm(txt):
    """Sem acento, minúsculo, espaços simples. A busca e os cabeçalhos."""
    t = unicodedata.normalize("NFKD", str(txt if txt is not None else ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(t.lower().split())


def eh_base(cabecalho):
    """A aba consolidada? Pelos nomes das colunas."""
    tem = {norm(c) for c in cabecalho or []}
    return all(c in tem for c in CABECALHOS_BASE)


def _id(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v if v is not None else "").strip().upper()


def conta_da_linha(plataforma, conta):
    """'ml1'..'shp2', ou '' quando a plataforma não tem ação (TikTok, Shein)."""
    c = norm(conta).replace(" ", "")
    if c in _pa.CONTAS:
        return c
    p = norm(plataforma)
    dig = "".join(ch for ch in c if ch.isdigit())
    if dig and ("mercado" in p or p in ("ml", "meli")):
        return f"ml{dig}" if f"ml{dig}" in _pa.CONTAS else ""
    if dig and "shopee" in p:
        return f"shp{dig}" if f"shp{dig}" in _pa.CONTAS else ""
    if c.startswith("shopee") and dig:
        return f"shp{dig}" if f"shp{dig}" in _pa.CONTAS else ""
    return ""


def anuncios_da_base(cabecalho, linhas):
    """Um registro por (conta, anúncio) — a base tem uma linha por variação."""
    cab = [norm(c) for c in cabecalho]

    def col(*nomes):
        for n in nomes:
            if n in cab:
                return cab.index(n)
        return None
    i = {k: col(*v) for k, v in {
        "plat": ("plataforma",), "conta": ("conta",), "item": ("id do anuncio",),
        "tit": ("titulo",), "var": ("variacao",), "sku": ("sku da plataforma", "sku"),
        "status": ("status",), "prod": ("produto do studio",),
        "cod": ("codigo do produto no studio (corrigir)", "codigo do produto no studio"),
        "foto": ("foto",)}.items()}
    out, ordem = {}, []
    for r in linhas:
        r = list(r) + [None] * (len(cab) - len(r))

        def v(k):
            return r[i[k]] if i[k] is not None else None
        item = _id(v("item"))
        if not item:
            continue
        conta = conta_da_linha(v("plat"), v("conta"))
        chave = (conta or norm(v("conta")), item)
        if chave not in out:
            out[chave] = {"plataforma": str(v("plat") or ""), "conta": conta,
                          "conta_txt": str(v("conta") or ""), "item": item,
                          "titulo": str(v("tit") or ""), "status": str(v("status") or ""),
                          "skus": [], "codigos": [], "variacoes": [], "foto": ""}
            ordem.append(chave)
        a = out[chave]
        f = str(v("foto") or "").strip()
        if not a["foto"] and f.startswith(("https://", "data:image/")):
            a["foto"] = f
        for campo, k in (("skus", "sku"), ("codigos", "cod"), ("codigos", "prod"),
                         ("variacoes", "var")):
            x = str(v(k) or "").strip()
            if x and x not in a[campo]:
                a[campo].append(x)
    return [out[k] for k in ordem]


def buscar(anuncios, texto):
    """Os anúncios que têm TODAS as palavras — título, SKU, nº, código, variação.
    Texto, nunca padrão: «Porta 2 Relógio + Jóias» acha a si mesmo. Palavra
    só de símbolo («+», «/», «-») não conta: 17/12, no índice real, «+» virava
    palavra obrigatória e o nome que a equipe digita achava ZERO dos anúncios
    «Porta Relógio Joias» das seis contas."""
    palavras = [p for p in norm(texto).split() if any(c.isalnum() for c in p)]
    if not palavras:
        return []
    fora = []
    for a in anuncios:
        onde = norm(" ".join([a["titulo"], a["item"], *a["skus"], *a["codigos"], *a["variacoes"]]))
        if all(p in onde for p in palavras):      # todas as palavras, em qualquer ordem
            fora.append(a)
    return fora


def linha_da_tela(a, desativar_em=""):
    """O anúncio na tabela da Desativação."""
    return {"marcado": False, "plataforma": a.get("plataforma", ""), "conta": a["conta"],
            "conta_txt": a.get("conta_txt", ""), "item": a["item"],
            "titulo": a.get("titulo", ""), "sku": ", ".join(a.get("skus", []))[:60],
            "codigo": ", ".join(a.get("codigos", []))[:60], "status": a.get("status", ""),
            "desativar_em": desativar_em, "foto": a.get("foto", ""), "variacao": ""}


def sem_o_pouco_estoque(registros, estado):
    """(os registros livres, quantos saíram | None). Sem o estado dos grupos
    (não lido): NENHUM registro — a reativação trava em vez de arriscar.
    A regra é a da rotina (`pouco_estoque.tirar_controlados`). Pura."""
    if estado is None:
        return [], None
    import pouco_estoque as _pe
    return _pe.tirar_controlados(registros, estado)


def fotos_por_anuncio(anuncios):
    """{(conta, nº): url} — a Reativação lê da memória da pausa, que não tem
    foto; a foto vem do índice. Pura."""
    return {(a["conta"], a["item"]): a["foto"] for a in anuncios if a.get("foto")}


def fatia(linhas, pagina, por_pagina):
    """(as linhas da página, nº de páginas, página válida). Pura. A tabela
    desenha UMA página: milhares de fotos de uma vez travariam o navegador."""
    n = max(1, -(-len(linhas) // por_pagina))
    p = min(max(1, int(pagina or 1)), n)
    return linhas[(p - 1) * por_pagina:p * por_pagina], n, p


def absorver_por_id(ids, edited_rows, por_id, absorver):
    """Aplica as edições do data_editor POR ID, nunca por posição. Pura.

    `ids` = os IDs das linhas na ordem da tabela CONGELADA que o editor
    recebeu; `edited_rows` = {posição: {coluna: valor}} do editor. Dono,
    17/12: a marca aparecia em linha que ninguém marcou — a posição do editor
    era aplicada à lista do momento, que já não era a mesma. Devolve True se
    algum `absorver` pediu para refazer a tabela."""
    refazer = False
    for pos, cols in (edited_rows or {}).items():
        try:
            i = ids[int(pos)]
        except (IndexError, ValueError, TypeError):
            continue
        l = por_id.get(i)
        if l is not None and absorver(l, cols or {}):
            refazer = True
    return refazer


def somar(linhas, novas):
    """As marcadas ficam, na MESMA ordem; as não marcadas dão lugar às novas.
    Ordem estável: a tabela não pode mudar de ordem com um clique, senão a
    edição cai na linha vizinha."""
    fica = [l for l in linhas if l["marcado"]]
    ja = {_id_linha(l) for l in fica}
    return fica + [n for n in novas if _id_linha(n) not in ja]


def quando(txt, fuso):
    """(datetime | None, erro). '' = agora."""
    t = str(txt or "").strip()
    if not t:
        return None, ""
    try:
        return datetime.strptime(t, FORMATO).replace(tzinfo=fuso), ""
    except ValueError:
        return None, f"«{t}» não é dd/mm/aaaa hh:mm"


def hora_real(pedido):
    """A hora em que o Fim de Expediente vai mesmo rodar: o próximo quarto de
    hora, a qualquer hora e dia (o cron 24 h de 17/12)."""
    t = pedido.replace(second=0, microsecond=0)
    if t < pedido:
        t += timedelta(minutes=1)
    if t.minute % CRON_PASSO:
        t += timedelta(minutes=CRON_PASSO - t.minute % CRON_PASSO)
    return t


def ler_modelo(linhas):
    """([{conta, item, acao, quando}], avisos) do modelo da tela."""
    linhas = list(linhas)
    if not linhas:
        return [], ["a planilha está vazia"]
    cab = [norm(c) for c in linhas[0]]
    faltam = [c for c in OBRIGATORIAS_MODELO if norm(c) not in cab]
    if faltam:
        return [], ["faltam as colunas: " + ", ".join(faltam)]
    ix = {_CHAVE_MODELO[c]: cab.index(norm(c)) for c in COLUNAS_MODELO if norm(c) in cab}
    fora, avisos = [], []
    for n, r in enumerate(linhas[1:], 2):
        r = list(r) + [None] * (len(cab) - len(r))
        item = _id(r[ix["item"]])
        if not item:
            continue
        conta = conta_da_linha(r[ix["plataforma"]], r[ix["conta"]])
        acao = ACOES.get(norm(r[ix["acao"]]))
        if not conta:
            avisos.append(f"linha {n}: «{r[ix['plataforma']]} {r[ix['conta']]}» não tem ação "
                          "no Studio — fica")
            continue
        if not acao:
            avisos.append(f"linha {n}: ação «{r[ix['acao']]}» — use Desativar, Reativar ou Excluir")
            continue
        d = r[ix["data"]] if "data" in ix else None
        h = r[ix["hora"]] if "hora" in ix else None
        q = ""
        if d:
            dd = d.strftime("%d/%m/%Y") if hasattr(d, "strftime") else str(d).strip()[:10]
            hh = h.strftime("%H:%M") if hasattr(h, "strftime") else (str(h).strip()[:5] if h else "00:00")
            q = f"{dd} {hh}"
        var = _id(r[ix["variacao"]]) if "variacao" in ix else ""
        if var and acao != "paused":
            avisos.append(f"linha {n}: «ID da variação» só vale para Desativar — a linha fica")
            continue
        fora.append({"conta": conta, "item": item, "acao": acao, "quando": q,
                     **({"variacao": var} if var else {})})
    return fora, avisos


def ler_arquivo(dados):
    """Bytes do .xlsx → (linhas do modelo, avisos). Aceita o modelo da tela
    e a consolidada com «Manter ativo? = N» (vira Desativar, agora)."""
    import planilha_xlsx
    wb = planilha_xlsx.abrir(dados)
    try:
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue
            cab = {norm(c) for c in rows[0]}
            if "acao" in cab:
                return ler_modelo(rows)
            if any(c.startswith("manter ativo") for c in cab):
                its, av = _pa.ler_linhas(rows)
                parc = sum(1 for i in its if i["decisao"] == "parcial")
                if parc:
                    av.append(f"{parc} anúncio(s) com variação N e S: o ML desativa o anúncio "
                              "inteiro, então NÃO entram")
                return ([{"conta": i["conta"], "item": i["item"], "acao": "paused", "quando": "",
                          "titulo": i.get("titulo", "")} for i in its if i["decisao"] == "pausar"],
                        av)
        return [], ["nenhuma aba tem «Ação» nem «Manter ativo? (S/N)»"]
    finally:
        wb.close()


def modelo_xlsx():
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Anúncios"
    ws.append(list(COLUNAS_MODELO))
    ws.append(["Mercado Livre", "ML1", "MLB1234567890", "", "Desativar", "20/12/2026", "19:00"])
    ws.append(["Shopee", "Shopee 1", "22912345678", "", "Reativar", "04/01/2027", "08:00"])
    ws.append(["Mercado Livre", "ML2", "MLB1234567891", "180012345678", "Desativar", "", ""])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def xlsx_da_operacao(linhas):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    # Variação, status de antes e estoque guardado (Triagem, 18/12): é o que
    # a reativação vai devolver — conferível antes de reativar.
    ws.append(["Operação", "Conta", "Nº do anúncio", "Variação", "Título", "Status antes",
               "Estoque guardado", "Desativado em", "Reativar em"])
    for r in linhas:
        ws.append([r.get("lote"), NOMES_CONTA.get(str(r.get("conta")), r.get("conta")),
                   str(r.get("item")), str(r.get("variacao") or ""), r.get("titulo"),
                   str(r.get("status_antes") or ""), str(r.get("estoque_antes") or ""),
                   r.get("pausado_em"), r.get("reativar_em")])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


# ── 📅 Reativação programada (dono, 21/12) ──────────────────────────────────
# SÓ o que o Studio VAI reativar — pela MESMA regra da rotina
# (`_pa.hora_de_reativar`): «já estava desativado / com estoque 0» nunca
# aparece. A memória tem linhas repetidas (a mesma variação duas vezes): a
# tela mostra UMA por (conta, nº, variação) e o cancelar pega TODAS.
COLUNAS_RP = ("Anúncio", "Plataforma", "Conta", "Título", "Variação", "Data", "Hora",
              "Estoque que volta")


def programadas(registros, fuso):
    """[registro + _hora + _linhas], uma por (conta, nº, variação), na ordem
    da memória. `_linhas`: TODAS as linhas pendentes daquela chave (as
    repetidas), para mudar a data ou cancelar sem sobrar uma. Pura."""
    import pausar_anuncios as _pa
    por = {}
    for r in _pa.pendentes(registros):
        k = (str(r.get("conta")), _txt_id(r.get("item")), _txt_id(r.get("variacao")))
        por.setdefault(k, []).append(r)
    fora = []
    for k, rs in por.items():
        horas = [(h, r) for r in rs for h in [_pa.hora_de_reativar(r, fuso)] if h is not None]
        if not horas:
            continue                     # pendente sem data: `sem_data`
        h, r = max(horas, key=lambda x: (x[0], x[1]["_linha"]))
        fora.append({**r, "item": k[1], "variacao": k[2], "_hora": h,
                     "_linhas": sorted(x["_linha"] for x in rs)})
    return fora


def sem_data(registros, fuso):
    """[registro + _linhas], uma por (conta, nº, variação): desativados pelo
    Studio, ainda fora do ar e SEM data — não voltam sozinhos (21/12: a
    operação da Shopee inteira estava assim). Pura."""
    import pausar_anuncios as _pa
    por = {}
    for r in _pa.pendentes(registros):
        k = (str(r.get("conta")), _txt_id(r.get("item")), _txt_id(r.get("variacao")))
        por.setdefault(k, []).append(r)
    return [{**rs[-1], "item": k[1], "variacao": k[2], "_linhas": sorted(x["_linha"] for x in rs)}
            for k, rs in por.items() if all(_pa.hora_de_reativar(x, fuso) is None for x in rs)]


def data_sugerida(prog, agora):
    """A data que o «Programar os sem data» já traz preenchida: a hora FUTURA
    em que mais anúncios programados voltam (empate: a mais cedo). É o
    «volta junto com o ML» da Triagem (21/12: a Shopee do fim de ano volta
    01/01/2027 15:00 com o ML) sem data escrita no código — a sugestão sai
    do que já está programado. Nada programado no futuro: None. Pura."""
    from collections import Counter
    c = Counter(r["_hora"] for r in prog if r.get("_hora") and r["_hora"] > agora)
    return min(c, key=lambda h: (-c[h], h)) if c else None


def nao_vao(registros):
    """{operação: nº de (conta, nº, variação)} que o dono subiu mas que o
    Studio NÃO mexeu porque já estavam inativos ou com estoque 0. Pura."""
    ks = {}
    for r in registros:
        res = str(r.get("resultado") or "")
        if str(r.get("status_antes") or "") or "já estava" not in res:
            continue
        ks.setdefault(str(r.get("lote") or ""), set()).add(
            (str(r.get("conta")), _txt_id(r.get("item")), _txt_id(r.get("variacao"))))
    return {op: len(v) for op, v in ks.items()}


def contagem_programada(prog, registros, sem=()):
    """[(operação, vão reativar, não vão, sem data)] — por operação, sem
    contar em dobro as linhas repetidas. Pura."""
    def por_op(rs):
        c = {}
        for r in rs:
            c[str(r.get("lote") or "")] = c.get(str(r.get("lote") or ""), 0) + 1
        return c
    vai, sd, nv = por_op(prog), por_op(sem), nao_vao(registros)
    return [(op, vai.get(op, 0), nv.get(op, 0), sd.get(op, 0))
            for op in dict.fromkeys(list(vai) + list(sd) + list(nv))]


def linhas_rp(prog):
    """As linhas do Excel da reativação programada (ID como texto). Pura."""
    return [[str(r.get("item")), "Mercado Livre" if str(r.get("conta")).startswith("ml") else "Shopee",
             NOMES_CONTA.get(str(r.get("conta")), str(r.get("conta"))), str(r.get("titulo") or ""),
             str(r.get("variacao") or ""), f"{r['_hora']:%d/%m/%Y}", f"{r['_hora']:%H:%M}", devolve(r)]
            for r in prog]


def xlsx_rp(linhas):
    import openpyxl
    from openpyxl.cell import WriteOnlyCell
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet("Reativação programada")
    ws.append(list(COLUNAS_RP))
    for r in linhas:
        cels = []
        for v in r:
            c = WriteOnlyCell(ws, value=v)
            if isinstance(v, str):
                c.data_type = "s"            # nº de anúncio é texto, nunca 2,29E+10
            cels.append(c)
        ws.append(cels)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def filtrar_rp(prog, ops, dias):
    """Recorte da tela por operação e por dia (dd/mm/aaaa); vazio = todos. Pura."""
    return [r for r in prog if (not ops or str(r.get("lote") or "") in ops)
            and (not dias or f"{r['_hora']:%d/%m/%Y}" in dias)]


# ── Baixar Excel dos anúncios (dono, 18/12) ──────────────────────────────────
# Do ÍNDICE em memória: o clique não vai à rede (a primeira vez depois de um
# deploy lê a aba, como a busca).
FILTROS_BX = ("Ativos", "Inativos", "Todos")
ROTULO_INATIVOS = ("Ativos = anúncio no ar e, se for variação, com estoque · Inativos = pausados, "
                   "inativos, fechados, UNLIST, em revisão, banidos e variação com estoque 0")
STATUS_ATIVO = {"Mercado Livre": "active", "Shopee": "NORMAL"}
# O status em português no Excel (dono, 18/12: «NORMAL» não se lia como
# status). Status que não está aqui sai como veio — nunca em branco.
STATUS_PT = {"active": "Ativo", "paused": "Inativo (pausado)", "inactive": "Inativo",
             "closed": "Encerrado", "under_review": "Em revisão",
             "NORMAL": "Ativo", "UNLIST": "Inativo (UNLIST)", "BANNED": "Banido",
             "REVIEWING": "Em revisão", "DELETED": "Excluído", "SELLER_DELETE": "Excluído",
             "SHOPEE_DELETE": "Excluído"}


def status_pt(v):
    t = str(v if v is not None else "").strip()
    return STATUS_PT.get(t, t)
COLUNAS_BX = ("Plataforma", "Conta", "ID do anúncio", "ID da variação", "Título", "Variação",
              "SKU", "Preço", "Estoque", "Estoque Full", "Status do anúncio", "Desativado pelo Studio")


def _txt_id(v):
    """ID lido da memória (UNFORMATTED: 22912345678 vem int, 5 vem 5.0?). Puro."""
    t = str(v if v is not None else "").strip()
    return t[:-2] if t.endswith(".0") and t[:-2].isdigit() else t


def desativados_pelo_studio(registros):
    """{(conta, item, variação): texto} do que o Studio desativou e ainda não
    reativou, pela memória `anuncios_pausados` (Triagem, 18/12). Variação ""
    = o anúncio inteiro. Pura."""
    import pausar_anuncios as _pa
    fora = {}
    for r in registros:
        quando = str(r.get("pausado_em") or "").strip()
        if not quando or _pa.reativado(r):      # cancelada continua desativada
            continue
        antes = str(r.get("status_antes") or "")
        if antes == _pa.ANTES_ESTOQUE:
            o = "variação zerada"
        elif antes in (_pa.ANTES_FLEX,) + tuple(_pa.RELIGA_FLEX):
            o = "Flex tirado"
        else:
            o = "anúncio desativado"
        lote = str(r.get("lote") or "").strip()
        fora[(str(r.get("conta") or ""), _txt_id(r.get("item")), _txt_id(r.get("variacao")))] = (
            f"{o} em {quando}" + (f" — {lote}" if lote else ""))
    return fora


def _estoque_zero(v):
    t = _numero_ou_texto(v)
    return isinstance(t, (int, float)) and t <= 0
_CONTA_DO_INDICE = {"ML1": "ml1", "ML2": "ml2", "ML3": "ml3", "ML4": "ml4",
                    "SHP1": "shp1", "SHP2": "shp2"}


def _numero_ou_texto(v):
    t = str(v if v is not None else "").strip()
    try:
        f = float(t)
    except ValueError:
        return t
    return int(f) if f.is_integer() else f


def eh_ativo(plataforma, status, variacao, estoque):
    """ATIVO (Triagem, 18/12) = anúncio no ar E, se a linha é variação,
    estoque > 0 (estoque em branco = não sei: fica). A regra do Excel e do
    filtro da Desativação — uma só (Forma 5). Pura."""
    return (str(status or "").strip() == STATUS_ATIVO.get(str(plataforma or ""))
            and not (str(variacao or "").strip() and _estoque_zero(estoque)))


def ativos_do_indice(indice):
    """{(conta, nº, variação): ativo} e {(conta, nº, ""): algum ativo} das
    linhas do índice — a linha da Desativação sem variação é o anúncio
    inteiro: ativo se ALGUMA linha dele no índice é ativa. Pura."""
    import indice_anuncios as _ix
    c = {n: i for i, n in enumerate(_ix.COLUNAS)}
    m = {}
    for r in indice:
        r = list(r) + [""] * (len(_ix.COLUNAS) - len(r))
        conta = _CONTA_DO_INDICE.get(str(r[c["Conta"]]))
        if not conta:
            continue
        item, var = str(r[c["ID do anúncio"]]).strip(), str(r[c["ID da variação"]]).strip()
        a = eh_ativo(r[c["Plataforma"]], r[c["Status"]], var, r[c["Estoque"]])
        if var:
            m[(conta, item, var)] = a
        m[(conta, item, "")] = m.get((conta, item, ""), False) or a
    return m


def ativo_da_linha(l, mapa):
    """True / False / None (não está no índice: não sei). Pura."""
    return mapa.get((l.get("conta") or "", str(l.get("item") or ""), str(l.get("variacao") or "")))


def filtrar_linhas(linhas, mapa, status, contas):
    """As linhas da tabela no filtro (Ativos | Inativos | Todos; contas =
    chaves ml1…shp2). «sem status» (fora do índice) só aparece em Todos.
    Filtrar não mexe na marca. Pura."""
    fora = []
    for l in linhas:
        if not l.get("conta"):
            if status == "Todos":            # conta sem ação no Studio: nenhum filtro de conta a pega
                fora.append(l)
            continue
        if l["conta"] not in contas:
            continue
        a = ativo_da_linha(l, mapa)
        if (status == "Ativos" and a is not True) or (status == "Inativos" and a is not False):
            continue
        fora.append(l)
    return fora


def marcar_so_ativos(linhas, mapa, contas):
    """Marca os ATIVOS das contas do filtro e desmarca TODO o resto (inativo,
    sem status, outras contas): nada escondido fica marcado. Muda as linhas
    no lugar; devolve quantas ficaram marcadas. Pura."""
    n = 0
    for l in linhas:
        l["marcado"] = (l.get("conta") or "") in contas and ativo_da_linha(l, mapa) is True
        n += l["marcado"]
    return n


def contagem_ativos(linhas, mapa, visiveis):
    """O que o contador diz: ativos marcados, inativos que NÃO entram,
    inativos marcados, sem status marcados e marcados fora do filtro. Pura."""
    vis = {id(l) for l in visiveis}
    k = {"ativos_marcados": 0, "inativos_fora": 0, "inativos_marcados": 0,
         "sem_status_marcados": 0, "marcados_fora_do_filtro": 0}
    for l in linhas:
        a = ativo_da_linha(l, mapa)
        if l["marcado"]:
            k["ativos_marcados" if a is True else "inativos_marcados" if a is False
              else "sem_status_marcados"] += 1
            k["marcados_fora_do_filtro"] += id(l) not in vis
        elif a is False:
            k["inativos_fora"] += 1
    return k


def linhas_para_baixar(indice, filtro, contas, desativados=None):
    """As linhas do índice (`indice_anuncios.COLUNAS`) no formato do Excel,
    na ordem do índice. `contas`: as chaves (ml1…shp2). `desativados`: o de
    `desativados_pelo_studio`. ATIVO (Triagem, 18/12) = anúncio no ar E, se
    a linha é variação, estoque > 0 (estoque em branco = não sei: fica). Pura."""
    import indice_anuncios as _ix
    c = {n: i for i, n in enumerate(_ix.COLUNAS)}
    des = desativados or {}
    fora = []
    for r in indice:
        r = list(r) + [""] * (len(_ix.COLUNAS) - len(r))
        conta = _CONTA_DO_INDICE.get(str(r[c["Conta"]]))
        if conta not in contas:
            continue
        var = str(r[c["ID da variação"]]).strip()
        ativo = eh_ativo(r[c["Plataforma"]], r[c["Status"]], var, r[c["Estoque"]])
        if (filtro == "Ativos" and not ativo) or (filtro == "Inativos" and ativo):
            continue
        fora.append([r[c["Plataforma"]],
                     NOMES_CONTA.get(_CONTA_DO_INDICE.get(str(r[c["Conta"]]), ""), r[c["Conta"]]),
                     str(r[c["ID do anúncio"]]), str(r[c["ID da variação"]]), r[c["Título"]],
                     r[c["Variação"]], r[c["SKU da plataforma"]],
                     _numero_ou_texto(r[c["Preço"]]), _numero_ou_texto(r[c["Estoque"]]),
                     "",                                   # Estoque Full: etapa 2
                     status_pt(r[c["Status"]]),
                     des.get((conta, str(r[c["ID do anúncio"]]), var))
                     or des.get((conta, str(r[c["ID do anúncio"]]), "")) or ""])
    return fora


def xlsx_dos_anuncios(linhas):
    """Bytes do .xlsx, em modo de escrita rápida (12 mil linhas ≈ 0,6 s).
    Texto é texto: título que começa com = + - @ não vira fórmula."""
    import openpyxl
    from openpyxl.cell import WriteOnlyCell
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet("Anúncios")
    ws.append(list(COLUNAS_BX))
    for r in linhas:
        cels = []
        for v in r:
            cel = WriteOnlyCell(ws, value=v)
            if isinstance(v, str):
                cel.data_type = "s"
            cels.append(cel)
        ws.append(cels)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def nome_do_arquivo(filtro, contas, base_txt, ano):
    """anuncios_ativos_ML1-Shopee-1_base-18-12-15h30.xlsx. Pura."""
    nomes = "todas" if len(contas) == len(NOMES_CONTA) else "-".join(
        NOMES_CONTA[c].replace(" ", "") for c in NOMES_CONTA if c in contas)
    quando = (base_txt or "sem-data").replace("/", "-").replace(" ", "_").replace(":", "h")
    return f"anuncios_{filtro.lower()}_{nomes}_base-{quando}-{ano}.xlsx"


def _ao_gerar_excel():
    import indice_anuncios as _ix
    import placar_core as _pc
    ss = st.session_state
    filtro = ss.get("anu_bx_filtro") or FILTROS_BX[0]
    contas = tuple(c for c in NOMES_CONTA if NOMES_CONTA[c] in (ss.get("anu_bx_contas") or []))
    if not contas:
        ss["anu_bx"] = {"erro": "marque ao menos uma conta"}
        return
    aviso = ""
    try:                               # uma leitura da memória por clique
        import pausar_anuncios as _pa
        des = desativados_pelo_studio(_pa.memoria())
    except Exception as e:
        des, aviso = {}, f"coluna «Desativado pelo Studio» vazia: não li a memória ({type(e).__name__})"
    try:
        ls = linhas_para_baixar(_ix.linhas(), filtro, contas, des)
    except Exception as e:
        ss["anu_bx"] = {"erro": f"não li o índice de anúncios: {type(e).__name__}"}
        return
    t = _ix.topo()
    base_txt = t[1] if t else ""
    ss["anu_bx"] = {"chave": (filtro, contas), "dados": xlsx_dos_anuncios(ls), "n": len(ls),
                    "base": base_txt, "aviso": aviso,
                    "nome": nome_do_arquivo(filtro, contas, base_txt, _pc.agora_br().year)}


def _baixar_excel():
    """O bloco do topo. Desenhar não custa nada: o arquivo só se monta no
    clique de «Baixar Excel», e fica na sessão até o filtro mudar."""
    ss = st.session_state
    c1, c2 = st.columns([2, 5])
    c1.radio("Baixar anúncios:", FILTROS_BX, key="anu_bx_filtro", horizontal=True,
             help=ROTULO_INATIVOS)
    c2.pills("Contas", list(NOMES_CONTA.values()), selection_mode="multi",
             default=list(NOMES_CONTA.values()), key="anu_bx_contas")
    st.caption(ROTULO_INATIVOS + " · «Estoque Full» chega na próxima etapa (vazio por enquanto).")
    b1, b2 = st.columns([1, 3])
    b1.button("⬇ Baixar Excel", key="anu_bx_gerar", on_click=_ao_gerar_excel)
    bx = ss.get("anu_bx")
    if not bx:
        return
    if bx.get("erro"):
        b2.warning(bx["erro"])
        return
    contas = tuple(c for c in NOMES_CONTA if NOMES_CONTA[c] in (ss.get("anu_bx_contas") or []))
    if bx["chave"] != (ss.get("anu_bx_filtro") or FILTROS_BX[0], contas):
        return                         # mudou o filtro: o arquivo pronto era de outro
    if bx.get("aviso"):
        st.caption("⚠️ " + bx["aviso"])
    b2.download_button(f"💾 Salvar o arquivo — {bx['n']} linha(s) · base de {bx['base'] or '—'}",
                       data=bx["dados"], file_name=bx["nome"], key="anu_bx_salvar",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       on_click="ignore", type="primary")


def separar(linhas, agora):
    """(agora, programadas, erros) das linhas MARCADAS com conta de ação."""
    ja, prog, erros = [], [], []
    for l in linhas:
        if not l["marcado"]:
            continue
        if not l["conta"]:
            erros.append((l["item"], f"{l['plataforma'] or l['conta_txt']}: sem ação no Studio"))
            continue
        q, e = quando(l["desativar_em"], agora.tzinfo)
        if e:
            erros.append((l["item"], e))
        elif q is None or q <= agora:
            ja.append(l)
        else:
            prog.append(l)
    return ja, prog, erros


# ── A base: o índice próprio (17/12) ─────────────────────────────────────────
# A consolidada não está no Controle MS, e o dono não quer manter planilha:
# a busca lê o índice montado pela API (`indice_anuncios`). A planilha
# consolidada continua aceita no «Ou subir planilha», como opção.
@st.cache_data(max_entries=2, show_spinner=False)
def _base_da_versao(_ver):
    import indice_anuncios as _ix
    return anuncios_da_base(list(_ix.COLUNAS), _ix.linhas())


@st.cache_resource(max_entries=2, show_spinner=False)
def _ativos_da_versao(_ver):
    import indice_anuncios as _ix
    return ativos_do_indice(_ix.linhas())


def _mapa_ativos():
    """{(conta, nº, variação): ativo} do índice EM MEMÓRIA — uma conta por
    versão do índice, nunca leitura de planilha ao desenhar (a tabela só
    existe depois de um clique que já leu o índice)."""
    import indice_anuncios as _ix
    if not _ix.versao():
        return {}
    return _ativos_da_versao(_ix.versao())


def _filtro_desativacao():
    """(status, contas) do filtro da tabela da Desativação."""
    ss = st.session_state
    return (ss.get("anu_f_status") or FILTROS_BX[0],
            tuple(c for c in NOMES_CONTA if NOMES_CONTA[c] in (ss.get("anu_f_contas") or [])))


def todos_do_indice(anuncios, linhas):
    """A tabela com TODOS os anúncios do índice (dono, 19/12: escolher o
    filtro já mostra, sem palavra-chave): os marcados ficam; as linhas novas
    entram DESMARCADAS. O filtro de status/conta recorta ao desenhar. Pura."""
    return somar(linhas, [linha_da_tela(a) for a in anuncios])


def _ao_filtrar():
    """Mudou o filtro (ou «Mostrar os anúncios do filtro»): só PEDE a carga,
    feita na passada logo antes da caixa de busca (que zera junto). O filtro
    fica FORA do fragmento (19/12, navegador real): dentro dele, o rerun da
    página inteira voltava o rádio ao valor antigo, e o filtro não filtrava."""
    st.session_state["anu_carregar"] = True


def _carregar_do_filtro():
    """A carga pedida: UMA vez por clique, na passada inteira e ANTES da
    caixa de busca (que zera) — 5 mil linhas montadas aqui, nunca a cada passada."""
    if not st.session_state.pop("anu_carregar", False):
        return
    anuncios, _aba, erro = _base()
    st.session_state["anu_aviso"] = erro
    st.session_state["anu_linhas"] = todos_do_indice(anuncios, st.session_state.get("anu_linhas") or [])
    st.session_state["anu_busca"] = ""              # a lista agora é a do filtro, não a da busca
    _versao()


def _ao_marcar_so_ativos():
    _st, contas = _filtro_desativacao()
    marcar_so_ativos(st.session_state.get("anu_linhas") or [], _mapa_ativos(), contas)
    _versao()


def _ao_desmarcar_todos():
    for l in st.session_state.get("anu_linhas") or []:
        l["marcado"] = False
    _versao()


def _base():
    """(anúncios, origem, erro). Só no CLIQUE: a primeira vez depois de um
    deploy lê a aba do índice (alguns segundos)."""
    import indice_anuncios as _ix
    try:
        _ix.linhas()
    except Exception as e:
        return [], "índice", f"não li o índice de anúncios: {type(e).__name__}"
    anuncios = _base_da_versao(_ix.versao())
    if not anuncios:
        _ix.em_fundo()
        return [], "índice", ("o índice de anúncios ainda está vazio — a primeira carga começou "
                              "(acompanhe no topo) e a busca funciona assim que ela terminar")
    return anuncios, "índice", ""


def _ao_atualizar():
    import indice_anuncios as _ix
    if not _ix.em_fundo(completa=True, intervalo_min=0, origem="botão Atualizar agora"):
        st.session_state["anu_aviso"] = "o índice já está sendo atualizado"


# ── Cliques ───────────────────────────────────────────────────────────────────
def _versao():
    st.session_state["anu_v"] = st.session_state.get("anu_v", 0) + 1


def _ao_buscar():
    if not str(st.session_state.get("anu_busca") or "").strip():
        st.session_state["anu_carregar"] = True    # sem palavra: todos do filtro
        return
    anuncios, aba, erro = _base()
    st.session_state["anu_aviso"] = erro
    achados = buscar(anuncios, st.session_state.get("anu_busca", ""))
    if not achados and not erro:
        st.session_state["anu_aviso"] = (f"nada achado no {aba} para "
                                         f"«{st.session_state.get('anu_busca', '')}»")
    st.session_state["anu_linhas"] = somar(st.session_state.get("anu_linhas") or [],
                                           [linha_da_tela(a) for a in achados])
    _versao()


def _ao_subir():
    arq = st.session_state.get("anu_arq")
    if arq is None:
        return
    try:
        its, avisos = ler_arquivo(arq.getvalue())
    except Exception as e:
        its, avisos = [], [f"não consegui abrir a planilha: {type(e).__name__}"]
    outras = [i for i in its if i["acao"] != "paused"]
    if outras:
        avisos.append(f"{len(outras)} linha(s) com Reativar/Excluir: use a sub-aba delas")
    try:
        por_chave = {(a["conta"], a["item"]): a for a in _base()[0]}
    except Exception:
        por_chave = {}
    novas = []
    for i in its:
        if i["acao"] != "paused":
            continue
        a = por_chave.get((i["conta"], i["item"])) or {
            "plataforma": "ML" if i["conta"].startswith("ml") else "Shopee", "conta": i["conta"],
            "item": i["item"], "titulo": i.get("titulo", "")}
        l = linha_da_tela(a, i["quando"])
        l["marcado"] = True
        l["variacao"] = i.get("variacao", "")
        novas.append(l)
    st.session_state["anu_linhas"] = somar(st.session_state.get("anu_linhas") or [], []) + [
        n for n in novas if _id_linha(n) not in
        {_id_linha(l) for l in st.session_state.get("anu_linhas") or [] if l["marcado"]}]
    st.session_state["anu_aviso"] = " · ".join(avisos)
    _versao()


def _ao_aplicar_todos():
    if st.session_state.get("anu_modo") == "Agora":
        q = ""
    else:
        d, h = st.session_state.get("anu_dia"), st.session_state.get("anu_hora")
        q = f"{d:%d/%m/%Y} {h:%H:%M}" if d and h else ""
    for l in st.session_state.get("anu_linhas") or []:
        if l["marcado"]:
            l["desativar_em"] = q
    _versao()


def _ao_limpar():
    st.session_state["anu_linhas"] = []
    _versao()


def _armar(qual):
    st.session_state["anu_armado"] = qual


def _desarmar():
    st.session_state.pop("anu_armado", None)


def _tokens(contas, status):
    """{conta: acesso}; conta sem acesso já vira erro no andamento."""
    tk = {}
    for c in contas:
        cred, erro = _pa.acesso(c)
        if erro:
            continue
        tk[c] = cred
    return tk


def _ao_desativar(qual, quem):
    import placar_core as _pc
    agora = _pc.agora_br()
    nome = str(st.session_state.get("anu_nome") or "").strip()
    d, h = st.session_state.get("anu_reat_dia"), st.session_state.get("anu_reat_hora")
    reativar_em = f"{d:%d/%m/%Y} {h:%H:%M}" if d and h else ""
    ja, prog, _erros = separar(st.session_state.get("anu_linhas") or [], agora)
    if qual == "teste":
        ja, prog = ja[:1], []
    if prog:
        try:
            _pa.anotar([_pa.linha_agendada(nome, l["conta"], {**l}, quem, reativar_em)
                        for l in prog])
            st.session_state["anu_aviso"] = f"{len(prog)} programado(s) gravado(s)."
        except Exception as e:
            st.session_state["anu_aviso"] = f"NÃO gravei os programados: {type(e).__name__}"
    por_conta = {}
    for l in ja:
        por_conta.setdefault(l["conta"], []).append({"item": l["item"], "titulo": l["titulo"],
                                                     "variacao": l.get("variacao", "")})
    tokens, conferir = {}, {}
    for c, its in por_conta.items():
        cred, erro = _pa.acesso(c)
        if erro:
            _pa.sem_acesso(c, its, erro)
            continue
        tokens[c] = cred
        conferir[c] = _pa.conferidor(c, cred)

    def _anota(conta):
        def f(res):
            _pa.anotar(linhas_para_memoria(nome, conta, res, quem, agora, reativar_em))
        return f
    for c, its in por_conta.items():
        if c in tokens:
            _pa.disparar({c: its}, tokens, "paused", _anota(c), conferir=conferir)
    st.session_state.pop("anu_armado", None)
    st.session_state["anu_disparou"] = True
    feitos = {_id_linha(l) for l in ja + prog}
    st.session_state["anu_linhas"] = [l for l in st.session_state.get("anu_linhas") or []
                                      if _id_linha(l) not in feitos]
    _versao()


def tabela_sem_mudar(ruins):
    """[(conta, (item, título, ok, motivo))] → linhas da tabela/Excel. Pura."""
    return [{"Conta": NOMES_CONTA.get(c, c), "Nº do anúncio": str(item),
             "Título": str(tit or ""), "Motivo": str(msg)} for c, (item, tit, _ok, msg) in ruins]


@st.cache_data(show_spinner=False, max_entries=5)
def _xlsx_sem_mudar(chave):
    import openpyxl
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet("Sem mudar")
    from openpyxl.cell import WriteOnlyCell
    ws.append(["Conta", "Nº do anúncio", "Título", "Motivo"])
    for d in tabela_sem_mudar([(c, r) for c, r in chave]):
        linha = []
        for v in d.values():                 # texto que começa com «=» fica TEXTO
            cel = WriteOnlyCell(ws, value=v)
            cel.data_type = "s"
            linha.append(cel)
        ws.append(linha)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def linhas_para_memoria(nome, conta, res, quem, agora, reativar_em):
    """O que a Desativação grava: o que mudou, e o Full que FICOU com Flex
    (18/12) — este para o «Tentar de novo», que sobrevive a um deploy."""
    return ([_pa.linha_da_memoria(nome, conta, it, quem, agora, reativar_em)
             for it, okk, _m in res if okk]
            + [_pa.linha_de_falha(nome, conta, it, quem, agora, reativar_em, m)
               for it, okk, m in res if not okk])


def _ao_ver_erros():
    """1º clique: lê a memória e mostra a LISTA do que vai ser refeito."""
    try:
        nome, its = _pa.erros_da_desativacao(_pa.memoria())
    except Exception as e:
        st.session_state["anu_aviso"] = f"não li a memória: {type(e).__name__}"
        return
    if not its:
        st.session_state["anu_aviso"] = "Nenhum erro para tentar de novo (os que não adianta repetir ficam de fora)."
        st.session_state.pop("anu_refazer", None)
        return
    st.session_state["anu_refazer"] = (nome, its)


def _ao_refazer():
    """2º clique (confirmado): refaz pela CONFERÊNCIA de novo — o status de
    agora decide se pausa, tira o Flex ou zera — e atualiza a MESMA linha."""
    import placar_core as _pc
    agora = _pc.agora_br()
    _nome, pend = st.session_state.pop("anu_refazer", ("", []))
    por_conta = {}
    for r in pend:
        por_conta.setdefault(str(r.get("conta")), []).append(r)
    tokens, conferir = {}, {}
    for c, its in por_conta.items():
        cred, erro = _pa.acesso(c)
        if erro:
            _pa.sem_acesso(c, its, erro)
            continue
        tokens[c] = cred
        conferir[c] = _pa.conferidor(c, cred)

    def _marca(res):
        _pa.marcar_pausados(marcas_do_refazer(res), agora)
    for c, its in por_conta.items():
        if c in tokens:
            _pa.disparar({c: its}, tokens, "paused", _marca, conferir=conferir)
    st.session_state["anu_aviso"] = f"Tentando de novo {len(pend)} anúncio(s)."
    st.session_state["anu_disparou"] = True


def marcas_do_refazer(res):
    """[(it, ok, motivo)] → as marcas da MESMA linha da memória. Pura."""
    fora = []
    for it, okk, m in res:
        if "_linha" not in it:
            continue
        if okk:
            fora.append((it["_linha"], it.get("status_antes", ""), "pausado" if it.get("acao") != "flex" else m,
                         it.get("estoque_antes", "")))
        else:
            st_ = (_pa.FLEX_PENDENTE if it.get("acao") == "flex"
                   else _pa.FULL_SEM_FLEX if str(m).startswith(_pa.NADA_FULL) else "")
            fora.append((it["_linha"], st_, m))
    return fora


def _ao_carregar_operacoes():
    try:
        anuncios, _o, _e = _base()
        st.session_state["anu_fotos"] = fotos_por_anuncio(anuncios)
    except Exception:
        st.session_state["anu_fotos"] = {}
    try:
        st.session_state["anu_mem"] = _pa.memoria()
        st.session_state.pop("anu_aviso_r", None)
        st.session_state.pop("anu_marc_r", None)
    except Exception as e:
        st.session_state["anu_aviso_r"] = f"não li a memória: {type(e).__name__}"
    try:
        import pouco_estoque as _pe
        st.session_state["anu_pe_estado"] = _pe.ler_estado()
    except Exception:
        st.session_state["anu_pe_estado"] = None      # sem os grupos, a Reativação trava
    _versao()


def _ao_reativar(linhas):
    """`linhas`: [(registro da memória, reativar_em txt)] marcadas."""
    import placar_core as _pc
    agora = _pc.agora_br()
    ja, prog = [], []
    for r, q in linhas:
        h, e = quando(q, agora.tzinfo)
        (prog if h and h > agora else ja).append((r, q))
    if prog:
        try:
            _pa.mudar_reativar_em([r["_linha"] for r, _q in prog], [q for _r, q in prog])
        except Exception as e:
            st.session_state["anu_aviso_r"] = f"NÃO reprogramei: {type(e).__name__}"
    por_conta = {}
    for r, _q in ja:
        por_conta.setdefault(str(r.get("conta")), []).append({**r, "item": str(r.get("item"))})
    tokens = {}
    for c, its in por_conta.items():
        cred, erro = _pa.acesso(c)
        if erro:
            _pa.sem_acesso(c, its, erro, "active")
        else:
            tokens[c] = cred

    def _marca(res):
        _pa.marcar_reativados([(it["_linha"], "reativado" if okk else m) for it, okk, m in res],
                              agora)
    _pa.disparar({c: v for c, v in por_conta.items() if c in tokens}, tokens, "active", _marca)
    st.session_state.pop("anu_mem", None)
    st.session_state.pop("anu_marc_r", None)
    st.session_state.pop("anu_armado_r", None)
    st.session_state["anu_disparou"] = True
    _versao()


def _chave_r(r):
    return (str(r.get("conta")), str(r.get("item")), str(r.get("variacao") or ""))


def _so_os_erros_r(todas, erros):
    """Marca SÓ os que deram erro (com a hora de agora) e mostra a lista."""
    esc = st.session_state.setdefault("anu_marc_r", {})
    com_erro = set(erros)
    for k in todas:
        esc[k] = (k in com_erro, "")
    st.session_state["anu_armado_r"] = True
    _versao()


def _armar_r():
    st.session_state["anu_armado_r"] = True


def _desarmar_r():
    st.session_state.pop("anu_armado_r", None)


def _ao_buscar_exc():
    anuncios, aba, erro = _base()
    achados = buscar(anuncios, st.session_state.get("anx_busca", ""))
    st.session_state["anx_aviso"] = erro or ("" if achados else
                                             f"nada achado no {aba} para "
                                             f"«{st.session_state.get('anx_busca', '')}»")
    st.session_state["anx_linhas"] = somar(st.session_state.get("anx_linhas") or [],
                                           [linha_da_tela(a) for a in achados])
    _versao()


def _ao_excluir_busca(qual, quem):
    """Confere no clique (poucos anúncios: vieram de uma busca) e dispara a
    exclusão de `excluir_anuncios_ml` — ML e Shopee, o mesmo registro."""
    import excluir_anuncios_ml as _exc
    import ml_api as _ml
    linhas = [l for l in st.session_state.get("anx_linhas") or [] if l["marcado"] and l["conta"]]
    if qual == "teste":
        linhas = linhas[:1]
    por_conta = {}
    for l in linhas:
        por_conta.setdefault(l["conta"], []).append({"item": l["item"], "titulo": l["titulo"]})
    tokens, avisos = {}, []
    for c, its in list(por_conta.items()):
        cred, erro = _pa.acesso(c)
        if erro:
            _exc.sem_token(c, its, erro)
            continue
        try:
            conf = (_exc.conferir_shopee(c, cred, its) if c.startswith("shp")
                    else _exc.conferir_conta(c, cred, _pa._uid(c), its, _ml.requisitar))
        except Exception as e:
            avisos.append(f"{NOMES_CONTA.get(c, c)}: a conferência caiu ({type(e).__name__})")
            continue
        por_conta[c] = conf["excluir"]
        tokens[c] = cred
        avisos += [f"{NOMES_CONTA.get(c, c)} · {i} — {m}" for i, m in conf["erros"]]
        avisos += [f"{NOMES_CONTA.get(c, c)} · {i['item']} — já estava excluído" for i in conf["ja"]]
    _exc.disparar({c: v for c, v in por_conta.items() if c in tokens}, tokens, quem=quem)
    st.session_state["anx_aviso"] = " · ".join(avisos[:30])
    feitos = {(l["conta"], l["item"]) for l in linhas}
    st.session_state["anx_linhas"] = [l for l in st.session_state.get("anx_linhas") or []
                                      if (l["conta"], l["item"]) not in feitos]
    st.session_state.pop("anx_armado", None)
    _versao()


def _armar_exc(qual):
    st.session_state["anx_armado"] = qual


def _desarmar_exc():
    st.session_state.pop("anx_armado", None)


# ── A tela ────────────────────────────────────────────────────────────────────
def ao_vivo(est_indice, andamento):
    """O andamento se redesenha de 2 em 2 s SÓ enquanto há lote do operador
    (desativar/reativar) ou a releitura COMPLETA do índice. A rápida da
    abertura da tela não conta: ela não pode redesenhar nada enquanto se
    marca (dono, 17/12 — 125 mensagens com a tela parada). Pura."""
    return (any(v.get("rodando") for v in andamento.values())
            or (bool(est_indice.get("rodando")) and est_indice.get("modo") == "completa"))


def _andamento(vivo=False):
    """Chamado sempre no mesmo lugar (`pagina`), por `st.fragment` com
    run_every só quando `vivo`: parado, nenhum pulso. Quando o lote que o
    fez vivo termina, UMA passada da página tira o pulso."""
    import indice_anuncios as _ix
    t, e = _ix.topo(), _ix.estado()
    txt = (f"Base atualizada em **{t[1] or '—'}** · **{t[0]}** anúncios" if t
           else "Carregando o índice de anúncios…")
    if e["rodando"]:
        fases = [f"{NOMES_CONTA.get(c, c)} {v.get('fase', '')}"
                 + (f" {v.get('feitos', 0)}/{v.get('total', 0)}" if v.get("total") else "")
                 for c, v in e["contas"].items() if v.get("fase") != "pronta"]
        txt += f" · atualizando ({e['modo']}): " + (", ".join(fases[-1:]) or "começando")
    elif e["novos"]:
        txt += f" · **+{e['novos']} anúncios novos** — clique 🔎 Buscar de novo para incluí-los"
    if e["rodando"] and e["modo"] != "completa":
        txt = txt.split(" · atualizando")[0] + " · atualizando em segundo plano — os novos entram na próxima busca"
    st.caption(txt)
    for c, v in e["contas"].items():
        if v.get("erro"):
            st.caption(f"⚠️ índice {NOMES_CONTA.get(c, c)}: {v['erro']}")
    a = _pa.andamento()
    for c in sorted(a):
        v = a[c]
        bons = sum(1 for r in v["resultados"] if r[2])
        verbo = "desativados" if v["acao"] == "paused" else "reativados"
        extra = f" · aguardando o ML ({v['esperando']:.0f} s)" if v.get("esperando") else ""
        st.progress(v["feitos"] / max(v["total"], 1),
                    text=f"{NOMES_CONTA.get(c, c)}: {v['feitos']} de {v['total']} · {bons} {verbo}"
                         + extra + (" · rodando" if v["rodando"] else " · terminou"))
    ruins = [(c, r) for c in sorted(a) for r in a[c]["resultados"] if not r[2]]
    if ruins:
        # TODAS (18/12: o lote teve 406 e a tela cortava em 300, sem dizer).
        with st.expander(f"⚠️ {len(ruins)} sem mudar", expanded=len(ruins) <= 10):
            import pandas as pd
            st.dataframe(pd.DataFrame(tabela_sem_mudar(ruins)), hide_index=True,
                         height=min(35 * len(ruins) + 40, 480))
            if not vivo:
                st.download_button("⬇ Baixar a lista sem mudar (Excel)", key="anu_sem_mudar_xlsx",
                                   data=_xlsx_sem_mudar(tuple((c, tuple(r)) for c, r in ruins)),
                                   file_name="sem_mudar.xlsx", on_click="ignore")
    if vivo and not ao_vivo(e, a):
        st.rerun(scope="app")              # terminou: a página volta sem pulso


# ── REGRA NOVA NA OPERAÇÃO JÁ FEITA (dono, 18/12, Processo #) ───────────────
# Na operação «Shopee desativação fim de ano 2026», em 437 anúncios o dono
# pediu TODAS as variações: o anúncio ficou «ativo com estoque 0». A regra
# nova (pausar_anuncios.conferir_shopee) faz UNLIST do anúncio inteiro; este
# bloco a aplica às linhas que JÁ estão na memória, sem planilha nova. O
# estoque guardado de cada variação fica (a reativação o devolve).
def regra_nova(mem, indice):
    """{operação: (inteiros, fora)} — `inteiros`: [(conta, item, título,
    [registros com _linha])] em que TODAS as variações do anúncio (pelo
    índice) foram pedidas e nenhuma linha dele mudou ainda; `fora`: as
    variações COM estoque que o dono NÃO pediu, de anúncios só com
    variações na operação. Pura."""
    import indice_anuncios as _ix
    grupos = {}
    for i, r in enumerate(mem, 2):
        conta = str(r.get("conta") or "")
        var = _txt_id(r.get("variacao"))
        if not conta.startswith("shp") or not var or str(r.get("reativado_em") or "").strip():
            # reativada OU com a reativação cancelada: o dono já decidiu o destino dela
            continue
        if str(r.get("resultado") or "").startswith("sem acesso"):
            continue        # nunca chegou à Shopee (o cron sem chave, 18/12): nada guardado nela
        grupos.setdefault((str(r.get("lote") or ""), conta, _txt_id(r.get("item"))), []).append(
            {**r, "_linha": i, "item": _txt_id(r.get("item")), "variacao": var})
    por_item = {}
    for l in indice:
        if str(l[1]).startswith("SHP") and str(l[3]).strip():
            por_item.setdefault((str(l[1]), str(l[2])), []).append(l)
    fora = {}
    for (op, conta, item), rs in grupos.items():
        do_ix = por_item.get((_ix.NOME[conta], item)) or []
        pedidas = {r["variacao"] for r in rs}
        # Intacto = nenhuma linha saiu do ar por outro caminho. Variação já
        # ZERADA entra (a rotina confirma as zeradas a cada 15 min, e isso não
        # pode tirar o anúncio da regra); o estoque guardado dela fica.
        intactas = all(str(r.get("status_antes") or "") in ("", _pa.ANTES_ESTOQUE) for r in rs)
        o = fora.setdefault(op, ([], []))
        if do_ix and {str(l[3]) for l in do_ix} <= pedidas:
            if intactas:
                o[0].append((conta, item, str(rs[0].get("titulo") or do_ix[0][4]), rs))
            continue
        for l in do_ix:
            try:
                q = int(float(l[8]))
            except (TypeError, ValueError):
                q = 0
            if str(l[3]) not in pedidas and q > 0:
                o[1].append((conta, item, str(l[4]), str(l[3]), str(l[5]), q, str(l[12])))
    return {op: v for op, v in fora.items() if v[0] or v[1]}


def xlsx_fora_da_lista(fora):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Vendendo fora da lista"
    ws.append(["Conta", "Nº do anúncio", "Título", "ID da variação", "Variação", "Estoque (índice)",
               "Lido em"])
    for conta, item, tit, vid, vnome, q, lido in fora:
        ws.append([NOMES_CONTA.get(conta, conta), item, tit, vid, vnome, q, lido])
    for row in ws.iter_rows(min_row=2):
        for c in (row[1], row[3]):
            c.data_type = "s"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _ao_regra_ver():
    import indice_anuncios as _ix
    try:
        r = regra_nova(_pa.memoria(), _ix.linhas())
    except Exception as e:
        st.session_state["anu_aviso"] = f"não li a memória/índice: {type(e).__name__}"
        return
    st.session_state["anu_regra"] = {op: (ints, fora, xlsx_fora_da_lista(fora)) for op, (ints, fora) in r.items()}


def _ao_regra_aplicar(op, teste):
    import placar_core as _pc
    agora = _pc.agora_br()
    ints = (st.session_state.get("anu_regra") or {}).get(op, ([],))[0]
    ints = ints[:1] if teste else ints
    por_conta = {}
    for conta, _item, _t, rs in ints:
        por_conta.setdefault(conta, []).extend(rs)
    tokens, conferir = {}, {}
    for c, its in por_conta.items():
        cred, erro = _pa.acesso(c)
        if erro:
            _pa.sem_acesso(c, its, erro)
            continue
        tokens[c] = cred
        conferir[c] = _pa.conferidor(c, cred)

    antes = {r["_linha"]: str(r.get("status_antes") or "") for rs in por_conta.values() for r in rs}

    def _marca(res):
        # A falha NUNCA apaga uma zerada (a reativação perderia o estoque):
        # só a linha que ainda era falha recebe o motivo novo.
        _pa.marcar_pausados(marcas_da_regra(marcas_do_refazer(res), antes), agora)
    for c, its in por_conta.items():
        if c in tokens:
            _pa.disparar({c: its}, tokens, "paused", _marca, conferir=conferir)
    st.session_state.pop("anu_regra", None)
    st.session_state["anu_aviso"] = (f"Regra nova: {len(ints)} anúncio(s) inteiro(s) indo para UNLIST"
                                     + (" (teste com 1)" if teste else "") + ".")
    st.session_state["anu_disparou"] = True


def marcas_da_regra(marcas, antes):
    """As marcas que valem: o que deu certo (4 campos) sempre; a falha só na
    linha que já era falha (status_antes vazio). Pura."""
    return [m for m in marcas if len(m) > 3 or not antes.get(m[0])]


def _regra_nova_bloco():
    reg = st.session_state.get("anu_regra")
    if reg is None:
        st.button("🧩 Regra nova: anúncio inteiro quando TODAS as variações foram pedidas",
                  key="anu_regra_ver", on_click=_ao_regra_ver,
                  help="Lê a memória e o índice e lista, por operação, os anúncios em que todas as "
                       "variações foram pedidas (viram UNLIST) e as variações vendendo fora da lista")
        return
    if not reg:
        st.info("Nenhuma operação com anúncio de variações pedidas por inteiro.")
        st.button("Fechar", key="anu_regra_fechar", on_click=lambda: st.session_state.pop("anu_regra", None))
        return
    rot = {f"{op or '(sem nome)'} · {len(v[0])} inteiro(s) · {len(v[1])} variação(ões) fora da lista": op
           for op, v in reg.items()}
    op = rot[st.selectbox("Operação", list(rot), key="anu_regra_op")]
    ints, fora, xl = reg[op]
    import pandas as pd
    if ints:
        st.warning(f"Aplicar a regra nova: **{len(ints)}** anúncio(s) saem do ar INTEIROS (UNLIST). "
                   "O estoque guardado de cada variação fica para a reativação. Confira a lista:")
        st.dataframe(pd.DataFrame([{"Conta": NOMES_CONTA.get(c, c), "Nº do anúncio": i, "Título": t,
                                    "Variações": len(rs),
                                    "Estoque guardado": sum(int(float(r.get("estoque_antes") or 0)) for r in rs)}
                                   for c, i, t, rs in ints]),
                     hide_index=True, height=min(35 * len(ints) + 40, 400))
        b1, b2 = st.columns(2)
        b1.button("🧪 Testar com 1", key="anu_regra_teste", on_click=_ao_regra_aplicar, args=(op, True))
        b2.button(f"✅ Aplicar aos {len(ints)}", key="anu_regra_sim", type="primary",
                  on_click=_ao_regra_aplicar, args=(op, False))
    if fora:
        st.download_button(f"⬇ Anúncios com variação vendendo fora da lista ({len(fora)} variações)",
                           data=xl, file_name="variacoes_fora_da_lista.xlsx", key="anu_regra_xlsx",
                           on_click="ignore",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.button("Fechar", key="anu_regra_fechar", on_click=lambda: st.session_state.pop("anu_regra", None))


def _refazer_desativacao():
    """«Tentar de novo os que deram erro»: lista primeiro, confirma depois."""
    ref = st.session_state.get("anu_refazer")
    if not ref:
        st.button("🔁 Tentar de novo os que deram erro", key="anu_refazer_ver", on_click=_ao_ver_erros,
                  help="lê a memória: as falhas da última operação que adianta repetir "
                       "(409, 429, Flex, variação, Shopee…). under_review, closed e já desativado ficam de fora")
        return
    nome, its = ref
    st.warning(f"Tentar de novo **{len(its)}** anúncio(s) da operação «{nome or '(sem nome)'}»? Confira a lista:")
    import pandas as pd
    st.dataframe(pd.DataFrame([{"Conta": NOMES_CONTA.get(str(r.get("conta")), r.get("conta")),
                                "Nº do anúncio": str(r.get("item")), "Variação": str(r.get("variacao") or ""),
                                "Título": str(r.get("titulo") or ""), "Erro de antes": str(r.get("resultado") or "")}
                               for r in its]), hide_index=True, height=min(35 * len(its) + 40, 400))
    b1, b2 = st.columns(2)
    b1.button(f"✅ Tentar de novo os {len(its)}", key="anu_refazer_sim", type="primary", on_click=_ao_refazer)
    b2.button("Cancelar", key="anu_refazer_nao", on_click=lambda: st.session_state.pop("anu_refazer", None))


def _desativacao(usuario_logado):
    _carregar_do_filtro()
    _refazer_desativacao()
    _regra_nova_bloco()
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    c1.text_input("Buscar no Studio", key="anu_busca",
                  placeholder="título, palavra-chave, SKU, nº do anúncio ou código do produto")
    c2.button("🔎 Buscar", key="anu_buscar", on_click=_ao_buscar)
    c3, c4 = st.columns([3, 1], vertical_alignment="center")
    c3.file_uploader("Ou subir planilha (.xlsx)", type=["xlsx"], key="anu_arq",
                     on_change=_ao_subir)
    c4.download_button("⬇ Baixar modelo", data=_modelo(), file_name="modelo_anuncios.xlsx",
                       key="anu_modelo")
    with st.container():
        if st.session_state.get("anu_aviso"):
            st.warning(st.session_state["anu_aviso"])
    f1, f2 = st.columns([2, 5])
    f1.radio("Mostrar", FILTROS_BX, key="anu_f_status", horizontal=True, help=ROTULO_INATIVOS,
             on_change=_ao_filtrar)
    f2.pills("Contas da tabela", list(NOMES_CONTA.values()), selection_mode="multi",
             default=list(NOMES_CONTA.values()), key="anu_f_contas", on_change=_ao_filtrar)
    if not st.session_state.get("anu_linhas"):
        st.button("📋 Mostrar os anúncios do filtro", key="anu_f_mostrar", on_click=_ao_filtrar,
                  help="Todos os anúncios do índice nas contas escolhidas, sem palavra-chave "
                       "(a busca acima estreita depois)")
    _sel_desativacao(usuario_logado)


def _id_linha(l):
    """(conta, nº, variação): duas variações do mesmo anúncio são duas linhas."""
    return (l["conta"] or l.get("conta_txt", ""), l["item"], str(l.get("variacao") or ""))


def devolve(r):
    """O que a Reativação faz com a linha da memória. Pura."""
    antes = str(r.get("status_antes") or "")
    if antes == _pa.ANTES_ESTOQUE:
        return f"Volta a {r.get('estoque_antes')} na variação {r.get('variacao')}"
    if antes in _pa.RELIGA_FLEX:
        return "Religar o Flex (Full) — se houver estoque físico"
    return "Reativar o anúncio"


def aviso_da_memoria(r):
    t = str(r.get("resultado") or "")
    return t if t.startswith(_pa.ESTOQUE_VOLTOU) else ""


def acao_prevista(l):
    """O que a Desativação vai fazer NESTA linha — escrito antes de confirmar.
    Pura. O Full só se sabe ao conferir no ML: aqui ele fica dito como regra."""
    var = str(l.get("variacao") or "")
    if var:
        return f"Zerar a variação {var} (guarda o estoque para reativar)"
    if str(l.get("conta") or "").startswith("shp"):
        return "Pausar · se for Shopee Full: não mexido"
    return ("Pausar · se for Full: não mexido — tirar Flex ainda não disponível"
            if not _pa.FLEX_DISPONIVEL else "Pausar · se for Full: tirar o Flex")


def _absorver_desativar(l, cols):
    if "☐" in cols:
        l["marcado"] = bool(cols["☐"])
    if "Desativar em" in cols:
        novo = str(cols["Desativar em"] or "").strip()
        if novo != l["desativar_em"]:
            l["desativar_em"] = novo
            return True                    # «Executa em» depende dele
    return False


@st.fragment
def _sel_desativacao(usuario_logado):
    """Tabela, contador e botões num fragmento SEM run_every: marcar redesenha
    só isto — não a página (a tela não sobe, o clique não se perde)."""
    import pandas as pd
    import placar_core as _pc
    if st.session_state.pop("anu_disparou", False):
        st.rerun(scope="app")              # começou um lote: o andamento passa a acompanhar
    agora = _pc.agora_br()
    import indice_anuncios as _ix
    todas = st.session_state.get("anu_linhas") or []
    if not todas:
        return
    mapa = _mapa_ativos()
    t = _ix.topo()
    st.caption(f"Ativo / inativo pelo índice — base atualizada em **{(t[1] if t else '') or '—'}**. "
               "Mudou na Central depois disso? Só entra no 🔄 Atualizar agora (ou na rotina de 3 h).")
    fs, fc = _filtro_desativacao()
    vis = filtrar_linhas(todas, mapa, fs, fc)
    sig = f"{fs}_{'-'.join(fc)}"
    if vis:
        linhas, pag = _pagina(vis, f"anu_pag_{sig}")
        _editor_por_id(
            "anu_ed_cong", f"anu_ed_{st.session_state.get('anu_v', 0)}_{sig}_{pag}", linhas, _id_linha,
            lambda ls: pd.DataFrame([{
                "☐": l["marcado"], "Foto": l.get("foto") or "", "Plataforma": l["plataforma"],
                "Conta": NOMES_CONTA.get(l["conta"], f"{l['conta_txt']} (sem ação)"),
                "Nº do anúncio": l["item"], "Variação": str(l.get("variacao") or ""),
                "Título": l["titulo"], "SKU": l["sku"], "Código": l["codigo"], "Status": l["status"],
                "Ativo": {True: "sim", False: "não"}.get(ativo_da_linha(l, mapa), "sem status"),
                "Desativar em": l["desativar_em"],
                "Executa em": _executa(l["desativar_em"], agora)} for l in ls]),
            ("☐", "Desativar em"),
            {"Desativar em": st.column_config.TextColumn(
                help="vazio = agora · dd/mm/aaaa hh:mm = programar")},
            _absorver_desativar)
    else:
        st.info(f"Nenhum anúncio da lista em «{fs}» nas contas escolhidas.")
    linhas = todas
    ja, prog, erros = separar(linhas, agora)
    st.markdown(f"**{len(ja) + len(prog)} marcados** · {len(ja)} agora · {len(prog)} programados")
    k = contagem_ativos(todas, mapa, vis)
    st.caption(f"{k['ativos_marcados']} ativos marcados · {k['inativos_fora']} já inativos (não entram)")
    if k["inativos_marcados"]:
        st.caption(f"⚠️ {k['inativos_marcados']} inativo(s) marcado(s): o Studio vai responder "
                   "«já estava desativado» — «☑ Marcar só os ativos» os tira")
    if k["sem_status_marcados"]:
        st.caption(f"⚠️ {k['sem_status_marcados']} marcado(s) sem status no índice (anúncio novo? "
                   "🔄 Atualizar agora)")
    if k["marcados_fora_do_filtro"]:
        st.caption(f"⚠️ {k['marcados_fora_do_filtro']} marcado(s) fora do filtro — entram na operação")
    m1, m2 = st.columns(2)
    m1.button("☑ Marcar só os ativos", key="anu_so_ativos", on_click=_ao_marcar_so_ativos,
              help="Marca os ativos das contas escolhidas, em TODAS as páginas, e desmarca o resto")
    m2.button("☐ Desmarcar todos", key="anu_desmarcar", on_click=_ao_desmarcar_todos)
    for item, e in erros:
        st.caption(f"⚠️ {item}: {e} — não entra")
    a1, a2, a3, a4, a5 = st.columns([2, 2, 2, 1, 1], vertical_alignment="bottom")
    a1.radio("Aplicar a todos os marcados", ("Agora", "Programar"), key="anu_modo",
             horizontal=True)
    a2.date_input("Data", key="anu_dia", format="DD/MM/YYYY", value=None)
    a3.time_input("Hora (Brasília)", key="anu_hora", step=900, value=None)
    a4.button("Aplicar", key="anu_aplicar", on_click=_ao_aplicar_todos)
    a5.button("Limpar", key="anu_limpar", on_click=_ao_limpar)
    st.text_input("Nome da operação (obrigatório)", key="anu_nome",
                  placeholder="ex.: Férias dos fornecedores dez/26")
    r1, r2 = st.columns(2)
    r1.date_input("Reativação programada (opcional): data", key="anu_reat_dia",
                  format="DD/MM/YYYY", value=None)
    r2.time_input("Hora", key="anu_reat_hora", step=900, value=None)
    rd, rh = st.session_state.get("anu_reat_dia"), st.session_state.get("anu_reat_hora")
    if rd and rh:
        h = datetime.combine(rd, rh).replace(tzinfo=agora.tzinfo)
        st.caption(f"Reativa às **{hora_real(h):%d/%m %H:%M}** (o Fim de Expediente roda de 15 "
                   "em 15 min, 24 h, todos os dias)")
    nome = str(st.session_state.get("anu_nome") or "").strip()
    n = len(ja) + len(prog)
    if not n:
        return
    if not nome:
        st.info("Dê um nome à operação para liberar os botões — é por ele que se reativa.")
        return
    if any(l["conta"].startswith("shp") for l in ja + prog):
        st.info("Shopee: item em PROMOÇÃO pode ser recusado (as duas lojas têm promoção geral "
                "até 30/04). A resposta aparece por anúncio.")
    armado = st.session_state.get("anu_armado")
    if armado:
        m = 1 if armado == "teste" else n
        st.warning(f"Confirma? Desativa **{m}** anúncio(s)"
                   + (f" agora e programa {len(prog)}" if armado != "teste" and prog else "")
                   + f" na operação «{nome}». Confira a lista:")
        _conferir_lista(ja[:1] if armado == "teste" else ja + prog, desativar=True)
        b1, b2 = st.columns(2)
        b1.button("✅ Confirmar", key="anu_sim", type="primary", on_click=_ao_desativar,
                  args=(armado, str(usuario_logado or "")))
        b2.button("Cancelar", key="anu_nao", on_click=_desarmar)
        return
    b1, b2 = st.columns(2)
    if ja:
        b1.button("🧪 Testar com 1", key="anu_teste", on_click=_armar, args=("teste",))
    b2.button(f"⏸ Desativar os {n}", key="anu_todos", type="primary", on_click=_armar,
              args=("todos",))


ALTURA_FOTO = 48             # px da linha; a miniatura ocupa a altura dela
POR_PAGINA = 50
_COL_FOTO = st.column_config.ImageColumn("Foto", width="small",
                                         help="capa do anúncio (o navegador carrega a URL)")


def _editor_por_id(slot, chave, linhas, id_de, montar, editaveis, config, absorver):
    """O data_editor de marcar, com a seleção POR ID (dono, 17/12).

    A tabela que o editor recebe fica CONGELADA em `slot` enquanto a chave
    (busca/versão/página) não muda: mesmos dados = o navegador não remonta a
    grade (a lista não salta para o topo) e a posição do editor aponta sempre
    a mesma linha. As edições entram nas linhas ANTES de desenhar — o
    contador logo abaixo já sai certo na mesma passada."""
    cong = st.session_state.get(slot)
    por_id = {id_de(l): l for l in linhas}
    if cong and cong[0] == chave:
        rev = cong[3]
        if absorver_por_id(cong[2], (st.session_state.get(f"{chave}_{rev}") or {})
                           .get("edited_rows"), por_id, absorver):
            cong = None                     # texto mudou: refaz com o valor novo
            rev += 1
    else:
        rev = 0
        cong = None
    if cong is None:
        cong = (chave, montar(linhas), [id_de(l) for l in linhas], rev)
        st.session_state[slot] = cong
    df = cong[1]
    st.data_editor(df, key=f"{chave}_{cong[3]}", hide_index=True, row_height=ALTURA_FOTO,
                   height=ALTURA_FOTO * len(df) + 40,       # sem rolagem própria: só a da página
                   disabled=[c for c in df.columns if c not in editaveis],
                   column_config={"Foto": _COL_FOTO, **config})


def _conferir_lista(linhas, desativar=False):
    """A LISTA do que vai ser mexido, antes de confirmar (dono, 17/12)."""
    import pandas as pd
    st.dataframe(pd.DataFrame([{"Foto": l.get("foto") or "", "Conta": NOMES_CONTA.get(l["conta"], l["conta"]),
                                "Nº do anúncio": l["item"],
                                **({"Variação": str(l.get("variacao") or "")}
                                   if desativar or any(x.get("variacao") for x in linhas) else {}),
                                **({"Ação": acao_prevista(l)} if desativar
                                   else {"Ação": l["acao_txt"]} if "acao_txt" in l else {}),
                                "Título": l.get("titulo", "")}
                               for l in linhas]),
                 hide_index=True, row_height=ALTURA_FOTO, column_config={"Foto": _COL_FOTO},
                 height=min(ALTURA_FOTO * len(linhas) + 40, 640))


def _pagina(linhas, chave):
    """A página da tabela. Mais de POR_PAGINA: escolher a página (as marcas
    das outras ficam guardadas nas linhas). Devolve (linhas da página, nº)."""
    if len(linhas) <= POR_PAGINA:
        return linhas, 1
    n = -(-len(linhas) // POR_PAGINA)
    p = st.selectbox(f"Página ({len(linhas)} anúncios, {POR_PAGINA} por página)",
                     list(range(1, n + 1)), key=chave)
    pg, _n, p = fatia(linhas, p, POR_PAGINA)
    return pg, p


def _executa(txt, agora):
    q, e = quando(txt, agora.tzinfo)
    if e:
        return "data inválida"
    if q is None or q <= agora:
        return "agora"
    return f"{hora_real(q):%d/%m %H:%M}"


@st.cache_data(show_spinner=False)
def _modelo():
    return modelo_xlsx()


@st.cache_data(show_spinner=False, max_entries=20)
def _xlsx_op(chave):
    return xlsx_da_operacao([dict(r) for r in chave])


def _rp_calc(mem, fuso):
    """`programadas` e a contagem UMA vez por memória carregada — não a cada
    marca (12 mil linhas com strptime a cada clique)."""
    c = st.session_state.get("anu_rp_calc")
    if not c or c[0] != id(mem):
        prog, sem = programadas(mem, fuso), sem_data(mem, fuso)
        c = (id(mem), prog, contagem_programada(prog, mem, sem), sem)
        st.session_state["anu_rp_calc"] = c
    return c[1], c[2], c[3]


def _rp_marcados(prog):
    m = st.session_state.get("anu_rp_marc") or {}
    return [r for r in prog if m.get(_chave_r(r))]


def _ao_rp_armar(qual, op=""):
    """Arma a confirmação com a data CONGELADA no clique: na passada da
    confirmação os campos de data não se desenham, e o Streamlit apaga o
    valor de widget que não se desenhou — o «Confirmar» leria vazio."""
    d, h = st.session_state.get("anu_rp_dia"), st.session_state.get("anu_rp_hora")
    st.session_state["anu_rp_armado"] = (qual, op, f"{d:%d/%m/%Y} {h:%H:%M}" if d and h else "")


def _ao_rp_gerar_xlsx(vis):
    st.session_state["anu_rp_xlsx"] = {"dados": xlsx_rp(linhas_rp(vis)), "n": len(vis),
                                       "chave": tuple(_chave_r(r) for r in vis)}


def _ao_rp_confirmar(alvo, qual, quem):
    """Grava (uma escrita) e RELÊ a memória: a tela passa a mostrar o que a
    rotina das 15 min vai ler na próxima rodada."""
    import placar_core as _pc
    agora = _pc.agora_br()
    linhas = sorted({l for r in alvo for l in r["_linhas"]})
    ss = st.session_state
    try:
        if qual == "data":
            q = (ss.get("anu_rp_armado") or ("", "", ""))[2]
            if quando(q, agora.tzinfo)[0] is None or quando(q, agora.tzinfo)[0] <= agora:
                raise ValueError("data vazia ou no passado")   # NUNCA «vazio = agora»
            _pa.mudar_reativar_em(linhas, [q] * len(linhas))
            ss["anu_rp_aviso"] = f"✅ {len(alvo)} programado(s) para {q}."
        else:
            _pa.cancelar_reativacao(linhas, agora, quem)
            ss["anu_rp_aviso"] = (f"✅ Reativação cancelada: {len(alvo)} anúncio(s)/variação(ões) "
                                  "ficam desativados — a rotina não os pega mais.")
    except Exception as e:
        ss["anu_rp_aviso"] = f"NÃO gravei: {type(e).__name__} — nada mudou"
    try:
        ss["anu_mem"] = _pa.memoria()
    except Exception as e:
        ss["anu_rp_aviso"] += f" (não reli a memória: {type(e).__name__})"
    for k in ("anu_rp_armado", "anu_rp_marc", "anu_rp_xlsx", "anu_marc_r"):
        ss.pop(k, None)
    ss["anu_rp_aberto"] = True
    _versao()


def _rp_data_nova(agora):
    """A data dos campos «Nova data / Hora» — só se for FUTURA."""
    d, h = st.session_state.get("anu_rp_dia"), st.session_state.get("anu_rp_hora")
    nova = datetime.combine(d, h).replace(tzinfo=agora.tzinfo) if d and h else None
    return nova if nova and nova > agora else None


def _rp_sem_data(sem, agora, prog=()):
    """Os desativados SEM data: não voltam sozinhos. Programar a operação
    inteira de uma vez, com lista de confirmação (nada muda sem o clique).
    Os campos nascem com a `data_sugerida` — escrita ANTES dos widgets e só
    quando a chave ainda não existe: o que a pessoa escolheu ou apagou fica."""
    ss = st.session_state
    sug = data_sugerida(prog, agora)
    if sug and "anu_rp_dia" not in ss and "anu_rp_hora" not in ss:
        ss["anu_rp_dia"], ss["anu_rp_hora"] = sug.date(), sug.time().replace(tzinfo=None)
    ops = {}
    for r in sem:
        ops[str(r.get("lote") or "")] = ops.get(str(r.get("lote") or ""), 0) + 1
    st.warning(f"⚠️ {len(sem)} desativado(s) pelo Studio SEM data de reativação — não voltam sozinhos. "
               "Para programar, escolha a operação e a data:")
    rot = {f"{op or '(sem nome)'} · {n} sem data": op for op, n in ops.items()}
    s1, s2, s3, s4 = st.columns([3, 2, 2, 2], vertical_alignment="bottom")
    esc = s1.selectbox("Operação sem data", list(rot), key="anu_rp_sd_op")
    s2.date_input("Nova data", key="anu_rp_dia", format="DD/MM/YYYY", value=None)
    s3.time_input("Hora (Brasília)", key="anu_rp_hora", step=900, value=None)
    s4.button("📅 Programar os sem data desta operação", key="anu_rp_sd",
              disabled=_rp_data_nova(agora) is None, on_click=_ao_rp_armar, args=("sem_data", rot[esc]),
              help="Escolha uma data FUTURA; a lista aparece para confirmar")
    if sug:
        st.caption(f"Data sugerida: {sug:%d/%m/%Y %H:%M} — quando volta a maior parte do que já está "
                   "programado. Pode trocar; nada muda sem confirmar a lista.")


def _rp_confirmacao(armado, prog, sem, sel, fotos, usuario_logado):
    """A confirmação de uma ação armada (mudar data, cancelar, programar os
    sem data): a lista e «✅ Confirmar / Voltar». Toda saída do `_rp_bloco`
    com algo armado passa por aqui — armado sem confirmação à vista esconde
    o bloco «sem data» e não tem «Voltar»."""
    ss = st.session_state
    qual, op, q_arm = armado
    alvo = ([r for r in prog if str(r.get("lote") or "") == op] if qual == "cancelar_op"
            else [r for r in sem if str(r.get("lote") or "") == op] if qual == "sem_data"
            else sel)
    if qual in ("data", "sem_data"):
        st.warning(f"Confirma? **{len(alvo)}** passam a reativar em **{q_arm}**. "
                   "Confira a lista:")
    else:
        st.warning(f"Confirma? **{len(alvo)}** NÃO vão mais reativar (ficam desativados; "
                   "a rotina e o «Reativar os N» não os pegam). Confira a lista:")
    _conferir_lista([{"conta": str(r.get("conta")), "item": str(r.get("item")),
                      "variacao": str(r.get("variacao") or ""), "acao_txt": devolve(r),
                      "titulo": r.get("titulo"), "foto": fotos.get(_chave_r(r)[:2]) or ""}
                     for r in alvo])
    b1, b2 = st.columns(2)
    b1.button("✅ Confirmar", key="anu_rp_sim", type="primary", on_click=_ao_rp_confirmar,
              args=(alvo, "data" if qual in ("data", "sem_data") else "cancelar",
                    str(usuario_logado or "")))
    b2.button("Voltar", key="anu_rp_nao", on_click=lambda: ss.pop("anu_rp_armado", None))


def _rp_bloco(mem, agora, usuario_logado):
    """📅 Reativação programada: fechado, só o título; aberto, a tabela."""
    import pandas as pd
    ss = st.session_state
    prog, cont, sem = _rp_calc(mem, agora.tzinfo)
    n_an = len({(str(r.get("conta")), str(r.get("item"))) for r in prog})
    n_var = sum(1 for r in prog if r.get("variacao"))
    # O título muda com a contagem — e o Streamlit trata título novo como
    # expander novo, FECHADO (21/12, navegador real: cancelar fechava a caixa
    # e escondia o aviso). Depois de uma ação, ele nasce aberto.
    with st.expander(f"📅 Reativação programada · {n_an} anúncios / {n_var} variações",
                     expanded=bool(ss.get("anu_rp_aberto"))):
        if ss.get("anu_rp_aviso"):
            st.info(ss["anu_rp_aviso"])
        if cont:
            st.dataframe(pd.DataFrame([{"Operação": op or "(sem nome)", "Vão reativar": v,
                                        "Não vão (já inativos / estoque 0)": nv,
                                        "Sem data (não voltam)": sd}
                                       for op, v, nv, sd in cont]), hide_index=True,
                         use_container_width=True)
        armado = ss.get("anu_rp_armado")
        fotos = ss.get("anu_fotos") or {}
        if armado and armado[0] == "sem_data":
            # A confirmação nasce NO LUGAR do bloco que a pessoa clicou (30/12,
            # navegador real: ela caía ~1.600 px abaixo, depois da lista, e o
            # bloco «sem data» parecia ter sumido).
            _rp_confirmacao(armado, prog, sem, [], fotos, usuario_logado)
            return
        if sem and not armado:
            _rp_sem_data(sem, agora, prog)
        if not prog:
            st.caption("Nada programado para reativar.")
            if armado:                   # armado nunca fica escondido sem «Voltar»
                _rp_confirmacao(armado, prog, sem, [], fotos, usuario_logado)
            return
        ops = list(dict.fromkeys(str(r.get("lote") or "") for r in prog))
        dias = sorted({f"{r['_hora']:%d/%m/%Y}" for r in prog},
                      key=lambda d: datetime.strptime(d, "%d/%m/%Y"))
        f1, f2 = st.columns(2)
        f1.multiselect("Operação", ops, key="anu_rp_ops", placeholder="Todas")
        f2.multiselect("Data", dias, key="anu_rp_dias", placeholder="Todas")
        vis = filtrar_rp(prog, ss.get("anu_rp_ops") or [], ss.get("anu_rp_dias") or [])
        if not vis:
            st.caption("Nada no filtro.")
            if armado:                   # armado nunca fica escondido sem «Voltar»
                _rp_confirmacao(armado, prog, sem, [], fotos, usuario_logado)
            return
        marc = ss.setdefault("anu_rp_marc", {})
        sig = f"{'|'.join(ss.get('anu_rp_ops') or [])}_{'|'.join(ss.get('anu_rp_dias') or [])}"
        pg, pag = _pagina(vis, f"anu_rp_pag_{sig}")

        def _absorver(r, cols):
            if "☐" in cols:
                marc[_chave_r(r)] = bool(cols["☐"])
            return False
        _editor_por_id(
            "anu_rp_cong", f"anu_rp_{ss.get('anu_v', 0)}_{sig}_{pag}", pg, _chave_r,
            lambda rs: pd.DataFrame([{
                "☐": bool(marc.get(_chave_r(r))), "Foto": fotos.get(_chave_r(r)[:2]) or "",
                "Plataforma": "Mercado Livre" if str(r.get("conta")).startswith("ml") else "Shopee",
                "Conta": NOMES_CONTA.get(str(r.get("conta")), r.get("conta")),
                "Nº do anúncio": str(r.get("item")), "Título": r.get("titulo"),
                "Variação": str(r.get("variacao") or ""),
                "Reativar em": f"{r['_hora']:%d/%m/%Y %H:%M}", "Estoque que volta": devolve(r),
                "Operação": r.get("lote")} for r in rs]),
            ("☐",), {}, _absorver)
        sel = _rp_marcados(vis)
        st.markdown(f"**{len(sel)} marcado(s)** de {len(vis)} no filtro")
        bx = ss.get("anu_rp_xlsx")
        x1, x2 = st.columns(2)
        x1.button("⬇ Baixar Excel da reativação programada", key="anu_rp_gerar",
                  on_click=_ao_rp_gerar_xlsx, args=(vis,))
        if bx and bx["chave"] == tuple(_chave_r(r) for r in vis):
            x2.download_button(f"💾 Salvar o arquivo — {bx['n']} linha(s)", data=bx["dados"],
                               file_name="reativacao_programada.xlsx", key="anu_rp_salvar",
                               on_click="ignore", type="primary",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        if armado:
            _rp_confirmacao(armado, prog, sem, sel, fotos, usuario_logado)
            return
        d1, d2, d3 = st.columns([2, 2, 3], vertical_alignment="bottom")
        if not sem:                       # com «sem data», os campos de data já estão lá em cima
            d1.date_input("Nova data", key="anu_rp_dia", format="DD/MM/YYYY", value=None)
            d2.time_input("Hora (Brasília)", key="anu_rp_hora", step=900, value=None)
        nova = _rp_data_nova(agora)
        if ss.get("anu_rp_dia") and ss.get("anu_rp_hora") and nova is None:
            d3.caption("⚠️ data no passado: escolha uma data futura")
        d3.button(f"📅 Mudar data dos {len(sel)} marcado(s) (para a data acima)", key="anu_rp_mudar",
                  disabled=not sel or nova is None, on_click=_ao_rp_armar, args=("data",))
        c1, c2 = st.columns(2)
        c1.button(f"❌ Cancelar reativação dos {len(sel)} marcado(s)", key="anu_rp_cancelar",
                  disabled=not sel, on_click=_ao_rp_armar, args=("cancelar",))
        so_op = ss.get("anu_rp_ops") or []
        if len(so_op) == 1:
            n_op = sum(1 for r in prog if str(r.get("lote") or "") == so_op[0])
            c2.button(f"❌ Cancelar todas desta operação ({n_op})", key="anu_rp_cancelar_op",
                      on_click=_ao_rp_armar, args=("cancelar_op", so_op[0]))
        else:
            c2.caption("Para «Cancelar todas desta operação», escolha UMA operação no filtro.")


@st.fragment
def _reativacao(usuario_logado):
    """Fragmento sem run_every: marcar redesenha só a Reativação."""
    import pandas as pd
    import placar_core as _pc
    if st.session_state.pop("anu_disparou", False):
        st.rerun(scope="app")              # começou um lote: o andamento passa a acompanhar
    agora = _pc.agora_br()
    st.button("📂 Carregar operações gravadas", key="anu_carregar", on_click=_ao_carregar_operacoes)
    if st.session_state.get("anu_aviso_r"):
        st.warning(st.session_state["anu_aviso_r"])
    mem = st.session_state.get("anu_mem")
    if mem is None:
        st.caption("📅 Reativação programada: carregue as operações gravadas para ver o que vai reativar.")
        return
    _rp_bloco(mem, agora, usuario_logado)
    ops = _pa.operacoes(mem)
    if not ops:
        st.info("Nada desativado pelo Studio esperando reativação.")
        return
    rot = {f"{n or '(sem nome)'} · {q} anúncio(s)": n for n, q in ops}
    escolha = st.selectbox("Operação gravada", list(rot), key="anu_op")
    busca = norm(st.text_input("Buscar dentro das desativadas (título ou nº)", key="anu_busca_r"))
    pend = [r for r in _pa.pendentes(mem)
            if str(r.get("lote") or "") == rot[escolha]
            or (busca and busca in norm(f"{r.get('titulo')} {r.get('item')}"))]
    pend, n_pe = sem_o_pouco_estoque(pend, st.session_state.get("anu_pe_estado"))
    if n_pe is None:
        st.warning("Não li os grupos do Pouco estoque — a reativação fica travada (um anúncio de "
                   "grupo voltaria com o estoque fictício). 📂 Carregar de novo.")
    elif n_pe:
        st.info(f"{n_pe} anúncio(s) desta lista estão no **Pouco estoque** — saem daqui: o grupo "
                "controla o estoque deles (voltariam com o estoque fictício guardado).")
    if not pend:
        return
    fotos = st.session_state.get("anu_fotos") or {}
    todas_p = pend
    voltou = [r for r in todas_p if aviso_da_memoria(r)]
    if voltou:
        st.warning(f"⚠️ {len(voltou)} variação(ões) zerada(s) com o estoque de VOLTA sem o Studio "
                   "reativar — alguma integração (Bling?) está sincronizando. Veja a coluna Aviso.")
    erros_r = _pa.erros_da_reativacao(todas_p)
    if erros_r and not st.session_state.get("anu_armado_r"):
        st.button(f"🔁 Tentar de novo os que deram erro ({len(erros_r)})", key="anu_refazer_r",
                  on_click=_so_os_erros_r,
                  args=([_chave_r(r) for r in todas_p], [_chave_r(r) for r in erros_r]))
    pend, pag = _pagina(todas_p, "anu_pag_r")
    # As marcas e horas de TODAS as páginas: a tabela desenha uma página só,
    # e o «Reativar os N» vale para as desativadas da operação inteira.
    esc = st.session_state.setdefault("anu_marc_r", {})

    _k = _chave_r

    def _e(r):
        return esc.get(_k(r), (True, str(r.get("reativar_em") or "")))
    def _absorver(r, cols):
        m, q = _e(r)
        esc[_k(r)] = (bool(cols.get("☐", m)), str(cols.get("Reativar em", q) or "").strip())
        return False
    _editor_por_id(
        "anu_ed_r_cong", f"anu_ed_r_{st.session_state.get('anu_v', 0)}_{rot[escolha]}_{busca}_{pag}",
        pend, _k,
        lambda rs: pd.DataFrame([{"☐": _e(r)[0], "Foto": fotos.get(_k(r)[:2]) or "",
                                  "Conta": NOMES_CONTA.get(str(r.get("conta")), r.get("conta")),
                                  "Nº do anúncio": str(r.get("item")),
                                  "Variação": str(r.get("variacao") or ""),
                                  "Devolve": devolve(r), "Título": r.get("titulo"),
                                  "Operação": r.get("lote"), "Desativado em": r.get("pausado_em"),
                                  "Aviso": aviso_da_memoria(r),
                                  "Reativar em": _e(r)[1]} for r in rs]),
        ("☐", "Reativar em"),
        {"Reativar em": st.column_config.TextColumn(help="vazio = agora · dd/mm/aaaa hh:mm = programar")},
        _absorver)
    marc = [(r, _e(r)[1]) for r in todas_p if _e(r)[0]]
    ruins = [(r, q) for r, q in marc if quando(q, agora.tzinfo)[1]]
    for r, q in ruins:
        st.caption(f"⚠️ {r.get('item')}: «{q}» não é dd/mm/aaaa hh:mm — não entra")
    marc = [x for x in marc if x not in ruins]
    agora_n = sum(1 for _r, q in marc if (quando(q, agora.tzinfo)[0] or agora) <= agora)
    st.markdown(f"**{len(marc)} marcados** · {agora_n} agora · {len(marc) - agora_n} programados")
    c1, c2 = st.columns(2)
    c1.download_button("⬇ Excel da operação", key="anu_xlsx_op",
                       data=_xlsx_op(tuple(tuple(sorted((k, str(v)) for k, v in r.items()))
                                           for r in todas_p)),
                       file_name=f"operacao_{norm(rot[escolha]).replace(' ', '_') or 'sem_nome'}.xlsx")
    if not marc:
        return
    if st.session_state.get("anu_armado_r"):
        st.warning(f"Confirma? Reativa **{len(marc)}** anúncio(s). Confira a lista:")
        _conferir_lista([{"conta": str(r.get("conta")), "item": str(r.get("item")),
                          "variacao": str(r.get("variacao") or ""), "acao_txt": devolve(r),
                          "titulo": r.get("titulo"), "foto": fotos.get(_k(r)[:2]) or ""}
                         for r, _q in marc])
        b1, b2 = st.columns(2)
        b1.button("✅ Confirmar", key="anu_sim_r", type="primary", on_click=_ao_reativar, args=(marc,))
        b2.button("Cancelar", key="anu_nao_r", on_click=_desarmar_r)
        return
    c2.button(f"▶️ Reativar os {len(marc)}", key="anu_reativar", type="primary",
              on_click=_armar_r)


def _exclusao(usuario_logado):
    """Busca e exclui (ML e Shopee), sempre na hora; embaixo, a tela de
    exclusão por planilha, com o andamento, o registro e o «Tentar de novo»."""
    import excluir_anuncios_ml as _exc
    # UM elemento só antes da tela de exclusão, cheio ou vazio: o fragmento
    # dela (`_painel`) é identificado pela POSIÇÃO; a tabela da busca
    # aparecendo acima dele mudava o id (medido no navegador, 17/12).
    with st.container():
        _busca_exc(usuario_logado)
    st.divider()
    _exc.pagina(usuario_logado)


@st.fragment
def _busca_exc(usuario_logado):
    """Fragmento sem run_every: buscar e marcar redesenham só isto."""
    import pandas as pd
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    c1.text_input("Buscar no Studio para excluir", key="anx_busca",
                  placeholder="título, palavra-chave, SKU, nº do anúncio ou código do produto")
    c2.button("🔎 Buscar", key="anx_buscar", on_click=_ao_buscar_exc)
    if st.session_state.get("anx_aviso"):
        st.warning(st.session_state["anx_aviso"])
    todas = st.session_state.get("anx_linhas") or []
    if todas:
        linhas, pag = _pagina(todas, "anx_pag")

        def _absorver(l, cols):
            if "☐" in cols:
                l["marcado"] = bool(cols["☐"])
            return False
        _editor_por_id(
            "anx_ed_cong", f"anx_ed_{st.session_state.get('anu_v', 0)}_{pag}", linhas, _id_linha,
            lambda ls: pd.DataFrame([{
                "☐": l["marcado"], "Foto": l.get("foto") or "", "Plataforma": l["plataforma"],
                "Conta": NOMES_CONTA.get(l["conta"], f"{l['conta_txt']} (sem ação)"),
                "Nº do anúncio": l["item"], "Título": l["titulo"], "SKU": l["sku"],
                "Status": l["status"]} for l in ls]),
            ("☐",), {}, _absorver)
        linhas = todas
        marc = [l for l in linhas if l["marcado"] and l["conta"]]
        sem = sum(1 for l in linhas if l["marcado"] and not l["conta"])
        st.markdown(f"**{len(marc)} marcados para excluir**"
                    + (f" · {sem} sem ação no Studio (não entram)" if sem else ""))
        armado = st.session_state.get("anx_armado")
        if marc and armado:
            n = 1 if armado == "teste" else len(marc)
            st.warning(f"Confirma? Isto EXCLUI **{n}** anúncio(s) agora. Não tem volta. Confira a lista:")
            _conferir_lista(marc[:1] if armado == "teste" else marc)
            b1, b2 = st.columns(2)
            b1.button("✅ Confirmar exclusão", key="anx_sim", type="primary",
                      on_click=_ao_excluir_busca, args=(armado, str(usuario_logado or "")))
            b2.button("Cancelar", key="anx_nao", on_click=_desarmar_exc)
        elif marc:
            b1, b2 = st.columns(2)
            b1.button("🧪 Excluir 1 (teste)", key="anx_teste", on_click=_armar_exc, args=("teste",))
            b2.button(f"🗑️ Excluir os {len(marc)}", key="anx_todos", type="primary",
                      on_click=_armar_exc, args=("todos",))


def pagina(usuario_logado=None):
    import auth
    if not auth.eh_dono(usuario_logado):
        st.error("Acesso restrito ao dono do Studio: esta tela desativa e exclui anúncios.")
        return
    st.markdown("### 📣 Anúncios — Mercado Livre e Shopee")
    import indice_anuncios as _ix
    _ix.em_fundo(origem="tela aberta")          # a rápida: só uma thread, e no máximo a cada 2 min
    st.button("🔄 Atualizar agora", key="anu_atualizar", on_click=_ao_atualizar,
              help="Relê todos os anúncios das seis contas (demora alguns minutos)")
    vivo = ao_vivo(_ix.estado(), _pa.andamento())
    st.fragment(_andamento, run_every="2s" if vivo else None)(vivo)
    with st.container(border=True):
        _baixar_excel()
    sub = st.radio("Sub-aba", SUBABAS, key="anu_sub", horizontal=True,
                   label_visibility="collapsed")
    if sub == "Desativação":
        _desativacao(usuario_logado)
    elif sub == "Reativação":
        _reativacao(usuario_logado)
    elif sub == "Histórico":
        import anuncios_historico as _ah
        _ah.secao()
    elif sub == "Pouco estoque":
        import pouco_estoque_tela as _pet
        _pet.secao(usuario_logado)
    else:
        _exclusao(usuario_logado)


# ── Conferência ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import timezone
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # O cabeçalho REAL da consolidada (mensagem da Triagem, 17/12), e o pior
    # título real (Regra 13).
    CAB = ["Plataforma", "Conta", "ID do anúncio", "ID da variação", "Título", "Variação",
           "SKU da plataforma", "EAN", "Status", "Estoque na plataforma", "Estoque no Full",
           "Preço", "Produto do Studio", "Estoque físico no Studio", "Manter ativo? (S/N)",
           "Código do produto no Studio (corrigir)", "VARIAÇÃO COM PREÇO DIFERENTE"]

    def L(plat, conta, item, tit, var="", sku="", cod=""):
        return [plat, conta, item, "", tit, var, sku, "", "active", 1, 0, 9.9, "", 0, "S", cod, ""]
    LIN = [L("Mercado Livre", "ML1", "MLB111", "Porta 2 Relógio + Jóias", "Preto", "PRJ-01", "CX12"),
           L("Mercado Livre", "ML1", "MLB111", "Porta 2 Relógio + Jóias", "Marrom", "PRJ-02", "CX12"),
           L("Shopee", "Shopee 2", 22912345678.0, "Álbum (Azul) ? 200 fotos*", "", "ALB-200", ""),
           L("TikTok", "TikTok", "TT1", "Porta Jóias TikTok", "", "", ""),
           L("Mercado Livre", "ML3", "MLB333", "Caneca  Medieval", "", "CAN.M", "CN1")]
    base = anuncios_da_base(CAB, LIN)
    ok("cabeçalho real é reconhecido como a base", eh_base(CAB) and not eh_base(["Conta", "Título"]))
    ok("uma linha por anúncio, as variações juntam SKU",
       len(base) == 4 and base[0]["skus"] == ["PRJ-01", "PRJ-02"] and base[0]["codigos"] == ["CX12"])
    ok("ID numérico da Shopee vira texto sem .0, e «Shopee 2» é shp2",
       base[1]["item"] == "22912345678" and base[1]["conta"] == "shp2")
    ok("TikTok aparece sem ação", base[2]["conta"] == "")
    ok("Regra 13: o nome real acha a si mesmo (+ e acento)",
       [a["item"] for a in buscar(base, "Porta 2 Relógio + Jóias")] == ["MLB111"])
    _real = [{"titulo": "Porta Relógio Estojo 2 Jóias Couro", "item": "MLB9", "skus": [], "codigos": [],
              "variacoes": []}]
    ok("Regra 13 com o título REAL do índice (sem o «+»): o nome digitado acha",
       [a["item"] for a in buscar(_real, "Porta 2 Relógio + Jóias")] == ["MLB9"]
       and buscar(_real, " + / ") == [])
    _ls = list(range(120))
    ok("fatia: 50 por página, a última com o resto, página fora do limite vira válida",
       fatia(_ls, 1, 50)[0] == _ls[:50] and fatia(_ls, 3, 50) == (_ls[100:], 3, 3)
       and fatia(_ls, 9, 50)[2] == 3 and fatia([], 1, 50) == ([], 1, 1))
    ok("símbolos ( ) ? * passam, e sem acento/maiúscula",
       [a["item"] for a in buscar(base, "ALBUM (azul) ? 200 FOTOS*")] == ["22912345678"])
    ok("busca por SKU, nº, código e palavra",
       [a["item"] for a in buscar(base, "prj-02")] == ["MLB111"]
       and [a["item"] for a in buscar(base, "mlb333")] == ["MLB333"]
       and [a["item"] for a in buscar(base, "cn1")] == ["MLB333"]
       and {a["item"] for a in buscar(base, "jóias")} == {"MLB111", "TT1"})
    ok("espaço duplo no título não esconde", [a["item"] for a in buscar(base, "caneca medieval")] == ["MLB333"])
    ok("busca vazia não traz tudo", buscar(base, "  ") == [])
    ok("contas: ML1, «Mercado Livre»+«2», SHP1, Shopee 1",
       conta_da_linha("ML", "ML1") == "ml1" and conta_da_linha("Mercado Livre", "2") == "ml2"
       and conta_da_linha("Shopee", "SHP1") == "shp1" and conta_da_linha("Shopee", "Shopee 1") == "shp1"
       and conta_da_linha("Shein", "Shein") == "" and conta_da_linha("Mercado Livre", "9") == "")

    # A FORMA REAL (Triagem, 17/12, aba «Anúncios», 13.009 linhas): coluna A
    # vazia até no cabeçalho, Status «Ativo», SKU de outra conta, TikTok 1,
    # SHN1, ID da variação vazio.
    CAB2 = [None] + CAB
    LIN2 = [[None] + L("Shopee", "SHP1", 22912345678, "Porta 2 Relógio + Jóias", "", "ML2-448799"),
            [None] + L("Mercado Livre", "ML4", "MLB444", "Caneca", "", ""),
            [None] + L("TikTok", "TikTok 1", "TT9", "Porta Jóias", "", ""),
            [None] + L("Shein", "SHN2", "SH9", "Porta Jóias Shein", "", "")]
    for r in LIN2:
        r[9] = "Ativo"
    b2 = anuncios_da_base(CAB2, LIN2)
    ok("forma real: coluna A vazia, a aba é reconhecida",
       eh_base(CAB2) and [a["conta"] for a in b2] == ["shp1", "ml4", "", ""])
    ok("forma real: SKU de outra conta acha o anúncio desta; status «Ativo» chega",
       [a["item"] for a in buscar(b2, "ml2-448799")] == ["22912345678"] and b2[0]["status"] == "Ativo")
    ok("forma real: TikTok 1 e SHN2 aparecem, sem ação",
       {a["item"] for a in buscar(b2, "porta joias")} == {"22912345678", "TT9", "SH9"}
       and [a["item"] for a in buscar(b2, "joias shein porta")] == ["SH9"])

    # Várias buscas somam nos marcados, em ordem estável.
    l1 = [linha_da_tela(a) for a in buscar(base, "porta")]
    l1[0]["marcado"] = True
    l2 = somar(l1, [linha_da_tela(a) for a in buscar(base, "caneca")] + [linha_da_tela(base[0])])
    ok("somar: o marcado fica no topo e não duplica; o não marcado sai",
       [(l["item"], l["marcado"]) for l in l2] == [("MLB111", True), ("MLB333", False)])

    fz = timezone(timedelta(hours=-3))
    ag = datetime(2026, 12, 17, 10, 7, tzinfo=fz)          # quinta
    ok("hora real: arredonda ao próximo quarto de hora",
       hora_real(datetime(2026, 12, 17, 10, 7, tzinfo=fz)) == datetime(2026, 12, 17, 10, 15, tzinfo=fz)
       and hora_real(datetime(2026, 12, 17, 10, 15, tzinfo=fz)) == datetime(2026, 12, 17, 10, 15, tzinfo=fz))
    ok("hora real (cron 24 h): 21h, 3h da manhã e sábado rodam na hora pedida",
       hora_real(datetime(2026, 12, 17, 21, 0, tzinfo=fz)) == datetime(2026, 12, 17, 21, 0, tzinfo=fz)
       and hora_real(datetime(2026, 12, 18, 3, 0, tzinfo=fz)) == datetime(2026, 12, 18, 3, 0, tzinfo=fz)
       and hora_real(datetime(2026, 12, 19, 12, 0, tzinfo=fz)) == datetime(2026, 12, 19, 12, 0, tzinfo=fz))
    ok("hora real: 08:00 de 04/01/2027 executa 08:00; 23h50 vai para 00h00 do dia seguinte",
       hora_real(datetime(2027, 1, 4, 8, 0, tzinfo=fz)) == datetime(2027, 1, 4, 8, 0, tzinfo=fz)
       and hora_real(datetime(2026, 12, 17, 23, 50, tzinfo=fz)) == datetime(2026, 12, 18, 0, 0, tzinfo=fz))

    ls = [dict(linha_da_tela(a), marcado=True) for a in base]
    ls[1]["desativar_em"] = "20/12/2026 19:00"
    ls[3]["desativar_em"] = "20/12"
    j, p, e = separar(ls, ag)
    ok("separar: vazio é agora, futuro programa, TikTok e data ruim não entram",
       [l["item"] for l in j] == ["MLB111"] and [l["item"] for l in p] == ["22912345678"]
       and [x[0] for x in e] == ["TT1", "MLB333"])
    lg = _pa.linha_agendada("Natal", "shp2", {**p[0]}, "léo", "")
    ok("PELA CADEIA: a linha da tela vira a linha programada da memória",
       lg[2] == "shp2" and lg[3] == "22912345678"
       and lg[_pa.COLUNAS.index("pausar_em")] == "20/12/2026 19:00"
       and len(lg) == len(_pa.COLUNAS))

    _v = dict(linha_da_tela({"conta": "ml2", "item": "MLB7", "titulo": "Kit + (2) Jóias"}), variacao="101")
    ok("ação prevista: variação zera guardando estoque; Full não é pausado; Shopee com variação não mexe",
       "Zerar a variação 101" in acao_prevista(_v)
       and "Full: tirar o Flex" in acao_prevista(dict(_v, variacao=""))
       and "Zerar a variação 101" in acao_prevista(dict(_v, conta="shp1"))
       and "Shopee Full" in acao_prevista(dict(_v, conta="shp1", variacao=""))
       and _id_linha(_v) != _id_linha(dict(_v, variacao="102")))

    # O modelo da tela, de ida e volta (cadeia: modelo_xlsx → ler_arquivo).
    import openpyxl
    its, av = ler_arquivo(modelo_xlsx())
    ok("modelo: «ID da variação» logo depois de «Nº do anúncio»",
       COLUNAS_MODELO[COLUNAS_MODELO.index("Nº do anúncio") + 1] == "ID da variação")
    _mz = dict(zip(_pa.COLUNAS, _pa.linha_da_memoria(
        "Op", "ml2", {"item": "MLB7", "variacao": "101", "estoque_antes": 7, "status_antes": "estoque",
                      "titulo": "Kit + (2) Jóias"}, "léo", datetime(2026, 12, 18, 10, 0), "")))
    ok("reativação PELA MEMÓRIA: diz o número que volta; o aviso do estoque que voltou aparece",
       devolve(_mz) == "Volta a 7 na variação 101" and aviso_da_memoria(_mz) == ""
       and aviso_da_memoria(dict(_mz, resultado=_pa.aviso_voltou("101", 6))).startswith("ESTOQUE VOLTOU"))
    _lm = linhas_para_memoria("Op", "ml1", [({"item": "F1", "acao": "flex", "status_antes": "flex"}, True, "ok"),
                                            ({"item": "F2", "acao": "flex", "status_antes": "flex"}, False, "ainda"),
                                            ({"item": "N1", "status_antes": "active"}, False, "under_review")],
                              "léo", datetime(2026, 12, 18, 15, 0), "")
    _lmd = [dict(zip(_pa.COLUNAS, l)) for l in _lm]
    ok("Desativação grava o Full que FICOU com Flex, e o «Tentar de novo» o acha (cadeia)",
       [(r["item"], r["status_antes"], r["resultado"]) for r in _lmd]
       == [("F1", "flex", ""), ("F2", _pa.FLEX_PENDENTE, "ainda"), ("N1", "", "under_review")]
       and [r["item"] for r in _pa.erros_da_desativacao(_lmd)[1]] == ["F2"])
    ok("refazer: o resultado volta à MESMA linha — ok grava o antes e a hora, falha o motivo",
       marcas_do_refazer([({"_linha": 7, "item": "F2", "acao": "flex", "status_antes": "flex"}, True, "Flex removido"),
                          ({"_linha": 8, "item": "Z", "acao": "zerar", "status_antes": "estoque",
                            "estoque_antes": 4}, True, "variação zerada"),
                          ({"_linha": 9, "item": "Y", "acao": "flex"}, False, "ainda"),
                          ({"_linha": 10, "item": "X"}, False, "respondeu 500")])
       == [(7, "flex", "Flex removido", ""), (8, "estoque", "pausado", 4),
           (9, _pa.FLEX_PENDENTE, "ainda"), (10, "", "respondeu 500")])
    _rn = [("ml1", (f"MLB{k}", "=SOMA(A1) Porta 2 Relógio + Jóias", False, "under_review")) for k in range(406)]
    _wb = openpyxl.load_workbook(io.BytesIO(_xlsx_sem_mudar(tuple((c, tuple(r)) for c, r in _rn))))
    _rows = list(_wb.active.iter_rows(values_only=True))
    ok("sem mudar: TODAS as 406 na tabela e no Excel; título com «=» fica texto",
       len(tabela_sem_mudar(_rn)) == 406 and len(_rows) == 407
       and _rows[1][2] == "=SOMA(A1) Porta 2 Relógio + Jóias" and _rows[1][3] == "under_review")
    ok("modelo: o que a tela entrega, a tela lê",
       its == [{"conta": "ml1", "item": "MLB1234567890", "acao": "paused", "quando": "20/12/2026 19:00"},
               {"conta": "shp1", "item": "22912345678", "acao": "active", "quando": "04/01/2027 08:00"},
               {"conta": "ml2", "item": "MLB1234567891", "acao": "paused", "quando": "",
                "variacao": "180012345678"}]
       and av == [])
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Plataforma", "Conta", "Nº do anúncio", "Ação", "Data", "Hora"])   # o modelo de antes
    ws.append(["Mercado Livre", "ML2", "MLB9", "desativar", datetime(2026, 12, 20), None])
    ws.append(["TikTok", "TikTok", "T1", "Desativar", None, None])
    ws.append(["Mercado Livre", "ML2", "MLB8", "pausar", None, None])
    b = io.BytesIO()
    wb.save(b)
    its, av = ler_arquivo(b.getvalue())
    ok("modelo: data de célula do Excel, sem hora = 00:00; TikTok e ação estranha avisam",
       its == [{"conta": "ml2", "item": "MLB9", "acao": "paused", "quando": "20/12/2026 00:00"}]
       and len(av) == 2 and "TikTok" in av[0] and "pausar" in av[1])
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(CAB)
    r1 = L("Mercado Livre", "ML1", "MLB5", "x")
    r1[14] = "N"
    ws.append(r1)
    ws.append(L("Mercado Livre", "ML1", "MLB6", "y"))
    b = io.BytesIO()
    wb.save(b)
    its, av = ler_arquivo(b.getvalue())
    ok("a consolidada com «Manter ativo? = N» vira Desativar agora",
       [(i["conta"], i["item"], i["acao"], i["quando"]) for i in its] == [("ml1", "MLB5", "paused", "")])
    ok("Excel da operação abre",
       openpyxl.load_workbook(io.BytesIO(xlsx_da_operacao(
           [{"lote": "Natal", "conta": "shp1", "item": "1", "titulo": "t"}]))).active.max_row == 2)
    _op = list(openpyxl.load_workbook(io.BytesIO(xlsx_da_operacao(
        [{"lote": "Natal", "conta": "shp2", "item": 58219968914, "variacao": 238815246668,
          "titulo": "Porta 2 Relógio + Jóias", "status_antes": "estoque", "estoque_antes": 100,
          "pausado_em": "18/12/2026 20:00", "reativar_em": "01/01/2027 15:00"}]))).active.iter_rows(values_only=True))
    ok("Excel da operação: variação, status de antes e estoque guardado (ID como texto)",
       _op[0][3:7] == ("Variação", "Título", "Status antes", "Estoque guardado")
       and _op[1][2:7] == ("58219968914", "238815246668", "Porta 2 Relógio + Jóias", "estoque", "100"))

    # A tela: nada de rede ao desenhar, um fragmento só, nenhum st.rerun.
    import ast
    import inspect
    arv = ast.parse(open(__file__, encoding="utf-8").read())
    frags = [f.name for f in arv.body if isinstance(f, ast.FunctionDef)
             and any("fragment" in ast.unparse(d) for d in f.decorator_list)]
    reruns = [n for n in ast.walk(arv) if isinstance(n, ast.Call)
              and ast.unparse(n.func).endswith("st.rerun")]
    # 17/12 (dono, seleção fantasma): fragmentos de SELEÇÃO sem run_every; o
    # andamento com run_every SÓ quando vivo; st.rerun só para a página
    # inteira, e só ao começar/terminar um lote.
    _todos_frag = [ast.unparse(n) for n in ast.walk(arv) if isinstance(n, ast.Call)
                   and ast.unparse(n.func) == "st.fragment"]
    ok("fragmentos: os de seleção sem run_every; o andamento com pulso só quando vivo",
       sorted(frags) == ["_busca_exc", "_reativacao", "_sel_desativacao"]
       and all(ast.unparse(d) == "st.fragment" for f in arv.body if isinstance(f, ast.FunctionDef)
               for d in f.decorator_list if "fragment" in ast.unparse(d))
       and _todos_frag == ["st.fragment(_andamento, run_every='2s' if vivo else None)"])
    _donos_rerun = sorted({f.name for f in arv.body if isinstance(f, ast.FunctionDef)
                           for n in ast.walk(f) if isinstance(n, ast.Call)
                           and ast.unparse(n.func).endswith("st.rerun")})
    ok("st.rerun só da página inteira, ao começar (seleção) e ao terminar (andamento) um lote",
       all(ast.unparse(n) == "st.rerun(scope='app')" for n in reruns)
       and _donos_rerun == ["_andamento", "_reativacao", "_sel_desativacao"])
    # A SELEÇÃO POR ID (dono, 17/12): a posição do editor vale para a tabela
    # CONGELADA, não para a lista do momento.
    _ls = [{"id": "A", "m": False}, {"id": "B", "m": False}, {"id": "C", "m": False}]
    _congelada = ["A", "B", "C"]
    _agora = [_ls[2], _ls[0], _ls[1]]          # a lista mudou de ordem depois
    absorver_por_id(_congelada, {1: {"☐": True}}, {l["id"]: l for l in _agora},
                    lambda l, c: l.update(m=c["☐"]) and False)
    ok("marca na posição 1 da tabela congelada vai para B — mesmo com a lista em outra ordem",
       [l["id"] for l in _ls if l["m"]] == ["B"])
    ok("posição que não existe é ignorada (sem marcar ninguém)",
       absorver_por_id(["A"], {7: {"☐": True}, "x": {}}, {"A": _ls[0]}, lambda l, c: True) is False)
    ok("absorver pede para refazer (texto mudou)",
       absorver_por_id(["A"], {0: {"x": 1}}, {"A": _ls[0]}, lambda l, c: True) is True)
    _corpo = open(__file__, encoding="utf-8").read().split("# ── Conferência")[0]
    ok("nenhum zip com .iterrows() do editor (era a seleção por posição); um data_editor só",
       ".iterrows()" not in _corpo and _corpo.count("st.data_editor(") == 1)
    ok("ao vivo: lote do operador ou completa do índice; a rápida NÃO pulsa",
       ao_vivo({"rodando": True, "modo": "completa"}, {})
       and ao_vivo({}, {"ml1": {"rodando": True}})
       and not ao_vivo({"rodando": True, "modo": "rápida"}, {"ml1": {"rodando": False}})
       and not ao_vivo({}, {}))
    desenho = "".join(inspect.getsource(f) for f in (pagina, _desativacao, _reativacao,
                                                       _exclusao, _busca_exc, _sel_desativacao,
                                                       _editor_por_id, _conferir_lista, _andamento))
    ok("desenhar a tela não chama rede (acesso, memória, base, disparar)",
       not any(x in desenho for x in ("_pa.acesso(", "memoria()", "_base()", "disparar(",
                                       "_pa.anotar(", "conferir_shopee(", "conferir_conta(")))
    _exc_f = next(f for f in arv.body if isinstance(f, ast.FunctionDef) and f.name == "_exclusao")
    _vis = [ast.unparse(n) for n in _exc_f.body if not isinstance(n, (ast.Import, ast.ImportFrom))
            and not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    ok("Exclusão: antes da tela da exclusão, um container fixo e um divisor (o id do fragmento)",
       len(_vis) == 3 and _vis[0].startswith("with st.container():") and _vis[1] == "st.divider()"
       and _vis[2] == "_exc.pagina(usuario_logado)")
    ok("sem st.tabs (checar_interacao)", "st.tabs" not in open(__file__, encoding="utf-8").read()
       .split("# ── Conferência")[0])
    # BAIXAR EXCEL (18/12), pela cadeia: o índice montado pelas funções que
    # leem a API (`indice_anuncios.linhas_ml/linhas_shopee`) → filtro → .xlsx
    # → aberto de volta. Título real com símbolo e um que começa com "=".
    import openpyxl as _opx
    import indice_anuncios as _ixb
    _cod = lambda sku: ""
    _ind = (_ixb.linhas_ml("ml1", {"id": "MLB1", "title": "=Caneca + Pires (2)  Azul",
                                   "status": "active", "price": 29.9, "available_quantity": 7,
                                   "variations": [{"id": 11, "available_quantity": 3, "price": 29.9,
                                                   "seller_custom_field": "MS-1",
                                                   "attribute_combinations": [{"value_name": "Azul"}]},
                                                  {"id": 12, "available_quantity": 4, "price": 31,
                                                   "attribute_combinations": [{"value_name": "Rosa"}]}]},
                                   _cod, "18/12/2026 15:30")
            + _ixb.linhas_ml("ml2", {"id": "MLB2", "title": "Kit", "status": "paused",
                                     "price": 10, "available_quantity": 0}, _cod, "18/12/2026 15:30")
            + _ixb.linhas_shopee("shp1", {"item_id": 22912345678, "item_name": "Porta 2 Relógio + Jóias",
                                          "item_status": "UNLIST", "item_sku": "MS-9",
                                          "price_info": [{"current_price": 49.5}],
                                          "stock_info_v2": {"summary_info": {"total_available_stock": 2}}},
                                 None, _cod, "18/12/2026 15:30"))
    _tod = tuple(NOMES_CONTA)
    # A REGRA DE ATIVOS (Triagem, 18/12): variação com estoque 0 sai de Ativos;
    # a coluna «Desativado pelo Studio» vem da memória, na forma do gspread
    # UNFORMATTED (ID da Shopee int).
    _ind0 = [list(r) for r in _ind]
    _ind0[1][8] = 0                                    # variação 12 zerada
    _ind0 += _ixb.linhas_shopee("shp2", {"item_id": 1771, "item_name": "Porta 2 Relógio + Jóias",
                                         "item_status": "NORMAL", "item_sku": "",
                                         "stock_info_v2": {"summary_info": {"total_available_stock": 0}}},
                                None, _cod, "18/12/2026 15:30")
    _mem = [{"lote": "Natal", "conta": "ml1", "item": "MLB1", "variacao": 12, "status_antes": "estoque",
             "pausado_em": "18/12/2026 14:00", "reativado_em": ""},
            {"lote": "", "conta": "shp1", "item": 22912345678, "variacao": "", "status_antes": "NORMAL",
             "pausado_em": "18/12/2026 14:05", "reativado_em": ""},
            {"lote": "", "conta": "ml2", "item": "MLB2", "variacao": "", "status_antes": "active",
             "pausado_em": "17/12/2026 10:00", "reativado_em": "17/12/2026 18:00"}]
    _des = desativados_pelo_studio(_mem)
    _at0 = linhas_para_baixar(_ind0, "Ativos", _tod, _des)
    ok("baixar: Ativos = no ar E variação com estoque > 0; anúncio sem variação com 0 fica",
       [(r[2], r[3]) for r in _at0] == [("MLB1", "11"), ("1771", "")])
    _in0 = {(r[2], r[3]): r[11] for r in linhas_para_baixar(_ind0, "Inativos", _tod, _des)}
    ok("baixar: «Desativado pelo Studio» diz a operação, a data e o lote; reativado não aparece",
       _in0 == {("MLB1", "12"): "variação zerada em 18/12/2026 14:00 — Natal", ("MLB2", ""): "",
                ("22912345678", ""): "anúncio desativado em 18/12/2026 14:05"})
    ok("baixar: Ativos = active/NORMAL, uma linha por variação",
       [(r[2], r[3]) for r in linhas_para_baixar(_ind, "Ativos", _tod)] == [("MLB1", "11"), ("MLB1", "12")])
    ok("baixar: Inativos = pausado e UNLIST",
       [r[2] for r in linhas_para_baixar(_ind, "Inativos", _tod)] == ["MLB2", "22912345678"])
    ok("baixar: contas filtram, e a conta sai com o nome da tela",
       [r[1] for r in linhas_para_baixar(_ind, "Todos", ("shp1",))] == ["Shopee 1"])
    # O FILTRO «SÓ ATIVOS» DA DESATIVAÇÃO (Triagem, 19/12): a linha da tela pela
    # CADEIA (índice → anuncios_da_base → buscar → linha_da_tela), a busca com o
    # nome que a equipe digita, e a regra de Ativo a MESMA do Excel.
    import indice_anuncios as _ixc
    _mp = ativos_do_indice(_ind0)
    _base0 = anuncios_da_base(list(_ixc.COLUNAS), _ind0)
    _ach = [linha_da_tela(a) for a in buscar(_base0, "Porta 2 Relógio + Jóias")]
    for _l in _ach:
        _l["marcado"] = True                      # a planilha entra marcada (_ao_subir)
    ok("só ativos: a busca com «+» acha os dois «Porta 2 Relógio + Jóias»",
       sorted(l["item"] for l in _ach) == ["1771", "22912345678"])
    ok("só ativos: «Marcar só os ativos» deixa de fora o já desativado (UNLIST)",
       marcar_so_ativos(_ach, _mp, _tod) == 1
       and [l["item"] for l in _ach if l["marcado"]] == ["1771"])
    _pl = []
    for _it, _v in (("MLB1", "11"), ("MLB1", "12"), ("MLB2", ""), ("MLB404", "")):
        _a = next((a for a in _base0 if a["item"] == _it),
                  {"plataforma": "Mercado Livre", "conta": "ml1", "item": _it, "titulo": ""})
        _l = linha_da_tela(_a)
        _l["marcado"], _l["variacao"] = True, _v
        _pl.append(_l)
    _semconta = linha_da_tela({"plataforma": "Amazon", "conta": "", "conta_txt": "AMZ", "item": "B0X"})
    _semconta["marcado"] = True
    _pl.append(_semconta)
    ok("só ativos: variação pelo estoque DELA (12 zerada é inativa); fora do índice = sem status",
       [ativo_da_linha(l, _mp) for l in _pl] == [True, False, False, None, None])
    ok("só ativos: Ativos / Inativos / Todos — sem status e conta sem ação só em Todos",
       [len(filtrar_linhas(_pl, _mp, f, _tod)) for f in ("Ativos", "Inativos", "Todos")] == [1, 2, 5])
    ok("só ativos: filtrar NÃO mexe na marca, e o contador vê os marcados fora do filtro",
       all(l["marcado"] for l in _pl)
       and contagem_ativos(_pl, _mp, filtrar_linhas(_pl, _mp, "Ativos", _tod))
       == {"ativos_marcados": 1, "inativos_fora": 0, "inativos_marcados": 2,
           "sem_status_marcados": 2, "marcados_fora_do_filtro": 4})
    ok("só ativos: marca o ativo, desmarca inativo, sem status e conta sem ação (todas as páginas)",
       marcar_so_ativos(_pl, _mp, _tod) == 1 and [l["marcado"] for l in _pl] == [True] + [False] * 4
       and contagem_ativos(_pl, _mp, _pl)["inativos_fora"] == 2)
    ok("só ativos: com contas no filtro, o ativo de outra conta é DESMARCADO (nada escondido marcado)",
       marcar_so_ativos(_pl, _mp, ("shp1", "shp2")) == 0 and not any(l["marcado"] for l in _pl))
    # ADENDO (dono, 19/12): escolher o filtro já mostra TODOS os do índice,
    # sem palavra-chave — desmarcados; o que já estava marcado fica marcado.
    _ja = linha_da_tela(_base0[0]); _ja["marcado"] = True
    _tdi = todos_do_indice(_base0, [_ja])
    ok("filtro carrega do índice: todos os anúncios, uma linha cada, sem busca",
       len(_tdi) == len(_base0) and {l["item"] for l in _tdi} == {a["item"] for a in _base0})
    ok("filtro carrega do índice: as novas entram DESMARCADAS e a marcada fica",
       [l["marcado"] for l in _tdi] == [True] + [False] * (len(_tdi) - 1))
    ok("filtro carrega do índice: Ativos recorta na tela (sem reler nada)",
       sorted(l["item"] for l in filtrar_linhas(_tdi, _mp, "Ativos", _tod)) == ["1771", "MLB1"])
    _bx = {(r[1], r[2], r[3]) for r in linhas_para_baixar(_ind0, "Ativos", _tod)}
    ok("só ativos: a regra é a MESMA do Excel (Forma 5)",
       _bx == {(NOMES_CONTA[c], i, v) for (c, i, v), a in _mp.items() if a and (v or not any(
           k[:2] == (c, i) and k[2] for k in _mp))})
    _x = xlsx_dos_anuncios(linhas_para_baixar(_ind, "Todos", _tod))
    _rows = list(_opx.load_workbook(io.BytesIO(_x)).active.iter_rows(values_only=True))
    ok("baixar: as colunas do dono, nesta ordem", _rows[0] == COLUNAS_BX)
    ok("baixar: título com = continua texto; preço e estoque são número",
       _rows[1][4] == "=Caneca + Pires (2)  Azul" and _rows[1][6] == "MS-1"
       and _rows[1][7] == 29.9 and _rows[1][8] == 3 and _rows[2][7] == 31)
    ok("baixar: ID da Shopee vai como texto (não vira 2,29E+10)",
       _rows[4][2] == "22912345678" and _rows[4][10] == "Inativo (UNLIST)")
    ok("baixar: status em português (ML e Shopee); desconhecido sai como veio, nunca vazio",
       [_r[10] for _r in _rows[1:]] == ["Ativo", "Ativo", "Inativo (pausado)", "Inativo (UNLIST)"]
       and [status_pt(x) for x in ("NORMAL", "BANNED", "REVIEWING", "DELETED", "closed", "XYZ")]
       == ["Ativo", "Banido", "Em revisão", "Excluído", "Encerrado", "XYZ"])
    ok("baixar: nome do arquivo com a data da base",
       nome_do_arquivo("Ativos", ("ml1", "shp1"), "18/12 15:30", 2026)
       == "anuncios_ativos_ML1-Shopee1_base-18-12_15h30-2026.xlsx")
    # Tempo de CPU, não de relógio (23/12): o @ roda os 135 auto-testes em 4
    # processadores ao mesmo tempo, e o relógio contava a espera na fila (2,2 s
    # sozinho estourava 8 s). A lentidão vigiada é de CPU — reler a planilha a
    # cada linha deu 72 s de CPU — e process_time a vê inteira. 1 chamada: ~1,5 s.
    _t = __import__("time").process_time()
    xlsx_dos_anuncios(linhas_para_baixar(_ind, "Todos", _tod) * 3000)
    ok("baixar: 12 mil linhas em poucos segundos (CPU)", __import__("time").process_time() - _t < 8)
    # REGRA NOVA NA OPERAÇÃO FEITA (18/12): memória pelas funções que a
    # gravam, índice pela função que o monta, IDs como o gspread devolve.
    _agr = datetime(2026, 12, 18, 20, 5)
    _mods_r = {"tier_variation": [{"option_list": [{"option": "Kit C/5"}, {"option": "Kit C/10"}]}],
               "model": [{"model_id": 238815246667, "tier_index": [0],
                          "stock_info_v2": {"summary_info": {"total_available_stock": 0}}},
                         {"model_id": 238815246668, "tier_index": [1],
                          "stock_info_v2": {"summary_info": {"total_available_stock": 0}}}]}
    _ix_r = (_ixb.linhas_shopee("shp2", {"item_id": 58219968914, "item_name": "Kit + (2)", "item_status": "NORMAL"},
                                _mods_r, _cod, "17/12/2026 16:24")
             + _ixb.linhas_shopee("shp2", {"item_id": 23739587994, "item_name": "Cesto de Lixo 12L",
                                           "item_status": "NORMAL"},
                                  {"tier_variation": [{"option_list": [{"option": "Preto"}, {"option": "Branco"}]}],
                                   "model": [{"model_id": 1, "tier_index": [0],
                                              "stock_info_v2": {"summary_info": {"total_available_stock": 0}}},
                                             {"model_id": 2, "tier_index": [1],
                                              "stock_info_v2": {"summary_info": {"total_available_stock": 9}}}]},
                                  _cod, "17/12/2026 16:24"))
    _op_r = "Shopee desativação fim de ano 2026"
    _mem_r = [dict(zip(_pa.COLUNAS, _pa.linha_de_falha(_op_r, "shp2", {"item": it, "variacao": v, "titulo": t,
                                                                       "estoque_antes": q}, "Léo", _agr, "",
                                                         f"a Shopee mostra estoque {q} na variação {v}, e não 0")))
              for it, v, t, q in (("58219968914", "238815246667", "Kit + (2)", 100),
                                  ("58219968914", "238815246668", "Kit + (2)", 100),
                                  ("23739587994", "1", "Cesto de Lixo 12L", 3))]
    for _r in _mem_r:
        _r["item"], _r["variacao"] = int(_r["item"]), int(_r["variacao"])       # gspread: número
    ok("regra nova: linha «sem acesso» (nunca chegou à Shopee) não entra",
       not regra_nova([dict(_mem_r[0], resultado="sem acesso (faltam SHOPEE_PARTNER_ID…)"),
                       dict(_mem_r[1], resultado="sem acesso (faltam SHOPEE_PARTNER_ID…)")], _ix_r))
    _rg = regra_nova(_mem_r, _ix_r)
    ok("regra nova: todas as variações pedidas → inteiro; a variação não pedida COM estoque → fora da lista",
       [(c, i, len(rs)) for c, i, _t, rs in _rg[_op_r][0]] == [("shp2", "58219968914", 2)]
       and _rg[_op_r][1] == [("shp2", "23739587994", "Cesto de Lixo 12L", "2", "Branco", 9, "17/12/2026 16:24")])
    ok("regra nova: as linhas levam _linha, ID em texto e o estoque guardado",
       [(r["_linha"], r["item"], r["variacao"], r["estoque_antes"]) for r in _rg[_op_r][0][0][3]]
       == [(2, "58219968914", "238815246667", 100), (3, "58219968914", "238815246668", 100)])
    _mem_r[0]["status_antes"], _mem_r[0]["pausado_em"] = "estoque", "18/12/2026 21:00"
    ok("regra nova: variação já zerada (a rotina confirmou) continua no anúncio inteiro",
       len(regra_nova(_mem_r, _ix_r)[_op_r][0]) == 1)
    _mem_r[0]["status_antes"] = "NORMAL"
    ok("regra nova: anúncio que já saiu do ar inteiro fica de fora",
       not regra_nova(_mem_r, _ix_r)[_op_r][0])
    _mem_r[0]["status_antes"], _mem_r[0]["pausado_em"] = "", ""
    ok("regra nova: a falha não apaga a zerada; o que deu certo marca sempre",
       marcas_da_regra([(2, "NORMAL", "pausado", 100), (3, "", "a Shopee não confirmou"),
                        (4, "", "a Shopee não confirmou")], {2: "estoque", 3: "estoque", 4: ""})
       == [(2, "NORMAL", "pausado", 100), (4, "", "a Shopee não confirmou")])
    _xf = list(openpyxl.load_workbook(io.BytesIO(xlsx_fora_da_lista(_rg[_op_r][1]))).active.iter_rows(values_only=True))
    ok("Excel fora da lista: conta, nº e variação em texto", _xf[1][:6] == ("Shopee 2", "23739587994",
                                                                           "Cesto de Lixo 12L", "2", "Branco", 9))
    # ── 📅 REATIVAÇÃO PROGRAMADA (dono, 21/12): memória pelos escritores reais ──
    from datetime import timedelta as _td
    _fz = timezone(_td(hours=-3))
    _ag = datetime(2026, 12, 18, 15, 42, tzinfo=_fz)
    _op = "Desativação fim de ano 2026"
    _vb = {"item": "MLB3000272545", "titulo": "Banco Retrátil + (2)", "variacao": "175929942766",
           "status_antes": _pa.ANTES_ESTOQUE, "estoque_antes": 1}
    _mrp = [dict(zip(_pa.COLUNAS, l)) for l in (
        _pa.linha_da_memoria(_op, "ml2", _vb, "Léo", _ag, "01/01/2027 15:00"),
        _pa.linha_da_memoria(_op, "ml2", _vb, "Léo", _ag, "01/01/2027 15:00"),      # repetida
        _pa.linha_da_memoria(_op, "shp1", {"item": "22912345678", "titulo": "Porta 2 Relógio + Jóias",
                                           "status_antes": "NORMAL"}, "Léo", _ag, "02/01/2027 09:00"),
        _pa.linha_de_falha(_op, "shp2", {"item": "58219968914", "titulo": "Dados Coloridos"}, "Léo",
                           _ag, "01/01/2027 15:00", "já estava desativado — o Studio não mexeu"),
        _pa.linha_de_falha(_op, "ml1", {"item": "MLB77", "variacao": "9", "titulo": "Kit"}, "Léo", _ag,
                           "01/01/2027 15:00", "variação 9 já estava com estoque 0 — não mexi"))]
    _mrp[2]["item"] = 22912345678                      # o gspread devolve número
    _prg = programadas(_mrp, _fz)
    ok("programada: UMA linha por variação (a repetida não conta em dobro) e o cancelar pega as duas",
       [(r["conta"], r["item"], r["variacao"], r["_linhas"]) for r in _prg]
       == [("ml2", "MLB3000272545", "175929942766", [2, 3]), ("shp1", "22912345678", "", [4])])
    _rot = {(str(r["conta"]), _txt_id(r["item"]), _txt_id(r["variacao"]))
            for r in _pa.a_reativar(_mrp, datetime(2030, 1, 1, tzinfo=_fz))}
    ok("programada: a tela mostra EXATAMENTE o que a rotina reativa (um nome, uma resposta)",
       {(r["conta"], r["item"], r["variacao"]) for r in _prg} == _rot)
    ok("programada: «já estava desativado / com estoque 0» não aparecem e são contados à parte",
       contagem_programada(_prg, _mrp) == [(_op, 2, 2, 0)])
    _msd = _mrp + [dict(zip(_pa.COLUNAS, _pa.linha_da_memoria(
        "Shopee desativação fim de ano 2026", "shp2", {"item": "58210274379", "titulo": "Porta 2 Relógio + Jóias",
                                                      "status_antes": "NORMAL"}, "Léo", _ag, "")))]
    _sd = sem_data(_msd, _fz)
    ok("sem data: o desativado SEM reativar_em não volta sozinho — fica à parte, contado por operação",
       [(r["item"], r["_linhas"]) for r in _sd] == [("58210274379", [7])]
       and programadas(_msd, _fz) == _prg
       and contagem_programada(programadas(_msd, _fz), _msd, _sd)[-1]
       == ("Shopee desativação fim de ano 2026", 0, 0, 1))
    _hs = sorted({r["_hora"] for r in _prg})
    ok("sem data: a data sugerida é a hora futura em que MAIS programados voltam (empate: a mais cedo)",
       data_sugerida(_prg, _ag) == _hs[0]
       and data_sugerida(_prg + [{**_prg[1]}], _ag) == _prg[1]["_hora"]
       and data_sugerida(_prg, _hs[-1]) is None and data_sugerida([], _ag) is None)
    _lrp = linhas_rp(_prg)
    ok("programada: Excel com data, hora, estoque que volta e ID como texto",
       _lrp[0][4:] == ["175929942766", "01/01/2027", "15:00", "Volta a 1 na variação 175929942766"]
       and _lrp[1][0] == "22912345678" and _lrp[1][2] == "Shopee 1")
    _xr = list(_opx.load_workbook(io.BytesIO(xlsx_rp(_lrp))).active.iter_rows(values_only=True))
    ok("programada: o .xlsx abre, nas colunas do escopo, e o nº continua texto",
       _xr[0] == COLUNAS_RP and _xr[2][0] == "22912345678")
    ok("programada: filtro por operação e por dia",
       len(filtrar_rp(_prg, [_op], [])) == 2 and [r["item"] for r in filtrar_rp(_prg, [], ["02/01/2027"])]
       == ["22912345678"] and filtrar_rp(_prg, ["outra"], []) == [])
    # A CONFIRMAÇÃO À VISTA (30/12, navegador real: «Programar os sem data»
    # escondia o bloco e a confirmação nascia ~1.600 px abaixo, depois da
    # lista — o dono via só a tabela e os filtros). O `_rp_bloco` DE VERDADE,
    # com a memória dos escritores reais, num duplo que grava a ORDEM do que
    # se desenha: armado o «sem data», «Confirma?» vem antes dos filtros e da
    # lista; e com o filtro vazio, nada armado fica sem «Voltar».
    class _StRp:
        def __init__(s):
            s.session_state, s.ordem = {}, []
        def __getattr__(s, nome):
            def _f(*a, **k):
                s.ordem.append((nome, str(a[0]) if a else str(k.get("label", ""))))
                if nome == "columns":
                    n = a[0] if isinstance(a[0], int) else len(a[0])
                    return [s] * n
                if nome == "selectbox":
                    return list(a[1])[0] if len(a) > 1 and list(a[1]) else None
                if nome == "multiselect":
                    return []
                if nome in ("date_input", "time_input"):
                    return s.session_state.get(k.get("key"))
                return False
            return _f
        def expander(s, *a, **k):
            s.ordem.append(("expander", str(a[0])))
            return contextlib.nullcontext()
    import contextlib
    _st_real, _ed_real = st, _editor_por_id
    _drp = _StRp()
    try:
        globals()["st"] = _drp
        globals()["_editor_por_id"] = lambda *a, **k: _drp.ordem.append(("editor", "lista"))
        _drp.session_state["anu_rp_armado"] = ("sem_data", "Shopee desativação fim de ano 2026",
                                               "01/01/2027 15:00")
        _rp_bloco(_msd, _ag, "Léo")
        _o = [n for n, _ in _drp.ordem]
        _ic = next((i for i, (n, t) in enumerate(_drp.ordem) if n == "warning" and t.startswith("Confirma?")), None)
        _lim = min([i for i, n in enumerate(_o) if n in ("multiselect", "editor")] or [len(_o)])
        ok("reativação: armado o «sem data», a confirmação nasce NO LUGAR do bloco — antes dos filtros e da lista",
           _ic is not None and _ic < _lim and "Voltar" in [t for n, t in _drp.ordem if n == "button"])
        _drp.ordem.clear()
        _drp.session_state.pop("anu_rp_armado")
        _drp.session_state["anu_rp_ops"] = ["operação que não existe"]
        _drp.session_state["anu_rp_armado"] = ("cancelar_op", _op, "")
        _rp_bloco(_msd, _ag, "Léo")
        ok("reativação: com o filtro vazio, o armado ainda mostra «Confirma?» e «Voltar» (nunca preso escondido)",
           any(n == "warning" and t.startswith("Confirma?") for n, t in _drp.ordem)
           and "Voltar" in [t for n, t in _drp.ordem if n == "button"])
    finally:
        globals()["st"], globals()["_editor_por_id"] = _st_real, _ed_real
    # POUCO ESTOQUE (21/12): a Reativação tira o anúncio de grupo ativo, e
    # TRAVA sem o estado. Memória pela função que grava (linha_da_memoria).
    import pouco_estoque as _pe
    _t0 = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
    _mem_pe = [dict(zip(_pa.COLUNAS, _pa.linha_da_memoria(
        "Desativação fim de ano 2026", c, {"item": i, "status_antes": "active"}, "Léo", _t0,
        "01/01/2027 15:00"))) for c, i in (("ml2", "MLB1"), ("ml4", "MLB5"))]
    _est_pe = [dict(zip(_pe.COLUNAS, l)) for l in _pe.linhas_do_grupo(
        "PE-1", "Porta 2 Relógio + Jóias", 2, [{"conta": "ml2", "item": "MLB1", "variacao": ""}],
        {("ml2", "MLB1", ""): 2}, "Léo", _t0)]
    ok("Reativação: anúncio do Pouco estoque sai da lista",
       [r["item"] for r in sem_o_pouco_estoque(_mem_pe, _est_pe)[0]] == ["MLB5"]
       and sem_o_pouco_estoque(_mem_pe, _est_pe)[1] == 1)
    ok("Reativação: sem ler os grupos, trava (lista vazia)", sem_o_pouco_estoque(_mem_pe, None) == ([], None))
    ok("sub-aba Pouco estoque no menu", "Pouco estoque" in SUBABAS)
    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
