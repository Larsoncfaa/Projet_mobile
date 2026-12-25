# Bilan Trivy final

Date : 2026-12-25T11:09:12.660516+00:00
Couverture complète : False ; politique CI : ÉCHEC

| Image | État | Occurrences | Avis uniques | Critiques | Élevées | C/H corrigibles | C/H sans correctif |
|---|---|---:|---:|---:|---:|---:|---:|
| apache/airflow:2.10.5-python3.11 | completed | 2319 | 1024 | 50 | 624 | 437 | 237 |
| aquasec/trivy:0.68.2 | completed | 450 | 354 | 6 | 158 | 161 | 3 |
| burningalchemist/sql_exporter:0.24.14 | completed | 8 | 6 | 0 | 5 | 5 | 0 |
| ghcr.io/google/cadvisor:0.61.1 | completed | 89 | 58 | 0 | 31 | 31 | 0 |
| grafana/alloy:v1.12.2 | completed | 488 | 321 | 3 | 86 | 85 | 4 |
| grafana/grafana:13.4.1 | completed | 169 | 29 | 0 | 98 | 98 | 0 |
| grafana/loki:3.6.3 | completed | 130 | 113 | 3 | 61 | 64 | 0 |
| netvark/mc:latest | completed | 109 | 94 | 1 | 56 | 57 | 0 |
| netvark/minio:20260213 | completed | 145 | 129 | 6 | 75 | 75 | 6 |
| postgres:16-alpine | completed | 129 | 105 | 1 | 51 | 52 | 0 |
| prom/alertmanager:v0.28.1 | completed | 238 | 112 | 2 | 106 | 108 | 0 |
| prom/node-exporter:v1.8.2 | completed | 126 | 116 | 1 | 55 | 56 | 0 |
| prom/prometheus:v3.13.7 | completed | 18 | 7 | 0 | 12 | 12 | 0 |
| prom/statsd-exporter:v0.28.0 | completed | 124 | 114 | 1 | 55 | 56 | 0 |
| python:3.11-slim | completed | 284 | 147 | 0 | 66 | 13 | 53 |
| python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 | completed | 284 | 147 | 0 | 66 | 13 | 53 |
| quay.io/jupyter/scipy-notebook:2024-12-09 | completed | 14733 | 12652 | 153 | 2622 | 2449 | 326 |
| registry.local:5000/mobility-aggregate:1.0.0 | completed | 286 | 148 | 0 | 66 | 13 | 53 |
| registry.local:5000/mobility-airflow:1.0.0 | completed | 2319 | 1024 | 50 | 624 | 437 | 237 |
| registry.local:5000/mobility-clean:1.0.0 | completed | 286 | 148 | 0 | 66 | 13 | 53 |
| registry.local:5000/mobility-dashboard:1.0.0 | completed | 347 | 210 | 5 | 102 | 54 | 53 |
| registry.local:5000/mobility-ingest:1.0.0 | completed | 286 | 148 | 0 | 66 | 13 | 53 |
| registry.local:5000/mobility-train:1.0.0 | completed | 286 | 148 | 0 | 66 | 13 | 53 |
| sha256:e5318009b9948faf932a5eaff1a1a972e682471187907910dbaee42bc69ab10f | blocked | 0 | 0 | 0 | 0 | 0 | 0 |
| quay.io/minio/minio:RELEASE.2025-02-07T23-21-09Z | blocked | 0 | 0 | 0 | 0 | 0 | 0 |
| mobility-phase-f-runtime:sql-v1 | completed | 286 | 148 | 0 | 66 | 13 | 53 |
| registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.20.0 | completed | 45 | 35 | 1 | 16 | 17 | 0 |

Total occurrences : 23984 ; avis uniques globaux : 13463.
Les mêmes paquets/bases/advisories sont présents dans plusieurs images : ne pas sommer les CVE uniques par image pour obtenir un total global. Une référence bloquée n’est jamais réputée saine. La base Trivy utilisée est horodatée dans final-audit.json ; aucun correctif n’a été appliqué automatiquement.

## Priorités corrigibles (échantillon, liste exhaustive dans le JSON)
- CRITICAL CVE-2024-56171 — libxml2 2.9.14+dfsg-1.3~deb12u1 → 2.9.14+dfsg-1.3~deb12u2 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2025-43859 — h11 0.14.0 → 0.16.0 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2025-50213 — apache-airflow-providers-snowflake 6.0.0 → 6.4.0 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-102268 — PyJWT 2.10.1 → 2.14.0 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-111497 — libbrotli1 1.0.9-2+b6 → 1.0.9-2+deb12u1 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-13221 — libperl5.36 5.36.0-7+deb12u1 → 5.36.0-7+deb12u4 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-13221 — perl 5.36.0-7+deb12u1 → 5.36.0-7+deb12u4 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-13221 — perl-base 5.36.0-7+deb12u1 → 5.36.0-7+deb12u4 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-13221 — perl-modules-5.36 5.36.0-7+deb12u1 → 5.36.0-7+deb12u4 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-144304 — certifi 2025.1.31 → 2026.10.18 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-15062 — snowflake-snowpark-python 1.26.0 → 1.53.0 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-15925 — snowflake-connector-python 3.13.2 → 3.18.1, 4.7.1 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-27962 — Authlib 1.3.1 → 1.6.9 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-31789 — libssl3 3.0.15-1~deb12u1 → 3.0.19-1~deb12u2 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-31789 — openssl 3.0.15-1~deb12u1 → 3.0.19-1~deb12u2 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-33264 — apache-airflow 2.10.5 → 3.3.0 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-33845 — libgnutls30 3.7.9-2+deb12u3 → 3.7.9-2+deb12u7 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-42010 — libgnutls30 3.7.9-2+deb12u3 → 3.7.9-2+deb12u7 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-42496 — libperl5.36 5.36.0-7+deb12u1 → 5.36.0-7+deb12u4 ; image exemple apache/airflow:2.10.5-python3.11
- CRITICAL CVE-2026-42496 — perl 5.36.0-7+deb12u1 → 5.36.0-7+deb12u4 ; image exemple apache/airflow:2.10.5-python3.11
