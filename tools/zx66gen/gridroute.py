"""Small 2-layer grid router (A*) for the zx66 key boards.

KiCad python:  python3.11 gridroute.py BOARD.kicad_pcb [OUT.kicad_pcb]

* 0.125 mm grid, 45-degree moves, F.Cu prefers horizontal, B.Cu prefers vertical
* track 0.254 mm, clearance 0.15 mm, vias 0.6/0.3 mm, copper-edge 0.25 mm
* multi-pin nets are routed as a tree (each pad joins the nearest copper of its net)
Every geometric rule is applied conservatively on cell centres; KiCad DRC is the final check.
"""
import sys, os, math, heapq, time, collections
from array import array
import pcbnew
from pcbnew import ToMM, FromMM, VECTOR2I

G = float(os.environ.get("GR_GRID", "0.125"))   # grid pitch (mm)
TW = 0.254          # track width
CLR = float(os.environ.get("GR_CLR", "0.15"))   # copper clearance (router target; DRC asks 0.15)
EDGE = float(os.environ.get('GR_EDGE', '0.25'))   # copper to edge / cut-out
HOLE = 0.25         # copper to NPTH hole
VIA_D, VIA_DR = 0.6, 0.3
EPS = 0.03
VIA_COST = 24.0     # in grid steps
PREF = 1.0
NONPREF = 1.4   # must stay below the diagonal step cost (1.414*1.15) or straight runs become sawtooth

TH = TW / 2
R_TRACK = TH + CLR + TH + EPS            # other-net track centre keep-out around a track centre
R_VIA = VIA_D / 2 + CLR + TH + EPS       # around a via centre (for other-net tracks)


