"""Snap track ends that stop just outside a pad of their own net into that pad.

The grid router sometimes ends a track a few hundredths of a mm off a pad (the copper overlaps, but the end point is
outside the pad shape, and KiCad only connects a track whose end lies in the pad). The end (and the ends of any
tracks / via sharing it) is moved to the nearest point 0.05 mm inside the pad's box; only ends within 0.35 mm of
the pad are touched.

Only pads that KiCad's DRC lists in an unconnected pair are looked at, and nothing in a locked group (the routed
core bar) is moved.

KiCad python: python3.11 snap_ends.py BOARD.kicad_pcb DRC.json
"""
import json
import sys
import pcbnew
from pcbnew import FromMM, VECTOR2I

b = pcbnew.LoadBoard(sys.argv[1])
d = json.load(open(sys.argv[2]))
want = {it['uuid'] for u in d.get('unconnected_items', []) for it in u['items'] if it['description'].startswith('Pad ')}


LOCKED = {it.m_Uuid.AsString() for g in b.Groups() if g.IsLocked() for it in g.GetItems()}   # routed core bar


def free(o):
    return o.m_Uuid.AsString() not in LOCKED


tracks = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK' and free(t)]
vias = [t for t in b.GetTracks() if t.GetClass() == 'PCB_VIA']
pads = [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetCode() > 0 and p.m_Uuid.AsString() in want]
REACH, IN = FromMM(0.35), FromMM(0.05)
moved = 0
for p in pads:
    bb = p.GetBoundingBox()
    big = pcbnew.BOX2I(bb.GetPosition(), bb.GetSize()); big.Inflate(REACH)
    for t in tracks:
        if t.GetNetCode() != p.GetNetCode() or not p.IsOnLayer(t.GetLayer()):
            continue
        for k in ('s', 'e'):
            e = t.GetStart() if k == 's' else t.GetEnd()
            if not big.Contains(e) or p.HitTest(e, 0):
                continue
            # already joined to something else at this point? then it is not a dangling approach to the pad
            others = [o for o in tracks if o is not t and o.GetNetCode() == t.GetNetCode() and o.GetLayer() == t.GetLayer()
                      and (o.GetStart() == e or o.GetEnd() == e)]
            via_here = [v for v in vias if v.GetPosition() == e and v.GetNetCode() == t.GetNetCode()]
            if via_here:
                continue
            q = VECTOR2I(min(max(e.x, bb.GetLeft() + IN), bb.GetRight() - IN), min(max(e.y, bb.GetTop() + IN), bb.GetBottom() - IN))
            if not p.HitTest(q, 0):
                q = p.GetPosition()
            for o in [t] + others:
                if o.GetStart() == e:
                    o.SetStart(q)
                if o.GetEnd() == e:
                    o.SetEnd(q)
            moved += 1
b.Save(sys.argv[1])
print('snapped track ends into pads:', moved)
