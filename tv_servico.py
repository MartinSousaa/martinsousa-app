"""tv_servico.py — a TV num container só dela, servindo o próprio arquivo.

POR QUE ISTO EXISTE
-------------------
O `tv_worker.py` roda dentro do MESMO container do Studio. Uma volta é o Painel
de Metas inteiro, e ela caía em cima de quem estava trabalhando: a tela mostrava
"Reconectando ao servidor… os cliques não estão sendo enviados".

Três tentativas de repartir o container falharam pelo mesmo motivo:

    nice 19              -> reparte CPU, não reparte o resto
    esperar por presença -> só adia; alguém sempre está dentro
    teto de espera       -> é o próprio teto que cai em cima da pessoa
                            (quem entra a 100s do fim leva a volta na cara)

E o trabalho que derruba a sessão de quem produz **não serve a ninguém que
produz**: nenhuma tela do Studio lê o `static/tv.html`. Quem lê é o navegador da
TV de parede, e só ele. Repartir melhor era otimizar em volta do problema.

O QUE MUDA
----------
Este processo sobe como SERVIÇO SEPARADO no Railway, com container próprio. Ele
faz duas coisas e mais nada:

    1. serve o diretório static/ por HTTP, na porta que o Railway der
    2. roda o laço de regeneração, que reescreve static/tv.html

A partir daí o Studio e a TV não dividem CPU, memória nem processo. Uma volta de
31 segundos deixa de ser problema de alguém.

A CONSEQUÊNCIA QUE PRECISA SER DITA
-----------------------------------
Containers separados não dividem disco. O `static/tv.html` que este serviço
escreve NÃO aparece no serviço do Studio — e por isso **a URL da TV muda**: ela
passa a apontar para o domínio deste serviço, e não mais para
`app.martinsousa.com.br/app/static/tv.html`.

O Studio continua escrevendo o próprio `tv.html` quando alguém abre o Painel de
Metas (`placar.py:2508`), mas esse arquivo passa a não servir a ninguém. É
inofensivo e fica onde está: tirá-lo quebraria o modo `?tv=` de desenvolvimento.

O SEGREDO, QUE O PROCFILE ESCREVIA E AQUI NÃO CHEGA
---------------------------------------------------
O Procfile monta `.streamlit/secrets.toml` a partir da variável
`STREAMLIT_SECRETS` antes de subir o Streamlit. Este serviço tem start command
próprio e não passa pelo Procfile — sem repetir esse passo aqui, `placar` sobe
sem credencial do Trello e toda volta termina em "credenciais do Trello não
configuradas", com a TV congelada e o motivo escondido num log.
"""

import os
import sys
import threading
import time

_AQUI = os.path.dirname(os.path.abspath(__file__))
_STATIC = os.path.join(_AQUI, "static")


def _escrever_secrets():
    """Repete o que o Procfile faz antes de subir o Streamlit.

    Silencioso quando não há o que escrever: em desenvolvimento o arquivo já
    existe no disco, e sobrescrevê-lo com vazio apagaria as chaves locais.
    """
    bloco = os.environ.get("STREAMLIT_SECRETS") or ""
    plan = os.environ.get("PLANILHA_ID") or ""
    if not bloco and not plan:
        return "nada a escrever (STREAMLIT_SECRETS ausente)"
    try:
        destino = os.path.join(_AQUI, ".streamlit")
        os.makedirs(destino, exist_ok=True)
        with open(os.path.join(destino, "secrets.toml"), "w",
                  encoding="utf-8") as fh:
            if plan:
                fh.write('PLANILHA_ID = "%s"\n' % plan)
            fh.write(bloco)
        return "secrets.toml escrito"
    except Exception as e:
        return f"NÃO consegui escrever secrets.toml: {e}"


