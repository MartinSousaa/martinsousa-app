import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
import pandas as pd
from datetime import datetime

import planilha as _plan
import placar_core as _pc_br   # a porta unica da hora de Brasilia
# Nome vindo do ambiente: producao usa o padrao, homologacao usa a copia.
PLANILHA_NOME = _plan.nome()
ABA_NOME = "atividades"
# `conteudo` guarda O QUE FOI GERADO — o texto da descrição, os títulos, as
# palavras-chave. Todas as outras colunas descrevem o CADASTRO do produto ou
# o evento; nenhuma guardava o resultado do trabalho.
#
# O dono, 25/09: *"a gente não consegue consultar na aba históricos a
# descrição que foi gerada"*. Não conseguia porque ela não estava lá: a
# descrição entrava como "1.847 caracteres" (`descricao.py:615`) e os títulos
# como "10 títulos gerados" (`tit_ml.py:198`) — a contagem, não o conteúdo.
# O texto não era gravado em lugar nenhum do Studio.
COLUNAS = ["data_hora", "usuario", "tipo", "produto", "resumo",
           "codigo", "cor", "medidas", "peso", "link_capa", "link_pasta",
           "material", "caracteristicas", "diferenciais", "uso", "categoria",
           "conteudo"]


# Reutiliza a conexao entre reruns. Sem isso cada chamada refazia
# from_service_account_info + gspread.authorize + open() + worksheet() —
# quatro idas a rede antes de ler o primeiro dado, por modulo, a cada rerun.
def _crono(rotulo, seg, detalhe=""):
    """Registra quanto custou uma ida a planilha. Nunca derruba a leitura."""
    try:
        import cronometro
        cronometro.marcar(rotulo, seg, detalhe)
    except Exception:
        pass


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
        aba = planilha.worksheet(ABA_NOME)
        # Garante que colunas novas existem no cabeçalho sem apagar dados
        cabecalho = aba.row_values(1)
        # Compara normalizado. "Peso" com maiuscula, ou "peso " com espaco, nao
        # batia com "peso" e uma coluna NOVA e VAZIA era criada no fim. A leitura
        # (get_all_records) monta um dicionario: a segunda coluna de mesmo nome
        # sobrescreve a primeira, e o valor gravado desaparecia.
        _norm = lambda c: str(c).strip().lower()
        vistos = {_norm(c) for c in cabecalho}
        for col in COLUNAS:
            if _norm(col) not in vistos:
                aba.add_cols(1)
                aba.update_cell(1, len(cabecalho) + 1, col)
                cabecalho.append(col)
                vistos.add(_norm(col))
        return aba
    except gspread.exceptions.WorksheetNotFound:
        aba = planilha.add_worksheet(title=ABA_NOME, rows=2000, cols=len(COLUNAS))
        aba.append_row(COLUNAS, value_input_option="RAW")
        return aba


def _limpar_markdown(texto):
    """Tira marcação de markdown e espaços sobrando de um nome de produto."""
    import re as _re_md
    s = str(texto or "")
    s = _re_md.sub(r"[*_`#]+", "", s)
    return _re_md.sub(r"\s+", " ", s).strip()


def _garantir_colunas(aba, cabecalho_real):
    """Acrescenta no cabeçalho as colunas que a aba ainda não tem. (novo cab).

    Escreve SÓ as que faltam, uma célula por vez. Reescrever a linha inteira
    renomearia as que já existem — e como esta função grava POR NOME, uma
    coluna renomeada passa a receber o valor de outra, em silêncio. Foi assim
    que o peso preenchido chegava vazio na aba Imagem.
    """
    faltando = [c for c in COLUNAS if c not in
                [str(x).strip().lower() for x in cabecalho_real]]
    if not faltando:
        return cabecalho_real
    try:
        import gspread.utils as _gu
        novo = list(cabecalho_real)
        for nome in faltando:
            novo.append(nome)
            aba.update(_gu.rowcol_to_a1(1, len(novo)), [[nome]],
                       value_input_option="RAW")
        return novo
    except Exception:
        return cabecalho_real


