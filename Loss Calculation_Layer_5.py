# Computes a dollar loss per parcel for one storm from wind speed (Layer 4) and
# building value (Layer 3): damage fraction x building_value. Damage function is
# Emanuel's (2011) curve with his published parameters ("Version A" form in the
# Hazus vs. Emanuel doc, Nov 2026):
#
#     damage = v_n^3 / (1 + v_n^3),   v_n = max(V - V_THRESH, 0) / (V_HALF - V_THRESH)
#
# No damage below V_THRESH, 50% damage at V_HALF, approaching 100% above. One curve
# for every parcel -- no building-class split yet. Planned next step: replace
# V_THRESH/V_HALF with values fit to Hazus building classes (see the A_Vthresh_mph /
# A_Vhalf_mph columns in fitted_parameters.csv) once parcels can be mapped to
# structural features. The curve is NOT calibrated to storm losses.
#
# Wind units: Emanuel doesn't state his wind measure, so the curve is applied
# directly to Layer 4's 1-min sustained wind (HURDAT2) -- no gust conversion and no
# over-land reduction (deferred as a later choice). The Hazus-fitted values ARE 3-s
# gust, so a conversion is needed when switching to them.

import numpy as np
import pandas as pd
from pathlib import Path

BASE = Path(__file__).parent

# Storm to project -- any storm with a Layer 4 output (parcel_wind_exposure_<STORM>.csv).
STORM = "CHARLEY"

KT_TO_MPH = 1.15078

# Emanuel (2011) published parameters. He uses V_HALF = 110 kt as a sensitivity test.
V_THRESH_MPH = 50 * KT_TO_MPH   # 57.5 mph
V_HALF_MPH   = 150 * KT_TO_MPH  # 172.6 mph


def damage_fraction(wind_mph):
    """Emanuel (2011) damage fraction for an array of wind speeds (mph)."""
    v_n = np.maximum(np.asarray(wind_mph, dtype=float) - V_THRESH_MPH, 0.0) / (V_HALF_MPH - V_THRESH_MPH)
    return v_n**3 / (1.0 + v_n**3)


print("Damage curve, Emanuel (2011) (sustained wind mph -> damage %):")
print(f"  V_THRESH = {V_THRESH_MPH:.1f} mph  |  V_HALF = {V_HALF_MPH:.1f} mph")
for w in [58, 74, 96, 111, 130, 157]:
    print(f"  {w:>4} mph -> {damage_fraction(w):.1%}")
print(f"{'=' * 78}")

df = pd.read_csv(BASE / "Data" / f"parcel_wind_exposure_{STORM}.csv", dtype={"PARCEL_ID": str})
dmg = damage_fraction(df["max_wind_mph"].values)
df["damage_frac"] = dmg.round(6)
df["dollar_loss"] = (dmg * df["building_value"].values).round(2)

print(f"{STORM}")
print(f"  Projected wind loss:  ${df['dollar_loss'].sum():>15,.0f}")
print(f"  Max damage anywhere: {dmg.max():.1%}  |  parcels >=50% damage: {(dmg >= 0.5).sum():,}")

parcel_out = BASE / "Data" / f"parcel_losses_{STORM}.csv"
df.to_csv(parcel_out, index=False)
print(f"\nSaved per-parcel losses: {parcel_out}")

county = df.groupby("COUNTY_NAME").agg(
    parcels=("dollar_loss", "count"),
    total_building_value=("building_value", "sum"),
    total_dollar_loss=("dollar_loss", "sum"),
).reset_index()
county["loss_ratio"] = county["total_dollar_loss"] / county["total_building_value"]
county = county.sort_values("total_dollar_loss", ascending=False)
county_out = BASE / "Data" / f"county_loss_summary_{STORM}.csv"
county.to_csv(county_out, index=False)
print(f"Saved county-level rollup: {county_out}")

# Reference only, not used in the code: user-provided real FL ALL-PERIL losses
# (Sept 2026). Wind-only is roughly 84.6% of all-peril (Gori et al. 2025 statewide
# wind/flood average, not storm-specific). Modeled losses use TODAY's building
# values, so older storms aren't like-for-like.
#   CHARLEY (2004): $14.6B all-peril  (~$12.4B wind-only)
#   MICHAEL (2018): $18.4B all-peril  (~$15.6B wind-only)
