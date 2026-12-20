// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026, the powerdrive authors
// wrap.v -- the generated unit under the name, with the parameters and the ports of the Verilog one, for its example system.
// The parameters have no effect: the unit was generated with the values of the run.
module xu #(
  parameter [31:0] DDR_BASE = 0, CODE_BASE = 0, parameter RUN_AT_RESET = 1'b1, parameter COMMON_HEX = ""
) (
  input  wire clk, rst, output wire cpu_rst, cpu_ready, input wire [15:0] rom_addr, output wire [7:0] rom_data,
  input  wire [15:0] ram_addr, output wire [7:0] ram_rdata, input wire [7:0] ram_wdata, input wire ram_rd, ram_wr, movx_ri, dptr_sel,
  input  wire [6:0] sfr_addr, input wire sfr_wr, input wire [7:0] sfr_wdata, output wire [7:0] sfr_rdata,
  input  wire iram_wr, input wire [7:0] iram_addr, iram_wdata, output wire [6:0] int_trig, input wire irq0, irq1, irq2, irq4,
  output wire [31:0] m_haddr, output wire [1:0] m_htrans, output wire m_hwrite, output wire [2:0] m_hsize,
  output wire [31:0] m_hwdata, output wire [3:0] m_hwstrb, input wire [31:0] m_hrdata, input wire m_hready, m_hresp,
  input  wire cfg_hsel, input wire [31:0] cfg_haddr, input wire [1:0] cfg_htrans, input wire cfg_hwrite, input wire [2:0] cfg_hsize,
  input  wire [31:0] cfg_hwdata, input wire [3:0] cfg_hwstrb, input wire cfg_hready,
  output wire [31:0] cfg_hrdata, output wire cfg_hreadyout, cfg_hresp, halted
);
  xu_gen u (.*);
endmodule
