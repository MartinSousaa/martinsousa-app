"""
sheets.py — uma conexão só com a planilha, para o Studio inteiro.

Por que este módulo existe
--------------------------
Nove módulos montavam a própria conexão, cada um com o mesmo bloco copiado:
credencial, `gspread.authorize()` e `cliente.open(PLANILHA_NOME)`. Numa máquina
já aquecida isso passava despercebido, porque cada um deles é `cache_resource` e
roda uma vez por processo. Num container recém-subido — depois de todo deploy —
é a primeira coisa que acontece, e o custo aparece inteiro na tela de login.

Duas idas à rede por módulo, nove vezes:

  authorize()            troca a chave do service account por um token OAuth
  open(PLANILHA_NOME)    NÃO abre a planilha: procura por nome no Drive inteiro
                         (files.list paginado, pageSize=1000, incluindo drives
                         compartilhados) e só então monta o objeto

A busca por nome é a parte cara. `open_by_key()` não faz requisição nenhuma —
monta a planilha direto do ID. Com o secret PLANILHA_ID configurado, o Studio
deixa de varrer o Drive; sem ele, continua abrindo por nome como antes.

Timeout
-------
O gspread aceita timeout e vem com `None`, que em `requests` significa esperar
para sempre. Uma conexão pendurada com o Google travava a tela de login sem
erro nenhum — o mesmo tipo de falha que já tinha derrubado a TV pelo lado do
Trello. Aqui ele é explícito.
"""

import streamlit as st

import planilha as _plan

# Conectar, ler. Generoso na leitura porque get_all_records de uma aba grande
# demora mesmo; curto na conexão porque conexão que não estabelece em 10s não
# vai estabelecer.
TIMEOUT = (10, 45)

ESCOPOS = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def _id_configurado():
    """ID da planilha, quando houver. Sem ele, abre por nome como antes.

    Como configurar
    ---------------
    O segredo chega pela variavel de ambiente PLANILHA_ID, que o Procfile
    escreve no secrets.toml ANTES do bloco STREAMLIT_SECRETS. A ordem nao e
    detalhe: em TOML, chave solta escrita depois de um cabecalho [secao]
    pertence aquela secao. Acrescentada no fim do bloco de segredos, esta linha
    viraria trello.PLANILHA_ID -- sem erro nenhum, so o Drive sendo varrido de
    novo a cada container novo, que e exatamente o custo que ela existe para
    evitar. Variavel nao definida nao escreve linha alguma.

    O valor e o trecho entre /d/ e /edit da URL da planilha.
    """
    try:
        return str(st.secrets.get("PLANILHA_ID", "") or "").strip()
    except Exception:
        return ""


# ── Erro 429: a cota do Google por minuto ───────────────────────────────────
#
# O dono removeu uma colaboradora e a tela caiu com 429 (07/10). A cota do
# Sheets é por MINUTO: estourou, um pouco de espera resolve. Em vez de mostrar
# erro, o pedido é repetido até 3 vezes (2 s, 5 s, 10 s). O `BackOffHTTPClient`
# do gspread faz parecido, mas se declara "não pronto para produção", guarda a
# contagem de tentativas na CLASSE (compartilhada por toda a equipe) e espera
# até 128 s — a tela congelaria. Aqui as tentativas são locais a cada pedido.
ESPERAS_429 = (2, 5, 10)


def _repetir_429(fazer, dormir=None):
    """Chama `fazer()`; no 429, espera e repete. Pura no que importa."""
    import time
    dormir = dormir or time.sleep
    for espera in ESPERAS_429 + (None,):
        try:
            return fazer()
        except Exception as e:
            codigo = getattr(getattr(e, "response", None), "status_code", None)
            if codigo != 429 or espera is None:
                raise
            dormir(espera)


def _cliente_http():
    import gspread

    class _ComEspera(gspread.HTTPClient):
        def request(self, *a, **k):
            return _repetir_429(lambda: gspread.HTTPClient.request(self, *a, **k))
    return _ComEspera


