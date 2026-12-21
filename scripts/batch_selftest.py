"""Offline batch regression suite. No mhi imports, real models or solver required."""
from pathlib import Path
import json
import tempfile
import unittest
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import pscad_case_runner as b
from compare_batches import compare
from pscad_check_result import load
from wave_io import find_index,index,resolve_ids,read


def param(**values):
    return '<paramlist>'+''.join(f'<param name="{k}" value="{v}"/>' for k,v in values.items())+'</paramlist>'


def xml(slider=False):
    cfg=param(StartType=0,MrunType=0,SnapType=0,time_step=20,sample_step=20,time_duration=0.00004,output_filename='old',PlotType=0)
    gs=''.join('<Sub classid="GlobalSubstitution">'+param(name=k,value=v)+'</Sub>' for k,v in [('Rf',200),('A',5),('B',395)])
    typ,defn,opts=('Slider','var',param(Min=0,Max=4,Value=1)) if slider else ('Selector','var_pot',param(NDP=4,Value=1))
    return (f'<project name="Test">{cfg}{gs}<User id="120" defn="master:{defn}">{opts}</User>'
            f'<Control id="240" link="120" classid="{typ}"/>'
            f'<User id="333" defn="Test:Line">{param(Name="L1",Length="$(A) [km]")}</User>'
            '<Code><![CDATA[a < b && Test:Line]]></Code></project>')


def spec():
    return {'components':{'fault_location':120},'rf_global':'Rf','sweeps':[
        {'name':'distance','location':2,'rf':20,'distance':{'var':'A','complement':'B','total':400,'list':[50,120]}}],
        'cases':[{'name':'original'}]}


def plan(sp,raw=None,mode='auto'):
    groups=b.expand_groups(sp);out=b.plan(sp,groups,raw or xml(),mode)
    return groups,out


class Selector:
    def position(self,x):self.got=x


class Slider:
    def value(self,x):self.got=x


class Globals(dict):
    active_set=''


class FakeProject:
    dirty=False
    def __init__(self,work,folder):
        self.filename=work;self.temp_folder=folder;self.control=Selector()
        self.global_substitution=Globals({'':{'A':'5','B':'395','Rf':'200'}})
    def component(self,n):
        if n!=240:raise ValueError('wrong panel')
        return self.control
    def run_status(self):return (None,None)
    def reload(self):self.reloaded=True
    def build(self):(self.temp_folder/(self.filename.stem+'.exe')).write_text('MOCK')
    def output(self):return 'Status code = 0'
    def run(self):
        self.build();folder=self.temp_folder
        (folder/'L1.log').write_text('Segment length: 50000 [m]')
        (folder/'BatchWave.infx').write_text('<Output><List classid="Analog"><Analog name="Main(0):U" index="10" dim="2" unit="kV"/></List></Output>')
        (folder/'BatchWave_01.out').write_text('header\n' + ''.join(f'{t} 1 2 3 4 5 6 7 8 9 {i}\n' for i,t in enumerate(['0','2D-5','4D-5'])))
        (folder/'BatchWave_02.out').write_text('0 0\n2e-5 10\n4e-5 20\n')


