"""medidor_tela.py — o que a equipe sente no uso, medido em produção (25/12).

Dono, 25/12: «Tem como mapear esses tipos de problema no sistema antes deles
acontecerem?». O `checar_jornadas` percorre a rotina num navegador antes de
subir; este registra, em PRODUÇÃO, as duas coisas que ele não tem como saber
de antemão:

  LENTA             a passada da tela levou mais de LIMITE_S (o tempo é o da
                    tela inteira que o `cronometro` já conta, sem relógio novo)
  MUDOU SEM CLIQUE  o modo, a aba ou a sub-aba terminou a passada diferente do
                    que começou — o clique já está no começo, então a troca
                    foi do código (o «voltou para a Saída sozinho»)

Com usuário, tela e segundos, na aba `medidor_tela`. Guarda DIAS dias.

CUSTO POR PASSADA (passo 8 do @): um dicionário com meia dúzia de chaves no
começo e no fim, e um `append` em memória quando há o que registrar. NADA de
rede no desenho: a fila vai à planilha em LOTE, por uma thread, a cada
INTERVALO_S ou quando passa de LOTE linhas.

O QUE ELE NÃO VÊ, dito em voz alta: a passada interrompida por `st.rerun()`
ou `st.stop()` não chega ao fim, e não é medida; e o tempo é o do servidor —
a rede até o navegador fica de fora.
"""
import threading
import time
from datetime import datetime, timedelta

ABA = "medidor_tela"
COLUNAS = ["quando", "usuario", "tela", "tipo", "segundos", "detalhe"]
LIMITE_S = 1.0
DIAS = 30
LOTE = 50
INTERVALO_S = 300
LENTA = "lenta"
MUDOU = "mudou sem clique"
# O estado de cada tela que NÃO mora na URL. O resto da navegação o Studio já
# escreve na URL (seção, aba, sub-aba), e é de lá que a tela é lida.
MODOS_INTERNOS = ("est_modo", "est_sai_vista", "home_aba")
# Parâmetro da URL que NUNCA vai ao registro: o `_s` é o token do login.
FORA_DA_URL = ("_s", "code", "state", "shop_id", "main_account_id")

_TRAVA = threading.Lock()
_FILA = []
_ESTADO = {"thread": None, "ultima_limpeza": ""}


# ── Puras ───────────────────────────────────────────────────────────────────
def chaves_de_navegacao(ss, qp):
    """As chaves do session_state que guardam ONDE a pessoa está. Pura.

    O seletor da barra do app guarda em `_nav_<param>__widget`; os da Gestão
    usam o próprio nome do parâmetro da URL; e os modos internos são a lista
    acima."""
    fora = [k for k in ss.keys() if isinstance(k, str) and k.startswith("_nav_") and k.endswith("__widget")]
    fora += [k for k in qp.keys() if k in ss and k not in FORA_DA_URL]
    fora += [k for k in MODOS_INTERNOS if k in ss]
    return sorted(set(fora))


def foto(ss, qp):
    """{chave: valor} da navegação agora. Pura."""
    return {k: str(ss.get(k)) for k in chaves_de_navegacao(ss, qp)
            if isinstance(ss.get(k), (str, int, float))}


def tela(qp, ss=None):
    """«Gestão > Operacional > 📦 Estoque > ⬆ Saída» — a URL sem o token. Pura."""
    partes = [str(v) for k, v in qp.items() if k not in FORA_DA_URL and str(v).strip()]
    for k in MODOS_INTERNOS:
        if ss is not None and ss.get(k):
            partes.append(str(ss.get(k)))
    return " > ".join(partes)[:200]


