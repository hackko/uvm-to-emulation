// TRANSACTOR DE ENTRADA (reemplaza al driver UVM).
// Mensaje de software: {gap[3:0], data[7:0]}  (12 bits, ancho fijo)
//   gap  = cuántos ciclos esperar ANTES de presentar el dato
//   data = el byte a enviar
module drv_xtor (
  input  logic        clk, rst,
  // lado software: "empuja un mensaje"
  input  logic        msg_valid,
  input  logic [11:0] msg_data,
  output logic        msg_full,
  // lado DUT: protocolo valid/ready
  output logic        req_valid,
  input  logic        req_ready,
  output logic [7:0]  req_data
);
  // --- FIFO de 16 mensajes ---
  logic [11:0] mem [16];
  logic [3:0]  wr, rd;
  logic [4:0]  count;
  assign msg_full = (count == 5'd16);
  wire push = msg_valid && !msg_full;
  logic pop;

  // --- FSM ---
  typedef enum logic [1:0] {IDLE, GAP, DRIVE} state_t;
  state_t state;
  logic [3:0] gap_left;

  always_ff @(posedge clk) begin
    if (rst) begin
      wr <= 0; rd <= 0; count <= 0; state <= IDLE;
      req_valid <= 0; req_data <= 0; gap_left <= 0;
    end else begin
      pop = 0;
      if (push) begin mem[wr] <= msg_data; wr <= wr + 1; end
      case (state)
        IDLE: if (count != 0) begin
          pop = 1;
          req_data <= mem[rd][7:0];
          gap_left <= mem[rd][11:8];
          rd <= rd + 1;
          if (mem[rd][11:8] == 0) begin req_valid <= 1; state <= DRIVE; end
          else state <= GAP;
        end
        GAP: begin
          if (gap_left == 1) begin req_valid <= 1; state <= DRIVE; end
          gap_left <= gap_left - 1;
        end
        DRIVE: if (req_ready) begin req_valid <= 0; state <= IDLE; end
      endcase
      count <= count + (push ? 1 : 0) - (pop ? 1 : 0);
    end
  end
endmodule
