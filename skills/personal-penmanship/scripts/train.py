#!/usr/bin/env python3
"""Rebuild a deterministic vector exemplar model from the user's original note PDF.
No neural weights, remote services, fonts, or raster glyphs are used.
"""
from pathlib import Path
import argparse, copy, hashlib, json, math, statistics
from pypdf import PdfReader

# Labels are audited selections of original vector subpaths. Page numbers are 1-based.
# A subpath starts at PDF 'm', and retains every m/l/c/h operator up to the next 'm'.
LABELS = {
 'A':[(1,[389,390]),(2,[0,1,2])], 'B':[(1,[160,161,162]),(1,[325,326,327])],
 'C':[(2,[66])], 'R':[(1,[150,151,152,153])], 'U':[(1,[6])],
 'a':[(1,[139,140,141]),(1,[163]),(1,[198,199]),(1,[224,225]),(1,[243,244]),(1,[281,282]),(1,[300,301,302]),(1,[412,413])],
 'c':[(1,[35]),(1,[41]),(1,[66]),(1,[245]),(1,[355]),(1,[393]),(2,[3])],
 'd':[(1,[30]),(1,[76]),(1,[133,134]),(1,[174]),(1,[207]),(1,[237]),(1,[253]),(2,[10])],
 'e':[(1,[24,25]),(1,[29]),(1,[32]),(1,[36]),(1,[49]),(1,[52]),(1,[72]),(1,[75]),(1,[173]),(2,[90])],
 'f':[(2,[83,84,85])], 'g':[(1,[293,294]),(1,[468])],
 'i':[(1,[11,12,16]),(1,[61,62]),(1,[144,148,149]),(1,[214,215]),(1,[260,261]),(1,[288,289]),(1,[305,306]),(2,[86,87])],
 'l':[(1,[22]),(1,[48]),(1,[71]),(1,[86]),(1,[197]),(1,[223]),(1,[251]),(1,[331]),(2,[9]),(2,[34])],
 'm':[(1,[19,20]),(1,[43,44]),(1,[68,69]),(1,[278,279,280]),(1,[357,358]),(2,[31,32])],
 'n':[(1,[7,8,9,10]),(1,[37,38]),(1,[58,59,60]),(1,[146,147]),(1,[170,171,172]),(1,[201,202]),(1,[263,264]),(1,[290,291,292]),(2,[22,23])],
 'o':[(1,[18]),(1,[42]),(1,[67]),(1,[145]),(1,[159]),(1,[183]),(1,[216]),(1,[262]),(2,[67]),(2,[81])],
 'p':[(1,[21]),(1,[45,46,47]),(1,[70]),(1,[196]),(1,[226]),(1,[359]),(2,[33])],
 'r':[(1,[33,34]),(1,[137,138]),(1,[176,177,178]),(1,[209,210]),(1,[255,256]),(1,[274,275,276]),(1,[297,298,299]),(2,[73,74])],
 's':[(1,[15]),(1,[65]),(1,[164]),(1,[195]),(1,[242]),(1,[273]),(1,[323]),(2,[68])],
 't':[(1,[13,14]),(1,[39,40]),(1,[50,51]),(1,[63,64]),(1,[73,74]),(1,[142,143]),(1,[180,181]),(1,[212,213]),(1,[246,247]),(2,[4,5])],
 'u':[(1,[135,136]),(1,[175]),(1,[208]),(1,[248]),(1,[254]),(1,[296]),(1,[339]),(2,[93])],
 'x':[(1,[97,98]),(1,[118,119]),(1,[375,376]),(2,[47,48]),(2,[88,89])],
 'y':[(1,[193,194]),(1,[240,241]),(1,[271,272]),(1,[321,322])],
 '0':[(1,[101,102]),(1,[103]),(1,[110,111]),(1,[115]),(1,[116]),(1,[117]),(1,[121]),(1,[122]),(1,[190]),(1,[374]),(2,[45])],
 '1':[(1,[0,1,2]),(1,[99,100]),(1,[104,105]),(1,[120]),(1,[236]),(1,[267]),(1,[314,315]),(1,[377,378]),(2,[39,40])],
 '2':[(1,[131])], '3':[(1,[125]),(1,[189]),(1,[371,372]),(1,[494]),(2,[44]),(2,[60])],
 '4':[(1,[316,317]),(1,[490,491])], '5':[(1,[107,108,109]),(1,[113]),(1,[126,127]),(2,[59])],
 '6':[(1,[268]),(1,[383,384]),(1,[486]),(2,[41]),(2,[50])],
 '7':[(1,[106])], '8':[(1,[234,235]),(1,[367])],
 '=':[(1,[231,232]),(1,[381,382]),(1,[492,493]),(2,[57,58])],
 '+':[(1,[449,450,451,452]),(1,[487,488])],
 '/':[(1,[112]),(1,[370]),(2,[92])],
 '(':[(1,[55]),(1,[124]),(2,[55,56])], ')':[(1,[3,4]),(1,[123]),(1,[132]),(2,[52,53,54])],
 '%':[(1,[128,129,130]),(1,[352,353,354]),(2,[61,62,63,64])],
 '-':[(1,[187]),(2,[82])], ',':[(1,[114])],
 '.':[(1,[305])], "'": [(1,[214])]
}
RATIOS = {'a':.58,'b':.94,'c':.58,'d':.98,'e':.58,'f':1.03,'g':.83,'h':.94,'i':1.02,'j':1.20,'k':.95,'l':.99,'m':.57,'n':.57,'o':.62,'p':.91,'q':.91,'r':.68,'s':.83,'t':.91,'u':.68,'v':.64,'w':.66,'x':.73,'y':1.04,'z':.61,'0':.74,'1':1,'2':1,'3':1,'4':1,'5':1,'6':1,'7':1,'8':1,'9':1,'=':.43,'+':.79,'/':1.12,'(':1.58,')':1.58,'%':1.04,'-':.075,',':.36,'.':.13,"'":.17}
DESCENDERS={'g':.32,'p':.29,'y':.38,'q':.29,'j':.25}