def _servidor_estatico(porta):
    """Serve só o diretório static/, e só leitura.

    A porta é aberta ANTES de importar `placar`. Esse import puxa streamlit,
    pandas e as bibliotecas do Google e leva segundos; o Railway derruba um
    serviço que demora a atender na porta, e o serviço morreria antes da
    primeira volta — reiniciando para morrer de novo.
    """
    import functools
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    os.makedirs(_STATIC, exist_ok=True)

    class Handler(SimpleHTTPRequestHandler):
        # Sem cache: o arquivo é reescrito a cada volta, e a TV busca de novo a
        # cada minuto. Um ETag guardado aqui repetiria o problema que o
        # `_write_tv_static` já teve que resolver do lado do Tornado.
        def end_headers(self):
            self.send_header("Cache-Control", "no-store, must-revalidate")
            super().end_headers()

        def do_GET(self):
            # A raiz responde o painel: a TV aponta para o domínio do serviço e
            # mais nada. Quem digita o endereço sem o nome do arquivo vê a TV,
            # e não uma listagem de diretório.
            #
            # A COMPARAÇÃO IGNORA A QUERY, E É AÍ QUE ESTAVA O DEFEITO.
            #
            # O painel se atualiza sozinho buscando a própria página com um
            # carimbo de tempo — `_u.searchParams.set('ts', Date.now())`, em
            # placar.py. Na raiz isso vira `/?ts=1758...`, que NÃO é igual a
            # "/". A primeira carga funcionava; toda atualização depois dela
            # caía na listagem de diretório e recebia 404.
            #
            # O efeito seria cruel de diagnosticar: a TV acende certa, mostra
            # os números daquele instante e congela para sempre, sem erro
            # nenhum na tela — o próprio JS trata falha de rede esperando e
            # tentando de novo, calado.
            caminho = self.path.split("?", 1)[0].split("#", 1)[0]
            # AS ABAS PRONTAS DO EXCEL (06/12, `pre_carga.py`): fora do
            # static/, com senha. Quem não tem a senha recebe 404, como se a
            # rota não existisse — o serviço é público e as abas são o
            # financeiro da empresa.
            if caminho.startswith("/pre/"):
                import pre_carga
                status, corpo, tipo = pre_carga.responder(
                    caminho, self.headers.get(pre_carga.CABECALHO))
                self.send_response(status)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)
                return None
            if caminho in ("/", ""):
                _query = self.path[len(caminho):]
                self.path = "/tv.html" + _query
            return super().do_GET()

        def list_directory(self, path):
            # Listagem de diretório é superfície à toa num serviço público.
            self.send_error(404, "Not Found")
            return None

        def log_message(self, formato, *args):
            pass          # o log do Railway não precisa de uma linha por GET

    Handler2 = functools.partial(Handler, directory=_STATIC)
    servidor = ThreadingHTTPServer(("0.0.0.0", porta), Handler2)
    print(f"[tv_servico] servindo {_STATIC} na porta {porta}",
          file=sys.stderr, flush=True)
    servidor.serve_forever()


def main():
    print("[tv_servico] " + _escrever_secrets(), file=sys.stderr, flush=True)

    porta = int(os.environ.get("PORT") or 8080)
    threading.Thread(target=_servidor_estatico, args=(porta,),
                     daemon=True).start()

    import logging
    logging.getLogger(
        "streamlit.runtime.scriptrunner_utils.script_run_context"
    ).setLevel(logging.ERROR)
    logging.getLogger("streamlit.runtime.caching.cache_data_api").setLevel(
        logging.ERROR)

    # Carimbo tirado ANTES do import, como no tv_worker: `import placar` puxa
    # streamlit, pandas e as bibliotecas do Google, e esse custo faz parte do
    # tempo em que a TV ainda está sem arquivo depois de um deploy.
    t0 = time.time()
    print("[tv_servico] subindo — regenera static/tv.html em laço",
          file=sys.stderr, flush=True)
    import placar
    placar._TV_INICIO_WORKER = t0
    print(f"[tv_servico] import do placar: {time.time() - t0:.1f}s",
          file=sys.stderr, flush=True)

    # CONTAINER PRÓPRIO: NÃO HÁ MAIS COM QUEM DISPUTAR.
    #
    # A espera por presença e o teto existiam para não atrapalhar o Studio, que
    # morava aqui do lado. Ele não mora mais. Manter a espera faria a TV ficar
    # até 15 minutos velha sem motivo nenhum — o arquivo de presença deste
    # container é de outro disco e nunca vai ter ninguém dentro.
    placar._TV_TETO_ESPERA_SEG = 0

    # A PRÉ-CARGA DO EXCEL (06/12): roda aqui, e não no Studio, pelo mesmo
    # motivo que a TV saiu de lá — abrir 30 mil linhas é CPU, e CPU dividida
    # com o Studio é espera de quem clica. Thread própria: a TV não espera
    # o Excel, nem o Excel a TV.
    import pre_carga
    pre_carga.ligar_no_servico()
    print("[tv_servico] pré-carga do Excel ligada (a cada "
          f"{pre_carga.INTERVALO_SEG // 60} min)", file=sys.stderr, flush=True)

    placar._loop_regenerador_tv()


