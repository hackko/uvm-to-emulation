// req_driver_xtor.sv -- the TRANSACTOR that replaces the UVM *driver* in emulation.
//
// In simulation the UVM driver is software that wiggles the pins cycle by cycle.
// In emulation that is too slow (the emulator would wait for software on every cycle), so the
// driver becomes this small hardware state machine. Software only sends it whole MESSAGES:
//
//   msg_data[48:0] = { gap[3:0], id[7:0], write, addr[3:0], wdata[31:0] }
//
//   gap = idle cycles to leave BEFORE presenting this request. The timing intent travels
//         inside the message, so software never has to count clock cycles.
//
// Flow: msg -> FIFO -> state machine -> drives the DUT request pins following valid/ready.
// Everything here is synthesizable (clocked registers, no delays, no classes).
module req_driver_xtor #(
  parameter INJECT_PACK_BUG = 0   // 1 = unpack two message fields in the wrong order (a typical integration bug)
) (
  input  wire        clk,
  input  wire        rst_n,
  // software side: message mailbox
  input  wire        msg_valid,
  input  wire [48:0] msg_data,
  output wire        msg_ready,
  // hardware side: DUT request pins
  output wire        req_valid,
  input  wire        req_ready,
  output wire        req_write,
  output wire [3:0]  req_addr,
  output wire [31:0] req_wdata,
  output wire [7:0]  req_id,
  // status
  output wire        busy,
  output wire        overflow
);

  // ---- message FIFO ----
  wire        f_full, f_empty;
  wire [6:0]  f_level;
  wire [48:0] f_head;
  reg         f_pop;

  sync_fifo #(.WIDTH(49), .DEPTH_LOG2(6)) u_msg_fifo (
    .clk(clk), .rst_n(rst_n),
    .push(msg_valid & ~f_full), .push_data(msg_data), .full(f_full),
    .pop(f_pop), .pop_data(f_head), .empty(f_empty), .level(f_level),
    .overflow(overflow)
  );
  assign msg_ready = ~f_full;

  // The message as the state machine sees it. With INJECT_PACK_BUG=1, bit 44 (id[7]) and bit 36
  // (write) are mixed up, as if hardware and software disagreed on the message layout.
  wire [48:0] msg_fields = (INJECT_PACK_BUG != 0)
      ? {f_head[48:45], f_head[43:36], f_head[44], f_head[35:0]}
      : f_head;

  // ---- state machine ----
  localparam S_IDLE = 2'd0, S_GAP = 2'd1, S_DRIVE = 2'd2;
  reg [1:0]  state;
  reg [3:0]  gap_left;
  reg        r_write;
  reg [3:0]  r_addr;
  reg [31:0] r_wdata;
  reg [7:0]  r_id;

  assign req_valid = (state == S_DRIVE);
  assign req_write = r_write;
  assign req_addr  = r_addr;
  assign req_wdata = r_wdata;
  assign req_id    = r_id;
  assign busy      = (state != S_IDLE) | ~f_empty;

  // We can take a new message when idle, or in the same cycle the current request is accepted
  // (that is what allows back-to-back requests, gap = 0).
  wire can_load = (state == S_IDLE) | ((state == S_DRIVE) & req_ready);

  always @(*) f_pop = can_load & ~f_empty;

  always @(posedge clk) begin
    if (!rst_n) begin
      state    <= S_IDLE;
      gap_left <= 4'd0;
      r_write  <= 1'b0;
      r_addr   <= 4'd0;
      r_wdata  <= 32'd0;
      r_id     <= 8'd0;
    end else begin
      case (state)
        S_GAP: begin
          if (gap_left <= 4'd1) state <= S_DRIVE;
          gap_left <= gap_left - 4'd1;
        end
        default: ; // S_IDLE / S_DRIVE handled below
      endcase

      if (can_load) begin
        if (!f_empty) begin
          {gap_left, r_id, r_write, r_addr, r_wdata} <= msg_fields;
          state <= (msg_fields[48:45] == 4'd0) ? S_DRIVE : S_GAP;
        end else begin
          state <= S_IDLE;
        end
      end
    end
  end

endmodule
