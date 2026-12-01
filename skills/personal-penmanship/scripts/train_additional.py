#!/usr/bin/env python3
"""Rebuild the four-source vector exemplar library from manually audited paths."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import train as base
import train_all


SOURCE_NAME = 'Additional_Engr_personal-strokes.pdf'

# Page 1, zero-based PDF subpath indices. Each tuple below was associated with
# the visible, complete character on the original vector page, not OCR output.
# Rows follow the page from top to bottom. Distinct entries are distinct samples.
LABELS = {
    'e': [[0], [228, 229]],
    '0': [[1]], '2': [[2]], '4': [[3, 4, 5]],
    '6': [[6]], '8': [[7]], '#': [list(range(8, 18))],
    '$': [[18, 19, 20]],
    'F': [[21, 22, 23]], 'G': [[24]], 'H': [[25, 26, 27, 28, 29]],
    'J': [[30, 31, 32]], 'K': [[33, 34, 35]],
    'N': [[36, 37, 38]], 'O': [[39]], 'P': [[40, 41]],
    'Q': [[42, 43, 44]], 'S': [[45]],
    'V': [[46, 47, 48]], 'W': [[49, 50, 51, 52]],
    'X': [[53, 54, 55]], 'Y': [[56, 57, 58, 59]], 'Z': [[60]],
    ';': [[61, 62, 63, 64, 65], list(range(108, 116))],
    'h': [[66, 67, 68, 69]], 'g': [[70, 71]],
    # The crossed, long-stemmed mark is the writer's lowercase f, not S.
    'f': [[72, 73, 74]],
    'k': [list(range(75, 81))], 'n': [[81, 82, 83, 84, 85]],
    'o': [[86]], 'p': [[87]], 'q': [[88, 89, 90]],
    's': [[91]], 'v': [[92], [169, 170]],
    'w': [[93, 94]], 'x': [[95, 96, 97]],
    'y': [[98, 99, 100]], 'z': [[101]],
    ':': [list(range(102, 108))], '>': [[116]], '<': [[117]],
    '=': [[118, 119]], ']': [[120, 121, 122]],
    '[': [[123, 124]], '√': [[125, 126, 127]],
    'λ': [[128, 129, 130]], 'Δ': [[131, 132, 133, 134]],
    '²': [[135]], '³': [[136, 137]],
    'C': [[138]], 'D': [[139, 140, 141, 142, 143]],
    'c': [[144]], 'd': [[145]], 'L': [[146, 147]],
    'l': [[148, 149]], 'R': [[150, 151, 152, 153]],
    'r': [[154, 155, 156]], 'T': [[157, 158, 159, 160]],
    't': [[161, 162, 163, 164, 165]], 'U': [[166, 167, 168]],
    '+': [[171, 172, 173, 174]], ',': [[175]],
    '.': [[176, 177]], "'": [[178]],
    'ε': [[181]], 'β': [list(range(182, 192))],
    '1': [list(range(192, 197))],
    '3': [[197, 198, 199]], '5': [[200, 201, 202]],
    '7': [[203, 204, 205, 206]], '9': [[207, 208]],
    'I': [list(range(209, 218))], 'φ': [[218, 219, 220]],
}

# Preserve authentic proportions using uniform scaling. These are target
# category-height ratios, not independent horizontal and vertical stretches.
RATIOS = dict(train_all.RATIOS, **{
    '$': 1.09, ':': .65, ';': .68, '>': .70, '[': 1.16,
    ']': 1.16, '√': 1.10, 'λ': 1.02, 'Δ': 1.00,
    '²': .62, '³': .62,
})
DESCENDERS = dict(train_all.DESCENDERS, **{'$': .09})


def candidate_model(training):
    model, _ = train_all.build(training)
    # These retained observations were visibly confused with other characters
    # in the full-size audit: old # with H, one 6 with 0, and two 8s with 2.
    old_exclusions = {'#': [0], '6': [4, 5], '8': [3, 4]}
    for ch, indices in old_exclusions.items():
        for index in indices:
            model['glyphs'][ch][index]['renderRecommended'] = False
            model['glyphs'][ch][index]['qualityNote'] = (
                'Retained original; excluded from default rendering after '
                'side-by-side numeral and symbol readability audit.'
            )
    source = training / SOURCE_NAME
    pages = base.extract(source)
    if len(pages) != 1 or len(pages[0]) != 274:
        raise ValueError('Source page or subpath count differs from audited source')
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != '192bc470661f69814493b058747defb0888817e592449be5d4ca3b4c28727251':
        raise ValueError('Source hash differs from audited sample')
    added = {}
    selected = set()
    for ch, groups in LABELS.items():
        variants = []
        for ids in groups:
            if any(i in selected for i in ids):
                raise ValueError('A source path was assigned to two characters')
            selected.update(ids)
            raw = [pages[0][i] for i in ids]
            paths, width, height = base.normalized(raw)
            if min(width, height) <= 0:
                raise ValueError(f'Nonpositive bounds for {ch!r}')
            baseline = DESCENDERS.get(ch, 0) * height
            g = {
                'paths': paths, 'width': width, 'height': height,
                'baseline': baseline,
                'referenceHeight': height / RATIOS.get(ch, 1),
                'source': {
                    'filename': SOURCE_NAME, 'page': 1,
                    'subpathIds': ids, 'box': list(base.bbox(raw)),
                },
                'synthetic': False,
            }
            if ch == '√':
                g['renderRecommended'] = False
                g['qualityNote'] = (
                    'Observed radical includes a long overbar for the specimen; '
                    'use the layout-aware radical for variable-length operands.'
                )
            elif ch == 'e' and ids == [0]:
                g['renderRecommended'] = False
                g['qualityNote'] = 'Open specimen e can be mistaken for c at working size.'
            variants.append(g)
        model['glyphs'][ch] = [
            g for g in model['glyphs'].get(ch, [])
            if not g['synthetic'] or ch == '√'
        ] + variants
        added[ch] = variants
    model['sources'].append({
        'filename': SOURCE_NAME, 'sha256': digest, 'pages': len(pages),
    })
    model['training_pages'] = sum(s['pages'] for s in model['sources'])
    model['format'] = 'penmanship-vector-exemplars-v3'
    model['training_method'] = (
        'Manually audited complete vector subpaths, uniform normalization, '
        'and deterministic exemplar fitting; no automatic OCR or neural training.'
    )
    return model, added, selected


def coverage(model):
    return {
        ch: {
            'observed_variants': sum(not g['synthetic'] for g in variants),
            'derived_variants': sum(g['synthetic'] for g in variants),
            'active_variants': sum(g.get('renderRecommended', True) for g in variants),
        }
        for ch, variants in model['glyphs'].items()
    }


def validate(model, added, selected):
    valid_ops = {'m': 2, 'l': 2, 'c': 6, 'h': 0}
    for ch, variants in model['glyphs'].items():
        if not variants or not any(g.get('renderRecommended', True) for g in variants):
            raise ValueError(f'No active variants for {ch!r}')
        for g in variants:
            for name in ('width', 'height', 'referenceHeight'):
                if not math.isfinite(g[name]) or g[name] <= 0:
                    raise ValueError(f'Invalid {name} in {ch!r}')
            for path in g['paths']:
                if not path or path[0][0] != 'm':
                    raise ValueError(f'Invalid initial path operator in {ch!r}')
                for op, nums in path:
                    if op not in valid_ops or len(nums) != valid_ops[op] or not all(math.isfinite(x) for x in nums):
                        raise ValueError(f'Invalid path coordinates in {ch!r}')
    for ch, variants in added.items():
        for g in variants:
            if g['synthetic'] or not g['source'] or len(g['source']['subpathIds']) == 0:
                raise ValueError(f'Unproven original in {ch!r}')
    if len(selected) < 190:
        raise ValueError('Audited subpath selection unexpectedly short')


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parent.parent
    parser.add_argument('--training-dir', type=Path, default=root / 'assets/training')
    parser.add_argument('--output', type=Path, default=root / 'assets/model.json')
    parser.add_argument('--coverage', type=Path, default=root / 'assets/glyph-coverage.json')
    parser.add_argument('--reproducibility', type=Path, default=root / 'assets/reproducibility.json')
    args = parser.parse_args()
    model, added, selected = candidate_model(args.training_dir)
    validate(model, added, selected)
    check_model, check_added, check_selected = candidate_model(args.training_dir)
    validate(check_model, check_added, check_selected)
    first_bytes = json.dumps(model, ensure_ascii=False, separators=(',', ':')).encode()
    second_bytes = json.dumps(check_model, ensure_ascii=False, separators=(',', ':')).encode()
    if first_bytes != second_bytes or coverage(model) != coverage(check_model):
        raise ValueError('Independent rebuilds produced different model or coverage bytes')
    write_json(args.output, model)
    write_json(args.coverage, coverage(model))
    write_json(args.reproducibility, {
        'format': model['format'], 'sources': model['sources'],
        'model_sha256': hashlib.sha256(args.output.read_bytes()).hexdigest(),
        'model_rebuild_identical': True,
        'source_pages': model['training_pages'],
        'observed_variants': sum(not g['synthetic'] for gs in model['glyphs'].values() for g in gs),
        'active_observed_variants': sum((not g['synthetic']) and g.get('renderRecommended', True)
                                        for gs in model['glyphs'].values() for g in gs),
        'observed_character_classes': sum(any(not g['synthetic'] for g in gs)
                                          for gs in model['glyphs'].values()),
        'derived_character_classes': sorted(ch for ch, gs in model['glyphs'].items()
                                            if all(g['synthetic'] for g in gs)),
        'added_observed_variants': sum(map(len, added.values())),
        'audited_source_subpaths': len(selected),
    })
    print(json.dumps({
        'source_sha256': model['sources'][-1]['sha256'],
        'characters': len(model['glyphs']),
        'added_characters': len(added),
        'added_variants': sum(map(len, added.values())),
        'selected_subpaths': len(selected),
        'remaining_derived': [ch for ch, gs in model['glyphs'].items() if all(g['synthetic'] for g in gs)],
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
