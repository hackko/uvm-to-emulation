#!/usr/bin/env python3
"""check_sv_reference.py -- compile (NOT simulate) sv_reference/uvm_mem_tb.sv against the official UVM sources.

It uses slang (a SystemVerilog compiler, via the `pyslang` package). It parses and elaborates the
testbench together with the real UVM library, so it catches syntax errors, undeclared names and type
errors. It does NOT run a simulation: that needs Questa, VCS or Xcelium.

    pip install pyslang
    git clone --depth 1 https://github.com/accellera-official/uvm-core.git
    python3 scripts/check_sv_reference.py ./uvm-core/src        # or: make svcheck UVM_SRC=./uvm-core/src

Exit code 0 = no errors. (A warning inside uvm_config_db_implementation.svh, about the escape
sequence '\\.', comes from the UVM library itself, not from this repo.)
"""
import sys
from pathlib import Path

from pyslang import driver

ROOT = Path(__file__).resolve().parents[1]


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    uvm_src = Path(sys.argv[1]).resolve()
    if not (uvm_src / "uvm_pkg.sv").exists():
        print(f"{uvm_src}/uvm_pkg.sv not found: pass the 'src' folder of the Accellera uvm-core repository")
        sys.exit(2)
    d = driver.Driver()
    d.addStandardArgs()
    args = (f"slang -I {uvm_src} -DUVM_NO_DPI --top tb_top {uvm_src}/uvm_pkg.sv "
            f"{ROOT}/rtl/mem_dev.sv {ROOT}/sv_reference/uvm_mem_tb.sv")
    if not (d.parseCommandLine(args) and d.processOptions() and d.parseAllSources()):
        print("slang could not parse the sources")
        sys.exit(1)
    comp = d.createCompilation()
    d.reportCompilation(comp, False)
    errors = [x for x in comp.getAllDiagnostics() if x.isError()]
    print(f"\n{len(errors)} error(s)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
