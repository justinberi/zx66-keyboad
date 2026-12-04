"""Bring silkscreen up to PCBWay standard minimums: lines >= 0.15 mm, text >= 0.8 mm high and >= 0.15 mm stroke.
KiCad python: python3.11 silk_fix.py BOARD.kicad_pcb [--report]"""
import sys
import pcbnew
from pcbnew import FromMM, ToMM

MINW, MINH, MINT = FromMM(0.15), FromMM(0.8), FromMM(0.15)
b = pcbnew.LoadBoard(sys.argv[1])
report = '--report' in sys.argv
SILK = (pcbnew.F_SilkS, pcbnew.B_SilkS)
stats = {'lines': 0, 'texts': 0}


def fix_shape(s):
    if s.GetLayer() in SILK and s.GetWidth() < MINW and not (s.IsFilled() if hasattr(s, 'IsFilled') else False):
        stats['lines'] += 1
        if not report:
            s.SetWidth(MINW)


def fix_text(t):
    if t.GetLayer() not in SILK or not t.IsVisible():
        return
    h = t.GetTextHeight(); w = t.GetTextWidth(); th = t.GetTextThickness()
    if h < MINH or th < MINT:
        stats['texts'] += 1
        if not report:
            if h < MINH:
                k = MINH / h
                t.SetTextSize(pcbnew.VECTOR2I(int(w * k), MINH))
            t.SetTextThickness(max(th, MINT))


for d in b.GetDrawings():
    if d.GetClass() == 'PCB_SHAPE':
        fix_shape(d)
    elif d.GetClass() in ('PCB_TEXT',):
        fix_text(d)
for fp in b.GetFootprints():
    for g in fp.GraphicalItems():
        if g.GetClass() == 'PCB_SHAPE':
            fix_shape(g)
        elif g.GetClass() == 'PCB_TEXT':
            fix_text(g)
    for f in fp.GetFields():
        fix_text(f)
if not report:
    b.Save(sys.argv[1])
print(('would fix' if report else 'fixed'), stats)
