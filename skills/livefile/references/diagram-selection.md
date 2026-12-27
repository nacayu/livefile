# Diagram selection and generation

Use this when the user asks to write a document, draw a technical figure, or
publish material to Livefile and the content would benefit from a visual.

## Separate the four decisions

1. **Document structure:** use `document-archetypes.md` to choose the reader's
   primary job. Do not turn an experiment report into a poster or make a diagram
   replace evidence.
2. **Diagram semantics:** decide what relationship the reader must understand.
3. **Authoring engine:** use Mermaid for text-first, frequently changing
   relationships; use the SVG templates for exact spatial layout and dense
   content. Prefer a table for exact comparisons.
4. **Delivery:** preview and inspect first. Publishing is a separate authorized
   action; selecting or generating a template never implies publication.

## Inputs to establish before drawing

- Audience and the reader's question.
- Facts, source, date and evidence status. Never promote template numbers to
  measurements.
- Named entities, their relationships and what must remain visible.
- Density: nodes, levels, participants, loops and necessary annotations.
- Whether the source changes often and who maintains it.

If a missing input changes the semantics, ask. If only optional visual detail
is missing, use a neutral placeholder labelled as such.

## Selection order

| Reader needs to understand | First choice | Escalate when |
|---|---|---|
| Ordered steps or a small condition | `flow-simple` Mermaid | Branches or feedback need `flow-branches` |
| Who calls whom and in which order | `sequence-compact` Mermaid | Many participants/barriers need `sequence-swimlane` SVG |
| Lifecycle, retry and recovery | `state-recovery` Mermaid | Recovery guards need `state-machine-detailed` SVG |
| Dependencies across dated work | `gantt-dependencies` Mermaid | Exact dependencies/exit conditions need `roadmap-detailed` |
| One measure across a few groups | `bar-comparison` Mermaid | Use `bar-errors` for error bars or a filterable legend |
| Ordered trends with a baseline or confidence band | `line-band` lf-chart | State interval meaning and avoid connecting unordered groups |
| Grouped bars with error bars | `bar-errors` lf-chart | Report denominators and missing data in a table |
| Quantities flowing and splitting | `sankey-flow` Mermaid | Exact widths/losses need `data-sankey` SVG |
| Multiple responsibility planes | `architecture-planes` SVG | More than four planes: split the view |
| Sampling, scoring, update and feedback | `learning-loop` SVG | Multiple independent loops: separate figures |
| Tensor dimensions and mask changes | `tensor-lineage` SVG | More than five stages: split the lineage |
| Branching decisions and explicit exits | `decision-tree` SVG | More than six levels: split into subtrees |
| Model performance across slices | `evaluation-matrix` SVG | Exact statistics also require a semantic table |
| Concepts organized by responsibility | `concept-map` SVG | Strict ordering requires a flowchart |
| Keys, cardinality and evidence lineage | `er-lineage` SVG | Physical schema needs a separate table |
| Impact versus cost | `priority-quadrant` SVG | Positions require a stated scoring method |
| Exact values or status comparison | Semantic table | A visual is optional, not required |

The full index with source paths and input requirements is
`assets/diagrams/catalog.yml`. The visual reference is
`docs/gallery/complex-diagram-gallery.html`.

## Markdown plans and reports

For CSV/JSON data, use `scripts/chart.py` and follow [data-charts.md](data-charts.md). The repository example `examples/chart-workshop.md` joins two charts to one review section and includes an interactive Mermaid schedule.

See `examples/release-plan.md` in the Livefile repository for a worked example. Copy a selected template into a Mermaid fence with its diagram-local configuration. Replace the example data, accessible title and caption. Leave out charts that repeat the same point.

- For a schedule, state the calendar convention. Use task IDs and `after` for relative dates. A join such as `after search notes` must wait for both branches. Change one duration in a temporary copy and check that the milestone moves as expected. Recheck handwritten dates separately.
- For bars, start at zero and state the unit and denominator. The template emphasizes the last observation. Change or remove that emphasis if a different category matters. Preserve the numbers in a table, optionally under a disclosure.
- Check the actual reader at desktop and phone widths. Inspect the first and last tick, milestone labels, dark mode contrast and local scrolling. A successful CLI render alone cannot catch overlapping dates.

## Generate the three structured SVG templates

Read `svg-authoring.md` before writing a specification. Use the skill's own
Python interpreter so its PyYAML dependency stays in the repository venv.

```bash
$REPO/.venv/bin/python \
  $REPO/skills/livefile/scripts/diagram_templates.py list
$REPO/.venv/bin/python \
  $REPO/skills/livefile/scripts/diagram_templates.py \
  render /absolute/path/spec.yml --output /absolute/path/figure.html \
  --marker my-figure
$REPO/.venv/bin/python \
  $REPO/skills/livefile/scripts/diagram_templates.py \
  check /absolute/path/figure.html
```

- `architecture`: two to four planes, at most twelve nodes, explicit edges.
- `learning-loop`: four or five ordered stages and one feedback edge.
- `tensor-lineage`: three to five stages, two to four named dimensions.
- All generated fragments carry an accessible figure, title/description,
  evidence status, reading guidance and a limitation.
- Validation errors return exit code 2 and do not create the requested output.
  Fix the specification, not the generated coordinates.
- Give every generated instance a unique `--marker`. To update a figure in an
  existing HTML source, keep its marker and use `--into /absolute/source.html`;
  the tool replaces only that marked container. The agent still runs the anchor
  guard before replacing an existing commented source.

For the other nine SVG types, copy the listed source template into the new
source document, preserve its CSS contract, replace every illustrative value,
and give every SVG a unique ID namespace. These are handcrafted layouts; an
agent must inspect the result rather than assuming text replacement is safe.

## Compose into a document

A figure is a section-level aid, not the only source of the fact.

1. Write the section's conclusion in prose.
2. Insert the chosen figure near that conclusion.
3. Give the figure a reading cue and an explicit limitation.
4. Keep exact values, versions and failure details in prose or tables.
5. If a generated fragment includes its own scoped styles, retain them with the
   figure. Do not concatenate multiple copies of the same global style block;
   extract it once into the document's shared CSS.
6. Use unique anchors, IDs and marker references across the document.

A typical diagnostic report might combine one architecture figure, one data
flow, one compact reward flow and an evaluation table. Do not force all figures
into the same engine.

## Verify before publishing

- Run the generator's `check` for generated SVG fragments.
- Run `scripts/chart.py check` with the repository Python for Markdown containing `lf-chart`.
- Run `lf mermaid-check` on Markdown containing Mermaid.
- Render through the actual Livefile `server.html_for` and verify that SVGs
  survive the sanitizer, IDs resolve and no source fallback appears.
- In a real browser inspect desktop and a 390px viewport. Check font sizes,
  connector crossings, clipping, figure proportions and local scrolling. Do not
  shrink body copy to make an oversized figure fit.
- Check the evidence label and all numbers against the source ledger.
- For an existing commented document, run the anchor guard before writing back.
- Publish only after the user has authorized that action and the target.
