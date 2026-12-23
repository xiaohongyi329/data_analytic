"""Build paper DOCX and workflow figure from saved Markdown and analysis outputs.
Requires python-docx, Pillow. No model fitting; use Codex bundled Python to author.
"""
from pathlib import Path
import re,json,hashlib
from PIL import Image,ImageDraw,ImageFont
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT

ROOT=Path(__file__).resolve().parents[1]
font_path='C:/Windows/Fonts/msyh.ttc'
im=Image.new('RGB',(1800,850),'white');dr=ImageDraw.Draw(im)
def font(n):return ImageFont.truetype(font_path,n)
def box(rect,lines):
    dr.rounded_rectangle(rect,radius=12,fill='#edf2f6',outline='#425d72',width=3)
    midx=(rect[0]+rect[2])/2;midy=(rect[1]+rect[3])/2
    for i,t in enumerate(lines):
        f=font(30 if i==0 else 25);b=dr.textbbox((0,0),t,font=f)
        dr.text((midx-(b[2]-b[0])/2,midy+(i-(len(lines)-1)/2)*42-18),t,font=f,fill='black')
def arrow(a,b):
    dr.line([a,b],fill='#425d72',width=5)
    import math
    ang=math.atan2(b[1]-a[1],b[0]-a[0])
    pts=[b,(b[0]-18*math.cos(ang-.5),b[1]-18*math.sin(ang-.5)),(b[0]-18*math.cos(ang+.5),b[1]-18*math.sin(ang+.5))]
    dr.polygon(pts,fill='#425d72')
box((35,45,545,185),['公开来源 1,496 条','400 条缺发射标签，不进入本任务'])
box((650,45,1160,185),['候选 1,096 条 / 540 个结构','535 个连接关系组 / 14 种主溶剂'])
box((1260,45,1765,185),['固定输入','12 描述符＋1,024 位指纹','有 / 无主溶剂标签对照'])
arrow((545,115),(650,115));arrow((1160,115),(1260,115))
box((70,315,820,485),['开发集 905 条 / 428 组','五折分组验证 → 选择模型参数','中位数基线、岭回归、随机森林'])
box((985,315,1735,485),['留出测试集 191 条 / 107 组','不参与训练或参数选择','与开发集的连接关系组不重叠'])
arrow((850,185),(450,315));arrow((970,185),(1360,315))
box((390,640,1410,805),['固定参数后最终评价','全部开发集重新训练 → 统一预测测试集','MAE / RMSE / R²；成对组抽样；敏感性与误差分析'])
arrow((450,485),(700,640));arrow((1360,485),(1100,640))
im.save(ROOT/'figures/08_analysis_workflow.png',dpi=(240,240))

doc=Document();sec=doc.sections[0]
sec.page_width=Inches(8.5);sec.page_height=Inches(11)
sec.top_margin=Inches(.8);sec.bottom_margin=Inches(.75)
sec.left_margin=sec.right_margin=Inches(.85)
sec.header_distance=sec.footer_distance=Inches(.35)
def setfont(style,name,size,bold=False):
    style.font.name='Times New Roman';style.font.size=Pt(size);style.font.bold=bold;style.font.color.rgb=RGBColor(0,0,0)
    style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),name)
for sty in ['Normal','Body Text']:setfont(doc.styles[sty],'宋体',11)
normal=doc.styles['Normal'].paragraph_format
normal.line_spacing=1.25;normal.space_after=Pt(5);normal.first_line_indent=Pt(22)
for name,size in [('Title',18),('Heading 1',14),('Heading 2',12)]:
    setfont(doc.styles[name],'黑体',size,True)
    f=doc.styles[name].paragraph_format;f.space_before=Pt(12);f.space_after=Pt(6);f.first_line_indent=Pt(0);f.keep_with_next=True
setfont(doc.styles['Caption'],'宋体',9)
doc.styles['Caption'].paragraph_format.first_line_indent=Pt(0)
doc.styles['Caption'].paragraph_format.line_spacing=1.15
doc.styles['Caption'].paragraph_format.space_after=Pt(9)
h=sec.header.paragraphs[0];h.alignment=WD_ALIGN_PARAGRAPH.RIGHT
h.paragraph_format.first_line_indent=Pt(0)
run=h.add_run('染料荧光发射波长预测与误差分析');run.font.size=Pt(8)
foot=sec.footer.paragraphs[0];foot.alignment=WD_ALIGN_PARAGRAPH.CENTER;foot.paragraph_format.first_line_indent=Pt(0)
run=foot.add_run();field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');run._r.addnext(field)

lines=(ROOT/'论文正文.md').read_text(encoding='utf-8').splitlines()
def inline(p,text):
    for i,part in enumerate(re.split(r'\*\*(.*?)\*\*',text)):
        run=p.add_run(part);run.bold=bool(i%2)
def para(text,style=None):
    p=doc.add_paragraph(style=style);inline(p,text)
    p.paragraph_format.widow_control=True
    return p
