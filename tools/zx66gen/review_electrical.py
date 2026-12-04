"""Review pass 1 (electrical), from the schematic netlists exported by kicad-cli.
python3 review_electrical.py CLI KICAD_DIR"""
import sys, os, subprocess, collections, tempfile, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netcmp

CLI, K = sys.argv[1], sys.argv[2]
issues = []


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
                            val = fd[2]             # key switches: the key name lives in the Key field
                comps[ref] = val
    os.remove(out)
    pin2 = {p: k for k, ps in n.items() for p in ps}
    return n, pin2, comps


def uf(v):
    m = re.fullmatch(r'([\d.]+)\s*(u|n|p)F', v or '')
    return float(m.group(1)) * {'u': 1, 'n': 1e-3, 'p': 1e-6}[m.group(2)] if m else 0.0

def check(cond, msg):
    if not cond:
        issues.append(msg)
    return cond


def bare(nm):
    return nm.lstrip('/')


def key_board(side, ncols):
    n, pin2, comps = net(os.path.join(K, 'choc-v2', side, side + '.kicad_sch'))
    sws = sorted([r for r in comps if re.fullmatch(r'SW\d+', r)], key=lambda r: int(r[2:]))
    pos = {}
    for sw in sws:
        k = sw[2:]
        col = bare(pin2.get((sw, '1'), ''))
        mid = pin2.get((sw, '2'))
        check(mid == pin2.get(('D' + k, '2')), '%s %s: switch pin 2 not tied to diode anode' % (side, sw))
        row = bare(pin2.get(('D' + k, '1'), ''))
        check(row.startswith('ROW'), '%s D%s cathode not on a ROW net (%s)' % (side, k, row))
        check('COL' in col, '%s %s pin 1 not on a column (%s)' % (side, sw, col))
        key = (row, col)
        check(key not in pos, '%s: matrix position %s used twice (%s, %s)' % (side, key, pos.get(key), comps[sw]))
        pos[key] = comps[sw]
    # LED chain: start at RGB, follow DOUT->DIN, must visit every LED once
    leds = {r for r in comps if re.fullmatch(r'LED\d+', r)}
    din = {bare(pin2.get((l, '4'), '')): l for l in leds}
    cur, seen = 'RGB', []
    while cur in din:
        l = din[cur]
        if l in seen:
            break
        seen.append(l)
        cur = bare(pin2.get((l, '2'), ''))
    check(len(seen) == len(leds), '%s: LED chain covers %d of %d LEDs' % (side, len(seen), len(leds)))
    check(cur.startswith('unconnected') or cur == '', '%s: last LED DOUT goes to %s' % (side, cur))
    for l in leds:
        check(bare(pin2.get((l, '1'), '')) == 'VCC_RGB' and bare(pin2.get((l, '3'), '')) == 'GND', '%s %s power pins wrong' % (side, l))
    caps = [r for r in comps if re.fullmatch(r'C\d+', r)]
    check(len(caps) >= 6, '%s: only %d VCC_RGB caps' % (side, len(caps)))
    for c in caps:
        check(bare(pin2.get((c, '1'), '')) == 'VCC_RGB' and bare(pin2.get((c, '2'), '')) == 'GND', '%s %s not across VCC_RGB/GND' % (side, c))
    # FPC pin-out vs original port
    no, po2, pc = net(os.path.join(K, 'original', side, side + '.kicad_sch'))
    for pinno in range(1, 17):
        a = bare(pin2.get(('J1', str(pinno)), 'NC'))
        b = bare(po2.get(('Keyboard', str(pinno)), 'NC'))
        b = {'VCC50': 'VCC_RGB'}.get(b, b)
        if a.startswith('unconnected'): a = 'NC'
        if b.startswith('unconnected'): b = 'NC'
        check(a == b, '%s FPC pin %d: new %s vs original %s' % (side, pinno, a, b))
    return pos, len(sws), len(seen)


lp, ln, lleds = key_board('left', 7)
rp, rn, rleds = key_board('right', 8)
check(('ROW1', 'LEFT_COL6') not in lp, 'left: ROW1/LEFT_COL6 (old Y) still populated')
check(rp.get(('ROW1', 'RIGHT_COL0')) == 'Y', 'right: Y not at ROW1/RIGHT_COL0')
check(ln + rn == 66, 'key count %d + %d != 66' % (ln, rn))
lsp = [v for k, v in lp.items() if v == 'Space']
check(lsp, 'left: Space missing')

# core rev B
n, pin2, comps = net(os.path.join(K, 'core-nrf52-usbc', 'core-nrf52.kicad_sch'))
def nn(ref, pin):
    return bare(pin2.get((ref, pin), ''))
