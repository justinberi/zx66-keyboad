"""Remove exactly the tracks KiCad's DRC reports as dangling (track_dangling), e.g. a hand fan-out stub the router
did not end up using.  KiCad python: python3.11 drop_dangling.py BOARD.kicad_pcb DRC.json"""
import sys, json
import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
d = json.load(open(sys.argv[2]))
ids = {it['uuid'] for v in d['violations'] if v['type'] == 'track_dangling' for it in v['items']}
gone = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK' and t.m_Uuid.AsString() in ids]
for t in gone:
    b.Remove(t)
b.Save(sys.argv[1])
print('dropped dangling tracks:', len(gone))
