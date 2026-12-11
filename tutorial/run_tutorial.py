"""Compila el ejemplo mínimo con Icarus y corre la prueba:  python3 tutorial/run_tutorial.py [N] [SEED]"""
import os, sys
from pathlib import Path
from cocotb_tools.runner import get_results, get_runner

HERE = Path(__file__).resolve().parent
build = HERE.parent / "build" / "tutorial"
sim = get_runner("icarus")
sim.build(sources=[HERE / f for f in ("dut.sv", "drv_xtor.sv", "mon_xtor.sv", "top.sv")],
          hdl_toplevel="top", build_args=["-g2012"], timescale=("1ns", "1ps"),
          build_dir=build, always=True)
xml = sim.test(hdl_toplevel="top", test_module="test_tutorial", build_dir=build,
               timescale=("1ns", "1ps"), test_dir=HERE, results_xml=build / "results.xml",
               extra_env={"N": sys.argv[1] if len(sys.argv) > 1 else "20",
                          "SEED": sys.argv[2] if len(sys.argv) > 2 else "1",
                          "PYTHONPATH": str(HERE)})
total, failed = get_results(xml)
print("TUTORIAL:", "PASS" if not failed else "FAIL")
sys.exit(1 if failed else 0)