def apagar_linhas(aba, numeros):
    """Apaga várias linhas numa ÚNICA requisição. Quantas apagou.

    Uma `delete_rows` por linha é uma gravação por linha — e foi assim que
    excluir um usuário com muitos logins salvos estourou a cota. As linhas
    viram faixas contíguas, de baixo para cima (dentro do lote o Google aplica
    em ordem, e apagar de cima deslocaria as de baixo).
    """
    nums = sorted({int(n) for n in (numeros or []) if int(n) >= 2},
                  reverse=True)
    if not nums:
        return 0
    faixas, ini, fim = [], nums[0], nums[0]
    for n in nums[1:]:
        if n == ini - 1:
            ini = n
        else:
            faixas.append((ini, fim))
            ini = fim = n
    faixas.append((ini, fim))
    lote = getattr(getattr(aba, "spreadsheet", None), "batch_update", None)
    if lote is None:
        # Aba sem lote (o duplo dos auto-testes): uma a uma, de baixo para
        # cima. A aba do gspread sempre tem `spreadsheet`.
        for n in nums:
            aba.delete_rows(n)
        return len(nums)
    lote({"requests": [
        {"deleteDimension": {"range": {"sheetId": aba.id, "dimension": "ROWS",
                                       "startIndex": a - 1, "endIndex": b}}}
        for a, b in faixas]})
    return len(nums)


@st.cache_resource
def cliente():
    """Cliente gspread compartilhado — uma troca de token por processo."""
    import gspread
    from google.oauth2.service_account import Credentials

    creds = Credentials.from_service_account_info(
        dict(st.secrets["gcp_service_account"]), scopes=ESCOPOS)
    gc = gspread.authorize(creds, http_client=_cliente_http())
    try:
        gc.set_timeout(TIMEOUT)
    except Exception:
        pass   # versão de gspread sem set_timeout: segue sem timeout, como antes
    return gc


# Motivo de a planilha ter sido aberta pelo nome, quando havia um ID. Lido pela
# tela para avisar; vazio quando nao houve problema.
ID_RECUSADO = {"motivo": ""}


@st.cache_resource
def planilha():
    """A planilha deste ambiente, aberta uma vez por processo.

    O ID so e aceito se o titulo bater com o nome esperado do ambiente.

    Sem essa conferencia, o ID de producao colado por engano no ambiente de
    teste faria o teste ESCREVER na planilha de verdade — com a faixa amarela
    de "nada aqui afeta o Studio de verdade" no topo da tela, dizendo o
    contrario. O nome e escolhido por ambiente em planilha.py; o ID nao passa
    por ali, entao ele tem que se justificar contra o nome.

    O titulo nao custa requisicao: gspread ja busca o metadata da planilha ao
    construir o objeto, tanto por ID quanto por nome.
    """
    gc = cliente()
    chave = _id_configurado()
    esperado = _plan.nome()
    ID_RECUSADO["motivo"] = ""
    if chave:
        try:
            pl = gc.open_by_key(chave)
            titulo = str(getattr(pl, "title", "") or "").strip()
            if titulo == esperado:
                return pl
            ID_RECUSADO["motivo"] = (
                f'PLANILHA_ID aponta para "{titulo}", mas este ambiente é '
                f'"{esperado}". Abri pelo nome e ignorei o ID.')
        except Exception as e:
            ID_RECUSADO["motivo"] = (
                f"PLANILHA_ID configurado, mas não consegui abrir por ele "
                f"({str(e)[:120]}). Abri pelo nome.")
    return gc.open(esperado)


# ── A aba SÓ PARA LER (28/12) ───────────────────────────────────────────────
#
# `planilha().worksheet(nome)` NÃO é de graça: é um `fetch_sheet_metadata`, uma
# ida ao Google, antes de cada `get_all_records`. Nos leitores com cache isso
# dobrava o custo de toda leitura vencida.
#
# POR QUE SÓ PARA LER, e não para todo mundo: o objeto da aba carrega
# `row_count`/`col_count` do instante em que foi aberto. Quem LÊ não usa isso
# (a leitura é pelo TÍTULO da aba). Quem ESCREVE usa — `indice_anuncios.gravar_aba`
# limpa as linhas até `row_count`, e a rotina das 3h15 (OUTRO processo)
# redimensiona a mesma aba: com o objeto guardado, sobrariam linhas velhas.
# Por isso quem grava continua abrindo a aba na hora.
#
# `abrir` é o `_aba` do próprio módulo (que CRIA a aba quando ela não existe);
# falhou, nada é guardado e o erro sobe como antes.
TTL_ABA_LEITURA_S = 1800
_ABAS_LEITURA = {}


