# Guía paso a paso: de UVM en simulación a transactores en emulación

Esta guía asume que **no conoces UVM**. Cada palabra técnica o en inglés se explica la primera vez que aparece, y al final hay un glosario completo. Léela en orden: cada paso se apoya en el anterior.

> Qué es y qué no es este repositorio. Es una versión **pequeña pero real y ejecutable** del patrón que se usa para llevar un entorno de verificación UVM de un simulador a un emulador. Todo se ejecuta y se prueba aquí. **No** mide velocidad de un emulador real (ver el aviso al final del paso 7).

---

## Paso 0 · Instalar y correr (5 minutos)

En Ubuntu 24.04 (probado con Icarus 12.0, Verilator 5.020, Python 3.13, cocotb 2.1.0, pyuvm 5.0.0):

```bash
sudo apt update
sudo apt install -y iverilog verilator python3-pip make
pip install --break-system-packages -r requirements.txt   # o dentro de un venv
make check      # ¿están las herramientas?
make test       # lint + prueba de empaquetado + los 4 tests; todo debe decir PASS
```

Si `make test` termina sin error, ya tienes todo funcionando. Después puedes correr `make bugs` (los mismos tests con errores inyectados: deben **fallar**) y `make experiments` (todos los experimentos, ~1 minuto, reescribe `docs/EXPERIMENTOS.md`).

---

## Paso 1 · El problema que resuelve UVM

Imagina que fabricas una calculadora y quieres comprobar que suma bien. Podrías probar `2+2`, `3+5`... pero un chip real tiene millones de casos. Entonces haces dos cosas:

1. Construyes un **banco de pruebas** (en inglés *testbench*): un programa que rodea al chip, le manda operaciones **al azar** y revisa cada resultado.
2. Mides **qué casos tocó** (cobertura) para saber si probaste suficiente.

**UVM** (*Universal Verification Methodology*) es la forma estándar de organizar ese banco de pruebas. No es hardware: es **código de software** (clases en SystemVerilog) que se ejecuta *junto* al diseño dentro del simulador. Su idea central: cada pieza hace **una sola cosa**, para poder reutilizarla.

| Pieza UVM | Qué hace, en una frase | Archivo en este repo |
|---|---|---|
| **Transacción** (*transaction*, `sequence_item`) | Un objeto que dice "haz esta lectura/escritura" | `common/txn.py` |
| **Secuencia** (*sequence*) | El guion: genera transacciones (normalmente al azar) | `common/sequences.py` |
| **Sequencer** | Reparte las transacciones de la secuencia al driver | (viene en pyuvm) |
| **Driver** | Convierte una transacción en movimientos de **pines** | `sim/pin_agent.py` y `emu/xtor_agent.py` |
| **Monitor** | Mira los pines y reconstruye transacciones | `sim/pin_agent.py` y `emu/xtor_agent.py` |
| **Agente** (*agent*) | Empaqueta sequencer + driver + monitor de una interfaz | `common/env.py` |
| **Scoreboard** | El juez: compara lo que hizo el chip contra el modelo de referencia | `common/scoreboard.py` |
| **Cobertura** (*coverage*) | Cuenta qué casos se probaron | `common/coverage.py` |
| **Entorno** (*env*) | Contiene agente + scoreboard + cobertura | `common/env.py` |
| **Test** | Elige qué secuencia correr y cuándo termina | `common/tests.py` |

```
 test
  └─ env
      ├─ agent ──────────────  ← ÚNICA PARTE QUE CAMBIA entre simulación y emulación
      │   ├─ sequencer
      │   ├─ driver     (transacción → pines)
      │   └─ monitor    (pines → transacción) ──► scoreboard
      │                                      └──► cobertura
      ├─ scoreboard
      └─ cobertura
```

