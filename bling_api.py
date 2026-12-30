"""bling_api.py — Acesso à API v3 do Bling, com o token se renovando sozinho.

O QUE ESTE MÓDULO RESOLVE
-------------------------
O Bling usa OAuth 2 com Authorization Code, e o `access_token` vence. Quem
guarda o token na memória do processo perde ele em todo deploy e em todo
reinício do container — e no Railway isso acontece várias vezes por dia. O
sintoma não é um erro na tela: é a integração parar no meio da tarde, calada,
e alguém descobrir horas depois pelo número errado.

Então o token mora na PLANILHA, como os tokens de login já moram
(auth.py:34-46). Ele atravessa deploy, reinício e os dois processos do
container — o Streamlit e o tv_worker.

DUAS CONTAS, UM CNPJ CADA
-------------------------
São 2 contas Bling, 5 canais cada, cobrindo os 10:

    lg   ML1, ML3, Shopee 2, Shein 1, TikTok 1
    ms   ML2, ML4, Shopee 1, Shein 2, TikTok 2

Cada uma tem o seu aplicativo, o seu par de credenciais e o seu token. Nada
aqui assume ordem: a conta é sempre nomeada.

O QUE ESTE MÓDULO **NÃO** FAZ
-----------------------------
Não lê valor. Ficou decidido que o Bling entra só para situação de pedido e
cancelamento — os valores continuam vindo da planilha, porque o dado do Bling
ainda não passou pelo teste dos 5 pedidos que saíram errados no relatório.
Somar faturamento aqui faria a mesma pergunta ter duas respostas no sistema, e
elas passariam a discordar; a questão seria só quando.

Só escreve na planilha (o token). No Bling, só GET.

O RELÓGIO
---------
Vencimento é guardado em EPOCH, nunca em hora local. O container do Railway
roda em UTC e `datetime.now()` devolve UTC; epoch não tem esse problema porque
não tem fuso nenhum.
"""

import time as _t
import secrets as _secrets_py

import requests

# O `streamlit` e importado DENTRO das funcoes que precisam dele, e nao aqui em
# cima como no resto do repositorio. O motivo e a conferencia no fim do arquivo:
# ela roda com `python3 bling_api.py`, e um import de streamlit no topo faria o
# teste depender do ambiente inteiro estar montado — que e exatamente o tipo de
# teste que ninguem roda. As decisoes puras (vencimento, state, renovacao) ficam
# testaveis com a biblioteca padrao e mais nada.

# ── Constantes ────────────────────────────────────────────────────────────────
CONTAS = ("lg", "ms")

BASE = "https://api.bling.com.br/Api/v3"
URL_AUTORIZA = "https://bling.com.br/Api/v3/oauth/authorize"
URL_TOKEN = BASE + "/oauth/token"

# Conexão curta, leitura generosa — o mesmo critério do Trello (placar_core.py:13)
# e da planilha (sheets.py:38). Chamada sem timeout foi o que ja pendurou a TV.
TIMEOUT = (10, 30)

# Quanto antes do vencimento o token e renovado. Dez minutos: curto o bastante
# para nao renovar a toa, longo o bastante para uma chamada que comeca agora nao
# terminar com token vencido.
MARGEM_RENOVACAO_SEG = 600

ABA = "bling_tokens"
COLUNAS = ["conta", "access_token", "refresh_token", "expira_em",
           "atualizado_em", "escopo", "state_pendente"]

# O `state` fica na PLANILHA, nao no st.session_state.
#
# Autorizar e uma navegacao para fora do Studio e uma volta: o navegador sai
# para o Bling e retorna numa carga de pagina nova, que no Streamlit e outra
# sessao. Guardar o state em session_state daria um valor que nunca volta, e a
# conferencia passaria a comparar o que se pediu com nada — sempre falhando, ou
# pior, sendo desligada por "nao funcionar". Guardado na planilha, ele
# atravessa a ida, a volta e ate um deploy no meio.

# O `code` do Bling vive UM MINUTO. Nao da para alguem copiar da barra de
# enderecos e colar noutro lugar: a troca acontece na mesma requisicao que
# recebe o callback.
CHAVE_STATE = "_bling_state"

# Cache por processo. Sem ele, cada rerun do Streamlit abriria a planilha —
# e foi cache dado como pago sem conferencia que fez uma tela levar 15
# segundos para abrir.
_CACHE = {}


# ── Credenciais ───────────────────────────────────────────────────────────────
def credenciais(conta):
    """(client_id, client_secret) da conta. ('', '') quando não configurada.

    Os valores vêm das Variáveis do Railway, via `STREAMLIT_SECRETS`. Nunca do
    repositório: um commit de secret já derrubou o Fim de Expediente.
    """
    try:
        import streamlit as _st
        bloco = _st.secrets["bling"][conta]
        return (str(bloco["client_id"]).strip(),
                str(bloco["client_secret"]).strip())
    except Exception:
        return ("", "")


def configurada(conta):
    """A conta tem credenciais? Serve para a tela dizer o que falta."""
    cid, seg = credenciais(conta)
    return bool(cid and seg)


# ── Decisões puras (testadas no fim do arquivo) ───────────────────────────────
def precisa_renovar(expira_em, agora=None, margem=MARGEM_RENOVACAO_SEG):
    """O token vence antes da margem? Sem carimbo legível, sim — por segurança.

    Um vencimento ilegível significa "não sei", e não sei tem que renovar: o
    contrário é seguir usando um token que talvez já esteja morto e descobrir
    pelo primeiro 401 em produção.
    """
    agora = agora if agora is not None else _t.time()
    try:
        return (float(expira_em) - agora) <= margem
    except (TypeError, ValueError):
        return True


