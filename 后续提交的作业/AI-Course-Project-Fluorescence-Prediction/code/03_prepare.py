"""Prepare deterministic features and group splits. Does not fit any model.
Dependencies: pandas, numpy, sklearn 1.8.0, RDKit 2025.9.6, Pillow.
If needed, set CHEM_DEPS to an isolated RDKit install directory.
"""
import os
import sys
from pathlib import Path
if os.environ.get('CHEM_DEPS'):
    sys.path.insert(0, os.environ['CHEM_DEPS'])
import hashlib
import json
import numpy as np
import pandas as pd
import sklearn
from sklearn.model_selection import GroupShuffleSplit, GroupKFold
from rdkit import Chem, DataStructs, rdBase
from rdkit.Chem import Descriptors, rdMolDescriptors, Draw, rdFingerprintGenerator

ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'data'
R=ROOT/'reports'
F=ROOT/'figures'
d=pd.read_csv(D/'02_emission_candidates.csv')
SEED=42
dev_idx,test_idx=next(GroupShuffleSplit(n_splits=1,test_size=0.2,random_state=SEED).split(d,groups=d.molecule_canonical))
dev=d.iloc[dev_idx]
split=pd.DataFrame({'record_id':d.record_id,'molecule_group':d.molecule_canonical,'partition':'test','validation_fold':-1})
split.loc[dev_idx,'partition']='development'
folds=GroupKFold(n_splits=5,shuffle=True,random_state=SEED)
for fold,(tr,va) in enumerate(folds.split(dev,groups=dev.molecule_canonical)):
    assert set(dev.iloc[tr].molecule_canonical).isdisjoint(dev.iloc[va].molecule_canonical)
    split.loc[dev_idx[va],'validation_fold']=fold
assert set(d.iloc[dev_idx].molecule_canonical).isdisjoint(d.iloc[test_idx].molecule_canonical)
assert split.groupby('molecule_group').partition.nunique().max()==1
assert len(split)==1096 and split.record_id.is_unique
split.to_csv(D/'03_split_assignments.csv',index=False,encoding='utf-8-sig')

