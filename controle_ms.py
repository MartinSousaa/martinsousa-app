"""controle_ms.py — o Controle MS do Drive, lido sem ser convertido.

POR QUE ELE NÃO É UMA PLANILHA GOOGLE
-------------------------------------
O Studio inteiro fala com o Google Sheets (`sheets.py`). O Controle MS não é
uma planilha do Google: é um `.xlsx` de ~12 MB com tabela dinâmica, aberto no
modo Office do Sheets. `gspread` não abre isso — e a mensagem que ele devolve
faz parecer falta de permissão, o que manda consertar o que não está quebrado.

Converter resolveria a leitura e quebraria o trabalho: o dono alimenta essa
planilha todo dia, e no formato Google ele perderia a tabela dinâmica e o
Excel. Entre mudar o sistema e mudar o processo dele, o barato é o sistema —
o arquivo continua Excel, e quem se adapta é o Studio.

COMO
----
Baixa o arquivo pelo Drive (a conta de serviço precisa estar compartilhada
nele) e lê com openpyxl em modo `read_only`, que percorre as linhas sem montar
a planilha inteira na memória. Um container de 512 MB não aguenta um workbook
de 12 MB carregado por inteiro a cada clique.

O DOWNLOAD É CARO — E É POR ISSO QUE ELE É UM SÓ
------------------------------------------------
São 12 MB por leitura fria. Sem cache, cada rerun do Streamlit baixaria tudo
de novo: é o mesmo erro que já custou caro nos abonos e nas batidas, e a saída
é a mesma — ler uma vez e servir de memória, por TTL.

O QUE ELE NÃO FAZ
-----------------
Não escreve. O compartilhamento veio como Editor, mas escrever de volta num
arquivo que o dono edita à mão, ao mesmo tempo, é perder o que ele digitou —
o Drive não faz merge de `.xlsx`. Enquanto isso não for decidido, esta é uma
leitura e nada mais.
"""

import base64
import io
import re

import streamlit as st

# O arquivo mora no Drive novo da empresa. O ID não é segredo — é o endereço
# do arquivo, e ele aparece na URL para quem já tem acesso. O que é segredo é
# a chave da conta de serviço, e essa continua só nas Secrets.
ARQUIVO_ID_PADRAO = "1TX3kgzb815EekA3v5mg-9MRvSc-5Ggc3"

# Dez minutos: o dono edita a planilha em blocos, não célula a célula. Menos
# que isso paga 12 MB por um dado que não mudou.
TTL_SEG = 600

_MIME_XLSX = ("application/vnd.openxmlformats-officedocument"
              ".spreadsheetml.sheet")


def id_do_link(texto):
    """O ID do arquivo a partir da URL do Drive. "" quando não dá para achar.

    Existe porque o que chega pelo chat é o link inteiro, e pedir "só o ID"
    é transferir para o gestor um trabalho que uma expressão regular faz.
    """
    t = str(texto or "").strip()
    if not t:
        return ""
    m = re.search(r"/d/([a-zA-Z0-9_-]{15,})", t)
    if m:
        return m.group(1)
    m = re.search(r"[?&]id=([a-zA-Z0-9_-]{15,})", t)
    if m:
        return m.group(1)
    # Já veio só o ID.
    return t if re.fullmatch(r"[a-zA-Z0-9_-]{15,}", t) else ""


def arquivo_id():
    """O ID configurado. A secret manda; sem ela, vale o do código."""
    try:
        import gdrive as _gd
        da_secret = id_do_link(_gd._secret("CONTROLE_MS_ID", ""))
    except Exception:
        da_secret = ""
    return da_secret or ARQUIVO_ID_PADRAO


@st.cache_data(ttl=TTL_SEG, show_spinner=False)
def _baixar(file_id):
    """Os bytes do arquivo. (bytes, erro) — nunca levanta.

    `supportsAllDrives` vai SEMPRE: sem ele, um arquivo que mora numa Unidade
    Compartilhada responde "não encontrado" mesmo com o compartilhamento
    correto, e o diagnóstico manda conferir a permissão que já está certa.
    """
    try:
        import gdrive as _gd
        from googleapiclient.http import MediaIoBaseDownload
        svc = _gd.service()
        pedido = svc.files().get_media(fileId=file_id, supportsAllDrives=True)
        buf = io.BytesIO()
        baixador = MediaIoBaseDownload(buf, pedido, chunksize=4 * 1024 * 1024)
        fim = False
        while not fim:
            _status, fim = baixador.next_chunk()
        return buf.getvalue(), ""
    except Exception as e:
        try:
            import gdrive as _gd2
            return None, _gd2.erro_amigavel(e)
        except Exception:
            return None, str(e)[:200]