def registrar_atividade(usuario, tipo, produto, resumo,
                        codigo="", cor="", medidas="", peso="",
                        link_capa="", link_pasta="",
                        material="", caracteristicas="", diferenciais="", uso="", categoria="",
                        conteudo=""):
    """Grava uma linha no historico. Retorna True/False.

    Uma falha aqui nunca derruba a tela principal -- mas tambem nao passa em
    silencio: o historico alimenta o placar e a analise de metas, entao um
    registro perdido vira credito perdido para o colaborador.
    """
    try:
        aba = _aba()
        # O nome ia para a planilha com os ** do markdown. No Histórico eles
        # apareciam como texto, e pior: o mesmo produto virava duas linhas
        # diferentes — uma com asteriscos e uma sem — partindo o histórico dele
        # em dois. Aqui o nome entra limpo.
        produto = _limpar_markdown(produto)

        # Grava por NOME de coluna, nao por posicao.
        #
        # append_row escreve na ordem da lista. Se o cabecalho da planilha
        # estiver em outra ordem — e ele fica, porque colunas novas sao
        # acrescentadas no fim ao longo do tempo — cada valor cai debaixo do
        # rotulo errado. Foi assim que o peso preenchido chegava vazio na aba
        # Imagem enquanto medidas e material passavam.
        valores = {
            "data_hora": _pc_br.agora_br().strftime("%d/%m/%Y %H:%M"),
            "usuario": usuario, "tipo": tipo, "produto": produto,
            "resumo": resumo, "codigo": codigo, "cor": cor, "medidas": medidas,
            "peso": peso, "link_capa": link_capa, "link_pasta": link_pasta,
            "material": material, "caracteristicas": caracteristicas,
            "diferenciais": diferenciais, "uso": uso, "categoria": categoria,
            # A célula do Sheets aceita 50 mil caracteres. Uma descrição dá
            # uns 2 mil; dez títulos, 600. O corte é folga, não aperto — e
            # guardar pela metade seria pior que não guardar, porque quem
            # consulta não teria como saber que falta pedaço.
            "conteudo": str(conteudo or "")[:45000],
        }
        try:
            cabecalho_real = aba.row_values(1)
        except Exception:
            cabecalho_real = list(COLUNAS)
        if not cabecalho_real:
            cabecalho_real = list(COLUNAS)
        # A COLUNA NOVA PRECISA EXISTIR NO CABEÇALHO. Esta função grava por
        # NOME contra o cabeçalho real: sem a coluna lá, o conteúdo é
        # descartado sem um aviso sequer.
        cabecalho_real = _garantir_colunas(aba, cabecalho_real)
        linha = [valores.get(str(c).strip().lower(), "") for c in cabecalho_real]
        aba.append_row(linha, value_input_option="RAW")
        carregar_atividades.clear()
        return True
    except Exception:
        try:
            st.warning(
                f"⚠️ '{tipo}' foi concluído, mas não entrou no histórico. "
                "Isso afeta seu placar e suas metas — avise o administrador."
            )
        except Exception:
            pass
        return False


@__import__("pre_leitura").copia(600)
def carregar_atividades():
    aba = _aba()
    import time as _t_crono
    _t0_crono = _t_crono.perf_counter()
    registros = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
    _crono("Planilha: atividades", _t_crono.perf_counter() - _t0_crono,
           f"{len(registros)} linhas")
    df = pd.DataFrame(registros)
    if not df.empty:
        df.columns = [str(c).strip().lower() for c in df.columns]
        # Limpa também na LEITURA, não só na escrita: as linhas gravadas antes
        # desta correção continuam com ** na planilha, e sem isto o mesmo
        # produto seguiria partido em duas no Histórico.
        if "produto" in df.columns:
            df["produto"] = df["produto"].apply(_limpar_markdown)
        # Garante que colunas novas existem mesmo em planilhas antigas
        for col in ["codigo", "cor", "medidas", "peso", "link_capa", "link_pasta",
                    "material", "caracteristicas", "diferenciais", "uso", "categoria"]:
            if col not in df.columns:
                df[col] = ""
    return df


