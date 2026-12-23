"""Regenerate stage-5 figure from saved CV results, without refitting models."""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
root=Path(__file__).resolve().parents[1]
s=pd.read_csv(root/'reports/05_selected_cv_summary.csv')
folds=pd.read_csv(root/'reports/05_cv_all_folds.csv')
with plt.rc_context({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'path'}):
    fig,ax=plt.subplots(figsize=(10,5),layout='constrained')
    for i,row in s.iterrows():
        ax.barh(i,row.mean_fold_mae_nm,height=.6,color=['#747474','#38688f','#38688f','#9b4b0b'][i],alpha=.8)
        values=folds.loc[folds.configuration.eq(row.configuration),'mae_nm'].to_numpy()
        ax.scatter(values,i+np.linspace(-.15,.15,5),s=22,facecolors='white',edgecolors='black',linewidths=.8,zorder=3)
        ax.text(row.mean_fold_mae_nm+1.3,i+.31,f'均值 {row.mean_fold_mae_nm:.2f}',va='center',fontsize=9)
    ax.set_yticks(range(len(s)),s.label)
    ax.invert_yaxis()
    ax.set(xlabel='开发集五折验证 MAE（nm，越低越好）',title='第五步：开发集模型比较，尚未评价最终测试集',xlim=(0,s.mean_fold_mae_nm.max()*1.15))
    fig.text(.02,.005,'柱长：五折 MAE 平均值；白点：每折 MAE。点的离散不等于置信区间。',fontsize=9)
    for ext in ['png','svg']:fig.savefig(root/f'figures/05_development_comparison.{ext}',dpi=180,facecolor='white')
    plt.close(fig)
