"""meu_desempenho.py — a primeira tela de quem entra no Studio (dono, 24/10).

O QUE ELA RESPONDE
------------------
"Como eu estou no mês, o que está puxando a minha meta para baixo, e o que
isso custa ao time?" — sem a pessoa ter de abrir a Análise de Metas, escolher
a aba Individual e rolar.

NENHUM NÚMERO NOVO
------------------
Tudo sai das MESMAS funções da Análise de Metas: `apuracao_bonus` (os
critérios que decidem o bônus), `_elegibilidade` (a porta da meta coletiva) e
`_pontualidade_do_periodo` (ponto, ociosidade e o ponto pendente). Uma conta
própria aqui seria a Forma 5: duas respostas para a mesma pergunta, e a tela
de entrada dizendo "bateu" enquanto a Análise diz "não bateu".

O QUE CUSTA
-----------
A apuração do mês é a mesma da Análise de Metas aberta em "Dentro do mês". Ela
roda UMA vez para o time inteiro a cada 5 minutos (`resumo_do_mes`, com
cache) — e não uma vez por pessoa, nem a cada tecla. O que é do instante
(cartão rodando agora, duas demandas) lê o board, que já tem cache próprio.
"""
from datetime import date, datetime, timedelta

import streamlit as st

import placar_core as _pc

# A coluna onde o segundo colaborador confere o que o primeiro desativou: ele
# está no cartão, mas a demanda já não é dele (dono, 23/10).
COLUNA_LIVRE = "DESATIVAR"


# ── A apuração (pura, testável) ──────────────────────────────────────────────
DEMANDAS_DE_REFERENCIA = 10


def acoes_de_compensacao(u, dados, pont, ocio, hoje, uteis, decorridos,
                         res_ocorr=None):
    """{CRITÉRIO: o que a pessoa tem de fazer para voltar à meta}. Puro.

    O dono, 11/12: «o papel do Studio é informar». Dizer "ociosidade 14%, máx
    10%" não informa nada que a pessoa possa fazer — ela não sabe quantos
    minutos parados isso é, nem quanto ainda pode ficar.

    Três contas, e cada uma em unidade de ação:

    HORAS — abono e atestado JÁ entram em `min_abono`, e o banco de horas é
    abatido automaticamente. Se depois dos dois ainda falta, não existe outro
    caminho senão HORA EXTRA: é isso que a tela diz, sem sugerir abono a quem
    já não tem o que abonar.

    OCIOSIDADE — o teto é percentual, e percentual ninguém controla. A conta
    vira "quanto tempo parado ainda cabe até o fim do mês": o teto sobre os
    minutos disponíveis PROJETADOS, menos o que já foi gasto.

    TEMPO MÉDIO — média não se corrige com uma demanda rápida: o que já passou
    pesa. Com N demandas medidas acima do alvo, as próximas
    DEMANDAS_DE_REFERENCIA precisam vir abaixo dele, e a tela diz em quanto.

    Nenhum limite é escrito aqui: vêm de `explicacao_metas` e de
    `metas_config.meta_execucao`, que são quem os define.
    """
    import analise_metas as _am
    import explicacao_metas as _expl
    import metas_config as _mc
    saida = {}
    if not dados:
        return saida
    cfg = dados[-1].get("cfg") or {}
    p = (pont or {}).get(u) or {}
    o = (ocio or {}).get(u) or {}
    restam = max(int(uteis or 0) - int(decorridos or 0), 0)
    jornada = float(cfg.get("jornada_diaria_min", 480) or 480)

    # ── HORAS TRABALHADAS ────────────────────────────────────────────────────
    # SEM `hoje`: a apuração chama `horas_devidas_min(dados, cfg)` e deixa o
    # relógio padrão agir (analise_metas:1256). Passar uma data aqui criaria a
    # segunda resposta para "quantas horas o mês exige" — e as duas apareceriam
    # LADO A LADO na mesma tela, uma no rótulo e outra na frase.
    devidas = float(_am.horas_devidas_min(dados, cfg) or 0)
    if devidas:
        feito = (float(p.get("min_trab", 0.0) or 0.0)
                 + float(p.get("min_abono", 0.0) or 0.0))
        banco = float(p.get("banco_antes", 0.0) or 0.0)
        saldo = devidas - feito - banco
        if saldo > 0:
            _bk = (f" O banco de horas ({_hm(banco)}) já foi abatido e não "
                   "cobre." if banco > 0 else
                   " Você não tem banco de horas para abater.")
            saida["HORAS"] = (
                f"Você está com <b>{_hm(saldo)}</b> a menos do que a jornada "
                "exige até ontem, e isso está derrubando a sua meta "
                "individual. Abono e atestado já entram nesta conta."
                + _bk + " O único caminho que resta é <b>hora extra</b>.")

    # ── OCIOSIDADE ───────────────────────────────────────────────────────────
    disp = float(o.get("disp", 0.0) or 0.0)
    if disp > 0:
        parado = float(o.get("ocio", 0.0) or 0.0)
        teto_pc = float(_expl.OCIO_META_NORMAL)
        disp_fim = disp + restam * jornada
        cabe = teto_pc / 100.0 * disp_fim - parado
        # A FOLGA DO DIA, DITA EM VOZ ALTA (dono, 17/12): a equipe lia
        # "3h20 parado" sem saber que a primeira hora de cada dia já tinha
        # saído da conta — e achava que cada ida ao banheiro contava.
        _folga_d = _pc.folga_ocio_dia(cfg=cfg)
        _fr_folga = (f" Nesta conta a folga de <b>{_hm(_folga_d)}</b> de cada "
                     "dia já está descontada." if _folga_d > 0 else "")
        if cabe > 0:
            saida["OCIOSIDADE"] = (
                f"Você já ficou <b>{_hm(parado)}</b> sem cartão rodando." + _fr_folga
                + f" Até o fim do mês ainda cabem no máximo <b>{_hm(cabe)}</b> "
                f"parado — passou disso, o mês fecha acima dos {teto_pc:.0f}%."
                + (f" São cerca de <b>{_hm(cabe / restam)}</b> por dia útil "
                   f"nos <b>{restam}</b> dias úteis que faltam ({SEM_HOJE})."
                   if restam else ""))
        else:
            _pc_fim = parado / disp_fim * 100 if disp_fim else 0.0
            saida["OCIOSIDADE"] = (
                f"Você já ficou <b>{_hm(parado)}</b> sem cartão rodando."
                + _fr_folga + " Mesmo "
                "sem parar nenhum minuto daqui até o fim do mês, o mês fecha "
                f"em <b>{_pc_fim:.0f}%</b> — acima do teto de "
                f"{teto_pc:.0f}%. Este critério não volta neste mês.")

    # ── TEMPO MÉDIO DE EXECUÇÃO ──────────────────────────────────────────────
    atual = (_am._media_execucao_por_membro(dados) or {}).get(u)
    ref = float(cfg.get(f"exec_ref_{u}", 0) or 0) or 120.0
    alvo = (_mc.meta_execucao(cfg, u, ref) or {}).get("alvo")
    # Quantas demandas medidas: a MESMA estrutura de onde sai a média, contada
    # — e não uma segunda definição de "demanda medida".
    n = sum(len(ts) for r in dados
            for ts in ((r.get("tempo_membro_lista") or {}).get(u) or {}).values())
    if atual is not None and alvo and n and atual > alvo:
        m = DEMANDAS_DE_REFERENCIA
        limite = alvo - n * (atual - alvo) / m
        if limite > 0:
            saida["TEMPO"] = (
                f"Sua média é <b>{_hm(atual)}</b> por demanda e o alvo é "
                f"<b>{_hm(alvo)}</b>, em {n} demandas medidas. Para a média do "
                f"mês voltar ao alvo, as próximas <b>{m} demandas</b> precisam "
                f"sair em no máximo <b>{_hm(limite)}</b> cada uma — "
                f"<b>{_hm(atual - limite)}</b> a menos do que você leva hoje.")
        else:
            saida["TEMPO"] = (
                f"Sua média é <b>{_hm(atual)}</b> por demanda e o alvo é "
                f"<b>{_hm(alvo)}</b>, em {n} demandas medidas. O que já passou "
                f"pesa demais: nem {m} demandas instantâneas trazem a média de "
                "volta ao alvo neste mês.")

    # ── FALTA/ATRASO NÃO JUSTIFICÁVEL ────────────────────────────────────────
    # Não se compensa: a contagem é do mês e zera quando o mês vira. Dizer
    # "faça X para voltar" aqui seria mentira — a tela diz o que é verdade, e
    # diz para onde a pessoa vai se discordar do lançamento.
    _ocs = res_ocorr or []
    if _ocs:
        _lim_nj = int(cfg.get("max_faltas_nj_normal",
                              _expl.MAX_FALTAS_NJ_NORMAL) or 0)
        if len(_ocs) > _lim_nj:
            saida["FALTAS"] = (
                f"Você tem <b>{len(_ocs)}</b> ocorrência(s) e o teto do mês é "
                f"<b>{_lim_nj}</b>. Este indicador <b>não se compensa</b> "
                "dentro do mês: a contagem zera quando o mês vira. Falta ou "
                "atraso com motivo previsto e comprovado não entra aqui — se "
                "achar que uma ocorrência foi lançada por engano, fale com o "
                "gestor.")

    # ── ADVERTÊNCIAS ─────────────────────────────────────────────────────────
    advs = sum(int((r.get("cfg") or {}).get(f"adv_{u}", 0) or 0) for r in dados)
    lim = int(cfg.get("max_adv_normal", _expl.MAX_ADV_NORMAL) or 0) * max(len(dados), 1)
    if advs > lim:
        saida["ADVERT"] = (
            f"Você tem <b>{advs}</b> advertência(s) e o teto é <b>{lim}</b>. "
            "Advertência não se compensa dentro do mês: ela sai da conta "
            "quando o período apurado vira.")
    return saida


def resumo_da_pessoa(u, dados, bonus, pont, hoje, ocio=None, ocorr_nj=None):
    """O painel de uma pessoa, a partir da apuração já feita. Puro."""
    import analise_metas as _am
    import explicacao_metas as _expl
    r = dados[-1]
    b = bonus.get(u) or {}
    el = b.get("el") or {}
    sit = b.get("sit_pen") or {}
    pts = float(r.get("pts_membro", {}).get(u, 0) or 0)
    meta = float(r.get("cfg", {}).get(f"meta_{u}", 1500) or 0)
    uteis, dec = _am._dias_uteis_periodo(dados, hoje)
    proj = pts / dec * uteis if dec else 0.0
    crit = b.get("crit_n") or []
    contra = [rot for rot, ok in crit if ok is False]
    medidos_ok = [rot for rot, ok in crit if ok is True]
    # O que a metade individual pagaria com os critérios em dia: a metade do
    # time não depende só dela, e por isso fica como está hoje.
    pot_time, pot_seu = _expl.bonus_percentuais(b.get("col"), b.get("maxx"),
                                                True, False)
    return {
        "pts": pts, "meta": meta, "projecao": proj,
        "pct": (pts / meta * 100) if meta else 0.0,
        "pct_esperado": (dec / uteis * 100) if uteis else 0.0,
        "uteis": uteis, "decorridos": dec,
        "contra": contra, "em_dia": medidos_ok,
        "entra_col": bool(el.get("entra_col")),
        "motivos_col": list(el.get("motivos_col") or []),
        "time": {"saldo": float(r.get("saldo", 0) or 0),
                 "meta": float(r.get("meta_eq", 0) or 0),
                 "bateu": bool(sit.get("bateu_col"))},
        "bonus_hoje": (b.get("pct_time", 0.0), b.get("pct_seu", 0.0)),
        "bonus_em_dia": (pot_time, pot_seu),
        "pendencias": list((pont.get(u) or {}).get("pend") or []),
        # OS DOIS NÍVEIS, LADO A LADO (dono, 10/12): «não estão trazendo os
        # indicadores da meta MAXX de cada um deles». A apuração já calcula os
        # dois (`apuracao_bonus` monta `crit_n` e `crit_x`, analise_metas:1272);
        # o resumo é que jogava `crit_x` fora e a tela só sabia do normal.
        #
        # Vão como LISTA DE PARES, do jeito que a apuração devolve — traduzir
        # para dicionário aqui faria esta tela dizer o que é cada item, e quem
        # diz isso é quem calcula.
        "crit_n": list(crit),
        "crit_x": list(b.get("crit_x") or []),
        "bateu_ind": bool(b.get("ind")),
        "bateu_ind_maxx": bool(b.get("ind_maxx")),
        # A META DO TIME INTEIRA, como `situacao_metas` devolve
        # (placar_core.py:105). Aqui não se copia nada: `pts_destrava_col`,
        # `falta_prox` e `meta_col_efetiva` já vêm em número de lá, e é por
        # isso que o painel Coletivo não depende de pedido nenhum.
        # CARTÕES DELE CONCLUÍDOS SEM PONTUAÇÃO (dono, 10/12): «traga quantos
        # cartões eles possuem de cartão concluído que ainda não possuem
        # pontuação e informe qual mês que eles foram concluídos». A lista vem
        # de `placar_core.concluido_sem_pts`, que passou a carregar os membros;
        # o mês é o do próprio período apurado, e não um palpite.
        "ocorr_nj": list(ocorr_nj or []),
        "sem_pts": [{"card": c.get("card", ""), "lista": c.get("lista", ""),
                     "mes": r.get("label", "")}
                    for r in dados
                    for c in (r.get("concluido_sem_pts") or [])
                    if u in (c.get("membros") or [])],
        # O QUE FAZER PARA VOLTAR À META, em unidade de ação (dono, 11/12).
        "acoes": acoes_de_compensacao(u, dados, pont, ocio, hoje, uteis, dec,
                                      ocorr_nj),
        # A FOLGA DE OCIOSIDADE DO DIA (dono, 17/12): «numa jornada de 9h há 1h
        # de almoço mais 1h por dia de parada permitida; o alerta só aparece
        # quando a ociosidade SOMADA do dia passa de 1h».
        #
        # Os três números saem da MESMA conta que a meta usa: os trechos
        # ociosos que `relogio_ponto.get_ociosidade_mes` já mediu
        # (`ocio[u]["buracos"]`), somados só no dia de hoje. Nada é medido de
        # novo aqui, e nada é recalculado na tela.
        "folga_dia": _pc.situacao_da_folga(
            _pc.ociosidade_de_hoje((ocio or {}).get(u, {}).get("buracos"),
                                   hoje.date() if hasattr(hoje, "date") else hoje),
            _pc.folga_ocio_dia(cfg=(r.get("cfg") or {}))),
        "sit": dict(sit),
        # A PORTA DA META DO TIME, de `_elegibilidade` (analise_metas:1005):
        # pts, meta e o piso de cada nível, para a tela dizer quanto falta
        # para ENTRAR — que é outra conta, e não bater a própria meta.
        "eleg": dict(el),
    }


@st.cache_data(ttl=300, show_spinner=False)
def resumo_do_mes(ano, mes):
    """{username: resumo} do mês, para o time inteiro. Uma apuração por 5 min."""
    import analise_metas as _am
    listas, cards, membros_map, id_p, id_t, id_i = _pc._buscar_board()
    if not listas:
        return {}
    dados = _am._analisar_meses(listas, cards, membros_map, id_p, id_t, id_i,
                                [(ano, mes)], _pc._processar)
    if not dados:
        return {}
    membros = list(_pc.MEMBROS_ATIVOS)
    pont, ocio, tem_ponto, _d, _e = _am._pontualidade_do_periodo(dados, membros)
    medias = _am._media_execucao_por_membro(dados) or {}
    # AS OCORRÊNCIAS DE FALTA/ATRASO, UMA LEITURA SÓ (dono, 11/12). A aba é
    # lida aqui, dentro do cache de 5 minutos, e desce por argumento até o
    # apurador: ler a planilha dentro de `apuracao_bonus` poria uma ida à rede
    # em toda tela que a chama, a cada rerun (passo 8 do protocolo).
    import ocorrencias as _oc
    _linhas_nj = _oc.ler() if _oc.vale_no_mes(ano, mes) else []
    _oc_mes = _oc.do_mes(_linhas_nj, ano, mes)
    _nj = _oc.contar_do_periodo(_linhas_nj, [(ano, mes)])
    bonus = _am.apuracao_bonus(dados, membros, pont, ocio, tem_ponto, medias,
                               faltas_nj=_nj if _oc.vale_no_mes(ano, mes) else None)
    hoje = _pc.agora_br()
    fora = {u: resumo_da_pessoa(u, dados, bonus, pont, hoje, ocio,
                                _oc_mes.get(u))
            for u in membros}
    # OS GRÁFICOS LEEM DAQUI, E NÃO DE UMA SEGUNDA LEITURA DO BOARD (10/12).
    #
    # As sub-abas chamam `_chart_ind_pts`, `_chart_pontuacao_meta` e
    # `_chart_linha_do_tempo`, e todas pedem o `dados` da apuração. Buscar o
    # board de novo lá dentro custaria uma ida ao Trello A CADA clique de
    # sub-aba — o passo 8 do protocolo, custo por passada.
    #
    # A MESMA lista vai para todos: é uma referência só, não seis cópias. E
    # entra DENTRO do dicionário de cada pessoa, e não como chave nova no topo,
    # porque quem mais lê este resultado (`folha_tela`) percorre as chaves
    # esperando que cada uma seja um username.
    for _r in fora.values():
        _r["dados"] = dados
    # AS OCORRÊNCIAS DE CADA UM, para a seta do cartão mostrar data e tipo —
    # e não só o número. Guarda de conteúdo: lista vazia é "nenhuma", e é
    # diferente de "a meta ainda não vale", que `vale_no_mes` responde.
    for _u2, _r2 in fora.items():
        _r2["ocorr_nj"] = list(_oc_mes.get(_u2) or [])
    # O MÊS EM DINHEIRO (dono, 30/10): salário pelo ponto e metas, da MESMA
    # apuração — a aba do dono (`folha_tela`) lê daqui também.
    # O SALÁRIO É DO PERÍODO (30→29), as metas do mês: a RHiD é lida de novo
    # no intervalo da folha, uma semana antes do início (é de lá que sai o
    # banco anterior). Cache de 5 min, como o resto desta apuração.
    try:
        import folha_mes as _fm
        import relogio_ponto as _rp
        from datetime import timedelta as _td
        _ini, _fim = _fm.periodo(ano, mes)
        _ponto, _dp = _rp.get_ponto_do_periodo(_ini - _td(days=7), _fim)
        if _dp.get("erro") and not _ponto:
            raise RuntimeError(f"RHiD: {_dp['erro']}")
        for u, f in _fm.do_mes(ano, mes, dados, _ponto, bonus, hoje).items():
            if u in fora:
                fora[u]["dinheiro"] = f
                # O ponto pendente do PERÍODO da folha, que pode começar no
                # dia 30 do mês anterior — o do mês do calendário não vê.
                if f:
                    fora[u]["pendencias"] = list(f["pendencias"])
    except Exception as e:
        for u in fora:
            fora[u]["dinheiro_erro"] = str(e)[:160]
    return fora


# ── O instante (puro, testável) ──────────────────────────────────────────────
def cartoes_rodando(u, listas, cards, membros_map, com_id=False):
    """[(nome, coluna)] dos cartões EM ANDAMENTO desta pessoa agora. Puro.

    `com_id`: (nome, coluna, id) — o aviso no Trello precisa saber em que
    cartão comentar (`alertas_trello`).

    Rodando é o que o relógio conta: etiqueta de trabalho e nenhuma de
    interrupção (`placar_core._trabalhando`).
    """
    fora = []
    for c in cards or []:
        if u not in [membros_map.get(m) for m in (c.get("idMembers") or [])]:
            continue
        nomes = {(lb.get("name") or "").upper().strip()
                 for lb in (c.get("labels") or [])}
        if nomes & _pc.LABELS_TRABALHO and not (nomes & _pc.LABELS_INTERRUPCAO):
            fora.append((c.get("name", ""), listas.get(c.get("idList"), ""))
                        + ((c.get("id", ""),) if com_id else ()))
    return fora


