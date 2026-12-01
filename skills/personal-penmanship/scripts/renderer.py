"""Deterministic, exemplar-based vector handwriting renderer. No remote service."""
import argparse, hashlib, json, math, os, random, tempfile
from pathlib import Path
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
SKILL_ROOT = HERE.parent
DEFAULT_MODEL = SKILL_ROOT / 'assets' / 'model.json'

OP_SCHEMAS = {
    'text': {
        'required': {'x': 'number', 'y': 'number', 'text': 'string'},
        'optional': {'size': 'positive', 'max_width': 'positive'},
    },
    'answer': {
        'required': {'x': 'number', 'y': 'number', 'text': 'string'},
        'optional': {'size': 'positive', 'max_width': 'positive'},
    },
    'section': {
        'required': {'x': 'number', 'y': 'number', 'b': 'positive', 'h': 'positive'},
        'optional': {
            'd': 'positive_or_none', 'bars': 'nonnegative_integer',
            'barlabel': 'string_or_none', 'scale': 'positive',
            'topbars': 'nonnegative_integer',
        },
    },
    'tee': {
        'required': {'x': 'number', 'y': 'number'},
        'optional': {'scale': 'positive'},
    },
    'beam': {
        'required': {
            'x': 'number', 'y': 'number', 'w': 'positive',
            'span': 'string', 'load': 'string',
        },
        'optional': {},
    },
}

MAX_LAYOUT_PAGES = 100
MAX_OPS_PER_PAGE = 1000
MAX_TOTAL_OPS = 5000
MAX_LAYOUT_STRING = 10000
MAX_TOTAL_LAYOUT_CHARACTERS = 250000
MAX_BARS = 200


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _valid_field(value, rule):
    if rule == 'string':
        return isinstance(value, str)
    if rule == 'string_or_none':
        return value is None or isinstance(value, str)
    if rule == 'number':
        return _is_number(value)
    if rule == 'positive':
        return _is_number(value) and value > 0
    if rule == 'positive_or_none':
        return value is None or (_is_number(value) and value > 0)
    if rule == 'nonnegative_integer':
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0
    raise RuntimeError('Unknown schema rule: '+rule)


