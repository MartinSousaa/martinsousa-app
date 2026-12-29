"""Configuração por coluna do Trello — prioridade, tempo estimado e espera.

Por que este módulo existe
--------------------------
Prioridade e tempo estimado viviam escritos no código. Cada coluna nova ou
renomeada no Trello exigia uma alteração de código para voltar a aparecer no
painel — e, até isso acontecer, o trabalho dela sumia em silêncio.

Aqui a configuração vive numa aba da planilha e é editável pelo gestor. O código
continua com os valores de origem como reserva: se a planilha não responder, o
painel usa o que já usava, em vez de zerar tudo.

Três números por coluna:
  prioridade  — ordem na fila (maior primeiro)
  tempo_min   — quanto se espera que a execução leve, em minutos
  espera_h    — horas de espera de TERCEIRO antes de a demanda ser executável
                (ex.: 36h de retorno da plataforma). Espera não é trabalho: o
                cartão fica fora da fila até o prazo estar vencendo.
"""

import streamlit as st

import planilha as _plan
# Nome vindo do ambiente: producao usa o padrao, homologacao usa a copia.
PLANILHA_NOME = _plan.nome()
ABA_NOME = "colunas_config"
COLUNAS = ["coluna", "prioridade", "tempo_min", "espera_h", "fora_da_media_de"]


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
        aba = planilha.add_worksheet(title=ABA_NOME, rows=200, cols=len(COLUNAS))
        aba.append_row(COLUNAS, value_input_option="RAW")
        return aba


@__import__("pre_leitura").copia(600)
def carregar() -> dict:
    """{nome_da_coluna: {"prioridade": int, "tempo_min": int, "espera_h": int|None}}.

    Devolve vazio em qualquer falha — quem chama cai nos valores de origem.
    """
    try:
        import time as _t_crono
        _t0_crono = _t_crono.perf_counter()
        registros = _aba().get_all_records()
        _crono("Planilha: colunas", _t_crono.perf_counter() - _t0_crono,
               f"{len(registros)} linhas")
    except Exception:
        return {}

    saida = {}
    for linha in registros:
        nome = str(linha.get("coluna", "")).strip()
        if not nome:
            continue
        cfg = {}
        for campo, chave in (("prioridade", "prioridade"),
                             ("tempo_min", "tempo_min"),
                             ("espera_h", "espera_h")):
            valor = linha.get(campo)
            if valor in (None, ""):
                continue
            try:
                num = int(float(valor))
            except (TypeError, ValueError):
                continue
            if num > 0 or chave == "prioridade":
                cfg[chave] = num
        # FORA DA MÉDIA DE (dono, 17/12): TEXTO, e não número — são nomes de
        # pessoas separados por vírgula. Passava pelo laço acima, que só
        # aceita `int`, e sumia sem erro: campo que some em silêncio é a pior
        # forma de sumir. Vazio na planilha é "ninguém", e por isso ele entra
        # mesmo vazio: assim o gestor consegue APAGAR a regra de uma coluna,
        # e não só escrevê-la.
        _fm = linha.get("fora_da_media_de")
        if _fm is not None and str(_fm).strip() != "":
            cfg["fora_da_media_de"] = str(_fm).strip()
        elif "fora_da_media_de" in linha:
            cfg["fora_da_media_de"] = ""
        if cfg:
            saida[nome] = cfg
    return saida


def salvar(nome_coluna, prioridade, tempo_min, espera_h=None,
           fora_da_media_de=None):
    """Grava (ou atualiza) a configuração de uma coluna.

    `fora_da_media_de=None` NÃO apaga o que está gravado: quem chama sem o
    campo (telas antigas) continua salvando prioridade e tempo sem zerar a
    regra da média. Para apagar, manda "" de propósito.
    """
    aba = _aba()
    if fora_da_media_de is None:
        fora_da_media_de = (carregar().get(str(nome_coluna), {})
                            .get("fora_da_media_de", ""))
    linha = [str(nome_coluna), int(prioridade), int(tempo_min),
             int(espera_h) if espera_h else "", str(fora_da_media_de or "")]
    try:
        celula = aba.find(str(nome_coluna), in_column=1)
    except Exception:
        celula = None
    if celula:
        aba.update(f"A{celula.row}:D{celula.row}", [linha], value_input_option="RAW")
    else:
        aba.append_row(linha, value_input_option="RAW")
    carregar.clear()


