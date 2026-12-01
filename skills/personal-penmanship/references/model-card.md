# Model card and extension guidance

## Current fitted model

- Format: `penmanship-vector-exemplars-v3`
- Sources: 5 vector PDFs, 15 pages total
- Supported characters: 95
- Original observed variants: 421; 392 are active by default
- Observed character classes: 94
- Approximation-only character classes: 1 (`j`)
- Reproducibility record: `assets/reproducibility.json`
- Per-character counts: `assets/glyph-coverage.json`

The model samples complete, normalized vector contours captured from the user's actual writing. It preserves each contour's aspect ratio and uses a deterministic seed for variant choice, rotation, and baseline variation.

## Expected quality

Strongest cases are short print-like notes, numbers, arithmetic, concrete-design equations, section labels, and controlled letter-size layouts similar to the training sources. Capital letters and engineering symbols with observed examples reproduce the writer more faithfully than constructed fallbacks.

The model does not learn connected cursive behavior, word-level spacing rhythm, stroke order, pen timing, pressure dynamics beyond the filled outline, or semantic content. The remaining approximation-only class is `j`. The new observed `√` has a long, specimen-specific overbar, so the renderer still uses its layout-aware radical by default. It should not be described as a neural clone of the writer.

## Extending the model

`scripts/train.py` contains the first source's audited labels and contour utilities. `scripts/train_all.py` adds the two Concrete sources. Labels identify one-based source pages and zero-based vector subpath IDs. Each real exemplar must preserve:

- source filename and SHA-256 hash;
- source page, subpath IDs, and bounding box;
- original path operators and uniform scaling;
- an honest `synthetic` flag and derivation note for constructed shapes;
- `renderRecommended: false` with a quality note for ambiguous observations.

For a new vector PDF, inspect rendered pages and extracted subpath bounds, label complete glyphs, generate a contact sheet, and visually check every new selection. Compare typical height, baseline, descender, and advance width with the existing character class. Never stretch x and y independently.

Raster samples can improve the model only after deliberate tracing or segmentation into vector contours. Do not label a whole raster image as if it were a glyph path.

The fourth source is labeled in `scripts/train_additional.py`. It contributes 76 observed variants across 73 character classes, including the first observed `$`. Source paths 72-74 are the writer's lowercase `f`, not `S`; path 45 is the observed `S`. The script retains but excludes from default rendering an open `e` and the long-overbar `√`. It also excludes an older `#`, two older `6`s, and two older `8`s that were confused with `H`, `0`, `1`, or `2` in the visual audit. The source's path 221 was deliberately left unlabeled because its identity is not clear enough to assign as `ρ`.

Run `scripts/train_supplemental.py` from the skill copy to rebuild the complete model, coverage record, and source-hash record. It calls the four-source recipe before adding the fifth source. After changes, rebuild the model twice from the exact source files and require identical hashes. Validate path operators, finite coordinates, positive dimensions, coverage counts, a freeform sample, and at least one dense math page. Preserve the previous installed model until the candidate passes visual review.

## Fifth source, supplemental symbols

`Supplemental strokes_sample-sheet.pdf` supplies 41 manually labeled observations across 18 character classes, from 77 complete subpaths on three pages. The recipe retains 14 thin samples for provenance with `renderRecommended: false`, and enables 27 new observations. It adds genuine γ, θ, ×, and °, and replaces constructed ≤ and ≥ with observed forms. Degree marks are placed above the baseline through a uniform-scale baseline offset; γ retains its descender. New x/y, A/t/v/p/h, and numeral observations improve contextual labels. Two earlier x variants that resembled y and three earlier 2 variants with ambiguous heads are retained but excluded from default rendering. Existing 6, 8, and # exclusions remain unchanged.

All selected contours retain source SHA-256, page, subpath IDs, source bounds, and original operators. `scripts/train_supplemental.py` performs two identical rebuilds, checks structural invariants and aspect ratios, and writes coverage and reproducibility records. The update passed seed-414 freeform, dense-equation, and HW6 layout forward renders.
