"""base_guardada.py — a base das ações do Trello sobrevive ao deploy.

O PEDIDO (dono, 30/12)
----------------------
Apuração do mês, 78,8 s, a 3ª abertura do dia: o Trello releu 120 dias porque a
base incremental (`placar_core._BASE_CRU`) só vivia na memória do processo, e
todo deploy troca o container. A primeira correção proposta (reler sozinho logo
depois do deploy) foi recusada com razão: «se subir um deploy agora e eu clicar
em seguida, vai demorar». O certo é a base NÃO se perder.

ONDE ELA MORA
-------------
No Google Drive do Studio, num arquivo só (`NOME`), na pasta das imagens. O
Railway não tem disco que sobreviva ao deploy configurado, e configurar um é
acesso do dono; o Drive o Studio já usa e não depende do container. JSON com
gzip, e não pickle: quem tem acesso ao Drive não pode transformar o arquivo em
código executado no Studio.

O CAMINHO
---------
    processo novo, primeira leitura das ações: baixa o arquivo (segundos) e
    segue pelo incremento — só as ações depois da mais nova da base.
    toda leitura completa: grava o arquivo, por trás.
    todo incremento: grava por trás, no máximo uma vez a cada SALVAR_A_CADA_S.

Nada disto roda no desenho da tela: a gravação é sempre numa thread, e o
download só acontece uma vez por processo, dentro da leitura que já ia à rede.
"""

import gzip
import json
import threading
import time
from datetime import datetime

NOME = "studio_base_trello_acoes.json.gz"
SALVAR_A_CADA_S = 600
VERSAO = 1

_TRAVA = threading.Lock()
_ESTADO = {"file_id": None, "salvo_em": 0.0, "salvando": False, "tentou_carregar": False,
           "ultimo_erro": ""}


# ── Puras ────────────────────────────────────────────────────────────────────
def serializar(base):
    """bytes (json.gz) da base. As `chaves` não vão: saem das ações."""
    corpo = {"versao": VERSAO, "desde": base.get("desde") or "",
             "por_card": base.get("por_card") or {}, "ultima": base.get("ultima") or "",
             "completa_em": base["completa_em"].isoformat(), "diag": base.get("diag") or {}}
    return gzip.compress(json.dumps(corpo, separators=(",", ":"), default=str).encode("utf-8"))


def desserializar(dados, chave_acao):
    """A base de volta, com `chaves` reconstruídas por `chave_acao`. None se o
    arquivo não serve (versão, formato) — e aí o caminho é o de antes."""
    try:
        c = json.loads(gzip.decompress(dados).decode("utf-8"))
        if c.get("versao") != VERSAO or not isinstance(c.get("por_card"), dict):
            return None
        por_card = c["por_card"]
        return {"desde": c.get("desde") or "", "por_card": por_card,
                "chaves": {chave_acao(a) for l in por_card.values() for a in l},
                "ultima": c.get("ultima") or "",
                "completa_em": datetime.fromisoformat(c["completa_em"]),
                "diag": dict(c.get("diag") or {})}
    except Exception:
        return None


# ── Drive ────────────────────────────────────────────────────────────────────
_IDS = {}          # nome do arquivo -> id no Drive (um processo acha uma vez)


def _achar(G, nome=NOME):
    if nome == NOME and _ESTADO["file_id"]:
        return _ESTADO["file_id"]
    if _IDS.get(nome):
        return _IDS[nome]
    pasta = G.pasta_imagens_id()
    q = f"name = '{nome}' and trashed = false" + (f" and '{pasta}' in parents" if pasta else "")
    achados = G.listar(q)
    if achados:
        _IDS[nome] = achados[0]["id"]
        if nome == NOME:
            _ESTADO["file_id"] = achados[0]["id"]
    return _IDS.get(nome)


