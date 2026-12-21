"""Read a single HyBi log; assess recorded controller behavior, never protection selectivity."""
import argparse,json
from pathlib import Path
import numpy as np
from wave_io import require

def read_log(path):
    with Path(path).open(encoding='utf-8-sig') as f:
        a=np.loadtxt((row.replace('D','E').replace('d','e') for row in f),ndmin=2)
    require(a.shape[1] in (16,24) and len(a)>=4 and np.isfinite(a).all(),'只接收 16/24 列有限值日志')
    t=a[:,0];step=float(np.median(np.diff(t)))
    require(step>0 and np.allclose(np.diff(t),step,atol=step*1e-5,rtol=0),'日志缺点、时间倒退或多轮混用')
    return a,step

def audit(path,expect='auto',lag=None,end=None,kind=None,tol=1e-6):
    a,dt=read_log(path);t=a[:,0];inj=a.shape[1]==16;profile='injection' if inj else 'frt';s=a[:,1];k=a[:,2 if inj else 18]
    require(np.isfinite(tol) and 0<=tol<.01,'误差容差不合理')
    require(np.isin(s,([0,1,2,3,6] if inj else [0,1,2,3,4,5])).all() and np.isin(k,[0,1,2]).all(),'状态或故障种类不合法')
    starts=np.r_[0,1+np.where(np.diff(s)!=0)[0]];seq=s[starts].astype(int).tolist()
    report={'profile':profile,'samples':len(t),'dt_s':dt,'first_s':float(t[0]),'last_s':float(t[-1]),'transitions':[[float(t[i]),int(s[i]),int(k[i])] for i in starts], 'scope':'仅日志；不证明检测选择性、硬件或完整仿真成功。'}
    problems=[]
    def test(cond,msg):
        if not cond:problems.append(msg)
    if end is not None:test(np.isfinite(end) and abs(end-t[-1])<=1.01*dt,'末样本与指定终点不符，可能尾部未写完')
    if expect=='auto':expect=profile
    require(expect in (profile,'normal','timeout','inspect'),'期望与日志格式不符')
    want={'normal':[0],'injection':[0,1,2,3,6],'frt':[0,1,2,3,4,0]}
    if expect in want:test(seq==want[expect],'状态序列不符：'+str(seq))
    if expect=='timeout':test((seq==[0,1,2,6] if inj else seq in ([0,1,2,5],[0,1,2,3,5])),'不符合单事件超时路径')
    if kind is not None:test(np.any(s!=0) and np.all(k[s>=2]==kind) and np.any(s>=2),'故障分类与预期不符')
    if expect!='inspect':
        test(abs(t[0])<dt*.1,'不是从零开始的完整冷启动记录')
        test(np.all(k[s!=0]>0),'动作时没有有效故障分类')
        test(np.all(a[:,15]==24),'每站桥臂调用计数不是 24')
    if inj:
        report['ref_peak_C_A']=np.max(abs(a[:,3:5]),axis=0).tolist()
        if expect in ('normal','timeout'):test(np.max(abs(a[:,3:5]))<=tol,'非注入路径出现注入参考')
        if expect=='injection':
            require(lag in (0,1),'由生成代码确定 --lag 0 或 1；不可自动挑选')
            require(0<=tol<.01,'不合理的注入误差容差')
            on=np.flatnonzero(s==3)
            if len(on) and on[-1]+1<len(t):
                t0=t[on[0]];duration=t[on[-1]+1]-t0;report['window_s']=float(duration)
                test(.008-dt*1e-5<=duration<.008+dt*1.01 and len(on)>=8,'窗口不是可核验的 8 ms')
                u=t[:len(t)-lag];g=s[:len(u)]==3
                ref=.10*np.sin(2*np.pi*(u-t0)[:,None]*np.array([150.,200.]))*g[:,None]
                err=np.max(abs(a[lag:,3:5]-ref),axis=0);report['max_abs_error_C_A']=err.tolist()
                test(np.all(err<=tol) and np.all(np.abs(a[:lag,3:5])<=tol),'逐点命令不符：检查站别、时序、幅值和频率')
                test(on[-1]+lag<len(t)-1,'缺少注入结束后样本')
                report['recorded_positive_current_peak']=np.max(abs(a[on][:,[9,11]]),axis=0).tolist()
            else:problems.append('未捕获完整的注入窗口及退出样本')
    else:
        report['neg_fired_hb_error_peak']=np.max(a[:,11:14],axis=0).tolist()
        report['unit_rms_range']=[float(np.min(a[:,22])),float(np.max(a[:,23]))]
        report['branch_abs_peak_PTG_PTP']=np.max(abs(a[:,[2,19]]),axis=0).tolist()
        test(np.all((a[:,9:11]>=-1e-7)&(a[:,9:11]<=1.000001)),'alpha 或 power 越界')
        test(not np.any(a[:,13]),'检测到半桥选择错误计数')
        if expect=='normal':test(np.allclose(a[:,9:11],1,rtol=0,atol=1e-5),'正常工况偏置或功率过渡系数异常')
        if expect=='frt':
            test(np.any(a[:,11]>0) and np.any(a[:,12]>0),'缺少负电平或全桥选择证据')
            test(np.min(a[:,9])<.001 and np.allclose(a[-1,9:11],1,atol=1e-5),'偏置或功率过渡系数未恢复')
    report['issues']=problems;return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('path',type=Path);p.add_argument('--expect',choices=['auto','normal','timeout','frt','injection','inspect'],default='auto');p.add_argument('--lag',type=int,choices=[0,1]);p.add_argument('--end',type=float);p.add_argument('--kind',type=int,choices=[1,2]);p.add_argument('--tol',type=float,default=1e-6)
    report=audit(**vars(p.parse_args()));print(json.dumps(report,ensure_ascii=False,indent=2));raise SystemExit(int(bool(report['issues'])))
