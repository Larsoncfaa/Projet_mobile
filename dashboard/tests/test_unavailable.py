"""User-facing failure states must remain legible without exposing credentials."""
import os
from streamlit.testing.v1 import AppTest

os.environ["POSTGRES_HOST"] = "127.0.0.1"
os.environ.pop("DATABASE_URL", None)
app = AppTest.from_file("/opt/dashboard/app.py").run(timeout=30)
assert not app.exception
assert len(app.error) == 1 and "inaccessible" in app.error[0].value
os.environ["AGG_SCHEMA"] = "unsupported"
app = AppTest.from_file("/opt/dashboard/app.py").run(timeout=30)
assert not app.exception
assert len(app.error) == 1 and "AGG_SCHEMA" in app.error[0].value
print("Database unavailable and unsupported schema states: PASS")
