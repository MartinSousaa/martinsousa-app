"""composicao.py — o que entra no ponto de equilíbrio, e de que lado.

O DEFEITO QUE ELE CORRIGE
--------------------------
`home_gestao.py` chamava `linhas_de_equilibrio()` SEM ARGUMENTO. Isso usa as
constantes de `financeiro_equilibrio.py` — uma foto de custo tirada em 2026 e
chumbada no código. O custo fixo que o dono cadastra, a folha que ele mantém,
as assinaturas que ele acabou de levantar: nada disso chegava à conta.

Ele perguntou exatamente isso: *"Quais custos o sistema está considerando para
traçar a meta? Se é com base no meu preenchimento…"*. Não era.

A REGRA QUE DECIDE O LADO, E ELA É UMA SÓ
------------------------------------------
    faturamento de equilíbrio  =  custo fixo  ÷  margem de contribuição
                                  ─────────      ──────────────────────
                                  NUMERADOR          DENOMINADOR

    numerador    o que sai igual vendendo 100 ou 3.000
    denominador  o que sobe junto com a venda

Um gasto no lado errado não erra um pouco: ele erra a conta inteira. Somar
mercadoria ao numerador e ainda dividir por 29,82% conta o mesmo custo duas
vezes e leva o equilíbrio de R$ 132 mil para R$ 269 mil.

O QUE FOI DECIDIDO COM O DONO, ITEM A ITEM
-------------------------------------------
    NUMERADOR    despesas operacionais (água, luz, internet, aluguéis,
                 estacionamento FIXO), serviços/assinaturas, Folha Gerência
    DENOMINADOR  mercadoria, embalagem, comissão, frete, NF/impostos, FLEX,
                 ADS, e o custo operacional por venda
    2ª LINHA     PRONAMPs — parcela de empréstimo sai do caixa, mas não é
                 custo de operar
    FORA         transferência entre contas, aplicação, rateio de custo fixo
                 — dinheiro mudando de lugar não é gasto

O HEADCOUNT TEM DUAS RESPOSTAS, E AS DUAS SÃO CERTAS
-----------------------------------------------------
Enquanto a Reserva cobre, a folha do quadro não pesa no equilíbrio de hoje —
quem a paga é a verba aplicada. Mas ela volta no dia em que a reserva acabar.

Por isso saem SEMPRE os dois números: o equilíbrio de hoje e o equilíbrio com
o Headcount dentro. A distância entre eles é quanto o faturamento precisa
subir, e é a resposta para a pergunta que ele fez.

AS ASSINATURAS SAEM DO CUSTO OPERACIONAL
-----------------------------------------
Elas são fixas — paga-se o mesmo Trello vendendo 100 ou 3.000 — e por isso vão
ao numerador. Mas elas TAMBÉM aparecem nos baldes SERVIÇO do PIX e do cartão,
que compõem o custo operacional por venda. Sem subtraí-las de lá, o mesmo
Trello conta duas vezes: uma como fixo, outra diluído em cada venda.
"""

import unicodedata

# ── De que lado cada finalidade cai ─────────────────────────────────────────
# Só os nomes que o Studio usa (`finalidades_tela.py:118`). O que não estiver
# aqui cai em DESCONHECIDA e APARECE na tela — finalidade nova entrando muda
# de lado sozinha em silêncio é como a conta passa a mentir sem ninguém ver.
# PÁGINA DO ML entra aqui pelo mesmo motivo das assinaturas, explicado no
# cabeçalho: são R$ 99,00 por mês vendendo 100 ou vendendo 3.000. Custo que
# não varia com o faturamento é fixo, e fixo vai ao numerador.
# TARIFA BANCÁRIA, pelo mesmo motivo (dono, 20/10): "é custo fixo sim, pago
# por ter a conta aberta no banco". No LPV ela continua como estava
# (`LPV_ALEM_DO_OPERACIONAL`), igual à PÁGINA DO ML.
NUMERADOR = ("CUSTO FIXO", "SERVIÇO", "SERVIÇOS", "FOLHA", "PÁGINA DO ML",
             "TARIFA BANCÁRIA")

