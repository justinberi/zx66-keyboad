"""Core bar PCB: place the core rev B parts as a long, thin bar (all parts on the back, B.Cu: the side the key
sockets, diodes and LEDs are on, so the whole half is assembled from one side).

KiCad python:  python3.11 corebar_pcb.py CORE.kicad_pcb CORE-BAR.net OUT.kicad_pcb ZX66CORE_PRETTY

Bar coordinates: origin = top-left corner of the bar, x to the right, y down (the top edge is a board edge);
the bar is placed at (BX, BY) on the page.  Layout seen from the top, left to right:
  main USB-C (J101) + eFuse/ESD/TVS | link USB-C (J102) + eFuse/ESD/TVS | E73 module (antenna at the top edge; SWD
  test pads on the top side over it) | crystal, charger, LDO, LED switch, LEDs, reset, battery connector, power switch
MIRROR = True mirrors the finished bar about its vertical centre line, which puts every part on the top side with the
same pin geometry (the SWD pads go to the back); tried and not used: the zx66 halves keep single-sided assembly.
Interface: one via per interface net on a line just above the bar's bottom edge (IFACE below); a key layout
only has to route to these vias.
"""
import sys, os, re, json, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'zx66gen'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'epru2kicad'))
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
import netcmp
from corebar_sch import RENAME      # EasyEDA holdovers fixed (Q101 -> U110, U104 -> SW102, CRYSTAL101 -> Y101 ...)

BX, BY = 20.0, 20.0          # page position of the bar origin
L, H = 92.0, 22.0            # bar size
VIA_Y = 21.2                 # interface via line (bar coordinates)
MIRROR = False              # True: finished bar mirrored onto the top side (see the docstring)
REMOVE = {'J3', 'Reserve_00', 'Reserve_01', 'H2', 'TP5', 'TP1', 'TP2', 'TP3', 'TP4', 'FID1', 'FID2', 'FID3'}

