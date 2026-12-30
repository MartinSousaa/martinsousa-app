from rotulos import brl as _brl_ms
import streamlit as st
import base64
import os
import sys as _sys_app
from datetime import date

st.set_page_config(page_title="MS Studio", layout="wide")

@st.cache_data
def _logo_b64(path):
    try:
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode()
    except Exception:
        return ""
from params_oficiais import (
    LPV_OFICIAL, NF_OFICIAL,
    ML_FAIXAS_PRECO, ML_FRETE_TABELA, ML_COMISSAO_POR_CATEGORIA,
    SHOPEE_FAIXAS, SHOPEE_FRETE_LIQUIDO,
    SHEIN_COMISSAO, SHEIN_FRETE_TABELA,
    TIKTOK_FAIXAS, TIKTOK_SFP_PCT, TIKTOK_SFP_TETO, TIKTOK_FRETE_LIQUIDO,
)
import financeiro
import lpv_mensal
import gestao
import atividades
import auth
import cronometro
import presenca
import rotulos
import chat_assistente
import placar
import analise_metas
import placar_core as _pc_login

# Dinheiro em R$ 58.490,56 em TODAS as tabelas (dono, 07/10). Um lugar só: as
# telas declaram a coluna com `format="R$ %.2f"` e quem desenha é `rotulos`.
rotulos.instalar_moeda(st)

# A TV é regenerada por um PROCESSO PRÓPRIO (tv_worker.py), subido pelo
# Procfile. Aqui ficava a única partida dela — e este arquivo é o script do
# Streamlit: ele só roda quando um navegador abre uma sessão. Como a TV é um
# arquivo estático, pedi-lo não abre sessão nenhuma. Depois de cada deploy o
# static/tv.html não existia até alguém abrir o Studio no navegador, e a TV
# ficava pedindo um arquivo que ainda não tinha sido escrito.
#
# A thread daqui continua como reserva, para quem roda o app sem o Procfile —
# desenvolvimento local. Com `TV_WORKER=1`, ela não sobe.
#
# E ELA NÃO PODE VOLTAR A SUBIR. O regenerador saiu do Procfile porque virou
# serviço próprio no Railway, com container próprio — foi assim que a volta da
# TV deixou de cair em cima de quem está no Studio. O `TV_WORKER=1` continua no
# Procfile justamente para tapar esta porta: sem ele, a regeneração renasce
# AQUI DENTRO, no processo do Streamlit, e o "Reconectando ao servidor" volta
# pela terceira vez — pior, porque agora seriam duas regenerações do mesmo
# painel, uma em cada container.
if os.environ.get("TV_WORKER") != "1":
    try:
        placar.iniciar_regenerador_tv()
    except Exception:
        pass  # a TV nunca pode impedir o app de subir

# A VIGIA DA FILA DO ESTOQUE (27/12): adota a fila do bipe de um processo que
# morreu, sem esperar alguém abrir o Estoque. Uma thread por processo; nas
# passadas seguintes isto só confere que ela está viva. Aqui, e não no
# `import estoque`: os testes importam o estoque e não podem adotar fila alheia.
# ANTES DE QUALQUER st.stop() (Testador, 29/12): a TV do escritório
# (`?tv=<token>`) e a tela de login param o script antes do resto. Depois de
# um deploy com só a TV aberta, a vigia não nascia, e os bipes que ficaram na
# fila esperavam alguém entrar no Studio.
try:
    import estoque as _est_vigia
    _est_vigia.vigiar_fila()
except Exception:
    pass   # a vigia é apoio: falhar aqui não pode impedir o Studio de abrir

# A PRÉ-LEITURA (29/12): a thread que lê antes do clique nasce aqui, antes de
# qualquer st.stop(), pelo mesmo motivo da vigia — depois de um deploy com só a
# TV aberta, a leitura das 6h e a do deploy não podem esperar alguém logar.
try:
    import pre_leitura as _pre_ligar
    _pre_ligar.ligar()
except Exception:
    pass

# Permite que Streamlit sirva .html com Content-Type correto (text/html)
try:
    import streamlit.web.server.app_static_file_handler as _sfh
    if ".html" not in _sfh.SAFE_APP_STATIC_FILE_EXTENSIONS:
        _sfh.SAFE_APP_STATIC_FILE_EXTENSIONS = (
            _sfh.SAFE_APP_STATIC_FILE_EXTENSIONS + (".html", ".htm")
        )
except Exception:
    pass