def para_ler(abrir, *args, agora=None):
    """A aba que `abrir(*args)` devolve, guardada por processo para LEITURA.
    `args` (29/12): o `_aba(nome)` e o `_abrir(nome, colunas)` — cada aba
    é uma entrada. O `_aba` que arruma o cabeçalho (29/12, a auditoria do
    Testador) também passa por aqui: a arrumação roda na 1ª leitura do
    processo e em toda ESCRITA, que chama o `_aba()` direto; ler de novo não
    precisa dela."""
    import time
    t = (agora or time.monotonic)()
    # A entrada só vale para o MESMO `abrir` e a MESMA função `planilha`
    # (comparados por `is`, e guardados na entrada, para o id não ser
    # reaproveitado): trocar o `_aba` do módulo (o que os auto-testes fazem)
    # ou o `planilha` (o que os cenários do `checar_tela` fazem) é outra aba.
    # `planilha` NÃO é chamada aqui: chamar levaria o auto-teste à planilha
    # de verdade (`checar_autoteste`, 28/12).
    chave = f"{getattr(abrir, '__module__', '')}.{getattr(abrir, '__qualname__', '')}"
    if args:
        chave += "|" + repr(args)
    e = _ABAS_LEITURA.get(chave)
    if (e is not None and e[2] is abrir and e[3] is planilha
            and t - e[0] < TTL_ABA_LEITURA_S):
        return e[1]
    aba = abrir(*args)
    _ABAS_LEITURA[chave] = (t, aba, abrir, planilha)
    return aba


# O que ainda abre a aba a cada leitura, por arquivo:função — a base SÓ DESCE.
# estoque.py é do Operacional (`_ler`, 1 worksheet por aba, 3 por
# `carregar_agora`): ele liga junto com a pré-leitura do estoque.
SEM_PARA_LER_PENDENTES = {"estoque.py:_ler"}


def leitores_sem_para_ler(raiz="."):
    """[(arquivo, função, linha)] de TODA função que lê `X(...).get_all_*`
    quando `X` é uma função do módulo que chama `.worksheet(` (sem
    `cache_resource`): com ou sem argumento, com ou sem arrumação de
    cabeçalho, com ou sem cache (29/12, a auditoria do Testador: a guarda de
    28/12 só via `_aba()` sem argumento, sem cabeçalho e com `cache_data`, e
    11 leitores seguiam com 2 idas ao Google por leitura). Por AST."""
    import ast
    import os
    fora = []
    for nome in sorted(os.listdir(raiz)):
        if not nome.endswith(".py") or nome.startswith("checar_"):
            continue
        try:
            arv = ast.parse(open(os.path.join(raiz, nome), encoding="utf-8").read())
        except Exception:
            continue
        abridores = set()
        for n in arv.body:
            if (isinstance(n, ast.FunctionDef)
                    and not any("cache_resource" in ast.unparse(d) for d in n.decorator_list)
                    and any(isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                            and c.func.attr == "worksheet" for c in ast.walk(n))):
                abridores.add(n.name)
        if not abridores:
            continue
        for n in ast.walk(arv):
            if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for c in ast.walk(n):
                if (isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                        and c.func.attr in ("get_all_records", "get_all_values")
                        and isinstance(c.func.value, ast.Call)
                        and isinstance(c.func.value.func, ast.Name)
                        and c.func.value.func.id in abridores):
                    fora.append((nome, n.name, c.lineno))
    return fora


