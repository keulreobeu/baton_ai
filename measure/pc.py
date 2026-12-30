"""python measure/pc.py: V1 before and after on this PC. Run in the clone with its own .venv first in PATH. Measurement only."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
here=Path.cwd(); env={k:v for k,v in os.environ.items() if k!='GIT_CEILING_DIRECTORIES'}; env.update(PYTHONPATH='src',PYTHONDONTWRITEBYTECODE='1')
g=lambda *a:subprocess.run(['git',*a],check=True,capture_output=True,text=True,cwd=here).stdout.strip()
base=g('rev-parse','dc66793'); trees={'before':'e4c5059','after':'HEAD'}
for n,c in trees.items():
    if not (here.parent/n).exists(): g('worktree','add','--detach',str(here.parent/n),c)
print('python',sys.version.split()[0],'cpu',os.cpu_count(),'temp',tempfile.gettempdir()[:2],flush=True)
def one(label,tree,**more):
    r=subprocess.run([sys.executable,'-X','utf8',str(here/'measure/v1time2.py'),'run',base,str(here/'measure/ids.json'),'split'],cwd=here.parent/tree,env={**env,**more},capture_output=True,text=True,encoding='utf-8')
    try: d=json.loads(r.stdout); print(label,{k:d[k] for k in('seconds','planning','selected','left_out','status','complete','tests')},[x[-500:] for x in d['failed_output']],flush=True)
    except ValueError: print(label,'ERROR',r.stderr[-800:],flush=True)
one('before','before')
for _ in range(3): one('after','after')
for _ in range(2): one('after, real git','after',M_QUICK='0')
one('before','before')
one('after','after')
subprocess.run([sys.executable,'-X','utf8','measure/drive.py',str(here.parent/'after'),'v1-profile'],env={**env,'BATON_V1_QUICK_GIT':'1'},cwd=here)
