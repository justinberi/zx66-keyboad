"""Seam check for the integrated halves without pcbnew: the split edge of every key row must sit on the key
boundary (key centre +- width/2), so the halves butt together with an unbroken 19.05 mm grid.

Key boundaries come from the keycap outlines on Dwgs.User (18.3 mm caps drawn 0.375 mm inside the boundary by
tools/zx66gen/gen_choc.py), split edges from the vertical Edge.Cuts segments.
"""
import re

CAP_INSET = 0.375
NUM = r'(-?[\d.]+)'


def lines(path, layer):
    txt = open(path).read()
    out = []
    for m in re.finditer(r'\(gr_line\s+\(start %s %s\)\s+\(end %s %s\)(.*?)\(layer "([^"]+)"\)' % (NUM, NUM, NUM, NUM), txt, re.S):
        if m.group(6) == layer:
            out.append(tuple(float(m.group(i)) for i in range(1, 5)))
    return out


def seam(left, right):
    msgs = []
    for side, path, sgn in (('left', left, 1), ('right', right, -1)):
        caps = [(x1, (y1 + y2) / 2) for x1, y1, x2, y2 in lines(path, 'Dwgs.User') if abs(x1 - x2) < 1e-3 and abs(abs(y2 - y1) - 18.3) < 0.01]
        edges = [(x1, min(y1, y2), max(y1, y2)) for x1, y1, x2, y2 in lines(path, 'Edge.Cuts') if abs(x1 - x2) < 1e-3 and abs(y2 - y1) > 5]
        rows = sorted({round(y, 1) for x, y in caps})
        for y in rows:
            xs = [x for x, yy in caps if abs(yy - y) < 0.5]
            bound = max(xs) + CAP_INSET if sgn > 0 else min(xs) - CAP_INSET
            cand = [e for e in edges if e[1] - 0.01 <= y <= e[2] + 0.01]
            if not cand:
                msgs.append('FAIL %s row y=%.2f: no split edge found' % (side, y)); continue
            ex = max(c[0] for c in cand) if sgn > 0 else min(c[0] for c in cand)
            d = (ex - bound) * sgn
            msgs.append('%s %s row y=%.2f: split edge %.3f, key boundary %.3f (%+.3f mm)' % ('ok  ' if abs(d) < 0.01 else 'FAIL', side, y, ex, bound, d))
    return msgs
