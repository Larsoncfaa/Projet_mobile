"""NYC mobility observatory. All warehouse access is strictly read-only."""
import os

import altair as alt
import pandas as pd
import streamlit as st

import data_access as db
import visuals as charts
from ui import CSS, date_label, metric, number, pill, section

st.set_page_config(page_title="NYC · Observatoire de mobilité", page_icon="◈", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)


def download(data, name):
    st.download_button("Télécharger les données affichées · CSV", data.to_csv(index=False).encode("utf-8-sig"),
                       file_name=name, mime="text/csv")


def overview(data, territories, totals):
    columns = st.columns(4)
    with columns[0]: metric("Courses observées", totals["trips"], help="Toutes les lignes du périmètre, sans limite de 10 000 lignes.")
    with columns[1]: metric("Tarif moyen", totals["fare"], "USD", 2, "Moyenne pondérée par le nombre de courses ; hors pourboire.")
    with columns[2]: metric("Durée moyenne", totals["duration"], "min", 1)
    with columns[3]: metric("Zones de départ actives", totals["zones"])
    if schema == "green":
        metric("Green · Pourboire moyen renseigné", tip_mean, "USD", 2,
               "Calcul exact sur les pourboires non nuls de la sélection ; les valeurs SQL NULL sont exclues du dénominateur.")
    st.write("")
    left, right = st.columns([1.7, 1], gap="large")
    with left:
        section("Le rythme de la ville", "Nombre de courses par jour · période historique sélectionnée")
        st.altair_chart(charts.timeline(db.rollup(data)), width="stretch")
    with right:
        section("Les principaux pôles de départ", "10 premières zones · nombre de courses")
        st.altair_chart(charts.ranking(territories), width="stretch")
    if not data.empty:
        by_hour = data.groupby("hour").trip_count.sum()
        peak = by_hour.idxmax()
        st.markdown(f'<div class="insight"><b>Pic observé : {number(by_hour.max())} courses</b> '
                    f'le {date_label(peak)} à {peak:%H} h, sur les zones sélectionnées. '
                    f'{number(totals["observed_days"])} jours présentent des observations dans ce périmètre.</div>', unsafe_allow_html=True)
    st.caption("Les tarifs et durées sont pondérés par les volumes de courses. Les données décrivent les prises en charge, pas les trajets entre deux zones.")


def temporal(data):
    section("Comprendre les variations de mobilité", "Heures civiles locales de New York · aucune conversion vers le fuseau du navigateur")
    frequency = st.radio("Granularité", ["Jour", "Heure"], horizontal=True)
    rolled = db.rollup(data, "D" if frequency == "Jour" else "h")
    st.altair_chart(charts.timeline(rolled), width="stretch")
    section("Quand se concentre la demande ?", "Courses cumulées par jour de semaine et heure, sur toute la sélection ; ce ne sont pas des moyennes par jour.")
    st.altair_chart(charts.calendar_heatmap(data), width="stretch")
    left, right = st.columns(2)
    with left:
        section("Tarif moyen", "USD par course · pondération par le nombre de courses")
        st.altair_chart(charts.timeline(rolled, "fare", "USD / course"), width="stretch")
    with right:
        section("Durée moyenne", "Minutes par course · pondération par le nombre de courses")
        st.altair_chart(charts.timeline(rolled, "duration", "Minutes / course"), width="stretch")
    download(rolled, "mobilite_temporelle.csv")


