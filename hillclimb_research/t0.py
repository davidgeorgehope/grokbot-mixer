from common import *
t=time.time(); D,Xtr,y3,grp,gw,info,mixes=load_train(); print('load',time.time()-t, Xtr.shape, len(grp), len(set(mixes)), len(set(info['dj'])), grp.min(), grp.max())
import collections; print(collections.Counter(info['dj']).most_common(12))
y,w=labels_weights(y3,grp,gw,info,{'dj_pow':0.5,'len_bal':1,'len_w':4.0}); print(np.bincount(y.astype(int))[:32])
sys.path.insert(0,'/workspace/mixes/hillclimb_research/base')
import lightgbm as lgb
keep=w>0; idx=np.repeat(keep,grp)
t=time.time(); c=time.process_time()
m=lgb.LGBMRanker(objective='lambdarank',n_estimators=150,num_leaves=7,learning_rate=0.05,min_child_samples=100,reg_lambda=5.0,subsample=0.7,subsample_freq=1,colsample_bytree=0.7,random_state=1,verbose=-1,n_jobs=2,label_gain=list(range(32)))
m.fit(Xtr[idx],y[idx],group=grp[keep],sample_weight=np.repeat(w[keep],grp[keep]))
print('one member 150 trees: wall',time.time()-t,'cpu',time.process_time()-c)
