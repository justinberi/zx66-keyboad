"""DRC unconnected items -> incroute plan that re-joins every affected net in 'components' mode (joins the net's
copper islands to each other), keeping a plan's no-go areas.  python3 islands_plan.py DRC.json PLAN_IN PLAN_OUT"""
import sys, json, re
d = json.load(open(sys.argv[1]))
base = json.load(open(sys.argv[2]))
nets = []
for u in d.get('unconnected_items', []):
    for it in u['items']:
        m = re.search(r'\[([^\]]+)\]', it['description'])
        if m and m.group(1) != 'GND' and m.group(1) not in nets:
            nets.append(m.group(1))
json.dump({'rip': [], 'route': nets, 'connect': {}, 'width': base.get('width', {}), 'nogo': base.get('nogo', [])},
          open(sys.argv[3], 'w'), indent=1)
print('nets to re-join:', nets)
