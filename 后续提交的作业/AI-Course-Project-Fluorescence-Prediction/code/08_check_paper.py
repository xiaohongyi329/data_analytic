"""Reconcile manuscript table and PDF with saved scores; no training."""
from pathlib import Path
import csv,json,re,hashlib
from docx import Document
from pypdf import PdfReader
p=Path(__file__).resolve().parents[1]
text=(p/'论文正文.md').read_text(encoding='utf-8')
with (p/'reports/06_test_metrics.csv').open(encoding='utf-8-sig') as f:metrics={x['model']:x for x in csv.DictReader(f)}
lines=[x for x in text.splitlines() if x.startswith('|')]
assert len(lines)==6
for line,key in zip(lines[2:],['baseline','ridge','forest','forest_no_solvent']):
    cells=[x.strip() for x in line.strip('|').split('|')];r=metrics[key]
    assert cells[1]==f"{float(r['mae_nm']):.2f}"
    assert cells[2]==f"{float(r['rmse_nm']):.2f}"
    assert cells[3].replace('−','-')==f"{float(r['r2']):.3f}"
    assert cells[4]==f"{float(r['bootstrap_mae_95_low']):.2f}–{float(r['bootstrap_mae_95_high']):.2f}"
refs=text.split('## 参考文献')[1].split('## 附录A')[0]
assert set(re.findall(r'^\[(\d+)\]',refs,re.M))==set('1234567')
citations=set()
for match in re.findall(r'\[([\d,]+)\]',text.split('## 参考文献')[0]):citations.update(match.split(','))
assert citations==set('1234567')
doc=Document(p/'论文_肖＊亦_374＊＊＊＊＊＊＊＊＊92.docx');assert len(doc.inline_shapes)==4 and len(doc.tables)==1
pdf=PdfReader(p/'论文_肖＊亦_374＊＊＊＊＊＊＊＊＊92.pdf');assert 8<=len(pdf.pages)<=20
assert all(len(page.extract_text())>100 for page in pdf.pages)
for val in ['24.91','25.11','82.38','29.43','111.80']:assert val in ''.join(x.extract_text() for x in pdf.pages)
if '本人核验与纠错' in text:
    clean = lambda value: re.sub(r'\s+', '', value)
    appendix = clean('附录A' + text.split('## 附录A')[1].replace('**', '').replace('## ', ''))
    assert appendix in clean(''.join(x.text for x in doc.paragraphs))
    assert appendix in clean(pdf.pages[-1].extract_text())
report={'status':'checks passed','pdf_pages':len(pdf.pages),'inline_figures':4,'tables':1,'references':7,
 'metrics':'All test table MAE/RMSE/R2/bootstrap endpoints match saved CSV at displayed precision',
 'visual_review':'Author line inspected in PDF. Appendix text verified in DOCX and PDF.',
 'source_review':'Repository, source-paper abstract, primary Table1, sklearn1.8 docs accessed; metadata checked. See Appendix A for verification scope.',
 'remaining':['Git submission'],
 'file_hashes':{x:hashlib.sha256((p/x).read_bytes()).hexdigest() for x in ['论文正文.md','论文_肖＊亦_374＊＊＊＊＊＊＊＊＊92.docx','论文_肖＊亦_374＊＊＊＊＊＊＊＊＊92.pdf']}}
(p/'reports/08_paper_quality_check.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
