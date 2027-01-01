"""folha_mes.py — quanto cada colaborador recebe no mês, pelo ponto e pelas metas.

O PEDIDO (dono, 30/10)
----------------------
Dia 30 sai o SALÁRIO, e ele tem de bater com o ponto. No 5º dia útil saem as
METAS. Uma aba para o dono ver quanto paga a cada um, e o mesmo resumo para o
colaborador, no fim do "Meu desempenho".

AS HORAS (as palavras dele)
---------------------------
"O saldo total de horas trabalhadas precisa ser o mesmo que eles precisam
cumprir." Por isso a conta é de HORAS, e não de batidas:

    saldo do mês = trabalhadas + abonadas − devidas      (devidas: 8h por dia
                                                          útil, até ontem)
    banco final  = banco do fim do mês anterior (RHiD) + saldo do mês

Quem não saiu para almoçar e fechou 8h não deve nada — a batida faltando não
desconta. Dia que devia horas consome o banco; sem banco, o banco fica
NEGATIVO, e o colaborador vê o alerta. Se o mês FECHAR negativo:

    desconto = horas negativas × valor da hora
    valor da hora = salário ÷ horas do mês (dias úteis do mês × 8h)

O VALOR DA HORA É DO MÊS (dono, 30/10: "são as horas disponíveis de cada
mês"). Outubro/2026 tem 21 dias úteis no calendário do Studio (feriado de
12/10 fora) = 168h; novembro, 19 = 152h. A hora vale mais no mês curto. O
divisor é o mês INTEIRO mesmo com o mês aberto: dividir pelas horas "até
ontem" faria a hora de quem falta no dia 5 valer quatro vezes mais.

O DOMINGO SÓ ONDE O DONO MARCAR (30/10): "deixe um botão de flegar quando
houver falta do dia inteiro, caso for aplicar a regra do domingo eu flego".
Sem marca, a falta desconta só as 8h dela (que deixam o banco negativo).
Marcada, soma o domingo (salário ÷ 30) daquela semana — Lei 605/49, art. 6º —
uma vez por semana, mesmo com duas faltas marcadas nela. A marca é decisão
dele: vale mesmo com banco cobrindo as horas. Fica na aba `folha_domingo` da
planilha (uma linha por falta marcada), e não na memória: deploy não apaga.

O DOMINGO VIRA PADRÃO EM 2027 (dono, 30/12): «a partir do ano que vem, quando
houver uma falta não justificável, o colaborador perde o dia e o domingo (DSR)
(...) o colaborador que tem banco de horas abate só as horas do dia; o domingo
entra». Toda falta de dia inteiro com DATA a partir de `INICIO_DSR_AUTOMATICO`
já sai com o domingo, sem clique. Ficam de fora, sozinhos: o atestado APROVADO
(`abonos.dia_abonado`), o dia em que o escritório inteiro parou
(`abonos.dia_coletivo`: recesso, emenda, férias coletivas) e o feriado (que já
não vira falta, `ponto_da_pessoa`). O dono DESMARCA caso a caso: a linha da aba
com `descontar` = "nao". Antes de 2027 (dezembro inclusive) vale a marca, como
era: a régua de um mês que passou não muda. Sem conseguir ler os abonos, o
automático NÃO desconta (não dá para saber se havia atestado) e a tela avisa.

Banco positivo só é mostrado (dono: "só mostra o saldo").

O QUE DEPENDE DE CONFIRMAÇÃO FORA DAQUI
---------------------------------------
- O divisor do mês foi decisão do dono (30/10). O padrão da CLT para 40h
  semanais é 200 fixo, com o repouso remunerado dentro; a contabilidade
  confirma qual vai no holerite oficial.
- Banco de horas cobrindo falta exige acordo escrito com o colaborador — o
  dono está alinhando (30/10).

DE ONDE VEM CADA NÚMERO (nada é contado de novo aqui)
----------------------------------------------------
    salário base   colaboradores.folha_clt (com os reajustes do mês)
    horas e abono  analise_metas._pontualidade_do_periodo (a RHiD)
    devidas        analise_metas.horas_devidas_min
    faltas         os dias "sem_batida" de relogio_ponto.pendencia_do_dia
    metas          analise_metas.apuracao_bonus — a mesma do card
"""
from datetime import date

ABA_DOMINGO = "folha_domingo"
# OS AJUSTES DO DONO (09/11): desconto manual, a marca "descontar nas metas"
# e a observação, por pessoa e por mês. Na planilha, e não na memória.
ABA_MANUAL = "folha_manual"
COLUNAS_MANUAL = ["mes", "username", "tipo", "descricao", "valor", "por", "em"]
COLUNAS_DOMINGO = ["mes", "username", "data", "marcado_por", "marcado_em", "descontar"]
# Desde quando a falta de dia inteiro desconta o domingo sem marca (dono, 30/12).
INICIO_DSR_AUTOMATICO = date(2027, 1, 1)
AVISO_DSR_SEM_ABONOS = ("Não consegui ler os atestados e paradas (aba abonos): o domingo "
                        "automático das faltas de 2027 NÃO foi descontado. Confira antes de fechar.")
NIVEIS = (("col", "Coletiva"), ("maxx", "Coletiva MAXX"),
          ("ind", "Individual"), ("ind_maxx", "Individual MAXX"))


