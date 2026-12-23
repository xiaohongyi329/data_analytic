"""Development-only CV. Does NOT score or fit to held-out test labels.
Run after 04_freeze_scope.py. Dependencies: numpy, pandas, sklearn, matplotlib.
"""
from pathlib import Path
import hashlib,json,time
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler,OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
D,R,F=ROOT/'data',ROOT/'reports',ROOT/'figures'
manifest=json.loads((R/'04_frozen_manifest.json').read_text())
for name,sha in manifest.items():
    p=(D/name) if (D/name).exists() else R/name
    assert hashlib.sha256(p.read_bytes()).hexdigest()==sha,name
plan=json.loads((R/'04_analysis_plan.json').read_text())
assign=pd.read_csv(D/'04_split_assignments.csv')
dev_ids=assign.loc[assign.partition.eq('development'),'record_id']
# Discard held-out rows immediately, before feature assembly or any fitting.
raw=pd.read_csv(D/'04_modeling_records.csv')
dev=raw.loc[raw.record_id.isin(dev_ids)].copy()
del raw
dev=dev.merge(assign[['record_id','partition','validation_fold']],on='record_id',validate='one_to_one')
assert len(dev)==905 and dev.partition.eq('development').all()
desc_names=json.loads((R/'03_preparation_summary.json').read_text())['fixed_descriptor_names']
desc=pd.read_csv(D/'03_molecular_descriptors.csv').set_index('molecule_canonical')
fp=np.load(D/'03_morgan_features.npz')
fp_index=pd.Index(fp['record_id'])
bits=fp['fingerprints'][fp_index.get_indexer(dev.record_id)]
X=pd.DataFrame(desc.loc[dev.molecule_canonical,desc_names].to_numpy(),columns=desc_names)
bit_names=[f'fp_{i}' for i in range(bits.shape[1])]
X=pd.concat([X,pd.DataFrame(bits,columns=bit_names)],axis=1)
X['nominal_solvent_smiles']=dev.nominal_solvent_smiles.to_numpy()
y=dev.emission_nm.to_numpy()
assert np.isfinite(X[desc_names+bit_names].to_numpy()).all()
assert not set(plan['forbidden_inputs']).intersection(X.columns)
folds=[]
for fold in range(5):
    va=np.flatnonzero(dev.validation_fold.to_numpy()==fold)
    tr=np.flatnonzero(dev.validation_fold.to_numpy()!=fold)
    assert set(dev.iloc[tr].connectivity_group).isdisjoint(dev.iloc[va].connectivity_group)
    folds.append((tr,va))

def make_model(family,params,solvent=True):
    transform=[('descriptors',StandardScaler() if family=='ridge' else 'passthrough',desc_names),
               ('fingerprint','passthrough',bit_names)]
    if solvent:
        transform.append(('solvent',OneHotEncoder(handle_unknown='ignore',sparse_output=False),['nominal_solvent_smiles']))
    pre=ColumnTransformer(transform,remainder='drop',sparse_threshold=0)
    estimator=Ridge(**params) if family=='ridge' else RandomForestRegressor(n_estimators=300,random_state=42,n_jobs=4,**params)
    return Pipeline([('preprocess',pre),('model',estimator)])

rows=[]
predictions={}
def evaluate(name,family,params,solvent=True):
    pred=np.full(len(dev),np.nan)
    for fold,(tr,va) in enumerate(folds):
        start=time.monotonic()
        if family=='baseline':
            yp=np.full(len(va),np.median(y[tr]))
        else:
            model=make_model(family,params,solvent)
            model.fit(X.iloc[tr],y[tr])
            yp=model.predict(X.iloc[va])
        pred[va]=yp
        rows.append({'configuration':name,'family':family,'fold':fold,
          'params':json.dumps(params,sort_keys=True),'uses_solvent':solvent,
          'training_records':len(tr),'validation_records':len(va),
          'mae_nm':mean_absolute_error(y[va],yp),
          'rmse_nm':np.sqrt(mean_squared_error(y[va],yp)),
          'r2':r2_score(y[va],yp),'elapsed_seconds':time.monotonic()-start})
        pd.DataFrame(rows).to_csv(R/'05_cv_all_folds.csv',index=False,encoding='utf-8-sig')
    assert np.isfinite(pred).all()
    predictions[name]=pred
    print(name,'mean_fold_MAE',np.mean([r['mae_nm'] for r in rows if r['configuration']==name]),flush=True)

evaluate('median_baseline','baseline',{},False)
for alpha in plan['models']['ridge_structure_solvent']['alpha']:
    evaluate(f'ridge_alpha_{alpha}','ridge',{'alpha':alpha})
rf=plan['models']['random_forest_structure_solvent']
for leaf in rf['min_samples_leaf']:
    for fraction in rf['max_features']:
        evaluate(f'rf_leaf_{leaf}_features_{fraction}','forest',{'min_samples_leaf':leaf,'max_features':fraction})
