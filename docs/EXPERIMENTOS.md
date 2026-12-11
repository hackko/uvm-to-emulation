# Resultados de los experimentos

> Este archivo lo **genera** `scripts/experiments.py` con números reales de esta máquina. No lo edites a mano: corre `make experiments` y se reescribe.

Palabras que aparecen aquí: **DUT** = el diseño que se prueba (`mem_dev`). **Bug** = un error puesto a propósito (`INJECT_BUG=1`). **Cobertura** = qué porcentaje de casos interesantes tocó la prueba. **Hazard** (riesgo) = la situación en que el bug aparece: *leer la dirección X justo en el ciclo siguiente a escribir X*. **Sync points** = cuántas veces el software tuvo que sincronizarse con el hardware (explicado en E5).

## E1 · DUT limpio: todo debe pasar

| Sabor | Test | Resultado | Peticiones | Errores | Cobertura | Hazards tocados |
|---|---|---|---|---|---|---|
| sim | SimRandomTest | PASS | 200 | 0 | 100.0% | 1 |
| sim | SimDirectedRawTest | PASS | 96 | 0 | 100.0% | 12 |
| emu | EmuRandomTest | PASS | 200 | 0 | 100.0% | 1 |
| emu | EmuDirectedRawTest | PASS | 96 | 0 | 100.0% | 13 |

La latencia medida por el scoreboard es siempre de **2 ciclos** (mín = prom = máx), en ambos sabores.

## E2 · DUT con bug, test dirigido

| Sabor | Resultado | Errores | Hazards tocados | Primer error |
|---|---|---|---|---|
| sim | FAIL | 12 | 12 | `DATA MISMATCH id 7: [req  t=   19 id=  7 RD addr= 1 data=-] expected 0xcd613e30, DUT returned 0x00000000` |
| emu | FAIL | 13 | 13 | `DATA MISMATCH id 1: [req  t=    7 id=  1 RD addr= 0 data=-] expected 0x2265b1f5, DUT returned 0x00000000` |

**Qué enseña:** el mismo checker (scoreboard) y los mismos tests detectan el mismo bug en simulación y en emulación; cada vez que el test toca el hazard, hay exactamente un error. El número exacto de hazards puede diferir entre sabores; la siguiente tabla explica por qué.

## E2b · Mismo test dirigido, pero el tráfico arranca más tarde

El DUT genera su `ready` aleatorio con un LFSR que arranca al salir del reset. Para tocar el hazard, la escritura y la lectura deben aceptarse en ciclos *consecutivos*, y eso depende de en qué punto de la secuencia aleatoria de `ready` caiga cada petición. Aquí el test es idéntico y solo cambia cuántos ciclos espera la simulación después del reset (`UVM_SETTLE`).

| Ciclos de espera tras reset | Hazards tocados | Errores detectados |
|---|---|---|
| 1 | 13 | 13 |
| 2 | 12 | 12 |
| 3 | 13 | 13 |
| 4 | 13 | 13 |
| 5 | 13 | 13 |
| 6 | 12 | 12 |
| 7 | 12 | 12 |
| 8 | 14 | 14 |

**Qué enseña:** el mismo test sobre el mismo diseño toca entre 12 y 14 hazards según el desfase de arranque. Por eso simulación y emulación difieren en uno: no es un fallo del puente, es que los dos arrancan con un desfase distinto. Y por eso, en una regresión seria, **no se confía en un número exacto de casos tocados**, sino en que la cobertura llegue a donde debe.

## E3 · DUT con bug, test aleatorio: ¿cuántas veces lo encuentra?

Para cada tamaño se corrieron las semillas 1–10 (10 corridas).

| Transacciones | Semillas que ven el bug | Hazards tocados (promedio) | Cobertura (promedio) |
|---|---|---|---|
| 20 | 1 de 10 | 0.1 | 58.9% |
| 50 | 5 de 10 | 0.7 | 85.8% |
| 100 | 6 de 10 | 0.9 | 96.7% |
| 200 | 8 de 10 | 1.5 | 99.6% |
| 500 | 10 de 10 | 4.0 | 100.0% |

