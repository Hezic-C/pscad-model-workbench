"""PSCAD 5 batch runner v4: isolated work copy, direct control or XML baseline."""
from __future__ import annotations
import argparse, datetime, hashlib, json, math, os, re, shutil, sys, time, uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from time import perf_counter as clock
from lxml import etree as LX
import numpy as np
import openpyxl
from openpyxl.styles import Font
from wave_io import read, index, find_index, resolve_ids

def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)

def read_xml(path):
    with open(path, "rb") as fp:
        raw = fp.read()
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace")


def parse_copy(xml):
    parser=LX.XMLParser(strip_cdata=False,resolve_entities=False,no_network=True)
    root=LX.fromstring(xml.encode('utf8'),parser)
    require(root.tag=='project' and not root.getroottree().docinfo.doctype,'只处理普通 PSCAD 工程 XML')
    return root

def change_value(node,key,val):
    fields=[p for p in node.findall('./paramlist/param') if p.get('name')==key]
    require(len(fields)==1 and 'value' in fields[0].attrib,'字段缺失或重名: '+str(key))
    fields[0].set('value',str(val))

def apply_case(base_xml,case):
    root=parse_copy(base_xml)
    for (cid,key),v in case['_edits'].items():
        nodes=root.findall('.//User[@id="'+cid+'"]')
        require(len(nodes)==1,'元件缺失或 ID 重复: '+cid)
        change_value(nodes[0],key,v)
    for key,v in case['globals'].items():
        subs=[n for n in root.findall('.//Sub[@classid="GlobalSubstitution"]') if params(n).get('name')==key]
        require(len(subs)==1,'全局变量缺失或重名: '+key)
        change_value(subs[0],'value',v)
    text=LX.tostring(root,encoding='unicode');check=ET.fromstring(text)
    actual={n.get('id'):params(n) for n in check.iter('User')}
    gs={params(n)['name']:params(n)['value'] for n in check.findall('.//Sub[@classid="GlobalSubstitution"]')}
    require(all(actual[cid][key]==str(v) for (cid,key),v in case['_edits'].items()),'XML 元件回读不符')
    require(all(gs[key]==str(v) for key,v in case['globals'].items()),'XML 全局变量回读不符')
    return text

def num(x):
    v=float(x);require(math.isfinite(v),'非有限数值')
    return format(v,'.15g')

def expand_groups(spec):
    """把 sweeps / cases 展开成 [{name, sheet, cases:[{...}]}]。"""
    groups = []

    for sw in spec.get("sweeps", []):
        dist = sw.get("distance") or {}
        g = {"name": sw["name"], "sheet": sw.get("sheet") or "对比",
             "location": sw.get("location"), "rf": sw.get("rf"),
             "var": dist.get("var"), "complement": dist.get("complement"),
             "total": dist.get("total"), "distances": dist.get("list") or [],
             "cases": []}
        require(g['var'] or any('{distance}' in str(v) for v in (sw.get('params') or {}).values()),'距离扫描没有绑定变量或参数占位符')
        if g['complement']:
            require(g['var'] and g['var']!=g['complement'] and g['total'] is not None,'互补扫描需两个不同变量和总长')
        for key in (g['var'],g['complement']):
            require(not key or key not in sw.get('globals',{}),'扫描与 globals 重复定义: '+str(key))
        for d in g['distances']:
            require(math.isfinite(float(d)) and float(d)>0,'线路分段距离须为正')
            if g['total'] is not None:require(float(d)<float(g['total'])<math.inf,'距离须小于有限总长')
            globals_ = dict(sw.get("globals", {}))
            if g["var"]:
                globals_[g["var"]] = num(d)
            if g["complement"] and g["total"] is not None:
                globals_[g["complement"]] = num(float(g["total"]) - float(d))
            # 可选：直接改元件参数（用于没有全局变量的模型），支持 {distance} 占位
            params = {}
            for cid, kv in (sw.get("params") or {}).items():
                params[str(cid)] = {
                    k: (str(v).replace("{distance}", num(d)) if isinstance(v, str) else v)
                    for k, v in kv.items()}
            g["cases"].append({"name": "D%skm" % num(d),
                               "distance": d,
                               "location": g["location"],
                               "rf": g["rf"],
                               "globals": globals_,
                               "params": params})
        groups.append(g)

    if spec.get("cases"):
        g = {"name": spec.get("cases_name") or "显式工况",
             "sheet": spec.get("sheet") or "对比", "cases": []}
        for i, c in enumerate(spec["cases"], 1):
            g["cases"].append({"name": c.get("name") or "case%02d" % i,
                               "distance": c.get("distance"),
                               "location": c.get("location"),
                               "rf": c.get("rf"),
                               "globals": c.get("globals") or {},
                               "params": c.get("params") or {}})
        groups.append(g)

    if not groups:
        raise RuntimeError("spec 里既没有 sweeps 也没有 cases")
    return groups


