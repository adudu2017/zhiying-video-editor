"""Create editable Word content from the same source as the verified PDF."""
from pathlib import Path
from html.parser import HTMLParser
from html import unescape
import contextlib
import io
import json
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from reportlab.platypus import Paragraph, Table, PageBreak, Spacer

ROOT=Path(__file__).resolve().parent.parent
source=ROOT/'reports/build_proctor_report.py'
code=source.read_text(encoding='utf8').replace('doc.build(story,onFirstPage=footer,onLaterPages=footer)','pass')
ns={'__file__':str(source),'__name__':'report_content'}
with contextlib.redirect_stdout(io.StringIO()):exec(compile(code,str(source),'exec'),ns)
doc=Document()
sec=doc.sections[0]
sec.page_width=Pt(595.276);sec.page_height=Pt(841.89)
sec.left_margin=sec.right_margin=Pt(48)
sec.top_margin=Pt(44);sec.bottom_margin=Pt(46);sec.footer_distance=Pt(18)
for name,size,line,bold in [('Normal',10.3,17.5,False),('Title',23,34,True),('Heading 1',17,25,True),('Heading 2',12,19,True),('Caption',8.7,14,False)]:
    s=doc.styles[name];s.font.name='Microsoft YaHei';s.font.size=Pt(size);s.font.bold=bold;s.font.color.rgb=RGBColor(0,0,0)
    s.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Microsoft YaHei')
    s.paragraph_format.line_spacing=Pt(line);s.paragraph_format.space_after=Pt(9)
    s.paragraph_format.space_before=Pt(12 if name=='Heading 2' else 0)
    s.paragraph_format.keep_with_next=name in ('Title','Heading 1','Heading 2')
    s.paragraph_format.widow_control=True
    for el in s.element.xpath('./w:pPr/w:pBdr'):el.getparent().remove(el)

class Inline(HTMLParser):
    def __init__(self,p):super().__init__(convert_charrefs=True);self.p=p;self.bold=False;self.link=None
    def handle_starttag(self,tag,attrs):
        if tag=='b':self.bold=True
        if tag=='link':self.link=dict(attrs).get('href')
        if tag=='br':self.p.add_run().add_break()
    def handle_endtag(self,tag):
        if tag=='b':self.bold=False
        if tag=='link':self.link=None
    def handle_data(self,data):
        if self.link:
            link=OxmlElement('w:hyperlink');link.set(qn('r:id'),self.p.part.relate_to(self.link,RT.HYPERLINK,is_external=True))
            r=OxmlElement('w:r');pr=OxmlElement('w:rPr');color=OxmlElement('w:color');color.set(qn('w:val'),'284C72');pr.append(color);r.append(pr)
            t=OxmlElement('w:t');t.text=data;r.append(t);link.append(r);self.p._p.append(link)
        else:
            r=self.p.add_run(data)
            if self.bold:r.bold=True

def content(p,item):Inline(p).feed(item.text)

expected=[];tables=0
for item in ns['story']:
    if isinstance(item,PageBreak):doc.add_page_break()
    elif isinstance(item,Paragraph):
        style={'title':'Title','h1':'Heading 1','h2':'Heading 2','small':'Caption'}.get(item.style.name,'Normal')
        p=doc.add_paragraph(style=style);content(p,item);expected.append(item.getPlainText())
    elif isinstance(item,Table):
        tables+=1
        rows=item._cellvalues;tab=doc.add_table(rows=0,cols=len(rows[0]));tab.alignment=WD_TABLE_ALIGNMENT.CENTER;tab.autofit=False
        for col,width in zip(tab.columns,item._colWidths):col.width=Pt(width)
        borders=OxmlElement('w:tblBorders')
        for edge in ['top','left','bottom','right','insideH','insideV']:
            b=OxmlElement('w:'+edge);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'D9D9D9');borders.append(b)
        tab._tbl.tblPr.append(borders)
        for ri,row in enumerate(rows):
            cells=tab.add_row().cells
            trpr=cells[0]._tc.getparent().get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
            if ri==0:trpr.append(OxmlElement('w:tblHeader'))
            for ci,(cell,val,width) in enumerate(zip(cells,row,item._colWidths)):
                cell.width=Pt(width);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                pr=cell._tc.get_or_add_tcPr();sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'284C72' if ri==0 else ('FFFFFF' if ri%2 else 'F1F5F9'));pr.append(sh)
                margins=OxmlElement('w:tcMar')
                for edge in ['top','left','bottom','right']:
                    el=OxmlElement('w:'+edge);el.set(qn('w:w'),'120');el.set(qn('w:type'),'dxa');margins.append(el)
                pr.append(margins)
                p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(0);p.paragraph_format.space_before=Pt(0);p.paragraph_format.line_spacing=Pt(14)
                p.paragraph_format.keep_with_next=ri==0;p.paragraph_format.widow_control=False
                if val.style.name=='center':p.alignment=WD_ALIGN_PARAGRAPH.CENTER
                content(p,val);expected.append(val.getPlainText())
                for run in p.runs:run.font.size=Pt(9);run.font.bold=ri==0;run.font.color.rgb=RGBColor.from_string('FFFFFF' if ri==0 else '000000')
        p=doc.add_paragraph();p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(4);p.add_run().font.size=Pt(4)

p=sec.footer.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.RIGHT
r=p.add_run('企业考试智能监考场景评估报告  |  ');r.font.name='Microsoft YaHei';r.font.size=Pt(8)
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');p._p.append(field)
doc.core_properties.title='企业考试智能监考场景评估报告';doc.core_properties.author='';doc.core_properties.subject='21 项监考场景的技术评估与实施建议'
out=ROOT/'output/word';out.mkdir(parents=True,exist_ok=True)
path=out/'企业考试智能监考场景评估报告_v1.3.docx';doc.save(path)

# Check actual XML content in document order, including hyperlink text and cells.
from lxml import etree
import zipfile,re
with zipfile.ZipFile(path) as z:
    xml=etree.fromstring(z.read('word/document.xml'))
    nsxml={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    actual=[''.join(p.xpath('.//w:t/text()',namespaces=nsxml)) for p in xml.xpath('//w:body//w:p',namespaces=nsxml)]
    norm=lambda s:re.sub(r'\s+','',unescape(s))
    assert [norm(s) for s in actual if norm(s)]==[norm(s) for s in expected if norm(s)],'Content differs from PDF source'
    assert len(xml.xpath('//w:tbl',namespaces=nsxml))==tables
    assert len(xml.xpath('//w:br[@w:type="page"]',namespaces=nsxml))==sum(isinstance(x,PageBreak) for x in ns['story'])
    rels=etree.fromstring(z.read('word/_rels/document.xml.rels'))
    assert sum(r.get('Type','').endswith('/hyperlink') for r in rels)==8
print(json.dumps({'output':str(path),'content_match':True,'tables':tables,'links':8,'explicit_page_breaks':sum(isinstance(x,PageBreak) for x in ns['story'])},ensure_ascii=True))
