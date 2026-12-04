"""KiCad 10 design block for the core bar: Hardware/kicad/choc-v2-integrated/lib/zx66.kicad_blocks/core-bar.kicad_block/
  core-bar.kicad_sch  the bar sheet (interface = hierarchical labels; place it as a sheet)
  core-bar.kicad_pcb  the routed bar without board outline or GND pours (the target board's take over)
  core-bar.json       description / keywords

KiCad python:  python3.11 make_block.py CORE_BAR_DIR LIB_DIR
"""
import sys, os, json, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
import place_bar

src, lib = sys.argv[1:3]
d = os.path.join(lib, 'zx66.kicad_blocks', 'core-bar.kicad_block')
os.makedirs(d, exist_ok=True)
shutil.copy(os.path.join(src, 'core.kicad_sch'), os.path.join(d, 'core-bar.kicad_sch'))
b = pcbnew.BOARD()
place_bar.place(b, os.path.join(src, 'core-bar.kicad_pcb'), place_bar.BX, place_bar.BY)
b.Save(os.path.join(d, 'core-bar.kicad_pcb'))
json.dump({
    'description': 'zx66 core bar: nRF52840 (E73) + USB-C main and link ports with eFuses, Li-ion charger, LDO, '
                   'switched LED supply. 22 x 92 mm, all parts on the back, SWD pads on the top, antenna on the top edge (the bar top must '
                   'be the board edge). Interface vias on the bottom edge: ROW0-4, COL0-7, RGB_OUT, VCC_RGB, VCC33, '
                   'P0.04, P0.08 (see Hardware/kicad/README.md).',
    'keywords': 'zx66 keyboard nrf52840 e73 usb-c core bar',
    'fields': {},
}, open(os.path.join(d, 'core-bar.json'), 'w'), indent=2)
print('design block:', d, len(list(b.GetFootprints())), 'footprints')
