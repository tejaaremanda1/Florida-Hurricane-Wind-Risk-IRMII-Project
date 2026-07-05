# Output: Wind Field Visual.html

import json
import urllib.request
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from pathlib import Path
from wind_model import NM_TO_MI, V34_MPH, V50_MPH, V64_MPH, haversine_mi, wind_profile

BASE = Path(__file__).parent
DAMAGE_CSV  = BASE / "Data" / "swfl_ian_damage.csv"
TRACK_CSV   = BASE / "Data" / "Hurricane Data Restructured.csv"
GEO_CACHE   = BASE / "Data" / "geo_backgrounds.json"
OUTPUT_HTML = BASE / "Wind Field Visual.html"

BLDG_STEP = 5  # [value I chose] show every Nth building — higher = smaller file, less visual density


# load map backgrounds (downloads once, then reads from cache)
def fetch_json(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read().decode())

if GEO_CACHE.exists():
    with open(GEO_CACHE) as f:
        geo = json.load(f)
    us_states = geo['us_states']
    countries = geo['countries']
else:
    print("Downloading map data (one-time, ~40 MB) ...")
    us_states = fetch_json(
        "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_1_states_provinces.geojson"
    )
    countries = fetch_json(
        "https://raw.githubusercontent.com/datasets/geo-countries/master/data/countries.geojson"
    )
    with open(GEO_CACHE, 'w') as f:
        json.dump({'us_states': us_states, 'countries': countries}, f)
    print("  Cached for future runs.")


def geojson_to_xy(feature):
    """Flatten a GeoJSON polygon/multipolygon into x/y lists for Plotly (None separates rings)."""
    geom = feature['geometry']
    xs, ys = [], []
    rings = []
    if geom['type'] == 'Polygon':
        rings = geom['coordinates']
    elif geom['type'] == 'MultiPolygon':
        for poly in geom['coordinates']:
            rings.extend(poly)
    for ring in rings:
        xs.extend([c[0] for c in ring] + [None])
        ys.extend([c[1] for c in ring] + [None])
    return xs, ys


SHOW_STATES    = {'Florida', 'Georgia', 'Alabama', 'South Carolina',
                  'North Carolina', 'Tennessee', 'Mississippi'}
SHOW_COUNTRIES = {'CUB', 'BHS', 'HTI', 'DOM', 'JAM', 'MEX'}


print("Loading data ...")
bldg  = pd.read_csv(DAMAGE_CSV)
track = pd.read_csv(TRACK_CSV)
ian   = track[
    (track['HurricaneName'].str.strip().str.upper() == 'IAN') &
    (track['Date'] >= 20220922) &  # [value I chose] display window starts Sep 22 — captures full Gulf crossing
    (track['Date'] <= 20221001)    # [value I chose] ends Oct 1 — storm fully inland and dissipating
].copy()

radius_cols = [f'R{t}_{q}' for t in [34, 50, 64] for q in ['NE', 'SE', 'SW', 'NW']]
for col in radius_cols + ['WindMPH', 'MaxWindRadius']:
    ian[col] = pd.to_numeric(ian[col], errors='coerce').replace(-999, np.nan)


def saffir_cat(mph):
    if   mph < 39:  return 0
    elif mph < 74:  return 1
    elif mph < 96:  return 2
    elif mph < 111: return 3
    elif mph < 130: return 4
    elif mph < 157: return 5
    else:           return 6

cat_color = {0: '#aaaaaa', 1: '#5eabfa', 2: '#ffffcc',
             3: '#ffe775', 4: '#ffb933', 5: '#ff6600', 6: '#c54d3a'}
cat_label = {0: 'Sub-TS', 1: 'Trop Storm', 2: 'Cat 1',
             3: 'Cat 2',  4: 'Cat 3',     5: 'Cat 4',  6: 'Cat 5'}

