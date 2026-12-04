"""GND pads cut off from the main ground after routing (a fill island boxed in by later routes, which the router
counted as connected while the fill still reached the main pour) -> incroute 'pairs' plan: one pair per orphan
cluster, from its pad to the nearest pad/via of the main GND cluster.
KiCad python: python3.11 gnd_orphans.py BOARD PLAN_IN PLAN_OUT"""
import sys, json
import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.BuildConnectivity()
c = b.GetConnectivity()
pads = [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname() == 'GND']
vias = [t for t in b.GetTracks() if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND']


def cluster(item):
    return {it.m_Uuid.AsString() for it in c.GetConnectedItems(item)} | {item.m_Uuid.AsString()}


clusters = []
for p in pads:
    if not any(p.m_Uuid.AsString() in s for s in clusters):
        clusters.append(cluster(p))
main = max(clusters, key=len)
pairs = []
for s in clusters:
    if s is main:
        continue
    src = next(p for p in pads if p.m_Uuid.AsString() in s)
    cand = [o for o in pads + vias if o.m_Uuid.AsString() in main and (o.GetClass() == 'PCB_VIA' or o.HasHole() or
                                                                           o.IsOnLayer(pcbnew.F_Cu) == src.IsOnLayer(pcbnew.F_Cu))]
    dst = min(cand, key=lambda o: (o.GetPosition() - src.GetPosition()).EuclideanNorm())
    print('  orphan GND: %s pad %s -> %s' % (src.GetParentFootprint().GetReference(), src.GetNumber(),
                                             dst.GetParentFootprint().GetReference() + ' pad ' + dst.GetNumber() if dst.GetClass() == 'PAD' else 'via'))
    pairs.append(['GND', src.m_Uuid.AsString(), dst.m_Uuid.AsString()])
plan = json.load(open(sys.argv[2]))
json.dump({'rip': [], 'route': [], 'connect': {}, 'pairs': pairs, 'width': plan.get('width', {}), 'nogo': plan.get('nogo', [])}, open(sys.argv[3], 'w'), indent=1)
print('orphan GND clusters:', len(pairs))
