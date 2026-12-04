#!/bin/bash
# finish_side.sh SIDE ROUTED_PCB FINAL_DIR MANIFEST TOOLS PY CLI
set -e
SIDE=$1; ROUTED=$2; F=$3; MAN=$4; T=$5; PY=$6; CLI=$7
mkdir -p $F/$SIDE $F/lib
cd $F/$SIDE
cp $ROUTED $SIDE.kicad_pcb
$PY $T/cleanup.py $SIDE.kicad_pcb 2>&1 | grep -v -E "Debug|swig" || true
$PY $T/gen_choc_sch.py $SIDE $SIDE.kicad_pcb $MAN $SIDE.kicad_sch $F/lib/zx66.kicad_sym 2>&1 | grep -v -E "Debug|swig" || true
$CLI sch export netlist --format kicadsexpr -o $SIDE.net $SIDE.kicad_sch >/dev/null 2>&1
$PY $T/finish_board.py $SIDE.kicad_pcb $SIDE.net $F/lib/zx66.pretty 2>&1 | grep -v -E "Debug|swig" || true
rm -f $SIDE.net
python3 -c "
import sys; sys.path.insert(0,'$T'); import mkpro
mkpro.write_pro('$SIDE.kicad_pro', rules_override={'min_copper_edge_clearance':0.3,'min_clearance':0.15})"
sed -i 's/"clearance": 0.1,/"clearance": 0.15,/' $SIDE.kicad_pro
cp $T/zx66_choc.kicad_dru $SIDE.kicad_dru
printf '(fp_lib_table\n  (version 7)\n  (lib (name "zx66")(type "KiCad")(uri "${KIPRJMOD}/../lib/zx66.pretty")(options "")(descr "zx66 Choc v2 footprints"))\n)\n' > fp-lib-table
printf '(sym_lib_table\n  (version 7)\n  (lib (name "zx66")(type "KiCad")(uri "${KIPRJMOD}/../lib/zx66.kicad_sym")(options "")(descr "zx66 Choc v2 symbols"))\n)\n' > sym-lib-table
$PY $T/bom_post.py . $SIDE 2>&1 | grep bom_post
$CLI pcb drc --format json -o pre.json $SIDE.kicad_pcb >/dev/null 2>&1
python3 $T/connect_unconnected.py pre.json fix.json
GR_GRID=0.0625 GR_EDGE=0.3 $PY $T/incroute.py $SIDE.kicad_pcb fix.json $SIDE.kicad_pcb 2>&1 | grep -E "FAIL|incremental" || true
rm -f pre.json fix.json
$CLI pcb drc --refill-zones --save-board -o refill.rpt $SIDE.kicad_pcb >/dev/null 2>&1; rm -f refill.rpt
$CLI pcb drc --schematic-parity --format json --severity-all -o drc.json $SIDE.kicad_pcb >/dev/null 2>&1
$CLI sch erc --format json --severity-all -o erc.json $SIDE.kicad_sch >/dev/null 2>&1
N=8 python3 $T/drcsum.py drc.json
python3 -c "
import json,collections
d=json.load(open('drc.json')); print('PARITY',len(d.get('schematic_parity',[])))
e=json.load(open('erc.json')); c=collections.Counter()
for s in e['sheets']:
    for v in s['violations']: c[(v['type'],v['severity'])]+=1
print('ERC',dict(c))"
