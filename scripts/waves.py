"""PSCAD legacy ASCII: 1-based PGB ids, 10 columns per group plus time."""
import argparse,re,csv,json,math
from pathlib import Path
import numpy as np

from wave_io import read, index, require

def export(inf,ids,enc,prefix,out,end,windows,plot):
    t,y,info=read(inf,ids,enc,prefix);dt=np.median(np.diff(t));require(np.max(np.diff(t))<1.51*dt,'采样缺口或变步长，需人工检查')
    require(abs(t[-1]-end)<=1.01*dt,'仿真终点不符');labels=[f"{n}:{r.get('Group','')}/{r.get('Desc','')} [{r.get('Units','')}]" for n,r in zip(ids,info)]
    rows=[]
    for win in windows:
        lo,hi=map(float,win.split(':'));w=(t>=lo)&(t<hi);require(t[0]<=lo<hi<=t[-1]+dt and w.sum()>=2,'统计窗口超界或不足两点')
        for name,col in zip(labels,y):rows.append([name,lo,hi,int(w.sum()),col[w].mean(),col[w].min(),col[w].max()])
    out.mkdir(parents=True,exist_ok=False)
    for name,header,data in [('trace',['time_s',*labels],np.column_stack([t,y.T])),('stats',['channel','from_s','to_exclusive_s','N','mean','min','max'],rows)]:
        with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            wr=csv.writer(f);wr.writerow(header);wr.writerows(data)
    if plot:
        import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
        fig,ax=plt.subplots(figsize=(11,5),layout='constrained')
        for label,col in zip(labels,y):ax.plot(t,col,label=label,lw=1.15)
        ax.set_xlabel('Time (s)');ax.grid(alpha=.2);ax.legend(loc='upper left',bbox_to_anchor=(1,1),fontsize=8);fig.savefig(out/'trace.png',dpi=160);plt.close(fig)
    print('samples/start/end/dt:',len(t),t[0],t[-1],dt)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('inf',type=Path);p.add_argument('--encoding',default='utf-8-sig');p.add_argument('--prefix');p.add_argument('--ids',nargs='+',type=int);p.add_argument('--out',type=Path);p.add_argument('--end',type=float);p.add_argument('--window',action='append',default=[]);p.add_argument('--plot',action='store_true');a=p.parse_args()
    if not a.ids:
        for n,r in index(a.inf,a.encoding).items():print(n,r.get('Group'),r.get('Desc'),r.get('Units'))
    elif a.out and a.end is not None:export(a.inf,a.ids,a.encoding,a.prefix,a.out,a.end,a.window,a.plot)
    else:p.error('指定 --ids 时须给出 --end 和 --out')
