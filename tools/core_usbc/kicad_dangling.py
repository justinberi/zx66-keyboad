"""Remove only what KiCad's DRC reports as dangling (zone-aware, tolerant of hand-routed geometry).
python3 kicad_dangling.py BOARD.kicad_pcb PY CLI  (needs BOARD.kicad_pro next to it)"""
import sys, json, subprocess, os
pcb, PY, CLI = sys.argv[1:4]
only = set(sys.argv[4].split(",")) if len(sys.argv) > 4 and sys.argv[4] != "-" else None
region = [float(v) for v in sys.argv[5].split(",")] if len(sys.argv) > 5 else None
total = 0
for it in range(30):
    rep = pcb + '.dangling.json'
    subprocess.run([CLI, 'pcb', 'drc', '--format', 'json', '--severity-all', '-o', rep, pcb], capture_output=True)
    d = json.load(open(rep))
    uu = [i['uuid'] for v in d['violations'] if v['type'] in ('track_dangling', 'via_dangling') for i in v['items']
          if (only is None or any(('[%s]' % nm) in i['description'] for nm in only))
          and (region is None or (region[0] <= i['pos']['x'] <= region[2] and region[1] <= i['pos']['y'] <= region[3]))]
    os.remove(rep)
    if not uu:
        break
    if os.environ.get('SAFE'):
        import shutil
        base_unc = len(d.get('unconnected_items', []))
        kept = 0
        for one in uu:
            shutil.copy(pcb, pcb + '.bak')
            code1 = ("import pcbnew\nb=pcbnew.LoadBoard(%r)\n"
                     "for t in list(b.GetTracks()):\n    if t.m_Uuid.AsString()==%r:\n        b.Remove(t)\n"
                     "b.Save(%r)\n") % (pcb, one, pcb)
            subprocess.run([PY, '-c', code1], capture_output=True)
            subprocess.run([CLI, 'pcb', 'drc', '--format', 'json', '-o', rep, pcb], capture_output=True)
            d2 = json.load(open(rep)); os.remove(rep)
            if len(d2.get('unconnected_items', [])) > base_unc:
                shutil.move(pcb + '.bak', pcb); kept += 1
            else:
                os.remove(pcb + '.bak'); total += 1
        if kept == len(uu):
            break
        continue
    code = ("import pcbnew,sys\nb=pcbnew.LoadBoard(%r)\nu=set(%r)\nn=0\n"
            "for t in list(b.GetTracks()):\n    if t.m_Uuid.AsString() in u:\n        b.Remove(t); n+=1\n"
            "b.Save(%r)\nprint('RESULT',n)\n") % (pcb, uu, pcb)
    r = subprocess.run([PY, '-c', code], capture_output=True, text=True)
    n = int([l for l in r.stdout.splitlines() if l.startswith('RESULT')][-1].split()[1])
    total += n
    if n == 0:
        break
print('removed', total, 'dangling items (per KiCad DRC)')
