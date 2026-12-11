"""env.py -- the UVM skeleton shared by simulation and emulation.

    test
     └─ env
         ├─ agent            <- THE ONLY PART THAT DIFFERS (sim/pin_agent.py  vs  emu/xtor_agent.py)
         │   ├─ sequencer
         │   ├─ driver
         │   └─ monitor ──(analysis port)──┬──> scoreboard
         │                                 └──> coverage
         ├─ scoreboard                     <- same
         └─ coverage                       <- same
"""
from pyuvm import uvm_agent, uvm_env, uvm_sequencer

from common.coverage import MemCoverage
from common.scoreboard import MemScoreboard


class MemAgent(uvm_agent):
    DRIVER = None      # set by the subclass
    MONITOR = None     # set by the subclass

    def build_phase(self):
        super().build_phase()
        self.seqr = uvm_sequencer("seqr", self)
        self.driver = self.DRIVER("driver", self)
        self.monitor = self.MONITOR("monitor", self)

    def connect_phase(self):
        self.driver.seq_item_port.connect(self.seqr.seq_item_export)


class MemEnvBase(uvm_env):
    AGENT = None       # set by the subclass
    MODE = "?"         # "sim" or "emu"

    def build_phase(self):
        self.agent = self.AGENT("agent", self)
        self.sb = MemScoreboard("sb", self)
        self.cov = MemCoverage("cov", self)

    def connect_phase(self):
        self.agent.driver.ap.connect(self.sb.intent_export)
        self.agent.monitor.ap.connect(self.sb.analysis_export)
        self.agent.monitor.ap.connect(self.cov.analysis_export)

    # ---- the two things each flavour implements ----
    async def setup(self):
        """Bring the hardware to a state where traffic can start (clock, reset)."""
        raise NotImplementedError

    async def quiesce(self, n_expected, timeout_cycles):
        """Wait until all n_expected responses were observed. Return True if they all arrived."""
        raise NotImplementedError

    def sync_points(self):
        """How many times the software side had to synchronise with the hardware."""
        raise NotImplementedError

    def link_stats(self):
        """Optional extra numbers about the software<->hardware link."""
        return {}
