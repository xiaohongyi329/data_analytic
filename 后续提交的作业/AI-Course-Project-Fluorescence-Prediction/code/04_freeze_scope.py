"""Scope and condition audit, final pre-model partitions. No model is fitted.
Run after steps 1-3. Requires numpy, pandas, sklearn, RDKit, bs4.
Optional --paper-xml: locally retrieved Europe PMC full text for PMC8163444.
No records or measured targets are removed/changed from step-2 candidates.
"""
import os, sys, json, hashlib, argparse
from pathlib import Path
if os.environ.get('CHEM_DEPS'):
    sys.path.insert(0,os.environ['CHEM_DEPS'])
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit,GroupKFold
from rdkit import Chem
from rdkit.Chem.Scaffolds import MurckoScaffold

ROOT=Path(__file__).resolve().parents[1]
D,R=ROOT/'data',ROOT/'reports'
parser=argparse.ArgumentParser()
parser.add_argument('--paper-xml',type=Path)
args=parser.parse_args()
c=pd.read_csv(D/'02_emission_candidates.csv')
old=pd.read_csv(D/'03_split_assignments.csv')
lookup={s:Chem.MolFromSmiles(s) for s in c.molecule_canonical.unique()}
c['connectivity_group']=c.molecule_canonical.map(lambda s:Chem.MolToSmiles(lookup[s],isomericSmiles=False))
c['scaffold_audit']=c.molecule_canonical.map(lambda s:MurckoScaffold.MurckoScaffoldSmiles(mol=lookup[s],includeChirality=False))
joined=c.merge(old[['record_id','partition']],on='record_id',validate='one_to_one')
stereo_groups=c.groupby('connectivity_group').molecule_canonical.nunique()
related=stereo_groups[stereo_groups>1].index
c.loc[c.connectivity_group.isin(related)].to_csv(R/'04_related_structures.csv',index=False,encoding='utf-8-sig')

source_doi='10.1039/d0sc03314f'
# Rows identified by matching original Table 1, medium, and recorded substituents.
evidence=[
    ('CY-0195','BRosol-P','PBS pH 7.4; 0.1% DMSO',476,591),
    ('CY-0196','BRosol-P','Dichloromethane; 1% DMSO',517,585),
    ('CY-0799','BRosol-E','Dichloromethane; 1% DMSO',478,591),
    ('CY-0800','BRosol-E','Ethanol; 1% DMSO',471,595),
    ('CY-1494','BRosol','Dichloromethane; 1% DMSO',525,611),
    ('CY-1495','BRosol','PBS pH 7.4; 0.1% DMSO',516,586),
    ('CY-1496','BRosol','Acetonitrile; 1% DMSO',515,589),
    ('CY-1497','BRosol','Ethanol; 1% DMSO',520,595),
]
ev=pd.DataFrame(evidence,columns=['record_id','paper_compound','reported_medium','paper_absorption_nm','paper_emission_nm'])
raw_audit=pd.read_csv(R/'01_record_audit.csv')
original_wave=c[['record_id','source_csv_line','emission_nm','solvent_canonical','Reference']].merge(
    raw_audit[['source_csv_line','Ex (nm)_numeric']],on='source_csv_line',validate='one_to_one')
