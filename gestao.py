"""gestao.py — O ambiente de Gestão: onde o dinheiro é planejado, não medido.

POR QUE UM AMBIENTE NOVO E NÃO MAIS UMA ABA
-------------------------------------------
Os três ambientes respondem a perguntas diferentes, e misturá-los foi o que fez
a tela de Gestão antiga virar um depósito:

    Operação     o que fazer agora — triagem, título, imagem, vídeo
    Indicadores  o que já aconteceu — metas, ponto, faturamento realizado
    Gestão       o que vai acontecer — custo fixo, meta de gastos, equilíbrio

`Indicadores` olha para trás e é alimentado por Trello, RHiD e Bling. `Gestão`
olha para frente e é alimentado pelo gestor, à mão. São fontes diferentes,
públicos diferentes e cadências diferentes: um muda a cada minuto, o outro a
cada mês.

ESTADO ATUAL
------------
As duas telas estão em branco de propósito. O ambiente foi criado primeiro para
a navegação, a URL e a permissão ficarem prontas e testadas antes de existir
qualquer número — e não o contrário, que é como se acaba com um formulário
pendurado numa tela que ninguém consegue abrir.
"""

import streamlit as st


def _em_branco(titulo, descricao, itens):
    """Tela ainda sem conteúdo, dizendo o que virá.

    Página vazia de verdade parece erro, e quem abre acha que quebrou. Esta diz
    o que vai morar aqui — enquanto não mora.
    """
    st.markdown(f"### {titulo}")
    st.caption(descricao)
    st.info("Ainda em construção — nada aqui é definitivo.")
    if itens:
        st.markdown("\n".join(f"- {i}" for i in itens))


# A ORDEM DO DONO (19/10): Painel | Visão Geral | Histórico. A Visão Geral
# veio do fim da barra de Gestão para cá, e continua só do dono. 20/10: a
# análise de produtos entra entre a Visão Geral e o Histórico ("eu pedi para
# que esses dados de produtos estivessem na HOME") — também só do dono.
HOME_ABAS = ("📊 Painel", "🧭 Visão Geral", "📈 Produtos", "🗓️ Histórico")
ABA_VISAO, ABA_PRODUTOS, ABA_HISTORICO = HOME_ABAS[1], HOME_ABAS[2], HOME_ABAS[3]
SO_DO_DONO = (ABA_VISAO, ABA_PRODUTOS)


def abas_da_home(usuario_logado=None):
    """As abas que ESTE usuário vê: a Visão Geral é dinheiro da empresa, a
    mesma trava que ela tinha na barra de Gestão (`auth.eh_dono`)."""
    import auth as _auth_h
    if _auth_h.eh_dono(usuario_logado):
        return HOME_ABAS
    return tuple(a for a in HOME_ABAS if a not in SO_DO_DONO)


def pagina_home(usuario_logado=None):
    """A primeira tela de Gestão: os indicadores que resumem o mês.

    E a sub-aba Histórico, mês a mês (dono, 13/10). Só a aba aberta é
    desenhada: o Painel lê o Bling e a BASE DE VENDAS, e o Histórico não pode
    dobrar esse custo a cada clique de quem só quer o mês corrente.
    """
    # A BOLINHA, como as faces do Custo fixo (dono, 15/10): `st.radio`
    # horizontal, e não o botão segmentado.
    # A SUB-ABA VIAJA NO ENDEREÇO, como `secao` e `aba_gf` (27/10): sessão
    # nova (deploy, recarga) sem ela caía sempre no Painel.
    _ops_home = abas_da_home(usuario_logado)
    if "home_aba" not in st.session_state:
        _da_url = str(st.query_params.get("home", "")).strip()
        if _da_url in _ops_home:
            st.session_state["home_aba"] = _da_url
    aba = st.radio("Home", _ops_home, horizontal=True,
                   key="home_aba", label_visibility="collapsed")
    try:
        if st.query_params.get("home") != aba:
            st.query_params["home"] = aba
    except Exception:
        pass
    if aba == ABA_HISTORICO:
        import historico as _hist
        _hist.pagina(usuario_logado)
        return
    if aba == ABA_VISAO:
        import visao_geral as _vg
        _vg.pagina(usuario_logado)
        return
    if aba == ABA_PRODUTOS:
        import produtos_analise as _pa
        _pa.pagina(usuario_logado)
        return
    import home_gestao as _hg
    _hg.pagina(usuario_logado)


