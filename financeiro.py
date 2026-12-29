import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
import pandas as pd
from datetime import date

import planilha as _plan
import rotulos as _rot
# Nome vindo do ambiente: producao usa o padrao, homologacao usa a copia.
PLANILHA_NOME = _plan.nome()
ABA_NOME = "financeiro"

MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
          "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]

REGIMES_TRIBUTARIOS = ["Simples Nacional", "Lucro Presumido", "Lucro Real", "MEI"]

COLUNAS = ["ano", "mes", "lpv", "regime_tributario", "aliquota"]


def _crono(rotulo, seg, detalhe=""):
    """Registra quanto custou uma ida a planilha. Nunca derruba a leitura."""
    try:
        import cronometro
        cronometro.marcar(rotulo, seg, detalhe)
    except Exception:
        pass


def parse_numero_br(texto):
    """Converte texto colado (com virgula ou ponto decimal, com ou sem
    separador de milhar) em float. Retorna None se vazio/invalido."""
    if texto is None:
        return None
    texto = str(texto).strip().replace("R$", "").replace(" ", "")
    if not texto:
        return None
    if "," in texto and "." in texto:
        # assume ponto = milhar, virgula = decimal (padrao BR: 1.234,56)
        texto = texto.replace(".", "").replace(",", ".")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return None


