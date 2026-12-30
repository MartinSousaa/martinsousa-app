import streamlit as st
import hashlib
import pandas as pd
from datetime import datetime, timedelta
import time as _time_auth
import gspread
from google.oauth2.service_account import Credentials
import secrets as _secrets

import planilha as _plan
# Nome vindo do ambiente: producao usa o padrao, homologacao usa a copia.
PLANILHA_NOME = _plan.nome()
ABA_USUARIOS = "usuarios"
_TOKEN_TTL_DIAS = 30  # tokens expiram após 30 dias

# Tokens em memória — cache rápido para WebSocket reconnections no mesmo processo.
# Ao iniciar, carregados do Sheets para sobreviver a redeploys do Railway.
_TOKENS: dict = {}
_tokens_sheets_carregados: bool = False
_tokens_sheets_ultimo_erro: float = 0  # evita retry em loop quando Sheets está fora


# ── PERSISTÊNCIA DE TOKENS NO SHEETS ─────────────────────────────────────────

def _crono(rotulo, seg, detalhe=""):
    """Registra quanto custou uma ida a planilha. Nunca derruba a leitura."""
    try:
        import cronometro
        cronometro.marcar(rotulo, seg, detalhe)
    except Exception:
        pass


@st.cache_resource
def _aba_tokens():
    """Acessa (ou cria) a aba de tokens na planilha."""
    # A planilha e aberta uma vez por processo em sheets.py. Aqui cada
    # modulo abria a sua, e abrir por nome custa uma varredura do Drive.
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet("auth_tokens")
    except gspread.exceptions.WorksheetNotFound:
        aba = planilha.add_worksheet(title="auth_tokens", rows=1000, cols=3)
        aba.append_row(["token", "usuario", "criado_em"], value_input_option="RAW")
        return aba


def _garantir_tokens_carregados():
    """Carrega tokens do Sheets para _TOKENS (só uma vez por processo).
    Se o Sheets falhou, retenta após 5 minutos — evita que erro temporário
    bloqueie a reconexão por toda a vida do processo."""
    global _tokens_sheets_carregados, _tokens_sheets_ultimo_erro
    if _tokens_sheets_carregados:
        return
    # Se o Sheets deu erro recentemente, não fica tentando em loop
    if _tokens_sheets_ultimo_erro and _time_auth.time() - _tokens_sheets_ultimo_erro < 300:
        return
    try:
        aba = _aba_tokens()
        registros = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
        limite = datetime.now() - timedelta(days=_TOKEN_TTL_DIAS)
        linhas_expiradas = []
        for i, r in enumerate(registros, start=2):  # linha 1 = cabeçalho
            tok = str(r.get("token", "")).strip()
            usr = str(r.get("usuario", "")).strip()
            criado = str(r.get("criado_em", "")).strip()
            if not tok or not usr:
                continue
            # Verifica TTL — descarta tokens expirados
            try:
                dt = datetime.strptime(criado, "%d/%m/%Y %H:%M")
                if dt < limite:
                    linhas_expiradas.append(i)
                    continue
            except Exception:
                pass  # data inválida — mantém o token
            _TOKENS[tok] = usr
        # Limpa tokens expirados do Sheets (em lote, de baixo pra cima)
        if linhas_expiradas:
            try:
                # UMA requisição para todos (`sheets.apagar_linhas`): uma por
                # linha gastava a cota do Google a cada reinício do Studio.
                import sheets as _sh_tok
                _sh_tok.apagar_linhas(aba, linhas_expiradas)
            except Exception:
                pass
        _tokens_sheets_carregados = True  # só marca sucesso aqui
    except Exception:
        _tokens_sheets_ultimo_erro = _time_auth.time()
        # falha silenciosa — pede login normalmente, retenta em 5 min


def _salvar_token_sheets(token, usuario):
    """Grava novo token no Sheets para sobreviver a redeploys."""
    try:
        aba = _aba_tokens()
        aba.append_row(
            [token, usuario, datetime.now().strftime("%d/%m/%Y %H:%M")],
            value_input_option="RAW",
        )
    except Exception:
        pass  # falha silenciosa — token ainda funciona na sessão atual


