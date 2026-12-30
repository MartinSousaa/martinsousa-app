# -*- coding: utf-8 -*-
"""Faltas e atrasos NÃO JUSTIFICÁVEIS — o registro, ocorrência a ocorrência.

Dono, 11/12: a meta individual passa a cobrar falta e atraso sem motivo
previsto, e o lançamento é **por ocorrência**, não um número no mês:

    «Sobre os atrasos não justificáveis, eu preciso poder lançar como uma
    falta não justificável, isso será decidido internamente, logo, a meta
    deva se chamar Falta/Atraso não Justificável.»

POR QUE UMA ABA, E NÃO O CAMPO DA CONFIGURAÇÃO. A advertência é um número
digitado por mês (`cfg["adv_<user>"]`), e seria o caminho mais curto — mas
`metas_config.carregar_config` converte TODO valor com `float()` e descarta o
que não for número (`metas_config.py:388`). Uma lista de ocorrências gravada
ali sumiria em silêncio, que é o pior jeito de sumir. Data e motivo pedem
linha própria.

A META SÓ VALE DE JANEIRO/2027 EM DIANTE (dono, 11/12: «somente a partir de
janeiro»). Antes disso o critério não é medido — e não medido NÃO reprova,
que é a regra desta base. Sem esta trava, estrear a meta puniria todo mundo
por dezembro, um mês em que a regra não existia.
"""

from datetime import date, datetime


def _agora():
    """O relógio de Brasília. NUNCA `datetime.now()`.

    O container do Railway roda em UTC: `datetime.now()` sai 3h adiantado e,
    depois das 21h, vira o dia — a ocorrência lançada numa segunda à noite
    seria gravada como terça, e o id dela nasceria no dia errado."""
    # SEM RESERVA. A primeira versão caía em `datetime.now()` quando o import
    # falhasse, e o `checar_alcance` reprovou com razão: a reserva silenciosa
    # grava a hora errada sem ninguém ver. Relógio errado é pior que erro —
    # erro alguém conserta.
    import placar_core as _pc
    return _pc.agora_br()

ABA = "ocorrencias_meta"
COLUNAS = ("id", "ano", "mes", "usuario", "data", "tipo", "motivo",
           "lancado_por", "lancado_em")

# Os dois tipos, e o rótulo de cada um na tela.
TIPOS = {"falta": "Falta não justificável",
         "atraso": "Atraso não justificável"}

# O primeiro mês em que o critério é medido.
MES_INICIAL = (2027, 1)


def vale_no_mes(ano, mes):
    """O critério é medido neste mês? Puro."""
    try:
        return (int(ano), int(mes)) >= MES_INICIAL
    except (TypeError, ValueError):
        return False


def _novo_id(hoje=None):
    d = hoje or _agora()
    return d.strftime("%Y%m%d%H%M%S%f")[:18]


def normalizar(linha):
    """Uma linha da planilha no formato do Studio. Pura.

    Tipo desconhecido vira "falta": a ocorrência existe, e perdê-la por causa
    do rótulo seria apagar lançamento do gestor."""
    d = {c: str((linha or {}).get(c, "") or "").strip() for c in COLUNAS}
    if d["tipo"] not in TIPOS:
        d["tipo"] = "falta"
    for c in ("ano", "mes"):
        try:
            d[c] = int(float(d[c]))
        except (TypeError, ValueError):
            d[c] = 0
    return d


def do_mes(linhas, ano, mes):
    """{usuario: [ocorrência]} do mês pedido. Pura."""
    fora = {}
    for l in linhas or []:
        d = normalizar(l)
        if d["ano"] == int(ano) and d["mes"] == int(mes) and d["usuario"]:
            fora.setdefault(d["usuario"], []).append(d)
    for v in fora.values():
        v.sort(key=lambda x: (x["data"], x["id"]))
    return fora