def vencimento(expires_in, agora=None):
    """Epoch em que o token vence, a partir do `expires_in` que o Bling mandou.

    Sem `expires_in` legível não se inventa prazo: devolve o instante atual, o
    que faz `precisa_renovar` responder sim na próxima leitura.
    """
    agora = agora if agora is not None else _t.time()
    try:
        return agora + float(expires_in)
    except (TypeError, ValueError):
        return agora


def state_novo():
    """Valor aleatório do `state`, que amarra o retorno ao pedido.

    Sem ele, qualquer um que descubra a URL de callback pode mandar um `code`
    e o Studio trocaria por um token achando que foi ele quem pediu.
    """
    return _secrets_py.token_urlsafe(24)


def state_confere(esperado, recebido):
    """Comparação de `state` em tempo constante, e falsa quando falta um lado."""
    if not esperado or not recebido:
        return False
    return _secrets_py.compare_digest(str(esperado), str(recebido))


# ── Autorização ───────────────────────────────────────────────────────────────
def url_de_autorizacao(conta):
    """URL para o gestor autorizar o aplicativo. ('', motivo) quando não dá.

    Grava o `state` na planilha ANTES de devolver a URL: ele precisa estar lá
    quando o Bling mandar o navegador de volta, numa sessão que ainda não
    existe. Se a gravação falhar, a URL não sai — autorizar sem poder conferir
    a volta seria abrir a porta e chamar isso de segurança.

    `redirect_uri` e `scope` não são enviados de propósito: a documentação do
    Bling diz que "sempre serão usados os valores inseridos previamente no
    cadastro de aplicativos, mesmo que os mesmos sejam utilizados na
    requisição". Mandar aqui daria a impressão de que este código controla
    algo que ele não controla.
    """
    conta = str(conta).strip().lower()
    if conta not in CONTAS:
        return ("", f"conta desconhecida: {conta}")
    cid, _seg = credenciais(conta)
    if not cid:
        return ("", f"conta '{conta}' sem credenciais configuradas")
    # A conta viaja DENTRO do state: o Bling devolve só `code` e `state`, e sem
    # isso o callback não saberia de qual das duas contas é o code que chegou.
    est = f"{conta}.{state_novo()}"
    if not _gravar_na_planilha(conta, {"state_pendente": est}):
        return ("", "não consegui guardar o state na planilha")
    url = (f"{URL_AUTORIZA}?response_type=code"
           f"&client_id={cid}&state={est}")
    return (url, "")


def processar_callback(params):
    """Trata o retorno `?bling=callback&code=…&state=…`. (conta, erro).

    Chamada no `app.py` a cada rerun, e sai calada quando não é um callback —
    o custo no caminho normal é uma leitura de dicionário.

    O `code` vive um minuto: a troca acontece aqui, no mesmo instante em que o
    navegador chega, sem ninguém copiar nada de lugar nenhum.
    """
    try:
        if str(params.get("bling", "")) != "callback":
            return ("", "")
        code = str(params.get("code", "")).strip()
        recebido = str(params.get("state", "")).strip()
    except Exception:
        return ("", "")
    if not code:
        return ("", "o Bling voltou sem `code` — a autorização foi negada")
    conta = conta_do_state(recebido)
    if not conta:
        return ("", "o `state` que voltou não diz de qual conta é")
    esperado = str((_ler_da_planilha(conta) or {}).get("state_pendente", ""))
    if not state_confere(esperado, recebido):
        # Ou o retorno nao corresponde a nenhum pedido feito por este Studio, ou
        # e um pedido antigo ja usado. Nos dois casos, nao se troca o code.
        return ("", "o `state` não confere com nenhuma autorização pedida")
    _dados, erro = trocar_code_por_token(conta, code)
    if erro:
        return ("", erro)
    # O state e de uso unico: gasto, sai da planilha para nao poder ser reusado.
    _gravar_na_planilha(conta, {"state_pendente": ""})
    return (conta, "")


def conta_do_state(recebido):
    """A conta embutida no `state`. '' quando não dá para ler."""
    try:
        conta = str(recebido).split(".", 1)[0]
        return conta if conta in CONTAS else ""
    except Exception:
        return ""


# ── HTTP ──────────────────────────────────────────────────────────────────────
def _basic(conta):
    """Cabeçalho Basic com client_id:client_secret em base64, como a doc pede.

    As credenciais vão no cabeçalho e não no corpo — a documentação é explícita
    de que não é permitido inseri-las no body.
    """
    import base64 as _b64
    cid, seg = credenciais(conta)
    par = f"{cid}:{seg}".encode("utf-8")
    return "Basic " + _b64.b64encode(par).decode("ascii")


def _post_token(conta, dados):
    """POST no /oauth/token. Devolve (json, erro) — nunca levanta.

    A mensagem de erro que sai daqui vai para a tela do gestor, então ela não
    pode carregar credencial: o corpo da resposta do Bling é lido, mas o
    cabeçalho enviado nunca é ecoado.
    """
    try:
        r = requests.post(
            URL_TOKEN, data=dados, timeout=TIMEOUT,
            headers={"Authorization": _basic(conta),
                     "Content-Type": "application/x-www-form-urlencoded",
                     "Accept": "application/json"})
    except Exception as e:
        return (None, f"Bling não respondeu: {type(e).__name__}")
    try:
        corpo = r.json()
    except Exception:
        return (None, f"Bling respondeu {r.status_code} sem JSON")
    if not r.ok:
        # O formato de erro do Bling e {"error": {"type", "message",
        # "description"}}. O `type` basta para o diagnostico e nao carrega dado.
        tipo = ""
        try:
            tipo = str((corpo.get("error") or {}).get("type") or "")
        except Exception:
            pass
        return (None, f"Bling recusou ({r.status_code}{': ' + tipo if tipo else ''})")
    return (corpo, "")


# ── Planilha ──────────────────────────────────────────────────────────────────
_ABA_CACHE = {}


