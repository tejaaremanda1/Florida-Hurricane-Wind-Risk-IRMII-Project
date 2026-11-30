# IRMII Project: Florida Hurricane Catastrophe Model

A layered Florida hurricane catastrophe model looking at how tropical cyclone wind damages insured buildings. It runs statewide on Florida DOR parcel data and HURDAT2 storm tracks. Later phases will add the insurance market side (Citizens Property Insurance, FHCF, FIGA, NFIP). The research goal is to model Citizens' residual market dynamically, meaning how loss history moves policyholders into and out of Citizens year over year, building on the static treatment in Meiler et al., *"Stress Testing Insurance Market Stability Under Climate Risk."*

## Pipeline

| Layer | Script | What it does | Output |
|---|---|---|---|
| 1–2 | `Hurricane Tracks Visual_Layer 1_2.py` | 46 Florida-relevant storms from HURDAT2, interactive track map colored by Saffir-Simpson category | `Hurricane Tracks Visual.html` |
| — | `Data/restructure_hurricane_data.py` | Parses raw HURDAT2 into one row per observation | `Data/Hurricane Data Restructured.csv` |
| 3 | `Footprint and Parcel Intersection_Layer_3.py` | Florida DOR parcels statewide (all 67 counties) with improved value > 0, one point inside each parcel as the building location | `Data/swfl_buildings.csv` (8,662,818 parcels, $3.32T building value) |
| 4 | `Wind Speed Attachment_Layer_4.py` | Interpolates one storm's track to 1-hour steps and finds the peak wind each parcel sees, using a piecewise-linear radial profile built from the HURDAT2 wind radii | `Data/parcel_wind_exposure_<STORM>.csv` |
| 5 | `Loss Calculation_Layer_5.py` | Applies the Emanuel (2011) damage curve to each parcel's peak wind and multiplies by building value | `Data/parcel_losses_<STORM>.csv`, `Data/county_loss_summary_<STORM>.csv` |

Layer 3 uses `representative_point()` instead of the centroid so every point is guaranteed to fall inside its own parcel, and it merges parcels that are split across several geometry rows so their value isn't counted more than once.

Layer 4 has been run for Charley, Frances, Irma and Michael. Layer 5 currently uses Emanuel's published parameters (no damage below 50 kt, 50% damage at 150 kt) for every parcel. For Charley that gives about $11.8B in wind loss, against a real Florida all-peril loss of about $14.6B.

## Setup

```bash
python3.11 -m venv env
env/bin/pip install -r requirements.txt
env/bin/python "Wind Speed Attachment_Layer_4.py"   # example
```

GDAL needs to be installed on the system first (on a Mac, `brew install gdal`).

## Data

Included in the repo:
- `Data/HURDAT OG DATA.csv`: raw NOAA HURDAT2 Atlantic best-track data
- `Data/Hurricane Data Restructured.csv`: parsed version (388 storms)
- `Data/county_loss_summary_CHARLEY.csv`: Layer 5 county results for Charley

Not included (GitHub file-size limits; regenerable or public downloads):
- `Data/CADASTRAL_DOR.gdb`: Florida DOR statewide cadastral parcels (about 10 GB; [Florida DOR / FGIO](https://floridagio.gov/)). Only needed to re-run Layer 3.
- `Data/swfl_buildings.csv`: Layer 3 output (about 530 MB). Re-run Layer 3 to rebuild it.
- `Data/parcel_wind_exposure_<STORM>.csv` and `Data/parcel_losses_<STORM>.csv`: Layer 4 and 5 outputs (about 570 to 660 MB each). Re-run Layers 4 and 5 to rebuild them.

## Model notes and known limitations

- Wind only. No storm surge or rainfall flooding, so storms with heavy surge losses (Ian, for example) aren't a fair comparison.
- The damage curve isn't tailored to buildings yet. Every parcel gets the same curve no matter how it was built. The next step is to use Hazus-fitted values by building class, using year built as a rough stand-in for building code era.
- The damage curve is applied straight to HURDAT2's 1-minute sustained wind. There's no conversion to gusts and no reduction for wind over land.
- Symmetric wind field. The quadrant wind radii are averaged and there's no adjustment for the storm's forward speed. Wilma was dropped for this reason, since the circular field put Cat 2 winds over nearly all of southeast Florida.
- Losses use today's building values, so older storms aren't a like-for-like comparison with their real losses.
- One point and one value per legal parcel, so a parcel with several buildings still counts as one point.
- HURDAT2 `-999` values are treated as missing and interpolated through, never as zeros.

## Reference

Meiler et al., "Stress Testing Insurance Market Stability Under Climate Risk". Code: doi:10.5281/zenodo.19361128

Emanuel, K. (2011). Global Warming Effects on U.S. Hurricane Damage. *Weather, Climate, and Society* 3(4), 261–268.
