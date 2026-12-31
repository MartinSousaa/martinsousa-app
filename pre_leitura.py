"""pre_leitura.py — o clique lê a CÓPIA; a cópia se renova sozinha, atrás.

POR QUE EXISTE (dono, 29/12)
----------------------------
«Se o sistema não fizer uma pré-leitura todo início de dia, vai ter que buscar
tudo a cada clique, e isso gera tempo.» Com `st.cache_data(ttl=N)`, quando o
prazo vence o PRÓXIMO clique paga a ida à rede (Google, Trello, RHiD) — e,
numa tela que lê dez abas, paga dez. O `pre_carga.py` (06/12) já tirava do
clique o Excel do OneDrive; este módulo faz o mesmo para as leituras que vão à
rede DENTRO do Studio.

O CAMINHO
---------
    @pre_leitura.copia(300)          # no lugar de @st.cache_data(ttl=300)
    def carregar(): ...

    clique:   a cópia existe e não está suja → devolve a cópia (nunca espera)
              não existe, ou está suja        → lê agora (como antes)
    fundo:    uma thread por processo renova, de `intervalo` em `intervalo`,
              toda cópia usada nas últimas QUENTE_S; ao nascer (o deploy zera
              a memória) e às 6h de Brasília lê TODAS as leituras sem
              parâmetro, antes do primeiro clique.
    gravação: o `.clear()` de sempre (41 chamadas no `lancamentos` sozinho)
              SUJA a cópia — o próximo a ler, que é quem gravou, lê de novo
              e vê o que gravou. Ninguém mais espera.

ONDE RODA, E POR QUE NO STUDIO (medido em 29/12)
------------------------------------------------
O `pre_carga` foi para o serviço da TV porque abrir uma aba de 30 mil linhas
do Excel é CPU pura (5 a 7 s por aba). Aqui é o contrário: a leitura é REDE
(o Python solta o GIL enquanto espera), e a CPU é transformar a resposta em
linhas — medido: 1 mil linhas 3 ms, 5 mil 17 ms, 20 mil 83 ms. Com uma thread
fazendo SÓ isso sem parar, um clique de 4,6 ms foi a 11,6 ms (mediana; pior
caso 59 ms). A renovação de verdade é uma leitura a cada poucos segundos, não
um laço sem pausa. Railway, 30 dias: pico de 0,42 vCPU de 8.

O QUE A CÓPIA NÃO FAZ
---------------------
- Não troca uma cópia boa por VAZIA na renovação de fundo: quase todo leitor
  desta base engole o erro e devolve `[]`. Vazio depois de cheio é tratado
  como falha (a cópia antiga fica, e a tela diz de quando ela é) até repetir
  VAZIOS_PARA_ACEITAR vezes seguidas — aí é a planilha que ficou vazia mesmo.
- Não lê `st.session_state`: roda em thread (Forma 6). O auto-teste reprova,
  por AST, leitura de `session_state` em função decorada.
- Não devolve o MESMO objeto a dois chamadores: guarda em pickle e entrega uma
  cópia nova a cada chamada, como o `st.cache_data` — quem altera a lista que
  recebeu não altera a dos outros.
"""

import datetime as _dt
import functools
import os
import pickle
import threading
import time

FUSO = _dt.timezone(_dt.timedelta(hours=-3))
HORA_DA_MANHA = 6
# Cópia sem ninguém lendo há mais que isto (4h: a das 6h chega quente às 10h)
# deixa de ser renovada; se alguém
# voltar a ler depois de vencido o intervalo, lê na hora (como antes).
QUENTE_S = 4 * 3600
# Cópia com parâmetro sem uso há mais que isto sai da memória.
DESCARTE_S = 12 * 3600
VAZIOS_PARA_ACEITAR = 3
VOLTA_S = 15          # de quanto em quanto a thread olha o que venceu
# Renovação que falhou (429 da cota, Google fora, volta vazia) não tenta de
# novo na volta seguinte: espera 30 s, 60 s, 120 s… até o intervalo da
# leitura. Tentar a cada 15 s com a cota estourada só a manteria estourada.
ESPERA_APOS_ERRO_S = 30
# Entre duas leituras de fundo. A cota de leitura do Google é POR MINUTO e por
# usuário (a conta de serviço é UM usuário para o Studio inteiro): o
# aquecimento lê ~42 abas de uma vez, e sem pausa estouraria a cota — e quem
# clicasse naquele minuto esperaria o 429. Com 1,5 s: ~40 por minuto.
PAUSA_S = 1.5

# Os módulos que usam `@copia`. A thread os importa ao nascer, para ler antes
# do primeiro clique o que nenhuma tela importou ainda. O auto-teste reprova
# módulo que usa `@copia` e não está aqui, e nome aqui que não usa.
MODULOS = (
    "abonos", "ajustes", "assinaturas", "atividades", "auth", "bling_api", "cheques",
    "colaboradores", "colunas_config", "comprovantes", "consulta_anuncio",
    "custo_fixo", "estoque", "custo_real", "equipe_config", "fatura_ml", "favorecidos",
    "financeiro", "folha_salarial", "headcount", "lancamentos", "lembretes",
    "meta_gastos", "metas_config", "ml_ads", "nao_operacional",
    "ociosidade_ajuste", "placar_core", "produtos_grupos", "promocoes_ml", "relogio_ponto",
    "reserva_tela", "rhid_api", "saldos", "tabela_tributos", "triagem",
    "uso_ia", "visao_faturamento", "visao_geral",
)

# Verificadores que trocam a planilha por um duplo a cada cenário
# (`checar_tela`) ligam isto: a cópia de um cenário não pode servir o outro.
DESLIGADA = {"v": False}

_REGISTRO = []
_TRAVA = threading.RLock()
_ESTADO = {"thread": None, "aqueceu_no_dia": None}


def _agora():
    return time.time()


def _log(msg):
    """Uma linha no log do Railway (stdout). Só em TRANSIÇÃO — aquecimento,
    primeira falha, volta — nunca a cada volta de 15 s. Registro não derruba
    a leitura: erro aqui é engolido."""
    try:
        print(f"pré-leitura: {msg}", flush=True)
    except Exception:
        pass


def _hora(ts):
    return _dt.datetime.fromtimestamp(ts, FUSO).strftime("%H:%M")


def _vazio(v):
    try:
        return v is None or len(v) == 0
    except TypeError:
        return False


