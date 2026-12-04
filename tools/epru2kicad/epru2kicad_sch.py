"""Convert EasyEDA Pro v2 schematic pages (.epru) to KiCad .kicad_sch + a symbol library.

Plain python (no pcbnew needed).  Units: EasyEDA schematic unit = 10 mil = 0.254 mm, y-up.
"""
import sys, os, json, math, uuid, collections, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epru

U = 0.254  # mm per schematic unit
NS = uuid.UUID('6f1c1a52-6d2b-4a49-9a7e-2a0e0b8a6e66')

PIN_TYPES = {'IN': 'passive', 'OUT': 'passive', 'BI': 'passive', 'PASSIVE': 'passive',
             'POWER': 'passive', 'OPEN_C': 'passive', 'OPEN_E': 'passive', 'HIZ': 'passive'}


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'


def f(v):
    s = ('%.4f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def safe_name(s):
    s = re.sub(r'[:/\\"]', '_', s or 'unnamed')
    return s.strip() or 'unnamed'


def uid(*parts):
    return str(uuid.uuid5(NS, '|'.join(str(p) for p in parts)))


def rot(x, y, deg):
    a = math.radians(deg)
    c, s = round(math.cos(a), 12), round(math.sin(a), 12)
    return x * c - y * s, x * s + y * c


PWR_FLAG_LIB = '''(symbol "zx66:PWR_FLAG" (power) (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes)) (exclude_from_sim no) (in_bom yes) (on_board yes)
 (property "Reference" "#FLG" (at 0 1.905 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (property "Value" "PWR_FLAG" (at 0 3.81 0) (effects (font (size 1.27 1.27))))
 (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (property "Datasheet" "~" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (symbol "PWR_FLAG_0_0" (pin power_out line (at 0 0 90) (length 0) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27))))))
 (symbol "PWR_FLAG_0_1" (polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27)) (stroke (width 0) (type default)) (fill (type none)))))'''


class SymbolLib:
    def __init__(self, docs):
        self.docs = docs
        self.syms = {d['uuid']: d for d in docs if d['type'] == 'SYMBOL'}
        self.cache = {}

    def get(self, sym_uuid):
        """Return (name, sexpr, pins) for the symbol; pins: list of dict(num,name,x,y,rot,len) in units (y-up)."""
        if sym_uuid in self.cache:
            return self.cache[sym_uuid]
        d = self.syms[sym_uuid]
        name = safe_name(d['title'])
        attrs = collections.defaultdict(dict)
        for h, b in d['els']:
            if h['type'] == 'ATTR' and b.get('parentId'):
                attrs[b['parentId']][b['key']] = b
        pins = []
        gfx = []
        for h, b in d['els']:
            t = h['type']
            if t == 'PIN':
                a = attrs.get(h['id'], {})
                pins.append(dict(
                    num=str(a.get('Pin Number', {}).get('value', '')),
                    name=str(a.get('Pin Name', {}).get('value', '')),
                    ptype=str(a.get('Pin Type', {}).get('value', 'IN')),
                    x=b['x'], y=b['y'], rot=b.get('rotation') or 0, len=b.get('length') or 10,
                    display=b.get('display', True)))
            elif t == 'RECT':
                x1, y1, x2, y2 = b['dotX1'], b['dotY1'], b['dotX2'], b['dotY2']
                gfx.append('(rectangle (start %s %s) (end %s %s) (stroke (width 0.1524) (type default)) (fill (type %s)))'
                           % (f(x1 * U), f(-y1 * U), f(x2 * U), f(-y2 * U), 'background' if (b.get('fillColor') not in (None, 'none')) else 'none'))
            elif t == 'POLY':
                pts = b['points']
                if len(pts) < 2:
                    continue
                gfx.append('(polyline (pts %s) (stroke (width 0.1524) (type default)) (fill (type %s)))'
                           % (' '.join('(xy %s %s)' % (f(p['x'] * U), f(-p['y'] * U)) for p in pts),
                              'outline' if (b.get('closed') and b.get('fillColor') not in (None, 'none')) else 'none'))
            elif t in ('CIRCLE', 'ELLIPSE'):
                cx, cy = b.get('centerX', b.get('cx', 0)), b.get('centerY', b.get('cy', 0))
                r = abs(b.get('radius', b.get('radiusX', 1)))
                gfx.append('(circle (center %s %s) (radius %s) (stroke (width 0.1524) (type default)) (fill (type none)))'
                           % (f(cx * U), f(-cy * U), f(r * U)))
            elif t == 'ARC':
                # three-point arc if provided
                if all(k in b for k in ('startX', 'startY', 'referX', 'referY', 'endX', 'endY')):
                    gfx.append('(arc (start %s %s) (mid %s %s) (end %s %s) (stroke (width 0.1524) (type default)) (fill (type none)))'
                               % (f(b['startX'] * U), f(-b['startY'] * U), f(b['referX'] * U), f(-b['referY'] * U), f(b['endX'] * U), f(-b['endY'] * U)))
            elif t == 'TEXT':
                if b.get('value') is None and b.get('text') is None:
                    continue
                gfx.append('(text %s (at %s %s 0) (effects (font (size 1 1))))'
                           % (q(b.get('value', b.get('text'))), f(b['x'] * U), f(-b['y'] * U)))
        self.cache[sym_uuid] = (name, gfx, pins)
        return self.cache[sym_uuid]

    def sexpr(self, libname, sym_uuid, ref_prefix='U', power=False, value=None, name_override=None):
        name, gfx, pins = self.get(sym_uuid)
        if name_override:
            name = name_override
        hide_numbers = power or all(p['num'] == p['name'] for p in pins)
        out = ['(symbol %s' % q(libname + ':' + name if libname else name)]
        if power:
            out.append('(power)')
        if hide_numbers:
            out.append('(pin_numbers (hide yes))')
        out.append('(pin_names (offset 0.508)%s)' % (' (hide yes)' if power else ''))
        out.append('(exclude_from_sim no) (in_bom %s) (on_board %s)' % ('no' if power else 'yes', 'no' if power else 'yes'))
        out.append('(property "Reference" %s (at 0 2.54 0) (effects (font (size 1.27 1.27))%s))' % (q('#PWR' if power else ref_prefix), ' (hide yes)' if power else ''))
        out.append('(property "Value" %s (at 0 -2.54 0) (effects (font (size 1.27 1.27))))' % q(value or name))
        out.append('(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        out.append('(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        out.append('(symbol %s %s)' % (q(name + '_0_1'), ' '.join(gfx)))
        pl = []
        for p in pins:
            ptype = 'power_in' if power else PIN_TYPES.get(p['ptype'].upper(), 'passive')
            pl.append('(pin %s line (at %s %s %s) (length %s)%s (name %s (effects (font (size 1.016 1.016)))) (number %s (effects (font (size 1.016 1.016)))))'
                      % (ptype, f(p['x'] * U), f(-p['y'] * U), f(p['rot'] % 360), f(p['len'] * U),
                         '' if p['display'] else ' (hide yes)', q(p['name']), q(p['num'])))
        out.append('(symbol %s %s)' % (q(name + '_1_1'), ' '.join(pl)))
        out.append(')')
        return '\n'.join(out)


class SchConverter:
    def __init__(self, docs):
        self.docs = docs
        self.lib = SymbolLib(docs)
        self.devs = {d['uuid']: d for d in docs if d['type'] == 'DEVICE'}
        self.fps = {d['uuid']: d for d in docs if d['type'] == 'FOOTPRINT'}
        self.used_syms = {}

    def convert_page(self, page, board_name, libname='zx66'):
        els = page['els']
        attrs = collections.defaultdict(dict)
        attr_el = collections.defaultdict(dict)
        for h, b in els:
            if h['type'] == 'ATTR' and b.get('parentId'):
                attrs[b['parentId']][b['key']] = b.get('value')
                attr_el[b['parentId']][b['key']] = b
        width, height = 1170, 825
        for h, b in els:
            if h['type'] == 'COMPONENT':
                su = attrs[h['id']].get('Symbol')
                if su in self.lib.syms and self.lib.syms[su]['title'].startswith('Drawing-Symbol'):
                    try:
                        width = int(float(attrs[h['id']].get('Width') or width)); height = int(float(attrs[h['id']].get('Height') or height))
                    except Exception:
                        pass
        self.H = height
        # keep content inside KiCad's drawing border (~10 mm): shift down if the top-most item is too high
        miny = min([b['y'] for h, b in els if h['type'] == 'COMPONENT' and not (attrs[h['id']].get('Symbol') in self.lib.syms and self.lib.syms[attrs[h['id']].get('Symbol')]['title'].startswith('Drawing'))] +
                   [min(b['startY'], b['endY']) for h, b in els if h['type'] == 'LINE' and 'startY' in b] or [0])
        top_mm = (miny + height) * U - 6.0   # symbols extend ~6 mm above their origin
        if top_mm < 12.0:
            self.H = height + 5 * math.ceil((12.0 - top_mm) / U / 5)   # whole 50 mil grid steps
        items = []          # schematic body sexprs
        lib_syms = {}       # name -> sexpr
        instances = []      # (uuid, ref) for sheet instances
        pin_points = []     # absolute pin points (mm, KiCad coords) with info
        self.symbols_out = []
        self.extra_wires = []
        self.global_names = set()
        self.power_nets = {}
        self.label_points = set()
        for h, b in els:
            if h['type'] != 'COMPONENT':
                continue
            cid = h['id']
            a = attrs[cid]
            sym_uuid = a.get('Symbol')
            dev = self.devs.get(a.get('Device'))
            if not sym_uuid and dev:
                sym_uuid = dev['meta'].get('attributes', {}).get('Symbol')
            if not sym_uuid or sym_uuid not in self.lib.syms:
                continue
            sdoc = self.lib.syms[sym_uuid]
            title = sdoc['title']
            if title.startswith('Drawing-Symbol'):
                try:
                    width = int(float(a.get('Width') or width)); height = int(float(a.get('Height') or height))
                except Exception:
                    pass
                self.frame = (b['x'], b['y'])
                continue
            gname = a.get('Global Net Name') or None
            X, Y, R = b['x'], b['y'], (b.get('rotation') or 0) % 360
            mirror = bool(b.get('isMirror'))
            name, gfx, pins = self.lib.get(sym_uuid)
            if title.startswith('Netport'):
                gname = gname or a.get('Name') or 'NET'
            elif title.startswith('Ground'):
                gname = gname or a.get('Name') or 'GND'
            elif title == 'Short-Symbol':
                # net tie: join the two pins with a wire (merges the nets, as EasyEDA does)
                pts = [self.xform(p['x'], p['y'], X, Y, R, mirror) for p in pins]
                if len(pts) == 2:
                    p0 = (round(pts[0][0] * U, 4), round((pts[0][1] + self.H) * U, 4))
                    p1 = (round(pts[1][0] * U, 4), round((pts[1][1] + self.H) * U, 4))
                    self.extra_wires.append((p0, p1, 'tie-' + cid))
                continue
            elif gname is None and not a.get('Designator') and len(pins) == 1 and a.get('Name'):
                gname = a.get('Name')
            if gname is not None and title in ('Netport-IN', 'Netport-OUT', 'Netport-BI'):
                # global label at the pin position
                p = pins[0]
                px, py = self.xform(p['x'], p['y'], X, Y, R, mirror)
                # label points away from the wire (opposite to the pin direction)
                pdir = (p['rot'] + R) % 360
                if mirror:
                    pdir = (180 - pdir) % 360
                lang = (pdir + 180) % 360
                shape = {'Netport-IN': 'input', 'Netport-OUT': 'output'}.get(title, 'bidirectional')
                self.global_names.add(gname)
                self.label_points.add((round(px * U, 4), round((py + self.H) * U, 4)))
                items.append('(global_label %s (shape %s) (at %s %s %s) (fields_autoplaced yes) (effects (font (size 1.27 1.27)) (justify %s)) (uuid %s))'
                             % (q(gname), shape, f(px * U), f((py + self.H) * U), f(self.kangle(lang)),
                                'right' if self.kangle(lang) in (180,) else ('left' if self.kangle(lang) == 0 else 'left'), uid(board_name, 'gl', cid)))
                continue
            is_power = gname is not None
            if is_power:
                pname = 'PWR_' + safe_name(gname) + '_' + name
                lib_id = libname + ':' + pname
                lib_syms[lib_id] = self.lib.sexpr(libname, sym_uuid, power=True, value=gname, name_override=pname)
                self.used_syms[pname] = self.lib.sexpr(None, sym_uuid, power=True, value=gname, name_override=pname)
                ref = '#PWR%03d' % (len([i for i in instances if i[1].startswith('#PWR')]) + 1)
                if gname not in self.power_nets:
                    pp = pins[0]
                    self.power_nets[gname] = self.xform(pp['x'], pp['y'], X, Y, R, mirror)
                value = gname
                fp = ''
            else:
                lib_id = libname + ':' + name
                if lib_id not in lib_syms:
                    lib_syms[lib_id] = self.lib.sexpr(libname, sym_uuid)
                    self.used_syms[name] = self.lib.sexpr(None, sym_uuid)
                ref = a.get('Designator') or '?'
                da = dev['meta'].get('attributes', {}) if dev else {}
                value = a.get('Value') or ''
                if not value:
                    nm = a.get('Name') or ''
                    value = nm if (nm and not nm.startswith('=')) else (da.get('Manufacturer Part') or da.get('Value') or title)
                fpd = self.fps.get(da.get('Footprint'))
                fp = (libname + ':' + safe_name(fpd['title'])) if fpd else ''
            u = uid(board_name, 'sym', ref if not is_power else cid)
            instances.append((u, ref))
            kx, ky = X * U, (Y + self.H) * U
            ka = self.kangle(R)
            props = []
            de = attr_el[cid].get('Designator')
            if de is not None and de.get('x') is not None and not is_power:
                rx, ry = de['x'] * U, (de['y'] + self.H) * U
            else:
                rx, ry = kx, ky - 2.54
            props.append('(property "Reference" %s (at %s %s 0) (effects (font (size 1.27 1.27))%s))'
                         % (q(ref), f(rx), f(ry), ' (hide yes)' if is_power else ''))
            ne = attr_el[cid].get('Name') or attr_el[cid].get('Value')
            vis = ne is not None and ne.get('valueVisible') and ne.get('x') is not None
            vx, vy = ((ne['x'] * U, (ne['y'] + self.H) * U) if vis else (kx, ky + 2.54))
            props.append('(property "Value" %s (at %s %s 0) (effects (font (size 1.27 1.27))%s))'
                         % (q(value), f(vx), f(vy), '' if (vis or is_power) else ' (hide yes)'))
            props.append('(property "Footprint" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes)))' % (q(fp), f(kx), f(ky)))
            props.append('(property "Datasheet" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes)))'
                         % (q((dev['meta'].get('attributes', {}).get('Datasheet') if dev else '') or ''), f(kx), f(ky)))
            if dev and not is_power:
                da = dev['meta'].get('attributes', {})
                for k, kk in (('Supplier Part', 'LCSC'), ('Manufacturer Part', 'MPN'), ('Manufacturer', 'Manufacturer')):
                    if da.get(k):
                        props.append('(property %s %s (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes)))' % (q(kk), q(da[k]), f(kx), f(ky)))
            mir = ' (mirror y)' if mirror else ''
            pinuu = ' '.join('(pin %s (uuid %s))' % (q(p['num']), uid(board_name, 'pin', ref, p['num'], i)) for i, p in enumerate(pins))
            items.append('(symbol (lib_id %s) (at %s %s %s)%s (unit 1) (exclude_from_sim no) (in_bom %s) (on_board %s) (dnp no) (uuid %s) %s %s (instances (project %s (path %s (reference %s) (unit 1)))))'
                         % (q(lib_id), f(kx), f(ky), f(ka), mir, 'no' if is_power else 'yes', 'no' if is_power else 'yes', u,
                            ' '.join(props), pinuu, q(board_name), q('/' + uid(board_name, 'root')), q(ref)))
            for p in pins:
                px, py = self.xform(p['x'], p['y'], X, Y, R, mirror)
                pin_points.append((round(px * U, 4), round((py + self.H) * U, 4), ref, p['num']))
            self.symbols_out.append((u, ref, value, fp))
        # wires
        wires = []
        wire_net = {}
        lines_by_group = collections.defaultdict(list)
        for h, b in els:
            if h['type'] == 'LINE' and b.get('lineGroup'):
                lines_by_group[b['lineGroup']].append(b)
        for h, b in els:
            if h['type'] == 'WIRE':
                for ln in lines_by_group.get(h['id'], []):
                    p0 = (round(ln['startX'] * U, 4), round((ln['startY'] + self.H) * U, 4))
                    p1 = (round(ln['endX'] * U, 4), round((ln['endY'] + self.H) * U, 4))
                    if p0 == p1:
                        continue
                    wires.append((p0, p1, h['id']))
                net = attrs[h['id']].get('NET')
                if net:
                    wire_net[h['id']] = (net, attr_el[h['id']].get('NET'))
        wires += self.extra_wires
        for p0, p1, wid in wires:
            items.append('(wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid %s))'
                         % (f(p0[0]), f(p0[1]), f(p1[0]), f(p1[1]), uid(board_name, 'w', p0, p1, wid)))
        # labels for named wires (EasyEDA connects wires with the same NET name)
        endcount = collections.Counter()
        for p0, p1, w in wires:
            endcount[p0] += 1; endcount[p1] += 1
        pinset = set((px, py) for px, py, r, n in pin_points)
        placed = set()
        for wid, (net, ael) in wire_net.items():
            segs = [(p0, p1) for p0, p1, w in wires if w == wid]
            if not segs or net.startswith('$'):
                continue
            cands = [c for s0, s1 in segs for c in (s0, s1)]
            free = [c for c in cands if endcount[c] == 1 and c not in pinset]
            pool = free or cands
            p = pool[0]
            if ael is not None and ael.get('x') is not None:
                ax, ay = ael['x'] * U, (ael['y'] + self.H) * U
                p = min(pool, key=lambda c: (c[0] - ax) ** 2 + (c[1] - ay) ** 2)
            key = (net, p)
            if key in placed:
                continue
            placed.add(key)
            if net in self.global_names:
                items.append('(global_label %s (shape passive) (at %s %s 0) (fields_autoplaced yes) (effects (font (size 1.016 1.016)) (justify left)) (uuid %s))'
                             % (q(net), f(p[0]), f(p[1]), uid(board_name, 'lbl', net, p)))
            else:
                items.append('(label %s (at %s %s 0) (fields_autoplaced yes) (effects (font (size 1.016 1.016)) (justify left bottom)) (uuid %s))'
                             % (q(net), f(p[0]), f(p[1]), uid(board_name, 'lbl', net, p)))
            self.label_points.add(p)
        # junctions: points where >=3 connection ends meet or an end touches a segment interior
        ends = collections.Counter()
        for p0, p1, w in wires:
            ends[p0] += 1; ends[p1] += 1
        for px, py, ref, num in pin_points:
            ends[(px, py)] += 1
        junctions = set(p for p, n in ends.items() if n >= 3 and any(p in (a, b) for a, b, w in wires))
        def on_seg(p, a, b):
            if p == a or p == b:
                return False
            (x, y), (x1, y1), (x2, y2) = p, a, b
            cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
            if abs(cross) > 1e-6:
                return False
            return min(x1, x2) - 1e-6 <= x <= max(x1, x2) + 1e-6 and min(y1, y2) - 1e-6 <= y <= max(y1, y2) + 1e-6
        allpts = set(ends.keys())
        for p in allpts:
            for a, b, w in wires:
                if on_seg(p, a, b):
                    junctions.add(p)
                    break
        for p in sorted(junctions):
            items.append('(junction (at %s %s) (diameter 0) (color 0 0 0 0) (uuid %s))' % (f(p[0]), f(p[1]), uid(board_name, 'j', p)))
        # no-connect flags on pins that touch nothing (they are unconnected on the PCB as well)
        touch = set()
        for a, b2, w in wires:
            touch.add(a); touch.add(b2)
        for px, py, ref, num in pin_points:
            pt = (px, py)
            if ref.startswith('#'):
                continue
            hit = pt in touch or pt in self.label_points or any(on_seg(pt, a, b2) for a, b2, w in wires)
            others = sum(1 for qx, qy, r2, n2 in pin_points if (qx, qy) == pt) > 1
            if not hit and not others:
                items.append('(no_connect (at %s %s) (uuid %s))' % (f(px), f(py), uid(board_name, 'nc', ref, num)))
        # PWR_FLAG on every power net (power comes in through the FPC / connectors, passive pins)
        for k, (net, (wx, wy)) in enumerate(sorted(self.power_nets.items())):
            fx, fy = wx * U, (wy + self.H) * U
            fu = uid(board_name, 'flg', net)
            lib_syms['zx66:PWR_FLAG'] = PWR_FLAG_LIB
            self.used_syms['PWR_FLAG'] = PWR_FLAG_LIB.replace('"zx66:PWR_FLAG"', '"PWR_FLAG"', 1)
            items.append('(symbol (lib_id "zx66:PWR_FLAG") (at %s %s 0) (unit 1) (exclude_from_sim no) (in_bom no) (on_board no) (dnp no) (uuid %s) '
                         '(property "Reference" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes))) '
                         '(property "Value" "PWR_FLAG" (at %s %s 0) (effects (font (size 1.0 1.0)) (hide yes))) '
                         '(property "Footprint" "" (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes))) '
                         '(property "Datasheet" "" (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes))) '
                         '(pin "1" (uuid %s)) (instances (project %s (path %s (reference %s) (unit 1)))))'
                         % (f(fx), f(fy), fu, q('#FLG%02d' % (k + 1)), f(fx), f(fy - 2), f(fx), f(fy - 3), f(fx), f(fy), f(fx), f(fy),
                            uid(board_name, 'flgpin', net), q(board_name), q('/' + uid(board_name, 'root')), q('#FLG%02d' % (k + 1))))
        self.pin_points = pin_points
        self.wires = wires
        paper = 'A3' if width > 1300 else 'A4'
        return lib_syms, items, paper, instances

    @staticmethod
    def kangle(a):
        return int(round(a)) % 360

    @staticmethod
    def xform(x, y, X, Y, R, mirror):
        """Symbol-local (y-up units) -> page (y-up units). Mirror (about local Y axis) then rotate CCW."""
        if mirror:
            x = -x
        a = math.radians(R)
        c, s_ = round(math.cos(a), 12), round(math.sin(a), 12)
        # visual CCW rotation in y-down coordinates
        return X + x * c + y * s_, Y - x * s_ + y * c

    def write_sch(self, path, board_name, lib_syms, items, paper, title):
        root = uid(board_name, 'root')
        out = ['(kicad_sch (version 20250114) (generator "zx66-epru2kicad") (generator_version "10.0")',
               '(uuid %s)' % root,
               '(paper %s)' % q(paper),
               '(title_block (title %s) (company "zx66 (ported from EasyEDA Pro by zx66-epru2kicad)") (comment 1 "Original design: github.com/zongxin1993/zx66-keybord (MIT)"))' % q(title),
               '(lib_symbols']
        out += list(lib_syms.values())
        out.append(')')
        out += items
        out.append('(sheet_instances (path "/" (page "1")))')
        out.append(')')
        with open(path, 'w') as fh:
            fh.write('\n'.join(out) + '\n')
        return root


def write_symbol_lib(path, used):
    out = ['(kicad_symbol_lib (version 20241209) (generator "zx66-epru2kicad") (generator_version "10.0")']
    out += [used[k] for k in sorted(used)]
    out.append(')')
    with open(path, 'w') as fh:
        fh.write('\n'.join(out) + '\n')


if __name__ == '__main__':
    src, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    docs = epru.load(src)
    boards = {d['uuid']: d['title'] for d in docs if d['type'] == 'BOARD'}
    schs = {d['uuid']: d for d in docs if d['type'] == 'SCH'}
    conv = SchConverter(docs)
    manifest = {}
    for page in [d for d in docs if d['type'] == 'SCH_PAGE']:
        sch = schs[page['meta']['schematic']]
        bname = boards.get(sch['meta'].get('board'), sch['title'])
        lib_syms, items, paper, inst = conv.convert_page(page, bname)
        fn = os.path.join(outdir, bname + '.kicad_sch')
        root = conv.write_sch(fn, bname, lib_syms, items, paper, 'ZX66 ' + bname)
        manifest[bname] = {'root': root, 'symbols': conv.symbols_out}
        print(bname, 'symbols', len(conv.symbols_out), 'wires', len(conv.wires), '->', fn)
    write_symbol_lib(os.path.join(outdir, 'zx66.kicad_sym'), conv.used_syms)
    json.dump(manifest, open(os.path.join(outdir, 'sch_manifest.json'), 'w'), indent=1)
