"""Synthetic controller tests. No PSCAD, compiler, models or private logs needed."""
from pathlib import Path
import copy,json,tempfile,time,unittest
from types import SimpleNamespace
import numpy as np
import batch_selftest as fixture
import controller_map as mapping
import pscad_case_runner as batch
from controller_log import audit

ASSETS=Path(__file__).resolve().parent.parent/'assets'

class ControllerTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve();self.path=self.root/'log.txt'
    def review(self,a,expect,**options):
        np.savetxt(self.path,a);return audit(self.path,expect,**options)['issues']
    def data(self,n=16):
        a=np.zeros((120,n));a[:,0]=np.arange(120)*.0001;a[:,15]=24
        if n==24:a[:,9:11]=1
        return a
    def test_normal_and_integrity(self):
        for n in (16,24):self.assertFalse(self.review(self.data(n),'normal',end=.012))
        for row,col,v in [(8,0,.011),(8,9,np.nan),(8,1,5),(8,2,3)]:
            a=self.data();a[row,col]=v;self.assertRaises(ValueError,self.review,a,'normal')
        a=self.data();a[6,15]=23;self.assertTrue(self.review(a,'normal'))
        self.assertTrue(self.review(self.data(),'normal',end=.02))
    def test_injection(self):
        a=self.data();a[5:,2]=1;a[5:10,1]=1;a[10:20,1]=2;a[20:100,1]=3;a[100:,1]=6
        a[21:101,3:5]=.1*np.sin(2*np.pi*np.arange(80)[:,None]*.0001*np.array([150.,200.]))
        self.assertFalse(self.review(a,'injection',kind=1,lag=1))
        self.assertTrue(self.review(a,'injection',lag=0));self.assertTrue(self.review(a,'injection',lag=1,kind=2))
        self.assertRaises(ValueError,self.review,a,'injection');a[38,3]+=.03
        self.assertTrue(self.review(a,'injection',lag=1));a[:,3:5]=0;a[20:,1]=6
        self.assertFalse(self.review(a,'timeout'));self.assertTrue(self.review(a,'injection',lag=1))
    def test_frt(self):
        a=self.data(24);a[5:,18]=2;a[5:10,1]=1;a[10:30,1]=2;a[30:60,1]=3;a[60:90,1]=4
        a[10:30,9]=0;a[10:,11:13]=1
        self.assertFalse(self.review(a,'frt',kind=2));a[40,13]=1;self.assertTrue(self.review(a,'frt'))
        a[40,13]=0;a[60:,1]=5;self.assertFalse(self.review(a,'timeout'));self.assertTrue(self.review(a,'frt'))
    def test_signatures(self):
        for name in ('bi_frt.f90','active_injection.f90'):
            src=self.root/name;src.write_bytes((ASSETS/'fortran'/name).read_bytes())
            calls=list(mapping.calls(src.read_text(encoding='utf8'),'hy_','subroutine'))
            self.assertEqual({c['name'] for c in calls},set(mapping.HOOKS))
            code=chr(10).join('call '+c['name']+'('+','.join(c['args'])+')' for c in calls)
            f=self.root/'Main.f';f.write_text(code);x=self.root/'Demo.pscx'
            doc=f'<project><Resource classid="SourceResource" url="{name}"/><definitions><Definition name="D"><segment>{code}</segment></Definition></definitions></project>'
            x.write_text(doc);report=mapping.inspect(x,src,self.root,strict=True)
            self.assertFalse(report['issues']);self.assertEqual(len(report['generated']),6)
            f.write_text(code.replace('hy_eq(x,y)','hy_eq(x)'));self.assertTrue(mapping.inspect(x,src,self.root,strict=True)['issues'])
            self.assertEqual(batch.source_fingerprints(x,doc)[name],report['source_sha256'])
    def test_interlocks(self):
        sp=json.loads((ASSETS/'hybi.cases.json').read_text(encoding='utf8'))
        extra='<Resource classid="SourceResource" url="bi_frt.f90"/>'
        for cid,label in [('1047274560','PTG'),('402003913','PTP')]:
            extra+=f'<User id="{cid}" defn="master:var_switch">'+fixture.param(Name=label,Value=0)+'</User>'
        doc=fixture.xml().replace('</project>',extra+'</project>')
        groups,(mode,*_)=fixture.plan(sp,doc);self.assertEqual((mode,len(groups[0]['cases'])),('safe',4))
        self.assertRaises(RuntimeError,fixture.plan,sp,doc.replace('PTG','PTX'))
        self.assertRaises(RuntimeError,fixture.plan,sp,doc.replace('bi_frt','active_injection'))
        bad=copy.deepcopy(sp);bad['cases'][1]['params']['402003913']['Value']=1;self.assertRaises(RuntimeError,fixture.plan,bad,doc)
        bad=copy.deepcopy(sp);bad['cases'][1]['params'].pop('402003913');self.assertRaises(RuntimeError,fixture.plan,bad,doc)
        self.assertRaises(RuntimeError,fixture.plan,dict(sp,controller_log='../poles.txt'),doc)
    def test_archive(self):
        root=self.root;work=root/'Replica.pscx';folder=root/'Replica.gf46';folder.mkdir();dst=root/'g1';dst.mkdir()
        base=batch.prepare_xml(fixture.xml(),'Replica');work.write_text(base,encoding='utf8')
        p=fixture.FakeProject(work,folder);normal=p.run;log=folder/'poles.txt';log.write_text('old')
        def run():normal();log.write_text('new')
        p.run=run;groups,(_,panel,lines,conf)=fixture.plan(fixture.spec());api=SimpleNamespace(Selector=fixture.Selector,Slider=fixture.Slider)
        _,rec=batch.run_one(p,work,folder,base,groups[0]['cases'][0],'safe',panel,lines,conf,['U:1'],dst,api,log.name)
        self.assertEqual((folder/'prior_log_g1'/log.name).read_text(),'old');self.assertEqual((dst/log.name).read_text(),'new')
        self.assertEqual(rec['controller_log']['sha256'],batch.digest(log))
        self.assertRaises(RuntimeError,batch.archive_log,folder,log.name,dst,time.time()+10)
        self.assertRaises(RuntimeError,batch.rotate_log,folder,'../poles.txt',dst)
        self.assertRaises(RuntimeError,batch.archive_log,folder,'active_injection_log.txt',dst,0)

if __name__=='__main__':unittest.main(verbosity=2)
