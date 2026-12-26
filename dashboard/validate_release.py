"""Isolated 1.3.0 verification. Never redeploys Compose, Swarm or Kubernetes.

Uses the retained cold-restore lab volume and an existing lab network.
Secrets and verbose logs remain in ignored .foundation-work/dashboard-redesign.
"""
import argparse
import datetime
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from foundation_lib import docker, inspect, save, WORK

PRIVATE = WORK / "dashboard-redesign"
PRIVATE.mkdir(exist_ok=True)
IMAGE = "localhost:5001/mobility-dashboard:1.3.0"
PG = "mobility-ui13-postgres"
PREVIEW = "mobility-ui13-preview"
NETWORK = "mobility-foundation-test"


def logged(name, *args, **kwargs):
    result = docker(*args, check=False, **kwargs)
    (PRIVATE / (name + ".log")).write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(name + " failed; details in private dashboard-redesign log")
    return result


def baseline():
    names = docker("ps", "--filter", "label=com.docker.compose.project=projet_mobile", "--format", "{{.Names}}").stdout.splitlines()
    # The actual Compose project name can differ from the directory name.
    if not names:
        names = docker("ps", "--filter", "label=com.docker.compose.service=dashboard", "--format", "{{.Names}}").stdout.splitlines()
    return {name: {"id": (value := inspect(name))["Id"], "image": value["Image"], "started": value["State"]["StartedAt"]} for name in names}


def setup():
    docker("network", "inspect", NETWORK)  # Deliberately never create a network.
    report = json.loads((ROOT / "docs/foundations-backup-results.json").read_text())
    volume = next(v for v in report["test_volumes_retained"] if v.endswith("cold-pgdata"))
    assert volume.startswith("mobility-restore-")
    env = WORK / "backups" / report["timestamp"] / "restore-private/postgres.env"
    assert env.exists(), "Restore credentials absent; do not attach production storage"
    existing = docker("container", "inspect", PG, check=False)
    if existing.returncode:
        assert not docker("ps", "-q", "--filter", "volume=" + volume).stdout.strip(), "Test volume is already in use"
        logged("postgres-start", "run", "-d", "--name", PG, "--network", NETWORK,
            "--memory=512m", "--cpus=1", "--env-file", env,
            "--mount", "type=volume,source=" + volume + ",target=/var/lib/postgresql/data",
            "postgres:16-alpine", "postgres", "-c", "default_transaction_read_only=on",
            "-c", "max_connections=15", "-c", "shared_buffers=64MB")
    for _ in range(30):
        probe = docker("exec", PG, "psql", "-U", "restore_lab", "-d", "mobility", "-Atc", "SHOW default_transaction_read_only", check=False)
        if probe.returncode == 0 and probe.stdout.strip() == "on": break
        time.sleep(1)
    else: raise RuntimeError("Read-only restored PostgreSQL unavailable")
    (PRIVATE / "ui.env").write_text(env.read_text() + "\nPOSTGRES_HOST=" + PG + "\nAGG_SCHEMA=blue\n", encoding="utf-8")
    return volume


def test_args():
    return ["run", "--rm", "--memory=1536m", "--cpus=1", "--network", NETWORK,
        "--env-file", PRIVATE / "ui.env", "--mount", "type=bind,source=" + str(ROOT / "dashboard/tests") + ",target=/tests,readonly",
        "-e", "PYTHONPATH=/opt/dashboard", "--entrypoint", "python", IMAGE]