ian['cat']   = ian['WindMPH'].apply(saffir_cat)
ian['color'] = ian['cat'].map(cat_color)

# interpolate track to 30-min steps so each clickable dot and its wind frame
# reflects the storm's actual position at that time, not just 6-hourly snapshots
def to_ts(row):
    d = int(row['Date']); h = int(row['HoursUTC'])
    return pd.Timestamp(year=d//10000, month=(d//100)%100, day=d%100,
                        hour=h//100, minute=h%100, tz='UTC')

ian['_ts'] = ian.apply(to_ts, axis=1)
ian_ts = ian.set_index('_ts').sort_index()

interp_cols_vis = ['LatFloat', 'LonFloat', 'WindMPH', 'MaxWindRadius'] + radius_cols
interp_idx = pd.date_range(
    start=ian_ts.index[0].floor('h'),
    end=ian_ts.index[-1].ceil('h'),
    freq='1h', tz='UTC'
)
ian_interp = (
    ian_ts[interp_cols_vis]
    .reindex(ian_ts.index.union(interp_idx))
    .interpolate(method='time')
    .reindex(interp_idx)
)
ian_interp['cat']    = ian_interp['WindMPH'].apply(saffir_cat)
ian_interp['color']  = ian_interp['cat'].map(cat_color)
ian_interp['ts_key']    = ian_interp.index.strftime('%Y%m%d-%H%M')
ian_interp['timestamp'] = ian_interp.index
ian_interp = ian_interp.reset_index(drop=True)
print(f"  {len(ian_interp)} interpolated track steps (1-hour)")


def latlon_circle(lat0, lon0, radius_mi, n=90):  # [value I chose] n=90 points per wind ring — cosmetic smoothness
    """Return lat/lon arrays for a circle of given radius around a point."""
    if radius_mi <= 0:
        return [], []
    ang  = np.linspace(0, 2 * np.pi, n)
    dlat = radius_mi / 69.0
    dlon = radius_mi / (69.0 * np.cos(np.radians(lat0)))
    lats = (lat0 + dlat * np.sin(ang)).tolist() + [None]
    lons = (lon0 + dlon * np.cos(ang)).tolist() + [None]
    return lats, lons


sub_idx    = np.arange(0, len(bldg), BLDG_STEP)
sub_lat    = bldg['lat'].values[sub_idx]
sub_lon    = bldg['lon'].values[sub_idx]
sub_peak   = bldg['max_wind_mph'].values[sub_idx]
sub_damage = bldg['damage_frac'].values[sub_idx]
N_sub = len(sub_idx)
print(f"  {N_sub:,} buildings displayed (every {BLDG_STEP}th)")


print("Pre-computing wind fields for each track step ...")
all_frames = {}

for _, row in ian_interp.iterrows():
    ts_key = row['ts_key']

    vmax   = 0.0 if pd.isna(row['WindMPH']) else float(row['WindMPH'])
    tc_lat = float(row['LatFloat'])
    tc_lon = float(row['LonFloat'])

    r34_mean = row[['R34_NE', 'R34_SE', 'R34_SW', 'R34_NW']].mean()
    r50_mean = row[['R50_NE', 'R50_SE', 'R50_SW', 'R50_NW']].mean()
    r64_mean = row[['R64_NE', 'R64_SE', 'R64_SW', 'R64_NW']].mean()
    R34 = 0.0 if pd.isna(r34_mean) else float(r34_mean) * NM_TO_MI
    R50 = 0.0 if pd.isna(r50_mean) else float(r50_mean) * NM_TO_MI
    R64 = 0.0 if pd.isna(r64_mean) else float(r64_mean) * NM_TO_MI
    RMW = 0.0 if pd.isna(row['MaxWindRadius']) else float(row['MaxWindRadius']) * NM_TO_MI

    if vmax > 0 and R34 > 0:
        r = haversine_mi(tc_lat, tc_lon, sub_lat, sub_lon)
        wind_list = [int(round(float(w))) for w in wind_profile(r, vmax, R64, R50, R34, RMW)]
    else:
        wind_list = [0] * N_sub

    r34_lat, r34_lon = latlon_circle(tc_lat, tc_lon, R34)
    r50_lat, r50_lon = latlon_circle(tc_lat, tc_lon, R50)
    r64_lat, r64_lon = latlon_circle(tc_lat, tc_lon, R64)

    all_frames[ts_key] = {
        'wind': wind_list,
        'vmax': round(vmax, 1),
        'cat':  cat_label[int(row['cat'])],
        'lat':  round(tc_lat, 2),
        'lon':  round(tc_lon, 2),
        'rings': [
            {'lat': r34_lat, 'lon': r34_lon},
            {'lat': r50_lat, 'lon': r50_lon},
            {'lat': r64_lat, 'lon': r64_lon},
        ]
    }

print(f"  {len(all_frames)} frames ready")


init_key   = "20220928-1900"  # [value I chose] default view on load — nearest 30-min step to SW Florida landfall (19:05 UTC)
init_wind  = all_frames[init_key]['wind']
init_rings = all_frames[init_key]['rings']


print("Building figure ...")
traces    = []
trace_idx = {}

# state and country polygons
for feat in us_states['features']:
    name = feat['properties'].get('name', '')
    if name not in SHOW_STATES:
        continue
    xs, ys = geojson_to_xy(feat)
    traces.append(go.Scatter(
        x=xs, y=ys, mode='lines', fill='toself',
        fillcolor='#c8ddb5' if name == 'Florida' else '#e0e6ef',
        line=dict(color='#5a8a4a' if name == 'Florida' else '#9aa3af', width=0.8),
        hoverinfo='skip', showlegend=False,
    ))

for feat in countries['features']:
    iso = feat['properties'].get('ISO_A3', '')
    if iso not in SHOW_COUNTRIES:
        continue
    xs, ys = geojson_to_xy(feat)
    traces.append(go.Scatter(
        x=xs, y=ys, mode='lines', fill='toself',
        fillcolor='#dde5d8', line=dict(color='#9aa3af', width=0.8),
        hoverinfo='skip', showlegend=False,
    ))

# buildings colored by wind speed (default view)
trace_idx['buildings'] = len(traces)
traces.append(go.Scattergl(
    x=sub_lon, y=sub_lat, mode='markers',
    marker=dict(
        color=init_wind,
        colorscale=[
            [0.000, '#c8d0d8'], [0.261, '#ffe090'], [0.384, '#ffcc00'],
            [0.491, '#ff9900'], [0.640, '#ee4400'], [0.740, '#cc1100'],
            [0.867, '#880000'], [1.000, '#330011'],
        ],
        cmin=0, cmax=150, size=2, opacity=0.9,  # [value I chose] 150 mph ceiling on wind colorscale
        colorbar=dict(
            title=dict(text='Wind Speed (mph)', font=dict(color='#1a1a2e', size=12)),
            thickness=16, len=0.65,
            tickfont=dict(color='#1a1a2e'),
            tickvals=[0, 39, 58, 74, 96, 111, 130, 150],
            ticktext=['0', '39 (34kt)', '58 (50kt)', '74 (Cat1)',
                      '96 (Cat2)', '111 (Cat3)', '130 (Cat4)', '150'],
        )
    ),
    name='Buildings — wind speed',
    hovertemplate='<b>Wind: %{marker.color:.0f} mph</b><br>Lat: %{y:.4f}  Lon: %{x:.4f}<extra></extra>',
))

# buildings colored by damage fraction (shown when user switches view)
trace_idx['damage_buildings'] = len(traces)
traces.append(go.Scattergl(
    x=sub_lon, y=sub_lat, mode='markers', visible=False,
    marker=dict(
        color=sub_damage,
        colorscale=[
            [0.00, '#c8d0d8'], [0.10, '#ffe090'], [0.25, '#ffcc00'],
            [0.45, '#ff9900'], [0.65, '#ee4400'], [0.85, '#cc1100'],
            [1.00, '#330011'],
        ],
        cmin=0, cmax=1, size=2, opacity=0.9,
        colorbar=dict(
            title=dict(text='Damage Fraction', font=dict(color='#1a1a2e', size=12)),
            thickness=16, len=0.65,
            tickfont=dict(color='#1a1a2e'),
            tickvals=[0, 0.10, 0.25, 0.50, 0.75, 1.0],
            ticktext=['0%', '10%', '25%', '50%', '75%', '100%'],
        )
    ),
    name='Buildings — damage fraction',
    hovertemplate='<b>Damage: %{marker.color:.1%}</b><br>Lat: %{y:.4f}  Lon: %{x:.4f}<extra></extra>',
))

# wind radius rings (R34, R50, R64)
ring_styles = [
    (init_rings[0], '#c8860a', 'R34 — 39 mph boundary', 'ring34'),
    (init_rings[1], '#cc5500', 'R50 — 58 mph boundary', 'ring50'),
    (init_rings[2], '#cc1100', 'R64 — 74 mph boundary', 'ring64'),
]
for ring_data, color, label, key in ring_styles:
    trace_idx[key] = len(traces)
    traces.append(go.Scatter(
        x=ring_data['lon'], y=ring_data['lat'],
        mode='lines', line=dict(color=color, width=1.5, dash='dash'),
        name=label, hoverinfo='skip',
    ))

# landfall marker
traces.append(go.Scatter(
    x=[-82.2], y=[26.7], mode='markers',  # [value I chose] approximate landfall coordinates (Cayo Costa, Lee County)
    marker=dict(symbol='x', size=14, color='#1a1a2e', line=dict(color='#1a1a2e', width=2.5)),
    name='SW Florida Landfall', hoverinfo='skip',
))

trace_idx['track'] = len(traces)
traces.append(go.Scatter(
    x=ian_interp['LonFloat'].values, y=ian_interp['LatFloat'].values,
    mode='lines+markers',
    line=dict(color='rgba(40,40,60,0.5)', width=1.5),
    marker=dict(color=ian_interp['color'].values, size=7, line=dict(color='#333333', width=0.5)),
    name='Ian 2022 — click a dot',
    customdata=list(zip(
        ian_interp['timestamp'].dt.strftime('%Y-%m-%d'),
        ian_interp['timestamp'].dt.strftime('%H:%M'),
        ian_interp['WindMPH'].round(1),
        ian_interp['cat'].map(cat_label),
        ian_interp['ts_key'],
    )),
    hovertemplate=(
        '<b>Click to show wind field at this time</b><br>'
        'Date: %{customdata[0]}  %{customdata[1]}Z<br>'
        'Wind: %{customdata[2]} mph  (%{customdata[3]})<br>'
        'Pos: %{y:.1f}N  %{x:.1f}W'
        '<extra></extra>'
    ),
))

fig = go.Figure(data=traces)

fig.update_layout(
    title=dict(
        text='Hurricane Ian (2022) — SW Florida Wind Field at Landfall (19:05 UTC) · Click any track dot to update',
        font=dict(color='#1a1a2e', size=15), x=0.5, xanchor='center',
    ),
    plot_bgcolor='#d4e8f5',
    paper_bgcolor='white',
    font=dict(color='#1a1a2e', size=12),
    xaxis=dict(
        title=dict(text='Longitude', font=dict(color='#555')),
        range=[-88.0, -78.0],
        gridcolor='rgba(100,100,100,0.18)', showgrid=True, zeroline=False,
        tickformat='.1f', ticksuffix='°W', tickfont=dict(color='#555'),
        showline=True, linecolor='#bbbbbb', mirror=True,
    ),
    yaxis=dict(
        title=dict(text='Latitude', font=dict(color='#555')),
        range=[23.5, 31.5],
        gridcolor='rgba(100,100,100,0.18)', showgrid=True, zeroline=False,
        scaleanchor='x', scaleratio=1 / np.cos(np.radians(27)),  # [value I chose] 27°N as reference latitude for aspect ratio correction
        tickformat='.1f', ticksuffix='°N', tickfont=dict(color='#555'),
        showline=True, linecolor='#bbbbbb', mirror=True,
    ),
    legend=dict(
        bgcolor='rgba(255,255,255,0.9)', bordercolor='#cccccc', borderwidth=1,
        font=dict(size=11, color='#1a1a2e'), x=0.01, y=0.99,
        xanchor='left', yanchor='top',
    ),
    width=1400, height=900,
    margin=dict(l=60, r=20, t=60, b=60),
    hoverlabel=dict(bgcolor='white', bordercolor='#cccccc',
                    font=dict(color='#1a1a2e', size=12)),
)

b_idx   = trace_idx['buildings']
dmg_idx = trace_idx['damage_buildings']
r34_idx = trace_idx['ring34']
r50_idx = trace_idx['ring50']
r64_idx = trace_idx['ring64']
tr_idx  = trace_idx['track']

fig.update_layout(updatemenus=[dict(
    type='buttons', direction='left',
    buttons=[
        dict(label='Wind Speed',      method='restyle',
             args=[{'visible': [True, False]},  [b_idx, dmg_idx]]),
        dict(label='Damage Fraction', method='restyle',
             args=[{'visible': [False, True]},  [b_idx, dmg_idx]]),
    ],
    x=0.50, y=-0.04, xanchor='center', yanchor='top',
    bgcolor='white', bordercolor='#cccccc', borderwidth=1,
    font=dict(color='#1a1a2e', size=12),
)])

frames_json = json.dumps(all_frames)
js = f"""
<script>
(function() {{
    var frames = {frames_json};
    var bIdx = {b_idx};
    var r34  = {r34_idx};
    var r50  = {r50_idx};
    var r64  = {r64_idx};
    var trk  = {tr_idx};
    var div  = document.getElementById('ian-wind-plot');

    div.on('plotly_click', function(evt) {{
        if (!evt.points || evt.points.length === 0) return;
        var pt = evt.points[0];
        if (pt.curveNumber !== trk) return;

        var key   = pt.customdata[4];
        var frame = frames[key];
        if (!frame) return;

        Plotly.restyle(div, {{'marker.color': [frame.wind]}}, [bIdx]);
        Plotly.restyle(div, {{'x': [frame.rings[0].lon], 'y': [frame.rings[0].lat]}}, [r34]);
        Plotly.restyle(div, {{'x': [frame.rings[1].lon], 'y': [frame.rings[1].lat]}}, [r50]);
        Plotly.restyle(div, {{'x': [frame.rings[2].lon], 'y': [frame.rings[2].lat]}}, [r64]);
        Plotly.relayout(div, {{
            'title.text': 'Hurricane Ian (2022) — Wind Field at '
                + key.replace('-', ' ').replace(/(\d{{4}})(\d{{2}})(\d{{2}})/, '$1-$2-$3')
                + ' UTC | Vmax: ' + frame.vmax + ' mph (' + frame.cat + ') | TC: '
                + frame.lat + '°N, ' + frame.lon + '°W'
        }});
    }});
}})();
</script>
"""

html_str = fig.to_html(full_html=True, include_plotlyjs=True, div_id='ian-wind-plot')
html_str = html_str.replace('</body>', js + '</body>')

with open(OUTPUT_HTML, 'w') as f:
    f.write(html_str)

print(f"\nSaved {OUTPUT_HTML}")
print(f"  {N_sub:,} buildings  |  {len(all_frames)} clickable track points")
