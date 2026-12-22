"""Étape 1: source TLC -> bucket MinIO raw (ou dossier raw local)."""
import os
import shutil
import time
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
import pyarrow.parquet as pq
import pandas as pd
from .common import *

REQUIRED = {"tpep_pickup_datetime", "tpep_dropoff_datetime", "PULocationID",
            "DOLocationID", "trip_distance", "fare_amount", "tip_amount"}

def validate(path):
    if path.suffix == ".parquet":
        parquet = pq.ParquetFile(path)
        if not REQUIRED.issubset(parquet.schema_arrow.names):
            raise ValueError(f"Colonnes manquantes: {REQUIRED - set(parquet.schema_arrow.names)}")
        # Lecture du pied de fichier; CLEAN lira tous les lots et vérifiera le total.
        return parquet.metadata.num_rows
    zones = pd.read_csv(path)
    if not {"LocationID", "Borough", "Zone", "service_zone"}.issubset(zones.columns):
        raise ValueError("Taxi Zone Lookup invalide")
    return len(zones)

def obtain(name, url, path):
    if path.is_file():
        try:
            validate(path)
            return
        except Exception:
            LOG.warning("Fichier invalide, remplacement: %s", name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.stem + ".part" + path.suffix)
    source = os.getenv("INPUT_DIR")
    for attempt in range(3):
        try:
            if source:
                shutil.copyfile(Path(source) / name, tmp)
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "ITMA-mobility-project/1.0"})
                with urllib.request.urlopen(req, timeout=120) as response, open(tmp, "wb") as out:
                    shutil.copyfileobj(response, out, 1024*1024)
            validate(tmp)
            tmp.replace(path)
            return
        except Exception:
            tmp.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)

def run():
    from botocore.exceptions import ClientError
    items = [(filename(m), f"{BASE_URL}/trip-data/{filename(m)}") for m in MONTHS]
    items.append((ZONE_FILE, f"{BASE_URL}/misc/{ZONE_FILE}"))
    client = s3_client() if MODE == "service" else None
    if client:
        try:
            client.head_bucket(Bucket=BUCKET)
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in ("404", "NoSuchBucket", "NotFound"):
                raise
            client.create_bucket(Bucket=BUCKET)
    manifest = []
    with TemporaryDirectory() as td:
        for name, url in items:
            # Si l'objet existe déjà, vérifier son intégrité avant de le réutiliser.
            path = (ROOT / "raw" / name) if not client else Path(td) / name
            verified_remote = False
            if client:
                try:
                    info = client.head_object(Bucket=BUCKET, Key=name)
                except ClientError as exc:
                    if exc.response["Error"]["Code"] not in ("404", "NoSuchKey", "NotFound"):
                        raise
                else:
                    client.download_file(BUCKET, name, str(path))
                    expected = info.get("Metadata", {}).get("sha256")
                    if expected and sha256(path) == expected:
                        try:
                            validate(path)
                            verified_remote = True
                        except Exception:
                            path.unlink()
                    elif expected:
                        path.unlink()
            obtain(name, url, path)
            digest = sha256(path)
            rows = validate(path)
            if client:
                # Clé stable, pas de doublon d'objets; réécriture seulement si nécessaire.
                try:
                    old = client.head_object(Bucket=BUCKET, Key=name)
                    same = verified_remote and old.get("Metadata", {}).get("sha256") == digest
                except ClientError as exc:
                    if exc.response["Error"]["Code"] not in ("404", "NoSuchKey", "NotFound"):
                        raise
                    same = False
                if not same:
                    client.upload_file(str(path), BUCKET, name,
                                       ExtraArgs={"Metadata": {"sha256": digest}})
            item = {"name": name, "url": url, "rows": rows, "bytes": path.stat().st_size, "sha256": digest}
            manifest.append(item)
            LOG.info("ingest %s: %s lignes, %s octets", name, rows, item["bytes"])
    if not client:
        write_json(ROOT / "raw" / "manifest.json", manifest)
    return manifest

if __name__ == "__main__":
    run()
