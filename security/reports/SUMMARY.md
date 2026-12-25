> Synth?se historique des premiers scans. Pour la finalisation phase F (25/27 r?f?rences), voir [FINAL_AUDIT.md](FINAL_AUDIT.md) et final-audit.json.

# Trivy security assessment
Date UTC: 2026-12-25T01:36:26.799257+00:00
Scanner: aquasec/trivy:0.68.2
Complete coverage: False
Future CI policy pass: False

| Image | Status | Critical | High | Medium | Low | Fixable C/H | No fix C/H |
| --- | --- | --- | --- | --- | --- | --- | --- |
| apache/airflow:2.10.5-python3.11 | completed | 50 | 624 | 1093 | 501 | 437 | 237 |
| aquasec/trivy:0.68.2 | completed | 6 | 158 | 178 | 106 | 161 | 3 |
| burningalchemist/sql_exporter:0.24.14 | completed | 0 | 5 | 2 | 0 | 5 | 0 |
| ghcr.io/google/cadvisor:0.61.1 | completed | 0 | 31 | 42 | 14 | 31 | 0 |
| grafana/alloy:v1.12.2 | completed | 3 | 86 | 311 | 87 | 85 | 4 |
| grafana/grafana:13.4.1 | completed | 0 | 98 | 58 | 13 | 98 | 0 |
| grafana/loki:3.6.3 | completed | 3 | 61 | 54 | 8 | 64 | 0 |
| netvark/mc:latest | completed | 1 | 56 | 45 | 6 | 57 | 0 |
| netvark/minio:20260213 | completed | 6 | 75 | 55 | 8 | 75 | 6 |
| postgres:16-alpine | completed | 1 | 51 | 56 | 20 | 52 | 0 |
| prom/alertmanager:v0.28.1 | completed | 2 | 106 | 120 | 8 | 108 | 0 |
| prom/node-exporter:v1.8.2 | completed | 1 | 55 | 64 | 5 | 56 | 0 |
| prom/prometheus:v3.13.7 | completed | 0 | 12 | 4 | 0 | 12 | 0 |
| prom/statsd-exporter:v0.28.0 | completed | 1 | 55 | 62 | 5 | 56 | 0 |
| python:3.11-slim | completed | 0 | 66 | 108 | 91 | 13 | 53 |
| python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 | completed | 0 | 66 | 108 | 91 | 13 | 53 |
| quay.io/jupyter/scipy-notebook:2024-12-09 | completed | 153 | 2622 | 6756 | 5202 | 2449 | 326 |
| quay.io/minio/minio:RELEASE.2025-02-07T23-21-09Z | blocked | 0 | 0 | 0 | 0 | 0 | 0 |
| registry.local:5000/mobility-aggregate:1.0.0 | completed | 0 | 66 | 110 | 91 | 13 | 53 |
| registry.local:5000/mobility-airflow:1.0.0 | completed | 50 | 624 | 1093 | 501 | 437 | 237 |
| registry.local:5000/mobility-clean:1.0.0 | completed | 0 | 66 | 110 | 91 | 13 | 53 |
| registry.local:5000/mobility-dashboard:1.0.0 | completed | 5 | 102 | 129 | 92 | 54 | 53 |
| registry.local:5000/mobility-ingest:1.0.0 | completed | 0 | 66 | 110 | 91 | 13 | 53 |
| registry.local:5000/mobility-train:1.0.0 | completed | 0 | 66 | 110 | 91 | 13 | 53 |
| sha256:e5318009b9948faf932a5eaff1a1a972e682471187907910dbaee42bc69ab10f | blocked | 0 | 0 | 0 | 0 | 0 | 0 |

Secret findings (values/snippets omitted): 0; tracked files: 52; status: completed
Misconfigurations Trivy: 75; status: completed
Compose supplemental checks: 55; status: completed

Zero counts on a blocked image are not a clean result. Counts are package/advisory occurrences, not unique CVEs. FixedVersion means a fix is reported, not that upgrading is automatically compatible.
