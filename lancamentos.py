"""lancamentos.py — o que saiu e entrou, vindo do extrato e editável depois.

A DECISÃO QUE DEU A FORMA
------------------------
O dono escolheu: o extrato **entra sozinho**, sem tela de confirmação, e o que
precisar de correção se corrige depois — "um lápis na linha". É menos clique e
menos espera, e o custo é ter que desfazer quando algo entra errado. Daí as
duas capacidades obrigatórias deste módulo: alterar e apagar uma linha.

SUBIR O MESMO ARQUIVO DUAS VEZES NÃO PODE DOBRAR O MÊS
------------------------------------------------------
É o que vai acontecer: extrato baixado de novo, arquivo reenviado, o mesmo
período subindo duas vezes. Sem identidade, cada lançamento entraria outra vez
e o gasto do mês dobraria — em silêncio, porque nenhuma das duas cópias está
errada sozinha.

A identidade é conta + data + valor + descrição. Não é o número do documento:
o Inter não tem, e o Itaú repete o dele. Duas linhas realmente idênticas no
mesmo dia (dois Pix de R$ 10,00 para o mesmo fornecedor) são raras, e quando
acontecem o `seq` as separa.

O QUE ELE NÃO DECIDE
--------------------
Nada de finalidade. Isso é `favorecidos.py`, e a separação é de propósito: aqui
mora o fato (saiu R$ 1.303,00 para a APEXIMP em 03/08), lá mora o significado
(APEXIMP é mercadoria). O fato não muda; o significado o dono corrige quando
quiser, e a correção vale para o passado inteiro.
"""

import hashlib
from datetime import date, datetime, timezone, timedelta

import streamlit as st

ABA_NOME = "lancamentos"
COLUNAS = ["id", "conta", "data", "descricao", "favorecido", "valor",
           "tipo", "finalidade", "fixada", "observacao", "atualizado_em",
           "atualizado_por",
           # A 13ª, no FIM (dono, 21/12): "o que é" aquele gasto. No fim para
           # nenhuma linha antiga mudar de coluna; e não é a `observacao`,
           # que é marca do sistema (OBS_QUEBRA_ML, a trava de "editada").
           "justificativa"]

FUSO = timezone(timedelta(hours=-3))


def _txt_data(v):
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    return str(v or "").strip()[:10]


def identidade(lanc, conta="", seq=0):
    """A impressão digital de um lançamento. Sempre a mesma para o mesmo fato.

    `seq` só entra quando duas linhas do arquivo são idênticas em tudo — é o
    que impede que a segunda seja tomada pela primeira e descartada.
    """
    bruto = "|".join([
        str(conta or "").strip(),
        _txt_data(lanc.get("data")),
        f"{float(lanc.get('valor') or 0):.2f}",
        " ".join(str(lanc.get("descricao") or "").upper().split()),
        str(seq) if seq else "",
    ])
    return hashlib.sha1(bruto.encode("utf-8")).hexdigest()[:16]


def com_identidade(lancamentos, conta=""):
    """A lista com `id` em cada item, resolvendo os idênticos com `seq`."""
    fora, vistos = [], {}
    for l in (lancamentos or []):
        base = identidade(l, conta)
        n = vistos.get(base, 0)
        vistos[base] = n + 1
        novo = dict(l)
        novo["id"] = base if n == 0 else identidade(l, conta, seq=n)
        novo["conta"] = conta
        fora.append(novo)
    return fora


def _aba():
    import gspread
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        aba = planilha.worksheet(ABA_NOME)
    except gspread.WorksheetNotFound:
        nova = planilha.add_worksheet(title=ABA_NOME, rows=2000,
                                      cols=len(COLUNAS))
        nova.append_row(COLUNAS, value_input_option="RAW")
        return nova
    garantir_colunas(aba)
    return aba


_COLUNAS_OK = []


def garantir_colunas(aba):
    """A aba antiga tem 12 colunas; a 13ª (justificativa) nasce aqui, UMA vez.

    Sem ela, `atualizar` escreve até M numa grade que acaba em L (o Google
    recusa), e `get_all_records` não lê a coluna sem cabeçalho. Uma vez por
    processo: `col_count` já vem com a aba, e o cabeçalho é uma leitura só.
    Cabeçalho ocupado por OUTRO nome não é sobrescrito. Falha não derruba a
    leitura — a justificativa só sai vazia, e tenta de novo na próxima.
    """
    if _COLUNAS_OK:
        return
    try:
        n = len(COLUNAS)
        if int(aba.col_count) < n:
            aba.add_cols(n - int(aba.col_count))
        cab = aba.row_values(1)
        if len(cab) < n or not str(cab[n - 1]).strip():
            aba.update([[COLUNAS[-1]]], f"{_letra(n)}1",
                       value_input_option="RAW")
        _COLUNAS_OK.append(True)
    except Exception:
        pass


@__import__("pre_leitura").copia(120)
def carregar():
    """Todos os lançamentos gravados. [] em qualquer falha."""
    try:
        registros = __import__("sheets").para_ler(_aba).get_all_records()
    except Exception:
        return []
    fora = []
    for r in registros:
        if not str(r.get("id", "")).strip():
            continue
        try:
            valor = float(str(r.get("valor", 0) or 0).replace(",", "."))
        except ValueError:
            valor = 0.0
        fora.append({**{c: str(r.get(c, "") or "") for c in COLUNAS},
                     "valor": valor})
    return fora


def ids_gravados():
    """{id} do que já está na planilha. Para não subir duas vezes."""
    return {l["id"] for l in carregar()}


def carregar_ou_erro():
    """Todos os lançamentos, lidos AGORA, e LEVANTA se a planilha falhar.

    Para quem decide o que é repetido (18/11). `carregar()` devolve [] em
    qualquer falha — bom para desenhar tela, e péssimo para decidir: com a
    leitura falhando, "nada está gravado" e o arquivo inteiro entrava de novo.
    """
    registros = __import__("sheets").para_ler(_aba).get_all_records()
    fora = []
    for r in registros:
        if not str(r.get("id", "")).strip():
            continue
        try:
            valor = float(str(r.get("valor", 0) or 0).replace(",", "."))
        except ValueError:
            valor = 0.0
        fora.append({**{c: str(r.get(c, "") or "") for c in COLUNAS},
                     "valor": valor})
    return fora


def gravar(lancamentos, conta="", usuario="", pular=None):
    """Acrescenta o que ainda não existe. (novos, repetidos, erro).

    Nunca reescreve linha existente: o dono pode ter corrigido a finalidade à
    mão, e subir o extrato de novo não pode desfazer a correção dele.
    `pular`: ids que quem chama já sabe que estão gravados (sob outra
    identidade) — eles não contam como repetidos aqui.
    """
    itens = com_identidade(lancamentos, conta)
    if not itens:
        return 0, 0, ""
    try:
        ja = {l["id"] for l in carregar_ou_erro()}
    except Exception as e:
        return 0, 0, f"Não consegui ler o que já está gravado: {str(e)[:120]}"
    pular = set(pular or ())
    itens = [l for l in itens if l["id"] not in pular]
    if not itens:
        return 0, 0, ""
    novos = [l for l in itens if l["id"] not in ja]
    repetidos = len(itens) - len(novos)
    if not novos:
        return 0, repetidos, ""
    agora = datetime.now(FUSO).strftime("%Y-%m-%d %H:%M")
    linhas = [[
        l["id"], l.get("conta", ""), _txt_data(l.get("data")),
        str(l.get("descricao", ""))[:180], str(l.get("favorecido", ""))[:120],
        round(float(l.get("valor") or 0), 2), str(l.get("tipo", "")),
        str(l.get("finalidade", "")), _fixada(l),
        str(l.get("observacao", ""))[:200],
        agora, str(usuario or "")[:60],
        str(l.get("justificativa", ""))[:300],
    ] for l in novos]
    try:
        _aba().append_rows(linhas, value_input_option="RAW")
    except Exception as e:
        return 0, repetidos, str(e)[:200]
    carregar.clear()
    return len(novos), repetidos, ""


def atualizar(id_lanc, campos, usuario=""):
    """Muda campos de UMA linha. (ok, mensagem). É o lápis da tela."""
    alvo = str(id_lanc or "").strip()
    if not alvo:
        return False, "Sem identificador."
    try:
        aba = _aba()
        registros = aba.get_all_records()
        pos = next((i for i, r in enumerate(registros)
                    if str(r.get("id", "")).strip() == alvo), None)
        if pos is None:
            return False, "Lançamento não encontrado."
        linha = dict(registros[pos])
        linha.update({k: v for k, v in (campos or {}).items() if k in COLUNAS})
        # Editar a finalidade de UMA linha é dizer "esta é exceção". Sem a
        # marca, a releitura do cadastro desfaria a correção no clique
        # seguinte.
        if "finalidade" in (campos or {}):
            linha["fixada"] = "sim"
        linha["atualizado_em"] = datetime.now(FUSO).strftime("%Y-%m-%d %H:%M")
        linha["atualizado_por"] = str(usuario or "")[:60]
        fim = chr(ord("A") + len(COLUNAS) - 1)
        aba.update([[linha.get(c, "") for c in COLUNAS]],
                   f"A{pos + 2}:{fim}{pos + 2}", value_input_option="RAW")
    except Exception as e:
        return False, str(e)[:200]
    carregar.clear()
    return True, "Alterado."


def apagar(ids):
    """Apaga as linhas destes ids. (quantos, mensagem).

    Reescreve a aba sem elas em vez de apagar linha por linha: cada
    `delete_rows` é uma chamada, e apagar vinte linhas do extrato daria vinte
    idas ao Google — com o índice mudando a cada uma, que é como se apaga a
    linha errada.
    """
    alvo = {str(i).strip() for i in (ids or []) if str(i).strip()}
    if not alvo:
        return 0, "Nada selecionado."
    try:
        aba = _aba()
        registros = aba.get_all_records()
        ficam = [r for r in registros if str(r.get("id", "")).strip() not in alvo]
        apagados = len(registros) - len(ficam)
        if not apagados:
            return 0, "Nenhuma dessas linhas está gravada."
        # ESCREVE PRIMEIRO, LIMPA DEPOIS (18/11). Antes: `clear()` e depois
        # `update()` — se a segunda falhasse, a aba ficava VAZIA. Agora o que
        # fica é escrito por cima, e só então as linhas que sobraram embaixo
        # são limpas: falhou no meio, sobra linha repetida, nunca aba vazia.
        aba.update([COLUNAS] + [[r.get(c, "") for c in COLUNAS] for r in ficam],
                   "A1", value_input_option="RAW")
        ini, fim = len(ficam) + 2, len(registros) + 1
        if fim >= ini:
            aba.batch_clear([f"A{ini}:{_letra(len(COLUNAS))}{fim}"])
    except Exception as e:
        return 0, str(e)[:200]
    carregar.clear()
    return apagados, f"{apagados} lançamento(s) apagado(s)."


