"""Remove dangling track stubs and merge nothing else. KiCad python: python3.11 cleanup.py BOARD.kicad_pcb"""
import sys
import pcbnew


def anchored(b, t, p, tracks_at, vias_at, pads):
    L = t.GetLayer()
    key = (p.x, p.y)
    for o in tracks_at.get((key, L), []):
        if o is not t:
            return True
    if key in vias_at:
        return True
    for pad in pads:
        if pad.IsOnLayer(L) and pad.GetNetCode() == t.GetNetCode() and pad.HitTest(p, t.GetWidth() // 2):
            return True
    return False


def split_tees(b):
    """split a track wherever another same-net track ends on its interior, so connectivity is end-to-end"""
    changed = True
    nsplit = 0
    while changed:
        changed = False
        tr = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK']
        ends = {}
        for t in tr:
            for p in (t.GetStart(), t.GetEnd()):
                ends.setdefault((t.GetNetCode(), t.GetLayer()), set()).add((p.x, p.y))
        for o in tr:
            s0 = pcbnew.VECTOR2I(o.GetStart().x, o.GetStart().y)
            e0 = pcbnew.VECTOR2I(o.GetEnd().x, o.GetEnd().y)
            for (x, y) in ends.get((o.GetNetCode(), o.GetLayer()), ()):
                if abs(x - s0.x) + abs(y - s0.y) < 20000 or abs(x - e0.x) + abs(y - e0.y) < 20000:
                    continue                      # at (or within 20 um of) an end: not a tee
                # exactly on the segment (grid-routed, so collinear points are exact up to rounding)
                cross = (e0.x - s0.x) * (y - s0.y) - (e0.y - s0.y) * (x - s0.x)
                L = ((e0.x - s0.x) ** 2 + (e0.y - s0.y) ** 2) ** 0.5
                if L == 0 or abs(cross) / L > 2000:
                    continue
                if min(s0.x, e0.x) - 2000 <= x <= max(s0.x, e0.x) + 2000 and min(s0.y, e0.y) - 2000 <= y <= max(s0.y, e0.y) + 2000:
                    n = pcbnew.PCB_TRACK(b)
                    n.SetLayer(o.GetLayer()); n.SetWidth(o.GetWidth()); n.SetNet(o.GetNet())
                    n.SetStart(pcbnew.VECTOR2I(x, y)); n.SetEnd(pcbnew.VECTOR2I(e0.x, e0.y))
                    o.SetEnd(pcbnew.VECTOR2I(x, y))
                    b.Add(n)
                    nsplit += 1
                    changed = True
                    break
            if changed:
                break
    return nsplit


def cleanup(b):
    pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
    removed = 0
    for _ in range(1):
        tracks_at = {}
        vias_at = set()
        tr = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK']
        for t in tr:
            for p in (t.GetStart(), t.GetEnd()):
                tracks_at.setdefault(((p.x, p.y), t.GetLayer()), []).append(t)
        for v in b.GetTracks():
            if v.GetClass() == 'PCB_VIA':
                vias_at.add((v.GetPosition().x, v.GetPosition().y))
        dead = [t for t in tr if not (anchored(b, t, t.GetStart(), tracks_at, vias_at, pads) and anchored(b, t, t.GetEnd(), tracks_at, vias_at, pads))]
        if not dead:
            break
        for t in dead:
            b.Remove(t)
        removed += len(dead)
    # vias that connect to nothing on one side are left for DRC to report
    return removed


if __name__ == '__main__':
    # each step in a fresh interpreter: the swig board/track lists are unreliable after Save()/Remove()
    import subprocess
    if len(sys.argv) > 2:
        b = pcbnew.LoadBoard(sys.argv[1])
        if sys.argv[2] == 'split':
            n = split_tees(b)
        else:
            n = cleanup(b)
        b.Save(sys.argv[1])
        print('RESULT', n)
        sys.exit(0)
    ns = int([l for l in subprocess.run([sys.executable, __file__, sys.argv[1], 'split'], capture_output=True, text=True).stdout.splitlines() if l.startswith('RESULT')][-1].split()[1])
    total = 0
    while True:
        r = subprocess.run([sys.executable, __file__, sys.argv[1], 'pass'], capture_output=True, text=True)
        n = int([l for l in r.stdout.splitlines() if l.startswith('RESULT')][-1].split()[1])
        total += n
        if not n:
            break
    print('split', ns, 'tee junctions; removed', total, 'dangling track segments')
