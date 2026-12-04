"""Add GND stitching vias where both GND pours are solid (>= 0.6 mm from fill edges and copper). KiCad python."""
import sys
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
b = pcbnew.LoadBoard(sys.argv[1])
pitch = float(sys.argv[2]) if len(sys.argv) > 2 else 3.0
import os
MG = float(os.environ.get("STITCH_MARGIN", "0.6"))
gnd = b.FindNet('GND')
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
BOARD = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(BOARD, False)
SEGS = []
for _i in range(BOARD.OutlineCount()):
    _cs = [BOARD.Outline(_i)] + [BOARD.Hole(_i, _h) for _h in range(BOARD.HoleCount(_i))]
    for _c in _cs:
        _pts = [(_c.CPoint(k).x, _c.CPoint(k).y) for k in range(_c.PointCount())]
        SEGS += [(_pts[k], _pts[(k + 1) % len(_pts)]) for k in range(len(_pts))]
def _sd(px, py, a, c):
    ax, ay = a; bx, by = c
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
def near_edge(p):
    if not BOARD.Contains(p):
        return True
    lim = FromMM(0.65) ** 2
    return any(_sd(p.x, p.y, a, c) < lim for a, c in SEGS)
KEEPOUT = []
for z in b.Zones():
    if z.GetIsRuleArea():
        bbk = z.GetBoundingBox(); bbk.Inflate(FromMM(1.0)); KEEPOUT.append(bbk)
def in_keepout(p):
    return any(k.Contains(p) for k in KEEPOUT) or near_edge(p)
fills = {}
for z in b.Zones():
    if z.GetNetname() != 'GND' or z.GetIsRuleArea():
        continue
    for L in (pcbnew.F_Cu, pcbnew.B_Cu):
        if z.IsOnLayer(L):
            fp = z.GetFilledPolysList(L)
            fills.setdefault(L, []).append(fp)
bb = b.GetBoardEdgesBoundingBox()
holes = [v.GetPosition() for v in b.GetTracks() if v.GetClass() == 'PCB_VIA']
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.HasHole():
            holes.append(p.GetPosition())
n = 0
x = ToMM(bb.GetLeft()) + 1.5
while x < ToMM(bb.GetRight()) - 1.0:
    y = ToMM(bb.GetTop()) + 1.5
    while y < ToMM(bb.GetBottom()) - 1.0:
        p = VECTOR2I(FromMM(x), FromMM(y))
        ok = True
        for L in (pcbnew.F_Cu, pcbnew.B_Cu):
            inside = False
            for f in fills.get(L, []):
                # point must be inside and at least 0.6 mm away from the fill outline
                if f.Contains(p) and f.SquaredDistance(p) >= 0 and all(f.Contains(VECTOR2I(p.x + dx, p.y + dy)) for dx, dy in ((FromMM(MG), 0), (-FromMM(MG), 0), (0, FromMM(MG)), (0, -FromMM(MG)))):
                    inside = True
            ok = ok and inside
        if ok and not in_keepout(p) and all((h - p).EuclideanNorm() > FromMM(1.5) for h in holes):
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(p); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
            v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(gnd)
            b.Add(v); holes.append(p); n += 1
        y += pitch
    x += pitch
b.Save(sys.argv[1])
print('stitching vias added:', n)

# second pass: every GND island (either layer) without a via/through-hole gets one (relaxed margin)
b = pcbnew.LoadBoard(sys.argv[1])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
fillsF, fillsB = [], []
for z in b.Zones():
    if z.GetNetname() != 'GND' or z.GetIsRuleArea():
        continue
    if z.IsOnLayer(pcbnew.F_Cu):
        fillsF.append(z.GetFilledPolysList(pcbnew.F_Cu))
    if z.IsOnLayer(pcbnew.B_Cu):
        fillsB.append(z.GetFilledPolysList(pcbnew.B_Cu))