def revogar_tokens(login):
    """Apaga os tokens de reconexão de `login`. Quantos apagou.

    Chamado ao DESATIVAR e ao EXCLUIR um usuário. A reconexão pelo link
    (`?_s=`) confia em `_TOKENS` sem reler a aba de usuários — sem isto, quem
    perdeu o acesso continuava entrando pelo favorito por até 30 dias.
    Compara sem caixa, de propósito, para o lado seguro: o login com senha
    distingue "Brumielly" de "brumielly", mas revogar a mais nunca abre
    acesso — no pior caso a pessoa digita a senha de novo.
    """
    alvo = str(login or "").strip().lower()
    if not alvo:
        return 0
    n = 0
    for tok in [t for t, u in _TOKENS.items() if str(u).strip().lower() == alvo]:
        del _TOKENS[tok]
        n += 1
    try:
        aba = _aba_tokens()
        regs = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
        linhas = [i for i, r in enumerate(regs, start=2)
                  if str(r.get("usuario", "")).strip().lower() == alvo]
        # UMA requisição (`sheets.apagar_linhas`): excluir quem logou muitas
        # vezes eram dezenas de gravações seguidas — o 429 de 07/10.
        import sheets as _sh_rev
        _sh_rev.apagar_linhas(aba, linhas)
        n = max(n, len(linhas))
    except Exception:
        pass   # a memória já foi limpa; a planilha some no TTL de 30 dias
    return n


def encerrar_sessao(token):
    """O botão Sair: derruba ESTE token, na memória e na planilha.

    Sem isto o Sair não saía (diagnóstico de 27/10): ele apagava o login da
    sessão, mas o `_s` continuava no endereço e valendo, e a passada seguinte
    (`verificar_login`) logava de volta. Só o token desta aba cai — o de
    outra aba ou outro aparelho continua, para não derrubar quem trabalha.
    """
    tok = str(token or "").strip()
    if not tok:
        return False
    _TOKENS.pop(tok, None)
    try:
        aba = _aba_tokens()
        regs = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
        linhas = [i for i, r in enumerate(regs, start=2)
                  if str(r.get("token", "")).strip() == tok]
        import sheets as _sh_enc
        _sh_enc.apagar_linhas(aba, linhas)
    except Exception:
        pass   # a memória já foi limpa; a planilha some no TTL
    return True


# ── HASH ──────────────────────────────────────────────────────────────────────

def _hash(senha):
    return hashlib.sha256(senha.encode("utf-8")).hexdigest()


# ── SHEETS ────────────────────────────────────────────────────────────────────

# Reutiliza a conexao entre reruns. Sem isso cada chamada refazia
# from_service_account_info + gspread.authorize + open() + worksheet() —
# quatro idas a rede antes de ler o primeiro dado, por modulo, a cada rerun.
def _cliente_sheets():
    """Cliente gspread compartilhado (ver sheets.py).

    Era um bloco proprio de credencial + authorize, identico em nove
    modulos: nove trocas de token por processo, todas no cold start.
    """
    import sheets as _sh
    return _sh.cliente()


@st.cache_resource
def _aba_usuarios():
    """Acessa (ou cria) a aba de usuários na planilha."""
    # A planilha e aberta uma vez por processo em sheets.py. Aqui cada
    # modulo abria a sua, e abrir por nome custa uma varredura do Drive.
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet(ABA_USUARIOS)
    except gspread.exceptions.WorksheetNotFound:
        aba = planilha.add_worksheet(title=ABA_USUARIOS, rows=500, cols=5)
        aba.append_row(
            ["login", "senha_hash", "ativo", "admin", "criado_em"],
            value_input_option="RAW",
        )
        return aba


# Último resultado bem-sucedido da leitura de usuários.
# Serve de rede de segurança: uma falha transitória do Sheets NÃO pode fazer o
# sistema concluir que ninguém é admin — isso trocaria o layout inteiro do app
# embaixo do usuário que está trabalhando.
_ULTIMOS_USUARIOS_OK = {"df": None}


@__import__("pre_leitura").copia(600)
def _carregar_usuarios_sheets():
    """Carrega usuários do Sheets. Cache de 60s para não sobrecarregar a API.

    Em caso de erro devolve a última leitura bem-sucedida em vez de um
    DataFrame vazio. Um vazio faria is_admin() retornar False para todo mundo
    e remontar a navegação no meio da operação.
    """
    try:
        aba = _aba_usuarios()
        import time as _t_crono
        _t0_crono = _t_crono.perf_counter()
        registros = aba.get_all_records(value_render_option="UNFORMATTED_VALUE")
        _crono("Planilha: usuarios", _t_crono.perf_counter() - _t0_crono,
               f"{len(registros)} linhas")
        df = pd.DataFrame(registros)
        if not df.empty:
            df.columns = [str(c).strip().lower() for c in df.columns]
        _ULTIMOS_USUARIOS_OK["df"] = df
        return df
    except Exception:
        anterior = _ULTIMOS_USUARIOS_OK.get("df")
        if anterior is not None:
            return anterior
        return pd.DataFrame()


# ── VERIFICAÇÃO DE CREDENCIAL ─────────────────────────────────────────────────

