"""Sobe o Studio: liga as threads do PROCESSO e só então passa a vez ao
`streamlit run`. É o que o Procfile chama, com os mesmos argumentos.

POR QUE EXISTE (Triagem, 30/12)
-------------------------------
O `app.py` é o script do Streamlit: ele só roda quando um navegador ABRE uma
sessão. A pré-leitura e a vigia da fila do estoque nasciam lá. Depois de um
deploy de madrugada, nenhuma das duas existia até o primeiro acesso: nada
aquecia, a leitura das 6h não acontecia (sem thread não há relógio), e o
primeiro acesso do dia pagava a carga fria inteira — 12,5 s medidos às 10:08
de 29/12. O log do deploy das 03:02 de 30/12 não tinha a linha «aqueceu».

Um GET no Studio depois do deploy NÃO resolveria: a página é um arquivo
estático, e pedi-la não abre sessão — é o mesmo motivo de o regenerador da TV
ter virado processo próprio (`app.py`, comentário do TV_WORKER).

O `app.py` continua chamando as mesmas funções: é reserva para quem roda
`streamlit run app.py` sem o Procfile, e as duas não abrem segunda thread.
"""
import os
import sys
import threading
import time

# (módulo, função) que nasce com o PROCESSO, antes da primeira sessão. O
# auto-teste da pré-leitura confere que as duas estão aqui e que o Procfile
# sobe por este arquivo.
NO_BOOT = (
    ("pre_leitura", "ligar"),
    ("estoque", "vigiar_fila"),
)


def ligar_threads(no_boot=None):
    """Liga cada thread do processo; a que falha não impede o Studio de subir.
    `SERVIDOR_BOOT` (só o auto-teste usa) troca a lista: o teste não pode
    adotar a fila de estoque de outro processo."""
    lista = no_boot
    if lista is None:
        env = os.environ.get("SERVIDOR_BOOT")
        lista = (tuple(tuple(x.split(".", 1)) for x in env.split(",") if x)
                 if env is not None else NO_BOOT)
    import importlib
    try:
        from streamlit import runtime as _rt
        no_ar = _rt.exists()
    except Exception:
        no_ar = False
    ligadas = []
    for mod, fn in lista:
        try:
            getattr(importlib.import_module(mod), fn)()
            ligadas.append(f"{mod}.{fn}")
        except Exception as e:
            print(f"servidor: {mod}.{fn} não ligou no boot "
                  f"({type(e).__name__}: {str(e)[:120]})", flush=True)
    print(f"servidor: no boot ({'runtime no ar' if no_ar else 'ANTES do runtime'}), "
          f"{', '.join(ligadas) or 'nada'}", flush=True)
    return ligadas


ESPERA_RUNTIME_S = 60


def _ligar_quando_no_ar():
    """Espera o Streamlit criar o runtime e só então liga as threads.

    POR QUE ESPERAR (30/12): ligadas ANTES do `cli.main()`, elas importam os
    módulos enquanto o Streamlit ainda não leu os `--server.*` do Procfile. Em
    produção o primeiro deploy assim logou «An update to the [server] config
    option section was detected» — a configuração tinha sido lida uma vez sem
    as flags (streamlit/config.py, `server_option_changed`). Com o runtime no
    ar, a configuração já é a final; e é segundos depois do boot, não na 1ª
    sessão. Sem runtime em ESPERA_RUNTIME_S, liga assim mesmo e o log diz."""
    try:
        from streamlit import runtime as _rt
        t0 = time.time()
        while not _rt.exists() and time.time() - t0 < ESPERA_RUNTIME_S:
            time.sleep(0.2)
    except Exception:
        pass
    ligar_threads()


def main(argv):
    threading.Thread(target=_ligar_quando_no_ar, daemon=True, name="boot").start()
    from streamlit.web import cli
    sys.argv = ["streamlit", "run", *argv]
    sys.exit(cli.main())


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        # O boot de ponta a ponta (servidor de verdade, sem sessão, «aqueceu»)
        # é medido no auto-teste do pre_leitura. Aqui: a lista NO_BOOT aponta
        # para funções que existem, e uma que quebra não derruba as outras.
        import importlib
        falhas = 0
        for _m, _f in NO_BOOT:
            _ok = callable(getattr(importlib.import_module(_m), _f, None))
            falhas += not _ok
            print(("ok    " if _ok else "FALHA ") + f"NO_BOOT {_m}.{_f} existe")
        _chamou = []
        import types as _ty
        sys.modules["_boot_quebra"] = _ty.SimpleNamespace(
            vai=lambda: 1 / 0, fica=lambda: _chamou.append(1))
        _lig = ligar_threads((("_boot_quebra", "vai"), ("_boot_quebra", "fica")))
        _ok = _lig == ["_boot_quebra.fica"] and _chamou == [1]
        falhas += not _ok
        print(("ok    " if _ok else "FALHA ") + "a que quebra no boot não impede a seguinte")
        print(f"\nfalhas: {falhas}")
        sys.exit(1 if falhas else 0)
    main(sys.argv[1:])
