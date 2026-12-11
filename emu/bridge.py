"""bridge.py -- stand-in for the vendor's software <-> emulator link.

On a real emulator the vendor provides this layer (every vendor and every
flow has its own name and API). The software side calls functions like
"send this message" and "give me the records"; the vendor tool moves the bits.

Here the "emulator" is the same Icarus simulator running rtl/emu_top.sv, and this class is the
ONLY place in the whole software side that touches signals. Everything above it (driver, monitor,
sequences, scoreboard) only sees whole messages and whole records.

What the bridge counts, because it is what decides speed on a real emulator:
    crossings  = how many times software crossed to the hardware to SEND a batch or to DRAIN records.
                 (waiting while the hardware runs does not count: the emulator runs by itself.)
"""
from cocotb.triggers import ClockCycles, Lock, RisingEdge

from common.util import bit, word


class Bridge:
    def __init__(self, dut):
        self.dut = dut
        self.crossings = 0
        self.sends = 0
        self.drains = 0
        self.msgs_sent = 0
        self.records_drained = 0
        self._tx_lock = Lock()

    async def init(self):
        """Park the mailbox pins and wait until the hardware finished its own reset."""
        d = self.dut
        d.msg_valid.value = 0
        d.msg_data.value = 0
        d.rec_pop.value = 0
        while True:
            await RisingEdge(d.clk)
            if bit(d.rst_done):
                break
        await ClockCycles(d.clk, 2)

    async def send_batch(self, msgs):
        """ONE crossing: put a list of 49-bit messages into the driver transactor's FIFO."""
        if not msgs:
            return
        d = self.dut
        async with self._tx_lock:                      # two senders must not interleave
            self.crossings += 1
            self.sends += 1
            for m in msgs:
                d.msg_data.value = m
                d.msg_valid.value = 1
                while True:
                    await RisingEdge(d.clk)
                    if bit(d.msg_ready) == 1:          # FIFO had room at this edge: message taken
                        break
                self.msgs_sent += 1
            d.msg_valid.value = 0

    async def run(self, cycles):
        """Let the hardware run by itself for a while (not a crossing)."""
        await ClockCycles(self.dut.clk, cycles)

    async def drain(self):
        """ONE crossing: read the records that are waiting AT THIS MOMENT (a snapshot).

        The hardware tells us how many are waiting (`rec_level`); we pull exactly that many in a
        burst. Records that arrive while we read stay in the FIFO for the next crossing.
        """
        d = self.dut
        self.crossings += 1
        self.drains += 1
        await RisingEdge(d.clk)
        n = word(d.rec_level)
        records = []
        if n:
            d.rec_pop.value = 1                        # hold pop high: one record per clock
            for _ in range(n):
                await RisingEdge(d.clk)
                records.append(word(d.rec_data))       # head, valid just before this edge
            d.rec_pop.value = 0
        self.records_drained += len(records)
        return records

    def stats(self):
        return {"sends": self.sends, "drains": self.drains, "messages_sent": self.msgs_sent,
                "records_drained": self.records_drained}

    def overflowed(self):
        return bit(self.dut.overflow) == 1
