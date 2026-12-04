"""Core bar schematic: turn the core rev B schematic into a reusable sub-sheet.

python3 corebar_sch.py CORE.kicad_sch OUT.kicad_sch INSTANCES.json

INSTANCES.json = [{"project": "left", "path": "/<root uuid>/<sheet uuid>"}, ...]  (one entry per project using the sheet)

Changes vs. core rev B (see Hardware/kicad/README.md, "choc-v2-integrated"):
 * removed: J3 (16-pin FPC), Reserve_00/01 (6-pin FPC), H2 (SWD pin header -> 4 test pads), TP5 (RGB wire pad),
   TP1-TP4 (mounting holes; the key board has its own)
 * LED2 stays the WS2812B-B-V6 (top-emitting 5050): its data input needs 0.55 x VDD (~2.5 V on VCC_RGB), which the
   nRF's 3.3 V output meets (>= 2.9 V); an SK6812MINI-E here would need 0.7 x VDD (~3.2 V) and is not used
 * U6 USBLC6-2P6 (SOT-666) -> USBLC6-2SC6 (SOT-23-6), the same part as U5
 * R7 820K (Extended) -> R7 510K + R21 300K in series (both JLC Basic): divider 2M/(2M+810k) = 0.712 vs 0.709 before
 * interface nets become hierarchical labels: ROW0-4, COL0-7, VCC_RGB, RGB_OUT, VCC33 and the spare GPIOs
   P0.04, P0.08 (were on Reserve_00); all other global labels
   become local labels, so the sheet is self-contained
 * references renumbered +100 (U1 -> U101, C1 -> C101 ...), library nickname zx66 -> zx66core, then the EasyEDA
   holdovers fixed (RENAME): Q101 XC6220 regulator -> U110, U104 reset button -> SW102, CRYSTAL101 -> Y101, the
   diodes D157-D162 (numbered on from the key diodes) -> D101-D106, J104 -> J103 and R121 -> R106 (fill the gaps
   left by removed parts); net labels named after old references follow (LABELS)
"""
import sys, os, re, json, uuid
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'zx66gen'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'epru2kicad'))
import schgeo

NS = uuid.UUID('5b0e3c8e-0d3f-4f43-9b7e-2a4c1d6e7f10')


def uid(*a):
    return str(uuid.uuid5(NS, '|'.join(map(str, a))))


INTERFACE = ['ROW%d' % i for i in range(5)] + ['COL%d' % i for i in range(8)] + ['VCC_RGB', 'RGB_OUT', 'VCC33', 'P0.04', 'P0.08']
REMOVE = {'J3', 'Reserve_00', 'Reserve_01', 'H2', 'TP5', 'TP1', 'TP2', 'TP3', 'TP4'}
FIELDS = {
    'U6': dict(Value='USBLC6-2SC6', Footprint='zx66core:SOT-23-6', LCSC='C7519', MPN='USBLC6-2SC6',
               Manufacturer='STMicroelectronics'),
    'R7': dict(Value='510K', LCSC='C23192', MPN='0603WAF5103T5E', Manufacturer='UNI-ROYAL(Uniroyal Elec)'),
}
# EasyEDA holdovers: reference (after +100) -> proper designator
RENAME = {'Q101': 'U110', 'U104': 'SW102', 'CRYSTAL101': 'Y101',
          'D157': 'D101', 'D158': 'D102', 'D159': 'D103', 'D160': 'D104', 'D161': 'D105', 'D162': 'D106',
          'J104': 'J103', 'R121': 'R106'}