# ── De onde o arquivo vem ────────────────────────────────────────────────────
#
# Duas fontes possíveis, e a escolha não é técnica: é de onde o dono consegue
# trabalhar. Excel com salvamento automático e duas pessoas na mesma planilha
# só existe no OneDrive — é regra da Microsoft, não configuração. O Drive não
# tem isso e nunca vai ter.
#
# Então o arquivo fica onde o trabalho acontece, e o Studio vai buscá-lo lá:
# com um link de compartilhamento, baixando por HTTP puro, sem app da
# Microsoft e sem credencial nova.
#
# O link é SEGREDO, e por isso mora na secret CONTROLE_MS_URL e nunca no
# código: quem o tiver baixa a planilha financeira inteira, sem senha.
#
# Sem a secret, vale o arquivo do Google Drive — que continua funcionando e é
# o caminho sem link público.
SECRET_URL = "CONTROLE_MS_URL"

# Tempo de espera do download. Generoso: são 12 MB atravessando a internet, e
# conexão que não estabelece em 15s não vai estabelecer.
TIMEOUT = (15, 120)


def url_de_download(link):
    """O endereço que devolve os BYTES do arquivo. "" quando não dá.

    Link de compartilhamento abre uma PÁGINA, não o arquivo: baixar direto dele
    traz o HTML do visualizador, e o openpyxl recebe isso como se fosse a
    planilha — o erro que sai é "arquivo corrompido", que manda procurar defeito
    onde não há.

    As duas famílias de link precisam de tratamentos diferentes:

    - OneDrive pessoal (`1drv.ms`, `onedrive.live.com`): a própria Microsoft
      publica um atalho — o link em base64, com prefixo `u!`, vira um endereço
      de conteúdo na API de compartilhamentos. Não exige autenticação nenhuma,
      porque o link já é a autorização.
    - OneDrive corporativo / SharePoint: aceita `download=1` na própria URL.
    """
    t = str(link or "").strip()
    if not t.lower().startswith("http"):
        return ""
    baixo = t.lower()
    # Já é um endereço de conteúdo: não mexer.
    if "/root/content" in baixo or "download=1" in baixo:
        return t
    if "sharepoint.com" in baixo:
        return t + ("&" if "?" in t else "?") + "download=1"
    # OneDrive PESSOAL também aceita `download=1` (medido em 18/11 com o
    # link do dono: HTTP 200 e o .xlsx). O atalho `api.onedrive.com/shares/
    # u!…` que valia antes passou a responder 401 — e o dono teve de colar o
    # `?download=1` à mão no Railway.
    if "1drv.ms" in baixo or "onedrive.live.com" in baixo:
        return t + ("&" if "?" in t else "?") + "download=1"
    # Desconhecido: devolve como veio. Se for um link direto, funciona; se não
    # for, o erro aparece na tela de conferência com o endereço na mão.
    return t


def link_configurado():
    """O link do OneDrive. "" quando não há.

    Lê a VARIÁVEL DE AMBIENTE antes da secret, e é aí que estava o erro: uma
    variável criada no Railway não vira `st.secrets`. O que alimenta o
    `secrets.toml` é o bloco STREAMLIT_SECRETS, montado pelo Procfile — uma
    variável solta fica só no ambiente, e o Studio dizia "Fonte: Google Drive"
    com o link configurado do lado de lá.
    """
    import os
    do_ambiente = str(os.environ.get(SECRET_URL, "") or "").strip()
    if do_ambiente:
        return do_ambiente
    try:
        import gdrive as _gd
        return str(_gd._secret(SECRET_URL, "") or "").strip()
    except Exception:
        return ""


