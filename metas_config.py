"""
metas_config.py — Configurações mensais de metas persistidas no Google Sheets
Aba: "metas_config" na planilha "MartinSousa - Financeiro"
"""
import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
import pandas as pd

import planilha as _plan
# Nome vindo do ambiente: producao usa o padrao, homologacao usa a copia.
PLANILHA_NOME = _plan.nome()
ABA_NOME = "metas_config"

# Ordem fixa de colunas na planilha
COLUNAS = [
    "ano", "mes",
    "meta_equipe",           # pontos meta coletiva
    "meta_maxx_pct",         # LEGADO: % da meta mensal (120 = 20% a mais)
    "meta_maxx_acrescimo",   # o que se digita hoje: 20 = 20% ACIMA da meta
    # Metas por pessoa entram adiante, derivadas da equipe cadastrada.
    "max_pen_normal",        # máx penalidades meta normal (ex: 4)
    "max_pen_maxx",          # máx penalidades meta maxx (ex: 1)
    # Pontos, ALEM da meta, que abatem UMA penalidade. Zero desliga o
    # abatimento e o teto volta a ser definitivo. O padrao e 1000 e vale para
    # todo mes que nao tenha um valor proprio gravado — inclusive os ja
    # fechados, que nao tinham este campo quando foram configurados.
    "pts_por_penalidade",
    # A META DE HORAS (dono, 06/10): as horas trabalhadas têm de ser as que a
    # lei exige — segunda a sexta, sem sábado; abono e atestado contam como
    # trabalhadas. Minutos por dia útil.
    "jornada_diaria_min",
    "max_tol_normal",        # máx tolerâncias pontualidade normal (ex: 15)
    "max_tol_maxx",          # máx tolerâncias pontualidade maxx (ex: 7)
    "max_atr_normal",        # máx atrasos pontualidade normal (ex: 10)
    "max_atr_maxx",          # máx atrasos pontualidade maxx (ex: 5)
    "max_retrab_normal",     # % retrabalho máx normal (ex: 10)
    "max_retrab_maxx",       # % retrabalho máx maxx (ex: 5)
    "min_membro_pct",        # % mín cartões com membro (ex: 95)
    "exec_red_equipe",       # % de reducao do tempo medio de execucao da equipe
    "exec_alvo_equipe",      # tempo medio alvo da equipe, em minutos
    "exec_alvo_maxx_equipe", # o alvo mais apertado, so da MAXX. 0 = usa o de cima
    # TETOS DE FALTA/ATRASO NÃO JUSTIFICÁVEL (dono, 11/12). Entram em COLUNAS
    # porque `salvar_config` monta a linha pelo CABEÇALHO da planilha e só
    # acrescenta coluna que esteja aqui: chave fora desta lista nunca ganha
    # coluna e nunca é gravada — some sem erro nenhum.
    "max_faltas_nj_normal",
    "max_faltas_nj_maxx",
    # A FOLGA DE OCIOSIDADE POR DIA (dono, 17/12): numa jornada de 9h ha 1h de
    # almoco MAIS 1h por dia de parada permitida — banheiro, agua, portaria. O
    # alerta da equipe so aparece quando a ociosidade SOMADA do dia passa
    # disto. Em minutos. Quem le e `placar_core.folga_ocio_dia`.
    "folga_ocio_dia_min",
]

DEFAULTS = {
    "meta_equipe":         5000,
    "meta_maxx_pct":       110,
    # -1 e "nunca foi preenchido": e o que faz os meses antigos continuarem
    # lendo o campo legado em vez de virarem 0% de acrescimo.
    "meta_maxx_acrescimo": -1,

    "max_pen_normal":      4,
    "max_pen_maxx":        1,
    "pts_por_penalidade":  1000,
    # 8h por dia útil (CLT art. 58: até 8h diárias), segunda a sexta.
    "jornada_diaria_min":  480,
    "max_tol_normal":      15,
    "max_tol_maxx":        7,
    "max_atr_normal":      10,
    "max_atr_maxx":        5,
    "max_retrab_normal":   10,
    "max_retrab_maxx":     5,
    "min_membro_pct":      95,
    "exec_red_equipe":     0,
    "exec_ref_equipe":     0,
    "exec_alvo_equipe":    0,
    "exec_alvo_maxx_equipe": 0,
    "min_contrib_normal":  80,
    "min_contrib_maxx":    100,
    "max_adv_normal":      2,
    "max_adv_maxx":        1,
    # FALTA/ATRASO NÃO JUSTIFICÁVEL (dono, 11/12). O lançamento é por
    # ocorrência, em `ocorrencias.py` — aqui ficam só os TETOS, que são
    # número e por isso cabem nesta aba. Padrão: 1 na normal (a 2ª já tira) e
    # 0 na MAXX (a 1ª já tira), e os dois são alteráveis na tela.
    "max_faltas_nj_normal": 1,
    "max_faltas_nj_maxx":   0,
    # 60 min: o padrao e o mesmo numero de placar_core.PAUSA_PESSOAL_MIN, que
    # e a rede de seguranca quando a planilha nao responde.
    "folga_ocio_dia_min":  60,
}

