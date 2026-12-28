from backtest import *
import features
for s,f in F.items():
    # intraday-visible daily context
    f['up']=(f.dc>f.de50)&(f.de20>f.de50);f['dn']=(f.dc<f.de50)&(f.de20<f.de50)
    for n in(48,120):f[f'hh{n}']=f.h.rolling(n).max().shift();f[f'll{n}']=f.l.rolling(n).min().shift()
def edge(x):return x&~x.shift(fill_value=False)
def C(name,mk,syms=None,**kw):return both(name,lambda s:run(s,mk(F[s]),**kw),syms)
RES={}
def brk(n,trend):
    def m(f):
        L=edge(f.c>f[f'hh{n}']);S=edge(f.c<f[f'll{n}'])
        if trend:L&=f.up;S&=f.dn
        return L.astype(int)-S.astype(int)
    return m
def pull(f):
    L=f.up&(f.rsi.shift().rolling(6).min()<40)&(f.c>f.e20)&(f.c.shift()<=f.e20.shift());S=f.dn&(f.rsi.shift().rolling(6).max()>60)&(f.c<f.e20)&(f.c.shift()>=f.e20.shift())
    return L.astype(int)-S.astype(int)
def lonbrk(f):
    # Asian range 00-07 London, break during 08-11 London
    h=f.h.rolling(8).max().shift();l=f.l.rolling(8).min().shift();w=(f.lh>=8)&(f.lh<=11)
    return (edge((f.c>h)&w)).astype(int)-(edge((f.c<l)&w)).astype(int)
slow=dict(stop=3,t1=None,t2=None,bank=0,be=False,trail=6,hold=24*20)
print('--- choose on TRAIN only');X={}
X['1 5-day breakout, trail']=(brk(120,False),slow)
X['2 5-day breakout + daily trend, trail']=(brk(120,True),slow)
X['3 2-day breakout + daily trend, trail']=(brk(48,True),slow)
X['4 pullback in daily trend, trail']=(pull,slow)
X['5 pullback in daily trend, 1.5/3R']=(pull,dict(stop=2.5,hold=120))
X['6 London range break, 1.5/3R 12h']=(lonbrk,dict(stop=2,hold=12))
X['7 London break + daily trend']=(lambda f:np.where((lonbrk(f)>0)&f.up,1,np.where((lonbrk(f)<0)&f.dn,-1,0)),dict(stop=2,hold=12))
for k,(m,kw) in X.items():RES[k]=C(k,m,**kw)
import pickle;pickle.dump(RES,open('res.pkl','wb'))
print('--- classes, TRAIN')
for k in list(X)[:5]:
    for c in sorted(set(CL.values())):summ(f'{k[:26]} {c}',[x for x in RES[k] if CL[x[1]]==c and x[0]<SPLIT])