check(nn('U1', '27') == 'USB_VBUS', 'core: nRF VBUS-detect not on USB_VBUS (%s)' % nn('U1', '27'))
check(nn('J1', '2') == 'USB_VBUS_IN' and nn('J1', '11') == 'USB_VBUS_IN', 'core: main USB (J1) VBUS pins not on USB_VBUS_IN')
check(nn('D59', '2') == 'USB_VBUS' and nn('D59', '1') == 'VBUS', 'core: D59 orientation/nets wrong')
check(nn('D58', '2') == 'LINK_VBUS' and nn('D58', '1') == 'VBUS', 'core: D58 orientation/nets wrong')
check(nn('D60', '1') == 'LINK_VBUS_IN' and nn('D60', '2') == 'GND', 'core: D60 TVS wrong')
check(nn('D61', '1') == 'USB_VBUS_IN' and nn('D61', '2') == 'GND', 'core: D61 TVS wrong')
for p in ('2', '11'):
    check(nn('J2', p) == 'LINK_VBUS_IN', 'core: J2 pin %s not LINK_VBUS_IN' % p)
check(nn('J2', '6') == nn('J2', '8') == 'LINK_DP', 'core: J2 D+ pins not tied')
check(nn('J2', '5') == nn('J2', '7') == 'LINK_DN', 'core: J2 D- pins not tied')
check(nn('R11', '2') == 'LINK_CC1' and nn('R11', '1') == 'GND' and comps.get('R11') == '5.1K', 'core: CC1 pull-down wrong')
check(nn('R12', '2') == 'LINK_CC2' and nn('R12', '1') == 'GND' and comps.get('R12') == '5.1K', 'core: CC2 pull-down wrong')
check({nn('R13', '1'), nn('R13', '2')} == {'P0.22', 'LINK_DP'}, 'core: R13 wrong')
check({nn('R14', '1'), nn('R14', '2')} == {'P1.00', 'LINK_DN'}, 'core: R14 wrong')
check(nn('U5', '5') in ('', ) or nn('U5', '5').startswith('unconnected'), 'core: USBLC6 VBUS pin should be unconnected (back-power path), is %s' % nn('U5', '5'))
check(nn('U5', '2') == 'GND', 'core: USBLC6 GND wrong')
check(comps.get('R13') == '4.7K' and comps.get('R14') == '4.7K', 'core: UART series resistors not 4.7k')
for r in [x for x in comps if x.endswith('?')]:
    check(False, 'core: unannotated reference %s' % r)
check(comps.get('R4') == '5.1K', 'core: TP4054 PROG resistor %s (want 5.1K ~200 mA)' % comps.get('R4'))
check(nn('R15', '1') == 'USB_VBUS' and nn('R15', '2') == 'GND', 'core: USB_VBUS bleeder missing')
check(nn('C1', '1') == 'USB_VBUS', 'core: USB_VBUS cap missing')
check(nn('C2', '1') == 'VBUS', 'core: VBUS bulk cap missing')
check(nn('C3', '1') == nn('Q1', '1') == nn('D57', '1'), 'core: LDO input cap not on LDO input (%s / %s)' % (nn('C3', '1'), nn('Q1', '1')))
check(nn('C4', '1') == 'NRF_VDD' == nn('Q1', '5'), 'core: LDO output cap wrong')
check(nn('C5', '1') == 'VBAT' == nn('U2', '3'), 'core: VBAT cap wrong')
check({nn('R16', '1'), nn('R16', '2')} == {nn('LED2', '2'), 'RGB_OUT'} and nn('TP5', '1') == 'RGB_OUT' and comps.get('R16') == '330R',
      'core: LED2 DOUT -> R16 330R -> RGB_OUT (TP5) wrong')
# review 8: XC6220 needs CIN >= 10 uF and CL >= 4.7 uF at 3.3 V; VCC_RGB decoupled on the core; charge current; Q2 threshold
check(uf(comps.get('C3')) >= 10 and nn('C3', '1') == nn('Q1', '1'), 'core: XC6220 input cap C3 %s (want >= 10 uF)' % comps.get('C3'))
check(uf(comps.get('C4')) >= 4.7 and nn('C4', '1') == nn('Q1', '5'), 'core: XC6220 output cap C4 %s (want >= 4.7 uF)' % comps.get('C4'))
check(any({nn(c, '1'), nn(c, '2')} == {'VCC_RGB', 'GND'} for c in comps if re.fullmatch(r'C\d+', c)), 'core: no capacitor on VCC_RGB')
check(comps.get('Q2') == 'AO3401A', 'core: Q2 %s (want the low-threshold AO3401A)' % comps.get('Q2'))
for c, xp in (('C6', '1'), ('C7', '2')):          # 32.768 kHz load caps (review 4); pin 1 = GND on both since review 9
    nets = {nn(c, '1'), nn(c, '2')}
    check(nets == {nn('CRYSTAL1', xp), 'GND'} and nn('CRYSTAL1', xp) not in ('', 'GND'), 'core: crystal load cap %s missing / wrong' % c)