# Rótulos legíveis para exibição na UI
LABELS = {
    "meta_equipe":         "Meta Equipe (pts)",
    "meta_maxx_pct":       "Meta MAXX (% da meta mensal)",
    "meta_maxx_acrescimo": "Meta MAXX (% ACIMA da meta mensal)",

    "max_pen_normal":      "Máx. penalidades (Meta Normal)",
    "max_pen_maxx":        "Máx. penalidades (Meta MAXX)",
    "pts_por_penalidade":  "Pontos para abater 1 penalidade",
    "max_tol_normal":      "Máx. tolerâncias pontualidade (Normal)",
    "max_tol_maxx":        "Máx. tolerâncias pontualidade (MAXX)",
    "max_atr_normal":      "Máx. atrasos pontualidade (Normal)",
    "max_atr_maxx":        "Máx. atrasos pontualidade (MAXX)",
    "max_retrab_normal":   "Retrabalho máx. % (Normal)",
    "max_retrab_maxx":     "Retrabalho máx. % (MAXX)",
    "min_membro_pct":      "% mín. cartões com membro",
    "exec_red_equipe":     "Redução do tempo médio de execução — equipe (%)",
    "exec_ref_equipe":     "Tempo de referência — equipe (min)",
    "exec_alvo_equipe":    "Tempo médio alvo — equipe (min)",
    "exec_alvo_maxx_equipe": "Tempo médio alvo MAXX — equipe (min)",
    "min_contrib_normal":  "% mín. da meta individual p/ entrar na Coletiva",
    "min_contrib_maxx":    "% mín. da meta individual p/ entrar na MAXX",
    "max_adv_normal":      "Máx. advertências (Meta Normal)",
    "max_adv_maxx":        "Máx. advertências (Meta MAXX)",
    "max_faltas_nj_normal": "Máx. faltas/atrasos não justificáveis (Meta Normal)",
    "max_faltas_nj_maxx":   "Máx. faltas/atrasos não justificáveis (Meta MAXX)",
    "folga_ocio_dia_min":  "Folga de ociosidade por dia (min)",
}


# ── Campos por pessoa ─────────────────────────────────────────────────────────
# Derivados da equipe cadastrada, e nao de uma lista fixa: contratar alguem
# passa a ser cadastro na aba "equipe", sem alteracao de codigo.
META_INDIVIDUAL_PADRAO = 1500

# Tempo medio de execucao: referencia e reducao esperada, por pessoa e por mes.
#
# A referencia NAO e digitada. Ela e a media que o Trello mediu, congelada no mes
# quando o gestor salva — congelar e o ponto: se o alvo fosse "a media atual
# menos 10%", ele perseguiria o proprio resultado e ninguem chegaria nunca.
#
# Quem ainda nao tem cartao medido (contratacao recente) entra com 2h, para ter
# uma meta desde o primeiro mes em vez de um traco.
EXEC_REF_PADRAO_MIN = 120

# Zero e o marcador de "ainda nao ancorada neste mes". Precisa ser um valor que
# nao possa vir de uma medicao real — carregar_config preenche com o padrao tudo
# que falta na planilha, entao sem um marcador nao havia como distinguir um mes
# nunca salvo de um mes salvo com 2h.
EXEC_REF_NAO_ANCORADA = 0
EXEC_RED_PADRAO_PCT = 0

