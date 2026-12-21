"""Read-only mapping: project definitions, selected local source signatures, generated calls."""
import argparse,json,re
from pathlib import Path
from case import parse,sha,params

HOOKS=('hy_state','hy_cmd','hy_eq','hy_id','hy_nlc','hy_fire')

def statements(text):
    start=0;buffer=''
    for i,raw in enumerate(text.splitlines(),1):
        if raw[:1] in ('*','!') or re.match(r'^[cC]\s',raw):continue
        line=raw.split('!',1)[0].strip()
        if not line:continue
        if not buffer:start=i
        buffer+=line.lstrip('&').strip()
        if buffer.endswith('&'):
            buffer=buffer[:-1];continue
        yield start,buffer
        buffer=''

def calls(text,prefix,kind='call'):
    for n,line in statements(text):
        for m in re.finditer(r'\b'+kind+r'\s+([a-z_]\w*)\s*\(',line,re.I):
            name=m[1].lower()
            if not name.startswith(prefix.lower()):continue
            depth=1;args=[];begin=m.end()
            for j in range(begin,len(line)):
                ch=line[j]
                if ch=='(':depth+=1
                if ch==')':depth-=1
                if (depth==1 and ch==',') or depth==0:
                    if j>begin:args.append(line[begin:j].strip())
                    begin=j+1
                if depth==0:break
            if depth==0:yield dict(line=n,name=name,args=args,arity=len(args))

def inspect(project,source=None,build=None,prefix='hy_',strict=False):
    path=Path(project).resolve();root=parse(path).getroot();cfg=params(root)
    refs=[n.get('url','') for n in root.iter('Resource') if n.get('classid')=='SourceResource']
    included=[n.get('url','') for n in root.iter('Resource') if n.get('classid')=='SourceResource' and params(n).get('include','true').lower()!='false']
    defs=[];sources=[];generated=[];issues=[];sig={};used={}
    for d in root.findall('./definitions/Definition'):
        for u in d.findall('./schematic/User'):
            used.setdefault(u.get('defn','').split(':')[-1],[]).append({'page':d.get('name'),'id':u.get('id'),'disabled':u.get('disable')})
    for d in root.findall('./definitions/Definition'):
        for seg in d.iter('segment'):
            for c in calls(''.join(seg.itertext()),prefix):
                defs.append(dict(c,definition=d.get('name'),definition_id=d.get('id'),segment=seg.get('name'),instances=used.get(d.get('name'),[])))
    if source:
        src=Path(source).resolve();hits=[p for p in included if (path.parent/p).resolve()==src]
        if len(hits)!=1:issues.append('指定源未被唯一引用：'+str(src))
        for c in calls(src.read_text(encoding='utf-8-sig'),prefix,'subroutine'):
            if c['name'] in sig:issues.append('重名子程序 '+c['name'])
            sig[c['name']]=c['arity'];sources.append(c)
    if build:
        directory=Path(build).resolve()
        if not directory.is_dir():raise ValueError('不存在的构建目录')
        for file in sorted(directory.glob('*.f')):
            if file.is_symlink():continue
            for c in calls(file.read_text(encoding='utf-8-sig',errors='replace'),prefix):generated.append(dict(c,file=file.name))
        if not generated:issues.append('未在指定目录的 .f 中找到匹配调用')
    if strict:
        if prefix!='hy_' or not source:raise ValueError('--hybi 要求 --source 及默认前缀')
        if sum(Path(p).name.lower() in ('bi_frt.f90','active_injection.f90') for p in refs)>1:issues.append('两套同名接口并存')
        for label,rows in [('定义',defs),('外部源',sources)]+([('生成代码',generated)] if build else []):
            missing=sorted(set(HOOKS)-{c['name'] for c in rows})
            if missing:issues.append(label+'缺少 '+','.join(missing))
    if source:
        for c in defs+generated:
            if sig.get(c['name'])!=c['arity']:issues.append('实参数或符号不匹配 '+str(c))
    return {'project':str(path),'project_sha256':sha(path),'settings':{k:cfg.get(k) for k in ('StartType','SnapType','time_step','sample_step','time_duration')},'resource_urls':refs,'included_sources':included,'source_sha256':sha(src) if source else None,'definitions':defs,'signatures':sources,'generated':generated,'issues':issues,'scope':'仅静态线索；未证明实例激活、类型、顺序、链接或仿真。'}

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('project',type=Path);a.add_argument('--source',type=Path);a.add_argument('--build',type=Path);a.add_argument('--prefix',default='hy_');a.add_argument('--hybi',action='store_true');p=a.parse_args()
    result=inspect(p.project,p.source,p.build,p.prefix,p.hybi);print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(int(bool(result['issues'])))