# ref (new) -> (x, y, angle) in bar coordinates, every part on B.Cu; angle = orientation seen from the top
PLACE = {
    # main USB-C + input protection
    'J101': (8.0, 4.0, 0), 'R101': (1.5, 10.4, 90), 'R102': (3.2, 10.4, 90), 'U106': (6.6, 10.6, 0),
    'D105': (13.8, 10.6, 90), 'U107': (8.4, 14.6, 180), 'C110': (2.0, 14.8, 90), 'R119': (4.4, 14.8, 90),
    'R117': (11.4, 14.6, 0), 'D103': (8.0, 18.0, 0), 'C101': (13.2, 18.0, 0), 'R115': (2.6, 18.0, 0),
    'U109': (14.8, 14.8, 90),
    # link USB-C + protection + 5 V source
    'J102': (24.0, 4.0, 0), 'R111': (17.6, 10.4, 90), 'R112': (19.3, 10.4, 90), 'U105': (23.2, 10.6, 0),
    'D104': (29.6, 10.6, 90), 'U108': (24.4, 14.6, 180), 'C111': (18.6, 14.8, 90), 'R120': (20.6, 14.8, 90),
    'R118': (27.4, 14.6, 0), 'D102': (24.0, 18.0, 0), 'D106': (18.6, 18.0, 0), 'R113': (28.4, 18.0, 0),
    'R114': (30.0, 15.6, 90),
    # module (antenna up); the SWD test pads (TP101-104) sit on the other side of the board, over the module
    'U101': (41.5, 10.96, 0),
    # crystal right under pins 11/13 (module bottom-right corner), load caps at its ends
    'Y101': (45.8, 20.1, 180), 'C106': (48.6, 20.1, 90), 'C107': (43.0, 20.1, 90),
    # battery divider, charger, LED switch
    'R107': (50.6, 3.2, 90), 'R106': (52.3, 3.2, 90), 'R108': (54.0, 3.2, 90),
    'U102': (54.4, 8.0, 0), 'R104': (51.6, 7.6, 270), 'C105': (54.4, 13.4, 0),
    'U103': (56.4, 16.4, 0), 'R109': (59.4, 16.9, 90), 'C108': (60.9, 16.9, 90), 'C109': (62.2, 16.9, 90),
    'R103': (57.4, 3.2, 90),
    'Q102': (59.8, 8.0, 0), 'D101': (59.8, 11.6, 0), 'C102': (59.8, 13.9, 0),
    'U110': (65.4, 8.0, 0), 'C103': (65.4, 11.6, 0), 'C104': (65.4, 14.2, 0),
    'SW102': (66.0, 17.4, 0),
    'LED103': (69.4, 3.0, 0), 'R105': (69.4, 5.0, 0), 'LED101': (73.4, 3.0, 0), 'R110': (73.4, 5.0, 0),
    'LED102': (72.0, 10.0, 0), 'R116': (69.6, 14.0, 90),     # WS2812B-B-V6 (5050)
    'TP101': (43.2, 5.8, 0), 'TP102': (43.2, 8.6, 0), 'TP103': (46.0, 5.8, 0), 'TP104': (46.0, 8.6, 0),
    'J103': (81.5, 13.5, 0), 'SW101': (88.6, 10.0, 90),
}
# interface vias (bar coordinates, all on VIA_Y): net -> x.  Left of the module bottom: the pins on the module's
# left side; under the module: its bottom pins (COL6/COL7, spare GPIOs P0.04/P0.06/P0.08); right of the crystal:
# the pins on the module's right side, then the power / LED nets.
IFACE = {'ROW0': 32.0, 'ROW1': 33.0, 'ROW2': 34.0, 'ROW3': 35.0, 'COL1': 36.0,
         'P0.04': 39.0, 'COL7': 40.0, 'P0.08': 41.0, 'COL6': 42.0,
         'COL5': 53.5, 'COL4': 54.5, 'COL3': 55.5, 'ROW4': 56.5, 'COL0': 57.5, 'COL2': 58.5,
         'VCC33': 59.6, 'RGB_OUT': 60.7, 'VCC_RGB': 61.9}
BIG_VIA = {'VCC_RGB'}
KEEPOUT = (34.0, -0.5, 49.0, 3.1)      # E73 chip antenna: no copper on either layer (as on the core board)
WIDTH = {'/core/USB_VBUS_IN': 0.5, '/core/LINK_VBUS_IN': 0.5, '/core/USB_VBUS': 0.5, '/core/LINK_VBUS': 0.5,
         '/core/LINK_SRC': 0.5, '/core/VBUS': 0.5, 'VCC_RGB': 0.5, '/core/LDO_IN': 0.4, '/core/VBAT': 0.4}
FIRST = ['/core/P0.00', '/core/P0.01',
         # module pins that can only escape one way (inner row: via under the module; SWD: out to the left, then
         # over the module on the top side to its test pads) and the LED-switch enable, before anything boxes them in
         '/core/P0.20', '/core/P0.22', '/core/P1.00', '/core/SWD', '/core/SWC', '/core/P0.03',
         '/core/BATTERY_PIN', '/core/VBAT_DIV', '/core/LED_R',
         # the interface pins: long and boxed in by everything else
         'P0.04', 'P0.08', 'COL7', 'COL6', 'ROW4', 'COL3', 'COL4', 'COL5', 'COL0', 'COL2',
         'COL1', 'ROW3', 'ROW2', 'ROW1', 'ROW0',
         '/core/D+', '/core/D-', '/core/LINK_DP', '/core/LINK_DN',
         '/core/USB_VBUS_IN', '/core/LINK_VBUS_IN', '/core/USB_VBUS', '/core/LINK_VBUS', '/core/LINK_SRC', '/core/VBUS',
         '/core/LDO_IN', '/core/VBAT', 'VCC33', 'VCC_RGB', 'RGB_OUT']


