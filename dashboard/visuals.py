"""Interactive charts and genuine TLC polygons, with no invented observations."""
import copy
import json
import math
from functools import lru_cache
from pathlib import Path

import altair as alt
import pandas as pd
import pydeck as pdk

INK = "#123546"
TEAL = "#087f82"
AMBER = "#d99730"
MUTED = "#8b9caa"
SERIES = ["Observations", "Modèle", "Baseline saisonnière"]


def finish(chart, height=310):
    return chart.properties(height=height).configure_view(strokeWidth=0).configure_axis(
        labelColor="#617581", titleColor="#617581", gridColor="#e8edf0", labelFontSize=11,
        titleFontSize=11, domain=False, tickSize=0, labelPadding=9,
    ).configure_legend(orient="bottom", title=None, labelColor="#47616d", symbolStrokeWidth=3,
        padding=12).configure_title(color=INK, fontSize=13, anchor="start")


def timeline(data, value="trips", label="Courses", field="period"):
    chart = alt.Chart(data).mark_area(line={"color": TEAL, "strokeWidth": 2.4},
        color=alt.Gradient(gradient="linear", stops=[alt.GradientStop(color="#d3efea", offset=0),
        alt.GradientStop(color="#f8fbfa", offset=1)], x1=0, y1=0, x2=0, y2=1)).encode(
        x=alt.X(field+":T", title=None), y=alt.Y(value+":Q", title=label, scale=alt.Scale(zero=True)),
        tooltip=[alt.Tooltip(field+":T", title="Date / heure", format="%d/%m/%Y %H:%M"),
                 alt.Tooltip(value+":Q", title=label, format=",.0f" if value == "trips" else ",.2f")],
    ).interactive()
    return finish(chart)


def ranking(data, value="trips", label="Courses", limit=10):
    chosen = data.nlargest(limit, value).copy()
    chosen["label"] = chosen.zone_name.fillna("Zone") + " · " + chosen.zone_id.astype(str)
    chart = alt.Chart(chosen).mark_bar(color=TEAL, cornerRadiusEnd=4, size=15).encode(
        x=alt.X(value+":Q", title=label), y=alt.Y("label:N", sort="-x", title=None,
            axis=alt.Axis(labelLimit=230)),
        tooltip=[alt.Tooltip("zone_name:N", title="Zone"), alt.Tooltip("borough:N", title="Secteur"),
                 alt.Tooltip(value+":Q", title=label, format=",.2f" if value != "trips" else ",.0f")],
    )
    return finish(chart, max(220, min(limit, len(chosen)) * 30))


def comparison(data, origin):
    line = alt.Chart(data).mark_line(strokeWidth=2.5).encode(
        x=alt.X("hour:T", title=None), y=alt.Y("value:Q", title="Courses / heure", scale=alt.Scale(zero=True)),
        color=alt.Color("series:N", scale=alt.Scale(domain=SERIES, range=[INK, TEAL, AMBER])),
        strokeDash=alt.StrokeDash("series:N", scale=alt.Scale(domain=SERIES, range=[[1, 0], [1, 0], [5, 4]]), legend=None),
        tooltip=[alt.Tooltip("hour:T", title="Heure locale", format="%d/%m %H:%M"),
            alt.Tooltip("series:N", title="Série"), alt.Tooltip("value:Q", title="Courses", format=",.1f")],
    )
    rule = alt.Chart(pd.DataFrame({"hour": [pd.Timestamp(origin)]})).mark_rule(color=MUTED, strokeDash=[3, 4]).encode(x="hour:T")
    return finish((line + rule).interactive(), 350)


def calendar_heatmap(data):
    from data_access import WEEKDAYS
    heat = data.assign(weekday=data.hour.dt.dayofweek, clock=data.hour.dt.hour).groupby(
        ["weekday", "clock"], as_index=False).trip_count.sum()
    heat["day"] = heat.weekday.map(dict(enumerate(WEEKDAYS)))
    return finish(alt.Chart(heat).mark_rect(cornerRadius=2).encode(
        x=alt.X("clock:O", title="Heure locale de prise en charge"),
        y=alt.Y("day:N", title=None, sort=WEEKDAYS),
        color=alt.Color("trip_count:Q", title="Courses", scale=alt.Scale(scheme="tealblues")),
        tooltip=[alt.Tooltip("day:N", title="Jour"), alt.Tooltip("clock:O", title="Heure"),
                 alt.Tooltip("trip_count:Q", title="Courses cumulées", format=",.0f")],
    ), 230)


@lru_cache(maxsize=1)
def load_geometry():
    path = Path(__file__).parent / "assets" / "taxi_zones.geojson"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def map_deck(zones, metric="trips", tile_background=False):
    source = load_geometry()
    if source is None:
        return None, 0
    geo = copy.deepcopy(source)
    lookup = zones.set_index("zone_id").to_dict("index")
    positive = zones[metric].dropna()
    high = float(positive.max()) if not positive.empty else 0
    mapped = set()
    for feature in geo["features"]:
        zone = int(feature["properties"]["locationid"])
        row = lookup.get(zone)
        props = {"locationid": zone, "name": feature["properties"].get("zone", "Zone"),
                 "borough": feature["properties"].get("borough", ""),
                 "value_display": "Aucun agrégat dans la sélection", "color": [66, 87, 104, 95]}
        if row is not None and pd.notna(row.get(metric)):
            value = float(row[metric]);mapped.add(zone)
            fraction = math.log1p(max(value, 0)) / math.log1p(high) if metric == "trips" and high > 0 else (value / high if high > 0 else 0)
            fraction = min(1, max(0, fraction))
            props["color"] = [int(35 + 192 * fraction), int(113 + 77 * fraction), int(135 - 54 * fraction), 220]
            props["value_display"] = f"{value:,.0f} courses" if metric == "trips" else f"{value:,.2f} {'min' if metric == 'duration' else 'USD'}"
        feature["properties"] = props
    layer = pdk.Layer("GeoJsonLayer", geo, id="taxi-zones", pickable=True,
        stroked=True, filled=True, get_fill_color="properties.color", get_line_color=[174, 203, 210, 100],
        line_width_min_pixels=0.4, auto_highlight=True, highlight_color=[255, 255, 255, 70])
    # Initial camera only, not invented coordinates for zones; polygons are genuine.
    deck = pdk.Deck(layers=[layer], map_provider="carto" if tile_background else None,
        map_style="light" if tile_background else None,
        initial_view_state=pdk.ViewState(latitude=40.70, longitude=-73.98, zoom=9.3, pitch=0),
        tooltip={"html": "<b>{properties.name}</b><br/>{properties.borough} · zone {properties.locationid}<br/>{properties.value_display}",
                 "style": {"backgroundColor": "#123546", "color": "white", "fontSize": "13px"}})
    return deck, len(mapped)