def diagnostico_codigo(codigo):
    """O que a planilha REALMENTE tem para este código, campo a campo.

    Existe para não discutir de memória: quando a tela diz que falta um dado que
    o colaborador preencheu, isto mostra a linha crua e o cabeçalho de verdade.
    """
    try:
        df = carregar_atividades()
        aba = _aba()
        cabecalho = aba.row_values(1)
    except Exception as e:
        return {"erro": str(e)[:200]}
    if df.empty or "codigo" not in df.columns:
        return {"erro": "Histórico vazio ou sem coluna de código."}
    achados = df[df["codigo"].astype(str).str.strip() == str(codigo).strip()]
    return {
        "cabecalho": cabecalho,
        "duplicadas": sorted({c for c in
                              [str(x).strip().lower() for x in cabecalho]
                              if [str(y).strip().lower() for y in cabecalho].count(c) > 1}),
        "linhas": achados.to_dict("records"),
    }


def buscar_por_codigo(codigo):
    """Retorna o dict de dados da última atividade de Descrição com esse código,
    ou None se não encontrar. Usado pelo módulo de Imagem."""
    try:
        df = carregar_atividades()
        if df.empty or "codigo" not in df.columns:
            return None
        mask = (df["codigo"].astype(str).str.strip() == str(codigo).strip()) & \
               (df["tipo"].str.contains("Descrição", case=False, na=False))
        encontrados = df[mask]
        if encontrados.empty:
            return None

        # Junta as linhas do código, da mais recente para a mais antiga, ficando
        # com o primeiro valor NÃO VAZIO de cada campo.
        #
        # Antes valia só a última linha. Quando o mesmo código era registrado de
        # novo sem peso — regeração, ajuste, pré-preenchimento — a linha nova
        # apagava o peso que a anterior tinha. A tela da Imagem então mostrava
        # "Peso: —" e acusava o colaborador de não ter preenchido um dado que
        # ele preencheu, e a imagem de características técnicas ficava bloqueada
        # sem motivo real.
        ultimo = {}
        for _, linha in encontrados.iloc[::-1].iterrows():
            for chave, valor in linha.items():
                if str(ultimo.get(chave, "") or "").strip():
                    continue
                if str(valor or "").strip():
                    ultimo[chave] = valor
        return {
            "nome_produto": ultimo.get("produto", ""),
            "codigo": ultimo.get("codigo", ""),
            "cor": ultimo.get("cor", ""),
            "medidas": ultimo.get("medidas", ""),
            "peso": ultimo.get("peso", ""),
            "link_capa": ultimo.get("link_capa", ""),
            "resumo": ultimo.get("resumo", ""),
            "material": ultimo.get("material", ""),
            "caracteristicas": ultimo.get("caracteristicas", ""),
            "diferenciais": ultimo.get("diferenciais", ""),
            "uso": ultimo.get("uso", ""),
            "categoria": ultimo.get("categoria", ""),
        }
    except Exception:
        return None



@st.cache_data(ttl=300, show_spinner=False)
def _imagens_da_pasta(pasta_id):
    """Lista as imagens de uma pasta do Drive. Retorna [(id, nome), ...].

    Cache de 5 min porque o Histórico redesenha a cada interação e uma chamada
    de rede por card tornaria a aba lenta de novo.
    """
    if not pasta_id:
        return []
    import gdrive
    arquivos = gdrive.listar(
        f"'{pasta_id}' in parents and trashed=false and mimeType contains 'image/'",
        fields="files(id,name)",
    )
    return [(a.get("id", ""), a.get("name", "")) for a in arquivos if a.get("id")]