# O alvo passou a ser digitado em MINUTOS, nao em porcentagem.
#
# Quem define a meta pensa em tempo ("quero fechar em 1h30"), nao em corte
# percentual — e a % arredondada nunca devolvia o minuto pedido: 108 min com
# "17%" dava 1h29, e nao a 1h30 que se quis. Agora o minuto e o que se grava e
# a porcentagem e informacao derivada dele contra a referencia.
#
# Zero e "sem alvo digitado". Meses configurados antes disso so tem a % gravada,
# e para eles o alvo continua saindo de referencia menos a porcentagem — por
# isso `meta_execucao` olha os dois campos, nesta ordem.
EXEC_ALVO_LIVRE = 0


def meta_execucao(cfg, user, ref=None, maxx=False):
    """Meta de tempo médio de execução de `user` ("equipe" para a coletiva).

    Devolve {"alvo": minutos ou None, "red": % de redução, "definida": bool}.

    `definida` diz se existe meta no mês mesmo quando a referência ainda não é
    conhecida — sem isso, um mês com meta e sem cartão medido sumiria da tela em
    vez de dizer que falta medição.

    `maxx=True` procura o alvo próprio da MAXX (`exec_alvo_maxx_<user>`), que é
    o mais apertado dos dois. Ele nasce vazio e, vazio, CAI NO ALVO DA COLETIVA
    — que era o comportamento antes deste campo existir. Assim o mês já
    configurado não muda de exigência sozinho: quem quiser cobrar mais da MAXX
    digita, quem não quiser não faz nada.
    """
    cfg = cfg or {}

    def _num(chave):
        try:
            return float(cfg.get(chave, 0) or 0)
        except (TypeError, ValueError):
            return 0.0

    try:
        ref = float(ref or 0)
    except (TypeError, ValueError):
        ref = 0.0

    alvo = _num(f"exec_alvo_maxx_{user}") if maxx else 0.0
    if alvo <= 0:
        alvo = _num(f"exec_alvo_{user}")
    red_gravada = _num(f"exec_red_{user}")
    definida = alvo > 0 or red_gravada > 0
    if alvo <= 0 and red_gravada > 0 and ref > 0:
        alvo = ref * (1 - red_gravada / 100)
    red = ((1 - alvo / ref) * 100) if (ref > 0 and alvo > 0) else red_gravada
    return {"alvo": alvo if alvo > 0 else None,
            "red": red,
            "definida": definida}


# ── A MAXX, em um lugar so ────────────────────────────────────────────────────
#
# A MAXX e "a meta mais um tanto". Quem pensa nela pensa em "20% acima" — e o
# campo pedia 120, o total. Sao a mesma coisa dita de dois jeitos, e dizer de
# dois jeitos e como se perde a conta: 120 num campo chamado "% da meta" ja foi
# lido como "20%" por gente que so bateu o olho.
#
# Agora o que se digita e o ACRESCIMO. A coluna antiga fica na planilha, com o
# total, para os meses ja fechados continuarem lendo o que sempre leram: quem
# nunca preencheu o campo novo (-1) cai nela.
#
# E a MAXX de CADA PESSOA sai daqui tambem, da meta individual dela. Ela nao
# tem como ser outra porcentagem: se a equipe precisa de 20% a mais, cada um
# precisa de 20% a mais. Perguntar de novo, por pessoa, so criava a chance de
# os numeros discordarem.
CHAVE_MAXX_ACRESCIMO = "meta_maxx_acrescimo"
MAXX_ACRESCIMO_PADRAO = 20


def acrescimo_maxx(cfg):
    """Quanto a MAXX fica ACIMA da meta, em % (20 = 20% a mais)."""
    cfg = cfg or {}
    try:
        acre = float(cfg.get(CHAVE_MAXX_ACRESCIMO, -1))
    except (TypeError, ValueError):
        acre = -1.0
    if acre >= 0:
        return acre
    # Legado: o campo guardava o TOTAL. 120 queria dizer 20% acima.
    try:
        total = float(cfg.get("meta_maxx_pct", 110) or 110)
    except (TypeError, ValueError):
        total = 110.0
    return max(0.0, total - 100.0)


def pct_maxx_total(cfg):
    """A mesma coisa como TOTAL (120), para quem desenha "120% da meta"."""
    return 100.0 + acrescimo_maxx(cfg)


def maxx_de(meta, cfg):
    """A MAXX de qualquer meta — da equipe ou de uma pessoa.

    E a unica conta de MAXX do Studio. Coletiva e individual saem da mesma
    linha, entao nao existe o caso de uma seguir 20% e a outra 10%.
    """
    return float(meta or 0) * pct_maxx_total(cfg) / 100.0


