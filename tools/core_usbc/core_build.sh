#!/bin/bash
# core_build.sh PORT_PCB WORKDIR CHOC_PRETTY KICAD_FP PY CLI TOOLS
set -e
PORT=$1; W=$2; CP=$3; KFP=$4; PY=$5; CLI=$6; T=$7
mkdir -p $W; cd $W
cp $(dirname $PORT)/core-nrf52.kicad_pro core.kicad_pro; cp $(dirname $PORT)/core-nrf52.kicad_dru core.kicad_dru
# rev B follows the PCBWay-safe 0.3 mm copper-to-edge rule (the port keeps the original 0.15 mm)
python3 -c "
import json; p='core.kicad_pro'; d=json.load(open(p)); d['board']['design_settings']['rules']['min_copper_edge_clearance']=0.3; json.dump(d,open(p,'w'),indent=2)"
$PY $T/core_usbc.py $PORT core.kicad_pcb $CP $KFP 2>&1 | grep -v -E "Debug|swig" || true
$PY $T/core_models.py core.kicad_pcb $W/lib/3d 2>&1 | grep -v -E "Debug|swig" || true
# rip the changed nets and anything of another net under the new connector
$PY - <<PY 2>&1 | grep -v -E "Debug|swig" || true
import pcbnew
b=pcbnew.LoadBoard('core.kicad_pcb'); n=0
# C6/C7 (crystal load caps) are not listed: placed clear of all copper, ripping around them would cut the Reserve fan-out
new=['J2','R11','R12','R13','R14','U5','D58','D59','D60','D61','C1','C2','C3','C4','C5','R15','TP5','FID1','FID2','FID3','U3','U6','C8','C9','R16',
     'U7','U8','U9','D62','R17','R18','R19','R20','C10','C11']
boxes=[]
touched=set()
for r in new:
    fp=b.FindFootprintByReference(r)
    bb=fp.GetBoundingBox(False); bb.Inflate(pcbnew.FromMM(0.35))
    th=any(p.HasHole() and p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH for p in fp.Pads())
    boxes.append((bb, None if th else (pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu)))
def hits(t, bb, L):
    if not t.GetBoundingBox().Intersects(bb):
        return False
    if L is None or t.GetClass()=='PCB_VIA':
        return True
    return t.GetLayer()==L
esd=[b.FindFootprintByReference(r).GetPosition() for r in ('U5','U6')]
efuse=[b.FindFootprintByReference(r) for r in ('U7','U8')]
def own(t):       # hand-made GND via + stub under the ESD clamps U5/U6, fan-out stubs + pad via of U7/U8, J1 crossover (core_usbc.py): keep
    if t.GetNetname()=='GND' and any((t.GetBoundingBox().GetCenter()-c).EuclideanNorm() < pcbnew.FromMM(1.0) for c in esd):
        return True
    cc=t.GetBoundingBox().GetCenter()
    if t.GetNetname() in ('D+','D-') and 28.0 <= pcbnew.ToMM(cc.x) <= 31.6 and 24.8 <= pcbnew.ToMM(cc.y) <= 28.4:
        return True
    return any((t.GetBoundingBox().GetCenter()-e.GetPosition()).EuclideanNorm() < pcbnew.FromMM(1.6)
               and t.GetNetname() in {p.GetNetname() for p in e.Pads()} for e in efuse)
# review 11: the original VBUS copper is split by what it now feeds instead of being ripped whole:
#  - J3 pin 3 -> LED2 pin 1 (top layer, along the bottom edge) is now the switched LED rail VCC_RGB
#  - the R3 / Q2 / D57 / U2 / VBus_LED cluster (top layer, x 33.9-44.3, y 31.9-39.2) stays VBUS
#  - everything else (main USB connector to the nRF VBUS pin) is ripped (now USB_VBUS_IN / USB_VBUS)
RGBSEG=[((40.75,58.66),(40.75,60.25)),((40.75,60.25),(39.56,61.44)),((39.56,61.44),(35.49,61.44)),((35.49,61.44),(31.37,57.32)),
        ((31.37,57.32),(30.25,58.44)),((30.25,58.44),(29.65,58.44))]
def at(p, q):
    return abs(pcbnew.ToMM(p.x)-q[0]) < 0.06 and abs(pcbnew.ToMM(p.y)-q[1]) < 0.06
def rgbseg(t):
    return t.GetClass()!='PCB_VIA' and any((at(t.GetStart(),a) and at(t.GetEnd(),c)) or (at(t.GetStart(),c) and at(t.GetEnd(),a)) for a, c in RGBSEG)
def cluster(t):
    if t.GetClass()=='PCB_VIA' or t.GetLayer()!=pcbnew.F_Cu:
        return False
    return all(33.9 <= pcbnew.ToMM(p.x) <= 44.3 and 31.9 <= pcbnew.ToMM(p.y) <= 39.2 for p in (t.GetStart(), t.GetEnd()))
vcc_rgb=b.FindNet('VCC_RGB')
for t in list(b.GetTracks()):
    nm=t.GetNetname()
    if own(t):
        continue
    if nm=='VBUS' and rgbseg(t):
        t.SetNet(vcc_rgb); nm='VCC_RGB'
    over=any(hits(t, bb, L) for bb, L in boxes)
    # D+/D- re-routed from J1 down past U6 (U6 sits on the original B.Cu pair, 0.3 mm apart, no room for a via to reach
    # it); below y = 34 the original pair to the module (its tight pad-29/31 fan-out) is kept
    usbdata = nm in ('D+','D-') and pcbnew.ToMM(t.GetBoundingBox().GetCenter().y) < 34.0
    if (nm=='VBUS' and not cluster(t)) or nm in ('USB_VBUS','LINK_VBUS') or usbdata or (over and not nm.startswith('LINK')):
        b.Remove(t); n+=1; touched.add(nm)
