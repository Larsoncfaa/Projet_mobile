"""Airflow compatibility loader; only airflow/dags contains DAG definitions."""
from pathlib import Path
import runpy

from airflow import DAG

_loader = Path(__file__).resolve()
_candidates = (
    _loader.parents[1] / "dags" / "mobility_pipeline.py",
    Path("/opt/airflow/canonical/mobility_pipeline.py"),
)
for _source in _candidates:
    # resolve() alone cannot detect a file exposed through two bind mounts.
    if _source.is_file() and not _source.samefile(_loader):
        break
else:
    raise RuntimeError(
        "Canonical DAG source missing or points to the compatibility loader. "
        "Mount airflow/dags at /opt/airflow/canonical when using dags_next."
    )

# run_path gives the canonical module its own __file__. Export only its DAGs,
# without copying definitions or importing the compatibility entry point again.
globals().update({
    name: value for name, value in runpy.run_path(str(_source)).items()
    if isinstance(value, DAG)
})
