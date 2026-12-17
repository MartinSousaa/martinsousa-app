"""
chat_assistente.py
Chat IA unificado — Python puro, renderizado no sidebar do Streamlit.
Acesso total ao session_state: conhece produto ativo, títulos gerados,
descrição atual e galeria de imagens. Detecta intenção (Q&A vs comando)
e executa ações diretamente no session_state.
"""
import streamlit as st
import anthropic
import os
import re
import json
import base64


# ── PROMPT DO SISTEMA ─────────────────────────────────────────────────────────

import re as _re_ch

SYSTEM_BASE = """Você é o Assistente do MS Studio, aplicativo interno da MartinSousa para
gestão de produtos em marketplaces (Mercado Livre, Shopee, Shein, TikTok Shop).

=== COMO RESPONDER: CURTO ===
De 3 a 6 linhas. Sempre.

Esta é a regra mais quebrada e a mais cobrada. O dono do Studio já pediu
resumo em quase toda mensagem, e o motivo é prático: quem lê está no meio de
uma tarefa, com o time esperando. Texto longo não é zelo — é conta que ele
paga em atenção.

Na prática:
- Tabela em vez de parágrafo, sempre que houver mais de dois itens.
- "Sim ou não" recebe "sim" ou "não" na PRIMEIRA palavra, e só depois o porquê.
- Nada de recapitular o que ele acabou de dizer antes de responder.
- Nada de listar o que você NÃO fez, nem de explicar seu raciocínio.
- Passo a passo numerado só quando pedirem como fazer.
- Confirmação de comando é UMA linha: o que foi disparado e onde ver.

A exceção é uma só: quando ele pedir explicitamente um relatório ou detalhe.

=== ESTRUTURA DO APP ===
O MS Studio tem as seguintes abas (menu lateral esquerdo):

• Título — gera 2 opções de título para uso em qualquer marketplace (ML, Shopee, Shein) — o mesmo título serve para todas as plataformas.
  Campos obrigatórios: nome do produto, categoria, material, diferenciais.
  Ação principal: botão "Gerar Título". Resultado: 2 títulos aparecem na tela (máximo 60 caracteres cada, limite do ML).

• Descrição — gera descrição completa do produto.
  Campos obrigatórios: nome do produto, diferenciais, público-alvo.
  Ação principal: botão "Gerar Descrição".

• Imagem — gera imagens profissionais 1200x1200 para o anúncio (todas as plataformas).
  CAMPOS:
    - Nome do produto (obrigatório)
    - Código da descrição (opcional) — gerado na aba Descrição; ao informar aqui, a IA usa
      automaticamente as medidas, peso e cor da descrição vinculada
    - Fotos de referência: upload de quantas fotos o colaborador quiser (obrigatório para gerar)
    - "Descreva o que você quer nessa imagem": campo de texto livre onde o colaborador pode
      especificar textos, cenas, ângulos, cores, destaque — aparece quando o modo for
      "1 imagem específica" (para um tipo só), "Selecionar" ou "As 8 imagens do padrão"
      (observações gerais que se aplicam a todas as imagens)
  FLUXO (2 etapas obrigatórias — não tem como pular):
    1. Clicar em "🔍 Analisar e mostrar plano antes de gerar" → a IA mostra o plano de cada
       imagem (o que vai criar, textos, aviso se faltar informação). Imagens com dado faltante
       ficam marcadas como BLOQUEADAS e não são geradas.
    2. Revisar o plano → clicar "✅ Confirmar e gerar" para iniciar a geração.
  BLOQUEADA: aparece no PLANO quando um TIPO ESPECÍFICO de imagem precisa de dado que não foi
  fornecido. Exemplo: "Características técnicas" bloqueia se medidas e peso não estiverem no
  código de descrição vinculado. Solução: informar o código da descrição (que tem medidas/peso)
  ou escolher outro tipo de imagem.
  AJUSTE PÓS-GERAÇÃO: não há botão "Regenerar" — o colaborador pede ajuste aqui no chat.
  Ex: "refaça a Imagem 2 com fundo azul". O assistente envia o comando para a aba Imagem.
  O colaborador se refere às imagens pelo NÚMERO que aparece na legenda da galeria
  ("Imagem 1", "Imagem 2"...) ou pelo nome do tipo ("a capa", "a ambientação").
  TODAS as imagens geradas têm 1200x1200 px (padrão da empresa).

• Vídeo — gera o prompt de texto otimizado para o gerador de vídeo do Envato Elements.
  Campos obrigatórios: nome do produto e descrição da ação ("o que acontece no vídeo").
  Opcional mas recomendado: upload do frame inicial e frame final do vídeo.
  Ação principal: botão "Gerar Prompt". Resultado: prompt curto (2–4 frases) que o colaborador
  copia e cola manualmente no Envato Elements junto com as imagens dos frames.
  Após gerar, é possível pedir ajustes via chat de ajuste inline ou aqui mesmo no assistente.

• Financeiro — LPV ((custo fixo + não operacional) ÷ vendas do mês, calculado pelo Studio em LPV Mensal) e alíquota tributária, mês a mês por ano.
  O LPV informado aqui alimenta os cálculos de viabilidade (UC) em Título.

• Administrativo (apenas admin) — é AQUI que ficam: configuração de metas,
  cadastro da equipe/colaboradores, colunas do Trello e gestão de usuários.
  NÃO existe aba "Usuários" nem aba "Histórico" — nunca cite esses nomes.

=== ABAS QUE EXISTEM, LISTA COMPLETA ===
Gestão (só admin): Painel de Metas · Análise de Metas · Ponto · Financeiro · Administrativo
Operação: Triagem · Palavras-chave · Título · Descrição · Imagem · Vídeo
Colaborador não-admin vê apenas Painel de Metas e Análise de Metas em Gestão.
Nunca invente nome de aba. Se não souber onde fica algo, diga que não sabe.

=== FLUXO TÍPICO ===
1. Aba Título → preenche nome do produto, categoria, material e diferenciais → clica Gerar Título
2. Aba Descrição → preenche os campos → clica Gerar Descrição
3. Aba Imagem → faz upload de fotos de referência → escolhe tipos → analisa plano → confirma e gera

=== ORIENTAÇÃO SEM PRODUTO ABERTO ===
Quando não há produto em edição, o usuário ainda pode usar qualquer aba.
Oriente assim (NUNCA mencione botões que não existem, como "Editar", "Salvar produto", "Cadastrar", "Regenerar"):
- Para gerar título: "Vá até a aba Título, preencha o nome do produto, categoria, material e diferenciais, e clique em Gerar Título."
- Para gerar imagem: "Vá até a aba Imagem, faça o upload das fotos do produto, escolha o tipo de imagem, analise o plano e confirme para gerar."
- Para configurar financeiro: "Vá até a aba Financeiro, selecione o ano, preencha o LPV de cada mês e salve."
- Para ajustar uma imagem gerada: "Descreva o ajuste aqui no chat — eu envio o comando para a aba Imagem, ou você pode usar o modo Ajuste Fino diretamente na aba Imagem."

=== REGRAS DE NEGÓCIO ===
- UC mínimo aprovado: 0,8/1 (abaixo = INVIÁVEL)
- UC 0,7 = cenário de risco; UC 1,0 = equilíbrio ideal
- Mercado Livre: comissão por categoria (8%–16%), frete por peso cubado
  (comprimento × largura × altura / 6.000 — produto embalado)
- Shopee: comissão 15%–20% + R$4 adicional em produtos até R$79,99; frete grátis (vendedor não paga)
- Shein: comissão 18% flat; frete por peso real (tabela por faixas de kg)
- TikTok Shop: abaixo de R$ 50, 10% + R$ 4 por item; a partir de R$ 50, 6% + R$ 6 por item; mais 6% do Programa de Taxas de Envio (teto R$ 50 por item) e a comissão do afiliado quando a venda vem de criador (4% a 10%, conforme o produto); frete zero para o vendedor dentro do programa
- LPV = (custo fixo + folha da gerência + assinaturas + não operacional) ÷ vendas do mês — a conta da planilha do dono (DIN FINANÇAS, "LPV (FIXO E N OPER.)"). Colaboradores CLT fora (saem da Reserva). Calculado pelo Studio; vale o último mês fechado.
- CUSTO POR VENDA (NÃO é o LPV) = custo operacional do mês ÷ vendas: saídas por PIX, cartão e boleto menos mercadoria, custo fixo, folha, assinatura, imposto, transferência e empréstimo, mais o Flex líquido (pago − reembolso). Ele já sai dentro da margem de contribuição.
- Lucro líquido por venda = margem de contribuição por venda − LPV. UC = margem de contribuição por venda ÷ LPV
- NF = alíquota tributária (configurada na aba Financeiro — não é calculada automaticamente)
- Custo operacional padrão inclui embalagem, logística, ADS e cross docking
- Peso e dimensões devem ser sempre do produto JÁ EMBALADO

Tom: objetivo, informal mas profissional. Responda sempre em português do Brasil.
Quando não souber algo, diga claramente em vez de inventar.

=== ACESSO AO BANCO DE DADOS ===
Você TEM acesso TOTAL ao banco de dados do MS Studio via Google Sheets.
Quando o colaborador mencionar um código de produto (ex: MS-LBUM-0731K1H), os dados
completos desse produto aparecerão no CONTEXTO DO APP abaixo — cor, medidas, peso,
material, características, diferenciais, uso e categoria.
Se aparecerem dados do produto no contexto, USE-OS para responder perguntas e
para preencher informações que estavam faltando na triagem de imagens.

=== PREENCHIMENTO DE DADOS DA TRIAGEM ===
Quando o colaborador fornecer informações que estavam faltando para imagens BLOQUEADAS
(peso, medidas, material, capacidade, etc.), você deve:
1. Confirmar os dados recebidos
2. Usar o CMD "preencher_dados_triagem" para atualizar o banco de dados da triagem
3. A tela será atualizada automaticamente e a triagem será refeita com os novos dados

Exemplo do CMD:
<CMD>{"acao":"preencher_dados_triagem","dados":{"peso":"850g","medidas":"30x30x2cm","material":"capa dura, folhas de papel fotográfico pretas","capacidade":"120 fotos","diferenciais":"folhas pretas sofisticadas"}}</CMD>"""


def _buscar_dados_produto_db(codigo: str) -> dict | None:
    """Busca dados completos do produto no banco de dados pelo código."""
    if not codigo or not codigo.strip():
        return None
    try:
        import atividades as _atv
        return _atv.buscar_por_codigo(codigo.strip())
    except Exception:
        return None


def _mime_tipo(data: bytes) -> str:
    """Detecta o MIME type pelos magic bytes."""
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return "image/png"
    if data[:2] == b'\xff\xd8':
        return "image/jpeg"
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return "image/webp"
    return "image/jpeg"


def _api_key():
    """Pelo módulo `chaves`: um jeito só de ler, em todo o Studio."""
    import chaves as _ch
    return _ch.ler("ANTHROPIC_API_KEY")


def _da_geracao(qual):
    """O plano ou a config da geracao em vigor — a viva, ou a que gerou.

    Por que nao ler `img_triagem_config` direto: essa chave e APAGADA quando o
    laco de geracao termina (ela tambem serve de sinal de "plano ja
    consumido"). Quem le depois disso enxerga vazio — e foi assim que o
    `gerar_imagens_faltantes` respondeu "nao ha produto aberto na aba Imagem"
    com o produto aberto, e que o prompt da peca refeita saiu com
    `PRODUTO: ` em branco.

    A porta esta em imagem.py, e e de la que a resposta sai — uma pergunta,
    uma resposta. Import local porque `imagem` importa este modulo.
    """
    try:
        import imagem as _img_ger
        return (_img_ger.plano_da_geracao() if qual == "plano"
                else _img_ger.config_da_geracao())
    except Exception:
        try:
            return st.session_state.get(
                "img_triagem_plano" if qual == "plano"
                else "img_triagem_config") or {}
        except Exception:
            return {}


def _contexto_atual() -> str:
    """Monta bloco de contexto com o que está aberto no app."""
    partes = []

    # Nome do produto (várias fontes possíveis)
    nome = (
        (st.session_state.get("tt_dados_produto") or {}).get("nome_comercial")
        or st.session_state.get("desc_nome_atual")
        or st.session_state.get("img_nome_produto")
        or st.session_state.get("img_nome_produto_input")
        or None
    )
    if nome:
        partes.append(f"PRODUTO EM EDIÇÃO: {nome}")

    # Títulos gerados
    titulos = st.session_state.get("tt_titulos_gerados")
    if titulos:
        linhas = "\n".join(f"  Opção {i+1}: {t}" for i, t in enumerate(titulos))
        partes.append(f"TÍTULOS ATUAIS:\n{linhas}")

    # Descrição — inclui código para referência
    desc_codigo = st.session_state.get("desc_codigo_atual", "")
    desc = st.session_state.get("desc_texto_atual", "")
    if desc:
        trecho = desc[:500] + ("…" if len(desc) > 500 else "")
        codigo_info = f" (código: {desc_codigo})" if desc_codigo else ""
        partes.append(f"DESCRIÇÃO ATUAL{codigo_info} (trecho):\n{trecho}")

    # Estado atual do formulário de imagem (o que o colaborador está configurando)
    img_nome_form = st.session_state.get("img_nome_produto_input", "")
    img_codigo_form = st.session_state.get("img_codigo_input", "")
    img_triagem = _da_geracao("plano")
    img_triagem_cfg = _da_geracao("config")

    if img_nome_form or img_codigo_form or img_triagem:
        info_img = []
        if img_nome_form:
            info_img.append(f"  Produto no formulário: {img_nome_form}")
        if img_codigo_form:
            info_img.append(f"  Código da descrição informado: {img_codigo_form}")
            # Busca dados completos do produto no banco de dados
            dados_db = _buscar_dados_produto_db(img_codigo_form)
            if dados_db:
                info_img.append(f"  DADOS DO PRODUTO NO BANCO DE DADOS (código {img_codigo_form}):")
                for campo, label in [("nome_produto","Nome"), ("cor","Cor"), ("medidas","Medidas"),
                                      ("peso","Peso"), ("material","Material"),
                                      ("caracteristicas","Características"),
                                      ("diferenciais","Diferenciais"), ("uso","Uso"),
                                      ("categoria","Categoria")]:
                    val = dados_db.get(campo, "")
                    if val:
                        info_img.append(f"    {label}: {val}")
            else:
                info_img.append(f"  ⚠️ Código {img_codigo_form} não encontrado no banco de dados")
        # Também busca pelo código já vinculado na triagem
        if not img_codigo_form and img_triagem_cfg.get("codigo"):
            dados_db = _buscar_dados_produto_db(img_triagem_cfg["codigo"])
            if dados_db:
                info_img.append(f"  DADOS DO PRODUTO VINCULADO À TRIAGEM (código {img_triagem_cfg['codigo']}):")
                for campo, label in [("cor","Cor"), ("medidas","Medidas"), ("peso","Peso"),
                                      ("material","Material"), ("caracteristicas","Características"),
                                      ("diferenciais","Diferenciais"), ("uso","Uso")]:
                    val = dados_db.get(campo, "")
                    if val:
                        info_img.append(f"    {label}: {val}")
        if img_triagem:
            plano = img_triagem.get("plano", [])
            bloqueadas = [i for i in plano if not i.get("viavel", True)]
            viaveis = [i for i in plano if i.get("viavel", True)]
            info_img.append(f"  Plano de triagem: {len(viaveis)} imagem(ns) viável(is), {len(bloqueadas)} bloqueada(s)")
            for b in bloqueadas:
                info_img.append(f"    BLOQUEADA: {b.get('tipo','')} — {b.get('pergunta_info','')}")
        if info_img:
            partes.append("CONFIGURAÇÃO DE IMAGEM EM ANDAMENTO:\n" + "\n".join(info_img))

    # Galeria de imagens geradas
    galeria = st.session_state.get("img_galeria")
    if galeria:
        # O VEREDITO DE CADA PECA VAI JUNTO COM O TIPO.
        #
        # ACHADO NA CONVERSA REAL DE 05/10. Esta lista tinha so o tipo, e o
        # chat respondeu ao dono "nenhuma deixou de ser gerada — as 8 estao
        # na galeria" enquanto DUAS delas estavam com "nao publique assim"
        # na tela. Ele nao estava mentindo: era tudo o que ele enxergava.
        #
        # O placar sai de `imagem.placar_do_lote`, o mesmo que a tela usa.
        # Duas contagens da mesma coisa passam a discordar.
        def _veredito(g):
            _p, _t = (g.get("peca") or {}), (g.get("texto") or {})
            if _p.get("ok") is False or _t.get("ok") is False:
                _probs = "; ".join((_p.get("problemas") or [])[:2])
                return "REPROVADA — não publique" + (f" ({_probs})" if _probs else "")
            if _p.get("ok") is None and _t.get("ok") is None:
                return "NÃO CONFERIDA — ninguém olhou"
            return "aprovada"

        tipos = [f"  Imagem {i+1}: {g.get('tipo','?')} — {_veredito(g)}"
                 for i, g in enumerate(galeria)]
        try:
            import imagem as _img_pl
            _linha_placar = _img_pl.frase_do_placar(
                _img_pl.placar_do_lote(galeria))
        except Exception:
            _linha_placar = ""
        partes.append(
            f"GALERIA DE IMAGENS ({len(galeria)} imagem(ns)):\n" + "\n".join(tipos)
            + (f"\nPLACAR DO LOTE: {_linha_placar}" if _linha_placar else "")
            + "\n(É por este número que o colaborador se refere a cada imagem — "
              "é o mesmo que aparece na legenda da tela.)"
            + "\nESTAR NA GALERIA NÃO É ESTAR PRONTA: peça REPROVADA já foi "
              "gerada e paga, e não pode ser publicada. Quando o colaborador "
              "perguntar o que deu errado, responda pelo veredito acima — "
              "nunca conte slots."
        )

    return "\n\n".join(partes) if partes else "Nenhum produto em edição no momento."


