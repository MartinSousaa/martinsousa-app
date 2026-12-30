"""
explicacao_metas.py — A regra do bônus, escrita uma vez só.

Aqui moram DUAS coisas que precisam concordar sempre:

  1. bonus_percentuais() — a conta que decide quanto entra no salário.
  2. render() — a explicação que a equipe lê na tela.

Estavam separadas antes: a calculadora pagava 5% pela MAXX coletiva e 5% pela
MAXX individual, enquanto a regra combinada é 18% e 12%. Ninguém percebeu
porque a regra não estava escrita em lugar nenhum. Agora a explicação é gerada
a partir das mesmas constantes que a conta usa — mudar uma muda a outra.

A REGRA, em uma frase: o bônus tem duas metades, a do time e a sua, e cada
metade paga o nível MAIS ALTO que foi alcançado — nunca os dois somados.

  Metade do time (60%)        Metade do colaborador (40%)
    Meta MAXX .... 18%          Meta MAXX .... 12%
    Meta mensal .. 12%          Meta mensal ..  8%
    Nenhuma ......  0%          Nenhuma ......  0%

Tudo batido = 18 + 12 = 30%. É por isso que "bater a MAXX sobe de 20% para
30%": a MAXX não se soma à mensal, ela toma o lugar dela.
"""
import streamlit as st

# Quanto cada nível vale, em % do salário base.
PCT_COLETIVO_MENSAL = 12.0
PCT_COLETIVO_MAXX = 18.0
PCT_INDIVIDUAL_MENSAL = 8.0
PCT_INDIVIDUAL_MAXX = 12.0

# Salário só para ilustrar quando a pessoa ainda não digitou o dela.
SALARIO_EXEMPLO = 2000.0

# São DOIS pagamentos separados: o salário fecha no último dia do mês, e o valor
# das metas vem depois, porque o mês precisa terminar para dar para apurar.
DIA_UTIL_PAGAMENTO = 5

# Os nomes que a equipe usa. A tela inteira fala nestes quatro termos — antes
# dizia "a parte do time" e "a parte sua", que ninguem reconhecia.
NOME_COL = "meta coletiva"
NOME_COL_MAXX = "meta coletiva MAXX"
NOME_IND = "meta individual"
NOME_IND_MAXX = "meta individual MAXX"

# Limites dos cinco indicadores. Moram aqui, junto da explicacao que os
# descreve, para que mudar um numero mude tambem o texto que a equipe le.
#
# O texto da ociosidade dizia "INTERROMPIDO ou PENDENTE nao conta como
# atividade", e PENDENTE nao esta em LABELS_INTERRUPCAO (placar_core.py:432):
# na pratica ele conta. Das duas respostas para a mesma pergunta, corrigiu-se
# a que nao mexe em numero nenhum — o texto. Mudar a REGRA faria a ociosidade
# de quem tem cartao pendente subir de um dia para o outro, e isso e decisao
# do dono, nao conserto de divergencia.
OCIO_META_NORMAL = 10
OCIO_META_MAXX = 5
EXEC_META_NORMAL = 80
EXEC_META_MAXX = 90

# Condicoes de ENTRADA na meta do time. Nao sao um nivel de bonus: sao a porta.
# Quem nao contribuiu o minimo, ou passou das advertencias, nao entra na meta
# coletiva ainda que o time feche. Os valores reais vem da configuracao do mes;
# estes sao so o padrao de quem chama render() sem passar nada.
MIN_CONTRIB_NORMAL = 80
MIN_CONTRIB_MAXX = 100
MAX_ADV_NORMAL = 2
MAX_ADV_MAXX = 1
# FALTA/ATRASO NÃO JUSTIFICÁVEL (dono, 11/12). Teto por mês: 1 na normal (a
# 2ª já tira a meta) e 0 na MAXX (a 1ª já tira). Alterável na Configuração de
# Metas; aqui ficam só os padrões, para a explicação não ficar sem número
# quando o mês ainda não foi configurado.
MAX_FALTAS_NJ_NORMAL = 1
MAX_FALTAS_NJ_MAXX = 0


def bonus_percentuais(col_mensal, col_maxx, ind_mensal, ind_maxx):
    """Quanto o salário aumenta, em pontos percentuais.

    Devolve (pct_time, pct_seu). Cada metade paga o nível mais alto alcançado:
    quem bate a MAXX recebe a MAXX no lugar da mensal, não as duas.
    """
    pct_time = (PCT_COLETIVO_MAXX if col_maxx
                else PCT_COLETIVO_MENSAL if col_mensal else 0.0)
    pct_seu = (PCT_INDIVIDUAL_MAXX if ind_maxx
               else PCT_INDIVIDUAL_MENSAL if ind_mensal else 0.0)
    return pct_time, pct_seu


