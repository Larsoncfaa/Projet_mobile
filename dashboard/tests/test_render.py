"""AppTest against a real restored warehouse; no synthetic production statistics."""
import json
import os
import time
from datetime import date

from streamlit.testing.v1 import AppTest


def clean(app):
    assert not app.exception, str([x.message for x in app.exception])
    assert not app.error, str([x.value for x in app.error])


def widget(app, kind, label):
    return next(x for x in getattr(app, kind) if x.label == label)


app = AppTest.from_file("/opt/dashboard/app.py").run(timeout=90)
clean(app)
assert app.metric[0].value.replace("\u202f", "") == "10628641", app.metric[0].value
results = ["complete_history_10628641"]
for schema in ["blue", "green"]:
    app.selectbox(key="schema").set_value(schema).run(timeout=90)
    clean(app)
    if schema == "green":
        assert any(x.label.startswith("Green · Pourboire") and x.value != "—" for x in app.metric)
    for page in ["Temporalité", "Territoires", "Prévisions", "Modèle & qualité", "Vue d’ensemble"]:
        started = time.monotonic()
        app.radio(key="section").set_value(page).run(timeout=180)
        clean(app)
        print(schema + ":" + page + " PASS " + str(round(time.monotonic() - started, 2)) + "s", flush=True)
        if page == "Territoires": assert len(app.get("deck_gl_json_chart")) == 1
        if page == "Prévisions":
            assert len(app.dataframe[0].value) == 168
            assert any("avril 2025" in x.value for x in app.markdown)
        if page == "Modèle & qualité":
            scores = {x.label: x.value for x in app.metric}
            assert scores["Modèle · MAE"] == "3,748 courses"
            assert scores["Lignes reçues"].replace("\u202f", "") == "11198026"
        results.append(schema + ":" + page)

# UI filters must match independent SQL, not just appear on screen.
widget(app, "selectbox", "Secteur").set_value("Manhattan").run(timeout=90)
widget(app, "date_input", "Période historique").set_value((date(2025, 3, 1), date(2025, 3, 31))).run(timeout=90)
widget(app, "slider", "Heures de prise en charge").set_value((8, 10)).run(timeout=90)
widget(app, "selectbox", "Jours").set_value("Du lundi au vendredi").run(timeout=90)
clean(app)
import data_access as db
with db.connect() as connection:
    expected = connection.execute("""SELECT sum(h.trip_count) FROM green.hourly_indicators h
        JOIN mobility.zones z USING(zone_id) WHERE z.borough='Manhattan'
        AND hour >= '2025-03-01' AND hour < '2025-04-01'
        AND extract(isodow FROM hour) BETWEEN 1 AND 5 AND extract(hour FROM hour) BETWEEN 8 AND 10""").fetchone()[0]
assert app.metric[0].value.replace("\u202f", "") == str(expected)
results.append("filters_match_independent_sql")

widget(app, "selectbox", "Type de service").set_value("EWR").run(timeout=90)
clean(app)
assert app.info and any("Aucune observation" in x.value for x in app.info)
results.append("empty_filter_state")

app = AppTest.from_file("/opt/dashboard/app.py").run(timeout=90)
widget(app, "multiselect", "Zones de départ").set_value([1]).run(timeout=90)
app.radio(key="section").set_value("Prévisions").run(timeout=90)
clean(app)
assert len(app.dataframe[0].value) == 168
results.append("single_zone_forecast_168_hours")
print(json.dumps({"render_checks": results, "success": True}))