st.markdown("""
<style>
/* ══ TEMA ESCURO — padrão / após 18h ═══════════════════════════════════════ */
body, body.tema-escuro {
  --ms-fundo:         #3c3c3c;
  --ms-sidebar:       #515151;
  --ms-chat-bg:       #666666;
  --ms-chat-header:   #515151;
  --ms-chat-footer:   #5a5a5a;
  --ms-chat-input:    #666666;
  --ms-divisor:       #666666;
  --ms-input:         #666666;
  --ms-borda:         #888888;
  --ms-texto:         #e0e0e0;
  --ms-texto-sec:     #b8b8b8;
  --ms-hover:         #5c5c5c;
  --ms-metric-bg:     #666666;
  --ms-metric-bd:     #888888;
  --ms-msg-user:      #515151;
  --ms-msg-ia:        #5a5a5a;
  --ms-msg-ia-bd:     #888888;
}
/* ══ TEMA CLARO — diurno / antes das 18h ═══════════════════════════════════ */
body.tema-claro {
  --ms-fundo:         #E0E0E0;
  --ms-sidebar:       #EEEEEE;
  --ms-chat-bg:       #EEEEEE;
  --ms-chat-header:   #E8E8E8;
  --ms-chat-footer:   #E8E8E8;
  --ms-chat-input:    #E0E0E0;
  --ms-divisor:       #BDBDBD;
  --ms-input:         #EEEEEE;
  --ms-borda:         #9E9E9E;
  --ms-texto:         #212121;
  --ms-texto-sec:     #424242;
  --ms-hover:         #D0D0D0;
  --ms-metric-bg:     #EEEEEE;
  --ms-metric-bd:     #BDBDBD;
  --ms-msg-user:      #D0D0D0;
  --ms-msg-ia:        #F5F5F5;
  --ms-msg-ia-bd:     #BDBDBD;
}

/* ── REMOVE BARRA DO TOPO ───────────────────────────────────────────────── */
[data-testid="stHeader"]  { display: none !important; }
[data-testid="stToolbar"] { background-color: var(--ms-fundo) !important; }
#stDecoration             { display: none !important; }
/* Esconde o overlay de "running" que escurece a tela no auto-refresh */
[data-testid="stStatusWidget"]                  { display: none !important; }
div[class*="StatusWidget"]                      { display: none !important; }
.stApp > header [data-testid="stStatus"]        { display: none !important; }
iframe[title="st_autorefresh"]                  { display: none !important; }
[data-testid="stAppRunningIndicator"]           { display: none !important; }

/* O menu de coluna das tabelas — "Sort ascending", "Pin column", "Hide column".
   E do proprio Streamlit, em ingles, e a versao 1.46 nao traduz nem permite
   trocar o texto. Regra do dono: nada em ingles no Studio.
   O que se perde: ordenar clicando no cabecalho. O que se ganha: nenhuma
   palavra em ingles na tela. Ordenar continua existindo no filtro de cada
   tela, que e em portugues. */
[data-testid="stDataFrameColumnMenuButton"]     { display: none !important; }
div[data-testid="stDataFrameColumnMenu"]        { display: none !important; }
.glideDataEditor button[aria-label*="column"]   { display: none !important; }
div[class*="AppRunningIndicator"]               { display: none !important; }
/* Impede o escurecimento dos containers principais durante o rerun */
.stApp, .main,
[data-testid="stMain"],
[data-testid="stMainBlockContainer"],
[data-testid="stAppViewBlockContainer"],
[data-testid="stAppViewContainer"]              { opacity: 1 !important; }

/* ── ANEXO DO CHAT: um clipe, nada mais ────────────────────────────────────
   O st.file_uploader vem com a caixa de arrastar-e-soltar inteira: título,
   lista de extensões e botão "Browse files". Na largura da barra lateral isso
   ocupa mais espaço do que a conversa.

   Só o que está DENTRO da barra lateral é afetado — os uploads de Imagem,
   Triagem e Vídeo ficam na área principal e continuam com a caixa normal.

   O botão continua sendo o botão de verdade, só que rotulado com o clipe: é
   ele que abre o seletor de arquivos. Trocar por uma área clicável inventada
   arriscaria deixar o anexo sem jeito de ser aberto. */
section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] {
    min-height: 0 !important;
    padding: 2px 4px !important;
    border: none !important;
    background: transparent !important;
    /* row-reverse porque no HTML o texto vem ANTES do botão: invertendo, o
       clipe fica à esquerda e o limite à direita, na mesma linha. Empilhados
       eram duas linhas da barra lateral, que é do chat. */
    flex-direction: row-reverse !important;
    justify-content: flex-end !important;
    align-items: center !important;
    flex-wrap: nowrap !important;
    gap: 8px !important;
}
/* O ícone de nuvem e o título "Drag and drop files here" saem. */
section[data-testid="stSidebar"]
  [data-testid="stFileUploaderDropzoneInstructions"] > div:first-child,
section[data-testid="stSidebar"]
  [data-testid="stFileUploaderDropzoneInstructions"] > div:last-child > *:first-child {
    display: none !important;
}
section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzoneInstructions"] {
    align-items: center !important;
    margin: 0 !important;
    padding: 0 !important;
    flex: 0 1 auto !important;
    min-width: 0 !important;
}
/* Fica só o limite, escrito em português. */
section[data-testid="stSidebar"]
  [data-testid="stFileUploaderDropzoneInstructions"] > div:last-child > *:last-child {
    font-size: 0 !important;
}
section[data-testid="stSidebar"]
  [data-testid="stFileUploaderDropzoneInstructions"] > div:last-child > *:last-child::after {
    content: "Limite 200MB";
    font-size: 11px !important;
    color: var(--ms-texto-sec);
    white-space: nowrap;
}
/* "Browse files" vira o clipe. */
section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] button {
    min-width: 0 !important;
    width: auto !important;
    padding: 2px 8px !important;
    font-size: 0 !important;
    line-height: 1 !important;
    border: 1px solid var(--ms-divisor) !important;
}
section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] button::after {
    content: "📎";
    font-size: 15px !important;
    line-height: 1.4;
}

/* ── "LIMPAR CHAT": a escrita É o botão ────────────────────────────────────
   Pedido do dono, 05/10: "não quero margem, a própria escrita será o botão
   assim como o clip de anexar é hoje".

   Mesmo tratamento que a linha do anexo acima: sem borda, sem fundo, sem
   altura mínima. Fica na mesma fileira do clipe, encostada à direita.

   O SELETOR VEM DA `key` DO CONTAINER, e não da ordem dos elementos. O
   Streamlit 1.46 escreve a chave como classe prefixada com `st-key-`
   (streamlit/elements/layouts.py:92). Com seletor por ordem, o próximo botão
   que alguém puser na barra lateral herdaria esta cara sem aviso — e é
   exatamente assim que uma regra de estilo vira defeito silencioso. */
/* O SELETOR DEIXOU DE EXIGIR A BARRA LATERAL em 23/10, e isto é a Forma 1
   desta base sendo evitada: desde que o chat também é desenhado no centro da
   aba Imagem, um seletor preso a `section[data-testid="stSidebar"]` estilizaria
   o botão num lugar e no outro não — o mesmo "Limpar Chat" com duas caras. A
   `key` do container (`ms_limpar_chat`) já identifica só este botão, em
   qualquer lugar da tela, que era o ponto da nota acima. */
.st-key-ms_limpar_chat [data-testid="stBaseButton-secondary"],
.st-key-ms_limpar_chat button {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    min-height: 0 !important;
    height: auto !important;
    padding: 2px 0 !important;
    font-size: 11px !important;
    font-weight: 400 !important;
    line-height: 1.4 !important;
    color: var(--ms-texto-sec) !important;
    text-align: right !important;
    justify-content: flex-end !important;
    border-bottom: 1px solid transparent !important;
    border-radius: 0 !important;
}
.st-key-ms_limpar_chat button:hover,
.st-key-ms_limpar_chat button:focus-visible {
    color: var(--ms-texto) !important;
    border-bottom-color: var(--ms-texto-sec) !important;
}
/* O FOCO DO TECLADO CONTINUA VISÍVEL. Tirar a borda de um botão e não dar
   nada em troca deixa quem navega por Tab sem saber onde está. */
.st-key-ms_limpar_chat button:focus-visible {
    outline: 1px solid var(--ms-borda) !important;
    outline-offset: 2px !important;
}
/* A COLUNA NÃO ACRESCENTA ALTURA: o botão divide a fileira do anexo, e o
   espaçamento padrão da coluna empurraria o campo de escrita para baixo. */
.st-key-ms_limpar_chat,
.st-key-ms_limpar_chat > div {
    margin: 0 !important;
    padding: 0 !important;
    gap: 0 !important;
}

/* ── CONEXÃO CAÍDA ──────────────────────────────────────────────────────────
   As regras acima escondem o indicador de status do Streamlit e anulam o
   escurecimento da tela. As duas coisas foram feitas de propósito: o "running
   man" piscando a cada rerun distrai. Só que são exatamente os dois avisos que
   o Streamlit tem quando o WebSocket cai — e sem eles a página fica com cara de
   normal enquanto nenhum clique chega ao servidor. Foi o que aconteceu no login:
   o botão ENTRAR não fazia nada e não havia mensagem nenhuma.

   O Streamlit marca o estado da conexão em data-test-connection-state no
   [data-testid="stApp"]: CONNECTED quando está tudo certo, e CONNECTING,
   PINGING_SERVER ou DISCONNECTED_FOREVER quando não está. Então o indicador
   volta a aparecer — e só nesses casos. Em CSS puro: components.html() está
   proibido aqui (criava iframe com canal próprio e derrubava a sessão das
   colaboradoras), e <script> em markdown é removido pelo sanitizador. */
[data-testid="stApp"]:not([data-test-connection-state="CONNECTED"])
  [data-testid="stStatusWidget"],
[data-testid="stApp"]:not([data-test-connection-state="CONNECTED"])
  div[class*="StatusWidget"] {
    display: flex !important;
    position: fixed !important; top: 8px; right: 8px; z-index: 2147483000;
}

/* Faixa no topo, para não depender de o usuário reparar num ícone pequeno. */
[data-testid="stApp"][data-test-connection-state="DISCONNECTED_FOREVER"]::before,
[data-testid="stApp"][data-test-connection-state="PINGING_SERVER"]::before,
[data-testid="stApp"][data-test-connection-state="CONNECTING"]::before {
    position: fixed; top: 0; left: 0; right: 0; z-index: 2147483001;
    padding: 7px 12px; text-align: center;
    font-size: 13px; font-weight: 700; letter-spacing: .3px;
    font-family: inherit;
}
[data-testid="stApp"][data-test-connection-state="CONNECTING"]::before,
[data-testid="stApp"][data-test-connection-state="PINGING_SERVER"]::before {
    content: "🔌 Reconectando ao servidor… os cliques não estão sendo enviados.";
    background: #EDA100; color: #111;
}
[data-testid="stApp"][data-test-connection-state="DISCONNECTED_FOREVER"]::before {
    content: "⛔ Conexão perdida — aperte F5 para recarregar. Nada nesta tela está sendo salvo.";
    background: #E34948; color: #fff;
}
/* Aqui o escurecimento AJUDA: mostra que a tela virou foto. */
[data-testid="stApp"][data-test-connection-state="DISCONNECTED_FOREVER"]
  [data-testid="stAppViewContainer"] {
    opacity: .45 !important; pointer-events: none !important;
}

/* ── FUNDO GERAL ────────────────────────────────────────────────────────── */
.stApp { background-color: var(--ms-fundo) !important; color: var(--ms-texto) !important; }
.main, [data-testid="stMain"] { background-color: var(--ms-fundo) !important; }
.main .block-container,
[data-testid="stMainBlockContainer"] {
    background-color: var(--ms-fundo) !important;
    color: var(--ms-texto) !important;
    padding-top: 16px !important;
}
h1, h2, h3, h4, h5, h6 { color: var(--ms-texto) !important; }
p, span, label, div     { color: var(--ms-texto) !important; }

/* ── Escala global 90% — equivalente ao zoom do navegador em 90% ─────────── */
html { zoom: 0.9; }

/* ── SIDEBAR ESQUERDO ───────────────────────────────────────────────────── */
[data-testid="stSidebar"] {
    background-color: var(--ms-sidebar) !important;
    border-right: 1px solid var(--ms-divisor) !important;
}
[data-testid="stSidebar"] * { color: var(--ms-texto) !important; }

/* Layout do sidebar — chat preenche o espaço restante */
section[data-testid="stSidebar"] > div:first-child {
    padding-top: 0 !important;
    height: 100% !important;
    overflow-y: hidden !important;
    display: flex !important;
    flex-direction: column !important;
}
[data-testid="stSidebarContent"] {
    padding-top: 0 !important;
    flex: 1 !important;
    min-height: 0 !important;
    overflow: hidden !important;
    display: flex !important;
    flex-direction: column !important;
}
/* stSidebarHeader — zera completamente (não usamos o header nativo do Streamlit) */
[data-testid="stSidebarHeader"] {
    flex: 0 0 auto !important;
    padding: 0 !important;
    margin: 0 !important;
    min-height: 0 !important;
    height: 0 !important;
    overflow: hidden !important;
}
[data-testid="stLogoSpacer"],
[data-testid="stSidebarCollapseButton"] { display: none !important; }
/* stSidebarUserContent — cresce para preencher tudo + remove padding-bottom do Streamlit */
[data-testid="stSidebarUserContent"] {
    flex: 1 !important;
    display: flex !important;
    flex-direction: column !important;
    min-height: 0 !important;
    overflow: hidden !important;
    padding: 0 !important;
}
[data-testid="stSidebarUserContent"] > div {
    flex: 1 !important;
    display: flex !important;
    flex-direction: column !important;
    min-height: 0 !important;
}
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] {
    flex: 1 !important;
    display: flex !important;
    flex-direction: column !important;
    min-height: 0 !important;
    gap: 0 !important;
}
/* O último stVerticalBlockBorderWrapper (container do chat) cresce para preencher */
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlockBorderWrapper"]:last-of-type {
    flex: 1 !important;
    min-height: 0 !important;
    display: flex !important;
    flex-direction: column !important;
}
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlockBorderWrapper"]:last-of-type > div {
    flex: 1 !important;
    min-height: 0 !important;
    display: flex !important;
    flex-direction: column !important;
}
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlockBorderWrapper"]:last-of-type [data-testid="stVerticalBlock"] {
    flex: 1 !important;
    min-height: 0 !important;
}

/* ── Sidebar: largura fixa 360px (sem JS) — SÓ NO COMPUTADOR ───────────────
   No celular esta regra deixava uma faixa da barra por cima do conteúdo: o
   Streamlit recolhe a barra pela largura DELE, e 360px fixos sobravam (dono,
   21/10, com print). A largura do computador mora no @media (min-width:769px). */
[data-testid="stSidebarResizeHandle"] { display: none !important; }

/* ── Anti-dim: impede Streamlit de escurecer a tela durante re-runs ─────── */
/* Cobertura total: containers, filhos e atributo data-stale (Streamlit 1.45+) */
.stApp, [data-testid="stAppViewContainer"],
[data-testid="stMain"], .main,
[data-testid="stMainBlockContainer"],
.main .block-container,
[data-stale], [data-stale="true"],
[data-stale] *, [data-stale="true"] * { opacity: 1 !important; }

/* Impede pointer-events:none em inputs durante re-runs — elimina o "trava escrita" */
[data-testid="stMain"] input,
[data-testid="stMain"] textarea,
[data-testid="stMain"] select,
[data-testid="stSidebar"] input,
[data-testid="stSidebar"] textarea { pointer-events: auto !important; }

/* Remove backdrop do spinner sem esconder o texto de status */
[data-testid="stSpinner"] > div:first-child {
    background: transparent !important;
    backdrop-filter: none !important;
    -webkit-backdrop-filter: none !important;
}

/* Caixa visual do chat — estilizada via JS (id ms-chat-box-dynamic) */
#ms-chat-topo { display: none !important; }

/* ── INPUTS ─────────────────────────────────────────────────────────────── */
.stTextInput input, .stNumberInput input {
    background-color: var(--ms-input) !important;
    border: 1px solid var(--ms-borda) !important;
    color: var(--ms-texto) !important;
    border-radius: 5px !important;
    font-size: 14px !important;
    padding: 6px 10px !important;
    height: 36px !important;
    min-height: unset !important;
}
.stTextInput input::placeholder,
.stNumberInput input::placeholder { color: var(--ms-texto-sec) !important; font-size: 13px !important; }
.stTextInput input:focus,
.stNumberInput input:focus { border-color: var(--ms-texto) !important; box-shadow: none !important; }

/* Labels */
.stTextInput label, .stNumberInput label, .stSelectbox label,
[data-testid="stWidgetLabel"] p {
    color: var(--ms-texto-sec) !important;
    font-size: 13px !important;
    margin-bottom: 3px !important;
}

/* TextArea */
textarea, .stTextArea textarea {
    background-color: var(--ms-input) !important;
    border: 1px solid var(--ms-borda) !important;
    color: var(--ms-texto) !important;
    border-radius: 5px !important;
    font-size: 14px !important;
    padding: 8px 10px !important;
}
textarea:focus, .stTextArea textarea:focus {
    border-color: var(--ms-texto) !important;
    box-shadow: none !important;
    outline: none !important;
}
textarea::placeholder, .stTextArea textarea::placeholder {
    color: var(--ms-texto-sec) !important;
    font-size: 13px !important;
}
.stTextArea label {
    color: var(--ms-texto-sec) !important;
    font-size: 13px !important;
    margin-bottom: 3px !important;
}

/* Select */
.stSelectbox > div > div {
    background-color: var(--ms-input) !important;
    border: 1px solid var(--ms-borda) !important;
    color: var(--ms-texto) !important;
    font-size: 14px !important;
    min-height: 36px !important;
}
.stSelectbox [data-baseweb="select"] > div {
    padding-top: 4px !important; padding-bottom: 4px !important; min-height: 36px !important;
}
/* Botões +/- */
.stNumberInput [data-testid="stNumberInputStepUp"],
.stNumberInput [data-testid="stNumberInputStepDown"] {
    height: 36px !important; width: 30px !important; font-size: 15px !important;
    background-color: var(--ms-input) !important;
    color: var(--ms-texto) !important;
    border-color: var(--ms-borda) !important;
}
/* Espaçamento */
.stTextInput, .stNumberInput, .stSelectbox { margin-bottom: 4px !important; }
.element-container { margin-bottom: 6px !important; }

/* ── TABELAS ────────────────────────────────────────────────────────────── */
table { color: var(--ms-texto) !important; border-collapse: collapse !important;
        width: 100% !important; border: none !important; background: transparent !important; }
th    { background-color: transparent !important; color: var(--ms-texto-sec) !important;
        font-size: 10px !important; font-weight: 600 !important; letter-spacing: 0.07em !important;
        text-transform: uppercase !important; border: none !important;
        border-bottom: 1px solid var(--ms-divisor) !important; padding: 4px 6px !important; text-align: left; }
td    { background-color: transparent !important; border: none !important;
        border-bottom: 1px solid var(--ms-divisor) !important; padding: 4px 6px !important;
        color: var(--ms-texto) !important; font-size: 12px !important; }
tr:last-child td { border-bottom: none !important; }
/* Destaque sutil nas últimas 3 linhas: Lucro, Margem e UC */
tr:nth-last-child(-n+3) td { background-color: rgba(255,255,255,0.07) !important; }
tr:nth-last-child(-n+3):last-child td { border-bottom: none !important; }
tr:hover td { background-color: var(--ms-hover) !important; }

/* ── FICHA DE EXECUÇÃO (linha do tempo do dia) ──────────────────────────── */
/* Mora aqui, e não junto do gráfico, porque este bloco de estilo é o único
   caminho que comprovadamente chega ao navegador: <style> dentro do <svg> é
   perdido no caminho — st.markdown com HTML não sanitiza, mas reconstrói a
   árvore elemento a elemento pelo React, e o que não é HTML/SVG comum se
   perde. A ficha nasce com display:none inline, então se ESTA regra faltar
   ela continua escondida em vez de aparecer sobre o gráfico. */
.ltd-f { display: none; }
.ltd-hit:hover + .ltd-f { display: block !important; }

/* ── MÉTRICAS ───────────────────────────────────────────────────────────── */
[data-testid="stMetric"] {
    background-color: var(--ms-metric-bg) !important;
    border-radius: 8px !important; padding: 12px 16px !important;
    border: 1px solid var(--ms-metric-bd) !important;
}
[data-testid="stMetricLabel"] p { color: var(--ms-texto-sec) !important; font-size: 12px !important; }
[data-testid="stMetricValue"]   { color: var(--ms-texto) !important; }

/* ── TABS ───────────────────────────────────────────────────────────────── */
.stTabs [data-baseweb="tab-list"] {
    background-color: transparent !important;
    border-bottom: 1px solid var(--ms-divisor) !important; gap: 12px !important;
}
.stTabs [data-baseweb="tab"] {
    color: var(--ms-texto-sec) !important; background: transparent !important; font-size: 14px !important;
    padding-left: 10px !important; padding-right: 10px !important;
}
.stTabs [aria-selected="true"] {
    color: var(--ms-texto) !important; border-bottom-color: var(--ms-texto) !important;
}

/* ── BOTÕES ─────────────────────────────────────────────────────────────── */
.stButton > button[kind="primary"] {
    background-color: var(--ms-metric-bg) !important; color: var(--ms-texto) !important;
    border: 1px solid var(--ms-metric-bd) !important; border-radius: 6px !important;
    font-weight: 600 !important; letter-spacing: 0.4px !important; transition: all 0.15s ease !important;
}
.stButton > button[kind="primary"]:hover {
    background-color: var(--ms-hover) !important; border-color: var(--ms-texto-sec) !important;
}
.stButton > button:not([kind="primary"]) {
    background-color: transparent !important; color: var(--ms-texto-sec) !important;
    border: 1px solid var(--ms-metric-bd) !important; border-radius: 6px !important;
}
.stButton > button:not([kind="primary"]):hover {
    color: var(--ms-texto) !important; border-color: var(--ms-texto-sec) !important;
}

/* ── CAPTION / ALERTAS / DIVISORES ─────────────────────────────────────── */
.stCaption, [data-testid="stCaptionContainer"] p { color: var(--ms-texto-sec) !important; }
[data-testid="stAlert"] { background-color: var(--ms-metric-bg) !important; border-color: var(--ms-metric-bd) !important; }
hr { border-color: var(--ms-divisor) !important; margin: 16px 0 !important; }

/* ── LOGOS POR TEMA ─────────────────────────────────────────────────────── */
/* Padrão (escuro): mostra logo branca */
#ms-logo-preto { display: none !important; }
#ms-logo-branco { display: block !important; }
/* Tema claro: mostra logo preta */
body.tema-claro #ms-logo-preto { display: block !important; }
body.tema-claro #ms-logo-branco { display: none !important; }

/* ── TEMA CLARO: bordas dos campos removidas ────────────────────────────── */
body.tema-claro .stTextInput input,
body.tema-claro .stNumberInput input {
    border: none !important;
    box-shadow: none !important;
}
body.tema-claro .stSelectbox > div > div {
    border: none !important;
    box-shadow: none !important;
}
body.tema-claro .stNumberInput [data-testid="stNumberInputStepUp"],
body.tema-claro .stNumberInput [data-testid="stNumberInputStepDown"] {
    border: none !important;
}
body.tema-claro textarea,
body.tema-claro .stTextArea textarea {
    border: none !important;
    box-shadow: none !important;
}

/* ── TEMA CLARO: todas as escritas pretas ───────────────────────────────── */
body.tema-claro [data-baseweb] * { color: var(--ms-texto) !important; }
body.tema-claro .stSelectbox * { color: var(--ms-texto) !important; }
body.tema-claro .stNumberInput * { color: var(--ms-texto) !important; }
body.tema-claro .stTextInput * { color: var(--ms-texto) !important; }
body.tema-claro [role="option"] * { color: var(--ms-texto) !important; }
body.tema-claro [data-testid="stWidgetLabel"] * { color: var(--ms-texto-sec) !important; }
body.tema-claro .stTextInput label *,
body.tema-claro .stNumberInput label *,
body.tema-claro .stSelectbox label * { color: var(--ms-texto-sec) !important; }

/* ── SELECTBOX: texto do valor selecionado e dropdown ───────────────────── */
.stSelectbox [data-baseweb="select"] span,
.stSelectbox [data-baseweb="select"] div {
    color: var(--ms-texto) !important;
}
/* Dropdown popover — tema claro */
body.tema-claro [data-baseweb="popover"] [data-baseweb="menu"],
body.tema-claro [data-baseweb="list"],
body.tema-claro ul[role="listbox"] {
    background-color: var(--ms-input) !important;
}
body.tema-claro [role="option"] {
    background-color: var(--ms-input) !important;
    color: var(--ms-texto) !important;
}
body.tema-claro [role="option"]:hover,
body.tema-claro [aria-selected="true"][role="option"] {
    background-color: var(--ms-hover) !important;
    color: var(--ms-texto) !important;
}

/* ── FILE UPLOADER — TEMA CLARO ─────────────────────────────────────────── */
body.tema-claro [data-testid="stFileUploaderDropzone"] {
    background-color: var(--ms-input) !important;
    border-color: var(--ms-borda) !important;
}
body.tema-claro [data-testid="stFileUploaderDropzoneInstructions"] span,
body.tema-claro [data-testid="stFileUploaderDropzoneInstructions"] small,
body.tema-claro [data-testid="stFileUploaderDropzone"] button {
    color: var(--ms-texto) !important;
}

/* ── CHAT SIDEBAR — AVATAR E BALÃO ─────────────────────────────────────── */
/* Remove avatar laranja do assistente (seletor amplo) */
[data-testid="stSidebar"] [data-testid^="chatAvatarIcon"] {
    display: none !important;
}
[data-testid="stSidebar"] [data-testid="stChatMessage"] > div:first-child {
    display: none !important;
}
/* Balão cinza para mensagens da IA — seletor de irmão (sem :has) */
[data-testid="stSidebar"] [data-testid="chatAvatarIcon-assistant"] ~ [data-testid="stChatMessageContent"],
[data-testid="stSidebar"] [data-testid="stChatMessage"][data-message-author-role="assistant"] [data-testid="stChatMessageContent"] {
    background-color: var(--ms-msg-ia) !important;
    border-radius: 10px !important;
    padding: 8px 12px !important;
    border: 1px solid var(--ms-msg-ia-bd) !important;
    margin-left: 0 !important;
}
/* Remove hint "Press ⌘+Enter to submit form" do Streamlit */
[data-testid="stSidebar"] [data-testid="InputInstructions"],
[data-testid="stSidebar"] [data-testid="stForm"] small,
[data-testid="stSidebar"] [data-testid="stForm"] [data-testid="stFormSubmitButton"] ~ div small {
    display: none !important;
}

/* Botão de enviar fora da tela (não display:none — precisa ser clicável pelo JS) */
[data-testid="stSidebar"] [data-testid="stForm"] .stFormSubmitButton {
    height: 0 !important;
    overflow: hidden !important;
    margin: 0 !important;
    padding: 0 !important;
}
[data-testid="stSidebar"] [data-testid="stForm"] .stFormSubmitButton button {
    position: fixed !important;
    left: -9999px !important;
    opacity: 0 !important;
    pointer-events: none !important;
}
/* Textarea do chat: auto-expande como o Claude */
[data-testid="stSidebar"] [data-testid="stForm"] textarea {
    min-height: 40px !important;
    max-height: 150px !important;
    field-sizing: content !important;
    resize: none !important;
    overflow-y: auto !important;
}
/* Sem file uploader no chat sidebar — CSS removido */

/* Remove o oval preto do chat_input — sobrescreve background escuro padrão do Streamlit */
[data-testid="stSidebar"] [data-testid="stChatInput"] > div:first-child {
    background-color: var(--ms-input) !important;
    border: 1px solid var(--ms-borda) !important;
}
/* Garante que o textarea interno também use o mesmo background */
[data-testid="stSidebar"] [data-testid="stChatInput"] [data-baseweb="textarea"],
[data-testid="stSidebar"] [data-testid="stChatInput"] [data-baseweb="base-input"],
[data-testid="stSidebar"] [data-testid="stChatInputTextArea"] {
    background-color: var(--ms-input) !important;
}
/* Mantém compatibilidade: avatar do usuário oculto (caso exista em outras versões) */
[data-testid="stSidebar"] [data-testid="chatAvatarIcon-user"] {
    display: none !important;
}

/* ── BOTÃO TOGGLE DE TEMA ───────────────────────────────────────────────── */
#ms-tema-toggle {
  position: fixed !important; top: 14px !important; right: 16px !important;
  z-index: 999997 !important;
  background: var(--ms-sidebar) !important;
  border: 1.5px solid var(--ms-borda) !important;
  border-radius: 50% !important; width: 46px !important; height: 46px !important;
  font-size: 18px !important; cursor: pointer !important;
  display: flex !important; align-items: center !important; justify-content: center !important;
  box-shadow: 0 3px 12px rgba(0,0,0,0.35) !important;
  transition: opacity 0.15s !important; line-height: 1 !important; padding: 0 !important;
}
#ms-tema-toggle:hover { opacity: 0.75 !important; }

/* ── SELOS DE RESULTADO (tema-aware) ─────────────────────────────────────── */
.ms-selo { border-radius: 6px; padding: 8px 12px; margin-bottom: 8px;
           border-left-width: 4px; border-left-style: solid; }
.ms-selo-viavel    { background: #0d2b1a; border-left-color: #34d399; }
.ms-selo-ressalvas { background: #2b1f06; border-left-color: #fbbf24; }
.ms-selo-inviavel  { background: #2b0d0d; border-left-color: #f87171; }
body.tema-claro .ms-selo-viavel    { background: #d1fae5 !important; }
body.tema-claro .ms-selo-ressalvas { background: #fef3c7 !important; }
body.tema-claro .ms-selo-inviavel  { background: #fee2e2 !important; }
.ms-selo-titulo { font-size: 14px; font-weight: 700; letter-spacing: 0.05em;
                  text-transform: uppercase; display: block; }
.ms-selo-viavel .ms-selo-titulo    { color: #34d399 !important; }
.ms-selo-ressalvas .ms-selo-titulo { color: #fbbf24 !important; }
.ms-selo-inviavel .ms-selo-titulo  { color: #f87171 !important; }
body.tema-claro .ms-selo-viavel .ms-selo-titulo    { color: #065f46 !important; }
body.tema-claro .ms-selo-ressalvas .ms-selo-titulo { color: #92400e !important; }
body.tema-claro .ms-selo-inviavel .ms-selo-titulo  { color: #b91c1c !important; }
.ms-selo-sub { font-size: 13px; display: block; margin-top: 2px; color: #aaa !important; }
body.tema-claro .ms-selo-sub { color: #555 !important; }

/* ── CARDS UC (tema-aware) ────────────────────────────────────────────────── */
.ms-card-uc { border-radius: 8px; padding: 14px 18px; margin-bottom: 10px;
              border-left-width: 4px; border-left-style: solid; }
.ms-card-08 { background: #2b0d0d; border-left-color: #f87171; }
.ms-card-10 { background: #2b1f06; border-left-color: #fbbf24; }
.ms-card-15 { background: #0d2b1a; border-left-color: #34d399; }
body.tema-claro .ms-card-08 { background: #fee2e2 !important; }
body.tema-claro .ms-card-10 { background: #fef3c7 !important; }
body.tema-claro .ms-card-15 { background: #d1fae5 !important; }
.ms-card-uc-label { font-size: 12px; font-weight: 700; letter-spacing: 0.07em;
                    text-transform: uppercase; margin-bottom: 10px; display: block; }
.ms-card-08 .ms-card-uc-label { color: #f87171 !important; }
.ms-card-10 .ms-card-uc-label { color: #fbbf24 !important; }
.ms-card-15 .ms-card-uc-label { color: #34d399 !important; }
body.tema-claro .ms-card-08 .ms-card-uc-label { color: #b91c1c !important; }
body.tema-claro .ms-card-10 .ms-card-uc-label { color: #92400e !important; }
body.tema-claro .ms-card-15 .ms-card-uc-label { color: #065f46 !important; }
.ms-card-plat-prices { display: flex; gap: 40px; flex-wrap: wrap; }
.ms-card-plat-name  { font-size: 11px; color: var(--ms-texto-sec) !important; margin-bottom: 2px; }
.ms-card-plat-price { font-size: 22px; font-weight: 700; color: #fff !important; }
body.tema-claro .ms-card-plat-price { color: #111 !important; }

/* ── TEXTO DE RESUMO ABAIXO DO SELO ──────────────────────────────────────── */
.ms-resumo { font-size: 13px !important; line-height: 1.4 !important;
             margin: 4px 0 8px 0 !important; color: var(--ms-texto) !important; }

/* ── TÍTULOS DE SEÇÃO DO RESULTADO ──────────────────────────────────────── */
.ms-section-title { font-size: 14px !important; font-weight: 600 !important;
                    margin: 6px 0 3px 0 !important; padding: 0 !important;
                    color: var(--ms-texto) !important; display: block; }

/* ── CABEÇALHOS DE PLATAFORMA ────────────────────────────────────────────── */
.ms-plat-header {
  font-size: 16px; font-weight: 600; letter-spacing: 0.02em;
  padding-bottom: 4px; margin-bottom: 10px;
  border-bottom-width: 2px; border-bottom-style: solid;
  display: block;
}
.ms-plat-ml { color: var(--ms-texto) !important; border-bottom-color: #ffe600 !important; }
.ms-plat-sp { color: #ee4d2d !important;          border-bottom-color: #ee4d2d !important; }
.ms-plat-sh { color: #fe4a7b !important;          border-bottom-color: #fe4a7b !important; }
.ms-plat-tk { color: #25f4ee !important;          border-bottom-color: #25f4ee !important; }

/* ── CONTADOR DE CARACTERES DO TÍTULO ───────────────────────────────────── */
.ms-char-ok   { color: #16a34a !important; font-size: 13px; }
.ms-char-over { color: #dc2626 !important; font-size: 13px; }

/* ── TAG BLOQUEADA (imagem) ─────────────────────────────────────────────── */
.ms-bloqueada { color: #e74c3c !important; font-weight: 700; }

/* ── CÓDIGO DA DESCRIÇÃO ─────────────────────────────────────────────────── */
.ms-desc-code-titulo { color: #E8EEF5 !important; font-size: 13px; font-weight: 600; letter-spacing: 1px; }
.ms-desc-code-sub    { color: #9BB5D9 !important; font-size: 12px; }

/* ══ SIDEBAR — somente desktop (>=769px) ════════════════════════════════════ */
@media screen and (min-width: 769px) {
  section[data-testid="stSidebar"],
  section[data-testid="stSidebar"] > div,
  section[data-testid="stSidebar"] > div:first-child {
      min-width: 360px !important;
      max-width: 360px !important;
      width: 360px !important;
  }
}

/* ══ RESPONSIVO — MOBILE (max 768px) ═══════════════════════════════════════ */
@media screen and (max-width: 768px) {

  /* ── BARRA LATERAL NO CELULAR (dono, 21/10): recolhida some INTEIRA, aberta
     ocupa quase a tela, e os botões de abrir e fechar aparecem — o cabeçalho
     do Streamlit, escondido no computador, é onde mora o de abrir. ── */
  section[data-testid="stSidebar"][aria-expanded="false"] {
    transform: translateX(-110%) !important;
    visibility: hidden !important;
  }
  section[data-testid="stSidebar"][aria-expanded="true"],
  section[data-testid="stSidebar"][aria-expanded="true"] > div {
    width: 86vw !important; min-width: 86vw !important; max-width: 86vw !important;
  }
  header[data-testid="stHeader"] {
    display: block !important;
    background: transparent !important;
    height: 2.6rem !important;
  }
  [data-testid="stSidebarCollapseButton"] { display: flex !important; }
  [data-testid="stToolbar"] { display: none !important; }
  [data-testid="stSidebarHeader"] {
    height: auto !important; min-height: 2.6rem !important; overflow: visible !important;
  }

  /* ── GRADES DOS PAINÉIS EMPILHAM: duas colunas lado a lado não cabem ── */
  .ms-painel {
    grid-template-columns: 1fr !important;
    grid-template-areas: 'fat' 'ind' 'gas' 'dev' !important;
  }
  [style*="grid-template-columns:repeat(4,1fr)"],
  [style*="grid-template-columns:repeat(3,1fr)"] {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
  }

  /* ── COLUNAS: empilham verticalmente — selector correto (stColumn) ── */
  [data-testid="stHorizontalBlock"] {
    flex-direction: column !important;
    gap: 0 !important;
  }
  [data-testid="stColumn"] {
    width: 100% !important;
    min-width: 100% !important;
    max-width: 100% !important;
    flex: none !important;
    padding-left: 0 !important;
    padding-right: 0 !important;
  }

  /* Padding reduzido no conteúdo principal */
  .main .block-container,
  [data-testid="stMainBlockContainer"] {
    padding-left: 12px !important;
    padding-right: 12px !important;
    padding-top: 8px !important;
    max-width: 100% !important;
  }

  /* Abas: rolagem horizontal sem quebrar */
  .stTabs [data-baseweb="tab-list"] {
    overflow-x: auto !important;
    flex-wrap: nowrap !important;
    -webkit-overflow-scrolling: touch !important;
    scrollbar-width: none !important;
  }
  .stTabs [data-baseweb="tab-list"]::-webkit-scrollbar { display: none !important; }
  .stTabs [data-baseweb="tab"] {
    font-size: 12px !important;
    white-space: nowrap !important;
    padding: 8px 10px !important;
    min-width: fit-content !important;
  }

  /* Títulos menores */
  h1, h2 { font-size: 20px !important; }
  h3      { font-size: 17px !important; }
  h4, h5  { font-size: 15px !important; }

  /* Métricas compactas */
  [data-testid="stMetric"] { padding: 8px 10px !important; }
  [data-testid="stMetricValue"] { font-size: 20px !important; }
  [data-testid="stMetricLabel"] p { font-size: 12px !important; }

  /* Tabelas markdown: scroll horizontal em vez de transbordar */
  [data-testid="stMarkdownContainer"] table {
    display: block !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch !important;
    max-width: 100% !important;
    white-space: nowrap !important;
  }
  /* Cabeçalhos de tabela: legíveis no celular */
  th { font-size: 12px !important; }
  td { font-size: 13px !important; }

  /* Inputs: fonte mínima 16px evita zoom automático no iOS */
  .stTextInput input,
  .stNumberInput input,
  .stSelectbox input,
  textarea {
    font-size: 16px !important;
  }
  /* Placeholder também em 16px para consistência e evitar zoom no iOS */
  .stTextInput input::placeholder,
  .stNumberInput input::placeholder,
  textarea::placeholder {
    font-size: 16px !important;
  }

  /* Botão principal */
  .stButton > button { font-size: 14px !important; padding: 10px !important; }

  /* Logo no sidebar: sem margem negativa no mobile */
  [data-testid="stSidebar"] img { margin-top: 4px !important; }

  /* Cards UC: gap menor em telas pequenas */
  .ms-card-plat-prices { gap: 20px !important; }
  .ms-card-plat-name   { font-size: 12px !important; }
  .ms-card-plat-price  { font-size: 18px !important; }

  /* Toggle de tema: escondido no mobile (hambúrguer do Streamlit ocupa o espaço) */
  #ms-tema-toggle {
    top: 8px !important;
    right: 60px !important;
    width: 34px !important;
    height: 34px !important;
    font-size: 14px !important;
  }
}
</style>
""", unsafe_allow_html=True)

