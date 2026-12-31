"""checar_alcance.py — o sexto verificador: a correção chegou em TODO lugar?

POR QUE ELE EXISTE
------------------
Dono, 28/09: *"só de retrabalho gerado por erros seus é infinitamente superior
a qualquer outra coisa"*. Varrendo a conversa, o retrabalho tem uma forma só,
e ela se repete:

    eu corrijo NO LUGAR ONDE O PROBLEMA APARECEU,
    e não em todos os lugares onde a mesma regra alcança.

Já aconteceu, nesta base, com nome e data:

- `additionalProperties` foi escrito em `imagem.py` e faltou em
  `ambientacao_ref.py`. A tela deu erro 400 — e a linha certa já existia no
  repositório, a três arquivos de distância.
- A paleta azul voltou TRÊS vezes; o "ZERO TEXTO" sobreviveu num preset.
  Nos dois casos procurei pelo TEXTO do sintoma, não pelo ALCANCE da regra.
- O cartão de texto tinha quatro vozes — a regra compartilhada e três presets.
- `pergunta_info` ganhou um segundo dono e as peças 7 e 8 sumiram.

OS QUATRO VERIFICADORES ANTERIORES NÃO PEGAM ISSO. Eles conferem sintaxe,
ordem de nomes, o prompt da IMAGEM, quem lê o que mudou, e se a tela monta.
Nenhum pergunta: *"esta capacidade existe em um lugar e falta no irmão dele?"*

O QUE ELE CONFERE
-----------------
1. Todo campo que recebe IMAGEM aceita todo formato. O sistema tem
   `normalizar_imagem`, que converte HEIC, AVIF, GIF, BMP e TIFF. Um campo
   que lista extensões rejeita o arquivo ANTES de o conversor existir — e o
   colaborador que fotografou no iPhone não tem como saber por quê.
2. Todo caminho que manda imagem ao motor passa pelo conversor.
3. O rótulo não mente sobre o que aceita.
4. O prompt do PLANO é varrido. Ele decide quais peças são viáveis e qual
   ângulo usar, e nenhuma varredura o lia: 60 regras verdes mediam o prompt
   da IMAGEM enquanto o defeito estava no do plano.

ELE NÃO JULGA QUALIDADE. Só pergunta se a mesma capacidade está nos irmãos.
"""

import ast
import os
import re
import sys

# Os campos de upload que recebem IMAGEM. O nome do rótulo é o que identifica:
# extrato, fatura e planilha têm razão para restringir formato — imagem não.
_PALAVRAS_DE_IMAGEM = ("imagem", "imagens", "foto", "fotos", "referência",
                       "referencia", "referências", "referencias", "quadro",
                       "anexar imagem", "print")

# Extensões de imagem. Um `type=[...]` só com estas é uma porta que o
# conversor já sabia abrir.
_EXT_IMAGEM = {"png", "jpg", "jpeg", "webp", "heic", "heif", "avif", "gif",
               "bmp", "tif", "tiff"}

# Rótulo que promete menos do que o campo aceita. Quem lê "(JPG, PNG, WebP)"
# com um HEIC na mão não tenta — e o campo teria aceitado.
_ROTULO_QUE_MENTE = re.compile(r"\((?:[A-Za-z]{3,4}\s*,\s*)+[A-Za-z]{3,4}\)")


# Este arquivo FALA de marcador de conflito para saber achá-lo — procurar o
# texto nele mesmo seria a sexta vez nesta base que uma guarda se encontra.
IGNORAR_CONFLITO = {"checar_alcance.py"}


# Onde o `datetime.now()` cru continua CERTO, e por quê. Comparação de UTC
# com UTC não tem erro de fuso: trocar um lado só é que teria.
#
# `varredura_formas.py` lê esta lista daqui. Duas listas discordam, e a
# questão é só quando — a varredura mostrava como "achado" o que este
# portão já tinha decidido que está certo, e relatório com ruído ninguém
# lê até o fim.
# ISENTA-SE A FUNÇÃO, NUNCA O ARQUIVO.
#
# Esta lista era por arquivo, com UMA exceção escrita à mão para o
# `placar_core.py` — a correção no lugar onde o sintoma apareceu, e os outros
# cinco continuavam isentos inteiros.
#
# O estrago que originou a exceção: isentei `placar_core` "porque é onde
# `agora_br` mora", e isso escondeu `ritmo_do_mes`, que calcula mês e dia — o
# velocímetro da Meta Mensal perdia a cor no fim do mês.
#
# E o mesmo desenho estava vivo aqui: a isenção do `auth.py` dizia
# "expiração de token contra token gravado", que descreve UMA função, e o
# arquivo tem outra que escreve hora legível na planilha. Hoje os dois lados
# são UTC e não há erro; amanhã um terceiro uso entrava sem ninguém ver.
#
# A chave é "arquivo.py:funcao". Uso fora das funções nomeadas reprova, mesmo
# em arquivo que já tem isenção.
CONSISTENTES_UTC = {
    "checar_tela.py:_contexto_do_log": "é a guarda que PROCURA `datetime.now()` no registro",
    "auth.py:_garantir_tokens_carregados": "compara a expiração com o `criado_em` gravado, os dois em UTC",
    "auth.py:_salvar_token_sheets": "grava o `criado_em` que aquela comparação lê; trocar um lado só é que criaria o erro",
    "rhid_api.py:_token_valido": "compara com `rhid_token_exp`, que foi gravado pelo mesmo relógio",
    "gargalos_tela.py:_dentro_do_periodo": "idade do cartão contra a ação do Trello, ambos UTC",
    "fechar_expediente.py:_log": "é o fallback do except; o caminho normal usa FUSO, logo acima",
    "varredura_formas.py:main": "é a varredura que PROCURA este padrão",
}



def _arquivos(raiz="."):
    for nome in sorted(os.listdir(raiz)):
        if nome.endswith(".py") and not nome.startswith("checar_"):
            yield nome


def _texto_do_no(no):
    """O literal de um nó, quando ele é um. '' quando não dá para saber."""
    if isinstance(no, ast.Constant) and isinstance(no.value, str):
        return no.value
    if isinstance(no, ast.JoinedStr):
        return "".join(p.value for p in no.values
                       if isinstance(p, ast.Constant) and isinstance(p.value, str))
    return ""


def uploads_de_imagem(fonte, arquivo=""):
    """Todo `file_uploader` cujo rótulo fala de imagem.

    Devolve [{arquivo, linha, rotulo, tipos, restringe, rotulo_mente}].
    `tipos` é None quando o campo aceita qualquer coisa — que é o certo.
    """
    try:
        arvore = ast.parse(fonte)
    except SyntaxError:
        return []
    achados = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        alvo = getattr(no.func, "attr", "")
        if alvo != "file_uploader":
            continue
        rotulo = _texto_do_no(no.args[0]) if no.args else ""
        if not any(p in rotulo.lower() for p in _PALAVRAS_DE_IMAGEM):
            continue
        tipos = None
        for kw in no.keywords:
            if kw.arg != "type":
                continue
            if isinstance(kw.value, ast.List):
                tipos = [_texto_do_no(e).lower() for e in kw.value.elts]
        restringe = bool(tipos) and set(tipos) <= _EXT_IMAGEM
        achados.append({
            "arquivo": arquivo, "linha": no.lineno, "rotulo": rotulo,
            "tipos": tipos, "restringe": restringe,
            "rotulo_mente": bool(tipos is None
                                 and _ROTULO_QUE_MENTE.search(rotulo)),
        })
    return achados


def _conferir_isentos():
    """A lista de isentos tem de ser HONESTA, e `varredura_formas` a lê daqui.

    Isentar é dizer "aqui o `datetime.now()` cru está certo", e uma isenção
    larga demais esconde defeito: eu tinha isentado o ARQUIVO `placar_core`
    inteiro "porque é onde `agora_br` mora", e isso escondeu `ritmo_do_mes`,
    que calcula mês e dia — o velocímetro da Meta Mensal perdia a cor no fim
    do mês.
    """
    fora = []
    for chave, motivo in CONSISTENTES_UTC.items():
        if ":" not in chave:
            fora.append(f"{chave} está isento por ARQUIVO — a isenção é da "
                        "FUNÇÃO, senão um segundo uso se esconde atrás do "
                        "primeiro (foi o que aconteceu com `ritmo_do_mes`)")
            continue
        nome, funcao = chave.split(":", 1)
        if not os.path.exists(nome):
            fora.append(f"{nome} está na lista de isentos e não existe mais")
        elif f"def {funcao}(" not in open(nome, encoding="utf-8").read():
            fora.append(f"{chave}: a função isenta não existe mais em {nome} "
                        "— isenção órfã dá impressão de cobertura")
        if not motivo or len(motivo) < 15:
            fora.append(f"{chave} está isento sem motivo escrito")
    # A exceção escrita à mão para o `placar_core.py` saiu: agora TODA isenção
    # é por função, e a regra que ela representava virou a checagem acima.
    return fora


# Nomes que EXISTEM nos dois arquivos de placar e podem continuar assim: sao
# copias que dao a MESMA resposta, conferidas uma a uma por teste diferencial
# em 28/09. Ficam aqui nomeadas para que a lista nao cresca em silencio.
GEMEAS_TOLERADAS = {
    "_req_get": "identicas, byte a byte",
    "_fmt_tempo": "mesma resposta em 12 entradas",
    "_labels": "mesma resposta em 4 entradas",
    "_users": "mesma resposta em 5 entradas",
    "_num": "mesma resposta em 7 entradas",
    "_data_card": "mesma resposta; difere so no `now()` de fallback",
    "_calcular_fila": "contas diferentes, cada tela le a sua",
    "_processar": "o do core faz 3 consultas a mais ao Trello",
}


