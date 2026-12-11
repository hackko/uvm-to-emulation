#!/usr/bin/env python3
"""unit_packing.py -- pure-Python check (no simulator) of the bit layouts shared with the Verilog.

If someone changes a field width in rtl/xtor/*.sv and forgets common/txn.py (or the reverse), the
full simulations would fail in confusing ways. This test fails first, with a clear message.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.txn import MemTxn, unpack_record  # noqa: E402


def check(cond, msg):
    if not cond:
        print("FAIL:", msg)
        sys.exit(1)


def field(bits, hi, lo):
    return (bits >> lo) & ((1 << (hi - lo + 1)) - 1)


# ---- message (software -> hardware), 49 bits: {gap[3:0], id[7:0], write, addr[3:0], wdata[31:0]}
t = MemTxn("t", write=1, addr=0xA, wdata=0xDEADBEEF, gap=0x5, tid=0x7B)
m = t.pack_msg()
check(m < (1 << 49), "message wider than 49 bits")
check(field(m, 31, 0) == 0xDEADBEEF, "wdata must be bits 31:0")
check(field(m, 35, 32) == 0xA, "addr must be bits 35:32")
check(field(m, 36, 36) == 1, "write must be bit 36")
check(field(m, 44, 37) == 0x7B, "id must be bits 44:37")
check(field(m, 48, 45) == 0x5, "gap must be bits 48:45")

# ---- record (hardware -> software), 120 bits, built the same way tracker_xtor.sv concatenates it
def build_record(ts, rf, rid, rw, ra, rd, pv, pid, pw, pd):
    return ((ts << 88) | (rf << 87) | (rid << 79) | (rw << 78) | (ra << 74) | (rd << 42)
            | (pv << 41) | (pid << 33) | (pw << 32) | pd)

rec = build_record(ts=1234, rf=1, rid=9, rw=1, ra=3, rd=0x11223344, pv=1, pid=8, pw=0, pd=0xCAFEF00D)
check(rec < (1 << 120), "record wider than 120 bits")
evs = unpack_record(rec)
check(len(evs) == 2, "a record with request and response must give two events")
check((evs[0].kind, evs[0].ts, evs[0].tid, evs[0].write, evs[0].addr, evs[0].data) ==
      ("req", 1234, 9, 1, 3, 0x11223344), f"bad request decode: {evs[0]}")
check((evs[1].kind, evs[1].ts, evs[1].tid, evs[1].write, evs[1].data) ==
      ("resp", 1234, 8, 0, 0xCAFEF00D), f"bad response decode: {evs[1]}")

check(len(unpack_record(build_record(5, 1, 1, 0, 2, 0, 0, 0, 0, 0))) == 1, "request only -> one event")
check(len(unpack_record(build_record(5, 0, 0, 0, 0, 0, 1, 1, 0, 7))) == 1, "response only -> one event")
check(len(unpack_record(build_record(5, 0, 0, 0, 0, 0, 0, 0, 0, 0))) == 0, "empty record -> no events")

print("packing layouts OK")
