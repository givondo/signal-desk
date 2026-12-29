from backtest import *
for nm,col in(('engine all takeable','eng'),('engine A+ style','ap')):
    for lab,kw in(('as built: 1.5ATR, 6h',{}),('24h',dict(hold=24)),('2.5ATR 48h',dict(stop=2.5,hold=48)),('3ATR trail 10d',dict(stop=3,t1=None,t2=None,bank=0,be=False,trail=3,hold=240))):
        T=both(f'{nm[7:]}|{lab}',lambda s:run(s,F[s][col],**kw))
        if lab.startswith('as built'):
            hold('   ',T)
            for c in sorted(set(CL.values())):summ('      full '+c,[x for x in T if CL[x[1]]==c])
