"""coverage.py -- 'did my test actually try the interesting cases?'  Identical in simulation and emulation.

Passing tests only means "nothing I tried was wrong". Coverage measures WHAT you tried.
In SystemVerilog this is a `covergroup`; here it is a dictionary of bins that count hits.

The last bin, raw_back_to_back, is the hazard of this DUT: a read of address X accepted in the
cycle right after a write to X. A random test that never fills that bin cannot find the bug.
"""
from pyuvm import uvm_subscriber


class MemCoverage(uvm_subscriber):
    def __init__(self, name, parent):
        super().__init__(name, parent)
        self.bins = {}
        for kind in ("write", "read"):
            self.bins[f"kind:{kind}"] = 0
        for a in range(16):
            self.bins[f"addr:{a}"] = 0
        for d in ("1", "2", "3-5", "6+"):
            self.bins[f"spacing:{d}"] = 0
        for kind in ("write", "read"):
            for a in range(16):
                self.bins[f"cross:{kind}x{a}"] = 0
        self.bins["hazard:raw_back_to_back"] = 0
        self._prev = None            # previous accepted request

    @staticmethod
    def _spacing_bin(d):
        return "1" if d == 1 else "2" if d == 2 else "3-5" if d <= 5 else "6+"

    def write(self, ev):
        if ev.kind != "req":
            return
        kind = "write" if ev.write else "read"
        self.bins[f"kind:{kind}"] += 1
        self.bins[f"addr:{ev.addr}"] += 1
        self.bins[f"cross:{kind}x{ev.addr}"] += 1
        if self._prev is not None:
            d = ev.ts - self._prev.ts
            self.bins[f"spacing:{self._spacing_bin(d)}"] += 1
            if self._prev.write and not ev.write and self._prev.addr == ev.addr and d == 1:
                self.bins["hazard:raw_back_to_back"] += 1
        self._prev = ev

    def summary(self):
        total = len(self.bins)
        hit = sum(1 for v in self.bins.values() if v > 0)
        holes = [k for k, v in self.bins.items() if v == 0]
        return {
            "bins_total": total,
            "bins_hit": hit,
            "coverage_pct": round(100.0 * hit / total, 1),
            "hazard_hits": self.bins["hazard:raw_back_to_back"],
            "holes": holes,
        }
