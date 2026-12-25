"""
fechar_expediente.py — Põe FIM DE EXPEDIENTE no que ficou aberto, e só isso.

Roda sozinho, de tempos em tempos, fora do Studio. É a única parte deste projeto
que ESCREVE no Trello — todas as outras nove chamadas são GET — e por isso ela
mora num arquivo só dela, com as travas na entrada e não espalhadas.

O que resolve
-------------
A pessoa vai embora e o cartão fica com EM ANDAMENTO. O relógio não para: ele
volta a andar às 9h do dia seguinte e ela aparece trabalhando sem ter tocado no
cartão. Aconteceu: saída batida às 17h45, cartão ainda contando às 20h30.

Quem decide é fim_expediente.decidir(): às 18h30 de Brasília, todo cartão EM
ANDAMENTO; em fim de semana e feriado, a qualquer hora (dono, 23/10). Aqui só
se busca o board e se aplica o que ela mandou. A RHiD não entra mais: com ela,
membro desconhecido ou RHiD fora do ar deixavam o cartão correndo a noite.

As quatro travas
----------------
1. Só em produção. O ambiente de teste aponta para o board REAL: sem esta trava,
   um teste mexeria no Trello de verdade. `AMBIENTE=homologacao` aborta.
2. Só a etiqueta FIM DE EXPEDIENTE, e só em cartão que já está EM ANDAMENTO.
   Não move cartão, não muda campo, não escreve em mais nada.
3. Idempotente. Cartão que já tem a etiqueta é pulado — rodar de novo não
   duplica nem reescreve.
4. `--simular` mostra o que faria sem tocar em nada. É o modo da primeira vez.

Uso
---
    python3 fechar_expediente.py --simular    # mostra, não aplica
    python3 fechar_expediente.py              # aplica
"""

import os
import sys
from datetime import datetime

import fim_expediente as _fe

TIMEOUT = (10, 30)
SECRETS = ".streamlit/secrets.toml"


def _preparar_secrets():
    """Escreve o secrets.toml a partir do ambiente. Devolve True se deu.

    Quem faz isso na aplicação web é o Procfile — e o Procfile NÃO roda numa
    tarefa agendada. Sem este passo o script sobe sem credencial nenhuma e
    morre no primeiro acesso ao Trello, com um erro que não diz o que faltou.

    Antes isto saía cedo com um `if os.path.exists(SECRETS)`, e foi assim que a
    tarefa parou: um secrets.toml de rascunho, com o bloco [trello] pela metade,
    entrou no repositório por engano. No container ele já existia, então o
    arquivo de verdade nunca era escrito, `st.secrets["trello"]["api_key"]`
    estourava, TRELLO_KEY ficava vazio e o Trello era acusado de não ter uma
    etiqueta que tem.

    Arquivo existente não é mais garantia de arquivo certo: com a variável de
    ambiente em mãos, ela manda — é a mesma coisa que o Procfile faz na web,
    reescrevendo sem perguntar. Sem a variável, o que estiver em disco fica,
    que é o caso do desenvolvimento local.

    A ordem importa: PLANILHA_ID vai ANTES do bloco de segredos porque, em TOML,
    chave solta escrita depois de um cabeçalho [secao] pertence àquela seção.
    """
    bloco = os.environ.get("STREAMLIT_SECRETS", "")
    if not bloco.strip():
        if os.path.exists(SECRETS):
            _log("STREAMLIT_SECRETS não está definida; usando o secrets.toml "
                 "que já está em disco.")
            return True
        _log("ABORTADO: a variável STREAMLIT_SECRETS não está definida neste "
             "serviço, e não há secrets.toml em disco. Copie a variável do "
             "serviço de produção.")
        return False
    os.makedirs(os.path.dirname(SECRETS), exist_ok=True)
    pid = (os.environ.get("PLANILHA_ID") or "").strip()
    with open(SECRETS, "w", encoding="utf-8") as fh:
        if pid:
            fh.write('PLANILHA_ID = "%s"\n' % pid)
        fh.write(bloco)
    _log(f"secrets.toml montado a partir do ambiente"
         + (" (com PLANILHA_ID)" if pid else ""))
    if "[trello]" not in bloco:
        _log("ATENÇÃO: o STREAMLIT_SECRETS deste serviço não tem o bloco "
             "[trello]. Sem ele não há como ler nem escrever no board.")
    return True


def _log(msg):
    # Log em hora de Brasilia, e nao a do container: quem le o log procura o
    # horario que a equipe viveu.
    try:
        import placar_core as _pc_log
        _ag = datetime.now(_pc_log.FUSO)
    except Exception:
        _ag = datetime.now()
    print(f"[{_ag:%d/%m %H:%M:%S}] {msg}", flush=True)


def _abortar_se_nao_for_producao():
    """O ambiente de teste aponta para o board real. Escrever dali é acidente."""
    import planilha as _plan
    if _plan.eh_homologacao():
        _log(f"ABORTADO: ambiente '{_plan.ambiente()}'. Esta tarefa só roda em "
             f"produção — o board do Trello é o mesmo nos dois ambientes.")
        return True
    return False