def abas_sem_para_ler(raiz="."):
    """(fora, pendentes_resolvidos): os leitores sem `para_ler` que não estão
    na base, e os da base que já foram resolvidos (têm de sair dela)."""
    achados = leitores_sem_para_ler(raiz)
    nomes = {f"{a}:{f}" for a, f, _l in achados}
    fora = [f"{a}:{l} ({f})" for a, f, l in achados if f"{a}:{f}" not in SEM_PARA_LER_PENDENTES]
    return fora, sorted(SEM_PARA_LER_PENDENTES - nomes)


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    class _Resp:
        def __init__(self, c):
            self.status_code = c

    class _Erro(Exception):
        def __init__(self, c):
            super().__init__(f"HTTP {c}")
            self.response = _Resp(c)

    _esperas, _tent = [], []

    def _faz(codigos):
        def f():
            _tent.append(1)
            c = codigos.pop(0)
            if c != 200:
                raise _Erro(c)
            return "ok"
        return f
    ok("429 duas vezes e depois responde: espera e devolve a resposta",
       _repetir_429(_faz([429, 429, 200]), _esperas.append) == "ok"
       and _esperas == [2, 5])
    _esperas.clear()
    try:
        _repetir_429(_faz([429, 429, 429, 429]), _esperas.append)
        _deu = False
    except _Erro:
        _deu = True
    ok("depois de 3 novas tentativas o 429 aparece — não fica preso",
       _deu and _esperas == [2, 5, 10])
    _esperas.clear(); _tent.clear()
    try:
        _repetir_429(_faz([500]), _esperas.append)
    except _Erro:
        pass
    ok("outro erro não espera nem repete", _esperas == [] and len(_tent) == 1)

    # A exclusão em lote: faixas contíguas, de baixo para cima, numa só ida.
    class _Planilha:
        def __init__(self):
            self.lotes = []

        def batch_update(self, corpo):
            self.lotes.append(corpo)

    class _Aba:
        id = 7

        def __init__(self):
            self.spreadsheet = _Planilha()
    _a = _Aba()
    ok("dez linhas viram UMA requisição",
       apagar_linhas(_a, [2, 3, 4, 9, 10, 15, 16, 17, 18, 30]) == 10
       and len(_a.spreadsheet.lotes) == 1)
    _faixas = [(r["deleteDimension"]["range"]["startIndex"],
                r["deleteDimension"]["range"]["endIndex"])
               for r in _a.spreadsheet.lotes[0]["requests"]]
    ok("faixas contíguas, de baixo para cima, índice 0 do Google",
       _faixas == [(29, 30), (14, 18), (8, 10), (1, 4)])
    ok("cabeçalho (linha 1) nunca é apagado, e lista vazia não chama nada",
       apagar_linhas(_Aba(), [1]) == 0 and apagar_linhas(_a, []) == 0
       and len(_a.spreadsheet.lotes) == 1)

    # E ninguém volta a apagar linha por linha dentro de laço — foi assim que
    # excluir um usuário com muitos logins estourou a cota. Varre só o código
    # (antes do `__main__`, onde os duplos dos testes definem `delete_rows`).
    import ast as _ast_s
    import os as _os_s
    _raiz_s = _os_s.path.dirname(_os_s.path.abspath(__file__))
    _em_laco = []
    for _arq in ("auth.py", "admin.py", "cheques.py", "devolucoes.py",
                 "meta_gastos.py", "abonos.py"):
        _src = open(_os_s.path.join(_raiz_s, _arq), encoding="utf-8").read()
        _src = _src.split('if __name__ == "__main__":')[0]
        for _n in _ast_s.walk(_ast_s.parse(_src)):
            if not isinstance(_n, (_ast_s.For, _ast_s.While)):
                continue
            # Gravar UMA vez e sair (`return` no mesmo bloco) é uma gravação
            # só — `admin._atualizar_campo`, `abonos.remover`. O que se procura
            # é o laço que grava a cada volta.
            for _bloco in [getattr(x, c) for x in _ast_s.walk(_n)
                           for c in ("body", "orelse")
                           if isinstance(getattr(x, c, None), list)]:
                if any(isinstance(st, _ast_s.Return) for st in _bloco):
                    continue
                for st in _bloco:
                    _c = getattr(st, "value", None)
                    if (isinstance(st, _ast_s.Expr) and isinstance(_c, _ast_s.Call)
                            and isinstance(_c.func, _ast_s.Attribute)
                            and _c.func.attr in ("delete_rows", "update_cell")):
                        _em_laco.append(f"{_arq}:{_c.lineno}")
    ok(f"nenhuma exclusão ou célula gravada uma a uma em laço: {_em_laco}",
       not _em_laco)

    import gspread as _gs
    ok("o cliente do Google usa a espera do 429",
       issubclass(_cliente_http(), _gs.HTTPClient)
       and "_cliente_http()" in open(__file__, encoding="utf-8").read()
       .split("def cliente():")[1].split("return gc")[0])

    # ── A aba SÓ PARA LER (28/12) ──────────────────────────────────────────
    _abertas = []

    def _abrir_t():
        _abertas.append(1)
        return "ABA"
    _relogio = [100.0]
    _ABAS_LEITURA.clear()
    para_ler(_abrir_t, agora=lambda: _relogio[0])
    para_ler(_abrir_t, agora=lambda: _relogio[0])
    ok("para_ler: duas leituras, UMA abertura da aba", len(_abertas) == 1)
    _relogio[0] += TTL_ABA_LEITURA_S + 1
    para_ler(_abrir_t, agora=lambda: _relogio[0])
    ok("para_ler: vencido o prazo, abre de novo", len(_abertas) == 2)

    def _falha_t():
        raise RuntimeError("aba fora")
    try:
        para_ler(_falha_t)
    except RuntimeError:
        pass
    ok("para_ler: abertura que falhou não é guardada",
       not [k for k in _ABAS_LEITURA if k.endswith("_falha_t")])
    _orig_pl_t = planilha
    _abertas.clear()
    _ABAS_LEITURA.clear()
    try:
        _pl_a, _pl_b = object(), object()
        globals()["planilha"] = lambda: _pl_a
        para_ler(_abrir_t)
        globals()["planilha"] = lambda: _pl_b
        para_ler(_abrir_t)
    finally:
        globals()["planilha"] = _orig_pl_t
        _ABAS_LEITURA.clear()
    ok("para_ler: outra planilha (o duplo de outro cenário) é outra aba", len(_abertas) == 2)

    # A CADEIA REAL (Forma 7): o `carregar` de verdade do saldos, com o cache
    # dele limpo entre as duas leituras — o `_aba` do módulo só roda uma vez.
    import saldos as _sal_t

    class _AbaT:
        def get_all_records(self, *a, **k):
            return []
    _orig_aba_t, _ab_cont = _sal_t._aba, []
    _sal_t._aba = lambda: (_ab_cont.append(1), _AbaT())[1]
    try:
        _ABAS_LEITURA.clear()
        _sal_t.carregar.clear()
        _sal_t.carregar()
        _sal_t.carregar.clear()
        _sal_t.carregar()
    finally:
        _sal_t._aba = _orig_aba_t
        _ABAS_LEITURA.clear()
    ok("saldos.carregar (cadeia real): duas leituras vencidas, UMA ida ao worksheet",
       len(_ab_cont) == 1)

    # O MECANISMO EM TODO O STUDIO: leitor com `cache_data` que abre a aba por
    # um `_aba()` simples (sem cache_resource, sem nada além de abrir/criar)
    # tem de passar por `para_ler`. Os `_aba` que ARRUMAM o cabeçalho a cada
    # chamada ficam de fora de propósito (a arrumação acontece na leitura).
    _faltam, _resolvidos = abas_sem_para_ler(_raiz_s)
    ok(f"todo leitor de aba passa por para_ler (com argumento, com cabeçalho, com ou sem cache): {_faltam}",
       not _faltam)
    ok(f"a base SEM_PARA_LER_PENDENTES só desce — já resolvidos, tirar dela: {_resolvidos}", not _resolvidos)
    # A guarda VÊ os três formatos que a de 28/12 não via (o código, não a frase).
    import tempfile as _tf_s
    with _tf_s.TemporaryDirectory() as _d_s:
        open(_os_s.path.join(_d_s, "x_t.py"), "w", encoding="utf-8").write(
            "def _aba():\n    a = pl.worksheet('x')\n    a.row_values(1)\n    return a\n"
            "def _abrir(n, c):\n    return pl.worksheet(n)\n"
            "def ler():\n    return _aba().get_all_records()\n"
            "def ler2():\n    return _abrir('a', []).get_all_values()\n"
            "def ok_():\n    return para_ler(_abrir, 'a', []).get_all_values()\n")
        _v = {f for _a, f, _l in leitores_sem_para_ler(_d_s)}
    ok(f"a guarda vê _aba com cabeçalho, _abrir com argumento e leitor sem cache: {_v}",
       _v == {"ler", "ler2"})
    # COM ARGUMENTO: cada aba é uma entrada; a mesma aba, uma abertura.
    _ab_arg = []

    def _abrir_arg(nome, cols):
        _ab_arg.append(nome)
        return "ABA " + nome
    _ABAS_LEITURA.clear()
    _r1 = para_ler(_abrir_arg, "A", ["c"])
    para_ler(_abrir_arg, "A", ["c"])
    _r2 = para_ler(_abrir_arg, "B", ["c"])
    _ABAS_LEITURA.clear()
    ok(f"para_ler com argumento: A duas vezes e B uma = 2 aberturas, cada uma a sua aba ({_ab_arg})",
       _ab_arg == ["A", "B"] and _r1 == "ABA A" and _r2 == "ABA B")

    # A CADEIA REAL DOS 24 (29/12, pedido da Triagem): uma planilha FALSA que
    # conta as idas ao Google, e os leitores de verdade, com os argumentos que
    # as telas passam. A 2ª leitura vencida (o cache do dado jogado fora) não
    # pode abrir a aba nem reler o cabeçalho: 0 idas.
    class _WsConta:
        def __init__(self, cont):
            self.cont = cont

        def row_values(self, *a, **k):
            self.cont.append("row_values")
            return []

        def get_all_records(self, *a, **k):
            return []

        def get_all_values(self, *a, **k):
            return []

        def __getattr__(self, nome):          # update, add_cols, append_row…
            def _f(*a, **k):
                self.cont.append(nome)
            return _f

    class _PlConta:
        def __init__(self):
            self.cont = []

        def worksheet(self, nome):
            self.cont.append("worksheet")
            return _WsConta(self.cont)

        def add_worksheet(self, **k):
            self.cont.append("add_worksheet")
            return _WsConta(self.cont)
    import importlib as _il_s
    try:
        import pre_leitura as _pre_s
        _pre_deslig = _pre_s.DESLIGADA["v"]
        _pre_s.DESLIGADA["v"] = True          # cada chamada é uma leitura vencida
    except Exception:
        _pre_s = None
    _LEITORES_S = [("ajustes", "carregar", ()), ("assinaturas", "carregar", ()),
                   ("bling_api", "_ler_da_planilha", ("bling1",)),
                   ("colaboradores", "carregar", ()), ("colaboradores", "carregar_taxas", ()),
                   ("custo_fixo", "carregar", ("custo_fixo",)), ("devolucoes", "_do_studio", ()),
                   ("folha_mes", "ajustes_do_mes", (2026, 12)),
                   ("folha_mes", "domingos_marcados", (2026, 12)),
                   ("folha_salarial", "carregar", ()), ("headcount", "carregar", ()),
                   ("headcount", "carregar_params", ()), ("holerite", "assinaturas", (2026, 12)),
                   ("indice_anuncios", "ler_aba", ()), ("lancamentos", "carregar", ()),
                   ("lancamentos", "carregar_ou_erro", ()), ("nao_operacional", "carregar", ()),
                   ("ocorrencias", "ler", ()), ("pausar_anuncios", "memoria", ()),
                   ("pouco_estoque", "ler_estado", ()), ("pouco_estoque", "ler_log", ()),
                   ("promocoes_auto", "carregar_regras", ()), ("promocoes_auto", "carregar_vistos", ()),
                   ("promocoes_auto", "carregar_log", ())]
    _segunda_s, _primeira_s = {}, {}
    # Os leitores chamam `sheets.planilha()` pelo módulo IMPORTADO, que não é
    # este `__main__`: a troca e o registro das abas são os DELE.
    _shm = _il_s.import_module("sheets")
    _orig_pl_c = _shm.planilha
    try:
        for _m_s, _f_s, _a_s in _LEITORES_S:
            _fn_s = getattr(_il_s.import_module(_m_s), _f_s)
            _pl_c = _PlConta()
            _shm.planilha = lambda _p=_pl_c: _p
            _shm._ABAS_LEITURA.clear()
            for _vez in (1, 2):
                if hasattr(_fn_s, "clear"):
                    _fn_s.clear()
                _n0 = len(_pl_c.cont)
                try:
                    _fn_s(*_a_s)
                except Exception:
                    pass
                (_primeira_s if _vez == 1 else _segunda_s)[f"{_m_s}.{_f_s}"] = _pl_c.cont[_n0:]
    finally:
        _shm.planilha = _orig_pl_c
        _shm._ABAS_LEITURA.clear()
        if _pre_s is not None:
            _pre_s.DESLIGADA["v"] = _pre_deslig
    _abriu_s = [k for k, v in _primeira_s.items() if "worksheet" not in v]
    ok(f"os 24 leitores reais: a 1ª leitura abre a aba (a planilha falsa foi alcançada): {_abriu_s}",
       not _abriu_s)
    _idas_s = {k: v for k, v in _segunda_s.items() if v}
    ok(f"os 24 leitores reais: a 2ª leitura vencida vai 0 vezes ao Google: {_idas_s}", not _idas_s)

    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