# ── MODO TV: acesso sem login via token seguro ────────────────────────────────
_tv_token_cfg = ""
try:
    _tv_token_cfg = str(st.secrets.get("tv", {}).get("token", ""))
except Exception:
    pass

if _tv_token_cfg and st.query_params.get("tv", "") == _tv_token_cfg:
    # Oculta todo o chrome do Streamlit — só o conteúdo do Placar aparece
    st.markdown("""
    <style>
    header[data-testid="stHeader"]        { display: none !important; }
    [data-testid="stSidebar"]             { display: none !important; }
    [data-testid="stToolbar"]             { display: none !important; }
    footer                                { display: none !important; }
    #stDecoration                         { display: none !important; }
    .stDeployButton                       { display: none !important; }
    #MainMenu                             { display: none !important; }
    [data-testid="stStatusWidget"]        { display: none !important; }
    [data-testid="stAppRunningIndicator"] { display: none !important; }
    div[class*="StatusWidget"]            { display: none !important; }
    div[class*="AppRunningIndicator"]     { display: none !important; }
    iframe[title="st_autorefresh"]        { display: none !important; }
    iframe[title="tv_autorefresh"]        { display: none !important; }

    /* Garante que o rerun não escureça a tela */
    .stApp, .main,
    [data-testid="stMain"],
    [data-testid="stMainBlockContainer"]  { opacity: 1 !important; }

    /* Container principal: sem padding, fundo escuro */
    .stApp, [data-testid="stAppViewContainer"],
    [data-testid="stMain"], .main,
    [data-testid="stMainBlockContainer"],
    .main .block-container {
        padding: 0 !important;
        margin: 0 !important;
        max-width: 100% !important;
        background-color: #1a1a1a !important;
    }

    /* ── ESCALA PARA CABER NA TV ── */
    /* Aplica zoom de 78% no conteúdo — tudo cabe sem scroll */
    [data-testid="stMainBlockContainer"] {
        zoom: 0.78 !important;
        padding: 4px 10px !important;
    }
    </style>
    """, unsafe_allow_html=True)
    placar.pagina_placar("martinsousa")
    st.stop()

# ── Volta da autorizacao do Bling ────────────────────────────────────────────
# Antes do login, de proposito. O `code` que o Bling manda vive UM MINUTO, e
# mandar a pessoa se logar primeiro gastaria esse minuto na tela de senha — o
# code morreria e a autorizacao teria de ser refeita, sem ninguem entender por
# que. Quem protege esta porta e o `state`: ele foi sorteado por este Studio,
# gravado na planilha antes da ida, e e conferido aqui na volta. Sem par, nao
# se troca nada.
#
# No caminho normal — qualquer pagina que nao seja o callback — isto e uma
# leitura de dicionario e mais nada.
try:
    import bling_api as _bling_cb
    _conta_bling, _erro_bling = _bling_cb.processar_callback(st.query_params)
    if _conta_bling:
        st.success(f"Bling: conta **{_conta_bling.upper()}** autorizada. "
                   "O token passa a se renovar sozinho.")
        st.query_params.clear()
    elif _erro_bling:
        st.error(f"Bling: {_erro_bling}")
        st.query_params.clear()
except Exception:
    pass  # o Bling nunca pode impedir o Studio de abrir

