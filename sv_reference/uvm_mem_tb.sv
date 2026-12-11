// =====================================================================================
// uvm_mem_tb.sv -- the SAME testbench as common/ + sim/, written in SystemVerilog UVM.
//
//   STATUS:  compiled, NOT simulated.
//   * It was parsed and elaborated with slang 12.2.0 (a SystemVerilog compiler) together with the
//     official Accellera UVM sources (uvm-core, commit 78c0654), with 0 errors. Reproduce with
//     `python3 scripts/check_sv_reference.py <path-to-uvm-core>/src`.
//   * It was never SIMULATED: UVM simulation needs Questa, VCS or Xcelium, and none is available
//     here. So its behaviour (not its syntax) is unverified. The runnable, tested version of
//     everything below is the pyuvm code in common/ and sim/.
//
//   Compile order (typical):   rtl/mem_dev.sv  then  this file,  top = tb_top,  +UVM_TESTNAME=random_test
//
//   Mapping pyuvm -> SystemVerilog (see sv_reference/README.md for the full table):
//     MemTxn / uvm_sequence_item ........... class mem_txn
//     RandomSeq ............................ class random_seq
//     PinDriver / PinMonitor ............... class mem_driver / mem_monitor
//     MemScoreboard ........................ class mem_scoreboard
//     MemCoverage .......................... class mem_cov (a real covergroup)
//     ConfigDB ............................. uvm_config_db#(virtual mem_if)
// =====================================================================================

