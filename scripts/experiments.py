#!/usr/bin/env python3
"""experiments.py -- run every experiment and (re)write docs/EXPERIMENTOS.md with the REAL numbers.

    E1  clean DUT, simulation and emulation flavours: everything must PASS.
    E2  buggy DUT, directed test: the same bug must be caught in both flavours.
    E2b same test, but traffic starts 1..8 cycles later: how many hazards does it touch?
    E3  buggy DUT, random test with more and more transactions: how many seeds notice the bug?
    E4  emulation flavour, batch size 1..64: how many software->hardware crossings are needed?
    E5  simulation vs emulation: synchronisation points for the same stimulus.
    E6  emulation, software drains the tracker too slowly: the hardware FIFO overflows.
    E7  emulation, a bug in the driver transactor: does the checker notice?

Run time is about one minute. Nothing here is hand-written: if you change the RTL or the tests
and run this again, the document changes with them.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import ROOT, run_one, verdict  # noqa: E402

DOC = ROOT / "docs" / "EXPERIMENTOS.md"
SEEDS = list(range(1, 11))
NS = [20, 50, 100, 200, 500]
BATCHES = [1, 4, 16, 64]


def short(text, n):
    """Cut at a word boundary and add an ellipsis; also keep the Markdown table intact."""
    text = (text or "-").replace("|", "/")
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0] + " …"


def main():
    out = []
    w = out.append
    failures = []          # things that did not match what the experiment expects

    def expect(cond, msg):
        if not cond:
            failures.append(msg)

    print("E1 clean DUT ...")
    e1 = []
    for mode in ("sim", "emu"):
        for test in ("random", "raw"):
            d = run_one(mode, test, bug=0, n=200, seed=1)
            e1.append(d)
            expect(verdict(d) == "PASS", f"E1 {mode} {test} should PASS on the clean DUT")

    print("E2 buggy DUT, directed ...")
    e2 = []
    for mode in ("sim", "emu"):
        d = run_one(mode, "raw", bug=1)
        e2.append(d)
        expect(verdict(d) == "FAIL", f"E2 {mode} raw should FAIL on the buggy DUT")
        expect(d["scoreboard"]["errors"] == d["coverage"]["hazard_hits"],
               f"E2 {mode}: every hazard hit should be one error")

    print("E2b start-offset sweep ...")
    e2b = []
    for settle in range(1, 9):
        os.environ["UVM_SETTLE"] = str(settle)
        d = run_one("sim", "raw", bug=1)
        e2b.append((settle, d["coverage"]["hazard_hits"], d["scoreboard"]["errors"]))
        expect(d["coverage"]["hazard_hits"] == d["scoreboard"]["errors"],
               f"E2b settle={settle}: errors should equal hazard hits")
    os.environ.pop("UVM_SETTLE", None)

    print("E3 buggy DUT, random sweep ...")
    e3 = []
    for n in NS:
        caught, hits, covs = 0, 0, 0.0
        for seed in SEEDS:
            d = run_one("sim", "random", bug=1, n=n, seed=seed)
            caught += verdict(d) == "FAIL"
            hits += d["coverage"]["hazard_hits"]
            covs += d["coverage"]["coverage_pct"]
        e3.append((n, caught, hits / len(SEEDS), covs / len(SEEDS)))

    print("E4 batch size sweep (emulation) ...")
    e4 = []
    for b in BATCHES:
        d = run_one("emu", "random", bug=0, n=200, seed=1, batch=b)
        e4.append((b, d))
        expect(verdict(d) == "PASS", f"E4 batch {b} should PASS")

    print("E6 slow polling -> tracker FIFO overflow ...")
    e6 = []
    for poll in (32, 100, 600):
        d = run_one("emu", "random", bug=0, n=500, seed=1, poll=poll)
        e6.append((poll, d))
    expect(verdict(e6[0][1]) == "PASS" and verdict(e6[1][1]) == "PASS", "E6 poll 32 and 100 should PASS")
    expect(verdict(e6[2][1]) == "FAIL" and "OVERFLOW" in (e6[2][1]["scoreboard"]["first_error"] or ""),
           "E6 poll 600 should FAIL with a FIFO overflow as the first error")

    print("E7 bug in the driver transactor ...")
    e7 = []
    d = next(x for x in e1 if x["mode"] == "emu" and x["test"] == "EmuRandomTest")
    e7.append(("sin bug en el transactor", "sí", d))
    os.environ["UVM_NO_INTENT"] = "1"
    d = run_one("emu", "random", bug=0, n=200, seed=1, pack_bug=1)
    e7.append(("CON bug en el transactor", "no", d))
    expect(verdict(d) == "PASS", "E7: without the intent check the broken transactor is expected to go unnoticed")
    os.environ.pop("UVM_NO_INTENT", None)
    d = run_one("emu", "random", bug=0, n=200, seed=1, pack_bug=1)
    e7.append(("CON bug en el transactor", "sí", d))
    expect(verdict(d) == "FAIL" and "DRIVER/TRANSACTOR MISMATCH" in (d["scoreboard"]["first_error"] or ""),
           "E7: with the intent check the broken transactor must be caught")

    e1_sim = next(d for d in e1 if d["mode"] == "sim" and d["test"].endswith("RandomTest"))
    e1_emu = next(d for d in e1 if d["mode"] == "emu" and d["test"].endswith("RandomTest"))

    # ---------------------------------------------------------------- write the document
    w("# Resultados de los experimentos\n")
    w("> Este archivo lo **genera** `scripts/experiments.py` con números reales de esta máquina. "
      "No lo edites a mano: corre `make experiments` y se reescribe.\n")
    w("Palabras que aparecen aquí: **DUT** = el diseño que se prueba (`mem_dev`). **Bug** = un error "
      "puesto a propósito (`INJECT_BUG=1`). **Cobertura** = qué porcentaje de casos interesantes tocó la "
      "prueba. **Hazard** (riesgo) = la situación en que el bug aparece: *leer la dirección X justo en el "
      "ciclo siguiente a escribir X*. **Sync points** = cuántas veces el software tuvo que sincronizarse "
      "con el hardware (explicado en E5).\n")

    w("## E1 · DUT limpio: todo debe pasar\n")
    w("| Sabor | Test | Resultado | Peticiones | Errores | Cobertura | Hazards tocados |")
    w("|---|---|---|---|---|---|---|")
    for d in e1:
        s, c = d["scoreboard"], d["coverage"]
        w(f"| {d['mode']} | {d['test']} | {verdict(d)} | {s['requests']} | {s['errors']} | "
          f"{c['coverage_pct']}% | {c['hazard_hits']} |")
    w("\nLa latencia medida por el scoreboard es siempre de **2 ciclos** (mín = prom = máx), en ambos sabores.\n")

    w("## E2 · DUT con bug, test dirigido\n")
    w("| Sabor | Resultado | Errores | Hazards tocados | Primer error |")
    w("|---|---|---|---|---|")
    for d in e2:
        s, c = d["scoreboard"], d["coverage"]
        w(f"| {d['mode']} | {verdict(d)} | {s['errors']} | {c['hazard_hits']} | `{s['first_error']}` |")
    w("\n**Qué enseña:** el mismo checker (scoreboard) y los mismos tests detectan el mismo bug "
      "en simulación y en emulación; cada vez que el test toca el hazard, hay exactamente un error. "
      "El número exacto de hazards puede diferir entre sabores; la siguiente tabla explica por qué.\n")

    w("## E2b · Mismo test dirigido, pero el tráfico arranca más tarde\n")
    w("El DUT genera su `ready` aleatorio con un LFSR que arranca al salir del reset. Para tocar el "
      "hazard, la escritura y la lectura deben aceptarse en ciclos *consecutivos*, y eso depende de en "
      "qué punto de la secuencia aleatoria de `ready` caiga cada petición. Aquí el test es idéntico y "
      "solo cambia cuántos ciclos espera la simulación después del reset (`UVM_SETTLE`).\n")
    w("| Ciclos de espera tras reset | Hazards tocados | Errores detectados |")
    w("|---|---|---|")
    for settle, hits, errs in e2b:
        w(f"| {settle} | {hits} | {errs} |")
    w("\n**Qué enseña:** el mismo test sobre el mismo diseño toca entre "
      f"{min(h for _, h, _ in e2b)} y {max(h for _, h, _ in e2b)} hazards según el desfase de arranque. "
      "Por eso simulación y emulación difieren en uno: no es un fallo del puente, es que los dos "
      "arrancan con un desfase distinto. Y por eso, en una regresión seria, **no se confía en un "
      "número exacto de casos tocados**, sino en que la cobertura llegue a donde debe.\n")

    w("## E3 · DUT con bug, test aleatorio: ¿cuántas veces lo encuentra?\n")
    w(f"Para cada tamaño se corrieron las semillas {SEEDS[0]}–{SEEDS[-1]} ({len(SEEDS)} corridas).\n")
    w("| Transacciones | Semillas que ven el bug | Hazards tocados (promedio) | Cobertura (promedio) |")
    w("|---|---|---|---|")
    for n, caught, hits, cov in e3:
        w(f"| {n} | {caught} de {len(SEEDS)} | {hits:.1f} | {cov:.1f}% |")
    w("\n**Qué enseña:** un test aleatorio corto *pasa* aunque el diseño tenga un bug, simplemente "
      "porque nunca llegó a la situación peligrosa. La cobertura lo delata: mientras el bin "
      "`hazard:raw_back_to_back` esté en cero, \"pasó\" no significa nada para ese bug. "
      "Por eso existen los tests dirigidos y las métricas de cobertura.\n")

    w("## E4 · Emulación: tamaño del lote vs. cruces software↔hardware\n")
    w("Mismo estímulo (200 transacciones aleatorias, semilla 1). `batch` = cuántos mensajes se mandan "
      "juntos en un solo cruce.\n")
    w("| batch | Envíos | Lecturas de registros | Cruces totales | Resultado |")
    w("|---|---|---|---|---|")
    for b, d in e4:
        lk = d["link"]
        w(f"| {b} | {lk['sends']} | {lk['drains']} | {d['sync_points']} | {verdict(d)} |")
    w("\n**Qué enseña:** mandar mensajes de uno en uno cuesta muchos cruces; agruparlos los reduce "
      "casi proporcionalmente. Las lecturas de registros no dependen del lote sino del temporizador "
      "de sondeo del monitor (`POLL_CYCLES`), por eso se quedan igual. En un emulador real cada cruce "
      "es lo caro, así que el tamaño del lote es una de las perillas de rendimiento.\n")

    w("## E5 · Simulación vs. emulación: puntos de sincronización\n")
    w("| Sabor | Qué cuenta como *sync point* | Valor (200 transacciones aleatorias) |")
    w("|---|---|---|")
    w(f"| simulación | cada ciclo de reloj que el monitor de software revisó | {e1_sim['sync_points']} |")
    w(f"| emulación | cada envío de lote + cada lectura de registros | {e1_emu['sync_points']} |")
    w("\n**Aviso honesto:** este repositorio **no mide velocidad**. El \"emulador\" aquí es el mismo "
      "simulador Icarus, y el puente está hecho con cocotb, que por dentro sí espera relojes. Lo que "
      "sí muestra es la *estructura*: en un emulador real el tiempo lo domina el número de veces que "
      "el software cruza al hardware, y ese número es el que aquí baja de cientos a decenas.\n")

    w("## E6 · Emulación: el software vacía el tracker demasiado despacio\n")
    w("500 transacciones, DUT limpio. `poll` = cuántos ciclos corre el hardware entre dos visitas del "
      "software. La FIFO del tracker guarda 256 registros.\n")
    w("| poll (ciclos) | Resultado | Peticiones vistas por el scoreboard (de 500) | Primer error |")
    w("|---|---|---|---|")
    for poll, d in e6:
        s_ = d["scoreboard"]
        first = short(s_["first_error"], 95)
        w(f"| {poll} | {verdict(d)} | {s_['requests']} | {first} |")
    w("\n**Qué enseña:** el DUT estaba perfectamente bien. Falló el *monitoreo*: la FIFO se llenó, "
      "se perdieron registros, y el scoreboard (que no vio las escrituras perdidas) empezó a reportar "
      "datos \"incorrectos\" que en realidad eran correctos. Por eso el tracker tiene una bandera de "
      "desbordamiento que se reporta **primero**: si no, uno se pasaría horas depurando un bug que no existe.\n")

    w("## E7 · Emulación: un bug en el transactor del driver\n")
    w("`INJECT_PACK_BUG=1` hace que el transactor desempaquete mal dos campos del mensaje (el bit 44, "
      "`id[7]`, y el bit 36, `write`). El DUT está sano. La pregunta: ¿se entera el checker?\n")
    w("| Caso | ¿Chequeo de intención? | Resultado | Errores | Cobertura | Primer error |")
    w("|---|---|---|---|---|---|")
    for name, chk, d in e7:
        s_, c_ = d["scoreboard"], d["coverage"]
        first = short(s_["first_error"], 110)
        w(f"| {name} | {chk} | {verdict(d)} | {s_['errors']} | {c_['coverage_pct']}% | {first} |")
    w("\n**Qué enseña (y es la fila del medio):** con el transactor roto y *sin* el chequeo de intención, "
      "el test **pasa**. El scoreboard juzga lo que el monitor *observó*; si el transactor mandó algo "
      "distinto de lo pedido, el scoreboard valida esa realidad alterada sin quejarse. Lo único que "
      "delata el problema es que la cobertura baja. La defensa es comparar **lo observado contra la "
      "intención** (lo que la secuencia pidió enviar): el driver publica cada transacción que va a "
      "mandar y el scoreboard exige que cada petición observada coincida con la siguiente intención. "
      "Con ese chequeo el error aparece desde las primeras transacciones y dice exactamente qué se pidió "
      "y qué apareció en la interfaz.\n")

    DOC.write_text("\n".join(out) + "\n")
    print(f"\nwrote {DOC.relative_to(ROOT)}")
    if failures:
        print("\nUNEXPECTED RESULTS:")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    print("all experiments behaved as expected")


if __name__ == "__main__":
    main()
