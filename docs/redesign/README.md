# Interface redesign

A redesign of every Fireline screen on the branch `claude/fireline-ui-redesign-b39fe1`. The simulator, the planner, the
risk model, the benchmark results and the local API are unchanged. `*-desktop.jpg` and `*-phone.jpg` in this folder show
each screen before and after, at 1366 × 768 and 390 × 844, with the same example fire.

## The idea

A survey desk: settings on the left, a measured map in the middle, the order on the right. The top edge of the order says
what kind of order it is, on every screen and on paper:

| Edge | Meaning |
|---|---|
| dashed blue | proposed, not in force |
| solid dark | in force |
| grey | past, or the incident is closed |

## Design system

Tokens are at the top of `web/src/app/globals.css`. `fireline/exports.py` and `web/src/lib/mapdraw.ts` repeat the drawing
colours, and `tests/test_interface.py` fails if they drift apart.

- **Colour.** Navy for the bar and main actions, slate for settings, white for the order only. Blue is always minimum cut
  or a planned line, orange-brown always nearest flame, grey hatching always no response. Fire colours appear only on fire.
- **Type.** Archivo for the interface, Newsreader for written dispatches. Both are bundled. Sizes and line heights are in
  `rem`, so they follow the reader's text size.
- **Shared parts.** `desk.tsx` (loading and empty states, notices, folds, choices, unit marks, outcome bars, legend),
  `masthead.tsx` (navigation and the data-status line), `ui/popover.tsx` (secondary settings).
- **Layout.** Three columns from 1280 px, two from 960 px, one below. From 2200 px the map and columns grow.
- **Motion.** Playback and small answers to an action. With reduced motion, nothing runs by itself.

## Behaviour that changed

- Eight navigation tabs became six entries; Outlook and Experiments open small menus.
- An order in force always shows its line on the map. Before, cells the run never got to build were missing.
- Enter in the latitude and longitude fields goes to that position. Before, it planned the old fire again.
- With no crews and no helicopters, the desk says a response needs at least one unit. Before, it showed a server error. The
  planner itself still fails on that input (`fireline/mincut.py`, `plan`), as it did before.
- Loading screens hold the space the content will take.

## Checks

| Check | Result |
|---|---|
| Python tests | 392 existing and 31 new interface tests pass |
| Engine and data responses, old against new build | 12 of 12 identical, apart from timings |
| Map clicks against known cells, three screen sizes | 15 of 15 correct |
| Offline journey (`scripts/demo_capture.py`) | complete, 96 comparison steps, no page errors |
| axe on all views (two sizes), demo, phone pages, report | no violations |
| Sideways scrolling, 320 to 2560 px, 200 % zoom and text | none |
| Layout shift while loading, 4× slower processor | 0.058 before, 0.006 after |
| Largest paint, same conditions | 1.51 s before, 1.64 s after |
| Scripts and styles, compressed | 336 kB before, 349 kB after |

Not checked: people new to the tool, a screen reader, a real phone, a Tamil reader, a paper printer, browsers other than
Chrome.
