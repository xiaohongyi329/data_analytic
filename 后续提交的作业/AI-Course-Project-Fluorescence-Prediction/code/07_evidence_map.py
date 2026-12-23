"""Build a claim-to-result map from saved outputs; no model fitting."""
from pathlib import Path
import json
import pandas as pd
p=Path(__file__).resolve().parents[1];r=p/'reports'
m=pd.read_csv(r/'06_test_metrics.csv').set_index('model')
d=pd.read_csv(r/'06_paired_differences.csv').set_index('comparison')
s=json.loads((r/'04_scope_summary.json').read_text())
rows=[]
def add(id,claim,source,locator):
    rows.append({'claim_id':id,'claim':claim,'evidence_file':source,'locator':locator,
        'verification':'programmatically reconciled to saved results; user review pending'})
add('C01',f"候选记录{s['retained_records']}条，开发{s['development_records']}条，测试{s['test_records']}条",'04_scope_summary.json','retained_records/development_records/test_records')
for id,key,label in [('C02','baseline','基线'),('C03','ridge','岭回归'),('C04','forest','随机森林＋主溶剂'),('C05','forest_no_solvent','随机森林仅结构')]:
    add(id,f"{label}测试MAE={m.loc[key,'mae_nm']:.2f} nm，RMSE={m.loc[key,'rmse_nm']:.2f} nm",'06_test_metrics.csv',f'model={key}; mae_nm/rmse_nm')
for id,key,label in [('C06','baseline minus forest','相对基线'),('C07','ridge minus forest','相对岭回归'),('C08','forest_no_solvent minus forest','加入主溶剂')]:
    z=d.loc[key]
    add(id,f"{label}MAE差值={z.mae_reduction_nm:.2f} nm，成对区间{z.paired_group_bootstrap_95_low:.2f}至{z.paired_group_bootstrap_95_high:.2f} nm",'06_paired_differences.csv',f'comparison={key}')
add('C09',f"主模型最大测试绝对误差={m.loc['forest','max_absolute_error_nm']:.2f} nm",'06_test_metrics.csv','model=forest; max_absolute_error_nm')
add('C10','核对一篇原文中8条发射峰；不代表全库核验','04_source_value_checks.csv','all 8 rows; emission_match=True')
pd.DataFrame(rows).to_csv(r/'07_claim_evidence.csv',index=False,encoding='utf-8-sig')
assert (m.n_records==191).all()
assert s['development_records']+s['test_records']==s['retained_records']==1096
assert d.loc['forest_no_solvent minus forest','paired_group_bootstrap_95_low']<0<d.loc['forest_no_solvent minus forest','paired_group_bootstrap_95_high']
print('10 claims linked and reconciled; no additional analysis or model fitting.')