def salvar_bytes(nome, dados, G=None, mimetype="application/octet-stream"):
    """Grava `dados` no arquivo `nome` do Drive (cria uma vez, depois atualiza o
    MESMO). Erro em texto, ou "". Serve a qualquer cópia que tenha de
    sobreviver ao deploy (as do `pre_leitura`, 30/12)."""
    try:
        if G is None:
            import gdrive as G
        from googleapiclient.http import MediaInMemoryUpload
        midia = MediaInMemoryUpload(dados, mimetype=mimetype)
        fid = _achar(G, nome)
        svc = G.service()
        if fid:
            svc.files().update(fileId=fid, media_body=midia, **G._SHARED).execute()
        else:
            corpo = {"name": nome}
            pasta = G.pasta_imagens_id()
            if pasta:
                corpo["parents"] = [pasta]
            r = svc.files().create(body=corpo, media_body=midia, fields="id", **G._SHARED).execute()
            _IDS[nome] = r.get("id")
            if nome == NOME:
                _ESTADO["file_id"] = r.get("id")
        return ""
    except Exception as e:
        return f"{type(e).__name__}: {str(e)[:120]}"


def baixar_bytes(nome, G=None):
    """(bytes, erro) do arquivo `nome` no Drive."""
    try:
        if G is None:
            import gdrive as G
        fid = _achar(G, nome)
        if not fid:
            return b"", "ainda não há arquivo guardado no Drive"
        dados, erro = G.baixar(fid)
        return (b"", f"não consegui baixar: {erro}") if erro else (dados, "")
    except Exception as e:
        return b"", f"{type(e).__name__}: {str(e)[:120]}"


def carregar(chave_acao, G=None):
    """(base, erro). Uma tentativa por processo: o arquivo que não existe ou
    não abre não vira uma ida ao Drive a cada clique."""
    with _TRAVA:
        if _ESTADO["tentou_carregar"]:
            return None, "já tentou neste processo"
        _ESTADO["tentou_carregar"] = True
    dados, erro = baixar_bytes(NOME, G)
    if erro:
        return None, erro.replace("arquivo guardado", "base guardada")
    base = desserializar(dados, chave_acao)
    return (base, "") if base else (None, "a base guardada não abriu (versão ou formato)")


def salvar(base, G=None):
    """Grava a base no Drive (cria ou atualiza o MESMO arquivo). Erro em texto, ou ""."""
    erro = salvar_bytes(NOME, serializar(base), G, mimetype="application/gzip")
    _ESTADO["ultimo_erro"] = erro
    return erro