def validate_document(doc):
    if not isinstance(doc, dict):
        raise ValueError('Layout document must be a JSON object')
    allowed_top = {'title', 'pages', 'hw', 'header_left', 'header_right', 'footer'}
    unknown_top = set(doc) - allowed_top
    if unknown_top:
        raise ValueError('Unsupported document fields: '+', '.join(sorted(unknown_top)))
    if not isinstance(doc.get('title'), str) or not doc['title'].strip():
        raise ValueError('Document title must be a nonempty string')
    if 'hw' in doc and (
        not isinstance(doc['hw'], (str, int)) or isinstance(doc['hw'], bool)
    ):
        raise ValueError('Document hw must be a string or integer')
    for field in ('header_left', 'header_right', 'footer'):
        if field in doc and not isinstance(doc[field], str):
            raise ValueError(f'Document {field} must be a string')
    for field in ('title', 'header_left', 'header_right', 'footer', 'hw'):
        if field in doc and isinstance(doc[field], str) and len(doc[field]) > MAX_LAYOUT_STRING:
            raise ValueError(
                f'Document {field} exceeds the {MAX_LAYOUT_STRING}-character limit'
            )
    pages = doc.get('pages')
    if not isinstance(pages, list) or not pages:
        raise ValueError('Document pages must be a nonempty list')
    if len(pages) > MAX_LAYOUT_PAGES:
        raise ValueError(f'Document exceeds the {MAX_LAYOUT_PAGES}-page layout limit')
    total_ops = 0
    total_characters = sum(
        len(doc[field]) for field in ('title', 'header_left', 'header_right', 'footer', 'hw')
        if field in doc and isinstance(doc[field], str)
    )
    for page_index, ops in enumerate(pages, 1):
        if not isinstance(ops, list):
            raise ValueError(f'Page {page_index} must be a list of operations')
        if len(ops) > MAX_OPS_PER_PAGE:
            raise ValueError(
                f'Page {page_index} exceeds the {MAX_OPS_PER_PAGE}-operation limit'
            )
        total_ops += len(ops)
        if total_ops > MAX_TOTAL_OPS:
            raise ValueError(f'Document exceeds the {MAX_TOTAL_OPS}-operation limit')
        for op_index, op in enumerate(ops, 1):
            where = f'page {page_index}, operation {op_index}'
            if not isinstance(op, dict):
                raise ValueError(f'{where} must be an object')
            kind = op.get('type')
            if kind not in OP_SCHEMAS:
                raise ValueError(f'{where} has unsupported type {kind!r}')
            schema = OP_SCHEMAS[kind]
            allowed = {'type'} | set(schema['required']) | set(schema['optional'])
            unknown = set(op) - allowed
            missing = set(schema['required']) - set(op)
            if unknown:
                raise ValueError(f'{where} has unsupported fields: '+', '.join(sorted(unknown)))
            if missing:
                raise ValueError(f'{where} is missing fields: '+', '.join(sorted(missing)))
            for field, rule in {**schema['required'], **schema['optional']}.items():
                if field in op and not _valid_field(op[field], rule):
                    raise ValueError(f'{where} field {field!r} must satisfy {rule}')
                if field in op and isinstance(op[field], str):
                    if len(op[field]) > MAX_LAYOUT_STRING:
                        raise ValueError(
                            f'{where} field {field!r} exceeds the '
                            f'{MAX_LAYOUT_STRING}-character limit'
                        )
                    total_characters += len(op[field])
                    if total_characters > MAX_TOTAL_LAYOUT_CHARACTERS:
                        raise ValueError(
                            'Document exceeds the '
                            f'{MAX_TOTAL_LAYOUT_CHARACTERS}-character layout limit'
                        )
                if field in {'bars', 'topbars'} and op.get(field, 0) > MAX_BARS:
                    raise ValueError(
                        f'{where} field {field!r} exceeds the {MAX_BARS}-bar limit'
                    )
            if kind == 'section' and op.get('d') is None and (
                op.get('bars', 0) or op.get('barlabel')
            ):
                raise ValueError(f'{where} requires d when bars or barlabel is supplied')


def page_labels(doc, page):
    if 'header_left' in doc:
        left = doc['header_left']
    elif 'hw' in doc:
        left = 'CONE 414'
    else:
        left = doc['title']
    if 'header_right' in doc:
        right = doc['header_right']
    elif 'hw' in doc:
        right = f"HW {doc['hw']}"
    else:
        right = ''
    if 'footer' in doc:
        footer = doc['footer'].replace('{page}', str(page))
    elif 'hw' in doc:
        footer = f"HW {doc['hw']} / {page}"
    else:
        footer = str(page)
    return left, right, footer


def rendered_strings(doc):
    """Yield every string that the supported layout schema draws as glyphs."""
    validate_document(doc)
    for page_number, ops in enumerate(doc['pages'], 1):
        yield from page_labels(doc, page_number)
        for op in ops:
            kind = op['type']
            if kind in {'text', 'answer'}:
                yield op['text']
            elif kind == 'section':
                yield f"{op['b']} in"
                yield f"{op['h']} in"
                if op.get('d') is not None:
                    yield f"d={op['d']}"
                    if op.get('barlabel'):
                        yield op['barlabel']
            elif kind == 'tee':
                yield from ('18 in', '6 in', '20 in', '6 in')
            elif kind == 'beam':
                yield op['span']
                yield op['load']


