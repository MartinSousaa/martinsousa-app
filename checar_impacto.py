"""checar_impacto.py — quem mais lê o que este commit mudou.

POR QUE ESTE ARQUIVO EXISTE
---------------------------
O dono, depois de a terceira correção seguida precisar de uma segunda
correção: *"como consegue programar algo que travaria outra coisa?"*

A resposta honesta é que o padrão é sempre o mesmo. Eu mudo uma coisa e não
listo quem lê ela:

    `tipo_canonico` passou a devolver o rótulo oficial — e o índice do plano
    era feito com o rótulo cru. A copy exata sumiu do prompt, em produção.

    O limite de fotos subiu de três para seis — e ninguém perguntou o que
    limita além da quantidade. Seis fotos de 10MB são timeout.

    `BLOCOS[5]` virou 4 — e a caneca tinha cinco cotas. A última sumiria.

E quando ele perguntou se eu ia seguir a regra de mapear o estrago antes, a
resposta tinha de ser não: a regra de resumir está no CLAUDE.md desde o
começo e eu escrevo longo mesmo assim. Regra escrita eu derivo.

Então isto aqui não é uma regra. É um passo que roda, e que reprova.

O QUE ELE FAZ
-------------
Olha o diff, acha os nomes de topo que mudaram (funções, constantes), e para
cada um pergunta:

    1. quem mais lê este nome?
    2. existe guarda cobrindo ele — auto-teste do módulo ou `checar_prompts.py`?

Nome mudado, com leitor em outro arquivo, e sem guarda nenhuma: reprova.

O QUE ELE NÃO FAZ
-----------------
Não entende semântica. Ele não sabe se a guarda testa a coisa certa — só que
existe uma. Isso é de propósito: uma ferramenta que tentasse julgar
qualidade erraria em silêncio, e silêncio aqui é o defeito que se quer matar.

COMO USAR
---------
    python3 checar_impacto.py                 # contra o que está em main
    python3 checar_impacto.py --contra HEAD~1
    python3 checar_impacto.py --listar        # só o mapa, sem reprovar
"""

import argparse
import os
import re
import subprocess
import sys

# Arquivos que SÃO guarda: encontrar o nome aqui já conta como coberto.
#
# ESTE ARQUIVO NÃO ESTÁ NA LISTA, E O TESTE FOI QUEM MOSTROU POR QUÊ.
#
# A primeira versão se incluía. Resultado: como o docstring aqui em cima cita
# `tipo_canonico` para explicar o defeito histórico, o próprio verificador
# dava `tipo_canonico` como coberto — e a prova que eu montei para ver se ele
# reprovava passou verde.
#
# É o mesmo defeito que ele existe para achar: uma guarda que combina com o
# que eu já tinha escrito. Quem confere não pode ser a própria cobertura.
# `checar_tela.py` entra aqui porque ele É uma guarda: desenha a tela inteira
# e reprova o que quebra. Sem ele na lista, toda função de tela que ele cobre
# aparecia como "sem guarda" — e um verificador que acusa o que já está
# coberto ensina a ignorar o verificador.
# `checar_alcance.py` entra pela MESMA razao do `checar_tela.py`: ele E uma
# guarda — varre o repositorio inteiro e reprova capacidade que existe num
# irmao e falta no outro. Sem ele na lista, tudo que nasce dentro dele
# (`CONSISTENTES_UTC`, por exemplo) aparecia como "sem guarda" tendo guarda
# propria ao lado. Verificador que acusa o que ja esta coberto ensina a ser
# ignorado.
GUARDAS = ("checar_prompts.py", "checar_ordem.py", "auditar.py",
           "checar_tela.py", "checar_alcance.py")

# Nomes cuja mudança não precisa de guarda: são texto de tela, não regra.
IGNORAR = re.compile(r"^(_?[a-z]*(msg|titulo|label|rotulo|texto_ajuda)[a-z_]*)$")


def _git(*args):
    try:
        return subprocess.run(["git"] + list(args), capture_output=True,
                              text=True, timeout=60).stdout
    except Exception:
        return ""


def _ler_arquivo(caminho):
    with open(caminho, encoding="utf-8") as fh:
        return fh.read()