> **¿Por qué pyuvm y no UVM "de verdad"?** El UVM estándar está escrito en SystemVerilog y necesita un simulador comercial (Questa, VCS, Xcelium) que no se puede instalar aquí. **pyuvm** es una implementación de la misma metodología en Python, con las mismas clases y fases. Lo aprendido se traduce 1 a 1. Para ver cómo se escribe en SystemVerilog, abre `sv_reference/` (aviso: ese código **compila** contra UVM oficial pero **no se simuló**; ver su README).

---

## Paso 2 · El diseño que probamos (DUT)

**DUT** = *Device Under Test*, el diseño que se prueba. Es `rtl/mem_dev.sv`: una memoria pequeña (16 palabras de 32 bits) con una interfaz de **petición y respuesta**.

```
                 ┌──────────────────────────┐
  req_valid ───► │                          │ ──► resp_valid
  req_write ───► │         mem_dev          │ ──► resp_write
  req_addr  ───► │                          │ ──► resp_rdata
  req_wdata ───► │  (16 palabras x 32 bits) │ ──► resp_id
  req_id    ───► │                          │
  req_ready ◄─── │                          │
                 └──────────────────────────┘
```

Tres ideas que necesitas:

- **Handshake `valid/ready`** (apretón de manos). Quien manda levanta `valid` ("tengo algo"). Quien recibe levanta `ready` ("puedo recibirlo"). La petición **solo cuenta** en el ciclo de reloj donde **ambas** están en 1.
- **Backpressure** (contrapresión). El DUT baja `ready` al azar (25% de los ciclos) para obligar al banco de pruebas a **esperar**. Lo hace con un **LFSR**, un contador que produce una secuencia pseudoaleatoria fija.
- **Latencia de 2 ciclos.** Cada petición aceptada genera una respuesta exactamente 2 ciclos después. El `id` de la petición viaja hasta la respuesta, para emparejarlas.

### El bug que vamos a cazar

Una escritura se guarda en la memoria **un ciclo después** de aceptarse. Si en el ciclo siguiente llega una **lectura de la misma dirección**, vería el dato viejo. Para evitarlo el diseño hace **forwarding** (reenvío): le pasa el dato nuevo directamente a la lectura. Es la misma idea que el *store-to-load forwarding* de la unidad de carga/almacenamiento (LSU) de un procesador.

Con `INJECT_BUG=1` ese reenvío se apaga. El bug solo aparece con la secuencia exacta **"escribir X, y leer X en el ciclo siguiente"**. A esa situación le llamamos **hazard** (riesgo).

---

## Paso 3 · Una transacción, ciclo por ciclo, en simulación

Esto es un rastro **real**: los primeros eventos de `python3 scripts/run.py emu raw` (quedan guardados en `build/results/emu_raw_bug0_pk0_n200_s1_b16_p32_i0.json`). Cada línea es un evento que el monitor vio:

```
[req  t=  6 id=  0 WR addr= 0 data=0x2265b1f5]   ← se aceptó una escritura a la dirección 0
[req  t=  7 id=  1 RD addr= 0 data=-]            ← se aceptó una lectura a la dirección 0, justo el ciclo siguiente
[resp t=  8 id=  0 WR data=0x00000000]           ← respuesta a la escritura (6 + 2 ciclos)
[req  t=  9 id=  2 WR addr= 0 data=0x91b7584a]   ← otra escritura
[resp t=  9 id=  1 RD data=0x2265b1f5]           ← respuesta a la lectura (7 + 2): dato correcto
```

> Los espacios del formato real son un poco más anchos; aquí los acorté. El mismo tráfico en el sabor de simulación sale con otros números de ciclo (ver E2b: el desfase de arranque cambia en qué ciclo cae cada evento).

Cómo llega cada evento hasta ahí, en simulación:

