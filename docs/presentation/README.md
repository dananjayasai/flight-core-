# Engineering overview deck and data workbook

- `FlightCore_Engineering_Overview.pptx`: a 16-slide deck for engineers on how FlightCore works, what it is built on, and its strengths and limits. Speaker notes carry the detail.
- `FlightCore_Data.xlsx`: the tables behind the deck. Sheets: features, tech stack, every Python module, the viewer's C++ modules, every check with its latest result, the radar, RCS, EO/IR and SUT presets, and a sample PDW list.

The "Sample PDW" sheet uses exactly the columns Jaitra RF Studio imports (TOA (us), Frequency (MHz), PW (us), Amp (dBm)). It is made by FlightCore's own `fgcore/pdw_export.py` maths for a Fire-control radar and a 10 s inbound pass. RF Studio's `pdw_import.import_file(path, sheet="Sample PDW")` reads it with no warnings.

## Rebuilding

Run these from the repo root, on a development PC only:

1. `python docs/presentation/gather.py . [suite_results.txt]`. This writes `facts.json` (line counts, checks, presets). The optional results file holds one `check_name: last line` per check.
2. `python docs/presentation/build_xlsx.py . FlightCore_Data.xlsx`
3. `node docs/presentation/build_deck.js FlightCore_Engineering_Overview.pptx`. This needs pptxgenjs installed with npm in that folder, and the pptx skill's `apply_theme.js`, whose path is at the top of the script.

`content.json` holds the hand-written feature and tech-stack rows used by both outputs.
