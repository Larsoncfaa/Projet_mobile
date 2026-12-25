"""Étape 3: agrégations horaires Blue V1 et Green V2."""
import json
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from .common import *

BASE_COLUMNS = ["hour", "zone_id", "trip_count", "avg_duration_min", "avg_fare_amount"]

def partial_aggregate(frame):
    f = frame.assign(hour=frame.pickup_ts.dt.floor("h"), zone_id=frame.pickup_zone)
    return f.groupby(["hour", "zone_id"], sort=False).agg(
        trip_count=("duration_min","size"), duration_sum=("duration_min","sum"),
        fare_sum=("fare_amount","sum"), tip_sum=("tip_amount","sum"),
        tip_count=("tip_amount","count")).reset_index()

def combine(parts, schema):
    out = pd.concat(parts, ignore_index=True).groupby(["hour","zone_id"], as_index=False).sum()
    out["avg_duration_min"] = out.duration_sum / out.trip_count
    out["avg_fare_amount"] = out.fare_sum / out.trip_count
    out["avg_tip_amount"] = out.tip_sum / out.tip_count.replace(0, np.nan)
    return out[BASE_COLUMNS + (["avg_tip_amount"] if schema == "green" else [])]

def local_month(month):
    quality = json.loads((ROOT / "quality" / f"{month}.json").read_text())
    checkpoint = ROOT / SCHEMA / f"{month}.json"
    output = ROOT / SCHEMA / f"{month}.csv"
    if checkpoint.is_file() and output.is_file():
        previous = json.loads(checkpoint.read_text())
        if previous.get("source_sha256") == quality["source_sha256"]:
            frame = pd.read_csv(output)
            if len(frame) == previous["row_count"] and frame.trip_count.sum() == quality["accepted"]:
                LOG.info("aggregate %s %s unchanged; skipped", SCHEMA, month)
                return {**previous, "skipped": True}
    p = pq.ParquetFile(ROOT / "clean" / filename(month))
    parts = [partial_aggregate(batch.to_pandas())
             for batch in p.iter_batches(batch_size=250000, columns=["pickup_ts","pickup_zone",
                         "duration_min","fare_amount","tip_amount"])]
    out = combine(parts, SCHEMA) if parts else pd.DataFrame(columns=BASE_COLUMNS + (["avg_tip_amount"] if SCHEMA=="green" else []))
    total = int(out.trip_count.sum())
    if total != quality["accepted"] or out.duplicated(["hour","zone_id"]).any():
        raise AssertionError("Agrégation incohérente")
    write_csv(ROOT / SCHEMA / f"{month}.csv", out, float_format="%.10f")
    meta = dict(month=month, schema=SCHEMA, row_count=len(out), trip_count=total,
                source_sha256=quality["source_sha256"])
    write_json(ROOT / SCHEMA / f"{month}.json", meta)
    LOG.info("aggregate %s", json.dumps(meta))
    return meta

def pg_month(month, conn):
    from psycopg import sql
    start, end = month_bounds(month)
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("clean:"+month,))
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("aggregate:"+SCHEMA+":"+month,))
    quality = conn.execute("SELECT rows_accepted,source_sha256 FROM mobility.quality WHERE source_month=%s", (start.date(),)).fetchone()
    if quality is None:
        raise RuntimeError("Nettoyage absent: "+month)
    target = sql.Identifier(SCHEMA, "hourly_indicators")
    previous = conn.execute("SELECT source_sha256,row_count,trip_count FROM mobility.aggregate_runs WHERE target_schema=%s AND source_month=%s", (SCHEMA,start.date())).fetchone()
    if previous and previous[0] == quality[1]:
        actual = conn.execute(sql.SQL("SELECT count(*),COALESCE(sum(trip_count),0) FROM {} WHERE hour >= %s AND hour < %s").format(target), (start.to_pydatetime(),end.to_pydatetime())).fetchone()
        if actual == previous[1:] and actual[1] == quality[0]:
            LOG.info("aggregate %s %s unchanged; skipped", SCHEMA, month)
            return dict(month=month, schema=SCHEMA, skipped=True, row_count=actual[0], trip_count=int(actual[1]))
    conn.execute(sql.SQL("DELETE FROM {} WHERE hour >= %s AND hour < %s").format(target),
                 (start.to_pydatetime(), end.to_pydatetime()))
    extra_col = sql.SQL(",avg_tip_amount") if SCHEMA == "green" else sql.SQL("")
    extra_expr = sql.SQL(",AVG(tip_amount)") if SCHEMA == "green" else sql.SQL("")
    conn.execute(sql.SQL("""
        INSERT INTO {} (hour,zone_id,trip_count,avg_duration_min,avg_fare_amount{})
        SELECT date_trunc('hour',pickup_ts), pickup_zone, COUNT(*), AVG(duration_min), AVG(fare_amount){}
        FROM mobility.clean_trips WHERE source_month=%s GROUP BY 1,2""").format(target, extra_col, extra_expr),
                 (start.date(),))
    rows, total = conn.execute(sql.SQL("SELECT COUNT(*),COALESCE(SUM(trip_count),0) FROM {} WHERE hour >= %s AND hour < %s").format(target),
                              (start.to_pydatetime(), end.to_pydatetime())).fetchone()
    if total != quality[0]:
        raise AssertionError("Totaux nettoyés et agrégés différents")
    conn.execute("""INSERT INTO mobility.aggregate_runs VALUES (%s,%s,%s,%s,%s)
        ON CONFLICT(target_schema,source_month) DO UPDATE SET source_sha256=EXCLUDED.source_sha256,
        row_count=EXCLUDED.row_count,trip_count=EXCLUDED.trip_count""", (SCHEMA,start.date(),quality[1],rows,total))
    meta = dict(month=month, schema=SCHEMA,row_count=rows,trip_count=int(total),source_sha256=quality[1])
    LOG.info("aggregate %s", json.dumps(meta))
    return meta

def run():
    if MODE == "local":
        return [local_month(m) for m in MONTHS]
    with db() as conn:
        require_schema(conn)
        conn.commit()
        results = []
        for m in MONTHS:
            with conn.transaction():
                results.append(pg_month(m, conn))
        return results

if __name__ == "__main__":
    run()