def _aba():
    """Acessa (ou cria) a aba de tokens do Bling. Mesmo idioma do auth.py:34-46.

    A diferença é o cache: lá é `@st.cache_resource`, aqui é um dicionário de
    módulo. O decorador exigiria `import streamlit` no topo do arquivo, e é
    justamente isso que a conferência do fim não pode depender. O efeito é o
    mesmo — uma aba por processo.
    """
    if "aba" in _ABA_CACHE:
        return _ABA_CACHE["aba"]
    import gspread
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        aba = planilha.worksheet(ABA)
    except gspread.exceptions.WorksheetNotFound:
        aba = planilha.add_worksheet(title=ABA, rows=20, cols=len(COLUNAS))
        aba.append_row(COLUNAS, value_input_option="RAW")
    _ABA_CACHE["aba"] = aba
    return aba


def _ler_da_planilha(conta):
    """{campo: valor} da conta, direto da planilha. {} quando não há linha."""
    try:
        registros = __import__("sheets").para_ler(_aba).get_all_records(value_render_option="UNFORMATTED_VALUE")
    except Exception:
        return {}
    for r in registros:
        if str(r.get("conta", "")).strip().lower() == conta:
            return dict(r)
    return {}


def _gravar_na_planilha(conta, dados):
    """Grava (ou substitui) a linha da conta. Uma linha por conta, sempre.

    `append_row` faria a aba crescer a cada renovação — quatro linhas por dia,
    por conta, para sempre — e a leitura passaria a ter que escolher qual das
    versões vale. Uma linha por conta não tem essa dúvida.

    Os campos ausentes em `dados` PRESERVAM o que já estava gravado, em vez de
    apagar. Sem isso, gravar o `state_pendente` zeraria o token da conta — e o
    estrago só apareceria na renovação seguinte, horas depois.
    """
    from datetime import datetime as _dt
    import placar_core as _pc
    try:
        aba = _aba()
        registros = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
        atual, alvo = {}, 0
        for i, r in enumerate(registros, start=2):   # linha 1 = cabeçalho
            if str(r.get("conta", "")).strip().lower() == conta:
                atual, alvo = dict(r), i
                break
        def _campo(nome):
            return str(dados[nome]) if nome in dados else str(atual.get(nome, ""))
        linha = [conta, _campo("access_token"), _campo("refresh_token"),
                 _campo("expira_em"),
                 _dt.now(_pc.FUSO).strftime("%d/%m/%Y %H:%M"),
                 _campo("escopo"), _campo("state_pendente")]
        if alvo:
            aba.update(f"A{alvo}:G{alvo}", [linha], value_input_option="RAW")
        else:
            aba.append_row(linha, value_input_option="RAW")
        return True
    except Exception:
        return False


# ── Token ─────────────────────────────────────────────────────────────────────
def _guardar(conta, corpo):
    """Normaliza a resposta do /token, grava na planilha e no cache."""
    dados = {
        "access_token": str(corpo.get("access_token", "")),
        # O Bling ROTACIONA o refresh_token a cada renovacao. Guardar o antigo
        # deixa a proxima renovacao sem chave, e aí só reautorizando na mão.
        "refresh_token": str(corpo.get("refresh_token", "")),
        "expira_em": vencimento(corpo.get("expires_in")),
        "escopo": str(corpo.get("scope", "")),
    }
    _gravar_na_planilha(conta, dados)
    _CACHE[conta] = dados
    return dados


def trocar_code_por_token(conta, code):
    """Troca o `code` do callback por tokens. (dados, erro).

    O `code` vive um minuto — por isso esta função é chamada no mesmo instante
    em que o callback chega, e não por alguém colando um valor numa tela.
    """
    if not configurada(conta):
        return ({}, f"conta '{conta}' sem credenciais configuradas")
    corpo, erro = _post_token(conta, {"grant_type": "authorization_code",
                                      "code": code})
    if erro:
        return ({}, erro)
    return (_guardar(conta, corpo), "")


def _renovar(conta, refresh_token):
    """Renova pelo refresh_token. (dados, erro)."""
    corpo, erro = _post_token(conta, {"grant_type": "refresh_token",
                                      "refresh_token": refresh_token})
    if erro:
        return ({}, erro)
    return (_guardar(conta, corpo), "")


def token(conta):
    """O access_token válido da conta, renovando se preciso. ('', motivo).

    A ordem importa: antes de renovar, relê a planilha. O Studio roda em mais
    de um processo (o Streamlit e o tv_worker) e pode ter várias sessões
    abertas; se outra já renovou, o refresh_token que este processo tem em
    memória virou lixo — o Bling rotaciona a cada uso. Reler primeiro faz o
    segundo processo aproveitar o token novo em vez de queimar a chave.
    """
    conta = str(conta).strip().lower()
    if conta not in CONTAS:
        return ("", f"conta desconhecida: {conta}")
    if not configurada(conta):
        return ("", f"conta '{conta}' sem credenciais configuradas")

    dados = _CACHE.get(conta) or {}
    if dados.get("access_token") and not precisa_renovar(dados.get("expira_em")):
        return (dados["access_token"], "")

    dados = _ler_da_planilha(conta) or {}
    if dados:
        _CACHE[conta] = dados
    if dados.get("access_token") and not precisa_renovar(dados.get("expira_em")):
        return (dados["access_token"], "")

    rt = str(dados.get("refresh_token", "")).strip()
    if not rt:
        return ("", f"conta '{conta}' ainda não foi autorizada")
    novos, erro = _renovar(conta, rt)
    if erro:
        return ("", f"não consegui renovar o token: {erro}")
    return (novos.get("access_token", ""), "")