# As três faces do custo fixo. Elas viviam como abas irmãs do Financeiro, e
# estava errado: folha e empréstimo SÃO custo fixo, não vizinhos dele. Como
# irmãs, cada uma parecia uma conta separada, e ninguém somava as três para ver
# o custo do mês — que é a única pergunta que importa aqui.
# Os imports moram dentro das funções: cada módulo abre a planilha, e carregar
# isso na importação faria o Studio inteiro esperar pelo Google para desenhar
# qualquer tela.
def _operacional(usuario_logado=None):
    """Água, luz, aluguel, contabilidade — o custo fixo que não é gente.

    E as ASSINATURAS logo abaixo, na mesma tela (dono, 07/10: "colocar abaixo
    de custo fixo dentro da sub aba Operacional"). Eram um pontinho à parte;
    são custo fixo também, e o dono confere os dois juntos.
    """
    import custo_fixo as _cf
    _cf.pagina(usuario_logado, grade="custo_fixo")
    import auth as _auth_op
    if _auth_op.eh_dono(usuario_logado):
        st.markdown("---")
        _abrir_tela("assinaturas_tela", usuario_logado)


def _folha_salarial(usuario_logado=None):
    """Gestores e colaboradores, em duas tabelas e um total só."""
    import folha_salarial as _fs
    _fs.pagina(usuario_logado)


def _nao_operacional(usuario_logado=None):
    """Os empréstimos: sai do caixa, mas não é custo de operar."""
    import nao_operacional as _no
    _no.pagina(usuario_logado)


FACES_DO_CUSTO = {
    "🏢 Operacional": _operacional,
    "👥 Folha salarial": _folha_salarial,
    "🏦 Não operacional": _nao_operacional,
}


def _custo_fixo(usuario_logado=None):
    """Custo fixo, com as três faces atrás de um seletor.

    Rádio e não sub-aba: são três recortes da MESMA coisa, e o rádio diz isso
    — é o mesmo gesto de «Análise coletiva / Análise individual» em Indicadores.
    A escolha vai para a URL para sobreviver ao deploy, igual às abas.
    """
    st.markdown("### 🧱 Custo fixo")

    rotulos = list(FACES_DO_CUSTO)
    chave = "cf_face"
    if chave not in st.session_state:
        da_url = str(st.query_params.get(chave, "")).strip()
        st.session_state[chave] = da_url if da_url in rotulos else rotulos[0]
    escolhido = st.radio("O que você quer ver", rotulos, horizontal=True,
                         key=chave)
    if str(st.query_params.get(chave, "")) != escolhido:
        st.query_params[chave] = escolhido

    st.markdown("---")
    FACES_DO_CUSTO[escolhido](usuario_logado)


def _balanco_headcount(usuario_logado=None):
    """Até quando o aporte cobre o time, e quanto ele rendeu."""
    import headcount as _hc
    _hc.pagina(usuario_logado)


def _ajuste_de_valor(usuario_logado=None):
    """Quando cada valor mudou — o que faz o custo de cada mês ficar certo."""
    import ajustes as _aj
    _aj.pagina(usuario_logado)


# As telas de Financeiro, na ordem em que aparecem. Dicionário no topo do
# módulo, e não montado dentro da função: é a lista que cresce a cada bloco
# novo, e ela precisa estar num lugar só.
def _meta_gastos(usuario_logado=None):
    import meta_gastos_tela as _mgt
    _mgt.pagina(usuario_logado)


def _extratos(usuario_logado=None):
    import extratos_tela as _ext
    _ext.pagina(usuario_logado)


