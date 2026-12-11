// TRANSACTOR DE SALIDA / "TRACKER" (reemplaza al monitor UVM).
// Guarda un registro por cada ciclo con actividad:
//   {ts[15:0], req_fire, req_data[7:0], resp_valid, resp_data[7:0]}  = 34 bits
module mon_xtor (
  input  logic        clk, rst,
  input  logic        req_valid, req_ready,
  input  logic [7:0]  req_data,
  input  logic        resp_valid,
  input  logic [7:0]  resp_data,
  // lado software
  input  logic        rec_pop,
  output logic [33:0] rec_data,
  output logic [6:0]  rec_level,
  output logic        overflow     // "sticky": una vez que se pone, se queda
);
  logic [15:0] ts;
  logic [33:0] mem [64];
  logic [5:0]  wr, rd;
  wire fire   = req_valid && req_ready;
  wire active = fire || resp_valid;
  wire push   = active && (rec_level != 7'd64);
  wire pop    = rec_pop && (rec_level != 0);
  assign rec_data = mem[rd];                 // lectura "FWFT": el dato ya está visible
  always_ff @(posedge clk) begin
    if (rst) begin ts <= 0; wr <= 0; rd <= 0; rec_level <= 0; overflow <= 0; end
    else begin
      ts <= ts + 1;
      if (active && rec_level == 7'd64) overflow <= 1;
      if (push) begin mem[wr] <= {ts, fire, req_data, resp_valid, resp_data}; wr <= wr + 1; end
      if (pop)  rd <= rd + 1;
      rec_level <= rec_level + (push ? 1 : 0) - (pop ? 1 : 0);
    end
  end
endmodule
