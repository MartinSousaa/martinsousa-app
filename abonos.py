"""
abonos.py — Horas que não contam para ninguém, e por quê.

Queda de internet, falta de energia, prédio sem acesso: o trabalho para, mas os
indicadores não. O cartão continua acumulando tempo com a etiqueta EM ANDAMENTO,
a ociosidade sobe porque ninguém está executando nada, e o atraso chega pelo
tempo estimado da coluna. A equipe é cobrada por uma hora que não foi dela.

O abono é um trecho de tempo, com data, hora e motivo, que sai da conta.

Por que UM lugar só conserta os três indicadores
------------------------------------------------
Tanto o relógio do cartão quanto a ociosidade partem de "janelas" — os pedaços
do dia em que se espera trabalho. Descontando o abono das janelas, some junto:

  tempo do cartão   -> não corre durante o abono, então o atraso por tempo
                       estimado deixa de acontecer
  ociosidade        -> a hora parada não entra no denominador nem no buraco
  tempo de execução -> cai pelo mesmo motivo do primeiro

Descontar em cada indicador separadamente daria três contas para manter em
acordo — e é assim que duas telas passam a discordar.

Dois donos, porque são duas origens
-----------------------------------
Sem dono, o abono vale para a equipe inteira — é o caso original, o evento do
escritório. Com dono, vale só para uma pessoa: é o PEDIDO DE ABATIMENTO, onde
o colaborador conta o trabalho que fez e o sistema não viu (filmou sem a
etiqueta FILMAGEM, analisou a demanda sem abrir o cartão). Aquilo virava
ociosidade dela, e o indicador estava certo — ele mede o que o Trello viu.

O pedido nasce PENDENTE e não muda indicador nenhum enquanto ninguém decidir;
só o APROVADO desconta. O gestor pode aprovar menos do que foi pedido: quem
manda escreve o horário de memória, quem confere tem o cartão e a câmera.
Recusa não apaga a linha — sem ver a decisão e o porquê, a pessoa manda o
mesmo pedido de novo na semana seguinte.

Dois tipos, porque são dois momentos diferentes
-----------------------------------------------
  parada     lançada DEPOIS. A internet caiu das 9h às 11h e você registra ao
             fim. Um dia, com hora de início e fim.
  periodo    lançado ANTES. Emenda de feriado, férias coletivas, feriado
             regional. Uma faixa de datas, dia inteiro.

A conta é a mesma para os dois: hora que sai da janela de trabalho. O que muda
é a forma de preencher.
"""

from datetime import datetime, time, timedelta

import gspread
import streamlit as st

ABA_NOME = "abonos"
# data_fim e tipo entraram depois; user, status e o rastro da decisao entraram
# junto com o pedido da equipe. Linha antiga, sem nada disso, vale como um dia
# so, do tipo "parada", da equipe inteira e ja aprovada — que e exatamente o
# que ela era.
COLUNAS = ["data", "data_fim", "inicio", "fim", "motivo", "tipo",
           "user", "status", "criado_em", "decidido_por", "decidido_em", "obs",
           # Link do comprovante no Drive. Motivo escrito e a versao da pessoa;
           # atestado e foto sao a prova. Quem decide precisava pedir por fora,
           # no WhatsApp, e a prova nao ficava junto do pedido que ela justifica.
           "anexo",
           # Do que trata o pedido. Sem isto, todo pedido virava abono de
           # ociosidade — inclusive o que a pessoa mandou para contestar uma
           # advertencia ou justificar um atraso no relogio.
           "assunto"]

# ── Do que trata o pedido ────────────────────────────────────────────────────
#
# Nem todo pedido apaga um pedaco do expediente. Contestar advertencia e
# justificar atraso no relogio sao outra conversa, e o abono nao tem como
# resolve-las sozinho — mas o pedido precisa PODER ser feito e ficar registrado,
# senao ele volta para o WhatsApp e some.
#
# `DESCONTA_JANELA` e o que separa os dois grupos: so estes tiram tempo do
# expediente. Os demais sao decisao registrada, sem efeito automatico, e a tela
# diz isso na cara de quem pede — aprovar algo que nao faz nada, sem avisar, e
# pior do que nao ter o campo.
ASS_ADVERTENCIA = "advertencia"
ASS_ATRASO      = "atraso"
ASS_FALTA       = "falta"
ASS_OCIOSIDADE  = "ociosidade"
ASS_PRAZO       = "prazo"