1. La **secuencia** (`RandomSeq` o `DirectedRawSeq`) crea un objeto `MemTxn` y lo ofrece con `start_item` / `finish_item`.
2. El **driver** (`PinDriver`) lo recibe con `get_next_item()`. Espera `gap` ciclos de reloj, y luego **pone los pines**: `req_valid=1`, `req_addr=...`, etc.
3. Cada ciclo mira `req_ready`. Cuando vale 1, la petición fue aceptada; baja `req_valid` y llama `item_done()`.
4. El **monitor** (`PinMonitor`) revisa los pines **en cada borde de reloj**. Cuando ve `req_valid & req_ready`, publica un evento `req`; cuando ve `resp_valid`, publica un evento `resp`.
5. El **scoreboard** recibe los eventos. Al ver un `req` actualiza su **modelo de referencia** (una lista de 16 enteros): si es escritura, guarda el dato; si es lectura, anota qué dato **debería** devolver. Al ver la `resp` correspondiente (mismo `id`), compara. Si no coincide: `DATA MISMATCH`.
6. La **cobertura** también escucha y cuenta casos.

La clave: **el banco de pruebas toca los pines en cada ciclo**. En un simulador eso es normal.

### Mira el bug

Corre `python3 scripts/run.py emu raw --bug 1`. El mismo tráfico, pero con el reenvío apagado, produce este rastro (real):

```
[req  t=  6 id=  0 WR addr= 0 data=0x2265b1f5]
[req  t=  7 id=  1 RD addr= 0 data=-]            ← lectura en el ciclo siguiente: ¡el hazard!
[resp t=  8 id=  0 WR data=0x00000000]
[req  t=  9 id=  2 WR addr= 0 data=0x91b7584a]
[resp t=  9 id=  1 RD data=0x00000000]           ← debía ser 0x2265b1f5: el DUT devolvió el dato VIEJO
```

El scoreboard reporta `DATA MISMATCH id 1 ... expected 0x2265b1f5, DUT returned 0x00000000`.

---

## Paso 4 · Por qué un test aleatorio corto no lo ve (cobertura)

Corre estos dos tests contra el DUT con bug:

```bash
python3 scripts/run.py sim random --bug 1 --n 40     # → PASS  (¡el bug existe pero no se vio!)
python3 scripts/run.py sim random --bug 1 --n 200    # → FAIL
python3 scripts/run.py sim raw    --bug 1            # → FAIL, con 12 errores
```

Con 40 transacciones **el test pasa aunque el diseño esté roto**. No es que el checker falle: es que el test **nunca llegó** a "escribir X y leer X en el ciclo siguiente". La **cobertura** lo delata: en esa corrida el contador `hazard:raw_back_to_back` vale 0, y la cobertura total es 80%.

> **Moraleja:** "pasar" solo significa que *nada de lo que probé estaba mal*. La cobertura dice *qué* probé. Por eso se combinan tests aleatorios (amplitud) con tests **dirigidos** (que apuntan a un caso concreto, como `DirectedRawSeq`).

`docs/EXPERIMENTOS.md` (E3) mide esto con 10 semillas por tamaño: con 20 transacciones casi nunca se ve el bug; con 500, siempre.

---

## Paso 5 · Por qué esto no se puede llevar tal cual a un emulador

Un **emulador** es hardware dedicado donde el diseño corre **miles de veces más rápido** que en un simulador, porque el chip se implementa físicamente (en FPGAs o procesadores especializados) en lugar de simularse con software.

Pero el banco de pruebas UVM es software, y sigue siendo lento. El problema está en **cómo se hablan**:

- El `PinDriver` mueve pines **ciclo por ciclo**. El emulador tendría que detenerse y esperar al software **en cada ciclo**. Se pierde casi toda la ventaja.
- UVM usa clases, retardos (`#10`), eventos y memoria dinámica: **nada de eso se puede sintetizar** (convertir en hardware real).

**La solución estándar** es dividir el banco de pruebas en dos mundos:

| | Mundo hardware (dentro del emulador) | Mundo software (en el servidor) |
|---|---|---|
| Qué vive ahí | DUT, reloj, reset, **transactores** | Test, secuencias, scoreboard, cobertura, modelo de referencia |
| Cómo se hablan | Con **mensajes completos**, pocos y grandes, **no con pines** | |

En la industria a los dos lados se les llama **HDL** (hardware) y **HVL** (*Hardware Verification Language*, software). Un **transactor** es la pieza de hardware que traduce entre un mensaje ("escribe este dato aquí") y los pines.

