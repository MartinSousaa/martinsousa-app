"""favorecidos.py — o que cada nome do extrato significa, dito uma vez.

O PROBLEMA
----------
O extrato diz PARA QUEM o dinheiro foi, e nada sobre o que aquilo é. "Vanda
Maria Martinez" é estacionamento; "Katia Sola de Araujo" é a faxineira das
salas; "APEXIMP" é mercadoria; "MAREE INSTITUICAO DE PAGAMENTO" é repasse da
Shopee. Nenhuma dessas respostas está no arquivo — todas estão na cabeça do
dono, e é por isso que a classificação era manual, mês após mês, nas mesmas
52 linhas.

Aqui cada nome é classificado UMA vez. No mês seguinte, as 16 linhas da
APEXIMP já entram como mercadoria.

A ARMADILHA QUE ESTE MÓDULO EVITA
---------------------------------
Entrada com o nome da própria empresa NÃO é transferência entre contas: no
extrato do Inter, "Pix recebido - LITTLE GLASS COMERCIO" é repasse do MERCADO
LIVRE (a descrição traz "Cp :10573521", o ISPB do MERCADO PAGO INSTITUIÇÃO DE
PAGAMENTO LTDA — dados abertos do Banco Central, dataset ir-10573521000191;
a lista de participantes do Pix não abriu daqui para conferir, 25/12), e "MAREE INSTITUICAO DE PAGAMENTO" é a SHOPEE. Quem lê o nome e conclui
"dinheiro meu indo de uma conta para outra" tira 30 mil de faturamento do mês
— foi o que eu conclui antes de o dono mostrar a coluna FINALIDADE dele.

Por isso a origem da entrada é cadastro, e não dedução pelo nome.

NO ITAÚ É O CONTRÁRIO (dono via Triagem, 25/12): o mesmo nome, com o CNPJ da LG
ou da MS, é dinheiro do grupo mudando de conta. Quem decide é a CONTA, e o
leitor do Itaú trava a linha (`extrato_itau.entrada_do_grupo`).

ONDE MORA
---------
Na aba `favorecidos` da planilha, como todo cadastro deste projeto. O SEED
abaixo é o que o dono já classificou à mão no extrato de agosto/2026, e serve
só para a primeira carga — depois quem manda é a planilha.
"""

from datetime import datetime, timezone, timedelta

import streamlit as st

ABA_NOME = "favorecidos"
COLUNAS = ["favorecido", "finalidade", "tipo", "observacao",
           "atualizado_em", "atualizado_por"]

FUSO = timezone(timedelta(hours=-3))

# ── AS FINALIDADES QUE A CASA SEMPRE TEVE — UM NOME, UMA RESPOSTA ──────────
#
# Esta lista morava em DOIS arquivos, `finalidades_tela.py` e
# `extratos_tela.py`, e em 02/10 elas já discordavam: a de Extratos não tinha
# EMPRESTIMO PRONAMP, REEMBOLSO PRONAMP, RATEIO CUSTO FIXO nem APLICACAO. É a
# Forma 5 do CLAUDE.md acontecida — a mesma pergunta com duas respostas passa
# a discordar, a questão é só quando. Ela fica aqui porque é aqui que mora o
# SIGNIFICADO do gasto (`lancamentos.py` diz isso no cabeçalho dele).
#
# As cinco últimas nasceram da fatura do ML em 02/10: a tela ADS-Cross reparte
# o pagamento do cartão nelas (`fatura_ml.FINALIDADE_DO_GRUPO`). Toda uma
# delas precisa de lado em `composicao.lado()`, e há guarda exigindo isso —
# finalidade nova sem lado cai em "desconhecida" e some da conta do LPV.
FINALIDADES_BASE = (
    "MERCADORIA", "EMBALAGEM", "CUSTO FIXO", "NÃO OPERACIONAL",
    "IMPOSTO", "SERVIÇO", "ESTACIONAMENTO", "FLEX", "CONSUMO INTERNO",
    "TRANSFERENCIA ENTRE CONTAS", "EMPRESTIMO PRONAMP", "REEMBOLSO PRONAMP",
    "RATEIO CUSTO FIXO", "MERCADO LIVRE", "SHOPEE", "SHEIN", "TIKTOK",
    "AMAZON", "SITE", "APLICACAO", "OUTROS", "FOLHA", "REEMBOLSO",
    "ADS", "CROSS DOCKING", "PÁGINA DO ML", "AFILIADOS", "PARCELAMENTO",
    "DEVOLUÇÃO ML",
    # As que o PRÓPRIO extrato dá sozinho (`extratos_tela.POR_TIPO`). Fora
    # desta lista, a coluna de seleção do Streamlit mostra a célula EM BRANCO
    # mesmo com o valor gravado — o dono viu os cheques compensados "sem
    # finalidade" em 20/10, e eles estavam como CHEQUES.
    # TARIFA BANCÁRIA entrou em 20/10, quando o dono disse que é custo fixo
    # (`composicao.NUMERADOR`).
    "CHEQUES", "FATURA DO CARTÃO", "BOLETO", "TARIFA BANCÁRIA",
    # As da DRE (dono, 21/12): a retirada sai ABAIXO do lucro, e o juro/IOF
    # no resultado financeiro — nenhuma das duas é custo de operar.
    "RETIRADA DE SÓCIOS", "JUROS E IOF",
)


def finalidades_conhecidas(cad=None):
    """As da casa, mais toda finalidade já usada no cadastro. Ordenadas."""
    try:
        reg = cad if cad is not None else carregar()
    except Exception:
        reg = {}
    usadas = {v["finalidade"] for v in (reg or {}).values()
              if v.get("finalidade")}
    return sorted(set(FINALIDADES_BASE) | usadas)

# saida  -> consome a meta de gastos
# entrada -> é dinheiro entrando, e `finalidade` diz de qual plataforma
TIPOS = ("saida", "entrada")

