# Qué cambia al llevar un entorno UVM a emulación

Este documento es la **receta**: qué se toca, qué no, y en qué orden. Cada punto señala dónde está hecho en este repositorio, para que lo veas funcionando.

---

## 1. Mapa: de cada pieza de simulación a su pieza de emulación

| Pieza | Simulación (`sim/`) | Emulación (`emu/` + `rtl/xtor/`) | ¿Cambia? |
|---|---|---|---|
| Transacción | `MemTxn` (objeto con campos) | `MemTxn` + `pack_msg()` a 49 bits | **añade empaquetado** |
| Secuencia | `RandomSeq`, `DirectedRawSeq` | igual | no |
| Sequencer | igual | igual | no |
| **Driver** | `PinDriver`: mueve pines ciclo a ciclo | `XtorDriver` (software) + `req_driver_xtor.sv` (hardware): manda mensajes en lotes | **sí** |
| **Monitor** | `PinMonitor`: mira pines en cada ciclo | `XtorMonitor` (software) + `tracker_xtor.sv` (hardware): registros con marca de tiempo | **sí** |
| Reloj y reset | los genera el testbench (`SimEnv.setup`) | los genera el hardware (`emu_top.sv`) | **se mueven** |
| Scoreboard | `MemScoreboard` | igual | no |
| Cobertura | `MemCoverage` | igual | no |
| Test | `RandomTest`, `DirectedRawTest` | igual | no |
| Quién toca señales | driver y monitor (por todos lados) | **solo** `emu/bridge.py` | se concentra en un punto |

**Cuánto cambia, medido** (líneas de código, contadas con `wc -l`; incluyen comentarios y líneas en blanco):

| Parte | Líneas | ¿Compartida? |
|---|---|---|
| `common/` (transacción, secuencias, scoreboard, cobertura, entorno, tests) | 454 | **Sí: idéntica en los dos sabores** |
| Sabor simulación: `sim/pin_agent.py` | 108 | solo simulación |
| Sabor emulación, software: `emu/xtor_agent.py` + `emu/bridge.py` | 192 | solo emulación |
| Sabor emulación, hardware: `rtl/xtor/*.sv` + `rtl/emu_top.sv` | 246 | solo emulación |
| DUT y FIFO: `rtl/mem_dev.sv` + `rtl/sync_fifo.sv` | 144 | compartido (no cambia) |

Lo que **hay que escribir** para pasar a emulación es el sabor de emulación (438 líneas entre software y hardware, con muchos comentarios didácticos). Lo que **se reutiliza sin tocar** es `common/` (454 líneas) y el DUT.

---

## 2. La receta, en orden

### Paso A · Separa lo que toca pines de lo que no

Antes de pensar en emulación, revisa tu entorno: ¿cuánto código hay que *mueve o lee pines*? Debe estar **solo** en driver, monitor, la interfaz y el generador de reloj/reset. Todo lo demás (secuencias, scoreboard, cobertura, modelo de referencia) no debería saber que existen pines.

**Señal de alarma:** una secuencia que espera un borde de reloj, un scoreboard que lee una señal del DUT, un test que hace `@(posedge clk)`. Eso no se puede mover a software de emulación sin reescribirlo.

*En el repo:* por eso `common/` no importa nada de `sim/` ni `emu/`.

### Paso B · Define el formato de los mensajes y de los registros (una sola vez)

El emulador solo transporta **bits**. Decide el layout:

- **Mensaje** software → hardware: qué campos de la transacción necesita el transactor (`gap`, `id`, `write`, `addr`, `wdata`).
- **Registro** hardware → software: qué campos debe capturar el tracker (marca de tiempo, campos de petición y de respuesta).

Reglas que ahorran dolor:

- Anchos **fijos** y documentados bit por bit (ver la cabecera de `rtl/xtor/tracker_xtor.sv` y `common/txn.py`).
- **Una prueba que no necesite simulador** que verifique el layout (`scripts/unit_packing.py`). Falla rápido y con un mensaje claro cuando un lado cambia y el otro no.
- Mete **marcas de tiempo e ids** en los registros: sin ellos no puedes emparejar peticiones con respuestas ni medir latencia.
- Lleva la **intención de tiempo dentro del mensaje** (`gap`), para que el software nunca cuente ciclos.

### Paso C · Convierte el driver en transactor

Un driver de simulación típicamente usa tareas con retardos, eventos y esperas. Un transactor es **una máquina de estados con registros**:

