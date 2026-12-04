"""LCSC lookups. python3 lcsc.py detail C123 [C456 ...] | search KEYWORD"""
import json, sys, urllib.request, urllib.parse, time, os
UA = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lcsc')


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def detail(code):
    f = os.path.join(CACHE, code + '.json')
    if os.path.exists(f):
        return json.load(open(f))
    d = get('https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=' + code).get('result')
    json.dump(d, open(f, 'w'))
    time.sleep(0.4)
    return d


def summary(d):
    if not d:
        return None
    return {'code': d.get('productCode'), 'mpn': d.get('productModel'), 'brand': d.get('brandNameEn'), 'pkg': d.get('encapStandard'),
            'stock': d.get('stockNumber'), 'desc': d.get('productIntroEn') or d.get('productNameEn'), 'jlc': d.get('isEnvironment')}


if __name__ == '__main__':
    if sys.argv[1] == 'detail':
        for c in sys.argv[2:]:
            try:
                print(json.dumps(summary(detail(c)), ensure_ascii=False))
            except Exception as e:
                print(c, 'ERROR', e)
    else:
        kw = ' '.join(sys.argv[2:])
        for url in ('https://wmsc.lcsc.com/ftps/wm/search/global?keyword=' + urllib.parse.quote(kw),):
            try:
                d = get(url)
                print(json.dumps(d)[:1500])
            except Exception as e:
                print('ERR', url, e)
