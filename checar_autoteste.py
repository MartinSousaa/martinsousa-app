"""O auto-teste mede o CÓDIGO, ou mede o ambiente?

Nasceu de um defeito que o Financeiro achou em 15/12: o auto-teste do
`lpv_mensal` passava verde no container de desenvolvimento e REPROVAVA no
container que tem as chaves de verdade. O motivo não era o código — era que
o teste ia à planilha real.

`_partes_do_mes` (`lpv_mensal.py:203`) lê duas fontes para as assinaturas: o
cadastro (`assinaturas.carregar`) e o real do extrato (`custo_real.carregar`).
O bloco de teste trocava a primeira por um duplo e deixava a segunda ir à
planilha. E `custo_real.carregar` ENGOLE a falha e devolve `{}`
(`custo_real.py:240-242`): sem chaves o teste media "nenhuma divergência
gravada" e passava; com elas, as divergências reais mudavam o número e ele
reprovava. Dois containers, dois vereditos, o mesmo commit.

A varredura de 17/12 mostrou que não era um arquivo: eram DOZE. É a Forma 6
inteira — *"restrição de ambiente se varre, não se corrige"* — e nenhum dos
dez verificadores perguntava isso.

O QUE ELE MEDE, E POR QUE ISSO BASTA
------------------------------------
Ele roda cada auto-teste num processo à parte com `sheets.cliente` e
`sheets.planilha` sob escuta, e reprova o auto-teste que CHEGA neles.

A escuta não troca nada: ela anota e chama o original. O auto-teste se
comporta igual com ou sem o verificador, então o verificador nunca inventa
uma falha que não existia — a primeira versão do `checar_tela` acusou o
inocente por trocar o que não devia, e alarme falso ensina a ignorar o
verificador.

E o recorte é uma INVARIANTE, não um palpite: auto-teste que nunca toca a
planilha não tem como depender das chaves. Quem toca pode depender — e quem
toca engolindo a exceção (o padrão desta base) depende EM SILÊNCIO, que é o
caso que ninguém vê.

O QUE ELE NÃO MEDE, dito em voz alta: outras dependências de ambiente — o
relógio (o container roda em UTC), variável do Railway, idioma, versão de
pacote. Quem chega a `requests`/`urllib` por fora do `sheets` também passa
por ele. Se um desses custar um deploy, o recorte aqui cresce.

NÃO TEM LISTA PRÓPRIA DE MÓDULOS. Ele pergunta ao `conferir.py`
(`modulos_com_autoteste` e `pede_autoteste`) — duas listas da mesma coisa
passariam a discordar, e a questão seria só quando (Forma 5).

NÃO MEDIDO É FALHA, E NÃO "ok". O `checar_navegador` imprime `PULADO` sem
Chromium e o `conferir.py` conta isso como verde: num container sem
Playwright, o verificador do clique sai verde sem medir nada. Aqui, módulo
que não pôde ser medido REPROVA — verde tem de significar medido.
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.dirname(os.path.abspath(__file__))

# Os pontos por onde todo acesso à planilha passa (`sheets.py:136` e `:157`).
# Os nove blocos de credencial viraram um só justamente para que exista UM
# lugar para escutar.
PORTAS = ("cliente", "planilha")

TETO_POR_MODULO = 300

SONDA = '''"""Roda um auto-teste com as portas da planilha sob escuta."""
import os, sys, runpy, atexit, traceback
sys.path.insert(0, %(raiz)r)
import sheets as _sh

# O ALVO é o argumento, e o `sys.argv` fica como o módulo espera encontrar —
# a primeira versão chamava `run_path(sys.argv[0])`, que é esta sonda: ela
# rodava a si mesma, não media nada e ainda assim fechava com @@FIM@@.
_ALVO = sys.argv[1]
sys.argv = [_ALVO] + sys.argv[2:]

_achados = []

def _linhas_do_modulo(arquivo):
    fora = []
    for q in traceback.extract_stack():
        if os.path.abspath(q.filename) == os.path.abspath(arquivo):
            fora.append("%%s:%%d" %% (os.path.basename(q.filename), q.lineno))
    return fora

for _nome in %(portas)r:
    _orig = getattr(_sh, _nome)

    def _escuta(*a, _nome=_nome, _orig=_orig, **k):
        _achados.append((_nome, tuple(_linhas_do_modulo(_ALVO))))
        return _orig(*a, **k)

    setattr(_sh, _nome, _escuta)

@atexit.register
def _fim():
    vistos = []
    for nome, linhas in _achados:
        if (nome, linhas) not in vistos:
            vistos.append((nome, linhas))
    for nome, linhas in vistos:
        sys.stderr.write("@@PLANILHA@@ %%s %%s\\n" %% (nome, ",".join(linhas[-3:])))
    sys.stderr.write("@@FIM@@\\n")

runpy.run_path(_ALVO, run_name="__main__")
'''


def _sonda_em(pasta):
    caminho = os.path.join(pasta, "_sonda_planilha.py")
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(SONDA % {"raiz": RAIZ, "portas": PORTAS})
    return caminho


def _um_modulo(sonda, raiz, nome, com_flag):
    """(nome, achados, erro). `achados` são as portas que ele alcançou."""
    cmd = [sys.executable, sonda, os.path.join(raiz, nome)]
    if com_flag:
        cmd.append("--autoteste")
    try:
        p = subprocess.run(cmd, cwd=raiz, capture_output=True, text=True,
                           timeout=TETO_POR_MODULO)
    except subprocess.TimeoutExpired:
        return nome, [], f"não medido: passou de {TETO_POR_MODULO}s"
    saida = (p.stdout or "") + (p.stderr or "")
    if "@@FIM@@" not in saida:
        return nome, [], f"não medido: o processo morreu sem fechar (saiu {p.returncode})"
    # Auto-teste que ABORTOU não foi medido: ele parou antes de chegar onde
    # quer que chegasse, e dizer "limpo" sobre ele é o furo do `PULADO`.
    # Exceção morta = saiu != 0 COM traceback; só imprimir a palavra não
    # conta (há teste que exercita erro e imprime o traceback de propósito,
    # e verificador que dá alarme falso é pior que nenhum).
    if p.returncode != 0 and "Traceback" in saida:
        return nome, [], "não medido: o auto-teste abortou com exceção"
    achados = [l[len("@@PLANILHA@@ "):].strip()
               for l in saida.splitlines() if l.startswith("@@PLANILHA@@ ")]
    return nome, achados, ""


def conferir(raiz=None, modulos=None, pede_flag=None, trabalhos=4):
    """([(modulo, achados)], [(modulo, erro)]). Quem chega à planilha, e quem
    não pôde ser medido."""
    raiz = raiz or RAIZ
    if modulos is None or pede_flag is None:
        sys.path.insert(0, RAIZ)
        import conferir as _cf
        modulos = modulos if modulos is not None else _cf.modulos_com_autoteste()
        pede_flag = pede_flag or _cf.pede_autoteste
    with tempfile.TemporaryDirectory() as d:
        sonda = _sonda_em(d)
        with ThreadPoolExecutor(trabalhos) as ex:
            res = list(ex.map(
                lambda n: _um_modulo(sonda, raiz, n, pede_flag(n)), modulos))
    tocam = [(n, a) for n, a, e in res if a and not e]
    mudos = [(n, e) for n, a, e in res if e]
    return sorted(tocam), sorted(mudos)


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        falhas = 0

        def ok(nome, cond):
            global falhas
            falhas += not cond
            print(("ok    " if cond else "FALHA ") + nome)

        # A SONDA É EXERCITADA DE VERDADE, num módulo que chega à planilha e
        # noutro que não chega — nos dois casos por subprocesso, como na
        # medição real. Guarda que só confere "não explodiu" não veria a
        # diferença entre os dois.
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "vai.py"), "w", encoding="utf-8") as f:
                f.write("import sheets\n"
                        'if __name__ == "__main__":\n'
                        "    try:\n"
                        "        sheets.planilha()\n"
                        "    except Exception:\n"
                        "        pass\n"
                        "    print('rodou')\n")
            with open(os.path.join(d, "nao_vai.py"), "w", encoding="utf-8") as f:
                f.write("import sheets\n"
                        'if __name__ == "__main__":\n'
                        "    sheets.planilha = lambda: {'duplo': True}\n"
                        "    print(sheets.planilha())\n")
            tocam, mudos = conferir(raiz=d, modulos=["vai.py", "nao_vai.py"],
                                    pede_flag=lambda n: False, trabalhos=2)
            nomes = [n for n, _ in tocam]
            ok("acha o auto-teste que CHEGA à planilha", nomes == ["vai.py"])
            ok("e deixa passar o que a trocou por um duplo",
               "nao_vai.py" not in nomes)
            ok("diz a linha do módulo que chegou lá",
               bool(tocam) and "vai.py:" in tocam[0][1][0])
            ok("ninguém ficou sem medição", mudos == [])

            # NENHUM RÓTULO DE ASSERÇÃO CONTÉM A PALAVRA "FALHA" (nem
            # "Traceback"). O `conferir.py` e o `checar_mutacao` decidem
            # reprovação por `_reprovou` (`conferir.py:128`), que procura
            # essas palavras na SAÍDA INTEIRA — então um teste que PASSA
            # dizendo "vira FALHA" é lido como teste que falhou. Foi o que
            # aconteceu aqui: a pré-checagem da mutação acusou este comando
            # de "já reprovar sem mutação nenhuma", com `falhas: 0` na tela.

            # NÃO MEDIDO REPROVA. Um módulo que trava não pode sair verde:
            # era assim que o `checar_navegador` saía "ok" sem Chromium.
            with open(os.path.join(d, "trava.py"), "w", encoding="utf-8") as f:
                f.write('if __name__ == "__main__":\n'
                        "    import time\n"
                        "    time.sleep(600)\n")
            _teto = TETO_POR_MODULO
            try:
                TETO_POR_MODULO = 2
                _t, _m = conferir(raiz=d, modulos=["trava.py"],
                                  pede_flag=lambda n: False, trabalhos=1)
                ok("módulo que não pôde ser medido reprova, em vez de sair 'ok'",
                   [n for n, _ in _m] == ["trava.py"])
            finally:
                TETO_POR_MODULO = _teto

            # Abortar com exceção também é "não medido".
            with open(os.path.join(d, "estoura.py"), "w", encoding="utf-8") as f:
                f.write('if __name__ == "__main__":\n'
                        "    raise RuntimeError('morri no meio')\n")
            # E imprimir a palavra "Traceback" saindo com zero NÃO é.
            with open(os.path.join(d, "fala_de_erro.py"), "w", encoding="utf-8") as f:
                f.write('if __name__ == "__main__":\n'
                        "    print('Traceback (most recent call last): "
                        "exercitei o erro de propósito')\n")
            _t2, _m2 = conferir(raiz=d, modulos=["estoura.py", "fala_de_erro.py"],
                                pede_flag=lambda n: False, trabalhos=2)
            ok("auto-teste que aborta com exceção também reprova",
               [n for n, _ in _m2] == ["estoura.py"])
            ok("e quem só imprime a palavra do erro, saindo com zero, passa",
               "fala_de_erro.py" not in [n for n, _ in _m2])

        # A lista de módulos vem do conferir.py, e não daqui.
        sys.path.insert(0, RAIZ)
        import conferir as _cf
        ok("a lista de módulos é a do conferir.py",
           callable(_cf.modulos_com_autoteste) and callable(_cf.pede_autoteste))

        print(f"\nfalhas: {falhas}")
        sys.exit(1 if falhas else 0)

    tocam, mudos = conferir()
    for nome, achados in tocam:
        print(f"FALHA {nome}: o auto-teste chega à planilha de verdade")
        for a in achados:
            print(f"      sheets.{a}")
    for nome, erro in mudos:
        print(f"FALHA {nome}: {erro}")
    total = len(tocam) + len(mudos)
    print(f"\n{'ok' if not total else 'FALHA'}    "
          f"{len(tocam)} auto-teste(s) dependente(s) do ambiente · "
          f"{len(mudos)} não medido(s)")
    sys.exit(1 if total else 0)