# Os cenários possíveis, do pior para o melhor. (o time fez, você fez)
#
# Duas coisas diferentes, que a tabela misturava:
#
#   ENTRAR na meta do time olha só a PONTUAÇÃO — MIN_CONTRIB_NORMAL da meta
#   individual de pontos para a coletiva, MIN_CONTRIB_MAXX para a MAXX.
#   BATER a meta individual é outra conta, com todos os critérios dela:
#   pontuação, ociosidade, tempo de execução, tolerâncias e atrasos.
#
# Por isso dá para entrar na coletiva MAXX — 100% dos pontos — e ainda assim
# não bater a própria meta individual, por ociosidade ou atraso. As duas
# colunas da tabela são independentes de propósito.
#
# A linha do time que fecha e da pessoa que fica de fora é a mais importante
# daqui: é o caso que a regra criou, e o único em que alguém vê o time
# comemorar sem receber por isso.
CENARIOS = [
    (False, False, False, False,
     "Time não bateu", "Você não bateu"),
    (False, False, False, False,
     f"Time bateu, mas você fez menos de {MIN_CONTRIB_NORMAL}% dos seus pontos",
     "Fora da meta do time"),
    (True,  False, False, False,
     f"Time bateu · você com {MIN_CONTRIB_NORMAL}%+ dos seus pontos",
     "Você não bateu a sua"),
    (False, False, True,  False,
     "Time não bateu", "Você bateu a individual"),
    (True,  False, True,  False,
     f"Time bateu · você com {MIN_CONTRIB_NORMAL}%+ dos seus pontos",
     "Você bateu a individual"),
    (True,  False, False, False,
     f"Time bateu a MAXX · você entre {MIN_CONTRIB_NORMAL}% e 99% dos pontos",
     "Você não bateu a sua"),
    (True,  True,  False, False,
     f"Time bateu a MAXX · você com {MIN_CONTRIB_MAXX}% dos seus pontos",
     "Você não bateu a sua"),
    (True,  False, True,  True,
     f"Time bateu · você com {MIN_CONTRIB_NORMAL}%+ dos seus pontos",
     "Você bateu a individual MAXX"),
    (True,  True,  True,  True,
     f"Time bateu a MAXX · você com {MIN_CONTRIB_MAXX}% dos seus pontos",
     "Você bateu a individual MAXX"),
]


def _reais(v):
    return f"R$ {v:,.2f}".replace(",", "@").replace(".", ",").replace("@", ".")


def _linha_meta(emoji, nome, pct, cor):
    return (f'<div style="display:flex;align-items:baseline;gap:9px;'
            f'margin-bottom:6px;">'
            f'<span style="font-size:20px;font-weight:800;color:{cor};'
            f'min-width:60px;">+{pct:.0f}%</span>'
            f'<span style="font-size:14px;color:var(--ms-texto);">'
            f'{emoji} <b>{nome}</b></span></div>')


def _bloco_nivel(titulo, subtitulo, cor, nome_col, pct_col, nome_ind, pct_ind):
    """Um nivel de meta: as duas metas que o compoem e quanto elas somam.

    Antes os quadros eram divididos por DONO (metas do time / metas suas), e o
    total de cada nivel — 20% no mes, 30% na MAXX — nao aparecia em lugar nenhum.
    """
    total = pct_col + pct_ind
    return (
        f'<div style="flex:1;min-width:260px;background:var(--ms-metric-bg);'
        f'border:1px solid {cor}55;border-left:4px solid {cor};border-radius:10px;'
        f'padding:14px 16px;">'
        f'<div style="font-size:15px;font-weight:700;color:{cor};margin-bottom:2px;">'
        f'{titulo}</div>'
        f'<div style="font-size:12px;color:var(--ms-texto-sec);margin-bottom:11px;">'
        f'{subtitulo}</div>'
        + _linha_meta("🤝", nome_col, pct_col, cor)
        + _linha_meta("🙋", nome_ind, pct_ind, cor)
        + f'<div style="border-top:1px solid var(--ms-divisor);margin-top:10px;'
        f'padding-top:9px;display:flex;align-items:baseline;gap:9px;">'
        f'<span style="font-size:24px;font-weight:800;color:{cor};'
        f'min-width:60px;">+{total:.0f}%</span>'
        f'<span style="font-size:13px;color:var(--ms-texto);">'
        f'se bater <b>as duas</b></span></div>'
        f'</div>'
    )


def _topico(emoji, titulo, o_que, como, cor):
    return (
        f'<div style="border-left:3px solid {cor};padding:2px 0 2px 12px;'
        f'margin-bottom:14px;">'
        f'<div style="font-size:14px;font-weight:700;color:{cor};'
        f'margin-bottom:3px;">{emoji} {titulo}</div>'
        f'<div style="font-size:14px;line-height:1.6;color:var(--ms-texto);">'
        f'{o_que}</div>'
        f'<div style="font-size:13px;line-height:1.6;'
        f'color:var(--ms-texto-sec);margin-top:4px;">{como}</div></div>')


