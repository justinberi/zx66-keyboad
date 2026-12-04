"""Carry reference / net renames from the schematic into a routed PCB, keeping every track.

python3 rename_pcb.py BOARD.kicad_pcb OLD.net NEW.net

OLD.net / NEW.net: kicad-cli s-expression netlists of the schematic before and after the rename (corebar_sch.py
RENAME / LABELS).  Footprint references follow RENAME; every net is matched by its pins (with the references
renamed) and takes the new netlist's name, so auto-named nets such as "Net-(J104-Pad2)" follow as well.
A plain text substitution: KiCad 10 writes a net as (net "name") wherever it is used.
"""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'zx66gen'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'epru2kicad'))
import netcmp
from corebar_sch import RENAME


def rn(r):
    """bar references are renamed on their own and as part of a hierarchical path (left/right halves)"""
    return RENAME.get(r, r)


pcb, old_net, new_net = sys.argv[1:4]
old, new = netcmp.kicad_net(old_net), netcmp.kicad_net(new_net)
by_pins = {frozenset(p): n for n, p in new.items()}
netmap = {}
for n, pins in old.items():
    key = frozenset((rn(r), pn) for r, pn in pins)
    m = by_pins.get(key)
    if m is None:
        sys.exit('no net in the new netlist with the pins of %s' % n)
    if m != n:
        netmap[n] = m
s = open(pcb, encoding='utf-8').read()
cnt = 0
for a, b in RENAME.items():
    s, k = re.subn(r'\(property "Reference" "%s"' % re.escape(a), '(property "Reference" "%s"' % b, s)
    cnt += k
for a, b in netmap.items():
    s, k = re.subn(r'\(net "%s"\)' % re.escape(a), '(net "%s")' % b.replace('\\', '\\\\'), s)
    cnt += k
open(pcb, 'w', encoding='utf-8').write(s)
print('renamed %d references, %d nets (%d substitutions)' % (len(RENAME), len(netmap), cnt))
for a, b in sorted(netmap.items()):
    print('  %s -> %s' % (a, b))
