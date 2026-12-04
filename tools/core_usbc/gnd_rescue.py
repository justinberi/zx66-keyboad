"""Last resort for GND pads still cut off from the main ground: try a via over the main B.Cu GND pour near the pad,
joined to the pad by a short straight F.Cu stub; keep the first candidate that lowers KiCad's unconnected count
without adding DRC errors.  python3 gnd_rescue.py BOARD PY CLI"""
import sys, json, subprocess, os, shutil, math
pcb, PY, CLI = sys.argv[1:4]


def drc():
    subprocess.run([CLI, 'pcb', 'drc', '--format', 'json', '-o', pcb + '.j', pcb], capture_output=True)
    d = json.load(open(pcb + '.j')); os.remove(pcb + '.j')
    return len(d['unconnected_items']), sum(1 for v in d['violations'] if v['severity'] == 'error')


FIND = r'''
import pcbnew, math, sys
b = pcbnew.LoadBoard(%r)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.BuildConnectivity(); c = b.GetConnectivity()
pads = [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname() == 'GND']
def cl(it): return {x.m_Uuid.AsString() for x in c.GetConnectedItems(it)} | {it.m_Uuid.AsString()}
groups = []
for p in pads:
    if not any(p.m_Uuid.AsString() in g for g in groups): groups.append(cl(p))
main = max(groups, key=len)
# main-group B.Cu fill polygons (those containing a main-group via or PTH pad)
anchors = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == 'PCB_VIA' and t.m_Uuid.AsString() in main]
anchors += [p.GetPosition() for p in pads if p.HasHole() and p.m_Uuid.AsString() in main]
polys = []
for z in b.Zones():
    if z.GetNetname() == 'GND' and not z.GetIsRuleArea() and z.IsOnLayer(pcbnew.B_Cu):
        f = z.GetFilledPolysList(pcbnew.B_Cu)
        for i in range(f.OutlineCount()):
            o = f.Outline(i)
            if any(o.PointInside(a) for a in anchors): polys.append(o)
m = pcbnew.FromMM(0.42)
out = []
for g in groups:
    if g is main: continue
    src = next(p for p in pads if p.m_Uuid.AsString() in g and p.IsOnLayer(pcbnew.F_Cu))
    P = src.GetPosition(); cand = []
    for r in (0.9, 1.1, 1.3, 1.6, 1.9, 2.3):
        for k in range(24):
            a = 2 * math.pi * k / 24
            q = pcbnew.VECTOR2I(int(P.x + pcbnew.FromMM(r) * math.cos(a)), int(P.y + pcbnew.FromMM(r) * math.sin(a)))
            pts = [q] + [pcbnew.VECTOR2I(q.x + dx, q.y + dy) for dx, dy in ((m, 0), (-m, 0), (0, m), (0, -m))]
            if any(all(o.PointInside(t) for t in pts) for o in polys):
                cand.append((round(pcbnew.ToMM(q.x), 3), round(pcbnew.ToMM(q.y), 3)))
    out.append((src.GetParentFootprint().GetReference(), src.GetNumber(), pcbnew.ToMM(P.x), pcbnew.ToMM(P.y), cand))
print('OUT', out)
'''
ADD = r'''
import pcbnew
b = pcbnew.LoadBoard(%r); g = b.FindNet('GND')
t = pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(%f), pcbnew.FromMM(%f))); t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(%f), pcbnew.FromMM(%f)))
t.SetWidth(pcbnew.FromMM(0.25)); t.SetLayer(pcbnew.F_Cu); t.SetNet(g); b.Add(t)
v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(%f), pcbnew.FromMM(%f))); v.SetWidth(pcbnew.FromMM(0.6)); v.SetDrill(pcbnew.FromMM(0.3))
v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(g); b.Add(v)
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(%r)
'''
base_u, base_e = drc()
r = subprocess.run([PY, '-c', FIND % pcb], capture_output=True, text=True)
lines = [l for l in r.stdout.splitlines() if l.startswith('OUT')]
groups = eval(lines[0][4:]) if lines else []
for ref, pn, px, py, cand in groups:
    done = False
    for (x, y) in cand:
        shutil.copy(pcb, pcb + '.bak')
        subprocess.run([PY, '-c', ADD % (pcb, px, py, x, y, x, y, pcb)], capture_output=True)
        u, e = drc()
        if u < base_u and e <= base_e:
            os.remove(pcb + '.bak'); base_u = u
            print('  rescued GND %s pad %s with a via at (%.2f, %.2f)' % (ref, pn, x, y)); done = True
            break
        shutil.move(pcb + '.bak', pcb)
    if not done:
        print('  could not rescue GND %s pad %s (%d candidates)' % (ref, pn, len(cand)))
print('gnd rescue: unconnected', base_u, 'errors', base_e)
