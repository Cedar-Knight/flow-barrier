"""Compact English briefing. Use the same colour roles as the city map."""
from pathlib import Path
import csv
import json
import os
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as fonts
from reportlab.pdfbase.ttfonts import TTFont

CITY=Path(__file__).resolve().parents[1]
ROOT=CITY.parents[1]
E=CITY/'evidence'
RUN=ROOT/'build/regional/city/runs'
OUT=ROOT/'output/pdf'
W,H=842,595
INK='#162D39'
TEAL='#087468'
SKY='#047EA3'
COOL='#E6F4F3'
MUTED='#496575'
LINE='#CBDBE1'
GRAY='#EFF4F6'
WARM='#AE421F'
PAPER='#FFFFFF'
REG,BOLD,NUM='UI','Strong','Mono'
PAGE_COUNT=10

def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def table(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def require(ok,why):
    if not ok:raise ValueError(why)

class Page:
    def __init__(self,file):
        where=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
        for name,source in [(REG,'segoeui.ttf'),(BOLD,'seguisb.ttf'),(NUM,'consola.ttf')]:
            fonts.registerFont(TTFont(name,str(where/source)))
        self.pdf=Canvas(str(file),pagesize=(W,H),invariant=1,pageCompression=1)
        self.pdf.setTitle('Tidal | Native city trials')
        self.pdf.setAuthor('Tidal')
        self.pdf.setSubject('Scripted lane reversal, matched traffic and camera timing in Fix the Traffic')
    def box(self,x,y,w,h,colour):
        self.pdf.setFillColor(HexColor(colour))
        self.pdf.rect(x,H-y-h,w,h,fill=1,stroke=0)
    def rule(self,x,y,w,colour=LINE):
        self.box(x,y,w,.65,colour)
    def text(self,x,y,s,size=11,font=REG,colour=INK,align='left',limit=None):
        s=str(s)
        width=fonts.stringWidth(s,font,size)
        if align=='right':x-=width
        elif align=='center':x-=width/2
        require(x>=0 and x+width<W+.1 and y<=H-3 and y>=size and (limit is None or width<=limit+.05),
                f'Overflow at {x:.1f} {y:.1f} width {width:.1f} {s}')
        self.pdf.setFillColor(HexColor(colour))
        self.pdf.setFont(font,size)
        self.pdf.drawString(x,H-y,s)
    def para(self,x,y,message,width,size=11.1,lead=16,colour=INK,lines=4):
        line='';seq=[]
        for token in message.split():
            if fonts.stringWidth((line+' '+token).strip(),REG,size)>width:
                seq.append(line);line=''
            line=(line+' '+token).strip()
        if line:seq.append(line)
        require(len(seq)<=lines,f'Body exceeds {lines} lines: {message}')
        for i,part in enumerate(seq):self.text(x,y+i*lead,part,size,REG,colour,limit=width)
        return y+len(seq)*lead
    def metric(self,x,y,value,label,colour=INK):
        self.text(x,y,value,22,BOLD,colour)
        self.text(x,y+17,label,10,REG,MUTED)
    def title(self,number,kicker,headline,lead):
        self.number=number
        self.pdf.bookmarkPage('p'+str(number))
        self.pdf.addOutlineEntry(headline,'p'+str(number))
        self.box(0,0,W,4,SKY)
        self.text(37,34,'TIDAL',14,BOLD,TEAL)
        self.text(97,34,'/   CITIES: SKYLINES    /    DAY 1',10,BOLD,MUTED)
        self.text(805,34,kicker.upper(),10,BOLD,MUTED,'right')
        self.rule(37,46,768)
        self.text(36,85,headline,29,BOLD,INK,limit=768)
        self.text(37,110,lead,12.4,REG,MUTED,limit=768)
    def section(self,x,y,text):
        self.text(x,y,text.upper(),10.3,BOLD,TEAL)
    def image(self,x,y,w,source,size=(1600,900)):
        from reportlab.lib.utils import ImageReader
        im=ImageReader(str(source))
        require(im.getSize()==size,'Native still dimensions')
        self.pdf.drawImage(im,x,H-y-w*9/16,width=w,height=w*9/16)
    def end(self,reference):
        self.rule(37,550,768)
        self.text(37,570,reference,9.3,REG,MUTED,limit=685)
        self.text(805,570,f'{self.number:02d} / {PAGE_COUNT:02d}',10,NUM,MUTED,'right')
        self.pdf.showPage()
    def save(self):self.pdf.save()
