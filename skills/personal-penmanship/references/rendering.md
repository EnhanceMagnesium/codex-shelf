# Rendering reference

Resolve paths relative to the skill folder containing `SKILL.md`. Use a Python environment with `reportlab`; prefer the bundled workspace runtime when available.

## Preflight and render text

```sh
python3 <skill-root>/scripts/preflight.py --text-file <draft.txt> --title "Personal notes" --seed 414
python3 <skill-root>/scripts/renderer.py --text-file <draft.txt> --title "Personal notes" --seed 414 --output <output.pdf>
```

The default model is `<skill-root>/assets/model.json`. Both commands accept `--model` to test a working copy.

Ordinary prose wraps at spaces. Put each dense equation on its own input line. Blank lines create paragraph spacing. Supported math markup:

- `A_s`, `A_{s,min}` for subscripts
- `c^2`, `in^{4}` for superscripts
- `\frac{numerator}{denominator}` for stacked fractions
- `\sqrt{expression}` for radicals
- direct Unicode `φ`, `ε`, `ρ`, `β`, `λ`, `γ`, `θ`, `×`, `°`, `≤`, and `≥`
- direct `$` for currency amounts

Square brackets in input render as fitted parentheses: `[` becomes `(` and `]` becomes `)`. This avoids the reversed bracket contours while retaining grouped arithmetic. The substitution also applies inside fractions and scripts, and preflight reports the glyphs actually rendered. Do not use this substitution where square brackets carry distinct meaning, such as inclusive interval endpoints, matrix notation, or an exact transcription; provide a separately verified representation for those cases.

The parser is intentionally small. It does not implement LaTeX commands beyond `\frac` and `\sqrt`. Unsupported characters must be replaced with equivalent supported notation, fitted from a new sample, or explicitly approximated and disclosed. Do not silently mix in a system font.

## Layout JSON

For positioned work, run:

```sh
python3 <skill-root>/scripts/preflight.py --document <layout.json> --seed 414
python3 <skill-root>/scripts/renderer.py --document <layout.json> --seed 414 --output <output.pdf>
```

The current layout schema is optimized for the CONE 414 pages and supports `text`, `answer`, `section`, `tee`, and `beam` operations. Copy `renderer.py` into the workspace before extending its layout vocabulary; keep the installed renderer stable unless the user asks to update the skill.

The document object accepts `title` and a nonempty `pages` array. It may also include `hw`, `header_left`, `header_right`, and `footer`; `{page}` in `footer` is replaced with the current page number. Each operation is checked against an explicit field schema before rendering. Unknown operation types and fields fail closed.

Layout documents are capped at 100 pages, 1,000 operations per page, 5,000 operations total, 10,000 characters per string, 250,000 string characters total, and 200 bars per section field. Extend these limits only in a reviewed working copy.

The renderer publishes through a temporary file and refuses to replace an existing destination. Pass `--overwrite` only when replacement is intended.

## CPM diagram convention

For activity-on-node CPM diagrams, draw each ordinary activity as a square, not a horizontal rectangle. Each square has five numerical entries: ES and EF in the top row, LS and LF in the lower date row, and activity duration alone in a dedicated bottom band. Put the activity identifier in the center; it is not one of the five numbers. Do not omit duration or mistake it for a late-date value. Total float can be reported separately or added only when a different node format is explicitly requested. Draw project start (PS) and project finish (PF) as diamond/rhombus nodes. Route dependencies with right-angle segments and arrowheads. When two routes cross without a dependency, interrupt or mask the lower route and give the upper route a visible bridge (raised arch); reserve a solid junction dot for a real branch or merge. Keep all field values independently verified against the CPM calculations. `scripts/audit_additional.py` contains a scale example of this drafting convention, not an assignment schedule.

## Verification

Use the active PDF workflow and render the finished PDF to PNG. Inspect every page at a readable scale. Confirm:

- no glyph or equation collisions;
- fractions, radicals, and indices align with their operands;
- no content is clipped at page edges;
- ambiguous variants do not change a number's identity;
- diagrams and dimensions agree with the verified content;
- the same seed and inputs produce identical PDF hashes when repeatability matters.

The PDF output is vector-only. It looks handwritten when printed but its outlines are not selectable text.

For dense numerical work, the model's per-variant `renderRecommended` flags
exclude confusing older forms of `6` and `8` and an older `#` that resembles
`H`. Preserve those exclusions unless a later visual audit justifies a change.
The class `j` still lacks a genuine source example; use preflight to disclose it when present. Genuine supplemental contours now cover `γ`, `θ`, `×`, `°`, `≤`, and `≥`. Preserve the supplemental exclusions for thin samples and confusing older x and 2 forms. The long-overbar observed `√` is retained for
provenance, while `\sqrt{...}` remains the preferred variable-length layout.

## Sampled structural drawing components

Read [structural-diagrams.md](structural-diagrams.md) for the separate vector primitive registry, strict adapter schema, geometry requirements, exhaustive text-preflight bridge, and submission wording. Use its adapter for these diagrams without changing the installed renderer or character model
