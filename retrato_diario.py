"""O RETRATO DIÁRIO (Triagem, 25/12; opção A decidida pelo dono).

Os agentes de análise do dono (Controladoria, Pessoas, Produtos/marketplaces,
Resultados do mês) rodam em sessões agendadas do Claude Code, sem planilha e
sem API. Eles leem um arquivo JSON por dia, num REPOSITÓRIO PRIVADO SEPARADO
(`retrato/AAAA-MM-DD.json`), que esta rotina grava de madrugada pela rotina
24 h (`fechar_expediente`).

O QUE NÃO SAI DO RAILWAY: nenhum token, nenhuma credencial. O único segredo
novo é o token de escopo fino do repositório do retrato, que fica na
variável `RETRATO_GITHUB_TOKEN` e só vai no cabeçalho da chamada ao GitHub.

O QUE NÃO ENTRA NO ARQUIVO (o histórico do git é PERMANENTE): nome de
fornecedor, de favorecido, de quem registrou, descrição de lançamento,
advertência e bônus. Da equipe, só o apelido (o primeiro nome do cadastro),
os pontos e o % da meta. `chaves_proibidas` confere o arquivo pronto antes de
gravar, e acha uma: não grava.

Cada parte sai de uma função que JÁ existe (Forma 5: um número, uma conta):
    vendas      base_vendas.somas_por_mes · produtos_analise.linhas_da_base ·
                visao_faturamento.por_plataforma
    custo       estoque._tabela_de_sku_sem_cache (aba PREÇO DE CUSTO)
    estoque     estoque.painel
    anúncios    indice_anuncios.ler_aba + anuncios_tela.eh_ativo
    placar      placar_core._processar · metas_config.carregar_config ·
                placar_snapshot.ler
    gastos      meta_gastos.linha_do_mes · lancamentos.resumo_por_finalidade
Parte que falha vira aviso NO PRÓPRIO ARQUIVO — o agente sabe o que faltou.

SEM O TOKEN, nada quebra: a rotina registra «retrato sem token» e segue.
"""
import base64
import collections
import json
import os
from datetime import datetime, timedelta

VERSAO = 2     # 2: o bloco «medidor_tela» (25/12)
VAR_TOKEN = "RETRATO_GITHUB_TOKEN"
VAR_REPO = "RETRATO_GITHUB_REPO"
REPO_PADRAO = "MartinSousaa/ms-studio-retrato"
PASTA = "retrato"
API = "https://api.github.com"
# Madrugada: das 4h às 6h59 de Brasília. A rotina roda de 15 em 15 min; a
# primeira passada da janela grava, as outras acham o arquivo e param. Três
# horas de janela: o GitHub fora do ar às 4h não perde o dia.
HORA_INICIO, HORA_FIM = 4, 6
DIAS_PLACAR = 62
TIMEOUT = 30
# Nome de campo que NUNCA vai ao repositório. Procura no nome da CHAVE, em
# minúsculas, em qualquer nível do arquivo.
PROIBIDOS = ("registrado_por", "fornecedor", "favorecido", "descricao", "descrição",
             "quem", "criado_por", "atualizado_por", "justificativa", "observacao",
             "adv_", "advert", "bonus", "bônus", "username", "cpf", "email",
             "telefone", "token", "senha", "cartoes")


def na_janela(agora):
    return HORA_INICIO <= agora.hour <= HORA_FIM


def caminho(agora):
    return f"{PASTA}/{agora:%Y-%m-%d}.json"


def chaves_proibidas(obj, onde=""):
    """[caminho] de toda chave proibida dentro do retrato. Pura."""
    fora = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            aqui = f"{onde}.{k}" if onde else str(k)
            if any(p in str(k).lower() for p in PROIBIDOS):
                fora.append(aqui)
            fora += chaves_proibidas(v, aqui)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            fora += chaves_proibidas(v, f"{onde}[{i}]")
    return fora


def _r(v, casas=2):
    try:
        return round(float(v or 0), casas)
    except (TypeError, ValueError):
        return 0.0


def _mes_txt(a, m):
    return f"{a}-{m:02d}"


def meses_do_retrato(hoje):
    """[(ano, mes)]: o mês corrente e o anterior — no dia 1º o corrente
    ainda não tem nada, e o agente de Resultados precisa do que fechou."""
    ant = (hoje.replace(day=1) - timedelta(days=1))
    return [(hoje.year, hoje.month), (ant.year, ant.month)]


