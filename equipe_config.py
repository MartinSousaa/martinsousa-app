"""Quem faz parte da equipe medida pelo painel.

Por que este módulo existe
--------------------------
A lista de colaboradores vivia escrita no código. Cada contratação exigia uma
alteração de código para a pessoa aparecer nas metas, no placar e na ociosidade —
e, até isso acontecer, o trabalho dela simplesmente não era contado.

Aqui a lista vive numa aba da planilha e é editável pelo gestor. O código
continua com a equipe de origem como reserva: planilha fora do ar não esvazia o
painel.

Campos por pessoa:
  username_trello — o @ exato como aparece no Trello (é a chave de tudo)
  nome            — como o painel mostra
  nome_rhid       — primeiro nome como está cadastrado no relógio de ponto
  ativo           — "não" tira a pessoa das medições sem apagar o histórico
  bate_ponto      — "não" para quem não usa o relógio (ver abaixo)

Sobre bate_ponto
----------------
Nem todo mundo da equipe bate ponto. Sem esse campo, as telas de Ponto tratavam
quem não usa o relógio igual a quem faltou: o Resumo por Colaborador dava "0% de
desempenho" e o Status Hoje pintava "Não registrado" em vermelho. Quem bate o
olho lê "essa pessoa rendeu zero" — e isso vira conversa de avaliação em cima de
um número que nunca existiu.
"""

import streamlit as st

import planilha as _plan
# Nome vindo do ambiente: producao usa o padrao, homologacao usa a copia.
PLANILHA_NOME = _plan.nome()
ABA_NOME = "equipe"
COLUNAS = ["username_trello", "nome", "nome_rhid", "ativo", "bate_ponto",
           "colunas_funcao", "almoco_inicio", "almoco_fim"]


def _crono(rotulo, seg, detalhe=""):
    """Registra quanto custou uma ida a planilha. Nunca derruba a leitura."""
    try:
        import cronometro
        cronometro.marcar(rotulo, seg, detalhe)
    except Exception:
        pass


@st.cache_resource
def _aba():
    # A planilha e aberta uma vez por processo em sheets.py. Aqui cada
    # modulo abria a sua, e abrir por nome custa uma varredura do Drive.
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet(ABA_NOME)
    except Exception:
        aba = planilha.add_worksheet(title=ABA_NOME, rows=100, cols=len(COLUNAS))
        aba.append_row(COLUNAS, value_input_option="RAW")
        return aba


def _hora(texto):
    """'12:30' -> time(12, 30). None quando vazio ou ilegível.

    None e não um padrão: horário de almoço em branco quer dizer "usa o da
    casa", e escrever 13h30 aqui esconderia a diferença entre quem tem horário
    próprio e quem nunca preencheu.
    """
    from datetime import time as _time
    t = str(texto or "").strip()
    if not t or ":" not in t:
        return None
    try:
        h, m = t.split(":")[:2]
        h, m = int(h), int(m)
    except (TypeError, ValueError):
        return None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return _time(h, m)


@__import__("pre_leitura").copia(600)
def almocos():
    """{username: (inicio, fim)} para quem tem horário de almoço próprio.

    O almoço NÃO é o mesmo para todo mundo: 12h–13h, 12h30–13h30 e 13h30–14h30
    convivem no mesmo time. Escrito no código, cada troca de escala viraria
    deploy — e um nome faltando ali é uma pessoa com o almoço contado como
    trabalho, em silêncio.

    Só entra o par completo: início sem fim (ou o contrário) é cadastro pela
    metade, e meia janela é pior que nenhuma.
    """
    try:
        registros = _aba().get_all_records()
    except Exception:
        return {}
    fora = {}
    for linha in registros:
        user = str(linha.get("username_trello", "")).strip()
        if not user or str(linha.get("ativo", "")).strip().lower() == "não":
            continue
        ini = _hora(linha.get("almoco_inicio"))
        fim = _hora(linha.get("almoco_fim"))
        if ini and fim and fim > ini:
            fora[user] = (ini, fim)
    return fora