def V(x, y):
    return VECTOR2I(FromMM(BX + x), FromMM(BY + y))


def comp_paths(netfile):
    """ref -> KIID path (sheet tstamps + symbol tstamp) from a KiCad s-expression netlist"""
    tree = netcmp.sexp_parse(open(netfile, encoding='utf-8').read())
    out = {}
    for node in tree:
        if isinstance(node, list) and node and node[0] == 'components':
            for c in node[1:]:
                d = {x[0]: x for x in c if isinstance(x, list)}
                ref = d['ref'][1]
                sp = [x for x in d['sheetpath'] if isinstance(x, list) and x[0] == 'tstamps'][0][1]
                ts = d['tstamps'][1]
                out[ref] = sp + ts
    return out


def main(core_pcb, netfile, out, pretty):
    src = pcbnew.LoadBoard(core_pcb)
    b = pcbnew.BOARD()
    refmap = {}
    for fp in src.GetFootprints():
        r = fp.GetReference()
        if r in REMOVE:
            continue
        m = re.match(r'([A-Za-z_]+)(\d+)$', r)
        refmap[r] = RENAME.get('%s%d' % (m.group(1), int(m.group(2)) + 100), '%s%d' % (m.group(1), int(m.group(2)) + 100))
        nf = pcbnew.FOOTPRINT(fp)
        b.Add(nf)
        for p in nf.Pads():
            p.SetNetCode(0)
    io = pcbnew.PCB_IO_KICAD_SEXPR()

    def swap_fp(fp, name):
        new = io.FootprintLoad(pretty, name)
        new.SetReference(fp.GetReference()); new.SetValue(fp.GetValue())
        for f in fp.GetFields():
            if f.GetName() not in ('Reference', 'Value', 'Footprint'):
                new.SetField(f.GetName(), f.GetText())
                nf = new.GetField(f.GetName())
                if nf:
                    nf.SetVisible(False)
        new.SetFPIDAsString('zx66core:' + name)
        new.Reference().SetVisible(fp.Reference().IsVisible())
        b.Remove(fp); b.Add(new)
        return new

    for fp in list(b.GetFootprints()):
        fp.SetReference(refmap[fp.GetReference()])
        fp.SetParent(b)
        for m in fp.Models():           # the shared library sits one level up in choc-v2-integrated/
            m.m_Filename = m.m_Filename.replace('${KIPRJMOD}/lib/3d/', '${KIPRJMOD}/../lib/3d/')
        fp.SetFPIDAsString('zx66core:' + str(fp.GetFPID().GetLibItemName()))
    swap_fp(b.FindFootprintByReference('U106'), 'SOT-23-6')
    u6 = b.FindFootprintByReference('U106')
    u6.SetValue('USBLC6-2SC6')
    for k, v in dict(LCSC='C7519', MPN='USBLC6-2SC6', Manufacturer='STMicroelectronics').items():
        u6.SetField(k, v)
    r7 = b.FindFootprintByReference('R107')
    r7.SetValue('510K')
    for k, v in dict(LCSC='C23192', MPN='0603WAF5103T5E', Manufacturer='UNI-ROYAL(Uniroyal Elec)').items():
        r7.SetField(k, v)
    r21 = pcbnew.FOOTPRINT(r7)
    r21.SetReference('R106'); r21.SetValue('300K')
    for k, v in dict(LCSC='C23024', MPN='0603WAF3003T5E').items():
        r21.SetField(k, v)
    b.Add(r21)
    for i, val in enumerate(['VDD', 'SWDIO', 'SWCLK', 'GND']):
        tp = io.FootprintLoad(pretty, 'TestPoint_Pad_D1.5mm')
        tp.SetReference('TP%d' % (101 + i)); tp.SetValue(val)
        tp.SetFPIDAsString('zx66core:TestPoint_Pad_D1.5mm')
        b.Add(tp)
        # silk: the signal name beside the pad instead of four overlapping TP10x references
        tp.Reference().SetVisible(False)
        vt = tp.Value(); vt.SetVisible(True); vt.SetLayer(pcbnew.F_SilkS)
        vt.SetTextSize(VECTOR2I(FromMM(1.0), FromMM(1.0))); vt.SetTextThickness(FromMM(0.15))
    # nets and schematic links from the netlist
    nets = netcmp.kicad_net(netfile)
    pin2 = {p: n for n, ps in nets.items() for p in ps}
    paths = comp_paths(netfile)
    ni = {}
    for n in nets:
        x = pcbnew.NETINFO_ITEM(b, n); b.Add(x); ni[n] = x
    for fp in b.GetFootprints():
        r = fp.GetReference()
        if r in paths:
            fp.SetPath(pcbnew.KIID_PATH(paths[r]))
        for p in fp.Pads():
            k = (r, p.GetNumber())
            if k in pin2:
                p.SetNet(ni[pin2[k]])
            elif p.GetNumber():
                p.SetNetCode(0)
    missing = sorted(set(paths) - {fp.GetReference() for fp in b.GetFootprints()})
    extra = sorted({fp.GetReference() for fp in b.GetFootprints()} - set(paths))
    print('missing footprints:', missing, ' footprints not in schematic:', extra)
    # placement: everything on the back
    for fp in b.GetFootprints():
        r = fp.GetReference()
        x, y, a = PLACE.get(r, (L + 5, 5, 0))
        if not fp.IsFlipped() and not r.startswith('TP'):
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(a)
        fp.SetPosition(V(x, y))
        if r.startswith('TP'):          # SWD labels outside the 2 x 2 pad block (left column left, right column right)
            vt = fp.Value(); left = x < 44.6
            vt.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT if left else pcbnew.GR_TEXT_H_ALIGN_LEFT)
            vt.SetTextAngleDegrees(0)
            vt.SetPosition(V(x - 1.0 if left else x + 1.0, y))
    unplaced = sorted(set(fp.GetReference() for fp in b.GetFootprints()) - set(PLACE))
    print('unplaced:', unplaced)
    outline(b)
    extras(b, ni)
    if MIRROR:
        mirror(b)
    b.Save(out)
    return b