def fonte():
    """('onedrive'|'drive', descrição curta) — de onde o arquivo está vindo.

    A tela precisa dizer isto em voz alta: com duas fontes possíveis, "o número
    está velho" tem duas causas diferentes, e saber qual está ativa é a
    primeira pergunta.
    """
    if link_configurado():
        return "onedrive", "Link do OneDrive (secret CONTROLE_MS_URL)"
    return "drive", f"Google Drive · {arquivo_id()}"


@st.cache_data(ttl=TTL_SEG, show_spinner=False)
def _baixar_do_link(url):
    """Os bytes do arquivo pelo link público. (bytes, erro)."""
    import requests
    alvo = url_de_download(url)
    if not alvo:
        return None, "O link configurado em CONTROLE_MS_URL não é um endereço."
    try:
        r = requests.get(alvo, timeout=TIMEOUT, allow_redirects=True)
    except Exception as e:
        return None, f"O OneDrive não respondeu: {type(e).__name__}: {str(e)[:120]}"
    if not r.ok:
        return None, (f"O OneDrive respondeu HTTP {r.status_code}. O link pode "
                      f"ter sido revogado ou trocado — gere outro e atualize a "
                      f"secret {SECRET_URL}.")
    dados = r.content
    # Link de PÁGINA devolve HTML com status 200. Sem esta checagem, o erro só
    # aparece lá adiante, como "arquivo corrompido".
    if dados[:2] != b"PK":
        return None, ("O link devolveu uma página, e não o arquivo. Use a opção "
                      "de compartilhamento que gera link de download, ou "
                      "confira se o acesso é «qualquer pessoa com o link».")
    return dados, ""


@st.cache_data(ttl=TTL_SEG, show_spinner=False)
def _baixar_pela_graph(url):
    """Os bytes do arquivo da EMPRESA pela Microsoft Graph. (bytes, erro).

    Link do OneDrive da empresa pode exigir login da organização, e aí o
    `download=1` devolve a página de entrada. Com o aplicativo MS Studio
    configurado (`excel_ms`), o Studio entra como ele mesmo. Mesmo TTL do
    link: são os mesmos 12 MB.
    """
    import excel_ms as _xm
    return _xm.baixar(url)


def _bytes_do_arquivo():
    """(bytes, erro) da fonte ativa."""
    link = link_configurado()
    if link:
        import excel_ms as _xm
        if _xm.eh_da_empresa(link) and not _xm.configurado():
            return _baixar_pela_graph(link)
        return _baixar_do_link(link)
    return _baixar(arquivo_id())


def _workbook(dados):
    """O workbook em modo somente leitura. Quem chama fecha."""
    import planilha_xlsx as _px
    return _px.abrir(dados)


def abas():
    """(nomes_das_abas, erro). Lista vazia quando não deu para ler."""
    dados, erro = _bytes_do_arquivo()
    if erro or not dados:
        return [], erro or "A fonte não devolveu o arquivo."
    try:
        wb = _workbook(dados)
        try:
            return list(wb.sheetnames), ""
        finally:
            wb.close()
    except Exception as e:
        return [], f"Não consegui abrir o arquivo: {type(e).__name__}: {str(e)[:140]}"


def ler(aba, limite=None):
    """(DataFrame, erro) de uma aba. A primeira linha é o cabeçalho.

    `limite` corta o número de linhas de dados — é o que a tela de conferência
    usa para mostrar as primeiras sem pagar a planilha inteira.

    PRÉ-CARGA (06/12): o serviço da TV lê o arquivo inteiro a cada 15 min e
    deixa cada aba pronta (`pre_carga.py`). Havendo cópia válida, ela vem de
    lá — e a tela não paga o download de 12 MB nem a abertura da aba, que
    medida custa de 5 a 7 s a cada leitura. Sem cópia, lê daqui, como antes.
    """
    import pandas as pd
    import time as _t
    _t0 = _t.perf_counter()
    try:
        import pre_carga as _pc
        pronta = _pc.aba_pronta(aba)
    except Exception:
        pronta = None
    if pronta is not None:
        df, idade_min = pronta
        _crono_excel("Excel: cópia pronta (pré-carga)", _t.perf_counter() - _t0,
                     f"{aba} · {idade_min:.0f} min")
        return (df.head(limite).copy() if limite else df.copy()), ""
    try:
        _por_que = _pc.motivo()
    except Exception:
        _por_que = ""
    if _por_que:
        _crono_excel("Excel: sem cópia pronta", 0.0, f"{aba} · {_por_que}")
    return _ler_direto(aba, limite)


