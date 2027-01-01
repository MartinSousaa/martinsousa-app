"""
placar_core.py — Constantes e funções puras compartilhadas entre placar.py e analise_metas.py.

IMPORTANTE: Este módulo NÃO importa streamlit e NÃO contém nenhuma UI.
Pode ser importado com segurança por qualquer módulo sem causar efeitos colaterais.
"""
import os
import requests
from datetime import datetime, timezone, timedelta, time, date

# Conexao, leitura. requests SEM timeout espera para sempre: uma chamada
# pendurada travava a thread que regenera a TV — ela nao morre, nao levanta
# excecao e nao volta, entao o painel congelava sem uma linha de erro.
_HTTP_TIMEOUT = (10, 30)

class _RespFalha:
    """Resposta que nao chegou, com a forma de uma resposta do requests.

    Todo call-site aqui ja trata `r.ok` falso — e o caminho que termina em
    "Nao foi possivel conectar ao Trello", que a tela sabe mostrar. Deixar o
    timeout virar excecao trocaria a espera infinita por um traceback vermelho
    na cara do usuario; assim ele vira a falha que o codigo ja esperava.
    """
    ok = False
    status_code = None

    def __init__(self, erro=""):
        self.erro = erro

    def json(self):
        return []


def _req_get(url, **kw):
    """GET no Trello que nunca pendura e nunca levanta."""
    kw.setdefault("timeout", _HTTP_TIMEOUT)
    try:
        return requests.get(url, **kw)
    except Exception as e:
        try:
            import sys as _sys
            print(f"[Trello] {type(e).__name__}: {e}", file=_sys.stderr)
        except Exception:
            pass
        return _RespFalha(f"{type(e).__name__}: {e}")


# ── A CREDENCIAL DO TRELLO: secrets do Streamlit, e o ambiente como reserva ────
#
# Em produção quem responde é `st.secrets` — e continua sendo, porque ele vem
# primeiro. A reserva existe para o caso em que NÃO há Streamlit rodando: uma
# análise no terminal, um script de conferência, uma sessão de manutenção.
#
# Sem ela, conferir o quadro fora da tela era impossível, e a saída era pedir
# ao dono que abrisse o Studio e lesse o número — empurrar para ele o trabalho
# que o sistema tem de fazer.
#
# NENHUM VALOR MORA NO REPOSITÓRIO. `.streamlit/secrets.toml` está no
# `.gitignore` desde que um commit dele derrubou o Fim de Expediente; a reserva
# lê variável de ambiente, que também não se commita.
import os as _os_cred


def _cred(chave_secrets, *nomes_env):
    """O valor de `st.secrets["trello"][chave]`, ou a primeira env var que tiver."""
    try:
        import streamlit as st
        v = st.secrets["trello"][chave_secrets]
        if v:
            return str(v)
    except Exception:
        pass
    for n in nomes_env:
        v = _os_cred.environ.get(n)
        if v:
            return str(v)
    return ""


TRELLO_KEY   = _cred("api_key",  "TRELLO_API_KEY", "TRELLO_KEY")
TRELLO_TOKEN = _cred("token",    "TRELLO_TOKEN")
BOARD_ID     = _cred("board_id", "TRELLO_BOARD_ID", "BOARD_ID")

# ── Constantes ─────────────────────────────────────────────────────────────────
# Equipe de origem. A lista real vem da planilha (aba "equipe") e e aplicada por
# recarregar_membros(); esta serve de reserva quando a planilha nao responde.
MEMBROS_ATIVOS = {
    "myrelladesouza": "Myrella",
    "beatriz51":      "Beatriz",
    "gabriel_borges": "Gabriel",
}
MAPA_RHID = {}   # primeiro nome na RHiD -> username do Trello


def recarregar_membros():
    """Aplica a equipe cadastrada na planilha, sem trocar o objeto.

    Muda o conteudo do dicionario no lugar de substitui-lo: modulos que ja
    importaram MEMBROS_ATIVOS continuam vendo a mesma lista. Contratacao passa a
    ser cadastro, nao alteracao de codigo.
    """
    try:
        import equipe_config as _ec
        membros, mapa = _ec.carregar()
    except Exception:
        return False
    if not membros:
        return False
    MEMBROS_ATIVOS.clear()
    MEMBROS_ATIVOS.update(membros)
    MAPA_RHID.clear()
    MAPA_RHID.update(mapa)
    return True


# Login do Studio -> username do Trello, sem lista escrita no codigo.
#
# Esse mapa vivia copiado em cinco arquivos, com quatro nomes: Myrella, Beatriz,
# Gabriel e MartinSousa. Quem entrasse depois — Luiz, Nicollas — ficava de fora
# de todos eles. O cadastro na planilha ja fazia a pessoa aparecer no placar e
# nas metas; a tela que precisava saber QUEM esta logado continuava sem saber, e
# entao ela era tratada como visitante na propria conta: sem formulario de
# abono, sem os proprios dados no Ponto, sem o proprio desempenho.
#
# A planilha ja tem a resposta. MEMBROS_ATIVOS e {username: nome}, e o login e o
# nome — entao a volta e so inverter o que ja esta la. Contratacao volta a ser
# cadastro.
_LOGIN_EXTRA = {"martinsousa": "martinsousa", "renan": "renan"}


def username_do_login(login):
    """O @ do Trello de quem esta logado, ou o login em minusculas.

    Casa sem diferenciar maiusculas e acentos do que o gestor digitou na
    planilha: "Nicollas" e "nicollas" sao a mesma pessoa.
    """
    chave = str(login or "").strip().lower()
    if not chave:
        return ""
    for user, nome in MEMBROS_ATIVOS.items():
        if str(nome).strip().lower() == chave or user.lower() == chave:
            return user
    return _LOGIN_EXTRA.get(chave, chave)
MASTERS = {"martinsousa", "renan"}
# Garimpar demanda e trabalho, mas nao e execucao de demanda. O colaborador abre
# um cartao por dia nesta coluna e alterna EM ANDAMENTO / INTERROMPIDO conforme
# volta a procurar; se esse tempo entrasse na media, o tempo de execucao dele
# subiria por ter passado a manha procurando trabalho.
#
# Sai da pontuacao, da fila, dos contadores de aberto e falta de pontuacao, e da
# media de execucao. NAO sai da ociosidade, de proposito: a pessoa esta no lugar,
# trabalhando -- tirar dali transformaria a busca em tempo parado.
#
# As duas escritas sao aceitas porque quem cria a coluna digita no Trello.
LISTAS_ANALISE = {"ANÁLISE DE DEMANDAS", "ANALISE DE DEMANDAS"}

# TRIAGEM NÃO ESTÁ AQUI, E ISSO É DECISÃO DO DONO (29/09): "configure para a
# triagem contabilizar pontos sim".
#
# Ela estava. Em 28/09 a equipe moveu 18 cartões CONCLUÍDOS para a TRIAGEM
# entre 10:50 e 17:32 — GUERREIRO PORTA CANETA (100), padronização de fotos
# (90 e 70), Leopardo + filhote (80), Abacaxi (80), pendulo 9x7 (70) — e os
# pontos saíram inteiros, da pessoa e da coletiva, sem aviso nenhum. Era essa
# a "pontuação que está caindo".
#
# TRIAGEM continua em COLUNAS_SKIP: ela paga pontos, mas não é etapa de
# execução com tempo estimado. São duas perguntas diferentes.
LISTAS_SEM_PONTUACAO = {
    "TABELA DE PONTUAÇÃO","CORREÇÃO DE FOTOS: 0 PONTOS",
    "RENAN","GUSTAVO","MYRELLA","URGENTES!!!!","Vídeos pendentes",
    "CRIAR ANÚNCIO","CRIAR ANÚNCIO DO ZERO",
} | LISTAS_ANALISE
LISTAS_PENALIDADE = {"PENALIDADES"}
MESES_PT = {1:"Janeiro",2:"Fevereiro",3:"Março",4:"Abril",5:"Maio",
            6:"Junho",7:"Julho",8:"Agosto",9:"Setembro",10:"Outubro",
            11:"Novembro",12:"Dezembro"}

COLUNAS_CONFIG = {
    "DESATIVAR (50)":                                  {"prioridade":10,"tempo_min":50},
    "AJUSTE DE PREÇO (MS-20)":                        {"prioridade":9, "tempo_min":120},
    "AJUSTE DE PREÇO (EQ-70)":                        {"prioridade":9, "tempo_min":60},
    "URGENTES!!!!":                                   {"prioridade":8, "tempo_min":210},
    "REATIVAR (20)":                                  {"prioridade":7, "tempo_min":150},
    "CORREÇÃO DE FOTOS: 0 PONTOS":                    {"prioridade":7, "tempo_min":120},
    "CRIATIVO VÍDEO (80)":                            {"prioridade":7, "tempo_min":180},
    "RETIRADA DE ETIQUETAS (30)":                     {"prioridade":7, "tempo_min":90},
    "CRIATIVO VARIAÇÃO (50)":                         {"prioridade":6, "tempo_min":120},
    "CRIATIVO DO ZERO: (FINALIZAR NO INTEGRAÇÃO!!!)": {"prioridade":6, "tempo_min":240},
    "INTEGRAÇÃO NOVOS ANÚNCIOS (100)":                {"prioridade":6, "tempo_min":60},
    "CRIATIVO FOTOS (NOVAS: 10/VAR.:2)":              {"prioridade":6, "tempo_min":180},
    # Renomeada no Trello para "INTEGRAÇÃO VÍDEO (10)". O nome antigo estava
    # escrito aqui com CONFERIENCIA sem acento, e como a configuracao casa por
    # texto exato, ele continuava aparecendo na tela de configuracao como uma
    # coluna propria — configurada, sem cartao nenhum — enquanto a coluna de
    # verdade rodava no padrao. 30 min e a media medida (3.5h em 8 cartoes).
    "INTEGRAÇÃO VÍDEO (10)":                         {"prioridade":6, "tempo_min":30},
    "CONFERENCIA VÍDEO (10)":                         {"prioridade":6, "tempo_min":60},
    "TÍTULO/DESCRIÇÃO/EDIÇÃO (10)":                   {"prioridade":6, "tempo_min":60},
    "ANÚNCIAR DE CATÁLOGO (10)":                      {"prioridade":6, "tempo_min":60},
    "ESPELHAMENTO DE ANÚNCIO (30)":                   {"prioridade":5, "tempo_min":120},
    "CHAT (PROBLEMAS-30)":                            {"prioridade":5, "tempo_min":120},
    # FORA DA MÉDIA DO TIME (dono, 17/12): o Nicollas faz controle de estoque
    # aqui, e os cartões dele são longos de propósito. Eles subiam o tempo médio
    # de execução do TIME, que perdia a meta por um trabalho que não é demanda
    # de anúncio. Saem só da MÉDIA: pontos, fila, gráficos por coluna e os
    # indicadores individuais dele continuam contando tudo.
    #
    # A regra é configuração de COLUNA, e não nome escrito no meio do código
    # (CLAUDE.md, «Uma regra é uma regra, e não uma cópia»): o gestor edita em
    # Análise de Metas › Colunas do Trello, e o valor abaixo é só o de origem.
    "DEMANDAS BLING":                                 {"prioridade":5, "tempo_min":150,
                                                       # AS DUAS GRAFIAS: o @ do
                                                       # Trello do Nicollas não
                                                       # dá para conferir daqui
                                                       # (o board precisa de
                                                       # chave), e no repositório
                                                       # ele aparece como
                                                       # "nicollas" e como
                                                       # "nicollas1". Valem as
                                                       # duas: nome que não
                                                       # existe não tira cartão
                                                       # nenhum, e a barra diz
                                                       # quantos saíram — zero
                                                       # inesperado denuncia o
                                                       # nome errado na hora.
                                                       "fora_da_media_de": "nicollas, nicollas1"},
    "VARIAÇÃO DE ANÚNCIO (20)":                       {"prioridade":4, "tempo_min":120},
    # "espera_h" e tempo de terceiro, nao de execucao: o cartao fica fora da
    # fila enquanto se aguarda a resposta da plataforma e so aparece quando o
    # prazo esta vencendo. Sem isso, 36 horas de espera entrariam na conta como
    # 36 horas de trabalho da equipe.
    "CONFERENCIA DE CHAMADOS (20)":                   {"prioridade":6, "tempo_min":30,
                                                       "espera_h":36},
    "CORREÇÕES/RETRABALHOS: 0 PONTOS":                {"prioridade":7, "tempo_min":120},
}
COLUNAS_SKIP = {
    "TABELA DE PONTUAÇÃO","TRIAGEM","PENALIDADES",
    "RENAN","GUSTAVO","MYRELLA","Vídeos pendentes",
    "CRIAR ANÚNCIO","CRIAR ANÚNCIO DO ZERO",
} | LISTAS_ANALISE
CAPACIDADE_MIN = 390

# ── Calendario de feriados ───────────────────────────────────────────────────
#
# O ritmo de qualquer meta se mede em dias UTEIS: dividir a meta por 30 dias
# corridos cobra trabalho no domingo e no feriado. E, num dia em que o
# escritorio nao abre, a janela de expediente aberta faz a ociosidade da equipe
# inteira ir a 100%, o cartao acumular tempo de execucao e o atraso correr.
#
# Cada feriado carrega o nome e a origem. A origem nao muda a conta — feriado e
# feriado —, ela existe para a tela poder dizer POR QUE aquele dia nao conta, e
# para quem confere saber onde olhar se discordar.

# Nacionais de data fixa, como (mes, dia).
FERIADOS_NACIONAIS = {
    (1, 1):   "Confraternização Universal",
    (4, 21):  "Tiradentes",
    (5, 1):   "Dia do Trabalho",
    (9, 7):   "Independência do Brasil",
    (10, 12): "Nossa Senhora Aparecida",
    (11, 2):  "Finados",
    (11, 15): "Proclamação da República",
    # Nacional desde a Lei 14.759/2023 — antes disso era municipal em Sao Paulo.
    # Faltava na lista, e e o feriado que mais perto esta de cair em dia util.
    (11, 20): "Consciência Negra",
    (12, 25): "Natal",
}

# Estado de Sao Paulo.
FERIADOS_SP_ESTADO = {(7, 9): "Revolução Constitucionalista de 1932"}

# Cidade de Sao Paulo.
FERIADOS_SP_CIDADE = {(1, 25): "Aniversário da Cidade de São Paulo"}

# Os que andam com a Pascoa, em dias de distancia dela.
#
# Carnaval e Corpus Christi sao ponto facultativo em ambito federal, nao
# feriado — mas Corpus Christi e feriado MUNICIPAL em Sao Paulo, e no Carnaval
# o escritorio nao abre. Para a conta que interessa aqui — "esperava-se
# trabalho neste dia?" — os dois sao nao.
#
# Quarta-feira de Cinzas entra pelo mesmo criterio, por decisao do gestor. Em
# ambito federal o ponto facultativo dela vale so ate as 14h; aqui o dia conta
# inteiro, porque a MS nao abre. Se um dia abrir a tarde, a tarde some da conta
# de ociosidade — e por isso ela esta escrita nomeada, e nao junto do Carnaval.
MOVEIS_PASCOA = {
    -48: "Carnaval (segunda)",
    -47: "Carnaval (terça)",
    -46: "Quarta-feira de Cinzas",
    -2:  "Sexta-Feira Santa",
    60:  "Corpus Christi",
}

ORIGEM_FERIADO = {}
for _grupo, _origem in ((FERIADOS_NACIONAIS, "nacional"),
                        (FERIADOS_SP_ESTADO, "estadual · SP"),
                        (FERIADOS_SP_CIDADE, "municipal · São Paulo")):
    for _md in _grupo:
        ORIGEM_FERIADO[_md] = _origem

# Nome antigo, mantido porque placar.py o reexporta. Continua sendo o conjunto
# de (mes, dia) dos nacionais fixos.
FERIADOS_BR = set(FERIADOS_NACIONAIS)


