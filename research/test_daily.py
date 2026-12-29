import numpy as np,pandas as pd
from features import df,SY,atr
from backtest import SP,FIN,CL,summ,SPLIT
def don(s,n,x,k=2,tr=None):
    d=df(s+'|1d');a=atr(d,20).values;o,h,l,c=(d[z].values for z in'ohlc');t=d.index.values
    hh=d.h.rolling(n).max().shift().values;ll=d.l.rolling(n).min().shift().values;xh=d.h.rolling(x).max().shift().values;xl=d.l.rolling(x).min().shift().values
    out=[];i=n+20;N=len(o)
    while i<N-1:
        g=1 if c[i]>hh[i] else -1 if c[i]<ll[i] else 0
        if not g:i+=1;continue
        e=o[i+1];R=k*a[i];st=e-g*R;ex=None
        for j in range(i+1,N):
            lev=max(st,xl[j]) if g>0 else min(st,xh[j])
            adv=l[j] if g>0 else h[j]
            if g*(adv-lev)<=0:
                px=o[j] if g*(o[j]-lev)<0 else lev;ex=g*(px-e)/R;break
        if ex is None:break
        days=(t[j]-t[i+1])/86400;out.append((t[i+1],s,g,ex-1.5*SP[s]/R-FIN[CL[s]]*days*e/R,j-i));i=j
    return out
if __name__=='__main__':
    for n,x in((20,10),(55,20)):
        T=sorted(sum([don(s,n,x) for s in SY],[]));summ(f'daily {n}/{x} TRAIN(5y)',[q for q in T if q[0]<SPLIT]);summ(f'  L',[q for q in T if q[2]>0 and q[0]<SPLIT]);summ(f'  S',[q for q in T if q[2]<0 and q[0]<SPLIT])
        for c in sorted(set(CL.values())):summ('   '+c,[q for q in T if CL[q[1]]==c and q[0]<SPLIT])
