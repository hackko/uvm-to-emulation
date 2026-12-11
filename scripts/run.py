#!/usr/bin/env python3
"""run.py -- compile the hardware, run ONE UVM test, print the verdict.

Examples
    python3 scripts/run.py sim random                     # simulation flavour, random test
    python3 scripts/run.py sim raw   --bug 1              # directed RAW test on the buggy DUT
    python3 scripts/run.py emu random --n 500 --seed 3    # emulation flavour (transactors)
    python3 scripts/run.py emu raw   --batch 4

`mode`  sim = testbench drives the pins            emu = software only sends/receives messages
`test`  random = constrained random                raw = directed read-after-write hazard test
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from cocotb_tools.runner import get_results, get_runner

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"

RTL_COMMON = ["rtl/mem_dev.sv", "rtl/sync_fifo.sv"]
RTL_EMU = ["rtl/xtor/req_driver_xtor.sv", "rtl/xtor/tracker_xtor.sv", "rtl/emu_top.sv"]

MODES = {
    "sim": dict(top="mem_dev", sources=RTL_COMMON, module="sim.test_sim",
                tests={"random": "SimRandomTest", "raw": "SimDirectedRawTest"}),
    "emu": dict(top="emu_top", sources=RTL_COMMON + RTL_EMU, module="emu.test_emu",
                tests={"random": "EmuRandomTest", "raw": "EmuDirectedRawTest"}),
}


def run_one(mode, test, bug=0, n=200, seed=1, batch=16, poll=32, pack_bug=0, quiet=True):
    """Build (cached) and run one test. Returns the results dict written by the UVM test."""
    cfg = MODES[mode]
    sim = get_runner("icarus")
    build_dir = BUILD / f"{mode}_bug{bug}" if not pack_bug else BUILD / f"{mode}_bug{bug}_pack{pack_bug}"
    params = {"INJECT_BUG": bug}
    if mode == "emu":
        params["INJECT_PACK_BUG"] = pack_bug
    sim.build(
        sources=[ROOT / s for s in cfg["sources"]],
        hdl_toplevel=cfg["top"],
        parameters=params,
        build_args=["-g2012"],
        timescale=("1ns", "1ps"),
        build_dir=build_dir,
        always=False,
        log_file=build_dir / "build.log",
    )
    tag = f"{mode}_{test}_bug{bug}_pk{pack_bug}_n{n}_s{seed}_b{batch}_p{poll}_i{os.environ.get('UVM_NO_INTENT', '0')}"
    res_json = BUILD / "results" / f"{tag}.json"
    res_json.parent.mkdir(parents=True, exist_ok=True)
    if res_json.exists():
        res_json.unlink()
    results_xml = BUILD / "results" / f"{tag}.xml"
    log_file = BUILD / "logs" / f"{tag}.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    env = {
        "UVM_N": str(n), "UVM_SEED": str(seed), "UVM_BATCH": str(batch), "UVM_POLL": str(poll),
        "UVM_RESULTS": str(res_json),
        "UVM_SETTLE": str(os.environ.get("UVM_SETTLE", "2")),
        "UVM_NO_INTENT": str(os.environ.get("UVM_NO_INTENT", "0")),
        "PYTHONPATH": str(ROOT),
    }
    sim.test(
        hdl_toplevel=cfg["top"],
        test_module=cfg["module"],
        testcase=cfg["tests"][test],
        build_dir=build_dir,
        timescale=("1ns", "1ps"),
        test_dir=ROOT,
        results_xml=results_xml,
        extra_env=env,
        log_file=log_file,
    )
    total, failed = get_results(results_xml)
    if not res_json.exists():
        raise RuntimeError(f"test produced no results file; see {log_file}")
    data = json.loads(res_json.read_text())
    data["cocotb_failed"] = failed
    data["bug"] = bug
    data["batch"] = batch
    data["poll"] = poll
    data["pack_bug"] = pack_bug
    data["log"] = str(log_file.relative_to(ROOT))
    return data


def verdict(d):
    return "PASS" if d["scoreboard"]["errors"] == 0 and d["finished"] and not d["cocotb_failed"] else "FAIL"


def print_result(d):
    sb, cov = d["scoreboard"], d["coverage"]
    print(f"  {d['mode']:3s} {d['test']:20s} bug={d['bug']} pack_bug={d['pack_bug']} n={d['n_items']:<4d} seed={d['seed']:<3d}"
          f" -> {verdict(d)}")
    print(f"      requests={sb['requests']} responses={sb['responses']} errors={sb['errors']}"
          f"  latency(min/avg/max)={sb['latency_min']}/{sb['latency_avg']}/{sb['latency_max']}")
    print(f"      coverage={cov['coverage_pct']}% ({cov['bins_hit']}/{cov['bins_total']} bins)"
          f"  hazard_hits={cov['hazard_hits']}  sync_points={d['sync_points']}")
    if sb["first_error"]:
        print(f"      first error: {sb['first_error']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("test", choices=["random", "raw"])
    ap.add_argument("--bug", type=int, default=0, choices=[0, 1], help="1 = inject the forwarding bug")
    ap.add_argument("--n", type=int, default=200, help="random transactions (random test)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--batch", type=int, default=16, help="messages per software->hardware crossing (emu)")
    ap.add_argument("--poll", type=int, default=32, help="cycles the hardware runs between software visits (emu)")
    ap.add_argument("--pack-bug", type=int, default=0, choices=[0, 1],
                    help="1 = inject a message-unpacking bug in the driver transactor (emu only)")
    a = ap.parse_args()
    d = run_one(a.mode, a.test, a.bug, a.n, a.seed, a.batch, a.poll, a.pack_bug)
    print_result(d)
    sys.exit(0 if verdict(d) == "PASS" else 1)


if __name__ == "__main__":
    main()