# JÁ MEDIDO DENTRO DA MARGEM — e por isso NÃO pode ser somado de novo.
#
# As taxas de `financeiro_equilibrio.TAXAS_VARIAVEIS` foram medidas em 17.793
# vendas: custo do produto 35,95%, comissão 18,92%, frete 7,59%, NF 7,72%.
# MERCADORIA é o custo do produto; IMPOSTO é a NF; o repasse das plataformas é
# a comissão. Eles já estão descontados na margem.
#
# Somá-los outra vez como se fossem custo novo foi o defeito que os testes
# pegaram aqui dentro: a margem despencou de 29,82% para 8,43% e o equilíbrio
# saltou para R$ 560 mil. O erro que este arquivo existe para impedir,
# cometido dentro dele.
# BOLETO é forma de pagamento de MERCADORIA (dono, 19/10: "boleto bancário,
# quase sempre será compra de mercadoria"): fica com ela — medido na margem e
# fora do C.O. O boleto cadastrado na aba Boletos entra pelo estoque na baixa.
MEDIDO_NA_MARGEM = ("MERCADORIA", "IMPOSTO", "BOLETO",
                    "MERCADO LIVRE", "SHOPEE", "SHEIN", "TIKTOK", "AMAZON",
                    "SITE", "SITE MS")

# O CUSTO OPERACIONAL POR VENDA — o que a margem medida NÃO conhece.
#
# É o balde que o dono montou na planilha (DIN FINANÇAS, "PIX PARA LPV" e
# "CARTÃO PARA LPV"): tudo que sai por PIX e cartão MENOS mercadoria e NF,
# mais a fatura do ML e o líquido do Flex.
#
# Ele rateia isso por PARTICIPAÇÃO NO FATURAMENTO de cada venda — que é o
# mesmo que uma taxa sobre o faturamento. Por isso entra no denominador, ao
# lado de comissão e frete, e não no numerador.
# As quatro últimas vieram da fatura do ML (02/10). Todas variam com o
# volume de vendas — coleta e armazenamento no Full, comissão de afiliado,
# taxa de parcelamento, tarifa de devolução — e nenhuma está dentro das
# TAXAS_VARIAVEIS já medidas na margem: aquelas são custo do produto,
# "Custo por vender", frete e NF. Somá-las aqui não duplica nada.
OPERACIONAL = ("EMBALAGEM", "FLEX", "ADS", "ESTACIONAMENTO", "LIMPEZA",
               "OUTROS", "CONSUMO INTERNO",
               "CROSS DOCKING", "AFILIADOS", "PARCELAMENTO", "DEVOLUÇÃO ML")

SEGUNDA_LINHA = ("NÃO OPERACIONAL", "NAO OPERACIONAL", "EMPRESTIMO PRONAMP",
                 "REEMBOLSO PRONAMP")

FORA = ("TRANSFERENCIA ENTRE CONTAS", "TRANSFERÊNCIA ENTRE CONTAS",
        "TRANSFERENCIA", "APLICACAO", "APLICAÇÃO", "RATEIO CUSTO FIXO",
        "REEMBOLSO",
        # FATURA DO CARTÃO é FORMA DE PAGAMENTO, não finalidade. O que foi
        # comprado dentro dela já entra pela finalidade de cada compra;
        # somar a fatura inteira por cima contaria tudo duas vezes. Foi a
        # regra que o dono deu: "ele não pode planilhar gastos fixos cobrados
        # nos cartões e depois pegar o total da fatura que contém alguns
        # desses custos e somar, vai duplicar".
        "FATURA DO CARTÃO", "FATURA DO CARTAO", "FATURA CARTÃO",
        "CHEQUE", "CHEQUES",
        # RETIRADA DE SÓCIOS e JUROS E IOF (dono, 21/12): dinheiro que sai sem
        # ser custo de operar. FORA do C.O., do LPV e do equilíbrio; a DRE lê
        # as duas pela finalidade, abaixo do EBIT (`dre.financeiro`).
        "RETIRADA DE SÓCIOS", "RETIRADA DE SOCIOS", "JUROS E IOF")


# O LPV MENSAL — o que entra nele, decidido com o dono em 02/10.
#
# É o balde OPERACIONAL acima, mais estas. Elas NÃO mudam de lado no ponto de
# equilíbrio: PÁGINA DO ML continua fixa no numerador (R$ 99 por mês vendendo
# 100 ou 3.000), e BOLETO e TARIFA BANCÁRIA seguem fora do equilíbrio como
# estavam. Mudar o lado delas aqui mexeria na Home inteira — o pedido foi o LPV.
#
# Ficam FORA do LPV, nas palavras dele: mercadoria (com qualquer das duas
# grafias), custo fixo, assinaturas ("é custo fixo"), imposto e transferência
# entre contas. Todas já caem fora por não serem "operacional".
LPV_ALEM_DO_OPERACIONAL = ("PÁGINA DO ML", "TARIFA BANCÁRIA")


