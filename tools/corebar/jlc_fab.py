"""JLCPCB production files for a board (used for the integrated panel): Gerbers + drill (zipped), BOM and CPL.

KiCad python:  python3.11 jlc_fab.py BOARD.kicad_pcb OUT_DIR CLI

BOM:  Comment, Designator, Footprint, LCSC Part #   (one line per LCSC part; parts without an LCSC number are listed
      with an empty number so they show up in the quote)
CPL:  Designator, Mid X, Mid Y, Layer, Rotation   (KiCad positions; check every rotation in JLC's preview)
Footprints marked "exclude from BOM" / "exclude from position files" are left out.
"""
import sys, os, csv, subprocess, zipfile, glob, collections
import pcbnew
from pcbnew import ToMM

pcb, out, CLI = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
name = os.path.splitext(os.path.basename(pcb))[0]
g = os.path.join(out, 'gerber')
os.makedirs(g, exist_ok=True)
for f in glob.glob(os.path.join(g, '*')):
    os.remove(f)
subprocess.run([CLI, 'pcb', 'export', 'gerbers', '--output', g + '/', '--layers',
                'F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts', '--subtract-soldermask', pcb], check=True, capture_output=True)
subprocess.run([CLI, 'pcb', 'export', 'drill', '--output', g + '/', '--format', 'excellon', '--excellon-separate-th',
                '--generate-map', '--map-format', 'gerberx2', pcb], check=True, capture_output=True)
with zipfile.ZipFile(os.path.join(out, name + '-gerbers.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(glob.glob(os.path.join(g, '*'))):
        z.write(f, os.path.basename(f))
b = pcbnew.LoadBoard(pcb)
origin = b.GetDesignSettings().GetAuxOrigin()
bom = collections.OrderedDict()
cpl = []
for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    a = fp.GetAttributes()
    ref = fp.GetReference()
    lcsc = fp.GetFieldText('LCSC') if fp.HasField('LCSC') else ''
    pkg = str(fp.GetFPID().GetLibItemName())
    if not a & pcbnew.FP_EXCLUDE_FROM_BOM:
        key = (fp.GetValue(), pkg, lcsc)
        bom.setdefault(key, []).append(ref)
    if not a & pcbnew.FP_EXCLUDE_FROM_POS_FILES and not a & pcbnew.FP_BOARD_ONLY and (a & pcbnew.FP_SMD or a & pcbnew.FP_THROUGH_HOLE):
        p = fp.GetPosition()
        cpl.append([ref, '%.4fmm' % ToMM(p.x - origin.x), '%.4fmm' % -ToMM(p.y - origin.y),
                    'Bottom' if fp.IsFlipped() else 'Top', '%.1f' % (fp.GetOrientationDegrees() % 360)])
with open(os.path.join(out, name + '-bom.csv'), 'w', newline='') as fh:
    w = csv.writer(fh)
    w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
    for (val, pkg, lcsc), refs in bom.items():
        w.writerow([val, ','.join(refs), pkg, lcsc])
with open(os.path.join(out, name + '-cpl.csv'), 'w', newline='') as fh:
    w = csv.writer(fh)
    w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    w.writerows(cpl)
print('fab files:', out, '| BOM lines', len(bom), '| placements', len(cpl),
      '| top', sum(1 for c in cpl if c[3] == 'Top'), '| bottom', sum(1 for c in cpl if c[3] == 'Bottom'))
