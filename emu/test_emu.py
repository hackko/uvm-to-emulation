"""test_emu.py -- the SAME tests as sim/test_sim.py, EMULATION flavour (top-level HDL = emu_top)."""
import pyuvm

from common.tests import DirectedRawTest, RandomTest
from emu.xtor_agent import EmuEnv


@pyuvm.test()
class EmuRandomTest(RandomTest):
    ENV = EmuEnv


@pyuvm.test()
class EmuDirectedRawTest(DirectedRawTest):
    ENV = EmuEnv