ABA_OCULTAS = "colunas_ocultas"


@st.cache_resource
def _aba_ocultas():
    import sheets as _sh
    planilha = _sh.planilha()
    try:
        return planilha.worksheet(ABA_OCULTAS)
    except Exception:
        aba = planilha.add_worksheet(title=ABA_OCULTAS, rows=100, cols=1)
        aba.append_row(["coluna"], value_input_option="RAW")
        return aba


@__import__("pre_leitura").copia(600)
def ocultas() -> set:
    """Colunas que o gestor mandou sumir da tela de configuração.

    `remover` só apaga uma linha da planilha. A coluna que veio renomeada no
    Trello mas continua escrita no código — em COLUNAS_CONFIG — voltava na
    leitura seguinte, e o botão de remover não tinha efeito nenhum: ela não
    estava na planilha para ser apagada. Sem um lugar que diga "essa não me
    interessa mais", a única saída seria alterar o código.

    Vazio em qualquer falha: esconder coluna por engano é pior que mostrar uma
    coluna a mais.
    """
    try:
        registros = _aba_ocultas().get_all_records()
    except Exception:
        return set()
    return {str(r.get("coluna", "")).strip()
            for r in registros if str(r.get("coluna", "")).strip()}


def ocultar(nome_coluna):
    """Some com a coluna da tela. Devolve (ok, mensagem)."""
    nome = str(nome_coluna).strip()
    if not nome:
        return False, "Coluna sem nome."
    try:
        if nome not in ocultas():
            _aba_ocultas().append_row([nome], value_input_option="RAW")
            ocultas.clear()
        return True, ""
    except Exception as e:
        return False, str(e)[:200]


def revelar(nome_coluna):
    """Traz a coluna de volta. Devolve (ok, mensagem).

    Existe porque esconder é uma decisão e toda decisão erra: a coluna some da
    tela junto com a configuração dela, e sem o caminho de volta o conserto
    seria editar a planilha na mão.
    """
    try:
        aba = _aba_ocultas()
        try:
            celula = aba.find(str(nome_coluna).strip(), in_column=1)
        except Exception:
            celula = None
        if celula:
            aba.delete_rows(celula.row)
            ocultas.clear()
        return True, ""
    except Exception as e:
        return False, str(e)[:200]


def remover(nome_coluna):
    """Apaga a linha de uma coluna que não existe mais no Trello.

    Coluna renomeada no Trello deixa a configuração antiga órfã na planilha, e a
    tela de configuração mostra a união do que está no board com o que está aqui
    — então a órfã ficava para sempre, indistinguível de uma coluna real e sem
    nenhuma medição. Sem isto, a única saída era editar a planilha na mão.
    """
    aba = _aba()
    try:
        celula = aba.find(str(nome_coluna), in_column=1)
    except Exception:
        celula = None
    if celula:
        aba.delete_rows(celula.row)
    carregar.clear()


if __name__ == "__main__":
    import sys
    _falhas = 0

    def _ok(nome, cond):
        global _falhas
        _falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    # A CÓPIA RENOVADA (29/12, `pre_leitura`): `ocultas` lê a planilha UMA
    # vez, e o `.clear()` de `ocultar` faz a próxima ler de novo. Só a aba é
    # trocada.
    _lidas = []

    class _AbaOcultas:
        linhas = [{"coluna": "Porta 2 Relógio + Jóias"}]

        def get_all_records(self):
            _lidas.append(1)
            return [dict(l) for l in self.linhas]
    _real = _aba_ocultas
    _aba_ocultas = lambda: _AbaOcultas()          # noqa: E731 — duplo do I/O
    try:
        ocultas.clear()
        ocultas(); ocultas()
        _ok("ocultas: duas leituras, UMA ida à planilha", len(_lidas) == 1)
        _ok("ocultas: o nome real com símbolo volta inteiro",
            ocultas() == {"Porta 2 Relógio + Jóias"})
        _AbaOcultas.linhas = []
        ocultas.clear()
        _ok("ocultas: depois do .clear(), a gravação aparece", ocultas() == set())
    finally:
        _aba_ocultas = _real
        ocultas.clear()
    print(f"\nfalhas: {_falhas}")
    sys.exit(1 if _falhas else 0)
