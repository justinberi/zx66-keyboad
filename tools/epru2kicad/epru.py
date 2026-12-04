"""Minimal reader for EasyEDA Pro v2 '.epru' project documents (inside .epro2 zip)."""
import json, math, collections

MIL = 0.0254  # mm per mil


def load(path):
    lines = open(path, encoding='utf-8').read().split('\n')
    docs = []
    cur = None
    for l in lines:
        if not l.startswith('{"type"'):
            continue
        h, _, b = l.partition('||')
        h = json.loads(h)
        b = b[:-1] if b.endswith('|') else b
        try:
            b = json.loads(b) if b else {}
        except Exception:
            b = {'_raw': b}
        if h['type'] == 'DOCHEAD':
            cur = {'head': b, 'els': []}
            docs.append(cur)
        cur['els'].append((h, b))
    for d in docs:
        d['type'] = d['head'].get('docType')
        d['uuid'] = d['head'].get('uuid')
        meta = [b for h, b in d['els'] if h['type'] == 'META']
        d['meta'] = meta[0] if meta else {}
        d['title'] = d['meta'].get('title')
    return docs


def by_type(doc, t):
    return [(h, b) for h, b in doc['els'] if h['type'] == t]


def path_segments(path):
    """Parse an EasyEDA Pro path (flat list) into segments in source units (y-up).
    Returns list of ('L', p0, p1) and ('A', p0, p1, sweep_deg) ; or [('C', c, r)] for circles;
    or [('R', x, ytop, w, h, rot, rad)]."""
    if not path:
        return []
    if isinstance(path[0], str):
        k = path[0]
        if k == 'CIRCLE':
            return [('C', (path[1], path[2]), path[3])]
        if k == 'R':
            return [('R',) + tuple(path[1:7])]
        raise ValueError('unknown path head %r' % k)
    segs = []
    i = 0
    cur = (path[0], path[1])
    start = cur
    i = 2
    mode = 'L'
    while i < len(path):
        tok = path[i]
        if isinstance(tok, str):
            mode = tok
            i += 1
            continue
        if mode == 'L':
            p = (path[i], path[i + 1])
            segs.append(('L', cur, p))
            cur = p
            i += 2
        elif mode == 'ARC':
            ang = path[i]
            p = (path[i + 1], path[i + 2])
            segs.append(('A', cur, p, ang))
            cur = p
            i += 3
        elif mode == 'CARC':
            ang = path[i]
            p = (path[i + 1], path[i + 2])
            segs.append(('A', cur, p, ang))
            cur = p
            i += 3
        else:
            raise ValueError('unknown path mode %r' % mode)
    return segs


def arc_mid(p0, p1, sweep_deg):
    """Midpoint of an arc from p0 to p1 sweeping sweep_deg (CCW positive, y-up coords)."""
    a = math.radians(sweep_deg)
    if abs(a) < 1e-9:
        return ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    chord = math.hypot(dx, dy)
    r = chord / (2 * math.sin(abs(a) / 2))
    # centre: rotate chord midpoint perpendicular
    mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
    d = math.sqrt(max(r * r - (chord / 2) ** 2, 0))
    # unit perpendicular (left of p0->p1)
    ux, uy = -dy / chord, dx / chord
    sgn = 1 if a > 0 else -1
    if abs(a) > math.pi:
        sgn = -sgn
    cx, cy = mx + sgn * ux * d, my + sgn * uy * d
    a0 = math.atan2(p0[1] - cy, p0[0] - cx)
    am = a0 + a / 2
    return (cx + r * math.cos(am), cy + r * math.sin(am))


def polygon_points(segs, arc_steps_per_90=8):
    """Flatten segments to a point list (source units)."""
    pts = []
    for s in segs:
        if s[0] == 'L':
            if not pts:
                pts.append(s[1])
            pts.append(s[2])
        elif s[0] == 'A':
            p0, p1, ang = s[1], s[2], s[3]
            if not pts:
                pts.append(p0)
            n = max(2, int(abs(ang) / 90 * arc_steps_per_90))
            a = math.radians(ang)
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            chord = math.hypot(dx, dy)
            if chord < 1e-9 or abs(a) < 1e-9:
                pts.append(p1)
                continue
            r = chord / (2 * math.sin(abs(a) / 2))
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            d = math.sqrt(max(r * r - (chord / 2) ** 2, 0))
            ux, uy = -dy / chord, dx / chord
            sgn = 1 if a > 0 else -1
            if abs(a) > math.pi:
                sgn = -sgn
            cx, cy = mx + sgn * ux * d, my + sgn * uy * d
            a0 = math.atan2(p0[1] - cy, p0[0] - cx)
            for k in range(1, n + 1):
                t = a0 + a * k / n
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return pts
