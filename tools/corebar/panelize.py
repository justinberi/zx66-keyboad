"""Panel of the two integrated halves for one JLC order (one design: Extended-part fees and setup paid once).

KiCad python:  python3.11 panelize.py LEFT.kicad_pcb RIGHT.kicad_pcb OUT.kicad_pcb

Layout: the left half as is; the right half turned 180 deg underneath it, so the two straight bottom edges face
each other across a GAP mm routed slot (the USB-C receptacles that overhang the top edges stay on the panel's
outside).  TABS breakaway tabs bridge the slot, each with a row of 0.5 mm mouse-bite holes along both board
edges, set inside the board edge so a snapped tab leaves the edge flush or slightly recessed.
The halves are not panelled in their joined (split-edge to split-edge) arrangement: a milled gap cannot follow the
interlocking steps without moving the split edges, which have to stay exactly on the half-pitch line.

Right-half references get the suffix "_R" and its nets the prefix "R/", so the panel BOM / position files
have unique designators and the two boards stay separate nets.
"""
import sys, math
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

GAP = 2.0
TAB_W = 5.0
HOLE_D, HOLE_PITCH, HOLE_IN = 0.5, 0.8, 0.15      # mouse bites: drill, pitch, centre offset into the board
TABS = 3


def V(x, y):
    return VECTOR2I(FromMM(x), FromMM(y))


def bottom_edge(b):
    """the longest horizontal Edge.Cuts segment at the board's bottom: (y, x1, x2, segment)"""
    bb = b.GetBoardEdgesBoundingBox()
    yb = bb.GetBottom()
    best = None
    for d in b.GetDrawings():
        if d.GetLayer() != pcbnew.Edge_Cuts or d.GetShape() != pcbnew.SHAPE_T_SEGMENT:
            continue
        s, e = d.GetStart(), d.GetEnd()
        if abs(s.y - e.y) < 10 and abs(s.y - yb) < FromMM(0.2):
            L = abs(s.x - e.x)
            if not best or L > best[0]:
                best = (L, d)
    d = best[1]
    s, e = d.GetStart(), d.GetEnd()
    return ToMM(s.y), ToMM(min(s.x, e.x)), ToMM(max(s.x, e.x)), d


def seg(b, a, c, layer=pcbnew.Edge_Cuts):
    s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetLayer(layer); s.SetWidth(FromMM(0.1))
    s.SetStart(V(*a)); s.SetEnd(V(*c)); b.Add(s)


def npth(b, x, y, d=HOLE_D):
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference('MB'); fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
    fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
    p = pcbnew.PAD(fp)
    p.SetAttribute(pcbnew.PAD_ATTRIB_NPTH); p.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
    p.SetSize(V(d, d)); p.SetDrillSize(V(d, d))
    ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Mask); ls.AddLayer(pcbnew.B_Mask); p.SetLayerSet(ls)
    fp.Add(p)
    b.Add(fp)
    fp.SetPosition(V(x, y))


def main(left, right, out):
    b = pcbnew.LoadBoard(left)
    r = pcbnew.LoadBoard(right)
    yl, lx1, lx2, lseg = bottom_edge(b)
    yr, rx1, rx2, rseg = bottom_edge(r)
    # right half: rotate 180 about its bottom-edge midpoint, then put that edge GAP below the left one
    rc = V((rx1 + rx2) / 2, yr)
    ang = pcbnew.EDA_ANGLE(180, pcbnew.DEGREES_T)
    # facing span: both edges overlap in x; centre the right edge under the left edge
    cx = (lx1 + lx2) / 2
    move = V(cx, yl + GAP) - rc
    nets = {}

    def net(n):
        if not n:
            return None
        k = 'R/' + n
        if k not in nets:
            ni = pcbnew.NETINFO_ITEM(b, k); b.Add(ni); nets[k] = ni
        return nets[k]

    def place(item):
        item.Rotate(rc, ang)
        item.Move(move)

    for fp in r.GetFootprints():
        nf = pcbnew.FOOTPRINT(fp)
        b.Add(nf)
        for sp, dp in zip(fp.Pads(), nf.Pads()):
            n = net(sp.GetNetname())
            if n:
                dp.SetNet(n)
            else:
                dp.SetNetCode(0)
        if fp.GetReference() and not fp.GetReference().startswith('REF'):
            nf.SetReference(fp.GetReference() + '_R')
        place(nf)
    for t in r.GetTracks():
        if t.GetClass() == 'PCB_VIA':
            n = pcbnew.PCB_VIA(b); n.SetPosition(t.GetPosition()); n.SetWidth(t.GetWidth(pcbnew.F_Cu)); n.SetDrill(t.GetDrill())
        else:
            n = pcbnew.PCB_TRACK(b); n.SetStart(t.GetStart()); n.SetEnd(t.GetEnd()); n.SetWidth(t.GetWidth()); n.SetLayer(t.GetLayer())
        n.SetNet(net(t.GetNetname()))
        b.Add(n); place(n)
    for z in r.Zones():
        nz = pcbnew.ZONE(z)
        if not nz.GetIsRuleArea():
            nz.SetNet(net(z.GetNetname()))
        b.Add(nz); place(nz)
    rid = rseg.m_Uuid.AsString()          # (swig wrappers of the same item are not identical objects)
    for d in r.GetDrawings():
        if d.m_Uuid.AsString() == rid:
            continue
        nd = d.Duplicate(); b.Add(nd); place(nd)
    # facing edges, cut at the tabs
    ry = yl + GAP
    rxa, rxb = cx - (rx2 - rx1) / 2, cx + (rx2 - rx1) / 2
    x1, x2 = max(lx1, rxa) + 8, min(lx2, rxb) - 8           # tabs inside the common span
    xs = [x1 + (x2 - x1) * (i + 0.5) / TABS for i in range(TABS)]
    b.Remove(lseg)
    cuts = sorted((x - TAB_W / 2, x + TAB_W / 2) for x in xs)
    for (ya, xa, xb) in ((yl, lx1, lx2), (ry, rxa, rxb)):
        cur = xa
        for c1, c2 in cuts:
            seg(b, (cur, ya), (c1, ya)); cur = c2
        seg(b, (cur, ya), (xb, ya))
    for c1, c2 in cuts:
        seg(b, (c1, yl), (c1, ry)); seg(b, (c2, yl), (c2, ry))
        n = int((TAB_W - 1.0) / HOLE_PITCH) + 1
        w = (n - 1) * HOLE_PITCH
        for k in range(n):
            x = (c1 + c2) / 2 - w / 2 + k * HOLE_PITCH
            npth(b, x, yl - HOLE_IN)
            npth(b, x, ry + HOLE_IN)
    b.Save(out)
    bb = b.GetBoardEdgesBoundingBox()
    print('panel %.1f x %.1f mm, tabs at x=%s' % (ToMM(bb.GetWidth()), ToMM(bb.GetHeight()), [round(x, 1) for x in xs]))


if __name__ == '__main__':
    main(*sys.argv[1:4])