def estado(conta):
    """Um resumo legível do token da conta, para a tela de configuração.

    Não devolve o token. O que o gestor precisa saber é se está valendo e até
    quando — o valor em si só serviria para vazar.
    """
    dados = _ler_da_planilha(conta) or {}
    if not configurada(conta):
        return {"conta": conta, "situacao": "sem credenciais"}
    if not dados.get("refresh_token"):
        return {"conta": conta, "situacao": "não autorizada"}
    falta = 0.0
    try:
        falta = (float(dados.get("expira_em", 0)) - _t.time()) / 60
    except (TypeError, ValueError):
        falta = 0.0
    return {"conta": conta,
            "situacao": "autorizada",
            "minutos_para_vencer": round(falta, 1),
            "renova_sozinho": True,
            "atualizado_em": str(dados.get("atualizado_em", "")),
            "escopo": str(dados.get("escopo", ""))}


# ── Leitura ───────────────────────────────────────────────────────────────────
def get(conta, caminho, params=None):
    """GET num recurso da API. (json, erro) — nunca levanta.

    Só GET, de propósito: o Studio lê o Bling e não escreve nele. Se um dia
    precisar escrever, que seja uma função nova, com nome que diga isso.
    """
    tok, erro = token(conta)
    if erro:
        return (None, erro)
    url = BASE + ("" if caminho.startswith("/") else "/") + caminho
    try:
        r = requests.get(url, params=params or {}, timeout=TIMEOUT,
                         headers={"Authorization": f"Bearer {tok}",
                                  "Accept": "application/json"})
    except Exception as e:
        return (None, f"Bling não respondeu: {type(e).__name__}")
    if r.status_code == 401:
        return (None, "Bling recusou o token (401)")
    if r.status_code == 429:
        # Limite de requisicoes. O Bling distingue "por segundo" de "por dia", e
        # sao coisas MUITO diferentes: o primeiro passa sozinho em um segundo, o
        # segundo so no dia seguinte. Tentar de novo no caso do dia seria
        # martelar a porta por horas.
        periodo = ""
        try:
            periodo = str((r.json() or {}).get("period") or "")
        except Exception:
            pass
        if periodo == "day":
            return (None, "Bling: limite de requisições do DIA atingido")
        _t.sleep(1.2)
        try:
            r = requests.get(url, params=params or {}, timeout=TIMEOUT,
                             headers={"Authorization": f"Bearer {tok}",
                                      "Accept": "application/json"})
        except Exception as e:
            return (None, f"Bling não respondeu: {type(e).__name__}")
        if r.status_code == 429:
            return (None, "Bling: limite de requisições por segundo, mesmo após esperar")
    if not r.ok:
        # O corpo diz o porquê (parâmetro faltando, recurso inexistente);
        # sem ele o erro só dizia o número — como `placar_core` já faz.
        return (None, f"Bling respondeu {r.status_code}: {(r.text or '')[:200]}")
    try:
        return (r.json(), "")
    except Exception:
        return (None, "Bling devolveu resposta que não é JSON")


def formato_do_token(conta):
    """'JWT', 'opaco' ou ''. Diz o FORMATO sem devolver o token.

    A documentação passou a avisar que "a autenticação com token opaco foi
    descontinuada" e que é preciso migrar para JWT. Saber em qual dos dois o
    Bling está entregando hoje é o que diz se essa migração ainda nos afeta —
    e isso se responde contando pontos, sem expor o valor.
    """
    tok = str((_ler_da_planilha(conta) or {}).get("access_token", ""))
    if not tok:
        return ""
    return "JWT" if tok.count(".") == 2 else "opaco"


def pedido(conta, id_pedido):
    """Um pedido de venda pelo ID — é daqui que sai situação e cancelamento."""
    return get(conta, f"/pedidos/vendas/{id_pedido}")


def pedidos(conta, **filtros):
    """Lista de pedidos de venda. Os filtros vão como query string."""
    return get(conta, "/pedidos/vendas", params=filtros)


# ── Situações: o nome de cada `situacao.id` ─────────────────────────────────
# O pedido devolve so o numero: {"id": 6, "valor": 0}. Qual deles e "Cancelado"
# NAO se chuta, por dois motivos. O primeiro e que a resposta existe: o Bling
# publica a tabela. O segundo e que ela e CONFIGURAVEL por conta — um dos
# escopos do aplicativo e "gerenciar as situacoes customizadas do sistema" —,
# entao o id de Cancelado pode ser diferente entre LG e MS, e pode mudar se
# alguem mexer. Numero chumbado aqui viraria a mesma pergunta com duas
# respostas: um dia elas discordam, e o painel passa a somar cancelado como
# venda sem avisar ninguem.
_SITUACOES_CACHE = {}

# Como o Bling nomeia o modulo de pedidos de venda na lista de modulos. A busca
# e por texto porque o ID do modulo tambem varia por conta.
_MODULO_PEDIDO_VENDA = ("PEDIDO DE VENDA", "PEDIDOS DE VENDA", "VENDA")


def situacoes_de_pedidos(conta):
    """{id: nome} das situações de pedido de venda da conta. ({}, erro)."""
    conta = str(conta).strip().lower()
    if conta in _SITUACOES_CACHE:
        return (_SITUACOES_CACHE[conta], "")
    mods, erro = get(conta, "/situacoes/modulos")
    if erro:
        return ({}, erro)
    alvo = None
    for m in ((mods or {}).get("data") or []):
        nome = str(m.get("nome", "")).strip().upper()
        if any(p in nome for p in _MODULO_PEDIDO_VENDA):
            alvo = m.get("id")
            break
    if alvo is None:
        return ({}, "não achei o módulo de pedidos de venda nas situações")
    resp, erro = get(conta, f"/situacoes/modulos/{alvo}")
    if erro:
        return ({}, erro)
    mapa = {}
    for s in ((resp or {}).get("data") or []):
        if s.get("id") is not None:
            mapa[int(s["id"])] = str(s.get("nome", "")).strip()
    if mapa:
        _SITUACOES_CACHE[conta] = mapa
    return (mapa, "")