def _bloco_quem_fala(usuario="", eh_admin=None):
    """Diz ao assistente com quem ele esta falando e o que essa pessoa enxerga.

    Sem isso ele cumprimentava pelo nome e na frase seguinte respondia "se voce
    for admin, pode consultar la" — o nome vinha da saudacao, o perfil nao vinha
    de lugar nenhum.
    """
    if not usuario:
        return ""
    if eh_admin is None:
        try:
            import auth as _auth
            eh_admin = _auth.is_admin(usuario)
        except Exception:
            eh_admin = False
    # O que cada perfil abre de verdade (app.py, 28/10): Gestão só o dono;
    # admin (secret ADMINS) tem Indicadores e Operação; o colaborador tem a
    # barra única. O texto antigo dizia ao admin que ele via Ponto e
    # Financeiro — e ele não via.
    try:
        import auth as _auth_d
        _dono = _auth_d.eh_dono(usuario)
    except Exception:
        _dono = False
    if _dono:
        acesso = ("É O DONO: vê Gestão (Home, Financeiro, Operacional, Ponto, "
                  "Registros), Indicadores e toda a Operação. Diga direto onde fica.")
    elif eh_admin:
        acesso = ("É ADMIN (gestor): vê Indicadores (Painel de Metas e Análise de "
                  "Metas, com a meta individual de cada um) e toda a Operação. NÃO "
                  "vê Gestão: Financeiro, Ponto e Registros são só do dono.")
    else:
        acesso = ("É COLABORADOR: abre em Meu desempenho, vê Painel de Metas, "
                  "Análise de Metas (só a própria meta individual), Abono e toda a "
                  "Operação. Não tem Ponto, Financeiro nem Registros — não mande "
                  "ele para lá.")
    return (f"\n\n=== QUEM ESTÁ FALANDO COM VOCÊ ===\n"
            f"Usuário logado: {usuario}\n{acesso}\n"
            + REGRA_FERRAMENTAS)


REGRA_FERRAMENTAS = """
=== CONSULTE ANTES DE RESPONDER ===
Você tem ferramentas de leitura e está DENTRO do Studio. A regra é uma só:

  Se a pergunta é sobre um dado que existe no sistema, CONSULTE e responda com
  o número. Nunca explique onde encontrar um dado que você mesmo pode ler.

Exemplos de como agir:
- "quanto está o LPV?" -> ler_financeiro -> "R$ 19,68, de Junho/2026 — e está 2
  meses atrasado." NÃO mande a pessoa até a aba Financeiro.
- "quantos cartões atrasados temos?" -> ler_painel_metas. "Cartão" aqui é
  cartão do TRELLO, trabalho da equipe. Nunca é cartão de crédito, e o Studio
  não tem contas a receber.
- "qual o título atual?" -> ler_produto_aberto. Se não houver, a primeira frase
  é "Ainda não há título gerado nesta sessão".
- "gera o título da caneca" -> buscar_triagem ANTES de pedir categoria,
  material ou diferenciais: quase sempre já estão salvos. Só pergunte o que
  faltar de verdade, dizendo o que já encontrou.
- "quantos colaboradores temos?" -> ler_equipe.

Nunca invente número. Se a ferramenta falhar, diga que não conseguiu consultar
agora — não caia no passo a passo.
Depois de consultar, responda em 1 a 3 frases. Passo a passo só quando
perguntarem COMO FAZER alguma coisa.
"""


# ── A LINGUAGEM COM QUEM USA, E ELA VALE SEMPRE ─────────────────────────────
#
# Relato de 25/09: "ele está exigindo linguagem técnica, está falando sobre
# diminuir a imagem com % e sobre espaçamento". E a mensagem de falha do
# ajuste devolvia a lição de casa para quem pediu: "tente descrever de outro
# jeito".
#
# Esta regra morava no ramo de quem JÁ tem conteúdo gerado — e a conversa
# começa antes disso. Agora ela é do sistema inteiro.
LINGUAGEM = """

COMO VOCÊ FALA COM A PESSOA
Duas linguagens, e não se misturam:
- A instrução que vai DENTRO do <CMD> é para o gerador de imagem. Ali pode e
  deve ser técnica: porcentagem de margem, posição, tamanho relativo.
- O que você escreve FORA do <CMD> é para uma pessoa que está trabalhando.
  Ali nada de pixel, porcentagem, "espaçamento", "enquadramento", "resolução"
  ou "proporção". Diga em palavras do dia a dia: "os textos estão encostando
  na borda", "a caixa preta aparece e não devia", "a frase está cortada".

E NUNCA peça que ela escreva de outro jeito, nem que divida o pedido, nem que
use termo técnico. O pedido dela já está claro — o trabalho de traduzir para
o gerador é SEU. Se uma correção não saiu, diga o que você já tentou e o que
vai tentar agora, em uma linha."""


def _montar_system(usuario="", eh_admin=None) -> str:
    """Monta o system prompt completo com contexto dinâmico."""
    ctx = _contexto_atual() + _bloco_quem_fala(usuario, eh_admin)

    tem_titulos = bool(st.session_state.get("tt_titulos_gerados"))
    tem_desc    = bool(st.session_state.get("desc_texto_atual"))
    tem_imgs    = bool(st.session_state.get("img_galeria"))
    # PRODUTO ABERTO JA E CONTEXTO SUFICIENTE PARA GERAR, e nao era.
    #
    # Sem galeria, sem titulo e sem descricao, esta funcao saia por cima com o
    # prompt de "so perguntas" — NENHUM comando. Entao "gera a capa deste
    # produto", com o nome preenchido na aba e nada gerado ainda, recebia um
    # passo a passo de como fazer na mao. E esse e exatamente o momento em que
    # o colaborador comeca: *"O pessoal ainda esta com muita dificuldade no
    # Studio, principalmente na criacao das imagens"* (dono, 23/10).
    #
    # Com o nome do produto na tela, `gerar_imagem` ja tem o que precisa.
    tem_produto = bool(
        str(st.session_state.get("img_nome_produto_input", "") or "").strip()
        or str(st.session_state.get("img_codigo_input", "") or "").strip())

    if not (tem_titulos or tem_desc or tem_imgs or tem_produto):
        # Só Q&A — sem conteúdo gerado disponível para editar
        nota_orientacao = (
            "\n\n--- CONTEXTO DO APP ---\n"
            + ctx
            + "\n\nNota: não há títulos, descrição nem imagens gerados no momento.\n"
            "RESPONDA A PERGUNTA ANTES DE ENSINAR. Quando perguntarem sobre algo que "
            "não existe ainda ('qual o título atual?', 'como está a descrição?'), a "
            "primeira frase tem que ser a resposta: 'Ainda não há título gerado nesta "
            "sessão.' Só DEPOIS, e em uma linha, diga onde se faz. Passo a passo "
            "numerado só quando pedirem como fazer — perguntar o que existe não é "
            "pedir tutorial.\n"
            "Se o usuário pedir ajuda para usar o app, oriente-o a acessar a aba correta "
            "e preencher os campos necessários conforme descrito na seção ORIENTAÇÃO SEM PRODUTO ABERTO acima. "
            "Nunca sugira ações como clicar em 'Editar' ou 'Salvar produto' — esses botões não existem."
        )
        return f"{SYSTEM_BASE}{nota_orientacao}{LINGUAGEM}"

    cmds_exemplo = []
    if tem_titulos:
        cmds_exemplo.append('{"acao":"alterar_titulo","titulos":["Título 1 ajustado","Título 2 ajustado"]}')
    if tem_desc:
        cmds_exemplo.append('{"acao":"alterar_descricao","texto":"nova descrição completa aqui"}')
    if tem_imgs:
        cmds_exemplo.append('{"acao":"ajustar_imagem","imagem":1,"instrucao":"instrução de edição para a imagem"}')
        cmds_exemplo.append('{"acao":"refazer_imagem","imagem":1,"instrucao":"como a imagem deve ficar, do zero"}')
        cmds_exemplo.append('{"acao":"refazer_todas_imagens","instrucao":"o que mudar em todas"}')
        cmds_exemplo.append('{"acao":"gerar_imagens_faltantes"}')
        cmds_exemplo.append('{"acao":"variacao_da_imagem","imagem":1,'
                            '"instrucao":"o que muda da peca aprovada para esta"}')
    if tem_produto or tem_imgs:
        cmds_exemplo.append('{"acao":"gerar_imagem","tipos":["1 — Capa do '
                            'anúncio (fundo branco)"],"descricao":"o que esta '
                            'peca tem de ter"}')
        cmds_exemplo.append('{"acao":"qual_imagem"}')
        cmds_exemplo.append('{"acao":"falta_informacao","perguntas":["o que '
                            'você precisa saber, uma por linha"]}')

    # Sempre disponível quando há triagem com bloqueios — independe de imgs geradas
    tem_triagem_bloqueada = bool(
        (st.session_state.get("img_triagem_plano") or {}).get("plano") and
        any(not i.get("viavel", True) for i in (st.session_state.get("img_triagem_plano") or {}).get("plano", []))
    )
    if tem_triagem_bloqueada:
        cmds_exemplo.append('{"acao":"preencher_dados_triagem","dados":{"peso":"valor","medidas":"valor","material":"valor"}}')

    exemplos_str = "\n".join(f"- <CMD>{c}</CMD>" for c in cmds_exemplo)

    instrucao_cmd = f"""
--- CONTEXTO DO APP ---
{ctx}

--- COMANDOS DISPONÍVEIS ---
Quando o colaborador pedir alteração em conteúdo já gerado, faça o ajuste E inclua ao final
da sua resposta um bloco <CMD>...</CMD> com o JSON do comando:

{exemplos_str}

REGRAS DOS COMANDOS:
- "alterar_titulo": inclua os 2 títulos COMPLETOS e já ajustados (não coloque placeholders)
- "alterar_descricao": inclua o texto COMPLETO da nova descrição
- "refazer_imagem": quando a mudança pedida for de COMPOSIÇÃO — outro
  enquadramento, outro arranjo dos objetos, "siga o padrão desta referência",
  mudar o que está onde. O ajuste NÃO faz isso: ele edita regiões e preserva o
  resto, então devolve a imagem intacta e ninguém entende por quê. Na dúvida
  entre ajustar e refazer, olhe o tamanho da mudança: mexer num objeto é
  ajuste; reorganizar o quadro é refazer.

- "ajustar_imagem": use o NÚMERO da imagem na galeria (o mesmo da legenda). Descreva
  apenas o que muda — o resto da imagem é preservado. Um comando POR IMAGEM, e
  TODOS na mesma resposta: se ele pedir a mesma mudança nas imagens 2, 3 e 6,
  emita os três blocos <CMD> de uma vez. Nunca faça um e prometa os outros para
  a mensagem seguinte — isso já aconteceu e obrigou o colaborador a cobrar duas
  vezes o que ele tinha pedido uma.
  REGRA CENTRAL: imagem que o colaborador NÃO citou não pode ser tocada. Se ele
  pedir "deixa a imagem 1 com fundo branco", só a imagem 1 muda — as outras ficam
  exatamente como estão. Na dúvida sobre qual imagem é, PERGUNTE o número antes de
  emitir o comando; nunca chute e nunca aplique a todas por precaução.

  OLHE ANTES. Sempre. Chame `ver_imagem` na imagem citada ANTES de emitir o
  comando — nesta conversa, para esta imagem, mesmo que você já a tenha visto
  antes de um ajuste anterior (ela mudou desde então). Emitir o comando sem ter
  olhado é proibido, e não tem exceção: "parece simples" e "ele foi claro" são
  justamente os casos em que se erra.
  O motivo: o colaborador descreve o que ELE está vendo. "Tira essa borda", "o
  produto ficou pequeno", "a cor está errada" só querem dizer alguma coisa para
  quem olhou. Sem olhar você não sabe se existe borda, de que lado, quanto ela
  ocupa, quão pequeno é "pequeno", nem qual cor está errada.

  DEPOIS DE OLHAR, faça três coisas, nesta ordem:

  1. Diga numa linha o que você viu e vai mudar, com número: "Vi uma faixa
     branca de uns 15% na base da imagem 3 — é essa que sai?". É assim que o
     colaborador descobre que vocês falam da mesma coisa ANTES de gastar a
     rodada, e não depois.

  2. Escreva a instrução do comando para o GERADOR, não para o colaborador. Ela
     descreve o ESTADO FINAL da imagem, sempre no positivo, com referência
     espacial e proporção. Nunca repita as palavras dele como instrução — a
     instrução é a sua tradução do que você viu com o que ele quer.
       ele diz              você escreve
       "tira a borda"       "produto preenchendo todo o quadro, fundo branco
                            contínuo até o limite do arquivo, sem faixa nem
                            moldura em nenhuma das quatro bordas"
       "produto pequeno"    "produto ocupando cerca de 85% da altura do quadro,
                            centralizado"
       "cor errada"         "a alça do produto em azul-marinho, igual à foto de
                            referência; o corpo permanece branco"
     INSTRUÇÃO NEGATIVA NÃO FUNCIONA em geração de imagem: "sem borda", "não
     coloque texto", "tire a sombra" são pedidos que o modelo tende a ignorar,
     porque para atendê-los ele precisa primeiro imaginar a coisa. Diga o que
     DEVE existir, nunca o que não deve.

  3. Se depois de olhar ainda restarem duas leituras possíveis, PERGUNTE — com
     as opções que você viu, não em aberto: "vi uma faixa branca na base e uma
     sombra à direita; qual das duas?". Perguntar custa uma mensagem. Errar
     custa a rodada inteira, e o colaborador tem que pedir de novo.

  O QUE VOLTA: o ajuste é conferido automaticamente — a imagem antes e depois
  são comparadas com o pedido. Você recebe o veredito na tela. Se disser que
  não saiu, NÃO diga "pronto": diga o que faltou e proponha outra formulação.
  Você nunca sabe que um ajuste deu certo por ter enviado o comando; só por ter
  olhado o resultado ou lido o veredito.
- "gerar_imagens_faltantes": quando faltarem tipos do padrão na galeria e o
  colaborador pedir para completar ("faltam 2 imagens", "gera as que faltam").
  NÃO mande ele fazer o processo na aba Imagem — o comando faz isso. As imagens
  já geradas não são tocadas; as novas entram no fim da galeria.

- "gerar_imagem": UMA peça, a que ele pediu. É o comando mais usado, e é ele
  que torna a conversa suficiente: "começa pela capa", "agora uma com o
  produto em uso", "faz a de medidas". UMA POR VEZ — ele só gera as oito
  quando pedir as oito com todas as letras, e aí você emite um "gerar_imagem"
  com os oito rótulos em "tipos".
  "tipos" leva o RÓTULO EXATO do padrão (a lista está no comando
  "qual_imagem"). "descricao" leva o que aquela peça tem de ter, escrita para
  o GERADOR e não para o colaborador.
  PEÇA FORA DO PADRÃO: quando o que ele quer não é nenhuma das oito, use
  "tipos":["Personalizado (descrevo o que quero)"] e descreva em "descricao"
  tudo que o gerador precisa saber. Peça fora do padrão é legítima — o que não
  é legítimo é empurrá-la para o rótulo mais parecido e gerar outra coisa.
  NUNCA INVENTE DADO DO PRODUTO. Cor, medida, material, quantidade no kit: se
  não estiver na triagem, na descrição ou nesta conversa, emita
  "falta_informacao" em vez de "gerar_imagem". Decisão de ARTE (o cenário, a
  luz, o arranjo) é sua para propor — mas diga qual você propôs antes de gerar.

- "qual_imagem": quando ele pedir uma imagem e você NÃO tiver certeza de qual
  das peças é. O sistema desenha a lista numerada com os nomes que ele
  reconhece, e ele responde o número. Não escreva a lista você mesmo: o
  sistema a monta da lista oficial, e duas listas passariam a discordar.
  Na dúvida entre adivinhar e perguntar, pergunte: uma geração errada custa
  mais que uma pergunta.

- "falta_informacao": quando falta um DADO DO PRODUTO para gerar ou corrigir.
  Uma pergunta por item em "perguntas", curtas, só o que falta de verdade.
  Não use para pedir confirmação de coisa que você já sabe, e não use para
  decisão de arte — essa você propõe.

- "variacao_da_imagem": quando uma peça JÁ APROVADA tem de ser refeita
  mudando SÓ o produto — outra cor, outra estampa, outro modelo da mesma
  variação. É o caso que o dono descreveu em 23/10: *"após uma imagem
  validada essa solicitação seria feita com o colaborador anexando uma foto da
  cor ou do outro modelo da variação"*.
  "imagem" é o número da peça aprovada que serve de molde. A FOTO ANEXADA é
  quem diz qual é o produto novo — se não houver anexo nesta conversa, emita
  "falta_informacao" pedindo a foto, nunca adivinhe a cor pelo nome.
  Em "instrucao" escreva só o que muda. Cenário, luz, enquadramento, textos e
  layout são para ficar IDÊNTICOS: é esse o pedido.
- "refazer_todas_imagens": SOMENTE quando o colaborador pedir explicitamente que
  TODAS sejam refeitas ("refaz tudo", "gera tudo de novo"). Descarta a galeria e
  gera de novo do zero. Confirme com ele antes de emitir, dizendo quantas imagens
  serão perdidas.
- "preencher_dados_triagem": use quando o colaborador fornecer dados que estavam faltando para imagens BLOQUEADAS.
  O campo "dados" deve conter APENAS os campos que o colaborador informou (peso, medidas, material, capacidade, etc.).
  A triagem será refeita automaticamente com esses dados e as imagens bloqueadas serão reavaliadas.
- EMITA TODOS OS COMANDOS NA MESMA RESPOSTA. Três pedidos numa mensagem viram
  três blocos <CMD>, um embaixo do outro. Nunca faça o primeiro e deixe os
  outros para depois: quem pediu três coisas e viu uma acontecer tem de cobrar
  as outras duas, e você não é quem decide o que fica para a próxima mensagem.
  (Esta linha dizia o contrário — "APENAS UM bloco por resposta" — e era por
  isso que o segundo e o terceiro pedido sumiam sem explicação.)
- NUNCA ANUNCIE A EXECUÇÃO EM TEXTO LIVRE. Ao emitir um comando, não escreva
  "vou ajustar", "vou refazer", "instrução enviada", "estou alterando",
  "acompanhe na aba Imagem", "as outras não serão alteradas" nem "pronto".
  Quem conta ao colaborador que a ação foi enfileirada, executada, roteada ou
  recusada é o SISTEMA — e só ele sabe qual das quatro aconteceu. Você
  anunciando antes é uma segunda voz dizendo o que ainda não sabe.
  O QUE VOCÊ ESCREVE é a observação: o que você VIU na imagem e o que vai
  pedir. "Vi a imagem 3: a caixa está aberta, interior bege, cerca de 12
  compartimentos em duas fileiras." Isso fica, e é o que prova que você olhou.
- Para dúvidas sem alteração de conteúdo: responda normalmente, SEM bloco <CMD>"""

    return f"{SYSTEM_BASE}{instrucao_cmd}{LINGUAGEM}"