check({nn('CRYSTAL1', '1'), nn('CRYSTAL1', '2')} == {nn('U1', '11'), nn('U1', '13')}, 'core: crystal not on XL1/XL2')
check(nn('U5', '1') == nn('U5', '6') == 'LINK_DP' and nn('U5', '3') == nn('U5', '4') == 'LINK_DN', 'core: USBLC6 I/O wrong')
vb = {r for r, p in n.get('VBUS', set()) | n.get('/VBUS', set())}
for r in ('U2', 'Q2', 'D57', 'LED3', 'R3', 'D58', 'D59', 'U3', 'C8', 'C2'):
    check(r in vb, 'core: %s not on the VBUS rail' % r)
# review 7: switched LED rail (U3 TPS2051B replaces the do-nothing Q3), main-port ESD, inrush
check('Q3' not in comps, 'core: Q3 still present')
check(nn('U3', '5') == 'VBUS' and nn('U3', '1') == 'VCC_RGB' and nn('U3', '2') == 'GND', 'core: U3 IN/OUT/GND wrong')
check(nn('U3', '4') == 'POWER_PIN' == nn('U1', '3'), 'core: U3 EN not on P0.03 (%s)' % nn('U3', '4'))
check(nn('U3', '3') == '' or nn('U3', '3').startswith('unconnected'), 'core: U3 OC should be unconnected')
check({nn('R9', '1'), nn('R9', '2')} == {'POWER_PIN', 'GND'} and comps.get('R9') == '100K', 'core: U3 EN pull-down R9 wrong (want 100k to GND)')
check(nn('J3', '3') == 'VCC_RGB' and nn('LED2', '1') == 'VCC_RGB', 'core: key-board LED supply / LED2 not on VCC_RGB')
check({r for r, p in n.get('VCC_RGB', set())} == {'U3', 'J3', 'LED2', 'C9'}, 'core: unexpected parts on VCC_RGB %s' % sorted(n.get('VCC_RGB', set())))
check(nn('U6', '1') == nn('U6', '6') == 'D+' == nn('J1', '6') == nn('J1', '8') == nn('U1', '31'), 'core: U6 D+ wrong')
check(nn('U6', '3') == nn('U6', '4') == 'D-' == nn('J1', '5') == nn('J1', '7') == nn('U1', '29'), 'core: U6 D- wrong')
check(nn('U6', '2') == 'GND' and (nn('U6', '5') == '' or nn('U6', '5').startswith('unconnected')), 'core: U6 GND / VBUS pin wrong')
# review 11: only the eFuse input caps sit on the connector side; everything else charges through the eFuse soft start
plug = sum(uf(comps[r]) for r in comps if re.fullmatch(r'C\d+', r) and {nn(r, '1'), nn(r, '2')} & {'USB_VBUS_IN', 'LINK_VBUS_IN'})
check(plug <= 10.0, 'core: %.1f uF directly on the USB-C VBUS pins (USB 2.0: <= 10 uF)' % plug)
print('core: %.1f uF directly on the USB-C VBUS pins' % plug)
# review 11: TPS25200 eFuse behind each USB-C port; nothing rated below 20 V on the connector side
ef = {'U7': ('USB_VBUS_IN', 'USB_VBUS', 'R17', '82K', 'R19', 'C10'), 'U8': ('LINK_VBUS_IN', 'LINK_VBUS', 'R18', '100K', 'R20', 'C11')}
for u, (vin, vout, rl, rv, re_, cin) in ef.items():
    check(comps.get(u) == 'TPS25200DRVR', 'core: %s is %s (want TPS25200DRVR)' % (u, comps.get(u)))
    check(nn(u, '6') == vin and nn(u, '1') == vout and nn(u, '5') == 'GND' and nn(u, '7') == 'GND', 'core: %s IN/OUT/GND wrong' % u)
    check({nn(rl, '1'), nn(rl, '2')} == {nn(u, '2'), 'GND'} and comps.get(rl) == rv, 'core: %s ILIM resistor %s wrong' % (u, rl))
    check({nn(re_, '1'), nn(re_, '2')} == {nn(u, '4'), vin} and comps.get(re_) == '300K', 'core: %s EN pull-up %s wrong' % (u, re_))
    check({nn(cin, '1'), nn(cin, '2')} == {vin, 'GND'}, 'core: %s input cap %s wrong' % (u, cin))
