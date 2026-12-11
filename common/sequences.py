"""sequences.py -- the 'script' of a test: they generate transactions. Identical in simulation and emulation.

In UVM a *sequence* decides WHAT to send, a *driver* decides HOW to wiggle the pins.
This split is exactly what makes emulation possible: sequences never change, only the driver does.
"""
import random

from pyuvm import uvm_sequence

from common.txn import MemTxn


class MemSequence(uvm_sequence):
    n_items = 0

    async def send(self, txn):
        await self.start_item(txn)    # ask the sequencer for permission
        await self.finish_item(txn)   # hand it to the driver and wait until the driver is done with it


class RandomSeq(MemSequence):
    """Constrained-random traffic: random read/write, random address, random data, random gaps."""

    GAP_CHOICES = [0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 3, 5, 12]   # mostly back-to-back

    def __init__(self, name="RandomSeq", n=200, seed=1):
        super().__init__(name)
        self.n = n
        self.rng = random.Random(seed)
        self.n_items = n

    async def body(self):
        for i in range(self.n):
            t = MemTxn(f"t{i}",
                       write=self.rng.getrandbits(1),
                       addr=self.rng.randrange(16),
                       wdata=self.rng.getrandbits(32),
                       gap=self.rng.choice(self.GAP_CHOICES),
                       tid=i % 256)
            await self.send(t)


class DirectedRawSeq(MemSequence):
    """Directed test for ONE hazard: 'write address X, then read address X'.

    For every address it does the pair with gap=0 (back-to-back: the dangerous case),
    gap=1 and gap=3 (control cases: the write has time to commit).
    """

    def __init__(self, name="DirectedRawSeq", reps=1, seed=7):
        super().__init__(name)
        self.reps = reps
        self.rng = random.Random(seed)
        self.n_items = reps * 16 * 3 * 2

    async def body(self):
        tid = 0
        for _ in range(self.reps):
            for addr in range(16):
                for gap_between in (0, 1, 3):
                    await self.send(MemTxn(f"w{tid}", write=1, addr=addr,
                                           wdata=self.rng.getrandbits(32), gap=1, tid=tid % 256))
                    tid += 1
                    await self.send(MemTxn(f"r{tid}", write=0, addr=addr, wdata=0,
                                           gap=gap_between, tid=tid % 256))
                    tid += 1
