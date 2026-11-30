# Loads DOR parcel data and reduces each improved parcel to a single point (its centroid).
# Outputs one row per parcel with structure value + vulnerability attributes.

import geopandas as gpd
import pandas as pd
from pathlib import Path

# County scope. Set to a list of DOR CO_NO codes to limit the run (see history below
# and CLAUDE.md Key Parcel Columns for confirmed CO_NO -> county names); set to None
# to run statewide (all 67 counties).
#
# History:
#   Lee(46), Charlotte(18), Collier(21) — original 3.
#   Round 1 (Sept 2026): Hendry(36, borders Lee+Collier), Glades(32, borders
#     Lee+Charlotte), DeSoto(24, borders Charlotte+Glades), Broward(16, borders
#     Collier+Hendry).
#   Round 2 (Sept 2026): Palm Beach(60, borders Hendry+Glades+Broward), Miami-Dade
#     (23, borders Broward+Collier), Highlands(38, borders Glades+DeSoto), Sarasota
#     (68, borders Charlotte+DeSoto).
#   Statewide (Sept 2026): None — validate the spatial join is fully accurate at full
#     scale before scaling back down for efficiency once more model components (wind,
#     insurance layers) are added on top. Set back to a list, e.g. the 11-county list
#     above, to scope down again.
COUNTY_NOS = None

# DOR CO_NO -> county name, for all 67 counties. DOR does not number counties
# alphabetically or in any documented order, so this was built empirically (queried
# each CO_NO's most common PHY_CITY value against the real CADASTRAL_DOR data, then
# matched each set of cities to its county) rather than assumed. Names are spelled to
# match Citizens' county-name convention exactly (FL_Citizens_by_County.xlsx: all
# caps, "DESOTO" not "DeSoto", "ST JOHNS"/"ST LUCIE" not "SAINT ..."), so this column
# can be joined straight against that file with no further cleanup.
COUNTY_NAMES = {
    11: "ALACHUA", 12: "BAKER", 13: "BAY", 14: "BRADFORD", 15: "BREVARD",
    16: "BROWARD", 17: "CALHOUN", 18: "CHARLOTTE", 19: "CITRUS", 20: "CLAY",
    21: "COLLIER", 22: "COLUMBIA", 23: "MIAMI-DADE", 24: "DESOTO", 25: "DIXIE",
    26: "DUVAL", 27: "ESCAMBIA", 28: "FLAGLER", 29: "FRANKLIN", 30: "GADSDEN",
    31: "GILCHRIST", 32: "GLADES", 33: "GULF", 34: "HAMILTON", 35: "HARDEE",
    36: "HENDRY", 37: "HERNANDO", 38: "HIGHLANDS", 39: "HILLSBOROUGH", 40: "HOLMES",
    41: "INDIAN RIVER", 42: "JACKSON", 43: "JEFFERSON", 44: "LAFAYETTE", 45: "LAKE",
    46: "LEE", 47: "LEON", 48: "LEVY", 49: "LIBERTY", 50: "MADISON",
    51: "MANATEE", 52: "MARION", 53: "MARTIN", 54: "MONROE", 55: "NASSAU",
    56: "OKALOOSA", 57: "OKEECHOBEE", 58: "ORANGE", 59: "OSCEOLA", 60: "PALM BEACH",
    61: "PASCO", 62: "PINELLAS", 63: "POLK", 64: "PUTNAM", 65: "ST JOHNS",
    66: "ST LUCIE", 67: "SANTA ROSA", 68: "SARASOTA", 69: "SEMINOLE", 70: "SUMTER",
    71: "SUWANNEE", 72: "TAYLOR", 73: "UNION", 74: "VOLUSIA", 75: "WAKULLA",
    76: "WALTON", 77: "WASHINGTON",
}

BASE = Path(__file__).parent
PARCELS_GDB = BASE / "Data" / "CADASTRAL_DOR.gdb"
OUTPUT_CSV  = BASE / "Data" / "swfl_buildings.csv"


