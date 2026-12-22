"""Configuration et interfaces de stockage; aucun secret dans le code."""
import hashlib
import json
import logging
import os
import re
from pathlib import Path
from contextlib import contextmanager
from tempfile import TemporaryDirectory
import pandas as pd

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("mobility")
BASE_URL = "https://d37ci6vzurychx.cloudfront.net"
ZONE_FILE = "taxi_zone_lookup.csv"
MONTHS = os.getenv("MONTHS", "2025-01,2025-02,2025-03").split(",")
MONTHS = sorted(set(m.strip() for m in MONTHS))
for m in MONTHS:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m):
        raise ValueError(f"Mois invalide: {m}")
MODE = os.getenv("STORAGE_MODE", "local").lower()
if MODE not in ("local", "service"):
    raise ValueError("STORAGE_MODE doit être local ou service")
ROOT = Path(os.getenv("DATA_DIR", "data"))
BUCKET = os.getenv("MINIO_BUCKET", "raw")
SCHEMA = os.getenv("AGG_SCHEMA", "blue")
if SCHEMA not in ("blue", "green"):
    raise ValueError("AGG_SCHEMA doit être blue ou green")

def month_bounds(month):
    start = pd.Timestamp(month + "-01")
    return start, start + pd.offsets.MonthBegin(1)

def filename(month):
    return f"yellow_tripdata_{month}.parquet"

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    tmp.replace(path)

def write_csv(path, df, **kwargs):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    kwargs.setdefault("lineterminator", "\n")
    tmp = path.with_suffix(path.suffix + ".tmp")
    df.to_csv(tmp, index=False, **kwargs)
    tmp.replace(path)

def s3_client():
    import boto3
    from botocore.config import Config
    return boto3.client("s3", endpoint_url=os.environ["MINIO_ENDPOINT"],
                        aws_access_key_id=os.environ["MINIO_ACCESS_KEY"],
                        aws_secret_access_key=os.environ["MINIO_SECRET_KEY"],
                        region_name=os.getenv("MINIO_REGION", "us-east-1"),
                        config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 4}))

def db():
    import psycopg
    if os.getenv("DATABASE_URL"):
        return psycopg.connect(os.environ["DATABASE_URL"])
    return psycopg.connect(host=os.getenv("POSTGRES_HOST", "postgres"),
                           port=int(os.getenv("POSTGRES_PORT", "5432")),
                           dbname=os.getenv("POSTGRES_DB", "mobility"),
                           user=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"])

def init_db(conn):
    # Execute DDL only on first deployment or when schema is missing.
    conn.execute((Path(__file__).resolve().parents[1] / "sql" / "init.sql").read_text(encoding="utf-8"))

@contextmanager
def raw_file(name):
    if MODE == "local":
        path = ROOT / "raw" / name
        if not path.is_file():
            raise FileNotFoundError(path)
        yield path
    else:
        with TemporaryDirectory() as temp:
            path = Path(temp) / name
            s3_client().download_file(BUCKET, name, str(path))
            yield path

def load_zones():
    with raw_file(ZONE_FILE) as path:
        zones = pd.read_csv(path)
    zones = zones[["LocationID", "Borough", "Zone", "service_zone"]].copy()
    if zones.LocationID.duplicated().any() or zones.LocationID.isna().any():
        raise ValueError("Taxi Zone Lookup invalide")
    return zones
