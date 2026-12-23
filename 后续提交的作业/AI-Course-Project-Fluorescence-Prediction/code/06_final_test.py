"""Fixed holdout evaluation. No tuning. Run once; reports remain auditable.
Same preprocessing as step 5. Bootstrap resamples connectivity groups.
"""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler,OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
D,R,F=ROOT/'data',ROOT/'reports',ROOT/'figures'
M=ROOT/'models'; M.mkdir(exist_ok=True)
for name,sha in json.loads((R/'04_frozen_manifest.json').read_text()).items():
    p=D/name if (D/name).exists() else R/name
    assert hashlib.sha256(p.read_bytes()).hexdigest()==sha,name
locked=json.loads((R/'05_selected_parameters.json').read_text())
selection_sha=hashlib.sha256((R/'05_selected_parameters.json').read_bytes()).hexdigest()
names=json.loads((R/'03_preparation_summary.json').read_text())['fixed_descriptor_names']
c=pd.read_csv(D/'04_modeling_records.csv').merge(pd.read_csv(D/'04_split_assignments.csv')[['record_id','partition']],on='record_id',validate='one_to_one')
tr=np.flatnonzero(c.partition.eq('development')); te=np.flatnonzero(c.partition.eq('test'))
assert len(tr)==905 and len(te)==191
assert set(c.iloc[tr].connectivity_group).isdisjoint(c.iloc[te].connectivity_group)
desc=pd.read_csv(D/'03_molecular_descriptors.csv').set_index('molecule_canonical')
fp=np.load(D/'03_morgan_features.npz'); idx=pd.Index(fp['record_id']).get_indexer(c.record_id)
assert (idx>=0).all()
bitnames=[f'fp_{i}' for i in range(1024)]
X=pd.concat([pd.DataFrame(desc.loc[c.molecule_canonical,names].to_numpy(),columns=names),pd.DataFrame(fp['fingerprints'][idx],columns=bitnames)],axis=1)
X['nominal_solvent_smiles']=c.nominal_solvent_smiles.to_numpy()
y=c.emission_nm.to_numpy(); yt=y[te]
def model(family,solvent):
    tx=[('descriptors',StandardScaler() if family=='ridge' else 'passthrough',names),('fingerprint','passthrough',bitnames)]
    if solvent:tx.append(('solvent',OneHotEncoder(handle_unknown='ignore',sparse_output=False),['nominal_solvent_smiles']))
    est=Ridge(**locked['selected_ridge_params']) if family=='ridge' else RandomForestRegressor(n_estimators=300,random_state=42,n_jobs=4,**locked['selected_rf_params'])
    return Pipeline([('preprocess',ColumnTransformer(tx,remainder='drop',sparse_threshold=0)),('model',est)])
pred={'baseline':np.full(len(te),np.median(y[tr]))}
for key,family,solvent in [('ridge','ridge',True),('forest','forest',True),('forest_no_solvent','forest',False)]:
    m=model(family,solvent); m.fit(X.iloc[tr],y[tr]); pred[key]=m.predict(X.iloc[te])
    joblib.dump(m,M/f'06_{key}.joblib')
    print('fitted fixed',key,flush=True)
test=c.iloc[te].copy().reset_index(drop=True)
groups=test.connectivity_group.to_numpy()
unique=np.unique(groups); G=len(unique)
assert G==107
group_indices=[np.flatnonzero(groups==g) for g in unique]
rng=np.random.default_rng(42)
samples=rng.integers(0,G,size=(1000,G))
bootstrap={}
summaries=[]
for key,p in pred.items():
    e=np.abs(yt-p)
    sums=np.array([e[ii].sum() for ii in group_indices]); ns=np.array([len(ii) for ii in group_indices])
    boots=sums[samples].sum(axis=1)/ns[samples].sum(axis=1)
    bootstrap[key]=boots
    lo,hi=np.percentile(boots,[2.5,97.5])
    summaries.append({'model':key,'n_records':len(te),'n_groups':G,'mae_nm':float(e.mean()),'rmse_nm':float(np.sqrt(mean_squared_error(yt,p))),'r2':float(r2_score(yt,p)),
        'group_balanced_mae_nm':float(np.mean([e[ii].mean() for ii in group_indices])),
        'bootstrap_mae_95_low':float(lo),'bootstrap_mae_95_high':float(hi),
        'median_absolute_error_nm':float(np.median(e)),'max_absolute_error_nm':float(e.max())})
    test[key+'_prediction_nm']=p; test[key+'_residual_nm']=p-yt; test[key+'_absolute_error_nm']=e
summary=pd.DataFrame(summaries); summary.to_csv(R/'06_test_metrics.csv',index=False,encoding='utf-8-sig')
test.to_csv(R/'06_test_predictions.csv',index=False,encoding='utf-8-sig')
diffs=[]
for first,second in [('baseline','forest'),('ridge','forest'),('forest_no_solvent','forest')]:
    diff=bootstrap[first]-bootstrap[second]
    a=float(summary.set_index('model').loc[first,'mae_nm']-summary.set_index('model').loc[second,'mae_nm'])
    lo,hi=np.percentile(diff,[2.5,97.5])
    diffs.append({'comparison':first+' minus '+second,'mae_reduction_nm':a,'paired_group_bootstrap_95_low':float(lo),'paired_group_bootstrap_95_high':float(hi)})