def campos_metas_pessoa():
    """[(chave_meta, chave_maxx, nome)] por pessoa — a forma que a tela usa.

    campos_por_pessoa() devolve a lista achatada, boa para sincronizar colunas e
    padroes. Para desenhar a tela o que serve e a pessoa inteira numa linha: a
    meta dela ao lado da MAXX dela.
    """
    return [(f"meta_{user}", f"meta_maxx_{user}", nome)
            for user, nome in _equipe().items()]
    # A chave da MAXX continua no retorno porque a tela ainda mostra o valor
    # calculado ao lado da meta — o que ela nao faz mais e pedir que se digite.


def campos_tempo_execucao():
    """[(chave_referencia, chave_reducao, nome)] de cada pessoa da equipe."""
    return [(f"exec_ref_{user}", f"exec_red_{user}", nome)
            for user, nome in _equipe().items()]


# Advertencia nao tem de onde ser lida: nao esta no Trello nem na RHiD. E um
# lancamento do gestor, por pessoa e por mes, como qualquer outro campo daqui.
ADVERTENCIAS_PADRAO = 0


def campos_advertencia():
    """[(chave, nome)] de advertências de cada pessoa da equipe."""
    return [(f"adv_{user}", nome) for user, nome in _equipe().items()]


def _crono(rotulo, seg, detalhe=""):
    """Registra quanto custou uma ida a planilha. Nunca derruba a leitura."""
    try:
        import cronometro
        cronometro.marcar(rotulo, seg, detalhe)
    except Exception:
        pass


def _equipe():
    try:
        import placar_core as _pc
        _pc.recarregar_membros()
        return dict(_pc.MEMBROS_ATIVOS)
    except Exception:
        return {}


def campos_por_pessoa():
    """[(chave, rotulo, padrao)] para meta individual e meta MAXX de cada um."""
    campos = []
    for user, nome in _equipe().items():
        campos.append((f"meta_{user}", f"Meta Individual — {nome} (pts)",
                       META_INDIVIDUAL_PADRAO))
        # Sem campo de MAXX propria: ela sai da meta individual pela mesma
        # porcentagem da coletiva. A coluna antiga fica na planilha e para de
        # ser lida — salvar_config preserva o que ja esta gravado.
        LABELS.setdefault(f"meta_maxx_{user}", f"Meta MAXX — {nome} (pts)")
    return campos


def sincronizar_campos():
    """Garante que COLUNAS, DEFAULTS e LABELS conhecam a equipe atual."""
    campos = list(campos_por_pessoa())
    for chave_ref, chave_red, nome in campos_tempo_execucao():
        campos.append((chave_ref, f"Tempo de referência — {nome} (min)",
                       EXEC_REF_NAO_ANCORADA))
        campos.append((chave_red, f"Redução esperada — {nome} (%)",
                       EXEC_RED_PADRAO_PCT))
        campos.append((f"exec_alvo_{chave_ref[len('exec_ref_'):]}",
                       f"Tempo médio alvo — {nome} (min)", EXEC_ALVO_LIVRE))
    for chave_adv, nome in campos_advertencia():
        campos.append((chave_adv, f"Advertências — {nome}", ADVERTENCIAS_PADRAO))
    for chave, rotulo, padrao in campos:
        if chave not in COLUNAS:
            COLUNAS.append(chave)
        DEFAULTS.setdefault(chave, padrao)
        LABELS.setdefault(chave, rotulo)

# ── Conexão ────────────────────────────────────────────────────────────────────

# Reutiliza a conexao entre reruns. Sem isso cada chamada refazia
# from_service_account_info + gspread.authorize + open() + worksheet() —
# quatro idas a rede antes de ler o primeiro dado, por modulo, a cada rerun.
def _cliente():
    """Cliente gspread compartilhado (ver sheets.py).

    Era um bloco proprio de credencial + authorize, identico em nove
    modulos: nove trocas de token por processo, todas no cold start.
    """
    import sheets as _sh
    return _sh.cliente()


