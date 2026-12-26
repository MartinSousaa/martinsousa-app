"""torneiras.py — O que foi gasto e podia ser evitado (dono, 18/12, DRE fase 2).

"🚰 Torneiras abertas": cada linha é dinheiro que saiu por um motivo que tem
conserto, do maior para o menor, com o mês anterior ao lado e a coluna «O que
fecha». Tudo aqui é PURO: quem lê a planilha é `dre.dados`, uma vez, com
cache; estas funções só somam o que receberam.

DADO QUE NÃO EXISTE NÃO É ZERO
------------------------------
Torneira sem fonte volta com `valor=None` e o motivo em `falta`. A tela
escreve "falta fonte"/"falta marcar", nunca R$ 0 — zero diria "esta torneira
está fechada", e ninguém mediu isso.

AS TORNEIRAS DESTA FASE (2a)
----------------------------
1  Imposto pago em venda devolvida SEM NF de devolução: valor × alíquota do
   Simples do MÊS DA VENDA (NF ÷ FAT TOTAL da BASE naquele mês). No Simples a
   alíquota efetiva é uma por mês; a BASE não tem pedido para casar linha a
   linha, e não precisa.
2  Devolução CULPA NOSSA: o frete das devoluções com frete > 0
   (`devolucoes.culpa_nossa`, regra do dono), por motivo.
5  Taxa de antecipação do Mercado Pago: falta fonte (o Studio não lê).
6  Perdas de estoque: quebra, descarte e doação a custo (`estoque.baixas_do_mes`).
7  Juros, multas e IOF: o MESMO número do resultado financeiro da DRE.
8  Assinaturas sem uso: falta fonte (o Studio não registra uso).
9  Informativo, FORA do total: devolução que não foi culpa nossa.
As torneiras 3 (ociosidade acima da folga) e 4 (retrabalho) vêm na fase 2b:
dependem da linha do tempo do Trello, que é pesada e roda no clique.

FASE 2B (25/12)
---------------
3  Ociosidade ACIMA da folga do dia × o valor da hora de cada pessoa. A
   ociosidade é a MESMA da Análise de Metas (`relogio_ponto.
   get_ociosidade_mes`, que já desconta a folga diária); o valor da hora é o
   do holerite (`folha_mes.valor_da_hora`).
4  Retrabalho: o tempo medido nos cartões das colunas de correção × o valor
   da hora de quem estava no cartão. As colunas são as de COLUNAS_RETRABALHO,
   cada uma em linha própria no detalhe.
Quem não tem salário cadastrado fica FORA da soma e é dito pelo nome em
`falta` — a torneira não sai menor calada.
"""


def _num(v):
    """O MESMO leitor de número das devoluções (Forma 5: um nome, uma resposta)."""
    import devolucoes as _dv
    return _dv.num(v)


def _centavos(v):
    """O MESMO arredondamento da DRE (`dre._r2`, meio centavo para cima): as
    torneiras somam junto com o lucro dela, e duas regras de centavo fariam
    os dois números discordarem no último dígito."""
    import dre as _dre
    return _dre._r2(v)


def _ano_mes(txt):
    """(ano, mês) de 'AAAA-MM-DD', ou None."""
    t = str(txt or "")[:7]
    try:
        a, m = t.split("-")
        return int(a), int(m)
    except ValueError:
        return None


def _no_periodo(dev, periodo):
    return _ano_mes(dev.get("data_solic")) in periodo


def imposto_sem_nf(devs, periodo, aliquota):
    """Torneira 1. `aliquota`: {(ano, mês): NF÷FAT}. Pura.

    Devolve {"valor", "itens": [(pedido, produto, valor, aliq, imposto)],
    "sem_aliquota": n}. Devolução cuja venda caiu num mês SEM alíquota (BASE
    sem venda) fica fora do valor e é contada em `sem_aliquota`."""
    itens, sem = [], 0
    for d in devs or []:
        if not _no_periodo(d, periodo) or str(d.get("nf_devolucao") or "").strip():
            continue
        mes = _ano_mes(d.get("data_venda")) or _ano_mes(d.get("data_solic"))
        a = (aliquota or {}).get(mes)
        if a is None:
            sem += 1
            continue
        v = _num(d.get("valor"))
        itens.append((str(d.get("pedido") or ""), str(d.get("produto") or ""), _centavos(v),
                      a, _centavos(v * a)))
    itens.sort(key=lambda x: -x[4])
    return {"valor": _centavos(sum(x[4] for x in itens)), "itens": itens, "sem_aliquota": sem}