pd.DataFrame(diffs).to_csv(R/'06_paired_differences.csv',index=False,encoding='utf-8-sig')
pd.DataFrame(bootstrap).to_csv(R/'06_bootstrap_mae.csv',index=False)
sens=[]
clean=~test.source_table_peak_checked.astype(bool)
for key,p in pred.items():
    for subset,mask in [('all_test',np.ones(len(test),dtype=bool)),('without_condition_audited_rows',clean.to_numpy())]:
        sens.append({'model':key,'subset':subset,'records':int(mask.sum()),'groups':int(test.loc[mask,'connectivity_group'].nunique()),'excluded_audited_rows':int((~mask).sum()),'mae_nm':float(np.mean(np.abs(yt[mask]-p[mask])))})
pd.DataFrame(sens).to_csv(R/'06_condition_sensitivity.csv',index=False,encoding='utf-8-sig')
test.sort_values('forest_absolute_error_nm',ascending=False).head(10).to_csv(R/'06_largest_errors.csv',index=False,encoding='utf-8-sig')
test['wavelength_bin']=pd.cut(test.emission_nm,[0,600,700,800,np.inf],right=False)
for field in ['nominal_solvent_smiles','wavelength_bin']:
    rows=[]
    for category,g in test.groupby(field,observed=True):
        rows.append({'category':str(category),'records':len(g),'groups':g.connectivity_group.nunique(),'forest_mae_nm':g.forest_absolute_error_nm.mean(),'ridge_mae_nm':g.ridge_absolute_error_nm.mean()})
    pd.DataFrame(rows).to_csv(R/f'06_error_by_{field}.csv',index=False,encoding='utf-8-sig')
top=test.sort_values('forest_absolute_error_nm',ascending=False).head(10)
diag={'test_scored':True,'training_records':905,'test_records':191,'test_groups':107,'selected_parameters_sha256_before_scoring':selection_sha,
 'main_model':'forest chosen before holdout evaluation','bootstrap':'1000 paired connectivity-group resamples seed42; 95% percentile intervals conditional on fixed models; not individual prediction intervals, not repeated retraining, not full paper-level dependence',
 'top10_forest_squared_error_fraction':float((top.forest_residual_nm**2).sum()/(test.forest_residual_nm**2).sum()),
 'top10_forest_absolute_error_fraction':float(top.forest_absolute_error_nm.sum()/test.forest_absolute_error_nm.sum()),
 'audited_condition_rows_in_test':int(test.source_table_peak_checked.sum()),
 'test_labels_not_used_for_fitting':True,'no_retuning_or_exclusion_after_scoring':True}
(R/'06_evaluation_record.json').write_text(json.dumps(diag,ensure_ascii=False,indent=2),encoding='utf-8')
assert selection_sha==hashlib.sha256((R/'05_selected_parameters.json').read_bytes()).hexdigest()
with plt.rc_context({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'path'}):
    fig,ax=plt.subplots(1,2,figsize=(11,4.7),layout='constrained')
    fig.get_layout_engine().set(rect=(0,.07,1,.93))
    labels=['中位数基线','岭回归＋主溶剂','随机森林＋主溶剂','随机森林仅结构']
    vals=summary.mae_nm.to_numpy(); low=summary.bootstrap_mae_95_low.to_numpy(); high=summary.bootstrap_mae_95_high.to_numpy()
    ax[0].barh(np.arange(4),vals,color=['#777777','#38688f','#38688f','#9b4b0b'],alpha=.8)
    ax[0].errorbar(vals,np.arange(4),xerr=[vals-low,high-vals],fmt='none',ecolor='black',capsize=3)
    ax[0].set_yticks(np.arange(4),labels);ax[0].invert_yaxis()
    ax[0].set(xlabel='测试集 MAE（nm）',title='A  固定测试集：191 条记录 / 107 组')
    ax[1].scatter(yt,pred['forest'],s=20,alpha=.65,color='#38688f')
    lower=min(yt.min(),pred['forest'].min())-15;upper=max(yt.max(),pred['forest'].max())+15
    ax[1].plot([lower,upper],[lower,upper],'--',color='#555555',label='预测＝实验')
    ax[1].set(xlabel='实验发射波长（nm）',ylabel='随机森林预测（nm）',title='B  主模型预测与实验',xlim=(lower,upper),ylim=(lower,upper))
    ax[1].set_aspect('equal',adjustable='box');ax[1].legend(frameon=False)
    fig.text(.02,.005,'误差线：按分子连接关系组抽样的 MAE 95% bootstrap 区间；不是单条预测区间。',fontsize=9)
    for ext in ['png','svg']:fig.savefig(F/f'06_final_test.{ext}',dpi=180,facecolor='white')
    plt.close(fig)
print(summary.to_string(index=False))
print(json.dumps({'paired_differences':diffs,'diagnostics':diag,'sensitivity':sens},ensure_ascii=False,indent=2))
