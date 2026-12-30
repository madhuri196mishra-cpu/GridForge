# WB-32 — SLD equipment symbol rail proportions

Date: 2026-12-30  
Canonical PR #2022 head immediately before branch creation: `9abbd6758bec87f226b05f1987cc232094c8b6ff`  
Scope: ToolShelf icon target dimensions only.

## Finding

The canonical equipment icon adapter renders SymbolDefinition artwork into a 72×52 logical-pixel canvas while preserving aspect ratio and engineering text primitives. ToolShelf then requested those icons in a square 22×22 target. This unnecessarily compressed the horizontal symbol profile and reduced the visual footprint of common electrical equipment in the compact rail.

## Correction

- Changed the ToolShelf icon target to 28×20 DIP, closely matching the canonical 72:52 symbol-artwork aspect ratio.
- Kept the existing canonical ToolIconAdapter → PaletteSymbolAdapter → SymbolRegistry path.
- Preserved generic interaction glyph resolution, symbol IDs, definitions, terminal anchors, tool ordering, mode/enablement and UIActionRouter activation.
- Did not introduce substitute or guessed symbols.

## Standards and acceptance boundary

The built-in catalogue explicitly marks IEC candidate entries as in-review and other provisional entries as unreviewed. This change does not certify IEC 60617 or ANSI/IEEE compliance. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, screenshot comparison, standards-conformance or engineering acceptance checks were run. Review icon legibility and palette density in the target GUI before claiming visual parity.