def _verificar_credencial(login, senha):
    """Verifica o login em duas fontes:
    1. Secrets do Streamlit (texto plano, retrocompatível)
    2. Aba 'usuarios' no Google Sheets (senha com hash SHA-256)
    Retorna (autenticado: bool, fonte: str | None)."""

    # 1. Secrets — usuários originais e admin fallback
    usuarios_secrets = dict(st.secrets.get("usuarios", {}))
    if login in usuarios_secrets:
        return usuarios_secrets[login] == senha, "secrets"

    # 2. Sheets
    df = _carregar_usuarios_sheets()
    if df.empty or "login" not in df.columns:
        return False, None

    ativo_vals = {"sim", "true", "1", "yes", "ativo"}
    mask = (
        df["login"].astype(str) == login
    ) & (
        df.get("ativo", pd.Series(["Sim"] * len(df))).astype(str).str.lower().isin(ativo_vals)
    )
    row = df[mask]
    if row.empty:
        return False, None

    senha_correta = str(row.iloc[0].get("senha_hash", "")) == _hash(senha)
    return senha_correta, "sheets"


# ── VERIFICAÇÃO DE ADMIN ───────────────────────────────────────────────────────

# Quem é admin quando o secret ADMINS não está configurado.
# Só o dono — qualquer outro perfil precisa ser dito em voz alta, no secret
# ADMINS das Variáveis do Railway (a coluna `admin` da planilha não vale mais).
ADMINS_PADRAO = {"martinsousa"}


# LOGIN DE FUNÇÃO, NÃO DE PESSOA (dono, 17/11): «Expedição» vê SÓ o
# Gestão › 📦 Operacional, inteiro. Comparado sem acento e sem maiúscula: o
# Mac manda «ç» decomposto, e «Expedicao» digitado sem cedilha é o mesmo login.
SO_OPERACIONAL = {"expedicao"}


def _login_sem_acento(txt):
    import unicodedata as _ud
    return "".join(c for c in _ud.normalize("NFD", str(txt or ""))
                   if _ud.category(c) != "Mn").strip().lower()


def so_operacional(usuario_logado):
    """Este login vê só o Operacional? Pura."""
    return _login_sem_acento(usuario_logado) in SO_OPERACIONAL


def eh_dono(usuario_logado):
    """O dono do Studio — não é o mesmo que ter perfil admin.

    Serve para o que é só dele ver, como o painel de quem está no Studio agora.
    Um gestor a mais no secret ADMINS ganha as telas de gestão, não a vigilância
    de quem está online.
    """
    return str(usuario_logado or "").strip().lower() in ADMINS_PADRAO


def eh_gestor(usuario_logado):
    """Quem manda: enxerga o desempenho dos outros e entra em Ponto, Financeiro
    e Administrativo.

    Vem do secret ADMINS (ou, sem ele, do dono) — e NUNCA da coluna `admin` da
    planilha. A diferença importa: a coluna é editável pelo próprio Studio, por
    quem já tem acesso ao Administrativo. Se ela concedesse este perfil, quem
    entrasse lá uma vez poderia se promover, e passaria a ver a meta individual
    de cada colega.

    Desde 28/10 `is_admin` responde a mesma coisa: a coluna `admin` da
    planilha deixou de dar perfil a alguém.
    """
    u = str(usuario_logado or "").strip().lower()
    return bool(u) and u in (_admins_configurados() or ADMINS_PADRAO)


def _admins_configurados():
    """Logins com perfil admin, do secret ADMINS. None quando não configurado.

    Formato: ADMINS = "MartinSousa, Renan"
    """
    try:
        bruto = str(st.secrets.get("ADMINS", "") or "").strip()
    except Exception:
        bruto = ""
    if not bruto:
        return None
    return {p.strip().lower() for p in bruto.replace(";", ",").split(",") if p.strip()}


def _calcular_is_admin(usuario_logado):
    """Perfil admin: SÓ quem está no secret ADMINS (sem ele, só o dono).

    Dono, 28/10: "somente eu e o Renan como administradores". A coluna
    `admin` da aba de usuários deixou de valer: ela era editável de dentro do
    próprio Studio, ninguém lembrava por que cada um estava lá (o Luiz foi
    marcado para ver o painel, que hoje todo colaborador vê), e ser admin tira
    a pessoa da barra dela — o Luiz entrou sem "Meu desempenho".

    É a mesma resposta de `eh_gestor`: uma pergunta, um dono. Duas listas de
    administrador passariam a discordar, a questão é só quando.
    """
    return eh_gestor(usuario_logado)


def is_admin(usuario_logado):
    """Perfil admin do usuário, FIXADO na primeira checagem da sessão.

    Por que fixar: o valor decide qual navegação é montada (acordeão
    Gestão/Operação para admin, barra plana para colaborador). Se ele oscilar
    no meio da sessão — por uma falha momentânea do Sheets, por exemplo — o
    Streamlit remonta a árvore de widgets inteira e o usuário perde tudo o que
    estava preenchendo. O perfil só muda ao sair e entrar de novo.
    """
    if not usuario_logado:
        return False
    chave = f"_perfil_admin__{usuario_logado}"
    if chave not in st.session_state:
        st.session_state[chave] = _calcular_is_admin(usuario_logado)
    return st.session_state[chave]


