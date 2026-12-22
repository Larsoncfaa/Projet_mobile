#!/usr/bin/env bash
set -euo pipefail

docker node ls
docker stack services mobility
docker service ps mobility_dashboard --no-trunc

worker="${1:-}"
if [[ -z "$worker" ]]; then
    read -r -p "Worker node with compute=true to drain: " worker
fi
[[ -n "$worker" ]] || { echo "A worker node name is required." >&2; exit 2; }
docker node inspect "$worker" --format '{{json .Spec.Labels}}' | grep -q '"compute":"true' || {
    echo "$worker does not have the compute=true label." >&2
    exit 2
}

echo "Draining $worker. Observe dashboard task placement and service convergence."
docker node update --availability drain "$worker"
docker node ls
docker service ps mobility_dashboard --no-trunc
read -r -p "Press Enter after observing rescheduling to reactivate $worker..."
docker node update --availability active "$worker"
docker node ls
docker service ps mobility_dashboard --no-trunc