def geographic(territories):
    section("Une lecture territoriale de la demande", "Survolez une zone pour connaître sa valeur. Faites glisser et zoomez pour explorer New York.")
    options = {"Courses": "trips", "Tarif moyen · USD": "fare", "Durée moyenne · min": "duration"}
    if schema == "green" and "tip" in territories:
        options["Pourboire moyen · USD"] = "tip"
    selection = st.selectbox("Indicateur cartographique", list(options))
    tiles = st.checkbox("Afficher un fond de carte en ligne (accès Internet nécessaire)", value=False)
    deck, mapped = charts.map_deck(territories, options[selection], tiles)
    if deck is None:
        st.info("Contours géographiques indisponibles ; les classements ci-dessous restent accessibles.")
    else:
        st.pydeck_chart(deck, height=530, key="nyc_zones", alt="Carte interactive des véritables zones de taxi NYC TLC")
        st.caption(f"{mapped} zones avec une valeur cartographiable sur {len(territories)} zones actives. "
                   "Les zones sans contour ou sans valeur restent incluses dans les KPI. Gris : aucune valeur dans la sélection. "
                   "L'intensité des volumes suit une échelle logarithmique ; les moyennes suivent une échelle linéaire.")
    st.caption("Source géographique : NYC Open Data / NYC TLC, jeu NYC Taxi Zones (263 entités, 260 identifiants distincts). "
               "[Consulter la source officielle](https://data.cityofnewyork.us/Transportation/NYC-Taxi-Zones/8meu-9t5y). "
               "Les identifiants 57, 104, 105, 264 et 265 ne sont pas présents dans cette source. "
               "Les fragments partageant un identifiant gardent le même indicateur, sans être additionnés. Les contours sont embarqués dans l'image.")
    left, right = st.columns([1, 1.3])
    with left:
        section("Classement des zones", selection)
        st.altair_chart(charts.ranking(territories, options[selection], selection), width="stretch")
    with right:
        section("Détail territorial", "Toutes les zones de la sélection · tri et recherche dans le tableau")
        display = territories.rename(columns={"zone_id": "ID", "zone_name": "Zone", "borough": "Secteur",
            "service_zone": "Service", "trips": "Courses", "fare": "Tarif moyen (USD)",
            "duration": "Durée moyenne (min)", "tip": "Pourboire moyen (USD)"})
        st.dataframe(display, hide_index=True, width="stretch")
    download(territories, "mobilite_zones.csv")


def forecasts(history, runs):
    section("Anticiper la demande", "Prévisions historiques enregistrées, pas une prévision de la semaine actuelle.")
    if runs.empty:
        st.info("Aucune prévision enregistrée dans l'entrepôt.")
        return
    index = st.selectbox("Campagne de prévision", list(range(len(runs))),
        format_func=lambda i: f"{date_label(runs.iloc[i].forecast_origin)} · {runs.iloc[i].model_version}")
    run = runs.iloc[index]
    full = db.load_forecasts(run.forecast_origin, run.model_version)
    forecast = db.select_rows(full, zone_ids=zone_ids, weekdays=weekdays, hours=hours)
    st.markdown(f'<div class="forecast-note"><b>{date_label(run.first_hour)} → {date_label(run.last_hour)}</b> '
        f'· {int(run.hours)} heures enregistrées. Les prévisions concernent <b>avril 2025</b> pour la campagne actuellement disponible, '
        'et non la semaine actuelle. Le filtre de période historique ne déplace pas cet horizon ; les filtres de zones, jours et heures s’appliquent.</div>', unsafe_allow_html=True)
    if forecast.empty:
        st.info("Aucune prévision pour ces filtres.")
        return
    daily = forecast.groupby(forecast.hour.dt.normalize()).prediction.sum()
    columns = st.columns(min(7, len(daily)))
    for column, (day, value) in zip(columns, daily.items()):
        with column:
            st.markdown(f'<div class="day-card"><small>{date_label(day)}</small><strong>{number(value)}</strong><small>courses prévues</small></div>', unsafe_allow_html=True)
    metric("Demande prévue · sélection", forecast.prediction.sum(), "courses", help="Somme des prédictions horaires par zone. Les volumes prédits peuvent être décimaux.")
    grouped = forecast.groupby("hour")[["prediction", "baseline_prediction"]].sum().reset_index()
    lines = grouped.melt(id_vars="hour", var_name="series", value_name="value")
    lines["series"] = lines.series.map({"prediction": "Modèle", "baseline_prediction": "Baseline saisonnière"})
    show_history = st.checkbox("Comparer avec les sept jours historiques précédant la prévision", value=True)
    if show_history:
        origin = pd.Timestamp(run.forecast_origin)
        previous = db.select_rows(history, (origin - pd.Timedelta(days=7)).date(),
            (origin - pd.Timedelta(days=1)).date(), zone_ids, weekdays, hours)
        observed = previous.groupby("hour").trip_count.sum().reset_index().rename(columns={"trip_count": "value"})
        observed["series"] = "Observations"
        lines = pd.concat([observed, lines], ignore_index=True)
    st.altair_chart(charts.comparison(lines, run.forecast_origin), width="stretch")
    st.caption("Trait vertical : origine de prévision. Le contexte historique utilise les sept jours précédents, indépendamment du filtre de période historique. "
        "Les observations et les prévisions gardent leurs dates réelles ; aucune observation d'avril ni intervalle de confiance n'est disponible.")
    st.dataframe(grouped.rename(columns={"hour": "Heure locale", "prediction": "Modèle (courses)",
        "baseline_prediction": "Baseline (courses)"}), hide_index=True, width="stretch", height=240)
    download(forecast, "previsions_avril_2025.csv")


