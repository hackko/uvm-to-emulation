"""tests.py -- the UVM tests. The SAME test classes run in simulation and in emulation;
only `ENV` (which environment flavour they build) changes.

Settings come from environment variables so that scripts/run.py can drive many experiments:
    UVM_N        number of random transactions     (default 200)
    UVM_SEED     random seed                       (default 1)
    UVM_RESULTS  path of the JSON file to write    (default build/results/last.json)
"""
import json
import os
from pathlib import Path

import cocotb
from pyuvm import uvm_test

from common.sequences import DirectedRawSeq, RandomSeq


def env_int(name, default):
    return int(os.environ.get(name, default))


class BaseMemTest(uvm_test):
    ENV = None   # set by the subclass

    def build_phase(self):
        self.env = self.ENV("env", self)
        self.dut = cocotb.top
        self.finished = False
        self.seq = None

    def make_seq(self):
        raise NotImplementedError

    async def run_phase(self):
        self.raise_objection()
        await self.env.setup()
        self.seq = self.make_seq()
        await self.seq.start(self.env.agent.seqr)
        n = self.seq.n_items
        self.finished = await self.env.quiesce(n, timeout_cycles=400 + 40 * n)
        self.drop_objection()

    def report_phase(self):
        sb = self.env.sb.summary()
        cov = self.env.cov.summary()
        res = {
            "test": type(self).__name__,
            "mode": self.env.MODE,
            "seed": env_int("UVM_SEED", 1),
            "n_items": self.seq.n_items if self.seq else 0,
            "finished": self.finished,
            "sync_points": self.env.sync_points(),
            "link": self.env.link_stats(),
            "scoreboard": sb,
            "coverage": cov,
        }
        out = Path(os.environ.get("UVM_RESULTS", "build/results/last.json"))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=2))
        verdict = "PASS" if (sb["errors"] == 0 and self.finished) else "FAIL"
        self.logger.info(f"RESULT {verdict}: {sb['requests']} req, {sb['responses']} resp, "
                         f"{sb['errors']} error(s), coverage {cov['coverage_pct']}%, "
                         f"hazard hits {cov['hazard_hits']}, sync points {res['sync_points']}")


class RandomTest(BaseMemTest):
    def make_seq(self):
        return RandomSeq("random_seq", n=env_int("UVM_N", 200), seed=env_int("UVM_SEED", 1))


class DirectedRawTest(BaseMemTest):
    def make_seq(self):
        return DirectedRawSeq("raw_seq", reps=1, seed=env_int("UVM_SEED", 7))