# ── LOGIN ──────────────────────────────────────────────────────────────────────

def _logo_b64():
    """Lê a logo branca (para painel escuro da tela de login)."""
    import os, base64
    # Tenta logo_branco.png primeiro (criado para fundo escuro), depois logo.png como fallback
    for nome in ("logo_branco.png", "logo.png"):
        path = os.path.join(os.path.dirname(__file__), nome)
        if os.path.exists(path):
            with open(path, "rb") as f:
                return base64.b64encode(f.read()).decode()
    return ""


def _bg_b64():
    """Lê o fundo do arquivo bg.jpg (inclua no repositório ao lado de auth.py)."""
    import os, base64
    path = os.path.join(os.path.dirname(__file__), "bg.jpg")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode()
    return ""


def _login_ativo(login):
    """O login ainda pode entrar? Secrets sempre; da planilha, só se existe e
    está ativo.

    Sem isto, desativar ou excluir só valia para o próximo login com senha:
    a sessão aberta continuava, e o link salvo voltava a valer no deploy
    seguinte se a planilha de tokens falhasse ao apagar (revisão de 05/10).
    Planilha sem leitura NÃO tranca ninguém: o erro de rede não pode
    expulsar a equipe no meio do trabalho.
    """
    try:
        if str(login) in dict(st.secrets.get("usuarios", {})):
            return True
    except Exception:
        pass
    df = _carregar_usuarios_sheets()
    if df is None or df.empty or "login" not in df.columns:
        return True
    linha = df[df["login"].astype(str) == str(login)]
    if linha.empty:
        return False
    return (str(linha.iloc[0].get("ativo", "Sim")).strip().lower()
            in {"sim", "true", "1", "yes", "ativo"})