def culpa(devs, periodo, nossa=True):
    """Torneira 2 (nossa=True) e a 9, informativa (nossa=False). Pura.

    {"valor": frete (2) ou valor devolvido (9), "n", "por_motivo": {motivo: R$}}"""
    por, n, tot = {}, 0, 0.0
    for d in devs or []:
        if not _no_periodo(d, periodo):
            continue
        frete = _num(d.get("frete"))
        if (frete > 0) != nossa:
            continue
        v = frete if nossa else _num(d.get("valor"))
        m = str(d.get("motivo") or "").strip() or "(em branco)"
        por[m] = _centavos(por.get(m, 0.0) + v)
        tot += v
        n += 1
    return {"valor": _centavos(tot), "n": n,
            "por_motivo": dict(sorted(por.items(), key=lambda kv: -kv[1]))}


def perdas(baixas):
    """Torneira 6. `baixas`: [estoque.baixas_do_mes(...)] de cada mês. Pura."""
    por = {}
    for b in baixas or []:
        for m, v in (b or {}).get("por_motivo", {}).items():
            por[m] = _centavos(por.get(m, 0.0) + float(v or 0))
    return {"valor": _centavos(sum(por.values())), "por_motivo": por}


SEM_FONTE_ANTECIPACAO = "falta fonte: o Studio não lê a antecipação do Mercado Pago"
SEM_FONTE_ASSINATURA = ("falta fonte: o Studio não registra o uso das assinaturas "
                        "(falta a coluna «último uso» no cadastro)")
# 25/12: a leitura existe, mas só roda no clique (Trello + ponto são pesados).
NO_CLIQUE = "clique em «Medir ociosidade e retrabalho»: lê o Trello e o ponto"
# As colunas de correção. O próprio Studio já chama a de fotos de retrabalho
# (`placar_core`: correcao_concl, "CORREÇÃO DE FOTOS: 0 PONTOS").
COLUNAS_RETRABALHO = ("CORREÇÕES/RETRABALHOS: 0 PONTOS", "CORREÇÃO DE FOTOS: 0 PONTOS")


def _custo(minutos, vh):
    return _centavos(float(minutos or 0) / 60.0 * float(vh or 0))


def trabalho(meses, ocio, valor_hora, eh_retrabalho):
    """(torneira 3, torneira 4), as duas no formato de `montar`. Pura.

    `meses`: [((ano, mes), d)] com `d["tempo_membro_lista"]` de
    `placar_core._processar`; `ocio`: {(ano, mes): {username: minutos acima da
    folga}}; `valor_hora`: {(ano, mes): {username: R$/h}}; `eh_retrabalho`:
    função que diz se a coluna é de correção (`placar_core.coluna_em`).
    """
    o_val, o_det, r_val, r_det, sem = 0.0, {}, 0.0, {}, set()
    for ym, d in meses or []:
        vh = (valor_hora or {}).get(ym) or {}
        for u, minutos in ((ocio or {}).get(ym) or {}).items():
            if not minutos:
                continue
            if not vh.get(u):
                sem.add(u)
                continue
            c = _custo(minutos, vh[u])
            o_val += c
            o_det[u] = _centavos(o_det.get(u, 0.0) + c)
        for u, por_col in ((d or {}).get("tempo_membro_lista") or {}).items():
            for col, ts in (por_col or {}).items():
                if not eh_retrabalho(col):
                    continue
                m = sum(float(t or 0) for t in ts or [])
                if not m:
                    continue
                if not vh.get(u):
                    sem.add(u)
                    continue
                c = _custo(m, vh[u])
                r_val += c
                k = f"{col} · {u}"
                r_det[k] = _centavos(r_det.get(k, 0.0) + c)
    falta = (f"sem salário cadastrado, fora da soma: {', '.join(sorted(sem))}" if sem else "")
    return ({"valor": _centavos(o_val), "falta": falta, "detalhe": o_det},
            {"valor": _centavos(r_val), "falta": falta, "detalhe": r_det})


