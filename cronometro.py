"""
cronometro.py — Onde os segundos são gastos, medido no servidor.

Por que existe
--------------
Uma medição de fora diz que a tela leva 13 segundos; não diz em quê. Toda
hipótese sobre isso — cache errando, planilha lenta, Trello lento, token
expirado — é palpite até alguém cronometrar cada chamada externa separadamente.
Este módulo faz isso e mostra o resultado dentro do Studio, para quem está
sentindo a lentidão poder ler sem depender de log de servidor.

Como usar
---------
    import cronometro, time
    t0 = time.perf_counter()
    ...
    cronometro.marcar("Trello: board", time.perf_counter() - t0)

Ou, quando o bloco é um `with` natural:

    with cronometro.medir("Trello: board"):
        ...

E, no fim da tela, `cronometro.painel()` para o gestor ver a conta.

O custo da própria medição é um time.perf_counter() por bloco. Fica ligado: uma
medição que só existe quando alguém lembra de ligar não pega o problema que
aparece uma vez por hora.
"""
import time

import streamlit as st

CHAVE = "_crono_render"
CHAVE_IDADE = "_crono_processo_inicio"

# Quando o processo subiu. Serve para cruzar a lentidao com a idade do processo:
# a degradacao medida virava a chave por volta dos 55 minutos, e sem este numero
# na tela nao da para saber se a proxima medicao esta antes ou depois da virada.
_INICIO_PROCESSO = time.time()


def idade_processo_min():
    return (time.time() - _INICIO_PROCESSO) / 60


def _lista():
    if CHAVE not in st.session_state:
        st.session_state[CHAVE] = []
    return st.session_state[CHAVE]


CHAVE_T0 = "_crono_t0"


def zerar():
    """Começa a contagem desta passada — e o relógio da TELA INTEIRA.
    A página também volta a zero: a passada cortada por `st.rerun()` não
    chega ao fim, e a soma dela entraria na passada seguinte (29/12)."""
    st.session_state[CHAVE] = []
    st.session_state[CHAVE_T0] = time.perf_counter()
    st.session_state[CHAVE_PAGINA] = 0.0
    st.session_state[CHAVE_PROFUNDIDADE] = 0


CHAVE_PAGINA = "_crono_pagina_s"     # o tempo da página (`medir_pagina` soma aqui)
CHAVE_PROFUNDIDADE = "_crono_pagina_prof"
CHAVE_GATILHO = "_crono_gatilho"     # quem pediu a passada, quando um callback sabe dizer
CHAVE_TELA_ANTES = "_crono_tela_antes"


def _uma_palavra(t):
    return "_".join(str(t or "-").split()) or "-"


def linha_da_passada(total_s, pagina_s, gatilho, tela):
    """A linha do log de TODA passada, de TODA tela (Triagem, 28/12: «mapeie
    todas as abas em que a mesma coisa acontece»). Pura. `comum` = o que o
    app.py faz em volta da página (menu, sidebar, chat, rascunho) — se ele
    pesa em todas, a causa é comum e se corrige uma vez. Sem dado pessoal:
    a tela vem sem o token da URL (`medidor_tela.tela`)."""
    ms = lambda s: int(round(max(float(s or 0.0), 0.0) * 1000))
    return (f"PASSADA total={ms(total_s)}ms pagina={ms(pagina_s)}ms "
            f"comum={ms(max(float(total_s or 0) - float(pagina_s or 0), 0.0))}ms "
            f"gatilho={_uma_palavra(gatilho)} tela={_uma_palavra(tela)}")


def gatilho_da_passada(ss, tela_agora):
    """`bipe`/`entrada_manual`/… (o callback marcou), `troca_tela` (a tela
    ou o modo mudou desde a passada anterior) ou `outro`. Consome a marca."""
    g = ss.pop(CHAVE_GATILHO, None)
    antes = ss.get(CHAVE_TELA_ANTES)
    ss[CHAVE_TELA_ANTES] = tela_agora
    if g:
        return g
    return "troca_tela" if antes is not None and antes != tela_agora else "outro"


def medir_pagina(fn):
    """Chama `fn()` e soma o tempo dela como PÁGINA (29/12).

    Mora no `_navegar` do app.py, por onde TODA tela passa — e não no
    `_abrir`, que só as abas de Operação usavam: Gestão › Operacional (o
    Estoque, as Devoluções) chega por `gestao._abrir_tela`, e o log de
    produção mostrou pagina=0ms em todas as passadas. Navegação dentro de
    navegação (a seção e a aba dela) conta UMA vez: só a camada de fora soma.
    """
    ss = st.session_state
    prof = int(ss.get(CHAVE_PROFUNDIDADE, 0) or 0)
    ss[CHAVE_PROFUNDIDADE] = prof + 1
    t0 = time.perf_counter()
    try:
        return fn()
    finally:
        ss[CHAVE_PROFUNDIDADE] = prof
        if prof == 0:
            ss[CHAVE_PAGINA] = float(ss.get(CHAVE_PAGINA, 0.0) or 0.0) + time.perf_counter() - t0


