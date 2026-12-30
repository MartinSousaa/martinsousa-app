"""saude_integracoes.py — a conferência diária das integrações, numa faixa da Home.

O PEDIDO (dono, 30/12)
----------------------
«Tudo o que pode parar de funcionar ou parar de receber informação vai direto
para a lista de URGENTES.» A varredura do Suporte (30/12) achou dois buracos
desse tipo, e a Triagem encaminhou os dois para cá:

    1. VALIDADE QUE NINGUÉM LÊ. O certificado mTLS do Inter (LG e MS) vence numa
       data que o Studio nunca leu (nenhum `notAfter` no código). O do Itaú vai
       pelo mesmo caminho (ACHADOS_ABERTOS.md, «avisar 30 dias antes»). A
       autorização das lojas Shopee também tem prazo, e só a Shopee sabe qual.
    2. FALHA CALADA. Token de ML, Shopee ou Bling que cai só aparece quando
       alguém abre a tela que usa aquela conta. A rotina da madrugada e a
       reativação programada rodam sem ninguém olhando.

O QUE ELE FAZ
-------------
Uma vez por dia (ou no primeiro clique depois de um deploy, que zera a memória),
uma thread testa cada integração com UMA chamada leve, e a Home do gestor
mostra uma faixa:

    tudo certo            -> uma linha cinza: «✅ Integrações: 14 ok · às 08:12»
    erro OU vence em 30d  -> faixa amarela com cada item e o motivo

CUSTO POR PASSADA (passo 8 do @): o desenho da Home só LÊ o resultado guardado
no módulo. A rede roda na thread, uma vez a cada CHECAR_A_CADA_H, e nunca
durante o desenho. Nenhuma chave de widget, nenhum clique (Regra 12).

O QUE FICA DE FORA, DITO EM VOZ ALTA
------------------------------------
- Cartão de crédito, cobrança do Railway, da OpenAI, do Google: o Studio não
  tem acesso a nenhum painel de cobrança. Isso continua com o dono.
- O vencimento da autorização da Shopee vem de `expire_time` do
  `shop/get_shop_info`. Se a resposta real não trouxer o campo, a faixa diz
  «a Shopee não informou a validade», e não silêncio.
"""

import os
import ssl
import tempfile
import threading
from datetime import datetime, timedelta, timezone

CHECAR_A_CADA_H = 24
AVISAR_DIAS = 30

_TRAVA = threading.Lock()
_LEITURA = {}        # {"rodando", "inicio", "fim", "itens", "erro"}

# Rótulo legível do certificado pelo nome da variável. Variável nova com
# certificado entra sozinha, com o próprio nome: o do Itaú, quando existir,
# aparece sem ninguém lembrar de pôr aqui (a lista não pode esquecer um).
ROTULO_CERT = {"INTER_CERT": "Certificado do Inter LG",
               "INTER2_CERT": "Certificado do Inter MS"}


def _item(nome, ok, detalhe="", vence=None):
    return {"nome": nome, "ok": ok, "detalhe": str(detalhe or "")[:160], "vence": vence}


# ── Certificados ─────────────────────────────────────────────────────────────
def validade_pem(texto):
    """(data de vencimento, erro) do PRIMEIRO certificado de um PEM.

    Só o certificado vai ao arquivo temporário (é a parte pública); a chave
    privada nunca é lida aqui. `ssl._ssl._test_decode_cert` é da biblioteca
    padrão: nenhuma dependência nova no requirements.
    """
    t = str(texto or "").replace("\\n", "\n")
    ini = t.find("-----BEGIN CERTIFICATE-----")
    fim = t.find("-----END CERTIFICATE-----", ini)
    if ini < 0 or fim < 0:
        return (None, "não é um certificado PEM")
    pem = t[ini:fim + len("-----END CERTIFICATE-----")] + "\n"
    f = tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False)
    try:
        f.write(pem)
        f.close()
        info = ssl._ssl._test_decode_cert(f.name)
        venc = datetime.strptime(info["notAfter"], "%b %d %H:%M:%S %Y %Z")
        return (venc.replace(tzinfo=timezone.utc).date(), "")
    except Exception as e:
        return (None, f"não consegui ler a validade ({type(e).__name__})")
    finally:
        try:
            os.remove(f.name)
        except OSError:
            pass