LABELS = {'LED2_DOUT': 'LED102_DOUT', 'U7_EN': 'U107_EN', 'U7_ILIM': 'U107_ILIM', 'U8_EN': 'U108_EN', 'U8_ILIM': 'U108_ILIM'}
SWD = [('1', 'VDD'), ('2', 'SWDIO'), ('3', 'SWCLK'), ('4', 'GND')]   # H2 pin -> test pad value


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def f(v):
    s = ('%.4f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def near(p, r, e=0.01):
    return abs(p[0] - r[0]) < e and abs(p[1] - r[1]) < e


def set_prop(line, name, val):
    pat = re.compile(r'\(property "%s" "((?:[^"\\]|\\.)*)"' % re.escape(name))
    if pat.search(line):
        return pat.sub(lambda m: '(property "%s" %s' % (name, q(val)), line, count=1)
    at = re.search(r'\(at ([-\d.]+) ([-\d.]+)', line)
    return line.replace(' (pin "', ' (property "%s" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes))) (pin "'
                        % (name, q(val), at.group(1), at.group(2)), 1)


def main(src, out, inst_json):
    instances = json.load(open(inst_json))
    txt, tree = schgeo.load(src)
    lines = txt.split('\n')
    lp = schgeo.lib_pins(tree)
    insts = {i['ref']: i for i in schgeo.instances(tree)}
    # ---- top-level items (one per line after lib_symbols)
    head_end = next(i for i, l in enumerate(lines) if l.startswith('(symbol (lib_id'))
    head, body = lines[:head_end], lines[head_end:]
    while body and body[-1].strip() in ('', ')'):
        body.pop()

    def kind(l):
        m = re.match(r'\((\w+)', l)
        return m.group(1) if m else None

    def ref_of(l):
        m = re.search(r'\(property "Reference" "([^"]*)"', l)
        return m.group(1) if m else None

    def at_of(l):
        m = re.search(r'\(at ([-\d.]+) ([-\d.]+)', l)
        return (float(m.group(1)), float(m.group(2)))

    def wire_pts(l):
        return [(float(a), float(b)) for a, b in re.findall(r'\(xy ([-\d.]+) ([-\d.]+)\)', l)]

    # pin positions of removed symbols
    gone_pts = []
    for r in REMOVE:
        i = insts[r]
        gone_pts += [schgeo.pin_pos(i, p) for p in lp[i['lib']].values()]
    h2 = insts['H2']
    h2pins = {n: schgeo.pin_pos(h2, p) for n, p in lp[h2['lib']].items()}
    keep = []
    for l in body:
        k = kind(l)
        if k == 'symbol' and ref_of(l) in REMOVE:
            continue
        if k in ('global_label', 'label', 'no_connect') and any(near(at_of(l), p) for p in gone_pts):
            if not (k == 'global_label' and any(near(at_of(l), p) for p in h2pins.values())):
                continue
        if k == 'wire' and any(near(e, p) for e in wire_pts(l) for p in gone_pts):
            continue
        keep.append(l)
    # iterative clean-up of wires / labels / junctions left dangling
    while True:
        pins = []
        for l in keep:
            if kind(l) == 'symbol':
                r = ref_of(l)
                if r in insts:
                    i = insts[r]
                    pins += [schgeo.pin_pos(i, p) for p in lp[i['lib']].values()]
        wires = [wire_pts(l) for l in keep if kind(l) == 'wire']
        labels = [at_of(l) for l in keep if kind(l) in ('global_label', 'label', 'hierarchical_label')]
        swd_pts = list(h2pins.values())

        def on_wire_interior(p, skip):
            for w in wires:
                if w is skip:
                    continue
                (x1, y1), (x2, y2) = w[0], w[-1]
                if (abs(x1 - x2) < 0.01 and abs(p[0] - x1) < 0.01 and min(y1, y2) - 0.01 <= p[1] <= max(y1, y2) + 0.01) or \
                   (abs(y1 - y2) < 0.01 and abs(p[1] - y1) < 0.01 and min(x1, x2) - 0.01 <= p[0] <= max(x1, x2) + 0.01):
                    return True
            return False

        def anchored(p, skip=None):
            return (any(near(p, q2) for q2 in pins) or any(near(p, q2) for q2 in labels) or any(near(p, q2) for q2 in swd_pts)
                    or on_wire_interior(p, skip))

        drop = set()
        for idx, l in enumerate(keep):
            k = kind(l)
            if k == 'symbol' and (ref_of(l) or '').startswith('#PWR'):
                i = insts[ref_of(l)]
                p = schgeo.pin_pos(i, list(lp[i['lib']].values())[0])
                others = [q2 for q2 in pins if near(q2, p)]
                wends = [e for w in wires for e in (w[0], w[-1]) if near(e, p)]
                if len(others) < 2 and not wends and not on_wire_interior(p, None) and not any(near(p, q2) for q2 in swd_pts):
                    drop.add(idx)
            elif k == 'wire':
                w = wire_pts(l)
                ws = next(x for x in wires if x == w)
                if not (anchored(w[0], ws) and anchored(w[-1], ws)):
                    drop.add(idx)
            elif k in ('global_label', 'label'):
                p = at_of(l)
                if not (any(near(p, q2) for q2 in pins) or on_wire_interior(p, None) or any(near(p, q2) for q2 in swd_pts)):
                    drop.add(idx)
            elif k == 'junction':
                p = at_of(l)
                n = sum(1 for w in wires for e in (w[0], w[-1]) if near(e, p)) + sum(1 for w in wires if on_wire_interior(p, None) and not any(near(e, p) for e in (w[0], w[-1])))
                if n < 2:
                    drop.add(idx)
        if not drop:
            break
        keep = [l for i, l in enumerate(keep) if i not in drop]
    # ---- reference map (+100)
    refmap = {}
    for r in insts:
        if r.startswith('#') or r in REMOVE:
            continue
        m = re.match(r'([A-Za-z_]+)(\d+)$', r)
        refmap[r] = '%s%d' % (m.group(1), int(m.group(2)) + 100)
    refmap['R21'] = 'R121'
    refmap = {k: RENAME.get(v, v) for k, v in refmap.items()}
    # ---- edits
    new = []
    r7line = None
    for l in keep:
        k = kind(l)
        if k == 'symbol':
            r = ref_of(l)
            if r in FIELDS:
                for name, val in FIELDS[r].items():
                    l = set_prop(l, name, val)
            if r == 'R7':
                r7line = l
        elif k == 'global_label':
            name = re.match(r'\(global_label "([^"]*)"', l).group(1)
            p = at_of(l)
            if name == 'VBAT' and near(p, schgeo.pin_pos(insts['R7'], lp[insts['R7']['lib']]['2'])):
                name = 'VBAT_DIV'
            if name in INTERFACE:
                l = re.sub(r'^\(global_label "[^"]*" \(shape \w+\)', '(hierarchical_label %s (shape passive)' % q(name), l)
            else:
                l = re.sub(r'^\(global_label "[^"]*" \(shape \w+\)', '(label %s' % q(name), l)
                l = re.sub(r'\(justify (left|right)\)', r'(justify \1 bottom)', l)
            l = l.replace(' (fields_autoplaced yes)', '')
            l = re.sub(r' \(property "Intersheetrefs".*?\(hide yes\)\)\)', '', l)
        new.append(l)
    # R21 300K in series with R7 (VBAT - R21 - VBAT_DIV - R7 - BATTERY_PIN)
    rx, ry = 114.3, 96.52
    r21 = r7line
    r21 = re.sub(r'\(uuid [0-9a-f-]+\)', lambda m, c=[0]: '(uuid %s)' % uid('R21', c.__setitem__(0, c[0] + 1) or c[0]), r21)
    r21 = r21.replace('(at 124.46 96.52 90)', '(at %s %s 90)' % (f(rx), f(ry)))
    r21 = r21.replace('(property "Reference" "R7" (at 127 96.52 0)', '(property "Reference" "R21" (at %s %s 0)' % (f(rx - 7), f(ry - 1.27)))
    r21 = r21.replace('(property "Value" "510K" (at 127 99.06 0)', '(property "Value" "300K" (at %s %s 0)' % (f(rx - 7), f(ry + 1.27)))
    r21 = re.sub(r'\(at 124\.46 96\.52 0\)', '(at %s %s 0)' % (f(rx), f(ry)), r21)
    for name, val in dict(LCSC='C23024', MPN='0603WAF3003T5E').items():
        r21 = set_prop(r21, name, val)
    r21 = r21.replace('(reference "R7")', '(reference "R21")')
    new.append(r21)
    new.append('(label "VBAT" (at %s %s 0) (effects (font (size 1.016 1.016)) (justify left bottom)) (uuid %s))' % (f(rx), f(ry - 5.08), uid('lbl', 'vbat')))
    new.append('(label "VBAT_DIV" (at %s %s 0) (effects (font (size 1.016 1.016)) (justify left bottom)) (uuid %s))' % (f(rx), f(ry + 5.08), uid('lbl', 'vdiv')))
    # SWD test pads where the H2 header pins were (pin of the TestPad symbol is at -3.81, 0)
    for n, val in SWD:
        px, py = h2pins[n]
        x, y = px + 3.81, py
        tp = 'TP%d' % (100 + int(n))
        new.append('(symbol (lib_id "zx66:TestPad") (at %s %s 0) (unit 1) (exclude_from_sim no) (in_bom no) (on_board yes) (dnp no) (uuid %s) '
                   '(property "Reference" "%s" (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left))) '
                   '(property "Value" "%s" (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left) (hide yes))) '
                   '(property "Footprint" "zx66core:TestPoint_Pad_D1.5mm" (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes))) '
                   '(property "Datasheet" "" (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes))) '
                   '(pin "1" (uuid %s)) (instances (project "core-nrf52" (path "/fdb04d9f-c61e-59f6-a7f5-84962f25a3f1" (reference "%s") (unit 1)))))'
                   % (f(x), f(y), uid('tp', n), tp, f(x + 2), f(y), val, f(x + 2), f(y), f(x), f(y), f(x), f(y), uid('tppin', n), tp))
        refmap[tp] = tp
    # ---- texts that describe removed / changed parts
    TXT = {
        'TP5 RGB_OUT: LED2 (WS2812B-V6 on VCC_RGB) re-drives the data at 5 V level (via R16 330R) - wire to the key board RGB pad.':
            'RGB_OUT: LED2 (WS2812B-V6 on VCC_RGB, input threshold 0.55 x VDD: the nRF 3.3 V output is enough) re-drives the data at VCC_RGB level (via R16 330R) to the key LEDs.',
        'U6 USBLC6-2P6: ESD clamp on the main USB D+/D- (VBUS pin open, as U5).': 'U6 USBLC6-2SC6: ESD clamp on the main USB D+/D- (VBUS pin open, same part as U5).',
        '(key-board LEDs via J3 pin 3, LED2)': '(key-board LEDs via the VCC_RGB sheet pin, LED2)',
    }
    out_lines = []
    for l in new:
        if kind(l) == 'text':
            for a, b in TXT.items():
                l = l.replace(a, b)
            l = re.sub(r'\b(CRYSTAL|LED|SW|R|C|D|U|Q|J)(\d+)\b', lambda m: refmap.get(m.group(0), m.group(0)), l)
        elif kind(l) == 'symbol':
            r = ref_of(l)
            if r in refmap:
                l = l.replace('(property "Reference" "%s"' % r, '(property "Reference" "%s"' % refmap[r])
                r = refmap[r]
            # instances for every project that uses this sheet
            ins = ' '.join('(project %s (path %s (reference %s) (unit 1)))' % (q(e['project']), q(e['path']), q(r)) for e in instances)
            l = re.sub(r'\(instances \(project .*\)\)\)\)$', '(instances %s))' % ins, l)
        for a, b in LABELS.items():
            l = l.replace('(label "%s"' % a, '(label "%s"' % b)
        out_lines.append(l)
    out_lines = [l for l in out_lines if not l.startswith('(sheet_instances')]
    # notes about the bar
    out_lines.append('(text "CORE BAR (choc-v2-integrated): the core rev B circuit as a reusable sheet. Interface = hierarchical pins ROW0-4, COL0-7, VCC_RGB, RGB_OUT, VCC33, spare GPIOs P0.04, P0.08 (+ GND). '
                     'No FPC, no reserve connectors; SWD on test pads TP101-TP104; R106 + R107 battery divider (both JLC Basic)." '
                     '(exclude_from_sim no) (at 20.32 12.7 0) (effects (font (size 1.5 1.5)) (justify left bottom)) (uuid %s))' % uid('note'))
    hdr = '\n'.join(head)
    hdr = re.sub(r'\(uuid fdb04d9f-c61e-59f6-a7f5-84962f25a3f1\)', '(uuid %s)' % uid('sheet'), hdr, count=1)
    hdr = re.sub(r'\(title "ZX66 core-nrf52"\)', '(title "ZX66 core bar")', hdr)
    res = hdr + '\n' + '\n'.join(out_lines) + '\n)\n'
    res = res.replace('"zx66:', '"zx66core:')
    open(out, 'w').write(res)
    json.dump(refmap, open(out + '.refs.json', 'w'), indent=1)
    print('core bar sheet:', out, len(refmap), 'parts')


if __name__ == '__main__':
    main(*sys.argv[1:4])