import json
plan=json.load(open('plan.json'))
for nm in sorted(touched):
    if nm and nm!='GND' and nm not in plan['route']:
        plan['route'].append(nm)
json.dump(plan, open('plan.json','w'), indent=1)
print('rejoin nets:', sorted(touched))
b.Save('core.kicad_pcb'); print('ripped',n)
PY
$PY -c "
import pcbnew
b=pcbnew.LoadBoard('core.kicad_pcb'); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save('core.kicad_pcb')" 2>/dev/null || true
python3 $T/kicad_dangling.py $W/core.kicad_pcb $PY $CLI NRF_VDD,GND,VBUS,POWER_PIN
GR_GRID=0.0625 GR_MAXEXP=3000000 $PY $T/incroute.py core.kicad_pcb $W/plan.json core.kicad_pcb 2>&1 | grep -v -E "Debug|swig|note:" | grep -E "FAIL|incremental" || true
$PY -c "
import pcbnew
b=pcbnew.LoadBoard('core.kicad_pcb'); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save('core.kicad_pcb')" 2>/dev/null || true
python3 $T/kicad_dangling.py $W/core.kicad_pcb $PY $CLI LINK_DP,LINK_DN,LINK_VBUS,LINK_CC1,LINK_CC2,USB_VBUS,VBUS 33,17,64,34
for round in 1 2 3 4 5 6; do
  if [ $round = 4 ]; then
    STITCH_MARGIN=0.4 $PY $T/stitch.py core.kicad_pcb 1.5 2>&1 | grep -v -E "Debug|swig" || true
    $PY -c "
import pcbnew
b=pcbnew.LoadBoard('core.kicad_pcb'); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save('core.kicad_pcb')" 2>/dev/null || true
  fi
  $CLI pcb drc --format json --severity-all -o rn.json core.kicad_pcb >/dev/null 2>&1
  python3 $T/ratsnest_plan.py rn.json plan.json rplan.json
  if grep -q '"pairs": \[\]' rplan.json; then [ $round -ge 4 ] && break; continue; fi
  GR_GRID=0.0625 GR_MAXEXP=3000000 $PY $T/incroute.py core.kicad_pcb $W/rplan.json core.kicad_pcb 2>&1 | grep -v -E "Debug|swig|note:" | grep -E "FAIL|incremental" || true
done
$PY -c "
import pcbnew
b=pcbnew.LoadBoard('core.kicad_pcb'); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save('core.kicad_pcb')" 2>/dev/null || true
# GND vias in a clearance error are dropped; GND pads whose fill island got boxed in by later routes are routed
# to the main ground (review 7)
$CLI pcb drc --format json --severity-all -o drc.json core.kicad_pcb >/dev/null 2>&1
$PY $T/drop_bad_vias.py core.kicad_pcb drc.json 2>&1 | grep -v -E "Debug|swig" || true
$PY $T/gnd_orphans.py core.kicad_pcb plan.json gplan.json 2>&1 | grep -v -E "Debug|swig" || true
if ! grep -q '"pairs": \[\]' gplan.json; then
  GR_GRID=0.0625 GR_MAXEXP=3000000 $PY $T/incroute.py core.kicad_pcb $W/gplan.json core.kicad_pcb 2>&1 | grep -v -E "Debug|swig|note:" | grep -E "FAIL|incremental" || true
fi
$PY -c "
import pcbnew
b=pcbnew.LoadBoard('core.kicad_pcb'); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save('core.kicad_pcb')" 2>/dev/null || true
python3 $T/gnd_rescue.py $W/core.kicad_pcb $PY $CLI 2>&1 | grep -v -E "Debug|swig" || true
$CLI pcb drc --format json --severity-all -o drc.json core.kicad_pcb >/dev/null 2>&1
$PY $T/bridge_gaps.py core.kicad_pcb drc.json 0.5 2>&1 | grep -v -E "Debug|swig" || true
# trim the old UART tails beyond the new junctions: split at tees first so only free ends are removed
SAFE=1 python3 $T/kicad_dangling.py $W/core.kicad_pcb $PY $CLI P0.22,P1.00 33,17,64,40
# review 11: rip leftovers (VBAT / USB_VBUS_IN / LDO input stubs); the two old UART tails stay (tracks join them part-way)
SAFE=1 python3 $T/kicad_dangling.py $W/core.kicad_pcb $PY $CLI 'VBAT,USB_VBUS_IN,Net-(D57-C),P0.22,P1.00'
cat >> core.kicad_dru <<'DRU'

# USB-C receptacle (TYPE-C 16PIN 2MD(073), LCSC C2765186): pads 1/12 (outer GND) are 0.08 mm shorter on the
# locating-post side than the vendor pattern, so they keep 0.25 mm from the NPTH posts (PCBWay: >= 0.2 mm).
(rule "hole_clearance_default"
  (constraint hole_clearance (min 0.2)))
DRU
python3 -c "
import json; p='core.kicad_pro'; d=json.load(open(p)); d['board']['design_settings']['rules']['min_hole_clearance']=0.2; json.dump(d,open(p,'w'),indent=2)"
$CLI pcb drc --format json --severity-all -o drc.json core.kicad_pcb >/dev/null 2>&1
$CLI pcb drc --format json --severity-all -o drc.json core.kicad_pcb >/dev/null 2>&1
N=12 python3 $T/drcsum.py drc.json