# Em ordem alfabetica pelo rotulo, como o gestor pediu.
ASSUNTOS = [
    (ASS_ADVERTENCIA, "Advertência — contestar uma advertência lançada"),
    (ASS_ATRASO,      "Atraso ou tolerância no ponto — trânsito, médico, atestado"),
    (ASS_FALTA,       "Falta — dia inteiro, com atestado"),
    (ASS_OCIOSIDADE,  "Ociosidade — trabalhou sem cartão aberto ou sem etiqueta"),
    (ASS_PRAZO,       "Prazo da demanda — o cartão estourou por motivo externo"),
]

# Linha sem assunto e anterior a este campo, e todas elas eram de ociosidade:
# era o unico pedido que existia. Ler como outra coisa mudaria o passado.
ASSUNTO_PADRAO = ASS_OCIOSIDADE

# Quais assuntos realmente apagam tempo do expediente, e de onde.
#   ociosidade -> some da ociosidade E do relogio do cartao (a pessoa estava
#                 trabalhando; o tempo nao e ocioso nem deve pesar no prazo)
#   prazo      -> some so do relogio do cartao (o prazo travou por fora, mas a
#                 pessoa nao estava produzindo naquele intervalo)
DESCONTA_OCIOSIDADE = {ASS_OCIOSIDADE}
DESCONTA_PRAZO      = {ASS_OCIOSIDADE, ASS_PRAZO}
#   falta      -> o DIA INTEIRO vira abonado (dono, 30/11: «se foi abonado não
#                 deve ter horas [cobradas], senão sempre ficarão negativos»).
#                 A RHiD recebe o atestado e não abona as horas; sem isto o
#                 dia de atestado entrava como falta na meta de horas, como
#                 ociosidade e como desconto no holerite. Efeito em
#                 `relogio_ponto._pontualidade_rhid_intervalo`, que é por onde
#                 o abono da RHiD já entrava — um ponto só para os quatro.
ABONA_O_DIA         = {ASS_FALTA}
# Assuntos que mudam algum número sozinhos, ao serem aprovados.
TEM_EFEITO          = DESCONTA_PRAZO | ABONA_O_DIA


def rotulo_assunto(chave):
    """O texto do assunto, ou a propria chave quando ela for desconhecida."""
    for c, r in ASSUNTOS:
        if c == chave:
            return r
    return str(chave or ASSUNTO_PADRAO)


TIPO_PARADA = "parada"
TIPO_PERIODO = "periodo"
DIA_INTEIRO = (time(0, 0), time(23, 59))

# O ciclo do pedido. Lancamento do gestor nasce APROVADO — ele e a propria
# aprovacao. Pedido da equipe nasce pendente e so desconta quando alguem decide.
PENDENTE = "pendente"
APROVADO = "aprovado"
RECUSADO = "recusado"

# Abono sem dono vale para a equipe inteira: e o caso que ele foi feito para
# cobrir, a queda de energia do escritorio. Com dono, vale so para uma pessoa.
TODOS = ""


def _crono(rotulo, seg, detalhe=""):
    try:
        import cronometro
        cronometro.marcar(rotulo, seg, detalhe)
    except Exception:
        pass


@st.cache_resource
def _aba():
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        aba = planilha.worksheet(ABA_NOME)
    except Exception:
        aba = planilha.add_worksheet(title=ABA_NOME, rows=300,
                                     cols=len(COLUNAS))
        aba.append_row(COLUNAS, value_input_option="RAW")
        return aba
    _completar_cabecalho(aba)
    return aba