def _finalidades(usuario_logado=None):
    import finalidades_tela as _ft
    _ft.pagina(usuario_logado)


def _cheques(usuario_logado=None):
    """O cheque emitido — que o extrato só conhece no dia em que compensa."""
    import cheques_tela as _cht
    _cht.pagina(usuario_logado)


def _devolucoes(usuario_logado=None):
    """O que voltou: quanto, por quê, de quem foi a culpa e o que está aberto."""
    import devolucoes_tela as _dvt
    _dvt.pagina(usuario_logado)


def _fatura_ml(usuario_logado=None):
    """A fatura do ML: o que foi abatido, o que virou fatura, o que foi pago."""
    import fatura_ml_tela as _fml
    _fml.pagina(usuario_logado)


def _abrir_tela(modulo, usuario_logado=None, funcao="pagina"):
    """Abre a tela de outro módulo. Import tardio, como o resto do arquivo."""
    import importlib
    getattr(importlib.import_module(modulo), funcao)(usuario_logado)


def _lpv_mensal(usuario_logado=None):
    """O LPV do mês — era a aba «Financeiro» do ambiente Indicadores.

    Dono, 30/09: "está no ambiente Indicadores, mudar o nome para LPV Mensal".
    Dois «Financeiro» em ambientes diferentes é a Forma 5 desta base: o mesmo
    rótulo para duas perguntas, e quem procura um acha o outro.
    """
    _abrir_tela("financeiro", usuario_logado, "pagina_financeiro")


def _faturas(usuario_logado=None):
    """As faturas dos cartões: anexar e ver o cartão do mês.

    Pedido do dono, 06/10: "quero que possa anexar aqui e visualizar as
    informações dos cartões nessa aba". Era um aviso sem campo nenhum, e
    quem procurava a fatura em Faturas não achava onde anexar. A tela mora
    em `extratos_tela.pagina_faturas`, com a mesma leitura de Conta corrente.
    """
    _abrir_tela("extratos_tela", usuario_logado, "pagina_faturas")


def _com_pontinhos(opcoes, chave, usuario_logado=None):
    """Desenha os «pontinhos» (o rádio) e só a tela escolhida.

    Rádio e não sub-aba porque são recortes da MESMA pergunta — é o mesmo
    gesto que o Custo fixo já usava para as três faces dele. A escolha vai
    para a URL pelo mesmo motivo das abas: o session_state morre quando o
    Railway reinicia, e sem isso a pessoa volta para o primeiro pontinho a
    cada deploy.
    """
    rotulos = list(opcoes)
    if chave not in st.session_state:
        _da_url = str(st.query_params.get(chave, "")).strip()
        st.session_state[chave] = _da_url if _da_url in rotulos else rotulos[0]
    escolhido = st.radio("O que você quer ver", rotulos, horizontal=True,
                         key=chave)
    if str(st.query_params.get(chave, "")) != escolhido:
        st.query_params[chave] = escolhido
    st.markdown("---")
    opcoes[escolhido](usuario_logado)


# ─────────────────────────────────────────────────────────────────────────
# A ARVORE DO FINANCEIRO, COMO O DONO DESENHOU (30/09)
#
# Sao QUATRO niveis, e o dono nomeou cada um:
#
#   AMBIENTE   Gestao, Indicadores, Operacao        (os tres botoes de cima)
#   ABA        Home, Financeiro, Operacional, ...   (a fileira seguinte)
#   SUB-ABA    Custos fixos, Extratos, Cheques, ... (a terceira fileira)
#   PONTINHOS  Operacional, Folha salarial, ...     (as bolinhas dentro)
#
# O que mudou aqui: cinco telas que eram ABA ou SUB-ABA viraram PONTINHO
# dentro de "Custos fixos" — Balanco headcount, Reserva, Assinaturas, LPV
# Mensal e Ajuste de valor. Elas respondem a mesma pergunta ("o que sai todo
# mes independente de vender"), e estavam espalhadas em tres niveis
# diferentes.
#
# Devolucoes saiu do Financeiro: virou sub-aba da aba OPERACIONAL, junto de
# Quebras e Estoque. Finalidades virou pontinho dentro de Extratos.
# AS TRES FACES VEM DE `FACES_DO_CUSTO`, E NAO DE UMA COPIA DELAS.
# Copiar os rotulos aqui seria a Forma 5: alguem renomeia uma face la e os
# dois dicionarios passam a discordar.
_PONTINHOS_CUSTO_FIXO = dict(FACES_DO_CUSTO)
_PONTINHOS_CUSTO_FIXO.update({
    "🧮 Balanço headcount":  _balanco_headcount,
    # A Reserva saiu daqui em 05/10: ela é a parte de baixo do Balanço
    # headcount, com "Aportes e saldos" dentro dela (pedido do dono).
    # Assinaturas saiu daqui em 07/10: mora embaixo do Custo fixo, no
    # pontinho Operacional (`_operacional`).
    "💰 LPV Mensal":         _lpv_mensal,
    "📈 Ajuste de valor":    _ajuste_de_valor,
})