def _ler_direto(aba, limite=None):
    """`ler` sem a pré-carga: baixa e abre o arquivo aqui mesmo."""
    import pandas as pd
    import time as _t
    # CRONÔMETRO (06/12): o Excel era a única fonte pesada fora do painel
    # «Onde foram os segundos». Baixar e ABRIR se medem separados: os bytes
    # ficam em cache, mas o arquivo de 12 MB é aberto de novo a cada aba lida.
    _t0 = _t.perf_counter()
    dados, erro = _bytes_do_arquivo()
    _crono_excel("Excel: baixar arquivo", _t.perf_counter() - _t0, aba)
    if erro or not dados:
        return pd.DataFrame(), erro or "A fonte não devolveu o arquivo."
    _t0 = _t.perf_counter()
    try:
        wb = _workbook(dados)
    except Exception as e:
        return pd.DataFrame(), f"Não consegui abrir o arquivo: {str(e)[:140]}"
    try:
        if aba not in wb.sheetnames:
            return pd.DataFrame(), (f"A aba «{aba}» não existe. Existem: "
                                    + ", ".join(wb.sheetnames))
        cabecalho, linhas = linhas_da_aba(wb[aba], limite)
        return pd.DataFrame(linhas, columns=cabecalho or []), ""
    except Exception as e:
        return pd.DataFrame(), f"Falhou lendo «{aba}»: {str(e)[:140]}"
    finally:
        wb.close()
        _crono_excel("Excel: abrir e ler aba", _t.perf_counter() - _t0, aba)


def linhas_da_aba(ws, limite=None):
    """(cabecalho, linhas) de uma aba aberta. Uma regra só para o Studio e
    para a pré-carga: as duas montam o DataFrame com o MESMO par, e por isso
    a cópia pronta é igual à leitura daqui, valor a valor."""
    linhas = []
    cabecalho = None
    for linha in ws.iter_rows(values_only=True):
        if cabecalho is None:
            # A LINHA VAZIA ACIMA DO CABEÇALHO (15/10): a DEVOLUÇÕES 2026
            # tem a linha 1 em branco e os nomes na 2. Tomada como
            # cabeçalho, nenhuma coluna era achada e o Studio lia ZERO
            # devoluções em todos os meses — com a planilha cheia.
            if all(c is None or str(c).strip() == "" for c in linha):
                continue
            cabecalho = _cabecalho(linha)
            continue
        if all(c is None or str(c).strip() == "" for c in linha):
            continue
        # LINHA MAIS CURTA QUE O CABEÇALHO: lida sem a declaração de
        # tamanho (`planilha_xlsx.abrir`), a linha acaba na última célula
        # preenchida, e uma só delas derrubava a aba inteira no pandas
        # ("10 columns passed, passed data had 9 columns").
        linha = tuple(linha[:len(cabecalho)])
        linhas.append(linha + (None,) * (len(cabecalho) - len(linha)))
        if limite and len(linhas) >= limite:
            break
    return cabecalho, linhas


def _crono_excel(rotulo, seg, detalhe=""):
    """Registra no painel do gestor; medir nunca derruba a leitura."""
    try:
        import cronometro
        cronometro.marcar(rotulo, seg, detalhe)
    except Exception:
        pass


def _cabecalho(linha):
    """Nomes de coluna utilizáveis a partir da primeira linha.

    Coluna sem nome vira `coluna_3`, e nome repetido ganha sufixo: o pandas
    aceita nomes duplicados e depois devolve duas colunas no mesmo `df[nome]`,
    o que transforma uma soma em erro silencioso.
    """
    fora, vistos = [], {}
    for i, c in enumerate(linha or [], start=1):
        nome = str(c).strip() if c is not None and str(c).strip() else f"coluna_{i}"
        if nome in vistos:
            vistos[nome] += 1
            nome = f"{nome}_{vistos[nome]}"
        else:
            vistos[nome] = 1
        fora.append(nome)
    return fora


