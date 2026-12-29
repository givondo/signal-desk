import json,gzip,numpy as np,pandas as pd,pickle
B=json.load(gzip.open('bars.json.gz','rt'))
SY=["XAUUSD","XAGUSD","BTCUSD","ETHUSD","SOLUSD","XRPUSD","EURUSD","GBPUSD","AUDUSD","NZDUSD","USDJPY","USDCAD","US30","NAS100","USOIL"]
def df(k):
    d=pd.DataFrame(B[k],columns=list('tohlcv')).drop_duplicates('t').set_index('t').sort_index().astype(float)
    # drop bad ticks: bars whose range is absurd against a local median
    r=(d.h-d.l);m=r.rolling(200,min_periods=20).median();bad=(r>25*m)&(m>0)
    return d[~bad]
ema=lambda s,n:s.ewm(span=n,adjust=False).mean()
rma=lambda s,n:s.ewm(alpha=1/n,adjust=False).mean()
def wma(s,n):
    w=np.arange(1,n+1);return s.rolling(n).apply(lambda x:np.dot(x,w)/w.sum(),raw=True)
def rsi(c,n=14):
    d=c.diff();return 100-100/(1+rma(d.clip(lower=0),n)/rma(-d.clip(upper=0),n).replace(0,1e-12))
def atr(d,n=14):
    pc=d.c.shift();return rma(pd.concat([d.h-d.l,(d.h-pc).abs(),(d.l-pc).abs()],axis=1).max(axis=1),n)
def adx(d,n=14):
    up=d.h.diff();dn=-d.l.diff();a=atr(d,n)
    p=100*rma(up.where((up>dn)&(up>0),0),n)/a;m=100*rma(dn.where((dn>up)&(dn>0),0),n)/a
    return rma(100*(p-m).abs()/(p+m).replace(0,1e-12),n),p,m
def rating(d):
    c=d.c;S=[]
    for n in(10,20,30,50,100,200):S+=[np.sign(c-c.rolling(n).mean()),np.sign(c-ema(c,n))]
    S.append(np.sign(c-(c*d.v.replace(0,1)).rolling(20).sum()/d.v.replace(0,1).rolling(20).sum()))
    hull=wma(2*wma(c,4)-wma(c,9),3);S.append(np.sign(c-hull))
    MA=pd.concat(S,axis=1).mean(axis=1)
    O=[];r=rsi(c);O.append(((r<30)&(r>r.shift())).astype(int)-((r>70)&(r<r.shift())).astype(int))
    lo,hi=d.l.rolling(14).min(),d.h.rolling(14).max();k=(100*(c-lo)/(hi-lo).replace(0,1e-12)).rolling(3).mean();kd=k.rolling(3).mean()
    O.append(((k<20)&(kd<20)&(k>kd)).astype(int)-((k>80)&(kd>80)&(k<kd)).astype(int))
    tp=(d.h+d.l+c)/3;cci=(tp-tp.rolling(20).mean())/(0.015*tp.rolling(20).std(ddof=0)*0.8).replace(0,1e-12)
    O.append(((cci<-100)&(cci>cci.shift())).astype(int)-((cci>100)&(cci<cci.shift())).astype(int))
    ax,p,m=adx(d);O.append(((ax>20)&(p>m)&(p.shift()<m.shift())).astype(int)-((ax>20)&(p<m)&(p.shift()>m.shift())).astype(int))
    hl=(d.h+d.l)/2;ao=hl.rolling(5).mean()-hl.rolling(34).mean()
    O.append((((ao>0)&(ao.shift()<=0))|((ao>0)&(ao>ao.shift())&(ao.shift()<ao.shift(2)))).astype(int)-(((ao<0)&(ao.shift()>=0))|((ao<0)&(ao<ao.shift())&(ao.shift()>ao.shift(2)))).astype(int))
    mo=c-c.shift(10);O.append(np.sign(mo-mo.shift()))
    mac=ema(c,12)-ema(c,26);sg=ema(mac,9);O.append(np.sign(mac-sg))
    wr=-100*(hi-c)/(hi-lo).replace(0,1e-12);O.append(((wr<-80)&(wr>wr.shift())).astype(int)-((wr>-20)&(wr<wr.shift())).astype(int))
    OS=(pd.concat(O,axis=1).sum(axis=1))/11
    return (MA+OS)/2,r,ax,mac-sg
def agg(d,sec,off=0):
    g=((d.index.values-off)//sec)*sec+off
    x=d.groupby(g).agg(o=('o','first'),h=('h','max'),l=('l','min'),c=('c','last'),v=('v','sum'));return x
def build(s):
    h=df(s+'|1h');h=h.copy()
    h['step']=3600
    rec,r,ax,mh=rating(h)
    f=h[list('ohlcv')].copy();f['r60']=rec;f['rsi']=r;f['adx']=ax;f['mh']=mh;f['atr']=atr(h)
    for n in(20,50,200):f['e%d'%n]=ema(h.c,n)
    f['shi']=h.h.rolling(5,center=True).max().where(lambda x:x==h.h).shift(2).ffill();f['slo']=h.l.rolling(5,center=True).min().where(lambda x:x==h.l).shift(2).ffill()
    for nm,sec in(('240',14400),('1d',86400)):
        off=0 if nm=='240' else 79200   # FX/futures day rolls about 22:00 UTC
        a=agg(h,sec,off);q=pd.DataFrame(index=a.index);R,_,axx,_=rating(a);q['r'+nm]=R
        if nm=='1d':
            q['datr']=atr(a);q['de20']=ema(a.c,20);q['de50']=ema(a.c,50);q['dh20']=a.h.rolling(20).max();q['dl20']=a.l.rolling(20).min();q['dc']=a.c;q['dc20']=a.c.shift(20)
        q.index=q.index+sec      # only known once that candle has closed
        f=pd.merge_asof(f,q,left_index=True,right_index=True,direction='backward') if nm else f
    f['end']=f.index+3600
    return f
if __name__=='__main__':
    F={}
    for s in SY:F[s]=build(s);print(s,len(F[s]))
    dx=df('DXY|1h');da=agg(dx,86400,79200);pc=da.c.copy();pc.index=pc.index+86400
    m=pd.merge_asof(dx[['c']],pc.rename('pc').to_frame(),left_index=True,right_index=True);dxy=(m.c/m.pc-1)*100;dxy.index=dxy.index
    pickle.dump((F,dxy),open('F.pkl','wb'))