---

## Paso 6 · El driver se convierte en un transactor

### 6.1 El mensaje (software → hardware)

El objeto `MemTxn` es una clase de software; el emulador no puede guardar clases. Así que se **aplana** a un número de 49 bits con un formato que ambos lados acuerdan:

```
   48..45   44..37   36     35..32   31..0
 ┌────────┬────────┬──────┬────────┬──────────┐
 │  gap   │   id   │write │  addr  │  wdata   │   ← mensaje de 49 bits
 └────────┴────────┴──────┴────────┴──────────┘
```

Fíjate en `gap` (ciclos de espera antes de presentar la petición). En simulación el driver **contaba** esos ciclos él mismo. Ahora ese deseo de tiempo **viaja dentro del mensaje**, y es el hardware quien lo cumple. Así el software nunca cuenta ciclos.

Se define en **dos lugares** que deben coincidir: `MemTxn.pack_msg()` en `common/txn.py` y el desempaquetado en `rtl/xtor/req_driver_xtor.sv`. Si uno cambia y el otro no, todo se decodifica como basura. Por eso existe `make unit` (`scripts/unit_packing.py`): lo comprueba en un segundo, sin simulador.

### 6.2 El transactor de driver (`rtl/xtor/req_driver_xtor.sv`)

Es una **máquina de estados** (FSM) pequeña con una FIFO adelante:

```
 mensajes ──► [ FIFO de 64 ] ──► FSM ──► pines de petición del DUT
                                 │
              IDLE ──(hay mensaje)──► GAP (cuenta 'gap' ciclos) ──► DRIVE (valid=1 hasta que ready=1)
                ▲                                                       │
                └───────────────────────(no hay más)────────────────────┘
```

- **FIFO** (*First In, First Out*): una cola. Permite que el software deje muchos mensajes de golpe y el hardware los consuma a su ritmo.
- Cuando la petición actual es aceptada (`ready=1`), la FSM carga **en ese mismo ciclo** el siguiente mensaje. Así, con `gap=0`, las peticiones salen **pegadas, ciclo tras ciclo**, igual que el driver de simulación (y así se sigue alcanzando el hazard).
- Todo es **sintetizable**: registros que cambian con el reloj, sin `#` ni clases.

### 6.3 Qué cambia en el código del driver

```python
# SIMULACIÓN (sim/pin_agent.py): una transacción → pines, ciclo por ciclo
for _ in range(t.gap):
    await RisingEdge(dut.clk)
dut.req_addr.value = t.addr;  dut.req_valid.value = 1 ...
while True:
    await RisingEdge(dut.clk)
    if bit(dut.req_ready) == 1: break
dut.req_valid.value = 0
```

```python
# EMULACIÓN (emu/xtor_agent.py): una transacción → un mensaje, varios mensajes → UN cruce
self.batch.append(item.pack_msg())
self.seq_item_port.item_done()
if len(self.batch) >= self.batch_size:
    await self.flush()          # send_batch(): un solo cruce software→hardware
```

El driver de emulación **no mira ni un pin**. Solo empaqueta y junta mensajes en **lotes** (*batches*).

---

## Paso 7 · El monitor se convierte en un tracker

Un **tracker** (rastreador) es un monitor hecho de hardware (`rtl/xtor/tracker_xtor.sv`). Solo **escucha** y escribe registros. Lo que hace:

1. Tiene un **contador de ciclos** que corre solo: es la **marca de tiempo** (*timestamp*).
2. En **cada ciclo donde pasa algo** (una petición aceptada y/o una respuesta), arma **un registro de 120 bits**: marca de tiempo + campos de la petición + campos de la respuesta.
3. Lo mete en una **FIFO de 256 registros**.
4. Tiene una **bandera de desbordamiento** (*overflow*): si la FIFO se llena y se pierde un registro, se enciende y **no se apaga**.

