"""HyBi-only check: MW products from a matching 24-column poles.txt."""
from pathlib import Path
import argparse
import numpy as np
from waves import read,index,require

def check(inf,poles,lag):
    cat=index(inf,'utf-8-sig');ids=[]
    for site in 'AC':
        for suffix in ['_Pos','_Neg','1']:
            label='Pdc'+site+suffix
            hits=[n for n,r in cat.items() if r.get('Group')=='Main' and r.get('Desc')==label and r.get('Units')=='MW']
            require(len(hits)==1,'非唯一 MW 通道: '+label);ids+=hits
    t,y,_=read(inf,ids);a,b,sa,c,d,sc=y
    x=np.loadtxt(poles,ndmin=2);dt=np.median(np.diff(t));require(x.shape[1]==24 and np.isfinite(x).all() and np.all(np.diff(x[:,0])>0),'日志格式错误')
    require(abs(t[-1]-2.1)<1.1*dt and abs(x[-1,0]-t[-1])<2*dt and abs(x[0,0]-t[0])<=1.1*dt,'不是配套的 2.1 s 记录')
    v=x[lag:];i=np.rint((v[:,0]-t[0])/dt).astype(int)-lag
    require(i.min()>=0 and i.max()<len(t) and np.all(np.diff(i)==1) and np.max(abs(t[i]+lag*dt-v[:,0]))<dt*.01,'时间未对齐；检查采样步长和记录相位')
    raw=np.array([v[:,3]*v[:,7],v[:,4]*v[:,20],v[:,5]*v[:,8],v[:,6]*v[:,21]])
    err=max(abs(raw-y[[0,1,3,4]][:,i]).max(),abs(sa-a-b).max(),abs(sc-c-d).max());print('max error MW',err);require(err<1e-5,'独立复算不符')
    transitions=x[np.flatnonzero(np.diff(x[:,1]))+1,:2];print('state transitions',transitions.tolist());require(x[:,18].max()==1 and transitions[:,1].tolist()==[1,2,3,4,0] and abs(transitions[0,0]-1.2)<.01,'本例 PTG 时序不符')
    for lo,hi in [(1.1,1.19),(1.2,1.25),(1.32,1.36),(2,2.1)]:
        mask=(t>=lo)&(t<hi);mw=sc[mask].mean()
        if lo==1.1:base=mw;require(base>1,'基准功率或方向不符')
        print(f'{lo}-{hi}s: C={mw:.3f} MW ({100*mw/base:.2f}%), -A={-sa[mask].mean():.3f} MW')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('inf',type=Path);p.add_argument('poles',type=Path);p.add_argument('--lag',type=int,choices=[0,1],required=True);a=p.parse_args();check(a.inf,a.poles,a.lag)
