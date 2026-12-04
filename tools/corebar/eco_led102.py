"""ECO on the routed core bar: LED102 SK6812MINI-E (reverse mount) -> WS2812B-B-V6 (5050), SWD pad labels.

KiCad python:  python3.11 eco_led102.py CORE-BAR.kicad_pcb ZX66CORE_PRETTY PLAN_OUT.json

Why: the SK6812MINI-E's data input needs 0.7 x VDD (~3.1-3.2 V on the 4.4-4.6 V VCC_RGB rail), more than the nRF's
3.3 V output guarantees (VOH >= 2.9 V).  The WS2812B-V6 needs 0.55 x VDD (~2.5 V).  It is the part core rev B used.

Keeps the verified routing of the bar and only touches the LED corner:
  * LED102 replaced in place (same schematic link and pad nets), 5050 footprint at bar (72.0, 10.0) on the back;
    R116 moved to (69.6, 14.0) / 90 deg, out of the bigger body's way
  * removed: every track of LED2_DOUT, P0.20 and RESET, the unlocked tracks of RGB_OUT, and any VCC_RGB track,
    GND via or GND track inside the new LED / R116 area (the interface vias are locked and stay)
  * SWD test pads TP101-TP104: the four overlapping references hidden, the signal name printed beside each pad
Writes an incroute plan (PLAN_OUT) that routes those nets again; corebar_build.sh's clean-up steps follow.
Ran on the bar before the designator clean-up (rename_pcb.py), so it uses the old net names.
"""
import sys, json
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

BX, BY = 20.0, 20.0
pcb, pretty, plan_out = sys.argv[1:4]
b = pcbnew.LoadBoard(pcb)


def V(x, y):
    return VECTOR2I(FromMM(BX + x), FromMM(BY + y))


# SWD pad labels (before the LED swap: swig loses the type of footprints listed after a b.Add)
for i in range(4):
    tp = [f for f in b.GetFootprints() if f.GetReference() == 'TP%d' % (101 + i)][0]
    tp.Reference().SetVisible(False)
    vt = tp.Value()
    vt.SetVisible(True); vt.SetLayer(pcbnew.F_SilkS)
    vt.SetTextSize(VECTOR2I(FromMM(1.0), FromMM(1.0))); vt.SetTextThickness(FromMM(0.15))
    vt.SetTextAngleDegrees(0)
    x = ToMM(tp.GetPosition().x) - BX
    left = x < 44.6
    vt.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT if left else pcbnew.GR_TEXT_H_ALIGN_LEFT)
    vt.SetPosition(VECTOR2I(tp.GetPosition().x + FromMM(-1.0 if left else 1.0), tp.GetPosition().y))
r116 = [f for f in b.GetFootprints() if f.GetReference() == 'R116'][0]
old = [f for f in b.GetFootprints() if f.GetReference() == 'LED102'][0]
nets = {p.GetNumber(): p.GetNet() for p in old.Pads()}
path = old.GetPath()
new = pcbnew.PCB_IO_KICAD_SEXPR().FootprintLoad(pretty, 'LED-SMD_4P-L5.0-W5.0-BL_TC5050RGB')
new.SetFPIDAsString('zx66core:LED-SMD_4P-L5.0-W5.0-BL_TC5050RGB')
new.SetReference('LED102'); new.SetValue('WS2812B-B-V6')
for k, v in dict(LCSC='C52941391', MPN='WS2812B-B-V6', Manufacturer='Worldsemi',
                 Datasheet='https://item.szlcsc.com/datasheet/WS2812E/150448.html').items():
    new.SetField(k, v)
    f = new.GetField(k)
    if f and k != 'Datasheet':
        f.SetVisible(False)
new.GetField('Datasheet').SetVisible(False)
new.SetPath(path)
b.Remove(old)
b.Add(new)
new.SetPosition(V(72.0, 10.0))
new.Flip(new.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
new.SetOrientationDegrees(0)
new.SetPosition(V(72.0, 10.0))
for p in new.Pads():
    if p.GetNumber() in nets:
        p.SetNet(nets[p.GetNumber()])
r116.SetOrientationDegrees(90)
r116.SetPosition(V(69.6, 14.0))

# copper to clear: the new parts' areas (+ margin)
areas = []
for fp in (new, r116):
    bb = fp.GetBoundingBox(False)
    bb.Inflate(FromMM(0.5))
    areas.append(bb)
RIP_ALL = {'/core/LED2_DOUT', '/core/P0.20', '/core/RESET'}
removed = 0
for t in list(b.GetTracks()):
    n = t.GetNetname()
    hit = any(a.Intersects(t.GetBoundingBox()) for a in areas)
    on_back = t.GetClass() == 'PCB_VIA' or t.GetLayer() == pcbnew.B_Cu
    if t.IsLocked():
        continue
    if n in RIP_ALL or n == 'RGB_OUT' or (hit and on_back and n in ('VCC_RGB', 'GND')):
        b.Remove(t); removed += 1
    elif hit and on_back:
        print('WARNING: %s %s of %s crosses the new LED / R116 area' % (t.GetClass(), t.GetLayerName() if t.GetClass() == 'PCB_TRACK' else '', n))

b.Save(pcb)
print('LED102 -> WS2812B-B-V6, removed %d tracks/vias' % removed)
route = ['/core/P0.20', '/core/LED2_DOUT', 'RGB_OUT', 'VCC_RGB', '/core/RESET']
json.dump({'rip': [], 'route': route, 'connect': {}, 'width': {'VCC_RGB': 0.5}, 'nogo': []}, open(plan_out, 'w'), indent=1)
