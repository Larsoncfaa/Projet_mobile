import numpy as np
import pandas as pd
from mobility.clean import clean_batch
from mobility.aggregate import partial_aggregate, combine
from mobility.train import feature_matrix, HORIZON, LAGS, metrics


def test_clean_exclusions_and_row_ids():
    start=pd.Timestamp("2025-01-01 08:00")
    f=pd.DataFrame({
        "tpep_pickup_datetime": [start]*6,
        "tpep_dropoff_datetime": [start+pd.Timedelta(minutes=15),start,start+pd.Timedelta(minutes=5),
                                  start+pd.Timedelta(minutes=5),start+pd.Timedelta(minutes=5),start+pd.Timedelta(minutes=30)],
        "PULocationID":[1,1,1,1,999,1],"DOLocationID":[2]*6,
        "trip_distance":[3,1,-1,2,2,4],"fare_amount":[10,5,5,-3,5,20],"tip_amount":[2,0,0,0,0,-1]})
    out,counts,tips=clean_batch(f,"2025-01",{1,2},100)
    assert len(out)==2
    assert list(out.source_row)==[100,105]
    assert list(out.duration_min)==[15,30]
    assert sum(counts.values())==4
    assert counts["duree_invalide"]==counts["distance_invalide"]==counts["tarif_hors_bornes"]==counts["zone_invalide"]==1
    assert tips==1 and pd.isna(out.tip_amount.iloc[1])
    assert out.equals(clean_batch(f,"2025-01",{1,2},100)[0])


def test_clean_month_strict():
    f=pd.DataFrame({"tpep_pickup_datetime":pd.to_datetime(["2025-02-01","2025-01-31 23:59:00"],format="mixed"),
                     "tpep_dropoff_datetime":pd.to_datetime(["2025-02-01 00:10","2025-02-01 00:10"]),
                     "PULocationID":[1,1],"DOLocationID":[1,1],"trip_distance":[1,1],
                     "fare_amount":[10,10],"tip_amount":[0,0]})
    out,reasons,_=clean_batch(f,"2025-01",{1},0)
    assert len(out)==1 and out.source_row.iloc[0]==1
    assert reasons["date_invalide_ou_hors_mois"]==1


def test_aggregate_weighted_means_and_versions():
    h=pd.Timestamp("2025-01-01 08:00")
    f=pd.DataFrame({"pickup_ts":[h,h,h,h],"pickup_zone":[1,1,1,1],
                    "duration_min":[5,10,15,30],"fare_amount":[5,10,15,30],"tip_amount":[1,2,None,6]})
    parts=[partial_aggregate(f.iloc[:1]),partial_aggregate(f.iloc[1:])]
    blue=combine(parts,"blue")
    green=combine(parts,"green")
    assert blue.equals(green[blue.columns])
    assert len(blue)==1 and blue.trip_count.iloc[0]==4
    assert blue.avg_duration_min.iloc[0]==15
    assert green.avg_tip_amount.iloc[0]==3


def test_features_are_known_at_forecast_origin():
    n=1200
    hours=pd.date_range("2025-01-01",periods=n+HORIZON,freq="h")
    zones=np.array([1,2])
    counts=np.arange(n*2,dtype=np.float32).reshape(n,2)
    future=np.arange(n,n+HORIZON)
    X=feature_matrix(hours,zones,counts,future)
    assert len(X)==HORIZON*len(zones)
    # Changer les cibles de la semaine évaluée ne doit modifier aucune feature.
    origin=n-HORIZON
    holdout=np.arange(origin,n)
    before=feature_matrix(hours,zones,counts,holdout)
    changed=counts.copy()
    changed[origin:]=999999
    after=feature_matrix(hours,zones,changed,holdout)
    assert np.array_equal(before,after)
    assert np.array_equal(X[:,8],counts[future-HORIZON].reshape(-1))


def test_metrics_known_values():
    m=metrics([0,2],[1,2])
    assert m["mae"]==0.5 and np.isclose(m["rmse"],np.sqrt(.5))


def test_clean_checkpoint_invalidated_by_rules(tmp_path, monkeypatch):
    import json
    import pyarrow as pa
    import pyarrow.parquet as pq
    import mobility.clean as clean
    from contextlib import contextmanager
    start = pd.Timestamp("2025-01-01")
    raw = tmp_path / "input.parquet"
    frame = pd.DataFrame(dict(tpep_pickup_datetime=[start],
        tpep_dropoff_datetime=[start+pd.Timedelta(minutes=10)],
        PULocationID=[1], DOLocationID=[2], trip_distance=[1.],
        fare_amount=[10.], tip_amount=[2.]))
    pq.write_table(pa.Table.from_pandas(frame), raw)
    @contextmanager
    def source(name):
        yield raw
    monkeypatch.setattr(clean, "ROOT", tmp_path)
    monkeypatch.setattr(clean, "raw_file", source)
    first = clean.process_month("2025-01", {1, 2})
    checkpoint = tmp_path / "quality" / "2025-01.json"
    before = checkpoint.read_bytes()
    assert clean.process_month("2025-01", {1, 2})["skipped"]
    assert checkpoint.read_bytes() == before
    monkeypatch.setattr(clean, "MAX_FARE", 5.)
    changed = clean.process_month("2025-01", {1, 2})
    assert changed["accepted"] == 0
    assert first["source_sha256"] != changed["source_sha256"]
    assert json.loads(checkpoint.read_text())["accepted"] == 0