_PONTINHOS_EXTRATOS = {
    "🏦 Conta corrente": _extratos,
    "🧾 Faturas":        _faturas,
    "🏷️ Finalidades":    _finalidades,
}

SUBTELAS = {
    # Dono, 07/10: "na aba Financeiro, antes de Custo fixo, um campo chamado
    # Resumo Mensal".
    "📊 Resumo Mensal": lambda u: _abrir_tela("resumo_mensal", u),
    "🧱 Custos fixos": lambda u: _com_pontinhos(
        _PONTINHOS_CUSTO_FIXO, "fin_cf", u),
    "💳 Extratos": lambda u: _com_pontinhos(
        _PONTINHOS_EXTRATOS, "fin_ext", u),
    "🧾 Cheques": _cheques,
    # Dono, 13/10: uma aba para anexar os boletos de cobrança (mercadoria).
    "🧾 Boletos": lambda u: _abrir_tela("boletos_tela", u),
    "🛒 ADS-Cross": _fatura_ml,
    "🎯 Meta de gastos": _meta_gastos,
    # Dono, 27/10: quanto o Studio custa, por serviço, ferramenta e pessoa.
    "💸 Custos do Studio": lambda u: _abrir_tela("custos_studio", u),
    # Dono, 30/10: salário pelo ponto (dia 30) e metas (5º dia útil).
    "🧮 Apuração do mês": lambda u: _abrir_tela("folha_tela", u),
    # Dono, 12/11: o dinheiro a liberar no Mercado Pago das quatro contas.
    "💰 A liberar (MP)": lambda u: _abrir_tela("mp_tela", u),
}


# ─────────────────────────────────────────────────────────────────────────
# ABA OPERACIONAL — nova, pedida pelo dono em 30/09
#
# Devolucoes saiu do Financeiro e veio para ca. Faz sentido: ela nao e
# dinheiro PLANEJADO (que e a pergunta do Financeiro), e sim coisa que
# aconteceu com a mercadoria — a mesma familia de Quebras e Estoque.
#
# QUEBRAS SAIU DAQUI (dono, 25/11: «se já tem quebra no campo de estoque não
# precisa ter nas opções do operacional»). Era só o aviso de tela por fazer;
# a quebra mora em Estoque › Quebra · Descarte · Devolução. Link antigo com
# «💔 Quebras» na URL cai na primeira aba (`app._navegar`).
def _estoque(usuario_logado=None):
    # Desenhado com o dono em 11/11, seis partes aprovadas uma a uma. A fonte
    # da verdade é o próprio Studio: o cadastro começa do zero, nada vem do
    # Bling ("nada virá do Bling" — dono, 11/11).
    _abrir_tela("estoque_tela", usuario_logado)


