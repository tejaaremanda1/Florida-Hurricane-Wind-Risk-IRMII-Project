# IRMII Project — Florida Hurricane Catastrophe Model

A layered Florida hurricane catastrophe model studying how tropical-cyclone wind damages insured buildings, prototyped on **Hurricane Ian (2022)** over Lee, Charlotte, and Collier counties. Future phases add insurance-market dynamics (Citizens Property Insurance, FHCF, FIGA, NFIP), with the research goal of modeling Citizens' residual market *dynamically* — how loss history drives policyholder flows year over year — extending the static treatment in Meiler et al., *"Stress Testing Insurance Market Stability Under Climate Risk."*

## Interactive wind field demo

**[▶ Open the live visual](https://tejaaremanda1.github.io/Florida-Hurricane-Wind-Risk-IRMII-Project/)** — click any dot on Ian's track to see the wind field sweep across SW Florida; toggle between per-building wind speed and damage fraction.

The live version is lightly downsampled to fit GitHub Pages (every 8th building, track from Sep 25; built from `Wind Field Visual.py` with `BLDG_STEP = 8`). The full-resolution file (every 5th building, full Gulf crossing, ~120 MB) is attached to [Releases](https://github.com/tejaaremanda1/Florida-Hurricane-Wind-Risk-IRMII-Project/releases) — download and open in a browser.

## Pipeline

| Layer | Script | What it does | Output |
|---|---|---|---|
| 1–2 | `Layer 1_2_Hurricane Tracks Visual.py` | 46 Florida-relevant storms from HURDAT2, interactive 3-panel track map | `Hurricane Tracks Visual.html` |
| — | `Data/restructure_hurricane_data.py` | Parses raw HURDAT2 into one row per observation | `Data/Hurricane Data Restructured.csv` |
| 3 | `Layer 3_Footprint and Parcel Intersection.py` | Florida DOR parcels for Lee/Charlotte/Collier with improved value > 0; parcel centroid = building location | `Data/swfl_buildings.csv` (830,156 buildings) |
| 4–5 | `Layer 4_5_Wind Vulnerability.py` | Interpolates Ian's track to 1-hour steps, computes each building's peak wind from a piecewise-linear radial profile, applies an Emanuel (2011) vulnerability function by construction class × improvement quality | `Data/swfl_ian_damage.csv` |
| viz | `Wind Field Visual.py` | Interactive map: click any track point to see the wind field, wind radii rings, and per-building damage | `Wind Field Visual.html` |

`wind_model.py` holds the shared math (haversine, radial wind profile) so the damage layer and the visualization never drift apart.

## Setup

```bash
python3.11 -m venv env
env/bin/pip install -r requirements.txt
env/bin/python "Layer 4_5_Wind Vulnerability.py"   # example
```

## Data

Included in the repo:
- `Data/HURDAT OG DATA.csv` — raw NOAA HURDAT2 Atlantic best-track data
- `Data/Hurricane Data Restructured.csv` — parsed version (388 storms)
- `Data/swfl_buildings.csv` — Layer 3 output (building locations + values + vulnerability attributes)
- `Data/swfl_ian_damage.csv` — Layer 4/5 output (peak wind + damage per building)

Not included (GitHub file-size limits; regenerable or public downloads):
- `Data/CADASTRAL_DOR.gdb` — Florida DOR statewide cadastral parcels (multi-GB; [Florida DOR / FGIO](https://floridagio.gov/)) — only needed to re-run Layer 3
- `Data/Florida.geojson` — Microsoft building footprints (2.16 GB; no longer used by the pipeline)
- `Data/geo_backgrounds.json` — basemap cache; `Wind Field Visual.py` re-downloads it automatically
- `Wind Field Visual.html` — ~126 MB; regenerate by running `Wind Field Visual.py`

## Model notes and known limitations

- **Wind only** — no storm surge or rainfall flooding. Ian's actual losses in coastal Lee County were surge-dominated, so totals here are not comparable to reported total-loss figures.
- **Vulnerability parameters are author estimates** (`V_thresh`/`V_half` by construction class and improvement quality) — not yet calibrated against claims data.
- **Peak-wind damage model** — the vulnerability function is applied once at the highest wind each building experiences; no duration/cumulative effect.
- **Symmetric wind field** — quadrant wind radii are averaged; no translation-speed asymmetry.
- HURDAT2 `-999` values are treated as missing (NaN) and interpolated through, never as zeros.

## Reference

Meiler et al., "Stress Testing Insurance Market Stability Under Climate Risk" — code: doi:10.5281/zenodo.19361128
