import pickle,numpy as np,pandas as pd,sys
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
F,dxy=pickle.load(open('F.pkl','rb'))
CL=dict(XAUUSD='metal',XAGUSD='metal',BTCUSD='crypto',ETHUSD='crypto',SOLUSD='crypto',XRPUSD='crypto',EURUSD='fx',GBPUSD='fx',AUDUSD='fx',NZDUSD='fx',USDJPY='fx',USDCAD='fx',US30='index',NAS100='index',USOIL='energy')
SP={"XAUUSD":.30,"XAGUSD":.03,"BTCUSD":15,"ETHUSD":1.2,"SOLUSD":.05,"XRPUSD":.001,"EURUSD":.00012,"GBPUSD":.00015,"AUDUSD":.00015,"NZDUSD":.0002,"USDJPY":.015,"USDCAD":.0002,"US30":2,"NAS100":1.5,"USOIL":.03}
FIN=dict(metal=.00015,crypto=.0005,fx=.0001,index=.00015,energy=.0002) # per day held
SPLIT=int(datetime(2026,3,1,tzinfo=timezone.utc).timestamp())
def ses(idx):
    u=pd.to_datetime(idx,unit='s',utc=True);l=u.tz_convert('Europe/London').hour;n=u.tz_convert('America/New_York').hour
    return ((l>=8)&(l<17))|((n>=8)&(n<17)),l,n
for s,f in F.items():
    f['ses'],f['lh'],f['nh']=ses(f.end.values)
    f['usd']=pd.merge_asof(f[['end']],dxy.rename('x').to_frame(),left_on='end',right_index=True).x.fillna(0).values
    p=.35*f.r60+.30*f.r60+.20*f.r240+.15*f.r1d
    p=p+.05*(np.sign(f.e20-f.e50)+np.sign(f.e50-f.e200)+np.sign(f.c-f.e20))
    p=p+np.where(f.mh>0,.06,-.06)
    w=dict(metal=-.40,crypto=-.35,fx=-.55 if s not in('USDJPY','USDCAD') else .5,index=-.1,energy=-.3)[CL[s]]
    mac=(f.usd/.5).clip(-1,1)*w
    sc=.66*p+.28*mac+.045*np.where((f.c>f.e20)&(f.e20>f.e50)&(f.e50>f.e200),1,np.where((f.c<f.e20)&(f.e20<f.e50)&(f.e50<f.e200),-1,0))
    sc=sc*np.where(f.adx>=25,1,np.where(f.adx>=18,.85,.6))
    f['sc']=sc;f['mac']=mac
    sg=np.sign(sc);ok=(np.abs(sc)>=np.where(f.adx>=25,.15,.18))&(f.adx>=18)
    al=(np.sign(f.r60.where(f.r60.abs()>.1,0))==sg)&(np.sign(f.r240.where(f.r240.abs()>.1,0))==sg)
    dok=(f.r1d*sg>0)|(f.r1d.abs()<.08);ext=(f.c-f.e20).abs()/f.atr
    mk=(np.sign(mac)==sg)|(mac.abs()<.05)
    f['eng']=np.where(ok&(al|(f.adx>=25))&dok&(ext<2.35)&mk&(f.ses|(CL[s]=='crypto')),sg,0)
    conf=sc.abs()*130+12*al+6
    f['ap']=np.where((f.eng!=0)&al&(f.adx>=25)&(conf>=70)&(ext<2),sg,0)
def run(s,sig,stop=1.5,t1=1.5,t2=3.,bank=.5,hold=6,be=True,trail=None,cd=1,extra=1.5,tstop=None,limit=None):
    """sig decided at a bar close, filled at the next bar open; stop wins any same-bar tie."""
    f=F[s];o,h,l,c,a=(f[k].values for k in('o','h','l','c','atr'));t=f.index.values;sig=np.asarray(sig);n=len(o);out=[];i=250
    nz=np.flatnonzero(sig);ptr=0
    while True:
        ptr=np.searchsorted(nz,i)
        if ptr>=len(nz) or nz[ptr]+1>=n:break
        k=nz[ptr];g=sig[k];
        if t[k+1]-t[k]>7200 or not a[k]>0:i=k+1;continue
        e=o[k+1];d=stop*a[k];cost=(extra*SP[s])/d;R=False;ex=None;hi=e;ls=e-g*d
        for j in range(k+1,n):
            adv=l[j] if g>0 else h[j];fav=h[j] if g>0 else l[j]
            if g*(adv-ls)<=0:
                m=g*((o[j] if g*(o[j]-ls)<0 else ls)-e)/d;ex=bank*t1+(1-bank)*m if R else m;break
            if not R and t1 and g*(fav-e)>=t1*d:
                R=True
                if be:ls=e if g*(ls-e)<0 else ls
            if t2 and g*(fav-e)>=t2*d:ex=bank*t1+(1-bank)*t2 if R else t2;break
            if trail:
                hi=max(hi,h[j]) if g>0 else min(hi,l[j]);x=hi-g*trail*a[j]
                if g*(x-ls)>0:ls=x
            if j-k>=hold:m=g*(c[j]-e)/d;ex=bank*t1+(1-bank)*m if R else m;break
        if ex is None:break
        days=(t[j]-t[k+1])/86400;r=ex-cost-FIN[CL[s]]*days*e/d
        out.append((t[k+1],s,g,r,j-k));i=j+cd
    return out
def summ(name,T,show=True):
    r=np.array([x[3] for x in T]);
    if len(r)<5:print(f'{name:34} n={len(r)}');return
    w=r[r>0].sum();L=-r[r<0].sum();wk=pd.Series(r).groupby([int(x[0]//604800) for x in T]).sum()
    tt=wk.mean()/(wk.std()/np.sqrt(len(wk))) if len(wk)>3 else 0
    eq=np.cumsum(r);dd=(np.maximum.accumulate(np.r_[0,eq])-np.r_[0,eq]).max()
    print(f'{name:34} n={len(r):5} win={100*(r>0).mean():3.0f}% avg={r.mean():+.3f}R tot={r.sum():+7.1f} PF={w/max(L,.01):.2f} weekly t={tt:+.1f} maxDD={dd:.0f}R')
def both(name,fn,syms=None):
    T=sorted(sum([fn(s) for s in(syms or F)],[]));
    summ(name+' TRAIN',[x for x in T if x[0]<SPLIT]);return T
def hold(name,T):summ(name+' HOLDOUT',[x for x in T if x[0]>=SPLIT])
