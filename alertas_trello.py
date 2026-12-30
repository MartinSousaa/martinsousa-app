"""alertas_trello.py — os dois avisos do instante, no Trello (dono, 23/10).

    "Ociosidade detectada e sendo contabilizada!!!"
    "Você está em duas demandas ao mesmo tempo" (a coluna Desativar não conta)

No Studio os dois já aparecem na tela "Meu desempenho" (`meu_desempenho`).
Aqui eles chegam ONDE A PESSOA ESTÁ: um comentário no Trello marcando @ela, e
o app do Trello manda a notificação no celular.

ONDE COMENTA
------------
- Duas demandas: no próprio cartão, que é onde está o problema.
- Ociosidade: a pessoa não tem cartão rodando — é essa a ociosidade —, então
  não há cartão dela onde avisar. O aviso vai num cartão fixo do quadro cujo
  nome tem "ALERTAS" (o dono cria uma vez). Sem ele, este aviso é pulado e o
  log diz por quê.

QUANDO
------
Roda junto com a rotina do fim de expediente (`fechar_expediente.py`), a cada
vez que ela roda. A ociosidade só avisa depois de `ESPERA_MIN` seguidos sem
cartão — a mesma folga que a conta da ociosidade dá entre um cartão e o
seguinte (`placar_core.GRACA_ENTRE_MIN`) — e uma vez só por episódio. As duas
demandas avisam uma vez por par de cartões por dia. Sem isso o celular da
equipe tocaria a cada 5 minutos.

A FOLGA DO DIA (dono, 17/12)
----------------------------
Mesmo uma vez por episódio era demais: a equipe para 5 minutos para jogar o
lixo fora, atender a portaria ou ir ao banheiro, e o celular tocava dizendo que
havia ociosidade "sendo contabilizada". Numa jornada de 9h há 1h de almoço MAIS
1h por dia de parada permitida (`placar_core.folga_ocio_dia`, configurável no
mês) — e é só depois que a ociosidade SOMADA DO DIA passa dessa folga que o
aviso sai. Antes disso não há nada a avisar: aquele tempo não derruba meta
nenhuma.

O total do dia vem de `placar_core.ociosidade_do_dia`, a mesma conta de sempre,
sobre as janelas de ponto que esta rotina já monta. Quando ele não puder ser
medido (board ou relógio sem resposta), NÃO se avisa — e o log diz por quê:
voltar a avisar sem saber é exatamente o alarme falso que esta folga calou.

Escreve no board real, então tem as travas do fechar_expediente: só produção
e `--simular` para ver sem aplicar.
"""
import json
from datetime import datetime, timedelta

ABA_ESTADO = "alertas_trello"
NOME_CARTAO = "ALERTAS"
TIMEOUT_TRELLO = (10, 30)


def espera_min():
    import placar_core as _pc
    return int(getattr(_pc, "GRACA_ENTRE_MIN", 5))


