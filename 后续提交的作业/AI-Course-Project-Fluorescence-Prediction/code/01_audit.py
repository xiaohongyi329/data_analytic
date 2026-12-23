"""Read-only audit. Python 3.12, pandas 2.2+, RDKit 2025.9.6.
Run: python code/01_audit.py (from the project folder).
Optional: set CHEM_DEPS to a directory containing an isolated RDKit install.
No rows are removed and no missing values are imputed.
"""
import os
import sys
from pathlib import Path
if os.environ.get('CHEM_DEPS'):
    sys.path.insert(0, os.environ['CHEM_DEPS'])
import hashlib
import json
import math
from collections import Counter
import pandas as pd
from rdkit import Chem, rdBase

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/Dataset_Cyanine_original.csv'
OUT = ROOT / 'reports'
OUT.mkdir(exist_ok=True)
d = pd.read_csv(RAW, encoding='utf-8-sig', dtype=str, keep_default_na=False)
original = d.copy()
d.insert(0, 'source_csv_line', range(2, len(d) + 2))
summary = {'rows': len(d), 'columns': list(original.columns),
           'sha256': hashlib.sha256(RAW.read_bytes()).hexdigest(),
           'rdkit_version': rdBase.rdkitVersion,
           'missing_fields': {c: int(original[c].str.strip().eq('').sum()) for c in original},
           'exact_duplicate_excess_rows': int(original.duplicated().sum())}

for col, prefix in [('SMILES', 'molecule'), ('Solvent', 'solvent')]:
    parsed = {}
    for value in d[col].unique():
        mol = Chem.MolFromSmiles(value.strip()) if value.strip() else None
        parsed[value] = Chem.MolToSmiles(mol, isomericSmiles=True) if mol is not None else None
    d[prefix + '_canonical'] = d[col].map(parsed)
    summary[prefix] = {'unique_raw_strings': int(d[col].nunique()),
        'unique_canonical': int(d[prefix + '_canonical'].nunique()),
        'invalid_rows': int(d[prefix + '_canonical'].isna().sum()),
        'invalid_strings': [v for v, canonical in parsed.items() if canonical is None]}

for col in ['Ex (nm)', 'Em (nm)', 'ST (nm)', 'QY']:
    n = pd.to_numeric(d[col], errors='coerce')
    finite = n.notna() & n.map(lambda v: math.isfinite(v) if pd.notna(v) else False)
    d[col + '_numeric'] = n
    summary[col] = {'numeric_count': int(finite.sum()),
        'nonempty_nonnumeric_count': int((d[col].str.strip().ne('') & ~finite).sum()),
        'nonpositive_count': int((n[finite] <= 0).sum()),
        'min': float(n[finite].min()), 'median': float(n[finite].median()),
        'max': float(n[finite].max())}
    if col == 'QY':
        summary[col]['outside_0_1'] = int(((n < 0) | (n > 1)).sum())

em = d['Em (nm)_numeric']
candidate = d[em.notna() & (em > 0) & em.map(lambda x: math.isfinite(x) if pd.notna(x) else False)
              & d.molecule_canonical.notna() & d.solvent_canonical.notna()].copy()
groups = candidate.groupby(['molecule_canonical', 'solvent_canonical'])['Em (nm)_numeric'].agg(['size', 'min', 'max', 'nunique'])
repeated = groups[groups['size'] > 1].copy()
repeated['range_nm'] = repeated['max'] - repeated['min']
summary['emission_candidates'] = {'rows': len(candidate),
    'molecules': int(candidate.molecule_canonical.nunique()),
    'solvents': int(candidate.solvent_canonical.nunique()),
    'unique_molecule_solvent_pairs': len(groups),
    'repeated_pair_groups': len(repeated),
    'repeated_pairs_with_different_emission': int((repeated['nunique'] > 1).sum()),
    'largest_within_pair_range_nm': float(repeated.range_nm.max()) if len(repeated) else 0,
    'molecules_with_multiple_rows': int((candidate.groupby('molecule_canonical').size() > 1).sum()),
    'nonempty_reference_rows': int(candidate.Reference.str.strip().ne('').sum()),
    'unique_reference_strings': int(candidate.Reference.nunique()),
    'top_solvent_smiles': {str(k): int(v) for k,v in candidate.solvent_canonical.value_counts().head(8).items()}}
both = d['Ex (nm)_numeric'].notna() & em.notna()
summary['emission_below_ex_column_rows'] = int((em[both] < d.loc[both, 'Ex (nm)_numeric']).sum())
complete_st = d[['Ex (nm)_numeric', 'Em (nm)_numeric', 'ST (nm)_numeric']].dropna()
st_error = (complete_st['Em (nm)_numeric'] - complete_st['Ex (nm)_numeric'] - complete_st['ST (nm)_numeric']).abs()
summary['ST_target_leakage_check'] = {'complete_rows': len(complete_st),
    'equal_to_Em_minus_Ex_within_0_1nm': int((st_error <= 0.1).sum()),
    'max_difference_nm': float(st_error.max()),
    'decision': 'Exclude ST from emission-prediction inputs: it encodes the target.'}
summary['notes'] = [
    'Ex column meaning needs confirmation against author methods and sampled original papers; do not equate excitation and absorption maxima without verification.',
    'Canonicalization preserves charges, disconnected components and specified stereochemistry; it does not normalize tautomers, salts or protonation states.',
    'Successful SMILES parsing is a syntax/valence check, not proof of correct structures, cyanine subclass or experimental measurements.',
    'Candidate records are provisional; no source-paper review or final duplicate handling has been performed.',
    'No rows were deleted, missing values filled, or models fitted.'
]
d.to_csv(OUT / '01_record_audit.csv', index=False, encoding='utf-8-sig')
repeated.reset_index().to_csv(OUT / '01_repeated_pairs.csv', index=False, encoding='utf-8-sig')
(OUT / '01_audit_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(summary, ensure_ascii=False, indent=2))