@__import__("pre_leitura").copia(600)
def carregar():
    """({username: nome}, {primeiro_nome_rhid: username}).

    Só pessoas com `ativo` diferente de "não". Vazio em qualquer falha — quem
    chama cai na equipe de origem.
    """
    try:
        import time as _t_crono
        _t0_crono = _t_crono.perf_counter()
        registros = _aba().get_all_records()
        _crono("Planilha: equipe", _t_crono.perf_counter() - _t0_crono,
               f"{len(registros)} linhas")
    except Exception:
        return {}, {}

    membros, mapa_rhid = {}, {}
    for linha in registros:
        user = str(linha.get("username_trello", "")).strip()
        nome = str(linha.get("nome", "")).strip()
        if not user or not nome:
            continue
        if str(linha.get("ativo", "sim")).strip().lower() in ("não", "nao", "0", "false"):
            continue
        membros[user] = nome
        rhid = str(linha.get("nome_rhid", "") or nome).strip().lower().split()[0]
        if rhid:
            mapa_rhid[rhid] = user
    return membros, mapa_rhid


def salvar(username_trello, nome, nome_rhid="", ativo=True, bate_ponto=True,
           colunas_funcao="", almoco_inicio="", almoco_fim=""):
    """Grava ou atualiza uma pessoa."""
    aba = _aba()
    _garantir_colunas(aba)
    linha = [str(username_trello).strip(), str(nome).strip(),
             str(nome_rhid).strip(), "sim" if ativo else "não",
             "sim" if bate_ponto else "não", str(colunas_funcao or "").strip(),
             str(almoco_inicio or "").strip(), str(almoco_fim or "").strip()]
    try:
        celula = aba.find(str(username_trello).strip(), in_column=1)
    except Exception:
        celula = None
    if celula:
        # O intervalo acompanha COLUNAS. Escrito a mao ("A:F"), uma coluna nova
        # ficaria de fora da gravacao sem erro nenhum — o campo some na volta e
        # ninguem sabe por que.
        _fim = chr(ord("A") + len(COLUNAS) - 1)
        aba.update(f"A{celula.row}:{_fim}{celula.row}", [linha],
                   value_input_option="RAW")
    else:
        aba.append_row(linha, value_input_option="RAW")
    carregar.clear()
    nao_batem.clear()
    colunas_da_funcao.clear()
    almocos.clear()
    ficha.clear()


@__import__("pre_leitura").copia(600)
def ficha(username_trello):
    """Todos os campos de uma pessoa. {} quando não existe.

    Existe porque a tela de cadastro só sabia CRIAR. Quem digitasse o nome
    errado — "BruMielly" no lugar de "Brunielly" — não tinha como corrigir:
    criava outro e ficava com dois. Para editar, primeiro é preciso ler o que
    está lá.
    """
    alvo = str(username_trello or "").strip().lower()
    if not alvo:
        return {}
    try:
        registros = _aba().get_all_records()
    except Exception:
        return {}
    for linha in registros:
        if str(linha.get("username_trello", "")).strip().lower() == alvo:
            return {c: str(linha.get(c, "") or "").strip() for c in COLUNAS}
    return {}


def remover(username_trello):
    """Apaga a linha da pessoa. (ok, mensagem).

    Apagar e não desativar: `ativo=não` serve para quem saiu e cujo histórico
    precisa continuar de pé. Linha criada por erro de digitação não tem
    histórico nenhum — ela só suja a lista e dá duas respostas para a mesma
    pessoa.
    """
    alvo = str(username_trello or "").strip()
    if not alvo:
        return False, "Sem username para remover."
    try:
        aba = _aba()
        celula = aba.find(alvo, in_column=1)
        if not celula:
            return False, f"Não achei `{alvo}` na planilha."
        aba.delete_rows(celula.row)
    except Exception as e:
        return False, f"Não consegui remover: {str(e)[:150]}"
    carregar.clear()
    nao_batem.clear()
    colunas_da_funcao.clear()
    almocos.clear()
    ficha.clear()
    return True, f"{alvo} removido da equipe medida."


def _garantir_colunas(aba):
    """Acrescenta ao cabeçalho as colunas que ainda não existem.

    A aba foi criada com quatro colunas. Sem isto, bate_ponto iria para uma
    coluna sem nome e ninguém conseguiria ler de volta — foi o que aconteceu com
    foto_drive_id na aba de triagem.
    """
    try:
        cabecalho = aba.row_values(1)
        for col in COLUNAS:
            if col not in cabecalho:
                aba.add_cols(1)
                aba.update_cell(1, len(cabecalho) + 1, col)
                cabecalho.append(col)
    except Exception:
        pass


@__import__("pre_leitura").copia(600)
def nao_batem():
    """Usernames de quem NÃO bate ponto.

    Ausente ou vazio conta como "bate" — a coluna é nova, e o padrão tem que ser
    o comportamento de antes para ninguém sumir das telas de ponto sem querer.
    """
    try:
        registros = _aba().get_all_records()
    except Exception:
        return set()
    fora = set()
    for linha in registros:
        user = str(linha.get("username_trello", "")).strip()
        marca = str(linha.get("bate_ponto", "")).strip().lower()
        if user and marca in ("não", "nao", "0", "false", "n"):
            fora.add(user)
    return fora


