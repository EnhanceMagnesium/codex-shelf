# Structural drawing resources

Use this reference when a requested penmanship document contains structural diagrams, or when auditing additional drawing samples

## Resources and ownership

- `assets/diagrams/v1/library.json` is the separate vector component registry
- `assets/diagrams/v1/selection-manifest.json` records audited source selections
- `assets/diagrams/v1/sources/structural-diagram-example.pdf` preserves the source
- `assets/diagrams/v1/reproducibility.json` records hashes and checks
- `scripts/diagram_adapter.py` draws supported vector operations and imports `Hand` only for fitted text

The character model, coverage, exclusions, training recipes, and installed renderer are independent and unchanged

The registry has 40 selections, 38 enabled and two thin moment variants retained but excluded by default. Repeated supports and hoops are translated copies, not independent writing observations. Original source fills use nonzero winding and implicit closure; hoop inner and outer contours must remain one compound path

Straight shafts and triangular arrowheads may originate from drawing tools. Describe these as observed source vector components, without inferring pressure, stroke timing, or freehand authorship. Raster images are not contour exemplars

## Geometry before style

Use uniform scale, translation, and explicit rotation for observed resources. `size` is the maximum normalized contour extent in PDF points, not the physical dimensions written on the specimen. Never independently stretch its axes

Calculate beam spans, load positions, section dimensions, bar centers, cover, moment/shear curves, strain slopes, and compression resultants from verified inputs. Use observed arrowheads, supports, ticks, dots, and suitable complete arrows as components. Variable shafts and dimension lines are procedural derived assemblies

Use pin/roller components according to the problem, not according to an integrated style reference. Pin/roller `contact` anchors attach at the beam baseline. Minimum recommended support extent is 42 points, inspect thin edges at intended print size. Moment-arrow extents are normally 40–90 points. Excluded thin arcs require explicit audit use

Actual full-span UDL moment diagrams use the exact parabola, positive above the baseline. Shear uses the calculated straight line. The sampled arch is style evidence only. Coefficient envelopes use explicit signed region equations and correct support-face associations rather than implying one physical moment function

One strain line must pass through the neutral axis with offsets proportional to strain. Distinguish elastic triangular stresses from ultimate rectangular blocks. Resultant depths are `c/3` and `a/2`, respectively. Label compression and tension beside their own regions

Hoop cover is to the outside, centerline setback is `cover+d_st/2`, centerline dimensions are `b-2cover-d_st` and `h-2cover-d_st`. A loop outline does not establish anchorage or cage completeness

## Adapter document schema

Document fields are exactly `format`, `seed`, and `pages`. Format is `personal-diagram-layout-v1`; seed is an integer, normally 414. Each page has `size: [width,height]` and `operations`, using PDF y-up coordinates

Every operation has `type`. Unknown operations/fields, nonfinite or boolean numeric values, invalid dimensions, unknown resources, and default use of excluded resources fail closed. Documents allow 100 pages, 1000 operations per page, and 5000 operations total

Point lists contain 2–10000 two-coordinate points, dash lists contain 1–8 positive lengths, and variants are integers 1–3. Stress depths must be positive. Decimal points and `No.`, `Nos.`, `Fig.`, `Eq.`, `Sec.` abbreviations followed by text are allowed, sentence periods anywhere in visible text are rejected

Optional `color` is one of `black`, `blue`, `green`, `gray`, `orange`

| Type | Required fields | Optional fields besides color |
|---|---|---|
| text | x, y, text, size | width |
| line | x1, y1, x2, y2 | width |
| polyline | points | width, closed |
| rect | x, y, w, h | width, dash |
| resource | id, x, y, size | anchor, angle, allow_excluded |
| arrow | x1, y1, x2, y2 | head_size, width |
| support | kind, x, y | size, variant |
| dimension | x1, y1, x2, y2 | tick_size, width, extension |
| udl | x1, x2, y, height, count | head_size, width |
| parabola | x1, x2, y, span, load, scale | width |
| shear | x1, x2, y, span, load, scale | width |
| strain | x, y_top, scale_y, h, d, c, eps_c, scale_eps | width |
| bar_dot | x, y, diameter | variant |
| hoop_section | x, y, b, h, cover, d_st, scale | none |
| stress_triangle | x, y_top, c, scale_y, extent | width |
| stress_block | x, y_top, a, scale_y, extent | width |