def demandas_simultaneas(rodando):
    """Os cartões que contam para "duas demandas ao mesmo tempo". Puro.

    A coluna Desativar fica de fora: ali a pessoa confere o que o colega
    desativou, e a demanda já não é dela (dono, 23/10).
    """
    return [x for x in rodando
            if COLUNA_LIVRE not in (x[1] or "").upper()]


def no_expediente(janelas, agora):
    """A pessoa está dentro do expediente batido agora? Puro.

    Janela aberta (sem saída) termina em `agora` (`batidas.janelas_do_dia`);
    um minuto de folga cobre o relógio que andou entre as duas leituras.
    """
    return any(a <= agora <= b + timedelta(minutes=1) for a, b in janelas or [])


# ── A tela ───────────────────────────────────────────────────────────────────
def _hm(minutos):
    m = int(round(minutos or 0))
    return f"{m // 60}h{m % 60:02d}"


def _n(v):
    return f"{v:,.0f}".replace(",", ".")


def aviso_de_ociosidade(folga):
    """(nivel, texto) do aviso de ociosidade do instante. Pura.

    A FOLGA DO DIA (dono, 17/12): «eles param 5 minutos para jogar o lixo fora
    e o sistema grita». Numa jornada de 9h há 1h de almoço MAIS 1h por dia de
    parada permitida; enquanto a ociosidade SOMADA do dia couber nela, o aviso
    é discreto e diz quanto ainda cabe. O vermelho — a frase do dono — só volta
    quando a folga acaba.

    `folga` é o `(usados, restam, estourou)` de `placar_core.situacao_da_folga`,
    e `None` quando a apuração do mês não respondeu: aí o aviso sai sem número
    e NUNCA em vermelho. Dizer "está sendo contabilizada" sem saber se a folga
    acabou é exatamente o alarme falso que esta folga existe para calar.
    """
    if folga is None:
        return "info", (
            "💤 **Nenhum cartão seu está EM ANDAMENTO agora.** Enquanto a "
            "ociosidade do dia couber na folga diária, ela não derruba a sua "
            "meta.")
    usados, restam, estourou = folga
    if estourou:
        return "error", (
            "⚠️ **Ociosidade detectada e sendo contabilizada!!!** A folga do "
            f"dia acabou — você já soma **{_hm(usados)}** parado hoje, e "
            "nenhum cartão seu está EM ANDAMENTO agora.")
    return "info", (
        f"💤 **Folga do dia:** usados **{_hm(usados)}** · restam "
        f"**{_hm(restam)}**. Nenhum cartão seu está EM ANDAMENTO agora — "
        "dentro da folga isso não derruba a sua meta.")


def _alertas_do_instante(u, folga=None, agora=None):
    """Os dois avisos do agora: ociosidade correndo e duas demandas.

    `folga` e o `(usados, restam, estourou)` de `placar_core.situacao_da_folga`
    para HOJE — vem do resumo do mes, que ja mediu os trechos ociosos. Sem ele
    (apuracao que nao respondeu) o aviso sai sem numero, e nunca em vermelho:
    dizer "esta sendo contabilizada" sem saber se a folga acabou e exatamente
    o alarme falso que esta folga existe para calar.

    `agora` so existe para o auto-teste fixar o instante (27/12): com o
    relogio de verdade, o teste da janela 00:01-23:59 reprovava rodando
    entre 23:59 e 00:01. A tela nao passa nada e le o relogio, como sempre.
    """
    try:
        listas, cards, membros_map, *_ = _pc._buscar_board()
    except Exception:
        return
    rodando = cartoes_rodando(u, listas, cards, membros_map)
    duas = demandas_simultaneas(rodando)
    if len(duas) >= 2:
        st.warning(
            f"🟡 **Você está em {len(duas)} demandas ao mesmo tempo:** "
            + " · ".join(f"“{n[:50]}”" for n, _c in duas)
            + ". Ponha INTERROMPIDO numa delas antes de seguir — cartões na "
              "coluna Desativar não contam.")
    if rodando:
        return
    try:
        import batidas as _bat
        from datetime import datetime as _dt
        # COM fuso: as janelas de `batidas` vêm com fuso, e `agora_br()` é
        # ingênua — compará-las estoura (e o aviso sumia em silêncio).
        if agora is None:
            agora = _dt.now(_pc.FUSO)
        reg = (_bat.mapa() or {}).get(u, {}).get(agora.date())
        jan = _bat.janelas_do_dia(reg, agora.date(), _pc.FUSO, agora=agora,
                                  fim_contrato=_pc.horario_de(u)["fim"])
    except Exception:
        return
    if not no_expediente(jan, agora):
        return
    _nivel, _txt = aviso_de_ociosidade(folga)
    if _nivel == "error":
        st.error(_txt)
    else:
        st.info(_txt)


def aparece_para(usuario_logado):
    """Quem ganha a aba: quem é da equipe medida, com qualquer perfil.

    Uma pergunta só para as duas barras do `app.py` (colaborador e admin): o
    Luiz tem perfil admin e ficou sem a tela porque ela morava só na outra."""
    return _pc.username_do_login(usuario_logado) in _pc.MEMBROS_ATIVOS


# PRORROGAÇÃO DO PONTO (dono, 30/11: «abra a exceção somente para hoje, pois
# esse alerta não existia ontem… e ontem dia 29 caiu no domingo»). Nestes
# dias o ponto do período que fechou na véspera continua aberto.
PONTO_PRORROGADO = {date(2026, 11, 30): date(2026, 11, 29)}


def _so_data(d):
    return d.date() if hasattr(d, "date") else d


def _dia_do_ponto(hoje):
    """O dia que decide QUAL período do ponto está aberto. Pura."""
    d = _so_data(hoje)
    return PONTO_PRORROGADO.get(d, d)


def prazo_do_ajuste(hoje):
    """Último dia para ajustar o ponto: o fim do período ABERTO — a véspera do
    pagamento (dia 29 quando o salário cai no 30). O período é um só, o de
    `folha_mes.periodo`: o aviso e o salário não podem discordar. No dia de
    PONTO_PRORROGADO, o prazo é o próprio dia. Pura."""
    import folha_mes as _fm
    if _so_data(hoje) in PONTO_PRORROGADO:
        return _so_data(hoje)
    return _fm.periodo(*_fm.competencia(hoje))[1]


def pendencias_em_aberto(pendencias, hoje):
    """Só as pendências do período ABERTO: as de um período já fechado viraram
    desconto no holerite, e avisar delas com o prazo do mês seguinte seria
    mentir o prazo. Pura."""
    import folha_mes as _fm
    ini = _fm.periodo(*_fm.competencia(_dia_do_ponto(hoje)))[0].isoformat()
    return [p for p in pendencias or [] if str(p.get("data", ""))[:10] >= ini]


def alerta_de_ponto(pendencias, hoje):
    """O aviso do topo do painel: None, ou {"critico", "titulo", "texto"}. Pura.

    Dono, 30/10: alertar o ajuste de ponto que falta, "mais crítico no dia 28
    e 29 por ser o último dia possível", e dizer que o que não for ajustado
    "constará como falta não remunerada ou uso do banco de horas
    automaticamente" — que é o que `folha_mes.apurar` faz com a hora que falta.
    """
    if not pendencias:
        return None
    prazo = prazo_do_ajuste(hoje)
    faltam = (prazo - hoje.date() if hasattr(hoje, "date") else prazo - hoje).days
    n = len(pendencias)
    qtd = f"{n} ajuste{'s' if n > 1 else ''} de ponto pendente{'s' if n > 1 else ''}"
    regra = (f"O que não for ajustado até {prazo:%d/%m} entra AUTOMATICAMENTE como uso do "
             "seu banco de horas e, sem banco, como falta não remunerada, descontada do "
             "salário.")
    if faltam <= 0:
        return {"critico": True, "titulo": f"🚨 HOJE É O ÚLTIMO DIA — {qtd}",
                "texto": regra}
    if faltam == 1:
        return {"critico": True, "titulo": f"🚨 AMANHÃ ({prazo:%d/%m}) É O ÚLTIMO DIA — {qtd}",
                "texto": regra}
    return {"critico": False, "titulo": f"⚠️ Você tem {qtd} · prazo {prazo:%d/%m}",
            "texto": regra}


def _alerta_de_ponto(pendencias, agora):
    a = alerta_de_ponto(pendencias, agora)
    if not a:
        return
    dias = ", ".join(f"{p['data'][8:10]}/{p['data'][5:7]}" for p in pendencias)
    corpo = f"### {a['titulo']}\n\nDias: **{dias}** — veja abaixo, em Ponto pendente.\n\n{a['texto']}"
    (st.error if a["critico"] else st.warning)(corpo)


MESES = ("JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO",
         "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO")


# ── O DIA DE ASSINAR O HOLERITE (dono, 10/12) ────────────────────────────────
#
# «Eles precisam assinar o holerite deles todo dia 29 do mês, no dia 28 precisa
# ter um alerta piscando no topo da tela (…) Caso esse dia venha cair em um dia
# não útil, esses alertas precisam anteceder para o último dia útil antes.»
#
# O 29 não é número solto: é o fim do período que paga o mês
# (`folha_mes._fim_do_periodo`, "do dia 30 do mês anterior até dia 29"). Quem
# decide se um dia é útil é `placar_core.eh_dia_util` — a MESMA função que o
# resto do Studio usa, com o calendário de feriados. Escrever `weekday() < 5`
# aqui daria um sexto dono para a pergunta "este dia é útil?", e já custou
# caro: o painel dizia 22 dias úteis e cobrava ociosidade de 23.
DIA_DE_ASSINAR = 29


def dia_de_assinar(ano, mes):
    """A data-limite para assinar o holerite de (ano, mes). Pura.

    Dia 29; caindo em sábado, domingo ou feriado, RECUA para o último dia
    útil anterior — nunca avança, porque depois do 29 o período já fechou.
    Fevereiro não tem 29 em ano comum: o teto é o último dia do mês.
    """
    import calendar as _cal
    d = date(ano, mes, min(DIA_DE_ASSINAR, _cal.monthrange(ano, mes)[1]))
    while not _pc.eh_dia_util(d):
        d -= timedelta(days=1)
    return d


def vespera_de_assinar(ano, mes):
    """O dia do aviso "AMANHÃ É DIA": o último dia útil ANTES do limite. Pura.

    Não é `limite - 1`: se o limite recuou para a sexta, a véspera é a
    quinta, e não o sábado — um aviso em dia que ninguém trabalha não avisa
    ninguém."""
    d = dia_de_assinar(ano, mes) - timedelta(days=1)
    while not _pc.eh_dia_util(d):
        d -= timedelta(days=1)
    return d


def alerta_do_holerite(hoje, ja_assinou=False):
    """("vespera"|"limite", data_limite) quando há aviso a dar, ou None. Pura.

    Quem já assinou não recebe aviso: o alerta existe para a ação que falta,
    e repetir o chamado a quem cumpriu ensina a ignorar o alerta."""
    d = _so_data(hoje)
    if ja_assinou:
        return None
    limite = dia_de_assinar(d.year, d.month)
    if d == limite:
        return "limite", limite
    if d == vespera_de_assinar(d.year, d.month):
        return "vespera", limite
    return None


def html_do_alerta_holerite(aviso):
    """O aviso piscando, numa linha só. Puro.

    Numa linha porque o markdown do Streamlit fecha o bloco HTML em linha
    vazia e parte tag quebrada em duas linhas num parágrafo (CLAUDE.md).

    O piscar é `animation` em CSS, e não `st.rerun()` em laço: redesenhar a
    tela para fazer um texto piscar roda a apuração inteira a cada segundo —
    é o custo por passada do passo 8 do protocolo.

    A cor NUNCA vai sozinha: a borda e o emoji acompanham o texto, que já
    diz tudo para quem não distingue vermelho."""
    tipo, limite = aviso
    txt = ("AMANHÃ É DIA DE ASSINAR O HOLERITE" if tipo == "vespera"
           else "DIA LIMITE PARA ASSINATURA DO HOLERITE")
    dia = f"{limite.day:02d}/{limite.month:02d}"
    sub = ("Abra a sub-aba <b>Holerite</b> e assine." if tipo == "limite"
           else f"O prazo termina em {dia}. Abra a sub-aba <b>Holerite</b>.")
    return (
        '<div style="border:2px solid #E34948;border-radius:8px;'
        'padding:10px 14px;margin:4px 0 12px;background:#4e3a3a;'
        'animation:msPisca 1.1s ease-in-out infinite;">'
        '<style>@keyframes msPisca{0%,100%{opacity:1}50%{opacity:.45}}</style>'
        '<div style="font-size:16px;font-weight:800;color:#ff8f8f;">'
        f'🚨 {txt}</div>'
        '<div style="font-size:11px;color:var(--ms-texto-sec);margin-top:3px;">'
        f'{sub}</div></div>'
    )


def ultimo_dia_do_mes(hoje):
    d = _so_data(hoje)
    return (d + timedelta(days=1)).month != d.month


def alerta_de_fechamento(hoje, res, pendencias, falta_assinar):
    """O quadro do ÚLTIMO DIA DO MÊS (dono, 30/11: «cada colaborador tem
    destacado… que precisam analisar o ponto e metas individuais para
    solicitação de abonos/ajustes/anexo de atestado… ao virar o mês o sistema
    trava»). None fora do último dia. Pura.

    A trava é real: `abonos.aceita_pedido` recusa data de mês que virou."""
    if not ultimo_dia_do_mes(hoje):
        return None
    contra = [r[:1].upper() + r[1:] for r in res.get("contra") or []]
    fora_col = ("" if res.get("entra_col", True) else
                "; ".join(res.get("motivos_col") or ["abaixo do mínimo"]))
    return {"mes": MESES[_so_data(hoje).month - 1], "contra": contra, "fora_col": fora_col,
            "pend": [f"{p['data'][8:10]}/{p['data'][5:7]}" for p in pendencias or []],
            "assinar": falta_assinar}


def html_do_fechamento(a):
    """O HTML do quadro, numa linha só (o markdown do Streamlit fecha o bloco
    HTML em linha vazia). Pura."""
    # A cor vem por `--ms-texto`, e não só por `color`: `app.py:322` pinta
    # TODO div com `color: var(--ms-texto) !important`, que vence o inline —
    # o aviso amarelo saiu branco (30/11). Trocar a variável no próprio div
    # faz a regra do app.py pintar a cor certa, nos dois temas.
    from html import escape as _e
    li = lambda t: f'<div style="font-size:15px;margin:5px 0;">{t}</div>'
    blk = ('<div style="background:#2a0a0b;border-radius:8px;padding:14px 16px;margin-top:14px;">'
           '<div style="font-size:15px;font-weight:700;--ms-texto:#ffb4b4;color:#ffb4b4;margin-bottom:6px;">{t}</div>{c}</div>')
    if a["contra"] or a["fora_col"]:
        meta = "".join(li(f"❌ <b>{_e(c)}</b>") for c in a["contra"])
        if a["fora_col"]:
            meta += li(f"❌ <b>Fora da meta coletiva:</b> {_e(a['fora_col'])}")
        meta += ('<div style="font-size:15px;margin:5px 0;--ms-texto:#ffb4b4;color:#ffb4b4;">Se algum desses foi trabalho '
                 'que o sistema não viu, peça o abatimento HOJE.</div>')
    else:
        meta = li("✅ Nenhum indicador contra você.")
    if a["pend"]:
        n = len(a["pend"])
        ponto = (li(f"⚠️ <b>{n} dia{'s' if n > 1 else ''} com marcação pendente:</b> "
                    + ", ".join(a["pend"])) + li("Atestado ou justificativa: anexe hoje."))
    else:
        ponto = li("✅ Ponto sem pendência.")
    if a["assinar"]:
        ponto += li(f"✍️ <b>Falta assinar a folha de ponto {_e(a['assinar'])}</b> — o botão está no fim desta tela.")
    return ('<div style="background:#7a0f12;border:3px solid #ff4b4b;border-radius:10px;padding:20px 24px;'
            'margin-bottom:14px;--ms-texto:#fff;color:#fff;">'
            f'<div style="font-size:26px;font-weight:800;">🚨 HOJE É O ÚLTIMO DIA DE {a["mes"]} — CONFIRA O SEU MÊS</div>'
            f'<div style="font-size:17px;margin-top:8px;">À meia-noite o mês FECHA e o Studio <b>TRAVA</b>: '
            f'nenhum abono, ajuste ou atestado de {a["mes"].lower()} poderá ser enviado depois.</div>'
            + blk.format(t="🎯 O QUE ESTÁ IMPEDINDO VOCÊ DE BATER A META", c=meta)
            + blk.format(t="🕘 PONTO", c=ponto)
            + '<div style="background:#ffd54a;--ms-texto:#1a1a1a;color:#1a1a1a;border-radius:8px;padding:14px 16px;margin-top:16px;'
              'font-size:17px;font-weight:800;text-align:center;">⚠️ ESTE CONTROLE DEPENDE ÚNICA E EXCLUSIVAMENTE '
              'DE VOCÊ.<br>O que não for pedido até hoje às 23:59 fica como está.</div></div>')


def _falta_assinar(u, agora, res):
    """«de DD/MM a DD/MM» da folha que a pessoa ainda não assinou, ou ""."""
    try:
        ano, mes = agora.year, agora.month
        ant = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
        ass_ant = _assinaturas_guardadas(*ant) if ant >= INICIO_ASSINATURA else {}
        alvo = holerite_a_assinar(agora, ass_ant, u)
        if alvo is None:
            return ""
        if alvo == (ano, mes) and u in _assinaturas_guardadas(ano, mes):
            return ""
        import folha_mes as _fm
        ini, fim = _fm.periodo(*alvo)
        return f"de {ini:%d/%m} a {fim:%d/%m}"
    except Exception:
        return ""


def _quadro_de_fechamento(u, agora, res, pendencias):
    a = alerta_de_fechamento(agora, res, pendencias, None)
    if not a:
        return False
    a["assinar"] = _falta_assinar(u, agora, res)
    st.markdown(html_do_fechamento(a), unsafe_allow_html=True)
    with st.expander("🙋 Pedir abono / anexar atestado", expanded=False):
        import analise_metas as _am
        _am._secao_pedido_abatimento(u, _pc.MEMBROS_ATIVOS.get(u, u), True, cabecalho=False)
    return True


# ── LOGIN DE DEMONSTRAÇÃO (dono, 09/12) ──────────────────────────────────────
#
# «Números fictícios, somente para eu poder acessar para visualizar os layouts
# e informações se estão corretas, até para criar apresentações com prints sem
# precisar acessar através do login de um deles.»
#
# O padrão é o do `home_gestao.EXEMPLO`: valor fictício, marcado na tela.
#
# POR QUE CRIAR O LOGIN NÃO BASTAVA: `pagina` só desenha para quem está na
# equipe medida (`aparece_para`), e pôr este login na aba `equipe` o faria
# entrar em `placar_core.MEMBROS_ATIVOS` — lido pelo Painel de Metas, pela
# Análise de Metas, pelo headcount e pela folha. Uma pessoa a mais com 0 ponto
# mexeria na meta coletiva e na média de TODO MUNDO. Então o login fica FORA
# da equipe, e esta tela é a única que o reconhece.
#
# E OS NÚMEROS SAEM DOS PRODUTORES DE VERDADE (Forma 7): `resumo_da_pessoa`,
# `folha_mes.ponto_da_pessoa/apurar/metas/aplicar_ajustes` e
# `relogio_ponto.pendencia_do_dia`. Dicionário escrito à mão aqui mediria o meu
# entendimento da forma do dado — que é justamente o que costuma estar errado —
# e mudança no `folha_mes` passaria sem avisar.
#
# NÃO ESCREVE NADA: o login de exemplo não lê planilha, Trello ou RHiD nesta
# tela, não recebe o botão de assinar a folha e não abre o pedido de abono.
LOGIN_DEMO = "operacao"
NOME_EXEMPLO = "Exemplo"
USER_EXEMPLO = "exemplo"
SALARIO_EXEMPLO = 2400.0
# Dia fixo, para o print de hoje ser igual ao de amanhã: 14/09/2026, 10h30.
# O MÊS DA DEMONSTRAÇÃO FICA NO PASSADO, E ISSO NÃO É DETALHE (11/12). Tentei
# movê-lo para janeiro/2027, para a meta nova de falta/atraso aparecer medida,
# e a conta de horas zerou: `analise_metas.horas_devidas_min` pula mês
# POSTERIOR ao de hoje (analise_metas:1369) — mês futuro não tem jornada a
# cobrar. Demonstração em mês futuro mede meio sistema.
DATA_EXEMPLO = datetime(2026, 9, 14, 10, 30)


