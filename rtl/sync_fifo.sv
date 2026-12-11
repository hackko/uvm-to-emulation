// sync_fifo.sv -- small synchronous FIFO, "first-word fall-through" (pop_data always shows the head).
// Used by the transactors as a buffer between hardware (fast) and software (slow).
// `overflow` is sticky: if it ever goes to 1, records were lost and the test must not be trusted.
module sync_fifo #(
  parameter WIDTH      = 32,
  parameter DEPTH_LOG2 = 4
) (
  input  wire             clk,
  input  wire             rst_n,
  input  wire             push,
  input  wire [WIDTH-1:0] push_data,
  output wire             full,
  input  wire             pop,
  output wire [WIDTH-1:0] pop_data,
  output wire             empty,
  output wire [DEPTH_LOG2:0] level,     // how many entries are waiting
  output reg              overflow
);
  localparam DEPTH = (1 << DEPTH_LOG2);

  reg [WIDTH-1:0]      mem [0:DEPTH-1];
  reg [DEPTH_LOG2:0]   wr_ptr;
  reg [DEPTH_LOG2:0]   rd_ptr;
  wire [DEPTH_LOG2:0]  count = wr_ptr - rd_ptr;

  assign level    = count;
  assign full     = (count == DEPTH);
  assign empty    = (count == 0);
  assign pop_data = mem[rd_ptr[DEPTH_LOG2-1:0]];

  always @(posedge clk) begin
    if (!rst_n) begin
      wr_ptr   <= 0;
      rd_ptr   <= 0;
      overflow <= 1'b0;
    end else begin
      if (push) begin
        if (full) overflow <= 1'b1;
        else begin
          mem[wr_ptr[DEPTH_LOG2-1:0]] <= push_data;
          wr_ptr <= wr_ptr + 1'b1;
        end
      end
      if (pop && !empty) rd_ptr <= rd_ptr + 1'b1;
    end
  end
endmodule
