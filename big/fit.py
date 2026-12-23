import json,sys,numpy as np,warnings,datetime as dt; warnings.filterwarnings('ignore')
from sklearn.linear_model import LogisticRegressionCV; from sklearn.pipeline import make_pipeline; from sklearn.preprocessing import StandardScaler; from sklearn.model_selection import GroupKFold; from sklearn.metrics import roc_auc_score
D=dt.date.fromisoformat; n=lambda v:np.nan if v is None else float(v); Z=lambda v:0. if v is None else float(v); clip=lambda v:v if np.isnan(v) else max(-20.,min(20.,v))
def F(r):
    b,p=r['b'],r['p']; ta=Z(b['fixed'])+Z(b['current']); ta=ta if ta>0 else np.nan; cu,cl=Z(b['current']),Z(b['credShort']); tl=cl+Z(b['credLong'])+Z(b['provisions']); eq=n(b['equity']); ca=n(b['cash']); pta=Z(p['fixed'])+Z(p['current']) if p else np.nan
    o=dict(size=np.log(ta),lev=tl/ta,eq=eq/ta,cr=np.log((cu+1)/(cl+1)),cashcl=ca/(cl+1),cash=ca/ta,res=n(b['reserve'])/ta,wc=(cu-cl)/ta,cl=cl/ta,dcash=(ca-n(b['cashPrior']))/ta,deq=(eq-n(p['equity']))/ta if p else np.nan,dta=(ta-pta)/ta if p else np.nan,delay=float((D(r['filed'])-D(r['made'])).days),prof=n(r['pbt'])/ta,turn=n(r['turn'])/ta)
    return {k:clip(v) if k not in('size','delay') else v for k,v in o.items()}
FULL=['size','lev','eq','cr','cashcl','cash','res','wc','cl','dcash','deq','dta','delay','prof','turn']; SMALL=['eq','lev','res','cr','cashcl']
def load(g):
    R=json.load(open(f'/tmp/big_{g}.json')); X=[F(r) for r in R]; return R,{k:np.array([x[k] for x in X]) for k in FULL},np.array([r['y'] for r in R]),np.array([r['m'] for r in R])
def ref(X,K,i): return {k:(lambda c:(np.sort(c[~np.isnan(c)]),bool(np.isnan(c).any())))(X[k][i]) for k in K}
def T(X,K,i,rf):
    o=[]
    for k in K:
        s,m=rf[k]; v=X[k][i]; na=np.isnan(v); q=np.where(na,.5,np.searchsorted(s,v)/len(s)); o.append(q)
        if m: o.append(na.astype(float))
    return np.array(o).T
def fit(X,K,y,g,i):
    rf=ref(X,K,i); A=T(X,K,i,rf); m=make_pipeline(StandardScaler(),LogisticRegressionCV(Cs=[.001,.003,.01,.03,.1,.3,1],cv=list(GroupKFold(5).split(A,y[i],g[i])),scoring='roc_auc',class_weight='balanced',max_iter=3000)); m.fit(A,y[i]); return m,rf
def ci(s,y,g,mask,B=2000,s2=None):
    u=np.unique(g[mask]); ix=[np.where((g==x)&mask)[0] for x in u]; r=np.random.RandomState(0); v=[]
    for _ in range(B):
        i=np.concatenate([ix[j] for j in r.randint(0,len(u),len(u))])
        if 0<y[i].sum()<len(i): v.append(roc_auc_score(y[i],s[i])-(roc_auc_score(y[i],s2[i]) if s2 is not None else 0))
    pt=roc_auc_score(y[mask],s[mask])-(roc_auc_score(y[mask],s2[mask]) if s2 is not None else 0); return round(pt,3),[round(float(q),3) for q in np.percentile(v,[2.5,97.5])]
if __name__=='__main__':
    R,X,y,g=load('practice'); big=np.exp(X['size'])>=7.5e6; eq=-np.nan_to_num(X['eq'],nan=np.nanmedian(X['eq']))
    for nm,K in (('A full',FULL),('B five ratios',SMALL)):
        P=np.zeros((5,len(y)))
        for s in range(5):
            rng=np.random.RandomState(s); u=np.unique(g); f=dict(zip(u,rng.permutation(len(u))%5)); fo=np.array([f[x] for x in g])
            for k in range(5):
                a,b=np.where(fo!=k)[0],np.where(fo==k)[0]; m,rf=fit(X,K,y,g,a); P[s,b]=m.predict_proba(T(X,K,b,rf))[:,1]
        p=P.mean(0); print(nm,'big',ci(p,y,g,big,500),'all',ci(p,y,g,big|True,500),'big: ahead of equity/assets by',ci(p,y,g,big,500,eq))
    print('equity/assets alone big',ci(eq,y,g,big,500),'all',ci(eq,y,g,big|True,500))
    for k in FULL:
        c=X[k];m=big&~np.isnan(c); print(f'  {k:7s} AUC {roc_auc_score(y[m],c[m]):.2f} failed {np.median(c[m&(y==1)]):.2f} going {np.median(c[m&(y==0)]):.2f} missing {np.isnan(c[big&(y==1)]).mean():.2f}/{np.isnan(c[big&(y==0)]).mean():.2f}')