# ── Volta da autorizacao do Mercado Livre ────────────────────────────────────
# Mesma razao do Bling: antes do login, porque o `code` vence em minutos, e o
# `state` gravado na planilha e quem protege a porta. A URI cadastrada no ML e
# a raiz do Studio; `ml_api.eh_callback` reconhece o retorno pelo `state`.
try:
    import ml_api as _ml_cb
    _conta_ml, _apelido_ml, _erro_ml = _ml_cb.processar_callback(st.query_params)
    if _conta_ml:
        st.success(f"Mercado Livre: **{_conta_ml.upper()}** ligada à conta "
                   f"**{_apelido_ml or 'sem apelido'}**. Confira se é a conta certa. "
                   "O token passa a se renovar sozinho.")
        st.query_params.clear()
    elif _erro_ml:
        st.error(f"Mercado Livre: {_erro_ml}")
        st.query_params.clear()
except Exception:
    pass  # o Mercado Livre nunca pode impedir o Studio de abrir

# ── Volta da autorizacao da Shopee (12/11) ───────────────────────────────────
# A Shopee volta na raiz com `?code=…&shop_id=…`; o `shop_id` e o que separa
# esta volta da do ML. O `code` vence em 10 minutos e vale uma vez.
try:
    import shopee_api as _shp_cb
    _loja_shp, _sid_shp, _erro_shp = _shp_cb.processar_callback(st.query_params)
    if _loja_shp:
        st.success(f"Shopee: **{_shp_cb.NOME_DA_LOJA[_loja_shp]}** ligada a loja "
                   f"**{_sid_shp}**. Confira se e a loja certa. O token passa a se "
                   "renovar sozinho.")
        st.query_params.clear()
    elif _erro_shp:
        st.error(f"Shopee: {_erro_shp}")
        st.query_params.clear()
except Exception:
    pass  # a Shopee nunca pode impedir o Studio de abrir

usuario_logado = auth.verificar_login()

# Comeca a contar esta passada. Toda ida a rede — Trello, planilha, RHiD — se
# registra sozinha; no fim da tela o painel mostra onde os segundos foram.
cronometro.zerar()
# O MEDIDOR (25/12): onde a pessoa está no começo da passada. No fim, a tela
# lenta e a troca de modo sem clique vão para uma fila em memória — nada de
# rede aqui (medidor_tela.py).
try:
    import medidor_tela as _med
    _med.inicio(st.session_state, st.query_params)
except Exception:
    pass

# ── NOTA: components.html() foi REMOVIDO por causar "SessionInfo before
# initialized" para colaboradoras (Myrella, etc.) em todas as abas.
# O components.html() criava iframes com canal WebSocket próprio que
# colidia com a sessão Streamlit durante reruns.
# Toda a funcionalidade foi migrada para CSS puro (sem iframes, sem race condition):
#   · Largura do sidebar: CSS section[data-testid="stSidebar"]
#   · Anti-dim de re-runs: CSS opacity: 1 !important
#   · Tema: sempre escuro via CSS "body, body.tema-escuro { ... }"
# ─────────────────────────────────────────────────────────────────────────────

# UC minimo pra aprovar produto -- definido pelo Léo em 14/07/2026,
# provisorio ate ele analisar as UCs reais da operacao.
UC_MINIMO = 0.8

# ── CÁLCULO MERCADO LIVRE ──────────────────────────────────────────────────────

def calcular_peso_taxado(peso_kg, d1, d2, d3):
    """Peso taxado = maior entre peso fisico e peso cubado (altura x largura
    x profundidade / 6000), conforme politica oficial do Mercado Livre.
    IMPORTANTE: peso e dimensoes devem ser do produto JA EMBALADO."""
    peso_cubado = (d1 * d2 * d3) / 6000
    return max(peso_kg, peso_cubado)

def calcular_frete_ml(preco, peso_kg):
    """Tabela oficial do Mercado Livre pos-reforma de marco/2026
    (MercadoLider / reputacao verde / sem reputacao)."""
    if preco < 19:
        valor_tabela = ML_FRETE_TABELA[-1][1][0]
        for peso_lim, vals in ML_FRETE_TABELA:
            if peso_kg <= peso_lim:
                valor_tabela = vals[0]
                break
        return min(valor_tabela, preco * 0.5)
    idx = len(ML_FAIXAS_PRECO) - 1
    for i, lim in enumerate(ML_FAIXAS_PRECO):
        if preco <= lim:
            idx = i
            break
    for peso_lim, vals in ML_FRETE_TABELA:
        if peso_kg <= peso_lim:
            return vals[idx]
    return ML_FRETE_TABELA[-1][1][idx]

def calcular_comissao_ml(preco, categoria, modalidade="Premium"):
    taxas = ML_COMISSAO_POR_CATEGORIA.get(categoria, ML_COMISSAO_POR_CATEGORIA['Outros'])
    return preco * taxas[1 if modalidade == "Premium" else 0]

def calcular_resultado(preco, custo, peso_kg, categoria, modalidade, nf_pct, co_taxa, lpv):
    # C.O proporcional ao preço (dono, 07/10): a taxa entra, e o valor sai
    # para CADA preço — inclusive os que a bisseção do UC alvo experimenta.
    custo_operacional = lpv_mensal.co_por_venda(preco, co_taxa)
    comissao     = calcular_comissao_ml(preco, categoria, modalidade)
    frete        = calcular_frete_ml(preco, peso_kg)
    nf           = preco * nf_pct
    lucro_bruto  = preco - (comissao + frete)
    lucro_liq    = preco - (custo + comissao + frete + nf + custo_operacional)
    margem       = (lucro_liq / preco * 100) if preco > 0 else 0
    uc           = round(lucro_liq / lpv, 2) if lpv else None
    return {'preco': preco, 'custo': custo, 'comissao': comissao, 'frete': frete,
            'nf': nf, 'custo_operacional': custo_operacional, 'lpv': lpv,
            'lucro_bruto': lucro_bruto, 'lucro_liquido': lucro_liq,
            'margem': margem, 'uc': uc}

# ── CÁLCULO SHOPEE ─────────────────────────────────────────────────────────────

def calcular_comissao_shopee(preco):
    """Retorna (comissao_valor, adicional_fixo) conforme tabela SHOPEE_FAIXAS.
    Formato: (preco_min, preco_max, comissao_pct, adicional_fixo, frete_liquido)."""
    for pmin, pmax, pct, adicional, _ in SHOPEE_FAIXAS:
        if pmin <= preco <= pmax:
            return preco * pct, adicional
    # fallback: ultima faixa
    _, _, pct, adicional, _ = SHOPEE_FAIXAS[-1]
    return preco * pct, adicional

def calcular_resultado_shopee(preco, custo, nf_pct, co_taxa, lpv):
    custo_operacional = lpv_mensal.co_por_venda(preco, co_taxa)
    comissao_pct, adicional = calcular_comissao_shopee(preco)
    comissao_total = comissao_pct + adicional
    frete     = SHOPEE_FRETE_LIQUIDO  # R$0,00 — Frete Gratis obrigatorio, vendedor nao paga
    nf        = preco * nf_pct
    lucro_liq = preco - (custo + comissao_total + frete + nf + custo_operacional)
    margem    = (lucro_liq / preco * 100) if preco > 0 else 0
    uc        = round(lucro_liq / lpv, 2) if lpv else None
    return {
        'preco': preco, 'custo': custo, 'comissao': comissao_total, 'frete': frete,
        'nf': nf, 'custo_operacional': custo_operacional, 'lpv': lpv,
        'lucro_bruto': preco - (comissao_total + frete),
        'lucro_liquido': lucro_liq, 'margem': margem, 'uc': uc,
    }

# ── CÁLCULO SHEIN ──────────────────────────────────────────────────────────────

def calcular_frete_shein(peso_kg):
    """Frete da Shein por peso (tabela oficial do vendedor).
    Formato: (peso_maximo_kg, valor_frete_reais)."""
    for peso_lim, valor in SHEIN_FRETE_TABELA:
        if peso_kg <= peso_lim:
            return valor
    return SHEIN_FRETE_TABELA[-1][1]

def calcular_resultado_shein(preco, custo, peso_kg, nf_pct, co_taxa, lpv):
    custo_operacional = lpv_mensal.co_por_venda(preco, co_taxa)
    comissao  = preco * SHEIN_COMISSAO  # 18% flat
    frete     = calcular_frete_shein(peso_kg)
    nf        = preco * nf_pct
    lucro_liq = preco - (custo + comissao + frete + nf + custo_operacional)
    margem    = (lucro_liq / preco * 100) if preco > 0 else 0
    uc        = round(lucro_liq / lpv, 2) if lpv else None
    return {
        'preco': preco, 'custo': custo, 'comissao': comissao, 'frete': frete,
        'nf': nf, 'custo_operacional': custo_operacional, 'lpv': lpv,
        'lucro_bruto': preco - (comissao + frete),
        'lucro_liquido': lucro_liq, 'margem': margem, 'uc': uc,
    }

# ── CÁLCULO TIKTOK SHOP ────────────────────────────────────────────────────────
# Regra conferida no demonstrativo financeiro real da loja (dono, 19/10):
# comissão por faixa + taxa por item + 6% do Programa de Taxas de Envio (teto
# R$ 50 por item) + a comissão do afiliado quando a venda vem de criador.
# Frete zero: dentro do programa, o comprador paga o que passa do subsídio.

def calcular_comissao_tiktok(preco):
    """(comissao_pct_valor, taxa_por_item, sfp) conforme TIKTOK_FAIXAS."""
    for pmin, pmax, pct, taxa in TIKTOK_FAIXAS:
        if pmin <= preco <= pmax:
            break
    else:
        _, _, pct, taxa = TIKTOK_FAIXAS[-1]
    return preco * pct, taxa, min(preco * TIKTOK_SFP_PCT, TIKTOK_SFP_TETO)

def calcular_resultado_tiktok(preco, custo, nf_pct, co_taxa, lpv, afiliado_pct=0.0):
    custo_operacional = lpv_mensal.co_por_venda(preco, co_taxa)
    comissao_pct, taxa_item, sfp = calcular_comissao_tiktok(preco)
    afiliado = preco * float(afiliado_pct or 0.0)
    # "Taxa da plataforma" na tabela = comissão + taxa por item + SFP + afiliado:
    # tudo o que a TikTok desconta do repasse.
    comissao_total = comissao_pct + taxa_item + sfp + afiliado
    frete     = TIKTOK_FRETE_LIQUIDO
    nf        = preco * nf_pct
    lucro_liq = preco - (custo + comissao_total + frete + nf + custo_operacional)
    margem    = (lucro_liq / preco * 100) if preco > 0 else 0
    uc        = round(lucro_liq / lpv, 2) if lpv else None
    return {
        'preco': preco, 'custo': custo, 'comissao': comissao_total, 'frete': frete,
        'nf': nf, 'custo_operacional': custo_operacional, 'lpv': lpv,
        'lucro_bruto': preco - (comissao_total + frete),
        'lucro_liquido': lucro_liq, 'margem': margem, 'uc': uc,
    }

# ── VEREDICTO (100% Python, sem chamada de IA -- mais rapido e sem custo) ──────

def montar_tabela_vertical(r):
    """Tabela vertical (Item | Valor) na ordem pedida pelo usuario."""
    uc_str = f"{r['uc']}/1" if r['uc'] is not None else "sem lucro"
    linhas = [
        "| Item | Valor |",
        "|---|---|",
        f"| Valor do anúncio | {_brl_ms(r['preco'])} |",
        f"| Taxa da plataforma (comissão) | {_brl_ms(r['comissao'])} |",
        f"| Frete | {_brl_ms(r['frete'])} |",
        f"| NF | {_brl_ms(r['nf'])} |",
        f"| Custos operacionais | {_brl_ms(r['custo_operacional'])} |",
        f"| Custo do produto | {_brl_ms(r['custo'])} |",
        f"| **Lucro** | **{_brl_ms(r['lucro_liquido'])}** |",
        f"| Margem | {r['margem']:.1f}% |",
        f"| **UC** | **{uc_str}** |",
    ]
    return "\n".join(linhas)


def classificar_uc(uc):
    if uc is None or uc < UC_MINIMO:
        return "INVIAVEL"
    elif uc < 1.0:
        return "RESSALVAS"
    return "VIAVEL"


def montar_tabela_horizontal_completa(cenarios):
    """cenarios: lista de (nome, resultado_dict)"""
    campos = [
        ("Valor do anúncio", lambda r: f"{_brl_ms(r['preco'])}"),
        ("Taxa da plataforma", lambda r: f"{_brl_ms(r['comissao'])}"),
        ("Frete", lambda r: f"{_brl_ms(r['frete'])}"),
        ("NF", lambda r: f"{_brl_ms(r['nf'])}"),
        ("Custos operacionais", lambda r: f"{_brl_ms(r['custo_operacional'])}"),
        ("Custo do produto", lambda r: f"{_brl_ms(r['custo'])}"),
        ("**Lucro**", lambda r: f"**{_brl_ms(r['lucro_liquido'])}**"),
        ("Margem", lambda r: f"{r['margem']:.1f}%"),
        ("**UC**", lambda r: f"**{r['uc']}/1**" if r['uc'] is not None else "**sem lucro**"),
    ]
    header = "| Item | " + " | ".join(nome for nome, _ in cenarios) + " |"
    sep = "|---" * (len(cenarios) + 1) + "|"
    linhas = [header, sep]
    for label, fn in campos:
        linhas.append(f"| {label} | " + " | ".join(fn(r) for _, r in cenarios) + " |")
    return "\n".join(linhas)

# ── RESOLVER E PROMOÇÃO GENÉRICOS (funciona pra ML, Shopee e Shein) ───────────

def _ate_o_alvo(hi, uc_alvo, calc_fn, passos=200):
    """O preço da bisseção, ao centavo, conferido: o primeiro centavo cujo UC
    alcança o alvo.

    Só arredondar errava em dois casos. Para baixo, devolvia um centavo antes
    do alvo (UC 0,99 no "Equilíbrio (UC 1,0/1)"). E na troca de faixa da
    Shopee (R$ 79,99 → R$ 80,00) o UC SALTA de 0,90 para 1,18: a bisseção para
    no salto, e o preço sugerido para UC 1,0 tinha UC 0,90.
    """
    p = round(hi, 2)
    for _ in range(passos):
        uc = calc_fn(p)['uc']
        if uc is not None and uc >= uc_alvo:
            return p
        p = round(p + 0.01, 2)
    return p


def resolver_preco_para_uc_fn(uc_alvo, calc_fn, lpv, preco_max=2000.0):
    """Bissecao generica: acha preco que resulta exatamente em uc_alvo
    dado um calc_fn(preco) -> resultado_dict."""
    if not lpv:
        return None
    lo, hi = 0.01, float(preco_max)
    for _ in range(80):
        mid = (lo + hi) / 2
        r = calc_fn(mid)
        uc = r['uc'] if r['uc'] is not None else -999
        if uc < uc_alvo:
            lo = mid
        else:
            hi = mid
    return _ate_o_alvo(hi, uc_alvo, calc_fn)

def analisar_promocao_fn(preco_mercado, uc_mercado, calc_fn, lpv):
    """Analise de promocao generica usando calc_fn(preco) -> resultado_dict."""
    if uc_mercado is None or uc_mercado < 1.0:
        return None

    preco_10pct = round(preco_mercado * 0.9, 2)
    r_10pct = calc_fn(preco_10pct)

    preco_uc1 = resolver_preco_para_uc_fn(1.0, calc_fn, lpv, preco_max=preco_mercado * 2)
    desconto_teorico_uc1 = round(100 * (preco_mercado - preco_uc1) / preco_mercado, 1) if preco_uc1 else 0

    if r_10pct['uc'] is not None and r_10pct['uc'] >= 1.0:
        desconto_recomendado = 10.0
        r_recomendado = r_10pct
        nota_extra = (
            f"Isso ainda deixa a UC em {r_10pct['uc']}/1. Se quiser ir além, o limite pra não cair "
            f"abaixo de 1/1 é **{desconto_teorico_uc1}%** de desconto (informativo, não é a sugestão)."
        ) if desconto_teorico_uc1 > 10 else ""
        texto = "✅ Dá pra promover em até **10%** de desconto (o teto padrão da empresa)."
    else:
        desconto_recomendado = desconto_teorico_uc1
        r_recomendado = calc_fn(preco_uc1) if preco_uc1 else None
        nota_extra = ""
        texto = (
            f"⚠️ 10% de desconto derrubaria a UC abaixo de 1/1. O desconto máximo recomendado pra manter "
            f"UC ≥ 1/1 é **{desconto_recomendado}%**."
        )

    if r_recomendado is None:
        return None

    tabela = montar_tabela_horizontal_completa([
        ("Preço de mercado", calc_fn(preco_mercado)),
        (f"Promoção ({desconto_recomendado}% off)", r_recomendado),
    ])

    return {"texto": texto, "nota_extra": nota_extra, "tabela": tabela}

