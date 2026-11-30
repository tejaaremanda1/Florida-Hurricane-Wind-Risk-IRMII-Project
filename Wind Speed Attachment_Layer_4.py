# Computes peak wind speed experienced by every parcel in swfl_buildings.csv, for a
# given hurricane's HURDAT2 track. Wind speed only — the dollar-damage curve lives in
# Layer 5, kept separate on purpose (see CLAUDE.md Rollback Note).
#
# Wind field: piecewise-linear radial decay from HURDAT2's R34/R50/R64 radii and RMW
# (radius of max wind). Kept inline rather than a shared wind_model.py module since
# this is currently the only script using it — split out again if a wind field
# visual gets rebuilt alongside this.

import numpy as np
import pandas as pd
from pathlib import Path

BASE = Path(__file__).parent
BUILDINGS_CSV = BASE / "Data" / "swfl_buildings.csv"
TRACK_CSV     = BASE / "Data" / "Hurricane Data Restructured.csv"

# Storm to model — Ian (2022, this project's original case study) was dropped for
# damage-curve calibration since its real losses were heavily surge-driven, not
# wind. Wind-dominant storms used since (all within our statewide county coverage):
#   CHARLEY (2004): "CHARLEY", 20040812-20040814
#   MICHAEL (2018): "MICHAEL", 20181009-20181011 (name filter also matches an
#     unrelated 2012 Michael — excluded automatically by the date window)
#   FRANCES (2004): "FRANCES", 20040904-20040906
#   IRMA    (2017): "IRMA",    20170909-20170911
# Output is per-storm (parcel_wind_exposure_<STORM_NAME>.csv), so one run doesn't
# overwrite another's results.
STORM_NAME = "FRANCES"
DATE_START = 20040904
DATE_END   = 20040906

OUTPUT_CSV = BASE / "Data" / f"parcel_wind_exposure_{STORM_NAME}.csv"

EARTH_RADIUS_MI = 3958.8
NM_TO_MI = 1.15078
V34_MPH = 39.127  # 34kt gale-force threshold
V50_MPH = 57.539  # 50kt storm-force threshold
V64_MPH = 73.650  # 64kt hurricane-force threshold


def haversine_mi(tc_lat, tc_lon, lat_arr, lon_arr):
    """Distance in statute miles from a TC center to an array of lat/lon points."""
    lat1 = np.radians(tc_lat)
    lat2 = np.radians(lat_arr)
    dlat = lat2 - lat1
    dlon = np.radians(lon_arr - tc_lon)
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MI * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def wind_profile(r, vmax, R64, R50, R34, RMW):
    """
    Piecewise-linear wind profile: decays linearly between R64/R50/R34, zero beyond
    R34. Inside the innermost radius: calm eye out to RMW then ramp to threshold
    wind, if RMW is known and smaller; otherwise a straight ramp from Vmax at center
    (no modeled eye).
    """
    wind = np.zeros(len(r))
    if R34 == 0 or vmax == 0:
        return wind

    if R64 > 0:
        R_inner, V_inner = R64, V64_MPH
    elif R50 > 0:
        R_inner, V_inner = R50, V50_MPH
    else:
        R_inner, V_inner = R34, V34_MPH

    if RMW > 0 and RMW < R_inner:
        m = r < RMW
        wind[m] = 0.0
        m = (r >= RMW) & (r < R_inner)
        wind[m] = vmax + (V_inner - vmax) * (r[m] - RMW) / (R_inner - RMW)
    else:
        m = r < R_inner
        wind[m] = vmax + (V_inner - vmax) * (r[m] / R_inner)

    if R64 > 0 and R50 > 0:
        m = (r >= R64) & (r < R50)
        if m.any():
            wind[m] = V64_MPH + (V50_MPH - V64_MPH) * (r[m] - R64) / (R50 - R64)

    if R50 > 0:
        m = (r >= R50) & (r < R34)
        if m.any():
            wind[m] = V50_MPH + (V34_MPH - V50_MPH) * (r[m] - R50) / (R34 - R50)

    return wind


# load and filter the storm's track
print(f"Loading {STORM_NAME} track ...")
track = pd.read_csv(TRACK_CSV)
track = track[
    (track["HurricaneName"].str.strip().str.upper() == STORM_NAME)
    & (track["Date"] >= DATE_START)
    & (track["Date"] <= DATE_END)
].copy()
print(f"  {len(track)} raw observations")
if len(track) == 0:
    raise SystemExit(
        f"No track observations found for {STORM_NAME} in [{DATE_START}, {DATE_END}] "
        "— check the storm name/date window."
    )