def _letra(n):
    """1 → A, 12 → L, 27 → AA. Pura."""
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


# A observacao que a tela ADS-Cross grava em cada parte da quebra da fatura do
# ML. Ela tambem TRAVA a linha: as partes gravadas antes de 02/10 sairam sem
# `fixada`, e o cadastro as devolvia todas para a finalidade da linha do cartao.
OBS_QUEBRA_ML = "Quebra da fatura do ML (tela ADS-Cross)"
# ENTRADA DE EMPRESA DO GRUPO NO ITAÚ (dono via Triagem, 25/12): o Pix que
# entra no Itaú LG ou MS com o CNPJ da LG ou da MS é dinheiro do grupo
# mudando de conta — "PIX RECEBIDO LITTLE" e "PIX RECEBIDO MARTINS", R$ 100 a
# 150 mil por mês. O cadastro, por NOME, diz MERCADO LIVRE para esses nomes,
# e está certo no INTER (lá eles vêm do Mercado Pago). A conta decide, e o
# nome não: a marca trava a linha contra o cadastro, como a quebra do ML.
OBS_CONTA_DO_GRUPO = "Entrada de empresa do grupo no Itaú (CNPJ)"
FINALIDADE_CONTA_DO_GRUPO = "TRANSFERENCIA ENTRE CONTAS"


def _fixada(l):
    """"sim" quando quem grava ja trava a linha contra o cadastro. Senao, ""."""
    return "sim" if _eh_fixada(l) else ""


def _eh_fixada(l):
    if str(l.get("fixada", "")).strip().lower() in ("sim", "true", "1"):
        return True
    return str(l.get("observacao", "")).strip() in (OBS_QUEBRA_ML, OBS_CONTA_DO_GRUPO)


def aplicar_cadastro(linhas):
    """Relê a finalidade do cadastro de favorecidos, em cima do que está gravado.

    É o que faz "classifiquei uma vez e vale para o histórico inteiro" ser
    verdade. Sem isto, o lançamento guardava a finalidade que tinha no dia em
    que foi gravado, e responder um nome novo só valia para o extrato seguinte
    — o dono teria que apagar e subir tudo de novo a cada resposta.

    A linha marcada como `fixada` escapa: foi o dono que a editou no lápis, e
    uma exceção de uma linha não pode ser desfeita pela regra geral.
    """
    try:
        import favorecidos as _fv
        cad = _fv.carregar()
    except Exception:
        return linhas
    if not cad:
        return linhas
    fora = []
    for l in (linhas or []):
        if _eh_fixada(l):
            fora.append(l)
            continue
        nome = (l.get("favorecido") or l.get("descricao") or "")
        sentido = "entrada" if float(l.get("valor") or 0) > 0 else "saida"
        reg = _fv.casar(nome, cad, sentido)
        if reg and reg.get("finalidade"):
            l = {**l, "finalidade": reg["finalidade"]}
        elif not str(l.get("finalidade") or "").strip():
            # A MESMA ORDEM de `favorecidos.classificar`: sem cadastro e sem
            # finalidade gravada, a regra do nome. Sem isto, a entrada da Shein
            # sumia da fila (que classifica) e seguia sem finalidade nos totais.
            regra = _fv.por_regra(nome, sentido)
            if regra:
                l = {**l, "finalidade": regra}
        fora.append(l)
    return fora


# A COMPRA DO CARTÃO PESA NO MÊS EM QUE A FATURA É PAGA.
#
# Regra do dono, 17/09: "a régua é o CAIXA", e as parcelas "seguem consumindo
# a cota dos meses seguintes". A fatura traz a data da COMPRA — a parcela 7/10
# de uma compra de março vem com 17/03 na fatura de outubro. Pela data, ela
# cairia em março, mês fechado, e outubro ficaria sem ela.
#
# O mês do caixa vai na coluna `tipo` ("fatura AAAA-MM"), e a data da compra
# fica onde está. Mudar a data mudaria a identidade, e toda fatura já gravada
# entraria de novo.
TIPO_FATURA = "fatura "


def mes_de(l):
    """AAAA-MM em que o lançamento pesa no caixa. Um nome, uma resposta."""
    t = str(l.get("tipo") or "").strip()
    if t.startswith(TIPO_FATURA) and len(t) >= len(TIPO_FATURA) + 7:
        return t[len(TIPO_FATURA):len(TIPO_FATURA) + 7]
    return _txt_data(l.get("data"))[:7]


# A conta com que a tela grava toda fatura desde 28/09 (`extratos_tela`). É o
# que reconhece a fatura gravada ANTES do mês do caixa existir: sem isto, as
# compras dela não abatiam o pagamento, e o mesmo dinheiro contava duas vezes.
CONTA_CARTAO = "cartão · "


def eh_do_cartao(l):
    """Linha lançada de uma fatura de cartão?"""
    return (str(l.get("tipo") or "").strip().startswith(TIPO_FATURA)
            or str(l.get("conta") or "").startswith(CONTA_CARTAO))


# ══ JUSTIFICATIVA (dono, 21/12) ══════════════════════════════════════════
# "O que é" cada saída. SEM trava: só o alerta "⚠️ falta justificar".
# O PASSADO FICA COMO ESTÁ: exige só o que foi gravado depois da subida. A
# hora da gravação não serve de corte — `atualizado_em` muda a cada lápis, e
# corrigir uma linha velha a traria para o alerta. O corte é o FATO:
#   · banco: a data do lançamento a partir de 22/12/2026;
#   · cartão: a fatura que pesa no caixa a partir de 2027-01 (a compra pode
#     ter data velha — a parcela 7/10 —, e a fatura de dezembro já foi lida).
CORTE_JUSTIFICATIVA = "2026-12-22"
CORTE_JUSTIFICATIVA_CARTAO = "2027-01"

# SÓ ONDE PESA NA DRE (dono, 25/12): "precisamos listar quais movimentações
# precisam de justificativa por impactar significativamente o DRE". Pedir para
# toda saída deu 129 avisos em novembro; com esta regra, 18 (medido).
#   · CHEQUES pede sempre, em qualquer valor: a finalidade diz como foi pago,
#     e não o que foi pago.
#   · O resto pede a partir de R$ 100, se entra na DRE (`composicao.lado`) —
#     ou se não tem finalidade, ou é RETIRADA DE SÓCIOS (sai abaixo do lucro).
#   · Ficam de fora sempre: as recorrentes, e as que têm documento próprio.
VALOR_MINIMO_JUSTIFICATIVA = 100.0
JUSTIFICA_SEMPRE = ("CHEQUES",)
JUSTIFICA_MESMO_FORA_DA_DRE = ("", "RETIRADA DE SOCIOS")
ISENTAS_DE_JUSTIFICATIVA = (
    "TRANSFERENCIA ENTRE CONTAS", "TRANSFERENCIA", "APLICACAO", "RESGATE",
    "FOLHA", "CUSTO FIXO", "TARIFA BANCARIA", "FATURA DO CARTAO",
    "NAO OPERACIONAL",
    # 25/12: recorrentes ou com documento próprio.
    "IMPOSTO", "ADS", "FLEX", "EMBALAGEM", "MERCADORIA",
    "EMPRESTIMO PRONAMP", "REEMBOLSO PRONAMP",
)


def _sem_acento(t):
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t or ""))
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).upper().split())


def exige_justificativa(l):
    """Esta linha precisa dizer o que é? Pura. Não olha se já disse."""
    try:
        v = -float(l.get("valor") or 0)
    except (TypeError, ValueError):
        return False
    if v <= 0:
        return False
    fin = _sem_acento(l.get("finalidade"))
    if fin in ISENTAS_DE_JUSTIFICATIVA:
        return False
    if fin not in JUSTIFICA_SEMPRE:
        if v < VALOR_MINIMO_JUSTIFICATIVA:
            return False
        if fin not in JUSTIFICA_MESMO_FORA_DA_DRE:
            import composicao as _cp
            if _cp.lado(fin) in ("fora", "desconhecida"):
                return False
    if eh_do_cartao(l):
        return mes_de(l) >= CORTE_JUSTIFICATIVA_CARTAO
    return _txt_data(l.get("data")) >= CORTE_JUSTIFICATIVA


def falta_justificar(linhas):
    """As linhas que precisam dizer o que é e ainda não dizem. Pura."""
    return [l for l in (linhas or []) if exige_justificativa(l)
            and not str(l.get("justificativa") or "").strip()]


def do_mes(ano, mes, lista=None):
    """Os lançamentos de um mês, com o cadastro já aplicado por cima."""
    alvo = f"{int(ano):04d}-{int(mes):02d}"
    fora = [l for l in (carregar() if lista is None else lista)
            if mes_de(l) == alvo]
    if lista is None:
        fora = aplicar_cadastro(fora)
    return sorted(fora, key=lambda l: str(l.get("data", "")))


def resumo_por_finalidade(lancamentos, so_saida=True):
    """{finalidade: total} — o que alimenta a meta de gastos.

    Transferência entre contas e as demais entradas que não são venda ficam de
    fora pela regra de `favorecidos`, e não por uma segunda lista escrita aqui.

    UMA entrada não fica de fora: o REEMBOLSO. Ele devolve dinheiro de um gasto
    que já foi contado — o fornecedor recebeu 660 por engano e devolveu 440, e
    o mês gastou 220, não 660. Ignorá-lo deixava a meta 440 mais apertada do
    que a realidade, e o dono já tinha dito como quer ver isso: o valor entra
    negativo, na própria linha.
    """
    import favorecidos as _fv
    fora = {}
    # O PAGAMENTO DA FATURA não soma por cima das compras dela: "pegar o total
    # da fatura que contém alguns desses custos e somar, vai duplicar" (dono,
    # 22/09). Ele vale só pelo que as compras lançadas NÃO explicam — fatura
    # paga e ainda não anexada continua contando, inteira, como antes.
    pago = cartao_pago(lancamentos) if so_saida else 0.0
    if pago:
        resto = round(pago - cartao_detalhado(lancamentos), 2)
        if resto > 0:
            fora[FATURA] = resto
    for l in (lancamentos or []):
        valor = float(l.get("valor") or 0)
        fin = (l.get("finalidade") or "").strip().upper() or "SEM CLASSIFICAÇÃO"
        if so_saida and _eh_pagamento_de_fatura(l, fin, valor):
            continue
        if valor >= 0:
            if not so_saida:                      # panorama: entrada soma
                fora[fin] = fora.get(fin, 0.0) + abs(valor)
            elif _fv.abate_meta(fin):             # meta: reembolso desconta
                fora[fin] = fora.get(fin, 0.0) - abs(valor)
            continue
        if so_saida and not _fv.consome_meta(fin):
            continue
        fora[fin] = fora.get(fin, 0.0) + abs(valor)
    return dict(sorted(fora.items(), key=lambda x: -x[1]))