`include "uvm_macros.svh"

// ---------------------------------------------------------------- interface (the pins)
interface mem_if (input logic clk);
  logic        rst_n;
  logic        req_valid, req_ready, req_write;
  logic [3:0]  req_addr;
  logic [31:0] req_wdata;
  logic [7:0]  req_id;
  logic        resp_valid, resp_write;
  logic [31:0] resp_rdata;
  logic [7:0]  resp_id;

  // Clocking blocks avoid races between the testbench and the design:
  // outputs are driven slightly after the edge, inputs are sampled just before it.
  clocking drv_cb @(posedge clk);
    default input #1step output #1;
    output req_valid, req_write, req_addr, req_wdata, req_id;
    input  req_ready;
  endclocking

  clocking mon_cb @(posedge clk);
    default input #1step;
    input rst_n, req_valid, req_ready, req_write, req_addr, req_wdata, req_id,
          resp_valid, resp_write, resp_rdata, resp_id;
  endclocking
endinterface


package mem_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  typedef enum bit {EV_REQ = 1'b0, EV_RESP = 1'b1} ev_kind_e;

  // -------------------------------------------------------------- transaction
  class mem_txn extends uvm_sequence_item;
    `uvm_object_utils(mem_txn)
    rand bit        write;
    rand bit [3:0]  addr;
    rand bit [31:0] wdata;
    rand bit [3:0]  gap;
    bit [7:0]       tid;

    // "constrained random": mostly back-to-back (gap 0), sometimes longer pauses
    constraint c_gap { gap dist {0 := 70, [1:3] := 25, [4:12] := 5}; }

    function new(string name = "mem_txn");
      super.new(name);
    endfunction

    function string convert2string();
      return $sformatf("%s id=%0d addr=%0d data=0x%08h gap=%0d",
                       write ? "WR" : "RD", tid, addr, wdata, gap);
    endfunction
  endclass

  // What a monitor observes (one request accepted or one response seen)
  class mem_event extends uvm_object;
    `uvm_object_utils(mem_event)
    ev_kind_e    kind;
    int unsigned ts;
    bit [7:0]    tid;
    bit          write;
    bit [3:0]    addr;
    bit [31:0]   data;
    function new(string name = "mem_event");
      super.new(name);
    endfunction
  endclass

  // -------------------------------------------------------------- sequence
  class random_seq extends uvm_sequence #(mem_txn);
    `uvm_object_utils(random_seq)
    int unsigned n = 200;

    function new(string name = "random_seq");
      super.new(name);
    endfunction

    task body();
      for (int i = 0; i < n; i++) begin
        mem_txn t = mem_txn::type_id::create($sformatf("t%0d", i));
        start_item(t);                                   // ask the sequencer
        if (!t.randomize()) `uvm_fatal("RAND", "randomize() failed")
        t.tid = i % 256;
        finish_item(t);                                  // hand it to the driver
      end
    endtask
  endclass

  // -------------------------------------------------------------- driver (touches pins)
  class mem_driver extends uvm_driver #(mem_txn);
    `uvm_component_utils(mem_driver)
    virtual mem_if vif;
    uvm_analysis_port #(mem_txn) intent_ap;              // what we were asked to send

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      intent_ap = new("intent_ap", this);
      if (!uvm_config_db#(virtual mem_if)::get(this, "", "vif", vif))
        `uvm_fatal("NOVIF", "virtual interface not set for mem_driver")
    endfunction

    task run_phase(uvm_phase phase);
      vif.drv_cb.req_valid <= 1'b0;
      forever begin
        seq_item_port.get_next_item(req);
        intent_ap.write(req);
        repeat (req.gap) @(vif.drv_cb);                  // idle cycles, one clock edge at a time
        vif.drv_cb.req_write <= req.write;
        vif.drv_cb.req_addr  <= req.addr;
        vif.drv_cb.req_wdata <= req.wdata;
        vif.drv_cb.req_id    <= req.tid;
        vif.drv_cb.req_valid <= 1'b1;
        @(vif.drv_cb);
        while (!vif.drv_cb.req_ready) @(vif.drv_cb);     // hold the request until the DUT is ready
        vif.drv_cb.req_valid <= 1'b0;
        seq_item_port.item_done();
      end
    endtask
  endclass

  // -------------------------------------------------------------- monitor (reads pins)
  class mem_monitor extends uvm_monitor;
    `uvm_component_utils(mem_monitor)
    virtual mem_if vif;
    uvm_analysis_port #(mem_event) ap;
    int unsigned cycles;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      ap = new("ap", this);
      if (!uvm_config_db#(virtual mem_if)::get(this, "", "vif", vif))
        `uvm_fatal("NOVIF", "virtual interface not set for mem_monitor")
    endfunction

    task run_phase(uvm_phase phase);
      forever begin
        @(vif.mon_cb);
        if (vif.mon_cb.rst_n === 1'b1) begin
          mem_event e;
          cycles++;
          if (vif.mon_cb.req_valid && vif.mon_cb.req_ready) begin
            e = mem_event::type_id::create("req_ev");
            e.kind = EV_REQ;   e.ts = cycles;
            e.tid  = vif.mon_cb.req_id;    e.write = vif.mon_cb.req_write;
            e.addr = vif.mon_cb.req_addr;  e.data  = vif.mon_cb.req_wdata;
            ap.write(e);
          end
          if (vif.mon_cb.resp_valid === 1'b1) begin
            e = mem_event::type_id::create("resp_ev");
            e.kind = EV_RESP;  e.ts = cycles;
            e.tid  = vif.mon_cb.resp_id;   e.write = vif.mon_cb.resp_write;
            e.addr = '0;                   e.data  = vif.mon_cb.resp_rdata;
            ap.write(e);
          end
        end
      end
    endtask
  endclass

  // -------------------------------------------------------------- agent
  class mem_agent extends uvm_agent;
    `uvm_component_utils(mem_agent)
    uvm_sequencer #(mem_txn) seqr;
    mem_driver               driver;
    mem_monitor              monitor;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      seqr    = uvm_sequencer #(mem_txn)::type_id::create("seqr", this);
      driver  = mem_driver ::type_id::create("driver",  this);
      monitor = mem_monitor::type_id::create("monitor", this);
    endfunction

    function void connect_phase(uvm_phase phase);
      driver.seq_item_port.connect(seqr.seq_item_export);
    endfunction
  endclass

  // -------------------------------------------------------------- scoreboard (the judge)
  `uvm_analysis_imp_decl(_intent)

  class mem_scoreboard extends uvm_scoreboard;
    `uvm_component_utils(mem_scoreboard)
    uvm_analysis_imp         #(mem_event, mem_scoreboard) obs_export;      // from the monitor
    uvm_analysis_imp_intent  #(mem_txn,   mem_scoreboard) intent_export;   // from the driver

    bit [31:0]   ref_mem [16];                  // reference model: memory starts at zero
    mem_event    pend_req [int];                // id -> request
    bit [31:0]   pend_exp [int];                // id -> expected read data
    mem_txn      intent_q [$];
    int unsigned n_req, n_resp, n_err;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      obs_export    = new("obs_export", this);
      intent_export = new("intent_export", this);
      foreach (ref_mem[i]) ref_mem[i] = 32'h0;
    endfunction

    function void write_intent(mem_txn t);
      intent_q.push_back(t);
    endfunction

    function void write(mem_event e);
      if (e.kind == EV_REQ) begin
        mem_txn want;
        n_req++;
        if (intent_q.size() == 0) begin
          `uvm_error("INTENT", "observed a request nobody asked for") n_err++;
        end else begin
          want = intent_q.pop_front();
          if (want.tid != e.tid || want.write != e.write || want.addr != e.addr ||
              (want.write && want.wdata != e.data)) begin
            `uvm_error("INTENT", $sformatf("DRIVER/TRANSACTOR MISMATCH: asked [%s]", want.convert2string()))
            n_err++;
          end
        end
        if (e.write) begin ref_mem[e.addr] = e.data; pend_exp[e.tid] = '0; end
        else         pend_exp[e.tid] = ref_mem[e.addr];
        pend_req[e.tid] = e;
      end else begin
        n_resp++;
        if (!pend_req.exists(e.tid)) begin
          `uvm_error("SB", $sformatf("response for unknown id %0d", e.tid)) n_err++;
        end else begin
          if (e.data !== pend_exp[e.tid]) begin
            `uvm_error("SB", $sformatf("DATA MISMATCH id %0d: expected 0x%08h, DUT returned 0x%08h",
                                       e.tid, pend_exp[e.tid], e.data))
            n_err++;
          end
          pend_req.delete(e.tid);
          pend_exp.delete(e.tid);
        end
      end
    endfunction

    function void check_phase(uvm_phase phase);
      if (pend_req.size() != 0)
        `uvm_error("SB", $sformatf("%0d request(s) never got a response", pend_req.size()))
    endfunction
  endclass

  // -------------------------------------------------------------- functional coverage
  class mem_cov extends uvm_subscriber #(mem_event);
    `uvm_component_utils(mem_cov)
    mem_event ev, prev;
    bit       raw_b2b;                           // read right after a write to the same address

    covergroup cg;
      cp_kind : coverpoint ev.write { bins read = {0}; bins write = {1}; }
      cp_addr : coverpoint ev.addr;
      cx_kind_addr : cross cp_kind, cp_addr;
      cp_raw  : coverpoint raw_b2b { bins hazard = {1}; }
    endgroup

    function new(string name, uvm_component parent);
      super.new(name, parent);
      cg = new();
    endfunction

    function void write(mem_event t);
      if (t.kind != EV_REQ) return;
      ev = t;
      raw_b2b = (prev != null) && prev.write && !t.write && (prev.addr == t.addr) && (t.ts - prev.ts == 1);
      cg.sample();
      prev = t;
    endfunction
  endclass

  // -------------------------------------------------------------- env and test
  class mem_env extends uvm_env;
    `uvm_component_utils(mem_env)
    mem_agent      agent;
    mem_scoreboard sb;
    mem_cov        cov;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      agent = mem_agent     ::type_id::create("agent", this);
      sb    = mem_scoreboard::type_id::create("sb",    this);
      cov   = mem_cov       ::type_id::create("cov",   this);
    endfunction

    function void connect_phase(uvm_phase phase);
      agent.driver.intent_ap.connect(sb.intent_export);
      agent.monitor.ap.connect(sb.obs_export);
      agent.monitor.ap.connect(cov.analysis_export);
    endfunction
  endclass

  class random_test extends uvm_test;
    `uvm_component_utils(random_test)
    mem_env env;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      env = mem_env::type_id::create("env", this);
    endfunction

    task run_phase(uvm_phase phase);
      random_seq seq = random_seq::type_id::create("seq");
      phase.raise_objection(this);                       // "do not end the test yet"
      seq.n = 200;
      seq.start(env.agent.seqr);
      // wait until every request got its response (with a timeout)
      fork
        wait (env.sb.n_resp >= seq.n);
        begin #(100_000ns); `uvm_error("TIMEOUT", "responses missing") end
      join_any
      disable fork;
      phase.drop_objection(this);
    endtask

    function void report_phase(uvm_phase phase);
      `uvm_info("RESULT", $sformatf("%0d requests, %0d responses, %0d error(s)",
                                    env.sb.n_req, env.sb.n_resp, env.sb.n_err), UVM_NONE)
    endfunction
  endclass
endpackage


// ---------------------------------------------------------------- top (design + testbench)
module tb_top;
  import uvm_pkg::*;
  import mem_pkg::*;

  logic clk = 1'b0;
  always #5 clk = ~clk;

  mem_if vif (clk);

  mem_dev #(.INJECT_BUG(0)) dut (
    .clk(clk), .rst_n(vif.rst_n),
    .req_valid(vif.req_valid), .req_ready(vif.req_ready), .req_write(vif.req_write),
    .req_addr(vif.req_addr),   .req_wdata(vif.req_wdata), .req_id(vif.req_id),
    .resp_valid(vif.resp_valid), .resp_write(vif.resp_write),
    .resp_rdata(vif.resp_rdata), .resp_id(vif.resp_id)
  );

  initial begin
    vif.rst_n     = 1'b0;
    vif.req_valid = 1'b0;
    repeat (5) @(posedge clk);
    vif.rst_n = 1'b1;
    repeat (2) @(posedge clk);
    uvm_config_db#(virtual mem_if)::set(null, "*", "vif", vif);
    run_test();                                          // test name comes from +UVM_TESTNAME
  end
endmodule