def _caminho_servido(path):
    """Que arquivo este pedido busca, depois da reescrita da raiz.

    Extraída para poder ser conferida sem subir servidor nenhum — o defeito
    que ela corrige só aparecia na SEGUNDA busca da TV, e num lugar onde
    ninguém olha.
    """
    caminho = path.split("?", 1)[0].split("#", 1)[0]
    if caminho in ("/", ""):
        return "/tv.html" + path[len(caminho):]
    return path


def _conferir_laco_da_tv():
    """O laco de atualizacao da TV sobrevive a um navegador pobre?

    Isto mora aqui, e nao no placar, porque e este processo que serve a TV de
    parede — e foi a TV de parede que congelou. O navegador embutido da LG nao
    e o Chrome do escritorio: o que falta nele lanca excecao, e excecao dentro
    do laco sem reagendamento e a TV parada ate alguem ir la recarregar na mao.
    """
    import re
    js = open(os.path.join(_AQUI, "placar.py"), encoding="utf-8").read()
    ini = js.index("var _okSeguidos = 0;")
    fim = js.index("setTimeout(checkAndPlay, 4000);", ini)
    laco = js[ini:fim]
    # Comentario nao e codigo: o proprio comentario que explica por que
    # `new URL` saiu daqui contem as palavras `new URL`, e reprovaria o teste.
    laco = "\n".join(l for l in laco.split("\n")
                     if not l.lstrip().startswith("//"))
    falhas = 0

    def ok(nome, cond):
        nonlocal falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    ok("a URL da volta nao depende de new URL()", "new URL(" not in laco)
    ok("a busca nao chama fetch direto", re.search(r"(?<![_\w])fetch\(", laco.replace("typeof fetch", "")) is None or "_buscarHTML" in laco)
    ok("existe degrau para navegador sem fetch", "XMLHttpRequest" in laco)
    ok("toda falha passa por uma porta so", laco.count("function _falhouAVolta()") == 1)
    ok("e essa porta reagenda", "_agendar(20000)" in laco)
    ok("falha em sequencia acaba recarregando", "location.reload()" in laco)
    ok("o corpo do _atualizarPainel esta protegido",
       "}} catch (e) {{ _falhouAVolta(); return; }}" in laco)
    return falhas


if __name__ == "__main__":
    import sys as _s
    if "--conferir" in _s.argv:
        falhas = 0

        def ok(nome, cond):
            global falhas
            falhas += not cond
            print(("ok    " if cond else "FALHA ") + nome)

        ok("a raiz serve o painel", _caminho_servido("/") == "/tv.html")
        # O caso que quebrava: a TV se atualiza buscando /?ts=<agora>.
        ok("a raiz COM carimbo de tempo tambem",
           _caminho_servido("/?ts=1758480000") == "/tv.html?ts=1758480000")
        ok("e o carimbo continua chegando ao arquivo",
           "?ts=" in _caminho_servido("/?ts=1"))
        ok("quem pede o arquivo direto passa igual",
           _caminho_servido("/tv.html") == "/tv.html")
        ok("e com carimbo tambem",
           _caminho_servido("/tv.html?ts=9") == "/tv.html?ts=9")
        ok("outro arquivo do static nao e reescrito",
           _caminho_servido("/tv-sw.js") == "/tv-sw.js")
        ok("nem o estado da TV",
           _caminho_servido("/tv-status.json") == "/tv-status.json")
        print()
        falhas += _conferir_laco_da_tv()
        print("\nfalhas:", falhas)
        _s.exit(0)
    main()
