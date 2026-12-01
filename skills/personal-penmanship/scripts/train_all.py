"""Fit the expanded, manually labeled penmanship exemplar library locally."""
import argparse, hashlib, json
from pathlib import Path
import train as base

# Each label is [source number, one-based page, exact PDF subpath indices].
# Source 2/3 refer to Concrete 2.pdf and Concrete 3.pdf, respectively.
ADDITIONS={
 'I':[(2,1,[0,1,2,3]),(2,1,[32,33,34]),(2,1,[106,107,108,109]),(2,2,[0,1,2])],
 'M':[(2,1,[18,19,20,21,22]),(2,1,[42,43,44]),(2,2,[21,22,23]),(3,3,[214,215,216]),(3,3,[303,304,305]),(3,3,[308,309,310,311])],
 'E':[(2,2,[127,128,129,130]),(2,2,[159]),(2,2,[183,184])],
 'T':[(2,3,[282,283,284,285]),(2,3,[302,303])],
 'L':[(3,3,[228,229])],
 'D':[(3,3,[86,87,88,89])],
 'A':[(3,1,[2,3,4]),(2,3,[289,290,291,292,293]),(3,4,[56,57]),(3,4,[58,59]),(3,4,[69,70,71])],
 'B':[(2,1,[39,40,41]),(3,4,[65,66,67,68])],
 'C':[(3,4,[75])],
 'R':[(3,1,[328,329])],
 'b':[(3,3,[7,8]),(3,5,[45,46,47]),(2,3,[330,331])],
 'h':[(3,3,[10,11])],
 'k':[(3,3,[59,60,61,62]),(2,4,[221,222,223,224])],
 'w':[(3,3,[1,2]),(3,3,[73,74,75]),(3,3,[83,84,85]),(3,3,[136,137,138]),(3,3,[222,223])],
 'd':[(3,3,[76]),(3,3,[79]),(3,3,[333,334,335,336])],
 'g':[(2,1,[4]),(2,1,[35]),(2,1,[110]),(2,2,[3])],
 'f':[(2,1,[28,29,30]),(2,1,[126,127]),(3,3,[328,329,330]),(2,3,[298,299])],
 's':[(3,1,[5]),(2,3,[294]),(3,3,[327])],
 'c':[(3,1,[70]),(2,3,[313])],
 'p':[(3,3,[65]),(3,3,[208])],
 't':[(3,3,[71,72]),(3,3,[212,213])],
 '9':[(2,1,[113,114]),(3,1,[92,93]),(3,1,[119,120])],
 '0':[(3,1,[109]),(3,1,[110])],
 '1':[(2,1,[7]),(2,1,[13]),(2,1,[16]),(2,1,[118,119])],
 '2':[(2,1,[8]),(2,1,[12]),(2,1,[17]),(2,2,[7]),(3,1,[113]),(3,1,[121])],
 '3':[(2,2,[6]),(3,1,[111]),(3,2,[324])],
 '4':[(3,1,[114]),(3,1,[137,138]),(3,1,[9,10]),(3,1,[16,17,18])],
 '5':[(3,1,[61]),(3,3,[198])],
 '6':[(2,2,[12,13]),(3,1,[89,90,91]),(3,1,[116,117])],
 '7':[(2,2,[8,9,10,11]),(3,2,[330])],
 '8':[(2,2,[14]),(3,1,[63]),(3,1,[64])],
 'φ':[(3,1,[139,140,141]),(3,1,[243,244,245,246,247]),(3,3,[317,318,319,320,321]),(3,3,[348,349])],
 'ε':[(3,1,[99,100])],
 'ρ':[(3,1,[371,372,373])],
 '#':[(3,2,[325,326,327,328,329])],
 '<':[(3,5,[108,109])],
 'β':[(3,5,[6,7,8,9,10])],
 '-':[(3,1,[115]),(3,3,[337])],
 '=':[(3,1,[71,72]),(3,3,[98,99]),(2,1,[26,27])],
}