def model_quality(evaluations, quality):
    model_tab, quality_tab = st.tabs(["Performance du modèle", "Qualité & traçabilité"])
    with model_tab:
        section("Une évaluation hors apprentissage", "Scores globaux archivés ; ils ne sont pas recalculés pour les filtres de zones, dates ou heures.")
        if evaluations.empty:
            st.info("Aucune évaluation du modèle enregistrée.")
        else:
            idx = st.selectbox("Évaluation", list(range(len(evaluations))),
                format_func=lambda i: f"{date_label(evaluations.iloc[i].forecast_origin)} · {evaluations.iloc[i].model_version}")
            result = evaluations.iloc[idx]
            scores = result.metrics
            model = scores.get("selected_model", {})
            baseline = scores.get("baseline", {})
            columns = st.columns(4)
            for column, name, key, values in [(columns[0], "Modèle · MAE", "mae", model),
                    (columns[1], "Baseline · MAE", "mae", baseline), (columns[2], "Modèle · RMSE", "rmse", model),
                    (columns[3], "Baseline · RMSE", "rmse", baseline)]:
                with column: metric(name, values.get(key), "courses", 3)
            st.caption("MAE : erreur absolue moyenne. RMSE : erreur quadratique moyenne, plus sensible aux grands écarts. "
                "Unité : courses par zone et par heure ; plus faible = meilleur.")
            rows = [{"Mesure": key.upper(), "Série": label, "Erreur": values.get(key)}
                for key in ["mae", "rmse"] for label, values in [("Modèle", model), ("Baseline", baseline)] if values.get(key) is not None]
            if rows:
                chart = alt.Chart(pd.DataFrame(rows)).mark_bar(cornerRadiusEnd=4).encode(
                    x=alt.X("Erreur:Q", title="Erreur · courses / zone / heure"), y=alt.Y("Mesure:N", title=None),
                    yOffset="Série:N", color=alt.Color("Série:N", scale=alt.Scale(domain=["Modèle", "Baseline"], range=[charts.TEAL, charts.AMBER])),
                    tooltip=["Série:N", "Mesure:N", alt.Tooltip("Erreur:Q", format=".3f")])
                st.altair_chart(charts.finish(chart, 200), width="stretch")
            st.success(f"Réduction de MAE : {number(db.improvement(baseline.get('mae'), model.get('mae')), 2)} % · "
                f"Réduction de RMSE : {number(db.improvement(baseline.get('rmse'), model.get('rmse')), 2)} % par rapport à la baseline.")
            st.write(f"**Test :** {scores.get('test_start', 'Non renseigné')} → {scores.get('test_end', 'Non renseigné')}")
            st.caption(f"{number(scores.get('evaluation_rows'))} couples zone–heure évalués · {scores.get('model_type', result.model_version)}. "
                f"Poids modèle : {scores.get('model_weight', 'Non renseigné')} ; poids baseline : {scores.get('baseline_weight', 'Non renseigné')}.")
            with st.expander("Protocole et paramètres archivés"):
                st.json({key: scores[key] for key in ["train_initial_start", "train_initial_end", "validation_start", "validation_end",
                    "test_start", "test_end", "horizon_hours", "zones", "model_version", "sklearn_version", "local_civil_time"] if key in scores})
    with quality_tab:
        scoped = db.quality_scope(quality, start, end)
        totals = db.quality_totals(scoped)
        section("La qualité avant analyse", "Périmètre : fichiers mensuels complets couvrant la période choisie. Les filtres zone, service, jour et heure ne s'appliquent pas aux rejets.")
        if scoped.empty:
            st.info("Aucun bilan qualité pour cette période.")
            return
        columns = st.columns(4)
        for column, name, value in zip(columns, ["Lignes reçues", "Courses acceptées", "Lignes rejetées", "Taux de rejet"],
                [totals["received"], totals["accepted"], totals["rejected"], totals["rejection_pct"]]):
            with column: metric(name, value, "%" if name == "Taux de rejet" else None, 2 if name == "Taux de rejet" else 0)
        monthly = scoped.assign(Mois=scoped.source_month.dt.strftime("%Y-%m"))
        volumes = monthly.melt(id_vars="Mois", value_vars=["rows_accepted", "rows_rejected"], var_name="Statut", value_name="Lignes")
        volumes["Statut"] = volumes.Statut.map({"rows_accepted": "Acceptées", "rows_rejected": "Rejetées"})
        left, right = st.columns(2)
        with left:
            st.altair_chart(charts.finish(alt.Chart(volumes).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
                x=alt.X("Mois:O", title=None), y=alt.Y("Lignes:Q", title="Lignes"),
                color=alt.Color("Statut:N", scale=alt.Scale(domain=["Acceptées", "Rejetées"], range=[charts.TEAL, charts.AMBER])),
                tooltip=["Mois:O", "Statut:N", alt.Tooltip("Lignes:Q", format=",.0f")])), width="stretch")
        with right:
            section("Taux de rejet mensuel", "% des lignes reçues · seuils de nettoyage du pipeline existant")
            st.altair_chart(charts.finish(alt.Chart(monthly).mark_line(point=True, color=charts.AMBER, strokeWidth=3).encode(
                x=alt.X("Mois:O", title=None), y=alt.Y("rejection_rate:Q", title="Rejet (%)", scale=alt.Scale(zero=True)),
                tooltip=["Mois:O", alt.Tooltip("rejection_rate:Q", title="Rejet (%)", format=".2f")])), width="stretch")
        reasons = {}
        for record in scoped.reasons:
            for reason, count in (record or {}).get("exclusions", {}).items():
                reasons[reason] = reasons.get(reason, 0) + count
        labels = {"zone_invalide": "Zone invalide", "duree_invalide": "Durée invalide", "distance_invalide": "Distance invalide",
                  "tarif_hors_bornes": "Tarif hors bornes", "date_invalide_ou_hors_mois": "Date invalide / hors mois"}
        reason_frame = pd.DataFrame([{"Motif": labels.get(k, k), "Lignes rejetées": v} for k, v in reasons.items()])
        section("Motifs de rejet enregistrés")
        st.dataframe(reason_frame, hide_index=True, width="stretch")
        invalid_tips = sum((r or {}).get("invalid_tips_set_null", 0) for r in scoped.reasons)
        st.caption(f"{number(invalid_tips)} pourboires invalides remplacés par NULL (corrections de champ, distinctes des rejets de lignes). "
            "Le taux global est calculé sur les totaux reçus et rejetés, sans moyenne des pourcentages mensuels.")
        st.dataframe(monthly[["Mois", "rows_received", "rows_accepted", "rows_rejected", "rejection_rate", "loaded_at"]].rename(
            columns={"rows_received": "Reçues", "rows_accepted": "Acceptées", "rows_rejected": "Rejetées",
                     "rejection_rate": "Rejet (%)", "loaded_at": "Chargement (UTC)"}), hide_index=True, width="stretch")
        download(monthly.drop(columns="reasons"), "qualite_mensuelle.csv")


