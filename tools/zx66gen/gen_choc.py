"""Generate the zx66 Choc v2 key boards (left/right) for KiCad.

Changes vs. the original (ported) boards:
  * Kailh Choc v2 hot-swap (CPG135001S30) footprints instead of MX hot-swap
  * per-key SK6812MINI-E (reverse mount) and diode as separate parts (BOM/assembly friendly)
  * Y key moved from the left half (ROW1/LEFT_COL6) to the right half (ROW1/RIGHT_COL0)
  * spacebar: exact 2.75u (5.00-7.75u), PCB covers the whole key, stabilizer cut-outs;
    every key >= 2u gets stabilizer cut-outs (switch rotated 90 deg for clearance)
  * all keys snapped to an exact 19.05 mm grid

Integrated halves (choc-v2-integrated, third argument = routed core-bar PCB):
  * the core bar (tools/corebar) is copied along the top edge; no FPC connector, no wire pads
  * the board grows upward by BAR_H + BAR_GAP - 5 mm; the top mounting holes move up with the edge
  * split edge exactly on the half-pitch line (9.525 mm from the key centres): the halves butt together into a
    one-piece board with an unbroken 19.05 mm grid (magnetic re-join)
  * matrix nets carry the bar's interface names (ROW0-4, COL0-7, RGB_OUT, VCC_RGB)

KiCad python:  python3.11 gen_choc.py PORT_DIR OUT_DIR [CORE-BAR.kicad_pcb]
"""
import sys, os, math, json, uuid, copy, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
import m25
from pcbnew import VECTOR2I, FromMM, ToMM, EDA_ANGLE, DEGREES_T
import mkpro

U = 19.05
NS = uuid.UUID('0b9c1e0e-6d64-4d2a-9b0a-7a0c2f1c8a11')


def uid(*a):
    return str(uuid.uuid5(NS, '|'.join(map(str, a))))


def V(x, y):
    return VECTOR2I(FromMM(x), FromMM(y))


def deg(a):
    return EDA_ANGLE(float(a), DEGREES_T)


def rot(x, y, a):
    """visual CCW rotation (KiCad orientation sense) in y-down coordinates"""
    r = math.radians(a)
    c, s = math.cos(r), math.sin(r)
    return (x * c + y * s, -x * s + y * c)


# ----------------------------------------------------------------------------- layout
# (label, row, u_center, width_u, column)
LEFT_KEYS = [
    ('Esc', 0, 0.5, 1, 0), ('1', 0, 1.5, 1, 1), ('2', 0, 2.5, 1, 2), ('3', 0, 3.5, 1, 3), ('4', 0, 4.5, 1, 4), ('5', 0, 5.5, 1, 5), ('6', 0, 6.5, 1, 6),
    ('Tab', 1, 0.75, 1.5, 0), ('Q', 1, 2.0, 1, 1), ('W', 1, 3.0, 1, 2), ('E', 1, 4.0, 1, 3), ('R', 1, 5.0, 1, 4), ('T', 1, 6.0, 1, 5),
    ('MO(Caps)', 2, 0.875, 1.75, 0), ('A', 2, 2.25, 1, 1), ('S', 2, 3.25, 1, 2), ('D', 2, 4.25, 1, 3), ('F', 2, 5.25, 1, 4), ('G', 2, 6.25, 1, 5),
    ('LShift', 3, 1.0, 2, 0), ('Z', 3, 2.5, 1, 1), ('X', 3, 3.5, 1, 2), ('C', 3, 4.5, 1, 3), ('V', 3, 5.5, 1, 4), ('B', 3, 6.5, 1, 5),
    ('LCtrl', 4, 0.625, 1.25, 0), ('LGui', 4, 1.875, 1.25, 1), ('MO(1)', 4, 3.125, 1.25, 2), ('LAlt', 4, 4.375, 1.25, 3), ('Space', 4, 6.375, 2.75, 5),
]
RIGHT_KEYS = [
    ('7', 0, 7.5, 1, 1), ('8', 0, 8.5, 1, 2), ('9', 0, 9.5, 1, 3), ('0', 0, 10.5, 1, 4), ('-', 0, 11.5, 1, 5), ('=', 0, 12.5, 1, 6), ('Bksp', 0, 14.0, 2, 7),
    ('Y', 1, 7.0, 1, 0), ('U', 1, 8.0, 1, 1), ('I', 1, 9.0, 1, 2), ('O', 1, 10.0, 1, 3), ('P', 1, 11.0, 1, 4), ('[', 1, 12.0, 1, 5), (']', 1, 13.0, 1, 6), ('\\', 1, 14.25, 1.5, 7),
    ('H', 2, 7.25, 1, 0), ('J', 2, 8.25, 1, 1), ('K', 2, 9.25, 1, 2), ('L', 2, 10.25, 1, 3), (';', 2, 11.25, 1, 4), ("'", 2, 12.25, 1, 5), ('Enter', 2, 13.875, 2.25, 6),
    ('N', 3, 7.5, 1, 0), ('M', 3, 8.5, 1, 1), (',', 3, 9.5, 1, 2), ('.', 3, 10.5, 1, 3), ('/', 3, 11.5, 1, 4), ('RShift', 3, 12.5, 1, 5), ('Up', 3, 13.5, 1, 6), ('MO(3)', 3, 14.5, 1, 7),
    ('MO(2)', 4, 8.875, 2.25, 1), ('PgUp', 4, 10.5, 1, 3), ('Home', 4, 11.5, 1, 4), ('Left', 4, 12.5, 1, 5), ('Down', 4, 13.5, 1, 6), ('Right', 4, 14.5, 1, 7),
]

# per-key overrides: switch rotation (deg, KiCad sense, relative to LED-south orientation) and diode placement
KEY_OPTS = {
    # keys on the split edge are turned 180 deg so the east socket pad stays inside the board
    'left': {'LAlt': {'rot': 180}, 'Space': {'rot': 270, 'stab_rot': 180}, '6': {'rot': 180}, 'T': {'rot': 180}, 'G': {'rot': 180}, 'B': {'rot': 180}},
    'right': {'PgUp': {'diode': (7.4, 1.0)}},
}

