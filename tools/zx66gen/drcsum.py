import json,collections,sys
for fn in sys.argv[1:]:
    d=json.load(open(fn))
    c=collections.Counter((v['type'],v['severity']) for v in d['violations'])
    print(fn.split('/')[-1], 'unconnected', len(d.get('unconnected_items',[])))
    for k,v in sorted(c.items()): print('   %-28s %-8s %d'%(k[0],k[1],v))
    errs=collections.Counter()
    for v in d['violations']:
        if v['severity']=='error':
            errs[(v['type'], v['description'][:70], ' | '.join(i['description'][:45] for i in v['items']))]+=1
    for k,n in list(errs.items())[:int(__import__('os').environ.get('N','12'))]: print('   E',n,k)
    for v in d.get('unconnected_items',[])[:8]: print('   UNC',[i['description'][:70] for i in v['items']])