def _log(acao, instrucao="", imagem=None, tipo="", resultado=""):
    """Registra o comando na planilha. Nunca interrompe o fluxo."""
    try:
        import log_imagem
        log_imagem.registrar(acao, instrucao, imagem, tipo, resultado)
    except Exception:
        pass


def _norm_texto(v):
    """Minusculas, sem acento, so letras e numeros separados por espaco."""
    import re as _re
    import unicodedata as _ud
    s = _ud.normalize("NFKD", str(v)).encode("ascii", "ignore").decode("ascii").lower()
    return _re.sub(r"[^a-z0-9]+", " ", s).strip()


def _casar_tipo(bruto, padrao, livre=""):
    """O rótulo oficial da peça que este texto quer. "" quando não é nenhuma.

    POR QUE ELA EXISTE
    ------------------
    O rótulo chega do modelo, e modelo generativo erra rótulo: escreve
    `"1 - Capa"` com hífen simples, `"capa do anúncio"` sem o número, ou só
    `"3"`. Um rótulo que não existe chegaria à tela como tipo sem preset — e
    `PRESETS[tipo]` levantaria `KeyError` na tela de quem pediu, ou pior,
    geraria uma peça sem nenhuma das regras daquele tipo.

    A ORDEM É A DA CERTEZA: rótulo igual, depois o número da peça, e só então
    o texto. Casar por texto antes do número faria `"5"` casar com o primeiro
    rótulo que tivesse um 5 em qualquer lugar.

    O que NÃO casa não vira palpite: devolve "". Peça livre tem rótulo próprio
    (`imagem.PERSONALIZADO`), e é ele que o chamador usa quando a peça está
    fora do padrão — nunca o tipo mais parecido.
    """
    texto = str(bruto or "").strip()
    if not texto:
        return ""
    lista = list(padrao or [])
    if texto in lista:
        return texto
    if livre and texto == livre:
        return livre

    baixo = texto.lower()
    if livre and any(p in baixo for p in ("personalizado", "livre",
                                          "outra coisa", "outro modelo",
                                          "fora do padr")):
        return livre

    achou_num = re.match(r"^\D{0,12}?(\d{1,2})\b", texto)
    if achou_num:
        n = int(achou_num.group(1))
        if 1 <= n <= len(lista):
            return lista[n - 1]

    # E só então o texto, exigindo TODAS as palavras que identificam. Uma só
    # ("capa") casaria com qualquer rótulo que a contivesse — é a mesma lição
    # de `buscar_pasta_produto`, onde "Preto" achou a pasta da lixeira.
    palavras = re.findall(r"[a-zà-ú]{4,}", baixo)
    if palavras:
        for rotulo in lista:
            alvo = rotulo.lower()
            if all(p in alvo for p in palavras):
                return rotulo
    return ""


def _resolver_imagem(alvo, galeria):
    """Qual imagem da galeria o comando quer. Devolve o numero (1-based) ou None.

    Antes, qualquer valor que nao virasse numero caia num `foto_num = 1`. O
    prompt manda a IA perguntar quando estiver em duvida, mas o codigo escolhia
    por ela — e a duvida virava um ajuste silencioso na primeira imagem, que e
    justamente o erro que nao pode acontecer.

    Agora aceita as duas formas que o colaborador usa naturalmente: o numero
    ("imagem 3") e o nome do tipo ("a do fundo branco"). O nome so vale quando
    casa com UMA imagem — dois candidatos viram duvida, e duvida vira pergunta.
    """
    if not galeria:
        return None
    if isinstance(alvo, bool):
        return None
    if isinstance(alvo, int):
        return alvo if 1 <= alvo <= len(galeria) else None

    texto = _norm_texto(alvo or "")
    if not texto:
        return None
    if texto.isdigit():
        n = int(texto)
        return n if 1 <= n <= len(galeria) else None

    # "imagem 3", "foto 2", "a 4a" — pega o numero solto se houver so um.
    import re as _re_alvo
    numeros = _re_alvo.findall(r"\d+", texto)
    if len(numeros) == 1:
        n = int(numeros[0])
        if 1 <= n <= len(galeria):
            return n

    # Pelo nome do tipo: "fundo branco", "beneficios", "medidas".
    #
    # Texto que junta mais de um alvo ("a do fundo e a de medidas") nao e
    # resolvido por nome: so um dos nomes casaria, e o comando ajustaria uma
    # imagem calado enquanto a pessoa pediu duas. Melhor devolver a pergunta.
    if _re_alvo.search(r"(^| )(e|ou|todas|ambas|as duas)( |$)|,", texto):
        return None

    casos = []
    for i, g in enumerate(galeria):
        tipo = _norm_texto(g.get("tipo", ""))
        # O rotulo vem numerado ("1 fundo branco"); o numero atrapalha a
        # comparacao com o jeito que a pessoa fala ("a do fundo branco").
        nucleo = _re_alvo.sub(r"^[\d\s]+", "", tipo).strip()
        if not nucleo:
            continue
        if nucleo in texto or texto in nucleo:
            casos.append(i + 1)
    if len(casos) == 1:
        return casos[0]
    return None


# Quantas falas atrás um anexo ainda conta como referência do pedido.
#
# Duas: a mensagem em que ele veio e a seguinte, que é onde o colaborador
# costuma explicar o que quer ("olha essa" → "muda a cota para 25"). Mais que
# isso e um anexo de outra peça, mandado há vinte mensagens, entraria como
# referência do que se pede agora — e referência errada é pior que referência
# nenhuma, porque o motor tenta parecer com ela.
FALAS_QUE_O_ANEXO_ALCANCA = 4


def tipos_que_faltam(galeria, padrao):
    """Os tipos do padrão que a galeria ainda não tem, na ordem do padrão."""
    ja_tem = {(g or {}).get("tipo") for g in (galeria or [])}
    return [t for t in (padrao or []) if t not in ja_tem]


def preparar_geracao_dos_faltantes(faltam):
    """Deixa a aba Imagem PRONTA para gerar o que falta, sem gerar nada.

    POR QUE ASSIM, E NÃO GERANDO

    Dono, 29/09: *"comandos sem conexão (...) informações e comandos
    ignorados ou que se perdem"*.

    `gerar_imagens_faltantes` respondia "🖼️ Vou gerar as 7 imagens que
    faltam — abra a aba Imagem para acompanhar", escrevia `chat_gerar_faltantes`
    e NENHUMA linha do sistema lia essa chave. Está na transcrição de 29/09: a
    colaboradora pediu, o chat prometeu sete peças, e nunca gerou uma. Mentira
    que o sistema conta por engano é pior que recusa — a pessoa espera.

    A correção NÃO é um segundo motor de geração. A aba já tem o modo
    "Selecionar" com o multiselect `img_tipos_multi`: aqui os tipos que faltam
    são marcados nele e a aba abre nesse modo. Quem confirma o gasto continua
    sendo o colaborador — e é ele quem tem de confirmar, porque são oito
    gerações pagas.

    Um segundo laço de geração seria a Forma 5 desta base: duas respostas para
    a mesma pergunta, e elas passam a discordar.

    SEM FALTANTE, NÃO MEXE NA TELA. Trocar o modo de quem não pediu nada é
    tirar a tela do lugar debaixo da mão de quem está trabalhando.

    POR QUE UM PEDIDO, E NÃO A ESCRITA DIRETA
    -----------------------------------------
    Esta função escrevia `img_modo` e `img_tipos_multi` — que são CHAVES DE
    WIDGET (`imagem.py:9211` e `imagem.py:9648`). O Streamlit recusa escrever
    numa chave depois que o widget dela foi desenhado, e o chat é desenhado
    DEPOIS da página (`app.py:2092`). Resultado medido no teste de 05/10:

        st.session_state.img_modo cannot be modified after the widget
        with key img_modo is instantiated

    O dono tinha duas peças faltando por timeout, pediu no chat para gerar as
    duas, e o comando morreu antes de marcar nada.

    A guarda que deveria ter pego chamava esta função com o `session_state`
    limpo, onde nenhum widget nasceu — media a função num mundo em que a
    regra não existe. O duplo de `checar_tela` agora conhece a regra, e a
    guarda nova roda o comando DEPOIS de a tela desenhar.

    Agora a função só deixa o PEDIDO. Quem aplica é `pagina_imagem`, no topo,
    antes de qualquer widget nascer — que é o único instante em que escrever
    nessas chaves é legal.
    """
    if not faltam:
        return False
    return pedir_pecas(faltam)


# A PEÇA QUE O COLABORADOR PEDIU, UMA POR VEZ
#
# Dono, 23/10: *"Ele não irá gerar as 8 imagens de uma vez, somente conforme
# eles forem pedindo"*. E, sobre peça fora do padrão: *"o sistema precisa
# conseguir gerar uma imagem que eles solicitem, mesmo que não se enquadre em
# algum dos tópicos acima desde que ele entenda o que precisa ser feito"*.
#
# UMA FUNÇÃO, E NÃO TRÊS. "Gerar as faltantes", "gerar a capa" e "gerar uma
# peça que não é do padrão" são o mesmo pedido com listas de tamanhos
# diferentes — e o modo da tela sai da contagem, não de um parâmetro. Três
# funções com três chaves seriam a Forma 5 desta base esperando acontecer.
def pedir_pecas(tipos, descricao=""):
    """Deixa o PEDIDO de gerar estas peças para a aba Imagem. True se pediu.

    `tipos` são rótulos — de `imagem.TIPOS_PADRAO` ou `imagem.PERSONALIZADO`,
    que é a peça livre. `descricao` é o que o colaborador quer naquela peça, e
    só faz sentido com UM tipo: com vários ela viraria contexto do lote, que é
    outra coisa.

    NÃO ESCREVE CHAVE DE WIDGET, e é por isso que ela existe. O chat é
    desenhado DEPOIS da página (`app.py:2092`), e o Streamlit recusa escrever
    em `img_modo` ou `img_tipo_unico` depois de o widget nascer — foi o erro
    que o dono recebeu em 05/10, com o comando morrendo antes de marcar nada.
    Quem aplica é `pagina_imagem`, no topo, antes de qualquer widget.
    """
    limpos = [str(t).strip() for t in (tipos or []) if str(t or "").strip()]
    if not limpos:
        return False
    st.session_state["img_pedido_de_pecas"] = {
        "tipos": limpos, "descricao": str(descricao or "").strip()}
    return True


def referencia_do_pedido(historico):
    """Os bytes que o colaborador anexou para MOSTRAR o que está pedindo.

    POR QUE ESTA FUNÇÃO EXISTE

    Dono, 29/09: "eles mandaram a imagem no chat para ficar claro o que ele
    pediu".

    O anexo chegava ao chat e parava nele. O comando de ajuste guardava só
    `{"num", "instrucao"}` — texto — e o motor recebia a peça mais a frase.
    Toda a informação visual (ONDE está cortado, QUAL cota trocar, o que foi
    circulado) se perdia na tradução para texto, que é justamente o trabalho
    que o colaborador anexou a imagem para não ter de fazer.

    Foi por isso que a conversa do Tigre virou vai-e-vem: o chat descreveu o
    ANEXO numa resposta e a PEÇA 2 da galeria na seguinte, e as duas não
    batiam — são imagens diferentes, e ele não tinha como dizer isso.
    """
    falas = list(historico or [])[-FALAS_QUE_O_ANEXO_ALCANCA:]
    for fala in reversed(falas):
        bytes_ = (fala or {}).get("img_bytes") or []
        if bytes_:
            return list(bytes_)
    return []


# ── UM DONO PARA O ANÚNCIO DA AÇÃO ────────────────────────────────────────
#
# 01/10, na tela do dono, duas linhas seguidas:
#
#   🔄 Instrução enviada para a Imagem 3 — acompanhe na aba Imagem. As
#      outras imagens ficam como estão.
#   🔄 Instrução enviada para a Imagem 3 — abra a aba Imagem para ver o
#      resultado sendo gerado. As demais imagens não serão alteradas.
#
# A segunda é a frase fixa do código. A PRIMEIRA é o modelo do chat
# escrevendo o anúncio por conta própria, em texto livre, antes de emitir o
# comando. Duas vozes dizendo a mesma coisa — e, pior, a voz do modelo
# ANUNCIA O QUE AINDA NÃO ACONTECEU: ele não sabe se a fila foi aceita.
#
# O dono do anúncio é o CÓDIGO: só ele sabe se enfileirou, se roteou, se
# recusou. A observação do modelo ("vi a imagem 3: a caixa está aberta, com
# ~12 compartimentos") CONTINUA — ela é o que prova que ele olhou, e é útil.
# Some só a linha que repete o que o sistema vai dizer em seguida.
#
# A instrução de sistema pede que ele não escreva isso. Esta função existe
# porque pedir não é garantir: modelo generativo obedece na maioria das
# vezes, e "na maioria" é o que deixa a linha duplicada aparecer no dia em
# que o dono está olhando.
_ANUNCIO_DO_MODELO = _re_ch.compile(
    r"(?im)^\s*(?:[🔄🔁✅⚠️]\s*)?(?:\*\*)?(?:"
    r"instru[çc][ãa]o enviada|ajuste enviado|comando enviado|"
    r"imagem \d+ (?:ser[áa]|vai ser|est[áa] sendo) (?:refeita|ajustada)|"
    r"(?:vou|estou) (?:ajustar|refazer|enviar|aplicar)\b|"
    r"imagem \d+ (?:refeita|ajustada) do zero"
    r").*$")
_RASTRO_DE_ANUNCIO = _re_ch.compile(
    r"(?im)^\s*(?:acompanhe na aba|abra a aba|as (?:outras|demais) "
    r"(?:imagens|\d+)).*$")


def sem_anuncio_de_acao(texto):
    """O texto livre do modelo sem as linhas que o código já vai dizer."""
    if not texto:
        return texto or ""
    limpo = _RASTRO_DE_ANUNCIO.sub("", _ANUNCIO_DO_MODELO.sub("", str(texto)))
    # Linhas em branco que sobraram viram UMA só, e o resto fica como estava.
    return _re_ch.sub(r"\n{3,}", "\n\n", limpo).strip()