# ── As seções, puras ────────────────────────────────────────────────────────
def vendas_por_produto(linhas, ano, mes):
    """[{produto, plataforma, ...}] do mês, a SOMA das linhas da BASE como
    `produtos_analise.linhas_da_base` as monta. Pura.

    Não é `produtos_analise.agregar`: aquela é a conta da UC, que deixa de fora
    a venda sem LPV e a pontual — aqui o agente quer o que foi VENDIDO, e um
    corte silencioso faria o total não fechar com a BASE."""
    P = {}
    for x in linhas or []:
        if x.get("mes") != mes:
            continue
        k = (x["produto"], x["plataforma"])
        p = P.setdefault(k, {"produto": k[0], "plataforma": k[1], "vendas": 0,
                             "unidades": 0.0, "faturamento": 0.0, "devolucao": 0.0,
                             "margem_contribuicao": 0.0, "custo_total": 0.0,
                             "comissao": 0.0, "frete": 0.0, "_sku": collections.Counter()})
        p["vendas"] += 1
        for de, para in (("q", "unidades"), ("fat", "faturamento"), ("dev", "devolucao"),
                         ("mc", "margem_contribuicao"), ("ct", "custo_total"),
                         ("com", "comissao"), ("fr", "frete")):
            p[para] += float(x.get(de) or 0)
        if x.get("sku"):
            p["_sku"][x["sku"]] += 1
    fora = []
    for p in P.values():
        sku = p.pop("_sku")
        p["sku"] = sku.most_common(1)[0][0] if sku else ""
        for k in ("unidades", "faturamento", "devolucao", "margem_contribuicao",
                  "custo_total", "comissao", "frete"):
            p[k] = _r(p[k])
        fora.append(p)
    return sorted(fora, key=lambda p: (-p["faturamento"], p["produto"], p["plataforma"]))


def indicadores_do_mes(somas):
    """Só os números de `base_vendas.somas_por_mes` de um mês. Pura."""
    return {k: _r(v) for k, v in (somas or {}).items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)}


def secao_estoque(pn):
    """O `estoque.painel` sem o cadastro cru (que traz quem registrou e o
    fornecedor): os totais e uma linha por produto. Pura."""
    import estoque as _e
    tot = {k: _r(pn.get(k)) for k in ("valor", "valor_fisico", "valor_full", "pecas_fisico",
                                       "pecas_full", "produtos", "valor_parado")}
    prods = []
    for l in pn.get("linhas") or []:
        p = l.get("produto") or {}
        prods.append({
            "produto": _e.nome_completo(p), "sku": str(p.get("sku") or ""),
            "sku_atacado": str(p.get("sku_atacado") or ""),
            "fisico": _r(l.get("fisico")), "full": _r(l.get("full")),
            "por_full": {k: _r(v) for k, v in (l.get("por_full") or {}).items()},
            "custo_unitario": _r(l.get("custo")), "valor": _r(l.get("valor")),
            "dias_desde_o_registro": l.get("dias"), "faixa": l.get("faixa"),
            "ultima_saida": str(l.get("ultima_saida") or "")})
    return {"totais": tot, "produtos": prods}


def secao_anuncios(linhas_indice):
    """Contagem por conta e a lista dos ATIVOS (regra de `eh_ativo`). Pura."""
    import indice_anuncios as _ix
    import anuncios_tela as _at
    c = {n: i for i, n in enumerate(_ix.COLUNAS)}
    por_conta, ativos = {}, []
    for r in linhas_indice or []:
        r = list(r) + [""] * (len(_ix.COLUNAS) - len(r))
        g = lambda n: r[c[n]]
        conta = str(g("Conta"))
        pc = por_conta.setdefault(conta, {"linhas": 0, "ativas": 0, "status": collections.Counter()})
        pc["linhas"] += 1
        pc["status"][str(g("Status"))] += 1
        if _at.eh_ativo(g("Plataforma"), g("Status"), g("ID da variação"), g("Estoque")):
            pc["ativas"] += 1
            ativos.append({"conta": conta, "anuncio": str(g("ID do anúncio")),
                           "variacao_id": str(g("ID da variação")), "titulo": str(g("Título")),
                           "variacao": str(g("Variação")), "sku": str(g("SKU da plataforma")),
                           "estoque": g("Estoque"), "preco": g("Preço"),
                           "codigo_studio": str(g("Código do produto no Studio (corrigir)"))})
    for pc in por_conta.values():
        pc["status"] = dict(pc["status"])
    return {"por_conta": por_conta, "ativos": ativos,
            "fora_do_indice": "Shein e TikTok não têm índice de anúncios no Studio"}


def pessoas(d, cfg, membros):
    """[{apelido, pontos, meta, pct_meta}] — a conta de
    `meu_desempenho.resumo_da_pessoa` (pts / meta da pessoa). Pura."""
    import metas_config as _mc
    fora = []
    for u, apelido in sorted((membros or {}).items(), key=lambda kv: kv[1]):
        pts = float((d.get("pts_membro") or {}).get(u, 0) or 0)
        meta = float((cfg or {}).get(f"meta_{u}", _mc.META_INDIVIDUAL_PADRAO) or 0)
        fora.append({"apelido": apelido, "pontos": _r(pts), "meta": _r(meta),
                     "pct_meta": _r((pts / meta * 100) if meta else 0.0, 1)})
    return fora


def historico_placar(registros, dias=DIAS_PLACAR):
    """Os retratos do Placar (`placar_diario`) sem o mapa de cartões. Pura."""
    campos = ("data", "pts_equipe", "pen_total", "saldo", "meta", "pct")
    return [{k: r.get(k) for k in campos} for r in (registros or [])[-dias:]]