def certificados(env=None):
    """Um item por variável de ambiente que guarda um certificado. Pura sobre `env`."""
    env = os.environ if env is None else env
    saida = []
    for nome in sorted(env):
        if "BEGIN CERTIFICATE" not in str(env.get(nome) or ""):
            continue
        venc, erro = validade_pem(env[nome])
        saida.append(_item(ROTULO_CERT.get(nome, nome), venc is not None and not erro,
                           erro or f"vale até {venc:%d/%m/%Y}", venc))
    return saida


# ── Uma chamada leve por integração (roda na thread) ─────────────────────────
def _ml(M):
    saida = []
    if not M.configurado():
        return [_item("Mercado Livre", False, "faltam ML_CLIENT_ID e ML_CLIENT_SECRET")]
    for c in M.CONTAS:
        r, erro = M.get(c, "/users/me")
        saida.append(_item(c.upper(), not erro and isinstance(r, dict), erro))
    return saida


def validade_shopee(info):
    """A data em que a autorização da loja vence, do `expire_time` (epoch). Pura."""
    try:
        ts = int((info or {}).get("expire_time") or 0)
    except (TypeError, ValueError):
        ts = 0
    return datetime.fromtimestamp(ts, timezone.utc).date() if ts > 0 else None


def _shopee(S):
    saida = []
    for l in S.LOJAS:
        nome = S.NOME_DA_LOJA.get(l, l)
        if not S.configurado(l):
            saida.append(_item(nome, False, S.FALTA_CREDENCIAL))
            continue
        cred, erro = S.credencial_da_loja(l)
        if erro:
            saida.append(_item(nome, False, erro))
            continue
        r, erro = S.chamar(cred, "/api/v2/shop/get_shop_info")
        if erro:
            saida.append(_item(nome, False, erro))
            continue
        venc = validade_shopee(r)
        saida.append(_item(nome, True, f"autorização vale até {venc:%d/%m/%Y}" if venc
                           else "a Shopee não informou a validade da autorização", venc))
    return saida


def _bling(B):
    saida = []
    for c in B.CONTAS:
        if not B.configurada(c):
            continue
        _tok, erro = B.token(c)
        saida.append(_item(f"Bling {c.upper()}", not erro, erro))
    return saida


def _inter(E):
    saida = []
    for rot, pref, _conta in E.configuradas():
        try:
            E._token(pref)
            saida.append(_item(f"Inter {rot}", True))
        except Exception as e:
            saida.append(_item(f"Inter {rot}", False, str(e)))
    return saida


def _rhid(R):
    tok, erro, _rede = R.login()
    return [_item("RHiD", bool(tok), erro)]


def _drive(G):
    modo = G.modo_credencial()
    nota = ("acesso por OAuth: se o app do Google estiver em modo «Testing», "
            "ele cai a cada 7 dias" if modo == "oauth" else "")
    try:
        G.service().files().get(fileId=G.pasta_imagens_id(), fields="id",
                                **G._SHARED).execute()
        return [_item("Google Drive", True, nota)]
    except Exception as e:
        return [_item("Google Drive", False, G.erro_amigavel(e))]