def eh_demo(usuario_logado):
    """Este login é o de demonstração? Pura.

    Sem caixa e sem acento, como `auth.so_operacional` faz: «Operação»
    digitado com cedilha é o mesmo login que «Operacao».
    """
    import unicodedata as _ud
    txt = "".join(c for c in _ud.normalize("NFD", str(usuario_logado or ""))
                  if _ud.category(c) != "Mn").strip().lower()
    return txt == LOGIN_DEMO


def _dias_do_exemplo(ini, fim, hoje):
    """Os dias da RHiD do período, fictícios, na forma que
    `relogio_ponto._pontualidade_rhid_intervalo` devolve e
    `folha_mes.ponto_da_pessoa` lê. Puro.

    Um dia com batida ímpar (o ajuste pendente que a tela avisa) e um dia de
    30 min a mais, para o banco de horas não aparecer zerado no print.
    """
    import relogio_ponto as _rp
    d_hoje = _so_data(hoje)
    fora, d, _uteis = [], ini, 0
    while d <= fim:
        util = d.weekday() < 5 and not _pc.nome_do_feriado(d)
        reg = {"data": d.isoformat(), "dia_util": util,
               "fechado": d < d_hoje, "faltou": False,
               "batidas": [], "min_trab": 0.0, "min_abono": 0.0,
               "minutos_abonados": 0.0, "pendencia": "", "saldo_banco": None}
        if util:
            # O DIA DA PENDÊNCIA É O 2º ÚTIL DO PERÍODO, e não o dia 3 do mês
            # (11/12). Preso ao número do dia, bastava o mês começar num fim
            # de semana — como janeiro/2027 — para não existir dia 3 útil: a
            # demonstração perdia o aviso de ponto e o auto-teste quebrava com
            # IndexError. O 2º útil existe em todo mês.
            _uteis += 1
            if _uteis == 2:
                # Entrada sem saída: vira "incompleta" em `pendencia_do_dia`.
                reg["batidas"] = ["08:58", "12:03", "13:05"]
                reg["min_trab"] = 425.0
            else:
                reg["batidas"] = ["08:58", "12:03", "13:05", "18:02"]
                reg["min_trab"] = 510.0 if _uteis in (6, 7) else 480.0
            reg["pendencia"] = ((_rp.pendencia_do_dia(
                reg, d_hoje.isoformat(), util) or {}).get("tipo", ""))
        fora.append(reg)
        d += timedelta(days=1)
    return fora


def exemplo(hoje=None):
    """O `res` do colaborador com número fictício, montado pelos produtores
    reais. Puro: nenhuma leitura de planilha, Trello ou RHiD.

    A forma é a de `resumo_do_mes`: o que `resumo_da_pessoa` devolve, mais a
    chave "dinheiro" montada como `folha_mes.do_mes` monta a dela.
    """
    import explicacao_metas as _ex
    import folha_mes as _fm
    hoje = hoje or DATA_EXEMPLO
    ano, mes = hoje.year, hoje.month
    u = USER_EXEMPLO
    # A apuração do mês, na forma que `analise_metas._analisar_meses` devolve.
    dados = [{"filtro_mes": (ano, mes), "label": f"{mes:02d}/{ano}",
              "pts_membro": {u: 1120.0}, "pen_membro": {u: 0},
              "cfg": {"meta_" + u: 1500, "jornada_diaria_min": 480,
                      "adv_" + u: 0, "exec_ref_" + u: 120,
                      # Alvo de execução configurado, como a planilha o grava:
                      # sem ele `meta_execucao` devolve `definida=False` e o
                      # critério sai como "não dá para medir" — e a tela de
                      # exemplo não mostraria o que a equipe vai ver.
                      "exec_alvo_" + u: 90},
              "saldo": 18400.0, "meta_eq": 21000.0, "meta_maxx": 27300.0,
              "pen_qtd": 0, "total_concl": 24, "atrasados": 2,
              "tempo_lista": {}, "pts_lista": {},
              # OS TRECHOS MEDIDOS, na estrutura de `placar_core`: é daqui que
              # saem a média de execução E a contagem de demandas.
              "tempo_membro_lista": {u: {"EDIÇÃO": [142.0, 160.0, 118.0, 171.0,
                                                    133.0, 155.0, 127.0, 164.0]}},
              # NA FORMA QUE `placar_core` grava (Forma 7): card, lista e os
              # membros — é dos membros que a tela separa os cartões DELE.
              "concluido_sem_pts": [
                  {"card": "Caneca Medieval · 3 fotos", "lista": "EDIÇÃO",
                   "membros": [u]},
                  {"card": "Porta 2 Relógio + Jóias", "lista": "EDIÇÃO",
                   "membros": [u]},
                  {"card": "Álbum 200 fotos", "lista": "EDIÇÃO",
                   "membros": ["outro"]}]}]
    # O BÔNUS SAI DO PRODUTOR REAL (Forma 7, corrigida em 10/12).
    #
    # Antes, `crit_n` era uma lista escrita À MÃO aqui dentro — três pares que
    # eu inventei. Enquanto a tela só contava quantos critérios estavam fora,
    # isso passava; a partir do momento em que ela DESENHA cada critério, a
    # demonstração passaria a mostrar nomes que não existem no sistema, e a
    # guarda estaria medindo o meu entendimento em vez do dele.
    #
    # `apuracao_bonus` é quem monta `crit_n`, `crit_x`, `el` e `sit_pen` na
    # produção (analise_metas:1218). Fictício aqui é a ENTRADA — pontos,
    # ociosidade, ponto —, nunca a conta.
    import analise_metas as _am_ex
    _ocio_ex = {u: {"disp": 9240.0, "ocio": 1290.0, "cards": 7950.0,
                    "buracos": []}}
    _pont_ex = {u: {"tol": 0, "tol_ent": 0, "tol_alm": 0, "atr": 0,
                    "atr_ent": 0, "atr_alm": 0, "ocorr": [], "min_atr": 0.0,
                    "banco": 0.0, "banco_antes": 180.0,
                    "min_trab": 26880.0, "min_abono": 0.0}}
    # O SALDO NEGATIVO DE HORAS do exemplo: a jornada do mês até ontem menos o
    # que foi batido. Fica negativo de propósito — é o caso que a equipe
    # precisa entender, e é o que o dono pediu para a tela informar (11/12).
    _pont_ex[u]["min_trab"] = max(
        _am_ex.horas_devidas_min(dados, dados[-1]["cfg"]) - 220.0, 0.0)
    bonus = _am_ex.apuracao_bonus(dados, [u], pont=_pont_ex, ocio=_ocio_ex,
                                  tem_ponto=True,
                                  medias_exec=_am_ex._media_execucao_por_membro(dados))
    # O ponto, pelo mesmo caminho da folha de verdade.
    ini, fim = _fm.periodo(ano, mes)
    pp = _fm.ponto_da_pessoa(_dias_do_exemplo(ini, fim, hoje), ini, fim, hoje, 480.0)
    # UM `pont` SÓ, com o que a produção tem (Forma 7): `_pontualidade_do_periodo`
    # devolve as pendências E os minutos do mês na MESMA chave da pessoa. Dois
    # dicionários separados aqui faziam a demonstração não exercitar a conta de
    # compensação — ela lê `min_trab`, `min_abono` e `banco_antes`.
    pont = {u: {**_pont_ex[u], "pend": list(pp["pendencias"])}}
    res = resumo_da_pessoa(u, dados, bonus, pont, hoje, _ocio_ex)
    _banco_ant = 180.0
    f = _fm.apurar(SALARIO_EXEMPLO, pp["min_trab"], pp["min_abono"], pp["devidas_min"],
                   _banco_ant, pp["faltas"], False, [],
                   horas_do_mes_min=pp["horas_do_mes_min"])
    f["banco_anterior_min"] = _banco_ant
    linhas, pct, valor = _fm.metas(SALARIO_EXEMPLO, bonus[u])
    extra = _fm.aplicar_ajustes(f, valor, None)
    res["dinheiro"] = {"folha": f, "metas": linhas, "pct_metas": pct,
                       "metas_valor": valor, **extra,
                       "faltas": pp["faltas"], "domingo_nas": [],
                       "devidas_min": pp["devidas_min"],
                       "horas_do_mes_min": pp["horas_do_mes_min"],
                       "pendencias": pp["pendencias"], "dias": pp["dias"],
                       "periodo": (ini.isoformat(), fim.isoformat()),
                       "pagamento": _fm.dia_do_pagamento(ano, mes).isoformat(),
                       "total": round(f["salario_pagar"] + extra["metas_pagar"], 2)}
    res["pendencias"] = list(pp["pendencias"])
    # COMO `resumo_do_mes` FAZ: a apuração do mês vai junto, porque é dela que
    # os gráficos das sub-abas leem. Sem isto a demonstração seria mais pobre
    # que a produção, e a guarda mediria menos do que a equipe vê.
    res["dados"] = dados
    return res


def _aviso_exemplo():
    """A tela diz que é exemplo. Sem isto, o print vira número de verdade na
    cabeça de quem olha — e o mesmo aviso existe no `home_gestao`."""
    st.warning("🧪 **TELA DE DEMONSTRAÇÃO — todos os números são fictícios.** "
               "Este acesso existe para conferir layout e tirar print; ele não "
               "está na equipe medida, não altera indicador de ninguém e não "
               f"grava nada. Mês do exemplo: {DATA_EXEMPLO:%m/%Y}.")


# ── AS QUATRO SUB-ABAS (dono, 10/12) ─────────────────────────────────────────
#
# «Crie essas sub abas iguais as da imagem (Painel, Visão geral...)». A imagem
# é a barra de marcação do Painel, que é `st.radio(horizontal=True)` — o mesmo
# componente de `visao_geral.py:623`. NÃO é `st.tabs`: o st.tabs roda o corpo
# de TODAS as abas a cada clique e devolve a escolhida para a primeira, e o
# `checar_interacao.py` reprova por isso.
#
# A ordem é a do dono: a Visão Geral é a que abre.
# AS FRASES DE ABERTURA (dono, 11/12). Uma por sub-aba: a Visão Geral diz o
# que a tela inteira faz; as outras duas dizem o que AQUELA aba mostra. Elas
# moram aqui, juntas, porque são a mesma decisão escrita três vezes — separá-las
# pelo arquivo é como uma delas fica para trás quando a outra muda.
INTRO = {
    "📋 Visão Geral":
        "Nessa tela você verá o resumo das metas, o que você precisa melhorar "
        "na sua <b>meta individual</b> e, abaixo, o que precisa ser melhorado "
        "na <b>meta coletiva</b> para que, ao término do mês, vocês possam "
        "alcançar ambas as metas.",
    "🎯 Meu desempenho individual":
        "Aqui está a <b>sua</b> meta, indicador por indicador: o que já está "
        "dentro, o que está fora e quanto falta em cada um. A meta individual "
        "só fecha com <b>todos</b> os indicadores dentro — e abaixo dos "
        "cartões há a explicação de como cada um é medido.",
    "👥 Desempenho coletivo":
        "Aqui está a meta do <b>time inteiro</b>: o que o time precisa fechar "
        "no mês e as duas portas que decidem se você entra nela. Bater a meta "
        "coletiva é do time; <b>entrar</b> nela é de cada um.",
    "🧾 Holerite":
        "Aqui está o seu holerite do mês e a assinatura dele. O valor das "
        "metas é pago em separado, no 5º dia útil do mês seguinte.",
}


def _intro(aba):
    """A faixa de abertura da sub-aba. Sai calada se a aba não tiver frase."""
    _txt = INTRO.get(aba)
    if not _txt:
        return
    st.markdown(
        '<div style="font-size:14px;line-height:1.65;background:#33383d;'
        'border-left:3px solid #5aa9e6;border-radius:0 7px 7px 0;'
        f'padding:11px 15px;margin:10px 0 14px;">{_txt}</div>',
        unsafe_allow_html=True)


ABAS = ("📋 Visão Geral", "🎯 Meu desempenho individual",
        "👥 Desempenho coletivo", "🧾 Holerite")
CHAVE_ABA = "desemp_sub"


def _aba_escolhida():
    """A sub-aba aberta. Lê da URL na primeira passada, como o `_navegar`.

    O `session_state` morre quando o Railway reinicia; sem a URL, o
    colaborador voltava para a primeira sub-aba a cada deploy. E a escrita
    acontece ANTES de o widget existir: depois dele, escrever na mesma chave
    derruba a tela com StreamlitAPIException (app.py:_navegar)."""
    if CHAVE_ABA not in st.session_state:
        _da_url = str(st.query_params.get(CHAVE_ABA, "")).strip()
        st.session_state[CHAVE_ABA] = _da_url if _da_url in ABAS else ABAS[0]
    _escolhida = st.radio("Sub-aba", ABAS, horizontal=True, key=CHAVE_ABA,
                          label_visibility="collapsed")
    # E A URL GUARDA ONDE A PESSOA ESTÁ (dono, 15/12). Esta função LIA a
    # sub-aba da URL e nunca escrevia nela: o colaborador trocava de sub-aba,
    # recarregava, e voltava para a Visão Geral — a URL continuava dizendo a
    # sub-aba de antes, ou nada. Ler sem escrever é meia navegação.
    #
    # Depois do widget é o único lugar onde esta escrita pode acontecer: ela
    # vai na QUERY, não na chave do widget — escrever em
    # `st.session_state[CHAVE_ABA]` aqui derrubaria a tela com
    # StreamlitAPIException, que é a regra do `app.py:_navegar`.
    if str(st.query_params.get(CHAVE_ABA, "")) != _escolhida:
        st.query_params[CHAVE_ABA] = _escolhida
    return _escolhida


# ── OS CARTÕES DE INDICADOR ──────────────────────────────────────────────────
#
# O rótulo de cada critério vem PRONTO da apuração
# (`analise_metas._criterios_individuais`): "ociosidade (14%, máx 10%)". Esta
# tela não remonta esse texto nem recalcula o número — ela o exibe. Montar a
# frase aqui seria um segundo dono do mesmo número (Forma 5), e foi a regra
# que o dono escreveu em 09/12: conta errada na apuração vira pedido, nunca
# conta nova na minha tela.
def _nome_do_criterio(rotulo):
    """"ociosidade (14%, máx 10%)" -> "OCIOSIDADE". Puro.

    Só separa o nome do detalhe para a frase da Visão Geral — não toca em
    número nenhum."""
    return str(rotulo or "").split(" (")[0].strip().upper()


def _cartao_de_indicador(rotulo, ok, acao="", seta="", seta_vazia=False,
                         itens=None):
    """Um indicador: marca de estado, barra, o rótulo da apuração e a seta.

    `ok=None` é "não dá para medir", e aparece SEMPRE — era disso que a
    equipe reclamava: o critério sumia da tela e ninguém sabia que ele
    existia. Cinza, com o motivo escrito, e não reprova a meta."""
    if ok is True:
        marca, cor, cls = "✅", "#1BAF7A", "ok"
    elif ok is False:
        marca, cor, cls = "❌", "#E34948", "bad"
    else:
        marca, cor, cls = "⚪", "#8a8a8a", "off"
    larg = 100 if ok is True else (62 if ok is False else 0)
    corpo = (
        f'<div style="border:1px solid var(--ms-divisor);border-left:4px solid {cor};'
        f'border-radius:7px;padding:8px 12px;background:var(--ms-metric-bg);'
        f'margin-bottom:6px;{"opacity:.72;" if ok is None else ""}">'
        f'<div style="font-weight:700;font-size:13px;">{marca} {rotulo}</div>'
        f'<div style="height:5px;border-radius:3px;background:#5a5a5a;margin-top:6px;">'
        f'<div style="height:5px;border-radius:3px;width:{larg}%;background:{cor};"></div></div>'
    )
    if acao:
        corpo += ('<div style="margin-top:6px;padding:6px 9px;background:#4d4440;'
                  'border-left:3px solid #EDA100;border-radius:0 4px 4px 0;'
                  'font-size:12px;">▸ <b style="color:#ffcf6b;">PARA BATER:</b> '
                  f'{acao}</div>')
    corpo += "</div>"
    st.markdown(corpo, unsafe_allow_html=True)
    if seta and itens is not None:
        # O REGISTRO DE VERDADE, quando ele existe (dono, 11/12: a seta
        # «trará o registro de cada um deles para eles visualizarem»). Lista
        # vazia é resposta: "nenhuma no mês" — e é diferente de "não tenho o
        # registro", que é o texto do ramo abaixo.
        with st.expander(f"▸ {seta}"):
            if not itens:
                st.caption("Nenhuma ocorrência lançada neste mês.")
            for _i in itens:
                st.markdown(f"- {_i}")
    elif seta and not seta_vazia:
        with st.expander(f"▸ {seta}"):
            st.caption("O registro deste indicador ainda não está exposto pela "
                       "apuração. Pedido aberto aos Indicadores (10/12).")
    elif seta:
        st.caption(f"▸ {seta}")


def _quadro_de_meta(titulo, cor, pct, veredito, ok, regua, desenha_itens):
    """Um dos QUATRO quadrados: normal e MAXX, individual e coletiva.

    Dono, 10/12: «deixe bem nomeado e em quadrados separados para eles
    entenderem o que é um e o que é maxx». O nome de cada um é o que a equipe
    já usa (`explicacao_metas.NOME_IND`, `NOME_IND_MAXX`, `NOME_COL`,
    `NOME_COL_MAXX`) — inventar um sexto nome aqui seria a Forma 5 em texto."""
    _v_cor = "#79e0b8" if ok else "#ff9b9b"
    st.markdown(
        f'<div style="border:2px solid {cor};border-radius:10px 10px 0 0;'
        f'border-bottom:none;padding:10px 15px;background:{cor}22;">'
        f'<div style="font-size:16px;font-weight:800;color:{cor};">{titulo}</div>'
        f'<div style="font-size:12px;color:var(--ms-texto-sec);">paga '
        f'<b style="color:{cor};font-size:14px;">+{pct:.0f}%</b> do salário</div>'
        f'<div style="font-size:12.5px;font-weight:600;color:{_v_cor};'
        f'margin-top:5px;">{veredito}</div>'
        f'<div style="font-size:10.5px;color:var(--ms-texto-sec);margin-top:4px;'
        f'letter-spacing:.4px;">{regua}</div></div>',
        unsafe_allow_html=True)
    desenha_itens()
    st.markdown('<div style="height:10px;"></div>', unsafe_allow_html=True)


def _n_pts(v):
    return _n(v)