def secao_gastos(linha, por_finalidade):
    """A meta de gastos do mês e o realizado por finalidade. Sem a
    observação (texto livre) e sem lançamento algum. Pura."""
    campos = ("mes", "rotulo", "meta", "realizado", "origem", "informado", "saldo",
              "pct", "projecao_vendas")
    meta = {k: (linha or {}).get(k) for k in campos}
    # Meta 0 é MÊS SEM META CADASTRADA na aba meta_gastos, não meta zero: o
    # agente não pode ler «gastou 100% acima» de uma meta que não existe.
    meta["meta_cadastrada"] = bool(float(meta.get("meta") or 0) > 0)
    return {"meta": meta,
            "por_finalidade": {str(k): _r(v) for k, v in (por_finalidade or {}).items()}}


def secao_medidor(linhas, agora, membros, login_para_user, dias=7):
    """As 5 piores telas da semana pelo medidor (`medidor_tela.piores`), com
    «mudou sem clique» primeiro (Triagem, 25/12). Quem passou por ela sai pelo
    APELIDO da equipe; login de fora da equipe vira «gestão» — login nenhum
    vai ao repositório. Pura sobre as linhas."""
    import medidor_tela as _med
    from collections import Counter
    corte = (agora - timedelta(days=dias)).strftime("%Y-%m-%d")
    regs = [dict(zip(_med.COLUNAS, l)) if isinstance(l, (list, tuple)) else dict(l)
            for l in (linhas or [])]
    regs = [r for r in regs if str(r.get("quando", ""))[:10] >= corte]

    def apelido(login):
        u = login_para_user(login) if str(login or "").strip() else ""
        return (membros or {}).get(u) or "gestão"
    fora = []
    for tela, tipo, vezes, pior, mediana in _med.piores(regs, agora, dias=dias):
        grupo = [r for r in regs if str(r.get("tela", "")) == tela and str(r.get("tipo", "")) == tipo]
        exemplos = Counter(str(r.get("detalhe") or "") for r in grupo if str(r.get("detalhe") or "").strip())
        fora.append({"tela": tela, "o_que_aconteceu": tipo, "vezes": vezes,
                     "pior_s": _r(pior), "mediana_s": _r(mediana),
                     "pessoas": sorted({apelido(r.get("usuario")) for r in grupo}),
                     "exemplos": [d for d, _n in exemplos.most_common(3)]})
    return {"dias": dias, "piores": fora}


# ── A montagem (lê as fontes) ───────────────────────────────────────────────
def _parte(avisos, nome, fn):
    try:
        return fn()
    except Exception as e:
        avisos.append(f"{nome}: {type(e).__name__}: {str(e)[:160]}")
        return None


def _ler_vendas(hoje, meses, avisos):
    import base_vendas as _bv
    import controle_ms as _cms
    import produtos_analise as _pa
    import visao_faturamento as _vf
    somas, erro = _bv.somas_por_mes()
    if erro:
        avisos.append(f"vendas (somas): {erro}")
    df, erro = _cms.ler(_bv.ABA)
    if erro or df is None:
        avisos.append(f"vendas (BASE): {erro or 'vazia'}")
        regs, cols = [], []
    else:
        regs, cols = df.to_dict("records"), list(df.columns)
    fora = {"aba": _bv.ABA, "meses": {}, "por_conta_no_ano": {}}
    for a in sorted({a for a, _ in meses}):
        linhas = _pa.linhas_da_base(regs, cols, _pa.lpv_por_mes(a, hoje), a)
        fora["por_conta_no_ano"][str(a)] = {k: _r(v) for k, v in _vf.por_plataforma(regs, a).items()}
        for aa, m in meses:
            if aa != a:
                continue
            pp = vendas_por_produto(linhas, a, m)
            ind = indicadores_do_mes((somas or {}).get((a, m)))
            fora["meses"][_mes_txt(a, m)] = {
                "indicadores": ind, "por_produto": pp,
                # A soma das linhas por produto contra o total da aba: a BASE
                # tem linha sem margem, que `linhas_da_base` não conta. O
                # agente vê a diferença em vez de um total que não fecha.
                "faturamento_por_produto_somado": _r(sum(p["faturamento"] for p in pp))}
    return fora


def _ler_custo(avisos):
    import estoque as _e
    tab, erro = _e._tabela_de_sku_sem_cache()
    if erro:
        # O erro vai TAMBÉM aos avisos do topo: escondido dentro da seção, o
        # agente leria «nenhum SKU» como «nenhum custo» (limite silencioso).
        avisos.append(f"custo: {erro}")
    return {"erro": erro or "",
            "por_sku": {str(s): {"custo": _r(v.get("custo")), "produto": str(v.get("produto") or "")}
                        for s, v in (tab or {}).items()}}


def _ler_estoque(hoje):
    import estoque as _e
    produtos, movs, _cod = _e._carregar_sem_cache()
    return secao_estoque(_e.painel(produtos, movs, hoje))


def _ler_anuncios():
    import indice_anuncios as _ix
    return secao_anuncios(_ix.ler_aba())