El software, de vez en cuando, **vacía** esa FIFO en **un solo cruce** (`Bridge.drain()`): lee cuántos registros hay esperando, y los trae todos de golpe. Cada registro se desempaqueta (`unpack_record`) en los mismos objetos `MemEvent` que el monitor de simulación producía. **Y de ahí en adelante el scoreboard y la cobertura son exactamente los mismos.**

> **¿Por qué un registro por ciclo y no una FIFO para peticiones y otra para respuestas?** La primera versión de este repositorio usaba dos FIFOs. Al revisarlo se vio un problema: al vaciar una después de la otra, una respuesta podía llegar al software *antes* que su petición, y el scoreboard marcaba un error falso. Un solo flujo ordenado por tiempo evita el problema de raíz. Es el tipo de bug de integración que sí aparece en la vida real.

### El puente (`emu/bridge.py`)

Es el **único** archivo del lado software que toca señales. En un emulador real ese papel lo cumple una herramienta del fabricante (cada fabricante tiene su propia API). Aquí lo hace cocotb sobre el mismo simulador Icarus.

Cuenta lo que importa para el rendimiento:

- `sends`: cuántos lotes mandó el software.
- `drains`: cuántas veces vació la FIFO del tracker.
- **crossings** (cruces) = sends + drains. Cada cruce es caro en un emulador real; **esperar mientras el hardware corre no cuenta**, porque el emulador corre solo.

> **Aviso honesto.** Este repositorio **no mide la velocidad** de un emulador. El "emulador" es el mismo Icarus y el puente espera relojes por dentro. Lo que sí muestra es la **estructura** y el **número de cruces**: para el mismo estímulo de 200 transacciones, la simulación se sincroniza 596 veces (una por ciclo) y la emulación 23. En un emulador real, ese número es el que determina el tiempo.

---

## Paso 7b · Un transactor también puede tener bugs, y el scoreboard no los ve solo

Hasta aquí el scoreboard juzga lo que el **monitor observó**. Eso tiene un hueco: si el **transactor** del driver manda algo distinto de lo que la secuencia pidió, el scoreboard valida esa realidad alterada y todo "pasa".

Se demuestra con `INJECT_PACK_BUG=1`, un error puesto a propósito en el desempaquetado de mensajes (dos campos intercambiados, un bug muy típico cuando hardware y software no se ponen de acuerdo en el formato):

| Caso | Chequeo de intención | Resultado |
|---|---|---|
| Transactor sano | sí | PASS |
| **Transactor roto** | **no** | **PASS** (¡el bug pasa desapercibido! solo baja la cobertura a 98.2%) |
| Transactor roto | sí | FAIL desde las primeras transacciones |

La defensa se llama aquí **chequeo de intención**: el driver publica cada transacción que va a mandar (`driver.ap`), y el scoreboard exige que cada petición que el monitor observa coincida con la siguiente intención. Si no coincide, dice exactamente qué se pidió y qué apareció en la interfaz:

```
DRIVER/TRANSACTOR MISMATCH: the sequence asked for [RD id=1 addr=14 gap=3]
but the interface shows [req  t=    9 id=  2 RD addr=14 data=-]
```

Pruébalo tú:

```bash
UVM_NO_INTENT=1 python3 scripts/run.py emu random --pack-bug 1     # sin el chequeo → PASS (!)
python3 scripts/run.py emu random --pack-bug 1                      # con el chequeo → FAIL
```

> **Esto me pasó al construir este repositorio.** Probé el error de empaquetado antes de tener el chequeo y el test pasaba. Lo que lo delató fue la cobertura. De ahí salió este paso. Es la mejor razón para tener **dos** defensas: el scoreboard (¿el DUT respondió bien a lo que vio?) y el chequeo de intención (¿lo que vio es lo que se quiso mandar?).

---

## Paso 8 · Lo que NO cambió (y es lo importante)

Estos archivos son **idénticos** en los dos sabores:

