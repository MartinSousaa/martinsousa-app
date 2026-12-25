"""extrato_inter_api.py — o extrato do Inter direto do banco, sem exportar CSV.

Dono, 09/10: "o ideal é que ele conseguisse pegar os extratos (...) e já
atualizasse os gastos do sistema". As integrações foram criadas no internet
banking do Inter (Integrar › Nova Integração, só "Consultar extrato e saldo")
e as credenciais estão nas variáveis do Railway — nunca no código:

    INTER_CLIENT_ID / INTER_CLIENT_SECRET / INTER_CERT / INTER_KEY     (LG)
    INTER2_CLIENT_ID / INTER2_CLIENT_SECRET / INTER2_CERT / INTER2_KEY (MS)
    INTER2_CONTA — opcional: o número da conta MS, se não for o padrão de
                   `CONTAS`. O nome da conta tem de casar com o do CSV
                   ("inter-<número>", `extratos_tela._processar`)

A API (conferida em 09/10, referência do Inter + projetos que a usam):
  token   POST /oauth/v2/token, client_credentials, escopo extrato.read,
          com certificado e chave (mTLS). Vale 60 min; o endpoint aceita 5
          chamadas por minuto — um token por busca, no clique, fica dentro.
  extrato GET /banking/v2/extrato?dataInicio=AAAA-MM-DD&dataFim=AAAA-MM-DD,
          no máximo 90 dias por consulta, 10 consultas por minuto.
          Resposta: {"transacoes": [{dataEntrada, tipoTransacao,
          tipoOperacao (C/D), valor (texto), titulo, descricao}]}.

O FORMATO DA RESPOSTA VEIO DE FONTE DE TERCEIROS — a documentação oficial
exige login. Por isso a primeira versão MOSTRA antes de gravar
(`extratos_tela._buscar_inter`), e `ler` aceita as variações que o texto
pode ter (valor com vírgula, data com hora, sinal no valor ou no C/D).

NÃO DUPLICA O QUE O CSV JÁ GRAVOU. A identidade de `lancamentos` usa o texto
da descrição, e o texto da API pode não ser o do CSV. `novos` casa por conta,
data e valor contra o que está gravado, um a um.
"""
import os
import tempfile

BASE = "https://cdpj.partners.bancointer.com.br"
ESCOPO = "extrato.read"
MAX_DIAS = 90

# (rótulo, prefixo das variáveis, conta padrão). A LG é a 116183837 — o número
# no topo do internet banking, o mesmo que o CSV traz em "Conta ;116183837".
# A MS é a 16751391-5 (dono, 09/10), sem o traço como o CSV escreve.
CONTAS = (("LG", "INTER", "116183837"),
          ("MS", "INTER2", "167513915"))

def configuradas(ambiente=None):
    """[(rótulo, prefixo, nome da conta)] das contas com as 4 credenciais."""
    env = os.environ if ambiente is None else ambiente
    fora = []
    for rotulo, pref, padrao in CONTAS:
        if all(str(env.get(f"{pref}_{c}") or "").strip()
               for c in ("CLIENT_ID", "CLIENT_SECRET", "CERT", "KEY")):
            numero = str(env.get(f"{pref}_CONTA") or padrao).strip()
            fora.append((rotulo, pref, f"inter-{numero}" if numero else ""))
    return fora


def _num(v):
    """'-1.303,00' / '1303.00' / 1303 -> float. None quando não é número."""
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v or "").strip().replace("R$", "").replace(" ", "")
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def ler(resposta):
    """Os lançamentos no formato de `extrato_inter.ler`. Pura.

    [{"data", "descricao", "favorecido", "valor", "sentido"}], valor negativo
    é saída. D (débito) sai, C (crédito) entra; se o valor já vier com sinal,
    o sinal do C/D manda.
    """
    from datetime import datetime
    import extrato_inter as _ei
    fora = []
    for t in (resposta or {}).get("transacoes") or []:
        v = _num(t.get("valor"))
        d = str(t.get("dataEntrada") or t.get("dataLancamento") or "")[:10]
        try:
            data = datetime.strptime(d, "%Y-%m-%d").date()
        except ValueError:
            continue
        if v is None:
            continue
        op = str(t.get("tipoOperacao") or "").strip().upper()
        v = -abs(v) if op == "D" else (abs(v) if op == "C" else v)
        titulo = str(t.get("titulo") or "").strip()
        desc = str(t.get("descricao") or "").strip()
        texto = desc if (not titulo or titulo.lower() in desc.lower()) else (
            f"{titulo}: {desc}" if desc else titulo)
        fora.append({"data": data, "descricao": texto,
                     "favorecido": _ei.favorecido(texto), "valor": round(v, 2),
                     "sentido": "saida" if v < 0 else "entrada"})
    return fora