@st.cache_resource
def _aba():
    # A planilha e aberta uma vez por processo em sheets.py. Aqui cada
    # modulo abria a sua, e abrir por nome custa uma varredura do Drive.
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        aba = planilha.worksheet(ABA_NOME)
        cabecalho = aba.row_values(1)
        for col in COLUNAS:
            if col not in cabecalho:
                aba.add_cols(1)
                aba.update_cell(1, len(cabecalho) + 1, col)
                cabecalho.append(col)
        return aba
    except gspread.exceptions.WorksheetNotFound:
        aba = planilha.add_worksheet(title=ABA_NOME, rows=500, cols=len(COLUNAS))
        aba.append_row(COLUNAS, value_input_option="RAW")
        return aba

# ── Leitura ────────────────────────────────────────────────────────────────────

@__import__("pre_leitura").copia(600)
def carregar_todas() -> pd.DataFrame:
    """Retorna DataFrame com todos os registros de configuração de metas."""
    try:
        aba = _aba()
        import time as _t_crono
        _t0_crono = _t_crono.perf_counter()
        registros = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
        _crono("Planilha: metas", _t_crono.perf_counter() - _t0_crono,
               f"{len(registros)} linhas")
        df = pd.DataFrame(registros)
        if not df.empty:
            df.columns = [str(c).strip().lower() for c in df.columns]
            for col in ["ano", "mes"]:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
        return df
    except Exception:
        return pd.DataFrame()


def carregar_config(ano: int, mes: int) -> dict:
    """Retorna dict de configuração para o mês. Valores ausentes são preenchidos com defaults."""
    sincronizar_campos()
    cfg = {**DEFAULTS, "ano": int(ano), "mes": int(mes)}
    try:
        df = carregar_todas()
        if df.empty:
            return cfg
        mask = (df["ano"] == int(ano)) & (df["mes"] == int(mes))
        linha = df[mask]
        if linha.empty:
            # MÊS SEM META CADASTRADA HERDA O ÚLTIMO CADASTRADO ANTES DELE
            # (dono, 05/10). Virar o mês sem configurar derrubava a coletiva
            # para os 5.000 do código, a MAXX junto, e a meta individual de
            # todo mundo para 1.500 — o Painel do dia 1º mostrava uma meta
            # que ninguém decidiu. Herda a LINHA inteira: metade herdada e
            # metade padrão daria um mês que nunca existiu.
            _ant = (df["ano"] * 12 + df["mes"]) < (int(ano) * 12 + int(mes))
            linha = df[_ant]
            if linha.empty:
                return cfg
            linha = linha.sort_values(["ano", "mes"], kind="stable")
            _r = linha.iloc[-1]
            cfg["herdado_de"] = (int(_r["ano"]), int(_r["mes"]))
        row = linha.iloc[-1]
        for k in DEFAULTS:
            # ADVERTÊNCIA É LANÇAMENTO DO MÊS, não configuração: herdá-la
            # punia a pessoa em outubro pela advertência de setembro, e num
            # período de vários meses a mesma contava N vezes.
            if cfg.get("herdado_de") and k.startswith("adv_"):
                continue
            val = row.get(k)
            try:
                v = float(val)
                cfg[k] = int(v) if v == int(v) else v
            except Exception:
                pass
    except Exception:
        pass
    return cfg

# ── Escrita ────────────────────────────────────────────────────────────────────

