"""xtor_agent.py -- EMULATION flavour of the agent: driver and monitor talk in MESSAGES, not pins.

Compare with sim/pin_agent.py. What changed:

  PinDriver  : waits clock edges, sets req_valid/addr/... pin by pin
  XtorDriver : packs each transaction into ONE 49-bit message, collects several, sends them in ONE
               crossing. The idle gap travels inside the message, so software never counts cycles.

  PinMonitor : wakes up on every clock edge and looks at the pins
  XtorMonitor: lets the hardware run, then drains the tracker FIFO in ONE crossing and decodes the
               120-bit records into the same MemEvent objects the scoreboard already understands.

Everything else (sequences, scoreboard, coverage, tests) is the very same code as in simulation.
"""
import os

import cocotb
from pyuvm import ConfigDB, uvm_analysis_port, uvm_driver, uvm_monitor

from common.env import MemAgent, MemEnvBase
from common.txn import unpack_record
from emu.bridge import Bridge


class XtorDriver(uvm_driver):
    def build_phase(self):
        super().build_phase()
        self.bridge = ConfigDB().get(self, "", "BRIDGE")
        self.batch_size = int(os.environ.get("UVM_BATCH", "16"))
        self.batch = []
        self.ap = uvm_analysis_port("ap", self)          # publishes the INTENT (what we were asked to send)

    async def run_phase(self):
        while True:
            item = await self.seq_item_port.get_next_item()
            self.ap.write(item)
            self.batch.append(item.pack_msg())           # flatten the object into bits
            self.seq_item_port.item_done()               # "accepted for sending": sequence may go on
            if len(self.batch) >= self.batch_size:
                await self.flush()

    async def flush(self):
        """Send whatever is waiting as ONE batch (also called at the end of the sequence)."""
        msgs, self.batch = self.batch, []
        await self.bridge.send_batch(msgs)


class XtorMonitor(uvm_monitor):
    # how long the hardware runs between two visits of the software (UVM_POLL overrides it)
    POLL_CYCLES = int(os.environ.get("UVM_POLL", "32"))

    def build_phase(self):
        super().build_phase()
        self.ap = uvm_analysis_port("ap", self)
        self.bridge = ConfigDB().get(self, "", "BRIDGE")

    async def run_phase(self):
        while True:
            await self.bridge.run(self.POLL_CYCLES)
            for rec in await self.bridge.drain():
                for ev in unpack_record(rec):            # bits -> MemEvent
                    self.ap.write(ev)


class XtorAgent(MemAgent):
    DRIVER = XtorDriver
    MONITOR = XtorMonitor


class EmuEnv(MemEnvBase):
    AGENT = XtorAgent
    MODE = "emu"

    def build_phase(self):
        self.bridge = Bridge(cocotb.top)
        ConfigDB().set(None, "*", "BRIDGE", self.bridge)
        super().build_phase()

    async def setup(self):
        # In emulation the HARDWARE owns clock and reset (see rtl/emu_top.sv): we only wait for it.
        await self.bridge.init()

    async def quiesce(self, n_expected, timeout_cycles):
        await self.agent.driver.flush()                  # push the last, partial batch
        waited = 0
        ok = False
        while waited < timeout_cycles:
            if self.sb.n_resp >= n_expected:
                ok = True
                break
            await self.bridge.run(8)
            waited += 8
        if self.bridge.overflowed():
            self.sb.root_cause("HARDWARE TRACKER FIFO OVERFLOW: records were lost because software drained "
                               "too slowly; every other error below is probably a consequence")
        return ok

    def sync_points(self):
        return self.bridge.crossings

    def link_stats(self):
        return self.bridge.stats()
