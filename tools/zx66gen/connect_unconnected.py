"""Make an incroute plan that connects every pad KiCad reports as unconnected to its net's copper.
python3 connect_unconnected.py DRC.json PLAN_OUT"""
import json, sys, re
d = json.load(open(sys.argv[1]))
conn = {}
for u in d.get('unconnected_items', []):
    for i in u['items']:
        m = re.match(r'Pad (\S+) \[([^\]]+)\] of (\S+)', i['description'])
        if m:
            num, net, ref = m.groups()
            conn.setdefault(net, [])
            if [ref, num] not in conn[net]:
                conn[net].append([ref, num])
            break
json.dump({'rip': [], 'route': [], 'connect': conn, 'width': {}}, open(sys.argv[2], 'w'))
print('pads to connect:', sum(len(v) for v in conn.values()))