def fim_da_passada(tela):
    """O FIM do app.py (29/12): a linha BIPE_TEMPO do Estoque (se ele já foi
    carregado neste processo) e a linha PASSADA. Devolve a PASSADA, ou "".

    Uma função, e não um bloco solto no app.py: o `checar_navegador` a chama
    no fim do app dele, num Streamlit de verdade, e exige as duas linhas no
    log — o bloco solto nunca tinha sido visto rodar. Nunca levanta."""
    import sys as _sys
    ss = st.session_state
    t0 = ss.get(CHAVE_T0)
    try:
        et = _sys.modules.get("estoque_tela")
        if et is not None:
            et.fechar_cronometro(t0)
    except Exception:
        pass
    if not t0:
        return ""
    try:
        linha = linha_da_passada(time.perf_counter() - t0, ss.pop(CHAVE_PAGINA, 0.0),
                                 gatilho_da_passada(ss, tela), tela)
    except Exception:
        return ""
    print(linha, flush=True)
    return linha


def divisao(total_tela, fontes):
    """(fontes, resto) em segundos. Pura.

    O que a pessoa espera ao clicar é a TELA INTEIRA; as fontes externas são
    só uma parte. Sem o total, o painel dizia quanto custou o Trello e não
    dizia se ele era 90% da espera ou 10% (dono, 06/12: «quanto cairia de 1
    minuto?»). O resto é cálculo e desenho — o que a leitura em segundo plano
    NÃO tira da espera."""
    total_tela = max(float(total_tela or 0.0), 0.0)
    fontes = min(max(float(fontes or 0.0), 0.0), total_tela) if total_tela else max(float(fontes or 0.0), 0.0)
    return fontes, max(total_tela - fontes, 0.0)


class medir:
    """Cronometra um bloco e guarda o resultado da passada atual."""

    def __init__(self, rotulo, detalhe=""):
        self.rotulo = rotulo
        self.detalhe = detalhe

    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        try:
            _lista().append({
                "rotulo": self.rotulo,
                "detalhe": self.detalhe,
                "seg": time.perf_counter() - self.t0,
            })
        except Exception:
            pass
        return False


def marcar(rotulo, seg, detalhe=""):
    """Registra uma medição já feita — para quem cronometra por dentro."""
    try:
        _lista().append({"rotulo": rotulo, "detalhe": detalhe, "seg": float(seg)})
    except Exception:
        pass


class medir:
    """`with cronometro.medir("Trello: board"):` — mede o bloco e registra.

    O docstring deste módulo prometia esta forma desde o início e ela nunca
    existiu: quem seguia o exemplo tomava AttributeError. Escrever agora é
    mais barato que corrigir o docstring, porque `with` é como se mede um
    bloco — e um exemplo que não roda é pior que exemplo nenhum.
    """

    def __init__(self, rotulo, detalhe=""):
        self.rotulo, self.detalhe, self._t0 = rotulo, detalhe, None

    def __enter__(self):
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, *_exc):
        # Nunca engole o erro do bloco: medir não pode mudar o que aconteceu
        # dentro dele. Devolve False, então a exceção segue subindo.
        try:
            marcar(self.rotulo, time.perf_counter() - (self._t0 or 0),
                   self.detalhe)
        except Exception:
            pass
        return False


def painel(titulo="⏱️ Onde foram os segundos desta tela"):
    """Mostra a conta da passada atual. Só faz sentido para quem investiga."""
    medidas = list(_lista())
    total = sum(m["seg"] for m in medidas)
    t0 = st.session_state.get(CHAVE_T0)
    tela = (time.perf_counter() - t0) if t0 else 0.0
    _f, resto = divisao(tela, total)
    with st.expander(f"{titulo} — tela {tela:.1f}s · fontes externas {total:.1f}s "
                     f"em {len(medidas)} chamada(s) · cálculo e desenho {resto:.1f}s · "
                     f"processo com {idade_processo_min():.0f} min", expanded=False):
        if not medidas:
            st.caption("Nenhuma chamada externa nesta passada — veio tudo de cache.")
            return
        # Agrupa por rotulo: o que interessa e qual FONTE custa, nao cada
        # chamada isolada.
        por_rotulo = {}
        for m in medidas:
            d = por_rotulo.setdefault(m["rotulo"], {"n": 0, "seg": 0.0, "detalhes": []})
            d["n"] += 1
            d["seg"] += m["seg"]
            if m["detalhe"]:
                d["detalhes"].append(m["detalhe"])
        linhas = ["| Fonte | Chamadas | Tempo | % |", "|---|---:|---:|---:|"]
        for rotulo, d in sorted(por_rotulo.items(), key=lambda kv: -kv[1]["seg"]):
            pct = (d["seg"] / total * 100) if total else 0
            linhas.append(f"| {rotulo} | {d['n']} | {d['seg']:.2f}s | {pct:.0f}% |")
        st.markdown("\n".join(linhas))
        for rotulo, d in por_rotulo.items():
            if d["detalhes"]:
                st.caption(f"{rotulo}: " + " · ".join(d["detalhes"][:6]))