# ---------------------------------------------------------------- PSCAD 连接
def valid_stem(stem):
    """PSCAD 工程名规则：字母开头，仅字母/数字/下划线，≤30 字符。"""
    s = re.sub(r'[^A-Za-z0-9_]', '_', stem)
    s = s.lstrip('_0123456789')
    return (s or 'PscadProject')[:30]


def safe_save(wb, path, retries=3):
    for _ in range(retries):
        try:
            wb.save(path)
            return path
        except PermissionError:
            time.sleep(2)
    tmp = path + ".tmp.xlsx"
    wb.save(tmp)
    try:
        os.replace(tmp, path)
        return path
    except PermissionError:
        alt = path[:-5] + "_新.xlsx"
        os.replace(tmp, alt)
        print("    [警告] 目标文件被占用（可能正在预览），已另存: %s" % alt)
        return alt


def sheet_titles(group,channels):
    used=set();titles=[]
    for key in channels:
        label=group['sheet'] if len(channels)==1 else key
        base=re.sub(r'[\\/:?*\[\]\x00-\x1f]','_',label).strip(" '")[:31].strip("'") or 'wave'
        title=base;i=1
        while title.casefold() in used:
            i+=1;suffix='_'+str(i);title=base[:31-len(suffix)]+suffix
        used.add(title.casefold());titles.append(title)
    return titles

def write_excel(group, channels, results, path):
    """results: [{case_name, distance, times, values:{ch: [..]}}]"""
    wb = openpyxl.Workbook()
    single = len(channels) == 1
    wb.remove(wb.active)      # 多通道时不要留下空白的默认工作表

    require(results and len(results)<=16383 and len(results[0]['times'])+5+len(results)<=1048576,'Excel 容量不足，请拆分工况或缩短窗口')
    for ch,title in zip(channels,sheet_titles(group,channels)):
        ws = wb.create_sheet(title)

        header = ["time_s"]
        for r in results:
            label = r["case_name"]
            header.append("%s_%s" % (ch, label) if single else label)
        ws.append(header)
        for cell in ws[1]:cell.data_type='s' 

        n = len(results[0]["times"])
        require(all(np.array_equal(r["times"], results[0]["times"]) for r in results), "不同工况时间轴不一致，拒绝截断")
        for i in range(n):
            ws.append([results[0]["times"][i]] + [r["values"][ch][i] for r in results])

        ws.column_dimensions["A"].width = 12
        for c in "BCDEFGHIJKLMN"[:len(results)]:
            ws.column_dimensions[c].width = 13
        ws.freeze_panes = "B2"

        row = n + 3
        ws.cell(row=row, column=1, value="工况说明").font = Font(bold=True)
        note = group["name"]
        if group.get("location") is not None:
            note += "｜档位 %s" % group["location"]
        if group.get("rf") is not None:
            note += "｜过渡电阻 %s Ω" % group["rf"]
        if group.get("var"):
            note += "｜%s = %s km" % (group["var"], group.get("distances"))
        ws.cell(row=row + 1, column=1, value=note).data_type="s"
        for j, t in enumerate(["列名", "%s 最小值" % ch, "谷值时刻 (s)"], 1):
            ws.cell(row=row + 2, column=j, value=t).font = Font(bold=True)
        for k, r in enumerate(results):
            v = r["values"][ch]
            label = r["case_name"]
            ws.cell(row=row + 3 + k, column=1, value=label).data_type="s"
            ws.cell(row=row + 3 + k, column=2, value=round(min(v), 3))
            ws.cell(row=row + 3 + k, column=3,
                    value=round(r["times"][v.index(min(v))], 6))

    os.makedirs(os.path.dirname(path), exist_ok=True)
    return safe_save(wb, path)


