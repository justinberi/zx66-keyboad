"""Convert the PCB documents of an EasyEDA Pro v2 project (.epru) to KiCad .kicad_pcb boards.

Run with KiCad's bundled python (needs pcbnew):
    python3.11 epru2kicad_pcb.py ZX66.epru OUTDIR
"""
import sys, os, math, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epru
import pcbnew
from pcbnew import VECTOR2I, FromMM, EDA_ANGLE, DEGREES_T

MIL = epru.MIL

LAYER = {
    1: pcbnew.F_Cu, 2: pcbnew.B_Cu, 3: pcbnew.F_SilkS, 4: pcbnew.B_SilkS,
    5: pcbnew.F_Mask, 6: pcbnew.B_Mask, 7: pcbnew.F_Paste, 8: pcbnew.B_Paste,
    9: pcbnew.F_Fab, 10: pcbnew.B_Fab, 11: pcbnew.Edge_Cuts, 13: pcbnew.Dwgs_User,
    14: pcbnew.Cmts_User, 48: pcbnew.F_Fab, 49: pcbnew.F_Fab, 56: pcbnew.Cmts_User,
}


def mm(v):
    return FromMM(v * MIL)


def P(x, y, ox=0.0, oy=0.0):
    """source (mil, y-up) -> KiCad VECTOR2I (nm, y-down), with origin offset in mil."""
    return VECTOR2I(FromMM((x - ox) * MIL), FromMM(-(y - oy) * MIL))


def ang(d):
    return EDA_ANGLE(float(d), DEGREES_T)