i=0
while i<len(lines):
    line=lines[i].strip()
    if not line:i+=1;continue
    if line.startswith('# '):
        p=para(line[2:],'Title');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    elif line.startswith('## '):
        text=line[3:]
        if text in ['参考文献','附录A AI使用与核验说明']:doc.add_page_break()
        heading = para(text,'Heading 1')
        if text.startswith('附录'):
            # Use a single CJK family for the appendix titles to preserve PDF search order.
            for run in heading.runs:
                run.font.name = 'Microsoft YaHei'
                run._r.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), 'Microsoft YaHei')
                run.bold = True
    elif line.startswith('### '):para(line[4:],'Heading 2')
    elif line.startswith('!['):
        match=re.match(r'!\[(.*?)\]\((.*?)\)',line)
        p=doc.add_paragraph();p.paragraph_format.first_line_indent=Pt(0);p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next=True
        p.add_run().add_picture(str(ROOT/match.group(2)),width=Inches(6.65))
    elif line.startswith('|'):
        rows=[]
        while i<len(lines) and lines[i].strip().startswith('|'):
            cells=[x.strip() for x in lines[i].strip().strip('|').split('|')]
            if not all(re.fullmatch(r'[:\- ]+',x) for x in cells):rows.append(cells)
            i+=1
        table=doc.add_table(rows=1, cols=len(rows[0]));table.alignment=WD_TABLE_ALIGNMENT.CENTER
        table.autofit=False
        widths=[2.3, .9,.9,.7,1.9] if len(rows[0])==5 else [6.7/len(rows[0])]*len(rows[0])
        for j,w in enumerate(widths):table.columns[j].width=Inches(w)
        for ri,cells in enumerate(rows):
            cells_out=table.rows[0].cells if ri==0 else table.add_row().cells
            for j,(cell,text) in enumerate(zip(cells_out,cells)):
                cell.width=Inches(widths[j]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p=cell.paragraphs[0];p.paragraph_format.first_line_indent=Pt(0);p.paragraph_format.space_after=Pt(5);p.paragraph_format.space_before=Pt(5);p.paragraph_format.line_spacing=1.1
                p.alignment=WD_ALIGN_PARAGRAPH.LEFT if j==0 else WD_ALIGN_PARAGRAPH.CENTER
                r=p.add_run(text);r.font.size=Pt(9);r.bold=ri==0
                tcPr=cell._tc.get_or_add_tcPr();borders=OxmlElement('w:tcBorders')
                for edge in ['top','bottom']:
                    e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single' if ri==0 or ri==len(rows)-1 else 'nil');e.set(qn('w:sz'),'6');e.set(qn('w:color'),'808080');borders.append(e)
                tcPr.append(borders)
            trPr=table.rows[ri]._tr.get_or_add_trPr();cant=OxmlElement('w:cantSplit');trPr.append(cant)
            if ri==0:repeat=OxmlElement('w:tblHeader');trPr.append(repeat)
        doc.add_paragraph().paragraph_format.space_after=Pt(0)
        continue
    elif re.match(r'^图\d+　',line):para(line,'Caption')
    elif line.startswith('表1　'):
        p=para(line,'Caption');p.paragraph_format.keep_with_next=True
    else:
        p=para(line)
        if line.startswith(('作者：','课程：','关键词：','[1]','[2]','[3]','[4]','[5]','[6]','[7]')):
            p.paragraph_format.first_line_indent=Pt(0)
        if line.startswith('['):
            p.paragraph_format.line_spacing=1.1
            for r in p.runs:r.font.size=Pt(9.5)
    i+=1
doc.core_properties.title='基于公开实验数据的染料荧光发射波长预测与误差分析'
doc.core_properties.subject='人工智能与数据科学课程论文'
doc.core_properties.author='肖＊亦'
for style in doc.styles:
    for border in list(style.element.iter(qn('w:pBdr'))):border.getparent().remove(border)
for paragraph in doc.paragraphs:
    for border in list(paragraph._p.iter(qn('w:pBdr'))):border.getparent().remove(border)
dest=ROOT/'论文_肖＊亦_374＊＊＊＊＊＊＊＊＊92.docx';doc.save(dest)
main=(ROOT/'论文正文.md').read_text(encoding='utf-8').split('## 1 引言')[1].split('## 参考文献')[0]
record={'main_chinese_character_count':len(re.findall(r'[\u4e00-\u9fff]',main)),
    'main_nonspace_characters':len(re.sub(r'\s','',main)),
    'figures':4,'tables':1,'references':7,
    'author_fields':'肖＊亦 / 374＊＊＊＊＊＊＊＊＊92; class omitted as requested',
    'status':'Submission version; Appendix A retained; author supplied',
    'markdown_sha256':hashlib.sha256((ROOT/'论文正文.md').read_bytes()).hexdigest()}
(ROOT/'reports/08_manuscript_build.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(record,ensure_ascii=False,indent=2))
print(dest)
