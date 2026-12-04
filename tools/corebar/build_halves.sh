#!/bin/bash
# build_halves.sh PORT_DIR OUT_DIR CORE_BAR_PCB CORE_SCH TOOLS PY CLI
#   Integrated halves (choc-v2-integrated): key board + routed core bar, one project per half.
#   PORT_DIR = Hardware/kicad/original (ported boards), CORE_SCH = core-nrf52-usbc/core-nrf52.kicad_sch,
#   TOOLS = tools/zx66gen + tools/core_usbc + tools/corebar merged (incroute imports gridroute from its directory).
#   OUT_DIR/lib must already hold zx66.pretty / zx66.kicad_sym / zx66core.pretty / zx66core.kicad_sym / 3d.
set -e
PORT=$1; OUT=$2; BAR=$3; CSCH=$4; T=$5; PY=$6; CLI=$7
mkdir -p $OUT/gen
$PY $T/gen_choc.py $PORT $OUT/gen $BAR 2>&1 | grep -v -E "Debug|swig" || true
for SIDE in ${SIDES:-left right}; do
  F=$OUT/$SIDE; mkdir -p $F; cd $F
  cp $OUT/gen/$SIDE/$SIDE.kicad_pcb $SIDE.kicad_pcb
  # schematic: root (keys + core sheets), keys sheet generated from the PCB, core bar sheet from the core rev B sheet
  $PY $T/gen_choc_sch.py $SIDE $SIDE.kicad_pcb $OUT/gen/gen_manifest.json keys.kicad_sch $OUT/lib/zx66.kicad_sym integrated 2>&1 | grep -v -E "Debug|swig" || true
  python3 - <<PY
import sys, json; sys.path.insert(0, '$T'); import rootsheet
ru, su = rootsheet.write('$SIDE.kicad_sch', '$SIDE', 'ZX66 $SIDE - Choc v2, integrated core bar',
                         [('keys', 'keys.kicad_sch', [], 25.4, 30.48, 'right'),
                          ('core', 'core.kicad_sch', rootsheet.INTERFACE, 152.4, 30.48, 'left')],
                         nc=('P0.04', 'P0.08', 'VCC33'))
json.dump([{'project': '$SIDE', 'path': '/%s/%s' % (ru, su['core'])}], open('inst.json', 'w'))
PY
  python3 $T/corebar_sch.py $CSCH core.kicad_sch inst.json >/dev/null; rm -f inst.json core.kicad_sch.refs.json
  $PY $T/bom_post.py . $SIDE 2>&1 | grep bom_post || true
  $PY $T/bom_post.py . keys 2>&1 | grep bom_post || true
  printf '(fp_lib_table\n  (version 7)\n  (lib (name "zx66")(type "KiCad")(uri "${KIPRJMOD}/../lib/zx66.pretty")(options "")(descr "zx66 key-board footprints"))\n  (lib (name "zx66core")(type "KiCad")(uri "${KIPRJMOD}/../lib/zx66core.pretty")(options "")(descr "zx66 core-bar footprints"))\n)\n' > fp-lib-table
  printf '(sym_lib_table\n  (version 7)\n  (lib (name "zx66")(type "KiCad")(uri "${KIPRJMOD}/../lib/zx66.kicad_sym")(options "")(descr "zx66 key-board symbols"))\n  (lib (name "zx66core")(type "KiCad")(uri "${KIPRJMOD}/../lib/zx66core.kicad_sym")(options "")(descr "zx66 core-bar symbols"))\n)\n' > sym-lib-table
  python3 -c "