radius_cols = [f"R{t}_{q}" for t in [34, 50, 64] for q in ["NE", "SE", "SW", "NW"]]
for col in radius_cols + ["WindMPH", "MaxWindRadius"]:
    track[col] = pd.to_numeric(track[col], errors="coerce").replace(-999, np.nan)


def to_timestamp(row):
    d = int(row["Date"])
    h = int(row["HoursUTC"])
    return pd.Timestamp(
        year=d // 10000, month=(d // 100) % 100, day=d % 100,
        hour=h // 100, minute=h % 100, tz="UTC",
    )


track["ts"] = track.apply(to_timestamp, axis=1)
track = track.set_index("ts").sort_index()

# interpolate to 1-hour steps (HURDAT2 is 6-hourly); -999 -> NaN above so gaps get
# interpolated through, not treated as real zeros
interp_cols = ["LatFloat", "LonFloat", "WindMPH", "MaxWindRadius"] + radius_cols
interp_idx = pd.date_range(
    start=track.index[0].floor("h"), end=track.index[-1].ceil("h"), freq="1h", tz="UTC"
)
track_h = (
    track[interp_cols]
    .reindex(track.index.union(interp_idx))
    .interpolate(method="time")
    .reindex(interp_idx)
)

for t in [34, 50, 64]:
    cols = [f"R{t}_{q}" for q in ["NE", "SE", "SW", "NW"]]
    track_h[f"R{t}"] = track_h[cols].mean(axis=1) * NM_TO_MI
track_h["RMW"] = track_h["MaxWindRadius"] * NM_TO_MI

print(
    f"  {len(track_h)} steps (1-hour): "
    f"{track_h.index[0].strftime('%b %d %H:%M')} → "
    f"{track_h.index[-1].strftime('%b %d %H:%M')} UTC"
)


# load parcels
print("\nLoading parcels ...")
bldg = pd.read_csv(BUILDINGS_CSV)
lat = bldg["lat"].values
lon = bldg["lon"].values
N = len(bldg)
print(f"  {N:,} parcels")


# peak wind per parcel — track the highest wind each parcel ever sees across the storm
print("\nComputing peak wind per parcel ...")
max_wind = np.zeros(N)

for i, (ts, row) in enumerate(track_h.iterrows()):
    vmax = row["WindMPH"]
    R64 = 0.0 if pd.isna(row["R64"]) else float(row["R64"])
    R50 = 0.0 if pd.isna(row["R50"]) else float(row["R50"])
    R34 = 0.0 if pd.isna(row["R34"]) else float(row["R34"])
    RMW = 0.0 if pd.isna(row["RMW"]) else float(row["RMW"])

    if pd.isna(vmax) or R34 == 0:
        continue

    r = haversine_mi(float(row["LatFloat"]), float(row["LonFloat"]), lat, lon)
    wind = wind_profile(r, float(vmax), R64, R50, R34, RMW)
    max_wind = np.maximum(max_wind, wind)

    if (i + 1) % 6 == 0:
        print(
            f"  {ts.strftime('%b %d %H:%M')} UTC | {vmax:.1f} mph | "
            f"{row['LatFloat']:.2f}N {row['LonFloat']:.2f}W | "
            f"{(wind > 0).sum():,} parcels in wind field this step"
        )

print(f"\n  Peak wind reached anywhere: {max_wind.max():.1f} mph")
print(f"  Parcels with 0 mph (storm never reached them): {(max_wind == 0).sum():,} ({(max_wind == 0).mean():.1%})")
print(f"  Parcels with >=39 mph (tropical storm force): {(max_wind >= 39).sum():,}")
print(f"  Parcels with >=74 mph (hurricane force):      {(max_wind >= 74).sum():,}")


# save
out = bldg.copy()
out["max_wind_mph"] = max_wind.round(1)

null_count = out["max_wind_mph"].isna().sum()
print(f"\nParcels with a null wind value: {null_count:,} (should be 0 — every parcel gets a number, 0 or otherwise)")

out.to_csv(OUTPUT_CSV, index=False)
print(f"\nSaved {OUTPUT_CSV}")
print(f"  {len(out):,} parcels")
