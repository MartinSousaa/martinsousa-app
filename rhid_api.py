"""
rhid_api.py — Cliente da API RHiD (ControlID) para MS Studio

Endpoints utilizados:
  POST /login            → obtém accessToken (JWT)
  GET  /person           → lista colaboradores
  GET  /person/{id}      → detalhes de um colaborador
  GET  /apuracao_ponto   → apuração de ponto por período e pessoa

Autenticação: Bearer Token no header Authorization.
Token armazenado em st.session_state; renovado automaticamente ao expirar.
"""

import streamlit as st
import requests
from datetime import datetime, timedelta
from typing import Optional

BASE_URL = "https://rhid.com.br/v2/api.svc"
TOKEN_TTL_MIN = 50  # JWT RHiD expira ~60 min; renova aos 50 min


# ── Configuração ────────────────────────────────────────────────────────────────

def _crono(rotulo, seg, detalhe=""):
    """Registra quanto custou uma ida a RHiD. Nunca derruba a leitura."""
    try:
        import cronometro
        cronometro.marcar(rotulo, seg, detalhe)
    except Exception:
        pass


def _cfg() -> dict:
    """Lê credenciais de st.secrets['rhid'] com fallback para defaults vazios."""
    try:
        s = st.secrets["rhid"]
        return {
            "email":    s.get("email",    ""),
            "password": s.get("password", ""),
            "domain":   s.get("domain",   ""),
        }
    except Exception:
        return {"email": "", "password": "", "domain": ""}


# ── Gestão de token ─────────────────────────────────────────────────────────────

def _token_valido() -> bool:
    exp = st.session_state.get("rhid_token_exp")
    return bool(exp and datetime.now() < exp)


def get_token() -> Optional[str]:
    """Retorna token válido (do cache ou faz novo login)."""
    if _token_valido():
        return st.session_state["rhid_token"]

    cfg = _cfg()
    if not cfg["email"]:
        return None

    token, erro, de_rede = login(cfg)
    if token:
        st.session_state["rhid_token"]     = token
        st.session_state["rhid_token_exp"] = datetime.now() + timedelta(minutes=TOKEN_TTL_MIN)
        return token
    st.session_state["rhid_login_error"] = erro
    if de_rede:
        st.session_state.pop("rhid_token", None)
        st.session_state.pop("rhid_token_exp", None)
    return None