class Copia:
    """Uma leitura com cópia. Chama-se como a função; `.clear()` suja."""

    def __init__(self, fn, intervalo):
        self.fn = fn
        self.intervalo = float(intervalo)
        self.nome = f"{fn.__module__}.{fn.__qualname__}"
        self._entradas = {}
        self._travas = {}
        self._geracao = 0
        functools.update_wrapper(self, fn)

    # ── o clique ────────────────────────────────────────────────────────────
    def __call__(self, *a, **k):
        if DESLIGADA["v"]:
            return self.fn(*a, **k)
        try:
            ch = pickle.dumps((a, sorted(k.items())))
        except Exception:
            return self.fn(*a, **k)       # parâmetro que não vira chave: sem cópia
        agora = _agora()
        e = self._entradas.get(ch)
        if e is not None and self._serve(e, agora):
            e["usado_em"] = agora
            return pickle.loads(e["blob"])
        return self._ler_agora(ch, a, k)

    def _serve(self, e, agora):
        if e["sujo"]:
            return False
        if agora - e["lido_em"] < self.intervalo:
            return True
        # Vencida: só serve se há quem a renove (a thread viva) e ela está
        # quente. Sem thread (auto-teste, rotina das 3h15, Fim de Expediente)
        # o prazo vale como no `st.cache_data`.
        return renovando() and agora - e["usado_em"] < QUENTE_S

    def _ler_agora(self, ch, a, k):
        with _TRAVA:
            trava = self._travas.setdefault(ch, threading.Lock())
        with trava:
            # Outro clique pode ter lido enquanto este esperava: um só vai à rede.
            e = self._entradas.get(ch)
            if e is not None and self._serve(e, _agora()):
                e["usado_em"] = _agora()
                return pickle.loads(e["blob"])
            geracao = self._geracao
            v = self.fn(*a, **k)
            self._guardar(ch, a, k, v, geracao, fundo=False)
            return v

    def _guardar(self, ch, a, k, v, geracao, fundo):
        try:
            blob = pickle.dumps(v)
        except Exception:
            return
        agora = _agora()
        with _TRAVA:
            e = self._entradas.get(ch)
            if fundo and e is not None and _vazio(v) and not _vazio(pickle.loads(e["blob"])):
                e["vazios"] = e.get("vazios", 0) + 1
                if e["vazios"] < VAZIOS_PARA_ACEITAR:
                    e["erro"] = "a renovação voltou vazia; ficou a cópia anterior"
                    self._adiar(e, agora)
                    return
            if e is not None and e.get("falhas"):
                _log(f"{self.nome} voltou a renovar depois de {e['falhas']} falha(s)")
            novo = {"blob": blob, "lido_em": agora, "args": (a, k),
                    "usado_em": e["usado_em"] if (fundo and e) else agora,
                    "erro": "", "falhou_em": 0.0, "vazios": 0,
                    # Gravaram (`.clear()`) enquanto esta leitura estava na
                    # rede: ela pode ser de ANTES da gravação. Guarda, mas
                    # suja — o próximo lê de novo e vê o que foi gravado.
                    "sujo": geracao != self._geracao}
            self._entradas[ch] = novo

    # ── a gravação ──────────────────────────────────────────────────────────
    def clear(self):
        with _TRAVA:
            self._geracao += 1
            for e in self._entradas.values():
                e["sujo"] = True

    # ── o fundo ─────────────────────────────────────────────────────────────
    def renovar_vencidas(self, agora=None, pausa=0.0):
        """Renova o que venceu e está quente. Devolve quantas leu."""
        agora = _agora() if agora is None else agora
        n = 0
        for ch, e in list(self._entradas.items()):
            if agora - e["usado_em"] > DESCARTE_S and (e["args"][0] or e["args"][1]):
                with _TRAVA:
                    self._entradas.pop(ch, None)
                continue
            if agora - e["usado_em"] > QUENTE_S:
                continue
            # Suja (alguém gravou) também se renova: quem gravou e volta a ler
            # acha a cópia nova, em vez de esperar a rede.
            if not e["sujo"] and agora - e["lido_em"] < self.intervalo:
                continue
            if agora < e.get("tentar_em", 0.0):
                continue                  # falhou há pouco: espera a vez dela
            if self._renovar(ch, e) is None:
                continue                  # o clique já está lendo esta chave
            n += 1
            if pausa:
                time.sleep(pausa)
        return n

    def _renovar(self, ch, e):
        """True/False: renovou ou não. None: PULOU, porque um clique já está
        lendo esta chave (Operacional, 30/12: depois de um `.clear()` a thread
        renovava a entrada suja AO MESMO TEMPO que o clique a relia — duas
        leituras da mesma aba). A mesma trava do `_ler_agora`, sem esperar."""
        with _TRAVA:
            trava = self._travas.setdefault(ch, threading.Lock())
        if not trava.acquire(blocking=False):
            return None
        try:
            a, k = e["args"]
            geracao = self._geracao
            try:
                v = self.fn(*a, **k)
            except Exception as ex:
                with _TRAVA:
                    e["erro"] = f"{type(ex).__name__}: {str(ex)[:120]}"
                    self._adiar(e, _agora())
                return False
            self._guardar(ch, a, k, v, geracao, fundo=True)
            return not self._entradas.get(ch, {}).get("erro")
        finally:
            trava.release()

    def _adiar(self, e, agora):
        """A cópia anterior fica; a próxima tentativa espera, e a espera dobra."""
        e["falhou_em"] = agora
        e["falhas"] = e.get("falhas", 0) + 1
        if e["falhas"] == 1:
            # A tela passa a avisar a partir daqui: o log diz o mesmo, uma vez.
            _log(f"{self.nome} não renovou ({e.get('erro', '')[:120]}); "
                 f"fica a cópia de {_hora(e['lido_em'])} e a tela avisa")
        e["tentar_em"] = agora + min(self.intervalo,
                                     ESPERA_APOS_ERRO_S * 2 ** (e["falhas"] - 1))

    def aquecer(self):
        """Lê de novo a versão SEM parâmetro (ou pela primeira vez) e a deixa
        quente: quem chega às 8h acha a cópia das 6h renovada, e não fria."""
        ch = pickle.dumps(((), []))
        e = self._entradas.get(ch)
        self.erro_aquecer = ""
        try:
            if e is None:
                self._ler_agora(ch, (), {})
                ok = True
            else:
                ok = self._renovar(ch, e)
                if ok is None:
                    ok = True                     # pulou: o clique já lia
                elif not ok:
                    self.erro_aquecer = (self._entradas.get(ch) or {}).get("erro", "")
        except Exception as ex:
            # O motivo vai ao log do aquecimento (30/12): «1 falharam:
            # relogio_ponto._carregar_ponto_todos», sem o erro, não dizia o quê.
            self.erro_aquecer = f"{type(ex).__name__}: {str(ex)[:120]}"
            return False
        with _TRAVA:
            e = self._entradas.get(ch)
            if e is not None:
                e["usado_em"] = _agora()
        return ok

    def situacao(self, agora=None):
        """[{nome, lido_em, erro}] das cópias que estão sendo servidas com
        erro na última renovação — é o que a tela declara."""
        agora = _agora() if agora is None else agora
        fora = []
        for e in list(self._entradas.values()):
            if e.get("erro") and not e["sujo"] and agora - e["usado_em"] < QUENTE_S:
                fora.append({"nome": self.nome, "lido_em": e["lido_em"], "erro": e["erro"]})
        return fora


def copia(intervalo):
    """Decorador: `@pre_leitura.copia(300)` no lugar de `@st.cache_data(ttl=300)`."""
    def _dec(fn):
        c = Copia(fn, intervalo)
        with _TRAVA:
            _REGISTRO.append(c)
        return c
    return _dec


# ── A thread ─────────────────────────────────────────────────────────────────
def renovando():
    t = _ESTADO["thread"]
    return t is not None and t.is_alive()


