"""Electrical / layout review of the integrated halves (choc-v2-integrated), from the netlists exported by kicad-cli
and the PCB files.   python3 review_integrated.py CLI KICAD_DIR

Checks the same things as tools/zx66gen/review_electrical.py does for the modular boards (matrix, LED chain,
core rev B circuit with the +100 references), plus what is new here:
  * every nRF pin drives the same matrix line as on core rev B, and every key sits at the same (row, column) as on
    the modular choc-v2 board (LEFT_COLk / RIGHT_COLk -> COLk): the firmware matrix does not change
  * battery divider R106 + R107 / R108 within 1 % of the old 820k / 2M ratio
  * split edge exactly 9.525 mm from the key centres, so the rejoined halves keep a 19.05 mm pitch
  * 32.768 kHz crystal traces short, on the module's layer (B.Cu), no vias, no power / USB copper over it
  * sides: every core-bar part on the back with the key diodes, LEDs and sockets (single-sided assembly), the SWD
    test pads on the top; LED102 a WS2812B-V6 (data input 0.55 x VDD: the nRF's 3.3 V output drives it from VCC_RGB)
"""
import sys, os, re, subprocess, tempfile, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'zx66gen'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'epru2kicad'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netcmp

CLI, K = sys.argv[1], sys.argv[2]
D = os.path.join(K, 'choc-v2-integrated')
issues = []


def check(cond, msg):
    if not cond:
        issues.append(msg)
    return cond


