"""extratos_tela.py — subir o extrato, ver o que entrou, corrigir na linha.

A FORMA VEIO DO DONO
--------------------
"Acho que pode entrar, mas haver um lápis para caso eu precise excluir alguma
linha, alterar alguma finalidade ou algo do tipo."

Então não há tela de confirmação: o arquivo sobe, é classificado pelo cadastro
de favorecidos e gravado. O que estiver errado se corrige depois, na própria
linha. É menos clique e menos espera — e exige que apagar e alterar sejam tão
fáceis quanto subir, senão o atalho cobra caro na primeira vez que algo entra
torto.

O QUE ESTA TELA NÃO FAZ
-----------------------
Não decide finalidade. Quem sabe que APEXIMP é mercadoria é `favorecidos`, e é
lá que a resposta fica guardada para valer também para o passado. Aqui só se
mostra o que ficou sem classificação, para o dono responder uma vez.
"""

import streamlit as st

import rotulos as _rot


def _fmt(v):
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pagina(usuario_logado=None):
    import extrato_itau as _itau
    import extrato_inter as _inter
    import favorecidos as _fv
    import lancamentos as _lan

    # Título sem explicação embaixo (dono, 09/10: "não quero que os títulos
    # tenham explicações"). As faturas têm a aba delas; aqui é a conta.
    st.markdown("#### 💳 Extrato C.C")
    _buscar_inter(usuario_logado)

    # ── TUDO NO MESMO LUGAR ──────────────────────────────────────────────
    #
    # Pedido do dono, repetido em 25/09: "eu quero poder anexar tudo no mesmo
    # lugar, o sistema identifica o que é extrato da conta e o que é fatura
    # do cartão". Ele tentou a tarde inteira e o seletor apagava os PDFs —
    # `type=["xlsx","csv"]` — sem que nada na tela dissesse por quê.
    arquivos = st.file_uploader(
        "Extrato ou fatura", type=["xlsx", "csv", "pdf"],
        accept_multiple_files=True,
        key="ext_up", label_visibility="collapsed")

    if arquivos:
        # A FILA E DE TODOS OS ARQUIVOS, E A PERGUNTA E UMA SO.
        #
        # `_processar` perguntava dentro de si, uma vez por arquivo, e a
        # chave do widget era `ext_fin_{i}` com `i` recomeçando do zero a
        # cada arquivo. Dois extratos com nome novo derrubavam a tela:
        # "StreamlitDuplicateElementKey: ext_fin_0".
        #
        # Juntar também conserta o que a chave só denunciava: o mesmo
        # favorecido em dois extratos virava DUAS perguntas, e a resposta é
        # gravada por nome e sentido (`favorecidos.salvar`) — ou seja, a
        # segunda pergunta nunca teve resposta própria.
        fila_total = []
        for arq in arquivos:
            import fatura_pdf as _fpdf
            _tipo_arq = _fpdf.identificar(arq.name, arq.getvalue())
            if _tipo_arq in ("fatura_pdf", "fatura_inter"):
                # A FATURA TAMBÉM PERGUNTA. Até 05/10 ela pulava a fila: as
                # compras do cartão entravam sem finalidade e nenhum nome
                # novo virava pergunta — e saída sem finalidade fica FORA do
                # LPV (`lpv_mensal.py:51`) e dos gastos do mês.
                fila_total += _fatura(arq, _tipo_arq, usuario_logado) or []
                continue
            fila_total += _processar(
                arq, _itau, _inter, _fv, _lan, usuario_logado) or []
        fila_total = juntar_filas(fila_total)
        _avisos_da_fila()
        if fila_total:
            st.warning("Estes nomes não têm histórico. Responda uma vez e "
                       "eles nunca mais aparecem aqui.")
            _perguntar(fila_total, _fv, usuario_logado)

    st.markdown("---")
    _ver_mes(_fv, _lan, usuario_logado)


# ── A ABA FATURAS (06/10) ───────────────────────────────────────────────
#
# Pedido do dono: "quero que possa anexar aqui e visualizar as informações
# dos cartões nessa aba". O anexo usa o MESMO caminho de Conta corrente
# (`_fatura` + `_perguntar`): duas leituras da fatura discordariam — a
# questão seria só quando.

def meses_para_conferir(linhas, competencia=""):
    """[(ano, mes)] que o arquivo pesa. Função pura.

    A fatura diz o mês dela (`competencia`, o "AAAA-MM" escolhido na tela): a
    do PDF grava a data "MM-DD", sem ano, e o mês vinha do pedaço errado da
    data — `ValueError` em toda fatura em PDF. O extrato tem a data inteira, e
    só ela vale: data que não é "AAAA-MM-DD" fica de fora, nunca quebra.
    """
    import re
    import lancamentos as _lan
    comp = str(competencia or "").strip()[:7]
    if re.fullmatch(r"\d{4}-\d{2}", comp):
        return [(int(comp[:4]), int(comp[5:7]))]
    fora = set()
    for l in (linhas or []):
        d = _lan._txt_data(l.get("data"))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            fora.add((int(d[:4]), int(d[5:7])))
    return sorted(fora)


def aviso_custo_real(feitas, identificados):
    """O que a tela diz depois de conferir o arquivo. Função pura.

    Nenhuma cobrança de custo fixo no arquivo é INFORMAÇÃO, não erro — o dono,
    15/10: "se não existe, não deve haver erro e sim uma informação".
    """
    n = len(set(identificados or []))
    if not n and not feitas:
        return "Nenhuma cobrança de custo fixo ou assinatura identificada neste arquivo."
    partes = []
    if feitas:
        partes.append(f"📌 {feitas} valor(es) de custo fixo / assinatura "
                      "atualizado(s) no mês — veja em Custos fixos.")
    if n > feitas:
        partes.append(f"{n - feitas} cobrança(s) de custo fixo / "
                      "assinatura identificada(s) neste arquivo, com o valor "
                      "do cadastro.")
    return " ".join(partes)


def _conferir_custo_real(linhas, competencia=""):
    """O arquivo acabou de chegar: onde um item do Custo fixo ou das
    Assinaturas veio com valor diferente do cadastro, o real passa a valer
    naquele mês (`custo_real`). Extrato E fatura passam por aqui — a fatura
    não passava, e a assinatura cobrada no cartão nunca atualizava."""
    try:
        import custo_real as _cr
        _meses = meses_para_conferir(linhas, competencia)
        _, _feitas_cr, _erro_cr = _cr.conferir_meses(_meses)
        st.info(aviso_custo_real(_feitas_cr, _cr.identificados_em(linhas)))
        if _erro_cr:
            st.warning(f"Não consegui gravar o valor real do custo fixo: {_erro_cr}")
    except Exception as _e_cr:
        st.warning(f"Não consegui conferir o custo fixo: {type(_e_cr).__name__}")


def resumo_cartoes(linhas_do_mes):
    """O cartão de um mês, pronto para a tela. Função pura.

    `linhas_do_mes`: `lancamentos.do_mes` (cartão no mês do vencimento e o
    extrato pela data). Devolve pago, detalhado, sem_detalhe, por_fatura,
    por_finalidade e as compras.
    """
    import lancamentos as _lan
    compras = [l for l in (linhas_do_mes or []) if _lan.eh_do_cartao(l)
               and float(l.get("valor") or 0) < 0]
    por_fatura, por_fin = {}, {}
    for l in compras:
        v = -float(l.get("valor") or 0)
        fat = str(l.get("conta") or "").replace(_lan.CONTA_CARTAO, "", 1) or "?"
        t, n = por_fatura.get(fat, (0.0, 0))
        por_fatura[fat] = (round(t + v, 2), n + 1)
        fin = (str(l.get("finalidade") or "").strip().upper()
               or "SEM CLASSIFICAÇÃO")
        por_fin[fin] = round(por_fin.get(fin, 0.0) + v, 2)
    pago = _lan.cartao_pago(linhas_do_mes)
    detalhado = _lan.cartao_detalhado(linhas_do_mes)
    return {
        "pago": pago,
        "compras_total": round(sum(-float(l.get("valor") or 0)
                                   for l in compras), 2),
        "detalhado": detalhado,
        "sem_detalhe": round(max(pago - detalhado, 0.0), 2),
        "por_fatura": dict(sorted(por_fatura.items(), key=lambda kv: -kv[1][0])),
        "por_finalidade": dict(sorted(por_fin.items(), key=lambda kv: -kv[1])),
        "compras": sorted(compras, key=lambda l: str(l.get("data", ""))),
    }


def _apagar_repetidos(ids_vistos):
    """Callback do botão. Relê a planilha AGORA e apaga só o que continua
    repetido E estava na lista que o dono viu — nada além disso."""
    import lancamentos as _lan
    try:
        agora = {r["id"] for r in _lan.repetidos_de_fatura(_lan.carregar_ou_erro())}
    except Exception as e:
        st.session_state["fat_rep_msg"] = (f"Não apaguei nada — a planilha respondeu: {str(e)[:120]}", True)
        return
    alvo = agora & set(ids_vistos)
    if not alvo:
        st.session_state["fat_rep_msg"] = ("Nada a apagar: os repetidos já não estão lá.", False)
        return
    n, msg = _lan.apagar(alvo)
    st.session_state["fat_rep_msg"] = ((f"✓ {n} lançamento(s) repetido(s) apagado(s)." if n else msg), not n)


def _faturas_repetidas():
    """FATURA ANEXADA MAIS DE UMA VEZ (dono, 18/11: as 12 recargas da Anthropic
    estavam três vezes, e o «Anthropic (API)» dizia R$ 2.396 em vez de R$ 657).
    A tela mostra cada linha a mais e o dono apaga num clique — o Studio não
    apaga dado financeiro sozinho."""
    import lancamentos as _lan
    import pandas as pd
    msg = st.session_state.pop("fat_rep_msg", None)
    if msg:
        (st.error if msg[1] else st.success)(msg[0])
    rep = _lan.repetidos_de_fatura(_lan.carregar())
    if not rep:
        return
    tot = sum(-float(r["valor"] or 0) for r in rep if float(r["valor"] or 0) < 0)
    with st.container(border=True):
        st.markdown(f"**⚠️ {len(rep)} lançamento(s) de fatura gravado(s) mais de uma vez** — "
                    f"a mesma fatura foi anexada de novo com outro nome de arquivo. "
                    f"Somam {_dinheiro_rep(tot)} a mais nos gastos.")
        st.dataframe(pd.DataFrame([{
            "Mês": str(r["tipo"]).replace(_lan.TIPO_FATURA, ""), "Data": r["data"],
            "Descrição": r["descricao"], "Valor": r["valor"], "Arquivo": r["conta"],
            "Mexida à mão": "sim" if r["editada"] else ""} for r in rep]),
            hide_index=True, use_container_width=True)
        if any(r["editada"] for r in rep):
            st.caption("«Mexida à mão»: essa cópia tem finalidade travada ou observação. A cópia "
                       "que fica também existe — confira se a sua mudança está nela.")
        st.button(f"🗑 Apagar os {len(rep)} repetidos", key="fat_rep_apagar", type="primary",
                  on_click=_apagar_repetidos, args=([r["id"] for r in rep],))