def _completar_cabecalho(aba):
    """Põe no cabeçalho as colunas que entraram depois que a aba nasceu.

    A aba de produção foi criada com seis colunas. Gravar `user` e `status` sem
    escrever o cabeçalho primeiro daria uma linha com valores em células que
    `get_all_records()` não sabe nomear: o pedido seria salvo e lido como abono
    da equipe inteira, já aprovado — o contrário do que ele é.

    Roda uma vez por sessão, junto com o cache da aba, e não faz nada quando o
    cabeçalho já está completo.
    """
    try:
        atual = aba.row_values(1) or []
        if len(atual) >= len(COLUNAS) and atual[:len(COLUNAS)] == COLUNAS:
            return
        faltam = [c for c in COLUNAS if c not in atual]
        if not faltam:
            return
        if aba.col_count < len(atual) + len(faltam):
            aba.add_cols(len(atual) + len(faltam) - aba.col_count)
        aba.update(
            values=[atual + faltam],
            range_name=f"A1:{gspread.utils.rowcol_to_a1(1, len(atual) + len(faltam))}",
            value_input_option="RAW")
    except Exception:
        # Cabecalho e conveniencia: sem ele o pedido nao grava direito, e
        # `salvar` ja devolve o erro para a tela. Derrubar a pagina inteira
        # aqui seria pior.
        pass


def _hhmm(texto, padrao=None):
    """'09:30' -> time(9, 30). Devolve `padrao` quando não dá para ler."""
    try:
        h, m = str(texto).strip().split(":")[:2]
        return time(int(h), int(m))
    except (ValueError, AttributeError):
        return padrao


def _data(texto):
    """Aceita '2026-09-02' e '02/09/2026'. None quando não dá para ler."""
    t = str(texto or "").strip()
    for forma in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(t, forma).date()
        except ValueError:
            continue
    return None


@__import__("pre_leitura").copia(300)
def carregar():
    """[{'data': date, 'inicio': time, 'fim': time, 'motivo': str}].

    Vazio em qualquer falha: sem abono, os indicadores voltam a ser o que são
    hoje. Abono que não carrega não pode virar hora abonada por engano.
    """
    try:
        import time as _t
        _t0 = _t.perf_counter()
        linhas = _aba().get_all_records()
        _crono("Planilha: abonos", _t.perf_counter() - _t0, f"{len(linhas)} linhas")
    except Exception:
        return []

    fora = []
    for i, r in enumerate(linhas, start=2):   # 2: a linha 1 e o cabecalho
        d = _data(r.get("data"))
        ini = _hhmm(r.get("inicio"), DIA_INTEIRO[0])
        fim = _hhmm(r.get("fim"), DIA_INTEIRO[1])
        if not d or fim <= ini:
            continue
        fora.append({
            "linha": i,
            "data": d,
            # Sem data_fim a linha e de um dia so. E o formato antigo, e ele
            # continua valendo sem conversao nenhuma.
            "data_fim": _data(r.get("data_fim")) or d,
            "inicio": ini, "fim": fim,
            "motivo": str(r.get("motivo") or "").strip(),
            "tipo": (str(r.get("tipo") or "").strip().lower()
                     or TIPO_PARADA),
            "user": str(r.get("user") or "").strip(),
            # Linha sem status e do tempo em que so o gestor lancava: ela ja
            # valia, e continua valendo. Ler como pendente apagaria abono
            # antigo do calculo sem ninguem pedir.
            "status": (str(r.get("status") or "").strip().lower() or APROVADO),
            "criado_em": str(r.get("criado_em") or "").strip(),
            "decidido_por": str(r.get("decidido_por") or "").strip(),
            "decidido_em": str(r.get("decidido_em") or "").strip(),
            "obs": str(r.get("obs") or "").strip(),
            "anexo": str(r.get("anexo") or "").strip(),
            "assunto": (str(r.get("assunto") or "").strip().lower()
                        or ASSUNTO_PADRAO),
        })
    fora.sort(key=lambda a: (a["data"], a["inicio"]), reverse=True)
    return fora


def _cabecalho(aba):
    """A ordem REAL das colunas na planilha, não a de COLUNAS.

    A aba foi ganhando colunas ao longo do tempo, e o cabeçalho de uma planilha
    antiga pode não estar na ordem em que COLUNAS está hoje. Gravar por posição
    fixa escreveria o status na coluna do motivo.
    """
    try:
        atual = [c for c in (aba.row_values(1) or []) if c]
    except Exception:
        atual = []
    return atual or list(COLUNAS)


def _agora():
    """Carimbo de data e hora em Brasília, para o rastro da decisão."""
    from datetime import timezone, timedelta
    return datetime.now(timezone(timedelta(hours=-3))).strftime("%Y-%m-%d %H:%M")


