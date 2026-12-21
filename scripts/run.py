"""Attach only. No save, reload, launch, stop or quit. PSCAD 5.x, mhi.pscad 2.3.1."""
import argparse,json,re,time
from pathlib import Path
from case import parse,sha,need,params

def execute(p,file,log):
    root=file.parent
    need(Path(p.filename).resolve()==file,'同名工程路径不符')
    need(not p.dirty and p.run_status()==(None,None),'工程未保存或忙，停止')
    meta=json.loads((root/'stage.json').read_text(encoding='utf8'))
    need(meta['project']==file.name and Path(meta['source']).resolve()!=file,'不是独立副本')
    for rel,h in meta['hashes'].items():
        f=(root/rel).resolve();need(root in f.parents and sha(f)==h,'副本发生变化，需重新制作或人工核对: '+rel)
    folder=Path(p.temp_folder).resolve();need(root in folder.parents,'临时目录不在副本内')
    settings=params(parse(file).getroot());prefix=Path(settings['output_filename']).stem
    need(settings.get('SnapType','0')=='0' and settings.get('MrunType','0')=='0','仅支持单次且不写快照，先在独立副本上核实运行方式')
    need(settings['PlotType']=='1' and settings['StartType']=='0' and re.fullmatch(r'[\w-]+',prefix),'仅支持简单文件名前缀、冷启动、传统 OUT')
    need(not any(folder.glob('*.exe')) and not any(folder.glob('*.out')),'必须使用未编译的新副本，防止旧结果')
    log.mkdir(parents=True,exist_ok=False);started=time.time()-2
    def record(label):
        (log/(label+'.messages.txt')).write_text('\n'.join(map(str,p.messages())),encoding='utf8')
        (log/(label+'.txt')).write_text(p.output() or '',encoding='utf8')
    try:p.build()
    finally:record('build')
    need(any(f.stat().st_size and f.stat().st_mtime>=started for f in folder.glob('*.exe')),'未生成新 exe，检查 build 日志')
    need(not p.dirty and p.run_status()==(None,None),'编译后状态异常')
    try:p.run()
    finally:record('run')
    txt=(log/'run.txt').read_text(encoding='utf8');codes=re.findall(r'Status code\s*=\s*(-?\d+)',txt,re.I)
    need(codes and codes[-1]=='0' and p.run_status()==(None,None),'没有明确的本轮正常结束记录')
    outs=list(folder.glob(prefix+'_*.out'))+list(folder.glob(prefix+'.out'))
    need(outs and all(q.stat().st_size and q.stat().st_mtime>=started for q in outs),'缺少本轮波形')
    print('仿真结束；尚须核对通道、终点和物理量。',folder,'switch warnings:',txt.lower().count('maximum number of switching'))
if __name__=='__main__':
    import mhi.pscad as m
    a=argparse.ArgumentParser();a.add_argument('--port',type=int,required=True);a.add_argument('--case',type=Path);a.add_argument('--run',action='store_true');args=a.parse_args()
    app=m.connect(port=args.port,timeout=5)
    print(app.version,app.projects())
    if args.case:
        file=args.case.resolve();p=app.project(parse(file).getroot().get('name'));print(p.filename,p.dirty,p.run_status(),p.temp_folder)
        if args.run:execute(p,file,file.parent/'evidence')
    elif args.run:a.error('缺少 --case')
