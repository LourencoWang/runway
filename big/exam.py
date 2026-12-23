from bigfit import *; import pickle
R,X,y,g=load('practice'); m,rf=fit(X,FULL,y,g,np.arange(len(y))); pickle.dump((m,rf),open('/tmp/bigmodel.pkl','wb'))
Q,U,z,h=load('exam'); s=m.predict_proba(T(U,FULL,np.arange(len(z)),rf))[:,1]; big=np.exp(U['size'])>=7.5e6; eq=-np.nan_to_num(U['eq'],nan=np.nanmedian(X['eq'])); al=big|True
print('EXAM big: failed',z[big].sum(),'going',(1-z[big]).sum()); print('model big',ci(s,z,h,big)); print('equity/assets big',ci(eq,z,h,big)); print('difference big',ci(s,z,h,big,2000,eq)); print('model all sizes',ci(s,z,h,al),z.sum())
vb=np.exp(U['size'])>=27e6; print('over 27m: failed',z[vb].sum(),ci(s,z,h,vb))
P=m.predict_proba(T(X,FULL,np.arange(len(y)),rf))[:,1]; pb=np.exp(X['size'])>=7.5e6
hi,md=np.quantile(P[pb&(y==0)],[.9,.7]); print('bands from practice survivors: High top 10%, Medium next 20%',round(hi,3),round(md,3))
for nm,k in(('High',s>=hi),('Medium',(s>=md)&(s<hi)),('Low',s<md)): print(nm,'failed',(k&big&(z==1)).sum(),f'{(k&big&(z==1)).sum()/z[big].sum():.0%}','going',(k&big&(z==0)).sum(),f'{(k&big&(z==0)).sum()/(1-z[big]).sum():.0%}')
c=m[-1].coef_[0]; nm=[]; 
for k in FULL: nm+=[k]+([k+'_missing'] if rf[k][1] else [])
print(sorted(zip(nm,c.round(2)),key=lambda t:-abs(t[1])))
