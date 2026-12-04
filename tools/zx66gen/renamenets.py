"""Rename PCB nets to the names KiCad derives from the schematic (so Update-PCB-from-Schematic is a no-op).
KiCad python: python3.11 renamenets.py BOARD.kicad_pcb NETLIST.net"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew, netcmp

def rename(board, netfile):
    sch = netcmp.kicad_net(netfile)
    pin2 = {p: n for n, ps in sch.items() for p in ps}
    votes = collections.defaultdict(collections.Counter)
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            k = (fp.GetReference(), pad.GetNumber())
            if k in pin2:
                votes[pad.GetNetname()][pin2[k]] += 1
    mapping = {old: c.most_common(1)[0][0] for old, c in votes.items() if old}
    newnets = {}
    def get(name):
        if name not in newnets:
            ni = board.FindNet(name)
            if ni is None or ni.GetNetCode() <= 0:
                ni = pcbnew.NETINFO_ITEM(board, name); board.Add(ni)
            newnets[name] = ni
        return newnets[name]
    items = []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            k = (fp.GetReference(), pad.GetNumber())
            if k in pin2:
                pad.SetNet(get(pin2[k]))
    for t in board.GetTracks():
        o = t.GetNetname()
        if o in mapping:
            t.SetNet(get(mapping[o]))
    for z in board.Zones():
        o = z.GetNetname()
        if o in mapping:
            z.SetNet(get(mapping[o]))
    return mapping

if __name__ == '__main__':
    b = pcbnew.LoadBoard(sys.argv[1])
    m = rename(b, sys.argv[2])
    b.RemoveUnusedNets(None) if hasattr(b, 'RemoveUnusedNets') else None
    b.Save(sys.argv[1])
    print('renamed', sum(1 for k, v in m.items() if k != v), 'nets')
