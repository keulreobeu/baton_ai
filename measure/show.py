import json,sys,collections
T={};w=[]
for f in sys.argv[1:]:
    d=json.load(open(f)); T.update(d['tests']); w.append((round(d['wall'],1),d['bad']))
tot=sum(x['s'] for x in T.values()); print('shards',w,'tests',len(T),'sum %.1f'%tot)
K=collections.Counter();N=collections.Counter();M=collections.Counter();MN=collections.Counter()
for i,x in T.items():
    M[i.split('.')[1]]+=x['s']; MN[i.split('.')[1]]+=1
    for k,v in x.items():
        if k.startswith('n '): N[k[2:]]+=v
        elif k!='s': K[k]+=v
print('git total %.1f n %d'%(sum(v for k,v in K.items() if k.startswith('git ')),sum(v for k,v in N.items() if k.startswith('git '))))
for k,v in K.most_common(22): print('  %-18s %7.1fs n=%d'%(k,v,N[k]))
for k,v in M.most_common(): print('  %-24s %7.1fs tests=%d'%(k,v,MN[k]))
import os
for f in sys.argv[1:]:
    if os.path.exists(f+'.why'): W=globals().setdefault('W',collections.Counter()); W.update(json.load(open(f+'.why')))
for k,v in globals().get('W',collections.Counter()).most_common(22): print('  why',v,k)
for i,x in sorted(T.items(),key=lambda z:-z[1]['s'])[:25]: print('  %6.1f %s'%(x['s'],i[6:]))