# O que o dono classificou à mão na coluna FINALIDADE do extrato de agosto.
# Primeira carga apenas: depois a planilha manda, e mudar aqui não muda nada.
SEED = [
    ("APEXIMP", "MERCADORIA", "saida", ""),
    ("Apeximp Comercio de Presentes Importacao E Exportacao LTDA",
     "MERCADORIA", "saida", ""),
    ("LEXTACK COMERCIO DE PRESENTES LTDA", "MERCADORIA", "saida", ""),
    ("PLASTICOS NOVA FENIX", "EMBALAGEM", "saida", ""),
    ("ER EMBALAGENS", "EMBALAGEM", "saida", ""),
    ("Nzb Comercio de Embalagens LTDA", "EMBALAGEM", "saida", ""),
    # Os dois custos fixos que saem pela conta do Inter, ditos pelo dono.
    ("RECEITA FEDERAL", "CUSTO FIXO", "saida",
     "DAS do Simples Nacional, pago no Pix quando não sai o código do boleto"),
    ("Vanda Maria Martinez", "ESTACIONAMENTO", "saida",
     "Estacionamento fixo da empresa"),
    ("Katia Sola de Araujo", "SERVIÇO", "saida", "Faxineira das salas"),
    ("PIX Marketplace", "SERVIÇO", "saida", "Frete de produto vendido no site"),
    ("Renan Candido Sousa", "MERCADORIA", "saida",
     "Pagou mercadoria com dinheiro dele e se reembolsa"),
    ("ESPETARIA IBITIRAMA COMERCIO DE ALIMENTOS LTDA", "OUTROS", "saida", ""),
    # O mesmo CNPJ, escrito abreviado no extrato de setembro. Duas grafias do
    # mesmo lugar são dois nomes para o `chave()` — e a tela perguntaria de novo.
    ("ESPETARIA IBITIRAMA COM DE ALIM LTDA", "OUTROS", "saida", ""),
    ("SUPERMERCADO DA PRACA IBITIRAMA LTDA", "OUTROS", "saida", ""),
    # Estacionamento avulso, na mesma linha do ZUL e do Robson.
    ("REDE PARK ADMINISTRACAO DE ESTACIONAMENTOS E GARAGENS LTDA",
     "ESTACIONAMENTO", "saida", ""),
    # Telefonia fixa — o mesmo custo que no Itaú aparece como "DA VIVO FIXO".
    ("VIVO - FIXO - BRASIL", "CUSTO FIXO", "saida",
     "Pagamento de convênio, telefone fixo"),
    # Pagar a fatura não é gasto novo: o gasto são as compras dentro dela. Sem
    # esta linha, a fatura do Inter contaria duas vezes na meta do mês.
    ("Debito Automatico Fatura Cartao Inter", "FATURA DO CARTÃO", "saida",
     "Cartão Inter — o que consome a meta são as compras da fatura"),
    # Respondidos pelo dono em 17/09, sobre o extrato do Inter de setembro.
    ("MONE", "MERCADORIA", "saida", ""),
    ("Soledad Canty Fernandez", "MERCADORIA", "saida", ""),
    ("Vilma Gamarra Laura", "MERCADORIA", "saida", ""),
    ("Edna Maria da Silva", "CUSTO FIXO", "saida",
     "Rateio da limpeza dos corredores do prédio"),
    ("Renan Candido Sousa", "REEMBOLSO", "entrada",
     "Devolveu à empresa — a SAÍDA no mesmo nome é mercadoria"),
    ("ANA CARLA CONCEICAO DOS SANTOS", "REEMBOLSO", "entrada",
     "Fornecedora paga 3x por engano; devolveu o excedente"),
    ("ESFIHARIA POLY", "OUTROS", "saida", ""),
    ("OBA HORTIFRUTI", "OUTROS", "saida", ""),
    ("VINDI PAGAMENTOS ONLINE", "CUSTO FIXO", "saida", ""),
    # Entradas: o nome não diz a plataforma, e deduzir pelo nome é o erro.
    ("MAREE INSTITUICAO DE PAGAMENTO LTDA", "SHOPEE", "entrada", ""),
    ("LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA",
     "MERCADO LIVRE", "entrada", "Repasse, não transferência entre contas"),
    ("MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS LTDA",
     "MERCADO LIVRE", "entrada", "Repasse, não transferência entre contas"),
    # Fornecedores de mercadoria, ditos pelo dono em 17/09. Os nomes chineses
    # ele deu como certos; o resto da fila de agosto veio como "provavelmente
    # tudo compra de mercadoria" — entra classificado, com a duvida escrita na
    # observacao em vez de virar uma certeza que ninguem checou.
    ("Jie Meng", "MERCADORIA", "saida", ""),
    ("Yuefu Pan", "MERCADORIA", "saida", ""),
    ("Xiaoyue Jiang", "MERCADORIA", "saida", ""),
    ("Xiao Xu", "MERCADORIA", "saida", ""),
    ("AIJIN ZHANG", "MERCADORIA", "saida", ""),
    ("PAN ZHENGZHONG", "MERCADORIA", "saida", ""),
    ("MAGB", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("ELISEO VARIEDADES", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("AGE UNDERWEAR", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("ADRIANA BIJOUTERIAS  ARMARINHOS", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("STARJET CARRINHOS ESCOLARES", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("JB PEREIRA MERCADO E DISTRIBUIDORA", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Efrain Noe Apaza Mamani", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Jovane dos Reis", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("GUILHERME AUGUSTO BERTOLINI", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Henrique Francabandiera da Silva", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Ana Carla Conceicao dos Santos", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Ana Beatriz Batista Bonates", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Robson Cavalcanti Ramos 94274770168", "ESTACIONAMENTO", "saida",
     "Estacionamento fixo da empresa"),
    ("62108197 EDNARIA ALVES DA CONCEICAO", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("57118099 JOSE AIRTON GOMES DE SA", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Beatriz Falconi", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("VALDEMIR SILVA SANTOS", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Flavio Adriano Rodrigues", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("MYRELLA CANDIDO", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Lucas Porto Leite", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("JAILSON NUNES DE OLIVEIRA 88310892500", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Wilyan Nicanor Accioli da Silva", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Andre de Almeida Ferreira", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Cleudio Pereira", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Monique Sola Araujo de Sousa", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("Cleiton Costabile Martorano", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("MANOEL PEDROSA CAVALCANTE", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("SEM TITULO", "MERCADORIA", "saida", "provável — classificado em bloco, confirmar"),
    ("AIBR INSTITUICAO DE PAGAMENTO LTDA", "OUTROS", "saida", ""),
    # A conta que a Shopee paga (Inter 167513915) e so passagem: entra o
    # repasse e sai para a Little Glass no mesmo valor, no mesmo dia. Aqui
    # LITTLE GLASS no sentido SAIDA e transferencia — na conta da rua, o mesmo
    # nome no sentido ENTRADA e repasse do Mercado Livre.
    ("LITTLE GLASS", "TRANSFERENCIA ENTRE CONTAS", "saida",
     "Repasse da Shopee sendo passado para a conta da Little Glass"),
    ("F CARNEIRO CIA LTDA", "SHOPEE", "entrada", ""),
    ("MODA MUNDIAL BRASIL", "SHEIN", "entrada", "Instituição de pagamento da Shein"),
    ("MODA MUNDIAL BRASIL PAGAMENTOS LTDA", "SHEIN", "entrada", ""),
    ("MODA MUNDIAL BRASIL INTERMED", "SHEIN", "entrada", ""),
    # O MESMO dinheiro chega com outro nome em cada banco. No Inter o repasse
    # vem como "MARTINS E SOUSA COMERCIO DE PRODUTOS IMPORTADOS E NACIONAIS
    # LTDA"; no Itaú, como "MARTINSOUSA". A chave normalizada não junta os
    # dois — um não é começo do outro —, e sem estas linhas o dono responderia
    # de novo o que já respondeu.
    ("MARTINSOUSA", "MERCADO LIVRE", "entrada", "Repasse, como no Inter"),
    ("LITTLE GLASS COMERCIO DE ARO", "MERCADO LIVRE", "entrada", ""),
    # DAS do Simples: no Inter sai como RECEITA FEDERAL, no Itaú como
    # PAGAMENTOS / SIMPLES NACIONAL. Mesmo imposto, mesma finalidade.
    ("SIMPLES NACIONAL", "CUSTO FIXO", "saida", "DAS do Simples Nacional"),
    # Ditos pelo dono em 17/09, lendo a fila do extrato do Itaú.
    ("GRUPO GARCIA IMOBILIARIA", "CUSTO FIXO", "saida", "Aluguel"),
    ("SIMONE MARIA DOS SANTOS", "MERCADORIA", "saida", ""),
    ("IMPORIENTE COMERCIO EXTERIOR LTDA", "MERCADORIA", "saida", ""),
    ("POLICARGO SERVICE", "MERCADORIA", "saida", ""),
    ("MYRELLA DE SOUZA CANDIDO", "FOLHA", "saida", "Salário"),
    ("ELIANE MARTINS DA SILVA BESERRA", "CONSUMO INTERNO", "saida",
     "Compra da TV da empresa"),
    # O Vagner aparece nos dois sentidos, e sao coisas diferentes: saindo e
    # compra de mercadoria, entrando e a parte dele na parcela do PRONAMP.
    ("VAGNER LAZARINI BESERRA", "MERCADORIA", "saida", ""),
    ("VAGNER LAZARINI BESERRA", "REEMBOLSO PRONAMP", "entrada", ""),
    ("RICCI E RICCI COMERCIO E INDUSTRIA", "CUSTO FIXO", "saida", "Anvisa"),
    ("VALDILENE DA SILVA COELHO", "CUSTO FIXO", "saida",
     "Aluguel da sala onde fica o plástico bolha"),
    ("ROBSON SOUSA DOS SANTOS", "ESTACIONAMENTO", "saida",
     "Estacionamento fixo da empresa"),
    ("LEONARDO MARTINS BESERRA", "REEMBOLSO", "entrada", ""),
    ("BYTEDANCE BRASIL TECNOLOGIA LTDA", "TIKTOK", "entrada",
     "Repasse do TikTok Shop"),
    # ── TM LOGISTICA: A ENTREGA DAS VENDAS FLEX, E SÓ ISSO ──────────────
    #
    # A DESCRIÇÃO AQUI DIZIA "transporte da mercadoria até o Full", E ESTAVA
    # ERRADA. Corrigida pelo dono em 05/10, com todas as letras:
    #
    #     "TM não leva até o Full, quem leva é a transportadora do Mercado
    #      Livre, a TM só entrega minhas vendas Flex"
    #
    # NÃO É DETALHE, e por isso está escrito aqui. A finalidade FLEX entra no
    # LPV pelo LÍQUIDO — `flex_pago − reembolso_flex` (lpv_mensal.py) —, e o
    # reembolso é o que o ML devolve pelas ENTREGAS FLEX. Transporte até o
    # Full não tem reembolso nenhum: se a TM cobrasse isso também, metade do
    # `flex_pago` estaria sendo abatida por um reembolso que não lhe
    # corresponde, e o LPV sairia subestimado.
    #
    # Quem ler a descrição antiga tira a TM do FLEX "para corrigir" e quebra
    # o líquido. Descrição errada não é texto solto: é a próxima decisão
    # errada esperando alguém que confie nela.
    #
    # O transporte até o Full é COBRADO PELO MERCADO LIVRE, aparece na
    # planilha de faturamento dele e entra como CROSS DOCKING
    # (fatura_ml.py:424) — valor cheio, sem reembolso.
    #
    # Na conta da MS a TM aparece como boleto pago à TM Logistica e, às
    # vezes, como SISPAG FORNECEDORES sem nome nenhum.
    ("TM LOGISTICA", "FLEX", "saida",
     "Entrega das vendas Flex ao cliente (não leva ao Full)"),
    ("SISPAG FORNECEDORES", "FLEX", "saida", "TM Logistica"),
    # O extrato do Itaú não traz favorecido nestas: o nome está só na
    # descrição, e sem elas a linha fica dependendo de quem clicou primeiro.
    ("SISPAG SALARIOS", "FOLHA", "saida", ""),
    ("TAR CHEQUE EMITIDO", "TARIFA BANCÁRIA", "saida", ""),
    # ── Fatura do cartao do Inter, anotada pelo dono em 17/09 ────────────
    # Ele marcou alguns e mandou aplicar aos semelhantes. Os semelhantes
    # ficam explicitos aqui: "aplicar ao parecido" nao pode virar regra de
    # adivinhacao, senao a proxima loja de nome parecido entra classificada
    # errada e ninguem ve.
    ("ZUL", "ESTACIONAMENTO", "saida",
     "Zona azul que o Renan paga ao sair para comprar mercadoria"),
    ("VINDI TRAYECOMMERCE", "SERVIÇO", "saida", "Plataforma da loja"),
    ("UBER", "SERVIÇO", "saida", ""),
    ("UBER ONE", "SERVIÇO", "saida", ""),
    ("DL UBERRIDES", "SERVIÇO", "saida", ""),
    ("APPLE COM", "SERVIÇO", "saida", ""),
    ("MICROSOFT MICROSOFT", "SERVIÇO", "saida", ""),
    ("EBN", "SERVIÇO", "saida", "Canva"),
    ("MERCADOLIVRE", "CONSUMO INTERNO", "saida", ""),
    ("MERCADOLIVRE MERCADOL", "CONSUMO INTERNO", "saida", ""),
    ("MERCADO RASTREAMENTOA", "CONSUMO INTERNO", "saida", ""),
    ("MERCADO FENIXOFFICE", "CONSUMO INTERNO", "saida", ""),
    ("Debito titulo KG", "NÃO OPERACIONAL", "saida", ""),
    # O extrato do Itaú rotula errado, e o rótulo dele é o que engana: os
    # R$ 170.000 de "PAGAMENTOS A FORNECEDORES" foram transferidos para a outra
    # conta do Itaú e investidos. Deixados como gasto, sozinhos estouravam a
    # meta do mês.
    ("PAGAMENTOS A FORNECEDORES", "TRANSFERENCIA ENTRE CONTAS", "saida",
     "Transferência para a outra conta do Itaú, investida lá"),
    ("RECEBIMENTOS", "TRANSFERENCIA ENTRE CONTAS", "entrada",
     "A mesma transferência chegando"),
    # PRONAMP: 170 mil numa conta e 100 mil na outra, para suprir as
    # contratações e os custos por um período. É dívida entrando, não receita —
    # somada ao faturamento, inventaria um mês recorde que não existiu.
    ("EMPREST CAPITAL DE GIRO", "EMPRESTIMO PRONAMP", "entrada",
     "Dívida entrando, não faturamento"),
    ("PARCELA GIRO", "NÃO OPERACIONAL", "saida", "Parcela de PRONAMP"),
    # O Vagner (VLB ONLINE) paga parte da parcela de um dos PRONAMPs. É
    # ABATIMENTO da parcela, não faturamento: somado à receita, inventaria
    # venda que não houve e ainda deixaria o não operacional cheio demais.
    ("VLB ONLINE LTDA", "REEMBOLSO PRONAMP", "entrada",
     "Vagner paga parte da parcela de um dos PRONAMPs"),
    ("VLB ONL", "REEMBOLSO PRONAMP", "entrada", ""),
    ("APLICACAO CDB DI", "APLICACAO", "saida", ""),
    ("RENDIMENTOS REND PAGO APLIC", "APLICACAO", "entrada", ""),
]


def sem_parcela(nome):
    """O nome sem o "01/04" da parcela no fim. Função pura.

    A fatura escreve cada parcela com o número colado: "SHOPEE *KenZLojaOf01/04"
    e "SHOPEE *KenZLojaOf02/04" são a MESMA compra. Com o número no nome, cada
    parcela virava uma pergunta — e a resposta de uma não valia para a outra
    (dono, 06/10: "ele vai questionar todas as parcelas da compra?").
    """
    import re
    t = " ".join(str(nome or "").split())
    t = re.sub(r"\s*PARCELA\s*\d{1,2}\s*/\s*\d{1,2}\s*$", "", t, flags=re.I)
    return re.sub(r"\s*\d{1,2}\s*/\s*\d{1,2}\s*$", "", t).strip(" ·-")


def chave(nome):
    """A forma comparável de um favorecido.

    O mesmo fornecedor aparece como "APEXIMP" e "Apeximp Comercio de Presentes
    Importacao E Exportacao LTDA"; sem normalizar, viram dois cadastros e o
    total do mês sai partido em dois. A parcela também sai (`sem_parcela`).
    """
    import re
    import unicodedata
    t = sem_parcela(nome).upper()
    if not t:
        return ""
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    sem_sufixo = re.sub(r"\b(LTDA|ME|EPP|SA|S/A|EIRELI|COMERCIO|DE|DA|DO|E)\b", " ", t)
    limpo = re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", sem_sufixo)).strip()
    if limpo:
        return limpo
    # O NOME INTEIRO ERA SÓ PALAVRA DE LIGAÇÃO: "DA" (o DAS no extrato do Itaú,
    # dono, 20/10). Tirar "DA" deixava a chave vazia — o cadastro gravava e
    # nunca casava, e o dono respondeu quatro vezes a mesma pergunta.
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", t)).strip()


# Lançamentos que dizem O QUE aconteceu, mas não COM QUEM: "PIX ENVIADO" sem
# razão social. Cadastrar o NOME daria a mesma finalidade a todo PIX enviado
# dali para frente — por isso cada um é classificado na própria linha, e a
# tela diz "sem destinatário no extrato" (dono, 20/10).
SEM_DESTINATARIO = {"PIX ENVIADO", "PIX RECEBIDO", "PIX TRANSF", "PIX ENVIADO AGENDADO",
                    "TED ENVIADA", "TED RECEBIDA", "TRANSFERENCIA", "TRANSF ENVIADA",
                    "TRANSF RECEBIDA", "PAGAMENTO", "PAGTO"}


def sem_destinatario(nome):
    """O nome é só o tipo da operação, sem quem recebeu? Pura."""
    return chave(nome) in SEM_DESTINATARIO


# Finalidades que NÃO consomem a meta de gastos. Dinheiro indo de uma conta
# nossa para outra não é despesa: contá-lo dobraria o gasto do mês e faria a
# meta estourar sozinha.
NAO_CONSOME_META = {"TRANSFERENCIA ENTRE CONTAS", "TRANSFERENCIA", "APLICACAO",
                    "RESGATE",
                    # as grafias com acento, que `composicao.FORA` já tinha
                    "TRANSFERÊNCIA ENTRE CONTAS", "TRANSFERÊNCIA", "APLICAÇÃO"}

# Entradas que NÃO são faturamento. Elas abatem um custo ou são dívida
# entrando; somadas à receita, inventam venda que não houve.
NAO_E_FATURAMENTO = {"TRANSFERENCIA ENTRE CONTAS", "TRANSFERENCIA",
                     "EMPRESTIMO PRONAMP", "REEMBOLSO PRONAMP", "REEMBOLSO",
                     "APLICACAO", "RATEIO CUSTO FIXO"}

# Entrada que DEVOLVE dinheiro de um gasto já contado. Ela não é venda e não é
# neutra: o fornecedor recebeu 660 e devolveu 440, e o mês gastou 220. Fora da
# conta, o gasto do mês fica 440 maior do que foi — foi o caso da Ana Carla,
# paga três vezes por engano em 16/09.
ABATE_META = {"REEMBOLSO"}


def abate_meta(finalidade):
    """Esta ENTRADA desconta do gasto do mês, em vez de ficar de fora?"""
    return str(finalidade or "").strip().upper() in ABATE_META


def eh_faturamento(finalidade):
    """Esta entrada é venda? Empréstimo, rateio e reembolso não são."""
    return str(finalidade or "").strip().upper() not in NAO_E_FATURAMENTO


def consome_meta(finalidade):
    """Este lançamento consome a meta de gastos?"""
    return str(finalidade or "").strip().upper() not in NAO_CONSOME_META


def _aba():
    import gspread
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet(ABA_NOME)
    except gspread.WorksheetNotFound:
        nova = planilha.add_worksheet(title=ABA_NOME, rows=400,
                                      cols=len(COLUNAS))
        nova.append_row(COLUNAS, value_input_option="RAW")
        nova.append_rows(
            [[f, fin, tp, obs, "", "seed"] for f, fin, tp, obs in SEED],
            value_input_option="RAW")
        return nova


@__import__("pre_leitura").copia(300)
def carregar():
    """{(chave, tipo): {...}} — o SEED por baixo, a planilha por cima.

    O SEED entra SEMPRE, e não só quando a aba nasce. Esse era o furo: a aba
    foi criada na primeira subida de extrato, com o cadastro daquele instante,
    e toda resposta que o dono deu depois ficou no código sem nunca chegar à
    planilha — a tela continuava perguntando o que ele já tinha respondido.

    A planilha vence o SEED em cima da mesma chave, e é isso que mantém a
    correção feita à mão de pé: quem edita na tela está corrigindo o código.

    Falha de leitura não zera nada: o SEED responde sozinho, e o que se perde é
    só o que o dono cadastrou pela tela.
    """
    fora = {(chave(f), tp): {"favorecido": f, "finalidade": fin, "tipo": tp,
                             "observacao": o}
            for f, fin, tp, o in SEED if chave(f)}
    try:
        registros = __import__("sheets").para_ler(_aba).get_all_records()
    except Exception:
        return fora
    for linha in registros:
        nome = str(linha.get("favorecido", "") or "").strip()
        k = chave(nome)
        if not k:
            continue
        tp = str(linha.get("tipo", "") or "").strip().lower()
        fora[(k, tp if tp in TIPOS else None)] = {
            "favorecido": nome,
            "finalidade": str(linha.get("finalidade", "") or "").strip(),
            "tipo": tp or "",
            "observacao": str(linha.get("observacao", "") or "").strip(),
        }
    return fora


def casar(nome, cadastro, sentido=None):
    """O cadastro que corresponde a este nome. None quando não há.

    `sentido` ("saida"/"entrada") faz parte da identidade, e não é detalhe: na
    conta da rua, "Pix RECEBIDO de LITTLE GLASS" é repasse do Mercado Livre;
    na conta que a Shopee paga, "Pix ENVIADO para LITTLE GLASS" é transferência
    entre contas nossas. Mesmo nome, dois significados opostos — um é receita,
    o outro não é nem gasto.

    Primeiro a chave exata. Depois, o prefixo: o mesmo fornecedor aparece como
    "APEXIMP" e como "Apeximp Comercio de Presentes Importacao E Exportacao
    LTDA", e normalizar não junta os dois — um é começo do outro, não o mesmo
    texto.

    O prefixo só vale quando UM candidato casa. Com dois, o nome é ambíguo
    ("ER EMBALAGENS" e "ER TRANSPORTES" começam igual), e classificar um como
    o outro seria erro que ninguém vê: o total do mês fica certo, e a
    finalidade, errada.
    """
    k = chave(nome)
    if not k:
        return None
    # Do mais específico para o mais geral: o cadastro do sentido certo manda;
    # sem ele, vale o cadastro sem sentido declarado.
    for alvo in ((k, sentido), (k, None)) if sentido else ((k, None),):
        if alvo in cadastro:
            return cadastro[alvo]
    if sentido:
        iguais = [v for (ck, st), v in cadastro.items()
                  if ck == k and st in (sentido, None)]
        if iguais:
            return iguais[0]
    candidatos = [v for (ck, st), v in cadastro.items()
                  if len(ck) >= 4 and st in (sentido, None)
                  and (k.startswith(ck + " ") or ck.startswith(k + " "))]
    return candidatos[0] if len(candidatos) == 1 else None


# Regra dita pelo dono: fornecedor com "China" no nome é compra de mercadoria.
# Ela vale para o nome que ainda não existe — "LOOK CHINA CARNOT" apareceu em
# setembro e nenhum cadastro o previa. Nome chinês ROMANIZADO ("Jie Meng") esta
# regra não pega: não há como distinguí-lo de qualquer outro nome próprio, e
# esses continuam sendo cadastro um a um.
# A PLATAFORMA ESCRITA NO NOME (dono, 09/11: "tem uma entrada escrito
# literalmente Shein e o sistema está perguntando de onde vem"). O SEED tinha
# "MODA MUNDIAL BRASIL PAGAMENTOS", e o extrato escreveu "SHEIN MODA MUNDIAL
# BRASIL PAGAMENTOS LTDA" — o nome começa diferente e o prefixo não casava.
# Só ENTRADA e só a PALAVRA INTEIRA: "Pix ENVIADO para Shopee" é compra, e o
# repasse com nome que não diz a plataforma (LITTLE GLASS) segue no cadastro.
PLATAFORMAS_NO_NOME = (("MERCADO LIVRE", "MERCADO LIVRE"), ("SHEIN", "SHEIN"),
                       ("SHOPEE", "SHOPEE"), ("TIKTOK", "TIKTOK"), ("AMAZON", "AMAZON"))


def por_regra(nome, sentido="saida"):
    """Finalidade que se deduz do próprio nome. None quando não há regra."""
    import re as _re
    t = str(nome or "").upper()
    if sentido == "saida" and ("CHINA" in t
                               or any("\u4e00" <= c <= "\u9fff" for c in t)):
        return "MERCADORIA"
    if sentido == "entrada":
        palavras = " " + " ".join(_re.sub(r"[^A-Z0-9]+", " ", chave(nome)).split()) + " "
        for alvo, fin in PLATAFORMAS_NO_NOME:
            if f" {alvo} " in palavras:
                return fin
    return None


def classificar(lancamentos, cadastro=None):
    """Põe `finalidade` em cada lançamento. Devolve (classificados, faltando).

    `faltando` é a lista de nomes sem cadastro, do maior valor para o menor —
    é a fila de trabalho do dono, e ela encurta a cada mês.
    """
    cad = carregar() if cadastro is None else cadastro
    fora, faltando = [], {}
    for l in (lancamentos or []):
        # O Itaú não traz favorecido em tudo: "PAGAMENTOS A FORNECEDORES" e
        # "EMPREST CAPITAL DE GIRO" só existem como descrição. Sem esta
        # reserva, as duas linhas mais pesadas do mês ficavam sem classificação.
        nome = sem_parcela(l.get("favorecido") or l.get("razao_social")
                           or l.get("descricao") or "")
        sentido = l.get("sentido") or ("saida" if float(l.get("valor") or 0) < 0
                                       else "entrada")
        reg = casar(nome, cad, sentido)
        # LINHA TRAVADA PELO SISTEMA (a entrada do grupo no Itaú, a quebra do
        # ML) não ouve o cadastro: a regra dela é mais específica que o nome.
        import lancamentos as _lc_t
        if _lc_t._eh_fixada(l) and str(l.get("finalidade") or "").strip():
            reg = None
        novo = dict(l)
        # Finalidade que o lançamento JÁ trazia não é apagada.
        #
        # Ela vem de duas fontes legítimas: o tipo que o próprio extrato
        # resolve (cheque, folha, fatura) e a anotação que o dono escreveu no
        # arquivo. Apagá-la aqui mandava para a fila 49 linhas que o sistema
        # entendia sozinho — e a fila é justamente o que se quer curto.
        ja_tinha = str(l.get("finalidade") or "").strip()
        # Ordem: cadastro > finalidade que veio no arquivo > regra do nome.
        # A regra é a última porque é a única que ninguém conferiu.
        regra = por_regra(nome, sentido) if not (reg or ja_tinha) else None
        novo["finalidade"] = (reg["finalidade"] if reg else (ja_tinha or regra or ""))
        novo["classificado"] = bool(reg) or bool(ja_tinha) or bool(regra)
        fora.append(novo)
        if not novo["classificado"] and nome:
            d = faltando.setdefault(nome, {"n": 0, "total": 0.0})
            d["n"] += 1
            d["total"] += abs(float(l.get("valor") or 0))
    fila = sorted(({"favorecido": k, **v} for k, v in faltando.items()),
                  key=lambda x: -x["total"])
    return fora, fila


def salvar_varios(respostas, usuario=""):
    """Grava várias classificações numa ida só. (quantas, erro).

    `respostas`: [(favorecido, finalidade, sentido)]. Uma por uma eram duas
    chamadas ao Google por nome — 60 nomes, 120 idas, e o dono salvando linha
    a linha (pedido de 06/10: "salvar em massa").
    """
    agora = datetime.now(FUSO).strftime("%Y-%m-%d %H:%M")
    novas = {}
    for fav, fin, tp in (respostas or []):
        nome = sem_parcela(fav)
        if nome and str(fin or "").strip():
            tp = tp if tp in TIPOS else "saida"
            novas[(chave(nome), tp)] = [nome, str(fin).strip().upper(), tp, "",
                                        agora, str(usuario or "")[:60]]
    if not novas:
        return 0, ""
    try:
        aba = _aba()
        atuais = aba.get_all_records()
        linhas = []
        for l in atuais:
            k = (chave(l.get("favorecido")),
                 str(l.get("tipo") or "saida").strip().lower() or "saida")
            if k in novas:
                linhas.append(novas.pop(k))
                continue
            linhas.append([l.get(c, "") for c in COLUNAS])
        linhas += list(novas.values())
        aba.update([COLUNAS] + linhas, value_input_option="RAW")
    except Exception as e:
        return 0, str(e)[:200]
    carregar.clear()
    return len(respostas or []), ""


def salvar(favorecido, finalidade, tipo="saida", observacao="", usuario=""):
    """Grava ou atualiza a classificação de um nome. (ok, mensagem)."""
    nome = str(favorecido or "").strip()
    if not nome or not str(finalidade or "").strip():
        return False, "Favorecido e finalidade são obrigatórios."
    agora = datetime.now(FUSO).strftime("%Y-%m-%d %H:%M")
    linha = [nome, str(finalidade).strip().upper(),
             (tipo if tipo in TIPOS else "saida"),
             str(observacao or "")[:200], agora, str(usuario or "")[:60]]
    try:
        aba = _aba()
        alvo = chave(nome)
        tp = linha[2]
        atuais = aba.get_all_records()
        # NOME E SENTIDO: "LITTLE GLASS" recebido é repasse, enviado é
        # transferência. Casar só pelo nome sobrescrevia a outra resposta.
        pos = next((i for i, l in enumerate(atuais)
                    if chave(l.get("favorecido")) == alvo
                    and (str(l.get("tipo") or "saida").strip().lower() or "saida")
                    == tp), None)
        if pos is None:
            aba.append_row(linha, value_input_option="RAW")
        else:
            fim = chr(ord("A") + len(COLUNAS) - 1)
            aba.update(f"A{pos + 2}:{fim}{pos + 2}", [linha],
                       value_input_option="RAW")
    except Exception as e:
        return False, str(e)[:200]
    carregar.clear()
    return True, f"{nome} → {finalidade}."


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

    # O mesmo fornecedor com duas redacoes tem que virar um cadastro so.
    # A chave NAO junta "APEXIMP" com a razao social inteira — um e comeco do
    # outro, nao o mesmo texto. Quem junta e `casar`, e so quando nao ha duvida.
    ok("o DAS ('DA') ganha chave e casa com o cadastro (dono respondeu 4 vezes)",
       chave("DA") == "DA" and casar("DA", {("DA", "saida"): {"finalidade": "IMPOSTO"}}, "saida")
       == {"finalidade": "IMPOSTO"} and chave("APEXIMP LTDA") == "APEXIMP")
    ok("PIX ENVIADO sem destinatário é reconhecido; PIX com nome não",
       sem_destinatario("PIX ENVIADO") and sem_destinatario("pix  enviado")
       and not sem_destinatario("APEXIMP"))
    ok("a chave tira ltda, comercio e conectivos",
       chave("ER EMBALAGENS LTDA") == "ER EMBALAGENS")
    ok("caixa e acento nao criam cadastro novo",
       chave("Plásticos Nova Fênix") == chave("PLASTICOS NOVA FENIX"))
    ok("pontuacao nao separa",
       chave("VINDI PAGAMENTOS ONLINE.") == chave("Vindi Pagamentos Online"))
    ok("nome vazio nao vira chave", chave("") == "" and chave(None) == "")
    # Dois fornecedores diferentes nao podem colidir.
    ok("nomes diferentes continuam diferentes",
       chave("ER EMBALAGENS") != chave("NZB EMBALAGENS"))

    CAD = {(chave(f), tp): {"favorecido": f, "finalidade": fin, "tipo": tp,
                            "observacao": o} for f, fin, tp, o in SEED}
    LANC = [
        {"favorecido": "APEXIMP", "valor": -1303.00},
        {"favorecido": "Apeximp Comercio de Presentes  Importacao E Exportacao LTDA",
         "valor": -1372.44},
        {"favorecido": "MAREE INSTITUICAO DE PAGAMENTO LTDA", "valor": 2181.29},
        # Nomes que NAO estao no SEED de proposito: e a fila que se confere.
        {"favorecido": "LOJA QUE NUNCA APARECEU", "valor": -200.00},
        {"favorecido": "FORNECEDOR NOVO", "valor": -190.00},
        {"favorecido": "FORNECEDOR NOVO", "valor": -186.00},
    ]
    ok("nome curto casa com a razao social inteira",
       casar("Apeximp Comercio de Presentes Importacao E Exportacao LTDA",
             {(chave("APEXIMP"), "saida"): {"finalidade": "MERCADORIA"}},
             "saida")["finalidade"] == "MERCADORIA")
    ok("dois candidatos com o mesmo comeco NAO sao casados no chute",
       casar("ER ALGUMA COISA",
             {(chave("ER EMBALAGENS"), "saida"): {"finalidade": "A"},
              (chave("ER TRANSPORTES"), "saida"): {"finalidade": "B"}},
             "saida") is None)
    ok("prefixo curto demais nao casa",
       casar("JB PEREIRA", {(chave("JB"), "saida"): {"finalidade": "X"}},
             "saida") is None)

    # O caso que motivou a chave composta: mesmo nome, sentidos opostos.
    _DOIS = {(chave("LITTLE GLASS"), "entrada"): {"finalidade": "MERCADO LIVRE"},
             (chave("LITTLE GLASS"), "saida"):
                 {"finalidade": "TRANSFERENCIA ENTRE CONTAS"}}
    ok("recebido da Little Glass e repasse do Mercado Livre",
       casar("LITTLE GLASS COMERCIO", _DOIS, "entrada")["finalidade"]
       == "MERCADO LIVRE")
    ok("enviado para a Little Glass e transferencia entre contas",
       casar("LITTLE GLASS", _DOIS, "saida")["finalidade"]
       == "TRANSFERENCIA ENTRE CONTAS")
    ok("transferencia nao consome a meta de gastos",
       not consome_meta("TRANSFERENCIA ENTRE CONTAS")
       and consome_meta("MERCADORIA"))
    # As duas linhas mais pesadas de agosto nao tem favorecido nenhum: o nome
    # esta so na descricao, e e la que a classificacao tem que ir procurar.
    _ITAU = [{"descricao": "PAGAMENTOS A FORNECEDORES", "valor": -170000.0},
             {"descricao": "EMPREST CAPITAL DE GIRO", "valor": 172029.0}]
    _ci, _fi = classificar(_ITAU, CAD)
    ok("o Itau sem favorecido e classificado pela descricao",
       _ci[0]["finalidade"] == "TRANSFERENCIA ENTRE CONTAS"
       and _ci[1]["finalidade"] == "EMPRESTIMO PRONAMP")
    ok("os 170 mil de transferencia NAO consomem a meta",
       not consome_meta(_ci[0]["finalidade"]))
    ok("nada ficou na fila", _fi == [])
    # Entrada que nao e venda: divida, rateio e reembolso entram na conta
    # errada se forem somados ao faturamento.
    ok("PRONAMP e reembolso nao sao faturamento",
       not eh_faturamento("EMPRESTIMO PRONAMP")
       and not eh_faturamento("REEMBOLSO PRONAMP")
       and not eh_faturamento("RATEIO CUSTO FIXO"))
    ok("repasse de plataforma e faturamento",
       eh_faturamento("MERCADO LIVRE") and eh_faturamento("SHOPEE"))

    _c, _fila = classificar(LANC, CAD)
    ok("as duas redacoes da Apeximp saem como MERCADORIA",
       _c[0]["finalidade"] == "MERCADORIA" and _c[1]["finalidade"] == "MERCADORIA")
    ok("entrada da Shopee e reconhecida, e nao vira transferencia",
       _c[2]["finalidade"] == "SHOPEE")
    # O erro que este modulo existe para impedir.
    ok("repasse do ML chega com o nome da empresa e NAO e transferencia",
       CAD[(chave("LITTLE GLASS COMERCIO DE AROMATIZADORES E PRODUTOS LTDA"),
            "entrada")]["finalidade"] == "MERCADO LIVRE")
    ok("quem nao tem cadastro fica sem finalidade, e nao com um chute",
       _c[3]["finalidade"] == "" and _c[3]["classificado"] is False)
    ok("a fila vem do maior para o menor",
       [x["favorecido"] for x in _fila]
       == ["FORNECEDOR NOVO", "LOJA QUE NUNCA APARECEU"])
    ok("a fila soma as vezes do mesmo nome",
       _fila[0]["n"] == 2 and abs(_fila[0]["total"] - 376.0) < 0.01)
    ok("lista vazia nao derruba", classificar([], CAD) == ([], []))
    # O furo que fez a tela perguntar de novo o que ja tinha sido respondido:
    # o SEED so entrava quando a aba nascia.
    ok("todo nome do SEED tem chave utilizavel",
       all(chave(f) for f, _fin, _tp, _o in SEED))
    ok("o SEED nao tem duas respostas para a mesma chave e sentido",
       len({(chave(f), tp) for f, _fin, tp, _o in SEED}) == len(SEED))

    # O cheque e a folha o proprio extrato resolve: nao podem virar pergunta.
    _ja = classificar([{"favorecido": "CH COMPENSADO 001 000504",
                        "valor": -968.6, "finalidade": "CHEQUES"}], CAD)
    ok("finalidade que ja veio no lancamento e preservada",
       _ja[0][0]["finalidade"] == "CHEQUES"
       and _ja[0][0]["classificado"] is True)
    ok("e ela nao vai para a fila", _ja[1] == [])
    # Mas o cadastro continua mandando quando existe: e nele que a correcao do
    # dono vale para o passado inteiro.
    _cad_manda = classificar([{"favorecido": "APEXIMP", "valor": -100.0,
                               "finalidade": "OUTROS"}], CAD)
    ok("nome com China vira mercadoria sem cadastro",
       por_regra("LOOK CHINA CARNOT") == "MERCADORIA")
    ok("a regra do China nao vale para entrada",
       por_regra("LOOK CHINA CARNOT", "entrada") is None)
    ok("nome romanizado a regra nao pega — e cadastro",
       por_regra("Jie Meng") is None)
    ok("reembolso nao e faturamento", not eh_faturamento("REEMBOLSO"))
    ok("reembolso abate o gasto do mes", abate_meta("REEMBOLSO"))
    ok("entrada com SHEIN escrito no nome é SHEIN (o print do dono, 09/11)",
       por_regra("SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA", "entrada") == "SHEIN"
       and por_regra("Pix recebido - MERCADO LIVRE", "entrada") == "MERCADO LIVRE")
    ok("e só entrada, só palavra inteira: saída para a Shopee e 'SHEINX' não",
       por_regra("SHOPEE *KenZLojaOf", "saida") is None
       and por_regra("SHEINX LTDA", "entrada") is None
       and por_regra("LITTLE GLASS COMERCIO", "entrada") is None)
    _fc, _fila_c = classificar([{"favorecido": "SHEIN MODA MUNDIAL BRASIL PAGAMENTOS LTDA",
                                 "valor": 35.99}], {})
    ok("pela cadeia: a entrada da Shein sai da fila já classificada",
       _fc[0]["finalidade"] == "SHEIN" and _fila_c == [])
    ok("venda de plataforma nao abate gasto", not abate_meta("SHOPEE"))
    _c, _f = classificar([{"favorecido": "LOOK CHINA CARNOT", "valor": -713.12,
                           "sentido": "saida"}], {})
    ok("a regra tira o nome da fila", not _f and _c[0]["finalidade"] == "MERCADORIA")
    _c2, _f2 = classificar(
        [{"favorecido": "LOOK CHINA CARNOT", "valor": -713.12, "sentido": "saida"}],
        {(chave("LOOK CHINA CARNOT"), "saida"): {"favorecido": "x",
                                                 "finalidade": "OUTROS"}})
    ok("cadastro corrigido a mao vence a regra",
       _c2[0]["finalidade"] == "OUTROS")
    ok("o cadastro vence a finalidade que veio no arquivo",
       _cad_manda[0][0]["finalidade"] == "MERCADORIA")

    # ── FINALIDADES_BASE E finalidades_conhecidas — O DONO UNICO ──────────
    #
    # A lista vivia em `finalidades_tela.py` E em `extratos_tela.py`, e as
    # duas copias JA discordavam em quatro nomes quando foram unificadas aqui
    # (02/10). A guarda nao e sobre os nomes: e sobre haver um dono so.
    ok("FINALIDADES_BASE nao tem nome repetido",
       len(FINALIDADES_BASE) == len(set(FINALIDADES_BASE)))
    ok("toda finalidade da base esta em caixa alta",
       all(f == f.upper() for f in FINALIDADES_BASE))
    ok("finalidades_conhecidas devolve a base inteira, ordenada",
       set(finalidades_conhecidas({})) >= set(FINALIDADES_BASE)
       and finalidades_conhecidas({}) == sorted(finalidades_conhecidas({})))
    ok("e soma o que o cadastro usou, sem repetir",
       "ALGO NOVO" in finalidades_conhecidas(
           {"x": {"finalidade": "ALGO NOVO"}}))
    ok("cadastro sem finalidade nao cria entrada vazia",
       "" not in finalidades_conhecidas({"x": {"finalidade": ""}}))
    # AS DUAS TELAS LEEM DAQUI, e nao de uma lista propria. Sem esta
    # assercao, alguem recria a lista local e a divergencia volta calada.
    import finalidades_tela as _ft_g
    import extratos_tela as _et_g
    ok("a tela de Finalidades le a base deste arquivo",
       set(_ft_g._finalidades({})) >= set(FINALIDADES_BASE))
    ok("a tela de Extratos le a MESMA base",
       set(_et_g._finalidades_conhecidas(
           __import__("favorecidos"))) >= set(FINALIDADES_BASE))

    # ── A PARCELA SAI DO NOME, E A FILA SALVA EM MASSA (06/10) ──────────
    ok("sem_parcela tira o 01/04 colado e o 'Parcela 7/10'",
       sem_parcela("SHOPEE *KenZLojaOf01/04") == "SHOPEE *KenZLojaOf"
       and sem_parcela("MAGAZINE LUIZA Parcela 7/10") == "MAGAZINE LUIZA"
       and sem_parcela("APEXIMP") == "APEXIMP")

    class _AbaFav:
        def __init__(self):
            self.linhas = [COLUNAS, ["HERING 04/06", "OUTROS", "saida", "",
                                     "", ""]]

        def get_all_records(self):
            return [dict(zip(self.linhas[0], l)) for l in self.linhas[1:]]

        def update(self, values, range_name=None, **kw):
            self.linhas = [[str(c) for c in v] for v in values]

    _af = _AbaFav()
    _g_aba = globals()["_aba"]
    globals()["_aba"] = lambda: _af
    try:
        _nv, _ev = salvar_varios([("HERING 05/06", "CONSUMO INTERNO", "saida"),
                                  ("SHOPEE *X01/03", "MERCADORIA", "saida")], "leo")
        _rows = _af.get_all_records()
        _af.linhas.append(["LITTLE GLASS", "MERCADO LIVRE", "entrada", "", "", ""])
        _af.linhas.append(["LITTLE GLASS", "TRANSFERENCIA ENTRE CONTAS", "saida",
                           "", "", ""])
        salvar_varios([("LITTLE GLASS", "TRANSFERENCIA", "saida")], "leo")
        _lg = {r["tipo"]: r["finalidade"] for r in _af.get_all_records()
               if r["favorecido"] == "LITTLE GLASS"}
        ok("responder um sentido nao apaga a resposta do outro",
           _lg == {"entrada": "MERCADO LIVRE", "saida": "TRANSFERENCIA"})
        _af.linhas = _af.linhas[:3]
        ok("salvar_varios grava tudo numa ida, sem duplicar a loja da parcela",
           _ev == "" and _nv == 2 and len(_rows) == 2
           and _rows[0]["finalidade"] == "CONSUMO INTERNO"
           and _rows[1]["favorecido"] == "SHOPEE *X")
    finally:
        globals()["_aba"] = _g_aba

    print("\nfalhas:", falhas)

    # O CODIGO DE SAIDA. Sem ele, quem le `returncode` ve este modulo como
    # aprovado SEMPRE — e o `conferir.py` e o `checar_mutacao.py` leem
    # exatamente isso. Auto-teste sem codigo de saida nao e rede: e decoracao.
    __import__("sys").exit(1 if falhas else 0)