ev=ev.merge(original_wave,on='record_id',validate='one_to_one')
ev['emission_match']=ev.emission_nm.eq(ev.paper_emission_nm)
ev['other_peak_matches_paper_absorption']=ev['Ex (nm)_numeric'].eq(ev.paper_absorption_nm)
assert ev.emission_match.all() and ev.other_peak_matches_paper_absorption.all()
ev['verification_level']='Table 1 numeric peak/medium match; substituent appearance checked; not full independent structure elucidation'
ev['paper_url']='https://pmc.ncbi.nlm.nih.gov/articles/PMC8163444/'
ev.to_csv(R/'04_source_value_checks.csv',index=False,encoding='utf-8-sig')
if args.paper_xml:
    from bs4 import BeautifulSoup
    soup=BeautifulSoup(args.paper_xml.read_text(encoding='utf-8'),'xml')
    table=soup.find('table-wrap',id='tab1')
    assert table is not None
    # Read only relevant factual table rows into a compact source-evidence extract.
    extracted=[]
    compound='BRosol'
    for tr in table.find('tbody').find_all('tr',recursive=False):
        cells=[td.get_text(' ',strip=True) for td in tr.find_all('td',recursive=False)]
        if len(cells)==1 and cells[0] in ['BRosol-E','BRosol-P']:
            compound=cells[0]
        if len(cells)==6 and cells[1].isdigit() and cells[2].isdigit():
            extracted.append({'compound':compound,'medium_text':cells[0],
                'absorption_nm':int(cells[1]),'emission_nm':int(cells[2])})
    pd.DataFrame(extracted).to_csv(R/'04_paper_table1_peak_extract.csv',index=False,encoding='utf-8-sig')
    for item in evidence:
        _,name,_,abs_nm,em_nm=item
        assert any(x['compound']==name and x['absorption_nm']==abs_nm and x['emission_nm']==em_nm for x in extracted)
    (R/'04_paper_evidence.json').write_text(json.dumps({
        'doi':source_doi,'pmcid':'PMC8163444',
        'access_url':'https://www.ebi.ac.uk/europepmc/webservices/rest/PMC8163444/fullTextXML',
        'source_xml_sha256':hashlib.sha256(args.paper_xml.read_bytes()).hexdigest(),
        'evidence_location':'Table 1 and its footnote',
        'observations':['Paper studies benzo-rosol/rosamine derivatives; not a collection solely of Cy7.',
          'Two audited nominal-water records correspond to PBS pH 7.4 with 0.1% DMSO.',
          'Organic media in this table include 1% DMSO.',
          'Eight audited emission peaks agree with Table 1; no assertion that all dataset values are verified.']},ensure_ascii=False,indent=2),encoding='utf-8')

# Keep the original labels as coarse reported-medium inputs, annotate known conditions.
c['nominal_solvent_smiles']=c.solvent_canonical
c['known_medium_qualification']=c.record_id.map(ev.set_index('record_id').reported_medium).fillna('not independently checked')
c['source_table_peak_checked']=c.record_id.isin(ev.record_id)
c['dataset_scope']='author Cyanine subset; heterogeneous dye collection; no comprehensive family reclassification'
c.to_csv(D/'04_modeling_records.csv',index=False,encoding='utf-8-sig')

dev_idx,te_idx=next(GroupShuffleSplit(n_splits=1,test_size=.2,random_state=42).split(c,groups=c.connectivity_group))
assignment=pd.DataFrame({'record_id':c.record_id,'molecule_canonical':c.molecule_canonical,
    'connectivity_group':c.connectivity_group,'partition':'test','validation_fold':-1})
assignment.loc[dev_idx,'partition']='development'
dev=c.iloc[dev_idx]
folds=GroupKFold(n_splits=5,shuffle=True,random_state=42)
fold_counts=[]
for fold,(tr,va) in enumerate(folds.split(dev,groups=dev.connectivity_group)):
    assert set(dev.iloc[tr].connectivity_group).isdisjoint(dev.iloc[va].connectivity_group)
    assignment.loc[dev_idx[va],'validation_fold']=fold
    fold_counts.append({'fold':fold,'training_records':len(tr),'validation_records':len(va),
        'training_groups':int(dev.iloc[tr].connectivity_group.nunique()),
        'validation_groups':int(dev.iloc[va].connectivity_group.nunique()),
        'unseen_validation_solvent_records':int((~dev.iloc[va].solvent_canonical.isin(dev.iloc[tr].solvent_canonical)).sum())})