def limpar():
    """Esquece o arquivo baixado. Para a tela que acabou de pedir releitura."""
    # «Reler agora» é pedido de ler o arquivo DE AGORA: a cópia pronta do
    # serviço da TV pode ter até 15 min, e devolvê-la desmentiria o botão.
    # Até a próxima cópia nascer depois deste clique, lê daqui.
    try:
        import pre_carga as _pc
        _pc.ignorar_copias_anteriores()
    except Exception:
        pass
    for f in (_baixar, _baixar_do_link, _baixar_pela_graph):
        try:
            f.clear()
        except Exception:
            pass
    # A cópia de SKU do Estoque é feita EM CIMA desta (18/11): sem limpar a
    # dela, o «Reler agora» relia o arquivo e o Estoque seguia com 10 min.
    try:
        import estoque as _est
        _est.tabela_de_sku_da_planilha.clear()
    except Exception:
        pass


# ── Conferência ──────────────────────────────────────────────────────────────
# Só a parte que decide. O download depende do Drive e de credencial; o que se
# confere aqui é o que erra em silêncio: ID lido do link e cabeçalho repetido.
if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    _ID = "1TX3kgzb815EekA3v5mg-9MRvSc-5Ggc3"
    ok("o ID sai do link inteiro, com gid e tudo",
       id_do_link(f"https://docs.google.com/spreadsheets/d/{_ID}/edit?gid=49#gid=49")
       == _ID)
    ok("link sem /edit também", id_do_link(f"https://drive.google.com/file/d/{_ID}/view") == _ID)
    ok("formato antigo, com ?id=", id_do_link(f"https://drive.google.com/open?id={_ID}") == _ID)
    ok("o próprio ID passa direto", id_do_link(_ID) == _ID)
    ok("texto que não é link devolve vazio",
       id_do_link("manda o link depois") == "" and id_do_link("") == ""
       and id_do_link(None) == "")

    ok("cabeçalho normal fica como está",
       _cabecalho(("Data", "Valor")) == ["Data", "Valor"])
    # Coluna repetida e coluna sem nome: as duas viram erro silencioso no
    # pandas, uma somando duas colunas e a outra sumindo da tela.
    ok("nome repetido ganha sufixo, e não some",
       _cabecalho(("Valor", "Valor", "Valor")) == ["Valor", "Valor_2", "Valor_3"])
    ok("coluna sem nome vira posição",
       _cabecalho(("Data", None, "  ")) == ["Data", "coluna_2", "coluna_3"])
    ok("linha vazia não derruba", _cabecalho(()) == [] and _cabecalho(None) == [])

    # ── O link de compartilhamento vira endereço de ARQUIVO ───────────────
    # Sem isto, o download traz a pagina do visualizador e o openpyxl acusa
    # "arquivo corrompido" — mandando procurar defeito onde nao ha.
    _pess = "https://1drv.ms/x/c/13434b38465af1ff/IQAEKLtk"
    ok("link do OneDrive pessoal ganha download=1 (o atalho u! responde 401 desde 11/2026)",
       url_de_download(_pess) == _pess + "?download=1"
       and url_de_download(_pess + "?e=abc") == _pess + "?e=abc&download=1"
       and url_de_download(_pess + "?download=1") == _pess + "?download=1")

    _corp = "https://empresa-my.sharepoint.com/:x:/g/personal/leo/Documento.xlsx"
    ok("SharePoint ganha download=1",
       url_de_download(_corp) == _corp + "?download=1")
    ok("SharePoint com query usa &",
       url_de_download(_corp + "?e=abc") == _corp + "?e=abc&download=1")
    ok("endereco que ja baixa nao e mexido",
       url_de_download(_corp + "?download=1") == _corp + "?download=1")
    ok("texto que nao e endereco devolve vazio",
       url_de_download("manda depois") == "" and url_de_download("") == ""
       and url_de_download(None) == "")

    # ── A LINHA 1 EM BRANCO, como na DEVOLUÇÕES 2026 do dono (15/10) ──────
    # O arquivo de verdade tinha a linha 1 vazia e o cabeçalho na 2. Pela
    # cadeia: `ler` e depois o leitor das devoluções, que é quem zerava.
    import openpyxl as _ox_t
    _wb_t = _ox_t.Workbook()
    _ws_t = _wb_t.active
    _ws_t.title = "DEVOLUÇÕES 2026"
    _ws_t.append([None])
    _ws_t.append(["MÊS", "DATA SOLIC", "PEDIDO", "ENVIOS", "USUÁRIO", "NOME",
                  "PRODUTO", "QTT", "R$", "FRETE", "MOTIVO", "CONTA",
                  "CONFERÊNCIA", "SITUAÇÃO", "NF DEVOLUÇÃO"])
    import datetime as _dt_t
    _ws_t.append(["out2026", _dt_t.datetime(2026, 10, 6), "2610071573P3B5",
                  "EXPRESS", "gabriellyluiza167", "Gabrielly Luiza",
                  "MINI MÁQUINA", 1, 349.99, None, "PRODUTO DANIFICADO",
                  "SHOP01", _dt_t.datetime(2026, 10, 14), "", ""])
    _buf_t = io.BytesIO()
    _wb_t.save(_buf_t)
    _g_bytes = _bytes_do_arquivo
    try:
        globals()["_bytes_do_arquivo"] = lambda: (_buf_t.getvalue(), "")
        _df_t, _err_t = ler("DEVOLUÇÕES 2026")
        ok("linha vazia acima do cabeçalho não vira cabeçalho",
           not _err_t and "DATA SOLIC" in list(_df_t.columns)
           and len(_df_t) == 1)
        import controle_ms as _cms_mod
        import devolucoes as _dv_t
        _g_mod = _cms_mod._bytes_do_arquivo
        _cms_mod._bytes_do_arquivo = lambda: (_buf_t.getvalue(), "")
        try:
            _dev_t, _ = _dv_t.do_controle_ms()
        finally:
            _cms_mod._bytes_do_arquivo = _g_mod
        ok("e as devoluções de outubro chegam (o caso do dono)",
           [(d["data_solic"], d["valor"])
            for d in _dv_t.do_mes(_dev_t, "2026-10")]
           == [("2026-10-06", 349.99)])
    finally:
        globals()["_bytes_do_arquivo"] = _g_bytes

    # A LINHA CURTA não derruba a aba (15/10).
    _wb_c = _ox_t.Workbook()
    _ws_c = _wb_c.active
    _ws_c.title = "CURTA"
    # TODA linha mais curta que o cabeçalho (o caso da FAT. CONSOLIDADO: a
    # última coluna vazia em todas as linhas de dados) é o que o pandas recusa.
    _ws_c.append(["A", "B", "C", "D"])
    _ws_c.append([1, 2, 3])
    _ws_c.append([5])
    _b_c = io.BytesIO()
    _wb_c.save(_b_c)
    _g_c = _bytes_do_arquivo
    try:
        globals()["_bytes_do_arquivo"] = lambda: (_b_c.getvalue(), "")
        _df_c, _err_c = ler("CURTA")
        ok("linha mais curta que o cabeçalho não derruba a aba",
           not _err_c and len(_df_c) == 2 and __import__("pandas").isna(_df_c["D"].iloc[1]))
    finally:
        globals()["_bytes_do_arquivo"] = _g_c

    # O LINK DA EMPRESA vai pela Graph quando o aplicativo está configurado
    # (19/10); sem as chaves, cai no `download=1` de sempre. O pessoal nunca
    # vai pela Graph — o aplicativo é da empresa e não enxerga o pessoal.
    import os as _os_t
    import excel_ms as _xm_t
    _g_cfg, _g_gr, _g_ln = _xm_t.configurado, _baixar_pela_graph, _baixar_do_link
    _g_env = _os_t.environ.get(SECRET_URL)
    try:
        globals()["_baixar_pela_graph"] = lambda u: (b"graph", "")
        globals()["_baixar_do_link"] = lambda u: (b"link", "")
        _xm_t.configurado = lambda: ""
        _os_t.environ[SECRET_URL] = "https://martinsousacombr-my.sharepoint.com/:x:/g/p/x?e=1"
        ok("link da empresa com o aplicativo → Graph", _bytes_do_arquivo()[0] == b"graph")
        _xm_t.configurado = lambda: "Falta no Railway"
        ok("link da empresa sem as chaves → download=1", _bytes_do_arquivo()[0] == b"link")
        _xm_t.configurado = lambda: ""
        _os_t.environ[SECRET_URL] = "https://onedrive.live.com/?id=x"
        ok("link pessoal nunca vai pela Graph", _bytes_do_arquivo()[0] == b"link")
    finally:
        _xm_t.configurado = _g_cfg
        globals()["_baixar_pela_graph"], globals()["_baixar_do_link"] = _g_gr, _g_ln
        if _g_env is None:
            _os_t.environ.pop(SECRET_URL, None)
        else:
            _os_t.environ[SECRET_URL] = _g_env

    # «Reler agora» limpa TAMBÉM a cópia de SKU do Estoque (18/11).
    import estoque as _est_t
    _lim = []
    _orig_tb = _est_t.tabela_de_sku_da_planilha
    class _C:
        def clear(self):
            _lim.append(1)
    try:
        _est_t.tabela_de_sku_da_planilha = _C()
        limpar()
    finally:
        _est_t.tabela_de_sku_da_planilha = _orig_tb
    ok("limpar() joga fora a cópia de SKU do Estoque", _lim == [1])

    # ── CRONÔMETRO (06/12): ler() registra baixar e abrir, separados ──────
    # Pela cadeia real: um .xlsx de verdade passa por _bytes_do_arquivo →
    # planilha_xlsx.abrir → ler, e o painel tem de receber as duas medidas.
    import io as _io, openpyxl as _ox, cronometro as _cr
    _wb = _ox.Workbook(); _ws = _wb.active; _ws.title = "BASE"
    _ws.append(["Data", "Valor"]); _ws.append(["01/12/2026", 10]); _ws.append(["02/12/2026", 20])
    _buf = _io.BytesIO(); _wb.save(_buf)
    _orig_bytes, _orig_marcar = _bytes_do_arquivo, _cr.marcar
    _vistas = []
    try:
        _bytes_do_arquivo = lambda: (_buf.getvalue(), "")
        _cr.marcar = lambda r, s, d="": _vistas.append((r, d))
        _df_c, _err_c = ler("BASE")
    finally:
        _bytes_do_arquivo, _cr.marcar = _orig_bytes, _orig_marcar
    ok("cronômetro: ler() lê a aba e registra baixar E abrir, com o nome da aba",
       not _err_c and len(_df_c) == 2
       and ("Excel: baixar arquivo", "BASE") in _vistas
       and ("Excel: abrir e ler aba", "BASE") in _vistas)

    # ── linhas_da_aba / _ler_direto (06/12): a regra que a pré-carga usa ──
    # As duas leituras (daqui e do serviço da TV) montam o DataFrame com o
    # MESMO par; se a regra mudar num lado só, a cópia deixa de ser igual.
    _wb2 = _ox.Workbook(); _ws2 = _wb2.active; _ws2.title = "DEV"
    _ws2.append([None, None]); _ws2.append(["Data", "Motivo"])
    _ws2.append(["03/11", "Defeito"]); _ws2.append([None, None]); _ws2.append(["04/11"])
    _buf2 = _io.BytesIO(); _wb2.save(_buf2)
    _cab2, _lin2 = linhas_da_aba(_workbook(_buf2.getvalue())["DEV"])
    ok("linhas_da_aba: pula a linha vazia ACIMA do cabeçalho e a do meio, e completa a curta",
       _cab2 == ["Data", "Motivo"] and _lin2 == [("03/11", "Defeito"), ("04/11", None)])
    _orig_bytes2 = _bytes_do_arquivo
    try:
        _bytes_do_arquivo = lambda: (_buf2.getvalue(), "")
        _d2, _e2 = _ler_direto("DEV")
        _dl, _el = _ler_direto("DEV", limite=1)
    finally:
        _bytes_do_arquivo = _orig_bytes2
    ok("_ler_direto: o DataFrame sai do par de linhas_da_aba, e o limite corta",
       not _e2 and _d2.values.tolist() == [["03/11", "Defeito"], ["04/11", None]]
       and len(_dl) == 1)

    print("\nfalhas:", falhas)
    # O CÓDIGO DE SAÍDA: sem ele, o `conferir.py` e o `checar_mutacao.py`
    # veem este módulo aprovado SEMPRE.
    __import__("sys").exit(1 if falhas else 0)