FATURA = "FATURA DO CARTÃO"
_FATURA_GRAFIAS = {"FATURA DO CARTÃO", "FATURA DO CARTAO", "FATURA CARTÃO",
                   "FATURA CARTAO"}


def _eh_pagamento_de_fatura(l, fin, valor):
    """A saída do EXTRATO que paga a fatura. A linha da própria fatura que
    marca o pagamento anterior é positiva e não passa por aqui."""
    return valor < 0 and fin in _FATURA_GRAFIAS and not eh_do_cartao(l)


def cartao_pago(lancamentos):
    """Quanto o extrato pagou de fatura de cartão nestas linhas."""
    total = 0.0
    for l in (lancamentos or []):
        v = float(l.get("valor") or 0)
        fin = (l.get("finalidade") or "").strip().upper()
        if _eh_pagamento_de_fatura(l, fin, v):
            total += -v
    return round(total, 2)


def cartao_detalhado(lancamentos):
    """Quanto das compras de fatura lançadas consome a meta, nestas linhas.

    É o que o previsto do cartão (aba CARTÕES) e o pagamento da fatura têm de
    descontar: essa parte já está contada, compra a compra, na finalidade dela.
    """
    import favorecidos as _fv
    total = 0.0
    for l in (lancamentos or []):
        v = float(l.get("valor") or 0)
        fin = (l.get("finalidade") or "").strip().upper() or "SEM CLASSIFICAÇÃO"
        if eh_do_cartao(l) and v < 0 and _fv.consome_meta(fin):
            total += -v
    return round(total, 2)


def preparar_fatura(lancs, competencia):
    """As linhas da fatura com o mês do caixa e a parcela no nome. Pura.

    A parcela entra na descrição porque é ela que separa a 7/10 da 8/10: as
    duas têm a mesma data (a da compra), o mesmo valor e o mesmo nome — sem
    ela, a 8/10 seria tomada pela 7/10 e descartada como repetida.
    """
    tipo = TIPO_FATURA + str(competencia)[:7]
    fora = []
    for l in (lancs or []):
        n = dict(l)
        n["tipo"] = tipo
        d = " ".join(str(n.get("descricao") or "").split())
        # O nome sem a parcela fica no favorecido: é por ele que o cadastro
        # reconhece a loja (`aplicar_cadastro`), e "ML · Parcela 7/10" não
        # casaria com o "ML" que o dono classificou.
        if not str(n.get("favorecido") or "").strip():
            n["favorecido"] = d
        if n.get("parcela_n") and "PARCELA" not in d.upper():
            d = f"{d} · Parcela {n['parcela_n']}/{n.get('parcela_de') or '?'}"
        n["descricao"] = d
        fora.append(n)
    return fora


def chave_de_fatura(l):
    """O que é o MESMO lançamento de fatura, sem olhar o nome do arquivo. Pura.
    Mês do caixa (`tipo`), data, valor e descrição (que já leva a parcela)."""
    return (str(l.get("tipo") or "").strip(), _txt_data(l.get("data")),
            f"{float(l.get('valor') or 0):.2f}",
            " ".join(str(l.get("descricao") or "").upper().split()))


def final_da_conta(conta):
    """'cartão · final 6777' → '6777'; nome de arquivo → ''. Pura."""
    import re as _re
    m = _re.search(r"\bfinal (\d{4})\b", str(conta or ""), _re.I)
    return m.group(1) if m else ""


def conta_do_cartao(l, conta_arquivo):
    """A conta da linha: o CARTÃO quando a fatura diz qual é; senão a do
    arquivo, como antes. Pura."""
    c = str(l.get("cartao") or "").strip()
    return f"{CONTA_CARTAO}final {c}" if c else conta_arquivo


def ja_gravados_na_fatura(itens, gravados):
    """{índice dos itens que JÁ estão gravados}. Pura.

    A FATURA REPETIDA (dono, 18/11): a identidade da linha levava o NOME DO
    ARQUIVO, e o banco dá um nome novo a cada download
    («FaturacartaoBusiness_181120261712.pdf») — anexar a mesma fatura de novo
    gravava tudo outra vez. As 12 recargas da Anthropic estavam três vezes.

    Aqui o mesmo lançamento é reconhecido pelo CONTEÚDO (`chave_de_fatura`),
    contado como multiconjunto: duas compras iguais na mesma fatura são duas, e
    só saem se já houver duas gravadas. Cartão diferente não casa — quando os
    dois lados dizem o cartão; linha antiga (conta = arquivo) casa com qualquer
    um, porque não diz.
    """
    from collections import defaultdict
    pool = defaultdict(list)
    for g in gravados or []:
        if str(g.get("conta") or "").startswith(CONTA_CARTAO):
            pool[chave_de_fatura(g)].append(final_da_conta(g.get("conta")))
    ja = set()
    for i, it in enumerate(itens or []):
        cands = pool.get(chave_de_fatura(it))
        if not cands:
            continue
        fin = final_da_conta(it.get("conta"))
        for j, fg in enumerate(cands):
            if not fin or not fg or fin == fg:
                ja.add(i)
                del cands[j]
                break
    return ja


SOBREPOSICAO_MINIMA = 0.8


def repetidos_de_fatura(gravados):
    """[{id, conta, data, descricao, valor, tipo, editada}] — as linhas de fatura
    gravadas MAIS DE UMA VEZ, para o dono apagar (18/11). Pura. NÃO apaga.

    Duas «contas» de cartão do mesmo mês são a MESMA fatura anexada duas vezes
    quando dividem pelo menos 80% das linhas (pelo conteúdo, `chave_de_fatura`).
    Coincidência entre cartões diferentes — o mesmo IOF de R$ 1,07 no mesmo dia
    — não junta duas contas: com 80%, só a fatura inteira repetida junta.

    Em cada grupo, de cada lançamento ficam tantas cópias quanto a conta que
    mais tem dele (duas compras iguais na mesma fatura são duas); o resto sai.
    Fica primeiro a cópia que o dono mexeu (fixada ou com observação).
    """
    from collections import Counter, defaultdict
    por_tipo = defaultdict(lambda: defaultdict(list))
    for g in gravados or []:
        if not str(g.get("conta") or "").startswith(CONTA_CARTAO):
            continue
        t = str(g.get("tipo") or "").strip()
        if not t:
            continue
        por_tipo[t][str(g.get("conta"))].append(g)
    fora = []
    for _t, contas in por_tipo.items():
        nomes = sorted(contas)
        cont = {c: Counter(chave_de_fatura(l) for l in contas[c]) for c in nomes}
        # Grupos de contas que são a mesma fatura (componentes ligados).
        pai = {c: c for c in nomes}

        def raiz(c):
            while pai[c] != c:
                pai[c] = pai[pai[c]]
                c = pai[c]
            return c
        for i, a in enumerate(nomes):
            for b in nomes[i + 1:]:
                if final_da_conta(a) and final_da_conta(b) and final_da_conta(a) != final_da_conta(b):
                    continue
                comum = sum((cont[a] & cont[b]).values())
                menor = min(sum(cont[a].values()), sum(cont[b].values()))
                if menor >= 3 and comum >= SOBREPOSICAO_MINIMA * menor:
                    pai[raiz(a)] = raiz(b)
        grupos = defaultdict(list)
        for c in nomes:
            grupos[raiz(c)].append(c)
        for membros in grupos.values():
            if len(membros) < 2:
                continue
            por_chave = defaultdict(list)
            for c in membros:
                for l in contas[c]:
                    por_chave[chave_de_fatura(l)].append(l)
            for k, ls in por_chave.items():
                fica = max(cont[c][k] for c in membros)
                if len(ls) <= fica:
                    continue
                ls = sorted(ls, key=lambda l: (not (_eh_fixada(l) or str(l.get("observacao") or "").strip()),
                                               str(l.get("atualizado_em") or ""), str(l.get("id"))))
                for l in ls[fica:]:
                    fora.append({"id": l["id"], "conta": l.get("conta", ""), "data": l.get("data", ""),
                                 "descricao": l.get("descricao", ""), "valor": l.get("valor", 0.0),
                                 "tipo": l.get("tipo", ""),
                                 "editada": bool(_eh_fixada(l) or str(l.get("observacao") or "").strip())})
    return sorted(fora, key=lambda x: (x["tipo"], x["data"], x["descricao"]))


def gravar_fatura(lancs, conta, competencia, usuario=""):
    """Grava a fatura no mês do caixa. (novos, repetidos, marcados, erro).

    A fatura gravada ANTES desta regra entrou sem o mês do caixa e sem a
    parcela no nome. Anexá-la de novo não pode duplicar: a linha antiga é
    reconhecida pela identidade antiga e só recebe o mês — finalidade e lápis
    do dono ficam como estão.
    """
    itens = preparar_fatura(lancs, competencia)
    if not itens:
        return 0, 0, 0, ""
    tipo = TIPO_FATURA + str(competencia)[:7]
    try:
        gravados = carregar_ou_erro()
    except Exception as e:
        return 0, 0, 0, f"Não consegui ler o que já está gravado: {str(e)[:120]}"
    por_id = {l["id"]: l for l in gravados}
    # Cada linha na conta do CARTÃO dela (a fatura do Itaú traz dois ou três
    # cartões no mesmo PDF), e não na do arquivo.
    contas = [conta_do_cartao(l, conta) for l in lancs]
    for it, c in zip(itens, contas):
        it["conta"] = c
    repetidas = ja_gravados_na_fatura(itens, gravados)
    marcar, novos_t, repetidos_t = {}, 0, 0
    for c in dict.fromkeys(contas):
        idx = [i for i, ci in enumerate(contas) if ci == c]
        sub_l = [lancs[i] for i in idx]
        sub_i = [itens[i] for i in idx]
        pular = set()
        for k, (velho, novo) in enumerate(zip(com_identidade(sub_l, c),
                                              com_identidade(sub_i, c))):
            if idx[k] in repetidas:
                pular.add(novo["id"])
                continue
            g = por_id.get(novo["id"])
            if g is None and velho["id"] != novo["id"]:
                antigo = por_id.get(velho["id"])
                # Só é a mesma linha se ainda não tem mês, ou se já tem ESTE
                # mês. Com outro mês é a parcela seguinte da mesma compra:
                # mesma data, mesmo valor, mesmo nome — e outra fatura.
                if antigo is not None and str(antigo.get("tipo") or "").strip() in ("", tipo):
                    g = antigo
            if g is None:
                continue
            pular.add(novo["id"])
            if str(g.get("tipo") or "").strip() != tipo:
                marcar[g["id"]] = tipo
        novos, repetidos, erro = gravar(sub_i, c, usuario, pular=pular)
        if erro:
            return novos_t + novos, repetidos_t + repetidos, 0, erro
        novos_t += novos
        repetidos_t += repetidos + len(pular)
    marcados, erro = marcar_tipo(marcar)
    return novos_t, repetidos_t, marcados, erro


