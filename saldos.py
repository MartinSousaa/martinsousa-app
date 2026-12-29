"""saldos.py — o saldo de cada conta, no fim de cada dia (DRE 3b, 21/12).

O Fluxo de caixa mostrava "Saldo no início — falta" e "Saldo no fim — falta":
o Studio lia os lançamentos e jogava fora o saldo que o banco escreve ao lado
deles. Sem o saldo, não há como conferir o extrato contra ele mesmo.

DE ONDE VEM
-----------
· Itaú: as linhas do próprio extrato (`extrato_itau.ler` → `cab["saldos"]`):
  "SALDO ANTERIOR" (o fim do dia anterior ao período), "SALDO TOTAL DISPONÍVEL
  DIA" (o fim de cada dia com movimento) e "SALDO EM CONTA CORRENTE" (o de
  agora, com o dia ainda aberto: PARCIAL).
· Inter: a API, `GET /banking/v2/saldo?dataSaldo=AAAA-MM-DD`, escopo
  extrato.read, 10 chamadas por minuto — conferido na especificação oficial
  (developers.inter.co, swagger-banking, 25/12). Com a data, devolve só o
  `disponivel` daquele dia; em dia não útil vem `dataReferencia`, o último
  dia útil. Quem chama é o `inter_auto`, fora da tela.

A REGRA DE GRAVAR
-----------------
Um valor por (conta, dia). O dia FECHADO vence o parcial; o parcial nunca
apaga um fechado. Gravar o mesmo valor de novo não escreve nada — a tela de
Extratos roda a cada clique enquanto o arquivo está anexado.
"""
from datetime import date, datetime, timedelta, timezone

import streamlit as st

ABA_NOME = "saldos"
COLUNAS = ["conta", "data", "saldo", "fonte", "fechado", "atualizado_em"]
FUSO = timezone(timedelta(hours=-3))
# Saldo de fim de dia vale para os dias seguintes sem movimento (fim de
# semana, feriado). Mais longe que isto, é falta de extrato — e falta se diz.
DIAS_SEM_MOVIMENTO = 5


def _txt_data(v):
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    t = str(v or "").strip()
    if len(t) >= 10 and t[2] == "/" and t[5] == "/":
        return f"{t[6:10]}-{t[3:5]}-{t[0:2]}"
    return t[:10]


def _num(v):
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v or "").strip().replace("R$", "").replace(" ", "")
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _fechado(v):
    return str(v).strip().lower() in ("sim", "true", "1")


def _aba():
    import gspread
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet(ABA_NOME)
    except gspread.WorksheetNotFound:
        # SEM escrever o cabeçalho aqui (25/12): o `gravar` já escreve
        # [COLUNAS] + linhas numa ida só. Escrever o cabeçalho antes custava uma
        # escrita a mais na 1ª importação — e a jornada Extratos conta escritas.
        # A aba vazia lê como [] (`get_all_records`).
        return planilha.add_worksheet(title=ABA_NOME, rows=2000, cols=len(COLUNAS))


def _normalizar(registros):
    fora = []
    for r in registros or []:
        conta, d, v = str(r.get("conta") or "").strip(), _txt_data(r.get("data")), _num(r.get("saldo"))
        if conta and len(d) == 10 and v is not None:
            fora.append({"conta": conta, "data": d, "saldo": round(v, 2),
                         "fonte": str(r.get("fonte") or ""), "fechado": _fechado(r.get("fechado")),
                         "atualizado_em": str(r.get("atualizado_em") or "")})
    return fora


@__import__("pre_leitura").copia(300)
def carregar():
    """Todos os saldos gravados. [] em qualquer falha (bom para desenhar)."""
    try:
        return _normalizar(__import__("sheets").para_ler(_aba).get_all_records())
    except Exception:
        return []


def mesclar(novos, atuais):
    """(linhas finais, quantas mudaram). Pura.

    `novos`: [{"conta", "data", "saldo", "fonte", "fechado"}]. Um por (conta,
    dia); o fechado vence o parcial; igual não conta como mudança.
    """
    por = {(a["conta"], a["data"]): dict(a) for a in _normalizar(atuais)}
    agora = datetime.now(FUSO).strftime("%Y-%m-%d %H:%M")
    mudou = 0
    for n in _normalizar(novos):
        k = (n["conta"], n["data"])
        a = por.get(k)
        if a is not None:
            if a["fechado"] and not n["fechado"]:
                continue                      # parcial não apaga o fechado
            if a["saldo"] == n["saldo"] and a["fechado"] == n["fechado"]:
                continue                      # nada mudou
        por[k] = dict(n, atualizado_em=agora)
        mudou += 1
    return sorted(por.values(), key=lambda x: (x["conta"], x["data"])), mudou


