-- t51_ref_wrap.vhd -- the REFERENCE T51 (github.com/hackfin/t51_cyrite @ 85f0575, rtl/vhdl, unmodified but for
-- t51_taps.patch) behind the port list of the l8 core t51_core<AW, 1> (t51_core (not included)), for pd_soc's
-- T51_CORE = 1 (board/arty: make CORE=vhdl-ref).
--
--   Clk, Rst_n: the T51's own (the l8 extern binds them to its domain's clock and inverted reset: implicit clk / rstn)
--   every other port: the T51's port of the same name (lower case here), same width and direction
--   xmovx_ri, xdps: the two observation taps the XU needs (spec/abi.md T-3); T51.vhd has no such ports, so
--     t51_taps.patch (applied at build time to a copy of the clone's T51.vhd, never in place) adds XMOVX_Ri <= Inst(1)
--     and XDPS <= next_DPS -- the very signals t51_core (not included) taps (ir[1], next_dps).  Nothing else changes.
--
-- Configuration: the one pd_soc places -- tristate 0, DualBus 1, SecondDPTR 1, t8032 0, RAMAddressWidth AW (8; the
-- proof `make ref-wrap` in ../../verification runs AW 4 like `make core2`).
-- Proven equal to t51_core<4, 1> at every port including the taps: ../../verification, unit ref-wrap.
library IEEE;
use IEEE.std_logic_1164.all;

entity t51_ref_wrap is
	generic(
		AW : integer := 8
	);
	port(
		Clk          : in  std_logic;
		Rst_n        : in  std_logic;
		ready        : in  std_logic;
		rom_addr     : out std_logic_vector(15 downto 0);
		rom_data     : in  std_logic_vector(7 downto 0);
		ram_addr     : out std_logic_vector(15 downto 0);
		ram_rdata    : in  std_logic_vector(7 downto 0);
		ram_wdata    : out std_logic_vector(7 downto 0);
		ram_cycle    : out std_logic;
		ram_rd       : out std_logic;
		ram_wr       : out std_logic;
		int_trig     : in  std_logic_vector(6 downto 0);
		int_acc      : out std_logic_vector(6 downto 0);
		sfr_rd_rmw   : out std_logic;
		sfr_wr       : out std_logic;
		sfr_addr     : out std_logic_vector(6 downto 0);
		sfr_wdata    : out std_logic_vector(7 downto 0);
		sfr_rdata_in : in  std_logic_vector(7 downto 0);
		iram_wr      : out std_logic;
		iram_addr    : out std_logic_vector(7 downto 0);
		iram_wdata   : out std_logic_vector(7 downto 0);
		xmovx_ri     : out std_logic;
		xdps         : out std_logic
	);
end t51_ref_wrap;

architecture rtl of t51_ref_wrap is
begin
	c : entity work.T51
		generic map(
			DualBus         => 1,
			RAMAddressWidth => AW,
			SecondDPTR      => 1,
			t8032           => 0,
			tristate        => 0
		)
		port map(
			Clk          => Clk,
			Rst_n        => Rst_n,
			Ready        => ready,
			ROM_Addr     => rom_addr,
			ROM_Data     => rom_data,
			RAM_Addr     => ram_addr,
			RAM_RData    => ram_rdata,
			RAM_WData    => ram_wdata,
			RAM_Cycle    => ram_cycle,
			RAM_Rd       => ram_rd,
			RAM_Wr       => ram_wr,
			Int_Trig     => int_trig,
			Int_Acc      => int_acc,
			SFR_Rd_RMW   => sfr_rd_rmw,
			SFR_Wr       => sfr_wr,
			SFR_Addr     => sfr_addr,
			SFR_WData    => sfr_wdata,
			SFR_RData_in => sfr_rdata_in,
			IRAM_Wr      => iram_wr,
			IRAM_Addr    => iram_addr,
			IRAM_WData   => iram_wdata,
			XMOVX_Ri     => xmovx_ri,
			XDPS         => xdps
		);
end rtl;
