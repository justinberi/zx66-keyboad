#!/bin/bash
# corebar_build.sh WORKDIR CORE_PCB ZX66CORE_PRETTY PY CLI TOOLS
#   WORKDIR holds core-bar.kicad_sch / core.kicad_sch / core-bar.kicad_pro (+ lib tables); TOOLS = a directory with
#   tools/zx66gen, tools/core_usbc and tools/corebar merged (incroute imports gridroute from its own directory).
set -e
W=$1; CORE=$2; PRETTY=$3; PY=$4; CLI=$5; T=$6
cd $W
fill() { $PY -c "
import pcbnew
b=pcbnew.LoadBoard('core-bar.kicad_pcb'); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save('core-bar.kicad_pcb')" >/dev/null 2>&1 || true; }
route() { GR_GRID=0.0625 GR_EDGE=0.3 GR_CLR=${GR_CLR:-0.165} GR_MAXEXP=3000000 $PY $T/incroute.py core-bar.kicad_pcb $1 core-bar.kicad_pcb 2>&1 | grep -v -E "Debug|swig|note:" | grep -E "FAIL|incremental" || true; }
$CLI sch export netlist --format kicadsexpr -o core-bar.net core-bar.kicad_sch >/dev/null
$PY $T/corebar_pcb.py $CORE core-bar.net core-bar.kicad_pcb $PRETTY 2>&1 | grep -v -E "Debug|swig" | grep -v "^route order" || true
fill
route gnd_first.json
route plan.json
fill
for round in 1 2 3 4 5 6; do
  if [ $round = 3 ]; then
    STITCH_MARGIN=0.4 $PY $T/stitch.py core-bar.kicad_pcb 2.0 2>&1 | grep -v -E "Debug|swig" || true
    fill
  fi
  $CLI pcb drc --format json --severity-all -o rn.json core-bar.kicad_pcb >/dev/null 2>&1
  python3 $T/ratsnest_plan.py rn.json plan.json rplan.json
  if grep -q '"pairs": \[\]' rplan.json; then [ $round -ge 3 ] && break; continue; fi
  route rplan.json
  fill
done
$CLI pcb drc --format json --severity-all -o drc.json core-bar.kicad_pcb >/dev/null 2>&1
$PY $T/drop_bad_vias.py core-bar.kicad_pcb drc.json 2>&1 | grep -v -E "Debug|swig" || true
$PY $T/gnd_orphans.py core-bar.kicad_pcb plan.json gplan.json 2>&1 | grep -v -E "Debug|swig" || true
if ! grep -q '"pairs": \[\]' gplan.json; then route gplan.json; fi
fill
python3 $T/gnd_rescue.py $W/core-bar.kicad_pcb $PY $CLI 2>&1 | grep -v -E "Debug|swig" || true
$CLI pcb drc --format json --severity-all -o drc.json core-bar.kicad_pcb >/dev/null 2>&1
$PY $T/bridge_gaps.py core-bar.kicad_pcb drc.json 0.5 2>&1 | grep -v -E "Debug|swig" || true
$CLI pcb drc --format json --severity-all -o drc.json core-bar.kicad_pcb >/dev/null 2>&1
$PY $T/nudge_vias.py core-bar.kicad_pcb drc.json 2>&1 | grep -v -E "Debug|swig" || true
$PY $T/drop_island_vias.py core-bar.kicad_pcb 2>&1 | grep -v -E "Debug|swig" || true
$CLI pcb drc --format json --severity-all -o drc.json core-bar.kicad_pcb >/dev/null 2>&1
$PY $T/drop_dangling.py core-bar.kicad_pcb drc.json 2>&1 | grep -v -E "Debug|swig" || true
$CLI pcb drc --refill-zones --save-board -o refill.rpt core-bar.kicad_pcb >/dev/null 2>&1; rm -f refill.rpt
$CLI pcb drc --schematic-parity --format json --severity-all -o drc.json core-bar.kicad_pcb >/dev/null 2>&1
N=12 python3 $T/drcsum.py drc.json
python3 -c "
import json; d=json.load(open('drc.json')); print('PARITY', len(d.get('schematic_parity', [])))"