def marcar_tipo(por_id):
    """Escreve `tipo` nestas linhas, numa ida só. (quantas, erro)."""
    if not por_id:
        return 0, ""
    try:
        aba = _aba()
        registros = aba.get_all_records()
        n = 0
        for r in registros:
            i = str(r.get("id", "")).strip()
            if i in por_id:
                r["tipo"] = por_id[i]
                n += 1
        if n:
            aba.update([COLUNAS] + [[r.get(c, "") for c in COLUNAS]
                                    for r in registros],
                       value_input_option="RAW")
    except Exception as e:
        return 0, str(e)[:200]
    carregar.clear()
    return n, ""


def justificar(por_id, usuario=""):
    """Escreve a justificativa destas linhas, numa ida só. (quantas, erro).

    Uma ida, e não um `atualizar` por linha: a linha da fila vale por todas
    as compras do mesmo nome, e vinte compras seriam quarenta chamadas ao
    Google — a cota é 60 por minuto. Não marca `fixada`: dizer o que é não
    é corrigir a finalidade.
    """
    por_id = {str(k).strip(): " ".join(str(v or "").split())[:300]
              for k, v in (por_id or {}).items() if str(k).strip()}
    if not por_id:
        return 0, ""
    try:
        aba = _aba()
        registros = aba.get_all_records()
        n = 0
        agora = datetime.now(FUSO).strftime("%Y-%m-%d %H:%M")
        for r in registros:
            i = str(r.get("id", "")).strip()
            if i in por_id and str(r.get("justificativa", "") or "") != por_id[i]:
                r["justificativa"] = por_id[i]
                r["atualizado_em"] = agora
                r["atualizado_por"] = str(usuario or "")[:60]
                n += 1
        if n:
            aba.update([COLUNAS] + [[r.get(c, "") for c in COLUNAS]
                                    for r in registros],
                       value_input_option="RAW")
    except Exception as e:
        return 0, str(e)[:200]
    carregar.clear()
    return n, ""


def nomes_a_completar(lancamentos, conta, gravados):
    """{id: favorecido} das linhas JÁ gravadas sem nome que o arquivo traz
    com nome. Pura.

    O PASSADO DO ITAÚ (dono, opção A, 25/12): as 812 linhas gravadas antes de
    23/12 ficaram sem o nome (`extrato_itau.ler` só o punha em razao_social).
    Reimportar não reescreve linha (`gravar`); isto COMPLETA o nome vazio, e
    nada mais. Pela identidade, que não usa o nome: é a mesma linha.
    """
    por_id = {str(g.get("id")): g for g in (gravados or []) if g.get("id")}
    fora = {}
    for l in com_identidade(lancamentos, conta):
        g = por_id.get(l["id"])
        nome = " ".join(str(l.get("favorecido") or "").split())[:120]
        if g is not None and nome and not str(g.get("favorecido") or "").strip():
            fora[l["id"]] = nome
    return fora


def do_grupo_a_marcar(lancamentos, conta, gravados):
    """{id} das linhas JÁ gravadas que o arquivo mostra como entrada de
    empresa do grupo (`extrato_itau.entrada_do_grupo`) e que ainda não têm a
    marca. Linha do lápis (fixada à mão) fica de fora: o dono manda. Pura."""
    por_id = {str(g.get("id")): g for g in (gravados or []) if g.get("id")}
    fora = set()
    for l in com_identidade(lancamentos, conta):
        g = por_id.get(l["id"])
        if (g is not None and str(l.get("observacao") or "") == OBS_CONTA_DO_GRUPO
                and not _eh_fixada(g) and not str(g.get("observacao") or "").strip()):
            fora.add(l["id"])
    return fora


def _completada(g, por_id, grupo):
    n = dict(g)
    i = str(g.get("id"))
    if i in (por_id or {}) and not str(g.get("favorecido") or "").strip():
        n["favorecido"] = por_id[i]
    if i in (grupo or ()):
        n["finalidade"], n["observacao"] = FINALIDADE_CONTA_DO_GRUPO, OBS_CONTA_DO_GRUPO
    return n


def finalidades_que_mudam(gravados, por_id, grupo=()):
    """[(linha, antes, depois)] das linhas cuja finalidade LIDA muda quando
    ganham o nome (e a marca do grupo). É o que a tela mostra ANTES do
    clique. Linha fixada à mão não muda (`aplicar_cadastro` a respeita)."""
    alvo = [g for g in (gravados or []) if str(g.get("id")) in set(por_id or {}) | set(grupo or ())]
    antes = aplicar_cadastro([dict(g) for g in alvo])
    depois = aplicar_cadastro([_completada(g, por_id, grupo) for g in alvo])
    return [(d, a["finalidade"], d["finalidade"]) for a, d in zip(antes, depois)
            if str(a.get("finalidade") or "") != str(d.get("finalidade") or "")]


def completar_favorecidos(por_id, usuario="", grupo=()):
    """Escreve o favorecido destas linhas, numa ida só. (quantas, erro).

    Não toca fixada nem justificativa, nem linha que já tem nome. A única
    finalidade que escreve é a da regra do grupo (`grupo`: ids que o arquivo
    mostra como entrada de empresa nossa no Itaú), com a marca que a trava."""
    por_id = {str(k).strip(): str(v or "").strip()[:120] for k, v in (por_id or {}).items()
              if str(k).strip() and str(v or "").strip()}
    grupo = {str(i).strip() for i in (grupo or ()) if str(i).strip()}
    if not por_id and not grupo:
        return 0, ""
    try:
        aba = _aba()
        registros = aba.get_all_records()
        n = 0
        agora = datetime.now(FUSO).strftime("%Y-%m-%d %H:%M")
        for r in registros:
            i = str(r.get("id", "")).strip()
            mudou = False
            if i in por_id and not str(r.get("favorecido", "") or "").strip():
                r["favorecido"] = por_id[i]
                mudou = True
            if (i in grupo and not _eh_fixada(r)
                    and not str(r.get("observacao", "") or "").strip()):
                r["finalidade"] = FINALIDADE_CONTA_DO_GRUPO
                r["observacao"] = OBS_CONTA_DO_GRUPO
                mudou = True
            if mudou:
                r["atualizado_em"] = agora
                r["atualizado_por"] = str(usuario or "")[:60]
                n += 1
        if n:
            aba.update([COLUNAS] + [[r.get(c, "") for c in COLUNAS]
                                    for r in registros],
                       value_input_option="RAW")
    except Exception as e:
        return 0, str(e)[:200]
    carregar.clear()
    return n, ""


def ids_das_compras(itens, sentido, gravados):
    """Os ids gravados destas compras da fila. Pura.

    A fila do arquivo não traz id (ele nasce no `gravar`, numa cópia). Casa
    pelo FATO: data, valor e o começo da descrição — a fatura grava a
    descrição com " · Parcela 7/10" no fim, e o item guarda 80 caracteres.
    Duas compras idênticas recebem as duas o mesmo texto: são a mesma coisa.
    """
    def _n(t):
        return " ".join(str(t or "").upper().split())
    entrada = sentido == "entrada"
    # Índice por (data, valor): o casamento roda no clique do Salvar, com a
    # aba inteira (milhares de linhas) — sem índice seria itens × linhas.
    por_fato = {}
    for g in (gravados or []):
        try:
            gv = float(g.get("valor") or 0)
        except (TypeError, ValueError):
            continue
        if g.get("id") and (gv > 0) == entrada:
            por_fato.setdefault((_txt_data(g.get("data")), round(abs(gv), 2)), []).append(g)
    fora = []
    for it in (itens or []):
        if not isinstance(it, dict):
            continue
        ds = _n(it.get("descricao"))
        if not ds:
            continue
        chave = (_txt_data(it.get("data")), round(abs(float(it.get("valor") or 0)), 2))
        for g in por_fato.get(chave, []):
            if _n(g.get("descricao")).startswith(ds) and g["id"] not in fora:
                fora.append(g["id"])
    return fora


def explicar_mes(ano, mes, todas=None):
    """De onde vem o realizado do mês. Um dicionário que a tela só desenha.

    Nasceu de "como setembro deu só R$ 46 mil, se subi todos os extratos?".
    A tela mostrava o número e não dizia de onde ele vinha. Aqui sai:

      por_conta     linhas, saídas, entradas, primeira e última data de cada
                    conta no mês — conta faltando ou período cortado aparece;
      consome       {finalidade: total} que entra na meta (soma = realizado);
      fora          {finalidade: (total, n)} das saídas que NÃO entram, e o
                    porquê está na regra de `favorecidos.consome_meta`;
      por_dia       saídas que contam, dia a dia;
      data_invalida linhas do arquivo INTEIRO com data fora do formato
                    AAAA-MM-DD: elas nunca caem em mês nenhum, em silêncio.
    """
    import re as _re
    import favorecidos as _fv
    base = carregar() if todas is None else todas
    alvo = f"{int(ano):04d}-{int(mes):02d}"
    linhas = aplicar_cadastro([l for l in base if mes_de(l) == alvo])
    por_conta, fora, por_dia = {}, {}, {}
    for l in linhas:
        v = float(l.get("valor") or 0)
        d = str(l.get("data", ""))[:10]
        c = por_conta.setdefault(str(l.get("conta") or "(sem conta)"),
                                 {"linhas": 0, "saidas": 0.0, "entradas": 0.0,
                                  "de": d, "ate": d})
        c["linhas"] += 1
        c["de"], c["ate"] = min(c["de"], d), max(c["ate"], d)
        if v < 0:
            c["saidas"] += -v
            fin = (l.get("finalidade") or "").strip().upper() or "SEM CLASSIFICAÇÃO"
            if _eh_pagamento_de_fatura(l, fin, v):
                continue                       # vai em "cartao", abaixo
            if _fv.consome_meta(fin):
                por_dia[d] = por_dia.get(d, 0.0) + (-v)
            else:
                t, n = fora.get(fin, (0.0, 0))
                fora[fin] = (t + (-v), n + 1)
        else:
            c["entradas"] += v
    consome = resumo_por_finalidade(linhas)
    iso = _re.compile(r"^\d{4}-\d{2}-\d{2}$")
    invalidas = [l for l in base if not iso.match(str(l.get("data", ""))[:10])]
    return {
        "linhas": len(linhas),
        "realizado": round(sum(consome.values()), 2),
        "por_conta": {k: {**v, "saidas": round(v["saidas"], 2),
                          "entradas": round(v["entradas"], 2)}
                      for k, v in sorted(por_conta.items())},
        "consome": {k: round(v, 2) for k, v in consome.items()},
        "fora": {k: (round(t, 2), n) for k, (t, n) in
                 sorted(fora.items(), key=lambda kv: -kv[1][0])},
        "por_dia": {k: round(v, 2) for k, v in sorted(por_dia.items())},
        # O cartão em três números: o que o extrato pagou, o que as faturas
        # lançadas detalham, e o que entra na meta como FATURA DO CARTÃO
        # (o pago que as compras não explicam).
        "cartao": {"pago": cartao_pago(linhas),
                   "detalhado": cartao_detalhado(linhas),
                   "sem_detalhe": round(consome.get(FATURA, 0.0), 2)},
        "data_invalida": len(invalidas),
        "exemplos_invalidos": [
            {"conta": l.get("conta", ""), "data": l.get("data", ""),
             "descricao": str(l.get("descricao", ""))[:60],
             "valor": l.get("valor")} for l in invalidas[:10]],
    }