# ── SUB-ABA 2: O DESEMPENHO INDIVIDUAL ───────────────────────────────────────
def _aba_individual(u, res, agora):
    import explicacao_metas as _expl
    _falta_pts = max(res["meta"] - res["pts"], 0)
    _acao_pts = (f"faltam <b>{_n_pts(_falta_pts)} pts</b> até o fim do mês."
                 if _falta_pts else "")

    def _itens(crit, acao_pts):
        if not crit:
            st.info("A apuração ainda não devolveu os critérios deste nível.")
            return
        for _rot, _ok in crit:
            _nome = _nome_do_criterio(_rot)
            _ac = acao_pts if (_ok is False and _nome.startswith("PONTUA")) else ""
            _st = ""
            if _nome.startswith("OCIOSIDADE"):
                _st = "Ver o que gerou a ociosidade, trecho a trecho"
            elif _nome.startswith("HORAS"):
                _st = "Ver os dias de falta e de ausência"
            elif _nome.startswith("TEMPO"):
                _st = "Ver cartão a cartão, do mais demorado ao mais rápido"
            elif _nome.startswith("FALTA"):
                _st = "Ver as ocorrências do mês (data, tipo e motivo)"
            elif _nome.startswith("ADVERT"):
                _st = ("Sem registro para abrir: é número lançado pelo gestor "
                       "na configuração do mês.")
            _it = None
            if _nome.startswith("FALTA"):
                import ocorrencias as _oc_r
                _it = [_oc_r.rotulo(_o) for _o in res.get("ocorr_nj") or []]
            _cartao_de_indicador(_rot, _ok, acao=_ac, seta=_st,
                                 seta_vazia=_nome.startswith("ADVERT"),
                                 itens=_it)

    _ok_n = res.get("bateu_ind")
    _ok_x = res.get("bateu_ind_maxx")
    _fora_n = [_nome_do_criterio(r) for r, o in res.get("crit_n") or [] if o is False]
    _fora_x = [_nome_do_criterio(r) for r, o in res.get("crit_x") or [] if o is False]
    _quadro_de_meta(
        "🎯 " + _expl.NOME_IND.upper(), "#1BAF7A", _expl.PCT_INDIVIDUAL_MENSAL,
        ("✅ Batida hoje — todos os indicadores medidos estão dentro." if _ok_n
         else "❌ NÃO batida hoje — fora: " + ", ".join(_fora_n or ["—"])),
        _ok_n,
        f"RÉGUA NORMAL · ociosidade até {_expl.OCIO_META_NORMAL}% · "
        f"advertências até {_expl.MAX_ADV_NORMAL} · pontuação {_n_pts(res['meta'])} pts",
        lambda: _itens(res.get("crit_n"), _acao_pts))
    _quadro_de_meta(
        "⭐ " + _expl.NOME_IND_MAXX.upper(), "#EDA100", _expl.PCT_INDIVIDUAL_MAXX,
        ("✅ Batida hoje — todos os indicadores medidos estão dentro." if _ok_x
         else "❌ NÃO batida hoje — fora: " + ", ".join(_fora_x or ["—"])),
        _ok_x,
        f"RÉGUA MAXX · ociosidade até {_expl.OCIO_META_MAXX}% · "
        f"advertências até {_expl.MAX_ADV_MAXX} · a MAXX TOMA O LUGAR da normal, não soma",
        lambda: _itens(res.get("crit_x"), ""))
    _graficos_individuais(u, res.get("dados") or [])
    _explicacao_oficial(res)


def _explicacao_oficial(res, chave="expl_salario_ind"):
    """A explicação OFICIAL das metas, a mesma da Análise de Metas.

    Dono, 11/12: «vi que a que colocou está bem genérica, na aba individual
    deles possuía uma explicação muito mais detalhada, por que não só traz ela
    para essa tela deles?». Ele está certo — eu tinha escrito um resumo meu ao
    lado de um texto que já existia, pronto e mais completo. Dois textos para
    a mesma pergunta é a Forma 5 em prosa: um dia eles discordam.

    Os limites vão por ARGUMENTO, tirados do `cfg` do mês apurado: assim a
    explicação mostra o teto que está valendo agora, e não o padrão do código.
    `chave` separa o campo de salário de cada sub-aba — duas telas com a mesma
    chave de widget derrubam a página."""
    import explicacao_metas as _expl
    _cfg = {}
    for _r in res.get("dados") or []:
        _cfg = _r.get("cfg") or _cfg
    _expl.render(
        expandido=False, chave_salario=chave,
        # A FOLGA DO DIA VEM DAQUI, do cfg que esta tela ja leu (17/12). Sem
        # ela, `_explicar_indicadores` ia buscar na configuracao de metas a
        # cada desenho — planilha dentro do desenho da tela, e auto-teste
        # dependente do ambiente (`checar_autoteste`).
        folga_min=_pc.folga_ocio_dia(cfg=_cfg),
        min_contrib_n=_cfg.get("min_contrib_normal"),
        min_contrib_x=_cfg.get("min_contrib_maxx"),
        max_adv_n=_cfg.get("max_adv_normal"),
        max_adv_x=_cfg.get("max_adv_maxx"),
        max_nj_n=_cfg.get("max_faltas_nj_normal"),
        max_nj_x=_cfg.get("max_faltas_nj_maxx"))


def _como_funciona_individual():
    import explicacao_metas as _expl
    st.markdown("#### 📖 Como funciona cada meta")
    for _t, _d in (
        ("Pontuação", "a soma dos pontos dos cartões que você concluiu no mês; "
                      "cada tipo de cartão vale um tanto."),
        ("Ociosidade", "tempo dentro do expediente batido no relógio em que "
                       "nenhum cartão seu estava rodando. Almoço, folga e abono "
                       "não entram na conta."),
        ("Horas trabalhadas", "cumprir a jornada do mês. Abono e atestado contam "
                              "como trabalhados; o banco de horas anterior pode "
                              "cobrir o que faltou."),
        ("Tempo médio de execução", "quanto tempo, em média, cada cartão seu "
                                    "levou do início ao fim."),
        ("Advertências", "lançadas pelo gestor. 1ª verbal · 2ª custa um dia e o "
                         "domingo · 3ª estoura a meta."),
    ):
        st.markdown(f"**{_t}** — {_d}")
    st.info(
        f"**Cada meta é um compilado, e são DUAS.** A *{_expl.NOME_IND}* só é "
        f"batida com TODOS os indicadores dentro da régua normal; a "
        f"*{_expl.NOME_IND_MAXX}*, com todos dentro da régua MAXX. A MAXX "
        f"**substitui** a normal: quem bate a MAXX recebe "
        f"{_expl.PCT_INDIVIDUAL_MAXX:.0f}% no lugar dos "
        f"{_expl.PCT_INDIVIDUAL_MENSAL:.0f}%, nunca os dois.")


# ── OS GRÁFICOS ──────────────────────────────────────────────────────────────
#
# NENHUM gráfico é novo. Todos já existem na Análise de Metas e são chamados
# daqui com o MESMO `dados` da apuração — copiar o desenho para cá seria a
# Forma 5, e no dia em que os dois divergissem ninguém saberia qual acreditar.
#
# `dados` vem dentro do próprio resumo (`resumo_do_mes` o guarda em
# `res["dados"]`) e chega por argumento, e não de uma segunda leitura do Trello: ler o board de novo
# aqui dobraria o custo da tela a cada clique de sub-aba.
def _graficos_individuais(u, _dados):
    if not _dados:
        st.caption("Os gráficos aparecem quando a apuração do mês estiver "
                   "disponível.")
        return
    import analise_metas as _am
    try:
        _meses = [m for m in _am._ind_extrair_meses(_dados, u) if m["meta"] > 0]
        _uteis, _dec = _am._dias_uteis_periodo(_dados)
        _ritmo = _am._ritmo_entrada(sum(m["pts"] for m in _meses),
                                    sum(m["meta"] for m in _meses), _uteis, _dec)
        st.markdown("#### 📊 A sua pontuação, mês a mês")
        st.caption("Meta individual contra o realizado · linha de delta.")
        st.markdown(_am._chart_ind_pts(_meses, ritmo=_ritmo),
                    unsafe_allow_html=True)
        st.markdown("#### ⏱️ A linha do tempo do seu dia")
        st.caption("A que horas o trabalho aconteceu e quanto durou cada cartão.")
        st.markdown(_am._chart_linha_do_tempo(_dados, u), unsafe_allow_html=True)
    except Exception as _e:
        st.caption(f"Não consegui desenhar os gráficos: {str(_e)[:140]}")


def _graficos_coletivos(_dados):
    if not _dados:
        st.caption("Os gráficos aparecem quando a apuração do mês estiver "
                   "disponível.")
        return
    import analise_metas as _am
    try:
        st.markdown("#### 📊 A pontuação do time, mês a mês")
        st.caption("As barras são as DUAS metas — Coletiva e MAXX — e a linha "
                   "é o realizado: passou da barra, aquela meta foi batida.")
        st.markdown(_am._chart_pontuacao_meta(_dados), unsafe_allow_html=True)
        st.markdown("#### ⏱️ A linha do tempo do dia — equipe")
        st.caption("Cada execução de qualquer pessoa, no relógio do dia. "
                   "Sem nome de ninguém: só os blocos.")
        st.markdown(_am._chart_linha_do_tempo(_dados, _am.EQUIPE),
                    unsafe_allow_html=True)
    except Exception as _e:
        st.caption(f"Não consegui desenhar os gráficos: {str(_e)[:140]}")


# ── SUB-ABA 3: O DESEMPENHO COLETIVO ─────────────────────────────────────────
#
# Este painel NÃO depende de pedido nenhum: `placar_core.situacao_metas`
# (placar_core.py:105) já devolve cada número separado — `meta_col_efetiva`,
# `pts_destrava_col`, `falta_prox` — e `_elegibilidade` devolve o piso de
# entrada. A tela só exibe.
def _aba_coletivo(u, res, agora):
    import explicacao_metas as _expl
    sit = res.get("sit") or {}
    el = res.get("eleg") or {}
    _t = res["time"]

    def _bloco(maxx):
        _alvo = sit.get("meta_maxx_efetiva" if maxx else "meta_col_efetiva") or 0
        _saldo = _t["saldo"]
        _pts_ok = sit.get("pts_maxx_ok" if maxx else "pts_col_ok")
        _pen_ok = sit.get("pen_maxx_ok" if maxx else "pen_col_ok")
        _teto = sit.get("max_x" if maxx else "max_n") or 0
        _falta = max(float(_alvo) - float(_saldo), 0.0)
        _cartao_de_indicador(
            f"pontuação do time ({_n_pts(_saldo)} de {_n_pts(_alvo)} pts)",
            bool(_pts_ok),
            acao=(f"faltam <b>{_n_pts(_falta)} pts</b> para o time."
                  if _falta else ""),
            seta="Ver a contribuição por dia (o total do time, sem nome)")
        _destrava = sit.get("pts_destrava_maxx" if maxx else "pts_destrava_col")
        _ac_pen = ""
        if not _pen_ok and _destrava:
            _ac_pen = (f"<b>{_n_pts(_destrava)} pts</b> acima da meta apagam as "
                       "ocorrências que faltam.")
        elif not _pen_ok and sit.get("falta_prox"):
            _ac_pen = (f"<b>{_n_pts(sit['falta_prox'])} pts</b> acima da meta "
                       "apagam a próxima ocorrência.")
        _cartao_de_indicador(
            f"teto de penalidades ({sit.get('pen_efetiva', 0)} de {_teto} permitidas)",
            bool(_pen_ok), acao=_ac_pen,
            seta="Ver as penalidades do mês (data e motivo)")
        # OS DOIS PORTEIROS. Entrar na meta do time é de cada um, e bater a
        # meta do time é do time — `_elegibilidade` separa as duas contas de
        # propósito (analise_metas:1005). É o caso de ver o time comemorar e
        # não receber, e por isso ele mora aqui, escrito.
        _piso = el.get("min_x" if maxx else "min_n") or 0
        _pct = float(el.get("pct") or 0.0)
        _meta_u = float(el.get("meta") or 0.0)
        _falta_u = max(_meta_u * _piso / 100.0 - float(el.get("pts") or 0.0), 0.0)
        _entra = bool(el.get("entra_maxx" if maxx else "entra_col"))
        _cartao_de_indicador(
            f"porteiro — mínimo da sua meta individual ({_pct:.0f}%, mín {_piso}%)",
            _entra or not el,
            acao=(f"mais <b>{_n_pts(_falta_u)} pts</b> na SUA meta. Sem isso o "
                  "time fecha e a metade do time não vem para você."
                  if _falta_u and not _entra else ""))
        _adv = int(el.get("advs") or 0)
        _lim = int(el.get("lim_adv_x" if maxx else "lim_adv_n") or 0)
        _cartao_de_indicador(
            f"porteiro — teto de advertências ({_adv} de {_lim})",
            _adv <= _lim, seta="")

    _ok_n = bool(sit.get("bateu_col")) and bool(el.get("entra_col", True))
    _ok_x = bool(sit.get("bateu_maxx")) and bool(el.get("entra_maxx", True))
    _quadro_de_meta(
        "👥 " + _expl.NOME_COL.upper(), "#5aa9d6", _expl.PCT_COLETIVO_MENSAL,
        ("✅ Batida hoje, e você está dentro dela." if _ok_n
         else "❌ NÃO batida hoje — veja abaixo qual indicador está fora."),
        _ok_n,
        f"RÉGUA NORMAL · penalidades até {sit.get('max_n', 0)} · "
        f"porteiro {el.get('min_n', 0)}% da sua meta · "
        f"advertências até {el.get('lim_adv_n', 0)}",
        lambda: _bloco(False))
    _quadro_de_meta(
        "⭐ " + _expl.NOME_COL_MAXX.upper(), "#EDA100", _expl.PCT_COLETIVO_MAXX,
        ("✅ Batida hoje, e você está dentro dela." if _ok_x
         else "❌ NÃO batida hoje — veja abaixo qual indicador está fora."),
        _ok_x,
        f"RÉGUA MAXX · penalidades até {sit.get('max_x', 0)} · "
        f"porteiro {el.get('min_x', 0)}% da sua meta · "
        f"advertências até {el.get('lim_adv_x', 0)} · a MAXX TOMA O LUGAR da normal",
        lambda: _bloco(True))
    _graficos_coletivos(res.get("dados") or [])
    _explicacao_oficial(res, "expl_salario_col")


def _como_funciona_coletivo():
    import explicacao_metas as _expl
    st.markdown("#### 📖 Como funciona cada meta")
    for _t, _d in (
        ("Pontuação do time", "a soma dos pontos de todo mundo no mês, contra a "
                              "meta da equipe."),
        ("Teto de penalidades", "quantas ocorrências a equipe pode ter. "
                                "Estourou, a meta do mês SOBE: cada bloco de "
                                "pontos acima da meta apaga uma ocorrência."),
        ("Porteiro — mínimo da sua meta", "quem não fez o mínimo da PRÓPRIA meta "
                                          "não entra na meta do time, mesmo que o "
                                          "time feche. Conta só pontuação — não é "
                                          "bater o individual."),
        ("Porteiro — teto de advertências", "passou do limite, você fica de fora "
                                            "da meta do time."),
    ):
        st.markdown(f"**{_t}** — {_d}")
    st.info(
        f"**São DUAS metas do time, e cada uma é um compilado.** A "
        f"*{_expl.NOME_COL}* precisa dos indicadores do time dentro da régua "
        f"normal E dos dois porteiros; a *{_expl.NOME_COL_MAXX}*, dos mesmos na "
        f"régua MAXX. A MAXX **substitui** a normal: "
        f"{_expl.PCT_COLETIVO_MAXX:.0f}% no lugar dos "
        f"{_expl.PCT_COLETIVO_MENSAL:.0f}%, nunca os dois.")


# ── SUB-ABA 1: A VISÃO GERAL ─────────────────────────────────────────────────
#
# Dono, 10/12: «a aba visão geral é para ter o resumo de como a meta coletiva e
# individual estão e para os avisos que eles precisam se atentar». Por isso ela
# não tem gráfico nenhum: quem quer gráfico abre a sub-aba do assunto.
#
# A frase de cada quadrante usa o RÓTULO que a apuração escreveu — "ociosidade
# (14%, máx 10%)" —, e não um texto remontado aqui. Dois textos para o mesmo
# critério seriam duas versões da mesma regra, e a tela de entrada diria uma
# coisa e a Análise de Metas outra.
def _resumo_de_meta(titulo, bateu, fora, dentro, rodape):
    """O quadrante da Visão Geral — o layout que o dono aprovou em 10/12.

    `fora` é uma lista de dicionários: {"nome", "deveria", "esta", "acao"}.
    `deveria`/`esta`/`acao` são opcionais: critério cujo número a apuração
    ainda não devolve separado entra só com o `nome` e com o rótulo que ela
    deu. Escrever um número aqui para preencher o espaço seria inventar — a
    tela diz o que sabe, e diz quando não sabe.

    Nada se recalcula: toda conta é subtração de números que a apuração já
    devolveu (`pts`, `meta`, `sit`, `eleg`). A regra de cada critério continua
    morando em quem a calcula."""
    cor = "#1BAF7A" if bateu else "#E34948"
    cab = (f'<div style="border:2px solid {cor};border-radius:10px;'
           f'padding:12px 15px;background:{cor}14;margin-bottom:10px;">'
           f'<div style="font-size:15px;font-weight:800;color:{cor};'
           f'margin-bottom:7px;">{titulo}</div>')
    if bateu:
        cab += ('<div style="font-size:13.5px;font-weight:700;color:#79e0b8;">'
                "✅ Todos os indicadores dentro da meta, continue assim e "
                "baterá ela.</div>")
    else:
        for i, f in enumerate(fora):
            if i:
                cab += ('<div style="height:1px;background:var(--ms-divisor);'
                        'margin:10px 0;"></div>')
            cab += ('<div style="font-size:13.5px;font-weight:700;'
                    f'color:#ff9b9b;">Seu indicador <b>{f["nome"]}</b> está '
                    "abaixo da meta!!!</div>")
            if f.get("deveria") and f.get("esta"):
                cab += ('<div style="font-size:13px;margin-top:3px;">Deveria '
                        f'estar em <b>{f["deveria"]}</b> e está em '
                        f'<b>{f["esta"]}</b>.</div>')
            elif f.get("rotulo"):
                cab += ('<div style="font-size:13px;margin-top:3px;">'
                        f'{f["rotulo"]}</div>')
            if f.get("acao"):
                cab += ('<div style="margin-top:6px;padding:6px 10px;'
                        'background:#4d4440;border-left:3px solid #EDA100;'
                        'border-radius:0 4px 4px 0;font-size:12.5px;">▸ '
                        f'{f["acao"]}</div>')
            else:
                cab += ('<div style="margin-top:6px;font-size:12px;'
                        'color:var(--ms-texto-sec);">▸ O quanto falta deste '
                        "indicador ainda não vem separado da apuração — "
                        "o registro dele está na sub-aba do detalhe.</div>")
    _d = ""
    if dentro and not bateu:
        _d = (f"O outro indicador está dentro. " if dentro == 1 else
              f"Os outros {dentro} indicadores estão dentro. ")
    cab += ('<div style="height:1px;background:var(--ms-divisor);'
            'margin:10px 0 7px;"></div>'
            '<div style="font-size:11.5px;color:var(--ms-texto-sec);">'
            f'{_d}{rodape}</div></div>')
    st.markdown(cab, unsafe_allow_html=True)


def _dias_que_faltam(res):
    """Dias úteis que sobram — e HOJE NÃO ENTRA.

    `_am._dias_uteis_periodo:1371` conta o mês corrente ATÉ hoje, então hoje
    já está em `decorridos`. O dono confirmou em 11/12 que pode ser assim, e
    pediu que a tela diga: o divisor é de amanhã em diante, o que deixa o
    ritmo exigido um pouco maior — e nunca menor do que a pessoa precisa."""
    return max(int(res.get("uteis", 0)) - int(res.get("decorridos", 0)), 0)


SEM_HOJE = "sem contar hoje"


def _por_dia(falta, res, unidade="pts"):
    """"~X por dia útil nos N que faltam, sem contar hoje". Puro.

    O "sem contar hoje" não é enfeite: sem ele a pessoa divide por 13 e acha
    que está no ritmo quando está atrás dele."""
    restam = _dias_que_faltam(res)
    if restam <= 0 or falta <= 0:
        return ""
    _v = _n_pts(falta / restam) if unidade == "pts" else _hm(falta / restam)
    _u = " pts" if unidade == "pts" else ""
    return (f" — cerca de <b>{_v}{_u} por dia útil</b> nos <b>{restam}</b> "
            f"dias úteis que faltam ({SEM_HOJE})")