class Router:
    def __init__(self, board):
        self.b = board
        bb = board.GetBoardEdgesBoundingBox()
        self.x0 = ToMM(bb.GetLeft()) - 1.0
        self.y0 = ToMM(bb.GetTop()) - 1.0
        # align the grid to the fine-pitch FPC pads so every pad centre line is a grid column
        j1 = board.FindFootprintByReference('J1')
        if j1 is not None:
            p1 = [p for p in j1.Pads() if p.GetNumber() == '1'][0].GetPosition()
            ax, ay = ToMM(p1.x), ToMM(p1.y)
            self.x0 = ax - math.ceil((ax - self.x0) / G) * G
            self.y0 = ay - math.ceil((ay - self.y0) / G) * G
        self.W = int(math.ceil((ToMM(bb.GetWidth()) + 2.0) / G)) + 1
        self.H = int(math.ceil((ToMM(bb.GetHeight()) + 2.0) / G)) + 1
        self.N = self.W * self.H
        print('grid %dx%d' % (self.W, self.H))
        self.owner = array('i', bytes(4 * 2 * self.N))    # flat [L*N + r*W + c]: 0 free, -1 blocked, >0 net
        self.padnet = array('i', bytes(4 * 2 * self.N))   # exact pad copper of a net
        self.netid = {}
        self.netname = {}
        self.layers = [pcbnew.F_Cu, pcbnew.B_Cu]
        self.tracks = []
        self.vias = []

    # ---------------------------------------------------------------- helpers
    def nid(self, name):
        if name not in self.netid:
            self.netid[name] = len(self.netid) + 1
            self.netname[self.netid[name]] = name
        return self.netid[name]

    def cell(self, x, y):
        return int(round((y - self.y0) / G)), int(round((x - self.x0) / G))

    def xy(self, r, c):
        return self.x0 + c * G, self.y0 + r * G

    def setcell(self, L, r, c, n, pad=False):
        i = L * self.N + r * self.W + c
        if pad and n > 0:
            self.padnet[i] = n
        o = self.owner[i]
        if n == -1:
            self.owner[i] = -1
        elif o == 0:
            self.owner[i] = n
        elif o > 0 and o != n:
            self.owner[i] = -1

    def mark_shape(self, layers, n, cx, cy, hw, hh, R, disk=False, pad=False):
        """mark every cell whose centre lies within R of the rect (or disk radius hw) centred (cx, cy)"""
        r1, c1 = self.cell(cx - hw - R, cy - hh - R)
        r2, c2 = self.cell(cx + hw + R, cy + hh + R)
        r1, c1 = max(r1 - 1, 0), max(c1 - 1, 0)
        r2, c2 = min(r2 + 1, self.H - 1), min(c2 + 1, self.W - 1)
        R2 = R * R
        for r in range(r1, r2 + 1):
            y = self.y0 + r * G
            for c in range(c1, c2 + 1):
                x = self.x0 + c * G
                if disk:
                    d = math.hypot(x - cx, y - cy) - hw
                    d = d if d > 0 else 0.0
                    inside = d <= 1e-9
                    hit = d < R
                else:
                    dx = abs(x - cx) - hw; dy = abs(y - cy) - hh
                    dx = dx if dx > 0 else 0.0; dy = dy if dy > 0 else 0.0
                    dd = dx * dx + dy * dy
                    inside = dd <= 1e-12
                    hit = dd < R2
                if hit:
                    for L in layers:
                        self.setcell(L, r, c, n, pad=(pad and inside))

    def mark_rect(self, layers, n, cx, cy, hw, hh, R, pad=False):
        self.mark_shape(layers, n, cx, cy, hw, hh, R, disk=False, pad=pad)

    def mark_disk(self, layers, n, cx, cy, rad, R, pad=False):
        self.mark_shape(layers, n, cx, cy, rad, rad, R, disk=True, pad=pad)

    # ---------------------------------------------------------------- obstacles
    def build(self):
        b = self.b
        t0 = time.time()
        # board area (outline with cut-out holes)
        ps = pcbnew.SHAPE_POLY_SET()
        b.GetBoardPolygonOutlines(ps, False)
        contours = []
        for i in range(ps.OutlineCount()):
            contours.append(ps.Outline(i))
            for h in range(ps.HoleCount(i)):
                contours.append(ps.Hole(i, h))
        edges = []
        for ch in contours:
            pts = [(ToMM(ch.CPoint(k).x), ToMM(ch.CPoint(k).y)) for k in range(ch.PointCount())]
            for k in range(len(pts)):
                edges.append((pts[k], pts[(k + 1) % len(pts)]))
        # scanline even-odd fill: cells outside the board (or inside cut-outs) are blocked
        for r in range(self.H):
            y = self.y0 + r * G
            xi = []
            for (ax, ay), (bx, by) in edges:
                if (ay > y) != (by > y):
                    xi.append(ax + (y - ay) * (bx - ax) / (by - ay))
            xi.sort()
            ins = bytearray(self.W)
            for k in range(0, len(xi) - 1, 2):
                c1 = max(int(math.ceil((xi[k] - self.x0) / G)), 0)
                c2 = min(int(math.floor((xi[k + 1] - self.x0) / G)), self.W - 1)
                for c in range(c1, c2 + 1):
                    ins[c] = 1
            base = r * self.W
            for c in range(self.W):
                if not ins[c]:
                    self.owner[base + c] = -1
                    self.owner[self.N + base + c] = -1
        # keep EDGE + TH away from every contour segment
        R = EDGE + TH + EPS
        for (ax, ay), (bx, by) in edges:
            L = math.hypot(bx - ax, by - ay)
            steps = max(1, int(L / (G * 0.5)))
            for k in range(steps + 1):
                x = ax + (bx - ax) * k / steps; y = ay + (by - ay) * k / steps
                self.mark_disk((0, 1), -1, x, y, 0.0, R)
        # also keep away from every Edge.Cuts primitive directly (footprint cut-outs included)
        shapes = [d for d in b.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts and d.GetClass() == 'PCB_SHAPE']
        for fp in b.GetFootprints():
            shapes += [g for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.Edge_Cuts and g.GetClass() == 'PCB_SHAPE']
        for sh in shapes:
            pts = []
            st = sh.GetShape()
            if st == pcbnew.SHAPE_T_SEGMENT:
                a, c = sh.GetStart(), sh.GetEnd()
                pts = [(ToMM(a.x), ToMM(a.y)), (ToMM(c.x), ToMM(c.y))]
            elif st == pcbnew.SHAPE_T_ARC:
                cen = sh.GetCenter(); rad = ToMM(sh.GetRadius())
                a0 = sh.GetArcAngleStart().AsRadians(); da = sh.GetArcAngle().AsRadians()
                n = max(4, int(abs(da) * rad / (G * 0.5)) + 1)
                pts = [(ToMM(cen.x) + rad * math.cos(a0 + da * k / n), ToMM(cen.y) + rad * math.sin(a0 + da * k / n)) for k in range(n + 1)]
            elif st == pcbnew.SHAPE_T_CIRCLE:
                cen = sh.GetCenter(); rad = ToMM(sh.GetRadius())
                pts = [(ToMM(cen.x) + rad * math.cos(2 * math.pi * k / 64), ToMM(cen.y) + rad * math.sin(2 * math.pi * k / 64)) for k in range(65)]
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                L = math.hypot(bx - ax, by - ay)
                steps = max(1, int(L / (G * 0.5)))
                for k in range(steps + 1):
                    self.mark_disk((0, 1), -1, ax + (bx - ax) * k / steps, ay + (by - ay) * k / steps, 0.0, R)
        # pads and holes
        for fp in b.GetFootprints():
            for pad in fp.Pads():
                p = pad.GetPosition(); cx, cy = ToMM(p.x), ToMM(p.y)
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    d = ToMM(pad.GetDrillSize().x)
                    self.mark_disk((0, 1), -1, cx, cy, d / 2, HOLE + TH + EPS)
                    continue
                net = pad.GetNetname()
                n = self.nid(net) if net else -1
                layers = [i for i, L in enumerate(self.layers) if pad.IsOnLayer(L)]
                bbp = pad.GetBoundingBox()
                hw, hh = ToMM(bbp.GetWidth()) / 2, ToMM(bbp.GetHeight()) / 2
                clr = CLR
                try:                                   # honour a pad's own local clearance (e.g. fiducials 0.475 mm)
                    lc = pad.GetLocalClearance()
                    if lc is not None and ToMM(lc) > clr:
                        clr = ToMM(lc)
                except Exception:
                    pass
                if pad.GetShape(pcbnew.PADSTACK.ALL_LAYERS) == pcbnew.PAD_SHAPE_CIRCLE:
                    self.mark_disk(layers, n, cx, cy, hw, clr + TH + EPS, pad=True)
                else:
                    self.mark_rect(layers, n, cx, cy, hw, hh, clr + TH + EPS, pad=True)
                if pad.HasHole():
                    d = ToMM(pad.GetDrillSize().x)
                    self.mark_disk((0, 1), n, cx, cy, d / 2, HOLE + TH + EPS)
        print('obstacles built in %.1fs' % (time.time() - t0))

    # ---------------------------------------------------------------- search
    def passable(self, n, L, r, c):
        i = L * self.N + r * self.W + c
        if self.padnet[i] == n:
            return True
        o = self.owner[i]
        return o == 0 or o == n

    def via_ok(self, n, r, c):
        rad = R_VIA - R_TRACK + 0.75 * G     # conservative: sampling gaps between cell centres
        k = int(math.ceil(rad / G))
        for L in (0, 1):
            for dr in range(-k, k + 1):
                for dc in range(-k, k + 1):
                    rr, cc = r + dr, c + dc
                    if not (0 <= rr < self.H and 0 <= cc < self.W):
                        return False
                    if math.hypot(dr * G, dc * G) <= rad + 1e-9:
                        if not self.passable(n, L, rr, cc):
                            return False
        return True

    def astar(self, n, sources, targets, goal_xy, box=None):
        """sources: list of (L,r,c); targets: set of (L,r,c). Returns path list of (L,r,c)."""
        W, H = self.W, self.H
        gx, gy = goal_xy
        gr, gc = (gy - self.y0) / G, (gx - self.x0) / G
        def h(r, c):
            dr, dc = abs(r - gr), abs(c - gc)
            return (max(dr, dc) + 0.414 * min(dr, dc)) * 1.15
        if box:
            r1, c1, r2, c2 = box
        else:
            r1, c1, r2, c2 = 0, 0, H - 1, W - 1
        openq = []
        gbest = {}
        parent = {}
        for s in sources:
            gbest[s] = 0.0
            heapq.heappush(openq, (h(s[1], s[2]), 0.0, s))
            parent[s] = None
        moves = [(0, 1, 1.0, 'h'), (0, -1, 1.0, 'h'), (1, 0, 1.0, 'v'), (-1, 0, 1.0, 'v'),
                 (1, 1, 1.414, 'd'), (1, -1, 1.414, 'd'), (-1, 1, 1.414, 'd'), (-1, -1, 1.414, 'd')]
        pref = {0: 'h', 1: 'v'}
        expanded = 0
        owner = self.owner; padnet = self.padnet
        N, Wd = self.N, self.W
        while openq:
            f, g, s = heapq.heappop(openq)
            if g > gbest.get(s, 1e18) + 1e-9:
                continue
            if s in targets:
                path = []
                while s is not None:
                    path.append(s); s = parent[s]
                return path[::-1], expanded
            expanded += 1
            if expanded > int(os.environ.get("GR_MAXEXP", "600000")):
                return None, expanded
            L, r, c = s
            for dr, dc, cost, kind in moves:
                rr, cc = r + dr, c + dc
                if rr < r1 or rr > r2 or cc < c1 or cc > c2:
                    continue
                ii = L * N + rr * Wd + cc
                pn = padnet[ii]
                if pn != n:
                    o = owner[ii]
                    if not (o == 0 or o == n):
                        continue
                    if kind == 'd':
                        # do not cut corners between two blocked orthogonal cells
                        i1 = L * N + r * Wd + cc; i2 = L * N + rr * Wd + c
                        o1 = owner[i1]; o2 = owner[i2]
                        if (o1 != 0 and o1 != n and padnet[i1] != n) and (o2 != 0 and o2 != n and padnet[i2] != n):
                            continue
                m = PREF if (kind == pref[L] or kind == 'd') else NONPREF
                if kind == 'd':
                    m = 1.15
                ng = g + cost * m
                t = (L, rr, cc)
                if ng < gbest.get(t, 1e18) - 1e-9:
                    gbest[t] = ng; parent[t] = s
                    heapq.heappush(openq, (ng + h(rr, cc), ng, t))
            # via
            if padnet[L * N + r * Wd + c] != n:
                t = (1 - L, r, c)
                ng = g + VIA_COST
                if ng < gbest.get(t, 1e18) - 1e-9 and self.passable(n, 1 - L, r, c) and self.via_ok(n, r, c):
                    gbest[t] = ng; parent[t] = s
                    heapq.heappush(openq, (ng + h(r, c), ng, t))
        return None, expanded

    def commit(self, n, path, lane=False):
        """Turn a cell path into tracks/vias and mark keep-outs. Lanes only mark; they are written trimmed later."""
        if lane:
            for s in path:
                x, y = self.xy(s[1], s[2])
                self.mark_disk((s[0],), n, x, y, TH, CLR + TH + EPS)
            self.lanes.append((n, path))
            return
        self.ends.setdefault(n, set()).update((path[0], path[-1]))
        segs = []
        cur = [path[0]]
        for a, b2 in zip(path, path[1:]):
            if a[0] != b2[0]:
                segs.append(cur); self.vias.append((a[1], a[2], n)); cur = [b2]
                x, y = self.xy(a[1], a[2])
                self.mark_disk((0, 1), n, x, y, VIA_D / 2, CLR + TH + EPS)
            else:
                cur.append(b2)
        segs.append(cur)
        for seg in segs:
            L = seg[0][0]
            # compress collinear runs
            pts = [seg[0]]
            for i in range(1, len(seg) - 1):
                a, m, c = seg[i - 1], seg[i], seg[i + 1]
                if (m[1] - a[1], m[2] - a[2]) != (c[1] - m[1], c[2] - m[2]):
                    pts.append(m)
            if len(seg) > 1:
                pts.append(seg[-1])
            for a, c in zip(pts, pts[1:]):
                self.tracks.append((L, a[1], a[2], c[1], c[2], n))
            for s in seg:
                x, y = self.xy(s[1], s[2])
                self.mark_disk((L,), n, x, y, TH, CLR + TH + EPS)

    def route_net(self, name, pads, max_edges=None, start_ref=None):
        """pads: list of PAD objects of this net (on B.Cu or both). Resumable: state kept per net."""
        n = self.nid(name)
        def pad_cells(pad):
            p = pad.GetPosition(); cx, cy = ToMM(p.x), ToMM(p.y)
            bbp = pad.GetBoundingBox()
            hw, hh = ToMM(bbp.GetWidth()) / 2, ToMM(bbp.GetHeight()) / 2
            cells = []
            for L, Ly in enumerate(self.layers):
                if not pad.IsOnLayer(Ly):
                    continue
                r1, c1 = self.cell(cx - hw, cy - hh); r2, c2 = self.cell(cx + hw, cy + hh)
                for r in range(r1, r2 + 1):
                    for c in range(c1, c2 + 1):
                        if self.padnet[L * self.N + r * self.W + c] == n:
                            cells.append((L, r, c))
            return cells, (cx, cy)
        if name in self.state:
            info, done, tree, rest = self.state[name]
        else:
            pl = [(p, pad_cells(p)) for p in pads]
            pl = [(p, i) for p, i in pl if i[0]]
            if len(pl) < 2:
                return 0, 0
            k0 = 0
            if start_ref:
                for k, (p, i) in enumerate(pl):
                    if p.GetParentFootprint().GetReference() == start_ref:
                        k0 = k
            pl = [pl[k0]] + pl[:k0] + pl[k0 + 1:]
            info = [i for p, i in pl]
            done = [0]
            tree = set(info[0][0]) | (self.pre_tree.get(name, set()) if start_ref else set())
            rest = list(range(1, len(info)))
            self.state[name] = (info, done, tree, rest)
        fails = 0
        ok = 0
        edges = 0
        while rest and (max_edges is None or edges < max_edges):
            edges += 1
            best = None
            for j in rest:
                for i in done:
                    d = math.dist(info[i][1], info[j][1])
                    if best is None or d < best[0]:
                        best = (d, i, j)
            _, i, j = best
            rest.remove(j)
            src = info[j][0]
            # search box around both pads
            (ax, ay), (bx, by) = info[i][1], info[j][1]
            res = None
            for margin in (8.0, 25.0, None):
                if margin is None:
                    box = None
                else:
                    r1, c1 = self.cell(min(ax, bx) - margin, min(ay, by) - margin)
                    r2, c2 = self.cell(max(ax, bx) + margin, max(ay, by) + margin)
                    box = (max(r1, 0), max(c1, 0), min(r2, self.H - 1), min(c2, self.W - 1))
                path, exp = self.astar(n, src, tree, (ax, ay), box)
                if path:
                    res = path; break
            if res is None:
                fails += 1
                self.failed.append((name, info[j][1], info[i][1]))
                done.append(j)
                tree |= set(src)
                continue
            self.commit(n, res)
            tree |= set(res) | set(src)
            done.append(j)
            ok += 1
        return ok, fails

    def fanout(self, ref='J1', pitch=0.75):
        """Reserve escape lanes for a fine-pitch connector whose pads exit south: each pad drops straight down and
        turns outward (left half to the left, right half to the right) at staggered depths, 'pitch' apart."""
        fp = self.b.FindFootprintByReference(ref)
        if fp is None:
            return
        pads = [p for p in fp.Pads() if p.GetNumber().isdigit() and int(p.GetNumber()) <= 16 and p.GetNetname()
                and not p.GetNetname().startswith('unconnected')]
        if not pads:
            return
        cx = ToMM(fp.GetPosition().x)
        X = lambda p: ToMM(p.GetPosition().x)
        yend = [ToMM(p.GetPosition().y) + ToMM(p.GetBoundingBox().GetHeight()) / 2 for p in pads]
        y0 = max(yend) + 0.6
        left = sorted([p for p in pads if X(p) < cx], key=lambda p: X(p))            # outermost first
        right = sorted([p for p in pads if X(p) >= cx], key=lambda p: -X(p))
        allx = [ToMM(p.GetPosition().x) for p in fp.Pads() if p.GetNumber().isdigit() and int(p.GetNumber()) <= 16]
        xmin, xmax = min(allx), max(allx)
        for group, sgn, xedge in ((left, -1, xmin), (right, 1, xmax)):
            for j, p in enumerate(group):
                n = self.nid(p.GetNetname())
                yj = y0 + j * pitch
                xe = xedge + sgn * pitch * (j + 1)
                r0, c0 = self.cell(X(p), ToMM(p.GetPosition().y))
                r1, _ = self.cell(X(p), yj)
                _, c1 = self.cell(xe, yj)
                cands = []
                drop = [(1, r, c0) for r in range(r0, r1 + 1)]
                for xe2 in (xe, xedge - sgn * pitch * (j + 1)):        # outward, then the other way
                    _, c1 = self.cell(xe2, yj)
                    step = 1 if c1 > c0 else -1
                    cands.append(drop + [(1, r1, c) for c in range(c0 + step, c1 + step, step)])
                cands.append(drop)                                      # vertical escape only
                path = None
                for cand in cands:
                    if all(self.passable(n, L, r, c) for L, r, c in cand):
                        path = cand
                        break
                if path is None:
                    print('  fanout lane blocked for', p.GetNetname())
                    continue
                self.commit(n, path, lane=True)
                self.pre_tree.setdefault(p.GetNetname(), set()).update(path)

    def emit_lanes(self):
        """write each fan-out lane only up to the farthest point another path of its net attaches to"""
        for n, path in self.lanes:
            ends = self.ends.get(n, set())
            last = 0
            for i, c in enumerate(path):
                if c in ends:
                    last = i
            if last == 0:
                continue
            seg = path[:last + 1]
            pts = [seg[0]]
            for i in range(1, len(seg) - 1):
                a, m, c = seg[i - 1], seg[i], seg[i + 1]
                if (m[1] - a[1], m[2] - a[2]) != (c[1] - m[1], c[2] - m[2]):
                    pts.append(m)
            pts.append(seg[-1])
            for a, c in zip(pts, pts[1:]):
                self.tracks.append((a[0], a[1], a[2], c[1], c[2], n))

    def write(self):
        self.emit_lanes()
        b = self.b
        nets = {}
        for name in self.netid:
            nets[name] = b.FindNet(name)
        for (L, r1, c1, r2, c2, n) in self.tracks:
            t = pcbnew.PCB_TRACK(b)
            x1, y1 = self.xy(r1, c1); x2, y2 = self.xy(r2, c2)
            t.SetStart(VECTOR2I(FromMM(x1), FromMM(y1))); t.SetEnd(VECTOR2I(FromMM(x2), FromMM(y2)))
            t.SetWidth(FromMM(TW)); t.SetLayer(self.layers[L]); t.SetNet(nets[self.netname[n]])
            b.Add(t)
        for (r, c, n) in self.vias:
            v = pcbnew.PCB_VIA(b)
            x, y = self.xy(r, c)
            v.SetPosition(VECTOR2I(FromMM(x), FromMM(y))); v.SetWidth(FromMM(VIA_D)); v.SetDrill(FromMM(VIA_DR))
            v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(nets[self.netname[n]])
            b.Add(v)