if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    ok("divisao: 60 s de tela com 45 s de fontes deixa 15 s de cálculo",
       divisao(60, 45) == (45, 15))
    ok("divisao: fonte maior que a tela (relógios diferentes) não dá resto negativo",
       divisao(10, 12) == (10, 0))
    ok("divisao: sem relógio da tela, o resto é zero e as fontes aparecem",
       divisao(0, 3) == (3, 0))
    # A LINHA DE TODA PASSADA (28/12)
    ok("linha_da_passada: total, página, comum, gatilho e tela numa linha chave=valor",
       linha_da_passada(1.2346, 0.4, "troca_tela", "Gestão > Operacional > 📦 Estoque > ⬆ Saída")
       == "PASSADA total=1235ms pagina=400ms comum=835ms gatilho=troca_tela "
          "tela=Gestão_>_Operacional_>_📦_Estoque_>_⬆_Saída")
    _ss_g = {}
    _g1 = gatilho_da_passada(_ss_g, "A")
    _g2 = gatilho_da_passada(_ss_g, "A")
    _g3 = gatilho_da_passada(_ss_g, "B")
    _ss_g[CHAVE_GATILHO] = "bipe"
    _g4 = gatilho_da_passada(_ss_g, "B")
    _g5 = gatilho_da_passada(_ss_g, "B")
    ok("gatilho_da_passada: 1ª passada e mesma tela = outro; tela/modo mudou = troca_tela; "
       "a marca do callback vale UMA passada",
       (_g1, _g2, _g3, _g4, _g5) == ("outro", "outro", "troca_tela", "bipe", "outro"))
    import ast as _ast_p, os as _os_p
    _app = open(_os_p.path.join(_os_p.path.dirname(_os_p.path.abspath(__file__)), "app.py"),
                encoding="utf-8").read()
    _arv = _ast_p.parse(_app)
    _chama = lambda nome: [n for n in _ast_p.walk(_arv) if isinstance(n, _ast_p.Call)
                           and getattr(n.func, "attr", "") == nome]
    _nav = next(n for n in _ast_p.walk(_arv) if isinstance(n, _ast_p.FunctionDef) and n.name == "_navegar")
    ok("app.py: chama o fim da passada UMA vez, no nível do módulo (não dentro de função)",
       len(_chama("fim_da_passada")) == 1
       and any(isinstance(n, _ast_p.Try) and "fim_da_passada" in _ast_p.unparse(n) for n in _arv.body))
    ok("app.py: o `_navegar` (por onde TODA tela passa) mede a página com `medir_pagina`",
       "medir_pagina(" in _ast_p.unparse(_nav))

    # medir_pagina e fim_da_passada pela CADEIA: o session_state é um dict
    # (como nos outros auto-testes) e a linha sai no stdout de verdade.
    import io as _io_p, contextlib as _ctx_p, sys as _sys_p, types as _types_p
    _ss_antes = st.session_state
    try:
        st.session_state = {}
        zerar()
        st.session_state[CHAVE_PAGINA] = 9.0          # sobra de uma passada cortada por st.rerun()
        zerar()
        _sobra = st.session_state[CHAVE_PAGINA]
        medir_pagina(lambda: medir_pagina(lambda: time.sleep(0.05)))   # seção > aba
        _uma_vez = st.session_state[CHAVE_PAGINA]
        try:
            medir_pagina(lambda: 1 / 0)                 # a página que quebra (ou o st.rerun)
        except ZeroDivisionError:
            pass
        _prof = st.session_state[CHAVE_PROFUNDIDADE]
        _vistos = []
        _sys_p.modules["estoque_tela"] = _types_p.SimpleNamespace(
            fechar_cronometro=lambda t0: _vistos.append(t0) or print("BIPE_TEMPO total=1ms"))
        _out = _io_p.StringIO()
        with _ctx_p.redirect_stdout(_out):
            _linha = fim_da_passada("gestao > 📦 Operacional > 📦 Estoque > ⬆ Saída")
    finally:
        st.session_state = _ss_antes
        _sys_p.modules.pop("estoque_tela", None)
    ok(f"zerar: a página começa em 0 (a passada cortada não soma na seguinte) ({_sobra})", _sobra == 0.0)
    ok(f"medir_pagina: seção dentro de seção conta UMA vez ({_uma_vez:.3f} s)", 0.04 < _uma_vez < 0.09)
    ok("medir_pagina: a página que levanta devolve a profundidade a 0", _prof == 0)
    ok(f"fim_da_passada: BIPE_TEMPO do Estoque e PASSADA com a página no log ({_out.getvalue().strip()!r})",
       _vistos and "BIPE_TEMPO" in _out.getvalue() and _linha.startswith("PASSADA ")
       and "pagina=0ms" not in _linha and _linha in _out.getvalue())
    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