def extract(source):
 result=[]
 for page in PdfReader(source).pages:
  paths=[];current=[]
  for args,op in page.get_contents().operations:
   op=op.decode()
   if op=='m':
    if current:paths.append(current)
    current=[]
   if op in ('m','l','c','h'):current.append([op,[float(a) for a in args]])
  if current:paths.append(current)
  result.append(paths)
 return result

def bbox(paths):
 points=[(a[i],a[i+1]) for p in paths for op,a in p for i in range(0,len(a),2)]
 xs,ys=zip(*points);return min(xs),min(ys),max(xs),max(ys)

def transform(paths,a=1,b=0,c=0,d=1,tx=0,ty=0):
 return [[[op,[v for i in range(0,len(ns),2) for v in (a*ns[i]+c*ns[i+1]+tx,b*ns[i]+d*ns[i+1]+ty)]] for op,ns in p] for p in paths]

def normalized(paths):
 x0,y0,x1,y1=bbox(paths)
 return transform(paths,tx=-x0,ty=-y0),x1-x0,y1-y0

def make_real(ch,page,ids,pages):
 raw=[pages[page-1][i] for i in ids];paths,w,h=normalized(raw)
 desc=DESCENDERS.get(ch,0)*h
 return {'paths':paths,'width':w,'height':h,'baseline':desc,'referenceHeight':h/RATIOS.get(ch,1),
         'source':{'page':page,'subpathIds':ids,'box':list(bbox(raw))},'synthetic':False}

def normalized_em(g):
 s=24/g['referenceHeight']
 return transform(g['paths'],a=s,d=s,ty=-g['baseline']*s)

def stroke(points,widths=None):
 """Filled pressure-tapered polyline, used only for explicitly synthetic fallbacks."""
 if widths is None:widths=[.8+1.3*math.sin(math.pi*i/(len(points)-1))**2 for i in range(len(points))]
 left=[];right=[]
 for i,(x,y) in enumerate(points):
  before=points[max(i-1,0)];after=points[min(i+1,len(points)-1)]
  dx=after[0]-before[0];dy=after[1]-before[1];n=math.hypot(dx,dy) or 1; w=widths[i]/2
  left.append((x-dy/n*w,y+dx/n*w));right.append((x+dy/n*w,y-dx/n*w))
 poly=left+right[::-1]
 return [['m',list(poly[0])]]+[['l',list(p)] for p in poly[1:]]+[['h',[]]]

