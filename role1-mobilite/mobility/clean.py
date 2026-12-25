"""Étape 2: nettoyage par lots et remplacement atomique de chaque mois."""
from collections import Counter
from io import StringIO
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from .common import *
from .ingest import REQUIRED

MIN_FARE = float(os.getenv("MIN_FARE", "0"))
MAX_FARE = float(os.getenv("MAX_FARE", "500"))
MAX_DURATION = float(os.getenv("MAX_DURATION_MIN", "180"))
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "200000"))
COLUMNS = ["source_month", "source_row", "pickup_ts", "dropoff_ts", "pickup_zone",
           "dropoff_zone", "trip_distance", "fare_amount", "tip_amount", "duration_min"]
ARROW_SCHEMA = pa.schema([
    ("source_month", pa.date32()), ("source_row", pa.int64()),
    ("pickup_ts", pa.timestamp("us")), ("dropoff_ts", pa.timestamp("us")),
    ("pickup_zone", pa.int32()), ("dropoff_zone", pa.int32()),
    ("trip_distance", pa.float64()), ("fare_amount", pa.float64()),
    ("tip_amount", pa.float64()), ("duration_min", pa.float64())
])
if not 0 <= MIN_FARE <= MAX_FARE or MAX_DURATION <= 0 or BATCH_SIZE <= 0:
    raise ValueError("Bornes de nettoyage invalides")

def clean_batch(frame, month, zone_ids, offset):
    start, end = month_bounds(month)
    pickup = pd.to_datetime(frame.tpep_pickup_datetime, errors="coerce")
    dropoff = pd.to_datetime(frame.tpep_dropoff_datetime, errors="coerce")
    duration = (dropoff - pickup).dt.total_seconds() / 60
    distance = pd.to_numeric(frame.trip_distance, errors="coerce")
    fare = pd.to_numeric(frame.fare_amount, errors="coerce")
    tip = pd.to_numeric(frame.tip_amount, errors="coerce")
    pu = pd.to_numeric(frame.PULocationID, errors="coerce")
    do = pd.to_numeric(frame.DOLocationID, errors="coerce")
    # Causes exclusives, classées par priorité, pour ne jamais compter deux fois un rejet.
    checks = [
        ("date_invalide_ou_hors_mois", pickup.isna() | dropoff.isna() | (pickup < start) | (pickup >= end)),
        ("duree_invalide", ~duration.between(0, MAX_DURATION, inclusive="right")),
        ("distance_invalide", ~np.isfinite(distance) | (distance < 0)),
        ("tarif_hors_bornes", ~fare.between(MIN_FARE, MAX_FARE)),
        ("zone_invalide", ~pu.isin(zone_ids) | ~do.isin(zone_ids)),
    ]
    reject = np.zeros(len(frame), dtype=bool)
    reasons = {}
    for name, invalid in checks:
        invalid = np.asarray(invalid.fillna(True) if hasattr(invalid,"fillna") else invalid, dtype=bool)
        reasons[name] = int((invalid & ~reject).sum())
        reject |= invalid
    keep = ~reject
    valid_tip = tip.where(tip.between(0, MAX_FARE))
    out = pd.DataFrame({
        "source_month": start.date(), "source_row": np.arange(offset, offset + len(frame)),
        "pickup_ts": pickup, "dropoff_ts": dropoff, "pickup_zone": pu,
        "dropoff_zone": do, "trip_distance": distance, "fare_amount": fare,
        "tip_amount": valid_tip, "duration_min": duration,
    }).loc[keep, COLUMNS].copy()
    out[["pickup_zone", "dropoff_zone"]] = out[["pickup_zone", "dropoff_zone"]].astype("int32")
    return out, reasons, int((keep & valid_tip.isna()).sum())