def _nomes_do_diff(diff, ler=_ler_arquivo):
    """{arquivo: {nomes}} de um `git diff -U0`. `ler` lê o arquivo de hoje
    (para achar o `def` debaixo de um decorador trocado)."""
    por_arquivo, atual = {}, None
    # A hunk que só troca o DECORADOR de uma função (29/12: 42 leitores
    # trocaram `@st.cache_data` por `@pre_leitura.copia`): o git põe no
    # contexto o `def` ANTERIOR, que não mudou — e quem mudou é o `def` de
    # BAIXO. A hunk é guardada e decidida no fim dela.
    hunk = {"ctx": None, "ini": 0, "linhas": []}

    def _fecha_hunk():
        if not atual or hunk["ctx"] is None and not hunk["linhas"]:
            return
        mais = [l for l in hunk["linhas"] if l.strip()]
        if mais and all(l.startswith("@") for l in mais):
            try:
                texto = ler(atual).splitlines()
            except OSError:
                texto = []
            for l in texto[max(hunk["ini"] - 1, 0):]:
                m = re.match(r"(?:async\s+)?def\s+(\w+)|class\s+(\w+)", l)
                if m:
                    por_arquivo[atual].add(m.group(1) or m.group(2))
                    break
        elif hunk["ctx"]:
            por_arquivo[atual].add(hunk["ctx"])

    for linha in diff.splitlines():
        if linha.startswith("+++ b/"):
            _fecha_hunk()
            hunk.update(ctx=None, ini=0, linhas=[])
            atual = linha[6:].strip()
            por_arquivo.setdefault(atual, set())
        elif linha.startswith("@@") and atual:
            _fecha_hunk()
            # O git escreve o contexto da hunk depois do segundo @@ — é ali
            # que vem `def nome(` ou a linha de atribuição.
            cauda = linha.split("@@")[-1]
            m = re.search(r"\b(?:def|class)\s+(\w+)", cauda)
            mi = re.search(r"\+(\d+)", linha)
            hunk.update(ctx=m.group(1) if m else None,
                        ini=int(mi.group(1)) if mi else 0, linhas=[])
        elif linha.startswith("-") and atual and not linha.startswith("---"):
            hunk["linhas"].append(linha[1:])
        elif linha.startswith("+") and atual and not linha.startswith("+++"):
            corpo = linha[1:]
            hunk["linhas"].append(corpo)
            m = re.match(r"(?:def|class)\s+(\w+)", corpo)
            if m:
                por_arquivo[atual].add(m.group(1))
            m = re.match(r"([A-Z_][A-Z0-9_]{2,})\s*=", corpo)
            if m:
                por_arquivo[atual].add(m.group(1))
    _fecha_hunk()
    return por_arquivo


def nomes_mudados(contra):
    """{arquivo: [nomes de topo tocados pelo diff]}.

    ARQUIVO NOVO AINDA NÃO RASTREADO CONTA COMO MUDANÇA INTEIRA.

    `git diff` não enxerga arquivo que nunca foi adicionado — e por isso um
    MÓDULO INTEIRO podia subir sem passar por aqui. Aconteceu em 29/09 com o
    `conferencia_pontos.py`: ele só foi acusado DEPOIS do commit, quando já
    tinha ido junto um `_pontos_do_card` que duplicava o `placar._num`.

    "Ainda não commitado" é exatamente quando este verificador mais serve:
    depois do push, a pergunta "quem mais lê isto?" já custou um deploy.
    """
    diff = _git("diff", "-U0", contra, "--", "*.py")
    novos = [n for n in _git("ls-files", "--others", "--exclude-standard",
                             "--", "*.py").split() if n.endswith(".py")]
    if not diff.strip() and not novos:
        return {}
    por_arquivo = _nomes_do_diff(diff)
    # O arquivo novo entra INTEIRO: todo nome de topo dele é nome novo.
    import ast as _ast_imp
    for _n in novos:
        try:
            _arv = _ast_imp.parse(open(_n, encoding="utf-8").read())
        except (SyntaxError, OSError):
            continue
        _nomes = por_arquivo.setdefault(_n, set())
        for _t in _arv.body:
            if isinstance(_t, (_ast_imp.FunctionDef, _ast_imp.AsyncFunctionDef,
                               _ast_imp.ClassDef)):
                _nomes.add(_t.name)
            elif (isinstance(_t, _ast_imp.Assign) and len(_t.targets) == 1
                  and isinstance(_t.targets[0], _ast_imp.Name)
                  and _t.targets[0].id.isupper()):
                _nomes.add(_t.targets[0].id)

    return {a: sorted(n for n in ns if n and not IGNORAR.match(n))
            for a, ns in por_arquivo.items() if ns}


