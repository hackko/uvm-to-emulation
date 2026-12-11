"""txn.py -- the transaction and how it is flattened into bits.

In UVM a transaction is a class with fields (here: write, addr, wdata, gap, tid).
A simulator can hold such an object. An EMULATOR cannot: only bits travel across the link.
So the emulation flow needs a fixed "packing" that both sides agree on:

    software -> hardware   MESSAGE  49 bits = { gap[3:0], id[7:0], write, addr[3:0], wdata[31:0] }
    hardware -> software   RECORD  120 bits = { ts[31:0],
                                                 req_fire, req_id[7:0], req_write, req_addr[3:0], req_wdata[31:0],
                                                 resp_valid, resp_id[7:0], resp_write, resp_rdata[31:0] }

The Verilog side of the same layout lives in rtl/xtor/*.sv. If one side changes a field width and the
other does not, every transaction decodes to garbage -- a classic emulation bring-up bug.
"""
from dataclasses import dataclass
from typing import List

from pyuvm import uvm_sequence_item

MASK32 = 0xFFFFFFFF


class MemTxn(uvm_sequence_item):
    """What a sequence generates: 'do this read/write, after this many idle cycles'."""

    def __init__(self, name="MemTxn", write=0, addr=0, wdata=0, gap=0, tid=0):
        super().__init__(name)
        self.write = write      # 1 = write, 0 = read
        self.addr = addr        # 0..15
        self.wdata = wdata      # 32 bits (ignored for reads)
        self.gap = gap          # idle cycles before presenting the request, 0..15
        self.tid = tid          # transaction id, 0..255, used to match response to request

    def pack_msg(self) -> int:
        """Flatten into the 49-bit message that the driver transactor understands."""
        return (((self.gap & 0xF) << 45) | ((self.tid & 0xFF) << 37) | ((self.write & 1) << 36)
                | ((self.addr & 0xF) << 32) | (self.wdata & MASK32))

    def __str__(self):
        kind = "WR" if self.write else "RD"
        data = f" data=0x{self.wdata:08x}" if self.write else ""
        return f"{kind} id={self.tid} addr={self.addr}{data} gap={self.gap}"


@dataclass
class MemEvent:
    """What a monitor observes on the interface (one request accepted, or one response seen)."""
    kind: str      # "req" or "resp"
    ts: int        # cycle number
    tid: int
    write: int
    addr: int      # only meaningful for "req"
    data: int      # write data for "req", read data for "resp"

    def __str__(self):
        k = "WR" if self.write else "RD"
        if self.kind == "req":
            data = f"data=0x{self.data:08x}" if self.write else "data=-"   # a read request carries no data
            return f"[req  t={self.ts:5d} id={self.tid:3d} {k} addr={self.addr:2d} {data}]"
        return f"[resp t={self.ts:5d} id={self.tid:3d} {k} data=0x{self.data:08x}]"


def unpack_record(bits: int) -> List[MemEvent]:
    """Decode one 120-bit tracker record into 0, 1 or 2 events (request first, then response)."""
    ts = (bits >> 88) & MASK32
    events = []
    if (bits >> 87) & 1:
        events.append(MemEvent("req", ts,
                               tid=(bits >> 79) & 0xFF, write=(bits >> 78) & 1,
                               addr=(bits >> 74) & 0xF, data=(bits >> 42) & MASK32))
    if (bits >> 41) & 1:
        events.append(MemEvent("resp", ts,
                               tid=(bits >> 33) & 0xFF, write=(bits >> 32) & 1,
                               addr=0, data=bits & MASK32))
    return events
