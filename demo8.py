"""One isolated interpreter per robot. Only local views are sent on stdin."""
import sys,subprocess
from pathlib import Path
if __name__=='__main__' and sys.argv[1:2]==['worker']:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
from rollout7 import ROOT,runtime,load,Student,read_view,encode,json,episode

folder=ROOT/'checkpoints/dagger'
class Isolated(runtime.RobotProcess):
    def __init__(self,name):
        self.timeout=45
        self.responses=runtime.Queue()
        self.process=subprocess.Popen([sys.executable,'-I','-X','utf8',str(Path(__file__).resolve()),'worker'],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf8',bufsize=1)
        self.reader=runtime.Thread(target=self._read,daemon=True)
        self.reader.start()

if __name__=='__main__':
    if sys.argv[1:2]==['worker']:
        agent=Student(load(folder))
        for line in sys.stdin:
            print(encode(agent.decide(read_view(line))),flush=True)
    else:
        import argparse
        p=argparse.ArgumentParser()
        p.add_argument('--index',type=int,default=7,choices=range(15))
        p.add_argument('--save',type=Path)
        c=json.loads((folder/'validation_cases.json').read_text())[p.parse_args().index]
        result=episode(c,True,p.parse_args().save,isolated=Isolated)
        result.pop('cpu_s')
        print(json.dumps(result,indent=2))