def _cartoes_em_andamento():
    """[{'id','nome','membros','labels'}] dos cartões em execução agora."""
    import placar_core as _pc
    listas, cards, membros_map, *_ = _pc._buscar_board()
    if not cards:
        return []
    fora = []
    for c in cards:
        nomes = {(lb.get("name") or "").upper().strip()
                 for lb in (c.get("labels") or [])}
        if not (nomes & _pc.LABELS_TRABALHO):
            continue
        fora.append({
            "id": c["id"],
            "nome": c.get("name", ""),
            "membros": [membros_map.get(m) for m in (c.get("idMembers") or [])
                        if membros_map.get(m)],
            "labels": nomes,
        })
    return fora


def _id_da_etiqueta():
    """(id_da_etiqueta, motivo_da_falha). O motivo é "" quando achou.

    Antes isto devolvia só None, e o log dizia sempre a mesma frase: "o board
    não tem a etiqueta FIM DE EXPEDIENTE, crie-a no Trello". So que
    `mapa_labels` engole toda falha e devolve mapa vazio — sem credencial, com
    o Trello fora do ar, com timeout. Nos três casos a mensagem mandava criar
    no Trello uma etiqueta que já está lá.

    Um diagnóstico errado custa mais que nenhum: ele manda consertar o que não
    está quebrado. As três causas agora se separam.
    """
    import placar_core as _pc
    if not _pc.TRELLO_KEY:
        return None, ("sem credencial do Trello neste serviço — o bloco "
                      "[trello] não chegou pelo STREAMLIT_SECRETS. Nada foi "
                      "consultado, então não dá para dizer nada do board.")

    mapa = _pc.mapa_labels(forcar=True)
    alvos = {_pc.LABEL_FIM_EXPEDIENTE, "FIM DO EXPEDIENTE"}
    for lid, nome in mapa.items():
        if (nome or "").upper().strip() in alvos:
            return lid, ""

    if not mapa:
        return None, ("o Trello não respondeu a lista de etiquetas do board "
                      "(fora do ar, timeout ou token sem acesso). Sem resposta "
                      "não dá para saber se a etiqueta existe — e ela "
                      "provavelmente existe.")

    nomes = sorted(n for n in mapa.values() if n)
    return None, (f"o board respondeu com {len(mapa)} etiqueta(s) e nenhuma se "
                  f"chama '{_pc.LABEL_FIM_EXPEDIENTE}'. As que existem: "
                  + ", ".join(nomes[:15])
                  + (" …" if len(nomes) > 15 else ""))


def _aplicar(card_id, label_id):
    """A única escrita deste projeto no Trello. Devolve (ok, detalhe)."""
    import requests
    import placar_core as _pc
    try:
        r = requests.post(
            f"https://api.trello.com/1/cards/{card_id}/idLabels",
            params={"key": _pc.TRELLO_KEY, "token": _pc.TRELLO_TOKEN,
                    "value": label_id},
            timeout=TIMEOUT)
        return r.ok, (f"HTTP {r.status_code}" if not r.ok else "")
    except Exception as e:
        return False, str(e)[:140]


def na_janela_de_antes(agora):
    """Seg a sex, 9h00–20h59 de Brasília: a janela do cron até 17/12. Pura.
    Pelo dia da SEMANA, não pelo dia útil: feriado em dia de semana rodava
    (e fecha tudo, regra de 23/10)."""
    return agora.weekday() < 5 and 9 <= agora.hour <= 20


