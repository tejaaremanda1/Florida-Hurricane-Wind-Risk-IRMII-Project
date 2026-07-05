# Loads DOR parcel data and reduces each improved parcel to a single point (its centroid).
# Outputs one row per parcel with structure value + vulnerability attributes.

import geopandas as gpd
import pandas as pd
from pathlib import Path

COUNTY_NOS = [46,18,21]  # Add County Numbers to expand what is shown

BASE = Path(__file__).parent
PARCELS_GDB = BASE / "Data" / "CADASTRAL_DOR.gdb"
OUTPUT_CSV  = BASE / "Data" / "swfl_buildings.csv"


# load parcels
co_filter = ','.join(map(str, COUNTY_NOS))
print(f"Loading parcels for counties: {COUNTY_NOS} ...")
parcels = gpd.read_file(PARCELS_GDB, layer="CADASTRAL_DOR", where=f"CO_NO IN ({co_filter})")

parcels["JV"]      = pd.to_numeric(parcels["JV"],      errors="coerce").fillna(0)
parcels["LND_VAL"] = pd.to_numeric(parcels["LND_VAL"], errors="coerce").fillna(0)
parcels["improved_value"] = parcels["JV"] - parcels["LND_VAL"]

improved = parcels[parcels["improved_value"] > 0].copy()
total_improved_value = improved["improved_value"].sum()
print(f"  {len(improved):,} improved parcels  |  ${total_improved_value:,.0f} total value")

keep_cols = ["geometry", "CO_NO", "PARCEL_ID", "improved_value", "DOR_UC", "CONST_CLAS", "IMP_QUAL"]
improved = improved[[c for c in keep_cols if c in improved.columns]]


# parcel centroid stands in for the building location
c84 = improved.geometry.centroid.to_crs("EPSG:4326")
improved["lon"] = c84.x.round(6)
improved["lat"] = c84.y.round(6)
improved["building_value"] = improved["improved_value"].round(2)


# save
for col in ["CONST_CLAS", "IMP_QUAL"]:
    if col in improved.columns:
        improved[col] = pd.to_numeric(improved[col], errors="coerce").fillna(0).astype(int)

out_cols = ["lat", "lon", "CO_NO", "PARCEL_ID", "building_value", "DOR_UC", "CONST_CLAS", "IMP_QUAL"]
out_cols = [c for c in out_cols if c in improved.columns]

out = improved[out_cols].reset_index(drop=True)
out.to_csv(OUTPUT_CSV, index=False)

print(f"\nSaved {OUTPUT_CSV}")
print(f"  {len(out):,} parcels  |  ${out['building_value'].sum():,.0f} total value")
print(f"  Coverage: {out['building_value'].sum() / total_improved_value:.1%}")