def _sem_parametro(c):
    import inspect
    try:
        return not [p for p in inspect.signature(c.fn).parameters.values()
                    if p.default is inspect.Parameter.empty]
    except (TypeError, ValueError):
        return False


# LEITURAS COM PARÂMETRO QUE VALEM PARA TODOS (30/12). `aquecer_todas` só lê
# as @copia SEM parâmetro; as ações do Trello das telas de Metas, Placar e
# Apuração do mês têm janela (120 dias) e ficavam de fora — depois de todo
# deploy e na 1ª leitura do dia quem pagava ~100 s era o clique do dono
# (Apuração do mês, 78,8 s, «MISS completa (sem base (processo novo))»).
# Cada item: (módulo, função sem argumento que lê e guarda na memória).
AQUECER_TAMBEM = (("placar_core", "aquecer_acoes"),)


def aquecer_extras():
    """Lê os AQUECER_TAMBEM numa thread PRÓPRIA: a das ações do Trello leva
    ~100 s, e o laço da pré-leitura não pode ficar esse tempo sem renovar as
    outras cópias. Devolve a thread (ou None sem nada a ler)."""
    if os.environ.get("PRE_LEITURA_MODULOS") is not None or not AQUECER_TAMBEM:
        return None        # auto-teste do boot: leitor falso, sem rede

    def _rodar():
        import importlib
        for mod, fn in AQUECER_TAMBEM:
            t0 = _agora()
            try:
                n = getattr(importlib.import_module(mod), fn)()
                _log(f"aqueceu {mod}.{fn} ({n}) em {_agora() - t0:.1f} s")
            except Exception as e:
                _log(f"não aqueceu {mod}.{fn}: {type(e).__name__}: {str(e)[:120]}")
    t = threading.Thread(target=_rodar, daemon=True, name="pre-leitura-extras")
    t.start()
    return t


# ── AS CÓPIAS SOBREVIVEM AO DEPLOY (dono, 30/12) ─────────────────────────────
# «Se for para resolver um problema, tem que resolver todos.» Todo deploy troca
# o container e zerava as ~42 cópias da planilha (e as com parâmetro, como o
# custo fixo): até o aquecimento acabar, quem clicava esperava a rede. Agora
# todas são gravadas juntas num arquivo do Drive (`base_guardada.salvar_bytes`),
# por trás, de GUARDAR_FORA_A_CADA_S em GUARDAR_FORA_A_CADA_S, e o processo
# novo as carrega ANTES de aquecer: o clique é servido na hora, e a renovação
# de sempre troca cada cópia pela leitura nova logo em seguida.
#
# PICKLE ASSINADO. As cópias já são pickle na memória (DataFrame, set, chave em
# tupla não cabem em JSON). Um pickle aberto sem conferência executaria código
# de quem conseguisse gravar no Drive; por isso o arquivo leva um HMAC-SHA256
# com uma chave derivada do token do Trello (o mesmo segredo que o `pre_carga`
# já usa, nenhuma credencial nova). Assinatura que não confere: o arquivo é
# ignorado e nada é desempacotado. Sem token: nada é gravado nem lido.
ARQUIVO_FORA = "studio_copias_pre_leitura.bin"
GUARDAR_FORA_A_CADA_S = 600
_FORA = {"salvo_em": 0.0, "salvando": False, "carregou": False}


def _chave_fora():
    import hashlib
    import hmac
    try:
        import placar_core as _p
        tok = str(_p.TRELLO_TOKEN or "")
    except Exception:
        tok = ""
    return hmac.new(tok.encode(), b"copias_pre_leitura_v1", hashlib.sha256).digest() if tok else b""


def empacotar(chave):
    """bytes (assinatura + pickle.gz) de toda cópia limpa e sem erro, ou b""."""
    import gzip
    import hashlib
    import hmac
    if not chave:
        return b""
    copias = {}
    with _TRAVA:
        for c in _REGISTRO:
            ents = {ch: {"blob": e["blob"], "lido_em": e["lido_em"], "args": e["args"]}
                    for ch, e in c._entradas.items() if not e["sujo"] and not e.get("erro")}
            if ents:
                copias[c.nome] = ents
    corpo = gzip.compress(pickle.dumps({"v": 1, "copias": copias}))
    return hmac.new(chave, corpo, hashlib.sha256).digest() + corpo


def desempacotar(dados, chave):
    """{nome: {chave: entrada}}, ou None se a assinatura não confere (aí NADA
    é desempacotado) ou o formato é outro."""
    import gzip
    import hashlib
    import hmac
    if not chave or not dados or len(dados) < 33:
        return None
    assinatura, corpo = dados[:32], dados[32:]
    if not hmac.compare_digest(assinatura, hmac.new(chave, corpo, hashlib.sha256).digest()):
        return None
    try:
        d = pickle.loads(gzip.decompress(corpo))
    except Exception:
        return None
    return d.get("copias") if isinstance(d, dict) and d.get("v") == 1 else None


def carregar_de_fora(baixar=None, chave=None):
    """Põe nas cópias o que o processo anterior gravou. Não passa por cima do que
    este processo já leu. Devolve quantas entradas carregou."""
    chave = _chave_fora() if chave is None else chave
    if not chave:
        return 0
    if baixar is None:
        import base_guardada as _bg
        baixar = _bg.baixar_bytes
    t0 = _agora()
    dados, erro = baixar(ARQUIVO_FORA)
    copias = desempacotar(dados, chave) if not erro else None
    if copias is None:
        _log(f"cópias de fora: nenhuma carregada ({erro or 'assinatura ou formato não confere'})")
        return 0
    por_nome = {c.nome: c for c in _REGISTRO}
    n, agora = 0, _agora()
    with _TRAVA:
        for nome, ents in copias.items():
            c = por_nome.get(nome)
            if c is None:
                continue
            for ch, e in ents.items():
                if ch in c._entradas:
                    continue
                c._entradas[ch] = {"blob": e["blob"], "lido_em": e["lido_em"], "args": e["args"],
                                   "usado_em": agora, "erro": "", "falhou_em": 0.0,
                                   "vazios": 0, "sujo": False}
                n += 1
        _FORA["carregou"] = True
    _log(f"cópias de fora: {n} carregada(s) em {_agora() - t0:.1f} s")
    return n


def guardar_fora(salvar=None, chave=None, forcar=False):
    """Grava todas as cópias fora, numa thread; no máximo uma a cada
    GUARDAR_FORA_A_CADA_S. Devolve a thread, ou None."""
    chave = _chave_fora() if chave is None else chave
    if not chave:
        return None
    with _TRAVA:
        if _FORA["salvando"] or (not forcar and _agora() - _FORA["salvo_em"] < GUARDAR_FORA_A_CADA_S):
            return None
        _FORA["salvando"] = True
        _FORA["salvo_em"] = _agora()
    if salvar is None:
        import base_guardada as _bg
        salvar = _bg.salvar_bytes

    def _rodar():
        try:
            erro = salvar(ARQUIVO_FORA, empacotar(chave))
            if erro:
                _log(f"cópias de fora: não gravei ({erro})")
        except Exception as e:
            _log(f"cópias de fora: não gravei ({type(e).__name__})")
        finally:
            with _TRAVA:
                _FORA["salvando"] = False
    t = threading.Thread(target=_rodar, daemon=True, name="pre-leitura-fora")
    t.start()
    return t


