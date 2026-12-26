"""Read-only warehouse access and business calculations for the observatory."""
import os
from datetime import datetime, time, timedelta

import pandas as pd
import psycopg
from psycopg import sql
import streamlit as st

SCHEMAS = ("blue", "green")
WEEKDAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]


def connect():
    """Enforce read-only transactions even when supplied a bootstrap identity."""
    options = "-c default_transaction_read_only=on -c statement_timeout=30000"
    if os.getenv("DATABASE_URL"):
        return psycopg.connect(os.environ["DATABASE_URL"], options=options, connect_timeout=5)
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "postgres"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "mobility"),
        user=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"],
        options=options, connect_timeout=5,
    )


def schema_name(value):
    if value not in SCHEMAS:
        raise ValueError("Unknown aggregation version")
    return value


def frame(cursor):
    return pd.DataFrame(cursor.fetchall(), columns=[c.name for c in cursor.description])


@st.cache_data(ttl=300, show_spinner=False, max_entries=2)
def load_catalog():
    with connect() as connection:
        zones = frame(connection.execute("SELECT zone_id,borough,zone_name,service_zone FROM mobility.zones ORDER BY zone_id"))
        quality = frame(connection.execute("""SELECT source_month,rows_received,rows_accepted,
            rows_rejected,rejection_rate,reasons,loaded_at FROM mobility.quality ORDER BY source_month"""))
        runs = frame(connection.execute("""SELECT forecast_origin,model_version,count(*) AS rows,
            count(DISTINCT hour) AS hours,count(DISTINCT zone_id) AS zones,
            min(hour) AS first_hour,max(hour) AS last_hour FROM mobility.forecasts
            GROUP BY forecast_origin,model_version ORDER BY forecast_origin DESC,model_version"""))
        evaluations = frame(connection.execute("SELECT forecast_origin,model_version,metrics FROM mobility.model_evaluations ORDER BY forecast_origin DESC"))
    for column in ["borough", "zone_name", "service_zone"]:
        zones[column] = zones[column].fillna("Non renseigné").replace({"nan": "Non renseigné", "Unknown": "Non renseigné"})
    if not quality.empty:
        quality["source_month"] = pd.to_datetime(quality.source_month)
    return zones, quality, runs, evaluations


@st.cache_data(ttl=300, show_spinner=False, max_entries=2)
def load_history(schema):
    schema_name(schema)
    extra = sql.SQL(",avg_tip_amount") if schema == "green" else sql.SQL("")
    with connect() as connection:
        result = frame(connection.execute(sql.SQL("""SELECT hour,zone_id,trip_count,
            avg_duration_min,avg_fare_amount{} FROM {} ORDER BY hour,zone_id""").format(
                extra, sql.Identifier(schema, "hourly_indicators"))))
    result["hour"] = pd.to_datetime(result.hour)
    return result


@st.cache_data(ttl=300, show_spinner=False, max_entries=8)
def load_forecasts(origin, version):
    with connect() as connection:
        result = frame(connection.execute("""SELECT hour,zone_id,prediction,baseline_prediction
            FROM mobility.forecasts WHERE forecast_origin=%s AND model_version=%s ORDER BY hour,zone_id""",
            (origin, version)))
    result["hour"] = pd.to_datetime(result.hour)
    return result


@st.cache_data(ttl=300, show_spinner=False, max_entries=24)
def load_tips(start, end, zone_ids, weekdays, hours):
    """Exact tip means: hourly averages cannot be weighted by trips with NULL tips."""
    with connect() as connection:
        return frame(connection.execute("""SELECT pickup_zone AS zone_id,
            COALESCE(sum(tip_amount),0) AS tip_sum,count(tip_amount) AS tip_n
            FROM mobility.clean_trips WHERE pickup_ts >= %s AND pickup_ts < %s
            AND pickup_zone=ANY(%s) AND (extract(isodow FROM pickup_ts)::int-1)=ANY(%s)
            AND extract(hour FROM pickup_ts) BETWEEN %s AND %s GROUP BY pickup_zone""",
            (datetime.combine(start, time()), datetime.combine(end + timedelta(days=1), time()),
             list(zone_ids), list(weekdays), hours[0], hours[1])))


