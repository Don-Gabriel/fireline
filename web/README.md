# Fireline interface

The front end of the fire desk: Next.js, TypeScript and Tailwind, built to static files in `out/`
and served by the Python server (`fireline/server.py`). Nothing is loaded from the internet at run time;
the fonts (Archivo, Newsreader) are bundled. The one exception is optional: the Rewrite and In Tamil buttons
on the order sheet ask the Python server to call a hosted model, and do nothing without a key and a connection.

## Run it

From the repository root, with no Node needed:

```
.venv\Scripts\python -m uvicorn fireline.server:app --port 8000
```

Then open http://localhost:8000.

## Change it

```
cd web
npm install
npm run dev        # http://localhost:3000, talks to the Python server on port 8000
npm run build      # rewrites out/
```

## Where things are

```
src/app/globals.css          design tokens (colours, type roles); no raw colours elsewhere except map drawing
src/lib/api.ts               types and calls for the local API
src/lib/mapdraw.ts           the map sheet: terrain, contours, fire, units, on a canvas
src/components/incident-view the duty desk: mark a fire, enter weather and units, get an order sheet
src/components/response-view one fire under three responses, with the shared clock
src/components/timeline      area burned over time, play and scrub
src/components/ledger        end-of-fire table and the written dispatch
src/components/region-view   regional fire-risk map and its validation
src/components/evidence-view scorecards, intervals, data quality
src/components/ui            shadcn/ui components
```