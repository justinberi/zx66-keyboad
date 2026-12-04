"""Build complete KiCad projects (sch + pcb + libs) from the EasyEDA Pro .epru.

KiCad python:  python3.11 build_port.py ZX66.epru OUTROOT
Layout:
  OUTROOT/lib/zx66.pretty, OUTROOT/lib/zx66.kicad_sym
  OUTROOT/<board>/<board>.{kicad_pro,kicad_sch,kicad_pcb,kicad_dru}, fp-lib-table, sym-lib-table
"""
import sys, os, json, shutil, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epru
import pcbnew
import epru2kicad_pcb as P
import epru2kicad_sch as S
import mkpro

HERE = os.path.dirname(os.path.abspath(__file__))
DIRNAMES = {'core-nrf52': 'core-nrf52', 'Left': 'left', 'Right': 'right'}


def write_tables(d, librel):
    with open(os.path.join(d, 'fp-lib-table'), 'w') as fh:
        fh.write('(fp_lib_table\n  (version 7)\n  (lib (name "zx66")(type "KiCad")(uri "${KIPRJMOD}/%s/zx66.pretty")(options "")(descr "zx66 footprints (ported from EasyEDA + Choc v2)"))\n)\n' % librel)
    with open(os.path.join(d, 'sym-lib-table'), 'w') as fh:
        fh.write('(sym_lib_table\n  (version 7)\n  (lib (name "zx66")(type "KiCad")(uri "${KIPRJMOD}/%s/zx66.kicad_sym")(options "")(descr "zx66 symbols (ported from EasyEDA)"))\n)\n' % librel)


def main(src, outroot):
    docs = epru.load(src)
    boards = {d['uuid']: d['title'] for d in docs if d['type'] == 'BOARD'}
    schs = {d['uuid']: d for d in docs if d['type'] == 'SCH'}
    libdir = os.path.join(outroot, 'lib')
    os.makedirs(libdir, exist_ok=True)
    pretty = os.path.join(libdir, 'zx66.pretty')
    os.makedirs(pretty, exist_ok=True)

    # ---- schematics
    sc = S.SchConverter(docs)
    manifest = {}
    for page in [d for d in docs if d['type'] == 'SCH_PAGE']:
        sch = schs[page['meta']['schematic']]
        bname = boards.get(sch['meta'].get('board'), sch['title'])
        lib_syms, items, paper, inst = sc.convert_page(page, bname)
        bdir = os.path.join(outroot, DIRNAMES[bname])
        os.makedirs(bdir, exist_ok=True)
        fn = os.path.join(bdir, DIRNAMES[bname] + '.kicad_sch')
        root = sc.write_sch(fn, DIRNAMES[bname], lib_syms, items, paper, 'ZX66 ' + bname)
        manifest[bname] = {'root': root, 'symbols': {ref: u for (u, ref, val, fp) in sc.symbols_out if not ref.startswith('#')},
                           'values': {ref: val for (u, ref, val, fp) in sc.symbols_out if not ref.startswith('#')}}
    S.write_symbol_lib(os.path.join(libdir, 'zx66.kicad_sym'), sc.used_syms)

    # ---- schematic netlists -> PCB net names (so the PCB matches "Update PCB from Schematic")
    import netcmp
    cli = os.environ.get('KICAD_CLI', 'kicad-cli')
    schnets = {}
    for bname, dn in DIRNAMES.items():
        bdir = os.path.join(outroot, dn)
        netf = os.path.join(bdir, dn + '.net')
        subprocess.run([cli, 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', netf, os.path.join(bdir, dn + '.kicad_sch')],
                       check=True, capture_output=True)
        schnets[bname] = netcmp.kicad_net(netf)
        os.remove(netf)

    # ---- PCBs
    pc = P.Converter(docs)
    saved_fps = set()
    for d in docs:
        if d['type'] != 'PCB':
            continue
        bname = boards.get(d['meta'].get('board'), d['title'])
        pin2sch = {p: n for n, ps in schnets[bname].items() for p in ps}
        pcbn = netcmp.epru_pcb_nets(src, bname)
        netmap = {}
        for n, ps in pcbn.items():
            names = [pin2sch[p] for p in ps if p in pin2sch]
            if names:
                netmap[n] = max(set(names), key=names.count)
        pc.netmap = netmap
        board = pc.convert_pcb(d)
        # pads the schematic marks as single-pin "unconnected-(...)" nets
        for fp in board.GetFootprints():
            for pad in fp.Pads():
                key = (fp.GetReference(), pad.GetNumber())
                if pad.GetNetCode() <= 0 and key in pin2sch and pad.GetNumber():
                    nn = board.FindNet(pin2sch[key])
                    if nn is None:
                        nn = pcbnew.NETINFO_ITEM(board, pin2sch[key]); board.Add(nn)
                    pad.SetNet(nn)
        syms = manifest[bname]['symbols']
        missing = []
        for fp in board.GetFootprints():
            ref = fp.GetReference()
            libname = fp.GetFPID().GetLibItemName().wx_str() if hasattr(fp.GetFPID().GetLibItemName(), 'wx_str') else str(fp.GetFPID().GetLibItemName())
            sname = S.safe_name(libname)
            fp.SetFPID(pcbnew.LIB_ID('zx66', sname))
            if ref in syms:
                fp.SetPath(pcbnew.KIID_PATH('/' + syms[ref]))
                fp.SetValue(manifest[bname]['values'][ref])
            else:
                fp.SetBoardOnly(True)
                missing.append(ref)
            # save a library copy (unplaced, front side) once per footprint name
            if sname not in saved_fps and not ref.startswith('PAD_'):
                lib_fp = pcbnew.FOOTPRINT(fp)
                if lib_fp.IsFlipped():
                    lib_fp.Flip(lib_fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
                lib_fp.SetOrientationDegrees(0)
                lib_fp.SetPosition(pcbnew.VECTOR2I(0, 0))
                for pad in lib_fp.Pads():
                    pad.SetNetCode(0)
                lib_fp.SetReference('REF**')
                lib_fp.SetPath(pcbnew.KIID_PATH())
                lib_fp.Reference().SetPosition(pcbnew.VECTOR2I(0, pcbnew.FromMM(-3)))
                pcbnew.PCB_IO_KICAD_SEXPR().FootprintSave(pretty, lib_fp)
                saved_fps.add(sname)
        nsnap = P.snap_outline(board)
        P.fill_zones(board)
        bad, total = P.check_connectivity(board)
        bdir = os.path.join(outroot, DIRNAMES[bname])
        fn = os.path.join(bdir, DIRNAMES[bname] + '.kicad_pcb')
        board.Save(fn)
        # the original EasyEDA design routes 6 mil (0.15 mm) from the LED cut-outs; keep its rule so DRC reflects the source
        mkpro.write_pro(os.path.join(bdir, DIRNAMES[bname] + '.kicad_pro'), rules_override={'min_copper_edge_clearance': 0.15})
        shutil.copy(os.path.join(HERE, 'zx66.kicad_dru'), os.path.join(bdir, DIRNAMES[bname] + '.kicad_dru'))
        write_tables(bdir, os.path.relpath(libdir, bdir))
        print(bname, dict(pc.stats), 'dangling %d/%d' % (bad, total), 'board-only:', missing, '->', fn)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
