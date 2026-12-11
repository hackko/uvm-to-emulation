# Tutorial: construye tu propio transactor, paso a paso

Objetivo: que al final puedas escribir **tú** un transactor para *tu* protocolo, no solo leer el que ya está hecho. Usamos un ejemplo mínimo (carpeta `tutorial/`, ~120 líneas de SystemVerilog y ~80 de Python) que puedes correr y romper:

```bash
python3 tutorial/run_tutorial.py          # debe imprimir TUTORIAL: PASS
```

> Cada término en inglés se explica la primera vez que aparece. Hay un glosario al final.

---

## 0. La idea en 30 segundos

En **simulación** (con UVM) el *driver* mueve los pines directamente desde software, ciclo a ciclo. Eso es flexible, pero en un **emulador** (el diseño corre en hardware, a velocidad enorme) cada vez que el software toca un pin hay que cruzar un enlace lento. Solución:

```
 SOFTWARE (lento, flexible)            |   HARDWARE (rápido)
                                       |
 secuencia -> mensaje (bits) ----------+-> [ transactor de entrada ] -> pines -> DUT
                                       |                                          |
 comparador <- registros (bits) <------+-- [ tracker de salida     ] <- pines <---+
```

- **Transactor** = un trozo de hardware sintetizable (una FSM, *finite state machine*, máquina de estados, más un FIFO) que **sabe mover los pines por sí solo** cuando recibe un mensaje.
- **Mensaje** = los campos de la transacción pegados en un número de **ancho fijo** (solo bits cruzan el enlace; no existen clases ni objetos).
- **Tracker** = el monitor en hardware: guarda un **registro con marca de tiempo** por cada ciclo con actividad.
- **DUT** (*design under test*) = el diseño que se prueba.

Regla de oro: **todo lo que toca pines pasa a hardware; todo lo demás se queda en software sin cambios** (secuencias, comparador, cobertura).

---

## 1. Define el protocolo del DUT (en papel)

Antes de escribir código responde esto para tu protocolo:

| Pregunta | En nuestro ejemplo |
|---|---|
| ¿Qué pines hay y en qué dirección? | `req_valid`, `req_ready`, `req_data[7:0]` (entrada); `resp_valid`, `resp_data[7:0]` (salida) |
| ¿Cuándo "ocurre" una transferencia? | Cuando `req_valid && req_ready` están en 1 en el mismo flanco (*handshake*, apretón de manos) |
| ¿Qué hace el DUT? | Responde `dato + 1` un ciclo después |
| ¿Puede hacer *backpressure* (frenar)? | Sí: `req_ready` baja 1 de cada 4 ciclos |

Ver `tutorial/dut.sv`. El *backpressure* es lo que obliga a que el transactor sea una FSM y no solo un cable.

## 2. Diseña el mensaje (el contrato de bits)

Decide qué campos viajan y en qué orden. En el ejemplo:

```
 bit: 11 10 9 8 | 7 6 5 4 3 2 1 0
      gap[3:0]  | data[7:0]
```

- `data` es la transacción.
- `gap` = ciclos de espera **antes** de presentar el dato. Va dentro del mensaje para que el software **nunca cuente ciclos de reloj**: la intención de tiempo viaja con el dato y el hardware la cumple.

Escribe el layout en **un solo lugar** y haz que ambos lados lo copien: `pack()` en Python y los cortes `[11:8]`, `[7:0]` en Verilog. **El bug de integración más común es que un lado cambie y el otro no** (ver sección 9).

## 3. Escribe el transactor de entrada (`tutorial/drv_xtor.sv`)

Tres piezas:

**(a) Un FIFO de mensajes.** *FIFO* = *first in, first out* (cola). Sirve para que el software pueda enviar mensajes por adelantado y el hardware los consuma a su ritmo. Tiene `msg_full` para que el software sepa cuándo esperar.

**(b) Una FSM de tres estados:**

```
        count != 0              gap == 0 ........................
 IDLE ----------------> (saca mensaje del FIFO)                   \
   ^                          | gap > 0                            v
   |                          v                                 DRIVE
   |                         GAP --(gap_left llega a 0)---------> (req_valid=1)
   |                                                               |
   +------------------ req_ready == 1 (hubo handshake) ------------+
```

