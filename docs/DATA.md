# Fireline data sheet

## Participant release update, 21 December

The synthetic bonus mission has a separate [development and evaluation procedure](BLACKOUT.md). Its brief permits development on CAL01. Only this new estimator learns from CAL01. It uses neither blind scenario for fitting. The original Fireline models remain frozen. The [reference experiment](ORGANISERS_TEST.md) uses the supplied static grid, weather and fleet with that freeze. Main challenge labels and blind outcomes are unavailable.

The project combines public elevation, land cover, weather, road maps and satellite heat reports.
The team derived the fuel layers, risk features, simulation cases and briefing examples. Recorded
detections provide labels for the risk model. The suppression results come from simulated responses.

## Geographic and time coverage

The [archive filter](../fireline/region.py) spans 11.20°–11.90° N and 76.30°–76.95° E. The
projected rectangle covers the Nilgiris and neighbouring parts of Kerala and Karnataka.
Its edges follow the grid, so it extends slightly beyond the filter. It is not an administrative
boundary. Locations use WGS 84 latitude and longitude. Grids use WGS 84 / UTM zone 43N
(EPSG 32643), with row zero at the north and columns increasing eastward.

| Stored product | Coverage | What a record represents |
|---|---|---|
| [Regional layers](../data/real/region_layers.npz) | 79 × 72 cells of 1 km | Mean elevation, relief, slope, sun exposure and eight land-cover shares |
| [District raster](../data/real/district_100m.npz) and [places](../data/real/district_places.json) | 790 × 720 cells of 100 m | Terrain, percent cover, roads, water, streams and place locations |
| Four `*_terrain.npz` files in [data/real](../data/real) | Masinagudi, Ooty, Coonoor and Mukurthi | One 64 × 64 sheet per site, 100 m cells |
| Four `*_weather.csv` files and matching JSON metadata | January–April, 2017–2024 | 23,088 hourly records per site in India Standard Time |
| [MODIS](../data/real/fires_modis.csv) and [VIIRS](../data/real/fires_viirs.csv) | 2017–2024, all months | One satellite detection with acquisition date and time, position, sensor and confidence |

The historical weather columns are temperature (°C) and humidity (%) at 2 m, 10 m wind speed
and gusts (m/s), wind direction (degrees from north) and precipitation (mm). The weather tables
are gridded archive estimates. Each point's metadata includes its model-grid coordinates and
height, which can differ from the requested location.

## Sources, permissions and credit

