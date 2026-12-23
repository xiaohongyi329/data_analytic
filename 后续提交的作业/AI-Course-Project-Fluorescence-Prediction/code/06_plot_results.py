"""Replot saved test predictions; does not fit models or change parameters."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
p=Path(__file__).resolve().parents[1]
s=pd.read_csv(p/'reports/06_test_metrics.csv')
t=pd.read_csv(p/'reports/06_test_predictions.csv')
with plt.rc_context({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'path'}):
    fig,ax=plt.subplots(1,2,figsize=(11,4.7),layout='constrained')
    fig.get_layout_engine().set(rect=(0,.07,1,.93))
    v=s.mae_nm.to_numpy()
    ax[0].barh(range(4),v,color=['#777777','#38688f','#38688f','#9b4b0b'],alpha=.8)
    ax[0].errorbar(v,range(4),xerr=[v-s.bootstrap_mae_95_low.to_numpy(),s.bootstrap_mae_95_high.to_numpy()-v],fmt='none',ecolor='black',capsize=3)
    ax[0].set_yticks(range(4),['中位数基线','岭回归＋主溶剂','随机森林＋主溶剂','随机森林仅结构']);ax[0].invert_yaxis()
    ax[0].set(xlabel='测试集 MAE（nm）',title='A  固定测试集：191 条记录 / 107 组')
    yt=t.emission_nm;yp=t.forest_prediction_nm
    lo=min(yt.min(),yp.min())-15;hi=max(yt.max(),yp.max())+15
    ax[1].scatter(yt,yp,s=20,alpha=.65,color='#38688f')
    ax[1].plot([lo,hi],[lo,hi],'--',color='#555555',label='预测＝实验')
    ax[1].set(xlabel='实验发射波长（nm）',ylabel='随机森林预测（nm）',title='B  主模型预测与实验',xlim=(lo,hi),ylim=(lo,hi))
    ax[1].set_aspect('equal',adjustable='box');ax[1].legend(frameon=False)
    fig.text(.02,.015,'误差线：按分子组抽样的 MAE 95% bootstrap 区间；不是单条预测区间。',fontsize=9)
    for ext in ['png','svg']:fig.savefig(p/f'figures/06_final_test.{ext}',dpi=180,facecolor='white')
    plt.close(fig)