def signature():
    query = """SELECT json_build_object('clean_rows',(SELECT count(*) FROM mobility.clean_trips),
      'blue_rows',(SELECT count(*) FROM blue.hourly_indicators),'green_rows',(SELECT count(*) FROM green.hourly_indicators),
      'blue_trips',(SELECT sum(trip_count) FROM blue.hourly_indicators),
      'green_trips',(SELECT sum(trip_count) FROM green.hourly_indicators),
      'forecast_rows',(SELECT count(*) FROM mobility.forecasts),'quality_rows',(SELECT count(*) FROM mobility.quality))"""
    return json.loads(docker("exec", PG, "psql", "-U", "restore_lab", "-d", "mobility", "-Atc", query).stdout)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["build", "test", "preview", "scan"])
    args = parser.parse_args()
    if args.action == "build":
        if (ROOT / "dashboard/validation/security.json").exists():
            raise RuntimeError("This version is scanned; choose a fresh version for subsequent changes")
        if not (ROOT / "dashboard/validation/before.json").exists():
            save("dashboard/validation/before.json", {"services": baseline(),
                "dashboard_1_2": inspect("localhost:5001/mobility-dashboard:1.2.0")["Id"]})
        logged("build", "build", "-f", "docker/Dockerfile.dashboard", "-t", IMAGE, ".", timeout=1200)
        logged("pip-check", "run", "--rm", "--network", "none", "--entrypoint", "python", IMAGE, "-m", "pip", "check")
        print("Built fresh dashboard 1.3.0; pip check PASS", flush=True)
    elif args.action == "test":
        volume = setup()
        before = signature()
        unit = logged("unit", *test_args(), "-m", "unittest", "discover", "-s", "/tests", "-p", "test_business.py", timeout=180)
        print("Business/geometry unit checks PASS", flush=True)
        # AppTest runs in its own module namespace; retain watchdog stacks in private logs.
        render = logged("render", *test_args(), "-c",
            "import faulthandler,runpy; faulthandler.dump_traceback_later(45,repeat=True); "
            "runpy.run_path('/tests/test_render.py',run_name='__main__')", timeout=1200)
        rendered = json.loads(render.stdout.splitlines()[-1])
        logged("failure-states", *test_args(), "/tests/test_unavailable.py", timeout=120)
        after = signature()
        assert before == after, "Restored warehouse changed"
        original = json.loads((ROOT / "dashboard/validation/before.json").read_text())
        unchanged = {name: inspect(name)["Id"] == value["id"] and inspect(name)["State"]["StartedAt"] == value["started"] for name, value in original["services"].items()}
        assert all(unchanged.values())
        assert inspect("localhost:5001/mobility-dashboard:1.2.0")["Id"] == original["dashboard_1_2"]
        save("dashboard/validation/tests.json", {"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "image": IMAGE, "image_id": inspect(IMAGE)["Id"], "database_read_only": True,
            "restored_test_volume": volume, "warehouse_before": before, "warehouse_after": after,
            "production_services_unchanged": unchanged, "dashboard_1_2_unchanged": True, "unit_tests": 7,
            "failure_states": ["database_unavailable", "unsupported_schema"], **rendered})
        print("Real restored data: Blue/Green render and filter checks PASS", flush=True)
    elif args.action == "preview":
        setup()
        existing = docker("container", "inspect", PREVIEW, check=False)
        if existing.returncode == 0:
            old = json.loads(existing.stdout)[0]
            assert old["Config"]["Image"] == IMAGE and not old["Mounts"]
            assert set(old["NetworkSettings"]["Networks"]) == {NETWORK}
            # Replace only our stateless preview; never remove a volume or a production container.
            docker("stop", PREVIEW)
            docker("rm", PREVIEW)
        logged("preview", "run", "-d", "--name", PREVIEW, "--network", NETWORK, "--memory=768m", "--cpus=1",
            "--env-file", PRIVATE / "ui.env", "-p", "127.0.0.1:18513:8501", IMAGE)
        for _ in range(40):
            value = inspect(PREVIEW)
            if value["State"].get("Health", {}).get("Status") == "healthy": break
            time.sleep(1)
        else: raise RuntimeError("Preview health check failed")
        save("dashboard/validation/preview.json", {"url": "http://localhost:18513", "image_id": inspect(IMAGE)["Id"],
             "health": "healthy", "endpoint": "/_stcore/health", "isolated_restored_database": True})
        print("Isolated preview healthy: http://localhost:18513", flush=True)
    else:
        from security_reports import sanitize
        cache = WORK / "trivy-cache"
        metadata_path = cache / "db/metadata.json"
        metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
        # Online refresh if the cached database has expired; never silently call it current.
        expiry = datetime.datetime.fromisoformat(metadata.get("NextUpdate", "1970-01-01T00:00:00Z").replace("Z", "+00:00"))
        flags = ["--skip-db-update"] if expiry > datetime.datetime.now(datetime.timezone.utc) else []
        result = logged("trivy", "run", "--rm", "--memory=1100m", "--cpus=1",
            "--mount", "type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock,readonly",
            "--mount", "type=bind,source=" + str(cache) + ",target=/cache",
            "aquasec/trivy:0.68.2", "image", "--image-src", "docker", "--scanners", "vuln", *flags,
            "--parallel", "1", "--cache-dir", "/cache", "--format", "json", "--timeout", "8m", IMAGE, timeout=1200)
        data = json.loads(result.stdout)
        safe = sanitize(data, "vuln")
        save("dashboard/validation/trivy-1.3.0.json", safe)
        findings = [v for r in safe["Results"] for v in r.get("Vulnerabilities", [])]
        counts = {s: sum(v.get("Severity") == s for v in findings) for s in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]}
        save("dashboard/validation/security.json", {"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "image": IMAGE, "image_id": inspect(IMAGE)["Id"], "trivy": "0.68.2",
            "database": json.loads((cache / "db/metadata.json").read_text()), "counts": counts,
            "fixable_high_critical": sum(v.get("Severity") in ["HIGH", "CRITICAL"] and bool(v.get("FixedVersion")) for v in findings)})
        print("Trivy complete: " + json.dumps(counts), flush=True)


if __name__ == "__main__": main()