def _gemeas_do_placar():
    """Funcao de topo com o mesmo nome em `placar.py` e `placar_core.py`.

    A Forma 5 do CLAUDE.md: `_processar` ja discordou em 330 PONTOS no mesmo
    mes e na mesma sessao. A lista das gemeas nao pode CRESCER sem alguem
    olhar, e uma delas nunca pode ficar MORTA — funcao sem chamador, com o
    nome de outra que existe ao lado e faz a conta certa, e uma armadilha
    esperando o proximo a chamar sem saber qual das duas pegou.

    `placar._mes_card` era exatamente isso: zero chamadores, e por baixo a
    conta que causou os 330 pontos, com o proprio docstring dizendo
    "OBSOLETA — nao use".
    """
    fora = []
    try:
        with open("placar.py", encoding="utf-8") as fh:
            src_a = fh.read()
        with open("placar_core.py", encoding="utf-8") as fh:
            src_b = fh.read()
    except OSError:
        return fora
    try:
        arv_a, arv_b = ast.parse(src_a), ast.parse(src_b)
    except SyntaxError:
        return fora
    topo_a = {n.name: n for n in arv_a.body if isinstance(n, ast.FunctionDef)}
    topo_b = {n.name for n in arv_b.body if isinstance(n, ast.FunctionDef)}
    gemeas = sorted(set(topo_a) & topo_b)

    # Chamadas LOCAIS, sem prefixo de modulo: sao as que pegam a copia daqui.
    chamadas = {}
    for no in ast.walk(arv_a):
        if isinstance(no, ast.Call):
            nome = getattr(no.func, "id", None)
            if nome:
                chamadas[nome] = chamadas.get(nome, 0) + 1

    for g in gemeas:
        if g not in GEMEAS_TOLERADAS:
            fora.append(
                f"placar.py:{topo_a[g].lineno} — `{g}` passou a existir nos "
                f"DOIS arquivos de placar e nao esta em GEMEAS_TOLERADAS. "
                f"Duas respostas para a mesma pergunta discordam, e a questao "
                f"e so quando: `_processar` ja custou 330 pontos.")
        elif chamadas.get(g, 0) == 0:
            fora.append(
                f"placar.py:{topo_a[g].lineno} — `{g}` nao tem chamador "
                f"nenhum em placar.py e existe igual no core. Copia morta com "
                f"o nome da viva e armadilha: apague, ou diga por que fica.")
    # E a lista nao pode guardar nome que ja sumiu dos dois.
    for g in GEMEAS_TOLERADAS:
        if g not in gemeas:
            fora.append(f"`{g}` esta em GEMEAS_TOLERADAS e ja nao e gemea — "
                        f"tire da lista para ela nao virar decoracao")
    return fora