def build_fallbacks(glyphs):
 def add(ch,paths,method,baseline=0):
  pp,w,h=normalized(paths)
  glyphs[ch]=[{'paths':pp,'width':w,'height':h,'baseline':baseline,'referenceHeight':24,
   'source':None,'synthetic':True,'derivation':method}]
 # Mirrored and composed glyphs retain the source stroke contours; they are not observations.
 for dest,src in [('b','d'),('q','p')]:
  g=glyphs[src][0];paths=normalized_em(g); x0,y0,x1,y1=bbox(paths)
  add(dest,transform(paths,a=-1,tx=x0+x1),'Horizontal reflection of observed '+src,baseline=-y0)
 g=glyphs['6'][0];paths=normalized_em(g);x0,y0,x1,y1=bbox(paths)
 add('9',transform(paths,a=-1,d=-1,tx=x0+x1,ty=y0+y1),'180-degree rotation of observed 6')
 stem=normalized_em(glyphs['l'][0]);n=normalized_em(glyphs['n'][2]);nw=bbox(n)[2]
 add('h',stem+transform(n,tx=2.5),'Observed l stem composed with observed n arch')
 add('w',normalized_em(glyphs['u'][4])+transform(normalized_em(glyphs['u'][4]),tx=9),'Two observed u forms composed')
 pth=normalized_em(glyphs['i'][4]);pth.append(stroke([(4,2),(4,-3),(2,-5),(-1,-4)],[1.6,1.5,.9,.4]))
 add('j',pth,'Observed i with synthetic descender',5)
 add('k',stem+[stroke([(3,9),(10,16)],[1.2,.4]),stroke([(5,10),(12,0)],[.6,1.8])],'Observed l stem with synthetic diagonal branches')
 add('v',[stroke([(0,15),(4,0),(12,15)],[.9,1.4,.4])],'Synthetic tapered strokes in specimen proportions')
 add('z',[stroke([(0,14),(11,15),(1,0),(13,1)],[.5,1.1,.7,.4])],'Synthetic tapered strokes in specimen proportions')
 # Copy derived capitals by uniform scaling only where their handwritten form is analogous.
 for cap,low in [('D','d'),('O','o'),('P','p'),('S','s'),('X','x'),('Y','y'),('Z','z')]:
  gg=glyphs[low][0];s=24/gg['height'];add(cap,transform(gg['paths'],a=s,d=s),'Uniformly enlarged '+low+' form; uppercase absent in specimen')
 # Preserve stem pressure from the writer for the frequent I/L/T/E, completing missing arms.
 s1=normalized_em(glyphs['1'][1]);
 add('I',s1,'Observed numeral 1 used as simple capital I stem')
 add('L',stem+[stroke([(2,1),(13,0)],[.8,.4])],'Observed l stem with synthetic foot')
 add('T',stem+[stroke([(-6,23),(14,24)],[.5,.6])],'Observed l stem with synthetic top crossbar')
 add('E',stem+[stroke([(1,23),(13,24)],[.8,.4]),stroke([(2,12),(10,12)],[.7,.4]),stroke([(3,0),(15,1)],[.9,.4])],'Observed l stem with synthetic horizontal arms')
 add('F',stem+[stroke([(1,23),(13,24)],[.8,.4]),stroke([(2,12),(10,12)],[.7,.4])],'Observed l stem with synthetic horizontal arms')
 shapes={
 'G':[[(17,21),(12,24),(5,22),(1,15),(2,5),(7,0),(15,2),(17,11),(10,10)]],
 'H':[[(0,24),(2,0)],[(15,24),(17,0)],[(1,12),(16,13)]],
 'J':[[(14,24),(15,6),(11,0),(5,0),(1,4)]],
 'K':[[(0,24),(2,0)],[(16,24),(2,10),(19,0)]],
 'M':[[(0,0),(0,24),(11,4),(20,23),(23,0)]],
 'N':[[(0,0),(0,24),(18,0),(17,24)]],
 'Q':[[(13,4),(21,-4)]],
 'V':[[(0,24),(8,0),(20,24)]],
 'W':[[(0,24),(4,0),(13,15),(19,0),(26,24)]],
 }
 for cap,lines in shapes.items():
  paths=[stroke(p) for p in lines]
  if cap=='Q':paths=normalized_em(glyphs['O'][0])+paths
  add(cap,paths,'Synthetic tapered-stroke capital; absent in specimen',4 if cap=='Q' else 0)
 add('ρ',normalized_em(glyphs['p'][0]),'Observed p contour reused as Greek rho',6.3)
 add(';',transform(normalized_em(glyphs['.'][0]),tx=3,ty=13)+transform(normalized_em(glyphs[','][0]),a=.55,d=.55),'Observed i dot and comma composed as semicolon')
 # Deterministic mathematical fallback shapes. These are deliberately documented as synthetic.
 shapes={'<':[[(14,15),(1,8),(14,1)]],'>':[[(1,15),(14,8),(1,1)]],
   '#':[[(5,22),(2,0)],[(14,22),(11,0)],[(0,14),(18,15)],[(0,6),(18,7)]],
   '[':[[(8,25),(0,25),(1,-3),(10,-3)]],']':[[(0,25),(8,25),(9,-3),(1,-3)]],
   ':':[[(2,14),(2.1,14.1)],[(2,2),(2.1,2.1)]],
   '√':[[(0,7),(4,9),(7,0),(13,25),(22,25)]],
   'φ':[[(9,25),(7,-5)]],
   'ε':[[(13,16),(8,18),(3,16),(2,12),(9,10),(3,9),(1,5),(4,1),(12,2)]],
   'β':[[(1,-5),(2,18),(5,24),(11,24),(14,20),(12,15),(5,12),(13,12),(16,8),(14,2),(8,0),(3,3)]],
   'λ':[[(3,24),(7,22),(16,0)],[(9,15),(0,0)]],
   'Δ':[[(0,0),(9,24),(20,0),(0,0)]]}
 for ch,lines in shapes.items():
  paths=[stroke(p) for p in lines]
  if ch=='φ':paths=transform(normalized_em(glyphs['o'][0]),tx=1,ty=3)+paths
  add(ch,paths,'Synthetic mathematical symbol from tapered strokes'+(' and observed o' if ch=='φ' else ''),5 if ch in 'φβ' else 0)
 for ch,src in [('≤','<'),('≥','>')]:
  add(ch,normalized_em(glyphs[src][0])+[stroke([(1,-4),(14,-3)],[.6,.4])],'Synthetic '+src+' with lower bar')
 add('²',transform(glyphs['2'][0]['paths'],a=.5,d=.5),'Uniformly reduced observed 2')
 add('³',transform(glyphs['3'][0]['paths'],a=.5,d=.5),'Uniformly reduced observed 3')