**Qué enseña:** un test aleatorio corto *pasa* aunque el diseño tenga un bug, simplemente porque nunca llegó a la situación peligrosa. La cobertura lo delata: mientras el bin `hazard:raw_back_to_back` esté en cero, "pasó" no significa nada para ese bug. Por eso existen los tests dirigidos y las métricas de cobertura.

## E4 · Emulación: tamaño del lote vs. cruces software↔hardware

Mismo estímulo (200 transacciones aleatorias, semilla 1). `batch` = cuántos mensajes se mandan juntos en un solo cruce.

| batch | Envíos | Lecturas de registros | Cruces totales | Resultado |
|---|---|---|---|---|
| 1 | 200 | 10 | 210 | PASS |
| 4 | 50 | 10 | 60 | PASS |
| 16 | 13 | 10 | 23 | PASS |
| 64 | 4 | 10 | 14 | PASS |

**Qué enseña:** mandar mensajes de uno en uno cuesta muchos cruces; agruparlos los reduce casi proporcionalmente. Las lecturas de registros no dependen del lote sino del temporizador de sondeo del monitor (`POLL_CYCLES`), por eso se quedan igual. En un emulador real cada cruce es lo caro, así que el tamaño del lote es una de las perillas de rendimiento.

## E5 · Simulación vs. emulación: puntos de sincronización

| Sabor | Qué cuenta como *sync point* | Valor (200 transacciones aleatorias) |
|---|---|---|
| simulación | cada ciclo de reloj que el monitor de software revisó | 596 |
| emulación | cada envío de lote + cada lectura de registros | 23 |

**Aviso honesto:** este repositorio **no mide velocidad**. El "emulador" aquí es el mismo simulador Icarus, y el puente está hecho con cocotb, que por dentro sí espera relojes. Lo que sí muestra es la *estructura*: en un emulador real el tiempo lo domina el número de veces que el software cruza al hardware, y ese número es el que aquí baja de cientos a decenas.

## E6 · Emulación: el software vacía el tracker demasiado despacio

500 transacciones, DUT limpio. `poll` = cuántos ciclos corre el hardware entre dos visitas del software. La FIFO del tracker guarda 256 registros.

| poll (ciclos) | Resultado | Peticiones vistas por el scoreboard (de 500) | Primer error |
|---|---|---|---|
| 32 | PASS | 500 | - |
| 100 | PASS | 500 | - |
| 600 | FAIL | 344 | HARDWARE TRACKER FIFO OVERFLOW: records were lost because software drained too slowly; every … |

**Qué enseña:** el DUT estaba perfectamente bien. Falló el *monitoreo*: la FIFO se llenó, se perdieron registros, y el scoreboard (que no vio las escrituras perdidas) empezó a reportar datos "incorrectos" que en realidad eran correctos. Por eso el tracker tiene una bandera de desbordamiento que se reporta **primero**: si no, uno se pasaría horas depurando un bug que no existe.

## E7 · Emulación: un bug en el transactor del driver

`INJECT_PACK_BUG=1` hace que el transactor desempaquete mal dos campos del mensaje (el bit 44, `id[7]`, y el bit 36, `write`). El DUT está sano. La pregunta: ¿se entera el checker?

| Caso | ¿Chequeo de intención? | Resultado | Errores | Cobertura | Primer error |
|---|---|---|---|---|---|
| sin bug en el transactor | sí | PASS | 0 | 100.0% | - |
| CON bug en el transactor | no | PASS | 0 | 98.2% | - |
| CON bug en el transactor | sí | FAIL | 199 | 98.2% | DRIVER/TRANSACTOR MISMATCH: the sequence asked for [RD id=1 addr=14 gap=3] but the interface shows [req  t=   … |

**Qué enseña (y es la fila del medio):** con el transactor roto y *sin* el chequeo de intención, el test **pasa**. El scoreboard juzga lo que el monitor *observó*; si el transactor mandó algo distinto de lo pedido, el scoreboard valida esa realidad alterada sin quejarse. Lo único que delata el problema es que la cobertura baja. La defensa es comparar **lo observado contra la intención** (lo que la secuencia pidió enviar): el driver publica cada transacción que va a mandar y el scoreboard exige que cada petición observada coincida con la siguiente intención. Con ese chequeo el error aparece desde las primeras transacciones y dice exactamente qué se pidió y qué apareció en la interfaz.