descriptor_fns={
    'MolWt':Descriptors.MolWt,'MolLogP':Descriptors.MolLogP,
    'TPSA':Descriptors.TPSA,'HBD':Descriptors.NumHDonors,
    'HBA':Descriptors.NumHAcceptors,'RotatableBonds':Descriptors.NumRotatableBonds,
    'RingCount':Descriptors.RingCount,'AromaticRings':Descriptors.NumAromaticRings,
    'FractionCSP3':Descriptors.FractionCSP3,'HeavyAtoms':Descriptors.HeavyAtomCount,
    'FormalCharge':Chem.GetFormalCharge,
    'Heteroatoms':Descriptors.NumHeteroatoms,
}
generator=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=1024,includeChirality=True)
feature_rows=[]
fingerprints={}
for s in sorted(d.molecule_canonical.unique()):
    m=Chem.MolFromSmiles(s)
    assert m is not None
    row={'molecule_canonical':s,**{k:float(fn(m)) for k,fn in descriptor_fns.items()}}
    feature_rows.append(row)
    a=np.zeros(1024,dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(generator.GetFingerprint(m),a)
    fingerprints[s]=a
features=pd.DataFrame(feature_rows)
assert np.isfinite(features[list(descriptor_fns)].to_numpy()).all()
features.to_csv(D/'03_molecular_descriptors.csv',index=False,encoding='utf-8-sig')
matrix=np.stack([fingerprints[s] for s in d.molecule_canonical])
assert matrix.shape==(1096,1024)
np.savez_compressed(D/'03_morgan_features.npz',record_id=d.record_id.to_numpy(dtype=str),fingerprints=matrix)

# Examples come only from development data; deterministic positions, no selection on wavelength.
unique_dev=sorted(dev.molecule_canonical.unique())
positions=[0,len(unique_dev)//2,len(unique_dev)-1]
examples=[]
for s in [unique_dev[p] for p in positions]:
    row=dev.loc[dev.molecule_canonical.eq(s)].iloc[0]
    vals=features.loc[features.molecule_canonical.eq(s)].iloc[0].to_dict()
    examples.append({'record_id':row.record_id,'source_csv_line':int(row.source_csv_line),
        'molecule_canonical':s,'solvent_canonical':row.solvent_canonical,
        'reference':row.Reference,'MolWt':vals['MolWt'],'TPSA':vals['TPSA'],
        'FormalCharge':vals['FormalCharge'],'fingerprint_on_bits':int(fingerprints[s].sum())})
img=Draw.MolsToGridImage([Chem.MolFromSmiles(e['molecule_canonical']) for e in examples],
    molsPerRow=1,subImgSize=(1000,340),
    legends=[f"{e['record_id']} | MW {e['MolWt']:.1f} | TPSA {e['TPSA']:.1f} | charge {e['FormalCharge']:+.0f}" for e in examples])
img.save(F/'03_structure_examples.png')
pd.DataFrame(examples).to_csv(R/'03_structure_examples.csv',index=False,encoding='utf-8-sig')

fold_summary=[]
for i in range(5):
    va=split.loc[split.validation_fold.eq(i)]
    tr=split.loc[split.partition.eq('development') & split.validation_fold.ne(i)]
    fold_summary.append({'fold':i,'training_rows':len(tr),'training_molecules':int(tr.molecule_group.nunique()),'validation_rows':len(va),'validation_molecules':int(va.molecule_group.nunique())})
summary={'seed':SEED,'no_model_fitted':True,'dataset_status':'Provisional: scope audit required before model fitting; scope changes require regenerated splits and documented reasons.', 'development_rows':len(dev_idx),
    'development_molecules':int(d.iloc[dev_idx].molecule_canonical.nunique()),
    'test_rows':len(test_idx),'test_molecules':int(d.iloc[test_idx].molecule_canonical.nunique()),
    'molecule_overlap':0,'development_validation_folds':fold_summary,
    'fixed_descriptor_names':list(descriptor_fns),'fingerprint_size':1024,
    'split_file_sha256':hashlib.sha256((D/'03_split_assignments.csv').read_bytes()).hexdigest(),
    'versions':{'rdkit':rdBase.rdkitVersion,'sklearn':sklearn.__version__,'pandas':pd.__version__,'numpy':np.__version__},
    'note':'Test labels have not been scored, but full-dataset descriptive statistics were inspected in steps 1-2; this is a fixed holdout, not an external prospective validation.'}
(R/'03_preparation_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
plan={'status':'Planned before fitting; NOT final data lock. Audit dye-family scope first. If scope changes, regenerate partitions before fitting and record reasons; never select scope by model scores.',
    'input_source':'02_emission_candidates.csv; 03_split_assignments.csv',
    'target':'emission_nm',
    'molecule_features':'12 fixed descriptors + 1024-bit chiral Morgan fingerprint, radius 2',
    'solvent_features':'one-hot solvent_canonical; fit vocabulary on each training fold; handle_unknown=ignore; report unseen-solvent counts',
    'forbidden_inputs':['Ex (nm)','ST (nm)','QY','extinction coefficients','Reference','source_csv_line','record_id'],
    'preprocessing':'Ridge: StandardScaler on 12 descriptors fit inside each fold; no scaling of bits. RF: no scaling. No label imputation. One-hot fit inside each fold.',
    'models':{'median_baseline':{'strategy':'training-fold median'},
        'ridge_structure_solvent':{'alpha':[0.1,1,10,100,1000]},
        'random_forest_structure_solvent':{'n_estimators':300,'min_samples_leaf':[1,3,5],'max_features':[0.3,1.0],'random_state':42},
        'random_forest_structure_only':{'n_estimators':300,'min_samples_leaf':[1,3,5],'max_features':[0.3,1.0],'random_state':42}},
    'selection':'For each family, select settings by mean of 5 development-fold record MAEs; pick main learned family by same score. RF solvent ablation: same hyperparameters as selected RF+solvent for controlled comparison; structure-only tuned results may be supplementary and explicitly labeled.',
    'primary_metric':'record-level MAE in nm',
    'secondary_metrics':['RMSE','R2','molecule-balanced MAE (mean within molecule then across molecules)'],
    'final_evaluation':'After locking settings, refit on all development rows and score all predeclared configurations on fixed test once; never choose settings based on test performance.',
    'reliability':'1000 paired bootstrap resamples of test molecule groups with seed 42, carry all rows per sampled molecule; percentile intervals for MAE and paired MAE differences. Conditional uncertainty, not retraining or external validation.',
    'error_analysis':'Report signed residuals and absolute errors, extreme errors with source IDs, counts by solvent and wavelength; no post-test exclusions to improve score.',
    'limitations':['Same scaffold families or papers may span molecule-disjoint sets; no claim of new-scaffold or new-lab generalization.','No final source-value or cyanine-subclass audit yet.','No claim of causal solvent effects or applicability to the full cyclodextrin complex.','One-hot solvent encoding does not describe new solvents mechanistically.','Morgan fingerprints are local hashed patterns; collisions possible; do not fully describe conjugation, 3D conformation or aggregation.']}
(R/'03_analysis_plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