def id_de_cancelado(conta):
    """O(s) id(s) cuja situação se chama 'Cancelado'. (set, erro).

    Devolve conjunto e não um número: nada garante que exista exatamente um.
    """
    mapa, erro = situacoes_de_pedidos(conta)
    if erro:
        return (set(), erro)
    ids = {i for i, nome in mapa.items() if "CANCEL" in nome.upper()}
    if not ids:
        return (set(), "nenhuma situação com 'cancelado' no nome")
    return (ids, "")


# ── Canais de venda: o nome de cada `loja.id` ───────────────────────────────
# O pedido devolve a loja como numero: {"loja": {"id": 204...}}. Sao 10 canais
# nas duas contas, e dois deles sao Mercado Livre DENTRO do mesmo CNPJ (ML1 e
# ML3 na LG, ML2 e ML4 na MS) — somados, escondem qual conta puxa a venda.
#
# O nome NAO se chumba aqui, pela mesma razao das situacoes: quem cadastra
# canal e o Bling, o id muda por conta, e um canal novo nasceria sem nome no
# painel. A tabela e lida da propria conta.
_CANAIS_CACHE = {}


def canais_de_venda(conta):
    """{id: descrição} dos canais de venda da conta. ({}, erro)."""
    conta = str(conta).strip().lower()
    if conta in _CANAIS_CACHE:
        return (_CANAIS_CACHE[conta], "")
    mapa = {}
    for pagina in range(1, 11):
        resp, erro = get(conta, "/canais-venda",
                         params={"pagina": pagina, "limite": 100})
        if erro:
            return (mapa, erro)
        lote = (resp or {}).get("data")
        if not isinstance(lote, list) or not lote:
            break
        for c in lote:
            if c.get("id") is not None:
                mapa[int(c["id"])] = str(c.get("descricao") or "").strip()
        if len(lote) < 100:
            break
        _t.sleep(0.35)
    if mapa:
        _CANAIS_CACHE[conta] = mapa
    return (mapa, "")


def nome_do_canal(mapa, loja_id):
    """Como chamar esta loja na tela. Nunca devolve vazio.

    Canal sem nome na tabela vira "loja 4711" e nao "" — uma linha sem rotulo
    no meio de uma tabela de dinheiro e pior do que um rotulo feio, porque
    ninguem sabe se e um canal novo ou um erro de leitura.
    """
    if loja_id is None:
        return "sem loja no pedido"
    nome = str((mapa or {}).get(loja_id) or "").strip()
    return nome or f"loja {loja_id}"


# ── Faturamento do mês ──────────────────────────────────────────────────────
def somar_pedidos(lista, ids_cancelados):
    """Soma uma lista de pedidos. Função pura — é ela que os testes cobrem.

    Devolve bruto, líquido e cancelado separados, porque os três respondem
    perguntas diferentes: o histórico da planilha é BRUTO (o relatório do
    Mercado Livre mantinha a venda cancelada dentro), então comparar o líquido
    do Bling com ele daria uma diferença sistemática, sempre para o mesmo lado.
    Igual se compara com igual, e o cancelado aparece à parte — que é o número
    que ninguém enxergava.
    """
    ids = set(ids_cancelados or ())
    bruto = cancelado = 0.0
    n = n_cancel = 0
    por_situacao = {}
    por_loja = {}
    por_dia = {}
    for p in (lista or []):
        try:
            valor = float(p.get("total") or 0)
        except (TypeError, ValueError):
            valor = 0.0
        sit = p.get("situacao") or {}
        sid = sit.get("id") if isinstance(sit, dict) else sit
        try:
            sid = int(sid)
        except (TypeError, ValueError):
            sid = None
        acumulado = por_situacao.setdefault(sid, {"n": 0, "total": 0.0})
        acumulado["n"] += 1
        acumulado["total"] += valor

        # A loja vem como {"id": N}; pedido sem loja (venda digitada a mao)
        # cai em None e aparece na tela com esse nome, em vez de sumir.
        loja = p.get("loja") or {}
        lid = loja.get("id") if isinstance(loja, dict) else loja
        try:
            lid = int(lid)
        except (TypeError, ValueError):
            lid = None
        na_loja = por_loja.setdefault(lid, {"n": 0, "total": 0.0,
                                            "cancelado": 0.0})
        na_loja["n"] += 1
        na_loja["total"] += valor

        bruto += valor
        n += 1
        dia = str(p.get("data") or "")[:10]
        if dia:
            por_dia[dia] = por_dia.get(dia, 0.0) + (0.0 if sid in ids else valor)
        if sid in ids:
            cancelado += valor
            n_cancel += 1
            na_loja["cancelado"] += valor
    return {
        "bruto": bruto,
        "cancelado": cancelado,
        "liquido": bruto - cancelado,
        "pedidos": n,
        "pedidos_cancelados": n_cancel,
        "por_situacao": por_situacao,
        "por_loja": por_loja,
        # O líquido de cada dia ("AAAA-MM-DD"): a variação dia a dia que a
        # Home usa para a chance de bater a meta.
        "por_dia": {k: round(v, 2) for k, v in sorted(por_dia.items())},
    }


def _paginar_pedidos(conta, inicio, fim, max_paginas=60):
    """Todos os pedidos do período. (lista, erro).

    O Bling limita requisições por segundo e por dia, e responde 429 quando
    passa. Uma pausa curta entre páginas custa alguns segundos numa leitura que
    já é de minuto em minuto, e evita ser barrado no meio — meio mês lido é
    pior do que mês nenhum, porque parece um número certo.
    """
    todos = []
    for pagina in range(1, max_paginas + 1):
        resp, erro = get(conta, "/pedidos/vendas", params={
            "dataInicial": inicio, "dataFinal": fim,
            "pagina": pagina, "limite": 100})
        if erro:
            return (todos, f"{erro} (na página {pagina})")
        lote = (resp or {}).get("data")
        if not isinstance(lote, list) or not lote:
            break
        todos.extend(lote)
        if len(lote) < 100:
            break
        _t.sleep(0.35)
    else:
        return (todos, f"parei em {max_paginas} páginas — o período tem mais")
    return (todos, "")


