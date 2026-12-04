"""Remove GND vias that only join two isolated pour islands (no pad on either): such islands are floating copper,
kept alive only by the via, and KiCad reports them unconnected.  Without the via, island removal drops them.

KiCad python: python3.11 drop_island_vias.py BOARD.kicad_pcb
"""
import sys
import pcbnew


def islands(b):
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    polys = []
    for z in b.Zones():
        if z.GetNetname() != 'GND' or z.GetIsRuleArea():
            continue
        for L in (pcbnew.F_Cu, pcbnew.B_Cu):
            if z.IsOnLayer(L):
                fp = z.GetFilledPolysList(L)
                polys += [(L, fp.Outline(i)) for i in range(fp.OutlineCount())]
    par = list(range(len(polys)))

    def f(i):
        while par[i] != i:
            par[i] = par[par[i]]; i = par[i]
        return i
    vias = [t for t in b.GetTracks() if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND']
    joints = [v.GetPosition() for v in vias]
    joints += [p.GetPosition() for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname() == 'GND' and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    for q in joints:
        hit = [i for i, (L, o) in enumerate(polys) if o.PointInside(q)]
        for i in hit[1:]:
            par[f(i)] = f(hit[0])
    for t in b.GetTracks():
        if t.GetClass() == 'PCB_TRACK' and t.GetNetname() == 'GND':
            hit = [i for i, (L, o) in enumerate(polys) if L == t.GetLayer() and (o.PointInside(t.GetStart()) or o.PointInside(t.GetEnd()))]
            for i in hit[1:]:
                par[f(i)] = f(hit[0])
    groups = {}
    for i in range(len(polys)):
        groups.setdefault(f(i), []).append(i)
    main = max(groups, key=lambda k: sum(abs(polys[i][1].Area()) for i in groups[k]))
    return polys, groups, main, vias


b = pcbnew.LoadBoard(sys.argv[1])
polys, groups, main, vias = islands(b)
smd = [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname() == 'GND']
locked = {it.m_Uuid.AsString() for g in b.Groups() if g.IsLocked() for it in g.GetItems()}   # routed core bar
gone = 0
for k, idx in groups.items():
    if k == main:
        continue
    def touches(o, p):                  # fills never cover a pad's centre (clearance / thermal relief): test by distance
        bb = p.GetBoundingBox()
        r = max(bb.GetWidth(), bb.GetHeight()) / 2 + pcbnew.FromMM(0.5)
        return o.PointInside(p.GetPosition()) or o.SquaredDistance(p.GetPosition()) < r * r
    if any(touches(polys[i][1], p) for i in idx for p in smd):
        continue                        # an island with a pad on it: a real connection problem, leave it visible
    for v in vias:
        if v.m_Uuid.AsString() in locked:
            continue
        if any(polys[i][1].PointInside(v.GetPosition()) for i in idx):
            b.Remove(v); gone += 1
# stitching vias (no track on them, the bar's too) that touch no GND fill on either layer any more: the key board's
# routing cut their patch of pour away; such a via connects nothing
tracks = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK' and t.GetNetname() == 'GND']
for v in [t for t in b.GetTracks() if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND']:
    p = v.GetPosition()
    if any(t.GetStart() == p or t.GetEnd() == p for t in tracks):
        continue
    if not any(o.PointInside(p) for L, o in polys):
        b.Remove(v); gone += 1
b.Save(sys.argv[1])
print('dropped island-only GND vias:', gone)
