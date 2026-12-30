"""drive.py <tree> <label>: four profile shards at once, then a summary. Measurement only."""
import tempfile,os,subprocess,sys,pathlib
tree,label=sys.argv[1:]; here=pathlib.Path(__file__).resolve().parent; out=pathlib.Path(os.environ.get('RUNNER_TEMP') or tempfile.gettempdir())/label; out.mkdir(exist_ok=True)
sys.path[:0]=[str(pathlib.Path(tree).resolve())]
from scripts.verify_environment import prepare_git_path
prepare_git_path()
env={**os.environ,'PYTHONPATH':str(pathlib.Path(tree).resolve()/'src'),'PYTHONDONTWRITEBYTECODE':'1'}
P=[subprocess.Popen([sys.executable,'-X','utf8',str(here/'profile_v1.py'),tree,str(here/'ids.json'),f'{i}/4',str(out/f'{i}.json')],env=env,stdout=open(out/f'{i}.log','w'),stderr=subprocess.STDOUT) for i in range(4)]
for p in P: p.wait()
print('=====',label,flush=True)
subprocess.run([sys.executable,'-X','utf8',str(here/'show.py'),*[str(out/f'{i}.json') for i in range(4)]])
for i in range(4):
    t=(out/f'{i}.log').read_text(encoding='utf-8',errors='replace')
    if 'FAILED' in t or 'Error' in t: print(t[-1500:])
