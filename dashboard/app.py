import os

import pandas as pd
import psycopg
import streamlit as st


SCHEMA = os.getenv("AGG_SCHEMA", "blue")
if SCHEMA not in {"blue", "green"}:
    raise ValueError("AGG_SCHEMA must be blue or green")


def connect():
    if os.getenv("DATABASE_URL"):
        return psycopg.connect(os.environ["DATABASE_URL"])
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "postgres"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "mobility"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


st.set_page_config(page_title="NYC Mobility Observatory", layout="wide")
st.title("NYC Yellow Taxi — mobility observatory")
st.caption(f"Active aggregation schema: {SCHEMA}")

with connect() as connection:
    indicator_columns = ["hour", "zone_id", "trip_count", "avg_duration_min", "avg_fare_amount"]
    if SCHEMA == "green":
        indicator_columns.append("avg_tip_amount")
    aggregate_rows = connection.execute(
        f"""SELECT {', '.join(indicator_columns)}
            FROM {SCHEMA}.hourly_indicators ORDER BY hour DESC LIMIT 10000""",
    ).fetchall()
    aggregates = pd.DataFrame(
        aggregate_rows,
        columns=indicator_columns,
    )
    forecast_rows = connection.execute(
        """SELECT forecast_origin, hour, zone_id, model_version, prediction
           FROM mobility.forecasts ORDER BY forecast_origin DESC, hour LIMIT 10000"""
    ).fetchall()
    forecasts = pd.DataFrame(
        forecast_rows,
        columns=["forecast_origin", "hour", "zone_id", "model_version", "prediction"],
    )

if aggregates.empty:
    st.info("No aggregated trips yet. Run the pipeline first.")
else:
    st.subheader("Most recent hourly indicators")
    st.dataframe(aggregates, width="stretch")
    st.metric("Trips in displayed rows", f"{int(aggregates.trip_count.sum()):,}")

st.subheader("Forecasts")
if forecasts.empty:
    st.info("No forecasts have been produced yet.")
else:
    st.dataframe(forecasts, width="stretch")