def aceita_pedido(data, hoje):
    """O pedido da equipe vale para esta data? Só do mês que ainda não virou
    (dono, 30/11: «ao virar o mês o sistema trava e não permite ajustes»).
    O lançamento do gestor não passa por aqui. Pura."""
    d = data.date() if hasattr(data, "date") else data
    h = hoje.date() if hasattr(hoje, "date") else hoje
    return (d.year, d.month) >= (h.year, h.month)


def salvar(data, inicio, fim, motivo, data_fim=None, tipo=TIPO_PARADA,
           user=TODOS, status=APROVADO, anexo="", assunto=ASSUNTO_PADRAO):
    """Acrescenta um abono. Devolve (ok, mensagem).

    O lançamento do gestor nasce aprovado — ele é a própria aprovação. O pedido
    da equipe chega com user preenchido e status pendente, e não muda nenhum
    indicador enquanto ninguém decidir.
    """
    data_fim = data_fim or data
    if fim <= inicio:
        return False, "A hora final tem que ser depois da inicial."
    if data_fim < data:
        return False, "A data final tem que ser igual ou depois da inicial."
    if not str(motivo or "").strip():
        return False, "Escreva o que você estava fazendo nesse horário."
    valores = {
        "data": data.strftime("%Y-%m-%d"),
        "data_fim": data_fim.strftime("%Y-%m-%d"),
        "inicio": inicio.strftime("%H:%M"), "fim": fim.strftime("%H:%M"),
        "motivo": str(motivo or "").strip(), "tipo": tipo,
        "user": str(user or ""), "status": status, "criado_em": _agora(),
        "decidido_por": "", "decidido_em": "", "obs": "",
        "anexo": str(anexo or ""),
        "assunto": str(assunto or ASSUNTO_PADRAO),
    }
    try:
        aba = _aba()
        aba.append_row([valores.get(c, "") for c in _cabecalho(aba)],
                       value_input_option="RAW")
        carregar.clear()
        return True, ""
    except Exception as e:
        return False, str(e)[:200]


def _escrever(linha, valores):
    """{coluna: valor} numa linha já existente. Devolve (ok, mensagem)."""
    try:
        aba = _aba()
        ordem = _cabecalho(aba)
        # UMA gravação para todos os campos: célula a célula eram 4 a 6 por
        # aprovação, e a cota do Google é por minuto (o 429 de 07/10). Mesmo
        # modo de entrada da `update_cell` de antes (USER_ENTERED).
        from gspread.utils import rowcol_to_a1
        dados = [{"range": rowcol_to_a1(int(linha), ordem.index(nome) + 1),
                  "values": [[valor]]}
                 for nome, valor in valores.items() if nome in ordem]
        if dados:
            aba.batch_update(dados, value_input_option="USER_ENTERED")
        carregar.clear()
        return True, ""
    except Exception as e:
        return False, str(e)[:200]


def aprovar(linha, quem, inicio=None, fim=None, obs=""):
    """Aprova o pedido daquela linha, com o horário que o gestor decidir.

    O gestor pode aprovar menos do que foi pedido — o colaborador chuta o
    horário de memória, e quem confere tem o cartão e a câmera. Passar
    inicio/fim reescreve o trecho antes de aprovar.
    """
    campos = {"status": APROVADO, "decidido_por": str(quem or ""),
              "decidido_em": _agora(), "obs": str(obs or "").strip()}
    if inicio is not None and fim is not None:
        if fim <= inicio:
            return False, "A hora final tem que ser depois da inicial."
        campos["inicio"] = inicio.strftime("%H:%M")
        campos["fim"] = fim.strftime("%H:%M")
    return _escrever(linha, campos)


def recusar(linha, quem, obs=""):
    """Recusa o pedido daquela linha. A linha fica, com o motivo da recusa.

    Apagar seria mais simples e seria pior: o colaborador precisa ver que o
    pedido foi visto e por que não passou, senão manda de novo.
    """
    return _escrever(linha, {"status": RECUSADO, "decidido_por": str(quem or ""),
                             "decidido_em": _agora(),
                             "obs": str(obs or "").strip()})


def remover(data, inicio):
    """Apaga o abono daquela data e hora. Devolve (ok, mensagem)."""
    try:
        aba = _aba()
        for i, r in enumerate(aba.get_all_records(), start=2):
            if (_data(r.get("data")) == data
                    and _hhmm(r.get("inicio")) == inicio):
                aba.delete_rows(i)
                carregar.clear()
                return True, ""
        return False, "Abono não encontrado."
    except Exception as e:
        return False, str(e)[:200]