# ---------------------------------------------------------------- 主流程

def params(n):
    return {p.get('name'):p.get('value') for p in n.findall('./paramlist/param')}

def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def component_id(x):
    return str(int(x))

LOG_NAMES=('poles.txt','active_injection_log.txt')

def source_fingerprints(src,xml):
    # Only project-relative, included, local Fortran resources. Do not follow external paths.
    result={}
    for node in ET.fromstring(xml).iter('Resource'):
        if node.get('classid')!='SourceResource' or params(node).get('include','true').lower()=='false':continue
        label=node.get('url','');rel=Path(label)
        if rel.suffix.lower() not in ('.f90','.f','.for'):continue
        result[label]=None
        if rel.anchor or '..' in rel.parts or '$' in label or ':' in label:continue
        f=src.parent/rel
        if src.parent in f.resolve().parents and not f.is_symlink() and f.is_file():result[label]=digest(f)
    return result

def safe_log_path(folder,name):
    require(name in LOG_NAMES,'controller_log 只接受 poles.txt 或 active_injection_log.txt')
    f=folder/name
    require(folder.resolve()==folder and not f.is_symlink() and f.resolve()==f,'拒绝重定向日志或目录')
    if f.exists():require(f.is_file() and f.stat().st_nlink==1,'不是单一普通日志文件')
    return f

def rotate_log(folder,name,dst):
    f=safe_log_path(folder,name)
    if f.exists():
        old=folder/('prior_log_'+dst.name);old.mkdir(exist_ok=False)
        require(old.resolve()==old and old.parent==folder,'旧日志归档目录异常')
        f.rename(old/name)

def archive_log(folder,name,dst,wall):
    f=safe_log_path(folder,name)
    require(f.is_file() and f.stat().st_size>0 and f.stat().st_mtime>=wall-.1,'未发现本工况新写入的控制日志: '+name)
    out=safe_log_path(dst,name)
    with f.open('rb') as inp,out.open('xb') as copy:shutil.copyfileobj(inp,copy)
    stamp=digest(out);require(stamp==digest(f),'日志仍在写入或拷贝不完整')
    return {'file':name,'sha256':stamp,'bytes':out.stat().st_size,'scope':'raw-only'}

def check_profile(spec,nodes,cases,tree):
    profile=spec.get('profile');log=spec.get('controller_log')
    require(log is None or log in LOG_NAMES,'controller_log 文件名不合法')
    require(profile in (None,'hybi-frt'),'未知 profile')
    if profile!='hybi-frt':return
    require(log=='poles.txt','hybi-frt 要求独立归档 poles.txt')
    refs=[Path(n.get('url','')).name.lower() for n in tree.iter('Resource') if n.get('classid')=='SourceResource' and params(n).get('include','true').lower()!='false']
    require(refs.count('bi_frt.f90')==1 and 'active_injection.f90' not in refs,'不是预期的单一穿越控制源')
    ids=('1047274560','402003913')
    for cid,label in zip(ids,('PTG','PTP')):
        node=nodes.get(cid)
        require(node is not None and node.get('defn')=='master:var_switch' and params(node).get('Name')==label and node.get('disable')!='true','HyBi 开关不匹配: '+label)
    for c in cases:
        vals=[str(c['params'].get(cid,{}).get('Value')) for cid in ids]
        require(c.get('location') is None and vals in (['0','0'],['1','0'],['0','1']),'每例需明确 PTG/PTP 两个 Value，且不得同时为 1')
        require(all(set(c['params'][cid])=={'Value'} for cid in ids),'不得用模板改写开关名称或范围')