@st.cache_data(ttl=300, show_spinner=False)
def _prompts_da_pasta(pasta_id):
    """Os .txt de histórico de prompts que estão na pasta do produto.

    Eles são salvos junto com as imagens (`imagem.salvar_prompts_na_pasta`),
    um por rodada, com a data no nome. Aqui só se lista — abrir é no Drive,
    que já sabe mostrar texto.

    Mesmo cache das imagens, e pelo mesmo motivo: o Histórico redesenha a
    cada interação, e uma chamada de rede por card deixaria a aba lenta.
    """
    if not pasta_id:
        return []
    import gdrive
    arquivos = gdrive.listar(
        f"'{pasta_id}' in parents and trashed=false "
        f"and mimeType='text/plain'",
        fields="files(id,name)",
    )
    return [(a.get("id", ""), a.get("name", "")) for a in arquivos
            if a.get("id")]


def _id_da_pasta(link_pasta):
    """Extrai o ID da pasta a partir do link salvo no histórico."""
    import re as _re_pasta
    m = _re_pasta.search(r"/folders/([a-zA-Z0-9_-]+)", link_pasta or "")
    return m.group(1) if m else ""


def pagina_historico():
    st.subheader("Histórico de Atividades")

    try:
        df = carregar_atividades()
    except Exception as e:
        st.error(f"Não consegui carregar o histórico: {e}")
        return

    if df.empty:
        st.info("Nenhuma atividade registrada ainda.")
        return

    # ── FILTROS ────────────────────────────────────────────────────────────────
    col_busca, col_filtro, col_ordem = st.columns([3, 1, 1])
    busca = col_busca.text_input(
        "🔍 Buscar por produto ou código",
        placeholder="ex: Bengala, MS-BENG-..."
    )
    usuarios_disponiveis = ["Todos"] + sorted(df["usuario"].dropna().unique().tolist())
    filtro_usuario = col_filtro.selectbox("Usuário", usuarios_disponiveis)
    ordem_escolhida = col_ordem.selectbox(
        "Ordenar por data",
        ["Mais recente primeiro", "Mais antiga primeiro"],
        key="hist_ordem",
    )
    _decrescente = ordem_escolhida == "Mais recente primeiro"

    df_exibir = df.copy()
    if filtro_usuario != "Todos":
        df_exibir = df_exibir[df_exibir["usuario"] == filtro_usuario]
    if busca:
        termo = busca.strip().lower()
        mask = (
            df_exibir["produto"].astype(str).str.lower().str.contains(termo, na=False, regex=False) |
            df_exibir.get("codigo", pd.Series([""] * len(df_exibir))).astype(str).str.lower().str.contains(termo, na=False, regex=False)
        )
        df_exibir = df_exibir[mask]

    if df_exibir.empty:
        st.info("Nenhum resultado para essa busca.")
        return

    # A data e gravada como texto "%d/%m/%Y %H:%M". Ordenar essa string coloca
    # 30/07 acima de 25/08, porque compara caractere a caractere — o dia vem
    # primeiro. Convertendo para data de verdade a ordem passa a ser a real.
    # Linhas com data ilegivel viram NaT e vao para o fim, em vez de derrubar a tela.
    df_exibir["_dt"] = pd.to_datetime(
        df_exibir["data_hora"], format="%d/%m/%Y %H:%M", errors="coerce"
    )
    df_exibir = df_exibir.sort_values(
        "_dt", ascending=not _decrescente, na_position="last"
    ).reset_index(drop=True)

    # ── AGRUPAMENTO POR PRODUTO + CÓDIGO ──────────────────────────────────────
    # Chave de grupo: código (se tiver) ou nome do produto
    def _chave_grupo(row):
        cod = str(row.get("codigo", "")).strip()
        prod = str(row.get("produto", "sem produto")).strip()
        return f"{prod}__{cod}" if cod else prod

    df_exibir["_grupo"] = df_exibir.apply(_chave_grupo, axis=1)

    # Ordem dos grupos: pelo timestamp mais recente de cada grupo
    # O grupo e posicionado pela atividade mais recente que ele contem, e a
    # ordem segue o que o colaborador escolheu no filtro.
    ordem_grupos = (
        df_exibir.groupby("_grupo")["_dt"].max()
        .sort_values(ascending=not _decrescente, na_position="last")
        .index.tolist()
    )

    # Extrai ID do Drive para thumbnail — definida fora do loop (evita redefinição)
    import re as _re_hist
    def _thumb_url(drive_link):
        m = _re_hist.search(r'/d/([a-zA-Z0-9_-]+)', drive_link or "")
        return f"https://drive.google.com/uc?export=view&id={m.group(1)}" if m else None

    # Placeholder para mensagem de sucesso fora dos expanders (evita RemoveChild do React)
    _msg_sucesso = st.empty()
    if st.session_state.get("_hist_msg_sucesso"):
        _msg_sucesso.success(st.session_state.pop("_hist_msg_sucesso"))

    for chave in ordem_grupos:
        grupo = df_exibir[df_exibir["_grupo"] == chave].copy()

        # Metadados do grupo
        produto_nome = grupo["produto"].dropna().iloc[0] if not grupo["produto"].dropna().empty else "—"
        codigos = grupo["codigo"].astype(str).str.strip().replace("", None).dropna().unique().tolist()
        codigo_principal = codigos[0] if codigos else ""
        usuarios_grupo = sorted(grupo["usuario"].dropna().unique().tolist())
        data_ultima = grupo["data_hora"].max()
        n_atividades = len(grupo)

        # ── Label de tipo de atividade (ícones por etapa)
        tipos_presentes = grupo["tipo"].dropna().unique().tolist()
        icones = []
        for t in tipos_presentes:
            tl = t.lower()
            if "descriç" in tl:  icones.append("📝")
            elif "imagem" in tl: icones.append("🖼️")
            elif "ajuste" in tl: icones.append("✏️")
            elif "título" in tl: icones.append("🔤")
            elif "palavra" in tl: icones.append("🔍")
            elif "viab" in tl:   icones.append("📊")
            else:                icones.append("📌")
        etapas_str = " ".join(dict.fromkeys(icones))  # sem duplicatas, mantém ordem

        # ── Link do Drive (mais recente)
        link_pasta_vals = grupo["link_pasta"].astype(str).str.strip().replace("", None).dropna()
        link_pasta = link_pasta_vals.iloc[-1] if not link_pasta_vals.empty else ""

        # ── Capa (imagem gerada mais recente, se houver link_capa no grupo)
        link_capa_vals = grupo["link_capa"].astype(str).str.strip().replace("", None).dropna()
        link_capa = link_capa_vals.iloc[-1] if not link_capa_vals.empty else ""

        # ── Detalhes rápidos (cor, medidas)
        cor_val   = grupo["cor"].astype(str).str.strip().replace("", None).dropna()
        med_val   = grupo["medidas"].astype(str).str.strip().replace("", None).dropna()

        # ── Header do card ────────────────────────────────────────────────────
        label_expander = (
            f"{etapas_str}  **{produto_nome}**"
            + (f"  ·  `{codigo_principal}`" if codigo_principal else "")
            + f"  ·  {n_atividades} etapa(s)"
            + f"  ·  {', '.join(usuarios_grupo)}"
            + f"  ·  {data_ultima}"
        )

        with st.expander(label_expander, expanded=False):
            # Thumbnail da imagem + metadados lado a lado
            # Sempre cria as 2 colunas (estrutura fixa — evita RemoveChild do React)
            _col_thumb, _col_meta = st.columns([1, 4])
            thumb = _thumb_url(link_capa)
            if thumb:
                _col_thumb.image(thumb, use_container_width=True)
            else:
                _col_thumb.empty()  # placeholder fixo — mantém estrutura DOM estável

            meta = []
            if cor_val.any():    meta.append(f"🎨 **Cor:** {cor_val.iloc[0]}")
            if med_val.any():    meta.append(f"📐 **Medidas:** {med_val.iloc[0]}")
            if codigo_principal: meta.append(f"📋 **Código:** `{codigo_principal}`")
            _col_meta.caption("  ·  ".join(meta) if meta else "")

            st.markdown("---")

            # Lista de etapas (mais recente primeiro)
            #
            # ── O QUE FOI GERADO, E NÃO SÓ QUE FOI ──────────────────────
            #
            # O dono, 25/09: "a gente não consegue consultar na aba
            # históricos a descrição que foi gerada". A linha dizia "1.847
            # caracteres" e o texto não estava em lugar nenhum.
            #
            # O botão só desenha o texto quando alguém pede: um `st.code` de
            # dois mil caracteres por etapa, em todos os cards abertos, é
            # página pesada para quem só queria ver quem fez o quê.
            #
            # E é BOTÃO, não expander: este bloco já está dentro de um
            # expander, e o Streamlit não aninha um dentro do outro.
            for _i_etapa, (_, row) in enumerate(grupo.iterrows()):
                resumo_txt = str(row.get("resumo", "")).strip()
                resumo_curto = resumo_txt[:120] + ("…" if len(resumo_txt) > 120 else "")
                col_d, col_u, col_t, col_r = st.columns([2, 1, 2, 4])
                col_d.caption(str(row.get("data_hora", "")))
                col_u.caption(str(row.get("usuario", "")))
                col_t.markdown(f"**{row.get('tipo', '')}**")
                _conteudo = str(row.get("conteudo", "") or "").strip()
                if not _conteudo:
                    col_r.caption(resumo_curto or "—")
                    continue
                _k_cont = f"_hist_cont_{chave}_{_i_etapa}"
                if col_r.button(
                        f"📄 {resumo_curto or 'ver o que foi gerado'}",
                        key=f"btn_cont_{chave}_{_i_etapa}",
                        use_container_width=True,
                        help="Mostra o texto que foi gerado nesta etapa"):
                    st.session_state[_k_cont] = not st.session_state.get(_k_cont, False)
                if st.session_state.get(_k_cont):
                    # `st.code` porque ele vem com o botão de copiar do
                    # Streamlit: quem consulta quase sempre quer levar o
                    # texto, e copiar da tela à mão perde quebra de linha.
                    st.code(_conteudo, language=None)

            st.markdown("---")

            # Ações do card — colunas sempre renderizadas (estrutura fixa)
            col_drive, col_ver, col_prompt, col_btn = st.columns([1, 1, 1, 1])
            col_drive.markdown(f"[📁 Abrir pasta no Drive]({link_pasta})" if link_pasta else "")

            # Visualizar as imagens sem sair do Studio.
            #
            # A listagem so acontece quando o colaborador pede: o Streamlit executa
            # o corpo de tudo que esta na tela a cada rerun, entao listar a pasta de
            # todo card faria uma chamada de rede por card, em toda interacao.
            _pasta_id = _id_da_pasta(link_pasta)
            _chave_ver = f"_hist_ver_imgs_{chave}"
            if _pasta_id:
                if col_ver.button("🖼️ Ver imagens", key=f"ver_imgs_{chave}",
                                  use_container_width=True):
                    st.session_state[_chave_ver] = not st.session_state.get(_chave_ver, False)
            else:
                col_ver.empty()  # placeholder fixo — mantém a estrutura estável

            # ── O HISTORICO DE PROMPTS DESTE PRODUTO ────────────────
            #
            # Os .txt sobem junto com as imagens, um por rodada. Aqui eles
            # sao listados; abrir e no Drive, que ja sabe mostrar texto.
            _chave_prm = f"_hist_ver_prompts_{chave}"
            if _pasta_id:
                if col_prompt.button("📄 Prompts", key=f"ver_prm_{chave}",
                                     use_container_width=True,
                                     help="Histórico de prompts salvo com as "
                                          "imagens deste produto"):
                    st.session_state[_chave_prm] = not st.session_state.get(
                        _chave_prm, False)
            else:
                col_prompt.empty()

            if st.session_state.get(_chave_prm) and _pasta_id:
                _prms = _prompts_da_pasta(_pasta_id)
                if not _prms:
                    st.info(
                        "Nenhum histórico de prompts nesta pasta. Ele passa a "
                        "ser salvo junto com as imagens a partir de 25/09 — o "
                        "que foi gerado antes disso não foi registrado.")
                else:
                    for _pid, _pnome in _prms:
                        st.markdown(
                            f"📄 [{_pnome}]"
                            f"(https://drive.google.com/file/d/{_pid}/view)")

            if st.session_state.get(_chave_ver) and _pasta_id:
                _imgs = _imagens_da_pasta(_pasta_id)
                if not _imgs:
                    st.info(
                        "Nenhuma imagem encontrada nessa pasta. Ou elas não chegaram a "
                        "ser salvas no Drive, ou a pasta foi movida."
                    )
                else:
                    import gdrive as _gd_hist
                    _cols_img = st.columns(4)
                    for _i, (_fid, _fnome) in enumerate(_imgs):
                        with _cols_img[_i % 4]:
                            st.image(
                                _gd_hist.url_thumbnail(_fid, 400),
                                caption=_fnome[:28],
                                use_container_width=True,
                            )
                            st.markdown(
                                f"[abrir](https://drive.google.com/file/d/{_fid}/view)"
                            )
            if codigo_principal:
                if col_btn.button(
                    "📋 Usar este código na aba Imagem",
                    key=f"usar_cod_{chave}",
                    use_container_width=True,
                ):
                    st.session_state["img_codigo_importado"] = codigo_principal
                    st.session_state["img_nome_importado"] = produto_nome
                    # Armazena msg para renderizar FORA do expander (evita RemoveChild)
                    st.session_state["_hist_msg_sucesso"] = f"Código **{codigo_principal}** copiado! Vá para a aba Imagem."
                    st.rerun()
            else:
                col_btn.empty()  # placeholder fixo