def gerar_analise_fn(preco_mercado, custo, nome, nf_pct, co_taxa, lpv, calc_fn,
                     preco_max_busca=None, alerta_cubagem=""):
    """Motor de analise generico. Recebe calc_fn(preco)->resultado e produz
    o mesmo dicionario de saida que gerar_analise() (ML-especifico)."""
    r_base = calc_fn(preco_mercado)
    tag = classificar_uc(r_base['uc'])
    preco_max = preco_max_busca or max(custo * 20, 2000)

    RESUMOS = {
        "VIAVEL":    f"Esse anúncio sobra {_brl_ms(r_base['lucro_liquido'])} de lucro por venda (margem de {r_base['margem']:.1f}%), cobrindo a meta de lucro com folga.",
        "RESSALVAS": f"Esse anúncio sobra {_brl_ms(r_base['lucro_liquido'])} de lucro por venda (margem de {r_base['margem']:.1f}%) — ajuda a pagar as contas, mas não cobre a meta sozinho.",
        "INVIAVEL":  f"Esse anúncio {'dá prejuízo' if r_base['lucro_liquido'] < 0 else 'sobra pouco lucro'} ({_brl_ms(r_base['lucro_liquido'])} por venda) — fica abaixo do mínimo aceitável pra empresa.",
    }

    preco_uc07 = resolver_preco_para_uc_fn(0.7, calc_fn, lpv, preco_max)
    preco_uc10 = resolver_preco_para_uc_fn(1.0, calc_fn, lpv, preco_max)
    r_uc07 = calc_fn(preco_uc07) if preco_uc07 else None
    r_uc10 = calc_fn(preco_uc10) if preco_uc10 else None

    cenarios = [("Risco (UC 0,7/1)", r_uc07), ("Preço de mercado", r_base), ("Equilíbrio (UC 1,0/1)", r_uc10)]
    cenarios = [(n, r) for n, r in cenarios if r is not None]
    tabela_cenarios = montar_tabela_horizontal_completa(cenarios)

    promo = analisar_promocao_fn(preco_mercado, r_base['uc'], calc_fn, lpv)
    if promo is None:
        if tag == "INVIAVEL":
            texto_promo = "⚠️ Não tem margem pra promoção nesse preço — o produto já está abaixo do UC mínimo. Considere revisar custo ou anunciar mais caro (veja o cenário de Equilíbrio acima)."
        else:
            texto_promo = f"⚠️ Margem apertada (UC entre {UC_MINIMO}/1 e 1/1) — não recomendamos promoção nesse preço, só se aproximar do valor de Equilíbrio (UC 1,0/1) mostrado acima."
        tabela_promo = ""
        nota_extra_promo = ""
    else:
        texto_promo = promo["texto"]
        tabela_promo = promo["tabela"]
        nota_extra_promo = promo["nota_extra"]

    return {
        "tag": tag,
        "resumo": RESUMOS[tag],
        "tabela_cenarios": tabela_cenarios,
        "texto_promo": texto_promo,
        "tabela_promo": tabela_promo,
        "nota_extra_promo": nota_extra_promo,
        "alerta_cubagem": alerta_cubagem,
        "preco_sugerido": preco_mercado,
    }

# ── FUNÇÕES ML LEGADAS (mantidas intactas) ────────────────────────────────────

def resolver_preco_para_uc(uc_alvo, custo, peso_kg, categoria, modalidade, nf_pct, co_taxa, lpv, preco_max=None):
    """Acha por bissecao o preco de anuncio que resulta exatamente no UC alvo."""
    if not lpv:
        return None
    preco_max = preco_max or max(custo * 20, 2000)
    lo, hi = 0.01, preco_max
    for _ in range(80):
        mid = (lo + hi) / 2
        r = calcular_resultado(mid, custo, peso_kg, categoria, modalidade, nf_pct, co_taxa, lpv)
        uc = r['uc'] if r['uc'] is not None else -999
        if uc < uc_alvo:
            lo = mid
        else:
            hi = mid
    return _ate_o_alvo(hi, uc_alvo, lambda p: calcular_resultado(
        p, custo, peso_kg, categoria, modalidade, nf_pct, co_taxa, lpv))


def analisar_promocao(preco_mercado, uc_mercado, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv):
    """Regra definida pelo usuario (14/07/2026):
    - Teto de promocao recomendado: 10% de desconto.
    - Mas nunca deixar o UC final cair abaixo de 1/1."""
    if uc_mercado is None or uc_mercado < 1.0:
        return None

    preco_10pct = round(preco_mercado * 0.9, 2)
    r_10pct = calcular_resultado(preco_10pct, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv)

    preco_uc1 = resolver_preco_para_uc(1.0, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv)
    desconto_teorico_uc1 = round(100 * (preco_mercado - preco_uc1) / preco_mercado, 1) if preco_uc1 else 0

    if r_10pct['uc'] is not None and r_10pct['uc'] >= 1.0:
        desconto_recomendado = 10.0
        preco_recomendado = preco_10pct
        r_recomendado = r_10pct
        nota_extra = (f"Isso ainda deixa a UC em {r_10pct['uc']}/1. Se quiser ir além, o limite pra não cair "
                      f"abaixo de 1/1 é **{desconto_teorico_uc1}%** de desconto (informativo, não é a sugestão).") \
                      if desconto_teorico_uc1 > 10 else ""
        texto = f"✅ Dá pra promover em até **10%** de desconto (o teto padrão da empresa)."
    else:
        desconto_recomendado = desconto_teorico_uc1
        preco_recomendado = preco_uc1
        r_recomendado = calcular_resultado(preco_uc1, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv)
        nota_extra = ""
        texto = (f"⚠️ 10% de desconto derrubaria a UC abaixo de 1/1. O desconto máximo recomendado pra manter "
                 f"UC ≥ 1/1 é **{desconto_recomendado}%**.")

    tabela = montar_tabela_horizontal_completa([
        ("Preço de mercado", calcular_resultado(preco_mercado, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv)),
        (f"Promoção ({desconto_recomendado}% off)", r_recomendado),
    ])

    return {"texto": texto, "nota_extra": nota_extra, "tabela": tabela}


def gerar_analise(preco_mercado, custo, peso_taxado, categoria, modalidade,
                   nome, dims_ref, qtd_ref, nf_pct, co_taxa, lpv):
    r_base = calcular_resultado(preco_mercado, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv)
    tag = classificar_uc(r_base['uc'])

    RESUMOS = {
        "VIAVEL": f"Esse anúncio sobra {_brl_ms(r_base['lucro_liquido'])} de lucro por venda (margem de {r_base['margem']:.1f}%), cobrindo a meta de lucro com folga.",
        "RESSALVAS": f"Esse anúncio sobra {_brl_ms(r_base['lucro_liquido'])} de lucro por venda (margem de {r_base['margem']:.1f}%) — ajuda a pagar as contas, mas não cobre a meta sozinho.",
        "INVIAVEL": f"Esse anúncio {'dá prejuízo' if r_base['lucro_liquido'] < 0 else 'sobra pouco lucro'} ({_brl_ms(r_base['lucro_liquido'])} por venda) — fica abaixo do mínimo aceitável pra empresa.",
    }
    resumo = RESUMOS[tag]

    preco_uc07 = resolver_preco_para_uc(0.7, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv)
    preco_uc10 = resolver_preco_para_uc(1.0, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv)
    r_uc07 = calcular_resultado(preco_uc07, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv) if preco_uc07 else None
    r_uc10 = calcular_resultado(preco_uc10, custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv) if preco_uc10 else None

    cenarios = [("Risco (UC 0,7/1)", r_uc07), ("Preço de mercado", r_base), ("Equilíbrio (UC 1,0/1)", r_uc10)]
    cenarios = [(n, r) for n, r in cenarios if r is not None]
    tabela_cenarios = montar_tabela_horizontal_completa(cenarios)

    promo = analisar_promocao(preco_mercado, r_base['uc'], custo, peso_taxado, categoria, modalidade, nf_pct, co_taxa, lpv)
    if promo is None:
        if tag == "INVIAVEL":
            texto_promo = "⚠️ Não tem margem pra promoção nesse preço — o produto já está abaixo do UC mínimo. Considere revisar custo ou anunciar mais caro (veja o cenário de Equilíbrio acima)."
        else:
            texto_promo = f"⚠️ Margem apertada (UC entre {UC_MINIMO}/1 e 1/1) — não recomendamos promoção nesse preço, só se aproximar do valor de Equilíbrio (UC 1,0/1) mostrado acima."
        tabela_promo = ""
        nota_extra_promo = ""
    else:
        texto_promo = promo["texto"]
        tabela_promo = promo["tabela"]
        nota_extra_promo = promo["nota_extra"]

    alerta_cubagem = ""
    if any(d > 0 for d in dims_ref):
        peso_cubado = (dims_ref[0] * dims_ref[1] * dims_ref[2]) / 6000
        if peso_cubado > peso_taxado - 0.001 and peso_cubado > 0:
            alerta_cubagem = f"⚠️ **Atenção:** o frete foi calculado pelo volume da embalagem ({dims_ref[0]:.0f}x{dims_ref[1]:.0f}x{dims_ref[2]:.0f}cm), não pelo peso — o Mercado Livre pode reconferir essa medida depois e mudar o custo."

    return {
        "tag": tag,
        "resumo": resumo,
        "tabela_cenarios": tabela_cenarios,
        "texto_promo": texto_promo,
        "tabela_promo": tabela_promo,
        "nota_extra_promo": nota_extra_promo,
        "alerta_cubagem": alerta_cubagem,
        "preco_sugerido": preco_mercado,
    }

# ── RENDERIZAÇÃO DE RESULTADO (compartilhada pelas 3 plataformas) ──────────────

def _mostrar_resultado(resultado, nome_produto):
    SELOS = {
        "VIAVEL":    ("✅", "VIÁVEL",            "ms-selo-viavel"),
        "RESSALVAS": ("⚠️", "VIÁVEL COM ATENÇÃO", "ms-selo-ressalvas"),
        "INVIAVEL":  ("🚫", "INVIÁVEL",           "ms-selo-inviavel"),
    }
    emoji, texto_selo, classe = SELOS[resultado["tag"]]

    st.markdown(f"""
    <div class="ms-selo {classe}">
        <span class="ms-selo-titulo">{emoji} {texto_selo}</span>
        <span class="ms-selo-sub">{nome_produto} · {_brl_ms(resultado['preco_sugerido'])}</span>
    </div>
    """, unsafe_allow_html=True)
    st.markdown(
        f'<p class="ms-resumo">{resultado["resumo"]}</p>',
        unsafe_allow_html=True,
    )

    st.markdown('<span class="ms-section-title">Cenários</span>', unsafe_allow_html=True)
    st.markdown(resultado["tabela_cenarios"])

    st.markdown('<span class="ms-section-title">Viabilidade de promoção</span>', unsafe_allow_html=True)
    st.markdown(resultado["texto_promo"])
    if resultado["tabela_promo"]:
        st.markdown(resultado["tabela_promo"])
    if resultado["nota_extra_promo"]:
        st.caption(resultado["nota_extra_promo"])

    if resultado.get("alerta_cubagem"):
        st.markdown("---")
        st.markdown(resultado["alerta_cubagem"])

# ── INTERFACE ──────────────────────────────────────────────────────────────────

# Faixa de aviso quando NAO e producao. As duas telas sao identicas; sem isto da
# para passar meia hora testando na producao achando que e o teste.
import planilha as _plan
_plan.aviso_ambiente()

# A PRÉ-LEITURA (29/12, `pre_leitura.py`): o clique lê a cópia e a cópia se
# renova atrás. Cópia servida depois de uma renovação que FALHOU se declara
# aqui, com a hora dela — nunca número velho como se fosse de agora.
try:
    import pre_leitura as _pre_l
    _aviso_pre = _pre_l.aviso_da_tela()
    if _aviso_pre:
        st.caption(_aviso_pre)
except Exception:
    pass   # a pré-leitura é apoio: falhar aqui não pode impedir o Studio de abrir

with st.sidebar:
    _lp = _logo_b64("logo_preto.png")
    _lb = _logo_b64("logo_branco.png")
    st.markdown(
        f'<img id="ms-logo-preto" src="data:image/png;base64,{_lp}" style="width:100%;max-height:220px;object-fit:contain;margin-top:-32px;margin-bottom:6px;display:block;"/>'
        f'<img id="ms-logo-branco" src="data:image/png;base64,{_lb}" style="width:100%;max-height:220px;object-fit:contain;margin-top:-32px;margin-bottom:6px;display:block;"/>',
        unsafe_allow_html=True
    )
    _col_user, _col_sair = st.columns([3, 1])
    _col_user.caption(f"Logado como **{usuario_logado}**")
    _sair_clicked = _col_sair.button("Sair", key="btn_sair")
    if _sair_clicked:
        chave_admin = f"admin_confirmado_{usuario_logado}"
        for k in [k for k in st.session_state if k == chave_admin]:
            del st.session_state[k]
        presenca.esquecer(usuario_logado)
        # SAIR SAI (27/10): o token desta aba cai e sai do endereço — senão
        # `verificar_login` relia o `_s` e logava de volta na hora.
        auth.encerrar_sessao(st.query_params.get("_s", ""))
        try:
            del st.query_params["_s"]
        except Exception:
            pass
        del st.session_state["usuario_logado"]
        st.rerun()

    # Marca cedo, antes de qualquer tela pesada: se a pagina der erro no meio, a
    # presenca ja foi registrada. A aba certa e refinada em _render_abas.
    # ── O trabalho sobrevive ao F5 ───────────────────────────────────────────
    #
    # Um F5 apagava título, descrição, palavras-chave e o histórico do chat. O
    # login persistia, o trabalho não. Aqui o que estava em disco volta uma vez
    # por sessão, e daí em diante o que está na tela é gravado a cada rerun —
    # só quando muda, para não escrever em disco a cada clique.
    try:
        import rascunho as _rasc_sess
        if not st.session_state.get("_trabalho_restaurado"):
            st.session_state["_trabalho_restaurado"] = True
            _voltou = _rasc_sess.restaurar(usuario_logado, st.session_state)
            if _voltou:
                st.session_state["_trabalho_voltou"] = len(_voltou)
        if st.session_state.pop("_trabalho_voltou", 0):
            # Sem o emoji no texto: o `icon` ja o desenha, e os dois juntos
            # saiam colados — em fonte sem o glifo, como um quadradinho antes
            # da frase.
            st.toast("Seu trabalho anterior foi recuperado.", icon="↩️")
    except Exception:
        pass

    presenca.marcar(usuario_logado)
    # Só o dono. Na barra lateral, cada linha aqui é uma linha a menos de
    # conversa para o colaborador — e saber quem está online é assunto de quem
    # decide subir atualização, não de quem está trabalhando.
    if auth.eh_dono(usuario_logado):
        presenca.painel()

    # O chat NAO e desenhado aqui — ver o fim do arquivo.
    #
    # Ele fica na barra lateral, mas quem manda no que o Streamlit guarda e a
    # ORDEM DE EXECUCAO, nao o lugar na tela. Desenhado aqui, o st.rerun() que
    # o chat dispara ao responder interrompia o script ANTES de a area
    # principal existir naquela passada. Widget que nao e desenhado numa passada
    # tem o estado descartado: era por isso que, depois de o chat ajustar um
    # titulo, o formulario inteiro voltava em branco — nome comercial, material,
    # cores, uso, diferenciais — e "Gerar Titulo" geraria sem dado nenhum.
    #
    # Chamando no fim, a area principal ja foi desenhada quando o rerun
    # acontece. O `with st.sidebar` la embaixo poe o conteudo no mesmo lugar de
    # sempre, logo abaixo do painel de presenca.