class Converter:
    def __init__(self, docs):
        self.docs = docs
        self.fp_docs = {d['uuid']: d for d in docs if d['type'] == 'FOOTPRINT'}
        self.dev_docs = {d['uuid']: d for d in docs if d['type'] == 'DEVICE'}
        self.warnings = []

    # ------------------------------------------------------------------ footprints
    def build_footprint(self, board, fpdoc, name):
        """Footprint in local KiCad coords (front side, orientation 0)."""
        fp = pcbnew.FOOTPRINT(board)
        fp.SetFPID(pcbnew.LIB_ID('zx66', name))
        fp.SetAttributes(0)
        has_th = False
        has_smd = False
        for h, b in fpdoc['els']:
            t = h['type']
            if t == 'PAD':
                pad = self.make_pad(fp, b, local=True)
                if pad is None:
                    continue
                fp.Add(pad)
                if pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH,):
                    has_th = True
                elif pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                    has_smd = True
            elif t in ('POLY', 'FILL'):
                if t == 'FILL' and b.get('layerId') == 12 and self.npth_circles(fp, b):
                    continue
                for sh in self.make_shapes(fp, b, t, footprint=True):
                    fp.Add(sh)
            elif t == 'STRING':
                lyr = LAYER.get(b.get('layerId'))
                if lyr is None:
                    continue
                txt = pcbnew.PCB_TEXT(fp)
                txt.SetText(b['text'])
                self.style_text(txt, b, lyr, 0, 0)
                fp.Add(txt)
        if has_th:
            fp.SetAttributes(pcbnew.FP_THROUGH_HOLE)
        elif has_smd:
            fp.SetAttributes(pcbnew.FP_SMD)
        # courtyard from pads/graphics bbox if none present
        return fp

    def npth_circles(self, fp, b):
        path = b['path']
        polys = path if (path and isinstance(path[0], list)) else [path]
        circ = []
        for pth in polys:
            segs = epru.path_segments(pth)
            if len(segs) != 1 or segs[0][0] != 'C':
                return False
            circ.append(segs[0])
        for _, (cx, cy), r in circ:
            pad = pcbnew.PAD(fp)
            pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
            pad.SetLayerSet(pad.UnplatedHoleMask())
            pad.SetShape(pcbnew.PADSTACK.ALL_LAYERS, pcbnew.PAD_SHAPE_CIRCLE)
            pad.SetSize(pcbnew.PADSTACK.ALL_LAYERS, VECTOR2I(mm(2 * r), mm(2 * r)))
            pad.SetDrillSize(VECTOR2I(mm(2 * r), mm(2 * r)))
            pad.SetPosition(P(cx, cy))
            pad.SetNumber('')
            fp.Add(pad)
        return True

    def make_pad(self, parent, b, local=False, ox=0, oy=0):
        lid = b.get('layerId')
        dp = b['defaultPad']
        shape = dp['padType']
        hole = b.get('hole')
        pad = pcbnew.PAD(parent)
        pad.SetNumber(str(b.get('num', '')))
        if local:
            pad.SetPosition(P(b['centerX'], b['centerY']))
        else:
            pad.SetPosition(P(b['centerX'], b['centerY'], ox, oy))
        plated = b.get('plated', True)
        if hole:
            hw, hh = hole['width'], hole['height']
            rel = (b.get('relativeAngle') or 0) % 180
            if abs(rel - 90) < 1:
                hw, hh = hh, hw
            if not plated:
                pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
                pad.SetLayerSet(pad.UnplatedHoleMask())
            else:
                pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
                pad.SetLayerSet(pad.PTHMask())
            if hole['holeType'] == 'SLOT':
                pad.SetDrillShape(pcbnew.PAD_DRILL_SHAPE_OBLONG)
                pad.SetDrillSize(VECTOR2I(mm(hw), mm(hh)))
            else:
                pad.SetDrillShape(pcbnew.PAD_DRILL_SHAPE_CIRCLE)
                pad.SetDrillSize(VECTOR2I(mm(hw), mm(hw)))
        else:
            if lid == 1:
                pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
                pad.SetLayerSet(pad.SMDMask())
            elif lid == 2:
                pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
                ls = pcbnew.LSET()
                ls.AddLayer(pcbnew.B_Cu); ls.AddLayer(pcbnew.B_Mask); ls.AddLayer(pcbnew.B_Paste)
                pad.SetLayerSet(ls)
            elif lid == 12:
                # multilayer pad with no hole: treat as SMD on both sides (rare)
                pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
                ls = pcbnew.LSET()
                for l in (pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.F_Mask, pcbnew.B_Mask):
                    ls.AddLayer(l)
                pad.SetLayerSet(ls)
            else:
                self.warnings.append('pad on layer %s skipped' % lid)
                return None
            # no paste on unplated/through-hole; keep paste for smd
        L = pcbnew.PADSTACK.ALL_LAYERS if hasattr(pcbnew, 'PADSTACK') else None
        if shape == 'RECT':
            pad.SetShape(L, pcbnew.PAD_SHAPE_RECTANGLE) if L is not None else pad.SetShape(pcbnew.PAD_SHAPE_RECTANGLE)
            rad = dp.get('radius') or 0
            w, h = dp['width'], dp['height']
            if rad:
                pad.SetShape(L, pcbnew.PAD_SHAPE_ROUNDRECT)
                pad.SetRoundRectRadiusRatio(L, min(0.5, rad / min(w, h)))
            pad.SetSize(L, VECTOR2I(mm(w), mm(h)))
        elif shape in ('ELLIPSE', 'OVAL'):
            w, h = dp['width'], dp['height']
            if abs(w - h) < 0.01:
                pad.SetShape(L, pcbnew.PAD_SHAPE_CIRCLE)
            else:
                pad.SetShape(L, pcbnew.PAD_SHAPE_OVAL)
            pad.SetSize(L, VECTOR2I(mm(w), mm(h)))
        elif shape == 'POLYGON':
            pts = epru.polygon_points(epru.path_segments(dp['path']))
            cx, cy = b['centerX'], b['centerY']
            pad.SetShape(L, pcbnew.PAD_SHAPE_CUSTOM)
            pad.SetAnchorPadShape(L, pcbnew.PAD_SHAPE_CIRCLE)
            pad.SetSize(L, VECTOR2I(FromMM(0.2), FromMM(0.2)))
            poly = pcbnew.SHAPE_POLY_SET()
            poly.NewOutline()
            for x, y in pts:
                poly.Append(FromMM((x - cx) * MIL), FromMM(-(y - cy) * MIL))
            pad.AddPrimitivePoly(L, poly, 0, True)
        else:
            self.warnings.append('unknown pad shape %s' % shape)
            pad.SetShape(L, pcbnew.PAD_SHAPE_CIRCLE)
            pad.SetSize(L, VECTOR2I(FromMM(1), FromMM(1)))
        a = b.get('padAngle') or 0
        if a:
            if local:
                pad.SetFPRelativeOrientation(ang(a))
            else:
                pad.SetOrientation(ang(a))
        se = b.get('topSolderExpansion')
        if se is not None and se != 4:
            pad.SetLocalSolderMaskMargin(mm(se))
        return pad

    def make_shapes(self, parent, b, t, footprint=False, ox=0, oy=0):
        lid = b.get('layerId')
        lyr = LAYER.get(lid)
        out = []
        if lid == 12 and t == 'FILL':
            lyr = pcbnew.Edge_Cuts  # multi-layer fill = board cut-out (LED windows etc.)
        if lyr is None:
            return out
        width = b.get('width') or 0
        if lyr == pcbnew.Edge_Cuts:
            wmm = 0.1
        else:
            wmm = max(width * MIL, 0.0) if t == 'POLY' else 0
        path = b['path']
        filled = (t == 'FILL') and lyr != pcbnew.Edge_Cuts
        polys = path if (path and isinstance(path[0], list)) else [path]
        for pth in polys:
            segs = epru.path_segments(pth)
            if not segs:
                continue
            if segs[0][0] == 'C':
                (cx, cy), r = segs[0][1], segs[0][2]
                sh = pcbnew.PCB_SHAPE(parent)
                sh.SetShape(pcbnew.SHAPE_T_CIRCLE)
                sh.SetCenter(P(cx, cy, ox, oy))
                sh.SetEnd(P(cx + r, cy, ox, oy))
                sh.SetLayer(lyr)
                sh.SetWidth(FromMM(wmm))
                if filled:
                    sh.SetFilled(True)
                out.append(sh)
                continue
            if segs[0][0] == 'R':
                _, x, y, w, h, rot, rad = segs[0]
                pts = [(x, y), (x + w, y), (x + w, y - h), (x, y - h)]
                segs = [('L', pts[i], pts[(i + 1) % 4]) for i in range(4)]
            if filled:
                pts = epru.polygon_points(segs)
                sh = pcbnew.PCB_SHAPE(parent)
                sh.SetShape(pcbnew.SHAPE_T_POLY)
                sh.SetPolyPoints([P(x, y, ox, oy) for x, y in pts])
                sh.SetLayer(lyr)
                sh.SetFilled(True)
                sh.SetWidth(FromMM(0))
                out.append(sh)
                continue
            for s in segs:
                sh = pcbnew.PCB_SHAPE(parent)
                if s[0] == 'L':
                    if s[1] == s[2]:
                        continue
                    sh.SetShape(pcbnew.SHAPE_T_SEGMENT)
                    sh.SetStart(P(*s[1], ox, oy))
                    sh.SetEnd(P(*s[2], ox, oy))
                else:
                    p0, p1, a = s[1], s[2], s[3]
                    if abs(a) < 1e-6 or p0 == p1:
                        sh.SetShape(pcbnew.SHAPE_T_SEGMENT)
                        sh.SetStart(P(*p0, ox, oy)); sh.SetEnd(P(*p1, ox, oy))
                    else:
                        m = epru.arc_mid(p0, p1, a)
                        sh.SetShape(pcbnew.SHAPE_T_ARC)
                        sh.SetArcGeometry(P(*p0, ox, oy), P(*m, ox, oy), P(*p1, ox, oy))
                sh.SetLayer(lyr)
                sh.SetWidth(FromMM(wmm))
                out.append(sh)
        return out

    def style_text(self, txt, b, lyr, ox, oy, local=True):
        size = (b.get('fontSize') or 45) * MIL
        txt.SetTextSize(VECTOR2I(FromMM(size * 0.8), FromMM(size * 0.8)))
        txt.SetTextThickness(FromMM(max((b.get('strokeWidth') or 6) * MIL, 0.1)))
        txt.SetLayer(lyr)
        x, y = b.get('x'), b.get('y')
        if x is not None:
            txt.SetPosition(P(x, y, ox, oy))
        txt.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
        txt.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_BOTTOM)
        a = (b.get('angle') or 0) % 360
        if a:
            txt.SetTextAngle(ang(a))
        if lyr in (pcbnew.B_SilkS, pcbnew.B_Fab, pcbnew.B_Cu):
            txt.SetMirrored(True)

    # ------------------------------------------------------------------ boards
    def convert_pcb(self, pcbdoc, origin=None):
        board = pcbnew.BOARD()
        apply_rules(board)
        els = pcbdoc['els']
        # origin: lower-left of outline bbox shifted so board lands at (+20,+20) mm
        xs, ys = [], []
        for h, b in els:
            if h['type'] == 'POLY' and b.get('layerId') == 11:
                for s in epru.path_segments(b['path']):
                    if s[0] in ('L', 'A'):
                        xs += [s[1][0], s[2][0]]; ys += [s[1][1], s[2][1]]
        ox = min(xs) - 20 / MIL
        oy = max(ys) + 20 / MIL
        self.ox, self.oy = ox, oy

        nets = {}
        netmap = getattr(self, 'netmap', {})
        def net(name):
            if not name:
                return None
            name = netmap.get(name, name)
            if name not in nets:
                ni = pcbnew.NETINFO_ITEM(board, name)
                board.Add(ni)
                nets[name] = ni
            return nets[name]

        attrs = collections.defaultdict(dict)
        attr_el = collections.defaultdict(dict)
        padnets = collections.defaultdict(dict)
        for h, b in els:
            if h['type'] == 'ATTR' and b.get('parentId'):
                attrs[b['parentId']][b['key']] = b['value']
                attr_el[b['parentId']][b['key']] = b
            elif h['type'] == 'PAD_NET':
                i = json.loads(h['id'])
                padnets[i[1]][i[2]] = b.get('padNet')
        comps = [(h, b) for h, b in els if h['type'] == 'COMPONENT']
        stats = collections.Counter()
        self.placed = []
        for h, b in comps:
            cid = h['id']
            a = attrs[cid]
            fpuuid = a.get('Footprint')
            fpdoc = self.fp_docs.get(fpuuid)
            if fpdoc is None:
                self.warnings.append('component %s missing footprint' % a.get('Designator'))
                continue
            name = fpdoc['title']
            fp = self.build_footprint(board, fpdoc, name)
            ref = a.get('Designator') or ''
            fp.SetReference(ref)
            dev = self.dev_docs.get(a.get('Device'))
            val = a.get('Name') or ''
            if (not val or val.startswith('=')) and dev is not None:
                da = dev['meta'].get('attributes', {})
                val = da.get('Manufacturer Part') or da.get('Value') or dev['title'] or ''
            if val.startswith('='):
                val = name
            fp.SetValue(val)
            for k in ('Manufacturer Part', 'Supplier Part', 'LCSC Part Name'):
                pass
            if dev is not None:
                da = dev['meta'].get('attributes', {})
                for k, kk in (('Supplier Part', 'LCSC'), ('Manufacturer Part', 'MPN'), ('Manufacturer', 'Manufacturer'), ('Datasheet', 'Datasheet')):
                    if da.get(k):
                        fp.SetField(kk, da[k])
            for f in fp.GetFields():
                f.SetVisible(False)
                f.SetLayer(pcbnew.F_Fab)
            fp.Value().SetLayer(pcbnew.F_Fab)
            fp.Reference().SetLayer(pcbnew.F_Fab)
            # nets on pads (PAD_NET keyed by pad number)
            pn = padnets[cid]
            for pad in fp.Pads():
                n = pn.get(pad.GetNumber())
                if n:
                    pad.SetNet(net(n))
            # placement: bottom = mirror X in footprint space, then rotate
            if b.get('layerId') == 2:
                fp.Flip(VECTOR2I(0, 0), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            fp.SetOrientation(ang(b.get('angle') or 0))
            fp.SetPosition(P(b['x'], b['y'], ox, oy))
            # reference text position from designator attr
            de = attr_el[cid].get('Designator')
            if de and de.get('x') is not None:
                fp.Reference().SetPosition(P(de['x'], de['y'], ox, oy))
            fp.SetLocked(False)
            board.Add(fp)
            self.placed.append((ref, fp))
            stats['footprints'] += 1

        for h, b in els:
            t = h['type']
            if t == 'LINE':
                lid = b.get('layerId')
                if lid not in (1, 2):
                    # graphic line
                    lyr = LAYER.get(lid)
                    if lyr is None:
                        continue
                    sh = pcbnew.PCB_SHAPE(board)
                    sh.SetShape(pcbnew.SHAPE_T_SEGMENT)
                    sh.SetStart(P(b['startX'], b['startY'], ox, oy)); sh.SetEnd(P(b['endX'], b['endY'], ox, oy))
                    sh.SetLayer(lyr); sh.SetWidth(mm(b.get('width') or 6))
                    board.Add(sh)
                    continue
                tr = pcbnew.PCB_TRACK(board)
                tr.SetStart(P(b['startX'], b['startY'], ox, oy))
                tr.SetEnd(P(b['endX'], b['endY'], ox, oy))
                tr.SetWidth(mm(b['width']))
                tr.SetLayer(LAYER[lid])
                n = net(b.get('netName'))
                if n:
                    tr.SetNet(n)
                board.Add(tr)
                stats['tracks'] += 1
            elif t == 'ARC' and b.get('layerId') in (1, 2):
                self.warnings.append('copper ARC not converted')
            elif t == 'VIA':
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(P(b['centerX'], b['centerY'], ox, oy))
                v.SetWidth(mm(b['viaDiameter']))
                v.SetDrill(mm(b['holeDiameter']))
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                n = net(b.get('netName'))
                if n:
                    v.SetNet(n)
                board.Add(v)
                stats['vias'] += 1
            elif t == 'PAD':
                # free pads (solder pads on board) -> single-pad footprint
                fp = pcbnew.FOOTPRINT(board)
                fp.SetFPID(pcbnew.LIB_ID('zx66', 'SolderPad'))
                pad = self.make_pad(fp, dict(b, centerX=0, centerY=0, layerId=(1 if b.get('layerId') == 2 else b.get('layerId'))), local=True)
                fp.Add(pad)
                fp.SetReference('PAD_' + (b.get('netName') or ''))
                fp.Reference().SetVisible(False)
                fp.Value().SetVisible(False)
                fp.SetValue('pad')
                fp.SetAttributes(pcbnew.FP_SMD | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
                n = net(b.get('netName'))
                if n:
                    pad.SetNet(n)
                if b.get('layerId') == 2:
                    fp.Flip(VECTOR2I(0, 0), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
                fp.SetPosition(P(b['centerX'], b['centerY'], ox, oy))
                board.Add(fp)
                stats['freepads'] += 1
            elif t in ('POLY', 'FILL'):
                lid = b.get('layerId')
                if lid == 13 and t == 'POLY':
                    # document-layer artwork (key outlines) -> User.Drawings, keep
                    pass
                for sh in self.make_shapes(board, b, t, ox=ox, oy=oy):
                    board.Add(sh)
                    stats['shapes'] += 1
            elif t == 'STRING':
                lyr = LAYER.get(b.get('layerId'))
                if lyr is None:
                    continue
                txt = pcbnew.PCB_TEXT(board)
                txt.SetText(b['text'])
                self.style_text(txt, b, lyr, ox, oy)
                board.Add(txt)
            elif t == 'POUR':
                lyr = LAYER.get(b.get('layerId'))
                z = pcbnew.ZONE(board)
                zls = pcbnew.LSET(); zls.AddLayer(lyr)
                z.SetLayerSet(zls)
                n = net(b.get('netName'))
                if n:
                    z.SetNet(n)
                pts = []
                for pth in b['path']:
                    segs = epru.path_segments(pth)
                    if segs and segs[0][0] == 'R':
                        _, x, y, w, hh, rot, rad = segs[0]
                        pts = [(x, y), (x + w, y), (x + w, y - hh), (x, y - hh)]
                    else:
                        pts = epru.polygon_points(segs)
                ol = z.Outline()
                ol.NewOutline()
                for x, y in pts:
                    v = P(x, y, ox, oy)
                    ol.Append(v.x, v.y)
                z.SetZoneName(b.get('name') or '')
                z.SetMinThickness(FromMM(0.15))
                z.SetLocalClearance(FromMM(0.254))
                z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
                z.SetThermalReliefGap(FromMM(0.254))
                z.SetThermalReliefSpokeWidth(FromMM(0.254))
                z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
                board.Add(z)
                stats['zones'] += 1
            elif t == 'REGION':
                # keep-out region
                z = pcbnew.ZONE(board)
                z.SetIsRuleArea(True)
                ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu)
                z.SetLayerSet(ls)
                pro = b.get('prohibitType') or []
                z.SetDoNotAllowTracks('TRACK' in pro)
                z.SetDoNotAllowZoneFills('COPPER' in pro or 'POUR' in pro)
                z.SetDoNotAllowVias('VIA' in pro)
                z.SetDoNotAllowPads(False)
                z.SetDoNotAllowFootprints(False)
                for pth in b['path']:
                    segs = epru.path_segments(pth)
                    if segs and segs[0][0] == 'R':
                        _, x, y, w, hh, rot, rad = segs[0]
                        pts = [(x, y), (x + w, y), (x + w, y - hh), (x, y - hh)]
                    else:
                        pts = epru.polygon_points(segs)
                ol = z.Outline(); ol.NewOutline()
                for x, y in pts:
                    v = P(x, y, ox, oy); ol.Append(v.x, v.y)
                board.Add(z)
        self.stats = stats
        return board


def apply_rules(board):
    """Design rules taken from the EasyEDA project (6 mil clearance, 5 mil min track, 0.3/0.6 via)."""
    ds = board.GetDesignSettings()
    ds.m_MinClearance = FromMM(0.15)
    ds.m_TrackMinWidth = FromMM(0.127)
    ds.m_ViasMinSize = FromMM(0.5)
    ds.m_MinThroughDrill = FromMM(0.3)
    ds.m_ViasMinAnnularWidth = FromMM(0.13)
    ds.m_HoleClearance = FromMM(0.2)
    ds.m_HoleToHoleMin = FromMM(0.25)
    ds.m_CopperEdgeClearance = FromMM(0.2)
    ds.m_SilkClearance = FromMM(0.0)
    ds.m_MinSilkTextHeight = FromMM(0.5)
    ds.m_MinSilkTextThickness = FromMM(0.08)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(FromMM(0.1))
    nc.SetTrackWidth(FromMM(0.254))
    nc.SetViaDiameter(FromMM(0.61))
    nc.SetViaDrill(FromMM(0.305))
    ds.SetBoardThickness(FromMM(1.6))


def snap_outline(board, tol_mm=0.05):
    """Join Edge.Cuts endpoints that miss each other by a few microns (EasyEDA rounding)."""
    shapes = [d for d in board.GetDrawings() if d.GetClass() == 'PCB_SHAPE' and d.GetLayer() == pcbnew.Edge_Cuts
              and d.GetShape() in (pcbnew.SHAPE_T_SEGMENT, pcbnew.SHAPE_T_ARC)]
    tol = FromMM(tol_mm)
    pts = []
    for sh in shapes:
        pts.append([sh, 'start', sh.GetStart()])
        pts.append([sh, 'end', sh.GetEnd()])
    fixed = 0
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            a, b = pts[i][2], pts[j][2]
            d = (a - b).EuclideanNorm()
            if 0 < d <= tol:
                pts[j][2] = a
                fixed += 1
    for sh, which, p in pts:
        if sh.GetShape() == pcbnew.SHAPE_T_ARC:
            mid = sh.GetArcMid()
            st = p if which == 'start' else sh.GetStart()
            en = p if which == 'end' else sh.GetEnd()
            sh.SetArcGeometry(st, mid, en)
        else:
            sh.SetStart(p) if which == 'start' else sh.SetEnd(p)
    return fixed


def fill_zones(board):
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())


def check_connectivity(board):
    """Count track endpoints that do not land on a pad/via/other track of the same net."""
    anchors = collections.defaultdict(list)
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            anchors[pad.GetNetname()].append(('pad', pad))
    for t in board.GetTracks():
        if t.GetClass() == 'PCB_VIA':
            anchors[t.GetNetname()].append(('via', t))
    tracks = [t for t in board.GetTracks() if t.GetClass() == 'PCB_TRACK']
    ends = collections.defaultdict(list)
    for t in tracks:
        ends[(t.GetNetname(), t.GetLayer())].append(t)
    bad = 0
    total = 0
    for t in tracks:
        for p in (t.GetStart(), t.GetEnd()):
            total += 1
            ok = False
            for kind, a in anchors[t.GetNetname()]:
                if kind == 'pad':
                    if a.IsOnLayer(t.GetLayer()) and a.HitTest(p, 0):
                        ok = True; break
                else:
                    if a.HitTest(p, 0):
                        ok = True; break
            if not ok:
                for o in ends[(t.GetNetname(), t.GetLayer())]:
                    if o is t:
                        continue
                    if o.GetStart() == p or o.GetEnd() == p or o.HitTest(p, 1000):
                        ok = True; break
            if not ok:
                bad += 1
    return bad, total


if __name__ == '__main__':
    src, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    docs = epru.load(src)
    boards = {d['uuid']: d['title'] for d in docs if d['type'] == 'BOARD'}
    conv = Converter(docs)
    for d in docs:
        if d['type'] != 'PCB':
            continue
        bname = boards.get(d['meta'].get('board'), d['title'])
        board = conv.convert_pcb(d)
        nsnap = snap_outline(board)
        fill_zones(board)
        bad, total = check_connectivity(board)
        fn = os.path.join(outdir, '%s.kicad_pcb' % bname)
        board.Save(fn) if hasattr(board, 'Save') else pcbnew.SaveBoard(fn, board)
        print(bname, dict(conv.stats), 'dangling track ends: %d/%d' % (bad, total), 'outline snaps', nsnap, '->', fn)
    for w in sorted(set(conv.warnings)):
        print('WARN', w, conv.warnings.count(w))