`resource` anchors are `origin`, `center`, or a named registry anchor. `angle` rotates counterclockwise in PDF coordinates, verify direction semantics after rotation. `allow_excluded` is for deliberate specimen audits, not default output

`support.kind` is `pin` or `roller`, variant 1–3. `arrow` uses a procedural shaft and uniformly rotated/scaled observed head. `dimension` uses a calculated shaft plus observed ticks, `extension` is the half-length of a perpendicular extension line at each endpoint

`udl.y` is the arrow-tip elevation, the load line is at `y+height`; `count` is 2–100 and includes both endpoints

`parabola` and `shear` map physical span to `[x1,x2]`, use consistent load/span units, and `scale` is page points per corresponding moment or shear unit. The functions are `M=w*x*(L-x)/2` and `V=w*(L/2-x)`

`strain.y_top` is the compression face, depths are downward. `scale_y` is points per depth unit and `scale_eps` is points per unit strain. Compression offset is left of the axis, tension right. `h`, `d`, and `c` must satisfy `0<c<d<=h`

`bar_dot.diameter` sets the observed contour width, preserves its slight natural departure from a circular outline; the physical calculation must still use the specified bar diameter. `hoop_section.x,y` is the concrete lower-left corner and the operation draws the physical hoop thickness centered on its calculated centerline. Draw the concrete boundary separately

`stress_triangle` and `stress_block` extend left of their `x` axis from `y_top`; use the applicable depth and vertical scale. They do not calculate a concrete design or choose material inputs

All visible wording must be explicit `text` operations. No operation generates hidden headings or labels. To add an operation, use a workspace adapter copy, extend its strict schema and text inventory, and test actual output

## Preflight and rendering

The installed character preflight does not accept custom diagram operations. Validate the complete document through the adapter and export its exhaustive visible-text inventory, then run the unchanged skill preflight on that inventory

```sh
python3 <skill-root>/scripts/diagram_adapter.py --document <layout.json> --text-output <visible.txt>
python3 <skill-root>/scripts/preflight.py --text-file <visible.txt> --title "Structural Diagram Examples" --seed 414
python3 <skill-root>/scripts/diagram_adapter.py --document <layout.json> --output <new.pdf> --report <internal-report.json>
```

Use the actual document title in preflight. Require no missing characters or parse errors. Inspect approximation-only coverage. The adapter refuses existing destinations, checks contour normalization and layout/page bounds, uses deterministic vector output, and removes PDF Info metadata. Inspect final pages and crops independently for diagram/text collisions and engineering correctness; its schema does not prove an assignment answer

Preserve hashes and use the same inputs/seed for repeatability checks. Every final page must be rendered and inspected, not just a contact sheet

## Source rebuild

```sh
python3 <skill-root>/scripts/extract_diagram_resources.py --source <skill-root>/assets/diagrams/v1/sources/structural-diagram-example.pdf --output <inventory.json>
python3 <skill-root>/scripts/build_diagram_resources.py --inventory <inventory.json> --manifest <skill-root>/assets/diagrams/v1/selection-manifest.json --output <candidate-library.json>
```

Rebuild twice and compare hashes before replacing the registry. Preserve the source, complete contours, opposite hoop winding, grouping, anchors, quality flags, and exclusions. Adding drawing resources does not require character-model rebuilding

## Submission wording

Follow the current assignment/project preference. For this user's Concrete Structures submissions, show necessary mathematics, diagram labels, requested results, concise conclusions, and result-changing assumptions once beside the calculation

Keep routine verification, source reconciliation, scope reminders, repeated explanations, production details, and unfinished-status prose in internal records. Do not print routine labels such as “shear design requested”, “concrete below NA omitted”, “cracking onset”, or reminders that an unrequested design remains separate. Put C/T, M_cr, actual section geometry, and coefficient equations directly where needed

Do not conceal a material assumption, failed check, or missing input that changes the answer. Keep its compact mathematical check or conclusion and mention unresolved consequences in the chat handoff. Removing routine prose does not establish an incomplete design as complete

The adapter screens the listed rejected wording and punctuation as an aid, not a substitute for semantic review. Use no question marks, semicolons, or sentence-ending periods on submission pages; decimals and abbreviations remain allowed. First-page identification only, no implicit recurring headers or page numbers. Local project preferences do not update cloud memory