# ── A decisão (pura) ─────────────────────────────────────────────────────────
def decidir(agora, rodando, no_exp, estado, espera=5, ocio_hoje=None, folga=None):
    """O que avisar agora. Pura.

    rodando    {username: [(nome, coluna, id)]} dos cartões EM ANDAMENTO.
    no_exp     {username: bool} — dentro do expediente batido agora.
    estado     {username: {"ocioso_desde", "avisou_ocio", "duas"}} da rodada passada.
    ocio_hoje  {username: minutos ociosos já somados HOJE}. Sem a pessoa na
               chave, a ociosidade dela não foi medida nesta rodada e NÃO se
               avisa — ver a docstring do módulo.
    folga      minutos de folga do dia (`placar_core.folga_ocio_dia`).

    Devolve ([{"tipo", "usuario", "card_id"|None, "texto"}], estado_novo).
    """
    import placar_core as _pc_d
    ocio_hoje = {} if ocio_hoje is None else ocio_hoje
    folga = _pc_d.PAUSA_PESSOAL_MIN if folga is None else folga
    import meu_desempenho as _md
    acoes, novo = [], {}
    dia = agora.strftime("%Y-%m-%d")
    for u in sorted(set(rodando) | set(no_exp)):
        e = dict(estado.get(u) or {})
        rod = rodando.get(u) or []
        duas = _md.demandas_simultaneas(rod)
        if len(duas) >= 2:
            chave = dia + "|" + "|".join(sorted(x[2] for x in duas))
            if e.get("duas") != chave:
                acoes.append({
                    "tipo": "duas", "usuario": u, "card_id": duas[0][2],
                    "texto": (f"🟡 @{u} você está em {len(duas)} demandas ao mesmo tempo: "
                              + " · ".join(f"“{x[0][:60]}”" for x in duas)
                              + ". Ponha INTERROMPIDO numa delas antes de seguir "
                                "(cartões na coluna Desativar não contam).")})
                e["duas"] = chave
        if no_exp.get(u) and not rod:
            desde = e.get("ocioso_desde")
            if not desde:
                e["ocioso_desde"] = agora.isoformat()
            elif (not e.get("avisou_ocio")
                  and agora - datetime.fromisoformat(desde) >= timedelta(minutes=espera)
                  # A FOLGA DO DIA: enquanto ela cobrir, não há o que avisar.
                  # Quem não foi medido não entra na chave e não recebe aviso.
                  and u in ocio_hoje
                  and _pc_d.situacao_da_folga(ocio_hoje.get(u), folga)[2]):
                # NENHUM MINUTO NO TEXTO (dono, 30/12): a equipe vê só a meta
                # e o "% acima", nunca o tamanho do balde, o saldo ou quanto
                # resta. Minuto no aviso diria o tamanho do balde.
                acoes.append({
                    "tipo": "ocio", "usuario": u, "card_id": None,
                    "texto": (f"⚠️ @{u} Ociosidade detectada e sendo contabilizada!!! "
                              "Nenhum cartão seu está EM ANDAMENTO.")})
                e["avisou_ocio"] = True
        else:
            # Voltou a trabalhar, ou saiu do expediente: o episódio acabou.
            e.pop("ocioso_desde", None)
            e.pop("avisou_ocio", None)
        novo[u] = e
    return acoes, novo


def cartao_de_alertas(cards):
    """O id do cartão fixo de avisos (nome com "ALERTAS"). '' sem ele. Pura."""
    for c in cards or []:
        if NOME_CARTAO in (c.get("name") or "").upper():
            return c.get("id", "")
    return ""


# ── O mundo (rede e planilha) ────────────────────────────────────────────────
def _aba():
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet(ABA_ESTADO)
    except Exception:
        return planilha.add_worksheet(title=ABA_ESTADO, rows=2, cols=1)


def _ler_estado():
    try:
        return json.loads(_aba().acell("A1").value or "{}")
    except Exception:
        return {}


def _gravar_estado(estado):
    try:
        _aba().update_acell("A1", json.dumps(estado, ensure_ascii=False))
    except Exception:
        pass


def _comentar(card_id, texto):
    import requests
    import placar_core as _pc
    try:
        r = requests.post(f"https://api.trello.com/1/cards/{card_id}/actions/comments",
                          params={"key": _pc.TRELLO_KEY, "token": _pc.TRELLO_TOKEN,
                                  "text": texto}, timeout=TIMEOUT_TRELLO)
        return r.ok, ("" if r.ok else f"HTTP {r.status_code}")
    except Exception as e:
        return False, str(e)[:140]


