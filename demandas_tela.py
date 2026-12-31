"""A página «📋 Demandas» (Gestão, só do dono — layout aprovado em 28/12).

Quatro cartões, «⚠ Parado com você», «Em desenvolvimento» com filtro por
Tabela e por área, e o rodapé. O dado e as contas vêm de `demandas` (puro);
aqui fica só o desenho e o cache.

REDE NO DESENHO: a leitura do GitHub passa SEMPRE pelo `_ler_com_cache`
(60 s, igual para todos — só o dono abre; 30/12: o Estagiário grava a cada
mudança e o dono quer «na hora»). Cada tecla no filtro redesenha a
página e lê do cache, nunca da rede. E a falha não derruba a página: vira o
aviso de onde o dado viria e o que falta.

OS CLIQUES NÃO NAVEGAM (regra 12): a seta ▸ e o «Ver todos» são <details>,
que o próprio navegador abre — sem link, sem passada nova do Streamlit.
`checar_navegador` clica e mede.
"""
from datetime import datetime

import streamlit as st

import demandas as D

CACHE_S = 60


@st.cache_data(ttl=CACHE_S, show_spinner=False)
def _ler_com_cache():
    """(dados, motivo, lido_em). O token nunca entra no que fica no cache."""
    import placar_core as _pc
    dados, motivo = D.ler()
    return dados, motivo, datetime.now(_pc.FUSO)


def _hoje():
    import placar_core as _pc
    return datetime.now(_pc.FUSO).date()


def _sem_dado(motivo):
    st.info(
        "**De onde vem esta página.** A Fila de demandas é uma planilha do Claude, "
        "que o Studio não lê. O Estagiário grava uma cópia dela, a cada mudança, no "
        f"arquivo `{D.CAMINHO}` do repositório privado do retrato, e o Studio lê "
        "de lá.\n\n"
        f"**O que falta agora:** {motivo}\n\n"
        "Enquanto isso, esta página não mostra nada — nenhum número aqui é inventado.")


def pagina(usuario_logado=None):
    import auth
    if not auth.eh_dono(usuario_logado):
        st.warning("Esta página é só do dono.")
        return
    st.markdown("### 📋 Demandas")
    try:
        dados, motivo, lido_em = _ler_com_cache()
    except Exception as e:
        dados, motivo, lido_em = None, f"A leitura falhou ({type(e).__name__}).", None
    if dados is None:
        _sem_dado(motivo)
        return
    hoje = _hoje()
    linhas = D.normalizar(dados)
    cl = D.classificar(linhas, hoje)
    gerado = D._txt(dados.get("gerado_em"))
    gerado_d = None
    try:
        gerado_d = datetime.fromisoformat(gerado) if gerado else None
    except ValueError:
        pass
    st.caption(
        (f"Fila gravada pelo Analista em {gerado_d:%d/%m às %H:%M}. " if gerado_d else "")
        + f"O Studio lê de novo a cada {CACHE_S} segundos.")

    st.markdown(D.cartoes_html(cl), unsafe_allow_html=True)

    st.markdown("#### ⚠ Parado com você")
    st.markdown(D.parado_html(cl["parado"], hoje), unsafe_allow_html=True)

    st.markdown("#### Em desenvolvimento")
    dev = cl["desenvolvimento"]
    c1, c2 = st.columns(2)
    tab = c1.selectbox("Tabela", ["Todas"] + D.opcoes(dev, "tabela"), key="dem_f_tabela")
    area = c2.selectbox("Área", ["Todas"] + D.opcoes(dev, "com_quem"), key="dem_f_area")
    dev = D.filtrar(dev, "" if tab == "Todas" else tab, "" if area == "Todas" else area)
    st.markdown(D.desenvolvimento_html(dev, hoje), unsafe_allow_html=True)

    st.markdown("---")
    r1, r2 = st.columns(2)
    with r1:
        st.markdown(f"#### Subiu nos últimos {D.DIAS_SUBIU} dias")
        st.markdown(D.rodape_html(cl["subiu"], "Nada subiu nos últimos 7 dias.", com_data=True),
                    unsafe_allow_html=True)
        st.caption("A data é a da última atualização da linha na Fila: a planilha "
                   "ainda não tem coluna própria para o dia da subida.")
    with r2:
        st.markdown("#### Parado fora daqui")
        st.markdown(D.rodape_html(cl["fora"], "Nada parado com terceiros.", campo="travado_em"),
                    unsafe_allow_html=True)
