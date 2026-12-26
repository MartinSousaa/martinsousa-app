"""fluxo_caixa.py — O dinheiro que entrou e saiu, pelo extrato (dono, 18/12, DRE fase 3a).

A DRE diz se a empresa ganhou dinheiro; o fluxo de caixa diz para onde ele
foi. Os dois não batem — e a diferença é a pergunta que esta aba responde.

O QUE É ENTRADA E SAÍDA DE CAIXA
--------------------------------
Os lançamentos dos Extratos (`lancamentos.do_mes`), com três exclusões:

- TRANSFERÊNCIA entre contas próprias, APLICAÇÃO e RESGATE: dinheiro mudando
  de bolso dentro da empresa. O conjunto é o de `favorecidos.NAO_CONSOME_META`
  — um nome, uma resposta. O RENDIMENTO da aplicação, este sim, entra.
- COMPRA NO CARTÃO (`lancamentos.eh_do_cartao`): o caixa sai quando a fatura é
  paga, e o pagamento da fatura já está no extrato do banco. Contar as compras
  também pagaria o cartão duas vezes.
- Nada mais. Entrada sem finalidade aparece como "⚠️ Sem finalidade", e não
  some: dinheiro que ninguém marcou é justamente o que precisa ser olhado.

SALDO NO INÍCIO E NO FIM
------------------------
O Studio ainda não guarda saldo: o extrato traz, mas a importação descarta
(fase 3b). Até lá, a tela mostra Entrou, Saiu e Variação por conta — e diz
que o saldo falta, em vez de inventar um.

Tudo aqui é PURO: quem lê a planilha é `dre.dados`, com cache.
"""
import re
import unicodedata

SEM_FINALIDADE = "⚠️ Sem finalidade"


def _chave(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.upper()).strip()


def _internas():
    """As finalidades que só mudam o dinheiro de bolso. As de `favorecidos`."""
    import favorecidos as _fv
    return {_chave(f) for f in _fv.NAO_CONSOME_META}


def _eh_cartao(l):
    import lancamentos as _lc
    return _lc.eh_do_cartao(l)


def _valor(l):
    try:
        return float(l.get("valor") or 0)
    except (TypeError, ValueError):
        return 0.0


def classificar(l, internas=None):
    """'fora' | 'entrada' | 'saida', e o rótulo da linha. Pura."""
    internas = _internas() if internas is None else internas
    v = _valor(l)
    if not v or _eh_cartao(l):
        return "fora", ""
    fin = _chave(l.get("finalidade"))
    if fin in internas:
        if v > 0 and "RENDIMENT" in _chave(l.get("descricao")):
            return "entrada", "RENDIMENTO DE APLICAÇÃO"
        return "fora", ""
    rot = str(l.get("finalidade") or "").strip().upper()
    if not rot or rot in ("—", "-"):
        rot = SEM_FINALIDADE
    return ("entrada" if v > 0 else "saida"), rot


def fluxo(lancamentos, contas=None):
    """O fluxo do período. Pura.

    {"entrou", "saiu", "por_conta": {conta: {"entrou", "saiu"}},
     "origem": {rótulo: R$}, "destino": {rótulo: R$},
     "linhas": {("entrada"|"saida", rótulo): [lançamento]},
     "por_mes": {"AAAA-MM": {"entrou", "saiu"}}, "fora": n}

    `contas`: só estas (o seletor). None = todas."""
    import lancamentos as _lc
    internas = _internas()
    r = {"entrou": 0.0, "saiu": 0.0, "por_conta": {}, "origem": {}, "destino": {},
         "linhas": {}, "por_mes": {}, "fora": 0}
    for l in lancamentos or []:
        conta = str(l.get("conta") or "").strip() or "(sem conta)"
        if contas is not None and conta not in contas:
            continue
        lado, rot = classificar(l, internas)
        if lado == "fora":
            r["fora"] += 1
            continue
        v = abs(_valor(l))
        pc = r["por_conta"].setdefault(conta, {"entrou": 0.0, "saiu": 0.0})
        pm = r["por_mes"].setdefault(_lc.mes_de(l) or "?", {"entrou": 0.0, "saiu": 0.0})
        alvo = r["origem"] if lado == "entrada" else r["destino"]
        chave = "entrou" if lado == "entrada" else "saiu"
        r[chave] += v
        pc[chave] += v
        pm[chave] += v
        alvo[rot] = alvo.get(rot, 0.0) + v
        r["linhas"].setdefault((lado, rot), []).append(l)
    arred = lambda d: {k: round(v, 2) for k, v in sorted(d.items(), key=lambda kv: -kv[1])}
    r["entrou"], r["saiu"] = round(r["entrou"], 2), round(r["saiu"], 2)
    r["origem"], r["destino"] = arred(r["origem"]), arred(r["destino"])
    r["por_conta"] = {c: {k: round(v, 2) for k, v in d.items()} for c, d in sorted(r["por_conta"].items())}
    r["por_mes"] = {m: {k: round(v, 2) for k, v in d.items()} for m, d in sorted(r["por_mes"].items())}
    return r