def formatar_br(valor, casas=2):
    """Formata numero pro padrao brasileiro (1.234.567,89), com separador
    de milhar de verdade."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    txt = f"{valor:,.{casas}f}"
    return txt.replace(",", "X").replace(".", ",").replace("X", ".")


# ── CONEXAO COM A PLANILHA ──────────────────────────────────────────────────

# Reutiliza a conexao entre reruns. Sem isso cada chamada refazia
# from_service_account_info + gspread.authorize + open() + worksheet() —
# quatro idas a rede antes de ler o primeiro dado, por modulo, a cada rerun.
def _cliente():
    """Cliente gspread compartilhado (ver sheets.py).

    Era um bloco proprio de credencial + authorize, identico em nove
    modulos: nove trocas de token por processo, todas no cold start.
    """
    import sheets as _sh
    return _sh.cliente()

@st.cache_resource
def _aba():
    # A planilha e aberta uma vez por processo em sheets.py. Aqui cada
    # modulo abria a sua, e abrir por nome custa uma varredura do Drive.
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet(ABA_NOME)
    except gspread.exceptions.WorksheetNotFound:
        aba = planilha.add_worksheet(title=ABA_NOME, rows=500, cols=len(COLUNAS))
        aba.append_row(COLUNAS, value_input_option="RAW")
        return aba


@__import__("pre_leitura").copia(600)
def carregar_dados():
    """Le todos os dados da planilha. Cache de 60s pra nao bater na API
    do Google toda hora que a tela recarrega."""
    aba = _aba()
    import time as _t_crono
    _t0_crono = _t_crono.perf_counter()
    registros = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
    _crono("Planilha: financeiro", _t_crono.perf_counter() - _t0_crono,
           f"{len(registros)} linhas")
    df = pd.DataFrame(registros)
    if df.empty:
        df = pd.DataFrame(columns=COLUNAS)
        return df
    df.columns = [str(c).strip().lower() for c in df.columns]
    for col in ["ano", "mes", "lpv", "aliquota"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def salvar_ano(ano, regime, aliquota, lpv_meses):
    """Grava (atualiza ou cria) as 12 linhas de um ano na planilha.
    lpv_meses: lista de 12 valores (mes 1 a 12), cada um o LPV informado
    manualmente (ou None se nao preenchido)."""
    aba = _aba()
    valores_existentes = aba.get_all_values()

    if not valores_existentes:
        aba.append_row(COLUNAS, value_input_option="RAW")
        valores_existentes = [COLUNAS]

    linhas_existentes = valores_existentes[1:] if len(valores_existentes) > 1 else []
    mapa_linha = {}
    for i, linha in enumerate(linhas_existentes):
        if len(linha) >= 2 and linha[0] and linha[1]:
            try:
                chave = (int(float(linha[0])), int(float(linha[1])))
                mapa_linha[chave] = i + 2
            except ValueError:
                pass

    for mes_num, lpv_valor in enumerate(lpv_meses, start=1):
        linha_valores = [
            ano, mes_num,
            lpv_valor if lpv_valor else "",
            regime or "",
            aliquota if aliquota else "",
        ]
        chave = (ano, mes_num)
        if chave in mapa_linha:
            num_linha = mapa_linha[chave]
            aba.update(f"A{num_linha}:E{num_linha}", [linha_valores], value_input_option="RAW")
        else:
            aba.append_row(linha_valores, value_input_option="RAW")

    carregar_dados.clear()


# ── CALCULOS ─────────────────────────────────────────────────────────────────

def _hoje_br():
    """A data de Brasília: `date.today()` no container vira amanhã às 21h."""
    import lancamentos as _lan
    from datetime import datetime as _dt_h
    return _dt_h.now(_lan.FUSO).date()


def lpv_calculado_recente(hoje=None):
    """(lpv, ano, mes) do último mês FECHADO que o Studio calculou. Ou None.

    LPV = (custo fixo + folha da gerência + assinaturas + não operacional)
    ÷ vendas do mês (`lpv_mensal.lpv`, DIN FINANÇAS!Y53 da planilha do dono).
    O mês corrente fica de fora: as vendas dele ainda não estão na BASE DE
    VENDAS. Procura no ano corrente e no anterior (janeiro olha dezembro).
    Falha de leitura vira None — quem chama cai no digitado, e a Viabilidade
    não fica sem LPV.
    """
    hoje = hoje or _hoje_br()
    try:
        import lpv_mensal as _lm
        for ano in (hoje.year, hoje.year - 1):
            meses, _erro = _lm.lpv_do_ano(ano)
            for m in range(12, 0, -1):
                r = (meses or {}).get(m) or {}
                if r.get("lpv") is not None and _lm.mes_fechado(ano, m, hoje):
                    return float(r["lpv"]), ano, m
    except Exception:
        pass
    return None


def lpv_valido(v):
    """LPV só vale positivo. Zero ou negativo é dado faltando, não custo."""
    try:
        return float(v) > 0
    except (TypeError, ValueError):
        return False


def valor_do_campo_lpv(v):
    """O que o campo do LPV do mês mostra. Gravado que não vale sai vazio.

    09/10: setembro continuava mostrando os R$ -0,21 gravados na época em
    que o Studio chamava de LPV o custo operacional — com um aviso vermelho
    embaixo, e só sumia se alguém clicasse em Salvar. Nenhuma conta usa esse
    número (`_lpv_digitado` só aceita > 0); o campo também não o mostra.
    """
    try:
        return formatar_br(v) if lpv_valido(float(v)) else ""
    except (TypeError, ValueError):
        return ""


def lpv_vigente(df, hoje=None):
    """(lpv, origem) — o LPV que a Viabilidade, a Home e o assistente usam.

    O ÚLTIMO CALCULADO PELO STUDIO, decidido pelo dono em 05/10: "o sistema
    calcula o LPV, ele deve considerar o mais recente calculado por ele". O
    digitado em LPV Mensal fica de RESERVA, para quando não há cálculo
    (extrato não subido, BASE DE VENDAS fora do ar).
    """
    # O MÊS CORRENTE PRIMEIRO, pela projeção de vendas (dono, 07/10). Sem
    # projeção digitada, vale o último mês fechado, como antes.
    proj = lpv_do_mes_projetado(hoje)
    if proj:
        valor, ano, mes, vendas = proj
        return valor, (f"{MESES[mes - 1]}/{ano} · projeção de "
                       f"{vendas:,.0f} vendas".replace(",", "."))
    calc = lpv_calculado_recente(hoje)
    if calc:
        valor, ano, mes = calc
        return valor, f"{MESES[mes - 1]}/{ano} · calculado"
    return _lpv_digitado(df, hoje)


def lpv_do_mes_projetado(hoje=None):
    """(lpv, ano, mes, vendas) do mês corrente pela projeção. Ou None.

    None quando não há projeção digitada ou alguma grade não foi lida —
    aí quem chama segue para o último mês fechado.
    """
    hoje = hoje or _hoje_br()
    try:
        import lpv_mensal as _lm
        r = _lm.lpv_projetado(hoje.year, hoje.month)
        if r and r.get("lpv") is not None:
            return float(r["lpv"]), hoje.year, hoje.month, float(r["vendas"])
    except Exception:
        pass
    return None


def meses_de_atraso_lpv(df, hoje=None):
    """Meses de defasagem do LPV em uso. Zero quando está em dia.

    O calculado conta a partir do último mês FECHADO: setembro em outubro está
    em dia. O digitado mantém a conta de antes.
    """
    hoje_ = hoje or _hoje_br()
    if lpv_do_mes_projetado(hoje_):
        return 0                       # o mês corrente, pela projeção
    calc = lpv_calculado_recente(hoje_)
    if calc:
        _v, ano, mes = calc
        return max((hoje_.year - ano) * 12 + hoje_.month - mes - 1, 0)
    return _atraso_digitado(df, hoje)


def _lpv_digitado(df, hoje=None):
    """LPV do mes mais recente ja preenchido (olhando pra tras a partir do
    mes/ano atual), o que o usuario informou manualmente."""
    hoje = hoje or date.today()
    if df.empty or "lpv" not in df.columns:
        return None, "nenhum LPV informado ainda"

    candidatos = df.dropna(subset=["lpv"])
    candidatos = candidatos[candidatos["lpv"] > 0]
    if candidatos.empty:
        return None, "nenhum LPV informado ainda"

    # so considera meses ja fechados (ano, mes) <= (hoje.ano, hoje.mes)
    candidatos = candidatos[
        (candidatos["ano"] < hoje.year) |
        ((candidatos["ano"] == hoje.year) & (candidatos["mes"] <= hoje.month))
    ]
    if candidatos.empty:
        return None, "nenhum LPV informado ainda pra este periodo"

    linha = candidatos.sort_values(["ano", "mes"], ascending=False).iloc[0]
    origem = f"{MESES[int(linha['mes'])-1]}/{int(linha['ano'])}"
    return float(linha["lpv"]), origem


def _atraso_digitado(df, hoje=None):
    """Quantos meses fechados existem depois do último LPV informado.

    O LPV alimenta toda decisão de viabilidade. Se ninguém preenche há dois
    meses, o Studio continua aprovando e reprovando produto com custo velho — e
    não dizia nada em lugar nenhum. Zero quando está em dia ou não há LPV.
    """
    hoje = hoje or date.today()
    if df is None or df.empty or "lpv" not in df.columns:
        return 0
    validos = df.dropna(subset=["lpv"])
    validos = validos[validos["lpv"] > 0]
    validos = validos[
        (validos["ano"] < hoje.year) |
        ((validos["ano"] == hoje.year) & (validos["mes"] <= hoje.month))
    ]
    if validos.empty:
        return 0
    linha = validos.sort_values(["ano", "mes"], ascending=False).iloc[0]
    return max((hoje.year - int(linha["ano"])) * 12 + hoje.month - int(linha["mes"]), 0)


def aliquota_vigente(df, ano=None):
    """Aliquota do ano informado; se nao tiver (ou for um valor absurdo,
    fora de 0-100), usa a mais recente disponivel que seja valida."""
    ano = ano or date.today().year

    def valida(v):
        return pd.notna(v) and v and 0 < v <= 100

    linha = df[df["ano"] == ano] if not df.empty else pd.DataFrame()
    # Pega a linha mais recente do ano com alíquota válida (não necessariamente janeiro)
    if not linha.empty:
        com_aliquota_ano = linha[linha["aliquota"].apply(valida)] if "aliquota" in linha.columns else pd.DataFrame()
        if not com_aliquota_ano.empty:
            melhor = com_aliquota_ano.sort_values("mes", ascending=False).iloc[0]
            return float(melhor["aliquota"]), melhor.get("regime_tributario")

    com_aliquota = df[df["aliquota"].apply(valida)] if "aliquota" in df.columns and not df.empty else pd.DataFrame()
    if com_aliquota.empty:
        return None, None
    linha_recente = com_aliquota.sort_values("ano", ascending=False).iloc[0]
    return float(linha_recente["aliquota"]), linha_recente.get("regime_tributario")


# ── INTERFACE ──────────────────────────────────────────────────────────────────

def _lpv_gravado(df, ano, mes):
    """O LPV que está na aba `financeiro` para o mês. None quando vazio."""
    if df is None or df.empty or "lpv" not in df.columns:
        return None
    linha = df[(df["ano"] == ano) & (df["mes"] == mes)]
    if linha.empty:
        return None
    v = linha.iloc[0].get("lpv")
    return float(v) if pd.notna(v) and v else None


def _lpv_a_gravar(meses, ano, hoje):
    """{mes: lpv} que o botão grava: só mês FECHADO e com LPV calculado.

    O mês corrente fica de fora — as vendas dele ainda não fecharam, e gravar
    o parcial faria a Viabilidade decidir com um LPV que muda todo dia. Mês sem cálculo (sem extrato, sem venda) também: o botão não apaga o
    que alguém digitou à mão.
    """
    import lpv_mensal as _lm
    return {m: r["lpv"] for m, r in (meses or {}).items()
            if r.get("lpv") is not None and _lm.mes_fechado(ano, m, hoje)}


def _secao_din_financas(ano, meses, meses_co, hoje, usuario_logado=None):
    """Prévia e gravação do LPV e do C.O. na DIN FINANÇAS do Controle MS.

    Dono, 19/10: o Studio preenche LPV e C.O. na planilha; 20/10: "grava por
    botão e não diário". Primeiro a prévia (só leitura), célula a célula;
    depois, com a confirmação marcada, o botão grava exatamente aquelas
    células e relê a planilha para mostrar o que ficou lá.
    O C.O. do mês corrente é o previsto → parcial (`lpv_mensal.
    co_do_mes_corrente`): é ele que faz a CUSTO OP. da BASE sair do zero.
    A rede (Microsoft e Bling) só é chamada no clique: a tela roda a cada tecla.
    """
    import controle_ms as _cms
    import excel_ms as _xm
    import lpv_mensal as _lm
    with st.expander("Planilha Controle MS · DIN FINANÇAS — prévia e gravação"):
        falta = _xm.configurado()
        link = _cms.link_configurado()
        if falta:
            st.warning(falta)
            return
        if not _xm.eh_da_empresa(link):
            st.warning("O `CONTROLE_MS_URL` do Railway não é o link do OneDrive "
                       "da EMPRESA (sharepoint.com). No OneDrive pessoal a "
                       "Microsoft não deixa gravar célula por célula — troque "
                       "pelo link da empresa.")
            return
        chave = f"din_previa_{ano}"
        if st.button("Testar conexão e montar a prévia (só leitura)",
                     key=f"din_testar_{ano}", use_container_width=True):
            with st.spinner("Lendo a DIN FINANÇAS no OneDrive da empresa..."):
                it, erro = _xm.item_do_link(link)
                grade = None
                if not erro:
                    grade, erro = _xm.ler_grade(link)
                co_cor, erro_co = (None, "")
                if ano == hoje.year:
                    co_cor, erro_co = _lm.co_previsto_agora(hoje)
            st.session_state[chave] = (it, grade, erro, co_cor, erro_co)
        if chave not in st.session_state:
            st.caption("Clique para conferir a conexão e ver o que seria "
                       "gravado. Nada é gravado sem a sua confirmação.")
            return
        it, grade, erro, co_cor, erro_co = st.session_state[chave]
        if erro:
            st.error(f"Não consegui ler a planilha: {erro}")
            return
        st.success(f"Conectado: **{it['nome']}** · alterado em "
                   f"{str(it.get('alterado', ''))[:16].replace('T', ' ')} (UTC)")
        if co_cor:
            st.caption(_rot.tela(
                f"C.O. de {MESES[hoje.month - 1]} ({co_cor['status']}): "
                f"R$ {formatar_br(co_cor['real'])} já lançado nos extratos + "
                f"R$ {formatar_br(co_cor['previsto_restante'])} previsto para os "
                f"dias que faltam = R$ {formatar_br(co_cor['valor'])} · previsão "
                f"pelo faturamento do mês (R$ {formatar_br(co_cor['fat_estimado'])}"
                f" no ritmo atual) × a taxa de C.O. dos últimos meses."
                + (" Sem meses fechados com C.O., o mês corrente não entra."
                   if co_cor.get("sem_taxa") else "")))
        elif erro_co:
            st.caption(erro_co)
        vl, vc = _xm.valores_a_gravar(meses, meses_co, ano, hoje, co_cor)
        itens = _xm.plano(grade["texto"], grade["formulas"], 1, 1, vl, vc)
        achou = {i["bloco"] for i in itens}
        for bloco, titulo, vals in (("LPV", _xm.TITULO_LPV, vl),
                                    ("C.O.", _xm.TITULO_CO, vc)):
            if vals and bloco not in achou:
                st.warning(f"Não achei o bloco «{titulo}» na aba "
                           f"{_xm.ABA_DIN} (procurei em {_xm.VARREDURA}).")
        if not itens:
            st.info("Nenhum mês com cálculo completo para gravar.")
            return
        st.dataframe(pd.DataFrame([{
            "Bloco": i["bloco"], "Mês": MESES[i["mes"] - 1]
            + (" (previsto)" if i["bloco"] == "C.O." and i["mes"] == hoje.month
               and ano == hoje.year else ""),
            "Célula": i["celula"], "Na planilha": i["atual"],
            "O Studio grava": f"R$ {formatar_br(i['novo'])}",
            "Hoje é fórmula": "sim — vira o valor" if i["formula"] else "",
        } for i in itens]), hide_index=True, use_container_width=True)
        fora = [MESES[m - 1] for m in range(1, 13)
                if _lm.mes_fechado(ano, m, hoje) and m not in vl]
        if fora:
            st.caption("Sem LPV calculado (a célula fica como está): "
                       + ", ".join(fora) + ".")
        n_form = sum(1 for i in itens if i["formula"])
        conf = st.checkbox(
            f"Confirmo: gravar estas {len(itens)} células na DIN FINANÇAS"
            + (f" ({n_form} com fórmula viram valor)" if n_form else ""),
            key=f"din_conf_{ano}")
        if st.button(f"Gravar {len(itens)} células na DIN FINANÇAS",
                     key=f"din_gravar_{ano}", type="primary",
                     use_container_width=True, disabled=not conf):
            with st.spinner("Gravando na DIN FINANÇAS..."):
                feitos, erro_g = _xm.gravar(link, itens)
                novo, erro_l = _xm.ler_grade(link)
            if erro_g:
                st.error(f"Gravei {feitos} de {len(itens)} células e parei: {erro_g}")
            else:
                st.success(f"{feitos} células gravadas na DIN FINANÇAS.")
            if usuario_logado and feitos:
                import atividades as historico
                historico.registrar_atividade(
                    usuario_logado, "DIN FINANÇAS gravada", f"Ano {ano}",
                    ", ".join(f"{i['celula']}={i['novo']}" for i in itens[:feitos]))
            if not erro_l and novo:
                # A RELEITURA é a prova: mostra o que ficou na planilha, e não
                # o que o Studio acha que gravou.
                st.session_state[chave] = (it, novo, "", co_cor, erro_co)
                lido = {}
                for i in itens:
                    li, ci = _xm.localizar(novo["texto"], _xm.TITULO_LPV if i["bloco"] == "LPV"
                                           else _xm.TITULO_CO).get(i["mes"], (None, None))
                    if li is not None:
                        lido[i["celula"]] = novo["texto"][li][ci]
                st.caption("Releitura da planilha: " + ", ".join(
                    f"{c} = {v}" for c, v in list(lido.items())[:24]))


def _secao_lpv_calculado(ano, regime, aliquota, bloqueado, df,
                         usuario_logado=None):
    """O LPV que o Studio calcula (`lpv_mensal.py`), ao lado do gravado.

    {mes: resultado}. Nada é gravado sem o clique: os leitores do LPV
    (Viabilidade, Home, assistente) continuam lendo UMA fonte, a aba
    `financeiro`, e o botão é quem leva o calculado até ela.
    """
    import lpv_mensal as _lm
    import lancamentos as _lan
    from datetime import datetime as _dt_lpv

    st.subheader("LPV calculado pelo Studio")
    st.caption(_rot.tela(
        "LPV = (Custo fixo + Folha da gerência + Assinaturas + Não "
        "operacional) do mês ÷ vendas do mês — a mesma conta da sua planilha "
        "(DIN FINANÇAS, \"LPV (FIXO E N OPER.)\"). Os colaboradores CLT ficam "
        "fora: saem da Reserva."))
    try:
        meses, erro = _lm.lpv_do_ano(ano)
        meses_co, _erro_co = _lm.custo_operacional_do_ano(ano)
    except Exception as e:
        st.error(f"Não consegui calcular o LPV: {str(e)[:200]}")
        return {}
    if erro:
        st.warning(_rot.tela(f"BASE DE VENDAS: {erro}"))

    hoje = _dt_lpv.now(_lan.FUSO).date()
    gravaveis = _lpv_a_gravar(meses, ano, hoje)
    linhas = []
    for m in range(1, 13):
        r = meses.get(m) or {}
        fechado = _lm.mes_fechado(ano, m, hoje)
        gravado = _lpv_gravado(df, ano, m)
        obs = r.get("motivo") or ("" if fechado else "mês em andamento")
        _p = r.get("partes") or {}
        linhas.append({
            "Mês": MESES[m - 1],
            "LPV calculado": (f"R$ {formatar_br(r['lpv'])}"
                              if r.get("lpv") is not None else "—"),
            "LPV gravado": (f"R$ {formatar_br(gravado)}"
                            if gravado is not None else "—"),
            "Custo fixo + N.O.": (f"R$ {formatar_br(r['custo_fixo_total'])}"
                                  if r.get("lpv") is not None else "—"),
            "Vendas": int(r.get("vendas") or 0),
            "Observação": obs,
        })
    st.dataframe(pd.DataFrame(linhas), hide_index=True,
                 use_container_width=True)

    with st.expander("Como cada mês foi calculado"):
        for m in range(1, 13):
            r = meses.get(m) or {}
            if r.get("lpv") is None:
                continue
            partes = " + ".join(f"{k} R$ {formatar_br(v)}"
                                for k, v in r["partes"].items())
            st.markdown(_rot.tela(
                f"**{MESES[m - 1]}** — {partes} = R$ "
                f"{formatar_br(r['custo_fixo_total'])} ÷ {int(r['vendas'])} "
                f"vendas = **LPV R$ {formatar_br(r['lpv'])}**"))

    # O CUSTO OPERACIONAL É OUTRA CONTA (BASE DE VENDAS!AO "CUSTO POR VENDA").
    # Ele já sai dentro da margem de contribuição (coluna CUSTO OP.); fica
    # aqui para conferência, com o nome dele — até 05/10 ele se chamava LPV.
    with st.expander("Custo operacional e custo por venda (já dentro da "
                     "margem de contribuição)"):
        st.caption(_rot.tela(
            "C.O do mês = saídas por PIX, cartão, boleto e tarifa que não são "
            "mercadoria, custo fixo, folha, assinatura, imposto, transferência, "
            "empréstimo, fatura do cartão (as compras entram uma a uma) ou "
            "cheque + (Flex pago − reembolso do Flex). Custo por venda = C.O "
            "÷ vendas do mês."))
        _lin_co = []
        for m in range(1, 13):
            r = (meses_co or {}).get(m) or {}
            obs = r.get("motivo") or ""
            if r.get("desconhecidas"):
                obs = (obs + " · " if obs else "") + "entrou sem lista: " + ", ".join(
                    f"{k} R$ {formatar_br(v)}" for k, v in r["desconhecidas"].items())
            if r.get("sem_finalidade"):
                obs = (obs + " · " if obs else "") + (
                    f"R$ {formatar_br(r['sem_finalidade'])} sem finalidade, "
                    "fora da conta")
            _cpv = r.get("custo_por_venda")
            _lin_co.append({
                "Mês": MESES[m - 1],
                "Saídas": f"R$ {formatar_br(r.get('saidas') or 0)}",
                "Flex pago": f"R$ {formatar_br(r.get('flex_pago') or 0)}",
                "Reembolso Flex": f"R$ {formatar_br(r.get('reembolso_flex') or 0)}",
                "C.O": f"R$ {formatar_br(r.get('co') or 0)}",
                "Custo por venda": (f"R$ {formatar_br(_cpv)}"
                                    if _cpv is not None else "—"),
                "Observação": obs,
            })
        st.dataframe(pd.DataFrame(_lin_co), hide_index=True,
                     use_container_width=True)

    _secao_din_financas(ano, meses, meses_co, hoje, usuario_logado)

    if st.button(f"Gravar o LPV calculado nos meses fechados de {ano} "
                 f"({len(gravaveis)})", type="primary",
                 use_container_width=True, key=f"lpv_calc_gravar_{ano}",
                 disabled=bloqueado or not gravaveis):
        lpv_meses = [gravaveis.get(m, _lpv_gravado(df, ano, m))
                     for m in range(1, 13)]
        with st.spinner("Salvando na planilha..."):
            salvar_ano(ano, regime, aliquota, lpv_meses)
        # Os campos do mês têm `key`: sem limpar, o Streamlit mostraria o
        # valor velho digitado e ignoraria o `value=` recém-gravado.
        for m in range(1, 13):
            st.session_state.pop(f"lpv_{ano}_{m}", None)
        if usuario_logado:
            import atividades as historico
            historico.registrar_atividade(
                usuario_logado, "LPV calculado gravado", f"Ano {ano}",
                ", ".join(f"{MESES[m - 1][:3]} {v}"
                          for m, v in sorted(gravaveis.items())))
        st.success("LPV calculado gravado.")
        st.rerun()
    return meses


def pagina_financeiro(usuario_logado=None):
    st.subheader("Área Financeira")

    try:
        df = carregar_dados()
    except Exception as e:
        st.error(f"Não consegui conectar com a planilha: {e}")
        return

    if not df.empty and "ano" not in df.columns:
        st.error(
            "A planilha está conectada, mas o cabeçalho da aba 'financeiro' não está "
            "com os nomes de coluna esperados. Confirme que a linha 1 tem, cada um numa "
            "célula separada (A1, B1, C1...): ano, mes, lpv, regime_tributario, aliquota.\n\n"
            f"Colunas encontradas agora: {list(df.columns)}"
        )
        return

    ano_atual = date.today().year
    anos_disponiveis = list(range(2023, ano_atual + 2))
    ano = st.selectbox("Ano", anos_disponiveis, index=anos_disponiveis.index(ano_atual))

    linha_ano = df[df["ano"] == ano] if not df.empty else pd.DataFrame()
    regime_atual = linha_ano.iloc[0].get("regime_tributario", "") if not linha_ano.empty else ""
    aliquota_val = linha_ano.iloc[0].get("aliquota") if not linha_ano.empty else None
    aliquota_atual = float(aliquota_val) if pd.notna(aliquota_val) else 0.0

    col1, col2 = st.columns(2)
    indice_regime = REGIMES_TRIBUTARIOS.index(regime_atual) if regime_atual in REGIMES_TRIBUTARIOS else 0
    regime = col1.selectbox("Regime tributário", REGIMES_TRIBUTARIOS, index=indice_regime)
    txt_aliquota = col2.text_input("Alíquota (%)",
                                    value=(formatar_br(aliquota_atual) if aliquota_atual else ""),
                                    placeholder="ex: 10")
    aliquota = parse_numero_br(txt_aliquota) or 0.0
    if aliquota > 100 or aliquota < 0:
        st.error(f"Alíquota de {aliquota:.1f}% não faz sentido (tem que estar entre 0 e 100). Confira o valor digitado -- não vai salvar assim.")
        aliquota_invalida = True
    else:
        aliquota_invalida = False

    st.markdown("---")
    _calc = _secao_lpv_calculado(ano, regime, aliquota, aliquota_invalida,
                                 df, usuario_logado)

    st.markdown("---")
    st.caption("O LPV gravado de cada mês. O botão acima grava o calculado; aqui dá para corrigir um mês à mão.")

    lpv_meses = []
    for i, nome_mes in enumerate(MESES, start=1):
        linha_mes = df[(df["ano"] == ano) & (df["mes"] == i)] if not df.empty else pd.DataFrame()
        v_lpv = None
        if not linha_mes.empty:
            v_lpv = linha_mes.iloc[0].get("lpv")

        txt_lpv = st.text_input(f"LPV de {nome_mes} (R$)",
                                 value=valor_do_campo_lpv(v_lpv),
                                 key=f"lpv_{ano}_{i}", placeholder="ex: 22,00")
        _lpv_c = (_calc.get(i) or {}).get("lpv")
        _mot_c = (_calc.get(i) or {}).get("motivo")
        if _lpv_c is not None:
            st.caption(_rot.tela(f"Calculado pelo Studio: R$ {formatar_br(_lpv_c)}"))
        elif _mot_c:
            st.caption(_rot.tela(f"Calculado pelo Studio: não dá — {_mot_c}"))
        lpv = parse_numero_br(txt_lpv)
        if lpv is None and txt_lpv:
            st.error(f"{nome_mes}: valor não reconhecido.")
        elif lpv is not None and not lpv_valido(lpv):
            # 05/10: setembro aparecia com -0,21. O botão "gravar o
            # calculado" levou para a planilha um C.O negativo (extratos do
            # mês incompletos) ANTES da trava de `lpv_mensal`. Nenhum leitor
            # usa esse valor (`_lpv_digitado` só aceita > 0), mas o campo o
            # mostrava como se valesse — e "Salvar" o regravava.
            st.error(_rot.tela(
                f"{nome_mes}: LPV zero ou negativo não vale — fica "
                "em branco."))
            lpv = None
        elif lpv is not None:
            st.caption(_rot.tela(f"Entendido como -> R$ {formatar_br(lpv)}"))

        lpv_meses.append(lpv)

    if st.button(f"Salvar dados de {ano}", type="primary", use_container_width=True, disabled=aliquota_invalida):
        with st.spinner("Salvando na planilha..."):
            salvar_ano(ano, regime, aliquota, lpv_meses)
        if usuario_logado:
            import atividades as historico
            historico.registrar_atividade(usuario_logado, "Atualização Financeiro", f"Ano {ano}", f"Regime {regime}, alíquota {aliquota}%")
        st.success("Salvo!")
        st.rerun()

    st.markdown("---")
    st.subheader("LPV vigente")
    lpv, origem = lpv_vigente(df)
    if lpv:
        _atraso = meses_de_atraso_lpv(df)
        if _atraso >= 1:
            st.warning(_rot.tela(
                f"⚠️ LPV em uso: R$ {formatar_br(lpv)}, de **{origem}** — "
                f"{_atraso} {'mês' if _atraso == 1 else 'meses'} atrás. "
                "Toda análise de viabilidade está saindo com custo defasado. "
                + ("Suba os extratos e faturas do mês que falta: o LPV é "
                   "calculado deles." if "calculado" in str(origem) else
                   "Preencha os meses que faltam abaixo.")))
        else:
            st.success(_rot.tela(
                f"LPV vigente: R$ {formatar_br(lpv)}  \n"
                f"Último mês informado: {origem}"))
    else:
        st.warning(f"Ainda não há LPV informado ({origem}).")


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

    import lpv_mensal as _lm_t
    from datetime import date as _d_t
    # O `meses` vem de `lpv_mensal.lpv`, como `lpv_do_ano` monta — não à mão.
    _vazio = _lm_t.lpv(0.0, 0.0, 0.0, 0.0, 0)
    _meses = {m: _vazio for m in range(1, 13)}
    _meses[8] = _lm_t.lpv(500.0, 300.0, 100.0, 100.0, 100)
    _meses[10] = _lm_t.lpv(500.0, 300.0, 100.0, 100.0, 100)
    _g = _lpv_a_gravar(_meses, 2026, _d_t(2026, 10, 2))
    ok("grava o mês fechado com LPV calculado", _g == {8: 10.0})
    ok("NÃO grava o mês em andamento", 10 not in _g)
    ok("NÃO apaga mês sem cálculo (o digitado à mão fica)", 9 not in _g)

    import pandas as _pd_t
    _df = _pd_t.DataFrame([{"ano": 2026, "mes": 9, "lpv": 20.47}])
    ok("o gravado é lido da aba", _lpv_gravado(_df, 2026, 9) == 20.47)
    ok("mês vazio na aba é None", _lpv_gravado(_df, 2026, 8) is None)

    # A alíquota é gravada pelo MESMO `salvar_ano` que o botão do LPV
    # calculado chama, e é lida pela Viabilidade (`app.py`) e pelo assistente.
    # A forma do `df` é a de `carregar_dados`: colunas em minúsculas, número
    # já convertido.
    _df_aliq = _pd_t.DataFrame([
        {"ano": 2026, "mes": 1, "lpv": 18.59, "regime_tributario": "Simples",
         "aliquota": 9.0},
        {"ano": 2026, "mes": 2, "lpv": None, "regime_tributario": "Simples",
         "aliquota": 500.0}])
    ok("aliquota_vigente devolve a válida do ano",
       aliquota_vigente(_df_aliq, 2026) == (9.0, "Simples"))
    ok("e ignora alíquota absurda", aliquota_vigente(
        _df_aliq[_df_aliq["mes"] == 2], 2026) == (None, None))

    # O LPV EM USO É O ÚLTIMO CALCULADO PELO STUDIO (dono, 05/10). O digitado
    # fica de reserva para quando não há cálculo. `meses` vem de
    # `lpv_mensal.lpv`, como `lpv_do_ano` monta — não à mão.
    _df_dig = _pd_t.DataFrame([{"ano": 2026, "mes": 8, "lpv": 20.94}])
    _calc = {m: _vazio for m in range(1, 13)}
    _calc[9] = _lm_t.lpv(1000.0, 500.0, 200.0, 247.0, 100)
    _calc[10] = _lm_t.lpv(5000.0, 0.0, 0.0, 0.0, 100)
    _g_do_ano = _lm_t.lpv_do_ano
    _lm_t.lpv_do_ano = lambda ano: (_calc if ano == 2026 else {}, "")
    try:
        _v, _o = lpv_vigente(_df_dig, _d_t(2026, 10, 5))
        ok("usa o LPV calculado do último mês fechado (setembro)",
           _v == 19.47 and "Setembro/2026" in _o and "calculado" in _o)
        ok("o mês em andamento não entra, mesmo calculado", _v != 50.0)
        ok("lpv_calculado_recente devolve (lpv, ano, mês) do último fechado",
           lpv_calculado_recente(_d_t(2026, 10, 5)) == (19.47, 2026, 9))
        ok("setembro calculado em outubro não é 'atrasado'",
           meses_de_atraso_lpv(_df_dig, _d_t(2026, 10, 5)) == 0)
        _lm_t.lpv_do_ano = lambda ano: ({m: _vazio for m in range(1, 13)}, "")
        _v2, _o2 = lpv_vigente(_df_dig, _d_t(2026, 10, 5))
        ok("sem cálculo, cai no digitado", _v2 == 20.94
           and "Agosto/2026" in _o2)
        ok("e o atraso do digitado continua contando",
           meses_de_atraso_lpv(_df_dig, _d_t(2026, 10, 5)) == 2)
        # Grade não lida em setembro: o LPV não sai, e o em uso cai no digitado.
        _calc_falta = dict(_calc)
        _calc_falta[9] = _lm_t.lpv(None, 500.0, 200.0, 247.0, 100)
        _lm_t.lpv_do_ano = lambda ano: (_calc_falta if ano == 2026 else {}, "")
        ok("setembro com grade não lida não vira o LPV em uso",
           lpv_vigente(_df_dig, _d_t(2026, 10, 5))[0] == 20.94)
        def _quebra(ano):
            raise RuntimeError("planilha fora")
        _lm_t.lpv_do_ano = _quebra
        ok("cálculo fora do ar não derruba: cai no digitado",
           lpv_vigente(_df_dig, _d_t(2026, 10, 5))[0] == 20.94)
        ok("o LPV em uso é o de custo fixo, não o custo por venda",
           "lpv_do_ano(" in __import__("inspect").getsource(lpv_calculado_recente)
           and "custo_operacional_do_ano" not in
           __import__("inspect").getsource(lpv_calculado_recente))
    finally:
        _lm_t.lpv_do_ano = _g_do_ano

    # 05/10: setembro aparecia com -0,21 no campo e "Salvar" o regravava.
    ok("LPV negativo ou zero não vale", not lpv_valido(-0.21)
       and not lpv_valido(0) and lpv_valido(19.68) and not lpv_valido(None))
    import inspect as _insp_f
    _pg_f = open(__file__, encoding="utf-8").read().split("if __name__")[0]
    ok("o campo do LPV mensal recusa negativo e salva em branco",
       "elif lpv is not None and not lpv_valido(lpv):" in _pg_f
       and '"em branco."))\n            lpv = None\n' in _pg_f)
    # 09/10: o -0,21 gravado de setembro não aparece mais no campo.
    ok("o campo não mostra LPV gravado que não vale",
       valor_do_campo_lpv(-0.21) == "" and valor_do_campo_lpv(0) == ""
       and valor_do_campo_lpv(float("nan")) == "" and valor_do_campo_lpv(None) == ""
       and valor_do_campo_lpv(20.94) == formatar_br(20.94))
    ok("e é esta função que preenche o campo",
       "value=valor_do_campo_lpv(v_lpv)" in _pg_f)
    # ── 07/10: o mês corrente pela projeção vem antes do último fechado ──
    import lpv_mensal as _lm_v
    _g_lp = _lm_v.lpv_projetado
    try:
        _lm_v.lpv_projetado = lambda a, m: {"lpv": 20.41, "vendas": 1879.0,
                                            "origem_vendas": "projeção"}
        _v, _o = lpv_vigente(pd.DataFrame(), date(2026, 10, 7))
        ok("com projeção, o LPV vigente é o do mês corrente",
           _v == 20.41 and "outubro/2026" in _o.lower() and "projeção" in _o)
        ok("e não está atrasado", meses_de_atraso_lpv(pd.DataFrame(),
                                                      date(2026, 10, 7)) == 0)
        _lm_v.lpv_projetado = lambda a, m: None
        ok("sem projeção, o mês corrente não é usado",
           lpv_do_mes_projetado(date(2026, 10, 7)) is None)
    finally:
        _lm_v.lpv_projetado = _g_lp

    print("\nfalhas:", falhas)
    __import__("sys").exit(1 if falhas else 0)