def salvar_config(ano: int, mes: int, dados: dict):
    """Salva ou atualiza a configuração do mês, preservando o que não veio no form.

    Dois cuidados que faltavam e apagavam configuração:

    1. A linha era montada na ordem de COLUNAS, do código, e escrita por posição.
       Bastava a planilha ter outra ordem — ou o código ganhar uma coluna nova no
       meio da lista — para os valores irem parar nos campos errados a partir
       dali. Agora a linha é montada pelo CABEÇALHO REAL da planilha, e coluna
       nova é acrescentada no fim.

    2. Campo ausente em `dados` virava o valor padrão, apagando o que estava
       salvo. Agora a base é a configuração atual do mês: o formulário só
       sobrescreve o que ele de fato enviou.
    """
    try:
        sincronizar_campos()
        aba = _aba()

        cabecalho = [str(c).strip() for c in aba.row_values(1)]
        if not cabecalho:
            cabecalho = list(COLUNAS)
            aba.update("A1", [cabecalho])

        # Coluna que o código conhece e a planilha ainda não tem entra no fim,
        # sem deslocar nada do que já está gravado.
        faltando = [c for c in COLUNAS if c not in cabecalho]
        if faltando:
            cabecalho = cabecalho + faltando
            aba.update("A1", [cabecalho])

        registros = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
        linha_idx, atual = None, {}
        for i, r in enumerate(registros, start=2):
            try:
                if int(r.get("ano", 0)) == int(ano) and int(r.get("mes", 0)) == int(mes):
                    linha_idx, atual = i, dict(r)
                    break
            except (TypeError, ValueError):
                pass

        valores = {**DEFAULTS, **{k: v for k, v in atual.items() if v not in (None, "")},
                   **dados, "ano": int(ano), "mes": int(mes)}
        nova = [valores.get(col, "") for col in cabecalho]

        fim = _letra_coluna(len(cabecalho))
        if linha_idx:
            aba.update(f"A{linha_idx}:{fim}{linha_idx}", [nova],
                       value_input_option="RAW")
        else:
            aba.append_row(nova, value_input_option="RAW")

        carregar_todas.clear()
        return True, ""
    except Exception as e:
        # A FALHA VOLTA PARA QUEM CHAMOU, e não um `st.error` daqui.
        #
        # A tela mostrava "salva com sucesso" logo depois e rodava st.rerun():
        # o erro e o sucesso sumiam juntos no mesmo instante, e uma gravação
        # recusada (cota 429 do Sheets) ficava idêntica a uma gravada. Foi a
        # meta de 11.000 / +25% que a TV nunca viu (dono, 07/10).
        return False, f"{type(e).__name__}: {str(e)[:160]}"


def diferencas(enviado, gravado, chaves=None):
    """[(chave, na tela, gravado)] do que não bate. Pura.

    Compara como número quando os dois são número — 11000 e 11000.0 são o
    mesmo valor, e a planilha devolve um ou outro.
    """
    fora = []
    for k in (chaves if chaves is not None else list(enviado or {})):
        a, b = (enviado or {}).get(k), (gravado or {}).get(k)
        try:
            igual = abs(float(a) - float(b)) < 1e-9
        except (TypeError, ValueError):
            igual = str(a if a is not None else "") == str(b if b is not None else "")
        if not igual:
            fora.append((k, a, b))
    return fora


def conferir_gravado(ano, mes, enviado):
    """Relê a planilha (sem cache) e diz o que de `enviado` não ficou gravado.

    None quando a leitura falhou: "não consegui conferir" não é "conferido".
    """
    carregar_todas.clear()
    df = carregar_todas()
    if df.empty or "ano" not in df.columns:
        return None
    linha = df[(df["ano"] == int(ano)) & (df["mes"] == int(mes))]
    if linha.empty:
        return [(k, v, None) for k, v in (enviado or {}).items()]
    row = {str(k).strip().lower(): v for k, v in linha.iloc[-1].items()}
    env = {str(k).strip().lower(): v for k, v in (enviado or {}).items()}
    # Só as chaves que a planilha tem como coluna: o que não é coluna nunca
    # foi gravado por `salvar_config`, antes ou depois desta conferência.
    return diferencas(env, row, [k for k in env
                                 if k not in ("ano", "mes") and k in row])


