"""Finish core rev B: schematic edit, symbol<->footprint links, silkscreen cleanup, net names.
KiCad python: python3.11 core_finish.py WORKDIR PORT_SCH CLI"""
import sys, os, json, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from pcbnew import ToMM
import renamenets

W, PORT_SCH, CLI = sys.argv[1:4]
T = os.path.dirname(os.path.abspath(__file__))
pcbf = os.path.join(W, 'core.kicad_pcb')
b = pcbnew.LoadBoard(pcbf)
NEW = ['J2', 'R11', 'R12', 'R13', 'R14', 'U5', 'D58', 'D59', 'D60', 'D61', 'C1', 'C2', 'C3', 'C4', 'C5', 'R15', 'TP5', 'C6', 'C7', 'U3', 'U6', 'C8', 'C9', 'R16',
       'U7', 'U8', 'U9', 'D62', 'R17', 'R18', 'R19', 'R20', 'C10', 'C11']
info = {}
for r in NEW:
    fp = b.FindFootprintByReference(r)
    info[r] = {'value': fp.GetValue(), 'footprint': 'zx66:' + str(fp.GetFPID().GetLibItemName()),
               'fields': {fl.GetName(): fl.GetText() for fl in fp.GetFields() if fl.GetName() not in ('Reference', 'Value', 'Footprint')},
               'net1': fp.FindPadByNumber('1').GetNetname() if fp.FindPadByNumber('1') else ''}
UPD = ['Q2', 'R1', 'R2', 'R3', 'R4', 'R5', 'R7', 'R8', 'R9', 'R10', 'LED1', 'VBus_LED', 'LED2', 'H2', 'TP1', 'TP2', 'TP3', 'TP4']
for r in UPD:       # original parts whose value / part data / footprint changed: update the existing symbols
    fp = b.FindFootprintByReference(r)
    info[r] = {'value': fp.GetValue(), 'footprint': 'zx66:' + str(fp.GetFPID().GetLibItemName()), 'update': True,
               'fields': {fl.GetName(): fl.GetText() for fl in fp.GetFields() if fl.GetName() in ('LCSC', 'MPN', 'Manufacturer', 'Datasheet')},
               'net1': ''}
json.dump(info, open(os.path.join(W, 'newparts.json'), 'w'), indent=1)
subprocess.run([sys.executable, os.path.join(T, 'core_usbc_sch.py'), PORT_SCH, os.path.join(W, 'core.kicad_sch'), os.path.join(W, 'newparts.json')], check=True)
uu = json.load(open(os.path.join(W, 'core.kicad_sch.uuids.json')))
for r in NEW:
    b.FindFootprintByReference(r).SetPath(pcbnew.KIID_PATH('/' + uu[r]))
# obsolete silkscreen pin labels of the removed TRRS jack (old CN1 area, top edge)
gone = []
for d in list(b.GetDrawings()):
    if d.GetClass() == 'PCB_TEXT' and d.GetText() not in ('LINK', 'USB'):
        p = d.GetPosition()
        if 34.0 <= ToMM(p.x) <= 50.0 and 17.0 <= ToMM(p.y) <= 33.0:
            gone.append(d.GetText()); b.Remove(d)
print('removed silkscreen texts:', gone)
b.Save(pcbf)
net = os.path.join(W, 'core.net')
subprocess.run([CLI, 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', net, os.path.join(W, 'core.kicad_sch')], check=True, capture_output=True)
r = subprocess.run([sys.executable, os.path.join(T, 'renamenets.py'), pcbf, net], capture_output=True, text=True)
print([l for l in r.stdout.splitlines() if 'renamed' in l])
subprocess.run([sys.executable, '-c', "import pcbnew\nb=pcbnew.LoadBoard(%r)\npcbnew.ZONE_FILLER(b).Fill(b.Zones())\nb.Save(%r)" % (pcbf, pcbf)], capture_output=True)
subprocess.run([sys.executable, os.path.join(T, 'silk_fix.py'), pcbf], capture_output=True)
# final fill with the full rule set (custom .kicad_dru rules are only applied by KiCad itself)
subprocess.run([CLI, 'pcb', 'drc', '--refill-zones', '--save-board', '-o', pcbf + '.drc.rpt', pcbf], capture_output=True)
if os.path.exists(pcbf + '.drc.rpt'):
    os.remove(pcbf + '.drc.rpt')
os.remove(net)
# proper designators for the un-numbered original references (USB, Keyboard, BAT, ON, VBus_LED)
subprocess.run([sys.executable, os.path.join(T, 'core_refs.py'), W], check=True)
