#!/usr/bin/env python3
"""Rebuild five-source library from independently audited complete contours."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import train as base
import train_additional as previous

SOURCE_NAME='Supplemental strokes_sample-sheet.pdf'
SOURCE_SHA256='ad4508dea62654a2ae4594d3d2d0545340d6f8ee209cfe031db0d3395477692f'

# Each entry is (one-based source page, zero-based subpath IDs, thin sample)
# Only the symbol itself is selected, never a contextual subscript or word
LABELS={
 'γ':[(1,[0,1],False),(1,[2,3,4],True),(2,[48],False)],
 'θ':[(1,[5,6],False),(1,[7,8],True),(2,[39,40,41],False)],
 '×':[(1,[11,12],False),(1,[9,10],True),(3,[3,4],False)],
 '°':[(1,[15],False),(1,[13,14],True),(2,[47],False)],
 '≤':[(1,[16,17],False),(1,[20,21],True)],
 '≥':[(1,[18,19],False),(1,[22,23],True)],
 'x':[(2,[0,1],False),(2,[3,4],True)],
 'y':[(2,[6],False),(2,[8,9],True)],
 'A':[(2,[17,18],False),(2,[11,12],True),(2,[26,27,28],False),(2,[21,22,23,24],True)],
 't':[(2,[19,20],False),(2,[13,14,15,16],True)],
 'v':[(2,[29],False),(2,[25],True)],
 'p':[(2,[36],False),(2,[30],True)],
 'h':[(2,[37,38],False),(2,[31,32,33,34,35],True)],
 '1':[(3,[0,1],False),(2,[52],False)],
 '4':[(2,[44,45],False)],
 '5':[(3,[2],False),(2,[46],False),(2,[53],False)],
 '3':[(3,[5],False)],
 '0':[(3,[6],False),(2,[54],False)],
}

# Uniform scaling preserves the source aspect ratios; placements use baseline
# offsets in the same coordinate system as all existing observed contours
RATIOS=dict(previous.RATIOS,**{'γ':1.05,'θ':.95,'×':.72,'°':.22,'≤':.65,'≥':.65})
DESCENDERS=dict(previous.DESCENDERS,**{'γ':.30})
RAISE={'°':.78,'×':.12,'≤':.14,'≥':.14}
OLD_EXCLUSIONS={'x':[0,1],'2':[3,5,6]}

def candidate_model(training):
    model,prior_added,prior_selected=previous.candidate_model(training)
    previous.validate(model,prior_added,prior_selected)
    source=training/SOURCE_NAME
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    if digest!=SOURCE_SHA256:raise ValueError('Supplemental source hash differs')
    pages=base.extract(source)
    if list(map(len,pages))!=[44,63,10]:raise ValueError('Source topology differs')
    selected=set();added={}
    for ch,entries in LABELS.items():
        variants=[]
        for page,ids,thin in entries:
            keys={(page,i) for i in ids}
            if keys&selected:raise ValueError('Source path assigned twice')
            selected.update(keys)
            raw=[pages[page-1][i] for i in ids]
            paths,w,h=base.normalized(raw)
            ref=h/RATIOS.get(ch,1)
            baseline=DESCENDERS.get(ch,0)*h-RAISE.get(ch,0)*ref
            g=dict(paths=paths,width=w,height=h,baseline=baseline,referenceHeight=ref,
                source=dict(filename=SOURCE_NAME,sha256=digest,page=page,subpathIds=ids,box=list(base.bbox(raw))),
                synthetic=False,renderRecommended=not thin)
            if thin:g['qualityNote']='Authentic thin sample retained for provenance, excluded from dense-equation default for low contrast'
            variants.append(g)
        # Genuine inequalities replace derived forms, while other prior glyphs
        # and established exclusion flags remain intact
        model['glyphs'][ch]=[g for g in model['glyphs'].get(ch,[]) if not g['synthetic']]+variants
        added[ch]=variants
    for ch,indices in OLD_EXCLUSIONS.items():
        for i in indices:
            model['glyphs'][ch][i]['renderRecommended']=False
            model['glyphs'][ch][i]['qualityNote']='Original retained, excluded after supplemental side-by-side ambiguity audit'
    model['sources'].append(dict(filename=SOURCE_NAME,sha256=digest,pages=len(pages)))
    model['training_pages']=sum(s['pages'] for s in model['sources'])
    return model,added,selected

def validate(model,added,selected):
    valid_ops={'m':2,'l':2,'c':6,'h':0}
    for ch,variants in model['glyphs'].items():
        assert variants and any(g.get('renderRecommended',True) for g in variants)
        for g in variants:
            assert math.isfinite(g['baseline'])
            assert all(math.isfinite(g[k]) and g[k]>0 for k in ['width','height','referenceHeight'])
            for path in g['paths']:
                assert path and path[0][0]=='m'
                for op,coords in path:
                    assert op in valid_ops and len(coords)==valid_ops[op] and all(math.isfinite(c) for c in coords)
    for ch,variants in added.items():
        for g in variants:
            x0,y0,x1,y1=g['source']['box']
            assert math.isclose(g['width'],x1-x0) and math.isclose(g['height'],y1-y0)
            assert math.isclose(g['height']/g['referenceHeight'],RATIOS.get(ch,1))
            assert g['source']['sha256']==SOURCE_SHA256 and not g['synthetic']
    assert len(selected)==sum(len(g['source']['subpathIds']) for gs in added.values() for g in gs)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    root=Path(__file__).resolve().parent.parent
    p.add_argument('--training-dir',type=Path,default=root/'assets/training')
    p.add_argument('--output',type=Path,default=root/'assets/model.json')
    p.add_argument('--coverage',type=Path,default=root/'assets/glyph-coverage.json')
    p.add_argument('--reproducibility',type=Path,default=root/'assets/reproducibility.json')
    args=p.parse_args()
    model,added,selected=candidate_model(args.training_dir);validate(model,added,selected)
    second,a2,s2=candidate_model(args.training_dir);validate(second,a2,s2)
    data=json.dumps(model,ensure_ascii=False,separators=(',',':')).encode()
    assert data==json.dumps(second,ensure_ascii=False,separators=(',',':')).encode()
    assert previous.coverage(model)==previous.coverage(second)
    args.output.write_bytes(data)
    previous.write_json(args.coverage,previous.coverage(model))
    report=dict(format=model['format'],sources=model['sources'],model_sha256=hashlib.sha256(data).hexdigest(),
      model_rebuild_identical=True,source_pages=model['training_pages'],
      observed_variants=sum(not g['synthetic'] for gs in model['glyphs'].values() for g in gs),
      active_observed_variants=sum(not g['synthetic'] and g.get('renderRecommended',True) for gs in model['glyphs'].values() for g in gs),
      observed_character_classes=sum(any(not g['synthetic'] for g in gs) for gs in model['glyphs'].values()),
      derived_character_classes=sorted(ch for ch,gs in model['glyphs'].items() if all(g['synthetic'] for g in gs)),
      added_observed_variants=sum(map(len,added.values())),audited_source_subpaths=len(selected),
      category_ratio_preserved=True,source_contours_preserved=True)
    previous.write_json(args.reproducibility,report)
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