1. Una **FIFO** de entrada para absorber lotes de mensajes.
2. Una **FSM** que toma un mensaje, espera su `gap`, presenta la petición y la mantiene hasta que `ready=1`.
3. Cuando una petición se acepta, **carga el siguiente mensaje en el mismo ciclo**, para poder mandar peticiones pegadas (si no, nunca alcanzas escenarios como el hazard de este repo).

*En el repo:* `rtl/xtor/req_driver_xtor.sv`. Revisa con lint: `make lint`.

### Paso D · Convierte el monitor en tracker

1. **Contador de ciclos** libre = marca de tiempo.
2. **Un registro por ciclo con actividad**, en una sola FIFO, para que el orden temporal se conserve (con dos FIFOs separadas, una respuesta puede llegar al software antes que su petición).
3. **Bandera de desbordamiento** persistente.
4. **Nivel de la FIFO** visible (`rec_level`), para que el software lea una "foto" y sepa cuántos registros traer.

*En el repo:* `rtl/xtor/tracker_xtor.sv`, `rtl/sync_fifo.sv`.

### Paso E · Escribe el puente y cuenta los cruces

El puente es lo único que habla con las señales. Dos operaciones:

- `send_batch(mensajes)`: **un** cruce, varios mensajes.
- `drain()`: **un** cruce, lee **una foto** de la FIFO (los registros que había al llamar).

Cuenta `sends`, `drains` y `crossings`. Son los números que, en un emulador real, determinan el tiempo.

> Un error que cometí al construirlo: mi primer `drain()` leía mientras llegaban registros nuevos, así que una llamada duraba casi toda la prueba y contaba como "1 cruce". Era un número falso. La versión correcta lee `rec_level` y trae **exactamente** esa cantidad.

*En el repo:* `emu/bridge.py`.

### Paso F · Mueve reloj y reset al lado hardware

En simulación los genera el testbench. En emulación los provee el propio emulador (aquí, `emu_top.sv`, con una sola línea no sintetizable que hace de generador de reloj). El software solo **espera** a que el reset termine (`Bridge.init()`).

### Paso G · Verifica que nada cambió (equivalencia)

Corre **los mismos tests** en los dos sabores y compara:

| Qué comparar | Cómo | Resultado en este repo |
|---|---|---|
| Veredicto | PASS/FAIL igual en ambos | sí (E1, E2) |
| Datos | mismos valores esperados/obtenidos | sí (mismo `id` y mismos datos en el primer error del test aleatorio con bug) |
| Cobertura | mismos bins llenos | sí (100% en ambos) |
| Número exacto de casos tocados | **no** se espera idéntico: depende del desfase de arranque (E2b) | difiere en ±1 |

### Paso H · Protege contra los bugs de la propia infraestructura

Esto no aparece en los manuales y es donde más tiempo se pierde:

- **Chequeo de intención** (¿lo observado es lo pedido?): sin él, un transactor mal empaquetado pasa los tests (E7).
- **Bandera de desbordamiento primero:** si la FIFO del tracker se llena, todos los demás errores son consecuencia (E6).
- **Tamaño de FIFO y frecuencia de lectura** se dimensionan juntos: la FIFO debe aguantar lo que llega entre dos visitas del software.
- **Lint** del RTL sintetizable (`make lint`): sin retardos, sin latches.

---

## 3. Qué se pierde (y cómo se compensa)

| Se pierde | Cómo se compensa |
|---|---|
| Ver cualquier señal en una forma de onda | Trackers con marca de tiempo; trazas de eventos |
| Control ciclo por ciclo desde el testbench | Intención de tiempo (`gap`) dentro del mensaje |
| Depuración inmediata | Reproducir en simulación el mismo test (las clases son las mismas: cambia `SimEnv` por `EmuEnv`) |

Esto último es el **ciclo virtuoso** que se busca: un fallo encontrado en emulación se reproduce en simulación con visibilidad total, se corrige, y se queda como test de regresión.

---

## 4. Lo que este repositorio NO demuestra

- **Velocidad.** El "emulador" es Icarus. Solo se muestra la estructura y los cruces.
- **Un fabricante concreto.** El puente es de cocotb; en un flujo real lo reemplaza la API del fabricante (cada uno tiene la suya). Cambiaría `emu/bridge.py`; el resto del entorno no.
- **UVM en SystemVerilog simulado.** pyuvm implementa la misma metodología. `sv_reference/uvm_mem_tb.sv` se compiló con slang contra el UVM oficial (0 errores), pero **no se simuló**: no hay un simulador con UVM aquí.
- **Co-simulación contra un modelo de procesador** (por ejemplo, comparar instrucción por instrucción). El modelo de referencia aquí es una lista de 16 enteros; el patrón (modelo de referencia + scoreboard + trazas) es el mismo, a escala pequeña.