SUBTELAS_OPERACIONAL = {
    "🔄 Devoluções": _devolucoes,
    "📦 Estoque":    _estoque,
    # Dono, 25/12: os pedidos a enviar de cada plataforma (Flex e demais) e a
    # ordem de separação para imprimir. Sem trava de dono: é o trabalho da
    # expedição, que também vê este Operacional.
    "🚚 Envios do dia": lambda u: _abrir_tela("envios_do_dia_tela", u),
    # Dono, 20/10: "análise de gargalos não deveria estar no financeiro, ele
    # deveria estar no operacional" — é trabalho da equipe, não dinheiro.
    # A trava de dono continua na própria página (`gargalos_tela.pagina`).
    "🔎 Análise de Gargalos": lambda u: _abrir_tela("gargalos_tela", u),
    # Dono, 28/10: as promoções do ML nas quatro contas, por produto. Dono,
    # 30/12: «Promoções», com Mercado Livre e Shopee dentro (as promoções e
    # cupons da Shopee saíram da aba 🛍️ Shopee). Link antigo: `ABAS_OP_ANTIGAS`.
    "🏷️ Promoções": lambda u: _abrir_tela("promocoes_tela", u),
    # Dono, 17/12: «Excluir anúncios ML» virou «Anúncios» — ML e Shopee num
    # lugar só: Desativação · Reativação · Exclusão (a exclusão de 19/11 é a
    # terceira sub-aba). Trava de dono na própria página.
    "📣 Anúncios": lambda u: _abrir_tela("anuncios_tela", u),
    # Dono, 12/11: nome na Shopee × SKU e ads das duas lojas (as promoções
    # estão em 🏷️ Promoções › Shopee desde 30/12).
    "🛍️ Shopee": lambda u: _abrir_tela("shopee_tela", u),
    # Dono, 01/12: a BASE DE VENDAS preenchida pelas plataformas. Etapa 1:
    # comparar com o que já foi digitado, sem gravar. Trava de dono na tela.
    "🧾 Vendas → BASE": lambda u: _abrir_tela("vendas_base_tela", u),
}


# Aba renomeada → nome novo. Link salvo e sessão aberta na aba antiga caem na
# nova, e não na primeira aba (que parece defeito, e ninguém avisa que é
# renomeação). Escrito ANTES do seletor: depois dele, a chave do widget não
# pode mais ser escrita.
ABAS_OP_ANTIGAS = {"🏷️ Promoções ML": "🏷️ Promoções"}


def _aba_op_renomeada():
    ss = st.session_state
    _u = str(st.query_params.get("aba_op", "")).strip()
    if _u in ABAS_OP_ANTIGAS:
        st.query_params["aba_op"] = ABAS_OP_ANTIGAS[_u]
    for k in ("_nav_aba_op", "_nav_aba_op__widget"):
        if ss.get(k) in ABAS_OP_ANTIGAS:
            ss[k] = ABAS_OP_ANTIGAS[ss[k]]


def pagina_operacional(usuario_logado=None, navegar=None):
    """O que acontece com a mercadoria: devolução e estoque (a quebra está no Estoque)."""
    st.markdown("## 📦 Operacional")
    _aba_op_renomeada()
    if navegar is None:
        next(iter(SUBTELAS_OPERACIONAL.values()))(usuario_logado)
        return
    navegar({rot: (lambda f=fn: f(usuario_logado))
             for rot, fn in SUBTELAS_OPERACIONAL.items()}, "aba_op")


def pagina_financeiro(usuario_logado=None, navegar=None):
    """O dinheiro planejado: custo fixo, aporte, meta de gastos.

    `navegar` é o mesmo seletor de abas do app (`app._navegar`), passado de
    fora em vez de reescrito aqui. Aquela função carrega correções que
    custaram caro — clique na aba já aberta, botão voltar do navegador, tela
    antiga desenhada embaixo da nova — e uma segunda cópia começaria igual e
    terminaria discordando. Sem ele (import solto, teste), desenha a primeira.
    """
    st.markdown("### 💼 Financeiro")
    if navegar is None:
        next(iter(SUBTELAS.values()))(usuario_logado)
        return
    navegar({rot: (lambda f=fn: f(usuario_logado)) for rot, fn in SUBTELAS.items()},
            "sub_fin")