def remover_linha(linha):
    """Apaga a linha exata. Devolve (ok, mensagem).

    Dois pedidos do mesmo dia e da mesma hora, de pessoas diferentes, são
    normais — `remover` acharia o primeiro dos dois.
    """
    try:
        _aba().delete_rows(int(linha))
        carregar.clear()
        return True, ""
    except Exception as e:
        return False, str(e)[:200]


def pendentes(lista=None):
    """Os pedidos esperando decisão, do mais antigo para o mais novo.

    Fila do gestor: quem esperou mais aparece primeiro.
    """
    fila = [a for a in (carregar() if lista is None else lista)
            if a["status"] == PENDENTE]
    fila.sort(key=lambda a: (a["data"], a["inicio"]))
    return fila


def do_usuario(username, lista=None):
    """Tudo que aquela pessoa pediu, do mais novo para o mais velho."""
    u = str(username or "").strip().lower()
    return [a for a in (carregar() if lista is None else lista)
            if a["user"].lower() == u]


def janelas_do_dia(dia, fuso, lista=None, username=None, assuntos=None):
    """[(inicio, fim)] dos abonos que alcançam aquele dia, no fuso pedido.

    Um período de férias coletivas é uma linha só e vale para cada dia dentro
    dela — por isso a comparação é de faixa, e não de igualdade.

    Só o APROVADO desconta. Pedido pendente que já saísse da conta faria o
    indicador melhorar sozinho no instante do envio, e a aprovação do gestor
    viraria enfeite.

    Abono sem dono é do escritório e vale para todo mundo. Com dono, vale só
    para a pessoa: a Beatriz esquecer de abrir o cartão não pode abonar a
    ociosidade do Gabriel. Sem `username`, só os da equipe inteira entram —
    quem pergunta "quanto o time parou" não quer o esquecimento de ninguém.
    """
    u = str(username or "").strip().lower()
    fora = []
    for a in (carregar() if lista is None else lista):
        if a["status"] != APROVADO:
            continue
        if a["user"] and a["user"].lower() != u:
            continue
        if not (a["data"] <= dia <= a["data_fim"]):
            continue
        # Pedido de advertencia aprovado nao pode apagar hora de expediente.
        # Sem este filtro, contestar uma advertencia abonaria a ociosidade do
        # dia junto — de graca, e sem ninguem ter pedido isso.
        if assuntos is not None and a.get("assunto", ASSUNTO_PADRAO) not in assuntos:
            continue
        fora.append((datetime.combine(dia, a["inicio"], tzinfo=fuso),
                     datetime.combine(dia, a["fim"], tzinfo=fuso)))
    return fora


def dias_de_recesso(lista):
    """{date} dos dias cobertos por um PERIODO coletivo aprovado. Pura.

    Periodo (`TIPO_PERIODO`) e dia inteiro por definicao: emenda de feriado,
    ferias coletivas, recesso. Sem dono (`TODOS`) e da equipe inteira; com
    dono e o pedido de uma pessoa, e nao tira o dia do calendario de ninguem.
    So o APROVADO conta, como em `janelas_do_dia`.

    A faixa vai no maximo a um ano: linha digitada com o ano errado nao pode
    virar um laco de dez mil dias dentro de quem pergunta "e dia util?".
    """
    fora = set()
    for a in lista or []:
        if (a.get("status") != APROVADO or a.get("tipo") != TIPO_PERIODO
                or str(a.get("user") or "").strip() != TODOS):
            continue
        d, fim = a.get("data"), a.get("data_fim") or a.get("data")
        if not d or not fim or fim < d:
            continue
        n = 0
        while d <= fim and n < 366:
            fora.add(d)
            d += timedelta(days=1)
            n += 1
    return fora


def dia_abonado(dia, username, lista=None):
    """O gestor aprovou falta com atestado para esta pessoa neste dia? Pura
    quando recebe `lista`.

    Só APROVADO, e só do dono do pedido — como em `janelas_do_dia`. O horário
    do pedido não importa: o assunto é «dia inteiro»."""
    u = str(username or "").strip().lower()
    if not u:
        return False
    for a in (carregar() if lista is None else lista):
        if (a["status"] == APROVADO and a.get("assunto") in ABONA_O_DIA
                and a["user"].lower() == u
                and a["data"] <= dia <= a["data_fim"]):
            return True
    return False


