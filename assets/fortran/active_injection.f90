! Cui & Sul, TPEL 2016, IV, Fig.15 and eqs.18-19. Bipolar adaptation.
! Current sign is positive from each station into the positive line.
module pole_logic
implicit none
integer :: kind=0
integer :: mode=0, arm=0, station=0, neg=0, fired=0, hb_error=0
real :: alpha=1., age=0., stable=0., pickup=0.,power=1.,uv=0.,maxdev=0.
real :: energy(4,2)=1.,acc=0.,eq=1.,mix=0.,ref=0.
real :: inj_t0=0.,injA=0.,injB=0.,sim_t=0.
integer :: unitno=1
logical :: affected=.false., top=.false.
contains
logical function pos(j)
integer j
! order per station: unit 1,4,3,2 (3 phases * 2 arms each)
pos=kind==2.or.j<=6.or.j>18
end function
end module
subroutine hy_state(t,dt,iflt,ipp,va,vc,ia,ic,y)
use pole_logic
implicit none
real t,dt,iflt,ipp,va(2),vc(2),ia(2),ic(2),y,diff,imin
logical event,both
sim_t=t
if(t<dt*.5)then
 kind=0;mode=0;alpha=1.;age=0.;stable=0.;pickup=0.;inj_t0=0.
 open(771,file='active_injection_log.txt',status='replace')
endif
diff=abs(ia(1)+ic(1));imin=min(va(1),vc(1))
both=abs(ia(2)+ic(2))>1.2.and.diff>1.2.and.min(-va(2),-vc(2))<780..and.imin<780.
event=both.or.diff>1.2.and.(imin<780..or.max(abs(ia(1)),abs(ic(1)))>4.15)
if(mode==0.and.min(va(1),vc(1),-va(2),-vc(2))>740.)pickup=min(.04,pickup+dt)
if(mode==0.and.pickup>=.039.and.event)then
 kind=merge(2,1,both);mode=1;age=0.;stable=0.;inj_t0=0.
endif
if(mode==1.and.both)kind=2
if(mode/=0)age=age+dt
select case(mode)
case(1)
 ! Retain the converter's short active current-limiting action as the safe
 ! prerequisite for injection; intentionally omit power restoration/reclosing.
 alpha=max(0.,alpha-dt/.0015)
 if(alpha<=0.)then
  mode=2;stable=0.
 endif
case(2)
 if(max(abs(ia(1)),abs(ic(1)))<.4)then
  stable=stable+dt
 else
  stable=0.
 endif
 if(kind==2.and.max(abs(ia(2)),abs(ic(2)))>=.4)stable=0.
 if(stable>=.002)then
  mode=3;inj_t0=t;stable=0.
 endif
 if(age>.25)mode=6
case(3)
 if(t-inj_t0>=.008)mode=6
case(6)
 ! Protection-only latched hold. No FRT power ramp or automatic reclosing.
 alpha=0.
end select
y=real(mode)
write(771,*)t,mode,kind,injA,injB,va,vc,ia,ic,iflt,ipp,arm
end subroutine
subroutine hy_cmd(k,x,y)
use pole_logic
implicit none
integer k
real x,y,freq,signal
real,parameter :: PI=3.14159265358979323846
station=k;arm=0;y=x;signal=0.
if(k==1)injA=0.
if(k==2)injB=0.
if(mode==3)then
 freq=150.
 if(k==2)freq=200.
 signal=.10*sin(2.*PI*freq*(sim_t-inj_t0))
 if(k==1)injA=signal
 if(k==2)injB=signal
 y=x+signal
endif
end subroutine
subroutine hy_nlc(x,n,enable)
use pole_logic
implicit none
real x,v
integer n,enable
arm=arm+1;affected=pos(arm).and.mode/=0.and.alpha<.99999
v=1.
if(affected)v=alpha
n=max(-114,min(190,floor(95.*(x+v)+.5)))
end subroutine
subroutine hy_fire(n,idx,dim,iarm,blk,lo,hi,vt,vb)
use pole_logic
implicit none
integer n,dim,idx(dim),blk,lo(dim),hi(dim),j,k,left,b,pol,chosen
real iarm,vt(dim),vb(dim),v(dim),target
logical active
! Each phase issues both NLC requests, followed by top then bottom firing.
top=.not.top
v=merge(vt,vb,top);b=blk
if(top.and.mod(arm,6)==2)acc=0.
acc=acc+sum(v(77:190)**2)/114.
if(.not.top.and.mod(arm,6)==0)energy(arm/6,station)=sqrt(acc/6.)*190./400.
if(mode==5.and.affected)b=1
call MMC_Firing_Ctrl(max(n,0),idx,dim,iarm,b,lo,hi)
if(b/=0)return
active=affected.and.alpha<.001
if(n>=0.and..not.active)return
! Clear all insertions; select FB only. For reversed polarity reverse sorting direction.
lo=1;hi=0;left=min(114,abs(n));pol=merge(-1,1,n<0)
if(n<0)neg=neg+1
if(active)then
 fired=fired+1
 maxdev=max(maxdev,maxval(abs(v(77:190)-400./190.)))
endif
do j=1,left
 if(iarm*pol>=0.)then
 chosen=minloc(v(77:190),1,mask=lo(77:190)==1)+76
 else
 chosen=maxloc(v(77:190),1,mask=lo(77:190)==1)+76
 endif
 if(chosen<77.or.chosen>190)exit
 lo(chosen)=merge(-1,0,n<0);hi(chosen)=1
enddo
if(any(lo(1:76)/=1))hb_error=hb_error+1
end subroutine

subroutine hy_eq(x,y)
use pole_logic
implicit none
real x,y
unitno=arm/6+1
mix=0.;y=x
if(mode==0.or..not.pos(arm+1))return
eq=max(.70,min(1.35,energy(unitno,station)))
mix=1.
if(mode==4)mix=2.*(1.-power)
y=x*(1.-mix)+mix*400.*eq
end subroutine
subroutine hy_id(x,y)
use pole_logic
implicit none
real x,y,desired
! Positive id charges the converter. Closed loop on active FB mean-square voltage.
y=x
if(mix<=0.)return
desired=max(-.65,min(.65,3.*(1.-eq**2)))
y=(1.-mix)*x+mix*desired
end subroutine