# ── Conferência ──────────────────────────────────────────────────────────────
# `python3 atividades.py`. Só o que é função pura e a gravação, contra uma aba
# de mentira — a tela se confere em `checar_tela.py`.
if __name__ == "__main__":
    import inspect as _insp

    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    class _AbaFalsa:
        def __init__(self, cab):
            self.cab, self.escritas, self.linhas = list(cab), [], []

        def row_values(self, n):
            return self.cab

        def update(self, faixa, vals, **kw):
            self.escritas.append((faixa, vals[0][0]))
            self.cab.append(vals[0][0])

        def append_row(self, linha, **kw):
            self.linhas.append(linha)

    # ── A COLUNA DO CONTEUDO ────────────────────────────────────────────
    #
    # "A gente nao consegue consultar na aba historicos a descricao que foi
    # gerada" — dono, 25/09. Nao conseguia porque ela nao estava la: a
    # descricao entrava como "1.847 caracteres" e o texto nao era gravado em
    # lugar nenhum do Studio.
    ok("conteudo e uma coluna do historico", "conteudo" in COLUNAS)
    ok("e ela e a ultima, para nao mexer na ordem das que ja existem",
       COLUNAS[-1] == "conteudo")

    # ── A ABA ANTIGA GANHA A COLUNA QUE FALTA ───────────────────────────
    _a = _AbaFalsa(COLUNAS[:-1])
    _novo = _garantir_colunas(_a, list(_a.cab))
    ok("a coluna que falta e acrescentada", "conteudo" in _novo)
    ok("uma escrita so, na celula certa",
       len(_a.escritas) == 1 and _a.escritas[0][1] == "conteudo")
    # E SO ELA: reescrever a linha inteira renomearia as que ja existem, e
    # como esta funcao grava POR NOME, uma coluna renomeada passa a receber o
    # valor de outra. Foi assim que o peso chegava vazio na aba Imagem.
    ok("nenhuma coluna existente e reescrita",
       all(f != "A1" for f, _ in _a.escritas))
    ok("aba ja completa nao e tocada",
       _AbaFalsa(COLUNAS).escritas == []
       and _garantir_colunas(_AbaFalsa(COLUNAS), list(COLUNAS)) == list(COLUNAS))

    # ── A GRAVACAO E POR NOME, E O CONTEUDO CHEGA ───────────────────────
    _aba_teste = _AbaFalsa(COLUNAS[:-1])
    globals()["_aba"] = lambda: _aba_teste
    globals()["carregar_atividades"] = type(
        "F", (), {"clear": staticmethod(lambda: None)})()
    _ok_grav = registrar_atividade(
        "myrella", "Descrição", "Caneca Medieval", "1847 caracteres",
        codigo="MS-CAN-1", conteudo="Esta caneca de 400ml em aco inox…")
    ok("a gravacao devolve sucesso", _ok_grav is True)
    _linha = dict(zip(_aba_teste.cab, _aba_teste.linhas[0]))
    ok("o conteudo chega na coluna dele",
       _linha.get("conteudo", "").startswith("Esta caneca"))
    ok("e as outras colunas continuam no lugar",
       _linha.get("produto") == "Caneca Medieval"
       and _linha.get("codigo") == "MS-CAN-1"
       and _linha.get("tipo") == "Descrição")
    # SEM CONTEUDO continua funcionando: o historico e mais antigo que a coluna.
    _aba2 = _AbaFalsa(list(COLUNAS))
    globals()["_aba"] = lambda: _aba2
    registrar_atividade("leo", "Triagem de Produto", "Album", "categoria")
    ok("quem nao gera texto grava conteudo vazio",
       dict(zip(_aba2.cab, _aba2.linhas[0])).get("conteudo") == "")

    # UM TEXTO ABSURDO NAO ESTOURA A CELULA DO SHEETS (limite 50 mil).
    _aba3 = _AbaFalsa(list(COLUNAS))
    globals()["_aba"] = lambda: _aba3
    registrar_atividade("leo", "Descrição", "X", "y", conteudo="a" * 80_000)
    ok("texto gigante e cortado antes de ir para a planilha",
       len(dict(zip(_aba3.cab, _aba3.linhas[0]))["conteudo"]) == 45_000)

    # ── QUEM GERA TEXTO PASSA O TEXTO ───────────────────────────────────
    #
    # A guarda le os ARQUIVOS de quem gera: sem isto, a coluna existe e
    # continua vazia — que e o mesmo buraco com outro nome.
    for _arq, _oquê in (("descricao.py", "conteudo=descricao"),
                        ("tit_ml.py", "conteudo="),
                        ("palavras_chave.py", "conteudo=")):
        _fonte = open(_arq, encoding="utf-8").read()
        ok(f"{_arq} grava o que gerou", _oquê in _fonte)

    # ── A TELA MOSTRA, E SEM ANINHAR EXPANDER ───────────────────────────
    _pg = _insp.getsource(pagina_historico)
    ok("o card mostra o conteudo quando existe", '"conteudo"' in _pg)
    ok("por botao, e nao por expander dentro de expander",
       "btn_cont_" in _pg and "st.expander" not in _pg.split("Lista de etapas")[1])
    ok("e o historico de prompts tem botao proprio",
       "_prompts_da_pasta(" in _pg and "ver_prm_" in _pg)
    _pp = _insp.getsource(_prompts_da_pasta)
    ok("o listador de prompts pede SO texto, e nao imagem",
       "text/plain" in _pp and "image/" not in _pp)
    ok("e e cacheado, como o das imagens",
       "cache_data" in open(__file__, encoding="utf-8").read()
       .split("def _prompts_da_pasta")[0][-120:])

    print("\nfalhas:", falhas)
