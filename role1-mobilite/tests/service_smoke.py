"""Test facultatif du mode service: PostgreSQL local + S3 simulé par Moto.
À lancer après téléchargement des données: pip install pgserver moto
DATA_DIR=data python tests/service_smoke.py
Ce test utilise un échantillon, pas les résultats ML complets du projet.
"""
import os
import json
import shutil
import tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pyarrow as pa
import pgserver
from moto import mock_aws

def main():
    raw=Path(os.environ.get("DATA_DIR","data"))/"raw"
    report_path=Path(os.environ.get("SMOKE_REPORT","service-smoke.json")).resolve()
    cols=["tpep_pickup_datetime","tpep_dropoff_datetime","PULocationID","DOLocationID","trip_distance","fare_amount","tip_amount"]
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        ref=root/"input"; ref.mkdir()
        shutil.copy(raw/"taxi_zone_lookup.csv",ref)
        for m in ["01","02","03"]:
            name=f"yellow_tripdata_2025-{m}.parquet"
            # Échantillon déterministe sur tous les lots (environ 1/500 des lignes).
            frame=pd.concat([b.to_pandas().iloc[::500] for b in pq.ParquetFile(raw/name).iter_batches(batch_size=100000,columns=cols)])
            pq.write_table(pa.Table.from_pandas(frame,preserve_index=False),ref/name)
        server=pgserver.get_server(root/"postgres",cleanup_mode="delete")
        os.environ.update(STORAGE_MODE="service",MINIO_ENDPOINT="https://s3.amazonaws.com",
                          MINIO_ACCESS_KEY="smoke",MINIO_SECRET_KEY="smoke",MINIO_BUCKET="raw",
                          DATABASE_URL=server.get_uri("postgres"),INPUT_DIR=str(ref),
                          RESULTS_DIR=str(root/"results"),MONTHS="2025-01,2025-02,2025-03",
                          AGG_SCHEMA="blue",MODEL_THREADS="2")
        from mobility import ingest,clean,aggregate,train
        from mobility.common import db
        def counts():
            with db() as c:
                rows=c.execute("""SELECT (SELECT COUNT(*) FROM mobility.clean_trips),
                (SELECT COUNT(*) FROM blue.hourly_indicators),
                (SELECT COUNT(*) FROM green.hourly_indicators),
                (SELECT SUM(trip_count) FROM blue.hourly_indicators),
                (SELECT SUM(trip_count) FROM green.hourly_indicators),
                (SELECT COUNT(*) FROM mobility.forecasts),
                (SELECT COUNT(*) FROM mobility.model_evaluations)""").fetchone()
                postgres_version=c.execute("SHOW server_version").fetchone()[0]
            return tuple(int(x) for x in rows),postgres_version
        def phases():
            ingest.run()
            q=clean.run()
            aggregate.SCHEMA="blue"; aggregate.run()
            aggregate.SCHEMA="green"; aggregate.run()
            r=train.run()
            return sum(x["accepted"] for x in q),r["zones"]*r["horizon_hours"]
        with mock_aws():
            accepted,n_forecast=phases()
            first,version=counts()
            assert first[0]==first[3]==first[4]==accepted
            assert first[1]==first[2]
            assert first[5]==n_forecast and first[6]==1
            phases()
            second,_=counts()
            assert first==second
            with db() as c:
                d=c.execute("""SELECT COUNT(*) FROM blue.hourly_indicators b FULL JOIN green.hourly_indicators g USING(hour,zone_id)
                  WHERE b.trip_count IS DISTINCT FROM g.trip_count OR ABS(b.avg_duration_min-g.avg_duration_min)>1e-7
                  OR ABS(b.avg_fare_amount-g.avg_fare_amount)>1e-7""").fetchone()[0]
                assert d==0
            report={"status":"PASS","postgres_version":version,"s3_backend":"Moto (simulé; pas MinIO réel)",
                    "fixture":"Échantillon systématique 1/500 des fichiers TLC réels",
                    "clean_rows":first[0],"blue_rows":first[1],"green_rows":first[2],
                    "forecast_rows":first[5],"evaluation_records":first[6],"idempotent":True,
                    "blue_green_differences":d}
            report_path.write_text(json.dumps(report,indent=2)+"\n")
            print(report)
        server.cleanup()

if __name__=="__main__":
    main()
