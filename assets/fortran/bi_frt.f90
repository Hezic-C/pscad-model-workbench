! Cui & Sul, TPEL 2016, IV, Fig.15 and eqs.18-19. Bipolar adaptation.
! Current sign is positive from each station into the positive line.
module pole_logic
implicit none
integer :: kind=0
integer :: mode=0, arm=0, station=0, neg=0, fired=0, hb_error=0
real :: alpha=1., age=0., stable=0., pickup=0.,power=1.,uv=0.,maxdev=0.
real :: energy(4,2)=1.,acc=0.,eq=1.,mix=0.,ref=0.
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
real t,dt,iflt,ipp,va(2),vc(2),ia(2),ic(2),y,imin,imax,diff
real dn,limi,umax
logical event,both
if(t<dt*.5)then
 kind=0;mode=0;alpha=1.;power=1.;age=0.;stable=0.;pickup=0.;maxdev=0.
 open(771,file='poles.txt',status='replace')
endif
! Differential pickup + pole depression. IFlt is logged only, never a control input.
diff=abs(ia(1)+ic(1));imin=min(va(1),vc(1));imax=max(va(1),vc(1))
dn=abs(ia(2)+ic(2))
umax=max(-va(2),-vc(2))
both=dn>1.2.and.diff>1.2.and.min(-va(2),-vc(2))<780..and.imin<780.
event=both.or.diff>1.2.and.(imin<780..or.max(abs(ia(1)),abs(ic(1)))>4.15)
if(mode==0.and.min(va(1),vc(1),-va(2),-vc(2))>740.)pickup=min(.04,pickup+dt)
if(mode==0.and.pickup>=.039.and.event)then
 kind=merge(2,1,both)
 mode=1;age=0.;stable=0.;neg=0;fired=0;hb_error=0;maxdev=0.
endif
if(mode==1.and.both)kind=2
limi=max(abs(ia(1)),abs(ic(1)))
if(kind==2)then
 limi=max(limi,abs(ia(2)),abs(ic(2)))
 imax=max(imax,umax)
endif
if(mode/=0)age=age+dt
if(mode==2)power=.5
select case(mode)
case(1)
 alpha=max(0.,alpha-dt/.0015);power=max(.5,power-dt*100.)
 if(alpha<=0.)mode=2
case(2)
 if(limi<.4)then
 stable=stable+dt
 else
 stable=0.
 endif
 ! 100 ms deionization hold and low-current supervision, no switch-state input
 if(age>=.100.and.stable>=.003)then
 mode=3;stable=0.
 endif
 if(age>.35)mode=5
case(3)
 if(imax<900.)alpha=min(1.,alpha+dt/.12)
 if(imax>920.)alpha=max(0.,alpha-10.*dt)
 if(alpha>=.999.and.imin>720..and.imax<880..and.min(-va(2),-vc(2))>720..and.max(-va(2),-vc(2))<880.)then
 stable=stable+dt
 else
 stable=0.
 endif
 if(stable>.02)mode=4
 if(age>.65)mode=5
case(4)
 power=min(1.,power+2.*dt)
 if(power>=1.)then
 mode=0;pickup=0.;alpha=1.
 endif
case(5)
 power=0.;alpha=0.
end select
y=real(mode)
write(771,*)t,mode,iflt,va,vc,ia(1),ic(1),alpha,power,neg,fired,hb_error,maxdev,arm,energy(1,1),energy(1,2), &
 kind,ipp,ia(2),ic(2),minval(energy),maxval(energy)
end subroutine
subroutine hy_cmd(k,x,y)
use pole_logic
implicit none
integer k
real x,y
station=k;arm=0;y=x
! Healthy units retain their original power reference.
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