def _folga_escrita(minutos):
    """A folga do dia em palavra: "1h" quando fecha a hora, "45 min" quando nao.

    Pura. Existe porque a folga virou configuravel: escrever "{x}h" fixo
    mostrava "1h" para 90 minutos, e o texto passaria a mentir no dia em que o
    gestor mudasse o numero.
    """
    m = int(round(float(minutos or 0)))
    if m and m % 60 == 0:
        return f"{m // 60}h"
    return f"{m} min"


def _explicar_indicadores(mc_n=None, mc_x=None, ad_n=None, ad_x=None,
                          nj_n=None, nj_x=None, folga_min=None):
    """O que cada indicador mede e como e contado, em duas linhas cada.

    Os numeros vem das constantes de verdade — as folgas sao lidas do
    placar_core, que e quem mede. Texto e calculo nao tem como discordar.
    """
    # A OCIOSIDADE NAO TEM MINUTO NO TEXTO (dono, 30/12): desde 2027 o tempo
    # parado gasta de um balde do dia, e o tamanho dele nao se publica para a
    # equipe — ela ve a meta e o "% acima". `folga_min` fica na assinatura
    # porque as telas ainda passam; o texto nao o usa mais.
    try:
        import placar_core as _pc
        f_ent, t_ent = _pc.FOLGA_ENTRADA_MIN, _pc.TOLERANCIA_ENTRADA_MIN
        f_alm, almoco = _pc.FOLGA_ALMOCO_MIN, _pc.ALMOCO_MINUTOS
    except Exception:
        f_ent, t_ent, f_alm, almoco = 5, 10, 5, 60

    _mc_n = MIN_CONTRIB_NORMAL if mc_n is None else int(mc_n)
    _mc_x = MIN_CONTRIB_MAXX if mc_x is None else int(mc_x)
    _ad_n = MAX_ADV_NORMAL if ad_n is None else int(ad_n)
    _ad_x = MAX_ADV_MAXX if ad_x is None else int(ad_x)
    _nj_n = MAX_FALTAS_NJ_NORMAL if nj_n is None else int(nj_n)
    _nj_x = MAX_FALTAS_NJ_MAXX if nj_x is None else int(nj_x)
    # "no máximo 0" não se lê: o que a pessoa precisa entender é que a
    # primeira ocorrência já tira. A frase muda com o número, e não o
    # contrário.
    _nj_frase_n = ("nenhuma — a <b>1ª</b> já tira a meta" if _nj_n == 0
                   else f"no máximo <b>{_nj_n}</b> no mês — a "
                        f"<b>{_nj_n + 1}ª</b> já tira a meta")
    _nj_frase_x = ("nenhuma: a <b>1ª</b> já tira" if _nj_x == 0
                   else f"no máximo <b>{_nj_x}</b>")

    st.markdown(
        '<div style="font-size:16px;font-weight:700;margin:20px 0 8px 0;">'
        '📐 O que cada indicador mede</div>', unsafe_allow_html=True)

    blocos = [
        ("📈", "Pontuação", "#1BAF7A",
         "Os pontos dos cartões que você concluiu.",
         "Cada cartão vale os pontos da coluna dele, e conta no mês em que "
         "foi <b>concluído</b>. É desta conta que sai a sua meta individual — "
         "e é ela que o indicador seguinte cobra."),

        ("🤝", "Participação na meta", "#FFD700",
         f"Quanto da <b>sua</b> meta individual você entregou — é a porta de "
         f"entrada na metade do time.",
         f"Entregar pelo menos <b>{_mc_n}%</b> da sua meta individual para "
         f"entrar na {NOME_COL}, e <b>{_mc_x}%</b> para entrar na "
         f"{NOME_COL_MAXX}. Não é um nível de bônus: é a condição para receber "
         f"a metade do time. Quem não chega nela fica de fora daquele mês "
         f"ainda que o time feche a meta."),

        ("🚫", "Advertências", "#E34948",
         "Ocorrências disciplinares lançadas pelo gestor no mês.",
         f"No máximo <b>{_ad_n}</b> para seguir na {NOME_COL} e <b>{_ad_x}</b> "
         f"para seguir na {NOME_COL_MAXX}. Vale para uso de celular, falta ou "
         f"atraso excessivo injustificado ou sem aviso prévio. A escada é: "
         f"<b>1ª</b> advertência verbal · <b>2ª</b> um dia advertido em casa, "
         f"perdendo a remuneração do dia e do domingo conforme a lei "
         f"trabalhista · <b>3ª</b> no mesmo mês repete o dia em casa e perde o "
         f"domingo."),

        ("🚷", "Falta/Atraso não justificável", "#C0392B",
         "Falta ou atraso sem um motivo previsto — e quem decide é o gestor.",
         "Justificável é o que tem comprovação e está previsto em lei ou na "
         "política da empresa: atestado médico, consulta marcada, acidente, "
         "falecimento de familiar e situações equivalentes. O que não se "
         "enquadra entra aqui. O <b>atraso</b> não justificável pode ser "
         "lançado como uma ocorrência deste indicador, pela mesma régua da "
         f"falta. Na {NOME_IND}: {_nj_frase_n}. Na {NOME_IND_MAXX}: "
         f"{_nj_frase_x}. A contagem é do mês e zera quando o mês vira — não "
         "há como compensar dentro dele. Achou que uma ocorrência foi "
         "lançada por engano, fale com o gestor."),

        ("⏱️", "Ociosidade", "#4A90D9",
         "Tempo do seu dia <b>sem nenhum cartão EM ANDAMENTO</b> no seu nome.",
         "Todo minuto parado conta, desde o primeiro: ao chegar, a cada troca "
         "de cartão e na volta do almoço. Cartão <b>INTERROMPIDO</b> ou com "
         "<b>FIM DE EXPEDIENTE</b> não conta como atividade. Meta de "
         f"ociosidade: {OCIO_META_NORMAL}% ({OCIO_META_MAXX}% na MAXX)."),

        ("⚡", "Tempo de execução", "#EDA100",
         "Quantos dos seus cartões ficaram dentro do tempo previsto.",
         "O tempo é medido pela etiqueta EM ANDAMENTO e comparado com o "
         f"estimado da coluna. Meta: {EXEC_META_NORMAL}% dos cartões dentro "
         f"({EXEC_META_MAXX}% na MAXX)."),

        ("🕐", "Tolerâncias", "#8E7CC3",
         "Os atrasos pequenos na entrada.",
         f"Até {f_ent} min depois do seu horário não conta nada. De {f_ent} a "
         f"{t_ent} min gasta uma tolerância. Quem entra 09:00: livre até "
         f"09:05, tolerância até 09:10."),

        ("⏰", "Atrasos", "#E34948",
         "Os atrasos que pesam na meta.",
         f"Entrada: passou de {t_ent} min (09:11 para quem entra 09:00). "
         f"Almoço: passou de {almoco + f_alm} min fora — aqui não há "
         f"tolerância. Os dois contam separado."),
    ]
    st.markdown("".join(
        _topico(emoji, titulo, o_que, como, cor)
        for emoji, titulo, cor, o_que, como in blocos
    ), unsafe_allow_html=True)


