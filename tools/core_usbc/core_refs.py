"""Give the core board's un-numbered references proper designators (BOM / placement files must match),
in the schematic and the PCB, including KiCad's auto net names derived from them.
KiCad python: python3.11 core_refs.py DIR (core.kicad_sch + core.kicad_pcb)"""
import sys, os, re
import pcbnew

REN = {'USB': 'J1', 'Keyboard': 'J3', 'BAT': 'J4', 'ON': 'SW1', 'VBus_LED': 'LED3'}
W = sys.argv[1]
sch = os.path.join(W, 'core.kicad_sch')
s = open(sch).read()
for a, b2 in REN.items():
    s = s.replace('(property "Reference" "%s"' % a, '(property "Reference" "%s"' % b2)
    s = s.replace('(reference "%s")' % a, '(reference "%s")' % b2)
open(sch, 'w').write(s)
pcb = os.path.join(W, 'core.kicad_pcb')
b = pcbnew.LoadBoard(pcb)
for fp in b.GetFootprints():
    if fp.GetReference().startswith('FID'):
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_EXCLUDE_FROM_BOM)
    if fp.GetReference() in REN:
        fp.SetReference(REN[fp.GetReference()])
n = 0
for code, ni in b.GetNetsByNetcode().items():
    nm = ni.GetNetname()
    for a, b2 in REN.items():
        for pre in ('Net-(', 'unconnected-('):
            if nm.startswith(pre + a + '-'):
                ni.SetNetname(pre + b2 + '-' + nm[len(pre + a + '-'):])
                n += 1
b.Save(pcb)
print('renamed refs', list(REN.values()), 'nets', n)
