# Preguntas de repaso (verificación UVM y emulación)

Preguntas para comprobar que entiendes el repositorio. Están en **inglés** (el vocabulario técnico de este tema es casi todo en inglés) y las notas en español. Las respuestas usan **números reales de este repositorio**; revisa `docs/EXPERIMENTOS.md` para tenerlos frescos.

> Método: responde con **una frase** primero, luego el detalle, luego un ejemplo. Y no afirmes lo que no hiciste: son resultados de un proyecto pequeño, donde el "emulador" es un simulador.

---

## A. Preguntas de repaso

### A1. "How would you move a UVM environment to emulation?"

**Frase corta:** *"I split it in two: everything that touches pins becomes hardware transactors, and everything else stays in software."*

**Detalle:** driver → transactor (FSM + FIFO), monitor → tracker (timestamped records), clock and reset move to the hardware side, and the sequences, scoreboard and coverage don't change. Messages cross the link in batches.

**Con los números de este repo:** *"In this small project I wrote the same tests in two flavours. Only the agent changed: the driver and monitor. The tests, sequences, scoreboard and coverage were identical files."* (Paso 8 de la guía.)

### A2. "What is the main cost in emulation: the hardware or the software link?"

**Frase corta:** *"The link. Every time software crosses to the hardware it costs, so you want few, large crossings."*

**Con los números de este repo:** *"With the same 200 transactions, a pin-level testbench synchronises with the hardware 596 times, one per cycle. With transactors it was 23 crossings, and batching changed it from 210 crossings with batch size 1 to 14 with batch size 64."* (E4 y E5.) Añade: *"Those are structure numbers, not speed measurements; my emulator was a simulator."*

### A3. "A test passes on a design that has a bug. How can that happen?"

**Frase corta:** *"Passing only means nothing I tried was wrong. Coverage tells me what I tried."*

**Con los números de este repo:** *"I injected a store-to-load forwarding bug. A random test with 40 transactions passed. The coverage bin for 'read right after a write to the same address' was empty. With 500 transactions, 10 out of 10 seeds caught it. A directed test caught it every time the hazard was reached."* (E3.)

### A4. "How do you debug in emulation, where you can't see every signal?"

**Frase corta:** *"Trackers with timestamps, and reproduce the failing test in simulation."*

**Detalle:** registro por ciclo con marca de tiempo e id; trazas; mismo test en simulación con formas de onda completas; el fallo se vuelve test de regresión.

### A5. "How do you know the transactor itself is correct?"

**Frase corta:** *"I compare what was observed on the interface against what the sequence intended to send."*

**Con los números de este repo:** *"I injected a message-unpacking bug in my driver transactor. Without that check the test passed and only coverage dropped, from 100% to 98.2%. With the check it failed immediately and printed what was asked and what appeared."* (E7.) Es un buen ejemplo porque muestra un error real que pasó desapercibido hasta añadir la comprobación correcta.

### A6. "What happens if the software reads the trace FIFO too slowly?"

**Frase corta:** *"It overflows, records are lost, and the checker reports wrong data errors that aren't design bugs."*

**Con los números de este repo:** *"I forced it: polling every 600 cycles with a 256-entry FIFO lost records, and the scoreboard only saw 344 of 500 requests. That's why my tracker has a sticky overflow flag, and why I report it first."* (E6.)

### A7. "Why do you flatten transactions into fixed-width records?"

**Frase corta:** *"The emulator can't hold classes. Only bits cross the link, so both sides must agree on the layout."*

**Detalle:** ancho fijo, orden de campos documentado, una prueba sin simulador que verifique el layout en los dos lados (el bug más común de integración es un lado cambia y el otro no).

### A8. "Why do you carry the idle gap inside the message?"

**Frase corta:** *"So software never counts clock cycles. The timing intent travels with the data and the hardware enforces it."*

### A9. "Do you compare against a reference model live or from a trace?"

**Respuesta honesta:** *"In this small project the scoreboard compares live, per transaction, because the reference model is trivial. For a processor reference model I'd expect the emulator to record a trace of retired instructions and compare it in batches, so the model doesn't throttle the emulator."* (Es una opinión de diseño, no algo que este repo implemente.)

---

## B. Preguntas para profundizar

Buenos temas para investigar o discutir después de terminar la guía.

**Sobre el flujo**
- How do you structure a testbench so it can move to emulation? Do you separate pin-level code from the rest from day one?
- Which part usually takes the most effort when moving an environment to emulation: the transactors, the link, or the checking?
- How do you reproduce an emulation failure back in simulation?

**Sobre los checkers**
- Do you compare against the reference model live or from a trace afterwards?
- How do you handle cases where the model and the RTL are both correct but differ, for example timing or memory ordering?
- How do you make sure a problem in the monitoring infrastructure isn't mistaken for a design bug?

**Sobre cobertura y bugs**
- How do you decide when coverage is good enough to stop?
- Which bugs only show up when a block runs inside a full system?

---

## C. Ejercicio de práctica (10 minutos)

1. Corre `make experiments` y abre `docs/EXPERIMENTOS.md`.
2. Para **E3, E5, E6 y E7**, explica en voz alta, en 30 segundos, qué enseña cada una, con sus números.
3. Repite sin mirar la tabla.

Si puedes explicar E7 sin mirar (el bug que pasó desapercibido y cómo se detectó), entendiste la idea central del repo.