def contas(lancamentos):
    """As contas de banco do período (as do cartão ficam de fora). Pura."""
    return sorted({str(l.get("conta") or "").strip() for l in lancamentos or []
                   if str(l.get("conta") or "").strip() and not _eh_cartao(l)})


def periodo(ano, m_ini, m_fim, hoje):
    """(primeiro dia, último dia) do Fluxo — o último não passa de hoje. Pura."""
    import calendar
    from datetime import date
    ini = date(int(ano), int(m_ini), 1)
    fim = date(int(ano), int(m_fim), calendar.monthrange(int(ano), int(m_fim))[1])
    return ini, min(fim, hoje) if hoje >= ini else fim


def conferencia_saldo(lancamentos, contas_sel, sd):
    """O saldo do BANCO contra o que o Studio LEU (DRE 3b, 25/12). Pura.

    (variação do saldo, movimento lido, diferença), ou None sem os dois
    saldos. O movimento lido é TODA linha de banco das contas — inclusive a
    transferência entre contas, que o fluxo deixa de fora mas que mexe no
    saldo de cada uma. Diferença diferente de zero é lançamento que o Studio
    não tem (Forma 10: medir o que leu contra o que a fonte tem).
    """
    if not sd or sd.get("inicio") is None or sd.get("fim") is None:
        return None
    sel = set(contas_sel or [])
    mov = round(sum(_valor(l) for l in lancamentos or []
                    if not _eh_cartao(l) and (not sel or str(l.get("conta") or "").strip() in sel)), 2)
    var = round(sd["fim"] - sd["inicio"], 2)
    return var, mov, round(var - mov, 2)


def lucro_x_caixa(lucro, f):
    """(geração de caixa, diferença para o lucro, onde costuma estar). Pura.

    A diferença não é erro: venda feita e ainda não recebida (a receber),
    mercadoria paga e ainda não vendida (estoque), parcela de empréstimo
    (principal sai do caixa e não é despesa), retirada dos sócios."""
    gera = round(f["entrou"] - f["saiu"], 2)
    dif = round(gera - float(lucro or 0), 2)
    onde = []
    for rot in ("MERCADORIA", "NÃO OPERACIONAL", "EMPRESTIMO PRONAMP"):
        v = f["origem"].get(rot) or f["destino"].get(rot)
        if v:
            onde.append((rot, v))
    return gera, dif, onde