def reais(minutos, salario, horas_do_mes_min):
    """O valor em R$ de `minutos` de trabalho: minutos × salário ÷ horas do
    mês, arredondado em CENTAVOS, meio centavo para cima. Pura.

    Conta exata (frações), e não em ponto flutuante: 5h27 × R$ 12,50 dá
    R$ 68,125, que o `round` do Python deixava em 68,12 — o holerite saía um
    centavo diferente da conta feita à mão (30/10). Uma regra só, usada pela
    folha e pelo holerite."""
    from decimal import Decimal, ROUND_HALF_UP
    from fractions import Fraction
    if not horas_do_mes_min:
        return 0.0
    q = Fraction(str(minutos)) * Fraction(str(salario)) / Fraction(str(horas_do_mes_min))
    neg = q < 0
    v = (Decimal(abs(q.numerator)) / Decimal(q.denominator)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(-v if neg else v)


def semanas_com_falta(datas_iso):
    """Quantas semanas (seg–dom) têm ao menos uma falta de dia inteiro. Pura."""
    sem = set()
    for d in datas_iso or []:
        try:
            sem.add(date.fromisoformat(str(d)[:10]).isocalendar()[:2])
        except ValueError:
            continue
    return len(sem)


def valor_da_hora(salario, horas_do_mes_min):
    """O valor da hora: salário ÷ horas do período. Pura.

    UM NOME, UMA RESPOSTA: o holerite (`apurar`) e a DRE (torneiras de
    ociosidade e retrabalho, 2b) leem daqui."""
    salario = float(salario or 0)
    return salario / (float(horas_do_mes_min) / 60) if salario and horas_do_mes_min else 0.0


def horas_do_periodo(ano, mes, jornada=480.0):
    """As horas (em minutos) do período que paga (ano, mes): dias úteis do
    dia 30 ao 29 × jornada — o divisor do valor da hora de `apurar`."""
    ini, fim = periodo(ano, mes)
    return _dias_uteis(ini, fim) * float(jornada or 480.0)


def apurar(salario, trab_min, abono_min, devido_min, banco_anterior_min=0.0,
           faltas_dia_inteiro=(), fechado=False, domingo_nas=(), horas_do_mes_min=None):
    """O salário de uma pessoa no mês. Pura.

    Devolve {"salario","saldo_mes_min","banco_final_min","usado_do_banco_min",
             "negativo_min","valor_hora","desconto_horas","semanas_falta",
             "desconto_domingo","desconto","salario_pagar","fechado"}.
    Mês aberto: o desconto é o que SERIA se fechasse hoje; o salário a pagar
    ainda é o base — quem decide é o fechamento.
    `domingo_nas`: as faltas que descontam o domingo (`faltas_com_domingo`:
    a marca do dono e, de 2027 em diante, o automático). Só
    conta a marca que é falta de dia inteiro deste mês — marca que sobrou de
    uma falta abonada depois não desconta nada.
    """
    salario = float(salario or 0)
    saldo = float(trab_min or 0) + float(abono_min or 0) - float(devido_min or 0)
    # O BALANÇO É MENSAL (dono, 04/12): «tem horas positivas: banco de horas;
    # negativas: desconto em folha; tem banco e ficou negativo no mês? consome
    # todo o banco e, se ficar negativo, desconta em folha». O negativo que já
    # foi descontado num mês NÃO volta no seguinte: o banco nunca carrega
    # negativo. Antes, o saldo acumulado da RHiD entrava cru e o Gabriel era
    # descontado por −25h27 com −5h54 no mês.
    anterior = max(float(banco_anterior_min or 0), 0.0)
    final = anterior + saldo
    usado = min(anterior, max(-saldo, 0.0))
    negativo = max(-final, 0.0)
    final = max(final, 0.0)
    # Sem as horas do mês não há valor da hora — e um padrão escondido aqui
    # seria um salário errado em silêncio.
    if not horas_do_mes_min:
        raise ValueError("apurar: falta horas_do_mes_min (dias úteis do mês × jornada)")
    valor_hora = valor_da_hora(salario, horas_do_mes_min)
    desc_h = reais(negativo, salario, horas_do_mes_min)
    _faltas = {str(x)[:10] for x in faltas_dia_inteiro or ()}
    semanas = semanas_com_falta([x for x in domingo_nas or () if str(x)[:10] in _faltas])
    desc_dom = reais(semanas, salario, 30)
    desconto = round(desc_h + desc_dom, 2)
    return {"salario": salario, "saldo_mes_min": round(saldo, 1),
            "trab_min": round(float(trab_min or 0), 1),
            "abono_min": round(float(abono_min or 0), 1),
            "devido_min": round(float(devido_min or 0), 1),
            "banco_final_min": round(final, 1), "usado_do_banco_min": round(usado, 1),
            "negativo_min": round(negativo, 1), "valor_hora": round(valor_hora, 4),
            "desconto_horas": desc_h, "semanas_falta": semanas,
            "desconto_domingo": desc_dom, "desconto": desconto,
            "salario_pagar": round(salario - (desconto if fechado else 0.0), 2),
            "salario_se_fechasse_hoje": round(salario - desconto, 2),
            "fechado": bool(fechado)}


def metas(salario, b):
    """[(rotulo, %, valor, batida, motivo)] das quatro metas e o total. Pura.

    `b` é a linha de `analise_metas.apuracao_bonus` da pessoa. A MAXX toma o
    lugar da mensal em cada metade (`explicacao_metas.bonus_percentuais`),
    então a mensal batida junto com a MAXX aparece batida, mas não paga."""
    import explicacao_metas as _ex
    salario = float(salario or 0)
    pcts = {"col": _ex.PCT_COLETIVO_MENSAL, "maxx": _ex.PCT_COLETIVO_MAXX,
            "ind": _ex.PCT_INDIVIDUAL_MENSAL, "ind_maxx": _ex.PCT_INDIVIDUAL_MAXX}
    b = b or {}
    pct_time, pct_seu = _ex.bonus_percentuais(bool(b.get("col")), bool(b.get("maxx")),
                                              bool(b.get("ind")), bool(b.get("ind_maxx")))
    pagas = {"col": bool(b.get("col")) and not b.get("maxx"), "maxx": bool(b.get("maxx")),
             "ind": bool(b.get("ind")) and not b.get("ind_maxx"),
             "ind_maxx": bool(b.get("ind_maxx"))}
    linhas = []
    for chave, rot in NIVEIS:
        bateu = bool(b.get(chave))
        motivo = ""
        if not bateu:
            if chave == "col" and not (b.get("el") or {}).get("entra_col", True):
                motivo = "não entrou"
            elif chave == "maxx" and not (b.get("el") or {}).get("entra_maxx", True):
                motivo = "não entrou"
        valor = round(salario * pcts[chave] / 100, 2) if pagas[chave] else 0.0
        linhas.append((rot, pcts[chave], valor, bateu, motivo, pagas[chave]))
    total_pct = pct_time + pct_seu
    return linhas, total_pct, round(salario * total_pct / 100, 2)


def dia_do_pagamento(ano, mes):
    """O dia em que o salário cai (dono, 30/10): dia 30; em fevereiro, dia 28;
    em sábado ou domingo, na sexta antes. Feriado não entra — o Studio não
    tem o calendário de feriados para isto. Pura."""
    from datetime import timedelta
    d = date(ano, mes, 28 if mes == 2 else 30)
    return d - timedelta(days=max(d.weekday() - 4, 0))


def periodo(ano, mes):
    """(início, fim) do ponto que paga o salário de (ano, mes). Pura.

    Dono, 30/10: "do dia 30 do mês anterior até dia 29", porque o depósito sai
    no dia 30 e não dá para esperar ele acabar. Em regra geral: do dia do
    pagamento anterior até a véspera do pagamento deste mês."""
    from datetime import timedelta
    a, m = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return _fim_do_periodo(a, m) + timedelta(days=1), _fim_do_periodo(ano, mes)


# O período que fechou fora da regra (dono, 04/12): «tem que ser até o dia
# 29/11, mas somente mês passado fecha dia 30». Outubro/2026 foi até 30/10,
# então novembro começa em 31/10 — e não em 30/10, que entrava nos dois.
FIM_ESPECIAL = {(2026, 10): date(2026, 10, 30)}


def _fim_do_periodo(ano, mes):
    """O último dia do ponto que paga (ano, mes): a véspera do pagamento, salvo
    o fechamento especial. Pura."""
    from datetime import timedelta
    return FIM_ESPECIAL.get((ano, mes)) or dia_do_pagamento(ano, mes) - timedelta(days=1)


def competencia(hoje):
    """(ano, mes) do período ABERTO em `hoje`: depois da véspera do pagamento
    o período já é o do mês seguinte. Pura."""
    d = hoje.date() if hasattr(hoje, "date") else hoje
    if d > periodo(d.year, d.month)[1]:
        return (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return d.year, d.month


def _dias_uteis(ini, fim):
    import placar_core as _pc
    from datetime import timedelta
    n, d = 0, ini
    while d <= fim:
        # A FOLHA SEGURA O RECESSO (Triagem, 30/12): pago como feriado,
        # descontado do banco ou ferias coletivas e decisao do dono. Ligar e
        # trocar este False — o calendario da meta ja tira o recesso.
        n += bool(_pc.eh_dia_util(d, conta_recesso=False))
        d += timedelta(days=1)
    return n


def ponto_da_pessoa(dias, ini, fim, hoje, jornada=480.0):
    """O ponto de uma pessoa no período, a partir dos `dias` da RHiD
    (`relogio_ponto._pontualidade_rhid_intervalo`). Pura.

    Só conta dia FECHADO (o de hoje ainda não acabou) e dentro do período.
    Devolve trabalhado, abonado, devido (dias úteis fechados × jornada),
    horas do período inteiro (o divisor do valor da hora), as faltas de dia
    inteiro, as pendências e os dias em ordem."""
    from datetime import timedelta
    d_hoje = hoje.date() if hasattr(hoje, "date") else hoje
    i_s, f_s = ini.isoformat(), fim.isoformat()
    meus = sorted([x for x in dias or [] if i_s <= str(x.get("data", ""))[:10] <= f_s],
                  key=lambda x: x["data"])
    fech = [x for x in meus if x.get("fechado")]
    # FERIADO NÃO GERA HORA (dono, 04/12: «20/11 não trabalhamos, foi
    # feriado»). A RHiD não tem o feriado no calendário dela, então alguém
    # lançou 09–18 à mão para o dia não virar falta — e a batida lançada
    # entrava aqui como 8h de crédito. O devido já pula o feriado
    # (`_dias_uteis`); o feito agora também.
    import placar_core as _pc
    _feriado = lambda x: bool(_pc.nome_do_feriado(date.fromisoformat(str(x["data"])[:10])))
    fech = [x for x in fech if not _feriado(x)]
    ate = min(fim, d_hoje - timedelta(days=1))
    return {"min_trab": sum(float(x.get("min_trab") or 0) for x in fech),
            "min_abono": sum(float(x.get("min_abono") or 0) for x in fech),
            "devidas_min": (_dias_uteis(ini, ate) if ate >= ini else 0) * jornada,
            "horas_do_mes_min": _dias_uteis(ini, fim) * jornada,
            # Falta de dia inteiro: dia sem batida OU a marca «Dia Falta» da
            # RHiD (dono, 04/12: Nicollas 3, Myrella 1 — e o painel dizia «—»).
            # O dia coletivo (recesso aprovado, `relogio_ponto` marca) não é
            # falta de ninguém, nem com a marca «Dia Falta» (01/01/2027).
            "faltas": [x["data"] for x in fech
                       if not x.get("coletivo")
                       and (x.get("pendencia") == "sem_batida"
                            or (x.get("faltou") and x.get("dia_util", True)))],
            "pendencias": [{"data": x["data"], "tipo": x["pendencia"],
                            "batidas": list(x.get("batidas") or [])}
                           for x in fech if x.get("pendencia")],
            "dias": meus}


def banco_antes(dias, ini):
    """O saldo do banco da RHiD no último dia ANTES do período (minutos). O
    campo da RHiD já é acumulado; o último valor preenchido é o saldo. Pura."""
    for x in sorted(dias or [], key=lambda x: x["data"], reverse=True):
        if str(x["data"])[:10] < ini.isoformat() and x.get("saldo_banco") not in (None, ""):
            return float(x["saldo_banco"])
    return 0.0


def aplicar_ajustes(f, metas_valor, ajuste=None):
    """O salário e as metas com os ajustes do dono. Pura.

    Dono, 09/11: "eu preciso poder colocar descontos manuais (...) e um botão
    de flag que se eu clicar o sistema entenderá que esses descontos serão
    realizados no pagamento da bonificação e aí ele muda os descontos e passa
    a ter o salário integral". Caso real: o holerite de outubro não abriu, o
    salário saiu integral, e o desconto das horas vai nas metas do 5º dia útil.

    `ajuste`: {"descontos": [(descrição, valor)], "no_bonus": bool, "obs": str}.
    Sem a marca, TODO desconto (o do ponto e o manual) sai do salário. Com
    ela, o salário fica integral e o desconto sai das metas — que nunca ficam
    negativas: o que passar delas fica em "nao_coberto", à vista na tela.

    Escreve em `f` (a folha de `apurar`) e devolve as chaves da pessoa:
    {"metas_pagar", "desconto_das_metas", "nao_coberto", "observacao"}.
    """
    a = ajuste or {}
    # O SALDO DO MÊS ANTERIOR (dono, 10/11) entra como mais um desconto, com
    # a origem na descrição — ele é gravado pelo mês de lá (`gravar_saldo`).
    manuais = [(str(d or "").strip(), round(abs(float(v or 0)), 2))
               for d, v in list(a.get("descontos") or []) + list(a.get("saldos") or [])
               if float(v or 0)]
    manual = round(sum(v for _d, v in manuais), 2)
    no_bonus = bool(a.get("no_bonus"))
    # O do ponto que VALE agora: fechado, o aplicado; aberto, o "se fechasse".
    # O DONO PODE INFORMAR O DELE (10/11: "fiz as contas das horas que o
    # colaborador faltou e se atrasou (...) pode considerar R$ 376,13"): o
    # valor dele substitui o calculado, e o calculado fica à vista.
    calculado = f["desconto"]
    ponto = (round(abs(float(a["ponto"])), 2) if a.get("ponto") is not None else calculado)
    f["desconto_ponto_calculado"] = calculado
    f["desconto_ponto_gestor"] = ponto if a.get("ponto") is not None else None
    f["descontos_manuais"] = manuais
    f["desconto_manual"] = manual
    f["desconto_no_bonus"] = no_bonus
    f["desconto_total"] = round(ponto + manual, 2)
    if no_bonus:
        f["desconto_no_salario"] = 0.0
        f["salario_pagar"] = round(f["salario"], 2)
        f["salario_se_fechasse_hoje"] = round(f["salario"], 2)
        das_metas = round(min(f["desconto_total"], float(metas_valor or 0)), 2)
    else:
        f["desconto_no_salario"] = f["desconto_total"]
        f["salario_pagar"] = round(f["salario"] - (ponto if f["fechado"] else 0.0) - manual, 2)
        f["salario_se_fechasse_hoje"] = round(f["salario"] - ponto - manual, 2)
        das_metas = 0.0
    return {"metas_pagar": round(float(metas_valor or 0) - das_metas, 2),
            "desconto_das_metas": das_metas,
            "nao_coberto": round(f["desconto_total"] - das_metas, 2) if no_bonus else 0.0,
            "observacao": str(a.get("obs") or "").strip(),
            # Os saldos que vieram do mês anterior, na MESMA forma das linhas
            # de `descontos_manuais` — a tela os separa dos digitados aqui.
            "saldos_recebidos": [(str(d or "").strip(), round(abs(float(v or 0)), 2))
                                 for d, v in (a.get("saldos") or []) if float(v or 0)]}


def do_mes(ano, mes, dados, ponto, bonus, hoje, salarios=None, domingos=None, ajustes=None,
           desmarcados=None, abonos_lista=None):
    """{username: {"folha", "metas", "pct_metas", "metas_valor", "total", ...}}.

    O SALÁRIO é do PERÍODO (`periodo`: do dia 30 ao 29); as METAS são do mês
    do calendário, da apuração já feita (`bonus`, a do `meu_desempenho`).
    `ponto` é a leitura da RHiD por intervalo, começando uma semana antes do
    período — de lá sai o banco anterior (`banco_antes`). Quem não tem
    salário cadastrado fica de fora (None), em vez de aparecer recebendo zero."""
    import placar_core as _pc
    if salarios is None:
        salarios = salarios_do_mes(ano, mes)
    if domingos is None:
        domingos, desmarcados = escolhas_do_domingo(ano, mes)
    desmarcados = desmarcados or {}
    # Os abonos só são lidos se houver falta de 2027 em diante: `carregar`
    # engole a falha e devolve vazio — e a aba nunca está vazia (tem histórico),
    # então vazio aqui é «não li», e o automático não desconta (`AVISO_DSR_...`).
    _ab_lido = [abonos_lista]
    def _abonos():
        if _ab_lido[0] is None:
            import abonos as _ab
            _ab_lido[0] = _ab.carregar() or False
        return _ab_lido[0] or None
    if ajustes is None:
        ajustes = ajustes_do_mes(ano, mes)
    ini, fim = periodo(ano, mes)
    d_hoje = hoje.date() if hasattr(hoje, "date") else hoje
    fechado = d_hoje > fim
    jornada = float(((dados[-1] or {}).get("cfg") or {}).get("jornada_diaria_min", 480) or 480) \
        if dados else 480.0
    fora = {}
    for u in _pc.MEMBROS_ATIVOS:
        sal = salarios.get(u)
        if not sal:
            fora[u] = None
            continue
        dias = ((ponto or {}).get(u) or {}).get("dias") or []
        pp = ponto_da_pessoa(dias, ini, fim, hoje, jornada)
        faltas = pp["faltas"]
        _auto = [d for d in faltas if domingo_automatico(d)]
        _lista = _abonos() if _auto else None
        marcados = faltas_com_domingo(u, faltas, domingos.get(u, []), desmarcados.get(u, []),
                                      _lista)
        anterior = banco_antes(dias, ini)
        f = apurar(sal, pp["min_trab"], pp["min_abono"], pp["devidas_min"], anterior,
                   faltas, fechado, marcados, horas_do_mes_min=pp["horas_do_mes_min"])
        f["banco_anterior_min"] = anterior
        linhas, pct, valor = metas(sal, (bonus or {}).get(u))
        extra = aplicar_ajustes(f, valor, (ajustes or {}).get(u))
        fora[u] = {"folha": f, "metas": linhas, "pct_metas": pct, "metas_valor": valor,
                   **extra,
                   "faltas": faltas, "domingo_nas": marcados,
                   "dsr_aviso": AVISO_DSR_SEM_ABONOS if (_auto and _lista is None) else "",
                   "devidas_min": pp["devidas_min"], "horas_do_mes_min": pp["horas_do_mes_min"],
                   "pendencias": pp["pendencias"], "dias": pp["dias"],
                   "periodo": (ini.isoformat(), fim.isoformat()),
                   "pagamento": dia_do_pagamento(ano, mes).isoformat(),
                   "total": round(f["salario_pagar"] + extra["metas_pagar"], 2)}
    return fora


def _aba_domingo():
    import sheets as _sh
    pl = _sh.planilha()
    try:
        return pl.worksheet(ABA_DOMINGO)
    except Exception:
        a = pl.add_worksheet(title=ABA_DOMINGO, rows=200, cols=len(COLUNAS_DOMINGO))
        a.append_row(COLUNAS_DOMINGO, value_input_option="RAW")
        return a


def domingos_de(linhas, ano, mes):
    """{username: [datas ISO]} marcadas no mês, das linhas da aba. Pura."""
    chave = f"{ano:04d}-{mes:02d}"
    fora = {}
    for l in linhas or []:
        if (str(l.get("mes", "")).strip() == chave and l.get("username") and l.get("data")
                and not _desmarcada(l)):
            fora.setdefault(str(l["username"]).strip(), []).append(str(l["data"]).strip()[:10])
    return fora


def _desmarcada(l):
    return str(l.get("descontar", "") or "").strip().lower() in ("nao", "não")


def desmarcados_de(linhas, ano, mes):
    """{username: [datas ISO]} que o dono DESMARCOU no mês (descontar = nao). Pura."""
    chave = f"{ano:04d}-{mes:02d}"
    fora = {}
    for l in linhas or []:
        if (str(l.get("mes", "")).strip() == chave and l.get("username") and l.get("data")
                and _desmarcada(l)):
            fora.setdefault(str(l["username"]).strip(), []).append(str(l["data"]).strip()[:10])
    return fora


def domingo_automatico(dt):
    """A falta deste dia já sai com o domingo, sem marca (2027 em diante)? Pura."""
    return str(dt or "")[:10] >= INICIO_DSR_AUTOMATICO.isoformat()


def faltas_com_domingo(username, faltas, marcadas, desmarcadas, abonos_lista):
    """As faltas de dia inteiro que descontam o domingo. Pura.

    Marcada pelo dono: desconta, em qualquer data. De 2027 em diante:
    desconta sem marca, menos a desmarcada, o atestado aprovado e o dia em que
    o escritório inteiro parou. `abonos_lista` None = não li os abonos: o
    automático não desconta (dinheiro tirado sem saber do atestado não volta)."""
    import abonos as _ab
    _f = [str(x)[:10] for x in faltas or ()]
    _m = {str(x)[:10] for x in marcadas or ()}
    _n = {str(x)[:10] for x in desmarcadas or ()}
    fora = {d for d in _f if d in _m}
    if abonos_lista is not None:
        for d in _f:
            if not domingo_automatico(d) or d in _n:
                continue
            dia = date.fromisoformat(d)
            if _ab.dia_abonado(dia, username, abonos_lista) or _ab.dia_coletivo(dia, abonos_lista):
                continue
            fora.add(d)
    return sorted(fora)


def escolhas_do_domingo(ano, mes):
    """(marcados, desmarcados) do mês numa leitura só da aba. NÃO engole erro."""
    linhas = __import__("sheets").para_ler(_aba_domingo).get_all_records()
    return domingos_de(linhas, ano, mes), desmarcados_de(linhas, ano, mes)


def domingos_marcados(ano, mes):
    """As faltas marcadas pelo dono para descontar o domingo. NÃO engole erro:
    planilha fora do ar vira `dinheiro_erro` na tela, e não domingo esquecido."""
    return domingos_de(__import__("sheets").para_ler(_aba_domingo).get_all_records(), ano, mes)


def linhas_com_marcas(linhas, ano, mes, marcas, por, quando, desmarcas=None):
    """As linhas da aba depois de trocar as marcas do mês. Pura.

    `marcas`: {username: [datas]} — a escolha INTEIRA do mês, como a tela
    mostra. `desmarcas`: as faltas de 2027 em diante que o dono tirou do
    domingo automático (gravadas com descontar = nao). Os outros meses ficam
    como estão; quem marcou e quando, também, para a escolha que não mudou."""
    chave = f"{ano:04d}-{mes:02d}"
    antes = {(str(l.get("username")), str(l.get("data"))[:10]): l for l in linhas or []
             if str(l.get("mes", "")).strip() == chave}
    fora = [l for l in linhas or [] if str(l.get("mes", "")).strip() != chave]
    for nao, escolha in ((False, marcas), (True, desmarcas)):
        for u, datas in sorted((escolha or {}).items()):
            for d in sorted(set(datas)):
                v = antes.get((u, d))
                if v is None or _desmarcada(v) != nao:
                    v = {"mes": chave, "username": u, "data": d, "marcado_por": por,
                         "marcado_em": quando, "descontar": "nao" if nao else "sim"}
                fora.append(v)
    return fora


def gravar_domingos(ano, mes, marcas, por, desmarcas=None):
    """Grava a escolha do mês (`linhas_com_marcas`). Levanta erro: a tela diz."""
    import placar_core as _pc
    a = _aba_domingo()
    novas = linhas_com_marcas(a.get_all_records(), ano, mes, marcas, por,
                              _pc.agora_br().strftime("%d/%m/%Y %H:%M"), desmarcas)
    # A aba antiga nasceu com 5 colunas; a 6ª («descontar») não cabe na grade.
    if getattr(a, "col_count", len(COLUNAS_DOMINGO)) < len(COLUNAS_DOMINGO):
        a.add_cols(len(COLUNAS_DOMINGO) - a.col_count)
    a.clear()
    a.update([COLUNAS_DOMINGO] + [[str(l.get(c, "")) for c in COLUNAS_DOMINGO] for l in novas],
             value_input_option="RAW")


def _aba_manual():
    import sheets as _sh
    pl = _sh.planilha()
    try:
        return pl.worksheet(ABA_MANUAL)
    except Exception:
        a = pl.add_worksheet(title=ABA_MANUAL, rows=300, cols=len(COLUNAS_MANUAL))
        a.append_row(COLUNAS_MANUAL, value_input_option="RAW")
        return a


def ajustes_de(linhas, ano, mes):
    """{username: {"descontos", "no_bonus", "obs"}} do mês, das linhas da aba. Pura."""
    chave = f"{ano:04d}-{mes:02d}"
    fora = {}
    for l in linhas or []:
        u = str(l.get("username") or "").strip()
        if str(l.get("mes", "")).strip() != chave or not u:
            continue
        a = fora.setdefault(u, {"descontos": [], "no_bonus": False, "obs": "",
                                "ponto": None, "saldos": []})
        tipo = str(l.get("tipo") or "").strip()
        if tipo in ("ponto", "saldo"):
            try:
                v = float(str(l.get("valor") or 0).replace(",", "."))
            except ValueError:
                continue
            if tipo == "ponto":
                a["ponto"] = v
            elif v:
                a["saldos"].append((str(l.get("descricao") or ""), v))
        elif tipo == "desconto":
            try:
                v = float(str(l.get("valor") or 0).replace(",", "."))
            except ValueError:
                continue
            a["descontos"].append((str(l.get("descricao") or ""), v))
        elif tipo == "no_bonus":
            a["no_bonus"] = str(l.get("valor")).strip().lower() in ("1", "true", "sim")
        elif tipo == "obs":
            a["obs"] = str(l.get("descricao") or "")
    return fora


def ajustes_do_mes(ano, mes):
    """Os ajustes do dono no mês. NÃO engole erro, como `domingos_marcados`:
    planilha fora do ar vira `dinheiro_erro`, e não desconto esquecido."""
    return ajustes_de(__import__("sheets").para_ler(_aba_manual).get_all_records(), ano, mes)


def linhas_com_ajuste(linhas, ano, mes, username, ajuste, por, quando):
    """As linhas da aba com o ajuste de UMA pessoa no mês trocado. Pura.

    As outras pessoas e os outros meses ficam como estão."""
    chave = f"{ano:04d}-{mes:02d}"
    # O SALDO que veio do mês anterior é do mês de lá: regravar este mês não o apaga.
    fora = [l for l in linhas or []
            if not (str(l.get("mes", "")).strip() == chave
                    and str(l.get("username") or "").strip() == username
                    and str(l.get("tipo") or "").strip() != "saldo")]
    base = {"mes": chave, "username": username, "por": por, "em": quando}
    if (ajuste or {}).get("ponto") is not None:
        fora.append({**base, "tipo": "ponto", "descricao": "desconto do ponto informado pelo gestor",
                     "valor": round(abs(float(ajuste["ponto"])), 2)})
    for d, v in (ajuste or {}).get("descontos") or []:
        if str(d or "").strip() or float(v or 0):
            fora.append({**base, "tipo": "desconto", "descricao": str(d or "").strip(),
                         "valor": round(abs(float(v or 0)), 2)})
    if (ajuste or {}).get("no_bonus"):
        fora.append({**base, "tipo": "no_bonus", "descricao": "", "valor": "sim"})
    if str((ajuste or {}).get("obs") or "").strip():
        fora.append({**base, "tipo": "obs", "descricao": str(ajuste["obs"]).strip(), "valor": ""})
    return fora


def saldo_a_levar(desconto_ponto, ajuste, metas_valor):
    """O que passa das metas e vai para o mês seguinte. Pura.

    Só com "descontar nas metas" ligado: sem ele, o desconto sai do salário e
    não sobra nada. O que já veio de saldo entra na conta — e, se de novo não
    couber, segue adiante.
    """
    a = ajuste or {}
    if not a.get("no_bonus"):
        return 0.0
    ponto = float(a["ponto"]) if a.get("ponto") is not None else float(desconto_ponto or 0)
    manual = sum(abs(float(v or 0)) for _d, v in list(a.get("descontos") or [])
                 + list(a.get("saldos") or []))
    return round(max(ponto + manual - float(metas_valor or 0), 0.0), 2)


def linhas_com_saldo(linhas, ano, mes, username, valor, por, quando):
    """As linhas da aba com o saldo de (ano, mes) levado ao mês seguinte. Pura.

    Troca o saldo que ESTE mês já tinha levado (a descrição diz a origem);
    valor zero só apaga."""
    a, m = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    destino, origem = f"{a:04d}-{m:02d}", f"Saldo de {mes:02d}/{ano} não coberto pelas metas"
    fora = [l for l in linhas or []
            if not (str(l.get("mes", "")).strip() == destino
                    and str(l.get("username") or "").strip() == username
                    and str(l.get("tipo") or "").strip() == "saldo"
                    and str(l.get("descricao") or "").strip() == origem)]
    if valor:
        fora.append({"mes": destino, "username": username, "tipo": "saldo", "descricao": origem,
                     "valor": round(valor, 2), "por": por, "em": quando})
    return fora


def gravar_saldo(ano, mes, username, valor, por):
    """Grava o saldo levado ao mês seguinte (`linhas_com_saldo`). Levanta erro."""
    import placar_core as _pc
    a = _aba_manual()
    novas = linhas_com_saldo(a.get_all_records(), ano, mes, username, valor, por,
                             _pc.agora_br().strftime("%d/%m/%Y %H:%M"))
    a.clear()
    a.update([COLUNAS_MANUAL] + [[str(l.get(c, "")) for c in COLUNAS_MANUAL] for l in novas],
             value_input_option="RAW")


def gravar_ajuste(ano, mes, username, ajuste, por):
    """Grava o ajuste de uma pessoa (`linhas_com_ajuste`). Levanta erro: a tela diz."""
    import placar_core as _pc
    a = _aba_manual()
    novas = linhas_com_ajuste(a.get_all_records(), ano, mes, username, ajuste, por,
                              _pc.agora_br().strftime("%d/%m/%Y %H:%M"))
    a.clear()
    a.update([COLUNAS_MANUAL] + [[str(l.get(c, "")) for c in COLUNAS_MANUAL] for l in novas],
             value_input_option="RAW")


def salarios_do_mes(ano, mes):
    """{username: salário base do mês}, pela folha (com os reajustes).

    NÃO engole erro (30/10): devolver {} com a planilha fora do ar fazia a
    tela dizer "sem salário cadastrado" — o defeito virava cadastro. O erro
    sobe e vira `dinheiro_erro`, que a tela mostra."""
    import colaboradores as _co
    import placar_core as _pc
    df = _co.carregar()
    aj = _co._aj().carregar()
    linhas = _co.folha_clt(df, ano, mes, _co.carregar_taxas(), aj)
    return {_pc.username_do_login(l.get("funcionario", "")): float(l.get("base") or 0)
            for l in linhas if l.get("funcionario")}


def h(minutos):
    """Minutos em "+6h20" / "−1h15" / "0h00". Pura."""
    m = int(round(float(minutos or 0)))
    s = "−" if m < 0 else ("+" if m > 0 else "")
    m = abs(m)
    return f"{s}{m // 60}h{m % 60:02d}"


if __name__ == "__main__":
    # A PLANILHA NÃO RESPONDE AQUI (`duplo_planilha`). Este auto-teste
    # chegava à planilha de verdade por um leitor que ninguém trocou, e
    # leitor que engole a falha devolve vazio: sem as chaves ele media uma
    # coisa, com elas outra. Fechando o gargalo, cada leitor aplica o
    # fallback que ELE documenta, e o veredito é do código.
    import duplo_planilha as _dup_t
    _dup_t.instalar()
    falhas = 0

    def ok(nome, cond, det=""):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome + ("" if cond or not det else f"  [{det}]"))

    _d = 22 * 480
    # As contas puras com um mês de 22 dias úteis: 176h, e R$ 2.200 ÷ 176 = R$ 12,50/h.
    _ap = lambda *a, **k: apurar(*a, horas_do_mes_min=_d, **k)
    a = _ap(2200, _d - 120, 0, _d, 0, [], fechado=True)
    ok("o exemplo do dono: sem almoço, fechou as horas do dia → nada a descontar",
       _ap(2200, _d, 0, _d, 0, ["2026-10-14"], True)["desconto"] == 0)
    ok("devendo 2h sem banco: desconto de 2h (R$ 12,50/h) e o banco fica em ZERO, não −2h",
       a["banco_final_min"] == 0 and a["desconto_horas"] == 25.0
       and a["salario_pagar"] == 2175.0)
    b = _ap(2200, _d - 120, 0, _d, 300, [], True)
    ok("devendo 2h com 5h de banco: o banco cobre, fica +3h, sem desconto",
       b["banco_final_min"] == 180 and b["usado_do_banco_min"] == 120 and b["desconto"] == 0)
    _sem = _ap(2200, _d - 480, 0, _d, 0, ["2026-10-14"], True)
    ok("falta SEM marca do dono: desconta as 8h, e o domingo NÃO",
       _sem["desconto_horas"] == 100.0 and _sem["desconto_domingo"] == 0
       and _sem["semanas_falta"] == 0 and _sem["salario_pagar"] == 2100.0)
    c = _ap(2200, _d - 480, 0, _d, 0, ["2026-10-14"], True, ["2026-10-14"])
    ok("falta MARCADA pelo dono: 8h + o domingo da semana",
       c["desconto_horas"] == 100.0 and c["desconto_domingo"] == round(2200 / 30, 2)
       and c["semanas_falta"] == 1)
    c2 = _ap(2200, _d - 480, 0, _d, 600, ["2026-10-14"], True, ["2026-10-14"])
    ok("marcada com banco cobrindo as horas: o banco cobre as 8h, o domingo é a marca dele",
       c2["desconto_horas"] == 0 and c2["desconto"] == round(2200 / 30, 2)
       and c2["banco_final_min"] == 120)
    ok("marca que não é falta (abonada depois) não desconta nada",
       _ap(2200, _d, 0, _d, 0, [], True, ["2026-10-14"])["desconto"] == 0)
    ok("duas marcadas na mesma semana: um domingo só",
       _ap(2200, _d - 960, 0, _d, 0, ["2026-10-13", "2026-10-14"], True,
              ["2026-10-13", "2026-10-14"])["semanas_falta"] == 1)
    # A aba da planilha: trocar as marcas do mês não mexe nos outros meses,
    # e a marca que ficou guarda quem marcou primeiro.
    _ant = [{"mes": "2026-09", "username": "luiz", "data": "2026-09-15",
             "marcado_por": "MartinSousa", "marcado_em": "30/09/2026 10:00"},
            {"mes": "2026-10", "username": "luiz", "data": "2026-10-14",
             "marcado_por": "MartinSousa", "marcado_em": "29/10/2026 09:00"},
            {"mes": "2026-10", "username": "bia", "data": "2026-10-07",
             "marcado_por": "MartinSousa", "marcado_em": "29/10/2026 09:00"}]
    _nov = linhas_com_marcas(_ant, 2026, 10, {"luiz": ["2026-10-14", "2026-10-21"]},
                             "MartinSousa", "30/10/2026 12:00")
    ok("gravar: setembro intacto, a desmarcada sai, a nova entra, a antiga guarda a data",
       _nov[0] == _ant[0] and len(_nov) == 3
       and _nov[1]["marcado_em"] == "29/10/2026 09:00" and _nov[2]["data"] == "2026-10-21"
       and not any(l["username"] == "bia" for l in _nov))
    # GRAVAR DE VERDADE contra uma aba de mentira: escreve o cabeçalho e as
    # linhas na ordem de COLUNAS_DOMINGO, e lê de volta o que a tela escolheu.
    class _AbaFalsa:
        def __init__(self, linhas):
            self.linhas, self.escrito = linhas, None

        def get_all_records(self):
            return self.linhas

        def clear(self):
            self.escrito = []

        def update(self, valores, **k):
            self.escrito = valores
    _af = _AbaFalsa(list(_ant))
    _g_aba = globals()["_aba_domingo"]
    globals()["_aba_domingo"] = lambda: _af
    try:
        gravar_domingos(2026, 10, {"luiz": ["2026-10-21"]}, "MartinSousa")
    finally:
        globals()["_aba_domingo"] = _g_aba
    _volta = [dict(zip(_af.escrito[0], l)) for l in _af.escrito[1:]]
    # A aba de produção nasceu com 5 colunas: gravar a 6ª pede a coluna antes.
    _af5 = _AbaFalsa(list(_ant))
    _af5.col_count, _af5.cols_add = 5, []
    _af5.add_cols = lambda n: _af5.cols_add.append(n)
    globals()["_aba_domingo"] = lambda: _af5
    try:
        gravar_domingos(2027, 1, {}, "MartinSousa", {"luiz": ["2027-01-12"]})
    finally:
        globals()["_aba_domingo"] = _g_aba
    ok("gravar na aba antiga (5 colunas): acrescenta a coluna «descontar» e grava o «nao»",
       _af5.cols_add == [1] and _af5.escrito[0][-1] == "descontar"
       and _af5.escrito[-1][-1] == "nao")
    ok("gravar_domingos: cabeçalho certo, setembro intacto, outubro só com a escolha nova",
       _af.escrito[0] == COLUNAS_DOMINGO
       and domingos_de(_volta, 2026, 10) == {"luiz": ["2026-10-21"]}
       and domingos_de(_volta, 2026, 9) == {"luiz": ["2026-09-15"]}
       and _volta[-1]["marcado_por"] == "MartinSousa")
    ok("ler: só o mês pedido", domingos_de(_nov, 2026, 10) == {"luiz": ["2026-10-14", "2026-10-21"]}
       and domingos_de(_nov, 2026, 9) == {"luiz": ["2026-09-15"]})
    ok("duas faltas na mesma semana tiram um domingo; em semanas diferentes, dois",
       semanas_com_falta(["2026-10-13", "2026-10-14"]) == 1
       and semanas_com_falta(["2026-10-13", "2026-10-21"]) == 2)
    d = _ap(2200, _d - 120, 60, _d, 0, [], False)
    ok("abono conta como hora; mês aberto mostra o desconto mas não o aplica ainda",
       d["banco_final_min"] == 0 and d["negativo_min"] == 60 and d["salario_pagar"] == 2200.0
       and d["salario_se_fechasse_hoje"] == 2187.5)
    # O CASO DO GABRIEL (dono, 04/12): −5h54 no mês, e a RHiD trazia −19h33
    # acumulado de antes — o painel descontava −25h27. O negativo de antes já
    # foi descontado: só o do mês desconta, e o banco nunca fica negativo.
    _g = apurar(3000, 152 * 60 - 354, 0, 152 * 60, -1173, [], True, horas_do_mes_min=152 * 60)
    ok("Gabriel: banco anterior −19h33 NÃO entra; desconta só as 5h54 do mês",
       _g["negativo_min"] == 354 and _g["banco_final_min"] == 0
       and _g["desconto_horas"] == reais(354, 3000, 152 * 60))
    _pb = apurar(2006.58, 152 * 60 - 600, 0, 152 * 60, 183, [], True, horas_do_mes_min=152 * 60)
    ok("mês negativo com banco: consome o banco todo e desconta o resto (−10h + 3h03 = −6h57)",
       _pb["usado_do_banco_min"] == 183 and _pb["negativo_min"] == 417
       and _pb["banco_final_min"] == 0)
    _pp = apurar(2006.58, 152 * 60 + 101, 0, 152 * 60, 183, [], True, horas_do_mes_min=152 * 60)
    ok("mês positivo: vai para o banco (3h03 + 1h41 = 4h44) e não desconta",
       _pp["banco_final_min"] == 284 and _pp["desconto"] == 0)
    ok("banco positivo só é mostrado, não vira dinheiro",
       _ap(2200, _d + 300, 0, _d, 0, [], True)["salario_pagar"] == 2200.0)

    # METAS pela regra do card (explicacao_metas): a MAXX toma o lugar.
    _l, _p, _v = metas(2200, {"col": True, "maxx": False, "ind": False, "ind_maxx": False})
    ok("coletiva batida: 12% de R$ 2.200 = R$ 264", _p == 12.0 and _v == 264.0
       and _l[0][2] == 264.0 and _l[0][3])
    _l, _p, _v = metas(2400, {"col": True, "maxx": True, "ind": True, "ind_maxx": True})
    ok("as duas MAXX: 18% + 12% = 30%, e a mensal batida não paga em dobro",
       _p == 30.0 and _v == 720.0 and _l[0][2] == 0.0 and _l[1][2] == 432.0)
    _l, _p, _v = metas(2000, {"el": {"entra_col": False}})
    ok("quem não entrou na coletiva vê o motivo", _l[0][4] == "não entrou" and _v == 0)
    # PELA CADEIA, DA RHiD À FOLHA: os registros no formato de
    # `rhid_api.get_registros_diarios`, passados pela leitura de verdade
    # (`relogio_ponto.get_ponto_do_periodo`); só a rede é trocada.
    # Setembro/2026 paga o período 28/08 (sexta, pagamento de agosto) a 29/09:
    # 22 dias úteis (07/09 é feriado) = 176h; R$ 3.000 ÷ 176 = R$ 17,045/h.
    import placar_core as _pc_t
    import relogio_ponto as _rp_t
    import rhid_api as _rh_t
    from datetime import datetime as _dt_t, timedelta as _td_t
    _u = next(u for u in _pc_t.MEMBROS_ATIVOS if u in _rp_t.MEMBROS)
    _hoje = _dt_t(2026, 10, 30, 10, 0, tzinfo=_pc_t.FUSO)
    ok("período de setembro: 28/08 (sexta) a 29/09; pagamento 30/09",
       periodo(2026, 9) == (date(2026, 8, 28), date(2026, 9, 29))
       and dia_do_pagamento(2026, 9) == date(2026, 9, 30))
    ok("período de outubro: 30/09 a 30/10 — o fechamento especial (dono, 04/12)",
       periodo(2026, 10) == (date(2026, 9, 30), date(2026, 10, 30)))
    ok("período de novembro: 31/10 a 29/11 — 30/10 não entra nos dois",
       periodo(2026, 11) == (date(2026, 10, 31), date(2026, 11, 29)))
    ok("período de dezembro volta à regra: 30/11 a 29/12",
       periodo(2026, 12) == (date(2026, 11, 30), date(2026, 12, 29)))
    ok("competência: 30/10 ainda é outubro; 31/10, novembro",
       competencia(date(2026, 10, 30)) == (2026, 10) and competencia(date(2026, 10, 31)) == (2026, 11))

    def _reg(d, bat, trab, banco=None):
        return {"data": d, "batidas": bat, "entrada": bat[0] if bat else None,
                "saida_almoco": None, "volta_almoco": None,
                "saida": bat[-1] if len(bat) > 1 else None, "minutos_atraso": 0.0,
                "minutos_trabalhados": trab, "faltou": not bat,
                "saldo_banco": banco, "minutos_abonados": 0.0}
    _regs = [_reg(date(2026, 8, 21), ["09:00", "18:00"], 480.0, banco=120.0)]
    _dt = date(2026, 8, 28)
    while _dt <= date(2026, 9, 29):
        if _dt == date(2026, 9, 7):
            # FERIADO COM PONTO LANÇADO À MÃO (o 20/11 do dono, 04/12): a RHiD
            # não tem o feriado, e o dia foi preenchido 09–18. Não é crédito.
            _regs.append(_reg(_dt, ["09:00", "12:00", "13:00", "18:00"], 480.0))
        elif _pc_t.eh_dia_util(_dt, conta_recesso=False):
            if _dt == date(2026, 9, 15):
                _regs.append(_reg(_dt, [], 0.0))                         # falta
            elif _dt == date(2026, 9, 16):
                _regs.append(_reg(_dt, ["09:00", "12:00", "13:00"], 420.0))  # ímpar, 7h
            else:
                _regs.append(_reg(_dt, ["09:00", "12:00", "13:00", "18:00"], 480.0))
        _dt += _td_t(days=1)
    _g = (_rh_t.get_persons, _rh_t.get_registros_diarios, _rp_t._rhid_nome_para_trello)
    try:
        _rh_t.get_persons = lambda: [{"id": 1, "name": "X"}]
        _rh_t.get_registros_diarios = lambda a, b, c: (_regs, {})
        _rp_t._rhid_nome_para_trello = lambda n: _u
        getattr(_rp_t._pontualidade_rhid_intervalo, "clear", lambda: None)()
        _ponto = _rp_t.get_ponto_do_periodo(date(2026, 8, 21), date(2026, 9, 29))[0]
    finally:
        _rh_t.get_persons, _rh_t.get_registros_diarios, _rp_t._rhid_nome_para_trello = _g
    _dados = [{"filtro_mes": (2026, 9), "cfg": {}}]
    _r = do_mes(2026, 9, _dados, _ponto, {_u: {"col": True}}, _hoje,
                salarios={_u: 3000.0}, domingos={}, ajustes={})
    _f = _r[_u]["folha"]
    ok("cadeia: 22 dias úteis no período = 176h, e o banco anterior (2h) vem do dia 21/08",
       _r[_u]["horas_do_mes_min"] == 22 * 480 and _r[_u]["devidas_min"] == 22 * 480
       and _f["banco_anterior_min"] == 120.0 and _r[_u]["periodo"] == ("2026-08-28", "2026-09-29"))
    ok("cadeia: falta 8h + 1h do dia ímpar − 2h de banco = 7h descontadas (R$ 119,32)",
       _f["fechado"] and _f["saldo_mes_min"] == -540 and _f["banco_final_min"] == 0
       and _f["negativo_min"] == 420
       and _f["desconto_horas"] == 119.32 and _f["salario_pagar"] == 2880.68
       and _r[_u]["faltas"] == ["2026-09-15"] and _r[_u]["metas_valor"] == 360.0)
    ok("cadeia: a marca de falta da RHiD chega aos dias (para a folha contar)",
       all("faltou" in x for x in _ponto[_u]["dias"]))
    _pf = ponto_da_pessoa([{"data": "2026-11-03", "fechado": True, "dia_util": True,
                            "min_trab": 0, "min_abono": 0, "faltou": True, "pendencia": "",
                            "batidas": ["Falta"]}], date(2026, 10, 31), date(2026, 11, 29),
                          date(2026, 12, 4))
    ok("falta marcada pela RHiD conta como falta de dia inteiro, mesmo com texto na batida",
       _pf["faltas"] == ["2026-11-03"])
    ok("cadeia: a pendência ímpar do período chega, para o aviso e o holerite",
       [(x["data"], x["tipo"]) for x in _r[_u]["pendencias"]]
       == [("2026-09-15", "sem_batida"), ("2026-09-16", "incompleta")]
       and _r[_u]["dias"][0]["data"] == "2026-08-28")
    # A marca do dono pela cadeia, no formato que `domingos_de` devolve da
    # aba — e a da data que é só "incompleta" não conta.
    _r2 = do_mes(2026, 9, _dados, _ponto, {_u: {"col": True}}, _hoje,
                 salarios={_u: 3000.0},
                 domingos=domingos_de([{"mes": "2026-09", "username": _u, "data": "2026-09-15"},
                                       {"mes": "2026-09", "username": _u, "data": "2026-09-16"}],
                                      2026, 9), ajustes={})
    ok("cadeia: com a falta de 15/09 marcada, soma o domingo (R$ 100) e só ele",
       _r2[_u]["domingo_nas"] == ["2026-09-15"] and _r2[_u]["folha"]["desconto_domingo"] == 100.0
       and _r2[_u]["folha"]["salario_pagar"] == 2780.68)
    # O DOMINGO AUTOMÁTICO DE 2027 (dono, 30/12), PELA CADEIA: RHiD de mentira
    # → `get_ponto_do_periodo` → `do_mes`. Os abonos têm o FORMATO lido da aba
    # de verdade em 30/12 (`abonos.carregar`): o pedido de falta recusado do
    # Luiz em 17/12/2026 (assunto falta, parada 09–18) e o recesso coletivo
    # (período 00:00–23:59, sem dono) — só as datas mudam de lugar.
    import abonos as _ab_t
    from datetime import time as _tm_t

    def _abono(d, user, status, assunto, tipo="parada", ini=(9, 0), fim=(18, 0), d_fim=None):
        return {"linha": 2, "data": d, "data_fim": d_fim or d, "inicio": _tm_t(*ini),
                "fim": _tm_t(*fim), "motivo": "x", "tipo": tipo, "user": user,
                "status": status, "criado_em": "", "decidido_por": "MartinSousa",
                "decidido_em": "", "obs": "", "anexo": "", "assunto": assunto}

    def _cadeia(ini_p, fim_p, faltas_em, hoje_d, lista_ab):
        _rg = [_reg(ini_p - _td_t(days=7), ["09:00", "18:00"], 480.0, banco=6000.0)]
        _x = ini_p
        while _x <= fim_p:
            if _pc_t.eh_dia_util(_x):
                _rg.append(_reg(_x, [] if _x in faltas_em
                                else ["09:00", "12:00", "13:00", "18:00"],
                                0.0 if _x in faltas_em else 480.0))
            _x += _td_t(days=1)
        _gg = (_rh_t.get_persons, _rh_t.get_registros_diarios, _rp_t._rhid_nome_para_trello,
               _rp_t.hoje_local, _ab_t.carregar)
        try:
            _rh_t.get_persons = lambda: [{"id": 1, "name": "X"}]
            _rh_t.get_registros_diarios = lambda a, b, c: (_rg, {})
            _rp_t._rhid_nome_para_trello = lambda n: _u
            _rp_t.hoje_local = lambda: hoje_d
            _ab_t.carregar = lambda: list(lista_ab)
            getattr(_rp_t._pontualidade_rhid_intervalo, "clear", lambda: None)()
            return _rp_t.get_ponto_do_periodo(ini_p - _td_t(days=7), fim_p)[0]
        finally:
            (_rh_t.get_persons, _rh_t.get_registros_diarios, _rp_t._rhid_nome_para_trello,
             _rp_t.hoje_local, _ab_t.carregar) = _gg
            getattr(_rp_t._pontualidade_rhid_intervalo, "clear", lambda: None)()

    _J = lambda dd: date(2027, 1, dd)
    _ab_jan = [_abono(_J(5), _u, "recusado", "falta"),        # o caso do Luiz, recusado
               _abono(_J(12), _u, "aprovado", "falta"),       # atestado aprovado
               _abono(_J(19), "", "aprovado", "ociosidade", tipo="periodo",
                      ini=(0, 0), fim=(23, 59)),               # o escritório parou
               _abono(_J(20), "", "aprovado", "ociosidade", ini=(12, 0)),  # meia parada
               _abono(date(2026, 12, 24), "", "aprovado", "ociosidade", tipo="periodo",
                      ini=(0, 0), fim=(23, 59), d_fim=date(2027, 1, 3))]   # o recesso real
    _fj = [date(2026, 12, 31), _J(5), _J(12), _J(13), _J(19), _J(20), _J(26), _J(27)]
    _pj = _cadeia(date(2026, 12, 30), date(2027, 1, 28), _fj, _J(29), _ab_jan)
    _hj = _dt_t(2027, 1, 29, 10, 0, tzinfo=_pc_t.FUSO)
    _dj = [{"filtro_mes": (2027, 1), "cfg": {}}]
    _rj = do_mes(2027, 1, _dj, _pj, {_u: {"col": True}}, _hj, salarios={_u: 3000.0},
                 domingos={}, desmarcados={_u: ["2027-01-13"]}, ajustes={},
                 abonos_lista=_ab_jan)
    _fjf = _rj[_u]["folha"]
    ok("DSR 2027 (cadeia): a falta de dia inteiro sai com o domingo SEM marca; o atestado "
       "aprovado, o dia coletivo e a desmarcada não; a de 31/12/2026 segue pela marca",
       _rj[_u]["domingo_nas"] == ["2027-01-05", "2027-01-20", "2027-01-26", "2027-01-27"]
       and "2027-01-12" in _rj[_u]["faltas"]
       # o recesso (31/12) e o dia coletivo (19/01) nem são falta: a FONTE os
       # abona (`relogio_ponto`, 01/01/2027)
       and "2026-12-31" not in _rj[_u]["faltas"] and "2027-01-19" not in _rj[_u]["faltas"],
       str(_rj[_u]["domingo_nas"]) + " · faltas " + str(_rj[_u]["faltas"]))
    ok("DSR 2027: três semanas = três domingos (salário ÷ 30 cada); o banco cobre as "
       "horas, o domingo não",
       _fjf["semanas_falta"] == 3 and _fjf["desconto_domingo"] == 300.0
       and _fjf["desconto_horas"] == 0 and _fjf["desconto"] == 300.0, str(_fjf))
    _rj0 = do_mes(2027, 1, _dj, _pj, {_u: {"col": True}}, _hj, salarios={_u: 3000.0},
                  domingos={}, ajustes={}, abonos_lista=[])
    ok("DSR 2027 sem conseguir ler os abonos: não desconta domingo nenhum, e avisa",
       _rj0[_u]["domingo_nas"] == [] and _rj0[_u]["dsr_aviso"] == AVISO_DSR_SEM_ABONOS)
    # Sem o recesso na aba, o 31/12 volta a ser falta — e segue pela marca.
    _ab_sr = _ab_jan[:-1]
    _pj_sr = _cadeia(date(2026, 12, 30), date(2027, 1, 28), _fj, _J(29), _ab_sr)
    ok("DSR 2027: a marca do dono continua valendo na falta de 31/12/2026",
       "2026-12-31" in do_mes(2027, 1, _dj, _pj_sr, {_u: {"col": True}}, _hj,
                              salarios={_u: 3000.0}, domingos={_u: ["2026-12-31"]},
                              ajustes={}, abonos_lista=_ab_sr)[_u]["domingo_nas"])
    # O RECESSO NA FONTE (Triagem, 01/01/2027 — o achado do Testador): RHiD
    # sem batida em 28 e 29/12 e o recesso APROVADO sem dono, no formato da
    # aba real. Antes: 28 e 29/12 em faltas e pendências, 960 min negativos e
    # R$ 285,71 de desconto. O 17/12 sem recesso continua falta.
    _ab_rec = [_ab_jan[-1]]
    _hd = _dt_t(2026, 12, 30, 10, 0, tzinfo=_pc_t.FUSO)
    _dd = [{"filtro_mes": (2026, 12), "cfg": {}}]
    _pr = _cadeia(date(2026, 11, 30), date(2026, 12, 29),
                  [date(2026, 12, 17), date(2026, 12, 28), date(2026, 12, 29)],
                  date(2026, 12, 30), _ab_rec)
    _rr = do_mes(2026, 12, _dd, _pr, {_u: {"col": True}}, _hd, salarios={_u: 3000.0},
                 domingos={}, ajustes={}, abonos_lista=_ab_rec)
    _pr0 = _cadeia(date(2026, 11, 30), date(2026, 12, 29),
                   [date(2026, 12, 28), date(2026, 12, 29)], date(2026, 12, 30), _ab_rec)
    _rr0 = do_mes(2026, 12, _dd, _pr0, {_u: {"col": True}}, _hd, salarios={_u: 3000.0},
                  domingos={}, ajustes={}, abonos_lista=_ab_rec)
    ok("recesso aprovado (cadeia): 28 e 29/12 sem batida não são falta, nem pendência, "
       "nem desconto — o 17/12, fora dele, continua falta",
       _rr[_u]["faltas"] == ["2026-12-17"]
       and [x["data"] for x in _rr[_u]["pendencias"]] == ["2026-12-17"]
       and _rr0[_u]["faltas"] == [] and _rr0[_u]["pendencias"] == []
       and _rr0[_u]["folha"]["negativo_min"] == 0
       and _rr0[_u]["folha"]["desconto_horas"] == 0, str(_rr0[_u]["folha"]))
    # A marca «Dia Falta» da RHiD no dia do recesso também não vira falta.
    ok("recesso: a marca «Dia Falta» da RHiD no dia coletivo não é falta",
       ponto_da_pessoa([{"data": "2026-12-28", "fechado": True, "dia_util": True,
                         "min_trab": 0, "min_abono": 480, "faltou": True, "pendencia": "",
                         "coletivo": True, "batidas": []}], date(2026, 11, 30),
                       date(2026, 12, 29), date(2026, 12, 30))["faltas"] == [])
    # DEZEMBRO NÃO MUDA DE RÉGUA: a falta de 17/12 com o pedido recusado.
    _ab_dez = [_abono(date(2026, 12, 17), _u, "recusado", "falta")]
    _pd = _cadeia(date(2026, 11, 30), date(2026, 12, 29), [date(2026, 12, 17)],
                  date(2026, 12, 30), _ab_dez)
    _hd = _dt_t(2026, 12, 30, 10, 0, tzinfo=_pc_t.FUSO)
    _dd = [{"filtro_mes": (2026, 12), "cfg": {}}]
    _rd = do_mes(2026, 12, _dd, _pd, {_u: {"col": True}}, _hd, salarios={_u: 3000.0},
                 domingos={}, ajustes={}, abonos_lista=_ab_dez)
    _rdm = do_mes(2026, 12, _dd, _pd, {_u: {"col": True}}, _hd, salarios={_u: 3000.0},
                  domingos={_u: ["2026-12-17"]}, ajustes={}, abonos_lista=_ab_dez)
    ok("dezembro/2026 (o 17/12 do Luiz, recusado): sem marca, sem domingo; marcada, com",
       _rd[_u]["faltas"] == ["2026-12-17"] and _rd[_u]["domingo_nas"] == []
       and _rdm[_u]["domingo_nas"] == ["2026-12-17"]
       and _rdm[_u]["folha"]["desconto_domingo"] == 100.0)
    ok("domingo_automatico: 31/12/2026 não; 01/01/2027 em diante, sim",
       not domingo_automatico("2026-12-31") and domingo_automatico("2027-01-01")
       and domingo_automatico(date(2027, 3, 2)) and not domingo_automatico(""))
    ok("faltas_com_domingo: a de 2026 sem marca não desconta, mesmo com os abonos lidos "
       "e sem recesso no dia; a de 2027 desconta",
       faltas_com_domingo(_u, ["2026-12-17", "2027-01-05"], [], [], _ab_dez)
       == ["2027-01-05"])
    # Segunda rede: se o relógio não marcou o coletivo (leu os abonos e falhou),
    # a falta do dia em que o escritório parou chega aqui, e o domingo NÃO sai.
    ok("faltas_com_domingo: falta em dia coletivo (19/01/2027) não desconta o domingo, "
       "mesmo vinda sem a marca do relógio; a de 05/01, sim",
       faltas_com_domingo(_u, ["2027-01-05", "2027-01-19"], [], [], _ab_jan)
       == ["2027-01-05"])
    # A aba: desmarcar grava «nao», remarcar volta a «sim», e a leitura separa.
    _l_dsr = linhas_com_marcas([], 2027, 1, {_u: ["2027-01-05"]}, "MartinSousa", "q",
                               {_u: ["2027-01-13"]})
    _l_dsr2 = linhas_com_marcas(_l_dsr, 2027, 1, {_u: ["2027-01-05", "2027-01-13"]},
                                "MartinSousa", "q2", {})
    ok("aba do domingo: a desmarcada de 2027 grava descontar=nao e não conta como marca; "
       "remarcada, vira sim",
       desmarcados_de(_l_dsr, 2027, 1) == {_u: ["2027-01-13"]}
       and domingos_de(_l_dsr, 2027, 1) == {_u: ["2027-01-05"]}
       and desmarcados_de(_l_dsr2, 2027, 1) == {}
       and domingos_de(_l_dsr2, 2027, 1) == {_u: ["2027-01-05", "2027-01-13"]})
    ok("aba antiga (sem a coluna descontar): a linha vale como marca, como antes",
       domingos_de([{"mes": "2026-12", "username": _u, "data": "2026-12-17"}], 2026, 12)
       == {_u: ["2026-12-17"]})
    ok("cadeia: quem não tem salário na folha fica de fora, e não recebendo zero",
       all(v is None for k, v in _r.items() if k != _u))
    ok("valor da hora: salário ÷ horas; sem salário ou sem horas, zero (e não erro)",
       valor_da_hora(2200, 176 * 60) == 12.5 and valor_da_hora(0, 9600) == 0.0
       and valor_da_hora(2200, 0) == 0.0)
    ok("horas do período: dias úteis do 30 ao 29 × jornada (o divisor do holerite)",
       horas_do_periodo(2026, 12) == _dias_uteis(*periodo(2026, 12)) * 480.0
       and horas_do_periodo(2026, 12, 420) == _dias_uteis(*periodo(2026, 12)) * 420.0)
    # A FOLHA SEGURA O RECESSO (Triagem, 30/12): com 28/12 dentro de um
    # recesso coletivo aprovado, a meta tira o dia, e a folha continua
    # contando — ate o dono decidir como o recesso se paga.
    import placar_core as _pc_rc
    from datetime import date as _d_rc
    _g_rc = dict(_pc_rc._recesso_cache)
    _pc_rc._recesso_cache.update(ts=float("inf"), dias=frozenset({_d_rc(2026, 12, 28)}))
    try:
        _meta_rc = _pc_rc.eh_dia_util(_d_rc(2026, 12, 28))
        _folha_rc = _dias_uteis(_d_rc(2026, 12, 28), _d_rc(2026, 12, 28))
    finally:
        _pc_rc._recesso_cache.clear()
        _pc_rc._recesso_cache.update(_g_rc)
    ok("recesso: a meta tira o dia, e a folha ainda conta (decisão do dono pendente)",
       _meta_rc is False and _folha_rc == 1)
    ok("valor-hora = salário ÷ horas do mês (176h → R$ 12,50; 152h → R$ 14,47)",
       _ap(2200, 0, 0, 0)["valor_hora"] == 12.5
       and round(apurar(2200, 0, 0, 0, horas_do_mes_min=19 * 480)["valor_hora"], 2) == 14.47)
    try:
        apurar(2200, 0, 0, 0)
        _sem_div = False
    except ValueError:
        _sem_div = True
    ok("sem as horas do mês, recusa em vez de inventar um divisor", _sem_div)
    # O período ABERTO divide pelo período inteiro, e não pelas horas até ontem.
    _ro = do_mes(2026, 10, [{"filtro_mes": (2026, 10), "cfg": {}}], {}, {},
                 _dt_t(2026, 10, 6, 10, tzinfo=_pc_t.FUSO), salarios={_u: 2100.0}, domingos={}, ajustes={})
    ok("período aberto: valor da hora pelo período inteiro (30/09–30/10: 22 dias = 176h)",
       _ro[_u]["horas_do_mes_min"] == 22 * 480
       and abs(_ro[_u]["folha"]["valor_hora"] - 2100 / 176) < 1e-3
       and not _ro[_u]["folha"]["fechado"] and _ro[_u]["devidas_min"] == 4 * 480)
    # O SALÁRIO DA FOLHA pela cadeia: `colaboradores.folha_clt` de verdade,
    # com a grade sugerida; só a planilha trocada.
    import colaboradores as _co_t
    import pandas as _pd_t
    _aj_mod = _co_t._aj()
    _g_co = (_co_t.carregar, _aj_mod.carregar, _co_t.carregar_taxas)
    _pad = {"cargo": _co_t.CARGO_PADRAO, "registrado": "Sim",
            "salario_base": _co_t.SALARIO_PADRAO, "admissao": "2026-01",
            "dias_uteis": 22, "no_aporte": "Sim"}
    try:
        _co_t.carregar = lambda *a, **k: _pd_t.DataFrame([{**_pad, **p} for p in _co_t.SUGESTOES])
        # Só a LEITURA da planilha de ajustes é trocada; o resto do módulo
        # (`por_item`, que a folha usa) é o de verdade.
        _aj_mod.carregar = lambda *a, **k: _pd_t.DataFrame(columns=_aj_mod.COLUNAS)
        _co_t.carregar_taxas = lambda *a, **k: _co_t.taxas_padrao()
        _sal_t = salarios_do_mes(2026, 10)
        _ok_sal = _sal_t.get(_pc_t.username_do_login("Gabriel"), 0) > 0
        _co_t.carregar = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("planilha fora"))
        try:
            salarios_do_mes(2026, 10)
            _sobe = False
        except RuntimeError:
            _sobe = True
    finally:
        _co_t.carregar, _aj_mod.carregar, _co_t.carregar_taxas = _g_co
    ok("salarios_do_mes: o salário da folha chega por username; planilha fora sobe erro",
       _ok_sal and _sobe)
    ok("reais: meio centavo para cima, em conta exata (5h27 × R$ 12,50 = R$ 68,13)",
       reais(327, 2100, 168 * 60) == 68.13 and reais(-327, 2100, 168 * 60) == -68.13
       and _ap(2100, 9600 - 327, 0, 9600)["desconto_horas"] == round(327 * 2100 / (176 * 60) + 1e-9, 2))
    # OS AJUSTES DO DONO (09/11), pela cadeia: as linhas na forma da aba
    # `folha_manual` passam por `linhas_com_ajuste` → `ajustes_de` → `do_mes`.
    # O caso real: salário de outubro pago integral, o desconto do ponto e um
    # manual vão para as metas do 5º dia útil.
    _aj_l = linhas_com_ajuste([{"mes": "2026-08", "username": _u, "tipo": "obs",
                                "descricao": "agosto fica", "valor": ""}], 2026, 9, _u,
                              {"descontos": [("Faltas não remuneradas — Porta 2 Relógio + Jóias", 150.0)],
                               "no_bonus": True,
                               "obs": "Descontos aplicados no repasse do lucro: não foram feitos no salário."},
                              "MartinSousa", "09/11/2026 10:00")
    _aj = ajustes_de([{k: str(v) for k, v in l.items()} for l in _aj_l], 2026, 9)
    ok("aba: agosto intacto, setembro com desconto, marca e observação",
       ajustes_de(_aj_l, 2026, 8)[_u]["obs"] == "agosto fica"
       and _aj[_u]["descontos"] == [("Faltas não remuneradas — Porta 2 Relógio + Jóias", 150.0)]
       and _aj[_u]["no_bonus"] is True and "repasse do lucro" in _aj[_u]["obs"])
    _rb = do_mes(2026, 9, _dados, _ponto, {_u: {"col": True}}, _hoje,
                 salarios={_u: 3000.0}, domingos={}, ajustes=_aj)[_u]
    _ponto_desc = _r[_u]["folha"]["desconto"]
    ok("marcado: o salário fica INTEGRAL", _rb["folha"]["salario_pagar"] == 3000.0
       and _rb["folha"]["salario_se_fechasse_hoje"] == 3000.0
       and _rb["folha"]["desconto_no_salario"] == 0.0)
    ok("e o desconto do ponto + o manual saem das metas",
       _rb["desconto_das_metas"] == round(_ponto_desc + 150.0, 2)
       and _rb["metas_pagar"] == round(_rb["metas_valor"] - _ponto_desc - 150.0, 2)
       and _rb["total"] == round(3000.0 + _rb["metas_pagar"], 2))
    ok("a observação chega à pessoa", "repasse do lucro" in _rb["observacao"])
    _rs = do_mes(2026, 9, _dados, _ponto, {_u: {"col": True}}, _hoje, salarios={_u: 3000.0},
                 domingos={}, ajustes={_u: dict(_aj[_u], no_bonus=False)})[_u]
    ok("sem a marca, o manual sai do salário junto com o do ponto, e as metas ficam inteiras",
       _rs["folha"]["salario_pagar"] == round(3000.0 - _ponto_desc - 150.0, 2)
       and _rs["metas_pagar"] == _rs["metas_valor"] and _rs["desconto_das_metas"] == 0.0)
    _f_nc = apurar(2200, 0, 0, 0, horas_do_mes_min=_d, fechado=True)
    _nc = aplicar_ajustes(_f_nc, 100.0, {"descontos": [("x", 250.0)], "no_bonus": True})
    ok("metas menores que o desconto: não ficam negativas, e a sobra aparece",
       _nc["metas_pagar"] == 0.0 and _nc["desconto_das_metas"] == 100.0 and _nc["nao_coberto"] == 150.0)
    ok("sem ajuste nenhum, nada muda",
       aplicar_ajustes(apurar(2200, 0, 0, 0, horas_do_mes_min=_d), 264.0)
       == {"metas_pagar": 264.0, "desconto_das_metas": 0.0, "nao_coberto": 0.0, "observacao": "",
           "saldos_recebidos": []})
    # GRAVAR DE VERDADE contra uma aba de mentira: cabeçalho na ordem de
    # COLUNAS_MANUAL, a outra pessoa intacta, e lê de volta o que a tela mandou.
    _afm = _AbaFalsa([{"mes": "2026-10", "username": "bia", "tipo": "obs",
                       "descricao": "da Bia", "valor": "", "por": "x", "em": "y"}])
    _g_am = globals()["_aba_manual"]
    globals()["_aba_manual"] = lambda: _afm
    try:
        gravar_ajuste(2026, 10, "luiz", {"descontos": [("faltas", 80.0)], "no_bonus": True,
                                         "obs": "no repasse"}, "MartinSousa")
    finally:
        globals()["_aba_manual"] = _g_am
    _vm = ajustes_de([dict(zip(_afm.escrito[0], l)) for l in _afm.escrito[1:]], 2026, 10)
    ok("gravar_ajuste: cabeçalho certo, a Bia intacta, o Luiz com o que a tela mandou",
       _afm.escrito[0] == COLUNAS_MANUAL and _vm["bia"]["obs"] == "da Bia"
       and _vm["luiz"] == {"descontos": [("faltas", 80.0)], "no_bonus": True, "obs": "no repasse",
                           "ponto": None, "saldos": []})
    # 10/11: O SALDO QUE NÃO COUBE NAS METAS VAI PARA O MÊS SEGUINTE, e o
    # desconto do ponto que o dono calculou substitui o do sistema. O caso
    # real: R$ 376,13 do dono contra R$ 240,79 de metas → R$ 135,34 adiante.
    _aj10 = {"descontos": [], "no_bonus": True, "obs": "", "ponto": 376.13, "saldos": []}
    _f10 = apurar(2006.58, _d - 1800, 0, _d, 0, [], True, horas_do_mes_min=_d)
    _x10 = aplicar_ajustes(_f10, 240.79, _aj10)
    ok("o desconto do ponto do dono substitui o calculado, e o calculado fica à vista",
       _f10["desconto_total"] == 376.13 and _f10["desconto_ponto_gestor"] == 376.13
       and _f10["desconto_ponto_calculado"] == _f10["desconto"] != 376.13)
    _s10 = saldo_a_levar(_f10["desconto"], _aj10, 240.79)
    ok("a sobra que não coube nas metas é R$ 135,34, e é a mesma de nao_coberto",
       _s10 == 135.34 == _x10["nao_coberto"])
    _l11 = linhas_com_saldo([], 2026, 10, "nic", _s10, "MartinSousa", "x")
    _aj11 = ajustes_de([{k: str(v) for k, v in r.items()} for r in _l11], 2026, 11)
    ok("o saldo cai em novembro com a origem na descrição",
       _aj11["nic"]["saldos"] == [("Saldo de 10/2026 não coberto pelas metas", 135.34)])
    _f11 = apurar(2006.58, _d, 0, _d, 0, [], True, horas_do_mes_min=_d)
    aplicar_ajustes(_f11, 0.0, _aj11["nic"])
    ok("e em novembro, sem a marca, sai do salário",
       _f11["salario_pagar"] == round(2006.58 - 135.34, 2))
    _l11b = linhas_com_ajuste(_l11, 2026, 11, "nic", {"descontos": [], "obs": "nov"}, "M", "y")
    ok("regravar o ajuste de novembro não apaga o saldo que veio de outubro",
       ajustes_de(_l11b, 2026, 11)["nic"]["saldos"] == [("Saldo de 10/2026 não coberto pelas metas",
                                                          135.34)])
    ok("salvar outubro de novo troca o saldo (não soma dois), e zero apaga",
       len([r for r in linhas_com_saldo(_l11, 2026, 10, "nic", 100.0, "M", "z") if r["tipo"] == "saldo"]) == 1
       and not [r for r in linhas_com_saldo(_l11, 2026, 10, "nic", 0.0, "M", "z") if r["tipo"] == "saldo"])
    _afs = _AbaFalsa(list(_l11))
    _g_as = globals()["_aba_manual"]
    globals()["_aba_manual"] = lambda: _afs
    try:
        gravar_saldo(2026, 10, "nic", 90.0, "MartinSousa")
    finally:
        globals()["_aba_manual"] = _g_as
    ok("gravar_saldo grava na aba, no mês seguinte, trocando o anterior",
       ajustes_de([dict(zip(_afs.escrito[0], r)) for r in _afs.escrito[1:]], 2026, 11)["nic"]["saldos"]
       == [("Saldo de 10/2026 não coberto pelas metas", 90.0)])
    ok("sem 'descontar nas metas' não sobra nada para levar",
       saldo_a_levar(500.0, {"no_bonus": False}, 100.0) == 0.0)
    ok("valor digitado com vírgula vira número; texto que não é número fica de fora",
       ajustes_de([{"mes": "2026-09", "username": "a", "tipo": "desconto", "descricao": "x",
                    "valor": "12,50"},
                   {"mes": "2026-09", "username": "a", "tipo": "desconto", "descricao": "y",
                    "valor": "abc"}], 2026, 9)["a"]["descontos"] == [("x", 12.5)])
    ok("h: formata saldo com sinal", h(380) == "+6h20" and h(-75) == "−1h15" and h(0) == "0h00")
    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