def _letra_coluna(n: int) -> str:
    """1 -> A, 27 -> AA. A planilha ja passa de 26 colunas."""
    letras = ""
    while n > 0:
        n, resto = divmod(n - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # A ENTRADA TEM A FORMA DE `carregar_todas`: colunas em minúsculas, ano e
    # mês inteiros, o resto como o gspread devolve (UNFORMATTED_VALUE).
    _equipe = lambda: {"myrelladesouza": "Myrella", "luizhenriqueramos": "Luiz"}
    _df = pd.DataFrame([
        {"ano": 2026, "mes": 8, "meta_equipe": 8000, "meta_maxx_acrescimo": 15,
         "meta_myrelladesouza": 2200, "meta_luizhenriqueramos": 1400},
        {"ano": 2026, "mes": 9, "meta_equipe": 9000, "meta_maxx_acrescimo": 20,
         "meta_myrelladesouza": 2500, "meta_luizhenriqueramos": 1500,
         "max_pen_normal": 5, "adv_myrelladesouza": 2},
        {"ano": 2025, "mes": 12, "meta_equipe": 1, "meta_maxx_acrescimo": 1,
         "meta_myrelladesouza": 1, "meta_luizhenriqueramos": 1},
    ])
    carregar_todas = lambda: _df

    _out = carregar_config(2026, 10)
    ok("outubro sem cadastro herda a coletiva de setembro",
       _out["meta_equipe"] == 9000)
    ok("e a MAXX", _out["meta_maxx_acrescimo"] == 20)
    ok("e a meta individual de cada um",
       _out["meta_myrelladesouza"] == 2500
       and _out["meta_luizhenriqueramos"] == 1500)
    ok("e o resto da linha, para não misturar dois meses",
       _out["max_pen_normal"] == 5)
    ok("e diz de onde veio", _out.get("herdado_de") == (2026, 9))
    ok("advertência do mês anterior NÃO é herdada",
       _out.get("adv_myrelladesouza", 0) == 0)
    ok("mas o mês cadastrado lê a própria advertência",
       carregar_config(2026, 9).get("adv_myrelladesouza") == 2)
    ok("dois meses sem cadastro herdam o último cadastrado",
       carregar_config(2026, 12)["meta_equipe"] == 9000)
    ok("virada de ano: janeiro herda dezembro, não o maior mês do ano",
       carregar_config(2026, 1)["meta_equipe"] == 1)
    ok("mês cadastrado lê o próprio, e não herda",
       carregar_config(2026, 8)["meta_equipe"] == 8000
       and "herdado_de" not in carregar_config(2026, 8))
    ok("antes do primeiro cadastro, fica o padrão do código",
       carregar_config(2025, 1)["meta_equipe"] == 5000)

    # ── O SALVAR QUE FALHA TEM DE DIZER QUE FALHOU (07/10) ───────────────
    # A meta de 11.000 / +25% nunca chegou à TV: a gravação recusada mostrava
    # st.error, a tela mostrava "salva com sucesso" e o rerun apagava os dois.
    def _aba_recusa():
        raise RuntimeError("APIError: [429]: Quota exceeded")
    _aba_g, _sinc_g = _aba, sincronizar_campos
    _aba, sincronizar_campos = _aba_recusa, (lambda: None)
    try:
        _ok_s, _err_s = salvar_config(2026, 10, {"meta_equipe": 11000})
    finally:
        _aba, sincronizar_campos = _aba_g, _sinc_g
    ok("gravação recusada devolve a falha a quem chamou",
       _ok_s is False and "429" in _err_s)
    import ast as _ast_mc
    import inspect as _insp_mc
    import textwrap as _tw_mc
    _chamadas_mc = {_ast_mc.unparse(n.func) for n in _ast_mc.walk(
        _ast_mc.parse(_tw_mc.dedent(_insp_mc.getsource(salvar_config))))
        if isinstance(n, _ast_mc.Call)}
    ok("e não mostra o erro por conta própria (o rerun da tela o apagava)",
       "st.error" not in _chamadas_mc and "aba.update" in _chamadas_mc)

    ok("11000 e 11000.0 são o mesmo valor",
       diferencas({"meta_equipe": 11000}, {"meta_equipe": 11000.0}) == [])
    ok("a diferença diz a chave, a tela e o gravado",
       diferencas({"meta_equipe": 11000, "meta_maxx_acrescimo": 25},
                  {"meta_equipe": 9000, "meta_maxx_acrescimo": 25})
       == [("meta_equipe", 11000, 9000)])

    class _Leitura:
        """`carregar_todas` com o `.clear()` que o cache do Streamlit tem."""
        def __init__(self, df):
            self.df, self.limpou = df, 0
        def __call__(self):
            return self.df
        def clear(self):
            self.limpou += 1
    carregar_todas = _Leitura(_df)
    ok("conferir relê sem cache e vê o que não ficou gravado",
       conferir_gravado(2026, 9, {"meta_equipe": 11000,
                                  "meta_maxx_acrescimo": 20})
       == [("meta_equipe", 11000, 9000)] and carregar_todas.limpou == 1)
    ok("o que ficou gravado confere vazio",
       conferir_gravado(2026, 9, {"meta_equipe": 9000,
                                  "META_MAXX_ACRESCIMO": 20}) == [])
    ok("chave que não é coluna da planilha não acusa diferença",
       conferir_gravado(2026, 9, {"meta_equipe": 9000,
                                  "coluna_que_nao_existe": 3}) == [])
    carregar_todas = _Leitura(pd.DataFrame())
    ok("leitura que falhou é «não conferi», e não «conferido»",
       conferir_gravado(2026, 9, {"meta_equipe": 9000}) is None)

    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