SIDES = {
    'left': dict(keys=LEFT_KEYS, x0=34.521, u0=0.5, y0=34.502, colpfx='LEFT_COL', inner='right',
                 fpc=(124.75, 111.537), tp_move={}, pad_move={'PAD_RGB': (51.50, 43.30)},
                 led_start=('RGB', 'Esc'), chain_rows=[(0, 'lr'), (1, 'rl'), (2, 'lr'), (3, 'rl'), (4, 'lr')],
                 fpc_pins={1: None, 2: 'LEFT_COL6', 3: 'LEFT_COL5', 4: 'LEFT_COL4', 5: 'LEFT_COL3', 6: 'LEFT_COL2', 7: 'LEFT_COL1', 8: 'LEFT_COL0'}),
    'right': dict(keys=RIGHT_KEYS, x0=33.867, u0=7.5, y0=34.445, colpfx='RIGHT_COL', inner='left',
                  fpc=(81.75, 111.407), tp_move={'TP1': (43.10, 121.357)},
                  pad_move={'PAD_GND': (41.50, 102.644), 'PAD_VCC33': (41.50, 107.942), 'PAD_VCC_RGB': (41.50, 113.312),
                            'PAD_RGB': (139.15, 42.60)},
                  chain_rows=[(0, 'rl'), (1, 'lr'), (2, 'rl'), (3, 'lr'), (4, 'rl')],
                  fpc_pins={i: 'RIGHT_COL%d' % (8 - i) for i in range(1, 9)}),
}
# integrated halves: where the core bar goes (x of its top-left corner) and where the board title goes
INTEG = None            # set in __main__ when a core-bar PCB is given
BAR_H, BAR_GAP = 22.0, 1.0      # bar height (tools/corebar/corebar_pcb.py) and gap to the first key row
BAR_L = 92.0                    # bar length
AVOID = []                      # (x1, y1, x2, y2) areas find_spot keeps clear (the routed core bar)
INTEG_SIDES = {'left': dict(bar_x=60.0, title_x=40.0), 'right': dict(bar_x=32.0, title_x=150.0)}   # title_x: centre of the free top strip
KEYS_SHEET = None       # uuid of the "keys" sheet (integrated): footprint paths get it as prefix

FPC_COMMON = {9: 'ROW4', 10: 'ROW3', 11: 'ROW2', 12: 'ROW1', 13: 'ROW0', 14: 'VCC_RGB', 15: 'VCC33', 16: 'GND', 17: 'GND', 18: 'GND'}

# geometry, top view (y down), switch in default orientation: LED window south, pins north
SW_PADS_TOP = {'1': (-3.5, -6.0), '2': (8.5, -3.8)}
LED_OFFSET = (0.0, 4.7)
DIODE_OFFSET = (-7.4, 0.0)
LED_PADS_TOP = {'1': (-2.946, -0.825), '2': (-2.946, 0.826), '3': (2.946, 0.826), '4': (2.946, -0.825)}  # VDD DOUT GND DIN
STAB_ROT = 90


# ----------------------------------------------------------------------------- footprints
def fp_line(fp, layer, a, b, w=0.12):
    s = pcbnew.PCB_SHAPE(fp)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(V(*a)); s.SetEnd(V(*b)); s.SetLayer(layer); s.SetWidth(FromMM(w))
    fp.Add(s)


def fp_rect(fp, layer, x1, y1, x2, y2, w=0.05):
    for a, b in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
        fp_line(fp, layer, a, b, w)


