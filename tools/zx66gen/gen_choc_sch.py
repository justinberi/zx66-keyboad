"""Generate the KiCad schematic for a zx66 Choc v2 key board from its generated PCB (guarantees parity).

KiCad python:  python3.11 gen_choc_sch.py SIDE BOARD.kicad_pcb MANIFEST.json OUT.kicad_sch SYMLIB.kicad_sym [integrated]

integrated: OUT is the "keys" sub-sheet of an integrated half (root + core bar sheet: tools/corebar/rootsheet.py,
corebar_sch.py); the bar's interface nets (ROW*, COL*, RGB_OUT) become global labels, no FPC / wire pads.
"""
import sys, os, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from gen_choc import uid

P = 1.27  # 50 mil grid


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def f(v):
    s = ('%.4f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


FONT = '(effects (font (size 1.27 1.27)))'
FONTH = '(effects (font (size 1.27 1.27)) (hide yes))'


def pin(num, name, x, y, ang, length=2.54, ptype='passive', hide_name=False):
    return ('(pin %s line (at %s %s %s) (length %s) (name %s (effects (font (size 1.016 1.016))%s)) (number %s (effects (font (size 1.016 1.016)))))'
            % (ptype, f(x), f(y), ang, f(length), q(name), ' (hide yes)' if hide_name else '', q(num)))


def libsym(name, body, pins, ref='U', power=False, hide_pin_numbers=False, hide_pin_names=False, extra_props=''):
    out = ['(symbol %s' % q('zx66:' + name)]
    if power:
        out.append('(power)')
    if hide_pin_numbers or power:
        out.append('(pin_numbers (hide yes))')
    out.append('(pin_names (offset 0.508)%s)' % (' (hide yes)' if (hide_pin_names or power) else ''))
    out.append('(exclude_from_sim no) (in_bom %s) (on_board %s)' % (('no', 'no') if power else ('yes', 'yes')))
    out.append('(property "Reference" %s (at 0 3.81 0) %s)' % (q(ref), FONTH if power else FONT))
    out.append('(property "Value" %s (at 0 -3.81 0) %s)' % (q(name), FONT))
    out.append('(property "Footprint" "" (at 0 0 0) %s)' % FONTH)
    out.append('(property "Datasheet" "" (at 0 0 0) %s)' % FONTH)
    out.append(extra_props)
    out.append('(symbol %s %s)' % (q(name + '_0_1'), ' '.join(body)))
    out.append('(symbol %s %s)' % (q(name + '_1_1'), ' '.join(pins)))
    out.append(')')
    return '\n'.join(out)


def rect(x1, y1, x2, y2, fill='background'):
    return '(rectangle (start %s %s) (end %s %s) (stroke (width 0.254) (type default)) (fill (type %s)))' % (f(x1), f(y1), f(x2), f(y2), fill)


def poly(pts, fill='none', w=0.254):
    return '(polyline (pts %s) (stroke (width %s) (type default)) (fill (type %s)))' % (' '.join('(xy %s %s)' % (f(x), f(y)) for x, y in pts), f(w), fill)


LIB = {
    'SW_Choc_V2': libsym('SW_Choc_V2', [
        poly([(-2.54, 0), (-1.27, 0)]), poly([(1.27, 0), (2.54, 0)]),
        '(circle (center -1.016 0) (radius 0.254) (stroke (width 0.254) (type default)) (fill (type none)))',
        '(circle (center 1.016 0) (radius 0.254) (stroke (width 0.254) (type default)) (fill (type none)))',
        poly([(-1.27, 0.762), (1.27, 1.524)]), poly([(0, 1.143), (0, 2.286)])],
        [pin('1', '1', -5.08, 0, 0, hide_name=True), pin('2', '2', 5.08, 0, 180, hide_name=True)], ref='SW', hide_pin_numbers=True, hide_pin_names=True),
    'D': libsym('D', [poly([(-1.27, 1.27), (-1.27, -1.27), (1.27, 0), (-1.27, 1.27)], fill='outline'), poly([(1.27, 1.27), (1.27, -1.27)]), poly([(-1.27, 0), (1.27, 0)])],
                [pin('1', 'K', 3.81, 0, 180, hide_name=True), pin('2', 'A', -3.81, 0, 0, hide_name=True)], ref='D', hide_pin_numbers=True, hide_pin_names=True),
    'SK6812MINI-E': libsym('SK6812MINI-E', [rect(-5.08, -5.08, 5.08, 5.08)],
                           [pin('1', 'VDD', 0, 7.62, 270, ptype='power_in'), pin('3', 'GND', 0, -7.62, 90, ptype='power_in'),
                            pin('4', 'DIN', -7.62, 0, 0, ptype='input'), pin('2', 'DOUT', 7.62, 0, 180, ptype='output')], ref='LED'),
    'Conn_FPC_16P': libsym('Conn_FPC_16P', [rect(-2.54, 21.59, 2.54, -24.13)],
                           [pin(str(i), str(i), -5.08, 19.05 - (i - 1) * 2.54, 0) for i in range(1, 17)] +
                           [pin('17', 'MP', -1.27, -26.67, 90, hide_name=True), pin('18', 'MP', 1.27, -26.67, 90, hide_name=True)], ref='J'),
    'MountingHole_Pad': libsym('MountingHole_Pad', ['(circle (center 0 1.27) (radius 1.27) (stroke (width 0.254) (type default)) (fill (type none)))'],
                               [pin('1', '1', 0, -2.54, 90, length=2.54, hide_name=True)], ref='H', hide_pin_numbers=True, hide_pin_names=True),
    'C': libsym('C', [poly([(-2.032, 0.762), (2.032, 0.762)], w=0.508), poly([(-2.032, -0.762), (2.032, -0.762)], w=0.508)],
                [pin('1', '1', 0, 3.81, 270, length=3.048, hide_name=True), pin('2', '2', 0, -3.81, 90, length=3.048, hide_name=True)],
                ref='C', hide_pin_numbers=True, hide_pin_names=True),
    'SolderPad': libsym('SolderPad', [rect(-1.27, 1.27, 1.27, -1.27, fill='outline')],
                        [pin('1', '1', -3.81, 0, 0, length=2.54, hide_name=True)], ref='TP', hide_pin_numbers=True, hide_pin_names=True),
    'GND': libsym('GND', [poly([(0, 0), (0, -1.27), (1.27, -1.27), (0, -2.54), (-1.27, -1.27), (0, -1.27)])],
                  [pin('1', 'GND', 0, 0, 270, length=0, ptype='power_in', hide_name=True)], ref='#PWR', power=True),
    'VCC_RGB': libsym('VCC_RGB', [poly([(0, 0), (0, 1.27)]), poly([(-0.762, 1.27), (0.762, 1.27)])],
                      [pin('1', 'VCC_RGB', 0, 0, 90, length=0, ptype='power_in', hide_name=True)], ref='#PWR', power=True),
    'VCC33': libsym('VCC33', [poly([(0, 0), (0, 1.27)]), poly([(-0.762, 1.27), (0.762, 1.27)])],
                    [pin('1', 'VCC33', 0, 0, 90, length=0, ptype='power_in', hide_name=True)], ref='#PWR', power=True),
    'PWR_FLAG': libsym('PWR_FLAG', [poly([(0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27)])],
                       [pin('1', '~', 0, 0, 90, length=0, ptype='power_out', hide_name=True)], ref='#FLG', power=True),
}


class Sheet:
    def __init__(self, side, integrated=False):
        self.side = side
        self.integrated = integrated
        if integrated:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'corebar'))
            import rootsheet
            self.root = uid(side, 'keys-file')
            self.inst = '/%s/%s' % (rootsheet.root_uuid(side), rootsheet.sheet_uuid(side, 'keys'))
            self.globals = set(rootsheet.INTERFACE)
        else:
            self.root = uid(side, 'root')
            self.inst = '/' + self.root
            self.globals = set()
        self.items = []
        self.used = set()
        self.npwr = 0
        self.nflg = 0

    def symbol(self, lib, ref, x, y, ang=0, value=None, fields=None, footprint='', pins=(), uu=None, hide_ref=False, hide_val=False, mirror=None, bom=True):
        self.used.add(lib)
        uu = uu or uid(self.side, 'sym', ref)
        is_pwr = ref.startswith('#')
        props = ['(property "Reference" %s (at %s %s 0) %s)' % (q(ref), f(x), f(y - 3.81), FONTH if (is_pwr or hide_ref) else FONT),
                 '(property "Value" %s (at %s %s 0) %s)' % (q(value or lib), f(x), f(y + (3.81 if not is_pwr else -2.54)), FONTH if hide_val else FONT),
                 '(property "Footprint" %s (at %s %s 0) %s)' % (q(footprint), f(x), f(y), FONTH)]
        ds = (fields or {}).get('Datasheet', '')
        props.append('(property "Datasheet" %s (at %s %s 0) %s)' % (q(ds), f(x), f(y), FONTH))
        for k, v in (fields or {}).items():
            if k in ('Datasheet', 'Reference', 'Value', 'Footprint', 'Description'):
                continue
            props.append('(property %s %s (at %s %s 0) %s)' % (q(k), q(v), f(x), f(y), FONTH))
        pu = ' '.join('(pin %s (uuid %s))' % (q(p), uid(self.side, 'pin', ref, p, uu)) for p in pins)
        self.items.append('(symbol (lib_id %s) (at %s %s %s)%s (unit 1) (exclude_from_sim no) (in_bom %s) (on_board %s) (dnp no) (uuid %s) %s %s '
                          '(instances (project %s (path %s (reference %s) (unit 1)))))'
                          % (q('zx66:' + lib), f(x), f(y), ang, (' (mirror %s)' % mirror) if mirror else '', 'no' if (is_pwr or not bom) else 'yes', 'no' if is_pwr else 'yes', uu,
                             ' '.join(props), pu, q(self.side), q(self.inst), q(ref)))

    def power(self, net, x, y, ang=0):
        self.npwr += 1
        lib = {'GND': 'GND', 'VCC_RGB': 'VCC_RGB', 'VCC33': 'VCC33'}[net]
        self.symbol(lib, '#PWR%03d' % self.npwr, x, y, ang, value=net, pins=('1',), uu=uid(self.side, 'pwr', self.npwr))

    def flag(self, x, y):
        self.nflg += 1
        self.symbol('PWR_FLAG', '#FLG%02d' % self.nflg, x, y, 0, value='PWR_FLAG', pins=('1',), uu=uid(self.side, 'flg', self.nflg), hide_val=True)

    def wire(self, x1, y1, x2, y2):
        self.items.append('(wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid %s))'
                          % (f(x1), f(y1), f(x2), f(y2), uid(self.side, 'w', x1, y1, x2, y2)))

    def label(self, net, x, y, ang=0):
        if net in self.globals:
            self.items.append('(global_label %s (shape passive) (at %s %s %d) (effects (font (size 1.27 1.27)) (justify %s)) (uuid %s))'
                              % (q(net), f(x), f(y), ang, 'left' if ang == 0 else 'right', uid(self.side, 'l', net, x, y)))
            return
        just = 'left bottom' if ang == 0 else 'right bottom'
        self.items.append('(label %s (at %s %s %d) (effects (font (size 1.27 1.27)) (justify %s)) (uuid %s))'
                          % (q(net), f(x), f(y), ang, just, uid(self.side, 'l', net, x, y)))

    def noconn(self, x, y):
        self.items.append('(no_connect (at %s %s) (uuid %s))' % (f(x), f(y), uid(self.side, 'nc', x, y)))

    def text(self, s, x, y, size=2.0):
        self.items.append('(text %s (exclude_from_sim no) (at %s %s 0) (effects (font (size %s %s)) (justify left bottom)) (uuid %s))'
                          % (q(s), f(x), f(y), f(size), f(size), uid(self.side, 't', s, x, y)))

    def write(self, path, title):
        libs = '\n'.join(LIB[k] for k in sorted(self.used))
        out = ['(kicad_sch (version 20250114) (generator "zx66-gen") (generator_version "10.0")',
               '(uuid %s)' % self.root, '(paper "A3")',
               '(title_block (title %s) (rev "A") (company "zx66 Choc v2 (fork of github.com/zongxin1993/zx66-keybord, MIT)") '
               '(comment 1 "Kailh Choc v2 hot-swap, SK6812MINI-E reverse-mount, COL2ROW diodes") '
               '(comment 2 "Generated by tools/zx66gen/gen_choc_sch.py from the PCB; edit the generator, not this file"))' % q(title),
               '(lib_symbols', libs, ')']
        out += self.items
        if not self.integrated:
            out.append('(sheet_instances (path "/" (page "1")))')
        out.append(')')
        open(path, 'w').write('\n'.join(out) + '\n')