def a_gravar(novos, atuais):
    """Quantos destes mudariam o que está gravado. Pura. É o que a tela usa
    para NÃO ir ao Google a cada clique."""
    return mesclar(novos, atuais)[1]


def gravar(novos):
    """Grava os saldos novos, numa ida só. (quantos mudaram, erro)."""
    try:
        aba = _aba()
        linhas, mudou = mesclar(novos, aba.get_all_records())
        if mudou:
            aba.update([COLUNAS] + [[r["conta"], r["data"], r["saldo"], r["fonte"],
                                     "sim" if r["fechado"] else "", r["atualizado_em"]]
                                    for r in linhas], value_input_option="RAW")
    except Exception as e:
        return 0, str(e)[:200]
    carregar.clear()
    return mudou, ""


def saldo_em(saldos, conta, dia):
    """(saldo no FIM do dia, de que dia ele é) ou (None, ""). Pura.

    O último saldo FECHADO até `dia`, de no máximo DIAS_SEM_MOVIMENTO antes.
    O de `dia` parcial só vale se `dia` é hoje — o dia ainda não fechou.
    """
    alvo = _txt_data(dia)
    if len(alvo) != 10:
        return None, ""
    limite = (date.fromisoformat(alvo) - timedelta(days=DIAS_SEM_MOVIMENTO)).isoformat()
    melhor = None
    for s in saldos or []:
        if s.get("conta") != conta or not (limite <= s.get("data", "") <= alvo):
            continue
        if not s.get("fechado") and s.get("data") != alvo:
            continue
        if melhor is None or (s["data"], s["fechado"]) > (melhor["data"], melhor["fechado"]):
            melhor = s
    return (melhor["saldo"], melhor["data"]) if melhor else (None, "")


def do_periodo(saldos, contas, inicio, fim):
    """{"inicio", "fim", "faltam_inicio", "faltam_fim"} das contas. Pura.

    Início = o fim do dia ANTERIOR ao primeiro dia; fim = o fim do último dia.
    Conta sem saldo entra em `faltam_*`, e o total daquele lado vira None —
    somar só as contas que têm daria um saldo menor do que o de verdade.
    """
    d_ini = (date.fromisoformat(_txt_data(inicio)) - timedelta(days=1)).isoformat()
    d_fim = _txt_data(fim)
    fora = {"inicio": 0.0, "fim": 0.0, "faltam_inicio": [], "faltam_fim": []}
    for c in contas or []:
        for lado, d in (("inicio", d_ini), ("fim", d_fim)):
            v, _ = saldo_em(saldos, c, d)
            if v is None:
                fora[f"faltam_{lado}"].append(c)
            elif fora[lado] is not None:
                fora[lado] = round(fora[lado] + v, 2)
    for lado in ("inicio", "fim"):
        # Sem conta nenhuma, a soma seria R$ 0 — um saldo inventado.
        if fora[f"faltam_{lado}"] or not contas:
            fora[lado] = None
    return fora


