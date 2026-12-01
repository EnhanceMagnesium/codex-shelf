"""Separate vector drawing adapter, no installed renderer/model mutation.
Coordinates are PDF y-up; resource size is maximum contour extent in points.
"""
from pathlib import Path
import argparse,importlib.util,json,math,hashlib,re,subprocess,sys,tempfile
from reportlab.pdfgen import canvas
from pypdf import PdfReader,PdfWriter
SKILL=Path(__file__).resolve().parents[1]
if not (SKILL/'scripts/renderer.py').exists():SKILL=Path('/Users/kindiffident/.codex/skills/personal-penmanship')
spec=importlib.util.spec_from_file_location('personal_existing_renderer',SKILL/'scripts/renderer.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
SCHEMAS={
 'text':({'x','y','text','size'},{'width','color'}),
 'line':({'x1','y1','x2','y2'},{'width','color'}),
 'polyline':({'points'},{'width','color','closed'}),
 'rect':({'x','y','w','h'},{'width','color','dash'}),
 'resource':({'id','x','y','size'},{'anchor','angle','color','allow_excluded'}),
 'arrow':({'x1','y1','x2','y2'},{'head_size','width','color'}),
 'support':({'kind','x','y'},{'size','variant','color'}),
 'dimension':({'x1','y1','x2','y2'},{'tick_size','width','color','extension'}),
 'udl':({'x1','x2','y','height','count'},{'head_size','width','color'}),
 'parabola':({'x1','x2','y','span','load','scale'},{'width','color'}),
 'shear':({'x1','x2','y','span','load','scale'},{'width','color'}),
 'strain':({'x','y_top','scale_y','h','d','c','eps_c','scale_eps'},{'width','color'}),
 'bar_dot':({'x','y','diameter'},{'variant','color'}),
 'hoop_section':({'x','y','b','h','cover','d_st','scale'},{'color'}),
 'stress_triangle':({'x','y_top','c','scale_y','extent'},{'width','color'}),
 'stress_block':({'x','y_top','a','scale_y','extent'},{'width','color'})}
COLORS={'black':(.08,.065,.065),'blue':(.10,.18,.48),'green':(.10,.39,.24),'gray':(.48,.48,.48),'orange':(.71,.27,.06)}
def finite(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def fail(s):raise ValueError(s)
def library_check(lib):
 if lib.get('format')!='personal-diagram-vector-library-v1':fail('unknown registry format')
 for key,r in lib['resources'].items():
  if r['width']<=0 or r['height']<=0 or r['fill_rule']!='nonzero' or not r['compound']:fail('bad resource '+key)
  if not re.fullmatch('[a-f0-9]{64}',r['provenance']['source_sha256']):fail('bad provenance')
  if len(r['paths'])>400 or sum(len(p) for p in r['paths'])>30000:fail('resource limits')
  for p in r['paths']:
   if not p or p[0][0]!='m':fail('incomplete resource')
   for op,a in p:
    if op not in {'m','l','c','h'} or len(a)!={'m':2,'l':2,'c':6,'h':0}[op] or any(not finite(v) for v in a):fail('bad contour')
  raw=r['provenance']['original_paths']
  if len(raw)!=len(r['paths']):fail('contour count mismatch')
  b=r['provenance']['bounding_box'];scale=r['normalization']['uniform_scale']
  for original,norm in zip(raw,r['paths']):
   page_ops=original['page_operators']
   if len(page_ops)!=len(norm):fail('operator count mismatch')
   for (op,a),(nop,na) in zip(page_ops,norm):
    if op!=nop or len(a)!=len(na):fail('operator identity changed')
    if any(abs((v-b[i%2])*scale-na[i])>1e-9 for i,v in enumerate(a)):fail('contour normalization changed')
  box=r['provenance']['bounding_box'];s=r['normalization']['uniform_scale']
  if abs((box[2]-box[0])*s-r['width'])>1e-9 or abs((box[3]-box[1])*s-r['height'])>1e-9:fail('nonuniform normalization')
 return True

def validate(doc,lib):
 if set(doc)-{'format','seed','pages'} or doc.get('format')!='personal-diagram-layout-v1':fail('unknown document fields/format')
 if not isinstance(doc.get('seed'),int) or isinstance(doc['seed'],bool):fail('invalid seed')
 if not 1<=len(doc.get('pages',[]))<=100:fail('page count')
 total=0
 for page in doc['pages']:
  if set(page)!={'size','operations'} or len(page['size'])!=2 or any(not finite(v) or not 100<=v<=1200 for v in page['size']):fail('page schema')
  if len(page['operations'])>1000:fail('page op count')
  for op in page['operations']:
   total+=1;kind=op.get('type')
   if kind not in SCHEMAS:fail('unknown operation '+str(kind))
   req,opt=SCHEMAS[kind];keys=set(op)-{'type'}
   if not req<=keys or keys-req-opt:fail('operation fields '+kind)
   for k,v in op.items():
    if k in {'type','text','id','anchor','kind','color'}:continue
    if k in {'closed','allow_excluded'}:
     if not isinstance(v,bool):fail('boolean field '+k)
    elif k=='points':
     if not isinstance(v,list) or not 2<=len(v)<=10000 or any(not isinstance(pair,list) or len(pair)!=2 or any(not finite(z) for z in pair) for pair in v):fail('point values/count')
    elif k=='dash':
     if not isinstance(v,list) or not 1<=len(v)<=8 or any(not finite(z) or z<=0 for z in v):fail('dash values/count')
    elif not finite(v):fail('numeric field '+k)
   if op.get('color','black') not in COLORS:fail('unknown color')
   for k in {'size','width','w','h','height','b','a','c','scale','head_size','tick_size','diameter','d_st','extent','scale_y','scale_eps','span','load','eps_c'} & keys:
    if op[k]<=0:fail('positive '+k)
   if kind=='text' and (not isinstance(op['text'],str) or len(op['text'])>10000):fail('text schema')
   if kind=='resource':
    if op['id'] not in lib['resources']:fail('unknown resource')
    r=lib['resources'][op['id']]
    if not r['renderRecommended'] and not op.get('allow_excluded',False):fail('excluded resource')
    if op.get('anchor','origin') not in {'origin','center'}|set(r['anchors']):fail('unknown anchor')
   if kind in {'support','bar_dot'} and (not isinstance(op.get('variant',1),int) or isinstance(op.get('variant',1),bool) or op.get('variant',1) not in [1,2,3]):fail('variant integer/range')
   if kind=='support' and op['kind'] not in {'pin','roller'}:fail('support semantics')
   if kind in {'udl','parabola','shear'} and op['x2']<=op['x1']:fail('invalid interval')
   if kind=='udl' and (not isinstance(op['count'],int) or not 2<=op['count']<=100):fail('load count')
   if kind=='strain' and not 0<op['c']<op['d']<=op['h']:fail('strain depths')
   if kind=='hoop_section' and (op['cover']<0 or min(op['b'],op['h'])<=2*op['cover']+2*op['d_st']):fail('hoop geometry')
 if total>5000:fail('total op count')
 return True

def strings(doc):return [o['text'] for p in doc['pages'] for o in p['operations'] if o['type']=='text']
def allowed_periods(text):
 # Decimal points and explicitly supported abbreviations, never sentence punctuation
 for m in re.finditer(r'\.',text):
  i=m.start();before=text[:i];after=text[i+1:]
  decimal=bool(after and after[0].isdigit() and (i==0 or text[i-1].isdigit() or not text[i-1].isalnum()))
  abbreviation=bool(re.search(r'\b(?:No|Nos|Fig|Eq|Sec)$',before)) and bool(after.strip())
  if not (decimal or abbreviation):return False
 return True

def editorial(texts):
 banned=['flexural adequacy not','transverse strength checked','shear design requested','detailing unresolved','concrete below na omitted','cracking onset','end-span positive /11, interior positive /16','given main-bar row needs','by table a.5']
 for t in texts:
  if any(x in t.lower() for x in banned) or ';' in t or '?' in t or not allowed_periods(t):fail('submission wording '+t)
 return True

class Diagram:
 def __init__(self,c,lib,model=None,seed=414):
  self.c=c;self.lib=lib;self.hand=base.Hand(model or SKILL/'assets/model.json',seed);self.hand.c=c;self.bounds=[];self.geometry=[];self.text_bounds=[];self.current_page=0
 def color(self,key):self.c.setStrokeColorRGB(*COLORS[key]);self.c.setFillColorRGB(*COLORS[key])
 def line(self,x1,y1,x2,y2,width=1):
  self.c.setLineWidth(width);self.c.line(x1,y1,x2,y2);self.bounds.append([min(x1,x2)-width/2,min(y1,y2)-width/2,max(x1,x2)+width/2,max(y1,y2)+width/2])
 def resource(self,id,x,y,size,anchor='origin',angle=0,allow_excluded=False):
  r=self.lib['resources'][id];a=r['anchors'].get(anchor,[r['width']/2,r['height']/2] if anchor=='center' else [0,0]);rad=math.radians(angle);co,si=math.cos(rad),math.sin(rad)
  self.c.saveState();self.c.translate(x,y);self.c.rotate(angle);self.c.scale(size,size);self.c.translate(-a[0],-a[1]);path=self.c.beginPath()
  points=[]
  for sub in r['paths']:
   for op,v in sub:
    if op=='m':path.moveTo(*v)
    elif op=='l':path.lineTo(*v)
    elif op=='c':path.curveTo(*v)
    elif op=='h':path.close()
    for j in range(0,len(v),2):
     xx,yy=(v[j]-a[0])*size,(v[j+1]-a[1])*size;points.append([x+co*xx-si*yy,y+si*xx+co*yy])
  self.c.drawPath(path,fill=1,stroke=0,fillMode=1);self.c.restoreState()
  self.bounds.append([min(p[0] for p in points),min(p[1] for p in points),max(p[0] for p in points),max(p[1] for p in points)])
  self.geometry.append({'kind':'resource','page':self.current_page,'id':id,'anchor':anchor,'placed_at':[x,y],'uniform_scale':size,'angle':angle,'classification':'observed-vector-drawing'})
 def arrow(self,x1,y1,x2,y2,head_size=8,width=1):
  dx,dy=x2-x1,y2-y1;length=math.hypot(dx,dy)
  if length<head_size:fail('arrow shorter than head')
  r=self.lib['resources']['head-right'];headlength=(r['anchors']['tip'][0]-r['anchors']['base'][0])*head_size
  self.line(x1,y1,x2-dx/length*headlength,y2-dy/length*headlength,width)
  self.resource('head-right',x2,y2,head_size,'tip',math.degrees(math.atan2(dy,dx)))
  self.geometry.append({'kind':'arrow','page':self.current_page,'tail':[x1,y1],'tip':[x2,y2],'classification':'derived-assembly','head':'observed head-right','shaft':'procedural'})
 def dimension(self,x1,y1,x2,y2,tick_size=10,width=.6,extension=0):
  self.line(x1,y1,x2,y2,width)
  angle=math.degrees(math.atan2(y2-y1,x2-x1))
  for x,y in [(x1,y1),(x2,y2)]:
   self.resource('dimension-tick-1',x,y,tick_size,'intersection',angle)
   if extension:
    a=math.radians(angle);nx,ny=-math.sin(a),math.cos(a);self.line(x-nx*extension,y-ny*extension,x+nx*extension,y+ny*extension,width)
  self.geometry.append({'kind':'dimension','page':self.current_page,'endpoints':[[x1,y1],[x2,y2]],'classification':'derived-assembly'})
 def dispatch(self,o):
  a=dict(o);kind=a.pop('type');self.color(a.pop('color','black'));start=len(self.geometry)
  if kind=='text':
   text=a['text'];size=a['size'];nodes=self.hand.parse(text);width=self.hand.width(nodes,size)
   if width>a.pop('width',10000):fail('text width exceeded '+text)
   # Hand.bounds returns conservative node vertical extents relative to baseline
   lo,hi=self.hand.bounds(nodes,size)
   box=[a['x']-size*.025,a['y']+lo-size*.04,a['x']+width+size*.025,a['y']+hi+size*.04]
   self.text_bounds.append({'page':self.current_page,'text':text,'box':box});self.bounds.append(box);self.hand.text(**a)
  elif kind=='line':self.line(**a)
  elif kind=='polyline':
   points=a['points'];pairs=list(zip(points,points[1:]))
   if a.get('closed'):pairs.append((points[-1],points[0]))
   for p,q in pairs:self.line(*p,*q,a.get('width',1))
  elif kind=='rect':
   self.c.saveState()
   if a.get('dash'):self.c.setDash(a['dash'])
   self.c.setLineWidth(a.get('width',.8));self.c.rect(a['x'],a['y'],a['w'],a['h']);self.c.restoreState();self.bounds.append([a['x']-.5,a['y']-.5,a['x']+a['w']+.5,a['y']+a['h']+.5])
  elif kind=='resource':self.resource(**a)
  elif kind=='arrow':self.arrow(**a)
  elif kind=='support':
   self.resource(f"{a['kind']}-{a.get('variant',1)}",a['x'],a['y'],a.get('size',44),'contact')
   self.geometry.append({'kind':'support','page':self.current_page,'support_type':a['kind'],'contact':[a['x'],a['y']],'rollers':2 if a['kind']=='roller' else 0})
  elif kind=='dimension':self.dimension(**a)
  elif kind=='udl':
   positions=[a['x1']+i*(a['x2']-a['x1'])/(a['count']-1) for i in range(a['count'])]
   self.line(a['x1'],a['y']+a['height'],a['x2'],a['y']+a['height'],a.get('width',1))
   for x in positions:self.arrow(x,a['y']+a['height'],x,a['y'],a.get('head_size',8),a.get('width',1))
   self.geometry.append({'kind':'udl','page':self.current_page,'positions':positions,'interval':[a['x1'],a['x2']],'height':a['height']})
  elif kind in {'parabola','shear'}:
   x1,x2,y,L,w,s=[a[k] for k in ['x1','x2','y','span','load','scale']];R=w*L/2;M=w*L*L/8;self.c.setLineWidth(a.get('width',1.2))
   if kind=='parabola':
    amp=M*s;path=self.c.beginPath();path.moveTo(x1,y);path.curveTo(x1+(x2-x1)/3,y+4*amp/3,x1+2*(x2-x1)/3,y+4*amp/3,x2,y);self.c.drawPath(path,fill=0,stroke=1);self.bounds.append([x1,y,x2,y+amp+1]);self.geometry.append({'kind':kind,'page':self.current_page,'span':L,'load':w,'scale':s,'baseline':y,'endpoints':[[x1,y],[x2,y]],'peak':[(x1+x2)/2,y+amp],'controls':[[x1+(x2-x1)/3,y+4*amp/3],[x1+2*(x2-x1)/3,y+4*amp/3]],'M_max':M})
   else:
    self.line(x1,y+R*s,x2,y-R*s,a.get('width',1.2));self.geometry.append({'kind':kind,'page':self.current_page,'span':L,'load':w,'scale':s,'baseline':y,'endpoints':[[x1,y+R*s],[x2,y-R*s]],'zero':[(x1+x2)/2,y],'R':R})
  elif kind=='strain':
   x,y,sy,h,d,c,ec,se=[a[k] for k in ['x','y_top','scale_y','h','d','c','eps_c','scale_eps']];et=ec*(d-c)/c;na=[x,y-c*sy];top=[x-ec*se,y];bottom=[x+et*se,y-d*sy]
   self.line(x,y,x,y-h*sy,.5);self.line(*top,*bottom,a.get('width',1));self.geometry.append({'kind':'strain','page':self.current_page,'top':top,'na':na,'bottom':bottom,'c':c,'d':d,'eps_c':ec,'eps_t':et})
  elif kind=='bar_dot':
   rid=f"bar-dot-small-{a.get('variant',1)}";r=self.lib['resources'][rid];extent=a['diameter']/r['width'];self.resource(rid,a['x'],a['y'],extent,'center');self.geometry.append({'kind':'bar_dot','page':self.current_page,'center':[a['x'],a['y']],'diameter':a['diameter']})
  elif kind=='hoop_section':
   x,y,b,h,cov,ds,s=[a[k] for k in ['x','y','b','h','cover','d_st','scale']];outside=[x+cov*s,y+cov*s,(b-2*cov)*s,(h-2*cov)*s];center=[x+(cov+ds/2)*s,y+(cov+ds/2)*s,(b-2*cov-ds)*s,(h-2*cov-ds)*s]
   self.c.saveState();self.c.setLineWidth(ds*s);self.c.rect(*center);self.c.restoreState();self.bounds.append([outside[0]-.1,outside[1]-.1,outside[0]+outside[2]+.1,outside[1]+outside[3]+.1]);self.geometry.append({'kind':'hoop_section','page':self.current_page,'outside':outside,'centerline':center,'x1':b-2*cov-ds,'y1':h-2*cov-ds,'cover':cov,'d_st':ds,'scale':s,'classification':'procedural-geometry, sample style reference only'})
  elif kind=='stress_triangle':
   x,y,c,sy,e=[a[k] for k in ['x','y_top','c','scale_y','extent']];pts=[[x,y],[x-e,y],[x,y-c*sy]]
   for p,q in zip(pts,pts[1:]+pts[:1]):self.line(*p,*q,a.get('width',1))
   self.geometry.append({'kind':kind,'page':self.current_page,'centroid':[x-e/3,y-c*sy/3],'depth':c,'scale_y':sy})
  elif kind=='stress_block':
   x,y,d,sy,e=[a[k] for k in ['x','y_top','a','scale_y','extent']];self.c.setLineWidth(a.get('width',1));self.c.rect(x-e,y-d*sy,e,d*sy);self.bounds.append([x-e-.5,y-d*sy-.5,x+.5,y+.5]);self.geometry.append({'kind':kind,'page':self.current_page,'centroid':[x-e/2,y-d*sy/2],'depth':d,'scale_y':sy})

def metadata_ok(path):
 r=PdfReader(path);root=r.trailer['/Root'];bad=[key for key in ['/Metadata','/AcroForm','/Names','/PieceInfo'] if key in root]
 if r.metadata or bad or any('/Annots' in p or '/Metadata' in p or '/PieceInfo' in p for p in r.pages):fail('metadata/hidden properties')
 return True

def render(doc,lib,output,model=None):
 validate(doc,lib);editorial(strings(doc));library_check(lib);output=Path(output)
 if output.exists():fail('destination exists')
 output.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
  raw=Path(tmp)/'raw.pdf';clean=Path(tmp)/'clean.pdf';c=canvas.Canvas(str(raw),pagesize=tuple(doc['pages'][0]['size']),invariant=1,pageCompression=1);d=Diagram(c,lib,model,doc['seed'])
  for pi,page in enumerate(doc['pages'],1):
   d.current_page=pi;c.setPageSize(tuple(page['size']));start=len(d.bounds)
   for o in page['operations']:d.dispatch(o)
   W,H=page['size']
   if any(b[0]<12 or b[1]<12 or b[2]>W-12 or b[3]>H-12 for b in d.bounds[start:]):fail('page bounds '+str(pi))
   c.showPage()
  c.save();writer=PdfWriter()
  for p in PdfReader(raw).pages:writer.add_page(p)
  writer._info=None
  with clean.open('wb') as f:writer.write(f)
  metadata_ok(clean)
  # atomic publication, refuses overwrite through installed helper
  base.atomic_render(output,lambda dest:Path(dest).write_bytes(clean.read_bytes()))
 return {'geometry':d.geometry,'text_bounds':d.text_bounds,'seed':doc['seed'],'pages':len(doc['pages']),'metadata':True,'bounds':True,'hash':hashlib.sha256(output.read_bytes()).hexdigest()}

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--document',required=True,type=Path);ap.add_argument('--library',type=Path,default=SKILL/'assets/diagrams/v1/library.json');ap.add_argument('--output',type=Path);ap.add_argument('--text-output',type=Path);ap.add_argument('--report',type=Path);a=ap.parse_args();doc=json.loads(a.document.read_text());lib=json.loads(a.library.read_text());validate(doc,lib);editorial(strings(doc));library_check(lib)
 if a.text_output:a.text_output.write_text('\n'.join(strings(doc))+'\n')
 if a.output:
  result=render(doc,lib,a.output)
  if a.report:a.report.write_text(json.dumps(result,indent=2))
  print(json.dumps({k:v for k,v in result.items() if k not in {'geometry','text_bounds'}}))
