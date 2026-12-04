"""BOM/assembly post-processing for a generated key board (PCB + schematic, kept in sync):
 * hot-swap sockets: Value = part number (one BOM line), key name in the visible 'Key' field
 * fiducials: excluded from position files (assemblers find them on the copper/mask layers)
KiCad python: python3.11 bom_post.py BOARD_DIR NAME"""
import sys, os, re
import pcbnew

D, N = sys.argv[1], sys.argv[2]
PART = 'CPG135001S30'
pcb = os.path.join(D, N + '.kicad_pcb')
if os.path.exists(pcb):
    b = pcbnew.LoadBoard(pcb)
    for fp in b.GetFootprints():
        r = fp.GetReference()
        if re.fullmatch(r'SW\d+', r) and 'CPG135001S30' in str(fp.GetFPID().GetLibItemName()):
            if fp.GetValue() != PART:
                fp.SetField('Key', fp.GetValue()) if not fp.HasField('Key') else None
                fp.SetValue(PART)
        if r.startswith('FID'):
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_EXCLUDE_FROM_BOM)
    b.Save(pcb)
sch = os.path.join(D, N + '.kicad_sch')
if os.path.exists(sch):
    out = []
    for l in open(sch).read().split('\n'):
        if l.startswith('(symbol (lib_id "zx66:SW_Choc_V2")'):
            mv = re.search(r'\(property "Value" "([^"]*)" (\(at [^)]*\)) \(effects \(font \(size 1\.27 1\.27\)\)\)\)', l)
            if mv and mv.group(1) != PART:
                at = mv.group(2)
                l = l.replace(mv.group(0), '(property "Value" "%s" %s (effects (font (size 1.27 1.27)) (hide yes)))' % (PART, at))
                l = re.sub(r'\(property "Key" "([^"]*)" \(at [^)]*\) \(effects \(font \(size 1\.27 1\.27\)\) \(hide yes\)\)\)',
                           lambda m: '(property "Key" "%s" %s (effects (font (size 1.27 1.27))))' % (m.group(1), at), l)
        out.append(l)
    open(sch, 'w').write('\n'.join(out))
print('bom_post', N, 'done')
