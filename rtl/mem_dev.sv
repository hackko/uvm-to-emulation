// mem_dev.sv  --  DUT (Device Under Test): a tiny memory with a request/response interface.
//
// It plays the role of "a load/store unit in miniature":
//   * 16 words of 32 bits.
//   * Request channel (valid/ready handshake): write or read, address, data, id.
//   * Response channel: one response per request, in order, 2 cycles after the request is accepted.
//   * The `ready` signal goes low at random (internal LFSR) -> "backpressure", so the testbench
//     must really respect the handshake.
//
// Hazard to know about (this is what the experiments hunt):
//   A write commits to memory one cycle AFTER it is accepted. A read accepted in the very next
//   cycle to the SAME address would see the old value, so the design "forwards" the pending write
//   data to the read (store-to-load forwarding, the same idea as in a real load/store pipeline).
//   INJECT_BUG=1 removes that forwarding -> a bug that only shows up for
//   "write X, then read X in the next cycle".
//
// This file is plain, synthesizable RTL (no #delays, no classes): it can go to a simulator
// or to an emulator unchanged.
module mem_dev #(
  parameter INJECT_BUG = 0
) (
  input  wire        clk,
  input  wire        rst_n,
  // request channel
  input  wire        req_valid,
  output wire        req_ready,
  input  wire        req_write,
  input  wire [3:0]  req_addr,
  input  wire [31:0] req_wdata,
  input  wire [7:0]  req_id,
  // response channel
  output reg         resp_valid,
  output reg         resp_write,
  output reg  [31:0] resp_rdata,
  output reg  [7:0]  resp_id
);

  // ---------------- random backpressure ----------------
  reg [7:0] lfsr;
  always @(posedge clk) begin
    if (!rst_n) lfsr <= 8'hA5;
    else        lfsr <= {lfsr[6:0], lfsr[7] ^ lfsr[5] ^ lfsr[4] ^ lfsr[3]};
  end
  assign req_ready = rst_n & (lfsr[1:0] != 2'b00);   // ready 75% of the cycles

  wire accept = req_valid & req_ready;

  // ---------------- storage ----------------
  reg [31:0] mem [0:15];
  integer i;

  // stage 1 = the request accepted in the previous cycle
  reg        s1_valid;
  reg        s1_write;
  reg [3:0]  s1_addr;
  reg [31:0] s1_wdata;
  reg [7:0]  s1_id;
  reg [31:0] s1_rdata;

  // value a read would see right now
  wire        fwd_hit   = s1_valid & s1_write & (s1_addr == req_addr);
  wire [31:0] rd_value  = (fwd_hit && (INJECT_BUG == 0)) ? s1_wdata : mem[req_addr];

  always @(posedge clk) begin
    if (!rst_n) begin
      for (i = 0; i < 16; i = i + 1) mem[i] <= 32'd0;
      s1_valid   <= 1'b0;
      s1_write   <= 1'b0;
      s1_addr    <= 4'd0;
      s1_wdata   <= 32'd0;
      s1_id      <= 8'd0;
      s1_rdata   <= 32'd0;
      resp_valid <= 1'b0;
      resp_write <= 1'b0;
      resp_rdata <= 32'd0;
      resp_id    <= 8'd0;
    end else begin
      // commit the write that was accepted last cycle
      if (s1_valid && s1_write) mem[s1_addr] <= s1_wdata;

      // capture the request accepted this cycle
      s1_valid <= accept;
      s1_write <= req_write;
      s1_addr  <= req_addr;
      s1_wdata <= req_wdata;
      s1_id    <= req_id;
      s1_rdata <= req_write ? 32'd0 : rd_value;

      // response register = stage 1 delayed one more cycle
      resp_valid <= s1_valid;
      resp_write <= s1_write;
      resp_rdata <= s1_rdata;
      resp_id    <= s1_id;
    end
  end

endmodule