def conferir_resposta(resposta, lidos):
    """"" se a resposta tem a forma esperada; senão, o motivo. Pura.

    O formato veio de fonte de terceiros. Com a busca AUTOMÁTICA, ninguém
    olha antes de gravar: resposta sem "transacoes", ou com transações que
    `ler` não reconheceu nenhuma, NÃO grava nada e vira erro na tela — em vez
    de passar por "nenhum lançamento novo", calada.
    """
    if not isinstance(resposta, dict) or not isinstance(
            resposta.get("transacoes"), list):
        chaves = (", ".join(sorted(resposta)[:6])
                  if isinstance(resposta, dict) else type(resposta).__name__)
        return f"o Inter respondeu num formato inesperado (sem 'transacoes': {chaves})"
    if resposta["transacoes"] and not lidos:
        return (f"o Inter trouxe {len(resposta['transacoes'])} transação(ões) "
                "e nenhuma foi reconhecida (data ou valor em formato novo)")
    return ""


def novos(da_api, gravados, conta):
    """Os da API que ainda não estão gravados nesta conta. Pura.

    Casa por (data, valor), um para um: dois PIX de R$ 50 no mesmo dia são
    dois, e o terceiro que a API trouxer é novo.
    """
    import lancamentos as _lan
    sobra = {}
    for g in (gravados or []):
        if str(g.get("conta") or "") != conta:
            continue
        k = (_lan._txt_data(g.get("data")), f"{float(g.get('valor') or 0):.2f}")
        sobra[k] = sobra.get(k, 0) + 1
    fora = []
    for l in (da_api or []):
        k = (_lan._txt_data(l.get("data")), f"{float(l.get('valor') or 0):.2f}")
        if sobra.get(k):
            sobra[k] -= 1
            continue
        fora.append(l)
    return fora


def ja_trazidos(do_csv, gravados, conta):
    """Ids das linhas do CSV que a API já gravou com outro texto. Pura.

    O contrário de `novos`: subir o CSV de um período que a API já trouxe
    gravaria tudo de novo, porque a identidade usa o texto e o texto da API
    não é o do CSV. Vai em `lancamentos.gravar(pular=...)`. As que já estão
    gravadas com a MESMA identidade ficam de fora — `gravar` as conta como
    repetidas sozinho.
    """
    import lancamentos as _lan
    itens = _lan.com_identidade(do_csv, conta)
    ja = {str(g.get("id") or "") for g in (gravados or [])}
    restam = novos(itens, gravados, conta)
    fica = {id(x) for x in restam}
    return {it["id"] for it in itens
            if id(it) not in fica and it["id"] not in ja}


def periodos(inicio, fim, max_dias=MAX_DIAS):
    """[(início, fim)] em fatias de até `max_dias` — o limite da API."""
    from datetime import timedelta
    fora, a = [], inicio
    while a <= fim:
        b = min(a + timedelta(days=max_dias - 1), fim)
        fora.append((a, b))
        a = b + timedelta(days=1)
    return fora


# ── Rede ────────────────────────────────────────────────────────────────────

def _arquivos(pref):
    """(crt, key) em arquivos temporários só do processo, lidos do ambiente.

    O `requests` pede caminho de arquivo para o mTLS. O conteúdo fica com
    permissão 600 e é apagado quando o processo termina.
    """
    caminhos = []
    for c in ("CERT", "KEY"):
        conteudo = os.environ[f"{pref}_{c}"].replace("\\n", "\n").strip() + "\n"
        f = tempfile.NamedTemporaryFile("w", suffix=f".{c.lower()}",
                                        delete=False)
        os.chmod(f.name, 0o600)
        f.write(conteudo)
        f.close()
        caminhos.append(f.name)
    return tuple(caminhos)


def _token(pref):
    """Um token novo a cada busca. NÃO fica guardado no módulo: no Streamlit
    o módulo é de todo o processo, e a busca só acontece no clique — um token
    por clique fica bem dentro das 5 chamadas por minuto do endpoint."""
    import requests
    crt, key = _arquivos(pref)
    try:
        r = requests.post(f"{BASE}/oauth/v2/token", cert=(crt, key), timeout=30,
                          data={"client_id": os.environ[f"{pref}_CLIENT_ID"],
                                "client_secret": os.environ[f"{pref}_CLIENT_SECRET"],
                                "grant_type": "client_credentials",
                                "scope": ESCOPO})
    finally:
        for p in (crt, key):
            try:
                os.remove(p)
            except OSError:
                pass
    if r.status_code != 200:
        raise RuntimeError(f"token recusado ({r.status_code})")
    j = r.json()
    # O Inter às vezes emite token SEM o escopo pedido (escopo não habilitado
    # na integração) e responde 200 assim mesmo.
    if ESCOPO not in str(j.get("scope", ESCOPO)).split():
        raise RuntimeError("a integração não tem a permissão de extrato")
    return j["access_token"]