def render(expandido=True, chave_salario="expl_salario",
           min_contrib_n=None, min_contrib_x=None,
           max_adv_n=None, max_adv_x=None,
           max_nj_n=None, max_nj_x=None, folga_min=None):
    """Painel didático: como as metas viram dinheiro no salário.

    A tabela usa o salário que a própria pessoa digita. Sem isso a explicação
    ficava abstrata: percentual não diz nada até virar reais na conta de quem
    está lendo.
    """
    with st.expander("📘 Como as metas viram dinheiro no seu salário — leia aqui",
                     expanded=expandido):

        st.markdown(
            '<div style="font-size:16px;line-height:1.7;margin-bottom:4px;">'
            'Todo mês o seu salário <b>pode aumentar</b>.<br>'
            'Existem <b>quatro metas</b>, e cada uma vale um valor diferente. '
            'Duas são do <b>time inteiro</b> e duas são <b>só suas</b>.'
            '</div>', unsafe_allow_html=True)

        st.markdown(
            '<div style="display:flex;gap:14px;flex-wrap:wrap;margin:14px 0;">'
            + _bloco_nivel(
                f"📗 Metas do mês — até +{PCT_COLETIVO_MENSAL + PCT_INDIVIDUAL_MENSAL:.0f}%",
                "O primeiro nível. São as metas normais do mês.",
                "#1BAF7A",
                NOME_COL, PCT_COLETIVO_MENSAL,
                NOME_IND, PCT_INDIVIDUAL_MENSAL)
            + _bloco_nivel(
                f"⭐ Metas MAXX — até +{PCT_COLETIVO_MAXX + PCT_INDIVIDUAL_MAXX:.0f}%",
                "O nível mais alto. São metas maiores e pagam mais.",
                "#EDA100",
                NOME_COL_MAXX, PCT_COLETIVO_MAXX,
                NOME_IND_MAXX, PCT_INDIVIDUAL_MAXX)
            + '</div>', unsafe_allow_html=True)

        st.markdown(
            '<div style="background:#EDA10018;border:1px solid #EDA10055;'
            'border-radius:10px;padding:12px 16px;font-size:15px;line-height:1.7;">'
            '⚠️ <b>A regra mais importante de todas:</b><br>'
            'Os dois quadros acima <b>não somam</b> entre si. '
            f'Ninguém recebe {PCT_COLETIVO_MENSAL + PCT_INDIVIDUAL_MENSAL:.0f}% '
            f'+ {PCT_COLETIVO_MAXX + PCT_INDIVIDUAL_MAXX:.0f}%.<br>'
            'Quando uma meta MAXX é batida, ela <b>toma o lugar</b> da meta '
            'normal correspondente:<br>'
            f'<span style="color:var(--ms-texto-sec);">• Bateu a '
            f'<b>{NOME_COL_MAXX}</b>? Vale {PCT_COLETIVO_MAXX:.0f}% no lugar dos '
            f'{PCT_COLETIVO_MENSAL:.0f}% da {NOME_COL}.<br>'
            f'• Bateu a <b>{NOME_IND_MAXX}</b>? Vale {PCT_INDIVIDUAL_MAXX:.0f}% no '
            f'lugar dos {PCT_INDIVIDUAL_MENSAL:.0f}% da {NOME_IND}.</span><br>'
            'Mas uma meta <b>do time</b> e uma meta <b>sua</b> sempre somam entre '
            'si — inclusive de níveis diferentes. Dá para bater a '
            f'{NOME_COL} e a {NOME_IND_MAXX} no mesmo mês.'
            '</div>', unsafe_allow_html=True)

        # A porta antes do bonus. Vem depois da regra dos niveis de proposito:
        # so faz sentido depois que a pessoa entendeu o que a meta do time paga.
        _mc_n = MIN_CONTRIB_NORMAL if min_contrib_n is None else int(min_contrib_n)
        _mc_x = MIN_CONTRIB_MAXX if min_contrib_x is None else int(min_contrib_x)
        _ad_n = MAX_ADV_NORMAL if max_adv_n is None else int(max_adv_n)
        _ad_x = MAX_ADV_MAXX if max_adv_x is None else int(max_adv_x)
        st.markdown(
            '<div style="background:#E3494812;border:1px solid #E3494855;'
            'border-radius:10px;padding:12px 16px;font-size:15px;line-height:1.7;'
            'margin-top:12px;">'
            '🚪 <b>Para receber pela meta do time, é preciso ter entrado nela.</b><br>'
            'Bater a meta coletiva é do time. <b>Entrar</b> nela é de cada um — '
            'são duas condições, e as duas valem por mês:<br>'
            '<span style="color:var(--ms-texto-sec);">'
            f'• <b>Contribuição:</b> entregar pelo menos <b>{_mc_n}%</b> da sua '
            f'meta individual para entrar na {NOME_COL}, e <b>{_mc_x}%</b> para '
            f'entrar na {NOME_COL_MAXX}.<br>'
            f'• <b>Advertências:</b> no máximo <b>{_ad_n}</b> para seguir na '
            f'{NOME_COL} e <b>{_ad_x}</b> para seguir na {NOME_COL_MAXX}. '
            'Advertência é disciplinar: uso de celular, falta ou atraso '
            'excessivo injustificado ou sem aviso prévio.</span><br>'
            'Quem fica de fora por um desses dois motivos <b>não recebe a metade '
            'do time</b> naquele mês. A sua metade continua sendo do seu próprio '
            'resultado.'
            '</div>', unsafe_allow_html=True)

        st.markdown(
            '<div style="font-size:16px;font-weight:700;margin:18px 0 2px 0;">'
            '💰 Veja a conta com o SEU salário</div>', unsafe_allow_html=True)
        # O botao nao "salva" nada — o valor ja vale assim que o campo perde o
        # foco. Ele existe porque campo de digitacao so confirma quando se
        # clica fora dele, e clicar fora e um gesto que ninguem sabe que
        # precisa dar: a pessoa digitava o salario, a tabela nao mudava, e a
        # conclusao era que a tela travou. Clicar aqui e a mesma confirmacao,
        # visivel.
        _cs, _cb = st.columns([3, 1])
        salario = _cs.number_input(
            "Digite aqui o seu salário base:",
            min_value=0.0, value=0.0, step=100.0, format="%.2f",
            key=chave_salario,
            help="Fica só no seu navegador, ninguém mais vê.")
        _cb.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        _cb.button("✅ Confirmar", key=f"{chave_salario}_ok",
                   use_container_width=True)
        _proprio = salario > 0
        _base = salario if _proprio else SALARIO_EXEMPLO
        if not _proprio:
            st.caption(f"Enquanto você não digitar, a tabela mostra um exemplo "
                       f"com {_reais(SALARIO_EXEMPLO)}.")

        linhas = ""
        for i, (cm, cx, im, ix, txt_time, txt_voce) in enumerate(CENARIOS):
            p_time, p_seu = bonus_percentuais(cm, cx, im, ix)
            total_pct = p_time + p_seu
            ganho = _base * total_pct / 100
            recebe = _base + ganho
            cor = ("#1BAF7A" if total_pct >= 30 else
                   "#EDA100" if total_pct >= 20 else
                   "var(--ms-texto)" if total_pct > 0 else "var(--ms-texto-sec)")
            fundo = "background:var(--ms-metric-bg);" if i % 2 else ""
            linhas += (
                f'<tr style="{fundo}">'
                f'<td style="padding:9px 12px;font-size:14px;">{txt_time}</td>'
                f'<td style="padding:9px 12px;font-size:14px;">{txt_voce}</td>'
                f'<td style="padding:9px 12px;font-size:15px;font-weight:700;'
                f'color:{cor};text-align:center;white-space:nowrap;">'
                f'{"+" if total_pct else ""}{total_pct:.0f}%</td>'
                f'<td style="padding:9px 12px;font-size:14px;color:var(--ms-texto-sec);'
                f'text-align:right;white-space:nowrap;">'
                f'{"+ " + _reais(ganho) if ganho else "—"}</td>'
                f'<td style="padding:9px 12px;font-size:15px;font-weight:700;'
                f'color:{cor};text-align:right;white-space:nowrap;">{_reais(recebe)}</td>'
                f'</tr>')

        st.markdown(
            '<div style="overflow-x:auto;">'
            '<table style="width:100%;border-collapse:collapse;'
            'border:1px solid var(--ms-metric-bd);border-radius:10px;overflow:hidden;">'
            '<thead><tr style="background:var(--ms-metric-bg);">'
            '<th style="padding:10px 12px;font-size:11px;text-transform:uppercase;'
            'text-align:left;color:var(--ms-texto-sec);">🤝 Meta coletiva</th>'
            '<th style="padding:10px 12px;font-size:11px;text-transform:uppercase;'
            'text-align:left;color:var(--ms-texto-sec);">🙋 Meta individual</th>'
            '<th style="padding:10px 12px;font-size:11px;text-transform:uppercase;'
            'text-align:center;color:var(--ms-texto-sec);">Aumento</th>'
            '<th style="padding:10px 12px;font-size:11px;text-transform:uppercase;'
            'text-align:right;color:var(--ms-texto-sec);">A mais</th>'
            '<th style="padding:10px 12px;font-size:11px;text-transform:uppercase;'
            'text-align:right;color:var(--ms-texto-sec);">Você recebe</th>'
            '</tr></thead><tbody>' + linhas + '</tbody></table></div>',
            unsafe_allow_html=True)

        # A tabela sozinha diz "bateu a coletiva, recebe 12%", e desde que a
        # entrada passou a ser cobrada isso vale so para quem entrou. Sem esta
        # linha, quem le a tabela conta com um dinheiro que pode nao vir.
        st.markdown(
            f'<div style="font-size:13.5px;line-height:1.7;margin-top:8px;'
            f'color:var(--ms-texto-sec);">'
            f'⚠️ A coluna <b>🤝 Meta coletiva</b> acima só entra na sua conta '
            f'se você tiver <b>entrado</b> na meta do time naquele mês, e a '
            f'entrada olha a sua <b>pontuação</b>: fazer <b>{_mc_n}%</b> dos '
            f'seus pontos para a {NOME_COL} e <b>{_mc_x}%</b> para a '
            f'{NOME_COL_MAXX}, com no máximo <b>{_ad_n}</b> advertência(s) '
            f'(<b>{_ad_x}</b> para a MAXX). Ficou de fora, essa metade vale '
            f'<b>0%</b> e sobra só a coluna <b>🙋 Meta individual</b>.<br>'
            f'Entrar na meta do time e <b>bater a sua meta individual</b> são '
            f'coisas diferentes: a entrada cobra só os pontos, e a meta '
            f'individual cobra também ociosidade, tempo de execução, '
            f'tolerâncias e atrasos. Dá para entrar na do time com '
            f'{_mc_x}% dos pontos e mesmo assim não bater a sua.'
            f'</div>', unsafe_allow_html=True)

        st.markdown(
            '<div style="font-size:15px;line-height:1.8;margin-top:16px;">'
            '<b>Resumindo:</b><br>'
            f'1️⃣ Se o time bater a <b>{NOME_COL}</b> <b>e você tiver feito '
            f'{_mc_n}% dos seus pontos</b>, você ganha '
            f'<b>+{PCT_COLETIVO_MENSAL:.0f}%</b> — não precisa bater a sua '
            f'meta individual inteira, mas os {_mc_n}% de pontos são '
            f'obrigatórios.<br>'
            f'2️⃣ Se você bater a sua <b>{NOME_IND}</b>, você ganha '
            f'<b>+{PCT_INDIVIDUAL_MENSAL:.0f}%</b> — mesmo que o time não bata a dele.<br>'
            f'3️⃣ A <b>{NOME_COL_MAXX}</b> paga <b>+{PCT_COLETIVO_MAXX:.0f}%</b> '
            f'e exige <b>{_mc_x}% dos seus pontos</b> para você entrar nela; '
            f'a <b>{NOME_IND_MAXX}</b> paga <b>+{PCT_INDIVIDUAL_MAXX:.0f}%</b>. '
            'As duas entram sempre no lugar da meta normal, nunca além dela.<br>'
            f'4️⃣ O melhor mês possível é <b>{NOME_COL_MAXX}</b> + '
            f'<b>{NOME_IND_MAXX}</b>: '
            f'<b>+{PCT_COLETIVO_MAXX + PCT_INDIVIDUAL_MAXX:.0f}%</b>, que '
            + (f'no seu salário são <b>{_reais(_base * 0.30)} a mais</b>.'
               if _proprio else
               f'num salário de {_reais(SALARIO_EXEMPLO)} são '
               f'<b>{_reais(SALARIO_EXEMPLO * 0.30)} a mais</b>.')
            + '<br>'
            f'5️⃣ Os itens 1 e 3 valem <b>se você tiver entrado</b> na meta do '
            f'time — <b>{_mc_n}%</b> dos seus pontos e no máximo <b>{_ad_n}</b> '
            f'advertência(s); <b>{_mc_x}%</b> e <b>{_ad_x}</b> para a MAXX. '
            f'O item 2 é seu de qualquer jeito: a sua metade nunca depende do '
            f'time nem da entrada.'
            + '</div>', unsafe_allow_html=True)

        st.markdown(
            '<div style="background:var(--ms-metric-bg);'
            'border:1px solid var(--ms-metric-bd);border-left:4px solid #6AA9FF;'
            'border-radius:10px;padding:12px 16px;margin-top:16px;'
            'font-size:15px;line-height:1.7;">'
            '📅 <b>Quando esse dinheiro cai na sua conta</b><br>'
            'São <b>dois pagamentos separados</b>, em datas diferentes.<br><br>'
            '💵 <b>O seu salário</b> cai no <b>último dia do mês</b>, como sempre.<br>'
            '🏆 <b>O valor das metas</b> vem <b>depois</b>, e o motivo é simples: '
            'para saber quanto cada um ganhou, o mês precisa <b>terminar</b> — '
            'só depois disso dá para contar tudo o que foi feito. '
            'Essa contagem se chama <b>apuração</b>.<br>'
            f'Por isso o valor das metas é depositado no '
            f'<b>{DIA_UTIL_PAGAMENTO}º dia útil do mês seguinte</b>.<br><br>'
            '<span style="color:var(--ms-texto-sec);">Exemplo com o mês de '
            '<b>agosto</b>: o salário de agosto cai no <b>último dia de agosto</b>. '
            'O que você fez em agosto é apurado quando agosto acaba, e o valor '
            f'das metas cai no {DIA_UTIL_PAGAMENTO}º dia útil de '
            '<b>setembro</b>.</span>'
            '</div>', unsafe_allow_html=True)

        _explicar_indicadores(_mc_n, _mc_x, _ad_n, _ad_x, max_nj_n, max_nj_x,
                              folga_min)

        st.caption("Mais abaixo, no seu card, a mesma conta aparece com as "
                   "metas que já estão valendo neste mês.")


