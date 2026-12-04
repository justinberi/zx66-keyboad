#!/bin/bash
# pcbway_check.sh BOARD_DIR NAME OUTDIR EDGE  -- DRC a copy of the board with PCBWay standard-capability minimums
set -e
D=$1; N=$2; O=$3; EDGE=${4:-0.25}; T=$(dirname $0)
mkdir -p $O/$N; cp $D/$N.kicad_pcb $O/$N/; cp $D/$N.kicad_pro $O/$N/; cp $D/fp-lib-table $D/sym-lib-table $O/$N/ 2>/dev/null || true
sed -i "s#\${KIPRJMOD}/\.\./lib#$D/../lib#g; s#\${KIPRJMOD}/\.\./\.\./lib#$D/../../lib#g" $O/$N/fp-lib-table $O/$N/sym-lib-table 2>/dev/null || true
python3 - "$O/$N/$N.kicad_pro" "$EDGE" <<'PY'
import json,sys
p,edge=sys.argv[1],float(sys.argv[2]); d=json.load(open(p))
r=d['board']['design_settings']['rules']
r.update({'min_track_width':0.1,'min_clearance':0.1,'min_via_annular_width':0.15,'min_through_hole_diameter':0.2,
          'min_via_diameter':0.5,'min_hole_clearance':0.2,'min_hole_to_hole':0.25,'min_copper_edge_clearance':edge,
          'min_text_height':0.8,'min_text_thickness':0.15,'min_silk_clearance':0.0})
sev=d['board']['design_settings'].setdefault('rule_severities',{})
sev.update({'text_height':'error','text_thickness':'error','silk_overlap':'ignore','silk_over_copper':'ignore','silk_edge_clearance':'ignore',
            'lib_footprint_issues':'ignore','lib_footprint_mismatch':'ignore','track_dangling':'warning','via_dangling':'warning'})
for c in d['net_settings']['classes']: c['clearance']=max(c.get('clearance',0.1),0.1)
json.dump(d,open(p,'w'),indent=1)
PY
# the netclass/custom rules of the design stay (they are stricter); PCBWay limits are the floor
cp $D/$N.kicad_dru $O/$N/ 2>/dev/null || true
$CLI pcb drc --refill-zones --format json --severity-error -o $O/$N/drc.json $O/$N/$N.kicad_pcb >/dev/null 2>&1
python3 -c "
import json,collections; d=json.load(open('$O/$N/drc.json'))
c=collections.Counter(v['type'] for v in d['violations'] if v['severity']=='error')
print('%-12s edge>=%s  errors:' % ('$N','$EDGE'), dict(c) if c else 'none')"
