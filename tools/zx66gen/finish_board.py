"""Post-route finishing for a zx66 Choc v2 board.

KiCad python: python3.11 finish_board.py BOARD.kicad_pcb NETLIST.net PRETTY_DIR
 * rename nets to schematic names
 * GND zones on both layers (+ stitching vias where the pour has room)
 * refill zones, export one copy of every footprint to the project library
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from pcbnew import FromMM, VECTOR2I
import renamenets


def add_gnd_zones(b):
    gnd = b.FindNet('GND')
    ps = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(ps, False)
    bb = b.GetBoardEdgesBoundingBox()
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(b)
        ls = pcbnew.LSET(); ls.AddLayer(layer); z.SetLayerSet(ls)
        z.SetNet(gnd)
        z.SetZoneName('GND_' + ('F' if layer == pcbnew.F_Cu else 'B'))
        ol = z.Outline(); ol.NewOutline()
        m = FromMM(0.5)
        for x, y in ((bb.GetLeft() - m, bb.GetTop() - m), (bb.GetRight() + m, bb.GetTop() - m),
                     (bb.GetRight() + m, bb.GetBottom() + m), (bb.GetLeft() - m, bb.GetBottom() + m)):
            ol.Append(int(x), int(y))
        z.SetMinThickness(FromMM(0.2))
        z.SetLocalClearance(FromMM(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(FromMM(0.3))
        z.SetThermalReliefSpokeWidth(FromMM(0.3))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        b.Add(z)


def export_lib(b, pretty):
    os.makedirs(pretty, exist_ok=True)
    io = pcbnew.PCB_IO_KICAD_SEXPR()
    seen = set()
    for fp in b.GetFootprints():
        name = str(fp.GetFPID().GetLibItemName())
        if str(fp.GetFPID().GetLibNickname()) not in ('zx66', ''):
            continue                    # e.g. the core bar's zx66core parts: they have their own library
        if name in seen:
            continue
        seen.add(name)
        c = pcbnew.FOOTPRINT(fp)
        if c.IsFlipped():
            c.Flip(c.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        c.SetOrientationDegrees(0)
        c.SetPosition(VECTOR2I(0, 0))
        for p in c.Pads():
            p.SetNetCode(0)
        c.SetReference('REF**')
        c.SetPath(pcbnew.KIID_PATH())
        for f in c.GetFields():
            if f.GetName() in ('Key',):
                f.SetText('')
        io.FootprintSave(pretty, c)
    return sorted(seen)


if __name__ == '__main__':
    pcb, net, pretty = sys.argv[1:4]
    b = pcbnew.LoadBoard(pcb)
    renamenets.rename(b, net)
    if not any(z.GetNetname() == 'GND' for z in b.Zones()):
        add_gnd_zones(b)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    names = export_lib(b, pretty)
    b.Save(pcb)
    print('finished', pcb, 'library:', len(names), 'footprints')
