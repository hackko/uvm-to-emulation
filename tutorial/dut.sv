// Diseño de ejemplo: recibe un byte (valid/ready) y responde byte+1 un ciclo después.
// ready baja 1 de cada 4 ciclos, para que el transactor tenga que esperar (backpressure).
module dut (
  input  logic       clk, rst,
  input  logic       req_valid,
  output logic       req_ready,
  input  logic [7:0] req_data,
  output logic       resp_valid,
  output logic [7:0] resp_data
);
  logic [1:0] cnt;
  assign req_ready = (cnt != 2'd3);
  always_ff @(posedge clk) begin
    if (rst) begin cnt <= 0; resp_valid <= 0; resp_data <= 0; end
    else begin
      cnt <= cnt + 1;
      resp_valid <= req_valid && req_ready;
      resp_data  <= req_data + 8'd1;
    end
  end
endmodule