def fp_rrect_cut(fp, x1, y1, x2, y2, r):
    """rounded rectangle on Edge.Cuts (a closed cut-out)"""
    L = pcbnew.Edge_Cuts
    fp_line(fp, L, (x1 + r, y1), (x2 - r, y1), 0.1)
    fp_line(fp, L, (x2, y1 + r), (x2, y2 - r), 0.1)
    fp_line(fp, L, (x2 - r, y2), (x1 + r, y2), 0.1)
    fp_line(fp, L, (x1, y2 - r), (x1, y1 + r), 0.1)
    for (cx, cy, a0) in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0), (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)):
        s = pcbnew.PCB_SHAPE(fp)
        s.SetShape(pcbnew.SHAPE_T_ARC)
        p = lambda a: V(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
        s.SetArcGeometry(p(a0), p(a0 + 45), p(a0 + 90))
        s.SetLayer(L); s.SetWidth(FromMM(0.1))
        fp.Add(s)


def fp_text(fp, layer, text, x, y, size=1.0):
    t = pcbnew.PCB_TEXT(fp)
    t.SetText(text); t.SetLayer(layer); t.SetPosition(V(x, y))
    t.SetTextSize(V(size, size)); t.SetTextThickness(FromMM(size * 0.15))
    fp.Add(t)


def add_pad(fp, num, kind, shape, x, y, sx, sy, drill=None, layers=None, rr=None):
    p = pcbnew.PAD(fp)
    p.SetNumber(num)
    L = pcbnew.PADSTACK.ALL_LAYERS
    if kind == 'smd':
        p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        ls = pcbnew.LSET()
        for l in layers or (pcbnew.F_Cu, pcbnew.F_Mask, pcbnew.F_Paste):
            ls.AddLayer(l)
        p.SetLayerSet(ls)
    elif kind == 'npth':
        p.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
        p.SetLayerSet(p.UnplatedHoleMask())
        p.SetDrillSize(V(drill, drill))
    p.SetShape(L, shape)
    p.SetSize(L, V(sx, sy))
    if rr:
        p.SetShape(L, pcbnew.PAD_SHAPE_ROUNDRECT)
        p.SetRoundRectRadiusRatio(L, rr)
    p.SetPosition(V(x, y))
    fp.Add(p)
    return p


def set_common_fields(fp, ref, value, descr):
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.Reference().SetLayer(pcbnew.F_SilkS)
    fp.Reference().SetPosition(V(0, -3))
    fp.Reference().SetVisible(False)
    fp.Value().SetLayer(pcbnew.F_Fab)
    fp.Value().SetPosition(V(0, 3))
    fp.SetLibDescription(descr)


MODELS3D = '${KIPRJMOD}/../lib/3d'
KICAD3D = '${KICAD10_3DMODEL_DIR}'


def add_model(fp, path, off=(0, 0, 0), rot=(0, 0, 0)):
    m = pcbnew.FP_3DMODEL()
    m.m_Filename = path
    m.m_Offset = pcbnew.VECTOR3D(*off)
    m.m_Rotation = pcbnew.VECTOR3D(*rot)
    m.m_Scale = pcbnew.VECTOR3D(1, 1, 1)
    fp.Models().push_back(m)


def make_body_fp(board):
    """Front-side, board-only footprint carrying the switch 3D model and the plate cut-out (for case / plate design).
    Model: Kailh Choc V1 from kiswitch (APPROXIMATE for Choc v2: same 15 mm housing, different stem/height)."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID('zx66', 'KEY_Choc_V2_Body_Plate'))
    set_common_fields(fp, 'K**', 'Choc_V2_body', 'Switch body 3D model + 13.8 mm plate cut-out (Eco2.User). Not a PCB part.')
    fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
    fp_rect(fp, pcbnew.Eco2_User, -6.9, -6.9, 6.9, 6.9, 0.1)
    fp_rect(fp, pcbnew.Dwgs_User, -7.5, -7.5, 7.5, 7.5, 0.1)
    add_model(fp, MODELS3D + '/SW_Kailh_Choc_V1.stp')
    return fp


def make_sw_fp(board):
    """Kailh Choc v2 + CPG135001S30 hot-swap socket. Authored for the BACK side: drawn on F.* and flipped on placement.
    KiCad's footprint flip mirrors y in footprint coordinates, so authored = (top-view x, -top-view y)."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID('zx66', 'SW_Kailh_Choc_V2_Hotswap_CPG135001S30'))
    set_common_fields(fp, 'SW**', 'Choc_V2', 'Kailh Choc v2 (PG1353) switch, Kailh CPG135001S30 hot-swap socket on the PCB back. '
                      'Geometry per kiswitch SW_Hotswap_Kailh_Choc_V2 / marbastlib SW_choc_v2_HS. LED window side = +y (south).')
    fp.SetAttributes(pcbnew.FP_SMD)
    m = lambda x, y: (x, -y)
    add_pad(fp, '', 'npth', pcbnew.PAD_SHAPE_CIRCLE, 0, 0, 5.05, 5.05, drill=5.05)            # centre post
    add_pad(fp, '', 'npth', pcbnew.PAD_SHAPE_CIRCLE, *m(0, -5.9), 3.05, 3.05, drill=3.05)     # pin hole (socket)
    add_pad(fp, '', 'npth', pcbnew.PAD_SHAPE_CIRCLE, *m(5, -3.8), 3.05, 3.05, drill=3.05)     # pin hole (socket)
    add_pad(fp, '', 'npth', pcbnew.PAD_SHAPE_CIRCLE, *m(-5, 5.15), 1.6, 1.6, drill=1.6)       # v2 locating pin
    for n, (x, y) in SW_PADS_TOP.items():
        add_pad(fp, n, 'smd', pcbnew.PAD_SHAPE_RECTANGLE, *m(x, y), 2.55, 2.5, rr=0.1)
    # socket body (fab) and courtyard (authored coords)
    fp_rect(fp, pcbnew.F_Fab, -2.3, 3.65, 7.25, 8.3, 0.1)
    fp_rect(fp, pcbnew.F_CrtYd, -5.05, 2.3, 10.05, 8.6, 0.05)
    # silkscreen: socket outline edges
    fp_line(fp, pcbnew.F_SilkS, (-2.45, 8.45), (7.4, 8.45), 0.15)
    fp_line(fp, pcbnew.F_SilkS, (2.6, 3.5), (7.4, 3.5), 0.15)
    # switch body / plate cut-out reference (user layers)
    fp_rect(fp, pcbnew.Cmts_User, -2.75, -6.2, 2.75, -3.2, 0.1)     # LED window (top view south)
    # socket model (marbastlib HS_CPG135001S30_Choc, same authored geometry as marbastlib SW_choc_v2_HS)
    add_model(fp, MODELS3D + '/HS_CPG135001S30_Choc.step', off=(-5, -3.75, 1.2), rot=(90, 0, 180))
    return fp


def make_led_fp(board):
    """SK6812MINI-E reverse-mount RGB LED through a PCB cut-out, on the BACK side (authored on F, flipped).
    Pads/positions follow the original zx66 KAIHUA_WS2812 footprint; cut-out 3.4 x 3.0 mm (body 3.2 x 2.8)
    so copper keeps >= 0.34 mm from the cut-out edge."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID('zx66', 'LED_SK6812MINI-E_Reverse'))
    set_common_fields(fp, 'LED**', 'SK6812MINI-E', 'SK6812MINI-E reverse mount (shines through PCB cut-out). 1 VDD, 2 DOUT, 3 GND, 4 DIN. Silk mark = GND corner (the chamfered corner of the part, LCSC pin 1).')
    fp.SetAttributes(pcbnew.FP_SMD)
    for n, (x, y) in LED_PADS_TOP.items():
        add_pad(fp, n, 'smd', pcbnew.PAD_SHAPE_RECTANGLE, x, -y, 1.8, 0.82, rr=0.15)
    fp_rrect_cut(fp, -1.7, -1.5, 1.7, 1.5, 0.3)
    fp_rect(fp, pcbnew.F_Fab, -1.6, -1.4, 1.6, 1.4, 0.1)
    fp_rect(fp, pcbnew.F_CrtYd, -4.05, -1.7, 4.05, 1.7, 0.05)
    add_model(fp, KICAD3D + '/LED_SMD.3dshapes/LED_SK6812MINI-E_3.2x2.8mm_P1.5mm_ReverseMount.step')
    # polarity marker next to pad 3 (GND, authored x = +2.946, y = -0.826): the part's chamfered corner is GND (LCSC
    # datasheet pin 1). Review 8: it sat at pad 1 (VDD), the opposite corner - an assembler matching the chamfer to the
    # mark would have turned every LED 180 deg
    fp_line(fp, pcbnew.F_SilkS, (2.0, -1.45), (3.9, -1.45), 0.15)
    return fp


def make_stab_fp(board):
    """PCB cut-outs + plate marks for a low-profile (Choc/KS-33 style) plate-mount stabilizer, 2u-3u keys.
    Slot geometry after marbastlib STAB_choc_2u (x = +/-12 mm)."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID('zx66', 'STAB_Choc_LP_2u-3u_Cutout'))
    set_common_fields(fp, 'ST**', 'Stab_Choc', 'Low-profile plate-mount stabilizer clearance (PCB cut-outs on Edge.Cuts, plate cut-outs on Eco2.User).')
    fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
    for sx in (-1, 1):
        a, b = sorted((sx * 9.35, sx * 14.65))
        fp_rrect_cut(fp, a, -3.2, b, 2.3, 0.5)
        a, b = sorted((sx * 10.0, sx * 14.0))
        fp_rrect_cut(fp, a, -9.0, b, -5.5, 0.5)
        a, b = sorted((sx * 8.85, sx * 15.15))
        fp_rect(fp, pcbnew.Eco2_User, a, -3.8, b, 3.05, 0.1)
    return fp


# ----------------------------------------------------------------------------- board
class Gen:
    def __init__(self, side, port_dir, out_dir):
        self.side = side
        self.cfg = SIDES[side]
        self.port = pcbnew.LoadBoard(os.path.join(port_dir, side, side + '.kicad_pcb'))
        self.out_dir = out_dir
        self.board = pcbnew.BOARD()
        self.nets = {}
        self.symbols = []   # (ref, kind, value, pins{num: net}, fields, extra)
        self.pfx = '/' + KEYS_SHEET + '/' if INTEG else '/'
        if INTEG:
            self.cfg = dict(self.cfg, colpfx='COL')

    def net(self, name):
        if not name:
            return None
        if name not in self.nets:
            n = pcbnew.NETINFO_ITEM(self.board, name)
            self.board.Add(n)
            self.nets[name] = n
        return self.nets[name]

    def X(self, u):
        return round(self.cfg['x0'] + (u - self.cfg['u0']) * U, 4)

    def Y(self, r):
        return round(self.cfg['y0'] + r * U, 4)

    def place(self, proto, ref, x, y, ang, flip=True, value=None, nets=None, fields=None):
        fp = pcbnew.FOOTPRINT(proto)
        renew_uuids(fp)
        self.board.Add(fp)              # attach before flipping
        fp.SetReference(ref)
        if value:
            fp.SetValue(value)
        if flip:
            fp.Flip(V(0, 0), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientation(deg(ang))
        fp.SetPosition(V(x, y))
        for pad in fp.Pads():
            n = (nets or {}).get(pad.GetNumber())
            if n:
                pad.SetNet(self.net(n))
        for k, v in (fields or {}).items():
            fp.SetField(k, v)
        for f in fp.GetFields():
            if f.GetName() not in ('Reference',):
                f.SetVisible(False)
        fp.SetPath(pcbnew.KIID_PATH(self.pfx + uid(self.side, 'sym', ref)))
        return fp

    def build(self):
        b = self.board
        mkdesign(b)
        cfg = self.cfg
        side = self.side
        self.sw_proto = make_sw_fp(b)
        self.led_proto = make_led_fp(b)
        self.stab_proto = make_stab_fp(b)
        self.body_proto = make_body_fp(b)
        dio_proto = None
        for fp in self.port.GetFootprints():
            if fp.GetReference().startswith('D') and dio_proto is None:
                dio_proto = fp
        self.dio_proto = pcbnew.FOOTPRINT(dio_proto)
        if self.dio_proto.IsFlipped():
            self.dio_proto.Flip(self.dio_proto.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        self.dio_proto.SetOrientationDegrees(0); self.dio_proto.SetPosition(V(0, 0))
        ensure_courtyard(self.dio_proto)
        self.dio_proto.Models().clear()
        add_model(self.dio_proto, KICAD3D + '/Diode_SMD.3dshapes/D_SOD-123.step')
        # key diode: 1N4148W (SOD-123, JLC Basic part); the original SOD4002-SH is out of stock. Same land pattern.
        DIODE_VALUE = '1N4148W'
        dio_fields = {'LCSC': 'C81598', 'MPN': '1N4148W', 'Manufacturer': 'ST(Semtech)', 'Datasheet': ''}
        self.dio_proto.SetValue(DIODE_VALUE)

        keys = cfg['keys']
        opts = KEY_OPTS.get(side, {})
        # LED chain order (serpentine)
        order = []
        for r, d in cfg['chain_rows']:
            row = sorted([k for k in keys if k[1] == r], key=lambda k: k[2], reverse=(d == 'rl'))
            order += [(k, d) for k in row]
        chain_idx = {k[0]: (i, d) for i, (k, d) in enumerate(order)}
        self.keyinfo = []
        n = 0
        for (label, r, uc, w, col) in sorted(keys, key=lambda k: (k[1], k[2])):
            n += 1
            kx, ky = self.X(uc), self.Y(r)
            stab = w >= 2
            o = opts.get(label, {})
            krot = o.get('rot', STAB_ROT if stab else 0)
            colnet = '%s%d' % (cfg['colpfx'], col)
            rownet = 'ROW%d' % r
            swnet = 'SW%d_D' % n
            i, d = chain_idx[label]
            din = ('RGB_OUT' if INTEG else 'RGB') if i == 0 else 'LED_D%d' % i
            dout = 'LED_D%d' % (i + 1) if i + 1 < len(order) else None
            # switch
            self.place(self.sw_proto, 'SW%d' % n, kx, ky, krot, value=label,
                       nets={'1': colnet, '2': swnet}, fields={'Key': label, 'LCSC': 'C5333465', 'MPN': 'CPG135001S30', 'Manufacturer': 'Kailh'})
            # LED: default orientation flows east->west (DIN east). left->right rows need 180.
            lx, ly = rot(*LED_OFFSET, krot)
            lrot = krot + (180 if d == 'lr' else 0)
            self.place(self.led_proto, 'LED%d' % n, kx + lx, ky + ly, lrot, value='SK6812MINI-E',
                       nets={'1': 'VCC_RGB', '2': dout, '3': 'GND', '4': din},
                       fields={'LCSC': 'C5149201', 'MPN': 'SK6812MINI-E', 'Manufacturer': 'OPSCO Optoelectronics'})
            # diode: pad 1 (cathode) -> ROW, pad 2 -> switch. Vertical, cathode south.
            dx, dy = rot(*o.get('diode', DIODE_OFFSET), krot)
            self.place(self.dio_proto, 'D%d' % n, kx + dx, ky + dy, 90 + krot, value=DIODE_VALUE,
                       nets={'1': rownet, '2': swnet}, fields=dio_fields)
            bd = self.place(self.body_proto, 'K%d' % n, kx, ky, krot, flip=False, value=label)
            bd.SetPath(pcbnew.KIID_PATH())
            if stab:
                st = self.place(self.stab_proto, 'ST%d' % n, kx, ky, o.get('stab_rot', 0), flip=False, value='Stab_%gu' % w)
                st.SetPath(pcbnew.KIID_PATH())
            self.keyinfo.append(dict(n=n, label=label, row=r, u=uc, w=w, col=colnet, rownet=rownet, x=kx, y=ky,
                                     rot=krot, stab=stab, din=din, dout=dout, chain=i, chain_dir=d))
            self.symbols.append(('SW%d' % n, 'SW', label, {'1': colnet, '2': swnet}, {'Key': label, 'LCSC': 'C5333465', 'MPN': 'CPG135001S30', 'Manufacturer': 'Kailh'}))
            self.symbols.append(('D%d' % n, 'D', DIODE_VALUE, {'1': rownet, '2': swnet}, dio_fields))
            self.symbols.append(('LED%d' % n, 'LED', 'SK6812MINI-E', {'1': 'VCC_RGB', '2': dout, '3': 'GND', '4': din},
                                 {'LCSC': 'C5149201', 'MPN': 'SK6812MINI-E'}))
        # sanity: verify switch pad 2 lands where intended (validates flip/rotation conventions)
        for ki in self.keyinfo:
            fp = b.FindFootprintByReference('SW%d' % ki['n'])
            p = [pp for pp in fp.Pads() if pp.GetNumber() == '2'][0].GetPosition()
            ex = rot(*SW_PADS_TOP['2'], ki['rot'])
            assert abs(ToMM(p.x) - (ki['x'] + ex[0])) < 1e-3 and abs(ToMM(p.y) - (ki['y'] + ex[1])) < 1e-3, ('placement convention', ki['label'])
            fp = b.FindFootprintByReference('LED%d' % ki['n'])
            lrot = ki['rot'] + (180 if ki['chain_dir'] == 'lr' else 0)
            lo = rot(*LED_OFFSET, ki['rot'])
            for pp in fp.Pads():
                ex = rot(*LED_PADS_TOP[pp.GetNumber()], lrot)
                q = pp.GetPosition()
                assert abs(ToMM(q.x) - (ki['x'] + lo[0] + ex[0])) < 1e-3 and abs(ToMM(q.y) - (ki['y'] + lo[1] + ex[1])) < 1e-3, ('LED convention', ki['label'])
            fp = b.FindFootprintByReference('D%d' % ki['n'])
            pk = [pp for pp in fp.Pads() if pp.GetNumber() == '1'][0].GetPosition()
            pa = [pp for pp in fp.Pads() if pp.GetNumber() == '2'][0].GetPosition()
            sy = rot(0, 1, ki['rot'])
            dvec = ((ToMM(pk.x) - ToMM(pa.x)) / 3.1, (ToMM(pk.y) - ToMM(pa.y)) / 3.1)
            assert abs(dvec[0] - sy[0]) < 1e-2 and abs(dvec[1] - sy[1]) < 1e-2, ('diode convention', ki['label'], dvec, sy)
        # FPC, mounting holes, solder pads, text from the ported board
        fpc_nets = dict(FPC_COMMON)
        fpc_nets.update({k: v for k, v in cfg['fpc_pins'].items()})
        for fp in self.port.GetFootprints():
            ref = fp.GetReference()
            if INTEG and (ref == 'Keyboard' or ref.startswith('PAD_')):
                continue
            if ref == 'Keyboard' or ref.startswith('TP') or ref.startswith('PAD_'):
                nf = pcbnew.FOOTPRINT(fp)
                renew_uuids(nf)
                b.Add(nf)
                if not ref.startswith('TP'):
                    ensure_courtyard(nf)
                if ref == 'Keyboard':
                    nf.SetReference('J1')
                    if nf.Models().size() == 0:
                        add_model(nf, KICAD3D + '/Connector_FFC-FPC.3dshapes/Hirose_FH12-16S-0.5SH_1x16-1MP_P0.50mm_Horizontal.step')
                    nf.SetPosition(V(*cfg['fpc']))
                    for pad in nf.Pads():
                        nn = fpc_nets.get(int(pad.GetNumber()))
                        pad.SetNet(self.net(nn) if nn else None)
                    self.symbols.append(('J1', 'FPC', 'AFC01-S16FCA-00', {str(k): v for k, v in fpc_nets.items()},
                                         {f.GetName(): f.GetText() for f in fp.GetFields() if f.GetName() in ('LCSC', 'MPN', 'Manufacturer', 'Datasheet')}))
                    nf.SetPath(pcbnew.KIID_PATH('/' + uid(side, 'sym', 'J1')))
                elif ref.startswith('TP'):
                    newref = 'H' + ref[2:]
                    pos = nf.GetPosition()
                    b.Remove(nf)
                    nf = m25.make_m25(b)                  # M2.5 instead of the original M2
                    b.Add(nf)
                    nf.SetReference(newref)
                    nf.SetPosition(pos)
                    if ref in cfg['tp_move']:
                        nf.SetPosition(V(*cfg['tp_move'][ref]))
                    if INTEG and ToMM(nf.GetPosition().y) < 30:      # top holes follow the raised top edge
                        nf.SetPosition(VECTOR2I(nf.GetPosition().x, nf.GetPosition().y - FromMM(BAR_H + BAR_GAP - 5.0)))
                    for pad in nf.Pads():
                        pad.SetNet(self.net('GND'))
                    self.symbols.append((newref, 'HOLE', 'M2.5', {'1': 'GND'}, {}))
                    nf.SetPath(pcbnew.KIID_PATH(self.pfx + uid(side, 'sym', newref)))
                    nf.SetAttributes(pcbnew.FP_THROUGH_HOLE | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
                else:
                    netn = ref[4:]
                    newref = {'RGB': 'TP1', 'VCC_RGB': 'TP2', 'VCC33': 'TP3', 'GND': 'TP4'}[netn]
                    nf.SetReference(newref)
                    if ref in cfg['pad_move']:
                        nf.SetPosition(V(*cfg['pad_move'][ref]))
                    for pad in nf.Pads():
                        pad.SetNet(self.net(netn))
                        pad.SetNumber('1')        # EasyEDA free pads carried arbitrary numbers
                    nf.SetBoardOnly(False)
                    nf.SetFPID(pcbnew.LIB_ID('zx66', 'SolderPad_3x3mm'))
                    nf.SetValue(netn)
                    self.symbols.append((newref, 'PAD', netn, {'1': netn}, {}))
                    nf.SetPath(pcbnew.KIID_PATH('/' + uid(side, 'sym', newref)))
                    nf.SetAttributes(pcbnew.FP_SMD | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
                for f in nf.GetFields():
                    if f.GetName() != 'Reference':
                        f.SetVisible(False)
                nf.Reference().SetVisible(False)
        # silkscreen labels for the solder pads (back side)
        for fp in b.GetFootprints():
            if fp.GetReference() in ('TP1', 'TP2', 'TP3', 'TP4'):
                t = pcbnew.PCB_TEXT(b)
                t.SetText({'TP1': 'RGB', 'TP2': 'VCC50', 'TP3': 'VCC33', 'TP4': 'GND'}[fp.GetReference()])
                t.SetLayer(pcbnew.B_SilkS); t.SetMirrored(True)
                t.SetTextSize(V(1.0, 1.0)); t.SetTextThickness(FromMM(0.15))
                p = fp.GetPosition()
                t.SetPosition(VECTOR2I(p.x, p.y - FromMM(2.4)))
                b.Add(t)
        self.outline()
        if INTEG:
            import place_bar
            ic = INTEG_SIDES[side]
            self.bar_fps = place_bar.place(b, INTEG, ic['bar_x'], self.top)
            AVOID.append((ic['bar_x'] - 0.5, self.top - 1.0, ic['bar_x'] + BAR_L + 0.5, self.top + BAR_H + 0.4))
        self.add_caps()
        self.add_fiducials()
        self.keycaps()
        self.title_text()
        return b

    def add_caps(self):
        """VCC_RGB decoupling: 10 uF at the power entry, 1 uF in the middle of every row (SK6812 chains)"""
        b = self.board
        jobs = []
        if INTEG:       # power entry = the bar's VCC_RGB interface via
            p = [t for t in b.GetTracks() if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'VCC_RGB'][0].GetPosition()
            jobs.append(('10uF', (ToMM(p.x) + 2.5, ToMM(p.y) + 2.5), 0))
        else:
            tp2 = b.FindFootprintByReference('TP2')       # VCC_RGB wire pad / FPC power entry
            p = tp2.GetPosition()
            jobs.append(('10uF', (ToMM(p.x) + 4.5, ToMM(p.y)), 0))
        for r in sorted(set(k['row'] for k in self.keyinfo)):
            row = sorted([k for k in self.keyinfo if k['row'] == r], key=lambda k: k['u'])
            k = row[len(row) // 2]
            lo = rot(*LED_OFFSET, k['rot'])
            jobs.append(('1uF', (k['x'] + lo[0], k['y'] + lo[1] + 3.6), 0))
        n = 0
        for val, tgt, ang in jobs:
            n += 1
            ref = 'C%d' % n
            proto = load_cap(b, val)
            proto.SetReference(ref)
            bb = proto.GetBoundingBox(False)
            half = (ToMM(bb.GetWidth()) / 2, ToMM(bb.GetHeight()) / 2)
            spot = find_spot(b, tgt, half, maxr=(20.0 if INTEG else 9.0))
            assert spot, ('no room for', ref)
            fp = self.place(proto, ref, spot[0], spot[1], ang, value=val, nets={'1': 'VCC_RGB', '2': 'GND'},
                            fields={'LCSC': CAPS[val][1], 'MPN': CAPS[val][2], 'Manufacturer': 'Samsung Electro-Mechanics'})
            self.symbols.append((ref, 'C', val, {'1': 'VCC_RGB', '2': 'GND'}, {}))

    def add_fiducials(self):
        b = self.board
        fid = pcbnew.PCB_IO_KICAD_SEXPR().FootprintLoad(os.path.join(KFP, 'Fiducial.pretty'), 'Fiducial_1mm_Mask2mm')
        fid.SetFPID(pcbnew.LIB_ID('zx66', 'Fiducial_1mm_Mask2mm'))
        bb = b.GetBoardEdgesBoundingBox()
        L, T, R_, B_ = ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())
        targets = [(L + 9, T + 3.0), (R_ - 9, T + 3.0), ((L + R_) / 2, B_ - 3.0)]
        for i, tg in enumerate(targets):
            spot = find_spot(b, tg, (1.0, 1.0), maxr=25.0, margin=0.5)
            assert spot, 'no room for fiducial'
            f = self.place(fid, 'FID%d' % (i + 1), spot[0], spot[1], 0, value='Fiducial')
            f.SetAttributes(pcbnew.FP_SMD | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_BOARD_ONLY)
            f.SetPath(pcbnew.KIID_PATH())

    def outline(self):
        cfg = self.cfg
        keys = cfg['keys']
        rows = sorted(set(k[1] for k in keys))
        inset, margin, rad = (0.0 if INTEG else 0.45), 5.0, 5.0
        top = self.Y(0) - U / 2 - (BAR_H + BAR_GAP if INTEG else margin)
        self.top = top
        bot = self.Y(4) + U / 2 + margin
        if cfg['inner'] == 'right':
            outer_x = self.X(min(k[2] - k[3] / 2 for k in keys)) - margin
            edge = {r: self.X(max(k[2] + k[3] / 2 for k in keys if k[1] == r)) - inset for r in rows}
        else:
            outer_x = self.X(max(k[2] + k[3] / 2 for k in keys)) + margin
            edge = {r: self.X(min(k[2] - k[3] / 2 for k in keys if k[1] == r)) + inset for r in rows}
        # polygon: outer corners rounded (r=5), inner steps sharp
        pts = []  # list of (x, y, round?)
        pts.append((outer_x, top, True))
        pts.append((edge[0], top, True))
        for r in rows[:-1]:
            yb = self.Y(r) + U / 2
            pts.append((edge[r], yb, False))
            pts.append((edge[r + 1], yb, False))
        pts.append((edge[rows[-1]], bot, True))
        pts.append((outer_x, bot, True))
        # remove degenerate steps
        clean = []
        for p in pts:
            if clean and abs(clean[-1][0] - p[0]) < 1e-6 and abs(clean[-1][1] - p[1]) < 1e-6:
                continue
            clean.append(p)
        pts = clean
        # merge collinear
        def coll(a, b2, c):
            return abs((b2[0] - a[0]) * (c[1] - a[1]) - (b2[1] - a[1]) * (c[0] - a[0])) < 1e-9
        changed = True
        while changed:
            changed = False
            for i in range(len(pts)):
                a, b2, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
                if coll(a, b2, c) and not b2[2]:
                    pts.pop(i); changed = True; break
        segs = []
        n = len(pts)
        for i in range(n):
            p = pts[i]
            if not p[2]:
                segs.append(('P', (p[0], p[1])))
                continue
            a, c = pts[i - 1], pts[(i + 1) % n]
            da = (a[0] - p[0], a[1] - p[1]); la = math.hypot(*da)
            dc = (c[0] - p[0], c[1] - p[1]); lc = math.hypot(*dc)
            r = min(rad, la / 2 if a[2] else la, lc / 2 if c[2] else lc)
            p1 = (p[0] + da[0] / la * r, p[1] + da[1] / la * r)
            p2 = (p[0] + dc[0] / lc * r, p[1] + dc[1] / lc * r)
            # arc centre
            cx, cy = p1[0] + dc[0] / lc * r, p1[1] + dc[1] / lc * r
            m = ((p1[0] + p2[0]) / 2 - cx, (p1[1] + p2[1]) / 2 - cy)
            lm = math.hypot(*m)
            mid = (cx + m[0] / lm * r, cy + m[1] / lm * r)
            segs.append(('A', p1, mid, p2))
        # emit
        def endpt(s, first):
            if s[0] == 'P':
                return s[1]
            return s[1] if first else s[3]
        for i, s in enumerate(segs):
            nxt = segs[(i + 1) % len(segs)]
            if s[0] == 'A':
                sh = pcbnew.PCB_SHAPE(self.board); sh.SetShape(pcbnew.SHAPE_T_ARC)
                sh.SetArcGeometry(V(*s[1]), V(*s[2]), V(*s[3])); sh.SetLayer(pcbnew.Edge_Cuts); sh.SetWidth(FromMM(0.1))
                self.board.Add(sh)
            a = endpt(s, False)
            b2 = endpt(nxt, True)
            if math.hypot(a[0] - b2[0], a[1] - b2[1]) > 1e-6:
                sh = pcbnew.PCB_SHAPE(self.board); sh.SetShape(pcbnew.SHAPE_T_SEGMENT)
                sh.SetStart(V(*a)); sh.SetEnd(V(*b2)); sh.SetLayer(pcbnew.Edge_Cuts); sh.SetWidth(FromMM(0.1))
                self.board.Add(sh)
        self.outline_pts = pts

    def keycaps(self):
        """Keycap footprints (18.3 mm caps on a 19.05 grid) on User.Drawings for review / case design."""
        for ki in self.keyinfo:
            w = ki['w'] * U - 0.75
            h = U - 0.75
            x1, y1, x2, y2 = ki['x'] - w / 2, ki['y'] - h / 2, ki['x'] + w / 2, ki['y'] + h / 2
            for a, b2 in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
                sh = pcbnew.PCB_SHAPE(self.board); sh.SetShape(pcbnew.SHAPE_T_SEGMENT)
                sh.SetStart(V(*a)); sh.SetEnd(V(*b2)); sh.SetLayer(pcbnew.Dwgs_User); sh.SetWidth(FromMM(0.1))
                self.board.Add(sh)
            t = pcbnew.PCB_TEXT(self.board)
            t.SetText(ki['label']); t.SetLayer(pcbnew.Dwgs_User)
            t.SetPosition(V(ki['x'], ki['y'] - 6.5)); t.SetTextSize(V(1.5, 1.5)); t.SetTextThickness(FromMM(0.2))
            self.board.Add(t)

    def title_text(self):
        t = pcbnew.PCB_TEXT(self.board)
        t.SetText('zx66 %s  Choc v2  %s' % (self.side.upper(), 'integrated rev A' if INTEG else 'rev A'))
        t.SetLayer(pcbnew.B_SilkS); t.SetMirrored(True)
        if INTEG:
            t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
            t.SetPosition(V(INTEG_SIDES[self.side]['title_x'], self.top + 9.0))
        else:
            t.SetPosition(V(self.X(self.cfg['u0'] + 3.5), self.Y(0) - U / 2 - 2.5))   # 3.5 u in from the first column (was off the right board)
        t.SetTextSize(V(1.2, 1.2)); t.SetTextThickness(FromMM(0.18))
        self.board.Add(t)
        add_jlc_marker(self.board, t)


def add_jlc_marker(board, title):
    """JLCPCB order-number placeholder (the original boards had one): without it JLC prints the number anywhere"""
    m = pcbnew.PCB_TEXT(board)
    m.SetText('JLCJLCJLCJLC'); m.SetLayer(pcbnew.B_SilkS); m.SetMirrored(True)
    m.SetTextSize(V(0.9144, 0.9144)); m.SetTextThickness(FromMM(0.15))
    p = title.GetPosition()
    if INTEG:           # integrated halves: under the title, in the free strip beside the core bar
        m.SetPosition(pcbnew.VECTOR2I(p.x, p.y + FromMM(3.5)))
    else:
        m.SetPosition(pcbnew.VECTOR2I(p.x + FromMM(22.0), p.y))
    board.Add(m)


def ensure_courtyard(fp, margin=0.25):
    """add a rectangular courtyard (pads + body graphics + margin) to footprints that have none"""
    if any(g.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd) for g in fp.GraphicalItems()):
        return
    pos, ori, flipped = fp.GetPosition(), fp.GetOrientationDegrees(), fp.IsFlipped()
    if flipped:
        fp.Flip(pos, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(0)
    fp.SetPosition(V(0, 0))
    xs, ys = [], []
    for p in fp.Pads():
        bb = p.GetBoundingBox(); xs += [bb.GetLeft(), bb.GetRight()]; ys += [bb.GetTop(), bb.GetBottom()]
    for g in fp.GraphicalItems():
        if g.GetLayer() in (pcbnew.F_Fab,) and g.GetClass() == 'PCB_SHAPE':
            bb = g.GetBoundingBox(); xs += [bb.GetLeft(), bb.GetRight()]; ys += [bb.GetTop(), bb.GetBottom()]
    m = FromMM(margin)
    fp_rect(fp, pcbnew.F_CrtYd, ToMM(min(xs) - m), ToMM(min(ys) - m), ToMM(max(xs) + m), ToMM(max(ys) + m), 0.05)
    if flipped:
        fp.Flip(V(0, 0), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(ori)
    fp.SetPosition(pos)


def renew_uuids(fp):
    """FOOTPRINT copy-construction keeps the KIIDs of pads/graphics; give every copy fresh ones."""
    fp.ResetUuidDirect()
    for p in fp.Pads():
        p.ResetUuidDirect()
    for g in fp.GraphicalItems():
        g.ResetUuidDirect()
    for f in fp.GetFields():
        f.ResetUuidDirect()


KFP = os.environ.get('KICAD_FP', '')
CAPS = {   # value: (footprint, LCSC, MPN)
    '10uF': ('C_0805_2012Metric', 'C15850', 'CL21A106KAYNNNE'),
    '1uF': ('C_0603_1608Metric', 'C15849', 'CL10A105KB8NNNC'),
}


def load_cap(board, value):
    name = CAPS[value][0]
    fp = pcbnew.PCB_IO_KICAD_SEXPR().FootprintLoad(os.path.join(KFP, 'Capacitor_SMD.pretty'), name)
    fp.SetFPID(pcbnew.LIB_ID('zx66', name))
    return fp


def find_spot(board, target, half, avoid_refs=(), maxr=9.0, margin=0.35):
    """first free spot (spiral search) for a back-side part with half-size (hx, hy) around target (x, y)"""
    tx, ty = target
    hx, hy = half
    boxes = list(AVOID)
    for fp in board.GetFootprints():
        if fp.GetReference() in avoid_refs:
            continue
        for p in fp.Pads():
            if p.IsOnLayer(pcbnew.B_Cu) or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                bb = p.GetBoundingBox(); boxes.append((ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())))
        for g in fp.GraphicalItems():
            if g.GetLayer() in (pcbnew.B_CrtYd, pcbnew.Edge_Cuts):
                bb = g.GetBoundingBox(); boxes.append((ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())))
        if INTEG:           # the whole courtyard, not just its outline segments (a part could land inside it)
            cy = fp.GetCourtyard(pcbnew.B_CrtYd)
            if not cy.IsEmpty():
                bb = cy.BBox(); boxes.append((ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())))
    ps = pcbnew.SHAPE_POLY_SET(); board.GetBoardPolygonOutlines(ps, False)
    def ok(x, y):
        x1, y1, x2, y2 = x - hx - margin, y - hy - margin, x + hx + margin, y + hy + margin
        for (a, b2, c, d) in boxes:
            if x1 < c and x2 > a and y1 < d and y2 > b2:
                return False
        for cx, cy in ((x1 - 0.5, y1 - 0.5), (x2 + 0.5, y1 - 0.5), (x1 - 0.5, y2 + 0.5), (x2 + 0.5, y2 + 0.5)):
            if not ps.Contains(V(cx, cy)):
                return False
        return True
    r = 0.0
    while r <= maxr:
        n = max(1, int(2 * math.pi * r / 0.25))
        for k in range(n):
            a = 2 * math.pi * k / n
            x, y = tx + r * math.cos(a), ty + r * math.sin(a)
            if ok(x, y):
                return (round(x, 3), round(y, 3))
        r += 0.25
    return None


def mkdesign(board):
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(FromMM(1.6))


if __name__ == '__main__':
    port_dir, out_dir = sys.argv[1], sys.argv[2]
    if len(sys.argv) > 3:
        INTEG = os.path.abspath(sys.argv[3])
        import rootsheet
        KEYS_SHEET = rootsheet.sheet_uuid(None, 'keys')
    os.makedirs(out_dir, exist_ok=True)
    allsyms = {}
    for side in ('left', 'right'):
        g = Gen(side, port_dir, out_dir)
        b = g.build()
        d = os.path.join(out_dir, side)
        os.makedirs(d, exist_ok=True)
        b.Save(os.path.join(d, side + '.kicad_pcb'))
        allsyms[side] = dict(symbols=g.symbols, keys=g.keyinfo)
        print(side, 'footprints', len(list(b.GetFootprints())), 'keys', len(g.keyinfo))
    json.dump(allsyms, open(os.path.join(out_dir, 'gen_manifest.json'), 'w'), indent=1)
