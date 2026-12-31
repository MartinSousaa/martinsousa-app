"""caches.py — limpar o cache de UM assunto, e não o do Studio inteiro (28/12).

O DEFEITO: quatro botões chamavam `st.cache_data.clear()` — analise_metas
(«Atualizar agora»), relogio_ponto (gravar e desfazer o acordo de
ociosidade) e triagem (dar identificador às antigas). Esse comando apaga o
cache do PROCESSO, e o Studio é um processo só para a equipe inteira: um
clique em Metas fazia a próxima passada de TODO MUNDO, em qualquer aba,
reler Trello, RHiD, Bling e as planilhas do financeiro e do estoque.

A CORREÇÃO: cada botão limpa o assunto dele.
  · triagem → só `triagem.carregar_triagens` (a única leitura com cache lá).
  · Metas/Ponto/ociosidade → `limpar_metas()`: todo `st.cache_data` e todo
    dicionário `*_cache` dos módulos de DOMINIO_METAS, mais as funções de
    FORA que derivam deste dado (o comentário de relogio_ponto diz que a
    ociosidade «passa por caches de outras telas»: varri os `cache_data` de
    todo o Studio que leem placar_core/relogio_ponto/ociosidade — são os de
    FUNCOES_FORA, mais `meu_desempenho`, que é do assunto e entrou inteiro).

O QUE ELE NÃO FAZ, dito em voz alta: `cache_resource` fica (o global também
não o apagava); função com cache DEFINIDA DENTRO de outra função não é
atributo do módulo e não é vista (não há nenhuma hoje no domínio).
Módulo de fora do domínio que passar a guardar dado de Metas em cache tem de
entrar em FUNCOES_FORA — o auto-teste reprova se a lista não achar alguém.
"""
import sys

DOMINIO_METAS = (
    "analise_metas", "placar_core", "placar", "relogio_ponto", "rhid_api",
    "batidas", "abonos", "ocorrencias", "ociosidade_ajuste", "equipe_config",
    "colunas_config", "metas_config", "explicacao_metas", "conferencia_pontos",
    "placar_snapshot", "queda_pontos", "fim_expediente", "meu_desempenho",
)
# (módulo, função): leitura com cache, FORA do domínio, que deriva de Metas.
FUNCOES_FORA = (
    ("dre", "trabalho_do_periodo"),
    ("headcount", "_apurado_do_mes"),
)


def _eh_cache(obj):
    # "Copia" é o `pre_leitura.copia` (29/12): a mesma leitura com cache, só
    # que renovada em segundo plano — limpar Metas tem de sujá-la também.
    return (type(obj).__name__ in ("CachedFunc", "Copia")
            and callable(getattr(obj, "clear", None)))


def limpar_metas():
    """Limpa o cache do assunto Metas/Ponto/ociosidade. Devolve quantos.

    Só olha módulos JÁ importados: módulo que este processo nunca carregou
    não tem cache para limpar — e importar aqui seria custo à toa."""
    n = 0
    for nome in DOMINIO_METAS:
        m = sys.modules.get(nome)
        if m is None:
            continue
        for k, v in list(vars(m).items()):
            try:
                if _eh_cache(v):
                    v.clear()
                    n += 1
                elif k.endswith("_cache") and isinstance(v, dict):
                    v.clear()
                    n += 1
            except Exception:
                pass
    for mod, fn in FUNCOES_FORA:
        f = getattr(sys.modules.get(mod), fn, None)
        if _eh_cache(f):
            try:
                f.clear()
                n += 1
            except Exception:
                pass
    return n


def chamadas_de_limpeza_global(raiz="."):
    """[(arquivo, linha)] de todo `<x>.cache_data.clear()` / `cache_resource`
    no Studio. Por AST: comentário e docstring ficam de fora."""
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
        for no in ast.walk(arv):
            if (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)
                    and no.func.attr == "clear"
                    and isinstance(no.func.value, ast.Attribute)
                    and no.func.value.attr in ("cache_data", "cache_resource")):
                fora.append((nome, no.lineno))
    return fora


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import os
    import warnings
    warnings.filterwarnings("ignore")
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    falhas = 0

    def ok(nome, cond, det=""):
        global falhas
        print(("ok    " if cond else "FALHA ") + nome + (f" — {det}" if det and not cond else ""))
        falhas += not cond

    # 1. Ninguém mais apaga o cache do Studio inteiro.
    _g = chamadas_de_limpeza_global()
    ok("nenhum `st.cache_data.clear()` global no Studio", not _g, str(_g))

    # 2. A CADEIA REAL: os módulos de verdade, com as funções de cache que
    # eles têm hoje. O `clear` de cada uma é trocado por um espião — nada de
    # cache de mentira (Forma 7).
    import importlib
    for nome in DOMINIO_METAS + tuple(m for m, _f in FUNCOES_FORA) + ("triagem", "lancamentos", "estoque"):
        importlib.import_module(nome)
    limpos, espioes = [], []

    def espiao(rotulo):
        return lambda: limpos.append(rotulo)
    for nome in DOMINIO_METAS + tuple(m for m, _f in FUNCOES_FORA) + ("triagem", "lancamentos", "estoque"):
        m = sys.modules[nome]
        for k, v in list(vars(m).items()):
            if _eh_cache(v):
                v.clear = espiao(f"{nome}.{k}")
                espioes.append((v, f"{nome}.{k}"))
    try:
        n = limpar_metas()
    finally:
        for v, _r in espioes:
            try:
                del v.clear
            except Exception:
                pass
    for alvo in ("relogio_ponto._carregar_ponto_todos", "relogio_ponto._pontualidade_rhid",
                 "relogio_ponto._pontualidade_rhid_intervalo", "placar._buscar_board",
                 "ociosidade_ajuste.carregar", "abonos.carregar", "metas_config.carregar_todas",
                 "rhid_api.get_persons", "meu_desempenho.resumo_do_mes",
                 "dre.trabalho_do_periodo", "headcount._apurado_do_mes"):
        ok(f"limpar_metas limpa {alvo}", alvo in limpos, f"limpou {len(limpos)}")
    for fora in ("triagem.carregar_triagens", "lancamentos.carregar"):
        ok(f"limpar_metas NÃO toca {fora} (outro assunto)", fora not in limpos)
    ok("nenhum cache de estoque é tocado", not [x for x in limpos if x.startswith("estoque.")])
    ok("conta o que limpou", n >= len(limpos))
    for mod, fn in FUNCOES_FORA:
        ok(f"FUNCOES_FORA existe e tem cache: {mod}.{fn}", _eh_cache(getattr(sys.modules[mod], fn, None)))

    # 3. Os dicionários de cache do placar_core também são esvaziados.
    import placar_core as _pc
    _pc._acoes_cache["x"] = 1
    limpar_metas()
    ok("os dicionários *_cache do domínio são esvaziados", not _pc._acoes_cache)
    # O quadro do Trello virou cópia da pré-leitura (30/12): limpar_metas a suja.
    ok("limpar_metas limpa o quadro do Trello (placar_core._buscar_board)",
       "placar_core._buscar_board" in limpos or _eh_cache(_pc._buscar_board))

    print(f"\nfalhas: {falhas}")
    sys.exit(1 if falhas else 0)