def plan(spec, groups, xml, mode):
    tree=ET.fromstring(xml)
    conf=params(tree)
    require(conf.get('StartType')=='0' and conf.get('MrunType','0')=='0' and conf.get('SnapType','0')=='0', '仅支持单次冷启动且不写快照。请用独立副本核对故障时刻和冷启动总时长，见 11-ttfault.md')
    dt=float(conf['time_step']);sample=float(conf['sample_step']);end=float(conf['time_duration'])
    require(0<dt<=sample<math.inf and sample*1e-6<=end<math.inf and math.isclose(sample/dt,round(sample/dt)), '求解步长、通道步长或时长异常')
    nodes={n.get('id'):n for n in tree.iter('User')}
    require(len(nodes)==len(list(tree.iter('User'))),'原理图元件 ID 不唯一，先人工核对')
    gs={}
    for sub in tree.findall('.//Sub[@classid="GlobalSubstitution"]'):
        v=params(sub); key=v['name']
        require(key not in gs,'全局变量重名: '+key); gs[key]=v['value']
    controls=spec.get('components',{})
    cases=[c for group in groups for c in group['cases']]
    require(cases and all(g['cases'] for g in groups),'没有匹配的工况或扫描列表为空')
    check_profile(spec,nodes,cases,tree)
    for field in ('name','sheet'):
        for g in groups:
            require(g[field] and not re.search(r'[<>:"/\\|?*\[\]]',g[field]) and g[field] not in ('.','..'),'非法文件名或表名')
    require(len(set(g['name'].casefold() for g in groups))==len(groups),'工况组重名')
    for g in groups:
        require(len({c['name'] for c in g['cases']})==len(g['cases']),'工况名称重复，请使用唯一名称')
    knob=controls.get('fault_location');panel=None;reasons=[]
    def position(value):
        pos=float(value)
        require(pos.is_integer() and lo<=pos<=hi,f'档位须为整数且在 {lo}..{hi} 内')
        return int(pos)
    if any(c.get('location') is not None for c in cases):
        require(knob is not None,'缺少 components.fault_location')
        knob=component_id(knob);require(knob in nodes,'找不到档位元件 '+knob)
        opts=params(nodes[knob]);kind=nodes[knob].get('defn','').split(':')[-1]
        if kind=='var_pot' and 'NDP' in opts:
            typ='Selector';lo,hi=1,int(opts['NDP'])
        elif kind=='var' and {'Min','Max'}<=opts.keys():
            typ='Slider';lo,hi=float(opts['Min']),float(opts['Max'])
        else:raise ValueError('未知档位元件；先核对类型、范围，必要时使用 safe + params')
        require(math.isfinite(lo) and math.isfinite(hi) and lo<=hi,'档位范围错误')
        ids=[int(q.get('id')) for q in tree.findall('.//Control') if q.get('classid')==typ and q.get('link')==knob]
        field=typ.lower();other='slider' if field=='selector' else 'selector'
        require(other not in controls,'面板类型不符，应使用 components.'+field)
        if field in controls:
            explicit=int(controls[field]);require(ids.count(explicit)==1,'面板 ID 未唯一关联指定档位元件');ids=[explicit]
        if typ=='Slider' and field not in controls:reasons.append('快速滑块需明确 components.slider')
        if len(ids)==1:panel={'id':ids[0],'type':typ,'link':knob}
        else:reasons.append('面板映射不唯一')
    rf_name=spec.get('rf_global');rf_id=controls.get('rf')
    if not rf_name and rf_id is None and 'Rf' in gs and any(re.match(r'^\$\(Rf\)(?:\s*\[.*\])?$',params(n).get('ROn','')) for n in nodes.values() if 'fault_sw' in n.get('defn','')):
        rf_name='Rf'
    lines={}
    for n in nodes.values():
        v=params(n);match=re.fullmatch(r'\$\(([^)]+)\)\s*(?:\[km\])?',v.get('Length',''),re.I)
        if match and v.get('Name'):lines.setdefault(match[1],set()).add(v['Name'])
    for k,v in spec.get('gs_verify_map',{}).items():lines[k]={v}
    touched=set(); initial={}
    require(not rf_name or rf_name in gs,'rf_global 未定义: '+str(rf_name))
    for c in cases:
        c['globals']=dict(c.get('globals') or {}); edits={}
        if c['location'] is not None:
            c['location']=position(c['location']);edits[(knob,'Value')]=str(c['location'])
        if c['rf'] is not None:
            require(math.isfinite(float(c['rf'])) and float(c['rf'])>=0,'Rf 不合法')
            if rf_name:
                require(rf_id is None and rf_name not in c['globals'],'Rf 重复定义');c['globals'][rf_name]=c['rf']
            else:
                require(rf_id is not None,'缺少 rf_global 或 components.rf');reasons.append('电阻滑块');edits[(component_id(rf_id),'Value')]=str(c['rf'])
        for cid,changes in c['params'].items():
            require(isinstance(changes,dict) and changes,'直接参数映射不能为空')
            reasons.append('含直接元件参数')
            for key,val in changes.items():
                pair=(component_id(cid),key);require(pair not in edits,'参数重复定义');edits[pair]=str(val)
        for cid,key in edits:
            require(cid in nodes and nodes[cid].get('disable')!='true',f'元件缺失或被禁用: {cid}')
            require(cid in nodes and key in params(nodes[cid]),f'找不到元件/字段 {cid}.{key}')
            initial[cid,key]=params(nodes[cid])[key]
        c['_edits']=edits;touched.update(c['globals'])
    require(touched<=gs.keys(),'未定义全局变量: '+str(touched-gs.keys()))
    for c in cases:
        c['_edits']={**initial,**c['_edits']}
        c['globals']={k:str(c['globals'].get(k,gs[k])) for k in sorted(touched)}
        if panel and c['location'] is None:c['location']=position(initial[knob,'Value'])
        for k,val in c['globals'].items():
            if k in lines:require(math.isfinite(float(val)) and float(val)>0,'长度须为正数: '+k)
            if k==rf_name or k=='Rf':require(math.isfinite(float(val)) and float(val)>=0,'Rf 不合法')
    if reasons and mode=='fast':raise ValueError('请改用 safe: '+','.join(sorted(set(reasons))))
    selected='safe' if mode=='safe' or reasons else 'fast'
    return selected,panel,lines,conf


