# uvm-to-emulation
#
#   make check         are the tools installed?
#   make lint          Verilator lint of the synthesizable RTL (DUT + transactors)
#   make unit          bit-layout check, no simulator needed (1 second)
#   make sim           UVM tests, SIMULATION flavour (testbench drives the pins)
#   make emu           same tests, EMULATION flavour (transactors + messages)
#   make test          lint + unit + sim + emu on the clean DUT: everything must PASS
#   make svcheck       compile (not simulate) sv_reference/ with slang; needs UVM_SRC=<uvm-core>/src
#   make bugs          same tests with bugs injected (DUT and transactor). All FAIL except the 40-transaction
#                      random run, which passes ON PURPOSE: it never reaches the bug (see docs/EXPERIMENTOS.md, E3)
#   make experiments   everything, and rewrite docs/EXPERIMENTOS.md with real numbers (~1 min)
#   make clean

PY ?= python3

.PHONY: check lint unit sim emu test bugs experiments svcheck tutorial clean

check:
	@for t in iverilog verilator $(PY); do printf "%-10s" $$t; (which $$t >/dev/null && echo ok) || echo "MISSING"; done
	@$(PY) -c "import cocotb, pyuvm; print('cocotb', cocotb.__version__, '| pyuvm', pyuvm.__version__)"

lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL --top-module mem_dev rtl/mem_dev.sv
	verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL --top-module req_driver_xtor rtl/sync_fifo.sv rtl/xtor/req_driver_xtor.sv
	verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL --top-module tracker_xtor rtl/sync_fifo.sv rtl/xtor/tracker_xtor.sv
	@echo "lint OK (emu_top.sv is not linted: it holds the stand-in clock generator)"

unit:
	$(PY) scripts/unit_packing.py

sim:
	$(PY) scripts/run.py sim random --n 200
	$(PY) scripts/run.py sim raw

emu:
	$(PY) scripts/run.py emu random --n 200
	$(PY) scripts/run.py emu raw

test: lint unit sim emu

tutorial:
	$(PY) tutorial/run_tutorial.py

svcheck:
	$(PY) scripts/check_sv_reference.py $(UVM_SRC)

bugs:
	-$(PY) scripts/run.py sim random --bug 1 --n 40
	-$(PY) scripts/run.py sim random --bug 1 --n 200
	-$(PY) scripts/run.py sim raw    --bug 1
	-$(PY) scripts/run.py emu raw    --bug 1
	-$(PY) scripts/run.py emu random --pack-bug 1

experiments:
	$(PY) scripts/experiments.py

clean:
	rm -rf build