def main():
    falhas = []

    def reprova(msg):
        falhas.append(msg)
        print("FALHA  " + msg)

    # ── 1 e 3. OS CAMPOS DE IMAGEM ──────────────────────────────────────────
    total = 0
    for nome in _arquivos():
        with open(nome, encoding="utf-8") as fh:
            achados = uploads_de_imagem(fh.read(), nome)
        for a in achados:
            total += 1
            if a["restringe"]:
                reprova(
                    f"{a['arquivo']}:{a['linha']} — o campo {a['rotulo']!r} só "
                    f"aceita {a['tipos']}, mas o sistema tem "
                    f"`normalizar_imagem`, que converte HEIC, AVIF, GIF, BMP e "
                    f"TIFF. Use type=None: quem fotografa no iPhone manda HEIC "
                    f"e este campo recusa antes de o conversor existir.")
            if a["rotulo_mente"]:
                reprova(
                    f"{a['arquivo']}:{a['linha']} — o rótulo {a['rotulo']!r} "
                    f"promete menos do que o campo aceita (ele aceita "
                    f"qualquer formato). Quem lê a lista com um HEIC na mão "
                    f"não tenta.")
    print(f"ok    {total} campo(s) de imagem varrido(s)")

    # ── 1-ter. O TOKEN DA TV NÃO VAI PARA A TELA (dono, 18/11) ──────────────
    # O rodapé do Painel de Metas escrevia «?tv=<token>»: quem lia copiava a
    # chave que abre o painel sem senha. Por AST: texto montado (f-string)
    # com `_TV_TOKEN` dentro. A comparação `params.get("tv") == _TV_TOKEN`
    # não é texto, e continua valendo.
    import ast as _ast_tv
    _tv = []
    for _nome in _arquivos():
        try:
            _arv = _ast_tv.parse(open(_nome, encoding="utf-8").read())
        except SyntaxError:
            continue
        for _no in _ast_tv.walk(_arv):
            if isinstance(_no, _ast_tv.JoinedStr) and any(
                    isinstance(n, _ast_tv.Name) and n.id == "_TV_TOKEN" for n in _ast_tv.walk(_no)):
                _tv.append(f"{_nome}:{_no.lineno}")
    if _tv:
        reprova(f"o token da TV vai para um texto da tela em {', '.join(_tv)} — "
                "quem lê copia a chave que abre o painel sem senha")
    else:
        print("ok    o token da TV não aparece em texto nenhum")

    # ── 1-bis. TODA CHAMADA AO MOTOR LEVA O TIPO E AS REFERENCIAS ──────────
    #
    # ACHADO EM PRODUCAO, 05/10, e e a Forma 1 na forma mais cara: a
    # capacidade existia em UM caminho e faltava nos outros tres.
    #
    # O laco que gera as oito pecas chamava `_gerar_imagem_thread` com
    # `tipo`, `refs_layout` e `refs_layout_nomes`. O refazer pelo chat, a
    # conferencia dele, o botao "Regenerar esta imagem" e a conferencia DELE
    # passavam so tres argumentos posicionais — e nenhum dos tres chegava.
    #
    # DOIS ESTRAGOS, os dois medidos no teste do dono:
    #   1. sem `refs_layout`, `ref_layout_do_tipo` nao casa nada e a peca
    #      refeita vem SEM o padrao aprovado da empresa. A peca 6 voltou com
    #      os cartoes nos quatro cantos em vez da coluna unica — o defeito
    #      que o dono ja tinha mandado corrigir uma vez.
    #   2. sem `tipo`, `numero_do_tipo("")` devolve "" e o registro sai como
    #      "peca ?", com `tipo:` vazio. O historico perde de qual peca a
    #      geracao era.
    #
    # A guarda e por AST e estrutural: ela nao sabe o que e certo, sabe que
    # os irmaos tem de receber o mesmo.
    import ast as _ast_mot
    _vistas = {}
    for _nome in _arquivos():
        try:
            _arv = _ast_mot.parse(open(_nome, encoding="utf-8").read())
        except SyntaxError:
            continue
        for _no in _ast_mot.walk(_arv):
            if not isinstance(_no, _ast_mot.Call):
                continue
            _d = _ast_mot.dump(_no.func)
            if "Thread" not in _d:
                continue
            _inteiro = _ast_mot.dump(_no)
            if "_gerar_imagem_thread" not in _inteiro:
                continue
            # `Thread(kwargs={...})` — o que chega a funcao-alvo esta DENTRO
            # do dicionario, e nao e keyword do Thread. A primeira versao
            # desta guarda olhava `_no.keywords` e reprovou as quatro
            # chamadas CERTAS: alarme falso em cima de codigo corrigido, que
            # e o jeito mais rapido de ensinar alguem a ignorar verificador.
            _chaves = set()
            for _k in _no.keywords:
                if _k.arg == "kwargs" and isinstance(_k.value, _ast_mot.Dict):
                    _chaves |= {_c.value for _c in _k.value.keys
                                if isinstance(_c, _ast_mot.Constant)}
                elif _k.arg:
                    _chaves.add(_k.arg)
            _faltam = [c for c in ("tipo", "refs_layout", "refs_layout_nomes")
                       if c not in _chaves]
            _vistas[(_nome, _no.lineno)] = _faltam
    print(f"ok    {len(_vistas)} chamada(s) ao motor de imagem varrida(s)")
    for (_nome, _lin), _faltam in sorted(_vistas.items()):
        if _faltam:
            reprova(
                f"{_nome}:{_lin} — a thread do motor de imagem nao recebe "
                f"{', '.join(_faltam)}. Sem `tipo` o registro sai como "
                f"'peca ?' e a regra do tipo nao casa; sem `refs_layout` a "
                f"peca e gerada IGNORANDO o padrao aprovado da empresa. O "
                f"laco da geracao passa os tres — este caminho e irmao dele.")
    if not _vistas:
        reprova("nenhuma chamada ao motor de imagem foi encontrada — a "
                "guarda ficou cega, e guarda cega e pior que nenhuma")

    # ── 2. O CONVERSOR NO CAMINHO ───────────────────────────────────────────
    #
    # Quem recebe imagem e manda para um modelo tem de passar por
    # `normalizar_imagem`. O chat mandava os bytes crus.
    # SÓ QUEM MANDA A IMAGEM A UM MODELO. Subir a foto para o Drive aceita
    # qualquer formato — exigir o conversor ali seria alarme falso, e
    # verificador que grita à toa ensina a ser ignorado. Foi o que aconteceu
    # com a primeira versão de `checar_tela.py`, que acusou o inocente.
    _SINAIS_DE_MODELO = ("anthropic.Anthropic", "messages.create",
                         "chat.completions", "images.generate",
                         "generate_content", "_chamar_ia")
    def _nomes_de_alvo(no):
        """Todo nome de funcao que pode acabar rodando como alvo da thread.

        O ALVO PODE VIR EMBRULHADO, E O EMBRULHO CEGAVA ESTA REGRA.
        `target=_gerar_imagem_thread` era lido com um `.split(".")[-1]`, que
        so enxerga um nome cru. Quando o alvo passou a ser
        `target=_li_thread.alvo_com_contexto(_gerar_imagem_thread)` — para a
        thread herdar o contexto do log —, o que sobrava era
        "alvo_com_contexto(_gerar_imagem_thread)", que nao e funcao nenhuma
        deste arquivo: as NOVE threads da tela de imagem sumiram do alcance
        de uma vez, e a regra ficou verde sem medir nada.

        Foi `checar_mutacao` que pegou, e e exatamente para isso que ele
        existe: a mutacao 'o aviso do motor reserva volta para dentro da
        thread' ficou VERDE com o defeito de volta.

        Entao o alvo se le por dentro: o nome, e tambem os argumentos quando
        ele e uma chamada — que e onde a funcao de verdade viaja.
        """
        fora = set()
        if isinstance(no, ast.Call):
            for arg in list(no.args) + [k.value for k in no.keywords]:
                fora |= _nomes_de_alvo(arg)
            fora |= _nomes_de_alvo(no.func)
            return fora
        if isinstance(no, (ast.Name, ast.Attribute)):
            fora.add(ast.unparse(no).split(".")[-1])
        return fora

    for nome in _arquivos():
        with open(nome, encoding="utf-8") as fh:
            fonte = fh.read()
        if not uploads_de_imagem(fonte, nome):
            continue
        if not any(sinal in fonte for sinal in _SINAIS_DE_MODELO):
            continue
        if "normalizar_imagem" not in fonte:
            reprova(
                f"{nome} recebe imagem por upload, manda para um modelo e "
                f"nunca chama `normalizar_imagem`. O arquivo cru vai ao "
                f"motor, e formato que ele não aceita vira erro genérico de "
                f"geração — sem dizer ao colaborador qual é o problema.")

    # ── 5. `session_state` LIDO DE DENTRO DE UMA THREAD ────────────────────
    #
    # Forma 6 do CLAUDE.md, e a que gerou o retrabalho de 28/09.
    #
    # `st.session_state` e ILEGIVEL dentro de `threading.Thread`. Eu sabia
    # disso, apliquei ao numero da peca (`_PECA_EM_AJUSTE`) e escrevi ate uma
    # guarda com Thread de verdade para provar. E deixei `produto` e `usuario`
    # lendo do session_state NO MESMO append_row, duas linhas ao lado.
    #
    # Resultado: toda linha do log gravou produto vazio, o filtro por nome
    # nunca bateu, e o historico de prompts voltava sempre vazio — em
    # silencio, porque `registrar` engole a propria excecao de proposito.
    #
    # Esta varredura acha o padrao: funcao que grava registro e le
    # `session_state` no corpo. Ela nao adivinha a pilha de chamadas; olha
    # quem ESCREVE e quem LE, que e onde o dano mora.
    _GRAVAM_REGISTRO = ("log_imagem.py", "atividades.py")
    for nome in _arquivos():
        if nome not in _GRAVAM_REGISTRO:
            continue
        with open(nome, encoding="utf-8") as fh:
            fonte = fh.read()
        try:
            arvore = ast.parse(fonte)
        except SyntaxError:
            continue
        for no in ast.walk(arvore):
            if not isinstance(no, ast.FunctionDef):
                continue
            trecho = ast.get_source_segment(fonte, no) or ""
            if "append_row" not in trecho:
                continue
            if "session_state" in trecho:
                reprova(
                    f"{nome}:{no.lineno} — `{no.name}` grava registro E lê "
                    f"`st.session_state`. A geração roda em "
                    f"`threading.Thread` (imagem.py:7162), e de lá o "
                    f"session_state volta VAZIO: o campo é gravado em branco, "
                    f"sem erro nenhum. Leia de um global de módulo, como "
                    f"`_PECA_EM_AJUSTE` faz.")

    # ── 5-bis. CHAMADA DE TELA DE DENTRO DE UMA THREAD ────────────────────
    #
    # A MESMA FORMA 6, E EU A APLIQUEI A UM LEITOR SÓ.
    #
    # Em 28/09 descobri que `st.session_state` é ilegível dentro de uma
    # `threading.Thread`, varri o session_state — e parei ali. A restrição
    # não é do session_state: é do Streamlit inteiro. `st.warning` chamado de
    # uma thread não desenha nada, e não levanta erro nenhum.
    #
    # O QUE ISSO CUSTOU (achado em 30/09): havia EXATAMENTE UMA chamada de
    # tela dentro de `gerar_imagem_ia` — `st.warning("OpenAI falhou → usando
    # Gemini como fallback")`. Ela nunca apareceu para ninguém.
    #
    # E era a única frase que explicava os quatro defeitos que o dono relatou
    # no mesmo dia: "fotos menores que a dimensão da imagem, informações
    # recortadas, fotos nada a ver com o produto original, imagens com
    # margem". Os quatro são o mesmo estado — o motor reserva em campo, que
    # não aceita `size` nem `input_fidelity`. O sistema sabia, tentou contar,
    # e a frase morreu na thread.
    #
    # A regra: quem roda em thread escreve no DIAGNÓSTICO; quem desenha é a
    # tela, do lado certo do balcão.
    # ── ONDE A THREAD NAO QUER FALAR COM NINGUEM, E POR QUE ───────────
    #
    # A primeira versao desta regra deu ALARME FALSO em `placar.py`, com 9
    # linhas: o regenerador da TV chama `pagina_placar(headless=True)` de
    # dentro de uma thread DE PROPOSITO, para gravar o retrato da parede. O
    # proprio codigo diz (placar.py:3555): "as chamadas de UI viram no-op".
    #
    # Verificador que da alarme falso ensina a ignora-lo — foi por pouco que
    # eu nao reescrevi codigo certo. A isencao e por THREAD, com motivo
    # escrito, e nao por arquivo: isentar `placar.py` inteiro esconderia a
    # proxima thread de la que QUEIRA falar com alguem.
    THREADS_SEM_TELA = {
        "_loop_regenerador_tv":
            "desenha a pagina em modo headless para gravar o retrato da TV; "
            "as chamadas de tela sao no-op de proposito, e nao ha ninguem "
            "olhando do outro lado",
    }
    _UI_ST = {"warning", "error", "info", "success", "toast", "write",
              "markdown", "caption", "progress", "rerun", "image", "code"}
    for nome in _arquivos():
        with open(nome, encoding="utf-8") as fh:
            fonte = fh.read()
        try:
            arvore = ast.parse(fonte)
        except SyntaxError:
            continue
        funcs = {n.name: n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef)}
        alvos = set()
        for n in ast.walk(arvore):
            if isinstance(n, ast.Call) and "Thread" in ast.unparse(n.func):
                for kw in n.keywords:
                    if kw.arg == "target":
                        alvos |= _nomes_de_alvo(kw.value)
        # fecho transitivo: quem a thread chama, e quem esses chamam
        alcanca, fila = set(), [a for a in alvos
                                if a in funcs and a not in THREADS_SEM_TELA]
        while fila:
            f = fila.pop()
            if f in alcanca:
                continue
            alcanca.add(f)
            for c in ast.walk(funcs[f]):
                if (isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                        and c.func.id in funcs):
                    fila.append(c.func.id)
        for f in sorted(alcanca):
            for c in ast.walk(funcs[f]):
                if (isinstance(c, ast.Call)
                        and isinstance(c.func, ast.Attribute)
                        and c.func.attr in _UI_ST
                        and ast.unparse(c.func.value) == "st"):
                    reprova(
                        f"{nome}:{c.lineno} — `st.{c.func.attr}` dentro de "
                        f"`{f}`, que roda em `threading.Thread`. De uma "
                        "thread o Streamlit NÃO desenha e NÃO levanta erro: "
                        "a mensagem some em silêncio. Grave no diagnóstico e "
                        "deixe a tela desenhar.")

    # ISENCAO ORFA MENTE PARA QUEM LE DEPOIS.
    _threads_existentes = set()
    for nome in _arquivos():
        try:
            _arv = ast.parse(open(nome, encoding="utf-8").read())
        except (SyntaxError, OSError):
            continue
        for n in ast.walk(_arv):
            if isinstance(n, ast.Call) and "Thread" in ast.unparse(n.func):
                for kw in n.keywords:
                    if kw.arg == "target":
                        _threads_existentes |= _nomes_de_alvo(kw.value)
    for _isenta in sorted(THREADS_SEM_TELA):
        if _isenta not in _threads_existentes:
            reprova(f"a isencao de tela para `{_isenta}` sobrou: essa thread "
                    "nao existe mais, e a isencao passa a mentir para quem "
                    "ler depois")

    # ── 5-penta. `session_state` ALCANCAVEL POR THREAD, NO imagem.py ─────
    #
    # A TERCEIRA VEZ DA MESMA FORMA 6, E A PRIMEIRA EM QUE ELA FOI VARRIDA.
    #
    # A varredura 5, acima, le `log_imagem.py` e `atividades.py` — os dois
    # arquivos onde o defeito apareceu. Parar neles era a Forma 1 colada na
    # Forma 6: a restricao nao e daqueles dois arquivos, e do PROCESSO.
    #
    # O QUE ESTA VARREDURA ACHOU na primeira execucao, 05/10: os tres
    # ajustes do chat liam `dados_descricao` de dentro da thread —
    # `_rodar_cmd`, `_rodar_af` e `_rodar_afg`. Dentro dela o
    # `session_state` volta vazio, e `dados_descricao` e justamente o que
    # alimenta `copy_sem_medida_inventada` e `copy_sem_promessa`. As duas
    # barreiras contra medida inventada e claim sem lastro rodavam CEGAS no
    # caminho que o dono mais usa — o mesmo que entregou "ALTURA 30mm /
    # PROFUNDIDADE 25mm" num produto cujo cadastro diz 12x14.
    #
    # LE A ARVORE, NAO O TEXTO: `gerar_imagem_ia` tem a palavra
    # `session_state` num COMENTARIO que conta esta mesma historia, e a
    # varredura por texto a acusaria. Guarda que acusa o inocente ensina a
    # ser ignorada.
    _ISENTAS_THREAD = {
        # Le o contexto POR THREAD primeiro (`log_imagem.contexto_atual`),
        # que funciona dentro dela; o `session_state` e so o caminho do
        # desenho da tela. A guarda de `imagem.py --autoteste` abre uma
        # Thread de verdade e confere que a gravacao sobrevive a ela.
        "_produto_da_copy",
    }
    # NAO FICA MUDA. A primeira versao engolia o erro de leitura e seguia
    # em silencio — um `imagem.py` que nao parseia desligava a varredura
    # inteira sem dizer nada, que e a mesma falha de projeto do "limite
    # silencioso" que originou o oitavo verificador.
    _arv_th = None
    try:
        with open("imagem.py", encoding="utf-8") as _fh_th:
            _src_th = _fh_th.read()
        _arv_th = ast.parse(_src_th)
    except Exception as _e_th:
        reprova(f"imagem.py — não deu para varrer `session_state` em thread: "
                f"{type(_e_th).__name__}: {str(_e_th)[:120]}. A varredura "
                f"ficaria MUDA, e muda ela aprova tudo.")
    if _arv_th is not None:
        _fn_th = {}
        for _n in ast.walk(_arv_th):
            if isinstance(_n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _fn_th.setdefault(_n.name, _n)
        _alvos_th = set()
        for _n in ast.walk(_arv_th):
            if isinstance(_n, ast.Call) and "Thread" in ast.dump(_n.func):
                for _kw in _n.keywords:
                    if _kw.arg != "target":
                        continue
                    _t = ast.unparse(_kw.value)
                    _t = _t.split("(")[-1].strip(")") if "(" in _t else _t
                    _alvos_th.add(_t.split(".")[-1])

        def _chamadas_th(_f):
            return {getattr(_x.func, "attr", "") or getattr(_x.func, "id", "")
                    for _x in ast.walk(_f) if isinstance(_x, ast.Call)}

        _alcance_th, _fila_th = set(), [a for a in _alvos_th if a in _fn_th]
        while _fila_th:
            _c = _fila_th.pop()
            if _c in _alcance_th:
                continue
            _alcance_th.add(_c)
            if _c in _fn_th:
                _fila_th += list(_chamadas_th(_fn_th[_c]))

        for _nome_th in sorted(_alcance_th):
            if _nome_th in _ISENTAS_THREAD:
                continue
            _f_th = _fn_th.get(_nome_th)
            if _f_th is None:
                continue
            # O ARGUMENTO PADRAO NAO CONTA, e isso e o ponto da correcao:
            # ele e avaliado no `def`, na thread que CRIA. Mover a leitura
            # para la e exatamente como se conserta este defeito.
            _corpo_th = list(_f_th.body)
            _achou = []
            for _no_th in _corpo_th:
                for _x in ast.walk(_no_th):
                    if (isinstance(_x, ast.Attribute)
                            and _x.attr == "session_state"):
                        _achou.append(getattr(_x, "lineno", _f_th.lineno))
            if _achou:
                reprova(
                    f"imagem.py:{_achou[0]} — `{_nome_th}` lê "
                    f"`st.session_state` no CORPO, e ela é alcançável por "
                    f"`threading.Thread`. Dentro da thread a leitura volta "
                    f"VAZIA, sem erro nenhum: a regra que depende desse "
                    f"valor roda cega. Leia num ARGUMENTO PADRÃO (avaliado "
                    f"na thread que cria) ou no contexto por thread do "
                    f"`log_imagem`.")

        # ELA CONTA O QUE VARREU, e isso nao e enfeite: varredura muda
        # APROVA TUDO. Desligar a reprovacao acima deixava o verificador
        # verde, e a mutacao que mede isso nao tinha como ver a diferenca.
        # Com a contagem, "varri 162 funcoes" e um fato conferivel — e zero
        # funcao alcancada so acontece se o `imagem.py` deixar de abrir
        # thread, que nao e o caso ha um ano.
        print(f"ok    {len(_alcance_th)} função(ões) alcançável(is) por "
              f"thread varridas em imagem.py")
        if not _alcance_th:
            reprova(
                "nenhuma função alcançável por `threading.Thread` foi "
                "encontrada em imagem.py. Ou as threads sumiram, ou a "
                "varredura parou de achar o alvo delas — e varredura que "
                "não acha nada aprova tudo.")

    # ── 8. DOCUMENTO NA RAIZ SEM LEITOR ─────────────────────────────────
    #
    # Ordem do dono, 06/10: "nao e para anexar NADA la que nao seja
    # extremamente funcional ao sistema".
    #
    # A raiz tinha 16 `.md`/`.txt` versionados e DOIS tinham funcao. Os outros
    # eram fotografias de conversas que eu criei para resolver um momento e
    # nunca retirei — criar e resposta a um pedido, apagar nunca e pedido de
    # ninguem. Por isso a trava e mecanica.
    #
    # E NAO E SO ENFEITE: foi num deles (`CONTEXTO_PARA_ANALISE.txt`) que
    # ficou um marcador de conflito `<<<<<<< HEAD` commitado por semanas.
    # Arquivo que nao serve a ninguem tambem nao e conferido por ninguem.
    _DOCS_COM_MOTIVO = {
        # Lido por codigo, e por isso passa sem precisar de isencao:
        #   ACHADOS_ABERTOS.md  -> checar_alcance.py:808 abre e usa
        "CLAUDE.md": "as regras desta base; eu leio em toda sessao",
        "README.md": "a porta do repositorio no GitHub",
        "requirements.txt": "as dependencias do deploy",
        # OS DOSSIES SAO O CANAL ENTRE AS DUAS CONVERSAS, e o dono pediu os
        # tres por escrito. Saem no dia em que ele disser que nao precisa.
        "LPV_EXPLICADO_PELO_DONO.txt":
            "pedido do dono em 05/10 para a outra conversa entender o LPV",
        "CUSTO_OPERACIONAL_EXPLICADO_PELO_DONO.txt":
            "pedido do dono em 05/10, irmao do dossie do LPV",
        "COMO_O_STUDIO_CRIA_IMAGENS.txt":
            "pedido do dono em 06/10: o mapa da aba Imagem para qualquer "
            "conversa entender",
    }
    # A raiz sai do PROPRIO arquivo: caminho absoluto escrito a mao quebra no
    # container do Railway, que nao monta o repositorio no mesmo lugar.
    _raiz_doc = os.path.dirname(os.path.abspath(__file__))
    _docs_fora = []
    for _n_doc in sorted(os.listdir(_raiz_doc)):
        if not _n_doc.endswith((".md", ".txt")):
            continue
        if _n_doc in _DOCS_COM_MOTIVO:
            continue
        # Lido por algum .py? Entao e funcional, e nao precisa de isencao.
        _tem_leitor = False
        for _py in _arquivos():
            try:
                if _n_doc in open(os.path.join(_raiz_doc, _py),
                                  encoding="utf-8").read():
                    _tem_leitor = True
                    break
            except Exception:
                continue
        if not _tem_leitor:
            _docs_fora.append(_n_doc)
    for _n_doc in _docs_fora:
        reprova(
            f"{_n_doc} — documento na raiz que NENHUM codigo le e que nao "
            f"esta na isencao com motivo. Ordem do dono (06/10): nada no "
            f"repositorio que nao seja funcional ao sistema. Ou ele ganha "
            f"leitor, ou entra em `_DOCS_COM_MOTIVO` com o porque, ou sai.")
    print(f"ok    {len(os.listdir(_raiz_doc))} item(ns) na raiz varridos — "
          f"{len(_docs_fora)} documento(s) sem leitor nem motivo")

    # ── 5-quater. ESTADO DE PESSOA GUARDADO NUMA CAIXA DO PROCESSO ───────
    #
    # 30/09. Esta e a familia de defeito mais cara do dia, e ela apareceu
    # QUATRO vezes em tres arquivos diferentes:
    #
    #   log_imagem._CONTEXTO ....... produto e usuario trocados entre
    #                                colaboradores; o historico do «Compasso
    #                                Cortador» voltou com pecas de OUTRO
    #                                produto dentro, e a analise feita em cima
    #                                dele apontou um defeito que nao existia
    #   imagem._PECA_EM_AJUSTE ..... a peca do ajuste trocada entre duas
    #                                pessoas; o custo estava DECLARADO na
    #                                docstring e nao consertado
    #   relogio_ponto.TOLERANCIA_DETALHE  o detalhe da tolerancia escrito por
    #                                uma sessao e lido por outra — e esses
    #                                numeros entram na conta do bonus
    #
    # O Streamlit atende TODOS os colaboradores no MESMO processo. Um
    # dicionario de modulo nao e "uma variavel": e uma caixa compartilhada por
    # toda a equipe. O defeito nao e raro nem teorico — e so questao de duas
    # pessoas usarem a tela ao mesmo tempo, que e o dia normal aqui.
    #
    # POR QUE UMA LISTA, E NAO UM JULGAMENTO AUTOMATICO
    #
    # Cache de board, modelo descoberto na conta, nome de campo que a API usa:
    # esses SAO do processo por natureza, e acusa-los seria alarme falso —
    # verificador que da alarme falso ensina a ignora-lo. O que a maquina nao
    # consegue decidir e se aquele valor e de UMA PESSOA ou de TODAS.
    #
    # Entao cada caixa e classificada UMA vez, com o motivo escrito, igual ao
    # que esta base ja faz com `MUDAS_POR_ESCOLHA` e `THREADS_SEM_TELA`. Caixa
    # nova reprova ate alguem responder a pergunta — e a pergunta e sempre a
    # mesma: "dois colaboradores ao mesmo tempo trocam isto entre si?".
    ESTADO_DE_PROCESSO = {
        "medidor_tela.py:_FILA": "fila de registros (usuário e tela já gravados na linha) para o lote; ninguém lê para decidir tela",
        "medidor_tela.py:_ESTADO": "a thread do lote e o dia da última limpeza, iguais para todos",
        # Caches e memorias de consulta: a resposta e a mesma para todo mundo.
        "auth.py:_ULTIMOS_USUARIOS_OK": "lista de usuarios da planilha, igual para todos",
        "batidas.py:_CACHE": "cache da RHiD com chave propria",
        # O recesso coletivo (30/12) e abono da EQUIPE (user TODOS): o mesmo dia
        # fora da meta para todo mundo; 10 min de cache por processo.
        "placar_core.py:_recesso_cache": "dias de recesso aprovados para TODOS, iguais para toda a equipe",
        # A aba aberta para LER (28/12): o objeto da aba e da planilha da
        # empresa, o mesmo para todos; ninguem grava por ele.
        "sheets.py:_ABAS_LEITURA": "objeto da aba so para leitura, o mesmo para todos (a planilha e uma so)",
        # A aba `lancamentos` e da empresa: a 13a coluna nasce uma vez por
        # processo, para todos (21/12).
        "lancamentos.py:_COLUNAS_OK": "a aba ja tem a 13a coluna (justificativa); igual para todos",
        # A exclusao roda em Thread (sem session_state) e mexe nas CONTAS do
        # ML, que sao de todos: dois donos vendo a mesma barra e o certo, e
        # `disparar` recusa a segunda exclusao enquanto a primeira roda.
        "excluir_anuncios_ml.py:_ANDAMENTO": "andamento da exclusao nas contas do ML, que sao de todos",
        "pausar_anuncios.py:_ANDAMENTO": "andamento da pausa nas contas do ML e da Shopee, que sao de todos",
        # Pouco estoque (21/12): mexe e le as CONTAS, que sao de todos; UMA
        # por processo (`disparar*` recusa a segunda). A leitura leva o dono
        # (a sessao que pediu): o resultado so entra na tela dele.
        "pouco_estoque.py:_LEITURA": "leitura das vendas nas contas, uma por processo, com a sessao que pediu",
        "envios_do_dia.py:_LEITURA": "os pedidos a enviar: UMA leitura por processo, a mesma para todos por 5 min",
        # A base das acoes do Trello (30/12) e do board da EMPRESA, a mesma
        # para todos: guardada no Drive para sobreviver ao deploy, e a leitura
        # completa das 6h roda por tras, UMA por processo.
        "base_guardada.py:_ESTADO": "o arquivo da base do Trello no Drive e a ultima gravacao: um por processo, igual para todos",
        "base_guardada.py:_IDS": "id no Drive de cada arquivo guardado (base do Trello, copias): da empresa, achado uma vez por processo",
        "pre_leitura.py:_FORA": "a gravacao e a carga das copias no Drive: UMA por processo, a mesma para todos (as copias ja sao de todos)",
        "placar_core.py:_COMPLETA_FUNDO": "a leitura completa das 6h do board, por tras: UMA por processo, a mesma para todos",
        # A conferencia diaria das integracoes (30/12): tokens, certificados e
        # autorizacoes sao da EMPRESA; a faixa da Home e a mesma para todo
        # gestor, e `disparar` recusa a segunda conferencia enquanto a 1a roda.
        "saude_integracoes.py:_LEITURA": "conferencia das integracoes da empresa: UMA por processo a cada 24 h, a mesma para todos",
        "envios_do_dia.py:_ENVIO_FINAL": "envio do ML que ja saiu (shipped/delivered): nao se rele na proxima atualizacao",
        "pouco_estoque.py:_APLICANDO": "mudanca de estoque nas contas do ML e da Shopee, que sao de todos",
        # O indice dos anuncios (17/12) e das CONTAS, igual para todos; uma
        # atualizacao por processo (`em_fundo` recusa a segunda).
        "indice_anuncios.py:_ESTADO": "andamento da atualizacao do indice das contas, que sao de todos",
        "indice_anuncios.py:_INDICE": "copia em memoria do indice de anuncios, igual para todos",
        "indice_anuncios.py:_ACOES": "acoes recentes do Studio no indice de anuncios (um so, de todos), "
                                     "reaplicadas pela atualizacao rapida",
        # A gravacao da BASE DE VENDAS (18/12) e do dono, e UMA por processo
        # (`iniciar` recusa a segunda): a BASE e uma so, e duas gravando juntas
        # escreveriam na mesma linha.
        "base_vendas_gravar.py:_ESTADO": "leitura/gravacao da BASE DE VENDAS, que e uma so para todos",
        # O bipe (18/12): as linhas que ESTE processo gravou desde a ultima
        # leitura do estoque. Sao de todos, como o cache de `carregar` que
        # elas completam; `_limpar_cache` as esquece.
        "estoque.py:_ANEXADAS": "linhas gravadas desde a leitura em cache do estoque, que e de todos",
        "estoque.py:_FILA": "a fila da Saida: os bipes de TODA a equipe esperando a planilha; um gravador so, e em ordem",
        "estoque.py:_FILA_ESTADO": "o erro e o gravador dessa fila, que e uma por processo",
        # A conferencia (15/12) roda em Thread e e UMA por processo: a `vez`
        # diz de que sessao e o resultado (`adotar_conferencia`), e a segunda
        # conferencia e recusada enquanto a primeira roda.
        "excluir_anuncios_ml.py:_CONFERINDO": "conferencia das contas do ML, uma por processo, com a vez de quem pediu",
        "bling_api.py:_ABA_CACHE": "aba da planilha, uma por processo",
        # A folga de ociosidade do dia (17/12) e a CONFIGURACAO DO MES: o mesmo
        # numero para a equipe inteira. Guardar uma copia por pessoa daria N
        # leituras da mesma linha da planilha e nenhuma resposta diferente.
        "placar_core.py:_folga_cache": "folga de ociosidade configurada no mes, igual para todos",
        # As abas prontas do Excel (06/12): o arquivo e o mesmo para todos, e
        # guardar uma copia por pessoa multiplicaria a memoria sem mudar o dado.
        "pre_carga.py:_ESTADO": "copia das abas do Excel vinda do servico da TV, igual para todos",
        "pre_carga.py:_SENHA": "senha derivada do token do Trello da empresa, igual para todos",
        # A pré-leitura (29/12): as cópias das abas da empresa, as mesmas para
        # todos, e a thread que as renova — uma por processo.
        "pre_leitura.py:_ESTADO": "a thread de renovacao das copias e o dia do ultimo aquecimento, iguais para todos",
        "pre_leitura.py:_REGISTRO": "as leituras com copia (uma por funcao decorada), iguais para todos",
        "bling_api.py:_CACHE": "token do Bling, da conta e nao da pessoa",
        "bling_api.py:_CANAIS_CACHE": "canais de venda da conta",
        "bling_api.py:_SITUACOES_CACHE": "situacoes de pedido da conta",
        "imagem.py:_DESCRICAO_CACHE": "descricao de visao, com chave do produto",
        # A COPY CORRIGIDA TEM DE SER DO PROCESSO, e nao da sessao: quem a
        # grava e o chat, de DENTRO de uma Thread, onde `session_state` nao
        # existe. A chave leva o PRODUTO (`_produto_da_copy`), entao dois
        # colaboradores em produtos diferentes nao se cruzam, e o
        # `esquecer_copy_vigente` apaga so as linhas do produto dele.
        "imagem.py:_COPY_VIGENTE": "copy corrigida, com chave de produto e tipo",
        # O CENARIO DA VISAO: MESMA FAMILIA, MESMA RESPOSTA. A geracao roda em
        # thread e `session_state` nao existe la dentro; a chave leva o
        # PRODUTO (`_produto_da_copy`), entao dois colaboradores em produtos
        # diferentes nao se cruzam.
        #
        # DOIS NO MESMO PRODUTO AO MESMO TEMPO COMPARTILHAM, e isto esta dito
        # e nao escondido: quem comeca um lote apaga o cenario do lote
        # anterior DAQUELE produto, inclusive o do colega. O estrago maximo e
        # uma peca refeita no cenario da referencia do outro — a mesma
        # exposicao que `_COPY_VIGENTE` ja tem, pelo mesmo motivo, e consertar
        # de vez pede o estado da aba inteiro por sessao, que e a mudanca
        # grande ja declarada em `definir_produto_da_sessao`.
        "imagem.py:_CENARIO_VIGENTE": "cenario lido das referencias, com chave de produto e tipo",
        # Bytes de arquivo do Drive, com chave de id de arquivo. A foto de uma
        # variacao nao muda depois de cadastrada, e o id e global — dois
        # colaboradores que pedirem a mesma foto recebem a mesma foto. E
        # cache de leitura, como os do Trello e do Bling acima.
        "imagem.py:_FOTOS_DRIVE_CACHE": "bytes de foto do Drive, com chave de id de arquivo",
        "placar_core.py:_acoes_cache": "acoes do Trello, com chave de janela",
        "placar_core.py:_BASE_CRU": "historico do Trello lido por partes, um board so",
        "placar_core.py:_tempos_cache": "tempos do board, com chave",
        "placar_core.py:_MAPA_LABELS": "etiquetas do board, iguais para todos",
        "sheets.py:ID_RECUSADO": "id de planilha que o Drive recusou",
        # Capacidades da CONTA e da API: nao variam por pessoa.
        "imagem.py:_MODELO_DESCOBERTO": "modelo de imagem que a conta tem",
        "imagem.py:_FORMA_PROPORCAO": "qual campo de proporcao esta API aceita",
        "rhid_api.py:ULTIMA_ORIGEM_ABONO": "nome do campo que a RHiD usa",
        "rhid_api.py:ULTIMA_ORIGEM_BATIDAS": "nome do campo que a RHiD usa",
        "placar_core.py:ALINHAMENTO_OLD": "formato que a API do Trello devolve",
        "placar_core.py:AMOSTRA_ACAO_ETIQUETA": "amostra do formato da acao",
        "placar_core.py:DIAGNOSTICO_POR_FILTRO": "diagnostico da consulta ao Trello",
        "placar_core.py:ULTIMO_DIAGNOSTICO_ACOES": "idem, da ultima consulta",
        # Cadastro e tabelas: sao da EMPRESA, nao de quem esta olhando.
        "placar_core.py:MEMBROS_ATIVOS": "a equipe cadastrada na planilha",
        "placar_core.py:MAPA_RHID": "de nome na RHiD para usuario do Trello",
        "metas_config.py:COLUNAS": "colunas da aba de metas",
        "metas_config.py:DEFAULTS": "padroes das metas",
        "metas_config.py:LABELS": "rotulos dos campos de meta",
        "cor_pedido.py:CORES": "registro de cores, montado no import",
        # SCRIPT DE CONFERÊNCIA, E NÃO TELA (17/12). Este arquivo roda sozinho,
        # pela linha de comando (`sys.path.insert` + `os.environ.setdefault` no
        # topo): não existe processo do Streamlit compartilhado, nem segunda
        # pessoa. A pergunta do verificador — "dois colaboradores ao mesmo
        # tempo trocam isto entre si?" — não se aplica: só há um, e ele é o
        # próprio script.
        "fechar_expediente_conferencia.py:POSTS": "registro de conferencias",
        "fechar_expediente_conferencia.py:AGENDA": "registro de conferencias: quando a rotina chamou os anuncios programados (17/12)",
        "placar.py:TV_STATUS": "estado da TV, que e uma tela so para todos",
        "placar_snapshot.py:_ULTIMO_DIA": "dia do ultimo retrato gravado",
        # POR THREAD, que e o conserto desta familia.
        "log_imagem.py:_CONTEXTO": "guardado POR THREAD (ident), nao por processo",
        # Os lugares que a aba Imagem reserva na tela — o do chat e os tres
        # campos de imagem do cabecalho. Mesma fronteira do `_CONTEXTO`, e
        # pelo mesmo motivo: cada sessao do Streamlit desenha no seu thread,
        # e o conteiner de um nao pode receber o chat do outro.
        "imagem.py:_SLOTS": "guardado POR THREAD (ident), nao por processo",
        # DECLARADO COM O CUSTO, e nao escondido.
        "imagem.py:_ULTIMO_DESCARTE_LAYOUT":
            "escrito DENTRO da thread e lido pela tela depois — por thread "
            "quebraria, porque a heranca e so de quem cria para quem e criado. "
            "O pior caso e um aviso a mais na tela de alguem; o prompt enviado "
            "nao depende dele. Consertar de vez pede o valor viajando no "
            "retorno por tres assinaturas.",
    }
    _caixas = {}
    for nome in _arquivos():
        try:
            _arv_ep = ast.parse(open(nome, encoding="utf-8").read())
        except (SyntaxError, OSError):
            continue
        _mut = {}
        for _n in _arv_ep.body:
            if isinstance(_n, ast.Assign) and isinstance(
                    _n.value, (ast.Dict, ast.List, ast.Set)):
                for _t in _n.targets:
                    if isinstance(_t, ast.Name):
                        _mut[_t.id] = _n.lineno
        for _fn in [x for x in ast.walk(_arv_ep)
                    if isinstance(x, ast.FunctionDef)]:
            for _c in ast.walk(_fn):
                _alvo = None
                if (isinstance(_c, ast.Call)
                        and isinstance(_c.func, ast.Attribute)
                        and _c.func.attr in ("update", "clear", "append",
                                             "pop", "setdefault", "add")
                        and isinstance(_c.func.value, ast.Name)):
                    _alvo = _c.func.value.id
                elif isinstance(_c, ast.Assign):
                    for _t in _c.targets:
                        if (isinstance(_t, ast.Subscript)
                                and isinstance(_t.value, ast.Name)):
                            _alvo = _t.value.id
                if _alvo and _alvo in _mut:
                    _caixas[f"{nome}:{_alvo}"] = (_mut[_alvo], _fn.name)
    for _chave in sorted(_caixas):
        if _chave not in ESTADO_DE_PROCESSO:
            _ln, _quem = _caixas[_chave]
            reprova(
                f"{_chave.replace(':', ':' + str(_ln) + ' — ')} e escrito em "
                f"execucao por `{_quem}`, e e um dicionario de MODULO: no "
                "Streamlit ele e compartilhado por TODA a equipe no mesmo "
                "processo. Responda se isto e de uma pessoa ou de todas: "
                "se e de uma, guarde por thread (ver `log_imagem`) ou "
                "devolva no retorno; se e de todas, declare em "
                "ESTADO_DE_PROCESSO com o motivo.")
    # ISENCAO ORFA MENTE PARA QUEM LE DEPOIS — igual as outras duas listas.
    for _chave in sorted(ESTADO_DE_PROCESSO):
        if _chave not in _caixas:
            reprova(f"a declaracao de ESTADO_DE_PROCESSO para `{_chave}` "
                    "sobrou: essa caixa nao existe mais, e a declaracao passa "
                    "a mentir para quem ler depois")

    # ── 5-ter. O ACHADO QUE FOI MAPEADO E NAO FOI TRATADO ─────────────────
    #
    # Dono, 30/09: "eu sinceramente ainda nao entendi como mapeou isso e nao
    # resolveu (...) como me garante que nao ha outros erros que mapeou e nao
    # tratou?".
    #
    # A resposta honesta e que eu nao garanto por promessa. Naquele dia varri
    # a cadeia Studio -> Gemini, achei treze defeitos, escrevi todos numa
    # lista minha, corrigi onze e DEIXEI DOIS — entre eles o `_tem_fotos`,
    # que e uma das causas de "produto nada a ver com o original". Ficou
    # aberto por horas enquanto eu relatava "APROVADO".
    #
    # Os oito verificadores guardam o CODIGO. Nada guardava a LISTA. Achado
    # anotado num bilhete depende de eu lembrar, e a mao eu nao faco igual
    # duas vezes — e a mesma razao pela qual `checar_mutacao.py` existe.
    #
    # Entao a lista deixa de ser bilhete: `ACHADOS_ABERTOS.md` fica no
    # repositorio, e todo item aberto tem de dizer POR QUE AINDA NAO foi
    # tratado. Sem o motivo escrito, a conferencia REPROVA. "Esqueci" nao e
    # motivo — mas escrito, ele para de ser esquecimento.
    _raiz_ab = os.path.dirname(os.path.abspath(__file__))
    _lista = os.path.join(_raiz_ab, "ACHADOS_ABERTOS.md")
    if not os.path.exists(_lista):
        reprova("ACHADOS_ABERTOS.md sumiu do repositorio — e a trava que "
                "impede um defeito mapeado de ficar aberto em silencio")
    else:
        with open(_lista, encoding="utf-8") as fh:
            _txt = fh.read()
        _itens, _atual = [], None
        for _ln in _txt.split("\n"):
            if _ln.startswith("### "):
                _atual = {"titulo": _ln[4:].strip(), "onde": False,
                          "porque": False}
                _itens.append(_atual)
            elif _atual is not None:
                if _ln.startswith("ONDE:"):
                    _atual["onde"] = bool(_ln[5:].strip())
                elif _ln.startswith("POR QUE AINDA NÃO:"):
                    _atual["porque"] = bool(_ln[18:].strip())
        for _it in _itens:
            if not _it["porque"]:
                reprova(f"o achado aberto «{_it['titulo'][:60]}» nao diz POR "
                        "QUE AINDA NAO foi tratado. Achado sem motivo escrito "
                        "e defeito esperando ser esquecido — foi assim que o "
                        "`_tem_fotos` ficou aberto enquanto eu dizia verde")
            if not _it["onde"]:
                reprova(f"o achado aberto «{_it['titulo'][:60]}» nao diz ONDE "
                        "— sem arquivo nem linha, quem ler depois nao acha")

    # ── 6. O CARIMBO QUE GENTE LÊ, E O MÊS QUE O SISTEMA CALCULA ───────────
    #
    # Forma 6a. O container roda em UTC. `datetime.now()` cru SERVE quando os
    # dois lados da conta são UTC — expiração de token contra token gravado,
    # idade de cartão do Trello contra ação do Trello. Não serve em dois
    # casos, e são estes que esta varredura reprova:
    #
    #   1. o valor é LIDO POR GENTE. O Histórico carimbava 17h em cima do que
    #      o colaborador gerou às 14h.
    #   2. o valor vira MÊS ou DIA. Às 21h do dia 30 o container já está no
    #      dia 1º: o chat respondia a pontuação do mês errado, e o retrato do
    #      placar seria gravado com a data de amanhã.
    #
    # A porta única é `placar_core.agora_br()` / `hoje_br()`.
    _CARIMBO = re.compile(r"datetime\.now\(\s*\)\s*\.(strftime|date)\b")
    _VIRA_MES = re.compile(r"datetime\.now\(\s*\)(?![^\n]*timedelta)")
    # Onde o `datetime.now()` cru continua CERTO, e por quê. Comparação de
    # UTC com UTC não tem erro de fuso: trocar um lado só é que teria.
    _CONSISTENTES = CONSISTENTES_UTC
    # ── ISENTA-SE A FUNÇÃO, NUNCA O ARQUIVO ────────────────────────────
    #
    # A isenção era por ARQUIVO, com UMA exceção escrita à mão para o
    # `placar_core.py`. Isso é corrigir onde o sintoma apareceu: os outros
    # cinco continuavam isentos inteiros.
    #
    # O estrago já documentado: isentei `placar_core` "porque é onde
    # `agora_br` mora", e isso escondeu `ritmo_do_mes`, que calcula mês e dia
    # — o velocímetro da Meta Mensal perdia a cor no fim do mês.
    #
    # E o mesmo desenho estava vivo no `auth.py`: a isenção dele diz
    # "expiração de token contra token gravado, os dois em UTC", que cobre a
    # comparação — e o arquivo tem OUTRO `datetime.now()`, que escreve hora
    # legível na planilha. Hoje os dois lados são UTC e não há erro; amanhã,
    # um terceiro uso entra sem ninguém ver.
    #
    # Agora cada isenção nomeia a FUNÇÃO: "arquivo.py:funcao". Uso fora das
    # funções isentas reprova, mesmo em arquivo isento.
    import ast as _ast_utc
    for nome, fonte in ((n, f) for n in _arquivos()
                        for f in [open(n, encoding="utf-8").read()]):
        # Fora do bloco de conferência: a guarda que procura `datetime.now()`
        # contém o texto `datetime.now()`. É a sexta vez nesta base.
        corpo = fonte.split('if __name__ == "__main__":')[0]
        _isentas = {c.split(":", 1)[1] for c in _CONSISTENTES
                    if c.startswith(nome + ":")}
        # De que função é cada linha — por AST, e não por indentação.
        _dona = {}
        try:
            for _n in _ast_utc.walk(_ast_utc.parse(corpo)):
                if isinstance(_n, (_ast_utc.FunctionDef,
                                   _ast_utc.AsyncFunctionDef)):
                    for _l in range(_n.lineno,
                                    (_n.end_lineno or _n.lineno) + 1):
                        _dona.setdefault(_l, _n.name)
        except SyntaxError:
            pass
        for i, linha in enumerate(corpo.splitlines(), 1):
            codigo = re.sub(r"`[^`]*`", "", linha.split("#", 1)[0])
            if not _VIRA_MES.search(codigo):
                continue
            if _dona.get(i) in _isentas:
                continue
            reprova(
                f"{nome}:{i} (em `{_dona.get(i) or 'fora de função'}`) — "
                f"`datetime.now()` sem fuso. O container roda em "
                f"UTC: se este valor é lido por gente, sai 3h adiantado; se "
                f"vira mês ou dia, erra depois das 21h. Use "
                f"`placar_core.agora_br()` ou `hoje_br()`.")

    # ── 7. MARCADOR DE CONFLITO COMMITADO ──────────────────────────────────
    #
    # 28/09: resolvi um merge nos tres arquivos `.py` que o git listou e NAO
    # olhei o `CLAUDE.md` — que tambem estava em conflito. O arquivo subiu com
    # `<<<<<<< HEAD` dentro, e nenhum dos seis verificadores leu: todos olham
    # codigo. E a Forma 1 na resolucao de conflito.
    #
    # Varre TODO arquivo de texto, e nao so `.py`: o defeito nasceu justamente
    # no que nao e codigo.
    import glob as _glob
    for _nome in sorted(_glob.glob("*.py") + _glob.glob("*.md")
                        + _glob.glob("*.txt") + _glob.glob("*.toml")):
        if _nome in IGNORAR_CONFLITO:
            continue
        try:
            with open(_nome, encoding="utf-8") as fh:
                _linhas = fh.read().splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        for _i, _l in enumerate(_linhas, 1):
            if _l.startswith(("<<<<<<< ", ">>>>>>> ")):
                reprova(
                    f"{_nome}:{_i} — marcador de conflito de merge no arquivo "
                    f"commitado. Resolver os `.py` que o git listou e esquecer "
                    f"o resto e a Forma 1 na resolucao de conflito.")
                break

    # ── 7b. CPF DE PESSOA NO REPOSITÓRIO (25/12) ───────────────────────────
    #
    # O teste da baixa dos lembretes levou linhas REAIS do extrato do Itaú para
    # o código. Os nomes das pessoas viraram PESSOA A/B/C e os CPFs saíram —
    # e esta varredura é o que impede que o próximo teste com dado real os
    # traga de volta. Dado de banco de gente não vai para o repositório.
    import re as _re_cpf
    _rx_cpf = _re_cpf.compile(r"(?<![0-9])[0-9]{3}[.][0-9]{3}[.][0-9]{3}-[0-9]{2}(?![0-9])")
    for _nome in sorted(_glob.glob("*.py") + _glob.glob("*.md")
                        + _glob.glob("*.txt") + _glob.glob("*.toml")):
        try:
            with open(_nome, encoding="utf-8") as fh:
                _linhas = fh.read().splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        for _i, _l in enumerate(_linhas, 1):
            if _rx_cpf.search(_l):
                reprova(
                    f"{_nome}:{_i} — um CPF (três grupos de 3 dígitos com ponto, traço e 2) no repositório. "
                    f"Dado real de extrato em teste vai com a pessoa trocada por "
                    f"PESSOA A/B/C e sem CPF (25/12).")
                break

    # ── 4. O PROMPT DO PLANO ────────────────────────────────────────────────
    #
    # 28/09: as peças 7 e 8 sumiram e o produto saiu torto. A causa estava no
    # prompt do PLANO, que varredura nenhuma lia — `checar_prompts.py` monta o
    # prompt da IMAGEM. Sessenta regras verdes mediam outro texto.
    with open("checar_prompts.py", encoding="utf-8") as fh:
        varredura = fh.read()
    if "gerar_triagem_ia" not in varredura:
        reprova(
            "checar_prompts.py não lê o prompt do PLANO "
            "(`gerar_triagem_ia`). Ele decide quais peças são viáveis e qual "
            "ângulo usar — e foi ali que as peças 7 e 8 sumiram em 28/09, com "
            "os cinco verificadores verdes.")

    # ── 9. A LISTA DE CHAVES DE WIDGET QUE SOBREVIVEU AO WIDGET ─────────
    #
    # ACHADO EM 07/10, DEPOIS DE SUBIR — e o dono perguntou, com razão,
    # "achando erros mesmo depois de aplicar o @?".
    #
    # Tirei o campo "Variação de cores" do formulário da triagem e deixei a
    # chave dele em `_CAMPOS_FORM_TRIAGEM`, a lista que `_limpar_form_triagem`
    # percorre. Não quebra — `pop` de chave inexistente é mudo —, mas diz a
    # quem ler depois que o formulário tem um campo que ele não tem. E o
    # silêncio é o problema: o contrário (campo NOVO que ninguém limpa) é o
    # mesmo defeito ao contrário, e esse SIM quebra — o produto seguinte
    # herda o que foi digitado no anterior.
    #
    # O PASSO 3 DO PROTOCOLO deveria ter pegado: "qual verificador leu a
    # linha que eu mudei?". Ele é leitura, e à mão eu não faço igual duas
    # vezes — foi por isso que o `checar_mutacao` nasceu.
    #
    # POR QUE A LISTA SE PROVA SOZINHA, E NÃO É ESCOLHIDA PELO NOME: a
    # primeira versão desta varredura casava listas por `CAMPOS|FORM|CHAVES`
    # no nome, e acusou 13 listas que não são de widget — campos da API da
    # RHiD, formas de pagamento, colunas da planilha de devoluções. Alarme
    # falso ensina a ignorar o verificador, e esta base já pagou por isso.
    #
    # A lista só é tratada como "chaves de widget" quando a MAIORIA dos itens
    # dela já casa com um `key=` do mesmo arquivo: é ela que prova o que é.
    # Com o critério afinado, 1 lista é examinada e 0 acusadas sem motivo.
    _vistas_w = 0
    for _nome_w in _arquivos():
        try:
            _src_w = open(_nome_w, encoding="utf-8").read()
            _arv_w = ast.parse(_src_w)
        except (SyntaxError, OSError):
            continue
        _chaves_w = set(re.findall(r'key=["\']([^"\']+)["\']', _src_w))
        if not _chaves_w:
            continue
        for _no_w in _arv_w.body:
            if not isinstance(_no_w, ast.Assign) or not isinstance(
                    _no_w.value, (ast.List, ast.Tuple, ast.Set)):
                continue
            _itens_w = [_e.value for _e in _no_w.value.elts
                        if isinstance(_e, ast.Constant)
                        and isinstance(_e.value, str)]
            if len(_itens_w) < 3:
                continue
            _casam_w = [_i for _i in _itens_w if _i in _chaves_w]
            if len(_casam_w) <= len(_itens_w) / 2:
                continue
            _vistas_w += 1
            for _alvo_w in _no_w.targets:
                if not isinstance(_alvo_w, ast.Name):
                    continue
                _orf_w = [_i for _i in _itens_w if _i not in _chaves_w]
                if _orf_w:
                    reprova(
                        f"{_nome_w}:{_no_w.lineno} — `{_alvo_w.id}` e uma "
                        f"lista de CHAVES DE WIDGET ({len(_casam_w)} dos "
                        f"{len(_itens_w)} itens sao `key=` neste arquivo), e "
                        f"{_orf_w} nao tem widget nenhum. Ou o campo foi "
                        f"removido e a chave ficou — e ai a lista mente para "
                        f"quem ler depois —, ou a chave esta escrita errada e "
                        f"o campo nunca e limpo, e o proximo produto herda o "
                        f"que foi digitado no anterior.")
    print(f"ok    {_vistas_w} lista(s) de chave de widget varrida(s)")

    # ── TEXTO DIGITADO E TEXTO, NUNCA PADRAO (30/10) ──────────────────────
    #
    # A triagem "Porta 2 Relógio + Jóias" estava gravada, e a busca dizia
    # "nenhuma triagem encontrada". O pandas le `str.contains(x)` como
    # expressao regular por padrao: o `+` virava "repita o espaco", e o nome
    # nunca achava a si mesmo. O mesmo valia para `(`, `?`, `*` e `.`.
    #
    # Corrigir a linha que doeu e a Forma 1. Por isso a varredura e de TODO o
    # Studio: toda `.str.contains/match/fullmatch` com argumento que nao e
    # texto fixo escrito no codigo tem de dizer `regex=False`. Texto fixo fica
    # de fora — ali quem escreveu o padrao foi o programador, de proposito.
    _vistas_rx = 0
    for _nome_rx in _arquivos():
        try:
            _arv_rx = ast.parse(open(_nome_rx, encoding="utf-8").read())
        except (SyntaxError, OSError):
            continue
        for _no_rx in ast.walk(_arv_rx):
            if not (isinstance(_no_rx, ast.Call)
                    and isinstance(_no_rx.func, ast.Attribute)
                    and _no_rx.func.attr in ("contains", "match", "fullmatch")
                    and isinstance(_no_rx.func.value, ast.Attribute)
                    and _no_rx.func.value.attr == "str"
                    and _no_rx.args):
                continue
            _vistas_rx += 1
            _pad_rx = _no_rx.args[0]
            if isinstance(_pad_rx, ast.Constant) and isinstance(_pad_rx.value, str):
                continue
            _literal_rx = any(
                _k.arg == "regex" and isinstance(_k.value, ast.Constant)
                and _k.value.value is False for _k in _no_rx.keywords)
            if not _literal_rx:
                reprova(
                    f"{_nome_rx}:{_no_rx.lineno} — `.str.{_no_rx.func.attr}` "
                    f"com texto que vem de variavel e sem `regex=False`. O "
                    f"pandas le o texto como PADRAO: um nome com `+`, `(` ou "
                    f"`?` nao acha a si mesmo, e a tela diz que o dado nao "
                    f"existe. Foi a triagem \"Porta 2 Relógio + Jóias\" "
                    f"(30/10).")
    print(f"ok    {_vistas_rx} busca(s) de texto do pandas varrida(s)")

    # ── CHAVE REPETIDA EM LITERAL DE DICIONARIO (18/12) ────────────────────
    #
    # Em 17/12 TRES conversas corrigiram a mesma linha no mesmo dia, cada uma
    # na sua branch, e a `homologacao` chegou a carregar a chave
    # "fechar_expediente_conferencia.py:AGENDA" DUAS vezes dentro do
    # ESTADO_DE_PROCESSO deste arquivo, com textos diferentes. Nenhum
    # verificador reclamou: chave repetida em literal de dicionario e legal
    # em Python, e a SEGUNDA vence calada.
    #
    # E a Forma 5 no sentido literal — a mesma pergunta com duas respostas —
    # e ela nasce sozinha do fluxo de branches paralelas, sem ninguem errar.
    #
    # A VARREDURA E DE TODO LITERAL, e nao so do ESTADO_DE_PROCESSO: parar no
    # dicionario onde o sintoma apareceu e a Forma 1. Medido em 18/12: zero
    # repetidas no repositorio inteiro, entao ela nasce sem divida herdada.
    #
    # POR AST, E COMPARANDO CHAVE COM CHAVE. Por texto a guarda se acharia a
    # si mesma; e em tempo de execucao nao adianta olhar, porque o dicionario
    # JA colapsou a duplicata — `len()` nao ve o que se perdeu.
    #
    # O que ela NAO pega, dito em voz alta: chave que vem de variavel ou
    # f-string (nao da para saber aqui, e chutar seria alarme falso) e a
    # colisao entre tipos que o Python junta, como `True` e `1` — ali ela
    # trata como chaves diferentes, de proposito, para nao acusar inocente.
    #
    # E ELA LE OS `checar_*.py` TAMBEM. `_arquivos()` pula todo verificador,
    # e o ESTADO_DE_PROCESSO vive DENTRO deste arquivo: a primeira versao
    # desta guarda ficou verde com a chave duplicada de volta, porque nao
    # lia o dicionario para o qual foi escrita (Forma 3). Quem achou foi a
    # mutacao. O risco que justifica aquele `pula` e a guarda de TEXTO se
    # achar a si mesma; aqui a comparacao e chave com chave, entao nao ha.
    _vistas_ch = 0
    _alvos_ch = list(_arquivos()) + sorted(
        _n for _n in os.listdir(".")
        if _n.startswith("checar_") and _n.endswith(".py"))
    for _nome_ch in _alvos_ch:
        try:
            _arv_ch = ast.parse(open(_nome_ch, encoding="utf-8").read())
        except (SyntaxError, OSError):
            continue
        for _no_ch in ast.walk(_arv_ch):
            if not isinstance(_no_ch, ast.Dict):
                continue
            _vistas_ch += 1
            _vistos_ch = {}
            for _k_ch in _no_ch.keys:
                if not (isinstance(_k_ch, ast.Constant)
                        and isinstance(_k_ch.value,
                                       (str, int, float, bool, type(None)))):
                    continue
                _ass_ch = (type(_k_ch.value).__name__, _k_ch.value)
                if _ass_ch in _vistos_ch:
                    reprova(
                        f"{_nome_ch}:{_k_ch.lineno} — a chave "
                        f"{_k_ch.value!r} ja aparece na linha "
                        f"{_vistos_ch[_ass_ch]} do mesmo dicionario. Em "
                        f"Python isso nao da erro: a SEGUNDA vence, e a "
                        f"primeira some calada. Uma pergunta, uma resposta — "
                        f"apague a que sobra ou junte as duas. (Em 17/12 tres "
                        f"branches escreveram a mesma isencao e a "
                        f"`homologacao` ficou com ela duas vezes.)")
                else:
                    _vistos_ch[_ass_ch] = _k_ch.lineno
    print(f"ok    {_vistas_ch} literal(is) de dicionario varrido(s)")

    # ── CABEÇALHO DE TABELA ALINHADO COM O VALOR (30/10) ──────────────────
    #
    # "Centralize os valores e as colunas" (Balanço headcount): o valor ficava
    # no centro e o título à esquerda. Causa, MEDIDA no Chromium com o
    # Streamlit de verdade: `app.py` tinha `th { text-align: left !important }`,
    # que vence o `<th style="text-align:center">`. A primeira correção pôs
    # `!important` no inline — e o Streamlit APAGA a declaração inline que tem
    # `!important`: o título continuava à esquerda (eu tinha medido numa
    # página solta, fora do Streamlit — a Forma 11).
    #
    # As duas metades da regra: a regra geral do <th> não força alinhamento
    # com !important, e nenhum `<th style=...>` escrito no código usa
    # !important (ele simplesmente some). A medida no navegador é do
    # `checar_navegador.py`.
    _css_app = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py"),
                    encoding="utf-8").read()
    for _m_css in re.finditer(r"(?m)^th\s*\{([^}]*)\}", _css_app):
        if re.search(r"text-align\s*:[^;]*!important", _m_css.group(1)):
            reprova("app.py — a regra geral `th { ... }` força text-align com "
                    "!important: ela vence o alinhamento de toda tabela do Studio, "
                    "e o título fica fora do valor (Balanço headcount, 30/10).")
    _rx_th = re.compile(r'<th style="[^"]*?!important')
    for _nome_th in _arquivos():
        if os.path.basename(_nome_th).startswith("checar_"):
            continue
        try:
            _arv_th = ast.parse(open(_nome_th, encoding="utf-8").read())
        except (SyntaxError, OSError):
            continue
        for _no_th in ast.walk(_arv_th):
            if isinstance(_no_th, ast.JoinedStr):
                _txt_th = "".join(
                    _v.value if isinstance(_v, ast.Constant) else "{" + ast.unparse(_v.value) + "}"
                    for _v in _no_th.values)
            elif isinstance(_no_th, ast.Constant) and isinstance(_no_th.value, str):
                _txt_th = _no_th.value
            else:
                continue
            if _rx_th.search(_txt_th):
                reprova(f"{_nome_th}:{_no_th.lineno} — `<th style=...!important`: o "
                        f"Streamlit APAGA a declaração inline com !important, e o "
                        f"alinhamento some (medido no Chromium, 30/10).")
    print("ok    cabeçalhos de tabela alinhados de verdade")

    # ── A URL GUARDA ONDE A PESSOA ESTÁ (dono, 15/12) ──────────────────────
    #
    # «Por que algumas vezes que eu atualizo a tela ela vai para outra tela,
    # nada a ver com onde eu estava?» — porque a navegação LIA a URL e nem
    # sempre escrevia nela. Duas formas do mesmo defeito, e as duas existiam:
    #
    #   1. escrever só na TROCA (`analise_metas`): toda passada que não foi um
    #      clique deixava a URL calada, e a recarga trazia a tela de antes;
    #   2. ler e NUNCA escrever (`meu_desempenho`): a sub-aba só vivia no
    #      `session_state`, que morre quando o Railway reinicia.
    #
    # Os irmãos certos (`app.py:_navegar`, `gestao.py`) já comparavam o valor
    # com a URL A CADA PASSADA. Isto é a Forma 1: a correção existia e não
    # tinha chegado nos outros dois.
    #
    # NÃO são navegação, e por isso ficam de fora: o token de login (`_s`), o
    # da TV (`tv`), os parâmetros de volta do OAuth e os sinalizadores de uma
    # vez só, que são APAGADOS depois de lidos (`pa_abrir`, `hg_abrir`).
    _NAO_E_NAVEGACAO = {"_s", "tv", "code", "state", "pa_abrir", "hg_abrir",
                        "shop_id", "error", "error_description"}
    for _nome_u in _arquivos():
        try:
            _arv_u = ast.parse(open(_nome_u, encoding="utf-8").read())
        except (SyntaxError, OSError):
            continue
        _le, _escreve_lit, _escreve_var, _compara = set(), set(), False, set()
        for _no_u in ast.walk(_arv_u):
            # leitura: st.query_params.get(X)
            if (isinstance(_no_u, ast.Call)
                    and isinstance(_no_u.func, ast.Attribute)
                    and _no_u.func.attr == "get"
                    and isinstance(_no_u.func.value, ast.Attribute)
                    and _no_u.func.value.attr == "query_params" and _no_u.args):
                _alvo = _no_u.args[0]
                _le.add(_alvo.value if isinstance(_alvo, ast.Constant)
                        else "<variável>")
            # escrita: st.query_params[X] = ...
            if (isinstance(_no_u, ast.Subscript)
                    and isinstance(_no_u.value, ast.Attribute)
                    and _no_u.value.attr == "query_params"
                    and isinstance(_no_u.ctx, ast.Store)):
                if isinstance(_no_u.slice, ast.Constant):
                    _escreve_lit.add(_no_u.slice.value)
                else:
                    _escreve_var = True
            # sincronia: ... st.query_params.get(X) ... != ...
            if isinstance(_no_u, ast.Compare) and _no_u.ops and isinstance(
                    _no_u.ops[0], ast.NotEq):
                for _sub in ast.walk(_no_u.left):
                    if (isinstance(_sub, ast.Call)
                            and isinstance(_sub.func, ast.Attribute)
                            and _sub.func.attr == "get"
                            and isinstance(_sub.func.value, ast.Attribute)
                            and _sub.func.value.attr == "query_params"
                            and _sub.args):
                        _k = _sub.args[0]
                        _compara.add(_k.value if isinstance(_k, ast.Constant)
                                     else "<variável>")
        _le_nav = {x for x in _le if x not in _NAO_E_NAVEGACAO}
        _escreve_nav = {x for x in _escreve_lit if x not in _NAO_E_NAVEGACAO}
        # (1) escreve sem sincronizar a cada passada
        for _k in sorted(_escreve_nav):
            if _k not in _compara and "<variável>" not in _compara:
                reprova(f"{_nome_u} — escreve `{_k}` na URL mas nunca a compara "
                        f"com o valor atual: a URL só muda no clique, e a "
                        f"recarga leva a pessoa para a tela de antes. Compare "
                        f"a cada passada, como `app.py:_navegar`.")
        # (2) lê a navegação da URL e nunca escreve nela
        if _le_nav and not _escreve_nav and not _escreve_var:
            reprova(f"{_nome_u} — lê {sorted(_le_nav)} da URL e NUNCA escreve "
                    f"nela: a escolha só vive no `session_state`, que morre no "
                    f"reinício do Railway. Ler sem escrever é meia navegação.")
    print("ok    toda navegação que lê a URL também a mantém em dia")

    # ── A FILA EM TODO O ESTOQUE (Triagem, 29/12) ───────────────────────────
    # A Saída ficou rápida porque grava pela fila (`E.enfileirar_movimentos`)
    # e não espera as três idas à rede do `gravar_movimentos`. Os outros 15
    # pontos da tela continuavam síncronos: a entrada manual, o inventário e
    # a baixa esperavam ~1 s de planilha por clique — a Forma 1. Toda
    # referência a `gravar_movimentos` fora de `estoque.py` (o dono dela) e
    # fora do bloco de teste reprova, a não ser na lista abaixo, com o motivo.
    GRAVA_SINCRONO = {
        "estoque_tela.py:_ajustar":
            "fecha a contagem antiga: `fechar_contagem` marca FECHADA só depois "
            "de a planilha confirmar os ajustes — pela fila, a contagem fecharia "
            "com os ajustes ainda no ar",
        "estoque_tela.py:_gravar_resolucoes":
            "resolve trocas TUDO OU NADA contra a aba de agora: os movimentos e "
            "`atualizar_trocas` têm de passar juntos, ou nenhum",
    }
    _vistos_gs = set()
    for _nome_gs in _arquivos():
        if _nome_gs == "estoque.py":
            continue
        try:
            _arv_gs = ast.parse(open(_nome_gs, encoding="utf-8").read())
        except SyntaxError:
            continue

        def _varre_gs(no, funcao):
            if (isinstance(no, ast.If) and isinstance(no.test, ast.Compare)
                    and isinstance(no.test.left, ast.Name) and no.test.left.id == "__name__"):
                return                                   # o bloco de teste
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)) and funcao is None:
                funcao = no.name
            if isinstance(no, ast.Attribute) and no.attr == "gravar_movimentos":
                _ch = f"{_nome_gs}:{funcao}"
                if _ch in GRAVA_SINCRONO:
                    _vistos_gs.add(_ch)
                else:
                    reprova(f"{_nome_gs}:{no.lineno} — `{funcao}` grava movimento "
                            f"SÍNCRONO (`gravar_movimentos`): a tela espera ~1 s de "
                            f"planilha por clique. Use `E.enfileirar_movimentos`, ou "
                            f"ponha `{_ch}` em GRAVA_SINCRONO com o motivo.")
            for _f in ast.iter_child_nodes(no):
                _varre_gs(_f, funcao)
        _varre_gs(_arv_gs, None)
    for _ch in sorted(set(GRAVA_SINCRONO) - _vistos_gs):
        reprova(f"GRAVA_SINCRONO lista `{_ch}`, que não grava mais síncrono: "
                f"tire da lista (isenção sem dono esconde o próximo).")
    print(f"ok    movimento do Estoque grava pela fila; síncrono só em "
          f"{len(GRAVA_SINCRONO)} ponto(s) justificado(s)")

    # ── O CALLBACK DO BIPE NÃO VAI À REDE (Triagem/Testador, 31/12) ─────────
    # No Inventário, a troca de produto fazia `carregar_agora` e gravava o
    # contado DENTRO do callback do bipe: a passada esperava ~1,5 s de
    # planilha e os bipes da rajada que chegavam nela SUMIAM (5,4,4 e 4 no
    # lugar de 5). Por AST: de cada porta de entrada do bipe, toda função do
    # estoque_tela que ela alcança — e nenhuma pode chamar E.<rede>.
    _PORTAS_DO_BIPE = ("_ao_bipar", "_escolheu", "_despachar", "_bipe_na_saida", "_bipe_na_contagem",
                       "_contar", "_bipe_no_kit")
    _REDE_DO_ESTOQUE = {
        "carregar_agora", "gravar_movimentos", "gravar_produtos", "gravar_contado", "gravar_codigo",
        "gravar_trocas", "gravar_sku", "atualizar_produtos", "atualizar_codigos", "atualizar_trocas",
        "trocas_agora", "abrir_contagem", "fechar_contagem", "marcar_comprado", "salvar_foto",
        "esvaziar_fila"}
    _arv_bp = ast.parse(open("estoque_tela.py", encoding="utf-8").read())
    _fn_bp = {n.name: n for n in _arv_bp.body if isinstance(n, ast.FunctionDef)}
    for _porta in _PORTAS_DO_BIPE:
        if _porta not in _fn_bp:
            reprova(f"estoque_tela.py — a porta do bipe `{_porta}` não existe mais: "
                    f"atualize _PORTAS_DO_BIPE (guarda sem porta não vê o bipe).")
            continue
        _vistos_bp, _pilha_bp = set(), [(_porta, [_porta])]
        while _pilha_bp:
            _f_bp, _cam_bp = _pilha_bp.pop()
            if _f_bp in _vistos_bp or _f_bp not in _fn_bp:
                continue
            _vistos_bp.add(_f_bp)
            for _n_bp in ast.walk(_fn_bp[_f_bp]):
                if not isinstance(_n_bp, ast.Call):
                    continue
                _fu = _n_bp.func
                if isinstance(_fu, ast.Name) and _fu.id in _fn_bp:
                    _pilha_bp.append((_fu.id, _cam_bp + [_fu.id]))
                elif (isinstance(_fu, ast.Attribute) and isinstance(_fu.value, ast.Name)
                      and _fu.value.id == "E" and _fu.attr in _REDE_DO_ESTOQUE):
                    reprova(f"estoque_tela.py:{_n_bp.lineno} — o callback do bipe vai à rede: "
                            f"{' > '.join(_cam_bp)} chama E.{_fu.attr}. A passada espera a "
                            f"planilha e o bipe que chega nela some. Use a fila "
                            f"(E.enfileirar_movimentos / E.enfileirar_contado) e E.carregar().")
    print(f"ok    {len(_PORTAS_DO_BIPE)} porta(s) do bipe sem ida à rede")

    for _m in _conferir_isentos():
        reprova(_m)
    for _m in _gemeas_do_placar():
        reprova(_m)

    print()
    if falhas:
        print(f"FALHA  {len(falhas)} correção(ões) que não chegaram em todo "
              f"lugar.\n       A correção se aplica ao ALCANCE da regra, não "
              f"ao lugar onde o sintoma apareceu.")
        return 1
    print("ok    toda capacidade existe em todos os irmãos dela")
    return 0


if __name__ == "__main__":
    sys.exit(main())