# A equipe medida vem da planilha, nao do codigo. Carregada uma vez por
# renderizacao: contratacao passa a valer sem alteracao de codigo.
try:
    import placar_core as _pc_equipe
    _pc_equipe.recarregar_membros()
except Exception:
    pass

_eh_admin        = auth.is_admin(usuario_logado)
# Ponto, Financeiro e Administrativo. Vem do secret ADMINS, nao da coluna
# `admin` da planilha — senao quem entrasse no Administrativo uma vez poderia
# se promover e abrir as tres.
_eh_gestor       = auth.eh_gestor(usuario_logado)
_eh_martinsousa  = _eh_gestor

# Login (exibição) → username do Trello, para a checagem de acesso. A resposta
# vem da equipe cadastrada na planilha, não de uma lista escrita aqui: quem
# entrasse depois dos quatro primeiros nomes ficava sem acesso ao próprio painel.
_trello_user = _pc_login.username_do_login(usuario_logado)
_eh_painel   = _trello_user in {m.lower() for m in placar.MASTERS} or _trello_user in placar.MEMBROS_ATIVOS


# ── FUNÇÕES DE RENDERIZAÇÃO — ABAS DE OPERAÇÃO ───────────────────────────────

_MESES_CURTOS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago",
                 "set", "out", "nov", "dez")


def _co_pct_medido():
    """(% do preço ou None, de onde veio) — o C.O medido nos meses fechados.

    O valor abre o campo e pode ser trocado na tela. Sem mês medido, o campo
    abre vazio e a análise pede o número: chutar uma taxa decidiria produto
    com dado que ninguém mediu.
    """
    from datetime import datetime as _dt_co
    try:
        taxa, meses, erro = lpv_mensal.taxa_co_recente(
            _dt_co.now(_pc_login.FUSO).date())
    except Exception as e:
        return None, f"Não consegui medir o C.O ({type(e).__name__}). Digite o %."
    if taxa is None:
        return None, ("Nenhum mês fechado com C.O medido (extratos e BASE DE "
                      "VENDAS). Digite o %." + (f" {erro}" if erro else ""))
    nomes = ", ".join(f"{_MESES_CURTOS[m - 1]}/{a}" for a, m in sorted(meses))
    return (round(taxa * 100, 2),
            f"Medido: C.O ÷ faturamento de {nomes} (Custos fixos › LPV "
            "Mensal). O C.O de cada venda é este % do preço dela.")


def _render_analise_venda_tab():
    """Aba Análise de Venda — calculadora de preço mínimo."""
    _lpv_av, _nf_av = LPV_OFICIAL, NF_OFICIAL
    try:
        _df_av = financeiro.carregar_dados()
        _lpv_d_av, _ = financeiro.lpv_vigente(_df_av)
        _aliq_d_av, _ = financeiro.aliquota_vigente(_df_av)
        if _lpv_d_av: _lpv_av = _lpv_d_av
        if _aliq_d_av: _nf_av = _aliq_d_av / 100
    except Exception:
        pass

    st.subheader("Calculadora de Preço Mínimo")
    st.caption("Informe o custo e as características do produto para descobrir qual preço mínimo anunciar em cada plataforma antes de pesquisar o mercado.")
    st.markdown("---")

    col_av1, col_av2 = st.columns(2)
    with col_av1:
        st.markdown("**Produto**")
        custo_av        = st.number_input("Custo do produto (R$)", min_value=0.0, value=None,
                                           step=0.50, format="%.2f", placeholder="0,00", key="av_custo")
        categoria_av    = st.selectbox("Categoria no ML", sorted(ML_COMISSAO_POR_CATEGORIA.keys()), key="av_categoria")
        modalidade_av   = st.selectbox("Modalidade ML", ["Premium", "Classico"], key="av_modalidade")
        _co_pct_av, _co_ajuda_av = _co_pct_medido()
        co_pct_av       = st.number_input("Custo operacional (% do preço)",
                                           min_value=0.0, max_value=100.0, value=_co_pct_av,
                                           step=0.10, format="%.2f", placeholder="ex: 7,00",
                                           key="av_co_pct", help=_co_ajuda_av)
        co_taxa_av     = (co_pct_av or 0.0) / 100

    with col_av2:
        st.markdown("**Dimensões e Peso (produto embalado)**")
        col_p_av, col_u_av = st.columns([3, 1])
        peso_val_av  = col_p_av.number_input("Peso Embalado para Envio", min_value=0.0, value=None,
                                              step=1.0, format="%.0f", placeholder="ex: 700", key="av_peso")
        peso_unit_av = col_u_av.selectbox("Unidade", ["g", "kg"], key="av_peso_unit")
        peso_kg_av   = (peso_val_av / 1000 if peso_val_av else 0) if peso_unit_av == "g" else (peso_val_av or 0)
        st.caption("Medidas da embalagem — usadas no cálculo de peso cubado do ML")
        dim1_av = st.number_input("Medida 1 (cm)", min_value=0.0, value=None, step=0.5, format="%.1f", placeholder="ex: 30", key="av_d1")
        dim2_av = st.number_input("Medida 2 (cm)", min_value=0.0, value=None, step=0.5, format="%.1f", placeholder="ex: 20", key="av_d2")
        dim3_av = st.number_input("Medida 3 (cm)", min_value=0.0, value=None, step=0.5, format="%.1f", placeholder="ex: 5",  key="av_d3")

    st.markdown("---")
    calcular_av = st.button("Calcular Preços Mínimos", type="primary", use_container_width=True, key="av_calcular")

    if calcular_av:
        erros_av = []
        if custo_av is None: erros_av.append("Custo do produto")
        if peso_kg_av == 0:  erros_av.append("Peso do produto")
        if co_pct_av is None: erros_av.append("Custo operacional (%)")
        if erros_av:
            st.warning(f"Preencha: {', '.join(erros_av)}")
        else:
            peso_taxado_av = calcular_peso_taxado(peso_kg_av, dim1_av or 0, dim2_av or 0, dim3_av or 0)

            UC_ALVOS_AV = [
                (0.8, "0,8/1", "Mínimo viável", "ms-card-08"),
                (1.0, "1,0/1", "Equilíbrio",    "ms-card-10"),
                (1.5, "1,5/1", "Confortável",   "ms-card-15"),
            ]

            with st.spinner("Calculando preços mínimos..."):
                linhas_av = []
                for uc_val, uc_label, uc_desc, classe_card in UC_ALVOS_AV:
                    p_ml_av = resolver_preco_para_uc(
                        uc_val, custo_av, peso_taxado_av, categoria_av, modalidade_av,
                        _nf_av, co_taxa_av, _lpv_av
                    )
                    def _sp(p, _c=custo_av, _n=_nf_av, _o=co_taxa_av, _l=_lpv_av):
                        return calcular_resultado_shopee(p, _c, _n, _o, _l)
                    p_sp_av = resolver_preco_para_uc_fn(uc_val, _sp, _lpv_av)
                    def _sh(p, _c=custo_av, _pk=peso_kg_av, _n=_nf_av, _o=co_taxa_av, _l=_lpv_av):
                        return calcular_resultado_shein(p, _c, _pk, _n, _o, _l)
                    p_sh_av = resolver_preco_para_uc_fn(uc_val, _sh, _lpv_av)
                    # TikTok sem afiliado: o preço mínimo é o da venda direta.
                    def _tk(p, _c=custo_av, _n=_nf_av, _o=co_taxa_av, _l=_lpv_av):
                        return calcular_resultado_tiktok(p, _c, _n, _o, _l)
                    p_tk_av = resolver_preco_para_uc_fn(uc_val, _tk, _lpv_av)
                    linhas_av.append((uc_label, uc_desc, classe_card, p_ml_av, p_sp_av, p_sh_av, p_tk_av))

            st.markdown("### Preços mínimos para anunciar")
            st.caption(rotulos.tela(
                f"LPV: {_brl_ms(_lpv_av)} · NF: {_nf_av*100:.1f}% · "
                f"C.O.: {co_pct_av:.2f}% do preço".replace(".", ",")))
            st.markdown("")

            for uc_label, uc_desc, classe_card, p_ml, p_sp, p_sh, p_tk in linhas_av:
                fmt = lambda v: f"{_brl_ms(v)}" if v else "—"
                st.markdown(f"""
                <div class="ms-card-uc {classe_card}">
                  <div class="ms-card-uc-label">UC {uc_label} — {uc_desc}</div>
                  <div class="ms-card-plat-prices">
                    <div>
                      <div class="ms-card-plat-name">🛒 Mercado Livre</div>
                      <div class="ms-card-plat-price">{fmt(p_ml)}</div>
                    </div>
                    <div>
                      <div class="ms-card-plat-name">🛍️ Shopee</div>
                      <div class="ms-card-plat-price">{fmt(p_sp)}</div>
                    </div>
                    <div>
                      <div class="ms-card-plat-name">👗 Shein</div>
                      <div class="ms-card-plat-price">{fmt(p_sh)}</div>
                    </div>
                    <div>
                      <div class="ms-card-plat-name">🎵 TikTok Shop</div>
                      <div class="ms-card-plat-price">{fmt(p_tk)}</div>
                    </div>
                  </div>
                </div>
                """, unsafe_allow_html=True)

            st.markdown("---")
            st.caption("Pesquise se há produtos ativos nessas faixas de preço. Se sim, o produto é viável — use a aba **Análise de Viabilidade** para confirmar os números com o preço real encontrado.")


def _render_viabilidade_tab():
    """Aba Análise de Viabilidade — cálculo completo por plataforma."""
    lpv_dinamico, lpv_origem, aliquota_dinamica = None, None, None
    try:
        df_financeiro = financeiro.carregar_dados()
        lpv_dinamico, lpv_origem = financeiro.lpv_vigente(df_financeiro)
        aliquota_dinamica, _ = financeiro.aliquota_vigente(df_financeiro)
    except Exception:
        pass

    lpv_usado = lpv_dinamico if lpv_dinamico else LPV_OFICIAL
    lpv_origem_usada = lpv_origem if lpv_dinamico else "valor fixo de reserva (sem dados financeiros ainda)"
    nf_pct_usado = (aliquota_dinamica / 100) if aliquota_dinamica else NF_OFICIAL

    # A aliquota continua entrando na conta (nf_pct_usado, adiante); o que saiu
    # e o mostrador dela. Quem abre esta tela decide sobre um produto, e a
    # aliquota nao muda de produto para produto -- ela e a mesma do mes inteiro,
    # e se mudar o lugar de mexer nisso e Gestao -> Financeiro.
    col_info1, col_info3 = st.columns(2)
    col_info1.metric("LPV vigente", f"{_brl_ms(lpv_usado)}")
    col_info3.metric("UC mínimo p/ aprovar", f"{UC_MINIMO}/1")
    st.caption(f"LPV calculado com base em: {lpv_origem_usada}")
    # O veredito de viabilidade sai daqui. Se o LPV é de dois meses atrás, quem
    # olha a tela precisa saber ANTES de aprovar ou reprovar o produto.
    try:
        _atraso_lpv = financeiro.meses_de_atraso_lpv(financeiro.carregar_dados())
        if _atraso_lpv >= 1:
            st.warning(
                f"⚠️ Este cálculo usa o LPV de **{lpv_origem_usada}**, "
                f"{_atraso_lpv} {'mês' if _atraso_lpv == 1 else 'meses'} atrás. "
                "Atualize em Gestão → Financeiro para o veredito valer."
            )
    except Exception:
        pass
    st.markdown("---")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Dados do Produto")
        nome_produto      = st.text_input("Nome do produto")
        custo             = st.number_input("Preço de custo (R$)", min_value=0.0, value=None, step=0.50, format="%.2f", placeholder="0,00")
        qtd_ref           = st.number_input("Quantidade por unidade/kit", min_value=1, step=1, value=1)
        categoria         = st.selectbox("Categoria no ML", sorted(ML_COMISSAO_POR_CATEGORIA.keys()), key="viab_categoria")
        _co_pct_vb, _co_ajuda_vb = _co_pct_medido()
        co_pct_vb         = st.number_input("Custo operacional (% do preço)",
                                             min_value=0.0, max_value=100.0, value=_co_pct_vb,
                                             step=0.10, format="%.2f", placeholder="ex: 7,00",
                                             key="viab_co_pct", help=_co_ajuda_vb)
        co_taxa           = (co_pct_vb or 0.0) / 100

    with col2:
        st.subheader("Dimensões e Peso (produto EMBALADO)")
        st.caption("Peso e medidas do pacote pronto pra envio — usados no cálculo de frete do ML (cubagem) e da Shein (por peso).")
        col_peso, col_unit = st.columns([3, 1])
        peso_val  = col_peso.number_input("Peso Embalado para Envio", min_value=0.0, value=None, step=1.0, format="%.0f", placeholder="ex: 700")
        peso_unit = col_unit.selectbox("Unidade", ["g", "kg"])
        peso_kg   = (peso_val / 1000 if peso_val else 0) if peso_unit == "g" else (peso_val or 0)
        st.caption("Medidas da embalagem — usadas no cálculo de peso cubado do ML")
        dim1 = st.number_input("Medida 1 (cm)", min_value=0.0, value=None, step=0.5, format="%.1f", placeholder="ex: 30")
        dim2 = st.number_input("Medida 2 (cm)", min_value=0.0, value=None, step=0.5, format="%.1f", placeholder="ex: 30")
        dim3 = st.number_input("Medida 3 (cm)", min_value=0.0, value=None, step=0.5, format="%.1f", placeholder="ex: 2")
        dims_ref = [dim1 or 0, dim2 or 0, dim3 or 0]

    st.markdown("---")
    st.subheader("Preço de mercado por plataforma")
    modalidade = st.selectbox("Modalidade ML", ["Premium", "Classico"], key="viab_modalidade")
    st.caption("Preencha o preço pesquisado em cada plataforma. Deixe em branco as que não forem analisar.")

    col_p1, col_p2, col_p3, col_p4 = st.columns(4)
    with col_p1:
        preco_ml = st.number_input("🛒 Mercado Livre", min_value=0.0, value=None, step=0.50,
                                    format="%.2f", placeholder="0,00", key="preco_ml")
    with col_p2:
        preco_sp = st.number_input("🛍️ Shopee", min_value=0.0, value=None, step=0.50,
                                    format="%.2f", placeholder="0,00", key="preco_sp")
    with col_p3:
        preco_sh = st.number_input("👗 Shein", min_value=0.0, value=None, step=0.50,
                                    format="%.2f", placeholder="0,00", key="preco_sh")
    with col_p4:
        preco_tk = st.number_input("🎵 TikTok Shop", min_value=0.0, value=None, step=0.50,
                                    format="%.2f", placeholder="0,00", key="preco_tk")
        # A venda por criador desconta a comissão do afiliado (demonstrativo de
        # 19/10: 4,2% a 10% conforme o produto). Venda direta: 0.
        afiliado_tk = st.number_input("Comissão de afiliado TikTok (%)", min_value=0.0,
                                      max_value=100.0, value=0.0, step=0.5, format="%.1f",
                                      key="viab_tk_afiliado",
                                      help="0 para venda direta. Quando a venda vem de "
                                           "vídeo de criador, o % do plano de afiliado.")

    st.markdown("---")
    analisar = st.button("Analisar Viabilidade", type="primary", use_container_width=True)

    # O resultado era desenhado so dentro do "if analisar", ou seja, so na
    # passada do clique. Qualquer rerun seguinte — um segundo clique, mexer em
    # outro campo — voltava a tela ao formulario vazio, sem aviso. Agora o
    # clique liga uma chave que sobrevive aos reruns; os valores vem dos
    # proprios widgets, entao o recalculo da o mesmo resultado.
    if analisar:
        st.session_state["av_mostrar"] = True
    mostrar_analise = analisar or st.session_state.get("av_mostrar", False)

    if mostrar_analise:
        erros = []
        if not nome_produto: erros.append("Nome do produto")
        if custo is None:    erros.append("Preço de custo")
        if co_pct_vb is None: erros.append("Custo operacional (%)")
        if all(p is None for p in [preco_ml, preco_sp, preco_sh, preco_tk]):
            erros.append("Pelo menos um preço de mercado (ML, Shopee, Shein ou TikTok)")
        if preco_sh and peso_kg == 0:
            erros.append("Peso do produto (necessário para calcular o frete da Shein)")
        if erros:
            st.warning(f"Preencha: {', '.join(erros)}")
            # So manda para o chat no clique, e so quando a lista de pendencias
            # MUDOU. Antes cada rerun repetia a mesma mensagem no painel, que
            # continuava acusando falta de dados ja preenchidos.
            _pend = " | ".join(erros)
            if analisar and st.session_state.get("av_pendencias") != _pend:
                st.session_state["av_pendencias"] = _pend
                msg_chat = "Atenção! Faltam informações para calcular a viabilidade:\n\n"
                for e in erros:
                    msg_chat += f"• {e}\n"
                msg_chat += "\nMe fala o que não sabe preencher que te explico."
                chat_assistente.iniciar_conversa(msg_chat)
            st.session_state["av_mostrar"] = False
            st.stop()
        st.session_state.pop("av_pendencias", None)

        peso_taxado_ml = calcular_peso_taxado(peso_kg, dim1 or 0, dim2 or 0, dim3 or 0)

        with st.spinner("Calculando viabilidade nas plataformas..."):
            res_ml, res_sp, res_sh, res_tk = None, None, None, None

            if preco_ml:
                res_ml = gerar_analise(
                    preco_ml, custo, peso_taxado_ml, categoria, modalidade,
                    nome_produto, dims_ref, qtd_ref, nf_pct_usado, co_taxa, lpv_usado,
                )
            if preco_sp:
                calc_sp = lambda p: calcular_resultado_shopee(p, custo, nf_pct_usado, co_taxa, lpv_usado)
                res_sp = gerar_analise_fn(preco_sp, custo, nome_produto, nf_pct_usado,
                                          co_taxa, lpv_usado, calc_sp)
            if preco_sh:
                calc_sh = lambda p: calcular_resultado_shein(p, custo, peso_kg, nf_pct_usado, co_taxa, lpv_usado)
                res_sh = gerar_analise_fn(preco_sh, custo, nome_produto, nf_pct_usado,
                                          co_taxa, lpv_usado, calc_sh)
            if preco_tk:
                _af_tk = (afiliado_tk or 0.0) / 100
                calc_tk = lambda p: calcular_resultado_tiktok(p, custo, nf_pct_usado, co_taxa,
                                                              lpv_usado, _af_tk)
                res_tk = gerar_analise_fn(preco_tk, custo, nome_produto, nf_pct_usado,
                                          co_taxa, lpv_usado, calc_tk)

        plataformas_log = " / ".join(
            f"{p}: {r['tag']} {_brl_ms(pr)}"
            for p, r, pr in [("ML", res_ml, preco_ml or 0), ("Shopee", res_sp, preco_sp or 0), ("Shein", res_sh, preco_sh or 0), ("TikTok", res_tk, preco_tk or 0)]
            if r is not None
        )
        # Com o resultado sobrevivendo aos reruns, registrar aqui sem guarda
        # gravaria uma linha no historico a cada interacao da tela.
        if analisar:
            atividades.registrar_atividade(
                usuario_logado, "Análise de Viabilidade", nome_produto,
                f"custo {_brl_ms(custo)} · {plataformas_log}"
            )

        st.markdown("---")

        PLATAFORMAS = {
            "ml": ("ms-plat-ml", "Mercado Livre"),
            "sp": ("ms-plat-sp", "Shopee"),
            "sh": ("ms-plat-sh", "Shein"),
            "tk": ("ms-plat-tk", "TikTok Shop"),
        }

        col_r1, col_r2, col_r3, col_r4 = st.columns(4)

        for col, chave, resultado, preco in [
            (col_r1, "ml", res_ml, preco_ml),
            (col_r2, "sp", res_sp, preco_sp),
            (col_r3, "sh", res_sh, preco_sh),
            (col_r4, "tk", res_tk, preco_tk),
        ]:
            classe_plat, nome_plataforma = PLATAFORMAS[chave]
            with col:
                st.markdown(
                    f'<div class="ms-plat-header {classe_plat}">{nome_plataforma}</div>',
                    unsafe_allow_html=True,
                )
                if resultado is not None:
                    _mostrar_resultado(resultado, nome_produto)
                else:
                    st.markdown(
                        '<div style="color:var(--ms-texto-sec); font-style:italic; font-size:13px; '
                        'padding: 16px 0;">Preço não informado</div>',
                        unsafe_allow_html=True,
                    )