def buscar(pref, inicio, fim):
    """(lançamentos, erro) do período, já no formato de `ler`."""
    import requests
    try:
        tok = _token(pref)
        crt, key = _arquivos(pref)
        fora = []
        try:
            for a, b in periodos(inicio, fim):
                r = requests.get(f"{BASE}/banking/v2/extrato", cert=(crt, key),
                                 timeout=60,
                                 headers={"Authorization": f"Bearer {tok}"},
                                 params={"dataInicio": a.isoformat(),
                                         "dataFim": b.isoformat()})
                if r.status_code != 200:
                    return [], f"o Inter respondeu {r.status_code} ao extrato"
                j = r.json()
                lidos = ler(j)
                motivo = conferir_resposta(j, lidos)
                if motivo:
                    return [], motivo
                fora += lidos
        finally:
            for p in (crt, key):
                try:
                    os.remove(p)
                except OSError:
                    pass
        return fora, ""
    except Exception as e:
        # Só o tipo e a mensagem curta: nunca o corpo, que pode ecoar credencial.
        return [], f"{type(e).__name__}: {str(e)[:120]}"


# ── O SALDO (DRE 3b, 25/12) ──────────────────────────────────────────────────
# Conferido na especificação OFICIAL (developers.inter.co, swagger-banking,
# 25/12): GET /banking/v2/saldo?dataSaldo=AAAA-MM-DD, escopo extrato.read (o
# mesmo do extrato), 10 chamadas por minuto. Com a data, a resposta traz só
# `disponivel`; em dia não útil, também `dataReferencia` (o último dia útil,
# dd/mm/aaaa) — o saldo do fim daquele dia é o mesmo.
MAX_SALDOS_POR_VOLTA = 8


def ler_saldo(resposta):
    """O `disponivel` da resposta, ou None. Pura."""
    if not isinstance(resposta, dict):
        return None
    return _num(resposta.get("disponivel"))


def buscar_saldos(pref, datas):
    """({"AAAA-MM-DD": saldo}, erro). Um token, uma chamada por dia.

    No máximo MAX_SALDOS_POR_VOLTA dias por chamada: o limite é 10 por minuto,
    e o resto fica para a próxima volta do `inter_auto`.
    """
    import requests
    datas = sorted({str(d)[:10] for d in (datas or [])})[:MAX_SALDOS_POR_VOLTA]
    if not datas:
        return {}, ""
    try:
        tok = _token(pref)
        crt, key = _arquivos(pref)
        fora = {}
        try:
            for d in datas:
                r = requests.get(f"{BASE}/banking/v2/saldo", cert=(crt, key), timeout=30,
                                 headers={"Authorization": f"Bearer {tok}"},
                                 params={"dataSaldo": d})
                if r.status_code != 200:
                    return fora, f"o Inter respondeu {r.status_code} ao saldo de {d}"
                v = ler_saldo(r.json())
                if v is None:
                    return fora, f"resposta de saldo sem 'disponivel' ({d})"
                fora[d] = v
        finally:
            for p in (crt, key):
                try:
                    os.remove(p)
                except OSError:
                    pass
        return fora, ""
    except Exception as e:
        # Só o tipo e a mensagem curta: nunca o corpo, que pode ecoar credencial.
        return {}, f"{type(e).__name__}: {str(e)[:120]}"