# Fora do LPV mesmo sem estar em lado nenhum: a grafia longa de mercadoria e
# o rótulo de linha sem finalidade.
LPV_SEMPRE_FORA = ("COMPRA DE MERCADORIA", "SEM CLASSIFICAÇÃO")


def entra_no_lpv(finalidade):
    """A saída com esta finalidade entra no custo operacional do LPV?

    A regra do dono é "TUDO entra, menos mercadoria, custo fixo, assinatura,
    imposto e transferência". Por isso finalidade que o Studio ainda não
    conhece ENTRA — e `lpv_mensal.calcular` a devolve à parte, para a tela
    dizer qual foi. Deixá-la de fora calada era o contrário da regra.
    """
    k = _chave(finalidade)
    if not k or k in {_chave(f) for f in LPV_SEMPRE_FORA}:
        return False
    if lado(finalidade) in ("operacional", "desconhecida"):
        return True
    return k in {_chave(f) for f in LPV_ALEM_DO_OPERACIONAL}


def _chave(t):
    t = unicodedata.normalize("NFKD", str(t or ""))
    return "".join(c for c in t if not unicodedata.combining(c)).upper().strip()


_MAPA = {}
for _grupo, _nome in ((NUMERADOR, "numerador"),
                      (OPERACIONAL, "operacional"),
                      (MEDIDO_NA_MARGEM, "ja_na_margem"),
                      (SEGUNDA_LINHA, "segunda_linha"), (FORA, "fora")):
    for _f in _grupo:
        _MAPA[_chave(_f)] = _nome


def lado(finalidade):
    """'numerador' | 'denominador' | 'segunda_linha' | 'fora' | 'desconhecida'.

    Devolve 'desconhecida' em vez de escolher um lado. Finalidade nova entrando
    calada num dos lados é como a conta passa a mentir: o número muda, ninguém
    mexeu em nada, e não há onde olhar.
    """
    return _MAPA.get(_chave(finalidade), "desconhecida")