# load parcels
if COUNTY_NOS:
    where_clause = f"CO_NO IN ({','.join(map(str, COUNTY_NOS))})"
    print(f"Loading parcels for counties: {COUNTY_NOS} ...")
else:
    where_clause = None
    print("Loading parcels statewide (all counties) ...")
parcels = gpd.read_file(PARCELS_GDB, layer="CADASTRAL_DOR", where=where_clause)

parcels["JV"]      = pd.to_numeric(parcels["JV"],      errors="coerce").fillna(0)
parcels["LND_VAL"] = pd.to_numeric(parcels["LND_VAL"], errors="coerce").fillna(0)
parcels["improved_value"] = parcels["JV"] - parcels["LND_VAL"]

improved = parcels[parcels["improved_value"] > 0].copy()
print(f"  {len(improved):,} improved parcel records  |  ${improved['improved_value'].sum():,.0f} total value (before merging split parcels)")

keep_cols = ["geometry", "CO_NO", "PARCEL_ID", "improved_value", "DOR_UC", "IMP_QUAL"]
improved = improved[[c for c in keep_cols if c in improved.columns]]

# some PARCEL_IDs are split across multiple non-contiguous geometry rows (e.g. one tax
# account covering more than one separate piece of land), but every row for a given
# PARCEL_ID carries an identical copy of that parcel's full valuation — verified this
# against the real data: every attribute (JV/LND_VAL/improved_value/DOR_UC/IMP_QUAL)
# matches exactly across a PARCEL_ID's rows, only the geometry differs. Left
# as separate rows, each one recounts the full value again — inflated total improved
# value by ~9.5% ($33.5B) on this data. Merge each parcel's pieces into one row (union
# the geometry, keep the — identical — attributes once) before valuing or locating it.
improved = improved.dissolve(by=["CO_NO", "PARCEL_ID"], aggfunc="first").reset_index()
total_improved_value = improved["improved_value"].sum()
print(f"  {len(improved):,} distinct parcels after merging  |  ${total_improved_value:,.0f} total value")


# a point guaranteed to fall inside the parcel stands in for the building location.
# (not .centroid: for concave/irregular parcel shapes, the area-weighted centroid can
# land outside the parcel's own boundary entirely — verified this against the real
# CADASTRAL_DOR data: ~1.8% of parcels, ~2% of total improved value, had exactly this
# problem. representative_point() is guaranteed to lie within the polygon and costs
# effectively nothing extra to compute.)
c84 = improved.geometry.representative_point().to_crs("EPSG:4326")
improved["lon"] = c84.x.round(6)
improved["lat"] = c84.y.round(6)
improved["building_value"] = improved["improved_value"].round(2)


# save
if "IMP_QUAL" in improved.columns:
    improved["IMP_QUAL"] = pd.to_numeric(improved["IMP_QUAL"], errors="coerce").fillna(0).astype(int)

improved["COUNTY_NAME"] = improved["CO_NO"].astype(int).map(COUNTY_NAMES)
unmapped = improved["COUNTY_NAME"].isna().sum()
if unmapped:
    print(f"  WARNING: {unmapped:,} parcels have a CO_NO not in COUNTY_NAMES — check for new/unexpected county codes")

out_cols = ["lat", "lon", "CO_NO", "COUNTY_NAME", "PARCEL_ID", "building_value", "DOR_UC", "IMP_QUAL"]
out_cols = [c for c in out_cols if c in improved.columns]

out = improved[out_cols].reset_index(drop=True)
out.to_csv(OUTPUT_CSV, index=False)

print(f"\nSaved {OUTPUT_CSV}")
print(f"  {len(out):,} parcels  |  ${out['building_value'].sum():,.0f} total value")
print(f"  Coverage: {out['building_value'].sum() / total_improved_value:.1%}")