# Referencia en SystemVerilog UVM (compilada, no simulada)

> **Estado exacto.** `uvm_mem_tb.sv` es el mismo banco de pruebas de `common/` y `sim/`, escrito en **SystemVerilog UVM estándar**.
> - **Sí se verificó:** se analizó y elaboró con *slang* 12.2.0 junto con el código fuente oficial de UVM (Accellera `uvm-core`, commit `78c0654`), con **0 errores**. Se comprobó además que la revisión no es vacía: un error inyectado a propósito sí se detecta.
> - **No se verificó:** su *comportamiento*. UVM necesita un simulador comercial (Questa, VCS o Xcelium) para ejecutarse y aquí no hay ninguno. Que compile no garantiza que se comporte igual que la versión pyuvm.
> - **Lo que sí se ejecutó y se probó** es la versión pyuvm (`common/`, `sim/`, `emu/`).

Para repetir la revisión: `pip install pyslang`, clona `https://github.com/accellera-official/uvm-core` y corre `python3 scripts/check_sv_reference.py <ruta>/uvm-core/src` (o `make svcheck UVM_SRC=<ruta>/uvm-core/src`).

Sirve para que veas, lado a lado, cómo se escribe cada pieza en el lenguaje que se usa en la industria.

## Cómo compilarlo (en una herramienta que soporte UVM)

Orden típico: `rtl/mem_dev.sv`, luego `sv_reference/uvm_mem_tb.sv`; módulo superior `tb_top`; test `+UVM_TESTNAME=random_test`. Los comandos exactos dependen de tu simulador.

## Tabla de traducción pyuvm → SystemVerilog UVM

| Concepto | pyuvm (este repo) | SystemVerilog UVM (`uvm_mem_tb.sv`) |
|---|---|---|
| Transacción | `class MemTxn(uvm_sequence_item)` con atributos | `class mem_txn extends uvm_sequence_item` con campos `rand` y `constraint` |
| Aleatoriedad | `random.Random(seed)` en la secuencia | `rand` + `t.randomize()` + `constraint c_gap { ... dist ... }` |
| Registrar clase | (no hace falta) | `` `uvm_object_utils(...) `` / `` `uvm_component_utils(...) `` |
| Crear componentes | `Clase("nombre", self)` | `clase::type_id::create("nombre", this)` (la *factory*) |
| Pedir/entregar transacción | `await start_item(t)` / `await finish_item(t)` | `start_item(t); ... finish_item(t);` |
| Fases | `build_phase`, `connect_phase`, `run_phase`... | mismas funciones/tareas (`function void build_phase`, `task run_phase`) |
| Objeciones | `self.raise_objection()` / `drop_objection()` | `phase.raise_objection(this)` / `phase.drop_objection(this)` |
| Acceso a pines | `cocotb.top`, `await RisingEdge(dut.clk)` | `virtual mem_if vif`, **clocking blocks** (`@(vif.drv_cb)`) |
| Pasar la interfaz al driver | `cocotb.top` directo | `uvm_config_db#(virtual mem_if)::set/get` |
| Puerto de análisis | `uvm_analysis_port("ap", self)` | `uvm_analysis_port #(mem_event) ap; ap = new("ap", this)` |
| Suscriptor | `uvm_subscriber` con `write(self, ev)` | `uvm_subscriber #(mem_event)` con `function void write(mem_event t)` |
| Dos entradas al scoreboard | `uvm_subscriber.uvm_AnalysisImp(...)` | `` `uvm_analysis_imp_decl(_intent) `` y `uvm_analysis_imp_intent` |
| Cobertura | diccionario de bins (`common/coverage.py`) | **`covergroup` real** con `coverpoint`, `bins` y `cross` |
| Errores | `self.logger.error(...)` | `` `uvm_error("ID", "mensaje") `` |
| Elegir el test | clase en `sim/test_sim.py` | `+UVM_TESTNAME=random_test` y `run_test()` |

Dos cosas del SV real que **no** tiene pyuvm y que debes conocer:

1. **Clocking blocks.** Resuelven las *carreras* (races) entre testbench y diseño: las salidas se manejan un instante después del borde de reloj y las entradas se muestrean justo antes. En cocotb las escrituras se agendan después del borde de reloj, lo que evita la mayoría de esas carreras.
2. **`covergroup`.** La cobertura funcional es una construcción del lenguaje, y los simuladores generan reportes con ella. Aquí se imita con un diccionario, pero es lo mismo en concepto: *bins* que cuentan hits.

## Cómo se vería el cambio a emulación en SystemVerilog (descripción, sin código ejecutable)

En un flujo real el testbench se divide en dos módulos superiores:

- **`hvl_top`** (software): `mem_env`, `random_test`, secuencias, scoreboard, cobertura. El `mem_driver` y `mem_monitor` ya **no tocan pines**: llaman a funciones de una interfaz del lado hardware, algo como `bfm.send(write, addr, wdata, tid, gap)` y reciben de ella los registros del tracker.
- **`hdl_top`** (hardware): `mem_dev`, reloj y reset, y la interfaz **BFM sintetizable** (el equivalente de `req_driver_xtor.sv` y `tracker_xtor.sv` de este repo): una máquina de estados con registros, sin retardos ni clases.

El mecanismo exacto que une `hvl_top` y `hdl_top` (cómo se llama una función del lado hardware desde una clase de software) **depende del fabricante del emulador**. Por eso en este repo ese papel lo cumple `emu/bridge.py`, y por eso en un proyecto real es lo primero que hay que leer de la documentación de tu herramienta.