fold_table=pd.DataFrame(rows)
scores=fold_table.groupby(['configuration','family'],sort=False).agg(
    mean_fold_mae_nm=('mae_nm','mean'),sd_fold_mae_nm=('mae_nm','std')).reset_index()
best_ridge=scores[scores.family.eq('ridge')].sort_values(['mean_fold_mae_nm','configuration']).iloc[0].configuration
best_rf=scores[scores.family.eq('forest')].sort_values(['mean_fold_mae_nm','configuration']).iloc[0].configuration
rf_params=json.loads(fold_table.loc[fold_table.configuration.eq(best_rf),'params'].iloc[0])
evaluate('rf_structure_only_control','forest',rf_params,False)
pd.DataFrame(rows).to_csv(R/'05_cv_all_folds.csv',index=False,encoding='utf-8-sig')
all_scores=pd.DataFrame(rows).groupby(['configuration','family'],sort=False).agg(
    mean_fold_mae_nm=('mae_nm','mean'),sd_fold_mae_nm=('mae_nm','std')).reset_index()
all_scores.to_csv(R/'05_cv_parameter_summary.csv',index=False,encoding='utf-8-sig')
selected=['median_baseline',best_ridge,best_rf,'rf_structure_only_control']
labels=['中位数基线','岭回归＋结构与主溶剂','随机森林＋结构与主溶剂','随机森林＋仅结构（同参数）']
summaries=[]
out=dev[['record_id','connectivity_group','validation_fold','emission_nm','nominal_solvent_smiles']].copy()
for name,label in zip(selected,labels):
    p=predictions[name]
    out[name+'_prediction_nm']=p
    err=np.abs(y-p)
    row=all_scores.loc[all_scores.configuration.eq(name)].iloc[0].to_dict()
    row.update({'label':label,'pooled_oof_mae_nm':float(err.mean()),
      'pooled_oof_rmse_nm':float(np.sqrt(mean_squared_error(y,p))),
      'pooled_oof_r2':float(r2_score(y,p)),
      'group_balanced_oof_mae_nm':float(pd.DataFrame({'g':dev.connectivity_group.to_numpy(),'e':err}).groupby('g').e.mean().mean())})
    summaries.append(row)
pd.DataFrame(summaries).to_csv(R/'05_selected_cv_summary.csv',index=False,encoding='utf-8-sig')
out.to_csv(R/'05_development_oof_predictions.csv',index=False,encoding='utf-8-sig')
winner=min([best_ridge,best_rf],key=lambda n:float(all_scores.loc[all_scores.configuration.eq(n),'mean_fold_mae_nm'].iloc[0]))
locked={'selection_basis':'minimum mean development-fold MAE; no held-out test scoring',
    'selected_ridge_configuration':best_ridge,'selected_ridge_params':json.loads(fold_table.loc[fold_table.configuration.eq(best_ridge),'params'].iloc[0]),
    'selected_rf_configuration':best_rf,'selected_rf_params':rf_params,
    'selected_main_configuration':winner,'n_estimators':300,'random_state':42,
    'solvent_ablation':'same forest hyperparameters as selected solvent model',
    'development_records':905,'development_groups':428,'heldout_test_scored':False,
    'interpretation':'Selected development scores have tuning optimism; final holdout evaluation remains necessary.'}
(R/'05_selected_parameters.json').write_text(json.dumps(locked,ensure_ascii=False,indent=2),encoding='utf-8')
with plt.rc_context({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'path'}):
    fig,ax=plt.subplots(figsize=(10,5),layout='constrained')
    colors=['#747474','#38688f','#38688f','#9b4b0b']
    for i,(name,label,row) in enumerate(zip(selected,labels,summaries)):
        ax.barh(i,row['mean_fold_mae_nm'],height=.6,color=colors[i],alpha=.8)
        fold_maes=pd.DataFrame(rows).loc[lambda t:t.configuration.eq(name),'mae_nm'].to_numpy()
        ax.scatter(fold_maes,i+np.linspace(-.15,.15,5),marker='o',s=22,facecolors='white',edgecolors='black',linewidths=.8,zorder=3)
        ax.text(row['mean_fold_mae_nm']+1.3,i+.31,f"均值 {row['mean_fold_mae_nm']:.2f}",va='center',fontsize=9)
    ax.invert_yaxis()
    ax.set_yticks(range(4),labels)
    ax.set(xlabel='开发集五折验证 MAE（nm，越低越好）',title='第五步：开发集模型比较，尚未评价最终测试集',xlim=(0,max(s['mean_fold_mae_nm'] for s in summaries)*1.15))
    fig.text(.02,.005,'柱长：五折 MAE 平均值；白点：每折 MAE。点的离散不等于置信区间。',fontsize=9)
    fig.savefig(F/'05_development_comparison.png',dpi=180,facecolor='white')
    fig.savefig(F/'05_development_comparison.svg',facecolor='white')
    plt.close(fig)
print(json.dumps({'locked':locked,'summary':summaries},ensure_ascii=False,indent=2))
