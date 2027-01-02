"""checar_mutacao.py — o sétimo verificador: as guardas vêem o defeito?

POR QUE ELE EXISTE
------------------
Dono, 28/09, depois da terceira rodada de conferência seguida:

    "Tem certeza? Você falou isso da primeira vez, mandei revisar e pegou
     novos dois erros quando tinha acabado de revisar!"

Ele está certo, e a medição dá razão a ele. Em três rodadas do protocolo, os
seis verificadores acharam ZERO defeitos novos; o passo 5 — feito à mão —
achou quatro. Os seis rodam igual sempre; os passos 4 (mutação) e 5 (mapa de
risco) dependiam de eu lembrar, e à mão eu não faço igual duas vezes.

Este arquivo tira o passo 4 da mão. Cada entrada de `MUTACOES` é um defeito
REAL que já aconteceu nesta base: o arquivo, o trecho certo, o trecho errado,
e quem deveria reprovar. Ele reintroduz o defeito, roda o verificador, e
exige VERMELHO. Guarda que fica verde com o defeito de volta nunca foi
guarda — e três desta base nasceram assim.

REGRA DE OURO DAQUI: o arquivo é sempre restaurado, inclusive quando algo
explode no meio. Um verificador que deixa o repositório mutado é pior do que
não ter verificador nenhum.
"""
import os
import subprocess
import sys
import time
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))

# (nome, arquivo, trecho CERTO, trecho ERRADO, comando que tem de reprovar)
#
# O trecho certo tem de aparecer UMA vez. Se aparecer zero, o código mudou e
# esta entrada virou letra morta — e isso também é reprovado, porque mutação
# que não se aplica dá a impressão de cobertura que não existe.
MUTACOES = [
    # ── A VARREDURA DE 28/10, sobre a codificacao de imagem inteira ──────
    (
        'o chat volta a ler o anexo por conta propria (o DeletedFile sumia calado)',
        "chat_assistente.py",
        [('                imagens_bytes, _, _av_an, _er_an = _img_an.revisar_anexos(anexos)',
          '                imagens_bytes = [a.getvalue() for a in anexos]')],
        None,
        ["python3", "chat_assistente.py"],
    ),
    (
        'o re-run da triagem volta a ler a chave crua, e nao destrava nada',
        "imagem.py",
        [('        cfg = config_da_geracao()\n        if cfg and cfg.get("tipos"):',
          '        cfg = st.session_state.get("img_triagem_config")\n'
          '        if cfg and cfg.get("tipos"):')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        # O COMANDO MEDE O LADO DO CHAT, entao quem o pega e o auto-teste do
        # chat — nao o `checar_tela`, que desenha a aba. Apontar para o
        # verificador errado deixa a entrada verde por acidente.
        'o chat volta a dizer "nao ha triagem" com o plano na tela',
        "chat_assistente.py",
        [('        cfg = _da_geracao("config")\n        if not cfg:',
          '        cfg = st.session_state.get("img_triagem_config")\n'
          '        if cfg is None:')],
        None,
        ["python3", "chat_assistente.py"],
    ),
    (
        # `checar_impacto` reprovou `get_ociosidade_mes` por nao ter guarda
        # nenhuma, com NOVE leituras em `analise_metas.py`. A guarda minima
        # mede a invariante que o proprio codigo diz ser o ponto: a hora
        # abonada sai dos DOIS lados. Saindo so do numerador, o percentual
        # cai duas vezes pela mesma hora — numero errado no cartao de alguem.
        'a hora abonada volta a sair so do numerador da ociosidade',
        "relogio_ponto.py",
        [('            hd = max(hd - sum(float(v or 0) for v in _abono_mes.values()), 0)\n'
          '            ocio = max(hd - tc, 0)',
          '            ocio = max(hd - tc, 0)\n'
          '            ocio = max(ocio - sum(float(v or 0) for v in _abono_mes.values()), 0)')],
        None,
        ["python3", "relogio_ponto.py"],
    ),
    (
        'o campo de escrever volta a rolar a tela a cada resposta',
        "chat_assistente.py",
        [('        with st.form(key="ms_chat_form", clear_on_submit=True, border=False):',
          '        if True:\n            st.chat_input("Digite sua mensagem…")')],
        None,
        ["python3", "chat_assistente.py"],
    ),
    # ── 27/10: "quero que as imagens aparecam no chat" ───────────────────
    (
        'a peca gerada volta a nao aparecer na conversa',
        "imagem.py",
        [('                        mostrar_no_chat(f"🖼️ **{tipo}** — pronta.",\n'
          '                                        peca=len(galeria))\n',
          '')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'a conversa volta a nao desenhar a peca de cada fala',
        "chat_assistente.py",
        [('                        _n_peca = msg.get("peca")',
          '                        _n_peca = None')],
        None,
        ["python3", "chat_assistente.py"],
    ),
    (
        'um anexo no chat volta a apagar a conversa inteira do disco',
        "rascunho.py",
        [('            valor = _so_o_que_cabe_em_json(valor)\n'
          '            if valor in (None, "", [], {}):\n'
          '                continue',
          '            continue')],
        None,
        ["python3", "rascunho.py"],
    ),
    (
        'a galeria volta para o fim da pagina, longe da conversa',
        "imagem.py",
        [('    _slot_galeria = reservar_slot_das_fotos("galeria", st.container())',
          '    _slot_galeria = st.container()\n'
          '    reservar_slot_das_fotos("galeria", st.container())')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o duplo volta a nao seguir o `with` do container',
        "checar_tela.py",
        [('        _PILHA_DE_CONTAINERS.append(self)\n        return self.valor',
          '        return self.valor')],
        None,
        ["python3", "checar_tela.py"],
    ),
    # ── 27/10, EM PRODUCAO: "o chat nao tem acesso as informacoes" ───────
    #
    # O dono anexou tres fotos do produto, pediu no chat para refazer a peca
    # 5, e ouviu "O Studio nao tem nenhuma nesta sessao" — com as tres fotos
    # na tela. O campo de upload nunca escrevia `img_fotos_originais`: ela so
    # era preenchida DEPOIS de uma geracao rodar neste processo. A aba sabia
    # das fotos, o chat nao.
    (
        'a porta das fotos volta a nao olhar o disco (o caso do reinicio)',
        "imagem.py",
        [('    if usuario:\n'
          '        try:\n'
          '            import rascunho as _rasc_fp\n'
          '            fotos = [f["bytes"] for f in (_rasc_fp.carregar_fotos(usuario) or [])\n'
          '                     if f.get("bytes")]\n'
          '        except Exception:\n'
          '            fotos = []\n'
          '        if fotos:\n'
          '            st.session_state["img_fotos_originais"] = fotos\n'
          '            return fotos\n'
          '    return []',
          '    return []')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a porta das fotos volta a ignorar a config da geracao',
        "imagem.py",
        [('    if fotos:\n'
          '        st.session_state["img_fotos_originais"] = fotos\n'
          '        return fotos\n'
          '\n'
          '    if usuario:',
          '    if False:\n'
          '        st.session_state["img_fotos_originais"] = fotos\n'
          '        return fotos\n'
          '\n'
          '    if usuario:')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'os tres campos de imagem voltam para o fim da pagina',
        "imagem.py",
        [('            fotos_upload = _slot_fotos.file_uploader(',
          '            fotos_upload = st.file_uploader(')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o botao que gasta a geracao some de perto da conversa',
        "imagem.py",
        [('                    if st.button("🔍 Analisar e gerar esta imagem",\n'
          '                                 type="primary", use_container_width=True,\n'
          '                                 key="btn_gerar_na_conversa"):',
          '                    if False:')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a lateral some sem ter como voltar — e o Sair mora la dentro',
        "imagem.py",
        [('        if st.button("☰ Menu" if _lateral_escondida else "☰ Esconder menu",\n'
          '                     key="btn_lateral_imagem", use_container_width=True,',
          '        if False and st.button("☰ Menu",\n'
          '                     key="btn_lateral_imagem", use_container_width=True,')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o duplo da conferencia volta a nao saber que container tem metodos',
        "checar_tela.py",
        # A ANCORA MUDOU na mesma tarde: o `__getattr__` passou a ANOTAR
        # quais chaves foram desenhadas atraves do container, porque "o campo
        # existe" nao e a mesma pergunta que "o campo esta no cabecalho".
        [('    def __getattr__(self, nome):\n'
          '        _dentro = object.__getattribute__(self, "valor")',
          '    def _sem_delegar(self, nome):\n'
          '        _dentro = object.__getattribute__(self, "valor")')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o app.py volta a desenhar o chat so na barra lateral',
        "app.py",
        [('        _lugar_do_chat = _mod_imagem.slot_do_chat()',
          '        _lugar_do_chat = None')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o app.py para de zerar o lugar do chat em cada passada',
        "app.py",
        [('        _mod_imagem_zerar.esquecer_slot_do_chat()',
          '        pass')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o estilo do Limpar Chat volta a valer so na barra lateral',
        "app.py",
        [('.st-key-ms_limpar_chat [data-testid="stBaseButton-secondary"],',
          'section[data-testid="stSidebar"] .st-key-ms_limpar_chat '
          '[data-testid="stBaseButton-secondary"],')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o rotulo da peca do album volta a vir com o numero do arquivo',
        "imagem.py",
        [('    partes = nome.split(" - ", 1)\n'
          '    if len(partes) == 2 and partes[0].strip().isdigit():\n'
          '        return partes[1].strip() or nome\n'
          '    return nome',
          '    return nome')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        # A MUTACAO ANTERIOR NAO REINTRODUZIA DEFEITO NENHUM: desligar o `if`
        # dava o mesmo retorno, porque a listagem que falha devolve lista
        # vazia de qualquer jeito. Alarme falso ensina a ignorar o
        # verificador. Agora ela mexe na linha que DECIDE se a falha chega a
        # quem chamou.
        'a falha do Drive volta a morrer dentro da funcao do album',
        "imagem.py",
        [('    _diag = {} if diagnostico is None else diagnostico',
          '    _diag = {}')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'o album da pasta achada volta a sair vazio quando a listagem falha',
        "imagem.py",
        [('    if _diag.get("erro"):\n'
          '        return (pasta_id, pasta_nome), [], []',
          '    if _diag.get("erro"):\n'
          '        return ("", ""), [], []')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'o chat volta para a barra lateral de 284px',
        "imagem.py",
        # A ANCORA MUDOU na mesma tarde: os lugares reservados passaram a ser
        # guardados POR THREAD, e nao num dicionario de modulo compartilhado
        # por toda a equipe — foi o `checar_alcance` que cobrou, e o defeito
        # era real (o chat de um podia cair no conteiner do outro). O defeito
        # medido aqui continua o mesmo: o lugar nao e guardado, e o chat volta
        # para a barra lateral de 284px.
        [('    _meus_slots()["chat"] = slot\n    return slot',
          '    return slot')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o resumo da esquerda deixa de ser desenhado',
        "imagem.py",
        [('    with st.container(key="img_resumo_esquerda"):\n'
          '        _desenhar_resumo_dentro(resumo)',
          '    if False:\n        _desenhar_resumo_dentro(resumo)')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o resumo volta a listar o campo que veio vazio',
        "imagem.py",
        [('        valor = str(fonte.get(chave) or "").strip()\n'
          '        if valor:\n'
          '            sei.append((rotulo, valor))',
          '        valor = str(fonte.get(chave) or "").strip()\n'
          '        sei.append((rotulo, valor))')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'o texto do preset volta a ser mostrado como pedido do colaborador',
        "imagem.py",
        [('    if instrucao and instrucao == str(PRESETS.get(pedido[0] if pedido else "", "")):\n'
          '        instrucao = ""\n',
          '')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'a contagem das fotos volta a sair da chave escrita DEPOIS',
        "imagem.py",
        [('    quantas = fotos if fotos is not None else len(_ler("img_fotos_originais", list))',
          '    quantas = len(_ler("img_fotos_originais", list))')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'o chat volta a ficar sem comando nenhum com so o produto aberto',
        "chat_assistente.py",
        [('    if not (tem_titulos or tem_desc or tem_imgs or tem_produto):',
          '    if not (tem_titulos or tem_desc or tem_imgs):')],
        None,
        ["python3", "chat_assistente.py"],
    ),
    (
        'o rotulo da peca que nao existe volta a virar o mais parecido',
        "chat_assistente.py",
        [('    palavras = re.findall(r"[a-zà-ú]{4,}", baixo)\n'
          '    if palavras:\n'
          '        for rotulo in lista:\n'
          '            alvo = rotulo.lower()\n'
          '            if all(p in alvo for p in palavras):\n'
          '                return rotulo\n'
          '    return ""',
          '    palavras = re.findall(r"[a-zà-ú]{4,}", baixo)\n'
          '    if palavras:\n'
          '        for rotulo in lista:\n'
          '            alvo = rotulo.lower()\n'
          '            if any(p in alvo for p in palavras):\n'
          '                return rotulo\n'
          '    return ""')],
        None,
        ["python3", "chat_assistente.py"],
    ),
    (
        'a variacao volta a entrar na fila sem a foto do modelo novo',
        "chat_assistente.py",
        [('        ref_v = referencia_do_pedido(st.session_state.get("ms_chat_hist"))\n'
          '        if not ref_v:',
          '        ref_v = referencia_do_pedido(st.session_state.get("ms_chat_hist"))\n'
          '        if False:')],
        None,
        ["python3", "chat_assistente.py"],
    ),
    (
        'a variacao volta a refazer a peca inteira em vez de so o produto',
        "chat_assistente.py",
        [('            "MESMA PEÇA, OUTRO MODELO DO PRODUTO. O produto novo é o da foto "\n'
          '            "anexada. Cenário, iluminação, enquadramento, posição do produto, "\n'
          '            "textos e layout têm de ficar IDÊNTICOS aos da peça atual — a "\n'
          '            "única diferença é o produto."',
          '            "Troque o produto pelo da foto anexada."')],
        None,
        ["python3", "chat_assistente.py"],
    ),
    (
        'a descricao da peca pedida no chat para de chegar ao campo da tela',
        "imagem.py",
        [('            if _pedido_pecas.get("descricao"):\n'
          '                st.session_state[f"img_instr_{_tipos_ped[0]}"] = str(\n'
          '                    _pedido_pecas["descricao"])\n',
          '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a aba volta a abrir no Selecionar mesmo com UMA peca pedida',
        "imagem.py",
        [('        if len(_tipos_ped) == 1:', '        if False:')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o Novo Produto volta a limpar so as fotos do campo "produto"',
        "rascunho.py",
        [('    shutil.rmtree(os.path.join(_pasta(usuario), FOTOS), ignore_errors=True)\n'
          '    return None',
          '    shutil.rmtree(_pasta_fotos(usuario, "produto"), ignore_errors=True)\n'
          '    return None')],
        None,
        ["python3", "rascunho.py"],
    ),
    (
        'o Novo Produto volta a deixar o produto velho no trabalho.json',
        "rascunho.py",
        [('    try:\n'
          '        caminho = _caminho_trabalho(usuario)\n'
          '        if os.path.exists(caminho):\n'
          '            os.remove(caminho)\n'
          '    except Exception:\n'
          '        pass\n'
          '    return None',
          '    return None')],
        None,
        ["python3", "rascunho.py"],
    ),
    (
        'o campo do formulario da equipe volta a nao ter chave por pessoa',
        "admin.py",
        [('                              key=f"eq_user_{_k}",\n',
          '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a confirmacao da remocao volta a valer para outra pessoa',
        "admin.py",
        [('                key=f"eq_rm_conf_{_k}",\n',
          '                key="eq_rm_conf",\n')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a Reserva volta a ficar fora do Balanco headcount',
        "headcount.py",
        [('    _rt.conteudo(usuario_logado)\n', '    pass\n')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o card do colaborador volta a ter a conta do bonus propria',
        "analise_metas.py",
        [('            meta_col_batida = _b["col"]\n',
          '            meta_col_batida = _sit_pen["bateu_col"] and _entra_col\n')],
        None,
        ["python3", "analise_metas.py"],
    ),
    (
        'as devolucoes voltam a puxar os ultimos meses quando o mes nao tem',
        "home_gestao.py",
        [('    linhas_top, sub_top = (dev_mes or []), "no mês"\n',
          '    linhas_top, sub_top = (dev_mes or dev_todas), "no mês"\n')],
        None,
        ["python3", "home_gestao.py"],
    ),
    (
        'a fatura do cartao volta a gravar as linhas sem classificar',
        "extratos_tela.py",
        [('            classificados, _conta_fat, _comp, usuario_logado)\n',
          '            lancs, _conta_fat, _comp, usuario_logado)\n')],
        None,
        ["python3", "extratos_tela.py"],
    ),
    (
        'as assinaturas voltam a ser conferidas no mes que acabou de comecar',
        "assinaturas_tela.py",
        [('    atual = mes_conferido()\n', '    atual = _meses_recentes(1)[0]\n')],
        None,
        ["python3", "assinaturas_tela.py"],
    ),
    (
        'o LPV negativo volta a ser regravado pelo Salvar',
        "financeiro.py",
        [('                "em branco."))\n            lpv = None\n',
          '                "em branco."))\n')],
        None,
        ["python3", "financeiro.py"],
    ),
    (
        'a Monique volta ao quadro CLT',
        "colaboradores.py",
        [('    {"funcionario": "Gabriel", "cargo": "Analista de Marketing",\n'
          '     "salario_base": 3000.00, "registrado": "Sim"},\n',
          '    {"funcionario": "Gabriel", "cargo": "Analista de Marketing",\n'
          '     "salario_base": 3000.00, "registrado": "Sim"},\n'
          '    {"funcionario": "Monique", "registrado": "Não",\n'
          '     "salario_base": 2400.00, "no_aporte": "Não"},\n')],
        None,
        ["python3", "colaboradores.py"],
    ),
    (
        # 05/10, na planilha do dono: lucro liquido = MARGEM C. - LPV.
        'o lucro liquido deixa de descontar o LPV',
        "home_gestao.py",
        [('    _ll_venda = (_mc_venda - _lpv) if (_mc_venda is not None and _lpv) else None\n',
          '    _ll_venda = _mc_venda if (_mc_venda is not None and _lpv) else None\n')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o LPV volta a esquecer o nao operacional (PRONAMPs)',
        "lpv_mensal.py",
        [('    partes = {"custo fixo": custo_fixo, "folha da gerência": folha_gerencia,\n'
          '              "assinaturas": assinaturas, "não operacional": nao_operacional}\n',
          '    partes = {"custo fixo": custo_fixo, "folha da gerência": folha_gerencia,\n'
          '              "assinaturas": assinaturas}\n')],
        None,
        ["python3", "lpv_mensal.py"],
    ),
    (
        'o LPV em uso volta a ser o custo operacional por venda',
        "financeiro.py",
        [('            meses, _erro = _lm.lpv_do_ano(ano)\n',
          '            meses, _erro = _lm.custo_operacional_do_ano(ano)\n')],
        None,
        ["python3", "financeiro.py"],
    ),
    (
        'grade da gerencia nao salva volta a entrar como zero no LPV',
        "lpv_mensal.py",
        [('            None if cache["fs"][0].empty else\n',
          '            0.0 if cache["fs"][0].empty else\n')],
        None,
        ["python3", "lpv_mensal.py"],
    ),
    (
        'o titulo "Home" volta a empurrar os graficos para baixo',
        "home_gestao.py",
        [('    # O painel já abre com o mês e a fonte dos números, que é o que orienta.\n',
          '    # O painel já abre com o mês e a fonte dos números, que é o que orienta.\n'
          '    st.markdown("### 🏠 Home")\n')],
        None,
        ["python3", "home_gestao.py"],
    ),
    (
        'a baixa do cheque volta a ignorar a folha na descricao do Itau',
        "cheques.py",
        [('            if id(lan) in usados or _num_cheque(lan) != folha:\n',
          '            if True:\n')],
        None,
        ["python3", "cheques.py"],
    ),
    (
        'a tela de Cheques volta a so conferir no anexo do extrato',
        "cheques_tela.py",
        [('        _feitas, _duv_ch, _err_ch = _ch.conferir_com_extratos(\n'
          '            usuario_logado, linhas)\n',
          '        _feitas, _duv_ch, _err_ch = 0, [], []\n')],
        None,
        ["python3", "cheques.py"],
    ),
    (
        'cheque compensado dias depois volta a nunca dar baixa sozinho',
        "cheques.py",
        [('        if len(cand) == 1 and not mesmos:\n', '        if False:\n')],
        None,
        ["python3", "cheques.py"],
    ),
    (
        'o custo fixo do mes volta a ignorar o valor real do extrato',
        "previsto.py",
        [('    return _cr.total_custo_fixo(grade, _aj.carregar(), ano, mes, _cr.carregar())\n',
          '    return round(float(_aj.aplicar(grade, _aj.carregar(), "custo_fixo", ano, mes)), 2)\n')],
        None,
        ["python3", "custo_real.py"],
    ),
    (
        'PIX recebido volta a contar como cobranca do custo fixo',
        "custo_real.py",
        [('            if _num(l.get("valor")) < 0:\n                fora.append(l)\n',
          '            if _num(l.get("valor")):\n                fora.append(l)\n')],
        None,
        ["python3", "custo_real.py"],
    ),
    (
        'o anexo do extrato volta a nao conferir o custo fixo',
        "extratos_tela.py",
        [('        _, _feitas_cr, _erro_cr = _cr.conferir_meses(_meses)\n',
          '        _, _feitas_cr, _erro_cr = [], 0, ""\n')],
        None,
        ["python3", "custo_real.py"],
    ),
    (
        'abono e atestado voltam a nao contar como horas trabalhadas',
        "analise_metas.py",
        [('                  + float(p.get("min_abono", 0.0) or 0.0))\n        _falta = max(',
          '                  + 0.0)\n        _falta = max(')],
        None,
        ["python3", "analise_metas.py"],
    ),
    (
        'tolerancia volta a reprovar a meta antes da regra nova',
        "analise_metas.py",
        [('    fora.append(("tolerâncias (não computadas até definição)", None))\n',
          '    fora.append(("tolerâncias (não computadas até definição)", p["tol"] <= tol_lim))\n')],
        None,
        ["python3", "analise_metas.py"],
    ),
    (
        'o abono do dia de atestado volta a ficar fora das horas',
        "relogio_ponto.py",
        [('            acc["abono_total_min"] += float(reg.get("minutos_abonados") or 0)\n', '')],
        None,
        ["python3", "relogio_ponto.py"],
    ),
    (
        'a UNI. CONT. (a UC) volta a ser somada como quantidade',
        "base_vendas.py",
        [('    "unidades": ("quantidade",),\n', '    "unidades": ("uni cont",),\n')],
        None,
        ["python3", "base_vendas.py"],
    ),
    (
        'o vale-transporte por pessoa volta a sumir do Ajuste de valor',
        "ajustes.py",
        [('         ["colaboradores", "vale_transporte"])\n',
          '         ["colaboradores"])\n')],
        None,
        ["python3", "ajustes.py"],
    ),
    (
        'o log volta a gravar produto vazio na geracao pelo codigo',
        "imagem.py",
        # A ancora acompanhou a correcao de 05/10: o `produto` passou a sair
        # de `definir_produto_da_sessao`, a porta unica. O defeito medido e o
        # mesmo — a marcacao sai e o log grava produto vazio.
        [('                try:\n                    import log_imagem as _li_ger\n                    _li_ger.marcar_contexto(\n                        produto=definir_produto_da_sessao(\n                            cfg.get("nome_produto", ""),\n                            codigo=cfg.get("codigo", "")),\n                        usuario=usuario_logado)\n                except Exception:',
          '                try:\n                    pass\n                except Exception:')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'o caminho Responses+tools volta a morrer no parametro recusado',
        "imagem.py",
        [('                        _qual = parametro_recusado(_e_par, list(_tools_cfg))',
          '                        _qual = ""')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'o caminho images.edit volta a morrer no parametro recusado',
        "imagem.py",
        [('                        _qual_e = parametro_recusado(_e_pe, list(_args_edit))',
          '                        _qual_e = ""')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        'o chat volta a anunciar a acao em duas vozes',
        'chat_assistente.py',
        [('            texto_final = sem_anuncio_de_acao(resposta)',
          '            texto_final = resposta')],
        None,
        ['python3', 'chat_assistente.py', '--autoteste'],
    ),
    (
        'a referencia anexada volta a se perder no refazer',
        'chat_assistente.py',
        [('                        {"num": foto_num, "instrucao": instrucao,\n                         "referencia": referencia_do_pedido(\n                             st.session_state.get("ms_chat_hist"))})',
          '                        {"num": foto_num, "instrucao": instrucao})')],
        None,
        ['python3', 'chat_assistente.py', '--autoteste'],
    ),
    (
        'o refazer volta a mandar so as fotos, sem a referencia',
        'imagem.py',
        [('                          args=(_prompt, _fotos_desta, _r),',
          '                          args=(_prompt, _fotos_rf, _r), daemon=True).start()')],
        None,
        ['python3', 'imagem.py', '--autoteste'],
    ),
    # ── 01/10: O ROTEADOR AJUSTAR x REFAZER ──────────────────
    #
    # "mudar a quantidade de divisorias para 6" ia para o ajuste fino,
    # que e edicao cirurgica: ele nao recompoe geometria e devolve a
    # imagem INTACTA, sem erro. Quatro rodadas assim, e o Studio
    # anunciando "instrucao enviada" em todas.
    (
        "o chat volta a decidir sozinho entre ajustar e refazer",
        "chat_assistente.py",
        [('            _modo_rot, _por_rot = _img_rot.classificar_edicao(instrucao)',
          '            _modo_rot, _por_rot = "ajustar", ""')],
        None,
        ["python3", "chat_assistente.py", "--autoteste"],
    ),
    (
        "mudar a quantidade de pecas volta a ser tratado como retoque",
        "imagem.py",
        [('    (r"(?:quantidade|n[úu]mero)\\s+de\\s+\\w+|"\n     r"\\b\\d+\\s+"\n     r"(?:divis[óo]ri|nicho|comparti|al[çc]a|gaveta|prateleira|furo|"\n     r"bot[ãa]o|bot[õo]es|pe[çc]a)",\n     "muda a quantidade de peças do produto"),',
          '    (r"ZZZ_NUNCA_CASA_ZZZ",\n     "muda a quantidade de peças do produto"),')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 01/10: O AJUSTE RECUSAVA TODO PEDIDO QUE MEXESSE NO PRODUTO ────
    #
    # Cinco pedidos do dono em sequencia, todos recusados: "mudar a cor
    # interior para preta", "6 divisorias". Mensagem, cinco vezes: "toda vez
    # o produto mudava junto, e produto errado e pior que peca sem
    # correcao".
    #
    # O produto mudava porque ELE PEDIU que mudasse. Tres vozes proibiam o
    # pedido ao mesmo tempo: o booleano `produto_alterado` do juiz, o
    # cabecalho "O PRODUTO NAO E PARTE DO AJUSTE — regra acima de qualquer
    # instrucao", e a `_trava_cor_produto` colada sem olhar o pedido.
    (
        "o ajuste volta a aceitar sem olhar se mudou o que ninguem pediu",
        "imagem.py",
        [('        if veredito.get("feito") and not _colateral and not _dano_produto:',
          '        if veredito.get("feito"):')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        "a trava de cor volta a proibir o que o pedido mandou mudar",
        "imagem.py",
        # A ancora perdeu o `cor_do_produto_atual()`: ele lia a tela de
        # dentro da thread e saiu daqui (05/10). O defeito medido e o
        # mesmo — a trava volta a valer mesmo quando o pedido fala de cor.
        [('    _trava = ("" if _pedido_fala_de_cor(instrucao) else\n'
          '              _trava_cor_produto(cor_produto))\n'
          '    if _pedido_fala_de_cor(instrucao):',
          '    _trava = _trava_cor_produto(cor_produto)\n'
          '    if False:')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        "a revisao de texto volta a redesenhar sem ninguem julgar o resultado",
        "imagem.py",
        [('    if relato.get("ok") and img_ok is not None and img_ok != img:',
          '    if False:')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 01/10: AS QUATRO ROTAS DE EMERGENCIA DA ANALISE EXTERNA ────────
    #
    # Segunda rodada da auditoria. O ChatGPT nomeou o padrao melhor do que
    # eu: *"o risco principal agora e deixar ROTAS DE EMERGENCIA reabrirem
    # decisoes que o planejador ja deveria ter encerrado"*. Quatro delas
    # estavam vivas, e as quatro viraram entrada aqui.
    (
        "o prompt volta a dizer que um bloco a menos esta bom",
        "imagem.py",
        # A ANCORA MUDOU EM 02/10, e o verificador reprovou a entrada velha —
        # com razao: ela apontava para "o conteúdo de cada cartão já veio
        # pronto", redacao que saiu quando a REGRA DE TEXTO REAL virou
        # `INSTRUCAO_TEXTO_REAL`, compartilhada pelo cartao e pelo callout.
        # Entrada que nao se aplica mais da impressao de cobertura que nao
        # existe, e e isso que ele cobra.
        [("- NÃO INVENTE TEXTO: o que se escreve já veio pronto no bloco de TEXTO",
          "  Bloco a menos é melhor que bloco com texto inventado.\n- NÃO INVENTE TEXTO: o que se escreve já veio pronto no bloco de TEXTO")],
        None,
        ["python3", "checar_comunicacao.py"],
    ),
    (
        "o ingles volta a dizer 'no maximo N' onde o portugues diz 'exatamente N'",
        "imagem.py",
        [("        + ((f\"- EXACTLY {_max_blocos} information element(s) — \"\n"
          "            f\"never fewer, never more, never merged\\n\"\n"
          "            if _pedidos_fechados else\n"
          "            f\"- Maximum {_max_blocos} information elements if text present — never cluttered\\n\")",
          "        + ((f\"- Maximum {_max_blocos} information elements if text present — never cluttered\\n\"\n"
          "            if True else\n"
          "            f\"- Maximum {_max_blocos} information elements if text present — never cluttered\\n\")")],
        None,
        ["python3", "checar_comunicacao.py"],
    ),
    (
        "o pedido de quadrada volta a ter plano B silencioso",
        "imagem.py",
        [("                # A FORMA \"SEM PROPORCAO\" SAIU DAQUI, EM 01/10.",
          "                (\"sem proporcao\", {\"responseModalities\": [\"IMAGE\"]}),\n"
          "                # A FORMA \"SEM PROPORCAO\" SAIU DAQUI, EM 01/10.")],
        None,
        ["python3", "checar_comunicacao.py"],
    ),
    (
        "sem copy, o prompt volta a PEDIR bloco de texto que ninguem escreveu",
        "imagem.py",
        # O DEFEITO MUDOU DE FORMA EM 02/10, E A ENTRADA MUDA COM ELE.
        #
        # Ate aqui esta entrada media "o prompt volta a mandar uma FAIXA de
        # blocos". Mas fechar o NUMERO nunca foi o conserto: com `textos: []`
        # no plano, o prompt mandava desenhar N cartoes e nao dava palavra
        # nenhuma para por neles. O Gemini escreveu a DESCRICAO DO CAMPO
        # dentro do cartao — "TITULO CURTO EM CAIXA ALTA: TEXTURA UNICA E
        # PROFUNDA" — e inventou sete cotas na peca 5.
        #
        # Hoje, sem copy, a peca sai SEM TEXTO. A mutacao reintroduz o pedido.
        # A FRASE VIROU `MARCA_SEM_COPY` (imagem.py:284), porque tres
        # leitores a procuravam por texto cru e um deles ficou para tras.
        # A ancora acompanha a constante: entrada presa em texto que nao
        # existe mais nao muta nada, e "passa" sem medir.
        [('    return (MARCA_SEM_COPY + " o plano voltou sem texto para ela. "',
          '    return (f"- Esta peça tem exatamente {maximo} bloco(s) de texto. "\n'
          '            f"Não acrescente nenhum outro, e não entregue menos.")\n'
          '    return (MARCA_SEM_COPY + " o plano voltou sem texto para ela. "')],
        None,
        # O COMANDO E O AUTOTESTE DO `imagem.py`, E NAO O `checar_comunicacao`.
        #
        # A primeira versao desta entrada apontava para o `checar_comunicacao`
        # e ficou VERDE com o defeito de volta — ele monta os prompts COM
        # copy, entao o caminho "sem copy" nunca e percorrido. O verificador
        # estava certo em reprovar a entrada: guarda que nao passa pela linha
        # mutada nao e guarda.
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 01/10: A REFERENCIA DE LAYOUT MANDAVA NA QUANTIDADE DE CARTOES ──
    #
    # ACHADO PELO CHATGPT, lendo o CODIGO_GERACAO_DE_IMAGEM.txt que o dono
    # mandou analisar. Ele escreveu: *"o codigo ainda contem 'a referencia de
    # layout manda na quantidade de blocos' e, depois, uma regra que permite
    # usar menos cartoes se nao couber; isso devolve ao Gemini uma decisao
    # que deveria estar fechada antes da chamada"*. Estava certo nas duas.
    #
    # A REGRA DE DENSIDADE tinha, em itens vizinhos, sem linha em branco:
    #
    #     - QUANDO HOUVER IMAGEM DE REFERENCIA DE LAYOUT, ELA MANDA.
    #       Reproduza a mesma quantidade de blocos (...) mesmo que sejam 5 ou
    #       6 blocos. (...) qualquer numero abaixo desta regra nao se aplica.
    #     - Esta peca tem exatamente 1 bloco(s) de texto.
    #
    # A segunda e o numero que o sistema calculou; a primeira manda ignorar
    # a segunda COM TODAS AS LETRAS. Duas autoridades sobre o mesmo numero.
    #
    # E `checar_comunicacao` nao via: ele parava no primeiro achado de cada
    # BLOCO, e os dois itens sao do mesmo bloco. A Forma 2 dentro do proprio
    # verificador — a regra procurava a REDACAO que ja tinha quebrado
    # ("exatamente N bloco") em vez do ASSUNTO.
    (
        "a referencia de layout volta a mandar na quantidade de cartoes",
        "imagem.py",
        [("- A IMAGEM DE REFERÊNCIA DE LAYOUT, QUANDO HOUVER, MANDA NO ESTILO: posição\n"
          "  dos cartões, forma, cor, tipografia, ícones e espaçamento. Ela NÃO manda na\n"
          "  QUANTIDADE de cartões nem no TAMANHO do texto — esses dois já vêm resolvidos\n"
          "  nas linhas abaixo, e nada nesta peça os altera.",
          "- QUANDO HOUVER IMAGEM DE REFERÊNCIA DE LAYOUT, ELA MANDA. Reproduza a mesma\n"
          "  quantidade de blocos, o mesmo tamanho de texto e a mesma densidade que ela\n"
          "  mostra — mesmo que sejam 5 ou 6 blocos. A referência é o padrão aprovado da\n"
          "  empresa; qualquer número abaixo desta regra não se aplica a ela.")],
        None,
        ["python3", "checar_comunicacao.py"],
    ),
    # ── 01/10: "USE MENOS CARTOES SE NAO COUBER" — A ORDEM IMPOSSIVEL ───
    #
    # Eu relatei ao dono que esta ordem tinha sido removida. NAO TINHA: eu
    # procurei por "menos blocos" e o texto diz "menos cartoes", e procurei
    # "nao couber" com grep sem dobra de acento, que nao casa "NAO COUBEREM".
    # Ela estava viva em 6 dos 9 tipos.
    #
    #     - Esta peca tem exatamente 3 bloco(s) de texto.
    #     - SE NAO COUBEREM TODOS na coluna com essa folga, use MENOS cartoes.
    #
    # A primeira fecha a decisao; a segunda a reabre. E a Regra 2 nao alcanca
    # este par, porque "use MENOS" nao tem numero — dai a REGRA 2-bis, que
    # procura a ordem que DEVOLVE ao modelo uma decisao ja tomada.
    (
        "o prompt volta a autorizar o modelo a usar menos cartoes",
        "imagem.py",
        [("- A QUANTIDADE DE CARTÕES JÁ CABE: ela foi calculada para ESTA peça, com ESTA\n"
          "  folga, antes de este texto ser escrito. Não reduza o número para fazer caber,\n"
          "  não junte dois num só, não deixe nenhum de fora. Faltando espaço, diminua a\n"
          "  ALTURA e o ESPAÇAMENTO dos cartões — nunca a quantidade, nunca comprima o\n"
          "  texto a ponto de cortar, nunca empilhe até a borda, nunca deixe um pela\n"
          "  metade.",
          "- SE NÃO COUBEREM TODOS na coluna com essa folga, use MENOS cartões e maiores —\n"
          "  nunca comprima, nunca empilhe até a borda, nunca deixe um pela metade.")],
        None,
        ["python3", "checar_comunicacao.py"],
    ),
    # ── 01/10: O PROMPT PEDIA 3 CARTOES E ENTREGAVA 1 ──────────────────
    #
    # ACHADO NO ARQUIVO DO DONO e reproduzido linha a linha contra o codigo
    # que estava em producao em 30/09.
    #
    # A peca 2 foi ao motor, na REFACAO, assim:
    #
    #     - Esta peça tem exatamente 3 bloco(s) de texto.
    #     1. PROTEÇÃO contra poeira e impactos ORGANIZAÇÃO espaço organizado
    #        e seguro MADEIRA NATURAL durável e elegante
    #
    # A geracao montou 3 blocos e declarou 3. A revisao de texto devolveu a
    # correcao como UMA STRING com os tres colados, e `trocar_texto_exato`
    # troca so o bloco TEXTO EXATO — a linha da contagem ficou da geracao.
    #
    # Resultado: tres cartoes pedidos, um entregue, numa frase corrida de 108
    # caracteres sem pontuacao para ser partida em tres. O modelo parte onde
    # consegue — sao os cartoes embaralhados e sobrepostos que o dono chamou
    # de "quadrados sobressaindo o outro".
    #
    # Trocar o texto sem trocar o numero e deixar duas vozes sobre a mesma
    # coisa: o defeito que mais custou nesta base.
    (
        "a refacao volta a trocar o texto e deixar o numero de blocos para tras",
        "imagem.py",
        # A SINCRONIZACAO VIROU `_sincronizar_contagem` (imagem.py:5141),
        # dono unico das DUAS redacoes da contagem. A mutacao desliga a
        # funcao inteira, e nao mais o trecho inline que nao existe mais.
        [('    saida = _re_quadro.sub(\n'
          '        r"(- Esta peça tem exatamente )\\d+( bloco)",\n'
          '        lambda _m: f"{_m.group(1)}{_n}{_m.group(2)}", prompt)\n',
          '    saida = prompt\n')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 01/10: SEM FOTO, A PECA SAIA CALADA ────────────────────────────
    #
    # Dono: "criacao de uma foto totalmente errada comparada ao produto
    # original anexado nas imagens do produto".
    #
    # `revisar_peca` devolvia `None` quando faltava foto de referencia, e
    # `peca_em_aviso(None)` devolve "". A peca chegava a galeria com a mesma
    # cara de uma peca CONFERIDA E APROVADA: sem veredito, sem aviso.
    #
    # E "sem foto" e exatamente o caso em que o produto tem mais chance de
    # sair errado — o motor o reconstroi a partir do texto. A diferenca entre
    # "conferi e esta boa" e "nao consegui conferir" e a diferenca entre
    # publicar e nao publicar.
    #
    # A guarda ANTIGA exigia `_rel is None`: ela assinava embaixo do silencio.
    # Foi reescrita para medir a propriedade certa — nao roda a conferencia
    # (nao ha com o que comparar) mas DIZ que nao rodou.
    (
        "a peca sem foto volta a sair sem veredito e sem aviso",
        "imagem.py",
        [('    if not fotos_ref:\n'
          '        return img, {"ok": None, "rodadas": 0, "problemas": [],\n'
          '                     "erro": "sem foto do produto para comparar — o motor "\n'
          '                             "montou a peça a partir do texto"}',
          '    if not fotos_ref:\n        return img, None')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 01/10: A TELA SABIA E NAO CONTAVA O QUE AQUILO SIGNIFICA ───────
    #
    # Dono: "margem nas fotos" e "criacao de uma foto totalmente errada
    # comparada ao produto original". As duas vem da MESMA causa: a conta nao
    # tem `gpt-image-*`, entao toda peca COM fotos cai no motor reserva, que
    # nao aceita `size=1024x1024` nem `input_fidelity=high`.
    #
    # A tela de diagnostico LISTAVA os modelos da conta e parava ai. Um nome
    # de modelo nao diz a ninguem que as pecas vao sair com margem. O Studio
    # tinha a informacao e nao a transformava em recado — a mesma falha que o
    # oitavo verificador existe para pegar.
    #
    # A mutacao faz a tela voltar a nao dizer nada.
    (
        "a tela volta a listar os modelos sem dizer o que isso custa",
        "imagem.py",
        [("                _cap_ok, _cap_recado = capacidade_do_motor(_disp)",
          '                _cap_ok, _cap_recado = (True, "")')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 01/10: A CONFERENCIA COBRAVA "METADE DO QUADRO" DE UMA CENA ────
    #
    # Dono: "produtos pequenos comparados as dimensoes da imagem" e, antes,
    # "o produto esta GIGANTE nas maos da crianca". Sao os dois lados do
    # MESMO defeito, e este aqui estava escondido na CONFERENCIA.
    #
    # A quarta pergunta da revisao da peca era "pequeno demais, ocupando
    # menos de METADE do quadro?" — numero escrito a mao. Nas pecas de cena
    # (3, 7, 8) o produto ocupa uma fracao modesta porque e essa a escala
    # real dele: um compasso de 16 cm na mao de uma crianca nao chega perto
    # de metade do quadro. A pergunta mandava REPROVAR a peca certa, e cada
    # reprovacao aqui e uma geracao PAGA que volta com o produto inflado.
    #
    # A conferencia fabricava o defeito que o prompt acabou de parar de
    # pedir. E era a TERCEIRA voz sobre o mesmo numero, depois da faixa em
    # OCUPACAO e do bloco de protagonismo.
    (
        "a conferencia volta a cobrar fracao do quadro das pecas de cena",
        "imagem.py",
        [("    if numero_do_tipo(tipo) in TIPOS_DE_CENA:\n"
          "        return (base + \" E ele aparece na ESCALA REAL que teria nessa cena, \"",
          "    if False:\n"
          "        return (base + \" E ele aparece na ESCALA REAL que teria nessa cena, \"")],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 01/10: O STUDIO ACHAVA O MOTOR E NAO SABIA FALAR COM ELE ───────
    #
    # O filtro corrigido em 30/09 passou a ENCONTRAR o `dall-e-3` na conta. E
    # a chamada sem fotos mandava `quality="high"` e `response_format`, que
    # sao da familia `gpt-image-*`: o `dall-e-3` recusa os dois. O Studio
    # achava o motor, chamava e levava 400 — e a peca morria justamente no
    # caminho que existe para quando nao ha fotos do produto.
    #
    # O CONSERTO NAO FOI ESCREVER O QUE EU ACHO QUE CADA MODELO ACEITA. Foi
    # assim que o nome do modelo e o campo da proporcao viraram defeito nesta
    # base: valor escrito a mao sobre a API de outro envelhece sem avisar. A
    # chamada le o nome do parametro NA RESPOSTA DE ERRO e tira aquele.
    #
    # A mutacao faz a chamada parar de ler a recusa: o 400 volta a matar a
    # peca, e a guarda tem de ficar vermelha.
    (
        "a chamada sem fotos volta a nao se adaptar ao modelo",
        "imagem.py",
        [('                _qual = parametro_recusado(_e_gen, _args_gen)',
          '                _qual = ""')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 01/10: AS DUAS CONTAS DO MESMO NUMERO ──────────────────────────
    #
    # `_processar` existe DUAS vezes: `placar.py` e `placar_core.py`. As duas
    # estao VIVAS, em telas diferentes — o Painel de Metas (que decide bonus)
    # chama a do core; o Placar e mais quatro telas chamam a do placar. Elas
    # ja discordaram em 330 PONTOS, no mesmo mes e na mesma sessao.
    #
    # Medido: hoje concordam nas 25 chaves em comum, em 18 cenarios (450
    # comparacoes). O defeito nao e "discordam agora" — e "vao discordar, e
    # nada vigia". A mutacao soma 1 ponto de um lado so.
    #
    # NOTA: a primeira versao desta guarda deu ALARME FALSO. `python3
    # placar_core.py` faz este arquivo ser `__main__`, e `import placar` cria
    # uma SEGUNDA instancia de placar_core — com outro `MEMBROS_ATIVOS`. A
    # comparacao passou a ser feita na instancia que o `placar` realmente
    # enxerga, que e a que roda no Studio.
    (
        "as duas contas do mesmo numero voltam a poder discordar",
        "placar.py",
        # Desde 18/11 as duas telas chamam o MESMO laço (`contar_cartoes`):
        # o jeito de discordarem é o Placar passar outra coisa para ele — aqui,
        # ignorar o mês e pontuar o ano inteiro.
        [("        listas, cards, membros_map, id_p, id_t, id_i, filtro_mes,\n        tempos=_tempos_tv",
          "        listas, cards, membros_map, id_p, id_t, id_i, None,\n        tempos=_tempos_tv")],
        None,
        ["python3", "placar_core.py"],
    ),
    # ── 30/09: AS 65 REGRAS SO ERAM MEDIDAS COM O CADASTRO CHEIO ───────
    #
    # O cadastro do teste sempre teve medida, peso e material — e e no VAZIO
    # que o tipo 5 se contradizia: "INFOGRAFICO TECNICO DE MEDIDAS" junto de
    # "JAMAIS invente medidas". Com dado as duas conviviam; sem dado elas se
    # anulavam, e o modelo resolvia contradicao inventando numero.
    #
    # O MOTIVO QUE EU TINHA ESCRITO PARA NAO FAZER ISTO ERA FALSO. Estava no
    # ACHADOS_ABERTOS.md: "dobra o tempo do verificador, que ja e a parte mais
    # lenta do protocolo". Medido: `checar_prompts.py` leva 2,8 SEGUNDOS, e a
    # segunda passada nao mudou o relogio. A parte lenta e o `checar_mutacao`,
    # com vinte minutos. Escrevi um motivo sem medir e ele ficou de pe por
    # dias, segurando uma varredura que custava zero.
    #
    # A mutacao tira uma regra da lista de isencao: ela passa a ser cobrada no
    # vazio, onde a linha nao existe. Nove tipos, nove reprovacoes — e e isso
    # que prova que a segunda passada roda de verdade.
    (
        "a varredura com cadastro vazio deixa de medir",
        "checar_prompts.py",
        [('    "o material e a montagem",\n', "")],
        None,
        ["python3", "checar_prompts.py"],
    ),
    # ── 30/09: DOIS CARTOES IDENTICOS NA MESMA PECA ────────────────────
    #
    # O item "corte de texto nas pecas 4 e 5" estava ABERTO desde 28/09 com o
    # motivo "preciso do prompt real para separar 'o layout nao cabe' de 'o
    # modelo desobedeceu'". O arquivo que o dono mandou tinha o prompt real, e
    # a peca 4 respondeu sozinha:
    #
    #     1. MADEIRA TRABALHADA: / Acabamento e textura
    #     2. MADEIRA TRABALHADA: / Acabamento e textura
    #     3. MONTAGEM: / Construcao precisa
    #
    # Nao foi o modelo que desobedeceu: foi a NOSSA copy que pediu dois
    # cartoes iguais, e o teto da peca gastou uma vaga com a repeticao.
    #
    # Esta base ja conferia `faces_repetidas` e `cenas_repetidas` entre pecas;
    # bloco de texto repetido DENTRO da peca, nao. Forma 1 de novo.
    #
    # NOTA SOBRE A GUARDA: a primeira versao dela usava `find(...) < find(...)`
    # e ficava VERDE com a chamada removida, porque `find` devolve -1 quando
    # nao acha e -1 e menor que tudo. Foi esta mutacao que mostrou.
    (
        "o bloco de texto repetido volta a ser enviado ao motor",
        "imagem.py",
        [("        _textos, _repetidos = blocos_sem_repeticao(_textos)\n", "")],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 30/09: A PECA DO AJUSTE VOLTA A SER UMA CAIXA DO PROCESSO ──────
    #
    # `_PECA_EM_AJUSTE` era um global de modulo, com o custo DECLARADO na
    # propria docstring: "dois colaboradores ajustando pecas diferentes no
    # mesmo segundo podem trocar o numero entre si". Declarar e melhor que
    # esconder, mas nao e conserto — e era o MESMO defeito que `produto` e
    # `usuario` tinham, tres campos lado a lado no mesmo registro. Eu corrigi
    # dois e deixei o terceiro.
    (
        "a peca do ajuste volta a nao viajar pelo contexto por thread",
        "imagem.py",
        [("        _li_peca.marcar_contexto(peca=_valor)", "        pass")],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 30/09: O DETALHE DA TOLERANCIA VOLTA A VIAJAR POR UM GLOBAL ────
    #
    # `TOLERANCIA_DETALHE` era escrito por `_classificar_batidas` e lido pelo
    # laco duas linhas depois. Entre as duas, outra sessao podia classificar
    # OUTRA pessoa e sobrescrever. O que isso corrompe sao as tolerancias de
    # entrada e de almoco do Painel de Metas — numeros que entram no bonus.
    #
    # A mutacao devolve a caixa de modulo. Nota: a guarda ORIGINAL desta
    # funcao passava com o defeito de volta, porque comparava dois horarios
    # que davam tolerancia zero. Ela foi reescrita para 08:52 (tolerancia) x
    # 09:30 (atraso), medidos no proprio modulo — guarda fraca assina embaixo.
    (
        "o detalhe da tolerancia volta a morar numa caixa do processo",
        "relogio_ponto.py",
        [("    detalhe = dict(_TOLERANCIA_ZERADA)",
          "    global _TOL_CAIXA\n    _TOL_CAIXA = dict(_TOLERANCIA_ZERADA)\n"
          "    detalhe = _TOL_CAIXA"),
         ('_TOLERANCIA_ZERADA = {"entrada": 0, "almoco": 0}',
          '_TOLERANCIA_ZERADA = {"entrada": 0, "almoco": 0}\n_TOL_CAIXA = {}'),
         ('            _res_rp[rotulo] = (_t, dict(_det))',
          '            _res_rp[rotulo] = (_t, dict(_TOL_CAIXA))')],
        None,
        ["python3", "relogio_ponto.py"],
    ),
    # ── 30/09: A CAIXA DE PROCESSO SEM CLASSIFICACAO ───────────────────
    #
    # A regra nova obriga cada dicionario de modulo escrito em execucao a
    # responder "isto e de uma pessoa ou de todas?". Tirar uma declaracao e
    # o mesmo que introduzir uma caixa nova sem resposta — e e assim que a
    # familia inteira volta, num arquivo que ninguem estava olhando.
    (
        "uma caixa do processo fica sem classificacao",
        "checar_alcance.py",
        [('        "sheets.py:ID_RECUSADO": "id de planilha que o Drive recusou",\n', "")],
        None,
        ["python3", "checar_alcance.py"],
    ),
    # ── 30/09: A PECA QUE SUMIA SEM NOME ───────────────────────────────
    #
    # Dono: "nao gerou a imagem presenteando" e, depois, "investigue as fotos
    # nao geradas".
    #
    # Nao havia bug — havia um buraco. A peca bloqueada pela triagem era
    # listada com nome e motivo na tela do PLANO; no fim da geracao o Studio
    # apaga `img_triagem_plano` (ela e o sinal de "plano consumido"), o painel
    # das bloqueadas vive dentro do `if` dessa chave e some junto, e o placar
    # compara a galeria com as pecas VIAVEIS — entao dizia "8 de 8", em verde.
    #
    # A peca desaparecia no instante em que a galeria abria. Quem gerou via a
    # ausencia; a tela nunca a mencionava.
    #
    # A mutacao devolve a tela ao estado cego: a leitura sai e a lista fica
    # vazia. A guarda tem de ficar vermelha — ela confere a CHAMADA, porque a
    # funcao continuaria existindo e passando nos testes dela.
    (
        "a tela volta a esconder a peca que nem chegou a ser tentada",
        "imagem.py",
        [("    _bloqueadas_ger = pecas_bloqueadas_da_geracao()",
          "    _bloqueadas_ger = []")],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 30/09, A TERCEIRA VEZ DO MESMO DEFEITO ─────────────────────────
    #
    # Dono: "o produto esta GIGANTE nas maos da crianca". Eu atribui a peca 7,
    # corrigi a 7 e a 8, e deixei a 3 — cujo preset comeca com "PRODUTO NO
    # AMBIENTE DE USO REAL: deduza onde ESTE produto e de fato usado, e POR
    # QUEM". Cena com gente, igual as outras duas, e carregava "ocupa NO
    # MINIMO 45%" junto de "Nunca deixe o produto pequeno no centro de um
    # cenario amplo".
    #
    # Mesmo defeito, tres correcoes separadas: peca 8 em 29/09, peca 7 de
    # manha, peca 3 a noite. A mutacao tira a 3 do grupo de cena, que foi
    # exatamente o estado em que ela ficou entre uma correcao e outra.
    (
        "a peca do cenario de uso volta a receber porcentagem imposta",
        "imagem.py",
        [("TIPOS_DE_CENA = (3, 7, 8)", "TIPOS_DE_CENA = (7, 8)")],
        None,
        ["python3", "checar_prompts.py"],
    ),
    # ── 30/09: O NOME DO CAMPO QUE VIROU MARGEM EM TODA PECA ───────────
    #
    # Dono: "imagem 3 esta com margem na foto". E eu cheguei a responder que
    # isso "nao tinha conserto por codigo". TINHA — era o nome de um campo.
    #
    # O Studio pedia imagem quadrada ao Gemini por `responseFormat`, a API
    # respondia 400, e ele DESISTIA da proporcao. Toda peca voltava
    # retangular, o enquadramento preenchia as sobras com faixa lisa, e a
    # pessoa recebia a peca com margem. O nome documentado para o endpoint
    # generateContent e `imageConfig`.
    #
    # A mutacao devolve o nome errado na primeira tentativa. O Studio tem de
    # continuar achando o certo — mas a guarda exige mais que isso: exige que
    # o nome DOCUMENTADO seja o primeiro tentado, senao toda peca paga uma
    # chamada recusada antes de acertar.
    (
        "o pedido de imagem quadrada volta a usar o nome errado do campo",
        "imagem.py",
        [('                    "imageConfig": {"aspectRatio": "1:1", "imageSize": "1K"}}),\n'
          '                ("imageConfig sem tamanho", {\n'
          '                    "responseModalities": ["IMAGE"],\n'
          '                    "imageConfig": {"aspectRatio": "1:1"}}),',
          '                    "responseFormat": {"image": {"aspectRatio": "1:1"}}}),\n'
          '                ("imageConfig sem tamanho", {\n'
          '                    "responseModalities": ["IMAGE"],\n'
          '                    "responseFormat": {"image": {"aspectRatio": "1:1"}}}),')],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 30/09: A PECA NUNCA ERA COMPARADA COM AS FOTOS ─────────────────
    #
    # Dono: "por que que as imagens acabam sendo geradas diferente do que o
    # produto de fato e?".
    #
    # O prompt manda "TRAVA DE COR (regra inviolavel)" e "PROIBICAO ABSOLUTA:
    # JAMAIS substitua o produto das fotos" — e o Studio entregava sem nunca
    # comparar a peca com as fotos. Regra que ninguem confere e torcida.
    #
    # A mutacao tira a comparacao do caminho que entrega a peca. A funcao
    # continua existindo e passando nos testes dela: e por isso que a guarda
    # confere a CHAMADA, e nao a existencia.
    (
        "a peca volta a sair sem ser comparada com as fotos do produto",
        "imagem.py",
        [("        _dif_prod = _md.produto_diferente(img_bytes, imagens_referencia)\n"
          "        if _dif_prod:\n"
          "            _probs = list(_probs) + [_dif_prod]\n", "")],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 30/09: A REGUA NAO OLHAVA O TEXTO DA PECA ──────────────────────
    #
    # Dono, duas vezes: "os textos cortados foram corrigidos na causa raiz?".
    #
    # A resposta honesta era NAO: a regua conferia formato, faixa lisa e
    # ocupacao, e ninguem olhava se o texto tinha ficado inteiro dentro do
    # quadro. Tirar a contradicao do prompt trata a causa; sem medir o
    # resultado, e hipotese — e foi hipotese que me fez errar o dia inteiro.
    #
    # A medida so roda quando quem chama diz que a peca TEM texto. Perdido o
    # argumento, ela some em SILENCIO e a regua volta a aprovar peca com o
    # titulo decepado. Por isso a mutacao tira o argumento, e nao a funcao.
    (
        "a regua volta a nao olhar o texto da peca",
        "imagem.py",
        [(",\n                               com_texto=not _is_clean_photo)", ")")],
        None,
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 30/09: SEIS VOZES SOBRE QUANTO UMA FRASE PODE TER ──────────────
    #
    # Dono: "as escritas estao sendo cortadas (...) aplicadas numa regiao que
    # nao da para ser escrita totalmente e ai fica a margem para fora".
    #
    # A copy e ESCRITA pelo prompt do plano e DESENHADA pelo prompt da
    # imagem. Havia seis textos dizendo o tamanho dela — dois na mesma regra
    # de densidade, a 33 linhas um do outro, tres em presets de peca e um no
    # plano — e nenhum lia o outro. Frase longa num cartao dimensionado para
    # frase curta transborda pela borda.
    #
    # Duas mutacoes, as duas pontas: a medida volta a ter duas vozes no
    # prompt da imagem, e o prompt do plano volta a ter medida propria.
    (
        "a regra de densidade volta a dizer o tamanho da frase duas vezes",
        "imagem.py",
        [("- Quanto mais longa a frase, mais letra inventada aparece nela: a medida do",
          "- Frase curta e o que sai certo. Titulo de 2 a 4 palavras, frase de 4 a 9.\n"
          "- Quanto mais longa a frase, mais letra inventada aparece nela: a medida do")],
        None,
        ["python3", "checar_prompts.py"],
    ),
    (
        "quem escreve a copy volta a ter medida propria, sem ler a fonte unica",
        "imagem.py",
        [("  {medida_do_bloco()}. Frase longa \u00e9 o que ele erra",
          "  Titulo de 2 a 4 palavras; frase de 4 a 9. Frase longa \u00e9 o que ele erra")],
        None,
        ["python3", "checar_prompts.py"],
    ),
    # ── 30/09: O MOTOR ERA GRAVADO E NUNCA MOSTRADO ────────────────────
    #
    # Dono, depois de eu pedir que ELE abrisse uma tela para conferir qual
    # motor a conta tinha: "eu que tenho que confirmar? voce que codificou o
    # sistema...".
    #
    # O Studio sabe qual motor fez cada peca e o registro dizia "enviado ao
    # motor" — sem dizer qual. E essa e a pergunta mais importante sobre uma
    # peca torta: margem e produto redesenhado vem de a peca ter sido feita
    # pelo RESERVA, que nao aceita `size=1024x1024` nem `input_fidelity`.
    #
    # A PRIMEIRA CORRECAO TROPECOU NO MESMO DEFEITO: gravei a linha e
    # `cadeias` descarta toda acao que nao e prompt — o dado ia ser escrito
    # e nunca lido. Gravar sem ninguem ler nao e registro.
    #
    # Duas mutacoes porque sao duas pontas da mesma cadeia: quem ESCREVE e
    # quem MOSTRA. Cortar so uma deixaria a outra sem rede.
    (
        "o relatorio volta a ignorar qual motor fez a peca",
        "comparar_prompt.py",
        [("    mots = motores(linhas)", "    mots = {}")],
        None,
        ["python3", "comparar_prompt.py"],
    ),
    (
        "a linha do motor deixa de ser gravada com o nome que o leitor procura",
        "imagem.py",
        [('            "motor_da_peca",', '            "motor_da_peca_renomeado",')],
        None,
        ["python3", "comparar_prompt.py"],
    ),
    # ── 30/09: A PECA 7 VOLTA A TER UMA PORCENTAGEM IMPOSTA ────────────
    #
    # Dono: "o produto esta GIGANTE nas maos da crianca".
    #
    # A peca "Presenteie" mandava, no MESMO prompt, "O produto ocupa de 30% a
    # 45% da dimensao util do quadro. Nao e sugestao: e a medida desta peca" e
    # "Never enlarge the product beyond its real scale in the hands that hold
    # it". Duas ordens sobre o mesmo assunto; ganha a que se declara
    # inegociavel. Um compasso de 16 cm a 30-45% do quadro, na mao de uma
    # crianca, E gigante.
    #
    # A mutacao devolve a faixa. O verificador tem de ficar VERMELHO em duas
    # frentes: a medida volta a aparecer numa peca de cena, e a "ESCALA REAL"
    # sai dela.
    (
        "a peca do presente volta a receber porcentagem imposta",
        "imagem.py",
        [("    7: None,", "    7: (30, 45, 'handover'),")],
        None,
        ["python3", "checar_prompts.py"],
    ),
    # ── E A OUTRA METADE DA MESMA CORRECAO: O ROTEAMENTO ───────────────
    #
    # Tirar a porcentagem de `OCUPACAO` nao basta sozinho: quem decide QUAL
    # bloco de tamanho a peca recebe e `protagonismo_do_tipo`, e era por ali
    # que a peca 7 pegava "Nunca deixe o produto pequeno no centro de um
    # cenario amplo" — a MESMA linha que ja tinha inflado a ambientacao em
    # 29/09, com o comentario que explica o defeito escrito logo acima dela.
    #
    # Duas metades, duas mutacoes. Uma entrada so deixaria a outra sem rede.
    (
        "a peca do presente volta a receber a regra das pecas de produto",
        "imagem.py",
        # A ANCORA ACOMPANHA O GRUPO. Ela era `(7, 8)` e ficou para tras
        # quando a peca 3 entrou — o verificador reprovou por "o trecho certo
        # aparece 0 vezes", que e exatamente o servico dele: mutacao que nao
        # encontra o alvo nao mede nada e ficaria verde por acidente.
        [("TIPOS_DE_CENA = (3, 7, 8)", "TIPOS_DE_CENA = (3, 8)")],
        None,
        ["python3", "checar_prompts.py"],
    ),
    # ── 30/09: O CONTEXTO DO LOG ERA UM DONO SO PARA A EQUIPE INTEIRA ──
    #
    # `log_imagem._CONTEXTO` era um dicionario de MODULO, e o Streamlit serve
    # todos os colaboradores no mesmo processo. `marcar_contexto` roda a cada
    # desenho de pagina: a segunda pessoa a abrir a tela Imagem sobrescrevia a
    # primeira, e o log da primeira passava a gravar o produto e o usuario da
    # segunda.
    #
    # O custo nao foi so o log torto. O historico do «Compasso Cortador
    # Colorido» voltou com quatro pecas de OUTRO produto dentro, carimbadas
    # com o nome de quem nao as gerou — e a analise feita em cima dele
    # apontou um defeito no PLANO que nao existia. Campo vazio a gente ve;
    # campo errado se le como verdade.
    #
    # A guarda ANTERIOR nao via isso: ela marcava UM contexto e conferia que
    # ele chegava. Com um dono so, global e por-thread dao a mesma resposta.
    # A mutacao volta `ident` para uma constante, que e exatamente o global
    # de processo de antes, e exige vermelho.
    (
        "o log volta a ter um contexto so para todos os colaboradores",
        "log_imagem.py",
        [("    ident = _threading_ctx.get_ident()\n",
          "    ident = 0\n")],
        None,
        ["python3", "log_imagem.py"],
    ),
    # A MUTACAO TEM DE REINTRODUZIR O DEFEITO DE VERDADE.
    #
    # A primeira versao desta entrada so tirava a marca de fim do bloco — e o
    # verificador ficou verde, com razao: `trocar_texto_exato` tem um segundo
    # ancora ("para preencher espaco."), e o corte continuava certo. Eu li
    # aquele verde como "guarda fraca" e quase reescrevi uma guarda que
    # estava certa.
    #
    # Mutacao que nao reintroduz o defeito da alarme falso, e alarme falso
    # ensina a ignorar o verificador. Aqui volta o corte ORIGINAL, o que
    # apagava as seis regras da peca em 28/09.
    (
        "a troca da copy volta a apagar as regras da peca",
        "imagem.py",
        # DOIS CORTES: o corte antigo volta E a marca de fim sai. So o
        # primeiro nao basta — com a marca no lugar, o codigo antigo acha o
        # fim certo por tabela, e o verificador fica verde com razao.
        [
            # A ANCORA E SO O CALCULO DO FIM, e isso e de proposito.
            #
            # Ela prendia a FUNCAO INTEIRA, comentarios inclusive — e na
            # passada de 05/10 ficou presa em texto que nao existia mais
            # (entrou um comentario novo dentro do `if i < 0`). Ancora que
            # nao casa nao muta nada, e a entrada "passa" sem medir: a 16a
            # entrada desta lista ja esteve verde exatamente por isso.
            #
            # Com a marca de fim fora (o segundo corte, logo abaixo), o
            # `f >= 0` nao acha nada e quem roda e o `else`. Mutar o `else`
            # para o corte antigo — ate a proxima "━━━" — e o defeito
            # original inteiro: a SECTION 2 vem doze mil caracteres adiante,
            # e tudo entre ela e a copy ia junto.
            ('        _ultima = "para preencher espaço."\n'
             "        _u = base.find(_ultima, i)\n"
             "        fim = (_u + len(_ultima)) if _u >= 0 else i + len(MARCA_TEXTO_EXATO)\n",
             '        _j = base.find("━━━", i + len(MARCA_TEXTO_EXATO) + 1)\n'
             "        fim = _j if _j > 0 else len(base)\n"),
            ('        + MARCA_FIM_TEXTO_EXATO + "\\n"\n', ""),
        ],
        None,
        ["python3", "checar_prompts.py"],
    ),
    # A CHAMADA SAI INTEIRA, e nao "desligada" por um `or`.
    #
    # A guarda desta linha e por AST: um `(x, None, None) or revisar_tudo(...)`
    # deixa a chamada na arvore, e a guarda continua vendo — certissimo da
    # parte dela. Tirar a chamada e a unica mutacao honesta.
    (
        "a conferencia da peca sai do laco de geracao",
        "imagem.py",
        '                        img_bytes, _rel_txt, _rel_peca = revisar_tudo(\n                            img_bytes, tipo,\n                            fotos_ref=cfg["fotos_bytes"],\n                            gerar=_gerar_de_novo,\n                            prompt_base=prompt_final,\n                            pedido=cfg.get("instrucoes_extras", ""),\n                            dados_descricao=cfg.get("dados_descricao") or {},\n                            aviso=lambda t, _i=i: barra.progress(\n                                _i / len(tipos), text=t[:70]),\n                        )\n',
        "                        _rel_txt = _rel_peca = None\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "as fotos do produto param de chegar a conferencia",
        "imagem.py",
        '                            fotos_ref=cfg["fotos_bytes"],',
        "                            fotos_ref=[],",
        ["python3", "checar_tela.py"],
    ),
    (
        "a porta unica vira oca",
        "imagem.py",
        "    img, rel_txt, prompt_base = revisar_texto(\n"
        "        img, tipo, pedido=pedido, gerar=gerar, prompt_base=prompt_base,\n"
        "        aviso=aviso, dados_descricao=dados_descricao)",
        "    rel_txt = None",
        ["python3", "checar_tela.py"],
    ),
    (
        "a conferencia da peca volta a ser ligada sem ninguem pedir",
        "imagem.py",
        "CONFERIR_PECA = False\n",
        "CONFERIR_PECA = True\n",
        ["python3", "imagem.py"],
    ),
    (
        "o desligado passa a inventar que conferiu",
        "imagem.py",
        "        rel_peca = {}\n    return img, rel_txt, rel_peca",
        '        rel_peca = {"ok": True, "problemas": []}\n    return img, rel_txt, rel_peca',
        ["python3", "imagem.py"],
    ),
    (
        "o sinal do codigo de saida da varredura volta a ser invertido",
        "varredura_formas.py",
        "        return 1 if (_autoteste() + _autoteste_das_cinco()) else 0",
        "        return 0 if (_autoteste() and _autoteste_das_cinco()) else 1",
        ["python3", "conferir.py", "--rapido"],
    ),
    (
        "checar_impacto volta a ser cego a arquivo novo nao rastreado",
        "checar_impacto.py",
        '    novos = [n for n in _git("ls-files", "--others", "--exclude-standard",\n'
        '                             "--", "*.py").split() if n.endswith(".py")]',
        "    novos = []",
        ["python3", "checar_impacto.py", "--autoteste"],
    ),
    (
        "a conferencia volta a ler a pontuacao por conta propria",
        "conferencia_pontos.py",
        "        pt = ler_pontos(card, id_pontos)",
        "        pt = float(((card.get('customFieldItems') or [{}])[0]"
        ".get('value') or {}).get('number') or 0)",
        ["python3", "conferencia_pontos.py"],
    ),
    (
        "o mes indeterminado volta a se confundir com 'outro mes'",
        "conferencia_pontos.py",
        '        if mes_do_card is None:\n            return "mes_desconhecido"',
        '        if mes_do_card is None:\n            return "outro_mes"',
        ["python3", "conferencia_pontos.py"],
    ),
    (
        # 29/09: o cabecalho anunciou "Diferenca 12506 pts" e 11836 deles eram
        # cartoes de OUTRO MES, que a conta crua ignora de proposito. Alarme
        # falso ensina a equipe a ignorar a tela de conferir.
        "'outro mes' volta a ser contado como perda no cabecalho",
        "conferencia_pontos.py",
        '                     if d.get("motivo") not in MOTIVOS_ESPERADOS), 2)',
        "                     ), 2)",
        ["python3", "conferencia_pontos.py"],
    ),
    (
        # O mesmo alarme falso, por pessoa: a Myrella leu "Diferenca 5699" como
        # 5.699 pontos roubados dela, e eram junho, julho e agosto.
        "a tabela por pessoa volta a subtrair duas colunas de escopos diferentes",
        "placar.py",
        '          "Perdeu sem explicação": _perda_pm.get(_u, 0.0),',
        '          "Perdeu sem explicação": _v["diferenca"],',
        ["python3", "conferencia_pontos.py"],
    ),
    (
        # O aviso amarelo saia de `contagem_crua`, que ignora o mes: embaixo de
        # um painel de setembro ele anunciava o acumulado de quatro meses.
        "o aviso de ponto sem dono volta a somar todos os meses",
        "placar.py",
        '    _sem_dono = _cf.sem_dono_no_mes(d.get("cards_pts"), MEMBROS_ATIVOS)',
        '    _sem_dono = _crua["qtd"]["pontos_fora_do_quadro"]',
        ["python3", "conferencia_pontos.py"],
    ),
    (
        # 28/09: 18 cartoes CONCLUIDOS foram movidos para a TRIAGEM entre
        # 10:50 e 17:32 e os pontos sairam inteiros, sem aviso. O dono decidiu
        # em 29/09: "configure para a triagem contabilizar pontos sim".
        "a TRIAGEM volta a nao pagar pontos",
        "placar_core.py",
        'LISTAS_SEM_PONTUACAO = {\n    "TABELA DE PONTUAÇÃO","CORREÇÃO DE FOTOS: 0 PONTOS",',
        'LISTAS_SEM_PONTUACAO = {\n    "TABELA DE PONTUAÇÃO","TRIAGEM","CORREÇÃO DE FOTOS: 0 PONTOS",',
        ["python3", "placar_core.py"],
    ),
    (
        # A Forma 1 desta base: corrigir numa lista e esquecer a irma.
        "a TRIAGEM sai tambem da lista de colunas que nao sao etapa",
        "placar_core.py",
        'COLUNAS_SKIP = {\n    "TABELA DE PONTUAÇÃO","TRIAGEM","PENALIDADES",',
        'COLUNAS_SKIP = {\n    "TABELA DE PONTUAÇÃO","PENALIDADES",',
        ["python3", "placar_core.py"],
    ),
    (
        # A lista escrita a mao trazia a TRIAGEM para o mostrador de tempo.
        "o tempo medio por coluna volta a ter lista escrita a mao",
        "placar.py",
        "            listas_t=[nl for nl in set(listas.values())\n"
        "                      if not _pc_core.coluna_em(nl, COLUNAS_SKIP)]",
        "            listas_t=[nl for nl in set(listas.values())\n"
        '                      if nl not in LISTAS_PENALIDADE and nl!="TABELA DE PONTUAÇÃO"\n'
        "                      and nl not in LISTAS_SEM_PONTUACAO]",
        ["python3", "placar_core.py"],
    ),
    (
        # Se a env var viesse primeiro, uma variavel esquecida numa maquina
        # apontaria a producao para o quadro errado, calada.
        "a variavel de ambiente passa na frente do st.secrets",
        "placar_core.py",
        "    try:\n        import streamlit as st\n        v = st.secrets[\"trello\"][chave_secrets]\n"
        "        if v:\n            return str(v)\n    except Exception:\n        pass\n"
        "    for n in nomes_env:\n        v = _os_cred.environ.get(n)\n        if v:\n"
        "            return str(v)\n    return \"\"",
        "    for n in nomes_env:\n        v = _os_cred.environ.get(n)\n        if v:\n"
        "            return str(v)\n    try:\n        import streamlit as st\n"
        "        v = st.secrets[\"trello\"][chave_secrets]\n        if v:\n"
        "            return str(v)\n    except Exception:\n        pass\n    return \"\"",
        ["python3", "placar_core.py"],
    ),
    (
        # Zero calado vira numero em relatorio. A recusa e a feature.
        "a analise do mes devolve zero em vez de recusar sem credencial",
        "analise_do_mes.py",
        '        raise RuntimeError(\n            "sem credencial do Trello: defina TRELLO_API_KEY, TRELLO_TOKEN e "\n            "TRELLO_BOARD_ID no ambiente (ou em .streamlit/secrets.toml)")',
        "        pass",
        ["python3", "analise_do_mes.py", "--autoteste"],
    ),
    (
        # Myrella 2.143 -> 2.163 -> 2.133 em minutos, sem ninguem tocar no
        # quadro. As bordas das fatias vinham de now() cru e mudavam a cada
        # leitura; a acao de conclusao perto de uma borda entrava e saia, e
        # com ela o cartao inteiro.
        "as bordas das fatias voltam a se mover a cada leitura",
        "placar_core.py",
        "    fim = (agora or datetime.now(timezone.utc)).replace(\n"
        "        minute=0, second=0, microsecond=0)",
        "    fim = agora or datetime.now(timezone.utc)",
        ["python3", "placar_core.py"],
    ),
    (
        # O aviso de janela truncada lia a chave do filtro; o caminho cru
        # publica em "cru". A tela recebia {} e ficava muda — e foi isso que
        # me fez concluir que nao havia truncamento.
        "o diagnostico volta a olhar so a chave do filtro",
        "placar_core.py",
        '    for chave in ("cru", FILTRO_MOVIMENTO):',
        "    for chave in (FILTRO_MOVIMENTO,):",
        ["python3", "placar_core.py"],
    ),
    (
        "a tela volta a ler o diagnostico por chave escrita a mao",
        "placar.py",
        "        _diag = _pc_cf.diagnostico_do_movimento()",
        "        _diag = dict(_pc_cf.DIAGNOSTICO_POR_FILTRO.get(\n"
        "            _pc_cf.FILTRO_MOVIMENTO) or {})",
        ["python3", "placar_core.py"],
    ),
    (
        # 250 acoes/dia por fatia era o teto real. O board passou disso e as
        # conclusoes antigas de cada fatia comecaram a ficar de fora.
        "o teto de paginas volta a ser dividido entre as fatias",
        "placar_core.py",
        "    por_fatia = PAGINAS_POR_FATIA",
        "    por_fatia = max(2, -(-max_paginas // len(fatias)) + 1)",
        ["python3", "placar_core.py"],
    ),
    (
        "o teto por fatia volta a ser pequeno",
        "placar_core.py",
        "PAGINAS_POR_FATIA = 30",
        "PAGINAS_POR_FATIA = 5",
        ["python3", "placar_core.py"],
    ),
    (
        # Dono, 29/09: "se um cartao for concluido e depois houver
        # modificacoes nele, comentario ou descricao, ele nao pode somar a
        # pontuacao novamente".
        "comentar um cartao antigo volta a mover a pontuacao de mes",
        "placar_core.py",
        '            if ac.get("type") != "updateCard":\n                continue\n'
        '            dados = ac.get("data", {}) or {}\n'
        '            if (dados.get("old") or {}).get("dueComplete") is False and \\\n'
        '               (dados.get("card") or {}).get("dueComplete") is True:',
        '            dados = ac.get("data", {}) or {}\n            if True:',
        ["python3", "placar_core.py"],
    ),
    (
        # Dono, 29/09: "se for concluido, desmarcado e concluido de novo, o
        # sistema conta 2 vezes?" Nao — vale a ULTIMA conclusao.
        "reabrir e reconcluir volta a valer a PRIMEIRA data",
        "placar_core.py",
        "                if cid not in fim or dt > fim[cid]:",
        "                if cid not in fim:",
        ["python3", "placar_core.py"],
    ),
    (
        # Dono, 29/09: "se faltam 660 pontos para reduzirem uma das
        # penalidades para baterem a meta MAXX, nao deve aparecer como 103%".
        "a porcentagem da meta volta a ignorar o que trava ela",
        "placar_core.py",
        "        alvo = max(alvo, saldo + float(pts_destrava))",
        "        alvo = float(meta_pts or 0)",
        ["python3", "placar_core.py"],
    ),
    (
        # "Menos de 4 penalidades - 100%" com "4 ocorrencia(s) / max 3".
        "a barra de penalidade volta a dizer 100% com o teto estourado",
        "placar_core.py",
        "    return min(pct_da_meta(saldo, 0, pts_destrava), 99.9)",
        "    return 100.0",
        ["python3", "placar_core.py"],
    ),
    (
        # Dono, 29/09: "se ha pontuacao necessaria para bater a meta maxx,
        # precisa subir de 10.800 para 11.800 a meta".
        "a meta exibida volta a ser a configurada, e nao a que destrava",
        "placar_core.py",
        "        return float(base or 0) + (pen_qtd - teto) * por_pen",
        "        return m",
        ["python3", "placar_core.py"],
    ),
    (
        "a TV volta a receber a meta configurada enquanto a tela mostra a efetiva",
        "placar.py",
        "        meta_maxx_pts=meta_maxx_alvo, faltam_maxx=faltam_maxx,",
        "        meta_maxx_pts=meta_maxx_pts, faltam_maxx=faltam_maxx,",
        ["python3", "placar_core.py"],
    ),
    (
        # Dono, 29/09: "o 100% dela tem que ser quando baterem o que precisam
        # para diminuir a penalidade".
        "o termometro MAXX volta a terminar na meta configurada",
        "placar.py",
        "        st.markdown(_vel_maxx(pct_maxx, meta_maxx_alvo, saldo_eq,",
        "        st.markdown(_vel_maxx(pct_maxx, meta_maxx_pts, saldo_eq,",
        ["python3", "placar_core.py"],
    ),
    (
        "a fatia SALVAR volta e conta o trecho extra duas vezes",
        "placar.py",
        "                              _sit_pen[\"bateu_maxx\"],\n"
        "                              pts_salvar=0),",
        "                              _sit_pen[\"bateu_maxx\"],\n"
        "                              pts_salvar=_pts_salvar_maxx),",
        ["python3", "placar_core.py"],
    ),
    (
        # Dono, 29/09: "temos um monte de demanda na coluna CHAT (PROBLEMAS
        # -30) que nao estao entrando na fila". No codigo a chave era
        # "CHAT (PROBLEMAS-30)", sem o espaco: um caractere, e a config
        # inteira da coluna sumia.
        "o nome da coluna volta a ser comparado caractere a caractere",
        "placar_core.py",
        '    return _re_col.sub(r"\\s+", "", t)',
        "    return str(nome or \"\")",
        ["python3", "placar_core.py"],
    ),
    (
        "a fila volta a comparar a coluna com `in` exato",
        "placar.py",
        "        if _pc_core.coluna_em(nl, COLUNAS_SKIP): continue",
        "        if nl in COLUNAS_SKIP: continue",
        ["python3", "placar_core.py"],
    ),
    (
        # Dono, 29/09: "ja trouxe esse problema aqui umas 10 vezes e voce nao
        # resolve". A variavel do Railway apontava para um modelo que a conta
        # nao tem; o Studio redescobria um bom, usava UMA vez, e na chamada
        # seguinte lia a variavel de novo e voltava ao 404.
        "a variavel do Railway volta a mandar mesmo provada errada",
        "imagem.py",
        # A ancora acompanhou a correcao de 06/10: o descoberto e o PADRAO
        # passaram pelo mesmo filtro, e quando nenhum serve a funcao devolve
        # "". O defeito medido e o mesmo: a variavel voltar a mandar.
        "    cfg = _ch_mod.ler(\"OPENAI_MODELO_IMAGEM\")\n"
        "    if cfg and cfg not in _MODELO_INVALIDO:\n        return cfg\n",
        "    return (_ch_mod.ler(\"OPENAI_MODELO_IMAGEM\")\n"
        "            or _MODELO_DESCOBERTO[\"nome\"]\n"
        "            or MODELO_IMAGEM_PADRAO)",
        ["python3", "imagem.py"],
    ),
    (
        # Dois endpoints, dois `if modelo nao existe`. Marcar so num deixa o
        # nome invalido voltando pelo outro — a Forma 1 desta base.
        "so um dos dois caminhos marca o modelo invalido",
        "imagem.py",
        "            # O IRMAO DA MARCACAO ACIMA. Sao dois endpoints, e corrigir so um\n"
        "            # deles e a Forma 1 desta base: o nome invalido continuaria\n"
        "            # voltando pelo caminho que ficou sem marca.\n"
        "            marcar_modelo_invalido(_modelo)\n",
        "",
        ["python3", "imagem.py"],
    ),
    (
        # Recuperar calado esconde a configuracao errada para sempre.
        "o Studio se recupera calado e some com o aviso da variavel errada",
        "imagem.py",
        '    _av_modelo = aviso_de_modelo_invalido()\n    if _av_modelo:\n'
        '        st.warning("🖼️ " + _av_modelo)',
        "    pass",
        ["python3", "imagem.py"],
    ),
    (
        # Historico do Tigre, peca 7: a regra mandava 30% a 45% e a critica da
        # peca, mais abaixo no mesmo prompt, mandava "ocupando mais da metade
        # do quadro". O gerador obedeceu a ultima.
        "a critica da peca volta a mandar tamanho no prompt",
        "imagem.py",
        "        _probs = [sem_medida_de_quadro(p) for p in problemas]\n"
        "        _probs = [p for p in _probs if p.strip()]\n",
        "        _probs = problemas\n",
        ["python3", "imagem.py"],
    ),
    (
        "a instrucao da refacao volta a mandar tamanho",
        "imagem.py",
        "        _instr = sem_medida_de_quadro(instrucao).strip()",
        "        _instr = instrucao.strip()",
        ["python3", "imagem.py"],
    ),
    (
        # "mais da metade do quadro" nao tem `%`, e a limpeza saia cedo.
        "a limpeza volta a so conhecer tamanho escrito em porcentagem",
        "imagem.py",
        '_MEDIDA_DE_QUADRO = _re_quadro.compile(\n    r"[^,;.]*?(?:\\d{1,3}\\s?%|"\n    r"(?:mais\\s+da\\s+|menos\\s+da\\s+|cerca\\s+de\\s+|quase\\s+)?"\n    r"(?:metade|dois\\s+ter[c\\u00e7]os|um\\s+ter[c\\u00e7]o|tr[e\\u00ea]s\\s+quartos|"\n    r"um\\s+quarto)\\s+(?:d[oa]\\s+)?(?:quadro|imagem|enquadramento|frame))"\n    r"[^,;.]*", _re_quadro.I)',
        '_MEDIDA_DE_QUADRO = _re_quadro.compile(\n    r"[^,;.]*?\\d{1,3}\\s?%[^,;.]*", _re_quadro.I)',
        ["python3", "imagem.py"],
    ),
    (
        # 29/09: a tela dizia "Tigre · 10x21x5 · Resina" e as oito pecas
        # sairam com "pendulo balança / 14x13x11 / Plastico". Oito pecas
        # pagas do produto errado, sem aviso.
        "a tela para de conferir se o plano e deste produto",
        "imagem.py",
        "        _div_prod = divergencia_de_produto(cfg, nome_produto, dados_descricao)\n"
        '        if _div_prod:\n            st.error("🚫 " + _div_prod)\n',
        "",
        ["python3", "imagem.py"],
    ),
    (
        "a divergencia de produto para de olhar as medidas",
        "imagem.py",
        '    for campo, rotulo in (("medidas", "medidas"), ("peso", "peso"),\n'
        '                          ("material", "material")):',
        '    for campo, rotulo in ():',
        ["python3", "imagem.py"],
    ),
    (
        # Dono, 29/09: "eles mandaram a imagem no chat para ficar claro o que
        # ele pediu". O anexo parava no chat e o motor recebia so a frase.
        "o comando de ajuste volta a nao levar a referencia do pedido",
        "chat_assistente.py",
        '                {"num": foto_num, "instrucao": instrucao,\n'
        '                 "referencia": referencia_do_pedido(\n'
        '                     st.session_state.get("ms_chat_hist"))}',
        '                {"num": foto_num, "instrucao": instrucao}',
        ["python3", "chat_assistente.py"],
    ),
    (
        # Anexo de vinte mensagens atras, sobre outra peca, viraria referencia
        # do pedido de agora — e referencia errada e pior que nenhuma.
        "o anexo antigo volta a valer como referencia do pedido novo",
        "chat_assistente.py",
        "    falas = list(historico or [])[-FALAS_QUE_O_ANEXO_ALCANCA:]",
        "    falas = list(historico or [])",
        ["python3", "chat_assistente.py"],
    ),
    (
        # A referencia nao pode substituir as fotos do produto: elas sao a
        # trava de fidelidade, e sem elas o motor perde a cor e a forma.
        "a referencia do pedido toma o lugar das fotos do produto",
        "imagem.py",
        "            _refs_cmd = _ref_pedido + list(fotos_ref_aj or [])",
        "            _refs_cmd = _ref_pedido",
        ["python3", "imagem.py"],
    ),
    (
        # O oitavo verificador: "o sistema sabe e nao conta". Cinco campos
        # eram gravados no diagnostico e nunca mostrados — entre eles o
        # `input_fidelity`, que diz se a peca preservou o produto.
        "o diagnostico volta a esconder se o produto foi preservado",
        "imagem.py",
        '                _fid = _d.get("input_fidelity")',
        "                _fid = None",
        ["python3", "checar_comunicacao.py"],
    ),
    (
        "a medicao da peca volta a ser guardada so para o sistema",
        "imagem.py",
        # AS ANCORAS GANHARAM 4 ESPACOS em 27/10: a galeria inteira
        # entrou num `with _slot_galeria:` para ser desenhada logo
        # abaixo da conversa. O defeito medido e o mesmo.
        '                    if _d.get("medida"):\n'
        '                        st.warning(\n'
        '                            "📐 **O que a medição encontrou nesta peça:** "\n'
        '                            + str(_d["medida"]))\n',
        "",
        ["python3", "checar_comunicacao.py"],
    ),
    (
        # Duas vozes com numero sobre o mesmo assunto discordam — a questao
        # e so quando. Era o defeito da peca 7 do Tigre.
        "a folga da borda volta a ter duas vozes com numero",
        "imagem.py",
        "- CADA CARTÃO INTEIRO DENTRO DO QUADRO, respeitando a folga da borda definida\n"
        "  na REGRA DE ESPAÇO DESTA PEÇA: o primeiro começa abaixo do topo e o último\n"
        "  termina acima da base",
        "- CADA CARTÃO INTEIRO DENTRO DO QUADRO: o primeiro começa pelo menos 6% abaixo\n"
        "  do topo e o último termina pelo menos 6% acima da base",
        ["python3", "checar_comunicacao.py"],
    ),
    (
        # O chat prometia "vou gerar as 7 imagens que faltam", escrevia a
        # chave e ninguem lia. A colaboradora esperou sete pecas que nunca
        # vieram.
        "o comando de gerar faltantes volta a cair no vazio",
        "chat_assistente.py",
        "        preparar_geracao_dos_faltantes(faltam)",
        '        st.session_state["chat_gerar_faltantes"] = faltam',
        ["python3", "checar_comunicacao.py"],
    ),
    (
        "preparar a aba para de marcar os tipos que faltam",
        "chat_assistente.py",
        # A ancora acompanhou a correcao de 05/10: a funcao deixou de
        # escrever nas chaves de widget e passa a deixar um PEDIDO, que a
        # aba aplica antes de desenhar os widgets. O defeito medido e o
        # mesmo — o chat promete marcar os tipos e nao marca nada.
        '    return pedir_pecas(faltam)',
        "    return True",
        ["python3", "chat_assistente.py"],
    ),
    (
        # "Temos um monte de demanda na coluna CHAT que nao esta entrando na
        # fila." Estavam — abaixo do corte de 4, sem ninguem dizer.
        "a fila volta a cortar em 4 sem dizer quantas ficaram de fora",
        "placar.py",
        '            _corte = _pc_core.aviso_de_corte(len(fila), FILA_VISIVEL, "demanda")\n'
        '            if _corte:\n                st.caption("📋 " + _corte)\n',
        "",
        ["python3", "placar_core.py"],
    ),
    (
        "o aviso de corte some do painel da TV, e so a tela avisa",
        "placar.py",
        '        _corte_tv = _pc_core.aviso_de_corte(len(fila), FILA_VISIVEL, "demanda")',
        "        _corte_tv = None",
        ["python3", "placar_core.py"],
    ),
    (
        "o aviso de corte deixa de dizer o total",
        "placar_core.py",
        '    return (f"Mostrando {mostrados} de {total} — {total - mostrados} "\n'
        '            f"{nome}(ns) abaixo do corte, por prioridade e data.")',
        '    return "Alguns itens ficaram de fora."',
        ["python3", "placar_core.py"],
    ),
    (
        # "O chat vai conseguir em 2 ou mais tentativas?" Sao 2 fixas, e o
        # sistema encerrava sem oferecer a terceira.
        "a recusa por mudanca nao pedida volta a tirar a opcao de insistir",
        "imagem.py",
        '        return (f"❌ Imagem {num}: a alteração não foi aplicada. Em "\n'
        '                f"{_n_tent} tentativa(s) ela veio acompanhada de mudanças "',
        '        return (f"❌ Imagem {num}: a alteração não foi aplicada. "\n'
        '                f"Mudanças vieram junto. "',
        ["python3", "imagem.py"],
    ),
    (
        # Tres escritores para a mesma pergunta e a Forma 5.
        "o produto da sessao volta a ser escrito por fora da porta",
        "imagem.py",
        "                    definir_produto_da_sessao(cfg[\"nome_produto\"],\n"
        "                                              codigo=cfg.get(\"codigo\", \"\"))",
        '                    st.session_state["img_nome_produto"] = cfg["nome_produto"]',
        ["python3", "imagem.py"],
    ),
    (
        # Nome vazio trocava o produto por um rotulo generico.
        "nome vazio volta a apagar o produto da sessao",
        "imagem.py",
        "    nome = str(nome or \"\").strip()\n    if nome:\n"
        '        st.session_state["img_nome_produto"] = nome',
        '    st.session_state["img_nome_produto"] = str(nome or "").strip()',
        ["python3", "imagem.py"],
    ),
    (
        "o ponto sem dono para de ser contado a parte",
        "conferencia_pontos.py",
        '            qtd["pontos_fora_do_quadro"] += pt',
        "            pass",
        ["python3", "conferencia_pontos.py"],
    ),
    (
        "uma varredura emudece e devolve lista vazia",
        "varredura_formas.py",
        "    fora = []\n    for nome, sites in sorted(chamadas.items()):",
        "    return []\n    fora = []\n    for nome, sites in sorted(chamadas.items()):",
        ["python3", "varredura_formas.py", "--autoteste"],
    ),
    (
        "uma categoria de comissao fica com uma tarifa so",
        "params_oficiais.py",
        "    'Outros': (0.10, 0.16),\n}",
        "    'Outros': (0.10,),\n}",
        ["python3", "params_oficiais.py"],
    ),
    (
        "a isencao de fuso volta a ser por ARQUIVO, e esconde o irmao",
        "checar_alcance.py",
        '    "auth.py:_salvar_token_sheets": "grava o `criado_em` que aquela comparação lê; trocar um lado só é que criaria o erro",\n',
        "",
        ["python3", "checar_alcance.py"],
    ),
    (
        "a direcao de arte volta a poder mandar tamanho",
        "imagem.py",
        "    d = {k: (sem_medida_de_quadro(v) if isinstance(v, str) else v)\n"
        "         for k, v in d.items()}\n",
        "",
        ["python3", "checar_prompts.py"],
    ),
    (
        "a cena do plano volta a mandar tamanho",
        "imagem.py",
        "        _cena_limpa = sem_decisao_do_compilador(plano_triagem_item_cena)",
        '        _cena = str(plano_triagem_item_cena or "").strip()',
        ["python3", "checar_prompts.py"],
    ),
    (
        "volta a voz que manda encher a borda",
        "imagem.py",
        '          "- A FOLGA DA BORDA MANDA: pelo menos 6% em cada lado, e nenhum\\n"',
        '          "- Faixa vazia em volta da peça é área desperdiçada.\\n"\n'
        '          "- A FOLGA DA BORDA MANDA: pelo menos 6% em cada lado, e nenhum\\n"',
        ["python3", "checar_prompts.py"],
    ),
    (
        "a copy volta a ser cortada por linha",
        "imagem.py",
        "            if linhas and not _INICIO_DE_BLOCO.match(t):",
        "            if False:",
        ["python3", "imagem.py"],
    ),
    (
        "a refacao pior volta a substituir a boa",
        "imagem.py",
        "        if melhor_n is None or len(problemas) <= melhor_n:",
        "        if True:",
        ["python3", "imagem.py"],
    ),
    (
        "a base corrigida nao acompanha a segunda revisao",
        "imagem.py",
        # UMA LINHA SO. A ancora pegava as DUAS, e entre elas entrou o
        # bloco que grava a copy vigente (`guardar_copy_vigente`) — ela
        # deixou de casar e a entrada parou de medir. Trocar o destino da
        # atribuicao faz a correcao morrer na rodada: `gerar` recebe a
        # base velha, que e o defeito original.
        "        prompt_base = trocar_texto_exato(prompt_base, _certo_limpo)\n",
        "        _base_corrigida = trocar_texto_exato(prompt_base, _certo_limpo)\n",
        ["python3", "imagem.py"],
    ),
    (
        "o del das chaves de triagem volta a jogar o dado fora",
        "imagem.py",
        "                    guardar_plano_gerado()\n",
        "",
        ["python3", "checar_tela.py"],
    ),
    (
        "o refazer do chat volta a entregar sem conferir",
        "imagem.py",
        '            _img_rf, _rel_t_rf, _rel_p_rf = revisar_tudo(\n                _r["img"], _tp, fotos_ref=_fotos_rf, gerar=_gerar_rf,\n                prompt_base=_prompt, pedido=_ins,\n                dados_descricao=_dados_rf,\n                aviso=lambda t: _b.progress(1.0, text=t[:70]))\n',
        '            _img_rf, _rel_t_rf, _rel_p_rf = _r["img"], None, None\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "as fotos anexadas voltam a ser gravadas a cada tecla",
        "imagem.py",
        '            if st.session_state.get("img_fotos_no_disco") != _assin_ft:',
        "            if True:",
        ["python3", "checar_tela.py"],
    ),
    (
        # 30/09: a mutacao saiu "falhas: 2" e depois "falhas: 0" no comando
        # seguinte. Eu tinha DUAS instancias rodando — este arquivo escreve
        # nos arquivos do repositorio, e elas se sobrescreveram. Sem a
        # trava, `main` roda junto de outra e as duas mentem o resultado.
        "duas instancias mutando ao mesmo tempo",
        "checar_mutacao.py",
        '    if not _tomei:\n        print(f"FALHA  {_motivo}")\n'
        "        return 1\n",
        '    if not _tomei and False:\n        print(f"FALHA  {_motivo}")\n'
        "        return 1\n",
        ["python3", "checar_mutacao.py", "--autoteste"],
    ),
    (
        # 30/09: o destrave TROCAVA a meta em vez de disputar com ela. No
        # fim do mes acerta (o saldo ja passou da meta) — e foi so esse
        # caso que eu testei, tirado do print do dono. No meio do mes
        # inflava: 1.000 de 10.800 com 660 de destrave davam 60,2%.
        "o destrave troca a meta em vez de ser o maior dos dois",
        "placar_core.py",
        "        alvo = max(alvo, saldo + float(pts_destrava))\n",
        "        alvo = saldo + float(pts_destrava)\n",
        ["python3", "placar_core.py", "--autoteste"],
    ),
    (
        # 30/09: quando o UNICO defeito da peca era o enquadramento, o
        # corte da medida esvaziava a lista e o sistema pagava uma geracao
        # pedindo NADA — com o risco conhecido de voltar com o produto
        # trocado. A guarda de `instrucao` vazia rodava ANTES do corte.
        "geracao paga com o pedido de correcao em branco",
        "imagem.py",
        "        if not _probs and not _instr:\n",
        "        if False:\n",
        ["python3", "imagem.py", "--autoteste"],
    ),
    (
        # 30/09: o `conferir.py` matou este verificador em 900s e SIGKILL
        # nao roda `finally` — `imagem.py` ficou MUTADO no disco, e o passo
        # 2 seguinte mediu o arquivo mutado. Sem guardar o original ANTES
        # de escrever, nao ha como desfazer o que um tiro deixou.
        "um KILL no meio deixa o repositorio mutado, sem volta",
        "checar_mutacao.py",
        "        _guardar_original(arquivo, original)\n",
        "        pass\n",
        ["python3", "checar_mutacao.py", "--autoteste"],
    ),
    (
        # 30/09, 12:58: a conferencia inteira foi RECUSADA por uma trava de
        # 12:31 cujo processo ja tinha sido morto a tiro. `os.kill(pid, 0)`
        # respondia "vivo" porque era um ZUMBI ainda nao recolhido — e a
        # mensagem mandava "esperar a outra terminar". Nao havia outra.
        "zumbi e pid reciclado voltam a segurar a trava para sempre",
        "checar_mutacao.py",
        '    if os.path.isdir("/proc/self"):\n',
        "    if False:\n",
        ["python3", "checar_mutacao.py", "--autoteste"],
    ),
    (
        # 30/09: a copia de socorro era salva como `.py` DENTRO do
        # repositorio. O `compileall` compilou, deixou um `__pycache__` la
        # dentro, e `checar_tela`, `auditar` e a pre-conferencia deste
        # arquivo reprovaram lendo o codigo duplicado. O socorro passou a
        # causar o estrago que existe para desfazer.
        "a copia de socorro volta a ter cara de codigo",
        "checar_mutacao.py",
        '    return arquivo.replace("/", "__") + ".original"\n',
        '    return arquivo.replace("/", "__")\n',
        ["python3", "checar_mutacao.py", "--autoteste"],
    ),
    (
        # 30/09: a copia usada na conferencia do `main` se chamava
        # `checar_mutacao.py` — o mesmo nome que um dos comandos da
        # pre-conferencia. Ela chamava a si mesma, e com a trava quebrada
        # (que e o que outra mutacao daqui faz DE PROPOSITO) a recursao
        # nao tinha fundo: 1.810 processos, 14 de 16 GB, e CINCO
        # verificadores sem defeito nenhum reprovando por falta de
        # memoria — morrer calado vira "FALHA" sem explicacao.
        "a copia da conferencia volta a ter o nome que ela mesma chama",
        "checar_mutacao.py",
        '        copia = os.path.join(dir_, "sob_teste.py")\n',
        '        copia = os.path.join(dir_, "checar_mutacao.py")\n',
        ["python3", "checar_mutacao.py", "--autoteste"],
    ),
    # ── AS QUATRO DO AJUSTE FINO ─────────────────────────────────────────
    #
    # Dono, 30/09: "se nao consegue nao e por recusa do GEMINI e sim por ele
    # estar fazendo algo errado (...) na comunicacao ou na analise do que
    # precisa fazer". O pedido era "trocar o texto: diametro 25 cm e peso
    # 476 g", e o mesmo prompt levava TRES proibicoes absolutas contra ele,
    # mais uma quarta mandando desistir. O modelo obedeceu.
    (
        "o prompt do ajuste volta a proibir mexer em texto",
        "imagem.py",
        "3. Preserve os textos que já existem na imagem — EXCETO o texto que a\n",
        "3. Preserve exatamente todos os textos que já existem na imagem\n"
        "   (não adicione nem remova nenhum texto)\n",
        ["python3", "checar_prompts.py"],
    ),
    (
        "o pedido do colaborador perde a prioridade declarada",
        "imagem.py",
        "A MODIFICAÇÃO SOLICITADA acima é o objetivo, e ela tem prioridade sobre TODAS\n",
        "A MODIFICAÇÃO SOLICITADA acima é o objetivo, e ela vale junto com\n",
        ["python3", "checar_prompts.py"],
    ),
    (
        # As duas clausulas so-de-criacao voltando ao ajuste: "ignore todo
        # texto visivel" e "nao escreva medida que nao veio do cadastro".
        "o ajuste volta a receber as regras que so valem na criacao",
        "imagem.py",
        "{INSTRUCAO_FIDELIDADE_NUCLEO}\n",
        "{INSTRUCAO_FIDELIDADE}\n",
        ["python3", "checar_prompts.py"],
    ),
    (
        "o prompt do ajuste volta a mandar desistir",
        "imagem.py",
        "- O produto PODE ser alterado exatamente nas características que a\n"
        "  MODIFICAÇÃO SOLICITADA mandar alterar. Essas mudanças são o objetivo.\n",
        "- Se a modificação pedida só puder ser feita alterando o produto, NÃO a faça:\n"
        "  devolva a imagem como está.\n",
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── A VARREDURA DA CADEIA STUDIO -> GEMINI (30/09) ───────────────────
    (
        # O prompt escreve "COR REAL DO PRODUTO:"; a releitura procurava
        # "Cor:" e NUNCA casava, nos nove tipos. A cor cadastrada jamais
        # chegou a analise de visao — e e ela quem descreve o produto.
        "a cor cadastrada volta a nao chegar na analise de visao",
        "imagem.py",
        '    _m_cor = _re.search(r"^COR REAL DO PRODUTO:\\s*(.+?)$", prompt_texto,\n',
        '    _m_cor = _re.search(r"Cor:\\s*(.+?)(?:\\n|$)", prompt_texto,\n',
        ["python3", "checar_prompts.py"],
    ),
    (
        # `PRODUTO:` sem ancora casava NO MEIO de outra frase. No prompt do
        # ajuste fino o nome do produto virava "JAMAIS adicione base,
        # pedestal, suporte, embalagem".
        "o nome do produto volta a ser lido do meio de outra frase",
        "imagem.py",
        '    _m = _re.search(r"^PRODUTO:\\s*(.+?)$", prompt_texto, _re.MULTILINE)\n',
        '    _m = _re.search(r"PRODUTO:\\s*(.+?)(?:\\n|$)", prompt_texto)\n',
        ["python3", "checar_prompts.py"],
    ),
    (
        # O material tem campo proprio na analise de visao e nunca era
        # extraido. A guarda so pegou isso quando passou a olhar o que a
        # analise RECEBE, e nao so se a expressao casa.
        "o material volta a nao chegar na analise de visao",
        "imagem.py",
        '    if _m_mat:\n        dados_descricao["material"] = _m_mat.group(1).strip()\n',
        "    if _m_mat:\n        pass\n",
        ["python3", "checar_prompts.py"],
    ),
    (
        # "THE BORDER MARGIN OVERRIDES the rule above" — a intencao era
        # "cartoes a 6% da borda", e o modelo lia "a margem vence o produto":
        # margem desenhada e produto encolhido.
        "a folga da borda volta a mandar sobre o produto",
        "imagem.py",
        '        + _SEM_MOLDURA_PT)',
        '        )',
        ["python3", "checar_prompts.py"],
    ),
    (
        # O aviso de que a peca foi feita pelo motor reserva morava num
        # `st.warning` DENTRO da thread: nunca apareceu para ninguem.
        "o aviso do motor reserva volta para dentro da thread",
        "imagem.py",
        "        if erro_primario and diagnostico is not None:\n",
        "        if erro_primario:\n"
        '            st.warning(f"aviso {erro_primario}")\n'
        "        if erro_primario and diagnostico is not None:\n",
        ["python3", "checar_alcance.py"],
    ),
    (
        # Tipo 5 com cadastro vazio: manda infografico de cotas E proibe
        # escrever cota, sem dizer que a medida nao existe.
        "o tipo 5 sem cadastro volta a pedir cota que ele mesmo proibe",
        "imagem.py",
        '            "SEM DADOS TÉCNICOS CADASTRADOS: este produto não tem medidas, "\n',
        '            "" "" "" "" ""  # bloco removido\n',
        ["python3", "checar_prompts.py"],
    ),
    (
        # O ponteiro do tamanho apontava para um bloco que os tipos 8 e
        # Personalizado NAO tem: o modelo encolhia o produto por precaucao.
        "o ponteiro do tamanho volta a apontar para o vazio",
        "imagem.py",
        "  peça, e é de lá que ela sai — não estime outra. Se esta peça NÃO trouxer\n"
        "  essa medida, é porque ela não tem número fixo: o produto aparece na escala\n"
        "  real da cena. Nesse caso NÃO invente uma porcentagem e NÃO encolha o\n"
        "  produto por precaução.\n",
        "  peça, e é de lá que ela sai — não estime outra.\n",
        ["python3", "checar_prompts.py"],
    ),
    (
        # Toda tentativa de ajuste pagava uma leitura de visao descartada na
        # linha seguinte — 2 por pedido, porque sao 2 tentativas.
        "o ajuste fino volta a pagar leitura de visao que ele descarta",
        "imagem.py",
        '    _eh_ajuste_fino = "MODO AJUSTE FINO" in prompt_texto[:400]\n',
        "    _eh_ajuste_fino = False\n",
        ["python3", "checar_prompts.py"],
    ),
    (
        # Dono, 30/09: "o Gemini devolve o que o sistema pede, ue". Certo —
        # e o pedido tem DUAS metades. O texto tinha 65 regras; os
        # PARAMETROS nao tinham nenhuma. Sem `input_fidelity` o produto e
        # redesenhado, e os oito verificadores seguiam verdes.
        "o motor volta a ser chamado sem input_fidelity",
        "imagem.py",
        '                "input_fidelity": "high",\n',
        "",
        ["python3", "checar_comunicacao.py"],
    ),
    (
        # O caminho da OpenAI SEM fotos entregava a peca sem gravar o motor:
        # a tela mostrava "Motor —" justamente no caminho onde o produto tem
        # mais chance de sair errado, porque o modelo nao ve as fotos.
        "um caminho volta a entregar imagem sem dizer por onde ela veio",
        "imagem.py",
        # DUAS LINHAS, E A SEGUNDA CHEGOU DEPOIS.
        #
        # Esta entrada tirava so a primeira gravacao do motor. Em 01/10 a
        # chamada sem fotos ganhou uma SEGUNDA, para dizer quais parametros o
        # modelo recusou — e com ela no lugar, tirar a primeira deixava a
        # chave `motor` ainda com dono: o verificador ficava VERDE com o
        # defeito meio reintroduzido.
        #
        # Foi o proprio `checar_mutacao` que reprovou, e esse e o servico
        # dele. Mutacao que deixa de reintroduzir o defeito vira guarda que
        # assina embaixo — e so se descobre medindo.
        [('            diagnostico["motor"] = f"{_modelo} (images.generate — SEM fotos)"\n', ""),
         # O BLOCO INTEIRO, E NAO SO A LINHA DE DENTRO.
         #
         # Cortar so a gravacao deixava `if _tirados ...:` com corpo vazio, e
         # o verificador ficava vermelho por IndentationError — vermelho por
         # acidente, que nao mede guarda nenhuma. Esta base ja aprendeu isso:
         # "mutacao que nao reintroduz o defeito da alarme falso".
         ('        if _tirados and diagnostico is not None:\n            diagnostico["motor"] = (\n                f"{_modelo} (images.generate — SEM fotos, sem "\n                + ", ".join(_tirados) + ")")\n', "")],
        None,
        ["python3", "checar_comunicacao.py"],
    ),
    (
        # Sem a chave da OpenAI, o prompt mandava recriar o produto A PARTIR
        # DO TEXTO — enquanto as fotos iam ao Gemini junto. O modelo nunca
        # era avisado de que elas sao a referencia.
        "o prompt volta a mandar recriar o produto de uma descricao",
        "imagem.py",
        "    _tem_fotos = bool(imagens_referencia)\n",
        "    _tem_fotos = bool(imagens_referencia) and bool(_get_openai_api_key())\n",
        ["python3", "checar_prompts.py"],
    ),
    (
        # 30/09: achei treze defeitos na cadeia, corrigi onze e deixei dois
        # — entre eles o `_tem_fotos`, causa de "produto nada a ver com o
        # original", aberto por horas enquanto eu dizia "APROVADO". Os
        # verificadores guardam o codigo; nada guardava a minha lista.
        "achado aberto volta a poder ficar sem motivo escrito",
        "ACHADOS_ABERTOS.md",
        # A ANCORA ERA O TEXTO DE UM ITEM QUE EU FECHEI, e a mutacao parou de
        # encontrar alvo — o verificador reprovou por "o trecho certo aparece
        # 0 vezes", que e o servico dele. Ancora que aponta para um item
        # especifico morre quando o item e resolvido, que e justamente o que
        # se espera que aconteca. Agora ela aponta para o PRIMEIRO item
        # aberto, seja ele qual for.
        "POR QUE AINDA NÃO: a análise do dia 30/09 foi feita em cima do",
        "POR QUE AINDA NAO ESCRITO: ",
        ["python3", "checar_alcance.py"],
    ),
    (
        # 30/09: "Imagem 2 e imagem 5 com texto cortando". `enquadrar.janela`
        # fazia recorte CENTRAL sempre que a caixa do assunto cobria o quadro,
        # com o comentario "nao ha painel de texto para decepar". Numa peca de
        # marketing o cenario vai ate as bordas, a caixa cobre 100%, e o corte
        # come a lateral onde o texto mora.
        "o enquadramento volta a decepar o texto da peca",
        "imagem.py",
        "                lado_final=1200, tem_texto=not _is_clean_photo)\n",
        "                lado_final=1200)\n",
        ["python3", "imagem.py", "--autoteste"],
    ),
    # ── 05/10: A FORMA 6 PELA TERCEIRA VEZ, E A PRIMEIRA VARRIDA ────────
    #
    # `st.session_state` e ilegivel dentro de `threading.Thread`. Eu sabia,
    # apliquei ao numero da peca, e escrevi a copy vigente com o defeito.
    # A varredura por AST (`checar_alcance`, 5-penta) achou mais tres, que
    # estavam la ha semanas: os tres ajustes do chat liam `dados_descricao`
    # de dentro da thread, e e ele que alimenta as barreiras contra medida
    # inventada e claim sem lastro.
    (
        "o ajuste do chat volta a ler dados_descricao dentro da thread",
        "imagem.py",
        '                           _dd=st.session_state.get(\n'
        '                               "img_dados_descricao") or {}):\n'
        "                try:\n",
        "                           ):\n"
        '                _dd = st.session_state.get("img_dados_descricao") or {}\n'
        "                try:\n",
        ["python3", "checar_alcance.py"],
    ),
    (
        "o ajuste fino volta a ler dados_descricao dentro da thread",
        "imagem.py",
        # A ANCORA GANHOU 4 ESPACOS em 23/10: o formulario inteiro entrou num
        # `with st.expander("⚙️ Modo manual")`. O defeito medido e o mesmo — o
        # ajuste fino lendo `session_state` de dentro da thread, onde ele e
        # ilegivel.
        '                              _dd=st.session_state.get(\n'
        '                                  "img_dados_descricao") or {}):\n'
        "                    try:\n",
        "                              ):\n"
        '                    _dd = st.session_state.get("img_dados_descricao") or {}\n'
        "                    try:\n",
        ["python3", "checar_alcance.py"],
    ),
    (
        "o ajuste da galeria volta a ler dados_descricao dentro da thread",
        "imagem.py",
        # AS ANCORAS GANHARAM 4 ESPACOS em 27/10: a galeria inteira
        # entrou num `with _slot_galeria:` para ser desenhada logo
        # abaixo da conversa. O defeito medido e o mesmo.
        '                                       _dd=st.session_state.get(\n'
        '                                           "img_dados_descricao") or {}):\n'
        "                            try:\n",
        "                                   ):\n"
        '                        _dd = st.session_state.get("img_dados_descricao") or {}\n'
        "                        try:\n",
        ["python3", "checar_alcance.py"],
    ),
    # A COR TEM DE DESCER, e a mutacao corta a DESCIDA — nao o padrao.
    #
    # A primeira mutacao que escrevi devolvia `cor_do_produto_atual()` ao
    # padrao de `montar_prompt_ajuste_fino` e ficou VERDE: com a cor
    # descendo, o padrao nunca e usado. Mutacao que nao reintroduz o
    # defeito da alarme falso, e alarme falso ensina a ignorar o
    # verificador.
    (
        "a cor do cadastro para de descer ate a trava do ajuste",
        "imagem.py",
        '                                 cor_produto=(dados_descricao or {}).get("cor")\n'
        "                                 or None)",
        "                                 cor_produto=None)",
        ["python3", "imagem.py", "--autoteste"],
    ),
    # A VARREDURA NAO PODE FICAR MUDA, e medir isso deu trabalho.
    #
    # A primeira versao desta entrada mutava o `except` que engolia o erro
    # de leitura e mandava rodar `checar_mutacao --autoteste` — que nao le
    # a varredura. Ficou verde, e com razao: comando errado.
    #
    # E apontar para o `checar_alcance` tambem nao resolveria sozinho:
    # varredura muda APROVA TUDO, entao ela fica verde justamente quando
    # esta quebrada. O que torna o defeito visivel e a CONTAGEM: ela
    # imprime quantas funcoes alcancou e reprova no zero. A mutacao tira o
    # alvo da varredura, e aí a contagem cai para zero.
    (
        "a varredura de thread perde o alvo e passa a aprovar tudo",
        "checar_alcance.py",
        '                    _t = ast.unparse(_kw.value)\n',
        '                    _t = "xxx_nao_existe"\n',
        ["python3", "checar_alcance.py"],
    ),
    # ── 05/10: UM NOME, DUAS RESPOSTAS (Forma 5) ────────────────────────
    #
    # A marcacao do contexto na geracao usava `cfg["nome_produto"]`; a tela,
    # o chat e a copy vigente leem `session_state["img_nome_produto"]`, cujo
    # escritor unico e `definir_produto_da_sessao`. Concordavam por tabela —
    # a porta era chamada no FIM da geracao, e so `if galeria`. Geracao que
    # falha inteira deixava o log gravando um nome e o historico filtrando o
    # outro, e a copy corrigida numa chave que ninguem procura.
    (
        "o contexto da geracao volta a sair do cfg, e nao da porta unica",
        "imagem.py",
        '                        produto=definir_produto_da_sessao(\n'
        '                            cfg.get("nome_produto", ""),\n'
        '                            codigo=cfg.get("codigo", "")),\n',
        '                        produto=cfg.get("nome_produto", ""),\n',
        ["python3", "checar_tela.py"],
    ),
    # ── 05/10: O BOTAO "LIMPAR CHAT" ────────────────────────────────────
    #
    # "Limpar a conversa" e "jogar fora o trabalho" sao coisas diferentes, e
    # o estado do chat mistura as duas: tres das seis chaves sao COMANDOS JA
    # ACEITOS que a aba Imagem ainda vai executar. Levar a fila junto seria
    # perder geracao paga em silencio.
    (
        "limpar a conversa volta a cancelar os pedidos ja aceitos",
        "chat_assistente.py",
        '    st.session_state.pop("chat_pendente", None)\n',
        '    st.session_state.pop("chat_pendente", None)\n'
        '    st.session_state.pop("chat_refazer_imagem", None)\n'
        '    st.session_state.pop("chat_img_pendente", None)\n'
        '    st.session_state.pop("chat_refazer_todas", None)\n',
        ["python3", "chat_assistente.py"],
    ),
    (
        "limpar a conversa volta a levar a galeria junto",
        "chat_assistente.py",
        '    st.session_state["ms_chat_hist"] = []\n'
        '    st.session_state.pop("chat_pendente", None)\n',
        "    st.session_state.clear()\n"
        '    st.session_state["ms_chat_hist"] = []\n',
        ["python3", "chat_assistente.py"],
    ),
    # A FOTO PRESA. A chave do `file_uploader` carrega esta versao: sem
    # troca-la, o anexo continua pendurado num chat que acabou de ser zerado.
    (
        "limpar a conversa deixa a foto presa no campo de anexo",
        "chat_assistente.py",
        '    st.session_state["chat_anexo_versao"] = (\n'
        '        st.session_state.get("chat_anexo_versao", 0) + 1)\n',
        "    pass\n",
        ["python3", "chat_assistente.py"],
    ),
    # O BOTAO SAI INTEIRO, e nao "desligado" por um `and`: a guarda e por AST,
    # e um `if False and st.button(...)` deixa a chamada na arvore. Mutacao
    # que nao reintroduz o defeito da alarme falso.
    (
        "o botao Limpar Chat some da tela",
        "chat_assistente.py",
        '                if st.button("Limpar Chat", key="btn_limpar_chat",\n'
        '                             help="Apaga esta conversa e começa do zero. A "\n'
        '                                  "galeria, o plano e as fotos não são "\n'
        '                                  "tocados; pedidos já aceitos continuam.",\n'
        "                             use_container_width=True):\n"
        "                    limpar_conversa()\n"
        "                    st.rerun()\n",
        '                st.caption("")\n',
        ["python3", "chat_assistente.py"],
    ),
    (
        "o botao sai da fileira do anexo e vira uma linha propria",
        "chat_assistente.py",
        # A LINHA MUDOU em 23/10: a proporcao passou a depender de ONDE o chat
        # e desenhado — `[2, 1]` na lateral de 284px, `[8, 1]` no centro da aba
        # Imagem, onde `[2, 1]` jogava o botao para o canto da tela. O defeito
        # medido continua o mesmo: o botao saindo da fileira do anexo.
        '        _col_anexo, _col_limpar = st.columns(\n'
        '            [8, 1] if no_centro else [2, 1], vertical_alignment="center")\n',
        "        _col_anexo = _col_limpar = st.container()\n",
        ["python3", "chat_assistente.py"],
    ),
    # ── 05/10, TESTE 2 DO DONO: 6 de 8, e a recuperacao quebrada ────────
    #
    # Duas pecas morreram no timeout do Gemini; ele pediu no chat para gerar
    # as faltantes e o comando morreu com "img_modo cannot be modified after
    # the widget with key img_modo is instantiated". A guarda antiga media a
    # funcao com o session_state limpo, onde a regra do Streamlit nao existe.
    (
        "o chat volta a escrever na chave do widget para gerar as faltantes",
        "chat_assistente.py",
        '    return pedir_pecas(faltam)\n',
        '    st.session_state["img_tipos_multi"] = list(faltam)\n'
        '    st.session_state["img_modo"] = "Selecionar"\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "a aba para de aplicar o pedido de gerar as faltantes",
        "imagem.py",
        '    _pedido_pecas = st.session_state.pop("img_pedido_de_pecas", None)\n',
        "    _pedido_pecas = None\n",
        ["python3", "checar_tela.py"],
    ),
    # O TETO DA PECA E O TIMEOUT DO MOTOR SAO UMA CONTA SO. Subir o timeout e
    # deixar o teto para tras so troca a mensagem de erro.
    (
        "o teto da peca volta a ser menor que o orcamento do motor",
        "imagem.py",
        "TETO_POR_PECA_S = orcamento_da_peca() + 60\n",
        "TETO_POR_PECA_S = 300\n",
        ["python3", "imagem.py", "--autoteste"],
    ),
    # O LIMITE SILENCIOSO DA LEITURA DAS REFERENCIAS DE AMBIENTACAO.
    (
        "o teto de tokens das referencias volta a ser fixo",
        "ambientacao_ref.py",
        "    return max(2000, TOKENS_DE_ABERTURA + TOKENS_POR_REFERENCIA * int(quantas or 0))\n",
        "    return 2000\n",
        ["python3", "ambientacao_ref.py"],
    ),
    (
        "o salvamento do JSON cortado aceita cenario sem conteudo",
        "ambientacao_ref.py",
        '                if isinstance(_o, dict) and _o.get("ambiente"):\n',
        "                if True:\n",
        ["python3", "ambientacao_ref.py"],
    ),
    (
        "o varredor do JSON cortado ignora aspas escapadas",
        "ambientacao_ref.py",
        '            elif c == "\\\\":\n                escapa = True\n',
        "            elif False:\n                escapa = True\n",
        ["python3", "ambientacao_ref.py"],
    ),
    # ── 06/10: O DIAGNOSTICO DO DONO DERRUBOU A PREMISSA ────────────────
    #
    # A tela dizia "esta conta nao tem «gpt-image-2»" e, logo abaixo, o
    # diagnostico listava OITO modelos — `gpt-image-2` entre eles — e o
    # `sunburst` gerando imagem em 10,3s. Tres defeitos saem daqui.
    (
        "a redescoberta volta a devolver o modelo que acabou de falhar",
        "imagem.py",
        "        if nome in _MODELO_INVALIDO:\n            continue\n",
        "        if False:\n            continue\n",
        ["python3", "imagem.py"],
    ),
    (
        "volta a banir um modelo que a conta TEM",
        "imagem.py",
        '    if _da_conta and str(nome) in _da_conta:\n',
        "    if False:\n",
        ["python3", "imagem.py"],
    ),
    # O MAIS GRAVE: "nao consegui analisar" virando "esta tudo suficiente".
    # Apontado pelo ChatGPT e confirmado no codigo em imagem.py:2098.
    (
        "a triagem que falha volta a liberar as oito pecas",
        "imagem.py",
        '                    "viavel": False,\n',
        '                    "viavel": True,\n',
        ["python3", "imagem.py"],
    ),
    # ── 06/10: O CARTÃO CONTADO DUAS VEZES NA META DE GASTOS ────────────
    #
    # A meta somava o pagamento da fatura (extrato) E cada compra da fatura
    # confirmada. E a compra pesava no mês da COMPRA: a parcela 7/10 de
    # março caía em março. Regra do dono: "a régua é o CAIXA".
    (
        "o pagamento da fatura volta a somar por cima das compras",
        "lancamentos.py",
        "        if so_saida and _eh_pagamento_de_fatura(l, fin, valor):\n            continue\n",
        "        if False:\n            continue\n",
        ["python3", "lancamentos.py"],
    ),
    (
        "a compra do cartao volta a pesar no mes da compra",
        "lancamentos.py",
        "    if t.startswith(TIPO_FATURA) and len(t) >= len(TIPO_FATURA) + 7:\n",
        "    if False:\n",
        ["python3", "lancamentos.py"],
    ),
    (
        "a fatura gravada antes da regra volta a duplicar quando anexada",
        "lancamentos.py",
        '            if antigo is not None and str(antigo.get("tipo") or "").strip() in ("", tipo):\n',
        "            if False:\n",
        ["python3", "lancamentos.py"],
    ),
    (
        "as compras do cartao deixam de ser descontadas do pago",
        "lancamentos.py",
        "        if eh_do_cartao(l) and v < 0 and _fv.consome_meta(fin):\n",
        "        if False:\n",
        ["python3", "lancamentos.py"],
    ),
    (
        "o C.O volta a perder a fatura paga e nao anexada",
        "lpv_mensal.py",
        "    if _resto > 0:\n        por_finalidade[_lan.FATURA]",
        "    if False:\n        por_finalidade[_lan.FATURA]",
        ["python3", "lpv_mensal.py"],
    ),
    (
        "a fatura gravada antes do mes do caixa volta a nao abater o pagamento",
        "lancamentos.py",
        "            or str(l.get(\"conta\") or \"\").startswith(CONTA_CARTAO))\n",
        "            or False)\n",
        ["python3", "lancamentos.py"],
    ),
    # ── 06/10: A ABA FATURAS ERA UM AVISO SEM CAMPO DE ANEXAR ───────────
    (
        "a aba Faturas volta a esconder o pago sem fatura lancada",
        "extratos_tela.py",
        '        "sem_detalhe": round(max(pago - detalhado, 0.0), 2),\n',
        '        "sem_detalhe": 0.0,\n',
        ["python3", "extratos_tela.py"],
    ),
    (
        "a tela de Faturas quebra ao desenhar o mes",
        "extratos_tela.py",
        "f\"R$ {_fmt(r['compras_total'])}\",",
        "f\"R$ {_fmt(r['compras'])}\",",
        ["python3", "checar_tela.py"],
    ),
    (
        "a aba Faturas do menu volta a ser so um aviso",
        "gestao.py",
        '    _abrir_tela("extratos_tela", usuario_logado, "pagina_faturas")\n',
        '    st.info("As faturas ainda são lidas dentro de Conta corrente.")\n',
        ["python3", "checar_tela.py"],
    ),
    # ── 06/10: A FILA PERGUNTAVA CADA PARCELA, E SALVAVA UMA POR UMA ────
    (
        "cada parcela volta a ser uma pergunta",
        "favorecidos.py",
        '    return re.sub(r"\\s*\\d{1,2}\\s*/\\s*\\d{1,2}\\s*$", "", t).strip(" ·-")\n',
        "    return t\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "juntar as parcelas volta a esconder cada lancamento",
        "extratos_tela.py",
        '        d["itens"] = list(d.get("itens") or []) + list(item.get("itens") or [])\n',
        "",
        ["python3", "extratos_tela.py"],
    ),
    (
        "salvar em massa volta a apagar a resposta do outro sentido",
        "favorecidos.py",
        '            k = (chave(l.get("favorecido")),\n                 str(l.get("tipo") or "saida").strip().lower() or "saida")\n',
        '            k = (chave(l.get("favorecido")), "saida")\n',
        ["python3", "favorecidos.py"],
    ),
    (
        "a celula vazia da fila volta a gravar 'nan' como finalidade",
        "extratos_tela.py",
        '    fin = fin.strip() if isinstance(fin, str) else ""\n',
        '    fin = str(fin or "").strip()\n',
        ["python3", "extratos_tela.py"],
    ),
    (
        "a finalidade em massa deixa de valer para os marcados",
        "extratos_tela.py",
        "    if not fin and l.get(\"marcar\") is True and massa:\n",
        "    if False:\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "nome curto do custo fixo volta a casar com qualquer descricao",
        "custo_real.py",
        '    if len(_fv.chave(item).replace(" ", "")) >= NOME_MINIMO:\n',
        "    if True:\n",
        ["python3", "custo_real.py"],
    ),
    (
        "o custo fixo volta a exigir a coluna preenchida para casar pelo nome",
        "custo_real.py",
        "    nomes = nomes_do_item(linha)\n",
        "    nomes = apelidos(linha)\n",
        ["python3", "custo_real.py"],
    ),
    (
        "o nome do item volta a alargar a coluna que o dono preencheu",
        "custo_real.py",
        "    if nomes:\n        return nomes\n",
        "",
        ["python3", "custo_real.py"],
    ),
    (
        "a fatura confirmada volta a nao atualizar o custo fixo do mes",
        "extratos_tela.py",
        "            st.success(_msg)\n            _conferir_custo_real(classificados, _comp)\n",
        "            st.success(_msg)\n",
        ["python3", "extratos_tela.py"],
    ),
    # ── 07/10: A BARRA DE PENALIDADE CHEIA COM ZERO, E A TV CORTANDO METAS ──
    (
        "a barra de penalidade volta a encher sem penalidade nenhuma",
        "placar_core.py",
        "        pct = min(q / t * 100.0, 100.0)\n",
        "        pct = 100.0\n",
        ["python3", "placar_core.py"],
    ),
    (
        "a TV volta a cortar as ultimas linhas das metas",
        "placar.py",
        "      if (ult) {{ need = Math.max(need, ult.offsetTop + ult.offsetHeight + 8); }}\n",
        "      if (ult) {{ need = 0; }}\n",
        ["python3", "placar_core.py"],
    ),
    (
        "a Analise de Metas volta a ter a propria conta da barra de penalidade",
        "analise_metas.py",
        "    pct_pen_n, txt_pen_n = _pc.barra_penalidades(pen_qtd, max_pen_n)\n",
        "    pct_pen_n, txt_pen_n = min(pen_qtd / (max_pen_n + 1) * 100, 100), \"\"\n",
        ["python3", "placar_core.py"],
    ),
    (
        "Assinaturas volta a ficar fora do Operacional",
        "gestao.py",
        '        _abrir_tela("assinaturas_tela", usuario_logado)\n',
        "        pass\n",
        ["python3", "checar_tela.py"],
    ),
    # ── 07/10: O LPV DO MÊS CORRENTE PELA PROJEÇÃO DE VENDAS ────────────
    (
        "o LPV vigente volta a ignorar a projecao do mes",
        "financeiro.py",
        "    proj = lpv_do_mes_projetado(hoje)\n",
        "    proj = None\n",
        ["python3", "financeiro.py"],
    ),
    (
        "o LPV projetado volta a nao ler a projecao digitada",
        "lpv_mensal.py",
        "    vendas = _mg.projecao_vendas(ano, mes)\n",
        "    vendas = 0.0\n",
        ["python3", "lpv_mensal.py"],
    ),
    (
        "a aba antiga da meta volta a esconder a coluna da projecao",
        "meta_gastos.py",
        "    if [c for c in COLUNAS if c not in cab]:\n",
        "    if False:\n",
        ["python3", "meta_gastos.py"],
    ),
    (
        "o Salvar da meta volta a perder a projecao",
        "meta_gastos_tela.py",
        "usuario=usuario_logado, projecao=_proj)",
        "usuario=usuario_logado)",
        ["python3", "checar_tela.py"],
    ),
    (
        "a TV volta a medir a caixa esticada e o bloco cresce a cada minuto",
        "placar.py",
        "      if (ult) {{ need = Math.max(need, ult.offsetTop + ult.offsetHeight + 8); }}\n",
        "      need = Math.max(need, bb.children[i].scrollHeight || 0);\n",
        ["python3", "placar_core.py"],
    ),
    (
        "o equilibrio volta a ser custo fixo dividido pela margem do mes",
        "home_gestao.py",
        "            \"operacional\": _eq_meta,\n",
        "            \"operacional\": comp.get(\"equilibrio_hoje\"),\n",
        ["python3", "home_gestao.py"],
    ),
    (
        "o equilibrio volta a ignorar a meta de gastos",
        "equilibrio_caixa.py",
        "    return round(meta / mb, 2)\n",
        "    return round(meta, 2)\n",
        ["python3", "equilibrio_caixa.py"],
    ),
    (
        "a Monique volta a sumir dos gestores ja gravados",
        "folha_salarial.py",
        "    df, _faltando = com_gestores_pedidos(df)\n",
        "    _faltando = []\n",
        ["python3", "checar_tela.py"],
    ),
    # ── 07/10: COLUNA CONFIGURADA OU EXCLUÍDA CONTINUAVA NO AVISO E NA TV ──
    (
        "o aviso de coluna volta a comparar a grafia exata",
        "analise_metas.py",
        "    novas = _pc.colunas_sem_config(do_board, salvas)\n",
        "    novas = [c for c in do_board if c not in _pc.COLUNAS_CONFIG and c not in salvas]\n",
        ["python3", "placar_core.py"],
    ),
    (
        "a configuracao de coluna volta a nao reconhecer outra grafia",
        "placar_core.py",
        "        if n in COLUNAS_CONFIG or n in (salvas or {}) or chave_coluna(n) in chaves:\n",
        "        if n in COLUNAS_CONFIG or n in (salvas or {}):\n",
        ["python3", "placar_core.py"],
    ),
    (
        "a TV volta a desenhar com as metas guardadas por 10 minutos",
        "placar.py",
        '    for _mod, _fn in (("metas_config", "carregar_todas"),\n',
        '    for _mod, _fn in (("metas_config_x", "carregar_todas"),\n',
        ["python3", "placar_core.py"],
    ),
    # ── 07/10: FINALIDADES EM MASSA, SEM ADS PRÉ-SELECIONADO ────────────
    (
        "a lista de Finalidades volta a ser uma linha por vez",
        "finalidades_tela.py",
        "        _et._perguntar(fila, _fv, usuario_logado)\n",
        "        pass\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "a fila volta a abrir sem '— escolher —'",
        "extratos_tela.py",
        "        \"finalidade\": (_sug.get(chave_do_item(i)) or (\"\",))[0] or ESCOLHA,\n",
        "        \"finalidade\": (_sug.get(chave_do_item(i)) or (\"\",))[0] or None,\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "'— escolher —' volta a ser gravado como finalidade",
        "extratos_tela.py",
        "    if fin == vazio:\n        fin = \"\"\n",
        "",
        ["python3", "extratos_tela.py"],
    ),
    # ── 07/10: BÔNUS DIZ O QUE CADA UM ATINGIU ──────────────────────────
    (
        "o bonus volta a esconder o criterio que reprovou",
        "headcount.py",
        '        ind = "Individual não" + (f": {\', \'.join(falha)}" if falha else "")\n',
        '        ind = "Individual não"\n',
        ["python3", "headcount.py"],
    ),
    (
        "a apuracao volta a jogar fora os criterios reprovados",
        "headcount.py",
        '            "atingiu": atingiu(ap),\n',
        "",
        ["python3", "headcount.py"],
    ),
    (
        "o rotulo do equilibrio volta a encostar na linha da meta",
        "home_gestao.py",
        "        if fora[ordem[k]] - fora[ordem[k - 1]] < folga:\n",
        "        if False:\n",
        ["python3", "home_gestao.py"],
    ),
    (
        "o extrato cortado pelo banco volta a ser gravado calado",
        "extratos_tela.py",
        "    if dias > 20 and n < 3:\n",
        "    if False:\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "cheques e cartoes voltam a sair numa linha so na meta de gastos",
        "home_gestao.py",
        '        + linha_t("Comprometido · cheques a compensar", _brl(q["cheques"], 0),\n',
        '        + linha_t("Comprometido · cheques e cartões", _brl(q["cheques"], 0),\n',
        ["python3", "home_gestao.py"],
    ),
    (
        "o Ja gasto volta a nao dizer do que e feito",
        "home_gestao.py",
        '        + _composicao(q.get("ja_por"))\n',
        '        + ""\n',
        ["python3", "home_gestao.py"],
    ),
    # ── 09/10: O ERRO 429 — COTA DO GOOGLE POR MINUTO ───────────────────
    (
        "excluir usuario volta a apagar os tokens um por um",
        "auth.py",
        "        _sh_rev.apagar_linhas(aba, linhas)\n",
        "        for ln in sorted(linhas, reverse=True):\n            aba.delete_rows(ln)\n",
        ["python3", "sheets.py"],
    ),
    (
        "aprovar abono volta a gravar celula por celula",
        "abonos.py",
        '        if dados:\n            aba.batch_update(dados, value_input_option="USER_ENTERED")\n',
        "        for d in dados:\n            aba.update_cell(1, 1, d)\n",
        ["python3", "abonos.py"],
    ),
    (
        "o 429 volta a derrubar a tela sem esperar",
        "sheets.py",
        "    gc = gspread.authorize(creds, http_client=_cliente_http())\n",
        "    gc = gspread.authorize(creds)\n",
        ["python3", "sheets.py"],
    ),
    (
        "a espera do 429 volta a ficar presa para sempre",
        "sheets.py",
        "            if codigo != 429 or espera is None:\n",
        "            if codigo != 429:\n",
        ["python3", "sheets.py"],
    ),
    (
        "o abono no meio volta a apagar o resto da janela",
        "abonos.py",
        "                if a_fim < e:\n                    novos.append((a_fim, e))\n",
        "                if False:\n                    novos.append((a_fim, e))\n",
        ["python3", "abonos.py"],
    ),
    # ── 09/10: O EXTRATO DO INTER PELA API ──────────────────────────────
    (
        "a API do Inter volta a gravar de novo o que o CSV ja trouxe",
        "extrato_inter_api.py",
        "        if sobra.get(k):\n",
        "        if False:\n",
        ["python3", "extrato_inter_api.py"],
    ),
    (
        "o debito do Inter volta a entrar como entrada",
        "extrato_inter_api.py",
        '        v = -abs(v) if op == "D" else (abs(v) if op == "C" else v)\n',
        '        v = abs(v) if op == "D" else (abs(v) if op == "C" else v)\n',
        ["python3", "extrato_inter_api.py"],
    ),
    (
        "o CSV volta a duplicar o que a API do Inter ja gravou",
        "extrato_inter_api.py",
        "    return {it[\"id\"] for it in itens\n            if id(it) not in fica and it[\"id\"] not in ja}\n",
        "    return set()\n",
        ["python3", "extrato_inter_api.py"],
    ),
    (
        "o upload do CSV deixa de usar a trava da API",
        "extratos_tela.py",
        "    novos, repetidos, erro_g = _lan.gravar(classificados, conta, usuario_logado,\n                                           pular=_pular)\n",
        "    novos, repetidos, erro_g = _lan.gravar(classificados, conta, usuario_logado)\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "a busca do Inter volta a gravar sem mostrar antes",
        "extratos_tela.py",
        "        if total and st.button(f\"💾 Gravar {total} lançamento(s)\",\n",
        "        if total and True or st.button(f\"💾 Gravar {total} lançamento(s)\",\n",
        ["python3", "checar_tela.py"],
    ),
    # ── 09/10: O MES EM ANDAMENTO, PROJETADO X REAL ─────────────────────
    (
        "o equilibrio do mes em andamento volta a ignorar o provisionado",
        "equilibrio_caixa.py",
        "    eq_real = ponto_de_equilibrio(comprometido, mb_media)\n",
        "    eq_real = ponto_de_equilibrio(meta, mb_media)\n",
        ["python3", "equilibrio_caixa.py"],
    ),
    (
        "o necessario ate hoje volta a ser o mes inteiro",
        "equilibrio_caixa.py",
        "    necessario = round(eq_real * f, 2) if eq_real else None\n",
        "    necessario = eq_real\n",
        ["python3", "equilibrio_caixa.py"],
    ),
    (
        "a pagina volta a mandar so o que ja saiu para o acompanhamento",
        "meta_gastos_tela.py",
        '        _acompanhar_mes(ano, hoje, atual["meta"], _comp)\n',
        '        _acompanhar_mes(ano, hoje, atual["meta"], atual["realizado"])\n',
        ["python3", "checar_tela.py"],
    ),
    # ── 09/10: O EQUILIBRIO REAL DOS MESES FECHADOS ─────────────────────
    (
        "o mes corrente volta a entrar no equilibrio real",
        "equilibrio_caixa.py",
        "    return list(range(1, hoje.month))\n",
        "    return list(range(1, hoje.month + 1))\n",
        ["python3", "equilibrio_caixa.py"],
    ),
    (
        "o equilibrio real volta a usar a margem media, e nao a do mes",
        "equilibrio_caixa.py",
        "    real = None if motivo else round(gasto / (mb_mes / 100.0), 2)\n",
        "    real = None if motivo else round(gasto / (mb_media / 100.0), 2)\n",
        ["python3", "equilibrio_caixa.py"],
    ),
    (
        "o resultado volta a comparar com o faturamento bruto",
        "equilibrio_caixa.py",
        '    faturado = ind.get("faturamento_liquido")\n',
        '    faturado = ind.get("faturamento")\n',
        ["python3", "equilibrio_caixa.py"],
    ),
    (
        "o mes de extrato cortado volta a aparecer como cobriu",
        "equilibrio_caixa.py",
        '        "suspeito": bool(meta and gasto and gasto < float(meta) * 0.5),\n',
        '        "suspeito": False,\n',
        ["python3", "equilibrio_caixa.py"],
    ),
    (
        "o planejado volta a contar o proprio mes na media",
        "equilibrio_caixa.py",
        "    chaves = _bv.meses_com_venda(mapa_vendas, ant[0], ant[1], 3)\n",
        "    chaves = _bv.meses_com_venda(mapa_vendas, a, m, 3)\n",
        ["python3", "equilibrio_caixa.py"],
    ),
    # ── 09/10: AS DEVOLUCOES VEM DA PLANILHA ────────────────────────────
    (
        "a devolucao que so existe no Studio volta a entrar na conta",
        "devolucoes.py",
        "    return linhas, so\n",
        "    return linhas + so, so\n",
        ["python3", "devolucoes.py"],
    ),
    (
        "o Status do Studio deixa de aparecer na devolucao da planilha",
        "devolucoes.py",
        "                    r[c] = s.get(c)\n",
        "                    pass\n",
        ["python3", "devolucoes.py"],
    ),
    (
        "o acompanhamento volta a poder mudar o valor da planilha",
        "devolucoes.py",
        "    campos = {k: v for k, v in (campos or {}).items() if k in ACOMPANHAMENTO}\n",
        "    campos = dict(campos or {})\n",
        ["python3", "devolucoes.py"],
    ),
    (
        "a Home volta a ler as devolucoes gravadas no Studio",
        "devolucoes.py",
        "    return carregar_tudo()[0]\n",
        "    return _do_studio()\n",
        ["python3", "devolucoes.py"],
    ),
    # ── 09/10: O LPV DE SETEMBRO (-0,21) VOLTA AO CAMPO ─────────────────
    (
        "o campo do LPV volta a mostrar o -0,21 gravado",
        "financeiro.py",
        "                                 value=valor_do_campo_lpv(v_lpv),\n",
        "                                 value=(formatar_br(v_lpv) if pd.notna(v_lpv) else \"\"),\n",
        ["python3", "financeiro.py"],
    ),
    (
        "o campo do LPV volta a aceitar gravado negativo",
        "financeiro.py",
        '        return formatar_br(v) if lpv_valido(float(v)) else ""\n',
        '        return formatar_br(v)\n',
        ["python3", "financeiro.py"],
    ),
    # ── 09/10: A PALAVRA PARECIDA E O CADASTRO QUE APRENDE ─────────────
    (
        "a fila volta a nao reconhecer KLINGAI pelo KLING do cadastro",
        "extratos_tela.py",
        "                w = _cr_s.parecido(lanc, n)\n",
        '                w = ""\n',
        ["python3", "extratos_tela.py"],
    ),
    (
        "o cadastro volta a aprender de linha que nao foi custo fixo",
        "extratos_tela.py",
        '        if finalidade_da_linha(l, massa, vazio).upper() not in FINS_COM_ITEM:\n            continue\n',
        "        if False:\n            continue\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "o aprendizado volta a regravar o cadastro a partir do cache",
        "extratos_tela.py",
        "             lambda: (_as.carregar.clear(), _as.carregar())[1],\n",
        "             lambda: _as.carregar(),\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "o apelido aprendido volta a tirar o nome do item da busca",
        "custo_real.py",
        "    atuais = nomes_do_item(linha)\n",
        "    atuais = apelidos(linha)\n",
        ["python3", "custo_real.py"],
    ),
    (
        "parecido volta a aceitar a palavra exata",
        "custo_real.py",
        "        if w != alvo and w.startswith(alvo) and w.isalpha():\n",
        "        if w.startswith(alvo) and w.isalpha():\n",
        ["python3", "custo_real.py"],
    ),
    # ── 07/10: A FILA MOSTRA A PARCELA, E NAO A SOMA ────────────────────
    (
        "a linha da fila volta a mostrar a soma das compras",
        "extratos_tela.py",
        '        "valor": r["valor"],\n',
        '        "valor": float(i.get("total") or 0),\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "a parcela mostrada volta a ser a mais antiga",
        "extratos_tela.py",
        '    return max(itens, key=lambda x: str(x.get("data") or "")) if itens else None\n',
        '    return min(itens, key=lambda x: str(x.get("data") or "")) if itens else None\n',
        ["python3", "extratos_tela.py"],
    ),
    # ── 07/10: A META QUE NÃO SALVOU E A TELA DISSE QUE SALVOU ──────────
    (
        "a gravacao recusada da meta volta a passar por gravada",
        "metas_config.py",
        '        return False, f"{type(e).__name__}: {str(e)[:160]}"\n',
        '        return True, ""\n',
        ["python3", "metas_config.py"],
    ),
    (
        "a tela volta a dizer salvo sem reler a planilha",
        "analise_metas.py",
        "                _dif_cfg = mc.conferir_gravado(ano_cfg, mes_cfg_num, nova_cfg)\n",
        "                _dif_cfg = []\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "o campo diferente do gravado volta a nao avisar",
        "analise_metas.py",
        "            if _dif_tela:\n",
        "            if False:\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "a conferencia volta a ler a meta do cache",
        "metas_config.py",
        "    carregar_todas.clear()\n    df = carregar_todas()\n",
        "    df = carregar_todas()\n",
        ["python3", "metas_config.py"],
    ),
    # ── 07/10: RESUMO MENSAL ────────────────────────────────────────────
    (
        "a compra de custo fixo no cartao volta a contar em Cartoes",
        "resumo_mensal.py",
        "    if _lan.eh_do_cartao(lanc) and fin not in _CARTAO_FICA_NO_LUGAR:\n",
        "    if _lan.eh_do_cartao(lanc):\n",
        ["python3", "resumo_mensal.py"],
    ),
    (
        "a assinatura volta a se misturar ao custo fixo",
        "resumo_mensal.py",
        "    if _assinatura_de(lanc, nomes_assin):\n        return \"Assinaturas\"\n",
        "",
        ["python3", "resumo_mensal.py"],
    ),
    (
        "o pagamento da fatura volta a somar por cima das compras no resumo",
        "resumo_mensal.py",
        "        if _lan.cartao_pago([l]):\n            pagamentos.append(l)\n            continue\n",
        "",
        ["python3", "resumo_mensal.py"],
    ),
    (
        "o mes fechado volta a mostrar provisionado",
        "resumo_mensal.py",
        '                "provisionado": (None if fechado or prov[q] is None\n',
        '                "provisionado": (None if prov[q] is None\n',
        ["python3", "resumo_mensal.py"],
    ),
    (
        "o cheque provisionado volta a esquecer o que ja baixou",
        "resumo_mensal.py",
        '        "Cheques": pago["Cheques"] + prev.get("CHEQUES", 0.0),\n',
        '        "Cheques": prev.get("CHEQUES", 0.0),\n',
        ["python3", "resumo_mensal.py"],
    ),
    (
        "o ADS volta a cair em Outros no Resumo Mensal",
        "resumo_mensal.py",
        '    "ADS": "ADS",\n',
        "",
        ["python3", "resumo_mensal.py"],
    ),
    (
        "o ADS volta a ganhar provisao inventada",
        "resumo_mensal.py",
        '        "ADS": None,\n',
        '        "ADS": 0.0,\n',
        ["python3", "resumo_mensal.py"],
    ),
    (
        "o Resumo Mensal sai de antes de Custos fixos",
        "gestao.py",
        '    "📊 Resumo Mensal": lambda u: _abrir_tela("resumo_mensal", u),\n',
        "",
        ["python3", "checar_tela.py"],
    ),
    # ── 07/10: DINHEIRO EM R$ 58.490,56 EM TODAS AS TABELAS ─────────────
    (
        "o app volta a nao instalar o formato do dinheiro",
        "app.py",
        "rotulos.instalar_moeda(st)\n",
        "pass\n",
        ["python3", "rotulos.py"],
    ),
    (
        "a tabela volta a mostrar R$ 58490.56",
        "rotulos.py",
        "        data[c] = data[c].map(lambda v, _k=casas: brl(v, _k))\n",
        "        pass\n",
        ["python3", "rotulos.py"],
    ),
    (
        "o editor volta a receber texto no lugar do numero",
        "rotulos.py",
        "    if editavel:\n        for c in moeda:\n",
        "    if False:\n        for c in moeda:\n",
        ["python3", "rotulos.py"],
    ),
    (
        "uma coluna rotulada R$ volta a ficar de fora do formato",
        "headcount.py",
        '"Valor (R$)", min_value=0.0, step=0.01, format="R$ %.2f"),',
        '"Valor (R$)", min_value=0.0, step=0.01, format="%.2f"),',
        ["python3", "rotulos.py"],
    ),
    (
        "o embrulho volta a se empilhar a cada passada",
        "rotulos.py",
        '        if original is None or getattr(original, "_ms_moeda", False):\n',
        "        if original is None:\n",
        ["python3", "rotulos.py"],
    ),
    (
        "a lista item a item volta a contar o pagamento da fatura",
        "home_gestao.py",
        "        if _lan.cartao_pago([l]):\n            continue\n",
        "        if False:\n            continue\n",
        ["python3", "home_gestao.py"],
    ),
    (
        "o previsto do cartao volta a ignorar as compras ja lancadas",
        "previsto.py",
        '    if prev.get("FATURA DO CARTÃO") and cartao_detalhado:\n',
        "    if False:\n",
        ["python3", "previsto.py"],
    ),
    (
        "o quadro da Home volta a combinar sem as compras do cartao",
        "home_gestao.py",
        "    combinado, total = _pv.combinar(res, prev, cartao_detalhado)\n",
        "    combinado, total = _pv.combinar(res, prev)\n",
        ["python3", "home_gestao.py"],
    ),
    (
        "o C.O volta a pôr a compra do cartao no mes da compra",
        "lpv_mensal.py",
        "        do_mes = [l for l in do_ano_todo if _lan.mes_de(l) == alvo]\n",
        '        do_mes = [l for l in do_ano_todo if str(l.get("data", "")).startswith(alvo)]\n',
        ["python3", "lpv_mensal.py"],
    ),
    (
        "a fatura volta a lancar sem o mes do vencimento",
        "extratos_tela.py",
        "        _novos, _reps, _marc, _err = _lan_fat.gravar_fatura(\n            classificados, _conta_fat, _comp, usuario_logado)\n",
        "        _novos, _reps, _marc, _err = (*_lan_fat.gravar(\n            classificados, _conta_fat, usuario_logado)[:2], 0, '')\n",
        ["python3", "extratos_tela.py"],
    ),
    # ── 06/10: AS TRES VOZES SOBRE O CENARIO, E A REFACAO QUE PERDIA A ──
    # ── REFERENCIA. Os dois achados do ChatGPT que seguiam abertos.
    (
        "a luz e os materiais da referencia voltam a concorrer com a "
        "direcao de arte",
        "ambientacao_ref.py",
        "    if tem_direcao_de_arte:\n        linhas.append(\n",
        "    if False:\n        linhas.append(\n",
        ["python3", "ambientacao_ref.py"],
    ),
    (
        "o cenario da visao volta a morrer com a passada da geracao",
        "imagem.py",
        "        if _txt:\n            with _TRAVA_CENARIO_VIGENTE:\n",
        "        if False:\n            with _TRAVA_CENARIO_VIGENTE:\n",
        ["python3", "imagem.py"],
    ),
    (
        "o refazer volta a montar a ambientacao crua, sem o cenario escolhido",
        "imagem.py",
        "        ambientacao=ambientacao_do_tipo(cfg, tipo),\n"
        "        direcao_arte=_direcao_de_arte_da_sessao(),\n",
        '        ambientacao=cfg.get("ambientacao", ""),\n'
        "        direcao_arte=_direcao_de_arte_da_sessao(),\n",
        ["python3", "imagem.py"],
    ),
    (
        "o lote novo deixa de apagar o cenario do lote anterior",
        "imagem.py",
        "    with _TRAVA_CENARIO_VIGENTE:\n"
        "        for _k in [k for k in _CENARIO_VIGENTE if k[0] == _p]:\n"
        "            _CENARIO_VIGENTE.pop(_k, None)\n",
        "    with _TRAVA_CENARIO_VIGENTE:\n        pass\n",
        ["python3", "imagem.py"],
    ),
    # ── 07/10: AS VARIACOES DO MESMO PRODUTO ───────────────────────────
    (
        "a geometria volta para a peca cuja regra manda o contrario",
        "imagem.py",
        "    if not blocos or n in (1, 4, 5, 8):\n",
        "    if not blocos or n in (1, 4, 8):\n",
        ["python3", "imagem.py"],
    ),
    (
        "o bloco de geometria para de dizer que nao vira texto na imagem",
        "imagem.py",
        '        "- ESTE BLOCO É INSTRUÇÃO DE ONDE PÔR AS COISAS, E NUNCA TEXTO A\\n"\n',
        '        "- Posicione os elementos conforme abaixo.\\n"\n',
        ["python3", "imagem.py"],
    ),
    (
        "duas triagens com variacao voltam a escolher a primeira",
        "imagem.py",
        "    if len(_com_var) > 1:\n",
        "    if False:\n",
        ["python3", "imagem.py"],
    ),
    (
        "a foto anexada na aba deixa de vencer a da triagem",
        "imagem.py",
        '    _anexadas = list(_dados.get("fotos_bytes") or [])\n',
        "    _anexadas = []\n",
        ["python3", "imagem.py"],
    ),
    (
        "o cache das fotos do Drive some, e cada peca volta a baixar de novo",
        "imagem.py",
        "        if _em_cache:\n            _fora.append(_em_cache)\n",
        "        if False:\n            _fora.append(_em_cache)\n",
        ["python3", "imagem.py"],
    ),
    (
        "o auto-confirmar da proxima variacao volta a disparar a cada rerun",
        "imagem.py",
        'if st.session_state.pop("img_var_autoconfirmar", False):\n',
        'if st.session_state.get("img_var_autoconfirmar", False):\n',
        ["python3", "imagem.py"],
    ),
    (
        "a leitura das variacoes da triagem volta a estourar com JSON ruim",
        "triagem.py",
        "        try:\n            itens = json.loads(texto)\n        except Exception:\n            return []\n",
        "        itens = json.loads(texto)\n",
        ["python3", "triagem.py"],
    ),
    (
        "o bloco de variacao volta a ser removido por indice, e embaralha",
        "triagem.py",
        '    st.session_state[_VAR_IDS] = [i for i in _ids_das_variacoes() if i != vid]\n',
        "    st.session_state[_VAR_IDS] = _ids_das_variacoes()[:-1]\n",
        ["python3", "triagem.py"],
    ),
    (
        "o produto seguinte volta a herdar as variacoes do anterior",
        "triagem.py",
        "        st.session_state.pop(_k, None)\n    _zerar_variacoes()\n",
        "        st.session_state.pop(_k, None)\n",
        ["python3", "triagem.py"],
    ),
    # ── 07/10: OS TRES ACHADOS DO TESTE DA FITA DUPLA FACE ─────────────
    (
        "o juiz volta a cobrar preservacao na pergunta do pedido cumprido",
        "imagem.py",
        '            "O QUE O PEDIDO MANDA PRESERVAR N\u00c3O ENTRA NA PERGUNTA 1.\\n"\n',
        "",
        ["python3", "imagem.py"],
    ),
    (
        "a cor ilegivel volta a ser oferecida para escrever texto",
        "imagem.py",
        '        if not _serve and "texto" in onde:\n',
        "        if False:\n",
        ["python3", "imagem.py"],
    ),
    (
        "o piso de contraste cai e qualquer cor passa a escrever texto",
        "imagem.py",
        "_PISO_CONTRASTE_TEXTO = 4.5\n",
        "_PISO_CONTRASTE_TEXTO = 1.0\n",
        ["python3", "imagem.py"],
    ),
    (
        "a regua da cena volta a eleger a MAIOR medida (o comprimento enrolado)",
        "imagem.py",
        "    for _m_rg in sorted(set(_cm)):\n",
        "    for _m_rg in [max(_cm)]:\n",
        ["python3", "imagem.py"],
    ),
    (
        "a regua da cena vaza para as pecas que ja tem dono do tamanho",
        "imagem.py",
        '    if numero_do_tipo(tipo) not in TIPOS_DE_CENA:\n        return ""\n    _cm = _medidas_em_cm(dados_descricao)\n',
        "    _cm = _medidas_em_cm(dados_descricao)\n",
        ["python3", "imagem.py"],
    ),
    (
        "milimetro volta a ser lido como centimetro, e a escala erra por dez",
        "imagem.py",
        '        if _u == "mm":\n            _fora.append(_n / 10)\n',
        '        if _u == "mm":\n            _fora.append(_n)\n',
        ["python3", "imagem.py"],
    ),
    (
        "a chave de um campo removido volta a viver na lista do formulario",
        "triagem.py",
        '    "triagem_nome_comercial", "triagem_material",\n',
        '    "triagem_nome_comercial", "triagem_material", "triagem_variacao_cores",\n',
        ["python3", "checar_alcance.py"],
    ),
    # ── 09/10: A CONFERENCIA REPROVANDO PECA CERTA ─────────────────────
    (
        "o juiz volta a ter redacao propria sobre a ocupacao",
        "imagem.py",
        '    return (base + f" E a medida desta pe\u00e7a \u00e9: o produto ocupa {_medida} "\n',
        '    return (base + f" E ele ocupa MENOS de {faixa_de_ocupacao(tipo)[0]}% do quadro? "\n',
        ["python3", "imagem.py"],
    ),
    (
        "a ocupacao volta a ser lida como area, e a capa estreita reprova",
        "imagem.py",
        '    return (f"{alvo} da MAIOR dimens\u00e3o do quadro \u2014 a altura, para um produto "\n',
        '    return (f"{alvo} do quadro \u2014 a altura, para um produto "\n',
        ["python3", "imagem.py"],
    ),
    (
        "a peca de cena volta a ser conferida pela regra de marketing",
        "imagem.py",
        "    _base = (_PERGUNTAS_DA_CENA if numero_do_tipo(tipo) in TIPOS_DE_CENA\n             else _PERGUNTAS_DA_PECA)\n",
        "    _base = _PERGUNTAS_DA_PECA\n",
        ["python3", "imagem.py"],
    ),
    # ── 10/10: C.O DA VIABILIDADE PROPORCIONAL AO PRECO ─────────────────
    (
        "a Viabilidade volta a cobrar o C.O fixo por venda",
        "app.py",
        "    custo_operacional = lpv_mensal.co_por_venda(preco, co_taxa)\n    comissao     = calcular_comissao_ml",
        "    custo_operacional = co_taxa\n    comissao     = calcular_comissao_ml",
        ["python3", "checar_tela.py"],
    ),
    (
        "o Preco Minimo volta a abrir com os R$ 8,13",
        "app.py",
        "                                           min_value=0.0, max_value=100.0, value=_co_pct_av,",
        "                                           min_value=0.0, max_value=100.0, value=8.13,",
        ["python3", "checar_tela.py"],
    ),
    (
        "o preco para UC alvo volta a parar antes do alvo na troca de faixa",
        "app.py",
        "    return _ate_o_alvo(hi, uc_alvo, calc_fn)\n",
        "    return round(hi, 2)\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "a taxa do C.O volta a contar mes sem extrato",
        "lpv_mensal.py",
        '        if c.get("motivo") or float(c.get("co") or 0.0) <= 0 or f <= 0:\n',
        "        if f <= 0:\n",
        ["python3", "lpv_mensal.py"],
    ),    # ── 10/10: EQUILIBRIO REAL TAMBEM NO MES SEM META ───────────────────
    (
        "o equilibrio real volta a sumir no mes fechado sem meta",
        "historico.py",
        '        if not (l.get("meta") or l.get("origem") != "sem dado"):\n',
        '        if not l.get("meta"):\n',
        ["python3", "checar_tela.py"],
    ),    # ── 10/10: EQUILIBRIO REAL NO BALANCO DA HOME ───────────────────────
    (
        "a Home volta a nao mostrar o equilibrio pelos gastos reais",
        "home_gestao.py",
        "        + _linha_do_real(d, proj) +\n",
        "        +\n",
        ["python3", "home_gestao.py"],
    ),
    (
        "o comprometido do quadro de gastos deixa de chegar ao balanco",
        "home_gestao.py",
        '    d["faturamento"]["comprometido"] = (_q or {}).get("total")\n',
        "",
        ["python3", "home_gestao.py"],
    ),    # ── 13/10: EXTRATO DO INTER AUTOMATICO ──────────────────────────────
    (
        "a busca automatica do Inter deixa de subir com o Studio",
        "Procfile",
        "{ python inter_auto.py & } && ",
        "",
        ["python3", "inter_auto.py", "--autoteste"],
    ),
    (
        "a busca automatica volta a gravar o que ja estava gravado",
        "inter_auto.py",
        "        nv = _api.novos(lancs, gravados, conta)\n",
        "        nv = lancs\n",
        ["python3", "inter_auto.py", "--autoteste"],
    ),
    (
        "a resposta do Inter fora do formato volta a passar calada",
        "extrato_inter_api.py",
        "                motivo = conferir_resposta(j, lidos)\n",
        "                motivo = ''\n",
        ["python3", "extrato_inter_api.py"],
    ),    # ── 13/10: META DE HORAS SO COM DIAS FECHADOS ───────────────────────
    (
        "as horas de hoje voltam a entrar no feito da meta de horas",
        "relogio_ponto.py",
        "            _fechado = bool(_d_reg) and _d_reg < _hoje_iso\n",
        "            _fechado = True\n",
        ["python3", "relogio_ponto.py"],
    ),
    (
        "a meta de horas volta a ler o total que inclui hoje",
        "analise_metas.py",
        '                        p.get("min_trab_fechado",\n                              p.get("minutos_trabalhados", 0.0)) or 0.0)\n',
        '                        p.get("minutos_trabalhados", 0.0) or 0.0)\n',
        ["python3", "analise_metas.py"],
    ),    # ── 13/10: ABA BOLETOS ──────────────────────────────────────────────
    (
        "o provisionado volta a nao ter os boletos",
        "previsto.py",
        '                     ("CHEQUES", _cheques), ("BOLETOS", _boletos),\n',
        '                     ("CHEQUES", _cheques),\n',
        ["python3", "previsto.py"],
    ),
    (
        "o boleto pago adiantado volta a ficar em aberto",
        "cheques.py",
        '            if d <= tolerancia or (eh_tipo(c, "BOLETO")\n                                   and 0 < antes <= ANTECIPACAO_BOLETO_DIAS):\n',
        "            if d <= tolerancia:\n",
        ["python3", "cheques.py"],
    ),
    (
        "o mesmo boleto anexado duas vezes volta a ser gravado duas vezes",
        "cheques.py",
        "    ld = linha_digitavel(linha)\n    if ld:\n",
        "    ld = ''\n    if ld:\n",
        ["python3", "cheques.py"],
    ),
    (
        "o boleto a pagar volta a contar como ja gasto na Home",
        "home_gestao.py",
        "    ja_saiu = round(total - cheq_cart - boletos - fixos, 2)\n",
        "    ja_saiu = round(total - cheq_cart - fixos, 2)\n",
        ["python3", "home_gestao.py"],
    ),    # ── 13/10: LAYOUT APROVADO — GASTOS REAIS E HISTORICO ───────────────
    (
        "o grafico da Home volta a nao ter a linha do equilibrio real",
        "home_gestao.py",
        "    if eq_real:\n        linhas += (",
        "    if False:\n        linhas += (",
        ["python3", "home_gestao.py"],
    ),
    (
        "a sub-aba Historico some da Home",
        "gestao.py",
        "    if aba == ABA_HISTORICO:\n",
        "    if False:\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "o Historico volta a mostrar o mes que ainda nao fechou",
        "historico.py",
        "        if i not in fechados:\n            continue\n",
        "",
        ["python3", "historico.py"],
    ),    # ── 13/10: LEITOR DE XLSX ATE A ULTIMA LINHA (FORMA 10) ─────────────
    (
        "o xlsx volta a parar no tamanho que o arquivo declara",
        "planilha_xlsx.py",
        "            ws.reset_dimensions()\n",
        "            pass\n",
        ["python3", "planilha_xlsx.py"],
    ),
    (
        "o aviso de extrato incompleto volta a culpar o banco",
        "extratos_tela.py",
        "    if linhas_no_arquivo is not None and int(linhas_no_arquivo) > n:\n",
        "    if False:\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "o leitor do Itau deixa de contar o que nao leu do arquivo",
        "extrato_itau.py",
        "            max((no_arquivo or lidas) - lidas, 0)\n",
        "            0\n",
        ["python3", "planilha_xlsx.py"],
    ),
    # ── 15/10: FATURA EM PDF SEM ANO E O CUSTO FIXO DO MES ───────────────
    (
        "o custo fixo volta a procurar o mes pelo comeco da data",
        "custo_real.py",
        "        do_mes = [l for l in todos if _lan.mes_de(l) == alvo]\n",
        '        do_mes = [l for l in todos if str(l.get("data", "")).startswith(alvo)]\n',
        ["python3", "custo_real.py"],
    ),
    (
        "a fatura volta a tirar o mes da data sem ano",
        "extratos_tela.py",
        '    if re.fullmatch(r"\\d{4}-\\d{2}", comp):\n',
        "    if False:\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "o arquivo sem custo fixo volta a nao dizer nada",
        "extratos_tela.py",
        '        return "Nenhuma cobrança de custo fixo ou assinatura identificada neste arquivo."\n',
        '        return ""\n',
        ["python3", "extratos_tela.py"],
    ),
    # ── 15/10: DEVOLUCOES ZERADAS, BOLINHA DA HOME, LINHAS C, LEMBRETES ───
    (
        "a linha vazia acima do cabecalho volta a virar cabecalho",
        "controle_ms.py",
        '            if all(c is None or str(c).strip() == "" for c in linha):\n                continue\n            cabecalho = _cabecalho(linha)\n',
        "            cabecalho = _cabecalho(linha)\n",
        ["python3", "controle_ms.py"],
    ),
    (
        "a Home volta a dizer nenhuma devolucao quando nao leu",
        "home_gestao.py",
        "    if linhas or not avisos_do_leitor:\n        return \"\"\n",
        "    return \"\"\n",
        ["python3", "home_gestao.py"],
    ),
    (
        "Painel e Historico voltam ao botao segmentado",
        "gestao.py",
        '    aba = st.radio("Home", _ops_home, horizontal=True,\n',
        '    aba = st.segmented_control("Home", _ops_home,\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "os nomes das linhas da meta voltam a se encostar",
        "home_gestao.py",
        "    _ys = _espalhar([m[0] for m in marcas])\n",
        "    _ys = [m[0] for m in marcas]\n",
        ["python3", "home_gestao.py"],
    ),
    # A caixa 'Projeção · pela meta de gastos' saiu a pedido do dono (09/11);
    # a guarda do contrário é 'a meta de gastos digitada volta ao balanco'.
    (
        "o lembrete marcado como feito continua na tela",
        "lembretes.py",
        '        if x["chave"] in feitos:\n            continue\n',
        "",
        ["python3", "lembretes.py"],
    ),
    (
        "a Home deixa de mostrar os lembretes",
        "home_gestao.py",
        "        _lem.mostrar(st, usuario_logado, datetime.now(_pc_lem.FUSO).date())\n",
        "        pass\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "os lembretes voltam a mostrar a semana inteira, e nao so ate o proximo dia util",
        "lembretes.py",
        '    return [x for x in itens if x["data"] <= limite]\n',
        '    return [x for x in itens if x["dias"] <= 7]\n',
        ["python3", "lembretes.py"],
    ),
    (
        "o lembrete de segunda volta a aparecer so no domingo",
        "lembretes.py",
        "    while d.weekday() >= 5 or d in feriados_nacionais(d.year):\n",
        "    while d in feriados_nacionais(d.year):\n",
        ["python3", "lembretes.py"],
    ),
    (
        "o atrasado sem Feito volta a sumir da Home",
        "lembretes.py",
        '    return [x for x in itens if x["data"] <= limite]\n',
        '    return [x for x in itens if hoje < x["data"] <= limite]\n',
        ["python3", "lembretes.py"],
    ),
    (
        "o quadro de lembretes volta a aparecer vazio",
        "lembretes.py",
        "    if not perto:\n        return",
        "    if False:\n        return",
        ["python3", "checar_tela.py"],
    ),
    (
        "a assinatura paga volta a aparecer como 'nao apareceu' (apelido com ';')",
        "assinaturas.py",
        '                   and any(_casa(l, {"favorecido": n}) for n in nomes)]\n',
        "                   and _casa(l, linha)]\n",
        ["python3", "assinaturas.py"],
    ),
    (
        "a exclusao de anuncio volta a apagar o que nao finalizou (19/11)",
        "excluir_anuncios_ml.py",
        '        return (False, f"não finalizou: {erro}")\n',
        "        pass\n",
        ["python3", "excluir_anuncios_ml.py"],
    ),
    (
        "a consulta de anuncio volta a liberar quando a lista nao veio (26/11)",
        "consulta_anuncio.py",
        "    if erro or not lista:\n",
        "    if False:\n",
        ["python3", "consulta_anuncio.py"],
    ),
    (
        "a consulta de anuncio volta a gravar lista vazia por cima da boa (26/11)",
        "consulta_anuncio.py",
        "    if not lista:\n        return False, \"a planilha não trouxe",
        "    if False:\n        return False, \"a planilha não trouxe",
        ["python3", "consulta_anuncio.py"],
    ),
    (
        "a exclusao volta a tirar anuncio de outra conta (19/11)",
        "excluir_anuncios_ml.py",
        '        if uid and str(b.get("seller_id")) != str(uid):\n',
        "        if False:\n",
        ["python3", "excluir_anuncios_ml.py"],
    ),
    (
        'a Home volta a dar porcentagem quando a projecao ja passa do alvo',
        'home_gestao.py',
        '    if proj >= alvo:\n        return f"Vai superar em {_brl(proj - alvo, 0)}", None, True\n',
        '    if False:\n        return f"Vai superar em {_brl(proj - alvo, 0)}", None, True\n',
        ['python3', 'home_gestao.py'],
    ),
    (
        'o faturamento por plataforma volta a contar o cancelado',
        'home_gestao.py',
        '            v = float(d.get("total") or 0.0) - float(d.get("cancelado") or 0.0)\n',
        '            v = float(d.get("total") or 0.0)\n',
        ['python3', 'home_gestao.py'],
    ),
    (
        'o saldo do mes volta a mostrar o negativo da meta depois de estourar',
        'home_gestao.py',
        '    if saldo >= 0 or not eq_real:\n',
        '    if True:\n',
        ['python3', 'home_gestao.py'],
    ),
    (
        'a meta de gastos sai de baixo do balanco e as devolucoes de baixo dos indicadores (print do dono, 20/10)',
        'home_gestao.py',
        "            'grid-template-areas:\\'fat ind\\' \\'gas dev\\';'\n",
        "            'grid-template-areas:\\'fat ind\\' \\'fat gas\\' \\'dev dev\\';'\n",
        ['python3', 'home_gestao.py'],
    ),
    (
        'o dia do alvo volta a prometer dia depois do fim do mes',
        'home_gestao.py',
        '    return f"Dia {d}" if d <= dias else "Não chega no mês"\n',
        '    return f"Dia {d}"\n',
        ['python3', 'home_gestao.py'],
    ),
    (
        'o faturamento dia a dia volta a somar o cancelado',
        'bling_api.py',
        '            por_dia[dia] = por_dia.get(dia, 0.0) + (0.0 if sid in ids else valor)\n',
        '            por_dia[dia] = por_dia.get(dia, 0.0) + valor\n',
        ['python3', 'bling_api.py'],
    ),
    (
        'o SFP da TikTok volta a nao ter teto de R$ 50',
        'app.py',
        '    return preco * pct, taxa, min(preco * TIKTOK_SFP_PCT, TIKTOK_SFP_TETO)\n',
        '    return preco * pct, taxa, preco * TIKTOK_SFP_PCT\n',
        ['python3', 'checar_tela.py'],
    ),
    (
        'a comissao do afiliado da TikTok some da viabilidade',
        'app.py',
        '    afiliado = preco * float(afiliado_pct or 0.0)\n',
        '    afiliado = 0.0\n',
        ['python3', 'checar_tela.py'],
    ),
    (
        'a faixa abaixo de R$ 50 da TikTok volta a cobrar como a de cima',
        'params_oficiais.py',
        '    (0.00,   49.99, 0.10, 4.00),\n',
        '    (0.00,   49.99, 0.06, 6.00),\n',
        ['python3', 'checar_tela.py'],
    ),
    (
        'o boleto pago sem cadastro volta a ficar BOLETO calado',
        'extratos_tela.py',
        '            l["finalidade"] = "MERCADORIA"\n',
        '            l["finalidade"] = "BOLETO"\n',
        ['python3', 'extratos_tela.py'],
    ),
    (
        'o boleto cadastrado volta a virar mercadoria (conta duas vezes)',
        'extratos_tela.py',
        '        if chave(l) in pagos:\n',
        '        if False:\n',
        ['python3', 'extratos_tela.py'],
    ),
    (
        'o boleto (mercadoria) volta a entrar no C.O.',
        'composicao.py',
        'LPV_ALEM_DO_OPERACIONAL = ("PÁGINA DO ML", "TARIFA BANCÁRIA")\n',
        'LPV_ALEM_DO_OPERACIONAL = ("PÁGINA DO ML", "BOLETO", "TARIFA BANCÁRIA")\n',
        ['python3', 'lpv_mensal.py'],
    ),
    (
        "o 5o dia util volta a contar o feriado",
        "lembretes.py",
        "        if d.weekday() < 5 and d not in fer:\n",
        "        if d.weekday() < 5:\n",
        ["python3", "lembretes.py"],
    ),
    # ── 15/10: VISAO GERAL ───────────────────────────────────────────────
    (
        "a planilha volta a somar por cima do extrato do mesmo banco e mes",
        "visao_geral.py",
        "                or (mes, banco) in tem_banco):\n",
        "                or False):\n",
        ["python3", "visao_geral.py"],
    ),
    (
        "o cartao da planilha volta a somar por cima da fatura do Studio",
        "visao_geral.py",
        "        if not mes.startswith(pref) or mes in tem_cartao:\n",
        "        if not mes.startswith(pref):\n",
        ["python3", "visao_geral.py"],
    ),
    (
        "a assinatura paga no cartao volta a sumir dentro do cartao no resumo",
        "visao_geral.py",
        '            fin = ("ASSINATURAS" if i.get("quadro") == "Assinaturas"\n',
        '            fin = ("ASSINATURAS" if False\n',
        ["python3", "visao_geral.py"],
    ),
    (
        "o mes corrente passa a receber o cadastro como se estivesse pago",
        "visao_geral.py",
        "        if (int(ano), m) >= (hoje.year, hoje.month):\n            break\n",
        "",
        ["python3", "visao_geral.py"],
    ),
    (
        "a aba Visao Geral some da Home (19/10: saiu da barra de Gestao)",
        "gestao.py",
        "        _vg.pagina(usuario_logado)\n",
        "        pass\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "o cheque volta a somar por cima do extrato do Itau LG",
        "visao_geral.py",
        "        if not mes.startswith(pref) or (mes, BANCO_DOS_CHEQUES) in tem_banco:\n",
        "        if not mes.startswith(pref):\n",
        ["python3", "visao_geral.py"],
    ),
    # ── 15/10: VISAO GERAL > FATURAMENTO E CONFERENCIA BLING ─────────────
    (
        "a conferencia volta a acusar pedido do Bling fora do mes",
        "visao_faturamento.py",
        "                if k not in planilha and str(b.get(\"data\", \"\")).startswith(alvo)]\n",
        "                if k not in planilha]\n",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "o bloco de % do FAT. CONSOLIDADO volta a sobrescrever 2025",
        "visao_faturamento.py",
        "        if m in vistos:\n            continue\n",
        "",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "a venda nova sem formula volta a entrar na UC e nao nas vendas",
        "visao_faturamento.py",
        "    return 1.0 if _num(l.get(\"FAT TOTAL\")) and not _num(l.get(\"DEVOLUÇÃO\")) > 0 else 0.0\n",
        "    return 0.0\n",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "o mes sem LPV volta a ficar sem UC",
        "visao_faturamento.py",
        "    lpv = _num(l.get(\"LPV\")) or float(lpv_reserva or 0)\n",
        "    lpv = _num(l.get(\"LPV\"))\n",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "a conferencia volta a rodar com a planilha pela metade",
        "visao_faturamento.py",
        "    return bool(r) and r[\"linhas\"] > 0 and not r[\"sem_sku\"] and not r[\"sem_custo\"]\n",
        "    return bool(r) and r[\"linhas\"] > 0\n",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "o mes corrente volta a mostrar CRESC. contra o mes cheio do ano anterior",
        "visao_faturamento.py",
        "            cf = ((f1 / f0 - 1) * 100) if f0 and f1 and not corrente else None\n",
        "            cf = ((f1 / f0 - 1) * 100) if f0 and f1 else None\n",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "o selo BLING volta a aparecer sem o valor ter vindo do Bling",
        "visao_faturamento.py",
        "BLING</span>\" if corrente and bling else \"\"}",
        "BLING</span>\" if corrente else \"\"}",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "a falha do Bling volta a ficar guardada meia hora na conferencia",
        "visao_faturamento.py",
        "        raise _FalhaBling(lista, erro)\n    return lista\n",
        "        pass\n    return lista\n",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "os pedidos do Bling voltam a sumir quando uma pagina falha",
        "bling_api.py",
        "    return ([pedido_resumido(p, ids, canais) for p in lista], erro)\n",
        "    return (([] if erro else [pedido_resumido(p, ids, canais) for p in lista]), erro)\n",
        ["python3", "bling_api.py"],
    ),
    (
        "a linha curta volta a derrubar a aba do Controle MS",
        "controle_ms.py",
        "        linhas.append(linha + (None,) * (len(cabecalho) - len(linha)))\n",
        "        linhas.append(linha)\n",
        ["python3", "controle_ms.py"],
    ),
    # Leitura por partes do historico do Trello (dono, 06/12: completa as 6h,
    # no resto do dia so as novas).
    (
        "a leitura completa das 6h deixa de acontecer",
        "placar_core.py",
        '    if base["completa_em"] < _ultima_leitura_completa_devida(agora_dt):\n',
        '    if False:\n',
        ["python3", "placar_core.py"],
    ),
    (
        "a acao repetida da sobreposicao entra duas vezes",
        "placar_core.py",
        "        if k in chaves:\n            continue\n",
        "",
        ["python3", "placar_core.py"],
    ),
    (
        "falha ao ler as acoes novas serve a base velha",
        "placar_core.py",
        "    if erro or truncado:\n        return None, f\"leitura das novas falhou: {erro or 'truncada'}\"\n",
        "",
        ["python3", "placar_core.py"],
    ),
    (
        "cache vencido volta a reler os 120 dias do Trello",
        "placar_core.py",
        "    por_card, diag = _incremento_cru(desde_iso)\n",
        "    por_card, diag = None, \"desligado\"\n",
        ["python3", "placar_core.py"],
    ),
    (
        "a aba Faturamento some da Visao Geral",
        "visao_geral.py",
        "    if aba == ABAS[1]:\n",
        "    if False:\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "a DIN FINANCAS volta a receber o LPV do mes em andamento",
        "excel_ms.py",
        '           if r.get("lpv") is not None and _lm.mes_fechado(ano, m, hoje)}\n',
        '           if r.get("lpv") is not None}\n',
        ["python3", "excel_ms.py"],
    ),
    (
        "a DIN FINANCAS (sem coluna de ano) volta a receber outro ano",
        "excel_ms.py",
        "    if int(ano) != hoje.year:\n        return {}, {}\n",
        "",
        ["python3", "excel_ms.py"],
    ),
    (
        "o bloco LPV da DIN FINANCAS volta a engolir os meses do bloco C.O.",
        "excel_ms.py",
        "                if m in achados:\n                    return achados\n",
        "",
        ["python3", "excel_ms.py"],
    ),
    (
        "a previa da DIN FINANCAS volta a chamar a rede com o link pessoal",
        "financeiro.py",
        "        if not _xm.eh_da_empresa(link):\n",
        "        if False:\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "o link pessoal do Controle MS volta a ir pela Graph da empresa",
        "controle_ms.py",
        "        if _xm.eh_da_empresa(link) and not _xm.configurado():\n",
        "        if not _xm.configurado():\n",
        ["python3", "controle_ms.py"],
    ),
    (
        "o kit de 30 volta a decidir o ranking de produtos (venda pontual)",
        "produtos_analise.py",
        '    return x["q"] >= max(PONTUAL_X * med.get(x["produto"], 1.0), PONTUAL_X)\n',
        "    return False\n",
        ["python3", "produtos_analise.py"],
    ),
    (
        "produto de 1 mes volta a entrar em dando certo",
        "produtos_analise.py",
        '        if (p["ucv"] >= 1.0 and disp >= 3\n',
        '        if (p["ucv"] >= 1.0 and disp >= 1\n',
        ["python3", "produtos_analise.py"],
    ),
    (
        "mes sem LPV do Studio volta a ficar sem UC (sem a coluna LPV da planilha)",
        "produtos_analise.py",
        '            lpv, fonte = _bv._num(g("lpv_planilha")), "planilha"\n',
        '            lpv, fonte = None, "planilha"\n',
        ["python3", "produtos_analise.py"],
    ),
    (
        "a pagina de Produtos volta a abrir para quem nao e dono",
        "produtos_analise.py",
        "    if not auth.eh_dono(usuario_logado):\n",
        "    if False:\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "a gravacao na DIN volta a mandar outro valor que nao o da previa",
        "excel_ms.py",
        '                         json={"values": [[i["novo"]]]})\n',
        '                         json={"values": [[0]]})\n',
        ["python3", "excel_ms.py"],
    ),
    (
        "o botao de gravar na DIN volta a funcionar sem a confirmacao",
        "financeiro.py",
        "                     use_container_width=True, disabled=not conf):\n",
        "                     use_container_width=True, disabled=False):\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "o C.O. do mes corrente volta a ignorar o real ja lancado",
        "lpv_mensal.py",
        "    valor = max(real, real + falta)\n",
        "    valor = previsto\n",
        ["python3", "lpv_mensal.py"],
    ),
    (
        "o C.O. do mes corrente volta a entrar na DIN sem taxa (numero inventado)",
        "excel_ms.py",
        '    if co_corrente and not co_corrente.get("sem_taxa") and co_corrente.get("valor"):\n',
        '    if co_corrente and co_corrente.get("valor"):\n',
        ["python3", "excel_ms.py"],
    ),
    (
        "a IA volta a passar por cima da correcao manual do dono",
        "produtos_grupos.py",
        '        if fora.get(t, {}).get("origem") == "manual" and origem != "manual":\n            continue\n',
        "",
        ["python3", "produtos_grupos.py"],
    ),
    (
        "nicho fora da lista volta a entrar (a fatia por nicho nao soma)",
        "produtos_grupos.py",
        '        nicho = g.get("nicho") if g.get("nicho") in NICHOS else "Outros"\n',
        '        nicho = g.get("nicho") or "Outros"\n',
        ["python3", "produtos_grupos.py"],
    ),
    (
        "uma coluna do ranking de produtos volta a abrir com top 5 (assimetrico)",
        "produtos_analise.py",
        '        col.markdown(_coluna_html(nome, sub, _rk, TOP_VISIVEL, alvo),\n',
        '        col.markdown(_coluna_html(nome, sub, _rk, 5 if nome != "Ano" else 10, alvo),\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "os impostos mensais do dia 20 somem dos lembretes da Home",
        "lembretes.py",
        '    ("impostos_20", "Demais impostos", ("dia_adia", 20), "dia 20 · sem dia útil, adia"),\n',
        "",
        ["python3", "lembretes.py"],
    ),
    (
        "a tarifa bancaria volta a ficar sem lado (fora da conta do equilibrio)",
        "composicao.py",
        '             "TARIFA BANCÁRIA")',
        '             )',
        ["python3", "composicao.py"],
    ),
    (
        "a tarifa bancaria some da lista de finalidades e a celula aparece em branco",
        "favorecidos.py",
        '"BOLETO", "TARIFA BANCÁRIA",',
        '"BOLETO",',
        ["python3", "extratos_tela.py"],
    ),
    (
        "a pagina de produtos deixa de padronizar os nichos ao abrir",
        "produtos_analise.py",
        "            mapa, _padr, erro_nicho = _pg.padronizar_pendentes(mapa)\n",
        "            _padr, erro_nicho = 0, \"\"\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "a padronizacao de nichos passa por cima da correcao manual do dono",
        "produtos_grupos.py",
        '        if g.get("origem") == "ia" and g["produto"] in nicho_de:\n',
        '        if g["produto"] in nicho_de:\n',
        ["python3", "produtos_grupos.py"],
    ),
    (
        "produto com titulo corrigido a mao volta a ir para a IA em vez de herdar o nicho do dono",
        "produtos_grupos.py",
        "    novo = padronizar(mapa, do_dono)\n",
        "    novo = dict(mapa)\n",
        ["python3", "produtos_grupos.py"],
    ),
    (
        "a volta da autorizacao do Mercado Livre deixa de ser tratada",
        "app.py",
        "    _conta_ml, _apelido_ml, _erro_ml = _ml_cb.processar_callback(st.query_params)\n",
        "    _conta_ml, _apelido_ml, _erro_ml = \"\", \"\", \"\"\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "duas contas do Mercado Livre voltam a poder ser gravadas como a mesma",
        "ml_api.py",
        "    outra = conta_repetida(conta, uid, _todas())\n",
        "    outra = \"\"\n",
        ["python3", "ml_api.py"],
    ),
    (
        "o callback do Mercado Livre volta a trocar o code sem conferir o state",
        "ml_api.py",
        "    if not state_confere(esperado, recebido):\n        return (\"\", \"\", \"o `state` não confere com nenhuma autorização pedida\")\n",
        "",
        ["python3", "ml_api.py"],
    ),
    (
        "a tela do Mercado Livre volta a ler a planilha uma vez por conta",
        "admin.py",
        "            _est = _ests[_conta]\n",
        "            _est = _ml.estado(_conta)\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "gravar o state do Mercado Livre volta a zerar o token",
        "ml_api.py",
        '        return str(dados[nome]) if nome in dados else str((atual or {}).get(nome, ""))\n',
        '        return str(dados.get(nome, ""))\n',
        ["python3", "ml_api.py"],
    ),
    (
        "as linhas do grafico da Home voltam a mostrar so o nome, sem o valor do alvo",
        "home_gestao.py",
        "font-weight=\"700\" text-anchor=\"end\">{rotulo_da_linha(t, v, real)}</text>'",
        "font-weight=\"700\" text-anchor=\"end\">{t}</text>'",
        ["python3", "home_gestao.py"],
    ),
    (
        "clicar na linha do ranking volta a nao abrir o panorama",
        "produtos_analise.py",
        "    escolha = escolha or _abrir\n",
        "",
        ["python3", "checar_tela.py"],
    ),
    (
        "as linhas do ranking voltam a ser so desenho, sem alvo de clique",
        "produtos_analise.py",
        "            f'<div {_clq.alvo(\"pa\", k)} style=\"display:flex;gap:8px;align-items:center;padding:0 6px;margin:3px 0;cursor:pointer;'\n",
        "            f'<div style=\"display:flex;gap:8px;align-items:center;padding:0 6px;margin:3px 0;cursor:pointer;'\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "o Dando certo/errado volta a mostrar barras, lucro e UC sem o nome das colunas",
        "produtos_analise.py",
        "    return cab + corpo\n",
        "    return corpo\n",
        ["python3", "produtos_analise.py"],
    ),
    (
        "o grafico do balanco volta a nao dizer o que e a curva e o tracejado",
        "home_gestao.py",
        "           f' &#160; <tspan fill=\"{VERDE}\">┅</tspan> projeção no ritmo atual</text>' +\n",
        "           f'</text>' +\n",
        ["python3", "home_gestao.py"],
    ),
    (
        "os selos de % da Visao Faturamento voltam a nao dizer que sao contra a meta",
        "visao_faturamento.py",
        "            f'<span style=\"color:{MUTED}\">de {fmt(meta)}</span> &nbsp;{_chip(pc - 100)}{VS_META}</span></div>'\n",
        "            f'<span style=\"color:{MUTED}\">de {fmt(meta)}</span> &nbsp;{_chip(pc - 100)}</span></div>'\n",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "o Por nicho volta a mostrar barra, faturamento, lucro e UC sem o nome das colunas",
        "produtos_analise.py",
        "                      f'<span>Nicho</span><span>Fatia do lucro</span><span style=\"text-align:right\">Faturamento</span>'\n",
        "                      f'<span>Nicho</span><span></span><span style=\"text-align:right\"></span>'\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "clicar numa linha dos gastos da Home volta a nao abrir o consolidado",
        "home_gestao.py",
        "        _abrir_linha_gastos(_abrir, d[\"ano\"], d[\"mes\"])\n",
        "        pass\n",
        ["python3", "home_gestao.py"],
    ),
    (
        "as linhas da meta de gastos voltam a ser so desenho, sem alvo de clique",
        "home_gestao.py",
        "        return f'<span {_clq.alvo(\"hg\", chave)} style=\"display:contents;cursor:pointer;\">'\n",
        "        return f'<span style=\"display:contents;cursor:pointer;\">'\n",
        ["python3", "home_gestao.py"],
    ),
    (
        "o consolidado de fixos volta a misturar todas as finalidades",
        "home_gestao.py",
        '        return (LINHAS_DO_QUADRO[chave], comb({"CUSTO FIXO", "FOLHA", "NÃO OPERACIONAL"}),\n',
        '        return (LINHAS_DO_QUADRO[chave], comb(),\n',
        ["python3", "home_gestao.py"],
    ),
    (
        "no celular a barra lateral volta a deixar uma faixa por cima do conteudo",
        "app.py",
        '  section[data-testid="stSidebar"][aria-expanded="false"] {\n    transform: translateX(-110%) !important;\n',
        '  section[data-testid="stSidebar"][aria-expanded="false"] {\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "no celular o botao de abrir a barra lateral volta a ficar escondido",
        "app.py",
        '  header[data-testid="stHeader"] {\n    display: block !important;\n',
        '  header[data-testid="stHeader"] {\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "o rastreio de etiquetas volta a nao saber quem tirou (autor fora da consulta)",
        "placar_core.py",
        'CAMPOS_ACAO = {"fields": "type,date,data,idMemberCreator", "memberCreator": "false",',
        'CAMPOS_ACAO = {"fields": "type,date,data", "memberCreator": "false",',
        ["python3", "placar_core.py"],
    ),
    (
        "o rastreio volta a culpar o autor errado (o da acao seguinte)",
        "placar_core.py",
        "        passos = [(olds[i][0], olds[i + 1][1] if i + 1 < len(olds) else atual, olds[i][2])\n",
        "        passos = [(olds[i][0], olds[i + 1][1] if i + 1 < len(olds) else atual, olds[min(i + 1, len(olds) - 1)][2])\n",
        ["python3", "placar_core.py"],
    ),
    (
        "a tela de Registros deixa de mostrar quem tirou a etiqueta",
        "admin.py",
        "            st.dataframe(pd.DataFrame(hist), use_container_width=True, hide_index=True)\n",
        "            st.caption(f'{len(hist)} trocas')\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "a Home volta a mostrar lembrete que o extrato ja mostra pago",
        "lembretes.py",
        "            perto, retirados = separar_pagos(perto, lancs, folha,\n",
        "            perto, retirados = (lambda *a: (perto, []))(perto, lancs, folha,\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "os demais impostos voltam a sumir quando so o DAS foi pago",
        "lembretes.py",
        "                    and not any(_as._casa(l, {\"favorecido\": n}) for n in NOMES_DAS)):\n",
        "                    ):\n",
        ["python3", "lembretes.py"],
    ),
    (
        "o lembrete volta a contar ENTRADA como pagamento",
        "lembretes.py",
        "    na_janela = [l for l in (lancs or []) if _saida(l) > 0\n",
        "    na_janela = [l for l in (lancs or []) if True\n",
        ["python3", "lembretes.py"],
    ),
    (
        "a janela do lembrete volta a pegar o pagamento do outro vencimento (TM 05 x 20)",
        "lembretes.py",
        "JANELA_ANTES, JANELA_DEPOIS = 10, 5\n",
        "JANELA_ANTES, JANELA_DEPOIS = 10, 20\n",
        ["python3", "lembretes.py"],
    ),
    (
        "o fim de expediente volta a esperar as 19h em vez das 18h30",
        "fim_expediente.py",
        "CORTE_HORA, CORTE_MIN = 18, 30\n",
        "CORTE_HORA, CORTE_MIN = 19, 0\n",
        ["python3", "fim_expediente.py"],
    ),
    (
        "o fim de semana volta a ser pulado pela rotina do fim de expediente",
        "fim_expediente.py",
        "    if not dia_util:\n        return True\n",
        "    if not dia_util:\n        return False\n",
        ["python3", "fim_expediente.py"],
    ),
    (
        "o fim de expediente volta a deixar de fora o cartao sem membro",
        "fim_expediente.py",
        "            for c in (cartoes or [])]\n\n\ndef diagnosticar",
        "            for c in (cartoes or []) if c.get(\"membros\")]\n\n\ndef diagnosticar",
        ["python3", "fim_expediente.py"],
    ),
    (
        "a rotina volta a sair cedo no fim de semana sem fechar nada",
        "fechar_expediente.py",
        "    dia_util = _pc.eh_dia_util(hoje)\n",
        "    dia_util = _pc.eh_dia_util(hoje)\n    if not dia_util:\n        return 0\n",
        ["python3", "fechar_expediente_conferencia.py"],
    ),
    (
        "o cartao esquecido em andamento volta a contar nos dias seguintes",
        "placar_core.py",
        "    return cortar_no_fim_do_expediente(segs)\n",
        "    return segs\n",
        ["python3", "placar_core.py"],
    ),
    (
        "o trecho de sabado, domingo e feriado volta a contar",
        "placar_core.py",
        "    if not eh_dia_util(loc.date()):\n        return ini\n",
        "    if False:\n        return ini\n",
        ["python3", "placar_core.py"],
    ),
    (
        "a promocao em andamento volta a se misturar com o convite",
        "ml_api.py",
        'SITUACAO = {"started": "em andamento", ',
        'SITUACAO = {"started": "disponível (convite)", ',
        ["python3", "ml_api.py"],
    ),
    (
        "a amostra do ML volta a levar o token para o arquivo",
        "ml_api.py",
        '        return {k: ("<retirado>" if any(c in str(k).lower() for c in _CHAVE_SECRETA)\n',
        '        return {k: ("<retirado>" if False\n',
        ["python3", "ml_api.py"],
    ),
    (
        "a amostra do ML volta a esconder a leitura que falhou",
        "ml_api.py",
        '                                  **({"erro": erro} if erro else\n',
        '                                  **({} if erro else\n',
        ["python3", "ml_api.py"],
    ),
    (
        "a amostra do ML volta a rodar a cada tecla, sem clique",
        "admin.py",
        '        if st.button("Gerar amostra", key="ml_amostra_gerar"):\n',
        '        if st.button("Gerar amostra", key="ml_amostra_gerar") or True:\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "a coluna Desativar volta a contar como segunda demanda",
        "meu_desempenho.py",
        "            if COLUNA_LIVRE not in (x[1] or \"\").upper()]\n",
        "            if True]\n",
        ["python3", "meu_desempenho.py"],
    ),
    (
        "o dia direto (duas batidas) volta a ser cobrado como ponto pendente",
        "relogio_ponto.py",
        "    if _n % 2 == 1:\n",
        "    if _n < 4:\n",
        ["python3", "relogio_ponto.py"],
    ),
    (
        "o atestado (dia sem batida com abono) volta a ser cobrado como falta",
        "relogio_ponto.py",
        "        if float(reg.get(\"minutos_abonados\") or 0) > 0:\n            return None\n",
        "        if False:\n            return None\n",
        ["python3", "relogio_ponto.py"],
    ),
    (
        "o criterio que nao da para medir volta a acusar o colaborador",
        "meu_desempenho.py",
        "    contra = [rot for rot, ok in crit if ok is False]\n",
        "    contra = [rot for rot, ok in crit if not ok]\n",
        ["python3", "meu_desempenho.py"],
    ),
    (
        "o aviso de ociosidade agora volta a comparar hora sem fuso e sumir",
        "meu_desempenho.py",
        "        agora = _dt.now(_pc.FUSO)\n",
        "        agora = _pc.agora_br()\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "a assinatura do ChatGPT volta a contar como custo do Studio",
        "custos_studio.py",
        '    "OpenAI": (("OPENAI",), ("CHATGPT",)),\n',
        '    "OpenAI": (("OPENAI",), ()),\n',
        ["python3", "custos_studio.py"],
    ),
    (
        "o rateio do custo volta a misturar o uso de outro mes",
        "custos_studio.py",
        '        if str(r.get("servico")) != "Anthropic" or not str(r.get("quando", "")).startswith(alvo):\n',
        '        if str(r.get("servico")) != "Anthropic":\n',
        ["python3", "custos_studio.py"],
    ),
    (
        "uma ferramenta volta a chamar a IA sem registrar o uso",
        "produtos_grupos.py",
        '        _uso.registrar("Produtos (agrupar títulos)", "Anthropic", MODELO, r)\n',
        '',
        ["python3", "uso_ia.py"],
    ),
    (
        "o registro de uso volta a derrubar a ferramenta quando a planilha cai",
        "uso_ia.py",
        "                                _usuario()), value_input_option=\"RAW\")\n    except Exception:\n        pass\n",
        "                                _usuario()), value_input_option=\"RAW\")\n    except ZeroDivisionError:\n        pass\n",
        ["python3", "uso_ia.py"],
    ),
    (
        "o aviso de ociosidade volta a tocar o celular a cada rodada",
        "alertas_trello.py",
        "            elif (not e.get(\"avisou_ocio\")\n",
        "            elif (True\n",
        ["python3", "alertas_trello.py"],
    ),
    (
        "o aviso de ociosidade volta a sair antes da folga entre cartoes",
        "alertas_trello.py",
        "                  and agora - datetime.fromisoformat(desde) >= timedelta(minutes=espera)\n",
        "                  and True\n",
        ["python3", "alertas_trello.py"],
    ),
    (
        "a rotina agendada volta a nao avisar as duas demandas",
        "fechar_expediente.py",
        "        _al.main(simular=simular, agora=agora, log=_log)\n",
        "        pass\n",
        ["python3", "fechar_expediente_conferencia.py"],
    ),
    (
        "o clique no ranking volta a recarregar a pagina (link no lugar do botao)",
        "clique.py",
        # A escuta que vale é a avaliada na PÁGINA (o texto de CODIGO, 28/10);
        # a de reserva só roda sem eval, e mutá-la não reintroduz nada.
        "  \"   if (b) { e.preventDefault(); b.click(); }\" +\n",
        "  \"   if (b) { location.search = '?x=1'; }\" +\n",
        ["python3", "checar_navegador.py"],
    ),
    (
        "o Studio volta a ter link target=_self para ele mesmo",
        "produtos_analise.py",
        "            f'<div {_clq.alvo(\"pa\", k)} style=",
        "            f'<a href=\"?x\" target=\"_self\"></a><div {_clq.alvo(\"pa\", k)} style=",
        ["python3", "clique.py"],
    ),
    (
        "o Sair volta a deixar o token valendo no endereco",
        "app.py",
        "        auth.encerrar_sessao(st.query_params.get(\"_s\", \"\"))\n",
        "",
        ["python3", "auth.py"],
    ),
    (
        "o DAS volta a cair no fim de semana em vez de antecipar",
        "lembretes.py",
        '("das_20", "DAS", ("dia_antecipa", 20)',
        '("das_20", "DAS", ("dia", 20)',
        ["python3", "lembretes.py"],
    ),
    (
        "os demais impostos antecipam como o DAS em vez de adiar",
        "lembretes.py",
        '                    d = dia_util_seguinte(d)\n',
        '                    d = dia_util_anterior(d)\n',
        ["python3", "lembretes.py"],
    ),
    (
        "os cheques compensados voltam a aparecer em branco na coluna Finalidade",
        "favorecidos.py",
        '    "CHEQUES", "FATURA DO CARTÃO", "BOLETO", "TARIFA BANCÁRIA",\n',
        '    "TARIFA BANCÁRIA",\n',
        ["python3", "extratos_tela.py"],
    ),
    (
        "titulo novo deixa de ser juntado sozinho pela IA",
        "produtos_analise.py",
        '    if pendentes and not st.session_state.get("pa_ia_auto_tentou"):\n',
        "    if False:\n",
        ["python3", "checar_tela.py"],
    ),
    (
        "o DAS ('DA') volta a ficar sem chave e a voltar para a fila",
        "favorecidos.py",
        "    if limpo:\n        return limpo\n",
        "    return limpo\n",
        ["python3", "favorecidos.py"],
    ),
    (
        "PIX ENVIADO sem destinatario volta a virar cadastro de nome",
        "extratos_tela.py",
        '        if fin and not item.get("sem_destinatario"):\n',
        "        if fin:\n",
        ["python3", "extratos_tela.py"],
    ),
    (
        "o quadro aberto do Resumo Mensal volta a misturar os provisionados",
        "resumo_mensal.py",
        '                    if i["quadro"] == quadro], ""\n',
        '                    ], ""\n',
        ["python3", "resumo_mensal.py"],
    ),
    (
        "a Analise de Gargalos volta a mostrar zero retrabalho sem dizer quantos processos houve",
        "gargalos_tela.py",
        "    _volume(r)\n",
        "",
        ["python3", "checar_tela.py"],
    ),
    (
        "o quadro do marketplace volta a ser so plataformas, sem o top 5 do lado",
        "visao_faturamento.py",
        "f'<div>{_top_produtos(top_do_ano(ano, hoje))}</div></div>'",
        "f'</div>'",
        ["python3", "checar_tela.py"],
    ),
    (
        "o top 5 ordena pelo faturamento e nao pela quantidade vendida",
        "produtos_analise.py",
        'key=lambda kv: (-kv[1]["v"], kv[0]))[:n]',
        'key=lambda kv: (-kv[1]["fat"], kv[0]))[:n]',
        ["python3", "produtos_analise.py"],
    ),
    (
        "o MES A MES volta a alinhar os numeros a direita",
        "visao_faturamento.py",
        "td = lambda v, c=TEXTO, b=False: (f'<td style=\"text-align:center;",
        "td = lambda v, c=TEXTO, b=False: (f'<td style=\"text-align:right;",
        ["python3", "checar_tela.py"],
    ),
    (
        'a linha do tempo individual volta a nao desenhar a ociosidade (27/10)',
        "analise_metas.py",
        [('        for b in ocio_dia.get(chave, []):\n', '        for b in []:\n')],
        None,
        ["python3", "analise_metas.py"],
    ),
    (
        'os trechos ociosos voltam a nao chegar ao grafico (27/10)',
        "analise_metas.py",
        [('                _bur_mb[u].extend(_res[u].get("buracos") or [])\n', '')],
        None,
        ["python3", "analise_metas.py"],
    ),
    (
        'o teto de 60 trechos volta a esconder ociosidade (27/10)',
        "relogio_ponto.py",
        [('"buracos": sorted(buracos, key=lambda b: -b["minutos"]),',
          '"buracos": sorted(buracos, key=lambda b: -b["minutos"])[:60],')],
        None,
        ["python3", "analise_metas.py"],
    ),
    (
        'as promocoes voltam a ler so a primeira pagina de anuncios (28/10)',
        "promocoes_ml.py",
        [('        depois = pag.get("searchAfter") or pag.get("search_after")\n', '        depois = None\n')],
        None,
        ["python3", "promocoes_ml.py"],
    ),
    (
        'o mesmo produto volta a se separar por caixa e espaco no titulo (28/10)',
        "promocoes_ml.py",
        [('            chave = normalizar(titulo)\n', '            chave = titulo\n')],
        None,
        ["python3", "promocoes_ml.py"],
    ),
    (
        'o desconto fora da faixa do ML volta a ser enviado (28/10)',
        "promocoes_ml.py",
        [('        if mn and preco < mn:\n', '        if False:\n')],
        None,
        ["python3", "promocoes_ml.py"],
    ),
    (
        'a escrita no ML volta a sair sem confirmacao (28/10)',
        "promocoes_ml.py",
        [('    if c1.button("✅ Confirmar", key=f"pml_s_{chave}", type="primary"):\n',
          '    if True:\n        _executar(pedidos)\n    if c1.button("✅ Confirmar", key=f"pml_s_{chave}", type="primary"):\n')],
        None,
        ["python3", "promocoes_ml.py"],
    ),
    (
        'o bolso do vendedor volta a ignorar o reembolso da tarifa (28/10)',
        "promocoes_auto.py",
        [('              if com_boost and oferta.get("boosted_offer") else 0.0)\n',
          '              if False else 0.0)\n')],
        None,
        ["python3", "promocoes_auto.py"],
    ),
    (
        'a rodada simulada volta a gravar no ML (28/10)',
        "promocoes_auto.py",
        [('    real = (est.get("modo") == "ligado") and not simular\n',
          '    real = (est.get("modo") == "ligado")\n')],
        None,
        ["python3", "promocoes_auto.py"],
    ),
    (
        'quem saiu de promocao volta a sumir sem ser sinalizado (28/10)',
        "promocoes_auto.py",
        [('            v["situacao"], v["saiu_em"] = "saiu", hoje_txt\n', '            pass\n')],
        None,
        ["python3", "promocoes_auto.py"],
    ),
    (
        'o reembolso da tarifa volta a se perder na leitura (28/10)',
        "promocoes_ml.py",
        [('                                          "boosted_offer", "discount_meli_boost_amount",\n',
          '                                          "discount_meli_boost_amount_x",\n')],
        None,
        ["python3", "promocoes_ml.py"],
    ),
    (
        'a escuta do clique volta a morrer quando a tela troca (28/10)',
        "clique.py",
        [('try { P.eval(CODIGO); } catch (err) {', 'try { P.__semEscuta = 1; } catch (err) {')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a falta volta a descontar mesmo com banco de horas para cobrir (30/10)',
        "folha_mes.py",
        [('    final = anterior + saldo\n', '    final = saldo\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'o domingo volta a descontar sem a marca do dono (30/10)',
        "folha_mes.py",
        [('    semanas = semanas_com_falta([x for x in domingo_nas or () if str(x)[:10] in _faltas])\n',
          '    semanas = semanas_com_falta(faltas_dia_inteiro)\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'a marca do domingo na planilha volta a ser ignorada (30/10)',
        "folha_mes.py",
        [('    fora = {d for d in _f if d in _m}\n', '    fora = set()\n')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a caixa do domingo some da aba do dono (30/10)',
        "folha_tela.py",
        [('    _marcar_domingos(por, nomes, ano, mes, usuario_logado)\n', '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o salario volta a ser apurado no mes do calendario, e nao do dia 30 ao 29 (30/10)',
        "folha_mes.py",
        [('    return _fim_do_periodo(a, m) + timedelta(days=1), _fim_do_periodo(ano, mes)\n',
          '    import calendar\n    return date(ano, mes, 1), date(ano, mes, calendar.monthrange(ano, mes)[1])\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'o aviso volta a cobrar pendencia de periodo ja fechado (30/10)',
        "meu_desempenho.py",
        [('    return [p for p in pendencias or [] if str(p.get("data", ""))[:10] >= ini]\n',
          '    return list(pendencias or [])\n')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'a leitura da RHiD por periodo deixa de trazer os dias (30/10)',
        "relogio_ponto.py",
        [('            if _d_reg:\n                _sem = reg["faltou"] or not reg["batidas"]\n',
          '            if False:\n                _sem = reg["faltou"] or not reg["batidas"]\n')],
        None,
        ["python3", "relogio_ponto.py"],
    ),
    (
        'o holerite perde a linha do domingo marcado (30/10)',
        "holerite.py",
        [('    if f.get("desconto_domingo"):\n        por_dom', '    if False:\n        por_dom')],
        None,
        ["python3", "holerite.py"],
    ),
    (
        'o holerite volta a aceitar duas assinaturas do mesmo periodo (30/10)',
        "holerite.py",
        [('    if username in assinaturas_de(a.get_all_records(), ano, mes):\n        return False\n', '')],
        None,
        ["python3", "holerite.py"],
    ),
    (
        'o holerite some do painel do colaborador (30/10)',
        "meu_desempenho.py",
        [('    _meu_holerite(u, agora, res)\n', '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o balanco headcount perde o desconto do ponto (30/10)',
        "headcount.py",
        [('    pagar, erro_p = a_pagar_por_funcionario(sal, ano, mes)\n',
          '    pagar, erro_p = {}, ""\n')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o titulo da tabela volta a ficar a esquerda do valor, no navegador (30/10)',
        "app.py",
        [('padding: 4px 6px !important; text-align: left; }',
          'padding: 4px 6px !important; text-align: left !important; }')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a regra geral do th volta a forcar a esquerda (30/10)',
        "app.py",
        [('padding: 4px 6px !important; text-align: left; }',
          'padding: 4px 6px !important; text-align: left !important; }')],
        None,
        ["python3", "checar_alcance.py"],
    ),
    (
        'o token do ML vaza para a tela do diagnostico de ADS (05/11)',
        "ads_diagnostico.py",
        [('                     vence_txt(r.get("expira_em"))))',
          '                     vence_txt(r.get("expira_em")) + str(r.get("access_token") or "")))')],
        None,
        ["python3", "ads_diagnostico.py"],
    ),
    (
        'o vencimento do token do ML volta a sair como numero cru (06/11)',
        "ads_diagnostico.py",
        [('                     vence_txt(r.get("expira_em"))))',
          '                     str(r.get("expira_em") or "")))')],
        None,
        ["python3", "ads_diagnostico.py"],
    ),
    (
        'a busca de campanhas do ML perde o Api-Version 2 (06/11)',
        "ml_ads.py",
        [('                         None, {"Api-Version": "2"})', '                         None, {})')],
        None,
        ["python3", "ml_ads.py"],
    ),
    (
        'resposta do ML sem custo vira zero em silencio (06/11)',
        "ml_ads.py",
        [('    if not isinstance(res, list):\n        return (None, True)',
          '    if not isinstance(res, list):\n        return (0.0, True)')],
        None,
        ["python3", "ml_ads.py"],
    ),
    (
        'caminho novo recusado e a busca desiste, sem tentar o antigo (06/11)',
        "ml_ads.py",
        [('    "/advertising/advertisers/{adv}/product_ads/campaigns/search",\n)', ')')],
        None,
        ["python3", "ml_ads.py"],
    ),
    (
        'requisitar ignora o Api-Version da publicidade (06/11)',
        "ml_api.py",
        [('                                 headers={**(cabecalhos or {}),',
          '                                 headers={**{},')],
        None,
        ["python3", "ml_api.py"],
    ),
    (
        'cabecalho de fora sobrescreve o Authorization do ML (06/11)',
        "ml_api.py",
        [('                                 headers={**(cabecalhos or {}),\n                                          "Authorization": f"Bearer {tok}"})',
          '                                 headers={"Authorization": f"Bearer {tok}",\n                                          **(cabecalhos or {})})')],
        None,
        ["python3", "ml_api.py"],
    ),
    (
        'o mes em que uma conta falhou deixa de aparecer como parcial (06/11)',
        "ml_ads.py",
        [('            faltou |= {m for m in meses if m not in d.get("por_mes", {})}',
          '            pass')],
        None,
        ["python3", "ml_ads.py"],
    ),
    (
        'a saida PREVISTA de hoje volta a contar como batida na ociosidade (06/11)',
        "rhid_api.py",
        [('        marcacoes = sem_batida_no_futuro(_extrair_data(reg), _extrair_marcacoes(reg))',
          '        marcacoes = _extrair_marcacoes(reg)')],
        None,
        ["python3", "rhid_api.py"],
    ),
    (
        'a tela de ponto volta a ver a saida futura de hoje (06/11)',
        "rhid_api.py",
        [('    return sem_batida_no_futuro(_extrair_data(reg), _extrair_marcacoes(reg))',
          '    return _extrair_marcacoes(reg)')],
        None,
        ["python3", "rhid_api.py"],
    ),
    (
        'o filtro de batida futura deixa passar o horario de depois de agora (06/11)',
        "rhid_api.py",
        [('    return tuple(m if (not m or m <= teto) else None for m in marcacoes)',
          '    return tuple(marcacoes)')],
        None,
        ["python3", "rhid_api.py"],
    ),
    (
        'o dia de hoje sem saida volta a ficar fora da ociosidade (06/11)',
        "relogio_ponto.py",
        [('        if agora.date() != data:\n            return []',
          '        return []')],
        None,
        ["python3", "relogio_ponto.py"],
    ),
    (
        'o dia de hoje volta a fechar no fim do contrato, e nao em agora (06/11)',
        "relogio_ponto.py",
        [('        fim = agora\n    if fim <= ini:',
          '        fim = _dt.combine(data, __import__("datetime").time(18, 0), tzinfo=_pc.FUSO)\n    if fim <= ini:')],
        None,
        ["python3", "relogio_ponto.py"],
    ),
    (
        'almoco em aberto hoje vira ociosidade (06/11)',
        "relogio_ponto.py",
        [('        if sa and not va:\n            return [(ini, min(sa, agora))] if min(sa, agora) > ini else []\n',
          '')],
        None,
        ["python3", "relogio_ponto.py"],
    ),
    (
        'explorar_endpoints perde o status de cada caminho (06/11)',
        "rhid_api.py",
        [('            item["status"] = resp.status_code', '            item["status"] = None')],
        None,
        ["python3", "rhid_api.py"],
    ),
    (
        'o diagnostico de ADS some da tela ADS-Cross (05/11)',
        "fatura_ml_tela.py",
        [('    _adsd.mostrar(_pc_a.agora_br().year)\n', '')],
        None,
        ["python3", "ads_diagnostico.py"],
    ),
    (
        'impostos voltam a contar como compromisso previsto (05/11)',
        "visao_financeira.py",
        [('COMPROMISSOS = ("CUSTO FIXO", "ASSINATURAS", "FOLHA", "NÃO OPERACIONAL",\n                "CHEQUES")',
          'COMPROMISSOS = ("CUSTO FIXO", "ASSINATURAS", "FOLHA", "NÃO OPERACIONAL",\n                "CHEQUES", "IMPOSTOS")')],
        None,
        ["python3", "visao_financeira.py"],
    ),
    (
        'extrato sem venda entrando volta a dividir por zero no painel (05/11)',
        "visao_financeira.py",
        [('    sem_ext = entrou is None or entrou <= 0\n', '    sem_ext = entrou is None\n')],
        None,
        ["python3", "visao_financeira.py"],
    ),
    (
        'o painel do mes some da Visao Geral (05/11)',
        "visao_geral.py",
        [('    _vfin.mostrar(int(ano), m, mes_txt, valores, fontes, lpv)\n', '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a regua do desvio volta a ser o real do extrato, e o Claude Code some (07/11)',
        "desvio_item.py",
        [('                ests.append(float(e or 0.0))\n',
          '                ests.append(float(sum(-_num(x.get("valor")) for x in achadas) or e or 0.0))\n')],
        None,
        ["python3", "desvio_item.py"],
    ),
    (
        'so a primeira cobranca do item conta, e o uso extra some (07/11)',
        "desvio_item.py",
        [('                cobs.append([-_num(x.get("valor")) for x in achadas])\n',
          '                cobs.append([-_num(x.get("valor")) for x in achadas[:1]])\n')],
        None,
        ["python3", "desvio_item.py"],
    ),
    (
        'cobranca de custo fixo sem item some em silencio (07/11)',
        "desvio_item.py",
        [('        if id(x) in casados or _num(x.get("valor")) >= 0:\n',
          '        if True or id(x) in casados or _num(x.get("valor")) >= 0:\n')],
        None,
        ["python3", "desvio_item.py"],
    ),
    (
        'estorno volta a contar como cobranca do item (07/11)',
        "custo_real.py",
        [('            if _num(l.get("valor")) < 0:\n                fora.append(l)\n',
          '            if _num(l.get("valor")) != 0:\n                fora.append(l)\n')],
        None,
        ["python3", "desvio_item.py"],
    ),
    (
        'no mes corrente o que ainda vai ser cobrado vira "nao apareceu" (07/11)',
        "desvio_item.py",
        [('        sit = "aguardando" if atual else "falta"\n', '        sit = "falta"\n')],
        None,
        ["python3", "desvio_item.py"],
    ),
    (
        'a fila ignora o item escolhido e nao aprende o nome (07/11)',
        "extratos_tela.py",
        [('        if "item" not in l:\n', '        if True:\n')],
        None,
        ["python3", "extratos_tela.py"],
    ),
    (
        'linha sem destinatario ensina o cadastro, e PIX ENVIADO casa com tudo (07/11)',
        "extratos_tela.py",
        [('        if nome and not item.get("sem_destinatario"):\n', '        if nome:\n')],
        None,
        ["python3", "extratos_tela.py"],
    ),
    (
        'escolher o item na fila deixa de gravar a finalidade (07/11)',
        "extratos_tela.py",
        [('    if not fin and item_da_linha(l):\n        fin = "CUSTO FIXO"\n', '')],
        None,
        ["python3", "extratos_tela.py"],
    ),
    (
        'a marca "descontar nas metas" e ignorada e o salario sai descontado (09/11)',
        "folha_mes.py",
        [('    if no_bonus:\n        f["desconto_no_salario"] = 0.0\n',
          '    if False:\n        f["desconto_no_salario"] = 0.0\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'desconto maior que as metas deixa as metas negativas (09/11)',
        "folha_mes.py",
        [('        das_metas = round(min(f["desconto_total"], float(metas_valor or 0)), 2)\n',
          '        das_metas = round(f["desconto_total"], 2)\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'o desconto manual nao sai do salario (09/11)',
        "folha_mes.py",
        [('        f["salario_pagar"] = round(f["salario"] - (ponto if f["fechado"] else 0.0) - manual, 2)\n',
          '        f["salario_pagar"] = round(f["salario"] - (ponto if f["fechado"] else 0.0), 2)\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'os ajustes do dono deixam de chegar a apuracao (09/11)',
        "folha_mes.py",
        [('        extra = aplicar_ajustes(f, valor, (ajustes or {}).get(u))\n',
          '        extra = aplicar_ajustes(f, valor, None)\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'o total do mes soma as metas cheias, sem o desconto (09/11)',
        "folha_mes.py",
        [('                   "total": round(f["salario_pagar"] + extra["metas_pagar"], 2)}',
          '                   "total": round(f["salario_pagar"] + valor, 2)}')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'a aba do dono paga as metas cheias, sem o desconto (09/11)',
        "folha_tela.py",
        [('        total += d.get("metas_pagar", d["metas_valor"])\n',
          '        total += d["metas_valor"]\n')],
        None,
        ["python3", "folha_tela.py"],
    ),
    (
        'o Balanco tira de novo o desconto mandado para as metas (09/11)',
        "headcount.py",
        [('{"desconto": f.get("desconto_no_salario", f["desconto"]),',
          '{"desconto": f["desconto"],')],
        None,
        ["python3", "headcount.py"],
    ),
    (
        'a observacao do dono vai crua ao HTML do holerite (09/11)',
        "holerite.py",
        [('            + _html.escape(o).replace("\\n", "<br>") + \'</div>\')',
          '            + o.replace("\\n", "<br>") + \'</div>\')')],
        None,
        ["python3", "holerite.py"],
    ),
    (
        'o colaborador ve as metas cheias, sem o desconto (09/11)',
        "meu_desempenho.py",
        [('        _mp = d.get("metas_pagar", d["metas_valor"])\n        st.markdown(f"### {_brl_md(_mp)}',
          '        _mp = d["metas_valor"]\n        st.markdown(f"### {_brl_md(_mp)}')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'os descontos manuais somem da aba do dono (09/11)',
        "folha_tela.py",
        [('    _ajustes_manuais(por, nomes, ano, mes, usuario_logado)\n', '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a DRE perde o CUSTO FLEX do frete (09/11)',
        "dre.py",
        [('        tot["fr"] += _bv._num(g("fr")) + _bv._num(g("cflex"))\n',
          '        tot["fr"] += _bv._num(g("fr"))\n')],
        None,
        ["python3", "dre.py"],
    ),
    (
        'a DRE divide por receita liquida zero (09/11)',
        "dre.py",
        [('    if not receita_liquida:\n        return None\n', '')],
        None,
        ["python3", "dre.py"],
    ),
    (
        'a diferenca para a MARGEM C. da planilha some calada (09/11)',
        "dre.py",
        [('        if abs(e.get("dif_mc") or 0) > TOLERANCIA_MC:\n', '        if False:\n')],
        None,
        ["python3", "dre.py"],
    ),
    (
        'fonte de custo fixo que quebra vira zero calado na DRE (09/11)',
        "dre.py",
        [('                erros.append(f"{k} {mes:02d}/{ano}: {type(e).__name__}")\n',
          '                pass\n')],
        None,
        ["python3", "dre.py"],
    ),
    (
        'venda sem CUSTO TOTAL deixa de ser avisada na DRE (09/11)',
        "dre.py",
        [('        sem_custo += fat > 0 and not _bv._num(g("ct"))\n', '        sem_custo += 0\n')],
        None,
        ["python3", "dre.py"],
    ),
    (
        'a aba DRE some da Visao Geral (09/11)',
        "visao_geral.py",
        [('        _dre.pagina(int(ano), hoje)\n', '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o valor some do cartao do lembrete (09/11b)',
        "lembretes.py",
        [("""            f'<span style="color:#E8EAED;font-weight:700;">{valor_txt(x)}</span></div>'""",
          """            f'</div>'""")],
        None,
        ["python3", "lembretes.py"],
    ),
    (
        'o bonus do lembrete pega as metas do mes errado (09/11b)',
        "lembretes.py",
        [('            x["valor"] = _vez(("bonus", pa, pm), lambda: (f.get("bonus") or _bonus)(pa, pm))\n',
          '            x["valor"] = _vez(("bonus", a, m), lambda: (f.get("bonus") or _bonus)(a, m))\n')],
        None,
        ["python3", "lembretes.py"],
    ),
    (
        'a busca do ML volta a pedir mes fora da janela de 90 dias (09/11b)',
        "ml_ads.py",
        [('        elif d0 < lim:\n', '        elif False:\n')],
        None,
        ["python3", "ml_ads.py"],
    ),
    (
        'mes cortado pela janela do ML e guardado como se fosse inteiro (09/11b)',
        "ml_ads.py",
        [('            if m >= int(mes_atual) or m in (d.get("cortados") or ()):\n',
          '            if m >= int(mes_atual):\n')],
        None,
        ["python3", "ml_ads.py"],
    ),
    (
        'o guardado do ML suja o resultado que esta no cache (09/11b)',
        "ml_ads.py",
        [('    fora = copy.deepcopy(lidas or {})\n', '    fora = lidas or {}\n')],
        None,
        ["python3", "ml_ads.py"],
    ),
    (
        'a meta de gastos digitada volta ao balanco da Home (09/11c)',
        "home_gestao.py",
        [('    meta = eq = eq2 = 0.0\n', '')],
        None,
        ["python3", "home_gestao.py"],
    ),
    (
        'os blocos dos indicadores voltam a centrar e desalinham (09/11c)',
        "home_gestao.py",
        [("flex-direction:column;justify-content:flex-start;gap:4px;{b}",
          "flex-direction:column;justify-content:center;gap:4px;{b}")],
        None,
        ["python3", "home_gestao.py"],
    ),
    (
        'a finalidade escrita a mao e ignorada na fila (09/11d)',
        "extratos_tela.py",
        [('    if isinstance(nova, str) and " ".join(nova.split()):\n',
          '    if False:\n')],
        None,
        ["python3", "extratos_tela.py"],
    ),
    (
        'entrada com SHEIN no nome volta a ser perguntada (09/11d)',
        "favorecidos.py",
        [('            if f" {alvo} " in palavras:\n', '            if False:\n')],
        None,
        ["python3", "favorecidos.py"],
    ),
    (
        'a regra do nome some dos totais do que ja esta gravado (09/11d)',
        "lancamentos.py",
        [('            regra = _fv.por_regra(nome, sentido)\n', '            regra = None\n')],
        None,
        ["python3", "lancamentos.py"],
    ),
    (
        'o holerite volta a abrir na primeira pessoa depois de salvar o ajuste (09/11e)',
        "folha_tela.py",
        [('        st.session_state[f"folha_holerite_{ano}_{mes}"] = u\n', '')],
        None,
        ["python3", "folha_tela.py"],
    ),
    (
        'tudo o que saiu some da Visao Geral (10/11)',
        "visao_geral.py",
        [('    _sm.mostrar(itens, int(ano), m, mes_txt)\n', '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a lista da finalidade volta a mostrar so alguns lancamentos (10/11)',
        "saidas_mes.py",
        [("f'</span><span style=\"text-align:right\">{_r(l[\"valor\"])}</span></div>' for l in ls)",
          "f'</span><span style=\"text-align:right\">{_r(l[\"valor\"])}</span></div>' for l in ls[:2])")],
        None,
        ["python3", "saidas_mes.py"],
    ),
    (
        'a data do lancamento some da Visao Geral (10/11)',
        "visao_geral.py",
        [('                         "data": str(i.get("data") or "")[:10],\n', '')],
        None,
        ["python3", "saidas_mes.py"],
    ),
    (
        'a DRE volta a parecer completa com a BASE atrasada (10/11)',
        "dre.py",
        [('        if bl and float(b or 0) < float(bl) * (1 - TOLERANCIA_BLING):\n', '        if False:\n')],
        None,
        ["python3", "dre.py"],
    ),
    (
        'o desconto do ponto do gestor e ignorado (10/11)',
        "folha_mes.py",
        [('    ponto = (round(abs(float(a["ponto"])), 2) if a.get("ponto") is not None else calculado)\n',
          '    ponto = calculado\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'regravar o mes apaga o saldo que veio do mes anterior (10/11)',
        "folha_mes.py",
        [('                    and str(l.get("tipo") or "").strip() != "saldo")]\n',
          '                    )]\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'o saldo que nao coube nas metas deixa de ir para o mes seguinte (10/11)',
        "folha_tela.py",
        [('            _fm.gravar_saldo(ano, mes, u, saldo, usuario_logado)\n', '')],
        None,
        ["python3", "folha_tela.py"],
    ),
    (
        'a faixa do liquido volta a sumir no holerite (10/11)',
        "holerite.py",
        [("background:#1f4a36;'", "background:var(--ms-texto);'")],
        None,
        ["python3", "holerite.py"],
    ),
    (
        'o desvio item a item some da Visao Geral (07/11)',
        "visao_geral.py",
        [('    _desv.mostrar(int(ano), m, mes_txt, valores, usuario_logado)\n', '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'as marcas da fila voltam a atravessar o redesenho e cair em outro nome (03/11)',
        "extratos_tela.py",
        [('    st.session_state.pop("ext_fila_ed", None)\n', '')],
        None,
        ["python3", "extratos_tela.py"],
    ),
    (
        'a tela de faturas volta a nao mostrar o aviso do Salvar (03/11)',
        "extratos_tela.py",
        [('            fila_total += _fatura(arq, _tipo, usuario_logado) or []\n'
          '        fila_total = juntar_filas(fila_total)\n        _avisos_da_fila()\n',
          '            fila_total += _fatura(arq, _tipo, usuario_logado) or []\n'
          '        fila_total = juntar_filas(fila_total)\n')],
        None,
        ["python3", "extratos_tela.py"],
    ),
    (
        'salvar a fila volta a deixar os nomes na tabela (03/11)',
        "extratos_tela.py",
        [('    st.session_state.pop("ext_fila_ed", None)\n    st.rerun()\n', '')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a coluna do Trello volta a recarregar a pagina a cada setinha (30/10)',
        "analise_metas.py",
        [('_form_col = st.form(key=f"col_f_{nome}", border=False)', '_form_col = st.container()'),
         ('if _form_col.form_submit_button("Salvar", use_container_width=True):',
          'if st.button("Salvar", key=f"col_s_{nome}", use_container_width=True):')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a cor do desconto do holerite volta para o td e some (30/10)',
        "holerite.py",
        [("(f'<span style=\"{st}\">{c}</span>' if st else str(c))", "str(c)")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'o desconto volta a arredondar em ponto flutuante e perde o centavo (30/10)',
        "folha_mes.py",
        [('    desc_h = reais(negativo, salario, horas_do_mes_min)\n',
          '    desc_h = round(negativo / 60 * valor_hora, 2)\n')],
        None,
        ["python3", "holerite.py"],
    ),
    (
        'o valor da hora volta ao 200 fixo, e nao as horas do mes (30/10)',
        "folha_mes.py",
        [('            "horas_do_mes_min": _dias_uteis(ini, fim) * jornada,\n',
          '            "horas_do_mes_min": 200 * 60,\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'o mes aberto volta a dividir pelas horas ate ontem (30/10)',
        "folha_mes.py",
        [('                   faltas, fechado, marcados, horas_do_mes_min=pp["horas_do_mes_min"])\n',
          '                   faltas, fechado, marcados, horas_do_mes_min=pp["devidas_min"])\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'o aviso do ajuste de ponto some do topo do painel (30/10)',
        "meu_desempenho.py",
        [('    _alerta_de_ponto(_pend_ab, agora)\n', '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o aviso do ponto deixa de ficar critico na vespera do prazo (30/10)',
        "meu_desempenho.py",
        [('    if faltam == 1:\n', '    if faltam == -99:\n')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'o colaborador volta a ficar sem o mes em dinheiro (30/10)',
        "meu_desempenho.py",
        [('    _meu_mes_em_dinheiro(res)\n', '')],
        None,
        ["python3", "checar_tela.py"],
    ),
    # ── A TELA DESEMPENHO, COM AS QUATRO SUB-ABAS (dono, 10/12) ─────────────
    (
        'o dia de assinar volta a ser o 29 cru, caindo em domingo (10/12)',
        "meu_desempenho.py",
        [('    while not _pc.eh_dia_util(d):\n        d -= timedelta(days=1)\n'
          '    return d\n\n\ndef vespera_de_assinar',
          '    return d\n\n\ndef vespera_de_assinar')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'a vespera do holerite volta a ser limite-1, podendo cair no sabado (10/12)',
        "meu_desempenho.py",
        [('    d = dia_de_assinar(ano, mes) - timedelta(days=1)\n'
          '    while not _pc.eh_dia_util(d):\n        d -= timedelta(days=1)\n    return d',
          '    d = dia_de_assinar(ano, mes) - timedelta(days=1)\n    return d')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'o alerta do holerite volta a cobrar quem ja assinou (10/12)',
        "meu_desempenho.py",
        [('    if ja_assinou:\n        return None\n',
          '    if False:\n        return None\n')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'a meta MAXX some do painel individual do colaborador (10/12)',
        "meu_desempenho.py",
        [('    _quadro_de_meta(\n        "\u2b50 " + _expl.NOME_IND_MAXX.upper()',
          '    (lambda *a, **k: None)(\n        "\u2b50 " + _expl.NOME_IND_MAXX.upper()')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'a meta MAXX some do painel coletivo do colaborador (10/12)',
        "meu_desempenho.py",
        [('    _quadro_de_meta(\n        "\u2b50 " + _expl.NOME_COL_MAXX.upper()',
          '    (lambda *a, **k: None)(\n        "\u2b50 " + _expl.NOME_COL_MAXX.upper()')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'o exemplo volta a inventar os criterios a mao, e nao a apurar (10/12)',
        "meu_desempenho.py",
        # A MÉDIA DO EXEMPLO passou a sair de `_media_execucao_por_membro` em
        # 11/12 — antes era um número escrito à mão, e o rótulo da apuração
        # contradizia a frase da tela na mesma linha.
        [('    bonus = _am_ex.apuracao_bonus(dados, [u], pont=_pont_ex, ocio=_ocio_ex,\n'
          '                                  tem_ponto=True,\n'
          '                                  medias_exec=_am_ex._media_execucao_por_membro(dados))',
          "    bonus = {u: {'col': True, 'maxx': False, 'ind': False, 'ind_maxx': False,\n"
          "                 'pct_time': 12.0, 'pct_seu': 0.0,\n"
          "                 'crit_n': [('pontualidade', True)], 'crit_x': [],\n"
          "                 'el': {'entra_col': True, 'motivos_col': [], 'entra_maxx': False},\n"
          "                 'sit_pen': {'bateu_col': True}}}")],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'o critério que não dá para medir volta a parecer reprovado (10/12)',
        "meu_desempenho.py",
        [('    else:\n        marca, cor, cls = "\u26aa", "#8a8a8a", "off"\n',
          '    else:\n        marca, cor, cls = "\u274c", "#E34948", "bad"\n')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'o cartão do indicador perde a linha PARA BATER (10/12)',
        "meu_desempenho.py",
        [("    if acao:\n        corpo += ('<div style=\"margin-top:6px;",
          "    if False:\n        corpo += ('<div style=\"margin-top:6px;")],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        'a seta sem registro volta a abrir expander vazio (10/12)',
        "meu_desempenho.py",
        # A LINHA GANHOU UM RAMO ACIMA (11/12): quando o cartão recebe a lista
        # de ocorrências, a seta abre o registro de verdade. A âncora
        # acompanha — entrada com âncora velha não reprova, ela para de medir.
        [('    elif seta and not seta_vazia:\n', '    elif seta:\n')],
        None,
        ["python3", "meu_desempenho.py"],
    ),
    (
        "o duplo da tela deixa de cobrir a explicacao oficial das metas (17/12)",
        "checar_tela.py",
        "        _expl_md.st = f\n",
        "",
        ["python3", "checar_tela.py"],
    ),
    (
        "a Analise de Metas volta a escrever a URL so na troca de sub-aba (15/12)",
        "analise_metas.py",
        '    if str(st.query_params.get("aba_am", "")) != _aba_sel:\n'
        '        st.query_params["aba_am"] = _aba_sel\n',
        "    if False:\n"
        '        st.query_params["aba_am"] = _aba_sel\n',
        ["python3", "checar_alcance.py"],
    ),
    (
        "a sub-aba do colaborador volta a ser lida da URL sem nunca escrever (15/12)",
        "meu_desempenho.py",
        "    if str(st.query_params.get(CHAVE_ABA, \"\")) != _escolhida:\n"
        "        st.query_params[CHAVE_ABA] = _escolhida\n",
        "\n",
        ["python3", "checar_alcance.py"],
    ),
    (
        "o recorte sai so do TIME, e o individual dele continua somando (17/12)",
        "placar_core.py",
        '                    if not _fora_fm:\n'
        '                        (d.setdefault(_destino_mb + "_media", {})\n'
        '                          .setdefault(u, {}).setdefault(nl, []).append(v))\n',
        '                    (d.setdefault(_destino_mb + "_media", {})\n'
        '                      .setdefault(u, {}).setdefault(nl, []).append(v))\n',
        ["python3", "placar_core.py"],
    ),
    (
        "o recorte nao atravessa _analisar_meses e some na fronteira (17/12)",
        "analise_metas.py",
        '            "tempo_membro_lista_media": d.get("tempo_membro_lista_media", {}),\n',
        "",
        ["python3", "analise_metas.py"],
    ),
    (
        "o cartao da DEMANDAS BLING volta para a media do time (17/12)",
        "placar_core.py",
        "                if fora_da_media(nl, _users(card, membros_map)):\n",
        "                if False:\n",
        ["python3", "placar_core.py"],
    ),
    (
        "o cartao fora da media some de tempo_lista, apagando trabalho (17/12)",
        "placar_core.py",
        '                d["tempo_lista"].setdefault(nl, []).append(_min_col)\n',
        "                if not fora_da_media(nl, _users(card, membros_map)):\n"
        '                    d["tempo_lista"].setdefault(nl, []).append(_min_col)\n',
        ["python3", "placar_core.py"],
    ),
    (
        "a Analise de Metas volta a ter a propria conta da media (17/12)",
        "analise_metas.py",
        "    return _pc.media_execucao(dados)\n",
        '    _t = [x for r in dados for ts in (r.get("tempo_lista") or {}).values()\n'
        "          for x in ts]\n"
        "    return (sum(_t) / len(_t)) if _t else None\n",
        ["python3", "analise_metas.py"],
    ),
    (
        'a busca da triagem volta a ler o nome como padrao: "+" nao acha (30/10)',
        "triagem.py",
        [('        trecho_l, na=False, regex=False)]', '        trecho_l, na=False)]')],
        None,
        ["python3", "triagem.py"],
    ),
    (
        'busca do pandas sem regex=False volta a passar no alcance (30/10)',
        "atividades.py",
        [('.str.lower().str.contains(termo, na=False, regex=False) |',
          '.str.lower().str.contains(termo, na=False) |')],
        None,
        ["python3", "checar_alcance.py"],
    ),
    # ── ESTOQUE (dono, 11/11) ──────────────────────────────────────────
    (
        'o bipe com o cursor na quantidade volta a ser digitado DENTRO dela (11/11)',
        "estoque_tela.py",
        [("      if (bipe) {\n        e.preventDefault(); e.stopPropagation();",
          "      if (false) {\n        e.preventDefault(); e.stopPropagation();")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'desfazer duas vezes volta a devolver o estoque em dobro (11/11)',
        "estoque.py",
        [("    if lote in lotes_desfeitos(movs):\n        return []\n", "")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a posicao com quantidade zero volta a gravar linha de entrada (11/11)',
        "estoque.py",
        [("            for p, q in itens if int(q or 0) > 0]", "            for p, q in itens]")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o Inventário volta a reler a planilha DENTRO do callback do bipe e a rajada perde bipe (31/12)',
        "estoque_tela.py",
        [("        prods, movs, _c = E.carregar()\n        p = next((x for x in prods if x[\"id\"] == atual[\"pid\"]), None)",
          "        prods, movs, _c = E.carregar_agora()\n        p = next((x for x in prods if x[\"id\"] == atual[\"pid\"]), None)")],
        None,
        ["python3", "checar_alcance.py"],
    ),
    (
        'o Inventário volta a gravar o contado SÍNCRONO no callback do bipe (31/12)',
        "estoque_tela.py",
        [("        E.enfileirar_contado(E.INVENTARIO,", "        E.gravar_contado(E.INVENTARIO,")],
        None,
        ["python3", "checar_alcance.py"],
    ),
    (
        'o Inventário volta a ir à rede no callback do bipe e a rajada A/B perde bipe (jornada, 31/12)',
        "estoque_tela.py",
        [("        prods, movs, _c = E.carregar()\n        p = next((x for x in prods if x[\"id\"] == atual[\"pid\"]), None)",
          "        prods, movs, _c = E.carregar_agora()\n        p = next((x for x in prods if x[\"id\"] == atual[\"pid\"]), None)"),
         ("        E.enfileirar_contado(E.INVENTARIO,", "        E.gravar_contado(E.INVENTARIO,")],
        None,
        ["python3", "checar_jornadas.py", "inventario_rajada"],
    ),
    (
        'o contado da fila vai para a aba dos MOVIMENTOS (31/12)',
        "estoque.py",
        [("    aba = _aba_da_entrada(lote[0])\n", "    aba = ABA_MOV\n")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a leitura do estoque volta ao st.cache_data e chega fria depois de 2 min parado (30/12)',
        "estoque.py",
        [("    @__import__(\"pre_leitura\").copia(120)\n    def _carregar_cache():\n",
          "    @_st.cache_data(ttl=120, show_spinner=False)\n    def _carregar_cache():\n")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o fechamento da contagem antiga volta a fechar com lançamento ainda na fila (31/12)',
        "estoque_tela.py",
        [("    if E.fila_situacao().get(\"bipes\"):\n        _avisar(\"Ainda há lançamento", "    if False:\n        _avisar(\"Ainda há lançamento")],
        None,
        ["python3", "estoque_tela.py"],
    ),
    (
        'o _ler do estoque volta a abrir a aba a cada leitura (30/12)',
        "estoque.py",
        [("_sh.para_ler(_aba, nome, colunas).get_all_values()", "_aba(nome, colunas).get_all_values()")],
        None,
        ["python3", "sheets.py"],
    ),
    (
        'o codigo de barras volta a ser lido como numero e perde o zero (11/11)',
        "estoque.py",
        [("    return linhas_para_dicts(_sh.para_ler(_aba, nome, colunas).get_all_values(), colunas)",
          "    return [{c: str(l.get(c, \"\")) for c in colunas} for l in _sh.para_ler(_aba, nome, colunas).get_all_records()]")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o Estoque volta a faltar na barra dos colaboradores (11/11)',
        "app.py",
        [("        # Estoque para a equipe toda (dono, 11/11) — a mesma da barra de admin.\n"
          "        \"📦 Estoque\":              lambda: _abrir('estoque_tela', 'pagina', usuario_logado),\n", "")],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'o envio ao Full volta a so tirar do fisico, sem somar no Full (11/11)',
        "estoque.py",
        [("            if destino == ENVIO_FULL:\n                fora.append(", "            if False:\n                fora.append(")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o codigo com varios modelos volta a sair sem perguntar qual (11/11)',
        "estoque.py",
        [("    if len(var) == 1:\n        return [(var[0], 1)], []", "    if var:\n        return [(var[0], 1)], []")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a saida volta a perder o bipe do codigo com varios modelos (11/11)',
        "estoque_tela.py",
        [('            ss["est_janela"] = cod           # vários modelos: a tela pergunta qual\n            return\n',
          '            pass\n')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a devolucao que volta ruim volta a tirar do estoque de novo (11/11)',
        "estoque.py",
        [('    linhas = [{**base, "id": _id("M"), "tipo": DEVOLUCAO, "local": FISICO, "qtd": str(q)}]\n    if not volta:',
          '    linhas = []\n    if not volta:')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a aba de cabecalho velho volta a receber a linha pela ordem do codigo (11/11)',
        "estoque.py",
        [("    cab = _cabecalho_gravavel(a, colunas)\n    valores = [[str(l.get(c, \"\")) for c in cab] for l in linhas]",
          "    cab = _cabecalho_gravavel(a, colunas)\n    valores = [[str(l.get(c, \"\")) for c in colunas] for l in linhas]")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a baixa desfeita volta a contar como perda do mes (11/11)',
        "estoque.py",
        [('        if m.get("tipo") not in tipos or str(m.get("lote")) in desf:',
          '        if m.get("tipo") not in tipos:')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a lista de kits volta a sumir quando o kit novo esta vazio (11/11)',
        "estoque_tela.py",
        [("    with esq:\n        _criar_kit(prods, codigos, por_id, saldo, nova, quem)\n    with dir_:\n        _kits_cadastrados(codigos, por_id, saldo, prods)",
          "    with esq:\n        if not st.session_state.get(\"est_kit\"):\n            return\n        _criar_kit(prods, codigos, por_id, saldo, nova, quem)\n    with dir_:\n        _kits_cadastrados(codigos, por_id, saldo, prods)")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'o kit volta a contar o item mais folgado, e nao o mais curto (11/11)',
        "estoque.py",
        [("    n = min(por_item.values()) if por_item else 0", "    n = max(por_item.values()) if por_item else 0")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a venda sem estoque volta a ficar fora da lista do Renan (11/11)',
        "estoque.py",
        [("        if pid in por_id and s <= 0:", "        if pid in por_id and s < -999:")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o produto zerado volta a contar como parado (11/11)',
        "estoque.py",
        [('    com_peca = [l for l in linhas if l["fisico"] > 0 or l["full"] > 0]', '    com_peca = linhas')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a contagem volta a zerar o produto que ninguem contou (11/11)',
        "estoque.py",
        [('        elif sis:\n            nao.append({"produto": p, "sistema": sis})',
          '        elif sis:\n            linhas.append({"produto": p, "sistema": sis, "contado": 0, "dif": -sis})')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o inventario volta a zerar o atacado que ninguem contou (15/12)',
        "estoque_tela.py",
        [('    ss["est_ct_qa"] = 1 if lado == E.ATACADO else int(so.get((pid, E.FISICO, E.ATACADO), 0))',
          '    ss["est_ct_qa"] = 0')],
        None,
        ["python3", "estoque_tela.py"],
    ),
    (
        'a consulta de SKU volta a decodificar o codigo em vez de procurar pelo custo (15/12)',
        "estoque.py",
        [('        if l["qtd"] == 1 and abs(l["custo"] - c) < 0.005:',
          '        if l["sku"] == codigo_do_custo(c):')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o bipe repetido na contagem volta a nao somar (11/11)',
        "estoque_tela.py",
        [('        ss["est_ct_q"] = int(ss.get("est_ct_q", 0) or 0) + 1\n', '        pass\n')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'o envio ao Full volta a sair sem dizer para qual conta (11/11)',
        "estoque.py",
        [('    if destino == ENVIO_FULL and full not in FULLS:\n        raise ValueError(f"envio ao Full sem dizer qual: {full!r}")\n', '')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o total do Full volta a olhar uma conta so (11/11)',
        "estoque.py",
        [('    return sum(q for (p, loc), q in saldo.items() if p == pid and eh_full(loc))',
          '    return saldo.get((pid, "full_ml1"), 0)')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a entrada volta a cair sempre no fisico, mesmo escolhendo o Full (11/11)',
        "estoque_tela.py",
        [('        linhas = E.linhas_de_entrada(itens, quem, _quando(), local=local, origem=origem)',
          '        linhas = E.linhas_de_entrada(itens, quem, _quando(), origem=origem)')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a camera volta a existir so na Contagem (11/11)',
        "estoque_tela.py",
        [('    if st.toggle("📷 Usar a câmera do celular", key="est_cam"):\n        import streamlit.components.v1 as _comp\n        _comp.html(_CAMERA, height=330)\n', '')],
        None,
        ["python3", "estoque_tela.py"],
    ),
    (
        'o codigo desconhecido fora da Entrada volta a nao oferecer cadastro (11/11)',
        "estoque_tela.py",
        [('    st.button("➕ Cadastrar este código", key="est_cad_desc", type="primary",\n              on_click=_ir_cadastrar, args=(cod,))', '    pass')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a saida volta a tirar do ATACADO antes do varejo (12/11)',
        "estoque.py",
        [('    fora, resto = [], int(q)\n    for o in ORIGENS:', '    fora, resto = [], int(q)\n    for o in reversed(ORIGENS):')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o desfazer volta a esquecer a origem da peca (12/11)',
        "estoque.py",
        [('             "origem": origem_de(m)}', '             "origem": ""}')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o SKU de PACOTE volta a passar como se fosse da unidade (12/11)',
        "estoque.py",
        [('    if l["qtd"] > 1:', '    if l["qtd"] > 99:')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a edicao volta a pular em silencio a coluna que a aba nao tem (12/11)',
        "estoque.py",
        [('    if novas:\n        cab2 =', '    if False:\n        cab2 =')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a unidade bipada volta a nao perguntar se era kit (12/11)',
        "estoque_tela.py",
        [('        if lote and not k:\n            _perguntar_kit(lote, itens[0][0]["id"], codigos)', '        if False:\n            pass')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'o Painel volta a nao avisar dos produtos sem SKU (12/11)',
        "estoque_tela.py",
        [('    _alerta_sem_sku(prods)\n', '')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'o dinheiro a liberar volta a ignorar a devolucao (12/11)',
        "mp_api.py",
        [("    return (max(liq - dev, 0.0), dev > 0)", "    return (max(liq, 0.0), dev > 0)")],
        None,
        ["python3", "mp_api.py"],
    ),
    (
        'o dinheiro ja liberado volta a contar como a liberar (12/11)',
        "mp_api.py",
        [("        if situacao == LIBERADO:\n            continue\n", "")],
        None,
        ["python3", "mp_api.py"],
    ),
    (
        'a busca do Mercado Pago volta a parar na primeira pagina (12/11)',
        "mp_api.py",
        [("        if not res or len(todos) >= total:", "        if True:")],
        None,
        ["python3", "mp_api.py"],
    ),
    (
        'a tela do Mercado Pago volta a calar o numero incompleto (12/11)',
        "mp_tela.py",
        [("    if v.get(\"incompleto\"):\n        return f\"⚠️ INCOMPLETO", "    if False:\n        return f\"⚠️ INCOMPLETO")],
        None,
        ["python3", "mp_tela.py"],
    ),
    (
        'a planilha dos 90 dias volta a procurar o preço cheio em full_unit_price, que o ML não manda (15/12)',
        "promocoes_historico.py",
        [('bruto, pago = _f(it.get("gross_price")), _f(it.get("unit_price"))',
          'bruto, pago = _f(it.get("full_unit_price")), _f(it.get("unit_price"))')],
        None,
        ["python3", "promocoes_historico.py"],
    ),
    (
        'o gross_price volta a ser lido como preço unitário, e 21 unidades viram 95% de desconto (15/12)',
        "promocoes_historico.py",
        [("            cheio = round(bruto / qtd_l, 2) if bruto is not None else None",
          "            cheio = bruto")],
        None,
        ["python3", "promocoes_historico.py"],
    ),
    (
        'a rotina de promoções volta a calar a conta que não leu (14/12)',
        "promocoes_auto.py",
        [('    for c, txt in leitura:\n        log(f"Promoções: {c.upper()}: {txt}")\n', '')],
        None,
        ["python3", "promocoes_auto.py"],
    ),
    (
        'a promoção encerrada volta a jogar fora o preço que o ML mandou (10/12)',
        "promocoes_historico.py",
        [('                                   "desconto_pct": _desconto(it)[2]})',
          '                                   "desconto_pct": ""})')],
        None,
        ["python3", "promocoes_historico.py"],
    ),
    (
        'o % calculado pelas vendas volta a vencer o % oficial da promoção (10/12)',
        "promocoes_historico.py",
        [('        usadas = oficiais or [f for f in ("vendas",) if f in pcts]',
          '        usadas = list(pcts)')],
        None,
        ["python3", "promocoes_historico.py"],
    ),
    (
        'venda cancelada volta a somar no R$ da promoção (10/12)',
        "promocoes_historico.py",
        [('        if cancelada(v.get("situacao")):\n            continue\n', '')],
        None,
        ["python3", "promocoes_historico.py"],
    ),
    (
        'a assinatura da Shopee volta a esquecer o token e a loja (12/11)',
        "shopee_api.py",
        [('    base = f"{partner_id}{caminho}{ts}{access_token}{shop_id}"', '    base = f"{partner_id}{caminho}{ts}"')],
        None,
        ["python3", "shopee_api.py"],
    ),
    (
        'a volta do Mercado Livre volta a ser tomada como da Shopee (12/11)',
        "shopee_api.py",
        [('        return bool(str(params.get("code", "")).strip()\n                    and str(params.get("shop_id", "")).strip())',
          '        return bool(str(params.get("code", "")).strip())')],
        None,
        ["python3", "shopee_api.py"],
    ),
    (
        'a lista de pedidos da Shopee volta a ignorar o cursor (12/11)',
        "shopee_api.py",
        [('            if not r.get("more"):\n                break\n        else:', '            break\n        else:')],
        None,
        ["python3", "shopee_api.py"],
    ),
    (
        'o erro da Shopee com HTTP 200 volta a passar como sucesso (12/11)',
        "shopee_api.py",
        [("    erro = erro_da_resposta(dado)\n    if erro:\n        return (None, erro)\n", "")],
        None,
        ["python3", "shopee_api.py"],
    ),
    (
        'a ponte Shopee x SKU volta a contar pedido cancelado (12/11)',
        "shopee_api.py",
        [('        if str(it.get("status", "")).upper() in ("CANCELLED", "IN_CANCEL", "UNPAID"):\n            continue\n', "")],
        None,
        ["python3", "shopee_api.py"],
    ),
    (
        'a tela da Shopee volta a calar o cupom que falhou (12/11)',
        "shopee_tela.py",
        [('        if r.get("erro"):\n            saida.append(f"**{nome}** · {tipo}: {r[\'erro\']}")',
          '        if False:\n            pass')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'a saida manual pelo nome volta a nao existir (12/11)',
        "estoque_tela.py",
        # O trecho certo é a chamada EMBAIXO de tudo, na vista do bipe (o layout
        # de 12/11 a tirou da coluna da esquerda).
        [('"janela para escolher. Código de kit ou de quantidade tira todos os itens dele.")\n'
          '    _saida_manual(prods, saldo, quem)\n',
          '"janela para escolher. Código de kit ou de quantidade tira todos os itens dele.")\n')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'o lucro liquido do mes em andamento volta a descontar o mes inteiro (12/11)',
        "visao_financeira.py",
        [("    if compromissos is not None:\n        liq = round(r_mes.get(\"mc\", 0.0) - float(compromissos[\"total\"]), 2)\n    else:\n",
          "    if True:\n")],
        None,
        ["python3", "visao_financeira.py"],
    ),
    (
        'o compromisso volta a contar antes do dia de debito (12/11)',
        "lpv_mensal.py",
        [("        elif d <= corte:\n", "        elif True:\n")],
        None,
        ["python3", "lpv_mensal.py"],
    ),
    (
        'a barra do estoque volta a so aceitar codigo de barras (12/11)',
        "estoque_tela.py",
        [("    if prods is not None and not eh_codigo_cadastrado(prods, codigos, cod) and procurar(bruto):",
          "    if False:")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a lista de Produtos sem EAN volta a mostrar os de EAN de fabrica (12/11)',
        "estoque_tela.py",
        [("        if not ean or (not todos and not eh_codigo_do_studio(ean)):", "        if not ean:")],
        None,
        ["python3", "estoque_tela.py"],
    ),
    (
        'o seletor de modo do estoque volta a ter default= e valor escrito pelo codigo (13/11)',
        "estoque_tela.py",
        [('    st.session_state.setdefault("est_modo", MODOS[0])\n'
          '    import clique as _clq\n'
          '    modo = st.segmented_control("Modo", MODOS, key="est_modo",',
          '    import clique as _clq\n'
          '    modo = st.segmented_control("Modo", MODOS, default=MODOS[0], key="est_modo",')],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a Shopee 2 volta a trocar o code com o app da Shopee 1 (12/11)',
        "shopee_api.py",
        [("def _post_publico(caminho, corpo, loja=None):\n    pid, chave = credenciais(loja)",
          "def _post_publico(caminho, corpo, loja=None):\n    pid, chave = credenciais()")],
        None,
        ["python3", "shopee_api.py"],
    ),
    (
        'o painel financeiro perde o FATURAMENTO cheio do mes (13/11)',
        "visao_financeira.py",
        [("            + kp(\"FATURAMENTO\", _dinheiro(fat),", "            + (lambda *a: \"\")(\"FATURAMENTO\", _dinheiro(fat),")],
        None,
        ["python3", "visao_financeira.py"],
    ),
    (
        'a Visao Geral passa a ler o Mercado Pago sozinha a cada passada (13/11)',
        "visao_financeira.py",
        [("    faixa = html_a_liberar(_mt.ultima_leitura(), _hj.isoformat()) if corrente else \"\"",
          "    faixa = html_a_liberar(_mt.ler_e_guardar(), _hj.isoformat()) if corrente else \"\"")],
        None,
        ["python3", "visao_financeira.py"],
    ),
    (
        'o ponto de equilibrio do mes fechado passa a ter conta propria, fora de equilibrio_caixa (16/11)',
        "visao_financeira.py",
        [('    r = _ec.equilibrio_real(lin.get("meta"), lin.get("realizado"), lin.get("origem"),\n'
          '                            mapa or {}, a, m)',
          '    r = {"real": lin.get("realizado") / 0.3, "planejado": None, "faturado": 0,\n'
          '         "resultado": 0, "motivo": ""}')],
        None,
        ["python3", "visao_financeira.py"],
    ),
    (
        'o equilibrio do mes em andamento diz "coberto" com metade do necessario ate hoje (16/11)',
        "visao_financeira.py",
        [("        ok_ = fat >= nec\n", "        ok_ = fat >= nec * 0.5\n")],
        None,
        ["python3", "visao_financeira.py"],
    ),
    (
        'o Ponto volta a usar st.tabs: aprovar abono roda a RHiD e a aba volta para a primeira (13/11)',
        "relogio_ponto.py",
        [('    aba = st.segmented_control("Seção do ponto", abas, key="ponto_aba", label_visibility="collapsed",\n'
          '                               on_change=_clq.repor_selecao,\n'
          '                               args=("ponto_aba", st.session_state["ponto_aba"])) or abas[0]',
          '    aba = st.tabs(abas) and abas[0]')],
        None,
        ["python3", "checar_interacao.py"],
    ),
    (
        'aprovar abono volta a ser `if botao: ... st.rerun()` — duas passadas por clique (13/11)',
        "relogio_ponto.py",
        [('        c4.button("✅ Aprovar", key=f"{k}_ok", use_container_width=True,\n'
          '                  on_click=_decidir_abono, args=(a["linha"], k, usuario_logado, True))',
          '        if c4.button("✅ Aprovar", key=f"{k}_ok", use_container_width=True):\n'
          '            st.rerun()')],
        None,
        ["python3", "checar_interacao.py"],
    ),
    (
        'a tela volta a baixar e abrir o Excel com a cópia pronta do serviço da TV (06/12)',
        "controle_ms.py",
        [("    if pronta is not None:\n        df, idade_min", "    if False:\n        df, idade_min")],
        None,
        ["python3", "pre_carga.py"],
    ),
    (
        'a cópia truncada do Excel volta a valer — menos linhas que o manifesto (06/12)',
        "pre_carga.py",
        [('        if linhas is None or len(linhas) != info.get("linhas"):',
          '        if linhas is None:')],
        None,
        ["python3", "pre_carga.py"],
    ),
    (
        'as abas do financeiro voltam a sair do serviço público sem senha (06/12)',
        "pre_carga.py",
        [('    if not certa or not hmac.compare_digest(str(senha_recebida or ""), certa):',
          '    if False:')],
        None,
        ["python3", "pre_carga.py"],
    ),
    (
        'a pergunta ao serviço da TV volta a sair a cada leitura de aba, dentro do desenho (06/12)',
        "pre_carga.py",
        [('    if agora - _ESTADO["consultado_em"] < CONSULTA_SEG:', '    if False:')],
        None,
        ["python3", "pre_carga.py"],
    ),
    (
        'o foco da barra de bipe volta a ser pedido de dentro da caixinha, e o Chromium ignora (04/12)',
        "estoque_tela.py",
        [("  try { window.parent.eval(FOCAR); } catch (err) {}\n",
          "  setTimeout(function () { window.parent.document.querySelector('.st-key-est_bipe input')"
          ".focus({preventScroll: true}); }, 120);\n")],
        None,
        ["python3", "estoque_tela.py"],
    ),
    (
        'a barra de bipe volta a puxar o foco rolando a tela para o topo (13/11)',
        "estoque_tela.py",
        [("    if (i && !digitando) i.focus({preventScroll: true});",
          "    if (i && !digitando) i.focus();")],
        None,
        ["python3", "checar_interacao.py"],
    ),
    (
        'a quantidade da entrada volta a nascer em 0 — digitar 1 vira 10 (13/11)',
        "estoque_tela.py",
        [('c3.number_input("entrando", min_value=0, step=1, value=None,',
          'c3.number_input("entrando", min_value=0, step=1, value=0,')],
        None,
        ["python3", "checar_interacao.py"],
    ),
    # ── 10/12: O TERMÔMETRO DA META NA TV ───────────────────────────────
    # Dono: a equipe via o ponteiro da pontuação em 100% e parava de olhar o
    # resto. O termômetro só chega a 100 com TODOS os critérios.
    (
        "o termometro da TV volta a marcar 100% com um criterio de fora",
        "placar_core.py",
        "    if batidos < len(medidos):\n        media = min(media, 99.0)\n",
        "    if False:\n        media = min(media, 99.0)\n",
        ["python3", "placar_core.py"],
    ),
    (
        "o retrabalho dentro do teto volta a contar menos de 100 no termometro",
        "placar_core.py",
        "    if r <= t:\n        return 100.0, True\n",
        "    if r <= 0:\n        return 100.0, True\n",
        ["python3", "placar_core.py"],
    ),
    (
        "o Tempo Critico volta a ficar na tela com o cartao concluido",
        "placar.py",
        "                and not is_interrompido and not concluido):",
        "                and not is_interrompido):",
        ["python3", "placar_core.py"],
    ),
    (
        "os interrompidos voltam ao Em Andamento da TV",
        "placar.py",
        "    if not and_html:\n        and_html = '<div style=\"font-size:10px;color:#555;padding:8px;\">Nenhum em andamento</div>'",
        "    for c in (d.get(\"pausados_lista\") or []):\n        and_html += c[\"card\"]\n"
        "    if not and_html:\n        and_html = '<div style=\"font-size:10px;color:#555;padding:8px;\">Nenhum em andamento</div>'",
        ["python3", "placar_core.py"],
    ),
    (
        "o concluido sem pontuacao volta a sair do laco sem ser contado",
        "placar_core.py",
        # A LINHA GANHOU O CAMPO `membros` em 11/12, para a Visão Geral do
        # colaborador separar os cartões dele. A âncora acompanha: entrada de
        # mutação com âncora velha não reprova — ela para de medir, calada.
        '                d["concluido_sem_pts"].append({"card": card["name"], "lista": nl,\n'
        '                                               "membros": list(us)})\n',
        "                pass\n",
        ["python3", "placar_core.py"],
    ),
    (
        "a 2a passada volta a pular a mutacao num codigo que ela nao mediu",
        "conferir.py",
        '    return (dados.get("digital") == digital\n            and int(dados.get("passadas", 0)) >= 1\n',
        '    return (True\n            and int(dados.get("passadas", 0)) >= 1\n',
        ["python3", "conferir.py", "--autoteste"],
    ),
    (
        "o conferir volta a pular a mutacao sem olhar a marca do codigo",
        "conferir.py",
        '    _mut_ja = (not rapido and "--completo" not in sys.argv\n               and mutacao_ja_verde())\n',
        '    _mut_ja = (not rapido and "--completo" not in sys.argv\n               and True)\n',
        ["python3", "conferir.py", "--autoteste"],
    ),
    (
        "o paralelo da mutacao volta a perder uma entrada",
        "checar_mutacao.py",
        "            fatias[k % n].append(i)\n            k += 1\n",
        "            if i != len(entradas) - 1:\n                fatias[k % n].append(i)\n            k += 1\n",
        ["python3", "checar_mutacao.py", "--autoteste"],
    ),
    (
        "uma fatia que morreu calada volta a contar como verde",
        "checar_mutacao.py",
        "    if not achou:\n        return 1, f\"terminou",
        "    if not achou:\n        return 0, f\"terminou",
        ["python3", "checar_mutacao.py", "--autoteste"],
    ),
    (
        "o conferir em paralelo volta a dividir o mesmo temp entre os comandos",
        "conferir.py",
        "        os.makedirs(tmp, exist_ok=True)\n        return _roda(cmd, limite, dict(os.environ, TMPDIR=tmp))\n",
        "        os.makedirs(tmp, exist_ok=True)\n        return _roda(cmd, limite)\n",
        ["python3", "conferir.py", "--autoteste"],
    ),
    (
        "as compras da conta voltam a contar como retido do Mercado Pago (15/12)",
        "mp_api.py",
        '        if recebedor is None or (eu is not None and str(recebedor) != str(eu)):\n            r["pagos_pela_conta"] += 1\n',
        '        if False:\n            r["pagos_pela_conta"] += 1\n',
        ["python3", "mp_api.py"],
    ),
    (
        "o pagamento que libera hoje volta a ser contado como retido (15/12)",
        "mp_api.py",
        "        if quando > agora or dia_lib >= hoje:\n",
        "        if quando > agora:\n",
        ["python3", "mp_api.py"],
    ),
    (
        "o auto-teste volta a falar com a planilha de verdade (17/12)",
        "lancamentos.py",
        "    import duplo_planilha as _dup_t\n    _dup_t.instalar()\n",
        "",
        ["python3", "checar_autoteste.py"],
    ),
    (
        "o verificador volta a contar 'nao medido' como medido (17/12)",
        "checar_autoteste.py",
        '        return nome, [], f"n\u00e3o medido: passou de {TETO_POR_MODULO}s"\n',
        '        return nome, [], ""\n',
        ["python3", "checar_autoteste.py", "--autoteste"],
    ),
    # ── A FOLGA DE OCIOSIDADE DO DIA (dono, 17/12) ───────────────────────────
    #
    # O defeito: parar 5 minutos para jogar o lixo fora fazia a tela gritar
    # "Ociosidade detectada e sendo contabilizada!!!" e o celular tocar.
    (
        "o aviso da tela volta a gritar antes de a folga do dia acabar (17/12)",
        "meu_desempenho.py",
        "    usados, restam, estourou = folga\n    if estourou:\n",
        "    usados, restam, estourou = folga\n    if True:\n",
        ["python3", "meu_desempenho.py"],
    ),
    (
        # 27/12: o teste da tela passou a fixar o instante (meio-dia), em vez
        # do relogio de verdade que reprovava a meia-noite. O instante fixo
        # nao pode cegar a guarda: o estouro tem de continuar saindo vermelho.
        "a tela volta a desenhar o estouro da folga em azul (27/12)",
        "meu_desempenho.py",
        '    if _nivel == "error":\n        st.error(_txt)\n',
        '    if False:\n        st.error(_txt)\n',
        ["python3", "meu_desempenho.py"],
    ),
    (
        "o aviso do Trello volta a tocar sem olhar a folga do dia (17/12)",
        "alertas_trello.py",
        "                  and u in ocio_hoje\n"
        "                  and _pc_d.situacao_da_folga(ocio_hoje.get(u), folga)[2]):\n",
        "                  ):\n",
        ["python3", "alertas_trello.py"],
    ),
    (
        "a linha do tempo volta a descontar a constante, e nao a folga do mes (17/12)",
        "relogio_ponto.py",
        "                ocio += max(_o - _folga_dia, 0.0)\n"
        "                ocio_x += max(_o - _pc.balde_maxx(_folga_dia, _data), 0.0)\n"
        "                hd_reais += max(_bruto_dia - _folga_dia, 0.0)\n",
        "                ocio += max(_o - _pc.PAUSA_PESSOAL_MIN, 0.0)\n"
        "                ocio_x += max(_o - _pc.balde_maxx(_folga_dia, _data), 0.0)\n"
        "                hd_reais += max(_bruto_dia - _pc.PAUSA_PESSOAL_MIN, 0.0)\n",
        ["python3", "relogio_ponto.py"],
    ),
    (
        "o caminho de reserva volta a descontar a constante (17/12)",
        "relogio_ponto.py",
        "            hd = max(hd - _folga_dia * _dias, 0)\n",
        "            hd = max(hd - _pc.PAUSA_PESSOAL_MIN * _dias, 0)\n",
        ["python3", "relogio_ponto.py"],
    ),
    (
        "a folga configurada volta a virar zero quando a planilha nao responde (17/12)",
        "placar_core.py",
        "        return _v if _v >= 0 else float(PAUSA_PESSOAL_MIN)\n",
        "        return _v\n",
        ["python3", "placar_core.py"],
    ),
    (
        # A CADEIA INTEIRA: o resumo leva a folga ate a tela. Sem ela a tela
        # cai no aviso sem numero — e nunca mais mostra o vermelho a quem
        # estourou de verdade.
        "o resumo do mes volta a nao levar a folga do dia para a tela (17/12)",
        "meu_desempenho.py",
        '        "folga_dia": _pc.situacao_da_folga(\n',
        '        "folga_dia": None and _pc.situacao_da_folga(\n',
        ["python3", "checar_tela.py"],
    ),
    # 30/12: as duas entradas da folga ESCRITA no painel (o "1h" fixo e a
    # folga buscada na planilha pelo desenho) sairam com o defeito que
    # mediam: desde a Ociosidade 2027 o painel nao escreve folga nenhuma, e
    # nao le mais a folga. A guarda que ficou e o contrario — minuto de volta
    # no texto reprova (entrada da Ociosidade 2027, mais abaixo).
    (
        "o juro que o extrato ja marcou como custo fixo volta a entrar de novo no financeiro (18/12)",
        "dre.py",
        "        elif v < 0 and _RX_JUROS.search(d) and _sem_linha(l.get(\"finalidade\")):\n",
        "        elif v < 0 and _RX_JUROS.search(d):\n",
        ["python3", "dre.py"],
    ),
    (
        "o lucro do resumo volta a ser uma conta separada da do funil (18/12)",
        "dre.py",
        '        ("Lucro líquido", etapas[5]["valor"]),\n',
        '        ("Lucro líquido", etapas[4]["valor"]),\n',
        ["python3", "dre.py"],
    ),
    (
        "a chave repetida no ESTADO_DE_PROCESSO volta a passar calada (18/12)",
        "checar_alcance.py",
        '        "bling_api.py:_ABA_CACHE": "aba da planilha, uma por processo",\n',
        ('        "bling_api.py:_ABA_CACHE": "aba da planilha, uma por processo",\n'
         '        "bling_api.py:_ABA_CACHE": "aba da planilha (outra branch, outro texto)",\n'),
        ["python3", "checar_alcance.py"],
    ),
    # ── BASE DE VENDAS gravada pelo Studio (18/12) ──
    (
        'o pedido de 16 digitos que o Excel cortou volta a entrar de novo na BASE',
        "base_vendas_gravar.py",
        [('return f"{t[:15]}~{len(t)}" if t.isdigit() and len(t) > 15 else t', 'return t')],
        None,
        ["python3", "base_vendas_gravar.py"],
    ),
    (
        'a venda sem SKU volta a sumir calada (dono, 18/12: entra com G vazio)',
        "base_vendas_gravar.py",
        [('        fora["novas"].append(nova)\n        if not sku:',
          '        if sku:\n            fora["novas"].append(nova)\n        if not sku:')],
        None,
        ["python3", "base_vendas_gravar.py"],
    ),
    (
        'o pedido que ja esta na BASE com outro nome de item volta a ser gravado',
        "base_vendas_gravar.py",
        [('            fora["ja_na_base" if k in base["chaves"] else "outro_item"].append(l)\n            continue\n',
          '')],
        None,
        ["python3", "base_vendas_gravar.py"],
    ),
    (
        'o produto com dois SKUs na HISTORICO SKU volta a receber um deles no chute',
        "base_vendas_gravar.py",
        [("for k, v in vistos.items() if len(v) == 1}", "for k, v in vistos.items()}")],
        None,
        ["python3", "base_vendas_gravar.py"],
    ),
    (
        'a gravacao volta a escrever sem conferir que as linhas de baixo estao vazias',
        "base_vendas_gravar.py",
        [('any(\n                str(c if c is not None else "").strip() for c in col[1:])', 'False')],
        None,
        ["python3", "base_vendas_gravar.py"],
    ),
    (
        "o informativo (arrependimento) volta a somar no total das torneiras (18/12)",
        "torneiras.py",
        '    vs = [t["valor"] for t in lista or [] if t["valor"] is not None and not t["informativo"]]\n',
        '    vs = [t["valor"] for t in lista or [] if t["valor"] is not None]\n',
        ["python3", "torneiras.py"],
    ),
    (
        "a devolucao COM NF volta a contar como imposto perdido (18/12)",
        "torneiras.py",
        '        if not _no_periodo(d, periodo) or str(d.get("nf_devolucao") or "").strip():\n',
        '        if not _no_periodo(d, periodo):\n',
        ["python3", "torneiras.py"],
    ),
    (
        "torneira sem fonte volta a aparecer como zero na DRE (18/12)",
        "dre.py",
        '        if t["valor"] is None:\n            val = f\'<span style="color:#f0c060">{_h.escape(t["falta"])}</span>\'\n',
        '        if False:\n            val = ""\n',
        ["python3", "dre.py"],
    ),
    (
        "as torneiras voltam a somar as poucas devolucoes do Studio quando o Controle MS nao responde (18/12)",
        "dre.py",
        '    if any("Não consegui ler" in str(a) for a in avisos or []):\n        raise RuntimeError("a planilha DEVOLUÇÕES não respondeu")\n',
        '',
        ["python3", "dre.py"],
    ),
    # ── O bipe nao rele a planilha (18/12) ──
    (
        'o bipe volta a jogar o cache inteiro fora e reler as tres abas a cada gravacao',
        "estoque.py",
        [("    _limpar_cache_de(nome)\n    return len(linhas)", "    _limpar_cache()\n    return len(linhas)")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a linha gravada volta a ser comparada pela linha inteira, e o saldo dobra',
        "estoque.py",
        [('    for c in ("id", "codigo"):', '    for c in ():')],
        None,
        ["python3", "estoque.py"],
    ),
    # ── O Historico de anuncios le a data das exclusoes (19/12) ──
    (
        'a exclusao volta a ser lida sem os segundos, e as 1.635 ficam sem data',
        "anuncios_historico.py",
        [('"data": _quando(r.get("quando"), _FORMATO_REGISTRO)', '"data": _quando(r.get("quando"))')],
        None,
        ["python3", "anuncios_historico.py"],
    ),
    (
        'o registro de exclusoes passa a gravar a hora noutro formato, e o Historico nao a le',
        "excluir_anuncios_ml.py",
        [('strftime(FORMATO_REGISTRO), conta', 'strftime("%d/%m/%Y %H:%M:%S.%f"), conta')],
        None,
        ["python3", "excluir_anuncios_ml.py"],
    ),
    (
        'o aviso do «Ir para a Reativacao» volta para o topo da secao, fora da tela',
        "anuncios_historico.py",
        [('        ss["anh_aviso_ir"] = (erro, repr(_filtros_atuais()))', '        ss["anh_aviso"] = erro')],
        None,
        ["python3", "anuncios_historico.py"],
    ),
    (
        "a compra do cartao volta a sair do caixa junto com o pagamento da fatura (18/12)",
        "fluxo_caixa.py",
        "    if not v or _eh_cartao(l):\n",
        "    if not v:\n",
        ["python3", "fluxo_caixa.py"],
    ),
    (
        "a transferencia entre contas proprias volta a contar como entrada e saida de caixa (18/12)",
        "fluxo_caixa.py",
        "    if fin in internas:\n",
        "    if False:\n",
        ["python3", "fluxo_caixa.py"],
    ),
    # ── Filtro «so ativos» da Desativacao (19/12) ──
    (
        'o «Marcar so os ativos» volta a marcar o anuncio sem status no indice',
        "anuncios_tela.py",
        [('and ativo_da_linha(l, mapa) is True', 'and ativo_da_linha(l, mapa) is not False')],
        None,
        ["python3", "anuncios_tela.py"],
    ),
    (
        'a variacao com estoque 0 volta a contar como ativa (Excel e Desativacao juntos)',
        "anuncios_tela.py",
        [('            and not (str(variacao or "").strip() and _estoque_zero(estoque)))', '            and True)')],
        None,
        ["python3", "anuncios_tela.py"],
    ),
    (
        'o «Marcar so os ativos» volta a marcar ativo de conta fora do filtro',
        "anuncios_tela.py",
        [('        l["marcado"] = (l.get("conta") or "") in contas and', '        l["marcado"] = True and')],
        None,
        ["python3", "anuncios_tela.py"],
    ),
    (
        'o contador deixa de avisar os marcados fora do filtro',
        "anuncios_tela.py",
        [('            k["marcados_fora_do_filtro"] += id(l) not in vis', '            pass')],
        None,
        ["python3", "anuncios_tela.py"],
    ),
    (
        'o filtro volta a carregar os anuncios do indice JA MARCADOS',
        "anuncios_tela.py",
        [('    return somar(linhas, [linha_da_tela(a) for a in anuncios])',
          '    return somar(linhas, [{**linha_da_tela(a), "marcado": True} for a in anuncios])')],
        None,
        ["python3", "anuncios_tela.py"],
    ),
    (
        "a retirada dos socios volta a nao sair do lucro que ficou na empresa (21/12)",
        "dre.py",
        '        {"n": 7, "nome": "Lucro que ficou na empresa", "valor": _r2(ll - retirada), "deducoes": [\n',
        '        {"n": 7, "nome": "Lucro que ficou na empresa", "valor": ll, "deducoes": [\n',
        ["python3", "dre.py"],
    ),
    (
        "o JUROS E IOF marcado volta a ser ignorado pelo resultado financeiro (21/12)",
        "dre.py",
        '        if v < 0 and fin == "JUROS E IOF":\n',
        '        if False:\n',
        ["python3", "dre.py"],
    ),
    (
        "o cheque casado com o cadastro volta a ficar como CHEQUES, sem linha na DRE (21/12)",
        "extratos_tela.py",
        '                    x["finalidade"] = "MERCADORIA"\n',
        '                    pass\n',
        ["python3", "extratos_tela.py"],
    ),
    # ── Reativacao programada e CANCELAR (21/12) ──
    (
        'o cancelar volta a ser «vazio = agora»: so apaga a data, e o «Reativar os N» pega a linha',
        "pausar_anuncios.py",
        [('    return [{"range": f"{ca}{l}:{cb}{l}", "values": [["", marca]]} for l in linhas]',
          '    return [{"range": f"{ca}{l}:{cb}{l}", "values": [["", ""]]} for l in linhas]')],
        None,
        ["python3", "pausar_anuncios.py"],
    ),
    (
        'a reativacao cancelada passa a contar como «reativada» (o Excel e a conferencia das zeradas a perdem)',
        "pausar_anuncios.py",
        [('    return bool(str(r.get("reativado_em") or "").strip()) and not cancelada(r)',
          '    return bool(str(r.get("reativado_em") or "").strip())')],
        None,
        ["python3", "pausar_anuncios.py"],
    ),
    (
        'a tela da reativacao programada volta a contar a variacao repetida em dobro',
        "anuncios_tela.py",
        [('        k = (str(r.get("conta")), _txt_id(r.get("item")), _txt_id(r.get("variacao")))\n'
          '        por.setdefault(k, []).append(r)\n    fora = []',
          '        k = (str(r.get("conta")), _txt_id(r.get("item")), _txt_id(r.get("variacao")), r["_linha"])\n'
          '        por.setdefault(k, []).append(r)\n    fora = []')],
        None,
        ["python3", "anuncios_tela.py"],
    ),
    (
        'o Historico volta a mostrar a reativacao cancelada como «aguardando»',
        "anuncios_historico.py",
        [('            if _pa.cancelada(r):\n                sit = CANCELADA\n            elif reat:',
          '            if reat:')],
        None,
        ["python3", "anuncios_historico.py"],
    ),
    (
        'a data sugerida volta a ser a mais cedo, e nao a da maioria (o ML)',
        'anuncios_tela.py',
        [('    return min(c, key=lambda h: (-c[h], h)) if c else None',
          '    return min(c) if c else None')],
        None,
        ["python3", 'anuncios_tela.py'],
    ),
    (
        'a data sugerida volta a aceitar hora no passado',
        'anuncios_tela.py',
        [('r.get("_hora") and r["_hora"] > agora)',
          'r.get("_hora"))')],
        None,
        ["python3", 'anuncios_tela.py'],
    ),
    (
        "escrever a justificativa volta a travar a finalidade (fixada) (21/12)",
        "lancamentos.py",
        '                r["justificativa"] = por_id[i]\n',
        '                r["justificativa"] = por_id[i]\n                r["fixada"] = "sim"\n',
        ["python3", "lancamentos.py"],
    ),
    (
        "o passado volta a cair no alerta de justificativa (sem a data de corte) (21/12)",
        "lancamentos.py",
        '    return _txt_data(l.get("data")) >= CORTE_JUSTIFICATIVA\n',
        '    return True\n',
        ["python3", "lancamentos.py"],
    ),
    (
        "a transferencia e as outras isentas voltam a exigir justificativa (21/12)",
        "lancamentos.py",
        '    if fin in ISENTAS_DE_JUSTIFICATIVA:\n',
        '    if False:\n',
        ["python3", "lancamentos.py"],
    ),
    (
        "o gravar deixa de escrever a justificativa na 13a coluna (21/12)",
        "lancamentos.py",
        '        str(l.get("justificativa", ""))[:300],\n',
        '        "",\n',
        ["python3", "lancamentos.py"],
    ),
    (
        "a aba antiga de 12 colunas deixa de ganhar a 13a (21/12)",
        "lancamentos.py",
        '        if int(aba.col_count) < n:\n',
        '        if False:\n',
        ["python3", "lancamentos.py"],
    ),
    (
        "a celula intocada do editor volta a gravar a palavra None (21/12)",
        "extratos_tela.py",
        '    if v is None or (isinstance(v, float) and v != v):\n',
        '    if False:\n',
        ["python3", "extratos_tela.py"],
    ),
    (
        "a justificativa digitada volta a entrar crua no HTML da DRE (21/12)",
        "dre.py",
        '    return _h.escape(str(t or "")).replace("$", "&#36;")\n',
        '    return str(t or "")\n',
        ["python3", "dre.py"],
    ),
    # ── Pouco estoque (21/12) ──
    (
        'o Pouco estoque volta a dar o fisico INTEIRO a cada anuncio (3+3+3: vende o que nao existe)',
        'pouco_estoque.py',
        [('    return cotas\n\n\ndef porque',
          '    return {k: max(v, _int(fisico)) for k, v in cotas.items()}\n\n\ndef porque')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'o remanejamento volta a AUMENTAR antes de diminuir (a soma passa do fisico no meio)',
        'pouco_estoque.py',
        [('    return sorted(mud, key=lambda m: (m[2] > m[1], m[0]))',
          '    return sorted(mud, key=lambda m: (m[2] < m[1], m[0]))')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'o cancelamento deixa de devolver a unidade ao grupo',
        'pouco_estoque.py',
        [('        if not p["cancelado"]:\n            fora[(conta, item, var)]',
          '        if True:\n            fora[(conta, item, var)]')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'o estoque mudado fora do Studio volta a ser brigado (o grupo remaneja por cima)',
        'pouco_estoque.py',
        [('    if any(parado(l) for l in linhas) or na_2a:\n',
          '    if any(parado(l) for l in linhas) or False:\n')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'a reducao que falhou deixa de segurar o aumento',
        'pouco_estoque.py',
        [('        if para > de and falhou_baixa:',
          '        if False:')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'o Full volta a entrar na divisao do fisico',
        'pouco_estoque.py',
        [('    vivos = sorted((a for a in anuncios if not a.get("full")), key=chave_ranking)',
          '    vivos = sorted((a for a in anuncios), key=chave_ranking)')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'religar o anuncio do ML volta a por a venda a variacao de fora do grupo com estoque ficticio',
        'pouco_estoque.py',
        [('            if soltas:\n                return False, (f"{m}, mas NÃO religuei',
          '            if False:\n                return False, (f"{m}, mas NÃO religuei')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'a reativacao programada volta a religar anuncio do Pouco estoque com o estoque ficticio',
        'pausar_anuncios.py',
        [('        venc = a_reativar(_sem_linhas(regs, no_grupo), agora)',
          '        venc = a_reativar(regs, agora)')],
        None,
        ["python3", 'pausar_anuncios.py'],
    ),
    (
        'a tela da Reativacao volta a listar tudo quando nao leu os grupos do Pouco estoque',
        'anuncios_tela.py',
        [('    if estado is None:\n        return [], None',
          '    if estado is None:\n        return registros, None')],
        None,
        ["python3", 'anuncios_tela.py'],
    ),
    (
        'o Historico volta a listar as vendas da plataforma como acao do Studio',
        'anuncios_historico.py',
        [('        if acao in (_pe.VENDA, _pe.CANCELOU) or not acao:',
          '        if not acao:')],
        None,
        ["python3", 'anuncios_historico.py'],
    ),
    (
        'a conferencia «ESTOQUE VOLTOU» volta a acusar o anuncio do Pouco estoque (o estoque e do proprio Studio)',
        'pausar_anuncios.py',
        [('            conferir_zeradas(_sem_linhas(regs, no_grupo), log, req, agora=agora)',
          '            conferir_zeradas(regs, log, req, agora=agora)')],
        None,
        ["python3", 'pausar_anuncios.py'],
    ),
    (
        'a conferencia das zeragens aceitas volta a mandar o anuncio do Pouco estoque ao «Tentar de novo»',
        'pausar_anuncios.py',
        [('            conferir_aceitos(_sem_linhas(regs, no_grupo), agora, log)',
          '            conferir_aceitos(regs, agora, log)')],
        None,
        ["python3", 'pausar_anuncios.py'],
    ),
    (
        'a linha do grupo e REMOVIDA (nao apagada) e a numeracao das outras na planilha escorrega',
        'pausar_anuncios.py',
        [('    return [{} if id(r) in fora else r for r in regs]',
          '    return [r for r in regs if id(r) not in fora]')],
        None,
        ["python3", 'pausar_anuncios.py'],
    ),
    (
        'o anuncio do ML que fica com cota 0 volta a ficar ATIVO COM 0 (adendo da Triagem, 21/12)',
        'pouco_estoque.py',
        [('        if qtd == 0 and info.get("status") == "active" and sem_estoque_no_anuncio(info, var):',
          '        if False:')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'a ultima variacao zerada da Shopee volta a deixar o anuncio ATIVO COM 0',
        'pouco_estoque.py',
        [('    if var and qtd == 0 and info.get("status") == "NORMAL" and sem_estoque_no_anuncio(info, var):',
          '    if False:')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'o anuncio cuja parte e menor que 1 volta a ganhar unidade pelo resto',
        'pouco_estoque.py',
        [('        fica = [a for a in eleg if parte[chave(a)] >= 1]',
          '        fica = [a for a in eleg if parte[chave(a)] >= 0]')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'a divisao volta a ser 1 para cada anuncio, e nao proporcional as vendas',
        'pouco_estoque.py',
        [('    for a in eleg:\n        cotas[chave(a)] = int(parte[chave(a)])',
          '    for a in eleg:\n        cotas[chave(a)] = 1 if n >= len(eleg) else 0')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'o Excel do Baixar volta a ficar LENTO por linha — o teste de tempo, medido em CPU, tem de ver',
        'anuncios_tela.py',
        [('            cels.append(cel)\n        ws.append(cels)',
          '            cels.append(cel)\n        sum(range(len(cels) * 20000))   # trabalho de CPU a cada linha (×20000: com ×4000 dava ~8 s, em cima do limite, e saía verde às vezes — 26/12)\n        ws.append(cels)')],
        None,
        ["python3", 'anuncios_tela.py'],
    ),
    (
        "o nome do Itau (Razao Social) volta a nao chegar ao favorecido gravado (23/12)",
        "extrato_itau.py",
        '                "favorecido": celulas[2] if len(celulas) > 2 else "",\n',
        '',
        ["python3", "lembretes.py"],
    ),
    (
        "dois contratos voltam a poder pegar o MESMO debito do extrato (23/12)",
        "lembretes.py",
        '        if ch in fora or i in usados:\n',
        '        if ch in fora:\n',
        ["python3", "lembretes.py"],
    ),
    (
        "o debito da conta MS volta a servir a contrato da LG (23/12)",
        "lembretes.py",
        '            if (banco and bl and banco != bl) or (emp and el and emp != el):\n',
        '            if False:\n',
        ["python3", "lembretes.py"],
    ),
    (
        "o DARF gravado sem finalidade volta a nao baixar os demais impostos (23/12)",
        "lembretes.py",
        '                 or any(_as._casa(l, {"favorecido": n}) for n in NOMES_DEMAIS_IMPOSTOS))\n',
        '                 )\n',
        ["python3", "lembretes.py"],
    ),
    (
        "o erro da conferencia no extrato volta a sumir calado do quadro (23/12)",
        "lembretes.py",
        '            erro_conferencia = f"{type(_e_conf).__name__}: {str(_e_conf)[:120]}"\n',
        '            erro_conferencia = ""\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "o saldo parcial do dia volta a apagar o saldo fechado (3b, 25/12)",
        "saldos.py",
        '            if a["fechado"] and not n["fechado"]:\n',
        '            if False:\n',
        ["python3", "saldos.py"],
    ),
    (
        "a tela de Extratos volta a gravar o mesmo saldo a cada clique (3b, 25/12)",
        "saldos.py",
        '            if a["saldo"] == n["saldo"] and a["fechado"] == n["fechado"]:\n',
        '            if False:\n',
        ["python3", "saldos.py"],
    ),
    (
        "saldo velho de semanas volta a valer como saldo do dia (3b, 25/12)",
        "saldos.py",
        '        if s.get("conta") != conta or not (limite <= s.get("data", "") <= alvo):\n',
        '        if s.get("conta") != conta or not (s.get("data", "") <= alvo):\n',
        ["python3", "saldos.py"],
    ),
    (
        "sem conta, o Fluxo volta a mostrar saldo R$ 0 inventado (3b, 25/12)",
        "saldos.py",
        '        if fora[f"faltam_{lado}"] or not contas:\n',
        '        if fora[f"faltam_{lado}"]:\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "o SALDO EM CONTA CORRENTE volta a contar como linha nao lida (3b, 25/12)",
        "extrato_itau.py",
        '                    "SALDO EM CONTA CORRENTE")\n',
        '                    )\n',
        ["python3", "lembretes.py"],
    ),
    (
        "o leitor do Itau volta a jogar fora o saldo do arquivo (3b, 25/12)",
        "extrato_itau.py",
        '        cabecalho["saldos"] = saldos\n',
        '        cabecalho["saldos"] = []\n',
        ["python3", "lembretes.py"],
    ),
    (
        "o inter_auto volta a pedir o saldo do dia ainda aberto (3b, 25/12)",
        "extrato_inter_api.py",
        '    alvo = {hoje - timedelta(days=i) for i in range(1, dias + 1)}\n',
        '    alvo = {hoje - timedelta(days=i) for i in range(0, dias + 1)}\n',
        ["python3", "inter_auto.py", "--autoteste"],
    ),
    (
        "a conferencia do saldo volta a ignorar a transferencia entre contas (3b, 25/12)",
        "fluxo_caixa.py",
        '    mov = round(sum(_valor(l) for l in lancamentos or []\n',
        '    mov = round(sum(_valor(l) for l in lancamentos or [] if classificar(l)[0] != "fora"\n',
        ["python3", "fluxo_caixa.py"],
    ),
    (
        'Envios do dia: o Full do ML volta a entrar como «a enviar»',
        'envios_do_dia.py',
        [('        if log == ML_FULL:\n            fora["Full"]',
          '        if False:\n            fora["Full"]')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: o carrinho do ML volta a contar um pedido por pedido (envio duplicado)',
        'envios_do_dia.py',
        [('        por_envio.setdefault(sid, []).append(p)\n    saida = []',
          '        por_envio.setdefault(sid + pid, []).append(p)\n    saida = []')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: o pedido repetido entre páginas volta a entrar duas vezes',
        'envios_do_dia.py',
        [('        pid = str(p.get("id") or "")\n        if not pid or pid in vistos:',
          '        pid = str(p.get("id") or "")\n        if not pid:')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: canal da Shopee não reconhecido volta a cair calado em «demais»',
        'envios_do_dia.py',
        [('    return NAO_RECONHECIDO + (canal or "(sem canal)")',
          '    return DEMAIS')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: o Full da Shopee volta a entrar',
        'envios_do_dia.py',
        [('        if str(o.get("fulfillment_flag") or "") == SHOPEE_FULL:',
          '        if False:')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: a ordem de separação deixa de pôr o Flex primeiro',
        'envios_do_dia.py',
        [('        for mod in (FLEX, DEMAIS):\n            sub',
          '        for mod in (DEMAIS, FLEX):\n            sub')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: o canal não reconhecido some da folha impressa',
        'envios_do_dia.py',
        [('        for mod in sorted({e["modalidade"] for e in evs} - {FLEX, DEMAIS}):',
          '        for mod in []:')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: leitura que falha volta a recomeçar a cada passada da tela',
        'envios_do_dia.py',
        [('    ini = lei.get("inicio")\n    return',
          '    ini = lei.get("fim")\n    return')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: o Bling volta a buscar detalhe de pedido em situação não confirmada',
        'envios_do_dia.py',
        [('        if str((sits or {}).get(_id_int(p.get("situacao")), "") or "").upper() not in a_enviar:\n            continue\n        d, e',
          '        d, e')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: o envio do ML que já saiu volta a ser relido a cada atualização',
        'envios_do_dia.py',
        [('        if sid and sid not in sids and sid not in ja_final:',
          '        if sid and sid not in sids:')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: o SKU sem cadastro deixa de ir para o fim da tabela',
        'envios_do_dia.py',
        [('key=lambda l: (l["sem_cadastro"], l["produto"].casefold(), l["sku"]))',
          'key=lambda l: (l["produto"].casefold(), l["sku"]))')],
        None,
        ["python3", 'envios_do_dia.py'],
    ),
    (
        'Envios do dia: o físico menor que o total deixa de ficar vermelho',
        'envios_do_dia_tela.py',
        [('                 if c == "Físico" and l["falta"] else base)',
          '                 if False else base)')],
        None,
        ["python3", 'envios_do_dia_tela.py'],
    ),
    (
        'Envios do dia: o cartão da Shopee esconde o canal não reconhecido',
        'envios_do_dia_tela.py',
        [('    for canal, (p, u) in sorted(r["canais"].items()):',
          '    for canal, (p, u) in []:')],
        None,
        ["python3", 'envios_do_dia_tela.py'],
    ),
    (
        'Envios do dia: o botão 🖨 Imprimir da ordem de separação deixa de imprimir (navegador de verdade)',
        'envios_do_dia.py',
        [("<button class='bt' type='button' onclick='window.print()'>",
          "<button class='bt' type='button'>")],
        None,
        ["python3", 'checar_navegador.py'],
    ),
    (
        'Envios do dia: a foto vazia volta a aparecer escrita «None» na tabela',
        'envios_do_dia_tela.py',
        [('gdrive.url_thumbnail(l["foto"], 300) if l["foto"] else "",',
          'gdrive.url_thumbnail(l["foto"], 300) if l["foto"] else None,')],
        None,
        ["python3", 'envios_do_dia_tela.py'],
    ),
    (
        'Envios do dia: a conta que falhou na leitura some calada da tela (os números ficam incompletos sem aviso)',
        'envios_do_dia_tela.py',
        [('    for erro in [f"{k}: {v}" for k, v in res["fontes"].items() if v]:',
          '    for erro in []:')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'retrato: sem o token a rotina segue e chama o GitHub',
        'retrato_diario.py',
        [('        return "sem token"\n',
          '')],
        None,
        ['python3', 'retrato_diario.py'],
    ),
    (
        'retrato: campo proibido no arquivo volta a ser gravado',
        'retrato_diario.py',
        [('    if proib:\n',
          '    if False:\n')],
        None,
        ['python3', 'retrato_diario.py'],
    ),
    (
        'retrato: o estoque volta a levar quem registrou',
        'retrato_diario.py',
        [('            "sku_atacado": str(p.get("sku_atacado") or ""),\n',
          '            "sku_atacado": str(p.get("sku_atacado") or ""), "registrado_por": p.get("registrado_por"),\n')],
        None,
        ['python3', 'retrato_diario.py'],
    ),
    (
        'retrato: os gastos voltam a ser lidos com lista (cadastro do gestor não se aplica)',
        'retrato_diario.py',
        [('    return {_mes_txt(a, m): secao_gastos(_mg.linha_do_mes(a, m),\n                                         _l.resumo_por_finalidade(_l.do_mes(a, m)))',
          '    return {_mes_txt(a, m): secao_gastos(_mg.linha_do_mes(a, m, lista=[]),\n                                         _l.resumo_por_finalidade(_l.do_mes(a, m, [])))')],
        None,
        ['python3', 'retrato_diario.py'],
    ),
    (
        'retrato: o dia já gravado volta a ser regravado a cada passada',
        'retrato_diario.py',
        [('    if st == 200:\n        return "ja gravado"\n',
          '')],
        None,
        ['python3', 'retrato_diario.py'],
    ),
    (
        'retrato: o erro da PREÇO DE CUSTO volta a ficar calado na seção',
        'retrato_diario.py',
        [('        avisos.append(f"custo: {erro}")\n',
          '        pass\n')],
        None,
        ['python3', 'retrato_diario.py'],
    ),
    (
        'retrato: o username volta a sair no lugar do apelido',
        'retrato_diario.py',
        [('        fora.append({"apelido": apelido,',
          '        fora.append({"apelido": u,')],
        None,
        ['python3', 'retrato_diario.py'],
    ),
    (
        'retrato: a rotina 24 h deixa de chamar o retrato',
        'fechar_expediente.py',
        [('        _rd.rodar(agora, _log, simular=simular)\n',
          '        pass\n')],
        None,
        ['python3', 'fechar_expediente_conferencia.py'],
    ),
    (
        "a entrada do grupo no Itau (CNPJ da LG/MS) volta a ser lida como MERCADO LIVRE (25/12)",
        "extrato_itau.py",
        '            if entrada_do_grupo(linhas[-1]):\n',
        '            if False:\n',
        ["python3", "lembretes.py"],
    ),
    (
        "o cadastro volta a passar por cima da linha travada pelo sistema (25/12)",
        "favorecidos.py",
        '        if _lc_t._eh_fixada(l) and str(l.get("finalidade") or "").strip():\n',
        '        if False:\n',
        ["python3", "lembretes.py"],
    ),
    (
        "a marca do grupo deixa de travar a linha contra o cadastro na releitura (25/12)",
        "lancamentos.py",
        '    return str(l.get("observacao", "")).strip() in (OBS_QUEBRA_ML, OBS_CONTA_DO_GRUPO)\n',
        '    return str(l.get("observacao", "")).strip() in (OBS_QUEBRA_ML,)\n',
        ["python3", "lembretes.py"],
    ),
    (
        "completar o nome deixa de marcar a entrada do grupo do passado (25/12)",
        "lancamentos.py",
        '                r["finalidade"] = FINALIDADE_CONTA_DO_GRUPO\n',
        '                pass\n',
        ["python3", "lancamentos.py"],
    ),
    (
        "a justificativa volta a ser pedida para toda saida, sem o valor minimo (25/12)",
        "lancamentos.py",
        '        if v < VALOR_MINIMO_JUSTIFICATIVA:\n',
        '        if False:\n',
        ["python3", "lancamentos.py"],
    ),
    (
        "o cheque deixa de pedir justificativa em qualquer valor (25/12)",
        "lancamentos.py",
        'JUSTIFICA_SEMPRE = ("CHEQUES",)\n',
        'JUSTIFICA_SEMPRE = ()\n',
        ["python3", "lancamentos.py"],
    ),
    (
        "a justificativa da fila volta a valer para todas as compras do nome (25/12)",
        "extratos_tela.py",
        '        ids = ([it["id"]] if it and it.get("id") else\n',
        '        ids = (list(item.get("ids") or []) if item.get("ids") else\n',
        ["python3", "extratos_tela.py"],
    ),
    (
        "o erro da fila volta a aparecer so na Saida, e a entrada falha calada (29/12)",
        "estoque_tela.py",
        "    _situacao_da_fila(saida=False)\n    if modo == MODO_TROCA:\n",
        "    if modo == MODO_TROCA:\n",
        ["python3", "estoque_tela.py"],
    ),
    (
        "a entrada manual volta a gravar SINCRONO, esperando a planilha (29/12)",
        "estoque_tela.py",
        "        E.enfileirar_movimentos(linhas)\n        total = sum(q for _v, q in itens)\n",
        "        E.gravar_movimentos(linhas)\n        total = sum(q for _v, q in itens)\n",
        ["python3", "checar_alcance.py"],
    ),
    (
        "o fechamento da contagem sai da fila e a isencao dele fica sem dono (29/12)",
        "estoque_tela.py",
        "        E.gravar_movimentos(E.linhas_de_ajuste(fech, quem, _quando(), cid, movs=movs))\n",
        "        E.enfileirar_movimentos(E.linhas_de_ajuste(fech, quem, _quando(), cid, movs=movs))\n",
        ["python3", "checar_alcance.py"],
    ),
    (
        "completar o nome volta a sobrescrever a linha que ja tem nome (25/12)",
        "lancamentos.py",
        '            if i in por_id and not str(r.get("favorecido", "") or "").strip():\n',
        '            if i in por_id:\n',
        ["python3", "lancamentos.py"],
    ),
    (
        "um CPF de pessoa volta para o dado real de extrato num teste (25/12)",
        "lembretes.py",
        '11/12/2026|PIX ENVIADO|PESSOA B||-150.0|\n',
        '11/12/2026|PIX ENVIADO|PESSOA B|123.456.' '789-09|-150.0|\n',
        ["python3", "checar_alcance.py"],
    ),
    (
        "a torneira de ociosidade volta a contar quem esta sem salario como custo zero calado (2b, 25/12)",
        "torneiras.py",
        '    falta = (f"sem salário cadastrado, fora da soma: {\', \'.join(sorted(sem))}" if sem else "")\n',
        '    falta = ""\n',
        ["python3", "dre.py"],
    ),
    (
        "o retrabalho volta a somar toda coluna, e nao so as de correcao (2b, 25/12)",
        "torneiras.py",
        '                if not eh_retrabalho(col):\n',
        '                if False:\n',
        ["python3", "dre.py"],
    ),
    (
        "a correcao de fotos deixa de contar como retrabalho (2b, 25/12)",
        "torneiras.py",
        'COLUNAS_RETRABALHO = ("CORREÇÕES/RETRABALHOS: 0 PONTOS", "CORREÇÃO DE FOTOS: 0 PONTOS")\n',
        'COLUNAS_RETRABALHO = ("CORREÇÕES/RETRABALHOS: 0 PONTOS",)\n',
        ["python3", "dre.py"],
    ),
    (
        "com_trabalho volta a mexer na lista do cache da DRE (2b, 25/12)",
        "torneiras.py",
        '    novas = [dict(t) for t in lista or []]\n',
        '    novas = list(lista or [])\n',
        ["python3", "torneiras.py"],
    ),
    (
        "o valor da hora da DRE volta a ter uma conta propria, diferente do holerite (2b, 25/12)",
        "folha_mes.py",
        '    return salario / (float(horas_do_mes_min) / 60) if salario and horas_do_mes_min else 0.0\n',
        '    return salario / (float(horas_do_mes_min) / 50) if salario and horas_do_mes_min else 0.0\n',
        ["python3", "folha_mes.py"],
    ),
    (
        "a leitura no clique volta a ler a ociosidade na chave errada (2b, 25/12)",
        "dre.py",
        '        ocio[ym] = {u: float((r or {}).get("ociosidade_min") or 0) for u, r in o.items()}\n',
        '        ocio[ym] = {u: float((r or {}).get("ocio_min") or 0) for u, r in o.items()}\n',
        ["python3", "dre.py"],
    ),
    (
        "o clique em Medir ociosidade e retrabalho volta a nao mudar nada na tela (2b, 25/12)",
        "dre.py",
        '    if st.session_state.get(_k_trab):\n        torn, torn_ant = _com_trabalho_medido(ano, m_ini, m_fim, torn, torn_ant)\n',
        '    if False:\n        torn, torn_ant = _com_trabalho_medido(ano, m_ini, m_fim, torn, torn_ant)\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "Estoque: o cursor deixa de voltar à barra entre bipes (defeito 1 do dono, 25/12)",
        "estoque_tela.py",
        "    if (i && !digitando) i.focus({preventScroll: true});\n",
        "    if (false) i.focus({preventScroll: true});\n",
        ["python3", "checar_jornadas.py", "saida"],
    ),
    (
        "Extratos: o Salvar da fila deixa de gravar a finalidade (jornadas, 25/12)",
        "extratos_tela.py",
        "    n, erro = _fv.salvar_varios(respostas, usuario_logado)\n",
        "    n, erro = len(respostas), \"\"\n",
        ["python3", "checar_jornadas.py", "extratos"],
    ),
    (
        "Anúncios: «Marcar só os ativos» deixa de marcar (jornadas, 25/12)",
        "anuncios_tela.py",
        "    marcar_so_ativos(st.session_state.get(\"anu_linhas\") or [], _mapa_ativos(), contas)\n",
        "    pass\n",
        ["python3", "checar_jornadas.py", "anuncios"],
    ),
    (
        "medidor: o token do login (_s) volta a ir para o registro da tela",
        "medidor_tela.py",
        "    partes = [str(v) for k, v in qp.items() if k not in FORA_DA_URL and str(v).strip()]\n",
        "    partes = [str(v) for k, v in qp.items() if str(v).strip()]\n",
        ["python3", "medidor_tela.py"],
    ),
    (
        "medidor: o começo da passada some do app.py (nada mais é medido)",
        "app.py",
        "    _med.inicio(st.session_state, st.query_params)\n",
        "    pass\n",
        ["python3", "medidor_tela.py"],
    ),
    (
        "medidor: toda passada vira «lenta» e a aba enche de ruído",
        "medidor_tela.py",
        "    if segundos is not None and segundos > LIMITE_S:\n",
        "    if segundos is not None and segundos >= 0:\n",
        ["python3", "medidor_tela.py"],
    ),
    (
        "um seletor de navegação volta a desmarcar no clique (d do Testador, 25/12)",
        "app.py",
        "        on_change=_repor_selecao,\n",
        "",
        ["python3", "checar_jornadas.py", "seletor"],
    ),
    (
        "Envios do dia: a ordem de separação deixa de respeitar o filtro (jornadas, 25/12)",
        "envios_do_dia_tela.py",
        "    evs, cad = _visiveis()\n    junto = (ss.get(\"ev_agrupar\") or AGRUPAR[0]) == \"Tudo junto\"\n    ss[\"ev_ordem\"]",
        "    evs, cad = (E.leitura().get(\"resultado\") or {}).get(\"envios\") or [], (E.leitura().get(\"resultado\") or {}).get(\"cadastro\") or {}\n    junto = (ss.get(\"ev_agrupar\") or AGRUPAR[0]) == \"Tudo junto\"\n    ss[\"ev_ordem\"]",
        ["python3", "checar_jornadas.py", "envios"],
    ),
    (
        "retrato: o login volta a ir ao arquivo no lugar do apelido (medidor, 25/12)",
        "retrato_diario.py",
        '        return (membros or {}).get(u) or "gestão"\n',
        '        return u or "gestão"\n',
        ["python3", "retrato_diario.py"],
    ),
    (
        "retrato: o bloco do medidor some do retrato (25/12)",
        "retrato_diario.py",
        '    for nome in ("vendas", "custo", "estoque", "anuncios", "placar", "gastos", "medidor_tela"):\n',
        '    for nome in ("vendas", "custo", "estoque", "anuncios", "placar", "gastos"):\n',
        ["python3", "retrato_diario.py"],
    ),
    (
        "retrato: o cron volta a criar a aba do medidor ao ler (25/12)",
        "retrato_diario.py",
        '        linhas = _sh.planilha().worksheet(_med.ABA).get_all_values()[1:]\n',
        '        linhas = _med._aba().get_all_values()[1:]\n',
        ["python3", "retrato_diario.py"],
    ),
    (
        "a aba de saldos volta a escrever o cabecalho ao nascer (uma escrita a mais no arrastar) (25/12)",
        "saldos.py",
        '        return planilha.add_worksheet(title=ABA_NOME, rows=2000, cols=len(COLUNAS))\n',
        '        _n = planilha.add_worksheet(title=ABA_NOME, rows=2000, cols=len(COLUNAS))\n        _n.append_row(COLUNAS, value_input_option="RAW")\n        return _n\n',
        ["python3", "saldos.py"],
    ),
    (
        "o ano anterior sem fonte volta a aparecer como R$ 0 na Tabela da DRE (fase 4, 25/12)",
        "dre.py",
        """                  f'{"—" if av is None else _r(abs(av) if custo else av)}</td>'\n""",
        """                  f'{_r(0) if av is None else _r(abs(av) if custo else av)}</td>'\n""",
        ["python3", "dre.py"],
    ),
    (
        "custo que subiu volta a sair verde na comparação da DRE (fase 4, 25/12)",
        "dre.py",
        '    melhor = (d < 0) if custo else (d > 0)\n',
        '    melhor = d > 0\n',
        ["python3", "dre.py"],
    ),
    (
        "o total do mês a mês deixa de ser a soma dos meses (fase 4, 25/12)",
        "dre.py",
        '        tot = _r2(sum(vals))\n',
        '        tot = _r2(vals[-1])\n',
        ["python3", "dre.py"],
    ),
    (
        "«Meses lado a lado» volta a abrir o funil de um mês só (fase 4, 25/12)",
        "dre.py",
        '    if aba == "Mês a mês" or (aba == "DRE detalhada" and modo == "Meses lado a lado"):\n',
        '    if aba == "Mês a mês":\n',
        ["python3", "checar_tela.py"],
    ),
    (
        "a regua volta a comparar a meta com a Receita bruta (FAT TOTAL), e nao com o FAT - DEV (fase 4, 25/12)",
        "dre.py",
        '    return {"real": _r2(v["fat"] - v["dev"]), "meta": None if meta is None else _r2(meta),\n',
        '    return {"real": _r2(v["fat"]), "meta": None if meta is None else _r2(meta),\n',
        ["python3", "dre.py"],
    ),
    (
        "o mes aberto volta a comparar meio mes com a meta do mes inteiro (fase 4, 25/12)",
        "dre.py",
        '        f = _fh.fracao_ate_o_dia(hoje.day) if aberto else 1.0\n',
        '        f = 1.0\n',
        ["python3", "dre.py"],
    ),
    (
        "mes de 2025 que falta volta a contar como zero na regua (fase 4, 25/12)",
        "dre.py",
        '        if not a:\n            anterior = None\n',
        '        if not a:\n            a = 0.0\n',
        ["python3", "dre.py"],
    ),
    (
        "a meta do mes volta a ter uma conta propria, diferente do grafico do Faturamento (fase 4, 25/12)",
        "visao_faturamento.py",
        '        return float((metas or {})["fat"][(int(mes) - 1) // 3]) / 3\n',
        '        return float((metas or {})["fat"][(int(mes) - 1) // 3]) / 3.5\n',
        ["python3", "dre.py"],
    ),
    (
        "Envios do dia: mudar a modalidade volta a deixar a ordem velha na tela (Testador, 25/12)",
        "envios_do_dia_tela.py",
        '    f2.radio("Modalidade", MODALIDADES, key="ev_mod", horizontal=True, on_change=_ao_mudar_filtro)\n',
        '    f2.radio("Modalidade", MODALIDADES, key="ev_mod", horizontal=True)\n',
        ["python3", "checar_jornadas.py", "envios"],
    ),
    (
        "Envios do dia: o Excel do filtro anterior volta a ficar pronto para salvar (Testador, 25/12)",
        "envios_do_dia_tela.py",
        '    for k in ("ev_ordem", "ev_xlsx", "ev_aviso"):\n',
        '    for k in ("ev_ordem", "ev_aviso"):\n',
        ["python3", "envios_do_dia_tela.py"],
    ),
    (
        "Envios do dia: nenhuma plataforma no filtro volta a mostrar todas (Testador, 25/12)",
        "envios_do_dia.py",
        '            if (plataformas is None or e["plataforma"] in plataformas)\n',
        '            if (not plataformas or e["plataforma"] in plataformas)\n',
        ["python3", "envios_do_dia.py"],
    ),
    # ── O bipe da Saída não espera a planilha (Triagem, 25/12) ──
    (
        'o bipe da Saída volta a gravar SÍNCRONO: a barra espera as três idas à rede antes do próximo bipe',
        "estoque_tela.py",
        [("    with _etapa(\"enfileirar\"):\n        E.enfileirar_movimentos(linhas)",
          "    with _etapa(\"enfileirar\"):\n        E.gravar_movimentos(linhas)")],
        None,
        ["python3", "estoque_tela.py"],
    ),
    (
        'o reenvio da fila deixa de conferir pelo id: a rede que cai DEPOIS de o Google gravar dobra a saída',
        "estoque.py",
        [("    if conferir:\n        ja = {str(x).strip() for x in a.col_values(",
          "    if False:\n        ja = {str(x).strip() for x in a.col_values(")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a fila deixa de reenviar: o bipe que falhou some (9 saídas para 10 bipes)',
        "estoque.py",
        [("            try:\n                esvaziar_fila()\n            except Exception as e:\n                with _TRAVA_FILA:\n",
          "            try:\n                esvaziar_fila()\n            except Exception as e:\n                with _TRAVA_FILA:\n                    _FILA.clear()\n")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        # As três defesas se cobrem quando a passada é curta (o duplo do
        # navegador grava síncrono, sem rede): uma sozinha fora continua 12 de
        # 12, medido. As três fora = o código de antes, e ele perdia 7 de 12.
        'bipe rápido na Saída: a barra volta a mudar de lugar, o bipe com o cursor na barra fica com o navegador e o próximo não espera a passada — bipes somem',
        "estoque_tela.py",
        [('    with st.container(key="est_sai_avisos"):\n', '    if True:\n'),
         ("      if (marca() === esperando.n && performance.now() - esperando.t < 20000) return;",
          "      if (false) return;"),
         ("      if (bipe) {\n        e.preventDefault(); e.stopPropagation();",
          "      if (bipe && document.activeElement !== barra) {\n        e.preventDefault(); e.stopPropagation();")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a escuta volta a tirar o bipe do campo de código: «Incluir outro código» esvazia, o quadro fecha e o Inventário confirma o anterior',
        "estoque_tela.py",
        [("    if (document.activeElement !== barra && eCodigo(document.activeElement)) { buf = ''; return; }\n", "")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a fila deixa de procurar o volume /dados e grava no /tmp, que o deploy leva',
        "estoque.py",
        [("    for pasta in (rascunho_dir, VOLUME_DO_RAILWAY):", "    for pasta in (rascunho_dir,):")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o cursor deixa de voltar à barra depois do bipe: a equipe tem de clicar na linha a cada produto',
        "estoque_tela.py",
        [("  try { window.parent.eval(FOCAR); } catch (err) {}", "  try { } catch (err) {}")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'carregar deixa de somar a fila: o bipe pendente some do saldo e do cartão até gravar',
        "estoque.py",
        [("            com_pendentes(com_anexadas(ABA_MOV, COL_MOV, m, lido_em)),",
          "            com_anexadas(ABA_MOV, COL_MOV, m, lido_em),")],
        None,
        ["python3", "estoque.py"],
    ),
    # ── Uma fila por processo (Subida, 26/12) ──
    (
        'a fila de um processo VIVO volta a ser adotada por outro: dois Studios (ou dois testes) comem o bipe um do outro',
        "estoque.py",
        [("            fd.close()                       # vivo: a fila é dele\n            continue\n", "            pass\n")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a fila volta a CRIAR o /dados que não existe, e os testes de um container sem volume dividem a pasta',
        "estoque.py",
        [("        if not _os.path.isdir(pasta):\n            return False\n", "        _os.makedirs(pasta, exist_ok=True)\n")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'a fila volta a ter UM nome para todos os processos: dois Studios no mesmo volume dividem e comem bipe',
        "estoque.py",
        [('        base = _os.path.join(pasta, f"{PREFIXO_FILA}{_os.getpid()}_{int(_time.time() * 1000)}")',
          '        base = _os.path.join(pasta, f"{PREFIXO_FILA}unica")')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o próximo bipe deixa de esperar a passada do anterior acabar: com a gravação lenta, 15 de 20 somem',
        "estoque_tela.py",
        [("      if (marca() === esperando.n && performance.now() - esperando.t < 20000) return;",
          "      if (false) return;")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        "jornadas: sob a mutação, o verificador volta a engolir falha que não é de tempo (26/12)",
        "checar_jornadas.py",
        '    return [f for f in falhas if "(limite" not in f]\n',
        '    return []\n',
        ["python3", "checar_jornadas.py", "envios"],
    ),
    # ── Clicar no já marcado não desmarca (Testador, 25/12) ──
    (
        'o modo do Estoque volta a desmarcar ao clicar no já marcado: a tela cai na Entrada e o próximo bipe vira ENTRADA',
        "estoque_tela.py",
        [("                                on_change=_clq.repor_selecao,\n                                args=(\"est_modo\",",
          "                                on_change=None,\n                                args=(\"est_modo\",")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a seção do Ponto volta a desmarcar ao clicar na já marcada',
        "relogio_ponto.py",
        [("                               on_change=_clq.repor_selecao,\n                               args=(\"ponto_aba\",",
          "                               args=(\"ponto_aba\",")],
        None,
        ["python3", "clique.py"],
    ),
    (
        "Estoque: clicar no modo já aceso volta a apagar a seleção (modo_ativo, 26/12)",
        "estoque_tela.py",
        '                                on_change=_clq.repor_selecao,\n                                args=("est_modo",',
        '                                args=("est_modo",',
        ["python3", "checar_jornadas.py", "modo_ativo"],
    ),
    (
        "Estoque: o bipe no «Incluir outro código de barras» volta a ir para a barra (jornada ean, 26/12)",
        "estoque_tela.py",
        "    if (document.activeElement !== barra && eCodigo(document.activeElement)) { buf = ''; return; }\n",
        "",
        ["python3", "checar_jornadas.py", "ean"],
    ),
    (
        "Estoque: a fila da Saída deixa de mandar à planilha — a jornada usa a fila de verdade (26/12)",
        "estoque.py",
        "    if valores:\n        a.append_rows(valores, value_input_option=\"RAW\")\n",
        "    if False:\n        a.append_rows(valores, value_input_option=\"RAW\")\n",
        ["python3", "checar_jornadas.py", "rajada"],
    ),
    (
        'o reenvio volta a NÃO registrar a linha que a planilha já tinha: depois de um timeout, o bipe some do saldo por 2 min e a pessoa bipa de novo',
        "estoque.py",
        [("    if todas:\n        _registrar_anexadas(aba, cab, cols,\n                            [[str(l.get(c, \"\")) for c in cab] for l in todas], instante)",
          "    if valores:\n        _registrar_anexadas(aba, cab, cols, valores, instante)")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'jornada fila_timeout: o reenvio volta a NÃO registrar a linha que a planilha já tinha — o saldo da tela volta de 23 para 24 (27/12)',
        "estoque.py",
        [('    if todas:\n        _registrar_anexadas(aba, cab, cols,\n                            [[str(l.get(c, "")) for c in cab] for l in todas], instante)', '    if valores:\n        _registrar_anexadas(aba, cab, cols, valores, instante)')],
        None,
        ["python3", "checar_jornadas.py", "fila_timeout"],
    ),
    (
        'a triagem volta a apagar o cache do Studio inteiro (st.cache_data.clear) em vez de só o dela (28/12)',
        "triagem.py",
        [("                carregar_triagens.clear()\n", "                st.cache_data.clear()\n")],
        None,
        ["python3", "caches.py"],
    ),
    (
        'limpar_metas esquece o dre: o acordo de ociosidade grava e o DRE segue com o número velho (28/12)',
        "caches.py",
        [('    ("dre", "trabalho_do_periodo"),\n', "")],
        None,
        ["python3", "caches.py"],
    ),
    (
        'limpar_metas deixa de esvaziar os dicionários de cache do placar_core (28/12)',
        "caches.py",
        [('                elif k.endswith("_cache") and isinstance(v, dict):\n                    v.clear()\n                    n += 1\n', "")],
        None,
        ["python3", "caches.py"],
    ),
    (
        'para_ler deixa de guardar a aba: toda leitura vencida volta a pagar o worksheet() (28/12)',
        "sheets.py",
        [("            and t - e[0] < TTL_ABA_LEITURA_S):\n        return e[1]\n", "            and False):\n        return e[1]\n")],
        None,
        ["python3", "sheets.py"],
    ),
    (
        'a aba guardada de um cenario (outra planilha) volta a vazar para o seguinte (28/12)',
        "sheets.py",
        [("e[2] is abrir and e[3] is planilha", "e[2] is abrir")],
        None,
        ["python3", "sheets.py"],
    ),
    (
        'para_ler volta a chamar planilha() e o auto-teste chega a planilha de verdade (28/12)',
        "sheets.py",
        [("    chave = f\"{getattr(abrir, '__module__', '')}", "    planilha()\n    chave = f\"{getattr(abrir, '__module__', '')}")],
        None,
        ["python3", "checar_autoteste.py"],
    ),
    # ── 29/12: A PRÉ-LEITURA (o clique lê a cópia; a cópia se renova atrás) ──
    (
        'gravação no meio da renovação de fundo: a cópia velha volta a ficar limpa e quem gravou não vê o que gravou (29/12)',
        "pre_leitura.py",
        [('                    "sujo": geracao != self._geracao}', '                    "sujo": False}')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'a renovação que volta vazia (leitor engoliu o erro) volta a apagar a cópia cheia (29/12)',
        "pre_leitura.py",
        [("            if fundo and e is not None and _vazio(v)", "            if False and e is not None and _vazio(v)")],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'com a renovação ligada, o clique volta a esperar a rede quando o prazo vence (29/12)',
        "pre_leitura.py",
        [('        return renovando() and agora - e["usado_em"] < QUENTE_S', "        return False")],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'dois cliques na leitura sem cópia voltam a ir os dois à rede (29/12)',
        "pre_leitura.py",
        [("            e = self._entradas.get(ch)\n            if e is not None and self._serve(e, _agora()):\n",
          "            e = None\n            if e is not None and self._serve(e, _agora()):\n")],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'o aquecimento do deploy volta a segurar o clique de outra aba atrás dele (29/12)',
        "pre_leitura.py",
        [("            trava = self._travas.setdefault(ch, threading.Lock())\n        with trava:\n",
          "            trava = self._travas.setdefault(ch, threading.Lock())\n        with _TRAVA:\n")],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'a renovação que falhou (429) volta a tentar a cada volta, sem esperar (29/12)',
        "pre_leitura.py",
        [('            if agora < e.get("tentar_em", 0.0):\n                continue', '            if False:\n                continue')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'um leitor da planilha volta ao st.cache_data sem a cópia (29/12)',
        "saldos.py",
        [('@__import__("pre_leitura").copia(300)\ndef carregar(', "@st.cache_data(ttl=300)\ndef carregar(")],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'o app.py deixa de ligar a renovação antes do st.stop() (29/12)',
        "app.py",
        [("    _pre_ligar.ligar()\n", "    pass\n")],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'o Procfile volta a subir o Studio direto pelo streamlit run (a pré-leitura só nasce na 1ª sessão) (30/12)',
        "Procfile",
        [('TV_WORKER=1 python servidor.py app.py ', 'TV_WORKER=1 streamlit run app.py ')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'o servidor deixa de ligar a pré-leitura no boot (30/12)',
        "servidor.py",
        [('    ("pre_leitura", "ligar"),\n', '')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'o servidor deixa de ligar a vigia do estoque no boot (30/12)',
        "servidor.py",
        [('    ("estoque", "vigiar_fila"),\n', '')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'o servidor passa a vez ao streamlit sem ligar as threads (30/12)',
        "servidor.py",
        [('    ligar_threads()\n', '    pass\n')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'o servidor: uma thread que quebra no boot volta a derrubar as outras (30/12)',
        "servidor.py",
        [("        except Exception as e:\n", "        except KeyError as e:\n")],
        None,
        ["python3", "servidor.py", "--autoteste"],
    ),
    (
        'o servidor volta a ligar as threads antes do runtime do Streamlit (config sem as flags) (30/12)',
        "servidor.py",
        [('        while not _rt.exists() and time.time() - t0 < ESPERA_RUNTIME_S:\n            time.sleep(0.2)\n', '        pass\n')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'pré-leitura: o log do aquecimento volta a não dizer o erro da 1ª leitura (30/12)',
        "pre_leitura.py",
        [('            self.erro_aquecer = f"{type(ex).__name__}: {str(ex)[:120]}"\n', '            self.erro_aquecer = ""\n')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'pré-leitura: o log do aquecimento volta a não dizer o erro da renovação (30/12)',
        "pre_leitura.py",
        [('                    self.erro_aquecer = (self._entradas.get(ch) or {}).get("erro", "")\n', '                    pass\n')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'pré-leitura: o aquecimento volta a não escrever no log (30/12)',
        "pre_leitura.py",
        [('    _log(f"aqueceu {n} de', '    (f"aqueceu {n} de')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'pré-leitura: a 1ª falha de uma cópia volta a não chegar ao log (30/12)',
        "pre_leitura.py",
        [('        if e["falhas"] == 1:\n', '        if False:\n')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'pré-leitura: renovação que falha no aquecimento volta a contar como aquecida (30/12)',
        "pre_leitura.py",
        [('                ok = self._renovar(ch, e)\n', '                ok = self._renovar(ch, e) or True\n')],
        None,
        ["python3", "pre_leitura.py"],
    ),
    (
        'limpar Metas volta a não sujar a cópia renovada (29/12)',
        "caches.py",
        [('    return (type(obj).__name__ in ("CachedFunc", "Copia")', '    return (type(obj).__name__ in ("CachedFunc",)')],
        None,
        ["python3", "caches.py"],
    ),
    (
        'o checar_impacto volta a dar o decorador trocado ao def de cima (29/12)',
        "checar_impacto.py",
        [('        if mais and all(l.startswith("@") for l in mais):', "        if False:")],
        None,
        ["python3", "checar_impacto.py", "--autoteste"],
    ),
    (
        'o leitor dos saldos volta a abrir a aba a cada leitura em vez de para_ler (28/12)',
        "saldos.py",
        [('return _normalizar(__import__("sheets").para_ler(_aba).get_all_records())', "return _normalizar(_aba().get_all_records())")],
        None,
        ["python3", "sheets.py"],
    ),
    (
        'a vigia deixa de adotar: a fila de um Studio que caiu espera alguém abrir o Estoque',
        "estoque.py",
        [("                    _FILA_ESTADO[\"adotou_em\"] = 0.0\n                    retomar_fila()\n", "                    pass\n")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'o servidor do Studio deixa de ligar a vigia da fila do estoque',
        "app.py",
        [("    _est_vigia.vigiar_fila()\n", "    pass\n")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'procurar fila órfã volta a CRIAR a fila de quem só lê: um trinco por processo de teste, 573 no /dados num dia',
        "estoque.py",
        [('                meu = _FILA_ESTADO.get("arquivo") or ""', '                meu = _arquivo_fila()')],
        None,
        ["python3", "estoque.py"],
    ),
    (
        "checar_jornadas: o tempo do bipe volta a contar a digitação do leitor, e a Entrada derruba o lote por 0,13 s que não são do Studio (29/12)",
        "checar_jornadas.py",
        [("    total = t_fim - t_enter\n", "    total = t_fim - t0\n")],
        None,
        ["python3", "checar_jornadas.py", "seletor"],
    ),
    (
        "para_ler (29/12): o custo_fixo volta a abrir a aba a cada leitura vencida (worksheet + cabeçalho = 2 idas ao Google)",
        "custo_fixo.py",
        [('__import__("sheets").para_ler(_aba, aba_nome)', "_aba(aba_nome)")],
        None,
        ["python3", "sheets.py"],
    ),
    (
        "para_ler (29/12): a guarda volta a ver só o _aba SEM argumento (a de 28/12), e o _abrir(nome, colunas) passa",
        "sheets.py",
        [("                abridores.add(n.name)\n", "                abridores.add(n.name) if not n.args.args else None\n")],
        None,
        ["python3", "sheets.py"],
    ),
    (
        "para_ler (29/12): a chave esquece os argumentos, e o _aba(\"B\") devolve a aba A",
        "sheets.py",
        [('        chave += "|" + repr(args)\n', '        chave += ""\n')],
        None,
        ["python3", "sheets.py"],
    ),
    (
        "conferir: o checar_jornadas volta a medir tempo na fase paralela (27/12)",
        "conferir.py",
        'SOZINHOS = ("checar_jornadas.py",)\n',
        'SOZINHOS = ()\n',
        ["python3", "conferir.py", "--autoteste"],
    ),
    (
        "conferir: dentro da mutação o checar_jornadas volta a rodar à parte e a pré-checagem estoura 600 s (27/12)",
        "conferir.py",
        "    if mutando:\n        return list(vs), []\n",
        "",
        ["python3", "conferir.py", "--autoteste"],
    ),
    (
        'o fim da passada deixa de fechar o cronômetro do bipe: o log de produção fica sem BIPE_TEMPO',
        "cronometro.py",
        [("            et.fechar_cronometro(t0)\n", "            pass\n")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a página deixa de marcar o bipe como desta passada: a linha BIPE_TEMPO nunca sai',
        "estoque_tela.py",
        [("def pagina(usuario_logado=None):\n    _crono_na_pagina()\n", "def pagina(usuario_logado=None):\n")],
        None,
        ["python3", "estoque_tela.py"],
    ),
    (
        'o _navegar deixa de medir a página: a linha PASSADA sai com pagina=0ms (log de produção, 29/12)',
        "app.py",
        [("        cronometro.medir_pagina(paginas[escolhido])", "        paginas[escolhido]()")],
        None,
        ["python3", "cronometro.py"],
    ),
    (
        'a página volta a ser somada SÓ por quem chamou, e Gestão › Operacional sai com pagina=0ms no navegador (29/12)',
        "cronometro.py",
        [("        if prof == 0:\n            ss[CHAVE_PAGINA]", "        if prof < 0:\n            ss[CHAVE_PAGINA]")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'a passada cortada por st.rerun() volta a deixar a página dela para a seguinte (29/12)',
        "cronometro.py",
        [("    st.session_state[CHAVE_PAGINA] = 0.0\n    st.session_state[CHAVE_PROFUNDIDADE] = 0\n",
          "    st.session_state[CHAVE_PROFUNDIDADE] = 0\n")],
        None,
        ["python3", "cronometro.py"],
    ),
    (
        'a passada do Studio deixa de escrever a linha PASSADA no log: o mapa da lentidão some',
        "cronometro.py",
        [("    print(linha, flush=True)\n    return linha\n", "    return linha\n")],
        None,
        ["python3", "cronometro.py"],
    ),
    # ── Devoluções: a tabela do mês e o pyarrow (log de produção, 28/12) ──
    (
        'a leitura da aba do Studio volta crua: NF e pedido numéricos chegam como int e a tabela do mês cai',
        "devolucoes.py",
        [('    return [normalizar({c: r.get(c, "") for c in COLUNAS}) for r in registros',
          '    return [{c: r.get(c, "") for c in COLUNAS} for r in registros')],
        None,
        ["python3", "devolucoes_tela.py"],
    ),
    (
        'a tabela do mês volta a pôr o valor cru na coluna de texto: int ao lado de texto e ArrowTypeError',
        "devolucoes_tela.py",
        [('                r[TITULOS[c]] = "" if v is None else str(v)', '                r[TITULOS[c]] = v')],
        None,
        ["python3", "devolucoes_tela.py"],
    ),
    # ── 28/12: A PÁGINA DEMANDAS ────────────────────────────────────────
    (
        'a página Demandas volta a ir ao GitHub a cada tecla (sem o cache de 5 min) (28/12)',
        'demandas_tela.py',
        '        dados, motivo, lido_em = _ler_com_cache()\n',
        '        dados, motivo = D.ler()\n        lido_em = None\n',
        ['python3', 'demandas.py'],
    ),
    (
        'o cache da página Demandas perde o ttl e a Fila congela (28/12)',
        'demandas_tela.py',
        '@st.cache_data(ttl=CACHE_S, show_spinner=False)\n',
        '@st.cache_data(show_spinner=False)\n',
        ['python3', 'demandas.py'],
    ),
    (
        'o cache da página Demandas volta a 5 min, e o dono olha a Fila velha (30/12: «na hora»)',
        'demandas_tela.py',
        'CACHE_S = 60\n',
        'CACHE_S = 300\n',
        ['python3', 'demandas.py'],
    ),
    (
        'o motivo de falha da Fila volta a ecoar o que o GitHub respondeu (token junto) (28/12)',
        'demandas.py',
        '        return None, f"O GitHub recusou a chave do retrato ({st})."\n',
        '        return None, f"O GitHub recusou a chave do retrato ({st}): {corpo!r}"\n',
        ['python3', 'demandas.py'],
    ),
    (
        'o texto da Fila volta a entrar cru no HTML da página Demandas (28/12)',
        'demandas.py',
        '_e = html.escape\n',
        '_e = str\n',
        ['python3', 'demandas.py'],
    ),
    (
        '«Ver todos» some e o «Parado com você» esconde os outros 16 (28/12)',
        'demandas.py',
        '    if resto:\n        h += (f\'<details class="dem-ver-todos">',
        '    if False:\n        h += (f\'<details class="dem-ver-todos">',
        ['python3', 'demandas.py'],
    ),
    (
        'a linha das Demandas volta a nascer aberta, e a seta ▸ passa a fechar (28/12)',
        'demandas.py',
        '            \'<details class="dem-linha" style="border-bottom:1px solid rgba(128,128,128,.2);padding:6px 0">\'\n',
        '            \'<details open class="dem-linha" style="border-bottom:1px solid rgba(128,128,128,.2);padding:6px 0">\'\n',
        ['python3', 'checar_navegador.py'],
    ),
    (
        'o «Parado com você» volta a contar só a Tabela, e as «A classificar» somem (28/12)',
        'demandas.py',
        '    parado = [l for l in linhas if trava_no_dono(l)]\n',
        '    parado = [l for l in linhas if trava_no_dono(l) and l["tabela"] in TABELAS_CARTAO]\n',
        ['python3', 'demandas.py'],
    ),
    (
        'a vigia volta a nascer DEPOIS do login: com só a TV aberta depois de um deploy, a fila órfã espera alguém entrar',
        "app.py",
        [("    import estoque as _est_vigia\n    _est_vigia.vigiar_fila()\n", "    pass\n"),
         ("_plan.aviso_ambiente()\n", "_plan.aviso_ambiente()\nimport estoque as _est_vigia\n_est_vigia.vigiar_fila()\n")],
        None,
        ["python3", "estoque.py"],
    ),
    (
        'Promoções: o link salvo «aba_op=🏷️ Promoções ML» volta a cair na primeira aba (30/12)',
        "gestao.py",
        [('    st.markdown("## 📦 Operacional")\n    _aba_op_renomeada()\n',
          '    st.markdown("## 📦 Operacional")\n')],
        None,
        ["python3", "promocoes_tela.py", "--autoteste"],
    ),
    (
        'Promoções › Shopee: a leitura das promoções volta a ler pedidos e ads (30/12)',
        "shopee_tela.py",
        [('    return {"promocoes": S.promocoes(credencial, "ongoing", ida)}',
          '    return {**ler_loja(credencial, de, ate, ida), "promocoes": S.promocoes(credencial, "ongoing", ida)}')],
        None,
        ["python3", "shopee_tela.py"],
    ),
    (
        'Promoções: o seletor deixa de trocar a plataforma (sempre o ML) (30/12)',
        "promocoes_tela.py",
        [('    modulo, funcao = PLATAFORMAS[esc]',
          '    modulo, funcao = PLATAFORMAS["Mercado Livre"]')],
        None,
        ["python3", "promocoes_tela.py", "--autoteste"],
    ),
    (
        'Promoções: clicar na plataforma já escolhida volta a desmarcar e cair no ML (navegador, 30/12)',
        "promocoes_tela.py",
        [('                               on_change=clique.repor_selecao, args=("promo_plat", ss[CHAVE]),',
          '                               args=("promo_plat", ss[CHAVE]),')],
        None,
        ["python3", "clique.py"],
    ),
    (
        'Troca de tela: o _navegar volta a deixar o resto da tela anterior à vista (30/12)',
        "app.py",
        [('        if _trocou:\n            import clique as _clq_nav\n',
          '        if False:\n            import clique as _clq_nav\n')],
        None,
        ["python3", "clique.py"],
    ),
    (
        'Shopee: as promoções voltam a ser desenhadas na aba 🛍️ Shopee (30/12)',
        "shopee_tela.py",
        [('    st.caption("As promoções e os cupons das duas lojas estão em 🏷️ Promoções › Shopee.")\n',
          '    st.caption("Promoções em andamento: 0")\n')],
        None,
        ["python3", "checar_tela.py"],
    ),
    (
        'Troca de tela: a regra só apaga o resto em vez de esconder (navegador, 30/12)',
        "clique.py",
        [("                  '{display:none}</style>')", "                  '{opacity:.33}</style>')")],
        None,
        ["python3", "checar_navegador.py"],
    ),
    (
        'Reativacao: a confirmacao do «Programar os sem data» volta a nascer depois da lista, fora da tela (30/12)',
        "anuncios_tela.py",
        [('        if armado and armado[0] == "sem_data":\n'
          '            # A confirmação nasce NO LUGAR do bloco',
          '        if False:\n'
          '            # A confirmação nasce NO LUGAR do bloco')],
        None,
        ["python3", "anuncios_tela.py"],
    ),
    (
        'Reativacao: com o filtro vazio, o armado volta a ficar escondido sem «Voltar» (30/12)',
        "anuncios_tela.py",
        [('            st.caption("Nada no filtro.")\n'
          '            if armado:                   # armado nunca fica escondido sem «Voltar»\n',
          '            st.caption("Nada no filtro.")\n'
          '            if False:\n')],
        None,
        ["python3", "anuncios_tela.py"],
    ),

    (
        'DSR 2027: o domingo automático volta a descontar no dia de atestado aprovado (30/12)',
        "folha_mes.py",
        [('            if _ab.dia_abonado(dia, username, abonos_lista) or _ab.dia_coletivo(dia, abonos_lista):\n',
          '            if _ab.dia_coletivo(dia, abonos_lista):\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'DSR 2027: o domingo automático volta a descontar no dia em que o escritório inteiro parou (30/12)',
        "folha_mes.py",
        [('            if _ab.dia_abonado(dia, username, abonos_lista) or _ab.dia_coletivo(dia, abonos_lista):\n',
          '            if _ab.dia_abonado(dia, username, abonos_lista):\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'DSR 2027: o automático alcança dezembro/2026 — a régua de um mês que passou muda (30/12)',
        "folha_mes.py",
        [('            if not domingo_automatico(d) or d in _n:\n', '            if d in _n:\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'DSR 2027: o automático some — a falta de 2027 volta a depender da marca (30/12)',
        "folha_mes.py",
        [('            fora.add(d)\n    return sorted(fora)\n', '            pass\n    return sorted(fora)\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'DSR 2027: a desmarcada do dono volta a descontar (30/12)',
        "folha_mes.py",
        [('            if not domingo_automatico(d) or d in _n:\n', '            if not domingo_automatico(d):\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'DSR 2027: sem ler os abonos, o automático desconta às cegas (30/12)',
        "folha_mes.py",
        [('            _ab_lido[0] = _ab.carregar() or False\n', '            _ab_lido[0] = _ab.carregar() or []\n'),
         ('        return _ab_lido[0] or None\n', '        return _ab_lido[0] if _ab_lido[0] is not False else []\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'dia_coletivo: a meia parada da equipe volta a contar como dia sem expediente (30/12)',
        "abonos.py",
        [('                and (a["tipo"] == TIPO_PERIODO or (a["inicio"], a["fim"]) == DIA_INTEIRO)):\n',
          '                ):\n')],
        None,
        ["python3", "abonos.py"],
    ),
    (
        'DSR 2027: a caixa desmarcada na tela deixa de gravar o «não desconta» (30/12)',
        "folha_tela.py",
        [('        if not m and _fm.domingo_automatico(dt):\n', '        if False:\n')],
        None,
        ["python3", "folha_tela.py"],
    ),
    (
        'DSR 2027: a aba antiga de 5 colunas deixa de ganhar a coluna «descontar» (30/12)',
        "folha_mes.py",
        [('        a.add_cols(len(COLUNAS_DOMINGO) - a.col_count)\n', '        pass\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'DSR 2027: sem os abonos, a aba do dono deixa de avisar que o domingo automático não foi descontado (30/12)',
        "folha_tela.py",
        [('            st.warning(_av)\n', '            pass\n')],
        None,
        ["python3", "checar_tela.py"],
    ),
    # ── 30/12: OCIOSIDADE 2027 — O BALDE UNICO (60 min/dia, MAXX 30) ──────
    (
        '2027: as tolerancias de 10/5 voltam a valer depois de 01/01 (30/12)',
        'placar_core.py',
        '    if balde_unico(dia):\n        return 0, 0\n',
        '    if False:\n        return 0, 0\n',
        ['python3', 'relogio_ponto.py'],
    ),
    (
        '2027: a conta do mes volta a medir o dia com as tolerancias de 2026 (30/12)',
        'relogio_ponto.py',
        '                _o, _det = _pc.ociosidade_do_dia(_jans, ativos,\n                                                 *_pc.gracas_do_dia(_data))\n',
        '                _o, _det = _pc.ociosidade_do_dia(_jans, ativos)\n',
        ['python3', 'relogio_ponto.py'],
    ),
    (
        '2027: o aviso do Trello volta a medir o dia com as tolerancias de 2026 (30/12)',
        'alertas_trello.py',
        '                ocio_hoje[u] = _pc.ociosidade_do_dia(\n                    jan, ativos.get(u) or [], *_pc.gracas_do_dia(agora))[0]\n',
        '                ocio_hoje[u] = _pc.ociosidade_do_dia(\n                    jan, ativos.get(u) or [])[0]\n',
        ['python3', 'alertas_trello.py'],
    ),
    (
        '2027: a MAXX volta a ter o mesmo balde da Normal (30/12)',
        'placar_core.py',
        '    return float(folga_min) / 2.0 if balde_unico(dia) else float(folga_min)\n',
        '    return float(folga_min)\n',
        ['python3', 'relogio_ponto.py'],
    ),
    (
        '2027: o criterio MAXX volta a julgar a ociosidade da Normal (30/12)',
        'analise_metas.py',
        '                                        chave_ocio="ocio_maxx")\n',
        '                                        chave_ocio="ocio")\n',
        ['python3', 'analise_metas.py'],
    ),
    (
        '2027: a apuracao volta a perder a ociosidade da MAXX (30/12)',
        'analise_metas.py',
        '                    _ocio[u]["ocio_maxx"] += o.get("ociosidade_maxx_min",\n',
        '                    _ocio[u]["ocio_maxx"] += o.get("ociosidade_min",\n',
        ['python3', 'analise_metas.py'],
    ),
    (
        '2027: o aviso da tela volta a publicar o tempo parado do dia (30/12)',
        'meu_desempenho.py',
        '            "⚠️ **Ociosidade detectada e sendo contabilizada!!!** Nenhum "\n',
        '            f"⚠️ **Ociosidade detectada e sendo contabilizada!!!** {_hm(usados)} parado. Nenhum "\n',
        ['python3', 'meu_desempenho.py'],
    ),
    (
        '2027: o painel volta a escrever as tolerancias em minutos (30/12)',
        'explicacao_metas.py',
        '         "Todo minuto parado conta, desde o primeiro: ao chegar, a cada troca "\n',
        '         "Você tem 10 min ao chegar, 5 min a cada troca "\n',
        ['python3', 'explicacao_metas.py'],
    ),
    (
        '2027: o card de ociosidade da equipe volta a dizer quanto resta (30/12)',
        'analise_metas.py',
        '                texto_meta_ociosidade(pct_ocio, limite)\n',
        '                texto_meta_ociosidade(pct_ocio, limite) + f" · restam {_fmt_hm(_ocio_min)}"\n',
        ['python3', 'analise_metas.py'],
    ),
    (
        '2027: o aviso do Trello volta a trazer minutos (30/12)',
        'alertas_trello.py',
        '                              "Nenhum cartão seu está EM ANDAMENTO.")})\n',
        '                              f"Nenhum cartão seu está EM ANDAMENTO há {espera} min.")})\n',
        ['python3', 'alertas_trello.py'],
    ),
    (
        '2027: a ficha do trecho volta a mostrar quanto ele durou (30/12)',
        'analise_metas.py',
        '        f\'{b["ini"]} → {b["fim"]}</div>\']\n',
        '        f\'{b["ini"]} → {b["fim"]} · {_fmt_hm(b["minutos"])}</div>\']\n',
        ['python3', 'analise_metas.py'],
    ),
    (
        '2027: as acoes de compensacao voltam a dizer quanto tempo parado ainda cabe (30/12)',
        'meu_desempenho.py',
        '                _am.texto_meta_ociosidade(_pct_o, teto_pc) + ". Mantenha um "\n',
        '                _am.texto_meta_ociosidade(_pct_o, teto_pc) + f" ainda cabem {_hm(parado)}. Mantenha um "\n',
        ['python3', 'meu_desempenho.py'],
    ),
    # ── 30/12: O RECESSO SAI DO CALENDARIO DA META (a folha segura) ──────
    (
        'recesso: o pedido de UMA pessoa volta a tirar o dia do calendario de todos (30/12)',
        'abonos.py',
        '        if (a.get("status") != APROVADO or a.get("tipo") != TIPO_PERIODO\n                or str(a.get("user") or "").strip() != TODOS):\n',
        '        if (a.get("status") != APROVADO or a.get("tipo") != TIPO_PERIODO):\n',
        ['python3', 'placar_core.py'],
    ),
    (
        'recesso: o pedido pendente volta a tirar o dia do calendario (30/12)',
        'abonos.py',
        '        if (a.get("status") != APROVADO or a.get("tipo") != TIPO_PERIODO\n',
        '        if (a.get("tipo") != TIPO_PERIODO\n',
        ['python3', 'placar_core.py'],
    ),
    (
        'recesso: o calendario volta a ignorar o recesso coletivo (30/12)',
        'placar_core.py',
        '    return not (conta_recesso and data in dias_de_recesso())\n',
        '    return True\n',
        ['python3', 'placar_core.py'],
    ),
    (
        'recesso: dia de recesso volta a ser ponto pendente da meta (30/12)',
        'relogio_ponto.py',
        '            _util = _util_cal and not _recesso\n',
        '            _util = _util_cal\n',
        ['python3', 'relogio_ponto.py'],
    ),
    (
        'recesso: a folha deixa de segurar a pendencia do recesso (30/12)',
        'relogio_ponto.py',
        '            _pend_folha = (pendencia_do_dia(reg, _hoje_iso, _util_cal)\n                           if _recesso else _pend)\n',
        '            _pend_folha = _pend\n',
        ['python3', 'relogio_ponto.py'],
    ),
    (
        'recesso: a folha passa a tirar o recesso antes de o dono decidir (30/12)',
        'folha_mes.py',
        '        n += bool(_pc.eh_dia_util(d, conta_recesso=False))\n',
        '        n += bool(_pc.eh_dia_util(d))\n',
        ['python3', 'folha_mes.py'],
    ),
    # ── PRÉ-LEITURA DO TRELLO (Analista, 30/12: Apuração do mês, 78,8 s) ──
    (
        'o clique no meio do aquecimento volta a abrir uma 2ª leitura de 120 dias do Trello (sem a trava)',
        'placar_core.py',
        '    with _TRAVA_CRU:\n        # Quem esperou a trava',
        '    if True:\n        # Quem esperou a trava',
        ['python3', 'placar_core.py'],
    ),
    (
        'a pré-leitura volta a não aquecer as ações do Trello no boot e às 6h (o clique paga ~100 s)',
        'pre_leitura.py',
        '                        aquecer_extras()     # thread própria: não segura o laço\n',
        '',
        ['python3', 'pre_leitura.py'],
    ),
    (
        'deploy: o processo novo volta a não carregar a base guardada e relê 120 dias do Trello no clique',
        'placar_core.py',
        '        base = _carregar_de_fora()\n',
        '        base = None\n',
        ['python3', 'placar_core.py'],
    ),
    (
        'a leitura completa das 6h volta para dentro do primeiro clique do dia (~100 s)',
        'placar_core.py',
        '        _completa_em_fundo(base["desde"], _paginas_para(base["desde"]))\n',
        '        return None, "leitura completa das 6h"\n',
        ['python3', 'placar_core.py'],
    ),
    (
        'a base guardada volta a criar um arquivo novo a cada gravação (o Drive acumula cópias)',
        'base_guardada.py',
        '        fid = _achar(G, nome)\n        svc = G.service()\n',
        '        fid = None\n        svc = G.service()\n',
        ['python3', 'base_guardada.py'],
    ),
    (
        'as consultas filtradas do Trello voltam a ir à rede cada uma por si (etiquetas, movimento, criação)',
        'placar_core.py',
        '    derivado = _filtrado_do_cru(desde_iso, filtro, campos, _sem_filtro)\n',
        '    derivado = None\n',
        ['python3', 'placar_core.py'],
    ),
    (
        'as cópias da pré-leitura voltam a nascer vazias depois do deploy (o laço não carrega as de fora)',
        'pre_leitura.py',
        '                        carregar_de_fora()\n',
        '',
        ['python3', 'pre_leitura.py'],
    ),
    (
        'o pickle das cópias de fora volta a ser aberto sem conferir a assinatura',
        'pre_leitura.py',
        '    if not hmac.compare_digest(assinatura, hmac.new(chave, corpo, hashlib.sha256).digest()):\n        return None\n',
        '',
        ['python3', 'pre_leitura.py'],
    ),
    (
        'o quadro do Trello volta a ser cache de 30 s no clique (4 GETs a cada meio minuto, zera no deploy)',
        'placar_core.py',
        '@_pre_leitura.copia(30)\ndef _buscar_board():\n',
        'def _buscar_board():\n',
        ['python3', 'placar_core.py'],
    ),
    (
        # 30/12: o faturamento do mes era cache de modulo de 5 min; vencido, o
        # clique pagava dezenas de paginas do Bling, e o deploy o zerava.
        "o faturamento do Bling deixa de ser copia da pre-leitura",
        "bling_api.py",
        "@_pre_leitura.copia(300)\ndef _faturamento_lido(",
        "def _faturamento_lido(",
        ["python3", "bling_api.py"],
    ),
    (
        # Sem o raise, a renovacao que falha grava um mes zerado por cima do bom.
        "a renovacao do faturamento que falha volta a trocar o mes bom por vazio",
        "bling_api.py",
        "    if erro and not lista:\n        raise RuntimeError(erro)\n    resumo = somar_pedidos(lista, ids)",
        "    resumo = somar_pedidos(lista, ids)",
        ["python3", "bling_api.py"],
    ),
    (
        "a planilha do Faturamento volta a ser cache de clique (zera no deploy)",
        "visao_faturamento.py",
        "@_pre_leitura.copia(600)\ndef _planilha_lida():",
        "def _planilha_lida():",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "a renovacao da planilha do Faturamento com o Excel fora volta a apagar a copia boa",
        "visao_faturamento.py",
        "    if avisos and not fora[\"base\"] and not fora[\"consolidado\"]:\n        raise _FalhaPlanilha(fora, avisos)\n",
        "",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "os pedidos do Bling do Faturamento voltam a ser cache de clique (zera no deploy)",
        "visao_faturamento.py",
        "@_pre_leitura.copia(1800)\ndef _pedidos_da_conta(",
        "def _pedidos_da_conta(",
        ["python3", "visao_faturamento.py"],
    ),
    (
        "o mapa das etiquetas volta a ser lido so no 1o clique depois do deploy",
        "placar_core.py",
        "    try:\n        mapa_labels()\n    except Exception:\n        pass\n    d = _desde_padrao()",
        "    d = _desde_padrao()",
        ["python3", "placar_core.py"],
    ),
    (
        "o Excel da Visao Geral volta a ser cache de clique (zera no deploy)",
        "visao_geral.py",
        "@_pre_leitura.copia(600)\ndef _planilha_lida():",
        "def _planilha_lida():",
        ["python3", "visao_geral.py"],
    ),
    (
        "a renovacao do Excel da Visao Geral com o OneDrive fora volta a apagar a copia boa",
        "visao_geral.py",
        "    if avisos and not any(fora.values()):\n        raise _FalhaPlanilha(fora, avisos)\n",
        "",
        ["python3", "visao_geral.py"],
    ),
    (
        # Operacional, 30/12: clique e thread liam a mesma aba ao mesmo tempo.
        "a renovacao volta a ler a chave que o clique ja esta lendo",
        "pre_leitura.py",
        "        if not trava.acquire(blocking=False):\n            return None\n",
        "        if not trava.acquire(blocking=False):\n            trava.acquire()\n",
        ["python3", "pre_leitura.py"],
    ),
    # ── SAÚDE DAS INTEGRAÇÕES (Suporte, 30/12) ────────────────────────────
    (
        'a faixa das integrações volta a calar a validade: certificado vencendo em 20 dias não aparece',
        'saude_integracoes.py',
        '        elif v is not None and (v - hoje).days <= AVISAR_DIAS:\n',
        '        elif v is not None and False:\n',
        ['python3', 'saude_integracoes.py'],
    ),
    (
        'a conferência volta a parar na primeira integração que explode, e as outras somem da faixa',
        'saude_integracoes.py',
        '        try:\n            itens += fn(fontes[chave])\n        except Exception as e:\n'
        '            # Uma integração que explode NÃO apaga as outras da faixa.\n'
        '            itens.append(_item(chave.upper(), False, f"{type(e).__name__}: {str(e)[:120]}"))\n',
        '        itens += fn(fontes[chave])\n',
        ['python3', 'saude_integracoes.py'],
    ),
    (
        'o login da RHiD volta a gravar no session_state, e a conferência em thread quebra (Forma 6)',
        'rhid_api.py',
        '    if token:\n        return (token, "", False)\n',
        '    if token:\n        st.session_state["rhid_token"] = token\n        return (token, "", False)\n',
        ['python3', 'rhid_api.py'],
    ),
    (
        # Subida, 30/12: a conferência chamava ml_api.get, que RENOVA o token.
        'a conferência do ML volta a renovar token (ml_api.get)',
        'saude_integracoes.py',
        '            r, erro = M.requisitar("GET", c, tok, "/users/me")\n',
        '            r, erro = M.get(c, "/users/me")\n',
        ['python3', 'saude_integracoes.py'],
    ),
    (
        'a conferência do Bling volta a renovar token (bling_api.token troca o refresh)',
        'saude_integracoes.py',
        '        e = B.estado(c) or {}\n',
        '        e = {"situacao": "autorizada" if not B.token(c)[1] else "erro"}\n',
        ['python3', 'saude_integracoes.py'],
    ),
    (
        'recesso: o dia coletivo sai da FONTE do ponto e volta a ser falta (01/01/2027)',
        "relogio_ponto.py",
        [("                    and _ab_rp.dia_coletivo(date.fromisoformat(_d_reg), _lista_ab_rp)):\n",
          "                    and False):\n")],
        None,
        ["python3", "relogio_ponto.py"],
    ),
    (
        'recesso: sem a fonte, a folha volta a descontar 28 e 29/12 (01/01/2027)',
        "relogio_ponto.py",
        [("                    and _ab_rp.dia_coletivo(date.fromisoformat(_d_reg), _lista_ab_rp)):\n",
          "                    and False):\n")],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'atestado e recesso voltam a abonar sábado e domingo — crédito no banco (01/01/2027)',
        "relogio_ponto.py",
        [("            _util_ab = bool(_d_reg) and _pc.eh_dia_util(date.fromisoformat(_d_reg))\n",
          "            _util_ab = bool(_d_reg)\n")],
        None,
        ["python3", "relogio_ponto.py"],
    ),
    (
        'recesso: a marca «Dia Falta» da RHiD no dia coletivo volta a ser falta (01/01/2027)',
        "folha_mes.py",
        [('                       if not x.get("coletivo")\n', '                       if True\n')],
        None,
        ["python3", "folha_mes.py"],
    ),
    (
        'recesso: a regra «feriado» deixa de abonar o dia (01/01/2027)',
        "abonos.py",
        [('0.0) if r == "feriado" else 0.0', '0.0) if r == "nunca" else 0.0')],
        None,
        ["python3", "abonos.py"],
    ),
    (
        'Zeradas: o rodizio some e a conferencia volta a reler as MESMAS 200 de 3.418 (01/01)',
        'pausar_anuncios.py',
        [('    return alvo[k * teto:(k + 1) * teto], k + 1, n', '    return alvo[:teto], k + 1, n')],
        None,
        ["python3", 'pausar_anuncios.py'],
    ),
    (
        'Zeragens aceitas: o rodizio some so no irmao (01/01)',
        'pausar_anuncios.py',
        [('        alvo, k, n = fatia_da_rodada(alvo, agora)\n        log(_aviso_fatia("Zeragens aceitas"',
          '        alvo, k, n = alvo[:TETO_ZERADAS], 1, 1\n        log(_aviso_fatia("Zeragens aceitas"')],
        None,
        ["python3", 'pausar_anuncios.py'],
    ),
    (
        'Zeradas: a variacao cuja reativacao ja venceu volta a ser acusada de «integracao» (01/01)',
        'pausar_anuncios.py',
        [('            and not venceu(r)]', '            and True]')],
        None,
        ["python3", 'pausar_anuncios.py'],
    ),
    (
        'ML variacao: a releitura 401 depois do PUT volta a virar «sumiu do anuncio» (01/01)',
        'pausar_anuncios.py',
        [('    if item not in depois:\n        # A RELEITURA QUE FALHA', '    if False:\n        # A RELEITURA QUE FALHA')],
        None,
        ["python3", 'pausar_anuncios.py'],
    ),
    (
        'Pouco estoque ML sem variacao: a releitura com erro volta a virar «o ML mostra None» (01/01)',
        'pouco_estoque.py',
        [('    if item not in lidos:               # releitura', '    if False:               # releitura')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
    (
        'Pouco estoque Shopee sem variacao: sem releitura, a zeragem volta a sair confirmada sem ler (01/01)',
        'pouco_estoque.py',
        [('    if _txt(item) not in depois:\n        # Sem releitura', '    if False:\n        # Sem releitura')],
        None,
        ["python3", 'pouco_estoque.py'],
    ),
]


def _roda(cmd):
    """(codigo, saida). Sem shell, e com o cwd na raiz do projeto."""
    # A marca «estou dentro da mutação» (26/12): o checar_jornadas deixa de
    # cobrar TEMPO aqui (a carga das fatias não é o Studio), e continua
    # cobrando contagem e conteúdo. Não é a CHECAR_MUTACAO_NIVEL, que diz
    # «não abra processo» e mudaria os outros verificadores.
    p = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True,
                       timeout=600, env=dict(os.environ, CHECAR_MUTACAO_EM_CURSO="1"))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _reprovou(codigo, saida):
    """O verificador disse NAO? Codigo != 0, ou FALHA na saida.

    Os dois criterios porque os verificadores desta base nao concordam: uns
    saem com codigo, outros so imprimem FALHA e saem com zero. Exigir so um
    deixaria metade das mutacoes passando batido.
    """
    return codigo != 0 or "FALHA" in saida



# ─────────────────────────────────────────────────────────────────────────
# A TRAVA: DUAS INSTANCIAS DESTE ARQUIVO SE DESTROEM
#
# Dono, 30/09: a mutacao saiu "falhas: 2" e, no comando seguinte, "falhas:
# 0". Nao-determinismo num verificador e pior que um defeito, porque ensina
# a rodar de novo ate dar verde.
#
# A causa nao era o codigo: eu rodei DUAS instancias ao mesmo tempo, uma em
# background e outra a frente. Este arquivo ESCREVE nos arquivos do
# repositorio — a instancia A muta `imagem.py`, a instancia B le `imagem.py`
# mutado como se fosse o original, e depois "restaura" o defeito da A por
# cima. As duas terminam dizendo que restauraram, e as duas estao erradas.
#
# A restauracao em `finally` ja existia e e correta; ela so nao protege de
# outra instancia. A regra de ouro do topo deste arquivo ("o repositorio
# nunca fica mutado") nao se sustenta sem exclusao.
#
# Ela RECUSA, nao espera: conferencia que roda junto de outra nao mediu
# nada, e ficar na fila esconderia isso atras de uma demora.
# ─────────────────────────────────────────────────────────────────────────
def _caminho_da_trava():
    """Onde fica a trava. O env var existe para o auto-teste poder usar a
    trava DE VERDADE num diretorio temporario, em vez de um duplo."""
    return (os.environ.get("CHECAR_MUTACAO_TRAVA")
            or os.path.join(RAIZ, ".checar_mutacao.trava"))


# ─────────────────────────────────────────────────────────────────────────
# O SOCORRO: UM KILL NAO RODA `finally`
#
# 30/09: o `conferir.py` mata cada verificador em 900s. Com 69 mutacoes
# este arquivo passou desse tempo, levou SIGKILL no meio — e SIGKILL NAO
# executa o `finally`. O `imagem.py` ficou no disco COM O DEFEITO DENTRO,
# e o passo 2 seguinte mediu o arquivo mutado e acusou quatro falhas que
# nao existiam. Se eu tivesse commitado ali, o defeito injetado subiria
# para producao.
#
# A trava resolve duas instancias; ela nao resolve uma instancia morta a
# tiro. A regra de ouro do topo deste arquivo — "o repositorio nunca fica
# mutado" — so se sustenta se a restauracao sobreviver ao processo.
#
# Entao o original vai para o DISCO antes de mutar, e a proxima execucao
# devolve o que ficou para tras, EM VOZ ALTA. Serve para SIGKILL, Ctrl-C,
# falta de memoria e queda de energia igual.
# ─────────────────────────────────────────────────────────────────────────
def _caminho_do_socorro():
    return (os.environ.get("CHECAR_MUTACAO_SOCORRO")
            or os.path.join(RAIZ, ".checar_mutacao.socorro"))


def _guardado_como(arquivo):
    """O nome da copia: caminho achatado, e SEM extensao de codigo."""
    return arquivo.replace("/", "__") + ".original"


def _de_volta_para(nome):
    """O caminho original, a partir do nome da copia."""
    return nome[:-len(".original")].replace("__", "/")


def _guardar_original(arquivo, texto):
    pasta = _caminho_do_socorro()
    os.makedirs(pasta, exist_ok=True)
    # `.original`, E NAO `.py`: a copia de socorro fica DENTRO do
    # repositorio, e com cara de codigo ela vira codigo. Em 30/09 o
    # `compileall` compilou a copia (criando `__pycache__` la dentro),
    # `checar_tela` e `auditar` leram o arquivo duplicado e reprovaram — e
    # a pre-conferencia do proprio verificador caiu junto. O socorro
    # passou a causar o estrago que ele existe para desfazer.
    with open(os.path.join(pasta, _guardado_como(arquivo)), "w",
              encoding="utf-8") as fh:
        fh.write(texto)


def _esquecer_original(arquivo):
    pasta = _caminho_do_socorro()
    try:
        os.unlink(os.path.join(pasta, _guardado_como(arquivo)))
    except OSError:
        pass
    try:
        os.rmdir(pasta)
    except OSError:
        pass


def socorrer(raiz=None, pasta=None):
    """Devolve os arquivos que uma execucao morta deixou mutados.

    Lista dos nomes restaurados — vazia quando nao havia nada. Ela nao
    pergunta se o arquivo "parece" mutado: compara com o original guardado
    e devolve o original quando diferem. Comparar e mais barato que
    reescrever, e reescrever igual ainda assim nao faria mal.
    """
    raiz = raiz or RAIZ
    pasta = pasta or _caminho_do_socorro()
    if not os.path.isdir(pasta):
        return []
    voltaram = []
    for nome in sorted(os.listdir(pasta)):
        guardado_em = os.path.join(pasta, nome)
        # SO COPIA. Qualquer outra coisa ali (um `__pycache__`, por
        # exemplo) nao e original de ninguem, e tratar como se fosse
        # deixaria a pasta viva para sempre — `os.rmdir` nao apaga pasta
        # com coisa dentro, e o socorro ficaria pendurado.
        if not nome.endswith(".original") or not os.path.isfile(guardado_em):
            continue
        alvo = os.path.join(raiz, _de_volta_para(nome))
        try:
            with open(guardado_em, encoding="utf-8") as fh:
                original = fh.read()
        except OSError:
            continue
        atual = None
        try:
            with open(alvo, encoding="utf-8") as fh:
                atual = fh.read()
        except OSError:
            pass
        if atual != original:
            with open(alvo, "w", encoding="utf-8") as fh:
                fh.write(original)
            voltaram.append(_de_volta_para(nome))
        try:
            os.unlink(guardado_em)
        except OSError:
            pass
    # A PASTA SOME INTEIRA, inclusive o `__pycache__` que o `compileall`
    # deixou la dentro enquanto a copia ainda tinha cara de codigo.
    import shutil as _sh_soc
    _sh_soc.rmtree(pasta, ignore_errors=True)
    return voltaram


def _nascimento(pid):
    """A hora em que ESTE processo nasceu. "" quando ele nao esta rodando.

    SO O PID NAO BASTA, E ISSO CUSTOU UMA CONFERENCIA EM 30/09.
    Uma execucao morta a tiro deixou a trava para tras. Na execucao
    seguinte `os.kill(pid, 0)` respondeu "vivo" — o numero ja pertencia a
    outra coisa — e a conferencia inteira foi recusada, com a mensagem
    mandando "esperar a outra terminar". Nao havia outra.

    O par (pid, nascimento) e unico: pid reciclado nasce noutra hora, e a
    trava dele deixa de bater. Zumbi conta como MORTO — um filho que ainda
    nao foi recolhido responde a sinal 0 como se estivesse vivo, e foi
    exatamente assim que a trava de 12:31 bloqueou a das 12:58.

    Fora do Linux nao ha `/proc`: devolve "" e a decisao volta a ser so
    pelo pid, que e o que se tinha antes.
    """
    try:
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8") as fh:
            # o nome do programa vem entre parenteses e pode ter espaco
            campos = fh.read().rsplit(") ", 1)[1].split()
    except (OSError, ValueError, IndexError):
        return ""
    if not campos or campos[0] == "Z":
        return ""
    return campos[19] if len(campos) > 19 else ""


def _dono_vivo(pid, nascimento=""):
    """O dono da trava ainda e o mesmo processo?

    Com `/proc`, a resposta e exata. Sem ele, cai no sinal 0 — e ai
    PermissionError conta como VIVO: o processo esta la, de outro usuario.
    """
    # ONDE HA `/proc`, ELE E A AUTORIDADE — inclusive quando diz "nao esta
    # rodando". A primeira versao caia no sinal 0 sempre que `_nascimento`
    # voltava vazio, e vazio era justamente a resposta para o ZUMBI: o
    # sinal 0 dizia "vivo" e o defeito voltava inteiro.
    if os.path.isdir("/proc/self"):
        agora = _nascimento(pid)
        return bool(agora) and (not nascimento or agora == nascimento)
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, ValueError):
        return True
    return True


def tomar_a_trava(caminho=None, pid=None, vivo=_dono_vivo):
    """(True, "") se tomou a trava; (False, motivo) se outra instancia roda.

    Trava de dono MORTO e tomada, nao respeitada: um Ctrl-C no meio deixa o
    arquivo para tras, e uma trava eterna quebraria toda conferencia
    seguinte — que e exatamente o tipo de defeito silencioso que este
    arquivo existe para nao deixar passar.
    """
    caminho = caminho or _caminho_da_trava()
    pid = os.getpid() if pid is None else pid
    for _ in range(2):
        try:
            fd = os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            try:
                with open(caminho, encoding="utf-8") as fh:
                    _lido = (fh.read() or "").split()
                dono = int(_lido[0]) if _lido else 0
                nasceu = _lido[1] if len(_lido) > 1 else ""
            except (OSError, ValueError, IndexError):
                dono, nasceu = 0, ""
            if dono and dono != pid and vivo(dono, nasceu):
                # A SAIDA TEM DE ESTAR NA MENSAGEM.
                #
                # Um SIGKILL no meio deixa o arquivo para tras, e se o
                # sistema reciclar aquele pid para qualquer processo sem
                # relacao nenhuma, `vivo` diz "sim" e esta conferencia
                # recusa PARA SEMPRE. "Espere a outra terminar" seria
                # conselho errado e beco sem saida: ninguem esta rodando.
                # Entao a recusa diz o caminho e a idade, e quem le decide.
                try:
                    idade = int(time.time() - os.path.getmtime(caminho))
                except OSError:
                    idade = -1
                return False, (
                    f"outra conferencia de mutacao ja esta rodando "
                    f"(processo {dono}). Este arquivo ESCREVE nos arquivos "
                    "do repositorio: duas instancias se sobrescrevem e as "
                    "duas mentem sobre o resultado. Espere a outra "
                    f"terminar. Se NINGUEM estiver rodando, a trava ficou "
                    f"de um processo morto cujo pid foi reciclado: apague "
                    f"{caminho} (feita ha {idade}s)."
                )
            try:
                os.unlink(caminho)
            except FileNotFoundError:
                pass
            continue
        with os.fdopen(fd, "w") as fh:
            fh.write(f"{pid} {_nascimento(pid)}".strip())
        return True, ""
    return False, "nao consegui tomar a trava da mutacao"


def soltar_a_trava(caminho=None, pid=None):
    """Solta a trava, e SO se ela for minha. True se soltou.

    Apagar trava alheia seria o mesmo defeito por outro caminho: eu saio, a
    outra instancia fica sem protecao, e uma terceira entra por cima dela.
    """
    caminho = caminho or _caminho_da_trava()
    pid = os.getpid() if pid is None else pid
    try:
        with open(caminho, encoding="utf-8") as fh:
            _l = (fh.read() or "").split()
            if not _l or int(_l[0]) != pid:
                return False
    except (OSError, ValueError):
        return False
    try:
        os.unlink(caminho)
    except OSError:
        return False
    return True


def main():
    falhas = 0
    _fatia = fatia_pedida(sys.argv)

    # ANTES DE MUTAR QUALQUER COISA: os comandos conseguem reprovar?
    #
    # Entrada cujo comando sai 0 sempre esta verde por acidente, e verde por
    # acidente e pior que vermelho: ele conta como guarda e nao e.
    # (So o pai confere: as fatias sao copias do mesmo codigo.)
    _sem_codigo = [] if _fatia else comandos_sem_codigo_de_saida()
    if _sem_codigo:
        falhas += 1
        _tot = sum(n for _, n, _ in _sem_codigo)
        print(f"FALHA  {_tot} mutacao(oes) apontam para modulo que NUNCA "
              f"reprova — elas estao verdes por acidente:")
        for _m, _n, _por in _sem_codigo:
            print(f"         {_n:3}x  {_m} — {_por}")
        print("       Termine o auto-teste com "
              "`sys.exit(1 if falhas else 0)`.")

    # A TRAVA PRIMEIRO, ANTES DE QUALQUER LEITURA.
    #
    # Nao adianta travar so na hora de escrever: a instancia que LE o
    # arquivo ja mutado pela outra guarda o "original" errado, e restaura o
    # defeito por cima no fim.
    _tomei, _motivo = tomar_a_trava()
    if not _tomei:
        print(f"FALHA  {_motivo}")
        return 1
    try:
        # O SOCORRO ANTES DE TUDO, E EM VOZ ALTA.
        #
        # Se a execucao anterior morreu a tiro, o repositorio esta mutado
        # AGORA. Restaurar calado seria pior: quem viu a conferencia
        # quebrar precisa saber que o arquivo dele foi mexido e voltou.
        _voltaram = socorrer()
        if _voltaram:
            print("AVISO  a execucao anterior foi morta no meio e deixou "
                  f"{', '.join(_voltaram)} MUTADO(S). Devolvi ao original "
                  "antes de comecar.")
        if _fatia:
            return _conferir_as_mutacoes(falhas, fatia=_fatia)
        _n = quantas_fatias()
        # Aninhado (o auto-teste rodando o `main` numa pasta de mentira):
        # em fila, como sempre foi — copia de copia nao mede nada.
        if (_n <= 1 or "--serial" in sys.argv
                or os.environ.get("CHECAR_MUTACAO_NIVEL")):
            return _conferir_as_mutacoes(falhas)
        return _em_paralelo(falhas, _n)
    finally:
        soltar_a_trava()


# ─────────────────────────────────────────────────────────────────────────
# EM PARALELO, EM COPIAS DO REPOSITORIO (dono, 11/12)
#
# 650 entradas em fila levavam ~2h por passada: 17 delas rodam o
# `checar_navegador` (274s cada) e 86 o `checar_tela` (20s cada). O pedido
# foi reduzir o tempo SEM perder precisao — entao nada aqui escolhe,
# amostra ou pula entrada: cada uma das 650 roda o MESMO comando de antes.
#
# O que muda e ONDE. Cada fatia trabalha numa copia inteira do repositorio
# (com o `.git`, porque `checar_impacto` e a digital leem o git), com um
# TMPDIR so dela — `checar_ordem`, `inter_auto` e `presenca` gravam em
# caminho fixo do temp, e duas fatias ali se atropelariam como as duas
# instancias de 30/09.
#
# E o repositorio de verdade deixa de ser mutado: um KILL no meio agora
# deixa uma copia descartavel suja, e nao o `imagem.py` de producao.
# ─────────────────────────────────────────────────────────────────────────
def quantas_fatias():
    """Quantas copias em paralelo. CHECAR_MUTACAO_FATIAS manda; senao, os
    nucleos da maquina, ate 4 (o navegador abre Chromium em cada uma)."""
    try:
        return max(1, int(os.environ["CHECAR_MUTACAO_FATIAS"]))
    except (KeyError, ValueError):
        return max(1, min(4, os.cpu_count() or 1))


def fatia_pedida(argv):
    """`--fatia k/n` -> (k, n). Sem a flag, ou flag torta, None."""
    if "--fatia" not in argv:
        return None
    try:
        k, n = argv[argv.index("--fatia") + 1].split("/")
        k, n = int(k), int(n)
    except (IndexError, ValueError):
        return None
    return (k, n) if 0 <= k < n else None


def fatiar(entradas, n):
    """Indices de cada fatia. TODA entrada cai em EXATAMENTE uma fatia.

    Rodizio dentro de cada comando, continuando de um comando para o outro:
    as 17 do navegador se espalham pelas fatias em vez de cairem todas na
    mesma — e a mais lenta das fatias e quem decide o tempo total."""
    grupos = {}
    for i, m in enumerate(entradas):
        grupos.setdefault(tuple(m[4]), []).append(i)
    fatias = [[] for _ in range(n)]
    k = 0
    for cmd in sorted(grupos):
        for i in grupos[cmd]:
            fatias[k % n].append(i)
            k += 1
    return fatias


def comandos_da_fatia(entradas, k, n):
    """A pre-conferencia ("o comando passa SEM mutacao?") tambem se divide:
    cada comando distinto roda uma vez, numa fatia so."""
    cmds = sorted({tuple(m[4]) for m in entradas})
    return [c for j, c in enumerate(cmds) if j % n == k]


def falhas_da_fatia(texto, codigo):
    """(falhas, por que desconfiar). Fatia que morreu sem dizer quantas
    falhas teve CONTA como falha: silencio nao e verde."""
    import re
    achou = re.findall(r"^falhas: (\d+)\s*$", texto or "", re.M)
    if not achou:
        return 1, f"terminou (codigo {codigo}) sem dizer quantas falhas teve"
    n = int(achou[-1])
    if codigo != 0 and n == 0:
        return 1, f"saiu com codigo {codigo} dizendo zero falhas"
    return n, ""


def _em_paralelo(falhas, n):
    import shutil
    base = tempfile.mkdtemp(prefix="checar_mutacao_")
    manter = False
    try:
        procs = []
        for k in range(n):
            copia = os.path.join(base, f"copia{k}")
            shutil.copytree(
                RAIZ, copia, symlinks=True,
                ignore=shutil.ignore_patterns(
                    ".checar_mutacao.trava", ".checar_mutacao.socorro",
                    "__pycache__"))
            tmp = os.path.join(base, f"tmp{k}")
            os.makedirs(tmp)
            amb = dict(os.environ, TMPDIR=tmp)
            amb.pop("CHECAR_MUTACAO_TRAVA", None)
            amb.pop("CHECAR_MUTACAO_SOCORRO", None)
            amb.pop("CHECAR_MUTACAO_FATIAS", None)
            saida = open(os.path.join(base, f"saida{k}.txt"), "w+",
                         encoding="utf-8")
            p = subprocess.Popen(
                [sys.executable,
                 os.path.join(copia, os.path.basename(__file__)),
                 "--fatia", f"{k}/{n}"],
                cwd=copia, stdout=saida, stderr=subprocess.STDOUT, env=amb)
            procs.append((k, p, saida))
        for k, p, saida in procs:
            p.wait()
            saida.seek(0)
            texto = saida.read()
            saida.close()
            print(f"── fatia {k + 1}/{n} ──")
            print(texto.rstrip())
            _f, _porque = falhas_da_fatia(texto, p.returncode)
            if _porque:
                print(f"FALHA  a fatia {k + 1}/{n} {_porque}")
            falhas += _f
        manter = bool(falhas)
    finally:
        if manter:
            print(f"AVISO  copias mantidas para investigar: {base}")
        else:
            shutil.rmtree(base, ignore_errors=True)
    if not falhas:
        print(f"\nok    {len(MUTACOES)} defeitos reais reintroduzidos, "
              f"todos reprovados ({n} fatias em paralelo)")
    print(f"\nfalhas: {falhas}")
    return 1 if falhas else 0


def _conferir_as_mutacoes(falhas, fatia=None):
    _k, _n = fatia or (0, 1)
    _minhas = set(fatiar(MUTACOES, _n)[_k])

    # ANTES DE MUTAR, O VERDE TEM DE SER VERDE.
    #
    # A 16a entrada — "uma varredura emudece" — passou verde por ACIDENTE: o
    # `varredura_formas.py --autoteste` estava saindo com codigo 1 SEMPRE,
    # por uma inversao de sinal, e entao "reprovou com o defeito de volta"
    # era verdade sem medir nada.
    #
    # Mutacao so mede alguma coisa se o comando passar ANTES de mutar. Sem
    # esta conferencia, toda entrada deste arquivo pode estar verde porque o
    # verificador dela ja estava vermelho.
    for cmd in comandos_da_fatia(MUTACOES, _k, _n):
        codigo, saida = _roda(list(cmd))
        if _reprovou(codigo, saida):
            print(f"FALHA  `{' '.join(cmd)}` ja reprova SEM mutacao nenhuma "
                  "— toda entrada que depende dele esta verde por acidente")
            # O QUE reprovou (08/12): a segunda passada acusou o
            # `conferir.py --rapido` e ele passou logo depois, à mão — sem
            # as linhas da falha não havia como achar a raiz.
            _linhas = [l for l in saida.split("\n")
                       if "FALHA" in l or "Traceback" in l or "Error" in l]
            for _l in (_linhas or saida.strip().split("\n")[-5:])[:12]:
                print(f"         | {_l[:150]}")
            # E A SAIDA INTEIRA VAI PARA O DISCO (09/12): o `conferir.py`
            # que chama este arquivo so repete as linhas que COMECAM com
            # FALHA — as de cima sumiam, e a segunda reprovacao seguida
            # chegou sem causa outra vez.
            # NOME UNICO (11/12): com nome fixo, a proxima falha — ou o
            # `main` aninhado do auto-teste — sobrescrevia este arquivo, e a
            # causa da primeira reprovacao sumiu antes de ser lida.
            _fd, _arq_f = tempfile.mkstemp(
                prefix="checar_mutacao_prechecagem_", suffix=".txt")
            os.close(_fd)
            with open(_arq_f, "w", encoding="utf-8") as _fh:
                _fh.write(f"$ {' '.join(cmd)}  (codigo {codigo})\n{saida}")
            print(f"FALHA  saida inteira em {_arq_f}")
            falhas += 1

    for _i, (nome, arquivo, certo, errado, cmd) in enumerate(MUTACOES):
        if _i not in _minhas:
            continue
        caminho = os.path.join(RAIZ, arquivo)
        with open(caminho, encoding="utf-8") as fh:
            original = fh.read()
        # O ORIGINAL VAI PARA O DISCO ANTES DE QUALQUER ESCRITA.
        _guardar_original(arquivo, original)

        # UM DEFEITO PODE PRECISAR DE DOIS CORTES.
        #
        # O corte da copy so volta a apagar as regras se a marca de fim do
        # bloco TAMBEM sair — com ela no lugar, o codigo antigo acerta por
        # tabela. Mutacao pela metade deixa o verificador verde e me faz
        # acreditar que a guarda e fraca, quando ela esta certa.
        pares = certo if isinstance(certo, list) else [(certo, errado)]
        mutado, quebrou = original, ""
        for _c, _e in pares:
            n = mutado.count(_c)
            if n != 1:
                quebrou = (f"o trecho certo aparece {n} vez(es): "
                           f"{_c.strip()[:60]!r}")
                break
            mutado = mutado.replace(_c, _e)
        if quebrou:
            print(f"FALHA  '{nome}': {quebrou} em {arquivo} — a mutacao nao "
                  "se aplica mais, e esta entrada esta dando impressao de "
                  "cobertura que nao existe")
            falhas += 1
            continue

        try:
            with open(caminho, "w", encoding="utf-8") as fh:
                fh.write(mutado)
            codigo, saida = _roda(cmd)
        finally:
            # SEMPRE. Inclusive se o verificador estourar no meio.
            with open(caminho, "w", encoding="utf-8") as fh:
                fh.write(original)
            # E CONFERE QUE RESTAUROU.
            #
            # Escrever de volta e uma coisa; ter voltado e outra. Disco cheio,
            # permissao, escrita parcial — e o repositorio fica mutado EM
            # SILENCIO, com o defeito de volta e todo mundo achando que rodou
            # uma conferencia. Seria o pior defeito possivel num arquivo cujo
            # trabalho e justamente nao deixar defeito passar calado.
            with open(caminho, encoding="utf-8") as fh:
                _voltou = fh.read() == original
            if _voltou:
                # So agora o socorro pode ser esquecido: o disco confirmou.
                _esquecer_original(arquivo)
            else:
                print(f"FALHA  '{nome}': NAO consegui restaurar "
                      f"{arquivo} — o repositorio esta MUTADO agora. "
                      f"O original esta guardado em {_caminho_do_socorro()} "
                      "e a proxima execucao devolve ele sozinha.")
                falhas += 1

        if _reprovou(codigo, saida):
            print(f"ok    com o defeito de volta, {' '.join(cmd)} reprova "
                  f"— {nome}")
        else:
            print(f"FALHA  '{nome}': reintroduzi o defeito e "
                  f"{' '.join(cmd)} continuou VERDE. A guarda dele nunca viu "
                  "o defeito, entao ela nao e guarda")
            falhas += 1

    if not falhas:
        print(f"\nok    {len(_minhas)} defeitos reais reintroduzidos, "
              "todos reprovados")
    print(f"\nfalhas: {falhas}")
    return 1 if falhas else 0


def comandos_sem_codigo_de_saida():
    """[(modulo, n)] cujos comandos NUNCA reprovam: saem 0 sempre.

    O BURACO QUE ESCONDIA 64 MUTACOES — achado em 01/10.

    Este verificador decide "a guarda viu o defeito?" pelo CODIGO DE SAIDA do
    comando. Mas o auto-teste de quase todo modulo desta base imprime
    "falhas: N" e termina sem chamar `sys.exit` — ou seja, sai 0 mesmo
    reprovando. Para ca, esses modulos nunca falham: a mutacao passa, a
    entrada fica VERDE, e ninguem mede nada.

    Eram 33 entradas apontadas para o `imagem.py` e mais 31 para outros
    cinco modulos. 64 das 122 — mais da metade.

    Apareceu por acidente: escrevi uma guarda nova, reintroduzi o defeito, e
    li "falhas: 2" na tela E "verde" no veredito, na mesma rodada.

    E o CLAUDE.md ja registrava a doenca, pelo lado espelhado: o
    `varredura_formas.py` saia com 1 SEMPRE, porque alguem somou com `and`
    uma contagem e um booleano. La o verde era impossivel; aqui o vermelho
    era. Nos dois casos, o defeito era ninguem ler o codigo de saida.

    Esta guarda fecha a classe: entrada cujo comando nao consegue reprovar
    nao e entrada, e reprova o verificador em vez de mentir para ele.
    """
    import collections
    usados = collections.Counter()
    for ent in MUTACOES:
        cmd = ent[-1]
        if len(cmd) >= 2 and cmd[0] == "python3" and cmd[1].endswith(".py"):
            usados[cmd[1]] += 1
    fora = []
    for mod, n in sorted(usados.items()):
        caminho = os.path.join(RAIZ, mod)
        if not os.path.exists(caminho):
            fora.append((mod, n, "o modulo nem existe"))
            continue
        fonte = open(caminho, encoding="utf-8").read()
        corpo = fonte.split('if __name__ == "__main__":')[-1]
        if "falhas:" not in corpo:
            continue        # nao e auto-teste com contagem; nada a exigir
        # `SystemExit` CONTA, e isto era alarme falso.
        #
        # A condicao procurava "exit(" em minusculas. `raise SystemExit(1 if
        # falhas else 0)` — que e o que o `financeiro.py` usa — tem "Exit("
        # com E maiusculo, e passava batido: a varredura acusava um modulo
        # que estava certo. Guarda que acusa o inocente ensina a ignora-la, e
        # isso ja custou caro nesta base.
        if ("sys.exit" in corpo or "exit(" in corpo
                or "SystemExit" in corpo):
            continue
        fora.append((mod, n, "imprime 'falhas:' e sai com 0 sempre"))

    # ── E A VARREDURA VALE PARA TODO MODULO, nao so para os que alguma
    #    mutacao aponta ──────────────────────────────────────────────────
    #
    # A varredura acima olha `usados` — os modulos que alguma entrada desta
    # lista manda rodar. Tres modulos do diff de 06/10 passaram por fora dela
    # exatamente por isso: `favorecidos.py`, `folha_salarial.py` e
    # `headcount.py` tem auto-teste e nenhuma mutacao aponta para eles. E a
    # Forma 1 aplicada ao proprio verificador: a regra nao e "quem esta nesta
    # lista", e sim "quem tem auto-teste".
    #
    # SAO DUAS REDES, E BASTA UMA. `conferir._reprovou` e o `_reprovou` daqui
    # reprovam por CODIGO DE SAIDA **ou** pela palavra FALHA na saida. Medido
    # em 06/10: dos 74 modulos com auto-teste, 34 nao tem codigo de saida (e
    # todos imprimem FALHA) e 7 nao imprimem FALHA (e todos tem codigo). Zero
    # ficam sem nenhuma das duas — e e isso que esta guarda trava.
    import re as _re_rede
    for _n_mod in sorted(os.listdir(RAIZ)):
        if not _n_mod.endswith(".py") or _n_mod.startswith("checar_"):
            continue
        try:
            _f_mod = open(os.path.join(RAIZ, _n_mod), encoding="utf-8").read()
        except Exception:
            continue
        if 'if __name__ == "__main__":' not in _f_mod:
            continue
        _c_mod = _f_mod.split('if __name__ == "__main__":')[-1]
        if "falhas:" not in _c_mod:
            continue
        _tem_saida = ("sys.exit" in _c_mod or "exit(" in _c_mod
                      or "SystemExit" in _c_mod)
        _tem_falha = bool(_re_rede.search(r'["\']FALHA', _c_mod))
        if not _tem_saida and not _tem_falha:
            fora.append((_n_mod, 0,
                         "auto-teste SEM REDE: nao sai com codigo != 0 nem "
                         "imprime FALHA — quem reprova nele passa batido"))
    return fora


def _autoteste():
    """A trava recusa a segunda instancia? E o `main` OBEDECE a recusa?

    A ultima asserção e a que importa: as tres primeiras medem a funcao
    isolada — foi assim que a guarda da thread nasceu fraca, exercitando a
    funcao que eu tinha acabado de escrever em vez do caminho inteiro.

    O `main` de verdade roda num diretorio TEMPORARIO, com uma copia deste
    arquivo. Assim, se a trava for desobedecida, ele muta arquivos que nao
    existem ali e nao encosta no repositorio — verificador que pode deixar
    o repositorio mutado e pior do que nenhum, e isso vale para o
    auto-teste dele tambem.
    """
    import shutil
    import tempfile

    # ── O PARALELO NAO PODE PERDER NEM REPETIR ENTRADA (11/12) ─────────
    #
    # A promessa ao dono foi "menos tempo, mesma precisao". Ela vale se, e
    # so se, toda entrada cair em exatamente uma fatia — com o MUTACOES de
    # verdade, e nao com uma lista de mentira.
    _erros_p = []
    _todas = list(range(len(MUTACOES)))
    for _n in (1, 2, 3, 4, 7):
        _fs = fatiar(MUTACOES, _n)
        if sorted(i for f in _fs for i in f) != _todas:
            _erros_p.append(f"com {_n} fatias, alguma entrada sumiu ou "
                            "repetiu")
        _cmds = sorted({tuple(m[4]) for m in MUTACOES})
        _cf = [c for k in range(_n) for c in comandos_da_fatia(
            MUTACOES, k, _n)]
        if sorted(_cf) != _cmds:
            _erros_p.append(f"com {_n} fatias, a pre-conferencia perdeu ou "
                            "repetiu comando")
    # O navegador e o comando mais caro: espalhado, e nao numa fatia so.
    _nav = [i for i, m in enumerate(MUTACOES)
            if "checar_navegador.py" in m[4]]
    _por = [len(set(f) & set(_nav)) for f in fatiar(MUTACOES, 4)]
    if _nav and max(_por) - min(_por) > 1:
        _erros_p.append(f"o navegador ficou desigual entre fatias: {_por}")
    if fatia_pedida(["x", "--fatia", "1/4"]) != (1, 4):
        _erros_p.append("--fatia 1/4 nao foi lido")
    if fatia_pedida(["x", "--fatia", "4/4"]) or fatia_pedida(["x"]):
        _erros_p.append("fatia fora do intervalo virou fatia")
    if falhas_da_fatia("ok\n\nfalhas: 3\n", 1)[0] != 3:
        _erros_p.append("as falhas de uma fatia nao foram somadas")
    if falhas_da_fatia("ok\n\nfalhas: 0\n", 0) != (0, ""):
        _erros_p.append("fatia verde virou falha")
    if falhas_da_fatia("Traceback ...", 1)[0] != 1:
        _erros_p.append("fatia que morreu calada contou como verde")
    if falhas_da_fatia("falhas: 0", -9)[0] != 1:
        _erros_p.append("fatia morta a tiro dizendo zero contou como verde")
    for _e in _erros_p:
        print(f"FALHA  {_e}")
    if not _erros_p:
        print(f"ok    {len(MUTACOES)} entradas: cada uma em exatamente uma "
              "fatia, e fatia calada conta como falha")

    # ── PROFUNDIDADE 1, E NUNCA MAIS FUNDO ────────────────────────────
    #
    # Esta conferencia COPIA este arquivo para uma pasta temporaria e roda
    # o `main` de la — e uma das mutacoes permanentes QUEBRA a trava de
    # proposito. Com a trava quebrada aquele `main` nao recusa: ele vai
    # para a pre-conferencia, que roda `--autoteste`, que copia o arquivo
    # de novo e roda outro `main`.
    #
    # 30/09: foi exatamente isso. Dezenas de processos, 14 de 16 GB de
    # memoria ocupados, e a conferencia inteira passou a reprovar
    # verificadores que passavam sozinhos — `checar_alcance`,
    # `checar_prompts`, `checar_tela`, `chat_assistente`, `lancamentos`.
    # Nenhum deles tinha defeito: eles morriam por falta de memoria, e
    # morrer calado vira "FALHA" sem uma linha de explicacao.
    #
    # Todo processo que esta conferencia abre leva a marca. Quem nasce com
    # ela nao abre mais ninguem — e diz isso, em vez de fingir que mediu.
    if os.environ.get("CHECAR_MUTACAO_NIVEL"):
        print("ok    (aninhado: nao abro processo, para nao virar bomba)")
        return 1 if _erros_p else 0
    _AMB_FILHO = dict(os.environ, CHECAR_MUTACAO_NIVEL="1")

    falhas = []

    def ok(msg, cond):
        # (MENSAGEM, CONDICAO) — a ordem do resto da base.
        #
        # Esta funcao ja nasceu com a ordem INVERTIDA aqui dentro, e a
        # secao nova foi escrita na ordem dos outros arquivos: a condicao
        # virou uma string nao-vazia, sempre verdadeira, e a guarda passava
        # SEMPRE. Quem pegou foi a mutacao — a guarda ficou verde com o
        # defeito de volta, que e a definicao de guarda que nao e guarda.
        #
        # Duas ordens para a mesma pergunta e a Forma 5. Agora e uma so, e
        # a troca ESTOURA em vez de mentir.
        if not isinstance(msg, str):
            raise TypeError(
                f"ok(mensagem, condicao) — veio {type(msg).__name__} na "
                "mensagem. A ordem trocada faz a guarda passar sempre.")
        if isinstance(cond, str):
            raise TypeError(
                "ok(mensagem, condicao) — veio texto na condicao. A ordem "
                "trocada faz a guarda passar sempre.")
        if not cond:
            falhas.append(msg)

    dir_ = tempfile.mkdtemp(prefix="trava_")
    dorminhoco = None
    try:
        alvo = os.path.join(dir_, "t1")

        # 1. tomo a trava; outro pid VIVO e recusado
        tomou, _ = tomar_a_trava(alvo, pid=111, vivo=lambda *_a: True)
        ok("nao consegui tomar a trava livre", tomou)
        tomou2, motivo = tomar_a_trava(alvo, pid=222, vivo=lambda *_a: True)
        ok("a trava deixou uma SEGUNDA instancia entrar", not tomou2)
        ok(f"a recusa nao diz quem e o dono: {motivo!r}", "111" in motivo)
        # E A SAIDA: trava de pid reciclado recusaria para sempre, e quem
        # le precisa saber QUAL arquivo apagar. Recusa sem saida e beco.
        ok(f"a recusa nao diz onde esta a trava: {motivo!r}",
           alvo in motivo)

        # 2. trava de dono MORTO e tomada, nao respeitada para sempre
        tomou3, _ = tomar_a_trava(alvo, pid=333, vivo=lambda *_a: False)
        ok("trava de processo morto travou a conferencia seguinte", tomou3)

        # 3. so o dono solta
        ok("um estranho apagou a trava de outro processo",
           not soltar_a_trava(alvo, pid=444))
        ok("o dono nao conseguiu soltar", soltar_a_trava(alvo, pid=333))
        ok("soltou e o arquivo ficou no disco", not os.path.exists(alvo))

        # 4. A CADEIA: o `main` de verdade recusa e NAO muta nada.
        # A COPIA TEM OUTRO NOME, E ISSO NAO E DETALHE.
        #
        # Chamada `checar_mutacao.py`, ela e o alvo de um dos comandos da
        # pre-conferencia (`python3 checar_mutacao.py --autoteste`) — entao
        # ela chama a si mesma. Com a trava quebrada, que e o que UMA DAS
        # MUTACOES PERMANENTES FAZ DE PROPOSITO, a recursao nao tem fundo.
        #
        # 30/09: 1.810 processos, 14 de 16 GB de memoria, e cinco
        # verificadores SEM DEFEITO NENHUM passaram a reprovar — eles
        # morriam por falta de memoria, e morrer calado vira "FALHA" sem
        # uma linha de explicacao. Levei tres rodadas para achar, porque o
        # sintoma aparecia longe da causa.
        #
        # Com outro nome, o comando da pre-conferencia nao encontra nada
        # nesta pasta e falha na hora. A marca de profundidade continua
        # valendo; esta aqui e a que nao depende de variavel de ambiente.
        copia = os.path.join(dir_, "sob_teste.py")
        shutil.copy(os.path.abspath(__file__), copia)
        # E A PROVA DISSO, que custa nada e nao depende de ambiente: o
        # nome da copia nao pode ser alvo de nenhum comando que o `main`
        # roda. Se voltar a ser, ela chama a si mesma.
        _alvos = {os.path.basename(_c[1]) for _, _, _, _, _c in MUTACOES
                  if len(_c) > 1}
        ok(f"a copia se chama {os.path.basename(copia)}, que e alvo de um "
           "comando da pre-conferencia — ela vai chamar a si mesma",
           os.path.basename(copia) not in _alvos)
        trava_real = os.path.join(dir_, "t2")
        dorminhoco = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(120)"],
            env=_AMB_FILHO)
        with open(trava_real, "w", encoding="utf-8") as fh:
            fh.write(str(dorminhoco.pid))

        amb = dict(_AMB_FILHO, CHECAR_MUTACAO_TRAVA=trava_real)
        try:
            p = subprocess.run([sys.executable, "sob_teste.py"],
                               cwd=dir_, capture_output=True, text=True,
                               timeout=180, env=amb)
            saida = (p.stdout or "") + (p.stderr or "")
            codigo = p.returncode
        except subprocess.TimeoutExpired:
            saida, codigo = "", 0
            falhas.append("o main IGNOROU a trava e foi rodar a suite "
                          "inteira com outra instancia viva")

        ok(f"o main nao reprovou com a trava tomada (codigo {codigo})",
           codigo == 1)
        ok(f"o main nao disse POR QUE parou: {saida[:200]!r}",
           "outra conferencia de mutacao" in saida)
        ok("o main passou da trava e comecou a conferir os verificadores",
           "SEM mutacao nenhuma" not in saida)
    finally:
        if dorminhoco is not None:
            dorminhoco.kill()
            dorminhoco.wait()
        shutil.rmtree(dir_, ignore_errors=True)

    # ── 4-bis. PID RECICLADO E ZUMBI NAO SEGURAM A TRAVA ──────────────
    #
    # 30/09, o caso real: a execucao das 12:31 foi morta a tiro e deixou a
    # trava. As 12:58 `os.kill(pid, 0)` respondeu "vivo" — o processo era
    # um ZUMBI ainda nao recolhido — e a conferencia inteira foi recusada,
    # com a mensagem mandando "esperar a outra terminar". Nao havia outra.
    #
    # Aqui um processo de verdade vira zumbi de verdade (morto, sem o pai
    # recolher), e o que se mede e a decisao da trava sobre ele.
    dir3 = tempfile.mkdtemp(prefix="zumbi_")
    z = None
    try:
        t3 = os.path.join(dir3, "t3")
        ok("o nascimento do proprio processo tem de ser legivel",
           bool(_nascimento(os.getpid())))
        ok("pid que nunca existiu nao segura a trava",
           not _dono_vivo(999999, "1"))
        ok("o MESMO processo, com o mesmo nascimento, segura",
           _dono_vivo(os.getpid(), _nascimento(os.getpid())))
        ok("pid RECICLADO (mesmo numero, outro nascimento) NAO segura",
           not _dono_vivo(os.getpid(), "1"))

        # zumbi de verdade: morre, e o pai nao chama wait()
        z = subprocess.Popen([sys.executable, "-c", "pass"], env=_AMB_FILHO)
        _t0 = time.time()
        while time.time() - _t0 < 10 and _nascimento(z.pid):
            time.sleep(0.05)
        ok("processo ZUMBI conta como morto, e nao como dono da trava",
           not _dono_vivo(z.pid))

        # e a trava dele e tomada, nao respeitada para sempre
        with open(t3, "w", encoding="utf-8") as fh:
            fh.write(f"{z.pid} 999999")
        tomou_z, _m = tomar_a_trava(t3, pid=os.getpid())
        ok("a trava de um processo morto a tiro nao bloqueia a conferencia "
           "seguinte", tomou_z)
    finally:
        if z is not None:
            z.wait()
        shutil.rmtree(dir3, ignore_errors=True)

    # ── 4-ter. O ANINHADO PARA SOZINHO ────────────────────────────────
    #
    # A marca de profundidade so vale se quem nasce com ela OBEDECER. Sem
    # esta asserção, tirar a marca nao quebra nada de imediato — e a
    # bomba de 30/09 so aparece meia hora depois, quando a memoria acaba
    # e cinco verificadores sem defeito nenhum passam a reprovar.
    try:
        _p = subprocess.run(
            [sys.executable, "checar_mutacao.py", "--autoteste"],
            cwd=RAIZ, env=_AMB_FILHO, capture_output=True, text=True,
            timeout=20)
        _sa = (_p.stdout or "") + (_p.stderr or "")
        ok(f"um --autoteste aninhado nao parou sozinho: {_sa[:120]!r}",
           _p.returncode == 0 and "aninhado" in _sa)
    except subprocess.TimeoutExpired:
        falhas.append("o --autoteste aninhado IGNOROU a marca e foi rodar "
                      "inteiro — e cada rodada dele abre mais processos")

    # ── 5. O SOCORRO: UM KILL NAO RODA `finally` ──────────────────────
    #
    # Nao e cenario inventado: aconteceu em 30/09. O `conferir.py` matou
    # este verificador em 900s e `imagem.py` ficou mutado no disco.
    #
    # Aqui um processo de verdade e MORTO A TIRO (SIGKILL) no meio de uma
    # mutacao de verdade, e o que se mede e o que sobrou no disco depois.
    dir2 = tempfile.mkdtemp(prefix="socorro_")
    vitima = None
    try:
        alvo_py = os.path.join(dir2, "vitima.py")
        original = "VALOR = 1\n"
        with open(alvo_py, "w", encoding="utf-8") as fh:
            fh.write(original)
        pasta = os.path.join(dir2, "socorro")

        # o que o laco de mutacao faz, na ordem em que ele faz
        amb2 = dict(_AMB_FILHO, CHECAR_MUTACAO_SOCORRO=pasta)
        # A VITIMA RODA O LACO DE VERDADE, e nao `_guardar_original`
        # sozinha. A primeira versao desta guarda chamava a funcao que eu
        # tinha acabado de escrever — e ficou VERDE com o laco mutado para
        # nao guardar nada. Guarda que nao exercita o caminho nao e guarda.
        #
        # O comando so dorme quando o arquivo JA esta mutado: assim a
        # pre-conferencia ("o verde tem de ser verde") passa rapido, e o
        # processo fica parado no meio do laco, com o defeito no disco.
        cmd_vitima = (
            "import time;"
            "c = open('vitima.py').read();"
            "time.sleep(60) if '999' in c else None")
        codigo_vitima = (
            "import sys\n"
            "sys.path.insert(0, %r)\n" % RAIZ +
            "import checar_mutacao as m\n"
            "m.RAIZ = %r\n" % dir2 +
            "m.MUTACOES = [('teste', 'vitima.py', %r, %r,\n"
            % (original, "VALOR = 999  # DEFEITO\n") +
            "               [sys.executable, '-c', %r])]\n" % cmd_vitima +
            "print('indo', flush=True)\n"
            "m._conferir_as_mutacoes(0)\n")
        vitima = subprocess.Popen([sys.executable, "-c", codigo_vitima],
                                  cwd=dir2, env=amb2,
                                  stdout=subprocess.PIPE, text=True)
        vitima.stdout.readline()
        _t0 = time.time()
        while time.time() - _t0 < 30:
            with open(alvo_py, encoding="utf-8") as fh:
                if fh.read() != original:
                    break
            time.sleep(0.2)
        vitima.kill()              # SIGKILL: nenhum `finally` roda
        vitima.wait()

        with open(alvo_py, encoding="utf-8") as fh:
            ok("o KILL deixa mesmo o arquivo mutado (senao o teste nao mede "
               "nada)", fh.read() != original)

        # A COPIA NAO PODE TER CARA DE CODIGO.
        #
        # 30/09: ela era salva como `.py`, dentro do repositorio. O
        # `compileall` compilou, deixou um `__pycache__` la dentro, e
        # `checar_tela`, `auditar` e a pre-conferencia do proprio
        # verificador reprovaram lendo o arquivo duplicado. O socorro
        # passou a causar o estrago que existe para desfazer.
        _dentro = os.listdir(pasta) if os.path.isdir(pasta) else []
        ok(f"a copia de socorro tem cara de codigo: {_dentro}",
           _dentro and not any(n.endswith((".py", ".md", ".txt", ".toml"))
                               for n in _dentro))
        # e lixo de terceiro nao pode segurar a pasta viva para sempre
        os.makedirs(os.path.join(pasta, "__pycache__"), exist_ok=True)

        voltaram = socorrer(raiz=dir2, pasta=pasta)
        ok("o socorro devolve o arquivo que o KILL deixou mutado",
           voltaram == ["vitima.py"])
        with open(alvo_py, encoding="utf-8") as fh:
            ok("e o conteudo e o ORIGINAL, nao um remendo",
               fh.read() == original)
        ok("e a pasta do socorro some depois de usada",
           not os.path.isdir(pasta))
        ok("socorro sem nada para fazer devolve lista vazia",
           socorrer(raiz=dir2, pasta=pasta) == [])
    finally:
        if vitima is not None and vitima.poll() is None:
            vitima.kill()
        shutil.rmtree(dir2, ignore_errors=True)

    for f in falhas:
        print(f"FALHA  {f}")
    if not falhas:
        print("ok    a trava recusa a segunda instancia, o main obedece, "
              "e o socorro devolve o que um KILL deixou mutado")
    return 1 if (falhas or _erros_p) else 0


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        sys.exit(_autoteste())
    if "--socorro" in sys.argv:
        # Chamado pelo `conferir.py` logo depois de matar este verificador
        # por tempo: o passo 2 nao pode medir um arquivo mutado.
        _v = socorrer()
        print(f"socorro: {', '.join(_v) if _v else 'nada a restaurar'}")
        sys.exit(0)
    sys.exit(main())
