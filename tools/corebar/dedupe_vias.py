"""Remove duplicate same-net vias left by repeated routing passes (KiCad: holes_co_located / hole_to_hole): of two
same-net vias closer than 0.6 mm one goes; its tracks, if any, are moved onto the via that stays.
KiCad python: python3.11 dedupe_vias.py BOARD.kicad_pcb"""
import sys
import pcbnew
from pcbnew import FromMM

b = pcbnew.LoadBoard(sys.argv[1])
locked = {it.m_Uuid.AsString() for g in b.Groups() if g.IsLocked() for it in g.GetItems()}
tracks = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK']
vias = [t for t in b.GetTracks() if t.GetClass() == 'PCB_VIA']


def ntracks(v):
    p = v.GetPosition()
    return sum(1 for t in tracks if t.GetNetCode() == v.GetNetCode() and (t.GetStart() == p or t.GetEnd() == p))


gone = set()
for i, a in enumerate(vias):
    for c in vias[i + 1:]:
        if a.m_Uuid.AsString() in gone or c.m_Uuid.AsString() in gone or a.GetNetCode() != c.GetNetCode():
            continue
        d = (a.GetPosition() - c.GetPosition()).EuclideanNorm()
        if d >= FromMM(0.6):
            continue
        # drop the one that is not part of the bar and carries fewer tracks; never one whose tracks would be orphaned
        cand = sorted([a, c], key=lambda v: (v.m_Uuid.AsString() in locked, ntracks(v)))
        v, keep = cand
        if v.m_Uuid.AsString() in locked:
            continue
        if d > 0 and ntracks(v) > 0:        # both carry tracks: move v's track ends onto the kept via
            p, q = v.GetPosition(), keep.GetPosition()
            for t in tracks:
                if t.GetNetCode() == v.GetNetCode():
                    if t.GetStart() == p:
                        t.SetStart(q)
                    if t.GetEnd() == p:
                        t.SetEnd(q)
        gone.add(v.m_Uuid.AsString())
for v in vias:
    if v.m_Uuid.AsString() in gone:
        b.Remove(v)
b.Save(sys.argv[1])
print('removed duplicate vias:', len(gone))