def net(path):
    out = tempfile.mktemp(suffix='.net')
    subprocess.run([CLI, 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', out, path], capture_output=True, check=True)
    n = netcmp.kicad_net(out)
    tree = netcmp.sexp_parse(open(out).read())
    comps = {}
    for node in tree:
        if isinstance(node, list) and node and node[0] == 'components':
            for c in node[1:]:
                ref = [x for x in c if isinstance(x, list) and x[0] == 'ref'][0][1]
                val = [x for x in c if isinstance(x, list) and x[0] == 'value'][0][1]
                for fl in [x for x in c if isinstance(x, list) and x[0] == 'fields']:
                    for fd in fl[1:]:
                        if isinstance(fd, list) and len(fd) >= 3 and fd[1] == ['name', 'Key']:
                            val = fd[2]
                comps[ref] = val
    os.remove(out)
    return n, {p: k for k, ps in n.items() for p in ps}, comps


def bare(nm):
    for p in ('/core/', '/keys/', '/'):
        if nm.startswith(p):
            return nm[len(p):]
    return nm


def uf(v):
    m = re.fullmatch(r'([\d.]+)\s*(u|n|p)F', v or '')
    return float(m.group(1)) * {'u': 1, 'n': 1e-3, 'p': 1e-6}[m.group(2)] if m else 0.0


def ohm(v):
    m = re.fullmatch(r'([\d.]+)\s*([kKM]?)', v or '')
    return float(m.group(1)) * {'': 1, 'k': 1e3, 'K': 1e3, 'M': 1e6}[m.group(2)] if m else 0.0


def low(r):
    m = re.fullmatch(r'[A-Z]+(\d+)', r)
    return m and int(m.group(1)) < 100


# reference: core rev B nRF pin -> net, and the modular key boards' matrix
cn, cpin2, ccomps = net(os.path.join(K, 'core-nrf52-usbc', 'core-nrf52.kicad_sch'))


def modular_matrix(side):
    n, pin2, comps = net(os.path.join(K, 'choc-v2', side, side + '.kicad_sch'))
    out = {}
    for sw in [r for r in comps if re.fullmatch(r'SW\d+', r)]:
        col = bare(pin2.get((sw, '1'), '')).replace('LEFT_COL', 'COL').replace('RIGHT_COL', 'COL')
        row = bare(pin2.get(('D' + sw[2:], '1'), ''))
        out[comps[sw]] = (row, col)
    return out


total = 0
for side in ('left', 'right'):
    n, pin2, comps = net(os.path.join(D, side, side + '.kicad_sch'))

    def nn(ref, pin):
        return bare(pin2.get((ref, pin), ''))

    # matrix
    sws = sorted([r for r in comps if re.fullmatch(r'SW\d+', r) and low(r)], key=lambda r: int(r[2:]))
    pos = {}
    for sw in sws:
        k = sw[2:]
        col, row = nn(sw, '1'), nn('D' + k, '1')
        check(pin2.get((sw, '2')) == pin2.get(('D' + k, '2')), '%s %s: switch pin 2 not tied to the diode anode' % (side, sw))
        check(re.fullmatch(r'ROW[0-4]', row), '%s D%s cathode not on ROW0-4 (%s)' % (side, k, row))
        check(re.fullmatch(r'COL[0-7]', col), '%s %s pin 1 not on COL0-7 (%s)' % (side, sw, col))
        check((row, col) not in pos, '%s: matrix position %s used twice' % (side, (row, col)))
        pos[(row, col)] = comps[sw]
    total += len(sws)
    old = modular_matrix(side)
    for (row, col), key in pos.items():
        check(old.get(key) == (row, col), '%s key %s at %s, modular board had %s' % (side, key, (row, col), old.get(key)))
    check(len(old) == len(pos), '%s: %d keys vs %d on the modular board' % (side, len(pos), len(old)))
    # nRF pins: same matrix / function nets as on core rev B
    for pin in [str(i) for i in range(1, 44)]:
        a, b = nn('U101', pin), bare(cpin2.get(('U1', pin), ''))
        if re.fullmatch(r'(ROW|COL)\d', b) or b in ('D+', 'D-', 'USB_VBUS', 'P0.20', 'P0.22', 'P1.00', 'POWER_PIN', 'BATTERY_PIN', 'SWD', 'SWC', 'RESET'):
            same = a == b or (b == 'POWER_PIN' and a in ('P0.03', 'POWER_PIN'))
            check(same, '%s U101 pin %s: %s (core rev B U1: %s)' % (side, pin, a, b))
    # LED chain: P0.20 -> LED102 -> R116 -> RGB_OUT -> key LEDs
    check(nn('LED102', '4') == nn('U101', '32') and nn('LED102', '1') == 'VCC_RGB', '%s: LED102 not driven by P0.20 / not on VCC_RGB' % side)
    check(comps.get('LED102', '').startswith('WS2812B'), '%s: LED102 is %s - must be a WS2812B-V6 (VIH 0.55 x VDD); an SK6812MINI-E needs '
          '0.7 x VDD (~3.2 V on VCC_RGB), more than the nRF guarantees (2.9 V)' % (side, comps.get('LED102')))
    check({nn('R116', '1'), nn('R116', '2')} == {nn('LED102', '2'), 'RGB_OUT'}, '%s: LED102 DOUT -> R116 -> RGB_OUT wrong' % side)
    leds = {r for r in comps if re.fullmatch(r'LED\d+', r) and low(r)}
    din = {nn(l, '4'): l for l in leds}
    cur, seen = 'RGB_OUT', []
    while cur in din and din[cur] not in seen:
        seen.append(din[cur]); cur = nn(din[cur], '2')
    check(len(seen) == len(leds), '%s: LED chain covers %d of %d key LEDs' % (side, len(seen), len(leds)))
    for l in leds:
        check(nn(l, '1') == 'VCC_RGB' and nn(l, '3') == 'GND', '%s %s power pins wrong' % (side, l))
    # core bar circuit (core rev B, references +100)
    check(nn('U101', '27') == 'USB_VBUS', '%s: nRF VBUS-detect not on USB_VBUS' % side)
    check(nn('J101', '2') == nn('J101', '11') == 'USB_VBUS_IN', '%s: J101 VBUS not on USB_VBUS_IN' % side)
    check(nn('J102', '2') == nn('J102', '11') == 'LINK_VBUS_IN', '%s: J102 VBUS not on LINK_VBUS_IN' % side)
    check(nn('J102', '6') == nn('J102', '8') == 'LINK_DP' and nn('J102', '5') == nn('J102', '7') == 'LINK_DN', '%s: J102 data pins' % side)
    check(nn('J101', '6') == nn('J101', '8') == 'D+' == nn('U106', '1') == nn('U106', '6') == nn('U101', '31'), '%s: D+ path' % side)
    check(nn('J101', '5') == nn('J101', '7') == 'D-' == nn('U106', '3') == nn('U106', '4') == nn('U101', '29'), '%s: D- path' % side)
    for u in ('U105', 'U106'):
        check(comps.get(u) == 'USBLC6-2SC6' and nn(u, '2') == 'GND' and (nn(u, '5') == '' or nn(u, '5').startswith('unconnected')),
              '%s: %s should be USBLC6-2SC6, GND on pin 2, VBUS pin open' % (side, u))
    check(nn('D103', '2') == 'USB_VBUS' and nn('D103', '1') == 'VBUS', '%s: D103' % side)
    check(nn('D102', '2') == 'LINK_VBUS' and nn('D102', '1') == 'VBUS', '%s: D102' % side)
    check(nn('D105', '1') == 'USB_VBUS_IN' and nn('D104', '1') == 'LINK_VBUS_IN', '%s: TVS diodes' % side)
    for r, v in (('R111', 'LINK_CC1'), ('R112', 'LINK_CC2')):
        check(nn(r, '2') == v and nn(r, '1') == 'GND' and comps.get(r) == '5.1K', '%s: %s pull-down' % (side, r))
    check({nn('R113', '1'), nn('R113', '2')} == {'P0.22', 'LINK_DP'} and {nn('R114', '1'), nn('R114', '2')} == {'P1.00', 'LINK_DN'},
          '%s: UART series resistors' % side)
    ef = {'U107': ('USB_VBUS_IN', 'USB_VBUS', 'R117', '82K', 'R119', 'C110'), 'U108': ('LINK_VBUS_IN', 'LINK_VBUS', 'R118', '100K', 'R120', 'C111')}
    for u, (vin, vout, rl, rv, re_, cin) in ef.items():
        check(comps.get(u) == 'TPS25200DRVR' and nn(u, '6') == vin and nn(u, '1') == vout and nn(u, '5') == nn(u, '7') == 'GND', '%s: %s eFuse' % (side, u))
        check({nn(rl, '1'), nn(rl, '2')} == {nn(u, '2'), 'GND'} and comps.get(rl) == rv, '%s: %s ILIM' % (side, u))
        check({nn(re_, '1'), nn(re_, '2')} == {nn(u, '4'), vin} and comps.get(re_) == '300K', '%s: %s EN' % (side, u))
        check({nn(cin, '1'), nn(cin, '2')} == {vin, 'GND'}, '%s: %s input cap' % (side, u))
    plug = sum(uf(comps[r]) for r in comps if re.fullmatch(r'C\d+', r) and {nn(r, '1'), nn(r, '2')} & {'USB_VBUS_IN', 'LINK_VBUS_IN'})
    check(plug <= 10.0, '%s: %.1f uF directly on the USB-C VBUS pins' % (side, plug))
    lowv = {'U101', 'U102', 'U103', 'U109', 'U110', 'Q102', 'LED103', 'U105', 'U106'}
    for vin in ('USB_VBUS_IN', 'LINK_VBUS_IN'):
        on = {r for r, p in n.get('/core/' + vin, set())}
        check(not (on & lowv), '%s: low-voltage parts %s on %s' % (side, sorted(on & lowv), vin))
    check(nn('U109', '5') == nn('U109', '4') == 'USB_VBUS' and nn('U109', '1') == nn('D106', '2') and nn('D106', '1') == 'LINK_VBUS_IN', '%s: link source' % side)
    check(nn('U103', '5') == 'VBUS' and nn('U103', '1') == 'VCC_RGB' and nn('U103', '4') == nn('U101', '3'), '%s: U103 LED switch' % side)
    check({nn('R109', '1'), nn('R109', '2')} == {nn('U101', '3'), 'GND'}, '%s: U103 EN pull-down' % side)
    check(comps.get('R104') == '5.1K' and comps.get('Q102') == 'AO3401A', '%s: charge current / Q102' % side)
    check(uf(comps.get('C103')) >= 10 and uf(comps.get('C104')) >= 4.7, '%s: LDO caps' % side)
    # battery divider: VBAT - R106 - R107 - BATTERY_PIN - R108 - GND
    check(nn('R107', '1') == 'BATTERY_PIN' == nn('U101', '4') and nn('R108', '2') == 'BATTERY_PIN' and nn('R108', '1') == 'GND', '%s: divider nets' % side)
    check({nn('R106', '1'), nn('R106', '2')} == {'VBAT', nn('R107', '2')}, '%s: R106 not between VBAT and R107' % side)
    ratio = ohm(comps.get('R108')) / (ohm(comps.get('R108')) + ohm(comps.get('R107')) + ohm(comps.get('R106')))
    check(abs(ratio / (2e6 / 2.82e6) - 1) < 0.01, '%s: battery divider ratio %.4f vs 0.7092' % (side, ratio))
    for c, xp in (('C106', '1'), ('C107', '2')):
        check({nn(c, '1'), nn(c, '2')} == {nn('Y101', xp), 'GND'}, '%s: crystal load cap %s' % (side, c))
    check({nn('Y101', '1'), nn('Y101', '2')} == {nn('U101', '11'), nn('U101', '13')}, '%s: crystal not on XL1/XL2' % side)
    for t, v in (('TP101', 'VCC33'), ('TP102', 'SWD'), ('TP103', 'SWC'), ('TP104', 'GND')):
        check(nn(t, '1') == v or (v == 'VCC33' and nn(t, '1') == 'NRF_VDD'), '%s: SWD pad %s on %s (want %s)' % (side, t, nn(t, '1'), v))
    for r in ('Reserve_100', 'Reserve_101', 'H102', 'J1', 'TP1', 'TP2', 'TP3', 'TP4', 'TP105'):
        check(r not in comps, '%s: %s should be gone' % (side, r))
    check(comps.get('J103') == '1.25-2PWB' and {nn('J103', '1'), nn('J103', '2')} >= {'GND'},
          '%s: J103 should be the battery connector (the 16-pin FPC is gone)' % side)
    for r in ('Q101', 'U104', 'CRYSTAL101', 'D157', 'D162', 'J104', 'R121'):      # EasyEDA designators, renamed
        check(r not in comps, '%s: old designator %s still present' % (side, r))

    # ---- layout
    pcb = open(os.path.join(D, side, side + '.kicad_pcb')).read()
    segs = [(float(a), float(b_), float(c), float(d), L, nm) for a, b_, c, d, L, nm in re.findall(
        r'\(segment\s+\(start ([\d.-]+) ([\d.-]+)\)\s+\(end ([\d.-]+) ([\d.-]+)\)\s+\(width [\d.]+\)\s+(?:\(locked yes\)\s+)?\(layer "([^"]+)"\)\s+\(net "([^"]*)"\)', pcb)]
    vias = re.findall(r'\(via\s+\(at ([\d.-]+) ([\d.-]+)\)[^)]*\)[^()]*(?:\([^()]*\)[^()]*)*?\(net "([^"]*)"\)', pcb)
    for xn in ('/core/P0.00', '/core/P0.01'):
        ln_ = sum(math.hypot(x2 - x1, y2 - y1) for x1, y1, x2, y2, L, nm in segs if nm == xn)
        lay = {L for *_, L, nm in segs if nm == xn}
        nv = sum(1 for *_, nm in vias if nm == xn)
        check(ln_ <= 8.0 and lay <= {'B.Cu'} and nv == 0, '%s: crystal net %s %.1f mm on %s, %d vias (want <= 8 mm, B.Cu, none)' % (side, xn, ln_, sorted(lay), nv))
        print('%s: crystal net %s %.1f mm' % (side, xn, ln_))
    # sides: everything assembled on the back (bar parts = references >= 100, key parts); SWD pads on top
    for m in re.finditer(r'\n\t\(footprint "([^"]+)"', pcb):
        blk = pcb[m.start():m.start() + 3000]
        lay = re.search(r'\(layer "([^"]+)"\)', blk).group(1)
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk).group(1)
        mm = re.fullmatch(r'([A-Z]+)(\d+)', ref)
        if not mm or ref.startswith('H') or ref.startswith('K'):
            continue
        if int(mm.group(2)) >= 100:
            want = 'F.Cu' if mm.group(1) == 'TP' else 'B.Cu'
        else:
            want = 'B.Cu' if mm.group(1) in ('D', 'LED', 'SW', 'C') else None
        if want:
            check(lay == want, '%s: %s on %s (want %s)' % (side, ref, lay, want))
    cx = re.search(r'\(property "Reference" "Y101"', pcb)
    fs = pcb.rfind('(footprint ', 0, cx.start())
    cxx, cxy = map(float, re.search(r'\(at ([\d.-]+) ([\d.-]+)', pcb[fs:]).groups())
    for x1, y1, x2, y2, L, nm in segs:
        if bare(nm) in ('VBUS', 'USB_VBUS', 'VCC_RGB', 'LINK_VBUS', 'VBAT', 'D+', 'D-', 'USB_VBUS_IN', 'LINK_VBUS_IN', 'LINK_SRC', 'RGB_OUT'):
            if any(abs(x1 + (x2 - x1) * t / 10 - cxx) < 1.3 and abs(y1 + (y2 - y1) * t / 10 - cxy) < 2.2 for t in range(11)):
                check(False, '%s: %s (%s) over the 32 kHz crystal' % (side, bare(nm), L))

# split edge on the half-pitch line: rejoined halves keep the 19.05 mm grid
import pcbnew_free_geom as G      # noqa: E402  (tiny helper below, no pcbnew needed)
check(total == 66, 'key count %d != 66' % total)
for msg in G.seam(os.path.join(D, 'left', 'left.kicad_pcb'), os.path.join(D, 'right', 'right.kicad_pcb')):
    print(msg)
    if msg.startswith('FAIL'):
        issues.append(msg)
print('ISSUES (%d):' % len(issues))
for i in issues:
    print('  -', i)