def _ler_placar(meses):
    import metas_config as _mc
    import placar_core as _pc
    import placar_snapshot as _ps
    dados = _pc._buscar_board()
    if not dados or not dados[0]:
        raise RuntimeError("o Trello não respondeu")
    fora = {"meses": {}, "historico_diario": historico_placar(_ps.ler())}
    for a, m in meses:
        d = _pc._processar(*dados, filtro_mes=(a, m))
        cfg = _mc.carregar_config(a, m)
        fora["meses"][_mes_txt(a, m)] = {
            "equipe": {"pontos": _r(d.get("pts_equipe")), "penalidades": _r(d.get("pen_total")),
                       "meta_equipe": _r(cfg.get("meta_equipe"))},
            "pessoas": pessoas(d, cfg, dict(_pc.MEMBROS_ATIVOS))}
    return fora


def _ler_gastos(meses):
    import lancamentos as _l
    import meta_gastos as _mg
    # SEM `lista`, de propósito: `do_mes` só aplica o cadastro (a finalidade
    # corrigida pelo gestor) quando ele mesmo lê (lancamentos.py:424). Passar
    # a lista daria outro número que a tela da meta de gastos.
    return {_mes_txt(a, m): secao_gastos(_mg.linha_do_mes(a, m),
                                         _l.resumo_por_finalidade(_l.do_mes(a, m)))
            for a, m in meses}


def _ler_medidor(agora, avisos):
    """A aba do medidor, SÓ LEITURA: aba que ainda não existe é aviso, nunca
    é criada daqui (o cron não escreve na planilha por causa do retrato)."""
    import gspread
    import medidor_tela as _med
    import placar_core as _pc
    import sheets as _sh
    try:
        linhas = _sh.planilha().worksheet(_med.ABA).get_all_values()[1:]
    except gspread.exceptions.WorksheetNotFound:
        avisos.append(f"medidor: a aba {_med.ABA} ainda não existe (nada registrado)")
        linhas = []
    return secao_medidor(linhas, agora, dict(_pc.MEMBROS_ATIVOS), _pc.username_do_login)


def montar(agora, leitores=None):
    """O retrato inteiro. `leitores` troca as fontes (a conferência)."""
    hoje = agora.date()
    meses = meses_do_retrato(hoje)
    avisos = []
    L = {"vendas": lambda: _ler_vendas(hoje, meses, avisos), "custo": lambda: _ler_custo(avisos),
         "estoque": lambda: _ler_estoque(hoje), "anuncios": _ler_anuncios,
         "placar": lambda: _ler_placar(meses), "gastos": lambda: _ler_gastos(meses),
         "medidor_tela": lambda: _ler_medidor(agora, avisos)}
    L.update(leitores or {})
    r = {"versao": VERSAO, "gerado_em": agora.isoformat(timespec="minutes"),
         "referente_a": (hoje - timedelta(days=1)).isoformat(),
         "meses": [_mes_txt(a, m) for a, m in meses]}
    for nome in ("vendas", "custo", "estoque", "anuncios", "placar", "gastos", "medidor_tela"):
        r[nome] = _parte(avisos, nome, L[nome])
    r["avisos"] = avisos
    return r


# ── O GitHub ────────────────────────────────────────────────────────────────
def _req_padrao(metodo, url, cab, corpo=None):
    import requests
    r = requests.request(metodo, url, headers=cab, json=corpo, timeout=TIMEOUT)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {}


def rodar(agora, log, simular=False, env=None, req=None, leitores=None):
    """Uma passada da rotina 24 h. Nunca levanta: o que falha vira log."""
    if not na_janela(agora):
        return None
    env = os.environ if env is None else env
    token = str(env.get(VAR_TOKEN) or "").strip()
    if not token:
        log(f"Retrato diário: retrato sem token (variável {VAR_TOKEN} ausente) — não gravei.")
        return "sem token"
    repo = str(env.get(VAR_REPO) or "").strip() or REPO_PADRAO
    req = req or _req_padrao
    cab = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
           "X-GitHub-Api-Version": "2022-11-28"}
    url = f"{API}/repos/{repo}/contents/{caminho(agora)}"
    try:
        st, _ = req("GET", url, cab)
    except Exception as e:
        log(f"Retrato diário: o GitHub não respondeu ({type(e).__name__}).")
        return "erro"
    if st == 200:
        return "ja gravado"
    if st != 404:
        log(f"Retrato diário: o GitHub respondeu {st} ao procurar {caminho(agora)} em {repo}.")
        return "erro"
    if simular:
        log(f"  [simulado] gravaria {caminho(agora)} em {repo}")
        return "simulado"
    r = montar(agora, leitores)
    proib = chaves_proibidas(r)
    if proib:
        log(f"Retrato diário: ABORTADO — campo proibido no arquivo: {', '.join(proib[:5])}.")
        return "proibido"
    txt = json.dumps(r, ensure_ascii=False, indent=1, default=str)
    corpo = {"message": f"retrato {agora:%Y-%m-%d}",
             "content": base64.b64encode(txt.encode("utf-8")).decode("ascii")}
    try:
        st, resp = req("PUT", url, cab, corpo)
    except Exception as e:
        log(f"Retrato diário: o envio falhou ({type(e).__name__}).")
        return "erro"
    if st in (200, 201):
        log(f"Retrato diário: gravado {caminho(agora)} ({len(txt) // 1024} KB"
            + (f", {len(r['avisos'])} aviso(s)" if r["avisos"] else "") + ").")
        return "gravado"
    log(f"Retrato diário: o GitHub recusou ({st}: {str((resp or {}).get('message', ''))[:120]}).")
    return "erro"


