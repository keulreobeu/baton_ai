"""profile_v1.py <tree> <ids.json> <i/n> <out.json>: per test, where its time goes. Measurement only."""
import sys,os,time,json,unittest,subprocess,sqlite3,shutil,collections,threading,tempfile
tree,ids,sh,out=sys.argv[1:]; ids=json.load(open(ids)); out=os.path.abspath(out); os.chdir(tree); sys.path[:0]=[os.path.join(os.getcwd(),'src'),os.getcwd()]
import baton.orchestrator as o
have=[i for i in ids if i.rsplit('.',2)[0] not in o.SLOW_TESTS or i in o.SAMPLE_TESTS]
i,n=map(int,sh.split('/')); mine=sorted(have)[i::n]
C=collections.Counter(); depth=threading.local()
def timed(kind,f,sub=None):
    def w(*a,**k):
        if getattr(depth,'d',0): return f(*a,**k)
        depth.d=1; t=time.perf_counter()
        try: return f(*a,**k)
        finally:
            depth.d=0; d=time.perf_counter()-t; kk=kind
            if sub: kk=sub(a,k)
            C[kk]+=d; C['n '+kk]+=1
    return w
def what(a,k):
    x=a[0] if a else k.get('args'); x=[str(z) for z in x] if not isinstance(x,(str,bytes)) else [str(x)]
    b=os.path.basename(x[0]).lower().split('.')[0]
    if b!='git': return 'proc '+('python' if 'python' in b else b)
    y=x[1:]
    while y and y[0].startswith('-'): y=y[2:] if y[0] in('-C','-c') else y[1:]
    return 'git '+(y[0] if y else '?')
import tests
if os.environ.get('BATON_V1_QUICK_GIT')=='1':
    from tests import quick_git as q; q.real_run=timed('p',q.real_run,what); subprocess.run=timed('quick',q.run); 
    def nest(f):
        def w(*a,**k):
            d=getattr(depth,'d',0); depth.d=0
            try: return f(*a,**k)
            finally: depth.d=d
        return w
    q.real_run=nest(q.real_run)
    real_answer=q.answer; WHY=collections.Counter()
    def answer(root,words):
        try: return real_answer(root,words)
        except Exception as e: WHY[' '.join(words[:3])[:40]+' | '+type(e).__name__+' '+str(e)[:40]]+=1; raise
    q.answer=answer
    import atexit; atexit.register(lambda: open(out+'.why','w').write(json.dumps(WHY)))
else: subprocess.run=timed('p',subprocess.run,what)
shutil.rmtree=timed('rmtree',shutil.rmtree); shutil.copytree=timed('copytree',shutil.copytree)
real=sqlite3.connect
class Cn(sqlite3.Connection): pass
for m in('execute','executescript','commit','__exit__','close','executemany'): setattr(Cn,m,timed('sqlite',getattr(sqlite3.Connection,m)))
def con(*a,**k):
    if k.get('factory') is None: k['factory']=Cn
    return real(*a,**k)
sqlite3.connect=timed('sqlite connect',con)
time.sleep=timed('sleep',time.sleep)
R={}
class Res(unittest.TextTestResult):
    def startTest(s,t): super().startTest(t); C.clear(); s.t0=time.perf_counter()
    def stopTest(s,t): super().stopTest(t); R[t.id()]={'s':time.perf_counter()-s.t0,**C}
t=time.perf_counter()
r=unittest.TextTestRunner(resultclass=Res,verbosity=0).run(unittest.defaultTestLoader.loadTestsFromNames(mine))
json.dump({'wall':time.perf_counter()-t,'bad':len(r.failures)+len(r.errors),'tests':R},open(out,'w'))
