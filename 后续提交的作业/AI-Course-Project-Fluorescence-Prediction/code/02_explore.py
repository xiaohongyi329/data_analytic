"""Provisional emission subset and descriptive plots; no model fitting.
Run after 01_audit.py. Dependencies: pandas, numpy, matplotlib.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports'
FIG=ROOT/'figures'
FIG.mkdir(exist_ok=True)
d=pd.read_csv(OUT/'01_record_audit.csv')
em=pd.to_numeric(d['Em (nm)_numeric'], errors='coerce')
keep=np.isfinite(em)&(em>0)&d.molecule_canonical.notna()&d.solvent_canonical.notna()
c=d.loc[keep,['source_csv_line','SMILES','Solvent','molecule_canonical','solvent_canonical','Em (nm)_numeric','Reference']].copy()
c=c.rename(columns={'Em (nm)_numeric':'emission_nm'})
c.insert(0,'record_id',c.source_csv_line.map(lambda x:f'CY-{int(x):04d}'))
c.to_csv(ROOT/'data/02_emission_candidates.csv',index=False,encoding='utf-8-sig')
names={'O':'水','CO':'甲醇','CCO':'乙醇','CS(C)=O':'DMSO','CN(C)C=O':'DMF','ClCCl':'二氯甲烷','CC#N':'乙腈','ClC(Cl)Cl':'氯仿','C1CCOC1':'四氢呋喃','CC(C)=O':'丙酮','CCOC(C)=O':'乙酸乙酯','Cc1ccccc1':'甲苯','CCCCCC':'正己烷','C1COCCO1':'1,4-二氧六环'}
assert set(c.solvent_canonical)<=set(names)
counts=c.solvent_canonical.value_counts()
counts.rename_axis('solvent_smiles').reset_index(name='records').assign(solvent_name=lambda x:x.solvent_smiles.map(names)).to_csv(OUT/'02_solvent_counts.csv',index=False,encoding='utf-8-sig')
per=c.groupby('molecule_canonical').size()
summary={'candidate_rows':len(c),'excluded_missing_emission':int(em.isna().sum()),'molecules':int(c.molecule_canonical.nunique()),'solvents':int(counts.size),'emission_quantiles':{str(k):float(v) for k,v in c.emission_nm.quantile([0,.25,.5,.75,1]).items()},'molecule_record_counts':{str(k):int(v) for k,v in per.value_counts().sort_index().items()},'histogram_edges_nm':list(range(475,951,25)),'scope':'Descriptive exploratory statistics of records, not independent replicated experiments; no causal solvent comparisons.'}
(OUT/'02_exploration_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
with plt.rc_context({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':11,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'path'}):
    fig,ax=plt.subplots(1,2,figsize=(12,4.7),layout='constrained')
    ax[0].hist(c.emission_nm,bins=summary['histogram_edges_nm'],color='#38688f',edgecolor='white')
    ax[0].set(title='A  发射波长分布（1,096 条记录）',xlabel='实验发射波长（nm）',ylabel='记录数',xlim=(475,950))
    ax[0].axvline(c.emission_nm.median(),color='#9b4b0b',linestyle='--',linewidth=1.6,label='中位数 703.5 nm')
    ax[0].legend(frameon=False)
    y=np.arange(len(counts))
    ax[1].barh(y,counts.values,color='#38688f')
    ax[1].set_yticks(y,[names[x] for x in counts.index])
    ax[1].invert_yaxis()
    ax[1].set(title='B  不同溶剂的记录数量',xlabel='记录数',xlim=(0,290))
    for i,v in enumerate(counts):ax[1].text(v+3,i,str(v),va='center',fontsize=9)
    fig.savefig(FIG/'02_data_overview.png',dpi=180,facecolor='white')
    fig.savefig(FIG/'02_data_overview.svg',facecolor='white')
    plt.close(fig)
print(json.dumps(summary,ensure_ascii=False,indent=2))