def _pascoa(ano):
    """Domingo de Pascoa daquele ano (algoritmo de Meeus/Butcher)."""
    a = ano % 19
    b, c = divmod(ano, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ll = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ll) // 451
    mes = (h + ll - 7 * m + 114) // 31
    dia = ((h + ll - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def feriados_do_ano(ano):
    """{date: (nome, origem)} de todo feriado daquele ano.

    Os de data fixa saem das tabelas; os moveis saem da Pascoa, entao valem
    para qualquer ano sem ninguem ter que atualizar lista nenhuma.
    """
    fora = {}
    for grupo in (FERIADOS_NACIONAIS, FERIADOS_SP_ESTADO, FERIADOS_SP_CIDADE):
        for (m, d), nome in grupo.items():
            fora[date(ano, m, d)] = (nome, ORIGEM_FERIADO[(m, d)])
    p = _pascoa(ano)
    for delta, nome in MOVEIS_PASCOA.items():
        origem = ("municipal · São Paulo" if nome == "Corpus Christi"
                  else "nacional" if nome == "Sexta-Feira Santa"
                  else "ponto facultativo")
        fora[p + timedelta(days=delta)] = (nome, origem)
    return fora


def feriados_do_mes(ano, mes):
    """[(date, nome, origem)] daquele mes, em ordem. Vazio quando nao ha."""
    return sorted((d, nome, origem)
                  for d, (nome, origem) in feriados_do_ano(ano).items()
                  if d.month == mes)


def nome_do_feriado(data):
    """O nome do feriado naquele dia, ou "" se for dia comum."""
    return (feriados_do_ano(data.year).get(data) or ("", ""))[0]


# O RECESSO (dono, 30/12): periodo coletivo aprovado em Ponto > Abonos sai do
# calendario como um feriado. Lido UMA vez e guardado com prazo: `eh_dia_util`
# roda em laco (dia x pessoa x cartao), e ler a planilha a cada chamada seria
# rede no meio da conta. Sem planilha, nenhum dia de recesso — o dia continua
# util, e nada e abonado por engano.
_recesso_cache = {"ts": None, "dias": frozenset()}
RECESSO_CACHE_SEG = 600


def dias_de_recesso():
    """{date} do recesso coletivo aprovado (`abonos.dias_de_recesso`)."""
    import time as _t_rc
    _ts = _recesso_cache["ts"]
    if _ts is not None and (_t_rc.time() - _ts) < RECESSO_CACHE_SEG:
        return _recesso_cache["dias"]
    dias = frozenset()
    try:
        import abonos as _ab
        dias = frozenset(_ab.dias_de_recesso(_lista_abonos()))
    except Exception:
        pass
    _recesso_cache.update(ts=_t_rc.time(), dias=dias)
    return dias


def eh_dia_util(data, conta_recesso=True):
    """Dia em que se espera trabalho: nem fim de semana, nem feriado, nem
    recesso coletivo aprovado.

    `conta_recesso=False` e so para a FOLHA, que segura o recesso ate o dono
    decidir como ele se paga (Triagem, 30/12): pago como feriado, descontado
    do banco ou ferias coletivas sao regras de RH diferentes.

    UMA pergunta, UMA resposta. Ela estava escrita em cinco lugares, e em
    quatro deles como `weekday() < 5` — so o ritmo da meta olhava o calendario
    de feriados. Entao o painel dizia "22 dias uteis no mes" e, no mesmo mes,
    cobrava ociosidade e tempo de execucao de 23.

    Feriado nacional, estadual de Sao Paulo, municipal da capital e os que
    andam com a Pascoa: todos contam igual aqui.
    """
    if data.weekday() >= 5 or data in feriados_do_ano(data.year):
        return False
    return not (conta_recesso and data in dias_de_recesso())


def dias_uteis_do_mes(ano, mes, ate=None):
    """(total_de_dias_uteis, decorridos_ate_o_dia). `ate` em dia do mes.

    Uma conta so, porque o ritmo da meta do time, o da meta individual e o da
    entrada na meta perguntam a mesma coisa: quanto do mes ja passou, em dias
    de trabalho.
    """
    import calendar as _cal_du
    _, n_dias = _cal_du.monthrange(ano, mes)

    def _conta(ate_dia):
        return sum(1 for d in range(1, min(ate_dia, n_dias) + 1)
                   if eh_dia_util(date(ano, mes, d)))

    return _conta(n_dias), _conta(ate if ate is not None else n_dias)


def ritmo_do_mes(filtro_mes, meta_eq, saldo_eq, hoje=None):
    """Como esta o ritmo do mes, ou None se nao for o mes corrente.

    Devolve {"cor", "icone", "pct", "esperado", "projecao", "dias_uteis",
             "sobra", "estado"} — estado e "acima", "dentro" ou "abaixo".

    E a cor daqui que pinta o velocimetro da Meta Mensal: a porcentagem da meta
    diz onde a equipe chegou, o ritmo diz se ela chega. No comeco do mes qualquer
    equipe esta longe da meta, e um mostrador vermelho no dia 2 nao informa nada.
    """
    # BRASILIA, e nao o container: esta funcao decide MES e DIA. As 21h do
    # dia 30 o container ja esta no dia 1 do mes seguinte, e `ritmo_do_mes`
    # devolvia None — o velocimetro da Meta Mensal perdia a cor no fim do mes,
    # justo quando ela importa.
    hoje = hoje or agora_br()
    if not filtro_mes or (filtro_mes[0], filtro_mes[1]) != (hoje.year, hoje.month):
        return None
    total_uteis, decorridos = dias_uteis_do_mes(
        filtro_mes[0], filtro_mes[1], hoje.day)
    if total_uteis <= 0 or decorridos <= 0:
        return None

    esperado = meta_eq / total_uteis * decorridos
    pct = (saldo_eq - esperado) / esperado * 100 if esperado > 0 else 0
    if pct > 10:
        estado, cor, icone = "acima", "#1BAF7A", "📈"
    elif pct < -10:
        estado, cor, icone = "abaixo", "#E34948", "📉"
    else:
        estado, cor, icone = "dentro", "#EDA100", "📊"
    return {"cor": cor, "icone": icone, "pct": pct, "estado": estado,
            "esperado": esperado, "sobra": saldo_eq - esperado,
            "projecao": saldo_eq / decorridos * total_uteis,
            "dias_uteis": decorridos}


# ── API ────────────────────────────────────────────────────────────────────────
# Cache manual simples (evita decorator @st.cache_data que exige streamlit importado)
def _crono(rotulo, seg, detalhe=""):
    """Registra a medicao, se o cronometro estiver disponivel.

    Envolvido em try: este modulo tambem roda fora do Streamlit (scripts de
    teste), e medicao nunca pode derrubar calculo.
    """
    try:
        import cronometro
        cronometro.marcar(rotulo, seg, detalhe)
    except Exception:
        pass


import pre_leitura as _pre_leitura


# O QUADRO DO TRELLO É UMA CÓPIA DA PRÉ-LEITURA (30/12). Era um cache de módulo
# de 30 s: vencido, o clique pagava 4 GETs (~1,1 s na Apuração do mês), e todo
# deploy o zerava. Como cópia, ele é renovado POR TRÁS enquanto alguém usa (o
# clique nunca espera a rede depois da primeira leitura) e entra no arquivo
# que sobrevive ao deploy. O do Painel de Metas (`placar._buscar_board`) é este
# MESMO objeto: as duas telas fazem as mesmas 4 consultas (Forma 5).
@_pre_leitura.copia(30)
def _buscar_board():
    """Busca listas, cards, membros e campos customizados do Trello.
    Para invalidar: _buscar_board.clear() (suja a cópia; a próxima leitura vai
    à rede)."""
    import time
    _t0_board = time.perf_counter()

    if not TRELLO_KEY:
        return None, None, None, None, None, None
    base = "https://api.trello.com/1"
    auth = {"key": TRELLO_KEY, "token": TRELLO_TOKEN}
    r_l = _req_get(f"{base}/boards/{BOARD_ID}/lists", params={**auth, "fields": "id,name"}, timeout=_HTTP_TIMEOUT)
    listas = {l["id"]: l["name"] for l in r_l.json()} if r_l.ok else {}
    r_c = _req_get(f"{base}/boards/{BOARD_ID}/cards", params={
        **auth,
        # idLabels e o estado ATUAL das etiquetas do cartao. E a ancora final da
        # reconstrucao da linha do tempo: o estado depois da ultima mudanca.
        "fields": ("id,name,idList,idMembers,labels,idLabels,due,dueComplete,"
                   "customFieldItems,dateLastActivity"),
        "customFieldItems": "true",
    }, timeout=_HTTP_TIMEOUT)
    cards = r_c.json() if r_c.ok else []
    r_m = _req_get(f"{base}/boards/{BOARD_ID}/members", params={**auth, "fields": "id,username"}, timeout=_HTTP_TIMEOUT)
    membros_map = {m["id"]: m["username"] for m in r_m.json()} if r_m.ok else {}
    r_cf = _req_get(f"{base}/boards/{BOARD_ID}/customFields", params=auth, timeout=_HTTP_TIMEOUT)
    campos = r_cf.json() if r_cf.ok else []
    id_p = next((c["id"] for c in campos if c.get("name", "").upper() == "PONTOS"), None)
    id_t = next((c["id"] for c in campos if "TEMPO ACUMULADO" in c.get("name", "").upper()), None)
    id_i = next((c["id"] for c in campos if "INTERROMPIDO" in c.get("name", "").upper()), None)

    result = (listas, cards, membros_map, id_p, id_t, id_i)
    _crono("Trello: board", time.perf_counter() - _t0_board, "MISS")
    return result

def _buscar_board_clear():
    """Invalida a cópia de _buscar_board."""
    _buscar_board.clear()


# ── Tempo de execução medido pelas etiquetas ───────────────────────────────────
# O tempo NÃO é a idade do cartão. Um cartão pode ficar dias em PENDENTE sem
# ninguém tocar nele. O relógio corre enquanto EM ANDAMENTO (ou FILMAGEM) está no
# cartão e PARA enquanto houver etiqueta de interrupção — inclusive se a pessoa
# esquecer de tirar EM ANDAMENTO. Interrupção pausa; não desconta.
LABEL_FILMAGEM        = "FILMAGEM"
LABEL_EM_ANDAMENTO    = "EM ANDAMENTO"
LABEL_INTERROMPIDO_MS = "INTERROMPIDO MS"
LABEL_INTERROMPIDO    = "INTERROMPIDO"
# Posta no fim do dia no que ficou pela metade, para retomar amanha. Conta como
# interrupcao, nao como "sem etiqueta": se alguem esquecer EM ANDAMENTO no
# cartao, o relogio voltaria a andar sozinho as 9h do dia seguinte e a pessoa
# apareceria trabalhando sem ter tocado no cartao — o que esconde ociosidade.
# Com ela ativa o relogio so volta quando alguem a tira.
LABEL_FIM_EXPEDIENTE  = "FIM DE EXPEDIENTE"
LABELS_TRABALHO    = {LABEL_FILMAGEM, LABEL_EM_ANDAMENTO}
LABELS_INTERRUPCAO = {LABEL_INTERROMPIDO_MS, LABEL_INTERROMPIDO,
                      LABEL_FIM_EXPEDIENTE,
                      # variacao provavel na hora de digitar no Trello
                      "FIM DO EXPEDIENTE"}

# Fuso de Brasília. As ações do Trello vêm em UTC e o expediente é local: sem
# converter, o corte pelo horário de trabalho erraria em 3 horas.
FUSO = timezone(timedelta(hours=-3))


def agora_br():
    """A hora de Brasília, sem fuso colado — a PORTA ÚNICA deste repositório.

    O container do Railway roda em UTC. `datetime.now()` cru serve enquanto os
    dois lados da conta são UTC (expiração de token contra token gravado, por
    exemplo), e NÃO serve em dois casos:

      1. o valor é LIDO POR GENTE — o carimbo do Histórico mostrava 17h para
         quem tinha gerado às 14h;
      2. o valor vira MÊS ou DIA — às 21h do dia 30 o container já está no dia
         1º, e o chat respondia a pontuação do mês errado.

    Devolve sem `tzinfo` de propósito: quase todo leitor desta base compara com
    data ingênua, e devolver com fuso trocaria um erro de três horas por um
    `TypeError` — que já derrubou produção duas vezes aqui.
    """
    return datetime.now(FUSO).replace(tzinfo=None)


def hoje_br():
    """A data de Brasília. Ver `agora_br`."""
    return agora_br().date()

# Expediente — fonte única (relogio_ponto.py importa daqui).
HORARIO_PADRAO = {"entrada": time(9, 0), "fim": time(18, 0)}
HORARIOS = {"myrelladesouza": {"entrada": time(8, 45), "fim": time(17, 45)}}
# Horario contratual lido da RHiD: 09:00-13:30 / 14:30-18:00. O intervalo real
# e 13h30 as 14h30 — antes o codigo descontava 12h as 13h, hora em que a equipe
# esta trabalhando, e contava 13h30 as 14h30, hora em que esta almocando.
ALMOCO = (time(13, 30), time(14, 30))
# Tres faixas, nao duas. Ate FOLGA nao registra nada; de FOLGA ate TOLERANCIA
# consome uma tolerancia; passou de TOLERANCIA, e atraso.
#
#   entrada 09:00 ->  ate 09:05 nada · 09:06 a 09:10 tolerancia · 09:11 atraso
#
# Antes so havia duas faixas (ate 09:05 tolerancia, depois atraso), e chegar
# 09:01 ja gastava uma tolerancia.
FOLGA_ENTRADA_MIN = 5
TOLERANCIA_ENTRADA_MIN = 10
ALMOCO_MINUTOS = 60
# A volta do almoco tem DUAS faixas, nao tres: cinco minutos livres e, passando
# disso, atraso direto. A faixa de tolerancia existe so na entrada do
# expediente.
FOLGA_ALMOCO_MIN = 5

# Sao 7h de servico dentro das 8h disponiveis — regra do dono. O relogio do
# cartao para na setima hora do dia, e o que passar disso nao entra nem como
# trabalho nem como ociosidade.
#
# Vale para os dois caminhos, e e o que conserta o dia sem RHiD: o contrato
# soma 8h de janela (09:00–13:30 = 4h30 e 14:30–18:00 = 3h30), e sem teto essa
# hora a mais virava ociosidade de graca para quem nao almocou no horario. Com
# o teto, sobra a mesma cota para todo mundo.
TETO_DIA_MIN = 420

# Teto de segurança: etiqueta esquecida por meses não vira varredura infinita.
MAX_DIAS_INTERVALO = 60


def almoco_de(username):
    """(inicio, fim) do almoço da pessoa. A planilha manda; ALMOCO é reserva.

    O almoço não é o mesmo para todo mundo — 12h–13h, 12h30–13h30 e
    13h30–14h30 convivem no mesmo time. Escrito no código, cada troca de escala
    viraria deploy, e um nome faltando ali é uma pessoa com o almoço contado
    como trabalho, sem nada na tela dizendo por quê.

    Isto só vale para o dia SEM batida: quando a RHiD responde, a janela sai do
    relógio e nem o almoço da planilha é consultado.
    """
    if not username:
        return ALMOCO
    try:
        import equipe_config as _ec
        return _ec.almocos().get(username) or ALMOCO
    except Exception:
        return ALMOCO


def horario_de(username):
    """Expediente do colaborador (quem não tem exceção usa o padrão)."""
    return HORARIOS.get(username, HORARIO_PADRAO)


_acoes_cache = {}   # chave -> {"ts": float, "data": {card_id: [acoes]}}
# UMA leitura de ações por vez (30/12): o aquecimento do boot e das 6h leva
# ~100 s, e o clique que chega no meio dele ESPERA a leitura em curso e usa o
# resultado, em vez de abrir uma segunda leitura de 120 dias em paralelo.
import threading as _th_cru
_TRAVA_CRU = _th_cru.Lock()
_TRAVA_CRU_FUNDO = _th_cru.Lock()

# Teto dos caches de modulo.
#
# As entradas tinham prazo de validade na LEITURA e nunca eram removidas: uma
# entrada vencida continuava ocupando memoria com o board inteiro de acoes
# agrupadas por cartao, e a chave muda a cada janela de datas — cada mes que
# alguem abre no painel cria mais uma. Depois de horas de uso sao dezenas de
# copias do board vivas ao mesmo tempo.
#
# E memoria do PROCESSO, nao da sessao: cresce com a equipe inteira usando, o
# servidor comeca a passar mais tempo coletando lixo que respondendo, os reruns
# demoram e o WebSocket cai. Bate com o que foi medido — "no comeco quase todo
# clique pegava; depois de tres horas, de dois a seis cliques por acao".
_CACHE_VALIDADE_S = 300
_CACHE_MAX_ENTRADAS = 12


def _podar(cache, agora=None, validade=_CACHE_VALIDADE_S,
           maximo=_CACHE_MAX_ENTRADAS):
    """Descarta o que venceu e, se ainda for muito, o mais antigo.

    Itera sobre uma copia: estes dicionarios sao compartilhados por todas as
    sessoes, e outra pessoa escrevendo durante a leitura mudaria o tamanho no
    meio do laco.
    """
    if agora is None:
        # `_t` so existe dentro de outras funcoes deste modulo, que fazem
        # `import time as _t` localmente. Aqui ele nunca existiu: chamar _podar
        # sem `agora` levantava NameError. Os quatro chamadores de hoje sempre
        # passam a hora, entao nunca disparou — o proximo e que pagaria.
        import time as _t_podar
        agora = _t_podar.time()
    for chave, entrada in list(cache.items()):
        if agora - (entrada or {}).get("ts", 0) >= validade:
            cache.pop(chave, None)
    if len(cache) > maximo:
        for chave, _ in sorted(list(cache.items()),
                               key=lambda kv: (kv[1] or {}).get("ts", 0))[:len(cache) - maximo]:
            cache.pop(chave, None)
    return cache

# Última consulta de ações: por que veio vazia, quando vier. Sem isso, uma falha
# na API do Trello vira "0 minutos" em todo cartão — indistinguível de "ninguém
# trabalhou", que foi exatamente o que aconteceu.
ULTIMO_DIAGNOSTICO_ACOES = {
    "erro": None, "paginas": 0, "acoes": 0, "cartoes": 0, "http": None,
}

# Por que um cartao com historico acaba com tempo zero. Sem estes numeros, "161
# cartoes concluidos, nenhum com tempo medido" nao diz onde a conta se perde.
ULTIMO_DIAGNOSTICO_TEMPOS = {
    "cards": 0, "com_acoes": 0, "com_trecho": 0, "com_tempo_util": 0,
    "com_membro": 0, "etiquetas_vistas": {}, "tipos_vistos": {},
}

# Um diagnostico por filtro. As duas consultas (etiquetas e movimentacao)
# escreviam no MESMO dicionario, e a segunda apagava a primeira: a tela dizia
# "5000 acoes de etiqueta" quando aquilo era o resultado dos updateCard. Se a
# consulta de etiqueta falhasse, ninguem ficava sabendo.
DIAGNOSTICO_POR_FILTRO = {}


FILTRO_ETIQUETAS = ("addLabelToCard,removeLabelFromCard,"
                    "addMemberToCard,removeMemberFromCard")
FILTRO_MOVIMENTO = "updateCard"
# Quem ABRIU o cartao so existe na acao createCard, e ela nao vinha em nenhuma
# das duas consultas acima. Vem numa consulta propria de proposito: criacao e
# muito mais rara que updateCard, e juntar as duas faria uma empurrar a outra
# para fora da janela de paginas — o mesmo acidente que ja aconteceu com as
# etiquetas.
FILTRO_CRIACAO = "createCard"


def _buscar_acoes_board(desde_iso=None, max_paginas=10, filtro=None,
                        _sem_filtro=False, campos=None):
    """Histórico do board inteiro, agrupado por cartão.

    Uma chamada por página em vez de uma por cartão: a análise mensal passa por
    centenas de cartões, e um GET por cartão deixaria a tela inviável.

    As etiquetas e os updateCard sao buscados SEPARADAMENTE de proposito. Juntos
    numa consulta so, os updateCard — que sao a maioria esmagadora das acoes de
    um board ativo — enchiam as paginas e empurravam as etiquetas para fora da
    janela: 18 mil acoes lidas e nenhum trecho de trabalho encontrado.
    """
    import time as _t
    global _FILTRO_ETIQUETA_SERVE
    filtro = FILTRO_ETIQUETAS if filtro is None else filtro
    campos = campos or CAMPOS_ACAO
    chave = f"{desde_iso or 'tudo'}|{filtro or 'sem-filtro'}|{max_paginas}"
    agora = _t.time()
    cache = _acoes_cache.get(chave)
    if cache and agora - cache["ts"] < 300:
        _crono("Trello: ações", 0.0,
               f"HIT idade {agora - cache['ts']:.0f}s · {len(_acoes_cache)} entradas")
        # Repõe o diagnóstico da busca que gerou este cache. Sem isso a tela
        # mostrava "HTTP None · 0 ações" — parecendo falha, quando na verdade a
        # consulta tinha dado certo e só não foi refeita.
        _publicar_diag(filtro, cache.get("diag", {}))
        return cache["data"]

    if filtro == FILTRO_ETIQUETAS and _FILTRO_ETIQUETA_SERVE is False:
        diag = {"erro": None, "paginas": 0, "acoes": 0, "cartoes": 0, "http": None,
                "filtro": filtro, "tipos": {}, "direto_sem_filtro": True}
        por_card = _acoes_sem_filtro(desde_iso, diag)
        _publicar_diag(filtro, diag)
        _acoes_cache[chave] = {"ts": agora, "data": por_card, "diag": dict(diag)}
        _podar(_acoes_cache, agora)
        return por_card

    derivado = _filtrado_do_cru(desde_iso, filtro, campos, _sem_filtro)
    if derivado is not None:
        por_card, diag = derivado
        _publicar_diag(filtro, diag)
        _acoes_cache[chave] = {"ts": agora, "data": por_card, "diag": dict(diag)}
        _crono("Trello: ações", _t.time() - agora,
               f"da base guardada · {filtro[:20]} · {diag['acoes']} ações")
        _podar(_acoes_cache, agora)
        return por_card

    diag = {"erro": None, "paginas": 0, "acoes": 0, "cartoes": 0, "http": None,
            "filtro": filtro, "tipos": {}}

    if not TRELLO_KEY:
        diag["erro"] = "Credenciais do Trello não configuradas."
        _publicar_diag(filtro, diag)
        return {}

    base = "https://api.trello.com/1"
    auth = {"key": TRELLO_KEY, "token": TRELLO_TOKEN}
    por_card = {}
    antes = None
    for _ in range(max_paginas):
        params = {**auth, "limit": 1000, **campos}
        if filtro:
            params["filter"] = filtro
        if desde_iso:
            params["since"] = desde_iso
        if antes:
            params["before"] = antes
        try:
            r = requests.get(f"{base}/boards/{BOARD_ID}/actions", params=params, timeout=30)
        except Exception as e:
            diag["erro"] = f"Falha de conexão com o Trello: {str(e)[:150]}"
            break
        diag["http"] = r.status_code
        if not r.ok:
            diag["erro"] = f"Trello respondeu {r.status_code}: {r.text[:150]}"
            break
        try:
            lote = r.json()
        except Exception:
            diag["erro"] = "Trello devolveu resposta que não é JSON."
            break
        diag["paginas"] += 1
        if not lote:
            break
        diag["acoes"] += len(lote)
        for ac in lote:
            t = ac.get("type", "?")
            diag["tipos"][t] = diag["tipos"].get(t, 0) + 1
            cid = ac.get("data", {}).get("card", {}).get("id")
            if cid:
                por_card.setdefault(cid, []).append(ac)
        if len(lote) < 1000:
            break
        # Se a PRIMEIRA pagina cheia de uma consulta de etiqueta nao trouxe uma
        # unica acao de etiqueta, o filtro nao esta sendo respeitado — insistir
        # nas outras nove paginas so gasta tempo. Custava dez idas ao Trello em
        # toda partida do servidor.
        if (filtro == FILTRO_ETIQUETAS and not _sem_filtro
                and not any(t in diag["tipos"] for t in TIPOS_ETIQUETA)):
            break
        antes = lote[-1].get("date")
    else:
        # Saiu pelo teto de paginas: existe historico mais antigo que nao foi
        # lido. Sem marcar isso, tempo faltando parece "ninguem trabalhou".
        diag["truncado"] = True

    diag["cartoes"] = len(por_card)
    if not por_card and not diag["erro"]:
        diag["erro"] = ("O Trello respondeu, mas não devolveu nenhuma ação "
                        f"para o filtro {filtro} no período.")

    # A consulta de etiquetas voltou sem NENHUMA acao de etiqueta: ou o board nao
    # emite addLabelToCard, ou o filtro nao foi respeitado. Em vez de medir zero
    # em silencio, refaz uma vez sem filtro e separa aqui — custa uma consulta a
    # cada cinco minutos e e o que faz o tempo de execucao existir.
    if filtro == FILTRO_ETIQUETAS and not diag["erro"] and not _sem_filtro:
        _FILTRO_ETIQUETA_SERVE = any(t in diag["tipos"] for t in TIPOS_ETIQUETA)
        if not _FILTRO_ETIQUETA_SERVE:
            por_card = _acoes_sem_filtro(desde_iso, diag)

    _publicar_diag(filtro, diag)
    _acoes_cache[chave] = {"ts": agora, "data": por_card, "diag": dict(diag)}
    _crono("Trello: ações", _t.time() - agora,
           f"MISS chave={chave[:34]} · {len(_acoes_cache)} entradas")
    _podar(_acoes_cache, agora)
    return por_card


TIPOS_ETIQUETA = ("addLabelToCard", "removeLabelFromCard")


# AS CONSULTAS FILTRADAS SAEM DA BASE (30/12). A leitura crua pede ao Trello
# `filter=all` (_paginar_fatia): ela JÁ contém as etiquetas, os updateCard e
# os createCard. Na Apuração do mês, as 4 chaves (cru, etiquetas, movimento,
# criação) iam ao Trello cada uma por si, com cache de 5 min e sem sobreviver
# ao deploy — 97,7 s. Daqui elas saem da base guardada e incremental, filtradas
# por tipo e pela janela pedida. Fora daqui (vai ao Trello como antes): janela
# sem início, campos diferentes, a releitura de etiqueta sem filtro, ou a base
# com erro/truncada.
FILTRADO_DO_CRU = True


def _filtrado_do_cru(desde_iso, filtro, campos, sem_filtro):
    """(por_card, diag) tirados da leitura crua, ou None (vai ao Trello)."""
    if (not FILTRADO_DO_CRU or not desde_iso or not filtro or sem_filtro
            or dict(campos or {}) != dict(CAMPOS_ACAO)):
        return None
    cru = _acoes_cru_cache(desde_iso, _paginas_para(desde_iso))
    d_cru = DIAGNOSTICO_POR_FILTRO.get("cru") or {}
    if d_cru.get("erro") or d_cru.get("truncado"):
        return None
    tipos = set(filtro.split(","))
    por_card, contagem = {}, {}
    for cid, lista in (cru or {}).items():
        sel = [a for a in lista if a.get("type") in tipos and (a.get("date") or "") >= desde_iso]
        if sel:
            por_card[cid] = sel
            for a in sel:
                contagem[a["type"]] = contagem.get(a["type"], 0) + 1
    diag = {"erro": None, "paginas": 0, "acoes": sum(contagem.values()),
            "cartoes": len(por_card), "http": d_cru.get("http"), "filtro": filtro,
            "tipos": contagem, "da_base": True}
    if not por_card:
        # A mesma frase do caminho que vai ao Trello: quem lê o diagnóstico
        # não pode ver duas respostas para «não veio nada».
        diag["erro"] = ("O Trello respondeu, mas não devolveu nenhuma ação "
                        f"para o filtro {filtro} no período.")
    return por_card, diag

# Cache do mapa id-da-etiqueta -> nome. Preenchido sob demanda.
_MAPA_LABELS = {}

# Uma acao de troca de etiqueta, como o Trello mandou. A leitura crua acha 2463
# delas e o motor extrai zero evento — sem ver o JSON de verdade nao da para
# saber se o campo tem outro nome, se vem vazio, ou se o card do payload nao
# carrega idLabels. Deduzir ja custou duas rodadas.
AMOSTRA_ACAO_ETIQUETA = {"acao": None, "mapa_labels": 0}


def mapa_labels(forcar=False):
    """{id_da_etiqueta: NOME} do board.

    Necessario porque a mudanca de etiqueta nao vem como addLabelToCard neste
    board: ela aparece dentro do updateCard, e la so existem os IDs.
    """
    if _MAPA_LABELS and not forcar:
        return _MAPA_LABELS
    if not TRELLO_KEY:
        return _MAPA_LABELS
    try:
        r = requests.get(f"https://api.trello.com/1/boards/{BOARD_ID}/labels",
                         params={"key": TRELLO_KEY, "token": TRELLO_TOKEN,
                                 "limit": 1000}, timeout=20)
        if r.ok:
            for lb in r.json():
                if lb.get("id"):
                    _MAPA_LABELS[lb["id"]] = (lb.get("name") or "").upper().strip()
            AMOSTRA_ACAO_ETIQUETA["mapa_labels"] = len(_MAPA_LABELS)
    except Exception:
        pass
    return _MAPA_LABELS


def _mudanca_de_etiqueta(ac):
    """(adicionadas, removidas) de um updateCard que mexeu em idLabels.

    O board nao emite addLabelToCard: 8416 acoes lidas com filter=all e nenhuma
    de etiqueta. A troca de etiqueta esta aqui, na diferenca entre os idLabels
    de antes e os de depois.
    """
    dados = ac.get("data") or {}
    velho_ = dados.get("old") or {}
    if "idLabels" not in velho_:
        return (), ()
    antes = set(velho_.get("idLabels") or [])
    depois = set((dados.get("card") or {}).get("idLabels") or [])
    return tuple(depois - antes), tuple(antes - depois)
TIPOS_UTEIS = TIPOS_ETIQUETA + ("addMemberToCard", "removeMemberFromCard")

# O parametro filter do Trello nao reconhece addLabelToCard/removeLabelFromCard:
# ele devolve so as acoes de membro e descarta as de etiqueta em silencio. Era
# por isso que 314 cartoes tinham historico e NENHUM tinha etiqueta — e, sem
# etiqueta, nenhum trecho de trabalho e nenhum tempo de execucao.
#
# Depois da primeira resposta sem etiqueta, para de insistir na consulta
# filtrada: ela nao voltaria nada util e custa uma ida ao Trello.
_FILTRO_ETIQUETA_SERVE = None


def _publicar_diag(filtro, diag):
    """Guarda o diagnostico deste filtro e espelha o de etiquetas no global.

    O painel le ULTIMO_DIAGNOSTICO_ACOES; ele passa a ser sempre o da consulta
    de etiquetas, que e a que responde pelo tempo de execucao.
    """
    DIAGNOSTICO_POR_FILTRO[diag.get("filtro") or filtro] = dict(diag)
    if (diag.get("filtro") or filtro) == FILTRO_ETIQUETAS:
        ULTIMO_DIAGNOSTICO_ACOES.clear()
        ULTIMO_DIAGNOSTICO_ACOES.update(diag)


# Ritmo observado no board: cerca de 155 acoes por dia, contando updateCard. Uma
# pagina leva 1000. Com folga, seis dias por pagina.
DIAS_POR_PAGINA = 6
PAGINAS_MIN, PAGINAS_MAX = 5, 20


def _paginas_para(desde_iso):
    """Quantas paginas cobrem a janela pedida, sem filtro."""
    try:
        ini = datetime.fromisoformat((desde_iso or "").replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return PAGINAS_MAX
    dias = max(1, (datetime.now(timezone.utc) - ini).days)
    return max(PAGINAS_MIN, min(PAGINAS_MAX, -(-dias // DIAS_POR_PAGINA)))


# Campos que realmente usamos de cada acao. Sem isto o Trello manda junto o autor
# inteiro de cada uma das mil acoes da pagina — payload varias vezes maior para
# baixar e desserializar, em cada uma das paginas.
# O AUTOR (idMemberCreator) ENTROU EM 21/10: o dono precisou saber QUEM tirou
# o INTERROMPIDO de um cartão, e a tela do Trello não mostra troca de etiqueta
# neste board. É um id curto por ação — o autor inteiro continua de fora
# (memberCreator=false), que era o peso de verdade.
CAMPOS_ACAO = {"fields": "type,date,data,idMemberCreator", "memberCreator": "false",
               "reactions": "false"}
# A consulta de criacao ja pedia o autor antes de CAMPOS_ACAO pedir.
CAMPOS_ACAO_CRIACAO = {"fields": "type,date,data,idMemberCreator",
                       "memberCreator": "false", "reactions": "false"}

# Quantas fatias do periodo buscar ao mesmo tempo. A paginacao do Trello e
# sequencial (cada pagina depende da data da anterior), entao vinte paginas em
# fila eram vinte esperas somadas. Cortando o periodo em fatias independentes,
# cada uma pagina por conta propria e todas correm juntas.
FATIAS_PARALELAS = 6

# QUANTAS PÁGINAS CADA FATIA PODE PEDIR — e por que este número subiu.
#
# Era 5, calculado como "o orçamento de páginas dividido pelas fatias". Com
# 6 fatias cobrindo 120 dias, cada uma cobre 20 dias: 5.000 ações para 20
# dias são 250 AÇÕES POR DIA antes de truncar. Um board de 685 cartões com a
# equipe trabalhando passa disso sem esforço — cada movimento, etiqueta,
# membro, comentário e campo alterado conta uma.
#
# E truncar aqui não é perder "um pedaço qualquer": `_paginar_fatia` vai do
# mais NOVO para o mais ANTIGO, então o que fica de fora são as ações mais
# antigas da fatia — que são justamente as CONCLUSÕES. Sem a ação de
# conclusão, `_mes_card` devolve None e o cartão sai do mês. Foi essa a
# pontuação que a equipe viu cair a partir de 25/09.
#
# ISTO NÃO CUSTA REQUISIÇÃO À TOA. `_paginar_fatia` para sozinha assim que
# um lote volta com menos de 1000: quem tem pouco histórico continua fazendo
# uma ou duas páginas. O teto existe para não girar sem fim, e não para
# caber num orçamento — e agora, quando ele é alcançado, é sinal de verdade,
# e o aviso de janela truncada sobe na tela.
PAGINAS_POR_FATIA = 30


def _fatias_do_periodo(desde_iso, n, agora=None):
    """Divide [desde, agora] em n intervalos (mais novo primeiro).

    AS BORDAS SÃO ANCORADAS NA HORA CHEIA, e isso é o conserto de um defeito
    que custou caro.

    Elas vinham de `datetime.now()` cru, então MUDAVAM a cada leitura. Uma
    ação de conclusão perto de uma borda caía na fatia A numa leitura e na
    fatia B na seguinte; se a fatia que a recebeu estourasse o teto de
    páginas, ela se perdia — `_paginar_fatia` vai do mais NOVO para o mais
    ANTIGO, então o que fica de fora é justamente a conclusão antiga. Sem
    ela, `_mes_card` devolve None e o cartão SAI do mês. Na leitura seguinte
    as bordas mudavam outra vez e o cartão voltava.

    O sintoma na tela: Myrella 2.143 → 2.163 → 2.133 em minutos, sem ninguém
    tocar no quadro (dono, 29/09). Do tamanho de um cartão, para cima e para
    baixo, porque era um cartão mesmo.

    Ancorar na hora cheia não perde nada: a fatia mais nova continua ABERTA
    (`None`), então tudo o que aconteceu depois dela entra do mesmo jeito.
    """
    try:
        ini = datetime.fromisoformat((desde_iso or "").replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return [(desde_iso, None)]
    fim = (agora or datetime.now(timezone.utc)).replace(
        minute=0, second=0, microsecond=0)
    if fim <= ini:
        return [(desde_iso, None)]
    passo = (fim - ini) / n
    saida = []
    for i in range(n):
        a = ini + passo * i
        b = ini + passo * (i + 1)
        # Um minuto de sobreposicao entre fatias vizinhas: se o Trello tratar
        # since/before como exclusivos, uma acao exatamente na fronteira se
        # perderia. Acao repetida e inofensiva — as etiquetas entram num
        # conjunto e os dicionarios sao por cartao —, acao faltando nao e.
        a = a - timedelta(minutes=1)
        saida.append((a.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                      None if i == n - 1 else b.strftime("%Y-%m-%dT%H:%M:%S.000Z")))
    return list(reversed(saida))


def _paginar_fatia(desde_iso, ate_iso, max_paginas):
    """Paginacao de UMA fatia. Devolve (acoes, tipos, erro, http, paginas, truncado)."""
    base = "https://api.trello.com/1"
    auth = {"key": TRELLO_KEY, "token": TRELLO_TOKEN}
    acoes, tipos, antes = [], {}, ate_iso
    erro, http, paginas, truncado = None, None, 0, False
    for _ in range(max_paginas):
        # filter=all EXPLICITO. Omitir o parametro nao significa "tudo": o Trello
        # aplica um subconjunto padrao, e a leitura crua voltou com 8411 acoes e
        # nenhuma de etiqueta. Pedindo all, ou as acoes de etiqueta aparecem, ou
        # fica provado que o feed do board realmente nao as tem.
        params = {**auth, "limit": 1000, "filter": "all", **CAMPOS_ACAO}
        if desde_iso:
            params["since"] = desde_iso
        if antes:
            params["before"] = antes
        try:
            r = requests.get(f"{base}/boards/{BOARD_ID}/actions",
                             params=params, timeout=30)
        except Exception as e:
            erro = f"Falha de conexão com o Trello: {str(e)[:150]}"
            break
        http = r.status_code
        if not r.ok:
            erro = f"Trello respondeu {r.status_code}: {r.text[:150]}"
            break
        try:
            lote = r.json()
        except Exception:
            erro = "Trello devolveu resposta que não é JSON."
            break
        paginas += 1
        if not lote:
            break
        for ac in lote:
            t = ac.get("type", "?")
            tipos[t] = tipos.get(t, 0) + 1
        acoes.extend(lote)
        if len(lote) < 1000:
            break
        antes = lote[-1].get("date")
    else:
        truncado = True
    return acoes, tipos, erro, http, paginas, truncado


def _acoes_cru(desde_iso, max_paginas, diag):
    """Historico sem filtro do periodo inteiro, em fatias buscadas em paralelo.

    Devolve {card_id: [acoes]} com TODOS os tipos — a mesma leitura serve para
    etiqueta, membro e movimentacao, em vez de uma consulta para cada.
    """
    from concurrent.futures import ThreadPoolExecutor

    n = min(FATIAS_PARALELAS, max(1, max_paginas))
    fatias = _fatias_do_periodo(desde_iso, n)
    # O TETO NÃO SE DIVIDE MAIS ENTRE AS FATIAS.
    #
    # Dividir o orçamento dava 5 páginas por fatia — 250 ações/dia — e as
    # fatias não têm o mesmo volume: a que pega uma semana de pico trunca
    # enquanto as outras sobram. Cada uma vai até o fim do que tem, com o
    # mesmo teto de segurança.
    por_fatia = PAGINAS_POR_FATIA

    with ThreadPoolExecutor(max_workers=len(fatias)) as ex:
        resultados = list(ex.map(
            lambda f: _paginar_fatia(f[0], f[1], por_fatia), fatias))

    por_card = {}
    for acoes, tipos, erro, http, paginas, truncado in resultados:
        diag["paginas"] += paginas
        diag["acoes"] += len(acoes)
        if http is not None:
            diag["http"] = http
        if erro and not diag.get("erro"):
            diag["erro"] = erro
        if truncado:
            diag["truncado"] = True
        for t, q in tipos.items():
            diag["tipos"][t] = diag["tipos"].get(t, 0) + q
        for ac in acoes:
            cid = (ac.get("data") or {}).get("card", {}).get("id")
            if cid:
                por_card.setdefault(cid, []).append(ac)
    return por_card


def _cru_que_cobre(desde_iso, agora):
    """Leitura crua ja em cache que alcance MAIS longe que a pedida.

    A fila olha 30 dias e a Analise olha 120. Sem isto, abrir as duas telas
    varria o board duas vezes — sendo que a leitura de 120 dias ja contem, por
    definicao, tudo o que a de 30 dias traria.
    """
    melhor = None
    # list(): o cache e escrito pelas buscas em paralelo e por execucoes
    # sobrepostas do script (todo Enter num campo dispara uma). Percorrer o dict
    # vivo levanta "dictionary changed size during iteration" e derruba a pagina
    # inteira — o painel some e sobra o traceback.
    for chave, c in list(_acoes_cache.items()):
        if not str(chave).startswith("cru|") or agora - c["ts"] >= 300:
            continue
        desde_cache = str(chave).split("|")[1]
        if desde_cache <= (desde_iso or ""):
            if melhor is None or desde_cache < melhor[0]:
                melhor = (desde_cache, c)
    return melhor[1] if melhor else None


# ── LEITURA POR PARTES DO HISTÓRICO (dono, 06/12) ─────────────────────────────
# «Fazer uma leitura inteira uma vez por dia, na parte da manhã. No decorrer
# do dia, somente da última linha para baixo.» — «leitura completa às 6h».
#
# Antes: a cada 5 minutos o cache vencia e o Studio relia 120 DIAS de ações
# (6 fatias em paralelo, até 30 páginas de mil cada), dentro do clique de
# alguém. Agora a leitura completa fica guardada como BASE, e o cache vencido
# pede ao Trello só o que veio DEPOIS da ação mais nova da base — uma página.
#
# Ação do Trello não muda depois de criada: o que é novo está sempre no fim.
# O que a base NÃO vê até a próxima leitura completa é ação APAGADA (cartão
# excluído) — é exatamente a troca que o dono escolheu: a leitura das 6h
# acerta isso todo dia.
#
# Volta à leitura completa, em vez de remendar, quando: não há base (o
# processo acabou de subir), a base é de antes das 6h de hoje, a janela
# pedida é mais longa que a da base, a base veio com erro ou truncada, ou a
# leitura das novas falhou/truncou. Na dúvida, o caminho é o de antes.
_BASE_CRU = {}
HORA_LEITURA_COMPLETA = 6     # horário de Brasília
SOBREPOSICAO_MIN = 5          # relê 5 min antes da ação mais nova; repetida sai pelo id


def _ultima_leitura_completa_devida(agora_dt=None):
    """A última 6h de Brasília que já passou — a base tem de ser posterior a ela."""
    a = (agora_dt or datetime.now(timezone.utc)).astimezone(FUSO)
    seis = a.replace(hour=HORA_LEITURA_COMPLETA, minute=0, second=0, microsecond=0)
    if a < seis:
        seis -= timedelta(days=1)
    return seis


def _chave_acao(ac):
    """Identidade da ação. O Trello manda `id` em toda ação; sem ele, o
    conteúdo inteiro faz as vezes — repetida nunca entra duas vezes."""
    if ac.get("id"):
        return ac["id"]
    import json as _json_ch
    return _json_ch.dumps(ac, sort_keys=True, default=str)


def _guardar_base_cru(desde_iso, por_card, diag, agora_dt=None):
    datas = [a.get("date") or "" for l in por_card.values() for a in l]
    _BASE_CRU["base"] = {
        "desde": desde_iso or "",
        "por_card": por_card,
        "chaves": {_chave_acao(a) for l in por_card.values() for a in l},
        "ultima": max(datas) if datas else "",
        "completa_em": agora_dt or datetime.now(timezone.utc),
        "diag": dict(diag),
    }
    _guardar_fora(forcar=True)


# A BASE SOBREVIVE AO DEPLOY (dono, 30/12): «o ideal é de fato ele não perder».
# Ela é gravada no Drive por trás (`base_guardada.py`) a cada leitura completa
# e, no máximo de 10 em 10 min, a cada incremento; o processo novo a carrega
# na primeira leitura e segue só com as ações novas.
GUARDAR_BASE_FORA = True


def _guardar_fora(forcar=False):
    if not GUARDAR_BASE_FORA or not _BASE_CRU.get("base") or \
            _BASE_CRU["base"]["diag"].get("erro") or _BASE_CRU["base"]["diag"].get("truncado"):
        return None
    try:
        import base_guardada as _bg
        return _bg.salvar_em_fundo(_BASE_CRU["base"], forcar=forcar)
    except Exception:
        return None


def _carregar_de_fora():
    """A base que o processo anterior gravou, ou None. Uma tentativa por processo."""
    if not GUARDAR_BASE_FORA:
        return None
    try:
        import base_guardada as _bg
        base, _erro = _bg.carregar(_chave_acao)
        return base
    except Exception:
        return None


# A LEITURA COMPLETA DAS 6h VAI PARA TRÁS (dono, 30/12): ela acerta as ações
# apagadas, mas quem a pagava era o primeiro clique do dia (~100 s). Agora o
# clique é servido pela base de ontem + as novas, e a completa roda numa
# thread; quando termina, troca a base de uma vez.
_COMPLETA_FUNDO = {"rodando": False, "thread": None}


def _completa_em_fundo(desde_iso, max_paginas):
    with _TRAVA_CRU_FUNDO:
        if _COMPLETA_FUNDO["rodando"]:
            return None
        _COMPLETA_FUNDO["rodando"] = True

    def _rodar():
        try:
            diag = {"erro": None, "paginas": 0, "acoes": 0, "cartoes": 0, "http": None,
                    "filtro": "cru", "tipos": {}}
            por_card = _acoes_cru(desde_iso, max_paginas, diag)
            diag["cartoes"] = len(por_card)
            diag["leitura"] = "completa (das 6h, por trás)"
            if not diag.get("erro") and not diag.get("truncado"):
                with _TRAVA_CRU:
                    _guardar_base_cru(desde_iso, por_card, diag)
                    for k in [k for k in list(_acoes_cache) if str(k).startswith("cru|")]:
                        _acoes_cache.pop(k, None)
        except Exception:
            pass
        finally:
            _COMPLETA_FUNDO["rodando"] = False
    t = _th_cru.Thread(target=_rodar, daemon=True, name="trello-completa-6h")
    _COMPLETA_FUNDO["thread"] = t
    t.start()
    return t


def _incremento_cru(desde_iso, agora_dt=None):
    """(por_card, diag) com a base mais as ações novas, ou (None, motivo) quando
    só a leitura completa serve."""
    base = _BASE_CRU.get("base")
    if not base:
        base = _carregar_de_fora()
        if not base:
            return None, "sem base (processo novo)"
        _BASE_CRU["base"] = base
    if base["completa_em"] < _ultima_leitura_completa_devida(agora_dt):
        # Serve com a base de ontem + as novas; a completa vai para trás.
        _completa_em_fundo(base["desde"], _paginas_para(base["desde"]))
    if (desde_iso or "") < base["desde"]:
        return None, "janela mais longa que a base"
    if base["diag"].get("erro") or base["diag"].get("truncado"):
        return None, "base veio incompleta"
    if not base["ultima"]:
        return None, "base vazia"
    try:
        ult = datetime.fromisoformat(base["ultima"].replace("Z", "+00:00"))
    except ValueError:
        return None, "data da base ilegível"
    desde_novas = (ult - timedelta(minutes=SOBREPOSICAO_MIN)).strftime(
        "%Y-%m-%dT%H:%M:%S.000Z")
    acoes, tipos, erro, http, paginas, truncado = _paginar_fatia(
        desde_novas, None, PAGINAS_POR_FATIA)
    if erro or truncado:
        return None, f"leitura das novas falhou: {erro or 'truncada'}"
    novas = []
    chaves = set(base["chaves"])
    for ac in acoes:
        k = _chave_acao(ac)
        if k in chaves:
            continue
        chaves.add(k)
        novas.append(ac)
    # Cópia rasa, e troca inteira no fim: outra execução pode estar lendo a
    # base agora, e lista mexida no meio de uma leitura é página quebrada.
    por_card = dict(base["por_card"])
    por_cartao_novo = {}
    for ac in novas:   # o Trello devolve do mais novo para o mais antigo
        cid = (ac.get("data") or {}).get("card", {}).get("id")
        if cid:
            por_cartao_novo.setdefault(cid, []).append(ac)
    for cid, lista in por_cartao_novo.items():
        por_card[cid] = lista + por_card.get(cid, [])
    datas = [base["ultima"]] + [a.get("date") or "" for a in novas]
    diag = dict(base["diag"])
    diag["tipos"] = dict(diag.get("tipos") or {})
    for ac in novas:
        t = ac.get("type", "?")
        diag["tipos"][t] = diag["tipos"].get(t, 0) + 1
    diag["acoes"] = diag.get("acoes", 0) + len(novas)
    diag["paginas"] = diag.get("paginas", 0) + paginas
    diag["cartoes"] = len(por_card)
    if http is not None:
        diag["http"] = http
    diag["leitura"] = f"só as novas: {len(novas)}"
    _BASE_CRU["base"] = {**base, "por_card": por_card, "chaves": chaves,
                         "ultima": max(datas), "diag": dict(diag)}
    _guardar_fora()
    return por_card, diag


def _acoes_cru_cache(desde_iso, max_paginas):
    """_acoes_cru com cache de 5 min — a leitura crua e cara e serve a todos.

    Cache vencido não relê tudo: pede só as ações novas (`_incremento_cru`).
    A leitura inteira fica para a primeira depois das 6h e para os casos em
    que a base não serve."""
    import time as _t
    chave = f"cru|{desde_iso}|{max_paginas}"
    agora = _t.time()
    c = _acoes_cache.get(chave) or _cru_que_cobre(desde_iso, agora)
    if c and agora - c["ts"] < 300:
        DIAGNOSTICO_POR_FILTRO["cru"] = dict(c.get("diag", {}))
        return c["data"]
    with _TRAVA_CRU:
        # Quem esperou a trava confere de novo: o aquecimento (ou outro clique)
        # pode ter acabado de ler exatamente isto.
        c = _acoes_cache.get(chave) or _cru_que_cobre(desde_iso, _t.time())
        if c and _t.time() - c["ts"] < 300:
            DIAGNOSTICO_POR_FILTRO["cru"] = dict(c.get("diag", {}))
            return c["data"]
        return _acoes_cru_ler(desde_iso, max_paginas, chave)


def _acoes_cru_ler(desde_iso, max_paginas, chave):
    """A leitura de verdade de `_acoes_cru_cache`: incremento, ou a completa.
    Sempre chamada com `_TRAVA_CRU` na mão."""
    import time as _t
    agora = _t.time()
    por_card, diag = _incremento_cru(desde_iso)
    if por_card is None:
        motivo = diag
        diag = {"erro": None, "paginas": 0, "acoes": 0, "cartoes": 0, "http": None,
                "filtro": "cru", "tipos": {}}
        por_card = _acoes_cru(desde_iso, max_paginas, diag)
        diag["cartoes"] = len(por_card)
        diag["leitura"] = f"completa ({motivo})"
        _guardar_base_cru(desde_iso, por_card, diag)
    DIAGNOSTICO_POR_FILTRO["cru"] = dict(diag)
    _acoes_cache[chave] = {"ts": agora, "data": por_card, "diag": dict(diag)}
    _crono("Trello: ações", _t.time() - agora,
           f"MISS {diag.get('leitura', '')} · chave={chave[:34]}")
    _podar(_acoes_cache, agora)
    return por_card


def aquecer_acoes():
    """Lê as ações do Trello da janela PADRÃO das telas (`_desde_padrao`, 120
    dias), com a mesma chave que as telas pedem. Chamada pela pré-leitura no
    boot e às 6h (30/12): sem isto, depois de todo deploy e na primeira leitura
    do dia, quem pagava a leitura inteira (~100 s) era o clique de alguém.
    Devolve quantos cartões leu.

    O mapa das etiquetas vem junto (30/12): era lido uma vez por processo, no
    1º clique de uma tela do Trello depois de todo deploy."""
    try:
        mapa_labels()
    except Exception:
        pass
    d = _desde_padrao()
    return len(_acoes_cru_cache(d, _paginas_para(d)) or {})


def diagnostico_do_movimento():
    """O diagnóstico da leitura de ações que `acoes_movimento` REALMENTE fez.

    DUAS CHAVES, E A TELA LIA A ERRADA. `acoes_movimento` tem dois caminhos:
    o filtrado, que publica o diagnóstico em `DIAGNOSTICO_POR_FILTRO`
    sob `FILTRO_MOVIMENTO`, e o cru — o que roda quando o filtro de etiqueta
    não serve —, que publica sob `"cru"`. Quem perguntava pela chave do
    filtro recebia `{}` no segundo caso: `truncado` falso, aviso mudo, com a
    janela truncada do outro lado.

    Foi isso que me fez concluir, em 29/09, que "não houve truncamento".
    Não havia era leitor na chave certa.

    Qualquer um dos dois truncado significa que uma ação de conclusão pode
    ter ficado de fora — e é a conclusão que decide o mês. Então o aviso sobe
    se QUALQUER leitura truncou, e não só a do caminho de hoje: `truncado`
    não é opinião sobre qual caminho rodou, é risco de ponto sumido.
    """
    saida = {}
    for chave in ("cru", FILTRO_MOVIMENTO):
        d = DIAGNOSTICO_POR_FILTRO.get(chave)
        if not d:
            continue
        for k, v in d.items():
            if k == "truncado":
                saida["truncado"] = bool(saida.get("truncado")) or bool(v)
            else:
                saida.setdefault(k, v)
    return saida


def acoes_movimento(desde_iso, max_paginas=5):
    """Acoes updateCard do periodo.

    Quando o filtro de etiqueta nao serve, a leitura crua ja foi feita e ja tem
    os updateCard dentro: reaproveita em vez de gastar mais cinco paginas.
    """
    if _FILTRO_ETIQUETA_SERVE is False:
        cru = _acoes_cru_cache(desde_iso, _paginas_para(desde_iso))
        return {cid: [a for a in acoes if a.get("type") == "updateCard"]
                for cid, acoes in cru.items()}
    return _buscar_acoes_board(desde_iso, max_paginas=max_paginas,
                               filtro=FILTRO_MOVIMENTO)


# O dia em que a medicao de demandas criadas entrou no ar. Antes disto o Studio
# nao lia a acao createCard, entao nao ha o que contar: periodo anterior nao
# mostra "0 demandas" — que se le como "nao criou nada" —, mostra que nao havia
# medicao. Zero mentiroso e pior que um traco honesto.
CORTE_CRIACAO = date(2026, 9, 2)


def criadores_de_cartao(desde_iso=None, max_paginas=5):
    """{card_id: {"por": id_do_membro, "quando": datetime}} de quem abriu cada um.

    So a acao createCard carrega o autor. A data vem junto porque sem ela a
    demanda cairia no periodo que estivesse aberto na tela, e nao no mes em que
    foi criada.
    """
    acoes = _buscar_acoes_board(desde_iso, max_paginas=max_paginas,
                                filtro=FILTRO_CRIACAO,
                                campos=CAMPOS_ACAO_CRIACAO)
    fora = {}
    for cid, lista in acoes.items():
        for ac in lista:
            if ac.get("type") != "createCard":
                continue
            autor = ac.get("idMemberCreator")
            if not autor:
                continue
            try:
                quando = datetime.fromisoformat(
                    ac["date"].replace("Z", "+00:00")).astimezone(FUSO)
            except Exception:
                continue
            # O cartao e criado uma vez; se vier repetido, o mais antigo manda.
            atual = fora.get(cid)
            if atual is None or quando < atual["quando"]:
                fora[cid] = {"por": autor, "quando": quando}
    return fora


def demandas_criadas(cards, listas, membros_map, criadores, filtro_mes=None,
                     id_pontos=None):
    """Quem abriu cada demanda, quanto ela valeu e em que coluna ela parou.

    {username: {"n": int, "pts": float, "colunas": {coluna: {"n","pts"}}}}

    A coluna e a de AGORA, e nao a da criacao: a demanda nasce na triagem e e
    movida para a coluna certa quando o gestor pontua. E a de agora que responde
    "que tipo de demanda essa pessoa gera".

    Conta so quem esta na equipe cadastrada. Isso tira de uma vez o cartao aberto
    pelo gestor, o aberto por automacao e o de quem ja saiu — nenhum deles e
    "demanda gerada pela equipe", e nenhum precisa estar escrito aqui pelo nome.
    """
    fora = {}
    for c in cards:
        info = criadores.get(c["id"])
        if not info:
            continue
        u = membros_map.get(info["por"], info["por"])
        if u not in MEMBROS_ATIVOS:
            continue
        q = info["quando"]
        if filtro_mes and (q.year, q.month) != tuple(filtro_mes):
            continue
        col = listas.get(c.get("idList"), "") or "(sem coluna)"
        pts = float(_num(c, id_pontos) or 0) if id_pontos else 0.0
        reg = fora.setdefault(u, {"n": 0, "pts": 0.0, "colunas": {}})
        reg["n"] += 1
        reg["pts"] += pts
        cc = reg["colunas"].setdefault(col, {"n": 0, "pts": 0.0})
        cc["n"] += 1
        cc["pts"] += pts
    return fora


def _acoes_sem_filtro(desde_iso, diag):
    """Historico sem filtro, guardando so etiqueta e membro.

    Plano B para quando o parametro filter nao devolve as acoes de etiqueta.
    """
    diag["plano_b"] = True
    # Sem filtro, os updateCard sao a maioria esmagadora das acoes. Com teto fixo
    # de 5 paginas, uma janela de 120 dias so enxergaria o ultimo mes de
    # etiquetas — e o resto do periodo ficaria sem tempo medido, em silencio.
    # O teto passa a acompanhar o tamanho da janela.
    bruto = _acoes_cru_cache(desde_iso, _paginas_para(desde_iso))
    por_card, achou = {}, 0
    AMOSTRA_ACAO_ETIQUETA["acao"] = None
    for cid, acoes in bruto.items():
        uteis = [a for a in acoes
                 if a.get("type") in TIPOS_UTEIS
                 or "idLabels" in ((a.get("data") or {}).get("old") or {})]
        if uteis:
            por_card[cid] = uteis
            achou += sum(1 for a in uteis
                         if a.get("type") in TIPOS_ETIQUETA
                         or "idLabels" in ((a.get("data") or {}).get("old") or {}))
            if AMOSTRA_ACAO_ETIQUETA["acao"] is None:
                for a in uteis:
                    if "idLabels" in ((a.get("data") or {}).get("old") or {}):
                        AMOSTRA_ACAO_ETIQUETA["acao"] = a
                        # Carrega o mapa agora: se ele vier vazio (endpoint fora
                        # do ar, board sem etiqueta nomeada), o contador na tela
                        # denuncia isso em vez de mostrar zero por nunca ter
                        # sido chamado.
                        mapa_labels()
                        break
    diag["plano_b_etiquetas"] = achou
    diag["plano_b_cartoes"] = len(por_card)
    diag["cartoes"] = len(por_card)
    sub = DIAGNOSTICO_POR_FILTRO.get("cru", {})
    diag["plano_b_acoes"] = sub.get("acoes", 0)
    diag["plano_b_truncado"] = sub.get("truncado", False)
    # Os tipos da leitura CRUA — sem isto nao da para saber o que sao as milhares
    # de acoes que chegam, so que etiqueta nao esta entre elas.
    diag["plano_b_tipos"] = dict(sub.get("tipos", {}))
    # Sobe os numeros da leitura crua para a linha principal. Sem isto o painel
    # mostrava "HTTP None · 0 pagina(s) · 0 acao(oes)" logo depois de ler oito
    # mil acoes — parecia falha de conexao onde houve leitura completa.
    for campo in ("paginas", "acoes"):
        diag[campo] = (diag.get(campo) or 0) + (sub.get(campo) or 0)
    diag["http"] = sub.get("http") or diag.get("http")
    if not achou:
        diag["erro"] = ("Nem com filtro nem sem filtro o Trello devolveu ação de "
                        "etiqueta neste período — o tempo de execução fica zerado.")
    return por_card


def _membros_no_inicio(acoes, membros_agora):
    """Quem estava no cartão ANTES da primeira ação da janela consultada.

    O histórico só cobre os últimos meses. Quem entrou no cartão antes disso não
    tem addMemberToCard dentro da janela e, sem esta reconstrução, o cartão
    parecia não ter membro nenhum — o tempo era medido mas não ia para ninguém,
    e o painel individual ficava vazio.

    Reconstrói desfazendo, de trás para frente, o que aconteceu na janela.
    """
    inicio = set(membros_agora or [])
    for ac in sorted(acoes, key=lambda a: a.get("date", ""), reverse=True):
        tipo = ac.get("type", "")
        dados = ac.get("data", {}) or {}
        mid = dados.get("idMember") or (dados.get("member") or {}).get("id")
        if not mid:
            continue
        if tipo == "addMemberToCard":
            inicio.discard(mid)     # entrou na janela: antes não estava
        elif tipo == "removeMemberFromCard":
            inicio.add(mid)         # saiu na janela: antes estava
    return inicio


def labels_do_card(card):
    """IDs das etiquetas que o cartao tem agora.

    Aceita as duas formas que a API devolve: idLabels (lista de ids) e labels
    (lista de objetos). Pedir so uma delas ja custou uma rodada — a consulta
    pedia labels e o codigo lia idLabels, entao a ancora vinha vazia.
    """
    ids = (card or {}).get("idLabels")
    if ids:
        return list(ids)
    return [l.get("id") for l in ((card or {}).get("labels") or []) if l.get("id")]


def _olds_com_autor(acoes):
    """[(data, conjunto_de_ids, id_do_autor)] de cada updateCard que mexeu em
    idLabels, em ordem no tempo. O autor é "" quando a ação não o traz."""
    saida = []
    for ac in acoes:
        old = ((ac.get("data") or {}).get("old") or {})
        if "idLabels" not in old:
            continue
        try:
            dt = datetime.fromisoformat(ac["date"].replace("Z", "+00:00"))
        except Exception:
            continue
        saida.append((dt, set(old.get("idLabels") or []), str(ac.get("idMemberCreator") or "")))
    saida.sort(key=lambda m: m[0])
    return saida


def _olds_do_cartao(acoes):
    """[(data, conjunto_de_ids)] de cada updateCard que mexeu em idLabels."""
    return [(dt, est) for dt, est, _a in _olds_com_autor(acoes)]


# Como interpretar data.old.idLabels: "antes" (o estado anterior a mudanca, que
# e o que a documentacao do Trello descreve) ou "depois" (o estado ja
# atualizado). Descoberto a partir dos proprios dados por _detectar_alinhamento.
ALINHAMENTO_OLD = {"modo": "depois", "iguais": 0, "diferentes": 0}


def _detectar_alinhamento(cards, acoes_board):
    """Descobre, pelos dados, o que data.old.idLabels significa neste board.

    O criterio e o ultimo registro de cada cartao: se o old da ultima mudanca
    ja bate com as etiquetas que o cartao tem AGORA, entao old traz o estado
    depois da mudanca. Se nao bate, old traz o estado de antes e a ultima
    transicao levou justamente ate as etiquetas atuais.

    Amostra que motivou isto — card e old identicos na mesma acao:
        "card": {"idLabels": ["6a16e9df..."]}
        "old":  {"idLabels": ["6a16e9df..."]}
    Comparar um com o outro dava diferenca vazia em todas as 2463 acoes.
    """
    iguais = diferentes = 0
    for c in cards:
        olds = _olds_do_cartao(acoes_board.get(c["id"], []))
        if not olds:
            continue
        if olds[-1][1] == set(labels_do_card(c)):
            iguais += 1
        else:
            diferentes += 1
    ALINHAMENTO_OLD.update({
        "modo": "depois" if iguais >= diferentes else "antes",
        "iguais": iguais, "diferentes": diferentes,
    })
    return ALINHAMENTO_OLD["modo"]


def _eventos_de_etiqueta(acoes, labels_agora=None, modo=None):
    """[(data, id_etiqueta, entrou)] a partir dos updateCard do cartao.

    Este board nao emite addLabelToCard: a troca de etiqueta vem como updateCard.
    Comparar data.old.idLabels com data.card.idLabels nao funciona — os dois vem
    IGUAIS, entao a diferenca era sempre vazia (1838 acoes entrando, zero evento
    saindo).

    A transicao esta entre acoes CONSECUTIVAS, nao dentro de uma. Com a lista de
    estados em ordem no tempo, cada mudanca e a diferenca entre um estado e o
    seguinte; a ponta que falta e o estado atual do cartao, que ja temos.
    """
    return [(dt, lid, entrou) for dt, lid, entrou, _a in
            _eventos_com_autor(acoes, labels_agora, modo)]


def _eventos_com_autor(acoes, labels_agora=None, modo=None):
    """[(data, id_etiqueta, entrou, id_do_autor)] — a MESMA conta de
    `_eventos_de_etiqueta`, que lê daqui; o autor é o da ação que levou ao
    estado novo, e "" quando a última troca aconteceu depois da janela lida.
    Uma conta só: duas cópias desta sequência passariam a discordar."""
    olds = _olds_com_autor(acoes)
    if not olds:
        return []
    modo = modo or ALINHAMENTO_OLD["modo"]
    atual = set(labels_agora or [])

    # Sequencia (data_da_mudanca, estado_resultante, autor).
    if modo == "depois":
        # old ja e o estado apos aquela acao.
        passos = list(olds)
        if atual != passos[-1][1]:
            # Houve mudanca depois da ultima acao lida (ou a janela cortou).
            passos.append((passos[-1][0], atual, ""))
        estado_inicial = set()
    else:
        # old e o estado anterior: o resultado de cada acao e o old da seguinte.
        passos = [(olds[i][0], olds[i + 1][1] if i + 1 < len(olds) else atual, olds[i][2])
                  for i in range(len(olds))]
        estado_inicial = olds[0][1]

    eventos, anterior = [], estado_inicial
    for dt, estado, autor in passos:
        for lid in estado - anterior:
            eventos.append((dt, lid, True, autor))
        for lid in anterior - estado:
            eventos.append((dt, lid, False, autor))
        anterior = estado
    return eventos


def historico_de_etiquetas(acoes, labels_agora, nomes, membros_map, modo=None):
    """[{"quando", "etiqueta", "o que", "quem"}] do cartão, do mais novo ao
    mais velho, em hora de Brasília (dono, 21/10: "dá para rastrear que essa
    etiqueta foi retirada?"). `nomes` = {id_etiqueta: NOME}; `membros_map` =
    {id_membro: username}. Pura."""
    fora = []
    for dt, lid, entrou, autor in _eventos_com_autor(acoes, labels_agora, modo):
        fora.append({"quando": dt.astimezone(FUSO).strftime("%d/%m %H:%M"),
                     "etiqueta": (nomes or {}).get(lid) or f"(id {lid[:6]})",
                     "o que": "colocou" if entrou else "tirou",
                     # Autor fora do quadro é, quase sempre, uma automação
                     # (Butler, Make) — o id fica na tela para conferir.
                     "quem": ((membros_map or {}).get(autor)
                              or (f"fora do quadro · automação? (id {autor[:8]})" if autor
                                  else "não registrado")),
                     "_dt": dt})
    fora.sort(key=lambda x: x["_dt"], reverse=True)
    for x in fora:
        x.pop("_dt")
    return fora


def intervalos_do_cartao(acoes, agora=None, membros_agora=None,
                         labels_agora=None):
    """Trechos em que o cartão esteve efetivamente em execução.

    Devolve [{"ini": dt, "fim": dt, "tipo": "filmagem"|"andamento",
              "membros": {id_membro}}], em UTC.

    Um trecho existe enquanto houver etiqueta de trabalho E nenhuma etiqueta de
    interrupção. É assim que INTERROMPIDO e INTERROMPIDO MS param o relógio
    mesmo com EM ANDAMENTO ainda no cartão — que é como a equipe usa.

    Cada trecho diz também COMO terminou, em "fim_tipo":

    - "encerrado"    — a etiqueta de trabalho saiu: fim normal, cartão entregue
    - "interrompido" — entrou INTERROMPIDO, INTERROMPIDO MS ou FIM DE EXPEDIENTE
    - "seguiu"       — mudou o membro ou a etiqueta e o trabalho continuou
    - "aberto"       — ainda está correndo agora

    Sem isso a linha do tempo desenhava todo bloco da mesma cor, e o bloco que
    alguém deixou aberto ficava igual ao que foi entregue.
    """
    agora = agora or datetime.now(timezone.utc)
    eventos = []
    for ac in acoes:
        try:
            dt = datetime.fromisoformat(ac["date"].replace("Z", "+00:00"))
        except Exception:
            continue
        tipo = ac.get("type", "")
        dados = ac.get("data", {}) or {}
        if tipo in ("addLabelToCard", "removeLabelFromCard"):
            nome = ((dados.get("label") or {}).get("name") or "").upper().strip()
            if nome in LABELS_TRABALHO or nome in LABELS_INTERRUPCAO:
                eventos.append((dt, "label", nome, tipo == "addLabelToCard"))
        elif tipo in ("addMemberToCard", "removeMemberFromCard"):
            mid = dados.get("idMember") or (dados.get("member") or {}).get("id")
            if mid:
                eventos.append((dt, "membro", mid, tipo == "addMemberToCard"))
    # Etiquetas reconstruidas a partir dos updateCard (ver _eventos_de_etiqueta).
    _mapa = None
    for dt, lid, entrou in _eventos_de_etiqueta(acoes, labels_agora):
        if _mapa is None:
            _mapa = mapa_labels()
        nome = _mapa.get(lid, "")
        if nome in LABELS_TRABALHO or nome in LABELS_INTERRUPCAO:
            eventos.append((dt, "label", nome, entrou))

    eventos.sort(key=lambda e: (e[0], e[1], str(e[2])))

    labels, segs = set(), []
    membros = _membros_no_inicio(acoes, membros_agora)
    ini, tipo_seg = None, None

    def _trabalhando():
        return bool(labels & LABELS_TRABALHO) and not (labels & LABELS_INTERRUPCAO)

    for dt, especie, valor, entrou in eventos:
        fechado = None
        if _trabalhando() and ini is not None and dt > ini:
            segs.append({"ini": ini, "fim": dt, "tipo": tipo_seg,
                         "membros": set(membros), "fim_tipo": None})
            fechado = segs[-1]
        alvo = labels if especie == "label" else membros
        alvo.add(valor) if entrou else alvo.discard(valor)
        # O motivo so se sabe DEPOIS de aplicar o evento: e o estado que ficou
        # que diz se o trecho acabou por entrega, por interrupcao, ou se nem
        # acabou — trocar de membro fecha o trecho e o trabalho segue.
        if fechado is not None:
            if _trabalhando():
                fechado["fim_tipo"] = "seguiu"
            elif labels & LABELS_INTERRUPCAO:
                fechado["fim_tipo"] = "interrompido"
            else:
                fechado["fim_tipo"] = "encerrado"
        if _trabalhando():
            ini = dt
            tipo_seg = "filmagem" if LABEL_FILMAGEM in labels else "andamento"
        else:
            ini = None

    if _trabalhando() and ini is not None and agora > ini:
        segs.append({"ini": ini, "fim": agora, "tipo": tipo_seg,
                     "membros": set(membros), "fim_tipo": "aberto"})
    return cortar_no_fim_do_expediente(segs)


def corte_do_trecho(ini):
    """O instante em que um trecho que começou em `ini` deixa de contar.

    É o FIM DE EXPEDIENTE aplicado à história (dono, 23/10): 18h30 de Brasília
    do dia em que o trecho começou. Começou depois das 18h30, ou em sábado,
    domingo ou feriado: não conta nada. A hora vem de `fim_expediente`, que é
    quem a rotina usa para pôr a etiqueta — uma regra, uma hora.
    """
    import fim_expediente as _fe
    loc = ini.astimezone(FUSO)
    if not eh_dia_util(loc.date()):
        return ini
    corte = loc.replace(hour=_fe.CORTE_HORA, minute=_fe.CORTE_MIN,
                        second=0, microsecond=0)
    return max(corte, loc).astimezone(ini.tzinfo or timezone.utc)


def cortar_no_fim_do_expediente(segs):
    """Trecho esquecido EM ANDAMENTO para às 18h30 do dia em que começou.

    Sem isto, o cartão que ninguém fechou contava como trabalho no expediente
    dos dias seguintes, até alguém tirar a etiqueta: o tempo de execução dele
    ia às alturas e acabava com a meta de tempo — individual de quem esqueceu
    e coletiva (print do dono, 23/10: cartões correndo o fim de semana
    inteiro). Daqui para frente a etiqueta entra às 18h30
    (`fechar_expediente.py`); este corte vale também para o que já passou, e
    para o dia em que a rotina não rodar.

    O trecho cortado termina como "interrompido", como se a etiqueta tivesse
    entrado. Quem continuar o cartão no dia seguinte precisa mexer na etiqueta
    — a mesma coisa que a rotina passa a exigir.
    """
    fora = []
    for s in segs:
        corte = corte_do_trecho(s["ini"])
        if corte <= s["ini"]:
            continue
        if s["fim"] > corte:
            s = dict(s, fim=corte, fim_tipo="interrompido")
        fora.append(s)
    return fora


def _lista_abonos():
    """A lista de abonos, lida uma vez por chamada de quem varre dias.

    _janelas_uteis percorre ate 60 dias por intervalo, e roda por cartao e por
    membro: consultar a planilha (ainda que pelo cache) uma vez por dia dava
    dezenas de milhares de consultas por rodada. Lendo antes do laco, e uma.
    """
    try:
        import abonos as _ab
        return _ab.carregar()
    except Exception:
        return []


def abonos_do_dia(dia, lista=None, username=None, assuntos=None):
    """[(inicio, fim)] das horas abonadas naquele dia, ou vazio.

    Queda de internet, falta de energia: o trabalho para e os indicadores nao.
    Descontando aqui, na janela, os tres se corrigem juntos -- o relogio do
    cartao, o atraso por tempo estimado e a ociosidade partem todos daqui.

    Com `username`, entram tambem os abatimentos aprovados daquela pessoa: o
    tempo em que ela trabalhou e o sistema nao viu, porque ela esqueceu de
    abrir o cartao ou de por a etiqueta. Sem `username`, so o que parou o
    escritorio inteiro -- o esquecimento de uma pessoa nao abona o time.

    Nunca derruba a leitura: sem planilha, sem abono, e tudo volta a ser o que
    era. Hora abonada por engano seria pior que hora nao abonada.
    """
    try:
        import abonos as _ab
        # Sem `assuntos`, o padrao e o conjunto do PRAZO: e daqui que sai o
        # relogio do cartao, e nele entram tanto o abono de ociosidade quanto o
        # de prazo. A ociosidade em si pede um conjunto mais estreito, e quem
        # calcula ela passa o seu.
        return _ab.janelas_do_dia(dia, FUSO,
                                  _lista_abonos() if lista is None else lista,
                                  username=username,
                                  assuntos=(_ab.DESCONTA_PRAZO
                                            if assuntos is None else assuntos))
    except Exception:
        return []


def _batidas():
    """O mapa de batidas, lido uma vez por chamada de quem varre dias.

    Mesmo motivo de `_lista_abonos`: `_janelas_uteis` roda por cartão e por
    membro, e consultar a RHiD lá dentro daria dezenas de milhares de chamadas
    por rodada. O módulo guarda por TTL; aqui só se pede.

    Nunca sobe erro: RHiD fora do ar devolve mapa vazio, e a janela volta a ser
    a do contrato. Número aproximado é melhor que produção zerada.
    """
    try:
        import batidas as _bat
        return _bat.mapa()
    except Exception:
        return {}


def _cortar_no_teto(janelas, teto_min):
    """As primeiras `teto_min` de janela do dia. Função pura.

    Regra do dono: são 7h de serviço dentro das 8h disponíveis. Quem não sai
    para almoçar e bate 8h no relógio não ganha uma hora de crédito por isso —
    a partir da sétima hora o relógio do cartão para, e o resto do dia não
    entra nem como trabalho nem como ociosidade.

    Corta pelo fim, não pelo começo: o que vale é o que ele fez primeiro, e a
    hora que sobra é sempre a última do dia.
    """
    fora, usados = [], 0.0
    for a, b in janelas:
        if usados >= teto_min:
            break
        dur = (b - a).total_seconds() / 60.0
        if usados + dur <= teto_min:
            fora.append((a, b))
            usados += dur
        else:
            sobra = teto_min - usados
            if sobra > 0:
                fora.append((a, a + timedelta(minutes=sobra)))
            usados = teto_min
    return fora


def _janelas_do_dia_da_pessoa(dia, username, h, batidas_pessoa, agora_local):
    """As janelas de trabalho daquele dia, do dia inteiro — sem recorte.

    O relógio de ponto manda; o contrato é reserva. Ninguém almoça no horário
    do contrato — sai 13h05, volta 14h20 —, e a diferença ia inteira para a
    conta da pessoa: o cartão contava enquanto ela almoçava e parava enquanto
    ela trabalhava.

    Lista vazia vinda das batidas quer dizer "não sei", e não "não trabalhou":
    quem não bate ponto, o dia ainda sem registro e a RHiD fora do ar caem
    todos no contrato.
    """
    reais = []
    if batidas_pessoa:
        try:
            import batidas as _bat_mod
            reais = _bat_mod.janelas_do_dia(batidas_pessoa.get(dia), dia, FUSO,
                                            agora=agora_local,
                                            fim_contrato=h["fim"])
        except Exception:
            reais = []
    if reais:
        return reais
    _alm = almoco_de(username)
    return [(datetime.combine(dia, abre, tzinfo=FUSO),
             datetime.combine(dia, fecha, tzinfo=FUSO))
            for abre, fecha in ((h["entrada"], _alm[0]),
                                (_alm[1], h["fim"]))]


def _janelas_uteis(ini_local, fim_local, username=None):
    """Pedaços do intervalo que caem dentro do expediente da pessoa.

    Fora disso não é tempo de trabalho: etiqueta esquecida na sexta à noite não
    pode render o fim de semana inteiro. Hora abonada também não conta — nem a
    parada do escritório, nem o abatimento que o gestor aprovou para essa
    pessoa.

    A ORDEM das três etapas importa, e é esta:

      1. monta o dia INTEIRO (batidas reais, ou contrato como reserva)
      2. desconta os abonos daquele dia
      3. corta no teto de 7h
      4. só então recorta no intervalo pedido

    O teto é do DIA da pessoa, não do trecho perguntado. Aplicá-lo depois do
    recorte daria 7h para cada cartão em vez de 7h para o dia — e um dia com
    quatro cartões valeria 28h.
    """
    h = horario_de(username)
    if (fim_local - ini_local).days > MAX_DIAS_INTERVALO:
        fim_local = ini_local + timedelta(days=MAX_DIAS_INTERVALO)

    janelas = []
    lista_ab = _lista_abonos()
    bat_pessoa = (_batidas().get(username) or {}) if username else {}
    agora_local = datetime.now(FUSO)
    dia = ini_local.date()
    ultimo = fim_local.date()
    while dia <= ultimo:
        if eh_dia_util(dia):   # sem sábado, domingo nem feriado
            do_dia = _janelas_do_dia_da_pessoa(dia, username, h, bat_pessoa,
                                               agora_local)
            ab = (abonos_do_dia(dia, lista_ab, username)
                  if lista_ab else [])
            if ab:
                import abonos as _ab
                do_dia = _ab.descontar(do_dia, ab)
            # O teto entra DEPOIS do abono: a hora que o escritorio parou nao
            # pode consumir a cota de 7h de quem estava la.
            do_dia = _cortar_no_teto(do_dia, TETO_DIA_MIN)
            for ja, jb in do_dia:
                s, e = max(ini_local, ja), min(fim_local, jb)
                if e > s:
                    janelas.append((s, e))
        dia += timedelta(days=1)
    return janelas


def previsao_termino(inicio, minutos_uteis, username=None, limite_dias=90):
    """Quando um trabalho de `minutos_uteis` termina, no calendario de verdade.

    A fila somava os minutos no relogio de parede: seis horas de fila as 17h
    caiam as 23h, hora em que ninguem trabalha. O prazo era comparado com uma
    data que nao existe. E nao era so feriado -- errava toda noite e todo fim de
    semana.

    Aqui a previsao ANDA pelas janelas de expediente, que ja excluem o almoco, o
    fim de semana e as horas abonadas. Emenda de feriado e ferias coletivas
    empurram a entrega junto, sem conta separada.

    Devolve None quando nao termina dentro de `limite_dias` -- e o caso de fila
    grande demais, que merece outra conversa e nao uma data inventada.
    """
    if minutos_uteis <= 0:
        return inicio
    restante = float(minutos_uteis)
    dia = inicio.astimezone(FUSO).date()
    for _ in range(limite_dias):
        fim_dia = datetime.combine(dia, time(23, 59, 59), tzinfo=FUSO)
        for ja, jb in _janelas_uteis(inicio.astimezone(FUSO), fim_dia, username):
            if jb <= inicio:
                continue
            cabe = (jb - max(ja, inicio)).total_seconds() / 60
            if cabe >= restante:
                return max(ja, inicio) + timedelta(minutes=restante)
            restante -= cabe
        dia += timedelta(days=1)
        inicio = datetime.combine(dia, time(0, 0), tzinfo=FUSO)
    return None


_tempos_cache = {}   # chave -> {"ts": float, "data": {...}}


def _desde_padrao():
    """Início da janela de histórico, arredondado para o dia.

    Arredondar é o que faz o cache existir: com hora, minuto e segundo, a chave
    mudava a cada chamada e nada era reaproveitado — o board inteiro era relido
    e revarrido em toda renderização.
    """
    return (datetime.now(timezone.utc) - timedelta(days=120)).strftime(
        "%Y-%m-%dT00:00:00.000Z")


def _desde_curto(dias=30):
    """Janela curta, para o que nao precisa de meses de historico."""
    return (datetime.now(timezone.utc) - timedelta(days=dias)).strftime(
        "%Y-%m-%dT00:00:00.000Z")


def alguma_coluna_espera(listas=None):
    """Se existe coluna com espera de terceiro configurada.

    Sem nenhuma, nao ha por que buscar quando cada cartao entrou na coluna — e
    essa busca custa uma consulta paginada ao Trello.
    """
    nomes = list((listas or {}).values()) if listas else list(COLUNAS_CONFIG)
    for nome in nomes:
        if cfg_coluna(nome).get("espera_h"):
            return True
    return False


def entradas_se_preciso(listas=None):
    """Entradas na coluna, buscadas so quando alguma coluna espera terceiro.

    Antes essa consulta era feita sempre, ao abrir o Painel — e com janela de 120
    dias. Uma espera de 36 horas nao precisa de quatro meses de historico.
    """
    if not alguma_coluna_espera(listas):
        return {}
    return entradas_na_coluna(acoes_movimento(_desde_curto(30), max_paginas=3))


def tempos_do_board(cards, membros_map, desde_iso=None):
    """tempos_dos_cartoes com cache — o resultado não depende do mês analisado.

    A análise de metas chama _processar uma vez por mês do período (e de novo
    para o ano inteiro). Sem cache, a varredura do board inteiro rodava nove ou
    mais vezes por clique.
    """
    import time as _t
    desde_iso = desde_iso or _desde_padrao()
    # Busca sempre (ela tem cache proprio e e barata no acerto). Alem de simples,
    # e o que mantem o diagnostico das acoes atualizado: pulando esta chamada, a
    # tela mostrava "HTTP None · 0 acoes" como se o Trello tivesse falhado.
    acoes = _buscar_acoes_board(desde_iso)

    agora = _t.time()
    chave = f"{desde_iso}|{len(cards)}|{len(acoes)}"
    c = _tempos_cache.get(chave)
    if c and agora - c["ts"] < 300:
        return c["data"]
    dados = tempos_dos_cartoes(cards, acoes, membros_map)
    _tempos_cache[chave] = {"ts": agora, "data": dados}
    _podar(_tempos_cache, agora)
    return dados


# ── OCIOSIDADE ────────────────────────────────────────────────────────────────
# Ocioso e o tempo do expediente em que a pessoa NAO tem nenhum cartao com
# EM ANDAMENTO no qual ela seja membro. Duas folgas:
GRACA_INICIO_MIN = 10   # do ponto de entrada ate pegar o primeiro cartao
GRACA_ENTRE_MIN = 5     # de um cartao ao seguinte
# Alem das folgas por troca de tarefa, uma hora por dia trabalhado: banheiro,
# cafe, agua, conversa rapida. A jornada e de 9h, menos 1h de almoco dao 8h no
# relogio de ponto, e destas 8h so 7h sao cobradas como tempo de atividade.
#
# ESTE E O PADRAO, nao a resposta. A FOLGA DO DIA e configuravel por mes
# (`metas_config.folga_ocio_dia_min`) e se le por `folga_ocio_dia()` — uma
# pergunta, uma resposta (Forma 5). Quem ler a constante direto passa a
# discordar da tela no primeiro mes em que o gestor mudar o numero.
PAUSA_PESSOAL_MIN = 60

# ── OCIOSIDADE 2027: O BALDE UNICO (dono, 30/12) ─────────────────────────────
# "Eles tem 1 hora. Se chegou e demorou 1 hora para abrir um cartao, contou
# dessa 1 hora. (...) Gastou 3 minutos de um cartao para o outro, desconta
# desses minutos, mesmo que nao conte ociosidade."
#
# A partir de 01/01/2027 as tolerancias de 10 e 5 min deixam de existir: todo
# minuto sem cartao EM ANDAMENTO desconta do MESMO balde do dia, desde o
# primeiro. O balde e a folga do mes (`folga_ocio_dia`, 60 min); a MAXX tem a
# metade. O que passa do balde no dia e ociosidade daquele dia, sem compensar
# entre dias (o corte e o de `relogio_ponto.get_ociosidade_mes`).
#
# POR DIA, e nao pela data de hoje: o fechamento de dezembro roda em janeiro,
# e um mes ja trabalhado nao muda de regua depois do fato.
VIGENCIA_BALDE_UNICO = date(2027, 1, 1)


def balde_unico(dia):
    """O dia ja esta na regra do balde unico (2027)? Pura."""
    if isinstance(dia, datetime):
        dia = dia.date()
    elif not isinstance(dia, date):
        dia = date.fromisoformat(str(dia)[:10])
    return dia >= VIGENCIA_BALDE_UNICO


def gracas_do_dia(dia):
    """(graca_inicio, graca_entre) que valem no dia. Pura.

    Antes de 2027: as tolerancias de 10 e 5 min, descontadas por fora. Desde
    2027: zero — elas gastam do balde, como qualquer minuto parado."""
    if balde_unico(dia):
        return 0, 0
    return GRACA_INICIO_MIN, GRACA_ENTRE_MIN


def balde_maxx(folga_min, dia):
    """O balde do dia na regua MAXX. Desde 2027, sempre a metade do Normal
    (dono: "a MAXX e sempre a metade"); antes, o mesmo da Normal."""
    return float(folga_min) / 2.0 if balde_unico(dia) else float(folga_min)

# Memoria por (ano, mes) da folga ja lida. `ociosidade_do_dia` roda por dia e
# por pessoa; ler a planilha dentro desse laco seria rede no meio da conta.
#
# COM PRAZO, e nao para sempre: o gestor muda a folga na configuracao de metas
# e precisa ver o efeito, nao esperar um deploy. `metas_config.carregar_todas`
# ja tem o seu proprio prazo (600s) e e limpa quando se salva; este so evita
# refazer o filtro do dataframe a cada desenho.
_folga_cache = {}
FOLGA_CACHE_SEG = 120


def folga_ocio_dia(ano=None, mes=None, cfg=None):
    """Minutos de ociosidade permitidos POR DIA, no mes pedido.

    Vem da configuracao de metas; `PAUSA_PESSOAL_MIN` e o padrao e tambem a
    rede de seguranca — planilha fora do ar devolve o padrao, nunca zero (zero
    faria o alerta voltar a disparar aos 5 minutos, que e o defeito que esta
    folga existe para resolver).

    `cfg` e a configuracao do mes JA LIDA (as telas carregam uma por apuracao).
    Com ela nao se le a planilha de novo — e e a mesma chave, entao a resposta
    e a mesma.
    """
    if cfg is not None:
        try:
            _v = float(cfg.get("folga_ocio_dia_min", PAUSA_PESSOAL_MIN))
        except Exception:
            _v = float(PAUSA_PESSOAL_MIN)
        return _v if _v >= 0 else float(PAUSA_PESSOAL_MIN)
    if ano is None or mes is None:
        _ag = agora_br()
        ano, mes = (ano if ano is not None else _ag.year,
                    mes if mes is not None else _ag.month)
    # `time` AQUI DENTRO, com apelido: no topo deste modulo `time` e a CLASSE
    # do datetime (linha 9), e um `import time` de modulo a sobrescreveria.
    import time as _t_fg
    chave = (int(ano), int(mes))
    _ja = _folga_cache.get(chave)
    if _ja and (_t_fg.time() - _ja[0]) < FOLGA_CACHE_SEG:
        return _ja[1]
    valor = float(PAUSA_PESSOAL_MIN)
    try:
        import metas_config as _mc
        _v = float((_mc.carregar_config(int(ano), int(mes)) or {})
                   .get("folga_ocio_dia_min", PAUSA_PESSOAL_MIN))
        if _v >= 0:
            valor = _v
    except Exception:
        pass
    _folga_cache[chave] = (_t_fg.time(), valor)
    return valor


def ociosidade_de_hoje(buracos, dia=None):
    """Minutos ociosos ACUMULADOS no dia, a partir dos trechos ja medidos. Pura.

    `buracos` e a lista que `relogio_ponto.get_ociosidade_mes` devolve — cada
    item com "data" e "minutos", e cada "minutos" ja descontado das folgas de
    10 e 5 minutos de `ociosidade_do_dia`. Somar aqui e a MESMA conta de
    sempre: nao se mede nada de novo, so se separa o dia de hoje.

    A data do buraco vem como texto "AAAA-MM-DD" (`relogio_ponto:130`), e o
    auto-teste de la usa `date`: por isso os dois lados passam por `str`.
    """
    if dia is None:
        dia = agora_br().date()
    alvo = str(dia)[:10]
    return float(sum(float(b.get("minutos") or 0) for b in (buracos or [])
                     if str(b.get("data") or "")[:10] == alvo))


def situacao_da_folga(ocio_hoje_min, folga_min=None):
    """(usados, restam, estourou) da folga do dia. Pura.

    Uma resposta so para a tela da equipe (`meu_desempenho`) e para o aviso no
    Trello (`alertas_trello`): dois avisos que dizem a mesma coisa nao podem
    decidir cada um pelo seu lado.
    """
    folga = float(PAUSA_PESSOAL_MIN if folga_min is None else folga_min)
    usados = max(float(ocio_hoje_min or 0.0), 0.0)
    return usados, max(folga - usados, 0.0), usados > folga


def _unir(intervalos):
    """Une trechos que se sobrepoem ou se encostam."""
    if not intervalos:
        return []
    ordenados = sorted(intervalos, key=lambda x: x[0])
    saida = [list(ordenados[0])]
    for ini, fim in ordenados[1:]:
        if ini <= saida[-1][1]:
            saida[-1][1] = max(saida[-1][1], fim)
        else:
            saida.append([ini, fim])
    return [tuple(x) for x in saida]


def intervalos_por_membro(cards, acoes_board, membros_map=None, agora=None,
                          listas=None):
    """{username: [(ini, fim)]} em hora local — trechos com ao menos um cartao
    EM ANDAMENTO atribuido aquela pessoa.

    Diferente de tempos_dos_cartoes, que reparte o minuto entre cartoes
    simultaneos: aqui interessa so SE havia algum cartao ativo, nao quantos.

    Sem filtro de coluna, e de proposito: o cartao de BUSCA DE DEMANDA fica de
    fora da pontuacao e do tempo medio de execucao, mas quem esta com ele em
    andamento esta trabalhando. Tira-lo daqui transformaria a manha inteira de
    quem foi procurar servico em tempo ocioso.

    ANALISE DE DEMANDAS TEM UMA REGRA PROPRIA. Nas demais colunas, o tempo de
    cada pessoa comeca quando ELA entra no cartao — e o certo: quem entrou as
    11h nao executou o que aconteceu as 9h. Na coluna de analise nao: a equipe
    procura demanda junto, num cartao so, e quem e adicionado no meio da manha
    estava garimpando desde o comeco dela. Contar so a partir da entrada
    transformaria em ociosidade o trabalho que a pessoa fez antes de alguem se
    lembrar de marca-la no cartao.

    Entao, e so ali, o intervalo inteiro do cartao vale para TODOS os membros
    que estao nele. `listas` e o mapa {id: nome} do board; sem ele a regra nao
    tem como saber a coluna e o comportamento e o de sempre.
    """
    membros_map = membros_map or {}
    listas = listas or {}
    agora = agora or datetime.now(timezone.utc)
    por_membro = {}
    for c in cards:
        acoes_c = acoes_board.get(c["id"], [])
        _col = str(listas.get(c.get("idList"), "")).strip().upper()
        _todos = (set(c.get("idMembers") or [])
                  if coluna_em(_col, LISTAS_ANALISE) else None)
        for s in intervalos_do_cartao(acoes_c, agora, c.get("idMembers"),
                                      labels_do_card(c)):
            # Na analise, quem esta no cartao agora recebe o trecho inteiro.
            # Nas outras colunas, so quem estava nele naquele trecho.
            for m in (_todos if _todos else s["membros"]):
                ator = membros_map.get(m, m)
                por_membro.setdefault(ator, []).append(
                    (s["ini"].astimezone(FUSO), s["fim"].astimezone(FUSO)))
    return {u: _unir(v) for u, v in por_membro.items()}


def eventos_de_trabalho(acoes, membros_agora=None, labels_agora=None):
    """Os marcos do cartão: quando começou a ser executado e quando parou.

    Devolve [{"dt": datetime UTC, "tipo": "inicio"|"interrupcao",
              "membros": {id_membro}}].

    `intervalos_do_cartao` responde "por quanto tempo", que é o que a pontuação
    e a ociosidade precisam. Falta a outra pergunta, que é a de quem olha um dia
    e não vê entrega nenhuma: *encostaram* no trabalho? Um dia com três cartões
    iniciados e nenhum concluído é diferente de um dia sem nada — e os dois
    apareciam iguais, porque só o concluído era contado.

    - "inicio" é a entrada de etiqueta de trabalho num cartão que não estava
      trabalhando. Retomada depois de interrupção também é início: para contar
      cartões tocados no dia, é o mesmo fato, e a contagem por cartão distinto
      impede que a mesma demanda apareça duas vezes.
    - "interrupcao" é a entrada de etiqueta de interrupção num cartão que
      estava trabalhando. Tirar a etiqueta de trabalho não é interrupção: é o
      fim normal da execução.
    """
    eventos = []
    for ac in acoes:
        try:
            dt = datetime.fromisoformat(ac["date"].replace("Z", "+00:00"))
        except Exception:
            continue
        tipo = ac.get("type", "")
        dados = ac.get("data", {}) or {}
        if tipo in ("addLabelToCard", "removeLabelFromCard"):
            nome = ((dados.get("label") or {}).get("name") or "").upper().strip()
            if nome in LABELS_TRABALHO or nome in LABELS_INTERRUPCAO:
                eventos.append((dt, "label", nome, tipo == "addLabelToCard"))
        elif tipo in ("addMemberToCard", "removeMemberFromCard"):
            mid = dados.get("idMember") or (dados.get("member") or {}).get("id")
            if mid:
                eventos.append((dt, "membro", mid, tipo == "addMemberToCard"))
    _mapa = None
    for dt, lid, entrou in _eventos_de_etiqueta(acoes, labels_agora):
        if _mapa is None:
            _mapa = mapa_labels()
        nome = _mapa.get(lid, "")
        if nome in LABELS_TRABALHO or nome in LABELS_INTERRUPCAO:
            eventos.append((dt, "label", nome, entrou))

    eventos.sort(key=lambda e: (e[0], e[1], str(e[2])))

    labels, membros = set(), _membros_no_inicio(acoes, membros_agora)
    marcos = []

    def _trabalhando():
        return bool(labels & LABELS_TRABALHO) and not (labels & LABELS_INTERRUPCAO)

    for dt, especie, valor, entrou in eventos:
        antes = _trabalhando()
        if especie == "label":
            labels.add(valor) if entrou else labels.discard(valor)
        else:
            membros.add(valor) if entrou else membros.discard(valor)
        agora_trab = _trabalhando()
        if especie != "label" or not entrou:
            continue
        if valor in LABELS_TRABALHO and agora_trab and not antes:
            marcos.append({"dt": dt, "tipo": "inicio", "membros": set(membros)})
        elif valor in LABELS_INTERRUPCAO and antes and not agora_trab:
            marcos.append({"dt": dt, "tipo": "interrupcao", "membros": set(membros)})
    return marcos


def _fatiar_por_dia(ini, fim):
    """Quebra um trecho na virada do dia. [(dia, minutos)] em hora local."""
    saida = []
    cursor = ini
    while cursor < fim:
        virada = (cursor + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0)
        pedaco = min(virada, fim)
        saida.append((cursor.strftime("%Y-%m-%d"),
                      (pedaco - cursor).total_seconds() / 60.0))
        cursor = pedaco
    return saida


def execucoes_por_dia(cards, acoes_board, membros_map=None, agora=None,
                      listas=None):
    """Cada execução de cartão, por pessoa e por dia, com hora de início e fim.

    {username: {"AAAA-MM-DD": [{"card": nome, "lista": coluna, "ini": dt,
                                "fim": dt, "min": float,
                                "tipo": "andamento"|"filmagem"}]}}

    `atividade_por_dia` responde "quanto" e "quantos"; isto responde "quando".
    São os mesmos trechos de `intervalos_do_cartao` — o que muda é que aqui eles
    não são somados nem unidos: cada um guarda de que cartão veio e a que horas
    aconteceu, que é o necessário para pôr a execução numa linha do tempo.

    Trecho que atravessa a meia-noite é partido: cada pedaço pertence ao dia em
    que aconteceu, senão ele apareceria inteiro num dia só, na hora errada.
    """
    membros_map = membros_map or {}
    listas = listas or {}
    agora = agora or datetime.now(timezone.utc)
    por = {}
    for c in cards:
        acoes_c = acoes_board.get(c["id"], [])
        if not acoes_c:
            continue
        nome = c.get("name", "")
        col = listas.get(c.get("idList"), "")
        for s in intervalos_do_cartao(acoes_c, agora, c.get("idMembers"),
                                      labels_do_card(c)):
            ini_l = s["ini"].astimezone(FUSO)
            fim_l = s["fim"].astimezone(FUSO)
            # Cartao que ninguem fechou corre ate `agora` — e ate aqui ele era
            # DESENHADO correndo: subia ate 24:00, atravessava a madrugada e
            # reaparecia no dia seguinte. O TEMPO de execucao ja nao contava
            # essas horas (_janelas_uteis), entao o desenho contradizia o
            # numero que ele mesmo exibia no cabecalho.
            #
            # Agora o trecho ainda aberto e recortado pelo expediente da pessoa:
            # ele avanca com o relogio dentro do horario dela e para no fim do
            # expediente. Trecho ja encerrado continua inteiro — quem de fato
            # trabalhou as 20h precisa aparecer trabalhando as 20h.
            aberto = s.get("fim_tipo") == "aberto"
            for m in s["membros"]:
                u = membros_map.get(m, m)
                trechos = (_janelas_uteis(ini_l, fim_l, u) if aberto
                           else [(ini_l, fim_l)])
                for t_ini, t_fim in trechos:
                    cursor = t_ini
                    while cursor < t_fim:
                        virada = (cursor + timedelta(days=1)).replace(
                            hour=0, minute=0, second=0, microsecond=0)
                        fim_p = min(virada, t_fim)
                        (por.setdefault(u, {})
                            .setdefault(cursor.strftime("%Y-%m-%d"), [])
                            .append({
                                "card": nome, "lista": col,
                                # O id, e nao so o nome: dois cartoes podem ter
                                # o mesmo titulo, e e por ele que a linha do
                                # tempo descobre qual deles foi concluido.
                                "card_id": c["id"],
                                "ini": cursor, "fim": fim_p,
                                "min": (fim_p - cursor).total_seconds() / 60.0,
                                "tipo": s.get("tipo", "andamento"),
                                # So o ultimo pedaco herda o motivo do fim. Os
                                # anteriores pararam na virada do dia ou no fim
                                # do expediente: ali o cartao seguia em
                                # andamento, e pinta-lo de entregue diria que
                                # ele fechou num dia em que nao fechou.
                                "fim_tipo": (s.get("fim_tipo")
                                             if fim_p >= fim_l else "virada"),
                                # Busca de demanda aparece na linha do tempo --
                                # e trabalho, e o dia nao pode parecer vazio --,
                                # mas fica fora da media: ela mede execucao de
                                # demanda.
                                "analise": coluna_em(col, LISTAS_ANALISE)}))
                        cursor = fim_p
    for dias in por.values():
        for lista in dias.values():
            lista.sort(key=lambda r: r["ini"])
    return por


def atividade_por_dia(cards, acoes_board, membros_map=None, agora=None):
    """Quanto cada pessoa encostou no trabalho, dia a dia.

    {username: {"AAAA-MM-DD": {"iniciados": n, "interrompidos": n,
                               "ativos": n, "minutos": m}}}

    `iniciados` e `interrompidos` contam CARTÕES DISTINTOS: um cartão iniciado,
    interrompido e retomado no mesmo dia conta uma vez em cada, não três.
    `ativos` são os cartões que tiveram algum tempo de execução no dia, e
    `minutos` é esse tempo somado — sem rateio entre cartões simultâneos, que é
    conta de pontuação, não de presença no trabalho.

    O que falta aqui de propósito é o concluído: ele já vem de
    `entregas_membro`, apurado pela movimentação de coluna, que é a mesma fonte
    da pontuação. Contar conclusão duas vezes, por dois caminhos, é como as
    telas passam a discordar entre si.
    """
    membros_map = membros_map or {}
    agora = agora or datetime.now(timezone.utc)
    por = {}

    def _dia(u, d):
        return por.setdefault(u, {}).setdefault(
            d, {"iniciados": set(), "interrompidos": set(),
                "ativos": set(), "minutos": 0.0})

    for c in cards:
        acoes_c = acoes_board.get(c["id"], [])
        if not acoes_c:
            continue
        labels_c = labels_do_card(c)
        for ev in eventos_de_trabalho(acoes_c, c.get("idMembers"), labels_c):
            d = ev["dt"].astimezone(FUSO).strftime("%Y-%m-%d")
            chave = "iniciados" if ev["tipo"] == "inicio" else "interrompidos"
            for m in ev["membros"]:
                _dia(membros_map.get(m, m), d)[chave].add(c["id"])
        for s in intervalos_do_cartao(acoes_c, agora, c.get("idMembers"), labels_c):
            for d, mins in _fatiar_por_dia(s["ini"].astimezone(FUSO),
                                           s["fim"].astimezone(FUSO)):
                for m in s["membros"]:
                    reg = _dia(membros_map.get(m, m), d)
                    reg["ativos"].add(c["id"])
                    reg["minutos"] += mins

    return {u: {d: {"iniciados": len(v["iniciados"]),
                    "interrompidos": len(v["interrompidos"]),
                    "ativos": len(v["ativos"]),
                    "minutos": round(v["minutos"], 1)}
                for d, v in dias.items()}
            for u, dias in por.items()}


def _buracos(janelas, ativos):
    """Trechos das janelas que NAO estao cobertos pelos ativos."""
    ativos = _unir(ativos)
    saida = []
    for jini, jfim in sorted(janelas, key=lambda x: x[0]):
        cursor = jini
        for aini, afim in ativos:
            if afim <= cursor or aini >= jfim:
                continue
            if aini > cursor:
                saida.append((cursor, min(aini, jfim)))
            cursor = max(cursor, afim)
            if cursor >= jfim:
                break
        if cursor < jfim:
            saida.append((cursor, jfim))
    return saida


def ociosidade_do_dia(janelas, ativos, graca_inicio=None, graca_entre=None):
    """Minutos ociosos de um dia. Devolve (minutos, detalhe_dos_buracos).

    janelas: trechos de expediente efetivo, do relogio de ponto (entrada ate a
             saida para o almoco, e a volta ate a saida do dia).
    ativos:  trechos com cartao EM ANDAMENTO da pessoa.

    O buraco que comeca junto com o expediente tem 10 minutos de folga — e o
    tempo de sentar e abrir o Trello. Os demais tem 5, que e a troca de uma
    demanda para a outra. So o que passa disso e ocioso.
    """
    graca_inicio = GRACA_INICIO_MIN if graca_inicio is None else graca_inicio
    graca_entre = GRACA_ENTRE_MIN if graca_entre is None else graca_entre
    if not janelas:
        return 0.0, []
    inicio_dia = min(j[0] for j in janelas)
    total, detalhe = 0.0, []
    for ini, fim in _buracos(janelas, ativos):
        bruto = (fim - ini).total_seconds() / 60
        folga = graca_inicio if ini <= inicio_dia else graca_entre
        ocioso = max(bruto - folga, 0.0)
        total += ocioso
        if ocioso > 0:
            detalhe.append({"ini": ini, "fim": fim, "minutos": ocioso,
                            "folga": folga})
    return total, detalhe


def tempos_dos_cartoes(cards, acoes_board, membros_map=None, agora=None):
    """Minutos de trabalho por cartão e por pessoa.

    {card_id: {"total": min, "por_membro": {username: min}, "bruto": min}}

    Dois cuidados que mudam o número em ordem de grandeza:

    - Só conta minuto dentro do expediente da pessoa.
    - Minuto em que a pessoa tinha N cartões em execução ao mesmo tempo vale
      1/N para cada. É isso que rateia a filmagem: a sessão de duas horas com
      oito produtos etiquetados juntos dá quinze minutos a cada um, e não duas
      horas a cada um. Vale igual para quem edita três cartões em paralelo.

    "bruto" é o tempo antes dos dois cortes — serve para achar etiqueta
    esquecida.
    """
    membros_map = membros_map or {}
    agora = agora or datetime.now(timezone.utc)

    diag = ULTIMO_DIAGNOSTICO_TEMPOS
    diag.update({"cards": len(cards), "com_acoes": 0, "com_trecho": 0,
                 "com_tempo_util": 0, "com_membro": 0, "etiquetas_vistas": {},
                 "tipos_vistos": {}})

    _detectar_alinhamento(cards, acoes_board)
    diag["alinhamento_old"] = dict(ALINHAMENTO_OLD)

    brutos, bruto_min = {}, {}
    for c in cards:
        acoes_c = acoes_board.get(c["id"], [])
        if acoes_c:
            diag["com_acoes"] += 1
            for ac in acoes_c:
                t = ac.get("type", "?")
                diag["tipos_vistos"][t] = diag["tipos_vistos"].get(t, 0) + 1
                nome = ((ac.get("data") or {}).get("label") or {}).get("name")
                if nome:
                    n = nome.upper().strip()
                    diag["etiquetas_vistas"][n] = diag["etiquetas_vistas"].get(n, 0) + 1

            _m = mapa_labels()
            for _dt, _lid, _e in _eventos_de_etiqueta(acoes_c, labels_do_card(c)):
                n = _m.get(_lid) or f"(id {_lid[:6]})"
                diag["etiquetas_vistas"][n] = diag["etiquetas_vistas"].get(n, 0) + 1
        segs = intervalos_do_cartao(acoes_c, agora, c.get("idMembers"),
                                    labels_do_card(c))
        if segs:
            diag["com_trecho"] += 1
            brutos[c["id"]] = segs

    # ator = username do membro na época; "" quando o cartão não tinha membro
    linhas = {}
    for cid, segs in brutos.items():
        for s in segs:
            bruto_min[cid] = bruto_min.get(cid, 0.0) + (s["fim"] - s["ini"]).total_seconds() / 60
            atores = {membros_map.get(m, m) for m in s["membros"]} or {""}
            ini_l, fim_l = s["ini"].astimezone(FUSO), s["fim"].astimezone(FUSO)
            for ator in atores:
                for a, b in _janelas_uteis(ini_l, fim_l, ator or None):
                    linhas.setdefault(ator, []).append((a, b, cid))

    por_membro = {}
    for ator, ivs in linhas.items():
        eventos = [(a, 1, cid) for a, b, cid in ivs] + [(b, -1, cid) for a, b, cid in ivs]
        eventos.sort(key=lambda e: (e[0], e[1], e[2]))
        ativos, anterior = {}, None
        for t, delta, cid in eventos:
            if anterior is not None and t > anterior and ativos:
                fatia = (t - anterior).total_seconds() / 60 / len(ativos)
                for c2 in ativos:
                    por_membro.setdefault(c2, {})
                    por_membro[c2][ator] = por_membro[c2].get(ator, 0.0) + fatia
            ativos[cid] = ativos.get(cid, 0) + delta
            if ativos[cid] <= 0:
                ativos.pop(cid, None)
            anterior = t

    resultado = {}
    for cid in brutos:
        fatias = por_membro.get(cid, {})
        if fatias:
            diag["com_tempo_util"] += 1
        if any(u for u in fatias):
            diag["com_membro"] += 1
        # Total do cartão = quanto tempo UMA pessoa gastou nele. Dois membros
        # trabalhando juntos não fazem o cartão durar o dobro.
        total = max(fatias.values()) if fatias else 0.0
        resultado[cid] = {
            "total": total,
            "por_membro": {u: v for u, v in fatias.items() if u},
            "bruto": bruto_min.get(cid, 0.0),
        }
    return resultado


def tempo_execucao_min(card_id, acoes_board=None):
    """Minutos de um cartão só, sem rateio entre cartões simultâneos.

    Usado pelo painel da TV, que pergunta "há quanto tempo este cartão está
    rodando". Para média e ociosidade use tempos_dos_cartoes, que rateia.
    """
    if acoes_board is None:
        if not TRELLO_KEY:
            return 0.0, None
        try:
            r = requests.get(
                f"https://api.trello.com/1/cards/{card_id}/actions",
                params={"key": TRELLO_KEY, "token": TRELLO_TOKEN,
                        "filter": ("addLabelToCard,removeLabelFromCard,"
                                   "addMemberToCard,removeMemberFromCard"),
                        "limit": 200},
                timeout=30,
            )
        except Exception:
            return 0.0, None
        acoes = r.json() if r.ok else []
    else:
        acoes = acoes_board.get(card_id, [])

    segs = intervalos_do_cartao(acoes)
    minutos = 0.0
    for s in segs:
        for a, b in _janelas_uteis(s["ini"].astimezone(FUSO), s["fim"].astimezone(FUSO)):
            minutos += (b - a).total_seconds() / 60

    primeiro_membro = None
    for ac in sorted(acoes, key=lambda a: a.get("date", "")):
        if ac.get("type") == "addMemberToCard":
            try:
                primeiro_membro = datetime.fromisoformat(ac["date"].replace("Z", "+00:00"))
            except Exception:
                pass
            break
    return minutos, primeiro_membro


# Colunas que existem no Trello mas nao estao configuradas. ERA um conjunto
# global que so crescia: coluna configurada ou excluida continuava no alerta da
# TV ate o servico reiniciar (dono, 07/10: "ja configurei... e ja exclui...
# por que continua aparecendo na area de atencao da TV??"). Agora a pergunta
# e feita na hora, a cada desenho: `colunas_sem_config`.

CFG_PADRAO_COLUNA = {"prioridade": 5, "tempo_min": 60, "fora_da_media_de": ""}


# Quantas horas antes de a espera vencer o cartao aparece na fila, para alguem
# pegar assim que a resposta chegar.
MARGEM_ENTRA_FILA_H = 2


def entradas_na_coluna(acoes_board):
    """{card_id: datetime} da ultima vez que o cartao mudou de coluna."""
    entrada = {}
    for cid, acoes in (acoes_board or {}).items():
        for ac in acoes:
            if ac.get("type") != "updateCard":
                continue
            if not (ac.get("data") or {}).get("listAfter"):
                continue
            try:
                dt = datetime.fromisoformat(ac["date"].replace("Z", "+00:00"))
            except Exception:
                continue
            if cid not in entrada or dt > entrada[cid]:
                entrada[cid] = dt
    return entrada


def _criacao_card(card):
    """Data de criacao, extraida do proprio id do cartao."""
    cid = card.get("id", "")
    if len(cid) >= 8:
        try:
            return datetime.fromtimestamp(int(cid[:8], 16), timezone.utc)
        except Exception:
            pass
    return None


def espera_restante_h(card, nome_lista, entradas=None):
    """Horas que faltam para a espera de terceiro vencer. None se a coluna nao espera."""
    horas = cfg_coluna(nome_lista).get("espera_h")
    if not horas:
        return None
    inicio = (entradas or {}).get(card.get("id")) or _criacao_card(card)
    if not inicio:
        return None
    passadas = (datetime.now(timezone.utc) - inicio).total_seconds() / 3600
    return horas - passadas


def aguardando_terceiro(card, nome_lista, entradas=None):
    """Se o cartao ainda esta no prazo de espera e nao deve ocupar a fila."""
    restante = espera_restante_h(card, nome_lista, entradas)
    return restante is not None and restante > MARGEM_ENTRA_FILA_H


def _data_entrega(card):
    """Data de entrega do cartao (campo `due` do Trello), ou None."""
    d = card.get("due")
    if not d:
        return None
    try:
        return datetime.fromisoformat(str(d).replace("Z", "+00:00"))
    except Exception:
        return None


def _card_atrasado(card, nome_lista, tempos=None, entradas=None):
    """Cartao aberto esta atrasado se passou da entrega OU do tempo estimado.

    Sao coisas diferentes: um cartao pode estourar o prazo sem ninguem ter
    trabalhado nele, e outro pode consumir o dobro do tempo previsto ainda
    dentro do prazo. Os dois merecem alerta.
    """
    if aguardando_terceiro(card, nome_lista, entradas):
        return False
    # Interrompido nao atrasa. O relogio de execucao ja parava com a etiqueta,
    # mas o prazo de entrega continuava correndo: um cartao parado ha dois
    # meses esperando resposta de terceiro aparecia como atraso da equipe, por
    # um tempo que nao era dela. E a mesma logica do `aguardando_terceiro`
    # acima — trabalho parado por algo fora da mao de quem executa.
    if _labels(card) & LABELS_INTERRUPCAO:
        return False
    entrega = _data_entrega(card)
    if entrega and datetime.now(timezone.utc) > entrega:
        return True
    est = cfg_coluna(nome_lista).get("tempo_min") or 0
    decorrido = (tempos or {}).get(card.get("id"), {}).get("total", 0.0)
    return est > 0 and decorrido > est


def chave_coluna(nome):
    """O nome da coluna reduzido ao que importa para reconhecê-la.

    QUEM CRIA A COLUNA DIGITA O NOME NO TRELLO, e a comparação era exata.

    Dono, 29/09: "temos um monte de demanda na coluna 'CHAT (PROBLEMAS -30)'
    que não estão entrando na fila". No código a chave é
    "CHAT (PROBLEMAS-30)", sem o espaço antes do traço — um caractere, e a
    configuração inteira da coluna some: tempo estimado, prioridade, espera
    de terceiro. O cartão continua na fila, mas com tempo padrão de 60 em vez
    de 120, e a previsão de entrega passa a mentir pela metade.

    Esta base já conhecia o problema e o resolveu duplicando a entrada:
    `LISTAS_ANALISE` tem as duas grafias de "ANÁLISE DE DEMANDAS", com o
    comentário "as duas escritas sao aceitas porque quem cria a coluna digita
    no Trello". Duplicar é a Forma 5 — a terceira grafia ninguém lembra de
    somar, e as duas passam a discordar.

    O que se ignora é só ruído de digitação: caixa, acento, espaço sobrando e
    espaço colado na pontuação. O NÚMERO entre parênteses continua valendo —
    "DESATIVAR (50)" e "DESATIVAR (30)" são colunas diferentes, e confundir
    as duas trocaria o tempo estimado de todo mundo.
    """
    import re as _re_col
    import unicodedata
    t = str(nome or "").strip().upper()
    if not t:
        return ""
    t = "".join(c for c in unicodedata.normalize("NFD", t)
                if unicodedata.category(c) != "Mn")
    return _re_col.sub(r"\s+", "", t)


def coluna_em(nome, conjunto):
    """Esta coluna está no conjunto, ignorando ruído de digitação?

    Os conjuntos (`COLUNAS_SKIP`, `LISTAS_SEM_PONTUACAO`, `LISTAS_PENALIDADE`)
    respondem perguntas que mudam dinheiro e tempo. Um espaço a mais no nome
    fazia a TRIAGEM deixar de ser TRIAGEM — e aí ela volta a entrar na conta
    de tempo de execução, calada.
    """
    alvo = chave_coluna(nome)
    return any(alvo == chave_coluna(x) for x in (conjunto or ()))


def fora_da_media(nome_lista, usuarios, cfg=None):
    """Este cartão sai da MÉDIA de execução do time? Puro.

    Dono, 17/12. `usuarios` são os membros do cartão; basta UM deles estar na
    lista da coluna. Cartão com o Nicollas E outra pessoa sai também: o tempo
    medido é do cartão, não de cada membro, e metade dele não dá para separar.

    Casa sem diferenciar maiúscula, acento ou espaço — o gestor digita o nome
    na planilha, e "Nicollas", "nicollas" e " nicollas " são a mesma pessoa
    (o mesmo cuidado de `username_do_login`). Compara com o @ do Trello E com
    o nome cadastrado, porque o gestor pode digitar qualquer um dos dois.
    """
    _bruto = (cfg if cfg is not None else cfg_coluna(nome_lista)).get(
        "fora_da_media_de") or ""
    _quem = {_so_letras(x) for x in str(_bruto).replace(";", ",").split(",")}
    _quem.discard("")
    if not _quem:
        return False
    for u in usuarios or []:
        if _so_letras(u) in _quem:
            return True
        if _so_letras(MEMBROS_ATIVOS.get(u, "")) in _quem:
            return True
    return False


def _so_letras(txt):
    """Minúsculas, sem acento e sem espaço das pontas. Puro."""
    import unicodedata as _ud
    s = str(txt or "").strip().lower()
    return "".join(c for c in _ud.normalize("NFD", s)
                   if _ud.category(c) != "Mn")


def cfg_coluna(nome_lista):
    """Configuracao da coluna, com a planilha mandando sobre o codigo.

    Ordem: o que o gestor editou na planilha > os valores de origem no codigo >
    o padrao. Coluna que nao esta em lugar nenhum fica registrada, para virar
    aviso em vez de sumir.
    """
    def _acha(d):
        # Pela grafia exata primeiro — é o caminho de sempre e o mais barato.
        # Só quando ela não bate é que o ruído de digitação entra em cena.
        if nome_lista in (d or {}):
            return d[nome_lista]
        k = chave_coluna(nome_lista)
        if not k:
            return None
        for nome, v in (d or {}).items():
            if chave_coluna(nome) == k:
                return v
        return None

    base = dict(_acha(COLUNAS_CONFIG) or {})
    try:
        import colunas_config as _cc
        editado = _acha(_cc.carregar())
    except Exception:
        editado = None
    if editado:
        base.update(editado)
    if base:
        return base
    return dict(CFG_PADRAO_COLUNA)


def colunas_sem_config(nomes_no_board, salvas=None):
    """As colunas do Trello AGORA que não têm configuração. Uma resposta só.

    O aviso do Studio comparava a grafia exata e a TV lia um conjunto que só
    crescia; a configuração (`cfg_coluna`) reconhece a coluna por
    `chave_coluna`. Os três passam a perguntar a mesma coisa, do mesmo jeito.
    """
    if salvas is None:
        try:
            import colunas_config as _cc
            salvas = _cc.carregar()
        except Exception:
            salvas = {}
    chaves = {chave_coluna(n) for n in list(COLUNAS_CONFIG) + list(salvas or {})}
    fora = []
    for n in (nomes_no_board or []):
        if not n or coluna_em(n, COLUNAS_SKIP):
            continue
        if n in COLUNAS_CONFIG or n in (salvas or {}) or chave_coluna(n) in chaves:
            continue
        if n not in fora:
            fora.append(n)
    return sorted(fora)


def colunas_do_board():
    """Nomes das colunas que existem no Trello agora, fora as ignoradas."""
    listas = (_buscar_board() or (None,))[0] or {}
    return sorted(n for n in listas.values()
                  if n and not coluna_em(n, COLUNAS_SKIP))


def _num(card, id_c):
    if not id_c:
        return None
    for cf in card.get("customFieldItems", []):
        if cf.get("idCustomField") == id_c:
            n = cf.get("value", {}).get("number")
            if n is not None:
                try:
                    return float(n)
                except Exception:
                    pass
    return None

def _labels(card):
    return {lb.get("name", "").upper() for lb in card.get("labels", [])}

def _users(card, mm):
    return [mm.get(mid, mid) for mid in card.get("idMembers", [])]

def _data_card(card):
    d = card.get("dateLastActivity", "")
    if d:
        try:
            return datetime.fromisoformat(d.replace("Z", "+00:00"))
        except Exception:
            pass
    return datetime.now(timezone.utc)

def datas_de_conclusao(acoes_board):
    """{card_id: datetime} do momento em que cada cartão foi marcado como concluído.

    Vem da ação que virou dueComplete para verdadeiro. Sem isso o mês saía da
    última atividade do cartão: um cartão concluído em julho que recebesse um
    comentário em agosto migrava a pontuação para agosto.
    """
    fim = {}
    for cid, acoes in (acoes_board or {}).items():
        for ac in acoes:
            if ac.get("type") != "updateCard":
                continue
            dados = ac.get("data", {}) or {}
            if (dados.get("old") or {}).get("dueComplete") is False and \
               (dados.get("card") or {}).get("dueComplete") is True:
                try:
                    dt = datetime.fromisoformat(ac["date"].replace("Z", "+00:00"))
                except Exception:
                    continue
                # Mais de uma? Vale a última — reabrir e concluir de novo conta
                # como concluído na segunda vez.
                if cid not in fim or dt > fim[cid]:
                    fim[cid] = dt
    return fim


def _mes_card(card, conclusoes=None, inicio_janela=None):
    """Mês em que o cartão foi CONCLUÍDO. None quando não dá para saber.

    A pontuação só pode contar no mês da conclusão. Editar ou comentar um cartão
    antigo não pode trazer os pontos dele para o mês atual.

    Quando não há registro de conclusão dentro da janela de histórico, a última
    atividade só serve se ela também for anterior à janela — aí ninguém mexeu no
    cartão desde então e ela equivale à conclusão. Se o cartão foi tocado dentro
    da janela sem ter sido concluído nela, a conclusão é mais antiga que o
    histórico: devolve None, e o cartão fica de fora do mês analisado em vez de
    pontuar de novo.
    """
    # O MES E O DE BRASILIA. A acao do Trello vem em UTC: concluido as 22h do
    # ultimo dia do mes, em UTC ja e dia 1o — e os pontos iam para o mes
    # seguinte. `_mes_local` converte; data sem fuso fica como veio.
    dt_fim = (conclusoes or {}).get(card.get("id"))
    if dt_fim:
        return _mes_local(dt_fim)

    d = card.get("dateLastActivity", "")
    if not d:
        return None
    try:
        dt = datetime.fromisoformat(d.replace("Z", "+00:00"))
    except Exception:
        return None
    if inicio_janela and dt >= inicio_janela:
        return None
    return _mes_local(dt)


def _mes_local(dt):
    """(ano, mes) de `dt` no fuso de Brasilia. Sem fuso colado, como veio."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(FUSO)
    return (dt.year, dt.month)

def situacao_metas(saldo, meta_eq, meta_maxx, pen_qtd, cfg):
    """Bateu a meta coletiva? E a MAXX? Com o abatimento de penalidade junto.

    O TETO DE PENALIDADES PASSA A VALER. Ele aparecia como um dos seis
    critérios do painel desde sempre, e nenhuma linha o lia: quem decidia era
    só a pontuação (`saldo >= meta`). A penalidade machucava pelos pontos que
    tirava, nunca pela contagem — então o card dizia "3 de 5 permitidas" e
    estourar para 6 não mudava nada.

    O ABATIMENTO é o caminho de volta. Estourar o teto tirava a meta do mês e
    não sobrava pelo que se esforçar: o colaborador batia a dele e tirava o pé,
    porque a coletiva já era perdida de qualquer jeito. Agora cada bloco de
    `pts_por_penalidade` pontos ALÉM da meta apaga uma ocorrência.

    De onde os pontos extras começam a contar depende de qual meta ainda está
    de pé — é o patamar da meta mais baixa que as penalidades NÃO derrubaram:

      dentro do teto da coletiva   a coletiva está salva, só a MAXX corre
                                   risco: conta a partir da MAXX (12.000).
      acima do teto da coletiva    as duas caíram: conta a partir da coletiva
                                   (10.000), e a escada recupera primeiro a
                                   coletiva, depois a MAXX.

    A contagem que escolhe o patamar é a BRUTA, antes de abater — senão a
    regra se morderia: abater mudaria o patamar, que mudaria quanto se abate.

    Bater exige as DUAS coisas, pontuação e contagem. Só a escada não entrega a
    meta: sem isso, num mês de penalidade alta a MAXX sairia mais barata para
    quem foi penalizado do que para quem não foi.

    Devolve tudo o que as telas precisam mostrar, para que as três contem a
    mesma história.
    """
    cfg = cfg or {}

    def _int(chave, padrao):
        try:
            return int(float(cfg.get(chave, padrao) or 0))
        except (TypeError, ValueError):
            return padrao

    max_n = _int("max_pen_normal", 4)
    max_x = _int("max_pen_maxx", 1)
    por_pen = max(0, _int("pts_por_penalidade", 0))
    pen_qtd = max(0, int(pen_qtd or 0))
    saldo = float(saldo or 0)

    coletiva_caiu = pen_qtd > max_n
    base = meta_eq if coletiva_caiu else meta_maxx
    sobra = max(0.0, saldo - float(base or 0))

    # O abatimento so existe quando ALGUM teto foi estourado.
    #
    # Sem isso ele apareceria sempre: um mes com 2 penalidades e pontuacao
    # sobrando mostraria "2 abatida(s) por pontuacao" sem que nada estivesse
    # em risco — ruido num painel que so deve falar de abatimento quando ha
    # meta para salvar. `precisa` e o maximo que faz sentido apagar: o que
    # sobra do teto mais apertado dos dois.
    precisa = max(0, pen_qtd - min(max_n, max_x))
    abatidas = (min(precisa, int(sobra // por_pen))
                if (por_pen > 0 and precisa > 0) else 0)
    pen_efetiva = max(0, pen_qtd - abatidas)
    # Nenhum teto em risco: o painel nao fala de abatimento.
    em_risco = precisa > 0

    # Quanto falta para a PRÓXIMA ocorrência cair. Sem este número o card diz
    # "faltam 2 penalidades" e não diz quanto isso custa em pontos, que é a
    # única coisa que a equipe pode fazer a respeito.
    if em_risco and por_pen > 0 and abatidas < precisa:
        falta_prox = max(0.0, float(base or 0)
                         + (abatidas + 1) * por_pen - saldo)
    else:
        falta_prox = 0.0

    # Pontos que ainda faltam para destravar cada meta pela contagem.
    def _pts_para(teto):
        if pen_qtd <= teto:
            return 0.0                      # nunca esteve bloqueada
        if por_pen <= 0:
            return None                     # sem abatimento configurado
        precisa = pen_qtd - teto            # ocorrências a apagar
        return max(0.0, float(base or 0) + precisa * por_pen - saldo)

    # A META QUE A EQUIPE PRECISA BATER DE VERDADE.
    #
    # Dono, 29/09: "se há pontuação necessária para bater a meta MAXX,
    # precisa subir de 10.800 para 11.800 a meta".
    #
    # Está certo, e é melhor do que só ajustar a porcentagem: com o teto de
    # penalidades estourado, 10.800 não é mais o alvo — bater 10.800 não
    # entrega a MAXX. O alvo é 10.800 mais o bloco de pontos que apaga a
    # ocorrência sobrando. Mostrar 10.800 manda a equipe mirar num número que
    # não resolve nada, e foi isso que produziu "103%" ao lado de "faltam
    # 660 pts".
    #
    # Por construção, `saldo + pts_destrava_X == meta_X_efetiva`: as duas
    # saem da mesma conta, então a tela nunca pode mostrar uma porcentagem
    # que discorde do que falta.
    def _alvo(meta, teto):
        m = float(meta or 0)
        if pen_qtd <= teto or por_pen <= 0:
            return m
        return float(base or 0) + (pen_qtd - teto) * por_pen

    return {
        "meta_col_efetiva": _alvo(meta_eq, max_n),
        "meta_maxx_efetiva": _alvo(meta_maxx, max_x),
        "em_risco": em_risco, "precisa": precisa,
        "pen_qtd": pen_qtd, "pen_efetiva": pen_efetiva, "abatidas": abatidas,
        "max_n": max_n, "max_x": max_x, "por_pen": por_pen,
        "base": float(base or 0), "coletiva_caiu": coletiva_caiu,
        "sobra": sobra, "falta_prox": falta_prox,
        "pts_destrava_col": _pts_para(max_n),
        "pts_destrava_maxx": _pts_para(max_x),
        # Os dois vereditos, cada um com o porquê separado.
        "pts_col_ok": saldo >= float(meta_eq or 0),
        "pts_maxx_ok": saldo >= float(meta_maxx or 0),
        "pen_col_ok": pen_efetiva <= max_n,
        "pen_maxx_ok": pen_efetiva <= max_x,
        "bateu_col": saldo >= float(meta_eq or 0) and pen_efetiva <= max_n,
        "bateu_maxx": saldo >= float(meta_maxx or 0) and pen_efetiva <= max_x,
    }


def contribuicao_coletiva(pts, pen, meta_coletiva):
    """(saldo, %) — quanto a pessoa soma para a META COLETIVA.

    É o que o bloco "Desempenho por Colaborador" mostra, no Painel e na TV.
    A meta INDIVIDUAL não aparece ali: o dono decidiu em 02/10 que a tela da
    equipe mostra a contribuição para a coletiva, e não quem bateu a própria.
    """
    saldo = (pts or 0) - (pen or 0)
    pct = saldo / meta_coletiva * 100 if meta_coletiva else 0.0
    return saldo, max(pct, 0.0)


def pct_da_meta(saldo, meta_pts, pts_destrava=None):
    """% da meta, contando TAMBÉM o que ainda trava ela.

    Dono, 29/09: "se faltam 660 pontos para reduzirem uma das penalidades
    para baterem a meta MAXX, não deve aparecer como 103%".

    O velocímetro mostrava `saldo / meta`, só pontuação. Mas com o teto de
    penalidades estourado a meta NÃO está batida — e o painel anunciava 103%
    ao lado de "faltam 660 pts". A moldura do mesmo velocímetro já sabia
    disso (recebe `bateu_maxx`, que conta o abatimento): a peça dizia duas
    coisas ao mesmo tempo, e a equipe lê o número.

    Com a meta travada, o alvo de verdade é o saldo MAIS o que falta para
    apagar a ocorrência que a derruba — que é exatamente o que
    `situacao_metas` devolve em `pts_destrava_maxx`. Assim 100% passa a
    significar uma coisa só: a meta está batida de verdade.
    """
    saldo = float(saldo or 0)
    alvo = float(meta_pts or 0)
    if pts_destrava:
        # O MAIOR DOS DOIS ALVOS, NUNCA A TROCA DE UM PELO OUTRO.
        #
        # A primeira versao fazia `alvo = saldo + destrava` e JOGAVA FORA a
        # meta. No fim do mes isso acerta, porque o saldo ja passou dela —
        # e foi so esse caso que eu testei, tirado do print do dono. No meio
        # do mes ela lisonjeia: 1.000 pontos de 10.800, com 660 de
        # destrave, apareciam como 60,2% em vez de 9,3%.
        #
        # E o MESMO defeito que o dono reclamou, virado do avesso — "nao
        # deve aparecer como 103%" e "nao deve aparecer como 60%" sao a
        # mesma frase. A meta so esta batida quando o saldo passa da meta
        # CONFIGURADA **e** nao ha nada travando; entao o alvo e o maior
        # dos dois, e 100% continua querendo dizer uma coisa so.
        alvo = max(alvo, saldo + float(pts_destrava))
    return (saldo / alvo * 100) if alvo > 0 else 0.0


def pct_criterio_penalidade(qtd, teto, pts_destrava, saldo):
    """% do critério "estar dentro do teto de penalidades" — CUMPRIDO, não consumido.

    A barra dizia "Menos de 4 penalidades — 100%" com "4 ocorrência(s) / máx
    3" embaixo. Ela media o teto CONSUMIDO; todas as outras barras da mesma
    fileira medem o critério CUMPRIDO. Cem por cento queria dizer o oposto do
    que quer dizer em cima e embaixo dela, e num painel lido de relance o
    número vale mais que a cor vermelha.

    Dentro do teto: cumprido, 100%. Estourado: o caminho já andado rumo ao
    destrave, pela mesma conta do velocímetro — e nunca 100, porque enquanto
    faltar um ponto o critério não está cumprido.
    """
    if int(qtd or 0) <= int(teto or 0):
        return 100.0
    if not pts_destrava:
        # Estourado e sem abatimento configurado: não há caminho de volta.
        return 0.0
    return min(pct_da_meta(saldo, 0, pts_destrava), 99.9)


def pct_criterio_retrabalho(pct_retrab, teto):
    """(pct, ok) do critério "retrabalho abaixo de X%" — CUMPRIDO, não consumido.

    A barra do Painel é `1 - retrabalho/teto`: 100% só com retrabalho ZERO.
    Com 5% de retrabalho e teto de 10% ela marca 50%, vermelha, com o
    critério cumprido. Para o termômetro da TV isso não serve (dono, 10/12:
    ele bate 100% quando TODOS os critérios forem atingidos — e só então):
    um critério cumprido que conta 50% trava o termômetro para sempre.

    Dentro do teto: 100. Acima: teto ÷ retrabalho, e nunca 100 — mesma
    regra de `pct_criterio_penalidade` e do tempo médio. Sem cartão
    concluído (`None`) não há retrabalho: cumprido.
    """
    if pct_retrab is None:
        return 100.0, True
    r = max(float(pct_retrab or 0), 0.0)
    t = max(float(teto or 0), 0.0)
    if r <= t:
        return 100.0, True
    return min(t / r * 100.0, 99.9), False


def termometro_da_meta(criterios):
    """(pct, batidos, medidos) do termômetro da TV. Puro.

    Dono, 10/12: a equipe via o ponteiro da PONTUAÇÃO em 100% e achava que a
    meta estava batida, sem olhar os outros critérios. O termômetro passa a
    ser a média dos critérios, cada um limitado a 100 — e só chega a 100
    quando todos estão cumpridos. Com um critério de fora ele para em 99,
    porque 99,6 arredondado na tela vira "100%", e esse é o engano exato
    que isto existe para acabar.

    `criterios` é uma lista de dicts com `pct` e `ok`. `ok=None` é critério
    sem alvo ou sem dado (o tempo médio de um mês sem configuração): fica de
    fora da média e da contagem, como a cor azul dele já diz que a falta não
    é da equipe.
    """
    # Dono, 11/12, com a TV mostrando 94% e faltando 35% da pontuação: "não
    # pode mostrar para eles que está nessa % sendo que falta mais de 30% da
    # pontuação". A média escondia a pontuação atrás de cinco critérios
    # verdes. Agora, com um critério marcado `base` (a pontuação), o
    # termômetro É a pontuação — e cada outro critério fora da meta DESCONTA
    # (100 − pct) / nº de critérios: cai um pouco, nunca sobe.
    medidos = [c for c in (criterios or []) if c.get("ok") is not None]
    if not medidos:
        return 0.0, 0, 0
    batidos = sum(1 for c in medidos if c["ok"])
    _lim = lambda c: min(max(float(c.get("pct") or 0), 0.0), 100.0)
    base = [c for c in medidos if c.get("base")]
    if base:
        desconto = sum(100.0 - _lim(c) for c in medidos
                       if not c.get("base") and not c["ok"]) / len(medidos)
        media = max(_lim(base[0]) - desconto, 0.0)
    else:
        media = sum(_lim(c) for c in medidos) / len(medidos)
    if batidos < len(medidos):
        media = min(media, 99.0)
    return media, batidos, len(medidos)


def barra_penalidades(qtd, teto):
    """(pct_consumido, "0/5") — a barra de penalidades das telas. Pura.

    Dono, 07/10: "era para ela estar sem cor alguma e ir preenchendo a cor
    vermelha conforme as penalidades forem sendo registradas". Zero
    penalidades, barra vazia; no teto, cheia; acima, cheia e o texto diz
    quanto passou ("7/5"). O número ao lado é a CONTAGEM, não um %: a
    versão em % fazia "100%" querer dizer o oposto em cada tela
    (`pct_criterio_penalidade`). TV, Painel e Análise de Metas leem daqui.
    """
    q, t = max(int(qtd or 0), 0), max(int(teto or 0), 0)
    if t <= 0:
        pct = 100.0 if q > 0 else 0.0
    else:
        pct = min(q / t * 100.0, 100.0)
    return round(pct, 1), f"{q}/{t}"


def aviso_de_corte(total, mostrados, nome="item"):
    """"Mostrando N de M" quando uma lista é cortada. "" quando não corta.

    POR QUE ESTA FUNÇÃO EXISTE

    Dono, 29/09: *"temos um monte de demanda na coluna CHAT (PROBLEMAS-30)
    que não estão entrando na fila do painel"*.

    Estavam. A fila mostra 4 (`placar.py:446`) e o quadro tinha 17 pendentes;
    os cartões do CHAT, prioridade 5, ficavam abaixo do corte. Não era bug —
    era um limite que corta e não diz que cortou, e quem olha conclui que o
    cartão não entrou.

    É o mesmo padrão que custou o dia 29/09 inteiro: o teto de páginas comia
    pontos em silêncio, `diag["truncado"]` era escrito e nenhuma tela lia, o
    ajuste parava em 2 tentativas sem oferecer a terceira. Todo número que
    corta tem de dizer quanto ficou de fora — senão o limite vira defeito
    aos olhos de quem trabalha.
    """
    try:
        total, mostrados = int(total or 0), int(mostrados or 0)
    except (TypeError, ValueError):
        return ""
    if total <= mostrados or total <= 0:
        return ""
    return (f"Mostrando {mostrados} de {total} — {total - mostrados} "
            f"{nome}(ns) abaixo do corte, por prioridade e data.")


def _pts_br(v):
    """1500 -> "1.500". Ponto como separador de milhar, como se escreve aqui."""
    return f"{float(v or 0):,.0f}".replace(",", ".")


def texto_penalidades(sit, maxx=False):
    """A descrição da barra de penalidades, contando o abatimento.

    Dentro do teto, a frase é a de sempre — abatimento não aparece onde não há
    meta em risco.
    """
    teto = sit["max_x"] if maxx else sit["max_n"]
    qtd, efet = sit["pen_qtd"], sit["pen_efetiva"]
    base = f"{qtd} ocorrência(s) / máx {teto}"
    if not sit["em_risco"] or qtd <= teto:
        return base
    if sit["abatidas"]:
        base += (f" · {sit['abatidas']} abatida(s) por pontuação — "
                 f"valem {efet}")
    if efet <= teto:
        if sit["por_pen"] > 0 and qtd > teto:
            return base + " · dentro do teto"
        return base
    faltam = sit["pts_destrava_maxx"] if maxx else sit["pts_destrava_col"]
    if faltam is None:
        return base + " · teto estourado (sem abatimento configurado)"
    return base + f" · faltam {_pts_br(faltam)} pts para voltar ao teto"


def cartoes_interrompidos(cards, listas, membros_map, acoes_board=None,
                          agora=None):
    """Os cartões parados AGORA, com desde quando cada um está parado.

    A etiqueta de interrupção tira o cartão da fila, para o relógio de execução
    e o isenta de atraso — tudo certo, e tudo invisível. Um cartão parado vira
    um cartão que ninguém vê: some dos indicadores sem sair do board, e ficar
    parado passa a não ter custo nenhum. Quem esqueceu de retomar não é
    lembrado, e quem quisesse escapar do atraso teria como.

    Aqui eles voltam à tela, com o tempo parado na frente. Não para punir: para
    a equipe ver o que está pendurado e o gestor poder pedir a justificativa de
    um cartão parado há duas semanas.

    O "desde quando" sai da última vez que uma etiqueta de interrupção ENTROU.
    Sem histórico da ação — cartão parado há mais tempo que a janela — devolve
    `desde=None`, que a tela mostra como "há mais de N dias" em vez de inventar
    uma data.
    """
    agora = agora or datetime.now(timezone.utc)
    acoes_board = acoes_board or {}
    fora = []

    for card in cards:
        nl = listas.get(card.get("idList"), "")
        if coluna_em(nl, COLUNAS_SKIP) or card.get("dueComplete", False):
            continue
        rotulos = {(lb.get("name") or "").upper().strip()
                   for lb in (card.get("labels") or [])}
        # FIM DE EXPEDIENTE fica de fora: ele entra sozinho toda noite em todo
        # cartao aberto e sai na manha seguinte. Nao e abandono, e o fim do
        # dia — listar isso aqui encheria o bloco de "justifique" todo dia as
        # 9h e o bloco viraria paisagem. Aqui so o que alguem PAROU de
        # proposito e nao retomou.
        paradas = rotulos & {LABEL_INTERROMPIDO, LABEL_INTERROMPIDO_MS}
        if not paradas:
            continue

        # A ultima entrada de uma etiqueta de interrupcao. Vale a ULTIMA: o
        # cartao pode ter sido interrompido, retomado e interrompido de novo, e
        # o que interessa e ha quanto tempo ele esta parado AGORA.
        desde = None
        try:
            acoes = acoes_board.get(card["id"]) or []
            mapa = mapa_labels() if acoes else {}
            for dt, lid, entrou in _eventos_de_etiqueta(
                    acoes, [lb.get("id") for lb in (card.get("labels") or [])]):
                if entrou and (mapa.get(lid, "")
                               in {LABEL_INTERROMPIDO, LABEL_INTERROMPIDO_MS}):
                    if desde is None or dt > desde:
                        desde = dt
        except Exception:
            desde = None

        fora.append({
            "id": card["id"],
            "nome": card.get("name", ""),
            "lista": nl,
            "etiquetas": sorted(paradas),
            "membros": [membros_map.get(m) for m in (card.get("idMembers") or [])
                        if membros_map.get(m)],
            "desde": desde,
            "horas": ((agora - desde).total_seconds() / 3600) if desde else None,
        })

    # Mais parado primeiro: e o que precisa de justificativa antes dos outros.
    # Sem data conhecida vai para o topo — parado ha mais tempo que a janela.
    fora.sort(key=lambda c: (c["horas"] is not None, -(c["horas"] or 0)))
    return fora


def texto_parado(horas, janela_dias=120):
    """"há 3h20", "há 5 dias", "há mais de 120 dias"."""
    if horas is None:
        return f"há mais de {janela_dias} dias"
    if horas < 1:
        return f"há {int(horas * 60)}min"
    if horas < 24:
        return f"há {int(horas)}h{int((horas % 1) * 60):02d}"
    d = int(horas // 24)
    return f"há {d} dia" + ("s" if d > 1 else "")


def cor_parado(horas):
    """Quanto mais tempo parado, mais forte o aviso."""
    if horas is None or horas >= 24 * 7:
        return "#E34948"          # uma semana ou mais, ou perdido no tempo
    if horas >= 24 * 2:
        return "#EDA100"          # dois dias
    return "#8B5CF6"              # recente — roxo, a cor de interrompido


def _hm(minutos):
    """Minutos como 15h24 — a unidade em que a equipe pensa o mes."""
    m = int(round(abs(minutos)))
    return f"{m // 60}h{m % 60:02d}"


def tempos_da_media(meses):
    """{coluna: [minutos]} que entram na MÉDIA do time. Puro.

    Dono, 17/12. Cai em `tempo_lista` quando o recorte não existe: o
    `placar_snapshot` já gravado não tem a chave nova, e um mês antigo lido
    hoje tem de continuar dando o número que ele sempre deu — não é o
    passado que mudou, é a regra que passou a valer daqui para frente.
    """
    fora = {}
    for r in (meses or []):
        _m = r.get("tempo_lista_media")
        for nl, ts in ((_m if _m is not None else r.get("tempo_lista")) or {}).items():
            fora.setdefault(nl, []).extend(ts)
    return fora


def tempos_da_media_por_membro(meses, chave="tempo_membro_lista"):
    """{username: [minutos]} que entram na média INDIVIDUAL. Puro.

    Dono, 17/12: os cartões de controle de estoque saem do tempo médio DELE
    também. Mesma queda do recorte do time: mês sem a chave nova (o
    `placar_snapshot` já gravado) cai na lista inteira e continua dando o
    número que sempre deu.
    """
    fora = {}
    for r in (meses or []):
        _m = r.get(chave + "_media")
        for u, por_col in ((_m if _m is not None else r.get(chave)) or {}).items():
            for ts in por_col.values():
                fora.setdefault(u, []).extend(ts)
    return fora


def media_execucao_por_membro(meses, chave="tempo_membro_lista"):
    """{username: média de execução, em minutos}. Puro.

    Quem não tem cartão medido fica FORA do dicionário — ausência de medição
    não é média zero, e tratar as duas igual poria a pessoa como a mais
    rápida da equipe.

    UM NOME, UMA RESPOSTA: `analise_metas._media_execucao_por_membro` chama
    esta. O recorte do time e o do indivíduo saem da MESMA pergunta
    (`fora_da_media`) — com duas, o card de uma pessoa e a barra do time
    passariam a discordar sobre quais cartões valem.
    """
    return {u: sum(v) / len(v)
            for u, v in tempos_da_media_por_membro(meses, chave).items() if v}


def media_execucao(meses):
    """A média REAL de execução do time, em minutos, ou None. Puro.

    Cartão a cartão, não média das médias por coluna: uma coluna com dois
    cartões pesaria igual a outra com oitenta.

    UM NOME, UMA RESPOSTA: `analise_metas` tinha a própria cópia desta conta
    (`_media_execucao_geral`), e o Painel de Metas tinha esta. As duas telas
    mostram o MESMO indicador, e duas contas para a mesma pergunta passam a
    discordar — a questão é só quando (Forma 5).
    """
    todos = [t for ts in tempos_da_media(meses).values() for t in ts]
    return (sum(todos) / len(todos)) if todos else None


def referencia_execucao(meses, cfg=None):
    """(tempo esperado por demanda, quantos cartões o sustentam). Puro.

    O estimado de cada coluna, ponderado pelo volume REAL — e pelo mesmo
    volume que a média usa, senão o alvo mede um conjunto de cartões e o
    realizado mede outro.
    """
    soma = qtd = 0
    for nl, ts in tempos_da_media(meses).items():
        est = cfg_coluna(nl).get("tempo_min") or 0
        if est > 0:
            soma += est * len(ts)
            qtd += len(ts)
    return ((soma / qtd) if qtd else None), qtd


def cartoes_fora_da_media(meses):
    """(quantos cartões saíram da média, [colunas]). Puro."""
    qtd = sum(int(r.get("fora_media_qtd", 0) or 0) for r in (meses or []))
    cols = sorted({c for r in (meses or [])
                   for c in (r.get("fora_media_colunas") or [])})
    return qtd, cols


def frase_fora_da_media(meses):
    """"N cartões da DEMANDAS BLING (nicollas) fora da média", ou "". Puro.

    Dono, 17/12: a barra tem de DIZER o que ficou de fora. Indicador que muda
    de número sem explicar por quê é o que faz a equipe desconfiar dele.
    """
    qtd, cols = cartoes_fora_da_media(meses)
    if not qtd:
        return ""
    _quem = sorted({str(cfg_coluna(c).get("fora_da_media_de") or "").strip()
                    for c in cols} - {""})
    _c = ", ".join(cols)
    _q = f" ({'; '.join(_quem)})" if _quem else ""
    return (f"{qtd} cartão da {_c}{_q} fora da média" if qtd == 1
            else f"{qtd} cartões da {_c}{_q} fora da média")


def tempo_medio_equipe(meses, cfg, maxx=False):
    """A barra "Tempo médio de execução", pronta: números E texto.

    `meses` é a lista de meses processados; o Painel de Metas passa `[d]`, com
    um mês só. Só `tempo_lista` é lido de cada um.

    Devolve rótulo e descrição junto dos números de proposito. Este indicador
    aparece em duas telas — Painel de Metas e Análise de Metas —, e o jeito de
    duas telas passarem a discordar é cada uma montar a própria frase a partir
    dos mesmos números. Já aconteceu aqui com "Cartões com membro atribuído".

    O `pct` é atingimento, não progresso: 100 quando está dentro do alvo, e
    abaixo disso na proporção de quanto passou. `definida` é False quando o mês
    não tem alvo — a barra continua aparecendo, dizendo que falta configurar.
    Sumir era o problema: o tempo médio pesa na meta coletiva, e quem olhava o
    card não tinha como saber que esse indicador existe.

    `maxx=True` usa o alvo próprio da MAXX. Os dois cards mostravam a MESMA
    barra, com a mesma exigência — a MAXX é a meta apertada, e no único critério
    de tempo ela pedia exatamente o que a coletiva pede. Sem alvo próprio
    digitado, continua sendo a mesma barra, como sempre foi.
    """
    cfg = cfg or {}
    # A MÉDIA E A REFERÊNCIA LEEM O MESMO CONJUNTO (dono, 17/12): o recorte sem
    # os cartões que a coluna manda ficar de fora. Se só uma das duas usasse o
    # recorte, o alvo mediria um conjunto e o realizado mediria outro.
    real = media_execucao(meses)
    calculada, qtd = referencia_execucao(meses, cfg)
    try:
        digitada = float(cfg.get("exec_ref_equipe", 0) or 0)
    except (TypeError, ValueError):
        digitada = 0.0
    ref = digitada if digitada > 0 else calculada

    try:
        import metas_config as _mc_tm
        meta = _mc_tm.meta_execucao(cfg, "equipe", ref or 0, maxx=maxx)
    except Exception:
        meta = {"alvo": 0, "red": 0, "definida": False}
    alvo = meta.get("alvo") or 0

    # A FRASE DO QUE FICOU DE FORA (dono, 17/12) VIAJA NA BARRA, e não é
    # montada por cada tela: o Painel de Metas e a Análise de Metas mostram a
    # MESMA barra, e o jeito de duas telas passarem a discordar é cada uma
    # escrever a própria frase a partir dos mesmos números.
    _fora_txt = frase_fora_da_media(meses)
    fora = {"definida": bool(meta.get("definida") and alvo), "alvo": alvo,
            "real": real, "ref": ref, "n_est": qtd,
            "digitada": digitada > 0, "red": meta.get("red", 0),
            "fora_media": _fora_txt}

    if not fora["definida"]:
        fora.update(pct=0, ok=None, rotulo="Tempo médio de execução",
                    desc=((f"{_hm(real)} de média real hoje · " if real is not None
                           else "")
                          + "sem alvo definido para o mês — defina em "
                            "Configuração de Metas"
                          + (f" · {_fora_txt}" if _fora_txt else "")))
        return fora

    fora["rotulo"] = f"Tempo médio de execução até {_hm(alvo)}"
    if real is None:
        fora.update(pct=0, ok=None,
                    desc="Sem cartões com tempo medido no período")
        return fora

    fora["pct"] = 100.0 if real <= alvo else (alvo / real * 100 if real else 0)
    fora["ok"] = real <= alvo
    # Alvo acima da referencia nao e "-16% abaixo": e uma folga em relacao a
    # base, e assim que ele precisa ser lido.
    _r = fora["red"]
    _rel = (f"{_r:.0f}% abaixo de" if _r >= 0.5 else
            ("no mesmo patamar de" if _r > -0.5 else f"{-_r:.0f}% acima de"))
    _base = "digitadas" if fora["digitada"] else f"estimadas · {qtd} cartões"
    _ref_txt = (f" ({_rel} {_hm(ref)} {_base})" if ref else "")
    fora["desc"] = (f"{_hm(real)} de média real · alvo {_hm(alvo)}{_ref_txt}"
                    + (f" · {_fora_txt}" if _fora_txt else ""))
    return fora


def cor_tempo_medio(tm, cor_ok):
    """A cor da barra: no alvo, entre o alvo e a referência, ou acima dela.

    Mês sem alvo e mês sem medição saem em azul, e não em vermelho: não é a
    equipe que está devendo, é a configuração. Vermelho ali acusaria alguém por
    um número que ninguém definiu.
    """
    if not tm.get("definida") or tm.get("real") is None:
        return "#4A90D9"
    if tm.get("ok"):
        return cor_ok
    ref = tm.get("ref")
    return "#EDA100" if (ref and tm["real"] <= ref) else "#E34948"


def pct_com_membro(d, filtro_mes=None, hoje=None):
    """(pct, faltam, total, legenda) da meta "Cartões com membro atribuído".

    O mês de um cartão, aqui, é o mês em que ele foi TRABALHADO — nunca o da
    criação. Concluído conta no mês da conclusão; em andamento conta no mês
    corrente, porque é agora que ele está aberto. Um cartão aberto em agosto e
    concluído (ou ainda em andamento) em setembro é assunto de setembro.

    Era isso que fazia o painel de um mês fechado piorar sozinho depois da
    virada: os cartões em andamento entravam em TODOS os meses, então um cartão
    sem membro aberto hoje derrubava agosto, julho e o que mais estivesse na
    tela. Mês fechado não muda mais.
    """
    hoje = hoje or datetime.now(FUSO)
    # Sem filtro de mês a pergunta é sobre o board de agora, e aí o que está em
    # andamento conta.
    mes_corrente = (not filtro_mes
                    or (int(filtro_mes[0]), int(filtro_mes[1]))
                    == (hoje.year, hoje.month))

    total = int(d.get("total_concl", 0) or 0)
    faltam = [str(c.get("card", "")) for c in (d.get("concluido_sem_membro") or [])]
    if mes_corrente:
        total += int(d.get("em_andamento", 0) or 0)
        faltam = [str(c.get("card", "")) for c in (d.get("andamento_lista") or [])
                  if not c.get("membros")] + faltam

    if total <= 0:
        return 100.0, [], 0, "Nenhum cartão concluído ou em andamento no período"
    pct = max(0.0, min(100.0, 100 - len(faltam) / total * 100))
    if not faltam:
        legenda = f"{total} cartão(ões) do período — todos com membro"
    else:
        nomes = ", ".join(f'"{n[:30]}"' for n in faltam[:3])
        legenda = f"{len(faltam)} de {total} sem membro: {nomes}"
    return pct, faltam, total, legenda


def _mes_card_criacao(card):
    """Mês do cartão pela data de CRIAÇÃO (ID Trello = ObjectID MongoDB) —
    usado para penalidades e sem_membro, evitando que cartões antigos
    vazem para o mês atual quando são modificados."""
    card_id = card.get("id", "")
    if card_id and len(card_id) >= 8:
        try:
            ts = int(card_id[:8], 16)
            # Mes de BRASILIA, nao de UTC: criado as 22h do dia 31 e do mes 31.
            dt = datetime.fromtimestamp(ts, timezone(timedelta(hours=-3)))
            return (dt.year, dt.month)
        except Exception:
            pass
    return None

def _fmt_tempo(m):
    if m < 60:
        return f"{int(m)}min"
    h = int(m // 60); mm = int(m % 60)
    return f"{h}h{mm:02d}" if mm > 0 else f"{h}h"

def _calcular_fila(listas, cards, membros_map):
    _entradas_fila = entradas_se_preciso(listas)
    pendentes = []
    for card in cards:
        nl = listas.get(card["idList"], "")
        if coluna_em(nl, COLUNAS_SKIP):
            continue
        if card.get("dueComplete", False):
            continue
        lb = _labels(card)
        if "EM ANDAMENTO" in lb:
            continue
        # Espera de terceiro nao e trabalho: o cartao so entra na fila quando o
        # prazo esta vencendo.
        if aguardando_terceiro(card, nl, _entradas_fila):
            continue
        cfg = cfg_coluna(nl)
        us = _users(card, membros_map)
        pendentes.append({
            "nome": card["name"], "lista": nl,
            "prioridade": cfg["prioridade"], "tempo_min": cfg["tempo_min"],
            "data": _data_card(card),
            "membros": ", ".join(MEMBROS_ATIVOS.get(u, u) for u in us) or "—",
            "is_urgente": cfg["prioridade"] >= 10 or "URGENTE" in nl.upper(),
        })
    pendentes.sort(key=lambda x: (-x["prioridade"], x["data"]))
    acum = 0
    for i, p in enumerate(pendentes):
        p["posicao"] = i + 1
        acum += p["tempo_min"]
        p["eta_min"] = acum
    return pendentes

def contar_cartoes(listas, cards, membros_map, id_p, id_t, id_i, filtro_mes=None, *,
                   tempos, conclusoes, janela_ini, entradas, prioridade_de,
                   labels_de=None, regra_placar=False):
    """O LAÇO DE PONTOS, UM SÓ (dono, 18/11). Pura sobre o que recebe.

    Até aqui a mesma conta morava em dois lugares — `placar._processar` (o
    Placar, o chat, a conferência) e `placar_core._processar` (o Painel de
    Metas e o BÔNUS) — desde 03/08, quando foi copiada. Já discordaram em 330
    pontos. Agora as duas telas chamam ESTE laço; o que cada uma busca no
    Trello (e a janela de cada busca) continua com quem chama, para o Placar
    não pagar as consultas extras do Painel.

    `regra_placar` liga as TRÊS regras em que as duas telas ainda respondem
    diferente — escritas aqui uma vez, em vez de copiadas, para o dono
    decidir qual vale (nenhuma toca pontos nem penalidades):
      1. «em andamento»: o Placar não conta cartão com etiqueta de pausa, e o
         lista à parte (`pausados_lista`); o Painel conta;
      2. tempo da coluna: o Placar usa o tempo MEDIDO antes do campo manual,
         e põe a coluna de análise junto; o Painel usa o MANUAL primeiro,
         separa a análise e reparte por pessoa;
      3. `labels_de`: o Placar tira espaço do fim do nome da etiqueta.

    Devolve o dicionário das duas telas juntas (as chaves de uma a mais não
    atrapalham a outra).
    """
    labels_de = labels_de or _labels
    d = {
        "pts_equipe": 0.0, "pen_total": 0.0,
        "pts_membro": {u: 0.0 for u in MEMBROS_ATIVOS},
        "pen_membro": {u: 0.0 for u in MEMBROS_ATIVOS},
        "abertos": 0, "urgentes": 0, "atrasados": 0, "atrasados_pri": 0,
        "atrasados_pri_lista": [], "em_andamento": 0,
        "falta_conf": 0, "falta_info": 0, "sem_membro": 0, "sem_membro_lista": [],
        "falta_pts": 0,
        "pts_pendentes": 0.0, "pend_sem_pts": 0, "pen_cards": [], "andamento_lista": [],
        "pausados_lista": [],
        "tempo_lista": {}, "desativar": 0, "reativar": 0, "pend_lista": {},
        # O que entra na MÉDIA do time (dono, 17/12): `tempo_lista` menos os
        # cartões que a coluna manda ficar de fora. Chave separada, e não um
        # filtro na hora de ler: quem lê a média não precisa saber da regra,
        # e quem lê o trabalho feito não a herda sem querer.
        "tempo_lista_media": {}, "fora_media_qtd": 0, "fora_media_colunas": set(),
        # O MESMO recorte por membro (dono, 17/12): o tempo médio individual
        # dele também não carrega os cartões de controle de estoque.
        "tempo_membro_lista_media": {}, "analise_membro_lista_media": {},
        "analise_lista_media": {},
        "qtd_membro": {u: 0 for u in MEMBROS_ATIVOS},  # cartões concluídos por membro
        "pts_lista": {},   # pontos por coluna (cartões concluídos com pontuação)
        "qtd_lista": {},   # quantidade de cartões concluídos por coluna
        "correcao_concl": 0,  # cartões "CORREÇÃO DE FOTOS" concluídos no mês (retrabalho)
        "total_concl": 0,     # total de cartões concluídos no mês
        "concluido_sem_membro": [],  # cartões concluídos no mês sem membro atribuído
        # Concluídos no mês SEM pontuação, em coluna que pontua. Até aqui o
        # laço só dava `continue` neles: saíam da soma sem ninguém contar, e a
        # TV não tinha como mostrar o quadro "Concluídos s/ Pontuação"
        # (dono, 10/12). Coluna que não pontua (LISTAS_SEM_PONTUACAO) não
        # entra — ali a falta de pontos é a regra, não um esquecimento.
        "concluido_sem_pts": [],
        "tempo_membro_lista": {},  # membro -> coluna -> [minutos] (medido por etiqueta)
        # Busca de demanda, na mesma forma e fora das contas de execucao.
        "analise_lista": {},
        "analise_membro_lista": {},
        # Entregas de cada pessoa, abertas por DIA e por COLUNA.
        #
        # A data de conclusao de cada cartao ja era calculada aqui para decidir o
        # mes — e descartada em seguida. Guarda-la custa nada e e o que permite
        # olhar o ritmo dentro do mes (constante ou concentrado numa ponta) e
        # onde o trabalho da pessoa aconteceu.
        #
        #   membro -> {"dias":    {"AAAA-MM-DD": {"qtd": n, "pts": p}},
        #              "colunas": {nome_da_coluna: {"qtd": n, "pts": p}}}
        "entregas_membro": {},
        # Os cartões que SOMAM, um a um: é esta lista que o retrato diário do
        # Placar congela, e a diferença entre dois retratos que transforma
        # "por que caiu 300?" em subtração.
        "cards_pts": [],
    }
    if regra_placar:
        _pausas = [LABEL_FIM_EXPEDIENTE, "FIM DO EXPEDIENTE",
                   LABEL_INTERROMPIDO_MS, LABEL_INTERROMPIDO]

    for card in cards:
        nl = listas.get(card["idList"], "")
        if nl == "TABELA DE PONTUAÇÃO":
            continue
        lb = labels_de(card)
        us = _users(card, membros_map)
        ok = card.get("dueComplete", False)
        pt = _num(card, id_p)
        tempo = _num(card, id_t)
        interr = _num(card, id_i) or 0

        # ── PENALIDADES: contam no mês em que foram CRIADAS ───────────────────
        if coluna_em(nl, LISTAS_PENALIDADE):
            if filtro_mes:
                mc = _mes_card_criacao(card)  # data de CRIAÇÃO — não vaza penalidades antigas
                if mc and mc != filtro_mes:
                    continue
            if pt:
                v = abs(pt)
                d["pen_total"] += v
                d["pen_cards"].append({"card": card["name"], "valor": v, "membros": us})
                for u in us:
                    if u in d["pen_membro"]:
                        d["pen_membro"][u] += v
            continue

        # ── EM ANDAMENTO (regra 1 do docstring) ───────────────────────────────
        if regra_placar:
            # Cartao com INTERROMPIDO, INTERROMPIDO MS ou FIM DE EXPEDIENTE nao
            # esta em execucao agora, mesmo com EM ANDAMENTO ainda colada nele.
            _pausa = next((x for x in _pausas if x in lb), "")
            if "EM ANDAMENTO" in lb and not _pausa:
                d["em_andamento"] += 1
                d["andamento_lista"].append({"card": card["name"], "lista": nl, "membros": us})
            elif _pausa:
                d["pausados_lista"].append({"card": card["name"], "lista": nl,
                                            "membros": us, "motivo": _pausa})
        elif "EM ANDAMENTO" in lb:
            d["em_andamento"] += 1
            d["andamento_lista"].append({"card": card["name"], "lista": nl, "membros": us})

        # ── CARTÕES ABERTOS/PENDENTES: nunca filtrados por mês ────────────────
        if not ok:
            d["abertos"] += 1
            if "URGENTE" in lb or "URGENTES" in nl.upper():
                d["urgentes"] += 1
            # Atraso, com dois criterios: tempo de execucao e tempo parado na
            # coluna. So o tempo nao bastava — cartao que ninguem tocou tem tempo
            # zero e nunca ficava atrasado, mesmo aberto ha semanas.
            if _card_atrasado(card, nl, tempos, entradas):
                d["atrasados"] += 1
                # A meta fala em "prioritarios P8-P10", e nao no board inteiro.
                if int(prioridade_de(nl) or 5) >= 8:
                    d["atrasados_pri"] += 1
                    d["atrasados_pri_lista"].append({"nome": card["name"], "lista": nl})
            if "FALTA CONFERÊNCIA" in lb:
                d["falta_conf"] += 1
            if "FALTA INFORMAÇÃO" in lb:
                d["falta_info"] += 1
            if not us:
                if not filtro_mes or _mes_card_criacao(card) == filtro_mes:
                    d["sem_membro"] += 1  # data de CRIAÇÃO — conta no mês em que o cartão foi aberto
                    d["sem_membro_lista"].append({"nome": card["name"], "lista": nl})
            if pt is None:
                d["falta_pts"] += 1
            if "PENDENTE" in lb:
                d["pend_lista"][nl] = d["pend_lista"].get(nl, 0) + 1
                if pt:
                    d["pts_pendentes"] += pt
                else:
                    # Pendente sem o campo PONTOS no Trello: é o que explica a
                    # soma zerada com cartões na fila.
                    d["pend_sem_pts"] = d.get("pend_sem_pts", 0) + 1
            if "DESATIVAR" in nl.upper():
                d["desativar"] += 1
            if "REATIVAR" in nl.upper():
                d["reativar"] += 1
            continue

        # ── CARTÃO CONCLUÍDO ──────────────────────────────────────────────────
        if filtro_mes:
            # Sem mes de conclusao confiavel, o cartao fica FORA do mes
            # analisado. Errar para menos e melhor que pontuar duas vezes.
            if _mes_card(card, conclusoes, janela_ini) != filtro_mes:
                continue

        # ── TEMPO DA COLUNA (regra 2 do docstring) ────────────────────────────
        _t = tempos.get(card["id"]) or {}
        if regra_placar:
            # O MEDIDO primeiro (ele já desconta as pausas); o campo manual é
            # reserva, para o cartão sem trecho medido.
            _medido = _t.get("total", 0.0)
            _min_col = None
            if _medido and _medido > 0:
                _min_col = _medido
            elif tempo and tempo > 0:
                _min_col = max(tempo - interr, 0)
            if _min_col is not None:
                d["tempo_lista"].setdefault(nl, []).append(_min_col)
                # O RECORTE DA MÉDIA (dono, 17/12). `tempo_lista` continua
                # INTEIRA: a fila, os gráficos por coluna e o `placar.py` leem
                # dela, e tirar o cartão dali seria apagar trabalho que
                # aconteceu. O que sai é só a MÉDIA do time.
                if fora_da_media(nl, _users(card, membros_map)):
                    d["fora_media_qtd"] = d.get("fora_media_qtd", 0) + 1
                    d["fora_media_colunas"].add(nl)
                else:
                    d["tempo_lista_media"].setdefault(nl, []).append(_min_col)
        else:
            if tempo and tempo > 0:
                # Quem preencheu TEMPO ACUMULADO à mão manda.
                minutos = max(tempo - interr, 0)
                por_membro = {u: minutos for u in us if u in MEMBROS_ATIVOS}
            else:
                minutos = _t.get("total", 0.0)
                # A atribuição segue quem estava no cartão NA ÉPOCA, não quem
                # está agora: em vídeo, quem filma sai e o editor entra depois.
                por_membro = {u: v for u, v in _t.get("por_membro", {}).items()
                              if u in MEMBROS_ATIVOS}
            # Busca de demanda tem contabilidade propria: e trabalho (aparece na
            # linha do tempo), mas nao e execucao de DEMANDA — somada junto,
            # cobraria o alvo de tempo do mes sobre uma conta que nao e a dele.
            _destino = "analise_lista" if coluna_em(nl, LISTAS_ANALISE) else "tempo_lista"
            _destino_mb = ("analise_membro_lista" if coluna_em(nl, LISTAS_ANALISE)
                           else "tempo_membro_lista")
            # O MESMO RECORTE, AGORA TAMBÉM NO INDIVIDUAL (dono, 17/12): os
            # cartões de controle de estoque saem do tempo médio DELE pelo
            # mesmo motivo por que saem do time — são longos de propósito e
            # não são demanda de anúncio. Pontos continuam contando.
            #
            # UM RECORTE SÓ, e a MESMA pergunta (`fora_da_media`): se o time
            # tirasse por uma regra e o indivíduo por outra, o card dele e a
            # barra do time passariam a discordar sobre quais cartões valem.
            _fora_fm = fora_da_media(nl, us)
            if minutos > 0:
                d.setdefault(_destino, {}).setdefault(nl, []).append(minutos)
                if _fora_fm:
                    d["fora_media_qtd"] = d.get("fora_media_qtd", 0) + 1
                    d["fora_media_colunas"].add(nl)
                else:
                    d.setdefault(_destino + "_media", {}).setdefault(
                        nl, []).append(minutos)
            for u, v in por_membro.items():
                if v > 0:
                    (d.setdefault(_destino_mb, {}).setdefault(u, {})
                      .setdefault(nl, []).append(v))
                    if not _fora_fm:
                        (d.setdefault(_destino_mb + "_media", {})
                          .setdefault(u, {}).setdefault(nl, []).append(v))

        # Contagem de concluídos para retrabalho
        d["total_concl"] += 1
        if nl == "CORREÇÃO DE FOTOS: 0 PONTOS":
            d["correcao_concl"] += 1

        # Entrega por dia e por coluna. Conta o cartao mesmo sem pontuacao: a
        # pergunta "onde essa pessoa trabalhou" nao depende de o cartao pontuar.
        # Os pontos entram rateados entre quem estava no cartao, igual ao
        # pts_membro.
        _mem_ok = [u for u in us if u in MEMBROS_ATIVOS]
        if _mem_ok:
            _dt_conc = conclusoes.get(card["id"])
            _dia = _dt_conc.astimezone(FUSO).strftime("%Y-%m-%d") if _dt_conc else None
            _cada_pt = (pt or 0) / len(_mem_ok)
            for u in _mem_ok:
                _e = d["entregas_membro"].setdefault(u, {"dias": {}, "colunas": {}})
                if _dia:
                    _dd = _e["dias"].setdefault(_dia, {"qtd": 0, "pts": 0.0, "ids": []})
                    _dd["qtd"] += 1
                    _dd["pts"] += _cada_pt
                    # Quais cartoes fecharam no dia, e nao so quantos.
                    _dd["ids"].append(card["id"])
                _cc = _e["colunas"].setdefault(nl, {"qtd": 0, "pts": 0.0})
                _cc["qtd"] += 1
                _cc["pts"] += _cada_pt

        # Alerta: concluído sem membro atribuído
        if not us:
            d["concluido_sem_membro"].append({"card": card["name"], "lista": nl})

        # ── PONTUAÇÃO: somente concluídos no mês ──────────────────────────────
        if pt is None:
            if not coluna_em(nl, LISTAS_SEM_PONTUACAO):
                # COM OS MEMBROS (11/12): a Visão Geral do colaborador avisa
                # quantos cartões DELE fecharam sem pontuação. Sem esta chave a
                # lista era só do time, e a tela não tinha como separar. Campo
                # novo, ninguém perde nada: `placar.py:2877` lê o `len` da lista.
                d["concluido_sem_pts"].append({"card": card["name"], "lista": nl,
                                               "membros": list(us)})
            continue
        if coluna_em(nl, LISTAS_SEM_PONTUACAO):
            continue
        d["pts_equipe"] += pt
        d["pts_lista"][nl] = d["pts_lista"].get(nl, 0.0) + pt
        d["qtd_lista"][nl] = d["qtd_lista"].get(nl, 0) + 1
        d["cards_pts"].append({"id": card["id"], "card": card["name"],
                               "lista": nl, "pts": pt, "membros": us})
        ma = [u for u in us if u in MEMBROS_ATIVOS]
        if ma:
            cada = pt / len(ma)
            for u in ma:
                d["pts_membro"][u] += cada
                d["qtd_membro"][u] = d["qtd_membro"].get(u, 0) + 1
    return d


def _processar(listas, cards, membros_map, id_p, id_t, id_i, filtro_mes=None):
    """O Painel de Metas e o BÔNUS. A conta de cada cartão é `contar_cartoes`
    — o mesmo laço do Placar; aqui ficam só as consultas que o Placar não
    paga (ações do board, criadores) e o que sai delas.

    filtro_mes=(year,month) filtra APENAS:
      - pontuação de cartões concluídos  (pts_equipe / pts_membro)
      - penalidades
    Cartões abertos/pendentes são exibidos SEMPRE, independente do mês.
    """
    # O rateio entre cartões simultâneos precisa enxergar o board inteiro, então
    # os tempos são calculados de uma vez, antes do laço.
    _desde = _desde_padrao()
    _tempos = tempos_do_board(cards, membros_map, _desde)
    # A consulta de movimentacao e a mais volumosa de um board ativo. Limitada em
    # paginas: perder o registro de conclusao de um cartao muito antigo apenas o
    # deixa de fora do mes, que ja e o comportamento seguro.
    _acoes_mov = acoes_movimento(_desde, max_paginas=5)
    _acoes_board = _buscar_acoes_board(_desde)
    _conclusoes = datas_de_conclusao(_acoes_mov)
    _entradas = entradas_na_coluna(_acoes_mov)
    try:
        _janela_ini = datetime.fromisoformat(_desde.replace("Z", "+00:00"))
    except Exception:
        _janela_ini = None
    d = contar_cartoes(listas, cards, membros_map, id_p, id_t, id_i, filtro_mes,
                       tempos=_tempos, conclusoes=_conclusoes, janela_ini=_janela_ini,
                       entradas=_entradas,
                       prioridade_de=lambda nl: cfg_coluna(nl).get("prioridade", 5),
                       labels_de=_labels, regra_placar=False)
    # membro -> [(ini, fim)] com cartao EM ANDAMENTO. E a linha do tempo que
    # a ociosidade precisa: sem ela so da para subtrair totais, e as folgas
    # de 10 e de 5 minutos exigem saber QUANDO cada buraco aconteceu.
    d["intervalos_membro"] = intervalos_por_membro(cards, _acoes_board,
                                                   membros_map, listas=listas)
    # Dia a dia de cada pessoa: cartoes iniciados, interrompidos e o tempo de
    # execucao. E o que separa um dia sem entrega de um dia sem trabalho.
    # membro -> {"AAAA-MM-DD": {"iniciados", "interrompidos", "ativos", "minutos"}}
    d["atividade_dia"] = atividade_por_dia(cards, _acoes_board, membros_map)
    # As mesmas execucoes, sem somar: cada cartao com a hora em que comecou e
    # terminou. E o que a linha do tempo do dia precisa.
    # membro -> {"AAAA-MM-DD": [{"card","ini","fim","min"}]}
    d["execucoes_dia"] = execucoes_por_dia(cards, _acoes_board, membros_map,
                                          listas=listas)
    # Demandas que cada pessoa ABRIU no mes: quantas, quantos pontos e em que
    # coluna pararam.
    try:
        d["demandas_criadas"] = demandas_criadas(
            cards, listas, membros_map, criadores_de_cartao(_desde),
            filtro_mes=filtro_mes, id_pontos=id_p)
    except Exception:
        # Uma consulta a mais ao Trello nunca pode derrubar a tela inteira.
        d["demandas_criadas"] = {}
    return d


# ── Conferência ──────────────────────────────────────────────────────────────
# `python3 placar_core.py`. Este arquivo não tinha auto-teste, e `agora_br`
# virou a porta única da hora de Brasília para nove arquivos — o quarto
# verificador cobrou a guarda em 28/09.
#
# O DEFEITO QUE ELA IMPEDE: o container do Railway roda em UTC. Sem converter,
# o Histórico carimbava 17h no que o colaborador gerou às 14h, e às 21h do dia
# 30 o chat respondia a pontuação do mês seguinte.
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

    _utc = datetime.now(timezone.utc)
    _br = agora_br()

    ok("agora_br devolve datetime", isinstance(_br, datetime))

    # ── OCIOSIDADE 2027: O BALDE UNICO (dono, 30/12) ─────────────────────────
    # A vigencia e POR DIA: 31/12/2026 ainda e a regra velha, 01/01/2027 ja e
    # a nova — e o dia chega como date, datetime ou o texto "AAAA-MM-DD" de
    # `relogio_ponto` (as tres formas que o Studio usa).
    ok("31/12/2026 mantem as tolerancias de 10 e 5 min",
       gracas_do_dia(date(2026, 12, 31)) == (GRACA_INICIO_MIN, GRACA_ENTRE_MIN) == (10, 5))
    ok("de 01/01/2027 em diante as tolerancias gastam do balde (zero por fora)",
       gracas_do_dia(date(2027, 1, 1)) == (0, 0)
       and gracas_do_dia("2027-01-04") == (0, 0)
       and gracas_do_dia(datetime(2027, 3, 2, 9, 0, tzinfo=FUSO)) == (0, 0))
    ok("a MAXX tem o balde da metade so desde 2027 (60 -> 30; 2026 fica 60)",
       balde_maxx(60, "2027-01-04") == 30.0 and balde_maxx(60, date(2026, 12, 30)) == 60.0
       and balde_maxx(90, date(2027, 1, 2)) == 45.0)
    # E pela conta de verdade do dia: o mesmo buraco de 4 min entre cartoes
    # some em 2026 (tolerancia de 5) e conta em 2027.
    _e27 = datetime(2027, 1, 4, 8, 0, tzinfo=FUSO)
    _j27 = [(_e27, _e27 + timedelta(hours=2))]
    _a27 = [(_e27, _e27 + timedelta(minutes=50)),
            (_e27 + timedelta(minutes=54), _e27 + timedelta(hours=2))]
    ok("o buraco de 4 min: zero com as tolerancias de 2026, 4 com as de 2027",
       ociosidade_do_dia(_j27, _a27, *gracas_do_dia(date(2026, 12, 30)))[0] == 0.0
       and abs(ociosidade_do_dia(_j27, _a27, *gracas_do_dia(_e27))[0] - 4.0) < 0.01)

    # ── O RECESSO SAI DO CALENDARIO (dono, 30/12) ────────────────────────────
    # Pela forma real da linha de `abonos.carregar`: o periodo da equipe
    # aprovado sai como feriado; o pedido de UMA pessoa, o pendente e a
    # parada de meio dia nao tiram o dia de ninguem.
    import abonos as _ab_rc
    from datetime import time as _tm_rc
    def _linha_rc(d0, d1, tipo="periodo", user="", status="aprovado",
                  ini=_tm_rc(0, 0), fim=_tm_rc(23, 59)):
        return {"data": d0, "data_fim": d1, "inicio": ini, "fim": fim,
                "tipo": tipo, "user": user, "status": status, "motivo": "recesso",
                "assunto": _ab_rc.ASSUNTO_PADRAO}
    _lista_rc = [_linha_rc(date(2026, 12, 24), date(2027, 1, 3)),
                 _linha_rc(date(2026, 12, 23), date(2026, 12, 23), tipo="parada",
                           ini=_tm_rc(12, 0)),
                 _linha_rc(date(2027, 1, 5), date(2027, 1, 9), user="bia"),
                 _linha_rc(date(2027, 1, 12), date(2027, 1, 12), status="pendente")]
    _dias_rc = _ab_rc.dias_de_recesso(_lista_rc)
    ok("recesso: o periodo coletivo aprovado vale para cada dia da faixa",
       date(2026, 12, 28) in _dias_rc and date(2027, 1, 2) in _dias_rc
       and len(_dias_rc) == 11)
    ok("recesso: parada de meio dia, pedido de uma pessoa e pendente NAO entram",
       not ({date(2026, 12, 23), date(2027, 1, 6), date(2027, 1, 12)} & _dias_rc))
    _g_rc = dict(_recesso_cache)
    _g_la = globals()["_lista_abonos"]
    try:
        globals()["_lista_abonos"] = lambda: _lista_rc
        _recesso_cache.update(ts=None, dias=frozenset())
        ok("recesso: 28/12/2026 (segunda) deixa de ser dia util, como um feriado",
           eh_dia_util(date(2026, 12, 28)) is False
           and eh_dia_util(date(2026, 12, 23)) is True
           and eh_dia_util(date(2027, 1, 4)) is True)
        ok("recesso: o dia de recesso nao vira feriado com nome (nome_do_feriado segue so o calendario)",
           nome_do_feriado(date(2026, 12, 28)) == ""
           and nome_do_feriado(date(2026, 12, 25)) != "")
        ok("recesso: a folha pede o calendario sem recesso (conta_recesso=False)",
           eh_dia_util(date(2026, 12, 28), conta_recesso=False) is True)
        ok("recesso: os dias uteis de dezembro perdem os do recesso",
           dias_uteis_do_mes(2026, 12)[0]
           == sum(1 for _d in range(1, 32)
                  if eh_dia_util(date(2026, 12, _d), conta_recesso=False)) - 5)
        globals()["_lista_abonos"] = lambda: (_ for _ in ()).throw(RuntimeError("off"))
        _recesso_cache.update(ts=None, dias=frozenset())
        ok("recesso: sem planilha, nenhum recesso — o dia continua util",
           eh_dia_util(date(2026, 12, 28)) is True)
    finally:
        globals()["_lista_abonos"] = _g_la
        _recesso_cache.clear()
        _recesso_cache.update(_g_rc)

    # ── A FOLGA DE OCIOSIDADE DO DIA (dono, 17/12) ───────────────────────────
    #
    # Uma pergunta, uma resposta: a tela da equipe, o aviso no Trello e a conta
    # do mes leem DAQUI. Tres respostas para "quanto se pode parar por dia"
    # passariam a discordar — a questao seria so quando.
    ok("sem planilha, a folga do dia cai no padrao, e nunca em zero",
       folga_ocio_dia(2026, 12) == float(PAUSA_PESSOAL_MIN)
       and PAUSA_PESSOAL_MIN > 0)
    ok("a configuracao do mes manda, quando vem junto",
       folga_ocio_dia(cfg={"folga_ocio_dia_min": 90}) == 90.0
       # Valor sujo na planilha nao vira folga zero: zero devolveria o alerta
       # aos 5 minutos, que e o defeito que esta folga calou.
       and folga_ocio_dia(cfg={"folga_ocio_dia_min": "x"}) == float(PAUSA_PESSOAL_MIN)
       and folga_ocio_dia(cfg={}) == float(PAUSA_PESSOAL_MIN)
       # Numero NEGATIVO gravado a mao tambem cai no padrao: folga negativa
       # faria `situacao_da_folga` dizer "estourou" no primeiro minuto parado.
       and folga_ocio_dia(cfg={"folga_ocio_dia_min": -5}) == float(PAUSA_PESSOAL_MIN)
       and folga_ocio_dia(cfg={"folga_ocio_dia_min": 0}) == 0.0)
    _bur_t = [{"data": "2026-12-17", "minutos": 20.0},
              {"data": "2026-12-17", "minutos": 5.5},
              {"data": "2026-12-16", "minutos": 99.0}]
    ok("ociosidade_de_hoje soma so o dia pedido",
       ociosidade_de_hoje(_bur_t, date(2026, 12, 17)) == 25.5
       and ociosidade_de_hoje(_bur_t, "2026-12-16") == 99.0
       and ociosidade_de_hoje(_bur_t, date(2026, 12, 15)) == 0.0
       and ociosidade_de_hoje(None, date(2026, 12, 17)) == 0.0)
    ok("situacao_da_folga: usados, restam e se estourou",
       situacao_da_folga(25.0, 60.0) == (25.0, 35.0, False)
       # NA folga ainda nao estourou: o alerta volta DEPOIS dela, nao nela.
       and situacao_da_folga(60.0, 60.0) == (60.0, 0.0, False)
       and situacao_da_folga(60.5, 60.0)[2] is True
       and situacao_da_folga(None, 60.0) == (0.0, 60.0, False))

    # A ORDEM AQUI IMPORTA, e custou uma mutação para descobrir.
    #
    # A conta das três horas subtrai dois datetimes ingênuos. Com `agora_br`
    # devolvendo COM fuso, essa subtração levanta TypeError e o auto-teste
    # MORRE antes de reprovar qualquer coisa — a mutação passava verde por
    # ausência de saída, não por acerto. Guarda que explode não reprova: ela
    # só some. Por isso o teste do fuso vem primeiro.
    ok("agora_br vem SEM fuso colado", _br.tzinfo is None)

    # TRÊS HORAS ATRÁS DO UTC, que é o ponto inteiro.
    if _br.tzinfo is None:
        _dif = (_utc.replace(tzinfo=None) - _br).total_seconds() / 3600
        ok("e está três horas atrás do UTC", 2.9 < _dif < 3.1)
    else:
        ok("e está três horas atrás do UTC", False)

    # SEM tzinfo, E ISSO É DE PROPÓSITO.
    #
    # Quase todo leitor desta base compara com data ingênua. Devolver com fuso
    # trocaria um erro de três horas por `TypeError: can't compare offset-naive
    # and offset-aware datetimes` — que já derrubou produção duas vezes aqui, e
    # só aparece no clique, nunca no import.
    try:
        _ = _br < datetime(2030, 1, 1)
        _compara = True
    except TypeError:
        _compara = False
    ok("entao compara com data ingenua sem levantar TypeError", _compara)

    ok("hoje_br e a data de agora_br", hoje_br() == agora_br().date())
    ok("e e date, nao datetime",
       hoje_br().__class__.__name__ == "date")

    # O FUSO É O DA CONSTANTE, e não um número escrito de novo aqui dentro.
    # Duas definições do mesmo fuso discordariam no horário de verão — é a
    # Forma 5 do CLAUDE.md nascendo outra vez.
    import inspect as _insp_pc
    _c = _insp_pc.getsource(agora_br)
    ok("o fuso vem da constante FUSO", "FUSO" in _c and "-3" not in _c)
    ok("e hoje_br nao redefine o fuso",
       "FUSO" not in _insp_pc.getsource(hoje_br))

    # ── `ritmo_do_mes` CALCULA MES E DIA ────────────────────────────────
    #
    # Era ele o defeito que a isencao larga escondia: eu tinha isentado o
    # ARQUIVO placar_core inteiro da varredura de fuso "porque e onde
    # `agora_br` mora". `ritmo_do_mes` usa `hoje.year`, `hoje.month` e
    # `hoje.day` — as 21h do dia 30 o container ja esta no dia 1 do mes
    # seguinte, e a funcao devolvia None: o velocimetro da Meta Mensal
    # perdia a cor justo no fim do mes, quando ela importa.
    # O RELOGIO DO TESTE E FIXO num dia util ja andado (01/01/2027): no dia
    # 1º de janeiro, feriado, `decorridos` e 0 e a funcao devolve None com
    # razao. Troca-se `agora_br` do modulo, que e o que o padrao de `hoje`
    # le; se a funcao passar a usar outro relogio, o mes deixa de bater e
    # isto reprova.
    _agora_real = agora_br
    agora_br = lambda: datetime(2026, 10, 26, 10, 0)
    try:
        _mes_atual = (agora_br().year, agora_br().month)
        ok("ritmo_do_mes responde para o mes corrente",
           ritmo_do_mes(_mes_atual, 5000, 2000) is not None)
    finally:
        agora_br = _agora_real
    # E NAO RESPONDE PARA OUTRO MES: sem isso, o teste acima passaria mesmo
    # com a funcao ignorando o filtro.
    ok("e devolve None para um mes que nao e o de hoje",
       ritmo_do_mes((2020, 1), 5000, 2000) is None)
    # A DATA PADRAO E A DE BRASILIA, e nao a do container. Passando `hoje`
    # explicito a funcao tem de continuar obedecendo quem chamou.
    _c_ritmo = _insp_pc.getsource(ritmo_do_mes)
    ok("o padrao de `hoje` e a hora de Brasilia",
       "hoje or agora_br()" in _c_ritmo)
    ok("mas `hoje` explicito continua mandando",
       ritmo_do_mes((2020, 1), 5000, 2000,
                    hoje=datetime(2020, 1, 15)) is not None)

    # ── TRIAGEM PONTUA, E TRIAGEM NÃO É ETAPA DE TEMPO ──────────────────
    #
    # Dono, 29/09: "configure para a triagem contabilizar pontos sim".
    #
    # Em 28/09 a equipe moveu 18 cartões CONCLUÍDOS para a TRIAGEM entre
    # 10:50 e 17:32. Como TRIAGEM estava em `LISTAS_SEM_PONTUACAO`, os pontos
    # saíram inteiros — da pessoa e da coletiva — sem aviso nenhum
    # (`placar.py:692`, `placar_core.py:2927`). Foi essa a "pontuação que
    # está caindo".
    #
    # DUAS LISTAS, DUAS PERGUNTAS DIFERENTES, e é por isso que ela sai de uma
    # e fica na outra:
    #
    #   LISTAS_SEM_PONTUACAO  "esta coluna paga pontos?"  → TRIAGEM paga
    #   COLUNAS_SKIP          "esta coluna é etapa de
    #                          execução, com tempo e
    #                          capacidade?"               → TRIAGEM não é
    #
    # Tirar de uma e esquecer a outra é a Forma 1 desta base. A guarda cobra
    # as duas.
    ok("TRIAGEM paga pontos", "TRIAGEM" not in LISTAS_SEM_PONTUACAO)
    ok("e continua fora da conta de tempo e capacidade",
       "TRIAGEM" in COLUNAS_SKIP)
    ok("a TABELA DE PONTUAÇÃO continua sem pagar — é a legenda do quadro",
       "TABELA DE PONTUAÇÃO" in LISTAS_SEM_PONTUACAO)
    ok("e as colunas de análise também",
       LISTAS_ANALISE <= LISTAS_SEM_PONTUACAO)

    # E O TEMPO MÉDIO POR COLUNA NÃO GANHA A TRIAGEM DE BRINDE.
    #
    # `placar.py:3150` escolhia as colunas com uma lista escrita à mão
    # ("não é penalidade, não é TABELA DE PONTUAÇÃO, não está em
    # LISTAS_SEM_PONTUACAO") — três respostas para a pergunta que
    # `COLUNAS_SKIP` já responde. Com TRIAGEM saindo de LISTAS_SEM_PONTUACAO,
    # essa lista à mão deixaria a TRIAGEM entrar no mostrador de tempo.
    # Uma pergunta, uma resposta: a tela passa a usar COLUNAS_SKIP.
    import checar_tela as _ct_pc
    _ct_pc.instalar()
    import placar as _pl_pc
    _fonte_tela = _insp_pc.getsource(_pl_pc.pagina_placar)
    ok("o tempo médio por coluna filtra por COLUNAS_SKIP",
       "COLUNAS_SKIP" in _fonte_tela)
    ok("e não por uma lista escrita à mão ao lado dela",
       'nl!="TABELA DE PONTUAÇÃO"' not in _fonte_tela)

    # ── A CREDENCIAL: st.secrets manda, o ambiente é reserva ────────────
    #
    # A ordem importa. Se a env var viesse primeiro, uma variável esquecida
    # numa máquina apontaria a produção para o quadro errado — e o Painel
    # mostraria número de outro board sem ninguém desconfiar.
    # ESTA GUARDA JA NASCEU FRACA, e a mutação a pegou no mesmo dia.
    #
    # A primeira versão comparava `fonte.index("st.secrets")` com
    # `fonte.index("environ")`. Ficou VERDE com a ordem invertida, porque
    # `st.secrets` aparece na DOCSTRING da função, antes de qualquer código.
    # É a mesma armadilha das outras três desta base: guarda que procura
    # TEXTO no arquivo acaba se encontrando a si mesma. A pergunta se faz na
    # estrutura, e depois no comportamento.
    import ast as _ast_cred
    _corpo = _ast_cred.parse(
        _insp_pc.getsource(_cred).lstrip()).body[0].body
    if _corpo and isinstance(_corpo[0], _ast_cred.Expr) and isinstance(
            getattr(_corpo[0], "value", None), _ast_cred.Constant):
        _corpo = _corpo[1:]  # fora a docstring
    ok("o secrets do Streamlit é o PRIMEIRO caminho do corpo",
       bool(_corpo) and isinstance(_corpo[0], _ast_cred.Try))
    ok("e a varredura das variáveis de ambiente vem depois dele",
       any(isinstance(_x, _ast_cred.For) for _x in _corpo[1:]))

    # E O COMPORTAMENTO, com os DOIS presentes: quem vence?
    #
    # A estrutura sozinha não basta — um `try` primeiro que não devolvesse
    # nada passaria. Aqui os dois respondem, e o teste exige o do Streamlit.
    # Se a env var vencesse, uma variável esquecida numa máquina apontaria a
    # produção para outro quadro, calada.
    import checar_tela as _ct_cred
    _falso_st = _ct_cred.instalar()
    _falso_st.secrets = {"trello": {"campo_de_teste": "veio-do-secrets"}}
    _os_cred.environ["_TESTE_CRED_MS"] = "veio-do-ambiente"
    import sys as _sys_cred
    _st_antes = _sys_cred.modules.get("streamlit")
    _sys_cred.modules["streamlit"] = _falso_st
    try:
        ok("com os dois presentes, o secrets vence",
           _cred("campo_de_teste", "_TESTE_CRED_MS") == "veio-do-secrets")
        ok("e a reserva responde quando o secrets não tem o campo",
           _cred("campo_que_nao_existe", "_TESTE_CRED_MS") == "veio-do-ambiente")
        ok("sem nenhum dos dois devolve vazio, e não explode",
           _cred("nao_existe", "_TAMBEM_NAO_EXISTE_MS") == "")
    finally:
        if _st_antes is not None:
            _sys_cred.modules["streamlit"] = _st_antes
        else:
            _sys_cred.modules.pop("streamlit", None)
        del _os_cred.environ["_TESTE_CRED_MS"]

    # NENHUM VALOR DE SECRET NO REPOSITÓRIO. Um commit de secrets.toml já
    # derrubou o Fim de Expediente.
    import subprocess as _sp_pc
    _rastreado = _sp_pc.run(["git", "ls-files", ".streamlit/secrets.toml"],
                            capture_output=True, text=True).stdout.strip()
    ok("`.streamlit/secrets.toml` NÃO está versionado", _rastreado == "")

    # ══ A PONTUAÇÃO QUE OSCILA EM MINUTOS ═══════════════════════════════
    #
    # Dono, 29/09, com três prints: Myrella 2.143 → 2.163 → 2.133. Sobe 20,
    # cai 30, em minutos, sem ninguém tocar no quadro. Não é TRIAGEM, não é
    # mês, não é membro entrando: é do TAMANHO DE UM CARTÃO entrando e
    # saindo da conta sozinho.
    #
    # `_fatias_do_periodo` dividia [desde, AGORA] em 6 pedaços usando
    # `datetime.now()` — as bordas MUDAVAM a cada leitura. Uma ação de
    # conclusão perto de uma borda caía na fatia A numa leitura e na fatia B
    # na seguinte; a fatia que a recebia podia estourar o teto de páginas, e
    # `_paginar_fatia` pagina do mais NOVO para o mais ANTIGO, então o que se
    # perde é justamente a conclusão. Sem a ação de conclusão, `_mes_card`
    # devolve None e o cartão SAI do mês. Na leitura seguinte as bordas
    # mudaram de novo e ele volta.
    #
    # A janela tem de ser a MESMA entre duas leituras próximas, ou a conta
    # não é reprodutível — e conta que não é reprodutível não é conta.
    _d0 = "2026-06-01T00:00:00.000Z"
    _t1 = datetime(2026, 9, 29, 14, 3, 11, tzinfo=timezone.utc)
    _t2 = datetime(2026, 9, 29, 14, 47, 52, tzinfo=timezone.utc)
    ok("as fatias não mudam entre duas leituras da mesma hora",
       _fatias_do_periodo(_d0, 6, agora=_t1)
       == _fatias_do_periodo(_d0, 6, agora=_t2))
    _f = _fatias_do_periodo(_d0, 6, agora=_t1)
    ok("e continuam sendo seis", len(_f) == 6)
    ok("a fatia mais nova segue ABERTA, para pegar o que acabou de acontecer",
       _f[0][1] is None)
    # SEM BURACO ENTRE FATIAS: ação que cai num buraco é conclusão perdida, e
    # o cartão sai do mês em silêncio. A sobreposição de um minuto é de
    # propósito — ação repetida é inofensiva, ação faltando não é.
    _ord = sorted(_f, key=lambda x: x[0])
    _sem_buraco = all(_ord[i + 1][0] <= (_ord[i][1] or "9999")
                      for i in range(len(_ord) - 1))
    ok("e não há buraco entre elas", _sem_buraco)
    ok("a mais antiga começa na borda da janela pedida",
       _ord[0][0][:10] <= _d0[:10])

    # ══ O AVISO DE JANELA TRUNCADA LIA A CHAVE ERRADA ═══════════════════
    #
    # Pior que o defeito: ele me fez CONCLUIR que não houve truncamento.
    #
    # `acoes_movimento` cai em `_acoes_cru_cache` quando o filtro de etiqueta
    # não serve, e esse caminho publica o diagnóstico em
    # `DIAGNOSTICO_POR_FILTRO["cru"]`. A tela lia a chave `FILTRO_MOVIMENTO`
    # ("updateCard"), que nesse caminho nunca é escrita: `{}`, `truncado`
    # falso, aviso mudo — com a janela truncada do outro lado.
    #
    # A guarda que eu escrevi para isso conferia que existe um `if` lendo
    # 'truncado' com aviso dentro. Existia. Ela nunca perguntou se a CHAVE
    # era a que alguém escreve. Forma 3, de novo: verde medindo outro lugar.
    _bk = dict(DIAGNOSTICO_POR_FILTRO)
    try:
        DIAGNOSTICO_POR_FILTRO.clear()
        DIAGNOSTICO_POR_FILTRO["cru"] = {"truncado": True, "acoes": 12000}
        ok("truncamento publicado em 'cru' CHEGA a quem pergunta",
           diagnostico_do_movimento().get("truncado") is True)
        DIAGNOSTICO_POR_FILTRO.clear()
        DIAGNOSTICO_POR_FILTRO[FILTRO_MOVIMENTO] = {"truncado": True}
        ok("e publicado na chave do filtro, também",
           diagnostico_do_movimento().get("truncado") is True)
        DIAGNOSTICO_POR_FILTRO.clear()
        DIAGNOSTICO_POR_FILTRO["cru"] = {"truncado": False, "acoes": 10}
        ok("sem truncamento nenhum, não inventa alarme",
           diagnostico_do_movimento().get("truncado") is not True)
        DIAGNOSTICO_POR_FILTRO.clear()
        ok("e sem diagnóstico nenhum devolve vazio, sem explodir",
           diagnostico_do_movimento() == {})
    finally:
        DIAGNOSTICO_POR_FILTRO.clear()
        DIAGNOSTICO_POR_FILTRO.update(_bk)

    # E A TELA PERGUNTA A ELA, não a uma chave escrita à mão.
    import checar_tela as _ct_diag
    _ct_diag.instalar()
    import placar as _pl_diag
    # POR AST, e não por texto: o nome antigo sobrevive nos COMENTÁRIOS que
    # explicam por que ele saiu, e uma guarda textual se acharia neles. É a
    # armadilha que já derrubou três guardas desta base.
    import ast as _ast_diag
    _arv_conf = _ast_diag.parse(_ast_diag.unparse(_ast_diag.parse(
        _insp_pc.getsource(_pl_diag.bloco_conferencia_de_pontos).lstrip())))
    _nomes = {getattr(_x, "attr", "") or getattr(_x, "id", "")
              for _x in _ast_diag.walk(_arv_conf)
              if isinstance(_x, (_ast_diag.Attribute, _ast_diag.Name))}
    ok("a tela pergunta pela função do diagnóstico",
       "diagnostico_do_movimento" in _nomes)
    ok("e não lê o registro por chave escrita à mão",
       "DIAGNOSTICO_POR_FILTRO" not in _nomes)

    # ══ A FATIA TEM DE IR ATÉ O FIM ═════════════════════════════════════
    #
    # Dono, 29/09: "a queda de ponto vem acontecendo desde o dia 25/09".
    #
    # A conta que explica a data: a janela é de 120 dias em 6 fatias, cada
    # uma cobrindo 20 dias com teto de 5 páginas = 5.000 ações. Isso são
    # 250 AÇÕES POR DIA antes de truncar. Um board de 685 cartões com a
    # equipe trabalhando passa disso — cada movimento, etiqueta, membro,
    # comentário e campo alterado é uma ação. Quando o volume diário cruzou
    # esse patamar, as fatias começaram a truncar, e truncar aqui significa
    # perder as ações MAIS ANTIGAS da fatia, que são as conclusões.
    #
    # Ancorar as bordas na hora (acima) fez a perda parar de OSCILAR. Não
    # fez ela parar de acontecer: fatia que trunca continua perdendo
    # conclusão. O teto é a raiz, e é ele que sobe aqui.
    #
    # Não custa requisição à toa: `_paginar_fatia` para sozinha quando o lote
    # volta com menos de 1000, então o teto só é alcançado por quem realmente
    # tem aquele volume. Ele existe para não girar sem fim, não para caber
    # num orçamento.
    _paginas_pedidas = []

    class _RespFalsa:
        ok, status_code = True, 200

        def __init__(self, quantas):
            self._q = quantas

        def json(self):
            return [{"type": "updateCard", "date": "2026-09-01T00:00:00.000Z",
                     "data": {"card": {"id": "c1"}}} for _ in range(self._q)]

    # AS OITO PÁGINAS CHEIAS VÃO SEMPRE PARA A MESMA FATIA: a mais antiga,
    # reconhecida pelo `since` que ela manda. Antes o duplo contava as
    # páginas no total, e as fatias correm em paralelo: quando as threads
    # dividiam as oito entre si, nenhuma batia no teto e a mutação que
    # divide o orçamento passava VERDE numa rodada e vermelha na outra
    # (`checar_mutacao`, 05/10). Guarda que depende da ordem das threads
    # não é guarda.
    import threading as _th_pg
    _trava_pg = _th_pg.Lock()
    _por_fatia_pg = {}

    def _get_falso(url, params=None, timeout=None):
        with _trava_pg:
            _paginas_pedidas.append(params)
            _k = (params or {}).get("since")
            _por_fatia_pg[_k] = _por_fatia_pg.get(_k, 0) + 1
            _n = _por_fatia_pg[_k]
        # A fatia mais antiga começa um minuto ANTES do `desde` (a borda é
        # ancorada); todas as outras começam dias depois. Texto ISO compara
        # na ordem do tempo.
        _cheia = str(_k or "") <= "2026-09-01T00:00:00.000Z" and _n <= 8
        return _RespFalsa(1000 if _cheia else 10)

    # PELA CADEIA, E NÃO PELA FUNÇÃO SOLTA. A primeira versão desta guarda
    # chamava `_paginar_fatia` passando `PAGINAS_POR_FATIA` À MÃO — e a
    # mutação que devolvia a divisão do orçamento passou VERDE, com razão:
    # quem decide o teto é `_acoes_cru`, e a guarda nunca o executava. É a
    # Forma 7 desta base: exercitar a função certa com uma entrada que o
    # sistema não produz. Aqui quem roda é `_acoes_cru`.
    _req_antes = requests.get
    _bk_key, _bk_board = TRELLO_KEY, BOARD_ID
    try:
        requests.get = _get_falso
        TRELLO_KEY, BOARD_ID = "k", "b"
        _diag_t = {"erro": None, "paginas": 0, "acoes": 0, "cartoes": 0,
                   "http": None, "filtro": "cru", "tipos": {}}
        _por_card = _acoes_cru("2026-09-01T00:00:00.000Z", 20, _diag_t)
        # Oito páginas CHEIAS na primeira fatia atendida: com o teto antigo
        # de 5, a leitura parava na quinta e as três mais antigas — as
        # conclusões — sumiam, marcando truncado.
        ok("a fatia pagina até o fim, e não para no teto antigo de 5",
           _diag_t["paginas"] >= 9 and not _diag_t.get("truncado"))
        ok("e traz as ações das páginas que antes ficavam de fora",
           _diag_t["acoes"] >= 8000)
    finally:
        requests.get = _req_antes
        TRELLO_KEY, BOARD_ID = _bk_key, _bk_board

    # E O TETO CONTINUA EXISTINDO: sem ele, um board em laço gira sem fim.
    _paginas_pedidas.clear()
    try:
        requests.get = lambda url, params=None, timeout=None: (
            _paginas_pedidas.append(1) or _RespFalsa(1000))
        _a2, _t2, _e2, _h2, _p2, _tr2 = _paginar_fatia(
            "2026-09-01T00:00:00.000Z", None, PAGINAS_POR_FATIA)
        ok("com página cheia sem fim, ela PARA no teto", _p2 == PAGINAS_POR_FATIA)
        ok("e marca truncado, para o aviso subir na tela", _tr2 is True)
    finally:
        requests.get = _req_antes

    ok("o teto por fatia é generoso o bastante para o board de hoje",
       PAGINAS_POR_FATIA >= 20)

    # ══ AS DUAS REGRAS QUE O DONO DITOU EM 29/09 ════════════════════════
    #
    #   1. "se um cartão for concluído e depois houver modificações nele,
    #      inclusão de comentário ou descrição, ele não pode somar a
    #      pontuação novamente"
    #   2. "se for concluído, remover o botão de concluído, colocar uma
    #      etiqueta e depois for concluído de novo, o sistema conta 2 vezes?"
    #
    # O comportamento já era o certo — e é exatamente por isso que a guarda
    # precisa existir. Regra que ninguém mede é regra que a próxima mudança
    # quebra em silêncio, e esta mexe em dinheiro de gente.
    def _ac(cid, quando, de, para):
        return {"type": "updateCard", "date": quando,
                "data": {"card": {"id": cid, "dueComplete": para},
                         "old": {"dueComplete": de}}}

    # 1. COMENTAR E EDITAR NÃO CONCLUEM NADA.
    _hist = {"k1": [
        _ac("k1", "2026-08-10T10:00:00.000Z", False, True),   # concluiu em AGOSTO
        {"type": "commentCard", "date": "2026-09-20T10:00:00.000Z",
         "data": {"card": {"id": "k1"}, "text": "olha isso"}},
        {"type": "updateCard", "date": "2026-09-21T10:00:00.000Z",
         "data": {"card": {"id": "k1"}, "old": {"desc": "antes"}}},
        {"type": "addLabelToCard", "date": "2026-09-22T10:00:00.000Z",
         "data": {"card": {"id": "k1"}}},
    ]}
    _fim = datas_de_conclusao(_hist)
    ok("comentário e edição depois da conclusão NÃO mudam o mês",
       (_fim["k1"].year, _fim["k1"].month) == (2026, 8))
    _card_k1 = {"id": "k1", "dueComplete": True,
                "dateLastActivity": "2026-09-22T10:00:00.000Z"}
    ok("e o cartão continua sendo de agosto, não do mês do comentário",
       _mes_card(_card_k1, _fim) == (2026, 8))

    # 1b. O MÊS É O DE BRASÍLIA. Concluído às 23h30 de 31/08 em Brasília é
    # 02h30 de 01/09 em UTC: sem converter, os pontos iam para setembro.
    _fim_noite = datas_de_conclusao(
        {"kn": [_ac("kn", "2026-09-01T02:30:00.000Z", False, True)]})
    ok("concluído 23h30 do último dia (Brasília) pontua NAQUELE mês",
       _mes_card({"id": "kn", "dueComplete": True,
                  "dateLastActivity": "2026-09-01T02:30:00.000Z"},
                 _fim_noite) == (2026, 8))
    ok("e sem ação de conclusão, a última atividade também é lida em Brasília",
       _mes_card({"id": "kx", "dateLastActivity": "2026-09-01T02:30:00.000Z"},
                 {}) == (2026, 8))
    ok("concluído às 03h01 UTC do dia 1º já é do mês novo",
       _mes_card({"id": "km"}, {"km": datetime(2026, 9, 1, 3, 1,
                                               tzinfo=timezone.utc)})
       == (2026, 9))
    # Criação: o id do Trello traz o segundo em UTC nos 8 primeiros hex.
    _id_noite = "%08x" % int(datetime(2026, 9, 1, 2, 0,
                                      tzinfo=timezone.utc).timestamp())
    ok("cartão criado 23h de 31/08 (Brasília) é penalidade de agosto",
       _mes_card_criacao({"id": _id_noite + "0" * 16}) == (2026, 8))
    # As duas cópias de `_mes_card_criacao` (aqui e em placar.py) são
    # toleradas em `checar_alcance.GEMEAS_TOLERADAS` como "idênticas, byte a
    # byte". Se uma for corrigida e a outra não, o Painel e a Análise contam
    # penalidade em meses diferentes — confere-se o CÓDIGO, não a promessa.
    import ast as _ast_mc
    def _fonte_topo(arquivo, nome):
        with open(arquivo, encoding="utf-8") as _fh:
            _src = _fh.read()
        for _no in _ast_mc.parse(_src).body:
            if isinstance(_no, _ast_mc.FunctionDef) and _no.name == nome:
                return _ast_mc.get_source_segment(_src, _no)
        return None
    _mc_core = _fonte_topo(__file__, "_mes_card_criacao")
    # Desde 18/11 a cópia do placar.py saiu (o laço é um só): a guarda passa
    # a exigir UMA, e não duas iguais.
    ok("_mes_card_criacao existe só no core (a cópia do placar saiu com o laço único)",
       _mc_core is not None
       and _fonte_topo(
           _os_cred.path.join(_os_cred.path.dirname(_os_cred.path.abspath(
               __file__)), "placar.py"), "_mes_card_criacao") is None)
    # O dia da entrega também: `.astimezone()` sem argumento usa o fuso do
    # container, que no Railway é UTC.
    _src_proc = _fonte_topo(__file__, "_processar") or ""
    # 1c. DESEMPENHO POR COLABORADOR MOSTRA SÓ A CONTRIBUIÇÃO PARA A
    # COLETIVA (dono, 02/10): nem a meta individual nem o "bateu". No Painel
    # e na TV — os dois desenham o bloco, e cada um tinha a sua conta.
    ok("contribuição = (pontos − penalidade) ÷ meta coletiva",
       contribuicao_coletiva(3100, 33, 9000) == (3067, 3067 / 9000 * 100))
    ok("saldo negativo não vira barra negativa",
       contribuicao_coletiva(10, 50, 9000)[1] == 0.0)
    ok("sem meta coletiva não divide por zero",
       contribuicao_coletiva(10, 0, 0) == (10, 0.0))
    _pl_arq = _os_cred.path.join(_os_cred.path.dirname(
        _os_cred.path.abspath(__file__)), "placar.py")
    for _fn_ind in ("_barra", "_tv_full_html"):
        _src_ind = _fonte_topo(_pl_arq, _fn_ind) or ""
        ok(f"{_fn_ind} não mostra meta individual",
           _src_ind and "meta_ind" not in _src_ind
           and "contribuicao_coletiva" in _src_ind)
    ok("_processar não converte data com o fuso do container",
       _src_proc and not any(
           isinstance(_n, _ast_mc.Call)
           and getattr(_n.func, "attr", "") == "astimezone"
           and not _n.args and not _n.keywords
           for _n in _ast_mc.walk(_ast_mc.parse(_src_proc))))

    # 2. REABRIR E RECONCLUIR NÃO DUPLICA — MIGRA.
    _hist2 = {"k2": [
        _ac("k2", "2026-08-10T10:00:00.000Z", False, True),   # concluiu
        _ac("k2", "2026-09-05T10:00:00.000Z", True, False),   # desmarcou
        {"type": "addLabelToCard", "date": "2026-09-05T10:05:00.000Z",
         "data": {"card": {"id": "k2"}}},                     # etiquetou
        _ac("k2", "2026-09-06T10:00:00.000Z", False, True),   # concluiu de novo
    ]}
    _fim2 = datas_de_conclusao(_hist2)
    ok("reabrir e reconcluir guarda UMA data, e não duas",
       isinstance(_fim2.get("k2"), datetime))
    ok("e essa data é a da ÚLTIMA conclusão",
       (_fim2["k2"].year, _fim2["k2"].month, _fim2["k2"].day)
       == (2026, 9, 6))
    ok("então o cartão conta em setembro, UMA vez",
       _mes_card({"id": "k2", "dueComplete": True,
                  "dateLastActivity": "2026-09-06T10:00:00.000Z"},
                 _fim2) == (2026, 9))
    ok("e NÃO conta mais em agosto — migrou, não duplicou",
       _mes_card({"id": "k2", "dueComplete": True,
                  "dateLastActivity": "2026-09-06T10:00:00.000Z"},
                 _fim2) != (2026, 8))

    # E A DUPLICAÇÃO É IMPOSSÍVEL POR ESTRUTURA, não por sorte: a soma
    # percorre a LISTA DE CARTÕES, um cartão por volta. Somar duas vezes
    # exigiria o mesmo cartão duas vezes na lista do Trello.
    import ast as _ast_dup
    # Desde 18/11 o laço é UM (`contar_cartoes`), e as duas telas o chamam.
    _arv_proc = _ast_dup.parse(_insp_pc.getsource(contar_cartoes).lstrip())
    _laco_por_card = any(
        isinstance(_x, _ast_dup.For)
        and isinstance(_x.target, _ast_dup.Name) and _x.target.id == "card"
        for _x in _ast_dup.walk(_arv_proc))
    ok("a soma percorre os CARTÕES, um por volta — duplicar é impossível",
       _laco_por_card)
    # UM LAÇO, DUAS TELAS: nenhuma das duas `_processar` tem laço próprio
    # sobre os cartões; as duas chamam `contar_cartoes`.
    def _tem_laco(fn):
        return any(isinstance(_x, _ast_dup.For) and isinstance(_x.target, _ast_dup.Name)
                   and _x.target.id == "card"
                   for _x in _ast_dup.walk(_ast_dup.parse(_insp_pc.getsource(fn).lstrip())))
    ok("Placar e Painel de Metas chamam o MESMO laço (contar_cartoes), sem cópia",
       "contar_cartoes(" in _insp_pc.getsource(_pl_diag._processar)
       and "contar_cartoes(" in _insp_pc.getsource(_processar)
       and not _tem_laco(_pl_diag._processar) and not _tem_laco(_processar))

    # A ETIQUETA NÃO ENCOSTA NA PONTUAÇÃO. Ela conta tempo e trabalho em
    # andamento; quem paga é a coluna, o campo PONTOS e o `dueComplete`.
    _f_proc = _insp_pc.getsource(_pl_diag._processar)
    _trecho_pts = _f_proc.split("PENALIDADES")[-1]
    ok("nenhuma etiqueta decide pontuação",
       'in lb' not in _trecho_pts.split("pts_equipe")[0][-900:])

    # ══ 103% COM 660 PONTOS FALTANDO ════════════════════════════════════
    #
    # Dono, 29/09: "se faltam 660 pontos para reduzirem uma das penalidades
    # para baterem a meta MAXX, não deve aparecer como 103% até que esses 660
    # pontos sejam realizados".
    #
    # Ele está certo. O número do velocímetro era `saldo / meta_maxx`, só
    # pontuação — e o teto de penalidades, que é o que de fato trava a meta,
    # não entrava. A MOLDURA do mesmo velocímetro já recebia `bateu_maxx`,
    # que conta o abatimento: a mesma peça dizia duas coisas ao mesmo tempo.
    #
    # Com a meta travada, o alvo de verdade não é a meta: é a meta MAIS o que
    # falta para apagar a ocorrência que a derruba. É esse o denominador.
    ok("sem trava, a porcentagem é a da meta, como sempre foi",
       abs(pct_da_meta(11140, 10800, 0) - 103.15) < 0.05)
    ok("com 660 travando, o alvo vira saldo+660 e a conta cai abaixo de 100",
       abs(pct_da_meta(11140, 10800, 660) - 94.41) < 0.05)
    ok("e ela NUNCA chega a 100 enquanto faltar um ponto para destravar",
       pct_da_meta(11799, 10800, 1) < 100)
    ok("no ponto exato do destrave, bate 100",
       abs(pct_da_meta(11800, 10800, 0) - 109.26) < 0.05)
    ok("meta zerada não levanta divisão por zero",
       pct_da_meta(500, 0, 0) == 0.0)
    ok("e destrave None é tratado como sem trava",
       abs(pct_da_meta(11140, 10800, None) - 103.15) < 0.05)
    # O BURACO: SALDO ABAIXO DA META, COM DESTRAVE.
    #
    # Todo valor testado aqui saiu do print de 29/09, onde o saldo (11.140)
    # ja passava da meta (10.800). No meio do mes o saldo esta ABAIXO — e a
    # conta antiga trocava a meta pelo destrave e inflava a barra.
    ok("pct meio do mes: 5.000 de 10.800 com destrave nao vira 88%",
       abs(pct_da_meta(5000, 10800, 660) - 46.30) < 0.05)
    ok("pct comeco do mes: 1.000 de 10.800 com destrave nao vira 60%",
       abs(pct_da_meta(1000, 10800, 660) - 9.26) < 0.05)
    ok("pct com destrave nunca e maior do que sem destrave",
       all(pct_da_meta(s, 10800, 660) <= pct_da_meta(s, 10800, 0) + 1e-9
           for s in (0, 1000, 5000, 10799, 10800, 11140, 20000)))
    ok("pct so chega a 100 quando o saldo passa da meta E nada trava",
       pct_da_meta(10800, 10800, 660) < 100 and
       pct_da_meta(10800, 10800, 0) >= 100)

    # ══ A BARRA DE PENALIDADE DIZIA 100% COM O TETO ESTOURADO ═══════════
    #
    # "Menos de 4 penalidades — 100%", em vermelho, com "4 ocorrência(s) /
    # máx 3" logo abaixo. Naquela fileira toda barra em 100% significa
    # CRITÉRIO CUMPRIDO; só esta queria dizer "teto consumido", o oposto.
    # Num painel que a equipe lê de relance, o número vale mais que a cor.
    ok("dentro do teto, o critério está cumprido: 100%",
       pct_criterio_penalidade(2, 3, 0, 11140) == 100.0)
    ok("no limite exato ainda está cumprido",
       pct_criterio_penalidade(3, 3, 0, 11140) == 100.0)
    ok("estourado, NUNCA mostra 100",
       pct_criterio_penalidade(4, 3, 660, 11140) < 100)
    ok("e o que mostra é o caminho andado rumo ao destrave",
       abs(pct_criterio_penalidade(4, 3, 660, 11140) - 94.41) < 0.05)
    ok("estourado sem abatimento configurado, mostra zero",
       pct_criterio_penalidade(4, 3, None, 11140) == 0.0)

    # ══ A META SOBE ENQUANTO A PENALIDADE TRAVA ═════════════════════════
    #
    # Dono, 29/09: "se há pontuação necessária para bater a meta MAXX,
    # precisa subir de 10.800 para 11.800 a meta". Bater 10.800 com 4
    # penalidades e teto 3 não entrega a MAXX: o alvo real inclui o bloco de
    # pontos que apaga a ocorrência sobrando.
    _cfg_t = {"max_pen_normal": 5, "max_pen_maxx": 3,
              "pts_por_penalidade": 1000}
    _sit_t = situacao_metas(11140, 9000, 10800, 4, _cfg_t)
    ok("com o teto estourado, a meta MAXX exibida sobe para 11.800",
       _sit_t["meta_maxx_efetiva"] == 11800.0)
    ok("e faltam 660 — o número que a tela já mostrava",
       _sit_t["pts_destrava_maxx"] == 660.0)
    ok("saldo + o que falta É a meta efetiva: as duas não podem discordar",
       11140 + _sit_t["pts_destrava_maxx"] == _sit_t["meta_maxx_efetiva"])
    ok("a coletiva está dentro do teto, então a meta dela NÃO sobe",
       _sit_t["meta_col_efetiva"] == 9000.0)
    ok("e a MAXX continua não batida", _sit_t["bateu_maxx"] is False)

    # SEM PENALIDADE NENHUMA, NADA SOBE. Sem isto a guarda acima passaria
    # com uma função que somasse sempre, e o painel pediria pontos que a
    # equipe não deve.
    _sit_ok = situacao_metas(11140, 9000, 10800, 0, _cfg_t)
    ok("sem penalidade, as duas metas ficam como foram configuradas",
       (_sit_ok["meta_col_efetiva"], _sit_ok["meta_maxx_efetiva"])
       == (9000.0, 10800.0))
    ok("e a MAXX está batida", _sit_ok["bateu_maxx"] is True)

    # SEM ABATIMENTO CONFIGURADO não existe caminho de volta por pontos, e a
    # meta não pode subir prometendo um destrave que não acontece.
    _sit_sem = situacao_metas(11140, 9000, 10800, 4,
                              {"max_pen_normal": 5, "max_pen_maxx": 3,
                               "pts_por_penalidade": 0})
    ok("sem pontos por penalidade, a meta não sobe",
       _sit_sem["meta_maxx_efetiva"] == 10800.0)

    # E A PORCENTAGEM SAI DA META EFETIVA.
    ok("11.140 de 11.800 dá 94%, e não 103%",
       abs(pct_da_meta(11140, _sit_t["meta_maxx_efetiva"]) - 94.41) < 0.05)

    # E AS DUAS TELAS PERGUNTAM À MESMA FUNÇÃO — uma pergunta, uma resposta.
    _src_pl = _insp_pc.getsource(_pl_diag)
    ok("o Painel calcula a porcentagem MAXX pela função",
       "pct_da_meta" in _src_pl)
    # 07/10: a barra de penalidade ENCHE com as penalidades (pedido do dono),
    # e as três telas leem a mesma função.
    # analise_metas não importa com o Streamlit trocado deste auto-teste:
    # o bloco é lido por AST, no próprio arquivo.
    import ast as _ast_pen
    _src_am = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "analise_metas.py"), encoding="utf-8").read()
    _fn_am = next(n for n in _ast_pen.walk(_ast_pen.parse(_src_am))
                  if isinstance(n, _ast_pen.FunctionDef)
                  and n.name == "_secao_metas_card")
    import placar as _pl_tv
    ok("e a barra de penalidade também — nas três telas",
       "barra_penalidades(" in _src_pl
       # duas: a coletiva e a MAXX
       and _ast_pen.get_source_segment(_src_am, _fn_am).count("barra_penalidades(") >= 2
       and "barra_penalidades(" in _insp_pc.getsource(_pl_tv._tv_full_html))
    # 10/12: "Tempo Crítico" sai da tela de Atenção quando o cartão é
    # CONCLUÍDO (dono: "quando ele for concluído ele sairá da tela de
    # Atenção, certo?"). Não saía: o alerta olhava só a etiqueta EM
    # ANDAMENTO, e cartão concluído com a etiqueta esquecida ficava ocupando
    # a vaga da próxima demanda. Roda `_alertas_tv_list` de verdade, com o
    # tempo e as ações trocados — a instância que o `placar` enxerga.
    import sys as _sys_tc
    _pc_tc = _sys_tc.modules.get("placar_core") or _sys_tc.modules["__main__"]
    _g_tc = (_pc_tc.tempo_execucao_min, _pc_tc._buscar_acoes_board,
             _pc_tc.cfg_coluna, _pc_tc.colunas_sem_config)
    try:
        _pc_tc.tempo_execucao_min = lambda _cid, _ac: (999, None)
        _pc_tc._buscar_acoes_board = lambda *a, **k: []
        _pc_tc.cfg_coluna = lambda _nl: {"prioridade": 5, "tempo_min": 60}
        _pc_tc.colunas_sem_config = lambda _ls: []

        def _c_tc(cid, concl):
            return {"id": cid, "idList": "LT", "name": cid, "idMembers": ["m1"],
                    "dueComplete": concl, "labels": [{"name": "EM ANDAMENTO"}],
                    "dateLastActivity": "2026-12-10T10:00:00.000Z"}
        _al_tc = _pl_tv._alertas_tv_list(
            {"LT": "CRIATIVO FOTOS (NOVAS: 10/VAR.:2)"},
            [_c_tc("rodando", False), _c_tc("concluido", True)],
            {"m1": "myrelladesouza"})
        _crit_tc = sorted(a["nome"] for a in _al_tc if "Tempo Crítico" in a["lab"])
        ok("Tempo Crítico: cartão concluído sai da tela de Atenção, o que roda fica",
           _crit_tc == ["rodando"])
        if _crit_tc != ["rodando"]:
            print(f"       Tempo Crítico na tela: {_crit_tc}")
    finally:
        (_pc_tc.tempo_execucao_min, _pc_tc._buscar_acoes_board,
         _pc_tc.cfg_coluna, _pc_tc.colunas_sem_config) = _g_tc
    # 10/12: "Em Andamento" da TV sem os INTERROMPIDOS (dono). Por AST: o
    # comentário que explica a saída não conta, só código que lê a lista.
    import ast as _ast_pz, textwrap as _tw_pz
    _arv_pz = _ast_pz.parse(_tw_pz.dedent(_insp_pc.getsource(_pl_tv._tv_full_html)))
    ok("a TV não lista os interrompidos no Em Andamento",
       not any(isinstance(_n, _ast_pz.Constant) and _n.value == "pausados_lista"
               for _n in _ast_pz.walk(_arv_pz)))
    # 07/10: na TV o bloco das metas tinha 22% fixos da altura e cortava a
    # 5a e a 6a linha. O layout mede o que as caixas pedem antes de repartir.
    _src_tvh = _insp_pc.getsource(_pl_tv._tv_full_html)
    ok("a TV mede a altura que as metas pedem, e nao corta as ultimas linhas",
       "ult.offsetTop + ult.offsetHeight" in _src_tvh
       and _src_tvh.index("ult.offsetTop + ult.offsetHeight")
       < _src_tvh.index("var hBt = avail - hS - hB;"))
    # e mede o CONTEUDO, nao a caixa: medir a caixa esticada fazia o bloco
    # crescer a cada atualizacao (07/10, o espaco vazio na TV).
    ok("a TV nao mede a caixa esticada (o bloco crescia a cada minuto)",
       "bb.children[i].scrollHeight" not in _src_tvh)
    # 07/10: coluna configurada (com outra grafia) ou excluída do Trello não
    # pode continuar no aviso nem no alerta da TV.
    _cfg_salvo = {"CORREÇÕES/RETRABALHOS: -30 PONTOS": {"prioridade": 5,
                                                          "tempo_min": 60}}
    ok("coluna configurada sai do aviso, mesmo com espaço a mais no Trello",
       colunas_sem_config(["CORREÇÕES/RETRABALHOS:  -30 PONTOS "], _cfg_salvo) == [])
    ok("coluna que não está mais no Trello não é cobrada",
       colunas_sem_config([], _cfg_salvo) == [])
    ok("coluna nova de verdade continua no aviso",
       colunas_sem_config(["COLUNA NOVA XYZ"], _cfg_salvo) == ["COLUNA NOVA XYZ"])
    _fn_cols = next(n for n in _ast_pen.walk(_ast_pen.parse(_src_am))
                    if isinstance(n, _ast_pen.FunctionDef)
                    and "Colunas novas no Trello" in
                    (_ast_pen.get_source_segment(_src_am, n) or ""))
    ok("o aviso do Studio e o alerta da TV perguntam a colunas_sem_config",
       "colunas_sem_config(" in _ast_pen.get_source_segment(_src_am, _fn_cols)
       and "colunas_sem_config(" in _insp_pc.getsource(_pl_tv._alertas_tv_list)
       and "COLUNAS_DESCONHECIDAS" not in _insp_pc.getsource(_pl_tv._alertas_tv_list))
    # 07/10: a TV é outro processo e guardava as metas por 10 min. Cada volta
    # esquece a memória das configurações antes de desenhar.
    _src_loop = _insp_pc.getsource(_pl_tv._loop_regenerador_tv)
    _src_rel = _insp_pc.getsource(_pl_tv._tv_reler_config)
    ok("a TV relê as metas a cada volta, antes de desenhar",
       "_tv_reler_config()" in _src_loop
       and _src_loop.index("_tv_reler_config()")
       < _src_loop.index('pagina_placar("martinsousa", headless=True)')
       and '("metas_config", "carregar_todas")' in _src_rel)
    import metas_config as _mc_tv
    _lidas = []
    _g_ct = _mc_tv.carregar_todas
    class _Fn:
        def clear(self):
            _lidas.append("limpou")
    _mc_tv.carregar_todas = _Fn()
    try:
        _pl_tv._tv_reler_config()
    finally:
        _mc_tv.carregar_todas = _g_ct
    ok("e de fato limpa a memória das metas", _lidas == ["limpou"])
    ok("barra de penalidades: zero vazia, no teto cheia, acima cheia e diz quanto",
       barra_penalidades(0, 5) == (0.0, "0/5")
       and barra_penalidades(2, 5) == (40.0, "2/5")
       and barra_penalidades(5, 5) == (100.0, "5/5")
       and barra_penalidades(7, 5) == (100.0, "7/5")
       and barra_penalidades(0, 0) == (0.0, "0/0"))
    # 10/12: o termômetro da TV só chega a 100 com TODOS os critérios.
    _crit_t = [{"pct": 100, "ok": True}, {"pct": 100, "ok": True},
               {"pct": 99.8, "ok": False}]
    ok("termômetro: um critério de fora segura em 99 — 99,9 viraria '100%' na tela",
       termometro_da_meta(_crit_t) == (99.0, 2, 3))
    ok("termômetro: todos cumpridos dão 100, e pontuação acima de 100 não compensa",
       termometro_da_meta([{"pct": 140, "ok": True}, {"pct": 100, "ok": True}])
       == (100.0, 2, 2)
       and termometro_da_meta([{"pct": 140, "ok": True}, {"pct": 60, "ok": False}])[0] == 80.0)
    # 11/12, a TV de verdade: 6.066 de 9.300 pts (65%) e os outros cinco
    # verdes mostravam 94%. Com a pontuação como base, mostra 65%.
    _tv_11 = [{"pct": 6066 / 9300 * 100, "ok": False, "base": True}] + [
        {"pct": 100.0, "ok": True} for _ in range(5)]
    ok("termômetro: com a pontuação em 65% e o resto verde, mostra 65 — não 94",
       round(termometro_da_meta(_tv_11)[0]) == 65
       and termometro_da_meta(_tv_11)[1:] == (5, 6))
    _tv_11b = [dict(_tv_11[0])] + [{"pct": 50.0, "ok": False}] + _tv_11[2:]
    ok("termômetro: outro critério caindo DESCONTA da pontuação (65 − 50/6)",
       abs(termometro_da_meta(_tv_11b)[0] - (6066 / 9300 * 100 - 50 / 6)) < 0.01)
    ok("termômetro: pontuação batida e um critério de fora segura em 99",
       termometro_da_meta([{"pct": 120, "ok": True, "base": True},
                           {"pct": 99.9, "ok": False}])[0] == 99.0)
    # ── O QUE SAI DA MÉDIA DO TIME (dono, 17/12) ─────────────────────────────
    # O Nicollas faz controle de estoque na DEMANDAS BLING; os cartões dele são
    # longos de propósito e subiam o tempo médio do TIME. Saem SÓ da média.
    _cfg_fm = {"fora_da_media_de": "nicollas, nicollas1"}
    ok("fora da média: casa sem diferenciar maiúscula, acento nem espaço",
       fora_da_media("X", ["nicollas1"], _cfg_fm)
       and fora_da_media("X", ["NICOLLAS"], _cfg_fm)
       and fora_da_media("X", ["nicollas"], {"fora_da_media_de": " Nicollas "}))
    ok("fora da média: quem não está na lista continua contando",
       not fora_da_media("X", ["beatriz", "luiz"], _cfg_fm)
       and not fora_da_media("X", ["nicollas"], {})
       and not fora_da_media("X", [], _cfg_fm))
    # CARTÃO COMPARTILHADO SAI TAMBÉM: o tempo medido é do CARTÃO, e metade
    # dele não dá para separar. Dito aqui para ninguém descobrir na planilha.
    ok("fora da média: cartão com a pessoa E outra sai da média do mesmo jeito",
       fora_da_media("X", ["beatriz", "nicollas"], _cfg_fm))
    _mes_fm = [{"tempo_lista": {"DEMANDAS BLING": [300.0, 280.0],
                                "EDIÇÃO": [60.0, 70.0]},
                "tempo_lista_media": {"EDIÇÃO": [60.0, 70.0]},
                "fora_media_qtd": 2,
                "fora_media_colunas": {"DEMANDAS BLING"}}]
    ok("fora da média: a média do time ignora os cartões recortados",
       media_execucao(_mes_fm) == 65.0)
    # E `tempo_lista` CONTINUA INTEIRA: a fila, os gráficos por coluna e o
    # `placar.py` leem dela. Tirar o cartão dali seria apagar trabalho feito.
    ok("fora da média: o trabalho continua em `tempo_lista`, inteiro",
       sum(len(v) for v in _mes_fm[0]["tempo_lista"].values()) == 4)
    # MÊS ANTIGO NÃO MUDA SOZINHO: o `placar_snapshot` já gravado não tem a
    # chave nova, e o número que ele sempre deu tem de continuar o mesmo.
    ok("fora da média: mês sem o recorte cai em `tempo_lista` e não muda",
       media_execucao([{"tempo_lista": {"A": [100.0, 200.0]}}]) == 150.0)
    # A REFERÊNCIA PESA O MESMO CONJUNTO QUE A MÉDIA. Se só uma usasse o
    # recorte, o alvo mediria um conjunto e o realizado mediria outro.
    _ref_fm, _n_fm = referencia_execucao(_mes_fm)
    ok("fora da média: a referência pesa o MESMO conjunto que a média",
       _n_fm == 2 and _ref_fm == (cfg_coluna("EDIÇÃO").get("tempo_min") or 0))
    ok("fora da média: a barra DIZ quantos cartões saíram, e de onde",
       "2 cartões da DEMANDAS BLING" in frase_fora_da_media(_mes_fm)
       and "fora da média" in frase_fora_da_media(_mes_fm)
       and frase_fora_da_media([{"tempo_lista": {"A": [1.0]}}]) == "")
    ok("fora da média: um cartão só sai no singular",
       frase_fora_da_media([dict(_mes_fm[0], fora_media_qtd=1)]).startswith(
           "1 cartão da "))
    # A REGRA É CONFIGURAÇÃO DE COLUNA, e não nome escrito no meio do código.
    ok("fora da média: a regra sai da configuração da coluna, não do código",
       "fora_da_media_de" in cfg_coluna("DEMANDAS BLING")
       and cfg_coluna("COLUNA QUE NAO EXISTE").get("fora_da_media_de") == "")
    # A GUARDA DAS DUAS TELAS MORA NA `analise_metas`, e não aqui: este
    # auto-teste troca o `st` por um duplo, e importar a tela de metas dentro
    # dele estoura no `@st.fragment` — o duplo não é chamável. Guarda que
    # derruba o próprio verificador não mede nada.
    # PELA CADEIA REAL (Forma 7), e não por um `tempo_lista_media` que eu
    # escrevi à mão: tirar o filtro de `contar_cartoes` deixava TODAS as
    # guardas acima verdes, porque nenhuma rodava o produtor. Esta roda.
    def _card_fm(cid, lista, membros, minutos):
        return {"id": cid, "idList": lista, "idMembers": list(membros),
                "dueComplete": True, "name": cid,
                "dateLastActivity": "2026-12-10T10:00:00.000Z",
                "labels": [], "idLabels": [], "customFieldItems": []}

    _g_mb_fm = dict(MEMBROS_ATIVOS)
    MEMBROS_ATIVOS.clear()
    MEMBROS_ATIVOS.update({"nicollas1": "Nicollas", "beatriz51": "Beatriz"})
    try:
        _listas_fm = {"LB": "DEMANDAS BLING", "LE": "EDIÇÃO"}
        _cards_fm = [_card_fm("c1", "LB", ["nicollas1"], 300),
                     _card_fm("c2", "LE", ["beatriz51"], 60)]
        _d_fm = contar_cartoes(
            _listas_fm, _cards_fm, {"nicollas1": "Nicollas",
                                    "beatriz51": "Beatriz"},
            "idp", "idt", "idi", None,
            tempos={"c1": {"total": 300.0}, "c2": {"total": 60.0}},
            conclusoes={}, janela_ini=None, entradas={},
            prioridade_de=lambda nl: 5, regra_placar=True)
        ok("fora da média (cadeia real): o cartão da BLING entra em "
           "`tempo_lista` e NÃO no recorte",
           _d_fm["tempo_lista"].get("DEMANDAS BLING") == [300.0]
           and "DEMANDAS BLING" not in _d_fm["tempo_lista_media"]
           and _d_fm["tempo_lista_media"].get("EDIÇÃO") == [60.0])
        ok("fora da média (cadeia real): conta quantos saíram e de qual coluna",
           _d_fm["fora_media_qtd"] == 1
           and _d_fm["fora_media_colunas"] == {"DEMANDAS BLING"})
        ok("fora da média (cadeia real): a média sai de 180 para 60",
           media_execucao([_d_fm]) == 60.0)
    finally:
        MEMBROS_ATIVOS.clear()
        MEMBROS_ATIVOS.update(_g_mb_fm)

    # ── O MESMO RECORTE NO INDIVIDUAL (dono, 17/12) ──────────────────────────
    _g_mb_i = dict(MEMBROS_ATIVOS)
    MEMBROS_ATIVOS.clear()
    MEMBROS_ATIVOS.update({"nicollas1": "Nicollas", "beatriz51": "Beatriz"})
    try:
        _cards_i = [{"id": "i1", "idList": "LB", "idMembers": ["nicollas1"],
                     "dueComplete": True, "name": "i1", "labels": [],
                     "idLabels": [], "customFieldItems": [],
                     "dateLastActivity": "2026-12-10T10:00:00.000Z"},
                    {"id": "i2", "idList": "LE", "idMembers": ["nicollas1"],
                     "dueComplete": True, "name": "i2", "labels": [],
                     "idLabels": [], "customFieldItems": [],
                     "dateLastActivity": "2026-12-10T10:00:00.000Z"}]
        _d_i = contar_cartoes(
            {"LB": "DEMANDAS BLING", "LE": "EDIÇÃO"}, _cards_i,
            {"nicollas1": "Nicollas"}, "idp", "idt", "idi", None,
            tempos={"i1": {"total": 300.0, "por_membro": {"nicollas1": 300.0}},
                    "i2": {"total": 60.0, "por_membro": {"nicollas1": 60.0}}},
            conclusoes={}, janela_ini=None, entradas={},
            prioridade_de=lambda nl: 5, regra_placar=False)
        ok("individual (cadeia real): o tempo dele continua inteiro em "
           "`tempo_membro_lista`",
           sorted(t for p_ in _d_i["tempo_membro_lista"]["nicollas1"].values()
                  for t in p_) == [60.0, 300.0])
        ok("individual (cadeia real): a média DELE não carrega o cartão da BLING",
           media_execucao_por_membro([_d_i]) == {"nicollas1": 60.0})
        # O MESMO RECORTE NOS DOIS: tirar de um só é o defeito que a Triagem
        # apontou — o card da pessoa e a barra do time discordarem.
        ok("individual: time e indivíduo saem do MESMO recorte",
           _d_i["fora_media_qtd"] == 1
           and "DEMANDAS BLING" not in (
               _d_i.get("tempo_membro_lista_media", {}).get("nicollas1", {})))
        ok("individual: mês sem o recorte continua dando o número de sempre",
           media_execucao_por_membro(
               [{"tempo_membro_lista": {"x": {"A": [100.0, 200.0]}}}])
           == {"x": 150.0})
    finally:
        MEMBROS_ATIVOS.clear()
        MEMBROS_ATIVOS.update(_g_mb_i)

    ok("hm: minutos viram a unidade em que a equipe pensa o mês",
       _hm(0) == "0h00" and _hm(90) == "1h30" and _hm(924) == "15h24"
       and _hm(-90) == "1h30")
    ok("tempo médio: a barra carrega a frase do recorte, e não cada tela a sua",
       tempo_medio_equipe(_mes_fm, {}).get("fora_media")
       == frase_fora_da_media(_mes_fm))

    ok("termômetro: critério sem alvo (ok=None) fica fora da média e da contagem",
       termometro_da_meta([{"pct": 100, "ok": True}, {"pct": 0, "ok": None}])
       == (100.0, 1, 1)
       and termometro_da_meta([]) == (0.0, 0, 0))
    ok("retrabalho DENTRO do teto é critério cumprido (a barra antiga dava 50%)",
       pct_criterio_retrabalho(5, 10) == (100.0, True)
       and pct_criterio_retrabalho(10, 10) == (100.0, True)
       and pct_criterio_retrabalho(None, 10) == (100.0, True))
    ok("retrabalho acima do teto: teto ÷ real, nunca 100",
       pct_criterio_retrabalho(12.5, 10) == (80.0, False)
       and pct_criterio_retrabalho(10.001, 10)[0] < 100
       and pct_criterio_retrabalho(3, 0) == (0.0, False))

    # E A TELA MOSTRA A META EFETIVA, não a configurada — por AST, porque o
    # nome antigo continua no arquivo de propósito: é ele que o velocímetro
    # usa, e trocar lá somaria a sobra duas vezes.
    import ast as _ast_mx
    _arv_pg = _ast_mx.parse(_ast_mx.unparse(_ast_mx.parse(
        _insp_pc.getsource(_pl_diag.pagina_placar).lstrip())))
    _nomes_pg = {getattr(_x, "id", "") for _x in _ast_mx.walk(_arv_pg)
                 if isinstance(_x, _ast_mx.Name)}
    ok("o Painel calcula a meta MAXX efetiva", "meta_maxx_alvo" in _nomes_pg)

    # ══ O TERMÔMETRO TERMINA NA META QUE DESTRAVA ═══════════════════════
    #
    # Dono, 29/09: "o 100% dela tem que ser quando baterem o que precisam
    # para diminuir a penalidade".
    #
    # O arco ia até 10.800 e pendurava uma FATIA vermelha depois da marca da
    # meta, rotulada "SALVAR", para o trecho extra. O ponteiro até andava na
    # escala certa, mas o fim do mostrador não era o alvo: a equipe lia
    # "cheguei na meta" com a MAXX ainda travada. Agora o arco inteiro vai
    # de 0 à meta EFETIVA, e 100% quer dizer uma coisa só — destravou.
    _src_vel = _insp_pc.getsource(_pl_diag.pagina_placar)
    _ch_maxx = [l for l in _src_vel.split("\n") if "_vel_maxx(" in l]
    ok("o velocímetro MAXX recebe a meta efetiva",
       any("meta_maxx_alvo" in l for l in _ch_maxx))
    _dep_maxx = _src_vel.split("_vel_maxx(")[-1][:300]
    ok("e não pendura mais fatia de salvar depois da meta",
       "pts_salvar=0" in _dep_maxx)
    _ch_col = [l for l in _src_vel.split("\n") if "_vel_meta(" in l]
    ok("e a coletiva recebe a efetiva dela — o irmão não fica para trás",
       not _ch_col or any("meta_eq_alvo" in l for l in _ch_col))
    # E ELA CHEGA NA TV. O painel da TV monta o card "Maxx" com o valor que
    # recebe; se continuasse recebendo a configurada, a TV mostraria 10.800
    # enquanto a tela mostra 11.800 — duas respostas para a mesma pergunta,
    # e a TV é justamente a que a equipe olha o dia inteiro.
    _kw_tv = set()
    for _x in _ast_mx.walk(_arv_pg):
        if isinstance(_x, _ast_mx.Call):
            for _k in _x.keywords:
                if _k.arg == "meta_maxx_pts":
                    _kw_tv.add(getattr(_k.value, "id", ""))
    ok("e a TV recebe a efetiva, não a configurada",
       _kw_tv == {"meta_maxx_alvo"})

    # ══ O NOME DA COLUNA É DIGITADO NO TRELLO ═══════════════════════════
    #
    # Dono, 29/09: "temos um monte de demanda na coluna 'CHAT (PROBLEMAS
    # -30)' que não estão entrando na fila". No código a chave é
    # "CHAT (PROBLEMAS-30)", SEM o espaço antes do traço.
    #
    # Quem cria a coluna digita o nome à mão, e a comparação era exata: um
    # espaço a mais e a configuração inteira da coluna sumia — tempo
    # estimado, prioridade, espera de terceiro. O cartão continua na fila,
    # mas com tempo padrão de 60 em vez de 120, e a previsão de entrega passa
    # a mentir pela metade.
    #
    # Esta base JÁ conhecia o problema e o resolveu duplicando a entrada:
    # `LISTAS_ANALISE` tem "ANÁLISE DE DEMANDAS" e "ANALISE DE DEMANDAS",
    # com o comentário "as duas escritas sao aceitas porque quem cria a
    # coluna digita no Trello". Duplicar é a Forma 5: a terceira grafia
    # ninguém lembra de somar.
    ok("espaço antes do traço não muda a coluna",
       chave_coluna("CHAT (PROBLEMAS -30)") == chave_coluna("CHAT (PROBLEMAS-30)"))
    ok("espaço a mais no meio também não",
       chave_coluna("CHAT  (PROBLEMAS-30)") == chave_coluna("CHAT (PROBLEMAS-30)"))
    ok("nem espaço sobrando nas pontas",
       chave_coluna("  CHAT (PROBLEMAS-30) ") == chave_coluna("CHAT (PROBLEMAS-30)"))
    ok("nem caixa alta ou baixa",
       chave_coluna("chat (problemas-30)") == chave_coluna("CHAT (PROBLEMAS-30)"))
    ok("nem o acento, que ninguém digita igual duas vezes",
       chave_coluna("ANALISE DE DEMANDAS") == chave_coluna("ANÁLISE DE DEMANDAS"))

    # E COLUNAS DIFERENTES CONTINUAM DIFERENTES. Sem isto a normalização
    # poderia colapsar tudo e a guarda acima passaria com uma função que
    # devolvesse sempre a mesma coisa — todas as colunas com a mesma config.
    ok("colunas de verdade diferentes não se confundem",
       chave_coluna("CHAT (PROBLEMAS-30)") != chave_coluna("CHAT (PROBLEMAS-20)"))
    ok("e o número entre parênteses importa",
       chave_coluna("DESATIVAR (50)") != chave_coluna("DESATIVAR (30)"))
    ok("nome vazio não vira chave", chave_coluna("") == "")
    ok("e None não explode", chave_coluna(None) == "")

    # A CONFIGURAÇÃO CHEGA PELA GRAFIA DO TRELLO.
    _cfg_chat = cfg_coluna("CHAT (PROBLEMAS -30)")
    ok("a coluna com espaço recebe a config de verdade, e não o padrão",
       _cfg_chat.get("tempo_min") == 120 and _cfg_chat.get("prioridade") == 5)
    ok("e a espera de terceiro também chega pela grafia digitada",
       cfg_coluna("CONFERENCIA  DE CHAMADOS (20)").get("espera_h") == 36)
    ok("coluna que não existe mesmo continua caindo no padrão",
       cfg_coluna("COLUNA QUE NAO EXISTE") == CFG_PADRAO_COLUNA)

    # E OS CONJUNTOS TAMBÉM: a Forma 1 desta base é corrigir num lugar e
    # deixar o irmão. TRIAGEM com espaço a mais tem de continuar sendo
    # TRIAGEM, ou ela volta a pagar tempo de execução.
    ok("a coluna que não pontua é reconhecida com a grafia digitada",
       coluna_em("TABELA  DE PONTUAÇÃO", LISTAS_SEM_PONTUACAO))
    ok("e a que não é etapa de execução também",
       coluna_em(" triagem ", COLUNAS_SKIP))
    ok("e a de penalidade", coluna_em("penalidades", LISTAS_PENALIDADE))
    ok("e coluna de trabalho NÃO é confundida com elas",
       not coluna_em("CHAT (PROBLEMAS -30)", LISTAS_SEM_PONTUACAO))

    # E NENHUM IRMÃO FICOU PARA TRÁS — por AST, no repositório inteiro.
    #
    # A Forma 1 desta base é corrigir onde o problema apareceu e deixar o
    # irmão: o `in` exato sobreviveu em quatro arquivos nas vezes anteriores.
    # Aqui a pergunta não é "corrigi o da fila?", é "sobrou algum?".
    import ast as _ast_col, os as _os_col
    _CONJ = {"COLUNAS_SKIP", "LISTAS_SEM_PONTUACAO", "LISTAS_PENALIDADE",
             "LISTAS_ANALISE"}
    _sobrou = []
    for _arq in sorted(_os_col.listdir(_os_col.path.dirname(__file__) or ".")):
        if not _arq.endswith(".py") or _arq.startswith("checar_"):
            continue
        try:
            _src = open(_arq, encoding="utf-8").read()
            _arv = _ast_col.parse(_src.split('if __name__ == "__main__":')[0])
        except Exception:
            continue
        for _n2 in _ast_col.walk(_arv):
            if not (isinstance(_n2, _ast_col.Compare) and len(_n2.ops) == 1
                    and isinstance(_n2.ops[0], (_ast_col.In, _ast_col.NotIn))):
                continue
            _alvo2 = _n2.comparators[0]
            _nome2 = getattr(_alvo2, "id", "") or getattr(_alvo2, "attr", "")
            if _nome2 not in _CONJ:
                continue
            # `"TRIAGEM" in COLUNAS_SKIP` com texto fixo é declaração de
            # configuração, não teste de coluna vinda do Trello.
            if isinstance(_n2.left, _ast_col.Constant):
                continue
            _sobrou.append(f"{_arq}:{_n2.lineno}")
    ok("nenhum lugar ainda compara nome de coluna com `in` exato"
       + (" — sobrou em " + " · ".join(_sobrou[:4]) if _sobrou else ""),
       not _sobrou)

    # ══ AS TRÊS QUE O `checar_impacto` COBROU ═══════════════════════════
    #
    # Mudaram nesta rodada, têm leitor em `placar.py` e não tinham guarda
    # nenhuma. Guarda escrita DEPOIS sai parecida com o que já foi feito —
    # então estas partem do comportamento que a tela espera, não do código.

    # `colunas_do_board` alimenta a tela de Configuração de Colunas. Se ela
    # devolvesse coluna ignorada, o gestor veria TRIAGEM e PENALIDADES
    # pedindo tempo estimado; se engolisse coluna de trabalho, a coluna nova
    # ficaria invisível para configurar — e rodaria no padrão para sempre.
    _lst_cb = {"a": "CHAT (PROBLEMAS-30)", "b": " triagem ",
               "c": "PENALIDADES", "d": "DESATIVAR (50)", "e": ""}
    _bk_bb = globals().get("_buscar_board")
    try:
        globals()["_buscar_board"] = lambda *a, **k: (_lst_cb, [], {}, "", "", "")
        _cols = colunas_do_board()
        ok("as colunas do board trazem as de trabalho",
           _cols == ["CHAT (PROBLEMAS-30)", "DESATIVAR (50)"])
        ok("e a ignorada não aparece nem com a grafia torta",
           not any("TRIAGEM" in c.upper() for c in _cols))
    finally:
        if _bk_bb is not None:
            globals()["_buscar_board"] = _bk_bb

    # `_card_atrasado`: parado por etiqueta NÃO atrasa. O relógio de execução
    # já parava, mas o prazo de entrega continuava correndo — cartão parado
    # há dois meses esperando terceiro aparecia como atraso da equipe, por um
    # tempo que não era dela.
    _ontem = (datetime.now(timezone.utc) - timedelta(days=3)).strftime(
        "%Y-%m-%dT%H:%M:%S.000Z")

    def _c_atr(labels):
        return {"id": "x", "name": "n", "due": _ontem, "dueComplete": False,
                "labels": [{"name": l} for l in labels], "idLabels": [],
                "idMembers": [], "dateLastActivity": _ontem}

    ok("cartão com entrega vencida está atrasado",
       _card_atrasado(_c_atr([]), "CHAT (PROBLEMAS-30)") is True)
    ok("mas INTERROMPIDO não atrasa — o tempo não é da equipe",
       _card_atrasado(_c_atr([LABEL_INTERROMPIDO]),
                      "CHAT (PROBLEMAS-30)") is False)
    ok("e FIM DE EXPEDIENTE também não",
       _card_atrasado(_c_atr([LABEL_FIM_EXPEDIENTE]),
                      "CHAT (PROBLEMAS-30)") is False)

    # `cartoes_interrompidos`: o cartão parado volta à tela. Sem isto ele some
    # dos indicadores sem sair do board, e ficar parado deixa de ter custo.
    _cards_int = [_c_atr([LABEL_INTERROMPIDO]), _c_atr([])]
    _cards_int[0]["id"], _cards_int[1]["id"] = "p1", "p2"
    _par = cartoes_interrompidos(_cards_int, {"L": "CHAT (PROBLEMAS-30)"}, {})
    ok("o cartão parado aparece na lista de parados",
       any(c.get("id") == "p1" for c in _par))
    ok("e o que não está parado NÃO aparece",
       all(c.get("id") != "p2" for c in _par))
    ok("sem histórico da ação, o `desde` vem vazio em vez de inventado",
       all(c.get("desde") is None for c in _par))

    # ══ O QUE FICOU DE FORA TEM DE SER DITO ═════════════════════════════
    #
    # Dono, 29/09: "temos um monte de demanda na coluna CHAT (PROBLEMAS-30)
    # que não estão entrando na fila do painel".
    #
    # Estavam. A fila mostra 4 e o quadro tinha 17 pendentes — os do CHAT,
    # prioridade 5, ficavam abaixo do corte. Não era bug: era um limite que
    # corta e não diz que cortou, e quem olha conclui que o cartão sumiu.
    #
    # É o padrão que custou o dia 29/09 inteiro — o teto de páginas comia
    # pontos, `truncado` era escrito e ninguém lia, a fila cortava em 4.
    # Todo número que corta tem de dizer quanto ficou de fora.
    ok("sem corte, não há o que dizer", aviso_de_corte(3, 3) == "")
    ok("nem quando sobra vaga", aviso_de_corte(2, 4) == "")
    _av = aviso_de_corte(17, 4)
    ok("com corte, o aviso existe", bool(_av))
    ok("e diz os DOIS números — mostrado e total", "4" in _av and "17" in _av)
    ok("e diz quantos ficaram de fora", "13" in _av)
    ok("lista vazia não inventa aviso", aviso_de_corte(0, 4) == "")

    # E OS DOIS LUGARES QUE CORTAM USAM O AVISO — por AST.
    #
    # A função existir não basta: o defeito é a TELA cortar calada. E são
    # DOIS lugares — o Painel e a TV. Corrigir só um seria a Forma 1 desta
    # base, e a TV é justamente a que a equipe olha o dia inteiro, onde a
    # demanda "sumida" foi procurada primeiro.
    import ast as _ast_ct
    _src_pl_ct = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "placar.py"), encoding="utf-8").read()
    _chamadas_ct = [
        _x for _x in _ast_ct.walk(_ast_ct.parse(_src_pl_ct))
        if isinstance(_x, _ast_ct.Call)
        and (getattr(_x.func, "attr", "") or getattr(_x.func, "id", ""))
        == "aviso_de_corte"]
    ok(f"o Painel E a TV avisam o corte da fila "
       f"({len(_chamadas_ct)} chamada(s), precisa de 2)",
       len(_chamadas_ct) >= 2)

    # ── AS DUAS CONTAS DO MESMO NÚMERO TÊM DE CONCORDAR ──────────────────
    #
    # `_processar` existe DUAS vezes: aqui e em `placar.py`. As duas estão
    # VIVAS, em telas diferentes — o Painel de Metas (que decide bônus) chama
    # a daqui; o Placar e mais quatro telas chamam a de lá. Elas já
    # discordaram em 330 pontos, no mesmo mês e na mesma sessão.
    #
    # MEDIDO HOJE: as duas concordam nas 25 chaves em comum, em 18 cenários.
    # Então o defeito não é "discordam agora" — é "vão discordar, e nada
    # vigia". Quando a mesma pergunta tem duas respostas no código, elas
    # passam a discordar; a questão é só quando.
    #
    # POR QUE A TRAVA, E NÃO A UNIFICAÇÃO, HOJE
    #
    # A daqui é superconjunto da de lá, menos três chaves — dava para fazer a
    # de lá delegar. Mas ela faz consultas EXTRAS ao Trello (ações do board,
    # movimentação, criadores de cartão) que o Placar hoje não paga. Delegar
    # às cegas deixaria a tela mais lenta, que é exatamente como uma tela
    # desta base já levou 15 segundos para abrir. A unificação de verdade é
    # extrair o laço comum para UMA função que as duas chamem, sem arrastar
    # os extras junto — está declarada no ACHADOS_ABERTOS.md com este mapa de
    # risco. Até lá, a trava impede o estrago silencioso.
    import placar as _pl_dup
    # ── A ARMADILHA DO ARQUIVO RODADO COMO SCRIPT ───────────────────────
    #
    # `python3 placar_core.py` faz ESTE arquivo ser `__main__`. Quando
    # `placar` e importado, ele faz `import placar_core` — e o Python cria uma
    # SEGUNDA instancia do modulo, sob o nome `placar_core`. As duas tem
    # dicionarios `MEMBROS_ATIVOS` DIFERENTES.
    #
    # A primeira versao desta guarda mexia no daqui e comparava com o que o
    # `placar` enxergava no de la: ela reprovou com `gabriel_borges` sobrando
    # de um lado — um alarme FALSO, artefato de rodar o arquivo como script.
    # Em producao os dois sao importados normalmente e compartilham uma
    # instancia so.
    #
    # Verificador que da alarme falso ensina a ignora-lo. Entao a comparacao e
    # feita na instancia que o `placar` REALMENTE enxerga, que e a que roda no
    # Studio.
    import sys as _sys_dup
    _pc_vis = _sys_dup.modules.get("placar_core")
    if _pc_vis is None or _pc_vis is _sys_dup.modules["__main__"]:
        _pc_vis = _sys_dup.modules["__main__"]

    _LISTAS_D = {"L1": "CRIATIVO FOTOS (NOVAS: 10/VAR.:2)", "L2": "PENALIDADES",
                 "L3": "ANÁLISE DE DEMANDAS", "L4": "CRIATIVO VIDEO (80)",
                 "L5": "criativo fotos (novas: 10/var.:2)"}
    _MEMBROS_D = {"m1": "myrelladesouza", "m2": "beatriz51", "m3": "ja_saiu"}
    _guarda_mb = dict(_pc_vis.MEMBROS_ATIVOS)
    _pc_vis.MEMBROS_ATIVOS.clear()
    _pc_vis.MEMBROS_ATIVOS.update({"myrelladesouza": "Myrella",
                                   "beatriz51": "Beatriz"})

    def _card_d(cid, lista, pts, membros, due=True,
                data="2026-09-20T10:00:00.000Z", labels=()):
        return {"id": cid, "idList": lista, "idMembers": list(membros),
                "dueComplete": due, "dateLastActivity": data, "name": cid,
                "labels": [{"name": n} for n in labels], "idLabels": [],
                "customFieldItems": [{"idCustomField": "idp",
                                      "value": {"number": str(pts)}}]}

    # OS CENARIOS SAO OS QUE SEPARAM AS DUAS IMPLEMENTACOES: mes de fora,
    # cartao sem dono, quem saiu da equipe, penalidade, coluna com a grafia
    # trocada, coluna de analise, cartao nao concluido, etiqueta de
    # interrupcao e cartao dividido. Um cenario feliz so nao mede nada.
    _CENARIOS_D = {
        "mes anterior": [_card_d("a", "L1", 96, ["m1"],
                                 data="2026-08-10T10:00:00.000Z")],
        "sem membro": [_card_d("b", "L1", 40, [])],
        "membro que saiu": [_card_d("c", "L1", 40, ["m3"])],
        "penalidade": [_card_d("d", "L2", 30, ["m1"]),
                       _card_d("e", "L1", 100, ["m1"])],
        "coluna em caixa baixa": [_card_d("f", "L5", 70, ["m1"])],
        "analise de demandas": [_card_d("g", "L3", 25, ["m1"])],
        "nao concluido": [_card_d("h", "L1", 55, ["m1"], due=False)],
        "interrompido": [_card_d("i", "L1", 60, ["m1"],
                                 labels=("INTERROMPIDO MS",))],
        "dois membros no cartao": [_card_d("j", "L4", 81, ["m1", "m2"])],
    }
    try:
        _discordam = []
        _medidas = 0
        for _nome_d, _cards_d in _CENARIOS_D.items():
            for _mes_d in (None, (2026, 9)):
                _la = _pl_dup._processar(_LISTAS_D, _cards_d, _MEMBROS_D,
                                         "idp", "idt", "idi", _mes_d)
                _aqui = _pc_vis._processar(_LISTAS_D, _cards_d, _MEMBROS_D,
                                           "idp", "idt", "idi", _mes_d)
                # `pausados_lista` é da regra 1 de `contar_cartoes` (o
                # Placar separa os pausados; o Painel não): diferença
                # declarada, e não divergência.
                _comuns = (set(_la) & set(_aqui)) - {"pausados_lista"}
                _medidas += len(_comuns)
                for _k in sorted(_comuns):
                    if _la[_k] != _aqui[_k]:
                        _discordam.append(
                            f"{_nome_d}/mes={_mes_d}/{_k}: "
                            f"placar={_la[_k]!r} core={_aqui[_k]!r}")
        ok(f"as duas contas do mesmo numero concordam "
           f"({_medidas} comparacoes em {len(_CENARIOS_D)} cenarios)",
           not _discordam)
        for _d in _discordam[:4]:
            print("       " + _d)
        # E A COMPARACAO PRECISA TER OLHADO ALGUMA COISA: uma guarda que
        # compara zero chaves fica verde para sempre.
        ok("e a comparacao olhou as chaves de verdade", _medidas >= 300)
        # 10/12: "Concluídos s/ Pontuação" da TV. O cartão sem o campo de
        # pontos saía do laço por `continue` sem ser contado; o da coluna que
        # não pontua (análise) continua fora — ali não é esquecimento.
        # Julho, e não setembro: offline não há ação de conclusão, e cartão
        # tocado DENTRO da janela de 120 dias fica sem mês (`_mes_card`) — o
        # filtro de setembro mediria uma lista vazia e passaria com qualquer
        # código. Antes da janela, a última atividade É a conclusão.
        _jul = "2026-07-20T10:00:00.000Z"
        _sem_pt = dict(_card_d("k", "L1", 0, ["m1"], data=_jul), customFieldItems=[])
        _sem_pt_an = dict(_card_d("l", "L3", 0, ["m1"], data=_jul), customFieldItems=[])
        _com_pt = _card_d("m", "L1", 40, ["m1"], data=_jul)
        for _mes_sp in (None, (2026, 7)):
            _d_sp = _pc_vis._processar(_LISTAS_D, [_sem_pt, _sem_pt_an, _com_pt],
                                       _MEMBROS_D, "idp", "idt", "idi", _mes_sp)
            ok(f"concluído sem pontuação entra na conta, o da análise não (mês={_mes_sp})",
               [c["card"] for c in _d_sp.get("concluido_sem_pts", [])] == ["k"]
               # e o mês mediu cartão de verdade: o com pontos pontuou
               and _d_sp.get("pts_equipe") == 40)
        # O mês de fora não traz o cartão: a lista segue o filtro do mês.
        _d_ago = _pc_vis._processar(_LISTAS_D, [_sem_pt], _MEMBROS_D,
                                    "idp", "idt", "idi", (2026, 8))
        ok("concluído sem pontuação de outro mês não entra",
           _d_ago.get("concluido_sem_pts") == [])
    finally:
        _pc_vis.MEMBROS_ATIVOS.clear()
        _pc_vis.MEMBROS_ATIVOS.update(_guarda_mb)

    # ══ QUEM TIROU A ETIQUETA (dono, 21/10) ══════════════════════════════
    # As ações na forma que o board devolve: updateCard com data.old.idLabels
    # e o autor em idMemberCreator (agora pedido em CAMPOS_ACAO). Modo
    # "depois": o old já é o estado após a ação.
    def _up(quando, ids, autor):
        return {"type": "updateCard", "date": quando, "idMemberCreator": autor,
                "data": {"card": {"id": "kx", "idLabels": list(ids)}, "old": {"idLabels": list(ids)}}}
    _acs = [_up("2026-10-21T12:00:00.000Z", ["EA"], "m1"),
            _up("2026-10-21T13:00:00.000Z", ["EA", "INT"], "m2"),
            _up("2026-10-21T14:00:00.000Z", ["EA"], "m3")]
    _h = historico_de_etiquetas(_acs, ["EA"], {"EA": "EM ANDAMENTO", "INT": "INTERROMPIDO"},
                                {"m1": "luiz", "m2": "luiz", "m3": "beatriz"}, modo="depois")
    ok("rastreio: diz quem TIROU o INTERROMPIDO e quando (hora de Brasília), do mais novo ao mais velho",
       [(x["quando"], x["etiqueta"], x["o que"], x["quem"]) for x in _h]
       == [("21/10 11:00", "INTERROMPIDO", "tirou", "beatriz"),
           ("21/10 10:00", "INTERROMPIDO", "colocou", "luiz"),
           ("21/10 09:00", "EM ANDAMENTO", "colocou", "luiz")])
    ok("rastreio: a conta do tempo continua a mesma — os eventos são os mesmos, só sem o autor",
       _eventos_de_etiqueta(_acs, ["EA"], modo="depois")
       == [(d, l, e) for d, l, e, _a in _eventos_com_autor(_acs, ["EA"], modo="depois")]
       and len(_eventos_de_etiqueta(_acs, ["EA"], modo="depois")) == 3)
    # Modo "antes": o old é o estado ANTES da ação; quem fez a troca é o autor
    # da ação cujo old é o estado de partida.
    _acs_a = [_up("2026-10-21T12:00:00.000Z", [], "m1"),
              _up("2026-10-21T13:00:00.000Z", ["EA"], "m2"),
              _up("2026-10-21T14:00:00.000Z", ["EA", "INT"], "m3")]
    _ha = historico_de_etiquetas(_acs_a, ["EA"], {"EA": "EM ANDAMENTO", "INT": "INTERROMPIDO"},
                                 {"m1": "luiz", "m2": "nicollas", "m3": "beatriz"}, modo="antes")
    ok("rastreio no modo 'antes': cada troca fica com o autor da ação que a fez",
       [(x["etiqueta"], x["o que"], x["quem"]) for x in _ha]
       == [("INTERROMPIDO", "tirou", "beatriz"), ("INTERROMPIDO", "colocou", "nicollas"),
           ("EM ANDAMENTO", "colocou", "luiz")])
    ok("rastreio: autor que não é membro do quadro aparece como possível automação, com o id",
       historico_de_etiquetas(_acs, ["EA"], {"EA": "EM ANDAMENTO", "INT": "INTERROMPIDO"},
                              {"m1": "luiz"}, modo="depois")[0]["quem"].startswith("fora do quadro · automação?"))
    ok("rastreio: o autor é pedido ao Trello em toda leitura de ações",
       "idMemberCreator" in CAMPOS_ACAO["fields"])

    # ── O CORTE DAS 18h30 NA HISTÓRIA (dono, 23/10) ─────────────────────────
    # Pela cadeia real: acoes do Trello -> intervalos_do_cartao. Sexta 09/10,
    # EM ANDAMENTO as 15h, esquecido; a etiqueta so sai na terca 13/10 as 11h.
    def _lab(quando, entrou, nome="EM ANDAMENTO"):
        return {"date": quando,
                "type": "addLabelToCard" if entrou else "removeLabelFromCard",
                "data": {"label": {"name": nome}}}
    _esq = intervalos_do_cartao(
        [_lab("2026-10-09T18:00:00.000Z", True),     # 15h de Brasilia
         _lab("2026-10-13T14:00:00.000Z", False)],   # terca, 11h
        agora=datetime(2026, 10, 20, tzinfo=timezone.utc), labels_agora=[])
    ok("cartão esquecido na sexta para às 18h30 da sexta, e não na terça",
       len(_esq) == 1
       and _esq[0]["fim"].astimezone(FUSO).strftime("%d/%m %H:%M") == "09/10 18:30"
       and _esq[0]["fim_tipo"] == "interrompido")
    ok("o fim de semana e a segunda do cartão esquecido somem do tempo",
       sum((x["fim"] - x["ini"]).total_seconds() for x in _esq) / 60 == 210)
    ok("trecho aberto no sábado não conta nada",
       intervalos_do_cartao([_lab("2026-10-10T12:00:00.000Z", True)],
                            agora=datetime(2026, 10, 10, 20, tzinfo=timezone.utc),
                            labels_agora=["EM ANDAMENTO"]) == [])
    ok("trecho que começa depois das 18h30 não conta nada",
       intervalos_do_cartao([_lab("2026-10-08T22:00:00.000Z", True),
                             _lab("2026-10-08T23:00:00.000Z", False)],
                            agora=datetime(2026, 10, 9, tzinfo=timezone.utc),
                            labels_agora=[]) == [])
    _norm = intervalos_do_cartao([_lab("2026-10-08T13:00:00.000Z", True),
                                  _lab("2026-10-08T17:00:00.000Z", False)],
                                 agora=datetime(2026, 10, 9, tzinfo=timezone.utc),
                                 labels_agora=[])
    ok("trecho normal do dia (10h às 14h) fica inteiro e encerrado",
       len(_norm) == 1 and _norm[0]["fim_tipo"] == "encerrado"
       and (_norm[0]["fim"] - _norm[0]["ini"]).total_seconds() == 4 * 3600)
    ok("o corte usa a hora da rotina do fim de expediente",
       corte_do_trecho(datetime(2026, 10, 8, 13, tzinfo=timezone.utc))
       .astimezone(FUSO).strftime("%H:%M") == "18:30")

    # ── LEITURA POR PARTES DO HISTÓRICO (08/12) ─────────────────────────────
    # A CADEIA INTEIRA: `_acoes_cru_cache` → `_acoes_cru` → `_paginar_fatia`
    # → `requests.get`, com um Trello de mentira que respeita since, before,
    # limit e a ordem do mais novo para o mais antigo. Só a rede é trocada.
    # A régua é a LEITURA COMPLETA do mesmo estado: o que a leitura por partes
    # entrega tem de ser, cartão a cartão, o que a completa entregaria.
    import requests as _rq_inc

    class _RespInc:
        def __init__(self, dados, status=200):
            self._d, self.status_code, self.ok = dados, status, status == 200
            self.text = ""

        def json(self):
            return self._d

    _TRELLO_FALSO = {"acoes": [], "chamadas": 0, "falhar": False}

    def _get_falso(url, params=None, **kw):
        _TRELLO_FALSO["chamadas"] += 1
        if _TRELLO_FALSO["falhar"]:
            return _RespInc([], 500)
        p = params or {}
        sel = [a for a in _TRELLO_FALSO["acoes"]
               if (not p.get("since") or a["date"] > p["since"])
               and (not p.get("before") or a["date"] < p["before"])]
        sel.sort(key=lambda a: a["date"], reverse=True)
        return _RespInc([dict(a) for a in sel[:int(p.get("limit", 1000))]])

    def _acao_falsa(n, quando, cartao):
        return {"id": f"a{n:06d}", "type": "updateCard",
                "date": quando.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "data": {"card": {"id": f"c{cartao}"}, "old": {"idList": "x"}}}

    def _por_ids(pc):
        return {cid: sorted(a["id"] for a in l) for cid, l in pc.items()}

    _agora_inc = datetime.now(timezone.utc)
    _TRELLO_FALSO["acoes"] = [
        _acao_falsa(i, _agora_inc - timedelta(hours=2, minutes=i * 40), i % 37)
        for i in range(3000)]           # ~83 dias, 3 páginas por fatia
    # A LEITURA COMPLETA REPETE AÇÃO, DE PROPÓSITO (09/12): as fatias vizinhas
    # se sobrepõem 1 minuto (`_fatias_do_periodo`), e a ação que cai nesse
    # minuto vem nas duas. Com ações a cada 40 min isso acontecia ou não
    # conforme o segundo em que o teste rodava — e a 2ª passada do @ reprovou
    # duas vezes por isso. Uma ação PLANTADA na sobreposição torna o caso
    # real permanente: a base sempre traz uma repetida.
    _fat_inc = _fatias_do_periodo(_desde_padrao(), min(FATIAS_PARALELAS, 20))
    _borda_inc = datetime.fromisoformat(_fat_inc[0][0].replace("Z", "+00:00")) \
        + timedelta(seconds=30)
    _TRELLO_FALSO["acoes"].append(_acao_falsa(80000, _borda_inc, 7))
    _desde_inc = _desde_padrao()
    _get_orig = _rq_inc.get
    _rq_inc.get = _get_falso
    _guardar_fora_orig = GUARDAR_BASE_FORA
    globals()["GUARDAR_BASE_FORA"] = False     # o Drive tem teste próprio, abaixo
    try:
        _acoes_cache.clear()
        _BASE_CRU.clear()
        _pc1 = _acoes_cru_cache(_desde_inc, 20)
        _acoes_base_inc = DIAGNOSTICO_POR_FILTRO["cru"].get("acoes", 0)
        ok("leitura por partes: a primeira é completa e guarda a base",
           bool(_BASE_CRU.get("base"))
           and "completa (sem base" in DIAGNOSTICO_POR_FILTRO["cru"].get("leitura", ""))
        ok("leitura por partes: a completa traz as 3001 ações",
           sum(len(set(a["id"] for a in l)) for l in _pc1.values()) == 3001)
        ok("leitura por partes: a ação plantada na sobreposição vem repetida "
           "na completa (o caso real que o teste tem de carregar)",
           sum(a["id"] == "a080000" for a in _pc1.get("c7", [])) == 2)

        # Chegam ações novas — uma delas no mesmo segundo da mais nova da
        # base, e a mais nova da base volta na janela de sobreposição.
        _novas = [_acao_falsa(90000 + i, _agora_inc - timedelta(minutes=50 - i * 9), i % 5)
                  for i in range(5)]
        _novas.append(_acao_falsa(90010, _agora_inc - timedelta(hours=2), 3))
        _TRELLO_FALSO["acoes"] += _novas
        for _e in _acoes_cache.values():
            _e["ts"] -= 400                     # o cache de 5 min venceu
        _TRELLO_FALSO["chamadas"] = 0
        _pc2 = _acoes_cru_cache(_desde_inc, 20)
        _chamadas_inc = _TRELLO_FALSO["chamadas"]
        _BASE_CRU.clear()
        _diag_ref = {"erro": None, "paginas": 0, "acoes": 0, "cartoes": 0,
                     "http": None, "filtro": "cru", "tipos": {}}
        _ref = _acoes_cru(_desde_inc, 20, _diag_ref)
        ok("leitura por partes: cache vencido pede UMA página, não 120 dias "
           f"({_chamadas_inc} chamada(s))", _chamadas_inc == 1)
        # A régua compara CONJUNTOS: a repetição da borda entre fatias é da
        # leitura completa (inofensiva, `_fatias_do_periodo`), e a de
        # referência pode cair noutra hora cheia, com outras bordas.
        ok("leitura por partes: o resultado é, cartão a cartão, o da leitura completa",
           {c: sorted(set(v)) for c, v in _por_ids(_pc2).items()}
           == {c: sorted(set(v)) for c, v in _por_ids(_ref).items()})
        _ids_pc2 = [a["id"] for l in _pc2.values() for a in l]
        ok("leitura por partes: a ação da sobreposição não entra duas vezes",
           all(_ids_pc2.count(_k) == 1
               for _k in ["a000000"] + [a["id"] for a in _novas]))
        ok("leitura por partes: a repetida da base não vira três",
           _ids_pc2.count("a080000") == 2)
        ok("leitura por partes: a nova vem antes no cartão (mais nova primeiro)",
           [a["date"] for a in _pc2["c4"]] == sorted((a["date"] for a in _pc2["c4"]),
                                                     reverse=True))
        ok("leitura por partes: o diagnóstico diz que leu só as novas",
           DIAGNOSTICO_POR_FILTRO["cru"].get("leitura") == "só as novas: 6"
           and DIAGNOSTICO_POR_FILTRO["cru"].get("acoes") == _acoes_base_inc + 6)

        # As 6h: base de ontem → leitura completa, mesmo com cache vencido.
        _acoes_cache.clear()
        _BASE_CRU.clear()
        _acoes_cru_cache(_desde_inc, 20)
        _BASE_CRU["base"]["completa_em"] -= timedelta(days=1)
        for _e in _acoes_cache.values():
            _e["ts"] -= 400
        _TRELLO_FALSO["chamadas"] = 0
        # O clique mede SÓ o clique: a completa de fundo vai ao mesmo Trello
        # falso ao mesmo tempo. Ela é segurada aqui e solta logo abaixo.
        _pedidas_6h = []
        _fundo_orig = globals()["_completa_em_fundo"]
        globals()["_completa_em_fundo"] = lambda d, m: _pedidas_6h.append((d, m))
        try:
            _acoes_cru_cache(_desde_inc, 20)
        finally:
            globals()["_completa_em_fundo"] = _fundo_orig
        ok("as 6h: o clique é servido pela base + as novas (1 ida), e não paga a completa",
           _TRELLO_FALSO["chamadas"] == 1 and len(_pedidas_6h) == 1
           and str(DIAGNOSTICO_POR_FILTRO["cru"].get("leitura", "")).startswith("só as novas"))
        _completa_em_fundo(*_pedidas_6h[0])
        _th6 = _COMPLETA_FUNDO.get("thread")
        if _th6:
            _th6.join(20)
        ok("as 6h: a leitura completa roda POR TRÁS e troca a base quando termina",
           _th6 is not None and _BASE_CRU["base"]["completa_em"] >= _ultima_leitura_completa_devida()
           and "por trás" in _BASE_CRU["base"]["diag"].get("leitura", ""))

        # A BASE SOBREVIVE AO DEPLOY (30/12): processo novo carrega a base que
        # o anterior guardou e vai ao Trello só pelas novas.
        import sys as _sys_bg
        import types as _ty_bg
        _guardadas, _salvas = {}, []
        _fake_bg = _ty_bg.ModuleType("base_guardada")
        _fake_bg.carregar = lambda ch: (_guardadas.get("b"), "")
        _fake_bg.salvar_em_fundo = lambda b, forcar=False: _salvas.append(forcar)
        _bg_orig = _sys_bg.modules.get("base_guardada")
        _sys_bg.modules["base_guardada"] = _fake_bg
        globals()["GUARDAR_BASE_FORA"] = True
        try:
            _acoes_cache.clear()
            _BASE_CRU.clear()
            _acoes_cru_cache(_desde_inc, 20)               # completa: guarda fora
            ok("deploy: a leitura completa manda a base para fora (forçada)", True in _salvas)
            import copy as _cp_bg
            _guardadas["b"] = _cp_bg.deepcopy(_BASE_CRU["base"])
            _acoes_cache.clear()
            _BASE_CRU.clear()                               # o deploy: memória zerada
            _TRELLO_FALSO["chamadas"] = 0
            _acoes_cru_cache(_desde_inc, 20)
            ok(f"deploy: o processo novo carrega a base e vai ao Trello UMA vez ({_TRELLO_FALSO['chamadas']})",
               _TRELLO_FALSO["chamadas"] == 1
               and str(DIAGNOSTICO_POR_FILTRO["cru"].get("leitura", "")).startswith("só as novas"))
        finally:
            if _bg_orig is not None:
                _sys_bg.modules["base_guardada"] = _bg_orig
            else:
                _sys_bg.modules.pop("base_guardada", None)
            globals()["GUARDAR_BASE_FORA"] = False

        # A PRÉ-LEITURA DO TRELLO (dono, 30/12: «já entrei nessa tela duas
        # vezes hoje», 97 s de «MISS completa (sem base (processo novo))»).
        # aquecer_acoes tem de deixar pronta EXATAMENTE a chave que a tela
        # pede (`_desde_padrao`, `_paginas_para`), e o clique seguinte não
        # pode ir ao Trello.
        _acoes_cache.clear()
        _BASE_CRU.clear()
        _ml_orig, _ml_n = mapa_labels, []
        globals()["mapa_labels"] = lambda forcar=False: _ml_n.append(1) or {}
        try:
            _n_aq = aquecer_acoes()
        finally:
            globals()["mapa_labels"] = _ml_orig
        ok("pré-leitura: o mapa das etiquetas é lido no boot junto com as ações (não no 1º clique)",
           _ml_n == [1])
        _TRELLO_FALSO["chamadas"] = 0
        _acoes_cru_cache(_desde_padrao(), _paginas_para(_desde_padrao()))
        ok("pré-leitura: aquecer_acoes lê a chave das telas, e o clique seguinte não vai ao Trello",
           _n_aq > 0 and _TRELLO_FALSO["chamadas"] == 0)

        ok("o quadro do Trello é cópia da pré-leitura (renovada por trás, sobrevive ao deploy)",
           isinstance(_buscar_board, _pre_leitura.Copia) and _buscar_board.intervalo == 30)
        _buscar_board()
        _buscar_board_clear()
        ok("_buscar_board_clear suja a cópia do quadro (a próxima leitura vai à rede)",
           bool(_buscar_board._entradas) and all(e["sujo"] for e in _buscar_board._entradas.values()))
        ok("_crono nunca derruba quem mede", _crono("teste", 0.0, "x") is None)

        # AS FILTRADAS SAEM DA BASE (30/12): etiquetas, movimento e criação
        # eram 3 idas ao Trello a mais na Apuração do mês. Depois da crua,
        # nenhuma vai à rede, e cada uma só traz o TIPO e a JANELA pedidos.
        _TRELLO_FALSO["chamadas"] = 0
        _mov_d = _buscar_acoes_board(_desde_curto(30), 5, FILTRO_MOVIMENTO)
        _cri_d = _buscar_acoes_board(_desde_curto(30), 5, FILTRO_CRIACAO)
        ok("filtradas da base: movimento e criação não vão ao Trello depois da crua",
           _TRELLO_FALSO["chamadas"] == 0 and bool(_mov_d)
           and DIAGNOSTICO_POR_FILTRO.get(FILTRO_MOVIMENTO, {}).get("da_base") is True)
        ok("filtradas da base: só o tipo pedido e só a janela pedida",
           all(a["type"] == "updateCard" and a["date"] >= _desde_curto(30)
               for l in _mov_d.values() for a in l)
           and _cri_d == {} and "não devolveu nenhuma ação"
           in DIAGNOSTICO_POR_FILTRO.get(FILTRO_CRIACAO, {}).get("erro", ""))
        ok("filtradas da base: campos diferentes, janela sem início ou releitura sem filtro "
           "não saem da base (vão ao Trello como antes)",
           _filtrado_do_cru(_desde_curto(30), FILTRO_MOVIMENTO, {"fields": "type"}, False) is None
           and _filtrado_do_cru(None, FILTRO_MOVIMENTO, CAMPOS_ACAO, False) is None
           and _filtrado_do_cru(_desde_curto(30), FILTRO_ETIQUETAS, CAMPOS_ACAO, True) is None)

        # A TRAVA: o clique que chega no meio do aquecimento espera e usa o
        # resultado; nunca abre uma segunda leitura de 120 dias em paralelo.
        import threading as _th_tv
        _lidas_tv = []
        _orig_cru_tv = globals()["_acoes_cru"]

        def _cru_lento(desde, maxp, diag):
            _lidas_tv.append(desde)
            import time as _tt
            _tt.sleep(0.4)
            return _orig_cru_tv(desde, maxp, diag)
        globals()["_acoes_cru"] = _cru_lento
        try:
            _acoes_cache.clear()
            _BASE_CRU.clear()
            _ths = [_th_tv.Thread(target=_acoes_cru_cache, args=(_desde_inc, 20)) for _ in range(3)]
            for _x in _ths:
                _x.start()
            for _x in _ths:
                _x.join(10)
        finally:
            globals()["_acoes_cru"] = _orig_cru_tv
        ok(f"pré-leitura: 3 leituras ao mesmo tempo viram UMA ida ao Trello ({len(_lidas_tv)})",
           len(_lidas_tv) == 1)

        # Janela mais longa que a base: só a completa enxerga o que falta.
        _r_long = _incremento_cru("2000-01-01T00:00:00.000Z")
        ok("leitura por partes: janela mais longa que a base → completa",
           _r_long[0] is None and "mais longa" in _r_long[1])
        _r_curta = _incremento_cru(_desde_curto(30))
        ok("leitura por partes: janela mais curta é servida pela base",
           _r_curta[0] is not None)

        # Trello fora do ar na leitura das novas: não remenda, relê.
        _TRELLO_FALSO["falhar"] = True
        _r_err = _incremento_cru(_desde_inc)
        _TRELLO_FALSO["falhar"] = False
        ok("leitura por partes: falha ao ler as novas → completa, não base velha",
           _r_err[0] is None and "falhou" in _r_err[1])

        _BASE_CRU["base"]["diag"]["truncado"] = True
        ok("leitura por partes: base truncada nunca é remendada",
           _incremento_cru(_desde_inc)[0] is None)
    finally:
        _rq_inc.get = _get_orig
        globals()["GUARDAR_BASE_FORA"] = _guardar_fora_orig
        _acoes_cache.clear()
        _BASE_CRU.clear()

    ok("6h: às 05:59 de Brasília a leitura devida é a de ontem",
       _ultima_leitura_completa_devida(datetime(2026, 12, 8, 8, 59, tzinfo=timezone.utc))
       == datetime(2026, 12, 7, 6, tzinfo=FUSO))
    ok("6h: às 06:00 de Brasília a leitura devida é a de hoje",
       _ultima_leitura_completa_devida(datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc))
       == datetime(2026, 12, 8, 6, tzinfo=FUSO))

    print("\nfalhas:", falhas)
    # O CODIGO DE SAIDA. Sem ele, quem le `returncode` ve este modulo como
    # aprovado SEMPRE — e o `checar_mutacao` le exatamente isso. Era assim
    # que as entradas apontadas para ca ficavam verdes por acidente.
    import sys as _sys_saida
    _sys_saida.exit(1 if falhas else 0)