def dia_coletivo(dia, lista=None):
    """O escritório inteiro parou o dia todo? (recesso, emenda, férias
    coletivas) Pura quando recebe `lista`.

    Só APROVADO, sem dono, e o dia INTEIRO: um período, ou uma parada de
    00:00 a 23:59. A queda de energia de duas horas não é dia sem expediente.
    Quem lê: `relogio_ponto._pontualidade_rhid_intervalo`, a FONTE — o dia
    vira abonado para os quatro leitores (meta de horas, holerite, pendência
    e ociosidade), como o atestado; e `folha_mes.faltas_com_domingo`, que não
    tira o domingo de ninguém por ele (dono, 30/12)."""
    for a in (carregar() if lista is None else lista):
        if (a["status"] == APROVADO and not a["user"]
                and a["data"] <= dia <= a["data_fim"]
                and (a["tipo"] == TIPO_PERIODO or (a["inicio"], a["fim"]) == DIA_INTEIRO)):
            return True
    return False


# O QUE O RECESSO VALE NA FOLHA (Triagem, 01/01/2027). O dono ainda decide
# entre três: "feriado" (o dia é pago, como feriado), "banco" (sai do banco de
# horas) e "ferias" (férias coletivas). Até ele decidir vale "feriado": das
# três, é a única que nunca desconta reais — e descontar reais num dia em que
# o escritório fechou é o que nenhuma das três dá. Um parâmetro só, lido por
# `abono_coletivo_min`; a fonte é `relogio_ponto._pontualidade_rhid_intervalo`.
COLETIVO_NA_FOLHA = "feriado"
COLETIVO_OPCOES = ("feriado", "banco", "ferias")
COLETIVO_IMPLEMENTADO = ("feriado",)


def abono_coletivo_min(trab_min, jornada_min, regra=None):
    """Quantos minutos o dia coletivo abona. Pura.

    "feriado": fecha a jornada (o que faltou vira abono, sem somar duas vezes
    com quem bateu ponto). Regra que ainda não tem conta cai em "feriado" —
    nunca em zero, que seria o desconto que nenhuma das três opções dá."""
    r = regra or COLETIVO_NA_FOLHA
    if r not in COLETIVO_IMPLEMENTADO:
        r = "feriado"
    # Hoje só "feriado" tem conta; "banco" e "ferias" entram aqui quando o
    # dono decidir, e o autoteste trava que nenhuma delas dá zero.
    return max(float(jornada_min or 0) - float(trab_min or 0), 0.0) if r == "feriado" else 0.0


