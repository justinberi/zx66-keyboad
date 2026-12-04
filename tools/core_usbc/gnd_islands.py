"""Find GND connectivity components (fills + tracks + vias + pads, both layers) and join stray ones to the main
component with a via where the other layer's main pour exists. KiCad python: python3.11 gnd_islands.py BOARD"""
import sys
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
b = pcbnew.LoadBoard(sys.argv[1])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
gnd = b.FindNet('GND')
nodes = []      # (kind, layerset, geometry)
for z in b.Zones():
    if z.GetNetname() != 'GND' or z.GetIsRuleArea():
        continue
    for L in (pcbnew.F_Cu, pcbnew.B_Cu):
        if z.IsOnLayer(L):
            f = z.GetFilledPolysList(L)
            for i in range(f.OutlineCount()):
                nodes.append(('poly', {L}, f.Outline(i)))
for t in b.GetTracks():
    if t.GetNetname() != 'GND':
        continue
    if t.GetClass() == 'PCB_VIA':
        nodes.append(('via', {pcbnew.F_Cu, pcbnew.B_Cu}, t.GetPosition()))
    else:
        nodes.append(('trk', {t.GetLayer()}, (t.GetStart(), t.GetEnd())))
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.GetNetname() == 'GND':
            Ls = {L for L in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(L)}
            nodes.append(('pad', Ls, p))
def pts(n):
    k, Ls, g = n
    if k == 'via': return [g]
    if k == 'trk': return [g[0], g[1]]
    if k == 'pad': return [g.GetPosition()]
    return []
par = list(range(len(nodes)))
def fnd(i):
    while par[i] != i:
        par[i] = par[par[i]]; i = par[i]
    return i
polys = [i for i, n in enumerate(nodes) if n[0] == 'poly']
others = [i for i, n in enumerate(nodes) if n[0] != 'poly']
for i in others:
    for P in pts(nodes[i]):
        for j in polys:
            L = next(iter(nodes[j][1]))
            if L in nodes[i][1] and nodes[j][2].PointInside(P):
                par[fnd(i)] = fnd(j)
# item-item: track ends meeting vias/pads/tracks
for a in others:
    for c in others:
        if c <= a:
            continue
        na, nc = nodes[a], nodes[c]
        if not (na[1] & nc[1]):
            continue
        hit = False
        for P in pts(na):
            for Q in pts(nc):
                if (P - Q).EuclideanNorm() < FromMM(0.15):
                    hit = True
            if nc[0] == 'pad' and nc[2].HitTest(P, FromMM(0.1)):
                hit = True
        for Q in pts(nc):
            if na[0] == 'pad' and na[2].HitTest(Q, FromMM(0.1)):
                hit = True
        if hit:
            par[fnd(a)] = fnd(c)
groups = {}
for i in range(len(nodes)):
    groups.setdefault(fnd(i), []).append(i)
def gsize(g):
    return sum(abs(nodes[i][2].Area()) if nodes[i][0] == 'poly' else 0 for i in g)
main = max(groups.values(), key=gsize)
mainpolys = {L: [nodes[i][2] for i in main if nodes[i][0] == 'poly' and L in nodes[i][1]] for L in (pcbnew.F_Cu, pcbnew.B_Cu)}
holes = [v.GetPosition() for v in b.GetTracks() if v.GetClass() == 'PCB_VIA'] + [p.GetPosition() for fp in b.GetFootprints() for p in fp.Pads() if p.HasHole()]
stray = [g for g in groups.values() if g is not main]
print('components:', len(groups), 'stray:', [(len(g), [nodes[i][0] for i in g][:6]) for g in stray])
m = FromMM(0.4)
joined = 0
for g in stray:
    done = False
    for i in g:
        if nodes[i][0] != 'poly':
            continue
        L = next(iter(nodes[i][1])); ol = nodes[i][2]
        other = pcbnew.B_Cu if L == pcbnew.F_Cu else pcbnew.F_Cu
        bb = ol.BBox()
        y = bb.GetTop() + m
        while y < bb.GetBottom() - m and not done:
            x = bb.GetLeft() + m
            while x < bb.GetRight() - m and not done:
                p = VECTOR2I(int(x), int(y))
                q5 = [p] + [VECTOR2I(p.x + dx, p.y + dy) for dx, dy in ((m, 0), (-m, 0), (0, m), (0, -m))]
                if all(ol.PointInside(q) for q in q5) and any(all(t.PointInside(q) for q in q5) for t in mainpolys[other]) \
                        and all((h - p).EuclideanNorm() > FromMM(0.9) for h in holes):
                    v = pcbnew.PCB_VIA(b)
                    v.SetPosition(p); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
                    v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(gnd)
                    b.Add(v); holes.append(p); joined += 1; done = True
                    print('  join via at', round(ToMM(p.x), 2), round(ToMM(p.y), 2))
                x += FromMM(0.1)
            y += FromMM(0.1)
        if done:
            break
    if not done:
        for i in g:
            print('  could not join:', nodes[i][0], [ (round(ToMM(P.x),2), round(ToMM(P.y),2)) for P in pts(nodes[i])][:2] if nodes[i][0] != 'poly' else (round(ToMM(nodes[i][2].BBox().GetCenter().x),2), round(ToMM(nodes[i][2].BBox().GetCenter().y),2)))
b.Save(sys.argv[1])
print('joined', joined)
