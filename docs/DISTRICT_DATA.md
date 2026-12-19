# The district at 100 m: what was fetched and what the checks found

Written by `scripts/fetch_district_data.py` on 2026-12-20 03:29 +0530. Nothing here is typed by hand.

## What it is

The Nilgiris district and the country around it, 790 by 720 cells of 100 m (79 km north to south, 72 km east to west), on the same grid as the four sheets and the 1 km risk map. The rectangle also takes in parts of Wayanad and Nilambur in Kerala and Bandipur in Karnataka. With it a fire can be
planned anywhere in the rectangle, not only on four sheets.

| Layer | Source | Licence |
|---|---|---|
| Elevation | Copernicus DEM GLO-30, averaged from 30 m to 100 m | free to use with attribution |
| Land-cover share per cell, eight classes | ESA WorldCover 2021 v200, counted from 10 m pixels | CC BY 4.0 |
| Road class, water bodies, streams, named places | OpenStreetMap through the Overpass API | ODbL, © OpenStreetMap contributors |

## Size

- Kept in the repository: `data/real/district_100m.npz` 2.8 MB and `data/real/district_places.json` 47 KB.
- OpenStreetMap answer as received: 27.0 MB (kept outside git in `data/raw/osm/`).
- This machine received about 54 MB in total while the fetch ran (every program counted).

## Checks

### district elevation, metres

Rows in: 568,800. Rows out: 568,800. Problems found: 0.

All checks passed.

- Highest cell 2629 m, lowest 22 m. Doddabetta, the highest peak, is 2,637 m; a 100 m cell average sits a little below a summit.
- Cells whose land-cover shares add to more than 100 %: 0.
- Ground in classes we do not store (snow, mangrove, moss): 0.000 %.
- Against the 1 km layers the risk model uses: mean elevation difference 0.01 m.

The four sheets we already had, cut out of the new store and compared cell by cell. They are close and not
identical: the source images are re-projected in one piece here and in four small pieces there, and the
re-projection rounds slightly differently. The four sheets keep their own files, so no earlier result moves.

| Sheet | Elevation difference, m: mean | largest | Land-cover share difference: mean | largest |
|---|---|---|---|---|
| masinagudi | 0.02 | 0.31 | 0.0003 | 0.04 |
| ooty | 0.20 | 1.18 | 0.0003 | 0.04 |
| coonoor | 0.09 | 1.44 | 0.0003 | 0.04 |
| mukurthi | 0.31 | 2.51 | 0.0002 | 0.04 |

Land cover over the whole district:

| Class | Share of the district |
|---|---|
| tree cover | 59.5 % |
| shrubland | 0.5 % |
| grassland | 24.7 % |
| cropland | 13.4 % |
| built-up | 1.2 % |
| bare or sparse | 0.1 % |
| water | 0.5 % |
| wetland | 0.0 % |

## Roads, water and places

18,003 road and path segments read; 47 were of a kind we do not use (construction, proposed, platforms and the like).

| Road class | Length, km | Cells it touches |
|---|---|---|
| main road | 1,146 | 11,147 |
| minor road | 6,863 | 55,308 |
| track or path | 818 | 7,410 |

13.0 % of cells have a road or path of some kind.

Water: land cover marks 2,447 cells as mostly water; OpenStreetMap water bodies touch 7,139; 2,276 are in both. OpenStreetMap counts a cell if a water body touches it at all, so it marks more. Streams and rivers touch 17,208 cells.

Named places: 8 town, 386 village, 61 hamlet, 4 suburb, 5 locality. 21 have no name in the data. Towns that sit on built-up ground in the land-cover layer (a cross-check between two independent sources): 8 of 8.

## What it is not

- OpenStreetMap is drawn by volunteers. Forest tracks and hamlets are certainly missing in places, and we cannot say where.
- A road's class says nothing about its state in the dry season. Speeds on it are our assumption.
- Land cover is from 2021.
- Weather is still held for four places only. A fire elsewhere uses the nearest of them, which can be 30 km away.