# ── Conferência ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # A PLANILHA NÃO RESPONDE AQUI (`duplo_planilha`). Este auto-teste
    # chegava à planilha de verdade por um leitor que ninguém trocou, e
    # leitor que engole a falha devolve vazio: sem as chaves ele media uma
    # coisa, com elas outra. Fechando o gargalo, cada leitor aplica o
    # fallback que ELE documenta, e o veredito é do código.
    import duplo_planilha as _dup_t
    _dup_t.instalar()
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    L1 = {"data": date(2026, 8, 3), "descricao": "Pix enviado APEXIMP",
          "valor": -1303.0, "favorecido": "APEXIMP"}
    ok("o mesmo fato da a mesma identidade",
       identidade(L1, "inter") == identidade(dict(L1), "inter"))
    ok("data como texto ou como date dao a mesma identidade",
       identidade(L1, "inter")
       == identidade({**L1, "data": "2026-08-03"}, "inter"))
    ok("espaco a mais na descricao nao cria lancamento novo",
       identidade(L1, "inter")
       == identidade({**L1, "descricao": "Pix  enviado   APEXIMP"}, "inter"))
    ok("conta diferente e lancamento diferente",
       identidade(L1, "inter") != identidade(L1, "itau"))
    ok("centavo diferente e lancamento diferente",
       identidade(L1, "inter") != identidade({**L1, "valor": -1303.01}, "inter"))

    # Duas linhas identicas no mesmo dia existem: dois Pix de R$ 10 para o
    # mesmo nome. A segunda nao pode ser tomada pela primeira e descartada.
    IGUAIS = [L1, dict(L1), {**L1, "valor": -10.0}]
    _ci = com_identidade(IGUAIS, "inter")
    ok("linhas identicas recebem ids diferentes",
       len({x["id"] for x in _ci}) == 3)

    class _AbaFalsa:
        def __init__(self):
            self.linhas = [COLUNAS]

        def get_all_records(self):
            # Como o gspread: linha toda vazia não vira registro.
            return [dict(zip(self.linhas[0], l)) for l in self.linhas[1:]
                    if any(str(c).strip() for c in l)]

        def clear(self):
            self.linhas = []

        def update(self, values, range_name=None, **kw):
            assert isinstance(values, list), "values vem PRIMEIRO no gspread 6"
            if range_name and range_name.startswith("A") and ":" in range_name:
                i = int(range_name.split(":")[0][1:]) - 1
                self.linhas[i] = [str(c) for c in values[0]]
            elif range_name == "A1":
                # Escreve POR CIMA a partir da 1ª linha; o que está abaixo fica.
                novas = [[str(c) for c in v] for v in values]
                self.linhas = novas + self.linhas[len(novas):]
            else:
                self.linhas = [[str(c) for c in v] for v in values]

        def batch_clear(self, faixas):
            for f in faixas:
                ini, fim = f.split(":")
                a_, b_ = int("".join(ch for ch in ini if ch.isdigit())), int("".join(ch for ch in fim if ch.isdigit()))
                for i in range(a_ - 1, min(b_, len(self.linhas))):
                    self.linhas[i] = [""] * len(COLUNAS)

        def append_row(self, linha, **kw):
            self.linhas.append([str(c) for c in linha])

        def append_rows(self, linhas, **kw):
            for l in linhas:
                self.append_row(l)

    _aba_falsa = _AbaFalsa()
    globals()["_aba"] = lambda: _aba_falsa

    carregar.clear()
    _n, _r, _e = gravar(IGUAIS, "inter", "leo")
    ok("gravou as tres", (_n, _r, _e) == (3, 0, ""))
    # O caso que este modulo existe para impedir.
    carregar.clear()
    _n2, _r2, _e2 = gravar(IGUAIS, "inter", "leo")
    ok("subir o MESMO extrato de novo nao dobra o mes",
       _n2 == 0 and _r2 == 3)

    carregar.clear()
    _id = carregar()[0]["id"]
    _ok_u, _ = atualizar(_id, {"finalidade": "MERCADORIA"}, "leo")
    carregar.clear()
    ok("o lapis altera a finalidade de uma linha so",
       _ok_u and carregar()[0]["finalidade"] == "MERCADORIA"
       and carregar()[1]["finalidade"] == "")
    ok("e marca a linha como excecao, para o cadastro nao desfazer",
       carregar()[0]["fixada"] == "sim")

    # O cadastro vale para o passado: responder um nome novo arruma o que ja
    # estava gravado, sem apagar e subir de novo.
    _CAD_FAKE = {("APEXIMP", "saida"): {"finalidade": "MERCADORIA",
                                        "favorecido": "APEXIMP"}}
    import favorecidos as _fv_t
    _guardado = _fv_t.carregar
    _fv_t.carregar = lambda: _CAD_FAKE
    _linhas = [{"favorecido": "APEXIMP", "valor": -100.0, "finalidade": "",
                "fixada": ""},
               {"favorecido": "APEXIMP", "valor": -50.0, "finalidade": "OUTROS",
                "fixada": "sim"}]
    _depois = aplicar_cadastro(_linhas)
    ok("linha sem finalidade recebe a do cadastro",
       _depois[0]["finalidade"] == "MERCADORIA")
    ok("linha fixada no lapis NAO e desfeita pelo cadastro",
       _depois[1]["finalidade"] == "OUTROS")
    # As partes da quebra do ML gravadas ANTES da trava sairam sem `fixada`.
    # A observacao que a tela grava nelas tambem trava.
    _legado = aplicar_cadastro([{"favorecido": "APEXIMP", "valor": -9.0,
                                 "finalidade": "ADS", "fixada": "",
                                 "observacao": OBS_QUEBRA_ML}])
    ok("parte antiga da quebra do ML NAO volta para a finalidade do cadastro",
       _legado[0]["finalidade"] == "ADS")
    _fv_t.carregar = _guardado
    ok("id inexistente nao altera nada",
       atualizar("nao-existe", {"finalidade": "X"})[0] is False)

    # Subir de novo NAO pode desfazer a correcao feita a mao.
    carregar.clear()
    gravar(IGUAIS, "inter", "leo")
    carregar.clear()
    ok("reenviar o extrato preserva a finalidade corrigida",
       carregar()[0]["finalidade"] == "MERCADORIA")

    carregar.clear()
    _qtd, _msg = apagar([_id])
    carregar.clear()
    ok("apagar tira so a linha pedida",
       _qtd == 1 and len(carregar()) == 2
       and _id not in {l["id"] for l in carregar()})
    ok("apagar nada nao derruba", apagar([])[0] == 0)

    carregar.clear()
    _mes = do_mes(2026, 8)
    ok("o mes filtra pela data", len(_mes) == 2)
    ok("outro mes vem vazio", do_mes(2026, 7) == [])

    _res = resumo_por_finalidade([
        {"valor": -100.0, "finalidade": "MERCADORIA"},
        {"valor": -50.0, "finalidade": "MERCADORIA"},
        {"valor": -170000.0, "finalidade": "TRANSFERENCIA ENTRE CONTAS"},
        {"valor": 2000.0, "finalidade": "SHOPEE"},
        {"valor": -30.0, "finalidade": ""},
    ])
    ok("o resumo soma a finalidade", _res.get("MERCADORIA") == 150.0)
    ok("transferencia entre contas nao entra na meta",
       "TRANSFERENCIA ENTRE CONTAS" not in _res)
    ok("entrada nao entra na meta de gastos", "SHOPEE" not in _res)
    ok("sem classificacao aparece, e nao desaparece",
       _res.get("SEM CLASSIFICAÇÃO") == 30.0)

    # DE ONDE VEM O REALIZADO: o que a tela explica tem de FECHAR com o que a
    # meta conta (`meta_gastos.realizado_dos_lancamentos`), e a linha com data
    # em outro formato tem de aparecer — ela não cai em mês nenhum.
    import favorecidos as _fv_x
    _g_fv = _fv_x.carregar
    _fv_x.carregar = lambda: {}
    try:
        _base_x = [
            {"id": "a", "conta": "itau", "data": "2026-09-30", "valor": -20000.0,
             "finalidade": "FOLHA", "fixada": "", "descricao": "SISPAG"},
            {"id": "b", "conta": "inter", "data": "2026-09-10", "valor": -5000.0,
             "finalidade": "MERCADORIA", "fixada": "", "descricao": "PIX"},
            {"id": "c", "conta": "itau", "data": "2026-09-29", "valor": -30000.0,
             "finalidade": "TRANSFERENCIA ENTRE CONTAS", "fixada": "",
             "descricao": "TED MESMA TITULARIDADE"},
            {"id": "d", "conta": "itau", "data": "2026-09-05", "valor": 900.0,
             "finalidade": "MERCADO LIVRE", "fixada": "", "descricao": "REPASSE"},
            {"id": "e", "conta": "cartao", "data": "30/09/2026", "valor": -700.0,
             "finalidade": "ADS", "fixada": "", "descricao": "FATURA"},
        ]
        _x = explicar_mes(2026, 9, _base_x)
        import meta_gastos as _mg_x
        ok("o realizado explicado fecha com o da meta de gastos",
           _x["realizado"] == _mg_x.realizado_dos_lancamentos(
               2026, 9, do_mes(2026, 9, _base_x)) == 25000.0)
        ok("a transferência entre contas aparece em 'fora', com o valor",
           _x["fora"].get("TRANSFERENCIA ENTRE CONTAS") == (30000.0, 1))
        ok("cada conta diz quantas linhas e de que dia a que dia",
           _x["por_conta"]["itau"]["linhas"] == 3
           and _x["por_conta"]["itau"]["de"] == "2026-09-05"
           and _x["por_conta"]["itau"]["ate"] == "2026-09-30")
        ok("o dia 30 mostra a folha", _x["por_dia"].get("2026-09-30") == 20000.0)
        ok("a linha com data 30/09/2026 é denunciada, e não some calada",
           _x["data_invalida"] == 1
           and _x["exemplos_invalidos"][0]["data"] == "30/09/2026")
    finally:
        _fv_x.carregar = _g_fv

    # ── O CARTÃO CONTA UMA VEZ, NO MÊS DO CAIXA ─────────────────────────────
    ok("a compra do cartao pesa no mes da fatura, nao no da compra",
       mes_de({"data": "2026-03-17", "tipo": "fatura 2026-10"}) == "2026-10")
    ok("linha do extrato continua pelo dia",
       mes_de({"data": "2026-09-30", "tipo": "pix"}) == "2026-09")
    _base_c = [
        {"data": "2026-03-17", "tipo": "fatura 2026-10", "valor": -100.0,
         "finalidade": "MERCADORIA", "descricao": "ML · Parcela 7/10"},
        {"data": "2026-10-01", "tipo": "", "valor": -500.0,
         "finalidade": "FATURA DO CARTÃO", "descricao": "DEB AUT FATURA"},
    ]
    ok("do_mes pega a parcela de marco em outubro",
       len(do_mes(2026, 10, _base_c)) == 2 and do_mes(2026, 3, _base_c) == [])
    _r_c = resumo_por_finalidade(_base_c)
    # O defeito que esta regra existe para impedir: pagamento (500) + compra
    # (100) davam 600. O mês gastou 500: 100 de mercadoria e 400 sem detalhe.
    ok("pagamento da fatura nao soma por cima das compras lancadas",
       round(sum(_r_c.values()), 2) == 500.0
       and _r_c.get("MERCADORIA") == 100.0
       and _r_c.get("FATURA DO CARTÃO") == 400.0)
    ok("cartao_detalhado soma so as compras de fatura que consomem a meta",
       cartao_detalhado(_base_c + [
           {"tipo": "fatura 2026-10", "valor": -9.0,
            "finalidade": "TRANSFERENCIA ENTRE CONTAS"},
           {"tipo": "fatura 2026-10", "valor": 50.0, "finalidade": "ADS"}])
       == 100.0)
    ok("eh_do_cartao reconhece pelo mes marcado ou pela conta do cartao",
       eh_do_cartao({"tipo": "fatura 2026-10"})
       and eh_do_cartao({"conta": CONTA_CARTAO + "a.pdf"})
       and not eh_do_cartao({"conta": "inter", "tipo": "pix"}))
    ok("cartao_pago soma so o pagamento do extrato, nao a linha da fatura",
       cartao_pago(_base_c + [{"conta": CONTA_CARTAO + "f.csv", "valor": -3.0,
                               "finalidade": "FATURA DO CARTÃO"}]) == 500.0)
    ok("fatura gravada antes do mes do caixa tambem abate o pagamento",
       cartao_detalhado([{"conta": "cartão · set.csv", "tipo": "",
                          "valor": -40.0, "finalidade": "ADS"}]) == 40.0)
    ok("fatura paga e nao anexada conta inteira",
       resumo_por_finalidade(_base_c[1:]) == {"FATURA DO CARTÃO": 500.0})
    ok("compras alem do pago contam todas, sem negativo",
       resumo_por_finalidade([{**_base_c[0], "valor": -700.0}, _base_c[1]])
       == {"MERCADORIA": 700.0})
    _x_c = explicar_mes(2026, 10, [dict(l, id=str(i), conta="c", fixada="")
                                   for i, l in enumerate(_base_c)])
    ok("a explicacao do mes fecha com a meta e diz o cartao",
       _x_c["realizado"] == 500.0
       and _x_c["cartao"] == {"pago": 500.0, "detalhado": 100.0,
                              "sem_detalhe": 400.0})

    _prep = preparar_fatura([{"data": "2026-03-17", "descricao": "ML",
                              "valor": -73.99, "parcela_n": 7,
                              "parcela_de": 10}], "2026-10")
    _prep8 = preparar_fatura([{"data": "2026-03-17", "descricao": "ML",
                               "valor": -73.99, "parcela_n": 8,
                               "parcela_de": 10}], "2026-11")
    ok("a parcela vai no nome e separa a 7/10 da 8/10",
       _prep[0]["descricao"] == "ML · Parcela 7/10"
       and _prep[0]["favorecido"] == "ML"
       and identidade(_prep[0], "c") != identidade(_prep8[0], "c"))

    # A fatura gravada ANTES desta regra: sem `tipo` e sem a parcela no nome.
    # Anexar de novo marca o mês nela, e não duplica.
    _aba_falsa.linhas = [COLUNAS]
    carregar.clear()
    _fat = [{"data": "2026-03-17", "descricao": "ML", "valor": -73.99,
             "parcela_n": 7, "parcela_de": 10, "finalidade": "MERCADORIA"},
            {"data": "2026-09-16", "descricao": "ZUL", "valor": -6.95,
             "parcela_n": 0, "parcela_de": 0, "finalidade": "ESTACIONAMENTO"}]
    gravar(_fat, "cartão · f.csv", "leo")          # o jeito antigo
    carregar.clear()
    _gn, _gr, _gm, _ge = gravar_fatura(_fat, "cartão · f.csv", "2026-10", "leo")
    carregar.clear()
    _todas = carregar()
    ok("fatura antiga anexada de novo nao duplica, e ganha o mes",
       (_gn, _gr, _gm, _ge) == (0, 2, 2, "") and len(_todas) == 2
       and all(mes_de(l) == "2026-10" for l in _todas))
    carregar.clear()
    _gn2, _gr2, _gm2, _ = gravar_fatura(_fat, "cartão · f.csv", "2026-10", "leo")
    ok("anexar outra vez nao escreve nada", (_gn2, _gm2) == (0, 0)
       and len(carregar()) == 2)
    carregar.clear()
    _p8 = [dict(_fat[0], parcela_n=8)]
    _gn3, _, _, _ = gravar_fatura(_p8, "cartão · f.csv", "2026-11", "leo")
    carregar.clear()
    ok("a parcela seguinte, com o mesmo arquivo, entra no mes dela",
       _gn3 == 1 and len(carregar()) == 3
       and len(do_mes(2026, 11, carregar())) == 1)

    # 09/11: a regra do nome também vale para o que já está gravado — a
    # mesma ordem de `favorecidos.classificar`. Só o cadastro é trocado.
    import favorecidos as _fv_r
    _g_car = _fv_r.carregar
    _fv_r.carregar = lambda: {("X", None): {"finalidade": "OUTROS"}}
    try:
        _ap = aplicar_cadastro([
            {"favorecido": "SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA", "valor": 35.99,
             "finalidade": ""},
            {"favorecido": "SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA", "valor": 10.0,
             "finalidade": "REEMBOLSO"}])
    finally:
        _fv_r.carregar = _g_car
    _ok = _ap[0]["finalidade"] == "SHEIN" and _ap[1]["finalidade"] == "REEMBOLSO"
    falhas += not _ok
    print(("ok    " if _ok else "FALHA ")
          + "aplicar_cadastro: gravado sem finalidade ganha a regra do nome; a gravada fica")
    # ══ A FATURA ANEXADA DE NOVO (dono, 18/11) ═══════════════════════════
    # Pela CADEIA: o texto passa pelo leitor de PDF de verdade (que agora diz
    # o cartão de cada linha) e por `gravar_fatura`, com a aba falsa.
    import fatura_pdf as _fpdf_t
    _txt_6777 = ("LEONARDO M BESERRA - FINAL 6777\n"
                 "21/09   ANTHROPIC                 R$ 54,53\n"
                 "21/09   ANTHROPIC                 R$ 54,53\n"
                 "23/10   IOF COMPRA INTERNACIONA   R$ 3,73\n")
    _txt_1705 = "LEONARDO M BESERRA - FINAL 1705\n23/10   IOF COMPRA INTERNACIONA   R$ 3,73\n"
    _l6777, _ = _fpdf_t.lancamentos_do_texto(_txt_6777, 2026)
    _l1705, _ = _fpdf_t.lancamentos_do_texto(_txt_1705, 2026)
    _aba_falsa.linhas = [COLUNAS]
    carregar.clear()
    _r1 = gravar_fatura(_l6777, "cartão · FaturacartaoBusiness_181120261712.pdf", "2026-11", "leo")
    _r2 = gravar_fatura(_l6777, "cartão · FaturacartaoBusiness_181120261806.pdf", "2026-11", "leo")
    _r3 = gravar_fatura(_l1705, "cartão · FaturacartaoBusiness_181120261713.pdf", "2026-11", "leo")
    _grav = carregar_ou_erro()
    ok("fatura: o leitor diz o cartão de cada linha",
       [x["cartao"] for x in _l6777] == ["6777"] * 3 and _l1705[0]["cartao"] == "1705")
    ok("fatura anexada de novo com OUTRO nome de arquivo não grava nada (as duas iguais seguem duas)",
       _r1[0] == 3 and _r2[0] == 0 and _r2[1] == 3
       and sum(1 for g in _grav if "ANTHROPIC" in g["descricao"]) == 2)
    ok("o mesmo IOF no mesmo dia em OUTRO cartão é outra compra, e entra",
       _r3[0] == 1 and sum(1 for g in _grav if "IOF" in g["descricao"]) == 2
       and {g["conta"] for g in _grav} == {"cartão · final 6777", "cartão · final 1705"})
    # FATURA SEM NÚMERO DE CARTÃO (a do Inter, em CSV) e linha ANTIGA gravada
    # pelo nome do arquivo: aqui só o conteúdo reconhece. Era exatamente o
    # caso das 12 recargas gravadas três vezes.
    _sem_cartao = [{**x, "cartao": ""} for x in _l6777]
    _aba_falsa.linhas = [COLUNAS]
    carregar.clear()
    _s1 = gravar_fatura(_sem_cartao, "cartão · Fatura_1712.pdf", "2026-11", "leo")
    _s2 = gravar_fatura(_sem_cartao, "cartão · Fatura_1806.pdf", "2026-11", "leo")
    _s3 = gravar_fatura(_l6777, "cartão · Fatura_1900.pdf", "2026-11", "leo")
    ok("sem cartão na fatura (ou gravada pelo nome antigo): anexar de novo, com outro nome, não grava",
       _s1[0] == 3 and _s2[0] == 0 and _s3[0] == 0 and len(carregar_ou_erro()) == 3)
    _aba_falsa.linhas = [COLUNAS]
    carregar.clear()
    gravar_fatura(_l6777, "cartão · FaturacartaoBusiness_181120261712.pdf", "2026-11", "leo")
    gravar_fatura(_l1705, "cartão · FaturacartaoBusiness_181120261713.pdf", "2026-11", "leo")
    # Linha antiga (conta = nome do arquivo, sem cartão) casa com a nova.
    ok("ja_gravados_na_fatura: linha antiga sem cartão casa; cartão diferente não; contagem por cópia",
       ja_gravados_na_fatura(
           [{"tipo": "fatura 2026-11", "data": "2026-09-21", "valor": -54.53,
             "descricao": "ANTHROPIC", "conta": "cartão · final 6777"}] * 2,
           [{"tipo": "fatura 2026-11", "data": "2026-09-21", "valor": -54.53,
             "descricao": "ANTHROPIC", "conta": "cartão · velho.pdf"}]) == {0}
       and ja_gravados_na_fatura(
           [{"tipo": "fatura 2026-11", "data": "2026-09-21", "valor": -54.53,
             "descricao": "ANTHROPIC", "conta": "cartão · final 1705"}],
           [{"tipo": "fatura 2026-11", "data": "2026-09-21", "valor": -54.53,
             "descricao": "ANTHROPIC", "conta": "cartão · final 6777"}]) == set())
    # A planilha que não responde NÃO é «nada gravado»: antes, `carregar()`
    # devolvia [] na falha e a fatura inteira entrava de novo.
    class _AbaQuebrada:
        def get_all_records(self):
            raise RuntimeError("APIError 503")
    _guard_aba = globals()["_aba"]
    globals()["_aba"] = lambda: _AbaQuebrada()
    try:
        _rq = gravar_fatura(_l6777, "cartão · outro.pdf", "2026-11", "leo")
    finally:
        globals()["_aba"] = _guard_aba
    ok("planilha sem resposta: a fatura NÃO é gravada de novo, e a tela recebe o erro",
       _rq[0] == 0 and "503" in _rq[3] and len(carregar_ou_erro()) == 4)

    # ══ OS REPETIDOS JÁ GRAVADOS: a lista para o dono apagar ═══════════════
    def _lf(i, conta, desc="ANTHROPIC", valor=-54.0, data=None, **kw):
        return {"id": f"{conta[-5:]}-{i}", "conta": conta, "tipo": "fatura 2026-11",
                "data": data or f"2026-10-{i + 1:02d}", "descricao": desc, "valor": valor,
                "fixada": "", "observacao": "", "atualizado_em": "2026-11-0" + str(1 + len(conta) % 9), **kw}
    _A = [_lf(i, "cartão · a.pdf") for i in range(12)]
    _B = [_lf(i, "cartão · b.pdf") for i in range(12)]
    _B[0]["fixada"] = "sim"
    _C = [_lf(i, "cartão · c.pdf") for i in range(9)]
    # Outro cartão: um IOF igual por coincidência, e o resto diferente.
    _D = [_lf(0, "cartão · d.pdf", desc="IOF", valor=-1.07, data="2026-10-05"),
          _lf(1, "cartão · d.pdf", desc="LOJA X"), _lf(2, "cartão · d.pdf", desc="LOJA Y"),
          _lf(3, "cartão · d.pdf", desc="LOJA Z")]
    _A.append(_lf(20, "cartão · a.pdf", desc="IOF", valor=-1.07, data="2026-10-05"))
    _rep = repetidos_de_fatura(_A + _B + _C + _D)
    ok("repetidos: 12 + 12 + 9 da mesma fatura → 21 a mais; o IOF igual de outro cartão fica",
       len(_rep) == 21 and all(r["descricao"] == "ANTHROPIC" for r in _rep))
    ok("repetidos: a cópia mexida à mão (fixada) é a que FICA",
       "b.pdf-0" not in {r["id"] for r in _rep})
    ok("repetidos: sem repetição, lista vazia", repetidos_de_fatura(_A + _D) == [])

    # ══ APAGAR NUNCA DEIXA A ABA VAZIA ═══════════════════════════════════
    class _AbaFalhaNoUpdate(_AbaFalsa):
        def update(self, values, range_name=None, **kw):
            raise RuntimeError("quota")
    _af = _AbaFalhaNoUpdate()
    _af.linhas = [COLUNAS] + [[f"x{i}"] + [""] * (len(COLUNAS) - 1) for i in range(3)]
    globals()["_aba"] = lambda: _af
    try:
        _n_ap, _m_ap = apagar(["x1"])
    finally:
        globals()["_aba"] = _guard_aba
    ok("apagar: se a escrita falha, NADA some (antes a aba era limpa primeiro)",
       _n_ap == 0 and len(_af.get_all_records()) == 3)
    _aba_falsa.linhas = [COLUNAS] + [[f"y{i}"] + [""] * (len(COLUNAS) - 1) for i in range(4)]
    carregar.clear()
    _n_ap2, _ = apagar(["y1", "y3"])
    ok("apagar: tira só as pedidas e não deixa linha velha embaixo",
       _n_ap2 == 2 and [r["id"] for r in _aba_falsa.get_all_records()] == ["y0", "y2"])

    # ══ JUSTIFICATIVA (dono, 21/12) ══════════════════════════════════════
    # Pela CADEIA: gravar → carregar → falta_justificar, na aba falsa com o
    # cabeçalho de 13 colunas. Datas e finalidades como o extrato grava.
    ok("justificativa: é a 13ª coluna, no FIM, e não a observacao",
       COLUNAS[-1] == "justificativa" and len(COLUNAS) == 13
       and COLUNAS.index("observacao") == 9)
    _aba_falsa.linhas = [COLUNAS]
    carregar.clear()
    _JB = {"descricao": "PIX ENVIADO FORNECEDOR", "favorecido": "FORNECEDOR"}
    gravar([{**_JB, "data": "2026-12-22", "valor": -350.0, "finalidade": "CONSUMO INTERNO"},
            {**_JB, "data": "2026-12-21", "valor": -350.0, "finalidade": "CONSUMO INTERNO"},
            {**_JB, "data": "2026-12-23", "valor": -350.0, "finalidade": "MERCADORIA"},
            {**_JB, "data": "2026-12-23", "valor": -40.0, "finalidade": "CHEQUES"},
            {**_JB, "data": "2026-12-23", "valor": -150.0, "finalidade": "SERVIÇO"},
            {**_JB, "data": "2026-12-23", "valor": 900.0, "finalidade": "MERCADO LIVRE"},
            {**_JB, "data": "2026-12-23", "valor": -500.0,
             "finalidade": "TRANSFERÊNCIA ENTRE CONTAS"},
            {**_JB, "data": "2026-12-23", "valor": -80.0, "finalidade": "SERVIÇO"},
            {**_JB, "data": "2026-12-23", "valor": -12.0, "finalidade": "TARIFA BANCÁRIA"},
            {**_JB, "data": "2026-12-23", "valor": -40.0, "finalidade": "OUTROS",
             "justificativa": "Almoço com fornecedor"}], "inter", "leo")
    carregar.clear()
    _jl = carregar()
    _jf = falta_justificar(_jl)
    ok("justificativa: gravar escreve e carregar lê a 13ª coluna",
       any(l["justificativa"] == "Almoço com fornecedor" for l in _jl))
    # 25/12: só onde pesa na DRE — cheque sempre; o resto a partir de R$ 100.
    ok("justificativa: exige o consumo de 22/12, o cheque de R$ 40 e o serviço de "
       "R$ 150; não a de 21/12, a mercadoria, o serviço de R$ 80, a entrada, a "
       "transferência, a tarifa nem a já justificada",
       sorted((l["finalidade"], l["valor"]) for l in _jf)
       == [("CHEQUES", -40.0), ("CONSUMO INTERNO", -350.0), ("SERVIÇO", -150.0)])
    _alvo_j = next(l for l in _jf if l["finalidade"] == "CONSUMO INTERNO")
    _ok_j, _ = atualizar(_alvo_j["id"], {"justificativa": "Canecas para o kit"}, "leo")
    carregar.clear()
    _depois = next(l for l in carregar() if l["id"] == _alvo_j["id"])
    ok("justificativa: o lápis grava e a linha sai do alerta",
       _ok_j and _depois["justificativa"] == "Canecas para o kit"
       and _alvo_j["id"] not in {l["id"] for l in falta_justificar(carregar())})
    ok("justificativa: escrever o que é NÃO trava a finalidade (fixada)",
       _depois["fixada"] == "")
    ok("justificativa: só espaço não conta como justificada",
       len(falta_justificar([{**_alvo_j, "justificativa": "   "}])) == 1)
    # Cartão: a data é a da COMPRA; o corte é a fatura que pesa no caixa.
    _cc = {"conta": CONTA_CARTAO + "final 6777", "valor": -199.9,
           "finalidade": "OUTROS", "data": "2026-10-05"}
    ok("justificativa: compra no cartão da fatura 2027-01 exige, mesmo com data velha",
       exige_justificativa({**_cc, "tipo": TIPO_FATURA + "2027-01"}))
    ok("justificativa: a fatura 2026-12 (já lida) fica como está",
       not exige_justificativa({**_cc, "tipo": TIPO_FATURA + "2026-12"}))
    ok("justificativa: o pagamento da fatura e a folha são isentos",
       not exige_justificativa({**_cc, "tipo": "", "conta": "inter", "data": "2026-12-28",
                                "finalidade": "FATURA DO CARTÃO"})
       and not exige_justificativa({**_cc, "tipo": "", "conta": "inter",
                                    "data": "2026-12-28", "finalidade": "Folha"}))

    # A FILA (o arquivo, sem id) casa pelo fato. Pela cadeia: a fatura é
    # gravada por `gravar_fatura` (que põe " · Parcela 2/3" na descrição) e
    # o item é o que `_enriquecer` guarda — 80 caracteres, valor positivo.
    _aba_falsa.linhas = [COLUNAS]
    carregar.clear()
    _compra = {"data": "2026-12-26", "descricao": "MERCADOLIVRE*KALUNGA  PAPEL",
               "valor": -120.5, "parcela_n": 2, "parcela_de": 3}
    gravar_fatura([_compra, {**_compra, "descricao": "OUTRA LOJA", "parcela_n": None}],
                  "cartão · final 6777", "2027-01", "leo")
    gravar([{"data": "2026-12-26", "descricao": "MERCADOLIVRE*KALUNGA  PAPEL",
             "valor": 120.5}], "inter", "leo")          # ENTRADA de mesmo fato
    carregar.clear()
    _gr = carregar()
    _item_fila = {"data": "2026-12-26", "descricao": str(_compra["descricao"])[:80],
                  "valor": abs(_compra["valor"]), "conta": "cartão · final 6777"}
    _ids_c = ids_das_compras([_item_fila], "saida", _gr)
    ok("justificativa: a compra da fila acha a linha gravada (com a parcela no nome), "
       "e não a outra loja nem a entrada de mesmo valor",
       len(_ids_c) == 1 and "Parcela 2/3" in next(g["descricao"] for g in _gr if g["id"] == _ids_c[0]))
    _nj, _ej = justificar({_ids_c[0]: "  Papel A4   do escritório "}, "leo")
    carregar.clear()
    _gj = {g["id"]: g for g in carregar()}
    ok("justificativa: em lote, uma ida; texto limpo; não trava a finalidade",
       (_nj, _ej) == (1, "") and _gj[_ids_c[0]]["justificativa"] == "Papel A4 do escritório"
       and _gj[_ids_c[0]]["fixada"] == ""
       and sum(1 for g in _gj.values() if g["justificativa"]) == 1)
    ok("justificativa: o mesmo texto de novo não conta como mudança",
       justificar({_ids_c[0]: "Papel A4 do escritório"}, "leo") == (0, ""))

    ok("justificativa: R$ 99,99 de OUTROS não pede; R$ 100 pede; sem finalidade e "
       "retirada pedem a partir de R$ 100; PRONAMP, ADS e FLEX não pedem",
       not exige_justificativa({**_cc, "tipo": TIPO_FATURA + "2027-01", "valor": -99.99})
       and exige_justificativa({**_cc, "tipo": TIPO_FATURA + "2027-01", "valor": -100.0})
       and exige_justificativa({**_cc, "tipo": TIPO_FATURA + "2027-01", "finalidade": ""})
       and exige_justificativa({**_cc, "tipo": TIPO_FATURA + "2027-01", "finalidade": "RETIRADA DE SÓCIOS"})
       and not any(exige_justificativa({**_cc, "tipo": TIPO_FATURA + "2027-01", "finalidade": f,
                                        "valor": -5000.0})
                   for f in ("EMPRESTIMO PRONAMP", "ADS", "FLEX", "IMPOSTO", "EMBALAGEM",
                             "JUROS E IOF", "REEMBOLSO")))

    # ══ O PASSADO DO ITAÚ: COMPLETAR O NOME (opção A, 25/12) ═════════════
    # Como as linhas foram gravadas ANTES de 23/12: sem favorecido. A
    # reimportação traz o mesmo fato com o nome (`extrato_itau.ler` de hoje).
    _aba_falsa.linhas = [COLUNAS]
    carregar.clear()
    _velhas = [{"data": "2026-12-21", "descricao": "PAGAMENTOS", "valor": -9423.91},
               {"data": "2026-12-18", "descricao": "BOLETO PAGO", "valor": -1408.44},
               {"data": "2026-12-18", "descricao": "PAGAMENTOS", "valor": -356.62}]
    gravar(_velhas, "itau-0099659-5", "leo")
    carregar.clear()
    _g0 = carregar()
    _id_fix = next(g["id"] for g in _g0 if g["valor"] == -356.62)
    atualizar(_id_fix, {"finalidade": "IMPOSTO"}, "leo")              # lápis: fixada
    carregar.clear()
    _g0 = carregar()
    _novas = [dict(_velhas[0], favorecido="DAS-SIMPLES NACIONAL-COD BARRAS"),
              dict(_velhas[1], favorecido="TM LOGISTICA"),
              dict(_velhas[2], favorecido="RECEITA FED-DARF NUMERADO-CB")]
    _pc = nomes_a_completar(_novas, "itau-0099659-5", _g0)
    ok("completar: as 3 linhas gravadas sem nome são achadas pela identidade",
       len(_pc) == 3 and set(_pc.values()) == {"DAS-SIMPLES NACIONAL-COD BARRAS", "TM LOGISTICA",
                                                 "RECEITA FED-DARF NUMERADO-CB"})
    import favorecidos as _fv_c
    _g_cad = _fv_c.carregar
    try:
        _fv_c.carregar = lambda: {("PAGAMENTOS", "saida"): {"favorecido": "PAGAMENTOS A FORNECEDORES",
                                                           "finalidade": "TRANSFERENCIA ENTRE CONTAS",
                                                           "tipo": "saida"},
                                  (_fv_c.chave("DAS-SIMPLES NACIONAL-COD BARRAS"), "saida"): {
                                      "favorecido": "DAS-SIMPLES NACIONAL-COD BARRAS",
                                      "finalidade": "IMPOSTO", "tipo": "saida"}}
        _mud = finalidades_que_mudam(_g0, _pc)
    finally:
        _fv_c.carregar = _g_cad
    ok("completar: a prévia diz o que muda — o DAS sai de transferência para IMPOSTO; "
       "a linha do lápis (fixada) não muda",
       [(round(d["valor"], 2), a, b) for d, a, b in _mud]
       == [(-9423.91, "TRANSFERENCIA ENTRE CONTAS", "IMPOSTO")])
    _n_c, _e_c = completar_favorecidos(_pc, "leo")
    carregar.clear()
    _g1 = {g["id"]: g for g in carregar()}
    ok("completar: grava só o nome; finalidade do lápis, fixada e justificativa ficam",
       (_n_c, _e_c) == (3, "") and _g1[_id_fix]["finalidade"] == "IMPOSTO"
       and _g1[_id_fix]["fixada"] == "sim"
       and all(g["justificativa"] == "" for g in _g1.values())
       and {g["favorecido"] for g in _g1.values()} == set(_pc.values()))
    ok("completar: linha que já tem nome não é sobrescrita, e a 2ª vez não acha nada",
       completar_favorecidos({_g0[0]["id"]: "OUTRO NOME"}, "leo") == (0, "")
       and nomes_a_completar(_novas, "itau-0099659-5", list(_g1.values())) == {})

    ok("grupo: a marca do grupo trava a linha como o lápis e a quebra do ML",
       _eh_fixada({"observacao": OBS_CONTA_DO_GRUPO}) and _eh_fixada({"fixada": "sim"})
       and not _eh_fixada({"observacao": "outra coisa"}))
    # A ENTRADA DO GRUPO NO PASSADO (25/12): gravada antes, sem nome e com a
    # finalidade que o cadastro deu (MERCADO LIVRE). O arquivo reimportado
    # traz o CNPJ, e `extrato_itau.ler` põe a marca.
    import extrato_itau as _ei_g
    _aba_falsa.linhas = [COLUNAS]
    carregar.clear()
    _ent = {"data": "2026-12-18", "descricao": "PIX RECEBIDO LITTLE 18/12", "valor": 3820.33}
    gravar([dict(_ent, finalidade="MERCADO LIVRE"),
            {"data": "2026-12-18", "descricao": "PIX RECEBIDO MARTINS18/12", "valor": 4630.53,
             "finalidade": "MERCADO LIVRE", "fixada": "sim"}], "itau-0099659-5", "leo")
    carregar.clear()
    _gg = carregar()
    _arq = [dict(_ent, favorecido="LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA",
                 cnpj="40.669.811/0001-02"),
            {"data": "2026-12-18", "descricao": "PIX RECEBIDO MARTINS18/12", "valor": 4630.53,
             "favorecido": "MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA",
             "cnpj": "42.831.536/0001-07"}]
    for _l in _arq:
        if _ei_g.entrada_do_grupo(_l):
            _l["finalidade"], _l["observacao"] = FINALIDADE_CONTA_DO_GRUPO, OBS_CONTA_DO_GRUPO
    _grp = do_grupo_a_marcar(_arq, "itau-0099659-5", _gg)
    _pid = nomes_a_completar(_arq, "itau-0099659-5", _gg)
    ok("grupo: a entrada do grupo já gravada é achada; a do lápis (fixada) fica com o dono",
       len(_grp) == 1 and next(g for g in _gg if g["id"] in _grp)["valor"] == 3820.33)
    _g_cad2 = _fv_c.carregar
    try:
        _fv_c.carregar = lambda: {(_fv_c.chave("LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA"),
                                   "entrada"): {"favorecido": "LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA",
                                                "finalidade": "MERCADO LIVRE", "tipo": "entrada"}}
        _mud_g = finalidades_que_mudam(_gg, _pid, _grp)
        completar_favorecidos(_pid, "leo", _grp)
        carregar.clear()
        _lid_g = aplicar_cadastro(carregar())
    finally:
        _fv_c.carregar = _g_cad2
    ok("grupo: a prévia mostra MERCADO LIVRE → TRANSFERENCIA, e nenhuma virando MERCADO LIVRE",
       [(a, b) for _d, a, b in _mud_g] == [("MERCADO LIVRE", "TRANSFERENCIA ENTRE CONTAS")])
    ok("grupo: depois de completar, a entrada do grupo é lida como transferência mesmo "
       "com o cadastro dizendo MERCADO LIVRE; a do lápis segue como o dono deixou",
       sorted((l["valor"], l["finalidade"]) for l in _lid_g)
       == [(3820.33, "TRANSFERENCIA ENTRE CONTAS"), (4630.53, "MERCADO LIVRE")])

    # A aba ANTIGA, de 12 colunas: a 13ª nasce uma vez, e o cabeçalho de
    # outro nome não é sobrescrito.
    class _AbaVelha:
        def __init__(self, cab):
            self.col_count, self.cab, self.escritas, self.cols = 12, list(cab), [], 0
        def add_cols(self, n):
            self.col_count += n
            self.cols += n
        def row_values(self, i):
            return list(self.cab)
        def update(self, values, range_name=None, **kw):
            self.escritas.append((range_name, values))
    _COLUNAS_OK.clear()
    _av = _AbaVelha(COLUNAS[:12])
    garantir_colunas(_av)
    garantir_colunas(_av)
    ok("justificativa: a aba de 12 colunas ganha a 13ª e o cabeçalho M1, uma vez só",
       _av.cols == 1 and _av.escritas == [("M1", [["justificativa"]])])
    _COLUNAS_OK.clear()
    _av2 = _AbaVelha(COLUNAS[:12] + ["outra coisa"])
    _av2.col_count = 13
    garantir_colunas(_av2)
    ok("justificativa: cabeçalho ocupado por outro nome não é sobrescrito",
       _av2.escritas == [] and _av2.cols == 0)
    _COLUNAS_OK.clear()

    print("\nfalhas:", falhas)
    __import__("sys").exit(1 if falhas else 0)