RATIOS=dict(base.RATIOS,**{'φ':1.10,'ε':1.0,'ρ':.97,'#':1.0,'β':1.0,'<':.70})
DESCENDERS=dict(base.DESCENDERS,**{'φ':.17,'ρ':.24})

def build(training):
    original=training/'notes penmanship.pdf'
    old_pages=base.extract(original)
    glyphs={ch:[base.make_real(ch,p,ids,old_pages) for p,ids in entries] for ch,entries in base.LABELS.items()}
    base.build_fallbacks(glyphs)
    for gs in glyphs.values():
        for g in gs:
            if g['source']:g['source']['filename']=original.name
    for ch,reason in {'.':'Observed i dot reused as period',"'":'Observed i dot reused as prime/apostrophe','-':'Observed equation bar reused as minus'}.items():
        for g in glyphs[ch]:g['labelAdaptation']=reason
    paths={k:base.extract(training/f'Concrete {k}.pdf') for k in [2,3]}
    new={}
    for ch,entries in ADDITIONS.items():
        variants=[]
        for src,page,ids in entries:
            raw=[paths[src][page-1][i] for i in ids]
            pp,w,h=base.normalized(raw)
            variants.append({'paths':pp,'width':w,'height':h,'baseline':DESCENDERS.get(ch,0)*h,
              'referenceHeight':h/RATIOS.get(ch,1),
              'source':{'filename':f'Concrete {src}.pdf','page':page,'subpathIds':ids,'box':list(base.bbox(raw))},
              'synthetic':False})
            if (ch,src,page,tuple(ids)) in {('2',2,1,(8,)),('2',2,1,(12,)),('4',3,1,(114,))}:
                variants[-1]['renderRecommended']=False
                variants[-1]['qualityNote']='Retained as an original observation; the short/looped numeral is visually ambiguous, so the default renderer uses clearer variants.'
        new[ch]=variants
        if ch=='β':
            for g in variants:g['labelAdaptation']='Observed handwritten B-shaped beta in the beta1 stress-block equation'
        glyphs[ch]=[g for g in glyphs.get(ch,[]) if not g['synthetic']]+variants
    sources=[]
    for name in ['notes penmanship.pdf','Concrete 2.pdf','Concrete 3.pdf']:
        p=training/name
        sources.append({'filename':name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'pages':len(base.extract(p))})
    model={'format':'penmanship-vector-exemplars-v2','training_method':'Manually supervised labeling of original vector pen strokes, glyph normalization, and empirical allograph sampling. This is exemplar fitting, not neural-network training.',
     'sources':sources,'training_pages':sum(s['pages'] for s in sources),
     'coordinates':'y-up; lower-left bounds at 0; render with uniform em/referenceHeight scaling and subtract baseline.',
     'calibration':{'em':24,'typical_x_height':14,'cap_height':24,'digit_height':24,'aspect_ratio_preserved':True,'note':'Category ratios are manually calibrated. Letter variants are sampled reproducibly. The renderer adjusts mathematical punctuation placement without altering stored contours.'},
     'glyphs':glyphs}
    return model,new

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    root=Path(__file__).resolve().parent.parent
    ap.add_argument('--training-dir',type=Path,default=root/'assets'/'training')
    ap.add_argument('--output',type=Path,default=Path.cwd()/'model-refit.json')
    ap.add_argument('--audit',type=Path)
    args=ap.parse_args()
    model,new=build(args.training_dir)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(model,separators=(',',':'),ensure_ascii=False))
    if args.audit:base.contact_sheet({'glyphs':new},args.audit)
    print(json.dumps({'characters':len(model['glyphs']),'training_pages':model['training_pages'],
     'observed_variants':sum(not g['synthetic'] for gs in model['glyphs'].values() for g in gs),
     'added_variants':sum(len(gs) for gs in new.values()),
     'derived_characters':[ch for ch,gs in model['glyphs'].items() if all(g['synthetic'] for g in gs)]},ensure_ascii=False))

if __name__=='__main__':main()