def verificar_login():
    """Tela de login. Verifica Secrets e Sheets. Bloqueia o app até autenticar.
    Retorna o nome do usuário logado."""
    if "usuario_logado" in st.session_state:
        _u = st.session_state["usuario_logado"]
        if _login_ativo(_u):
            return _u
        # Desativado ou excluído com a sessão aberta: sai agora.
        st.session_state.pop("usuario_logado", None)
        try:
            del st.query_params["_s"]
        except Exception:
            pass

    # ── Reconexão automática via token de URL ─────────────────────────────────
    # Se o WebSocket caiu e o Streamlit criou uma nova sessão, o token ainda
    # está na URL. Tenta restaurar sem pedir senha.
    # _garantir_tokens_carregados() busca tokens do Sheets se o container
    # reiniciou (redeploy Railway) e _TOKENS estava vazio.
    _tok = st.query_params.get("_s", "")
    if _tok:
        _garantir_tokens_carregados()
        if _tok in _TOKENS and _login_ativo(_TOKENS[_tok]):
            st.session_state["usuario_logado"] = _TOKENS[_tok]
            return _TOKENS[_tok]

    usuarios_secrets = dict(st.secrets.get("usuarios", {}))
    df_sheets = _carregar_usuarios_sheets()
    tem_alguem = bool(usuarios_secrets) or not df_sheets.empty

    # ── CSS DA TELA DE LOGIN ───────────────────────────────────────────────────
    bg_data = _bg_b64()
    bg_css = (
        f"background-image: url('data:image/jpeg;base64,{bg_data}'); "
        "background-size: cover; background-position: center;"
        if bg_data else
        "background-color: #0d0d0d; "
        "background-image: radial-gradient(circle, rgba(255,255,255,0.08) 1px, transparent 1px); "
        "background-size: 22px 22px;"
    )

    st.markdown(f"""
    <style>

    header[data-testid="stHeader"]  {{ display: none !important; }}
    [data-testid="stSidebar"]        {{ display: none !important; }}
    .stDeployButton                  {{ display: none !important; }}
    #MainMenu                        {{ display: none !important; }}
    footer                           {{ display: none !important; }}
    #stDecoration                    {{ display: none !important; }}

    /* ── TELA INTEIRA: zera TODOS os paddings/margens/backgrounds ── */
    .stApp,
    [data-testid="stAppViewContainer"],
    [data-testid="stAppViewBlockContainer"],
    .main,
    [data-testid="stMain"],
    [data-testid="stMainBlockContainer"],
    .main .block-container {{
        padding: 0 !important;
        margin: 0 !important;
        max-width: 100% !important;
        background-color: #0d0d0d !important;
    }}
    /* Em qualquer tema, o fundo da tela de login é sempre escuro */
    body.tema-claro .stApp,
    body.tema-claro [data-testid="stMain"],
    body.tema-claro [data-testid="stMainBlockContainer"],
    body.tema-claro [data-testid="stAppViewContainer"],
    body.tema-claro .main {{
        background-color: #0d0d0d !important;
    }}

    /* Linha de colunas ocupa a altura toda e não tem gap */
    [data-testid="stHorizontalBlock"] {{
        gap: 0 !important;
        min-height: 100vh !important;
        align-items: stretch !important;
        padding: 0 !important;
        margin: 0 !important;
    }}

    /* Cada coluna ocupa altura total */
    [data-testid="stColumn"] {{
        min-height: 100vh !important;
        padding: 0 !important;
    }}

    /* ── PAINEL ESQUERDO: imagem de fundo ── */
    [data-testid="stColumn"]:first-child > div {{
        {bg_css}
        min-height: 100vh !important;
        display: flex !important;
        flex-direction: column !important;
        align-items: center !important;
        justify-content: center !important;
        padding: 60px 40px;
    }}

    /* ── PAINEL DIREITO: sempre escuro ── */
    [data-testid="stColumn"]:last-child > div {{
        background-color: #111111 !important;
        min-height: 100vh !important;
        display: flex !important;
        flex-direction: column !important;
        align-items: center !important;
        justify-content: center !important;
        padding: 60px 52px;
    }}

    /* Conteúdo interno das colunas centralizado */
    [data-testid="stColumn"] > div > div[data-testid="stVerticalBlock"] {{
        display: flex !important;
        flex-direction: column !important;
        align-items: center !important;
        justify-content: center !important;
        flex: 1 !important;
        width: 100% !important;
    }}

    /* ── PAINEL DIREITO: força texto claro em qualquer tema ──────────────── */
    /* Anula o CSS global que força texto escuro no tema claro                */
    [data-testid="stColumn"]:last-child *,
    body.tema-claro [data-testid="stColumn"]:last-child,
    body.tema-claro [data-testid="stColumn"]:last-child * {{
        color: #f0f0f0 !important;
    }}

    /* ── INPUTS: sempre escuros no painel de login ── */
    [data-testid="stColumn"]:last-child .stTextInput input,
    body.tema-claro [data-testid="stColumn"]:last-child .stTextInput input,
    body.tema-claro [data-testid="stColumn"]:last-child [data-baseweb="input"] input {{
        background-color: #1c1c1c !important;
        border: 1px solid #2e2e2e !important;
        color: #f0f0f0 !important;
        font-family: Arial, sans-serif !important;
        border-radius: 6px !important;
        padding: 10px 14px !important;
        box-shadow: none !important;
        height: 46px !important;
        min-height: 46px !important;
    }}
    [data-testid="stColumn"]:last-child .stTextInput input:focus,
    body.tema-claro [data-testid="stColumn"]:last-child .stTextInput input:focus {{
        border-color: #555 !important;
        box-shadow: 0 0 0 2px rgba(255,255,255,0.06) !important;
    }}

    /* Labels dos inputs: cinza suave */
    [data-testid="stColumn"]:last-child .stTextInput label,
    [data-testid="stColumn"]:last-child [data-testid="stWidgetLabel"] p,
    body.tema-claro [data-testid="stColumn"]:last-child .stTextInput label,
    body.tema-claro [data-testid="stColumn"]:last-child [data-testid="stWidgetLabel"] p,
    body.tema-claro [data-testid="stColumn"]:last-child [data-testid="stWidgetLabel"] * {{
        color: #888 !important;
        font-family: Arial, sans-serif !important;
        font-size: 12px !important;
        letter-spacing: 0.5px;
    }}

    /* ── BOTÃO ENTRAR ── */
    .stFormSubmitButton button {{
        background-color: #C0392B !important;
        color: #fff !important;
        border: none !important;
        font-family: Arial, sans-serif !important;
        font-weight: 600 !important;
        font-size: 14px !important;
        letter-spacing: 1px !important;
        border-radius: 6px !important;
        height: 46px !important;
        margin-top: 8px;
        transition: background 0.2s;
    }}
    .stFormSubmitButton button:hover {{
        background-color: #A93226 !important;
    }}

    /* ── MOBILE: esconde painel da imagem, login ocupa tela toda ── */
    @media screen and (max-width: 768px) {{
        [data-testid="stColumn"]:first-child {{
            display: none !important;
        }}
        [data-testid="stColumn"]:last-child {{
            width: 100% !important;
            min-width: 100% !important;
            flex: none !important;
        }}
        [data-testid="stColumn"]:last-child > div {{
            background-image: linear-gradient(rgba(0,0,0,0.72), rgba(0,0,0,0.72)),
                              url('data:image/jpeg;base64,{bg_data}') !important;
            background-size: cover !important;
            background-position: center !important;
            padding: 60px 28px !important;
        }}
        [data-testid="stColumn"]:last-child .stTextInput input,
        body.tema-claro [data-testid="stColumn"]:last-child .stTextInput input {{
            font-size: 16px !important;
            background-color: rgba(30,30,30,0.9) !important;
        }}
    }}
    </style>
    """, unsafe_allow_html=True)

    col_left, col_right = st.columns([3, 2])

    # ── PAINEL ESQUERDO ────────────────────────────────────────────────────────
    with col_left:
        st.markdown("""
        <div style="
            text-align: center;
            font-family: Arial, sans-serif;
            font-size: 10px;
            letter-spacing: 4px;
            color: rgba(255,255,255,0.3);
            text-transform: uppercase;
            margin-top: auto;
            padding-top: 80vh;
        ">v17.0 · MS Studio</div>
        """, unsafe_allow_html=True)

    # ── PAINEL DIREITO ─────────────────────────────────────────────────────────
    with col_right:
        logo_b64 = _logo_b64()
        logo_html = (
            f'<img src="data:image/png;base64,{logo_b64}" '
            f'style="width:320px; max-width:85%; display:block; margin:0 auto 28px;" alt="MS Studio"/>'
            if logo_b64 else
            '<div style="font-family:Georgia,serif;font-size:72px;color:#fff;letter-spacing:-2px;text-align:center;margin-bottom:20px;">MS</div>'
        )
        st.markdown(f"""
        <div style="width:100%; max-width:380px; margin:0 auto 24px; text-align:center;">
            {logo_html}
            <div style="
                font-family: Georgia, 'Times New Roman', serif;
                font-size: 28px;
                font-weight: 400;
                color: #ffffff;
                letter-spacing: 2px;
                margin-bottom: 8px;
            ">MS Studio</div>
            <div style="
                font-family: Arial, sans-serif;
                font-size: 13px;
                color: #cccccc;
                letter-spacing: 0.5px;
            ">Conecte-se para continuar</div>
        </div>
        """, unsafe_allow_html=True)

        if not tem_alguem:
            st.warning(
                "Nenhum usuário configurado ainda. "
                "Adicione pelo menos um usuário no bloco [usuarios] das Secrets do Streamlit."
            )
            st.stop()

        with st.form("login_form"):
            login = st.text_input("Usuário")
            senha = st.text_input("Senha", type="password")
            entrar = st.form_submit_button("ENTRAR", use_container_width=True)

    if entrar:
        ok, _ = _verificar_credencial(login, senha)
        if ok:
            st.session_state["usuario_logado"] = login
            # Gera token de reconexão: fica na URL (WebSocket reconnect) e no Sheets (redeploy)
            _tok = _secrets.token_hex(24)
            _TOKENS[_tok] = login
            _salvar_token_sheets(_tok, login)  # persiste no Sheets para sobreviver a redeploys
            st.query_params["_s"] = _tok
            _carregar_usuarios_sheets.clear()
            st.rerun()
        else:
            with col_right:
                st.error("Usuário ou senha incorretos.")

    st.stop()


