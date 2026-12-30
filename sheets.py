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


def para_ler(abrir, agora=None):
    """A aba que `abrir()` devolve, guardada por processo para LEITURA."""
    import time
    t = (agora or time.monotonic)()
    # A entrada só vale para o MESMO `abrir` e a MESMA função `planilha`
    # (comparados por `is`, e guardados na entrada, para o id não ser
    # reaproveitado): trocar o `_aba` do módulo (o que os auto-testes fazem)
    # ou o `planilha` (o que os cenários do `checar_tela` fazem) é outra aba.
    # `planilha` NÃO é chamada aqui: chamar levaria o auto-teste à planilha
    # de verdade (`checar_autoteste`, 28/12).
    chave = f"{getattr(abrir, '__module__', '')}.{getattr(abrir, '__qualname__', '')}"
    e = _ABAS_LEITURA.get(chave)
    if (e is not None and e[2] is abrir and e[3] is planilha
            and t - e[0] < TTL_ABA_LEITURA_S):
        return e[1]
    aba = abrir()
    _ABAS_LEITURA[chave] = (t, aba, abrir, planilha)
    return aba


def abas_sem_para_ler(raiz="."):
    """[arquivo:linha] de leitor com `cache_data` que chama `_aba().get_all_*`
    quando o `_aba` do módulo é SIMPLES: sem `cache_resource` e sem nada além
    de abrir a aba (ou criá-la, no ramo de aba inexistente). Por AST."""
    import ast
    import os
    ef = {"row_values", "update", "add_cols", "update_cell", "append_row",
          "append_rows", "garantir_colunas", "resize", "batch_update",
          "col_values", "insert_row"}
    fora = []
    for nome in sorted(os.listdir(raiz)):
        if not nome.endswith(".py") or nome.startswith("checar_") or nome in ("estoque.py",):
            continue
        try:
            arv = ast.parse(open(os.path.join(raiz, nome), encoding="utf-8").read())
        except Exception:
            continue
        simples = set()
        for n in arv.body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("_aba") and not n.args.args:
                if any("cache_resource" in ast.unparse(d) for d in n.decorator_list):
                    continue
                corpo = ast.parse(ast.unparse(n))
                for t in ast.walk(corpo):
                    if isinstance(t, ast.Try):
                        t.handlers = []
                chamadas = {c.func.attr for c in ast.walk(corpo)
                            if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)}
                chamadas |= {c.func.id for c in ast.walk(corpo)
                             if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
                if "worksheet" in chamadas and not (chamadas & ef):
                    simples.add(n.name)
        for n in ast.walk(arv):
            if not (isinstance(n, ast.FunctionDef)
                    and any(("cache_data" in ast.unparse(d) or "pre_leitura" in ast.unparse(d))
                            for d in n.decorator_list)):
                continue
            for c in ast.walk(n):
                if (isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                        and c.func.attr in ("get_all_records", "get_all_values")
                        and isinstance(c.func.value, ast.Call)
                        and isinstance(c.func.value.func, ast.Name)
                        and c.func.value.func.id in simples):
                    fora.append(f"{nome}:{c.lineno}")
    return fora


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
    _faltam = abas_sem_para_ler(_raiz_s)
    ok(f"todo leitor com cache de aba simples passa por para_ler: {_faltam}", not _faltam)

    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
