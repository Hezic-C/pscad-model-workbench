"""PSCAD legacy ASCII: 1-based PGB ids, 10 columns per group plus time."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np

def require(ok,msg):
    if not ok:raise ValueError(msg)
def find_index(base):
    """Use only the supplied output prefix; project metadata is not run evidence."""
    for ext in ('.inf', '.infx'):
        f = Path(str(base)+ext)
        if f.is_file() and f.stat().st_size:
            return f
    raise ValueError(f'缺少同前缀 .inf 或 .infx: {base}')

def index(inf,enc='utf-8-sig'):
    inf=Path(inf);catalog={}
    if inf.suffix.lower()=='.infx':
        root=ET.parse(inf).getroot()
        require(root.tag=='Output', '需要 EMTDC Output 索引，不接受项目元数据')
        for node in root.findall('./List[@classid="Analog"]/Analog'):
            start=int(node.attrib['index']);dim=int(node.get('dim','1'))
            full=node.attrib['name'];group,_,desc=full.rpartition(':')
            require(start>0 and 1<=dim<=100000 and desc,'无效 Analog 索引')
            for offset in range(dim):
                i=start+offset
                require(i not in catalog,'Analog 编号重叠: '+str(i))
                name=desc if dim==1 else f'{desc}:{offset+1}'
                catalog[i]={'Group':group,'Desc':name,'Units':node.get('unit','')}
    else:
        require(inf.suffix.lower()=='.inf', '仅支持 .inf 或 .infx')
        for line in inf.read_text(encoding=enc).splitlines():
            m=re.search(r'PGB\(\s*(\d+)\s*\)',line,re.I)
            if m:
                n=int(m[1]);require(n>0 and n not in catalog,'通道编号异常')
                catalog[n]=dict(re.findall(r'(\w+)="([^"]*)"',line))
    require(catalog,'无有效通道索引');return catalog

def resolve_ids(catalog,wanted):
    ids=[]
    for key in wanted:
        tag=re.fullmatch(r'PGB\((\d+)\)',key,re.I)
        if tag:
            matches=[int(tag[1])] if int(tag[1]) in catalog else []
        else:
            matches=[]
            for i,m in catalog.items():
                desc=m.get('Desc',''); group=m.get('Group','')
                aliases={desc,group+':'+desc}
                if ':' in desc and not desc.rsplit(':',1)[1].isdigit():aliases.add(desc.rsplit(':',1)[1])
                if key in aliases:matches.append(i)
        require(len(matches)==1,f'通道缺失或重名: {key}，匹配 {matches}，请核对当轮索引或用 PGB(n)')
        require(matches[0] not in ids,'多个名称指向同一通道: '+key)
        ids.append(matches[0])
    return ids

def read(inf,ids,enc='utf-8-sig',prefix=None):
    inf=Path(inf);require(len(ids)>0,'没有指定通道')
    catalog=index(inf,enc);cache={};cols=[];t=None
    for n in ids:
        require(n in catalog,'不存在 PGB '+str(n));k,j=divmod(n-1,10);base=inf.with_name(prefix) if prefix else inf.with_suffix('')
        if k not in cache:
            choices=[base.parent/(base.name+suffix+'.out') for suffix in dict.fromkeys([f'_{k+1:02d}',f'_{k+1}']+([''] if not k and max(catalog)<=10 else []))]
            files=[p for p in choices if p.is_file()];require(len(files)==1,'分片缺失或不唯一: '+str(choices))
            with files[0].open(encoding=enc) as fp:
                first=fp.readline().strip().split()
                if first:
                    try:float(first[0].replace('D','E').replace('d','e'));fp.seek(0)
                    except ValueError:pass
                a=np.loadtxt((s.replace('D','E').replace('d','e') for s in fp),ndmin=2)
            require(len(a)>1 and np.isfinite(a).all() and np.all(np.diff(a[:,0])>0),'非有限值、空数据或时间倒退')
            if t is None:t=a[:,0]
            require(np.array_equal(t,a[:,0]),'分片时间轴不同');cache[k]=a
        require(cache[k].shape[1]>j+1,'分片缺列，无法取 PGB '+str(n))
        cols.append(cache[k][:,j+1])
    return t,np.array(cols),[catalog[n] for n in ids]