# ── Conferência ──────────────────────────────────────────────────────────────
# `python3 auth.py`. Este arquivo não tinha auto-teste, e a varredura das seis
# Formas apontou `_salvar_token_sheets` em 28/09: ela engole a própria exceção.
#
# O `except: pass` ali é DE PROPÓSITO e continua — o token funciona na sessão
# atual mesmo sem persistir, e travar o login por causa da planilha seria pior.
# O que faltava era guarda de CONTEÚDO: ninguém conferia O QUE é escrito.
#
# E o que importa não é "escreveu": é que a ESCRITA e a LEITURA concordem.
# O formato da data aparece duas vezes neste arquivo — `strftime` ao gravar e
# `strptime` ao ler. Se um mudar sozinho, o token passa a expirar na hora (ou
# a nunca expirar), sem erro nenhum na tela. Um nome, uma resposta.
if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    import inspect as _insp_au

    _linhas_tok = []

    class _AbaTokFalsa:
        """Só a planilha é trocada. `_salvar_token_sheets` roda inteira."""

        def append_row(self, linha, **kw):
            _linhas_tok.append(list(linha))

    _real = _aba_tokens
    _aba_tokens = lambda: _AbaTokFalsa()      # noqa: E731 — duplo do I/O
    try:
        _salvar_token_sheets("tok-abc", "myrelladesouza")
    finally:
        _aba_tokens = _real

    ok("a linha do token é gravada", len(_linhas_tok) == 1)
    _l = _linhas_tok[0] if _linhas_tok else ["", "", ""]
    ok("com três colunas: token, usuario, criado_em", len(_l) == 3)
    ok("o token vai na primeira", _l[0] == "tok-abc")
    ok("o usuário na segunda", _l[1] == "myrelladesouza")

    # A DATA GRAVADA TEM DE SER LEGÍVEL PELA PRÓPRIA LEITURA.
    #
    # Esta é a asserção que importa: ela liga os dois literais de formato.
    # Trocar um sozinho deixa de compilar aqui, e não em produção três
    # semanas depois com o colaborador sendo deslogado sem explicação.
    from datetime import datetime as _dt_au
    try:
        _dt_au.strptime(_l[2], "%d/%m/%Y %H:%M")
        _legivel = True
    except (ValueError, TypeError):
        _legivel = False
    ok("e a data gravada é lida de volta pelo mesmo formato", _legivel)

    # OS DOIS LADOS CITAM O MESMO FORMATO, e isso se confere no código: a
    # asserção acima passaria se AMBOS mudassem juntos para um formato torto.
    _fmt = "%d/%m/%Y %H:%M"
    _c_grava = _insp_au.getsource(_salvar_token_sheets)
    _c_le = _insp_au.getsource(_garantir_tokens_carregados)
    ok("o formato da escrita é o de sempre", _fmt in _c_grava)
    ok("e o da leitura é o mesmo", _fmt in _c_le)

    # O SAIR SAI (27/10): o token desta aba cai na memória e na planilha;
    # o de outra aba do mesmo usuário continua valendo.
    _apagadas = []

    class _AbaTokLista:
        def get_all_records(self, **kw):
            return [{"token": "tok-a", "usuario": "leo"}, {"token": "tok-b", "usuario": "leo"}]
    import sheets as _sh_au
    _real_ap, _real_aba = _sh_au.apagar_linhas, _aba_tokens
    _sh_au.apagar_linhas = lambda aba, linhas: _apagadas.extend(linhas)
    _aba_tokens = lambda: _AbaTokLista()      # noqa: E731 — duplo do I/O
    _TOKENS.update({"tok-a": "leo", "tok-b": "leo"})
    try:
        encerrar_sessao("tok-a")
    finally:
        _sh_au.apagar_linhas, _aba_tokens = _real_ap, _real_aba
    ok("sair: o token desta aba cai na memória e na planilha (linha 2)",
       "tok-a" not in _TOKENS and _apagadas == [2])
    ok("sair: o token de outra aba do mesmo usuário continua", _TOKENS.get("tok-b") == "leo")
    _TOKENS.pop("tok-b", None)
    ok("sair: o botão do app chama o encerramento e tira o _s do endereço",
       "auth.encerrar_sessao(" in open("app.py", encoding="utf-8").read()
       and 'del st.query_params["_s"]' in open("app.py", encoding="utf-8").read())

    # PLANILHA FORA DO AR não pode derrubar o login — o `except` é
    # deliberado, e esta guarda existe para vigiar o conteúdo, não para
    # transformar a falha em erro de tela.
    class _AbaTokMorta:
        def append_row(self, *a, **kw):
            raise RuntimeError("sem rede")

    _real2 = _aba_tokens
    _aba_tokens = lambda: _AbaTokMorta()      # noqa: E731
    try:
        _salvar_token_sheets("x", "y")
        ok("planilha fora do ar não levanta exceção", True)
    except Exception:
        ok("planilha fora do ar não levanta exceção", False)
    finally:
        _aba_tokens = _real2

    # REVOGAR: usuario desativado ou excluido NAO entra mais pelo link salvo.
    # A reconexao (`?_s=`) so olha `_TOKENS`, e nao a aba de usuarios: sem
    # revogar, "Desativar acesso" deixava a pessoa entrar pelo favorito.
    class _AbaTokLista:
        def __init__(self):
            self.linhas = [["token", "usuario", "criado_em"],
                           ["t1", "brumielly", "01/10/2026 10:00"],
                           ["t2", "luiz", "01/10/2026 10:00"],
                           ["t3", "Brumielly", "02/10/2026 10:00"]]

        def get_all_records(self, **kw):
            return [dict(zip(self.linhas[0], l)) for l in self.linhas[1:]]

        def delete_rows(self, i):
            del self.linhas[i - 1]

    _aba_lista = _AbaTokLista()
    _real3 = _aba_tokens
    _aba_tokens = lambda: _aba_lista          # noqa: E731
    _TOKENS.clear()
    _TOKENS.update({"t1": "brumielly", "t2": "luiz", "t3": "Brumielly"})
    try:
        _n_rev = revogar_tokens("Brumielly")
    finally:
        _aba_tokens = _real3
    ok("revogar tira os tokens da pessoa da memoria (sem olhar a caixa)",
       "t1" not in _TOKENS and "t3" not in _TOKENS)
    ok("e da planilha, para nao voltarem no proximo deploy",
       [l[0] for l in _aba_lista.linhas[1:]] == ["t2"])
    ok("o token de outra pessoa fica", _TOKENS.get("t2") == "luiz")
    ok("e devolve quantos revogou", _n_rev == 2)
    _TOKENS.clear()

    # QUEM FOI DESATIVADO OU EXCLUÍDO NÃO CONTINUA DENTRO. O `df` tem a forma
    # de `_carregar_usuarios_sheets` (colunas da aba `usuarios`).
    import pandas as _pd_au
    _real_us = _carregar_usuarios_sheets
    _carregar_usuarios_sheets = lambda: _pd_au.DataFrame(   # noqa: E731
        [{"login": "Luiz", "ativo": "Sim"}, {"login": "Brumielly", "ativo": "Não"}])
    try:
        ok("ativo entra", _login_ativo("Luiz") is True)
        ok("desativado não entra (nem pela sessão aberta, nem pelo link)",
           _login_ativo("Brumielly") is False)
        ok("excluído não entra", _login_ativo("Fantasma") is False)
        _carregar_usuarios_sheets = lambda: _pd_au.DataFrame()  # noqa: E731
        ok("planilha sem leitura não tranca ninguém", _login_ativo("Luiz") is True)
    finally:
        _carregar_usuarios_sheets = _real_us
    _src_vl = _insp_au.getsource(verificar_login)
    ok("a sessão aberta e o link salvo passam pela mesma conferência",
       _src_vl.count("_login_ativo(") >= 2)

    # SÓ O SECRET ADMINS DÁ PERFIL (dono, 28/10: "somente eu e o Renan").
    # A planilha diz que o Luiz é admin — a coluna antiga, marcada para ele
    # ver o painel —, e isso não pode mais tirá-lo da barra dele.
    import pandas as _pd_adm
    _g_adm = (globals()["_admins_configurados"], globals()["_carregar_usuarios_sheets"])
    globals()["_admins_configurados"] = lambda: {"martinsousa", "renan"}
    globals()["_carregar_usuarios_sheets"] = lambda: _pd_adm.DataFrame(
        [{"login": "Luiz", "ativo": "Sim", "admin": "Sim"},
         {"login": "Renan", "ativo": "Sim", "admin": "Não"}])
    try:
        ok("admin: a coluna 'admin' da planilha não promove ninguém",
           _calcular_is_admin("Luiz") is False)
        ok("admin: quem está no ADMINS é admin, diga a planilha o que disser",
           _calcular_is_admin("Renan") is True and _calcular_is_admin("MartinSousa") is True)
        ok("admin e gestor são a mesma resposta (eh_gestor), uma lista só",
           all(_calcular_is_admin(x) == eh_gestor(x) for x in ("Luiz", "Renan", "MartinSousa", "")))
    finally:
        globals()["_admins_configurados"], globals()["_carregar_usuarios_sheets"] = _g_adm

    # EXPEDIÇÃO (dono, 17/11): o login como a pessoa digita — com e sem
    # cedilha, maiúscula, e o «ç» decomposto que o Mac manda.
    import unicodedata as _ud_t
    ok("_login_sem_acento: tira acento, espaço e maiúscula",
       _login_sem_acento(" Expedição ") == "expedicao" and _login_sem_acento(None) == "")
    ok("so_operacional: «Expedição» em todas as grafias; dono e equipe não",
       all(so_operacional(x) for x in ("Expedição", "expedicao", " EXPEDIÇÃO ",
                                        _ud_t.normalize("NFD", "Expedição")))
       and not any(so_operacional(x) for x in ("MartinSousa", "Renan", "", None, "Expedição 2")))
    # E o app desvia ANTES do admin: por AST, o `if` da navegação principal
    # pergunta so_operacional primeiro e só desenha o Operacional.
    import ast as _ast_ex, pathlib as _pl_ex
    _ifs = [n for n in _ast_ex.parse(_pl_ex.Path(__file__).with_name("app.py").read_text()).body
            if isinstance(n, _ast_ex.If) and "so_operacional" in _ast_ex.unparse(n.test)]
    ok("app: a navegação de Expedição vem antes do admin e só chama pagina_operacional",
       len(_ifs) == 1 and [_ast_ex.unparse(x) for x in _ifs[0].body]
       == ["gestao.pagina_operacional(usuario_logado, navegar=_navegar)"]
       and "_eh_admin" in _ast_ex.unparse(_ifs[0].orelse[0].test))

    print("\nfalhas:", falhas)
    # O CÓDIGO DE SAÍDA (27/10). Sem ele este auto-teste imprimia FALHA e
    # saía 0: a conferência e o `checar_mutacao` leem o código, e viam verde.
    # Foi a guarda do Sair que mostrou — ficou verde com o defeito de volta.
    import sys as _sys_saida
    _sys_saida.exit(1 if falhas else 0)