def _dinheiro_rep(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pagina_faturas(usuario_logado=None):
    """Anexar faturas de cartão e ver o cartão do mês."""
    import favorecidos as _fv
    import fatura_pdf as _fpdf
    import lancamentos as _lan
    from datetime import datetime
    import placar_core as _pc

    st.markdown("#### 🧾 Faturas dos cartões")
    _faturas_repetidas()
    arquivos = st.file_uploader(
        "Fatura do cartão", type=["csv", "pdf"], accept_multiple_files=True,
        key="fat_up", label_visibility="collapsed")
    if arquivos:
        fila_total = []
        for arq in arquivos:
            _tipo = _fpdf.identificar(arq.name, arq.getvalue())
            if _tipo not in ("fatura_pdf", "fatura_inter"):
                st.warning(_rot.tela(
                    f"**{arq.name}** não é fatura de cartão — é extrato de "
                    "conta. Anexe em **Conta corrente**."))
                continue
            fila_total += _fatura(arq, _tipo, usuario_logado) or []
        fila_total = juntar_filas(fila_total)
        _avisos_da_fila()
        if fila_total:
            st.warning("Estes nomes não têm histórico. Responda uma vez e "
                       "eles nunca mais aparecem aqui.")
            _perguntar(fila_total, _fv, usuario_logado)

    st.markdown("---")
    st.markdown("##### 💳 O cartão no mês do vencimento")
    _hoje = datetime.now(_pc.FUSO).date()
    c1, c2 = st.columns(2)
    _ano = c1.number_input("Ano", 2020, 2100, _hoje.year, 1, key="fat_ano")
    _mes = c2.number_input("Mês", 1, 12, _hoje.month, 1, key="fat_mes")
    try:
        r = resumo_cartoes(_lan.do_mes(_ano, _mes))
    except Exception as e:
        st.error(f"Não consegui ler os lançamentos: {str(e)[:150]}")
        return
    m1, m2, m3 = st.columns(3)
    m1.metric("Pago no extrato", f"R$ {_fmt(r['pago'])}",
              help="débitos de fatura de cartão na conta corrente neste mês")
    m2.metric("Compras das faturas lançadas", f"R$ {_fmt(r['compras_total'])}",
              help="compras das faturas que vencem neste mês, já confirmadas")
    m3.metric("Pago sem detalhe", f"R$ {_fmt(r['sem_detalhe'])}",
              help="o que o extrato pagou e nenhuma fatura lançada explica — "
                   "entra na meta e no C.O como FATURA DO CARTÃO")
    if r["sem_detalhe"]:
        st.warning(_rot.tela(
            f"**R$ {_fmt(r['sem_detalhe'])} pagos sem a fatura lançada.** "
            "Anexe a fatura deste vencimento para separar o valor por "
            "finalidade."))
    if not r["compras"]:
        st.info("Nenhuma compra de fatura lançada para este vencimento.")
        return
    import pandas as pd
    a, b = st.columns(2)
    with a:
        st.caption("Por fatura:")
        st.dataframe(pd.DataFrame([{"fatura": k, "compras": n, "total": t}
                                   for k, (t, n) in r["por_fatura"].items()]),
                     use_container_width=True, hide_index=True,
                     column_config={"total": st.column_config.NumberColumn(
                         format="R$ %.2f")})
    with b:
        st.caption("Por finalidade:")
        st.dataframe(pd.DataFrame([{"finalidade": k, "total": v}
                                   for k, v in r["por_finalidade"].items()]),
                     use_container_width=True, hide_index=True,
                     column_config={"total": st.column_config.NumberColumn(
                         format="R$ %.2f")})
    with st.expander(f"As {len(r['compras'])} compras", expanded=False):
        st.dataframe(pd.DataFrame([{
            "data da compra": l.get("data", ""),
            "descrição": str(l.get("descricao", ""))[:70],
            "finalidade": l.get("finalidade", ""),
            "valor": -float(l.get("valor") or 0),
            "fatura": str(l.get("conta") or "").replace(_lan.CONTA_CARTAO, "", 1),
        } for l in r["compras"]]), use_container_width=True, hide_index=True,
            column_config={"valor": st.column_config.NumberColumn(
                format="R$ %.2f")})
    st.caption("Para corrigir a finalidade de uma compra, use o lápis em "
               "Conta corrente › Lançamentos do mês, ou Finalidades.")


def _fatura(arq, tipo_arq, usuario_logado):
    """A fatura do cartão: lê, MOSTRA e deixa a pessoa conferir. Não grava.

    POR QUE ELA NÃO ENTRA SOZINHA
    -----------------------------
    O extrato é uma planilha com colunas: o banco garante a forma. A fatura
    em PDF é um desenho, e o texto sai na ordem em que foi impresso — o banco
    muda o layout numa atualização e o leitor passa a devolver número errado,
    sem erro nenhum na tela. Num sistema de dinheiro, essa é a pior falha
    possível.

    Então aqui se lê, se mostra, E SE PEDE CONFIRMAÇÃO. Gravar sozinho
    continua fora — o layout de um banco não se confere sozinho.

    O QUE MUDOU EM 28/09: antes o caminho era ler, mostrar, o dono conferir
    contra a fatura aberta, me avisar, eu ligar o lançamento e subir um
    deploy. Dias, para um clique — e enquanto isso o cartão ficava de fora
    do financeiro.

    Quem confere é quem tem a fatura aberta na frente, e é ele quem clica.
    Nada é gravado sem esse clique. Clicar duas vezes não duplica: a
    identidade de `lancamentos` é a mesma para o mesmo fato, e `gravar`
    devolve quantos foram repetidos — número que esta tela mostra, porque
    gravar 12 de 40 sem dizer por quê faz o dono achar que perdeu 28.
    """
    import fatura_pdf as _fpdf
    nome = arq.name
    with st.spinner(f"Lendo {nome}…"):
        if tipo_arq == "fatura_pdf":
            lancs, texto, erro = _fpdf.ler(arq.getvalue())
            _venc_txt = _vencimento_no_texto(texto)
        else:
            import fatura_inter as _fi
            lancs, cab, erro = _fi.ler(arq.getvalue())
            texto = ""
            _venc_txt = (cab or {}).get("vencimento", "")

    st.markdown(f"##### 🧾 {nome} — fatura de cartão")
    if erro:
        st.warning(f"**{nome}:** {erro}")
        if texto:
            with st.expander("O texto que saiu do PDF"):
                st.code(texto[:20000], language=None)
        return []

    # CLASSIFICADA COMO O EXTRATO: o cadastro de favorecidos dá a finalidade,
    # e o que não tem cadastro volta como fila — a mesma pergunta, uma vez.
    import lancamentos as _lan_cc
    _conta_fat = _lan_cc.CONTA_CARTAO + nome
    classificados, fila = classificar_fatura(lancs)
    fila = _enriquecer(fila, classificados, _conta_fat)

    _compras = [l for l in lancs if not l.get("pagamento")]
    _total = sum(abs(float(l.get("valor") or 0)) for l in _compras)
    c1, c2, c3 = st.columns(3)
    c1.metric("Lançamentos lidos", len(lancs))
    c2.metric("Compras", len(_compras))
    c3.metric("Total das compras", f"R$ {_fmt(_total)}")

    st.info(
        "**Confira antes de lançar.** A fatura foi lida e **ainda não foi "
        "gravada**. O Studio não lança fatura sozinho de propósito: ela é um "
        "desenho, e uma mudança de layout do banco vira número errado sem "
        "erro na tela. Compare a tabela abaixo com a fatura aberta — os "
        "valores, o total e as parcelas. Batendo, clique no botão no fim.")
    import pandas as _pd
    st.dataframe(
        _pd.DataFrame([{
            "data": l.get("data", ""), "descrição": l.get("descricao", ""),
            "valor": l.get("valor"),
            "parcela": (f"{l['parcela_n']}/{l['parcela_de']}"
                        if l.get("parcela_n") else ""),
            "é pagamento da fatura": "sim" if l.get("pagamento") else "",
        } for l in lancs]),
        use_container_width=True, hide_index=True,
        column_config={"valor": st.column_config.NumberColumn(
            format="R$ %.2f")})
    if texto:
        with st.expander("O texto cru do PDF — para conferir o que ficou de fora"):
            st.code(texto[:20000], language=None)

    # ── O CLIQUE QUE LANÇA ────────────────────────────────────────────────
    #
    # A chave carrega o NOME DO ARQUIVO: duas faturas na mesma tela têm dois
    # botões, e não um que grava a errada. Foi chave repetida que derrubou
    # esta tela em 25/09 (`StreamlitDuplicateElementKey: ext_fin_0`).
    _k_fat = "fat_ok_" + "".join(c for c in nome if c.isalnum())[:40]

    # O MÊS DO CAIXA. A compra do cartão pesa no mês em que a fatura é paga
    # (regra do dono: "a régua é o CAIXA"), e não na data da compra — a
    # parcela 7/10 vem com a data de março. O vencimento lido vem marcado;
    # quem tem a fatura aberta confirma junto com os valores.
    _comp_lida = competencia_da_fatura(lancs, _venc_txt)
    _opcoes = _meses_para_fatura(lancs, _comp_lida)
    _comp = st.selectbox(
        "Mês em que esta fatura é paga (vencimento) — é nele que as compras "
        "contam na meta e no LPV",
        _opcoes, index=(_opcoes.index(_comp_lida) if _comp_lida in _opcoes
                        else None),
        format_func=_rotulo_mes, placeholder="escolha o mês do vencimento",
        key=_k_fat + "_mes")
    if not _comp_lida:
        st.warning("Não achei o vencimento nesta fatura: escolha o mês acima.")
    st.caption(
        "Ao clicar você declara que conferiu estes valores contra a fatura. "
        "Nada foi gravado até aqui.")
    if st.button(f"✅ CONFIRMO que confere — lançar {len(lancs)} lançamento(s)",
                 key=_k_fat, use_container_width=True, disabled=not _comp):
        # O IMPORT VEM AQUI, e nao de fora: `_fatura` recebe (arq, tipo_arq,
        # usuario_logado) e NAO o modulo. A primeira versao usava `_lan` como
        # se ele existisse neste escopo — `NameError` no clique, e so no
        # clique. Foi o segundo verificador que pegou, que e para isso que
        # ele existe: nome lido antes de existir nao aparece no import.
        import lancamentos as _lan_fat
        _novos, _reps, _marc, _err = _lan_fat.gravar_fatura(
            classificados, _conta_fat, _comp, usuario_logado)
        if _err:
            st.error(f"Não consegui gravar: {_err}")
        else:
            # OS REPETIDOS TÊM NOME. Sem este número, gravar 12 de 40 parece
            # perda de 28 — e o dono refaz o trabalho à toa.
            _msg = (f"✅ {_novos} lançamento(s) gravado(s) em "
                    f"{_rotulo_mes(_comp)}.")
            if _reps:
                _msg += (f" {_reps} já estavam lá e foram ignorados — é o "
                         f"esperado se você já subiu esta fatura antes.")
            if _marc:
                _msg += (f" {_marc} já gravado(s) passaram a contar em "
                         f"{_rotulo_mes(_comp)}.")
            st.success(_msg)
            _conferir_custo_real(classificados, _comp)
    return fila


_MESES_TXT = ("janeiro", "fevereiro", "março", "abril", "maio", "junho",
              "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")


def _rotulo_mes(aaaa_mm):
    try:
        a, m = str(aaaa_mm).split("-")[:2]
        return f"{_MESES_TXT[int(m) - 1]}/{int(a)}"
    except (ValueError, IndexError):
        return str(aaaa_mm or "")


def _vencimento_no_texto(texto):
    """O "Vencimento 10/10/2026" do PDF. "" quando não acha."""
    import re as _re
    m = _re.search(r"vencimento\D{0,20}(\d{1,2}/\d{1,2}(?:/\d{2,4})?)",
                   str(texto or ""), _re.IGNORECASE)
    return m.group(1) if m else ""


def _datas_das_compras(lancs):
    fora = []
    for l in (lancs or []):
        d = str(l.get("data") or "")[:10]
        if len(d) == 10 and d[4] == "-" and not l.get("pagamento"):
            fora.append(d)
    return fora


def competencia_da_fatura(lancs, vencimento_txt):
    """AAAA-MM do vencimento. "" quando não dá para saber. Função pura.

    O Inter escreve "01/10", sem ano: o ano é o da compra mais recente, mais
    um quando o mês do vencimento vem antes dela (fatura de dezembro que
    vence em janeiro).
    """
    partes = [p for p in str(vencimento_txt or "").strip().split("/") if p]
    if len(partes) < 2 or not all(p.isdigit() for p in partes):
        return ""
    mes = int(partes[1])
    if not 1 <= mes <= 12:
        return ""
    if len(partes) >= 3:
        ano = int(partes[2])
        ano = ano + 2000 if ano < 100 else ano
        return f"{ano:04d}-{mes:02d}"
    datas = _datas_das_compras(lancs)
    if not datas:
        return ""
    ultima = max(datas)
    ano, mes_ultima = int(ultima[:4]), int(ultima[5:7])
    if mes < mes_ultima:
        ano += 1
    return f"{ano:04d}-{mes:02d}"


def _meses_para_fatura(lancs, lida=""):
    """Os meses que a pessoa pode escolher: da compra mais recente a dois
    meses depois dela, e o lido, se vier de fora disso."""
    datas = _datas_das_compras(lancs)
    from datetime import date as _d
    base = max(datas) if datas else _d.today().strftime("%Y-%m-%d")
    a, m = int(base[:4]), int(base[5:7])
    fora = []
    for i in range(-1, 3):
        mm = m + i
        aa = a + (mm - 1) // 12
        mm = (mm - 1) % 12 + 1
        fora.append(f"{aa:04d}-{mm:02d}")
    if lida and lida not in fora:
        fora.append(lida)
    return sorted(fora)


def sem_finalidade(linhas):
    """{"n", "total", "maiores"} das SAÍDAS sem finalidade. Função pura."""
    por_nome, n, total = {}, 0, 0.0
    for l in (linhas or []):
        try:
            v = float(l.get("valor") or 0)
        except (TypeError, ValueError):
            continue
        if v >= 0 or str(l.get("finalidade") or "").strip():
            continue
        n += 1
        total += -v
        nome = str(l.get("favorecido") or l.get("descricao") or "?")[:40]
        por_nome[nome] = por_nome.get(nome, 0.0) + (-v)
    maiores = sorted(por_nome.items(), key=lambda kv: -kv[1])[:5]
    return {"n": n, "total": round(total, 2),
            "maiores": [(k, round(v, 2)) for k, v in maiores]}


def classificar_fatura(lancs, cadastro=None):
    """(classificados, fila) das linhas de uma fatura de cartão.

    O pagamento da fatura anterior (a linha que a própria fatura marca como
    pagamento) não é compra: vai como FATURA DO CARTÃO, que fica fora do LPV
    e dos gastos — o dinheiro dele já saiu pelo extrato.
    """
    import favorecidos as _fv
    _base = []
    for l in (lancs or []):
        l = dict(l)
        if l.get("pagamento") and not l.get("finalidade"):
            l["finalidade"] = "FATURA DO CARTÃO"
        _base.append(l)
    return _fv.classificar(_base, cadastro)


def marcar_cheques_de_compra(lancs, certas):
    """O cheque compensado que casou com um cheque cadastrado de COMPRA
    (estoque ou envio) passa de CHEQUES para MERCADORIA. Pura (muda `lancs`).
    Devolve quantos mudaram."""
    import cheques as _chq
    n = 0
    for b in certas or []:
        l, ch = b.get("lancamento"), b.get("cheque") or {}
        if l is None or str(l.get("finalidade") or "").upper() != "CHEQUES":
            continue
        if _chq._num(ch.get("estoque")) or _chq._num(ch.get("envio")):
            # PELO CONTEÚDO, e não pela identidade: o casamento trabalha sobre
            # CÓPIAS das saídas (`cheques._saidas_do_extrato`), e `x is l`
            # nunca achava o lançamento original.
            chave = (str(l.get("data")), str(l.get("descricao")), float(l.get("valor") or 0))
            for x in lancs:
                if (str(x.get("data")), str(x.get("descricao")), float(x.get("valor") or 0)) == chave \
                        and str(x.get("finalidade") or "").upper() == "CHEQUES":
                    x["finalidade"] = "MERCADORIA"
                    n += 1
                    break
    return n


def _processar(arq, _itau, _inter, _fv, _lan, usuario_logado):
    """Lê um arquivo, classifica e grava. Cada bloco diz o que aconteceu."""
    nome = arq.name
    dados = arq.getvalue()
    with st.spinner(f"Lendo {nome}…"):
        if nome.lower().endswith(".csv"):
            lancs, cab, erro = _inter.ler(dados)
            conta = f"inter-{cab.get('conta', '?')}"
        else:
            lancs, cab, erro = _itau.ler(dados)
            conta = f"itau-{cab.get('conta', '?')}"
    if erro:
        st.error(f"**{nome}:** {erro}")
        return []
    if not lancs:
        st.warning(f"**{nome}:** nenhum lançamento reconhecido no arquivo.")
        return []

    # O que o PRÓPRIO extrato já resolve não pode virar pergunta.
    #
    # "CH COMPENSADO 001 000504" é cheque, "SISPAG SALARIOS" é folha,
    # "BUSINESS 6202-5907" é fatura do cartão — está na descrição, e o leitor
    # já devolve isso em `tipo`. Sem esta linha, 49 lançamentos que o sistema
    # entende sozinho caíam na fila do dono para ele responder um a um.
    # BOLETO PAGO sem cadastro na aba Boletos é mercadoria (dono, 19/10).
    try:
        import cheques as _chq_bol
        _boletos_sem = finalidade_dos_boletos(lancs, _chq_bol.carregar())
    except Exception:
        _boletos_sem = []
    for _l in lancs:
        if not _l.get("finalidade") and _l.get("tipo") in POR_TIPO:
            _l["finalidade"] = POR_TIPO[_l["tipo"]]
    # O CHEQUE RECEBE A FINALIDADE DO QUE PAGOU (dono, 21/12). "CHEQUES" é a
    # forma de pagamento, e a DRE não sabe em que linha pô-lo. O cheque que
    # casa COM CERTEZA com um cheque cadastrado (folha + valor) é de compra —
    # o cadastro dele tem estoque e envio — e entra como MERCADORIA, no CMV.
    # O que não casa fica CHEQUES, e a DRE avisa quanto falta dizer.
    try:
        import cheques as _chq_fin
        marcar_cheques_de_compra(lancs, _chq_fin.baixas_pelo_extrato(_chq_fin.carregar(), lancs)[0])
    except Exception:
        pass
    if _boletos_sem:
        st.info(f"🧾 **{len(_boletos_sem)} boleto(s) pago(s) sem cadastro na aba "
                "Boletos entraram como MERCADORIA:** "
                + " · ".join(f"{_l.get('data')} {_rot.tela('R$ ' + _fmt(-float(_l.get('valor') or 0)))}"
                             f" {str(_l.get('descricao') or '')[:40]}" for _l in _boletos_sem[:8])
                + ". Cadastre os próximos na aba Boletos para entrarem no "
                  "provisionado pelo vencimento.")

    classificados, fila = _fv.classificar(lancs)
    # A fila ganha o que falta para a pergunta fazer sentido: de que conta,
    # em que sentido, e com que descrição. "MARTINSOUSA · 5x · 36.272,40" não
    # dá para responder — entrada e saída do mesmo nome são coisas opostas.
    fila = _enriquecer(fila, classificados, conta)
    # O que a API do Inter já gravou com outro texto não entra de novo
    # (`extrato_inter_api.ja_trazidos`).
    _pular = set()
    if conta.startswith("inter-"):
        try:
            import extrato_inter_api as _api_csv
            _pular = _api_csv.ja_trazidos(classificados, _lan.carregar(), conta)
        except Exception:
            _pular = set()
    novos, repetidos, erro_g = _lan.gravar(classificados, conta, usuario_logado,
                                           pular=_pular)
    repetidos += len(_pular)
    if erro_g:
        st.error(f"**{nome}:** li o arquivo, mas não consegui gravar — {erro_g}")
        return []
    _gravar_saldos_do_arquivo(cab, conta, nome)

    _completar_nomes_da_tela(classificados, conta, _lan, usuario_logado, nome)

    _periodo = cab.get("periodo") or cab.get("período") or ""
    st.success(
        f"**{nome}** · {conta} · {_periodo}  \n"
        f"{novos} lançamento(s) novo(s) gravado(s)"
        + (f" · {repetidos} já estavam lá (não duplicados)" if repetidos else "")
    )
    _nao_lidas = cab.get("_linhas_nao_lidas")
    _inc = extrato_incompleto(
        _periodo, len(lancs),
        (len(lancs) + _nao_lidas) if _nao_lidas is not None else None)
    if _inc:
        st.warning(f"**{nome}: o extrato parece incompleto.** {_inc}")

    # ── O CUSTO FIXO E AS ASSINATURAS DO MÊS, PELO EXTRATO (06/10) ────────
    _conferir_custo_real(classificados)

    # ── A BAIXA DOS CHEQUES, AQUI, JUNTO COM O RESTO ─────────────────────
    #
    # O débito do cheque já estava no extrato e ninguém ligava os dois. Pior: a
    # tela dos cheques AFIRMAVA que ligava, e quem lia aquilo deixava de dar
    # baixa esperando que o Studio desse — o cheque ficava em aberto para
    # sempre, inflando o comprometido do mês.
    #
    # É o mesmo momento em que o extrato já ensina a finalidade de cada linha:
    # o arquivo acabou de chegar, e é aqui que ele tem o que dizer.
    #
    # SÓ O CASAMENTO EXATO É APLICADO SOZINHO. O de data próxima é mostrado
    # para conferência: dois cheques de R$ 1.500 na mesma semana casariam com
    # a saída errada, e baixar o cheque errado tira do comprometido do mês um
    # valor que ainda vai sair — erro que se disfarça de conferência feita.
    try:
        import cheques as _chq
        _cert, _duv = _chq.baixas_pelo_extrato(_chq.carregar(), classificados)
        if _cert:
            _feitas, _erros_baixa = _chq.aplicar_baixas(_cert, usuario_logado)
            if _feitas:
                st.success(
                    f"🧾 **{_feitas} cheque(s) baixado(s) pelo extrato** — "
                    + ", ".join(
                        f"folha {b['cheque'].get('folha') or '—'} "
                        f"({_rot.tela('R$ ' + _fmt(_chq._num(b['cheque'].get('valor'))))})"
                        for b in _cert[:8])
                    + ("…" if len(_cert) > 8 else ""))
            for _e in _erros_baixa:
                st.warning(_e)
        if _duv:
            with st.expander(
                    f"🧾 {len(_duv)} cheque(s) podem ter sido debitados — "
                    "confira antes"):
                st.caption(
                    "O valor bate, mas a data do extrato não é a do "
                    "vencimento. Não dei baixa: se houver dois cheques do "
                    "mesmo valor na semana, a baixa iria no errado. Confirme "
                    "na aba Cheques.")
                import pandas as _pd_baixa
                st.dataframe(
                    _pd_baixa.DataFrame([{
                        "folha": b["cheque"].get("folha", ""),
                        "vencimento": _chq.data_br(b["cheque"].get("vencimento")),
                        "valor": _chq._num(b["cheque"].get("valor")),
                        "saiu em": _chq.data_br(b["lancamento"].get("data")),
                        "dias": b["dias"],
                    } for b in _duv]),
                    use_container_width=True, hide_index=True,
                    column_config=_rot.config(
                        ["folha", "vencimento", "valor", "saiu em", "dias"],
                        st, tipos={"valor": "brl"}))
    except Exception as _e_baixa:
        # A baixa nunca pode impedir a importação do extrato: o extrato é o
        # dado, a baixa é a conveniência.
        st.caption(f"Não consegui conferir os cheques deste extrato: "
                   f"{type(_e_baixa).__name__}")

    _saida = sum(-l["valor"] for l in classificados if l["valor"] < 0)
    _entrada = sum(l["valor"] for l in classificados if l["valor"] > 0)
    c1, c2, c3 = st.columns(3)
    c1.metric("Saiu", f"R$ {_fmt(_saida)}")
    c2.metric("Entrou", f"R$ {_fmt(_entrada)}")
    c3.metric("Sem classificação", f"{len(fila)} nome(s)")
    # A pergunta não é feita aqui: ela é feita UMA vez, com a fila de todos
    # os arquivos juntos. Ver `pagina`.
    return fila


def finalidade_dos_boletos(lancs, boletos_cadastrados):
    """Põe a finalidade nas linhas "BOLETO PAGO" do extrato. [sem cadastro].

    Dono, 19/10: "boleto bancário, quase sempre será compra de mercadoria".
    O boleto que paga um registro da aba Boletos (mesma conta da baixa,
    `cheques.baixas_pelo_extrato`, certas ou duvidosas) fica BOLETO: o
    estoque dele já entra como mercadoria quando ele é baixado. O resto vira
    MERCADORIA — antes ficava "BOLETO" calado, sem pergunta, e caía em "não
    classificada" na Home (R$ 1.385 em outubro). Devolve as linhas que
    entraram como mercadoria, para a tela mostrar e o dono corrigir a exceção.
    """
    import cheques as _chq_b
    alvo = [l for l in (lancs or [])
            if l.get("tipo") == "boleto" and not str(l.get("finalidade") or "").strip()]
    if not alvo:
        return []
    abertos = [c for c in (boletos_cadastrados or [])
               if _chq_b.eh_tipo(c, "BOLETO") and _chq_b.esta_aberto(c)]
    certas, duvidosas = _chq_b.baixas_pelo_extrato(abertos, alvo) if abertos else ([], [])
    chave = lambda l: (str(l.get("data")), round(float(l.get("valor") or 0), 2),
                       str(l.get("descricao") or ""))
    pagos = {chave(b["lancamento"]) for b in list(certas) + list(duvidosas)}
    sem = []
    for l in alvo:
        if chave(l) in pagos:
            l["finalidade"] = "BOLETO"
        else:
            l["finalidade"] = "MERCADORIA"
            sem.append(l)
    return sem


# O tipo que o leitor do extrato já identifica, e a finalidade dele.
# Cheque, fatura e boleto são FORMA de pagamento, não finalidade — entram com
# o próprio nome e ficam no bloco "falta abrir" da Home, esperando alguém dizer
# o que aquele cheque pagou.
POR_TIPO = {
    "cheque": "CHEQUES",
    "fatura_cartao": "FATURA DO CARTÃO",
    "boleto": "BOLETO",
    "folha": "FOLHA",
    "debito_auto": "CUSTO FIXO",
    "tarifa": "TARIFA BANCÁRIA",
    "emprestimo": "NÃO OPERACIONAL",
    "aplicacao": "APLICACAO",
}


def _enriquecer(fila, classificados, conta):
    """Põe sentido, conta e exemplo de descrição em cada item da fila.

    Sem isso a pergunta não tem resposta possível: o mesmo nome entrando e
    saindo são finalidades opostas — recebido da Little Glass é repasse de
    plataforma, enviado para ela é transferência entre contas.

    Quando o nome aparece nos dois sentidos, ele vira DUAS perguntas, porque
    são duas respostas.
    """
    porta = {}
    for l in classificados:
        if l.get("classificado"):
            continue
        nome = (l.get("favorecido") or l.get("razao_social")
                or l.get("descricao") or "")
        if not nome:
            continue
        sentido = "entrada" if float(l.get("valor") or 0) > 0 else "saida"
        d = porta.setdefault((nome, sentido), {
            "favorecido": nome, "sentido": sentido, "conta": conta,
            "n": 0, "total": 0.0, "exemplo": "", "datas": [], "itens": []})
        # CADA LANÇAMENTO VAI JUNTO. Juntar as parcelas numa pergunta só não
        # pode tirar do dono a conferência linha a linha (06/10: "como vou
        # conferir com ele juntando?").
        d["itens"].append({"data": str(l.get("data") or ""),
                           "descricao": str(l.get("descricao") or "")[:80],
                           "valor": abs(float(l.get("valor") or 0)),
                           "conta": conta})
        d["n"] += 1
        d["total"] += abs(float(l.get("valor") or 0))
        d["exemplo"] = d["exemplo"] or str(l.get("descricao") or "")[:58]
        d["datas"].append(str(l.get("data") or ""))
    return sorted(porta.values(), key=lambda x: -x["total"])


def juntar_filas(filas):
    """As filas de vários extratos viram UMA, sem nome repetido. Pura.

    A RESPOSTA É POR NOME E SENTIDO — não por arquivo.
    `favorecidos.salvar(favorecido, finalidade, sentido, ...)` guarda assim,
    e vale para o passado inteiro. Então o mesmo APEXIMP saindo em dois
    extratos é UMA pergunta: responder a primeira já responde a segunda, e a
    segunda ficava na tela sem ter o que gravar.

    Entrada e saída continuam separadas de propósito: recebido da Little
    Glass é repasse de plataforma, enviado para ela é transferência entre
    contas. Mesmo nome, respostas opostas.

    Soma `n` e `total`, junta as datas e guarda as contas em que o nome
    apareceu — a pergunta fica com o quadro completo, não com o do primeiro
    arquivo que chegou.
    """
    import favorecidos as _fv_j
    junto = {}
    for item in (filas or []):
        # Pela CHAVE do cadastro, e não pelo texto: "HERING 04/06" e
        # "HERING 05/06" são a mesma loja, e a resposta grava pela chave.
        chave = (_fv_j.chave(item.get("favorecido")) or
                 (item.get("favorecido") or "").strip().upper(),
                 item.get("sentido") or "saida")
        item = dict(item, favorecido=_fv_j.sem_parcela(item.get("favorecido")))
        d = junto.get(chave)
        if d is None:
            junto[chave] = dict(item, datas=list(item.get("datas") or []),
                                itens=list(item.get("itens") or []))
            continue
        d["n"] = (d.get("n") or 0) + (item.get("n") or 0)
        d["total"] = (d.get("total") or 0.0) + (item.get("total") or 0.0)
        d["datas"] = list(d.get("datas") or []) + list(item.get("datas") or [])
        d["itens"] = list(d.get("itens") or []) + list(item.get("itens") or [])
        d["exemplo"] = d.get("exemplo") or item.get("exemplo") or ""
        _c1, _c2 = str(d.get("conta") or ""), str(item.get("conta") or "")
        if _c2 and _c2 not in _c1:
            d["conta"] = f"{_c1} e {_c2}" if _c1 else _c2
    return sorted(junto.values(), key=lambda x: -(x.get("total") or 0.0))


def chave_do_item(item):
    """A chave do widget: identidade do item, não posição na lista.

    `ext_fin_{i}` era única dentro de UM arquivo e repetia entre arquivos —
    foi o que derrubou a tela. Identidade não repete, e ainda sobrevive a
    reordenar a fila sem trocar a resposta de lugar. Linha sem destinatário
    leva o id do lançamento: quatro "PIX ENVIADO" são quatro linhas.
    """
    bruto = (f"{(item.get('favorecido') or '')}|{item.get('sentido') or ''}"
             + ("|" + "|".join(item.get("ids") or []) if item.get("sem_destinatario") else ""))
    return "".join(c if c.isalnum() else "_" for c in bruto.upper())[:60]


def _buscar_inter(usuario_logado=None):
    """O extrato do Inter pela API, sem exportar CSV (dono, 09/10).

    Mostra ANTES de gravar: o formato da resposta veio de fonte de terceiros
    e só a primeira chamada real o confirma (`extrato_inter_api`). Só busca no
    clique — a API aceita 10 consultas por minuto.
    """
    from datetime import datetime
    import placar_core as _pc
    import extrato_inter_api as _api
    import lancamentos as _lan
    contas = _api.configuradas()
    if not contas:
        return
    # A BUSCA AUTOMÁTICA (13/10, `inter_auto.py`) grava sozinha a cada 30
    # min; aqui só se mostra a última volta. O botão abaixo continua para
    # buscar um período mais antigo.
    import inter_auto as _ia
    _txt_auto, _erro_auto = _ia.resumo_status()
    if _txt_auto:
        (st.warning if _erro_auto else st.caption)(_txt_auto)
    else:
        st.caption("Busca automática do Inter: ainda não rodou desde o "
                   "último reinício do Studio.")
    with st.expander("🔄 Buscar do Inter, direto do banco", expanded=False):
        hoje = datetime.now(_pc.FUSO).date()
        c1, c2 = st.columns(2)
        ini = c1.date_input("De", hoje.replace(day=1), key="api_inter_ini",
                            format="DD/MM/YYYY")
        fim = c2.date_input("Até", hoje, key="api_inter_fim",
                            format="DD/MM/YYYY")
        if st.button("Buscar", key="api_inter_buscar"):
            gravados = _lan.carregar()
            res = {}
            for rot, pref, conta in contas:
                lancs, erro = _api.buscar(pref, ini, fim)
                res[rot] = {"conta": conta, "lancs": lancs, "erro": erro,
                            "novos": _api.novos(lancs, gravados, conta)}
            st.session_state["api_inter_res"] = res
        res = st.session_state.get("api_inter_res")
        if not res:
            return
        total = 0
        for rot, r in res.items():
            st.markdown(f"**{rot}** · `{r['conta']}`")
            if r["erro"]:
                st.error(f"{rot}: não consegui buscar — {r['erro']}")
                continue
            st.caption(f"{len(r['lancs'])} lançamento(s) no período · "
                       f"{len(r['novos'])} ainda não gravado(s)")
            if r["novos"]:
                total += len(r["novos"])
                st.dataframe(
                    [{"data": l["data"].strftime("%d/%m/%Y"),
                      "descrição": l["descricao"],
                      "favorecido": l["favorecido"], "valor": l["valor"]}
                     for l in r["novos"]],
                    use_container_width=True, hide_index=True,
                    column_config=_rot.config(
                        ["data", "descrição", "favorecido", "valor"], st,
                        tipos={"valor": "brl"}))
        if total and st.button(f"💾 Gravar {total} lançamento(s)",
                               type="primary", key="api_inter_gravar"):
            for rot, r in res.items():
                if r["erro"] or not r["novos"]:
                    continue
                n, _rep, erro = _lan.gravar(r["novos"], r["conta"],
                                            usuario_logado)
                if erro:
                    st.error(f"{rot}: não consegui gravar — {erro}")
                else:
                    st.success(f"{rot}: {n} gravado(s). Os sem finalidade "
                               "estão em 🏷️ Finalidades.")
            st.session_state.pop("api_inter_res", None)


def extrato_incompleto(periodo, n_lancamentos, linhas_no_arquivo=None):
    """O aviso quando falta lançamento — dizendo DE QUEM é a falta. Pura.

    FORMA 10 (13/10): este aviso culpava o banco sem abrir o arquivo. O
    extrato do Itaú tinha 60 lançamentos, o leitor lia 2 (parava no tamanho
    que o arquivo declara, `planilha_xlsx`), e a tela mandava "exporte de
    novo" — o dono exportou duas vezes à toa.

    Agora o aviso MEDE: `linhas_no_arquivo` são as linhas com data que o
    arquivo tem (o leitor conta). Se o Studio leu menos do que isso, a falta
    é do Studio, e a tela diz. Só sem essa contagem, ou com o arquivo inteiro
    curto, ele fala do período — contado no arquivo inteiro, e sem mandar
    exportar de novo como primeira saída. "" quando parece normal.
    """
    n = int(n_lancamentos or 0)
    if linhas_no_arquivo is not None and int(linhas_no_arquivo) > n:
        return (f"O arquivo tem {int(linhas_no_arquivo)} linha(s) de lançamento "
                f"e o Studio leu {n}. A falta é do Studio, não do banco — não "
                "precisa exportar de novo; avise para corrigir a leitura.")
    import re as _re_p
    from datetime import date as _d_p
    datas = _re_p.findall(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(periodo or ""))
    if len(datas) < 2:
        return ""
    try:
        a, b = [_d_p(int(y), int(m), int(d)) for d, m, y in datas[:2]]
    except ValueError:
        return ""
    dias = abs((b - a).days)
    if dias > 20 and n < 3:
        return (f"O período tem {dias} dias e o arquivo inteiro traz só {n} "
                "lançamento(s) — o Studio leu todas as linhas dele. Se no "
                "banco aparecem mais, a exportação veio cortada.")
    return ""


def fila_dos_gravados(lancamentos, cadastro=None):
    """A fila de nomes SEM finalidade entre os lançamentos JÁ GRAVADOS. Pura.

    Uma linha por loja (a parcela sai do nome) e sentido, com cada lançamento
    em `itens` — data, descrição original, valor e de onde veio — para o
    dono identificar o que é cada compra. Responder a loja uma vez classifica
    todas as compras e parcelas dela (dono, 07/10: "o sistema classificar 1
    só para eu colocar a finalidade, fazendo isso preenche as demais").
    """
    import favorecidos as _fv_g
    classificados, _ = _fv_g.classificar(lancamentos or [], cadastro)
    porta = {}
    for l in classificados:
        if l.get("classificado"):
            continue
        nome = _fv_g.sem_parcela(l.get("favorecido") or l.get("razao_social")
                                 or l.get("descricao") or "")
        if not nome:
            continue
        v = float(l.get("valor") or 0)
        sentido = "entrada" if v > 0 else "saida"
        # SEM DESTINATÁRIO (20/10): "PIX ENVIADO" sem razão social não é um
        # nome — é o tipo da operação. Somados, quatro PIX viravam "R$ 3.000"
        # sem dizer de quem; cadastrados, todo PIX futuro herdaria a resposta.
        # Cada um vira a sua linha, com a data e o valor, e a resposta vale
        # só para ela (`lancamentos.atualizar`).
        sem_dest = _fv_g.sem_destinatario(nome)
        k = ((_fv_g.chave(nome) or nome.upper(), sentido, str(l.get("id") or id(l)))
             if sem_dest else (_fv_g.chave(nome) or nome.upper(), sentido))
        d = porta.setdefault(k, {"favorecido": nome, "sentido": sentido,
                                 "conta": "", "n": 0, "total": 0.0,
                                 "exemplo": "", "datas": [], "itens": [],
                                 "sem_destinatario": sem_dest, "ids": []})
        if l.get("id"):
            d["ids"].append(str(l.get("id")))
        d["n"] += 1
        d["total"] += abs(v)
        d["exemplo"] = d["exemplo"] or str(l.get("descricao") or "")[:58]
        d["datas"].append(str(l.get("data") or ""))
        _conta = str(l.get("conta") or "")
        if _conta and _conta not in d["conta"]:
            d["conta"] = (d["conta"] + " e " + _conta) if d["conta"] else _conta
        d["itens"].append({"data": str(l.get("data") or ""),
                           "descricao": str(l.get("descricao") or "")[:80],
                           "valor": abs(v), "conta": _conta,
                           # A compra que a linha mostra é ESTA: a justificativa
                           # vai só para ela (dono, 25/12).
                           "id": str(l.get("id") or "")})
    return sorted(porta.values(), key=lambda x: -x["total"])


def casamentos_fixos(fila, linhas_cf, linhas_as):
    """{chave_do_item: (finalidade, motivo, origem, item, palavra)}. Pura.

    Primeiro a palavra inteira, a regra de `custo_real.nomes_do_item` — a que
    atualiza o valor do mês. Sem ela, a palavra PARECIDA
    (`custo_real.parecido`): KLING no cadastro, KLINGAI.COM na fatura. Aí
    `palavra` é a grafia do extrato, que o Salvar ensina ao cadastro.
    """
    import assinaturas as _as
    import custo_real as _cr_s
    alvos = []
    for origem, linhas in (("Custo fixo", linhas_cf), ("Assinatura", linhas_as)):
        for l in (linhas or []):
            item = str(l.get("item") or "").strip()
            for n in _cr_s.nomes_do_item(l):
                alvos.append((n, origem, item or n))
    fora = {}
    for it in (fila or []):
        if (it.get("sentido") or "saida") != "saida":
            continue
        lanc = {"descricao": it.get("favorecido", ""),
                "favorecido": it.get("exemplo", "")}
        for n, origem, item in alvos:
            if _as._casa(lanc, {"favorecido": n}):
                fora[chave_do_item(it)] = ("CUSTO FIXO", f"{origem} › {item}",
                                           origem, item, "")
                break
        else:
            for n, origem, item in alvos:
                w = _cr_s.parecido(lanc, n)
                if w:
                    fora[chave_do_item(it)] = (
                        "CUSTO FIXO", f"{origem} › {item} (no extrato: {w})",
                        origem, item, w)
                    break
    return fora


def sugerir_fixos(fila, linhas_cf, linhas_as):
    """{chave_do_item: (finalidade, motivo)} para nomes que JÁ são custo fixo
    ou assinatura. Função pura.

    Dono, 06/10: "o nome já diz o que é e meu custo fixo está exatamente com
    esse nome". HOSTGATOR estava no Custo fixo e CLAUDE nas Assinaturas, e a
    fila perguntava os dois. Assinatura também é CUSTO FIXO — palavra do dono
    (`composicao.py:122`). O casamento é `casamentos_fixos`.

    É SUGESTÃO: vem marcada na tabela e só grava no "Salvar".
    """
    return {k: v[:2] for k, v in
            casamentos_fixos(fila, linhas_cf, linhas_as).items()}


def aprendizados(fila, linhas, massa, casamentos, vazio="— escolher —"):
    """[(origem, item, palavra)] a ensinar ao cadastro neste Salvar. Pura.

    Só com a linha gravada como custo fixo (`FINS_COM_ITEM`) — a mesma regra
    de `respostas_da_fila` para dizer qual finalidade valeu.

    O ITEM DA LINHA MANDA (dono, 07/11). Escolhido o item:
      - é o que o Studio reconheceu pela palavra inteira → nada a aprender;
      - é o reconhecido pela palavra PARECIDA → aprende a grafia do extrato;
      - é OUTRO item (ANTHROPIC → Claude Code) → aprende o nome da linha.
    "Sem item" na linha é quem disse que não é aquele item. Linha sem a
    coluna (fila antiga) segue o casamento, como antes.
    Linha SEM DESTINATÁRIO nunca ensina: "PIX ENVIADO" casaria com tudo.
    """
    fora = []
    for item, l in zip(fila or [], linhas or []):
        if finalidade_da_linha(l, massa, vazio).upper() not in FINS_COM_ITEM:
            continue
        c = (casamentos or {}).get(chave_do_item(item))
        if "item" not in l:
            if c and c[4]:
                fora.append((c[2], c[3], c[4]))
            continue
        esc = item_da_linha(l)
        if not esc:
            continue
        if c and (c[2], c[3]) == esc:
            if c[4]:
                fora.append((c[2], c[3], c[4]))
            continue
        nome = str(item.get("favorecido") or "").strip()
        if nome and not item.get("sem_destinatario"):
            fora.append((esc[0], esc[1], nome))
    return fora


def gravar_apelidos(aprendidos, usuario=""):
    """Acrescenta a grafia do extrato ao «Como aparece no extrato». (n, erros).

    Relê o cadastro SEM CACHE antes de regravar: as duas abas são regravadas
    inteiras, e uma cópia de minutos atrás apagaria o que alguém acabou de
    editar. Leitura vazia não grava nada — vazio aqui é falha de leitura.
    """
    import pandas as pd
    import assinaturas as _as
    import custo_fixo as _cf
    import custo_real as _cr
    por = {}
    for origem, item, palavra in (aprendidos or []):
        por.setdefault(origem, []).append((item, palavra))
    n, erros = 0, []
    for origem, ler, gravar in (
            ("Custo fixo",
             lambda: (_cf.carregar.clear(), _cf.carregar("custo_fixo"))[1],
             lambda ls: _cf.salvar("custo_fixo", pd.DataFrame(ls), usuario)),
            ("Assinatura",
             lambda: (_as.carregar.clear(), _as.carregar())[1],
             lambda ls: _as.salvar(ls, usuario))):
        if origem not in por:
            continue
        try:
            dados = ler()
            # Célula vazia da grade vem NaN, e str(NaN) gravaria "nan".
            linhas = (dados.fillna("").to_dict("records")
                      if hasattr(dados, "fillna") else list(dados or []))
        except Exception as e:
            erros.append(f"{origem}: {type(e).__name__}")
            continue
        if not linhas:
            erros.append(f"{origem}: não consegui ler o cadastro")
            continue
        mudou = 0
        for item, palavra in por[origem]:
            for l in linhas:
                if str(l.get("item") or "").strip() != item:
                    continue
                novo = _cr.com_apelido(l, palavra)
                if novo != str(l.get("favorecido") or ""):
                    l["favorecido"] = novo
                    mudou += 1
        if not mudou:
            continue
        ok, msg = gravar(linhas)
        if ok:
            n += mudou
        else:
            erros.append(f"{origem}: {msg}")
    return n, erros


def _gravar_saldos_do_arquivo(cab, conta, nome_arq):
    """O saldo que o banco escreveu no arquivo (3b). Só vai ao Google quando
    muda: esta tela roda a cada clique enquanto o arquivo está anexado, e a
    comparação é contra o `saldos.carregar` (cache de 5 min)."""
    try:
        import saldos as _sd
        novos = _sd.do_itau(cab, conta)
        if not novos or not _sd.a_gravar(novos, _sd.carregar()):
            return
        n, erro = _sd.gravar(novos)
    except Exception as e:
        n, erro = 0, f"{type(e).__name__}: {str(e)[:100]}"
    if erro:
        st.caption(f"⚠️ {nome_arq}: não guardei o saldo do extrato — {erro}")
    elif n:
        st.caption(f"🏦 {nome_arq}: {n} saldo(s) de fim de dia guardado(s).")


_MSG_COMPLETAR = "ext_compl_msg"


def _completar_nomes(por_id, usuario_logado, grupo=()):
    """O clique do «Completar o nome». Callback: grava antes do redesenho."""
    import lancamentos as _lan_c
    n, erro = _lan_c.completar_favorecidos(por_id, usuario_logado, grupo)
    st.session_state[_MSG_COMPLETAR] = (
        ("error", f"Não completei os nomes: {erro}") if erro else
        ("success", f"✍️ Nome completado em {n} lançamento(s) já gravado(s)."))


def _completar_nomes_da_tela(classificados, conta, _lan, usuario_logado, nome_arq):
    """O PASSADO DO ITAÚ (opção A, 25/12): a linha já gravada SEM nome que
    este arquivo traz com nome. Mostra ANTES quantas finalidades mudam, e só
    grava no clique — e só o nome."""
    _msg = st.session_state.pop(_MSG_COMPLETAR, None)
    if _msg:
        (st.error if _msg[0] == "error" else st.success)(_msg[1])
    try:
        _grav = _lan.carregar()
        por_id = _lan.nomes_a_completar(classificados, conta, _grav)
        grupo = _lan.do_grupo_a_marcar(classificados, conta, _grav)
        muda = _lan.finalidades_que_mudam(_grav, por_id, grupo) if (por_id or grupo) else []
    except Exception as e:
        st.caption(f"Não conferi os nomes das linhas já gravadas: {type(e).__name__}")
        return
    if not por_id and not grupo:
        return
    _n_ml = sum(1 for _d, _a, _b in muda if str(_b).upper() == "MERCADO LIVRE")
    st.info(_rot.tela(
        f"✍️ **{len(por_id)} lançamento(s) já gravado(s) estão sem o nome** que este "
        f"arquivo traz"
        + (f", e {len(grupo)} são entrada de empresa do grupo (viram transferência entre "
           f"contas)" if grupo else "")
        + f". Completar grava só isso — finalidade fixada, lápis e justificativa ficam "
        f"como estão. **{len(muda)} mudam de finalidade**, {_n_ml} para MERCADO LIVRE."))
    if muda:
        import pandas as pd
        with st.expander(f"Ver as {len(muda)} que mudam de finalidade", expanded=False):
            st.dataframe(pd.DataFrame([{
                "data": d.get("data", ""), "nome": d.get("favorecido", "")[:50],
                "valor": d.get("valor", 0.0), "hoje": a or "—", "passa a ser": b or "—"}
                for d, a, b in muda]), use_container_width=True, hide_index=True,
                column_config={"valor": st.column_config.NumberColumn(format="R$ %.2f")})
    st.button(f"✍️ Completar {len(set(por_id) | set(grupo))} lançamento(s)",
              key=f"ext_compl_{conta}_{nome_arq}", on_click=_completar_nomes,
              args=(por_id, usuario_logado, sorted(grupo)))


def _fixos_cadastrados():
    """(custo fixo, assinaturas) como listas de dicionários. [] na falha."""
    try:
        import custo_fixo as _cf
        g = _cf.carregar("custo_fixo")
        cf = g.to_dict("records") if not g.empty else []
    except Exception:
        cf = []
    try:
        import assinaturas as _as
        as_ = _as.carregar() or []
    except Exception:
        as_ = []
    return cf, as_


def _perguntar(fila, _fv, usuario_logado):
    """A fila de nomes novos numa TABELA: marcar, escolher, salvar tudo.

    Dono, 06/10: "não dá para eu preencher um por um (...) eu preciso
    visualizar quantas compras existem". Era um selectbox e um botão por
    nome, e só os 15 primeiros apareciam — o resto esperava calado.
    Agora: a fila inteira, quantas compras e quanto cada nome soma, a
    finalidade em massa para os marcados, e UM botão que grava tudo
    (`favorecidos.salvar_varios`, uma ida ao Google).
    """
    import pandas as pd
    ESCOLHA = "— escolher —"
    _opcoes = _finalidades_conhecidas(_fv)
    SETA = {"entrada": "🟢 entrou", "saida": "🔴 saiu"}
    _cad_fx = _fixos_cadastrados()
    _casa_fx = casamentos_fixos(fila, *_cad_fx)
    _opcoes_item = opcoes_de_item(*_cad_fx)
    _sug = {k: v[:2] for k, v in _casa_fx.items()}
    _n_compras = sum(int(i.get("n") or 0) for i in fila)
    _total = sum(float(i.get("total") or 0) for i in fila)
    st.markdown(_rot.tela(
        f"**{len(fila)} nome(s) sem finalidade · {_n_compras} lançamento(s) · "
        f"R$ {_fmt(_total)}**"
        + (f" · {len(_sug)} reconhecido(s) no Custo fixo/Assinaturas, já "
           "marcados" if _sug else "")))

    def _periodo(item):
        ds = sorted(d for d in (item.get("datas") or [])
                    if len(str(d)) >= 10 and str(d)[4] == "-")
        if not ds:
            return ""
        a, b = ds[0], ds[-1]
        return (f"{a[8:10]}/{a[5:7]}" if a == b
                else f"{a[8:10]}/{a[5:7]} a {b[8:10]}/{b[5:7]}")

    # UMA COMPRA DE VERDADE NA LINHA, e não a soma (dono, 07/10: "se as
    # compras vierem somadas em uma só eu não vou conseguir identificar (...)
    # o sistema classificar 1 só para eu colocar a finalidade, e preencher as
    # demais sozinho"). A linha mostra a compra mais recente daquele nome; as
    # outras parcelas e compras do mesmo nome são preenchidas junto.
    _rep = [representante(i) for i in fila]
    # A SUGESTÃO: o último texto escrito para o mesmo nome (dono, 25/12).
    # `carregar` tem cache de 2 min — não vai ao Google a cada tecla.
    try:
        import lancamentos as _lan_sug
        _ultimas = ultimas_justificativas(_lan_sug.carregar())
    except Exception:
        _ultimas = {}
    df = pd.DataFrame([{
        "marcar": chave_do_item(i) in _sug,
        "nome": (str(i.get("favorecido") or "")[:40] + " · sem destinatário no extrato"
                 if i.get("sem_destinatario") else str(i.get("favorecido") or "")[:60]),
        "compra": r["descricao"],
        "data": r["data"],
        "valor": r["valor"],
        "preenche junto": max(int(i.get("n") or 0) - 1, 0),
        "sentido": SETA.get(i.get("sentido"), i.get("sentido") or ""),
        "período": _periodo(i),
        "finalidade": (_sug.get(chave_do_item(i)) or ("",))[0] or ESCOLHA,
        # AO LADO DA FINALIDADE (dono, 09/11): a coluna Item ficava depois de
        # "reconhecido", fora da largura da tabela, e ele não a achava. E a
        # finalidade nova, que a lista de seleção não deixa digitar.
        NOVA_FIN: "",
        "item": (f"{_casa_fx[chave_do_item(i)][2]} › {_casa_fx[chave_do_item(i)][3]}"
                 if chave_do_item(i) in _casa_fx else SEM_ITEM),
        JUSTIF: "",
        "sugestão": sugestao_para(i.get("favorecido"), _ultimas),
        "reconhecido": (_sug.get(chave_do_item(i)) or ("", ""))[1],
        "onde": str(i.get("conta") or "")[:60],
    } for i, r in zip(fila, _rep)])

    with st.form("ext_fila_form"):
        # SEM vertical_alignment (31/12): com "bottom" o Salvar do formulário
        # deixa de receber o clique no navegador (checar_navegador, fila).
        c1, c2 = st.columns([3, 1])
        _massa = c1.selectbox(
            "Finalidade para TODOS os marcados", [ESCOLHA] + _opcoes,
            key="ext_fila_massa", accept_new_options=True,
            help="Marque as linhas na tabela, escolha aqui e salve. A "
                 "finalidade escolhida na própria linha vale mais.")
        editado = st.data_editor(
            df, use_container_width=True, hide_index=True, key="ext_fila_ed",
            disabled=["nome", "compra", "data", "valor", "preenche junto",
                      "sentido", "período", "sugestão", "reconhecido", "onde"],
            column_config={
                "marcar": st.column_config.CheckboxColumn("✔", width="small"),
                "compra": st.column_config.TextColumn("Compra", width="large"),
                "data": st.column_config.TextColumn("Data", width="small"),
                "valor": st.column_config.NumberColumn("Valor", format="R$ %.2f"),
                "preenche junto": st.column_config.NumberColumn(
                    "Preenche junto", format="%d",
                    help="Outras parcelas e compras com este mesmo nome. A "
                         "finalidade escolhida na linha vale para todas — "
                         "estão em «Conferir cada lançamento», abaixo."),
                "finalidade": st.column_config.SelectboxColumn(
                    "Finalidade", options=[ESCOLHA] + _opcoes),
                NOVA_FIN: st.column_config.TextColumn(
                    "Ou escreva uma nova",
                    help="Finalidade que ainda não existe na lista. Escrita aqui, ela vale "
                         "mais que a escolhida ao lado e passa a aparecer nas opções."),
                "item": st.column_config.SelectboxColumn(
                    "Item", options=_opcoes_item,
                    help="Custo fixo ou assinatura: qual item é. Escolhido "
                         "uma vez, o nome passa a ser reconhecido sozinho."),
                JUSTIF: st.column_config.TextColumn(
                    JUSTIF_ROTULO, max_chars=300,
                    help="O que é ESTA compra (a da coluna Compra). As outras "
                         "do mesmo nome ficam no lápis de «Lançamentos do mês»."),
                "sugestão": st.column_config.TextColumn(
                    "Última justificativa deste nome",
                    help="Só sugestão: copie para a coluna ao lado se servir."),
            })
        enviou = c2.form_submit_button("💾 Salvar", type="primary",
                                       use_container_width=True)
    _linhas_fila = [{"nome": str(i.get("favorecido") or "")[:40],
                     "data": it.get("data", ""), "descrição": it.get("descricao", ""),
                     "valor": it.get("valor", 0.0), "onde": it.get("conta", "")}
                    for i in fila for it in (i.get("itens") or [])]
    if _linhas_fila:
        with st.expander(f"🔎 Conferir cada lançamento da fila "
                         f"({len(_linhas_fila)})", expanded=False):
            st.dataframe(pd.DataFrame(_linhas_fila), use_container_width=True,
                         hide_index=True,
                         column_config={"valor": st.column_config.NumberColumn(
                             format="R$ %.2f")})
    if not enviou:
        return
    # A finalidade nova digitada na caixa de cima, em caixa alta como as outras.
    if isinstance(_massa, str) and _massa != ESCOLHA:
        _massa = " ".join(_massa.split()).upper() or ESCOLHA
    respostas = respostas_da_fila(fila, editado.to_dict("records"),
                                  None if _massa == ESCOLHA else _massa,
                                  vazio=ESCOLHA)
    por_linha = respostas_por_linha(fila, editado.to_dict("records"),
                                    None if _massa == ESCOLHA else _massa,
                                    vazio=ESCOLHA)
    _avisos = []
    _so_just = False
    if any(texto_da_celula(l.get(JUSTIF)) for l in editado.to_dict("records")):
        import lancamentos as _lan_j
        try:
            _grav_j = _lan_j.carregar_ou_erro()
        except Exception as _e_j:
            _grav_j, _avisos = None, [("warning", f"Justificativa não gravada: não li a "
                                       f"planilha ({str(_e_j)[:80]}).")]
        if _grav_j is not None:
            _pj, _sem_j = justificativas_da_fila(fila, editado.to_dict("records"), _grav_j)
            _nj, _ej = _lan_j.justificar(_pj, usuario_logado)
            _avisos.append(("warning", f"Justificativa não gravada: {_ej}") if _ej else
                           ("success", f"📝 Justificativa gravada em {_nj} lançamento(s)."))
            if _sem_j:
                _avisos.append(("warning", f"{_sem_j} linha(s) com justificativa não "
                                "acharam a compra gravada — escreva no lápis de "
                                "«Lançamentos do mês»."))
        _so_just = not respostas and not por_linha
    if _so_just:
        _redesenhar_fila(_avisos)
        return
    if por_linha:
        import lancamentos as _lan_pl
        feitas = [i for i, fin in por_linha if _lan_pl.atualizar(i, {"finalidade": fin}, usuario_logado)[0]]
        _avisos.append(("success", f"✅ {len(feitas)} lançamento(s) sem destinatário "
                        "classificado(s), cada um na própria linha."))
        if not respostas:
            _redesenhar_fila(_avisos)
    sem_id = [i for i in fila if i.get("sem_destinatario") and not i.get("ids")]
    if sem_id and not respostas and not por_linha:
        st.warning("Linha sem destinatário ainda não gravada: classifique na aba "
                   "Finalidades depois de gravar o extrato — lá cada uma vale só "
                   "para ela.")
        return
    if not respostas:
        st.warning("Nada para salvar: escolha a finalidade na linha, ou "
                   "marque as linhas e escolha a finalidade para os marcados.")
        return
    n, erro = _fv.salvar_varios(respostas, usuario_logado)
    if erro:
        st.error(f"Não consegui salvar: {erro}")
        return
    _avisos.append(("success", f"✅ {n} nome(s) classificados. Valem para o "
                    "histórico inteiro e para as próximas faturas."))
    # O CADASTRO APRENDE A GRAFIA DO EXTRATO (dono, 09/10). KLING no
    # cadastro, KLINGAI.COM na fatura: confirmado aqui, KLINGAI entra no
    # «Como aparece no extrato» e o valor do mês passa a ser lido sozinho.
    _ign = [str(i.get("favorecido") or "")[:30]
            for i, l in zip(fila, editado.to_dict("records"))
            if item_da_linha(l)
            and (chave_do_item(i) not in _casa_fx
                 or item_da_linha(l) != tuple(_casa_fx[chave_do_item(i)][2:4]))
            and finalidade_da_linha(
                l, None if _massa == ESCOLHA else _massa, ESCOLHA).upper()
            not in FINS_COM_ITEM]
    if _ign:
        _avisos.append(("warning", _rot.tela(
            "Item ignorado — a finalidade escolhida não é custo fixo: "
            + " · ".join(_ign[:10]))))
    _apr = aprendizados(fila, editado.to_dict("records"),
                        None if _massa == ESCOLHA else _massa, _casa_fx,
                        vazio=ESCOLHA)
    if _apr:
        _n_apr, _err_apr = gravar_apelidos(_apr, usuario_logado)
        if _n_apr:
            _avisos.append(("success", _rot.tela(
                "🔗 O cadastro aprendeu como o extrato escreve: "
                + " · ".join(f"{it} → {w}" for _o, it, w in _apr)
                + ". O valor de cada mês passa a vir do extrato.")))
            try:
                import custo_real as _cr_a
                from datetime import datetime as _dt_a
                import placar_core as _pc_a
                _cr_a.conferir_meses(
                    _cr_a.ultimos_meses(_dt_a.now(_pc_a.FUSO).date()))
            except Exception:
                pass
        for _e in _err_apr:
            _avisos.append(("warning", f"Não ensinei ao cadastro — {_e}. Escreva "
                            "a grafia do extrato em «Como aparece no extrato»."))
    _redesenhar_fila(_avisos)


# A TABELA DA FILA E DESENHADA ANTES DO SALVAR (dono, 03/11): sem redesenhar,
# os nomes gravados continuavam nela, e o "classificados" nascia no fim da
# pagina. Os avisos atravessam o redesenho e aparecem no topo da fila.
_AVISOS_FILA = "ext_fila_avisos"


def _redesenhar_fila(avisos):
    """Guarda os avisos, esquece as marcacoes e redesenha a tela.

    A tabela da fila guarda as marcacoes pela POSICAO da linha: com os nomes
    gravados fora, a marca da linha 1 cairia em outro nome.
    """
    st.session_state[_AVISOS_FILA] = list(avisos)
    st.session_state.pop("ext_fila_ed", None)
    st.rerun()


def _avisos_da_fila():
    """Mostra (uma vez) o que o ultimo Salvar da fila gravou."""
    for _tipo, _txt in st.session_state.pop(_AVISOS_FILA, None) or []:
        (st.warning if _tipo == "warning" else st.success)(_txt)


def representante(item):
    """A compra que a linha da fila mostra: a mais recente do nome. Pura.

    {"descricao", "data", "valor"}. Sem `itens` (fila antiga), cai no
    exemplo e no total — que, com um lançamento só, é o valor dele.
    """
    it = compra_da_linha(item)
    if it:
        d = str(it.get("data") or "")
        return {"descricao": str(it.get("descricao") or "")[:80],
                "data": (f"{d[8:10]}/{d[5:7]}/{d[:4]}"
                         if len(d) >= 10 and d[4] == "-" else d),
                "valor": round(abs(float(it.get("valor") or 0.0)), 2)}
    return {"descricao": str(item.get("exemplo") or "")[:80], "data": "",
            "valor": (round(float(item.get("total") or 0.0), 2)
                      if int(item.get("n") or 0) <= 1 else None)}


def finalidade_da_linha(l, massa=None, vazio="— escolher —"):
    """A finalidade que vale para uma linha da fila. "" quando nenhuma. Pura.

    A da linha manda; sem ela, a linha MARCADA recebe a `massa`. UMA regra:
    `respostas_da_fila` (o que se grava) e `aprendizados` (o que o cadastro
    aprende) leem daqui — duas cópias passariam a discordar.
    """
    fin = l.get("finalidade")
    # A FINALIDADE ESCRITA À MÃO VALE MAIS (dono, 09/11: "se eu escrever algo
    # que não tem nas opções? O sistema tem que aceitar"). Em caixa alta, como
    # as da lista — "aluguel" e "ALUGUEL" seriam duas finalidades.
    nova = l.get(NOVA_FIN)
    if isinstance(nova, str) and " ".join(nova.split()):
        return " ".join(nova.split()).upper()
    # a tabela devolve NaN na célula vazia, e str(NaN) é "nan"
    fin = fin.strip() if isinstance(fin, str) else ""
    if fin == vazio:
        fin = ""
    if not fin and l.get("marcar") is True and massa:
        fin = massa
    # ESCOLHER O ITEM JÁ DIZ A FINALIDADE (dono, 07/11): custo fixo e
    # assinatura são CUSTO FIXO na fila (`casamentos_fixos`).
    if not fin and item_da_linha(l):
        fin = "CUSTO FIXO"
    return fin


# A coluna Item da fila (dono, 07/11: "começar a colocar finalidade e item,
# para que nada fique solto"). Vale só com finalidade de custo fixo.
SEM_ITEM = "— sem item —"
NOVA_FIN = "nova finalidade"
# "O que é" aquele gasto (dono, 21/12). SEM trava: só o alerta.
JUSTIF = "justificativa"
JUSTIF_ROTULO = "Justificativa (o que é)"


def justificativas_mudadas(linhas, editadas):
    """{id: texto} só do que mudou no editor do mês. Pura.

    Apagar o texto também é mudança (grava vazio); célula intocada não.
    """
    antes = {l["id"]: texto_da_celula(l.get(JUSTIF)) for l in (linhas or [])}
    return {r["id"]: texto_da_celula(r.get(JUSTIF)) for r in (editadas or [])
            if r.get("id") in antes and texto_da_celula(r.get(JUSTIF)) != antes[r["id"]]}


def texto_da_celula(v):
    """O texto de uma célula de texto do data_editor. "" para vazio. Pura.

    Célula nunca tocada volta None — ou NaN, depois do pandas —, e
    `str(None)` gravaria a palavra "None" como justificativa.
    """
    if v is None or (isinstance(v, float) and v != v):
        return ""
    return " ".join(str(v).split())


def compra_da_linha(item):
    """A compra que a linha da fila MOSTRA: a mais recente do nome. Pura.

    Uma regra só: `representante` (o que a linha mostra) e
    `justificativas_da_fila` (onde o texto é gravado) leem daqui.
    """
    itens = [it for it in (item.get("itens") or []) if isinstance(it, dict)]
    return max(itens, key=lambda x: str(x.get("data") or "")) if itens else None


def justificativas_da_fila(fila, linhas, gravados):
    """({id: texto}, quantas linhas não acharam compra gravada). Pura.

    SÓ AQUELA COMPRA (dono, 25/12): a linha da fila junta as compras do mesmo
    nome, e as do ML e da Amazon têm todas o mesmo nome — o texto de uma não
    serve às outras. Vai para a compra que a linha mostra (`compra_da_linha`):
    pelo id dela, ou, na fila do arquivo (sem id), pelo fato.
    """
    import lancamentos as _lan_j
    por_id, sem_par = {}, 0
    for item, l in zip(fila or [], linhas or []):
        txt = texto_da_celula((l or {}).get(JUSTIF))
        if not txt:
            continue
        it = compra_da_linha(item)
        ids = ([it["id"]] if it and it.get("id") else
               _lan_j.ids_das_compras([it] if it else [], item.get("sentido") or "saida", gravados)[:1])
        if not ids:
            sem_par += 1
        for i in ids:
            por_id[i] = txt
    return por_id, sem_par


def ultimas_justificativas(gravados):
    """{chave do nome: o último texto escrito para ele}. Pura.

    É a SUGESTÃO da tela, numa coluna que não se edita: escrita na célula,
    o Salvar a gravaria em toda compra sem ninguém ter lido.
    """
    import favorecidos as _fv_u
    fora = {}
    for g in sorted(gravados or [], key=lambda x: (str(x.get("data") or ""),
                                                   str(x.get("atualizado_em") or ""))):
        txt = texto_da_celula(g.get(JUSTIF))
        nome = g.get("favorecido") or g.get("descricao") or ""
        k = _fv_u.chave(_fv_u.sem_parcela(nome)) or str(nome).strip().upper()
        if txt and k:
            fora[k] = txt
    return fora


def sugestao_para(nome, ultimas):
    """O último texto deste nome, ou "". Pura."""
    import favorecidos as _fv_s
    k = _fv_s.chave(_fv_s.sem_parcela(nome)) or str(nome or "").strip().upper()
    return (ultimas or {}).get(k, "")


FINS_COM_ITEM = ("CUSTO FIXO", "ASSINATURAS")


def item_da_linha(l):
    """(origem, item) escolhido na coluna Item, ou None. Pura.

    A opção é "Custo fixo › X" ou "Assinatura › X" (`opcoes_de_item`).
    """
    v = l.get("item")
    if not isinstance(v, str) or " › " not in v:
        return None
    origem, item = v.split(" › ", 1)
    return (origem.strip(), item.strip()) if item.strip() else None


def opcoes_de_item(linhas_cf, linhas_as):
    """As opções da coluna Item: sem item + cada item do cadastro. Pura."""
    fora = [SEM_ITEM]
    for origem, linhas in (("Custo fixo", linhas_cf), ("Assinatura", linhas_as)):
        fora += sorted({f"{origem} › {str(l.get('item')).strip()}" for l in (linhas or [])
                        if str(l.get("item") or "").strip()})
    return fora


def respostas_da_fila(fila, linhas, massa=None, vazio="— escolher —"):
    """[(favorecido, finalidade, sentido)] do que foi respondido. Pura.

    A finalidade da linha manda; sem ela, a linha MARCADA recebe a `massa`.
    `vazio` é o "— escolher —" que a célula mostra quando ninguém escolheu.
    """
    fora = []
    for item, l in zip(fila or [], linhas or []):
        fin = finalidade_da_linha(l, massa, vazio)
        # Sem destinatário não vira cadastro: ver `respostas_por_linha`.
        if fin and not item.get("sem_destinatario"):
            fora.append((item.get("favorecido"), fin,
                         item.get("sentido") or "saida"))
    return fora


def respostas_por_linha(fila, linhas, massa=None, vazio="— escolher —"):
    """[(id, finalidade)] das linhas SEM DESTINATÁRIO respondidas. Pura.

    Valem só para o lançamento delas — gravadas na própria linha, e não no
    cadastro de nomes.
    """
    fora = []
    for item, l in zip(fila or [], linhas or []):
        fin = finalidade_da_linha(l, massa, vazio)
        if fin and item.get("sem_destinatario"):
            fora.extend((i, fin) for i in (item.get("ids") or []))
    return fora


def opcoes_do_mes(conhecidas, linhas):
    """As opções da coluna Finalidade: as conhecidas + toda finalidade que já
    está gravada no mês. Pura.

    Valor gravado que não está nas opções aparece EM BRANCO na coluna de
    seleção — parece "sem finalidade" com a finalidade lá (cheques, 20/10).
    """
    return sorted(set(conhecidas) | {str(l.get("finalidade") or "").strip()
                                     for l in (linhas or []) if str(l.get("finalidade") or "").strip()})


def _finalidades_conhecidas(_fv):
    """As finalidades já usadas, mais as que a casa sempre teve.

    A lista vem de `favorecidos.FINALIDADES_BASE` — dono único. Esta cópia
    tinha quatro nomes a menos que a de `finalidades_tela.py`.
    """
    return _fv.finalidades_conhecidas()


def _ver_mes(_fv, _lan, usuario_logado):
    """O mês gravado, com o lápis: alterar finalidade ou apagar a linha."""
    from datetime import datetime
    import placar_core as _pc

    st.markdown("##### 📋 Lançamentos do mês")
    _hoje = datetime.now(_pc.FUSO).date()
    c1, c2 = st.columns(2)
    _ano = c1.number_input("Ano", 2020, 2100, _hoje.year, 1, key="ext_ano")
    _mes = c2.number_input("Mês", 1, 12, _hoje.month, 1, key="ext_mes")

    linhas = _lan.do_mes(_ano, _mes)
    if not linhas:
        st.info("Nenhum lançamento gravado neste mês.")
        return

    import pandas as pd
    _falta = {l["id"] for l in _lan.falta_justificar(linhas)}
    try:
        _ultimas = ultimas_justificativas(_lan.carregar())
    except Exception:
        _ultimas = {}
    df = pd.DataFrame([{
        "apagar": False,
        "data": l["data"],
        "descrição": l["descricao"][:60],
        "favorecido": l["favorecido"][:34],
        "valor": l["valor"],
        "finalidade": l["finalidade"],
        "falta": "⚠️" if l["id"] in _falta else "",
        JUSTIF: l.get(JUSTIF, ""),
        "sugestão": ("" if texto_da_celula(l.get(JUSTIF)) else
                     sugestao_para(l.get("favorecido") or l.get("descricao"), _ultimas)),
        "id": l["id"],
    } for l in linhas])

    editado = st.data_editor(
        df, use_container_width=True, hide_index=True, key="ext_ed",
        column_config={**_rot.config(["data", "descricao", "descrição", "favorecido", "valor", "tipo", "finalidade", "conta", "observacao", "apagar", "forma", "total", "sentido", "exemplo", "datas"], st), 
            "apagar": st.column_config.CheckboxColumn("🗑️", width="small"),
            "data": st.column_config.TextColumn("Data", disabled=True,
                                                width="small"),
            "descrição": st.column_config.TextColumn(disabled=True),
            "favorecido": st.column_config.TextColumn(disabled=True),
            "valor": st.column_config.NumberColumn(format="R$ %.2f",
                                                   disabled=True),
            "finalidade": st.column_config.SelectboxColumn(
                "Finalidade", options=opcoes_do_mes(_finalidades_conhecidas(_fv), linhas),
                help="Muda só esta linha. Para valer sempre, altere o "
                     "favorecido na aba Finalidades."),
            "falta": st.column_config.TextColumn(
                "⚠️", disabled=True, width="small",
                help="Falta justificar: cheque, ou saída de R$ 100 ou mais "
                     "que pesa na DRE, gravada desde 22/12/2026."),
            JUSTIF: st.column_config.TextColumn(
                JUSTIF_ROTULO, max_chars=300, width="large",
                help="O que é este gasto. Não trava nada: sem ela, a "
                     "linha só fica marcada com ⚠️."),
            "sugestão": st.column_config.TextColumn(
                "Última deste nome", disabled=True,
                help="Só sugestão: o último texto escrito para o mesmo nome."),
            "id": None,
        },
    )

    _sai = sum(-float(l["valor"]) for l in linhas if float(l["valor"]) < 0)
    st.caption(_rot.tela(
        f"{len(linhas)} lançamento(s) · R$ {_fmt(_sai)} de saída"))
    if _falta:
        _vf = sum(-float(l["valor"]) for l in linhas if l["id"] in _falta)
        st.warning(_rot.tela(
            f"⚠️ falta justificar: **{len(_falta)} saída(s), R$ {_fmt(_vf)}** "
            "— escreva o que é na coluna Justificativa e salve. Não trava nada."))
    # SAÍDA SEM FINALIDADE NÃO ENTRA EM CONTA NENHUMA — nem no LPV
    # (`lpv_mensal.py:51`) nem nos gastos. Isso ficava calado nesta tela.
    _sf = sem_finalidade(linhas)
    if _sf["n"]:
        st.warning(_rot.tela(
            f"**{_sf['n']} saída(s) sem finalidade, R$ {_fmt(_sf['total'])}** "
            "— estão FORA do LPV e da meta de gastos deste mês até ganharem "
            "uma finalidade (no lápis acima, ou de vez em Finalidades). "
            "Maiores: " + " · ".join(f"{n} (R$ {_fmt(v)})"
                                     for n, v in _sf["maiores"])))

    ca, cb = st.columns(2)
    if ca.button("💾 Salvar alterações", type="primary",
                 use_container_width=True, key="ext_salvar"):
        _mudados = 0
        _antes = {l["id"]: l["finalidade"] for l in linhas}
        for _, r in editado.iterrows():
            if str(r["finalidade"]) != _antes.get(r["id"], ""):
                _ok, _m = _lan.atualizar(r["id"],
                                         {"finalidade": str(r["finalidade"])},
                                         usuario_logado)
                _mudados += bool(_ok)
        # A justificativa vai numa ida só, e sem travar a finalidade.
        _nj, _ej = _lan.justificar(
            justificativas_mudadas(linhas, editado.to_dict("records")),
            usuario_logado)
        if _ej:
            st.error(f"Justificativa não gravada: {_ej}")
        _mudados += _nj
        st.success(f"{_mudados} linha(s) alterada(s).") if _mudados else \
            st.info("Nada mudou.")

    _marcados = [r["id"] for _, r in editado.iterrows() if bool(r["apagar"])]
    if cb.button(f"🗑️ Apagar marcados ({len(_marcados)})",
                 use_container_width=True, key="ext_apagar",
                 disabled=not _marcados):
        _qtd, _msg = _lan.apagar(_marcados)
        (st.success if _qtd else st.error)(_msg)

    with st.expander("💰 Quanto cada finalidade consumiu neste mês"):
        _res = _lan.resumo_por_finalidade(linhas)
        if not _res:
            st.caption("Nenhuma saída classificada neste mês.")
        else:
            st.dataframe(
                pd.DataFrame([{"finalidade": k, "total": v}
                              for k, v in _res.items()]),
                use_container_width=True, hide_index=True,
                column_config={**_rot.config(["data", "descricao", "descrição", "favorecido", "valor", "tipo", "finalidade", "conta", "observacao", "apagar", "forma", "total", "sentido", "exemplo", "datas"], st), "total": st.column_config.NumberColumn(
                    format="R$ %.2f")})
            st.caption("Transferência entre contas e aplicação ficam de fora: "
                       "não são despesa.")


# ── Conferência ──────────────────────────────────────────────────────────────
# `python3 extratos_tela.py`. Só o que é função pura — o resto é tela.
if __name__ == "__main__":
    import ast as _ast
    import inspect as _insp

    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # ── DOIS EXTRATOS COM NOME NOVO DERRUBAVAM A TELA ───────────────────
    #
    # "StreamlitDuplicateElementKey: ext_fin_0", em producao, 25/09. A chave
    # era `ext_fin_{i}` com `i` recomecando do zero a cada arquivo, e
    # `_processar` perguntava dentro de si, uma vez por arquivo.
    _f1 = [{"favorecido": "APEXIMP", "sentido": "saida", "conta": "itau-1",
            "n": 2, "total": 300.0, "exemplo": "Pix", "datas": ["2026-09-02"]}]
    _f2 = [{"favorecido": "APEXIMP", "sentido": "saida", "conta": "itau-2",
            "n": 1, "total": 100.0, "exemplo": "", "datas": ["2026-09-05"]},
           {"favorecido": "IOF", "sentido": "saida", "conta": "itau-2",
            "n": 1, "total": 10.61, "exemplo": "IOF", "datas": ["2026-09-02"]}]
    _junta = juntar_filas(_f1 + _f2)
    ok("o mesmo nome em dois extratos vira UMA pergunta", len(_junta) == 2)
    _apex = next(x for x in _junta if x["favorecido"] == "APEXIMP")
    ok("somando as vezes", _apex["n"] == 3)
    ok("e os valores", abs(_apex["total"] - 400.0) < 0.001)
    ok("guardando as duas contas",
       "itau-1" in _apex["conta"] and "itau-2" in _apex["conta"])
    ok("e as datas dos dois arquivos", len(_apex["datas"]) == 2)
    ok("a maior fica em cima", _junta[0]["favorecido"] == "APEXIMP")

    # ENTRADA E SAIDA SAO PERGUNTAS DIFERENTES: recebido da Little Glass e
    # repasse de plataforma, enviado para ela e transferencia entre contas.
    _dois = juntar_filas([
        {"favorecido": "LITTLE GLASS", "sentido": "saida", "n": 1, "total": 5.0},
        {"favorecido": "LITTLE GLASS", "sentido": "entrada", "n": 1, "total": 9.0}])
    ok("mesmo nome em sentidos opostos continua sendo duas perguntas",
       len(_dois) == 2)

    ok("fila vazia não quebra", juntar_filas([]) == [] and juntar_filas(None) == [])

    # ── A CHAVE DO WIDGET E IDENTIDADE, NAO POSICAO ─────────────────────
    ok("nomes diferentes dão chaves diferentes",
       chave_do_item(_f1[0]) != chave_do_item(_f2[1]))
    ok("o mesmo nome e sentido dá a mesma chave",
       chave_do_item(_f1[0]) == chave_do_item(_f2[0]))
    ok("sentido diferente muda a chave",
       chave_do_item({"favorecido": "X", "sentido": "saida"})
       != chave_do_item({"favorecido": "X", "sentido": "entrada"}))
    ok("espaço e acento não entram na chave",
       chave_do_item({"favorecido": "MERCADO LIVRE Ltda.", "sentido": "saida"})
       .replace("_", "").isalnum())
    _chaves = [chave_do_item(x) for x in _junta]
    ok("e a fila junta não tem chave repetida",
       len(_chaves) == len(set(_chaves)))

    # ── E A PERGUNTA E FEITA UMA VEZ SO ─────────────────────────────────
    _fonte = open(__file__, encoding="utf-8").read()
    _arv = _ast.parse(_fonte)
    _pg = next(n for n in _ast.walk(_arv)
               if isinstance(n, _ast.FunctionDef) and n.name == "pagina")
    _chamadas = [n for n in _ast.walk(_pg) if isinstance(n, _ast.Call)
                 and isinstance(n.func, _ast.Name) and n.func.id == "_perguntar"]
    ok("`pagina` pergunta uma vez", len(_chamadas) == 1)
    _pr = _insp.getsource(_processar)
    ok("e `_processar` não pergunta mais — ele devolve a fila",
       "_perguntar(" not in _pr and "return fila" in _pr)
    _pe = _insp.getsource(_perguntar)
    ok("nenhuma chave de widget sai da posição na lista",
       ("ext_fin_{" + "i}") not in _pe and ("ext_sv_{" + "i}") not in _pe)
    # 06/10: a fila virou UMA tabela num formulário — as chaves são fixas e
    # únicas na tela (`_perguntar` é chamada uma vez por página, guarda acima).
    ok("a fila é uma tabela com chaves fixas, e não um widget por nome",
       'key="ext_fila_ed"' in _pe and 'st.form("ext_fila_form")' in _pe
       and "fila[:15]" not in _pe)

    # ── A FILA EM MASSA E AS PARCELAS (06/10) ────────────────────────────
    import favorecidos as _fv_p
    ok("a parcela sai do nome",
       _fv_p.sem_parcela("SHOPEE *KenZLojaOf02/04") == "SHOPEE *KenZLojaOf"
       and _fv_p.sem_parcela("HERING 05/06") == "HERING"
       and _fv_p.sem_parcela("ML · Parcela 7/10") == "ML")
    ok("e duas parcelas da mesma compra tem a mesma chave do cadastro",
       _fv_p.chave("SHOPEE *KenZLojaOf01/04") == _fv_p.chave("SHOPEE *KenZLojaOf02/04"))
    # A ENTRADA VEM DO LEITOR: duas parcelas lidas por `fatura_inter.ler`,
    # classificadas de verdade, viram UMA pergunta com 2 lançamentos.
    _csv_p = ('",""10/09/2026"",""•••• 1924"",""HERING 04/06"",""COMPRAS"",'
              '""Compra à vista"",""-R$ 81,69""";\n'
              '",""10/10/2026"",""•••• 1924"",""HERING 05/06"",""COMPRAS"",'
              '""Compra à vista"",""-R$ 81,69""";\n')
    import fatura_inter as _fi_p
    _lp, _, _ = _fi_p.ler(_csv_p)
    _, _fila_p = classificar_fatura(_lp, {})
    _fila_p = juntar_filas(_enriquecer(_fila_p, _lp, "cartão · p.csv")
                           if _fila_p else [])
    ok("as parcelas da mesma loja viram uma pergunta so",
       len(_fila_p) == 1 and _fila_p[0]["n"] == 2
       and round(_fila_p[0]["total"], 2) == 163.38)
    # 07/10: a fila da tela Finalidades sai dos lançamentos gravados, uma
    # linha por loja e com cada compra embaixo.
    _grav = [{"data": "2026-09-10", "descricao": "HERING 04/06", "valor": -81.69,
              "conta": "cartão · a.csv", "favorecido": "HERING 04/06"},
             {"data": "2026-10-10", "descricao": "HERING 05/06", "valor": -81.69,
              "conta": "cartão · b.csv", "favorecido": "HERING 05/06"},
             {"data": "2026-10-11", "descricao": "PIX X", "valor": -10.0,
              "conta": "inter", "favorecido": "CLASSIFICADO SA",
              "finalidade": "ADS"}]
    _fg = fila_dos_gravados(_grav, {})
    ok("Finalidades: uma linha por loja, com cada compra para identificar",
       len(_fg) == 1 and _fg[0]["favorecido"] == "HERING" and _fg[0]["n"] == 2
       and [x["conta"] for x in _fg[0]["itens"]] == ["cartão · a.csv", "cartão · b.csv"])
    # 07/10: a linha mostra UMA compra de verdade, e não a soma — pela
    # cadeia: a fila que `fila_dos_gravados` monta dos lançamentos gravados.
    _r_t = representante(_fg[0])
    ok("a linha da fila mostra uma parcela, com o valor dela e não a soma",
       _r_t == {"descricao": "HERING 05/06", "data": "10/10/2026",
                "valor": 81.69})
    ok("fila antiga sem itens: um lançamento mostra o valor, vários não somam",
       representante({"exemplo": "PIX", "total": 50.0, "n": 1})["valor"] == 50.0
       and representante({"exemplo": "PIX", "total": 90.0, "n": 3})["valor"] is None)
    # 09/10: a fila reconhece o nome PARECIDO e o Salvar ensina o cadastro.
    # A fila sai da cadeia real (`fila_dos_gravados`) com o texto da fatura.
    _fk = fila_dos_gravados([
        {"data": "2026-07-28", "descricao": "KLINGAI.COM BRL53,28 US$10,50 R$5,42",
         "valor": -56.91, "conta": "cartão · f.pdf",
         "favorecido": "KLINGAI.COM BRL53,28 US$10,50 R$5,42"}], {})
    _as_k = [{"item": "KlingAI", "valor_mensal": 51.13, "periodicidade": "Mensal",
              "favorecido": "KLING"}]
    _ck = casamentos_fixos(_fk, [], _as_k)
    _c1 = next(iter(_ck.values()), None)
    ok("a fila reconhece KLINGAI.COM como a assinatura KlingAI",
       _c1 is not None and _c1[0] == "CUSTO FIXO" and _c1[3] == "KlingAI"
       and _c1[4] == "KLINGAI" and "no extrato: KLINGAI" in _c1[1])
    ok("e a sugestão continua no formato de antes",
       sugerir_fixos(_fk, [], _as_k) == {k: v[:2] for k, v in _ck.items()})
    _lin_k = [{"marcar": True, "finalidade": "— escolher —"}]
    ok("salvo como CUSTO FIXO, a grafia vai ao cadastro",
       aprendizados(_fk, _lin_k, "CUSTO FIXO", _ck)
       == [("Assinatura", "KlingAI", "KLINGAI")])
    ok("desmarcado ou com outra finalidade, nada é aprendido",
       aprendizados(_fk, [{"marcar": False, "finalidade": "— escolher —"}],
                    "CUSTO FIXO", _ck) == []
       and aprendizados(_fk, [{"marcar": True, "finalidade": "ADS"}],
                        "CUSTO FIXO", _ck) == [])
    ok("casamento exato não ensina nada",
       aprendizados(_fk, _lin_k, "CUSTO FIXO",
                    casamentos_fixos(_fk, [], [{**_as_k[0],
                                                "favorecido": "KLINGAI"}])) == [])
    # 07/11: A COLUNA ITEM. Nome sem relação com o cadastro (ANTHROPIC →
    # Claude Code): o dono escolhe o item uma vez e o nome é aprendido. Pela
    # cadeia: fila de `fila_dos_gravados`, aprendido por `com_apelido`, e o
    # mês seguinte reconhecido por `custo_real.cobrado_no_mes`.
    import custo_real as _cr_i
    _fa = fila_dos_gravados([
        {"data": "2026-10-09", "descricao": "ANTHROPIC* USAGE", "valor": -310.0,
         "conta": "cartão · f.pdf", "favorecido": "ANTHROPIC"}], {})
    _as_c = [{"item": "Claude Code", "valor_mensal": 500, "periodicidade": "Mensal",
              "favorecido": "CLAUDE"}]
    _ca = casamentos_fixos(_fa, [], _as_c)
    ok("ANTHROPIC não é reconhecido sozinho (o nome não tem relação)", _ca == {})
    ok("as opções do Item: sem item + cada item do cadastro",
       opcoes_de_item([{"item": "Aluguel"}], _as_c)
       == [SEM_ITEM, "Custo fixo › Aluguel", "Assinatura › Claude Code"])
    _li = [{"marcar": False, "finalidade": "— escolher —", "item": "Assinatura › Claude Code"}]
    _ap = aprendizados(_fa, _li, None, _ca)
    ok("escolhido o item, o nome da linha é aprendido",
       _ap == [("Assinatura", "Claude Code", "ANTHROPIC")])
    ok("escolher o item já grava a finalidade CUSTO FIXO",
       respostas_da_fila(_fa, _li) == [("ANTHROPIC", "CUSTO FIXO", "saida")])
    _novo = {**_as_c[0], "favorecido": _cr_i.com_apelido(_as_c[0], _ap[0][2])}
    ok("e no mês seguinte a cobrança cai no item sozinha",
       _cr_i.cobrado_no_mes(_novo, [{"descricao": "ANTHROPIC* USAGE", "favorecido": "ANTHROPIC",
                                     "valor": -290.0}]) == 290.0
       and _cr_i.cobrado_no_mes(_novo, [{"descricao": "CLAUDE.AI", "favorecido": "",
                                         "valor": -500.0}]) == 500.0)
    ok("item com outra finalidade não ensina",
       aprendizados(_fa, [{**_li[0], "finalidade": "MERCADORIA"}], None, _ca) == [])
    ok("'sem item' no reconhecido parecido: nada é aprendido",
       aprendizados(_fk, [{**_lin_k[0], "item": SEM_ITEM}], "CUSTO FIXO", _ck) == [])
    ok("o parecido confirmado na coluna continua ensinando a grafia",
       aprendizados(_fk, [{**_lin_k[0], "item": "Assinatura › KlingAI"}], "CUSTO FIXO", _ck)
       == [("Assinatura", "KlingAI", "KLINGAI")])
    ok("linha sem destinatário nunca ensina (PIX ENVIADO casaria com tudo)",
       aprendizados([{**_fa[0], "sem_destinatario": True}], _li, None, {}) == [])
    # Passo 13: o pior nome real como item.
    # 09/11: a finalidade que não está na lista é aceita, escrita na coluna
    # ao lado — e vale mais que a escolhida.
    ok("finalidade nova escrita à mão vale, em caixa alta e sem espaço sobrando",
       finalidade_da_linha({"finalidade": "CUSTO FIXO", NOVA_FIN: "  aluguel  das salas "})
       == "ALUGUEL DAS SALAS"
       and respostas_da_fila(_fa, [{"finalidade": "— escolher —", NOVA_FIN: "Aluguel"}])
       == [("ANTHROPIC", "ALUGUEL", "saida")])
    ok("célula nova vazia (NaN da tabela) não apaga a escolhida",
       finalidade_da_linha({"finalidade": "CUSTO FIXO", NOVA_FIN: float("nan")}) == "CUSTO FIXO")
    ok("item com + e acento no nome passa inteiro",
       item_da_linha({"item": "Custo fixo › Porta 2 Relógio + Jóias"})
       == ("Custo fixo", "Porta 2 Relógio + Jóias"))
    # gravar_apelidos pela cadeia: relê SEM cache, grava o apelido, e não
    # grava nada quando a leitura volta vazia.
    import assinaturas as _as_g
    _gg_as = (_as_g.carregar, _as_g.salvar)
    _gravou = []

    class _Ler:
        def __init__(self, v):
            self.v, self.limpou = v, 0
        def __call__(self):
            return [dict(x) for x in self.v]
        def clear(self):
            self.limpou += 1
    try:
        _as_g.carregar = _Ler(_as_k)
        _as_g.salvar = lambda ls, u="": (_gravou.append(ls) or (True, "ok"))
        _n_g, _e_g = gravar_apelidos([("Assinatura", "KlingAI", "KLINGAI")], "leo")
        ok("gravar_apelidos relê sem cache e grava KLING; KLINGAI",
           _n_g == 1 and not _e_g and _as_g.carregar.limpou == 1
           and _gravou[-1][0]["favorecido"] == "KLING; KLINGAI")
        _as_g.carregar = _Ler([])
        _gravou.clear()
        _n_v, _e_v = gravar_apelidos([("Assinatura", "KlingAI", "KLINGAI")], "leo")
        ok("leitura vazia não regrava o cadastro (apagaria tudo)",
           _n_v == 0 and _e_v and not _gravou)
    finally:
        _as_g.carregar, _as_g.salvar = _gg_as
    ok("o Salvar da fila ensina o cadastro",
       "gravar_apelidos(_apr" in _insp.getsource(_perguntar))
    ok("extrato de 2 meses com 1 lançamento é avisado como incompleto",
       "incompleto" not in extrato_incompleto("01/08/2026 até 06/10/2026", 1)
       and "66 dias" in extrato_incompleto("01/08/2026 até 06/10/2026", 1))
    ok("extrato normal não é avisado",
       extrato_incompleto("01/08/2026 a 06/10/2026", 233) == ""
       and extrato_incompleto("06/10/2026 a 06/10/2026", 1) == ""
       and extrato_incompleto("", 0) == "")
    ok("o CSV do Inter não grava de novo o que a API já trouxe",
       "_api_csv.ja_trazidos(classificados, _lan.carregar(), conta)"
       in _insp.getsource(_processar)
       and "pular=_pular)" in _insp.getsource(_processar))
    ok("e o aviso aparece depois de gravar o extrato",
       "_nao_lidas = cab.get(\"_linhas_nao_lidas\")" in _insp.getsource(_processar)
       and "extrato_incompleto(" in _insp.getsource(_processar))
    ok("leu menos do que o arquivo tem: a falta é do Studio, não do banco",
       "falta é do Studio" in extrato_incompleto("01/08/2026 até 13/10/2026",
                                                 2, 57)
       and "exportar de novo" in extrato_incompleto("01/08/2026 até 13/10/2026",
                                                    2, 57)
       and extrato_incompleto("01/08/2026 até 13/10/2026", 57, 57) == "")
    ok("e cada lancamento juntado continua la, para conferir",
       [x["descricao"] for x in _fila_p[0]["itens"]]
       == ["HERING 04/06", "HERING 05/06"])
    ok("a tela mostra cada lancamento da fila",
       "Conferir cada lançamento da fila" in _insp.getsource(_perguntar))
    _fila_m = [{"favorecido": "A", "sentido": "saida"},
               {"favorecido": "B", "sentido": "saida"},
               {"favorecido": "C", "sentido": "saida"}]
    _r_m = respostas_da_fila(_fila_m, [
        {"marcar": True, "finalidade": float("nan")},
        {"marcar": True, "finalidade": "ADS"},
        {"marcar": False, "finalidade": None}], "CONSUMO INTERNO")
    ok("'— escolher —' na celula conta como nao respondido",
       respostas_da_fila([{"favorecido": "A", "sentido": "saida"}],
                         [{"marcar": False, "finalidade": "— escolher —"}]) == [])
    _src_pq = _insp.getsource(_perguntar)
    # SALVOU, REDESENHA E AVISA NO TOPO (dono, 03/11). O aviso atravessa o
    # redesenho uma vez so; as marcacoes, que valem pela posicao da linha,
    # nao atravessam; e as duas telas que perguntam mostram o aviso ANTES
    # da fila — inclusive quando ela ficou vazia.
    import types as _ty
    _vis = []

    class _RR(Exception):
        pass

    def _rr():
        raise _RR()
    _st_v = st
    _fake = _ty.SimpleNamespace(
        session_state={"ext_fila_ed": {"edited_rows": {0: {"marcar": True}}}},
        success=lambda t: _vis.append(("success", t)),
        warning=lambda t: _vis.append(("warning", t)), rerun=_rr)
    globals()["st"] = _fake
    try:
        try:
            _redesenhar_fila([("success", "ok 5"), ("warning", "w")])
            _rerodou = False
        except _RR:
            _rerodou = True
        _marcas_fora = "ext_fila_ed" not in _fake.session_state
        _avisos_da_fila()
        _primeira = list(_vis)
        _avisos_da_fila()
    finally:
        globals()["st"] = _st_v
    ok("salvar a fila redesenha, esquece as marcacoes e avisa uma vez so",
       _rerodou and _marcas_fora
       and _primeira == [("success", "ok 5"), ("warning", "w")] and _vis == _primeira)
    _antes_da_fila = ("fila_total = juntar_filas(fila_total)\n        _avisos_da_fila()\n"
                      "        if fila_total:")
    ok("as duas telas mostram o aviso antes de perguntar a fila",
       all(_antes_da_fila in _insp.getsource(_f) for _f in (pagina, pagina_faturas)))
    ok("a tabela abre em '— escolher —', e nao numa finalidade pronta",
       "or ESCOLHA," in _src_pq and "options=[ESCOLHA] + _opcoes" in _src_pq)
    ok("a finalidade em massa vale para os marcados, a da linha manda, "
       "e celula vazia nao vira 'nan'",
       _r_m == [("A", "CONSUMO INTERNO", "saida"), ("B", "ADS", "saida")])
    _sg = sugerir_fixos(
        [{"favorecido": "HOSTGATOR", "sentido": "saida", "exemplo": ""},
         {"favorecido": "ANTHROPIC* CLAUDE SUB BRL550,00", "sentido": "saida",
          "exemplo": ""},
         {"favorecido": "LUZ E CIA MODAS", "sentido": "saida", "exemplo": ""}],
        [{"item": "Hostgator", "favorecido": ""}, {"item": "Luz", "favorecido": ""}],
        [{"item": "Claude", "favorecido": ""}])
    ok("nome que ja e custo fixo ou assinatura vem sugerido como CUSTO FIXO",
       len(_sg) == 2 and all(v[0] == "CUSTO FIXO" for v in _sg.values()))
    ok("e nome curto ('Luz') nao casa com 'LUZ E CIA MODAS'",
       not any("Luz" in v[1] for v in _sg.values()))

    # ── A FATURA TAMBÉM CLASSIFICA E PERGUNTA (05/10) ────────────────────
    # A ENTRADA VEM DO LEITOR: uma fatura no formato do CSV do Inter, lida
    # por `fatura_inter.ler` de verdade.
    import fatura_inter as _fi_t
    _csv = ('",""10/09/2026"",""•••• 1924"",""XPTONOVOFORNECEDOR 1"",'
            '""SERVICOS"",""Compra à vista"",""-R$ 150,00""";\n'
            '",""01/09/2026"",""•••• 8095"",""PAGTO DEBITO AUTOMATICO"",'
            '""OUTROS"",""Compra à vista"",""R$ 900,00""";\n')
    _lf, _cab_f, _err_f = _fi_t.ler(_csv)
    _cl, _fila_f = classificar_fatura(_lf, {})
    _nomes_f = [x.get("favorecido") or x.get("descricao") for x in _fila_f]
    ok("o leitor do Inter leu a fatura de teste", len(_lf) >= 1 and not _err_f)
    ok("compra sem cadastro na fatura vira pergunta, como no extrato",
       any("XPTONOVOFORNECEDOR" in str(n) for n in _nomes_f))
    ok("o pagamento da fatura não vira pergunta: é FATURA DO CARTÃO",
       all(l["finalidade"] == "FATURA DO CARTÃO" for l in _cl
           if l.get("pagamento")))
    _src_fat = _insp.getsource(_fatura)
    ok("a fatura grava o que foi CLASSIFICADO, não as linhas cruas",
       "_lan_fat.gravar_fatura(\n            classificados," in _src_fat
       and "classificar_fatura(lancs)" in _src_fat and "return fila" in _src_fat)
    ok("e a fila dela entra na mesma pergunta dos extratos",
       "fila_total += _fatura(" in _insp.getsource(pagina))
    # ── O CARTÃO CONTA UMA VEZ, NO MÊS DO VENCIMENTO (06/10) ─────────────
    # A CADEIA INTEIRA, com a entrada vinda do leitor: CSV do Inter -> ler ->
    # classificar -> mês do vencimento -> gravar -> meta de gastos. A parcela
    # 7/10 vem com a data da compra (março) e tem de pesar em outubro.
    ok("vencimento sem ano pega o ano da compra mais recente",
       competencia_da_fatura([{"data": "2026-09-16"}], "01/10") == "2026-10")
    ok("fatura de dezembro que vence em janeiro vira o ano",
       competencia_da_fatura([{"data": "2026-12-20"}], "05/01") == "2027-01")
    ok("vencimento com ano manda",
       competencia_da_fatura([], "10/10/2026") == "2026-10")
    ok("sem vencimento, nao inventa", competencia_da_fatura([{"data": "2026-09-01"}], "") == "")
    ok("o vencimento do PDF e achado no texto",
       _vencimento_no_texto("Vencimento 10/10/2026   Total R$ 1,00") == "10/10/2026")
    _csv_c = ('"Vencimento,""01/10"","""","""","""","""",""""";\n'
              '",""16/09/2026"",""•••• 1924"",""ZUL 1 cartao 2DKM8I"",""TRANSPORTE"",'
              '""Compra à vista"",""-R$ 6,95""";MERCADORIA\n'
              '",""17/03/2026"",""•••• 1924"",""MERCADOLIVRE 4PRODUTOS"",""OUTROS"",'
              '""Parcela 7/10"",""-R$ 73,99""";MERCADORIA\n'
              '",""01/09/2026"",""•••• 8095"",""PAGTO DEBITO AUTOMATICO"",""OUTROS"",'
              '""Compra à vista"",""R$ 900,00""";\n')
    _lc_c, _cab_c, _ = _fi_t.ler(_csv_c)
    _cl_c, _ = classificar_fatura(_lc_c, {})
    _comp_c = competencia_da_fatura(_lc_c, _cab_c.get("vencimento"))
    import lancamentos as _lan_c

    class _AbaC:
        def __init__(self):
            self.linhas = [_lan_c.COLUNAS]

        def get_all_records(self):
            return [dict(zip(self.linhas[0], l)) for l in self.linhas[1:]]

        def append_rows(self, linhas, **kw):
            self.linhas += [[str(c) for c in l] for l in linhas]

        def update(self, values, range_name=None, **kw):
            self.linhas = [[str(c) for c in v] for v in values]

    _aba_c = _AbaC()
    _g_aba_c = _lan_c._aba
    _lan_c._aba = lambda: _aba_c
    try:
        _lan_c.carregar.clear()
        _lan_c.gravar([{"data": "2026-10-01", "descricao": "DEB AUT FATURA CARTAO",
                        "valor": -80.94, "finalidade": "FATURA DO CARTÃO"}],
                      "inter", "t")
        _lan_c.carregar.clear()
        _gc = _lan_c.gravar_fatura(_cl_c, "cartão · t.csv", _comp_c, "t")
        _lan_c.carregar.clear()
        _out = _lan_c.do_mes(2026, 10, _lan_c.carregar())
        import meta_gastos as _mg_c
        _real_c = _mg_c.realizado_dos_lancamentos(2026, 10, _out)
        ok("a cadeia grava a fatura no mes do vencimento",
           _comp_c == "2026-10" and _gc[0] == 3 and len(_out) == 4)
        # Pagamento 80,94 = 6,95 + 73,99. O mês gastou 80,94, e não 161,88.
        ok("a meta conta o cartao uma vez, pelas compras",
           _real_c == 80.94
           and _lan_c.resumo_por_finalidade(_out).get("MERCADORIA") == 80.94)
        ok("e a parcela de marco nao cai em marco",
           _lan_c.do_mes(2026, 3, _lan_c.carregar()) == [])
    finally:
        _lan_c._aba = _g_aba_c
        _lan_c.carregar.clear()
    _src_fat2 = _insp.getsource(_fatura)
    import lancamentos as _lan_cc_t
    ok("a fatura grava na conta que o Studio reconhece como cartao",
       "_lan_cc.CONTA_CARTAO + nome" in _src_fat2
       and _lan_cc_t.eh_do_cartao({"conta": _lan_cc_t.CONTA_CARTAO + "x.csv"}))
    ok("a fatura confirmada tambem atualiza o custo fixo do mes",
       "_conferir_custo_real(classificados, _comp)" in _src_fat2
       and "_conferir_custo_real(classificados)" in _insp.getsource(_processar))
    ok("o clique so lanca com o mes do vencimento escolhido",
       "disabled=not _comp" in _src_fat2
       and "competencia_da_fatura(lancs, _venc_txt)" in _src_fat2)

    # ── A ABA FATURAS: o resumo sai da cadeia real (do_mes da aba gravada).
    _r_f = resumo_cartoes(_out)
    ok("a aba Faturas resume o cartao do mes pela mesma regra da meta",
       _r_f["pago"] == 80.94 and _r_f["compras_total"] == 80.94
       and _r_f["sem_detalhe"] == 0.0
       # Por CARTÃO desde 18/11 (o nome do arquivo muda a cada download).
       and _r_f["por_fatura"] == {"final 1924": (80.94, 2)}
       and _r_f["por_finalidade"] == {"MERCADORIA": 80.94})
    # O BOTÃO DOS REPETIDOS (18/11): relê a planilha na hora e só apaga o que
    # continua repetido E estava na lista que o dono viu.
    import lancamentos as _lan_rp
    _apagou = []
    _g_rp = (_lan_rp.repetidos_de_fatura, _lan_rp.carregar_ou_erro, _lan_rp.apagar, st.session_state)
    try:
        _lan_rp.carregar_ou_erro = lambda: []
        _lan_rp.repetidos_de_fatura = lambda g: [{"id": "a"}, {"id": "b"}, {"id": "novo"}]
        _lan_rp.apagar = lambda ids: _apagou.append(set(ids)) or (len(ids), "")
        st.session_state = {}
        _apagar_repetidos(["a", "b", "ja-nao-repetido"])
        _msg_rp = st.session_state.get("fat_rep_msg")
    finally:
        (_lan_rp.repetidos_de_fatura, _lan_rp.carregar_ou_erro, _lan_rp.apagar,
         st.session_state) = _g_rp
    ok("repetidos: o botão apaga só o que o dono viu E continua repetido",
       _apagou == [{"a", "b"}] and _msg_rp and "2 lançamento" in _msg_rp[0]
       and "_faturas_repetidas()" in _insp.getsource(pagina_faturas))
    ok("sem fatura lancada, o pago aparece sem detalhe",
       resumo_cartoes([{"data": "2026-10-01", "valor": -50.0, "conta": "inter",
                        "finalidade": "FATURA DO CARTÃO"}])["sem_detalhe"] == 50.0)
    _src_pf = _insp.getsource(pagina_faturas)
    ok("a aba Faturas anexa pelo MESMO caminho de Conta corrente",
       "_fatura(arq, _tipo, usuario_logado)" in _src_pf
       and "_perguntar(fila_total" in _src_pf and 'key="fat_up"' in _src_pf)

    _sf_t = sem_finalidade([{"valor": -100.0, "finalidade": "", "favorecido": "A"},
                            {"valor": -50.0, "finalidade": "ADS"},
                            {"valor": 300.0, "finalidade": ""}])
    _gr = [{"id": "a1", "data": "2026-09-08", "descricao": "PIX ENVIADO", "valor": -1000.0, "finalidade": ""},
           {"id": "a2", "data": "2026-09-21", "descricao": "PIX ENVIADO", "valor": -3000.0, "finalidade": ""},
           {"id": "b1", "data": "2026-09-25", "descricao": "DA", "valor": -333.7, "finalidade": ""},
           {"id": "b2", "data": "2026-08-25", "descricao": "DA", "valor": -300.0, "finalidade": ""}]
    _fq = fila_dos_gravados(_gr, {})
    _pix = [i for i in _fq if i["sem_destinatario"]]
    ok("PIX ENVIADO sem destinatário: uma linha por lançamento, com o id; DA continua agrupado",
       len(_pix) == 2 and sorted(i["ids"][0] for i in _pix) == ["a1", "a2"]
       and [i["n"] for i in _fq if not i["sem_destinatario"]] == [2])
    _ls = [{"finalidade": "MERCADORIA"} if i["sem_destinatario"] else {"finalidade": "IMPOSTO"} for i in _fq]
    ok("a resposta do PIX vai para a linha, não para o cadastro; a do DA vai para o cadastro",
       sorted(respostas_por_linha(_fq, _ls)) == [("a1", "MERCADORIA"), ("a2", "MERCADORIA")]
       and respostas_da_fila(_fq, _ls) == [("DA", "IMPOSTO", "saida")])
    ok("as chaves de widget das linhas sem destinatário não se repetem",
       len({chave_do_item(i) for i in _pix}) == 2)
    import favorecidos as _fv_t
    ok("toda finalidade que o extrato dá sozinho existe nas opções (senão a célula aparece em branco)",
       set(POR_TIPO.values()) <= set(_fv_t.finalidades_conhecidas({})))
    ok("as opções do mês incluem o que já está gravado, mesmo fora da lista",
       "XPTO" in opcoes_do_mes(["MERCADORIA"], [{"finalidade": "XPTO"}, {"finalidade": ""}])
       and "" not in opcoes_do_mes(["MERCADORIA"], [{"finalidade": ""}]))
    ok("saída sem finalidade é contada e nomeada (entrada não)",
       _sf_t["n"] == 1 and _sf_t["total"] == 100.0
       and _sf_t["maiores"] == [("A", 100.0)])

    # ── 15/10: A FATURA EM PDF SEM ANO ("Não consegui conferir: ValueError").
    # A ENTRADA VEM DO LEITOR DE VERDADE: sem o ano na linha, `fatura_pdf`
    # grava a data "MM-DD" — foi assim na FaturacartaoBusiness do dono.
    import fatura_pdf as _fp_t
    _sem_ano, _ = _fp_t.lancamentos_do_texto(
        "30/01   POSTO IPIRANGA      R$ 149,90\n"
        "02/02   HOSTGATOR 02/06     R$ 47,72\n", ano_padrao=None)
    ok("o leitor do PDF sem ano grava a data MM-DD (o caso do dono)",
       [l["data"] for l in _sem_ano] == ["01-30", "02-02"])
    ok("a fatura confere o mês dela, e a data sem ano não quebra",
       meses_para_conferir(_sem_ano, "2026-11") == [(2026, 11)]
       and meses_para_conferir(_sem_ano) == [])
    ok("o extrato confere os meses das datas inteiras",
       meses_para_conferir([{"data": "2026-09-30"}, {"data": "2026-10-01"},
                            {"data": "01-30"}, {"data": ""}])
       == [(2026, 9), (2026, 10)])
    ok("nenhuma cobrança no arquivo é informação, não erro",
       aviso_custo_real(0, []) == "Nenhuma cobrança de custo fixo ou "
       "assinatura identificada neste arquivo.")
    ok("achou e bateu com o cadastro: diz quantas",
       "2 cobrança(s)" in aviso_custo_real(
           0, [("custo_fixo", "Luz"), ("assinaturas", "Claude")])
       and "📌" not in aviso_custo_real(0, [("custo_fixo", "Luz")]))
    ok("achou e atualizou: diz quantas atualizou, sem contar duas vezes",
       aviso_custo_real(1, [("custo_fixo", "Luz")]).startswith("📌 1 valor")
       and "identificada" not in aviso_custo_real(1, [("custo_fixo", "Luz")]))
    _src_ccr = _insp.getsource(_conferir_custo_real)
    ok("a tela mostra o aviso como informação, e só erro de verdade avisa",
       "st.info(aviso_custo_real(" in _src_ccr
       and "meses_para_conferir(linhas, competencia)" in _src_ccr)

    print("\nfalhas:", falhas)

    # ── BOLETO PAGO SEM CADASTRO = MERCADORIA (dono, 19/10) ──────────────
    # "Boleto bancário, quase sempre será compra de mercadoria." O que paga
    # um boleto CADASTRADO na aba Boletos continua BOLETO — o estoque dele
    # já entra como mercadoria pela baixa, e marcar de novo contaria duas
    # vezes. PELA CADEIA: o boleto na forma de `cheques.normalizar`, e a
    # linha do extrato com as chaves que `extrato_itau.ler` monta.
    import cheques as _ch_bt
    _cad = [_ch_bt.normalizar({"tipo": "BOLETO", "favorecido": "APEXIMP",
                               "vencimento": "2026-10-20", "valor": 2430.0,
                               "situacao": "EM ABERTO"})]
    _lx = lambda d, v, desc: {"data": d, "descricao": desc, "razao_social": "",
                              "cnpj": "", "valor": v, "tipo": "boleto",
                              "cheque": None, "cartao": None}
    _bl = [_lx("2026-10-20", -2430.0, "BOLETO PAGO APEXIMP"),
           _lx("2026-10-08", -1385.0, "BOLETO PAGO LEXTACK")]
    _sem = finalidade_dos_boletos(_bl, _cad)
    ok("boleto que paga um cadastrado continua BOLETO (o estoque já conta pela baixa)",
       _bl[0]["finalidade"] == "BOLETO")
    ok("boleto pago sem cadastro entra como MERCADORIA, e a tela sabe quais foram",
       _bl[1]["finalidade"] == "MERCADORIA" and _sem == [_bl[1]])
    ok("linha que já veio com finalidade não é tocada",
       finalidade_dos_boletos([dict(_lx("2026-10-08", -10.0, "x"), finalidade="IMPOSTO")], [])
       == [])
    ok("o extrato chama isto ANTES do carimbo por tipo",
       _insp.getsource(_processar).index("finalidade_dos_boletos(")
       < _insp.getsource(_processar).index("POR_TIPO[_l[\"tipo\"]]"))

    # ── O CHEQUE RECEBE A FINALIDADE DO QUE PAGOU (dono, 21/12) ─────────
    # Pela CADEIA: o cadastro passa por `cheques.normalizar`, o extrato tem a
    # descrição real do Itaú, e o casamento é o `baixas_pelo_extrato` de
    # verdade — e não um "certas" escrito à mão.
    import cheques as _chq_t
    _cad = [_chq_t.normalizar({"tipo": "CHEQUE", "folha": "504", "vencimento": "2026-11-10",
                               "valor": 1605.80, "envio": 1600.00, "favorecido": "VIDROS SA"}),
            _chq_t.normalizar({"tipo": "CHEQUE", "folha": "505", "vencimento": "2026-11-12",
                               "valor": 300.00, "envio": 0, "estoque": 0, "favorecido": "X"})]
    _ext = [{"data": "2026-11-11", "descricao": "CH COMPENSADO 001 000504", "valor": -1605.80,
             "tipo": "cheque", "cheque": "504", "finalidade": "CHEQUES"},
            {"data": "2026-11-13", "descricao": "CH COMPENSADO 001 000505", "valor": -300.00,
             "tipo": "cheque", "cheque": "505", "finalidade": "CHEQUES"},
            {"data": "2026-11-14", "descricao": "CH COMPENSADO 001 000999", "valor": -50.00,
             "tipo": "cheque", "cheque": "999", "finalidade": "CHEQUES"}]
    _n_ch = marcar_cheques_de_compra(_ext, _chq_t.baixas_pelo_extrato(_cad, _ext)[0])
    # Todo cheque CADASTRADO é de compra: `cheques.normalizar` calcula o
    # estoque como valor − envio quando ele não vem (cheques.py:297). Um
    # teste meu supôs um cheque cadastrado "sem estoque", que o sistema não
    # produz (Forma 7) — os dois casados viram MERCADORIA.
    ok("cheque CADASTRADO casado pela folha vira MERCADORIA (os dois)",
       _ext[0]["finalidade"] == _ext[1]["finalidade"] == "MERCADORIA" and _n_ch == 2)
    ok("cheque que não casa com cadastro continua CHEQUES (a DRE avisa)",
       _ext[2]["finalidade"] == "CHEQUES")

    # ── JUSTIFICATIVA (dono, 21/12) ──────────────────────────────────────
    ok("justificativa: célula intocada (None/NaN) é vazio, nunca a palavra None",
       texto_da_celula(None) == "" and texto_da_celula(float("nan")) == ""
       and texto_da_celula("  caneca   do kit ") == "caneca do kit")
    _lm = [{"id": "a", "justificativa": ""}, {"id": "b", "justificativa": "papel"},
           {"id": "c", "justificativa": "x"}]
    ok("justificativa: o editor do mês grava só o que mudou — inclusive apagar",
       justificativas_mudadas(_lm, [{"id": "a", JUSTIF: None}, {"id": "b", JUSTIF: "papel"},
                                    {"id": "c", JUSTIF: float("nan")}]) == {"c": ""}
       and justificativas_mudadas(_lm, [{"id": "a", JUSTIF: "kit"}]) == {"a": "kit"})
    # A fila DO ARQUIVO, pela cadeia: `_enriquecer` sobre o extrato lido, e as
    # linhas gravadas por `lancamentos.gravar` numa aba falsa.
    import lancamentos as _lan_jt
    class _AbaJt:
        def __init__(self):
            self.linhas = [_lan_jt.COLUNAS]
        def get_all_records(self):
            return [dict(zip(self.linhas[0], l)) for l in self.linhas[1:]]
        def append_rows(self, ls, **kw):
            self.linhas += [[str(c) for c in l] for l in ls]
    _ext_j = [{"data": "2026-12-22", "descricao": "PIX ENVIADO Porta 2 Relógio + Jóias (kit)?",
               "favorecido": "Porta 2 Relógio + Jóias", "valor": -89.9},
              {"data": "2026-12-23", "descricao": "PIX ENVIADO Porta 2 Relógio + Jóias (kit)?",
               "favorecido": "Porta 2 Relógio + Jóias", "valor": -45.0}]
    _abj = _AbaJt()
    _g_abj = _lan_jt._aba
    try:
        _lan_jt._aba = lambda: _abj
        _lan_jt.carregar.clear()
        _lan_jt.gravar(_ext_j, "itau-0099275-0", "leo")
        _lan_jt.carregar.clear()
        _grav_j = _lan_jt.carregar()
    finally:
        _lan_jt._aba = _g_abj
        _lan_jt.carregar.clear()
    _fila_j = _enriquecer([{"favorecido": "Porta 2 Relógio + Jóias"}], _ext_j, "itau-0099275-0")
    _pj, _semj = justificativas_da_fila(_fila_j, [{JUSTIF: "Fornecedor de caixas"}], _grav_j)
    # 25/12: SÓ AQUELA COMPRA — a que a linha mostra (a mais recente).
    _id_23 = next(g["id"] for g in _grav_j if g["data"] == "2026-12-23")
    ok("justificativa: a linha da fila (nome com + ( ) ?) vale só para a compra que ela mostra",
       len(_fila_j) == 1 and _pj == {_id_23: "Fornecedor de caixas"} and _semj == 0
       and representante(_fila_j[0])["data"] == "23/12/2026")
    _pj2, _semj2 = justificativas_da_fila(_fila_j, [{JUSTIF: None}], _grav_j)
    ok("justificativa: linha da fila sem texto não grava nada", _pj2 == {} and _semj2 == 0)
    _pj3, _semj3 = justificativas_da_fila(_fila_j, [{JUSTIF: "x"}], [])
    ok("justificativa: compra não gravada é contada, e não some calada", _pj3 == {} and _semj3 == 1)
    _fg_j = fila_dos_gravados([dict(g, finalidade="") for g in _grav_j], {})
    _pj4, _ = justificativas_da_fila(_fg_j, [{JUSTIF: "y"}] * len(_fg_j), [])
    ok("justificativa: a fila dos gravados usa o id da compra mostrada (sem casar pelo fato)",
       sorted(_pj4) == [_id_23])
    # A SUGESTÃO: o último texto do mesmo nome, nunca escrito na célula.
    _ult = ultimas_justificativas([dict(g, justificativa=t) for g, t in
                                   zip(sorted(_grav_j, key=lambda x: x["data"]), ("caixa antiga", "caixa nova"))])
    ok("justificativa: a sugestão é o ÚLTIMO texto do mesmo nome (com + ( ) ? no nome)",
       sugestao_para("Porta 2 Relógio + Jóias", _ult) == "caixa nova"
       and sugestao_para("Outro nome", _ult) == "")

    # O CODIGO DE SAIDA. Sem ele, quem le `returncode` ve este modulo como
    # aprovado SEMPRE — e o `conferir.py` e o `checar_mutacao.py` leem
    # exatamente isso. Era assim que as entradas apontadas para ca ficavam
    # verdes por acidente, medindo nada.
    __import__("sys").exit(1 if falhas else 0)
