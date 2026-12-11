"""pin_agent.py -- SIMULATION flavour of the agent: the driver and the monitor touch the PINS.

This is what a normal UVM testbench does. The driver is software that waits for clock edges and
changes `req_valid`, `req_addr`... cycle by cycle. The monitor wakes up at EVERY clock edge to look
at the pins. That is fine in a simulator (everything is software anyway), but it is exactly what
cannot be done in an emulator: the emulator would stop and wait for software on every cycle.
"""
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge
from pyuvm import uvm_analysis_port, uvm_driver, uvm_monitor

from common.env import MemAgent, MemEnvBase
from common.txn import MemEvent
from common.util import bit, word


class PinDriver(uvm_driver):
    """Takes one transaction at a time and wiggles the request pins following valid/ready."""

    def build_phase(self):
        super().build_phase()
        self.dut = cocotb.top
        self.ap = uvm_analysis_port("ap", self)          # publishes the INTENT (what we were asked to send)

    async def run_phase(self):
        dut = self.dut
        while True:
            t = await self.seq_item_port.get_next_item()
            self.ap.write(t)
            for _ in range(t.gap):                       # wait idle cycles, one clock edge at a time
                await RisingEdge(dut.clk)
            dut.req_write.value = t.write                # present the request on the pins
            dut.req_addr.value = t.addr
            dut.req_wdata.value = t.wdata
            dut.req_id.value = t.tid
            dut.req_valid.value = 1
            while True:                                  # hold it until the DUT says ready
                await RisingEdge(dut.clk)
                if bit(dut.req_ready) == 1:              # value just before the edge: handshake done
                    break
            dut.req_valid.value = 0
            self.seq_item_port.item_done()


class PinMonitor(uvm_monitor):
    """Looks at the pins on EVERY clock edge and publishes what it saw."""

    def build_phase(self):
        super().build_phase()
        self.ap = uvm_analysis_port("ap", self)
        self.dut = cocotb.top
        self.cycles = 0          # number of clock edges the software had to look at

    async def run_phase(self):
        dut = self.dut
        while True:
            await RisingEdge(dut.clk)
            if bit(dut.rst_n) != 1:
                continue
            self.cycles += 1
            ts = self.cycles
            if bit(dut.req_valid) and bit(dut.req_ready):
                self.ap.write(MemEvent("req", ts, tid=word(dut.req_id), write=bit(dut.req_write),
                                       addr=word(dut.req_addr), data=word(dut.req_wdata)))
            if bit(dut.resp_valid):
                self.ap.write(MemEvent("resp", ts, tid=word(dut.resp_id), write=bit(dut.resp_write),
                                       addr=0, data=word(dut.resp_rdata)))


class PinAgent(MemAgent):
    DRIVER = PinDriver
    MONITOR = PinMonitor


class SimEnv(MemEnvBase):
    AGENT = PinAgent
    MODE = "sim"

    async def setup(self):
        # In simulation the TESTBENCH owns the clock and the reset.
        dut = cocotb.top
        dut.req_valid.value = 0
        dut.req_write.value = 0
        dut.req_addr.value = 0
        dut.req_wdata.value = 0
        dut.req_id.value = 0
        dut.rst_n.value = 0
        cocotb.start_soon(Clock(dut.clk, 10, "ns").start())
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        # cycles to wait after reset before traffic starts (a knob: see docs/EXPERIMENTOS.md, E2)
        await ClockCycles(dut.clk, int(os.environ.get("UVM_SETTLE", "2")))

    async def quiesce(self, n_expected, timeout_cycles):
        dut = cocotb.top
        waited = 0
        while waited < timeout_cycles:
            if self.sb.n_resp >= n_expected:
                return True
            await ClockCycles(dut.clk, 4)
            waited += 4
        return False

    def sync_points(self):
        return self.agent.monitor.cycles