def process_month(month, zones, conn=None):
    from psycopg.types.json import Jsonb
    start, _ = month_bounds(month)
    received, accepted, invalid_tips = 0, 0, 0
    reasons = Counter()
    # Include transformation parameters and reference data in the checkpoint.
    # A raw-file checksum alone would incorrectly skip changed cleaning rules.
    def fingerprint(raw_digest):
        return hashlib.sha256(json.dumps([raw_digest, sorted(zones), MIN_FARE,
            MAX_FARE, MAX_DURATION, "clean-v2"], sort_keys=True).encode()).hexdigest()
    if conn is not None:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("clean:"+month,))
        info = s3_client().head_object(Bucket=BUCKET, Key=filename(month))
        remote_digest = info.get("Metadata", {}).get("sha256")
        previous = conn.execute("SELECT source_sha256,rows_accepted FROM mobility.quality WHERE source_month=%s", (start.date(),)).fetchone()
        if remote_digest and previous and previous[0] == fingerprint(remote_digest):
            count = conn.execute("SELECT count(*) FROM mobility.clean_trips WHERE source_month=%s", (start.date(),)).fetchone()[0]
            if count == previous[1]:
                LOG.info("clean %s unchanged; skipped", month)
                return dict(month=month, skipped=True, accepted=count)
    with raw_file(filename(month)) as raw:
        raw_digest = sha256(raw)
        digest = fingerprint(raw_digest)
        if conn is None:
            checkpoint = ROOT / "quality" / f"{month}.json"
            existing = ROOT / "clean" / filename(month)
            if checkpoint.is_file() and existing.is_file():
                previous = json.loads(checkpoint.read_text())
                if previous.get("source_sha256") == digest and pq.ParquetFile(existing).metadata.num_rows == previous["accepted"]:
                    LOG.info("clean %s unchanged; skipped", month)
                    return {**previous, "skipped": True}
        parquet = pq.ParquetFile(raw)
        target = ROOT / "clean" / filename(month)
        tmp = target.with_suffix(".tmp.parquet")
        writer = None
        try:
            if conn is None:
                target.parent.mkdir(parents=True, exist_ok=True)
                writer = pq.ParquetWriter(tmp, ARROW_SCHEMA, compression="zstd")
            else:
                conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("clean:"+month,))
                conn.execute("DELETE FROM mobility.clean_trips WHERE source_month=%s", (start.date(),))
            for batch in parquet.iter_batches(batch_size=BATCH_SIZE, columns=sorted(REQUIRED)):
                frame = batch.to_pandas()
                out, stats, n_invalid_tip = clean_batch(frame, month, zones, received)
                received += len(frame)
                accepted += len(out)
                invalid_tips += n_invalid_tip
                reasons.update(stats)
                if writer is not None:
                    writer.write_table(pa.Table.from_pandas(out, schema=ARROW_SCHEMA, preserve_index=False))
                elif len(out):
                    buf = StringIO()
                    out.to_csv(buf, index=False, header=False, na_rep="")
                    with conn.cursor().copy("COPY mobility.clean_trips (" + ",".join(COLUMNS) + ") FROM STDIN WITH (FORMAT CSV, NULL '')") as copy:
                        copy.write(buf.getvalue())
            if received != parquet.metadata.num_rows or received != accepted + sum(reasons.values()):
                raise AssertionError("Bilan de nettoyage incohérent")
            quality = dict(month=month, received=received, accepted=accepted, rejected=received-accepted,
                           rejection_rate_pct=100*(received-accepted)/received if received else 0,
                           rejection_reasons=dict(reasons), invalid_tips_set_null=invalid_tips,
                           source_sha256=digest, raw_sha256=raw_digest)
            if conn is None:
                writer.close()
                writer = None
                tmp.replace(target)
                write_json(ROOT / "quality" / f"{month}.json", quality)
            else:
                conn.execute("""INSERT INTO mobility.quality
                    (source_month,rows_received,rows_accepted,rows_rejected,rejection_rate,reasons,source_sha256)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT(source_month) DO UPDATE SET rows_received=EXCLUDED.rows_received,
                    rows_accepted=EXCLUDED.rows_accepted, rows_rejected=EXCLUDED.rows_rejected,
                    rejection_rate=EXCLUDED.rejection_rate,reasons=EXCLUDED.reasons,
                    source_sha256=EXCLUDED.source_sha256, loaded_at=now()""",
                    (start.date(), received, accepted, received-accepted, quality["rejection_rate_pct"],
                     Jsonb({"exclusions":dict(reasons), "invalid_tips_set_null":invalid_tips,
                            "raw_sha256":raw_digest}), digest))
            LOG.info("clean %s", json.dumps(quality, ensure_ascii=False))
            if quality["rejection_rate_pct"] > 5:
                LOG.warning("ALERTE qualité: rejet > 5%% pour %s", month)
            return quality
        finally:
            if writer:
                writer.close()
            if conn is None:
                tmp.unlink(missing_ok=True)

def run():
    zones = load_zones()
    zone_ids = set(zones.LocationID)
    if MODE == "local":
        return [process_month(m, zone_ids) for m in MONTHS]
    with db() as conn:
        require_schema(conn)
        with conn.cursor() as cur:
            cur.executemany("""INSERT INTO mobility.zones VALUES (%s,%s,%s,%s)
                ON CONFLICT(zone_id) DO UPDATE SET borough=EXCLUDED.borough,
                zone_name=EXCLUDED.zone_name, service_zone=EXCLUDED.service_zone""",
                [(int(r.LocationID), str(r.Borough), str(r.Zone), None if pd.isna(r.service_zone) else str(r.service_zone))
                 for r in zones.itertuples(index=False)])
        conn.commit()
        result = []
        for m in MONTHS:
            with conn.transaction():
                result.append(process_month(m, zone_ids, conn))
        return result

if __name__ == "__main__":
    run()
