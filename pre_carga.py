"""pre_carga.py — as abas do Excel prontas ANTES do clique.

POR QUE EXISTE (dono, 06/12)
----------------------------
«Hoje a gente clica e tem que esperar a tela carregar.» Toda aba do Controle
MS que uma tela pede custa baixar o arquivo de 12 MB do OneDrive e abrir a
aba — medido: de 5 a 7 s por aba, A CADA leitura, porque o arquivo é aberto
de novo para cada aba (`controle_ms._ler_direto`).

ONDE RODA, E POR QUE NÃO NO STUDIO
----------------------------------
A leitura em segundo plano roda no SERVIÇO DA TV (`tv_servico.py`), que tem
container próprio. Dentro do container do Studio isso já foi tentado com a
TV e caía em cima de quem trabalhava — «Reconectando ao servidor» —, três
vezes (ver o topo de `tv_servico.py`). Abrir uma aba de 30 mil linhas é CPU
pura, e CPU dividida com o Studio é espera de quem clica.

O CAMINHO
---------
    serviço da TV, a cada 15 min:
        baixa o arquivo inteiro → abre cada aba UMA vez → grava cada aba
        pronta em _pre_carga/ (fora do static/, que é público)
    Studio, ao ler uma aba (`controle_ms.ler`):
        pergunta ao serviço se há cópia (no máximo uma vez por minuto) →
        baixa só a aba pedida, já pronta → guarda na memória até a próxima
        cópia. Sem cópia válida, lê como antes — nunca fica sem dado.

O Excel vem SEMPRE inteiro: o OneDrive entrega o arquivo, não um trecho, e a
aba só se lê abrindo o arquivo. Ler «da última linha para baixo» não existe
para ele — a economia aqui é tirar a leitura do clique, e não encurtá-la.

A SENHA
-------
As abas são o financeiro da empresa, e o serviço da TV é público. Cada pedido
leva uma senha derivada do token do Trello, que os dois serviços já têm —
nenhuma credencial nova para cadastrar. Sem token, a pré-carga fica
desligada e o Studio lê como antes.
"""

import datetime as _dt
import gzip
import hashlib
import hmac
import json
import os
import re
import threading
import time

INTERVALO_SEG = 15 * 60
# Cópia mais velha que isto é serviço parado: melhor ler daqui do que mostrar
# número de uma hora atrás como se fosse de agora.
IDADE_MAX_MIN = 45
# De quanto em quanto o Studio pergunta se há cópia nova. Uma pergunta por
# minuto por processo, e não uma por tecla: `ler` roda dentro do desenho.
CONSULTA_SEG = 60
TIMEOUT_MANIFESTO = 3
TIMEOUT_ABA = 20
CABECALHO = "X-Pre-Carga"
ROTA = "/pre/"
MANIFESTO = "manifesto.json"

_RAIZ_PRE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(_RAIZ_PRE, "_pre_carga")
_NOME_VALIDO = re.compile(r"^(manifesto\.json|[0-9a-f]{32}\.json\.gz)$")


# ── A senha ──────────────────────────────────────────────────────────────────
_SENHA = {"v": None}


def senha():
    """A senha dos pedidos, ou "" (pré-carga desligada). Pura sobre o token."""
    if os.environ.get("PRE_CARGA", "").strip() == "0":
        return ""
    if _SENHA["v"] is None:
        try:
            import placar_core as _p
            tok = str(_p.TRELLO_TOKEN or "")
        except Exception:
            tok = ""
        _SENHA["v"] = senha_de(tok)
    return _SENHA["v"]


def senha_de(token):
    """HMAC do token: quem vê a senha não fica sabendo o token do Trello."""
    token = str(token or "")
    if not token:
        return ""
    return hmac.new(token.encode(), b"pre_carga_v1", hashlib.sha256).hexdigest()


def nome_do_arquivo(aba):
    """O nome em disco de uma aba: hash, e nunca o nome da aba — assim o
    caminho do pedido não carrega acento, espaço nem barra."""
    return hashlib.sha256(str(aba).encode("utf-8")).hexdigest()[:32] + ".json.gz"