def descontar(janelas, abonos):
    """Tira os trechos abonados de uma lista de janelas de trabalho.

    Uma janela partida ao meio por um abono vira duas. Janela inteiramente
    dentro do abono desaparece. É a mesma conta de `_buracos`, do outro lado.
    """
    if not abonos:
        return list(janelas)
    fora = []
    for ini, fim in janelas:
        pedacos = [(ini, fim)]
        for a_ini, a_fim in abonos:
            novos = []
            for s, e in pedacos:
                if a_fim <= s or a_ini >= e:      # não se tocam
                    novos.append((s, e))
                    continue
                if a_ini > s:
                    novos.append((s, a_ini))
                if a_fim < e:
                    novos.append((a_fim, e))
            pedacos = novos
        fora.extend(pedacos)
    return fora


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # A TRAVA DO MÊS (dono, 30/11): o pedido só vale para o mês que não virou.
    from datetime import date as _dt_t
    ok("aceita_pedido: mês atual sim; mês que virou não; vale com datetime",
       aceita_pedido(_dt_t(2026, 11, 1), _dt_t(2026, 11, 30))
       and aceita_pedido(_dt_t(2026, 11, 29), _dt_t(2026, 11, 30))
       and not aceita_pedido(_dt_t(2026, 11, 30), _dt_t(2026, 12, 1))
       and not aceita_pedido(_dt_t(2025, 12, 31), _dt_t(2026, 1, 2))
       and aceita_pedido(datetime(2026, 12, 1, 9), datetime(2026, 12, 1, 10)))

    # 07/10, o 429: aprovar gravava célula a célula. Agora é UMA requisição.
    class _AbaT:
        def __init__(self):
            self.lotes, self.celulas = [], []

        def batch_update(self, dados, **k):
            self.lotes.append((list(dados), k))

        def update_cell(self, *a, **k):
            self.celulas.append(a)
    _a = _AbaT()
    _g = (_aba, _cabecalho, carregar)
    globals()["_aba"] = lambda: _a
    globals()["_cabecalho"] = lambda aba: ["user", "status", "decidido_por",
                                           "decidido_em", "obs"]
    globals()["carregar"] = type("C", (), {"clear": staticmethod(lambda: None)})()
    try:
        _ok, _msg = _escrever(5, {"status": "APROVADO", "decidido_por": "leo",
                                  "obs": "ok", "coluna_que_nao_existe": 1})
    finally:
        globals()["_aba"], globals()["_cabecalho"], globals()["carregar"] = _g
    ok("aprovar grava todos os campos numa requisição só",
       _ok and len(_a.lotes) == 1 and not _a.celulas)
    ok("cada campo na coluna certa da linha certa, e o que não existe fica fora",
       [d["range"] for d in _a.lotes[0][0]] == ["B5", "C5", "E5"]
       and [d["values"] for d in _a.lotes[0][0]] == [[["APROVADO"]], [["leo"]],
                                                     [["ok"]]])
    ok("com o mesmo modo de entrada de antes",
       _a.lotes[0][1].get("value_input_option") == "USER_ENTERED")

    # `descontar` com janelas na forma que o placar e o ponto montam: pares de
    # datetime com fuso (`placar_core.py:1606`, `relogio_ponto.py:1138`), e
    # abonos na forma que a função irmã acima devolve.
    from datetime import datetime as _dt_t, timedelta as _td_t, timezone as _tz_t
    _fz = _tz_t(_td_t(hours=-3))

    def _h(hh, mm=0):
        return _dt_t(2026, 10, 8, hh, mm, tzinfo=_fz)
    _jan = [(_h(8), _h(12)), (_h(13), _h(18))]
    ok("abono no meio parte a janela em duas",
       descontar(_jan, [(_h(9), _h(10))])
       == [(_h(8), _h(9)), (_h(10), _h(12)), (_h(13), _h(18))])
    ok("janela inteira dentro do abono some",
       descontar(_jan, [(_h(12, 30), _h(19))]) == [(_h(8), _h(12))])
    ok("abono que não toca a janela não muda nada, e sem abono volta igual",
       descontar(_jan, [(_h(12), _h(13))]) == _jan and descontar(_jan, []) == _jan)

    # ATESTADO APROVADO = DIA ABONADO (dono, 30/11). Lista no formato que
    # `carregar` devolve; o caminho inteiro (RHiD → horas/ociosidade) é
    # medido no auto-teste do relogio_ponto.
    from datetime import date as _date_da, time as _time_da

    def _ped(d, st_, ass, user="bia"):
        return {"data": _date_da(2026, 10, d), "data_fim": _date_da(2026, 10, d),
                "inicio": _time_da(9), "fim": _time_da(10), "user": user,
                "status": st_, "assunto": ass}
    _l_da = [_ped(13, APROVADO, ASS_FALTA), _ped(14, PENDENTE, ASS_FALTA),
             _ped(15, APROVADO, ASS_OCIOSIDADE), _ped(16, APROVADO, ASS_FALTA, "gabi")]
    ok("dia_abonado: só falta APROVADA, só do dono do pedido",
       dia_abonado(_date_da(2026, 10, 13), "Bia", _l_da)
       and not dia_abonado(_date_da(2026, 10, 14), "bia", _l_da)
       and not dia_abonado(_date_da(2026, 10, 15), "bia", _l_da)
       and not dia_abonado(_date_da(2026, 10, 16), "bia", _l_da)
       and not dia_abonado(_date_da(2026, 10, 13), "", _l_da))
    # O formato real (aba lida em 30/12): o recesso 24/12–03/01 é período
    # 00:00–23:59 sem dono; a tarde de 23/12 é parada 12–18 sem dono.
    _col = [dict(_ped(24, APROVADO, ASS_OCIOSIDADE, ""), data=_date_da(2026, 12, 24),
                 data_fim=_date_da(2027, 1, 3), tipo=TIPO_PERIODO,
                 inicio=DIA_INTEIRO[0], fim=DIA_INTEIRO[1]),
            dict(_ped(23, APROVADO, ASS_OCIOSIDADE, ""), data=_date_da(2026, 12, 23),
                 data_fim=_date_da(2026, 12, 23), tipo=TIPO_PARADA,
                 inicio=_time_da(12), fim=_time_da(18)),
            dict(_ped(5, PENDENTE, ASS_OCIOSIDADE, ""), data=_date_da(2027, 1, 5),
                 data_fim=_date_da(2027, 1, 5), tipo=TIPO_PERIODO,
                 inicio=DIA_INTEIRO[0], fim=DIA_INTEIRO[1]),
            dict(_ped(6, APROVADO, ASS_FALTA, "bia"), data=_date_da(2027, 1, 6),
                 data_fim=_date_da(2027, 1, 6), tipo=TIPO_PERIODO,
                 inicio=DIA_INTEIRO[0], fim=DIA_INTEIRO[1])]
    ok("dia_coletivo: o recesso inteiro sim (até o último dia); meia parada, pendente e "
       "pedido de uma pessoa não",
       dia_coletivo(_date_da(2026, 12, 28), _col) and dia_coletivo(_date_da(2027, 1, 3), _col)
       and not dia_coletivo(_date_da(2027, 1, 4), _col)
       and not dia_coletivo(_date_da(2026, 12, 23), _col)
       and not dia_coletivo(_date_da(2027, 1, 5), _col)
       and not dia_coletivo(_date_da(2027, 1, 6), _col))
    ok("abono_coletivo_min: padrão «feriado» fecha a jornada; meio dia batido abona o "
       "resto; regra sem conta ainda cai em feriado, nunca em zero",
       COLETIVO_NA_FOLHA == "feriado" and COLETIVO_NA_FOLHA in COLETIVO_OPCOES
       and abono_coletivo_min(0, 480) == 480.0 and abono_coletivo_min(240, 480) == 240.0
       and abono_coletivo_min(600, 480) == 0.0 and abono_coletivo_min(0, 480, "banco") == 480.0)
    ok("TEM_EFEITO: falta passa a ter efeito; advertência e atraso continuam sem",
       ASS_FALTA in TEM_EFEITO and ASS_OCIOSIDADE in TEM_EFEITO
       and ASS_ADVERTENCIA not in TEM_EFEITO and ASS_ATRASO not in TEM_EFEITO)
    ok("janelas_do_dia: a falta abona o DIA, não vira trecho de ociosidade",
       janelas_do_dia(_date_da(2026, 10, 13), _fz, _l_da, username="bia",
                      assuntos=DESCONTA_OCIOSIDADE) == []
       and len(janelas_do_dia(_date_da(2026, 10, 15), _fz, _l_da, username="bia",
                              assuntos=DESCONTA_OCIOSIDADE)) == 1)

    # O RECESSO (dono, 30/12): `dias_de_recesso` devolve so o periodo da
    # equipe, aprovado, dia a dia — e a faixa absurda nao vira laco infinito.
    from datetime import date as _d_rc
    _p_rc = {"data": _d_rc(2026, 12, 24), "data_fim": _d_rc(2027, 1, 3),
             "inicio": DIA_INTEIRO[0], "fim": DIA_INTEIRO[1], "tipo": TIPO_PERIODO,
             "user": TODOS, "status": APROVADO, "assunto": ASSUNTO_PADRAO}
    ok("recesso: o periodo coletivo aprovado vira 11 dias, de 24/12 a 03/01",
       len(dias_de_recesso([_p_rc])) == 11)
    ok("recesso: de uma pessoa, pendente ou parada, nenhum dia",
       not dias_de_recesso([dict(_p_rc, user="bia"), dict(_p_rc, status=PENDENTE),
                            dict(_p_rc, tipo=TIPO_PARADA)]))
    ok("recesso: faixa digitada com o ano errado para em um ano",
       len(dias_de_recesso([dict(_p_rc, data_fim=_d_rc(2036, 1, 3))])) == 366)

    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