anchors = [v.GetPosition() for v in b.GetTracks() if v.GetClass() == 'PCB_VIA' and v.GetNetname() == 'GND']
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.HasHole() and p.GetNetname() == 'GND' and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            anchors.append(p.GetPosition())
allholes = [v.GetPosition() for v in b.GetTracks() if v.GetClass() == 'PCB_VIA'] + [p.GetPosition() for fp in b.GetFootprints() for p in fp.Pads() if p.HasHole()]
m = FromMM(0.4)
added = 0
for fps, others in [(f, fillsB) for f in fillsF] + [(f, fillsF) for f in fillsB]:
    for i in range(fps.OutlineCount()):
        ol = fps.Outline(i)
        if any(ol.PointInside(a) for a in anchors):
            continue
        bb = ol.BBox()
        done = False
        y = bb.GetTop() + m
        while y < bb.GetBottom() - m and not done:
            x = bb.GetLeft() + m
            while x < bb.GetRight() - m and not done:
                p = VECTOR2I(int(x), int(y))
                pts = [p] + [VECTOR2I(p.x + dx, p.y + dy) for dx, dy in ((m, 0), (-m, 0), (0, m), (0, -m))]
                if not in_keepout(p) and all(ol.PointInside(q) for q in pts) and any(all(fb.Contains(q) for q in pts) for fb in others) \
                        and all((h - p).EuclideanNorm() > FromMM(0.9) for h in allholes):
                    v = pcbnew.PCB_VIA(b)
                    v.SetPosition(p); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
                    v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(gnd)
                    b.Add(v); allholes.append(p); added += 1; done = True
                x += FromMM(0.25)
            y += FromMM(0.25)
b.Save(sys.argv[1])
print('island vias added:', added)

# third pass: connectivity of GND fill islands across layers (via/PTH graph); join every island group to the main one
b = pcbnew.LoadBoard(sys.argv[1])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
polys = []   # (layer, outline)
for z in b.Zones():
    if z.GetNetname() != 'GND' or z.GetIsRuleArea():
        continue
    for L in (pcbnew.F_Cu, pcbnew.B_Cu):
        if z.IsOnLayer(L):
            f = z.GetFilledPolysList(L)
            for i in range(f.OutlineCount()):
                polys.append((L, f.Outline(i)))
links = [v.GetPosition() for v in b.GetTracks() if v.GetClass() == 'PCB_VIA' and v.GetNetname() == 'GND']
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.HasHole() and p.GetNetname() == 'GND' and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            links.append(p.GetPosition())
par = list(range(len(polys)))
def fnd(i):
    while par[i] != i:
        par[i] = par[par[i]]; i = par[i]
    return i
for pt in links:
    ins = [i for i, (L, ol) in enumerate(polys) if ol.PointInside(pt)]
    for a in ins[1:]:
        par[fnd(a)] = fnd(ins[0])
groups = {}
for i in range(len(polys)):
    groups.setdefault(fnd(i), []).append(i)
area = lambda g: sum(abs(polys[i][1].Area()) for i in g)
main = max(groups.values(), key=area)
allholes = [v.GetPosition() for v in b.GetTracks() if v.GetClass() == 'PCB_VIA'] + [p.GetPosition() for fp in b.GetFootprints() for p in fp.Pads() if p.HasHole()]
m = FromMM(0.4)
joined = 0
for g in groups.values():
    if g is main or area(g) < FromMM(0.5) ** 2:
        continue
    done = False
    for i in g:
        L, ol = polys[i]
        targets = [polys[j][1] for j in main if polys[j][0] != L]
        bb = ol.BBox()
        y = bb.GetTop() + m
        while y < bb.GetBottom() - m and not done:
            x = bb.GetLeft() + m
            while x < bb.GetRight() - m and not done:
                p = VECTOR2I(int(x), int(y))
                pts = [p] + [VECTOR2I(p.x + dx, p.y + dy) for dx, dy in ((m, 0), (-m, 0), (0, m), (0, -m))]
                if not in_keepout(p) and all(ol.PointInside(q) for q in pts) and any(all(t.PointInside(q) for q in pts) for t in targets) \
                        and all((h - p).EuclideanNorm() > FromMM(0.9) for h in allholes):
                    v = pcbnew.PCB_VIA(b)
                    v.SetPosition(p); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
                    v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(gnd)
                    b.Add(v); allholes.append(p); joined += 1; done = True
                x += FromMM(0.2)
            y += FromMM(0.2)
        if done:
            break
b.Save(sys.argv[1])
print('island groups: %d, joined %d' % (len(groups), joined))