def leitores(nome, dono):
    """{arquivo: quantas vezes lê}, fora do arquivo onde o nome mora.

    Só conta arquivo que IMPORTA o módulo dono. Sem isso, uma função chamada
    `main` aparecia como "lida por oito arquivos" — todos com um `main` só
    deles, nenhum falando com este. Ruído assim faz a saída virar papel de
    parede, e papel de parede não se lê.
    """
    modulo = os.path.splitext(os.path.basename(dono))[0]
    achados = {}
    for raiz, _dirs, arquivos in os.walk("."):
        if any(p in raiz for p in (".git", "__pycache__", "node_modules")):
            continue
        for arq in arquivos:
            if not arq.endswith(".py"):
                continue
            caminho = os.path.normpath(os.path.join(raiz, arq))
            try:
                texto = open(caminho, encoding="utf-8").read()
            except Exception:
                continue
            mesmo_arquivo = caminho.endswith(os.path.basename(dono))
            if not mesmo_arquivo and not re.search(
                    r"^\s*(?:import\s+" + re.escape(modulo)
                    + r"\b|from\s+" + re.escape(modulo) + r"\s+import)",
                    texto, re.M):
                continue
            n = len(re.findall(r"\b" + re.escape(nome) + r"\b", texto))
            if mesmo_arquivo:
                n -= len(re.findall(
                    r"^(?:def|class)\s+" + re.escape(nome) + r"\b", texto,
                    re.M))
                n -= len(re.findall(
                    r"^" + re.escape(nome) + r"\s*=", texto, re.M))
            if n > 0:
                achados[caminho] = n
    return achados


def tem_guarda(nome, dono):
    """O nome aparece em alguma guarda, ou no auto-teste do próprio módulo?"""
    onde = []
    for g in GUARDAS:
        if os.path.exists(g) and re.search(r"\b" + re.escape(nome) + r"\b",
                                           open(g, encoding="utf-8").read()):
            onde.append(g)
    # Auto-teste do próprio módulo: a parte depois de `if __name__`.
    try:
        texto = open(dono, encoding="utf-8").read()
        corte = texto.find('if __name__')
        if corte > 0 and re.search(r"\b" + re.escape(nome) + r"\b",
                                   texto[corte:]):
            onde.append(f"{os.path.basename(dono)} (auto-teste)")
    except Exception:
        pass
    return onde


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--contra", default="origin/main",
                    help="com o que comparar (padrão: origin/main)")
    ap.add_argument("--listar", action="store_true",
                    help="mostra o mapa e não reprova")
    args = ap.parse_args()

    # Sem a referencia, `git diff` falha calado e a lista vem vazia — e
    # "lista vazia" e o veredito "nada mudou". Verde sem ter comparado nada.
    _ref = subprocess.run(["git", "rev-parse", "--verify", "--quiet",
                           args.contra + "^{commit}"],
                          capture_output=True, text=True)
    if _ref.returncode != 0:
        print(f"FALHA  a referencia nao existe neste clone: {args.contra}. "
              f"Rode `git fetch origin main` e confira de novo.")
        return 1

    mudados = nomes_mudados(args.contra)
    if not mudados:
        print(f"ok    nenhum nome de topo mudou contra {args.contra}")
        return 0

    falhas = 0
    for arquivo, nomes in sorted(mudados.items()):
        print(f"\n{arquivo}")
        for nome in nomes:
            lidos = leitores(nome, arquivo)
            fora = {a: n for a, n in lidos.items()
                    if os.path.basename(a) != os.path.basename(arquivo)
                    and os.path.basename(a) not in GUARDAS}
            guardas = tem_guarda(nome, arquivo)
            marca = "ok " if (guardas or not fora) else "SEM GUARDA"
            print(f"  {marca:11} {nome}")
            if fora:
                print("              lido por: "
                      + ", ".join(f"{os.path.basename(a)}×{n}"
                                  for a, n in sorted(fora.items())))
            if guardas:
                print("              guarda:   " + ", ".join(guardas))
            if fora and not guardas and not args.listar:
                falhas += 1

    if args.listar:
        print("\n(--listar: nada reprovado)")
        return 0
    if falhas:
        print(f"\nFALHA  {falhas} nome(s) mudado(s) com leitor em outro "
              "arquivo e sem guarda nenhuma.")
        print("       Escreva a guarda ANTES de subir — depois, ela sai "
              "parecida com o que você já fez.")
    else:
        print("\nok    todo nome mudado com leitor fora tem guarda")
    return falhas