def montar(devs, periodo, aliquota, baixas, juros):
    """As torneiras do período, maior primeiro; as sem fonte no fim. Pura.

    [{"n", "nome", "valor" (None = sem dado), "falta", "fecha", "detalhe",
      "informativo"}]"""
    t1 = imposto_sem_nf(devs, periodo, aliquota)
    t2 = culpa(devs, periodo, True)
    t6 = perdas(baixas)
    t9 = culpa(devs, periodo, False)
    falta1 = (f"{t1['sem_aliquota']} devolução(ões) de mês sem venda na BASE ficaram fora"
              if t1["sem_aliquota"] else "")
    lista = [
        {"n": 1, "nome": "Imposto pago em venda devolvida sem NF de devolução",
         "valor": t1["valor"], "falta": falta1, "detalhe": t1["itens"],
         "fecha": "Emitir a NF de devolução — o imposto volta."},
        {"n": 2, "nome": "Devolução culpa nossa (frete)", "valor": t2["valor"], "falta": "",
         "detalhe": t2["por_motivo"],
         "fecha": "Conferir produto, cor e embalagem antes de enviar."},
        {"n": 3, "nome": "Ociosidade acima da folga", "valor": None, "falta": NO_CLIQUE,
         "detalhe": {}, "fecha": "Cartão rodando enquanto o ponto está batido."},
        {"n": 4, "nome": "Retrabalho", "valor": None, "falta": NO_CLIQUE, "detalhe": {},
         "fecha": "Revisar antes de entregar: retrabalho é a mesma hora paga duas vezes."},
        {"n": 5, "nome": "Taxa de antecipação de recebíveis (Mercado Pago)", "valor": None,
         "falta": SEM_FONTE_ANTECIPACAO, "detalhe": {},
         "fecha": "Antecipar só quando o caixa pedir."},
        {"n": 6, "nome": "Perdas de estoque", "valor": t6["valor"], "falta": "",
         "detalhe": t6["por_motivo"], "fecha": "Embalar e armazenar melhor; ver o motivo maior."},
        {"n": 7, "nome": "Juros, multas e IOF", "valor": None if juros is None else _centavos(juros),
         "falta": "" if juros is not None else "não li os Extratos", "detalhe": {},
         "fecha": "Pagar no vencimento; evitar o cheque especial."},
        {"n": 8, "nome": "Assinaturas sem uso nos últimos 60 dias", "valor": None,
         "falta": SEM_FONTE_ASSINATURA, "detalhe": {}, "fecha": "Cancelar o que ninguém usa."},
    ]
    for t in lista:
        t["informativo"] = False
    info = {"n": 9, "nome": "Informativo: devolução que não foi culpa nossa (arrependimento)",
            "valor": t9["valor"], "falta": "", "detalhe": t9["por_motivo"],
            "fecha": "Fora do total: não tinha conserto do nosso lado.", "informativo": True}
    return _ordenar(lista + [info])


def _ordenar(lista):
    """Maior primeiro; as sem fonte depois; o informativo no fim. Pura.
    UMA ordem: `montar` e `com_trabalho` passam por aqui."""
    info = [t for t in lista if t.get("informativo")]
    resto = [t for t in lista if not t.get("informativo")]
    medidas = sorted([t for t in resto if t["valor"] is not None], key=lambda t: -t["valor"])
    return medidas + [t for t in resto if t["valor"] is None] + info


def com_trabalho(lista, trab):
    """A lista com as torneiras 3 e 4 MEDIDAS no lugar da falta, reordenada.
    `trab` é o par de `trabalho`. Pura — não muda a lista recebida (ela vem
    do cache da DRE)."""
    novas = [dict(t) for t in lista or []]
    for t in novas:
        if t["n"] in (3, 4) and trab is not None:
            t.update(trab[t["n"] - 3])
    return _ordenar(novas)


def total(lista):
    """Só o que foi medido, sem o informativo. None quando nada foi medido."""
    vs = [t["valor"] for t in lista or [] if t["valor"] is not None and not t["informativo"]]
    return _centavos(sum(vs)) if vs else None


def periodo_anterior(ano, m_ini, m_fim):
    """O período de mesmo tamanho logo antes. Pura."""
    n = m_fim - m_ini + 1
    out = []
    a, m = ano, m_ini
    for _ in range(n):
        m -= 1
        if m == 0:
            a, m = a - 1, 12
        out.append((a, m))
    return sorted(out)