def checar(fontes=None, env=None):
    """Todos os itens, síncrono. `fontes` = os módulos, trocados no teste."""
    if fontes is None:
        import ml_api, shopee_api, bling_api, extrato_inter_api, rhid_api, gdrive
        fontes = {"ml": ml_api, "shopee": shopee_api, "bling": bling_api,
                  "inter": extrato_inter_api, "rhid": rhid_api, "drive": gdrive}
    passos = (("ml", _ml), ("shopee", _shopee), ("bling", _bling),
              ("inter", _inter), ("rhid", _rhid), ("drive", _drive))
    itens = []
    for chave, fn in passos:
        try:
            itens += fn(fontes[chave])
        except Exception as e:
            # Uma integração que explode NÃO apaga as outras da faixa.
            itens.append(_item(chave.upper(), False, f"{type(e).__name__}: {str(e)[:120]}"))
    return itens + certificados(env)


# ── Em segundo plano ─────────────────────────────────────────────────────────
def leitura():
    with _TRAVA:
        return dict(_LEITURA)


def vencida(lei, agora):
    """Precisa conferir de novo? Conta do INÍCIO: uma conferência que falha
    não vira uma nova a cada passada da Home."""
    ini = lei.get("inicio")
    return not lei.get("rodando") and (ini is None or agora - ini > timedelta(hours=CHECAR_A_CADA_H))


def disparar(agora, checa=None):
    """Começa a conferência numa thread. False se já há uma rodando."""
    with _TRAVA:
        if _LEITURA.get("rodando"):
            return False
        _LEITURA.update({"rodando": True, "inicio": agora})

    def _rodar():
        try:
            itens, erro = (checa or checar)(), ""
        except Exception as e:
            itens, erro = None, f"{type(e).__name__}: {str(e)[:160]}"
        with _TRAVA:
            if itens is not None:
                _LEITURA["itens"] = itens
                _LEITURA["fim"] = agora
            _LEITURA.update({"rodando": False, "erro": erro})
    threading.Thread(target=_rodar, daemon=True).start()
    return True


# ── A faixa ──────────────────────────────────────────────────────────────────
def problemas(itens, hoje):
    """[(nome, motivo)] dos itens com erro ou que vencem em até AVISAR_DIAS. Pura."""
    saida = []
    for i in itens or []:
        v = i.get("vence")
        if not i.get("ok"):
            saida.append((i["nome"], i.get("detalhe") or "não respondeu"))
        elif v is not None and (v - hoje).days <= AVISAR_DIAS:
            dias = (v - hoje).days
            saida.append((i["nome"], f"VENCE em {dias} dia(s), {v:%d/%m/%Y}" if dias >= 0
                          else f"VENCEU em {v:%d/%m/%Y}"))
    return saida