if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # Lançamentos na forma de `lancamentos.do_mes` — contas, descrições e
    # finalidades copiadas dos Extratos de novembro/2026 (Forma 7).
    def L(conta, data, valor, desc, fin):
        return {"conta": conta, "data": data, "valor": valor, "descricao": desc,
                "finalidade": fin}
    NOV = [
        L("itau-0099659-5", "2026-11-03", 5000.00, "PIX RECEBIDO MERCADO PAGO", "MERCADO LIVRE"),
        L("itau-0099659-5", "2026-11-04", 40.99, "SISPAG ELO CD0004058194", "OUTROS"),
        L("itau-0099659-5", "2026-11-09", -4980.36, "PARCELA GIRO 15/48", "NÃO OPERACIONAL"),
        L("itau-0099659-5", "2026-11-10", 98017.32, "RESGATE APLIC AUT MAIS", "APLICACAO"),
        L("itau-0099659-5", "2026-11-30", 0.66, "RENDIMENTOS REND PAGO APLIC AUT MAIS", "APLICACAO"),
        L("itau-0099275-0", "2026-11-12", 3000.00, "TED RECEBIDA LITTLE GLASS", "TRANSFERENCIA ENTRE CONTAS"),
        L("itau-0099659-5", "2026-11-12", -3000.00, "TED ENVIADA", "TRANSFERENCIA ENTRE CONTAS"),
        L("itau-0099275-0", "2026-11-15", -1200.00, "PIX ENVIADO FORNECEDOR", "MERCADORIA"),
        L("itau-0099275-0", "2026-11-16", 88.10, "PIX RECEBIDO", ""),
        L("cartão · FaturacartaoBusiness_031120260935.pdf", "10-15", -20.52,
          "IOF COMPRA INTERNACIONA", "CUSTO FIXO"),
        L("itau-0099275-0", "2026-11-20", -900.00, "PAGAMENTO FATURA CARTAO", "FATURA DO CARTÃO"),
    ]
    f = fluxo(NOV)
    ok("transferência entre contas, aplicação e resgate ficam fora (e o rendimento entra)",
       f["entrou"] == round(5000 + 40.99 + 0.66 + 88.10, 2)
       and "RENDIMENTO DE APLICAÇÃO" in f["origem"])
    ok("a compra no cartão fica fora; o pagamento da fatura é a saída",
       f["saiu"] == round(4980.36 + 1200 + 900, 2) and "FATURA DO CARTÃO" in f["destino"]
       and "CUSTO FIXO" not in f["destino"])
    ok("entrada sem finalidade aparece, e não some", f["origem"].get(SEM_FINALIDADE) == 88.10)
    ok("por conta: cada conta com o que entrou e saiu",
       f["por_conta"]["itau-0099275-0"] == {"entrou": 88.10, "saiu": 2100.0})
    ok("a soma das contas é o total", round(sum(c["entrou"] for c in f["por_conta"].values()), 2)
       == f["entrou"])
    ok("o seletor de contas filtra", fluxo(NOV, {"itau-0099275-0"})["entrou"] == 88.10)
    ok("as contas do seletor são as de banco, sem a fatura",
       contas(NOV) == ["itau-0099275-0", "itau-0099659-5"])
    ok("cada linha abre com os seus lançamentos",
       len(f["linhas"][("saida", "MERCADORIA")]) == 1)
    g, d, onde = lucro_x_caixa(1000.0, f)
    ok("lucro × caixa: a diferença é caixa − lucro, e diz onde costuma estar",
       g == round(f["entrou"] - f["saiu"], 2) and d == round(g - 1000.0, 2)
       and ("MERCADORIA", 1200.0) in onde)
    ok("mês a mês pelo mês de caixa", list(f["por_mes"]) == ["2026-11"])
    # 3b (25/12): o banco contra o lido conta a transferência entre contas,
    # que o fluxo deixa de fora mas que mexe no saldo de cada conta.
    _cs = [L("itau-0099659-5", "2026-12-18", -1000.0, "PIX ENVIADO", "TRANSFERENCIA ENTRE CONTAS"),
           L("itau-0099659-5", "2026-12-18", 300.0, "PIX RECEBIDO", "MERCADO LIVRE"),
           {"conta": "cartão · final 6777", "data": "2026-12-18", "valor": -50.0,
            "descricao": "LOJA", "finalidade": "OUTROS", "tipo": "fatura 2027-01"}]
    ok("conferência: transferência entra, cartão não; sem saldo, None",
       conferencia_saldo(_cs, ["itau-0099659-5"], {"inicio": 1000.0, "fim": 300.0}) == (-700.0, -700.0, 0.0)
       and conferencia_saldo(_cs, ["itau-0099659-5"], {"inicio": None, "fim": 1.0}) is None)
    from datetime import date as _dt_p
    ok("período: o fim não passa de hoje",
       periodo(2026, 12, 12, _dt_p(2026, 12, 23)) == (_dt_p(2026, 12, 1), _dt_p(2026, 12, 23))
       and periodo(2026, 11, 11, _dt_p(2026, 12, 23))[1] == _dt_p(2026, 11, 30))
    print(f"\nfalhas: {falhas}")
    raise SystemExit(1 if falhas else 0)