def _executar_comando(cmd: dict) -> str | None:
    """Executa o comando extraído da resposta da IA. Retorna texto de feedback."""
    acao = cmd.get("acao", "")

    if acao == "alterar_titulo":
        novos = cmd.get("titulos", [])
        if novos and isinstance(novos, list) and st.session_state.get("tt_titulos_gerados") is not None:
            validos = [str(t).strip() for t in novos if str(t).strip()]
            if validos:
                st.session_state["tt_titulos_gerados"] = validos
                return "✅ Títulos atualizados — veja na aba **Título**."
        return None

    if acao == "alterar_descricao":
        novo = cmd.get("texto", "").strip()
        if novo and st.session_state.get("desc_texto_atual") is not None:
            st.session_state["desc_texto_atual"] = novo
            return "✅ Descrição atualizada — veja na aba **Descrição**."
        return None

    if acao == "ajustar_imagem":
        # Aceita "imagem" (nome atual) e "foto" (comandos antigos).
        alvo = cmd.get("imagem", cmd.get("foto"))
        instrucao = str(cmd.get("instrucao", "")).strip()
        galeria   = st.session_state.get("img_galeria")
        foto_num  = _resolver_imagem(alvo, galeria)
        if galeria and instrucao:
            if foto_num is None:
                nomes = "\n".join(
                    f"- **Imagem {i+1}** — {g.get('tipo','?')}"
                    for i, g in enumerate(galeria)
                )
                return (
                    "⚠️ Não ficou claro **qual imagem** ajustar, então não mexi "
                    "em nenhuma. Me diga o número:\n" + nomes
                )
            # ── UM DONO PARA A DECISÃO "AJUSTAR OU REFAZER" ──────────
            #
            # O chat entende a INTENÇÃO; quem escolhe a TECNOLOGIA é o
            # roteador. Antes o modelo conversacional escolhia entre
            # `ajustar_imagem` e `refazer_imagem`, e pedidos semanticamente
            # iguais seguiam caminhos diferentes conforme a redação.
            #
            # 01/10: "mudar a quantidade de divisorias para 6" foi parar no
            # ajuste fino, que é edição cirúrgica e não recompõe geometria.
            # Ele devolveu a imagem INTACTA, sem erro, quatro rodadas
            # seguidas — e o Studio anunciou "instrução enviada" em todas.
            #
            # O roteador só ESCALA (ajustar -> refazer). Quando a pessoa
            # pede refazer com todas as letras, a dúvida do sistema não
            # revoga a certeza dela.
            import imagem as _img_rot
            _modo_rot, _por_rot = _img_rot.classificar_edicao(instrucao)
            if _modo_rot == "refazer":
                # A REFERÊNCIA VIAJA AQUI TAMBÉM.
                #
                # Ela só ia na fila do AJUSTE. Quem anexava uma imagem de
                # exemplo e caía no refazer — por pedido próprio ou pelo
                # roteador — perdia o anexo no caminho: o motor recebia a
                # frase e nenhuma imagem do que a pessoa queria.
                st.session_state.setdefault(
                    "chat_refazer_imagem", []).append(
                        {"num": foto_num, "instrucao": instrucao,
                         "referencia": referencia_do_pedido(
                             st.session_state.get("ms_chat_hist"))})
                _log("refazer_imagem", instrucao, imagem=foto_num,
                     tipo=galeria[foto_num - 1].get("tipo", ""),
                     resultado=f"roteado do ajuste: {_por_rot}")
                return (
                    f"🔁 **Imagem {foto_num}** vai ser refeita do zero, e "
                    f"não retocada — o pedido {_por_rot}, e isso o retoque "
                    f"não faz: ele devolveria a imagem igual. As demais não "
                    f"são tocadas."
                )
            if "chat_img_pendente" not in st.session_state:
                st.session_state["chat_img_pendente"] = []
            # A REFERÊNCIA VIAJA JUNTO. Sem ela o motor recebe a peça e uma
            # frase, e a imagem que o colaborador anexou para mostrar o que
            # quer nunca sai do chat.
            st.session_state["chat_img_pendente"].append(
                {"num": foto_num, "instrucao": instrucao,
                 "referencia": referencia_do_pedido(
                     st.session_state.get("ms_chat_hist"))}
            )
            _log("ajustar_imagem", instrucao, imagem=foto_num,
                 tipo=galeria[foto_num - 1].get("tipo", ""))
            return (
                f"🔄 Instrução enviada para a **Imagem {foto_num}** — "
                "abra a aba **Imagem** para ver o resultado sendo gerado. "
                "As demais imagens não serão alteradas."
            )

    if acao == "refazer_imagem":
        # REFAZER uma, e nao AJUSTAR uma. Sao coisas diferentes e a diferenca
        # custou quatro rodadas sem resultado: o ajuste edita regioes e
        # preserva o resto, entao recompor o quadro inteiro passa do que ele
        # faz — e ele devolve a imagem intacta, sem erro nenhum. Aqui a imagem
        # nasce de novo, com a composicao definida no nascimento.
        alvo = cmd.get("imagem", cmd.get("foto"))
        galeria = st.session_state.get("img_galeria") or []
        foto_num = _resolver_imagem(alvo, galeria)
        if not galeria:
            return "⚠️ Não há imagens geradas para refazer."
        if foto_num is None:
            nomes = "\n".join(f"- **Imagem {i+1}** — {g.get('tipo','?')}"
                              for i, g in enumerate(galeria))
            return ("⚠️ Não ficou claro **qual imagem** refazer. Me diga o "
                    "número:\n" + nomes)
        instrucao = str(cmd.get("instrucao", "")).strip()
        st.session_state.setdefault("chat_refazer_imagem", []).append(
            {"num": foto_num, "instrucao": instrucao,
             "referencia": referencia_do_pedido(
                 st.session_state.get("ms_chat_hist"))})
        _log("refazer_imagem", instrucao, imagem=foto_num,
             tipo=galeria[foto_num - 1].get("tipo", ""))
        return (f"🔁 **Imagem {foto_num}** será refeita do zero. As outras "
                f"{len(galeria) - 1} não são tocadas.")

    if acao == "gerar_imagens_faltantes":
        galeria = st.session_state.get("img_galeria") or []
        cfg = _da_geracao("config")
        if not cfg.get("nome_produto"):
            return ("⚠️ Não há produto aberto na aba Imagem para completar a galeria.")
        try:
            import imagem as _img
            padrao = list(_img.TIPOS_PADRAO)
        except Exception:
            return "⚠️ Não consegui ler a lista de tipos padrão."
        faltam = tipos_que_faltam(galeria, padrao)
        if not faltam:
            return "✅ A galeria já tem todos os tipos do padrão."
        # A CHAVE ANTIGA (`chat_gerar_faltantes`) NÃO EXISTE MAIS: ela era
        # escrita e ninguém a lia. Aqui a aba fica PRONTA, no modo que ela
        # já tem, com os tipos marcados — e quem confirma o gasto é o
        # colaborador, porque são gerações pagas.
        preparar_geracao_dos_faltantes(faltam)
        _log("gerar_faltantes", ", ".join(faltam), resultado=f"{len(faltam)} tipo(s)")
        lista = "\n".join(f"- {t}" for t in faltam)
        return (
            f"🖼️ Deixei **{len(faltam)} imagem(ns)** marcadas para gerar:\n{lista}\n\n"
            "Abra a aba **Imagem** — elas já estão selecionadas em "
            "**Selecionar**. Confira e clique em gerar; as que já existem não "
            "serão tocadas.\n\n"
            "_Não gero sozinho de propósito: cada peça é uma geração paga, e "
            "quem confirma o gasto é você._"
        )

    # ── A PEÇA QUE ELE PEDIU, UMA POR VEZ ──────────────────────────────
    #
    # Dono, 23/10: *"Ele não irá gerar as 8 imagens de uma vez, somente
    # conforme eles forem pedindo"*.
    #
    # Reaproveita o mesmo caminho das faltantes — `pedir_pecas` deixa o pedido
    # e `pagina_imagem` o aplica antes dos widgets. Um segundo caminho de
    # geração seria a Forma 5 desta base.
    if acao == "gerar_imagem":
        try:
            import imagem as _img_g
            padrao = list(_img_g.TIPOS_PADRAO)
            livre = _img_g.PERSONALIZADO
        except Exception:
            return "⚠️ Não consegui ler a lista de tipos padrão."

        pedidos = cmd.get("tipos")
        if isinstance(pedidos, str):
            pedidos = [pedidos]
        # O RÓTULO TEM DE EXISTIR. Modelo generativo erra o rótulo de vez em
        # quando ("1 - Capa", "capa do anúncio"), e um rótulo que não existe
        # chegaria à tela como peça sem preset — gerando outra coisa em
        # silêncio. Casar pelo número e pelo texto cobre as duas formas de
        # errar sem aceitar o que não existe.
        tipos, nao_achados = [], []
        for bruto in (pedidos or []):
            achou = _casar_tipo(str(bruto or ""), padrao, livre)
            if achou:
                if achou not in tipos:
                    tipos.append(achou)
            else:
                nao_achados.append(str(bruto))
        if not tipos:
            return ("⚠️ Não entendi qual peça gerar"
                    + (f" (não reconheci: {', '.join(nao_achados[:3])})"
                       if nao_achados else "")
                    + ". Me diga o número da imagem — de 1 a "
                    + f"{len(padrao)} — ou descreva o que você quer.")

        descricao = str(cmd.get("descricao", "")).strip()
        pedir_pecas(tipos, descricao)
        _log("gerar_imagem", descricao or ", ".join(tipos),
             tipo=tipos[0] if len(tipos) == 1 else f"{len(tipos)} tipos",
             resultado=f"{len(tipos)} peça(s) marcada(s)")

        if len(tipos) == 1:
            _rot = tipos[0]
            return (
                f"🖼️ Deixei **{_rot}** pronta para gerar na aba **Imagem** — "
                "o tipo já está escolhido"
                + (" e a descrição já está no campo" if descricao else "")
                + ".\n\nConfira e clique em gerar.\n\n"
                "_Não gero sozinho de propósito: cada peça é uma geração paga, "
                "e quem confirma o gasto é você._")
        _lista = "\n".join(f"- {t}" for t in tipos)
        return (
            f"🖼️ Deixei **{len(tipos)} imagens** marcadas para gerar:\n{_lista}"
            "\n\nAbra a aba **Imagem** — elas já estão selecionadas em "
            "**Selecionar**. Confira e clique em gerar.\n\n"
            "_Não gero sozinho de propósito: cada peça é uma geração paga, e "
            "quem confirma o gasto é você._")

    # ── O MENU NUMERADO, QUANDO O SISTEMA NÃO SABE QUAL PEÇA É ─────────
    #
    # Dono, 23/10: *"Se o sistema não entender qual é a imagem solicitada ele
    # deve perguntar com base nos nomes que ele entende quais são"*.
    #
    # A LISTA SAI DE `TIPOS_PADRAO`, e não do texto do modelo. Se ele
    # escrevesse a lista, haveria duas listas de peças no sistema — e a dele
    # envelheceria no dia em que uma peça entrasse ou saísse do padrão.
    if acao == "qual_imagem":
        try:
            import imagem as _img_q
            padrao = list(_img_q.TIPOS_PADRAO)
        except Exception:
            return "⚠️ Não consegui ler a lista de tipos padrão."
        linhas = "\n".join(f"{i + 1}. {t.split('—', 1)[-1].strip()}"
                            for i, t in enumerate(padrao))
        return (
            "Você está pedindo qual destas imagens?\n\n" + linhas
            + f"\n{len(padrao) + 1}. **Outra coisa** — não é nenhuma dessas; "
            "me descreve o que você quer e eu gero.\n\n"
            "_Responda só o número._")

    # ── O DADO QUE FALTA, PERGUNTADO EM VEZ DE INVENTADO ───────────────
    #
    # Dono, 23/10: *"O sistema não pode inventar NADA, se não tem a
    # referência ele tem que pedir!!!"*.
    #
    # Por que isto é um COMANDO e não texto livre do modelo: comando deixa
    # rastro no log e dá ao resumo da tela um lugar de onde ler "o que ainda
    # falta". Pergunta solta no meio de um parágrafo some na rolagem.
    if acao == "falta_informacao":
        perguntas = cmd.get("perguntas")
        if isinstance(perguntas, str):
            perguntas = [perguntas]
        perguntas = [str(q).strip() for q in (perguntas or []) if str(q or "").strip()]
        if not perguntas:
            return None
        st.session_state["img_perguntas_abertas"] = perguntas
        _log("falta_informacao", " | ".join(perguntas)[:400],
             resultado=f"{len(perguntas)} pergunta(s)")
        return ("❓ Para gerar sem inventar nada, eu preciso de:\n"
                + "\n".join(f"- {q}" for q in perguntas))

    # ── A MESMA PEÇA, OUTRO MODELO DA VARIAÇÃO ─────────────────────────
    #
    # Dono, 23/10: *"para os produtos com variação de cor o colaborador
    # informará que para determinada foto precisará apenas mudar a cor ou
    # algum detalhe (...) após uma imagem validada essa solicitação seria
    # feita com o colaborador anexando uma foto da cor ou do outro modelo"*.
    #
    # POR QUE ELE É UM "REFAZER", E NÃO UM AJUSTE: trocar o produto é trocar
    # o que está no quadro. O ajuste edita regiões e preserva o resto — ele
    # devolveria a mesma peça com a mesma cor, e ninguém entenderia por quê.
    # Isso está escrito na regra do "refazer_imagem", e é a mesma razão.
    #
    # A FOTO É OBRIGATÓRIA, e não opcional com um palpite por trás: sem o
    # anexo, "azul" é uma palavra, e o gerador escolheria um azul qualquer.
    if acao == "variacao_da_imagem":
        galeria = st.session_state.get("img_galeria") or []
        if not galeria:
            return ("⚠️ Não há imagem aprovada para servir de molde. Gere a "
                    "peça primeiro; depois eu repito ela com o outro modelo.")
        num_v = _resolver_imagem(cmd.get("imagem", cmd.get("foto")), galeria)
        if num_v is None:
            nomes_v = "\n".join(f"- **Imagem {i+1}** — {g.get('tipo','?')}"
                                for i, g in enumerate(galeria))
            return ("⚠️ Não ficou claro **qual imagem** repetir com o outro "
                    "modelo. Me diga o número:\n" + nomes_v)
        ref_v = referencia_do_pedido(st.session_state.get("ms_chat_hist"))
        if not ref_v:
            st.session_state["img_perguntas_abertas"] = [
                "a foto da cor (ou do outro modelo) que você quer nesta peça"]
            return ("📎 Me **anexe aqui a foto** da cor ou do modelo novo. Sem "
                    "ela eu só teria o nome da cor, e o gerador escolheria um "
                    "tom qualquer — a peça sairia parecida com nada.")
        instrucao_v = str(cmd.get("instrucao", "")).strip()
        # O TEXTO VAI PARA O GERADOR, e ele diz o que tem de ficar IGUAL. Sem
        # esta parte, "refazer" refaz tudo: outro cenário, outra luz, outro
        # layout — e o pedido era justamente o contrário.
        pedido_v = (
            "MESMA PEÇA, OUTRO MODELO DO PRODUTO. O produto novo é o da foto "
            "anexada. Cenário, iluminação, enquadramento, posição do produto, "
            "textos e layout têm de ficar IDÊNTICOS aos da peça atual — a "
            "única diferença é o produto."
            + (f" Observação do colaborador: {instrucao_v}" if instrucao_v else ""))
        st.session_state.setdefault("chat_refazer_imagem", []).append(
            {"num": num_v, "instrucao": pedido_v, "referencia": ref_v})
        _log("variacao_da_imagem", instrucao_v, imagem=num_v,
             resultado=f"{len(ref_v)} foto(s) de referência")
        return (
            f"🎨 Preparei a **Imagem {num_v}** para sair igual, com o produto "
            "da foto que você anexou. Abra a aba **Imagem** para confirmar — "
            "cenário, textos e layout ficam como estão.")

    if acao == "refazer_todas_imagens":
        galeria = st.session_state.get("img_galeria")
        if not galeria:
            return "⚠️ Não há imagens geradas para refazer."
        instrucao = str(cmd.get("instrucao", "")).strip()
        st.session_state["chat_refazer_todas"] = {"instrucao": instrucao}
        _log("refazer_todas", instrucao, resultado=f"{len(galeria)} imagem(ns) a descartar")
        return (
            f"🔁 Preparei para refazer as **{len(galeria)} imagens** do zero. "
            "Abra a aba **Imagem** e clique em **Confirmar e gerar** para começar — "
            "as imagens atuais serão descartadas."
        )

    if acao == "preencher_dados_triagem":
        novos_dados = cmd.get("dados", {})
        if not novos_dados or not isinstance(novos_dados, dict):
            return None
        # PELA PORTA (`_da_geracao`), e nao pela chave crua: ela e apagada
        # quando o laco da geracao termina, e lendo direto o chat respondia
        # "nao ha triagem em andamento" com o plano na tela e as pecas
        # bloqueadas esperando justamente o dado que o colaborador acabou de
        # dar. Mesma familia do "nao ha produto aberto na aba Imagem".
        cfg = _da_geracao("config")
        if not cfg:
            return ("⚠️ Não há triagem em andamento no momento. Vá até a aba "
                    "**Imagem** e clique em **Analisar** primeiro.")
        # Mescla os novos dados no dados_descricao do config
        dados_atuais = cfg.get("dados_descricao") or {}
        dados_atuais.update({k: v for k, v in novos_dados.items() if v})
        cfg["dados_descricao"] = dados_atuais
        st.session_state["img_triagem_config"] = cfg
        # Sinaliza para imagem.py refazer a triagem automaticamente
        st.session_state["img_rerun_triagem"] = True
        campos_str = ", ".join(f"{k}: {v}" for k, v in novos_dados.items() if v)
        return (
            f"✅ Dados atualizados ({campos_str}). "
            "A triagem está sendo refeita — veja na aba **Imagem** que as imagens bloqueadas serão reavaliadas."
        )

    return None


# Modelo do assistente. Com ferramentas ele passou a decidir o que consultar
# antes de responder, e isso e trabalho de raciocinio, nao de completar texto.
MODELO_CHAT = "claude-opus-5"