@st.cache_data(ttl=300, show_spinner=False, max_entries=1)
def complete_tip_months():
    """Pipeline quality proves all accepted tips are present, with matching Green provenance."""
    with connect() as connection:
        return {pd.Timestamp(row[0]).strftime("%Y-%m") for row in connection.execute("""SELECT q.source_month
            FROM mobility.quality q JOIN mobility.aggregate_runs a USING(source_month)
            WHERE a.target_schema='green' AND a.source_sha256=q.source_sha256
            AND a.trip_count=q.rows_accepted AND q.reasons ? 'invalid_tips_set_null'
            AND (q.reasons->>'invalid_tips_set_null')::bigint=0""")}


def tips_from_complete_aggregates(history, filtered, quality, complete_months):
    """Use the Green hourly metric only where its denominator is provably trip_count.

    Otherwise return None so the caller uses actual SUM/COUNT of non-NULL tips.
    """
    months = set(filtered.hour.dt.strftime("%Y-%m"))
    if not months or not months.issubset(complete_months):
        return None
    if filtered.avg_tip_amount.isna().any():
        return None
    history_counts = history.groupby(history.hour.dt.strftime("%Y-%m")).trip_count.sum()
    quality_counts = quality.set_index(quality.source_month.dt.strftime("%Y-%m")).rows_accepted
    if any(month not in quality_counts or history_counts.get(month) != quality_counts[month] for month in months):
        return None
    result = filtered.assign(tip_sum=filtered.avg_tip_amount * filtered.trip_count,
                             tip_n=filtered.trip_count).groupby("zone_id", as_index=False)[["tip_sum", "tip_n"]].sum()
    return result


def select_rows(data, start=None, end=None, zone_ids=None, weekdays=None, hours=(0, 23)):
    mask = pd.Series(True, index=data.index)
    if start is not None:
        mask &= data.hour >= pd.Timestamp(start)
    if end is not None:
        mask &= data.hour < pd.Timestamp(end) + pd.Timedelta(days=1)
    if zone_ids is not None:
        mask &= data.zone_id.isin(zone_ids)
    if weekdays is not None:
        mask &= data.hour.dt.dayofweek.isin(weekdays)
    mask &= data.hour.dt.hour.between(*hours)
    return data.loc[mask].copy()


def weighted_mean(values, weights):
    valid = values.notna() & weights.notna() & (weights > 0)
    denominator = weights.loc[valid].sum()
    return float((values.loc[valid] * weights.loc[valid]).sum() / denominator) if denominator else None


def summarize(data):
    return {
        "trips": int(data.trip_count.sum()), "zones": int(data.zone_id.nunique()),
        "fare": weighted_mean(data.avg_fare_amount, data.trip_count),
        "duration": weighted_mean(data.avg_duration_min, data.trip_count),
        "observed_days": int(data.hour.dt.normalize().nunique()),
    }


def zone_summary(data, zones, tips=None):
    rows = []
    for zone, group in data.groupby("zone_id", sort=False):
        rows.append({"zone_id": int(zone), "trips": int(group.trip_count.sum()),
            "fare": weighted_mean(group.avg_fare_amount, group.trip_count),
            "duration": weighted_mean(group.avg_duration_min, group.trip_count)})
    result = pd.DataFrame(rows, columns=["zone_id", "trips", "fare", "duration"])
    result = result.merge(zones, on="zone_id", how="left")
    if tips is not None and not tips.empty:
        tips = tips.copy()
        tips["tip"] = tips.tip_sum.div(tips.tip_n.where(tips.tip_n > 0))
        result = result.merge(tips[["zone_id", "tip"]], on="zone_id", how="left")
    return result.sort_values("trips", ascending=False)


def rollup(data, frequency="D"):
    if data.empty:
        return pd.DataFrame(columns=["period", "trips", "fare", "duration"])
    rows = []
    for period, group in data.groupby(data.hour.dt.floor(frequency)):
        rows.append({"period": period, "trips": int(group.trip_count.sum()),
            "fare": weighted_mean(group.avg_fare_amount, group.trip_count),
            "duration": weighted_mean(group.avg_duration_min, group.trip_count)})
    return pd.DataFrame(rows)


def quality_scope(quality, start, end):
    if quality.empty:
        return quality.copy()
    return quality.loc[quality.source_month.between(pd.Timestamp(start).to_period("M").start_time,
        pd.Timestamp(end).to_period("M").start_time)].copy()


def quality_totals(quality):
    received = int(quality.rows_received.sum())
    rejected = int(quality.rows_rejected.sum())
    return {"received": received, "accepted": int(quality.rows_accepted.sum()),
        "rejected": rejected, "rejection_pct": 100 * rejected / received if received else None}


def improvement(baseline, model):
    return 100 * (baseline - model) / baseline if baseline is not None and baseline > 0 and model is not None else None