def _importar_modulos():
    import importlib
    _env = os.environ.get("PRE_LEITURA_MODULOS")
    for m in (tuple(x for x in _env.split(",") if x) if _env is not None else MODULOS):
        try:
            importlib.import_module(m)
        except Exception:
            pass


def aquecer_todas(pausa=0.0):
    """Importa os módulos e lê toda leitura sem parâmetro. Devolve quantas."""
    import importlib
    # PRE_LEITURA_MODULOS: só o auto-teste do boot usa (um leitor falso, sem
    # planilha). Sem a variável, os de MODULOS.
    _env = os.environ.get("PRE_LEITURA_MODULOS")
    for m in (tuple(x for x in _env.split(",") if x) if _env is not None else MODULOS):
        try:
            importlib.import_module(m)
        except Exception:
            pass
    n, falhas, t0 = 0, [], _agora()
    for c in list(_REGISTRO):
        if not _sem_parametro(c):
            continue
        if c.aquecer():
            n += 1
        else:
            falhas.append(f"{c.nome} ({getattr(c, 'erro_aquecer', '') or 'sem motivo'})")
        if pausa:
            time.sleep(pausa)
    # A prova de que a thread aqueceu: sem esta linha o log do deploy não
    # distingue "aqueceu tudo" de "a thread nem nasceu" (30/12).
    _log(f"aqueceu {n} de {n + len(falhas)} leitura(s) em {_agora() - t0:.1f} s"
         + (f"; {len(falhas)} falharam: {', '.join(falhas[:5])}" if falhas else ""))
    return n


def _precisa_aquecer(agora_brt):
    dia = agora_brt.date()
    if _ESTADO["aqueceu_no_dia"] is None:
        return True                       # nasceu agora: o deploy zerou a memória
    return agora_brt.hour >= HORA_DA_MANHA and _ESTADO["aqueceu_no_dia"] != dia


class _SemAvisoDaThread:
    """O Streamlit avisa "missing ScriptRunContext" a cada `cache_data` lido
    fora de uma tela — e esta thread lê de 1,5 em 1,5 s. Só o aviso DELA sai
    do log; o de qualquer outra thread continua."""

    def filter(self, registro):
        return "pre-leitura" not in str(registro.getMessage())


def _calar_aviso_de_contexto():
    import logging
    for nome in ("streamlit.runtime.scriptrunner_utils.script_run_context",
                 "streamlit.runtime.scriptrunner.script_run_context"):
        lg = logging.getLogger(nome)
        if not any(isinstance(f, _SemAvisoDaThread) for f in lg.filters):
            lg.addFilter(_SemAvisoDaThread())


def ligar():
    """Liga a thread. Uma por processo; chamar de novo não abre outra. Quem
    liga é o `app.py` (o servidor), e não o `import`: os testes importam."""
    if os.environ.get("PRE_LEITURA", "").strip() == "0":
        return None
    with _TRAVA:
        if renovando():
            return _ESTADO["thread"]

        def _laco():
            while True:
                try:
                    agora_brt = _dt.datetime.now(FUSO)
                    if not _FORA["carregou"] and os.environ.get("PRE_LEITURA_MODULOS") is None:
                        # ANTES de aquecer: o deploy acabou de zerar a memória,
                        # e o clique tem de achar as cópias do processo anterior.
                        _importar_modulos()
                        carregar_de_fora()
                        _FORA["carregou"] = True
                    if _precisa_aquecer(agora_brt):
                        # ao nascer (deploy) e às 6h: TODAS, não só a vencida
                        _ESTADO["aqueceu_no_dia"] = agora_brt.date()
                        aquecer_extras()     # thread própria: não segura o laço
                        aquecer_todas(pausa=PAUSA_S)
                    for c in list(_REGISTRO):
                        c.renovar_vencidas(pausa=PAUSA_S)
                    if os.environ.get("PRE_LEITURA_MODULOS") is None:
                        guardar_fora()       # thread própria, de 10 em 10 min
                except Exception:
                    pass                  # o fundo nunca derruba ninguém
                time.sleep(VOLTA_S)
        _calar_aviso_de_contexto()
        t = threading.Thread(target=_laco, daemon=True, name="pre-leitura")
        _ESTADO["thread"] = t
        t.start()
        return t


def situacao():
    """Toda cópia servida depois de uma renovação que falhou."""
    fora = []
    for c in list(_REGISTRO):
        fora.extend(c.situacao())
    return fora


def aviso_da_tela(agora=None):
    """O texto que a tela mostra quando há cópia velha, ou "". Barato: varre a
    memória, nada de rede — roda a cada passada."""
    s = situacao()
    if not s:
        return ""
    mais_velha = min(x["lido_em"] for x in s)
    hora = _dt.datetime.fromtimestamp(mais_velha, FUSO).strftime("%H:%M")
    nomes = ", ".join(sorted({x["nome"].split(".")[0] for x in s})[:4])
    return (f"⚠️ Dados de {nomes} são de {hora}: a renovação automática falhou "
            f"({s[0]['erro'][:80]}). O próximo salvar lê de novo.")


# ── Conferência ──────────────────────────────────────────────────────────────
def funcoes_com_copia(raiz="."):
    """{módulo: [(função, lê session_state?)]} de toda função decorada com
    `pre_leitura.copia`, por AST."""
    import ast
    fora = {}
    for nome in sorted(os.listdir(raiz)):
        if not nome.endswith(".py") or nome.startswith("checar_") or nome == "pre_leitura.py":
            continue
        try:
            arv = ast.parse(open(os.path.join(raiz, nome), encoding="utf-8").read())
        except Exception:
            continue
        for n in ast.walk(arv):
            if isinstance(n, ast.FunctionDef) and any(
                    "pre_leitura" in ast.unparse(d) and "copia" in ast.unparse(d)
                    for d in n.decorator_list):
                fora.setdefault(nome[:-3], []).append(
                    (n.name, "session_state" in ast.unparse(n)))
    return fora


# Leitor da planilha com `st.cache_data` que NÃO passa pela cópia, e por quê.
# Leitor novo fora daqui reprova: o mecanismo vale para todas as abas.
SEM_COPIA = {
    "ml_api._todas": "os TOKENS do ML: a renovação do token grava a aba, e a "
                     "cópia de fundo não pode entregar token vencido",
    "shopee_api._todas": "os TOKENS da Shopee, pelo mesmo motivo",
}


def leitores_sem_copia(raiz="."):
    """["módulo.função"] de leitor com `st.cache_data` que lê a planilha
    (`get_all_records`/`get_all_values`) sem a cópia, fora de SEM_COPIA."""
    import ast
    fora = []
    for nome in sorted(os.listdir(raiz)):
        if not nome.endswith(".py") or nome.startswith("checar_"):
            continue
        try:
            arv = ast.parse(open(os.path.join(raiz, nome), encoding="utf-8").read())
        except Exception:
            continue
        for n in ast.walk(arv):
            if not (isinstance(n, ast.FunctionDef)
                    and any("cache_data" in ast.unparse(d) for d in n.decorator_list)):
                continue
            if any(isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                   and c.func.attr in ("get_all_records", "get_all_values")
                   for c in ast.walk(n)):
                q = f"{nome[:-3]}.{n.name}"
                if q not in SEM_COPIA:
                    fora.append(q)
    return fora