def datas_de_saldo(hoje, ja_tem, dias=5, meses=6):
    """Os dias FECHADOS cujo saldo ainda falta: os últimos `dias` antes de
    hoje e o último dia de cada um dos últimos `meses`. Pura."""
    from datetime import timedelta
    alvo = {hoje - timedelta(days=i) for i in range(1, dias + 1)}
    m = hoje.replace(day=1)
    for _ in range(meses):
        m = m - timedelta(days=1)          # último dia do mês anterior
        alvo.add(m)
        m = m.replace(day=1)
    return sorted(d.isoformat() for d in alvo if d.isoformat() not in set(ja_tem or ()))


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from datetime import date
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    _env = {"INTER_CLIENT_ID": "x", "INTER_CLIENT_SECRET": "y",
            "INTER_CERT": "c", "INTER_KEY": "k",
            "INTER2_CLIENT_ID": "x", "INTER2_CLIENT_SECRET": "y",
            "INTER2_CERT": "c", "INTER2_KEY": "k", "INTER2_CONTA": "999"}
    ok("as duas contas com as 4 credenciais aparecem, com o nome do CSV",
       configuradas(_env) == [("LG", "INTER", "inter-116183837"),
                              ("MS", "INTER2", "inter-999")])
    ok("conta sem alguma credencial não aparece",
       configuradas({"INTER_CLIENT_ID": "x"}) == [])
    ok("MS sem número na variável usa o da conta: 16751391-5, sem traço",
       configuradas({**_env, "INTER2_CONTA": ""})[1][2] == "inter-167513915")

    # A resposta na forma descrita para /banking/v2/extrato.
    _resp = {"transacoes": [
        {"dataEntrada": "2026-10-08", "tipoTransacao": "PIX",
         "tipoOperacao": "D", "valor": "1303.00", "titulo": "Pix enviado",
         "descricao": 'Pix enviado: "Cp :60701190-APEXIMP"'},
        {"dataEntrada": "2026-10-08", "tipoTransacao": "PIX",
         "tipoOperacao": "C", "valor": "250,50", "titulo": "Pix recebido",
         "descricao": "MERCADO LIVRE"},
        {"dataEntrada": "lixo", "tipoOperacao": "D", "valor": "1"},
    ]}
    _l = ler(_resp)
    ok("débito sai negativo, crédito entra positivo, com vírgula ou ponto",
       [x["valor"] for x in _l] == [-1303.0, 250.5])
    ok("o favorecido sai pela mesma regra do CSV",
       _l[0]["favorecido"] == "APEXIMP")
    ok("título que já está na descrição não se repete",
       _l[0]["descricao"] == 'Pix enviado: "Cp :60701190-APEXIMP"'
       and _l[1]["descricao"] == "Pix recebido: MERCADO LIVRE")
    ok("linha sem data válida é ignorada", len(_l) == 2)
    ok("resposta na forma esperada passa", conferir_resposta(_resp, _l) == "")
    ok("resposta sem 'transacoes' não passa calada",
       "formato inesperado" in conferir_resposta({"itens": []}, []))
    ok("transações que nenhuma linha reconheceu não passam caladas",
       "nenhuma foi reconhecida" in conferir_resposta(
           {"transacoes": [{"data": "x"}]}, ler({"transacoes": [{"data": "x"}]})))
    ok("período sem movimento é normal, não é erro",
       conferir_resposta({"transacoes": []}, []) == "")

    # A BUSCA DE PONTA A PONTA, só com a REDE trocada: o token, o mTLS em
    # arquivo temporário, a fatia de 90 dias, `ler` e a conferência do formato
    # rodam de verdade. Sem ninguém olhando antes de gravar (busca automática,
    # `inter_auto.py`), resposta fora do formato tem de virar erro.
    import types as _ty_r
    _env_r = {"TESTE_CLIENT_ID": "id", "TESTE_CLIENT_SECRET": "seg",
              "TESTE_CERT": "-----BEGIN-----\\nc\\n-----END-----",
              "TESTE_KEY": "-----BEGIN-----\\nk\\n-----END-----"}
    _guard_env = {k: os.environ.get(k) for k in _env_r}
    os.environ.update(_env_r)

    class _Resp:
        def __init__(self, cod, corpo):
            self.status_code, self._c = cod, corpo

        def json(self):
            return self._c

    def _falso_requests(corpo_extrato):
        return _ty_r.SimpleNamespace(
            post=lambda *a, **k: _Resp(200, {"access_token": "t",
                                             "scope": ESCOPO}),
            get=lambda *a, **k: _Resp(200, corpo_extrato))
    _guard_req = sys.modules.get("requests")
    try:
        sys.modules["requests"] = _falso_requests(_resp)
        _l_ok, _e_ok = buscar("TESTE", date(2026, 10, 1), date(2026, 10, 13))
        sys.modules["requests"] = _falso_requests({"dados": []})
        _l_ruim, _e_ruim = buscar("TESTE", date(2026, 10, 1),
                                  date(2026, 10, 13))
        # 3b: o saldo, na forma da especificação oficial com dataSaldo, e o
        # endpoint e o parâmetro que a busca usa.
        _pedidos_sd = []

        def _get_sd(url, **k):
            _pedidos_sd.append((url, (k.get("params") or {}).get("dataSaldo")))
            return _Resp(200, {"disponivel": 2850.55})
        sys.modules["requests"] = _ty_r.SimpleNamespace(
            post=lambda *a, **k: _Resp(200, {"access_token": "t", "scope": ESCOPO}), get=_get_sd)
        _sd_ok, _sd_e = buscar_saldos("TESTE", ["2026-12-22", "2026-11-30"])
        sys.modules["requests"] = _falso_requests({"bloqueadoCheque": 1.0})
        _sd_ruim, _sd_e2 = buscar_saldos("TESTE", ["2026-12-22"])
    finally:
        if _guard_req is None:
            sys.modules.pop("requests", None)
        else:
            sys.modules["requests"] = _guard_req
        for k, v in _guard_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    ok("a busca devolve os lançamentos da resposta do Inter",
       _e_ok == "" and [x["valor"] for x in _l_ok] == [-1303.0, 250.5])
    ok("resposta fora do formato não devolve nada e vira erro",
       _l_ruim == [] and "formato inesperado" in _e_ruim)
    ok("saldo: um GET por dia em /banking/v2/saldo?dataSaldo=, e o disponivel volta",
       _sd_e == "" and _sd_ok == {"2026-11-30": 2850.55, "2026-12-22": 2850.55}
       and all(u.endswith("/banking/v2/saldo") for u, _d in _pedidos_sd)
       and sorted(d for _u, d in _pedidos_sd) == ["2026-11-30", "2026-12-22"])
    ok("saldo: resposta sem disponivel vira erro, e não saldo zero",
       _sd_ruim == {} and "sem 'disponivel'" in _sd_e2)

    # Os gravados na forma de `lancamentos.carregar` (o CSV já subido).
    _grav = [{"conta": "inter-116183837", "data": "2026-10-08",
              "valor": -1303.0, "descricao": "texto do CSV"},
             {"conta": "itau-1", "data": "2026-10-08", "valor": 250.5}]
    _n = novos(_l, _grav, "inter-116183837")
    ok("o que o CSV já gravou não volta — casa por data e valor",
       [x["valor"] for x in _n] == [250.5])
    ok("dois iguais no mesmo dia: o segundo da API é novo",
       len(novos(_l[:1] * 2, _grav, "inter-116183837")) == 1)

    # O CSV subido DEPOIS da API: a linha que a API já gravou (outro texto)
    # vai para `pular`; a nova, não.
    _csv = [{"data": date(2026, 10, 8), "valor": 250.5,
             "descricao": 'Pix recebido: "MERCADO LIVRE"'},
            {"data": date(2026, 10, 9), "valor": -40.0, "descricao": "nova"}]
    import lancamentos as _lan_t
    _api_grav = [dict(x, conta="inter-116183837",
                      id=_lan_t.identidade(x, "inter-116183837"))
                 for x in _l]
    _pj = ja_trazidos(_csv, _api_grav, "inter-116183837")
    _ids_csv = [i["id"] for i in _lan_t.com_identidade(_csv, "inter-116183837")]
    ok("o CSV não grava de novo o que a API já trouxe com outro texto",
       _pj == {_ids_csv[0]})
    ok("e o que já está gravado com a mesma identidade fica para o gravar",
       ja_trazidos(_csv, [dict(c, id=i, conta="inter-116183837")
                          for c, i in zip(_csv, _ids_csv)],
                   "inter-116183837") == set())

    _p = periodos(date(2026, 1, 1), date(2026, 6, 30))
    ok("o período é fatiado em até 90 dias",
       _p[0] == (date(2026, 1, 1), date(2026, 3, 31))
       and _p[-1][1] == date(2026, 6, 30)
       and all((b - a).days < 90 for a, b in _p))

    # 3b (25/12): os dias de saldo que faltam — fechados, e os fins de mês.
    _ds = datas_de_saldo(date(2026, 12, 23), {"2026-12-22"})
    ok("saldo: os 5 dias antes de hoje e os 6 fins de mês, sem hoje e sem o que já tem",
       "2026-12-23" not in _ds and "2026-12-22" not in _ds and "2026-12-18" in _ds
       and {"2026-11-30", "2026-10-31", "2026-09-30", "2026-08-31", "2026-07-31", "2026-06-30"} <= set(_ds)
       and len(_ds) == 10)
    ok("saldo: a resposta oficial com dataSaldo traz só o disponivel",
       ler_saldo({"disponivel": 2850.55}) == 2850.55 and ler_saldo({}) is None)

    print("\nfalhas:", falhas)
    sys.exit(1 if falhas else 0)