def mirror(b):
    """mirror the whole bar about its vertical centre line: parts change side (back <-> top), tracks change layer"""
    c = VECTOR2I(FromMM(BX + L / 2), FromMM(BY + H / 2))
    d = pcbnew.FLIP_DIRECTION_LEFT_RIGHT
    for fp in b.GetFootprints():
        fp.Flip(c, d)
    for t in b.GetTracks():
        t.Flip(c, d)
    for z in b.Zones():
        z.Flip(c, d)
        if z.GetZoneName() in ('GND_F', 'GND_B'):
            z.SetZoneName('GND_F' if z.GetLayerSet().Contains(pcbnew.F_Cu) else 'GND_B')


def MX(x):
    """bar x after the mirror"""
    return L - x if MIRROR else x


def LAY(layer):
    """layer name after the mirror"""
    return {'F.Cu': 'B.Cu', 'B.Cu': 'F.Cu'}[layer] if MIRROR else layer


def outline(b, layer=pcbnew.Edge_Cuts, r=1.0):
    """rounded rectangle 0..L x 0..H; the same shape on User.1 marks the bar extent for place_bar.py"""
    for lay in (layer, pcbnew.User_1):
        segs = [((r, 0), (L - r, 0)), ((L, r), (L, H - r)), ((L - r, H), (r, H)), ((0, H - r), (0, r))]
        for a, c in segs:
            s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetLayer(lay); s.SetWidth(FromMM(0.1))
            s.SetStart(V(*a)); s.SetEnd(V(*c)); b.Add(s)
        k = r * (1 - 1 / math.sqrt(2))
        for a, m, c in (((0, r), (k, k), (r, 0)), ((L - r, 0), (L - k, k), (L, r)),
                        ((L, H - r), (L - k, H - k), (L - r, H)), ((r, H), (k, H - k), (0, H - r))):
            s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_ARC); s.SetLayer(lay); s.SetWidth(FromMM(0.1))
            s.SetArcGeometry(V(*a), V(*m), V(*c)); b.Add(s)