# ── A cópia, valor a valor ───────────────────────────────────────────────────
# JSON com etiqueta de tipo, e não pickle: pickle de rede executa código. As
# etiquetas devolvem EXATAMENTE o que o openpyxl entregou — data continua
# data, e o DataFrame do Studio sai igual ao da leitura direta.
def _cod(v):
    if v is None or isinstance(v, (str, bool, int, float)):
        return v
    if isinstance(v, _dt.datetime):
        return {"$dt": v.isoformat()}
    if isinstance(v, _dt.date):
        return {"$d": v.isoformat()}
    if isinstance(v, _dt.time):
        return {"$t": v.isoformat()}
    if isinstance(v, _dt.timedelta):
        return {"$td": [v.days, v.seconds, v.microseconds]}
    # Tipo que não sei devolver igual: a aba não vira cópia, e o Studio lê
    # direto. Melhor lento e certo que rápido e diferente.
    raise TypeError(f"valor de tipo {type(v).__name__} na aba")


def _dec(v):
    if isinstance(v, dict) and len(v) == 1:
        (k, x), = v.items()
        if k == "$dt":
            return _dt.datetime.fromisoformat(x)
        if k == "$d":
            return _dt.date.fromisoformat(x)
        if k == "$t":
            return _dt.time.fromisoformat(x)
        if k == "$td":
            return _dt.timedelta(days=x[0], seconds=x[1], microseconds=x[2])
    return v


def empacotar(cabecalho, linhas):
    corpo = {"cabecalho": list(cabecalho or []),
             "linhas": [[_cod(v) for v in l] for l in linhas]}
    return gzip.compress(json.dumps(corpo, ensure_ascii=False).encode("utf-8"), 6)


def desempacotar(dados):
    corpo = json.loads(gzip.decompress(dados).decode("utf-8"))
    return (corpo.get("cabecalho") or None,
            [tuple(_dec(v) for v in l) for l in corpo.get("linhas") or []])


# ── O lado do serviço da TV ──────────────────────────────────────────────────
def _gravar(caminho, dados):
    """Grava inteiro ou não grava: quem pede no meio nunca vê arquivo pela
    metade."""
    tmp = caminho + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(dados)
    os.replace(tmp, caminho)


_ULTIMO = {"hash": None, "abas": {}}


def produzir(baixar=None, abrir=None, linhas_da_aba=None, agora=None):
    """Uma volta: baixa, abre cada aba uma vez, grava. Devolve o manifesto.

    Os três primeiros parâmetros existem para o auto-teste passar um arquivo
    de verdade sem rede; em produção vêm do `controle_ms`.
    """
    import controle_ms as _c
    if baixar is None:
        for f in (_c._baixar, _c._baixar_do_link, _c._baixar_pela_graph):
            try:
                f.clear()   # a cópia é do arquivo DE AGORA, não do cache
            except Exception:
                pass
        baixar = _c._bytes_do_arquivo
    abrir = abrir or _c._workbook
    linhas_da_aba = linhas_da_aba or _c.linhas_da_aba
    os.makedirs(DIR, exist_ok=True)
    _inicio = time.time()
    t0 = _inicio if agora is None else agora
    manif = {"produzido_em": t0, "erro": "", "abas": {}, "segundos": 0.0}
    try:
        dados, erro = baixar()
    except Exception as e:
        dados, erro = None, f"{type(e).__name__}: {str(e)[:160]}"
    if erro or not dados:
        manif["erro"] = erro or "a fonte não devolveu o arquivo"
    else:
        h = hashlib.sha256(dados).hexdigest()
        if h == _ULTIMO["hash"] and _ULTIMO["abas"]:
            # O arquivo não mudou desde a última volta: as abas gravadas
            # continuam valendo, e a CPU não abre 30 mil linhas à toa. A
            # cópia passa a valer como «lida agora».
            manif["abas"] = dict(_ULTIMO["abas"])
        else:
            wb = abrir(dados)
            try:
                for aba in wb.sheetnames:
                    try:
                        cab, linhas = linhas_da_aba(wb[aba])
                        nome = nome_do_arquivo(aba)
                        _gravar(os.path.join(DIR, nome), empacotar(cab, linhas))
                        manif["abas"][aba] = {"arquivo": nome, "linhas": len(linhas)}
                    except Exception as e:
                        manif["abas"][aba] = {"erro": f"{type(e).__name__}: {str(e)[:140]}"}
            finally:
                try:
                    wb.close()
                except Exception:
                    pass
            _ULTIMO["hash"], _ULTIMO["abas"] = h, dict(manif["abas"])
    manif["segundos"] = round(time.time() - _inicio, 1)
    _gravar(os.path.join(DIR, MANIFESTO),
            json.dumps(manif, ensure_ascii=False).encode("utf-8"))
    return manif