def _fora_individual(res):
    """Os critérios individuais fora da meta, com número onde ele existe."""
    saida = []
    for rot, ok in res.get("crit_n") or []:
        if ok is not False:
            continue
        nome = _nome_do_criterio(rot)
        item = {"nome": nome, "rotulo": rot}
        # O QUE FAZER vem da apuração desta pessoa, e não de um texto fixo.
        for _ch, _ac in (res.get("acoes") or {}).items():
            if nome.startswith(_ch):
                item["acao"] = _ac
        if nome.startswith("PONTUA"):
            falta = max(res["meta"] - res["pts"], 0)
            item["deveria"] = f"{_n_pts(res['meta'])} pts"
            item["esta"] = f"{_n_pts(res['pts'])} pts"
            item["acao"] = (f"Precisa compensá-lo com <b>{_n_pts(falta)} pts"
                            "</b> até o fim do mês"
                            + _por_dia(falta, res)
                            + " — para voltar a estar dentro da meta.")
        saida.append(item)
    return saida


def _fora_coletivo(res):
    """O mesmo para a meta do time. `sit` e `eleg` já trazem tudo em número."""
    sit = res.get("sit") or {}
    el = res.get("eleg") or {}
    saida = []
    if not sit.get("pts_col_ok"):
        alvo = float(sit.get("meta_col_efetiva") or res["time"]["meta"] or 0)
        atual = float(res["time"]["saldo"] or 0)
        falta = max(alvo - atual, 0)
        saida.append({
            "nome": "PONTUAÇÃO DO TIME",
            "deveria": f"{_n_pts(alvo)} pts", "esta": f"{_n_pts(atual)} pts",
            "acao": (f"O time precisa de <b>{_n_pts(falta)} pts</b> até o fim "
                     "do mês" + _por_dia(falta, res) + " no time inteiro."),
        })
    if not sit.get("pen_col_ok"):
        saida.append({
            "nome": "TETO DE PENALIDADES",
            "deveria": f"até {sit.get('max_n', 0)}",
            "esta": f"{sit.get('pen_efetiva', 0)}",
            "acao": ("O time precisa compensá-lo com <b>"
                     f"{_n_pts(sit.get('falta_prox') or 0)} pts acima da meta"
                     "</b> para apagar a próxima ocorrência."),
        })
    if el and not el.get("entra_col", True):
        _pct = float(el.get("pct") or 0)
        _min = float(el.get("min_n") or 0)
        _falta = max(el.get("meta", 0) * _min / 100.0 - el.get("pts", 0), 0)
        item = {"nome": "PORTEIRO — MÍNIMO DA SUA META",
                "deveria": f"{_min:.0f}% da sua meta",
                "esta": f"{_pct:.0f}%",
                "acao": ("Você não entra na meta do time enquanto não fizer "
                         f"esse mínimo. Faltam <b>{_n_pts(_falta)} pts</b>.")}
        if _pct >= _min:
            # Fora por advertência, e não por pontuação: o motivo é outro, e
            # quem o escreve é a apuração.
            item = {"nome": "PORTEIRO",
                    "rotulo": "; ".join(el.get("motivos_col") or [])}
        saida.append(item)
    return saida


def _aviso_sem_pontuacao(res):
    """Cartões concluídos dele que ficaram sem pontuação, e em que mês."""
    itens = res.get("sem_pts") or []
    if not itens:
        return
    por_mes = {}
    for c in itens:
        por_mes[c["mes"]] = por_mes.get(c["mes"], 0) + 1
    _linhas = " · ".join(f"{m} (<b>{q}</b>)" for m, q in sorted(por_mes.items()))
    st.markdown(
        '<div style="border:1px solid #EDA100;border-radius:8px;'
        'padding:10px 13px;background:#EDA10014;margin-bottom:8px;">'
        '<div style="font-weight:700;font-size:13.5px;">🧾 '
        + (f'{len(itens)} cartão concluído ainda sem pontuação' if len(itens) == 1
           else f'{len(itens)} cartões concluídos ainda sem pontuação')
        + '</div>'
        '<div style="font-size:12.5px;margin-top:4px;">Concluídos e com o '
        'campo PONTOS vazio no Trello — eles não entram na sua soma até '
        f'alguém preencher. Mês da conclusão: {_linhas}.</div></div>',
        unsafe_allow_html=True)


def _visao_geral(u, res, agora, _pend_ab, demo):
    _fora_n = _fora_individual(res)
    _dentro_n = len([1 for _r, _o in res.get("crit_n") or [] if _o is True])
    _resumo_de_meta("🎯 Meta individual", res.get("bateu_ind"), _fora_n,
                    _dentro_n,
                    "Detalhe, com o registro de cada indicador, na sub-aba "
                    "«Meu desempenho individual».")
    sit = res.get("sit") or {}
    el = res.get("eleg") or {}
    _fora_c = _fora_coletivo(res)
    _dentro_c = len([1 for _k in ("pts_col_ok", "pen_col_ok") if sit.get(_k)])
    _resumo_de_meta("👥 Meta coletiva",
                    bool(sit.get("bateu_col")) and bool(el.get("entra_col", True)),
                    _fora_c, _dentro_c,
                    "Detalhe na sub-aba «Desempenho coletivo».")

    st.markdown("#### 🔔 Avisos para você se atentar")
    _aviso_sem_pontuacao(res)
    # O QUADRO DO ÚLTIMO DIA DO MÊS já traz o ponto dentro dele; só quando ele
    # não aparece é que o aviso de sempre entra. Na demonstração o quadro fica
    # de fora: ele abre o pedido de abono, que GRAVA na planilha.
    if demo or not _quadro_de_fechamento(u, agora, res, _pend_ab):
        _alerta_de_ponto(_pend_ab, agora)
    # O QUE FAZER EM CADA DIA PENDENTE. O aviso de cima diz que há pendência e
    # até quando dá para resolver; sem estas linhas a pessoa não sabe qual dia
    # é, nem por onde se resolve — e foi o que eu quase deixei cair ao mudar a
    # tela de lugar (o `checar_tela` pegou).
    for _p in _pend_ab or []:
        _d = f"{_p['data'][8:10]}/{_p['data'][5:7]}"
        if _p["tipo"] == "sem_batida":
            st.warning(f"**{_d}** · dia útil sem nenhuma batida e sem abono. "
                       "Se foi atestado ou outro motivo, envie a justificativa "
                       "pelo app da RHiD (Minhas solicitações) ou fale com o RH.")
        else:
            st.warning(f"**{_d}** · marcação faltando — batidas do dia: "
                       + ", ".join(_p["batidas"]))
    _faltam = (prazo_do_ajuste(agora) - _so_data(agora)).days
    if 0 <= _faltam <= 7:
        st.warning(f"**O mês fecha em {_faltam} dia(s).** Depois de virar o "
                   "mês, pedido de abono e ajuste de ponto não são mais "
                   "aceitos.")
    st.markdown(
        '<div style="border:1px dashed #5aa9e6;border-radius:8px;'
        'padding:11px 14px;text-align:center;font-size:13.5px;'
        'margin-top:10px;">💬 <b>Qualquer dúvida sobre qualquer indicador de '
        'metas, pergunte no chat ao lado</b> — ele lê a mesma apuração '
        'desta tela.</div>', unsafe_allow_html=True)


def _aba_holerite(u, agora, res):
    _meu_mes_em_dinheiro(res)
    _meu_holerite(u, agora, res)


def pagina(usuario_logado):
    # UMA TELA, DUAS FONTES (dono, 09/12): o login de demonstração troca o
    # DADO, nunca o desenho. Copiar o desenho para uma tela de exemplo seria a
    # Forma 5 — a demonstração passaria a mostrar um layout que a equipe não vê.
    _demo = eh_demo(usuario_logado)
    u = USER_EXEMPLO if _demo else _pc.username_do_login(usuario_logado)
    if not _demo and not aparece_para(usuario_logado):
        st.info("Esta tela mostra o desempenho de quem está na equipe "
                "medida. Seu usuário não está nela.")
        return
    if _demo:
        _aviso_exemplo()
        agora = DATA_EXEMPLO
        res = exemplo(agora)
    else:
        # O AVISO DO INSTANTE FICA NO TOPO, mas o NÚMERO dele (a folga do dia)
        # vem do resumo do mês, que é lido logo abaixo. O Streamlit desenha na
        # ordem em que se chama, então o lugar é reservado antes e preenchido
        # depois — em vez de uma segunda leitura do board só para o aviso.
        _slot_alerta = st.container()
        agora = _pc.agora_br()
        _erro_res = ""
        with st.spinner("Lendo o seu mês…"):
            try:
                res = (resumo_do_mes(agora.year, agora.month) or {}).get(u)
            except Exception as e:
                res, _erro_res = None, str(e)[:160]
        with _slot_alerta:
            _alertas_do_instante(u, (res or {}).get("folga_dia"))
        if _erro_res:
            st.error(f"Não consegui montar o seu resumo: {_erro_res}")
            return
        if not res:
            st.warning("Ainda não há dado do mês para mostrar.")
            return

    nome = NOME_EXEMPLO if _demo else _pc.MEMBROS_ATIVOS.get(u, u).split(" ")[0]
    st.markdown(f"## Olá, {nome} 👋")
    st.caption(f"Seu mês até agora · {res['decorridos']} de {res['uteis']} "
               "dias úteis · atualiza a cada 5 minutos")
    _pend_ab = pendencias_em_aberto(res["pendencias"], agora)

    # O ALERTA DO HOLERITE FICA NO TOPO, ANTES DA BARRA DE SUB-ABAS (dono,
    # 10/12), para aparecer em qualquer uma delas. Quem já assinou não recebe
    # aviso; a leitura das assinaturas pode falhar (planilha), e aviso é a
    # última coisa que pode derrubar a tela de alguém.
    _assinou = False
    if not _demo:
        try:
            _assinou = not _falta_assinar(u, agora, res)
        except Exception:
            _assinou = False
    _av = alerta_do_holerite(agora, ja_assinou=_assinou)
    if _av:
        st.markdown(html_do_alerta_holerite(_av), unsafe_allow_html=True)

    _aba = _aba_escolhida()
    # A FRASE VEM DEPOIS DA BARRA e antes do conteúdo, em TODA sub-aba: é o
    # primeiro texto que a pessoa lê ao trocar de aba, e ele diz o que ela
    # está olhando.
    _intro(_aba)
    if _aba == ABAS[1]:
        _aba_individual(u, res, agora)
    elif _aba == ABAS[2]:
        _aba_coletivo(u, res, agora)
    elif _aba == ABAS[3]:
        _aba_holerite(u, agora, res)
    else:
        _visao_geral(u, res, agora, _pend_ab, _demo)


def _brl_md(v):
    """Real no formato brasileiro, com o $ escapado para o markdown."""
    s = f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return "R\\$ " + s


# A assinatura começa no período de outubro/2026: o que veio antes não teve
# holerite no Studio, e cobrar assinatura dele seria um aviso eterno.
INICIO_ASSINATURA = (2026, 10)


@st.cache_data(ttl=300, show_spinner=False)
def _assinaturas_guardadas(ano, mes):
    import holerite as _hl
    return _hl.assinaturas(ano, mes)


def holerite_a_assinar(hoje, assinados_ant, u):
    """(ano, mes) do holerite que a pessoa ainda precisa assinar, ou None.

    O do mês corrente quando o pagamento dele já chegou (dia 30); senão o do
    mês anterior, se ficou sem assinar. Pura."""
    import holerite as _hl
    d = hoje.date() if hasattr(hoje, "date") else hoje
    if _hl.pode_assinar(d.year, d.month, d):
        return d.year, d.month
    ant = (d.year - 1, 12) if d.month == 1 else (d.year, d.month - 1)
    if ant >= INICIO_ASSINATURA and u not in (assinados_ant or {}):
        return ant
    return None


def _meu_holerite(u, agora, res):
    """O holerite do colaborador, igual ao do dono, e o botão de assinar.

    Na demonstração o MESMO bloco é desenhado, mas sem ler as assinaturas
    gravadas e sem o botão de assinar: assinar grava na planilha
    (`holerite.assinar`), e o acesso de print não escreve nada.

    QUEM É A DEMONSTRAÇÃO SAI DO `u`, e não de um parâmetro novo: a linha
    `_meu_holerite(u, agora, res)` é a âncora de `checar_mutacao.py:4673`, a
    guarda que prova que o holerite não some do painel do colaborador. Mudar a
    chamada deixaria aquela guarda sem o trecho para mutar — e ela é de outra
    conversa (Otimização/Layout), que eu não edito.
    """
    import holerite as _hl
    d = res.get("dinheiro")
    if not d:
        return
    demo = (u == USER_EXEMPLO)
    nome = NOME_EXEMPLO if demo else _pc.MEMBROS_ATIVOS.get(u, u)
    if demo:
        _bloco_holerite(u, nome, (agora.year, agora.month), d, None, False)
        return
    ano, mes = agora.year, agora.month
    ant = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    try:
        ass_ant = _assinaturas_guardadas(*ant) if ant >= INICIO_ASSINATURA else {}
        ass_cur = _assinaturas_guardadas(ano, mes)
    except Exception as e:
        st.error(f"Não consegui ler as assinaturas da folha de ponto: {str(e)[:120]}")
        return
    alvo = holerite_a_assinar(agora, ass_ant, u)
    if alvo == ant:
        try:
            d_alvo = ((resumo_do_mes(*ant) or {}).get(u) or {}).get("dinheiro")
        except Exception:
            d_alvo = None
        if d_alvo:
            st.error(f"✍️ Falta assinar a folha de ponto de {ant[1]:02d}/{ant[0]}.")
            _bloco_holerite(u, nome, ant, d_alvo, None, True)
    st.markdown("---")
    _fechado = d["folha"]["fechado"]
    _bloco_holerite(u, nome, (ano, mes), d, ass_cur.get(u),
                    alvo == (ano, mes) and u not in ass_cur)
    if not _fechado:
        st.caption(f"Prévia do período aberto. A assinatura é liberada no dia "
                   f"{d['pagamento'][8:10]}/{d['pagamento'][5:7]}, depois do fechamento.")


def _bloco_holerite(u, nome, am, d, assinatura, pode):
    import holerite as _hl
    st.markdown("#### 🧾 Meu holerite")
    st.markdown(_hl.html(d, nome, assinatura), unsafe_allow_html=True)
    if not pode:
        return
    ini, fim = d["periodo"]
    if st.button(f"✍️ Conferi e assino a folha de ponto de {ini[8:10]}/{ini[5:7]} a "
                 f"{fim[8:10]}/{fim[5:7]}", type="primary", key=f"assinar_{am[0]}_{am[1]}"):
        try:
            _hl.assinar(am[0], am[1], u, nome, d)
        except Exception as e:
            st.error(f"Não consegui gravar a assinatura: {str(e)[:120]}")
            return
        _assinaturas_guardadas.clear()
        st.rerun()


