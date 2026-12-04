"""Try GND vias at candidate points along the tracks of a stray GND cluster; keep the first one that lowers KiCad's
unconnected count without adding DRC errors.  python3 drc_via_join.py BOARD PY CLI x1,y1,x2,y2(cluster bbox)"""
import sys, json, subprocess, os, shutil
pcb, PY, CLI, box = sys.argv[1:5]
x1, y1, x2, y2 = map(float, box.split(','))
def drc():
    subprocess.run([CLI, 'pcb', 'drc', '--format', 'json', '-o', pcb + '.j', pcb], capture_output=True)
    d = json.load(open(pcb + '.j')); os.remove(pcb + '.j')
    return len(d['unconnected_items']), sum(1 for v in d['violations'] if v['severity'] == 'error')
base_u, base_e = drc()
print('baseline unconnected', base_u, 'errors', base_e)
code = '''import pcbnew,sys
b=pcbnew.LoadBoard(%r)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pts=[]
fills={}
for z in b.Zones():
    if z.GetNetname()=='GND' and not z.GetIsRuleArea():
        for L in (pcbnew.F_Cu,pcbnew.B_Cu):
            if z.IsOnLayer(L): fills.setdefault(L,[]).append(z.GetFilledPolysList(L))
m=pcbnew.FromMM(0.45)
X=%f
while X<=%f:
    Y=%f
    while Y<=%f:
        p=pcbnew.VECTOR2I(pcbnew.FromMM(X),pcbnew.FromMM(Y))
        q5=[p]+[pcbnew.VECTOR2I(p.x+dx,p.y+dy) for dx,dy in ((m,0),(-m,0),(0,m),(0,-m))]
        if all(any(all(f.Contains(q) for q in q5) for f in fills.get(L,[])) for L in (pcbnew.F_Cu,pcbnew.B_Cu)):
            pts.append((round(X,3),round(Y,3)))
        Y+=0.25
    X+=0.25
print('PTS', pts)
''' % (pcb, x1, x2, y1, y2)
r = subprocess.run([PY, '-c', code], capture_output=True, text=True)
pts = eval([l for l in r.stdout.splitlines() if l.startswith('PTS')][0][4:])
print(len(pts), 'candidates')
for (X, Y) in pts:
    shutil.copy(pcb, pcb + '.bak')
    add = ('import pcbnew\\nb=pcbnew.LoadBoard(%r)\\nv=pcbnew.PCB_VIA(b)\\nv.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(%f),pcbnew.FromMM(%f)))\\n'
           'v.SetWidth(pcbnew.FromMM(0.6)); v.SetDrill(pcbnew.FromMM(0.3)); v.SetViaType(pcbnew.VIATYPE_THROUGH)\\n'
           'v.SetLayerPair(pcbnew.F_Cu,pcbnew.B_Cu); v.SetNet(b.FindNet("GND")); b.Add(v)\\n'
           'pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(%r)\\n') % (pcb, X, Y, pcb)
    subprocess.run([PY, '-c', add], capture_output=True)
    u, e = drc()
    if u < base_u and e <= base_e:
        os.remove(pcb + '.bak')
        print('kept via at', X, Y, '-> unconnected', u, 'errors', e)
        break
    shutil.move(pcb + '.bak', pcb)
else:
    print('no candidate worked')