def laco():
    """Para sempre: uma volta a cada 15 min. Erro numa volta não mata o laço."""
    import sys
    while True:
        t = time.time()
        try:
            m = produzir()
            print(f"[pre_carga] {len(m['abas'])} aba(s) em {time.time() - t:.0f}s"
                  + (f" · ERRO: {m['erro']}" if m["erro"] else ""),
                  file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[pre_carga] volta falhou: {type(e).__name__}: {e}",
                  file=sys.stderr, flush=True)
        time.sleep(max(INTERVALO_SEG - (time.time() - t), 60))


def ligar_no_servico():
    threading.Thread(target=laco, daemon=True, name="pre_carga").start()


def responder(caminho, senha_recebida, senha_certa=None, pasta=None):
    """(status, corpo, tipo) para um GET em /pre/<arquivo>. Pura sobre o disco.

    Sem senha configurada, ou senha errada: 404 — nem confirma que a rota
    existe. Nome fora do padrão: 404 — o caminho nunca sai da pasta.
    """
    certa = senha() if senha_certa is None else senha_certa
    if not certa or not hmac.compare_digest(str(senha_recebida or ""), certa):
        return 404, b"", "text/plain"
    nome = str(caminho or "")[len(ROTA):] if str(caminho or "").startswith(ROTA) else ""
    if not _NOME_VALIDO.match(nome):
        return 404, b"", "text/plain"
    try:
        with open(os.path.join(pasta or DIR, nome), "rb") as fh:
            corpo = fh.read()
    except OSError:
        return 404, b"", "text/plain"
    return 200, corpo, ("application/json" if nome == MANIFESTO
                        else "application/octet-stream")


# ── O lado do Studio ─────────────────────────────────────────────────────────
_LOCK = threading.Lock()
_ESTADO = {"manifesto": None, "consultado_em": 0.0, "dfs": {}, "falhas": {},
           "ignorar_antes_de": 0.0, "motivo": ""}


def ignorar_copias_anteriores(agora=None):
    """«Reler agora»: cópia produzida antes deste instante não vale mais."""
    _ESTADO["ignorar_antes_de"] = time.time() if agora is None else agora


def _url():
    try:
        import placar
        return placar.tv_servico_url()
    except Exception:
        return ""


def _get(url, s, timeout):
    try:
        import requests
        r = requests.get(url, headers={CABECALHO: s}, timeout=timeout)
        return r.content if r.status_code == 200 else None
    except Exception:
        return None


def _manifesto(url, s, agora, get=None):
    get = get or _get
    if agora - _ESTADO["consultado_em"] < CONSULTA_SEG:
        return _ESTADO["manifesto"]
    _ESTADO["consultado_em"] = agora
    corpo = get(url + ROTA + MANIFESTO, s, TIMEOUT_MANIFESTO)
    try:
        _ESTADO["manifesto"] = json.loads(corpo.decode("utf-8")) if corpo else None
    except Exception:
        _ESTADO["manifesto"] = None
    return _ESTADO["manifesto"]