def main(simular=False, agora=None, log=print):
    """Uma rodada. Devolve quantos avisos saíram. Quem chama já preparou o
    secrets e conferiu que é produção (`fechar_expediente.main`)."""
    import placar_core as _pc
    import batidas as _bat
    import meu_desempenho as _md
    agora = agora or datetime.now(_pc.FUSO)
    if not _pc.eh_dia_util(agora.date()):
        return 0
    listas, cards, membros_map, *_ = _pc._buscar_board()
    if not cards:
        log("Alertas: o board não respondeu.")
        return 0
    mapa = _bat.mapa() or {}
    # OS TRECHOS COM CARTÃO RODANDO, uma vez para o board inteiro: é o que a
    # conta da ociosidade precisa além das janelas de ponto. Sem eles não se
    # mede o dia, e sem o dia não se avisa (ver a docstring do módulo).
    ativos, _erro_at = {}, ""
    try:
        ativos = _pc.intervalos_por_membro(
            cards, _pc._buscar_acoes_board(_pc._desde_curto(3)),
            membros_map, listas=listas)
    except Exception as e:
        _erro_at = f"{type(e).__name__}: {str(e)[:100]}"
    folga = _pc.folga_ocio_dia(agora.year, agora.month)
    rodando, no_exp, ocio_hoje = {}, {}, {}
    for u in _pc.MEMBROS_ATIVOS:
        rodando[u] = _md.cartoes_rodando(u, listas, cards, membros_map, com_id=True)
        try:
            jan = _bat.janelas_do_dia((mapa.get(u) or {}).get(agora.date()),
                                      agora.date(), _pc.FUSO, agora=agora,
                                      fim_contrato=_pc.horario_de(u)["fim"])
        except Exception:
            jan = []
        no_exp[u] = _md.no_expediente(jan, agora)
        # A MESMA CONTA DE SEMPRE (`placar_core.ociosidade_do_dia`), sobre o
        # dia de hoje, com as tolerâncias QUE VALEM HOJE: as de 10 e 5 min
        # até 31/12/2026; desde 2027 zero, porque elas gastam do balde do dia
        # (`placar_core.gracas_do_dia`) — a mesma regra da conta do mês.
        if jan and not _erro_at:
            try:
                ocio_hoje[u] = _pc.ociosidade_do_dia(
                    jan, ativos.get(u) or [], *_pc.gracas_do_dia(agora))[0]
            except Exception as e:
                _erro_at = _erro_at or f"{type(e).__name__}: {str(e)[:100]}"
    if _erro_at:
        log(f"Alertas: a ociosidade do dia não pôde ser medida ({_erro_at}) — "
            "nenhum aviso de ociosidade nesta rodada.")
    acoes, estado = decidir(agora, rodando, no_exp, _ler_estado(), espera_min(),
                            ocio_hoje=ocio_hoje, folga=folga)
    fixo = cartao_de_alertas(cards)
    feitos = 0
    for a in acoes:
        alvo = a["card_id"] or fixo
        if not alvo:
            log(f"Alertas: ociosidade de {a['usuario']} sem aviso — crie no "
                f"quadro um cartão com '{NOME_CARTAO}' no nome.")
            continue
        if simular:
            log(f"  [simulado] {a['texto']}")
            continue
        ok, det = _comentar(alvo, a["texto"])
        feitos += ok
        log(("  avisado: " if ok else "  FALHOU: ") + a["texto"][:90] + (f" · {det}" if det else ""))
    if not simular:
        _gravar_estado(estado)
    return feitos


