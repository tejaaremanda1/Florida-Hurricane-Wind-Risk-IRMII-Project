# Output: Hurricane Tracks Visual.html

import math
import os
import json
import tempfile
import warnings
import urllib.request

import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
import plotly.graph_objects as go


# load track data
df = pd.read_csv("Data/Hurricane Data Restructured.csv")
df["HurricaneName"] = df["HurricaneName"].str.strip()
df["Date"] = df["Date"].astype(str)


# Saffir-Simpson categories
SS_CATS = [
    ("TD",    "#999999",   0,   39),
    ("TS",    "#3399cc",  39,   74),
    ("Cat 1", "#ddaa00",  74,   96),
    ("Cat 2", "#ee7700",  96,  111),
    ("Cat 3", "#dd3300", 111,  130),
    ("Cat 4", "#aa0000", 130,  157),
    ("Cat 5", "#660022", 157, 9999),
]

def get_color(mph):
    if pd.isna(mph):
        return "#999999"
    for _, color, lo, hi in SS_CATS:
        if lo <= mph < hi:
            return color
    return "#660022"

def get_cat_label(mph):
    if pd.isna(mph):
        return "TD"
    for label, _, lo, hi in SS_CATS:
        if lo <= mph < hi:
            return label
    return "Cat 5"

df["color"]     = df["WindMPH"].apply(get_color)
df["cat_label"] = df["WindMPH"].apply(get_cat_label)


# US state outlines
url = "https://raw.githubusercontent.com/python-visualization/folium/master/tests/us-states.json"
with urllib.request.urlopen(url) as response:
    states_geojson = json.loads(response.read())

tmp = tempfile.NamedTemporaryFile(suffix=".geojson", delete=False, mode="w")
json.dump(states_geojson, tmp)
tmp.close()
all_states = gpd.read_file(tmp.name)
os.unlink(tmp.name)

try:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        world = gpd.read_file(gpd.datasets.get_path("naturalearth_lowres"))
except Exception:
    world_url = "https://raw.githubusercontent.com/datasets/geo-countries/master/data/countries.geojson"
    with urllib.request.urlopen(world_url) as resp:
        world_geo = json.loads(resp.read())
    tmp2 = tempfile.NamedTemporaryFile(suffix=".geojson", delete=False, mode="w")
    json.dump(world_geo, tmp2)
    tmp2.close()
    world = gpd.read_file(tmp2.name)
    os.unlink(tmp2.name)

NEARBY = {
    "Mexico", "Canada", "Cuba", "The Bahamas", "Bahamas", "Jamaica",
    "Haiti", "Dominican Rep.", "Guatemala", "Belize", "Honduras",
    "Nicaragua", "Costa Rica", "Panama", "Venezuela", "Colombia",
    "Cayman Is.", "Puerto Rico",
}
nearby_countries = world[world["name"].isin(NEARBY)]

florida_geom   = all_states[all_states["name"] == "Florida"]["geometry"].iloc[0]
florida_buffer = florida_geom.buffer(0.5)  # [value I chose] 0.5° ≈ 55 km — determines which storms count as "near Florida"


def geom_to_coords(geom):
    """Flatten a Shapely polygon/multipolygon into flat lat/lon lists (None separates rings)."""
    lats, lons = [], []
    polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
    for poly in polys:
        x, y = poly.exterior.xy
        lons += list(x) + [None]
        lats += list(y) + [None]
    return lats, lons


# filtering to storms close to Florida
def touched_florida(group):
    return group.apply(
        lambda r: florida_buffer.contains(Point(r["LonFloat"], r["LatFloat"])),
        axis=1
    ).any()

florida_ids = df.groupby("HurricaneID").filter(touched_florida)["HurricaneID"].unique()
df_fl = df[df["HurricaneID"].isin(florida_ids)].copy()

print(f"Total storms in dataset: {df['HurricaneID'].nunique()}")
print(f"Storms near Florida:     {len(florida_ids)}")


# find each storm's peak wind speed while near Florida (used to assign it to a panel)
storm_peak = {}
for storm_id, group in df_fl.groupby("HurricaneID"):
    fl_pts = group[
        group.apply(
            lambda r: florida_buffer.contains(Point(r["LonFloat"], r["LatFloat"])),
            axis=1
        )
    ]
    storm_peak[storm_id] = fl_pts["WindMPH"].max() if len(fl_pts) > 0 else 0

storm_peak = pd.Series(storm_peak)

PANELS = [
    ("Non-Hurricanes\nTD & TS  (<74 mph)",            (0,    74)),
    ("Lower Hurricanes\nCat 1 & Cat 2  (74–110 mph)", (74,  111)),
    ("Major Hurricanes\nCat 3, 4 & 5  (≥111 mph)",   (111, 9999)),
]

fig = go.Figure()