import pre_leitura as _pre_leitura


# ── Pedidos um a um, para a conferência com a planilha (15/10) ──────────────
# "Se o sistema computa a venda, ele também tem acesso ao número dessa venda"
# (dono). Tem: `_paginar_pedidos` já traz cada pedido inteiro; o resumo do mês
# só somava e jogava o resto fora. Aqui fica o que a conferência precisa —
# o número do pedido NA PLATAFORMA (`numeroLoja`, o mesmo da coluna Pedido da
# planilha), a data, o total, o canal e se foi cancelado.


def pedido_resumido(p, ids_cancelados=(), canais=None):
    """O pedido do Bling no formato da conferência. Função pura."""
    loja = p.get("loja") or {}
    lid = loja.get("id") if isinstance(loja, dict) else loja
    try:
        lid = int(lid)
    except (TypeError, ValueError):
        lid = None
    sit = p.get("situacao") or {}
    sid = sit.get("id") if isinstance(sit, dict) else sit
    try:
        sid = int(sid)
    except (TypeError, ValueError):
        sid = None
    try:
        total = float(p.get("total") or 0)
    except (TypeError, ValueError):
        total = 0.0
    return {"pedido": str(p.get("numeroLoja") or "").strip(),
            "numero_bling": str(p.get("numero") or "").strip(),
            "data": str(p.get("data") or "")[:10],
            "total": round(total, 2),
            "canal": nome_do_canal(canais or {}, lid),
            "cancelado": sid in set(ids_cancelados or ())}


def pedidos_resumidos(conta, inicio, fim):
    """[pedido_resumido] do período (AAAA-MM-DD). (lista, erro).

    Sem cache aqui: quem chama (`visao_faturamento.pedidos_do_bling`) guarda
    por sessão do Streamlit, e só o que veio sem erro.
    """
    conta = str(conta).strip().lower()
    ids, _e = id_de_cancelado(conta)
    canais, _e2 = canais_de_venda(conta)
    lista, erro = _paginar_pedidos(conta, inicio, fim)
    if erro and not lista:
        return ([], erro)
    return ([pedido_resumido(p, ids, canais) for p in lista], erro)


# O FATURAMENTO DO MÊS É CÓPIA DA PRÉ-LEITURA (30/12). Era um cache de módulo
# de 5 min: vencido, o clique da Home/LPV/DRE pagava «dezenas de páginas» do
# Bling, e todo deploy o zerava. Como cópia: renovado por trás enquanto alguém
# usa, e no arquivo que sobrevive ao deploy. O ERRO LEVANTA aqui dentro de
# propósito: renovação que falha mantém a cópia anterior
# (`pre_leitura.Copia._renovar`), em vez de trocar o mês bom por `({}, erro)`.
@_pre_leitura.copia(300)
def _faturamento_lido(conta, ano, mes):
    import calendar as _cal
    ids, erro_sit = id_de_cancelado(conta)
    ultimo = _cal.monthrange(int(ano), int(mes))[1]
    inicio = f"{int(ano):04d}-{int(mes):02d}-01"
    fim = f"{int(ano):04d}-{int(mes):02d}-{ultimo:02d}"
    lista, erro = _paginar_pedidos(conta, inicio, fim)
    if erro and not lista:
        raise RuntimeError(erro)
    resumo = somar_pedidos(lista, ids)
    resumo["conta"] = conta
    resumo["periodo"] = f"{inicio} a {fim}"
    resumo["lido_em"] = _t.time()
    # Sem o mapa de situacoes o cancelado sai como zero — e zero silencioso e
    # pior do que aviso. O motivo viaja junto.
    # Os nomes viajam com o resumo: quem chama nao precisa saber que existe
    # uma segunda leitura, e a tela nao fica montando o mapa por conta propria.
    nomes, erro_canais = canais_de_venda(conta)
    resumo["nomes_loja"] = nomes
    resumo["aviso"] = erro_sit or erro or erro_canais or ""
    return resumo


def faturamento_do_mes(conta, ano, mes, forcar=False):
    """Faturamento do mês nessa conta. (resumo, erro).

    Ler um mês custa dezenas de páginas: a leitura mora numa cópia da
    pré-leitura (`_faturamento_lido`). `forcar` suja as cópias e lê agora.
    """
    conta = str(conta).strip().lower()
    if forcar:
        _faturamento_lido.clear()
    try:
        return (_faturamento_lido(conta, int(ano), int(mes)), "")
    except Exception as e:
        return ({}, str(e) or type(e).__name__)


def faturamento_do_mes_total(ano, mes, forcar=False):
    """Soma das duas contas. (resumo, [avisos])."""
    total = {"bruto": 0.0, "cancelado": 0.0, "liquido": 0.0,
             "pedidos": 0, "pedidos_cancelados": 0, "por_conta": {}}
    avisos = []
    for conta in CONTAS:
        resumo, erro = faturamento_do_mes(conta, ano, mes, forcar)
        if erro:
            avisos.append(f"{conta.upper()}: {erro}")
            continue
        for campo in ("bruto", "cancelado", "liquido", "pedidos",
                      "pedidos_cancelados"):
            total[campo] += resumo.get(campo, 0)
        total["por_conta"][conta] = resumo
        if resumo.get("aviso"):
            avisos.append(f"{conta.upper()}: {resumo['aviso']}")
    return (total, avisos)