def contar_do_periodo(linhas, meses):
    """{usuario: quantas} somando os meses do período. Pura.

    Mês anterior a `MES_INICIAL` entra com ZERO — não é "sem ocorrência", é
    "a meta ainda não existia". Os dois dão o mesmo número aqui de propósito:
    quem decide se o critério APARECE é `vale_no_mes`, no apurador."""
    fora = {}
    for ano, mes in meses or []:
        if not vale_no_mes(ano, mes):
            continue
        for u, lst in do_mes(linhas, ano, mes).items():
            fora[u] = fora.get(u, 0) + len(lst)
    return fora


def rotulo(oc):
    """"08/01 · Falta não justificável — motivo". Puro."""
    d = normalizar(oc)
    _dt = d["data"]
    _br = f"{_dt[8:10]}/{_dt[5:7]}" if len(_dt) >= 10 else _dt
    _t = TIPOS.get(d["tipo"], d["tipo"])
    return f"{_br} · {_t}" + (f" — {d['motivo']}" if d["motivo"] else "")


# ── Planilha ────────────────────────────────────────────────────────────────

def _aba():
    import gspread
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet(ABA)
    except gspread.WorksheetNotFound:
        nova = planilha.add_worksheet(title=ABA, rows=2000, cols=len(COLUNAS))
        nova.append_row(list(COLUNAS), value_input_option="RAW")
        return nova


def ler():
    """Todas as linhas da aba. Lista vazia em qualquer falha — o registro não
    pode derrubar a apuração, e apuração sem ele mostra o critério como não
    medido, que não reprova ninguém."""
    try:
        return [normalizar(r) for r in __import__("sheets").para_ler(_aba).get_all_records()]
    except Exception:
        return []


def registrar(usuario, data, tipo, motivo, lancado_por, hoje=None):
    """Grava uma ocorrência. Devolve o id, ou "" se não deu."""
    d = data.isoformat() if hasattr(data, "isoformat") else str(data or "")
    if not usuario or len(d) < 10 or tipo not in TIPOS:
        return ""
    ident = _novo_id(hoje)
    try:
        _aba().append_row(
            [ident, int(d[:4]), int(d[5:7]), str(usuario), d, tipo,
             str(motivo or ""), str(lancado_por or ""),
             (hoje or _agora()).strftime("%Y-%m-%d %H:%M")],
            value_input_option="RAW")
    except Exception:
        return ""
    return ident


def remover(ident):
    """Apaga a linha da ocorrência. True se apagou."""
    if not str(ident or "").strip():
        return False
    try:
        aba = _aba()
        for i, r in enumerate(aba.get_all_records(), start=2):
            if str(r.get("id", "")).strip() == str(ident).strip():
                aba.delete_rows(i)
                return True
    except Exception:
        return False
    return False