with st.sidebar:
    st.markdown('<div class="brand"><span class="brand-symbol">N</span><div class="brand-name">NYC Mobility<small>URBAN OBSERVATORY</small></div></div>', unsafe_allow_html=True)
    st.caption("PÉRIMÈTRE D’ANALYSE")
    default_schema = os.getenv("AGG_SCHEMA", "blue")
    if default_schema not in db.SCHEMAS:
        st.error("AGG_SCHEMA doit valoir blue ou green.")
        st.stop()
    schema = st.selectbox("Version des agrégats", db.SCHEMAS, index=db.SCHEMAS.index(default_schema),
        format_func=lambda x: "Blue · socle métier" if x == "blue" else "Green · avec pourboires", key="schema")

try:
    with st.spinner("Lecture de l'entrepôt…"):
        zones, quality, runs, evaluations = db.load_catalog()
        history = db.load_history(schema)
except Exception:
    st.error("L'entrepôt est momentanément inaccessible. Vérifiez la connexion PostgreSQL et les droits de lecture du dashboard.")
    st.stop()
if history.empty:
    st.info("Aucun indicateur historique disponible pour cette version.")
    st.stop()

with st.sidebar:
    minimum, maximum = history.hour.min().date(), history.hour.max().date()
    period = st.date_input("Période historique", (minimum, maximum), min_value=minimum, max_value=maximum, format="DD/MM/YYYY")
    if len(period) != 2:
        st.info("Choisissez une date de début et une date de fin.")
        st.stop()
    start, end = period
    borough = st.selectbox("Secteur", ["Tous"] + sorted(zones.borough.unique().tolist()))
    service = st.selectbox("Type de service", ["Tous"] + sorted(zones.service_zone.unique().tolist()))
    available = zones.copy()
    if borough != "Tous": available = available[available.borough == borough]
    if service != "Tous": available = available[available.service_zone == service]
    zone_labels = {int(row.zone_id): f"{row.zone_name} · {row.borough} · {row.zone_id}" for row in available.itertuples()}
    chosen = st.multiselect("Zones de départ", list(zone_labels), format_func=zone_labels.get, help="Aucune sélection : toutes les zones du secteur et du service choisis.")
    zone_ids = chosen or available.zone_id.astype(int).tolist()
    day_kind = st.selectbox("Jours", ["Tous les jours", "Du lundi au vendredi", "Week-end"])
    weekdays = list(range(7)) if day_kind == "Tous les jours" else (list(range(5)) if day_kind == "Du lundi au vendredi" else [5, 6])
    hours = st.slider("Heures de prise en charge", 0, 23, (0, 23), format="%d h")
    st.caption("Les filtres de dates portent sur l'historique. L'horizon de prévision reste celui enregistré dans l'entrepôt.")
    if st.button("Actualiser les données en cache"):
        st.cache_data.clear()
        st.rerun()
    st.divider()
    st.caption("Version interface 1.3.0 · Lecture seule\n\nDonnées NYC TLC · 2025\n\nBlue/Green : même périmètre, Green ajoute le pourboire moyen.")