def registros_da_passada(antes, depois, segundos, usuario, onde, agora):
    """As linhas a registrar desta passada (nenhuma, quase sempre). Pura."""
    fora = []
    quando = agora.strftime("%Y-%m-%d %H:%M:%S")
    if segundos is not None and segundos > LIMITE_S:
        fora.append([quando, usuario or "", onde, LENTA, round(float(segundos), 2), ""])
    mudou = [f"{k}: {antes[k]} → {depois[k]}" for k in sorted(antes)
             if k in depois and antes[k] != depois[k]]
    if mudou:
        fora.append([quando, usuario or "", onde, MUDOU,
                     round(float(segundos or 0), 2), "; ".join(mudou)[:300]])
    return fora


def piores(linhas, agora, dias=7, n=5):
    """As `n` piores telas dos últimos `dias` — o que o Analista leva ao dono
    uma vez por semana. [(tela, tipo, vezes, pior_s, mediana_s)]. Pura."""
    corte = (agora - timedelta(days=dias)).strftime("%Y-%m-%d")
    g = {}
    for l in linhas or []:
        l = dict(zip(COLUNAS, l)) if isinstance(l, (list, tuple)) else l
        if str(l.get("quando", ""))[:10] < corte:
            continue
        k = (str(l.get("tela", "")), str(l.get("tipo", "")))
        try:
            s = float(l.get("segundos") or 0)
        except (TypeError, ValueError):
            s = 0.0
        g.setdefault(k, []).append(s)
    fora = []
    for (t, tp), ss in g.items():
        ss = sorted(ss)
        fora.append((t, tp, len(ss), ss[-1], ss[len(ss) // 2]))
    # «Mudou sem clique» pesa mais que lenta: a pessoa perde o lugar.
    return sorted(fora, key=lambda x: (x[1] != MUDOU, -x[2] * x[4] - x[2], x[0]))[:n]


def linhas_vencidas(datas, agora, dias=DIAS):
    """Quantas linhas do TOPO (as mais antigas) já passaram de `dias`. Pura.
    A aba só recebe linha no fim, então o vencido está sempre em cima."""
    corte = (agora - timedelta(days=dias)).strftime("%Y-%m-%d")
    n = 0
    for d in datas:
        if str(d)[:10] < corte:
            n += 1
        else:
            break
    return n


# ── A passada ───────────────────────────────────────────────────────────────
def inicio(ss, qp):
    """No começo da passada, depois do login: guarda onde a pessoa está."""
    try:
        ss["_med_antes"] = foto(ss, qp)
    except Exception:
        pass


def fim(ss, qp, usuario, segundos, agora=None):
    """No fim da passada: compara, e põe na fila o que passou do limite."""
    try:
        antes = ss.get("_med_antes")
        if antes is None:
            return []
        import placar_core as _pc
        agora = agora or datetime.now(_pc.FUSO)
        novos = registros_da_passada(antes, foto(ss, qp), segundos, usuario, tela(qp, ss), agora)
        if novos:
            with _TRAVA:
                _FILA.extend(novos)
            _garantir_thread()
        return novos
    except Exception:
        return []


# ── O lote ──────────────────────────────────────────────────────────────────
def _aba():
    import gspread
    import sheets as _sh
    p = _sh.planilha()
    try:
        return p.worksheet(ABA)
    except gspread.exceptions.WorksheetNotFound:
        a = p.add_worksheet(title=ABA, rows=1000, cols=len(COLUNAS))
        a.append_row(COLUNAS, value_input_option="RAW")
        return a


def gravar_lote(aba=None, agora=None):
    """Esvazia a fila numa escrita só, e uma vez por dia apaga o que passou
    de DIAS dias. Devolve quantas linhas gravou. Nunca levanta."""
    with _TRAVA:
        lote = list(_FILA)
        del _FILA[:]
    if not lote:
        return 0
    try:
        a = aba or _aba()
        a.append_rows(lote, value_input_option="RAW")
    except Exception:
        # Volta para a fila: a próxima volta tenta de novo. O teto evita que
        # uma planilha fora do ar faça a memória crescer sem fim.
        with _TRAVA:
            _FILA[:0] = lote[-LOTE * 4:]
        return 0
    try:
        import placar_core as _pc
        agora = agora or datetime.now(_pc.FUSO)
        dia = agora.strftime("%Y-%m-%d")
        if _ESTADO["ultima_limpeza"] != dia:
            _ESTADO["ultima_limpeza"] = dia
            datas = a.col_values(1)[1:]
            n = linhas_vencidas(datas, agora)
            if n:
                a.delete_rows(2, n + 1)
    except Exception:
        pass
    return len(lote)


def _laco():
    while True:
        for _ in range(INTERVALO_S):
            time.sleep(1)
            with _TRAVA:
                cheio = len(_FILA) >= LOTE
            if cheio:
                break
        gravar_lote()


def _garantir_thread():
    with _TRAVA:
        t = _ESTADO["thread"]
        if t is not None and t.is_alive():
            return
        t = threading.Thread(target=_laco, name="medidor_tela", daemon=True)
        _ESTADO["thread"] = t
    t.start()


# ── Conferência ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    falhas = 0

    def ok(nome, cond, det=""):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome + (f"\n      {det}" if det and not cond else ""))

    ag = datetime(2026, 12, 25, 15, 0)
    # A navegação na forma que o app monta: o seletor `_nav_aba_g__widget`, o
    # radio da Gestão com o nome do parâmetro, o modo do Estoque, e o token.
    ss = {"_nav_aba_g__widget": "Operacional", "_nav_aba_g": "Operacional", "sub_op": "📦 Estoque",
          "est_modo": "⬆ Saída", "est_bipe": "", "outra": 3}
    qp = {"secao": "gestao", "aba_g": "Operacional", "sub_op": "📦 Estoque", "_s": "TOKEN-SECRETO"}
    ok("navegação: o seletor da barra, o radio da Gestão e o modo do Estoque",
       chaves_de_navegacao(ss, qp) == ["_nav_aba_g__widget", "est_modo", "sub_op"],
       str(chaves_de_navegacao(ss, qp)))
    ok("tela: a URL sem o token, e o modo no fim",
       tela(qp, ss) == "gestao > Operacional > 📦 Estoque > ⬆ Saída" and "TOKEN" not in tela(qp, ss))
    a = foto(ss, qp)
    ok("passada rápida e no mesmo lugar: nada a registrar",
       registros_da_passada(a, dict(a), 0.4, "Léo", "x", ag) == [])
    r = registros_da_passada(a, dict(a), 1.7, "Léo", "x", ag)
    ok("passada de 1,7 s: uma linha «lenta»", len(r) == 1 and r[0][3] == LENTA and r[0][4] == 1.7, str(r))
    d = dict(a, est_modo="⬆ Saída")
    a2 = dict(a, est_modo="📊 Estoque cadastrado")
    r = registros_da_passada(a2, d, 0.3, "Myrella", "x", ag)
    ok("o modo terminou diferente do que começou: «mudou sem clique», com de → para",
       len(r) == 1 and r[0][3] == MUDOU and "📊 Estoque cadastrado → ⬆ Saída" in r[0][5], str(r))

    # A CADEIA: inicio e fim no session_state, como o app.py chama.
    _FILA.clear()
    _ESTADO["thread"] = threading.current_thread()   # sem thread de verdade no teste
    ss2 = dict(ss)
    inicio(ss2, qp)
    ss2["est_modo"] = "⬆ Saída"
    ok("cadeia: o clique (antes da passada) não conta como «sem clique»",
       fim(ss2, qp, "Léo", 0.2, ag) == [] and not _FILA)
    inicio(ss2, qp)
    ss2["est_modo"] = "⬇ Entrada"         # o código trocou no meio da passada
    novos = fim(ss2, qp, "Léo", 1.2, ag)
    ok("cadeia: lenta e mudou sem clique na mesma passada viram duas linhas na fila",
       [x[3] for x in novos] == [LENTA, MUDOU] and len(_FILA) == 2, str(novos))
    ok("cadeia: o token nunca vai à fila", "TOKEN" not in str(_FILA))
    ok("cadeia: sem o inicio (passada sem login), o fim não registra nada",
       fim({"est_modo": "x"}, qp, "Léo", 9.0, ag) == [])

    # O LOTE, com a aba trocada
    class Aba:
        def __init__(self):
            self.linhas, self.apagou, self.falha = [], None, False
        def append_rows(self, l, value_input_option=None):
            if self.falha:
                raise RuntimeError("fora do ar")
            self.linhas += l
        def col_values(self, c):
            return ["quando", "2026-11-01 10:00:00", "2026-11-20 10:00:00", "2026-12-24 10:00:00"]
        def delete_rows(self, a, b):
            self.apagou = (a, b)
    ab = Aba()
    _ESTADO["ultima_limpeza"] = ""
    ok("lote: uma escrita só com a fila inteira", gravar_lote(ab, ag) == 2 and len(ab.linhas) == 2 and not _FILA)
    ok("lote: apaga as linhas com mais de 30 dias (as do topo)", ab.apagou == (2, 3), str(ab.apagou))
    ab.apagou = None
    _FILA.append(["x"] * 6)
    gravar_lote(ab, ag)
    ok("lote: a limpeza roda uma vez por dia", ab.apagou is None)
    ab.falha = True
    _FILA.append(["y"] * 6)
    ok("lote: planilha fora do ar devolve a linha à fila e não levanta",
       gravar_lote(ab, ag) == 0 and _FILA == [["y"] * 6])
    _FILA.clear()
    ok("vencidas: conta só o topo antigo",
       linhas_vencidas(["2026-11-01", "2026-12-01", "2026-11-02"], ag) == 1)

    # AS 5 PIORES: «mudou sem clique» primeiro; lenta pela frequência × tempo
    reg = ([["2026-12-24 10:00:00", "a", "Estoque > Saída", LENTA, 1.5, ""]] * 6
           + [["2026-12-24 10:00:00", "a", "Extratos", LENTA, 9.0, ""]]
           + [["2026-12-23 10:00:00", "a", "Estoque > Cadastrado", MUDOU, 0.3, "x"]] * 2
           + [["2026-12-01 10:00:00", "a", "Antiga", LENTA, 50.0, ""]])
    pi = piores(reg, ag)
    ok("piores: a da semana, «mudou sem clique» na frente, e a antiga fora",
       pi[0][0] == "Estoque > Cadastrado" and pi[0][2] == 2
       and {x[0] for x in pi} == {"Estoque > Cadastrado", "Estoque > Saída", "Extratos"}, str(pi))
    # A LIGAÇÃO NO APP (Regra 9: quem escreve roda ANTES de quem lê). O
    # `inicio` depois do login e do `cronometro.zerar` (o relógio da passada);
    # o `fim` depois do chat, para o tempo ser o da tela inteira.
    import ast
    import os
    _arv = ast.parse(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py"),
                          encoding="utf-8").read())

    def _linha(attr, base):
        return min([n.lineno for n in ast.walk(_arv) if isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Attribute) and n.func.attr == attr
                    and isinstance(n.func.value, ast.Name) and n.func.value.id == base] or [0])
    _li, _lf = _linha("inicio", "_med"), _linha("fim", "_med")
    _lz, _lc = _linha("zerar", "cronometro"), _linha("renderizar_chat", "chat_assistente")
    ok("app.py: o medidor começa depois do relógio da passada e termina depois do chat",
       _li and _lf and _lz and _lc and _lz < _li < _lc < _lf,
       f"zerar {_lz} · inicio {_li} · chat {_lc} · fim {_lf}")
    ok("constantes: limite 1 s, 30 dias, lote e intervalo", LIMITE_S == 1.0 and DIAS == 30
       and LOTE > 0 and INTERVALO_S >= 60 and ABA == "medidor_tela" and len(COLUNAS) == 6)
    print(f"\n{falhas} falha(s)")
    sys.exit(1 if falhas else 0)
