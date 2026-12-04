"""Incremental routing on an existing (hand-routed) board, built on gridroute.Router.

KiCad python:  python3.11 incroute.py BOARD.kicad_pcb PLAN.json [OUT]
PLAN = {"rip": [net, ...],                       # delete all tracks/vias of these nets first
        "route": [net, ...],                     # (re)route: every pad of the net joins the net's existing copper
        "connect": {net: [[ref, pad], ...]},     # only connect these pads to the net's existing copper/pads
        "width": {net: mm}}                      # track width per net (default 0.254)
Existing tracks, vias, pads and keep-out rule areas are obstacles.
"""
import sys, os, math, json, time, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from pcbnew import ToMM, FromMM, VECTOR2I
import gridroute as GR
from gridroute import G, TH, CLR, EPS, Router


class IncRouter(Router):
    def __init__(self, board, widths):
        Router.__init__(self, board)
        self.widths = widths
        self.width_of = {}
        self.state = {}
        self.pre_tree = {}
        self.lanes = []
        self.ends = {}
        self.failed = []

    def build_existing(self):
        b = self.b
        self.existing = collections.defaultdict(set)
        for t in b.GetTracks():
            net = t.GetNetname()
            n = self.nid(net) if net else -1
            if t.GetClass() == 'PCB_VIA':
                p = t.GetPosition(); x, y = ToMM(p.x), ToMM(p.y)
                rad = ToMM(t.GetWidth(pcbnew.F_Cu)) / 2
                self.mark_disk((0, 1), n, x, y, rad, CLR + TH + EPS)
                r, c = self.cell(x, y)
                self.existing[net].update({(0, r, c), (1, r, c)})
                continue
            L = 0 if t.GetLayer() == pcbnew.F_Cu else 1
            a, e = t.GetStart(), t.GetEnd()
            ax, ay, ex, ey = ToMM(a.x), ToMM(a.y), ToMM(e.x), ToMM(e.y)
            hw = ToMM(t.GetWidth()) / 2
            Ln = math.hypot(ex - ax, ey - ay)
            steps = max(1, int(Ln / (G * 0.5)))
            for k in range(steps + 1):
                x = ax + (ex - ax) * k / steps; y = ay + (ey - ay) * k / steps
                self.mark_disk((L,), n, x, y, hw, CLR + TH + EPS)
                r, c = self.cell(x, y)
                self.existing[net].add((L, r, c))
        # keep-out rule areas
        for z in b.Zones():
            if not z.GetIsRuleArea() or not z.GetDoNotAllowTracks():
                continue
            layers = [i for i, L in enumerate(self.layers) if z.IsOnLayer(L)]
            ol = z.Outline()
            bb = ol.BBox()
            r1, c1 = self.cell(ToMM(bb.GetLeft()), ToMM(bb.GetTop()))
            r2, c2 = self.cell(ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
            for r in range(max(r1 - 3, 0), min(r2 + 3, self.H - 1) + 1):
                for c in range(max(c1 - 3, 0), min(c2 + 3, self.W - 1) + 1):
                    x, y = self.xy(r, c)
                    if ol.Contains(VECTOR2I(FromMM(x), FromMM(y))):
                        for L in layers:
                            self.owner[L * self.N + r * self.W + c] = -1

    # wide tracks: a cell is usable only if its neighbourhood (extra half width) is usable too
    def wide_ok(self, n, L, r, c, k):
        for dr in range(-k, k + 1):
            for dc in range(-k, k + 1):
                if dr * dr + dc * dc > k * k + 1:
                    continue
                rr, cc = r + dr, c + dc
                if not (0 <= rr < self.H and 0 <= cc < self.W):
                    return False
                if not self.passable(n, L, rr, cc):
                    return False
        return True


def pad_cells(R, pad, n):
    p = pad.GetPosition(); cx, cy = ToMM(p.x), ToMM(p.y)
    bbp = pad.GetBoundingBox()
    hw, hh = ToMM(bbp.GetWidth()) / 2, ToMM(bbp.GetHeight()) / 2
    cells = []
    for L, Ly in enumerate(R.layers):
        if not pad.IsOnLayer(Ly):
            continue
        r1, c1 = R.cell(cx - hw, cy - hh); r2, c2 = R.cell(cx + hw, cy + hh)
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                if R.padnet[L * R.N + r * R.W + c] == n:
                    cells.append((L, r, c))
    return cells, (cx, cy)


def components(R, b, net):
    """connected islands of a net's existing copper (tracks, vias, pads) -> list of (cell set, n_pads)"""
    items = [t for t in b.GetTracks() if t.GetNetname() == net]
    pads = [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname() == net]
    nodes = items + pads
    parent = list(range(len(nodes)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    def union(i, j):
        parent[find(i)] = find(j)
    def pts(o):
        if o.GetClass() == 'PCB_TRACK':
            return [o.GetStart(), o.GetEnd()]
        return [o.GetPosition()]
    for i, a in enumerate(nodes):
        for j in range(i + 1, len(nodes)):
            c = nodes[j]
            hit = False
            for p in pts(a):
                if c.GetClass() == 'PAD':
                    if any(c.IsOnLayer(L) for L in (pcbnew.F_Cu, pcbnew.B_Cu)) and c.HitTest(p, (a.GetWidth() // 2) if a.GetClass() == 'PCB_TRACK' else FromMM(0.3)):
                        if a.GetClass() != 'PCB_TRACK' or c.IsOnLayer(a.GetLayer()):
                            hit = True
                elif c.GetClass() == 'PCB_VIA':
                    if (p - c.GetPosition()).EuclideanNorm() < c.GetWidth(pcbnew.F_Cu) // 2:
                        hit = True
                else:
                    if (a.GetClass() == 'PCB_VIA' or c.GetLayer() == a.GetLayer()) and c.HitTest(p, 1000):
                        hit = True
                if hit:
                    break
            if not hit:
                for p in pts(c):
                    if a.GetClass() == 'PAD':
                        if a.HitTest(p, (c.GetWidth() // 2) if c.GetClass() == 'PCB_TRACK' else FromMM(0.3)) and (c.GetClass() != 'PCB_TRACK' or a.IsOnLayer(c.GetLayer())):
                            hit = True
                    elif a.GetClass() == 'PCB_VIA':
                        if (p - a.GetPosition()).EuclideanNorm() < a.GetWidth(pcbnew.F_Cu) // 2:
                            hit = True
                    elif (c.GetClass() == 'PCB_VIA' or c.GetClass() == 'PAD' or c.GetLayer() == a.GetLayer()) and a.HitTest(p, 1000):
                        hit = True
                    if hit:
                        break
            if hit:
                union(i, j)
    groups = collections.defaultdict(list)
    for i in range(len(nodes)):
        groups[find(i)].append(nodes[i])
    n = R.nid(net)
    out = []
    for g in groups.values():
        cells = set()
        npads = 0
        for o in g:
            if o.GetClass() == 'PAD':
                cells |= set(pad_cells(R, o, n)[0]); npads += 1
            elif o.GetClass() == 'PCB_VIA':
                r, c = R.cell(ToMM(o.GetPosition().x), ToMM(o.GetPosition().y))
                cells |= {(0, r, c), (1, r, c)}
            else:
                L = 0 if o.GetLayer() == pcbnew.F_Cu else 1
                a, e = o.GetStart(), o.GetEnd()
                ax, ay, ex, ey = ToMM(a.x), ToMM(a.y), ToMM(e.x), ToMM(e.y)
                st = max(1, int(math.hypot(ex - ax, ey - ay) / (G * 0.5)))
                for k in range(st + 1):
                    r, c = R.cell(ax + (ex - ax) * k / st, ay + (ey - ay) * k / st)
                    cells.add((L, r, c))
        cx = sum(cc[2] for cc in cells) / max(len(cells), 1); cy = sum(cc[1] for cc in cells) / max(len(cells), 1)
        out.append((cells, npads, R.xy(int(cy), int(cx))))
    out.sort(key=lambda t: -t[1])
    return out


def run(inp, plan, out):
    b = pcbnew.LoadBoard(inp)
    rip = set(plan.get('rip', []))
    for t in list(b.GetTracks()):
        if t.GetNetname() in rip:
            b.Remove(t)
    b.Save(out)
    b = pcbnew.LoadBoard(out)
    R = IncRouter(b, plan.get('width', {}))
    R.build()
    R.build_existing()
    # no-go boxes for NEW copper (keeps pour channels open), e.g. [["F.Cu", x1, y1, x2, y2]]
    for lname, x1, y1, x2, y2 in plan.get('nogo', []):
        L = 0 if lname == 'F.Cu' else 1
        r1, c1 = R.cell(x1, y1); r2, c2 = R.cell(x2, y2)
        for r in range(max(r1, 0), min(r2, R.H - 1) + 1):
            for c in range(max(c1, 0), min(c2, R.W - 1) + 1):
                i = L * R.N + r * R.W + c
                if R.padnet[i] == 0:
                    R.owner[i] = -1
    pads = collections.defaultdict(list)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname():
                pads[p.GetNetname()].append(p)
    jobs = []
    for net in plan.get('route', []):
        jobs.append((net, 'components', None))
    # KiCad ratsnest pairs: connect object A to object B (by uuid)
    byuuid = {}
    for t in b.GetTracks():
        byuuid[t.m_Uuid.AsString()] = t
    for fp in b.GetFootprints():
        for p in fp.Pads():
            byuuid[p.m_Uuid.AsString()] = p
    for net, ua, ub in plan.get('pairs', []):
        A, B = byuuid.get(ua), byuuid.get(ub)
        if A is None or B is None:
            print('  pair objects not found', net)
            continue
        jobs.append((net, ('pair', A, B), None))
    for net, lst in plan.get('connect', {}).items():
        want = set((r, str(pn)) for r, pn in lst)
        src = [p for p in pads[net] if (p.GetParentFootprint().GetReference(), p.GetNumber()) in want]
        jobs.append((net, src, [p for p in pads[net] if p not in src]))
    fails = 0
    t0 = time.time()
    for net, plist, others in jobs:
        n = R.nid(net)
        w = R.widths.get(net, GR.TW)
        k = int(math.ceil(max(0.0, w / 2 - TH) / G))
        if isinstance(plist, tuple) and plist[0] == 'pair':
            def objcells(o):
                if o.GetClass() == 'PAD':
                    return pad_cells(R, o, n)
                if o.GetClass() == 'PCB_VIA':
                    r, c = R.cell(ToMM(o.GetPosition().x), ToMM(o.GetPosition().y))
                    return [(0, r, c), (1, r, c)], (ToMM(o.GetPosition().x), ToMM(o.GetPosition().y))
                L = 0 if o.GetLayer() == pcbnew.F_Cu else 1
                a, e = o.GetStart(), o.GetEnd()
                ax, ay, ex, ey = ToMM(a.x), ToMM(a.y), ToMM(e.x), ToMM(e.y)
                st = max(1, int(math.hypot(ex - ax, ey - ay) / (G * 0.5)))
                cs = []
                for kk in range(st + 1):
                    r, c = R.cell(ax + (ex - ax) * kk / st, ay + (ey - ay) * kk / st)
                    cs.append((L, r, c))
                return cs, ((ax + ex) / 2, (ay + ey) / 2)
            ca, xa = objcells(plist[1])
            cb, xb = objcells(plist[2])
            tree = set(cb)
            srcs = [(ca, xa)] if ca else []
        elif plist == 'components':
            comps = components(R, b, net)
            if not comps:
                continue
            tree = set(comps[0][0])
            srcs = [(list(c), xy) for c, npd, xy in comps[1:] if c]
            print('  %s: %d island(s) to join' % (net, len(srcs)))
        else:
            tree = set(R.existing.get(net, set()))
            if others is not None:
                for p in others:
                    tree |= set(pad_cells(R, p, n)[0])
            srcs = [pad_cells(R, p, n) for p in plist]
            srcs = [s for s in srcs if s[0]]
        if not tree and srcs:
            tree = set(srcs[0][0]); srcs = srcs[1:]
        # connect nearest first
        while srcs:
            best = None
            tl = list(tree)
            sample = tl[::max(1, len(tl) // 400)]
            for i, (cells, (x, y)) in enumerate(srcs):
                r, c = R.cell(x, y)
                d = min(abs(t[1] - r) + abs(t[2] - c) for t in sample)
                if best is None or d < best[0]:
                    best = (d, i)
            cells, (x, y) = srcs.pop(best[1])
            if any(cc in tree for cc in cells):
                continue
            r, c = R.cell(x, y)
            goal = min(sample, key=lambda t: abs(t[1] - r) + abs(t[2] - c))
            gx, gy = R.xy(goal[1], goal[2])
            # widen: temporarily treat a cell as passable only if its neighbourhood is
            orig = R.passable
            if k > 0:
                okcache = {}
                def wide_pass(nn, L, rr, cc, _k=k, _n=n):
                    key = (L, rr, cc)
                    if key not in okcache:
                        okcache[key] = IncRouter.wide_ok(R, _n, L, rr, cc, _k)
                    return okcache[key]
            path = None
            for margin in (6.0, 15.0, None):
                if margin is None:
                    box = None
                else:
                    r1, c1 = R.cell(min(x, gx) - margin, min(y, gy) - margin)
                    r2, c2 = R.cell(max(x, gx) + margin, max(y, gy) + margin)
                    box = (max(r1, 0), max(c1, 0), min(r2, R.H - 1), min(c2, R.W - 1))
                path, exp = R.astar(n, cells, tree, (gx, gy), box)
                if path:
                    break
            if path is None:
                fails += 1
                R.failed.append((net, (round(x, 2), round(y, 2))))
                print('  FAIL', net, (round(x, 2), round(y, 2)))
                continue
            if k > 0:
                # verify the path's neighbourhood; if too tight fall back to the default width for this hop
                if all(cell in tree or R.padnet[cell[0] * R.N + cell[1] * R.W + cell[2]] == n or IncRouter.wide_ok(R, n, cell[0], cell[1], cell[2], k) for cell in path):
                    R.width_of[len(R.tracks)] = w
                else:
                    print('  note: %s hop at (%.2f,%.2f) routed at default width' % (net, x, y))
            start = len(R.tracks)
            R.commit(n, path)
            ww = w if R.width_of.get(start) else GR.TW
            for i in range(start, len(R.tracks)):
                R.width_of[i] = ww
            if ww > GR.TW:
                for s in path:
                    xx, yy = R.xy(s[1], s[2])
                    R.mark_disk((s[0],), n, xx, yy, ww / 2, CLR + TH + EPS)
            tree |= set(path) | set(cells)
    print('incremental routing: %d jobs, %d failed, %.0fs, %d tracks, %d vias' % (len(jobs), fails, time.time() - t0, len(R.tracks), len(R.vias)))
    # write with per-track width
    nets = {name: b.FindNet(name) for name in R.netid}
    for i, (L, r1, c1, r2, c2, n) in enumerate(R.tracks):
        t = pcbnew.PCB_TRACK(b)
        x1, y1 = R.xy(r1, c1); x2, y2 = R.xy(r2, c2)
        t.SetStart(VECTOR2I(FromMM(x1), FromMM(y1))); t.SetEnd(VECTOR2I(FromMM(x2), FromMM(y2)))
        t.SetWidth(FromMM(R.width_of.get(i, GR.TW))); t.SetLayer(R.layers[L]); t.SetNet(nets[R.netname[n]])
        b.Add(t)
    for (r, c, n) in R.vias:
        v = pcbnew.PCB_VIA(b)
        x, y = R.xy(r, c)
        v.SetPosition(VECTOR2I(FromMM(x), FromMM(y))); v.SetWidth(FromMM(GR.VIA_D)); v.SetDrill(FromMM(GR.VIA_DR))
        v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(nets[R.netname[n]])
        b.Add(v)
    b.Save(out)
    return fails


if __name__ == '__main__':
    inp, planf = sys.argv[1], sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else inp
    sys.exit(1 if run(inp, json.load(open(planf)), out) else 0)
