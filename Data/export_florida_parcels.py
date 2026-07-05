"""
Export statewide Florida parcel data (9 columns + computed improved_value).
Reads CADASTRAL_DOR.gdb without geometry for speed.
Output: Data/florida_parcels_statewide.csv
"""

from pyogrio import read_dataframe
import pandas as pd
from pathlib import Path

BASE        = Path(__file__).parent
PARCELS_GDB = BASE / "Data" / "CADASTRAL_DOR.gdb"
OUTPUT_CSV  = BASE / "Data" / "florida_parcels_statewide.csv"

COLS = ["CO_NO", "PARCEL_ID", "DOR_UC", "JV", "LND_VAL",
        "CONST_CLAS", "NO_BULDNG", "NO_RES_UNT", "IMP_QUAL"]

print("Reading statewide parcels (no geometry) — expect 3–8 minutes ...")
df = read_dataframe(str(PARCELS_GDB), layer="CADASTRAL_DOR",
                    columns=COLS, read_geometry=False)
print(f"  Loaded: {len(df):,} records")

# Numeric coercion
df["JV"]      = pd.to_numeric(df["JV"],      errors="coerce").fillna(0)
df["LND_VAL"] = pd.to_numeric(df["LND_VAL"], errors="coerce").fillna(0)
df["improved_value"] = (df["JV"] - df["LND_VAL"]).round(2)

df["CO_NO"] = pd.to_numeric(df["CO_NO"], errors="coerce").fillna(0).astype(int)
for col in ["CONST_CLAS", "NO_BULDNG", "NO_RES_UNT", "IMP_QUAL"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

out_cols = ["CO_NO", "PARCEL_ID", "DOR_UC", "JV", "LND_VAL",
            "improved_value", "CONST_CLAS", "NO_BULDNG", "NO_RES_UNT", "IMP_QUAL"]

print(f"Saving to {OUTPUT_CSV} ...")
df[out_cols].to_csv(OUTPUT_CSV, index=False)

print(f"\nDone.")
print(f"  Rows: {len(df):,}")
print(f"  Columns: {out_cols}")
print(f"  Total statewide improved value: ${df['improved_value'].sum():,.0f}")
print(f"  Improved parcels (improved_value > 0): {(df['improved_value'] > 0).sum():,}")