def _navegar(paginas, param_url, padrao=None):
    """Seletor de aba que renderiza SOMENTE a página escolhida.

    Por que não é mais st.tabs: o st.tabs executa o corpo de TODAS as abas em
    todo rerun — o servidor nem fica sabendo qual aba está aberta. Com 11
    módulos, cada clique em qualquer lugar do app disparava Placar (com as
    chamadas ao Trello), Análise de Metas, Histórico, Triagem, Imagem, Descrição,
    Título, Palavras-chave, Vídeo e as duas calculadoras. Era a origem dos ~20s
    de espera a cada interação.

    O st.segmented_control informa a seleção ao servidor, então dá para renderizar
    só o que está na tela.

    A aba ativa é gravada na URL pelo mesmo motivo da seção (Gestão,
    Indicadores, Operação): o
    session_state morre quando o Railway reinicia, e sem isso o colaborador era
    jogado de volta para a primeira aba a cada deploy.

    paginas: dict {rótulo: função sem argumentos}
    """
    rotulos = list(paginas.keys())
    estado = f"_nav_{param_url}"

    if estado not in st.session_state:
        _da_url = str(st.query_params.get(param_url, "")).strip()
        st.session_state[estado] = (
            _da_url if _da_url in rotulos else (padrao if padrao in rotulos else rotulos[0])
        )

    atual = st.session_state[estado]
    if atual not in rotulos:
        atual = rotulos[0]

    # `default=` só vale na PRIMEIRA renderização do widget. Depois disso o
    # Streamlit guarda a seleção num estado interno próprio, e `default` passa a
    # ser ignorado — o widget e o nosso session_state viravam duas verdades
    # diferentes. Era isso que fazia o primeiro clique numa aba não trocar nada
    # e as duas abas ficarem acesas ao mesmo tempo. Com `key=`, os dois passam a
    # ser o MESMO estado.
    #
    # REGRA QUE NÃO PODE SER QUEBRADA: depois que o widget com key=K foi criado
    # nesta passada, escrever em st.session_state[K] derruba a tela inteira com
    # StreamlitAPIException. Era o que acontecia quando alguém clicava na aba já
    # selecionada: o segmented_control DESMARCA, e a linha que repunha o valor
    # rodava logo depois do widget. Toda escrita nesta chave acontece ou ANTES
    # da criação do widget, ou dentro do on_change — callbacks rodam antes do
    # script, então lá a escrita é legal.
    chave_widget = f"{estado}__widget"
    chave_url = f"{estado}__url"

    # Botão voltar do navegador: a URL muda por fora e o widget não sabe.
    # Se a query param virou um valor que não foi este código que escreveu, é
    # navegação do usuário — e aí ela manda. Sem isto a URL dizia
    # "aba_g=Financeiro" com a tela inteira ainda no Administrativo.
    _da_url_agora = str(st.query_params.get(param_url, "")).strip()
    if (_da_url_agora in rotulos
            and _da_url_agora != st.session_state.get(chave_url)
            and _da_url_agora != atual):
        atual = _da_url_agora
        st.session_state[estado] = atual
        st.session_state[chave_widget] = atual

    if chave_widget not in st.session_state:
        st.session_state[chave_widget] = atual

    def _repor_selecao(_chave=chave_widget, _atual=atual):
        """Clicar na aba já selecionada desmarca — repõe o valor anterior."""
        if not st.session_state.get(_chave):
            st.session_state[_chave] = _atual

    escolhido = st.segmented_control(
        "Navegação",
        rotulos,
        key=chave_widget,
        on_change=_repor_selecao,
        label_visibility="collapsed",
    )
    # Sem escrever de volta: nesta passada o widget já existe.
    if not escolhido:
        escolhido = atual

    if escolhido != st.session_state[estado]:
        st.session_state[estado] = escolhido
    if str(st.query_params.get(param_url, "")) != escolhido:
        st.query_params[param_url] = escolhido
    st.session_state[chave_url] = escolhido

    # Agora sim da para dizer em que tela a pessoa esta: no topo do script o
    # session_state ainda guardava a aba anterior.
    try:
        presenca.marcar(usuario_logado, escolhido)
    except Exception:
        pass

    # A tela nova e desenhada DENTRO de um st.empty().
    #
    # Sem ele, o Streamlit so descarta os elementos da aba anterior quando o
    # script termina. Uma tela que leva 5s para montar ficava 5s com o painel
    # velho desenhado embaixo do novo — dois paineis na tela ao mesmo tempo.
    # O st.empty() zera aquela posicao no instante em que e criado, entao o
    # conteudo antigo some antes de a tela nova comecar a aparecer.
    espaco = st.empty()
    with espaco.container():
        paginas[escolhido]()


def _render_abas_operacao(usuario_logado):
    """As abas de Operação de quem tem perfil admin.

    MEU DESEMPENHO PRIMEIRO, PARA QUEM É DA EQUIPE (28/10). Ela só existia na
    barra dos colaboradores; quem é da equipe e tem perfil admin (o Luiz)
    caía aqui e entrava no Studio sem a tela dele. A pergunta é a mesma nas
    duas barras: `meu_desempenho.aparece_para`.
    """
    import meu_desempenho as _md_nav
    _meu = ({"🏠 Desempenho": lambda: _abrir('meu_desempenho', 'pagina', usuario_logado)}
            if _md_nav.aparece_para(usuario_logado) else {})
    _navegar({
        **_meu,
        # CONSULTA ANTES DE ESPELHAR (dono, 26/11): o anúncio fez parte da
        # exclusão em massa? Nas DUAS barras, antes da Viabilidade.
        "🔎 Consulta de anúncio":  lambda: _abrir('consulta_anuncio', 'pagina', usuario_logado),
        "Análise de Viabilidade": _render_viabilidade_tab,
        "Triagem":                lambda: _abrir('triagem', 'pagina_triagem', usuario_logado),
        "Palavras-chave":         lambda: _abrir('palavras_chave', 'pagina_palavras_chave', usuario_logado),
        "Título":                 lambda: _abrir('tit_ml', 'pagina_titulo', usuario_logado),
        "Descrição":              lambda: _abrir('descricao', 'pagina_descricao', usuario_logado),
        "Imagem":                 lambda: _abrir('imagem', 'pagina_imagem', usuario_logado),
        "Vídeo":                  lambda: _abrir('video', 'pagina_video', usuario_logado),
        "Calculadora de Preço Mínimo":       _render_analise_venda_tab,
        "Histórico":              atividades.pagina_historico,
        # ESTOQUE PARA A EQUIPE TODA (dono, 11/11): quem empacota e o Renan
        # bipam aqui. A mesma tela de Gestão › Operacional — nas DUAS barras,
        # a de admin e a de colaborador.
        "📦 Estoque":             lambda: _abrir('estoque_tela', 'pagina', usuario_logado),
        "🙋 Abono":               lambda: analise_metas.pagina_pedir_abono(usuario_logado),
    }, "aba")


# ── Abas carregadas SOB DEMANDA ──────────────────────────────────────────────
#
# Os modulos de aba viviam todos no topo do arquivo. Quem abria so o Ponto
# pagava, na primeira carga do processo, o import de Triagem, Imagem, Video,
# Descricao e companhia — e o Railway reinicia o container a cada deploy,
# entao "primeira carga" acontece varias vezes por dia.
#
# Carregado aqui, cada modulo entra quando a aba dele e aberta, e so uma vez:
# `import` acha o modulo ja em sys.modules a partir da segunda. E o mesmo
# padrao que gestao.py ja usava.
#
# O que NAO entrou nisto: auth, placar_core, planilha, presenca, cronometro e
# os params — sao usados fora das abas, no corpo do proprio app.py, e adiar
# import de quem roda sempre so troca o custo de lugar.
def _abrir(modulo, funcao, *args, **kwargs):
    """Importa o modulo da aba na hora de desenhar, e chama a pagina dela.

    O import so custa na PRIMEIRA abertura: da segunda em diante o modulo ja
    esta em sys.modules e `import_module` devolve o que ja existe. O cronometro
    registra esse custo com nome proprio, para a proxima conversa sobre
    lentidao comecar de medicao e nao de palpite.
    """
    import importlib
    import time as _t_abrir
    _t0 = _t_abrir.perf_counter()
    mod = importlib.import_module(modulo)
    _dt = _t_abrir.perf_counter() - _t0
    if _dt > 0.05:          # so o que pesa; import ja carregado e ruido
        try:
            import cronometro as _cr
            _cr.marcar(f"Carregar aba: {modulo}", _dt, "1ª abertura")
        except Exception:
            pass
    # O TEMPO DA PÁGINA (28/12): a linha PASSADA do fim do app.py separa a
    # página do que é comum a todas as abas. Soma o import e o desenho.
    _t1 = _t_abrir.perf_counter()
    try:
        return getattr(mod, funcao)(*args, **kwargs)
    finally:
        try:
            st.session_state[cronometro.CHAVE_PAGINA] = (
                st.session_state.get(cronometro.CHAVE_PAGINA, 0.0) + _t_abrir.perf_counter() - _t1 + _dt)
        except Exception:
            pass


# ── O LUGAR DO CHAT COMECA VAZIO EM TODA PASSADA ──────────────────────────────
#
# `_SLOT_DO_CHAT` e global de MODULO, e modulo sobrevive entre passadas. Sem
# esta linha, o conteiner reservado numa passada com a aba Imagem aberta
# continuaria valendo na passada seguinte — com o colaborador em outra aba, o
# chat seria escrito dentro de um lugar que nao esta mais na tela, e ele
# simplesmente nao apareceria.
#
# Global de modulo e nao `session_state` porque conteiner do Streamlit nao e
# serializavel, e porque ele vale para UMA passada: guardar no estado da
# sessao daria a ele uma vida que ele nao tem.
_mod_imagem_zerar = _sys_app.modules.get("imagem")
if _mod_imagem_zerar is not None:
    try:
        _mod_imagem_zerar.esquecer_slot_do_chat()
    except Exception:
        pass


# ── NAVEGAÇÃO PRINCIPAL ───────────────────────────────────────────────────────

if auth.so_operacional(usuario_logado):
    # ── EXPEDIÇÃO (dono, 17/11): só o Operacional, e mais nada ─────────────
    # Antes do admin: mesmo que alguém ponha o login no ADMINS, ele continua
    # vendo só isto.
    gestao.pagina_operacional(usuario_logado, navegar=_navegar)