def contact_sheet(model,destination):
 from reportlab.pdfgen import canvas
 c=canvas.Canvas(str(destination),pagesize=(800,1000))
 c.setTitle('Handwriting exemplar audit: observed and derived glyphs')
 glyphs=model['glyphs'];keys=list(glyphs)
 rows=[]
 for ch in keys:
  for start in range(0,len(glyphs[ch]),5):rows.append((ch,start,glyphs[ch][start:start+5]))
 for ri,(ch,start,variants) in enumerate(rows):
  if ri%17==0:
   if ri:c.showPage()
   c.setFont('Helvetica',15);c.drawString(30,965,'Handwriting exemplar audit')
   c.setFont('Helvetica',8);c.drawString(30,949,'Black = original vector contours. Blue = derived/synthetic fallback. Labels show source page and subpath IDs.')
  y=900-(ri%17)*51
  c.setFillColorRGB(0,0,0);c.setFont('Helvetica',10);c.drawString(30,y+8,repr(ch).encode('ascii','backslashreplace').decode())
  for vi,g in enumerate(variants):
   x=100+vi*133;scale=23/g['referenceHeight'];c.saveState();c.translate(x,y-g['baseline']*scale);c.scale(scale,scale)
   c.setFillColorRGB(*((.1,.35,.75) if g['synthetic'] else (0,0,0)));p=c.beginPath()
   for path in g['paths']:
    for op,a in path:
     if op=='m':p.moveTo(*a)
     elif op=='l':p.lineTo(*a)
     elif op=='c':p.curveTo(*a)
     elif op=='h':p.close()
   c.drawPath(p,fill=1,stroke=0,fillMode=1);c.restoreState()
   c.setFillColorRGB(.4,.4,.4);c.setFont('Helvetica',6)
   label=('derived' if g['synthetic'] else 'p%d / %s'%(g['source']['page'],','.join(map(str,g['source']['subpathIds']))))
   c.drawString(x,y-17,label)
 c.save()


def main():
 ap=argparse.ArgumentParser();ap.add_argument('source',type=Path);ap.add_argument('--output',type=Path,default=Path(__file__).parent/'handwriting_model.json');ap.add_argument('--contact-sheet',type=Path);a=ap.parse_args()
 pages=extract(a.source)
 glyphs={ch:[make_real(ch,p,ids,pages) for p,ids in entries] for ch,entries in LABELS.items()}
 build_fallbacks(glyphs)
 for ch,reason in {'.':'Observed i dot reused as period',"'":'Observed i dot reused as prime/apostrophe','-':'Observed equation bar reused as minus'}.items():
  for g in glyphs[ch]:g['labelAdaptation']=reason
 model={'format':'penmanship-vector-exemplars-v1','training_method':'Manual labeling and normalization of original vector contours; deterministic exemplar fitting, not neural-network training.',
 'source':{'filename':a.source.name,'sha256':hashlib.sha256(a.source.read_bytes()).hexdigest(),'pages':len(pages)},
 'coordinates':'y-up; glyph lower-left bound at (0,0); dimensions in original PDF points; subtract baseline before scaling; target_em/referenceHeight is a uniform scale',
 'calibration':{'em':24,'typical_x_height':14,'cap_height':24,'digit_height':24,'zero_height':17.76,'aspect_ratio_preserved':True,'note':'referenceHeight fits observed glyph height to manually calibrated category ratios. Original glyph contours and aspect ratios are preserved; the handwritten note has variable glyph sizes.'},
 'glyphs':glyphs}
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(model,separators=(',',':')))
 if a.contact_sheet:contact_sheet(model,a.contact_sheet)
 print(json.dumps({'model':str(a.output),'glyphs':len(glyphs),'observed_variants':sum(not g['synthetic'] for gs in glyphs.values() for g in gs),'derived_glyphs':[ch for ch,gs in glyphs.items() if all(g['synthetic'] for g in gs)]},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