class TestBatch(unittest.TestCase):
    def test_distance_and_reset(self):
        groups,(mode,panel,lines,_)=plan(spec());self.assertEqual(mode,'fast');self.assertEqual(panel['id'],240)
        self.assertEqual(lines['A'],{'L1'});self.assertEqual(groups[0]['cases'][1]['globals'],{'A':'120','B':'280','Rf':'20'})
        original=groups[-1]['cases'][0];self.assertEqual(original['globals'],{'A':'5','B':'395','Rf':'200'});self.assertEqual(original['location'],1)
    def test_safe_xml(self):
        sp=spec();sp['cases'][0]['params']={'333':{'Length':'12 [km]'}}
        g,(mode,*_)=plan(sp);self.assertEqual(mode,'safe');self.assertRaises(ValueError,plan,sp,xml(),'fast')
        base=b.prepare_xml(xml(),'Replica');out=b.apply_case(base,g[1]['cases'][0]);r=ET.fromstring(out)
        self.assertIn('<![CDATA[a < b && Test:Line]]>',out);self.assertEqual(r.find('.//User[@id="333"]').get('defn'),'Replica:Line')
        self.assertIn('12 [km]',out);self.assertNotIn('12 [km]',base)
        self.assertEqual(g[0]['cases'][0]['_edits'][('333','Length')],'$(A) [km]')
    def test_rejections(self):
        for key in ('StartType','MrunType','SnapType'):
            self.assertRaises(RuntimeError,plan,spec(),xml().replace(f'name="{key}" value="0"',f'name="{key}" value="1"'))
        for field,val in [('location',5),('location',1.1),('rf',-1)]:
            s=spec();s['sweeps'][0][field]=val;self.assertRaises(RuntimeError,plan,s)
        for bad in [0,400,401,float('nan')]:
            s=spec();s['sweeps'][0]['distance']['list']=[bad];self.assertRaises(RuntimeError,plan,s)
        s=spec();s['components']['selector']=120;self.assertRaises(RuntimeError,plan,s)
        s=spec();s['sweeps'][0]['distance']={'list':[100]};self.assertRaises(RuntimeError,plan,s)
    def test_slider(self):
        sp=spec();self.assertEqual(plan(sp,xml(True))[1][0],'safe');sp['components']['slider']=240
        _,(mode,panel,*_)=plan(sp,xml(True));self.assertEqual(mode,'fast')
        ctrl=Slider();api=SimpleNamespace(Slider=Slider,Selector=Selector);p=SimpleNamespace(component=lambda n:ctrl)
        b.set_panel(p,panel,4,api);self.assertEqual(ctrl.got,4.0)
        sp['sweeps'][0]['location']=5;self.assertRaises(RuntimeError,plan,sp,xml(True))
        p.component=lambda n:Selector();self.assertRaises(RuntimeError,b.set_panel,p,panel,2,api)
    def test_indices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);f=root/'X.infx';f.write_text('<Output><List classid="Analog"><Analog name="R1:U" index="1"/><Analog name="R2:U" index="2"/></List></Output>')
            cat=index(f);self.assertRaises(ValueError,resolve_ids,cat,['U']);self.assertEqual(resolve_ids(cat,['R2:U','PGB(1)']),[2,1])
            self.assertRaises(ValueError,resolve_ids,cat,['PGB(3)']);self.assertRaises(ValueError,resolve_ids,cat,['R1:U','PGB(1)'])
            f.write_text(f.read_text().replace('index="2"','index="1"'));self.assertRaises(ValueError,index,f)
            (root/'X.inf').write_text('PGB(1) Desc="V"');self.assertEqual(find_index(root/'X').suffix,'.inf')
    def test_run_export_regression(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);work=root/'Replica.pscx';base=b.prepare_xml(xml(),'Replica');work.write_text(base,encoding='utf8')
            folder=root/'Replica.gf46';folder.mkdir();p=FakeProject(work,folder);api=SimpleNamespace(Slider=Slider,Selector=Selector)
            groups,(_,panel,lines,conf)=plan(spec());case=groups[0]['cases'][0];channels=['U:1','U:2']
            for mode in ('safe','fast'):
                dest=root/mode/'g1';dest.mkdir(parents=True)
                result,rec=b.run_one(p,work,folder,base,case,mode,panel,lines,conf,channels,dest,api)
                self.assertEqual(result['values']['U:2'],[0.,10.,20.]);self.assertEqual(rec['lines_km'],{'L1':50.})
                row={**rec,'name':case['name'],'folder':'g1','group':'test','status':'ok','globals':case['globals']}
                (dest.parent/'progress.json').write_text(json.dumps({'source_sha256':'fake','channels':channels,'cases':[row],'planned':1}))
            self.assertEqual(p.control.got,2);self.assertEqual(p.global_substitution['']['A'],'50');self.assertTrue(p.reloaded)
            xlsx=str(root/'waves.xlsx');b.write_excel(groups[0],channels,[result],xlsx)
            head,rows=load(xlsx,'U_2');self.assertEqual(head,['time_s','D50km']);self.assertEqual(rows[-1][1],20)
            self.assertRaises(ValueError,load,xlsx,'absent');self.assertRaises(RuntimeError,b.write_excel,groups[0],channels,[result,{**result,'times':[0,1,2]}],xlsx)
            pair=(root/'safe',root/'fast');self.assertTrue(all(not r['outside'] for r in compare(*pair)))
            frag=dest/'BatchWave_02.out';frag.write_text(frag.read_text().replace(' 10',' 11'))
            self.assertEqual(compare(*pair)[1]['outside'],1);self.assertEqual(compare(*pair,atol=1.)[1]['outside'],0)
            frag.write_text('0 0\n3e-5 10\n4e-5 20\n');self.assertRaises(ValueError,compare,*pair)
            frag.write_text('0 0\n2e-5 nan\n4e-5 20\n');self.assertRaises(ValueError,read,dest/'BatchWave.infx',[11])


if __name__=='__main__':
    print('Offline tests only; no real PSCAD or EMTDC session.')
    unittest.main(verbosity=2)