assert assignment.groupby('connectivity_group').partition.nunique().max()==1
assert assignment[assignment.partition.eq('development')].groupby('connectivity_group').validation_fold.nunique().max()==1
assignment.to_csv(D/'04_split_assignments.csv',index=False,encoding='utf-8-sig')
combined=c.merge(assignment[['record_id','partition']],on='record_id',validate='one_to_one')
test=c.iloc[te_idx]
summary={'no_model_fitted':True,'input_records':len(c),'retained_records':len(c),'excluded_records_in_step4':0,
    'canonical_stereospecific_molecules':int(c.molecule_canonical.nunique()),
    'connectivity_groups_ignoring_stereochemistry':int(c.connectivity_group.nunique()),
    'groups_with_multiple_stereospecific_strings':len(related),
    'step3_connectivity_groups_spanning_dev_test':int((joined.groupby('connectivity_group').partition.nunique()>1).sum()),
    'development_records':len(dev),'development_stereospecific_molecules':int(dev.molecule_canonical.nunique()),
    'development_connectivity_groups':int(dev.connectivity_group.nunique()),
    'test_records':len(test),'test_stereospecific_molecules':int(test.molecule_canonical.nunique()),
    'test_connectivity_groups':int(test.connectivity_group.nunique()),
    'final_connectivity_overlap':0,'cv_folds':fold_counts,
    'unseen_test_solvent_records':int((~test.solvent_canonical.isin(dev.solvent_canonical)).sum()),
    'total_scaffolds':int(c.scaffold_audit.nunique()),
    'scaffolds_spanning_partitions':int((combined.groupby('scaffold_audit').partition.nunique()>1).sum()),
    'reference_strings_spanning_partitions':int((combined.groupby('Reference').partition.nunique()>1).sum()),
    'source_emission_peaks_checked':len(ev),'source_emission_peaks_matching':int(ev.emission_match.sum()),
    'known_nominal_water_but_PBS_records':int(ev.reported_medium.str.startswith('PBS').sum()),
    'scope_decision':'Retain all 1096 emission candidates as heterogeneous public dye records. Do not label all as cyanine, Cy7 or near-infrared.',
    'features':'Reuse unchanged structure descriptors and fingerprints from step3; use original nominal solvent category, not corrected full-medium claims.'}
(R/'04_scope_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')

plan=json.loads((R/'03_analysis_plan.json').read_text(encoding='utf-8'))
plan.update({'status':'Frozen before any model fitting; document later deviations',
    'input_source':'04_modeling_records.csv; 04_split_assignments.csv; unchanged 03_molecular_descriptors.csv and 03_morgan_features.npz',
    'grouping':'connectivity_group: canonical SMILES with stereochemical annotations ignored for GROUPING ONLY; retain original stereospecific structures as model inputs',
    'secondary_metrics':['RMSE','R2','connectivity-group-balanced MAE (mean absolute error within group, then equal average across groups)'],
    'solvent_features':'one-hot nominal_solvent_smiles, fit within each training fold; coarse recorded medium label, not full solvent/pH/cosolvent conditions',
    'reliability':'1000 paired test CONNECTIVITY-GROUP bootstrap resamples, seed 42; all rows per sampled group retained; percentile intervals for MAE and paired differences. Additional fixed-model sensitivity excludes the eight condition-audited records; report group/record counts and do not claim random source-quality sampling.',
    'scope_notes':['Keep 1096 records without score-driven filtering; broaden title to public dye fluorescence prediction.',
        'Eight peaks and medium annotations checked in one primary source; remaining rows not independently source-value checked.',
        'Eight audited records include known buffers/co-solvents; nominal category is incomplete. Do not silently relabel only these inputs.',
        'Final split replaces provisional step3 assignments before any models were fit.',
        'Primary interpretation is within-source-distribution prediction for held-out connectivity groups, not new scaffolds or labs.']})
plan['models']['random_forest_structure_only']={'n_estimators':300,'hyperparameters':'Reuse selected RF+nominal-solvent settings; no independent tuning in primary ablation','random_state':42}
plan['forbidden_inputs']+=['scaffold_audit','source_table_peak_checked','known_medium_qualification','dataset_scope','connectivity_group as a model feature','partition','validation_fold']
(R/'04_analysis_plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [D/'Dataset_Cyanine_original.csv',D/'04_modeling_records.csv',D/'04_split_assignments.csv',D/'03_molecular_descriptors.csv',D/'03_morgan_features.npz',R/'04_analysis_plan.json']}
(R/'04_frozen_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