def do_itau(cab, conta):
    """Os saldos que `extrato_itau.ler` achou no arquivo, no formato daqui."""
    return [{"conta": conta, "data": d, "saldo": v, "fonte": "itau-arquivo", "fechado": f}
            for d, v, f in (cab or {}).get("saldos") or []]


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    C = "itau-0099659-5"
    _a = [{"conta": C, "data": "2026-11-30", "saldo": 39580.98, "fonte": "itau-arquivo", "fechado": "sim"},
          {"conta": C, "data": "2026-12-23", "saldo": 48467.79, "fonte": "itau-arquivo", "fechado": ""}]
    _l, _n = mesclar([{"conta": C, "data": "2026-12-23", "saldo": 50000.0, "fechado": True},
                      {"conta": C, "data": "2026-11-30", "saldo": 1.0, "fechado": False}], _a)
    _por = {(r["conta"], r["data"]): r for r in _l}
    ok("o fechado vence o parcial, e o parcial não apaga o fechado",
       _n == 1 and _por[(C, "2026-12-23")]["saldo"] == 50000.0
       and _por[(C, "2026-11-30")]["saldo"] == 39580.98)
    ok("o mesmo valor de novo não é mudança (a tela roda a cada clique)",
       a_gravar(_a, _a) == 0)
    _s = _normalizar(_a + [{"conta": C, "data": "2026-12-18", "saldo": "44.183,96", "fechado": "sim"}])
    ok("saldo de sexta vale no domingo (sem movimento)",
       saldo_em(_s, C, "2026-12-20") == (44183.96, "2026-12-18"))
    ok("mais de 5 dias sem saldo é falta, e não o saldo velho",
       saldo_em(_s, C, "2026-12-10") == (None, ""))
    ok("o parcial só vale para o próprio dia",
       saldo_em(_s, C, "2026-12-23") == (48467.79, "2026-12-23")
       and saldo_em(_s + _normalizar([{"conta": C, "data": "2026-12-21", "saldo": 9.0, "fechado": ""}]),
                    C, "2026-12-22") == (44183.96, "2026-12-18"))
    _p = do_periodo(_s, [C], "2026-12-01", "2026-12-18")
    ok("do período: início = fim de 30/11; fim = fim de 18/12",
       _p["inicio"] == 39580.98 and _p["fim"] == 44183.96 and not _p["faltam_inicio"])
    _p2 = do_periodo(_s, [C, "inter-116183837"], "2026-12-01", "2026-12-18")
    ok("sem conta nenhuma, o saldo é falta, e não R$ 0",
       do_periodo(_s, [], "2026-12-01", "2026-12-18")["inicio"] is None)
    ok("conta sem saldo: o total vira None e a conta é dita",
       _p2["inicio"] is None and _p2["faltam_inicio"] == ["inter-116183837"])

    # GRAVAR, numa aba falsa: a primeira grava, a segunda (igual) não escreve.
    class _AbaS:
        def __init__(self):
            self.linhas, self.escritas = [COLUNAS], 0
        def get_all_records(self):
            return [dict(zip(self.linhas[0], l)) for l in self.linhas[1:]]
        def update(self, values, *a, **k):
            self.escritas += 1
            self.linhas = [[str(c) for c in v] for v in values]
    _as = _AbaS()
    _g_aba_s = globals()["_aba"]
    globals()["_aba"] = lambda: _as
    try:
        _cab = {"saldos": [("2026-11-30", 39580.98, True), ("2026-12-23", 48467.79, False)]}
        _n1, _e1 = gravar(do_itau(_cab, C))
        _n2, _e2 = gravar(do_itau(_cab, C))
    finally:
        globals()["_aba"] = _g_aba_s
    ok("gravar: a primeira vez grava 2; a mesma de novo não escreve nada",
       (_n1, _e1, _n2, _e2) == (2, "", 0, "") and _as.escritas == 1
       and {(r["data"], r["fechado"]) for r in _normalizar(_as.get_all_records())}
       == {("2026-11-30", True), ("2026-12-23", False)})
    # A 1ª IMPORTAÇÃO, sem a aba: criar + gravar = UMA escrita (25/12). A
    # jornada Extratos conta as escritas do arrastar; o cabeçalho escrito na
    # criação era uma a mais.
    import gspread as _gs
    import sheets as _sh_s

    class _AbaNova(_AbaS):
        def __init__(self):
            super().__init__()
            self.linhas = []

        def append_row(self, r, *a, **k):
            self.escritas += 1
            self.linhas.append(list(r))

    class _Plan:
        def __init__(self):
            self.aba = None

        def worksheet(self, nome):
            if self.aba is None:
                raise _gs.WorksheetNotFound(nome)
            return self.aba

        def add_worksheet(self, title, rows=0, cols=0, **k):
            self.aba = _AbaNova()
            return self.aba
    _pl = _Plan()
    _g_pl = _sh_s.planilha
    try:
        _sh_s.planilha = lambda *a, **k: _pl
        _n3, _e3 = gravar(do_itau({"saldos": [("2026-11-30", 39580.98, True)]}, C))
    finally:
        _sh_s.planilha = _g_pl
    ok("1ª importação: a aba nasce e o saldo grava em UMA escrita, com o cabeçalho",
       (_n3, _e3) == (1, "") and _pl.aba.escritas == 1 and _pl.aba.linhas[0] == COLUNAS)
    ok("a data do banco (dd/mm/aaaa) e a do Studio dão o mesmo dia",
       _txt_data("30/11/2026") == _txt_data(date(2026, 11, 30)) == "2026-11-30")

    print(f"\nfalhas: {falhas}")
    sys.exit(1 if falhas else 0)