if __name__ == "__main__":
    import inspect as _insp
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # A TRAVA DE JANEIRO, que é a regra do dono e não um detalhe.
    ok("a meta só vale de janeiro/2027 em diante",
       vale_no_mes(2027, 1) and vale_no_mes(2027, 5) and vale_no_mes(2028, 1)
       and not vale_no_mes(2026, 12) and not vale_no_mes(2026, 1))
    ok("mês inválido não derruba e não liga a meta",
       not vale_no_mes(None, None) and not vale_no_mes("x", "y"))

    _l = [
        {"id": "1", "ano": 2027, "mes": 1, "usuario": "bia",
         "data": "2027-01-08", "tipo": "falta", "motivo": "sem aviso"},
        {"id": "2", "ano": 2027, "mes": 1, "usuario": "bia",
         "data": "2027-01-20", "tipo": "atraso", "motivo": ""},
        {"id": "3", "ano": 2027, "mes": 1, "usuario": "ana",
         "data": "2027-01-05", "tipo": "falta", "motivo": ""},
        {"id": "4", "ano": 2026, "mes": 12, "usuario": "bia",
         "data": "2026-12-09", "tipo": "falta", "motivo": "antes da regra"},
    ]
    _m = do_mes(_l, 2027, 1)
    ok("do_mes separa por pessoa e ordena por data",
       list(_m) == ["bia", "ana"] or set(_m) == {"bia", "ana"})
    ok("do_mes traz as duas da Bia, na ordem da data",
       [o["data"] for o in _m["bia"]] == ["2027-01-08", "2027-01-20"])
    # DEZEMBRO NÃO CONTA, e isto é o pedido do dono — não um efeito colateral.
    ok("o mês anterior a janeiro/2027 não entra na contagem",
       contar_do_periodo(_l, [(2026, 12), (2027, 1)]) == {"bia": 2, "ana": 1})
    ok("período inteiro antes de janeiro conta zero para todo mundo",
       contar_do_periodo(_l, [(2026, 11), (2026, 12)]) == {})
    # TIPO DESCONHECIDO NÃO APAGA A OCORRÊNCIA: ela foi lançada pelo gestor.
    ok("tipo fora da lista vira falta, e a ocorrência não some",
       normalizar({"tipo": "ferias", "usuario": "bia"})["tipo"] == "falta")
    ok("o rótulo sai em dd/mm, com o tipo e o motivo",
       rotulo(_l[0]) == "08/01 · Falta não justificável — sem aviso"
       and rotulo(_l[1]) == "20/01 · Atraso não justificável")
    # GRAVAÇÃO SEM PLANILHA NÃO EXPLODE, e recusa o que não dá para gravar.
    ok("registrar recusa entrada incompleta antes de ir à planilha",
       registrar("", "2027-01-08", "falta", "", "leo") == ""
       and registrar("bia", "", "falta", "", "leo") == ""
       and registrar("bia", "2027-01-08", "ferias", "", "leo") == "")
    ok("remover sem id não vai à planilha", remover("") is False)
    ok("as colunas e os tipos estão fechados",
       COLUNAS[0] == "id" and set(TIPOS) == {"falta", "atraso"})
    # A DATA DE ESTREIA VIVE AQUI, e em um lugar só: quem precisa dela
    # pergunta a `vale_no_mes`, nunca escreve 2027 no próprio arquivo.
    ok("MES_INICIAL é janeiro/2027, e é a única data escrita",
       MES_INICIAL == (2027, 1)
       and vale_no_mes(*MES_INICIAL)
       and not vale_no_mes(MES_INICIAL[0], MES_INICIAL[1] - 1))
    # O RELÓGIO É O DE BRASÍLIA. O container roda em UTC, e `datetime.now()`
    # grava a ocorrência da noite de segunda como terça.
    # POR AST, E NÃO POR TEXTO. A primeira versão procurava a string
    # "datetime.now()" e reprovou ao encontrá-la no COMENTÁRIO que explica por
    # que ela não pode ser usada — guarda que varre texto se encontra a si
    # mesma, que é a Forma 2 nesta base.
    import ast as _ast
    def _chama_now(fn):
        for _no in _ast.walk(_ast.parse(_insp.getsource(fn).lstrip())):
            if (isinstance(_no, _ast.Call)
                    and isinstance(_no.func, _ast.Attribute)
                    and _no.func.attr == "now"):
                return True
        return False

    ok("o carimbo da ocorrência usa o fuso do Brasil, não o do container",
       "_agora()" in _insp.getsource(registrar)
       and not any(_chama_now(f) for f in (registrar, _novo_id, _agora))
       and "agora_br" in _insp.getsource(_agora))
    # A PLANILHA FICA SÓ EM `_aba`: as funções puras acima não a tocam, e é
    # por isso que elas são testáveis sem rede.
    ok("só `_aba`, `ler`, `registrar` e `remover` falam com a planilha",
       all("_aba(" not in _insp.getsource(f)
           for f in (do_mes, contar_do_periodo, normalizar, rotulo,
                     vale_no_mes, _novo_id))
       and ("_aba(" in _insp.getsource(ler) or "para_ler(_aba)" in _insp.getsource(ler)))

    print(f"falhas: {falhas}")
    raise SystemExit(1 if falhas else 0)