elif _eh_admin:
    # ── ADMIN: acordeão Gestão / Indicadores / Operação ───────────────────────
    # A seção ativa vive na URL (?secao=operacao), nao so no session_state.
    # O session_state morre quando o servidor reinicia — e o Railway reinicia a
    # cada deploy. Sem isso, quem estivesse preenchendo algo em Operacao era
    # jogado de volta para Gestao e perdia o formulario inteiro.
    #
    # As seções que ESTE usuário pode abrir. Gestão é planejamento do dinheiro —
    # custo fixo, aporte, meta de gastos — e é só do dono, não de quem tem
    # perfil admin: `eh_gestor` abre para todo mundo que estiver no secret
    # ADMINS, e basta um nome a mais ali para a tela de custo vazar sem que
    # ninguém tenha decidido isso.
    _SECOES = ["indicadores", "operacao"]
    if auth.eh_dono(usuario_logado):
        _SECOES.insert(0, "gestao")
    # ONDE A SESSÃO COMEÇA — E ISSO CUSTAVA 21 SEGUNDOS A TODO MUNDO.
    #
    # Era "indicadores" para todos, e a primeira aba de Indicadores é o Painel
    # de Metas: a tela mais cara do Studio. O cronômetro dela mediu 21,1s em 13
    # chamadas externas, 97% em Trello (15,0s) e RHiD (5,4s). Quem entrava —
    # dono ou colaboradora — pagava isso antes de ver qualquer coisa, todo dia,
    # inclusive quem ia direto para outra tela.
    #
    # Não é otimização: é a porta de entrada. Cada perfil passa a começar onde
    # ele de fato trabalha, e o Painel de Metas continua a um clique.
    #
    #   dono         -> Gestão, que abre na Home (faturamento, lucro, margens)
    #   todo o resto -> Operação, que abre na Análise de Viabilidade
    #
    # O comentário que estava aqui dizia que Gestão ficava de fora do padrão
    # porque ainda estava em branco — "abrir o Studio num aviso de em
    # construção todo dia pareceria defeito". Isso deixou de valer: a Home foi
    # ligada ao Bling e à BASE DE VENDAS e mostra número de verdade.
    _SECAO_PADRAO = "gestao" if auth.eh_dono(usuario_logado) else "operacao"

    if "secao_admin" not in st.session_state:
        _secao_url = str(st.query_params.get("secao", "")).strip().lower()
        # Link antigo: até aqui `secao=gestao` abria o que hoje se chama
        # Indicadores, e o rótulo da aba vinha junto em `aba_g`. Quem tem esse
        # link salvo continua caindo onde sempre caiu — um link que passa a
        # abrir uma tela em branco parece defeito, e ninguém avisa que é
        # renomeação.
        if _secao_url == "gestao" and str(st.query_params.get("aba_g", "")).strip():
            _secao_url = "indicadores"
        st.session_state.secao_admin = (
            _secao_url if _secao_url in _SECOES else _SECAO_PADRAO
        )
    # Perder a permissão (ou nunca ter tido) não pode deixar a sessão presa numa
    # seção que não existe mais para ela.
    if st.session_state.secao_admin not in _SECOES:
        st.session_state.secao_admin = _SECAO_PADRAO

    def _trocar_secao(destino):
        st.session_state.secao_admin = destino
        st.query_params["secao"] = destino
        st.rerun()

    # Mantém a URL em sincronia com a seção atual, inclusive no primeiro render
    if str(st.query_params.get("secao", "")) != st.session_state.secao_admin:
        st.query_params["secao"] = st.session_state.secao_admin

    # Cabeçalhos de seção como botões destacados
    _ROTULOS = {"gestao": "🧭  Gestão", "indicadores": "📊  Indicadores",
                "operacao": "⚙️  Operação"}
    _cols = st.columns(len(_SECOES))
    for _col, _sec in zip(_cols, _SECOES):
        _ativa = st.session_state.secao_admin == _sec
        with _col:
            if st.button(
                _ROTULOS[_sec] + ("  ▾" if _ativa else "  ▸"),
                use_container_width=True,
                key=f"btn_secao_{_sec}",
                type="primary" if _ativa else "secondary",
            ):
                _trocar_secao(_sec)

    _secao = st.session_state.secao_admin
    if _secao == "gestao":
        # Param próprio (`aba_gf`), e não o `aba_g` de Indicadores: as duas
        # seções têm abas de nomes diferentes, e um param só faria cada troca de
        # seção cair na primeira aba da outra.
        # ── A ARVORE DE 30/09, COMO O DONO DESENHOU ──────────────────────
        #
        # Quatro niveis, e ele nomeou cada um: AMBIENTE (estes tres botoes),
        # ABA (esta fileira), SUB-ABA (a de dentro) e PONTINHOS (as bolinhas).
        #
        # O que mudou de ambiente:
        #   Ponto           veio de Indicadores
        #   Administrativo  veio de Indicadores, e passou a se chamar Registros
        #   Financeiro      (o de Indicadores) virou o pontinho «LPV Mensal»
        #                   dentro de Custos fixos — dois «Financeiro» em
        #                   ambientes diferentes e a Forma 5 desta base
        #
        # O que mudou de nivel: Assinaturas, Reserva e Analise de Gargalos
        # eram ABA e viraram pontinho ou sub-aba do Financeiro.
        _abas_gestao = {
            "🏠 Home":        lambda: gestao.pagina_home(usuario_logado),
            # `_navegar` vai de carona: o Financeiro tem abas proprias e usa o
            # mesmo seletor, em vez de uma segunda copia dele la dentro.
            "💼 Financeiro":  lambda: gestao.pagina_financeiro(usuario_logado,
                                                               navegar=_navegar),
            "📦 Operacional": lambda: gestao.pagina_operacional(usuario_logado,
                                                                navegar=_navegar),
            "🕐 Ponto":       lambda: _abrir('relogio_ponto', 'pagina_ponto',
                                             usuario_logado),
        }
        # A Analise de Gargalos mede as pessoas pelo NOME. Medir gente em
        # publico muda o que a gente escreve, e a partir dai o log passa a
        # descrever o que a equipe acha que o chefe quer ler — o dado que a
        # tela existe para produzir morre na origem. Some da barra para quem
        # nao e dono, e a propria pagina recusa por conta propria: esconder a
        # aba sem trancar a porta so troca o cadeado por uma cortina, porque a
        # URL continua levando la.
        # Assinaturas, Reserva e Analise de Gargalos DESCERAM de nivel: as
        # duas primeiras viraram pontinho de «Custos fixos» e a terceira,
        # sub-aba do Financeiro. A trava de acesso continua igual — quem nao
        # e dono nao ve, e cada pagina recusa por conta propria, porque
        # esconder a aba sem trancar a porta so troca o cadeado por cortina.
        if auth.eh_dono(usuario_logado):
            _abas_gestao["🗂️ Registros"] = \
                lambda: _abrir('admin', 'pagina_admin', usuario_logado)
            # DEMANDAS (dono, 28/12) SAIU DO MENU em 29/12 (Processo #): com
            # ela aberta, o clique em «📦 Operacional» trocou a tela no servidor
            # e o navegador do dono continuou mostrando Demandas. Volta quando
            # a causa for achada e o fila.json existir — a página
            # (`demandas_tela.pagina`) continua no repositório.
            # PRODUTOS mudou para dentro da Home (dono, 20/10) — Painel |
            # Visão Geral | Produtos | Histórico, em `gestao`.
            # A VISÃO GERAL mudou para dentro da Home (dono, 19/10: "mova ela
            # para Home") — Painel | Visão Geral | Histórico, em `gestao`.
        _navegar(_abas_gestao, "aba_gf")
    elif _secao == "indicadores":
        if _eh_martinsousa:
            # INDICADORES FICA COM DUAS ABAS, e so.
            #
            # Ponto e Administrativo foram para Gestao; o «Financeiro» daqui
            # virou o pontinho «LPV Mensal» dentro de Custos fixos. Assim o
            # ambiente responde uma pergunta so: como a equipe esta indo.
            _abas_ind = {
                "🏆 Painel de Metas":  lambda: placar.pagina_placar(usuario_logado),
                "📊 Análise de Metas": lambda: analise_metas.pagina_analise_metas(usuario_logado),
            }
            # Administrativo cria, desativa e reseta senha de qualquer pessoa —
            # inclusive a do dono. Some da barra para quem nao e dono, e a
            # propria pagina recusa por conta propria (admin.py): esconder a
            # aba sem trancar a porta so troca o cadeado por uma cortina,
            # porque a URL continua levando la.
            _navegar(_abas_ind, "aba_g")
        else:
            _navegar({
                "🏆 Painel de Metas":  lambda: placar.pagina_placar(usuario_logado),
                "📊 Análise de Metas": lambda: analise_metas.pagina_analise_metas(usuario_logado),
            }, "aba_g")
    else:
        _render_abas_operacao(usuario_logado)

else:
    # ── COLABORADORES: barra única com 11 abas ────────────────────────────────
    _navegar({
        # A PRIMEIRA TELA DE QUEM ENTRA (dono, 24/10): o mês da pessoa, o que
        # puxa a meta dela para baixo e o ponto pendente. Primeira da barra,
        # e por isso a que abre.
        "🏠 Desempenho":           lambda: _abrir('meu_desempenho', 'pagina', usuario_logado),
        # CONSULTA ANTES DE ESPELHAR (dono, 26/11): o anúncio fez parte da
        # exclusão em massa? Nas DUAS barras, antes da Viabilidade.
        "🔎 Consulta de anúncio":  lambda: _abrir('consulta_anuncio', 'pagina', usuario_logado),
        "Análise de Viabilidade": _render_viabilidade_tab,
        "Triagem":                lambda: _abrir('triagem', 'pagina_triagem', usuario_logado),
        "Palavras-chave":         lambda: _abrir('palavras_chave', 'pagina_palavras_chave', usuario_logado),
        "Título":                 lambda: _abrir('tit_ml', 'pagina_titulo', usuario_logado),
        "Descrição":              lambda: _abrir('descricao', 'pagina_descricao', usuario_logado),
        "Imagem":                 lambda: _abrir('imagem', 'pagina_imagem', usuario_logado),
        "Vídeo":                  lambda: _abrir('video', 'pagina_video', usuario_logado),
        "Calculadora de Preço Mínimo":       _render_analise_venda_tab,
        "Histórico":              atividades.pagina_historico,
        "🏆 Painel de Metas":      lambda: placar.pagina_placar(usuario_logado),
        "📊 Análise de Metas":     lambda: analise_metas.pagina_analise_metas(usuario_logado),
        # Estoque para a equipe toda (dono, 11/11) — a mesma da barra de admin.
        "📦 Estoque":              lambda: _abrir('estoque_tela', 'pagina', usuario_logado),
        # Tópico próprio, e não uma aba dentro de Análise de Metas: pedir abono
        # é coisa de quem lembrou de uma hora trabalhada, não de quem está
        # analisando meta. Escondido lá dentro, ninguém achava.
        "🙋 Abono":               lambda: analise_metas.pagina_pedir_abono(usuario_logado),
    }, "aba")


# ── Onde foram os segundos ───────────────────────────────────────────────────
# Depois de a tela inteira ter sido desenhada, para a conta estar fechada.
if auth.eh_gestor(usuario_logado):
    try:
        cronometro.painel()
    except Exception:
        pass


# ── O chat, por ultimo ───────────────────────────────────────────────────────
#
# Continua rodando POR ULTIMO — ele le o que a pagina acabou de escrever, e
# essa ordem e o que faz o resumo bater com a tela.
#
# O QUE MUDOU EM 23/10: ele deixa de ser sempre da barra lateral.
#
# Dono: *"quero que o chat seja central"*, depois de *"O pessoal ainda esta com
# muita dificuldade no Studio, principalmente na criacao das imagens"*. A
# largura explica a dificuldade, medida: a barra lateral tem 284px, e o centro
# da aba Imagem tem 1.228px — 4,3 vezes a mesma conversa.
#
# UM CHAT SO, EM UM LUGAR SO POR PASSADA. A aba Imagem reserva um conteiner
# vazio no meio dela (`imagem.reservar_slot_do_chat`); se ele existe, o chat e
# desenhado ali. Nas outras abas nao existe, e ele volta para a lateral.
# Desenhar nos dois lugares seria o mesmo widget duas vezes na mesma passada —
# o `StreamlitDuplicateElementKey` que ja derrubou a tela de Extratos.
#
# E A FALHA CAI PARA A LATERAL, nunca em chat nenhum: se a aba Imagem quebrou
# antes de reservar o lugar, a conversa continua existindo em algum lugar da
# tela. Chat que desaparece sem explicacao e pior que chat estreito.
# O MODULO SO EXISTE DEPOIS DE A ABA TER SIDO ABERTA — `_abrir` importa na
# hora de desenhar. `sys.modules` e a pergunta certa: um `import imagem` aqui
# carregaria 15 mil linhas em toda passada de toda aba, inclusive das abas de
# gestao que nao tem nada a ver com imagem.
#
# E O `except` NAO PODE SER A REGRA. Se ele engolisse a ausencia do modulo, o
# chat cairia para a lateral SEMPRE e ninguem veria por que — a correcao
# pareceria nao ter subido. Por isso a ausencia e testada, e nao capturada.
_lugar_do_chat = None
_mod_imagem = _sys_app.modules.get("imagem")
if _mod_imagem is not None:
    try:
        _lugar_do_chat = _mod_imagem.slot_do_chat()
    except Exception:
        _lugar_do_chat = None

if _lugar_do_chat is not None:
    with _lugar_do_chat:
        chat_assistente.renderizar_chat(usuario_logado, no_centro=True)
else:
    with st.sidebar:
        chat_assistente.renderizar_chat(usuario_logado)


# ── O medidor: a passada que passou de 1 s, ou mudou de tela sem clique ─────
# Depois do chat, para o tempo ser o da tela inteira — o mesmo relógio do
# `cronometro` (`CHAVE_T0`, zerado no começo da passada).
try:
    import time as _t_med
    _t0_med = st.session_state.get(cronometro.CHAVE_T0)
    _med.fim(st.session_state, st.query_params, usuario_logado,
             (_t_med.perf_counter() - _t0_med) if _t0_med else None)
except Exception:
    pass

# O cronômetro do bipe do Estoque (Triagem, 28/12): a linha BIPE_TEMPO no
# log, com a passada INTEIRA (o chat incluído). Só se o Estoque já foi
# carregado nesta vida do processo: as outras telas não pagam o import.
try:
    _et_crono = _sys_app.modules.get("estoque_tela")
    if _et_crono is not None:
        _et_crono.fechar_cronometro(st.session_state.get(cronometro.CHAVE_T0))
except Exception:
    pass

# A LINHA DE TODA PASSADA, DE TODA ABA (Triagem, 28/12): total, página,
# comum (o que o app.py faz em volta), gatilho e tela. É o mapa da lentidão
# no Studio inteiro, lido no log do Railway — sem dado pessoal.
try:
    import time as _t_pass
    _t0_pass = st.session_state.get(cronometro.CHAVE_T0)
    if _t0_pass:
        _tela_pass = _med.tela(st.query_params, st.session_state)
        print(cronometro.linha_da_passada(
            _t_pass.perf_counter() - _t0_pass, st.session_state.pop(cronometro.CHAVE_PAGINA, 0.0),
            cronometro.gatilho_da_passada(st.session_state, _tela_pass), _tela_pass), flush=True)
except Exception:
    pass


# ── Grava o trabalho no fim de cada passada ──────────────────────────────────
#
# Aqui, e nao no meio: neste ponto o session_state ja tem o resultado do que a
# pessoa acabou de fazer. Compara com o que foi gravado por ultimo e so escreve
# quando mudou — sem isso seria uma escrita em disco a cada clique, inclusive
# nos cliques que nao produzem nada.
try:
    import json as _json_sess
    import rascunho as _rasc_fim
    _foto = _json_sess.dumps(
        {k: st.session_state.get(k) for k in _rasc_fim.CHAVES_TRABALHO},
        default=str, sort_keys=True)
    if st.session_state.get("_trabalho_foto") != _foto:
        st.session_state["_trabalho_foto"] = _foto
        _rasc_fim.salvar_trabalho(usuario_logado, st.session_state)
except Exception:
    pass