nc_lats, nc_lons = [], []
for geom in nearby_countries.geometry:
    gl, gx = geom_to_coords(geom)
    nc_lats += gl
    nc_lons += gx

fig.add_trace(go.Scatter(
    x=nc_lons, y=nc_lats, mode="lines", fill="toself",
    fillcolor="#dde5d8", line=dict(color="#9aa3af", width=0.8),
    name="Countries", showlegend=False, hoverinfo="skip",
))

se_lats, se_lons = [], []
for geom in all_states.geometry:
    gl, gx = geom_to_coords(geom)
    se_lats += gl
    se_lons += gx

fig.add_trace(go.Scatter(
    x=se_lons, y=se_lats, mode="lines", fill="toself",
    fillcolor="#e0e6ef", line=dict(color="#9aa3af", width=0.8),
    name="States", showlegend=False, hoverinfo="skip",
))

fl_lats, fl_lons = geom_to_coords(florida_geom.buffer(0.12))  # [value I chose] 0.12° slight visual expansion of Florida highlight polygon
fig.add_trace(go.Scatter(
    x=fl_lons, y=fl_lats, mode="lines", fill="toself",
    fillcolor="rgba(210, 40, 40, 0.18)", line=dict(color="rgba(180, 30, 30, 0.50)", width=1.2),
    name="Florida", showlegend=False, hoverinfo="skip",
))

for label, color, lo, hi in SS_CATS:
    hi_str = f">={lo}" if hi >= 9999 else f"{lo}-{hi - 1}"
    fig.add_trace(go.Scatter(
        x=[None], y=[None], mode="lines",
        line=dict(color=color, width=3),
        name=f"{label}  ({hi_str} mph)",
        showlegend=True, visible=True,
    ))

# Florida city markers
FLORIDA_CITIES = [
    ("Jacksonville",   30.3322, -81.6557, "top right"),
    ("Pensacola",      30.4213, -87.2169, "top right"),
    ("Tallahassee",    30.4383, -84.2807, "top left"),
    ("Orlando",        28.5383, -81.3792, "top right"),
    ("Tampa",          27.9506, -82.4572, "top left"),
    ("St. Petersburg", 27.7676, -82.6403, "bottom left"),
    ("Sarasota",       27.3364, -82.5307, "bottom left"),
    ("Fort Myers",     26.6406, -81.8723, "bottom left"),
    ("Key West",       24.5551, -81.7800, "bottom right"),
    ("Miami",          25.7617, -80.1918, "bottom right"),
]
fig.add_trace(go.Scatter(
    x=[c[2] for c in FLORIDA_CITIES],
    y=[c[1] for c in FLORIDA_CITIES],
    mode="markers+text",
    marker=dict(size=5, color="#1a1a2e", symbol="circle"),
    text=[c[0] for c in FLORIDA_CITIES],
    textposition=[c[3] for c in FLORIDA_CITIES],
    textfont=dict(size=8.5, color="#1a1a2e", family="Arial"),
    name="Florida Cities", showlegend=False,
    customdata=[c[0] for c in FLORIDA_CITIES],
    hoverinfo="none",
))

N_ALWAYS = len(fig.data)

trace_panel_index = []

for panel_idx, (panel_title, (lo, hi)) in enumerate(PANELS):
    if lo == 0:
        mask = storm_peak < hi
    elif hi >= 9999:
        mask = storm_peak >= lo
    else:
        mask = (storm_peak >= lo) & (storm_peak < hi)

    panel_ids = storm_peak[mask].index
    panel_df  = df_fl[df_fl["HurricaneID"].isin(panel_ids)]
    first_panel = (panel_idx == 0)

    for cat_label, cat_color, cat_lo, cat_hi in SS_CATS:
        xs, ys, cdata = [], [], []

        for storm_id, group in panel_df.groupby("HurricaneID"):
            group = group.sort_values(["Date", "HoursUTC"]).reset_index(drop=True)
            name = group["HurricaneName"].iloc[0]
            year = group["Date"].iloc[0][:4]

            for i in range(len(group) - 1):
                p1 = group.iloc[i]
                if pd.isna(p1["WindMPH"]) or not (cat_lo <= p1["WindMPH"] < cat_hi):
                    continue
                p2 = group.iloc[i + 1]
                xs += [p1["LonFloat"], p2["LonFloat"], None]
                ys += [p1["LatFloat"], p2["LatFloat"], None]
                hover = (
                    f"<b>{name} ({year})</b><br>"
                    f"Category: {p1['cat_label']}<br>"
                    f"Wind speed: {p1['WindMPH']:.0f} mph<br>"
                    f"Position: {p1['LatFloat']:.1f}N, {abs(p1['LonFloat']):.1f}W"
                )
                cdata += [hover, hover, None]

        fig.add_trace(go.Scatter(
            x=xs, y=ys, customdata=cdata, hoverinfo="none",
            mode="lines", line=dict(color=cat_color, width=1.4),
            opacity=0.75, name=cat_label, showlegend=False, visible=first_panel,
        ))
        trace_panel_index.append(panel_idx)


