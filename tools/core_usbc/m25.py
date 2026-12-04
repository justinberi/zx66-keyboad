"""M2.5 mounting hole footprint shared by the key boards and the core board.
2.7 mm plated hole (M2.5 close fit), 3.1 mm GND ring; courtyard r = 2.6 mm = ISO 7380 button head (d 4.7 mm) + margin,
so DRC keeps parts out from under the screw head / standoff."""
import pcbnew
from pcbnew import FromMM

NAME = 'MountingHole_M2.5_ISO7380'


def V(x, y):
    return pcbnew.VECTOR2I(FromMM(x), FromMM(y))


def circle(fp, layer, r, w):
    s = pcbnew.PCB_SHAPE(fp)
    s.SetShape(pcbnew.SHAPE_T_CIRCLE)
    s.SetLayer(layer)
    s.SetCenter(V(0, 0)); s.SetEnd(V(r, 0))
    s.SetWidth(FromMM(w))
    fp.Add(s)


def make_m25(board):
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID('zx66', NAME))
    fp.SetLibDescription('M2.5 mounting hole, 2.7 mm plated, courtyard for an ISO 7380 button head (d 4.7 mm)')
    fp.SetValue('M2.5')
    fp.Reference().SetVisible(False)
    fp.Value().SetLayer(pcbnew.F_Fab)
    p = pcbnew.PAD(fp)
    p.SetNumber('1')
    p.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
    p.SetLayerSet(p.PTHMask())
    L = pcbnew.PADSTACK.ALL_LAYERS
    p.SetShape(L, pcbnew.PAD_SHAPE_CIRCLE)
    p.SetSize(L, V(3.1, 3.1))          # 0.2 mm annular ring (PCBWay min 0.15)
    p.SetDrillSize(V(2.7, 2.7))
    p.SetPosition(V(0, 0))
    fp.Add(p)
    circle(fp, pcbnew.F_CrtYd, 2.6, 0.05)
    circle(fp, pcbnew.B_CrtYd, 2.6, 0.05)
    circle(fp, pcbnew.F_Fab, 2.35, 0.1)
    circle(fp, pcbnew.Cmts_User, 2.35, 0.1)      # head outline (both sides)
    fp.SetAttributes(pcbnew.FP_THROUGH_HOLE | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    return fp


def replace_hole(board, old):
    """swap an existing hole footprint for the M2.5 one at the same place, keeping ref, net, symbol path and layer side"""
    pos, ref, net, path = old.GetPosition(), old.GetReference(), old.Pads()[0].GetNet(), old.GetPath()
    new = make_m25(board)
    board.Add(new)
    new.SetReference(ref)
    new.SetPosition(pos)
    new.Pads()[0].SetNet(net)
    new.SetPath(path)
    board.Remove(old)
    return new