def main(side, pcb, manifest, out, symlib, integrated=False):
    b = pcbnew.LoadBoard(pcb)
    man = json.load(open(manifest))[side]
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}

    def fields(fp):
        return {fl.GetName(): fl.GetText() for fl in fp.GetFields() if fl.GetName() not in ('Reference', 'Value', 'Footprint')}

    def fpid(fp):
        return 'zx66:' + str(fp.GetFPID().GetLibItemName())

    def padnet(fp, num):
        for p in fp.Pads():
            if p.GetNumber() == num:
                return p.GetNetname()
        return ''

    S = Sheet(side, integrated)
    keys = man['keys']
    rows = collections.defaultdict(list)
    for k in keys:
        rows[k['row']].append(k)
    X0, Y0, DX, DY = 22.86, 30.48, 45.72, 40.64
    S.text('Key matrix (COL2ROW: switch pin 1 -> column, diode cathode -> row)  /  per-key SK6812MINI-E chain', X0 - 5.08, Y0 - 12.7, 2.0)
    for r in sorted(rows):
        for i, k in enumerate(sorted(rows[r], key=lambda k: k['u'])):
            n = k['n']
            x = X0 + i * DX
            y = Y0 + r * DY
            sw, d, led = fps['SW%d' % n], fps['D%d' % n], fps['LED%d' % n]
            # switch
            S.symbol('SW_Choc_V2', 'SW%d' % n, x, y, value=sw.GetValue(), fields=fields(sw), footprint=fpid(sw), pins=('1', '2'))
            S.wire(x - 5.08, y, x - 7.62, y)
            S.label(padnet(sw, '1'), x - 7.62, y, 180)
            # diode, anode to switch pin 2
            S.wire(x + 5.08, y, x + 7.62, y)
            S.symbol('D', 'D%d' % n, x + 11.43, y, value=d.GetValue(), fields=fields(d), footprint=fpid(d), pins=('1', '2'), hide_val=True)
            S.wire(x + 15.24, y, x + 17.78, y)
            S.label(padnet(d, '1'), x + 17.78, y, 0)
            # LED below
            lx, ly = x + 7.62, y + 17.78
            S.symbol('SK6812MINI-E', 'LED%d' % n, lx, ly, value=led.GetValue(), fields=fields(led), footprint=fpid(led), pins=('1', '2', '3', '4'), hide_val=True)
            S.power('VCC_RGB', lx, ly - 7.62)
            S.power('GND', lx, ly + 7.62)
            din, dout = padnet(led, '4'), padnet(led, '2')
            S.wire(lx - 7.62, ly, lx - 10.16, ly)
            S.label(din, lx - 10.16, ly, 180)
            if dout and not dout.startswith('unconnected'):
                S.wire(lx + 7.62, ly, lx + 10.16, ly)
                S.label(dout, lx + 10.16, ly, 0)
            else:
                S.noconn(lx + 7.62, ly)
            S.text(k['label'], x - 2.54, y - 5.08, 1.5)
    if not integrated:
        # FPC connector
        j = fps['J1']
        jx, jy = 375.92, 76.2
        S.symbol('Conn_FPC_16P', 'J1', jx, jy, value=j.GetValue(), fields=fields(j), footprint=fpid(j), pins=tuple(str(i) for i in range(1, 19)))
        S.text('FPC to core board (pin order mirrored on the core: core pin 1 = GND)', jx - 33.02, jy - 27.94, 1.5)
        for i in range(1, 17):
            py = jy - (19.05 - (i - 1) * 2.54)
            net = padnet(j, str(i))
            if not net or net.startswith('unconnected'):
                S.noconn(jx - 5.08, py)
                continue
            S.wire(jx - 5.08, py, jx - 10.16, py)
            if net in ('GND', 'VCC_RGB', 'VCC33'):
                S.label(net, jx - 10.16, py, 180)
            else:
                S.label(net, jx - 10.16, py, 180)
        for i, dx in ((17, -1.27), (18, 1.27)):
            S.wire(jx + dx, jy + 26.67, jx + dx, jy + 29.21)
        S.wire(jx - 1.27, jy + 29.21, jx + 1.27, jy + 29.21)
        S.power('GND', jx - 1.27, jy + 29.21)
        # power nets: tie the labels of the FPC power pins to the power symbols
        px, py = 340.36, 134.62
        for k, net in enumerate(('GND', 'VCC_RGB', 'VCC33')):
            x = px + k * 12.7
            S.label(net, x, py, 0)
            S.wire(x, py, x, py + 5.08)
            if net == 'GND':
                S.power('GND', x, py + 5.08)
            else:
                S.wire(x, py + 5.08, x, py + 7.62)
                S.power(net, x, py + 7.62, 180)
            S.flag(x, py)
        S.text('Power from the core board: VCC_RGB = USB VBUS (LEDs only on USB), VCC33 = nRF 3.3 V', px - 5.08, py - 7.62, 1.5)
        # solder pads + mounting holes
        tx, ty = 340.36, 175.26
        S.text('Wire pads (RGB data from core P0.20 / LED2 DOUT) and M2 mounting holes', tx - 5.08, ty - 7.62, 1.5)
        k = 0
        for ref in sorted(fps):
            fp = fps[ref]
            if ref.startswith('TP') and ref[2:].isdigit():
                x, y = tx + (k % 2) * 25.4, ty + (k // 2) * 10.16
                S.symbol('SolderPad', ref, x, y, value=fp.GetValue(), fields=fields(fp), footprint=fpid(fp), pins=('1',), bom=False)
                S.wire(x - 3.81, y, x - 6.35, y)
                S.label(padnet(fp, '1'), x - 6.35, y, 180)
                k += 1
    cx0, cy0 = 340.36, 236.22
    S.text('VCC_RGB decoupling (10 uF at the power entry, 1 uF per row)', cx0 - 5.08, cy0 - 10.16, 1.5)
    k = 0
    for ref in sorted([r for r in fps if r.startswith('C') and r[1:].isdigit() and int(r[1:]) < 100], key=lambda r: int(r[1:])):
        fp = fps[ref]
        x = cx0 + k * 10.16
        S.symbol('C', ref, x, cy0, value=fp.GetValue(), fields=fields(fp), footprint=fpid(fp), pins=('1', '2'))
        S.power('VCC_RGB', x, cy0 - 3.81)
        S.power('GND', x, cy0 + 3.81)
        k += 1
    hx, hy = 340.36, 210.82
    k = 0
    for ref in sorted(fps):
        fp = fps[ref]
        if ref.startswith('H') and ref[1:].isdigit() and int(ref[1:]) < 100:
            x = hx + k * 10.16
            S.symbol('MountingHole_Pad', ref, x, hy, value=fp.GetValue(), fields=fields(fp), footprint=fpid(fp), pins=('1',), bom=False)
            S.power('GND', x, hy + 2.54)
            k += 1
    if integrated:      # VCC_RGB is driven by the core bar's U103 (a switch output, not a power-output pin)
        px, py = 340.36, 134.62
        S.wire(px, py, px, py + 7.62)
        S.power('VCC_RGB', px, py + 7.62, 180)
        S.flag(px, py)
        S.text('LED supply from the core bar (U103, switched VBUS)', px - 5.08, py - 7.62, 1.5)
        S.text('Interface to the core bar sheet (global labels): ROW0-4, COL0-7, RGB_OUT (LED data), VCC_RGB (switched LED supply)',
               X0 - 5.08, Y0 - 20.32, 1.5)
    S.write(out, 'ZX66 %s - Choc v2%s' % (side.capitalize(), ' - keys' if integrated else ''))
    # symbol library
    with open(symlib, 'w') as fh:
        body = '\n'.join(LIB[k].replace('(symbol "zx66:%s"' % k, '(symbol "%s"' % k, 1) for k in sorted(LIB))
        fh.write('(kicad_symbol_lib (version 20241209) (generator "zx66-gen") (generator_version "10.0")\n%s\n)\n' % body)


if __name__ == '__main__':
    main(*sys.argv[1:6], integrated=len(sys.argv) > 6 and sys.argv[6] == 'integrated')