def extras(b, ni):
    # antenna keep-out
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu); z.SetLayerSet(ls)
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    z.SetZoneName('ANTENNA')
    x1, y1, x2, y2 = KEEPOUT
    ol = z.Outline(); ol.NewOutline()
    for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
        ol.Append(FromMM(BX + x), FromMM(BY + y))
    b.Add(z)
    # interface vias
    for net, x in IFACE.items():
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(V(x, VIA_Y))
        d, dr = (0.8, 0.4) if net in BIG_VIA else (0.6, 0.3)
        v.SetWidth(FromMM(d)); v.SetDrill(FromMM(dr))
        v.SetNet(ni[net])
        v.SetLocked(True)
        b.Add(v)
    # hand fan-out (as on the core rev B board): GND via in the body of each small IC with a stub from its GND
    # pin (the signal traces around them otherwise leave the pin on a fill island), stubs on the 0.65 mm-pitch
    # WSON pins of the eFuses with pin 5 joined to the thermal pad, USB-C GND pads tied to the shell tabs
    gnd = ni['GND']

    def trk(a, c, n, w=0.25, layer=pcbnew.B_Cu):
        t = pcbnew.PCB_TRACK(b); t.SetStart(a); t.SetEnd(c); t.SetWidth(FromMM(w)); t.SetLayer(layer); t.SetNet(n); b.Add(t)

    def via(pos, n):
        v = pcbnew.PCB_VIA(b); v.SetPosition(pos); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3)); v.SetNet(n); b.Add(v)

    for ref in ('U105', 'U106', 'U110', 'U102', 'U103', 'U109'):
        e = b.FindFootprintByReference(ref)
        c, p2 = e.GetPosition(), e.FindPadByNumber('2').GetPosition()
        trk(p2, c, gnd); via(c, gnd)
    via(b.FindFootprintByReference('TP104').GetPosition(), gnd)      # GND test pad on top: via in the pad
    u1 = b.FindFootprintByReference('U101')
    for pn in ('19', '23', '17', '15'):     # module 3.3 V and COL7/COL6 pins on the bottom row: via just inside the
                                            # outline, the top layer takes them on (no room past the crystal caps)
        pd = u1.FindPadByNumber(pn); pp = pd.GetPosition()
        q = VECTOR2I(pp.x, pp.y - FromMM(1.22))
        trk(pp, q, pd.GetNet()); via(q, pd.GetNet())
    for ref, pn, dx, dy in (('R109', '1', 0, 1.1), ('C105', '2', 1.0, 0), ('R117', '2', 0, -1.0), ('R118', '2', 0, -1.0),
                            ('U101', '5', 1.3, 0), ('R104', '2', 0, 1.0),
                            ('U101', '24', 0, -1.05),       # module GND pins on the inner row / bottom row: via just
                            ('U101', '21', 0, -1.22)):      # inside the module outline (as on the core board)        # GND pads that end up boxed in between other parts
        pp = b.FindFootprintByReference(ref).FindPadByNumber(pn).GetPosition()
        q = VECTOR2I(pp.x + FromMM(dx), pp.y + FromMM(dy))
        trk(pp, q, gnd); via(q, gnd)
    for ref in ('U107', 'U108'):
        e = b.FindFootprintByReference(ref)
        c = e.GetPosition()
        for pn in ('1', '2', '4', '6'):
            pd = e.FindPadByNumber(pn); pp = pd.GetPosition()
            dx, dy = pp.x - c.x, pp.y - c.y
            u = (1 if dx > 0 else -1, 0) if abs(dx) >= abs(dy) else (0, 1 if dy > 0 else -1)
            ln = 0.55
            if pn in ('1', '6'):    # IN / OUT: leave vertically, clear of the thermal pad and of the top-layer
                u = (0, 1 if dy > 0 else -1)        # keep-out above the body (a via fits at the stub end)
                ln = 0.8
            trk(pp, VECTOR2I(pp.x + FromMM(ln) * u[0], pp.y + FromMM(ln) * u[1]), pd.GetNet())
        trk(e.FindPadByNumber('5').GetPosition(), c, gnd); via(c, gnd)
    for ref in ('J101', 'J102'):
        # data-pair crossover: one pair joined in a loop towards the receptacle mouth, the other away from it
        j = b.FindFootprintByReference(ref)
        pp = {n_: j.FindPadByNumber(n_).GetPosition() for n_ in ('5', '6', '7', '8')}
        up, dn = FromMM(1.18), FromMM(1.17)
        for a_, c_, dy in (('5', '7', -up), ('6', '8', dn)):
            A, C = pp[a_], pp[c_]
            A2, C2 = VECTOR2I(A.x, A.y + dy), VECTOR2I(C.x, C.y + dy)
            n_ = j.FindPadByNumber(a_).GetNet()
            trk(A, A2, n_, 0.2); trk(A2, C2, n_, 0.2); trk(C2, C, n_, 0.2)
            if dy < 0:          # the looped-up pair leaves from its outer pad, straight down past the other loop
                trk(A, VECTOR2I(A.x, A.y + FromMM(1.65)), n_, 0.2)
        for sig, tab in (('1', '13'), ('12', '14')):
            sp = j.FindPadByNumber(sig).GetPosition()
            front = max([q.GetPosition() for q in j.Pads() if q.GetNumber() == tab], key=lambda q: q.y)
            trk(sp, front, gnd)
    # GND pours on both layers
    for layer, name in ((pcbnew.F_Cu, 'GND_F'), (pcbnew.B_Cu, 'GND_B')):
        z = pcbnew.ZONE(b)
        ls = pcbnew.LSET(); ls.AddLayer(layer); z.SetLayerSet(ls)
        z.SetNet(ni['GND']); z.SetZoneName(name)
        ol = z.Outline(); ol.NewOutline()
        for x, y in ((-0.5, -0.5), (L + 0.5, -0.5), (L + 0.5, H + 0.5), (-0.5, H + 0.5)):
            ol.Append(FromMM(BX + x), FromMM(BY + y))
        z.SetMinThickness(FromMM(0.2)); z.SetLocalClearance(FromMM(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(FromMM(0.3)); z.SetThermalReliefSpokeWidth(FromMM(0.3))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        b.Add(z)


def plan(netfile, path, b):
    nets = [n for n in netcmp.kicad_net(netfile) if n != 'GND' and len(netcmp.kicad_net(netfile)[n]) + (1 if n in IFACE else 0) >= 2]
    order = [n for n in FIRST if n in nets] + sorted(n for n in nets if n not in FIRST)
    nogo = []
    for fp in b.GetFootprints():
        bb = fp.GetBoundingBox(False)
        x1, y1, x2, y2 = ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())
        if 'WSON' in str(fp.GetFPID().GetLibItemName()):
            # no vias on the 0.65 mm-pitch WSON pads (they end up next to the thermal pad): keep the router off
            # the top layer above the body; it joins the hand stubs on the back instead
            c = fp.GetPosition()
            nogo.append([LAY('F.Cu'), ToMM(c.x) - 1.15, ToMM(c.y) - 1.15, ToMM(c.x) + 1.15, ToMM(c.y) + 1.15])
        cuts = [g for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.Edge_Cuts]
        if cuts:                                     # SK6812 reverse-mount window: 0.3 mm copper-to-edge
            q = cuts[0].GetBoundingBox()
            for g in cuts[1:]:
                q.Merge(g.GetBoundingBox())
            m = 0.45
            for lay in ('F.Cu', 'B.Cu'):
                nogo.append([lay, ToMM(q.GetLeft()) - m, ToMM(q.GetTop()) - m, ToMM(q.GetRight()) + m, ToMM(q.GetBottom()) + m])
    x1, y1, x2, y2 = KEEPOUT                         # antenna keep-out plus a margin for the track width
    x1, x2 = sorted((MX(x1), MX(x2)))
    for lay in ('F.Cu', 'B.Cu'):
        nogo.append([lay, BX + x1 - 0.3, BY + y1, BX + x2 + 0.3, BY + y2 + 0.3])
    for fp in b.GetFootprints():
        if 'WSON' in str(fp.GetFPID().GetLibItemName()):
            c = fp.GetPosition()
            for pn in ('1', '3', '5', '6'):          # router must not run along the 0.65 mm-pitch pin sides
                q = fp.FindPadByNumber(pn).GetPosition()
                sx = 1 if q.x > c.x else -1
                qx, qy = ToMM(q.x), ToMM(q.y)
                xa, xb = sorted((qx + sx * 0.22, qx + sx * 0.6))
                nogo.append([LAY('B.Cu'), xa, qy - 0.28, xb, qy + 0.28])
    json.dump({'rip': [], 'route': order, 'connect': {}, 'width': WIDTH, 'nogo': nogo}, open(path, 'w'), indent=1)
    # GND links routed before everything else: the crystal load caps sit in a pocket that the interface traces
    # wall off on both layers later; tie them to the module GND pin 21 while the way is still free
    def pad(ref, pn):
        return b.FindFootprintByReference(ref).FindPadByNumber(pn).m_Uuid.AsString()
    pairs = [['GND', pad('C107', '1'), pad('U101', '21')], ['GND', pad('C106', '1'), pad('C107', '1')]]
    json.dump({'rip': [], 'route': [], 'connect': {}, 'pairs': pairs, 'width': WIDTH, 'nogo': nogo},
              open(os.path.join(os.path.dirname(path), 'gnd_first.json'), 'w'), indent=1)
    return order


def overlaps(b):
    boxes = []
    for fp in b.GetFootprints():
        c = fp.GetCourtyard(pcbnew.F_CrtYd if fp.GetLayer() == pcbnew.F_Cu else pcbnew.B_CrtYd)
        bb = c.BBox() if not c.IsEmpty() else fp.GetBoundingBox(False)
        boxes.append((fp.GetReference() + ('@B' if fp.IsFlipped() else ''), ToMM(bb.GetLeft()) - BX, ToMM(bb.GetTop()) - BY, ToMM(bb.GetRight()) - BX, ToMM(bb.GetBottom()) - BY))
    bad = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, c = boxes[i], boxes[j]
            if a[0].endswith('@B') != c[0].endswith('@B'):      # opposite sides of the board
                continue
            if a[1] < c[3] and c[1] < a[3] and a[2] < c[4] and c[2] < a[4]:
                bad.append((a[0], c[0]))
    out = [(r, round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)) for r, x1, y1, x2, y2 in boxes if x1 < 0 or y1 < -0.6 or x2 > L or y2 > H]
    return bad, out, {r: (x1, y1, x2, y2) for r, x1, y1, x2, y2 in boxes}


if __name__ == '__main__':
    b = main(*sys.argv[1:5])
    print('route order:', plan(sys.argv[2], os.path.join(os.path.dirname(os.path.abspath(sys.argv[3])), 'plan.json'), b))
    bad, out, boxes = overlaps(b)
    print('courtyard overlaps:', bad)
    print('outside bar:', out)