low_v = {'U1', 'U2', 'U3', 'U9', 'Q1', 'Q2', 'LED3', 'U5', 'U6'}       # parts with abs max <= 6 V on their supply pins
for vin in ('USB_VBUS_IN', 'LINK_VBUS_IN'):
    on = {r for r, p in n.get(vin, set()) | n.get('/' + vin, set())}
    check(not (on & low_v), 'core: low-voltage parts %s on the unprotected %s' % (sorted(on & low_v), vin))
# review 11: link 5 V source: U9 from USB_VBUS (EN tied to IN), D62 into LINK_VBUS_IN
check(nn('U9', '5') == 'USB_VBUS' == nn('U9', '4') and nn('U9', '2') == 'GND' and nn('U9', '1') == nn('D62', '2') != '', 'core: U9 link source wrong')
check(nn('D62', '1') == 'LINK_VBUS_IN', 'core: D62 cathode not on LINK_VBUS_IN')
check('CN1' not in comps, 'core: TRRS jack still present')
# FPC pin-out of the core vs original core
no, po2, pc = net(os.path.join(K, 'original', 'core-nrf52', 'core-nrf52.kicad_sch'))
for pinno in range(1, 19):
    a = bare(pin2.get(('J3', str(pinno)), 'NC')); b = bare(po2.get(('Keyboard', str(pinno)), 'NC'))
    if pinno == 3:                     # review 7: the LED supply pin is now the switched VCC_RGB (was VBUS)
        a = {'VCC_RGB': 'VBUS'}.get(a, a)
    check(a == b, 'core FPC pin %d: %s vs original %s' % (pinno, a, b))

# review 9 (layout): 32.768 kHz crystal traces short, top layer, no vias; no power/USB copper on B.Cu under the crystal
pcbtxt = open(os.path.join(K, 'core-nrf52-usbc', 'core-nrf52.kicad_pcb')).read()
segs = [(float(a), float(b_), float(c), float(d), L, nm) for a, b_, c, d, L, nm in re.findall(
    r'\(segment\s+\(start ([\d.-]+) ([\d.-]+)\)\s+\(end ([\d.-]+) ([\d.-]+)\)\s+\(width [\d.]+\)\s+\(layer "([^"]+)"\)\s+\(net "([^"]*)"\)', pcbtxt)]
vias = re.findall(r'\(via\s+\(at ([\d.-]+) ([\d.-]+)\)[^)]*\)[^()]*(?:\([^()]*\)[^()]*)*?\(net "([^"]*)"\)', pcbtxt)
for xn in ('/P0.00', '/P0.01'):
    ln_ = sum(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 for x1, y1, x2, y2, L, nm in segs if nm == xn)
    lay = {L for *_, L, nm in segs if nm == xn}
    nv = sum(1 for *_, nm in vias if nm == xn)
    check(ln_ <= 6.0 and lay <= {'F.Cu'} and nv == 0, 'core: crystal net %s is %.1f mm on %s with %d vias (want <= 6 mm, F.Cu, no vias)' % (xn, ln_, sorted(lay), nv))
    print('core: crystal net %s %.1f mm' % (xn, ln_))
cx = re.search(r'\(property "Reference" "CRYSTAL1"', pcbtxt)
fpstart = pcbtxt.rfind('(footprint ', 0, cx.start())
cxx, cxy = map(float, re.search(r'\(at ([\d.-]+) ([\d.-]+)', pcbtxt[fpstart:]).groups())
for x1, y1, x2, y2, L, nm in segs:
    if L == 'B.Cu' and nm in ('VBUS', 'USB_VBUS', 'VCC_RGB', 'LINK_VBUS', 'VBAT', 'D+', 'D-', 'USB_VBUS_IN', 'LINK_VBUS_IN', 'LINK_SRC'):
        for t in (i / 10 for i in range(11)):
            px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            if abs(px - cxx) < 2.5 and abs(py - cxy) < 2.6:
                check(False, 'core: %s on B.Cu under the 32 kHz crystal at (%.2f, %.2f)' % (nm, px, py)); break

print('left: %d keys, %d LEDs in chain; right: %d keys, %d LEDs in chain' % (ln, lleds, rn, rleds))
print('ISSUES (%d):' % len(issues))
for i in issues:
    print('  -', i)
