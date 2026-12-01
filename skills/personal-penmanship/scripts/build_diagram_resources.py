"""Deterministic registry build from audited move-to path selection manifest."""
from pathlib import Path
import argparse,json,hashlib,math

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def build(inventory,manifest):
 inv=json.loads(Path(inventory).read_text());m=json.loads(Path(manifest).read_text());resources={}
 if digest(inv['source'])!=inv['sha256']:raise ValueError('source changed')
 for s in m['selections']:
  page=inv['pages'][s['page']-1]; chosen=[page['paths'][k] for k in s['ids']]
  if len(set(s['ids']))!=len(s['ids']):raise ValueError('duplicate ID')
  bounds=[min(p['bounds'][0] for p in chosen),min(p['bounds'][1] for p in chosen),max(p['bounds'][2] for p in chosen),max(p['bounds'][3] for p in chosen)]
  x0,y0,x1,y1=bounds;span=max(x1-x0,y1-y0)
  if not span>0:raise ValueError('empty resource')
  paths=[]
  for p in chosen:
   ops=[]
   for op,a in p['ops']:
    if op not in ('m','l','c','h') or any(not math.isfinite(v) for v in a):raise ValueError('invalid path')
    ops.append([op,[(v-(x0 if i%2==0 else y0))/span for i,v in enumerate(a)]])
   paths.append(ops)
  anchors={name:[(xy[0]-x0)/span,(xy[1]-y0)/span] for name,xy in s.get('anchors',{}).items()}
  paint=set(p['paint'] for p in chosen);rules=set(p['fill_rule'] for p in chosen)
  if paint!={'f'} or rules!={'nonzero'}:raise ValueError('unhandled source paint')
  resources[s['name']]={'kind':s['kind'],'classification':'observed-vector-drawing','synthetic':False,'renderRecommended':s.get('active',True),'quality_note':s.get('quality',''),'provenance':{'source_sha256':inv['sha256'],'page':s['page'],'subpath_ids':s['ids'],'bounding_box':bounds,'original_paths':[{'id':p['id'],'operators':p['raw_ops'],'page_operators':p['ops'],'paint_batch':p['paint_batch'],'state':p['state']} for p in chosen]},'paths':paths,'width':(x1-x0)/span,'height':(y1-y0)/span,'anchors':anchors,'normalization':{'uniform_scale':1/span,'translate_before_scale':[-x0,-y0]},'paint':'fill','fill_rule':'nonzero','compound':True,'implicit_fill_closure':True,'recommended_max_extent_pt':s.get('sizes',[18,120]),'uses':s.get('uses',[]),'duplicate_status':s.get('duplicate','not asserted independent'),'geometry':s.get('geometry',{})}
 return {'format':'personal-diagram-vector-library-v1','version':1,'coordinates':'PDF y-up, uniform normalization by maximum bounding-box extent','source':{'artifact':'sources/structural-diagram-example.pdf','sha256':inv['sha256'],'pages':5,'extraction':'complete PDF filled vector contours, no stroke order or pressure inferred'},'manifest_sha256':digest(manifest),'resources':resources,'character_model_modified':False}
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--inventory',required=True);ap.add_argument('--manifest',required=True);ap.add_argument('--output',required=True);a=ap.parse_args()
 out=build(a.inventory,a.manifest);Path(a.output).write_text(json.dumps(out,sort_keys=True,separators=(',',':')));print(json.dumps({'resources':len(out['resources']),'hash':digest(a.output)}))