if __name__ == "__main__":
    import placar_core as _pc_t
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    _t = lambda h, m: datetime(2026, 10, 27, h, m, tzinfo=_pc_t.FUSO)
    A, B, D = ("Caneca", "PRODUÇÃO", "c1"), ("Porta", "PRODUÇÃO", "c2"), ("Conferir", "DESATIVAR", "c3")

    _a, _e = decidir(_t(10, 0), {"bia": [A, B]}, {"bia": True}, {})
    ok("duas demandas: avisa no próprio cartão, marcando a pessoa",
       [(x["tipo"], x["card_id"]) for x in _a] == [("duas", "c1")] and "@bia" in _a[0]["texto"])
    _a2, _ = decidir(_t(10, 5), {"bia": [A, B]}, {"bia": True}, _e)
    ok("duas demandas: o mesmo par não avisa de novo no dia", _a2 == [])
    ok("duas demandas: Desativar não conta",
       decidir(_t(10, 0), {"bia": [A, D]}, {"bia": True}, {})[0] == [])

    # A FOLGA DO DIA JA ESTOURADA: so assim o aviso volta a existir. Sem ela
    # estes casos todos sairiam em silencio — que e o comportamento novo.
    _EST = {"bia": 75.0}     # 75 min hoje, folga de 60: estourou
    _DENTRO = {"bia": 25.0}  # 25 min hoje: ainda cabe
    _a, _e = decidir(_t(10, 0), {"bia": []}, {"bia": True}, {}, 5, _EST, 60)
    ok("ociosidade: a primeira rodada sem cartão só marca o início", _a == [] and _e["bia"]["ocioso_desde"])
    _a, _e = decidir(_t(10, 3), {"bia": []}, {"bia": True}, _e, 5, _EST, 60)
    ok("ociosidade: antes da folga de 5 min não avisa", _a == [])
    _a, _e = decidir(_t(10, 6), {"bia": []}, {"bia": True}, _e, 5, _EST, 60)
    ok("ociosidade: passou a folga, avisa uma vez com a frase do dono",
       len(_a) == 1 and "Ociosidade detectada e sendo contabilizada!!!" in _a[0]["texto"]
       and _a[0]["card_id"] is None)
    # NENHUM MINUTO NO AVISO (dono, 30/12): minuto diria o tamanho do balde.
    import re as _re_at
    _sem_user = _a[0]["texto"].replace("@bia", "")
    ok("e o aviso não traz minuto, folga nem saldo (só que está sendo contabilizada)",
       not _re_at.search(r"\d", _sem_user)
       and not _re_at.search(r"folga|restam|saldo|\bmin\b", _sem_user, _re_at.I))
    # A medida do dia usa as tolerâncias QUE VALEM no dia (desde 2027, zero).
    # Pelo AST da chamada em `main`: a única outra conta do dia fora do mês.
    import ast as _ast_at
    import inspect as _insp_at
    _chamadas = [n for n in _ast_at.walk(_ast_at.parse(_insp_at.getsource(main)))
                 if isinstance(n, _ast_at.Call)
                 and getattr(n.func, "attr", "") == "ociosidade_do_dia"]
    ok("o dia do aviso é medido com as tolerâncias do dia (gracas_do_dia), não as de 2026",
       len(_chamadas) == 1 and any(
           isinstance(a, _ast_at.Starred) and isinstance(a.value, _ast_at.Call)
           and getattr(a.value.func, "attr", "") == "gracas_do_dia"
           for a in _chamadas[0].args))
    _a, _e = decidir(_t(10, 20), {"bia": []}, {"bia": True}, _e, 5, _EST, 60)
    ok("ociosidade: o mesmo episódio não avisa de novo", _a == [])
    _a, _e = decidir(_t(10, 25), {"bia": [A]}, {"bia": True}, _e, 5, _EST, 60)
    ok("ociosidade: voltou a trabalhar, o episódio fecha", "ocioso_desde" not in _e["bia"])
    ok("ociosidade: fora do expediente (almoço, depois da saída) não avisa",
       decidir(_t(12, 30), {"bia": []}, {"bia": False},
               {"bia": {"ocioso_desde": _t(12, 0).isoformat()}}, 5, _EST, 60)[0] == [])

    # ── A FOLGA DO DIA (dono, 17/12) ─────────────────────────────────────────
    #
    # O defeito que ela cala: 5 minutos parado faziam o celular tocar. Estes
    # tres casos sao o aviso NAO saindo — e so o terceiro e silencio ruim.
    _e_d = {"bia": {"ocioso_desde": _t(10, 0).isoformat()}}
    ok("a folga do dia segura o aviso: 25 min de 60 usados, nada toca",
       decidir(_t(10, 30), {"bia": []}, {"bia": True}, dict(_e_d), 5, _DENTRO, 60)[0] == [])
    ok("e no minuto em que ela estoura, o aviso sai",
       len(decidir(_t(10, 30), {"bia": []}, {"bia": True}, dict(_e_d), 5,
                   {"bia": 60.5}, 60)[0]) == 1)
    ok("exatamente na folga ainda não avisa (60 de 60)",
       decidir(_t(10, 30), {"bia": []}, {"bia": True}, dict(_e_d), 5,
               {"bia": 60.0}, 60)[0] == [])
    ok("sem medição do dia (board ou relógio mudo) NÃO se avisa",
       decidir(_t(10, 30), {"bia": []}, {"bia": True}, dict(_e_d), 5, {}, 60)[0] == [])
    ok("a folga configurada manda: com 30 min de folga, 40 no dia já avisa",
       len(decidir(_t(10, 30), {"bia": []}, {"bia": True}, dict(_e_d), 5,
                   {"bia": 40.0}, 30)[0]) == 1)
    ok("quem decide 'estourou' é placar_core.situacao_da_folga, e não esta rotina",
       _pc_t.situacao_da_folga(75.0, 60.0)[2] is True
       and _pc_t.situacao_da_folga(25.0, 60.0) == (25.0, 35.0, False))
    ok("cartão fixo: acha pelo nome com ALERTAS",
       cartao_de_alertas([{"id": "x", "name": "Caneca"}, {"id": "z", "name": "⚠️ Alertas da equipe"}]) == "z")
    ok("a folga é a mesma da conta da ociosidade", espera_min() == _pc_t.GRACA_ENTRE_MIN)
    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