def aba_pronta(aba, agora=None, get=None, url=None, s=None):
    """(DataFrame, idade_min) da cópia pronta, ou None para ler direto.

    O DataFrame guardado é o mesmo para todos: quem chama recebe CÓPIA
    (`controle_ms.ler`), e nenhuma tela mexe no de outra.
    """
    s = senha() if s is None else s
    url = _url() if url is None else url
    if not s or not url:
        return _sem("pré-carga desligada (sem token do Trello ou sem endereço da TV)")
    import pandas as pd
    with _LOCK:
        agora = time.time() if agora is None else agora
        m = _manifesto(url, s, agora, get)
        if not m:
            return _sem("o serviço da TV não respondeu")
        if m.get("erro"):
            return _sem(f"o serviço da TV não leu o Excel: {m['erro'][:120]}")
        prod = float(m.get("produzido_em") or 0.0)
        idade = (agora - prod) / 60.0
        if prod < _ESTADO["ignorar_antes_de"]:
            return _sem("«Reler agora» pedido depois da última cópia")
        if idade > IDADE_MAX_MIN:
            return _sem(f"a última cópia tem {idade:.0f} min — o serviço da TV parou de ler")
        info = (m.get("abas") or {}).get(aba)
        if not info or info.get("erro") or not info.get("arquivo"):
            return _sem((info or {}).get("erro") or f"a aba «{aba}» não está na cópia")
        guardado = _ESTADO["dfs"].get(aba)
        if guardado and guardado[0] == info["arquivo"] + str(info.get("linhas")) \
                and guardado[1] == prod:
            _ESTADO["motivo"] = ""
            return guardado[2], idade
        if _ESTADO["falhas"].get(aba) == prod:
            return _sem("a cópia desta aba chegou incompleta")
        corpo = (get or _get)(url + ROTA + info["arquivo"], s, TIMEOUT_ABA)
        try:
            cab, linhas = desempacotar(corpo) if corpo else (None, None)
        except Exception:
            cab, linhas = None, None
        # A cópia diz quantas linhas a aba tem. Chegou outro número: a cópia
        # está errada, e quem manda é o arquivo — lê direto.
        if linhas is None or len(linhas) != info.get("linhas"):
            _ESTADO["falhas"][aba] = prod
            return _sem("a cópia desta aba chegou incompleta")
        df = pd.DataFrame(linhas, columns=cab or [])
        _ESTADO["dfs"][aba] = (info["arquivo"] + str(info.get("linhas")), prod, df)
        _ESTADO["motivo"] = ""
        return df, idade


def _sem(motivo):
    """Sem cópia — e o PORQUÊ fica guardado para o painel do gestor. Um
    serviço que parou em silêncio faria o Studio voltar a ser lento sem
    ninguém saber de onde."""
    _ESTADO["motivo"] = motivo
    return None


