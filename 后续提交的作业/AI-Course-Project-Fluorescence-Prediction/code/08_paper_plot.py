"""Create manuscript-specific CV figure from saved scores without refitting."""
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
p=Path(__file__).resolve().parents[1]
s=pd.read_csv(p/'reports/05_selected_cv_summary.csv');f=pd.read_csv(p/'reports/05_cv_all_folds.csv')
with plt.rc_context({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':11,'axes.spines.top':False,'axes.spines.right':False}):
    fig,ax=plt.subplots(figsize=(10,4.8),layout='constrained')
    for i,r in s.iterrows():
        ax.barh(i,r.mean_fold_mae_nm,height=.6,color=['#777777','#38688f','#38688f','#9b4b0b'][i],alpha=.8)
        v=f.loc[f.configuration.eq(r.configuration),'mae_nm'].to_numpy()
        ax.scatter(v,i+np.linspace(-.15,.15,5),s=22,facecolors='white',edgecolors='black',zorder=3)
        ax.text(r.mean_fold_mae_nm+1.5,i+.3,f'{r.mean_fold_mae_nm:.2f}',fontsize=10,va='center')
    ax.set_yticks(range(4),s.label);ax.invert_yaxis()
    ax.set(xlim=(0,86),xlabel='开发集五折验证 MAE（nm）',title='开发集模型比较')
    fig.savefig(p/'figures/08_development_comparison.png',dpi=220,facecolor='white')
    plt.close(fig)
