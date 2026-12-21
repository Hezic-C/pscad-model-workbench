"""Offline functional test, not an EMTDC simulation. No PSCAD installation needed."""
from tempfile import TemporaryDirectory
from pathlib import Path
from case import stage,parse,sha,params
from waves import read,export
from run import execute
import numpy as np

def expect_failure(action):
    try:action()
    except ValueError:return
    raise RuntimeError('预期应拒绝，但未拒绝')
def check(ok):
    if not ok:raise RuntimeError('测试不通过')
with TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/'input';src.mkdir();f=src/'Demo.pscx';dest=root/'new';copy=dest/f.name
    f.write_text('''<project name="Demo"><paramlist name="Settings"><param name="PlotType" value="1"/><param name="StartType" value="0"/><param name="output_filename" value="Demo.out"/></paramlist><definitions><Definition name="Main"><schematic><User id="8" defn="master:var_switch"><paramlist><param name="Name" value="SW"/><param name="Value" value="0"/></paramlist></User></schematic><script><![CDATA[x < 2]]></script></Definition></definitions></project>''')
    orig=sha(f);plan={'include':[],'changes':[dict(page='Main',id=8,defn='master:var_switch',name='SW',key='Value',old='0',new='1')]}
    stage(f,dest,plan);check(sha(f)==orig and params(parse(copy).find('.//User'))['Value']=='1' and b'CDATA' in copy.read_bytes())
    expect_failure(lambda:stage(f,dest,plan));expect_failure(lambda:stage(copy,root/'rejected',plan))
    folder=dest/'Demo.gf46';folder.mkdir();inf=folder/'Demo.inf';inf.write_text('PGB(10) Desc="X" Group="Main" Units="V"\nPGB(11) Desc="Y" Group="Main" Units="V"')
    class Fake:
        filename=copy;dirty=True;temp_folder=folder
        def run_status(self):return None,None
        def messages(self):return []
        def output(self):return 'Status code = 0'
        def build(self):(folder/'Demo.exe').write_text('mock, not executable')
        def run(self):
            (folder/'Demo_01.out').write_text('header\n0 1 2 3 4 5 6 7 8 9 10\n1 1 2 3 4 5 6 7 8 9 20\n')
            (folder/'Demo_02.out').write_text('0 11\n1 2.1D+01\n')
    p=Fake();expect_failure(lambda:execute(p,copy,dest/'log'));p.dirty=False;execute(p,copy,dest/'log');expect_failure(lambda:execute(p,copy,dest/'again'))
    t,y,_=read(inf,[10,11]);check(y.tolist()==[[10,20],[11,21]])
    export(inf,[10,11],'utf8',None,dest/'csv',1,['0:1.1'],False);check((dest/'csv/trace.csv').is_file())
    (folder/'Demo_02.out').write_text('0 11\n2 21\n');expect_failure(lambda:read(inf,[10,11]))
    print('PASS: offline XML, guards, mock runner and split OUT; no real solver was run.')