if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # Devoluções na forma de `devolucoes.normalizar` (as COLUNAS de lá: datas
    # AAAA-MM-DD, valor e frete número, nf_devolucao texto), com o pior nome
    # real da equipe (Regra 13).
    def D(solic, venda, valor, frete=0.0, nf="", motivo="PRODUTO DANIFICADO",
          pedido="2000014591099729", produto="Porta 2 Relógio + Jóias"):
        return {"data_solic": solic, "data_venda": venda, "valor": valor, "frete": frete,
                "nf_devolucao": nf, "motivo": motivo, "pedido": pedido, "produto": produto}
    NOV = {(2026, 11)}
    devs = [D("2026-11-05", "2026-10-28", 200.0, 25.0),              # sem NF, venda de out
            D("2026-11-06", "2026-11-02", 100.0, 0.0, motivo="SE ARREPENDEU DA COMPRA"),
            D("2026-11-07", "2026-11-03", 300.0, 30.0, nf="12345"),  # COM NF: não é torneira 1
            D("2026-11-08", "2025-01-10", 80.0, 0.0),                # mês sem alíquota
            D("2026-12-01", "2026-11-20", 999.0, 99.0)]              # fora do período
    ALQ = {(2026, 10): 0.06, (2026, 11): 0.065}
    t1 = imposto_sem_nf(devs, NOV, ALQ)
    ok("torneira 1: só sem NF, alíquota do MÊS DA VENDA, fora do período fica fora",
       t1["valor"] == round(200 * 0.06 + 100 * 0.065, 2) and len(t1["itens"]) == 2)
    ok("torneira 1: venda de mês sem alíquota é contada, e não vira zero calado",
       t1["sem_aliquota"] == 1)
    t2 = culpa(devs, NOV)
    ok("torneira 2: o frete de quem teve frete (regra do dono), por motivo",
       t2["valor"] == 55.0 and t2["n"] == 2 and t2["por_motivo"]["PRODUTO DANIFICADO"] == 55.0)
    t9 = culpa(devs, NOV, nossa=False)
    ok("torneira 9: arrependimento é o VALOR devolvido, e não entra no total",
       t9["valor"] == 180.0 and t9["n"] == 2)
    BX = [{"por_motivo": {"quebra": 40.0, "descarte": 10.0, "doacao": 0.0}}]
    lista = montar(devs, NOV, ALQ, BX, 19.80)
    ok("maior primeiro; sem fonte no fim; informativo por último",
       [t["n"] for t in lista][:4] == [2, 6, 7, 1] and lista[-1]["n"] == 9
       and all(t["valor"] is None for t in lista[4:-1]))
    ok("sem fonte é None com o motivo, nunca R$ 0",
       all(t["falta"] for t in lista if t["valor"] is None))
    ok("o total soma o medido e deixa o informativo de fora",
       total(lista) == round(t1["valor"] + 55.0 + 50.0 + 19.80, 2))
    ok("Extrato não lido: a torneira 7 é None, e não zero",
       next(t for t in montar(devs, NOV, ALQ, BX, None) if t["n"] == 7)["valor"] is None)
    ok("nada medido: o total é None", total([{"valor": None, "informativo": False}]) is None)
    ok("período anterior: nov → out; jan a mar → out a dez do ano anterior",
       periodo_anterior(2026, 11, 11) == [(2026, 10)]
       and periodo_anterior(2026, 1, 3) == [(2025, 10), (2025, 11), (2025, 12)])
    ok("valor em texto brasileiro também lê", _num("1.234,56") == 1234.56 and _num(12.5) == 12.5)
    # 2b (25/12): antes do clique, o convite; depois, o valor no lugar.
    _l2 = montar([], {(2026, 12)}, {}, [], 10.0)
    ok("2b: antes do clique, ociosidade e retrabalho dizem como medir",
       all(t["valor"] is None and t["falta"] == NO_CLIQUE for t in _l2 if t["n"] in (3, 4)))
    _c2 = com_trabalho(_l2, ({"valor": 50.0, "falta": "", "detalhe": {"a": 50.0}},
                             {"valor": 5.0, "falta": "", "detalhe": {}}))
    ok("2b: com_trabalho põe o valor e reordena (50 > 10 > 5), sem mexer na lista dada",
       [t["n"] for t in _c2 if t["valor"] is not None and not t["informativo"]][:3] == [3, 7, 4]
       and _c2[-1]["informativo"] and next(t for t in _l2 if t["n"] == 3)["valor"] is None)
    ok("2b: as duas colunas de correção, a de fotos inclusive",
       len(COLUNAS_RETRABALHO) == 2 and any("FOTOS" in c for c in COLUNAS_RETRABALHO))

    print(f"\nfalhas: {falhas}")
    raise SystemExit(1 if falhas else 0)
