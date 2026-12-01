from pathlib import Path
from pypdf import PdfReader
import json,math,hashlib,copy
import argparse
ap=argparse.ArgumentParser();ap.add_argument('--source',required=True,type=Path);ap.add_argument('--output',required=True,type=Path);cli=ap.parse_args();W=cli.output.parent;W.mkdir(parents=True,exist_ok=True);src=cli.source
r=PdfReader(src); pages=[]
for n,page in enumerate(r.pages,1):
 paths=[]; current=None; pending=[]; batches=[]; state={'ctm':[1,0,0,1,0,0],'fill':None,'stroke':None,'width':1,'cap':0,'join':0};stack=[]
 def point(x,y):
  a,b,c,d,e,f=state['ctm'];return [a*x+c*y+e,b*x+d*y+f]
 for oi,(args,opb) in enumerate(page.get_contents().operations):
  op=opb.decode(); nums=[float(x) for x in args] if op in ['m','l','c','v','y','re','cm','w','J','j'] else []
  if op=='q':stack.append(copy.deepcopy(state))
  elif op=='Q':state=stack.pop()
  elif op=='cm':
   a,b,c,d,e,f=state['ctm']; A,B,C,D,E,F=nums;state['ctm']=[a*A+c*B,b*A+d*B,a*C+c*D,b*C+d*D,a*E+c*F+e,b*E+d*F+f]
  elif op in ['rg','sc','scn']:state['fill']=[float(v) for v in args]
  elif op in ['RG','SC','SCN']:state['stroke']=[float(v) for v in args]
  elif op in ['w','J','j']:state[{'w':'width','J':'cap','j':'join'}[op]]=nums[0]
  elif op=='m':
   current={'id':len(paths),'ops':[['m',point(*nums)]],'raw_ops':[[op,nums]],'start_operation':oi};paths.append(current);pending.append(current['id'])
  elif op in ['l','c','h']:
   current['raw_ops'].append([op,nums]);current['ops'].append([op,[v for i in range(0,len(nums),2) for v in point(nums[i],nums[i+1])]])
  elif op=='re':
   # Only page clipping rectangle is present, keep it out of observed path IDs
   if pending:raise ValueError('unexpected rect in painted shape')
  elif op in ['f','f*','S','s','B','B*','b','b*']:
   batch={'id':len(batches),'path_ids':pending[:],'paint':op,'fill_rule':'even-odd' if '*' in op else 'nonzero','state':copy.deepcopy(state)};batches.append(batch)
   for k in pending:paths[k]['paint_batch']=batch['id'];paths[k]['paint']=op;paths[k]['fill_rule']=batch['fill_rule'];paths[k]['state']=copy.deepcopy(state)
   pending=[];current=None
  elif op=='n':pending=[];current=None
  elif op in ['v','y','Do']:raise ValueError('unsupported op '+op)
 for p in paths:
  pts=[(a[i],a[i+1]) for op,a in p['ops'] for i in range(0,len(a),2)];xs,ys=zip(*pts);p['bounds']=[min(xs),min(ys),max(xs),max(ys)]
 pages.append({'page':n,'size':[float(page.mediabox.width),float(page.mediabox.height)],'paths':paths,'batches':batches})
out={'source':str(src),'sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'pages':pages,'id_convention':'zero-based move-to subpaths per page, excluding clipping rectangle'}
cli.output.write_text(json.dumps(out,indent=2));print([(p['page'],len(p['paths']),len(p['batches'])) for p in pages])
for p in pages:
 print('\nPAGE',p['page'])
 for x in p['paths']:
  b=x['bounds']
  # output every path with bounds for selection
  print(x['id'],','.join(str(round(v,2)) for v in b),x['paint'])
