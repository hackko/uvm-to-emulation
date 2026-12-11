"""Lado SOFTWARE del ejemplo mínimo: empuja mensajes, espera, drena registros y compara."""
import os, random
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge, ClockCycles


def pack(gap, data):            # debe coincidir EXACTO con drv_xtor.sv: {gap[3:0], data[7:0]}
    return (gap << 8) | data

def unpack(rec):                # debe coincidir EXACTO con mon_xtor.sv
    return dict(ts=(rec >> 18) & 0xFFFF, fire=(rec >> 17) & 1, req=(rec >> 9) & 0xFF,
                resp_valid=(rec >> 8) & 1, resp=rec & 0xFF)


@cocotb.test()
async def tutorial_test(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value = 1; dut.msg_valid.value = 0; dut.msg_data.value = 0; dut.rec_pop.value = 0
    await ClockCycles(dut.clk, 3); dut.rst.value = 0; await ClockCycles(dut.clk, 2)

    rng = random.Random(int(os.environ.get("SEED", "1")))
    N = int(os.environ.get("N", "20"))
    intent = [(rng.randrange(0, 6), rng.randrange(256)) for _ in range(N)]   # (gap, data)

    # 1) ENVIAR: un mensaje por ciclo; si el FIFO está lleno, esperar
    for gap, data in intent:
        await FallingEdge(dut.clk)
        while dut.msg_full.value == 1:
            await FallingEdge(dut.clk)
        dut.msg_valid.value = 1; dut.msg_data.value = pack(gap, data)
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk); dut.msg_valid.value = 0

    # 2) ESPERAR a que el hardware termine (cota generosa)
    await ClockCycles(dut.clk, N * 12)

    # 3) DRENAR (snapshot): leer rec_level y sacar exactamente esa cantidad
    assert dut.overflow.value == 0, "el tracker perdió registros (FIFO lleno)"
    n_rec = int(dut.rec_level.value)
    recs = []
    dut.rec_pop.value = 1
    for _ in range(n_rec):
        await FallingEdge(dut.clk)                  # a mitad de ciclo el valor ya está estable
        recs.append(unpack(int(dut.rec_data.value)))
    await RisingEdge(dut.clk); dut.rec_pop.value = 0

    if os.environ.get("TRACE"):
        print("intent(gap,data) =", intent)
        for r in recs: print("TRACE", r)

    # 4) COMPARAR
    fires = [r for r in recs if r["fire"]]
    resps = [r for r in recs if r["resp_valid"]]
    errors = []
    if [f["req"] for f in fires] != [d for _, d in intent]:
        errors.append("INTENCION: lo que salió por el pin no es lo que pidió la secuencia")
    if [r["resp"] for r in resps] != [(d + 1) & 0xFF for _, d in intent]:
        errors.append("DATOS: las respuestas no son dato+1")
    for i in range(1, len(fires)):
        if fires[i]["ts"] - fires[i - 1]["ts"] < intent[i][0] + 1:
            errors.append(f"GAP: transacción {i} salió demasiado pronto")
    dut._log.info("enviados=%d fires=%d respuestas=%d registros=%d errores=%d",
                  N, len(fires), len(resps), n_rec, len(errors))
    assert not errors, "; ".join(errors)
