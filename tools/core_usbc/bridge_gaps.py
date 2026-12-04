"""Close tiny gaps KiCad reports as unconnected between two tracks/pads of the same net (grid vs off-grid joins).
KiCad python: python3.11 bridge_gaps.py BOARD.kicad_pcb DRC.json [maxgap_mm]"""
import sys, json, math
import pcbnew
from pcbnew import VECTOR2I, FromMM, ToMM
b = pcbnew.LoadBoard(sys.argv[1])
d = json.load(open(sys.argv[2]))
maxgap = FromMM(float(sys.argv[3]) if len(sys.argv) > 3 else 0.5)
by = {}
for t in b.GetTracks():
    by[t.m_Uuid.AsString()] = t
for fp in b.GetFootprints():
    for p in fp.Pads():
        by[p.m_Uuid.AsString()] = p

def seg_pts(o):
    if o.GetClass() == 'PCB_TRACK':
        return o.GetStart(), o.GetEnd()
    p = o.GetPosition()
    return p, p

def closest(a0, a1, p):
    ax, ay, bx, by_, px, py = a0.x, a0.y, a1.x, a1.y, p.x, p.y
    dx, dy = bx - ax, by_ - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return VECTOR2I(int(ax + t * dx), int(ay + t * dy))

n = 0
for u in d.get('unconnected_items', []):
    it = u['items']
    if len(it) != 2:
        continue
    A, B = by.get(it[0]['uuid']), by.get(it[1]['uuid'])
    if A is None or B is None or A.GetNetCode() != B.GetNetCode():
        continue
    la = A.GetLayer() if A.GetClass() == 'PCB_TRACK' else None
    lb = B.GetLayer() if B.GetClass() == 'PCB_TRACK' else None
    layer = la if la is not None else lb
    if layer is None or (la is not None and lb is not None and la != lb):
        continue
    if A.GetClass() == 'PAD' and not A.IsOnLayer(layer) or B.GetClass() == 'PAD' and not B.IsOnLayer(layer):
        continue
    a0, a1 = seg_pts(A); b0, b1 = seg_pts(B)
    best = None
    for p in (a0, a1):
        q = closest(b0, b1, p)
        dd = (p - q).EuclideanNorm()
        if best is None or dd < best[0]:
            best = (dd, p, q)
    for q in (b0, b1):
        p = closest(a0, a1, q)
        dd = (p - q).EuclideanNorm()
        if dd < best[0]:
            best = (dd, p, q)
    if best[0] > maxgap:
        continue
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(best[1]); t.SetEnd(best[2] if best[0] > 0 else VECTOR2I(best[2].x + 1, best[2].y))
    w = min([o.GetWidth() for o in (A, B) if o.GetClass() == 'PCB_TRACK'] or [FromMM(0.254)])
    t.SetWidth(w); t.SetLayer(layer); t.SetNet(A.GetNet())
    b.Add(t); n += 1
b.Save(sys.argv[1])
print('bridged', n, 'gaps')