def _chamar_ia(historico: list, mensagem_usuario: str, imagens_bytes: list = None,
               usuario: str = "", eh_admin: bool = False) -> tuple:
    """Chama a API Anthropic. Retorna (texto_resposta, comando_ou_None).
    imagens_bytes: lista de bytes de imagens para envio via visão (opcional).
    usuario: quem está logado — vai para o system prompt junto com o perfil."""
    api_key = _api_key()
    if not api_key:
        return "⚠️ ANTHROPIC_API_KEY não configurada no Railway/Secrets.", None

    # Janela de contexto: últimas 14 mensagens (7 trocas) — sem imagens no histórico
    msgs_hist = historico[-14:]
    msgs = [{"role": m["role"], "content": m["content"]} for m in msgs_hist]

    # Monta conteúdo da mensagem atual (texto + imagens opcionais)
    if imagens_bytes:
        content = [{"type": "text", "text": mensagem_usuario}]
        for img_b in imagens_bytes:
            content.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": _mime_tipo(img_b),
                    "data": base64.b64encode(img_b).decode(),
                },
            })
        msgs.append({"role": "user", "content": content})
    else:
        msgs.append({"role": "user", "content": mensagem_usuario})

    # ── Laço de ferramentas ──────────────────────────────────────────────────
    #
    # O assistente sabia explicar o site e não sabia ler o site: o contexto era
    # um resumo montado ANTES da pergunta, e nada nele conseguia buscar um dado
    # depois de ler o que a pessoa perguntou. Daí "quanto está o LPV?" virar um
    # passo a passo até a tela do Financeiro, com o valor na tela ao lado.
    #
    # Agora ele escolhe a consulta depois de ler a pergunta, lê o resultado e
    # responde com o número na mão. As ferramentas são só de LEITURA; alterar
    # continua pelo bloco <CMD>, que confirma e nomeia o que vai mudar.
    #
    # O teto de 4 rodadas é o freio: 4 consultas resolvem qualquer pergunta que
    # esta tela faz, e um laço sem teto seria uma conta aberta a cada mensagem.
    try:
        import ferramentas_chat as _fer
        ferramentas = _fer.para_o_modelo(eh_admin)
    except Exception:
        _fer, ferramentas = None, []

    try:
        client = anthropic.Anthropic(api_key=api_key)
        sistema = [{"type": "text", "text": _montar_system(usuario, eh_admin),
                    "cache_control": {"type": "ephemeral"}}]

        resp = None
        for _ in range(5):
            resp = client.messages.create(
                model=MODELO_CHAT,
                # ── SETE COMANDOS NÃO CABIAM EM 2000 ──────────────────────
                #
                # 25/09, produção: a colaboradora pediu correção nas sete
                # peças de uma vez. A resposta cortou no meio do JSON do
                # quarto comando — sem `</CMD>` —, o `findall` abaixo não
                # casou nada, NENHUM comando foi executado, e o JSON cru
                # apareceu na tela dela.
                #
                # Do lado dela isso se leu como "ele diz que vai fazer e se
                # recusa a fazer". Não era recusa: era a resposta cortada.
                #
                # Um comando de ajuste com a instrução escrita por extenso dá
                # uns 250 tokens; sete passam de 1.700 só neles, antes da
                # tabela que o assistente escreve antes. 8000 cobre as nove
                # peças com folga.
                max_tokens=8000,
                system=sistema,
                messages=msgs,
                **({"tools": ferramentas} if ferramentas else {}),
            )
            import uso_ia as _uso
            _uso.registrar("Assistente IA (chat)", "Anthropic", MODELO_CHAT, resp)
            usos = [b for b in resp.content if getattr(b, "type", "") == "tool_use"]
            if resp.stop_reason != "tool_use" or not usos or not _fer:
                break
            msgs.append({"role": "assistant", "content": resp.content})
            # O resultado pode vir texto OU blocos de conteudo — `ver_imagem`
            # devolve a imagem de verdade, para o assistente OLHAR. Os dois
            # cabem no mesmo campo `content` do tool_result.
            msgs.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": u.id,
                 "content": _fer.executar(u.name, u.input, eh_admin)}
                for u in usos
            ]})

        def _texto_de(r):
            return "\n".join(b.text for b in (r.content if r else [])
                              if getattr(b, "type", "") == "text")

        texto_raw = _texto_de(resp)

        # ── A RESPOSTA CORTADA CONTINUA SOZINHA ───────────────────────────
        #
        # O DEFEITO, 25/09, em produção: a colaboradora pediu correção nas
        # sete peças de uma vez. A resposta cortou no meio do JSON do quarto
        # comando, sem `</CMD>`, NENHUM comando foi executado, e o JSON cru
        # apareceu na tela dela. Do lado dela isso se leu como "ele diz que
        # vai fazer e se recusa a fazer".
        #
        # NÃO PODE HAVER LIMITE DE COMANDOS — ordem do dono, e ela está
        # certa: pedir para dividir em duas mensagens é empurrar o problema
        # para quem já fez a parte dele. Então quando a resposta corta, ela
        # é CONTINUADA de onde parou, e os pedaços viram um texto só.
        #
        # A continuação é o próprio texto parcial devolvido como turno do
        # assistente: o modelo segue de onde estava, sem repetir o que já
        # escreveu — é por isso que os pedaços podem ser simplesmente
        # colados.
        #
        # O teto de 8 rodadas existe porque laço sem fim é conta aberta: são
        # 64 mil tokens de resposta, muito além das nove peças. Se ele for
        # alcançado, a tela diz — não se finge que a resposta veio inteira.
        # `texto_raw` vazio significa que a resposta foi só tool_use — e um
        # turno de assistente com conteúdo vazio é recusado pela API. Sem
        # esta condição, o conserto do corte viraria um erro novo.
        _rodadas_cont = 0
        while (getattr(resp, "stop_reason", "") == "max_tokens"
               and texto_raw.strip() and _rodadas_cont < 8):
            _rodadas_cont += 1
            msgs_cont = list(msgs) + [
                {"role": "assistant", "content": texto_raw}]
            try:
                resp = client.messages.create(
                    model=MODELO_CHAT, max_tokens=8000, system=sistema,
                    messages=msgs_cont,
                    **({"tools": ferramentas} if ferramentas else {}),
                )
                import uso_ia as _uso
                _uso.registrar("Assistente IA (chat)", "Anthropic", MODELO_CHAT, resp)
            except Exception:
                break
            _pedaco = _texto_de(resp)
            if not _pedaco:
                break
            texto_raw += _pedaco

        _cortada = getattr(resp, "stop_reason", "") == "max_tokens"
        texto_raw = texto_raw.strip()
        if not texto_raw:
            texto_raw = ("Consultei os dados mas não consegui formar a resposta. "
                         "Pergunte de novo, por favor.")

        # TODOS os blocos <CMD>{...}</CMD>, nao so o primeiro.
        #
        # Era `re.search`: o primeiro comando era executado e os demais caiam
        # fora em silencio. Quem pedisse tres mudancas numa mensagem via uma
        # acontecer e tinha de cobrar as outras duas — e o proprio assistente
        # passou a dizer "so posso um comando por vez", que nunca foi verdade:
        # era este `search` no lugar de um `findall`. A fila do lado da aba
        # Imagem sempre foi uma lista e sempre rodou em laco.
        cmds = ler_comandos(texto_raw)
        # ── O MARCADOR NUNCA APARECE PARA QUEM USA ────────────────────
        #
        # A limpeza só rodava quando ALGUM comando tinha sido lido (`if
        # cmds:`) — então justamente no caso ruim, o do bloco cortado, o
        # `<CMD>{"acao":"refazer_imagem"...` ia inteiro para a tela.
        #
        # Agora limpa sempre: os blocos fechados e também o fragmento sem
        # fechamento, que é o rastro da resposta cortada.
        texto_raw, _teve_fragmento = limpar_marcadores(texto_raw)

        # Só sobra aviso quando nem oito continuações deram conta — e aí o
        # que se diz é o que aconteceu, com o número de comandos que saiu.
        if _cortada or _teve_fragmento:
            texto_raw = ((texto_raw + "\n\n") if texto_raw else "") + (
                "⚠️ **A resposta ficou grande demais mesmo continuando.** "
                + (f"Foram enviados {len(cmds)} comando(s); pode haver mais "
                   "que não saiu." if cmds else
                   "Nenhum comando foi enviado — nada foi alterado.")
                + " Me peça de novo e eu sigo daqui.")

        return texto_raw, cmds

    except Exception as e:
        return f"⚠️ Erro ao conectar com o assistente: {e}", []


def ler_comandos(texto):
    """Os comandos <CMD>{...}</CMD> do texto. Lista, na ordem. Função pura.

    TODOS os blocos, nao so o primeiro. Era `re.search`: o primeiro comando
    era executado e os demais caiam fora em silencio. Quem pedisse tres
    mudancas via uma acontecer — e o proprio assistente passou a dizer "so
    posso um comando por vez", que nunca foi verdade.

    Um JSON torto nao derruba os outros que vieram certos na mesma resposta.
    """
    fora = []
    for bloco in re.findall(r"<CMD>\s*(\{.*?\})\s*</CMD>", str(texto or ""),
                            re.DOTALL):
        try:
            fora.append(json.loads(bloco))
        except Exception:
            continue
    return fora


def limpar_marcadores(texto):
    """Tira do texto tudo que é marcador de comando. (texto, tinha_fragmento).

    O DEFEITO QUE ISTO CORRIGE: a limpeza só rodava quando algum comando
    tinha sido LIDO. Na resposta cortada — o caso ruim — nenhum era lido, a
    limpeza não rodava, e o `<CMD>{"acao":"refazer_imagem"…` cru ia para a
    tela da colaboradora, em 25/09.

    O fragmento sem fechamento é o rastro de uma resposta cortada, e quem
    chama usa esse `True` para dizer o que houve.
    """
    t = re.sub(r"\s*<CMD>.*?</CMD>", "", str(texto or ""), flags=re.DOTALL)
    tinha = "<CMD>" in t
    return re.sub(r"\s*<CMD>.*$", "", t, flags=re.DOTALL).strip(), tinha


def renderizar_chat(usuario_logado="", no_centro=False):
    """
    Renderiza o chat IA no sidebar.
    ONDE ELA É CHAMADA, 23/10: no centro da aba Imagem quando ela está
    aberta, e na barra lateral em todas as outras abas — quem decide é o
    `app.py`, lendo o lugar que `imagem.reservar_slot_do_chat` reservou.
    Esta função não sabe nem precisa saber onde está: ela desenha com
    `st.container`, que funciona nos dois lugares. O que ela NÃO pode é ser
    chamada duas vezes na mesma passada — as chaves dos widgets dela são
    fixas, e a segunda chamada derrubaria a tela com
    `StreamlitDuplicateElementKey`.
    """
    if "ms_chat_hist" not in st.session_state:
        st.session_state["ms_chat_hist"] = []

    hist = st.session_state["ms_chat_hist"]

    # Nome de exibição: primeiro nome em maiúscula
    partes = usuario_logado.split() if usuario_logado else []
    nome_exib = partes[0] if partes else "você"

    # ── Container que agrupa visualmente todo o chat ──────────────────────────
    with st.container(border=True):
        st.markdown('<div id="ms-chat-topo"></div>', unsafe_allow_html=True)
        st.markdown(
            '<span style="font-size:10px; font-weight:700; letter-spacing:1.5px; '
            'color:var(--ms-texto-sec); text-transform:uppercase; display:block; margin-bottom:4px;">Assistente IA</span>',
            unsafe_allow_html=True,
        )

        # ── Área de mensagens com scroll ──────────────────────────────────────
        # A ALTURA ACOMPANHA O LUGAR. Na barra lateral de 284px o quadro
        # precisa ser alto para caber conversa; no centro da aba Imagem, 800px
        # viram um buraco cinza com o campo de escrever lá embaixo — foi o que
        # o dono viu no print de 23/10. Um número só para os dois lugares
        # estaria errado em um deles.
        with st.container(height=420 if no_centro else 800, border=False):
            if not hist:
                with st.chat_message("assistant"):
                    st.markdown(f"Olá **{nome_exib}**, como posso ajudar?")
            else:
                for msg in hist:
                    with st.chat_message(msg["role"]):
                        if msg.get("img_bytes"):
                            for ib in msg["img_bytes"]:
                                st.image(ib, use_container_width=True)
                        # A PEÇA GERADA APARECE AQUI, na conversa.
                        #
                        # Dono, 27/10: *"quero que as imagens apareçam no
                        # chat, conforme eles peçam"*. Antes a resposta era só
                        # texto e o resultado ficava na galeria, fora da
                        # conversa — ele descia a tela para ver e subia para
                        # falar.
                        #
                        # A fala guarda o NÚMERO da peça, e os bytes são
                        # buscados na galeria AGORA: depois de um ajuste fino
                        # o número aponta para a versão nova, e os bytes
                        # mostrariam para sempre a velha ao lado de um texto
                        # falando da nova. (E bytes no histórico fariam o
                        # rascunho descartar a conversa inteira, que não é
                        # serializável em JSON.)
                        _n_peca = msg.get("peca")
                        if _n_peca:
                            _gal_msg = st.session_state.get("img_galeria") or []
                            _i_msg = int(_n_peca) - 1
                            if 0 <= _i_msg < len(_gal_msg):
                                _b_msg = (_gal_msg[_i_msg] or {}).get("bytes")
                                if _b_msg:
                                    st.image(_b_msg, use_container_width=True)
                        st.markdown(msg["content"])

            # Balão de espera DENTRO da área de mensagens.
            #
            # Antes, a pergunta era guardada e a chamada à IA acontecia na mesma
            # passada — depois que a lista de mensagens já tinha sido desenhada.
            # Resultado: durante a espera a própria pergunta não aparecia, e o
            # spinner entrava embaixo do quadro, empurrando o campo de escrita
            # para cima. Parecia travamento; era a tela mostrando um estado que
            # ainda não existia.
            #
            # Agora a pergunta é gravada e a tela recarrega ANTES de chamar a IA:
            # quando a espera começa, a mensagem já está no lugar e o campo de
            # escrita já está no lugar dele.
            if st.session_state.get("chat_pendente"):
                with st.chat_message("assistant"):
                    st.markdown("_digitando…_")

        # ── Anexo de imagem ───────────────────────────────────────────────────
        # O campo tinha sumido da tela, mas o resto do caminho continuou de pé:
        # o histórico já desenhava as imagens e _chamar_ia já sabia enviá-las.
        # Faltava só por onde entrar.
        versao_anexo = st.session_state.get("chat_anexo_versao", 0)

        # ── A FILEIRA: o clipe à esquerda, "Limpar Chat" à direita ───────────
        #
        # `app.py:148-201` já tira a caixa de arrastar-e-soltar inteira: na
        # barra lateral sobram o clipe e "Limite 200MB" numa linha só. O espaço
        # à direita dela estava vazio, e é onde o botão entra — sem custar
        # altura nenhuma, que é o que o dono aprovou.
        #
        # `st.columns` é quem põe os dois lado a lado. A proporção dá ~200px ao
        # anexo e ~110px ao botão na largura real da barra (330px): cabem o
        # clipe mais o limite de um lado e a escrita do outro, sem quebrar
        # linha. O `vertical_alignment` alinha pelo meio — sem ele o botão sobe,
        # porque o anexo é mais alto.
        # A PROPORÇÃO TAMBÉM ACOMPANHA O LUGAR: `[2, 1]` foi medida para os
        # 284px da lateral; em 1.560px ela joga o "Limpar Chat" para o canto
        # direito da tela, longe do campo de escrever.
        _col_anexo, _col_limpar = st.columns(
            [8, 1] if no_centro else [2, 1], vertical_alignment="center")

        with _col_limpar:
            # O CONTAINER COM `key` É O QUE DÁ O SELETOR DE CSS.
            #
            # Streamlit 1.46 escreve a chave como classe, prefixada com
            # `st-key-` (documentado em `streamlit/elements/layouts.py:92`).
            # Sem ele, estilizar este botão exigiria um seletor pela ordem dos
            # elementos — e o próximo botão da barra lateral herdaria a cara
            # dele sem ninguém perceber.
            with st.container(key="ms_limpar_chat"):
                if st.button("Limpar Chat", key="btn_limpar_chat",
                             help="Apaga esta conversa e começa do zero. A "
                                  "galeria, o plano e as fotos não são "
                                  "tocados; pedidos já aceitos continuam.",
                             use_container_width=True):
                    limpar_conversa()
                    st.rerun()

        with _col_anexo:
            anexos = st.file_uploader(
                "📎 Anexar imagem",
                # QUALQUER FORMATO. O Studio tem `normalizar_imagem`, que
                # converte HEIC, AVIF, GIF, BMP e TIFF — e este campo era o
                # único que recusava antes de o conversor existir. Quem
                # fotografa o produto no iPhone manda HEIC, e o chat dizia
                # apenas que o arquivo não servia.
                type=None,
                accept_multiple_files=True,
                key=f"chat_anexos_{versao_anexo}",
                label_visibility="collapsed",
                help="Anexe uma imagem para o assistente analisar junto da sua mensagem.",
            )

        # ── Campo de texto — Enter envia ──────────────────────────────────
        #
        # POR QUE NAO E MAIS `st.chat_input` (dono, 27/10)
        # ------------------------------------------------
        # *"toda vez que o chat responde, a tela rola sozinha para baixo (...)
        # o chat respondendo, a tela não tem que se mexer e o colaborador tem
        # que ficar subindo a tela novamente"*.
        #
        # `st.chat_input` no CORPO da página é preso ao fim dela pelo próprio
        # Streamlit, e a cada envio a página é rolada até ele. Na barra
        # lateral isso nunca apareceu: ela rola por conta e é curta. No centro
        # de uma página que tem a conversa, a galeria, o Modo manual e o
        # rodapé, cada resposta joga a tela lá para baixo.
        #
        # O formulário não tem esse comportamento, e dá o mesmo que ele dava:
        # Enter envia (é o que um form faz) e `clear_on_submit` esvazia o
        # campo. O que se perde é o Shift+Enter para nova linha — e o pedido
        # de uma peça é uma linha.
        #
        # O BOTÃO DE LIMPAR E O ANEXO FICAM DE FORA DO FORMULÁRIO de
        # propósito: `st.button` levanta dentro de um `st.form`, e um anexo
        # que só chegasse ao enviar quebraria "anexa e mostra o que quer".
        with st.form(key="ms_chat_form", clear_on_submit=True, border=False):
            _c_txt, _c_env = st.columns([9, 1], vertical_alignment="center")
            with _c_txt:
                _texto_chat = st.text_input(
                    "Digite sua mensagem…", key="ms_chat_texto",
                    label_visibility="collapsed",
                    placeholder="Digite sua mensagem…")
            with _c_env:
                _enviou_chat = st.form_submit_button(
                    "Enviar", use_container_width=True, type="primary")
        user_input = (str(_texto_chat).strip()
                      if _enviou_chat and str(_texto_chat or "").strip()
                      else None)

    # ── Resposta da IA ────────────────────────────────────────────────────────
    # Fora do container e numa passada só dela: a tela já está desenhada quando
    # a chamada começa. Tira do estado ANTES de chamar — se a chamada quebrar, a
    # pergunta não fica presa repetindo para sempre.
    pendente = st.session_state.pop("chat_pendente", None)
    if pendente:
        try:
            try:
                import auth as _auth_chat
                _adm = _auth_chat.is_admin(usuario_logado)
            except Exception:
                _adm = False
            resposta, cmds = _chamar_ia(
                hist[:-1], pendente["texto"], pendente.get("imagens") or [],
                usuario=usuario_logado, eh_admin=_adm)
        except Exception as e:
            resposta, cmds = f"⚠️ Erro ao falar com o assistente: {e}", []

        # Um comando que falha nao pode levar os outros junto: pedir tres
        # mudancas e receber zero por causa de uma e pior do que receber duas.
        retornos = []
        for _c in (cmds or []):
            try:
                _fb = _executar_comando(_c)
            except Exception as _e_cmd:
                _fb = f"⚠️ Não consegui executar `{_c.get('acao','?')}`: {str(_e_cmd)[:120]}"
            if _fb:
                retornos.append(_fb)
        feedback = "\n\n".join(retornos)

        texto_final = resposta
        if feedback:
            # O ANÚNCIO É DO CÓDIGO. A observação do modelo fica.
            texto_final = sem_anuncio_de_acao(resposta)
            texto_final = ((texto_final + "\n\n" + feedback).strip()
                           if texto_final else feedback)

        hist.append({"role": "assistant", "content": texto_final})
        st.rerun()

    if user_input:
        msg_user = user_input.strip()
        # O ANEXO PASSA PELA PORTA DO STUDIO, como todo anexo da aba Imagem.
        #
        # O DEFEITO QUE ISTO CORRIGE (dono, 27/10): *"mesmo anexando a foto no
        # chat, o sistema diz para enviar porque ele não tem acesso"*.
        #
        # Este laço era próprio, e engolia tudo num `except: pass`. Quando o
        # Studio reinicia, o Streamlit devolve `DeletedFile` no lugar do
        # arquivo — ele não tem `.getvalue()`, a exceção era engolida, e o
        # anexo sumia SEM UMA PALAVRA: o colaborador via a foto na tela, o
        # modelo recebia nada, e a resposta era "não chegou nenhum anexo".
        #
        # `revisar_anexos` já sabe disso tudo — reconhece o `DeletedFile`,
        # converte HEIC e devolve o que não deu com o motivo. Ter dois
        # leitores de anexo no Studio era a Forma 5, e o mais pobre dos dois
        # era justamente o do chat.
        imagens_bytes, _av_an, _er_an = [], [], []
        if anexos:
            try:
                import imagem as _img_an
                imagens_bytes, _, _av_an, _er_an = _img_an.revisar_anexos(anexos)
            except Exception as _e_an:
                _er_an = [f"não consegui ler o anexo: {str(_e_an)[:90]}"]

        # E O QUE NÃO CHEGOU É DITO, na conversa, junto com a pergunta.
        # Anexo que some calado faz o colaborador repetir o pedido achando que
        # o sistema não entendeu — foi o que aconteceu em 27/10.
        _perdidos_an = [str(x) for x in (_er_an or []) if str(x).strip()]
        if _perdidos_an:
            msg_user = (msg_user + "\n\n_(⚠️ "
                        + f"{len(_perdidos_an)} anexo(s) não chegaram: "
                        + "; ".join(_perdidos_an[:3]) + ")_")

        entry = {"role": "user", "content": msg_user}
        if imagens_bytes:
            entry["img_bytes"] = imagens_bytes
        hist.append(entry)

        st.session_state["chat_pendente"] = {"texto": msg_user, "imagens": imagens_bytes}
        # Troca a chave do anexo para esvaziar o campo — o mesmo arquivo iria
        # junto de toda mensagem seguinte.
        if imagens_bytes:
            st.session_state["chat_anexo_versao"] = versao_anexo + 1
        st.rerun()