def motivo():
    """Por que a última leitura não usou a cópia. "" quando usou."""
    return _ESTADO.get("motivo", "")


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import io
    import shutil
    import tempfile

    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    import openpyxl
    import controle_ms as _c

    # Um .xlsx de verdade, com o pior que a planilha tem: data, data e hora,
    # hora, número, texto com símbolo e acento, célula vazia, linha vazia no
    # meio e linha vazia ACIMA do cabeçalho.
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BASE DE VENDAS 2026"
    ws.append(["Data", "Produto", "Valor", "Hora", "Quando"])
    ws.append([_dt.date(2026, 12, 1), "Porta 2 Relógio + Jóias (P/M)", 10.5,
               _dt.time(9, 30), _dt.datetime(2026, 12, 1, 9, 30, 15)])
    ws.append([None, None, None, None, None])
    ws.append([_dt.date(2026, 12, 2), "Caneca  (P) * tampa?", 3, None, None])
    w2 = wb.create_sheet("DEVOLUÇÕES 2026")
    w2.append([None, None])
    w2.append(["Data", "Motivo"])
    w2.append([_dt.date(2026, 11, 3), "Defeito"])
    buf = io.BytesIO()
    wb.save(buf)
    DADOS = buf.getvalue()

    pasta = tempfile.mkdtemp()
    DIR_ORIG = DIR
    DIR = pasta
    try:
        _ULTIMO["hash"] = None
        m = produzir(baixar=lambda: (DADOS, ""), agora=1000.0)
        ok("produzir: as duas abas viram cópia, com o número de linhas",
           m["erro"] == "" and m["abas"]["BASE DE VENDAS 2026"]["linhas"] == 2
           and m["abas"]["DEVOLUÇÕES 2026"]["linhas"] == 1)
        ok("produzir: arquivo igual na volta seguinte não abre de novo",
           produzir(baixar=lambda: (DADOS, ""), abrir=lambda d: 1 / 0,
                    agora=2000.0)["abas"] == m["abas"])
        ok("produzir: falha no download vai para o manifesto, não derruba",
           produzir(baixar=lambda: (None, "401 do OneDrive"))["erro"] == "401 do OneDrive")
        _ULTIMO["hash"] = None
        m = produzir(baixar=lambda: (DADOS, ""), agora=1000.0)

        # O servidor: senha e nome.
        SENHA = senha_de("tok")
        ok("responder: sem senha é 404",
           responder("/pre/manifesto.json", "", SENHA, pasta)[0] == 404)
        ok("responder: senha errada é 404",
           responder("/pre/manifesto.json", "x", SENHA, pasta)[0] == 404)
        ok("responder: sem senha configurada nem a certa entra",
           responder("/pre/manifesto.json", "", "", pasta)[0] == 404)
        ok("responder: caminho que sai da pasta é 404",
           responder("/pre/../tv.html", SENHA, SENHA, pasta)[0] == 404
           and responder("/pre/%2e%2e/x", SENHA, SENHA, pasta)[0] == 404)
        ok("responder: com a senha, o manifesto sai",
           responder("/pre/manifesto.json", SENHA, SENHA, pasta)[0] == 200)

        # A CADEIA INTEIRA: produzir → servir → Studio (`aba_pronta`) →
        # `controle_ms.ler`, contra a leitura direta do mesmo arquivo.
        def get_falso(url, s, timeout):
            st_, corpo, _t = responder(url[len("http://tv"):], s, SENHA, pasta)
            return corpo if st_ == 200 else None

        _ESTADO.update({"manifesto": None, "consultado_em": 0.0, "dfs": {},
                        "falhas": {}, "ignorar_antes_de": 0.0})
        _orig_bytes = _c._bytes_do_arquivo
        _orig_pronta = aba_pronta
        _c._bytes_do_arquivo = lambda: (DADOS, "")
        try:
            for aba in ("BASE DE VENDAS 2026", "DEVOLUÇÕES 2026"):
                pronta = aba_pronta(aba, agora=1060.0, get=get_falso,
                                    url="http://tv", s=SENHA)
                direto, err = _c._ler_direto(aba)
                ok(f"cadeia: a cópia de «{aba}» é IGUAL à leitura direta, valor e tipo",
                   pronta is not None and not err and pronta[0].equals(direto)
                   and list(pronta[0].columns) == list(direto.columns)
                   and [type(v) for v in pronta[0].iloc[0]] == [type(v) for v in direto.iloc[0]])
            ok("cadeia: o produto com + ( ) / e acento chega inteiro",
               aba_pronta("BASE DE VENDAS 2026", agora=1060.0, get=get_falso,
                          url="http://tv", s=SENHA)[0]["Produto"].tolist()
               == ["Porta 2 Relógio + Jóias (P/M)", "Caneca  (P) * tampa?"])

            # `controle_ms.ler` usa a cópia quando ela existe.
            import pre_carga as _mod
            _mod.aba_pronta = lambda aba: aba_pronta(aba, agora=1060.0, get=get_falso,
                                                     url="http://tv", s=SENHA)
            _c._bytes_do_arquivo = lambda: (_ for _ in ()).throw(AssertionError("leu direto"))
            try:
                df, err = _c.ler("BASE DE VENDAS 2026")
            except AssertionError:
                df, err = None, "baixou o arquivo com a cópia pronta"
            ok("controle_ms.ler: com cópia, não baixa nem abre o arquivo",
               not err and len(df) == 2)
            if df is None:
                _c._bytes_do_arquivo = lambda: (DADOS, "")
                df, err = _c.ler("BASE DE VENDAS 2026")
            df["Valor"] = 0
            df2, _e = _c.ler("BASE DE VENDAS 2026")
            ok("controle_ms.ler: quem mexe no DataFrame não muda o da próxima tela",
               df2["Valor"].tolist() == [10.5, 3])
            ok("controle_ms.ler: o limite corta a cópia também",
               len(_c.ler("BASE DE VENDAS 2026", limite=1)[0]) == 1)
            _mod.aba_pronta = lambda aba: None
            _c._bytes_do_arquivo = lambda: (DADOS, "")
            ok("controle_ms.ler: sem cópia, lê direto como antes",
               len(_c.ler("DEVOLUÇÕES 2026")[0]) == 1)
        finally:
            _c._bytes_do_arquivo = _orig_bytes
            import pre_carga as _mod
            _mod.aba_pronta = _orig_pronta

        def pronta(agora, get=get_falso):
            return aba_pronta("BASE DE VENDAS 2026", agora=agora, get=get,
                              url="http://tv", s=SENHA)

        _ESTADO.update({"manifesto": None, "consultado_em": 0.0, "dfs": {},
                        "falhas": {}, "ignorar_antes_de": 0.0})
        ok("idade: cópia de 44 min ainda vale", pronta(1000.0 + 44 * 60) is not None)
        _ESTADO["consultado_em"] = 0.0
        ok("idade: cópia de 46 min é serviço parado — lê direto",
           pronta(1000.0 + 46 * 60) is None)
        _ESTADO.update({"consultado_em": 0.0, "dfs": {}})
        ignorar_copias_anteriores(agora=1001.0)
        ok("«Reler agora»: a cópia anterior ao clique não vale",
           pronta(1100.0) is None)
        _ESTADO["ignorar_antes_de"] = 0.0

        chamadas = []

        def get_contando(url, s, timeout):
            chamadas.append(url)
            return get_falso(url, s, timeout)

        _ESTADO.update({"manifesto": None, "consultado_em": 0.0, "dfs": {}, "falhas": {}})
        for seg in range(0, 50, 5):
            pronta(1100.0 + seg, get_contando)
        ok("custo por passada: dez leituras em 50 s são UM manifesto e UMA aba",
           len(chamadas) == 2)

        _ESTADO.update({"manifesto": None, "consultado_em": 0.0, "dfs": {}, "falhas": {}})
        ok("serviço fora do ar: lê direto, e o painel diz por quê",
           pronta(1100.0, lambda *a: None) is None
           and motivo() == "o serviço da TV não respondeu")
        _ESTADO.update({"manifesto": {"produzido_em": 1000.0, "erro": "sem CONTROLE_MS_URL",
                                      "abas": {}}, "consultado_em": 1100.0})
        ok("serviço sem o link do Excel: o motivo chega ao painel",
           pronta(1100.0) is None and "sem CONTROLE_MS_URL" in motivo())

        # Cópia truncada: o manifesto diz 2 linhas, a aba chega com 1.
        _ESTADO.update({"manifesto": None, "consultado_em": 0.0, "dfs": {}, "falhas": {}})
        nome = nome_do_arquivo("BASE DE VENDAS 2026")
        _gravar(os.path.join(pasta, nome),
                empacotar(["Data", "Produto", "Valor", "Hora", "Quando"],
                          [(None, "só uma", 1, None, None)]))
        ok("cópia com menos linhas que o manifesto: lê direto (a fonte manda)",
           pronta(1100.0) is None)

        ok("sem senha (sem token do Trello): desligada, nem pergunta",
           aba_pronta("X", get=lambda *a: 1 / 0, url="http://tv", s="") is None)
        os.environ["PRE_CARGA"] = "0"
        _SENHA["v"] = None
        ok("PRE_CARGA=0 desliga", senha() == "")
        os.environ.pop("PRE_CARGA", None)
        _SENHA["v"] = None

        # O que o serviço da TV usa daqui: o intervalo e o ligar.
        ok("o intervalo é de 15 min, o que o dono pediu (06/12)",
           INTERVALO_SEG == 15 * 60 and IDADE_MAX_MIN >= 2 * INTERVALO_SEG / 60)
        _orig_laco = laco
        _rodou = threading.Event()
        laco = lambda: _rodou.set()
        try:
            ligar_no_servico()
            ok("ligar_no_servico: a volta roda numa thread própria, sem segurar a TV",
               _rodou.wait(5) and not any(t.name == "pre_carga" and not t.daemon
                                          for t in threading.enumerate()))
        finally:
            laco = _orig_laco

        try:
            empacotar(["a"], [(object(),)])
            ok("tipo desconhecido não vira cópia diferente", False)
        except TypeError:
            ok("tipo desconhecido não vira cópia diferente", True)
    finally:
        DIR = DIR_ORIG
        shutil.rmtree(pasta, ignore_errors=True)

    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
