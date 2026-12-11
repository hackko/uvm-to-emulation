`timescale 1ns/1ps
module top (
  input  logic        clk, rst,
  input  logic        msg_valid,  input  logic [11:0] msg_data,  output logic msg_full,
  input  logic        rec_pop,    output logic [33:0] rec_data,
  output logic [6:0]  rec_level,  output logic overflow
);
  logic req_valid, req_ready, resp_valid;
  logic [7:0] req_data, resp_data;
  drv_xtor u_drv (.*);
  dut      u_dut (.*);
  mon_xtor u_mon (.*);
endmodule