filtered = db.select_rows(history, start, end, zone_ids, weekdays, hours)
tip_data, tip_mean = None, None
if schema == "green" and not filtered.empty:
    try:
        tip_data = db.tips_from_complete_aggregates(history, filtered, quality, db.complete_tip_months())
        if tip_data is None:
            tip_data = db.load_tips(start, end, tuple(zone_ids), tuple(weekdays), hours)
        denominator = tip_data.tip_n.sum()
        tip_mean = float(tip_data.tip_sum.sum() / denominator) if denominator else None
    except Exception:
        st.warning("Le détail des pourboires est momentanément indisponible ; les autres indicateurs restent consultables.")
territories = db.zone_summary(filtered, zones, tip_data)
totals = db.summarize(filtered)

st.markdown('<div class="hero"><div class="eyebrow">New York City · Aide à la décision</div><h1>Observatoire de la mobilité urbaine</h1><p>Comprendre les déplacements, explorer les territoires et anticiper la demande à partir des données réelles de taxi de New York.</p></div>', unsafe_allow_html=True)
st.markdown('<div class="pills">' + pill(f"{schema.upper()} · agrégats horaires", "green" if schema == "green" else "")
    + pill(f"Historique : {date_label(start)} → {date_label(end)}")
    + pill("Prévisions : avril 2025 · pas la semaine actuelle", "amber") + '</div>', unsafe_allow_html=True)
page = st.radio("Navigation", ["Vue d’ensemble", "Temporalité", "Territoires", "Prévisions", "Modèle & qualité"],
                horizontal=True, label_visibility="collapsed", key="section")
if filtered.empty and page not in ["Prévisions", "Modèle & qualité"]:
    st.info("Aucune observation pour ce périmètre. Élargissez la période, les zones ou les heures sélectionnées.")
elif page == "Vue d’ensemble": overview(filtered, territories, totals)
elif page == "Temporalité": temporal(filtered)
elif page == "Territoires": geographic(territories)
elif page == "Prévisions":
    try: forecasts(history, runs)
    except Exception:
        st.error("Les prévisions ne peuvent pas être chargées. Les observations historiques restent disponibles.")
else: model_quality(evaluations, quality)

st.markdown('<div class="footer">NYC MOBILITY OBSERVATORY · Source : NYC TLC / entrepôt du projet · '
    'Heures civiles locales de New York · Montants en USD · Période des données distincte de la date de chargement.</div>', unsafe_allow_html=True)
