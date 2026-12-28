from backtest import *
import pickle
R=pickle.load(open('res.pkl','rb'))
MC={'metal','crypto'}
def cap(T,n=1):
    # one open trade per risk group, first come first served (as the desk already does)
    op={};o=[]
    for x in sorted(T):
        c=CL[x[1]];op[c]=[e for e in op.get(c,[]) if e>x[0]]
        if len(op[c])<n:op[c].append(x[0]+x[4]*3600);o.append(x)
    return o
for k in('3 2-day breakout + daily trend, trail','4 pullback in daily trend, trail','2 5-day breakout + daily trend, trail'):
    T=[x for x in R[k] if CL[x[1]] in MC]
    print('\n##',k);summ('metals+crypto TRAIN',[x for x in T if x[0]<SPLIT]);hold('metals+crypto',T)
    for c in MC:hold('  '+c,[x for x in T if CL[x[1]]==c])
    for s in sorted({x[1] for x in T}):hold('    '+s,[x for x in T if x[1]==s])
    Q=cap(T);summ('one per group TRAIN',[x for x in Q if x[0]<SPLIT]);hold('one per group',Q)
    hold('L',[x for x in T if x[2]>0]);hold('S',[x for x in T if x[2]<0])
    hold('rest of the markets',[x for x in R[k] if CL[x[1]] not in MC])
