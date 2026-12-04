"""Clear the last few via clearance errors left by the grid router: move each offending via (and the ends of its own
tracks that meet it) by up to 0.31 mm to the nearest spot where it and its moved tracks keep CLEAR from every
other-net pad, track and via, and stay out of rule areas.  Locked vias (the bar interface) are never moved.

KiCad python: python3.11 nudge_vias.py BOARD.kicad_pcb DRC.json
"""
import sys, json, math
import pcbnew
from pcbnew import FromMM, VECTOR2I

CLEAR = FromMM(0.155)
STEPS = [0.0625 * k for k in range(1, 6)]
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)


def main(pcb, drcfile):
    b = pcbnew.LoadBoard(pcb)
    d = json.load(open(drcfile))
    vias = [t for t in b.GetTracks() if t.GetClass() == 'PCB_VIA']
    locked = {it.m_Uuid.AsString() for g in b.Groups() if g.IsLocked() for it in g.GetItems()}   # routed core bar
    bad = []
    for v in d['violations']:
        if v['severity'] != 'error' or v['type'] != 'clearance':
            continue
        for it in v['items']:
            if it['description'].startswith('Via ['):
                x, y = FromMM(it['pos']['x']), FromMM(it['pos']['y'])
                for via in vias:
                    p = via.GetPosition()
                    if via.m_Uuid.AsString() in locked:
                        continue            # part of the routed core bar: leave it alone
                    if abs(p.x - x) < 2000 and abs(p.y - y) < 2000 and not via.IsLocked() and via not in bad:
                        bad.append(via)
    rules = [z for z in b.Zones() if z.GetIsRuleArea()]
    pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
    tracks = list(b.GetTracks())
    fixed = 0
    for via in bad:
        net = via.GetNetCode()
        c0 = via.GetPosition()
        own = []
        for t in tracks:
            if t.GetClass() == 'PCB_TRACK' and t.GetNetCode() == net:
                if t.GetStart() == c0:
                    own.append((t, 's'))
                elif t.GetEnd() == c0:
                    own.append((t, 'e'))
        others = [t for t in tracks if t.GetNetCode() != net]
        opads = [p for p in pads if p.GetNetCode() != net]

        def move(c):
            via.SetPosition(c)
            for t, k in own:
                t.SetStart(c) if k == 's' else t.SetEnd(c)

        def ok():
            box = via.GetBoundingBox(); box.Inflate(FromMM(2.0))
            for L in LAYERS:
                for it in [via] + [t for t, k in own if t.GetLayer() == L]:
                    sh = it.GetEffectiveShape(L)
                    for o in others + opads:
                        if o.IsOnLayer(L) and o.GetBoundingBox().Intersects(box) and sh.Collide(o.GetEffectiveShape(L), CLEAR):
                            return False
            return not any(z.Outline().Contains(via.GetPosition()) for z in rules)

        cands = sorted({(dx, dy) for s in STEPS for dx in (-s, 0, s) for dy in (-s, 0, s) if dx or dy}, key=lambda q: math.hypot(*q))
        for dx, dy in cands:
            move(VECTOR2I(c0.x + FromMM(dx), c0.y + FromMM(dy)))
            if ok():
                fixed += 1
                print('  moved via [%s] by (%.3f, %.3f)' % (via.GetNetname(), dx, dy))
                break
        else:
            move(c0)
    b.Save(pcb)
    print('nudged vias: %d of %d' % (fixed, len(bad)))


if __name__ == '__main__':
    main(*sys.argv[1:3])