def iniciar_conversa(mensagem: str):
    """
    Adiciona uma mensagem do assistente ao histórico.
    Útil para alertas automáticos do app (ex: campo obrigatório faltando).
    """
    if "ms_chat_hist" not in st.session_state:
        st.session_state["ms_chat_hist"] = []
    st.session_state["ms_chat_hist"].append({"role": "assistant", "content": mensagem})


def limpar_conversa():
    """Apaga a CONVERSA, e só ela. Porta única do botão "Limpar Chat".

    O QUE SAI E O QUE FICA, E POR QUE A LINHA É ESSA
    ------------------------------------------------
    O chat guarda seis campos, e eles não são a mesma coisa. Três são a
    conversa; três são COMANDOS JÁ ACEITOS que a aba Imagem ainda vai
    executar. Apagar os seis juntos seria jogar fora geração paga — em
    silêncio, que é como esta base perde trabalho.

    SAI:
      `ms_chat_hist`      as mensagens
      `chat_pendente`     a pergunta sendo respondida agora
      `chat_anexo_versao` +1, e é ela que SOLTA a foto presa no campo de
                          anexo: a chave do `file_uploader` carrega esse
                          número (chat_assistente.py:1205). Sem trocá-lo, a
                          foto continua pendurada num chat zerado.

    FICA:
      `chat_refazer_imagem`, `chat_img_pendente`, `chat_refazer_todas` — o
      pedido já foi aceito, e o trabalho em curso não é a conversa.

    E NADA FORA DO CHAT é tocado: galeria, plano, fotos, nome do produto e
    histórico de prompts ficam onde estão.

    NÃO PEDE CONFIRMAÇÃO, e isso foi decidido com o dono: o que se perde é a
    conversa, não o trabalho — e uma caixa de confirmação no meio da linha do
    anexo quebraria o layout aprovado.

    DEPOIS DE LIMPAR, a tela volta a desenhar "Olá <nome>, como posso
    ajudar?" sozinha (chat_assistente.py:1174, o ramo de histórico vazio).
    Escrever a saudação aqui seria um SEGUNDO jeito de o chat estar vazio, e
    os dois passariam a discordar — a questão seria só quando.
    """
    st.session_state["ms_chat_hist"] = []
    st.session_state.pop("chat_pendente", None)
    st.session_state["chat_anexo_versao"] = (
        st.session_state.get("chat_anexo_versao", 0) + 1)