- `IDLE`: espera un mensaje; al llegar lo saca, separa `gap` y `data`.
- `GAP`: cuenta hacia atrás sin hacer nada.
- `DRIVE`: mantiene `req_valid=1` y `req_data` estables **hasta que `req_ready=1`** (aquí se maneja el backpressure).

**(c) Los pines del protocolo**, que solo la FSM mueve.

Qué observar: la FSM **no sabe nada de UVM**. Solo conoce el protocolo y el formato del mensaje.

## 4. Escribe el tracker (`tutorial/mon_xtor.sv`)

Cada ciclo en que hay *fire* (handshake de entrada) o `resp_valid`, guarda un registro de 34 bits:

```
 {ts[15:0], fire, req_data[7:0], resp_valid, resp_data[7:0]}
```

- `ts` = *timestamp*, un contador libre. Permite comprobar **tiempos** después, en software.
- Un **solo FIFO** para todo (no uno por canal): así el orden entre petición y respuesta queda **fijo**. (Con dos FIFOs separados una respuesta podría leerse antes que su petición.)
- `rec_level` = cuántos registros hay; `rec_pop` = sacar uno.
- `overflow` es **pegajoso** (*sticky*: una vez en 1, se queda): si el FIFO se llena y se pierden registros, nadie debe poder ignorarlo.
- `rec_data` es *FWFT* (*first-word fall-through*): el dato de la cabeza ya está visible, y `rec_pop` solo avanza el puntero.

## 5. Une todo (`tutorial/top.sv`)

`top` conecta transactor ↔ DUT ↔ tracker. Reloj y reset los controla el testbench (aquí cocotb; en un emulador real los pone el propio emulador).

## 6. Escribe el lado software (`tutorial/test_tutorial.py`)

Siempre son cuatro fases:

1. **Enviar**: `msg_valid=1` + `msg_data=pack(gap, dato)`; si `msg_full`, esperar.
2. **Esperar** a que el hardware termine. En un emulador real no se espera "N ciclos" sino que se consulta un estado; aquí usamos una cota generosa.
3. **Drenar** (*drain*): leer `rec_level` **una vez** y sacar *exactamente* esa cantidad de registros. Es una **foto** (*snapshot*): si drenas "mientras lleguen" nunca sabes cuándo parar.
4. **Comparar** (siguiente sección).

Cada ida y vuelta software↔hardware es un **cruce** (*crossing*), y es lo que cuesta en emulación. Por eso se envía por lotes (*batches*) y se drena de una vez.

## 7. Qué comprobar (tres tipos de chequeo)

Con el test del ejemplo:

| Chequeo | Pregunta | Mensaje de error |
|---|---|---|
| **Intención** | ¿Lo que salió por el pin es lo que pidió la secuencia? | `INTENCION` |
| **Datos** | ¿Las respuestas son `dato+1`? (modelo de referencia, *golden model*) | `DATOS` |
| **Tiempo** | ¿Se respetó el `gap`? (usa `ts`) | `GAP` |

El chequeo de **intención** es el que valida *al transactor mismo*. Sin él, un transactor que corrompe datos puede pasar si el chequeo solo mira respuestas. (En el repo grande, el experimento E7 lo demuestra: sin ese chequeo el test pasó con un bug de empaquetado.)

## 8. Córrelo y róbalo a propósito

```bash
python3 tutorial/run_tutorial.py 20 1     # N=20 transacciones, semilla 1 -> PASS
```

Haz estos tres cambios, uno a la vez (y restáuralos), y comprueba que el test falla. Yo los probé y esto fue lo que ocurrió:

| Cambio | Qué tocar | Resultado medido |
|---|---|---|
| El transactor corta mal el dato | en `drv_xtor.sv`: `mem[rd][7:0]` → `mem[rd][11:4]` | FAIL: `INTENCION` y `DATOS` |
| El DUT es incorrecto | en `dut.sv`: `+ 8'd1` → `+ 8'd2` | FAIL: `DATOS` (intención sigue bien: el transactor no tiene culpa) |
| El `gap` se ignora | en `drv_xtor.sv`: ignorar el gap (`gap_left <= 0;` y la condición `if (1)` en vez de `if (mem[rd][11:8] == 0)`) | FAIL: `GAP` |

Fíjate en que cada chequeo **apunta al culpable**: eso es lo que hace útil un transactor para depurar.

## 9. Trampas que me encontré (y tú también)

1. **Overflow del tracker.** Con `python3 tutorial/run_tutorial.py 200 1` el test **falla** con "el tracker perdió registros": 200 transacciones generan ~400 registros y el FIFO solo guarda 64, porque el software espera al final para drenar. Con N hasta 32 (64 registros) pasa. Arreglo real: drenar **durante** la prueba, o un FIFO más grande. Lección: *el sticky overflow existe para que esto se vea como lo que es, no como un error de datos misterioso*.
2. **Cuándo leer.** El drenado lee `rec_data` en el **flanco de bajada** (a mitad de ciclo, con los valores estables) en vez de justo tras el flanco de subida. Probé la otra variante en este simulador y también pasó, así que *no* es un error garantizado; pero justo tras un flanco el resultado depende de cómo el simulador ordene las actualizaciones, y un bug de ese tipo es muy difícil de encontrar. Muestrear a mitad de ciclo elimina la duda.
3. **Layout desalineado.** Si cambias el orden de campos en `pack()` y olvidas el Verilog (o al revés), no hay error de compilación: solo datos "raros". Mitigación: una prueba de empaquetado que **no necesita simulador** (ver `scripts/unit_packing.py` en el repo grande).

## 10. Receta para tu propio protocolo

1. Dibuja el protocolo (pines, handshake, backpressure, latencia).
2. Lista los campos de la transacción y elige un **ancho fijo** que los contenga con el `gap`.
3. Escribe el layout una sola vez; copia a Python y Verilog.
4. Transactor de entrada: FIFO + FSM (`IDLE → [GAP] → DRIVE`), una FSM por canal.
5. Tracker: un solo FIFO, un registro por ciclo activo, con `ts`, `level` y `overflow` pegajoso.
6. Software: enviar por lotes → esperar → drenar snapshot → comparar (intención, datos, tiempo).
7. **Antes de confiar en él, rómpelo**: inyecta tres bugs y confirma que cada uno es detectado por el chequeo correcto.

## 11. Ejercicios

1. Añade un campo `last` (1 bit) al mensaje. ¿Qué tres lugares debes cambiar? (layout, FSM, `pack`/`unpack`.)
2. Haz que el DUT baje `ready` 1 de cada 2 ciclos. ¿Sigue pasando? ¿Por qué no hay que tocar el software?
3. Haz que el test drene cada 20 transacciones y pasa con N=200.
4. Añade un tipo de transacción de **lectura** con su propia respuesta. ¿Qué cambia en el tracker?
5. Reto: compara con `emu/` y `rtl/xtor/` del repo grande y lista **tres cosas** que el transactor real hace y este mínimo no.

## Glosario

| Término | Significado |
|---|---|
| *transactor* | Hardware que traduce mensajes de software a señales de un protocolo, y al revés |
| *tracker* | Monitor en hardware que guarda registros con marca de tiempo |
| *handshake* / *fire* | Ciclo en que `valid` y `ready` coinciden: la transferencia ocurre |
| *backpressure* | El receptor frena al emisor bajando `ready` |
| *FSM* | Máquina de estados finita |
| *FIFO* / *FWFT* | Cola / cola donde el dato de la cabeza ya está visible |
| *drain* / *snapshot* | Vaciar registros leyendo el nivel una vez y sacando esa cantidad |
| *crossing* | Una ida y vuelta software↔hardware (lo que cuesta en emulación) |
| *golden model* | Modelo de referencia que dice qué resultado es el correcto |
| *sticky* | Bandera que, una vez activada, no se borra sola |
| *DUT* | Diseño bajo prueba |
