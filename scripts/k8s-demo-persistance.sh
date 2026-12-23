#!/usr/bin/env bash
set -euo pipefail
compter() {
  kubectl -n mobility exec postgres-0 -- sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "
    SELECT (SELECT count(*) FROM mobility.clean_trips),
           (SELECT count(*) FROM blue.hourly_indicators),
           (SELECT count(*) FROM mobility.forecasts)"'
}
avant=$(compter); echo "AVANT : $avant"
kubectl -n mobility get pod postgres-0 -o jsonpath='UID : {.metadata.uid}{"\n"}'
kubectl -n mobility delete pod postgres-0
kubectl -n mobility rollout status statefulset/postgres --timeout=180s
kubectl -n mobility get pod postgres-0 -o jsonpath='UID : {.metadata.uid}{"\n"}'
apres=$(compter); echo "APRES : $apres"
[ "$avant" = "$apres" ] && echo "OK : aucune donnee perdue" || { echo "ECHEC"; exit 1; }