- `common/txn.py` (la transacción)
- `common/sequences.py` (qué se genera)
- `common/scoreboard.py` (cómo se juzga, incluido el chequeo de intención)
- `common/coverage.py` (qué se mide)
- `common/tests.py` (qué corre y cuándo termina)

Por eso `make test` corre **los mismos tests** con `SimEnv` y con `EmuEnv`. Y por eso el mismo bug se detecta igual en los dos. Un entorno UVM bien hecho, **en capas** (separando lo que toca pines de lo que no), se lleva a emulación con poco esfuerzo. Uno desordenado, que mezcla pines con lógica de prueba, es doloroso.

---

## Paso 9 · Lo que se pierde, y los problemas nuevos

1. **Visibilidad.** En simulación puedes ver cualquier señal en una forma de onda. En emulación solo ves lo que un tracker registró. Por eso los trackers y las trazas son tan importantes.
2. **Tamaño de lote** (`--batch`). Mandar de uno en uno cuesta muchos cruces; agrupar reduce los cruces casi proporcionalmente (E4).
3. **Frecuencia de lectura** (`--poll`). Si el software vacía la FIFO muy despacio, se **desborda** y se pierden registros. El scoreboard entonces reporta "errores" de datos que en realidad **no son bugs del diseño** (E6). Por eso la bandera de desbordamiento se reporta **primero**: sin ella, perderías horas depurando un bug que no existe.
4. **Bugs en la infraestructura.** Un transactor mal empaquetado, o una FIFO que se desborda, produce síntomas que parecen bugs del diseño pero no lo son (Paso 7b y E6). Hay que poder distinguir "el DUT está mal" de "el monitoreo está mal".
5. **Cambio de fase de arranque.** El mismo test toca un número ligeramente distinto de casos según cuántos ciclos pasen entre el reset y el primer tráfico (E2b). No se debe confiar en un número exacto; se confía en la cobertura.

---

## Paso 10 · Ejercicios (hazlos, no solo los leas)

Cada uno tiene un resultado que puedes comprobar.

1. **Sube la cobertura a un hueco.** En `common/coverage.py` agrega un bin para "dos escrituras seguidas a la misma dirección". Corre `make sim` y mira si se llena.
2. **Rompe el empaquetado a propósito y mira quién se entera.** Corre `make unit` (pasa: solo prueba la parte Python), luego `python3 scripts/run.py emu random --pack-bug 1` (falla gracias al chequeo de intención). Ahora **apaga** el chequeo con `UVM_NO_INTENT=1` y compara. ¿Cómo harías que el unit test también cubriera el lado Verilog? (Pista: un test de cocotb que mande un mensaje conocido al transactor y mire los pines del DUT.)
3. **Provoca el desbordamiento.** `python3 scripts/run.py emu random --n 500 --poll 600`. Luego prueba `--poll 100`. ¿Dónde está el límite?
4. **Cambia la probabilidad de `ready`.** En `rtl/mem_dev.sv`, cambia `lfsr[1:0] != 2'b00` por `lfsr[2:0] != 3'b000` (87.5%). Corre `make experiments` y mira cómo cambia E3: ¿es más difícil o más fácil tocar el hazard?
5. **Agrega un segundo bug.** Por ejemplo, que `resp_id` salga con el bit 0 invertido cuando `addr == 15`. ¿Lo encuentra el test aleatorio de 40? ¿Y el dirigido? ¿Qué test dirigido escribirías?
6. **Piensa (sin código) qué se rompería con latencia variable.** Si la respuesta pudiera tardar 2 o 3 ciclos, ¿qué partes del entorno asumen que son siempre 2? Mira cómo el scoreboard empareja petición y respuesta (por `id`) y cómo el modelo de referencia actualiza la memoria (en el orden de las peticiones). ¿Qué pasaría si además las respuestas pudieran salir **desordenadas**? Escribe tu hipótesis antes de tocar el código.

---

## Glosario (palabras en inglés y términos técnicos)