# ── Conferência ───────────────────────────────────────────────────────────────
# `python3 bling_api.py` roda os casos abaixo. Eles moram aqui, e não num
# arquivo à parte, porque este repositório não tem suíte: teste que não viaja
# junto do código é teste que ninguém roda.
#
# Só o que é decidível sem credencial e sem rede. A troca de token de verdade
# depende de alguém autorizar no navegador, e isso se confere no primeiro uso.
if __name__ == "__main__":
    falhas = 0

    def ok(nome, condicao):
        global falhas
        falhas += not condicao
        print(("ok    " if condicao else "FALHA ") + nome)

    AGORA = 1_000_000.0

    ok("token que vence em 2h não renova",
       precisa_renovar(AGORA + 7200, AGORA) is False)
    ok("token que vence em 5 min renova (margem de 10)",
       precisa_renovar(AGORA + 300, AGORA) is True)
    ok("token vencido renova",
       precisa_renovar(AGORA - 1, AGORA) is True)
    ok("vencimento exatamente na margem renova",
       precisa_renovar(AGORA + 600, AGORA) is True)
    ok("vencimento ilegível renova (não sei = renova)",
       precisa_renovar("", AGORA) is True and precisa_renovar(None, AGORA) is True)

    ok("expires_in de 6h vira epoch de 6h à frente",
       vencimento(21600, AGORA) == AGORA + 21600)
    ok("expires_in em texto também vale",
       vencimento("21600", AGORA) == AGORA + 21600)
    ok("expires_in ausente não inventa prazo",
       vencimento(None, AGORA) == AGORA)

    e1, e2 = state_novo(), state_novo()
    ok("dois states nunca são iguais", e1 != e2)
    ok("state confere consigo mesmo", state_confere(e1, e1) is True)
    ok("state não confere com outro", state_confere(e1, e2) is False)
    ok("state vazio nunca confere",
       state_confere("", "") is False and state_confere(e1, "") is False)

    ok("a conta viaja no state e volta", conta_do_state("lg.abc123") == "lg")
    ok("conta inventada no state é recusada", conta_do_state("xx.abc") == "")
    ok("state sem ponto não derruba", conta_do_state("semponto") == "")

    # Os caminhos do callback que decidem ANTES de tocar na planilha. O caminho
    # feliz depende de credencial e de rede, e se confere no primeiro uso real.
    ok("página normal não é callback: sai calado",
       processar_callback({}) == ("", ""))
    ok("outro parâmetro qualquer não é callback",
       processar_callback({"tv": "abc"}) == ("", ""))
    ok("callback sem code é autorização negada",
       processar_callback({"bling": "callback", "state": "lg.x"})[1].startswith(
           "o Bling voltou sem"))
    ok("callback com state de conta inventada é recusado",
       processar_callback({"bling": "callback", "code": "c", "state": "xx.y"})[1]
       .startswith("o `state` que voltou"))
    ok("callback sem state é recusado",
       processar_callback({"bling": "callback", "code": "c"})[1]
       .startswith("o `state` que voltou"))

    # ── A soma do mês ────────────────────────────────────────────────────────
    # Funcao pura: e aqui que mora a decisao de bruto x liquido, e e o unico
    # pedaco da leitura que da para testar sem token e sem rede.
    def _p(total, sid):
        return {"total": total, "situacao": {"id": sid, "valor": 0}}

    VENDAS = [_p(100.0, 9), _p(200.0, 9), _p(50.0, 12), _p(30.0, 6)]

    s = somar_pedidos(VENDAS, {12})
    ok("bruto soma tudo, cancelado incluído", s["bruto"] == 380.0)
    ok("cancelado sai separado", s["cancelado"] == 50.0)
    ok("líquido é bruto menos cancelado", s["liquido"] == 330.0)
    ok("conta os pedidos e os cancelados", s["pedidos"] == 4 and s["pedidos_cancelados"] == 1)
    ok("agrupa por situação", s["por_situacao"][9]["n"] == 2
       and s["por_situacao"][9]["total"] == 300.0)

    s0 = somar_pedidos(VENDAS, set())
    ok("sem saber o id do cancelado, nada é descontado",
       s0["cancelado"] == 0.0 and s0["liquido"] == s0["bruto"])

    ok("lista vazia não derruba", somar_pedidos([], {12})["bruto"] == 0.0)
    ok("lista None não derruba", somar_pedidos(None, None)["pedidos"] == 0)
    ok("total ilegível vira zero em vez de explodir",
       somar_pedidos([{"total": "abc", "situacao": {"id": 9}}], {12})["bruto"] == 0.0)
    ok("pedido sem situação entra no bruto e não no cancelado",
       somar_pedidos([{"total": 10.0}], {12})["liquido"] == 10.0)
    ok("situação como número puro também é lida",
       somar_pedidos([{"total": 10.0, "situacao": 12}], {12})["cancelado"] == 10.0)
    ok("dois ids de cancelado somam juntos",
       somar_pedidos([_p(10.0, 12), _p(5.0, 13)], {12, 13})["cancelado"] == 15.0)

    # ── Por loja: ML1 e ML3 dividem o CNPJ, e so o `loja.id` os separa ──────
    def _pl(total, sid, loja):
        d = _p(total, sid)
        if loja is not None:
            d["loja"] = {"id": loja}
        return d

    CANAIS = [_pl(100.0, 9, 204), _pl(60.0, 9, 204),
              _pl(90.0, 9, 311), _pl(40.0, 12, 311),
              _pl(25.0, 9, None)]
    sl = somar_pedidos(CANAIS, {12})["por_loja"]
    ok("agrupa por loja", sl[204]["n"] == 2 and sl[204]["total"] == 160.0)
    ok("duas lojas do mesmo CNPJ não se misturam",
       sl[311]["total"] == 130.0 and sl[204]["total"] == 160.0)
    ok("o cancelado é contado dentro da loja onde caiu",
       sl[311]["cancelado"] == 40.0 and sl[204]["cancelado"] == 0.0)
    ok("pedido sem loja não some — vai para a chave None",
       sl[None]["total"] == 25.0)
    ok("a soma das lojas é o bruto",
       abs(sum(v["total"] for v in sl.values())
           - somar_pedidos(CANAIS, {12})["bruto"]) < 0.001)
    ok("loja como número puro também é lida",
       somar_pedidos([{"total": 7.0, "loja": 99}], set())["por_loja"][99]["total"] == 7.0)
    ok("loja ilegível cai em None em vez de explodir",
       somar_pedidos([{"total": 7.0, "loja": {"id": "abc"}}],
                     set())["por_loja"][None]["total"] == 7.0)

    # Canal sem nome vira rotulo legivel: linha sem rotulo numa tabela de
    # dinheiro esconde se e canal novo ou erro de leitura.
    ok("canal conhecido sai pelo nome", nome_do_canal({204: "ML1"}, 204) == "ML1")
    ok("canal desconhecido vira 'loja N'", nome_do_canal({}, 311) == "loja 311")
    ok("canal com descrição vazia não vira rótulo vazio",
       nome_do_canal({7: "   "}, 7) == "loja 7")
    ok("pedido sem loja tem nome próprio",
       nome_do_canal({}, None) == "sem loja no pedido")

    # O FATURAMENTO DIA A DIA (dono, 19/10: a "% de chance de bater a meta"
    # sai da variação do faturamento dia a dia). Líquido de cancelado, como o
    # total do mês; pedido sem data não some do total, só da série.
    _sp = somar_pedidos([{"total": 100, "data": "2026-10-01", "situacao": {"id": 6}},
                         {"total": 50, "data": "2026-10-01 18:00:00", "situacao": {"id": 6}},
                         {"total": 70, "data": "2026-10-02", "situacao": {"id": 12}},
                         {"total": 30, "data": "", "situacao": {"id": 6}}], {12})
    ok("por_dia soma o líquido de cada dia, e o cancelado sai do dia dele",
       _sp["por_dia"] == {"2026-10-01": 150.0, "2026-10-02": 0.0}
       and _sp["liquido"] == 180.0)

    # pedidos_resumidos com só a rede trocada: devolve TUDO o que leu mesmo
    # com erro no meio (a conferência mostra o parcial e avisa), e não guarda.
    _o = (_paginar_pedidos, id_de_cancelado, canais_de_venda)
    _n = []
    try:
        _paginar_pedidos = lambda c, i, f, max_paginas=60: (
            _n.append(c) or ([{"numero": 1, "numeroLoja": "X1", "data": "2026-09-02",
                              "total": 10, "loja": {"id": 3}, "situacao": {"id": 6}}], "pág. 2: 500"))
        id_de_cancelado = lambda c: ({6}, "")
        canais_de_venda = lambda c: ({3: "ML1"}, "")
        _l1, _e1 = pedidos_resumidos("MS ", "2026-09-01", "2026-09-30")
        pedidos_resumidos("ms", "2026-09-01", "2026-09-30")
    finally:
        _paginar_pedidos, id_de_cancelado, canais_de_venda = _o
    ok("pedidos_resumidos: o parcial vem junto do erro, resumido e com o canal",
       _e1 == "pág. 2: 500" and _l1 == [{"pedido": "X1", "numero_bling": "1", "data": "2026-09-02",
                                         "total": 10.0, "canal": "ML1", "cancelado": True}])
    ok("pedidos_resumidos não guarda nada: quem guarda é a tela, e só o que deu certo",
       _n == ["ms", "ms"])

    # O FATURAMENTO DO MÊS É CÓPIA DA PRÉ-LEITURA (30/12): renovado por trás e
    # guardado fora, para o deploy não zerar. Pela CADEIA: a pública chama a
    # cópia, que chama o paginador de verdade (só a rede é dublê).
    import pre_leitura as _pl_t
    ok("o faturamento do mês é cópia da pré-leitura (sobrevive ao deploy)",
       isinstance(_faturamento_lido, _pl_t.Copia))
    _o = (_paginar_pedidos, id_de_cancelado, canais_de_venda)
    _resp = {"lista": [{"total": 100.0, "situacao": {"id": 9}}], "erro": ""}
    try:
        _paginar_pedidos = lambda c, i, f: (list(_resp["lista"]), _resp["erro"])
        id_de_cancelado = lambda c: ({12}, "")
        canais_de_venda = lambda c: ({}, "")
        _faturamento_lido.clear()
        _r1, _e1 = faturamento_do_mes(" MS ", 2026, 11)
        _resp.update(lista=[], erro="Bling fora do ar")
        _ch, _ent = next(iter(_faturamento_lido._entradas.items()))
        _faturamento_lido._renovar(_ch, _ent)
        _r2, _e2 = faturamento_do_mes("ms", 2026, 11)
        _r3, _e3 = faturamento_do_mes("ms", 2026, 11, forcar=True)
    finally:
        _paginar_pedidos, id_de_cancelado, canais_de_venda = _o
        _faturamento_lido.clear()
    ok("faturamento: lê o mês e soma o bruto", _e1 == "" and _r1.get("bruto") == 100.0)
    ok("faturamento: renovação que falha MANTÉM o mês bom (não troca por vazio)",
       _e2 == "" and _r2.get("bruto") == 100.0)
    ok("faturamento: forçar com o Bling fora devolve o erro, e não um zero",
       _r3 == {} and "Bling fora do ar" in _e3)

    print("\nfalhas:", falhas)
    # `checar_mutacao` decide pelo codigo de saida: sem ele, a mutacao que
    # aponta para ca ficaria verde por acidente.
    raise SystemExit(1 if falhas else 0)
