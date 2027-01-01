"""
relogio_ponto.py — Módulo de Relógio de Ponto para MS Studio

Responsabilidades:
  1. Armazenar registros de ponto no Google Sheets (aba "ponto")
  2. UI Streamlit para registro de: entrada, saída almoço, volta almoço, fim expediente, ausência
  3. Calcular: horas disponíveis, ociosidade e tolerâncias utilizadas por colaborador/dia
  4. Prover dados exportáveis para analise_metas.py
  5. [MASTER ONLY] Relatório RHiD: atrasos, desempenho, banco de horas e ociosidade via API
"""

import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, date, time, timedelta
from typing import Optional

import placar_core as _pc
import rhid_api as _rhid

# ── Constantes ─────────────────────────────────────────────────────────────────
MEMBROS = _pc.MEMBROS_ATIVOS          # {"username": "Nome", ...}


def _nao_bate_ponto():
    """Usernames de quem nao usa o relogio. Vazio em qualquer falha.

    Sem isto, as duas telas de ponto tratavam quem nao bate ponto igual a quem
    faltou: 0% de desempenho no Resumo por Colaborador e "Nao registrado" em
    vermelho no Status Hoje. Quem bate o olho le "essa pessoa rendeu zero", e o
    numero vira conversa de avaliacao — sobre uma medicao que nunca existiu.
    """
    try:
        import equipe_config as _ec_bp
        return _ec_bp.nao_batem()
    except Exception:
        return set()
MASTERS = _pc.MASTERS                 # {"martinsousa", "renan"}

# ── Horários de expediente ────────────────────────────────────────────────────
# Definidos em placar_core: o cálculo de tempo de cartão também precisa deles
# para cortar o que caiu fora do expediente, e duas cópias divergiriam.
HORARIO_PADRAO = _pc.HORARIO_PADRAO
HORARIOS       = _pc.HORARIOS
ALMOCO_MINUTOS = _pc.ALMOCO_MINUTOS
TOLERANCIA_ENTRADA_MIN = _pc.TOLERANCIA_ENTRADA_MIN
FOLGA_ENTRADA_MIN      = _pc.FOLGA_ENTRADA_MIN
FOLGA_ALMOCO_MIN       = _pc.FOLGA_ALMOCO_MIN

ENTRADA_ESPERADA = HORARIO_PADRAO["entrada"]
FIM_EXPEDIENTE   = HORARIO_PADRAO["fim"]
SAIDA_ALMOCO     = _pc.ALMOCO[0]
VOLTA_ALMOCO     = _pc.ALMOCO[1]

TOLERANCIA_MINUTOS = 10   # legado: folga do cálculo antigo

horario_de = _pc.horario_de


def limite_tolerancia(username: Optional[str]) -> time:
    """Até que horas a entrada ainda conta como tolerância, e não como atraso."""
    ent = horario_de(username)["entrada"]
    return (datetime.combine(date.min, ent)
            + timedelta(minutes=TOLERANCIA_ENTRADA_MIN)).time()


TIPOS_PONTO = {
    "entrada":        "🟢 Entrada",
    "saida_almoco":   "🍽️ Saída Almoço",
    "volta_almoco":   "↩️ Volta Almoço",
    "fim_expediente": "🔴 Fim de Expediente",
    "ausencia":       "⛔ Ausência",
}

# ── Google Sheets ──────────────────────────────────────────────────────────────

import planilha as _plan
# Nome vindo do ambiente: producao usa o padrao, homologacao usa a copia.
PLANILHA_NOME = _plan.nome()
ABA_PONTO     = "ponto"
COLUNAS_PONTO = ["data", "username", "tipo", "horario", "observacao", "criado_em", "criado_por"]


# Reutiliza a conexao entre reruns. Sem isso cada chamada refazia
# from_service_account_info + gspread.authorize + open() + worksheet() —
# quatro idas a rede antes de ler o primeiro dado, por modulo, a cada rerun.
def _cliente_gs():
    """Cliente gspread compartilhado (ver sheets.py).

    Era um bloco proprio de credencial + authorize, identico em nove
    modulos: nove trocas de token por processo, todas no cold start.
    """
    import sheets as _sh
    return _sh.cliente()


@st.cache_resource
def _aba_ponto():
    """Retorna a aba 'ponto' da planilha, criando-a se necessário."""
    # A planilha e aberta uma vez por processo em sheets.py. Aqui cada
    # modulo abria a sua, e abrir por nome custa uma varredura do Drive.
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        aba = planilha.worksheet(ABA_PONTO)
        # Garante que todas as colunas existem no cabeçalho
        cabecalho = aba.row_values(1)
        for col in COLUNAS_PONTO:
            if col not in cabecalho:
                aba.add_cols(1)
                col_idx = len(cabecalho) + 1
                aba.update_cell(1, col_idx, col)
                cabecalho.append(col)
        return aba
    except gspread.exceptions.WorksheetNotFound:
        aba = planilha.add_worksheet(title=ABA_PONTO, rows=5000, cols=len(COLUNAS_PONTO))
        aba.append_row(COLUNAS_PONTO, value_input_option="RAW")
        return aba


@__import__("pre_leitura").copia(90)
def _carregar_ponto_todos() -> list[dict]:
    """Carrega todos os registros de ponto do Google Sheets (cache de 90 s;
    invalidado na hora por _salvar_registro e _deletar_registro)."""
    aba = _aba_ponto()
    registros = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
    resultado = []
    for r in registros:
        resultado.append({
            "data":       str(r.get("data",       "")).strip(),
            "username":   str(r.get("username",   "")).strip(),
            "tipo":       str(r.get("tipo",        "")).strip(),
            "horario":    str(r.get("horario",    "")).strip() or None,
            "observacao": str(r.get("observacao", "")).strip() or None,
            "criado_em":  str(r.get("criado_em",  "")).strip(),
            "criado_por": str(r.get("criado_por", "")).strip(),
        })
    return resultado


def agora_local():
    """A hora de Brasília. NUNCA `_pc.agora_br()` cru neste arquivo.

    O container do Railway roda em UTC, e o horário do ponto é DIGITADO por
    uma pessoa (`time_input`, mais abaixo) — ou seja, Brasília. Comparar os
    dois dava três horas de diferença no painel "quem está disponível agora".
    """
    return datetime.now(_pc.FUSO).replace(tzinfo=None)


def hoje_local():
    """A data de Brasília.

    `date.today()` no container vira o dia seguinte às 21h locais, e o painel
    passava a procurar os registros de AMANHÃ — que não existem. Todo mundo
    aparecia como "não registrado" a partir das nove da noite.
    """
    return agora_local().date()


def _get_registros(data_str: str, username: Optional[str] = None) -> list[dict]:
    """Retorna registros de ponto de uma data (YYYY-MM-DD), opcionalmente filtrado por usuário."""
    todos = _carregar_ponto_todos()
    regs  = [r for r in todos if r["data"] == data_str]
    if username:
        regs = [r for r in regs if r["username"] == username]
    regs.sort(key=lambda r: (r["username"], r["horario"] or "99:99"))
    return regs


def _get_registros_periodo(ano: int, mes: int) -> list[dict]:
    """Retorna todos os registros de ponto de um mês (ano, mes)."""
    prefixo = f"{ano:04d}-{mes:02d}"
    todos   = _carregar_ponto_todos()
    regs    = [r for r in todos if r["data"].startswith(prefixo)]
    regs.sort(key=lambda r: (r["data"], r["username"], r["horario"] or "99:99"))
    return regs


def _salvar_registro(data_str, username, tipo, horario_str, observacao, criado_por):
    """Upsert: atualiza linha existente ou adiciona nova linha no Google Sheets.

    Retorna (ok: bool, erro: str). Ponto é dado de folha de pagamento — uma
    falha aqui NAO pode passar despercebida, entao o resultado volta para o
    chamador em vez de ser engolido.
    """
    try:
        aba       = _aba_ponto()
        criado_em = _pc.agora_br().strftime("%d/%m/%Y %H:%M")
        nova_linha = [
            data_str, username, tipo,
            horario_str or "", observacao or "",
            criado_em, criado_por,
        ]
        all_vals = aba.get_all_values()          # inclui cabeçalho na posição 0
        for i, row in enumerate(all_vals[1:], start=2):   # 1-based, pula cabeçalho
            if (len(row) >= 3
                    and row[0] == data_str
                    and row[1] == username
                    and row[2] == tipo):
                aba.update(f"A{i}:G{i}", [nova_linha], value_input_option="RAW")
                _carregar_ponto_todos.clear()
                return True, ""
        aba.append_row(nova_linha, value_input_option="RAW")
        _carregar_ponto_todos.clear()
        return True, ""
    except Exception as e:
        return False, str(e)


def _deletar_registro(data_str, username, tipo):
    """Remove uma linha do Sheets que corresponde a (data, username, tipo).

    Retorna (ok: bool, erro: str).
    """
    try:
        aba      = _aba_ponto()
        all_vals = aba.get_all_values()
        for i, row in enumerate(all_vals[1:], start=2):
            if (len(row) >= 3
                    and row[0] == data_str
                    and row[1] == username
                    and row[2] == tipo):
                aba.delete_rows(i)
                _carregar_ponto_todos.clear()
                return True, ""
        return False, "Registro não encontrado na planilha."
    except Exception as e:
        return False, str(e)


# ── Cálculo de indicadores ─────────────────────────────────────────────────────

def _parse_horario(h: Optional[str]) -> Optional[time]:
    if not h:
        return None
    try:
        parts = h.split(":")
        return time(int(parts[0]), int(parts[1]))
    except Exception:
        return None


def _diff_min(t1: Optional[time], t2: Optional[time]) -> float:
    """Diferença em minutos (t2 - t1). Retorna 0 se inválido."""
    if not t1 or not t2:
        return 0.0
    dt1 = datetime.combine(date.min, t1)
    dt2 = datetime.combine(date.min, t2)
    return max((dt2 - dt1).total_seconds() / 60, 0)


def calcular_indicadores_dia(regs: list[dict], username: Optional[str] = None) -> dict:
    """
    Recebe lista de registros de um dia para um único colaborador.
    Retorna dict com:
      - ausente (bool)
      - entrada, saida_almoco, volta_almoco, fim_expediente (time|None)
      - horas_disponiveis (float, minutos)
      - duracao_almoco (float, minutos)
      - tolerancia_min (float — minutos de atraso acima da tolerância base)
      - saiu_cedo_min (float — minutos antes do fim esperado)
    """
    r = {
        "ausente":          False,
        "entrada":          None,
        "saida_almoco":     None,
        "volta_almoco":     None,
        "fim_expediente":   None,
        "horas_disponiveis": 0.0,
        "duracao_almoco":   0.0,
        "tolerancia_min":   0.0,
        "saiu_cedo_min":    0.0,
        # Pontualidade (contagem, não minutos)
        "tolerancia_entrada":  False,
        "tolerancia_almoco":   False,
        "atraso_entrada":      False,
        "atraso_almoco":       False,
        "min_atraso_entrada":  0.0,
        "min_atraso_almoco":   0.0,
        "qtd_tolerancias":     0,
        "qtd_atrasos":         0,
    }
    # Cada colaborador pode ter horário próprio; sem username, usa o padrão.
    if username is None and regs:
        username = regs[0].get("username")
    _h = horario_de(username)
    entrada_esperada = _h["entrada"]
    fim_esperado     = _h["fim"]
    limite_tol       = limite_tolerancia(username)

    tipos = {reg["tipo"]: reg for reg in regs}

    if "ausencia" in tipos:
        r["ausente"] = True
        return r

    r["entrada"]        = _parse_horario(tipos.get("entrada",        {}).get("horario"))
    r["saida_almoco"]   = _parse_horario(tipos.get("saida_almoco",   {}).get("horario"))
    r["volta_almoco"]   = _parse_horario(tipos.get("volta_almoco",   {}).get("horario"))
    r["fim_expediente"] = _parse_horario(tipos.get("fim_expediente", {}).get("horario"))

    # Duração almoço
    r["duracao_almoco"] = _diff_min(r["saida_almoco"], r["volta_almoco"])

    # Horas disponíveis = (fim - entrada) - almoço
    total_periodo = _diff_min(r["entrada"], r["fim_expediente"])
    r["horas_disponiveis"] = max(total_periodo - r["duracao_almoco"], 0)

    # ── Pontualidade ──────────────────────────────────────────────────────────
    # Entrada em tres faixas: os 5 primeiros minutos nao registram nada, os 5
    # seguintes consomem tolerancia, e depois disso e atraso. Para quem entra
    # 09:00: nada ate 09:05, tolerancia ate 09:10, atraso a partir dai.
    if r["entrada"]:
        atraso_ent = _diff_min(entrada_esperada, r["entrada"])   # > 0 se atrasado
        if r["entrada"] > limite_tol:
            r["atraso_entrada"]     = True
            r["min_atraso_entrada"] = atraso_ent
        elif atraso_ent > FOLGA_ENTRADA_MIN:
            r["tolerancia_entrada"] = True
            r["min_atraso_entrada"] = atraso_ent
            r["tolerancia_min"]     = atraso_ent

    # Almoço: conta pela duração, não pelo relógio de parede. Duas faixas apenas
    # — 5 minutos livres e, passando disso, atraso. Tolerância só na entrada.
    _excedeu = 0.0
    if r["saida_almoco"] and r["volta_almoco"]:
        _excedeu = _diff_min(r["saida_almoco"], r["volta_almoco"]) - ALMOCO_MINUTOS
    elif r["volta_almoco"] and r["volta_almoco"] > VOLTA_ALMOCO:
        # Sem a saída registrada, só resta comparar com o horário de referência.
        _excedeu = _diff_min(VOLTA_ALMOCO, r["volta_almoco"])
    if _excedeu > FOLGA_ALMOCO_MIN:
        r["atraso_almoco"]     = True
        r["min_atraso_almoco"] = _excedeu

    # Entrada e volta do almoço são ocorrências separadas: atrasar nas duas no
    # mesmo dia conta dois atrasos. O mesmo vale para as tolerâncias.
    r["qtd_atrasos"]     = int(r["atraso_entrada"]) + int(r["atraso_almoco"])
    r["qtd_tolerancias"] = (int(r["tolerancia_entrada"])
                            + int(r["tolerancia_almoco"]))

    # Saiu cedo (antes do fim esperado)
    if r["fim_expediente"]:
        r["saiu_cedo_min"] = max(_diff_min(r["fim_expediente"], fim_esperado), 0)

    return r


def calcular_resumo_mes(ano: int, mes: int) -> dict:
    """
    Retorna dict {username: resumo_mensal} com:
      - dias_trabalhados, dias_ausentes, total_horas_disp (min),
        total_tolerancia_min, total_saiu_cedo_min
      - detalhes: [{data, ...indicadores_dia}]
    """
    regs = _get_registros_periodo(ano, mes)

    # Agrupa por data → username → lista de registros
    from collections import defaultdict
    por_data_user: dict = defaultdict(lambda: defaultdict(list))
    for reg in regs:
        por_data_user[reg["data"]][reg["username"]].append(reg)

    # Inicializa resumo para todos os membros
    resumo = {
        u: {
            "dias_trabalhados":    0,
            "dias_ausentes":       0,
            "total_horas_disp":    0.0,  # em minutos
            "total_tolerancia_min": 0.0,
            "total_saiu_cedo_min":  0.0,
            "qtd_tolerancias":     0,
            "qtd_atrasos":         0,
            "atrasos_entrada":     0,
            "atrasos_almoco":      0,
            "detalhes":            [],
        }
        for u in MEMBROS
    }

    for data_str, users in sorted(por_data_user.items()):
        for username, rlist in users.items():
            if username not in resumo:
                continue
            ind = calcular_indicadores_dia(rlist, username)
            if ind["ausente"]:
                resumo[username]["dias_ausentes"] += 1
            else:
                resumo[username]["dias_trabalhados"]    += 1
                resumo[username]["total_horas_disp"]    += ind["horas_disponiveis"]
                resumo[username]["total_tolerancia_min"] += ind["tolerancia_min"]
                resumo[username]["total_saiu_cedo_min"]  += ind["saiu_cedo_min"]
                resumo[username]["qtd_tolerancias"] += ind["qtd_tolerancias"]
                resumo[username]["qtd_atrasos"]     += ind["qtd_atrasos"]
                resumo[username]["atrasos_entrada"] += int(ind["atraso_entrada"])
                resumo[username]["atrasos_almoco"]  += int(ind["atraso_almoco"])
            resumo[username]["detalhes"].append({"data": data_str, **ind})

    return resumo


def get_ausencias_hoje(data_str: Optional[str] = None) -> list[str]:
    """Retorna lista de usernames ausentes hoje (ou na data informada)."""
    d = data_str or hoje_local().isoformat()
    regs = _get_registros(d)
    ausentes = [r["username"] for r in regs if r["tipo"] == "ausencia"]
    # Presentes são quem registrou qualquer ponto que não seja ausência
    presentes = {r["username"] for r in regs if r["tipo"] != "ausencia"}
    # Quem não registrou nada não sabemos — retornamos só quem explicitamente marcou ausência
    return ausentes


def get_disponiveis_agora(data_str: Optional[str] = None) -> dict:
    """
    Retorna dict {username: status} onde status é:
      'disponivel' | 'almoco' | 'encerrado' | 'ausente' | 'nao_registrado'
    """
    d = data_str or hoje_local().isoformat()
    regs = _get_registros(d)
    agora = agora_local().time()

    resultado = {u: "nao_registrado" for u in MEMBROS}

    por_user: dict = {}
    for reg in regs:
        por_user.setdefault(reg["username"], []).append(reg)

    for u, rlist in por_user.items():
        if u not in resultado:
            continue
        tipos = {r["tipo"]: r for r in rlist}
        if "ausencia" in tipos:
            resultado[u] = "ausente"
        elif "fim_expediente" in tipos:
            fim = _parse_horario(tipos["fim_expediente"]["horario"])
            resultado[u] = "encerrado" if (fim and agora >= fim) else "disponivel"
        elif "volta_almoco" in tipos:
            resultado[u] = "disponivel"
        elif "saida_almoco" in tipos:
            resultado[u] = "almoco"
        elif "entrada" in tipos:
            resultado[u] = "disponivel"

    return resultado


# ── Interface Streamlit ────────────────────────────────────────────────────────

def _cor_status(status: str) -> str:
    return {
        "disponivel":    "#1BAF7A",
        "almoco":        "#EDA100",
        "encerrado":     "#888888",
        "ausente":       "#E34948",
        "nao_registrado":"#555555",
        # Cinza, nao vermelho: nao bater ponto nao e ausencia.
        "sem_relogio":   "#6B7280",
    }.get(status, "#555555")


def _label_status(status: str) -> str:
    return {
        "disponivel":    "✅ Disponível",
        "almoco":        "🍽️ Almoço",
        "encerrado":     "🏠 Encerrado",
        "ausente":       "⛔ Ausente",
        "nao_registrado":"❓ Não registrado",
        "sem_relogio":   "🕒 Não bate ponto",
    }.get(status, status)