| Término | Significado |
|---|---|
| **Testbench** | Banco de pruebas: el programa que rodea al diseño y lo prueba. |
| **DUT** | *Device Under Test*: el diseño que se prueba. |
| **UVM** | *Universal Verification Methodology*: forma estándar de organizar un testbench. |
| **Sequence / secuencia** | Guion que genera transacciones. |
| **Transaction / transacción** | Un objeto con campos que describe una operación ("leer addr 5"). |
| **Sequencer** | Reparte transacciones de la secuencia al driver. |
| **Driver** | Convierte transacciones en movimiento de pines. |
| **Monitor** | Observa pines y reconstruye transacciones. |
| **Agent / agente** | Paquete de sequencer + driver + monitor para una interfaz. |
| **Scoreboard** | El juez: compara resultados contra el modelo de referencia. |
| **Golden / reference model** | El modelo que "sabe" la respuesta correcta (aquí, una lista de 16 enteros; en proyectos reales puede ser un simulador como Spike). |
| **Coverage / cobertura** | Medida de qué casos se probaron. |
| **Covergroup** | La forma de escribir cobertura en SystemVerilog. |
| **Constrained random** | Aleatorio con reglas (por ejemplo "70% de las veces gap=0"). |
| **Intent / intención** | Lo que la secuencia pidió enviar. Se compara contra lo que realmente apareció en la interfaz. |
| **Directed test** | Test que apunta a un caso concreto, sin azar. |
| **Seed / semilla** | Número que fija la secuencia aleatoria: misma semilla = mismo test. |
| **Phase / fase** | Etapas de UVM: `build` (crear), `connect` (conectar), `run` (correr), `check`, `report`. |
| **Objection** | Mecanismo de UVM para decir "aún no termines la prueba". |
| **Analysis port** | Salida del monitor que reparte eventos a varios suscriptores. |
| **Handshake** | "Apretón de manos" `valid`/`ready`. |
| **Backpressure** | El receptor baja `ready` para que el emisor espere. |
| **Hazard** | Situación peligrosa; aquí, leer X en el ciclo siguiente a escribir X. |
| **Forwarding** | Pasar un dato recién escrito directo a la lectura, sin esperar a la memoria. |
| **LFSR** | Contador que genera una secuencia pseudoaleatoria con pocos componentes. |
| **FIFO** | Cola: lo primero que entra es lo primero que sale. |
| **FSM** | *Finite State Machine*: máquina de estados. |
| **RTL** | *Register Transfer Level*: descripción de hardware con registros y lógica entre ellos. |
| **Sintetizable** | Que se puede convertir en hardware real (o en un emulador). |
| **Lint** | Revisión automática del código por estilo y errores comunes. |
| **Simulador** | Programa que ejecuta el diseño ciclo por ciclo. |
| **Emulador** | Hardware dedicado donde el diseño corre mucho más rápido. |
| **HDL / HVL** | Lado hardware / lado software del testbench en emulación. |
| **Transactor** | Pieza de hardware que traduce entre mensajes y pines. |
| **Tracker** | Monitor de hardware que registra transacciones con marca de tiempo. |
| **BFM** | *Bus Functional Model*: modelo que sabe "hablar" un protocolo; un transactor es un BFM sintetizable. |
| **Timestamp** | Marca de tiempo: número de ciclo en que ocurrió algo. |
| **Batch / lote** | Varios mensajes enviados juntos. |
| **Crossing / cruce** | Una vez que el software cruza al hardware (enviar o leer). |
| **Poll / sondeo** | Visitar el hardware cada cierto tiempo. |
| **Drain / vaciar** | Leer todos los registros que esperan en una FIFO. |
| **Overflow** | Desbordamiento: la FIFO se llenó y se perdió información. |
| **Regression / regresión** | Correr todos los tests cada vez que algo cambia. |
| **cocotb** | Librería que permite escribir testbenches en Python sobre un simulador. |
| **pyuvm** | Implementación de UVM en Python (sobre cocotb). |
| **Icarus Verilog** | Simulador de código abierto usado aquí. |
| **Verilator** | Herramienta de código abierto; aquí solo se usa como *lint*. |
