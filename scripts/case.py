"""Offline PSCAD 5 XML inventory and guarded copy. No source writes."""
from pathlib import Path
import argparse, hashlib, json, shutil, os
from lxml import etree as ET

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def parse(p):
    t=ET.parse(str(p),ET.XMLParser(strip_cdata=False,resolve_entities=False,no_network=True))
    need(not t.docinfo.doctype and t.getroot().tag=='project','需要无 DTD 的 PSCAD 5 project XML')
    return t
def params(e): return {x.get('name'):x.get('value') for x in e.findall('./paramlist/param')}
def inventory(t):
    r=t.getroot(); yield {'project':r.get('name'),'version':r.get('version'),'settings':params(r)}
    for e in r.iter('Sub'):
        if e.get('classid')=='GlobalSubstitution':yield {'page':'@global','id':e.get('id'),'params':params(e)}
    for e in r.iter('Resource'): yield {'resource':dict(e.attrib),'params':params(e)}
    for d in r.findall('./definitions/Definition'):
        yield {'definition':d.get('name'),'instances':d.get('instances')}
        for e in d.findall('./schematic/User'):
            yield {'page':d.get('name'),**{k:e.get(k) for k in ('id','defn','x','y','orient','disable')},'params':params(e)}
def target(t,c):
    root=t.getroot()
    if c['page']=='@settings': return root.find("paramlist[@name='Settings']")
    if c['page']=='@global':
        rows=[e for e in root.iter('Sub') if e.get('classid')=='GlobalSubstitution' and e.get('id')==str(c['id']) and params(e).get('name')==c['name']]
        need(len(rows)==1 and c['key']=='value','全局量不匹配');return rows[0]
    matches=[e for d in root.findall('./definitions/Definition') if d.get('name')==c['page'] for e in d.findall('./schematic/User') if e.get('id')==str(c['id'])]
    need(len(matches)==1,'页和 ID 未唯一匹配: '+str(c));e=matches[0]
    need(e.get('defn')==c['defn'] and e.get('disable')!='true','类型不符或元件禁用')
    if 'name' in c: need(params(e).get('Name')==c['name'],'元件名不符')
    return e
def patch(t,changes):
    seen=set()
    for c in changes:
        key=(c['page'],str(c.get('id')),c['key']);need(key not in seen,'重复修改');seen.add(key)
        e=target(t,c);need(e is not None,'缺少 Settings')
        a=[x for x in e.findall('./param' if e.tag=='paramlist' else './paramlist/param') if x.get('name')==c['key']]
        need(len(a)==1 and a[0].get('value')==c['old'],f'字段或旧值不匹配 {key}: {[x.get("value") for x in a]}');need(isinstance(c['new'],str),'new 必须是字符串');a[0].set('value',c['new'])
def stage(src,out,plan):
    src=src.resolve();root=src.parent;out=out.resolve();t=parse(src);before=sha(src)
    need(not out.exists() and root!=out and root not in out.parents,'输出须是源目录之外、尚不存在的新目录')
    files=[src];need(src.suffix.lower()=='.pscx','仅处理 .pscx')
    for rel in plan['include']:
        q=(root/rel).resolve();need(root in q.parents and q.exists(),'缺失依赖或超出源目录: '+rel)
        for f in (q.rglob('*') if q.is_dir() else [q]):
            need(root in f.resolve().parents and not f.is_symlink(),'不复制外部链接')
            if f.is_file(): files.append(f)
    patch(t,plan['changes']);out.mkdir(parents=True)
    for f in set(files)-{src}:
        dest=out/f.relative_to(root);dest.parent.mkdir(exist_ok=True,parents=True);shutil.copy2(f,dest)
    dest=out/src.name;need(not dest.exists(),'文件名冲突');t.write(str(dest),encoding='utf-8');check=parse(dest)
    patch(check,[{**c,'old':c['new'],'new':c['old']} for c in plan['changes']]);need(ET.tostring(check)==ET.tostring(parse(src)) and sha(src)==before,'回读或原件校验失败')
    manifest={'source':str(src),'source_sha256':before,'project':dest.name,'plan':plan,'hashes':{str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()}}
    with (out/'stage.json').open('x',encoding='utf8') as f:json.dump(manifest,f,ensure_ascii=False,indent=2)
    print(dest)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('case',type=Path);ap.add_argument('--find',default='');ap.add_argument('--plan',type=Path);ap.add_argument('--out',type=Path);a=ap.parse_args()
    if a.plan and a.out: stage(a.case,a.out,json.loads(a.plan.read_text(encoding='utf-8-sig')))
    elif a.plan or a.out:ap.error('--plan 和 --out 必须成对')
    else:
        for row in inventory(parse(a.case)):
            s=json.dumps(row,ensure_ascii=False)
            if a.find.casefold() in s.casefold():print(s)
