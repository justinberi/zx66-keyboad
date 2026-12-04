"""Attach 3D models to the core board footprints (for STEP export / test-fit prints).
KiCad python: python3.11 core_models.py BOARD.kicad_pcb LIB3D_DIR
Bundled KiCad models where an equivalent exists; simple dimensioned boxes (VRML) for the E73 module and the
slide switch. Models are for mechanical fit; connector bodies are close equivalents, not the exact LCSC parts."""
import sys, os
import pcbnew

K = '${KICAD10_3DMODEL_DIR}'
# footprint name -> (model, offset xyz, rotation xyz)
MAP = {
    'R0603': (K + '/Resistor_SMD.3dshapes/R_0603_1608Metric.step', (0, 0, 0), (0, 0, 0)),
    'LED0603-R-RD': (K + '/LED_SMD.3dshapes/LED_0603_1608Metric.step', (0, 0, 0), (0, 0, 0)),
    'SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR': (K + '/Package_TO_SOT_SMD.3dshapes/SOT-23.step', (0, 0, 0), (0, 0, 0)),
    'SOT-25_L3.0-W1.6-P0.95-LS2.8-TL': (K + '/Package_TO_SOT_SMD.3dshapes/SOT-23-5.step', (0, 0, 0), (0, 0, 0)),
    'TSOT-23-5_L2.9-W1.6-P0.95-LS2.8-BR': (K + '/Package_TO_SOT_SMD.3dshapes/TSOT-23-5.step', (0, 0, 0), (0, 0, 0)),
    'SOT-23-6': (K + '/Package_TO_SOT_SMD.3dshapes/SOT-23-6.step', (0, 0, 0), (0, 0, 0)),
    'SOT-666': (K + '/Package_TO_SOT_SMD.3dshapes/SOT-666.step', (0, 0, 0), (0, 0, 0)),
    'SOD-123_L2.8-W1.8-LS3.7-RD': (K + '/Diode_SMD.3dshapes/D_SOD-123.step', (0, 0, 0), (0, 0, 0)),
    'SOD-123F_L2.8-W1.8-LS3.7-RD': (K + '/Diode_SMD.3dshapes/D_SOD-123F.step', (0, 0, 0), (0, 0, 0)),
    'CRYSTAL-SMD_L3.2-W1.5-FC-135R32.7680KF-A3': (K + '/Crystal.3dshapes/Crystal_SMD_3215-2Pin_3.2x1.5mm.step', (0, 0, 0), (0, 0, 0)),
    'CONN-SMD_2P-P1.25_DEALON_1.25-2PWB': (K + '/Connector_JST.3dshapes/JST_GH_SM02B-GHS-TB_1x02-1MP_P1.25mm_Horizontal.step', (0, 0, 0), (0, 0, 0)),
    'USB-C-SMD_TYPE-C-6PIN-2MD-073': (K + '/Connector_USB.3dshapes/USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.step', (0, 0, 0), (0, 0, 0)),
    'FPC-SMD_P0.50-16P_FGS-XJ-H2.0': (K + '/Connector_FFC-FPC.3dshapes/Hirose_FH12-16S-0.5SH_1x16-1MP_P0.50mm_Horizontal.step', (0, 0, 0), (0, 0, 90)),
    'FPC-SMD_6P-P0.50_XUNPU_FPC-05F-6PH20': (K + '/Connector_FFC-FPC.3dshapes/Hirose_FH12-6S-0.5SH_1x06-1MP_P0.50mm_Horizontal.step', (0, 0, 0), (0, 0, 0)),
    'SW-SMD_L3.0-W2.0-LS3.5': (K + '/Button_Switch_SMD.3dshapes/SW_SPST_TS-1088-xR020.step', (0, 0, 0), (0, 0, 0)),
    'LED-SMD_4P-L5.0-W5.0-BL_TC5050RGB': (K + '/LED_SMD.3dshapes/LED_SK6812_PLCC4_5.0x5.0mm_P3.2mm.step', (0, 0, 0), (0, 0, 0)),
    'HDR-TH_4P-P2.54-V-M': (K + '/Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x04_P2.54mm_Vertical.step', (3.81, 0, 0), (0, 0, 90)),
    'WIRELM-SMD_E73-2G4M08S1C': ('${KIPRJMOD}/lib/3d/E73-2G4M08S1C_box_13x18x2.step', (0, -2.0, 0), (0, 0, 0)),
    'SW-TH_SS12D07VG4': ('${KIPRJMOD}/lib/3d/SS12D07_box_8.6x3.6x3.5.step', (0, 0, 0), (0, 0, 0)),
}

BOX = """#VRML V2.0 utf8
# {name}: simple bounding box for mechanical fit ({w} x {d} x {h} mm), KiCad VRML units = 0.1 inch
Shape {{
  appearance Appearance {{ material Material {{ diffuseColor {c} }} }}
  geometry Box {{ size {sw} {sd} {sh} }}
}}
"""


def write_box(path, name, w, d, h, color='0.75 0.75 0.75', z0=0.0):
    u = 1 / 2.54   # mm -> 0.1 inch
    txt = ('#VRML V2.0 utf8\n# %s: bounding box for mechanical fit (%g x %g x %g mm)\n'
           'Transform { translation 0 0 %f children [ Shape { appearance Appearance { material Material { diffuseColor %s } } '
           'geometry Box { size %f %f %f } } ] }\n') % (name, w, d, h, (z0 + h / 2) * u, color, w * u, d * u, h * u)
    open(path, 'w').write(txt)


def main(pcbf, lib3d):
    os.makedirs(lib3d, exist_ok=True)
    write_box(os.path.join(lib3d, 'E73-2G4M08S1C_box_13x18x2.wrl'), 'Ebyte E73-2G4M08S1C', 13.0, 18.0, 2.0, '0.2 0.45 0.25')
    write_box(os.path.join(lib3d, 'SS12D07_box_8.6x3.6x3.5.wrl'), 'SS12D07 slide switch', 8.6, 3.6, 3.5)
    b = pcbnew.LoadBoard(pcbf)
    n = 0
    for fp in b.GetFootprints():
        name = str(fp.GetFPID().GetLibItemName())
        if name in MAP and fp.Models().size() == 0:
            path, off, rot = MAP[name]
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = path
            m.m_Offset = pcbnew.VECTOR3D(*off)
            m.m_Rotation = pcbnew.VECTOR3D(*rot)
            m.m_Scale = pcbnew.VECTOR3D(1, 1, 1)
            fp.Models().push_back(m)
            n += 1
    b.Save(pcbf)
    print('3D models attached to', n, 'footprints')


if __name__ == '__main__':
    main(*sys.argv[1:3])
