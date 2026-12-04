"""Remove GND vias that KiCad DRC reports in a clearance / hole-clearance error (router grid rounding or a stitching
via squeezed next to a later track); gnd_orphans.py reconnects anything that loses its ground.
KiCad python: python3.11 drop_bad_vias.py BOARD DRC.json"""
import sys, json
import pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
d = json.load(open(sys.argv[2]))
bad = set()
for v in d['violations']:
    if v['severity'] == 'error' and v['type'] in ('clearance', 'hole_clearance', 'hole_to_hole'):
        for it in v['items']:
            if it['description'].startswith('Via [GND]'):
                bad.add(it['uuid'])
LOCKED = {it.m_Uuid.AsString() for g in b.Groups() if g.IsLocked() for it in g.GetItems()}
n = 0
for t in list(b.GetTracks()):
    if t.m_Uuid.AsString() in LOCKED:
        continue                # a locked group (the routed core bar) stays as designed
    if t.GetClass() == 'PCB_VIA' and t.m_Uuid.AsString() in bad:
        print('  drop GND via at (%.2f, %.2f)' % (pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)))
        b.Remove(t); n += 1
if n:
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(sys.argv[1])
print('dropped GND vias:', n)
