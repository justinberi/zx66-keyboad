"""Core board rev B schematic: edit the ported core schematic (one item per line) for the USB-C link port.

python3 core_usbc_sch.py IN.kicad_sch OUT.kicad_sch PCB_FIELDS.json
 * paper A4 -> A3, new "USB-C link port" block on the right
 * CN1 (TRRS) and its labels removed
 * main USB VBUS + nRF VBUS-detect labels renamed VBUS -> USB_VBUS (VBUS is now the diode-OR rail)
"""
import sys, os, json, re, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import schgeo

NS = uuid.UUID('9d6f0f7c-2b8b-4b5e-8a0e-5b3c1c2f7e21')


def uid(*a):
    return str(uuid.uuid5(NS, '|'.join(map(str, a))))


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def f(v):
    s = ('%.4f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


USBLC6 = '''(symbol "zx66:USBLC6-2SC6" (pin_names (offset 0.508)) (exclude_from_sim no) (in_bom yes) (on_board yes)
 (property "Reference" "U" (at 0 7.62 0) (effects (font (size 1.27 1.27))))
 (property "Value" "USBLC6-2SC6" (at 0 -7.62 0) (effects (font (size 1.27 1.27))))
 (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (symbol "USBLC6-2SC6_0_1" (rectangle (start -5.08 5.08) (end 5.08 -5.08) (stroke (width 0.254) (type default)) (fill (type background))))
 (symbol "USBLC6-2SC6_1_1"
  (pin passive line (at -7.62 2.54 0) (length 2.54) (name "I/O1" (effects (font (size 1.016 1.016)))) (number "1" (effects (font (size 1.016 1.016)))))
  (pin passive line (at -7.62 0 0) (length 2.54) (name "GND" (effects (font (size 1.016 1.016)))) (number "2" (effects (font (size 1.016 1.016)))))
  (pin passive line (at -7.62 -2.54 0) (length 2.54) (name "I/O2" (effects (font (size 1.016 1.016)))) (number "3" (effects (font (size 1.016 1.016)))))
  (pin passive line (at 7.62 -2.54 180) (length 2.54) (name "I/O2" (effects (font (size 1.016 1.016)))) (number "4" (effects (font (size 1.016 1.016)))))
  (pin passive line (at 7.62 0 180) (length 2.54) (name "VBUS" (effects (font (size 1.016 1.016)))) (number "5" (effects (font (size 1.016 1.016)))))
  (pin passive line (at 7.62 2.54 180) (length 2.54) (name "I/O1" (effects (font (size 1.016 1.016)))) (number "6" (effects (font (size 1.016 1.016)))))))'''


TPS2051B = '''(symbol "zx66:TPS2051B" (pin_names (offset 0.508)) (exclude_from_sim no) (in_bom yes) (on_board yes)
 (property "Reference" "U" (at 0 7.62 0) (effects (font (size 1.27 1.27))))
 (property "Value" "TPS2051B" (at 0 -7.62 0) (effects (font (size 1.27 1.27))))
 (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (symbol "TPS2051B_0_1" (rectangle (start -5.08 5.08) (end 5.08 -5.08) (stroke (width 0.254) (type default)) (fill (type background))))
 (symbol "TPS2051B_1_1"
  (pin passive line (at -7.62 2.54 0) (length 2.54) (name "IN" (effects (font (size 1.016 1.016)))) (number "5" (effects (font (size 1.016 1.016)))))
  (pin input line (at -7.62 -2.54 0) (length 2.54) (name "EN" (effects (font (size 1.016 1.016)))) (number "4" (effects (font (size 1.016 1.016)))))
  (pin passive line (at 0 -7.62 90) (length 2.54) (name "GND" (effects (font (size 1.016 1.016)))) (number "2" (effects (font (size 1.016 1.016)))))
  (pin passive line (at 7.62 2.54 180) (length 2.54) (name "OUT" (effects (font (size 1.016 1.016)))) (number "1" (effects (font (size 1.016 1.016)))))
  (pin open_collector line (at 7.62 -2.54 180) (length 2.54) (name "~{OC}" (effects (font (size 1.016 1.016)))) (number "3" (effects (font (size 1.016 1.016)))))))'''


TPS25200 = '''(symbol "zx66:TPS25200" (pin_names (offset 0.508)) (exclude_from_sim no) (in_bom yes) (on_board yes)
 (property "Reference" "U" (at 0 7.62 0) (effects (font (size 1.27 1.27))))
 (property "Value" "TPS25200" (at 0 -10.16 0) (effects (font (size 1.27 1.27))))
 (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (symbol "TPS25200_0_1" (rectangle (start -5.08 5.08) (end 5.08 -5.08) (stroke (width 0.254) (type default)) (fill (type background))))
 (symbol "TPS25200_1_1"
  (pin passive line (at -7.62 2.54 0) (length 2.54) (name "IN" (effects (font (size 1.016 1.016)))) (number "6" (effects (font (size 1.016 1.016)))))
  (pin input line (at -7.62 -2.54 0) (length 2.54) (name "EN" (effects (font (size 1.016 1.016)))) (number "4" (effects (font (size 1.016 1.016)))))
  (pin passive line (at 7.62 2.54 180) (length 2.54) (name "OUT" (effects (font (size 1.016 1.016)))) (number "1" (effects (font (size 1.016 1.016)))))
  (pin passive line (at 7.62 0 180) (length 2.54) (name "ILIM" (effects (font (size 1.016 1.016)))) (number "2" (effects (font (size 1.016 1.016)))))
  (pin open_collector line (at 7.62 -2.54 180) (length 2.54) (name "~{FAULT}" (effects (font (size 1.016 1.016)))) (number "3" (effects (font (size 1.016 1.016)))))
  (pin passive line (at -1.27 -7.62 90) (length 2.54) (name "GND" (effects (font (size 1.016 1.016)))) (number "5" (effects (font (size 1.016 1.016)))))
  (pin passive line (at 1.27 -7.62 90) (length 2.54) (name "PAD" (effects (font (size 1.016 1.016)))) (number "7" (effects (font (size 1.016 1.016)))))))'''


CAPSYM = '''(symbol "zx66:C" (pin_numbers (hide yes)) (pin_names (offset 0.254) (hide yes)) (exclude_from_sim no) (in_bom yes) (on_board yes)
 (property "Reference" "C" (at 0 3.81 0) (effects (font (size 1.27 1.27))))
 (property "Value" "C" (at 0 -3.81 0) (effects (font (size 1.27 1.27))))
 (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (symbol "C_0_1" (polyline (pts (xy -2.032 0.762) (xy 2.032 0.762)) (stroke (width 0.508) (type default)) (fill (type none))) (polyline (pts (xy -2.032 -0.762) (xy 2.032 -0.762)) (stroke (width 0.508) (type default)) (fill (type none))))
 (symbol "C_1_1" (pin passive line (at 0 3.81 270) (length 3.048) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27))))) (pin passive line (at 0 -3.81 90) (length 3.048) (name "~" (effects (font (size 1.27 1.27)))) (number "2" (effects (font (size 1.27 1.27)))))))'''
PADSYM = '''(symbol "zx66:TestPad" (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes)) (exclude_from_sim no) (in_bom no) (on_board yes)
 (property "Reference" "TP" (at 0 3.81 0) (effects (font (size 1.27 1.27))))
 (property "Value" "TestPad" (at 0 -3.81 0) (effects (font (size 1.27 1.27))))
 (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (symbol "TestPad_0_1" (rectangle (start -1.27 1.27) (end 1.27 -1.27) (stroke (width 0.254) (type default)) (fill (type outline))))
 (symbol "TestPad_1_1" (pin passive line (at -3.81 0 0) (length 2.54) (name "1" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))))'''


def main(inp, out, fields_json):
    pcbf = json.load(open(fields_json))       # ref -> {value, footprint, fields{}}
    lines = open(inp, encoding='utf-8').read().split('\n')
    txt = '\n'.join(lines)
    tree = schgeo.sexp_parse(txt)
    lp = schgeo.lib_pins(tree)
    lp['zx66:C'] = {'1': (0, 3.81), '2': (0, -3.81)}
    lp['zx66:TestPad'] = {'1': (-3.81, 0)}
    lp['zx66:TPS2051B'] = {'5': (-7.62, 2.54), '4': (-7.62, -2.54), '2': (0, -7.62), '1': (7.62, 2.54), '3': (7.62, -2.54)}
    lp['zx66:TPS25200'] = {'6': (-7.62, 2.54), '4': (-7.62, -2.54), '1': (7.62, 2.54), '2': (7.62, 0), '3': (7.62, -2.54), '5': (-1.27, -7.62), '7': (1.27, -7.62)}
    lp['zx66:USBLC6-2SC6'] = {'1': (-7.62, 2.54), '2': (-7.62, 0), '3': (-7.62, -2.54), '4': (7.62, -2.54), '5': (7.62, 0), '6': (7.62, 2.54)}
    root = re.search(r'^\(uuid ([0-9a-f-]+)\)', txt, re.M).group(1)
    project = re.search(r'\(instances \(project "([^"]+)"', txt).group(1)
    out_lines = []
    removed = 0
    for l in lines:
        s = l.strip()
        if s.startswith('(paper '):
            out_lines.append('(paper "A3")'); continue
        if s.startswith('(symbol (lib_id "zx66:PJ-320D")'):
            removed += 1; continue
        if s.startswith('(global_label') and re.search(r'\(at 261\.62 (68\.58|71\.12|73\.66) ', s):
            removed += 1; continue
        if s.startswith('(symbol (lib_id "zx66:PWR_GND') and '"#PWR019"' in s:
            removed += 1; continue
        # review 7: Q3 (P-FET on NRF_VDD, drain POWER_OUT unconnected) removed - replaced by U3 below
        if s.startswith('(symbol (lib_id "zx66:AO3407")') and '(property "Reference" "Q3"' in s:
            removed += 1; continue
        if s.startswith('(global_label "POWER_OUT"') or (s.startswith('(global_label "NRF_VDD"') and '(at 152.4 104.14 ' in s):
            removed += 1; continue
        # review 7: the key-board LED supply (VCC50 at J3 pin 3 and LED2) was wired straight to VBUS (pin-map row at
        # y = 107.95); it is now VCC_RGB, switched by U3
        if re.match(r'\((global_label "(VBUS|VCC50)" \(shape passive\) \(at (179\.07|212\.09) 107\.95 |wire \(pts \(xy (179\.07|190\.5|195\.58) 107\.95\))', s):
            removed += 1; continue
        if s.startswith('(global_label "VCC50"'):
            l = l.replace('(global_label "VCC50"', '(global_label "VCC_RGB"', 1)
        # review 11: main USB connector VBUS = USB_VBUS_IN (raw, before the U7 eFuse); nRF VBUS-detect = USB_VBUS
        if s.startswith('(global_label "VBUS"') and re.search(r'\(at 179\.07 34\.29 ', s):
            l = l.replace('(global_label "VBUS"', '(global_label "USB_VBUS_IN"', 1)
        if s.startswith('(global_label "VBUS"') and re.search(r'\(at 96\.52 67\.31 ', s):
            l = l.replace('(global_label "VBUS"', '(global_label "USB_VBUS"', 1)
        if s.startswith('(lib_symbols'):
            out_lines.append(l)
            continue
        out_lines.append(l)
    # insert USBLC6 lib symbol right after "(lib_symbols"
    i = out_lines.index('(lib_symbols')
    out_lines.insert(i + 1, USBLC6)
    out_lines.insert(i + 1, TPS2051B)
    out_lines.insert(i + 1, TPS25200)
    for k, l in enumerate(out_lines):      # M2 holes TP1..TP4: not BOM parts (matches the PCB attributes)
        if l.strip().startswith('(symbol (lib_id') and re.search(r'\(property "Reference" "(TP[1-4]|H2)"', l):
            out_lines[k] = l.replace('(in_bom yes)', '(in_bom no)', 1)
    out_lines.insert(i + 1, CAPSYM)
    out_lines.insert(i + 1, PADSYM)
    # LED2 DOUT -> RGB_OUT (was a no-connect), R4 3.3k
    inst = {x['ref']: x for x in schgeo.instances(tree)}
    led2 = inst['LED2']
    dpos = schgeo.pin_pos(led2, lp[led2['lib']]['2'])
    patt = '(no_connect (at %s %s)' % (f(dpos[0]), f(dpos[1]))
    out_lines = [l for l in out_lines if not l.strip().startswith(patt)]
    for k, l in enumerate(out_lines):
        if not l.strip().startswith('(symbol (lib_id'):
            continue
        m = re.search(r'\(property "Reference" "([^"]+)"', l)
        u = pcbf.get(m.group(1)) if m else None
        if not (u and u.get('update')):
            continue
        l = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" %s' % q(u['value']), l, count=1)
        l = re.sub(r'\(property "Footprint" "[^"]*"', '(property "Footprint" %s' % q(u['footprint']), l, count=1)
        extra = ''
        for kk, vv in u['fields'].items():
            if ('(property "%s"' % kk) in l:
                l = re.sub(r'\(property "%s" "[^"]*"' % re.escape(kk), '(property %s %s' % (q(kk), q(vv)), l, count=1)
            elif vv:
                extra += ' (property %s %s (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))' % (q(kk), q(vv))
        l = l.replace(' (pin ', extra + ' (pin ', 1)
        out_lines[k] = l
    # new block
    items = []
    gx, gy = 299.72, 30.48

    def sym(lib, ref, x, y, ang=0, bom=True, pdy=3.81):
        info = pcbf[ref]
        u = uid('sym', ref)
        props = ['(property "Reference" %s (at %s %s 0) (effects (font (size 1.27 1.27))))' % (q(ref), f(x + 2.54), f(y - pdy)),
                 '(property "Value" %s (at %s %s 0) (effects (font (size 1.27 1.27))))' % (q(info['value']), f(x + 2.54), f(y + pdy)),
                 '(property "Footprint" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes)))' % (q(info['footprint']), f(x), f(y)),
                 '(property "Datasheet" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes)))' % (q(info['fields'].get('Datasheet', '')), f(x), f(y))]
        for k, v in info['fields'].items():
            if k in ('Datasheet', 'Description'):
                continue
            props.append('(property %s %s (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes)))' % (q(k), q(v), f(x), f(y)))
        pins = lp[lib]
        pu = ' '.join('(pin %s (uuid %s))' % (q(n), uid('pin', ref, n)) for n in pins)
        items.append('(symbol (lib_id %s) (at %s %s %d) (unit 1) (exclude_from_sim no) (in_bom %s) (on_board yes) (dnp no) (uuid %s) %s %s '
                     '(instances (project %s (path %s (reference %s) (unit 1)))))'
                     % (q(lib), f(x), f(y), ang, 'yes' if bom else 'no', u, ' '.join(props), pu, q(project), q('/' + root), q(ref)))
        inst = dict(ref=ref, lib=lib, x=x, y=y, a=float(ang), mirror=None)
        return {n: schgeo.pin_pos(inst, pp) for n, pp in pins.items()}, u

    def glabel(net, x, y, ang=180):
        items.append('(global_label %s (shape passive) (at %s %s %d) (fields_autoplaced yes) (effects (font (size 1.27 1.27)) (justify %s)) (uuid %s))'
                     % (q(net), f(x), f(y), ang, 'right' if ang == 180 else 'left', uid('gl', net, x, y)))

    def wire(x1, y1, x2, y2):
        items.append('(wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid %s))' % (f(x1), f(y1), f(x2), f(y2), uid('w', x1, y1, x2, y2)))

    gnd_lib = 'zx66:PWR_GND_Ground-GND'
    npwr = [0]

    def gnd(x, y):
        npwr[0] += 1
        ref = '#PWR_L%02d' % npwr[0]
        u = uid('pwr', ref)
        items.append('(symbol (lib_id %s) (at %s %s 0) (unit 1) (exclude_from_sim no) (in_bom no) (on_board no) (dnp no) (uuid %s) '
                     '(property "Reference" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes))) '
                     '(property "Value" "GND" (at %s %s 0) (effects (font (size 1.27 1.27)))) '
                     '(property "Footprint" "" (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes))) '
                     '(property "Datasheet" "" (at %s %s 0) (effects (font (size 1.27 1.27)) (hide yes))) '
                     '(pin "1" (uuid %s)) (instances (project %s (path %s (reference %s) (unit 1)))))'
                     % (q(gnd_lib), f(x), f(y), u, q(ref), f(x), f(y), f(x), f(y + 5), f(x), f(y), f(x), f(y), uid('pwrpin', ref), q(project), q('/' + root), q(ref)))

    def tie(pinxy, net, side=-1, length=5.08):
        x, y = pinxy
        x2 = x + side * length
        wire(x, y, x2, y)
        if net == 'GND':
            gnd(x2, y)
        else:
            glabel(net, x2, y, 180 if side < 0 else 0)

    def text(s, x, y, size=1.5):
        items.append('(text %s (exclude_from_sim no) (at %s %s 0) (effects (font (size %s %s)) (justify left bottom)) (uuid %s))' % (q(s), f(x), f(y), f(size), f(size), uid('t', s, x, y)))

    text('USB-C LINK PORT (wired split: UART over the D+/D- pins, identical on both halves)', gx - 12.7, gy - 10, 1.5)
    text('Central: P0.22 = TX, P1.00 = RX. Peripheral: swapped in firmware (UARTE pins remappable).', gx - 12.7, gy - 6.5, 1.2)
    text('Sink: LINK_VBUS_IN -> U8 eFuse -> D58 into VBUS. Source (review 11): U9 + D62 whenever this half has main-USB power.', gx - 12.7, gy - 3.5, 1.2)
    text('nRF USB-detect sees only the main port (USB_VBUS). USBLC6 + 4.7k series protect the GPIOs.', gx - 12.7, gy - 0.5, 1.2)
    # J2
    jp, _ = sym('zx66:TYPE-C 16PIN 2MD(073)', 'J2', gx + 30.48, gy + 40.64)
    jn = {'1': 'GND', '12': 'GND', '13': 'GND', '14': 'GND', '2': 'LINK_VBUS_IN', '11': 'LINK_VBUS_IN', '4': 'LINK_CC1', '10': 'LINK_CC2',
          '6': 'LINK_DP', '8': 'LINK_DP', '5': 'LINK_DN', '7': 'LINK_DN'}
    xs = sorted(set(round(p[0], 2) for p in jp.values()))
    for n, (x, y) in jp.items():
        side = -1 if x <= (min(xs) + max(xs)) / 2 else 1
        if n in jn:
            tie((x, y), jn[n], side)
        else:
            items.append('(no_connect (at %s %s) (uuid %s))' % (f(x), f(y), uid('nc', 'J2', n)))
    # CC resistors
    for k, (ref, net) in enumerate((('R11', 'LINK_CC1'), ('R12', 'LINK_CC2'))):
        rp, _ = sym('zx66:电阻', ref, gx + 78.74, gy + 25.4 + k * 12.7, 0)
        tie(rp['2'], net, 1 if rp['2'][0] > rp['1'][0] else -1)
        tie(rp['1'], 'GND', 1 if rp['1'][0] > rp['2'][0] else -1)
    # series resistors
    for k, (ref, a, bnet) in enumerate((('R13', 'P0.22', 'LINK_DP'), ('R14', 'P1.00', 'LINK_DN'))):
        rp, _ = sym('zx66:电阻', ref, gx + 78.74, gy + 55.88 + k * 12.7, 0)
        tie(rp['1'], a, 1 if rp['1'][0] > rp['2'][0] else -1)
        tie(rp['2'], bnet, 1 if rp['2'][0] > rp['1'][0] else -1)
    # ESD
    up, _ = sym('zx66:USBLC6-2SC6', 'U5', gx + 78.74, gy + 88.9)
    for n, net in (('1', 'LINK_DP'), ('6', 'LINK_DP'), ('3', 'LINK_DN'), ('4', 'LINK_DN'), ('2', 'GND')):
        x, y = up[n]
        tie((x, y), net, -1 if x < gx + 78.74 else 1)
    items.append('(no_connect (at %s %s) (uuid %s))' % (f(up['5'][0]), f(up['5'][1]), uid('nc', 'U5', '5')))
    # diodes: Schottky diode-OR and TVS
    dlib = 'zx66:1N5819W_C727115'
    for k, (ref, a, kk) in enumerate((('D58', 'LINK_VBUS', 'VBUS'), ('D59', 'USB_VBUS', 'VBUS'), ('D60', 'LINK_VBUS_IN', 'GND'), ('D61', 'USB_VBUS_IN', 'GND'))):
        dp, _ = sym(dlib, ref, gx + 30.48, gy + 86.36 + k * 12.7, 0)
        # pin 2 = anode, pin 1 = cathode (matches the PCB footprints)
        if ref in ('D60', 'D61'):
            tie(dp['1'], a, 1 if dp['1'][0] > dp['2'][0] else -1)       # TVS cathode on the rail it protects
            tie(dp['2'], 'GND', 1 if dp['2'][0] > dp['1'][0] else -1)
        else:
            tie(dp['2'], a, 1 if dp['2'][0] > dp['1'][0] else -1)
            tie(dp['1'], kk, 1 if dp['1'][0] > dp['2'][0] else -1)
    # review additions
    text('Decoupling / bleeder / RGB data out (review fixes)', gx - 12.7, gy + 160, 1.5)
    adds = [('C1', 'zx66:C', 'USB_VBUS'), ('R15', 'zx66:电阻', 'USB_VBUS'), ('C2', 'zx66:C', 'VBUS'), ('C3', 'zx66:C', 'LDO_IN'),
            ('C4', 'zx66:C', 'NRF_VDD'), ('C5', 'zx66:C', 'VBAT'), ('C6', 'zx66:C', 'P0.00'), ('C7', 'zx66:C', 'P0.01'),
            ('C8', 'zx66:C', 'VBUS'), ('C9', 'zx66:C', 'VCC_RGB')]
    for k, (ref, lib, netname) in enumerate(adds):
        if ref not in pcbf:
            continue
        x, y = gx - 12.7 + (k % 6) * 17.78, gy + 175 + (k // 6) * 25.4    # two rows: stays on the A3 sheet
        if lib == 'zx66:C':
            if ref in ('C6', 'C7'):        # C6/C7 pin 1 = GND on the PCB (GND pads face away from the crystal): symbol turned 180 deg
                pp, _ = sym(lib, ref, x, y, 180)
                top, bot = pp['2'], pp['1']
            else:
                pp, _ = sym(lib, ref, x, y)
                top, bot = pp['1'], pp['2']
            wire(top[0], top[1], top[0], top[1] - 2.54)
            if ref in ('C6', 'C7'):        # crystal nets carry local labels P0.00 / P0.01 in the original sheet: join them locally
                items.append('(label %s (at %s %s 0) (fields_autoplaced yes) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid %s))'
                             % (q(netname), f(top[0]), f(top[1] - 2.54), uid('lbl', netname, ref)))
            else:
                glabel(netname or pcbf[ref]['net1'], top[0], top[1] - 2.54, 90 if False else 180)
            gnd(bot[0], bot[1])
        else:
            pp, _ = sym(lib, ref, x, y, 0)
            tie(pp['1'], netname, -1 if pp['1'][0] < pp['2'][0] else 1)     # pin 1 = signal (matches the PCB)
            tie(pp['2'], 'GND', -1 if pp['2'][0] < pp['1'][0] else 1)
    if 'R16' in pcbf:                      # review 8: LED2 DOUT -> R16 330R -> RGB_OUT (TP5)
        pp, _ = sym('zx66:电阻', 'R16', gx + 88.9, gy + 200.66, 0)
        tie(pp['1'], 'LED2_DOUT', -1 if pp['1'][0] < pp['2'][0] else 1)
        tie(pp['2'], 'RGB_OUT', -1 if pp['2'][0] < pp['1'][0] else 1)
    if 'TP5' in pcbf:
        pp, _ = sym('zx66:TestPad', 'TP5', gx + 63.5, gy + 200.66, bom=False)
        tie(pp['1'], 'RGB_OUT', -1)
        text('TP5 RGB_OUT: LED2 (WS2812B-V6 on VCC_RGB) re-drives the data at 5 V level (via R16 330R) - wire to the key board RGB pad.', gx - 10, gy + 213, 1.2)
    # name the LDO input net (D57 cathode / XC6220 VIN+CE) so C3 can join it by label
    q1 = inst['Q1']
    vin = schgeo.pin_pos(q1, lp[q1['lib']]['1'])
    items.append('(global_label "LDO_IN" (shape passive) (at %s %s 180) (fields_autoplaced yes) (effects (font (size 1.0 1.0)) (justify right)) (uuid %s))'
                 % (f(vin[0]), f(vin[1]), uid('gl', 'LDO_IN', 'Q1')))
    text('C6/C7: 20 pF C0G load caps for the 32.768 kHz crystal (CL 12.5 pF; review 4).', gx - 10, gy + 217, 1.2)
    xg, yg = dpos
    wire(xg, yg, xg + 5.08 if dpos[0] > led2['x'] else xg - 5.08, yg)
    glabel('LED2_DOUT', xg + 5.08 if dpos[0] > led2['x'] else xg - 5.08, yg, 0 if dpos[0] > led2['x'] else 180)
    text('D58/D59: 1N5819W diode-OR (USB_VBUS, LINK_VBUS -> VBUS rail).  D60/D61: SMF5.0A TVS.', gx - 10, gy + 140)
    # review 7: RGB power switch (replaces Q3) and main-port ESD clamp
    rx, ry = 120.65, 234.95               # empty bottom-left of the sheet (1.27 mm grid)
    text('RGB POWER SWITCH (review 7): U3 TPS2051B, VBUS -> VCC_RGB (key-board LEDs via J3 pin 3, LED2). EN = P0.03 (POWER_PIN),', rx - 12.7, ry - 12, 1.2)
    text('R9 100k pull-down: LEDs off until the firmware enables them. 0.6 ms soft start + 0.7-1 A current limit keep the', rx - 12.7, ry - 9, 1.2)
    text('LED decoupling (~16 uF) off the USB inrush: VBUS sees C1 + C2 + C8 = 9.5 uF at plug-in. Keep the RGB data line low while off.', rx - 12.7, ry - 6, 1.2)
    up3, _ = sym('zx66:TPS2051B', 'U3', rx, ry + 5.08, pdy=6.35)
    tie(up3['5'], 'VBUS', -1)
    tie(up3['4'], 'POWER_PIN', -1)
    tie(up3['1'], 'VCC_RGB', 1)
    items.append('(no_connect (at %s %s) (uuid %s))' % (f(up3['3'][0]), f(up3['3'][1]), uid('nc', 'U3', '3')))
    gx2, gy2 = up3['2']
    wire(gx2, gy2, gx2, gy2 + 2.54); gnd(gx2, gy2 + 2.54)
    text('U6 USBLC6-2P6: ESD clamp on the main USB D+/D- (VBUS pin open, as U5).', rx + 40, ry - 1.5, 1.2)
    up6, _ = sym('zx66:USBLC6-2SC6', 'U6', rx + 54.61, ry + 7.62, pdy=6.35)
    for n, net in (('1', 'D+'), ('6', 'D+'), ('3', 'D-'), ('4', 'D-'), ('2', 'GND')):
        x, y = up6[n]
        tie((x, y), net, -1 if x < rx + 54.61 else 1)
    items.append('(no_connect (at %s %s) (uuid %s))' % (f(up6['5'][0]), f(up6['5'][1]), uid('nc', 'U6', '5')))
    # review 11: eFuses on both USB-C inputs and the link 5 V source switch
    if 'U7' in pcbf:
        ex, ey = 203.2, 233.68
        text('USB-C INPUT PROTECTION (review 11): TPS25200 eFuse per port. IN rated 20 V, OUT clamped at 5.25-5.55 V, OVLO 7.6 V,', ex - 12.7, ey - 12, 1.2)
        text('so the nRF VBUS pin (5.8 V max), U3 and U9 (6 V max) never see the TVS clamp voltage. I_LIM ~ 97 V / R_ILIM.', ex - 12.7, ey - 9, 1.2)
        text('LINK 5 V SOURCE: U9 TPS2051B (0.7-1.3 A) from USB_VBUS, EN tied to IN (a half with USB feeds the link); D62 blocks link-side transients.', ex - 12.7, ey - 6, 1.2)
        for k, (u, vin, vout, en, ilim, rl, re_, cin) in enumerate((('U7', 'USB_VBUS_IN', 'USB_VBUS', 'U7_EN', 'U7_ILIM', 'R17', 'R19', 'C10'),
                                                                    ('U8', 'LINK_VBUS_IN', 'LINK_VBUS', 'U8_EN', 'U8_ILIM', 'R18', 'R20', 'C11'))):
            y0 = ey + 5.08 + k * 27.94
            up, _ = sym('zx66:TPS25200', u, ex, y0, pdy=8.89)
            tie(up['6'], vin, -1)
            tie(up['4'], en, -1)
            tie(up['1'], vout, 1)
            tie(up['2'], ilim, 1, 10.16)
            items.append('(no_connect (at %s %s) (uuid %s))' % (f(up['3'][0]), f(up['3'][1]), uid('nc', u, '3')))
            for n in ('5', '7'):
                x, y = up[n]
                wire(x, y, x, y + 2.54); gnd(x, y + 2.54)
            rp, _ = sym('zx66:电阻', rl, ex + 33.02, y0 - 2.54, 0)
            tie(rp['1'], ilim, -1 if rp['1'][0] < rp['2'][0] else 1)
            tie(rp['2'], 'GND', -1 if rp['2'][0] < rp['1'][0] else 1)
            rp, _ = sym('zx66:电阻', re_, ex + 33.02, y0 + 7.62, 0)
            tie(rp['1'], en, -1 if rp['1'][0] < rp['2'][0] else 1)
            tie(rp['2'], vin, -1 if rp['2'][0] < rp['1'][0] else 1)
            cp, _ = sym('zx66:C', cin, ex + 58.42, y0 + 5.08)
            wire(cp['1'][0], cp['1'][1], cp['1'][0], cp['1'][1] - 2.54)
            glabel(vin, cp['1'][0], cp['1'][1] - 2.54, 0)
            gnd(cp['2'][0], cp['2'][1])
        sx, sy = 304.8, 261.62
        up9, _ = sym('zx66:TPS2051B', 'U9', sx, sy, pdy=6.35)
        tie(up9['5'], 'USB_VBUS', -1)
        tie(up9['4'], 'USB_VBUS', -1)
        tie(up9['1'], 'LINK_SRC', 1)
        items.append('(no_connect (at %s %s) (uuid %s))' % (f(up9['3'][0]), f(up9['3'][1]), uid('nc', 'U9', '3')))
        gx9, gy9 = up9['2']
        wire(gx9, gy9, gx9, gy9 + 2.54); gnd(gx9, gy9 + 2.54)
        dp, _ = sym(dlib, 'D62', sx + 38.1, sy, 0)
        tie(dp['2'], 'LINK_SRC', 1 if dp['2'][0] > dp['1'][0] else -1)
        tie(dp['1'], 'LINK_VBUS_IN', 1 if dp['1'][0] > dp['2'][0] else -1)
    end = out_lines.index('(sheet_instances (path "/" (page "1")))')
    out_lines[end:end] = items
    open(out, 'w', encoding='utf-8').write('\n'.join(out_lines))
    print('removed', removed, 'items; added', len(items), 'items')
    return {r: uid('sym', r) for r in pcbf if not pcbf[r].get('update')}


if __name__ == '__main__':
    m = main(*sys.argv[1:4])
    json.dump(m, open(sys.argv[2] + '.uuids.json', 'w'), indent=1)