def _meu_mes_em_dinheiro(res):
    """Salário pelo ponto, banco de horas e metas (dono, 30/10)."""
    import folha_mes as _fm
    import headcount as _hc
    d = res.get("dinheiro")
    st.markdown("---")
    st.markdown("#### 💰 Meu mês em dinheiro")
    if not d:
        st.caption("Seu salário ainda não está cadastrado na folha — fale com o RH."
                   if "dinheiro_erro" not in res else
                   f"Não consegui montar: {res['dinheiro_erro']}")
        return
    f = d["folha"]
    agora = _pc.agora_br()
    q = _hc.quinto_dia_util(agora.year, agora.month)
    st.caption("Pelo ponto da RHiD até ontem · horas devidas: "
               f"{_fm.h(d['devidas_min']).lstrip('+')} (8h por dia útil)")
    a, b, c = st.columns(3)
    with a.container(border=True):
        st.caption("SALÁRIO DO MÊS · PAGO DIA 30")
        st.markdown(f"### {_brl_md(f['salario_se_fechasse_hoje'])}")
        st.markdown(f"Base **{_brl_md(f['salario'])}**")
        if f.get("desconto_no_bonus") and f.get("desconto_total"):
            st.markdown(f":orange[Descontos de {_brl_md(f['desconto_total'])} serão abatidos "
                        "das metas do 5º dia útil — o salário fica integral.]")
        elif f.get("desconto_manual"):
            st.markdown(f":red[Descontos lançados pelo gestor: − {_brl_md(f['desconto_manual'])}]")
        if f["desconto"] and not f.get("desconto_no_bonus"):
            # Com a marca do domingo, o desconto pode existir sem banco
            # negativo: "0h00 no banco" seria mentira na tela dele.
            _partes = ([f"{_fm.h(-f['negativo_min'])} no mês"] if f["negativo_min"] else []) \
                + ([f"{f['semanas_falta']} domingo(s) de falta de dia inteiro"]
                   if f["semanas_falta"] else [])
            # O valor que o gestor informou, quando informou (10/11).
            _dp = f["desconto"] if f.get("desconto_ponto_gestor") is None else f["desconto_ponto_gestor"]
            st.markdown(f":red[Se o mês fechasse hoje: − {_brl_md(_dp)} "
                        f"({' e '.join(_partes)})]")
    with b.container(border=True):
        st.caption("BANCO DE HORAS")
        st.markdown(f"### {_fm.h(f['banco_final_min'])}")
        st.markdown(f"Este mês: {_fm.h(f['saldo_mes_min'])}"
                    + (f" · {_fm.h(f['usado_do_banco_min']).lstrip('+')} usadas do banco"
                       if f["usado_do_banco_min"] else ""))
        # O banco nunca fica negativo (dono, 04/12): o que falta no mês, depois
        # de consumir o banco, desconta em folha.
        if f["negativo_min"] > 0:
            st.error(f"⚠️ {_fm.h(-f['negativo_min'])} no mês. Se o mês fechar assim, estas "
                     "horas serão descontadas do salário.")
    with c.container(border=True):
        st.caption(f"METAS · PAGAS NO 5º DIA ÚTIL ({q:%d/%m})" if q else "METAS · 5º DIA ÚTIL")
        _mp = d.get("metas_pagar", d["metas_valor"])
        st.markdown(f"### {_brl_md(_mp)} · {d['pct_metas']:.0f}%")
        if d.get("desconto_das_metas"):
            st.markdown(f"Metas {_brl_md(d['metas_valor'])} − descontos "
                        f"{_brl_md(d['desconto_das_metas'])}")
        st.markdown("  \n".join(
            ("✅ " if bateu else "❌ ") + f"**{rot}** {pct:.0f}%"
            + (f" · {_brl_md(v)}" if pago else "")
            + (f" — {mot}" if mot else "")
            for rot, pct, v, bateu, mot, pago in d["metas"]))
    _mp = d.get("metas_pagar", d["metas_valor"])
    st.info(f"**Total previsto do mês: {_brl_md(f['salario_se_fechasse_hoje'] + _mp)}** · "
            f"{_brl_md(f['salario_se_fechasse_hoje'])} no dia 30 + {_brl_md(_mp)} "
            "no 5º dia útil")
    if d.get("observacao"):
        st.caption("📝 Observação do gestor: " + d["observacao"])


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    from datetime import datetime
    # A PLANILHA NAO RESPONDE AQUI (`duplo_planilha`, 15/12). Desde 30/12 o
    # calendario (`placar_core.eh_dia_util`) pergunta o recesso aos abonos:
    # sem o duplo, o auto-teste iria a planilha de verdade e o veredito
    # dependeria do container.
    import duplo_planilha as _dup_md
    _dup_md.instalar()
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    _li = {"L1": "PRODUÇÃO", "L2": "DESATIVAR ANÚNCIOS"}
    _mm = {"m1": "beatriz51", "m2": "luiz"}

    def _card(nome, lista, labels, membros=("m1",)):
        return {"name": nome, "idList": lista, "idMembers": list(membros),
                "labels": [{"name": n} for n in labels]}
    _cards = [_card("A", "L1", ["EM ANDAMENTO"]),
              _card("B", "L1", ["EM ANDAMENTO", "INTERROMPIDO"]),
              _card("C", "L2", ["EM ANDAMENTO"]),
              _card("D", "L1", ["EM ANDAMENTO"], ("m2",))]
    _rod = cartoes_rodando("beatriz51", _li, _cards, _mm)
    ok("rodando: só o que o relógio conta, e só os da pessoa",
       [n for n, _ in _rod] == ["A", "C"])
    ok("duas demandas: a coluna Desativar não conta",
       [n for n, _ in demandas_simultaneas(_rod)] == ["A"])
    ok("com id: o cartão leva o id, para o aviso saber onde comentar",
       [x[2] for x in cartoes_rodando("beatriz51", _li,
                                       [dict(_cards[0], id="c1")], _mm, com_id=True)] == ["c1"])
    ok("duas demandas: dois cartões fora do Desativar contam",
       len(demandas_simultaneas(_rod + [("E", "PRODUÇÃO")])) == 2)
    _a = datetime(2026, 10, 26, 10, 0, tzinfo=_pc.FUSO)
    ok("expediente: dentro da janela batida, sim; no almoço, não",
       no_expediente([(_a.replace(hour=9), _a.replace(hour=12))], _a)
       and not no_expediente([(_a.replace(hour=8), _a.replace(hour=9))], _a))

    # ── A FOLGA DE OCIOSIDADE DO DIA (dono, 17/12) ───────────────────────────
    #
    # O defeito: parar 5 minutos para jogar o lixo fora fazia a tela gritar
    # "Ociosidade detectada e sendo contabilizada!!!". A entrada vem de
    # `placar_core.situacao_da_folga`, que é quem decide — e não esta tela.
    _fg_dentro = _pc.situacao_da_folga(25.0, 60.0)
    _nv_d, _tx_d = aviso_de_ociosidade(_fg_dentro)
    ok("dentro da folga: aviso discreto, com o usado e o que resta",
       _nv_d == "info" and "1h00" not in _tx_d
       and "usados **0h25**" in _tx_d and "restam **0h35**" in _tx_d)
    ok("e dentro da folga a frase do vermelho NÃO aparece",
       "sendo contabilizada" not in _tx_d)
    _nv_e, _tx_e = aviso_de_ociosidade(_pc.situacao_da_folga(72.0, 60.0))
    ok("estourou a folga: volta o vermelho, com a frase do dono e o total",
       _nv_e == "error" and "Ociosidade detectada e sendo contabilizada!!!" in _tx_e
       and "1h12" in _tx_e)
    _nv_n, _tx_n = aviso_de_ociosidade(None)
    ok("sem apuração do mês: avisa sem número e NUNCA em vermelho",
       _nv_n == "info" and "sendo contabilizada" not in _tx_n)

    # O CAMINHO INTEIRO, e não só a função pura (Forma 6): `_alertas_do_instante`
    # com o board, o relógio e o `st` dublados — é o que prova que a tela
    # DESENHA o que a decisão devolveu, e no nível certo.
    class _StAl:
        def __init__(self):
            self.saiu = []

        def error(self, t, *a, **k):
            self.saiu.append(("error", t))

        def info(self, t, *a, **k):
            self.saiu.append(("info", t))

        def warning(self, t, *a, **k):
            self.saiu.append(("warning", t))
    import batidas as _bat_t
    from datetime import time as _time_al
    _g_al = (globals()["st"], _pc._buscar_board, _bat_t.mapa,
             _bat_t.janelas_do_dia, _pc.horario_de)
    # O INSTANTE DO TESTE E FIXO (27/12): meio-dia de um dia util. Com o
    # relogio de verdade a janela 00:01-23:59 deixava de conter o "agora"
    # entre 23:59 e 00:01, e as tres assercoes reprovavam sem defeito (@ da
    # Subida as 00:00:05).
    _agora_al = datetime(2026, 10, 14, 12, 0, tzinfo=_pc.FUSO)
    _hoje_al = _agora_al.date()
    try:
        _pc._buscar_board = lambda: ({}, [], {}, None, None, None)
        _bat_t.mapa = lambda *a, **k: {"beatriz51": {_hoje_al: {}}}
        _bat_t.janelas_do_dia = lambda *a, **k: [
            (datetime.combine(_hoje_al, _time_al(0, 1), tzinfo=_pc.FUSO),
             datetime.combine(_hoje_al, _time_al(23, 59), tzinfo=_pc.FUSO))]
        _pc.horario_de = lambda *a, **k: {"inicio": "08:00", "fim": "18:00"}
        for _fg_al, _esp_al in ((_fg_dentro, "info"),
                                (_pc.situacao_da_folga(72.0, 60.0), "error"),
                                (None, "info")):
            _d_al = _StAl()
            globals()["st"] = _d_al
            _alertas_do_instante("beatriz51", _fg_al, agora=_agora_al)
            ok(f"a tela desenha o aviso da folga como {_esp_al} (sem cartão rodando)",
               [n for n, _t in _d_al.saiu] == [_esp_al])
    finally:
        (globals()["st"], _pc._buscar_board, _bat_t.mapa,
         _bat_t.janelas_do_dia, _pc.horario_de) = _g_al

    # resumo_da_pessoa pela forma REAL de `apuracao_bonus` (analise_metas):
    # crit_n é [(rotulo, True|False|None)], el traz entra_col e motivos_col.
    import analise_metas as _am_t
    _dados = [{"filtro_mes": (2026, 10), "pts_membro": {"beatriz51": 600.0},
               "cfg": {"meta_beatriz51": 1000}, "saldo": 3400.0,
               "meta_eq": 5000.0}]
    _bon = {"beatriz51": {
        "crit_n": [("pontuação (600 de 1.000 pts)", False),
                   ("ociosidade (14%, máx 10%)", False),
                   ("tempo médio", None), ("advertências (0 de 2)", True)],
        "el": {"entra_col": False, "motivos_col": ["60% da meta individual (mín. 80%)"]},
        "sit_pen": {"bateu_col": False}, "col": False, "maxx": False,
        "pct_time": 0.0, "pct_seu": 0.0}}
    _pont = {"beatriz51": {"pend": [{"data": "2026-10-09", "tipo": "sem_batida",
                                     "batidas": []}]}}
    _r = resumo_da_pessoa("beatriz51", _dados, _bon, _pont,
                          datetime(2026, 10, 26, 10, tzinfo=_pc.FUSO))
    ok("resumo: o que está contra é o que a apuração do bônus reprovou, nada mais",
       _r["contra"] == ["pontuação (600 de 1.000 pts)", "ociosidade (14%, máx 10%)"]
       and _r["em_dia"] == ["advertências (0 de 2)"])
    ok("resumo: fora da meta coletiva, com o motivo da própria elegibilidade",
       not _r["entra_col"] and "80%" in _r["motivos_col"][0])
    ok("resumo: o ponto pendente chega à tela",
       _r["pendencias"][0]["tipo"] == "sem_batida")
    ok("resumo: com os critérios em dia a metade individual paga 8%",
       _r["bonus_em_dia"] == (0.0, 8.0))
    ok("resumo: a projeção usa os dias úteis do calendário do Studio",
       _r["uteis"] == _am_t._dias_uteis_periodo(_dados, datetime(2026, 10, 26, 10, tzinfo=_pc.FUSO))[0]
       and _r["projecao"] > _r["pts"])

    # E PELA CADEIA: a apuração de verdade (`apuracao_bonus`), sem ponto, com
    # os campos que `_processar` grava no mês.
    _dc = [{"filtro_mes": (2026, 10), "pts_membro": {"beatriz51": 600.0, "luiz": 900.0},
            "cfg": {"meta_beatriz51": 1000, "meta_luiz": 1000}, "saldo": 1500.0,
            "meta_eq": 5000.0, "meta_maxx": 6000.0, "pen_qtd": 0}]
    _bc = _am_t.apuracao_bonus(_dc, ["beatriz51", "luiz"], pont={}, ocio={},
                               tem_ponto=False, medias_exec={})
    _rc = resumo_da_pessoa("beatriz51", _dc, _bc, {},
                           datetime(2026, 10, 26, 10, tzinfo=_pc.FUSO))
    ok("cadeia: a pontuação reprovada pela apuração real aparece contra, e o "
       "que não dá para medir não acusa ninguém",
       _rc["contra"] == ["pontuação (600 de 1.000 pts)"]
       and not _rc["entra_col"] and _rc["motivos_col"])

    import inspect as _insp_md
    # O ÚLTIMO DIA DO MÊS (dono, 30/11), com o `res` da cadeia real (_r e _rc).
    _d30n = datetime(2026, 11, 30, 10, tzinfo=_pc.FUSO)
    ok("fechamento: só no último dia do mês (29/11 não; 30/11 e 31/12 sim; 30/12 não)",
       alerta_de_fechamento(datetime(2026, 11, 29, 10, tzinfo=_pc.FUSO), _r, [], "") is None
       and alerta_de_fechamento(datetime(2026, 12, 30, 10, tzinfo=_pc.FUSO), _r, [], "") is None
       and alerta_de_fechamento(datetime(2026, 12, 31, 10, tzinfo=_pc.FUSO), _r, [], "")["mes"] == "DEZEMBRO"
       and alerta_de_fechamento(_d30n, _r, [], "")["mes"] == "NOVEMBRO")
    _af = alerta_de_fechamento(_d30n, _r, [{"data": "2026-11-12"}, {"data": "2026-11-25"}],
                               "de 30/10 a 29/11")
    _hf = html_do_fechamento(_af)
    ok("fechamento: os critérios reprovados pela apuração, a meta coletiva, o ponto e a assinatura",
       "Pontuação (600 de 1.000 pts)" in _hf and "Ociosidade (14%, máx 10%)" in _hf
       and "Fora da meta coletiva" in _hf and "12/11, 25/11" in _hf and "de 30/10 a 29/11" in _hf
       and "TRAVA" in _hf and "ÚNICA E EXCLUSIVAMENTE" in _hf and "\n" not in _hf)
    # app.py:322 pinta TODO div com `color: var(--ms-texto) !important`: um
    # `color:` sem a variável igual ao lado é ignorado (aviso amarelo saiu com
    # letra branca, 30/11 — medido no Chromium com o CSS real do app.py).
    import re as _re_md
    _cores = _re_md.findall(r'(?<![-\w])color:(#[0-9a-fA-F]{3,6})', _hf)
    ok("fechamento: toda cor do quadro vem também por --ms-texto (senão o app.py a apaga)",
       bool(_cores) and all(f"--ms-texto:{c};color:{c}" in _hf for c in _cores)
       and "--ms-texto:#1a1a1a;color:#1a1a1a" in _hf)
    _hc = html_do_fechamento(alerta_de_fechamento(_d30n, {**_rc, "contra": [], "entra_col": True}, [], ""))
    ok("fechamento: sem nada contra, o quadro aparece igual, com a trava",
       "Nenhum indicador contra você" in _hc and "Ponto sem pendência" in _hc and "TRAVA" in _hc
       and "Falta assinar" not in _hc)
    # O quadro mudou de casa em 10/12: era desenhado direto por `pagina`, e
    # agora mora na sub-aba Visão Geral, que é onde ficam os avisos. A guarda
    # procura no BLOCO de quem desenha, nunca no arquivo — guarda que varre o
    # arquivo se encontra a si mesma (Forma 2).
    ok("fechamento: o quadro está na Visão Geral, e o pedido é o MESMO da Análise de Metas",
       "_quadro_de_fechamento(u, agora, res, _pend_ab)" in _insp_md.getsource(_visao_geral)
       and "_am._secao_pedido_abatimento(u" in _insp_md.getsource(_quadro_de_fechamento))
    # A PRORROGAÇÃO DE HOJE (dono, 30/11: o 29 caiu no domingo): o ponto do
    # período 30/10–29/11 fica aberto SÓ no 30/11/2026.
    _pn = [{"data": "2026-11-14", "tipo": "sem_batida", "batidas": []}]
    ok("prorrogação: em 30/11/2026 as pendências de novembro aparecem, prazo HOJE",
       pendencias_em_aberto(_pn, _d30n) == _pn and prazo_do_ajuste(_d30n).isoformat() == "2026-11-30"
       and "HOJE" in alerta_de_ponto(_pn, _d30n)["titulo"])
    ok("prorrogação: só hoje — em 01/12 o período fechado sai do aviso, prazo 29/12",
       pendencias_em_aberto(_pn, datetime(2026, 12, 1, 10, tzinfo=_pc.FUSO)) == []
       and prazo_do_ajuste(datetime(2026, 12, 1, 10, tzinfo=_pc.FUSO)).isoformat() == "2026-12-29")

    # QUEM É DA EQUIPE TEM A ABA, EM QUALQUER BARRA (28/10): o Luiz tem
    # perfil admin e ficou sem a tela, porque ela só existia na barra dos
    # colaboradores. Os logins vêm da equipe de verdade (`MEMBROS_ATIVOS`).
    _u_eq = next(iter(_pc.MEMBROS_ATIVOS))
    ok("aparece_para: quem é da equipe ganha a aba, pelo login ou pelo nome",
       aparece_para(_u_eq) and aparece_para(_pc.MEMBROS_ATIVOS[_u_eq])
       and not aparece_para("martinsousa") and not aparece_para(""))
    import ast as _ast_nav
    _arv_app = _ast_nav.parse(open("app.py", encoding="utf-8").read())
    _f_op = next(n for n in _arv_app.body if isinstance(n, _ast_nav.FunctionDef)
                 and n.name == "_render_abas_operacao")
    ok("a barra de Operação do admin pergunta aparece_para, e põe a aba primeiro",
       any(isinstance(n, _ast_nav.Call) and getattr(n.func, "attr", "") == "aparece_para"
           for n in _ast_nav.walk(_f_op))
       and "_meu" in _ast_nav.unparse(_f_op).split("Análise de Viabilidade")[0])

    # O AVISO DO PONTO (dono, 30/10): prazo no 29, crítico no 28 e no 29.
    # As pendências na forma de `relogio_ponto.pendencia_do_dia`, de verdade.
    import relogio_ponto as _rp_t
    import folha_mes as _fm_t
    _pd = [_rp_t.pendencia_do_dia({"data": "2026-12-09", "batidas": []}, "2026-12-20", True),
           _rp_t.pendencia_do_dia({"data": "2026-12-14", "batidas": ["09:00"]}, "2026-12-20", True)]
    _dia = lambda d, m=12: datetime(2026, m, d, 10, tzinfo=_pc.FUSO)
    ok("sem pendência, sem aviso", alerta_de_ponto([], _dia(28)) is None)
    _a20 = alerta_de_ponto(_pd, _dia(20))
    ok("dia 20: aviso amarelo, 2 ajustes, prazo 29/12, e diz o que acontece depois",
       not _a20["critico"] and "2 ajustes" in _a20["titulo"] and "29/12" in _a20["titulo"]
       and "banco de horas" in _a20["texto"] and "falta não remunerada" in _a20["texto"])
    ok("dia 27 ainda é amarelo", not alerta_de_ponto(_pd, _dia(27))["critico"])
    ok("dia 28: crítico, AMANHÃ é o último dia",
       alerta_de_ponto(_pd, _dia(28))["critico"] and "AMANHÃ" in alerta_de_ponto(_pd, _dia(28))["titulo"])
    ok("dia 29: crítico, HOJE é o último dia",
       alerta_de_ponto(_pd, _dia(29))["critico"] and "HOJE" in alerta_de_ponto(_pd, _dia(29))["titulo"])
    ok("dia 30: o período virou, o prazo passa a ser 28/01 (30/01/2027 é sábado)",
       prazo_do_ajuste(_dia(30)).isoformat() == "2027-01-28"
       and prazo_do_ajuste(_dia(31, 12)).isoformat() == "2027-01-28")
    ok("pagamento: 30; fevereiro 28; sábado ou domingo, a sexta antes",
       _fm_t.dia_do_pagamento(2026, 10).isoformat() == "2026-10-30"
       and _fm_t.dia_do_pagamento(2027, 2).isoformat() == "2027-02-26"
       and _fm_t.dia_do_pagamento(2026, 8).isoformat() == "2026-08-28"
       and _fm_t.dia_do_pagamento(2027, 1).isoformat() == "2027-01-29")
    ok("no dia 30 as pendências do período fechado saem do aviso; as do aberto ficam",
       pendencias_em_aberto(_pd, _dia(30)) == []
       and pendencias_em_aberto(_pd, _dia(20)) == _pd
       and pendencias_em_aberto([{"data": "2026-11-30", "tipo": "sem_batida"}], _dia(5))
       == [{"data": "2026-11-30", "tipo": "sem_batida"}])
    ok("pagamento na sexta 28/08: prazo 27/08, e o 26 já é crítico",
       prazo_do_ajuste(_dia(10, 8)).isoformat() == "2026-08-27"
       and alerta_de_ponto(_pd, _dia(26, 8))["critico"]
       and not alerta_de_ponto(_pd, _dia(25, 8))["critico"])
    # QUAL HOLERITE ASSINAR (dono, 30/10: "assinem (...) sempre após o dia de
    # fechamento, no dia 30, através de um botão").
    from datetime import date as _date_t
    ok("dia 29: nada a assinar (outubro ainda aberto; setembro é antes do início)",
       holerite_a_assinar(_date_t(2026, 10, 29), {}, "bia") is None)
    ok("dia 30: assina outubro", holerite_a_assinar(_date_t(2026, 10, 30), {}, "bia") == (2026, 10))
    ok("05/11 sem ter assinado: ainda cobra outubro; assinado, nada",
       holerite_a_assinar(_date_t(2026, 11, 5), {}, "bia") == (2026, 10)
       and holerite_a_assinar(_date_t(2026, 11, 5), {"bia": {}}, "bia") is None)
    # 09/11: o colaborador vê o salário integral, as metas JÁ com o desconto
    # e a observação do gestor — pela conta de verdade (`folha_mes`).
    import folha_mes as _fm_t9
    _f9 = _fm_t9.apurar(2100, 0, 0, 480, 0, ["2026-10-07"], True, horas_do_mes_min=168 * 60)
    _l9, _p9, _v9 = _fm_t9.metas(2100, {"col": True})
    _d9 = {"folha": _f9, "metas": _l9, "pct_metas": _p9, "metas_valor": _v9,
           "devidas_min": 480, **_fm_t9.aplicar_ajustes(
               _f9, _v9, {"descontos": [("faltas", 50.0)], "no_bonus": True,
                          "obs": "Descontos no repasse do lucro."})}
    _txt9 = []

    class _St9:
        def __getattr__(self, nome):
            if nome in ("columns",):
                return lambda n: [self] * (n if isinstance(n, int) else len(n))
            if nome == "container":
                return lambda *a, **k: self
            return lambda *a, **k: _txt9.append(" ".join(map(str, a)))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    _g_st9 = st
    globals()["st"] = _St9()
    try:
        _meu_mes_em_dinheiro({"dinheiro": _d9})
    finally:
        globals()["st"] = _g_st9
    _j9 = " ".join(_txt9)
    ok("colaborador: salário integral, metas com o desconto, total e observação",
       _brl_md(2100.0) in _j9 and f"### {_brl_md(_d9['metas_pagar'])} ·" in _j9
       and f"Total previsto do mês: {_brl_md(2100.0 + _d9['metas_pagar'])}" in _j9
       and "abatidos das metas" in _j9 and "repasse do lucro" in _j9)
    # ── A TELA DE DEMONSTRAÇÃO (dono, 09/12) ─────────────────────────────────
    # O CAMINHO INTEIRO, como o Studio desenha (Forma 6: a guarda que exercita
    # a função isolada não vê o campo vazio ao lado). `pagina` é chamada com o
    # login de exemplo, e as TRÊS portas de dado real são trocadas por uma que
    # explode: se a demonstração tocar planilha, Trello ou RHiD, isto reprova.
    ok("eh_demo: com e sem cedilha, sem caixa — e não confunde com outro login",
       eh_demo("Operacao") and eh_demo("Operação") and eh_demo("OPERACAO")
       and not eh_demo("operacional") and not eh_demo("expedicao")
       and not eh_demo(""))
    _chamadas = []

    class _StD:
        # A SUB-ABA ESCOLHIDA ENTRA PELO DUPLO (10/12). Sem isto o duplo
        # devolvia uma FUNÇÃO para `session_state`, e `CHAVE_ABA not in
        # st.session_state` estourava com TypeError — a tela inteira deixava
        # de ser medida por causa do dicionário que faltava no duplo, não por
        # defeito do código. Duplo mais pobre que a realidade acusa o inocente.
        def __init__(self):
            self.session_state = {}
            self.query_params = {}
            self.escolha = ABAS[0]

        def radio(self, *a, **k):
            _chamadas.append(("radio", " ".join(str(x) for x in a)))
            return self.escolha

        def __getattr__(self, nome):
            if nome == "columns":
                return lambda n, **k: [self] * (n if isinstance(n, int) else len(n))
            if nome in ("container", "expander", "spinner", "form", "sidebar"):
                return lambda *a, **k: self

            def _reg(*a, **k):
                _chamadas.append((nome, " ".join(str(x) for x in a)))
            return _reg

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _fonte_real(*a, **k):
        raise AssertionError("a demonstração leu a fonte real")

    _g = {n: globals()[n] for n in ("st", "resumo_do_mes", "_assinaturas_guardadas",
                                    "_alertas_do_instante", "_quadro_de_fechamento")}
    _duplo = _StD()
    globals()["st"] = _duplo
    # O nome do laço NÃO pode ser `_n`: `_n` é o formatador de número deste
    # módulo (`_n`, acima), e sobrescrevê-lo quebra a tela que o teste mede.
    for _porta9 in ("resumo_do_mes", "_assinaturas_guardadas", "_alertas_do_instante",
                    "_quadro_de_fechamento"):
        globals()[_porta9] = _fonte_real
    # AS QUATRO SUB-ABAS, UMA A UMA (10/12). Desenhar só a primeira mediria um
    # quarto da tela: a Forma 6 de novo — guarda que exercita um pedaço do
    # caminho e dá o caminho inteiro por bom. Cada sub-aba desenha com o
    # `session_state` zerado, como quem acabou de entrar.
    _erro_demo = ""
    try:
        for _ab in ABAS:
            _duplo.escolha = _ab
            _duplo.session_state.clear()
            pagina("Operação")
    except Exception as e:
        _erro_demo = f"{type(e).__name__}: {e} (sub-aba {_duplo.escolha})"
    finally:
        globals().update(_g)
    _txt_demo = " ".join(t for _nm, t in _chamadas)
    ok("demonstração: a Home INTEIRA desenha por `pagina`, sem ler fonte real"
       + (f" [{_erro_demo}]" if _erro_demo else ""), _erro_demo == "")
    ok("demonstração: a tela AVISA que o número é fictício",
       "TELA DE DEMONSTRAÇÃO" in _txt_demo and "fictícios" in _txt_demo)
    _ex9 = exemplo()
    ok("demonstração: o nome é o de exemplo, não o login nem um colaborador",
       f"Olá, {NOME_EXEMPLO}" in _txt_demo and "Operaç" not in _txt_demo)
    # OS NÚMEROS, E NÃO A FRASE QUE OS CERCA (Forma 2). A guarda antiga exigia
    # a redação exata do painel antigo — "**1.120** de 1.500 pts" —, e por isso
    # reprovou a tela nova desenhando os MESMOS números com as palavras da
    # apuração ("pontuação (1.120 de 1.500 pts)"). Guarda que trava redação
    # trava o redator, não o defeito.
    ok("demonstração: o salário, a meta e o total do exemplo estão na tela",
       _brl_md(SALARIO_EXEMPLO) in _txt_demo
       and f"{_ex9['dinheiro']['metas_pagar']:.2f}".replace(".", ",") in _txt_demo
       and _n(_ex9["pts"]) in _txt_demo and _n(_ex9["meta"]) in _txt_demo)
    # NÃO ESCREVE: assinar a folha e pedir abono gravam na planilha. O único
    # botão da tela é o de assinar, e ele não pode nem ser oferecido.
    ok("demonstração: nenhum botão — nada de assinar folha nem pedir abono",
       not any(_nm == "button" for _nm, _t in _chamadas))
    # GUARDA DE CONTEÚDO, e não de "não explodiu" (Forma 6): `_meu_holerite`
    # engole a exceção da leitura das assinaturas e SAI CALADO. Sem medir o que
    # foi desenhado, tirar o `demo=` da chamada deixava o holerite desaparecer
    # com a guarda verde — foi o que a mutação M2 mostrou.
    ok("demonstração: o holerite é desenhado, e sem erro de leitura de assinatura",
       "🧾 Meu holerite" in _txt_demo
       and "Não consegui ler as assinaturas" not in _txt_demo
       and "💰 Meu mês em dinheiro" in _txt_demo)
    # O ponto pendente do exemplo é o que `relogio_ponto.pendencia_do_dia`
    # devolve, e não um dicionário escrito por mim (Forma 7).
    import relogio_ponto as _rp9
    _p9 = _ex9["pendencias"][0]
    ok("demonstração: a pendência vem de `pendencia_do_dia`, com a forma dela",
       _p9 == _rp9.pendencia_do_dia({"data": _p9["data"], "batidas": _p9["batidas"]},
                                    "2026-09-14", True))
    # DERIVA (Forma 5): chave nova em `folha_mes.do_mes` tem de aparecer aqui,
    # ou a demonstração passa a mostrar um holerite diferente do real.
    import ast as _ast9
    import inspect as _insp9
    import folha_mes as _fm9
    _arv9 = _ast9.parse(_insp9.getsource(_fm9.do_mes))
    _ch9 = {k.value for n in _ast9.walk(_arv9) if isinstance(n, _ast9.Dict)
            for k in n.keys if isinstance(k, _ast9.Constant) and isinstance(k.value, str)}
    _ch9 &= {"folha", "metas", "pct_metas", "metas_valor", "faltas", "domingo_nas",
             "devidas_min", "horas_do_mes_min", "pendencias", "dias", "periodo",
             "pagamento", "total"} | _ch9
    _faltando9 = sorted(_ch9 - set(_ex9["dinheiro"]) - {"erro"})
    ok("demonstração: o dinheiro tem toda chave que `folha_mes.do_mes` monta"
       + (f" [falta: {_faltando9}]" if _faltando9 else ""), not _faltando9)

    # ── AS QUATRO SUB-ABAS E O DIA DE ASSINAR (dono, 10/12) ──────────────────
    import explicacao_metas as _exg
    ok("sub-abas: são quatro, a Visão Geral abre, e o Holerite é a última",
       len(ABAS) == 4 and ABAS[0].endswith("Visão Geral")
       and ABAS[3].endswith("Holerite"))
    # NÃO É st.tabs: ele roda o corpo de TODAS as abas a cada clique e devolve
    # a escolhida para a primeira. O `checar_interacao` reprova, e a tela de
    # entrada é a que mais recebe clique.
    ok("sub-abas: por st.radio com chave, nunca st.tabs",
       "st.radio(" in _insp_md.getsource(_aba_escolhida)
       and "st.tabs" not in _insp_md.getsource(_aba_escolhida))
    # A ESCRITA DO ESTADO VEM ANTES DO WIDGET. Depois que o widget com key=K
    # foi criado nesta passada, escrever em session_state[K] derruba a tela
    # com StreamlitAPIException (app.py:_navegar).
    _fonte_ab = _insp_md.getsource(_aba_escolhida)
    ok("sub-abas: o estado é escrito ANTES de o widget existir",
       _fonte_ab.index("st.session_state[CHAVE_ABA] =") < _fonte_ab.index("st.radio("))

    # O 29, E O RECUO PARA O ÚLTIMO DIA ÚTIL.
    ok("assinatura: 29/12/2026 é terça, então o limite é o próprio 29",
       dia_de_assinar(2026, 12) == date(2026, 12, 29))
    ok("assinatura: 29/11/2026 cai no domingo — o limite recua para sexta 27",
       dia_de_assinar(2026, 11) == date(2026, 11, 27)
       and _pc.eh_dia_util(dia_de_assinar(2026, 11)))
    ok("assinatura: fevereiro não tem 29 em 2027 — o limite é o último dia útil até o fim do mês",
       dia_de_assinar(2027, 2) == date(2027, 2, 26))
    # A VÉSPERA NÃO É `limite - 1`: com o limite na sexta, a véspera é quinta,
    # e não o sábado. Aviso em dia que ninguém trabalha não avisa ninguém.
    ok("assinatura: a véspera é o dia útil ANTERIOR ao limite, nunca um sábado",
       vespera_de_assinar(2026, 11) == date(2026, 11, 26)
       and _pc.eh_dia_util(vespera_de_assinar(2026, 11))
       and all(_pc.eh_dia_util(vespera_de_assinar(2026, _m)) for _m in range(1, 13)))
    ok("assinatura: a véspera vem sempre antes do limite",
       all(vespera_de_assinar(2026, _m) < dia_de_assinar(2026, _m)
           for _m in range(1, 13)))

    _lim11 = dia_de_assinar(2026, 11)
    _ves11 = vespera_de_assinar(2026, 11)
    ok("alerta: na véspera avisa AMANHÃ; no dia, DIA LIMITE; fora disso, nada",
       alerta_do_holerite(_ves11) == ("vespera", _lim11)
       and alerta_do_holerite(_lim11) == ("limite", _lim11)
       and alerta_do_holerite(date(2026, 11, 10)) is None
       and alerta_do_holerite(_lim11 + timedelta(days=1)) is None)
    ok("alerta: quem já assinou não é cobrado",
       alerta_do_holerite(_lim11, ja_assinou=True) is None
       and alerta_do_holerite(_ves11, ja_assinou=True) is None)
    _h_v = html_do_alerta_holerite(("vespera", _lim11))
    _h_l = html_do_alerta_holerite(("limite", _lim11))
    ok("alerta: o texto é o que o dono escreveu, e nas duas situações",
       "AMANHÃ É DIA DE ASSINAR O HOLERITE" in _h_v
       and "DIA LIMITE PARA ASSINATURA DO HOLERITE" in _h_l
       and "AMANHÃ" not in _h_l)
    # PISCA POR CSS, NÃO POR RERUN. Redesenhar a tela para um texto piscar roda
    # a apuração inteira a cada segundo — custo por passada (passo 8).
    # A LEITURA É POR AST, e não por procurar "rerun" no texto da função: o
    # próprio comentário dela explica por que NÃO se usa st.rerun, e uma busca
    # textual encontraria essa explicação e reprovaria. Guarda que varre texto
    # se encontra a si mesma (Forma 2).
    import ast as _ast_md
    _arv_al = _ast_md.parse(_insp_md.getsource(html_do_alerta_holerite).lstrip())
    _tem_rerun = any(isinstance(_x, _ast_md.Call)
                     and getattr(_x.func, "attr", "") == "rerun"
                     for _x in _ast_md.walk(_arv_al))
    ok("alerta: pisca por animação de CSS, e não redesenhando a tela",
       "animation" in _h_v and "keyframes" in _h_v and not _tem_rerun)
    # UMA LINHA SÓ: o markdown do Streamlit fecha o bloco HTML em linha vazia
    # e parte tag quebrada em duas linhas num parágrafo.
    ok("alerta: o HTML sai numa linha só, como o markdown do Streamlit exige",
       "\n" not in _h_v)

    # ── O CARTÃO DE INDICADOR ────────────────────────────────────────────────
    # O NOME, PRIMEIRO: isto nasceu `_cartao`, e `_cartao` já existia em
    # `headcount.py:704` e em `lembretes.py:490`, com assinatura diferente em
    # cada um — e os dois importam este módulo. Três respostas para o mesmo
    # nome é a Forma 5 esperando acontecer; o `checar_impacto` reprovou e
    # estava certo. Renomeado, e a guarda abaixo é a que faltava.
    _rec_ct = []

    class _StCart:
        def markdown(self, t, **k):
            _rec_ct.append(str(t))

        def caption(self, t, **k):
            _rec_ct.append(str(t))

        def expander(self, t, **k):
            _rec_ct.append(str(t))
            return self

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    _st_antes = globals()["st"]
    globals()["st"] = _StCart()
    try:
        _cartao_de_indicador("ociosidade (14%, máx 10%)", False,
                             acao="baixar 4 pontos percentuais")
        _ct_bad = " ".join(_rec_ct)
        _rec_ct.clear()
        _cartao_de_indicador("tempo médio de execução", None)
        _ct_off = " ".join(_rec_ct)
        _rec_ct.clear()
        _cartao_de_indicador("pontualidade", True)
        _ct_ok = " ".join(_rec_ct)
        _rec_ct.clear()
        _cartao_de_indicador("ociosidade (14%, máx 10%)", False,
                             seta="Ver o que gerou a ociosidade")
        _ct_seta = " ".join(_rec_ct)
        _rec_ct.clear()
        _cartao_de_indicador("porteiro — advertências", True, seta="sem registro",
                             seta_vazia=True)
        _ct_vazia = " ".join(_rec_ct)
    finally:
        globals()["st"] = _st_antes
        _rec_ct.clear()
    # O CRITÉRIO QUE NÃO DÁ PARA MEDIR APARECE MESMO ASSIM. Era a reclamação da
    # equipe: o critério sumia da tela e ninguém sabia que ele existia. Guarda
    # de CONTEÚDO (Forma 6) — "não explodiu" não veria o cartão faltando.
    ok("cartão: `ok=None` continua na tela, cinza, e sem PARA BATER",
       "tempo médio de execução" in _ct_off and "⚪" in _ct_off
       and "#8a8a8a" in _ct_off and "PARA BATER" not in _ct_off)
    ok("cartão: `ok=False` sai vermelho e com a ação escrita",
       "❌" in _ct_bad and "#E34948" in _ct_bad
       and "PARA BATER" in _ct_bad and "baixar 4 pontos percentuais" in _ct_bad)
    ok("cartão: `ok=True` sai verde e com a barra cheia",
       "✅" in _ct_ok and "#1BAF7A" in _ct_ok and "width:100%" in _ct_ok)
    # UMA LINHA SÓ: linha vazia fecha o bloco HTML no markdown do Streamlit, e
    # tag partida em duas linhas vira parágrafo.
    ok("cartão: o HTML sai numa linha só, como o markdown do Streamlit exige",
       all("\n" not in _x for _x in (_ct_bad, _ct_off, _ct_ok)))
    # A SETA ABRE, OU DIZ POR QUE NÃO ABRE — e as duas saídas são diferentes.
    ok("cartão: a seta vira expander, e `seta_vazia` vira legenda sem expander",
       "▸ Ver o que gerou a ociosidade" in _ct_seta
       and "ainda não está exposto" in _ct_seta
       and "▸ sem registro" in _ct_vazia
       and "ainda não está exposto" not in _ct_vazia)
    # A CADEIA REAL (Forma 7): não basta chamar o cartão com rótulos que eu
    # escrevi aqui. Todo critério que a APURAÇÃO devolveu para o exemplo tem de
    # ter virado cartão na tela desenhada por `pagina`.
    ok("cartão: todo critério da apuração virou cartão na tela (cadeia real)",
       bool(_ex9.get("crit_n")) and bool(_ex9.get("crit_x"))
       and all(_rot in _txt_demo for _rot, _o in _ex9["crit_n"])
       and all(_rot in _txt_demo for _rot, _o in _ex9["crit_x"]))

    # ── OS DOIS NÍVEIS, EM QUADRADOS SEPARADOS ───────────────────────────────
    _fonte_ind = _insp_md.getsource(_aba_individual)
    _fonte_col = _insp_md.getsource(_aba_coletivo)
    ok("MAXX: a sub-aba individual desenha DOIS quadros, normal e MAXX",
       _fonte_ind.count("_quadro_de_meta(") == 2
       and "NOME_IND_MAXX" in _fonte_ind and "crit_x" in _fonte_ind)
    ok("MAXX: a sub-aba coletiva desenha DOIS quadros, normal e MAXX",
       _fonte_col.count("_quadro_de_meta(") == 2
       and "NOME_COL_MAXX" in _fonte_col and "_bloco(True)" in _fonte_col)
    # O NOME VEM DE QUEM É DONO DELE. Escrever "meta MAXX" à mão aqui daria um
    # quinto nome para a mesma coisa — a Forma 5 em texto.
    ok("MAXX: os nomes saem de explicacao_metas, não são escritos na tela",
       all(_t in _fonte_ind + _fonte_col
           for _t in ("NOME_IND", "NOME_IND_MAXX", "NOME_COL", "NOME_COL_MAXX"))
       and _exg.NOME_IND_MAXX == "meta individual MAXX")
    # A MAXX SUBSTITUI, NÃO SOMA — é a dúvida que a equipe tem, e ela precisa
    # estar escrita na tela, não só no código.
    ok("MAXX: a tela diz que ela TOMA O LUGAR da normal, e não soma",
       "TOMA O LUGAR" in _fonte_ind and "TOMA O LUGAR" in _fonte_col
       and "substitui" in _insp_md.getsource(_como_funciona_individual))

    # ── A VISÃO GERAL É RESUMO E AVISO, SEM GRÁFICO ──────────────────────────
    _fonte_vg = _insp_md.getsource(_visao_geral)
    ok("Visão Geral: nenhum gráfico — quem quer gráfico abre a sub-aba do assunto",
       "_graficos_" not in _fonte_vg and "_chart_" not in _fonte_vg)
    ok("Visão Geral: resume as DUAS metas e manda para o chat",
       "Meta individual" in _fonte_vg and "Meta coletiva" in _fonte_vg
       and "chat ao lado" in _fonte_vg)
    # AS DUAS FRASES DO DONO, MEDIDAS NO QUE É DESENHADO — e não no código
    # (Forma 2). A guarda antiga procurava o texto no `getsource`, e reprovou
    # quando a mesma frase passou a ser montada em duas linhas: ela media a
    # redação do arquivo, não o que a equipe lê na tela.
    _rec_vg = []

    class _StVG:
        def markdown(self, x, **k):
            _rec_vg.append(str(x))

        def __getattr__(self, _nome):
            return lambda *a, **k: _rec_vg.append(" ".join(str(y) for y in a))

    _st_vg = globals()["st"]
    globals()["st"] = _StVG()
    try:
        _resumo_de_meta("🎯 Meta individual", True, [], 5, "rodapé")
        _vg_ok = " ".join(_rec_vg)
        _rec_vg.clear()
        _resumo_de_meta("🎯 Meta individual", False,
                        [{"nome": "OCIOSIDADE", "deveria": "10%", "esta": "14%",
                          "acao": "Precisa compensá-lo com 6h06."}], 4, "rodapé")
        _vg_bad = " ".join(_rec_vg)
        _rec_vg.clear()
        _resumo_de_meta("🎯 Meta individual", False,
                        [{"nome": "TEMPO MÉDIO", "rotulo": "tempo médio (1h20)"}],
                        4, "rodapé")
        _vg_sem = " ".join(_rec_vg)
    finally:
        globals()["st"] = _st_vg
        _rec_vg.clear()
    ok("Visão Geral: a frase do dono, para quem está dentro da meta",
       "Todos os indicadores dentro da meta, continue assim e baterá ela"
       in _vg_ok and "abaixo da meta" not in _vg_ok)
    # O LAYOUT APROVADO EM 10/12: quadrante com borda, o nome do indicador, o
    # "deveria estar X e está Y" e a linha do que fazer para compensar.
    ok("Visão Geral: quem está fora vê o nome, o alvo, o atual e como compensar",
       "está abaixo da meta!!!" in _vg_bad and "OCIOSIDADE" in _vg_bad
       and "Deveria estar em <b>10%</b> e está em <b>14%</b>" in _vg_bad
       and "Precisa compensá-lo com 6h06" in _vg_bad
       and "border:2px solid #E34948" in _vg_bad)
    ok("Visão Geral: quem está dentro vê o quadro verde, e fora o vermelho",
       "border:2px solid #1BAF7A" in _vg_ok)
    ok("Visão Geral: diz quantos indicadores estão dentro",
       "Os outros 4 indicadores estão dentro" in _vg_bad)
    # CRITÉRIO SEM NÚMERO NÃO GANHA NÚMERO INVENTADO (Forma 7). A apuração
    # ainda não devolve o alvo de ociosidade, horas e tempo médio separado do
    # rótulo; a tela mostra o rótulo e diz que o "quanto falta" não veio.
    # A CADEIA REAL (Forma 7): os números não vêm de um dicionário escrito
    # aqui. `exemplo()` monta o `res` pelos produtores de verdade, e a tela
    # desenhada por `pagina` tem de mostrar o alvo, o atual e o que falta.
    _ex_vg = exemplo()
    _fi = _fora_individual(_ex_vg)
    _fc = _fora_coletivo(_ex_vg)
    ok("Visão Geral: a pontuação individual sai com alvo, atual e quanto falta",
       any(f["nome"].startswith("PONTUA") and f.get("deveria") and f.get("acao")
           for f in _fi))
    _f_pts = [f for f in _fi if f["nome"].startswith("PONTUA")][0]
    ok("Visão Geral: o quanto falta é meta menos pontos, sem recalcular regra",
       _n_pts(_ex_vg["meta"] - _ex_vg["pts"]) in _f_pts["acao"]
       and _n_pts(_ex_vg["meta"]) in _f_pts["deveria"]
       and _n_pts(_ex_vg["pts"]) in _f_pts["esta"])
    ok("Visão Geral: o porteiro do time diz quantos pts faltam para ENTRAR",
       any("PORTEIRO" in f["nome"] and "Faltam" in (f.get("acao") or "")
           for f in _fc))
    ok("Visão Geral: os cartões sem pontuação são os DELE, com o mês",
       len(_ex_vg["sem_pts"]) == 2
       and all(x["mes"] for x in _ex_vg["sem_pts"]))
    ok("demonstração: o aviso dos cartões sem pontuação chega à tela",
       "cartões concluídos ainda sem pontuação" in _txt_demo
       and "Mês da conclusão" in _txt_demo)
    # ── O QUE FAZER PARA VOLTAR À META (dono, 11/12) ─────────────────────────
    # «o papel do Studio é informar». Cada guarda abaixo mede a FRASE que a
    # pessoa lê, e o caso oposto junto: guarda que só vê o caminho feliz não
    # viu nada.
    _dd = exemplo()["dados"]
    _cfgd = _dd[-1]["cfg"]
    _ud = USER_EXEMPLO
    import analise_metas as _am_g
    # A MESMA chamada que a tela faz, sem data: ver o comentário em
    # `acoes_de_compensacao`. Guarda que alimenta a função com outra conta
    # mede a minha conta, não a dela.
    _dev = float(_am_g.horas_devidas_min(_dd, _cfgd))

    def _acoes(min_trab, banco, disp, parado, trechos):
        _p = {_ud: {"min_trab": min_trab, "min_abono": 0.0,
                    "banco_antes": banco}}
        _o = {_ud: {"disp": disp, "ocio": parado}}
        _d2 = [dict(_dd[-1], tempo_membro_lista={_ud: {"EDIÇÃO": trechos}})]
        return acoes_de_compensacao(_ud, _d2, _p, _o, DATA_EXEMPLO, 21, 9)

    _a_neg = _acoes(_dev - 220.0, 180.0, 9240.0, 1290.0, [142.0] * 8)
    _a_ok = _acoes(_dev + 60.0, 0.0, 9240.0, 200.0, [80.0] * 8)
    _a_banco = _acoes(_dev - 60.0, 600.0, 9240.0, 200.0, [80.0] * 8)
    _a_perdido = _acoes(_dev, 0.0, 9240.0, 8000.0, [400.0] * 40)
    # HORAS: abono e atestado JÁ estão na conta, e o banco já foi abatido —
    # sobra hora extra, e é só isso que a tela pode oferecer.
    ok("compensar: saldo negativo de horas manda fazer HORA EXTRA, nada mais",
       "hora extra" in _a_neg.get("HORAS", "")
       and "0h40" in _a_neg["HORAS"]
       and "já foi abatido" in _a_neg["HORAS"])
    ok("compensar: quem está em dia com a jornada não recebe aviso de horas",
       "HORAS" not in _a_ok)
    ok("compensar: banco que cobre o buraco não vira cobrança de hora extra",
       "HORAS" not in _a_banco)
    # OCIOSIDADE em TEMPO, e não em percentual: percentual ninguém controla.
    ok("compensar: a ociosidade vira «quanto tempo parado ainda cabe»",
       "ainda cabem no máximo" in _a_neg.get("OCIOSIDADE", "")
       and "por dia útil" in _a_neg["OCIOSIDADE"])
    # A GUARDA MEDE A MENSAGEM INTEIRA, e não uma frase dela: a mutação que
    # trocou "acima do teto" por "ainda dá para voltar" passou VERDE, porque o
    # "não volta neste mês" continuava no fim. Mensagem que se contradiz é
    # pior que mensagem errada — a pessoa escolhe a metade que prefere.
    _oc_perd = _a_perdido.get("OCIOSIDADE", "")
    ok("compensar: ociosidade já perdida é dita como perdida, e não maquiada",
       "não volta neste mês" in _oc_perd and "acima do teto de" in _oc_perd
       and "ainda cabem" not in _oc_perd and "ainda dá" not in _oc_perd
       and "por dia útil" not in _oc_perd)
    # TEMPO MÉDIO: o que já passou pesa, então a conta é sobre as PRÓXIMAS.
    ok("compensar: o tempo médio diz o teto das próximas demandas",
       f"{DEMANDAS_DE_REFERENCIA} demandas" in _a_neg.get("TEMPO", "")
       and "no máximo" in _a_neg["TEMPO"]
       and "a menos do que você leva hoje" in _a_neg["TEMPO"])
    ok("compensar: média irrecuperável é dita, e não vira meta impossível",
       "nem 10 demandas instantâneas" in _a_perdido.get("TEMPO", ""))
    # OS LIMITES NÃO SÃO ESCRITOS AQUI (Forma 5): quem os define é quem os
    # publica. Mudar o teto de ociosidade em `explicacao_metas` muda a frase.
    _fonte_ac = _insp_md.getsource(acoes_de_compensacao)
    ok("compensar: o teto vem de explicacao_metas e de metas_config",
       "_expl.OCIO_META_NORMAL" in _fonte_ac
       and "_mc.meta_execucao" in _fonte_ac
       and "_am.horas_devidas_min" in _fonte_ac
       and "_am._media_execucao_por_membro" in _fonte_ac)
    # A CADEIA REAL (Forma 7): a demonstração passa pelo `resumo_da_pessoa`,
    # e as três frases têm de chegar à tela desenhada por `pagina`.
    _ex_ac = exemplo().get("acoes") or {}
    ok("compensar: a demonstração produz as três pela apuração, não à mão",
       {"HORAS", "OCIOSIDADE", "TEMPO"} <= set(_ex_ac))
    # O RÓTULO E A AÇÃO NÃO PODEM DISCORDAR (Forma 5). Eles aparecem um
    # embaixo do outro no mesmo cartão: a apuração escreve "tempo médio (2h26,
    # alvo 1h30)" e a ação diz "sua média é X e o alvo é Y". Se as duas forem
    # calculadas por caminhos diferentes, a tela contradiz a si mesma — foi o
    # que aconteceu enquanto a demonstração passava uma média escrita à mão.
    _rot_tempo = [r for r, _o in exemplo()["crit_n"]
                  if _nome_do_criterio(r).startswith("TEMPO")]
    _rot_horas = [r for r, _o in exemplo()["crit_n"]
                  if _nome_do_criterio(r).startswith("HORAS")]
    import re as _re_g
    _nums_tempo = set(_re_g.findall(r"\d+h\d\d", _rot_tempo[0] if _rot_tempo else ""))
    ok("compensar: o rótulo da apuração e a ação dizem os MESMOS números",
       bool(_nums_tempo)
       and _nums_tempo <= set(_re_g.findall(r"\d+h\d\d", _ex_ac.get("TEMPO", "")))
       and bool(_rot_horas) and "3h00" in _rot_horas[0]
       and "3h00" in _ex_ac.get("HORAS", ""))
    # O DIVISOR DITO EM VOZ ALTA (dono, 11/12). Hoje já conta como decorrido,
    # então o ritmo é de amanhã em diante — e quem não souber disso divide por
    # um dia a mais e acha que está no ritmo estando atrás dele.
    _pd = _por_dia(380.0, {"uteis": 21, "decorridos": 9})
    ok("por dia: diz quantos dias faltam e que HOJE não entra",
       "32 pts por dia útil" in _pd and "<b>12</b> dias úteis que faltam" in _pd
       and SEM_HOJE in _pd)
    ok("por dia: sem dia restante, não inventa divisão",
       _por_dia(380.0, {"uteis": 21, "decorridos": 21}) == ""
       and _por_dia(0.0, {"uteis": 21, "decorridos": 9}) == "")
    ok("por dia: a ociosidade usa o mesmo divisor e o mesmo aviso",
       SEM_HOJE in _a_neg.get("OCIOSIDADE", "")
       and "dias úteis que faltam" in _a_neg["OCIOSIDADE"])
    ok("compensar: as três frases chegam à tela do colaborador",
       all(_s in _txt_demo for _s in ("O único caminho que resta é",
                                      "ainda cabem no máximo",
                                      "precisam sair em no máximo")))
    # ── AS FRASES DE ABERTURA E A EXPLICAÇÃO OFICIAL (dono, 11/12) ───────────
    _rec_in = []

    class _StIn:
        def markdown(self, x, **k):
            _rec_in.append(str(x))

        def __getattr__(self, _n):
            return lambda *a, **k: None

    _st_in = globals()["st"]
    globals()["st"] = _StIn()
    try:
        _vistas = {}
        for _ab in ABAS:
            _rec_in.clear()
            _intro(_ab)
            _vistas[_ab] = " ".join(_rec_in)
        _rec_in.clear()
        _intro("aba que não existe")
        _sem = " ".join(_rec_in)
    finally:
        globals()["st"] = _st_in
        _rec_in.clear()
    ok("abertura: TODA sub-aba tem a sua frase, e nenhuma repete a outra",
       all(_vistas[_a] for _a in ABAS)
       and len({_vistas[_a] for _a in ABAS}) == len(ABAS))
    # A FRASE DO DONO, NA LETRA DELE, na aba em que ele pediu.
    ok("abertura: a Visão Geral traz a frase que o dono escreveu",
       "o que você precisa melhorar na sua <b>meta individual</b>" in _vistas[ABAS[0]]
       and "<b>meta coletiva</b>" in _vistas[ABAS[0]]
       and "ambas as metas" in _vistas[ABAS[0]])
    ok("abertura: cada aba fala do que ELA mostra",
       "indicador por indicador" in _vistas[ABAS[1]]
       and "time inteiro" in _vistas[ABAS[2]]
       and "holerite" in _vistas[ABAS[3]].lower())
    ok("abertura: aba sem frase sai calada, e não com caixa vazia", _sem == "")
    ok("abertura: a frase é desenhada em TODA sub-aba, e não só na primeira",
       "_intro(_aba)" in _insp_md.getsource(pagina))
    # A EXPLICAÇÃO É A OFICIAL, e não um resumo meu ao lado dela (Forma 5).
    _fonte_ex = _insp_md.getsource(_explicacao_oficial)
    # MEDIDA NO QUE A EXPLICAÇÃO DESENHA, e não em "a chamada está no código":
    # a primeira versão desta guarda passou VERDE com um `return` colocado
    # antes da chamada — o texto continuava no arquivo e a tela ficava sem ele.
    _rec_ex = []

    class _StEx:
        def markdown(self, x, **k):
            _rec_ex.append(str(x))

        def expander(self, x, **k):
            _rec_ex.append(str(x))
            return self

        def caption(self, x, **k):
            _rec_ex.append(str(x))

        def columns(self, n, **k):
            return [self] * (n if isinstance(n, int) else len(n))

        def number_input(self, *a, **k):
            return 0.0

        def __getattr__(self, _n):
            return lambda *a, **k: None

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    import explicacao_metas as _expl_g
    _st_ex, _st_ex2 = globals()["st"], _expl_g.st
    globals()["st"] = _expl_g.st = _StEx()
    try:
        _explicacao_oficial({"dados": [{"cfg": {"max_faltas_nj_normal": 1,
                                                "max_faltas_nj_maxx": 0}}]})
        _txt_ex = " ".join(_rec_ex)
    except Exception as _e_ex:
        _txt_ex = f"ERRO {type(_e_ex).__name__}: {_e_ex}"
    finally:
        globals()["st"] = _st_ex
        _expl_g.st = _st_ex2
        _rec_ex.clear()
    ok("explicação: o texto OFICIAL é desenhado, e não um resumo meu"
       + (f" [{_txt_ex[:70]}]" if _txt_ex.startswith("ERRO") else ""),
       "Como as metas viram dinheiro no seu salário" in _txt_ex
       and "O que cada indicador mede" in _txt_ex)
    ok("explicação: a meta nova aparece explicada no texto oficial",
       "Falta/Atraso não justificável" in _txt_ex
       and "a <b>1ª</b> já tira" in _txt_ex)
    ok("explicação: as duas sub-abas chamam a oficial",
       "_explicacao_oficial" in _insp_md.getsource(_aba_individual)
       and "_explicacao_oficial" in _insp_md.getsource(_aba_coletivo))
    ok("explicação: os tetos saem do cfg do mês, e não do padrão do código",
       all(_k in _fonte_ex for _k in ("max_adv_normal", "max_faltas_nj_normal",
                                      "min_contrib_normal")))
    # DUAS SUB-ABAS, DUAS CHAVES: o campo de salário é um widget, e a mesma
    # chave em duas telas derruba a página com DuplicateElementKey.
    ok("explicação: cada sub-aba usa a sua chave de salário",
       "expl_salario_ind" in _fonte_ex
       and "expl_salario_col" in _insp_md.getsource(_aba_coletivo)
       and "expl_salario_col" not in _insp_md.getsource(_aba_individual))
    # ── FALTA/ATRASO NÃO JUSTIFICÁVEL ────────────────────────────────────────
    import ocorrencias as _oc_t
    _ocs = [{"id": "1", "ano": 2027, "mes": 1, "usuario": _ud,
             "data": "2027-01-08", "tipo": "falta", "motivo": "sem aviso"},
            {"id": "2", "ano": 2027, "mes": 1, "usuario": _ud,
             "data": "2027-01-20", "tipo": "atraso", "motivo": ""}]
    _a_nj = acoes_de_compensacao(_ud, _dd, {}, {}, DATA_EXEMPLO, 21, 9, _ocs)
    _a_nj0 = acoes_de_compensacao(_ud, _dd, {}, {}, DATA_EXEMPLO, 21, 9,
                                  _ocs[:1])
    ok("falta/atraso: passou do teto, a tela diz que NÃO se compensa no mês",
       "não se compensa" in _a_nj.get("FALTAS", "")
       and "<b>2</b> ocorrência" in _a_nj["FALTAS"]
       and "fale com o " in _a_nj["FALTAS"])
    # DENTRO DO TETO NÃO VIRA COBRANÇA: uma ocorrência com teto 1 está em dia.
    ok("falta/atraso: dentro do teto, nenhuma cobrança aparece",
       "FALTAS" not in _a_nj0)
    ok("falta/atraso: a seta abre a lista de verdade, com data e tipo",
       "08/01 · Falta não justificável — sem aviso" == _oc_t.rotulo(_ocs[0])
       and "itens=_it" in _insp_md.getsource(_aba_individual))
    # LISTA VAZIA É RESPOSTA ("nenhuma no mês"), e é diferente de "não tenho o
    # registro". MEDIDO NO QUE É DESENHADO: a primeira versão desta guarda
    # procurava a frase no `getsource` e passou VERDE com o ramo tornado
    # inalcançável — a frase continuava no arquivo, e o cartão já não a dizia.
    _rec_ct2 = []

    class _StCt:
        def markdown(self, x, **k):
            _rec_ct2.append(str(x))

        def caption(self, x, **k):
            _rec_ct2.append(str(x))

        def expander(self, x, **k):
            _rec_ct2.append(str(x))
            return self

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    _st_ct2 = globals()["st"]
    globals()["st"] = _StCt()
    try:
        _cartao_de_indicador("faltas (0 de 1)", True, seta="Ver", itens=[])
        _ct_vazia2 = " ".join(_rec_ct2)
        _rec_ct2.clear()
        _cartao_de_indicador("faltas (2 de 1)", False, seta="Ver",
                             itens=["08/01 · Falta não justificável"])
        _ct_cheia = " ".join(_rec_ct2)
        _rec_ct2.clear()
        _cartao_de_indicador("ociosidade", False, seta="Ver o registro")
        _ct_sem_reg = " ".join(_rec_ct2)
    finally:
        globals()["st"] = _st_ct2
        _rec_ct2.clear()
    ok("falta/atraso: lista vazia diz «nenhuma», e não «não exposto»",
       "Nenhuma ocorrência lançada neste mês" in _ct_vazia2
       and "ainda não está exposto" not in _ct_vazia2)
    ok("falta/atraso: a lista cheia sai na tela, ocorrência a ocorrência",
       "08/01 · Falta não justificável" in _ct_cheia)
    # E O RAMO ANTIGO CONTINUA VIVO para quem não tem registro nenhum.
    ok("seta sem registro continua dizendo que o registro não existe",
       "ainda não está exposto" in _ct_sem_reg
       and "Nenhuma ocorrência" not in _ct_sem_reg)
    ok("Visão Geral: critério sem número não ganha número inventado",
       "tempo médio (1h20)" in _vg_sem and "Deveria estar em" not in _vg_sem
       and "ainda não vem separado da apuração" in _vg_sem)
    # O HOLERITE MUDOU DE CASA: sai da Visão Geral e vira sub-aba.
    ok("Holerite: mora na sub-aba própria, com o mês em dinheiro junto",
       "_meu_holerite(u, agora, res)" in _insp_md.getsource(_aba_holerite)
       and "_meu_mes_em_dinheiro(res)" in _insp_md.getsource(_aba_holerite)
       and "_meu_holerite" not in _fonte_vg)
    # OS GRÁFICOS NÃO SÃO NOVOS: saem da Análise de Metas, com o MESMO `dados`.
    ok("gráficos: todos vêm de analise_metas, nenhum desenhado aqui",
       all(_c in _insp_md.getsource(_graficos_individuais)
           for _c in ("_am._chart_ind_pts", "_am._chart_linha_do_tempo"))
       and all(_c in _insp_md.getsource(_graficos_coletivos)
               for _c in ("_am._chart_pontuacao_meta", "_am._chart_linha_do_tempo")))
    # E O `dados` CHEGA POR ARGUMENTO, de dentro do resumo já apurado: ler o
    # board de novo custaria uma ida ao Trello a cada clique de sub-aba.
    ok("gráficos: o `dados` vem do resumo, sem segunda leitura do board",
       "_buscar_board" not in _insp_md.getsource(_graficos_individuais)
       and "_buscar_board" not in _insp_md.getsource(_graficos_coletivos)
       and '_r["dados"] = dados' in _insp_md.getsource(resumo_do_mes))
    # O EXEMPLO SAI DO PRODUTOR REAL (Forma 7): `crit_n` era escrito à mão.
    ok("demonstração: os critérios saem de `apuracao_bonus`, não da minha cabeça",
       "apuracao_bonus(" in _insp_md.getsource(exemplo)
       and any(_r.startswith("pontuação (") for _r, _o in _ex9["crit_n"])
       and len(_ex9["crit_x"]) == len(_ex9["crit_n"]))

    # A FOLGA CHEGA AO PAINEL PELO CFG JA LIDO (17/12). Com o duplo da planilha
    # instalado (30/12) o `checar_autoteste` deixou de ver o defeito: esta
    # guarda mede o EFEITO — o painel recebe a folga do cfg da apuracao.
    import explicacao_metas as _expl_md
    _render_orig_md, _kw_md = _expl_md.render, {}
    _expl_md.render = lambda **kw: _kw_md.update(kw)
    try:
        _explicacao_oficial({"dados": [{"cfg": {"folga_ocio_dia_min": 45}}]})
    finally:
        _expl_md.render = _render_orig_md
    ok("o painel da meta recebe a folga do cfg ja lido, e nao vai a planilha",
       _kw_md.get("folga_min") == 45)

    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