def net_order(name):
    if name.startswith('SW') and name.endswith('_D'):
        return (0, name)
    if name.startswith('LED_D') or name == 'RGB':
        return (1, name)
    if name.startswith('ROW'):
        return (2, name)
    if 'COL' in name:
        return (3, name)
    if name in ('VCC33',):
        return (4, name)
    if name == 'VCC_RGB':
        return (5, name)
    if name == 'GND':
        return (6, name)
    return (9, name)


def route_once(inp, priority):
    b = pcbnew.LoadBoard(inp)
    for t in list(b.GetTracks()):
        b.Remove(t)
    R = Router(b)
    R.failed = []
    R.state = {}
    R.pre_tree = {}
    R.lanes = []
    R.ends = {}
    R.build()
    pads = collections.defaultdict(list)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() and not p.GetNetname().startswith('unconnected'):
                pads[p.GetNetname()].append(p)
    t0 = time.time()
    tot_ok = tot_fail = 0
    failed_nets = []
    order = sorted(pads, key=lambda nm: (0 if nm in priority else 1, priority.index(nm) if nm in priority else 0, net_order(nm)))
    R.pre_tree = {}
    R.fanout('J1')
    for name in order:
        ok, fl = R.route_net(name, pads[name], start_ref=('J1' if name in R.pre_tree else None))
        tot_ok += ok; tot_fail += fl
        if fl:
            failed_nets.append(name)
    print('routed %d connections, %d failed (%s), %.0fs, %d tracks, %d vias'
          % (tot_ok, tot_fail, ','.join(failed_nets), time.time() - t0, len(R.tracks), len(R.vias)))
    return b, R, tot_fail, failed_nets


def main(inp, out, attempts=int(os.environ.get("GR_ATTEMPTS", "6"))):
    priority = []
    best = None
    for k in range(attempts):
        b, R, nf, failed = route_once(inp, priority)
        if best is None or nf < best[2]:
            best = (b, R, nf)
        if nf == 0:
            break
        for nm in failed:
            if nm in priority:
                priority.remove(nm)
            priority.insert(0, nm)
    b, R, nf = best
    for f in R.failed:
        print('   fail', f)
    R.write()
    b.Save(out)
    return nf


if __name__ == '__main__':
    inp = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else inp
    sys.exit(1 if main(inp, out) else 0)