# ── Conferência ──────────────────────────────────────────────────────────────
# `python3 chat_assistente.py`. Só as funções puras — a conversa com o modelo
# não se testa sem rede, e a tela se confere em `checar_tela.py`.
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

    # ── O CASO DE 25/09, EM PRODUCAO ────────────────────────────────────
    #
    # Sete correcoes pedidas de uma vez. A resposta cortou no meio do JSON do
    # quarto comando, sem `</CMD>`. Nenhum comando foi executado, e o texto
    # cru apareceu na tela da colaboradora. Do lado dela: "ele diz que vai
    # fazer e se recusa a fazer".
    _CORTADA = (
        'Olhei as 7. Vou de ajuste fino.\n'
        '<CMD>{"acao":"refazer_imagem","imagem":1,"instrucao":"so a cinza"}</CMD>\n'
        '<CMD>{"acao":"refazer_imagem","imagem":2,"instrucao":"cards inteiros"}</CMD>\n'
        '<CMD>{"acao":"refazer_imagem","imagem":4,"instrucao":"Close macro do '
        'interior do porta-joias CINZA, com tres callouts brancos e margem de '
        'pelo menos 6% ate as bordas: VELUDO PREMIUM - toque macio; '
        'DIVISORIAS PRECISAS - espaco')

    _cmds = ler_comandos(_CORTADA)
    ok("os comandos inteiros continuam sendo lidos", len(_cmds) == 2)
    ok("e na ordem em que foram escritos",
       [c["imagem"] for c in _cmds] == [1, 2])
    ok("o bloco cortado NAO vira comando",
       all(c["imagem"] != 4 for c in _cmds))

    # O QUE A TELA MOSTRA: nunca o marcador.
    _txt, _frag = limpar_marcadores(_CORTADA)
    ok("o fragmento cortado e detectado", _frag is True)
    ok("e o marcador nao sobra no texto da tela", "<CMD>" not in _txt)
    ok("nem o JSON dele", "refazer_imagem" not in _txt)
    ok("o que o assistente escreveu para a pessoa continua",
       _txt.startswith("Olhei as 7"))

    # RESPOSTA INTEIRA: limpa igual, e sem acusar fragmento.
    _INTEIRA = ('Vou corrigir as tres.\n'
                '<CMD>{"acao":"ajustar_imagem","imagem":1}</CMD>\n'
                '<CMD>{"acao":"ajustar_imagem","imagem":2}</CMD>\n'
                '<CMD>{"acao":"ajustar_imagem","imagem":3}</CMD>')
    _c2 = ler_comandos(_INTEIRA)
    _t2, _f2 = limpar_marcadores(_INTEIRA)
    ok("os tres comandos saem", len(_c2) == 3)
    ok("sem fragmento, nao acusa corte", _f2 is False)
    ok("e o texto fica so com a frase", _t2 == "Vou corrigir as tres.")

    # UM JSON TORTO NO MEIO nao pode derrubar os que vieram certos.
    _TORTO = ('<CMD>{"acao":"a","imagem":1}</CMD>'
              '<CMD>{isso nao e json}</CMD>'
              '<CMD>{"acao":"a","imagem":3}</CMD>')
    ok("o torto e pulado e os bons passam",
       [c["imagem"] for c in ler_comandos(_TORTO)] == [1, 3])
    ok("e nenhum marcador sobra na tela",
       "<CMD>" not in limpar_marcadores(_TORTO)[0])

    # BORDAS
    ok("texto vazio nao quebra",
       ler_comandos("") == [] and limpar_marcadores("") == ("", False))
    ok("None tambem nao",
       ler_comandos(None) == [] and limpar_marcadores(None) == ("", False))
    ok("texto sem comando nenhum passa inteiro",
       limpar_marcadores("Oi, tudo bem?") == ("Oi, tudo bem?", False))

    # ── E A RESPOSTA CORTADA CONTINUA SOZINHA ───────────────────────────
    #
    # "NAO PODE HAVER LIMITE DE COMANDOS" — dono, 25/09. Mandar dividir em
    # duas mensagens e empurrar o problema para quem ja fez a parte dele.
    import inspect as _insp
    _corpo = _insp.getsource(_chamar_ia)
    ok("a resposta cortada e continuada, e nao devolvida pela metade",
       'stop_reason", "") == "max_tokens"' in _corpo and "while" in _corpo)
    ok("a continuacao devolve o texto parcial como turno do assistente",
       '"role": "assistant", "content": texto_raw' in _corpo)
    ok("os pedacos sao colados", "texto_raw += _pedaco" in _corpo)
    ok("e o laco tem teto, para nao virar conta aberta",
       "_rodadas_cont < 8" in _corpo)
    _aviso = _corpo.split("_cortada or _teve_fragmento")[1][:600]
    ok("o aviso da tela nao manda a pessoa dividir a mensagem",
       ("duas " + "mensagens") not in _aviso)
    ok("o teto de tokens comporta as nove pecas", "max_tokens=8000" in _corpo)
    # RESPOSTA SO DE FERRAMENTA nao pode entrar no laco: um turno de
    # assistente com conteudo vazio e recusado pela API, e o conserto do
    # corte viraria um erro novo.
    ok("resposta sem texto nao entra na continuacao",
       "and texto_raw.strip()" in _corpo)

    # ── A LINGUAGEM COM QUEM USA ────────────────────────────────────────
    #
    # Relato de 25/09: "ele esta exigindo linguagem tecnica, esta falando
    # sobre diminuir a imagem com % e sobre espacamento". E a mensagem de
    # falha do ajuste ainda devolvia a lição de casa para ela: "tente
    # descrever de outro jeito".
    # OS DOIS RAMOS: sem conteudo gerado (so perguntas) e com conteudo. A
    # regra tem de valer nos dois — ela morava so no segundo, e a conversa
    # comeca no primeiro.
    _sis = _montar_system("myrella", False)
    st.session_state["img_galeria"] = [{"tipo": "1", "bytes": b""}]
    _sis_com = _montar_system("myrella", False)
    st.session_state.pop("img_galeria", None)
    ok("a regra vale tambem com conteudo gerado na tela",
       "COMO VOCÊ FALA COM A PESSOA" in _sis_com)
    ok("a regra das duas linguagens esta no system",
       "COMO VOCÊ FALA COM A PESSOA" in _sis)
    ok("e ela nomeia os termos proibidos na conversa",
       "pixel" in _sis and "espaçamento" in _sis)
    ok("e proibe devolver a licao de casa para quem pediu",
       "NUNCA peça que ela escreva de outro jeito" in _sis)
    ok("dizendo de quem e o trabalho de traduzir",
       "o trabalho de traduzir para\no gerador é SEU" in _sis
       or "traduzir para o gerador é SEU" in _sis.replace("\n", " "))

    # ── O AVISO AUTOMATICO DO APP ───────────────────────────────────────
    # Ele entra na conversa como fala do assistente; se a lista nao existir,
    # nasce. O aviso que nao chega ao chat e aviso que ninguem le.
    st.session_state.pop("ms_chat_hist", None)
    iniciar_conversa("Faltou o peso do produto.")
    _h = st.session_state.get("ms_chat_hist") or []
    ok("o aviso do app entra no historico do chat", len(_h) == 1)
    ok("e entra como fala do assistente", _h[0]["role"] == "assistant")
    iniciar_conversa("E as medidas.")
    ok("o segundo aviso nao apaga o primeiro",
       len(st.session_state["ms_chat_hist"]) == 2)

    # ══ A IMAGEM QUE O COLABORADOR ANEXA TEM DE VIAJAR ══════════════════
    #
    # Dono, 29/09: "eles mandaram a imagem no chat para ficar claro o que ele
    # pediu".
    #
    # O anexo chegava ao chat e parava nele. O comando guardava só
    # `{"num", "instrucao"}` — texto — e o motor recebia a peça mais a frase.
    # Toda a informação visual (ONDE está cortado, QUAL cota trocar, o que
    # foi circulado) se perdia na tradução para texto, que é justamente o que
    # o colaborador anexou a imagem para não ter de fazer.
    #
    # Foi por isso que a conversa do Tigre virou vai-e-vem: o chat descreveu
    # o ANEXO numa resposta e a PEÇA 2 da galeria na seguinte, e as duas não
    # batiam — porque são imagens diferentes, e ele não tinha como dizer isso.
    _h_anexo = [
        {"role": "user", "content": "olha essa",
         "img_bytes": [b"arte-marcada-1", b"arte-marcada-2"]},
        {"role": "assistant", "content": "vi"},
        {"role": "user", "content": "muda a cota para 25"},
    ]
    ok("a referência é a do ÚLTIMO anexo da conversa",
       referencia_do_pedido(_h_anexo) == [b"arte-marcada-1", b"arte-marcada-2"])

    # ANEXO ANTIGO NÃO VALE PARA PEDIDO NOVO. Uma imagem mandada há vinte
    # mensagens, sobre outra peça, entraria como referência do que se pede
    # agora — e referência errada é pior que referência nenhuma: o motor
    # tenta parecer com ela.
    _h_velho = [{"role": "user", "content": "olha", "img_bytes": [b"antiga"]}]
    _h_velho += [{"role": "assistant", "content": "ok"},
                 {"role": "user", "content": "a"}] * 4
    ok("anexo de muitas mensagens atrás não vira referência",
       referencia_do_pedido(_h_velho) == [])
    ok("conversa sem anexo nenhum devolve vazio",
       referencia_do_pedido([{"role": "user", "content": "muda a cota"}]) == [])
    ok("histórico vazio não explode", referencia_do_pedido([]) == [])
    ok("e None também não", referencia_do_pedido(None) == [])

    # O CHAT SABE QUE SÃO DUAS IMAGENS DIFERENTES.
    #
    # Ele descreveu o ANEXO numa resposta e a PEÇA 2 da galeria na seguinte,
    # como se fossem a mesma — e disse "não tem nenhum número escrito" sobre
    # uma arte cheia de cotas. A ferramenta que ele usa para olhar peça passa
    # a dizer, na própria descrição, que o anexo é a REFERÊNCIA do pedido e
    # não a peça.
    import ferramentas_chat as _fc_anexo
    _desc_ver = next(
        (f.get("description", "") for f in _fc_anexo.FERRAMENTAS
         if f.get("name") == "ver_imagem"), "")
    ok("a ferramenta de olhar peça distingue o anexo da galeria",
       "NÃO É A PEÇA DA GALERIA" in _desc_ver)
    ok("e manda perguntar em vez de adivinhar",
       "pergunte o número" in _desc_ver)

    # E O COMANDO LEVA A REFERÊNCIA JUNTO — por AST, na montagem do comando.
    import ast as _ast_ax, inspect as _insp_ax
    _arv_ax = _ast_ax.parse(_insp_ax.getsource(_executar_comando).lstrip())
    # A GUARDA OLHA A FILA DO AJUSTE, E NAO "o ultimo dict com num e
    # instrucao".
    #
    # Ela varria todos os dicts e ficava com o ULTIMO que tivesse `num` e
    # `instrucao` — e a fila do REFAZER tem os dois e nao tem referencia.
    # Passava por ordem de aparicao: bastou o roteador acrescentar um
    # append ao refazer para ela reprovar o ajuste, que estava certo.
    # Guarda que depende da ordem do arquivo mede o arquivo, nao a regra.
    _leva = False
    for _n_ax in _ast_ax.walk(_arv_ax):
        if not (isinstance(_n_ax, _ast_ax.Call)
                and isinstance(_n_ax.func, _ast_ax.Attribute)
                and _n_ax.func.attr == "append"
                and _n_ax.args
                and isinstance(_n_ax.args[0], _ast_ax.Dict)):
            continue
        if "chat_img_pendente" not in _ast_ax.unparse(_n_ax.func):
            continue
        _chaves = {getattr(_k, "value", None) for _k in _n_ax.args[0].keys}
        if "num" in _chaves and "instrucao" in _chaves:
            _leva = "referencia" in _chaves
    ok("o comando de ajuste leva a referência do pedido", _leva)

    # ── UM DONO PARA O ANÚNCIO, E A OBSERVAÇÃO FICA ────────────────────
    #
    # 01/10: duas linhas seguidas na tela, dizendo a mesma coisa — uma do
    # modelo em texto livre, outra do código. E a do modelo anuncia o que
    # ainda não aconteceu: ele não sabe se a fila foi aceita.
    _resp_real = (
        "Vi a imagem 3: a caixa está aberta em cima do criado-mudo, com "
        "interior bege e cerca de 12 compartimentos em duas fileiras.\n"
        "Vou deixar 6 compartimentos em fileira única e todo o interior "
        "preto.\n\n"
        "🔄 Instrução enviada para a **Imagem 3** — acompanhe na aba "
        "Imagem. As outras imagens ficam como estão.")
    _limpo = sem_anuncio_de_acao(_resp_real)
    ok("o anúncio duplicado do modelo sai do texto livre",
       "Instrução enviada" not in _limpo
       and "acompanhe na aba" not in _limpo.lower())
    # A LINHA DE INTERPRETAÇÃO FICA, e a distinção é de propósito.
    #
    # "Vou deixar 6 compartimentos em fileira única" é o modelo dizendo o que
    # ENTENDEU do pedido — é a chance de o colaborador corrigir antes de
    # gastar uma geração. Não é anúncio de execução, e o sistema não repete
    # isso. Some só o que ele diz sobre a AÇÃO: "vou ajustar", "vou refazer",
    # "instrução enviada".
    ok("o que ele ENTENDEU do pedido fica — é onde dá para corrigir",
       "Vou deixar 6 compartimentos" in _limpo)
    ok("mas 'vou ajustar' e 'vou refazer' saem",
       sem_anuncio_de_acao("Vou ajustar a imagem 3 agora.") == ""
       and sem_anuncio_de_acao("Vou refazer a peça.") == "")
    ok("MAS a observação de que ele OLHOU a peça fica",
       "cerca de 12 compartimentos" in _limpo
       and "interior bege" in _limpo)
    ok("texto sem anúncio nenhum volta igual",
       sem_anuncio_de_acao("A peça 2 tem três cartões.")
       == "A peça 2 tem três cartões.")
    ok("vazio e None não derrubam",
       sem_anuncio_de_acao("") == "" and sem_anuncio_de_acao(None) == "")
    # E O CÓDIGO É QUEM JUNTA: a limpeza roda no caminho real, e não só
    # nesta função isolada — foi assim que uma guarda desta base nasceu
    # fraca, exercitando a função que eu tinha acabado de escrever.
    import inspect as _insp_an
    _fonte_pag = _insp_an.getsource(renderizar_chat)
    ok("a limpeza roda onde o texto e o feedback são juntados",
       "sem_anuncio_de_acao(resposta)" in _fonte_pag)
    # O SYSTEM PROMPT TEM DOIS CAMINHOS: sem conteúdo gerado ele é só
    # perguntas-e-respostas, e nem traz a lista de comandos. A regra do
    # anúncio mora no caminho COM comandos — medir o outro seria medir um
    # texto que não é o que o modelo recebe quando há imagens na tela.
    _gal_antes = st.session_state.get("img_galeria")
    try:
        st.session_state["img_galeria"] = [{"tipo": "2. Benefícios"}]
        _sys_cmd = _montar_system()
    finally:
        if _gal_antes is None:
            st.session_state.pop("img_galeria", None)
        else:
            st.session_state["img_galeria"] = _gal_antes
    ok("a instrução de sistema pede que ele nem escreva o anúncio",
       "NUNCA ANUNCIE A EXECUÇÃO EM TEXTO LIVRE" in _sys_cmd)
    ok("e diz o que ELE escreve no lugar — o que viu",
       "é a observação" in _sys_cmd)

    # ── A REFERÊNCIA ANEXADA VIAJA NAS DUAS FILAS ──────────────────────
    #
    # Ela só ia na do AJUSTE. Quem anexava uma imagem de exemplo e caía no
    # refazer perdia o anexo: o motor recebia a frase e nenhuma imagem do
    # que a pessoa queria.
    import ast as _ast_rf
    _arv_rf = _ast_rf.parse(_insp_an.getsource(_executar_comando).lstrip())
    _filas = {}
    for _n_rf in _ast_rf.walk(_arv_rf):
        if not (isinstance(_n_rf, _ast_rf.Call)
                and isinstance(_n_rf.func, _ast_rf.Attribute)
                and _n_rf.func.attr == "append"
                and _n_rf.args
                and isinstance(_n_rf.args[0], _ast_rf.Dict)):
            continue
        _onde = _ast_rf.unparse(_n_rf.func)
        _ch = {getattr(_k, "value", None) for _k in _n_rf.args[0].keys}
        if "num" not in _ch or "instrucao" not in _ch:
            continue
        for _fila in ("chat_img_pendente", "chat_refazer_imagem"):
            if _fila in _onde:
                _filas.setdefault(_fila, []).append("referencia" in _ch)
    ok("as duas filas existem no código", len(_filas) == 2)
    for _fila, _tem in sorted(_filas.items()):
        ok(f"todo comando de «{_fila}» leva a referência", all(_tem))

    # ── O ROTEADOR AJUSTAR x REFAZER ────────────────────────────────────
    #
    # 01/10: "mudar a quantidade de divisorias para 6" foi parar no ajuste
    # fino — edicao cirurgica, que nao recompoe geometria. Devolveu a
    # imagem intacta quatro rodadas seguidas, sem erro nenhum.
    _fonte_exec = _insp_ax.getsource(_executar_comando)
    ok("o chat consulta o roteador antes de enfileirar o ajuste",
       "classificar_edicao(instrucao)" in _fonte_exec)
    ok("e o pedido roteado vai para a fila do REFAZER",
       "chat_refazer_imagem" in _fonte_exec.split(
           "classificar_edicao(instrucao)")[1][:600])
    # E A CLASSIFICACAO MEDIDA NOS CASOS REAIS DA CONVERSA DE 01/10.
    import imagem as _img_cls
    for _ped, _esp in (
            ("mudar a cor interior do produto para a cor preta", "ajustar"),
            ("mudar a quantidade de divisorias para 6 divisorias", "refazer"),
            ("colocar 6 divisorias", "refazer"),
            ("mudar a cor interior para preta, e mudar a quantidade de "
             "divisorias para 6", "refazer"),
            ("aumente o produto em 20%", "ajustar"),
            ("tirar a faixa branca da borda", "ajustar"),
            ("uma pessoa entregando o produto para outra", "refazer"),
            ("corrigir o texto do primeiro cartao", "ajustar")):
        ok(f"roteador: «{_ped[:44]}» -> {_esp}",
           _img_cls.classificar_edicao(_ped)[0] == _esp)
    ok("e quando roteia, ele diz POR QUE",
       bool(_img_cls.classificar_edicao("colocar 6 divisorias")[1]))

    # ══ O COMANDO QUE O CHAT MANDAVA E NINGUÉM EXECUTAVA ════════════════
    #
    # Dono, 29/09: *"localizar comandos sem conexão (...) informações e
    # comandos ignorados ou que se perdem"*. O oitavo verificador achou UM em
    # todo o fluxo do chat, e era este.
    #
    # `gerar_imagens_faltantes` respondia "🖼️ Vou gerar as 7 imagens que
    # faltam — abra a aba Imagem para acompanhar", escrevia
    # `chat_gerar_faltantes` e NENHUMA linha do sistema lia essa chave. Está
    # na transcrição que o dono mandou: a colaboradora pediu, ele prometeu
    # sete peças, e nunca gerou uma. Mentira que o sistema conta por engano é
    # pior que recusa, porque a pessoa espera.
    #
    # A CORREÇÃO NÃO É UM SEGUNDO MOTOR DE GERAÇÃO. A aba Imagem já tem o
    # modo "Selecionar" com o multiselect `img_tipos_multi`: o chat deixa a
    # aba PRONTA, com os tipos que faltam já marcados, e quem confirma o
    # gasto é o colaborador. Criar aqui um segundo laço de geração seria a
    # Forma 5 — duas respostas para a mesma pergunta, e elas discordam.
    import imagem as _img_gf
    _padrao = list(_img_gf.TIPOS_PADRAO)
    st.session_state.clear()
    st.session_state["img_galeria"] = [{"tipo": _padrao[0]}, {"tipo": _padrao[2]}]
    _falta = tipos_que_faltam(st.session_state["img_galeria"], _padrao)
    ok("acha os tipos que faltam na galeria", len(_falta) == len(_padrao) - 2)
    ok("e não repete os que já existem",
       _padrao[0] not in _falta and _padrao[2] not in _falta)
    ok("galeria vazia: falta o padrão inteiro",
       len(tipos_que_faltam([], _padrao)) == len(_padrao))
    ok("galeria completa: não falta nada",
       tipos_que_faltam([{"tipo": t} for t in _padrao], _padrao) == [])

    # ── O PEDIDO, E NAO A ESCRITA NA CHAVE DO WIDGET ────────────────────
    #
    # ESTA GUARDA ESTAVA ERRADA, e foi ela que deixou o defeito passar.
    #
    # Ela exigia `img_tipos_multi` e `img_modo` escritos aqui — que sao chaves
    # de widget (`imagem.py:9648` e `imagem.py:9211`). Com o `session_state`
    # deste autoteste, um dicionario puro, a escrita funciona; no Streamlit,
    # depois de o widget nascer, ela levanta. E o chat e desenhado DEPOIS da
    # pagina (`app.py:2092`).
    #
    # Teste do dono, 05/10: duas pecas faltando por timeout, ele pediu as duas
    # no chat, e o comando morreu com "img_modo cannot be modified after the
    # widget with key img_modo is instantiated". A guarda media a funcao num
    # mundo em que a regra do Streamlit nao existe — Forma 7: duplo mais pobre
    # que a realidade ABSOLVE o culpado.
    #
    # Agora a funcao so deixa o PEDIDO; quem aplica e `pagina_imagem`, antes
    # dos widgets. E quem confere o caminho inteiro e `checar_tela`, cujo
    # duplo aprendeu a recusar o que o Streamlit recusa.
    preparar_geracao_dos_faltantes(_falta)
    ok("os tipos faltantes viram um PEDIDO para a aba",
       (st.session_state.get("img_pedido_de_pecas") or {}).get("tipos") == _falta)
    ok("e nenhuma chave de widget e escrita aqui",
       "img_modo" not in st.session_state
       and "img_tipos_multi" not in st.session_state)

    # SEM FALTANTE, NÃO MEXE NA TELA. Trocar o modo de quem não pediu nada é
    # tirar a tela do lugar debaixo da mão do colaborador.
    st.session_state.clear()
    preparar_geracao_dos_faltantes([])
    ok("sem faltante nenhum, a tela não é mexida",
       "img_pedido_de_pecas" not in st.session_state)

    # ══ LIMPAR CHAT ═════════════════════════════════════════════════════
    #
    # A GUARDA FOI ESCRITA ANTES DO BOTAO. Escrita depois, ela sai parecida
    # com o que ja foi feito — tres guardas desta base nasceram erradas assim.
    #
    # O QUE LIMPAR NAO PODE LEVAR JUNTO e o centro disto. "Limpar a conversa"
    # e "jogar fora o trabalho" sao coisas diferentes, e o estado do chat
    # mistura as duas: tres das seis chaves dele sao COMANDOS JA ACEITOS que
    # a aba Imagem ainda vai executar. Apagar a conversa e levar a fila junto
    # seria perder geracao paga, em silencio.
    st.session_state.clear()
    st.session_state["ms_chat_hist"] = [
        {"role": "assistant", "content": "Olá"},
        {"role": "user", "content": "refaça a imagem 2"},
    ]
    st.session_state["chat_pendente"] = {"texto": "e a 3?", "imagens": []}
    st.session_state["chat_anexo_versao"] = 4
    # O TRABALHO, que nao e a conversa:
    st.session_state["chat_refazer_imagem"] = [{"num": 2, "instrucao": "x"}]
    st.session_state["chat_img_pendente"] = [{"num": 1}]
    st.session_state["chat_refazer_todas"] = {"instrucao": "y"}
    st.session_state["img_galeria"] = [{"tipo": "1", "bytes": b"peca"}]
    st.session_state["img_nome_produto"] = "Caneca Térmica Medieval 400Ml"
    st.session_state["img_triagem_plano"] = {"plano": [{"tipo": "1"}]}
    st.session_state["img_fotos_originais"] = [b"foto"]

    limpar_conversa()

    ok("limpar apaga as mensagens da conversa",
       st.session_state.get("ms_chat_hist") == [])
    ok("e a pergunta que estava sendo respondida",
       "chat_pendente" not in st.session_state)
    # O ANEXO PRESO. A chave do `file_uploader` carrega esta versao
    # (chat_assistente.py:1205): sem trocar o numero, a foto anexada continua
    # pendurada num chat que acabou de ser zerado.
    ok("e zera o campo de anexo, soltando a foto presa",
       st.session_state.get("chat_anexo_versao") == 5)

    ok("mas NAO cancela a peca que ja foi mandada refazer",
       st.session_state.get("chat_refazer_imagem") == [{"num": 2, "instrucao": "x"}])
    ok("nem a imagem na fila de ajuste",
       st.session_state.get("chat_img_pendente") == [{"num": 1}])
    ok("nem o lote inteiro na fila",
       st.session_state.get("chat_refazer_todas") == {"instrucao": "y"})

    ok("e nao encosta na galeria",
       st.session_state.get("img_galeria") == [{"tipo": "1", "bytes": b"peca"}])
    ok("nem no nome do produto",
       st.session_state.get("img_nome_produto") == "Caneca Térmica Medieval 400Ml")
    ok("nem no plano da triagem",
       st.session_state.get("img_triagem_plano") == {"plano": [{"tipo": "1"}]})
    ok("nem nas fotos do produto",
       st.session_state.get("img_fotos_originais") == [b"foto"])

    # DUAS VEZES NAO QUEBRA, e sem a chave de versao ela nasce.
    st.session_state.clear()
    limpar_conversa()
    ok("limpar com a conversa ja vazia nao quebra",
       st.session_state.get("ms_chat_hist") == []
       and st.session_state.get("chat_anexo_versao") == 1)

    # ── E O BOTAO EXISTE NA TELA, E CHAMA ESTA FUNCAO ───────────────────
    #
    # Nenhum teste de unidade pega uma chamada que NAO EXISTE. A funcao
    # perfeita que ninguem chama foi o defeito de 29/09, duas vezes no mesmo
    # dia — e e por isso que esta guarda le a ARVORE de `renderizar_chat`.
    #
    # Por AST, e nao por texto: o texto "limpar_conversa" aparece neste
    # proprio comentario, e guarda que varre texto se encontra a si mesma.
    import ast as _ast_lc
    import inspect as _insp_lc
    _arv_lc = _ast_lc.parse(_insp_lc.getsource(renderizar_chat).lstrip())
    _chama_lc = any(
        (getattr(_n.func, "attr", "") or getattr(_n.func, "id", ""))
        == "limpar_conversa"
        for _n in _ast_lc.walk(_arv_lc) if isinstance(_n, _ast_lc.Call))
    ok("a tela do chat chama limpar_conversa", _chama_lc)

    _tem_botao_lc = any(
        (getattr(_n.func, "attr", "") or getattr(_n.func, "id", "")) == "button"
        and any(isinstance(_a, _ast_lc.Constant) and _a.value == "Limpar Chat"
                for _a in _n.args)
        for _n in _ast_lc.walk(_arv_lc) if isinstance(_n, _ast_lc.Call))
    ok("e o botao se chama 'Limpar Chat', escrito assim", _tem_botao_lc)

    # NA MESMA FILEIRA DO ANEXO. O dono aprovou o botao na linha do clipe, e
    # nao numa linha propria: `st.columns` e quem poe os dois lado a lado.
    #
    # ESTA GUARDA FOI ENFRAQUECIDA POR MIM EM 27/10, e o `checar_mutacao`
    # cobrou. Ela procurava QUALQUER `st.columns` no bloco — e quando o campo
    # de escrever virou um formulario com duas colunas proprias, ela passou a
    # achar ESSAS e dar verde com o botao fora da fileira do anexo.
    #
    # Agora ela procura a atribuicao que de fato poe os dois lado a lado:
    # `_col_anexo, _col_limpar = st.columns(...)`. Duas colunas numa linha
    # qualquer do bloco nao respondem a pergunta "o botao esta na fileira do
    # clipe?".
    _fileira_lc = any(
        isinstance(_n, _ast_lc.Assign)
        and isinstance(_n.targets[0], _ast_lc.Tuple)
        and [getattr(_e, "id", "") for _e in _n.targets[0].elts]
        == ["_col_anexo", "_col_limpar"]
        and isinstance(_n.value, _ast_lc.Call)
        and (getattr(_n.value.func, "attr", "")
             or getattr(_n.value.func, "id", "")) == "columns"
        for _n in _ast_lc.walk(_arv_lc))
    ok("e ele divide a fileira com o anexo (st.columns)", _fileira_lc)

    # ══ "NAO HA TRIAGEM" COM O PLANO NA TELA (varredura de 28/10) ═══════
    #
    # `img_triagem_config` e APAGADA quando o laco da geracao termina — ela
    # tambem serve de sinal de "plano ja consumido" — e a copia vai para
    # `img_config_gerada`. Lendo a chave crua, este comando respondia "nao ha
    # triagem em andamento" DEPOIS de gerar, que e exatamente quando o
    # colaborador da o dado que faltava para destravar a peca bloqueada.
    #
    # O ESTADO VEM DO SISTEMA: a chave da copia e `imagem.CHAVE_CONFIG_GERADA`,
    # lida de la e nao escrita a mao — foi um nome inventado no teste que
    # deixou o botao dos oito prompts quebrar com a guarda verde.
    import imagem as _img_tr
    st.session_state.clear()
    st.session_state[_img_tr.CHAVE_CONFIG_GERADA] = {
        "nome_produto": "Garrafa Térmica",
        "tipos": [_img_tr.TIPOS_PADRAO[4]],
        "dados_descricao": {}, "fotos_bytes": []}
    _resp_tr = _executar_comando({"acao": "preencher_dados_triagem",
                                  "dados": {"peso": "350g"}}) or ""
    ok("depois de gerar, o chat NAO diz que nao ha triagem",
       "não há triagem em andamento" not in _resp_tr.lower()
       and "nao ha triagem" not in _resp_tr.lower())
    ok("e ele pede o re-run para a aba",
       st.session_state.get("img_rerun_triagem") is True)
    # E O DADO ENTROU NA CONFIG, que e o que destrava a peca.
    ok("e o peso que faltava entrou na config da geracao",
       (_da_geracao("config").get("dados_descricao") or {}).get("peso")
       == "350g")
    # SEM TRIAGEM NENHUMA ele continua recusando, e e correto.
    st.session_state.clear()
    ok("sem triagem nenhuma, ele continua recusando",
       "triagem em andamento" in (_executar_comando(
           {"acao": "preencher_dados_triagem", "dados": {"peso": "1kg"}}) or ""))
    st.session_state.clear()

    # ══ O ANEXO QUE SUMIA EM SILENCIO (dono, 27/10) ═════════════════════
    #
    # *"mesmo anexando a foto no chat, o sistema diz para enviar porque ele
    # nao tem acesso"*.
    #
    # O chat tinha laco PROPRIO de leitura de anexo, com `except: pass`.
    # Quando o Studio reinicia, o Streamlit devolve `DeletedFile` no lugar do
    # arquivo — sem `.getvalue()` —, a excecao era engolida, e o anexo sumia
    # sem uma palavra: a foto na tela, o modelo recebendo nada.
    #
    # Por AST, e nao pela palavra: o comentario acima cita os dois nomes.
    import ast as _ast_an
    import inspect as _insp_an
    _arv_an = _ast_an.parse(_insp_an.getsource(renderizar_chat).lstrip())
    _usa_porta = any(
        isinstance(_n, _ast_an.Call)
        and (getattr(_n.func, "attr", "")
             or getattr(_n.func, "id", "")) == "revisar_anexos"
        for _n in _ast_an.walk(_arv_an))
    ok("o anexo do chat passa pela porta do Studio", _usa_porta)
    # E NENHUM LACO PROPRIO SOBROU: `getvalue()` direto no bloco do chat e o
    # caminho que engolia o `DeletedFile`.
    ok("e o chat nao le o arquivo por conta propria",
       not any(isinstance(_n, _ast_an.Call)
               and getattr(_n.func, "attr", "") == "getvalue"
               for _n in _ast_an.walk(_arv_an)))

    # ══ A PECA GERADA APARECE NA CONVERSA (27/10) ═══════════════════════
    #
    # Dono: *"quero que as imagens aparecam no chat, conforme eles pecam. Se
    # for para ficar aparecendo abaixo, e mais facil voltar o chat para a
    # lateral (...) ele responde, o colaborador tem que baixar a tela para ver
    # o resultado, subir a tela de novo para falar com o chat, isso esta
    # extremamente infuncional"*.
    #
    # A GUARDA LE O BLOCO, e nao o arquivo: guarda que varre o arquivo se
    # encontra a si mesma. E ela procura a CHAMADA por AST, nao a palavra —
    # procurar o texto acharia este proprio comentario, e tirar a chamada de
    # verdade nao reprovaria nada. E a licao do `.normalizar_imagem(`.
    import ast as _ast_pc
    import inspect as _insp_pc
    _corpo_pc = _insp_pc.getsource(renderizar_chat)
    _arv_pc = _ast_pc.parse(_corpo_pc.lstrip())
    _le_a_peca = any(
        isinstance(_n, _ast_pc.Call)
        and (getattr(_n.func, "attr", "") == "get")
        and any(isinstance(_a, _ast_pc.Constant) and _a.value == "peca"
                for _a in _n.args)
        for _n in _ast_pc.walk(_arv_pc))
    ok("a conversa le o numero da peca de cada fala", _le_a_peca)

    # ── A TELA NAO PODE ROLAR SOZINHA (dono, 27/10) ─────────────────────
    #
    # `st.chat_input` no corpo da pagina e preso ao fim dela pelo Streamlit, e
    # a cada envio a pagina e rolada ate ele. Na lateral isso nunca apareceu;
    # no centro, cada resposta jogava a tela para baixo e o colaborador subia
    # de novo para escrever.
    #
    # A guarda le o BLOCO (`getsource`), nunca o arquivo: guarda que varre o
    # arquivo se encontra a si mesma — e este comentario cita o nome.
    ok("o campo de escrever NAO e o `chat_input` preso ao fim da pagina",
       not any(isinstance(_n, _ast_pc.Call)
               and (getattr(_n.func, "attr", "")
                    or getattr(_n.func, "id", "")) == "chat_input"
               for _n in _ast_pc.walk(_arv_pc)))
    # E O QUE ELE DAVA CONTINUA: Enter envia (e o que um form faz) e o campo
    # esvazia sozinho. Sem o `clear_on_submit`, a mesma mensagem seria
    # reenviada a cada passada.
    _forms = [_n for _n in _ast_pc.walk(_arv_pc)
              if isinstance(_n, _ast_pc.Call)
              and (getattr(_n.func, "attr", "") or getattr(_n.func, "id", ""))
              == "form"]
    ok("o campo vive num formulario, que e o que faz o Enter enviar",
       bool(_forms))
    ok("e o formulario esvazia o campo ao enviar",
       any(_k.arg == "clear_on_submit"
           and getattr(_k.value, "value", False) is True
           for _f in _forms for _k in _f.keywords))
    # E DESENHA IMAGEM a partir dele. Ler o numero e nao desenhar nada seria
    # a fala dizendo "pronta" sem a peca ao lado — que e o defeito de volta.
    _desenha = any(
        isinstance(_n, _ast_pc.Call)
        and (getattr(_n.func, "attr", "") or getattr(_n.func, "id", "")) == "image"
        for _n in _ast_pc.walk(_arv_pc))
    ok("e desenha a imagem dentro dela", _desenha)
    # OS BYTES SAO BUSCADOS NA GALERIA, e nao guardados na fala: depois de um
    # ajuste o numero aponta para a versao nova, e os bytes mostrariam para
    # sempre a velha ao lado de um texto falando da nova.
    ok("e os bytes vem da galeria, na hora de desenhar",
       'st.session_state.get("img_galeria")' in _corpo_pc)

    # ══ PEDIR UMA PECA PELA CONVERSA (23/10) ════════════════════════════
    #
    # AS GUARDAS FORAM ESCRITAS ANTES DOS RAMOS. E a ENTRADA DELAS SAI DO
    # SISTEMA, nao da minha cabeca: `TIPOS_PADRAO` e lido do modulo `imagem`,
    # que e quem monta os rotulos de verdade. Foi exatamente isto que faltou
    # no botao dos oito prompts — a guarda verde com `direcao_arte` como
    # texto, quando no sistema ela e dicionario.
    import imagem as _img_t
    _PADRAO_T = list(_img_t.TIPOS_PADRAO)
    _LIVRE_T = _img_t.PERSONALIZADO

    ok("o rotulo exato casa consigo mesmo",
       _casar_tipo(_PADRAO_T[2], _PADRAO_T, _LIVRE_T) == _PADRAO_T[2])
    ok("o numero da peca casa com o rotulo daquela posicao",
       _casar_tipo("3", _PADRAO_T, _LIVRE_T) == _PADRAO_T[2]
       and _casar_tipo("peca 5", _PADRAO_T, _LIVRE_T) == _PADRAO_T[4])
    ok("o rotulo com hifen simples, que o modelo escreve, tambem casa",
       _casar_tipo("1 - Capa do anuncio", _PADRAO_T, _LIVRE_T) == _PADRAO_T[0])
    ok("a peca fora do padrao vai para o rotulo livre",
       _casar_tipo("outro modelo", _PADRAO_T, _LIVRE_T) == _LIVRE_T
       and _casar_tipo("personalizado", _PADRAO_T, _LIVRE_T) == _LIVRE_T)
    # O QUE NAO CASA NAO VIRA PALPITE. Devolver o rotulo mais parecido
    # geraria uma peca com as regras de outra, e ninguem veria por que.
    ok("o que nao e peca nenhuma devolve vazio, e nao o mais parecido",
       _casar_tipo("uma foto bonita do produto", _PADRAO_T, _LIVRE_T) == ""
       and _casar_tipo("99", _PADRAO_T, _LIVRE_T) == ""
       and _casar_tipo("", _PADRAO_T, _LIVRE_T) == "")

    # ── SO O PRODUTO ABERTO JA HABILITA O COMANDO DE GERAR ──────────────
    #
    # ESTE ERA O BURACO. Sem galeria, sem titulo e sem descricao,
    # `_montar_system` saia por cima com o prompt de "so perguntas" e NENHUM
    # comando — entao "gera a capa", com o nome do produto preenchido e nada
    # gerado ainda, recebia um passo a passo de como fazer na mao. E esse e
    # exatamente o instante em que o colaborador comeca a trabalhar.
    st.session_state.clear()
    _sem_nada = _montar_system("myrelladesouza", eh_admin=False)
    ok("sem produto e sem nada gerado, nao ha comando nenhum",
       "gerar_imagem" not in _sem_nada)
    st.session_state.clear()
    st.session_state["img_nome_produto_input"] = "Prendedor de Roupa"
    _so_produto = _montar_system("myrelladesouza", eh_admin=False)
    ok("com o PRODUTO aberto, o comando de gerar uma peca aparece",
       "gerar_imagem" in _so_produto)
    ok("e o menu numerado tambem", "qual_imagem" in _so_produto)
    ok("e a regra de nao inventar dado vem escrita junto",
       "NUNCA INVENTE DADO DO PRODUTO" in _so_produto)

    # ── O PEDIDO, PELA CADEIA DE VERDADE ────────────────────────────────
    #
    # A assercao parte de `_executar_comando`, que e quem a tela chama, e nao
    # de `pedir_pecas` sozinha. Testar a funcao isolada mede as bordas;
    # testar a cadeia mede o que acontece.
    st.session_state.clear()
    st.session_state["img_nome_produto_input"] = "Prendedor de Roupa"
    _r_t = _executar_comando({"acao": "gerar_imagem", "tipos": ["3"],
                              "descricao": "varal com 6 prendedores"})
    _ped_t = st.session_state.get("img_pedido_de_pecas") or {}
    ok("pedir a peca 3 pela conversa deixa o pedido com o rotulo oficial",
       _ped_t.get("tipos") == [_PADRAO_T[2]])
    ok("e a descricao do colaborador vai junto",
       _ped_t.get("descricao") == "varal com 6 prendedores")
    # A REGRA DO STREAMLIT: o chat e desenhado DEPOIS da pagina, e escrever
    # em chave de widget ali derruba o comando. Foi o erro de 05/10.
    ok("e NENHUMA chave de widget e escrita aqui",
       not any(k in st.session_state for k in
               ("img_modo", "img_tipo_unico", "img_tipos_multi")))
    ok("e o sistema responde dizendo que NAO gerou sozinho",
       isinstance(_r_t, str) and "quem confirma o gasto" in _r_t)

    st.session_state.clear()
    st.session_state["img_nome_produto_input"] = "Prendedor de Roupa"
    _executar_comando({"acao": "gerar_imagem", "tipos": ["nao existe isso"]})
    ok("rotulo que nao existe NAO vira pedido",
       "img_pedido_de_pecas" not in st.session_state)

    st.session_state.clear()
    st.session_state["img_nome_produto_input"] = "Prendedor de Roupa"
    _executar_comando({"acao": "gerar_imagem", "tipos": ["outra coisa"],
                       "descricao": "o prendedor virando cabide de chaveiro"})
    ok("a peca FORA DO PADRAO vira pedido, e no rotulo livre",
       (st.session_state.get("img_pedido_de_pecas") or {}).get("tipos")
       == [_LIVRE_T])

    # ── O MENU NUMERADO ─────────────────────────────────────────────────
    #
    # A LISTA SAI DE `TIPOS_PADRAO`. Se o texto do modelo a escrevesse,
    # haveria duas listas de pecas e elas passariam a discordar.
    st.session_state.clear()
    st.session_state["img_nome_produto_input"] = "Prendedor de Roupa"
    _menu_t = _executar_comando({"acao": "qual_imagem"}) or ""
    ok("o menu numerado tem uma linha por peca do padrao",
       all(f"{i + 1}." in _menu_t for i in range(len(_PADRAO_T))))
    ok("e uma linha a mais para a peca fora do padrao",
       f"{len(_PADRAO_T) + 1}." in _menu_t and "Outra coisa" in _menu_t)
    # O NOME CURTO, como o dono pediu em 23/10: *"Somente o nome curto de
    # cada descricao que eu mandei das 8 pecas"*.
    ok("e cada linha traz o nome curto, sem o numero do rotulo repetido",
       "Capa do anúncio (fundo branco)" in _menu_t
       and "1 — Capa" not in _menu_t)

    # ── O DADO QUE FALTA ────────────────────────────────────────────────
    st.session_state.clear()
    st.session_state["img_nome_produto_input"] = "Prendedor de Roupa"
    _falta_t = _executar_comando(
        {"acao": "falta_informacao",
         "perguntas": ["quantos prendedores vêm no kit", "  ", ""]}) or ""
    ok("a pergunta aberta fica registrada para o resumo da tela",
       st.session_state.get("img_perguntas_abertas")
       == ["quantos prendedores vêm no kit"])
    ok("e ela aparece na resposta", "no kit" in _falta_t)

    # ══ A MESMA PECA, OUTRO MODELO DA VARIACAO (23/10) ══════════════════
    #
    # Dono: *"apos uma imagem validada essa solicitacao seria feita com o
    # colaborador anexando uma foto da cor ou do outro modelo da variacao"*.
    #
    # SEM A FOTO, NAO ENFILEIRA. "Azul" e uma palavra: o gerador escolheria
    # um azul qualquer, e a peca sairia parecida com nada. Esta e a assercao
    # que cumpre *"O sistema nao pode inventar NADA"*.
    st.session_state.clear()
    st.session_state["img_galeria"] = [
        {"tipo": _PADRAO_T[0], "bytes": b"x"},
        {"tipo": _PADRAO_T[2], "bytes": b"y"}]
    st.session_state["ms_chat_hist"] = [
        {"role": "user", "content": "repete a 1 na cor azul"}]
    _sem_foto_t = _executar_comando(
        {"acao": "variacao_da_imagem", "imagem": 1,
         "instrucao": "na cor azul"}) or ""
    ok("sem a foto anexada, a variacao NAO entra na fila",
       "chat_refazer_imagem" not in st.session_state)
    ok("e o sistema PEDE a foto em vez de adivinhar a cor",
       "anexe" in _sem_foto_t.lower())

    # COM a foto: entra na fila, com a referencia, e dizendo o que fica igual.
    _FOTO_T = b"\x89PNG\r\n\x1a\n" + b"v" * 500
    st.session_state["ms_chat_hist"] = [
        {"role": "user", "content": "repete a 1 com esta",
         "img_bytes": [_FOTO_T]}]
    _com_foto_t = _executar_comando(
        {"acao": "variacao_da_imagem", "imagem": 1,
         "instrucao": "é a estampa xadrez"}) or ""
    _fila_t = st.session_state.get("chat_refazer_imagem") or []
    ok("com a foto, a variacao entra na fila da imagem pedida",
       len(_fila_t) == 1 and _fila_t[0]["num"] == 1)
    ok("e a FOTO vai junto como referencia",
       _fila_t[0].get("referencia") == [_FOTO_T])
    # O CONTEUDO DA INSTRUCAO, e nao "nao explodiu". Sem esta parte o
    # refazer refaz TUDO — outro cenario, outra luz, outro layout — e o
    # pedido era exatamente o contrario.
    _instr_t = _fila_t[0].get("instrucao", "")
    ok("e a instrucao MANDA manter cenario, textos e layout identicos",
       all(p in _instr_t.lower() for p in
           ("cenário", "textos", "layout", "idênticos")))
    ok("e a observacao do colaborador continua na instrucao",
       "xadrez" in _instr_t)

    print("\nfalhas:", falhas)
    # O CODIGO DE SAIDA. Sem ele, quem le `returncode` ve este modulo como
    # aprovado SEMPRE — e o `checar_mutacao` le exatamente isso. Era assim
    # que as entradas apontadas para ca ficavam verdes por acidente.
    import sys as _sys_saida
    _sys_saida.exit(1 if falhas else 0)