def _fmt_min(m: float) -> str:
    if m <= 0:
        return "0 min"
    h = int(m // 60); mm = int(m % 60)
    if h > 0 and mm > 0:
        return f"{h}h{mm:02d}"
    elif h > 0:
        return f"{h}h"
    return f"{mm}min"


def _secao_status_hoje():
    """Painel de status atual de todos os colaboradores."""
    hoje = hoje_local().isoformat()
    status_map = get_disponiveis_agora(hoje)
    regs = _get_registros(hoje)

    # Calcula indicadores por usuário
    por_user: dict = {}
    for reg in regs:
        por_user.setdefault(reg["username"], []).append(reg)

    _fora_do_relogio = _nao_bate_ponto()

    cards = []
    for username, nome in MEMBROS.items():
        status = status_map.get(username, "nao_registrado")
        if username in _fora_do_relogio and status == "nao_registrado":
            status = "sem_relogio"
        cor = _cor_status(status)
        label_s = _label_status(status)

        rlist = por_user.get(username, [])
        ind = calcular_indicadores_dia(rlist) if rlist else None

        # Horários registrados
        tipos = {r["tipo"]: r.get("horario", "") for r in rlist}
        linha_h = "  ·  ".join(
            f"{TIPOS_PONTO[t].split(' ', 1)[0]} {h}"
            for t, h in tipos.items()
            if h
        ) or "Nenhum registro hoje"

        horas_str = _fmt_min(ind["horas_disponiveis"]) if ind and not ind["ausente"] else "—"

        cards.append(
            f'<div style="background:var(--ms-metric-bg);border:1px solid var(--ms-divisor);'
            f'border-radius:8px;padding:12px 14px;border-left:3px solid {cor};">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">'
            f'<span style="font-size:13px;font-weight:700;color:var(--ms-texto);">{nome}</span>'
            f'<span style="font-size:11px;font-weight:600;color:{cor};">{label_s}</span></div>'
            f'<div style="font-size:10px;color:var(--ms-texto-sec);">{linha_h}</div>'
            f'<div style="font-size:9px;color:var(--ms-texto-sec);margin-top:4px;">Disponível hoje: <b style="color:var(--ms-texto);">{horas_str}</b></div>'
            f'</div>'
        )

    st.markdown(
        f'<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:8px;">'
        + "".join(cards) + '</div>',
        unsafe_allow_html=True
    )

    # Alerta de ausência / sobrecarga
    ausentes = [MEMBROS[u] for u, s in status_map.items() if s == "ausente"]
    if ausentes:
        total = len(MEMBROS)
        presentes = total - len(ausentes)
        st.warning(
            f"⚠️ **{', '.join(ausentes)}** {'está' if len(ausentes)==1 else 'estão'} ausente{'s' if len(ausentes)>1 else ''} hoje. "
            f"A demanda será distribuída entre {presentes} colaborador{'es' if presentes>1 else ''}. "
            f"Fique atento à carga de trabalho."
        )


def _secao_registro(usuario_logado: str, eh_master: bool):
    """Formulário de registro de ponto."""
    hoje = hoje_local()

    col_data, col_user = st.columns([1, 2])
    data_sel = col_data.date_input("📅 Data", value=hoje, max_value=hoje, key="pt_data")
    data_str = data_sel.isoformat()

    if eh_master:
        # Quem nao bate ponto sai da lista: lancamento manual aqui vira dado de
        # folha, e nao pode existir batida para quem nao tem relogio. Para
        # incluir alguem, marque "Bate ponto" no cadastro da equipe.
        _fora = _nao_bate_ponto()
        usernames = [u for u in MEMBROS if u not in _fora]
        if not usernames:
            st.warning("Nenhum colaborador marcado como 'bate ponto' no cadastro "
                       "da equipe. Marque em Análise de Metas → Configuração de "
                       "Metas → Equipe.")
            return
        # O seletor escolhe o USERNAME, e não o nome que aparece na tela.
        #
        # `nomes_disp.index(nome_sel)` devolve sempre a PRIMEIRA posição do
        # nome: dois colaboradores chamados "Ana Silva" viram um só, e o ponto
        # de uma seria batido no cartão da outra — sem erro nenhum, e
        # descoberto no fechamento do mês. Homônimo não é hipótese remota numa
        # equipe que cresce; username é único por definição.
        username_sel = col_user.selectbox(
            "👤 Colaborador", usernames, key="pt_user",
            format_func=lambda u: MEMBROS.get(u, u))
        _sem_relogio = [MEMBROS[u] for u in MEMBROS if u in _fora]
        if _sem_relogio:
            col_user.caption("Fora da lista (não batem ponto): "
                             + ", ".join(_sem_relogio))
    else:
        # Login do app -> username Trello, pela equipe cadastrada na planilha.
        username_sel = _pc.username_do_login(usuario_logado)
        nome_sel = MEMBROS.get(username_sel, usuario_logado)
        col_user.info(f"Registrando para: **{nome_sel}**")

    # Registros já existentes nesse dia/pessoa
    regs_existentes = {r["tipo"]: r for r in _get_registros(data_str, username_sel)}
    ind_existente   = (calcular_indicadores_dia(list(regs_existentes.values()), username_sel)
                       if regs_existentes else None)

    st.markdown("##### Registrar horário")

    tipo_opts = list(TIPOS_PONTO.keys())
    tipo_labels = [TIPOS_PONTO[t] for t in tipo_opts]

    with st.form("form_ponto", clear_on_submit=True):
        col_tipo, col_hora, col_obs = st.columns([2, 1, 3])
        tipo_label = col_tipo.selectbox("Tipo", tipo_labels, key="pt_tipo")
        tipo_sel = tipo_opts[tipo_labels.index(tipo_label)]

        _h_sel = horario_de(username_sel)
        horario_default = {
            "entrada":        _h_sel["entrada"],
            "saida_almoco":   SAIDA_ALMOCO,
            "volta_almoco":   VOLTA_ALMOCO,
            "fim_expediente": _h_sel["fim"],
            "ausencia":       None,
        }[tipo_sel]

        if tipo_sel != "ausencia":
            hora_val = col_hora.time_input(
                "Horário", value=horario_default or _h_sel["entrada"], key="pt_hora"
            )
            hora_str = hora_val.strftime("%H:%M")
        else:
            hora_str = None
            col_hora.markdown(" ")

        obs = col_obs.text_input("Observação (opcional)", key="pt_obs", placeholder="ex.: problema de transporte")

        salvar = st.form_submit_button("💾 Registrar ponto", use_container_width=True)
        if salvar:
            _ok, _err = _salvar_registro(
                data_str, username_sel, tipo_sel, hora_str, obs, usuario_logado
            )
            if _ok:
                st.success(f"✅ {TIPOS_PONTO[tipo_sel]} registrado para **{nome_sel}** em {data_str}" +
                           (f" às {hora_str}" if hora_str else "") + ".")
                st.rerun()
            else:
                # Nunca confirmar um ponto que não foi gravado.
                st.error(
                    f"❌ NÃO foi possível registrar o ponto de **{nome_sel}**. "
                    f"O registro não está salvo — tente de novo ou avise o administrador.\n\n{_err}"
                )

    # Exibe registros do dia selecionado
    if regs_existentes:
        st.markdown(f"**Registros em {data_str} — {nome_sel}:**")
        for tipo, reg in regs_existentes.items():
            h = reg.get("horario", "—") or "—"
            obs_txt = f"  ·  _{reg['observacao']}_" if reg.get("observacao") else ""
            col_r, col_del = st.columns([5, 1])
            col_r.markdown(f"{TIPOS_PONTO[tipo]}  **{h}**{obs_txt}")
            if eh_master and col_del.button("🗑️", key=f"del_{tipo}_{data_str}_{username_sel}", help="Remover"):
                _ok_del, _err_del = _deletar_registro(data_str, username_sel, tipo)
                if _ok_del:
                    st.rerun()
                else:
                    st.error(f"❌ Não foi possível remover o registro.\n\n{_err_del}")

        if ind_existente and not ind_existente["ausente"]:
            disp = ind_existente["horas_disponiveis"]
            tol  = ind_existente["tolerancia_min"]
            alm  = ind_existente["duracao_almoco"]
            st.markdown(
                f'<div style="background:var(--ms-metric-bg);border-radius:6px;padding:8px 14px;'
                f'margin-top:6px;font-size:11px;display:flex;gap:24px;">'
                f'<span>⏱️ Disponível: <b>{_fmt_min(disp)}</b></span>'
                f'<span>🍽️ Almoço: <b>{_fmt_min(alm)}</b></span>'
                f'<span>⏰ Tolerância usada: <b>{_fmt_min(tol)}</b></span>'
                f'</div>',
                unsafe_allow_html=True
            )


def _secao_historico_mensal(eh_master: bool, usuario_logado: str):
    """Resumo mensal de ponto por colaborador."""
    agora = _pc.agora_br()
    import filtros as _filtros
    col_a, col_m, col_go, _ = st.columns([1, 2, 1, 2])
    ano_sel = col_a.selectbox("Ano", list(range(agora.year, agora.year - 3, -1)), key="pt_h_ano")
    mes_opts = [_pc.MESES_PT[m] for m in range(1, 13)]
    mes_sel  = col_m.selectbox("Mês", mes_opts, index=agora.month - 1, key="pt_h_mes")
    # Ano e mês são dois campos para uma escolha só. Sem o botão, mudar os dois
    # custava duas leituras da planilha de ponto — e a primeira era de um mês
    # que ninguém pediu.
    _filtros.espaco(col_go)
    _sel_h, _pend_h = _filtros.pesquisar(
        "pt_hist_filtro", {"ano": ano_sel, "mes": mes_sel}, coluna=col_go)
    ano_sel, mes_sel = _sel_h["ano"], _sel_h["mes"]
    mes_num  = mes_opts.index(mes_sel) + 1
    _filtros.aviso_pendente(_pend_h)

    st.caption("Lançamentos manuais (aba *Registrar*)"
               + (" — as batidas do relógio estão em *Relatório RHiD*."
                  if eh_master else "."))

    resumo = calcular_resumo_mes(ano_sel, mes_num)

    if not any(r["dias_trabalhados"] + r["dias_ausentes"] > 0 for r in resumo.values()):
        # Dizer de QUAL fonte o vazio fala.
        #
        # Esta tela le os lancamentos MANUAIS da planilha; o Relatorio RHiD, ao
        # lado, le o relogio. "Nenhum registro de ponto em Agosto" aparecia com
        # 437 horas registradas na aba vizinha, no mesmo mes — quem abrisse
        # concluiria que ninguem bateu ponto.
        st.info(
            f"Nenhum **lançamento manual** em {mes_sel} {ano_sel}. "
            "Esta tela mostra só o que foi registrado à mão na aba *Registrar*"
            + (" — as batidas do relógio ficam em **📊 Relatório RHiD**, na mesma tela."
               if eh_master else ".")
        )
        return

    # Mostra apenas o colaborador logado (se não for master)
    u_logado = _pc.username_do_login(usuario_logado)

    for username, nome in MEMBROS.items():
        if not eh_master and username != u_logado:
            continue
        r = resumo[username]
        if r["dias_trabalhados"] + r["dias_ausentes"] == 0:
            continue

        with st.expander(f"📋 {nome} — {r['dias_trabalhados']} dias trabalhados, {r['dias_ausentes']} ausências", expanded=False):
            total_h = _fmt_min(r["total_horas_disp"])
            media_h = _fmt_min(r["total_horas_disp"] / max(r["dias_trabalhados"], 1))
            tol_t   = _fmt_min(r["total_tolerancia_min"])

            st.markdown(
                f'<div style="display:flex;gap:20px;margin-bottom:10px;flex-wrap:wrap;">'
                f'<span style="font-size:12px;">⏱️ Total disponível: <b>{total_h}</b></span>'
                f'<span style="font-size:12px;">📊 Média/dia: <b>{media_h}</b></span>'
                f'<span style="font-size:12px;">⏰ Tolerâncias: <b>{tol_t}</b></span>'
                f'</div>',
                unsafe_allow_html=True
            )

            if r["detalhes"]:
                linhas = []
                for det in r["detalhes"]:
                    data_fmt = det["data"][8:] + "/" + det["data"][5:7]  # DD/MM
                    if det["ausente"]:
                        linhas.append(f"| {data_fmt} | ⛔ Ausente | — | — | — | — |")
                    else:
                        ent  = det["entrada"].strftime("%H:%M")  if det["entrada"]        else "—"
                        alm  = det["saida_almoco"].strftime("%H:%M") if det["saida_almoco"] else "—"
                        vlt  = det["volta_almoco"].strftime("%H:%M") if det["volta_almoco"] else "—"
                        fim  = det["fim_expediente"].strftime("%H:%M") if det["fim_expediente"] else "—"
                        disp = _fmt_min(det["horas_disponiveis"])
                        linhas.append(f"| {data_fmt} | {ent} | {alm} | {vlt} | {fim} | {disp} |")

                md = "| Data | Entrada | S. Almoço | V. Almoço | Saída | Disponível |\n"
                md += "|---|---|---|---|---|---|\n"
                md += "\n".join(linhas)
                st.markdown(md)


# ── Dados para analise_metas.py ────────────────────────────────────────────────

def _dt_soma(t, minutos):
    """Horario mais N minutos, sem sair do tipo time."""
    from datetime import datetime as _d, timedelta as _td
    return (_d.combine(hoje_local(), t) + _td(minutes=minutos)).time()


def _janelas_do_dia(data, entrada, saida_almoco, volta_almoco, saida, agora=None):
    """[(ini, fim)] do expediente efetivo, em hora local com data.

    Duas janelas quando o almoco esta registrado, uma so quando nao esta.

    O DIA DE HOJE CONTA ATE AGORA, E SO ATE AGORA (dono, 06/11): "a ociosidade
    tem que contar quando ela de fato ocorrer e nao estimar ela". Sem a saida,
    hoje fecha no instante presente — nem no fim do contrato (estimativa do que
    ainda nao aconteceu), nem fora da conta ate a pessoa ir embora (o ocioso da
    manha so apareceria a noite). Saiu para o almoco e nao voltou: so a manha.
    Dia passado sem saida continua fora: ali nao ha "agora" que feche o dia.
    """
    from datetime import datetime as _dt
    def _dt_local(t):
        return _dt.combine(data, t, tzinfo=_pc.FUSO) if t else None
    ini = _dt_local(entrada)
    fim = _dt_local(saida)
    if not ini:
        return []
    sa, va = _dt_local(saida_almoco), _dt_local(volta_almoco)
    if not fim:
        agora = agora or _dt.now(_pc.FUSO)
        if agora.date() != data:
            return []
        if sa and not va:
            return [(ini, min(sa, agora))] if min(sa, agora) > ini else []
        fim = agora
    if fim <= ini:
        return []
    if sa and va and ini < sa < va < fim:
        return [(ini, sa), (va, fim)]
    # Foi embora durante o almoco ou logo na volta dele: so vale a manha. Sem
    # este corte a hora do almoco entrava como expediente e, sem cartao aberto,
    # virava ociosidade — justamente no dia em que a pessoa teve um imprevisto.
    if sa and ini < sa and fim <= (va or sa):
        return [(ini, min(sa, fim))]
    return [(ini, fim)]


# De onde vieram as tolerancias do ultimo dia classificado.
# ── O DETALHE DA TOLERANCIA VIAJA NO RETORNO, E NAO NUM GLOBAL ───────────
#
# Ele morava em `TOLERANCIA_DETALHE`, um dicionario de MODULO: a funcao
# escrevia nele e o laco lia duas linhas depois. O Streamlit atende todos os
# colaboradores no MESMO processo, e entre a escrita e a leitura outra sessao
# podia classificar as batidas de OUTRA pessoa e sobrescrever os dois campos.
#
# A janela e curta, mas o que ela corrompe nao e: sao as tolerancias de
# entrada e de almoco que aparecem no Painel de Metas — numeros que entram na
# conta do bonus. Numero errado ali custa dinheiro de alguem.
#
# E era a MESMA familia de tres outros defeitos do dia 30/09: valor por
# pessoa guardado numa caixa do processo. Valor de retorno se RETORNA; quando
# ele viaja por um global, a questao nao e se vai trocar, e quando.
_TOLERANCIA_ZERADA = {"entrada": 0, "almoco": 0}


def _classificar_batidas(username, entrada, saida_almoco=None, volta_almoco=None):
    """Aplica a regra da casa a um dia.

    Devolve (tolerancias, atraso_entrada, atraso_almoco, minutos_almoco).

    Entrada em tres faixas: os 5 primeiros minutos de atraso nao registram nada,
    os 5 seguintes consomem tolerancia, e passou disso e atraso.

    Volta do almoco em duas: 5 minutos livres sobre a duracao do almoco e, acima
    disso, atraso. Nao ha tolerancia aqui — ela existe so na entrada.

    Guarda em TOLERANCIA_DETALHE de onde vieram as tolerâncias do dia. Sem essa
    separação a tela mostrava "13 tolerâncias" para quem só chegou atrasado
    sete vezes, e não havia como descobrir que as outras seis eram do almoço.
    """
    tol = atr_ent = atr_alm = 0
    detalhe = dict(_TOLERANCIA_ZERADA)
    minutos_almoco = 0.0

    if entrada:
        h = horario_de(username)
        if entrada > limite_tolerancia(username):
            atr_ent = 1
        elif _diff_min(h["entrada"], entrada) > FOLGA_ENTRADA_MIN:
            tol = 1
            detalhe["entrada"] = 1

    excedeu = 0.0
    if saida_almoco and volta_almoco:
        minutos_almoco = _diff_min(saida_almoco, volta_almoco)
        excedeu = minutos_almoco - ALMOCO_MINUTOS
    elif volta_almoco and volta_almoco > VOLTA_ALMOCO:
        # Sem a saída registrada, só resta comparar com o horário de referência.
        excedeu = _diff_min(VOLTA_ALMOCO, volta_almoco)
    if excedeu > FOLGA_ALMOCO_MIN:
        atr_alm = 1

    return tol, atr_ent, atr_alm, minutos_almoco, detalhe


def pendencia_do_dia(reg, hoje_iso, dia_util):
    """O que falta resolver num dia JÁ FECHADO. None quando nada. Pura.

    Dono, 24/10: o painel do colaborador avisa marcação dos dias anteriores
    sem registro, e dia sem registro que pede abono (atestado ou outro
    motivo). Duas portas, e só elas:

      "sem_batida"  dia útil sem batida nenhuma e sem minuto abonado.
      "incompleta"  número ÍMPAR de batidas: uma entrada sem saída.

    Duas batidas NÃO é pendência: é o "dia direto", que o resto do Studio
    já lê como entrada e saída (`batidas.janelas_do_dia`). Chamar isso de
    falta seria alarme falso todo dia de quem não sai para almoçar — e
    alarme falso ensina a ignorar o aviso.
    """
    _d = reg.get("data")
    _iso = (_d.isoformat() if hasattr(_d, "isoformat") else str(_d or ""))[:10]
    if not _iso or _iso >= hoje_iso or not dia_util:
        return None
    _n = len(reg.get("batidas") or [])
    if _n == 0:
        if float(reg.get("minutos_abonados") or 0) > 0:
            return None
        return {"data": _iso, "tipo": "sem_batida", "batidas": []}
    if _n % 2 == 1:
        return {"data": _iso, "tipo": "incompleta",
                "batidas": [str(b) for b in reg.get("batidas") or []]}
    return None


# A jornada que a meta de horas cobra por dia útil (`analise_metas.
# horas_devidas_min`, padrão 480). Dia de atestado aprovado fecha nela.
JORNADA_ATESTADO_MIN = 480.0


@st.cache_data(ttl=300)   # 5 min — o painel precisa acompanhar o dia
def _pontualidade_rhid(ano: int, mes: int):
    """Pontualidade a partir do relógio de ponto físico (RHiD), no mês.

    A equipe bate ponto SOMENTE no relógio — nunca pelo Studio. Esta é a fonte
    real; a planilha só entra como reserva.

    Devolve ({username: resumo}, diagnostico). O diagnóstico nunca fica vazio:
    quando não há dado, ele diz por quê. A conta é a de
    `_pontualidade_rhid_intervalo`, do dia 1 ao fim do mês (ou até hoje).
    """
    ini = date(ano, mes, 1)
    prox = date(ano + (1 if mes == 12 else 0), 1 if mes == 12 else mes + 1, 1)
    return _pontualidade_rhid_intervalo(ini, min(prox - timedelta(days=1), hoje_local()))


@st.cache_data(ttl=300)
def _pontualidade_rhid_intervalo(ini, fim):
    """A mesma apuração, num intervalo de datas qualquer.

    Existe para a FOLHA (dono, 30/10): o salário cai no dia 30 e o ponto é
    apurado do dia 30 do mês anterior ao 29 — não do dia 1 ao 31. As metas
    continuam no mês (`_pontualidade_rhid`), e as duas passam por AQUI: uma
    conta só para "quanto esta pessoa trabalhou neste dia".

    Cada pessoa traz também `dias`: um registro por dia lido, com as batidas,
    os minutos trabalhados e abonados, se é dia útil, se já fechou e a
    pendência do dia — é o que o holerite mostra linha a linha.
    """
    diag = {"fonte": "RHiD", "erro": None, "pessoas": 0, "mapeadas": 0,
            "dias_com_batida": 0, "chaves_exemplo": [],
            "campos_com_hora": [], "data_amostra": "",
            "todos_os_campos": []}

    persons = _rhid.get_persons()
    if not persons:
        diag["erro"] = ("Não consegui listar os colaboradores na RHiD "
                        "(login ou endpoint de pessoas).")
        return {}, diag
    diag["pessoas"] = len(persons)

    if fim < ini:
        diag["erro"] = "Mês ainda não começou."
        return {}, diag

    # Atestado aprovado no Studio (dono, 30/11). Lido UMA vez por apuração,
    # fora do laço de pessoas e de dias. Falha não abona nada.
    try:
        import abonos as _ab_rp
        _lista_ab_rp = _ab_rp.carregar()
    except Exception:
        _ab_rp, _lista_ab_rp = None, []

    resultado = {}
    for p in persons:
        nome_p = (p.get("name") or p.get("nome") or p.get("nomeCompleto")
                  or p.get("fullName") or p.get("personName") or "")
        id_p = p.get("id") or p.get("idPerson") or p.get("personId") or p.get("codigo")
        u = _rhid_nome_para_trello(nome_p) if nome_p else None
        if not u or u not in MEMBROS or not id_p:
            continue
        diag["mapeadas"] += 1

        regs, d = _rhid.get_registros_diarios(ini.isoformat(), fim.isoformat(), int(id_p))
        if d.get("erro") and not diag["erro"]:
            diag["erro"] = d["erro"]
        if d.get("chaves_exemplo") and not diag["chaves_exemplo"]:
            diag["chaves_exemplo"] = d["chaves_exemplo"]
        if d.get("campos_com_hora") and not diag.get("campos_com_hora"):
            diag["campos_com_hora"] = d["campos_com_hora"]
            diag["data_amostra"] = d.get("data_amostra", "")
        if d.get("todos_os_campos") and not diag.get("todos_os_campos"):
            diag["todos_os_campos"] = d["todos_os_campos"]
        # De qual campo as batidas sairam. Se a RHiD trocar o nome da lista, a
        # tela diz qual campo foi usado em vez de voltar a zero em silencio.
        if not diag.get("campo_batidas"):
            diag["campo_batidas"] = _rhid.ULTIMA_ORIGEM_BATIDAS.get("campo", "")
        # Idem para o abono: se a RHiD trocar o nome do campo, a tela diz qual
        # foi lido em vez de a hora abonada voltar a pesar em silencio.
        if not diag.get("campo_abono"):
            diag["campo_abono"] = _rhid.ULTIMA_ORIGEM_ABONO.get("campo", "")

        acc = {"tolerancias": 0, "tol_entrada": 0, "tol_almoco": 0,
               "atrasos": 0, "atrasos_entrada": 0,
               "atrasos_almoco": 0, "dias_trabalhados": 0, "ocorrencias": [],
               "minutos_trabalhados": 0.0,
               # Expediente EFETIVO de cada dia, do relogio de ponto. E sobre
               # estas janelas que a ociosidade e medida — sem elas so da para
               # subtrair totais, e a folga de 10 e a de 5 minutos precisam
               # saber QUANDO cada buraco aconteceu.
               "janelas": [],
               # Minutos abonados por dia, da RHiD. So a ociosidade os usa.
               "abono_min": {},
               # Saldo do banco no fim do mes e quanto os atrasos pesaram nele.
               # O desconto quem faz e a RHiD; aqui so se le, para nao existirem
               # duas contas da mesma coisa dando numeros diferentes.
               "banco_min": 0.0, "minutos_atraso": 0.0,
               # O ABONO DE TODO DIA, inclusive o de atestado (dia sem
               # batida): a meta de horas conta abono e atestado como
               # trabalhados (dono, 06/10). `abono_min` acima só vê os dias
               # com batida — é o que a ociosidade precisa.
               "abono_total_min": 0.0,
               # SÓ OS DIAS JÁ FECHADOS (dono, 13/10: "não pode considerar um
               # dia fechado antes dele mesmo fechar"). A meta de horas cobra
               # até ontem (`analise_metas.horas_devidas_min`); com as horas
               # de hoje no feito e não no devido, o percentual subia durante
               # o dia. `minutos_trabalhados` segue com hoje: a ociosidade
               # mede o dia em andamento.
               "min_trab_fechado": 0.0, "abono_fechado_min": 0.0,
               # O PONTO PENDENTE (dono, 24/10): dias fechados com batida
               # faltando, ou sem batida e sem abono (`pendencia_do_dia`).
               "pendencias": [],
               # Um registro por dia (30/10): o holerite mostra dia a dia.
               "dias": []}
        # Saldo do banco: o ULTIMO dia que trouxer o valor, porque o campo da
        # RHiD ja e acumulado — somar os dias contaria tudo de novo.
        for reg in reversed(regs):
            if reg.get("saldo_banco"):
                acc["banco_min"] = float(reg["saldo_banco"])
                break

        _hoje_iso = hoje_local().isoformat()
        for reg in regs:
            _d_reg = reg.get("data")
            _d_reg = (_d_reg.isoformat() if hasattr(_d_reg, "isoformat")
                      else str(_d_reg or ""))[:10]
            _fechado = bool(_d_reg) and _d_reg < _hoje_iso
            # DIA DE ATESTADO APROVADO = DIA ABONADO (dono, 30/11: «se foi
            # abonado não deve ter horas [cobradas], senão sempre ficarão
            # negativos»). A RHiD recebe o atestado e não abona as horas.
            # Entra AQUI, como abono da RHiD, porque daqui saem os quatro
            # leitores: meta de horas, holerite, pendência e ociosidade. O dia
            # fecha a jornada (o que faltou vira abono, sem somar duas vezes
            # com batida lançada) e sai da ociosidade inteiro.
            # SÓ DIA ÚTIL (01/01/2027): o período de atestado ou o recesso que
            # atravessa o sábado, o domingo ou o feriado não abona esse dia —
            # lá não há jornada devida, e as 8h entrariam como CRÉDITO no banco.
            _util_ab = bool(_d_reg) and _pc.eh_dia_util(date.fromisoformat(_d_reg))
            if (_util_ab and _ab_rp is not None
                    and _ab_rp.dia_abonado(date.fromisoformat(_d_reg), u, _lista_ab_rp)):
                _trab_at = (0.0 if (reg.get("faltou") or not reg.get("batidas"))
                            else float(reg.get("minutos_trabalhados") or 0))
                reg = {**reg, "atestado": True,
                       "minutos_abonados": max(float(reg.get("minutos_abonados") or 0),
                                               JORNADA_ATESTADO_MIN - _trab_at)}
            # DIA COLETIVO = DIA ABONADO (Triagem, 01/01/2027). O recesso, a
            # emenda e as férias coletivas aprovadas no Studio entram AQUI, no
            # mesmo ponto do atestado, e não só no domingo da folha: sem isto
            # 28 e 29/12 de quem não bateu ponto viravam falta, pendência e
            # R$ 285,71 de desconto. Quanto abona: `abonos.COLETIVO_NA_FOLHA`.
            elif (_util_ab and _ab_rp is not None
                    and _ab_rp.dia_coletivo(date.fromisoformat(_d_reg), _lista_ab_rp)):
                _trab_co = (0.0 if (reg.get("faltou") or not reg.get("batidas"))
                            else float(reg.get("minutos_trabalhados") or 0))
                reg = {**reg, "coletivo": True,
                       "minutos_abonados": max(float(reg.get("minutos_abonados") or 0),
                                               _ab_rp.abono_coletivo_min(
                                                   _trab_co, JORNADA_ATESTADO_MIN))}
            # FERIADO NÃO GERA HORA (dono, 04/12): a RHiD não tem o 20/11, e o
            # ponto foi lançado 09–18 à mão para o dia não virar falta. O
            # devido já pula o feriado; sem pular o feito também, as 8h viravam
            # crédito — no banco (folha) e na meta de horas (a Myrella «bateu»
            # 100% com uma falta). Aqui, a fonte: todo leitor concorda.
            _fer = bool(_d_reg) and bool(_pc.nome_do_feriado(date.fromisoformat(_d_reg)))
            if _fer:
                reg = {**reg, "minutos_trabalhados": 0.0, "minutos_abonados": 0.0,
                       "feriado": True}
            acc["abono_total_min"] += float(reg.get("minutos_abonados") or 0)
            if _fechado:
                acc["abono_fechado_min"] += float(reg.get("minutos_abonados") or 0)
            # O RECESSO (dono, 30/12): periodo coletivo aprovado sai do
            # calendario como feriado — dia sem batida no recesso NAO e ponto
            # pendente, nem falta para a meta. A FOLHA segura o recesso ate o
            # dono decidir como ele se paga (Triagem, 30/12): para ela o dia
            # guarda o calendario e a pendencia de antes (`dia_util`,
            # `pendencia`), e `recesso` diz que o dia era de recesso.
            _util_cal = bool(_d_reg) and _pc.eh_dia_util(
                date.fromisoformat(_d_reg), conta_recesso=False)
            _recesso = _util_cal and not _pc.eh_dia_util(date.fromisoformat(_d_reg))
            _util = _util_cal and not _recesso
            _pend = pendencia_do_dia(reg, _hoje_iso, _util)
            if _pend:
                acc["pendencias"].append(_pend)
            _pend_folha = (pendencia_do_dia(reg, _hoje_iso, _util_cal)
                           if _recesso else _pend)
            if _d_reg:
                _sem = reg["faltou"] or not reg["batidas"]
                acc["dias"].append({
                    "data": _d_reg, "dia_util": _util_cal, "recesso": _recesso,
                    "fechado": _fechado,
                    "batidas": [str(b) for b in reg.get("batidas") or []],
                    "min_trab": 0.0 if _sem else float(reg.get("minutos_trabalhados") or 0),
                    "min_abono": float(reg.get("minutos_abonados") or 0),
                    "entrada": reg.get("entrada"), "saida_almoco": reg.get("saida_almoco"),
                    "volta_almoco": reg.get("volta_almoco"), "saida": reg.get("saida"),
                    "saldo_banco": reg.get("saldo_banco"),
                    # A marca de falta da RHiD («Dia Falta» = 1). A folha
                    # conta a falta por ela também (04/12): o dia de falta
                    # pode vir com texto no lugar da batida.
                    "faltou": bool(reg.get("faltou")),
                    # Dia em que o escritório parou (recesso): não é falta de
                    # ninguém, nem com a marca «Dia Falta» da RHiD.
                    "coletivo": bool(reg.get("coletivo")),
                    "pendencia": (_pend_folha or {}).get("tipo", "")})
            if reg["faltou"] or not reg["batidas"] or _fer:
                continue
            diag["dias_com_batida"] += 1
            acc["dias_trabalhados"] += 1
            acc["minutos_trabalhados"] += reg["minutos_trabalhados"]
            if _fechado:
                acc["min_trab_fechado"] += reg["minutos_trabalhados"]
            entrada = _parse_horario(reg.get("entrada"))
            saida_a = _parse_horario(reg.get("saida_almoco"))
            volta   = _parse_horario(reg.get("volta_almoco"))
            if not entrada and not volta:
                continue
            tol, atr_ent, atr_alm, min_almoco, _det_tol = _classificar_batidas(
                u, entrada, saida_a, volta)
            acc["tolerancias"]     += tol
            acc["tol_entrada"]     += _det_tol["entrada"]
            acc["tol_almoco"]      += _det_tol["almoco"]
            acc["atrasos_entrada"] += atr_ent
            acc["atrasos_almoco"]  += atr_alm
            acc["atrasos"]         += atr_ent + atr_alm

            saida_d = _parse_horario(reg.get("saida"))
            # Feriado e dia de atestado NÃO entram na ociosidade (30/11: a
            # Beatriz levou trechos ociosos em 20/11 e em 24-26/11). Batida
            # lançada no ajuste não é expediente. O relógio do cartão já
            # pulava feriado (`placar_core.py:1681`); esta conta não pulava.
            if reg["data"] and _util and not reg.get("atestado"):
                acc["janelas"].append(
                    (reg["data"], _janelas_do_dia(reg["data"], entrada, saida_a,
                                                  volta, saida_d)))
                _abo = float(reg.get("minutos_abonados") or 0)
                if _abo > 0:
                    acc["abono_min"][reg["data"]] = _abo

            # Cada ocorrencia guarda o dia, a hora batida, QUAL evento a gerou e
            # quantos minutos passaram do horario. E o que a equipe precisa para
            # conferir um numero contra o proprio ponto.
            data_txt = reg["data"].strftime("%d/%m") if reg["data"] else "—"
            _esperado = horario_de(u)["entrada"]
            if tol and entrada:
                acc["ocorrencias"].append({
                    "data": data_txt, "tipo": "tolerancia",
                    "evento": "Entrada", "horario": entrada.strftime("%H:%M"),
                    "esperado": _esperado.strftime("%H:%M"),
                    "minutos": _diff_min(_esperado, entrada)})
            if atr_ent and entrada:
                acc["ocorrencias"].append({
                    "data": data_txt, "tipo": "atraso_entrada",
                    "evento": "Entrada", "horario": entrada.strftime("%H:%M"),
                    "esperado": _esperado.strftime("%H:%M"),
                    "minutos": _diff_min(_esperado, entrada)})
            if atr_alm:
                _prev = (_dt_soma(saida_a, ALMOCO_MINUTOS) if saida_a
                         else VOLTA_ALMOCO)
                acc["ocorrencias"].append({
                    "data": data_txt, "tipo": "atraso_almoco",
                    "evento": "Volta do almoço",
                    "horario": volta.strftime("%H:%M") if volta else "—",
                    "esperado": _prev.strftime("%H:%M"),
                    "minutos": max(min_almoco - ALMOCO_MINUTOS, 0),
                })
        # Minutos de atraso do mes: ja estavam em cada ocorrencia, so nunca
        # tinham sido somados. E o numero que diz o TAMANHO do atraso — chegar
        # 6 min tarde e chegar 40 min tarde contavam igual ate aqui.
        acc["minutos_atraso"] = sum(
            float(o.get("minutos", 0) or 0) for o in acc["ocorrencias"]
            if o.get("tipo", "").startswith("atraso"))
        resultado[u] = acc

    if diag["mapeadas"] == 0 and not diag["erro"]:
        diag["erro"] = ("Nenhum colaborador da RHiD casou com os nomes do Trello "
                        "(confira _RHID_TRELLO_MAP).")
    return resultado, diag


def limpar_cache_ponto():
    """Descarta o cache de ponto para a próxima leitura vir do zero."""
    for f in (_pontualidade_rhid, _pontualidade_rhid_intervalo, _carregar_ponto_todos):
        try:
            f.clear()
        except Exception:
            pass


def get_ponto_do_periodo(ini, fim):
    """({username: resumo com `dias`}, diagnóstico) de ini a fim (datas),
    limitado a hoje. É a leitura da FOLHA (30→29); a das metas é o mês."""
    return _pontualidade_rhid_intervalo(ini, min(fim, hoje_local()))


def get_pontualidade_mes(ano: int, mes: int, com_diagnostico: bool = False):
    """Contagem de tolerâncias e atrasos do mês, por colaborador.

    Regra da casa: entrada até 09h05 não registra nada, de 09h05 a 09h10 é
    tolerância e depois disso é atraso. Na volta do almoço são 5 minutos livres
    e, passando disso, atraso — sem tolerância; volta
    do almoço atrasada é atraso mesmo que por um minuto. Entrada e volta são
    ocorrências separadas.

    Retorna {username: {"tolerancias": int, "atrasos": int, "atrasos_entrada": int,
                        "atrasos_almoco": int, "dias_trabalhados": int,
                        "ocorrencias": [ {data, tipo, horario, minutos} ]}}
    """
    try:
        via_rhid, diag = _pontualidade_rhid(ano, mes)
    except Exception as e:
        via_rhid, diag = {}, {"fonte": "RHiD", "erro": str(e)[:200],
                              "pessoas": 0, "mapeadas": 0,
                              "dias_com_batida": 0, "chaves_exemplo": [],
                              "campos_com_hora": [], "data_amostra": "",
            "todos_os_campos": []}
    if any(v["dias_trabalhados"] > 0 for v in via_rhid.values()):
        completo = {u: via_rhid.get(u, {
            "tolerancias": 0, "atrasos": 0, "atrasos_entrada": 0,
            "atrasos_almoco": 0, "dias_trabalhados": 0, "ocorrencias": [],
            "minutos_trabalhados": 0.0, "banco_min": 0.0, "minutos_atraso": 0.0,
            "abono_total_min": 0.0,
            "min_trab_fechado": 0.0, "abono_fechado_min": 0.0,
        }) for u in MEMBROS}
        return (completo, diag) if com_diagnostico else completo

    # Reserva: registros feitos dentro do Studio. Hoje ninguém usa, mas se
    # alguém usar, o dado não se perde.
    resumo = calcular_resumo_mes(ano, mes)
    diag["fonte"] = "planilha (RHiD sem dado)"
    resultado = {}
    for u in MEMBROS:
        ocorrencias = []
        for det in resumo[u]["detalhes"]:
            if det.get("tolerancia_entrada"):
                ocorrencias.append({
                    "data": det["data"], "tipo": "tolerancia",
                    "horario": det["entrada"].strftime("%H:%M") if det["entrada"] else "—",
                    "minutos": det["min_atraso_entrada"],
                })
            if det.get("atraso_entrada"):
                ocorrencias.append({
                    "data": det["data"], "tipo": "atraso_entrada",
                    "horario": det["entrada"].strftime("%H:%M") if det["entrada"] else "—",
                    "minutos": det["min_atraso_entrada"],
                })
            if det.get("atraso_almoco"):
                ocorrencias.append({
                    "data": det["data"], "tipo": "atraso_almoco",
                    "horario": det["volta_almoco"].strftime("%H:%M") if det["volta_almoco"] else "—",
                    "minutos": det["min_atraso_almoco"],
                })
        resultado[u] = {
            "tolerancias":      resumo[u]["qtd_tolerancias"],
            "atrasos":          resumo[u]["qtd_atrasos"],
            "atrasos_entrada":  resumo[u]["atrasos_entrada"],
            "atrasos_almoco":   resumo[u]["atrasos_almoco"],
            "dias_trabalhados": resumo[u]["dias_trabalhados"],
            "ocorrencias":      ocorrencias,
        }
    return (resultado, diag) if com_diagnostico else resultado


def get_ociosidade_mes(ano: int, mes: int, tempo_cards_por_user: dict,
                       intervalos_por_user: dict = None) -> dict:
    """
    Calcula ociosidade por colaborador no mês.

    intervalos_por_user: {username: [(ini, fim)]} — trechos com cartão
      EM ANDAMENTO daquela pessoa, em hora local. Quando vem, a ociosidade é
      medida DIA A DIA sobre a linha do tempo: cada buraco entre o expediente e
      os cartões vira ocioso, descontada a folga de 10 minutos no começo do dia
      e de 5 minutos entre um cartão e o seguinte.

    tempo_cards_por_user: {username: minutos_em_cards} — reserva para quando
      não há linha do tempo (o mês inteiro cai numa subtração de totais, sem as
      folgas). É como funcionava antes.

    Retorna {username: {"horas_disp_min": float, "tempo_cards_min": float,
                        "ociosidade_min": float, "pct_ocioso": float}}
    """
    resumo = calcular_resumo_mes(ano, mes)

    # Horas disponíveis vêm do relógio físico quando ele responde — é lá que a
    # equipe bate ponto. A planilha só entra se a RHiD não trouxer nada.
    try:
        via_rhid, _ = _pontualidade_rhid(ano, mes)
    except Exception:
        via_rhid = {}

    intervalos_por_user = intervalos_por_user or {}
    # A FOLGA DO DIA vem da configuracao do mes e se le UMA VEZ. Dentro do laco
    # (dia x pessoa) seria uma ida a planilha no meio da conta — e e a mesma
    # resposta para o mes inteiro.
    _folga_dia = _pc.folga_ocio_dia(ano, mes)
    resultado = {}
    for u in MEMBROS:
        hd = (via_rhid.get(u, {}).get("minutos_trabalhados", 0.0)
              or resumo[u]["total_horas_disp"])       # minutos disponíveis
        tc   = tempo_cards_por_user.get(u, 0)         # minutos em cards (Trello)

        _janelas_mes = (via_rhid.get(u, {}) or {}).get("janelas") or []
        _abono_mes = (via_rhid.get(u, {}) or {}).get("abono_min") or {}
        if _janelas_mes and u in intervalos_por_user:
            ativos = intervalos_por_user.get(u) or []
            # `ocio_x`: a mesma conta na regua MAXX, com o balde dela
            # (`placar_core.balde_maxx`: a metade, desde 2027).
            ocio, ocio_x, hd_reais = 0.0, 0.0, 0.0
            # Os buracos, dia a dia, guardados em vez de descartados.
            #
            # `ociosidade_do_dia` sempre devolveu o detalhe de CADA trecho
            # ocioso — hora de início, de fim e quanto contou — e o Studio
            # jogava fora, mostrando só o total. Quem levava 42% não tinha como
            # saber de onde veio, e a única resposta possível era "o sistema
            # disse". Número que não se consegue auditar não se defende, e a
            # equipe estava certa em questionar.
            buracos = []
            for _data, _jans in _janelas_mes:
                if not _jans:
                    continue
                # Dia que a RHiD abonou INTEIRO sai da conta inteiro — da
                # lista de trechos também. Antes o abono só saía do total, e a
                # lista seguia mostrando o dia como ocioso (30/11).
                if float(_abono_mes.get(_data, 0) or 0) >= (
                        sum((f - i).total_seconds() / 60 for i, f in _jans) - 0.5):
                    continue
                # Hora abonada sai dos dois lados: do buraco e do denominador.
                # Sem isto, uma manha sem internet aparecia como ociosidade da
                # pessoa -- ela estava no lugar, sem ter como trabalhar.
                # `u` entra na conta: alem da parada do escritorio, sai
                # daqui o abatimento que o gestor aprovou para essa pessoa --
                # o trabalho que ela fez sem cartao aberto ou sem etiqueta.
                # Conjunto estreito: so o abono de OCIOSIDADE tira tempo
                # daqui. O de prazo trava o relogio do cartao sem dizer que a
                # pessoa estava produzindo.
                import abonos as _abm_set
                _ab = _pc.abonos_do_dia(_data, username=u,
                                        assuntos=_abm_set.DESCONTA_OCIOSIDADE)
                if _ab:
                    import abonos as _abm
                    _jans = _abm.descontar(_jans, _ab)
                    if not _jans:
                        continue
                # As tolerancias de 10 e 5 min valem ate 31/12/2026; desde
                # 2027 elas gastam do balde (`placar_core.gracas_do_dia`).
                _o, _det = _pc.ociosidade_do_dia(_jans, ativos,
                                                 *_pc.gracas_do_dia(_data))
                for _b in _det:
                    buracos.append({
                        "data": _data,
                        "ini": _b["ini"].strftime("%H:%M"),
                        "fim": _b["fim"].strftime("%H:%M"),
                        "minutos": round(_b["minutos"], 1),
                        "folga": _b["folga"],
                    })
                _bruto_dia = sum((f - i).total_seconds() / 60 for i, f in _jans)
                # A hora pessoal do dia sai dos DOIS lados: do tempo ocioso e do
                # tempo cobrado. Das 8h no relogio, 7h sao de atividade.
                ocio += max(_o - _folga_dia, 0.0)
                ocio_x += max(_o - _pc.balde_maxx(_folga_dia, _data), 0.0)
                hd_reais += max(_bruto_dia - _folga_dia, 0.0)
                # Hora abonada na RHiD sai daqui tambem, e SO daqui.
                #
                # Quem abona uma hora esta dizendo que a pessoa nao devia essa
                # hora — cobrar dela como ociosidade e desfazer o abono pelas
                # costas de quem o concedeu. E o abono da RHiD e um TOTAL do
                # dia, sem hora de inicio: por isso sai do total do dia, e nao
                # de um trecho da linha do tempo.
                #
                # Sai dos dois lados, como a pausa pessoal: do tempo ocioso e
                # do denominador. Tirar so do numerador faria o percentual cair
                # duas vezes pela mesma hora.
                _abo_dia = float(_abono_mes.get(_data, 0) or 0)
                if _abo_dia > 0:
                    _abo_dia = min(_abo_dia, _bruto_dia)
                    ocio = max(ocio - _abo_dia, 0.0)
                    ocio_x = max(ocio_x - _abo_dia, 0.0)
                    hd_reais = max(hd_reais - _abo_dia, 0.0)
            if hd_reais > 0:
                hd = hd_reais
        else:
            buracos = []
            # Sem linha do tempo: subtracao de totais, como era antes — mas ja
            # descontando a hora pessoal de cada dia trabalhado.
            _dias = (via_rhid.get(u, {}).get("dias_trabalhados")
                     or resumo[u]["dias_trabalhados"] or 0)
            hd = max(hd - _folga_dia * _dias, 0)
            # A hora abonada sai daqui tambem. Este e o caminho de reserva, e
            # ele existe para o mes que nao tem linha do tempo do Trello — se o
            # abono so valesse no caminho principal, a mesma hora seria perdoada
            # numa tela e cobrada na outra.
            hd = max(hd - sum(float(v or 0) for v in _abono_mes.values()), 0)
            ocio = max(hd - tc, 0)
            # Sem linha do tempo nao ha dia a dia para medir o balde da
            # MAXX: a regua e a mesma subtracao de totais.
            ocio_x = ocio
        pct  = (ocio / hd * 100) if hd > 0 else 0
        resultado[u] = {
            "horas_disp_min": hd,
            "tempo_cards_min": tc,
            "ociosidade_min": ocio,
            # A ociosidade na regua MAXX (balde proprio, 2027). Antes de
            # 2027 o balde e o mesmo, e este numero e igual ao de cima.
            "ociosidade_maxx_min": ocio_x,
            # Do maior para o menor: quem abre quer ver primeiro o dia que
            # pesou, não o de três minutos. TODOS, sem teto: a linha do tempo
            # individual desenha cada um (27/10), e o expander dizia "60
            # trechos" quando havia mais — rótulo que prometia menos do que
            # existia.
            "buracos": sorted(buracos, key=lambda b: -b["minutos"]),
            "pct_ocioso": pct,
            "dias_trabalhados": (via_rhid.get(u, {}).get("dias_trabalhados")
                                 or resumo[u]["dias_trabalhados"]),
            "dias_ausentes": resumo[u]["dias_ausentes"],
            "total_tolerancia_min": resumo[u]["total_tolerancia_min"],
            "qtd_tolerancias": (via_rhid.get(u, {}).get("tolerancias")
                                or resumo[u]["qtd_tolerancias"]),
            "qtd_atrasos":     (via_rhid.get(u, {}).get("atrasos")
                                or resumo[u]["qtd_atrasos"]),
            # Saldo do banco e o peso dos atrasos em minutos, para a meta poder
            # mostrar os dois lado a lado. Quem desconta o atraso do banco e a
            # RHiD; o Studio le o saldo dela e nao refaz a conta.
            "banco_min":       float(via_rhid.get(u, {}).get("banco_min", 0.0) or 0.0),
            "minutos_atraso":  float(via_rhid.get(u, {}).get("minutos_atraso", 0.0) or 0.0),
        }
    # O perdao de um mes, quando houve, entra AQUI e em nenhum outro lugar.
    #
    # Esta funcao e a fonte das tres telas que mostram ociosidade. Aplicar em
    # cada uma daria tres respostas para a mesma pergunta, e elas passariam a
    # discordar na primeira mudanca — a questao seria so quando.
    #
    # Falha nao perdoa nada: sem a aba, vale o medido, que e o padrao certo.
    try:
        import ociosidade_ajuste as _oaj
        resultado = _oaj.aplicar(resultado, ano, mes, _oaj.carregar())
    except Exception:
        pass
    return resultado


# ── Relatório RHiD (só para masters) ──────────────────────────────────────────

# Mapeamento nome RHiD → username Trello (ajuste conforme nomes cadastrados na RHiD)
_RHID_TRELLO_MAP = {
    "myrella":      "myrelladesouza",
    "beatriz":      "beatriz51",
    "gabriel":      "gabriel_borges",
    "martinsousa":  "martinsousa",
    "martin":       "martinsousa",
}

# Horas esperadas por dia (em minutos)
_JORNADA_MINUTOS = 8 * 60  # 480 min = 8h


def _rhid_nome_para_trello(nome: str) -> Optional[str]:
    """Nome da RHiD -> username do Trello.

    A equipe cadastrada na planilha manda; o mapa do codigo fica de reserva.
    Sem isso, cada contratacao exigia alterar codigo para o ponto da pessoa ser
    reconhecido.
    """
    if not nome:
        return None
    chave = nome.lower().split()[0]
    return _pc.MAPA_RHID.get(chave) or _RHID_TRELLO_MAP.get(chave)


def _cor_atraso(min_atraso: float) -> str:
    if min_atraso <= 0:
        return "#1BAF7A"   # verde — no horário
    if min_atraso <= 15:
        return "#EDA100"   # amarelo — tolerável
    return "#E34948"       # vermelho — atraso relevante


def _cor_banco(saldo_min: float) -> str:
    if saldo_min >= 0:
        return "#1BAF7A"
    if saldo_min >= -60:
        return "#EDA100"
    return "#E34948"


def _secao_relatorio_rhid():
    """
    Relatório de ponto via RHiD API — exclusivo para masters.
    Mostra: atrasos, desempenho, banco de horas e ociosidade por colaborador.
    """
    # ── Seletor de período ────────────────────────────────────────────────────
    hoje = hoje_local()
    col_ini, col_fim, col_btn = st.columns([1, 1, 1])
    data_ini = col_ini.date_input(
        "De", value=hoje.replace(day=1), max_value=hoje, key="rhid_ini"
    )
    data_fim = col_fim.date_input(
        "Até", value=hoje, min_value=data_ini, max_value=hoje, key="rhid_fim"
    )

    # Limite da API: máximo 90 dias
    if (data_fim - data_ini).days > 90:
        st.error("⚠️ O intervalo máximo permitido pela API RHiD é 90 dias.")
        return

    import filtros as _filtros_rh
    # A consulta a RHiD e a mais cara desta tela. Mudar "De" e depois "Ate"
    # disparava duas — e a do meio era de um intervalo que ninguem pediu, com o
    # "Ate" ainda no valor antigo.
    _filtros_rh.espaco(col_btn)
    _sel_rh, _pend_rh = _filtros_rh.pesquisar(
        "rhid_filtro", {"ini": data_ini, "fim": data_fim},
        rotulo="🔍 Pesquisar", coluna=col_btn)
    data_ini, data_fim = _sel_rh["ini"], _sel_rh["fim"]
    _filtros_rh.aviso_pendente(_pend_rh)

    # "Atualizar" e outra coisa: mesmo periodo, dados relidos. Fica separado
    # para nao virar o mesmo botao de duas funcoes.
    atualizar = st.button("🔄 Atualizar dados deste período", key="rhid_atualizar")

    # Limpa caches ao atualizar (ou na primeira carga, se persons ainda não estiver em cache válido)
    if atualizar:
        _rhid.get_persons.clear()
        _rhid.invalidar_token()

    str_ini = data_ini.isoformat()
    str_fim = data_fim.isoformat()

    # ── Carrega colaboradores ─────────────────────────────────────────────────
    with st.spinner("Conectando à RHiD…"):
        token = _rhid.get_token()

    if not token:
        erro = st.session_state.get("rhid_login_error", "Erro desconhecido")
        st.error(f"❌ Não foi possível autenticar na RHiD: **{erro}**")
        st.caption("Verifique se `[rhid]` está configurado nos secrets do Railway.")
        if st.button("🔁 Tentar novamente", key="rhid_retry"):
            _rhid.invalidar_token()
            _rhid.get_persons.clear()
            st.rerun()
        return

    persons = _rhid.get_persons()
    if not persons:
        st.warning("Nenhum colaborador encontrado na RHiD.")
        if st.button("🔁 Recarregar colaboradores", key="rhid_reload_persons"):
            _rhid.get_persons.clear()
            st.rerun()
        return

    # Filtra apenas colaboradores ativos
    persons_ativos = [p for p in persons if str(p.get("status", "1")) != "0"]

    st.caption(
        f"✅ Conectado à RHiD · {len(persons_ativos)} colaborador(es) · "
        f"Período: {data_ini.strftime('%d/%m')} a {data_fim.strftime('%d/%m/%Y')}"
    )

    # Esta tela lista quem existe na RHiD; a aba "Status Hoje" lista a equipe
    # cadastrada no Studio. Sao fontes diferentes, e quando divergem a diferenca
    # aparecia como colaborador sumido, sem explicacao nenhuma. Agora a
    # divergencia e dita em voz alta.
    _users_na_rhid = set()
    for _p in persons_ativos:
        _n = (_p.get("name") or _p.get("nome") or _p.get("nomeCompleto")
              or _p.get("fullName") or _p.get("personName") or "")
        _u = _rhid_nome_para_trello(_n) if _n else None
        if _u:
            _users_na_rhid.add(_u)
    _fora_relogio = _nao_bate_ponto()
    # Quem esta marcado como "nao bate ponto" nao e uma divergencia a resolver:
    # e o esperado. Continua listado, mas como informacao, nao como alerta.
    _faltando = [nome for user, nome in MEMBROS.items()
                 if user not in _users_na_rhid and user not in _fora_relogio]
    _por_escolha = [nome for user, nome in MEMBROS.items() if user in _fora_relogio]
    if _faltando:
        st.warning(
            "⚠️ Sem relógio na RHiD: **" + "**, **".join(_faltando) + "**. "
            "Estes aparecem na aba *Status Hoje* (equipe do Studio) mas não aqui. "
            "Ou o cadastro na RHiD está inativo, ou o primeiro nome está escrito "
            "diferente dos dois lados. Se for gente que **não bate ponto**, "
            "desmarque a caixa **Bate ponto no relógio** em *Análise de Metas → Configuração de Metas → Equipe* e este aviso some."
        )
    if _por_escolha:
        st.caption("🕒 Não batem ponto (fora do cálculo de horas e desempenho): "
                   + ", ".join(_por_escolha))

    # ── Busca apuração para cada colaborador ──────────────────────────────────
    dias_uteis = max(sum(
        1 for d in range((data_fim - data_ini).days + 1)
        if _pc.eh_dia_util(data_ini + timedelta(days=d))
    ), 1)

    resultados = []

    prog = st.progress(0, text="Buscando dados de ponto…")
    for i, p in enumerate(persons_ativos):
        # Campos de nome e ID podem variar entre versões da API RHiD
        nome_p = (p.get("name") or p.get("nome") or p.get("nomeCompleto")
                  or p.get("fullName") or p.get("personName") or str(p.get("id", "?")))
        id_p   = p.get("id") or p.get("idPerson") or p.get("personId") or p.get("codigo") or 0
        prog.progress((i + 1) / len(persons_ativos), text=f"Buscando: {nome_p}")
        apuracao = _rhid.get_apuracao(str_ini, str_fim, int(id_p))

        # Extrai campos da apuração (estrutura pode variar entre versões da API)
        if apuracao and not apuracao.get("_raw"):
            # Campos comuns em APIs de ponto RHiD/ControlID
            horas_trab_min  = float(apuracao.get("horasTrabalhadas", apuracao.get("workedMinutes", 0)) or 0)
            banco_min       = float(apuracao.get("bancoHoras",        apuracao.get("bankMinutes",   0)) or 0)
            total_atrasos   = float(apuracao.get("totalAtrasos",      apuracao.get("lateMinutes",    0)) or 0)
            dias_presentes  = int(  apuracao.get("diasPresentes",     apuracao.get("workedDays",     0)) or 0)
            dias_ausentes   = int(  apuracao.get("diasAusentes",      apuracao.get("absentDays",     0)) or 0)

            # Se a API retornar tudo zero mas com dados brutos, tenta interpretar
            registros_diarios = []
            if horas_trab_min == 0 and isinstance(apuracao, dict):
                # Pode ser uma lista de registros diários (RHiD retorna um por dia)
                registros = apuracao.get("registros", apuracao.get("records", apuracao.get("data", [])))
                if isinstance(registros, list) and registros:
                    for reg in registros:
                        # totalHorasTrabalhadas = minutos trabalhados no dia (campo nativo RHiD)
                        _apurado = float(
                            reg.get("totalHorasTrabalhadas",
                            reg.get("horasTrabalhadas",
                            reg.get("workedMinutes", 0))) or 0
                        )
                        # Dia ainda nao fechado pela RHiD: vale a batida.
                        horas_trab_min += _apurado or _rhid.minutos_das_marcacoes(
                            _rhid.marcacoes_do_registro(reg))
                        total_atrasos  += float(
                            reg.get("minutosAtraso",
                            reg.get("atraso",
                            reg.get("lateMinutes", 0))) or 0
                        )
                    # Banco de horas: usa saldoBancoFinalDia do ÚLTIMO registro
                    # (valor acumulado oficial da RHiD, não a soma diária)
                    for reg in reversed(registros):
                        saldo_final = reg.get("saldoBancoFinalDia")
                        if saldo_final is not None:
                            banco_min = float(saldo_final or 0)
                            break
                    # Dias presentes: registros onde houve trabalho (totalHorasTrabalhadas > 0)
                    # Presenca e ausencia olham a batida, nao so a apuracao:
                    # dia em aberto tem batida e zero apurado, e contava como
                    # ausencia.
                    def _bateu(r):
                        return any(_rhid.marcacoes_do_registro(r))

                    dias_presentes = len([
                        r for r in registros
                        if float(r.get("totalHorasTrabalhadas", r.get("horasTrabalhadas", 0)) or 0) > 0
                        or _bateu(r)
                    ])
                    dias_ausentes = len([
                        r for r in registros
                        if int(r.get("faltasDiasInteiro", r.get("ausente", 0)) or 0) > 0
                        and not _bateu(r)
                    ])
                    # Guarda resumo diário para tabela de conferência
                    import datetime as _dt
                    for reg in registros:
                        data_str = reg.get("dateTimeStr") or reg.get("date", "")
                        try:
                            if len(str(data_str)) == 8:  # "20260801"
                                d = _dt.datetime.strptime(str(data_str), "%Y%m%d").date()
                            else:
                                d = _dt.datetime.fromisoformat(str(data_str)[:10]).date()
                        except Exception:
                            d = None
                        trabalhado = float(reg.get("totalHorasTrabalhadas", 0) or 0)
                        saldo_dia  = float(reg.get("saldoBancoCredDeb", 0) or 0)
                        saldo_acum = float(reg.get("saldoBancoFinalDia", 0) or 0)
                        is_holiday = bool(reg.get("isHoliday") or reg.get("holiday"))
                        is_falta   = int(reg.get("faltasDiasInteiro", 0) or 0) > 0

                        # As batidas do relógio, independentes da apuração.
                        #
                        # A RHiD só preenche totalHorasTrabalhadas quando FECHA o
                        # dia. No dia corrente ela devolve zero para todo mundo, e
                        # a tela mostrava o dia em branco com "Falta" — lido como
                        # "ninguém trabalhou hoje", que é o oposto da verdade.
                        # Também acontece em dia de batida incompleta: quem sai
                        # mais cedo sem bater o almoço aparecia como ausente.
                        #
                        # As batidas chegam assim que o relógio registra, então
                        # elas viram a fonte quando a apuração ainda não fechou.
                        marc = _rhid.marcacoes_do_registro(reg)
                        batidas_txt = " · ".join(m for m in marc if m)
                        trab_batidas = _rhid.minutos_das_marcacoes(marc)
                        em_aberto = False
                        if trabalhado <= 0 and trab_batidas > 0:
                            trabalhado = trab_batidas
                            em_aberto = True
                            is_falta = False
                        elif trabalhado <= 0 and batidas_txt:
                            # Bateu, mas não dá para fechar par nenhum: ainda está
                            # no expediente. Não é falta.
                            em_aberto = True
                            is_falta = False

                        # só inclui dias úteis ou com alguma informação relevante
                        if d and (trabalhado > 0 or is_falta or saldo_dia != 0
                                  or batidas_txt):
                            registros_diarios.append({
                                "data":       d,
                                "trab_min":   trabalhado,
                                "saldo_dia":  saldo_dia,
                                "saldo_acum": saldo_acum,
                                "falta":      is_falta,
                                "holiday":    is_holiday,
                                "batidas":    batidas_txt,
                                "em_aberto":  em_aberto,
                            })
        else:
            horas_trab_min = 0
            banco_min      = 0
            total_atrasos  = 0
            dias_presentes = 0
            dias_ausentes  = 0
            apuracao       = apuracao or {}

        # Desempenho = horas trabalhadas / horas esperadas no período
        horas_esperadas = dias_uteis * _JORNADA_MINUTOS
        desempenho_pct  = (horas_trab_min / horas_esperadas * 100) if horas_esperadas > 0 else 0

        # Mapeamento para Trello
        trello_user = _rhid_nome_para_trello(nome_p)

        resultados.append({
            "id":            id_p,
            "nome":          nome_p or "—",
            "trello_user":   trello_user,
            "horas_min":     horas_trab_min,
            "banco_min":     banco_min,
            "atraso_min":    total_atrasos,
            "dias_pres":     dias_presentes,
            "dias_aus":      dias_ausentes,
            "desempenho":    desempenho_pct,
            "registros":     registros_diarios,
        })

    prog.empty()

    if not resultados:
        st.info("Nenhum dado de apuração retornado pela API.")
        return

    # Quem existe na RHiD mas voltou sem nada no periodo. Antes aparecia so como
    # travessao no lugar das horas, e nao dava para saber se era falta, cadastro
    # sem relogio vinculado ou periodo errado.
    _sem_dado = [r["nome"] for r in resultados
                 if r["horas_min"] <= 0 and not r["registros"]
                 and (r.get("trello_user") or "") not in _fora_relogio]
    if _sem_dado:
        st.info(
            "ℹ️ Sem nenhum registro no período: **" + "**, **".join(_sem_dado) +
            "**. Não é o mesmo que falta — a RHiD não devolveu batida nem "
            "apuração para estes. Confira se o cadastro tem relógio vinculado e "
            "se o período escolhido é o certo."
        )

    # ── Painel de cards por colaborador ──────────────────────────────────────
    st.markdown("---")
    st.markdown("#### 👥 Resumo por Colaborador")

    for r in sorted(resultados, key=lambda x: x["nome"]):
        nome         = r["nome"]
        horas_str    = _rhid.fmt_horas(r["horas_min"])
        banco_str    = _rhid.fmt_banco(r["banco_min"])
        atraso_str   = _rhid.fmt_horas(r["atraso_min"]) if r["atraso_min"] > 0 else "Nenhum"
        desemp_str   = f"{r['desempenho']:.0f}%"
        cor_atraso   = _cor_atraso(r["atraso_min"])
        cor_banco    = _cor_banco(r["banco_min"])
        cor_desemp   = "#1BAF7A" if r["desempenho"] >= 90 else ("#EDA100" if r["desempenho"] >= 70 else "#E34948")

        # Quem nao bate ponto nao tem desempenho a mostrar: "0%" seria lido como
        # rendimento zero numa conversa de avaliacao.
        _sem_relogio = (r.get("trello_user") or "") in _nao_bate_ponto()
        _titulo_exp = (f"**{nome}** — 🕒 não bate ponto (sem medição de horas)"
                       if _sem_relogio
                       else f"**{nome}** — {horas_str} trabalhadas · {desemp_str} desempenho")
        with st.expander(_titulo_exp, expanded=False):
            if _sem_relogio:
                st.info("Este colaborador não usa o relógio de ponto. Horas, "
                        "desempenho e atrasos não se aplicam — o trabalho dele "
                        "aparece no Painel de Metas, pelos cartões do Trello.")
                continue
            cols = st.columns(4)
            cols[0].metric("⏱️ Horas trab.", horas_str)
            cols[1].metric(
                "🏦 Banco de horas",
                banco_str,
                delta=None,
                help="Saldo positivo = banco a favor · negativo = débito"
            )
            cols[2].metric(
                "⏰ Atrasos",
                atraso_str,
                delta=None,
                help="Total de minutos de atraso no período"
            )
            cols[3].metric(
                "📊 Desempenho",
                desemp_str,
                help=f"Horas trabalhadas / horas esperadas ({dias_uteis} dias úteis × 8h)"
            )

            # Dias
            st.markdown(
                f'<div style="display:flex;gap:20px;font-size:11px;color:var(--ms-texto-sec);margin-top:4px;">'
                f'<span>✅ Dias presentes: <b style="color:var(--ms-texto);">{r["dias_pres"]}</b></span>'
                f'<span>⛔ Ausências: <b style="color:{"#E34948" if r["dias_aus"]>0 else "var(--ms-texto)"};">{r["dias_aus"]}</b></span>'
                f'</div>',
                unsafe_allow_html=True
            )

            # Tabela diária para conferência do banco de horas
            if r["registros"]:
                import pandas as _pd
                st.markdown("---")
                st.caption("📅 Detalhamento diário (banco de horas)")
                df_dias = _pd.DataFrame(r["registros"])
                df_dias["Data"]     = df_dias["data"].apply(lambda d: d.strftime("%d/%m/%Y (%a)") if d else "—")
                df_dias["Trabalhado"] = df_dias["trab_min"].apply(
                    lambda m: _rhid.fmt_horas(m) if m > 0 else "—"
                )
                df_dias["Saldo dia"]  = df_dias["saldo_dia"].apply(
                    lambda m: _rhid.fmt_banco(m) if m != 0 else "—"
                )
                df_dias["Banco acum."] = df_dias["saldo_acum"].apply(_rhid.fmt_banco)
                # A coluna das batidas e o que permite conferir o dia sem abrir a
                # RHiD: e o unico dado que existe antes de a apuracao fechar.
                df_dias["Batidas"] = df_dias.get("batidas", "").fillna("") if "batidas" in df_dias else ""

                def _obs(row):
                    if row["holiday"]:
                        return "🎉 Feriado"
                    if row["falta"]:
                        return "🔴 Falta"
                    if row.get("em_aberto"):
                        return "⏳ Dia em aberto (RHiD ainda não fechou)"
                    return ""

                df_dias["Obs."] = df_dias.apply(_obs, axis=1
                )
                st.dataframe(
                    df_dias[["Data", "Batidas", "Trabalhado", "Saldo dia",
                             "Banco acum.", "Obs."]],
                    hide_index=True,
                    use_container_width=True,
                )

            # Ociosidade via Trello (se mapeado)
            if r["trello_user"] and r["horas_min"] > 0:
                st.markdown("---")
                st.caption("🔗 Cruzamento com Trello")
                _calcular_ociosidade_trello(r["trello_user"], r["nome"], str_ini, str_fim, r["horas_min"])



def _calcular_ociosidade_trello(trello_user: str, nome: str, data_ini: str, data_fim: str, horas_min: float):
    """
    Estima ociosidade cruzando horas trabalhadas (RHiD) com atividade Trello.
    Usa a função de análise de metas existente para buscar tempo em cards.
    """
    try:
        import placar_core as _pc
        import requests as _req

        key   = _pc.TRELLO_KEY
        token = _pc.TRELLO_TOKEN
        board = _pc.BOARD_ID

        # Busca membros do board para encontrar idMember do usuário
        resp = _req.get(
            f"https://api.trello.com/1/boards/{board}/members",
            params={"key": key, "token": token},
            timeout=10,
        )
        membros = resp.json() if resp.ok else []
        id_member = next(
            (m["id"] for m in membros if m.get("username", "").lower() == trello_user.lower()),
            None
        )

        if not id_member:
            st.caption(f"⚠️ Usuário Trello '{trello_user}' não encontrado no board.")
            return

        # Busca ações do membro no período
        ini_dt = datetime.fromisoformat(data_ini)
        fim_dt = datetime.fromisoformat(data_fim) + timedelta(days=1)

        resp2 = _req.get(
            f"https://api.trello.com/1/members/{id_member}/actions",
            params={
                "key": key, "token": token,
                "filter": "updateCard,createCard,commentCard,moveCardToBoard",
                "since": ini_dt.strftime("%Y-%m-%dT00:00:00.000Z"),
                "before": fim_dt.strftime("%Y-%m-%dT00:00:00.000Z"),
                "limit": 1000,
            },
            timeout=15,
        )
        acoes = resp2.json() if resp2.ok else []

        # Ociosidade NAO sai daqui.
        #
        # Havia aqui uma "ociosidade estimada" que multiplicava o numero de acoes
        # no Trello por 5 minutos e chamava o resto de ocioso. Nao mede nada: uma
        # pessoa que passa duas horas num cartao gera uma acao, e virava 1h55 de
        # ociosidade. Dava numeros como 79% ocioso ao lado de 96% de desempenho,
        # dois numeros que nao podem ser verdade ao mesmo tempo.
        #
        # A ociosidade de verdade e medida por linha do tempo (entrada, cartoes
        # em andamento, folgas de 10 e 5 min, 1h pessoal por dia) em
        # get_ociosidade_mes, e aparece em Analise de Metas. Um numero so, num
        # lugar so.
        dias_com_atividade = len({a["date"][:10] for a in acoes})
        acoes_total        = len(acoes)

        cols = st.columns(2)
        cols[0].metric("📋 Ações no Trello", f"{acoes_total}")
        cols[1].metric("📅 Dias com atividade", f"{dias_com_atividade}")
        st.caption("Atividade no Trello no período. A **ociosidade** medida por "
                   "linha do tempo fica em *Análise de Metas* — aqui seria um "
                   "chute com outro nome.")

    except Exception as e:
        st.caption(f"Não foi possível calcular ociosidade Trello: {e}")


# ── Página principal ────────────────────────────────────────────────────────────

def _esc_ab(texto):
    """Texto do colaborador dentro de HTML. Ele escreve o motivo à mão."""
    return (str(texto or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _cartao_pedido(a, _ab):
    """Um pedido desenhado para a fila do gestor: quem, quando, quanto, o quê."""
    dur = ((a["fim"].hour * 60 + a["fim"].minute)
           - (a["inicio"].hour * 60 + a["inicio"].minute))
    if a["status"] == _ab.APROVADO:
        cor, selo = "#1BAF7A", "✅ aprovado"
    elif a["status"] == _ab.RECUSADO:
        cor, selo = "#E34948", "🚫 recusado"
    else:
        cor, selo = "#EDA100", "⏳ aguardando você"
    nome = MEMBROS.get(a["user"], a["user"] or "equipe inteira")

    rodape = ""
    if a["status"] != _ab.PENDENTE:
        _obs = f' — "{_esc_ab(a["obs"])}"' if a["obs"] else ""
        _por = f' por {_esc_ab(a["decidido_por"])}' if a["decidido_por"] else ""
        rodape = (f'<div style="font-size:11.5px;color:{cor};margin-top:3px;">'
                  f'{selo} como {a["inicio"]:%H:%M} → {a["fim"]:%H:%M}'
                  f'{_por}{_obs}</div>')

    # O comprovante, quando existe. Link, e nao miniatura: a fila do gestor tem
    # dezenas de pedidos, e carregar imagem em todos deixaria a tela pesada
    # para ver o que quase sempre nao precisa ser visto.
    # O assunto vem antes do motivo: e ele que diz o que a aprovacao vai fazer.
    _ass_rot = _ab.rotulo_assunto(a.get("assunto") or _ab.ASSUNTO_PADRAO)
    _ass_rot = _ass_rot.split(" — ")[0]
    _sem_efeito = (a.get("assunto") or _ab.ASSUNTO_PADRAO) not in _ab.TEM_EFEITO
    assunto = (f'<span style="background:var(--ms-metric-bd);border-radius:4px;'
               f'padding:1px 6px;font-size:11px;margin-left:6px;">'
               f'{_ass_rot}{" · sem efeito automático" if _sem_efeito else ""}'
               f'</span>')

    anexo = ""
    if str(a.get("anexo") or "").strip():
        anexo = (f'<div style="font-size:11.5px;margin-top:4px;">'
                 f'<a href="{a["anexo"]}" target="_blank" '
                 f'style="color:#4A90D9;text-decoration:none;">'
                 f'📎 ver comprovante</a></div>')

    return (
        f'<div style="border-left:3px solid {cor};background:var(--ms-metric-bg);'
        f'border-radius:0 6px 6px 0;padding:9px 12px;">'
        f'<div style="font-size:12.5px;color:var(--ms-texto-sec);">'
        f'<span style="font-weight:700;color:var(--ms-texto);">'
        f'{_esc_ab(nome)}</span> · {a["data"]:%d/%m} · {a["inicio"]:%H:%M} → '
        f'{a["fim"]:%H:%M}<span style="color:var(--ms-texto);font-weight:700;">'
        f' · {_fmt_min(dur)}</span>'
        f'<span style="color:{cor};"> · {selo}</span>{assunto}</div>'
        f'<div style="font-size:13px;margin-top:3px;">'
        f'{_esc_ab(a["motivo"]) or "sem motivo"}</div>'
        f'{anexo}{rodape}</div>')


def _secao_paradas():
    """Paradas da equipe inteira: o que parou o escritório, não uma pessoa.

    Mora AQUI, e não mais dentro de Configuração de Metas, por decisão do
    gestor. Estava a cinco cliques — Análise de Metas › Configuração › rolar
    até o fim —, e é uma tela que se usa no meio de um problema, com o time
    parado esperando. É o mesmo erro que já tinha sido corrigido uma vez com o
    pedido de abatimento, que vivia enterrado dentro de Desempenho.

    Ao lado dos pedidos individuais porque são a mesma coisa vista dos dois
    lados do balcão: hora que não conta para ninguém. O que separa é quem
    decide — a parada é o gestor que lança; o abatimento é a pessoa que pede.
    """
    st.caption(
        "Queda de internet, falta de energia, emenda de feriado, férias "
        "coletivas: o trabalho para e os indicadores não. O tempo lançado aqui "
        "sai da conta de **atraso**, de **ociosidade** e de **tempo de "
        "execução** ao mesmo tempo — os três partem das mesmas janelas de "
        "expediente. Vale para a **equipe inteira**; o que uma pessoa pede "
        "para si está logo abaixo, em Pedidos de abatimento."
    )
    try:
        import abonos as _ab
        _lista_ab = _ab.carregar()
    except Exception as _e_ab:
        st.warning(f"Não consegui ler os abonos: {str(_e_ab)[:150]}")
        return
    # So o que parou o escritorio inteiro. Os pedidos da equipe tem dono e
    # vivem na fila logo abaixo: misturados aqui, apagar "a parada da tarde"
    # apagaria o pedido de alguem.
    _lista_ab = [_a for _a in _lista_ab if not _a["user"]]
    _agora = datetime.now(_pc.FUSO)

    # Seletor e não st.tabs (varredura de 13/11): com st.tabs, «Lançar» em
    # «Vai acontecer» voltava a tela para «Já aconteceu».
    _modos = ["⚡ Já aconteceu", "📅 Vai acontecer"]
    if st.session_state.get("pt_p_modo") not in _modos:
        st.session_state["pt_p_modo"] = _modos[0]
    _modo = st.segmented_control("Tipo de parada", _modos, key="pt_p_modo",
                                 label_visibility="collapsed") or _modos[0]
    _erro_p = st.session_state.pop("pt_p_erro", None)
    if _erro_p:
        st.error(_erro_p)

    if _modo == _modos[0]:
        st.caption("Para o que só dá para registrar depois de resolvido — "
                   "queda de internet, falta de energia.")
        _c1, _c2, _c3, _c4, _c5 = st.columns([1.2, .9, .9, 2.4, 1])
        _d1 = _c1.date_input("Dia", value=_agora.date(), key="pt_p_data",
                             format="DD/MM/YYYY")
        _h1 = _c2.time_input("Das", value=time(9, 0), key="pt_p_ini", step=300)
        _h2 = _c3.time_input("Até", value=time(11, 0), key="pt_p_fim", step=300)
        _m1 = _c4.text_input("O que houve", key="pt_p_motivo",
                             placeholder="Queda de internet")
        _dur1 = ((_h2.hour * 60 + _h2.minute) - (_h1.hour * 60 + _h1.minute))
        if _dur1 > 0:
            _c4.caption(f"Parada de **{_fmt_min(_dur1)}**")
        _c5.button("Lançar", key="pt_p_add", use_container_width=True,
                   on_click=_lancar_parada, args=(False,))

    else:
        st.caption("Para o que dá para programar — emenda de feriado, feriado "
                   "regional, férias coletivas. Dia inteiro, do primeiro ao "
                   "último.")
        _e1, _e2, _e3, _e4 = st.columns([1.2, 1.2, 2.7, 1], vertical_alignment="bottom")
        _di = _e1.date_input("Do dia", value=_agora.date(), key="pt_f_ini",
                             format="DD/MM/YYYY")
        _df = _e2.date_input("Até o dia", value=_agora.date(), key="pt_f_fim",
                             format="DD/MM/YYYY")
        _m2 = _e3.text_input("Situação", key="pt_f_motivo",
                             placeholder="Emenda de feriado")
        _nd = (_df - _di).days + 1
        if _nd > 0:
            _e3.caption(f"**{_nd}** dia(s) sem expediente")
        _e4.button("Lançar", key="pt_f_add", use_container_width=True,
                   on_click=_lancar_parada, args=(True,))

    if not _lista_ab:
        st.caption("Nada lançado até agora.")
    for _a in _lista_ab[:15]:
        _l1, _l2 = st.columns([6, 1])
        if _a["tipo"] == _ab.TIPO_PERIODO:
            _dias = (_a["data_fim"] - _a["data"]).days + 1
            _quando = (f'{_a["data"]:%d/%m/%Y}'
                       + (f' a {_a["data_fim"]:%d/%m/%Y}' if _dias > 1 else '')
                       + f' · {_dias} dia(s) inteiro(s)')
            _cor, _ico = "#8B5CF6", "📅"
        else:
            _dur = ((_a["fim"].hour * 60 + _a["fim"].minute)
                    - (_a["inicio"].hour * 60 + _a["inicio"].minute))
            _quando = (f'{_a["data"]:%d/%m/%Y} · {_a["inicio"]:%H:%M} às '
                       f'{_a["fim"]:%H:%M} · {_fmt_min(_dur)}')
            _cor, _ico = "#EDA100", "⚡"
        _l1.markdown(
            f'<div style="padding:6px 0;font-size:13px;">'
            f'<span style="color:{_cor};">{_ico}</span> '
            f'<b>{_esc_ab(_a["motivo"]) or "sem motivo"}</b>'
            f'<span style="color:var(--ms-texto-sec);"> — {_quando}</span>'
            f'</div>', unsafe_allow_html=True)
        _l2.button("🗑️", key=f'pt_ab_x_{_a["linha"]}', use_container_width=True,
                   on_click=_apagar_abono, args=(_a["linha"], "pt_p_erro"))


def _secao_ajuste_ociosidade(usuario_logado=None):
    """Fecha um mês com a ociosidade acordada, em vez da medida.

    Setembro de 2026: a ociosidade estourou a meta de 10%, o gestor sentou com
    a equipe e fechou o mês em 5% para todo mundo — dentro da meta —, com a
    regra de que de outubro em diante vale o número real.

    Isto NÃO corrige a medição: ela continua certa e continua guardada. É uma
    decisão de gestão sobre um mês, e o painel mostra as duas coisas — o
    acordado e, ao lado, o que foi medido. Painel que esconde o real vira
    número em que ninguém confia depois.

    Mora aqui, ao lado das paradas e dos abatimentos, porque é a mesma família:
    hora que não conta para o indicador.
    """
    import ociosidade_ajuste as _oaj
    import placar_core as _pc_oa

    st.markdown("#### ⏱️ Fechar um mês com ociosidade acordada")
    st.caption(
        "Para o acordo fechado com a equipe: o mês entra com o percentual "
        "combinado, e o medido continua visível ao lado. Não apaga nada."
    )

    _hoje = datetime.now(_pc_oa.FUSO).date()
    c1, c2, c3 = st.columns(3)
    _ano = c1.number_input("Ano", min_value=2020, max_value=2100,
                           value=_hoje.year, step=1, key="oaj_ano")
    _mes = c2.number_input("Mês", min_value=1, max_value=12,
                           value=_hoje.month, step=1, key="oaj_mes")
    _pct = c3.number_input("Ociosidade do mês (%)", min_value=0.0,
                           max_value=100.0, value=5.0, step=0.5,
                           key="oaj_pct")

    # MEMBROS e {username: Nome} e vem da planilha (recarregar_membros o
    # preenche no lugar). Lista de nome escrita aqui ja escondeu gente do
    # painel duas vezes nesta base.
    _membros = dict(MEMBROS)
    _opcoes = sorted(_membros)
    _quem = st.multiselect(
        "Quem entra no acordo", _opcoes,
        default=_opcoes,
        format_func=lambda u: _membros.get(u, u),
        key="oaj_quem")
    _motivo = st.text_input(
        "Motivo (fica registrado)", key="oaj_motivo",
        placeholder="ex: acordo com a equipe — mês fecha em 5%, a partir de "
                    "outubro vale o medido")

    _ja = (_oaj.carregar() or {}).get(_oaj.mes_texto(_ano, _mes)) or {}
    if _ja:
        st.info(f"Este mês já tem acordo para {len(_ja)} pessoa(s): "
                + ", ".join(f"{_membros.get(u, u)} {p:.0f}%"
                            for u, p in sorted(_ja.items()))[:300])

    ca, cb = st.columns(2)
    if ca.button("Aplicar o acordo", type="primary", use_container_width=True,
                 key="oaj_aplicar", disabled=not _quem):
        # Sem `st.rerun()` aqui, e de proposito.
        #
        # Com ele, a tela se redesenhava no mesmo instante e levava embora a
        # mensagem: o dono clicou varias vezes vendo a pagina nao dizer nada, e
        # concluiu — com razao — que o botao nao funcionava. Agora a resposta
        # fica na tela, e vem com a prova: o que esta gravado na planilha,
        # lido de volta depois de escrever.
        with st.spinner("Gravando na planilha…"):
            _ok, _msg = _oaj.salvar(_ano, _mes, _quem, _pct, _motivo,
                                    usuario_logado)
        if not _ok:
            st.error(f"**Não consegui gravar:** {_msg}")
        else:
            st.success(_msg)
            # O numero da ociosidade passa por caches de outras telas (resumo
            # do mes, pontualidade, periodo da Analise de Metas). Sem limpar,
            # o acordo esta gravado e o painel continua mostrando o medido —
            # que e exatamente o "nao foi" que se ve na tela.
            # Só o assunto Metas/Ponto (caches.py, 28/12), e não o Studio inteiro.
            try:
                import caches as _caches_oaj
                _caches_oaj.limpar_metas()
            except Exception:
                pass
            _agora = (_oaj.carregar() or {}).get(_oaj.mes_texto(_ano, _mes)) or {}
            if _agora:
                st.caption("Gravado na planilha, lido de volta agora:")
                import pandas as _pd_oaj
                st.dataframe(
                    _pd_oaj.DataFrame([{"pessoa": _membros.get(u, u),
                                        "ociosidade do mês": f"{p:.0f}%"}
                                       for u, p in sorted(_agora.items())]),
                    use_container_width=True, hide_index=True)
                st.info("Agora abra a Análise de Metas e clique em "
                        "**Pesquisar** para o painel recalcular.")
            else:
                st.error("Gravei sem erro, mas a planilha voltou vazia. "
                         "Me avise — é falha de leitura, não do acordo.")
    if cb.button("Desfazer o acordo deste mês", use_container_width=True,
                 key="oaj_remover", disabled=not _ja):
        _ok, _msg = _oaj.remover(_ano, _mes)
        if _ok:
            try:
                import caches as _caches_oaj_r
                _caches_oaj_r.limpar_metas()
            except Exception:
                pass
            st.success(_msg)
        else:
            st.error(f"**Não consegui desfazer:** {_msg}")


def _lancar_parada(periodo):
    """«Lançar» das paradas. Callback (varredura de 13/11): grava antes da
    passada, e a lista abaixo já sai com a parada — sem st.rerun."""
    import abonos as _ab
    ss = st.session_state
    if periodo:
        _m = ss.get("pt_f_motivo") or ""
        if not _m.strip():
            ss["pt_p_erro"] = "Escreva a situação."
            return
        ok, msg = _ab.salvar(ss.get("pt_f_ini"), _ab.DIA_INTEIRO[0], _ab.DIA_INTEIRO[1], _m,
                             data_fim=ss.get("pt_f_fim"), tipo=_ab.TIPO_PERIODO)
    else:
        _m = ss.get("pt_p_motivo") or ""
        if not _m.strip():
            ss["pt_p_erro"] = "Escreva o que houve — é o que justifica a parada."
            return
        ok, msg = _ab.salvar(ss.get("pt_p_data"), ss.get("pt_p_ini"), ss.get("pt_p_fim"), _m,
                             tipo=_ab.TIPO_PARADA)
    if not ok:
        ss["pt_p_erro"] = msg
    else:
        # Campo limpo depois de gravar: com o texto ainda lá, um segundo
        # clique em «Lançar» gravava a mesma parada de novo.
        ss["pt_f_motivo" if periodo else "pt_p_motivo"] = ""


def _apagar_abono(linha, chave_erro):
    import abonos as _ab
    ok, msg = _ab.remover_linha(linha)
    if not ok:
        st.session_state[chave_erro] = msg


def _decidir_abono(linha, k, usuario_logado, aprovar):
    """Aprovar/Recusar do pedido. Callback: roda antes da passada."""
    import abonos as _ab
    ss = st.session_state
    _o = ss.get(f"{k}_o") or ""
    if aprovar:
        ok, msg = _ab.aprovar(linha, usuario_logado, ss.get(f"{k}_i"), ss.get(f"{k}_f"), _o)
        # Atestado aprovado muda a apuração do ponto (horas, holerite,
        # ociosidade), que fica 5 min em cache: sem limpar, o gestor aprova e
        # a tela segue mostrando a falta. Uma releitura da RHiD por aprovação.
        if ok:
            limpar_cache_ponto()
    elif not _o.strip():
        ok, msg = False, "Escreva o porquê — é o que a pessoa vai ler."
    else:
        ok, msg = _ab.recusar(linha, usuario_logado, _o)
    if not ok:
        ss[f"{k}_erro"] = msg


def _secao_abatimentos(usuario_logado: str):
    """A fila de pedidos de abatimento de ociosidade, para decidir.

    O colaborador manda o horário de memória; quem confere tem o cartão e a
    câmera. Por isso o gestor pode aprovar MENOS do que foi pedido — 1h20 onde
    ela pediu 1h40 — em vez de só aceitar ou negar por inteiro.

    Recusa não apaga a linha: sem ver a decisão e o porquê, a pessoa manda o
    mesmo pedido de novo na semana seguinte.
    """
    st.caption(
        "Cada pedido traz **quem**, **quando**, **quanto tempo** e o **motivo**. "
        "Você pode ajustar o horário antes de aprovar — ou recusar escrevendo o "
        "porquê. O colaborador vê a decisão e o texto. Aprovado, o tempo sai da "
        "ociosidade, do tempo de execução e do atraso daquela pessoa."
    )
    try:
        import abonos as _ab
        _lista = _ab.carregar()
    except Exception as _e:
        st.warning(f"Não consegui ler os pedidos: {str(_e)[:150]}")
        return

    fila = [a for a in _ab.pendentes(_lista) if a["user"]]
    st.markdown(f"##### ⏳ Aguardando você ({len(fila)})")
    if not fila:
        st.caption("Nenhum pedido na fila.")
    for a in fila:
        k = f'ab_dec_{a["linha"]}'
        st.markdown(_cartao_pedido(a, _ab), unsafe_allow_html=True)
        c1, c2, c3, c4, c5 = st.columns([.9, .9, 2.4, 1, 1])
        _i = c1.time_input("Das", value=a["inicio"], key=f"{k}_i", step=300)
        _f = c2.time_input("Até", value=a["fim"], key=f"{k}_f", step=300)
        _o = c3.text_input("Observação (o colaborador vê)", key=f"{k}_o",
                           placeholder="opcional na aprovação, "
                                       "obrigatória na recusa")
        c4.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        c5.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        # Por callback (dono, 13/11): a decisão grava ANTES da passada, e a
        # tela se desenha UMA vez já sem o pedido. Com `if botão: … st.rerun()`
        # eram duas passadas inteiras por clique.
        c4.button("✅ Aprovar", key=f"{k}_ok", use_container_width=True,
                  on_click=_decidir_abono, args=(a["linha"], k, usuario_logado, True))
        c5.button("🚫 Recusar", key=f"{k}_no", use_container_width=True,
                  on_click=_decidir_abono, args=(a["linha"], k, usuario_logado, False))
        _erro = st.session_state.pop(f"{k}_erro", None)
        if _erro:
            st.error(_erro)
        st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

    decididos = [a for a in _lista
                 if a["user"] and a["status"] != _ab.PENDENTE]
    st.markdown(f"##### ✅ Já decididos ({len(decididos)})")
    _erro_del = st.session_state.pop("ab_del_erro", None)
    if _erro_del:
        st.error(_erro_del)
    if not decididos:
        st.caption("Nada decidido ainda.")
        return
    for a in decididos[:25]:
        c1, c2 = st.columns([9, 1])
        c1.markdown(_cartao_pedido(a, _ab), unsafe_allow_html=True)
        # Apagar existe para o engano — aprovou o pedido errado, recusou sem
        # ler. Reabrir a decisao mudaria indicador de mes fechado sem rastro.
        c2.button("🗑️", key=f'ab_del_{a["linha"]}', use_container_width=True,
                  help="Apagar o pedido", on_click=_apagar_abono,
                  args=(a["linha"], "ab_del_erro"))
        st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)


def pagina_ponto(usuario_logado: str):
    """Página completa do Relógio de Ponto."""
    eh_master = usuario_logado.lower() in {m.lower() for m in MASTERS}

    st.markdown("### 🕐 Relógio de Ponto")
    st.caption(
        "Registre entradas, saídas e ausências. A IA utiliza esses dados para calcular "
        "ociosidade por colaborador e alertar sobre sobrecarga em caso de ausência."
    )

    # UM SELETOR, e não st.tabs (dono, 13/11): o st.tabs desenha TODAS as
    # abas a cada clique — aprovar um abono rodava o relatório da RHiD, o
    # status de hoje e o histórico junto — e guarda a aba escolhida só no
    # navegador: depois do clique a tela voltava para o «Relatório RHiD».
    # O seletor guarda a escolha no servidor e só a escolhida roda.
    abas = (["📊 Relatório RHiD", "🙋 Abonos"] if eh_master else []) + \
        ["📡 Status Hoje", "✏️ Registrar", "📋 Histórico Mensal"]
    if st.session_state.get("ponto_aba") not in abas:
        st.session_state["ponto_aba"] = abas[0]
    import clique as _clq
    aba = st.segmented_control("Seção do ponto", abas, key="ponto_aba", label_visibility="collapsed",
                               on_change=_clq.repor_selecao,
                               args=("ponto_aba", st.session_state["ponto_aba"])) or abas[0]

    if aba == "📊 Relatório RHiD":
        st.markdown("#### 📊 Relatório de Ponto — RHiD")
        st.caption(
            "Dados obtidos diretamente do sistema RHiD. "
            "Ociosidade calculada cruzando horas registradas com atividade no Trello."
        )
        _secao_relatorio_rhid()
    elif aba == "🙋 Abonos":
        # As duas metades da mesma coisa — hora que nao conta — na mesma
        # tela. A parada vem primeiro: ela se lanca com o time parado
        # esperando, e o pedido de abatimento chega quando chegar.
        st.markdown("#### 🛑 Paradas e períodos sem expediente")
        _secao_paradas()
        st.markdown("---")
        st.markdown("#### 📥 Pedidos de abatimento")
        _secao_abatimentos(usuario_logado)
        st.markdown("---")
        _secao_ajuste_ociosidade(usuario_logado)
    elif aba == "📡 Status Hoje":
        st.markdown("#### Status atual da equipe")
        st.caption(f"Atualizado em {_pc.agora_br().strftime('%d/%m/%Y %H:%M')}")
        _secao_status_hoje()
    elif aba == "✏️ Registrar":
        st.markdown("#### Registrar horário de ponto")
        _secao_registro(usuario_logado, eh_master)
    else:
        st.markdown("#### Histórico mensal de ponto")
        _secao_historico_mensal(eh_master, usuario_logado)


# ── Conferência ──────────────────────────────────────────────────────────────
# `python3 relogio_ponto.py`. Este arquivo não tinha auto-teste nenhum, e é
# folha de pagamento: a varredura das seis Formas o apontou em 28/09.
#
# O DEFEITO QUE ELAS IMPEDEM: o container do Railway roda em UTC, e o horário
# do ponto é DIGITADO por uma pessoa (`time_input`, linha ~590) — ou seja,
# Brasília. Comparar os dois dava três horas de diferença, e depois das 21h
# locais o `date.today()` já era o dia seguinte: o painel "quem está
# disponível agora" ficava com todo mundo em "não registrado".
if __name__ == "__main__":
    # A PLANILHA NÃO RESPONDE AQUI (`duplo_planilha`). Este auto-teste
    # chegava à planilha de verdade por um leitor que ninguém trocou, e
    # leitor que engole a falha devolve vazio: sem as chaves ele media uma
    # coisa, com elas outra. Fechando o gargalo, cada leitor aplica o
    # fallback que ELE documenta, e o veredito é do código.
    import duplo_planilha as _dup_t
    _dup_t.instalar()
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    import inspect as _insp_rp
    import re as _re_rp

    # ── DOIS COLABORADORES CLASSIFICANDO AO MESMO TEMPO ──────────────────
    #
    # O detalhe da tolerancia morava em `TOLERANCIA_DETALHE`, um dicionario de
    # MODULO: a funcao escrevia e o laco lia duas linhas depois. O Streamlit
    # atende todo mundo no MESMO processo — entre a escrita e a leitura, outra
    # sessao podia classificar as batidas de OUTRA pessoa e sobrescrever os
    # dois campos. O que isso corrompe sao as tolerancias de entrada e de
    # almoco do Painel de Metas, que entram na conta do bonus.
    #
    # A guarda poe duas threads classificando pessoas DIFERENTES ao mesmo
    # tempo, com uma barreira para garantir que as duas escrevem antes de
    # qualquer uma ler — que e a janela exata do defeito. Com o global, uma
    # das duas lia o detalhe da outra.
    import threading as _th_rp
    _porta_rp = _th_rp.Barrier(2)
    _res_rp = {}

    # A PRIMEIRA VERSAO DESTA GUARDA PASSAVA SEM MEDIR NADA.
    #
    # Ela comparava 9h30 com 7h55 — as duas dao tolerancia ZERO, entao os dois
    # detalhes eram iguais com defeito e sem defeito, e a assercao ainda tinha
    # um `or` que a salvava. Guarda fraca e pior que guarda nenhuma: ela
    # assina embaixo.
    #
    # Medido no proprio modulo: a entrada e 08:45 e o limite 08:55, entao
    # 08:52 da tolerancia de ENTRADA (detalhe {entrada: 1}) e 09:30 da
    # ATRASO (detalhe {entrada: 0}). Sao dois resultados diferentes, e e
    # justamente isso que o global trocava.
    def _classifica(rotulo, entrada):
        def _corpo():
            _t, _ae, _aa, _m, _det = _classificar_batidas("myrelladesouza",
                                                          entrada)
            _porta_rp.wait()      # os dois classificam ANTES de qualquer leitura
            _res_rp[rotulo] = (_t, dict(_det))
        return _corpo

    from datetime import time as _time_rp
    _a_rp = _th_rp.Thread(target=_classifica("tolerancia", _time_rp(8, 52)))
    _b_rp = _th_rp.Thread(target=_classifica("atraso", _time_rp(9, 30)))
    _a_rp.start(); _b_rp.start(); _a_rp.join(); _b_rp.join()
    ok("quem teve tolerancia recebe o detalhe DELE",
       _res_rp["tolerancia"] == (1, {"entrada": 1, "almoco": 0}))
    ok("e quem se atrasou recebe o detalhe dele, e nao o do outro",
       _res_rp["atraso"] == (0, {"entrada": 0, "almoco": 0}))
    # E ELE VEM NO RETORNO, nao de uma caixa do modulo: sem isso a guarda
    # acima passaria com o defeito de volta, porque as duas leituras
    # aconteceriam DEPOIS das duas escritas e veriam o mesmo valor.
    # ── `_pontualidade_rhid` E LIDO PELO PAINEL DE METAS ────────────────
    #
    # O quarto verificador cobrou guarda por ele: `analise_metas.py` o lê, e
    # eu mudei o que acontece dentro dele — o detalhe da tolerância passou a
    # vir no RETORNO de `_classificar_batidas` em vez de numa caixa de módulo.
    #
    # A guarda é no CONTRATO entre os dois, por AST: se alguém voltar a
    # desempacotar quatro valores, o `ValueError` só aparece em produção, no
    # meio do mês, na tela que decide bônus. Ler o código-fonte do bloco, e
    # não o arquivo: guarda que varre o arquivo se encontra a si mesma.
    import ast as _ast_rp
    _arv_pr = _ast_rp.parse(_insp_rp.getsource(_pontualidade_rhid_intervalo).lstrip())
    _desempacota = [
        _n for _n in _ast_rp.walk(_arv_pr)
        if isinstance(_n, _ast_rp.Assign)
        and isinstance(_n.value, _ast_rp.Call)
        and getattr(_n.value.func, "id", "") == "_classificar_batidas"
    ]
    ok("o painel de metas chama a classificacao de batidas",
       bool(_desempacota))
    ok("e desempacota os CINCO valores, com o detalhe entre eles",
       all(isinstance(_n.targets[0], _ast_rp.Tuple)
           and len(_n.targets[0].elts) == 5 for _n in _desempacota))

    ok("o detalhe da tolerancia e devolvido pela funcao",
       len(_classificar_batidas("myrelladesouza", _time_rp(9, 30))) == 5)
    ok("e nao existe mais caixa de modulo para ele",
       "TOLERANCIA_DETALHE" not in globals())

    # A HORA E A DATA DO PAINEL SAO DE BRASILIA, e nao do container.
    #
    # Ler o CODIGO-FONTE do bloco, e nao o arquivo: guarda que varre o
    # arquivo se encontra a si mesma — ja aconteceu cinco vezes nesta base.
    for _fn in (get_disponiveis_agora, _secao_status_hoje):
        _corpo = _insp_rp.getsource(_fn)
        # Fora comentario e texto entre crases: a explicacao do problema nao
        # e o problema.
        _codigo = "\n".join(
            _re_rp.sub(r"`[^`]*`", "", l.split("#", 1)[0])
            for l in _corpo.splitlines())
        ok(f"{_fn.__name__}: nenhum datetime.now() sem fuso",
           not _re_rp.search(r"datetime\.now\(\s*\)", _codigo))
        ok(f"{_fn.__name__}: nenhum date.today() sem fuso",
           not _re_rp.search(r"date\.today\(\s*\)", _codigo))

    # E O FUSO E O DA BASE, e nao um escrito a mao aqui dentro.
    #
    # A guarda olha `agora_local`, e nao mais `get_disponiveis_agora`: o fuso
    # passou a morar num helper so dele, que e o que faz as duas telas darem
    # a MESMA resposta. Escrever "-3" aqui dentro seria a Forma 5 nascendo de
    # novo — duas definicoes do mesmo fuso, discordando no horario de verao.
    _c_ag = _insp_rp.getsource(agora_local)
    ok("o fuso vem de placar_core, e nao de um literal local",
       "_pc.FUSO" in _c_ag and "-3" not in _c_ag)
    # E QUEM PRECISA DA HORA USA O HELPER, nao o datetime cru.
    ok("get_disponiveis_agora usa o helper",
       "agora_local()" in _insp_rp.getsource(get_disponiveis_agora))

    # O COMPORTAMENTO: a data do painel tem de ser a de Brasilia.
    from datetime import datetime as _dt_rp
    _utc = _dt_rp.now(_pc.FUSO).replace(tzinfo=None)
    ok("hoje_local devolve a data de Brasilia",
       hoje_local().isoformat() == _utc.date().isoformat())
    ok("agora_local devolve a hora de Brasilia",
       agora_local().hour == _utc.hour)

    # NENHUM `.today()` NO MODULO INTEIRO, e nao so nas duas telas acima.
    # A guarda antiga olhava `get_disponiveis_agora` e `_secao_status_hoje`;
    # o relatorio do mes (`fim` = hoje) e o seletor de periodo continuavam
    # com o dia do container, que as 21h ja e amanha. Por AST: o comentario
    # que explica o defeito nao e o defeito.
    import ast as _ast_rp
    with open(__file__, encoding="utf-8") as _fh_rp:
        _arv_rp = _ast_rp.parse(_fh_rp.read())
    _todays = [n.lineno for n in _ast_rp.walk(_arv_rp)
               if isinstance(n, _ast_rp.Call)
               and getattr(n.func, "attr", "") == "today"]
    ok(f"nenhum .today() com o dia do container (linhas: {_todays})",
       not _todays)

    # ── A META DE HORAS LÊ O ABONO DE TODO DIA (06/10) ───────────────────
    # Abono e atestado contam como horas trabalhadas (dono). O dia de
    # atestado não tem batida, e o abono dele ficava fora: só os dias com
    # batida guardavam `abono_min`. A entrada no formato que `rhid_api`
    # devolve (`get_registros_diarios`), só a rede é trocada.
    from datetime import date as _date_rh
    _u_rh = sorted(MEMBROS)[0]
    _g_rh = (_rhid.get_persons, _rhid.get_registros_diarios,
             globals()["_rhid_nome_para_trello"])
    _regs_rh = [
        {"data": _date_rh(2026, 9, 1), "batidas": ["09:00", "12:00", "13:00",
                                                   "18:00"],
         "entrada": "09:00", "saida_almoco": "12:00", "volta_almoco": "13:00",
         "saida": "18:00", "minutos_atraso": 0.0, "minutos_trabalhados": 480.0,
         "faltou": False, "saldo_banco": 0.0, "minutos_abonados": 0.0},
        {"data": _date_rh(2026, 9, 2), "batidas": [], "entrada": None,
         "saida_almoco": None, "volta_almoco": None, "saida": None,
         "minutos_atraso": None, "minutos_trabalhados": 0.0, "faltou": True,
         "saldo_banco": 0.0, "minutos_abonados": 480.0}]
    try:
        _rhid.get_persons = lambda: [{"id": 1, "name": "X"}]
        _rhid.get_registros_diarios = lambda a, b, c: (_regs_rh, {})
        globals()["_rhid_nome_para_trello"] = lambda n: _u_rh
        _pm = get_pontualidade_mes(2026, 9)
        ok("o abono do dia de atestado (sem batida) entra nas horas",
           _pm[_u_rh]["abono_total_min"] == 480.0
           and _pm[_u_rh]["minutos_trabalhados"] == 480.0)
        # HOJE NÃO FECHOU (13/10): o dia de hoje fica fora das horas
        # fechadas — trabalhado e abono —, e continua no total do dia.
        _hj = hoje_local()
        _regs_rh.append({"data": _hj, "batidas": ["08:58", "13:00"],
                         "entrada": "08:58", "saida_almoco": "13:00",
                         "volta_almoco": None, "saida": None,
                         "minutos_atraso": 0.0, "minutos_trabalhados": 242.0,
                         "faltou": False, "saldo_banco": 0.0,
                         "minutos_abonados": 30.0})
        # Hoje pode ser FERIADO (25/12): aí a regra «feriado não gera hora»
        # zera o registro de hoje e o teste media o calendário, não a regra
        # do dia fechado. Só nesta conta hoje deixa de ser feriado.
        _g_fer_rh = _pc.nome_do_feriado
        _pc.nome_do_feriado = lambda d: "" if d == _hj else _g_fer_rh(d)
        try:
            _pm2 = get_pontualidade_mes(_hj.year, _hj.month)[_u_rh]
        finally:
            _pc.nome_do_feriado = _g_fer_rh
        ok("as horas de hoje não entram nas horas fechadas",
           _pm2["min_trab_fechado"] == 480.0
           and _pm2["abono_fechado_min"] == 480.0
           and _pm2["minutos_trabalhados"] == 722.0
           and _pm2["abono_total_min"] == 510.0)
        # ── O PONTO PENDENTE (dono, 24/10), pela cadeia ───────────────────
        # Agosto/2026, no formato de `rhid_api.get_registros_diarios`. Mês
        # próprio porque a leitura tem cache por (ano, mês).
        def _rg(d, bat, abono=0.0):
            return {"data": _date_rh(2026, 8, d), "batidas": bat,
                    "entrada": bat[0] if bat else None, "saida_almoco": None,
                    "volta_almoco": None, "saida": None, "minutos_atraso": 0.0,
                    "minutos_trabalhados": 0.0, "faltou": not bat,
                    "saldo_banco": 0.0, "minutos_abonados": abono}
        _regs_ago = [_rg(3, ["09:00", "12:00", "13:00", "18:00"]),   # seg ok
                     _rg(4, []),                                    # ter: falta
                     _rg(5, [], abono=480.0),                       # qua: atestado
                     _rg(6, ["08:50", "12:01", "13:02"]),           # qui: faltou 1
                     _rg(7, ["09:00", "17:00"]),                    # sex: dia direto
                     _rg(8, [])]                                    # sáb
        _rhid.get_registros_diarios = lambda a, b, c: (_regs_ago, {})
        _pend = get_pontualidade_mes(2026, 8)[_u_rh]["pendencias"]
        ok("ponto pendente: falta sem abono e batida ímpar, nada mais",
           [(x["data"], x["tipo"]) for x in _pend]
           == [("2026-08-04", "sem_batida"), ("2026-08-06", "incompleta")])
        # A FOLHA lê o mesmo agosto por intervalo (30/10): os `dias` saem
        # da MESMA conta, um por registro, com a pendência de cada um.
        _limpa = getattr(_pontualidade_rhid_intervalo, "clear", lambda: None)
        _limpa()
        _per = get_ponto_do_periodo(date(2026, 8, 3), date(2026, 8, 8))[0][_u_rh]
        _dd = {d["data"]: d for d in _per["dias"]}
        ok("período: um registro por dia, com batidas, abono, dia útil e pendência",
           len(_per["dias"]) == 6 and _dd["2026-08-04"]["pendencia"] == "sem_batida"
           and _dd["2026-08-05"]["min_abono"] == 480.0 and _dd["2026-08-05"]["pendencia"] == ""
           and _dd["2026-08-06"]["batidas"] == ["08:50", "12:01", "13:02"]
           and not _dd["2026-08-08"]["dia_util"] and _dd["2026-08-03"]["dia_util"])
        ok("período e mês contam igual: as pendências são as mesmas",
           _per["pendencias"] == _pend)
        # limpar_cache_ponto apaga TAMBÉM a leitura por período: sem isso, o
        # botão de recarregar mostraria a folha de 5 minutos atrás.
        _rhid.get_registros_diarios = lambda a, b, c: (_regs_ago[:1], {})
        _velho = len(get_ponto_do_periodo(date(2026, 8, 3), date(2026, 8, 8))[0][_u_rh]["dias"])
        limpar_cache_ponto()
        _novo = len(get_ponto_do_periodo(date(2026, 8, 3), date(2026, 8, 8))[0][_u_rh]["dias"])
        ok("limpar_cache_ponto também limpa a leitura do período", _velho == 6 and _novo == 1)
        # O RECESSO (dono, 30/12): o mesmo agosto com o dia 04 dentro de um
        # periodo coletivo aprovado. Para a META o dia sai como feriado —
        # nao e ponto pendente. A FOLHA segura: o dia guarda o calendario e a
        # pendencia de antes, com a marca `recesso`.
        _rhid.get_registros_diarios = lambda a, b, c: (_regs_ago, {})
        _g_rc = dict(_pc._recesso_cache)
        _pc._recesso_cache.update(ts=float("inf"), dias=frozenset({date(2026, 8, 4)}))
        try:
            limpar_cache_ponto()
            _limpa()
            _pend_rc = get_pontualidade_mes(2026, 8)[_u_rh]["pendencias"]
            limpar_cache_ponto()
            _limpa()
            _per_rc = get_ponto_do_periodo(date(2026, 8, 3), date(2026, 8, 8))[0][_u_rh]
        finally:
            _pc._recesso_cache.clear()
            _pc._recesso_cache.update(_g_rc)
            limpar_cache_ponto()
            _limpa()
        _dd_rc = {d["data"]: d for d in _per_rc["dias"]}
        ok("recesso: dia sem batida no recesso não é ponto pendente da meta",
           [(x["data"], x["tipo"]) for x in _pend_rc] == [("2026-08-06", "incompleta")])
        ok("recesso: a folha segura — o dia guarda dia útil e a pendência de antes",
           _dd_rc["2026-08-04"]["recesso"] is True
           and _dd_rc["2026-08-04"]["dia_util"] is True
           and _dd_rc["2026-08-04"]["pendencia"] == "sem_batida"
           and _dd_rc["2026-08-05"]["recesso"] is False)
        ok("ponto pendente: o dia de hoje ainda não fechou e não é cobrado",
           pendencia_do_dia({"data": hoje_local(), "batidas": ["09:00"]},
                            hoje_local().isoformat(), True) is None)
    finally:
        (_rhid.get_persons, _rhid.get_registros_diarios,
         globals()["_rhid_nome_para_trello"]) = _g_rh

    # DUAS GUARDAS PARA `get_ociosidade_mes`, E ELAS MEDEM COISAS
    # DIFERENTES: a de baixo confere que TODOS os trechos ociosos saem,
    # sem teto; esta confere que a hora abonada sai dos DOIS lados. Um
    # merge de 27/10 trouxe as duas no mesmo lugar — duas guardas sobre
    # uma implementacao nao sao a Forma 5, que e duas IMPLEMENTACOES
    # para a mesma pergunta.
    # ══ get_ociosidade_mes: O ABONO SAI DOS DOIS LADOS ══════════════════
    #
    # `checar_impacto` reprovou o nome: ele e lido por `analise_metas.py`
    # NOVE vezes e nao tinha guarda nenhuma. Esta e a guarda MINIMA — ela
    # cobre as invariantes que o proprio codigo diz serem o ponto, e nao a
    # conta inteira da ociosidade, que e da tela que a escreveu.
    #
    # A INVARIANTE CENTRAL, nas palavras do codigo: a hora abonada "sai dos
    # dois lados, como a pausa pessoal: do tempo ocioso e do denominador.
    # Tirar so do numerador faria o percentual cair duas vezes pela mesma
    # hora". E um percentual que cai duas vezes e numero errado no cartao de
    # alguem.
    #
    # OS DUPLOS SUBSTITUEM SO O QUE VAI A REDE — a RHiD e a planilha. A conta
    # continua sendo a de verdade.
    # `MEMBROS` e um DICIONARIO {username: Nome}, e nao uma lista — a guarda
    # errou isso na primeira escrita, que e o lembrete de sempre: abrir a
    # linha que PRODUZ o valor em vez de supor o tipo dele.
    _g_ab = (globals()["calcular_resumo_mes"],
             globals()["_pontualidade_rhid"], dict(MEMBROS))
    try:
        _u_ab = "bia"
        MEMBROS.clear()
        MEMBROS[_u_ab] = "Bia da Conferencia"
        # O DUPLO COM A FORMA DE VERDADE. A primeira versao tinha so duas
        # chaves e a funcao estourou em `dias_ausentes` — duplo mais pobre
        # que a realidade acusa o inocente, e esta base ja pagou isso quatro
        # vezes. As chaves saem de `calcular_resumo_mes`, que e quem as monta.
        def _resumo_ab(a, m, _u=_u_ab):
            return {_u: {"total_horas_disp": 0.0, "dias_trabalhados": 0,
                         "dias_ausentes": 0, "qtd_atrasos": 0,
                         "qtd_tolerancias": 0, "total_tolerancia_min": 0.0,
                         "total_saiu_cedo_min": 0.0, "atrasos_entrada": [],
                         "atrasos_almoco": [], "detalhes": []}}

        globals()["calcular_resumo_mes"] = _resumo_ab

        # A FOLGA DO DIA e configuravel: aqui ela fica presa no padrao, para o
        # numero do teste nao depender da planilha de ninguem.
        _pc._folga_cache[(2026, 10)] = (float("inf"), float(_pc.PAUSA_PESSOAL_MIN))

        # ── O CAMINHO DE RESERVA: sem linha do tempo, subtracao de totais ──
        #
        # 600 min no relogio, 1 dia, 120 min de abono, 200 min em cartao.
        # A pausa pessoal sai do dia; o abono sai do mesmo lado.
        globals()["_pontualidade_rhid"] = lambda a, m: ({
            _u_ab: {"minutos_trabalhados": 600.0, "dias_trabalhados": 1,
                    "janelas": [], "abono_min": {"2026-10-01": 120.0}}}, {})
        _r_ab = get_ociosidade_mes(2026, 10, {_u_ab: 200})[_u_ab]
        _esperado_ab = 600.0 - _pc.folga_ocio_dia(2026, 10) - 120.0
        ok("sem linha do tempo, o abono sai do DENOMINADOR",
           abs(_r_ab["horas_disp_min"] - _esperado_ab) < 0.01)
        ok("e a ociosidade e o que sobra depois dos cartoes",
           abs(_r_ab["ociosidade_min"] - max(_esperado_ab - 200, 0)) < 0.01)
        # SE O ABONO SO SAISSE DO NUMERADOR, o percentual cairia duas vezes
        # pela mesma hora. Esta linha e a que prova que ele sai dos dois.
        ok("e o percentual bate com os dois lados ja descontados",
           abs(_r_ab["pct_ocioso"]
               - (_r_ab["ociosidade_min"] / _esperado_ab * 100)) < 0.01)

        # ── O ABONO MAIOR QUE O DIA NAO VIRA CREDITO ──────────────────────
        globals()["_pontualidade_rhid"] = lambda a, m: ({
            _u_ab: {"minutos_trabalhados": 100.0, "dias_trabalhados": 1,
                    "janelas": [], "abono_min": {"2026-10-01": 9999.0}}}, {})
        _r2_ab = get_ociosidade_mes(2026, 10, {_u_ab: 0})[_u_ab]
        ok("abono maior que o expediente zera, e nao fica negativo",
           _r2_ab["horas_disp_min"] == 0 and _r2_ab["ociosidade_min"] == 0)
        # E SEM DENOMINADOR NAO SE DIVIDE POR ZERO: o cartao mostraria um
        # erro no lugar do numero de alguem.
        ok("e sem expediente o percentual e zero, e nao explode",
           _r2_ab["pct_ocioso"] == 0)

        # ── A FOLGA DO DIA SAI DA CONFIGURACAO, E NAO DA CONSTANTE ────────
        #
        # Quem ler `PAUSA_PESSOAL_MIN` direto aqui dentro passa a discordar da
        # tela no primeiro mes em que o gestor mudar o numero. Com 90 no lugar
        # de 60, o denominador tem de cair 90.
        globals()["_pontualidade_rhid"] = lambda a, m: ({
            _u_ab: {"minutos_trabalhados": 600.0, "dias_trabalhados": 1,
                    "janelas": [], "abono_min": {}}}, {})
        _pc._folga_cache[(2026, 10)] = (float("inf"), 90.0)
        _r3_ab = get_ociosidade_mes(2026, 10, {_u_ab: 0})[_u_ab]
        ok("a folga do dia vem da configuracao do mes, nao da constante",
           abs(_r3_ab["horas_disp_min"] - (600.0 - 90.0)) < 0.01)
        _pc._folga_cache[(2026, 10)] = (float("inf"), float(_pc.PAUSA_PESSOAL_MIN))
    finally:
        _pc._folga_cache.pop((2026, 10), None)
        (globals()["calcular_resumo_mes"],
         globals()["_pontualidade_rhid"]) = _g_ab[0], _g_ab[1]
        MEMBROS.clear()
        MEMBROS.update(_g_ab[2])

    # TODOS OS TRECHOS OCIOSOS SAEM (27/10). Havia um teto de 60, e o expander
    # dizia "60 trechos" quando havia mais; a linha do tempo individual
    # desenha cada um. Pela função de verdade: o relógio é dublado (é a rede)
    # e os trechos que ela deve devolver são contados por `ociosidade_do_dia`,
    # não escritos à mão.
    _u_oc = sorted(MEMBROS)[0]
    _d_oc = date(2026, 10, 6)
    _F_oc = _pc.FUSO
    _jan_oc = [(datetime(2026, 10, 6, 8, 0, tzinfo=_F_oc),
                datetime(2026, 10, 6, 20, 0, tzinfo=_F_oc))]
    # Um cartão de 3 min a cada 10: buracos de 7 min, 2 além da folga.
    _at_oc = [(_jan_oc[0][0] + timedelta(minutes=10 * i),
               _jan_oc[0][0] + timedelta(minutes=10 * i + 3)) for i in range(72)]
    _esperado_oc = len(_pc.ociosidade_do_dia(_jan_oc, _at_oc)[1])
    _g_oc = (globals()["_pontualidade_rhid"], globals()["calcular_resumo_mes"],
             _pc.abonos_do_dia)
    globals()["_pontualidade_rhid"] = lambda a, m: (
        {_u_oc: {"janelas": [(_d_oc, _jan_oc)], "minutos_trabalhados": 720,
                 "dias_trabalhados": 1}}, {})
    globals()["calcular_resumo_mes"] = lambda a, m: {x: {
        "total_horas_disp": 0, "dias_trabalhados": 0, "dias_ausentes": 0,
        "total_tolerancia_min": 0, "qtd_tolerancias": 0, "qtd_atrasos": 0}
        for x in MEMBROS}
    _pc.abonos_do_dia = lambda *a, **k: []
    try:
        _pc._folga_cache[(2026, 10)] = (float("inf"), 60.0)
        _res_oc = get_ociosidade_mes(2026, 10, {}, {_u_oc: _at_oc})[_u_oc]
        _bur_oc = _res_oc["buracos"]
        # A MESMA CHAMADA COM OUTRA FOLGA: e o que prova que a linha do tempo
        # tambem le a configuracao, e nao a constante.
        _pc._folga_cache[(2026, 10)] = (float("inf"), 0.0)
        _res_oc0 = get_ociosidade_mes(2026, 10, {}, {_u_oc: _at_oc})[_u_oc]
    finally:
        _pc._folga_cache.pop((2026, 10), None)
        (globals()["_pontualidade_rhid"], globals()["calcular_resumo_mes"],
         _pc.abonos_do_dia) = _g_oc
    ok(f"ociosidade: todos os trechos saem, sem teto ({len(_bur_oc)} de {_esperado_oc})",
       _esperado_oc > 60 and len(_bur_oc) == _esperado_oc)
    # O TOTAL DO DIA, CRU, e a soma dos trechos que a propria conta devolveu —
    # nao um numero escrito a mao (Forma 7).
    _cru_oc = sum(b["minutos"] for b in _bur_oc)
    ok("a folga do dia desconta do COBRADO: cru menos a folga",
       abs(_res_oc["ociosidade_min"] - max(_cru_oc - 60.0, 0.0)) < 0.01
       and _cru_oc > 60.0)
    ok("e com folga 0 o cobrado e o cru inteiro (a linha do tempo le a config)",
       abs(_res_oc0["ociosidade_min"] - _cru_oc) < 0.01)
    # `ociosidade_de_hoje` recebe ESTES buracos, os de verdade: o dia pedido
    # soma, qualquer outro dia nao.
    ok("ociosidade_de_hoje soma o dia pedido a partir dos trechos reais",
       abs(_pc.ociosidade_de_hoje(_bur_oc, _d_oc) - _cru_oc) < 0.01
       and _pc.ociosidade_de_hoje(_bur_oc, date(2026, 10, 7)) == 0.0)

    # OCIOSIDADE 2027: O BALDE UNICO (dono, 30/12), pela funcao de verdade.
    # O MESMO dia — 8 min ate o 1o cartao, uma troca de 4 min e 60 min
    # parados no fim (72 min sem cartao) — medido em 2026 e em 2027. So o
    # relogio (rede) e dublado; o esperado de 2027 sai de `ociosidade_do_dia`
    # sem tolerancia, nao de numero escrito a mao.
    _u_27 = sorted(MEMBROS)[0]

    def _dia_27(d):
        _e = datetime(d.year, d.month, d.day, 8, 0, tzinfo=_pc.FUSO)
        _s = datetime(d.year, d.month, d.day, 12, 0, tzinfo=_pc.FUSO)
        return [(_e, _s)], [(_e + timedelta(minutes=8), _e + timedelta(minutes=100)),
                            (_e + timedelta(minutes=104), _s - timedelta(minutes=60))]

    def _medir_27(d):
        _j, _a = _dia_27(d)
        _g27 = (globals()["_pontualidade_rhid"], globals()["calcular_resumo_mes"],
                _pc.abonos_do_dia)
        globals()["_pontualidade_rhid"] = lambda a, m: (
            {_u_27: {"janelas": [(d.isoformat(), _j)], "minutos_trabalhados": 240,
                     "dias_trabalhados": 1, "abono_min": {}}}, {})
        globals()["calcular_resumo_mes"] = lambda a, m: {x: {
            "total_horas_disp": 0, "dias_trabalhados": 0, "dias_ausentes": 0,
            "total_tolerancia_min": 0, "qtd_tolerancias": 0, "qtd_atrasos": 0}
            for x in MEMBROS}
        _pc.abonos_do_dia = lambda *a, **k: []
        try:
            _pc._folga_cache[(d.year, d.month)] = (float("inf"), 60.0)
            return get_ociosidade_mes(d.year, d.month, {}, {_u_27: _a})[_u_27], _j, _a
        finally:
            _pc._folga_cache.pop((d.year, d.month), None)
            (globals()["_pontualidade_rhid"], globals()["calcular_resumo_mes"],
             _pc.abonos_do_dia) = _g27

    _r26, _, _ = _medir_27(date(2026, 12, 30))
    _r27, _j27, _a27 = _medir_27(date(2027, 1, 4))
    _parado_27 = _pc.ociosidade_do_dia(_j27, _a27, 0, 0)[0]
    ok("2026 continua com as tolerancias de 10/5 e a folga de 60: o dia nao gera ocio",
       abs(_r26["ociosidade_min"]) < 0.01 and abs(_r26["ociosidade_maxx_min"]) < 0.01)
    ok("2027: todo minuto parado gasta do balde de 60 (72 parados -> 12 de ocio)",
       abs(_parado_27 - 72) < 0.01
       and abs(_r27["ociosidade_min"] - (_parado_27 - 60)) < 0.01)
    ok("2027: a MAXX tem o balde da metade (72 - 30 = 42)",
       abs(_r27["ociosidade_maxx_min"] - (_parado_27 - 30)) < 0.01)
    ok("2027: a troca curta (4 min) aparece nos trechos, gastando do balde",
       any(abs(b["minutos"] - 4) < 0.01 for b in _r27["buracos"]))

    # O DIA DE HOJE CONTA SO O QUE JA ACONTECEU (dono, 06/11). As 15:01 a
    # ociosidade mostrava 14:59 -> 18:00: tres horas que nao tinham passado.
    from datetime import date as _d_hj, datetime as _dt_hj, time as _t_hj
    _ag_hj = _dt_hj(2026, 11, 6, 15, 1, tzinfo=_pc.FUSO)
    _hj = _d_hj(2026, 11, 6)
    _hm = lambda js: [(a.strftime("%H:%M"), b.strftime("%H:%M")) for a, b in js]
    ok("hoje sem saida: manha e tarde ate AGORA, nunca ate o fim do contrato",
       _hm(_janelas_do_dia(_hj, _t_hj(9, 26), _t_hj(12, 57), _t_hj(14, 59), None,
                           agora=_ag_hj))
       == [("09:26", "12:57"), ("14:59", "15:01")])
    ok("hoje no almoco (saiu e nao voltou): so a manha",
       _hm(_janelas_do_dia(_hj, _t_hj(9, 26), _t_hj(12, 57), None, None, agora=_ag_hj))
       == [("09:26", "12:57")])
    ok("hoje sem almoco batido: da entrada ate agora",
       _hm(_janelas_do_dia(_hj, _t_hj(9, 26), None, None, None, agora=_ag_hj))
       == [("09:26", "15:01")])
    ok("dia passado sem saida continua fora (nao ha agora que o feche)",
       _janelas_do_dia(_d_hj(2026, 11, 5), _t_hj(9, 26), None, None, None,
                       agora=_ag_hj) == [])
    ok("dia fechado continua como era",
       _hm(_janelas_do_dia(_hj, _t_hj(9, 0), _t_hj(12, 0), _t_hj(13, 0), _t_hj(18, 0),
                           agora=_ag_hj)) == [("09:00", "12:00"), ("13:00", "18:00")])

    # ── O 🗑️ DE «JÁ DECIDIDOS» (varredura de 13/11) ─────────────────────
    #
    # `_secao_abatimentos` é lida pelo Painel de Metas (analise_metas.py).
    # O apagar era `if botão: … st.rerun()` — duas passadas por clique, e o
    # erro de `remover_linha` era desenhado na passada que o rerun jogava
    # fora. Agora é callback: o erro vai para "ab_del_erro" e a seção o lê na
    # passada seguinte. A guarda mede os DOIS lados da mesma chave — a do
    # callback e a que a seção lê — e o callback rodando de verdade.
    import sys as _sys_ab
    import types as _types_ab
    _tree_ab = _ast_rp.parse(_insp_rp.getsource(_secao_abatimentos))
    _botoes_del = [
        _n for _n in _ast_rp.walk(_tree_ab)
        if isinstance(_n, _ast_rp.Call) and getattr(_n.func, "attr", "") == "button"
        and any(k.arg == "on_click" and getattr(k.value, "id", "") == "_apagar_abono"
                for k in _n.keywords)]
    _chave_cb = {
        _ast_rp.unparse(k.value.elts[1]) for _n in _botoes_del for k in _n.keywords
        if k.arg == "args" and isinstance(k.value, _ast_rp.Tuple) and len(k.value.elts) == 2}
    _chave_lida = {
        _ast_rp.unparse(_n.args[0]) for _n in _ast_rp.walk(_tree_ab)
        if isinstance(_n, _ast_rp.Call) and getattr(_n.func, "attr", "") == "pop"
        and "session_state" in _ast_rp.unparse(_n.func.value) and _n.args}
    ok("o 🗑️ de «Já decididos» apaga por callback", len(_botoes_del) == 1)
    ok("e a chave de erro do callback é a que a seção lê",
       bool(_chave_cb) and _chave_cb <= _chave_lida)
    ok("e a seção não pede segunda passada (sem st.rerun)",
       not any(isinstance(_n, _ast_rp.Call) and _ast_rp.unparse(_n.func) == "st.rerun"
               for _n in _ast_rp.walk(_tree_ab)))
    _ab_orig = _sys_ab.modules.get("abonos")
    _ss_orig = st.session_state
    try:
        for _res_ab, _espera in (((False, "planilha fora do ar"), "planilha fora do ar"),
                                 ((True, ""), None)):
            _sys_ab.modules["abonos"] = _types_ab.SimpleNamespace(
                remover_linha=lambda linha, _r=_res_ab: _r)
            st.session_state = {}
            _apagar_abono(7, "ab_del_erro")
            ok(f"apagar {'falhando' if _espera else 'dando certo'}: "
               f"erro na chave = {_espera!r}",
               st.session_state.get("ab_del_erro") == _espera)
    finally:
        st.session_state = _ss_orig
        if _ab_orig is None:
            _sys_ab.modules.pop("abonos", None)
        else:
            _sys_ab.modules["abonos"] = _ab_orig
    # ══ ATESTADO APROVADO E FERIADO (dono, 30/11) — PELA CADEIA ═══════════
    # O caso da Beatriz: trechos ociosos em 20/11 (feriado) e em 24-26/11
    # (atestado), com batidas lançadas no ajuste, e as horas do atestado
    # faltando porque a RHiD não abona. Outubro/2026 (12/10 é feriado), com
    # a RHiD no formato de `get_registros_diarios` e a planilha de abonos
    # no formato que `abonos.salvar` grava — `abonos.carregar` de verdade.
    import abonos as _ab_at
    _g_at = (_rhid.get_persons, _rhid.get_registros_diarios,
             globals()["_rhid_nome_para_trello"], _ab_at._aba,
             globals()["calcular_resumo_mes"], dict(MEMBROS))

    def _rg_at(dia, bat, trab=0.0, abono=0.0):
        cheio = len(bat) == 4
        return {"data": date(2026, 10, dia), "batidas": bat,
                "entrada": bat[0] if bat else None,
                "saida_almoco": bat[1] if cheio else None,
                "volta_almoco": bat[2] if cheio else None,
                "saida": bat[3] if cheio else None, "minutos_atraso": 0.0,
                "minutos_trabalhados": trab, "faltou": not bat,
                "saldo_banco": 0.0, "minutos_abonados": abono}
    _lanc = ["09:00", "13:30", "14:30", "18:00"]      # batida lançada no ajuste
    _regs_at = [_rg_at(9, _lanc, 480.0),              # sexta: dia normal
                _rg_at(12, _lanc, 480.0),             # feriado com batida
                _rg_at(13, _lanc, 0.0),               # atestado, batida lançada
                _rg_at(14, []),                       # atestado, sem batida
                _rg_at(15, []),                       # atestado PENDENTE
                _rg_at(16, _lanc, 0.0, abono=480.0)]  # a RHiD abonou o dia
    _linhas_ab = [
        {"data": f"2026-10-{d}", "data_fim": f"2026-10-{d}", "inicio": "09:00",
         "fim": "10:00", "motivo": "atestado", "tipo": "parada", "user": "bia",
         "status": st_, "assunto": "falta"}
        for d, st_ in ((13, "aprovado"), (14, "aprovado"), (15, "pendente"))]

    class _AbaAt:
        def get_all_records(self):
            return [dict(x) for x in _linhas_ab]
    try:
        MEMBROS.clear()
        MEMBROS["bia"] = "Bia"
        _rhid.get_persons = lambda: [{"id": 1, "name": "Bia"}]
        _rhid.get_registros_diarios = lambda a, b, c: (_regs_at, {})
        globals()["_rhid_nome_para_trello"] = lambda n: "bia"
        _ab_at._aba = lambda: _AbaAt()
        _ab_at.carregar.clear()       # `carregar` guarda 5 min (abonos.py:216)
        globals()["calcular_resumo_mes"] = lambda a, m: {"bia": {
            "total_horas_disp": 0.0, "dias_trabalhados": 0, "dias_ausentes": 0,
            "qtd_atrasos": 0, "qtd_tolerancias": 0, "total_tolerancia_min": 0.0,
            "total_saiu_cedo_min": 0.0, "atrasos_entrada": [],
            "atrasos_almoco": [], "detalhes": []}}
        limpar_cache_ponto()
        _p_at = _pontualidade_rhid(2026, 10)[0]["bia"]
        _dd_at = {d["data"]: d for d in _p_at["dias"]}
        _jd = sorted(str(d) for d, _j in _p_at["janelas"])
        ok("atestado: feriado e dia de atestado aprovado ficam fora das janelas",
           # o 16 (abonado PELA RHiD) fica: ele sai na ociosidade, abaixo
           _jd == ["2026-10-09", "2026-10-16"])
        ok("atestado aprovado fecha a jornada: com batida lançada (0 trab) e sem batida",
           _dd_at["2026-10-13"]["min_abono"] == 480.0
           and _dd_at["2026-10-14"]["min_abono"] == 480.0
           and _dd_at["2026-10-14"]["pendencia"] == "")
        ok("atestado PENDENTE não abona nada — e o dia sem batida segue pendente",
           _dd_at["2026-10-15"]["min_abono"] == 0.0
           and _dd_at["2026-10-15"]["pendencia"] == "sem_batida")
        ok("atestado: as horas do mês somam trabalho + abono, sem contar duas vezes",
           _p_at["abono_total_min"] == 480.0 * 3
           and _p_at["minutos_trabalhados"] == 480.0)
        # 04/12: o feriado com batida lançada (o 20/11 do dono) NÃO soma —
        # antes somava 8h, e a Myrella «bateu» 100% de horas com uma falta.
        ok("feriado com batida lançada: 0 trabalhado no dia e no mês (só o 09/10 soma)",
           _dd_at["2026-10-12"]["min_trab"] == 0.0 and _dd_at["2026-10-12"]["min_abono"] == 0.0
           and _p_at["min_trab_fechado"] == 480.0)
        _o_at = get_ociosidade_mes(2026, 10, {}, {"bia": []})["bia"]
        _dias_oc = sorted({str(b["data"]) for b in _o_at["buracos"]})
        ok("ociosidade: só o dia normal tem trechos — nem feriado, nem atestado, "
           "nem o dia que a RHiD abonou inteiro",
           _dias_oc == ["2026-10-09"])
        # O RECESSO NA FONTE (Triagem, 01/01/2027) e o fim de semana dentro
        # do período: dezembro/2026, o recesso real (período 24/12–03/01,
        # 00:00–23:59, aprovado, sem dono) e um atestado de 18 a 20/12 que
        # atravessa o sábado e o domingo. Dia que não é útil não abona: as
        # 8h entravam como CRÉDITO no banco.
        def _rg_dz(dia, bat, trab=0.0):
            r = _rg_at(1, bat, trab)
            r["data"] = date(2026, 12, dia)
            return r
        _regs_at[:] = [_rg_dz(18, []), _rg_dz(19, []), _rg_dz(20, []),
                       _rg_dz(23, _lanc, 480.0), _rg_dz(26, []), _rg_dz(28, []),
                       _rg_dz(29, _lanc, 240.0)]
        _linhas_ab[:] = [
            {"data": "2026-12-18", "data_fim": "2026-12-20", "inicio": "00:00",
             "fim": "23:59", "motivo": "atestado", "tipo": "periodo", "user": "bia",
             "status": "aprovado", "assunto": "falta"},
            {"data": "2026-12-24", "data_fim": "2027-01-03", "inicio": "00:00",
             "fim": "23:59", "motivo": "Recesso", "tipo": "periodo", "user": "",
             "status": "aprovado", "assunto": "ociosidade"}]
        _ab_at.carregar.clear()
        limpar_cache_ponto()
        _p_dz = _pontualidade_rhid(2026, 12)[0]["bia"]
        _dd_dz = {d["data"]: d for d in _p_dz["dias"]}
        ok("recesso aprovado: o dia útil sem batida fecha a jornada, sem pendência, e "
           "quem bateu meio dia ganha só o que faltou",
           _dd_dz["2026-12-28"]["min_abono"] == 480.0 and _dd_dz["2026-12-28"]["coletivo"]
           and _dd_dz["2026-12-28"]["pendencia"] == ""
           and _dd_dz["2026-12-29"]["min_abono"] == 240.0
           and not _dd_dz["2026-12-23"]["coletivo"])
        ok("atestado e recesso não abonam sábado nem domingo (seria crédito no banco)",
           _dd_dz["2026-12-18"]["min_abono"] == 480.0
           and _dd_dz["2026-12-19"]["min_abono"] == 0.0
           and _dd_dz["2026-12-20"]["min_abono"] == 0.0
           and _dd_dz["2026-12-26"]["min_abono"] == 0.0
           and _p_dz["abono_total_min"] == 480.0 * 2 + 240.0)
        _o_dz = get_ociosidade_mes(2026, 12, {}, {"bia": []})["bia"]
        # A ociosidade já tirava o recesso pelo caminho dela (`abonos_do_dia`,
        # assunto ociosidade, sem dono): o dia não precisa de marca aqui.
        ok("recesso: o dia coletivo com batida não vira ociosidade",
           sorted({str(b["data"]) for b in _o_dz["buracos"]}) == ["2026-12-23"])
    finally:
        (_rhid.get_persons, _rhid.get_registros_diarios,
         globals()["_rhid_nome_para_trello"], _ab_at._aba,
         globals()["calcular_resumo_mes"], _m_at) = _g_at
        MEMBROS.clear()
        MEMBROS.update(_m_at)
        limpar_cache_ponto()
        _ab_at.carregar.clear()

    print("\nfalhas:", falhas)
    # O CODIGO DE SAIDA. Sem ele, quem le `returncode` ve este modulo como
    # aprovado SEMPRE — e o `checar_mutacao` le exatamente isso. Era assim
    # que as entradas apontadas para ca ficavam verdes por acidente.
    import sys as _sys_saida
    _sys_saida.exit(1 if falhas else 0)