def salvar_em_fundo(base, forcar=False, salva=None):
    """Grava numa thread. Sem `forcar`, no máximo uma vez a cada SALVAR_A_CADA_S;
    nunca duas gravações ao mesmo tempo. Devolve a thread, ou None."""
    with _TRAVA:
        if _ESTADO["salvando"]:
            return None
        if not forcar and time.time() - _ESTADO["salvo_em"] < SALVAR_A_CADA_S:
            return None
        _ESTADO["salvando"] = True
        _ESTADO["salvo_em"] = time.time()

    def _rodar():
        try:
            (salva or salvar)(base)
        finally:
            with _TRAVA:
                _ESTADO["salvando"] = False
    t = threading.Thread(target=_rodar, daemon=True, name="base-trello-drive")
    t.start()
    return t


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import timezone

    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    _ch = lambda a: a.get("id")
    # A forma é a de placar_core._guardar_base_cru (desde, por_card, chaves,
    # ultima, completa_em datetime com fuso, diag), com ações como o Trello manda.
    _base = {"desde": "2026-09-01T00:00:00.000Z",
             "por_card": {"c1": [{"id": "a2", "type": "updateCard", "date": "2026-12-30T10:00:00.000Z",
                                  "data": {"card": {"id": "c1", "name": "Porta 2 Relógio + Jóias (P/M)"}}},
                                 {"id": "a1", "type": "createCard", "date": "2026-12-29T09:00:00.000Z",
                                  "data": {"card": {"id": "c1"}}}]},
             "chaves": {"a1", "a2"}, "ultima": "2026-12-30T10:00:00.000Z",
             "completa_em": datetime(2026, 12, 30, 9, 5, tzinfo=timezone.utc),
             "diag": {"acoes": 2, "paginas": 1, "erro": None}}
    _volta = desserializar(serializar(_base), _ch)
    ok("ida e volta: a base volta igual, com as chaves reconstruídas",
       _volta == _base)
    ok("o nome com «+ ( ) /» atravessa o JSON",
       _volta["por_card"]["c1"][0]["data"]["card"]["name"] == "Porta 2 Relógio + Jóias (P/M)")
    ok("arquivo de outra versão não é usado", desserializar(
        gzip.compress(json.dumps({"versao": 99, "por_card": {}}).encode()), _ch) is None)
    ok("lixo não é usado (e não levanta)", desserializar(b"lixo", _ch) is None)
    ok("é JSON, não pickle (o Drive não vira código executado)",
       gzip.decompress(serializar(_base)).startswith(b"{"))

    # O Drive dublado na FORMA de gdrive: listar(q) -> [dict], baixar(id) ->
    # (bytes, erro), service().files().update/create(...).execute().
    class _Exec:
        def __init__(self, r=None):
            self.r = r or {}

        def execute(self):
            return self.r

    class _G:
        _SHARED = {}
        arquivos = {}
        chamadas = []
        pasta_imagens_id = staticmethod(lambda: "PASTA")

        @classmethod
        def listar(cls, q):
            cls.chamadas.append(("listar", q))
            return [{"id": i} for i in cls.arquivos]

        @classmethod
        def baixar(cls, fid):
            cls.chamadas.append(("baixar", fid))
            return cls.arquivos.get(fid, b""), None

        @classmethod
        def service(cls):
            g = cls

            class _F:
                def files(self):
                    class _Fi:
                        def update(self, fileId, media_body, **k):
                            g.chamadas.append(("update", fileId))
                            g.arquivos[fileId] = media_body.getbytes(0, media_body.size())
                            return _Exec()

                        def create(self, body, media_body, fields, **k):
                            g.chamadas.append(("create", body.get("parents")))
                            g.arquivos["F1"] = media_body.getbytes(0, media_body.size())
                            return _Exec({"id": "F1"})
                    return _Fi()
            return _F()

    try:
        import googleapiclient.http  # noqa: F401
        _tem_google = True
    except Exception:
        _tem_google = False
    if not _tem_google:
        print("PULADO: sem googleapiclient — a gravação no Drive NÃO foi medida")
    else:
        _ESTADO.update({"file_id": None, "tentou_carregar": False})
        ok("primeira gravação CRIA o arquivo na pasta das imagens",
           salvar(_base, _G) == "" and ("create", ["PASTA"]) in _G.chamadas)
        _G.chamadas.clear()
        ok("a segunda ATUALIZA o mesmo arquivo (não acumula cópias no Drive)",
           salvar(_base, _G) == "" and _G.chamadas == [("update", "F1")])
        _ESTADO.update({"file_id": None, "tentou_carregar": False})
        _b, _e = carregar(_ch, _G)
        ok("processo novo: carrega a base que o anterior gravou", _e == "" and _b == _base)
        ok("salvar_bytes / baixar_bytes: qualquer arquivo por nome (as cópias da pré-leitura)",
           salvar_bytes("studio_copias_teste.bin", b"\x00abc", _G) == ""
           and baixar_bytes("studio_copias_teste.bin", _G) == (b"\x00abc", ""))
        _G.chamadas.clear()
        ok("e não tenta de novo no mesmo processo",
           carregar(_ch, _G)[0] is None and _G.chamadas == [])

    _ESTADO.update({"salvando": False, "salvo_em": 0.0})
    _feitas = []
    _t1 = salvar_em_fundo(_base, salva=lambda b: (time.sleep(0.2), _feitas.append(1)))
    _t2 = salvar_em_fundo(_base, salva=lambda b: _feitas.append(2))
    _t1.join(5)
    ok("gravação por trás: nunca duas ao mesmo tempo", _t2 is None and _feitas == [1])
    ok("e no máximo uma a cada 10 min, salvo a forçada (leitura completa)",
       salvar_em_fundo(_base, salva=lambda b: None) is None
       and salvar_em_fundo(_base, forcar=True, salva=lambda b: None) is not None)
    print("falhas:", falhas)
    sys.exit(1 if falhas else 0)
