# This file holds the math that both Wind Field Visual.Py and the Layer 4_5_Wind Vulnerability.py to make sure both stay in sync

import numpy as np

EARTH_RADIUS_MI = 3958.8
NM_TO_MI = 1.15078

# Wind speed thresholds in mph (34 / 50 / 64 knot boundaries)
V34_MPH = 39.127
V50_MPH = 57.539
V64_MPH = 73.650


def haversine_mi(tc_lat, tc_lon, lat_arr, lon_arr):
    """Distance in statute miles from a TC center to an array of lat/lon points."""
    lat1 = np.radians(tc_lat)
    lat2 = np.radians(lat_arr)
    dlat = lat2 - lat1
    dlon = np.radians(lon_arr - tc_lon)
    a = np.sin(dlat / 2)**2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2)**2
    return 2 * EARTH_RADIUS_MI * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def wind_profile(r, vmax, R64, R50, R34, RMW):
    """
    Piecewise linear wind profile. Between radii (R64→R50→R34) wind decays
    linearly; beyond R34 wind is zero. Inside the innermost radius:
      - if RMW is known: wind is 0 from center to RMW (calm eye), then ramps
        linearly from Vmax at RMW to the threshold wind at the innermost radius.
      - if RMW is unavailable (or >= innermost radius): wind ramps linearly
        from Vmax at center to the threshold wind at that radius.
    """
    wind = np.zeros(len(r))
    if R34 == 0 or vmax == 0:
        return wind

    # pick innermost defined radius as the inner zone boundary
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
