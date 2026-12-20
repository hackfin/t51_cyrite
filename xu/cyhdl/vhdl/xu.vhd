-- SPDX-License-Identifier: BSD-2-Clause
-- Copyright (c) 2026, the powerdrive authors
-- The extension unit, generated from xu/cyhdl/*.py by generate.py: change those, not this file.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

package cyhdl_pkg is
    function sl(b : boolean) return std_logic;
    function u1(b : std_logic) return unsigned;
end package;

package body cyhdl_pkg is
    function sl(b : boolean) return std_logic is
    begin
        if b then return '1'; else return '0'; end if;
    end function;
    function u1(b : std_logic) return unsigned is
        variable r : unsigned(0 downto 0);
    begin
        r(0) := b;
        return r;
    end function;
end package body;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity xu_ahb_slave is
    port (
        clk : in std_logic;
        rst : in std_logic;
        a_hsel : in std_logic;
        a_haddr : in unsigned(31 downto 0);
        a_htrans : in unsigned(1 downto 0);
        a_hwrite : in std_logic;
        a_hsize : in unsigned(2 downto 0);
        a_hwdata : in unsigned(31 downto 0);
        a_hwstrb : in unsigned(3 downto 0);
        a_hready : in std_logic;
        a_hrdata : out unsigned(31 downto 0);
        a_hreadyout : out std_logic;
        a_hresp : out std_logic;
        wr_addr : out unsigned(31 downto 0);
        wr_data : out unsigned(31 downto 0);
        wr_strb : out unsigned(3 downto 0);
        wr_valid : out std_logic;
        wr_ready : in std_logic;
        werr : in std_logic;
        rd_addr : out unsigned(31 downto 0);
        rd_valid : out std_logic;
        rd_ready : in std_logic;
        ans_data : in unsigned(31 downto 0);
        ans_err : in std_logic;
        ans_valid : in std_logic;
        ans_ready : out std_logic
    );
end entity;

architecture cyhdl of xu_ahb_slave is
    signal addr : unsigned(31 downto 0);
    signal bad : std_logic;
    signal done : std_logic;
    signal lanes : unsigned(3 downto 0);
    signal owed : std_logic;
    signal size : unsigned(2 downto 0);
    type t_enum is (t_enum_IDLE, t_enum_DATA, t_enum_ERR2);
    signal state : t_enum;
    signal take : std_logic;
    signal write : std_logic;
begin
    accept: process (a_hsel, a_hready, a_htrans)
    begin
        take <= ((a_hsel and a_hready) and a_htrans(1));
    end process;
    address_phase: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            addr <= "00000000000000000000000000000000";
            write <= '0';
            size <= "000";
            owed <= '0';
          else
            if (take = '1') then
                addr <= a_haddr;
                write <= a_hwrite;
                size <= a_hsize;
                owed <= ((not a_hwrite) and (not rd_ready));
            end if;
            if ((owed = '1') and (rd_ready = '1')) then
                owed <= '0';
            end if;
          end if;
        end if;
    end process;
    read_request: process (take, a_hwrite, owed, addr, a_haddr)
    begin
        rd_valid <= ((take and (not a_hwrite)) or owed);
        if (owed = '1') then
            rd_addr <= unsigned'(addr(31 downto 2) & unsigned'("00"));
        else
            rd_addr <= unsigned'(a_haddr(31 downto 2) & unsigned'("00"));
        end if;
    end process;
    byte_lanes: process (size, addr)
    begin
        lanes(0) <= ((sl((size >= unsigned'("010"))) or (sl((size = unsigned'("001"))) and sl((addr(1) = '0')))) or (sl((size = unsigned'("000"))) and sl((addr(1 downto 0) = unsigned'("00")))));
        lanes(1) <= ((sl((size >= unsigned'("010"))) or (sl((size = unsigned'("001"))) and sl((addr(1) = '0')))) or (sl((size = unsigned'("000"))) and sl((addr(1 downto 0) = unsigned'("01")))));
        lanes(2) <= ((sl((size >= unsigned'("010"))) or (sl((size = unsigned'("001"))) and sl((addr(1) = '1')))) or (sl((size = unsigned'("000"))) and sl((addr(1 downto 0) = unsigned'("10")))));
        lanes(3) <= ((sl((size >= unsigned'("010"))) or (sl((size = unsigned'("001"))) and sl((addr(1) = '1')))) or (sl((size = unsigned'("000"))) and sl((addr(1 downto 0) = unsigned'("11")))));
    end process;
    data_phase: process (state, write, wr_ready, werr, ans_valid, ans_err)
    begin
        done <= '0';
        bad <= '0';
        if (state = t_enum_DATA) then
            if (write = '1') then
                done <= wr_ready;
                bad <= (wr_ready and werr);
            else
                done <= ans_valid;
                bad <= (ans_valid and ans_err);
            end if;
        end if;
    end process;
    handshake: process (state, write)
    begin
        wr_valid <= (sl((state = t_enum_DATA)) and write);
        ans_ready <= (sl((state = t_enum_DATA)) and (not write));
    end process;
    response: process (state, done, bad)
    begin
        if (state = t_enum_DATA) then
            a_hreadyout <= (done and (not bad));
            a_hresp <= bad;
        else
            a_hreadyout <= '1';
            a_hresp <= sl((state = t_enum_ERR2));
        end if;
    end process;
    control: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            state <= t_enum_IDLE;
          else
            if (state = t_enum_DATA) then
                if (bad = '1') then
                    state <= t_enum_ERR2;
                elsif ((done = '1') and (not (take = '1'))) then
                    state <= t_enum_IDLE;
                end if;
            elsif (take = '1') then
                state <= t_enum_DATA;
            else
                state <= t_enum_IDLE;
            end if;
          end if;
        end if;
    end process;
    wr_addr <= unsigned'(addr(31 downto 2) & unsigned'("00"));
    wr_data <= a_hwdata;
    wr_strb <= (a_hwstrb and lanes);
    a_hrdata <= ans_data;
end architecture;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity ram_async is
    port (
        clk : in std_logic;
        raddr : in unsigned(5 downto 0);
        rdata : out unsigned(7 downto 0);
        we : in std_logic;
        waddr : in unsigned(5 downto 0);
        wdata : in unsigned(7 downto 0)
    );
end entity;

architecture cyhdl of ram_async is
    type t_mem is array (0 to 63) of unsigned(7 downto 0);
    signal mem : t_mem;
begin
    worker: process (clk)
    begin
        if rising_edge(clk) then
            if (we = '1') then
                mem(to_integer(waddr)) <= wdata;
            end if;
        end if;
    end process;
    rdata <= mem(to_integer(raddr));
end architecture;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity xu_cfg is
    port (
        clk : in std_logic;
        rst : in std_logic;
        cs_hsel : in std_logic;
        cs_haddr : in unsigned(31 downto 0);
        cs_htrans : in unsigned(1 downto 0);
        cs_hwrite : in std_logic;
        cs_hsize : in unsigned(2 downto 0);
        cs_hwdata : in unsigned(31 downto 0);
        cs_hwstrb : in unsigned(3 downto 0);
        cs_hready : in std_logic;
        cs_hrdata : out unsigned(31 downto 0);
        cs_hreadyout : out std_logic;
        cs_hresp : out std_logic;
        status : in unsigned(6 downto 0);
        extip : in unsigned(1 downto 0);
        pc : in unsigned(31 downto 0);
        iram_wr : in std_logic;
        iram_addr : in unsigned(7 downto 0);
        iram_wdata : in unsigned(7 downto 0);
        held : in std_logic;
        run : out std_logic;
        haltreq : out std_logic;
        berrhalt : out std_logic;
        modereq : out std_logic;
        cbase : out unsigned(31 downto 0);
        jtbase : out unsigned(31 downto 0);
        text_base : out unsigned(31 downto 0);
        text_size : out unsigned(31 downto 0);
        extie : out unsigned(1 downto 0);
        bpaddr : out unsigned(31 downto 0);
        bpen : out std_logic;
        cl_we : out std_logic;
        cl_a : out unsigned(14 downto 0);
        cl_d : out unsigned(7 downto 0);
        lr_en : out std_logic;
        lr_we : out std_logic;
        lr_a : out unsigned(13 downto 0);
        lr_d : out unsigned(7 downto 0);
        lr_q : in unsigned(7 downto 0)
    );
end entity;

architecture cyhdl of xu_cfg is
    signal rd_ready : std_logic;
    signal ans_err : std_logic;
    signal copy_ra : unsigned(5 downto 0);
    signal copy_wa : unsigned(5 downto 0);
    signal ans_data : unsigned(31 downto 0);
    signal ans_ready : std_logic;
    signal ans_valid : std_logic;
    signal copy_q_0 : unsigned(7 downto 0);
    signal copy_q_1 : unsigned(7 downto 0);
    signal copy_q_2 : unsigned(7 downto 0);
    signal copy_q_3 : unsigned(7 downto 0);
    signal copy_we_0 : std_logic;
    signal copy_we_1 : std_logic;
    signal copy_we_2 : std_logic;
    signal copy_we_3 : std_logic;
    signal cycle : unsigned(63 downto 0);
    signal k : unsigned(1 downto 0);
    signal la : unsigned(14 downto 0);
    signal ld : unsigned(31 downto 0);
    type t_enum is (t_enum_IDLE, t_enum_LOAD);
    signal load : t_enum;
    signal ls : unsigned(3 downto 0);
    signal r_cbase : unsigned(31 downto 0);
    signal r_jtbase : unsigned(31 downto 0);
    signal r_run : std_logic;
    signal r_text_base : unsigned(31 downto 0);
    signal ra : unsigned(15 downto 0);
    signal rd_addr : unsigned(31 downto 0);
    signal rd_valid : std_logic;
    signal rk : unsigned(2 downto 0);
    signal rlocal : std_logic;
    signal start : std_logic;
    signal strobe : std_logic;
    signal werr : std_logic;
    signal wlocal : std_logic;
    signal wlocal_now : std_logic;
    signal word : unsigned(31 downto 0);
    signal wr_addr : unsigned(31 downto 0);
    signal wr_data : unsigned(31 downto 0);
    signal wr_ready : std_logic;
    signal wr_strb : unsigned(3 downto 0);
    signal wr_valid : std_logic;
begin
    inst_port: entity work.xu_ahb_slave
        port map (
            clk => clk,
            rst => rst,
            a_hsel => cs_hsel,
            a_haddr => cs_haddr,
            a_htrans => cs_htrans,
            a_hwrite => cs_hwrite,
            a_hsize => cs_hsize,
            a_hwdata => cs_hwdata,
            a_hwstrb => cs_hwstrb,
            a_hready => cs_hready,
            a_hrdata => cs_hrdata,
            a_hreadyout => cs_hreadyout,
            a_hresp => cs_hresp,
            wr_addr => wr_addr,
            wr_data => wr_data,
            wr_strb => wr_strb,
            wr_valid => wr_valid,
            wr_ready => wr_ready,
            werr => werr,
            rd_addr => rd_addr,
            rd_valid => rd_valid,
            rd_ready => rd_ready,
            ans_data => ans_data,
            ans_err => ans_err,
            ans_valid => ans_valid,
            ans_ready => ans_ready
        );
    inst_copy_0: entity work.ram_async
        port map (
            clk => clk,
            raddr => copy_ra,
            rdata => copy_q_0,
            we => copy_we_0,
            waddr => copy_wa,
            wdata => iram_wdata
        );
    inst_copy_1: entity work.ram_async
        port map (
            clk => clk,
            raddr => copy_ra,
            rdata => copy_q_1,
            we => copy_we_1,
            waddr => copy_wa,
            wdata => iram_wdata
        );
    inst_copy_2: entity work.ram_async
        port map (
            clk => clk,
            raddr => copy_ra,
            rdata => copy_q_2,
            we => copy_we_2,
            waddr => copy_wa,
            wdata => iram_wdata
        );
    inst_copy_3: entity work.ram_async
        port map (
            clk => clk,
            raddr => copy_ra,
            rdata => copy_q_3,
            we => copy_we_3,
            waddr => copy_wa,
            wdata => iram_wdata
        );
    copy_select: process (iram_wr, iram_addr)
    begin
        copy_we_0 <= (iram_wr and sl((iram_addr(1 downto 0) = unsigned'("00"))));
        copy_we_1 <= (iram_wr and sl((iram_addr(1 downto 0) = unsigned'("01"))));
        copy_we_2 <= (iram_wr and sl((iram_addr(1 downto 0) = unsigned'("10"))));
        copy_we_3 <= (iram_wr and sl((iram_addr(1 downto 0) = unsigned'("11"))));
    end process;
    read: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            word <= "00000000000000000000000000000000";
            ans_valid <= '0';
            rk <= "000";
            rlocal <= '0';
            ra <= "0000000000000000";
          else
            if (rlocal = '1') then
                if (rk = unsigned'("001")) then
                    word(7 downto 0) <= lr_q;
                end if;
                if (rk = unsigned'("010")) then
                    word(15 downto 8) <= lr_q;
                end if;
                if (rk = unsigned'("011")) then
                    word(23 downto 16) <= lr_q;
                end if;
                if (rk = unsigned'("100")) then
                    word(31 downto 24) <= lr_q;
                    ans_valid <= '1';
                end if;
                if (rk <= unsigned'("100")) then
                    rk <= (rk + unsigned'("001"));
                end if;
                if ((ans_valid = '1') and (ans_ready = '1')) then
                    ans_valid <= '0';
                    rlocal <= '0';
                end if;
            elsif (rd_valid = '1') then
                ra <= rd_addr(15 downto 0);
                if (rd_addr(16) = '1') then
                    rlocal <= '1';
                    if (held = '1') then
                        rk <= unsigned'("000");
                    else
                        rk <= unsigned'("110");
                        ans_valid <= '1';
                    end if;
                else
                    ans_valid <= '1';
                    word <= unsigned'(copy_q_3 & copy_q_2 & copy_q_1 & copy_q_0);
                end if;
            elsif (ans_ready = '1') then
                ans_valid <= '0';
            end if;
          end if;
        end if;
    end process;
    read_data: process (rlocal, word, ra, modereq, berrhalt, haltreq, run, status, cbase, jtbase, text_base, text_size, extip, extie, bpaddr, bpen, cycle, pc)
    begin
        if (rlocal = '1') then
            ans_data <= word;
        elsif (ra = unsigned'("0000000000000000")) then
            ans_data <= unsigned'("01011000010101000000000000000001");
        elsif (ra = unsigned'("0000000000000100")) then
            ans_data <= unsigned'(unsigned'("0000000000000000000000000000") & u1(modereq) & u1(berrhalt) & u1(haltreq) & u1(run));
        elsif (ra = unsigned'("0000000000001000")) then
            ans_data <= resize(status, 32);
        elsif (ra = unsigned'("0000000000010000")) then
            ans_data <= cbase;
        elsif (ra = unsigned'("0000000000010100")) then
            ans_data <= jtbase;
        elsif (ra = unsigned'("0000000000011000")) then
            ans_data <= text_base;
        elsif (ra = unsigned'("0000000000011100")) then
            ans_data <= text_size;
        elsif (ra = unsigned'("0000000000100000")) then
            ans_data <= resize(extip, 32);
        elsif (ra = unsigned'("0000000000100100")) then
            ans_data <= resize(extie, 32);
        elsif (ra = unsigned'("0000000000101000")) then
            ans_data <= bpaddr;
        elsif (ra = unsigned'("0000000000101100")) then
            ans_data <= unsigned'(unsigned'("0000000000000000000000000000000") & u1(bpen));
        elsif (ra = unsigned'("0000000000110000")) then
            ans_data <= cycle(31 downto 0);
        elsif (ra = unsigned'("0000000000110100")) then
            ans_data <= cycle(63 downto 32);
        elsif (ra = unsigned'("0000000000111000")) then
            ans_data <= pc;
        elsif (ra(15 downto 8) = unsigned'("00000001")) then
            ans_data <= word;
        else
            ans_data <= unsigned'("00000000000000000000000000000000");
        end if;
    end process;
    write_decode: process (wr_addr, held, r_run, load, wr_valid, start, k)
    begin
        wlocal_now <= wr_addr(16);
        start <= ((wr_addr(16) and held) or (((not wr_addr(16)) and wr_addr(15)) and (not r_run)));
        werr <= (wr_addr(16) and (not held));
        if (load = t_enum_IDLE) then
            wr_ready <= (wr_valid and (not start));
        else
            wr_ready <= sl((k = unsigned'("11")));
        end if;
    end process;
    registers: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            cycle <= "0000000000000000000000000000000000000000000000000000000000000000";
            r_run <= '1';
            haltreq <= '0';
            berrhalt <= '0';
            modereq <= '0';
            r_cbase <= "10001111000000000000000000000000";
            r_jtbase <= "10001111110000000000000000000000";
            r_text_base <= "10000000000000000000000000000000";
            text_size <= "00000000000000000000000000000000";
            extie <= "00";
            bpaddr <= "00000000000000000000000000000000";
            bpen <= '0';
          else
            if (r_run = '1') then
                cycle <= (cycle + unsigned'("0000000000000000000000000000000000000000000000000000000000000001"));
            end if;
            if ((((wr_valid = '1') and (wr_ready = '1')) and (not (wlocal_now = '1'))) and (load = t_enum_IDLE)) then
                if (wr_addr(15 downto 0) = unsigned'("0000000000000100")) then
                    r_run <= wr_data(0);
                    haltreq <= wr_data(1);
                    berrhalt <= wr_data(2);
                    modereq <= wr_data(3);
                end if;
                if (wr_addr(15 downto 0) = unsigned'("0000000000010000")) then
                    r_cbase <= wr_data;
                end if;
                if (wr_addr(15 downto 0) = unsigned'("0000000000010100")) then
                    r_jtbase <= wr_data;
                end if;
                if (wr_addr(15 downto 0) = unsigned'("0000000000011000")) then
                    r_text_base <= wr_data;
                end if;
                if (wr_addr(15 downto 0) = unsigned'("0000000000011100")) then
                    text_size <= wr_data;
                end if;
                if (wr_addr(15 downto 0) = unsigned'("0000000000100100")) then
                    extie <= wr_data(1 downto 0);
                end if;
                if (wr_addr(15 downto 0) = unsigned'("0000000000101000")) then
                    bpaddr <= wr_data;
                end if;
                if (wr_addr(15 downto 0) = unsigned'("0000000000101100")) then
                    bpen <= wr_data(0);
                end if;
            end if;
          end if;
        end if;
    end process;
    loader: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            la <= "000000000000000";
            ld <= "00000000000000000000000000000000";
            ls <= "0000";
            k <= "00";
            wlocal <= '0';
            load <= t_enum_IDLE;
          else
            if (load = t_enum_IDLE) then
                if ((wr_valid = '1') and (start = '1')) then
                    la <= unsigned'(wr_addr(14 downto 2) & unsigned'("00"));
                    ld <= wr_data;
                    ls <= wr_strb;
                    k <= unsigned'("00");
                    wlocal <= wlocal_now;
                    load <= t_enum_LOAD;
                end if;
            else
                k <= (k + unsigned'("01"));
                if (k = unsigned'("11")) then
                    load <= t_enum_IDLE;
                end if;
            end if;
          end if;
        end if;
    end process;
    load_byte: process (k, ld, ls)
    begin
        if (k = unsigned'("00")) then
            cl_d <= ld(7 downto 0);
            strobe <= ls(0);
        elsif (k = unsigned'("01")) then
            cl_d <= ld(15 downto 8);
            strobe <= ls(1);
        elsif (k = unsigned'("10")) then
            cl_d <= ld(23 downto 16);
            strobe <= ls(2);
        else
            cl_d <= ld(31 downto 24);
            strobe <= ls(3);
        end if;
    end process;
    memories: process (load, strobe, wlocal, la, k, rlocal, rk, ra)
    begin
        cl_we <= ((sl((load = t_enum_LOAD)) and strobe) and (not wlocal));
        lr_we <= '0';
        if ((load = t_enum_LOAD) and (wlocal = '1')) then
            lr_en <= '1';
            lr_we <= strobe;
            lr_a <= unsigned'(la(13 downto 2) & k);
        else
            lr_en <= (rlocal and sl((rk <= unsigned'("011"))));
            lr_a <= unsigned'(ra(13 downto 2) & rk(1 downto 0));
        end if;
    end process;
    run <= r_run;
    cbase <= r_cbase;
    jtbase <= r_jtbase;
    text_base <= r_text_base;
    copy_ra <= rd_addr(7 downto 2);
    copy_wa <= iram_addr(7 downto 2);
    rd_ready <= (not rlocal);
    ans_err <= (rlocal and sl((rk = unsigned'("110"))));
    cl_a <= unsigned'(la(14 downto 2) & k);
    lr_d <= cl_d;
end architecture;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity xu_bus is
    port (
        clk : in std_logic;
        rst : in std_logic;
        rq : in std_logic;
        qa : in unsigned(31 downto 0);
        qw : in std_logic;
        qsz : in unsigned(1 downto 0);
        qd : in unsigned(31 downto 0);
        qstrb : in unsigned(3 downto 0);
        done : out std_logic;
        rd : out unsigned(31 downto 0);
        err : out std_logic;
        free : out std_logic;
        m_haddr : out unsigned(31 downto 0);
        m_htrans : out unsigned(1 downto 0);
        m_hwrite : out std_logic;
        m_hsize : out unsigned(2 downto 0);
        m_hwdata : out unsigned(31 downto 0);
        m_hwstrb : out unsigned(3 downto 0);
        m_hrdata : in unsigned(31 downto 0);
        m_hready : in std_logic;
        m_hresp : in std_logic
    );
end entity;

architecture cyhdl of xu_bus is
    signal q_a : unsigned(31 downto 0);
    signal q_d : unsigned(31 downto 0);
    signal q_strb : unsigned(3 downto 0);
    signal q_sz : unsigned(1 downto 0);
    signal q_w : std_logic;
    type t_enum is (t_enum_IDLE, t_enum_ADDR, t_enum_DATA);
    signal state : t_enum;
begin
    engine: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            q_a <= "00000000000000000000000000000000";
            q_w <= '0';
            q_sz <= "00";
            q_d <= "00000000000000000000000000000000";
            q_strb <= "0000";
            state <= t_enum_IDLE;
          else
            if (state = t_enum_IDLE) then
                if (rq = '1') then
                    q_a <= qa;
                    q_w <= qw;
                    q_sz <= qsz;
                    q_d <= qd;
                    q_strb <= qstrb;
                    state <= t_enum_ADDR;
                end if;
            elsif (state = t_enum_ADDR) then
                if (m_hready = '1') then
                    state <= t_enum_DATA;
                end if;
            elsif (m_hready = '1') then
                state <= t_enum_IDLE;
            end if;
          end if;
        end if;
    end process;
    handshake: process (state, m_hready)
    begin
        free <= sl((state = t_enum_IDLE));
        done <= (sl((state = t_enum_DATA)) and m_hready);
        if (state = t_enum_ADDR) then
            m_htrans <= unsigned'("10");
        else
            m_htrans <= unsigned'("00");
        end if;
    end process;
    m_haddr <= q_a;
    m_hwrite <= q_w;
    m_hsize <= unsigned'(u1('0') & q_sz);
    m_hwdata <= q_d;
    m_hwstrb <= q_strb;
    rd <= m_hrdata;
    err <= m_hresp;
end architecture;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity ram_sync is
    port (
        clk : in std_logic;
        raddr : in unsigned(14 downto 0);
        rdata : out unsigned(7 downto 0);
        we : in std_logic;
        waddr : in unsigned(14 downto 0);
        wdata : in unsigned(7 downto 0)
    );
end entity;

architecture cyhdl of ram_sync is
    type t_mem is array (0 to 32767) of unsigned(7 downto 0);
    signal mem : t_mem;
begin
    worker: process (clk)
    begin
        if rising_edge(clk) then
            rdata <= mem(to_integer(raddr));
            if (we = '1') then
                mem(to_integer(waddr)) <= wdata;
            end if;
        end if;
    end process;
end architecture;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity ram_sync_1 is
    port (
        clk : in std_logic;
        raddr : in unsigned(9 downto 0);
        rdata : out unsigned(31 downto 0);
        we : in std_logic;
        waddr : in unsigned(9 downto 0);
        wdata : in unsigned(31 downto 0)
    );
end entity;

architecture cyhdl of ram_sync_1 is
    type t_mem is array (0 to 1023) of unsigned(31 downto 0);
    signal mem : t_mem;
begin
    worker: process (clk)
    begin
        if rising_edge(clk) then
            rdata <= mem(to_integer(raddr));
            if (we = '1') then
                mem(to_integer(waddr)) <= wdata;
            end if;
        end if;
    end process;
end architecture;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity ram_async_1 is
    port (
        clk : in std_logic;
        raddr : in unsigned(6 downto 0);
        rdata : out unsigned(18 downto 0);
        we : in std_logic;
        waddr : in unsigned(6 downto 0);
        wdata : in unsigned(18 downto 0)
    );
end entity;

architecture cyhdl of ram_async_1 is
    type t_mem is array (0 to 127) of unsigned(18 downto 0);
    signal mem : t_mem;
begin
    worker: process (clk)
    begin
        if rising_edge(clk) then
            if (we = '1') then
                mem(to_integer(waddr)) <= wdata;
            end if;
        end if;
    end process;
    rdata <= mem(to_integer(raddr));
end architecture;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity xu_fetch is
    port (
        clk : in std_logic;
        rst : in std_logic;
        rom_addr : in unsigned(15 downto 0);
        rom_data : out unsigned(7 downto 0);
        ready : out std_logic;
        fa : out unsigned(15 downto 0);
        cbank : in unsigned(15 downto 0);
        cbase : in unsigned(31 downto 0);
        inval : in std_logic;
        cl_we : in std_logic;
        cl_a : in unsigned(14 downto 0);
        cl_d : in unsigned(7 downto 0);
        rq : out std_logic;
        rqa : out unsigned(31 downto 0);
        done : in std_logic;
        rd : in unsigned(31 downto 0)
    );
end entity;

architecture cyhdl of xu_fetch is
    signal common_a : unsigned(14 downto 0);
    signal word_ra : unsigned(9 downto 0);
    signal word_wa : unsigned(9 downto 0);
    signal cached : unsigned(7 downto 0);
    signal common_q : unsigned(7 downto 0);
    signal fill_base : unsigned(31 downto 0);
    signal fill_line : unsigned(6 downto 0);
    signal fill_tag : unsigned(18 downto 0);
    signal hit_valid : std_logic;
    signal k : unsigned(2 downto 0);
    signal line : unsigned(6 downto 0);
    signal miss : std_logic;
    type t_enum is (t_enum_IDLE, t_enum_FILL, t_enum_SETTLE);
    signal state : t_enum;
    signal tag : unsigned(18 downto 0);
    signal tag_mem_q : unsigned(18 downto 0);
    signal tag_we : std_logic;
    signal valid : unsigned(127 downto 0);
    signal valid_now : std_logic;
    signal want : unsigned(18 downto 0);
    signal word_q : unsigned(31 downto 0);
    signal word_we : std_logic;
begin
    inst_common: entity work.ram_sync
        port map (
            clk => clk,
            raddr => common_a,
            rdata => common_q,
            we => cl_we,
            waddr => cl_a,
            wdata => cl_d
        );
    inst_words: entity work.ram_sync_1
        port map (
            clk => clk,
            raddr => word_ra,
            rdata => word_q,
            we => word_we,
            waddr => word_wa,
            wdata => rd
        );
    inst_tags: entity work.ram_async_1
        port map (
            clk => clk,
            raddr => line,
            rdata => tag_mem_q,
            we => tag_we,
            waddr => fill_line,
            wdata => fill_tag
        );
    valid_bit: process (line, valid)
    begin
        valid_now <= '0';
        if (line = unsigned'("0000000")) then
            valid_now <= valid(0);
        end if;
        if (line = unsigned'("0000001")) then
            valid_now <= valid(1);
        end if;
        if (line = unsigned'("0000010")) then
            valid_now <= valid(2);
        end if;
        if (line = unsigned'("0000011")) then
            valid_now <= valid(3);
        end if;
        if (line = unsigned'("0000100")) then
            valid_now <= valid(4);
        end if;
        if (line = unsigned'("0000101")) then
            valid_now <= valid(5);
        end if;
        if (line = unsigned'("0000110")) then
            valid_now <= valid(6);
        end if;
        if (line = unsigned'("0000111")) then
            valid_now <= valid(7);
        end if;
        if (line = unsigned'("0001000")) then
            valid_now <= valid(8);
        end if;
        if (line = unsigned'("0001001")) then
            valid_now <= valid(9);
        end if;
        if (line = unsigned'("0001010")) then
            valid_now <= valid(10);
        end if;
        if (line = unsigned'("0001011")) then
            valid_now <= valid(11);
        end if;
        if (line = unsigned'("0001100")) then
            valid_now <= valid(12);
        end if;
        if (line = unsigned'("0001101")) then
            valid_now <= valid(13);
        end if;
        if (line = unsigned'("0001110")) then
            valid_now <= valid(14);
        end if;
        if (line = unsigned'("0001111")) then
            valid_now <= valid(15);
        end if;
        if (line = unsigned'("0010000")) then
            valid_now <= valid(16);
        end if;
        if (line = unsigned'("0010001")) then
            valid_now <= valid(17);
        end if;
        if (line = unsigned'("0010010")) then
            valid_now <= valid(18);
        end if;
        if (line = unsigned'("0010011")) then
            valid_now <= valid(19);
        end if;
        if (line = unsigned'("0010100")) then
            valid_now <= valid(20);
        end if;
        if (line = unsigned'("0010101")) then
            valid_now <= valid(21);
        end if;
        if (line = unsigned'("0010110")) then
            valid_now <= valid(22);
        end if;
        if (line = unsigned'("0010111")) then
            valid_now <= valid(23);
        end if;
        if (line = unsigned'("0011000")) then
            valid_now <= valid(24);
        end if;
        if (line = unsigned'("0011001")) then
            valid_now <= valid(25);
        end if;
        if (line = unsigned'("0011010")) then
            valid_now <= valid(26);
        end if;
        if (line = unsigned'("0011011")) then
            valid_now <= valid(27);
        end if;
        if (line = unsigned'("0011100")) then
            valid_now <= valid(28);
        end if;
        if (line = unsigned'("0011101")) then
            valid_now <= valid(29);
        end if;
        if (line = unsigned'("0011110")) then
            valid_now <= valid(30);
        end if;
        if (line = unsigned'("0011111")) then
            valid_now <= valid(31);
        end if;
        if (line = unsigned'("0100000")) then
            valid_now <= valid(32);
        end if;
        if (line = unsigned'("0100001")) then
            valid_now <= valid(33);
        end if;
        if (line = unsigned'("0100010")) then
            valid_now <= valid(34);
        end if;
        if (line = unsigned'("0100011")) then
            valid_now <= valid(35);
        end if;
        if (line = unsigned'("0100100")) then
            valid_now <= valid(36);
        end if;
        if (line = unsigned'("0100101")) then
            valid_now <= valid(37);
        end if;
        if (line = unsigned'("0100110")) then
            valid_now <= valid(38);
        end if;
        if (line = unsigned'("0100111")) then
            valid_now <= valid(39);
        end if;
        if (line = unsigned'("0101000")) then
            valid_now <= valid(40);
        end if;
        if (line = unsigned'("0101001")) then
            valid_now <= valid(41);
        end if;
        if (line = unsigned'("0101010")) then
            valid_now <= valid(42);
        end if;
        if (line = unsigned'("0101011")) then
            valid_now <= valid(43);
        end if;
        if (line = unsigned'("0101100")) then
            valid_now <= valid(44);
        end if;
        if (line = unsigned'("0101101")) then
            valid_now <= valid(45);
        end if;
        if (line = unsigned'("0101110")) then
            valid_now <= valid(46);
        end if;
        if (line = unsigned'("0101111")) then
            valid_now <= valid(47);
        end if;
        if (line = unsigned'("0110000")) then
            valid_now <= valid(48);
        end if;
        if (line = unsigned'("0110001")) then
            valid_now <= valid(49);
        end if;
        if (line = unsigned'("0110010")) then
            valid_now <= valid(50);
        end if;
        if (line = unsigned'("0110011")) then
            valid_now <= valid(51);
        end if;
        if (line = unsigned'("0110100")) then
            valid_now <= valid(52);
        end if;
        if (line = unsigned'("0110101")) then
            valid_now <= valid(53);
        end if;
        if (line = unsigned'("0110110")) then
            valid_now <= valid(54);
        end if;
        if (line = unsigned'("0110111")) then
            valid_now <= valid(55);
        end if;
        if (line = unsigned'("0111000")) then
            valid_now <= valid(56);
        end if;
        if (line = unsigned'("0111001")) then
            valid_now <= valid(57);
        end if;
        if (line = unsigned'("0111010")) then
            valid_now <= valid(58);
        end if;
        if (line = unsigned'("0111011")) then
            valid_now <= valid(59);
        end if;
        if (line = unsigned'("0111100")) then
            valid_now <= valid(60);
        end if;
        if (line = unsigned'("0111101")) then
            valid_now <= valid(61);
        end if;
        if (line = unsigned'("0111110")) then
            valid_now <= valid(62);
        end if;
        if (line = unsigned'("0111111")) then
            valid_now <= valid(63);
        end if;
        if (line = unsigned'("1000000")) then
            valid_now <= valid(64);
        end if;
        if (line = unsigned'("1000001")) then
            valid_now <= valid(65);
        end if;
        if (line = unsigned'("1000010")) then
            valid_now <= valid(66);
        end if;
        if (line = unsigned'("1000011")) then
            valid_now <= valid(67);
        end if;
        if (line = unsigned'("1000100")) then
            valid_now <= valid(68);
        end if;
        if (line = unsigned'("1000101")) then
            valid_now <= valid(69);
        end if;
        if (line = unsigned'("1000110")) then
            valid_now <= valid(70);
        end if;
        if (line = unsigned'("1000111")) then
            valid_now <= valid(71);
        end if;
        if (line = unsigned'("1001000")) then
            valid_now <= valid(72);
        end if;
        if (line = unsigned'("1001001")) then
            valid_now <= valid(73);
        end if;
        if (line = unsigned'("1001010")) then
            valid_now <= valid(74);
        end if;
        if (line = unsigned'("1001011")) then
            valid_now <= valid(75);
        end if;
        if (line = unsigned'("1001100")) then
            valid_now <= valid(76);
        end if;
        if (line = unsigned'("1001101")) then
            valid_now <= valid(77);
        end if;
        if (line = unsigned'("1001110")) then
            valid_now <= valid(78);
        end if;
        if (line = unsigned'("1001111")) then
            valid_now <= valid(79);
        end if;
        if (line = unsigned'("1010000")) then
            valid_now <= valid(80);
        end if;
        if (line = unsigned'("1010001")) then
            valid_now <= valid(81);
        end if;
        if (line = unsigned'("1010010")) then
            valid_now <= valid(82);
        end if;
        if (line = unsigned'("1010011")) then
            valid_now <= valid(83);
        end if;
        if (line = unsigned'("1010100")) then
            valid_now <= valid(84);
        end if;
        if (line = unsigned'("1010101")) then
            valid_now <= valid(85);
        end if;
        if (line = unsigned'("1010110")) then
            valid_now <= valid(86);
        end if;
        if (line = unsigned'("1010111")) then
            valid_now <= valid(87);
        end if;
        if (line = unsigned'("1011000")) then
            valid_now <= valid(88);
        end if;
        if (line = unsigned'("1011001")) then
            valid_now <= valid(89);
        end if;
        if (line = unsigned'("1011010")) then
            valid_now <= valid(90);
        end if;
        if (line = unsigned'("1011011")) then
            valid_now <= valid(91);
        end if;
        if (line = unsigned'("1011100")) then
            valid_now <= valid(92);
        end if;
        if (line = unsigned'("1011101")) then
            valid_now <= valid(93);
        end if;
        if (line = unsigned'("1011110")) then
            valid_now <= valid(94);
        end if;
        if (line = unsigned'("1011111")) then
            valid_now <= valid(95);
        end if;
        if (line = unsigned'("1100000")) then
            valid_now <= valid(96);
        end if;
        if (line = unsigned'("1100001")) then
            valid_now <= valid(97);
        end if;
        if (line = unsigned'("1100010")) then
            valid_now <= valid(98);
        end if;
        if (line = unsigned'("1100011")) then
            valid_now <= valid(99);
        end if;
        if (line = unsigned'("1100100")) then
            valid_now <= valid(100);
        end if;
        if (line = unsigned'("1100101")) then
            valid_now <= valid(101);
        end if;
        if (line = unsigned'("1100110")) then
            valid_now <= valid(102);
        end if;
        if (line = unsigned'("1100111")) then
            valid_now <= valid(103);
        end if;
        if (line = unsigned'("1101000")) then
            valid_now <= valid(104);
        end if;
        if (line = unsigned'("1101001")) then
            valid_now <= valid(105);
        end if;
        if (line = unsigned'("1101010")) then
            valid_now <= valid(106);
        end if;
        if (line = unsigned'("1101011")) then
            valid_now <= valid(107);
        end if;
        if (line = unsigned'("1101100")) then
            valid_now <= valid(108);
        end if;
        if (line = unsigned'("1101101")) then
            valid_now <= valid(109);
        end if;
        if (line = unsigned'("1101110")) then
            valid_now <= valid(110);
        end if;
        if (line = unsigned'("1101111")) then
            valid_now <= valid(111);
        end if;
        if (line = unsigned'("1110000")) then
            valid_now <= valid(112);
        end if;
        if (line = unsigned'("1110001")) then
            valid_now <= valid(113);
        end if;
        if (line = unsigned'("1110010")) then
            valid_now <= valid(114);
        end if;
        if (line = unsigned'("1110011")) then
            valid_now <= valid(115);
        end if;
        if (line = unsigned'("1110100")) then
            valid_now <= valid(116);
        end if;
        if (line = unsigned'("1110101")) then
            valid_now <= valid(117);
        end if;
        if (line = unsigned'("1110110")) then
            valid_now <= valid(118);
        end if;
        if (line = unsigned'("1110111")) then
            valid_now <= valid(119);
        end if;
        if (line = unsigned'("1111000")) then
            valid_now <= valid(120);
        end if;
        if (line = unsigned'("1111001")) then
            valid_now <= valid(121);
        end if;
        if (line = unsigned'("1111010")) then
            valid_now <= valid(122);
        end if;
        if (line = unsigned'("1111011")) then
            valid_now <= valid(123);
        end if;
        if (line = unsigned'("1111100")) then
            valid_now <= valid(124);
        end if;
        if (line = unsigned'("1111101")) then
            valid_now <= valid(125);
        end if;
        if (line = unsigned'("1111110")) then
            valid_now <= valid(126);
        end if;
        if (line = unsigned'("1111111")) then
            valid_now <= valid(127);
        end if;
    end process;
    lookup: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            fa <= "0000000000000000";
            tag <= "0000000000000000000";
            hit_valid <= '0';
          else
            fa <= rom_addr;
            tag <= tag_mem_q;
            hit_valid <= valid_now;
          end if;
        end if;
    end process;
    check: process (cbank, fa, hit_valid, tag, want)
    begin
        want <= unsigned'(cbank & fa(14 downto 12));
        miss <= (fa(15) and (not (hit_valid and sl((tag = want)))));
    end process;
    byte_select: process (fa, word_q)
    begin
        if (fa(1 downto 0) = unsigned'("00")) then
            cached <= word_q(7 downto 0);
        elsif (fa(1 downto 0) = unsigned'("01")) then
            cached <= word_q(15 downto 8);
        elsif (fa(1 downto 0) = unsigned'("10")) then
            cached <= word_q(23 downto 16);
        else
            cached <= word_q(31 downto 24);
        end if;
    end process;
    data_select: process (fa, cached, common_q)
    begin
        if (fa(15) = '1') then
            rom_data <= cached;
        else
            rom_data <= common_q;
        end if;
    end process;
    fill: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            fill_base <= "00000000000000000000000000000000";
            fill_line <= "0000000";
            fill_tag <= "0000000000000000000";
            k <= "000";
            state <= t_enum_IDLE;
            valid <= "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000";
          else
            if (state = t_enum_IDLE) then
                if (miss = '1') then
                    fill_base <= (cbase + unsigned'(u1('0') & cbank & fa(14 downto 5) & unsigned'("00000")));
                    fill_line <= fa(11 downto 5);
                    fill_tag <= want;
                    k <= unsigned'("000");
                    state <= t_enum_FILL;
                end if;
            elsif (state = t_enum_FILL) then
                if (done = '1') then
                    k <= (k + unsigned'("001"));
                    if (k = unsigned'("111")) then
                        if (fill_line = unsigned'("0000000")) then
                            valid(0) <= '1';
                        end if;
                        if (fill_line = unsigned'("0000001")) then
                            valid(1) <= '1';
                        end if;
                        if (fill_line = unsigned'("0000010")) then
                            valid(2) <= '1';
                        end if;
                        if (fill_line = unsigned'("0000011")) then
                            valid(3) <= '1';
                        end if;
                        if (fill_line = unsigned'("0000100")) then
                            valid(4) <= '1';
                        end if;
                        if (fill_line = unsigned'("0000101")) then
                            valid(5) <= '1';
                        end if;
                        if (fill_line = unsigned'("0000110")) then
                            valid(6) <= '1';
                        end if;
                        if (fill_line = unsigned'("0000111")) then
                            valid(7) <= '1';
                        end if;
                        if (fill_line = unsigned'("0001000")) then
                            valid(8) <= '1';
                        end if;
                        if (fill_line = unsigned'("0001001")) then
                            valid(9) <= '1';
                        end if;
                        if (fill_line = unsigned'("0001010")) then
                            valid(10) <= '1';
                        end if;
                        if (fill_line = unsigned'("0001011")) then
                            valid(11) <= '1';
                        end if;
                        if (fill_line = unsigned'("0001100")) then
                            valid(12) <= '1';
                        end if;
                        if (fill_line = unsigned'("0001101")) then
                            valid(13) <= '1';
                        end if;
                        if (fill_line = unsigned'("0001110")) then
                            valid(14) <= '1';
                        end if;
                        if (fill_line = unsigned'("0001111")) then
                            valid(15) <= '1';
                        end if;
                        if (fill_line = unsigned'("0010000")) then
                            valid(16) <= '1';
                        end if;
                        if (fill_line = unsigned'("0010001")) then
                            valid(17) <= '1';
                        end if;
                        if (fill_line = unsigned'("0010010")) then
                            valid(18) <= '1';
                        end if;
                        if (fill_line = unsigned'("0010011")) then
                            valid(19) <= '1';
                        end if;
                        if (fill_line = unsigned'("0010100")) then
                            valid(20) <= '1';
                        end if;
                        if (fill_line = unsigned'("0010101")) then
                            valid(21) <= '1';
                        end if;
                        if (fill_line = unsigned'("0010110")) then
                            valid(22) <= '1';
                        end if;
                        if (fill_line = unsigned'("0010111")) then
                            valid(23) <= '1';
                        end if;
                        if (fill_line = unsigned'("0011000")) then
                            valid(24) <= '1';
                        end if;
                        if (fill_line = unsigned'("0011001")) then
                            valid(25) <= '1';
                        end if;
                        if (fill_line = unsigned'("0011010")) then
                            valid(26) <= '1';
                        end if;
                        if (fill_line = unsigned'("0011011")) then
                            valid(27) <= '1';
                        end if;
                        if (fill_line = unsigned'("0011100")) then
                            valid(28) <= '1';
                        end if;
                        if (fill_line = unsigned'("0011101")) then
                            valid(29) <= '1';
                        end if;
                        if (fill_line = unsigned'("0011110")) then
                            valid(30) <= '1';
                        end if;
                        if (fill_line = unsigned'("0011111")) then
                            valid(31) <= '1';
                        end if;
                        if (fill_line = unsigned'("0100000")) then
                            valid(32) <= '1';
                        end if;
                        if (fill_line = unsigned'("0100001")) then
                            valid(33) <= '1';
                        end if;
                        if (fill_line = unsigned'("0100010")) then
                            valid(34) <= '1';
                        end if;
                        if (fill_line = unsigned'("0100011")) then
                            valid(35) <= '1';
                        end if;
                        if (fill_line = unsigned'("0100100")) then
                            valid(36) <= '1';
                        end if;
                        if (fill_line = unsigned'("0100101")) then
                            valid(37) <= '1';
                        end if;
                        if (fill_line = unsigned'("0100110")) then
                            valid(38) <= '1';
                        end if;
                        if (fill_line = unsigned'("0100111")) then
                            valid(39) <= '1';
                        end if;
                        if (fill_line = unsigned'("0101000")) then
                            valid(40) <= '1';
                        end if;
                        if (fill_line = unsigned'("0101001")) then
                            valid(41) <= '1';
                        end if;
                        if (fill_line = unsigned'("0101010")) then
                            valid(42) <= '1';
                        end if;
                        if (fill_line = unsigned'("0101011")) then
                            valid(43) <= '1';
                        end if;
                        if (fill_line = unsigned'("0101100")) then
                            valid(44) <= '1';
                        end if;
                        if (fill_line = unsigned'("0101101")) then
                            valid(45) <= '1';
                        end if;
                        if (fill_line = unsigned'("0101110")) then
                            valid(46) <= '1';
                        end if;
                        if (fill_line = unsigned'("0101111")) then
                            valid(47) <= '1';
                        end if;
                        if (fill_line = unsigned'("0110000")) then
                            valid(48) <= '1';
                        end if;
                        if (fill_line = unsigned'("0110001")) then
                            valid(49) <= '1';
                        end if;
                        if (fill_line = unsigned'("0110010")) then
                            valid(50) <= '1';
                        end if;
                        if (fill_line = unsigned'("0110011")) then
                            valid(51) <= '1';
                        end if;
                        if (fill_line = unsigned'("0110100")) then
                            valid(52) <= '1';
                        end if;
                        if (fill_line = unsigned'("0110101")) then
                            valid(53) <= '1';
                        end if;
                        if (fill_line = unsigned'("0110110")) then
                            valid(54) <= '1';
                        end if;
                        if (fill_line = unsigned'("0110111")) then
                            valid(55) <= '1';
                        end if;
                        if (fill_line = unsigned'("0111000")) then
                            valid(56) <= '1';
                        end if;
                        if (fill_line = unsigned'("0111001")) then
                            valid(57) <= '1';
                        end if;
                        if (fill_line = unsigned'("0111010")) then
                            valid(58) <= '1';
                        end if;
                        if (fill_line = unsigned'("0111011")) then
                            valid(59) <= '1';
                        end if;
                        if (fill_line = unsigned'("0111100")) then
                            valid(60) <= '1';
                        end if;
                        if (fill_line = unsigned'("0111101")) then
                            valid(61) <= '1';
                        end if;
                        if (fill_line = unsigned'("0111110")) then
                            valid(62) <= '1';
                        end if;
                        if (fill_line = unsigned'("0111111")) then
                            valid(63) <= '1';
                        end if;
                        if (fill_line = unsigned'("1000000")) then
                            valid(64) <= '1';
                        end if;
                        if (fill_line = unsigned'("1000001")) then
                            valid(65) <= '1';
                        end if;
                        if (fill_line = unsigned'("1000010")) then
                            valid(66) <= '1';
                        end if;
                        if (fill_line = unsigned'("1000011")) then
                            valid(67) <= '1';
                        end if;
                        if (fill_line = unsigned'("1000100")) then
                            valid(68) <= '1';
                        end if;
                        if (fill_line = unsigned'("1000101")) then
                            valid(69) <= '1';
                        end if;
                        if (fill_line = unsigned'("1000110")) then
                            valid(70) <= '1';
                        end if;
                        if (fill_line = unsigned'("1000111")) then
                            valid(71) <= '1';
                        end if;
                        if (fill_line = unsigned'("1001000")) then
                            valid(72) <= '1';
                        end if;
                        if (fill_line = unsigned'("1001001")) then
                            valid(73) <= '1';
                        end if;
                        if (fill_line = unsigned'("1001010")) then
                            valid(74) <= '1';
                        end if;
                        if (fill_line = unsigned'("1001011")) then
                            valid(75) <= '1';
                        end if;
                        if (fill_line = unsigned'("1001100")) then
                            valid(76) <= '1';
                        end if;
                        if (fill_line = unsigned'("1001101")) then
                            valid(77) <= '1';
                        end if;
                        if (fill_line = unsigned'("1001110")) then
                            valid(78) <= '1';
                        end if;
                        if (fill_line = unsigned'("1001111")) then
                            valid(79) <= '1';
                        end if;
                        if (fill_line = unsigned'("1010000")) then
                            valid(80) <= '1';
                        end if;
                        if (fill_line = unsigned'("1010001")) then
                            valid(81) <= '1';
                        end if;
                        if (fill_line = unsigned'("1010010")) then
                            valid(82) <= '1';
                        end if;
                        if (fill_line = unsigned'("1010011")) then
                            valid(83) <= '1';
                        end if;
                        if (fill_line = unsigned'("1010100")) then
                            valid(84) <= '1';
                        end if;
                        if (fill_line = unsigned'("1010101")) then
                            valid(85) <= '1';
                        end if;
                        if (fill_line = unsigned'("1010110")) then
                            valid(86) <= '1';
                        end if;
                        if (fill_line = unsigned'("1010111")) then
                            valid(87) <= '1';
                        end if;
                        if (fill_line = unsigned'("1011000")) then
                            valid(88) <= '1';
                        end if;
                        if (fill_line = unsigned'("1011001")) then
                            valid(89) <= '1';
                        end if;
                        if (fill_line = unsigned'("1011010")) then
                            valid(90) <= '1';
                        end if;
                        if (fill_line = unsigned'("1011011")) then
                            valid(91) <= '1';
                        end if;
                        if (fill_line = unsigned'("1011100")) then
                            valid(92) <= '1';
                        end if;
                        if (fill_line = unsigned'("1011101")) then
                            valid(93) <= '1';
                        end if;
                        if (fill_line = unsigned'("1011110")) then
                            valid(94) <= '1';
                        end if;
                        if (fill_line = unsigned'("1011111")) then
                            valid(95) <= '1';
                        end if;
                        if (fill_line = unsigned'("1100000")) then
                            valid(96) <= '1';
                        end if;
                        if (fill_line = unsigned'("1100001")) then
                            valid(97) <= '1';
                        end if;
                        if (fill_line = unsigned'("1100010")) then
                            valid(98) <= '1';
                        end if;
                        if (fill_line = unsigned'("1100011")) then
                            valid(99) <= '1';
                        end if;
                        if (fill_line = unsigned'("1100100")) then
                            valid(100) <= '1';
                        end if;
                        if (fill_line = unsigned'("1100101")) then
                            valid(101) <= '1';
                        end if;
                        if (fill_line = unsigned'("1100110")) then
                            valid(102) <= '1';
                        end if;
                        if (fill_line = unsigned'("1100111")) then
                            valid(103) <= '1';
                        end if;
                        if (fill_line = unsigned'("1101000")) then
                            valid(104) <= '1';
                        end if;
                        if (fill_line = unsigned'("1101001")) then
                            valid(105) <= '1';
                        end if;
                        if (fill_line = unsigned'("1101010")) then
                            valid(106) <= '1';
                        end if;
                        if (fill_line = unsigned'("1101011")) then
                            valid(107) <= '1';
                        end if;
                        if (fill_line = unsigned'("1101100")) then
                            valid(108) <= '1';
                        end if;
                        if (fill_line = unsigned'("1101101")) then
                            valid(109) <= '1';
                        end if;
                        if (fill_line = unsigned'("1101110")) then
                            valid(110) <= '1';
                        end if;
                        if (fill_line = unsigned'("1101111")) then
                            valid(111) <= '1';
                        end if;
                        if (fill_line = unsigned'("1110000")) then
                            valid(112) <= '1';
                        end if;
                        if (fill_line = unsigned'("1110001")) then
                            valid(113) <= '1';
                        end if;
                        if (fill_line = unsigned'("1110010")) then
                            valid(114) <= '1';
                        end if;
                        if (fill_line = unsigned'("1110011")) then
                            valid(115) <= '1';
                        end if;
                        if (fill_line = unsigned'("1110100")) then
                            valid(116) <= '1';
                        end if;
                        if (fill_line = unsigned'("1110101")) then
                            valid(117) <= '1';
                        end if;
                        if (fill_line = unsigned'("1110110")) then
                            valid(118) <= '1';
                        end if;
                        if (fill_line = unsigned'("1110111")) then
                            valid(119) <= '1';
                        end if;
                        if (fill_line = unsigned'("1111000")) then
                            valid(120) <= '1';
                        end if;
                        if (fill_line = unsigned'("1111001")) then
                            valid(121) <= '1';
                        end if;
                        if (fill_line = unsigned'("1111010")) then
                            valid(122) <= '1';
                        end if;
                        if (fill_line = unsigned'("1111011")) then
                            valid(123) <= '1';
                        end if;
                        if (fill_line = unsigned'("1111100")) then
                            valid(124) <= '1';
                        end if;
                        if (fill_line = unsigned'("1111101")) then
                            valid(125) <= '1';
                        end if;
                        if (fill_line = unsigned'("1111110")) then
                            valid(126) <= '1';
                        end if;
                        if (fill_line = unsigned'("1111111")) then
                            valid(127) <= '1';
                        end if;
                        state <= t_enum_SETTLE;
                    end if;
                end if;
            else
                state <= t_enum_IDLE;
            end if;
            if (inval = '1') then
                valid <= unsigned'("00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000");
            end if;
          end if;
        end if;
    end process;
    handshake: process (state, miss, done, k)
    begin
        ready <= (sl((state = t_enum_IDLE)) and (not miss));
        rq <= sl((state = t_enum_FILL));
        word_we <= (sl((state = t_enum_FILL)) and done);
        tag_we <= ((sl((state = t_enum_FILL)) and done) and sl((k = unsigned'("111"))));
    end process;
    common_a <= rom_addr(14 downto 0);
    word_ra <= rom_addr(11 downto 2);
    line <= rom_addr(11 downto 5);
    word_wa <= unsigned'(fill_line & k);
    rqa <= unsigned'(fill_base(31 downto 5) & k & unsigned'("00"));
end architecture;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity ram_sync_2 is
    port (
        clk : in std_logic;
        raddr : in unsigned(13 downto 0);
        rdata : out unsigned(7 downto 0);
        we : in std_logic;
        waddr : in unsigned(13 downto 0);
        wdata : in unsigned(7 downto 0)
    );
end entity;

architecture cyhdl of ram_sync_2 is
    type t_mem is array (0 to 16383) of unsigned(7 downto 0);
    signal mem : t_mem;
begin
    worker: process (clk)
    begin
        if rising_edge(clk) then
            rdata <= mem(to_integer(raddr));
            if (we = '1') then
                mem(to_integer(waddr)) <= wdata;
            end if;
        end if;
    end process;
end architecture;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.cyhdl_pkg.all;

entity xu is
    port (
        clk : in std_logic;
        rst : in std_logic;
        cpu_rst : out std_logic;
        cpu_ready : out std_logic;
        rom_addr : in unsigned(15 downto 0);
        rom_data : out unsigned(7 downto 0);
        ram_addr : in unsigned(15 downto 0);
        ram_rdata : out unsigned(7 downto 0);
        ram_wdata : in unsigned(7 downto 0);
        ram_rd : in std_logic;
        ram_wr : in std_logic;
        movx_ri : in std_logic;
        dptr_sel : in std_logic;
        sfr_addr : in unsigned(6 downto 0);
        sfr_wr : in std_logic;
        sfr_wdata : in unsigned(7 downto 0);
        sfr_rdata : out unsigned(7 downto 0);
        iram_wr : in std_logic;
        iram_addr : in unsigned(7 downto 0);
        iram_wdata : in unsigned(7 downto 0);
        int_trig : out unsigned(6 downto 0);
        irq0 : in std_logic;
        irq1 : in std_logic;
        irq2 : in std_logic;
        irq4 : in std_logic;
        m_haddr : out unsigned(31 downto 0);
        m_htrans : out unsigned(1 downto 0);
        m_hwrite : out std_logic;
        m_hsize : out unsigned(2 downto 0);
        m_hwdata : out unsigned(31 downto 0);
        m_hwstrb : out unsigned(3 downto 0);
        m_hrdata : in unsigned(31 downto 0);
        m_hready : in std_logic;
        m_hresp : in std_logic;
        cfg_hsel : in std_logic;
        cfg_haddr : in unsigned(31 downto 0);
        cfg_htrans : in unsigned(1 downto 0);
        cfg_hwrite : in std_logic;
        cfg_hsize : in unsigned(2 downto 0);
        cfg_hwdata : in unsigned(31 downto 0);
        cfg_hwstrb : in unsigned(3 downto 0);
        cfg_hready : in std_logic;
        cfg_hrdata : out unsigned(31 downto 0);
        cfg_hreadyout : out std_logic;
        cfg_hresp : out std_logic;
        halted : out std_logic
    );
end entity;

architecture cyhdl of xu is
    signal cbase : unsigned(31 downto 0);
    signal cl_we : std_logic;
    signal cl_a : unsigned(14 downto 0);
    signal cl_d : unsigned(7 downto 0);
    signal answer : unsigned(31 downto 0);
    signal berr : std_logic;
    signal berrhalt : std_logic;
    signal bpaddr : unsigned(31 downto 0);
    signal bpen : std_logic;
    signal bus_done : std_logic;
    signal bus_err : std_logic;
    signal bus_free : std_logic;
    signal bus_rd : unsigned(31 downto 0);
    signal cbank : unsigned(15 downto 0);
    signal ccmd : unsigned(7 downto 0);
    type t_enum is (t_enum_IDLE, t_enum_BUS);
    signal chan : t_enum;
    signal chan_a : unsigned(31 downto 0);
    signal chan_d : unsigned(31 downto 0);
    signal chan_done : std_logic;
    signal chan_ready : std_logic;
    signal chan_rq : std_logic;
    signal chan_strb : unsigned(3 downto 0);
    signal chan_w : std_logic;
    signal clookup : std_logic;
    signal cmaperr : std_logic;
    signal csz : unsigned(1 downto 0);
    signal dseg : unsigned(15 downto 0);
    signal dseg1 : unsigned(15 downto 0);
    signal dseg1_now : unsigned(15 downto 0);
    signal dseg_now : unsigned(15 downto 0);
    signal ea : unsigned(31 downto 0);
    signal ext : std_logic;
    signal extie : unsigned(1 downto 0);
    signal extip : unsigned(1 downto 0);
    signal fa : unsigned(15 downto 0);
    signal fetch_ready : std_logic;
    signal fill_a : unsigned(31 downto 0);
    signal fill_done : std_logic;
    signal fill_rq : std_logic;
    signal go : std_logic;
    signal haltreq : std_logic;
    signal held : std_logic;
    signal hold : std_logic;
    signal inval : std_logic;
    signal irqp : std_logic;
    signal jtbase : unsigned(31 downto 0);
    signal lane0 : unsigned(31 downto 0);
    signal linear : unsigned(27 downto 0);
    signal local_d : unsigned(7 downto 0);
    signal local_q : unsigned(7 downto 0);
    signal local_ra : unsigned(13 downto 0);
    signal local_wa : unsigned(13 downto 0);
    signal local_we : std_logic;
    signal lock : std_logic;
    signal lookup : std_logic;
    signal lookup_ok : std_logic;
    signal lr_a : unsigned(13 downto 0);
    signal lr_d : unsigned(7 downto 0);
    signal lr_en : std_logic;
    signal lr_we : std_logic;
    signal ma : unsigned(15 downto 0);
    signal mie : unsigned(15 downto 0);
    signal mip : unsigned(15 downto 0);
    signal misaligned : std_logic;
    signal mode : std_logic;
    signal modereq : std_logic;
    signal movx_done : std_logic;
    signal movx_ok : std_logic;
    signal movx_q : unsigned(7 downto 0);
    signal movx_rq : std_logic;
    signal movx_strb : unsigned(3 downto 0);
    signal mseg : unsigned(15 downto 0);
    signal mst_mie : std_logic;
    signal mst_mpie : std_logic;
    type t_enum_1 is (t_enum_1_FILL, t_enum_1_CHAN, t_enum_1_MOVX);
    signal owner : t_enum_1;
    signal p2 : unsigned(7 downto 0);
    signal pc : unsigned(31 downto 0);
    signal phys : unsigned(31 downto 0);
    signal q_a : unsigned(31 downto 0);
    signal q_d : unsigned(31 downto 0);
    signal q_rq : std_logic;
    signal q_strb : unsigned(3 downto 0);
    signal q_sz : unsigned(1 downto 0);
    signal q_w : std_logic;
    signal ready : std_logic;
    signal run : std_logic;
    signal sa : unsigned(6 downto 0);
    signal sources : unsigned(6 downto 0);
    type t_enum_2 is (t_enum_2_NONE, t_enum_2_LOCAL, t_enum_2_BUS);
    signal space : t_enum_2;
    signal space_r : t_enum_2;
    signal sseg : unsigned(15 downto 0);
    signal sseg_now : unsigned(15 downto 0);
    signal status : unsigned(6 downto 0);
    signal sum_seg : unsigned(15 downto 0);
    signal text_base : unsigned(31 downto 0);
    signal text_ofs : unsigned(31 downto 0);
    signal text_size : unsigned(31 downto 0);
    signal trst : std_logic;
    signal wr : std_logic;
    signal xa : unsigned(31 downto 0);
    signal xd : unsigned(31 downto 0);
    signal xie : unsigned(7 downto 0);
    signal xof : unsigned(15 downto 0);
    signal xw0 : unsigned(23 downto 0);
    signal xw1 : unsigned(23 downto 0);
    signal xwctl : unsigned(4 downto 0);
begin
    inst_control: entity work.xu_cfg
        port map (
            clk => clk,
            rst => rst,
            cs_hsel => cfg_hsel,
            cs_haddr => cfg_haddr,
            cs_htrans => cfg_htrans,
            cs_hwrite => cfg_hwrite,
            cs_hsize => cfg_hsize,
            cs_hwdata => cfg_hwdata,
            cs_hwstrb => cfg_hwstrb,
            cs_hready => cfg_hready,
            cs_hrdata => cfg_hrdata,
            cs_hreadyout => cfg_hreadyout,
            cs_hresp => cfg_hresp,
            status => status,
            extip => extip,
            pc => pc,
            iram_wr => iram_wr,
            iram_addr => iram_addr,
            iram_wdata => iram_wdata,
            held => held,
            run => run,
            haltreq => haltreq,
            berrhalt => berrhalt,
            modereq => modereq,
            cbase => cbase,
            jtbase => jtbase,
            text_base => text_base,
            text_size => text_size,
            extie => extie,
            bpaddr => bpaddr,
            bpen => bpen,
            cl_we => cl_we,
            cl_a => cl_a,
            cl_d => cl_d,
            lr_en => lr_en,
            lr_we => lr_we,
            lr_a => lr_a,
            lr_d => lr_d,
            lr_q => local_q
        );
    inst_bus: entity work.xu_bus
        port map (
            clk => clk,
            rst => rst,
            rq => q_rq,
            qa => q_a,
            qw => q_w,
            qsz => q_sz,
            qd => q_d,
            qstrb => q_strb,
            done => bus_done,
            rd => bus_rd,
            err => bus_err,
            free => bus_free,
            m_haddr => m_haddr,
            m_htrans => m_htrans,
            m_hwrite => m_hwrite,
            m_hsize => m_hsize,
            m_hwdata => m_hwdata,
            m_hwstrb => m_hwstrb,
            m_hrdata => m_hrdata,
            m_hready => m_hready,
            m_hresp => m_hresp
        );
    arbiter: process (fill_rq, chan_rq, movx_rq, fill_a, chan_a, chan_w, csz, chan_d, chan_strb, phys, ram_wr, ram_wdata, movx_strb)
    begin
        q_rq <= ((fill_rq or chan_rq) or movx_rq);
        if (fill_rq = '1') then
            q_a <= fill_a;
            q_w <= '0';
            q_sz <= unsigned'("10");
            q_d <= unsigned'("00000000000000000000000000000000");
            q_strb <= unsigned'("1111");
        elsif (chan_rq = '1') then
            q_a <= chan_a;
            q_w <= chan_w;
            q_sz <= csz;
            q_d <= chan_d;
            q_strb <= chan_strb;
        else
            q_a <= phys;
            q_w <= ram_wr;
            q_sz <= unsigned'("00");
            q_d <= unsigned'(ram_wdata & ram_wdata & ram_wdata & ram_wdata);
            q_strb <= movx_strb;
        end if;
    end process;
    bus_owner: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            owner <= t_enum_1_FILL;
          else
            if ((bus_free = '1') and (q_rq = '1')) then
                if (fill_rq = '1') then
                    owner <= t_enum_1_FILL;
                elsif (chan_rq = '1') then
                    owner <= t_enum_1_CHAN;
                else
                    owner <= t_enum_1_MOVX;
                end if;
            end if;
          end if;
        end if;
    end process;
    answers: process (bus_done, owner)
    begin
        fill_done <= (bus_done and sl((owner = t_enum_1_FILL)));
        chan_done <= (bus_done and sl((owner = t_enum_1_CHAN)));
        movx_done <= (bus_done and sl((owner = t_enum_1_MOVX)));
    end process;
    cpu_reset: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            trst <= '1';
          else
            trst <= ((not run) or (trst and (q_rq or (not bus_free))));
          end if;
        end if;
    end process;
    inst_fetch: entity work.xu_fetch
        port map (
            clk => clk,
            rst => rst,
            rom_addr => rom_addr,
            rom_data => rom_data,
            ready => fetch_ready,
            fa => fa,
            cbank => cbank,
            cbase => cbase,
            inval => inval,
            cl_we => cl_we,
            cl_a => cl_a,
            cl_d => cl_d,
            rq => fill_rq,
            rqa => fill_a,
            done => fill_done,
            rd => bus_rd
        );
    cache_control: process (wr, sa, sfr_wdata, trst)
    begin
        inval <= (((wr and sl((sa = unsigned'("0100011")))) and sfr_wdata(0)) or trst);
    end process;
    inst_local_ram: entity work.ram_sync_2
        port map (
            clk => clk,
            raddr => local_ra,
            rdata => local_q,
            we => local_we,
            waddr => local_wa,
            wdata => local_d
        );
    segments_now: process (dseg, dseg1, sseg, wr, sa, sfr_wdata)
    begin
        dseg_now <= dseg;
        dseg1_now <= dseg1;
        sseg_now <= sseg;
        if (wr = '1') then
            if (sa = unsigned'("0110001")) then
                dseg_now(7 downto 0) <= sfr_wdata;
            end if;
            if (sa = unsigned'("0110010")) then
                dseg_now(15 downto 8) <= sfr_wdata;
            end if;
            if (sa = unsigned'("0110011")) then
                dseg1_now(7 downto 0) <= sfr_wdata;
            end if;
            if (sa = unsigned'("0110100")) then
                dseg1_now(15 downto 8) <= sfr_wdata;
            end if;
            if (sa = unsigned'("0110101")) then
                sseg_now(7 downto 0) <= sfr_wdata;
            end if;
            if (sa = unsigned'("0110110")) then
                sseg_now(15 downto 8) <= sfr_wdata;
            end if;
        end if;
    end process;
    movx_address: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            ma <= "0000000000000000";
            mseg <= "0000000000000000";
            space_r <= t_enum_2_NONE;
          else
            if (ready = '1') then
                ma <= ram_addr;
                if (movx_ri = '1') then
                    mseg <= sseg_now;
                elsif (dptr_sel = '1') then
                    mseg <= dseg1_now;
                else
                    mseg <= dseg_now;
                end if;
            end if;
            space_r <= space;
          end if;
        end if;
    end process;
    movx_map: process (mseg, ma, sum_seg, linear, xw1, xwctl, xw0)
    begin
        sum_seg <= (mseg + resize(ma(15 downto 12), 16));
        linear <= unsigned'(sum_seg & ma(11 downto 0));
        phys <= (unsigned'("10000000000000000000000000000000") + resize(linear, 32));
        space <= t_enum_2_BUS;
        if (linear(27 downto 14) = unsigned'("00000000000000")) then
            space <= t_enum_2_LOCAL;
        elsif (mseg = unsigned'("0000000000000000")) then
            if (ma(15) = '1') then
                phys <= unsigned'(xw1(16 downto 0) & ma(14 downto 0));
                if (not (xwctl(1) = '1')) then
                    space <= t_enum_2_NONE;
                end if;
            else
                phys <= unsigned'(xw0(17 downto 0) & ma(13 downto 0));
                if (not (xwctl(0) = '1')) then
                    space <= t_enum_2_NONE;
                end if;
            end if;
        end if;
    end process;
    movx_request: process (ram_rd, ram_wr, space, movx_ok, phys)
    begin
        movx_rq <= (((ram_rd or ram_wr) and sl((space = t_enum_2_BUS))) and (not movx_ok));
        movx_strb(0) <= sl((phys(1 downto 0) = unsigned'("00")));
        movx_strb(1) <= sl((phys(1 downto 0) = unsigned'("01")));
        movx_strb(2) <= sl((phys(1 downto 0) = unsigned'("10")));
        movx_strb(3) <= sl((phys(1 downto 0) = unsigned'("11")));
    end process;
    movx_answer: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            movx_ok <= '0';
            movx_q <= "00000000";
          else
            if (ready = '1') then
                movx_ok <= '0';
            end if;
            if (movx_done = '1') then
                movx_ok <= '1';
                if (phys(1 downto 0) = unsigned'("00")) then
                    movx_q <= bus_rd(7 downto 0);
                elsif (phys(1 downto 0) = unsigned'("01")) then
                    movx_q <= bus_rd(15 downto 8);
                elsif (phys(1 downto 0) = unsigned'("10")) then
                    movx_q <= bus_rd(23 downto 16);
                else
                    movx_q <= bus_rd(31 downto 24);
                end if;
            end if;
          end if;
        end if;
    end process;
    movx_data: process (space_r, movx_q, local_q)
    begin
        if (space_r = t_enum_2_BUS) then
            ram_rdata <= movx_q;
        elsif (space_r = t_enum_2_LOCAL) then
            ram_rdata <= local_q;
        else
            ram_rdata <= unsigned'("00000000");
        end if;
    end process;
    local_ports: process (lr_en, lr_a, lr_d, lr_we, linear, ram_wdata, ram_wr, space, trst)
    begin
        if (lr_en = '1') then
            local_ra <= lr_a;
            local_wa <= lr_a;
            local_d <= lr_d;
            local_we <= lr_we;
        else
            local_ra <= linear(13 downto 0);
            local_wa <= linear(13 downto 0);
            local_d <= ram_wdata;
            local_we <= ((ram_wr and sl((space = t_enum_2_LOCAL))) and (not trst));
        end if;
    end process;
    command: process (wr, sa, sfr_wdata, xa, xof, text_base, text_ofs, text_size, ea)
    begin
        go <= (wr and sl((sa = unsigned'("1100111"))));
        lookup <= sl((sfr_wdata(7 downto 6) = unsigned'("11")));
        if (sfr_wdata(4) = '1') then
            ea <= (xa + unsigned(resize(signed(xof), 32)));
        else
            ea <= xa;
        end if;
        text_ofs <= (xa - text_base);
        lookup_ok <= (((not xa(1)) and sl((xa >= text_base))) and sl((text_ofs < text_size)));
        misaligned <= (((sl((sfr_wdata(1 downto 0) = unsigned'("01"))) and ea(0)) or (sl((sfr_wdata(1 downto 0) = unsigned'("10"))) and sl((ea(1 downto 0) /= unsigned'("00"))))) or sl((sfr_wdata(1 downto 0) = unsigned'("11"))));
    end process;
    chan_request: process (chan, ccmd, clookup, csz, xd, chan_a)
    begin
        chan_rq <= sl((chan = t_enum_BUS));
        clookup <= sl((ccmd(7 downto 6) = unsigned'("11")));
        chan_w <= (ccmd(2) and sl((ccmd(7 downto 6) /= unsigned'("11"))));
        if (clookup = '1') then
            csz <= unsigned'("10");
        else
            csz <= ccmd(1 downto 0);
        end if;
        if (csz = unsigned'("00")) then
            chan_d <= unsigned'(xd(7 downto 0) & xd(7 downto 0) & xd(7 downto 0) & xd(7 downto 0));
            chan_strb(0) <= sl((chan_a(1 downto 0) = unsigned'("00")));
            chan_strb(1) <= sl((chan_a(1 downto 0) = unsigned'("01")));
            chan_strb(2) <= sl((chan_a(1 downto 0) = unsigned'("10")));
            chan_strb(3) <= sl((chan_a(1 downto 0) = unsigned'("11")));
        elsif (csz = unsigned'("01")) then
            chan_d <= unsigned'(xd(15 downto 0) & xd(15 downto 0));
            chan_strb <= unsigned'(u1(chan_a(1)) & u1(chan_a(1)) & u1((not chan_a(1))) & u1((not chan_a(1))));
        else
            chan_d <= xd;
            chan_strb <= unsigned'("1111");
        end if;
    end process;
    chan_answer: process (chan_a, bus_rd, lane0, csz, ccmd)
    begin
        if (chan_a(1 downto 0) = unsigned'("00")) then
            lane0 <= bus_rd;
        elsif (chan_a(1 downto 0) = unsigned'("01")) then
            lane0 <= resize(bus_rd(31 downto 8), 32);
        elsif (chan_a(1 downto 0) = unsigned'("10")) then
            lane0 <= resize(bus_rd(31 downto 16), 32);
        else
            lane0 <= resize(bus_rd(31 downto 24), 32);
        end if;
        answer <= lane0;
        if (csz = unsigned'("01")) then
            answer(31 downto 16) <= unsigned'("0000000000000000");
            if ((ccmd(3) = '1') and (lane0(15) = '1')) then
                answer(31 downto 16) <= unsigned'("1111111111111111");
            end if;
        elsif (csz /= unsigned'("10")) then
            answer(31 downto 8) <= unsigned'("000000000000000000000000");
            if ((ccmd(3) = '1') and (lane0(7) = '1')) then
                answer(31 downto 8) <= unsigned'("111111111111111111111111");
            end if;
        end if;
    end process;
    channel: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            berr <= '0';
            ccmd <= "00000000";
            chan_a <= "00000000000000000000000000000000";
            chan <= t_enum_IDLE;
            xd <= "00000000000000000000000000000000";
            cmaperr <= '0';
            xa <= "00000000000000000000000000000000";
          else
            if ((movx_done = '1') and (bus_err = '1')) then
                berr <= '1';
            end if;
            if (chan = t_enum_IDLE) then
                if (go = '1') then
                    ccmd <= sfr_wdata;
                    if (lookup = '1') then
                        if (lookup_ok = '1') then
                            chan_a <= (jtbase + unsigned'(text_ofs(31 downto 2) & unsigned'("00")));
                            chan <= t_enum_BUS;
                        else
                            xd <= unsigned'("00000000010000100000000000000000");
                            cmaperr <= '1';
                        end if;
                    elsif (misaligned = '1') then
                        berr <= '1';
                        if (not (sfr_wdata(2) = '1')) then
                            xd <= unsigned'("00000000000000000000000000000000");
                        end if;
                    else
                        chan_a <= ea;
                        chan <= t_enum_BUS;
                    end if;
                end if;
            elsif (chan_done = '1') then
                if (bus_err = '1') then
                    berr <= '1';
                end if;
                if (not (chan_w = '1')) then
                    if (bus_err = '1') then
                        xd <= unsigned'("00000000000000000000000000000000");
                    else
                        xd <= answer;
                    end if;
                end if;
                if ((ccmd(5) = '1') and (not (clookup = '1'))) then
                    if (csz = unsigned'("00")) then
                        xa <= (xa + unsigned'("00000000000000000000000000000001"));
                    elsif (csz = unsigned'("01")) then
                        xa <= (xa + unsigned'("00000000000000000000000000000010"));
                    else
                        xa <= (xa + unsigned'("00000000000000000000000000000100"));
                    end if;
                end if;
                chan <= t_enum_IDLE;
            end if;
            if (wr = '1') then
                if (sa = unsigned'("1011000")) then
                    if (sfr_wdata(1) = '1') then
                        berr <= '0';
                    end if;
                    if (sfr_wdata(7) = '1') then
                        cmaperr <= '0';
                    end if;
                end if;
                if (sa = unsigned'("1100001")) then
                    xa(7 downto 0) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1110001")) then
                    xd(7 downto 0) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1100010")) then
                    xa(15 downto 8) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1110010")) then
                    xd(15 downto 8) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1100011")) then
                    xa(23 downto 16) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1110011")) then
                    xd(23 downto 16) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1100100")) then
                    xa(31 downto 24) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1110100")) then
                    xd(31 downto 24) <= sfr_wdata;
                end if;
            end if;
            if (trst = '1') then
                berr <= '0';
                cmaperr <= '0';
                xa <= unsigned'("00000000000000000000000000000000");
                xd <= unsigned'("00000000000000000000000000000000");
            end if;
          end if;
        end if;
    end process;
    interrupts: process (irq4, berr, cmaperr, berrhalt, irq2, irq1, irq0, mode, xie, sources, extip, extie, ext, mip, mie, mst_mie)
    begin
        sources <= unsigned'(u1('0') & u1('0') & u1(irq4) & u1(((berr or cmaperr) and (not berrhalt))) & u1(irq2) & u1(irq1) & u1(irq0));
        if ((mode = '1') and (xie(7) = '1')) then
            int_trig <= (xie(6 downto 0) and sources);
        else
            int_trig <= unsigned'("0000000");
        end if;
        ext <= sl(((extip and extie) /= unsigned'("00")));
        mip <= unsigned'(unsigned'("0000") & u1(ext) & unsigned'("000") & u1(irq1) & unsigned'("000") & u1(irq2) & unsigned'("000"));
        irqp <= (sl(((mip and mie) /= unsigned'("0000000000000000"))) and mst_mie);
    end process;
    ready_logic: process (haltreq, bpen, pc, bpaddr, berrhalt, berr, trst, hold, chan, go, fetch_ready, chan_ready, movx_rq, lock, mode, fa, cmaperr)
    begin
        hold <= (((haltreq or (bpen and sl((pc = bpaddr)))) or (berrhalt and berr)) and (not trst));
        held <= (hold or trst);
        chan_ready <= (sl((chan = t_enum_IDLE)) and (not go));
        ready <= (((fetch_ready and chan_ready) and (not movx_rq)) and (not hold));
        status <= unsigned'(u1(lock) & u1(mode) & u1(sl((fa = unsigned'("0000000001000010")))) & u1(sl((fa = unsigned'("0000000001000000")))) & u1(cmaperr) & u1(berr) & u1(hold));
    end process;
    sfr_read: process (sfr_addr, xwctl, p2, xie, lock, modereq, mode, cmaperr, haltreq, irqp, berr, chan_ready, mst_mpie, mst_mie, xw0, xw1, cbank, xof, mie, dseg, dseg1, sseg, mip, xa, xd)
    begin
        if (sfr_addr = unsigned'("0001111")) then
            sfr_rdata <= unsigned'("01010001");
        elsif (sfr_addr = unsigned'("0010111")) then
            sfr_rdata <= resize(xwctl, 8);
        elsif (sfr_addr = unsigned'("0100000")) then
            sfr_rdata <= p2;
        elsif (sfr_addr = unsigned'("0101000")) then
            sfr_rdata <= xie;
        elsif (sfr_addr = unsigned'("0101001")) then
            sfr_rdata <= unsigned'(u1(lock) & u1(modereq) & unsigned'("00000") & u1(mode));
        elsif (sfr_addr = unsigned'("1011000")) then
            sfr_rdata <= unsigned'(u1(cmaperr) & unsigned'("000") & u1(haltreq) & u1(irqp) & u1(berr) & u1((not chan_ready)));
        elsif (sfr_addr = unsigned'("1101000")) then
            sfr_rdata <= unsigned'(u1(mst_mpie) & unsigned'("000") & u1(mst_mie) & unsigned'("000"));
        else
            sfr_rdata <= unsigned'("00000000");
            if (sfr_addr = unsigned'("0010001")) then
                sfr_rdata <= xw0(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("0010010")) then
                sfr_rdata <= xw0(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("0010011")) then
                sfr_rdata <= xw0(23 downto 16);
            end if;
            if (sfr_addr = unsigned'("0010100")) then
                sfr_rdata <= xw1(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("0010101")) then
                sfr_rdata <= xw1(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("0010110")) then
                sfr_rdata <= xw1(23 downto 16);
            end if;
            if (sfr_addr = unsigned'("0100001")) then
                sfr_rdata <= cbank(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("0100010")) then
                sfr_rdata <= cbank(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("1100101")) then
                sfr_rdata <= xof(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("1100110")) then
                sfr_rdata <= xof(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("1111000")) then
                sfr_rdata <= mie(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("1000000")) then
                sfr_rdata <= mie(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("0110001")) then
                sfr_rdata <= dseg(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("0110010")) then
                sfr_rdata <= dseg(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("0110011")) then
                sfr_rdata <= dseg1(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("0110100")) then
                sfr_rdata <= dseg1(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("0110101")) then
                sfr_rdata <= sseg(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("0110110")) then
                sfr_rdata <= sseg(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("1000001")) then
                sfr_rdata <= mip(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("1000010")) then
                sfr_rdata <= mip(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("1100001")) then
                sfr_rdata <= xa(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("1100010")) then
                sfr_rdata <= xa(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("1100011")) then
                sfr_rdata <= xa(23 downto 16);
            end if;
            if (sfr_addr = unsigned'("1100100")) then
                sfr_rdata <= xa(31 downto 24);
            end if;
            if (sfr_addr = unsigned'("1110001")) then
                sfr_rdata <= xd(7 downto 0);
            end if;
            if (sfr_addr = unsigned'("1110010")) then
                sfr_rdata <= xd(15 downto 8);
            end if;
            if (sfr_addr = unsigned'("1110011")) then
                sfr_rdata <= xd(23 downto 16);
            end if;
            if (sfr_addr = unsigned'("1110100")) then
                sfr_rdata <= xd(31 downto 24);
            end if;
        end if;
    end process;
    sfr_write: process (clk)
    begin
        if rising_edge(clk) then
          if rst = '1' then
            sa <= "0000000";
            dseg <= "0000000000000000";
            dseg1 <= "0000000000000000";
            sseg <= "0000000000000000";
            xw0 <= "000000000000000000000000";
            xw1 <= "000000000000000000000000";
            cbank <= "0000000000000000";
            xof <= "0000000000000000";
            mie <= "0000000000000000";
            xwctl <= "00000";
            p2 <= "11111111";
            xie <= "00000000";
            mode <= '0';
            lock <= '0';
            mst_mie <= '0';
            mst_mpie <= '0';
          else
            sa <= sfr_addr;
            dseg <= dseg_now;
            dseg1 <= dseg1_now;
            sseg <= sseg_now;
            if (wr = '1') then
                if (sa = unsigned'("0010001")) then
                    xw0(7 downto 0) <= sfr_wdata;
                end if;
                if (sa = unsigned'("0010010")) then
                    xw0(15 downto 8) <= sfr_wdata;
                end if;
                if (sa = unsigned'("0010011")) then
                    xw0(23 downto 16) <= sfr_wdata;
                end if;
                if (sa = unsigned'("0010100")) then
                    xw1(7 downto 0) <= sfr_wdata;
                end if;
                if (sa = unsigned'("0010101")) then
                    xw1(15 downto 8) <= sfr_wdata;
                end if;
                if (sa = unsigned'("0010110")) then
                    xw1(23 downto 16) <= sfr_wdata;
                end if;
                if (sa = unsigned'("0100001")) then
                    cbank(7 downto 0) <= sfr_wdata;
                end if;
                if (sa = unsigned'("0100010")) then
                    cbank(15 downto 8) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1100101")) then
                    xof(7 downto 0) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1100110")) then
                    xof(15 downto 8) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1111000")) then
                    mie(7 downto 0) <= sfr_wdata;
                end if;
                if (sa = unsigned'("1000000")) then
                    mie(15 downto 8) <= sfr_wdata;
                end if;
                if (sa = unsigned'("0010111")) then
                    xwctl <= sfr_wdata(4 downto 0);
                end if;
                if (sa = unsigned'("0100000")) then
                    p2 <= sfr_wdata;
                end if;
                if (sa = unsigned'("0101000")) then
                    xie <= sfr_wdata;
                end if;
                if ((sa = unsigned'("0101001")) and (not (lock = '1'))) then
                    mode <= sfr_wdata(0);
                    lock <= sfr_wdata(7);
                end if;
                if (sa = unsigned'("1101000")) then
                    mst_mie <= sfr_wdata(3);
                    mst_mpie <= sfr_wdata(7);
                end if;
            end if;
            if (trst = '1') then
                xw0 <= unsigned'("000000000000000000000000");
                xw1 <= unsigned'("000000000000000000000000");
                xwctl <= unsigned'("00000");
                cbank <= unsigned'("0000000000000000");
                xie <= unsigned'("00000000");
                dseg <= unsigned'("0000000000000000");
                dseg1 <= unsigned'("0000000000000000");
                sseg <= unsigned'("0000000000000000");
                mie <= unsigned'("0000000000000000");
                xof <= unsigned'("0000000000000000");
                mode <= '0';
                lock <= '0';
                mst_mie <= '0';
                mst_mpie <= '0';
                p2 <= unsigned'("11111111");
            end if;
          end if;
        end if;
    end process;
    wr <= (sfr_wr and (not trst));
    extip <= unsigned'(u1(irq0) & u1(irq4));
    pc <= unsigned'(cbank & fa);
    cpu_rst <= trst;
    cpu_ready <= ready;
    halted <= hold;
end architecture;
