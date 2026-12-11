// tracker_xtor.sv -- the TRANSACTOR that replaces the UVM *monitor* in emulation (a "tracker").
//
// It only LISTENS to the interface. In every cycle where something happens (a request is accepted
// and/or a response appears) it writes ONE fixed-width RECORD into a FIFO, stamped with a
// hardware cycle counter. Software drains the FIFO later, in big batches.
//
//   record[119:0] = { ts[31:0],
//                     req_fire, req_id[7:0], req_write, req_addr[3:0], req_wdata[31:0],
//                     resp_valid, resp_id[7:0], resp_write, resp_rdata[31:0] }
//
//   bit 119:88 ts          bit 87 req_fire     bit 86:79 req_id   bit 78 req_write
//   bit 77:74  req_addr    bit 73:42 req_wdata bit 41 resp_valid  bit 40:33 resp_id
//   bit 32     resp_write  bit 31:0 resp_rdata
//
// One record per cycle (instead of one FIFO per channel) keeps everything in time order, so
// software can never see a response before the request it belongs to.
module tracker_xtor (
  input  wire         clk,
  input  wire         rst_n,
  // snooped DUT pins (inputs only: the tracker never drives anything)
  input  wire         req_valid,
  input  wire         req_ready,
  input  wire         req_write,
  input  wire [3:0]   req_addr,
  input  wire [31:0]  req_wdata,
  input  wire [7:0]   req_id,
  input  wire         resp_valid,
  input  wire         resp_write,
  input  wire [31:0]  resp_rdata,
  input  wire [7:0]   resp_id,
  // software side: record FIFO
  output wire         rec_empty,
  output wire [8:0]   rec_level,     // how many records are waiting right now
  output wire [119:0] rec_data,
  input  wire         rec_pop,
  output wire         overflow
);

  // free-running cycle counter = the timestamp
  reg [31:0] cycle;
  always @(posedge clk) begin
    if (!rst_n) cycle <= 32'd0;
    else        cycle <= cycle + 32'd1;
  end

  wire req_fire = req_valid & req_ready;
  wire activity = req_fire | resp_valid;

  wire [119:0] record = {cycle,
                         req_fire,  req_id,  req_write,  req_addr, req_wdata,
                         resp_valid, resp_id, resp_write, resp_rdata};

  wire full;

  sync_fifo #(.WIDTH(120), .DEPTH_LOG2(8)) u_rec_fifo (
    .clk(clk), .rst_n(rst_n),
    .push(activity), .push_data(record), .full(full),
    .pop(rec_pop), .pop_data(rec_data), .empty(rec_empty), .level(rec_level),
    .overflow(overflow)
  );

endmodule
