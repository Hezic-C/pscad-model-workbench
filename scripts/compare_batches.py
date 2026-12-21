"""Compare two workbench batch archives without opening PSCAD or Excel."""
import argparse
import json
from pathlib import Path
import numpy as np
from wave_io import find_index, index, read, resolve_ids, require


def load(folder):
    folder=Path(folder).resolve()
    manifest=json.loads((folder/'progress.json').read_text(encoding='utf-8-sig'))
    rows={}
    for row in manifest['cases']:
        key=(row['group'],row['name'])
        require(key not in rows and row['status']=='ok',f'工况重复或没有成功：{key}')
        directory=(folder/row['folder']).resolve()
        require(directory.parent==folder and directory.is_dir(),'工况目录越界或缺失')
        rows[key]=(row,directory)
    require(rows and manifest.get('source_sha256') and manifest.get('channels'),'批次为空或元数据不全')
    if 'planned' in manifest:require(len(rows)==manifest['planned'],'有未完成工况')
    return manifest,rows


def traces(pair,channels):
    row,directory=pair
    ix=find_index(directory/'BatchWave');cat=index(ix);ids=resolve_ids(cat,channels)
    t,y,info=read(ix,ids)
    require(len(t)==row['samples'],'归档样本数与记录不符')
    meta=[(n,v.get('Group'),v.get('Desc'),v.get('Units')) for n,v in zip(ids,info)]
    return t,y,meta


def compare(baseline,candidate,atol=0.,rtol=0.):
    require(Path(baseline).resolve()!=Path(candidate).resolve(),'请选择两个不同批次')
    require(0<=atol<np.inf and 0<=rtol<np.inf,'容差必须非负、有限')
    a,x=load(baseline);b,y=load(candidate)
    require(a['source_sha256']==b['source_sha256'],'源工程哈希不同，不能做同源回归')
    require(a.get('fortran_sha256')==b.get('fortran_sha256') and all((a.get('fortran_sha256') or {}).values()),'外部源哈希不同或存在未核验的源文件')
    require(x.keys()==y.keys() and a['channels']==b['channels'],'工况集合或通道清单不同')
    channels=a['channels'];report=[]
    for key in sorted(x):
        left,right=x[key],y[key]
        for field in ('location','distance','rf','globals','params','lines_km'):
            require(left[0].get(field)==right[0].get(field),f'{key}: {field} 不同')
        ta,va,ma=traces(left,channels);tb,vb,mb=traces(right,channels)
        require(ma==mb and np.array_equal(ta,tb),f'{key}: 索引或时间轴不同，拒绝对齐或截断')
        for name,u,v in zip(channels,va,vb):
            d=np.abs(v-u);j=int(np.argmax(d))
            bad=int(np.count_nonzero(~np.isclose(v,u,atol=atol,rtol=rtol)))
            report.append(dict(group=key[0],case=key[1],channel=name,max_abs=float(d[j]),time_s=float(ta[j]),outside=bad))
    return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description='比较两个同源批次的原始 OUT；默认要求逐点一致。')
    ap.add_argument('baseline',type=Path);ap.add_argument('candidate',type=Path)
    ap.add_argument('--atol',type=float,default=0);ap.add_argument('--rtol',type=float,default=0)
    args=ap.parse_args();report=compare(args.baseline,args.candidate,args.atol,args.rtol)
    for r in report:print(json.dumps(r,ensure_ascii=False))
    raise SystemExit(int(any(r['outside'] for r in report)))