def extract_channels(base,wanted,settings=None):
    inf=find_index(base);catalog=index(inf);ids=resolve_ids(catalog,wanted)
    t,y,_=read(inf,ids)
    if settings:
        dt=float(settings['sample_step'])*1e-6; end=float(settings['time_duration'])
        require(dt>0 and abs(t[0])<dt*1e-4 and np.allclose(np.diff(t),dt,atol=dt*1e-4,rtol=1e-6) and -dt*1e-4<=end-t[-1]<dt*.99999,'时间轴不完整或采样间隔异常')
    return t.tolist(),{key:col.tolist() for key,col in zip(wanted,y)}


def verify_lines(folder,case,lines,dst):
    actual={}
    for key,val in case['globals'].items():
        for line in lines.get(key,()):
            require(Path(line).name==line,'非法线路名称');log=folder/(line+'.log')
            match=re.search(r'Segment length:\s*([\d.+Ee-]+)\s*\[m\]',read_xml(log))
            require(match and math.isclose(float(match[1])/1000,float(val),abs_tol=1e-5),'线路长度不符: '+line)
            actual[line]=float(match[1])/1000;shutil.copy2(log,dst/log.name)
    return actual


def set_panel(p,panel,location,api):
    control=p.component(panel['id'])
    if panel['type']=='Selector':
        require(isinstance(control,api.Selector),'面板对象不是 Selector')
        control.position(int(location))
    else:
        require(panel['type']=='Slider' and isinstance(control,api.Slider),'面板对象不是 Slider')
        control.value(float(location))

