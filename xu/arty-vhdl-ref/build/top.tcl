# top.tcl — generated: the Vivado flow for this design ([board-14]).
# `vivado -mode batch -source top.tcl`; the Makefile does that.
create_project -force -name top -part xc7a100tcsg324-1
set_msg_config -id {Common 17-55} -new_severity {Warning}
set_param general.maxThreads 8

read_verilog {powerdrive_arty.v}
read_verilog {top.v}
read_xdc {top.xdc}

read_vhdl -vhdl2008 -library work {ref/T51_Pack.vhd}
read_vhdl -vhdl2008 -library work {ref/T51_ALU.vhd}
read_vhdl -vhdl2008 -library work {ref/T51_MD.vhd}
read_vhdl -vhdl2008 -library work {ref/T51_RAM.vhd}
read_vhdl -vhdl2008 -library work {ref/T51.vhd}
read_vhdl -vhdl2008 -library work {ref/t51_ref_wrap.vhd}

set ipdir [file normalize ip/mig7series]
proc l8_slurp {p} { set h [open $p r]; set d [read $h]; close $h; return $d }
if {[file exists $ipdir/mig7series.dcp] && [file exists $ipdir/mig7series.prj] && [l8_slurp $ipdir/mig7series.prj] eq [l8_slurp mig7series.prj]} {
  read_ip $ipdir/mig7series.xci
  puts "mig7series: reusing the synthesized core in $ipdir"
} else {
  file mkdir ip
  create_ip -name mig_7series -vendor xilinx.com -library ip -module_name mig7series -dir ip
  set_property CONFIG.XML_INPUT_FILE [file normalize mig7series.prj] [get_ips mig7series]
  generate_target all [get_ips mig7series]
  synth_ip [get_ips mig7series]
  file copy -force mig7series.prj $ipdir/mig7series.prj
}

synth_design -top top -part xc7a100tcsg324-1
set l8_grp {}
lappend l8_grp [get_clocks -quiet -include_generated_clocks clk100]
lappend l8_grp [get_clocks -quiet -include_generated_clocks eth_rx_clk]
lappend l8_grp [get_clocks -quiet -include_generated_clocks eth_tx_clk]
for {set l8_i 0} {$l8_i < [llength $l8_grp]} {incr l8_i} {
  set l8_keep {}
  foreach l8_c [lindex $l8_grp $l8_i] {
    set l8_later 0
    for {set l8_j [expr {$l8_i + 1}]} {$l8_j < [llength $l8_grp]} {incr l8_j} { if {[lsearch -exact [lindex $l8_grp $l8_j] $l8_c] >= 0} { set l8_later 1 } }
    if {!$l8_later} { lappend l8_keep $l8_c }
  }
  lset l8_grp $l8_i $l8_keep
}
foreach l8_a $l8_grp { foreach l8_b $l8_grp {
  if {$l8_a eq $l8_b || [llength $l8_a] == 0 || [llength $l8_b] == 0} continue
  foreach l8_d $l8_b { set_max_delay -datapath_only -from [get_clocks $l8_a] -to [get_clocks $l8_d] [get_property PERIOD [get_clocks $l8_d]] }
} }
set l8_sync0 [get_cells -hier -regexp {.*_sync0_reg(\[[0-9]+\])?$}]
if {[llength $l8_sync0] > 0} {
  set_property ASYNC_REG TRUE $l8_sync0
  set_property ASYNC_REG TRUE [get_cells -hier -regexp {.*_sync1_reg(\[[0-9]+\])?$}]
  foreach l8_c $l8_sync0 {
    set l8_ck [get_clocks -of_objects [get_pins -of_objects $l8_c -filter {REF_PIN_NAME == C}]]
    if {[llength $l8_ck] > 0} { set_max_delay -datapath_only -from [get_clocks] -to $l8_c [get_property PERIOD [lindex $l8_ck 0]] }
  }
}
set_false_path -from [get_cells -hier -filter {NAME =~ *_xfifo*_mem/mem_reg* && IS_PRIMITIVE}]
report_utilization -file top_utilization_synth.rpt
write_checkpoint -force top_synth.dcp
# probes ([debug-28]): capture cores, only when asked for (`make synth-probes`)
if {[info exists ::env(L8_PROBES)]} { source top_probes.tcl }

opt_design
# the previous route as the reference: what did not change keeps its place
write_checkpoint -force top_opt.dcp
set l8_quick [info exists ::env(L8_QUICK)]
set l8_incr [expr {[file exists top_route.dcp] && !$l8_quick}]
set l8_pd {}
set l8_rd {}
if {$l8_quick} { puts "L8_QUICK: an iteration bitstream -- a fresh placement, no physical optimization" }
if {$l8_incr} { read_checkpoint -incremental top_route.dcp }
if {[catch {place_design {*}$l8_pd} l8_err]} {
  if {!$l8_incr} { error $l8_err }
  puts "incremental placement failed -- placing from scratch: $l8_err"
  close_design
  open_checkpoint top_opt.dcp
  place_design {*}$l8_pd
  set l8_incr 0
}
if {!$l8_quick} {
  set l8_wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
  if {$l8_wns ne "" && $l8_wns < 0} {
    puts "setup is missed by $l8_wns ns after placement -- post-place physical optimization"
    phys_opt_design -directive AggressiveExplore
  }
}
if {[catch {route_design {*}$l8_rd} l8_err]} {
  if {!$l8_incr} { error $l8_err }
  puts "routing after the incremental placement failed -- placing and routing from scratch: $l8_err"
  close_design
  open_checkpoint top_opt.dcp
  place_design {*}$l8_pd
  route_design {*}$l8_rd
}
for {set l8_k 0} {$l8_k < 3 && !$l8_quick} {incr l8_k} {
  set l8_wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
  if {$l8_wns eq "" || $l8_wns >= 0} break
  puts "setup is missed by $l8_wns ns after routing -- post-route physical optimization, round $l8_k"
  phys_opt_design -directive AggressiveExplore
}
for {set l8_k 0} {$l8_k < 2} {incr l8_k} {
  set l8_whs [get_property SLACK [get_timing_paths -max_paths 1 -hold]]
  if {$l8_whs eq "" || $l8_whs >= 0} break
  puts "hold is missed by $l8_whs ns after routing -- the hold repair, round $l8_k"
  phys_opt_design -directive AggressiveExplore
}
report_timing_summary -file top_timing.rpt
if {[catch {report_cdc -details -file top_cdc.rpt}] == 0} {
  set l8_fh [open top_cdc.rpt r]; set l8_t [read $l8_fh]; close $l8_fh
  puts "l8: report_cdc: [regexp -all {Critical} $l8_t] critical, [regexp -all {Warning} $l8_t] warning line(s) -- top_cdc.rpt"
}
report_utilization -file top_utilization.rpt
write_checkpoint -force top_route.dcp
if {[info exists ::env(L8_PROBES)]} { write_debug_probes -force top.ltx }

write_bitstream -force top.bit
exit
