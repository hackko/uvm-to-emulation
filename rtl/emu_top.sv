// emu_top.sv -- the "HDL top" of the emulation-style environment (the HARDWARE side).
//
//   software (HVL)  <--- messages / records --->  [ driver xtor ] -> [ mem_dev ] <- [ tracker xtor ]
//
// Everything that touches pins lives here: the DUT, the transactors, reset and clock.
//   * Reset: synthesizable counter (holds reset for 16 cycles).
//   * Clock: the `always #5` line below is a stand-in for the emulator's clock generator.
//     It is the ONLY non-synthesizable line in the hardware side, and only exists so that the
//     simulator used in this repo can play the role of the emulator.
module emu_top #(
  parameter INJECT_BUG      = 0,   // bug in the DUT
  parameter INJECT_PACK_BUG = 0    // bug in the driver transactor (message unpacking)
) (
  // message mailbox (software -> hardware)
  input  wire        msg_valid,
  input  wire [48:0] msg_data,
  output wire        msg_ready,
  // record FIFO (hardware -> software)
  output wire         rec_empty,
  output wire [8:0]   rec_level,
  output wire [119:0] rec_data,
  input  wire         rec_pop,
  // status
  output wire        busy,
  output wire        overflow,
  output wire        rst_done
);

  // ---- clock (stand-in for the emulator clock generator) ----
  reg clk;
  initial clk = 1'b0;
  always #5 clk = ~clk;

  // ---- reset sequencer (synthesizable) ----
  reg [4:0] rst_cnt;
  initial rst_cnt = 5'd0;
  always @(posedge clk) if (rst_cnt != 5'd16) rst_cnt <= rst_cnt + 5'd1;
  wire rst_n = (rst_cnt == 5'd16);
  assign rst_done = rst_n;

  // ---- DUT pins ----
  wire        req_valid, req_ready, req_write;
  wire [3:0]  req_addr;
  wire [31:0] req_wdata;
  wire [7:0]  req_id;
  wire        resp_valid, resp_write;
  wire [31:0] resp_rdata;
  wire [7:0]  resp_id;
  wire        ov_drv, ov_trk;

  req_driver_xtor #(.INJECT_PACK_BUG(INJECT_PACK_BUG)) u_drv (
    .clk(clk), .rst_n(rst_n),
    .msg_valid(msg_valid), .msg_data(msg_data), .msg_ready(msg_ready),
    .req_valid(req_valid), .req_ready(req_ready), .req_write(req_write),
    .req_addr(req_addr), .req_wdata(req_wdata), .req_id(req_id),
    .busy(busy), .overflow(ov_drv)
  );

  mem_dev #(.INJECT_BUG(INJECT_BUG)) u_dut (
    .clk(clk), .rst_n(rst_n),
    .req_valid(req_valid), .req_ready(req_ready), .req_write(req_write),
    .req_addr(req_addr), .req_wdata(req_wdata), .req_id(req_id),
    .resp_valid(resp_valid), .resp_write(resp_write),
    .resp_rdata(resp_rdata), .resp_id(resp_id)
  );

  tracker_xtor u_trk (
    .clk(clk), .rst_n(rst_n),
    .req_valid(req_valid), .req_ready(req_ready), .req_write(req_write),
    .req_addr(req_addr), .req_wdata(req_wdata), .req_id(req_id),
    .resp_valid(resp_valid), .resp_write(resp_write),
    .resp_rdata(resp_rdata), .resp_id(resp_id),
    .rec_empty(rec_empty), .rec_level(rec_level), .rec_data(rec_data), .rec_pop(rec_pop),
    .overflow(ov_trk)
  );

  assign overflow = ov_drv | ov_trk;

endmodule
