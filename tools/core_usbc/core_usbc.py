"""Core board rev B: replace the TRRS jack with a protected USB-C "link" port (wired split over UART).

KiCad python:  python3.11 core_usbc.py IN.kicad_pcb OUT.kicad_pcb CHOC_PRETTY KICAD_FP_DIR
 * board widened 7 mm to the right so the two USB-C receptacles are 14.2 mm apart (cable overmolds)
 * J2 USB-C (same part as the main port) on the top edge
 * CC1/CC2: 5.1k pull-downs (R11/R12) -> a charger plugged in by mistake only supplies 5 V (no PD, no sourcing)
 * LINK_DP/LINK_DN (both orientations tied) -> 1k series (R13/R14) -> P0.22 / P1.00 (UART, TX/RX swapped in firmware
   on the peripheral, so both halves use identical hardware)
 * USBLC6-2SC6 (U5) ESD clamp on LINK_DP/LINK_DN, VBUS pin open (no back-power path)
 * LINK_VBUS -> Schottky D58 -> VBUS rail; main USB VBUS (now USB_VBUS) -> Schottky D59 -> VBUS rail (diode-OR,
   no back-feed into either port); SMF5.0A TVS on both VBUS inputs (D60 link, D61 USB)
 * nRF VBUS (USB detect) now sees only the main port (USB_VBUS), so a charger on the link port never looks like a host
 * review 7: Q3 (did nothing) -> U3 TPS2051B load switch: VBUS -> VCC_RGB (key-board LEDs + LED2), enabled by P0.03,
   soft start + current limit (keeps the LED rail's capacitance off the USB inrush); U6 USBLC6 on the main USB D+/D-
 * review 11: TPS25200 eFuse behind each USB-C port (U7 main, U8 link): IN rated 20 V, OUT clamped at 5.25-5.55 V, so
   nothing downstream (nRF VBUS 5.8 V, U3/U9 6 V) sees the TVS clamp voltage. The link port can now SOURCE 5 V:
   U9 TPS2051B (USB_VBUS -> LINK_SRC, EN tied to its input: a half with USB power always feeds the link) ->
   Schottky D62 -> link connector VBUS.
   The top shoulder is 6 mm wider (x 57 -> 63) to make room.
"""
import sys, os, uuid
import pcbnew
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m25
from pcbnew import FromMM, ToMM, VECTOR2I, EDA_ANGLE, DEGREES_T

DX = 7.0           # board widening (mm)
DX2 = 6.0          # review 11: top shoulder (above the antenna edge) widened again, x 57 -> 63
XCUT = 40.0        # everything on Edge.Cuts right of this moves by DX


def V(x, y):
    return VECTOR2I(FromMM(x), FromMM(y))


def renew(fp):
    fp.ResetUuidDirect()
    for p in fp.Pads():
        p.ResetUuidDirect()
    for g in fp.GraphicalItems():
        g.ResetUuidDirect()
    for f in fp.GetFields():
        f.ResetUuidDirect()


# rev B outline (chamfered approximation of the L-shape with its 3 mm / 2 mm corner arcs, inside the real outline)
NEW_OUTLINE = [(20, 23), (23, 20), (60, 20), (63, 23), (63, 37), (61, 39), (52, 39), (50, 41), (50, 62), (47, 65), (23, 65), (20, 62)]


def in_poly(x, y, poly=NEW_OUTLINE):
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


# review 11: fan-out room below the USB-C signal pads (J1 at x=30, J2 at x=50.2) - no parts placed here
KEEP = [(27.2, 26.9, 32.8, 28.4), (47.3, 26.9, 53.1, 28.6)]   # pads 2..11 (1/12 are GND, tied to the shell)