def main(simular=False, agora=None):
    """`agora` existe para a conferência poder fixar a hora.

    Sem ela, o caso "ainda dentro do expediente" só passava se a máquina que
    roda o teste estivesse, ela própria, dentro do expediente — e o container
    onde isto é escrito trabalha em UTC.
    """
    if not _preparar_secrets():
        return 1
    if _abortar_se_nao_for_producao():
        return 1

    import placar_core as _pc
    _pc.recarregar_membros()
    # A hora TEM que ser a de Brasilia. O container roda em UTC, e datetime.now()
    # devolvia 19h30 quando aqui eram 16h30 — tres horas adiantado. Como a regra
    # compara essa hora com o fim do expediente ("18:00"), que e local, a
    # etiqueta caia no meio da tarde: a equipe via cartao fechado entre 16h30 e
    # 17h. Toda a decisao depende desta linha.
    agora = agora or datetime.now(_pc.FUSO)
    hoje = agora.date()

    # OS ANÚNCIOS PROGRAMADOS (dono, 17/12): desativa e reativa o que a tela
    # «Anúncios» programou e venceu. Rodam ANTES da trava abaixo: é por eles
    # que o cron passou a rodar 24 h, todos os dias.
    try:
        import pausar_anuncios as _pan
        _pan.rodar_agendado(agora, _log, simular=simular)
    except Exception as e:
        _log(f"Anúncios programados: não rodaram ({type(e).__name__}: {str(e)[:120]}).")

    # POUCO ESTOQUE (dono, 21/12): os grupos de anúncios com o físico
    # dividido — vendas, cancelamentos, remanejamento e o «acabou». Roda a
    # qualquer hora (venda não espera o expediente), depois das pausas.
    try:
        import pouco_estoque as _pe
        _pe.rodar(agora, _log, simular=simular)
    except Exception as e:
        _log(f"Pouco estoque: não rodou ({type(e).__name__}: {str(e)[:120]}).")

    # O ÍNDICE DOS ANÚNCIOS (dono, 17/12): a releitura completa das seis
    # contas, uma vez por dia às 3h — fora do expediente, por isso antes da
    # trava abaixo. A tela faz a rápida sozinha a cada abertura.
    try:
        import indice_anuncios as _ixa
        _ixa.rodar_agendado(agora, _log, simular=simular)
    except Exception as e:
        _log(f"Índice de anúncios: não rodou ({type(e).__name__}: {str(e)[:120]}).")

    # O RETRATO DIÁRIO (Triagem, 25/12): o arquivo dos agentes de análise,
    # gravado de madrugada (4h–6h59) no repositório privado do retrato. Sem o
    # token no Railway, ele só registra «retrato sem token» e segue.
    try:
        import retrato_diario as _rd
        _rd.rodar(agora, _log, simular=simular)
    except Exception as e:
        _log(f"Retrato diário: não rodou ({type(e).__name__}: {str(e)[:120]}).")

    # A JANELA DE ANTES (17/12): até hoje era o CRON («*/15 12-23 * * 1-5»
    # UTC) quem impedia o resto desta rotina de rodar de madrugada e no fim
    # de semana. Com o cron 24 h, a trava passa a ser esta linha — e o resto
    # (avisos, promoções, fechamento) roda exatamente onde rodava.
    if not na_janela_de_antes(agora):
        _log(f"{agora:%d/%m %H:%M}: fora da janela seg–sex 9h–20h59 — só os anúncios programados.")
        return 0

    # OS AVISOS DO INSTANTE (dono, 23/10): duas demandas e ociosidade, no
    # Trello. Rodam aqui porque esta é a rotina que já roda o dia inteiro, com
    # as travas de produção acima — e antes do corte das 18h30, que sai cedo.
    # Falha dos avisos nunca impede o fim de expediente.
    try:
        import alertas_trello as _al
        _al.main(simular=simular, agora=agora, log=_log)
    except Exception as e:
        _log(f"Alertas: não rodaram ({type(e).__name__}: {str(e)[:120]}).")

    # AS PROMOÇÕES DO ML (dono, 28/10): uma rodada por dia, depois das 8h —
    # sinaliza quem saiu de promoção, recria o desconto da lista e entra nos
    # convites dentro do % máximo. Nasce em simulação; só o dono liga.
    try:
        import promocoes_auto as _pa
        _pa.main(simular=simular, agora=agora, log=_log)
    except Exception as e:
        _log(f"Promoções: não rodaram ({type(e).__name__}: {str(e)[:120]}).")

    # Fim de semana e feriado NAO saem mais cedo (dono, 23/10): cartao que
    # escapou na sexta corria o sabado e o domingo inteiros, e a rotina dizia
    # "nada a fazer". Em dia sem expediente, todo cartao aberto fecha.
    dia_util = _pc.eh_dia_util(hoje)
    if not _fe.passou_do_corte(agora, dia_util):
        _log(f"Nada a fazer: são {agora:%H:%M}; o corte é às {_fe.corte_txt()}.")
        return 0

    label_id, _erro_lb = _id_da_etiqueta()
    if not label_id:
        _log(f"ABORTADO: {_erro_lb}")
        return 1

    cartoes = _cartoes_em_andamento()
    alvos = _fe.decidir(agora, cartoes, dia_util)

    # Etiqueta ja posta: rodar de novo nao reescreve.
    ja = {c["id"] for c in cartoes
          if c["labels"] & {_pc.LABEL_FIM_EXPEDIENTE, "FIM DO EXPEDIENTE"}}
    alvos = [a for a in alvos if a["id"] not in ja]

    _log(f"{len(cartoes)} cartão(ões) em execução · {len(alvos)} a fechar"
         + (" (SIMULAÇÃO)" if simular else ""))
    if not alvos:
        return 0

    erros = 0
    for a in alvos:
        if simular:
            _log(f"  [simulado] {a['nome'][:60]} · {a['quem']} · {a['motivo']}")
            continue
        ok, detalhe = _aplicar(a["id"], label_id)
        if ok:
            _log(f"  fechado: {a['nome'][:60]} · {a['quem']} · {a['motivo']}")
        else:
            erros += 1
            _log(f"  FALHOU: {a['nome'][:60]} · {detalhe}")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(simular="--simular" in sys.argv))