# panel toggle buttons
def make_visibility(active_panel):
    vis = [True] * N_ALWAYS
    vis += [idx == active_panel for idx in trace_panel_index]
    return vis

panel_storm_counts = []
for _, (lo, hi) in PANELS:
    if lo == 0:
        mask = storm_peak < hi
    elif hi >= 9999:
        mask = storm_peak >= lo
    else:
        mask = (storm_peak >= lo) & (storm_peak < hi)
    panel_storm_counts.append(storm_peak[mask].count())

tab_buttons = []
for panel_idx, (panel_title, _) in enumerate(PANELS):
    short = panel_title.replace("\n", " — ")
    n = panel_storm_counts[panel_idx]
    tab_buttons.append(dict(
        label=f"{short}  ({n} storms)",
        method="update",
        args=[{"visible": make_visibility(panel_idx)}],
    ))


fig.update_layout(
    title={
        "text": "Hurricane Tracks Near Florida — HURDAT2 Full Record",
        "x": 0.5, "xanchor": "center",
        "y": 0.985, "yanchor": "top",
        "font": {"size": 16, "color": "#1a1a2e"},
    },
    xaxis=dict(
        title=dict(text="Longitude (°)", font=dict(size=11, color="#555")),
        range=[-108, -58],
        showgrid=True, gridcolor="rgba(100,100,100,0.15)", gridwidth=0.5,
        dtick=5, tickfont=dict(size=9, color="#555"),
        zeroline=False, showline=True, linecolor="#bbbbbb", linewidth=1, mirror=True,
    ),
    yaxis=dict(
        title=dict(text="Latitude (°)", font=dict(size=11, color="#555")),
        range=[13, 47],
        showgrid=True, gridcolor="rgba(100,100,100,0.15)", gridwidth=0.5,
        dtick=5, tickfont=dict(size=9, color="#555"),
        zeroline=False, showline=True, linecolor="#bbbbbb", linewidth=1, mirror=True,
        scaleanchor="x",
        scaleratio=1 / math.cos(math.radians(27)),  # keeps 1° lat = 1° lon visually at 27°N
    ),
    legend=dict(
        title=dict(text="<b>Saffir-Simpson Scale</b>", font=dict(size=12)),
        x=1.01, y=0.5, xanchor="left",
        bgcolor="rgba(255,255,255,0.88)", bordercolor="#cccccc", borderwidth=1,
        font=dict(size=11),
    ),
    updatemenus=[dict(
        type="buttons", direction="right",
        x=0.0, y=1.07, xanchor="left", yanchor="top",
        showactive=True, bgcolor="white",
        bordercolor="#cccccc", borderwidth=1, font=dict(size=11),
        buttons=tab_buttons,
    )],
    paper_bgcolor="white",
    plot_bgcolor="#d4e8f5",
    margin=dict(l=60, r=200, t=120, b=60),
    width=1200, height=750,
)


# hover panel
HOVER_PANEL_JS = """
(function() {
    var gd = document.getElementById('hurricane-map');

    var panel = document.createElement('div');
    panel.style.cssText = [
        'position:fixed', 'right:20px', 'top:50%',
        'transform:translateY(-50%)', 'width:230px',
        'background:white', 'border:1px solid #cccccc',
        'border-radius:8px', 'padding:16px 18px',
        'box-shadow:2px 4px 14px rgba(0,0,0,0.13)',
        'font-family:Arial,sans-serif', 'font-size:13px',
        'z-index:9999', 'line-height:1.7', 'color:#1a1a2e',
        'pointer-events:none'
    ].join(';');

    var placeholder = '<span style="color:#aaa;font-style:italic;font-size:12px">'
                    + 'Hover over a storm track<br>to see details</span>';
    var header = '<b style="font-size:14px">Storm Info</b>'
               + '<hr style="margin:8px 0;border:none;border-top:1px solid #eee">';
    panel.innerHTML = header + placeholder;
    document.body.appendChild(panel);

    gd.on('plotly_hover', function(data) {
        var pts = data.points;
        for (var i = 0; i < pts.length; i++) {
            var cd = pts[i].customdata;
            if (cd && cd !== null) {
                panel.innerHTML = header + cd;
                return;
            }
        }
    });

    gd.on('plotly_unhover', function() {
        panel.innerHTML = header + placeholder;
    });
})();
"""

output_path = "Hurricane Tracks Visual.html"
fig.write_html(
    output_path,
    include_plotlyjs="cdn",
    div_id="hurricane-map",
    post_script=HOVER_PANEL_JS,
    config={"scrollZoom": True},
)
print(f"Saved: {output_path}")
