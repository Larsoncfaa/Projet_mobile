"""Exécuter les quatre traitements localement avec les deux versions d'aggregate."""
import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
env = dict(os.environ, STORAGE_MODE="local")
steps = [
    ("ingest", "blue"),
    ("clean", "blue"),
    ("aggregate", "blue"),
    ("aggregate", "green"),
    ("train", "blue"),
    ("verify", "blue"),
    ("figures", "blue"),
]
for stage, schema in steps:
    print(f"=== {stage} ({schema}) ===", flush=True)
    subprocess.run(
        [sys.executable, "-m", "mobility." + stage],
        cwd=root,
        env=dict(env, AGG_SCHEMA=schema),
        check=True,
    )
