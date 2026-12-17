"""O duplo da planilha para os auto-testes: um lugar só, e fiel ao container.

POR QUE ELE EXISTE
------------------
Em 15/12 o auto-teste do `lpv_mensal` passava no container de desenvolvimento
e REPROVAVA no que tem as chaves de verdade: ele ia à planilha real, e
`custo_real.carregar` engole a falha e devolve `{}` (`custo_real.py:240-242`).
Sem chaves o teste media "nenhuma divergência gravada"; com elas, as
divergências reais mudavam o número. Mesmo commit, dois vereditos.

A varredura de 17/12 achou ONZE auto-testes no mesmo caso, e por trás deles
só SEIS leitores — `colunas_config`, `abonos`, `favorecidos`,
`ociosidade_ajuste`, `meta_gastos` e `log_imagem`, cada um alcançado por
exatamente dois módulos. Não são onze defeitos: é um, onze vezes (Forma 6).

POR QUE NO GARGALO, E NÃO EM CADA LEITOR
----------------------------------------
São 46 módulos com abridor de aba (`_aba`, `_aba_ocultas`, `_aba_ponto`...).
Trocar um a um pediria uma lista escrita, e lista escrita é o defeito de
sempre: alguém escreve o 47º, esquece de somar, e a conferência segue verde
medindo 46. Mas todos passam por `sheets.cliente`/`sheets.planilha` — os nove
blocos de credencial viraram um só justamente para que exista UM lugar.

Então o duplo fecha o gargalo, e os 46 falham sozinhos.

POR QUE FALHAR, E NÃO DEVOLVER VAZIO
------------------------------------
Falhar é EXATAMENTE o que acontece num container sem chaves:
`sheets.cliente` lê `st.secrets["gcp_service_account"]` e estoura. Cada
leitor então aplica o fallback que ELE documenta, pelo código dele.

E isso importa, porque os fallbacks NÃO SÃO todos vazios:
`favorecidos.carregar` devolve o **SEED** quando a aba falha
(`favorecidos.py:420`), não `{}`. Um duplo que devolvesse `{}` para todo
mundo seria mais pobre que a realidade — foi assim que a primeira versão do
`checar_tela` acusou o inocente. Aqui ninguém reescreve o fallback de
ninguém: um nome, uma resposta.

O QUE ISTO NÃO FAZ, dito em voz alta
------------------------------------
Ele prende o auto-teste ao caminho "a planilha não respondeu", que é o que
esses testes já exercitavam neste container. Ele NÃO dá a eles cobertura do
caminho "a aba tem linhas" — para isso o teste põe o duplo DELE depois desta
chamada, com o dado na forma que a aba devolve (é o que o `lpv_mensal` faz
com `custo_real.carregar`). O que esta função resolve é só, e inteiramente,
o veredito deixar de depender do ambiente.
"""


class SemPlanilha(RuntimeError):
    """A planilha não responde — o mesmo que um container sem as chaves."""


def instalar():
    """Fecha o acesso à planilha neste processo. Devolve como desfazer.

    Chamada no ALTO do bloco de conferência. Duplo que o próprio teste
    instale depois (um `_aba` que devolve linhas, por exemplo) vence este —
    é a ordem natural, e é assim que um teste cobre o caminho com dado.
    """
    import sheets as _sh

    antes = {nome: getattr(_sh, nome) for nome in ("cliente", "planilha")}

    def _fecha(*a, **k):
        raise SemPlanilha(
            "auto-teste não fala com a planilha de verdade (duplo_planilha)")

    for nome in antes:
        setattr(_sh, nome, _fecha)

    def desfazer():
        for nome, orig in antes.items():
            setattr(_sh, nome, orig)

    return desfazer


if __name__ == "__main__":
    falhas = 0

    def ok(nome, cond):
        global falhas
        falhas += not cond
        print(("ok    " if cond else "FALHA ") + nome)

    import sheets as _sh_t

    def _estourou(f):
        """Chamou e levou SemPlanilha? (outra exceção não conta)"""
        try:
            f()
        except SemPlanilha:
            return True
        except Exception:
            return False
        return False

    _antes = (_sh_t.cliente, _sh_t.planilha)
    import meta_gastos as _mg_t
    _mg_antes = _mg_t.carregar
    _desfazer = instalar()
    try:
        ok("`sheets.cliente` fecha", _estourou(_sh_t.cliente))
        ok("`sheets.planilha` fecha", _estourou(_sh_t.planilha))

        # PELA CADEIA, e não só na porta: um leitor de verdade, com o
        # fallback DELE. `favorecidos.carregar` é o caso que prova que o
        # duplo não pode ser "vazio para todos" — na falha ele devolve o
        # SEED, e o SEED não é vazio.
        import favorecidos as _fv_t
        _fv_t.carregar.clear()
        _cad = _fv_t.carregar()
        ok("pela cadeia: `favorecidos.carregar` devolve o SEED, não vazio",
           isinstance(_cad, dict) and len(_cad) > 0)
        ok("e o SEED é o do código, inteiro",
           len(_cad) == len({(_fv_t.chave(f), tp) for f, _fin, tp, _o
                             in _fv_t.SEED if _fv_t.chave(f)}))

        # E um que devolve vazio mesmo, para mostrar que cada um aplica o seu.
        _mg_t.carregar.clear()
        ok("pela cadeia: `meta_gastos.carregar` devolve {}",
           _mg_t.carregar() == {})

        # O duplo do PRÓPRIO teste vence este: é assim que se cobre o
        # caminho com dado na aba.
        _mg_t.carregar = lambda: {"2026-09": {"meta": 1.0}}
        ok("duplo do próprio teste vence o nosso",
           _mg_t.carregar() == {"2026-09": {"meta": 1.0}})
    finally:
        _desfazer()
        _mg_t.carregar = _mg_antes

    ok("desfazer devolve as funções originais",
       (_sh_t.cliente, _sh_t.planilha) == _antes)

    print(f"\nfalhas: {falhas}")
    raise SystemExit(1 if falhas else 0)
