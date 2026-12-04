"""Copy the routed core bar into another board (any key layout).

KiCad python:  python3.11 place_bar.py CORE-BAR.kicad_pcb TARGET.kicad_pcb X Y [OUT.kicad_pcb]
   X, Y = where the bar's top-left corner goes on the target (mm).  The bar's top edge must lie on the
   target's board edge (the E73 antenna sits there).

Copies footprints (with their schematic links), tracks, vias, the antenna keep-out, silkscreen and the bar
outline marker (User.1) into one locked group "core-bar".  The bar's own GND pours and Edge.Cuts are not copied:
the target's pours and outline take over.  Net names are kept; run the target's netlist through
tools/zx66gen/renamenets.py afterwards if its interface nets are named differently (the integrated halves use
the same global names, so nothing changes).

As a module: place(target_board, bar_pcb, x, y) -> list of copied footprints.
"""
import sys, os
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

BX, BY = 20.0, 20.0     # bar origin in core-bar.kicad_pcb (see corebar_pcb.py)


def place(t, bar_pcb, x, y, group_name='core-bar'):
    src = pcbnew.LoadBoard(bar_pcb)
    off = VECTOR2I(FromMM(x - BX), FromMM(y - BY))
    nets = {}

    def net(n):
        if not n:
            return None
        if n not in nets:
            ni = t.FindNet(n)
            if ni is None or ni.GetNetCode() <= 0:
                ni = pcbnew.NETINFO_ITEM(t, n); t.Add(ni)
            nets[n] = ni
        return nets[n]

    g = pcbnew.PCB_GROUP(t)
    g.SetName(group_name)
    t.Add(g)
    fps = []
    for fp in src.GetFootprints():
        nf = pcbnew.FOOTPRINT(fp)
        t.Add(nf)
        nf.SetPosition(fp.GetPosition() + off)
        for sp, dp in zip(fp.Pads(), nf.Pads()):
            n = net(sp.GetNetname())
            if n:
                dp.SetNet(n)
            else:
                dp.SetNetCode(0)
        g.AddItem(nf)
        fps.append(nf)
    for tr in src.GetTracks():
        if tr.GetClass() == 'PCB_VIA':
            v = pcbnew.PCB_VIA(t)
            v.SetPosition(tr.GetPosition() + off)
            v.SetWidth(tr.GetWidth(pcbnew.F_Cu)); v.SetDrill(tr.GetDrill())
            v.SetNet(net(tr.GetNetname()))
            v.SetLocked(tr.IsLocked())      # the interface vias stay where the bar defines them
            t.Add(v); g.AddItem(v)
        else:
            n = pcbnew.PCB_TRACK(t)
            n.SetStart(tr.GetStart() + off); n.SetEnd(tr.GetEnd() + off)
            n.SetWidth(tr.GetWidth()); n.SetLayer(tr.GetLayer())
            n.SetNet(net(tr.GetNetname()))
            t.Add(n); g.AddItem(n)
    for z in src.Zones():
        if not z.GetIsRuleArea():
            continue
        nz = pcbnew.ZONE(z)
        nz.Move(off)
        t.Add(nz); g.AddItem(nz)
    for d in src.GetDrawings():
        if d.GetLayer() == pcbnew.Edge_Cuts:
            continue
        nd = d.Duplicate()
        nd.Move(off)
        t.Add(nd); g.AddItem(nd)
    g.SetLocked(True)
    return fps


if __name__ == '__main__':
    bar, target, x, y = sys.argv[1:5]
    out = sys.argv[5] if len(sys.argv) > 5 else target
    b = pcbnew.LoadBoard(target)
    fps = place(b, bar, float(x), float(y))
    b.Save(out)
    print('placed core bar:', len(fps), 'footprints ->', out)
