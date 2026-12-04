"""JLCPCB parts search. python3 jlc.py KEYWORD [KEYWORD ...]  -> code, mpn, brand, package, stock, Basic/Extended"""
import json, sys, urllib.request, time
URL = 'https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList'


def search(kw, n=6):
    req = urllib.request.Request(URL, data=json.dumps({'keyword': kw, 'currentPage': 1, 'pageSize': n}).encode(),
                                 headers={'User-Agent': 'Mozilla/5.0', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=40) as r:
        d = json.loads(r.read().decode())
    time.sleep(0.5)
    out = []
    for c in ((d.get('data') or {}).get('componentPageInfo') or {}).get('list') or []:
        out.append({'code': c.get('componentCode'), 'mpn': c.get('componentModelEn'), 'brand': c.get('componentBrandEn'),
                    'pkg': c.get('componentSpecificationEn'), 'stock': c.get('stockCount'),
                    'lib': {'base': 'Basic', 'expand': 'Extended'}.get(c.get('componentLibraryType'), c.get('componentLibraryType')),
                    'desc': (c.get('describe') or c.get('erpComponentName') or '')[:70]})
    return out


if __name__ == '__main__':
    for kw in sys.argv[1:]:
        res = search(kw)
        print('##', kw)
        for r in res[:4]:
            print('  ', r)