def run_one(p,work,folder,base_xml,case,mode,panel,lines,conf,channels,dst,api,log_name=None):
    start=clock();prefix='BatchWave';times={}
    require(Path(p.filename).resolve()==work and Path(p.temp_folder).resolve()==folder and p.run_status()==(None,None),'副本路径或状态变化')
    if mode=='safe':
        require(not p.dirty,'安全模式副本被修改，停止重载')
        xml=apply_case(base_xml,case);work.write_text(xml,encoding='utf8');p.reload()
        require(Path(p.filename).resolve()==work and Path(p.temp_folder).resolve()==folder and not p.dirty,'重载后副本状态异常')
    else:
        gs=p.global_substitution['']
        require(p.global_substitution.active_set in ('',None),'非默认全局变量组，请核实后运行')
        for key,val in case['globals'].items():
            if str(gs[key])!=val:gs[key]=val
            require(str(gs[key])==val,'全局变量回读不符: '+key)
        if panel:
            set_panel(p,panel,case['location'],api)
    times['apply_s']=clock()-start
    # Only rotate our own numeric shards. Never touch line solver .out files.
    def rotate():
        for q in folder.glob(prefix+'*.out'):
            if re.fullmatch(prefix+r'(?:_\d+)?\.out',q.name,re.I):
                old=folder/('prior_'+dst.name);old.mkdir(exist_ok=True);q.rename(old/q.name)
    rotate();before=clock()
    if mode=='safe':
        p.build()
        (dst/'build.txt').write_text(p.output() or '',encoding='utf8')
    times['build_s']=clock()-before
    if log_name:rotate_log(folder,log_name,dst)
    before=clock();wall=time.time();p.run();times['run_s']=clock()-before
    deadline=clock()+12;delay=.04;txt=''
    while True:
        status=p.run_status();txt=p.output() or ''
        codes=re.findall(r'Status code\s*=\s*(-?\d+)',txt,re.I)
        shards=[q for q in folder.glob(prefix+'*.out') if re.fullmatch(prefix+r'(?:_\d+)?\.out',q.name,re.I)]
        if status==(None,None) and codes and (codes[-1]!='0' or (shards and all(q.stat().st_size and q.stat().st_mtime>=wall-.1 for q in shards))):break
        if clock()>=deadline:
            (dst/'incomplete.txt').write_text(txt,encoding='utf8')
            raise RuntimeError('运行未正常结束或未生成新波形；请检查会话，不要重复启动')
        time.sleep(delay);delay=min(.3,delay*1.6)
    (dst/'run.txt').write_text(txt,encoding='utf8');require(codes[-1]=='0','EMTDC 异常结束: '+codes[-1])
    require((folder/(work.stem+'.exe')).is_file(),'没有本副本可执行文件')
    if log_name:times['controller_log']=archive_log(folder,log_name,dst,wall)
    ix=find_index(folder/prefix)
    for q in shards+[ix]:shutil.copy2(q,dst/q.name)
    catalog=index(dst/ix.name);ids=resolve_ids(catalog,channels)
    times['index_file']=ix.name
    times['channel_map']={ch:{'PGB':i,**catalog[i]} for ch,i in zip(channels,ids)}
    actual=verify_lines(folder,case,lines,dst)
    t,y=extract_channels(dst/prefix,channels,conf)
    times.update(total_s=clock()-start,lines_km=actual,samples=len(t))
    return dict(case_name=case['name'],distance=case.get('distance'),times=t,values=y),times