def _autoteste():
    """Ele enxerga ARQUIVO NOVO ainda não rastreado?

    29/09: `conferencia_pontos.py` subiu sem passar por aqui, porque `git
    diff` não vê arquivo que nunca foi adicionado. Foi junto um
    `_pontos_do_card` que duplicava o `placar._num` — duas leituras do mesmo
    campo, na tela criada para encerrar a discussão sobre o número.

    "Ainda não commitado" é exatamente quando este verificador mais serve.

    O caso é PLANTADO num arquivo temporário do próprio repositório, e
    apagado no `finally`: verificador que deixa lixo atrás é pior que
    verificador nenhum.
    """
    falhas = 0

    def ok(nome, cond):
        nonlocal falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    alvo = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "zz_autoteste_impacto.py")
    try:
        with open(alvo, "w", encoding="utf-8") as fh:
            fh.write("def _zz_funcao_plantada(x):\n    return x\n\n\n"
                     "ZZ_CONSTANTE_PLANTADA = 1\n")
        achados = nomes_mudados("origin/main")
        nomes = achados.get("zz_autoteste_impacto.py", [])
        ok("arquivo novo NÃO rastreado entra na varredura",
           "zz_autoteste_impacto.py" in achados)
        ok("e todo nome de topo dele conta como nome novo",
           "_zz_funcao_plantada" in nomes and "ZZ_CONSTANTE_PLANTADA" in nomes)
    finally:
        try:
            os.remove(alvo)
        except OSError:
            pass

    achados = nomes_mudados("origin/main")
    ok("e ele some da varredura quando o arquivo some",
       "zz_autoteste_impacto.py" not in achados)

    # O DECORADOR TROCADO (29/12): a hunk que só troca a linha `@...` de
    # uma função é da função de BAIXO, e não do `def` de cima que o git põe
    # no contexto — eram 42 alarmes falsos no `pre_leitura`.
    _diff_t = ("+++ b/zz.py\n"
               "@@ -9 +9 @@ def _de_cima():\n"
               "-@st.cache_data(ttl=600)\n"
               "+@__import__(\"pre_leitura\").copia(600)\n"
               "@@ -20 +20 @@ def _outra():\n"
               "-    return 1\n"
               "+    return 2\n")
    _arq_t = "\n" * 8 + "@x\ndef de_baixo():\n    pass\n"
    _n_t = _nomes_do_diff(_diff_t, ler=lambda c: _arq_t).get("zz.py", set())
    ok("decorador trocado conta para a função de BAIXO", "de_baixo" in _n_t)
    ok("e não para o def de cima do contexto", "_de_cima" not in _n_t)
    ok("hunk comum continua contando o def do contexto", "_outra" in _n_t)

    # REFERENCIA QUE NAO EXISTE E VERMELHO, NAO "NADA MUDOU". 02/10: num
    # clone sem `origin/main` o `git diff` falhava calado, a lista vinha
    # vazia, e a conferencia imprimia "nenhum nome de topo mudou" sem ter
    # comparado nada. Roda o modo de verdade e le o codigo de saida.
    _r = subprocess.run([sys.executable, os.path.abspath(__file__),
                         "--contra", "origin/zz-nao-existe"],
                        capture_output=True, text=True, timeout=120)
    ok("contra uma referencia que nao existe, reprova em vez de dizer ok",
       _r.returncode != 0 and "referencia nao existe" in _r.stdout)
    print("\nfalhas:", falhas)
    return falhas


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        sys.exit(1 if _autoteste() else 0)
    sys.exit(main())