# ── Conferência ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from zoneinfo import ZoneInfo
    falhas = 0

    def ok(nome, cond, det=""):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome + (f"\n      {det}" if det and not cond else ""))

    FZ = ZoneInfo("America/Sao_Paulo")
    ag = datetime(2026, 12, 26, 4, 15, tzinfo=FZ)
    NM = "Porta 2 Relógio + Jóias"

    # VENDAS pela cadeia: as linhas saem de `linhas_da_base`, com registros na
    # forma de `controle_ms.ler(...).to_dict("records")`.
    import produtos_analise as _pa
    import visao_faturamento as _vf
    # O cabeçalho REAL da BASE DE VENDAS 2026 (cópia de 15/10, o mesmo dos
    # auto-testes de produtos_analise e visao_faturamento), e as linhas pela
    # porta da tela: `linhas_da_base` (Forma 7).
    cols = ['MÊS', 'MÊS/ANO', 'Data', 'Situação', 'Plataforma', 'Pedido', 'SKU', 'Produto',
            'Quantidade', 'Preço unitário', 'Total dos Produtos', 'Desconto', 'Custo Unitário',
            'Taxa de Comissão', 'Custo de Frete', 'Reembolso Flex', 'Custo Flex', 'FAT TOTAL',
            'CUSTO TOTAL', 'COMISSÃO', 'FRETE', 'NF', 'CUSTO OP.', 'DEVOLUÇÃO', 'MARGEM C.',
            'VENDAS', 'LPV', 'UNI. CONT.', 'MARGEM %', 'FAT - DEV']
    def _reg(d, plat, prod, q, fat, mc):
        return {"Data": d, "MÊS/ANO": "", "Plataforma": plat, "Produto": prod + "  ",
                "SKU": "PRJ-01", "Quantidade": q, "FAT TOTAL": fat, "MARGEM C.": mc,
                "CUSTO TOTAL": 10, "COMISSÃO": 5, "FRETE": 3, "NF": 1, "CUSTO OP.": 0,
                "DEVOLUÇÃO": 0, "Custo Flex": 0, "LPV": 18.0, "Custo Unitário": 4,
                "FAT - DEV": fat}
    regs = [_reg(datetime(2026, 12, 3), "MercadoLivre1", NM, 2, 100.0, 30.0),
            _reg(datetime(2026, 12, 4), "MercadoLivre2", NM, 1, 50.0, 15.0),
            _reg(datetime(2026, 12, 5), "Shopee1", NM, 3, 90.0, 20.0),
            _reg(datetime(2026, 11, 20), "MercadoLivre1", "Xadrez", 1, 70.0, 0)]
    linhas = _pa.linhas_da_base(regs, cols, {12: 40.0, 11: 40.0}, 2026)
    pp = vendas_por_produto(linhas, 2026, 12)
    ok("vendas: as linhas da BASE chegam (a cadeia leu as colunas)", len(linhas) >= 3, str(linhas)[:200])
    ml = [p for p in pp if p["produto"] == _pa.norm_titulo(NM) and "Mercado" in p["plataforma"]]
    ok("vendas: produto × plataforma soma ML1+ML2 (2 vendas, 3 un., R$ 150)",
       len(ml) == 1 and ml[0]["vendas"] == 2 and ml[0]["unidades"] == 3 and ml[0]["faturamento"] == 150,
       str(pp))
    ok("vendas: a Shopee fica em linha própria", any(p["plataforma"] != ml[0]["plataforma"]
                                                   and p["faturamento"] == 90 for p in pp), str(pp))
    ok("vendas: o mês anterior não entra no mês corrente",
       all(p["produto"] != _pa.norm_titulo("Xadrez") for p in pp))
    ok("vendas: por conta separa ML1 de ML2 (visao_faturamento.por_plataforma)",
       _vf.por_plataforma(regs, 2026).get("MercadoLivre2") == 50.0)
    ok("vendas: o mais vendido primeiro", pp[0]["faturamento"] == max(p["faturamento"] for p in pp))
    ok("vendas: só números das somas (nada de texto da linha)",
       indicadores_do_mes({"faturamento": 10, "linhas": 3, "x": "texto", "b": True}) ==
       {"faturamento": 10.0, "linhas": 3.0})

    # ESTOQUE: um painel na forma de `estoque.painel`, com o cadastro cru.
    import estoque as _e
    prod = {"id": "p1", "nome": NM, "variacao": "preto", "sku": "PRJ-01",
            "registrado_por": "Fulano", "fornecedor": "Fornecedor X", "custo_varejo": "4"}
    movs = [{"produto_id": "p1", "local": "fisico", "quantidade": "5", "tipo": "entrada",
             "data": "2026-12-01", "quem": "Fulano", "origem": "varejo"}]
    try:
        pn = _e.painel([prod], movs, ag.date())
        se = secao_estoque(pn)
        ok("estoque: a linha sai do painel real com nome e SKU",
           se["produtos"] and se["produtos"][0]["sku"] == "PRJ-01" and NM.split()[0] in se["produtos"][0]["produto"],
           str(se)[:200])
        ok("estoque: quem registrou e o fornecedor NÃO saem", not chaves_proibidas(se)
           and "Fulano" not in json.dumps(se, ensure_ascii=False)
           and "Fornecedor X" not in json.dumps(se, ensure_ascii=False))
    except Exception as e:
        ok("estoque: o painel real monta", False, f"{type(e).__name__}: {e}")

    # ANÚNCIOS: linhas na forma de `indice_anuncios.ler_aba` (14 colunas).
    import indice_anuncios as _ix
    def _ln(conta, plat, status, var="", est="3"):
        r = [""] * len(_ix.COLUNAS)
        c = {n: i for i, n in enumerate(_ix.COLUNAS)}
        r[c["Plataforma"]], r[c["Conta"]], r[c["ID do anúncio"]] = plat, conta, "MLB1"
        r[c["Título"]], r[c["Status"]], r[c["ID da variação"]], r[c["Estoque"]] = NM, status, var, est
        return r
    import anuncios_tela as _at
    _plat_ml = next(p for p, s in _at.STATUS_ATIVO.items() if s == "active") \
        if "active" in _at.STATUS_ATIVO.values() else list(_at.STATUS_ATIVO)[0]
    _st_ml = _at.STATUS_ATIVO[_plat_ml]
    sa = secao_anuncios([_ln("ML1", _plat_ml, _st_ml), _ln("ML1", _plat_ml, "paused"),
                         _ln("ML1", _plat_ml, _st_ml, var="9", est="0")])
    ok("anúncios: conta as linhas e os ativos pela regra de eh_ativo (variação zerada não é ativa)",
       sa["por_conta"]["ML1"]["linhas"] == 3 and sa["por_conta"]["ML1"]["ativas"] == 1
       and len(sa["ativos"]) == 1 and sa["ativos"][0]["titulo"] == NM, str(sa)[:300])

    # PESSOAS: a conta é a de meu_desempenho.resumo_da_pessoa (pela cadeia).
    import metas_config as _mc
    d = {"pts_membro": {"u1": 900, "u2": 0}, "pts_equipe": 900, "pen_total": 10}
    cfg = {"meta_u1": 1200, "meta_equipe": 5000, "adv_u1": 2}
    ps = pessoas(d, cfg, {"u1": "Myrella", "u2": "Beatriz"})
    ok("pessoas: apelido, pontos, meta e % — e nada de advertência",
       ps[1] == {"apelido": "Myrella", "pontos": 900.0, "meta": 1200.0, "pct_meta": 75.0}
       and not chaves_proibidas(ps), str(ps))
    ok("pessoas: sem meta cadastrada vale o padrão do Studio",
       ps[0]["meta"] == _mc.META_INDIVIDUAL_PADRAO)
    ok("pessoas: o username não sai (só o apelido)", "u1" not in json.dumps(ps))
    try:
        import meu_desempenho as _md
        _rp = _md.resumo_da_pessoa("u1", [{"pts_membro": d["pts_membro"], "cfg": cfg,
                                           "ano": 2026, "mes": 12, "saldo": 0, "meta_eq": 0}],
                                   {}, {}, ag.date())
        ok("pessoas: o % é o mesmo de meu_desempenho.resumo_da_pessoa (Forma 5)",
           abs(_rp["pct"] - ps[1]["pct_meta"]) < 0.05, f"{_rp['pct']} × {ps[1]['pct_meta']}")
    except Exception as e:
        ok("pessoas: meu_desempenho.resumo_da_pessoa roda com a mesma entrada", False,
           f"{type(e).__name__}: {e}")
    ok("placar: o histórico tira o mapa de cartões",
       historico_placar([{"data": "2026-12-25", "saldo": 5, "cartoes": "a:1"}]) ==
       [{"data": "2026-12-25", "pts_equipe": None, "pen_total": None, "saldo": 5,
         "meta": None, "pct": None}])

    # GASTOS: a linha de `meta_gastos.linha_do_mes` com observação livre.
    import meta_gastos as _mg
    lg = _mg.linha_do_mes(2026, 12, cadastro={"2026-12": {"meta": 1000.0, "informado": 0.0,
                                                          "observacao": "pagar o Fulano"}},
                          lista=[])
    sg = secao_gastos(lg, {"MERCADORIA": 300, "OUTROS": -20})
    ok("gastos: meta do mês e finalidade (estorno negativo fica negativo)",
       sg["meta"]["meta"] == 1000.0 and sg["por_finalidade"]["OUTROS"] == -20.0, str(sg))
    ok("gastos: a observação livre não sai", "Fulano" not in json.dumps(sg, ensure_ascii=False))
    ok("gastos: mês sem meta cadastrada diz que não tem (e não «meta 0»)",
       sg["meta"]["meta_cadastrada"] is True
       and secao_gastos(_mg.linha_do_mes(2026, 11, cadastro={}, lista=[]), {})["meta"]["meta_cadastrada"] is False)
    import estoque as _e_c
    _g_tab = _e_c._tabela_de_sku_sem_cache
    _e_c._tabela_de_sku_sem_cache = lambda: ({}, "A pasta do Drive não foi encontrada")
    try:
        _rc = montar(ag, {k: (lambda: {}) for k in ("vendas", "estoque", "anuncios", "placar", "gastos",
                                                     "medidor_tela")})
    finally:
        _e_c._tabela_de_sku_sem_cache = _g_tab
    ok("custo: o erro da PREÇO DE CUSTO sobe aos avisos do topo (não fica calado na seção)",
       any(a.startswith("custo:") and "Drive" in a for a in _rc["avisos"]), str(_rc["avisos"]))

    # GASTOS pelas funções da tela: SEM `lista`, senão o cadastro do gestor
    # não se aplica (lancamentos.py:424) e o número diverge da Home.
    import lancamentos as _l_c
    _gl = (_l_c.do_mes, _mg.linha_do_mes)
    _args = []
    _l_c.do_mes = lambda *a, **k: (_args.append(("do_mes", a, k)), [])[1]
    _mg.linha_do_mes = lambda *a, **k: (_args.append(("linha", a, k)), {"meta": 0})[1]
    try:
        _ler_gastos([(2026, 12)])
    finally:
        _l_c.do_mes, _mg.linha_do_mes = _gl
    ok("gastos: lidos como a Home lê (sem lista: o cadastro do gestor se aplica)",
       _args and all(len(a) == 2 and not k for _, a, k in _args), str(_args))

    # A GUARDA DE CONTEÚDO
    ok("guarda: acha chave proibida em qualquer nível",
       chaves_proibidas({"a": [{"b": {"Registrado_por": 1}}], "favorecido": 2}) ==
       ["a[0].b.Registrado_por", "favorecido"])
    ok("guarda: retrato limpo passa", chaves_proibidas({"apelido": "X", "vendas": [1]}) == [])
    ok("meses: no dia 1º entra o mês que fechou",
       meses_do_retrato(datetime(2026, 1, 1).date()) == [(2026, 1), (2025, 12)])

    # A ROTINA, com o GitHub e as fontes trocados
    lg_ = []
    log = lg_.append
    chamadas = []
    def gh(arquivo_existe):
        def req(metodo, url, cab, corpo=None):
            chamadas.append((metodo, url, cab, corpo))
            if metodo == "GET":
                return (200, {}) if arquivo_existe else (404, {})
            return 201, {"content": {}}
        return req
    fontes = {"vendas": lambda: {"meses": {}}, "custo": lambda: {"por_sku": {}},
              "estoque": lambda: {"totais": {}}, "anuncios": lambda: {"por_conta": {}},
              "placar": lambda: (_ for _ in ()).throw(RuntimeError("o Trello não respondeu")),
              "gastos": lambda: {}, "medidor_tela": lambda: {"piores": []}}
    env = {VAR_TOKEN: "tok-secreto-123"}
    ok("rotina: fora da janela não chama nada",
       rodar(ag.replace(hour=10), log, env=env, req=gh(False), leitores=fontes) is None and not chamadas)
    ok("rotina: SEM o token pula e registra «retrato sem token» — e não levanta",
       rodar(ag, log, env={}, req=gh(False), leitores=fontes) == "sem token"
       and not chamadas and any("retrato sem token" in l for l in lg_))
    ok("rotina: já gravado hoje não remonta nem regrava",
       rodar(ag, log, env=env, req=gh(True), leitores=fontes) == "ja gravado"
       and [c[0] for c in chamadas] == ["GET"])
    chamadas.clear()
    ok("rotina: grava 1 arquivo no repositório do retrato, no caminho do dia",
       rodar(ag, log, env=env, req=gh(False), leitores=fontes) == "gravado"
       and [c[0] for c in chamadas] == ["GET", "PUT"]
       and chamadas[1][1].endswith(f"/repos/{REPO_PADRAO}/contents/retrato/2026-12-26.json"), str(chamadas)[:200])
    _env = json.loads(base64.b64decode(chamadas[1][3]["content"]).decode())
    ok("rotina: o arquivo tem versão, data e o aviso da parte que falhou",
       _env["versao"] == VERSAO and _env["referente_a"] == "2026-12-25"
       and _env["placar"] is None and any("o Trello não respondeu" in a for a in _env["avisos"]), str(_env)[:300])
    ok("rotina: o token vai SÓ no cabeçalho — nem no arquivo nem no log",
       "tok-secreto-123" not in json.dumps(_env) and not any("tok-secreto" in l for l in lg_)
       and chamadas[1][2]["Authorization"] == "Bearer tok-secreto-123")
    chamadas.clear()
    ok("rotina: o repositório pode ser trocado pela variável",
       rodar(ag, log, env={**env, VAR_REPO: "x/y"}, req=gh(False), leitores=fontes) == "gravado"
       and "/repos/x/y/" in chamadas[0][1])
    chamadas.clear()
    _sujo = dict(fontes, estoque=lambda: {"produtos": [{"fornecedor": "X"}]})
    ok("rotina: campo proibido no arquivo NÃO grava",
       rodar(ag, log, env=env, req=gh(False), leitores=_sujo) == "proibido"
       and [c[0] for c in chamadas] == ["GET"])
    chamadas.clear()
    ok("rotina: simulação não grava", rodar(ag, log, simular=True, env=env, req=gh(False),
                                           leitores=fontes) == "simulado"
       and [c[0] for c in chamadas] == ["GET"])
    def _caiu(*a, **k):
        raise ConnectionError("x")
    ok("rotina: GitHub fora do ar não levanta", rodar(ag, log, env=env, req=_caiu, leitores=fontes) == "erro")
    ok("janela: 4h a 6h59", na_janela(ag.replace(hour=4)) and na_janela(ag.replace(hour=6, minute=59))
       and not na_janela(ag.replace(hour=7)) and not na_janela(ag.replace(hour=3)))
    # O MEDIDOR (Triagem, 25/12), com as linhas que o PRÓPRIO medidor monta
    # (`registros_da_passada`, a cadeia real — Forma 7), o pior nome real na
    # tela e um login da equipe e um de fora dela.
    import medidor_tela as _med
    import placar_core as _pc_m
    _agm = ag.replace(tzinfo=None)
    _ln = []
    _onde = "gestao > Operacional > 📦 Estoque > Porta 2 Relógio + Jóias"
    for _k in range(3):
        _ln += _med.registros_da_passada({"est_modo": "📊 Estoque cadastrado"}, {"est_modo": "⬆ Saída"},
                                         0.3, "Myrella", _onde, _agm - timedelta(days=1))
    _ln += _med.registros_da_passada({}, {}, 2.5, "leo", "Extratos", _agm - timedelta(days=2))
    _ln += _med.registros_da_passada({}, {}, 9.0, "Myrella", "Antiga", _agm - timedelta(days=20))
    _sm = secao_medidor(_ln, _agm, {"myrelladesouza": "Myrella"}, _pc_m.username_do_login)
    _pi = _sm["piores"]
    ok("medidor: «mudou sem clique» primeiro, com quantas vezes, o de → para e o apelido",
       _pi and _pi[0]["o_que_aconteceu"] == _med.MUDOU and _pi[0]["vezes"] == 3
       and _pi[0]["pessoas"] == ["Myrella"]
       and _pi[0]["exemplos"] == ["est_modo: 📊 Estoque cadastrado → ⬆ Saída"], str(_pi[:1]))
    ok("medidor: login de fora da equipe sai como «gestão», e login nenhum vai ao arquivo",
       any(p["tela"] == "Extratos" and p["pessoas"] == ["gestão"] for p in _pi)
       and "leo" not in json.dumps(_sm) and not chaves_proibidas(_sm), str(_pi))
    ok("medidor: só os últimos 7 dias", all(p["tela"] != "Antiga" for p in _pi))
    _rm = montar(ag, {**{k: (lambda: {}) for k in ("vendas", "custo", "estoque", "anuncios", "placar",
                                                    "gastos")},
                      "medidor_tela": lambda: (_ for _ in ()).throw(RuntimeError("planilha fora"))})
    # O LEITOR DE VERDADE, com a planilha trocada: aba que não existe vira
    # aviso, e o cron NUNCA cria aba por causa do retrato.
    import gspread as _gs
    import sheets as _sh_m

    class _PlSemAba:
        criou = []

        def worksheet(self, nome):
            raise _gs.exceptions.WorksheetNotFound(nome)

        def add_worksheet(self, **k):
            _PlSemAba.criou.append(k)
    _g_pl = _sh_m.planilha
    _sh_m.planilha = lambda *a, **k: _PlSemAba()
    try:
        _avm = []
        _lm = _ler_medidor(ag, _avm)
    finally:
        _sh_m.planilha = _g_pl
    ok("medidor: sem a aba, avisa e NÃO cria aba nenhuma",
       _lm == {"dias": 7, "piores": []} and not _PlSemAba.criou
       and any("ainda não existe" in a for a in _avm), str((_lm, _avm, _PlSemAba.criou)))
    ok("medidor: falha na leitura vira aviso do topo, e o resto do retrato segue",
       _rm["medidor_tela"] is None and any(a.startswith("medidor_tela:") for a in _rm["avisos"]))
    ok("constantes: a variável do token e a pasta são as que o passo a passo do dono cita",
       VAR_TOKEN == "RETRATO_GITHUB_TOKEN" and PASTA == "retrato" and HORA_INICIO == 4
       and HORA_FIM == 6 and DIAS_PLACAR > 31 and TIMEOUT > 0 and API.startswith("https://"))
    print(f"\n{falhas} falha(s)")
    sys.exit(1 if falhas else 0)