def atomic_render(output, render, overwrite=False):
    """Render beside the destination, then publish atomically."""
    destination = Path(output).expanduser()
    if destination.suffix.lower() != '.pdf':
        raise ValueError('Output path must end in .pdf')
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not overwrite:
        raise FileExistsError(f'Refusing to overwrite existing file: {destination}')
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f'.{destination.stem}.', suffix='.tmp.pdf', dir=destination.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        render(temporary)
        if overwrite:
            os.replace(temporary, destination)
        else:
            try:
                os.link(temporary, destination)
            except FileExistsError as exc:
                raise FileExistsError(
                    f'Refusing to overwrite existing file: {destination}'
                ) from exc
            temporary.unlink()
    finally:
        temporary.unlink(missing_ok=True)
    return destination

class Hand:
    def __init__(self, model, seed=414):
        self.model = json.loads(Path(model).read_text())
        self.glyphs = self.model['glyphs']
        self.seed = seed
        self.rng = random.Random(seed)
        self.used = set()
        self.c = None

    def metrics(self, ch, g, size):
        sy=size/g.get('referenceHeight',24)
        lift=-g.get('baseline',0)*sy
        # Page-level mathematical placement; the source contours stay intact.
        if ch in '()[]':
            sy=size*1.07/max(g['height'],.01); lift=-size*.08
        elif ch == '-':
            sy=size*.10/max(g['height'],.01); lift=size*.37
        elif ch == '=':
            sy=size*.28/max(g['height'],.01); lift=size*.26
        elif ch == "'":
            sy=size*.16/max(g['height'],.01); lift=size*.81
        elif ch == ',':
            sy=size*.18/max(g['height'],.01); lift=-size*.07
        elif ch == ';':
            sy=size*.43/max(g['height'],.01); lift=size*.04
        gap=size*(.18 if ch in '=+-<>' else .10)
        return sy,lift,g['width']*sy+gap

    def advance(self, ch, size, variant=0):
        if ch == ' ': return size * .34
        gs = self.glyphs.get(ch)
        if not gs: raise ValueError('No handwriting glyph: '+repr(ch))
        return self.metrics(ch,gs[variant],size)[2]

    def glyph(self, ch, x, y, size, variant=0):
        if ch == ' ': return self.advance(ch,size)
        self.used.add(ch)
        g = self.glyphs[ch][variant]
        sy,lift,advance = self.metrics(ch,g,size)
        c = self.c
        c.saveState()
        c.translate(x, y + self.rng.uniform(-.018,.018)*size + lift)
        c.rotate(self.rng.uniform(-.65,.65))
        c.scale(sy,sy)
        path = c.beginPath()
        for subpath in g['paths']:
            for op, nums in subpath:
                if op == 'm': path.moveTo(*nums)
                elif op == 'l': path.lineTo(*nums)
                elif op == 'c': path.curveTo(*nums)
                elif op == 'h': path.close()
        c.drawPath(path,stroke=0,fill=1,fillMode=1)
        c.restoreState()
        return advance

    def parse(self, text):
        pos=0
        selection=random.Random(str(self.seed)+':'+text)
        def glyph_node(ch):
            # Existing square-bracket exemplars can face the wrong direction.
            # Use the fitted opening and closing parentheses for grouping;
            # normalize before choosing variants, measuring, or preflighting.
            ch = {'[': '(', ']': ')'}.get(ch, ch)
            if ch==' ' or ch not in self.glyphs:return ('g',ch,0)
            allowed=[i for i,g in enumerate(self.glyphs[ch]) if g.get('renderRecommended',True)]
            return ('g',ch,selection.choice(allowed))
        def group(end=False):
            nonlocal pos
            out=[]
            while pos<len(text):
                ch=text[pos]
                if ch=='}':
                    if not end: raise ValueError(text)
                    pos+=1; return out
                if ch in '_^':
                    pos+=1
                    if pos<len(text) and text[pos]=='{': pos+=1; inner=group(True)
                    else: inner=[glyph_node(text[pos])]; pos+=1
                    out.append((ch,inner)); continue
                if text.startswith('\\frac',pos):
                    pos+=5
                    assert text[pos]=='{'; pos+=1; num=group(True)
                    assert text[pos]=='{'; pos+=1; den=group(True)
                    out.append(('frac',num,den)); continue
                if text.startswith('\\sqrt',pos):
                    pos+=5
                    assert text[pos]=='{'; pos+=1
                    out.append(('sqrt',group(True))); continue
                if ch=='{': pos+=1; out+=group(True); continue
                out.append(glyph_node(ch)); pos+=1
            if end: raise ValueError('Unclosed group: '+text)
            return out
        return group()

    def width(self, nodes, size):
        w=0
        for node in nodes:
            kind=node[0]
            if kind=='g': w+=self.advance(node[1],size,node[2])
            elif kind in '_^': w+=self.width(node[1],size*.64)+size*.025
            elif kind=='frac': w+=max(self.width(node[1],size*.84),self.width(node[2],size*.84))+size*.35
            elif kind=='sqrt': w+=self.width(node[1],size)+size*.72
        return w

    def bounds(self,nodes,size):
        bottom=0; top=0
        for node in nodes:
            kind=node[0]
            if kind=='g' and node[1]!=' ':
                g=self.glyphs[node[1]][node[2]]
                scale,lift,_=self.metrics(node[1],g,size)
                lo,hi=lift,lift+g['height']*scale
            elif kind in '_^':
                lo,hi=self.bounds(node[1],size*.64)
                shift=(.53 if kind=='^' else -.27)*size; lo+=shift; hi+=shift
            elif kind=='frac':
                nlo,nhi=self.bounds(node[1],size*.84)
                dlo,dhi=self.bounds(node[2],size*.84)
                lo=min(nlo+.56*size,dlo-.80*size)
                hi=max(nhi+.56*size,dhi-.80*size)
            elif kind=='sqrt':
                lo,hi=self.bounds(node[1],size); hi+=.10*size
            else: continue
            bottom=min(bottom,lo); top=max(top,hi)
        return bottom,top

    def nodes(self, nodes, x, y, size):
        start=x
        for node in nodes:
            kind=node[0]
            if kind=='g': x+=self.glyph(node[1],x,y,size,node[2])
            elif kind in '_^':
                inner=node[1]; shift=.53 if kind=='^' else -.27
                self.nodes(inner,x,y+shift*size,size*.64)
                x+=self.width(inner,size*.64)+size*.025
            elif kind=='frac':
                w=max(self.width(node[1],size*.84),self.width(node[2],size*.84))+size*.35
                for inner,dy in [(node[1],.56),(node[2],-.80)]:
                    self.nodes(inner,x+(w-self.width(inner,size*.84))/2,y+dy*size,size*.84)
                self.line(x+size*.04,y+size*.29,x+w-size*.06,y+size*.29,.75)
                x+=w
            elif kind=='sqrt':
                w=self.width(node[1],size)+size*.72
                roof=max(.94*size,self.bounds(node[1],size)[1]+.10*size)
                self.line(x+size*.03,y+size*.28,x+size*.20,y+size*.03,.9)
                self.line(x+size*.20,y+size*.03,x+size*.47,y+roof-.02*size,.9)
                self.line(x+size*.47,y+roof-.02*size,x+w,y+roof,.7)
                self.nodes(node[1],x+size*.57,y,size)
                x+=w
        return x-start

    def text(self,x,y,text,size=15,max_width=None):
        nodes=self.parse(text)
        w=self.width(nodes,size)
        if max_width and w>max_width:
            size*=max_width/w
            if size<10: raise ValueError('Text too small: '+text)
        return self.nodes(nodes,x,y,size)

    def line(self,x1,y1,x2,y2,width=1):
        c=self.c
        c.setLineWidth(width)
        p=c.beginPath(); p.moveTo(x1,y1)
        dx=x2-x1; dy=y2-y1
        for f in [.33,.67,1]:
            jitter=self.rng.uniform(-.32,.32) if f<1 else 0
            p.lineTo(x1+dx*f+(jitter if abs(dy)>abs(dx) else 0),y1+dy*f+(jitter if abs(dx)>=abs(dy) else 0))
        c.drawPath(p,stroke=1,fill=0)

    def box(self,x,y,w,h):
        self.line(x,y,x+w,y-.4)
        self.line(x+w,y-.4,x+w+.3,y+h)
        self.line(x+w+.3,y+h,x-.2,y+h+.4)
        self.line(x-.2,y+h+.4,x,y)

    def answer(self,x,y,text,size=16,max_width=495):
        w=self.width(self.parse(text),size)
        if w>max_width-20: size*=(max_width-20)/w; w=max_width-20
        self.text(x+9,y,text,size)
        self.box(x,y-size*.40,w+19,size*1.6)

    def dim(self,x1,y1,x2,y2,label,side='bottom',size=12):
        self.line(x1,y1,x2,y2,.65)
        if abs(y2-y1)<1:
            self.line(x1,y1-3,x1,y1+3,.7); self.line(x2,y2-3,x2,y2+3,.7)
            w=self.width(self.parse(label),size)
            self.text((x1+x2-w)/2,y1-17 if side=='bottom' else y1+6,label,size)
        else:
            self.line(x1-3,y1,x1+3,y1,.7); self.line(x2-3,y2,x2+3,y2,.7)
            w=self.width(self.parse(label),size)
            self.text(x1+5 if side=='right' else x1-w-5,(y1+y2)/2-4,label,size)

    def section(self,x,y,b,h,d=None,bars=0,barlabel=None,scale=4,topbars=0):
        w=b*scale; hh=h*scale
        self.box(x,y,w,hh)
        self.dim(x,y-11,x+w,y-11,f'{b} in')
        self.dim(x+w+13,y,x+w+13,y+hh,f'{h} in','right')
        if d is not None:
            yy=y+(h-d)*scale
            for i in range(bars):
                self.c.circle(x+(i+1)*w/(bars+1),yy,1.65,stroke=0,fill=1)
            if barlabel: self.text(x+5,yy+9,barlabel,10.5,max_width=w-6)
            self.dim(x-11,yy,x-11,y+hh,f'd={d}','left',10.5)
        if topbars:
            for i in range(topbars): self.c.circle(x+(i+1)*w/(topbars+1),y+hh-2.5*scale,1.5,stroke=0,fill=1)

    def tee(self,x,y,scale=3):
        s=scale
        pts=[(0,0),(18,0),(18,6),(12,6),(12,26),(6,26),(6,6),(0,6),(0,0)]
        for a,b in zip(pts,pts[1:]): self.line(x+a[0]*s,y+a[1]*s,x+b[0]*s,y+b[1]*s)
        self.dim(x,y-10,x+18*s,y-10,'18 in')
        self.dim(x+6*s,y+26*s+10,x+12*s,y+26*s+10,'6 in','top')
        self.dim(x+18*s+9,y+6*s,x+18*s+9,y+26*s,'20 in','right',10.5)
        self.text(x+18*s+9,y+3,'6 in',10.5)

    def beam(self,x,y,w,span,load):
        self.box(x,y,w,7)
        for i in range(10):
            xx=x+i*w/9
            self.line(xx,y+30,xx,y+9,.6)
            self.line(xx-2,y+13,xx,y+9,.6)
            self.line(xx+2,y+13,xx,y+9,.6)
        self.line(x-7,y-10,x,y,.8); self.line(x,y,x+7,y-10,.8); self.line(x-7,y-10,x+7,y-10,.8)
        self.c.circle(x+w,y-4,3,stroke=1,fill=0)
        self.dim(x,y-23,x+w,y-23,span)
        self.text(x+w*.22,y+38,load,12,max_width=w*.8)

    def page_header(self,left,right,footer):
        self.c.setFillColorRGB(.07,.065,.06)
        self.c.setStrokeColorRGB(.09,.08,.075)
        self.text(44,749,left,21)
        if right:
            self.text(444,749,right,21)
        self.line(43,735,567,735,.8)
        self.text(45,27,footer,10)

    def page(self, doc, page, ops):
        self.page_header(*page_labels(doc,page))
        handlers = {
            'text': self.text,
            'answer': self.answer,
            'section': self.section,
            'tee': self.tee,
            'beam': self.beam,
        }
        for op in ops:
            args=dict(op); kind=args.pop('type')
            handlers[kind](**args)
        self.c.showPage()

    def build(self,doc,path):
        validate_document(doc)
        Path(path).parent.mkdir(parents=True,exist_ok=True)
        self.c=canvas.Canvas(str(path),pagesize=(612,792),pageCompression=1,invariant=1)
        self.c.setTitle(doc['title'])
        self.c.setAuthor('Personal penmanship replica')
        subject = (
            'Verified course solutions rendered with an exemplar-based handwriting model'
            if 'hw' in doc else
            'Vector handwriting synthesis generated from an audited exemplar model'
        )
        self.c.setSubject(subject)
        for i,ops in enumerate(doc['pages'],1): self.page(doc,i,ops)
        self.c.save()

    def freeform(self,text,path,title='Personal notes',size=16):
        Path(path).parent.mkdir(parents=True,exist_ok=True)
        self.c=canvas.Canvas(str(path),pagesize=(612,792),pageCompression=1,invariant=1)
        self.c.setTitle(title)
        self.c.setAuthor('Personal penmanship replica')
        page=0
        def new_page():
            nonlocal page
            if page:self.c.showPage()
            page+=1
            self.c.setFillColorRGB(.07,.065,.06)
            self.c.setStrokeColorRGB(.09,.08,.075)
            self.text(45,747,title,21,510)
            self.line(45,732,567,732,.8)
            self.text(45,27,str(page),10)
            return 687
        y=new_page()
        for para in text.splitlines():
            if not para.strip():y-=20; continue
            # Math expressions use one input line; ordinary prose wraps on spaces.
            if any(x in para for x in ['\\frac','\\sqrt','_{','^{']):
                lines=[para]
            else:
                lines=[];line=''
                for word in para.split():
                    candidate=(line+' '+word).strip()
                    if line and self.width(self.parse(candidate),size)>516:
                        lines.append(line);line=word
                    else:line=candidate
                if line:lines.append(line)
            for line in lines:
                nodes=self.parse(line)
                actual_size=min(size,size*516/max(self.width(nodes,size),.01))
                if actual_size<10:raise ValueError('Shorten this math line: '+line)
                lo,hi=self.bounds(nodes,actual_size)
                if y+lo<60:y=new_page()
                self.nodes(nodes,45,y,actual_size)
                y-=max(34,hi-lo+14)
        self.c.save()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--model',default=str(DEFAULT_MODEL))
    source=ap.add_mutually_exclusive_group(required=True)
    source.add_argument('--document',help='Page layout JSON')
    source.add_argument('--text-file',help='UTF-8 text; one formula per line')
    ap.add_argument('--title',default='Personal notes')
    ap.add_argument('--output',required=True)
    ap.add_argument('--seed',type=int,default=414)
    ap.add_argument('--overwrite',action='store_true',help='Replace an existing output PDF')
    args=ap.parse_args()
    try:
        h=Hand(args.model,args.seed)
        if args.document:
            doc=json.loads(Path(args.document).read_text())
            output=atomic_render(args.output,lambda path:h.build(doc,path),args.overwrite)
        else:
            text=Path(args.text_file).read_text()
            output=atomic_render(args.output,lambda path:h.freeform(text,path,args.title),args.overwrite)
    except (FileExistsError, json.JSONDecodeError, TypeError, ValueError) as exc:
        ap.error(str(exc))
    print(output)

if __name__=='__main__': main()