def spot_search(b, fp, target, maxr=10.0, layer=pcbnew.F_Cu, m=0.25, half=None, tracks=True):
    """free spot on F.Cu for fp near target: clear of pads, courtyards, holes, tracks, vias and the outline"""
    import math
    bb = fp.GetBoundingBox(False)
    hx, hy = half if half else (ToMM(bb.GetWidth()) / 2, ToMM(bb.GetHeight()) / 2)
    boxes, pts, circles = (list(KEEP) if layer == pcbnew.F_Cu and not half else []), [], []
    for o in b.GetFootprints():
        if o is fp:
            continue
        for p in o.Pads():
            if p.IsOnLayer(layer) or p.HasHole():
                q = p.GetBoundingBox(); boxes.append((ToMM(q.GetLeft()), ToMM(q.GetTop()), ToMM(q.GetRight()), ToMM(q.GetBottom())))
        same_side = (o.IsFlipped() == (layer == pcbnew.B_Cu))
        if str(o.GetFPID().GetLibItemName()) == m25.NAME:      # round screw-head courtyard, both sides
            circles.append((ToMM(o.GetPosition().x), ToMM(o.GetPosition().y), 2.6))
            continue
        if same_side and not o.GetReference().startswith(('TP', 'FID')):
            q = o.GetBoundingBox(False)          # whole body (pads + graphics, no text)
            boxes.append((ToMM(q.GetLeft()), ToMM(q.GetTop()), ToMM(q.GetRight()), ToMM(q.GetBottom())))
        for g in o.GraphicalItems():
            if g.GetClass() != 'PCB_SHAPE':
                continue
            if g.GetLayer() == pcbnew.Edge_Cuts or (same_side and g.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd, pcbnew.F_Fab, pcbnew.B_Fab,
                                                                                  pcbnew.F_SilkS, pcbnew.B_SilkS, pcbnew.Dwgs_User)):
                q = g.GetBoundingBox(); boxes.append((ToMM(q.GetLeft()), ToMM(q.GetTop()), ToMM(q.GetRight()), ToMM(q.GetBottom())))
    for t in (b.GetTracks() if tracks else []):      # tracks=False: core_build.sh rips and re-routes what lies under the part
        if t.GetNetname() in ('VBUS', 'USB_VBUS', 'LINK_VBUS', 'USB_VBUS_IN', 'LINK_VBUS_IN'):
            continue                      # these nets are ripped and re-routed by core_build.sh
        if t.GetClass() == 'PCB_VIA':
            pts.append((ToMM(t.GetPosition().x), ToMM(t.GetPosition().y), 0.3))
        elif t.GetLayer() == layer:
            a, e = t.GetStart(), t.GetEnd()
            L = ToMM((e - a).EuclideanNorm()); n = max(1, int(L / 0.15))
            for k in range(n + 1):
                pts.append((ToMM(a.x + (e.x - a.x) * k // n), ToMM(a.y + (e.y - a.y) * k // n), ToMM(t.GetWidth()) / 2))
    for z in b.Zones():
        if z.GetIsRuleArea():
            q = z.GetBoundingBox(); boxes.append((ToMM(q.GetLeft()) - 0.5, ToMM(q.GetTop()) - 0.5, ToMM(q.GetRight()) + 0.5, ToMM(q.GetBottom()) + 0.5))
    ps = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(ps, False)
    if os.environ.get('SPOT_DEBUG'):
        x, y = target
        x1, y1, x2, y2 = x - hx - m, y - hy - m, x + hx + m, y + hy + m
        print('   boxes hit at target:', [bx for bx in boxes if x1 < bx[2] and x2 > bx[0] and y1 < bx[3] and y2 > bx[1]][:6])
        print('   track pts hit:', len([p for p in pts if x1 - p[2] < p[0] < x2 + p[2] and y1 - p[2] < p[1] < y2 + p[2]]))
        for cx, cy in ((x1 - 0.4, y1 - 0.4), (x2 + 0.4, y1 - 0.4), (x1 - 0.4, y2 + 0.4), (x2 + 0.4, y2 + 0.4)):
            print('   corner inside board', (round(cx, 2), round(cy, 2)), ps.Contains(V(cx, cy)) if 'ps' in dir() else '?')
    def ok(x, y):
        x1, y1, x2, y2 = x - hx - m, y - hy - m, x + hx + m, y + hy + m
        for (a, c, d, e) in boxes:
            if x1 < d and x2 > a and y1 < e and y2 > c:
                return False
        for (px, py, r) in pts:
            if x1 - r < px < x2 + r and y1 - r < py < y2 + r:
                return False
        for (cx, cy, r) in circles:
            dx = max(x1 - cx, 0, cx - x2); dy = max(y1 - cy, 0, cy - y2)
            if dx * dx + dy * dy < r * r:
                return False
        for cx, cy in ((x1 - 0.4, y1 - 0.4), (x2 + 0.4, y1 - 0.4), (x1 - 0.4, y2 + 0.4), (x2 + 0.4, y2 + 0.4)):
            if not in_poly(cx, cy):
                return False
        return True
    r = 0.0
    while r <= maxr:
        n = max(1, int(2 * math.pi * r / 0.2))
        for k in range(n):
            a = 2 * math.pi * k / n
            x, y = target[0] + r * math.cos(a), target[1] + r * math.sin(a)
            if ok(x, y):
                return (round(x, 3), round(y, 3))
        r += 0.2
    return None


def main(inp, out, choc_pretty, kicad_fp):
    b = pcbnew.LoadBoard(inp)
    nets = {}

    byname = {}
    for _code, _ni in b.GetNetsByNetcode().items():
        byname[_ni.GetNetname()] = _ni

    def net(name):
        if name is None:
            return None
        n = byname.get(name)
        if n is None:
            n = pcbnew.NETINFO_ITEM(b, name); b.Add(n); byname[name] = n
        return n

    # 1) mounting hole of the widened corner
    fp = b.FindFootprintByReference('TP1')
    p = fp.GetPosition(); fp.SetPosition(VECTOR2I(p.x + FromMM(DX + DX2), p.y))
    # M2.5 mounting holes (ISO 7380 head courtyard) instead of the original M2 - before any free-spot placement
    for ref in ('TP1', 'TP2', 'TP3', 'TP4'):
        m25.replace_hole(b, b.FindFootprintByReference(ref))
    # top-left hole: 0.5 mm left / 0.5 mm down so an M2.5 head clears the main USB-C shell tab
    h = b.FindFootprintByReference('TP2')
    h.SetPosition(VECTOR2I(h.GetPosition().x - FromMM(0.5), h.GetPosition().y + FromMM(0.5)))
    # zones: stretch anything that ended at the old right edge
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue                    # never move the antenna keep-out
        ol = z.Outline()
        for i in range(ol.TotalVertices()):
            v = ol.CVertex(i)
            if ToMM(v.x) > XCUT:
                nx = v.x + FromMM(DX)
                if ToMM(nx) >= 56.5:          # right board edge: follows the wider shoulder (clipped by the outline)
                    nx += FromMM(DX2)
                ol.SetVertex(i, VECTOR2I(nx, v.y))

    # 2) remove the TRRS jack
    cn1 = b.FindFootprintByReference('CN1')
    b.Remove(cn1)

    # 3) main USB VBUS -> USB_VBUS_IN (raw, TVS D61) -> U7 eFuse -> USB_VBUS (nRF VBUS-detect pin, D59, ...)
    usb = b.FindFootprintByReference('USB')
    for p in usb.Pads():
        if p.GetNumber() in ('2', '11'):
            p.SetNet(net('USB_VBUS_IN'))
    u1 = b.FindFootprintByReference('U1')
    for p in u1.Pads():
        if p.GetNumber() == '27':
            p.SetNet(net('USB_VBUS'))

    def trim_usbc(fp):
        """review 11: outer GND pads 1/12 0.08 mm shorter on the locating-post side (vendor pattern: 0.17 mm from the
        NPTH posts, PCBWay minimum 0.2 mm) -> 0.25 mm"""
        for p in fp.Pads():
            if p.GetNumber() in ('1', '12'):
                s, rp = p.GetSize(pcbnew.F_Cu), p.GetFPRelativePosition()
                p.SetSize(pcbnew.F_Cu, VECTOR2I(s.x, FromMM(1.019997)))
                p.SetFPRelativePosition(VECTOR2I(rp.x, FromMM(-2.415027)))
    trim_usbc(usb)

    io = pcbnew.PCB_IO_KICAD_SEXPR()
    protos = {
        'USBC': usb,
        'R': b.FindFootprintByReference('R3'),
        'SCH': b.FindFootprintByReference('D57'),
        'TVS': io.FootprintLoad(choc_pretty, 'SOD-123F_L2.8-W1.8-LS3.7-RD'),
        'SOT6': io.FootprintLoad(os.path.join(kicad_fp, 'Package_TO_SOT_SMD.pretty'), 'SOT-23-6'),
        'SOT666': io.FootprintLoad(os.path.join(kicad_fp, 'Package_TO_SOT_SMD.pretty'), 'SOT-666'),
        'SOT5': b.FindFootprintByReference('Q1'),      # EasyEDA SOT-25 (XC6220), standard SOT-23-5 pin numbering
    }
    # review 7: Q3 (AO3407 on NRF_VDD, drain POWER_OUT unconnected) did nothing. Its place takes U3, a TPS2051B
    # current-limited (0.7-1 A), soft-start (0.6 ms) high-side switch: VBUS -> VCC_RGB (key-board LEDs via J3 pin 3,
    # and LED2). EN = P0.03 (POWER_PIN) with R9 as pull-down (100k: EN leakage is up to 0.5 uA), so the LED rail is off
    # until the firmware enables it and its ~16 uF of decoupling never loads the USB port at plug-in.
    b.Remove(b.FindFootprintByReference('Q3'))
    b.FindFootprintByReference('Keyboard').FindPadByNumber('3').SetNet(net('VCC_RGB'))
    b.FindFootprintByReference('LED2').FindPadByNumber('1').SetNet(net('VCC_RGB'))
    # (ref, proto, x, y, rot, value, {pad: net}, fields)
    R0603 = {'MPN': '0603WAF5101T5E', 'LCSC': 'C23186', 'Manufacturer': 'UNI-ROYAL'}
    R1K = {'MPN': '0603WAF4701T5E', 'LCSC': 'C23162', 'Manufacturer': 'UNI-ROYAL'}   # 4.7k series (limits injection into an unpowered half)
    SCHF = {k: protos['SCH'].GetFieldText(k) for k in ('LCSC', 'MPN', 'Manufacturer', 'Datasheet') if protos['SCH'].HasField(k)}
    USBF = {k: usb.GetFieldText(k) for k in ('LCSC', 'MPN', 'Manufacturer', 'Datasheet') if usb.HasField(k)}
    TVSF = {'MPN': 'SMF5.0A', 'Manufacturer': 'Littelfuse', 'LCSC': 'C151296',
            'Datasheet': 'https://www.littelfuse.com/products/tvs-diodes/surface-mount/smf.aspx'}
    ESDF = {'MPN': 'USBLC6-2SC6', 'LCSC': 'C7519', 'Manufacturer': 'STMicroelectronics'}
    # review 7: main-port clamp U6 = USBLC6-2P6 (SOT-666: same die and pin-out as the -2SC6, the only size that fits)
    ESD6F = {'MPN': 'USBLC6-2P6', 'LCSC': 'C15999', 'Manufacturer': 'STMicroelectronics',
             'Datasheet': 'https://www.st.com/resource/en/datasheet/usblc6-2.pdf'}
    LSWF = {'MPN': 'TPS2051BDBVR', 'LCSC': 'C24593', 'Manufacturer': 'Texas Instruments',
            'Datasheet': 'https://www.ti.com/lit/ds/symlink/tps2051b.pdf'}
    J2N = {'1': 'GND', '12': 'GND', '13': 'GND', '14': 'GND', '2': 'LINK_VBUS_IN', '11': 'LINK_VBUS_IN',
           '4': 'LINK_CC1', '10': 'LINK_CC2', '6': 'LINK_DP', '8': 'LINK_DP', '5': 'LINK_DN', '7': 'LINK_DN'}
    parts = [
        ('J2', 'USBC', 30.0 + 14.2 + DX2, 24.0, 180, 'TYPE-C 16PIN 2MD(073)', J2N, USBF),
        ('R13', 'R', 39.50, 28.80, 0, '4.7K', {'1': 'P0.22', '2': 'LINK_DP'}, R1K),
        ('R14', 'R', 42.50, 28.80, 0, '4.7K', {'1': 'P1.00', '2': 'LINK_DN'}, R1K),
        ('U5', 'SOT6', 52.00 + DX2, 29.50, 0, 'USBLC6-2SC6', {'1': 'LINK_DP', '6': 'LINK_DP', '3': 'LINK_DN', '4': 'LINK_DN', '2': 'GND'}, ESDF),
        ('D60', 'TVS', 55.30 + DX2, 27.80, 90, 'SMF5.0A', {'1': 'LINK_VBUS_IN', '2': 'GND'}, TVSF),
        # U3 in Q3's place: pin 4 EN where Q3's gate was (next to R9), 5 IN, 1 OUT, 2 GND, 3 OC (open drain, unused)
        ('U3', 'SOT5', 47.72, 35.14, -90, 'TPS2051BDBVR', {'5': 'VBUS', '1': 'VCC_RGB', '2': 'GND', '4': 'POWER_PIN'}, LSWF),
    ]
    for ref, pk, x, y, rot, val, pn, fields in parts:
        back = ref.endswith(':B')
        ref = ref.split(':')[0]
        fp = pcbnew.FOOTPRINT(protos[pk])
        renew(fp)
        if fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetReference(ref); fp.SetValue(val)
        b.Add(fp)                       # attach before flipping (flip needs the board's layer set)
        if back:
            fp.Flip(VECTOR2I(0, 0), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientation(EDA_ANGLE(float(rot), DEGREES_T))
        fp.SetPosition(V(x, y))
        fp.SetFPID(pcbnew.LIB_ID('zx66', str(fp.GetFPID().GetLibItemName())))
        for p in fp.Pads():
            p.SetNet(net(pn.get(p.GetNumber())) if pn.get(p.GetNumber()) else None)
        if pk == 'TVS':
            for k in ('LCSC', 'Datasheet', 'Manufacturer', 'MPN'):
                if fp.HasField(k):
                    fp.SetField(k, '')
        for k, v in fields.items():
            fp.SetField(k, v)
        for f in fp.GetFields():
            f.SetVisible(False)
            f.SetLayer(pcbnew.F_Fab)
        fp.SetPath(pcbnew.KIID_PATH())
    trim_usbc(b.FindFootprintByReference('J2'))
    # hand-made crossover for J2's interleaved data pins (8 D+, 7 D-, 6 D+, 5 D-; pads 0.3 x 1.1 at y=26.38):
    # D+ 8<->6 loop under the connector body + via to B.Cu, D- 7<->5 loop just below the pads.
    jx = 30.0 + 14.2 + DX2
    def trk(pts, nname, layer=pcbnew.F_Cu, w=0.2):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(V(x1, y1)); t.SetEnd(V(x2, y2)); t.SetWidth(FromMM(w)); t.SetLayer(layer); t.SetNet(net(nname))
            b.Add(t)
    trk([(jx - 0.75, 26.38), (jx - 0.75, 25.2), (jx + 0.25, 25.2), (jx + 0.25, 26.38)], 'LINK_DP')
    trk([(jx - 0.75, 25.2), (jx - 1.45, 25.2)], 'LINK_DP')
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(V(jx - 1.45, 25.2)); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
    v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(net('LINK_DP'))
    b.Add(v)
    trk([(jx - 0.25, 26.38), (jx - 0.25, 27.55), (jx + 0.75, 27.55), (jx + 0.75, 26.38)], 'LINK_DN')
    trk([(jx + 0.75, 27.55), (jx + 0.75, 28.25)], 'LINK_DN')
    # review 11: the same crossover on the main port J1 (D+/D- are re-routed whole, the router cannot untangle the
    # interleaved pins on its own): the original J1 data copper is dropped first
    j1x = 30.0
    for tr in list(b.GetTracks()):
        if tr.GetNetname() in ('D+', 'D-') and all(27.5 <= ToMM(q.x) <= 32.0 and 24.5 <= ToMM(q.y) <= 28.6
                                                    for q in ((tr.GetStart(), tr.GetEnd()) if tr.GetClass() != 'PCB_VIA' else (tr.GetPosition(),))):
            b.Remove(tr)
    trk([(j1x - 0.75, 26.38), (j1x - 0.75, 25.2), (j1x + 0.25, 25.2), (j1x + 0.25, 26.38)], 'D+')
    # (no D+ via stub here as on J2: the original CC2 track runs up from pad 10 at x 28.25; the router adds its own via)
    trk([(j1x - 0.25, 26.38), (j1x - 0.25, 27.55), (j1x + 0.75, 27.55), (j1x + 0.75, 26.38)], 'D-')
    trk([(j1x + 0.75, 27.55), (j1x + 0.75, 28.25)], 'D-')
    # ---- review fixes: decoupling (none in the original design), USB_VBUS bleeder, charge current, RGB_OUT pad
    r4 = b.FindFootprintByReference('R4')
    # TP4054: I_bat = 1000 V / R_prog. Was 1k = ~1 A (out of spec); review 8: 5.1k = ~200 mA (<= 1C for >= 200 mAh cells,
    # and charging + a 250 mA RGB cap stays inside a USB 2.0 port's 500 mA)
    r4.SetValue('5.1K')
    r4.SetField('MPN', '0603WAF5101T5E'); r4.SetField('LCSC', 'C23186'); r4.SetField('Manufacturer', 'UNI-ROYAL')
    for f in r4.GetFields():
        f.SetVisible(f.GetName() == 'Reference' and f.IsVisible())
    ldo_in = b.FindFootprintByReference('Q1').FindPadByNumber('1').GetNetname()
    capfp = os.path.join(kicad_fp, 'Capacitor_SMD.pretty')
    # 10 uF: 25 V 0805 (XC6220 caps, review 8); 4.7 uF and 1 uF 0603
    CAP = {'10uF': ('C_0805_2012Metric', 'C15850', 'CL21A106KAYNNNE'), '4.7uF': ('C_0603_1608Metric', 'C19666', 'CL10A475KO8NNNC'),
           '1uF': ('C_0603_1608Metric', 'C15849', 'CL10A105KB8NNNC'), '100nF': ('C_0402_1005Metric', 'C1525', 'CL05B104KO5NNNC'),
           '20pF': ('C_0402_1005Metric', 'C1554', '0402CG200J500NT', 'FH (Guangdong Fenghua Advanced Tech)')}   # C0G 32.768 kHz load caps
    # review 4: the 32.768 kHz crystal (CL 12.5 pF) had no load capacitors. nRF52840 PS: C = 2*CL - C_pcb - C_pin
    # = 25 - ~1 - 4 = 20 pF on each of XL1 / XL2. Free the area first: the stacked Reserve_00/01 pin labels
    # (0.8 mm text at 0.635 mm pitch overlapped each other) are replaced by a pin-order legend on the bottom silkscreen.
    xn1 = b.FindFootprintByReference('CRYSTAL1').FindPadByNumber('1').GetNetname()
    xn2 = b.FindFootprintByReference('CRYSTAL1').FindPadByNumber('2').GetNetname()
    for d in list(b.GetDrawings()):
        if d.GetClass() == 'PCB_TEXT' and d.GetLayer() == pcbnew.F_SilkS and abs(ToMM(d.GetPosition().x) - 27.62) < 0.05 \
:
            b.Remove(d)
    for t in list(b.GetTracks()):          # the crystal traces are re-routed around the load caps (plan.json routes them first)
        if t.GetNetname() in (xn1, xn2):
            b.Remove(t)
    for ytop, sig in ((39.6, ('VCC', '.26', '.06', '.08', '.04', 'GND')), (49.0, ('VCC', '.12', '.07', '.15', '.17', 'GND'))):   # pin 1..6 = VCC, P0.xx, GND
        tx = pcbnew.PCB_TEXT(b); tx.SetText('\n'.join(sig)); tx.SetLayer(pcbnew.B_SilkS); tx.SetMirrored(True)
        tx.SetTextSize(V(0.8, 0.8)); tx.SetTextThickness(FromMM(0.15)); tx.SetLineSpacing(1.15)
        tx.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER); tx.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_TOP)
        tx.SetPosition(V(22.2, ytop)); b.Add(tx)
    # review 11: eFuses (TPS25200, WSON-6: 1 OUT, 2 ILIM, 3 FAULT, 4 EN, 5 GND, 6 IN, 7 pad GND). I_LIM ~ 97 V / R_ILIM:
    # U7 main port 82k ~1.2 A (both halves when the link sources), U8 link port 100k ~0.97 A. EN to IN through 300k
    # (TI: EN is zener-clamped; tie to IN with a ~300k pull-up). FAULT unused.
    EF = lambda vin, vout, en, ilim: {'6': vin, '1': vout, '4': en, '2': ilim, '5': 'GND', '7': 'GND'}
    extra = [  # ref, kind, value, nets, target(x, y)   ('@REF' = next to an already placed part)
        # link side first: they take the new shoulder (x 57-63)
        # link side: hand floor plan of the new shoulder (x 50.5-62.7, y 27-38.6). ('fix', x, y, angle[, pad, 'REF.PIN']):
        # fixed spot; with a pad given, the part is turned 180 deg if that puts the pad nearer REF.PIN
        ('U8', 'WSON', 'TPS25200DRVR', EF('LINK_VBUS_IN', 'LINK_VBUS', 'U8_EN', 'U8_ILIM'), ('fix', 55.0, 32.6, 180)),
        ('D58', 'SCH', '1N5819W', {'2': 'LINK_VBUS', '1': 'VBUS'}, ('fix', 58.7, 33.75, 0, '2', 'U8.1')),
        ('R18', 'R', '100K', {'1': 'U8_ILIM', '2': 'GND'}, ('fix', 57.75, 31.95, 0, '1', 'U8.2')),
        ('C11', 'C', '100nF', {'1': 'LINK_VBUS_IN', '2': 'GND'}, ('fix', 52.65, 33.45, 0, '1', 'U8.6')),
        ('R20', 'R', '300K', {'1': 'U8_EN', '2': 'LINK_VBUS_IN'}, ('fix', 52.45, 31.75, 0, '1', 'U8.4')),
        ('R11', 'R', '5.1K', {'1': 'GND', '2': 'LINK_CC1'}, ('fix', 51.45, 29.75, 90, '2', 'J2.4')),
        ('R12', 'R', '5.1K', {'1': 'GND', '2': 'LINK_CC2'}, ('fix', 48.45, 29.75, 90, '2', 'J2.10')),
        ('U9', 'SOT5', 'TPS2051BDBVR', {'5': 'USB_VBUS', '1': 'LINK_SRC', '2': 'GND', '4': 'USB_VBUS'}, ('fix', 58.6, 36.75, 0)),
        ('D62', 'SCH', '1N5819W', {'2': 'LINK_SRC', '1': 'LINK_VBUS_IN'}, ('fix', 54.3, 36.9, 0, '2', 'U9.1')),
        # main-port TVS and data clamp before U7: both must sit at J1
        ('D61', 'TVS', 'SMF5.0A', {'1': 'USB_VBUS_IN', '2': 'GND'}, ((32.6, 29.2), (26.0, 29.5), (24.0, 30.0), (36.0, 26.5), (53.5, 36.0))),
        # review 7: ESD clamp on the main USB data pair (the original had none); VBUS pin open like U5
        ('U6', 'SOT666', 'USBLC6-2P6', {'1': 'D+', '6': 'D+', '3': 'D-', '4': 'D-', '2': 'GND'},
         ((33.2, 29.8), (33.0, 31.2), (34.0, 30.8), (27.0, 29.0))),     # left of the original D+/D- B.Cu runs (x 35.9-36.3): room for its GND via
        # review 8: XC6220 phase compensation needs CIN 10 uF + CL 4.7 uF at 3.3 V (Torex table) - 1 uF was out of spec
        # 10 uF = 25 V X5R 0805 (C15850, as on the key boards): little DC-bias loss at 3.3-4.6 V
        ('C3', 'C', '10uF', {'1': ldo_in, '2': 'GND'}, ('fix', 41.726, 31.915, 0, '2', 'Q1.2')),   # LDO caps before U7: at Q1; GND pad over Q1's GND pin
        ('C4', 'C', '10uF', {'1': 'NRF_VDD', '2': 'GND'}, ((42.6, 37.0), (46.0, 29.6))),
        # main port, hand floor plan between the connectors, power flowing left to right: J1 -> U7 -> D59 -> VBUS
        ('U7', 'WSON', 'TPS25200DRVR', EF('USB_VBUS_IN', 'USB_VBUS', 'U7_EN', 'U7_ILIM'), ('fix', 40.7, 24.0, 180)),
        ('D59', 'SCH', '1N5819W', {'2': 'USB_VBUS', '1': 'VBUS'}, ('fix', 44.0, 23.4, 90, '2', 'U7.1')),
        ('R17', 'R', '82K', {'1': 'U7_ILIM', '2': 'GND'}, ('fix', 42.65, 22.55, 90, '1', 'U7.2')),
        ('R19', 'R', '300K', {'1': 'U7_EN', '2': 'USB_VBUS_IN'}, ('fix', 38.35, 22.95, 90, '1', 'U7.4')),
        ('C10', 'C', '100nF', {'1': 'USB_VBUS_IN', '2': 'GND'}, ('fix', 38.35, 25.35, 0, '1', 'U7.6')),
        ('C1', 'C', '4.7uF', {'1': 'USB_VBUS', '2': 'GND'}, ((46.8, 31.6), (45.0, 31.8))),     # USB_VBUS bulk, right of U7 (its OUT side)
        ('R15', 'R', '100K', {'1': 'USB_VBUS', '2': 'GND'}, (35.0, 26.5)),
        ('C5', 'C', '1uF', {'1': 'VBAT', '2': 'GND'}, (33.8, 32.4)),
        # review 7: 4.7 uF (was 10 uF) - with the LED rail switched, VBUS now carries C1 + C2 + C8 = 9.5 uF (USB 2.0: <= 10 uF)
        ('C2', 'C', '4.7uF', {'1': 'VBUS', '2': 'GND'}, ((53.0, 36.0), (51.0, 37.5), (33.8, 37.0))),
        ('TP5', 'PAD', 'RGB_OUT', {'1': 'RGB_OUT'}, (24.0, 55.0)),
        ('C6', 'C', '20pF', {'1': 'GND', '2': xn1}, (29.3, 44.28)),     # between the Reserve_00 fan-out and crystal pad 1;
                                                                         # GND pad faces Reserve_00 GND, XL1 pad faces the module
        # review 9: C7 sat on the crystal-pad-2 -> XL2 diagonal and pushed P0.01 into a 56 mm detour; it now sits in the
        # free band left of the crystal (between the Reserve connectors), XL2 pad facing the crystal
        ('C7', 'C', '20pF', {'1': 'GND', '2': xn2}, (27.0, 47.3)),
        ('C8', 'C', '100nF', {'1': 'VBUS', '2': 'GND'}, ((49.9, 37.4), (50.2, 34.5), (46.0, 32.6))),    # U3 input bypass (TI: 10-100 nF at IN)
        # review 8: VCC_RGB had no capacitor on the core (TI: 10-100 nF at OUT; WS2812: 100 nF per LED) - at LED2 VDD
        ('C9', 'C', '100nF', {'1': 'VCC_RGB', '2': 'GND'}, ((29.8, 56.9), (30.6, 57.2))),
        # review 8: 330R series resistor at LED2 DOUT (damps the flying wire to the key board; WS2812/SK6812 app note)
        ('R16', 'R330', '330R', {'1': 'LED2_DOUT', '2': 'RGB_OUT'}, ((27.0, 56.8), (26.4, 56.6))),
    ]
    led2 = b.FindFootprintByReference('LED2')
    led2.FindPadByNumber('2').SetNet(net('LED2_DOUT'))           # -> R16 330R -> RGB_OUT (TP5)
    for ref, kind, val, pn, tgt in extra:
        if kind == 'C':
            fp = io.FootprintLoad(capfp, CAP[val][0]); fp.SetFPID(pcbnew.LIB_ID('zx66', CAP[val][0]))
            flds = {'LCSC': CAP[val][1], 'MPN': CAP[val][2], 'Manufacturer': CAP[val][3] if len(CAP[val]) > 3 else 'Samsung Electro-Mechanics'}
        elif kind == 'TVS':
            fp = pcbnew.FOOTPRINT(protos['TVS']); renew(fp)
            for k in ('LCSC', 'Datasheet', 'Manufacturer', 'MPN'):
                if fp.HasField(k):
                    fp.SetField(k, '')
            fp.SetFPID(pcbnew.LIB_ID('zx66', str(fp.GetFPID().GetLibItemName())))
            flds = TVSF
        elif kind == 'SOT666':
            fp = pcbnew.FOOTPRINT(protos['SOT666']); renew(fp)
            fp.SetFPID(pcbnew.LIB_ID('zx66', 'SOT-666'))
            flds = ESD6F
        elif kind == 'R330':
            fp = io.FootprintLoad(os.path.join(kicad_fp, 'Resistor_SMD.pretty'), 'R_0402_1005Metric')
            fp.SetFPID(pcbnew.LIB_ID('zx66', 'R_0402_1005Metric'))
            flds = {'LCSC': 'C25104', 'MPN': '0402WGF3300TCE', 'Manufacturer': 'UNI-ROYAL(Uniroyal Elec)'}
        elif kind == 'R':
            fp = pcbnew.FOOTPRINT(protos['R']); renew(fp)
            lc, mpn = {'100K': ('C25803', '0603WAF1003T5E'), '82K': ('C23254', '0603WAF8202T5E'), '300K': ('C23024', '0603WAF3003T5E'),
                       '5.1K': ('C23186', '0603WAF5101T5E')}[val]
            flds = {'LCSC': lc, 'MPN': mpn, 'Manufacturer': 'UNI-ROYAL'}
        elif kind == 'WSON':
            fp = io.FootprintLoad(os.path.join(kicad_fp, 'Package_SON.pretty'), 'WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm')
            fp.SetFPID(pcbnew.LIB_ID('zx66', 'WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm'))
            flds = {'LCSC': 'C128401', 'MPN': 'TPS25200DRVR', 'Manufacturer': 'Texas Instruments',
                    'Datasheet': 'https://www.ti.com/lit/ds/symlink/tps25200.pdf'}
        elif kind == 'SOT5':
            fp = pcbnew.FOOTPRINT(protos['SOT5']); renew(fp)
            fp.SetFPID(pcbnew.LIB_ID('zx66', str(fp.GetFPID().GetLibItemName())))
            flds = LSWF
        elif kind == 'SCH':
            fp = pcbnew.FOOTPRINT(protos['SCH']); renew(fp)
            fp.SetFPID(pcbnew.LIB_ID('zx66', str(fp.GetFPID().GetLibItemName())))
            flds = SCHF
        else:
            fp = io.FootprintLoad(os.path.join(kicad_fp, 'TestPoint.pretty'), 'TestPoint_Pad_2.0x2.0mm')
            fp.SetFPID(pcbnew.LIB_ID('zx66', 'TestPoint_Pad_2.0x2.0mm'))
            flds = {}
        b.Add(fp)
        if fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetReference(ref); fp.SetValue(val); fp.SetOrientationDegrees(0)
        bb = fp.GetBoundingBox(False)
        lay = pcbnew.B_Cu if kind == 'PAD' else pcbnew.F_Cu
        if lay == pcbnew.B_Cu:
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        spot = None
        if isinstance(tgt, tuple) and tgt and tgt[0] == 'fix':
            fp.SetOrientationDegrees(tgt[3]); fp.SetPosition(V(tgt[1], tgt[2]))
            for p in fp.Pads():
                p.SetNet(net(pn.get(p.GetNumber())) if pn.get(p.GetNumber()) else None)
            if len(tgt) > 4:
                aref, apin = tgt[5].split('.')
                goal = b.FindFootprintByReference(aref).FindPadByNumber(apin).GetPosition()
                d0 = (fp.FindPadByNumber(tgt[4]).GetPosition() - goal).EuclideanNorm()
                fp.SetOrientationDegrees(tgt[3] + 180)
                if (fp.FindPadByNumber(tgt[4]).GetPosition() - goal).EuclideanNorm() > d0:
                    fp.SetOrientationDegrees(tgt[3])
            spot = (tgt[1], tgt[2])
        elif isinstance(tgt, str):                       # '@REF' next to that part, '@REF.PIN' just outside that pin
            aref, _, apin = tgt[1:].partition('.')
            anc = b.FindFootprintByReference(aref)
            if anc is None:                                                # (SPOT_SOFT debug run: anchor skipped)
                b.Remove(fp); continue
            c = anc.GetPosition()
            if apin:
                pp = anc.FindPadByNumber(apin).GetPosition()
                dx, dy = ToMM(pp.x - c.x), ToMM(pp.y - c.y)
                L = max((dx * dx + dy * dy) ** 0.5, 1e-6)
                tgt = (ToMM(pp.x) + 1.9 * dx / L, ToMM(pp.y) + 1.9 * dy / L)
            else:
                tgt = (ToMM(c.x), ToMM(c.y))
        # U7/U8 turned 180 deg: IN (pin 6) faces the connector side, OUT (pin 1) the rail side
        for ang in (() if spot else {'C6': (0,), 'C7': (0,), 'U7': (180, 90), 'U8': (180, 0)}.get(ref, (0, 90))):          # try the part turned 90 deg as well
            fp.SetOrientationDegrees(ang)
            for t1 in (tgt if isinstance(tgt[0], tuple) else (tgt,)):      # one target or a list of fallbacks
                if ref in ('C6', 'C7'):                                    # load caps: right at the crystal or not at all
                    spot = spot_search(b, fp, t1, maxr=1.2, layer=lay, m=0.15)
                else:                                                      # U6 / C8 must stay near their nets
                    spot = spot_search(b, fp, t1, maxr={'U6': 4.0, 'C8': 2.5, 'C9': 2.0, 'R16': 2.0, 'U7': 6.0, 'U8': 6.0, 'U9': 8.0, 'D61': 6.0, 'C3': 4.0, 'C4': 9.0}.get(ref, 16.0),
                                       layer=lay, tracks=(ref not in ('U6', 'C9', 'R16', 'U7', 'C10', 'R17', 'R19', 'D61', 'C3', 'C4', 'C5')))
                if spot:
                    break
            if spot:
                break
        if spot and isinstance(tgt, tuple) and tgt and tgt[0] == 'fix':
            pass
        elif not spot:
            # debug: report what blocks the target area
            print('  no room for', ref, 'near', tgt)
        if not spot and os.environ.get('SPOT_SOFT'):
            b.Remove(fp); continue
        assert spot, ('no room for', ref)
        fp.SetPosition(V(*spot))
        for p in fp.Pads():
            p.SetNet(net(pn.get(p.GetNumber())) if pn.get(p.GetNumber()) else None)
        for k, v in flds.items():
            fp.SetField(k, v)
        for f in fp.GetFields():
            f.SetVisible(False); f.SetLayer(pcbnew.F_Fab)
        if kind == 'PAD':
            fp.SetAttributes(pcbnew.FP_SMD | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
            tx = pcbnew.PCB_TEXT(b); tx.SetText('RGB_OUT'); tx.SetLayer(pcbnew.B_SilkS); tx.SetMirrored(True)
            tx.SetTextSize(V(0.8, 0.8)); tx.SetTextThickness(FromMM(0.15)); tx.SetPosition(V(spot[0], spot[1] - 2.3)); b.Add(tx)
        fp.SetPath(pcbnew.KIID_PATH())
        print('  placed', ref, val, 'at', spot)
    # BOM review: part data for the original parts (several had none / invalid numbers)
    UR = 'UNI-ROYAL(Uniroyal Elec)'
    BOMD = {   # ref: (value, LCSC, MPN, manufacturer)
        'R1': ('5.1K', 'C23186', '0603WAF5101T5E', UR), 'R2': ('5.1K', 'C23186', '0603WAF5101T5E', UR),
        'R3': ('100K', 'C25803', '0603WAF1003T5E', UR),
        'R5': ('2.4K', 'C22940', '0603WAF2401T5E', UR),            # was 2.5K (not a standard value); charge LED ~1 mA
        'R7': ('820K', 'C141684', 'RC0603FR-07820KL', 'YAGEO'),     # battery divider (UNI-ROYAL 820K out of stock)
        'R8': ('2M', 'C22976', '0603WAF2004T5E', UR),
        'R9': ('100K', 'C25803', '0603WAF1003T5E', UR),          # review 7: U3 EN pull-down (was Q3's 2M gate resistor)
        'R10': ('1K', 'C21190', '0603WAF1001T5E', UR),
        # review 8: AO3401A (VGS(th) -0.5..-1.3 V, RDS(on) specified at -2.5 V) - the AO3407's -1..-3 V threshold left it
        # barely on at LiPo voltages (body diode carrying the load)
        'Q2': ('AO3401A', 'C15127', 'AO3401A', 'Alpha & Omega Semicon'),
        'LED1': ('KT-0603R', 'C2286', 'KT-0603R', 'Hubei KENTO Elec'),          # red 0603 (was an invalid LCSC no.)
        'VBus_LED': ('KT-0603R', 'C2286', 'KT-0603R', 'Hubei KENTO Elec'),
        'LED2': ('WS2812B-B-V6', 'C52941391', 'WS2812B-B-V6', 'Worldsemi'),     # WS2812E is out of stock; same 5050-4 pin-out
        'H2': ('PZ254V-11-04P', 'C492403', 'PZ254V-11-04P', 'XFCN'),
        'D60': ('SMF5.0A', 'C151296', 'SMF5.0A', 'Littelfuse'), 'D61': ('SMF5.0A', 'C151296', 'SMF5.0A', 'Littelfuse'),
    }
    for ref, (val, lcsc, mpn, mfr) in BOMD.items():
        fp = b.FindFootprintByReference(ref)
        fp.SetValue(val)
        for k, v in (('LCSC', lcsc), ('MPN', mpn), ('Manufacturer', mfr)):
            fp.SetField(k, v)
        for fl in fp.GetFields():
            if fl.GetName() in ('LCSC', 'MPN', 'Manufacturer'):
                fl.SetVisible(False)

    # review 5: the SWD header H2 sits under the E73 module (programming pads, reached from the bottom with pogo pins
    # or a header soldered from below) - not an assembly part; tent its top side so nothing is exposed under the module
    h2 = b.FindFootprintByReference('H2')
    h2.SetAttributes(h2.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    for p in h2.Pads():
        ls = p.GetLayerSet(); ls.RemoveLayer(pcbnew.F_Mask); p.SetLayerSet(ls)

    for z in b.Zones():
        if z.GetIsRuleArea():
            z.SetDoNotAllowVias(True)
    fidproto = io.FootprintLoad(os.path.join(kicad_fp, 'Fiducial.pretty'), 'Fiducial_0.75mm_Mask1.5mm')
    for i, tgs in enumerate((((22.5, 33.0), (22.0, 24.0), (21.5, 41.0)),
                             ((44.0, 63.0), (47.5, 62.0), (30.0, 63.0)),
                             ((55.5, 23.5), (56.0, 36.5), (49.0, 24.0), (24.0, 63.0)))):
        f = pcbnew.FOOTPRINT(fidproto); b.Add(f)
        f.SetFPID(pcbnew.LIB_ID('zx66', 'Fiducial_0.75mm_Mask1.5mm'))
        f.SetReference('FID%d' % (i + 1)); f.SetValue('Fiducial')
        spot = None
        for tg in tgs:
            spot = spot_search(b, f, tg, maxr=25.0, m=0.65, half=(0.375, 0.375))   # pad + its 0.475 mm clearance   # fiducial pads carry a large local clearance
            if spot:
                break
        assert spot, 'no room for fiducial %d' % (i + 1)
        f.SetPosition(V(*spot))
        f.SetAttributes(pcbnew.FP_SMD | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_BOARD_ONLY)
        for fl in f.GetFields():
            fl.SetVisible(False)
        print('  placed', f.GetReference(), 'at', spot)
    t = pcbnew.PCB_TEXT(b)
    t.SetText('LINK'); t.SetLayer(pcbnew.F_SilkS); t.SetTextSize(V(1.0, 1.0)); t.SetTextThickness(FromMM(0.15))
    t.SetPosition(V(44.2 + DX2, 21.2))
    b.Add(t)
    t = pcbnew.PCB_TEXT(b)
    t.SetText('USB'); t.SetLayer(pcbnew.F_SilkS); t.SetTextSize(V(1.0, 1.0)); t.SetTextThickness(FromMM(0.15))
    t.SetPosition(V(30.0, 21.2))
    b.Add(t)
    # review 7/8: GND via under each ESD clamp (U6 SOT-666: 1.2 mm between the pad rows; U5 SOT-23-6: 0.95 mm, via
    # clears the pads by 0.175 mm) with a stub from pin 2 - the data traces hug the outer pins and could leave pin 2
    # on an isolated sliver of fill
    for ref in ('U5', 'U6'):
        e = b.FindFootprintByReference(ref)
        c, p2 = e.GetPosition(), e.FindPadByNumber('2').GetPosition()
        trk([(ToMM(p2.x), ToMM(p2.y)), (ToMM(c.x), ToMM(c.y))], 'GND', w=0.25)
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(c); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
        v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(net('GND'))
        b.Add(v)
    # review 11: GND via under the XC6220 body (between its pin rows, 1.7 mm apart) with a stub from pin 2: the
    # VIN-CE tie (pins 1 and 3, either side of GND) otherwise closes over pin 2 and leaves it on a fill island
    q1 = b.FindFootprintByReference('Q1')
    c, p2 = q1.GetPosition(), q1.FindPadByNumber('2').GetPosition()
    trk([(ToMM(p2.x), ToMM(p2.y)), (ToMM(c.x), ToMM(c.y))], 'GND', w=0.25)
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(c); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
    v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(net('GND'))
    b.Add(v)
    # review 11: fan-out stubs on the eFuses' 0.65 mm-pitch WSON pins (the grid router reaches them but ends off the
    # pad), GND pin 5 joined to the thermal pad, and a GND via in the thermal pad (TI: solder it to GND)
    for ref in ('U7', 'U8'):
        e = b.FindFootprintByReference(ref)
        c = e.GetPosition(); cx, cy = ToMM(c.x), ToMM(c.y)
        for pn in ('1', '2', '4', '6'):
            pp = e.FindPadByNumber(pn).GetPosition(); px, py = ToMM(pp.x), ToMM(pp.y)
            dx, dy = px - cx, py - cy
            ux, uy = (1 if dx > 0 else -1, 0) if abs(dx) >= abs(dy) else (0, 1 if dy > 0 else -1)
            trk([(px, py), (px + 0.55 * ux, py + 0.55 * uy)], e.FindPadByNumber(pn).GetNetname(), w=0.25)
        p5 = e.FindPadByNumber('5').GetPosition()
        trk([(ToMM(p5.x), ToMM(p5.y)), (cx, cy)], 'GND', w=0.25)
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(c); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
        v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(net('GND'))
        b.Add(v)
    # review 8: tie J1's GND signal pads (1, 12) to the plated shell tab next to them (keeps the pads off isolated
    # fill slivers between the VBUS / CC pads)
    usbj = b.FindFootprintByReference('USB')
    for sig, tab in (('1', '13'), ('12', '14')):
        sp = usbj.FindPadByNumber(sig).GetPosition()
        front = max([p.GetPosition() for p in usbj.Pads() if p.GetNumber() == tab], key=lambda q: q.y)
        trk([(ToMM(sp.x), ToMM(sp.y)), (ToMM(front.x), ToMM(front.y))], 'GND', w=0.25)
    gnd = net('GND')
    for (x, y) in ():
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(V(x, y)); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
        v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(gnd)
        b.Add(v)
    # outline last (swig board lists get unreliable after Remove)
    # widen the top of the board only (L-shape): the E73 chip antenna keeps its original board edge (x=50)
    for d in list(b.GetDrawings()):
        if d.GetLayer() == pcbnew.Edge_Cuts and d.GetClass() == 'PCB_SHAPE':
            b.Remove(d)
    import math
    def eline(a, c):
        sh = pcbnew.PCB_SHAPE(b); sh.SetShape(pcbnew.SHAPE_T_SEGMENT)
        sh.SetStart(V(*a)); sh.SetEnd(V(*c)); sh.SetLayer(pcbnew.Edge_Cuts); sh.SetWidth(FromMM(0.1)); b.Add(sh)
    def earc(a, m, c):
        sh = pcbnew.PCB_SHAPE(b); sh.SetShape(pcbnew.SHAPE_T_ARC)
        sh.SetArcGeometry(V(*a), V(*m), V(*c)); sh.SetLayer(pcbnew.Edge_Cuts); sh.SetWidth(FromMM(0.1)); b.Add(sh)
    r2 = math.sqrt(0.5)
    W = 50.0 + DX + DX2
    eline((23, 20), (W - 3, 20))
    earc((W - 3, 20), (W - 3 + 3 * r2, 23 - 3 * r2), (W, 23))
    eline((W, 23), (W, 37))
    earc((W, 37), (W - 2 + 2 * r2, 37 + 2 * r2), (W - 2, 39))
    eline((W - 2, 39), (52, 39))
    earc((52, 39), (52 - 2 * r2, 41 - 2 * r2), (50, 41))
    eline((50, 41), (50, 62))
    earc((50, 62), (47 + 3 * r2, 62 + 3 * r2), (47, 65))
    eline((47, 65), (23, 65))
    earc((23, 65), (23 - 3 * r2, 62 + 3 * r2), (20, 62))
    eline((20, 62), (20, 23))
    earc((20, 23), (23 - 3 * r2, 23 - 3 * r2), (23, 20))
    b.Save(out)
    print('core rev B placed ->', out)


if __name__ == '__main__':
    main(*sys.argv[1:5])
