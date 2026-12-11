# uvm-to-emulation

A small, **runnable** example of how a UVM verification environment is moved from **simulation** to **emulation**: the same tests, sequences, scoreboard and coverage, with only the driver and monitor replaced by hardware **transactors** and a software↔hardware **bridge**.

Everything runs with open-source tools: [Icarus Verilog](https://github.com/steveicarus/iverilog), [cocotb](https://www.cocotb.org/) and [pyuvm](https://github.com/pyuvm/pyuvm) (UVM implemented in Python). Verilator is used for lint.

```bash
sudo apt install -y iverilog verilator python3-pip make
pip install -r requirements.txt
make check && make test        # 3 seconds, everything must PASS
make experiments               # ~30 s, rewrites docs/EXPERIMENTOS.md with real numbers
```

Tested with Icarus 12.0, Verilator 5.020, Python 3.13, cocotb 2.1.0, pyuvm 5.0.0.

## The idea in one picture

```
 SIMULATION flavour                                EMULATION flavour
 ─────────────────────                             ─────────────────────────────────────
 test / sequences / scoreboard / coverage   ═══    test / sequences / scoreboard / coverage     (same files: common/)
              │                                                   │
   driver ────┴──── monitor                          XtorDriver ──┴── XtorMonitor
   (wiggle pins every cycle)                         (batch messages)  (drain records)
              │                                                   │
              │                                          emu/bridge.py  (the only code touching signals)
              │                                      ═════════════│═════════════════  hardware side
        pins of mem_dev                         req_driver_xtor → mem_dev ← tracker_xtor      (+ clock, reset)
```

## What is in here

| Path | What it is |
|---|---|
| `rtl/mem_dev.sv` | The design under test: a 16-word memory with valid/ready handshake, random backpressure and store-to-load forwarding. `INJECT_BUG=1` removes the forwarding. |
| `rtl/xtor/req_driver_xtor.sv` | **Driver transactor**: message FIFO + state machine that drives the request pins. `INJECT_PACK_BUG=1` unpacks the message wrongly. |
| `rtl/xtor/tracker_xtor.sv` | **Monitor / tracker**: one timestamped 120-bit record per active cycle into a FIFO, sticky overflow flag. |
| `rtl/emu_top.sv` | Hardware-side top: DUT + transactors + reset. Its single non-synthesizable line is a stand-in for the emulator's clock generator. |
| `common/` | **Shared by both flavours:** transaction and bit packing, sequences, scoreboard (with driver-intent check), coverage, env, tests. |
| `sim/` | Simulation flavour: `PinDriver` / `PinMonitor` touch the pins. |
| `emu/` | Emulation flavour: `XtorDriver` / `XtorMonitor` / `Bridge`. |
| `scripts/run.py` | Build and run one test. `scripts/experiments.py` runs all experiments. |
| `sv_reference/` | The same testbench in SystemVerilog UVM. **Compiled with slang against the official UVM sources, not simulated.** |
| `docs/GUIA.md` | **Start here (Spanish):** step-by-step guide, every English term explained, exercises, glossary. |
| `docs/TUTORIAL_TRANSACTOR.md` | **Build one yourself (Spanish):** step-by-step tutorial around a ~120-line SystemVerilog example in `tutorial/` (`python3 tutorial/run_tutorial.py`). |
| `docs/CAMBIOS_PARA_EMULACION.md` | The conversion recipe: what changes, what doesn't, in what order. |
| `docs/PREGUNTAS_REPASO.md` | Review questions, with answers built on this repo's real numbers. |
| `docs/EXPERIMENTOS.md` | Auto-generated results of all experiments. |

## What the experiments show (real numbers, details in `docs/EXPERIMENTOS.md`)

- **A passing test can hide a bug.** On the buggy design, a random test of 40 transactions *passes*; the coverage bin for the hazard ("read right after a write to the same address") is empty. With 500 transactions, 10 of 10 seeds catch it. A directed test catches it every time it reaches the hazard.
- **Same checker, both flavours.** The same tests detect the same bug in simulation and in emulation, with the same values in the first error.
- **Batching is the performance knob.** For the same 200 transactions the testbench synchronises with the hardware 596 times in the pin-level flavour and 23 times with transactors; batch size 1 → 64 takes crossings from 210 to 14.
- **Infrastructure bugs look like design bugs.** A tracker FIFO that overflows (software drains too slowly) makes a healthy design "fail" (E6).
- **A broken transactor can pass.** With a message-unpacking bug in the driver transactor and no driver-intent check, the test *passes* and only coverage drops (100% → 98.2%). With the check it fails immediately (E7).

## Honest limits

- **No speed measurement.** The "emulator" is Icarus and the bridge is cocotb, which waits on clocks internally. The repo demonstrates structure and counts software↔hardware crossings; it does not measure emulator speed.
- **No vendor flow.** `emu/bridge.py` stands in for the emulator vendor's link; every real flow has its own API.
- **The SystemVerilog UVM reference was not simulated** (no UVM-capable simulator available). It compiles with slang against Accellera's `uvm-core` (`make svcheck`).
- **The reference model is trivial** (16 integers). The pattern (reference model + scoreboard + traces) scales; the model here does not.

## License

MIT (`LICENSE`).
