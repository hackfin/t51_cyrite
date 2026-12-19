// system.v -- the smallest system: the T51 (../../verify/rtl/t51.v), the extension unit (../xu.v), and a test bench with a
// memory that answers after 0 to 3 wait states, a character port and an interrupt.  `make` runs demo.hex on it.
`timescale 1ns / 1ps
module system (
  input  wire        clk, rst, irq1,
  output wire [31:0] m_haddr, output wire [1:0] m_htrans, output wire m_hwrite, output wire [2:0] m_hsize,
  output wire [31:0] m_hwdata, output wire [3:0] m_hwstrb, input wire [31:0] m_hrdata, input wire m_hready,
  input  wire        cfg_hsel, input wire [31:0] cfg_haddr, input wire [1:0] cfg_htrans, input wire cfg_hwrite, input wire [31:0] cfg_hwdata,
  output wire [31:0] cfg_hrdata, output wire cfg_hready
);
  parameter COMMON_HEX = "demo_common.hex";
  parameter RUN_AT_RESET = 1'b1;
  parameter [31:0] DDR_BASE = 32'h8000_0000, CODE_BASE = 32'h8008_0000;
  wire cpu_rst, ready, ram_rd, ram_wr, sfr_wr, iram_wr, movx_ri, dptr_sel;
  wire [15:0] rom_addr, ram_addr;
  wire [7:0] rom_data, ram_rdata, ram_wdata, sfr_wdata, sfr_rdata, iram_addr, iram_wdata;
  wire [6:0] sfr_addr, int_trig;
  t51_core_8_1 cpu (
    .clk(clk), .rst(cpu_rst), .ready(ready), .rom_addr(rom_addr), .rom_data(rom_data),
    .ram_addr(ram_addr), .ram_rdata(ram_rdata), .ram_wdata(ram_wdata), .ram_cycle(), .ram_rd(ram_rd), .ram_wr(ram_wr),
    .int_trig(int_trig), .int_acc(), .sfr_rd_rmw(), .sfr_wr(sfr_wr), .sfr_addr(sfr_addr), .sfr_wdata(sfr_wdata), .sfr_rdata_in(sfr_rdata),
    .iram_wr(iram_wr), .iram_addr(iram_addr), .iram_wdata(iram_wdata), .xmovx_ri(movx_ri), .xdps(dptr_sel));
  xu #(.DDR_BASE(DDR_BASE), .CODE_BASE(CODE_BASE), .COMMON_HEX(COMMON_HEX), .RUN_AT_RESET(RUN_AT_RESET)) unit (
    .clk(clk), .rst(rst), .cpu_rst(cpu_rst), .cpu_ready(ready), .rom_addr(rom_addr), .rom_data(rom_data),
    .ram_addr(ram_addr), .ram_rdata(ram_rdata), .ram_wdata(ram_wdata), .ram_rd(ram_rd), .ram_wr(ram_wr),
    .movx_ri(movx_ri), .dptr_sel(dptr_sel), .sfr_addr(sfr_addr), .sfr_wr(sfr_wr), .sfr_wdata(sfr_wdata), .sfr_rdata(sfr_rdata),
    .iram_wr(iram_wr), .iram_addr(iram_addr), .iram_wdata(iram_wdata), .int_trig(int_trig),
    .irq0(1'b0), .irq1(irq1), .irq2(1'b0), .irq4(1'b0),
    .m_haddr(m_haddr), .m_htrans(m_htrans), .m_hwrite(m_hwrite), .m_hsize(m_hsize), .m_hwdata(m_hwdata), .m_hwstrb(m_hwstrb),
    .m_hrdata(m_hrdata), .m_hready(m_hready), .m_hresp(1'b0),
    .cfg_hsel(cfg_hsel), .cfg_haddr(cfg_haddr), .cfg_htrans(cfg_htrans), .cfg_hwrite(cfg_hwrite), .cfg_hsize(3'd2), .cfg_hwdata(cfg_hwdata),
    .cfg_hwstrb(4'hF), .cfg_hready(cfg_hready), .cfg_hrdata(cfg_hrdata), .cfg_hreadyout(cfg_hready), .cfg_hresp(), .halted());
endmodule

module tb;
  parameter [31:0] DDR_BASE = 32'h8000_0000;
  parameter LOADER = 0;                        // 1: the unit starts empty and held, the bench loads the program through cfg_*
  reg clk = 0, rst = 1, irq1 = 0;
  wire [31:0] haddr, hwdata;  wire [1:0] htrans;  wire hwrite;  wire [2:0] hsize;  wire [3:0] hwstrb;
  reg [31:0] hrdata = 0;  reg hready = 1;
  reg csel = 0, cwr = 0;  reg [31:0] ca = 0, cd = 0;  wire [31:0] cq;  wire crdy;
  system #(.DDR_BASE(DDR_BASE), .COMMON_HEX(LOADER ? "" : "demo_common.hex"), .RUN_AT_RESET(LOADER ? 1'b0 : 1'b1)) dut (
                                      .cfg_hsel(csel), .cfg_haddr(ca), .cfg_htrans({csel, 1'b0}), .cfg_hwrite(cwr), .cfg_hwdata(cd), .cfg_hrdata(cq), .cfg_hready(crdy),
                                      .clk(clk), .rst(rst), .irq1(irq1), .m_haddr(haddr), .m_htrans(htrans), .m_hwrite(hwrite), .m_hsize(hsize),
                                      .m_hwdata(hwdata), .m_hwstrb(hwstrb), .m_hrdata(hrdata), .m_hready(hready));
  always #5 clk = !clk;
  // an AHB-Lite memory of 1 MB at 8000_0000h; devices at 1000_0000h: +0 a character, +4 the end, +8 the interrupt off
  reg [7:0] mem [0:(1 << 20) - 1];
  reg [31:0] a = 0;  reg w = 0, busy = 0;  reg [1:0] wait_n = 0;  integer i, n = 0;  reg [8 * 12 - 1:0] said = 0;
  wire [19:0] at = {a[19:2], 2'b00};
  reg [7:0] prog [0:32767];
  initial begin
    for (i = 0; i < (1 << 20); i = i + 1) mem[i] = 8'hFF;
    $readmemh("demo_bank1.hex", mem, 20'h88000);               // bank 1 at CODE_BASE + 1 x 8000h
    if ($test$plusargs("vcd")) begin $dumpfile("demo.vcd"); $dumpvars(0, tb); end
    repeat (4) @(posedge clk);  rst <= 0;
    if (LOADER) begin
      for (i = 0; i < 32768; i = i + 1) prog[i] = 0;
      $readmemh("demo_common.hex", prog);
      cfg(0, 32'h000, 0);  if (cq !== 32'h5854_0001) begin $display("FAIL: ID %h", cq); $finish; end
      for (i = 0; i < 1024; i = i + 4) cfg(1, 32'h8000 + i, {prog[i + 3], prog[i + 2], prog[i + 1], prog[i]});
      cfg(1, 32'h004, 1);                                        // CTRL: RUN
      cfg(0, 32'h004, 0);  $display("loaded through the control port, CTRL %h", cq);
      irq1 <= 0;  n <= 0;
    end
  end
  // one transfer on the control port
  task cfg(input w_, input [31:0] a_, input [31:0] d_);
    begin
      @(negedge clk);  csel = 1;  cwr = w_;  ca = a_;  while (!crdy) @(negedge clk);       // address phase
      @(negedge clk);  csel = 0;  cd = d_;  while (!crdy) @(negedge clk);                   // data phase
    end
  endtask
  always @(posedge clk) begin
    n <= n + 1;
    if (n == 2000) irq1 <= 1;
    if (hready && busy && w) begin
      if (a[31:20] == 12'h800) for (i = 0; i < 4; i = i + 1) if (hwstrb[i]) mem[at + i] <= hwdata[8 * i +: 8];
      if (a == 32'h1000_0000) begin $write("%c", hwdata[7:0]);  if (hwdata[7:0] != 8'h0A) said <= {said[8 * 11 - 1:0], hwdata[7:0]}; end
      if (a == 32'h1000_0008) irq1 <= 0;
      if (a == 32'h1000_0004) begin
        if (said[8 * 11 - 1:0] == "SD1RCWBT ok") $display("PASS (%0d clocks)", n); else $display("FAIL");
        $finish;
      end
    end
    if (hready) begin
      busy <= htrans[1];
      if (htrans[1]) begin a <= haddr;  w <= hwrite;  wait_n <= $random;  hready <= 0; end
    end else if (wait_n != 0) wait_n <= wait_n - 1;
    else begin hready <= 1;  hrdata <= a[31:20] == 12'h800 ? {mem[at + 3], mem[at + 2], mem[at + 1], mem[at]} : 32'd0; end
    if (n > 100000) begin $display("FAIL (no end)"); $finish; end
  end
endmodule