def prepare_xml(xml,stem):
    root=parse_copy(xml);original=root.get('name');require(original and stem!=original,'工程名冲突')
    root.set('name',stem)
    for node in root.iter():
        if not isinstance(node.tag,str):continue
        for key in ('defn','name','instance','ref','link'):
            val=node.get(key,'')
            if val.startswith(original+':'):node.set(key,stem+val[len(original):])
    change_value(root,'PlotType','1');change_value(root,'output_filename','BatchWave')
    xml=LX.tostring(root,encoding='unicode');tree=ET.fromstring(xml)
    require(tree.get('name')==stem and params(tree)['output_filename']=='BatchWave','副本命名/输出设置失败')
    return xml


def ports():
    from mhi.common import process
    return [port for host,port,*_ in process.listener_ports_by_name('PSCAD%') if host in ('127.0.0.1','::1')]


def main():
    ap=argparse.ArgumentParser(description='PSCAD 5 批量运行 v4（仅附着，独立副本）')
    ap.add_argument('spec',nargs='?');ap.add_argument('--mode',choices=['auto','fast','safe'])
    ap.add_argument('--verify-lines', action='store_true', help='fast also checks actual segment lengths')
    ap.add_argument('--port',type=int);ap.add_argument('--only');ap.add_argument('--dry-run',action='store_true')
    ap.add_argument('--attach-only',action='store_true',help='兼容旧命令；本版仅附着')
    ap.add_argument('--check-env',action='store_true');ap.add_argument('--keep-going',action='store_true')
    a=ap.parse_args()
    if a.check_env:
        import mhi.pscad
        print('NumPy',np.__version__,'openpyxl',openpyxl.__version__,'PSCAD 本机监听端口（请核对专用会话）',ports());return 0
    if not a.spec:ap.error('需要工况 JSON 文件')
    cfg=Path(a.spec).resolve();spec=json.loads(cfg.read_text(encoding='utf-8-sig'))
    src=(cfg.parent/spec['project']).resolve();require(src.suffix.lower()=='.pscx','需要 .pscx')
    source_hash=digest(src);xml=src.read_text(encoding='utf-8-sig');groups=expand_groups(spec)
    groups=[g for g in groups if not a.only or a.only in g['name']]
    mode=a.mode or spec.get('mode','fast');require(mode in ('fast','safe','auto'),'mode 不合法')
    selected,panel,lines,conf=plan(spec,groups,xml,mode)
    if selected=='fast' and not a.verify_lines:
        lines={}
    sources=source_fingerprints(src,xml)
    if sources:print('本地源文件指纹（空值表示未核验）',sources)
    if spec.get('profile')=='hybi-frt':require(any(Path(k).name.lower()=='bi_frt.f90' and v for k,v in sources.items()),'请先补齐工程内的 bi_frt.f90')
    channels=spec.get('channels') or ['Ub1'];require(isinstance(channels,list) and len(set(channels))==len(channels),'channels 需为不重复的数组')
    require(all(isinstance(k,str) and k.strip() for k in channels),'通道名不能为空')
    require(isinstance(spec.get('output_dir'),str) and spec['output_dir'].strip(),'缺少 output_dir')
    print('工程',src,'策略',selected,'面板映射',panel,'通道',channels)
    for g in groups:
        print(g['name'],len(g['cases']),'个工况')
        for c in g['cases']:print(' ',c['name'],'档位',c['location'],'Rf',c['globals'].get(spec.get('rf_global','Rf'),c['rf']),c['globals'],'元件',c['params'])
    print('总工况数',sum(len(g['cases']) for g in groups))
    if a.dry_run:
        preview=prepare_xml(xml,'Check_'+uuid.uuid4().hex[:8])
        if selected=='safe':
            for g in groups:
                for c in g['cases']:apply_case(preview,c)
        print('空跑通过：仅检查工况与副本结构；未连接 PSCAD，未验证通道或实际动作。')
        return 0
    import mhi.pscad as m
    available=ports();port=a.port or spec.get('port') or (available[0] if len(available)==1 else None)
    require(port in available,'请先打开 PSCAD 并明确 --port，候选: '+str(available))
    app=m.connect(port=int(port),timeout=5);projects=app.projects()
    for entry in projects:
        if entry['name']=='master':continue
        q=app.project(entry['name']);require(not q.dirty and q.run_status()==(None,None),'存在未保存或运行中工程，请使用空闲专用会话')
        if entry['name']==ET.fromstring(xml).get('name'):require(Path(q.filename).resolve()==src,'同名工程路径不一致')
    require(digest(src)==source_hash,'原件已变化，请重新核对')
    tag=uuid.uuid4().hex[:8];hint=Path(spec.get('work_copy') or src).stem
    stem=valid_stem(hint)[:20]+'_B'+tag;work=src.with_name(stem+'.pscx')
    require(not any(v['name'].casefold()==stem.casefold() for v in projects) and not list(src.parent.glob(stem+'.*')),'副本重名')
    out=(cfg.parent/spec['output_dir']).resolve()/('run_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+tag)
    out.mkdir(parents=True,exist_ok=False);base_xml=prepare_xml(xml,stem)
    with work.open('x',encoding='utf8') as stream:stream.write(base_xml)
    print('工作副本',work,'结果',out,flush=True)
    manifest={'source':str(src),'source_sha256':source_hash,'fortran_sha256':sources,'work':str(work),'mode':selected,'selector':panel['id'] if panel and panel['type']=='Selector' else None,'panel':panel,'channels':channels,'cases':[],'planned':sum(len(g['cases']) for g in groups),'exports':{},'spec_sha256':digest(cfg)}
    def record():
        tmp=out/'progress.tmp';tmp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8');tmp.replace(out/'progress.json')
    (out/'spec.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2),encoding='utf8')
    record();app.load(str(work));p=app.project(stem);folder=Path(p.temp_folder).resolve()
    require(Path(p.filename).resolve()==work and not p.dirty and folder.parent==src.parent and folder.stem==stem and not list(folder.glob('*.exe')),'副本或临时目录不独立，请核查')
    failures=0
    for i,g in enumerate(groups,1):
        results=[]
        for j,c in enumerate(g['cases'],1):
            dst=out/f'g{i:03}_c{j:05}';dst.mkdir()
            row={k:v for k,v in c.items() if k!='_edits'};row.update(group=g['name'],folder=dst.name,status='running');manifest['cases'].append(row);record()
            try:
                if selected=='safe':
                    require(digest(src)==source_hash,'原件已变化，停止执行')
                    require(source_fingerprints(src,xml)==sources,'控制源已变化，停止执行')
                result,times=run_one(p,work,folder,base_xml,c,selected,panel,lines,conf,channels,dst,m,spec.get('controller_log'))
                if selected=='safe':
                    require(source_fingerprints(src,xml)==sources and digest(src)==source_hash,'运行中工程或控制源发生变化')
                row.update(times,status='ok');results.append(result);print(c['name'],round(times['total_s'],3),'s',flush=True)
            except Exception as exc:
                failures+=1;row.update(status='failed',error=str(exc));print('失败:',exc)
                if not a.keep_going or p.run_status()!=(None,None) or not (dst/'run.txt').exists():raise
            finally:record()
        if results:
            path=write_excel(g,channels,results,str(out/(g['name']+'.xlsx')))
            manifest['exports'][g['name']]={'file':Path(path).name,'sheets':dict(zip(channels,sheet_titles(g,channels)))}
            record();print('Excel:',path)
    require(digest(src)==source_hash,'原件发生变化，暂停并检查')
    if not failures and Path(p.filename).resolve()==work and p.run_status()==(None,None):
        if p.dirty:p.save()
        if not p.dirty:p.unload()
    print('结果目录',out,'失败数',failures)
    return int(bool(failures))

if __name__=='__main__':
    sys.exit(main())