def _num(v):
    """Valor da planilha como número. Texto impossível vira 0, e não exceção.

    Uma célula com "a confirmar" no meio do resumo derrubava a `separar` com
    ValueError — e a Home inteira junto, porque é ela que chama. Gasto que não
    dá para ler não pode ser o motivo de o dono não ver número nenhum.
    """
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip().replace("R$", "").replace(" ", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return 0.0


def separar(resumo_por_finalidade):
    """{lado: total} a partir de {finalidade: valor}, mais a lista do que
    não foi reconhecido.

    Os valores entram como MÓDULO: o resumo de gastos vem com saída negativa,
    e somar negativo com positivo daria um numerador menor do que a realidade.
    """
    fora = {"numerador": 0.0, "operacional": 0.0, "ja_na_margem": 0.0,
            "segunda_linha": 0.0, "fora": 0.0, "desconhecida": 0.0}
    nao_reconhecidas = []
    for fin, valor in (resumo_por_finalidade or {}).items():
        onde = lado(fin)
        v = abs(_num(valor))
        fora[onde] += v
        if onde == "desconhecida" and v > 0:
            nao_reconhecidas.append((str(fin), v))
    return {k: round(v, 2) for k, v in fora.items()}, \
        sorted(nao_reconhecidas, key=lambda x: -x[1])


def taxa_operacional(gasto_denominador, faturamento):
    """O custo operacional como FRAÇÃO do faturamento.

    Ratear por participação no faturamento — a mudança que o dono aplicou na
    planilha — é matematicamente o mesmo que cobrar um percentual. Em janeiro:
    14.266,34 / 205.891,79 = 6,93%.

    Era isto que faltava no denominador: a margem media de 29,82% não conhece
    esse custo, e por isso o equilíbrio saía baixo demais.
    """
    try:
        f = float(faturamento or 0.0)
        if f <= 0:
            return 0.0
        return max(0.0, float(gasto_denominador or 0.0)) / f
    except (TypeError, ValueError):
        return 0.0


def margem(taxas_medidas, taxa_op=0.0):
    """Quanto sobra de cada real, já descontado o custo operacional.

    `taxas_medidas` é `financeiro_equilibrio.TAXAS_VARIAVEIS` — custo do
    produto, comissão, frete e NF, medidos em 17.793 vendas. O custo
    operacional entra ao lado delas, como mais uma taxa.
    """
    variavel = sum(float(v) for v in (taxas_medidas or {}).values())
    return 1.0 - variavel - max(0.0, float(taxa_op or 0.0))


def numerador(custo_fixo=0.0, assinaturas=0.0, gerencia=0.0, headcount=0.0,
              teto_outros=0.0, saiu_no_extrato=0.0):
    """O custo que não varia com a venda. **Vem do CADASTRO.** None se vazio.

    `headcount` entra como ZERO no equilíbrio de hoje — enquanto a Reserva
    cobre, quem paga a folha do quadro é a verba aplicada, e não a operação.

    O CADASTRO MANDA, O EXTRATO CONFERE
    -----------------------------------
    Regra do dono, dita com todas as letras em 25/09: *"por que o sistema
    está utilizando os gastos via extrato para calcular meu custo fixo se já
    montamos o que ele compõe? O extrato é somente para atualizar os gastos
    mensais e conferir os valores dos custos fixos — e caso esteja diferente
    do projetado, ele alterará na base do custo fixo daquele mês para o valor
    real contido no extrato ou nas faturas"*.

    Ou seja: quem compõe o custo fixo é o cadastro. O extrato **corrige um
    item** quando o valor real vem diferente — e essa correção é uma
    atualização do cadastro, não uma substituição do total.

    O QUE ESTAVA ERRADO
    -------------------
    A conta fazia `max(cadastro, extrato)`. Com extrato pendente, o mês mal
    começado mandava no número; com extrato completo, ele substituía o
    cadastro inteiro. Nos dois casos o equilíbrio passava a depender de o mês
    já ter acontecido — e era por isso que a tela mostrava R$ 40.834 de
    equilíbrio com R$ 170.000 de meta de gastos.

    E O QUE A REGRA ANTIGA PROTEGIA
    -------------------------------
    Em 22/09 a Home abriu com meta de R$ 34.899 porque o cadastro somava
    R$ 585,81. O `max` escondia isso: mostrava um número plausível vindo de
    outro lugar. Agora o cadastro vazio devolve **None** — e a tela diz que
    falta cadastrar, em vez de desenhar uma linha de equilíbrio inventada.
    Um número que ninguém consegue conferir é pior que um espaço em branco.
    """
    do_cadastro = sum(max(0.0, float(v or 0.0)) for v in
                      (custo_fixo, assinaturas, gerencia, headcount))
    if do_cadastro <= 0:
        return None
    return round(do_cadastro + max(0.0, float(teto_outros or 0.0)), 2)


def equilibrio(num, marg):
    """O faturamento que zera o resultado. None quando não há margem.

    Margem zero ou negativa não tem equilíbrio: cada venda a mais aumenta o
    prejuízo, e nenhum faturamento paga a conta. Devolver um número enorme
    daria a impressão de que basta vender mais.
    """
    try:
        m = float(marg)
        n = max(0.0, float(num or 0.0))
    except (TypeError, ValueError):
        return None
    if m <= 0:
        return None
    return round(n / m, 2)


def montar(resumo_por_finalidade, faturamento, taxas_medidas,
           custo_fixo=0.0, assinaturas=0.0, gerencia=0.0, headcount=0.0,
           teto_outros=0.0):
    """Tudo de uma vez: os dois lados, as duas linhas e o que falta subir.

    Devolve um dicionário só, porque a tela precisa dos números E da origem
    deles. Número sem origem é número que ninguém consegue conferir.
    """
    lados, desconhecidas = separar(resumo_por_finalidade)
    # SÓ o balde operacional entra na taxa. O que já está na margem medida
    # fica de fora daqui — contá-lo de novo derruba a margem e infla o
    # equilíbrio, que é o erro mais caro que esta conta pode cometer.
    t_op = taxa_operacional(lados["operacional"], faturamento)
    m = margem(taxas_medidas, t_op)

    # O CADASTRO MANDA. O extrato vem junto, mas como conferência — ver
    # `numerador`. Sem cadastro, os dois numeradores são None e a tela diz
    # que falta cadastrar, em vez de desenhar um equilíbrio inventado.
    num_hoje = numerador(custo_fixo, assinaturas, gerencia, 0.0, teto_outros)
    num_depois = numerador(custo_fixo, assinaturas, gerencia, headcount,
                           teto_outros)

    hoje = equilibrio(num_hoje, m) if num_hoje is not None else None
    depois = equilibrio(num_depois, m) if num_depois is not None else None
    caixa = (equilibrio(num_hoje + lados["segunda_linha"], m)
             if num_hoje is not None else None)

    return {
        "margem": round(m, 4),
        "taxa_operacional": round(t_op, 4),
        "numerador_hoje": num_hoje,
        "numerador_com_headcount": num_depois,
        "equilibrio_hoje": hoje,
        "equilibrio_com_headcount": depois,
        "equilibrio_de_caixa": caixa,
        "cadastro_do_mes": round(sum(max(0.0, float(v or 0.0)) for v in
                                     (custo_fixo, assinaturas, gerencia)), 2),
        "falta_subir": (round(depois - hoje, 2)
                        if (hoje is not None and depois is not None) else None),
        "segunda_linha": lados["segunda_linha"],
        "gasto_operacional": lados["operacional"],
        "ja_na_margem": lados["ja_na_margem"],
        "fora_da_conta": lados["fora"],
        "desconhecidas": desconhecidas,
        # SEM CADASTRO NÃO HÁ EQUILÍBRIO, e a tela precisa dizer isso.
        "cadastro_vazio": num_hoje is None,
        # O EXTRATO COMO CONFERÊNCIA: quando o que já saiu da conta passa do
        # que está cadastrado, o cadastro está desatualizado — e é ELE que
        # precisa ser corrigido, com o valor real do extrato ou da fatura.
        # O número da tela não muda por causa disto; o aviso, sim.
        "extrato_passou_o_cadastro": (
            num_hoje is not None
            and lados["numerador"] > sum(max(0.0, float(v or 0.0)) for v in
                                         (custo_fixo, assinaturas, gerencia))),
        "saiu_no_extrato": lados["numerador"],
        "partes": {"custo fixo": round(float(custo_fixo or 0), 2),
                   "assinaturas": round(float(assinaturas or 0), 2),
                   "folha gerência": round(float(gerencia or 0), 2),
                   "teto de outros": round(float(teto_outros or 0), 2),
                   "folha headcount": round(float(headcount or 0), 2)},
    }


# ── Conferência ──────────────────────────────────────────────────────────────
# `python3 composicao.py`. Os números vêm da planilha do dono (DIN FINANÇAS,
# jan-ago/2026) e das taxas medidas em 17.793 vendas.
if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    TAXAS = {"custo do produto": 0.3595, "comissão": 0.1892,
             "frete": 0.0759, "NF": 0.0772}

    # ── de que lado cai cada finalidade ──────────────────────────────────
    ok("custo fixo é numerador", lado("CUSTO FIXO") == "numerador")
    ok("assinatura é numerador", lado("SERVIÇO") == "numerador")
    ok("embalagem é custo operacional — o dono mudou de ideia e está certo",
       lado("EMBALAGEM") == "operacional")
    ok("FLEX é operacional: varia com a venda e com o destino",
       lado("FLEX") == "operacional")
    ok("ADS é operacional", lado("ADS") == "operacional")

    # A DISTINÇÃO QUE DECIDE A CONTA INTEIRA.
    ok("mercadoria JÁ ESTÁ na margem medida",
       lado("MERCADORIA") == "ja_na_margem")
    ok("imposto também — é a NF dos 7,72%",
       lado("IMPOSTO") == "ja_na_margem")
    ok("o repasse das plataformas também — é a comissão dos 18,92%",
       lado("MERCADO LIVRE") == "ja_na_margem"
       and lado("SHOPEE") == "ja_na_margem")

    ok("PRONAMP é 2ª linha", lado("NÃO OPERACIONAL") == "segunda_linha")
    # 21/12: retirada e juros não são custo de operar — fora do C.O. e do LPV.
    ok("RETIRADA DE SÓCIOS e JUROS E IOF ficam fora do C.O., do LPV e do equilíbrio",
       lado("RETIRADA DE SÓCIOS") == lado("Retirada de socios") == lado("JUROS E IOF") == "fora"
       and not entra_no_lpv("RETIRADA DE SÓCIOS") and not entra_no_lpv("JUROS E IOF"))
    ok("transferência entre contas fica FORA",
       lado("TRANSFERENCIA ENTRE CONTAS") == "fora")
    ok("aplicação fica fora — é investimento, não gasto",
       lado("APLICACAO") == "fora")
    ok("acento não muda o lado", lado("SERVICO") == lado("SERVIÇO"))
    ok("minúscula também não", lado("mercadoria") == "ja_na_margem")
    ok("finalidade nova cai em DESCONHECIDA, e não num lado qualquer",
       lado("CRIPTOMOEDA") == "desconhecida")

    # ── separar, com o sinal que o extrato usa ───────────────────────────
    RESUMO = {"MERCADORIA": -41773.23, "EMBALAGEM": -2271.69,
              "CUSTO FIXO": -22842.00, "SERVIÇO": -897.04,
              "FLEX": -2099.85, "OUTROS": -1627.98,
              "NÃO OPERACIONAL": -15512.93,
              "TRANSFERENCIA ENTRE CONTAS": -80000.00,
              "XPTO NOVA": -1234.00}
    lados, desc = separar(RESUMO)
    ok("saída negativa entra como módulo", lados["numerador"] > 0)
    ok("o numerador soma custo fixo e serviço",
       abs(lados["numerador"] - (22842.00 + 897.04)) < 0.01)
    ok("o operacional soma embalagem, flex e outros",
       abs(lados["operacional"] - (2271.69 + 2099.85 + 1627.98)) < 0.01)
    ok("mercadoria vai para o balde do que já está na margem",
       lados["ja_na_margem"] == 41773.23)
    ok("a 2ª linha fica separada", lados["segunda_linha"] == 15512.93)
    ok("transferência não entra em lado nenhum da conta",
       lados["fora"] == 80000.00)
    ok("a finalidade nova é DEVOLVIDA para aparecer na tela",
       desc and desc[0][0] == "XPTO NOVA")

    # ── a taxa operacional ───────────────────────────────────────────────
    # Janeiro real: C.O.P.M 14.266,34 sobre faturamento 205.891,79 = 6,93%.
    ok("a taxa operacional de janeiro dá 6,93%",
       abs(taxa_operacional(14266.34, 205891.79) - 0.0693) < 0.0001)
    ok("faturamento zero não vira divisão por zero",
       taxa_operacional(1000, 0) == 0.0)

    # ── a margem ─────────────────────────────────────────────────────────
    ok("sem custo operacional a margem é a medida, 29,82%",
       abs(margem(TAXAS) - 0.2982) < 0.0001)
    ok("com 6,93% de operacional ela cai para ~22,9%",
       abs(margem(TAXAS, 0.0693) - 0.2289) < 0.0001)

    # ── o equilíbrio ─────────────────────────────────────────────────────
    ok("o equilíbrio é numerador ÷ margem",
       equilibrio(39338.0, 0.2982) == round(39338.0 / 0.2982, 2))
    ok("margem zero não tem equilíbrio", equilibrio(1000, 0) is None)
    ok("margem negativa também não", equilibrio(1000, -0.1) is None)
    ok("numerador zero dá equilíbrio zero", equilibrio(0, 0.3) == 0.0)

    # ── o mês real, montado inteiro ──────────────────────────────────────
    r = montar(RESUMO, 205891.79, TAXAS, custo_fixo=22842.0,
               assinaturas=2350.35, gerencia=22000.0, headcount=9900.0)
    ok("a margem do mês fica entre 25% e 29%", 0.25 < r["margem"] < 0.29)
    ok("o que já está na margem NÃO entra na taxa operacional",
       r["taxa_operacional"] < 0.04)
    ok("o equilíbrio de hoje NÃO tem o Headcount dentro",
       r["numerador_hoje"] == round(22842.0 + 2350.35 + 22000.0, 2))
    ok("e o de depois tem", r["numerador_com_headcount"]
       == round(r["numerador_hoje"] + 9900.0, 2))
    ok("o de depois é maior", r["equilibrio_com_headcount"] > r["equilibrio_hoje"])
    ok("e o 'falta subir' é a diferença entre os dois",
       abs(r["falta_subir"] - (r["equilibrio_com_headcount"]
                               - r["equilibrio_hoje"])) < 0.01)
    ok("o equilíbrio de caixa inclui o PRONAMP e é o maior de todos",
       r["equilibrio_de_caixa"] > r["equilibrio_hoje"])

    # A ARMADILHA: contar de novo o que já está na margem.
    _errado = equilibrio(r["numerador_hoje"],
                         margem(TAXAS, taxa_operacional(
                             r["gasto_operacional"] + r["ja_na_margem"],
                             205891.79)))
    ok("contar a mercadoria duas vezes infla o equilíbrio em mais de R$ 100 mil",
       _errado - r["equilibrio_hoje"] > 100_000)

    # ── O CADASTRO MANDA, O EXTRATO CONFERE ─────────────────────────────
    #
    # Regra do dono, 25/09: "por que o sistema esta utilizando os gastos via
    # extrato para calcular meu custo fixo se ja montamos o que ele compoe?
    # O extrato e somente para conferir — e caso esteja diferente, ele
    # alterara na base do custo fixo daquele mes para o valor real".
    ok("o extrato NAO manda no custo fixo",
       numerador(custo_fixo=29838.0, saiu_no_extrato=1_000_000.0) == 29838.0)
    ok("e nem quando o extrato esta pela metade",
       numerador(custo_fixo=29838.0, assinaturas=2350.35,
                 saiu_no_extrato=3000.0) == 32188.35)
    ok("nunca soma cadastro com extrato",
       numerador(custo_fixo=10000.0, saiu_no_extrato=10000.0) == 10000.0)
    ok("o teto de outros soma ao cadastro",
       numerador(custo_fixo=20000.0, teto_outros=9500.0) == 29500.0)
    # SEM CADASTRO, NENHUM NUMERO. Em 22/09 a Home abriu com meta de
    # R$ 34.899 porque o cadastro somava R$ 585,81 — e a regra do `max`
    # escondia isso mostrando um numero plausivel vindo de outro lugar.
    ok("cadastro vazio devolve None, e nao um numero de outro lugar",
       numerador(custo_fixo=0.0, saiu_no_extrato=29838.0) is None)
    _sem_cad = montar({"CUSTO FIXO": -21557.0}, 200000.0, TAXAS,
                      custo_fixo=0.0, teto_outros=9500.0)
    ok("sem cadastro nao ha equilibrio nenhum",
       _sem_cad["equilibrio_hoje"] is None
       and _sem_cad["equilibrio_de_caixa"] is None
       and _sem_cad["equilibrio_com_headcount"] is None)
    ok("e a tela sabe dizer por que", _sem_cad["cadastro_vazio"])
    ok("sem os dois lados, nao ha 'falta subir'",
       _sem_cad["falta_subir"] is None)

    # O EXTRATO COMO CONFERENCIA: passou do cadastro, o cadastro e que esta
    # desatualizado. O numero nao muda por isso; o aviso, sim.
    _confere = montar({"CUSTO FIXO": -40000.0}, 200000.0, TAXAS,
                      custo_fixo=22842.0, assinaturas=2350.35)
    ok("extrato acima do cadastro vira aviso, e nao troca a conta",
       _confere["extrato_passou_o_cadastro"]
       and _confere["numerador_hoje"] == round(22842.0 + 2350.35, 2))
    _ok_cad = montar({"CUSTO FIXO": -1000.0}, 200000.0, TAXAS,
                     custo_fixo=22842.0, assinaturas=2350.35)
    ok("extrato abaixo do cadastro nao acusa nada",
       not _ok_cad["extrato_passou_o_cadastro"])
    ok("e o cadastro do mes sai escrito para conferencia",
       _ok_cad["cadastro_do_mes"] == round(22842.0 + 2350.35, 2))

    # As duas finalidades que apareceram na tela do dono e ficavam de fora.
    ok("FOLHA é numerador", lado("FOLHA") == "numerador")
    ok("FATURA DO CARTÃO fica FORA — é forma de pagamento",
       lado("FATURA DO CARTÃO") == "fora")
    ok("cheque também — o gasto já entrou pela finalidade dele",
       lado("CHEQUES") == "fora")

    # O CASO DE 22/09, AGORA COM A REGRA NOVA: cadastro de R$ 585,81 contra
    # R$ 29.557 que ja sairam da conta. Antes o `max` trocava o numero em
    # silencio; agora a conta continua sendo a do cadastro E a tela acusa
    # que ele esta desatualizado — o conserto e corrigir o cadastro, que e
    # exatamente o que o dono disse que o extrato serve para fazer.
    _r2 = montar({"CUSTO FIXO": -21557.0, "FOLHA": -8000.0},
                 200000.0, TAXAS, custo_fixo=585.81, assinaturas=0.0,
                 gerencia=0.0, teto_outros=9500.0)
    ok("a tela acusa que o extrato passou o cadastro",
       _r2["extrato_passou_o_cadastro"])
    ok("e o numero continua sendo o do cadastro, nao o do extrato",
       _r2["numerador_hoje"] == round(585.81 + 9500.0, 2))

    # ── bordas ───────────────────────────────────────────────────────────
    _vazio, _d = separar({})
    ok("resumo vazio não quebra", sum(_vazio.values()) == 0.0 and _d == [])
    ok("sem faturamento a margem cai para a medida",
       abs(montar(RESUMO, 0, TAXAS)["margem"] - 0.2982) < 0.0001)
    ok("None em valor não derruba", separar({"CUSTO FIXO": None})[0] is not None)
    ok("texto impossível não derruba",
       separar({"CUSTO FIXO": "abc"})[0]["numerador"] == 0.0)

    # ── TODA FINALIDADE DA CASA TEM UM LADO ───────────────────────────────
    #
    # Esta é a guarda estrutural, e não mais uma asserção sobre um nome. O
    # defeito que ela impede: alguém cria uma finalidade na tela, ela não
    # existe aqui, `lado()` devolve "desconhecida" — e o gasto some do LPV
    # sem erro nenhum na tela. Foi exatamente o que aconteceria com CROSS
    # DOCKING, PÁGINA DO ML, AFILIADOS e PARCELAMENTO em 02/10.
    #
    # A lista NÃO é escrita aqui: ela vem de `favorecidos.FINALIDADES_BASE`,
    # o dono único. Copiá-la para cá seria a Forma 5 de novo, dentro da
    # guarda que existe para impedi-la.
    import favorecidos as _fv_g
    _sem_lado = [f for f in _fv_g.FINALIDADES_BASE
                 if lado(f) == "desconhecida"]
    ok("toda finalidade da casa tem lado — nenhuma some da conta",
       not _sem_lado)
    if _sem_lado:
        print("      sem lado:", _sem_lado)

    # E toda finalidade que a tela ADS-Cross GRAVA é uma da casa. Sem isto,
    # a quebra da fatura do ML inventaria um nome que nenhuma tela conhece.
    import fatura_ml as _fm_g
    _forasteiras = [v for v in _fm_g.FINALIDADE_DO_GRUPO.values()
                    if v not in _fv_g.FINALIDADES_BASE]
    ok("a quebra da fatura do ML só grava finalidade que a casa conhece",
       not _forasteiras)
    if _forasteiras:
        print("      forasteiras:", _forasteiras)

    # O LPV MENSAL: o que o dono disse que entra e o que não entra (02/10).
    # `entra_no_lpv` é lido por `lpv_mensal.calcular`.
    for _f in ("EMBALAGEM", "ADS", "CROSS DOCKING", "FLEX", "OUTROS",
               "CONSUMO INTERNO", "PÁGINA DO ML",
               "TARIFA BANCÁRIA", "Tarifa Bancaria"):
        ok(f"{_f} entra no LPV", entra_no_lpv(_f))
    for _f in ("MERCADORIA", "COMPRA DE MERCADORIA", "CUSTO FIXO", "SERVIÇO",
               "FOLHA", "IMPOSTO", "TRANSFERENCIA ENTRE CONTAS",
               "FATURA DO CARTÃO", "CHEQUES", "EMPRESTIMO PRONAMP", "", "BOLETO",
               "SHOPEE"):
        ok(f"{_f or '(vazia)'} NÃO entra no LPV", not entra_no_lpv(_f))
    ok("finalidade que o Studio não conhece entra (regra: tudo, menos...)",
       entra_no_lpv("MOTOBOY") and lado("MOTOBOY") == "desconhecida")
    ok("e linha sem classificação não entra", not entra_no_lpv("SEM CLASSIFICAÇÃO"))
    ok("e PÁGINA DO ML continua fixa no equilíbrio",
       lado("PÁGINA DO ML") == "numerador")
    ok("TARIFA BANCÁRIA é custo fixo no equilíbrio, com ou sem acento (dono, 20/10)",
       lado("TARIFA BANCÁRIA") == lado("Tarifa Bancaria") == "numerador")

    print("\nfalhas:", falhas)
    raise SystemExit(falhas)
