"""Add router no-go areas to an incroute plan: 0.45 mm around every footprint cut-out on Edge.Cuts (the SK6812
reverse-mount windows; the router only keeps the board outline's edge clearance) and around keep-out rule areas.
KiCad python: python3.11 add_nogo.py BOARD.kicad_pcb PLAN.json"""
import sys, json
import pcbnew
from pcbnew import ToMM

b = pcbnew.LoadBoard(sys.argv[1])
plan = json.load(open(sys.argv[2]))
nogo = plan.get('nogo', [])
for fp in b.GetFootprints():
    cuts = [g for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.Edge_Cuts]
    if not cuts or not str(fp.GetFPID().GetLibItemName()).startswith('LED_SK6812'):
        continue
    q = cuts[0].GetBoundingBox()
    for g in cuts[1:]:
        q.Merge(g.GetBoundingBox())
    for lay in ('F.Cu', 'B.Cu'):
        nogo.append([lay, ToMM(q.GetLeft()) - 0.45, ToMM(q.GetTop()) - 0.45, ToMM(q.GetRight()) + 0.45, ToMM(q.GetBottom()) + 0.45])
for z in b.Zones():                     # keep-out rule areas (the core bar's antenna window) plus a track margin
    if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
        q = z.GetBoundingBox()
        for lay in ('F.Cu', 'B.Cu'):
            nogo.append([lay, ToMM(q.GetLeft()) - 0.3, ToMM(q.GetTop()) - 0.3, ToMM(q.GetRight()) + 0.3, ToMM(q.GetBottom()) + 0.3])
plan['nogo'] = nogo
json.dump(plan, open(sys.argv[2], 'w'), indent=1)
