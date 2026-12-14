"""Process boundary for the same compiled policy. No labels, routes or scenario fields."""
from collections import namedtuple
from pathlib import Path
import subprocess
import os

EXE=Path(__file__).resolve().parents[2]/'build/regional/control/Messages.exe'
Vote=namedtuple('Vote','west east w_fill e_fill w_forward w_reverse e_forward e_reverse w_conf e_conf w_alert e_alert')


class Local:
    def __init__(self,exe=None):
        self.server=subprocess.Popen([str(exe or EXE)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,
                                     encoding='ascii',bufsize=1,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)

    def ask(self,frame):
        self.server.stdin.write(frame+'\n')
        self.server.stdin.flush()
        answer=self.server.stdout.readline().strip()
        if not answer:raise RuntimeError('Missing policy response')
        return answer

    def reset(self,split,span,storage,seconds):
        line=f"INIT {split} {span} "+','.join(map(str,storage))+' '+','.join(map(str,seconds))
        if self.ask(line)!='OK':raise RuntimeError('Policy not ready')
        self.start=line

    def observe(self,w,e,moments):
        self.line=' '.join([str(w),str(e)]+[','.join(map(str,r)) for r in moments])
        self.response=self.ask(self.line)
        return Vote(*(int(x) if i in (0,1,10,11) else float(x) for i,x in enumerate(self.response.split(','))))

    def __enter__(self):return self
    def __exit__(self,*exc):
        if self.server.poll() is None:
            self.server.stdin.write('END\n')
            self.server.stdin.flush()
        self.server.stdin.close()
        self.server.stdout.close()
        status=self.server.wait(timeout=8)
        if status and not any(exc):raise RuntimeError(f'Policy exited with status {status}')