@__import__("pre_leitura").copia(600)
def colunas_da_funcao(username=None):
    """Colunas do Trello que sao da funcao de cada pessoa.

    Sem username devolve {usuario: [prefixo, ...]}; com username, a lista dela.
    Pessoa sem nada cadastrado devolve lista vazia, e isso quer dizer SEM
    RESTRICAO — nada e marcado na tela. Marcar por omissao acusaria todo mundo
    no dia em que o campo fosse criado.

    O valor e uma lista separada por ponto e virgula, comparada por prefixo:
    "CRIATIVO VÍDEO" pega "CRIATIVO VÍDEO (80)" mesmo se o numero mudar.
    """
    mapa = {}
    try:
        registros = _aba().get_all_records()
    except Exception:
        registros = []
    for linha in registros:
        u = str(linha.get("username_trello", "")).strip().lower()
        if not u:
            continue
        bruto = str(linha.get("colunas_funcao", "") or "").strip()
        mapa[u] = [p.strip() for p in bruto.split(";") if p.strip()]
    if username is not None:
        return mapa.get(str(username).strip().lower(), [])
    return mapa


# ── Conferência ──────────────────────────────────────────────────────────────
# `python3 equipe_config.py`. Este arquivo não tinha auto-teste, e a varredura
# das seis Formas apontou `_garantir_colunas` em 28/09: ela engole a própria
# exceção e não avisa ninguém.
#
# O DEFEITO QUE ELA IMPEDE está escrito no docstring da própria função: sem a
# coluna no cabeçalho, `bate_ponto` vai para uma coluna SEM NOME e ninguém
# consegue ler de volta — foi o que aconteceu com `foto_drive_id` na aba de
# triagem. A falha é silenciosa dos dois lados: nada explode na hora, e o dado
# some na leitura.
#
# Guarda de CONTEÚDO, e não de execução: "não explodiu" não vê coluna faltando.
if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    class _AbaFalsa:
        """Só a planilha é trocada. `_garantir_colunas` roda inteira."""

        def __init__(self, cabecalho):
            self.cabecalho = list(cabecalho)
            self.escritas = []
            self.cols_add = 0

        def row_values(self, _n):
            return list(self.cabecalho)

        def add_cols(self, n):
            self.cols_add += n

        def update_cell(self, linha, col, valor):
            self.escritas.append((linha, col, valor))
            while len(self.cabecalho) < col:
                self.cabecalho.append("")
            self.cabecalho[col - 1] = valor

    # ABA NOVA, COM AS QUATRO ORIGINAIS: as que faltam têm de ser escritas.
    _ab = _AbaFalsa(COLUNAS[:4])
    _garantir_colunas(_ab)
    _faltavam = COLUNAS[4:]
    ok("as colunas que faltavam foram escritas",
       [v for _l, _c, v in _ab.escritas] == _faltavam)
    ok("e o cabeçalho ficou completo, na ordem",
       _ab.cabecalho == list(COLUNAS))
    # `bate_ponto` É A QUE DECIDE quem aparece na tela de ponto. Se ela some,
    # o Studio lê vazio e o colaborador some — está no docstring da função.
    ok("`bate_ponto` está entre as escritas",
       "bate_ponto" in [v for _l, _c, v in _ab.escritas])
    # UMA COLUNA POR VEZ: `add_cols` tem de acompanhar as escritas, senão a
    # célula cai fora da planilha.
    ok("uma coluna criada para cada escrita",
       _ab.cols_add == len(_faltavam))

    # ABA COMPLETA NÃO É TOCADA: escrever de novo renomearia o que já existe.
    _ab2 = _AbaFalsa(COLUNAS)
    _garantir_colunas(_ab2)
    ok("aba completa não é tocada", _ab2.escritas == [] and _ab2.cols_add == 0)

    # ABA VAZIA ganha todas.
    _ab3 = _AbaFalsa([])
    _garantir_colunas(_ab3)
    ok("aba vazia ganha todas as colunas",
       [v for _l, _c, v in _ab3.escritas] == list(COLUNAS))

    # PLANILHA FORA DO AR não pode derrubar a tela — o `except` é de
    # propósito. O que não pode é a falha passar sem ninguém notar; por isso
    # esta guarda existe, e não porque o `except` esteja errado.
    class _AbaMorta:
        def row_values(self, _n):
            raise RuntimeError("sem rede")

    try:
        _garantir_colunas(_AbaMorta())
        ok("planilha fora do ar não levanta exceção", True)
    except Exception as _e:
        ok("planilha fora do ar não levanta exceção", False)

    # ── `colunas_da_funcao`, lida por quem marca a tela de gargalos ─────
    #
    # O quarto verificador cobrou: ela tem leitor fora deste arquivo e nao
    # tinha guarda. O docstring dela diz a regra que importa — pessoa SEM
    # nada cadastrado significa SEM RESTRICAO, e nao "restrita a nada".
    # Marcar por omissao acusaria todo mundo no dia em que o campo nascesse.
    class _AbaEquipe:
        def __init__(self, regs):
            self.regs = regs

        def get_all_records(self):
            return list(self.regs)

    _real_aba = _aba
    _aba = lambda: _AbaEquipe([                      # noqa: E731 — duplo do I/O
        {"username_trello": "myrelladesouza",
         "colunas_funcao": "CRIATIVO VÍDEO; DEMANDA BLING"},
        {"username_trello": "beatriz51", "colunas_funcao": ""},
    ])
    try:
        try:
            colunas_da_funcao.clear()
        except Exception:
            pass
        _mapa = colunas_da_funcao()
        ok("o mapa traz a lista de quem tem cadastro",
           _mapa.get("myrelladesouza") == ["CRIATIVO VÍDEO", "DEMANDA BLING"])
        # SEM CADASTRO E LISTA VAZIA, que na tela quer dizer SEM RESTRICAO.
        ok("quem nao tem cadastro vem com lista vazia",
           _mapa.get("beatriz51") == [])
        ok("com username devolve so a lista dela",
           colunas_da_funcao("myrelladesouza") == ["CRIATIVO VÍDEO",
                                                   "DEMANDA BLING"])
        ok("e username desconhecido devolve lista vazia",
           colunas_da_funcao("ninguem") == [])
    finally:
        _aba = _real_aba

    # PLANILHA FORA DO AR devolve vazio, e nao explode: a tela de gargalos
    # nao pode cair porque a aba de equipe nao respondeu.
    class _AbaMorta2:
        def get_all_records(self):
            raise RuntimeError("sem rede")

    import sys as _sys_eq
    _mod_eq = _sys_eq.modules[__name__]
    _real_aba2 = _mod_eq._aba
    _mod_eq._aba = lambda: _AbaMorta2()
    # `colunas_da_funcao` tem `@st.cache_data`: sem limpar, ela devolve o
    # resultado da chamada ANTERIOR e a guarda mede o cache, nao o codigo.
    # Foi o proprio teste que mostrou isso — ele reprovava com o codigo certo.
    try:
        colunas_da_funcao.clear()
    except Exception:
        pass
    try:
        ok("planilha fora do ar devolve vazio em vez de explodir",
           colunas_da_funcao() == {})
    except Exception:
        ok("planilha fora do ar devolve vazio em vez de explodir", False)
    finally:
        _mod_eq._aba = _real_aba2

    # A CÓPIA RENOVADA (29/12, `pre_leitura`): `almocos` e `nao_batem` leem a
    # planilha UMA vez, e o `.clear()` de quem grava faz a próxima ler de novo.
    _lidas_eq = []

    class _AbaCopia:
        def __init__(self, linhas):
            self.linhas = linhas
        def get_all_records(self):
            _lidas_eq.append(1)
            return [dict(l) for l in self.linhas]
    _aba_c = _AbaCopia([{"username_trello": "myrella", "almoco_inicio": "12:30",
                         "almoco_fim": "13:30", "bate_ponto": "não"}])
    _real_aba3 = _mod_eq._aba
    _mod_eq._aba = lambda: _aba_c
    try:
        for _f in (almocos, nao_batem):
            _f.clear()
            _lidas_eq.clear()
            _f(); _f()
            ok(f"{_f.__name__}: duas leituras, UMA ida à planilha", len(_lidas_eq) == 1)
        ok("nao_batem lê quem não bate ponto", nao_batem() == {"myrella"})
        _aba_c.linhas = [{"username_trello": "myrella", "bate_ponto": "sim"}]
        nao_batem.clear()
        ok("nao_batem: depois do .clear(), a gravação aparece", nao_batem() == set())
    finally:
        _mod_eq._aba = _real_aba3
        almocos.clear(); nao_batem.clear()

    print("\nfalhas:", falhas)
