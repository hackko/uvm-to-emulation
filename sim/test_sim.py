"""test_sim.py -- the tests, SIMULATION flavour (top-level HDL = mem_dev, testbench drives pins)."""
import pyuvm

from common.tests import DirectedRawTest, RandomTest
from sim.pin_agent import SimEnv


@pyuvm.test()
class SimRandomTest(RandomTest):
    ENV = SimEnv


@pyuvm.test()
class SimDirectedRawTest(DirectedRawTest):
    ENV = SimEnv