def faixa(st, agora):
    """Desenha a faixa. Só lê o que a thread guardou; a rede nunca roda aqui."""
    lei = leitura()
    if vencida(lei, agora):
        disparar(agora)
        lei = leitura()
    itens = lei.get("itens")
    if itens is None:
        if lei.get("erro"):
            st.warning(f"⚠️ Não consegui conferir as integrações: {lei['erro']}")
        else:
            st.caption("🔌 Conferindo as integrações (ML, Shopee, Bling, Inter, RHiD, Drive)…")
        return
    ruins = problemas(itens, agora.date())
    hora = lei["fim"].strftime("%d/%m %H:%M") if lei.get("fim") else "—"
    if not ruins:
        st.caption(f"✅ Integrações: {len(itens)} ok · conferidas em {hora}")
        return
    linhas = "\n".join(f"- **{n}**: {m}" for n, m in ruins)
    st.warning(f"⚠️ **Integrações com problema** (conferidas em {hora})\n\n{linhas}")


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import subprocess
    import sys
    import time as _tm
    from datetime import date

    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # Um certificado DE VERDADE, gerado agora pelo openssl, com 20 dias de vida:
    # é a forma real que o Railway guarda (PEM numa variável, às vezes com \n
    # escrito em vez de quebra de linha, extrato_inter_api.py:184).
    _d = tempfile.mkdtemp()
    _crt, _key = os.path.join(_d, "c.pem"), os.path.join(_d, "k.pem")
    _r = subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                         "-keyout", _key, "-out", _crt, "-days", "20", "-subj", "/CN=teste"],
                        capture_output=True)
    if _r.returncode != 0:
        print("PULADO: sem openssl para gerar o certificado de teste")
    else:
        _pem = open(_crt).read()
        _hoje = datetime.now(timezone.utc).date()
        _v, _e = validade_pem(_pem)
        ok("lê a validade de um PEM real (20 dias)", _e == "" and _v == _hoje + timedelta(days=20))
        _v2, _ = validade_pem(_pem.replace("\n", "\\n"))
        ok("PEM com \\n escrito, como no Railway, também", _v2 == _v)
        _env = {"INTER_CERT": _pem, "INTER_KEY": open(_key).read(),
                "ITAU_CERT": _pem, "OUTRA": "x"}
        _c = certificados(_env)
        ok("um item por certificado: a chave e o texto comum ficam de fora",
           sorted(i["nome"] for i in _c) == ["Certificado do Inter LG", "ITAU_CERT"])
        ok("certificado novo (Itaú) entra sozinho, com o nome da variável",
           any(i["nome"] == "ITAU_CERT" and i["vence"] == _v for i in _c))
        ok("20 dias -> a faixa avisa (AVISAR_DIAS = 30)",
           any("VENCE em 20" in m for _n, m in problemas(_c, _hoje)))
    ok("texto que não é PEM: erro dito, nunca data inventada",
       validade_pem("lixo") == (None, "não é um certificado PEM"))

    # A faixa: o que entra e o que não entra.
    H = date(2026, 12, 30)
    its = [_item("ML1", True), _item("ML2", False, "não consegui renovar o token"),
           _item("Shopee 1", True, "", H + timedelta(days=200)),
           _item("Shopee 2", True, "", H + timedelta(days=10)),
           _item("Certificado X", True, "", H - timedelta(days=1))]
    p = dict(problemas(its, H))
    ok("erro entra com o motivo", p.get("ML2") == "não consegui renovar o token")
    ok("ok e longe de vencer não entra", "ML1" not in p and "Shopee 1" not in p)
    ok("vence em 10 dias entra", "VENCE em 10" in p.get("Shopee 2", ""))
    ok("vencido entra como VENCEU", "VENCEU" in p.get("Certificado X", ""))
    ok("validade da Shopee: expire_time em epoch",
       validade_shopee({"expire_time": 1830000000}) == date(2027, 12, 28)
       and validade_shopee({}) is None and validade_shopee({"expire_time": "x"}) is None)

    # A CADEIA INTEIRA com módulos dublados na FORMA de cada um (Forma 7):
    # nomes e retornos conferidos em ml_api.get (json, erro), shopee_api.chamar
    # (json, erro), bling_api.token (tok, erro), extrato_inter_api._token
    # (levanta), rhid_api.login (tok, erro, rede), gdrive.service().files().get().
    class _M:
        CONTAS = ("ml1", "ml2")
        configurado = staticmethod(lambda: True)
        get = staticmethod(lambda c, cam, p=None: (None, "token caiu") if c == "ml2" else ({"id": 1}, ""))

    class _S:
        LOJAS, NOME_DA_LOJA, FALTA_CREDENCIAL = ("shp1",), {"shp1": "Shopee 1 (MS)"}, "sem chave"
        configurado = staticmethod(lambda l=None: True)
        credencial_da_loja = staticmethod(lambda l: (("p", "k", "t", "1"), ""))
        chamar = staticmethod(lambda cred, cam, params=None, ida=None: ({"expire_time": 1830000000}, ""))

    class _B:
        CONTAS = ("lg", "ms")
        configurada = staticmethod(lambda c: c == "lg")
        token = staticmethod(lambda c: ("t", ""))

    class _E:
        configuradas = staticmethod(lambda: [("LG", "INTER", "inter-1")])

        @staticmethod
        def _token(pref):
            raise RuntimeError("token recusado (401)")

    class _R:
        login = staticmethod(lambda: ("tok", "", False))

    class _Exec:
        def execute(self):
            return {"id": "p"}

    class _G:
        _SHARED = {}
        modo_credencial = staticmethod(lambda: "oauth")
        pasta_imagens_id = staticmethod(lambda: "p")
        erro_amigavel = staticmethod(str)

        @staticmethod
        def service():
            class _F:
                def files(self):
                    class _Fi:
                        def get(self, **k):
                            return _Exec()
                    return _Fi()
            return _F()

    _it = checar({"ml": _M, "shopee": _S, "bling": _B, "inter": _E, "rhid": _R, "drive": _G}, env={})
    _n = {i["nome"]: i for i in _it}
    ok("cadeia: cada integração vira um item com o nome certo",
       sorted(_n) == ["Bling LG", "Google Drive", "Inter LG", "ML1", "ML2", "RHiD", "Shopee 1 (MS)"])
    ok("cadeia: token que caiu é erro com o motivo", _n["ML2"]["ok"] is False and "caiu" in _n["ML2"]["detalhe"])
    ok("cadeia: o Inter que levanta vira erro, e não derruba os outros",
       _n["Inter LG"]["ok"] is False and _n["RHiD"]["ok"] is True)
    ok("cadeia: a validade da Shopee chega ao item", _n["Shopee 1 (MS)"]["vence"] == date(2027, 12, 28))
    ok("cadeia: Drive por OAuth avisa do risco dos 7 dias", "7 dias" in _n["Google Drive"]["detalhe"])
    ok("conta do Bling sem credencial não aparece como erro", "Bling MS" not in _n)

    class _Explode:
        CONTAS = ("ml1",)
        configurado = staticmethod(lambda: True)

        @staticmethod
        def get(*a, **k):
            raise ValueError("x")
    _it2 = checar({"ml": _Explode, "shopee": _S, "bling": _B, "inter": _E, "rhid": _R, "drive": _G}, env={})
    ok("uma integração que explode vira UM item de erro e as outras seguem",
       any(i["nome"] == "ML" and not i["ok"] for i in _it2) and any(i["nome"] == "RHiD" for i in _it2))

    # A thread: começa uma vez, guarda o resultado, e a faixa só lê.
    _LEITURA.clear()
    _ag = datetime(2026, 12, 30, 8, 0)
    ok("disparar começa", disparar(_ag, checa=lambda: [_item("ML1", True)]) is True)
    for _ in range(50):
        if not leitura().get("rodando"):
            break
        _tm.sleep(0.02)
    ok("a thread guarda os itens", leitura().get("itens") == [_item("ML1", True)])
    ok("não confere de novo antes de 24 h", vencida(leitura(), _ag + timedelta(hours=23)) is False)
    ok("confere de novo depois de 24 h", vencida(leitura(), _ag + timedelta(hours=25)) is True)

    class _St:
        def __init__(self):
            self.saida = []

        def caption(self, t):
            self.saida.append(("caption", t))

        def warning(self, t):
            self.saida.append(("warning", t))
    _s = _St()
    faixa(_s, _ag + timedelta(hours=1))
    ok("faixa com tudo ok: uma linha discreta", _s.saida and _s.saida[0][0] == "caption"
       and "1 ok" in _s.saida[0][1])
    with _TRAVA:
        _LEITURA["itens"] = its
    _s = _St()
    faixa(_s, datetime(2026, 12, 30, 9, 0))
    ok("faixa com problema: amarela, com cada item", _s.saida[0][0] == "warning"
       and "ML2" in _s.saida[0][1] and "Shopee 2" in _s.saida[0][1] and "ML1" not in _s.saida[0][1])
    _LEITURA.clear()

    print("falhas:", falhas)
    sys.exit(1 if falhas else 0)