import sys; sys.path.insert(0,'$T'); import mkpro
mkpro.write_pro('$SIDE.kicad_pro', rules_override={'min_copper_edge_clearance':0.3,'min_clearance':0.15,'min_hole_clearance':0.2})"
  sed -i 's/"clearance": 0.1,/"clearance": 0.15,/' $SIDE.kicad_pro
  { cat $T/zx66_choc.kicad_dru; printf '\n# Core bar USB-C receptacles: pads 1/12 keep 0.25 mm from the NPTH locating posts (PCBWay: >= 0.2 mm).\n(rule "hole_clearance_default"\n  (constraint hole_clearance (min 0.2)))\n'; } > $SIDE.kicad_dru
  $CLI sch export netlist --format kicadsexpr -o $SIDE.net $SIDE.kicad_sch >/dev/null 2>&1
  $PY $T/finish_board.py $SIDE.kicad_pcb $SIDE.net $OUT/lib/zx66.pretty 2>&1 | grep -v -E "Debug|swig" || true
  rm -f $SIDE.net
  for round in 1 2 3; do
    $CLI pcb drc --format json -o pre.json $SIDE.kicad_pcb >/dev/null 2>&1
    python3 $T/connect_unconnected.py pre.json fix.json
    $PY $T/add_nogo.py $SIDE.kicad_pcb fix.json 2>&1 | grep -v -E "Debug|swig" || true
    GR_GRID=0.0625 GR_EDGE=0.3 GR_CLR=${GR_CLR:-0.165} GR_MAXEXP=3000000 $PY $T/incroute.py $SIDE.kicad_pcb fix.json $SIDE.kicad_pcb 2>&1 | grep -E "FAIL|incremental" || true
    $CLI pcb drc --refill-zones --save-board -o refill.rpt $SIDE.kicad_pcb >/dev/null 2>&1; rm -f refill.rpt
  done
  # the connect rounds above count any copper of the net as "connected", so a pad in an isolated cluster looks done;
  # re-join every net that KiCad still reports open in components mode (joins the net's islands to each other)
  echo '{"route": [], "width": {}}' > base.json; $PY $T/add_nogo.py $SIDE.kicad_pcb base.json >/dev/null 2>&1 || true
  for round in 1 2; do
    $CLI pcb drc --format json -o pre.json $SIDE.kicad_pcb >/dev/null 2>&1
    python3 $T/islands_plan.py pre.json base.json ip.json
    GR_GRID=0.0625 GR_EDGE=0.3 GR_CLR=${GR_CLR:-0.165} GR_MAXEXP=3000000 $PY $T/incroute.py $SIDE.kicad_pcb ip.json $SIDE.kicad_pcb 2>&1 | grep -E "FAIL|incremental" || true
    $CLI pcb drc --refill-zones --save-board -o refill.rpt $SIDE.kicad_pcb >/dev/null 2>&1; rm -f refill.rpt
  done
  rm -f pre.json fix.json ip.json
  # ground clean-up as on the core bar: drop GND vias in clearance errors, route orphaned GND pads, drop vias that
  # only hold floating islands
  echo '{"route": [], "width": {}}' > base.json; $PY $T/add_nogo.py $SIDE.kicad_pcb base.json >/dev/null 2>&1 || true
  $CLI pcb drc --format json --severity-all -o drc.json $SIDE.kicad_pcb >/dev/null 2>&1
  $PY $T/drop_bad_vias.py $SIDE.kicad_pcb drc.json 2>&1 | grep -v -E "Debug|swig" || true
  $PY $T/gnd_orphans.py $SIDE.kicad_pcb base.json gplan.json 2>&1 | grep -v -E "Debug|swig" || true
  if ! grep -q '"pairs": \[\]' gplan.json; then
    GR_GRID=0.0625 GR_EDGE=0.3 GR_CLR=${GR_CLR:-0.165} GR_MAXEXP=3000000 $PY $T/incroute.py $SIDE.kicad_pcb gplan.json $SIDE.kicad_pcb 2>&1 | grep -E "FAIL|incremental" || true
  fi
  $PY $T/drop_island_vias.py $SIDE.kicad_pcb 2>&1 | grep -v -E "Debug|swig" || true
  $PY $T/dedupe_vias.py $SIDE.kicad_pcb 2>&1 | grep -v -E "Debug|swig" || true
  rm -f base.json gplan.json
  $CLI pcb drc --format json --severity-all -o drc.json $SIDE.kicad_pcb >/dev/null 2>&1
  $PY $T/nudge_vias.py $SIDE.kicad_pcb drc.json 2>&1 | grep -v -E "Debug|swig" || true
  $CLI pcb drc --format json --severity-all -o drc.json $SIDE.kicad_pcb >/dev/null 2>&1
  $PY $T/drop_dangling.py $SIDE.kicad_pcb drc.json 2>&1 | grep -v -E "Debug|swig" || true
  $CLI pcb drc --format json --severity-all -o drc.json $SIDE.kicad_pcb >/dev/null 2>&1
  $PY $T/snap_ends.py $SIDE.kicad_pcb drc.json 2>&1 | grep -v -E "Debug|swig" || true
  $CLI pcb drc --refill-zones --save-board -o refill.rpt $SIDE.kicad_pcb >/dev/null 2>&1; rm -f refill.rpt
  $CLI pcb drc --schematic-parity --format json --severity-all -o drc.json $SIDE.kicad_pcb >/dev/null 2>&1
  $CLI sch erc --format json --severity-all -o erc.json $SIDE.kicad_sch >/dev/null 2>&1
  echo "== $SIDE"
  N=8 python3 $T/drcsum.py drc.json
  python3 -c "
import json,collections
d=json.load(open('drc.json')); print('PARITY',len(d.get('schematic_parity',[])))
e=json.load(open('erc.json')); c=collections.Counter()
for s in e['sheets']:
    for v in s['violations']: c[(v['type'],v['severity'])]+=1
print('ERC',dict(c))"
done