def ligada_antes_do_stop(caminho_app):
    """O `app.py` chama `pre_leitura.ligar()` ANTES do primeiro `st.stop()`?
    (Depois de um deploy com só a TV aberta, o script para antes do resto.)"""
    linhas = open(caminho_app, encoding="utf-8").read().splitlines()
    liga = next((i for i, l in enumerate(linhas)
                 if ".ligar()" in l and "pre" in l and not l.lstrip().startswith("#")), None)
    para = next((i for i, l in enumerate(linhas)
                 if "st.stop()" in l and not l.lstrip().startswith("#")), None)
    return liga is not None and (para is None or liga < para)


if __name__ == "__main__":
    import sys
    # Rodando como script, este arquivo é `__main__`; o `lancamentos` faria
    # `import pre_leitura` e ganharia OUTRO módulo — com outro relógio e outra
    # thread, e a cadeia real (12) mediria a cópia errada.
    sys.modules["pre_leitura"] = sys.modules["__main__"]
    falhas = 0

    def ok(nome, cond, detalhe=""):
        global falhas
        if not cond:
            falhas += 1
        print(("ok    " if cond else "FALHA ") + nome + (f"  {detalhe}" if detalhe and not cond else ""))

    _relogio = [1000.0]
    _agora_original = _agora
    globals()["_agora"] = lambda: _relogio[0]

    class _Viva:                       # a thread "viva", sem thread de verdade
        def is_alive(self):
            return True

    _fonte = {"linhas": [1, 2, 3]}
    _leituras = []

    @copia(300)
    def _ler_t():
        _leituras.append(1)
        return list(_fonte["linhas"])

    # 1. o clique não vai à rede enquanto a cópia vale
    _ler_t(); _ler_t()
    ok("duas leituras dentro do prazo: UMA ida à fonte", len(_leituras) == 1)
    # 2. quem recebe a lista e a altera não altera a dos outros
    _r = _ler_t(); _r.append(99)
    ok("a cópia entregue é nova a cada chamada", 99 not in _ler_t())
    # 3. sem thread, vencido o prazo, lê na hora (como o st.cache_data)
    _relogio[0] += 301
    _ler_t()
    ok("sem quem renove, vencido o prazo lê de novo", len(_leituras) == 2)
    # 4. com a thread viva e a cópia quente, o clique NUNCA espera
    _ESTADO["thread"] = _Viva()
    _relogio[0] += 301
    _antes = len(_leituras)
    _ler_t()
    ok("com a renovação ligada, vencida e quente: o clique lê a cópia", len(_leituras) == _antes)
    _ler_t.renovar_vencidas()
    ok("a renovação de fundo lê a fonte uma vez", len(_leituras) == _antes + 1)
    # 5. gravou → .clear() → quem gravou vê o que gravou
    _fonte["linhas"] = [1, 2, 3, 4]
    _ler_t.clear()
    ok("depois do .clear(), a próxima leitura vê a gravação", _ler_t() == [1, 2, 3, 4])
    # 6. a gravação no MEIO da renovação de fundo: a renovação traz o dado de
    #    antes; a cópia tem de ficar suja, e a leitura seguinte, certa.
    _relogio[0] += 301

    def _ler_no_meio():
        _r = list(_fonte["linhas"])
        _fonte["linhas"] = _r + [5]       # outra pessoa grava enquanto a leitura viaja
        _ler_t.clear()
        return _r
    _fn_orig = _ler_t.fn
    _ler_t.fn = _ler_no_meio
    _ler_t.renovar_vencidas()
    _ler_t.fn = _fn_orig
    ok("gravação durante a renovação: a leitura seguinte traz a gravação",
       _ler_t() == [1, 2, 3, 4, 5], str(_ler_t()))
    # 7. a renovação que volta vazia não apaga a cópia cheia, e se declara
    _relogio[0] += 301
    _fonte["linhas"] = []
    _ler_t.renovar_vencidas()
    ok("renovação vazia depois de cheia: fica a cópia anterior", _ler_t() == [1, 2, 3, 4, 5])
    ok("e a tela declara de quando ela é", "renovação automática falhou" in aviso_da_tela())
    for _ in range(VAZIOS_PARA_ACEITAR):
        _relogio[0] += 301
        _ler_t.renovar_vencidas()
    ok(f"{VAZIOS_PARA_ACEITAR} vazias seguidas: a planilha esvaziou mesmo", _ler_t() == [])
    ok("aceita a vazia, o aviso some", aviso_da_tela() == "")
    # 8. erro na renovação: fica a cópia, com aviso
    _fonte["linhas"] = [7]
    _ler_t.clear(); _ler_t()
    _relogio[0] += 301

    def _quebra():
        raise ConnectionError("Google fora")
    _ler_t.fn = _quebra
    _ler_t.renovar_vencidas()
    _ler_t.fn = _fn_orig
    ok("renovação com erro: o clique segue com a cópia", _ler_t() == [7])
    ok("e a tela diz o erro", "Google fora" in aviso_da_tela(), aviso_da_tela())
    _quebras = []

    def _quebra_conta():
        _quebras.append(1)
        raise ConnectionError("APIError 429 quota")
    _relogio[0] += 301                    # passa a espera da falha anterior
    _ler_t._entradas[next(iter(_ler_t._entradas))]["falhas"] = 0
    _ler_t.fn = _quebra_conta
    _ler_t.renovar_vencidas(); _relogio[0] += VOLTA_S; _ler_t.renovar_vencidas()
    ok("429 na renovação: a volta seguinte NÃO tenta de novo (espera)", len(_quebras) == 1,
       str(len(_quebras)))
    _relogio[0] += ESPERA_APOS_ERRO_S * 2 + 1
    _ler_t.renovar_vencidas()
    ok("passada a espera, tenta de novo", len(_quebras) == 2)
    _relogio[0] += ESPERA_APOS_ERRO_S * 2 - 1       # a 2ª espera é o dobro (60 s): ainda não
    _ler_t.renovar_vencidas()
    _ainda_nao = len(_quebras) == 2
    _relogio[0] += 2
    _ler_t.renovar_vencidas()
    ok("e a espera dobra a cada falha seguida", _ainda_nao and len(_quebras) == 3, str(len(_quebras)))
    ok("com o 429 repetido, a cópia anterior continua", _ler_t() == [7])
    _ler_t.fn = _fn_orig
    # 9. dois cliques na mesma leitura que ainda não tem cópia: UMA ida à fonte
    import threading as _th
    _lentas = []

    @copia(300)
    def _lenta_t():
        _lentas.append(1)
        time.sleep(0.2)
        return [1]
    _ts = [_th.Thread(target=_lenta_t) for _ in range(2)]
    [t.start() for t in _ts]; [t.join() for t in _ts]
    ok("dois cliques ao mesmo tempo: uma ida à fonte", len(_lentas) == 1, str(len(_lentas)))
    # 9b. o aquecimento do deploy lendo uma aba lenta (A) não segura o
    #     clique numa aba que ainda não tem cópia (B): B lê direto, na hora.
    @copia(300)
    def _aba_a_t():
        time.sleep(2.0)            # folga larga: a conferência roda com a máquina cheia
        return [1]

    @copia(300)
    def _aba_b_t():
        return [2]
    _aq = _th.Thread(target=_aba_a_t.aquecer)
    _aq.start(); time.sleep(0.1)
    _t0 = time.perf_counter(); _aba_b_t(); _dt_b = time.perf_counter() - _t0
    _aq.join()
    ok("aquecendo outra aba, o clique na aba sem cópia lê direto (não espera a fila)",
       _dt_b < 1.0, f"{_dt_b:.2f}s")
    # 10. desligada (checar_tela): passa direto
    DESLIGADA["v"] = True
    _antes = len(_leituras)
    _ler_t(); _ler_t()
    DESLIGADA["v"] = False
    ok("desligada, lê a fonte toda vez", len(_leituras) == _antes + 2)
    # 11. a manhã: aquecer relê a cópia que existe e a deixa quente
    _fonte["linhas"] = [8]
    _antes = len(_leituras)
    _ler_t.aquecer()
    ok("às 6h a cópia existente é relida", len(_leituras) == _antes + 1 and _ler_t() == [8])
    _ESTADO["aqueceu_no_dia"] = None
    ok("ao nascer (deploy) precisa aquecer", _precisa_aquecer(_dt.datetime(2026, 12, 29, 3, 0, tzinfo=FUSO)))
    _ESTADO["aqueceu_no_dia"] = _dt.date(2026, 12, 28)
    ok("às 5h59 do dia seguinte ainda não", not _precisa_aquecer(_dt.datetime(2026, 12, 29, 5, 59, tzinfo=FUSO)))
    ok("às 6h sim", _precisa_aquecer(_dt.datetime(2026, 12, 29, 6, 0, tzinfo=FUSO)))
    _ESTADO["aqueceu_no_dia"] = _dt.date(2026, 12, 29)
    ok("e uma vez só no dia", not _precisa_aquecer(_dt.datetime(2026, 12, 29, 9, 0, tzinfo=FUSO)))

    # 12. A CADEIA REAL (Forma 7) e o nome real (Regra 13): o `lancamentos`
    #     de verdade, com a aba falsa. Duas pessoas gravam 3 lançamentos, com
    #     a renovação de fundo no meio; quem gravou vê os 3 na hora.
    import lancamentos as _lc

    class _AbaT:
        def __init__(self):
            self.linhas = []
        def get_all_records(self):
            return [dict(zip(_lc.COLUNAS, l)) for l in self.linhas]
        def append_rows(self, linhas, **k):
            self.linhas.extend(linhas)
    _aba_t = _AbaT()
    _aba_orig = _lc._aba
    _lc._aba = lambda: _aba_t
    try:
        _lc.carregar.clear()
        ok("cadeia real: o lancamentos.carregar é uma cópia renovada",
           isinstance(_lc.carregar, Copia))
        ok("cadeia real: começa vazio", _lc.carregar() == [])

        def _grava(desc, seq):
            _lc.gravar([{"data": "2026-12-29", "descricao": desc, "valor": -10.0 - seq,
                         "tipo": "saida"}], conta="itau", usuario=f"p{seq % 2}")
        _grava("Porta 2 Relógio + Jóias", 1)
        _lc.carregar()
        _relogio[0] += 301
        # A renovação de fundo lê a aba; NO MEIO dessa leitura (depois de a
        # aba responder, antes de a cópia ser guardada) a pessoa 2 grava. É o
        # pior instante: a renovação traz o dado de antes da gravação.
        _ler_orig = _AbaT.get_all_records
        _no_meio = []

        def _ler_e_alguem_grava(self):
            r = _ler_orig(self)
            if not _no_meio:
                _no_meio.append(1)
                _grava("Porta 2 Relógio + Jóias (P/M)", 2)
            return r
        _AbaT.get_all_records = _ler_e_alguem_grava
        _lc.carregar.renovar_vencidas()
        _AbaT.get_all_records = _ler_orig
        ok("cadeia real: a gravação aconteceu no meio da renovação", bool(_no_meio))
        _grava("Caneca (P) + tampa", 3)
        _vistos = sorted(l["descricao"] for l in _lc.carregar())
        ok("cadeia real: 3 gravações de 2 pessoas com a renovação no meio, as 3 aparecem",
           _vistos == sorted(["Porta 2 Relógio + Jóias", "Porta 2 Relógio + Jóias (P/M)",
                              "Caneca (P) + tampa"]), str(_vistos))
        import caches as _cc
        _lc.carregar()
        _cc.limpar_metas()
        _fn_l = _lc.carregar
        ok("caches reconhece a cópia como cache", _cc._eh_cache(_fn_l))
    finally:
        _lc._aba = _aba_orig
        _lc.carregar.clear()

    # 14. O LOG (30/12): o deploy tem de provar que a thread aqueceu, e a
    #     primeira falha de uma cópia tem de chegar ao log uma vez só.
    import contextlib as _ctx
    import io as _io
    _buf = _io.StringIO()
    with _ctx.redirect_stdout(_buf):
        _log("teste")
    ok("o log sai no stdout (o Railway lê)", _buf.getvalue() == "pré-leitura: teste\n",
       repr(_buf.getvalue()))
    _linhas_log = []
    _log_orig = _log
    globals()["_log"] = _linhas_log.append
    _reg_orig, _mod_orig = list(_REGISTRO), MODULOS
    try:
        _fonte_boa = {"v": [1]}

        @copia(300)
        def _boa_t():
            return list(_fonte_boa["v"])

        @copia(300)
        def _ruim_t():
            raise ConnectionError("APIError 503 Porta 2 Relógio + Jóias")
        _boa_t()                                  # já tem cópia: o aquecer RENOVA
        _REGISTRO[:] = [_boa_t, _ruim_t]
        globals()["MODULOS"] = ()                 # nada de importar leitor de verdade
        aquecer_todas()
        _aq = [l for l in _linhas_log if l.startswith("aqueceu")]
        ok("o aquecimento escreve UMA linha no log", len(_aq) == 1, str(_linhas_log))
        ok("e ela conta quem aqueceu e quem falhou, pelo nome",
           bool(_aq) and _aq[0].startswith("aqueceu 1 de 2") and "_ruim_t" in _aq[0],
           str(_aq))
        ok("e diz POR QUE falhou (o erro da 1ª leitura), com o nome real intacto",
           bool(_aq) and "_ruim_t (ConnectionError: APIError 503 Porta 2 Relógio + Jóias)" in _aq[0],
           str(_aq))
        # a renovação que falha dentro do aquecer conta como falha
        _linhas_log.clear()
        _relogio[0] += 301

        def _boa_quebra():
            raise ConnectionError("Google fora")
        _boa_t.fn = _boa_quebra
        aquecer_todas()
        _aq = [l for l in _linhas_log if l.startswith("aqueceu")]
        ok("renovação que falha no aquecimento entra como falha",
           bool(_aq) and _aq[0].startswith("aqueceu 0 de 2"), str(_linhas_log))
        ok("e o motivo da renovação também vai na linha",
           bool(_aq) and "_boa_t (ConnectionError: Google fora)" in _aq[0], str(_aq))
        _nao = [l for l in _linhas_log if "não renovou" in l]
        ok("a 1ª falha de uma cópia vai ao log, com o erro e a hora da cópia",
           len(_nao) == 1 and "Google fora" in _nao[0] and "_boa_t" in _nao[0], str(_linhas_log))
        _linhas_log.clear()
        _relogio[0] += 301
        _boa_t.renovar_vencidas()
        ok("a 2ª falha seguida NÃO repete a linha (o laço roda de 15 em 15 s)",
           not [l for l in _linhas_log if "não renovou" in l], str(_linhas_log))
        _boa_t.fn = lambda: [2]
        _relogio[0] += 301
        _boa_t.renovar_vencidas()
        ok("quando volta a renovar, o log diz", any("voltou a renovar depois de 2" in l
                                                   for l in _linhas_log), str(_linhas_log))
        _linhas_log.clear()
        _relogio[0] += 301
        _boa_t.renovar_vencidas()
        ok("renovação normal não escreve nada", _linhas_log == [], str(_linhas_log))
    finally:
        globals()["_log"] = _log_orig
        globals()["MODULOS"] = _mod_orig
        _REGISTRO[:] = _reg_orig

    # 15. NO BOOT (Triagem, 30/12): o `app.py` só roda quando alguém abre uma
    #     sessão; depois do deploy das 03:02 o log não tinha «aqueceu». Um
    #     processo NOVO do servidor, SEM nenhuma sessão, tem de aquecer sozinho.
    #     É o servidor de verdade (servidor.py → streamlit run), com um leitor
    #     falso no lugar da planilha, num diretório sem secrets.
    import socket as _so
    import subprocess as _sp
    import tempfile as _tf
    import urllib.request as _ur
    _raiz_b = os.path.dirname(os.path.abspath(__file__))
    _proc_b = open(os.path.join(_raiz_b, "Procfile"), encoding="utf-8").read()
    _web = next((l for l in _proc_b.splitlines() if l.startswith("web:")), "")
    ok("o Procfile sobe o Studio por servidor.py (e não direto pelo streamlit run)",
       "python servidor.py app.py" in _web and "streamlit run" not in _web, _web[-160:])
    import servidor as _srv
    ok("o servidor liga a pré-leitura e a vigia do estoque no boot",
       ("pre_leitura", "ligar") in _srv.NO_BOOT and ("estoque", "vigiar_fila") in _srv.NO_BOOT,
       str(_srv.NO_BOOT))
    with _tf.TemporaryDirectory() as _tmp:
        with open(os.path.join(_tmp, "app_falso.py"), "w") as f:
            f.write("import streamlit as st\nst.write('ok')\n")
        with open(os.path.join(_tmp, "leitor_falso.py"), "w") as f:
            f.write("import pre_leitura\n\n@pre_leitura.copia(300)\n"
                    "def ler():\n    return ['Porta 2 Relógio + Jóias']\n")
        _s = _so.socket(); _s.bind(("127.0.0.1", 0)); _porta = _s.getsockname()[1]; _s.close()
        _env = dict(os.environ, PRE_LEITURA_MODULOS="leitor_falso",
                    SERVIDOR_BOOT="pre_leitura.ligar",
                    PYTHONPATH=_tmp + os.pathsep + _raiz_b, PYTHONUNBUFFERED="1")
        _env.pop("PRE_LEITURA", None)
        _log_b = os.path.join(_tmp, "srv.log")
        with open(_log_b, "w") as _fl:
            _p = _sp.Popen([sys.executable, os.path.join(_raiz_b, "servidor.py"),
                            os.path.join(_tmp, "app_falso.py"), "--server.port", str(_porta),
                            "--server.address", "127.0.0.1", "--server.headless", "true",
                            "--browser.gatherUsageStats", "false"],
                           cwd=_tmp, env=_env, stdout=_fl, stderr=_sp.STDOUT)
        _t0b = time.time(); _no_ar = False; _saida = ""
        try:
            while time.time() - _t0b < 40:
                time.sleep(0.5)
                _saida = open(_log_b, encoding="utf-8", errors="replace").read()
                if not _no_ar:
                    try:
                        _no_ar = _ur.urlopen(f"http://127.0.0.1:{_porta}/_stcore/health",
                                             timeout=2).status == 200
                    except Exception:
                        pass
                if _no_ar and "pré-leitura: aqueceu" in _saida:
                    break
        finally:
            _p.terminate()
            try:
                _p.wait(10)
            except Exception:
                _p.kill()
        ok("o servidor de verdade subiu (health 200)", _no_ar, _saida[-300:])
        ok("processo novo, nenhuma sessão aberta: o log diz «aqueceu 1 de 1»",
           "pré-leitura: aqueceu 1 de 1" in _saida, _saida[-400:])
        ok("as threads ligam com o runtime do Streamlit já no ar (config com as flags)",
           "servidor: no boot (runtime no ar)" in _saida, _saida[-400:])

    # 13. as guardas do repositório
    _raiz_t = os.path.dirname(os.path.abspath(__file__))
    _usos = funcoes_com_copia(_raiz_t)
    ok("toda leitura com cópia está em MODULOS (a thread a lê ao nascer)",
       set(_usos) <= set(MODULOS), str(sorted(set(_usos) - set(MODULOS))))
    ok("nenhum nome em MODULOS sobrou", set(MODULOS) <= set(_usos),
       str(sorted(set(MODULOS) - set(_usos))))
    _ss = [f"{m}.{f}" for m, fs in _usos.items() for f, lê in fs if lê]
    ok("nenhuma leitura com cópia lê st.session_state (roda em thread)", not _ss, str(_ss))

    _faltam_c = leitores_sem_copia(_raiz_t)
    ok("todo leitor da planilha com cache passa pela cópia (ou está em SEM_COPIA)",
       not _faltam_c, str(_faltam_c))
    ok("nenhuma isenção sobrou", all(
        q.split(".")[0] + ".py" in os.listdir(_raiz_t) for q in SEM_COPIA))
    ok("o app.py liga a renovação antes do primeiro st.stop()",
       ligada_antes_do_stop(os.path.join(_raiz_t, "app.py")))

    globals()["_agora"] = _agora_original
    _ESTADO["thread"] = None

    # 15. OS EXTRAS (30/12): leitura com parâmetro que vale para todos (as
    #     ações do Trello das telas) também nasce no boot e às 6h, numa thread
    #     própria, e cada uma deixa a sua linha no log.
    import types as _ty
    _mod_x = _ty.ModuleType("_extras_falso")
    _lidas_x = []
    _mod_x.aquecer_ok = lambda: (_lidas_x.append("ok"), 7)[1]

    def _explode():
        raise TimeoutError("Trello não respondeu")
    _mod_x.aquecer_ruim = _explode
    sys.modules["_extras_falso"] = _mod_x
    _ext_orig, _env_x = AQUECER_TAMBEM, os.environ.pop("PRE_LEITURA_MODULOS", None)
    _log_x = []
    _log_orig_x = globals()["_log"]
    globals()["_log"] = _log_x.append
    try:
        globals()["AQUECER_TAMBEM"] = (("_extras_falso", "aquecer_ruim"), ("_extras_falso", "aquecer_ok"))
        _t_x = aquecer_extras()
        _t_x.join(5)
        ok("extras: rodam numa thread própria, e um que explode não impede o seguinte",
           _t_x is not threading.current_thread() and _lidas_x == ["ok"])
        ok("extras: cada um deixa a sua linha no log, com o motivo de quem falhou",
           any("aqueceu _extras_falso.aquecer_ok (7)" in l for l in _log_x)
           and any("não aqueceu _extras_falso.aquecer_ruim: TimeoutError" in l for l in _log_x),
           str(_log_x))
        os.environ["PRE_LEITURA_MODULOS"] = ""
        ok("extras: no auto-teste do boot (leitor falso) não vão à rede", aquecer_extras() is None)
    finally:
        globals()["AQUECER_TAMBEM"] = _ext_orig
        globals()["_log"] = _log_orig_x
        os.environ.pop("PRE_LEITURA_MODULOS", None)
        if _env_x is not None:
            os.environ["PRE_LEITURA_MODULOS"] = _env_x
    ok("as ações do Trello das telas estão nos extras",
       ("placar_core", "aquecer_acoes") in AQUECER_TAMBEM)
    import ast as _ast_x
    import inspect as _insp_x
    import textwrap as _tw_x
    _chamadas_laco = [n.func.id for n in _ast_x.walk(_ast_x.parse(_tw_x.dedent(_insp_x.getsource(ligar))))
                      if isinstance(n, _ast_x.Call) and isinstance(n.func, _ast_x.Name)]
    ok("o laço chama aquecer_extras no boot e às 6h, junto do aquecer_todas",
       "aquecer_extras" in _chamadas_laco and "aquecer_todas" in _chamadas_laco)

    # 16. AS CÓPIAS SOBREVIVEM AO DEPLOY (30/12): o processo anterior grava,
    #     o novo carrega ANTES de aquecer, e o clique é servido na hora.
    import pandas as _pd_f
    _reg_f = list(_REGISTRO)
    _REGISTRO[:] = []
    _lidas_f = []

    @copia(300)
    def _aba_f():
        _lidas_f.append(1)
        return _pd_f.DataFrame([{"produto": "Porta 2 Relógio + Jóias (P/M)", "qtd": 3}])

    @copia(300)
    def _custo_fixo_f(aba):
        _lidas_f.append(aba)
        return {("Aluguel", 12): 4500.0, "ocultas": {"x"}}
    _aba_f()
    _custo_fixo_f("custo_fixo")
    _chave_t = b"k" * 32
    _arquivo = {}
    _thread_viva = threading.Thread(target=lambda: time.sleep(3), daemon=True)
    try:
        _FORA.update({"salvo_em": 0.0, "salvando": False})
        _t_g = guardar_fora(salvar=lambda nome, dados: _arquivo.update({nome: dados}) or "",
                            chave=_chave_t)
        _t_g.join(5)
        ok("fora: grava UM arquivo com todas as cópias (com e sem parâmetro)",
           list(_arquivo) == [ARQUIVO_FORA] and len(desempacotar(_arquivo[ARQUIVO_FORA], _chave_t)) == 2)
        ok("fora: no máximo uma gravação a cada 10 min",
           guardar_fora(salvar=lambda n, d: "", chave=_chave_t) is None)
        # O DEPLOY: memória zerada, mesmas funções registradas.
        for _c in _REGISTRO:
            _c._entradas.clear()
        _lidas_f.clear()
        _n_f = carregar_de_fora(baixar=lambda nome: (_arquivo.get(nome, b""), ""), chave=_chave_t)
        _ESTADO["thread"] = _thread_viva
        _thread_viva.start()
        _df_f = _aba_f()
        _cf_f = _custo_fixo_f("custo_fixo")
        ok(f"fora: o processo novo carrega as cópias ({_n_f}) e o clique não vai à rede",
           _n_f == 2 and _lidas_f == [])
        ok("fora: DataFrame, chave em tupla e set voltam iguais (o nome real com «+ ( ) /»)",
           _df_f.iloc[0]["produto"] == "Porta 2 Relógio + Jóias (P/M)"
           and _cf_f[("Aluguel", 12)] == 4500.0 and _cf_f["ocultas"] == {"x"})
        _ruim = bytearray(_arquivo[ARQUIVO_FORA])
        _ruim[-1] ^= 0xFF
        ok("fora: arquivo adulterado não é desempacotado (nada de pickle sem assinatura)",
           desempacotar(bytes(_ruim), _chave_t) is None
           and desempacotar(_arquivo[ARQUIVO_FORA], b"z" * 32) is None)
        for _c in _REGISTRO:
            _c._entradas.clear()
        ok("fora: sem chave (sem token do Trello) nada é lido nem gravado",
           carregar_de_fora(baixar=lambda n: (b"x" * 99, ""), chave=b"") == 0
           and guardar_fora(salvar=lambda n, d: "", chave=b"", forcar=True) is None)
        _aba_f()
        _antes_f = len(_lidas_f)
        carregar_de_fora(baixar=lambda nome: (_arquivo.get(nome, b""), ""), chave=_chave_t)
        ok("fora: o que este processo JÁ leu não é trocado pelo de fora",
           len(_aba_f._entradas) == 1 and len(_lidas_f) == _antes_f)
    finally:
        _REGISTRO[:] = _reg_f
        _ESTADO["thread"] = None
        _FORA.update({"salvo_em": 0.0, "salvando": False, "carregou": False})
    _src_laco = _insp_x.getsource(ligar)
    ok("o laço carrega as cópias de fora ANTES de aquecer, e grava depois de renovar",
       "carregar_de_fora()" in _src_laco and "guardar_fora()" in _src_laco
       and _src_laco.index("carregar_de_fora()") < _src_laco.index("aquecer_todas(")
       < _src_laco.index("guardar_fora()"))
    # UMA LEITURA POR CHAVE (Operacional, 30/12): depois de um `.clear()`, o
    # clique relendo e a thread renovando a mesma chave liam a aba DUAS vezes.
    # A repro dele: ler de 0,5 s; c(); c.clear(); c() numa thread; 0,1 s depois
    # renovar_vencidas() → 3 leituras. O certo são 2, e a thread conta 0.
    import threading as _th_t
    import time as _tm_t
    _n_lt = []

    def _lenta():
        _n_lt.append(1)
        _tm_t.sleep(0.5)
        return len(_n_lt)
    _reg_lt = list(_REGISTRO)
    try:
        _c_lt = Copia(_lenta, 600)
        _c_lt()
        _c_lt.clear()
        _t_lt = _th_t.Thread(target=_c_lt)
        _t_lt.start()
        _tm_t.sleep(0.1)
        _ren_lt = _c_lt.renovar_vencidas()
        _t_lt.join()
        ok("um clique e a renovação na MESMA chave: uma leitura só (a thread pula)",
           len(_n_lt) == 2 and _ren_lt == 0, f"{len(_n_lt)} leituras, renovou {_ren_lt}")
    finally:
        _REGISTRO[:] = _reg_lt
    print(f"\nfalhas: {falhas}")
    sys.exit(1 if falhas else 0)
