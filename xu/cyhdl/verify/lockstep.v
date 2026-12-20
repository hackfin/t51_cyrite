// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026, the powerdrive authors
// lockstep.v -- the Verilog unit (xu) and the generated one (xu_gen) with the same random inputs and their memories inside:
// all outputs are compared on every clock.  A bit that is x in the Verilog (a memory cell never written) is not compared.
`timescale 1ns / 1ps
module tb;
  parameter COMMON_HEX = "", RUN_AT_RESET = 1'b1, CLOCKS = 400000;
  reg clk = 0, rst = 1;
  always #5 clk = !clk;
  reg [15:0] rom_addr = 0, ram_addr = 0;  reg [7:0] ram_wdata = 0, sfr_wdata = 0, iram_addr = 0, iram_wdata = 0;  reg [6:0] sfr_addr = 0;
  reg ram_rd = 0, ram_wr = 0, movx_ri = 0, dptr_sel = 0, sfr_wr = 0, iram_wr = 0, irq0 = 0, irq1 = 0, irq2 = 0, irq4 = 0;
  reg [31:0] m_hrdata = 0, cfg_haddr = 0, cfg_hwdata = 0;  reg m_hready = 1, m_hresp = 0, cfg_hsel = 0, cfg_hwrite = 0;
  reg [1:0] cfg_htrans = 0;  reg [2:0] cfg_hsize = 2;  reg [3:0] cfg_hwstrb = 15;
  localparam W = 1+1+8+8+8+7+32+2+1+3+32+4+32+1+1+1;
  wire [W-1:0] a, b;
`define PORTS(o) \
    .clk(clk), .rst(rst), .rom_addr(rom_addr), .ram_addr(ram_addr), .ram_wdata(ram_wdata), .ram_rd(ram_rd), .ram_wr(ram_wr), \
    .movx_ri(movx_ri), .dptr_sel(dptr_sel), .sfr_addr(sfr_addr), .sfr_wr(sfr_wr), .sfr_wdata(sfr_wdata), .iram_wr(iram_wr), \
    .iram_addr(iram_addr), .iram_wdata(iram_wdata), .irq0(irq0), .irq1(irq1), .irq2(irq2), .irq4(irq4), .m_hrdata(m_hrdata), \
    .m_hready(m_hready), .m_hresp(m_hresp), .cfg_hsel(cfg_hsel), .cfg_haddr(cfg_haddr), .cfg_htrans(cfg_htrans), \
    .cfg_hwrite(cfg_hwrite), .cfg_hsize(cfg_hsize), .cfg_hwdata(cfg_hwdata), .cfg_hwstrb(cfg_hwstrb), .cfg_hready(a[2]), \
    .cpu_rst(o[W-1]), .cpu_ready(o[W-2]), .rom_data(o[W-3 -: 8]), .ram_rdata(o[W-11 -: 8]), .sfr_rdata(o[W-19 -: 8]), \
    .int_trig(o[W-27 -: 7]), .m_haddr(o[W-34 -: 32]), .m_htrans(o[W-66 -: 2]), .m_hwrite(o[W-68]), .m_hsize(o[W-69 -: 3]), \
    .m_hwdata(o[W-72 -: 32]), .m_hwstrb(o[W-104 -: 4]), .cfg_hrdata(o[34:3]), .cfg_hreadyout(o[2]), .cfg_hresp(o[1]), .halted(o[0])
  xu #(.COMMON_HEX(COMMON_HEX), .RUN_AT_RESET(RUN_AT_RESET)) u_ref (`PORTS(a));
  xu_gen u_gen (`PORTS(b));
  wire ready = a[W-2];  wire [1:0] htrans = a[W-66 -: 2];
  integer seed = 1, n = 0, bad = 0, known = 0, nbus = 0, nmiss = 0, nmovx = 0, ncmd = 0, ncfg = 0, nrun = 0, nerr = 0, i, r;
  reg [6:0] adr [0:40];  reg [14:0] loading = 0;                   // the code word the control port loads
  initial begin
    for (i = 0; i < 41; i = i + 1) adr[i] = 0;
    adr[0] = 7'h0F; for (i = 1; i < 8; i = i + 1) adr[i] = 7'h10 + i; for (i = 8; i < 12; i = i + 1) adr[i] = 7'h20 + i - 8;
    adr[12] = 7'h28; adr[13] = 7'h29; for (i = 14; i < 20; i = i + 1) adr[i] = 7'h31 + i - 14;
    adr[20] = 7'h40; adr[21] = 7'h41; adr[22] = 7'h42; adr[23] = 7'h58; for (i = 24; i < 32; i = i + 1) adr[i] = 7'h61 + i - 24;
    for (i = 32; i < 36; i = i + 1) adr[i] = 7'h71 + i - 32;  adr[36] = 7'h78;  adr[37] = 7'h67;  adr[38] = 7'h67;  adr[39] = 7'h67;
  end
  function integer rnd(input integer m);  rnd = $unsigned($random(seed)) % m;  endfunction
  always @(negedge clk) begin
    n = n + 1;
    if (n > 3) begin
      for (i = 0; i < W; i = i + 1) if (a[i] !== 1'bx) begin
        known = known + 1;
        if (a[i] !== b[i]) begin bad = bad + 1;  if (bad < 10) $display("clock %0d: output bit %0d is %b, expected %b", n, i, b[i], a[i]); end
      end
      nbus = nbus + (htrans[1] & m_hready);  nerr = nerr + (a[1] & a[2]);  nrun = nrun + ready;
    end
    rst <= n < 3 || rnd(20000) == 0;
    // the CPU's side: inputs hold while it waits, as the T51's do
    if (ready !== 1'b0 || rnd(50) == 0) begin
      r = rnd(8);
      rom_addr <= r == 0 ? $random(seed) : r < 4 ? 16'h8000 | (rnd(4) << 12) | rnd(64) : r == 4 ? rnd(80) : r == 5 ? loading + rnd(4) : rom_addr + 1;
      nmiss = nmiss + (r > 0 && r < 4);
      ram_addr <= rnd(3) ? (rnd(16) << 12) | rnd(8) : $random(seed);  ram_wdata <= $random(seed);
      r = rnd(8);  ram_rd <= r == 0;  ram_wr <= r == 1;  nmovx = nmovx + (r < 2);
      movx_ri <= rnd(3) == 0;  dptr_sel <= rnd(3) == 0;
      sfr_addr <= rnd(8) ? adr[rnd(40)] : $random(seed);  sfr_wr <= rnd(3) == 0;
      sfr_wdata <= rnd(2) ? $random(seed) : 1 << rnd(8);
      if (sfr_wr && sfr_addr == 7'h67) ncmd = ncmd + 1;
      if ((sfr_addr >= 7'h32 && sfr_addr <= 7'h36) && rnd(4)) sfr_wdata <= rnd(2);           // small segments often
    end
    if (a[W-1] === 1'b1 && rnd(2)) rom_addr <= loading + rnd(4);       // CPU in reset: read where the loader writes
    iram_wr <= rnd(3) == 0;  iram_addr <= rnd(32);  iram_wdata <= $random(seed);
    if (rnd(100) == 0) {irq0, irq1, irq2, irq4} <= $random(seed);
    m_hready <= rnd(3) != 0;  m_hrdata <= $random(seed);  m_hresp <= rnd(40) == 0;
    // the control port: an address phase may change only while the bus is ready
    if (a[2] !== 1'b0) begin
      cfg_hwdata <= rnd(2) ? $random(seed) : {31'd0, 1'b1} << rnd(6);
      cfg_hsel <= rnd(3) == 0;  cfg_htrans <= rnd(4) ? 2 : $random(seed);  cfg_hwrite <= rnd(2);  cfg_hsize <= rnd(6) ? 2 : rnd(2);  cfg_hwstrb <= rnd(4) ? 15 : $random(seed);
      r = rnd(10);
      cfg_haddr <= r < 4 ? rnd(16) * 4 : r == 4 ? 32'h4 : r == 5 ? 32'h100 + rnd(32) : r < 8 ? 32'h10000 + rnd(32) : r == 8 ? 32'h8000 + rnd(64) : $random(seed);
      if (cfg_hwrite && cfg_hsel && cfg_haddr[16:0] == 17'h4) cfg_hwdata <= rnd(6) ? 1 : $random(seed);    // CTRL: mostly RUN
      if (cfg_hsel && cfg_htrans[1]) ncfg = ncfg + 1;
      if (cfg_hsel && cfg_hwrite && cfg_haddr[16:15] == 1) loading <= cfg_haddr[14:0] & ~15'd3;
    end
    if (n == CLOCKS) begin
      $display("%s: %0d clocks, %0d known output bits compared, %0d differ; CPU ready %0d clocks, %0d bus transfers, %0d MOVX, %0d commands, %0d control port accesses (%0d refused)",
               bad ? "FAIL" : "PASS", n, known, bad, nrun, nbus, nmovx, ncmd, ncfg, nerr);
      $finish;
    end
  end
endmodule
