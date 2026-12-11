"""scoreboard.py -- the judge. Identical in simulation and emulation.

It keeps a REFERENCE MODEL (a plain Python list = 16 words of memory, the 'golden model' of this
tiny design) and compares every response against what that model says it should be.
In the real world the reference model is something like Spike; here it is just 16 integers.
"""
import os
from collections import deque

from pyuvm import uvm_subscriber


class MemScoreboard(uvm_subscriber):
    def __init__(self, name, parent):
        super().__init__(name, parent)
        self.ref = [0] * 16          # golden model: memory starts at zero after reset
        self.pending = {}            # id -> (request event, expected read data)
        self.n_req = 0
        self.n_resp = 0
        self.errors = []             # human-readable mismatches
        self.latencies = []          # cycles between request accepted and response seen
        self.trace = []              # first events seen, for the documentation / debugging
        # "intent" = what the sequence asked the driver to send. The driver publishes it here, and
        # every request the monitor observes must match the next intended one. This is what catches
        # a driver / transactor that sends something different from what was asked.
        self.intent = deque()
        self.intent_checked = 0
        self.check_intent = os.environ.get("UVM_NO_INTENT", "0") != "1"
        self.intent_export = uvm_subscriber.uvm_AnalysisImp("intent_export", self, self.write_intent)

    def _error(self, msg):
        self.errors.append(msg)
        if len(self.errors) <= 3:    # do not flood the log
            self.logger.error(msg)

    def root_cause(self, msg):
        """Record an infrastructure problem that explains the other errors; it is reported FIRST."""
        self.errors.insert(0, msg)
        self.logger.error(msg)

    def write_intent(self, txn):
        """Called by the DRIVER for every transaction it is about to send."""
        if self.check_intent:
            self.intent.append(txn)

    def _check_against_intent(self, ev):
        if not self.check_intent:
            return
        if not self.intent:
            self._error(f"observed a request nobody asked for: {ev}")
            return
        want = self.intent.popleft()
        self.intent_checked += 1
        same = (want.tid == ev.tid and want.write == ev.write and want.addr == ev.addr
                and (not want.write or want.wdata == ev.data))
        if not same:
            self._error(f"DRIVER/TRANSACTOR MISMATCH: the sequence asked for [{want}] "
                        f"but the interface shows {ev}")

    def write(self, ev):
        """Called by the monitor for every event, in time order."""
        if len(self.trace) < 14:
            self.trace.append(str(ev))
        if ev.kind == "req":
            self.n_req += 1
            self._check_against_intent(ev)
            if ev.tid in self.pending:
                self._error(f"id {ev.tid} reused while still outstanding: {ev}")
            if ev.write:
                self.ref[ev.addr] = ev.data
                expected = 0
            else:
                expected = self.ref[ev.addr]
            self.pending[ev.tid] = (ev, expected)
        else:
            self.n_resp += 1
            if ev.tid not in self.pending:
                self._error(f"response for unknown id {ev.tid}: {ev}")
                return
            req, expected = self.pending.pop(ev.tid)
            self.latencies.append(ev.ts - req.ts)
            if ev.write != req.write:
                self._error(f"write flag differs for id {ev.tid}: request {req} / response {ev}")
            elif ev.data != expected:
                self._error(f"DATA MISMATCH id {ev.tid}: {req} expected 0x{expected:08x}, "
                            f"DUT returned 0x{ev.data:08x}")

    def check_phase(self):
        if self.intent:
            self._error(f"{len(self.intent)} transaction(s) were sent by the driver but never observed")
        if self.pending:
            self._error(f"{len(self.pending)} request(s) never got a response: ids {sorted(self.pending)[:8]}")
        if self.n_req != self.n_resp:
            self._error(f"request/response count differs: {self.n_req} requests, {self.n_resp} responses")

    def summary(self):
        lat = self.latencies
        return {
            "requests": self.n_req,
            "responses": self.n_resp,
            "errors": len(self.errors),
            "intent_checked": self.intent_checked,
            "first_error": self.errors[0] if self.errors else None,
            "latency_min": min(lat) if lat else None,
            "latency_max": max(lat) if lat else None,
            "latency_avg": round(sum(lat) / len(lat), 3) if lat else None,
            "trace": self.trace,
        }