if __name__ == "__main__":
    # O cabeçalho da tabela do `render` alinhado de verdade (30/10). O
    # Streamlit APAGA a declaração inline que tem `!important` (medido no
    # Chromium): o alinhamento do <th> tem de ser simples, e é a regra geral
    # do app.py que deixou de ser !important para ele valer.
    # A PLANILHA NAO RESPONDE AQUI. `_explicar_indicadores` sem `folga_min`
    # pergunta a folga do mes a configuracao de metas, e auto-teste que vai a
    # planilha de verdade da veredito diferente em cada container
    # (`duplo_planilha`, 15/12).
    import duplo_planilha as _dup_t
    _dup_t.instalar()
    import inspect
    import re
    _fonte = inspect.getsource(render)
    _alins = re.findall(r"text-align:([^;\"']+);color:var\(--ms-texto-sec\);\">", _fonte)
    _ok = len(_alins) >= 3 and "center" in _alins and not any("!important" in a for a in _alins)
    print(("ok    " if _ok else "FALHA ")
          + f"render: cabeçalhos {_alins}, sem !important (o Streamlit apagaria)")
    falhas = 0 if _ok else 1

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)


    # ── A FOLGA DO DIA NO TEXTO (dono, 17/12) ────────────────────────────────
    #
    # A folga virou configuravel: o texto tem de dizer o numero do mes, e nao
    # "1h" fixo. Forma 2 — a guarda mede o TEXTO DESENHADO, nao a frase do
    # codigo.
    ok("a folga escrita fecha a hora quando da, e vira minutos quando nao",
       _folga_escrita(60) == "1h" and _folga_escrita(120) == "2h"
       and _folga_escrita(45) == "45 min" and _folga_escrita(90) == "90 min"
       and _folga_escrita(0) == "0 min")

    _saiu = []

    class _StE:
        def __getattr__(self, nome):
            if nome == "columns":
                return lambda n, **k: [self] * (n if isinstance(n, int) else len(n))
            if nome in ("container", "expander"):
                return lambda *a, **k: self
            return lambda *a, **k: _saiu.append(" ".join(str(x) for x in a))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    _g_e = globals()["st"]
    globals()["st"] = _StE()
    try:
        _saiu.clear()
        _explicar_indicadores(folga_min=90)
        _t90 = " ".join(_saiu)
        _saiu.clear()
        _explicar_indicadores(folga_min=60)
        _t60 = " ".join(_saiu)
    finally:
        globals()["st"] = _g_e
    # NENHUM MINUTO NA OCIOSIDADE (dono, 30/12): o bloco desenhado da
    # ociosidade traz a meta e mais nada de numero — nem a folga, nem as
    # tolerancias. Medido no TEXTO DESENHADO, com duas folgas diferentes.
    import re as _re_oc
    def _bloco_ocio(t):
        _i = t.find("Ociosidade")
        return t[_i:_i + 700] if _i >= 0 else ""
    _b90, _b60 = _bloco_ocio(_t90), _bloco_ocio(_t60)
    ok("o bloco da ociosidade traz a meta de 10% (5% na MAXX)",
       "Meta de ociosidade: 10% (5% na MAXX)" in _b60)
    ok("e nenhum minuto: nem folga, nem tolerancia de 10/5 (com folga 60 ou 90)",
       _b90 and _b60
       and not _re_oc.search(r"\d+\s*(min|h\b)|folga", _b90.split("Meta de ociosidade")[0])
       and not _re_oc.search(r"\d+\s*(min|h\b)|folga", _b60.split("Meta de ociosidade")[0]))

    # ── FALTA/ATRASO NÃO JUSTIFICÁVEL (dono, 11/12) ──────────────────────────
    # "no máximo 0" não se lê. O que a pessoa precisa entender é que a
    # primeira ocorrência já tira — e a frase muda com o número, e não o
    # contrário. Medido no TEXTO DESENHADO, nunca no código.
    _rec = []

    class _StD:
        def markdown(self, x, **k):
            _rec.append(str(x))

        def __getattr__(self, _n):
            return lambda *a, **k: None

    _real = globals()["st"]
    globals()["st"] = _StD()
    try:
        _explicar_indicadores(nj_n=1, nj_x=0)
        _t1 = " ".join(_rec)
        _rec.clear()
        _explicar_indicadores(nj_n=3, nj_x=2)
        _t3 = " ".join(_rec)
    finally:
        globals()["st"] = _real
        _rec.clear()
    ok("o indicador novo é explicado, com o nome que o dono deu",
       "Falta/Atraso não justificável" in _t1)
    ok("teto 0 vira «a 1ª já tira», e não «no máximo 0»",
       "a <b>1ª</b> já tira" in _t1 and "no máximo <b>0</b>" not in _t1)
    ok("teto 1 diz que a 2ª tira; teto 3 diz que a 4ª tira",
       "a <b>2ª</b> já tira a meta" in _t1
       and "a <b>4ª</b> já tira a meta" in _t3)
    ok("o número vem do argumento, e não do padrão do código",
       "no máximo <b>3</b>" in _t3 and "no máximo <b>2</b>" in _t3)
    # OS PADRÕES EXISTEM para o mês que ainda não foi configurado.
    ok("MAX_FALTAS_NJ_NORMAL é 1 e MAX_FALTAS_NJ_MAXX é 0",
       MAX_FALTAS_NJ_NORMAL == 1 and MAX_FALTAS_NJ_MAXX == 0)
    # A EXPLICAÇÃO NÃO CARREGA EXEMPLO DE CASO REAL (dono, 11/12: «pelo amor
    # de Deus, não use esses exemplos, pois são reais internos aqui»).
    ok("a explicação não usa nenhum exemplo de caso interno",
       not any(_x in _t1.lower() for _x in
               ("carro quebr", "irmão", "ajudar os pais", "na estrada")))

    print("\nfalhas:", falhas)
    raise SystemExit(1 if falhas else 0)