def login(cfg=None, post=None):
    """(token, erro, erro_de_rede). O login em si, SEM session_state.

    Separado de `get_token` (30/12) para a conferência diária das integrações
    (`saude_integracoes.py`) poder testar a RHiD de dentro de uma thread, onde
    `st.session_state` não se lê (CLAUDE.md, Forma 6). Uma resposta só para
    "o login da RHiD funciona?": `get_token` chama esta mesma função.
    """
    cfg = cfg if cfg is not None else _cfg()
    if not cfg.get("email"):
        return ("", "RHiD sem credenciais", False)
    post = post or requests.post
    try:
        resp = post(
            f"{BASE_URL}/login",
            json={
                "email":    cfg["email"],
                "password": cfg["password"],
                "domain":   cfg["domain"],
                "system":   "rhid",
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.RequestException as e:
        return ("", str(e), True)

    # accessToken pode estar direto ou dentro de listCustomer[0]
    token = data.get("accessToken", "")
    if not token:
        customers = data.get("listCustomer") or []
        if customers:
            token = customers[0].get("accessToken", "")
    if token:
        return (token, "", False)
    # Login sem token — erro retornado pela API
    return ("", data.get("error", "Login retornou sem token"), False)


def _headers() -> dict:
    token = get_token()
    if not token:
        raise ValueError("Token RHiD indisponível — verifique credenciais em st.secrets['rhid']")
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def invalidar_token():
    """Força novo login na próxima chamada."""
    st.session_state.pop("rhid_token", None)
    st.session_state.pop("rhid_token_exp", None)


# ── Endpoints ──────────────────────────────────────────────────────────────────

@__import__("pre_leitura").copia(300)
def get_persons() -> list[dict]:
    """
    Retorna lista de colaboradores cadastrados na RHiD.
    Tenta múltiplas variações de endpoint/parâmetros.
    Cache de 5 minutos.
    """
    endpoints = [
        # (url_suffix, params)
        ("/person",    {"start": 0, "length": 500}),
        ("/person",    {}),
        ("/persons",   {"start": 0, "length": 500}),
        ("/employee",  {"start": 0, "length": 500}),
        ("/collaborator", {}),
    ]
    last_err = "Nenhuma tentativa realizada"
    for suffix, params in endpoints:
        try:
            resp = requests.get(
                f"{BASE_URL}{suffix}",
                headers=_headers(),
                params=params,
                timeout=15,
            )
            if resp.status_code == 500:
                last_err = f"500 em {suffix}"
                continue
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict):
                for key in ("records", "data", "persons", "colaboradores", "items", "content"):
                    if key in data and isinstance(data[key], list) and data[key]:
                        return data[key]
                vals = list(data.values())
                flat = []
                for v in vals:
                    if isinstance(v, list):
                        flat.extend(v)
                    elif isinstance(v, dict):
                        flat.append(v)
                if flat:
                    return flat
            elif isinstance(data, list) and data:
                return data
            last_err = f"Sem dados em {suffix} (status {resp.status_code})"
        except Exception as e:
            last_err = str(e)
    return []


def get_apuracao(data_ini: str, data_final: str, id_person: int) -> Optional[dict]:
    """
    Retorna apuração de ponto de um colaborador num período.

    Parâmetros:
      data_ini, data_final: 'yyyy-MM-dd'  (intervalo máx. 90 dias)
      id_person: id numérico da pessoa na RHiD

    Retorno: dict com os dados (estrutura depende da versão da API),
             ou None em caso de erro.
    """
    try:
        import time as _t_crono
        _t0_crono = _t_crono.perf_counter()
        resp = requests.get(
            f"{BASE_URL}/apuracao_ponto",
            headers=_headers(),
            params={
                "dataIni":   data_ini,
                "dataFinal": data_final,
                "idPerson":  id_person,
            },
            timeout=20,
        )
        _crono("RHiD: apuração", _t_crono.perf_counter() - _t0_crono,
               f"pessoa {id_person}")
        resp.raise_for_status()
        try:
            data = resp.json()
            # Se a API retornar uma string JSON (ex.: "null", "[]", ou texto puro)
            if isinstance(data, dict):
                return data
            if isinstance(data, list):
                return {"records": data, "_status": resp.status_code}
            # A RHiD pode retornar a lista serializada como string JSON dupla
            if isinstance(data, str):
                import json as _json
                try:
                    inner = _json.loads(data)
                    if isinstance(inner, list):
                        return {"records": inner, "_status": resp.status_code}
                    if isinstance(inner, dict):
                        return inner
                except (ValueError, TypeError):
                    pass
            # Outro tipo primitivo — preserva raw para debug
            return {"_raw": str(data), "_status": resp.status_code}
        except ValueError:
            # Resposta não é JSON (ex.: string pura ou CSV)
            return {"_raw": resp.text, "_status": resp.status_code}
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 401:
            invalidar_token()
        return None
    except Exception:
        return None


def get_person(id_person: int) -> Optional[dict]:
    """Retorna dados completos de um colaborador pelo ID."""
    try:
        resp = requests.get(
            f"{BASE_URL}/person/{id_person}",
            headers=_headers(),
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


# ── Utilitários de parse ────────────────────────────────────────────────────────

def parse_horario(valor: Optional[str]) -> Optional[datetime]:
    """
    Tenta parsear um horário retornado pela API no formato HH:MM, HH:MM:SS
    ou ISO 8601 completo.
    """
    if not valor:
        return None
    formatos = ["%H:%M:%S", "%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"]
    for fmt in formatos:
        try:
            return datetime.strptime(valor.strip(), fmt)
        except ValueError:
            pass
    return None


def minutos_entre(t1: Optional[datetime], t2: Optional[datetime]) -> float:
    """Diferença em minutos (t2 - t1). Retorna 0 se inválido."""
    if not t1 or not t2:
        return 0.0
    return max((t2 - t1).total_seconds() / 60, 0.0)


def fmt_horas(minutos: float) -> str:
    """Formata minutos em 'Xh Ymin'."""
    if minutos <= 0:
        return "—"
    h  = int(minutos // 60)
    m  = int(minutos % 60)
    if h > 0 and m > 0:
        return f"{h}h {m:02d}min"
    elif h > 0:
        return f"{h}h"
    return f"{m}min"


def _para_float(valor, padrao=0.0):
    """Numero da RHiD, ou o padrao. Campo ausente vem None; campo vazio vem "". """
    try:
        return float(valor)
    except (TypeError, ValueError):
        return padrao


def fmt_banco(minutos: float) -> str:
    """Formata saldo do banco de horas com sinal: '+2h15min' ou '-30min'. Retorna '0' se zerado."""
    if minutos == 0:
        return "0"
    sinal = "+" if minutos > 0 else "-"
    return f"{sinal}{fmt_horas(abs(minutos))}"


# ── Batidas diárias (fonte oficial de pontualidade) ───────────────────────────
# A equipe registra ponto SOMENTE no relógio físico — nunca pelo Studio. Então a
# pontualidade tem que sair daqui, não da planilha.
#
# O nome dos campos varia entre versões da RHiD, e não dá para descobrir sem ver
# a resposta real. Por isso a normalização tenta todas as variações conhecidas e
# devolve, junto, as chaves cruas do primeiro registro: se nenhuma bater, o
# diagnóstico mostra o que veio em vez de devolver zero em silêncio.

_CAMPOS_LISTA_BATIDAS = (
    # A apuracao da RHiD entrega as batidas do dia em listAfdtManutencao: uma
    # lista de itens com "hora" (a batida real) e "horaPrevista" (a escala).
    # Vem PRIMEIRO porque e o campo que a RHiD de fato preenche — colunaMix1..4
    # chegam zeradas, e por isso nenhuma batida era reconhecida.
    #
    # listAfdtExcluidos fica de fora de proposito: sao as marcacoes que a propria
    # RHiD descartou do calculo (a coluna "Exclusoes" da tela).
    "listAfdtManutencao", "listAfdt", "listAfdtOriginal", "listAfd",
    "batidas", "marcacoes", "marcacoesDia", "pontos", "horarios",
    "apontamentos", "registrosPonto", "punches", "clockings",
)
_CAMPOS_DATA = ("dateTimeStr", "date", "data", "dia", "dataStr", "dataRegistro")
_CAMPOS_HORA = ("hora", "horario", "time", "dateTime", "marcacao", "batida",
                "valor", "value", "horaMarcacao")
_SEQUENCIAS_ENTRADA_SAIDA = (
    # A apuração da RHiD traz as quatro marcações em "colunaMix" — é o que a
    # tela mostra como Ent.1 / Saí.1 / Ent.2 / Saí.2.
    ("colunaMix1", "colunaMix2", "colunaMix3", "colunaMix4"),
    ("mix1", "mix2", "mix3", "mix4"),
    ("entrada1", "saida1", "entrada2", "saida2"),
    ("entrada", "saidaAlmoco", "voltaAlmoco", "saida"),
    ("entrada", "saida_almoco", "volta_almoco", "saida"),
    ("e1", "s1", "e2", "s2"),
)


def _extrair_hhmm(valor) -> Optional[str]:
    """Extrai 'HH:MM' de string, timestamp ou dict aninhado. None se não der."""
    if valor is None:
        return None
    if isinstance(valor, dict):
        for c in _CAMPOS_HORA:
            if c in valor:
                achou = _extrair_hhmm(valor[c])
                if achou:
                    return achou
        return None
    # A RHiD entrega as marcacoes como NUMERO no formato HHMM — 900.0 para 09:00,
    # 1330.0 para 13:30. Sem este caso, colunaMix1..4 (que sao float) viravam
    # "900.0" e nenhum formato batia: as batidas existiam e eram descartadas.
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        n = int(valor)
        if n <= 0:
            return None
        h, m = divmod(n, 100)
        return f"{h:02d}:{m:02d}" if 0 <= h <= 23 and 0 <= m <= 59 else None

    texto = str(valor).strip()
    if not texto:
        return None
    # "2026-08-25T08:59:00" / "2026-08-25 08:59" → pega a parte da hora
    if "T" in texto or " " in texto:
        texto = texto.replace("T", " ").split(" ")[-1]
    # "900" → 09:00 · "1330" → 13:30 · "085900" → 08:59
    if texto.replace(".0", "").isdigit() and "." in texto:
        texto = texto.split(".")[0]
    if texto.isdigit() and len(texto) in (3, 4, 6):
        if len(texto) == 3:
            texto = "0" + texto
        h, m = int(texto[:2]), int(texto[2:4])
        return f"{h:02d}:{m:02d}" if 0 <= h <= 23 and 0 <= m <= 59 else None
    partes = texto.split(":")
    if len(partes) >= 2 and partes[0].isdigit() and partes[1][:2].isdigit():
        h, m = int(partes[0]), int(partes[1][:2])
        if 0 <= h <= 23 and 0 <= m <= 59:
            return f"{h:02d}:{m:02d}"
    return None


def _varrer_horarios(obj, caminho="", achados=None, profundidade=0):
    """Procura horários em QUALQUER nível — dentro de listas e dicionários.

    A varredura anterior só olhava os valores do primeiro nível, então uma lista
    de marcações (que é como APIs de ponto costumam entregar) passava batido: o
    único campo com hora que aparecia era o horário contratual.
    """
    if achados is None:
        achados = []
    if profundidade > 4 or len(achados) >= 40:
        return achados

    if isinstance(obj, dict):
        for k, v in obj.items():
            _varrer_horarios(v, f"{caminho}.{k}" if caminho else str(k),
                             achados, profundidade + 1)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj[:8]):
            _varrer_horarios(v, f"{caminho}[{i}]", achados, profundidade + 1)
    else:
        nome = caminho.split(".")[-1].split("[")[0]
        if _campo_de_marcacao(nome):
            hora = _extrair_hhmm(obj)
            if hora:
                achados.append(f"{caminho} = {obj!r} → {hora}")
    return achados


# Nomes de campo que de fato guardam marcação de ponto. Sem esta lista, qualquer
# número inteiro do registro virava "horário": paginas=1 lido como 00:01,
# idPerson=3 como 00:03, dsrConsideradoMinutos=440 como 04:40. O diagnóstico
# enchia de lixo e escolhia o dia errado para mostrar.
_PREFIXOS_MARCACAO = ("colunamix", "mix", "entrada", "saida", "saída",
                      "hora", "batida", "marcacao", "marcação", "ponto")


def _campo_de_marcacao(chave) -> bool:
    k = str(chave).lower()
    if k.startswith("date") or k in ("data", "dia", "diafechamento"):
        return False
    return any(k.startswith(p) for p in _PREFIXOS_MARCACAO)


def _e_marcacao(chave, valor) -> bool:
    """Se este campo guarda um horário de batida.

    Exige duas coisas: o NOME parecer de marcação e o valor virar horário
    plausível. Só o valor não basta — metade dos inteiros de um registro de ponto
    vira hora se convertida sem critério.
    """
    if not _campo_de_marcacao(chave):
        return False
    return bool(_extrair_hhmm(valor))


def _extrair_data(reg: dict):
    """date do registro diário, ou None."""
    from datetime import datetime as _dt
    for c in _CAMPOS_DATA:
        v = reg.get(c)
        if not v:
            continue
        t = str(v)
        try:
            if len(t) == 8 and t.isdigit():        # "20260825"
                return _dt.strptime(t, "%Y%m%d").date()
            if "/" in t[:10]:                       # "25/08/2026"
                return _dt.strptime(t[:10], "%d/%m/%Y").date()
            return _dt.fromisoformat(t[:10]).date()
        except (ValueError, TypeError):
            continue
    return None


# Hora abonada, como a RHiD a devolve.
#
# Ela nao tem hora de inicio e fim: e um TOTAL do dia, do mesmo jeito que
# totalHorasTrabalhadas. Por isso o abono sai do total ocioso do dia, e nao de
# um pedaco especifico da linha do tempo — nao ha como saber qual pedaco foi.
#
# Sem documentacao da API, os nomes sao tentados em ordem, como ja se faz com
# minutosAtraso. O nome que respondeu vai para o diagnostico da tela de Ponto:
# se a RHiD trocar o campo, a tela diz qual foi usado em vez de voltar a zero
# em silencio.
_CAMPOS_ABONO = (
    "totalHorasAbonadas", "horasAbonadas", "totalAbono", "totalAbonos",
    "minutosAbonados", "abonoMinutos", "abono", "totalHorasAbono",
)

ULTIMA_ORIGEM_ABONO = {"campo": ""}


def _minutos_abonados(reg: dict):
    """Minutos abonados no dia, pelo primeiro campo que a RHiD trouxer."""
    for campo in _CAMPOS_ABONO:
        if campo not in reg:
            continue
        valor = _para_float(reg.get(campo), 0.0)
        if valor > 0:
            ULTIMA_ORIGEM_ABONO["campo"] = campo
            return valor
    return 0.0


def _extrair_marcacoes(reg: dict):
    """As quatro marcações do dia: (entrada, saída almoço, volta almoço, saída).

    A tela da RHiD chama de Ent.1 / Saí.1 / Ent.2 / Saí.2. Os campos nomeados vêm
    ANTES de qualquer lista de batidas: a RHiD também devolve as marcações
    excluídas do cálculo (coluna "Exclusões"), e uma lista crua misturaria as
    duas coisas. Dia de "Folga" ou "Justif" não tem horário e volta tudo None.
    """
    for sequencia in _SEQUENCIAS_ENTRADA_SAIDA:
        valores = [_extrair_hhmm(reg.get(c)) for c in sequencia]
        if any(valores):
            return tuple(valores)

    # Sem campos nomeados: usa a lista de batidas na ordem do relógio.
    horas = _extrair_batidas(reg)
    # DUAS batidas e o dia inteiro: entrada e saida, sem almoco. Encaixar a
    # segunda como "saida para o almoco" deixava o dia sem hora de saida, e o
    # calculo de ociosidade descartava o dia todo. Acontece quando alguem sai
    # mais cedo — foi embora antes do almoco, ou nao voltou dele.
    if len(horas) == 2:
        return (horas[0], None, None, horas[1])
    horas = horas + [None] * 4
    return tuple(horas[:4])


def marcacoes_do_registro(reg: dict):
    """As quatro marcacoes de um registro diario ja apurado pela RHiD.

    Versao publica de _extrair_marcacoes, para a tela de ponto poder mostrar as
    batidas do dia. A apuracao da RHiD so preenche totalHorasTrabalhadas quando
    fecha o dia; as batidas, essas, chegam assim que o relogio registra.
    Passa pelo mesmo filtro de `get_registros_diarios`: a saida prevista de
    hoje viraria horas trabalhadas que ainda nao aconteceram (06/11).
    """
    return sem_batida_no_futuro(_extrair_data(reg), _extrair_marcacoes(reg))


def minutos_das_marcacoes(marc):
    """Minutos trabalhados a partir de (ent, sai_almoco, volta_almoco, saida).

    Conta os pares que existirem: manha, tarde, ou o dia direto quando so ha
    entrada e saida. Devolve 0.0 quando nao da para fechar nenhum par — meio
    par nao vira hora trabalhada por chute.
    """
    ent, sai_alm, volta_alm, saida = (list(marc) + [None] * 4)[:4]
    total = 0.0
    if ent and sai_alm:
        total += minutos_entre(parse_horario(ent), parse_horario(sai_alm))
    if volta_alm and saida:
        total += minutos_entre(parse_horario(volta_alm), parse_horario(saida))
    if not total and ent and saida and not sai_alm and not volta_alm:
        total = minutos_entre(parse_horario(ent), parse_horario(saida))
    return max(total, 0.0)


# De qual campo sairam as batidas na ultima leitura. O diagnostico mostra isso:
# se a RHiD mudar o nome da lista, a tela diz qual campo foi usado em vez de
# voltar a zero em silencio.
ULTIMA_ORIGEM_BATIDAS = {"campo": ""}


def _sem_repetidos(horas):
    """Remove batida duplicada mantendo a ordem — a RHiD repete a mesma hora
    quando o registro passou por manutencao."""
    vistas, saida = set(), []
    for h in horas:
        if h not in vistas:
            vistas.add(h)
            saida.append(h)
    return saida


def _extrair_batidas(reg: dict) -> list[str]:
    """Horários de marcação do dia, em ordem, como 'HH:MM'."""
    for campo in _CAMPOS_LISTA_BATIDAS:
        bruto = reg.get(campo)
        if isinstance(bruto, list) and bruto:
            horas = [h for h in (_extrair_hhmm(b) for b in bruto) if h]
            if horas:
                ULTIMA_ORIGEM_BATIDAS["campo"] = campo
                return _sem_repetidos(sorted(horas))
        if isinstance(bruto, str) and bruto.strip():
            # "08:59, 12:01, 13:00, 18:02" ou "08:59 12:01 13:00 18:02"
            pedacos = bruto.replace(";", ",").replace(" ", ",").split(",")
            horas = [h for h in (_extrair_hhmm(p) for p in pedacos) if h]
            if horas:
                return sorted(horas)

    return []


def sem_batida_no_futuro(dia, marcacoes, agora=None):
    """As marcações do dia sem as que ainda não aconteceram. Pura (com `agora`).

    06/11, 15:01: a ociosidade de uma colaboradora mostrou o trecho 14:59 →
    18:00 — três horas que ainda nem tinham passado. O dia só entra na conta
    com hora de saída (`relogio_ponto._janelas_do_dia`), então a RHiD entregou
    18:00 como saída de um dia em aberto — o mais provável é o horário PREVISTO
    da escala, mas o registro cru só existe no Railway e não foi visto.

    Seja qual for o campo, batida no futuro não existe. Ela sai AQUI, onde todo
    leitor da RHiD passa (ociosidade, atraso, tela de ponto), e não num deles.
    Sem a saída, o dia de hoje espera a pessoa bater o ponto — a regra que já
    valia. Dois minutos de folga para relógio da RHiD adiantado.
    """
    if not dia:
        return tuple(marcacoes)
    if agora is None:
        import placar_core as _pc
        agora = datetime.now(_pc.FUSO)
    if dia != agora.date():
        return tuple(marcacoes)
    lim = agora + timedelta(minutes=2)
    teto = lim.strftime("%H:%M") if lim.date() == dia else "23:59"
    return tuple(m if (not m or m <= teto) else None for m in marcacoes)


def get_registros_diarios(data_ini: str, data_final: str, id_person: int):
    """Registros diários de ponto de uma pessoa, normalizados.

    Devolve (lista, diagnostico). Cada item:
      {"data": date, "batidas": ["08:59", ...],
       "entrada"/"saida_almoco"/"volta_almoco"/"saida": "HH:MM"|None,
       "minutos_atraso": float|None, "minutos_trabalhados": float, "faltou": bool}

    O diagnóstico diz o que aconteceu quando a lista vem vazia — nunca devolve
    silêncio: {"erro": str|None, "registros_brutos": int, "com_batidas": int,
    "chaves_exemplo": [str]}.
    """
    diag = {"erro": None, "registros_brutos": 0, "com_batidas": 0,
            "chaves_exemplo": [], "campos_com_hora": [],
            "data_amostra": "", "todos_os_campos": []}

    apuracao = get_apuracao(data_ini, data_final, id_person)
    if not apuracao:
        diag["erro"] = "A RHiD não respondeu à apuração de ponto."
        return [], diag
    if apuracao.get("_raw"):
        diag["erro"] = f"Resposta não reconhecida da RHiD: {str(apuracao['_raw'])[:120]}"
        return [], diag

    brutos = apuracao.get("registros", apuracao.get("records", apuracao.get("data", [])))
    if not isinstance(brutos, list):
        brutos = [apuracao] if isinstance(apuracao, dict) else []
    diag["registros_brutos"] = len(brutos)
    if brutos and isinstance(brutos[0], dict):
        diag["chaves_exemplo"] = sorted(brutos[0].keys())
        # Em vez de despejar o JSON inteiro (que fica cortado na tela e não cabe
        # numa captura), procura sozinho os campos que CONTÊM horário. É o que
        # falta saber: o nome do campo não diz nada se o formato for outro.
        # Domingo e folga nao tem batida: mostrar um deles como exemplo nao diz
        # nada. Prefere o dia com mais horas trabalhadas.
        def _trabalhado(r):
            if r.get("folga") or r.get("faltaDiaInteiro"):
                return -1
            try:
                return float(r.get("totalHorasTrabalhadas") or 0)
            except (TypeError, ValueError):
                return 0

        _amostra, _melhor, _horas = None, (-2, -1), []
        for _r in brutos:
            if not isinstance(_r, dict):
                continue
            _h = _varrer_horarios(_r)
            _nota = (_trabalhado(_r), len(_h))
            if _nota > _melhor:
                _melhor, _amostra, _horas = _nota, _r, _h
        if _amostra is not None:
            diag["campos_com_hora"] = _horas[:20]
            diag["data_amostra"] = str(_amostra.get("dateTimeStr")
                                       or _amostra.get("date") or "?")[:20]
            # Todos os campos do dia, com o tipo — se nenhum horário aparecer, é
            # daqui que sai a próxima pista.
            diag["todos_os_campos"] = [
                f"{k}: {type(v).__name__}"
                + (f"[{len(v)}]" if isinstance(v, (list, dict)) else "")
                for k, v in sorted(_amostra.items())
            ]

    saida = []
    for reg in brutos:
        if not isinstance(reg, dict):
            continue
        marcacoes = sem_batida_no_futuro(_extrair_data(reg), _extrair_marcacoes(reg))
        batidas = [m for m in marcacoes if m]
        if batidas:
            diag["com_batidas"] += 1
        atraso = reg.get("minutosAtraso", reg.get("atraso", reg.get("lateMinutes")))
        try:
            atraso = float(atraso) if atraso is not None else None
        except (TypeError, ValueError):
            atraso = None
        try:
            trabalhados = float(reg.get("totalHorasTrabalhadas",
                                        reg.get("horasTrabalhadas",
                                        reg.get("workedMinutes", 0))) or 0)
        except (TypeError, ValueError):
            trabalhados = 0.0
        saida.append({
            "data": _extrair_data(reg),
            "batidas": batidas,
            "entrada":      marcacoes[0],
            "saida_almoco": marcacoes[1],
            "volta_almoco": marcacoes[2],
            "saida":        marcacoes[3],
            "minutos_atraso": atraso,
            "minutos_trabalhados": trabalhados,
            "faltou": bool(int(reg.get("faltasDiasInteiro", reg.get("ausente", 0)) or 0)),
            # Saldo do banco de horas no fim do dia, como a RHiD o calcula. E
            # ela quem desconta o atraso do banco; aqui so se le o numero, para
            # o Studio nao manter uma segunda conta que divergiria da primeira.
            "saldo_banco": _para_float(reg.get("saldoBancoFinalDia")),
            # So a ociosidade olha este numero. Meta, tempo de cartao e atraso
            # seguem como estao.
            "minutos_abonados": _minutos_abonados(reg),
        })

    if saida and diag["com_batidas"] == 0:
        diag["erro"] = ("A RHiD devolveu os dias, mas nenhum horário de batida foi "
                        "reconhecido nos campos conhecidos.")
    return saida, diag


# ── Explorador de endpoints ───────────────────────────────────────────────────
# A apuração devolve totais e o horário contratual, mas NÃO as marcações — a
# tela da RHiD mostra Ent.1 / Saí.1 / Ent.2 / Saí.2, então elas vêm de outro
# lugar. Sem documentação e sem poder testar de fora, a saída é perguntar à
# própria API: tenta os caminhos conhecidos e relata o que cada um devolveu.

_ENDPOINTS_CANDIDATOS = (
    "/ponto_diario", "/pontoDiario", "/ponto",
    "/marcacao", "/marcacoes", "/marcacao_ponto",
    "/batida", "/batidas",
    "/registro_ponto", "/registros_ponto",
    "/espelho_ponto", "/espelho",
    "/apuracao_ponto_detalhado", "/apuracao_detalhe",
    "/afd",
)


def explorar_endpoints(data_ini: str, data_final: str, id_person: int) -> list[dict]:
    """Tenta cada caminho candidato e resume o que voltou.

    Devolve [{"endpoint", "status", "tipo", "registros", "campos_com_hora",
              "amostra"}] — o suficiente para eu identificar qual serve sem
    precisar ver a resposta inteira.
    """
    resultados = []
    params = {"dataIni": data_ini, "dataFinal": data_final, "idPerson": id_person}

    for suffix in _ENDPOINTS_CANDIDATOS:
        item = {"endpoint": suffix, "status": None, "tipo": "", "registros": 0,
                "campos_com_hora": [], "amostra": ""}
        try:
            resp = requests.get(f"{BASE_URL}{suffix}", headers=_headers(),
                                params=params, timeout=15)
            item["status"] = resp.status_code
            if resp.status_code >= 400:
                resultados.append(item)
                continue
            try:
                dados = resp.json()
            except ValueError:
                item["tipo"] = "não-JSON"
                item["amostra"] = resp.text[:200]
                resultados.append(item)
                continue
            if isinstance(dados, str):
                import json as _j
                try:
                    dados = _j.loads(dados)
                except (ValueError, TypeError):
                    pass

            regs = dados
            if isinstance(dados, dict):
                for k in ("registros", "records", "data", "marcacoes", "batidas", "items"):
                    if isinstance(dados.get(k), list):
                        regs = dados[k]
                        break
                else:
                    regs = [dados]
            if not isinstance(regs, list):
                regs = [regs]

            item["tipo"] = type(dados).__name__
            item["registros"] = len(regs)

            melhor, amostra, horas = -1, None, []
            for r in regs:
                if not isinstance(r, dict):
                    continue
                h = _varrer_horarios(r)
                if len(h) > melhor:
                    melhor, amostra, horas = len(h), r, h
                if len(h) >= 4:
                    break
            if amostra:
                item["campos_com_hora"] = horas[:12]
                item["amostra"] = ", ".join(sorted(amostra.keys()))[:400]
        except Exception as e:
            item["status"] = "erro"
            item["amostra"] = str(e)[:200]
        resultados.append(item)

    return resultados


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    from datetime import date as _date, timezone as _tz
    import placar_core as _pc
    _ag = datetime(2026, 11, 6, 15, 1, tzinfo=_pc.FUSO)
    _hoje = _date(2026, 11, 6)
    ok("hoje às 15:01, a saída de 18:00 não existe ainda",
       sem_batida_no_futuro(_hoje, ("09:26", "12:57", "14:59", "18:00"), _ag)
       == ("09:26", "12:57", "14:59", None))
    ok("dia que já passou fica como veio",
       sem_batida_no_futuro(_date(2026, 11, 5), ("09:26", "12:57", "14:59", "18:00"), _ag)
       == ("09:26", "12:57", "14:59", "18:00"))
    ok("batida de agora (relógio da RHiD 1 min adiantado) fica",
       sem_batida_no_futuro(_hoje, ("09:26", "15:02", None, None), _ag)[1] == "15:02")
    ok("sem data, nada é tocado", sem_batida_no_futuro(None, ("18:00",), _ag) == ("18:00",))

    # A CADEIA de verdade: a apuração na forma que a RHiD manda (colunaMix em
    # NÚMERO HHMM, `_extrair_hhmm`) → get_registros_diarios → as janelas que a
    # ociosidade usa. O dia de hoje é o do relógio do container, em Brasília.
    # O FUSO do teste é um em que AGORA são 15h (13/11): com o de Brasília, das
    # 22h às 3h a cadeia se pulava sozinha e a guarda sumia — a mutação ficava
    # verde de madrugada. Todo leitor usa `_pc.FUSO`, então a troca alcança a
    # cadeia inteira; volta no `finally`.
    _fuso_real = _pc.FUSO
    _h_fz = (15 - datetime.now(_tz.utc).hour) % 24
    _pc.FUSO = _tz(timedelta(hours=_h_fz - 24 if _h_fz > 12 else _h_fz))
    _hj = datetime.now(_pc.FUSO)
    _ini = (_hj - timedelta(hours=3)).replace(second=0, microsecond=0)
    _fut = _hj + timedelta(hours=2)
    if _ini.date() == _hj.date() and _fut.date() == _hj.date():
        _orig = get_apuracao
        try:
            globals()["get_apuracao"] = lambda a, b, c: {"registros": [{
                "dateTimeStr": _hj.strftime("%Y-%m-%dT00:00:00"),
                "colunaMix1": float(_ini.hour * 100 + _ini.minute),
                "colunaMix2": 0.0, "colunaMix3": 0.0,
                "colunaMix4": float(_fut.hour * 100 + _fut.minute),
                "totalHorasTrabalhadas": 0}]}
            _regs, _ = get_registros_diarios("x", "y", 1)
            _bruto = get_apuracao("x", "y", 1)["registros"][0]
            ok("a tela de ponto (marcacoes_do_registro) também não vê a saída futura",
               marcacoes_do_registro(_bruto)[3] is None
               and marcacoes_do_registro(_bruto)[0] == _ini.strftime("%H:%M"))
            ok("pela cadeia: a saída prevista de daqui a 2 h some do registro de hoje",
               _regs and _regs[0]["saida"] is None and _regs[0]["entrada"] == _ini.strftime("%H:%M"))
            import relogio_ponto as _rp
            _r = _regs[0]
            _jn = _rp._janelas_do_dia(_r["data"], _rp._parse_horario(_r["entrada"]),
                                      _rp._parse_horario(_r["saida_almoco"]),
                                      _rp._parse_horario(_r["volta_almoco"]),
                                      _rp._parse_horario(_r["saida"]))
            ok("e a janela de hoje vai da entrada até AGORA — nunca até a saída prevista",
               len(_jn) == 1 and _jn[0][0].strftime("%H:%M") == _ini.strftime("%H:%M")
               and _jn[0][1] <= datetime.now(_pc.FUSO) + timedelta(seconds=5)
               and _jn[0][1] >= _hj - timedelta(seconds=5))
        finally:
            globals()["get_apuracao"] = _orig
            _pc.FUSO = _fuso_real
    else:
        _pc.FUSO = _fuso_real
        ok("a cadeia da saída futura rodou (o fuso do teste põe agora às 15h)", False)

    # explorar_endpoints (admin): cada caminho volta com o status, e o que
    # recusa (404) ou devolve texto não derruba a varredura dos outros.
    class _R:
        def __init__(self, cod, txt):
            self.status_code, self.text = cod, txt

        def json(self):
            import json as _j
            return _j.loads(self.text)
    _get_orig, _hd_orig = requests.get, globals()["_headers"]
    try:
        globals()["_headers"] = lambda: {}
        _n = [0]

        def _get(url, **kw):
            _n[0] += 1
            return _R(404, "") if _n[0] == 1 else _R(200, "<html>nao e json</html>")
        requests.get = _get
        _ex = explorar_endpoints("2026-11-01", "2026-11-06", 1)
        ok("explorar_endpoints: um item por caminho, com o status de cada um",
           len(_ex) == len(_ENDPOINTS_CANDIDATOS) and _ex[0]["status"] == 404
           and (len(_ex) < 2 or _ex[1]["tipo"] == "não-JSON"))
    finally:
        requests.get, globals()["_headers"] = _get_orig, _hd_orig

    # login() (30/12): a mesma resposta para get_token e para a conferência
    # diária das integrações, sem session_state. As três formas que o código
    # já tratava: token direto, dentro de listCustomer[0], e erro da API.
    class _Rl:
        def __init__(self, corpo, falha=None):
            self.corpo, self.falha = corpo, falha

        def raise_for_status(self):
            if self.falha:
                raise requests.exceptions.HTTPError(self.falha)

        def json(self):
            return self.corpo
    _cfg_t = {"email": "a@b", "password": "x", "domain": "d"}
    ok("login: accessToken direto",
       login(_cfg_t, post=lambda *a, **k: _Rl({"accessToken": "T1"})) == ("T1", "", False))
    ok("login: dentro de listCustomer[0]",
       login(_cfg_t, post=lambda *a, **k: _Rl({"listCustomer": [{"accessToken": "T2"}]})) == ("T2", "", False))
    ok("login: a API recusa e diz por quê",
       login(_cfg_t, post=lambda *a, **k: _Rl({"error": "senha"})) == ("", "senha", False))
    ok("login: erro de rede é marcado como de rede",
       login(_cfg_t, post=lambda *a, **k: _Rl({}, falha="500"))[2] is True)
    ok("login: sem e-mail não vai à rede", login({"email": ""}, post=None)[0] == "")
    import ast as _ast_rl
    import inspect as _insp_rl
    import textwrap as _tw_rl
    # Por AST, e não por texto: a docstring de login CITA session_state para
    # explicar por que não o usa (Forma 2: guarda que se encontra a si mesma).
    _arv_rl = _ast_rl.parse(_tw_rl.dedent(_insp_rl.getsource(login)))
    ok("login não toca session_state (roda em thread, Forma 6)",
       not any(isinstance(n, _ast_rl.Attribute) and n.attr == "session_state"
               for n in _ast_rl.walk(_arv_rl)))
    print(f"\nfalhas: {falhas}")
    raise SystemExit(1 if falhas else 0)