| Source | Project use and terms |
|---|---|
| [Copernicus DEM GLO-30 on AWS](https://registry.opendata.aws/copernicus-dem/) | Public 30 m digital surface model. The [Copernicus licence and citation guidance](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) covers use and attribution of adapted elevation data. The surface can include trees and buildings. |
| [ESA WorldCover 2021 v200](https://esa-worldcover.org/en/data-access) | Class counts from 10 m pixels, distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [Zanaga et al., 2022](https://doi.org/10.5281/zenodo.7254221). |
| [Open-Meteo historical weather](https://open-meteo.com/en/docs/historical-weather-api) and [forecast](https://open-meteo.com/en/docs) | Weather data by Open-Meteo.com. Its [terms](https://open-meteo.com/en/terms) identify CC BY 4.0 and restrict the free API service to non-commercial use with usage limits. Fireline subsets hours, aggregates days and derives weather features. |
| [NASA FIRMS active fire](https://firms.modaps.eosdis.nasa.gov/active_fire/) | India country archives, MODIS at 1 km and Suomi NPP VIIRS at 375 m. Credit NASA's Fire Information for Resource Management System, part of ESDIS. [NASA's FIRMS data-use guidance](https://forum.earthdata.nasa.gov/viewtopic.php?t=8408) describes open access and product-specific citation requirements. Optional recent NOAA-20 VIIRS reports use the [FIRMS area API](https://firms.modaps.eosdis.nasa.gov/api/area/) or a locally supplied CSV. |
| [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) | Roads, water features and places via Overpass. OpenStreetMap and the derived map layers from this source are available under the [Open Database Licence 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Retain attribution and the applicable share-alike terms. |

Elevation was produced using [Copernicus WorldDEM-30](https://doi.org/10.5270/ESA-c5d3d65),
© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018. The European Union and
ESA provided the data under COPERNICUS. All rights reserved.

© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by
ESA WorldCover consortium.

Project notes describe ERA5 reanalysis through Open-Meteo. The [archive request](../scripts/fetch_real_data.py)
does not specify a model, and the saved metadata lacks a model identifier. Use the cached tables
and [recorded hashes](../data/model/FROZEN.json) for reproducibility. A fresh download can differ.

## Cleaning and derivation

**Terrain.** The [reference-sheet fetch](../scripts/fetch_real_data.py) reprojects elevation
and aggregates land classes to the cell size. The [regional fetch](../scripts/fetch_fire_records.py)
also derives relief and slope. Counts cover trees, shrubland, grassland, crops, buildings, bare
ground, permanent water and wetlands. The [mapping](../fireline/realdata.py) uses weighted shares
to set fuel density and typical moisture. Unrepresented cover is treated as bare. A cell with at
least half water is impassable and fuel density below 0.12 cannot carry fire. The built-up
share weights loss. No field survey supplied these coefficients.

**Roads and places.** The [district fetch](../scripts/fetch_district_data.py) groups highway tags
into three movement classes. Of 18,003 mapped segments, 47 had unused tags. The raster records a
road or path in 11.7% of cells. A road changes the movement cost. A water polygon or stream is
a map overlay. The simulator derives its water barrier from WorldCover. The
[district audit](DISTRICT_DATA.md) checks class totals, elevations and agreement with each
reference sheet, including small differences from separate reprojections.

**Weather.** The [cleaner](../fireline/dataquality.py) checks timestamps, duplicates, numerical
ranges, sudden jumps and gaps. The four historical tables passed those checks. The
[risk pipeline](../fireline/risk.py) requires at least 20 hourly records per day and enough
preceding days for rolling rain features. Its scored season runs from 31 January through 30 April.
Recorded-weather simulations sample contiguous dry-season windows from the nearest reference
point. The model uses a moisture proxy based on temperature, humidity and rain.

**Detections.** The [MODIS](../data/real/fires_modis.json) and [VIIRS](../data/real/fires_viirs.json)
manifests list the yearly URLs, source row counts and retained rows. The risk pipeline keeps presumed
vegetation fires, MODIS confidence of at least 30 and nominal or high VIIRS confidence.

| Sensor | Regional rows | Excluded for low confidence | Retained |
|---|---:|---:|---:|
| MODIS | 634 | 33 | 601 |
| VIIRS | 3,358 | 379 | 2,979 |
| Total | 3,992 | 412 | 3,580 |

The two sensors together yield 2,183 distinct pairs of 1 km cell and archive acquisition date
before the seasonal restriction. This label uses the FIRMS date as supplied. Weather days use
local time, so detections near midnight can fall on a different local date. The separate
[growth analysis](../fireline/growth.py) parses UTC timestamps and adds 5 h 30 min for the local
weather lookup. It uses VIIRS alone. Multiple cells and days can belong to one fire.

**Quality controls.** The [data-quality report](DATA_QUALITY.md) covers 11 input tables or layers.
In a separate damaged copy, 1,889 planted faults included gaps, spikes, bad values and duplicate
rows. Cleaning restored time order and the original row count. No missing values remained in
the tested fields. Interpolation left root mean square errors of 0.385 °C, 0.523 humidity
percentage points and 0.054 m/s. Repair does not recover the exact original observations.

## Data made by the team

| Product | Contents and origin |
|---|---|
| [Risk model inputs](../fireline/risk.py) | A row per 1 km cell-day, 29 weather, terrain and fire-history inputs and a binary detection label. The [model card](MODEL_CARD.md) explains the splits. |
| [Response scorecards](../data/results/evidence.json) | Matched simulations. The [district](../data/results/district.json), [coordination](../data/results/coordination.json) and [robustness](../data/results/robust.json) records describe separate experiments. |
| [Template briefings](../data/briefings.csv) | 2,513 distinct prompts from 360 generated scenarios. Each row holds scenario, minute, structured prompt and template completion. The [generator](../scripts/make_briefing_dataset.py) uses synthetic terrain and removes duplicate prompts. |
| [Teacher briefings](../data/briefings_teacher.csv) | 1,200 responses from the hosted `gemma-4-31b-it` teacher via Adaption. The [collector](../scripts/make_teacher_dataset.py) uses simulator prompts, retains answers passing the number check and records model, seconds and credits. These examples are synthetic. |

The briefing files support language experiments. They contain no operational incident reports.
The repository does not specify a separate reuse licence for the generated briefings. Check
the applicable model and service terms before redistributing them. See [disclosure](DISCLOSURE.md).

## Local and optional data

- [Weather refresh](../fireline/live.py) requests 16 points, three forecast days and 30 past days.
  It validates the response before replacing the local cache. The [test fixture](../tests/data/open_meteo_forecast.json)
  contains four points. The [bulletin](RISK_MODEL.md) labels stale data or a historical replay.
- [Recent heat reports](../fireline/detections.py) are filtered to the district and preceding
  24 hours and deduplicated by time and coordinates. Confidence remains visible, including low
  confidence. These reports never start an incident automatically or enter model training.
- Local forecasts and recent detections live under `data/live/` by default. The roster, incident
  history and orders live in a local SQLite database. Neither cache nor operational records belong
  in the public training set. Review exports for personal or sensitive location data.
- The [organisers' test protocol](TEST_PROTOCOL.md) separates external evaluation files from all
  training and selection. These public-data results make no claim about performance on those files.
