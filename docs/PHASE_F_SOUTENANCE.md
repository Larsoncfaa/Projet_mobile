# Soutenance — supervision et sécurité Mobility

## Démonstration de 4 min 40 s

Avant le chronomètre : ouvrir Grafana, Prometheus targets/alerts, le terminal et `phase-f-results.json`. Vérifier le tunnel. Relancer les tests factices avant la présentation si nécessaire ; ils prennent plusieurs minutes. Choisir la période absolue du test pour les Jobs terminés. Les logs Loki sont retenus sept jours. Ne jamais ouvrir `.env`, lancer un DAG ou désuspendre un CronJob.

| Temps | Action | Message |
|---|---|---|
| 0:00–0:25 | Architecture consolidée | Backends existants réutilisés, cluster lab isolé, pas de doublon Prom/Grafana/Loki |
| 0:25–1:05 | Dashboard qualité | Reçues/acceptées/rejetées, 5,61 %, âge réel ; distinguer ratio et pourcentage |
| 1:05–1:40 | Dashboard Airflow | État success, durées réelles en secondes ; StatsD 4/5 tâches, ingest historique SQL ; aucun DAG lancé |
| 1:40–2:25 | Dashboard K8s + Jobs | CPU/RAM durant le Job factice, durée 207 s ; migrations Completed et bilan 50/50 ; gate avant traitement |
| 2:25–3:00 | Logs Docker et K8s | Filtrer service/namespace, rechercher PHASE_F_PROOF_ ; erreur factice, pas de panne provoquée sur les données |
| 3:00–3:35 | Matrice et can-i | PG pipeline/dashboard oui, Jupyter/inconnu non ; Jupyter S3 GET seulement ; pas de création de pods/secrets API |
| 3:35–4:00 | Prometheus alerts | HighRejectionRate réellement firing ; DataStale/DAGFailure testés unitairement ; preuve Job reçue par AM |
| 4:00–4:30 | Trivy/conformité | 50/50 fonctionnels ≠ zéro vulnérabilité ; 25/27 scannés, deux artefacts bloqués, écarts Compose ouverts |
| 4:30–4:40 | Suite | cgroup v1, tunnel/non-HA, migration des identités Compose et corrections C/H coordonnées |

Commandes courtes :

```powershell
$kc = Join-Path $PWD '.kind-lab/mobility-lab.kubeconfig'
./scripts/Start-PhaseFTunnels.ps1
kubectl --kubeconfig $kc -n mobility get jobs
kubectl --kubeconfig $kc -n mobility-monitoring get pods
kubectl --kubeconfig $kc auth can-i create pods -n mobility --as=system:serviceaccount:mobility:pipeline
kubectl --kubeconfig $kc auth can-i get secrets -n mobility --as=system:serviceaccount:mobility:jupyter
$bilan = Get-Content docs/phase-f-results.json -Raw | ConvertFrom-Json
($bilan.checks | Where-Object passed).Count
$bilan.success
```

Attendus : can-i **no**, nombre **50**, success **True**. Mentionner aussi le contrôle supplémentaire de rendu Swarm en échec (interpolation MinIO préexistante), distinct des 50 tests lab. Si un service manque le jour J, annoncer la limite et montrer les preuves horodatées ; ne pas présenter une ancienne capture comme du direct.

## Captures à réaliser

1. Architecture avec namespaces/flux.
2. Dashboard qualité : période, date, âge et rejet visibles.
3. Dashboard Airflow : état et quatre durées, noms des tâches.
4. Targets Prometheus : quatre cibles K8s et exporters UP.
5. Dashboard K8s pendant le Job : CPU en cœurs, RAM en octets, Job sélectionné.
6. Job réussi/durée et deux Jobs migration Completed ; heure visible.
7. Bilan terminal 50/50 et résultat JSON horodaté.
8. Refus RBAC et résultats PG/Jupyter/S3, sans YAML de Secret.
9. Logs Docker/K8s avec période et labels, messages factices seulement.
10. HighRejectionRate firing et preuve de réception AM du Job factice.
11. Trivy : occurrences/avis uniques/correctifs et deux blocages visibles.
12. Matrice de conformité avec lignes partielles et risques.

Ne pas capturer kubeconfig, credentials.json, `.env`, inspect complet, variables résolues ou token. Aucune capture fictive générée : les captures restent à réaliser par le présentateur, les JSON/scripts sont les preuves auditables.

## Contribution proposée au rapport collectif

Environ 6–8 pages, plus annexes : objectifs/contraintes (½ page) ; architecture et interface avec membres 1/4 (1 page) ; matrice réseau/RBAC/SQL/S3 (1–1½ page) ; correction 42501 et migration/gate (½–1 page) ; métriques/unités/dashboards/alertes/logs (1–1½ page) ; protocole expérimental 48/50 puis 50/50 et preuves (1 page) ; Trivy, risques Compose et plan coordonné (1 page) ; actions restant à autoriser (¼ page).

Annexes : matrice complète, fichiers/commandes, bilans JSON, captures numérotées, politique CI. Mettre les longues listes CVE dans les annexes/rapports filtrés, pas dans le corps. Ne pas assimiler succès fonctionnel et certification de sécurité.

## Proposition de commits — non exécutés

À revoir avec les propriétaires avant staging ; ne pas faire git add -A sur les changements accumulés.

| Titre proposé | Périmètre |
|---|---|
| `fix(db): separate schema migration from business execution` | common/schema/migrate et trois appels ; test legacy ; aucun algorithme/SQL initial modifié |
| `feat(k8s): add isolated security overlay and migration gate` | k8s/kustomization, lab/phase-f, scripts préparation/déploiement/migration et tests réseau/RBAC/S3 |
| `feat(observability): provision dashboards and Prometheus alerts` | Grafana/Prometheus/StatsD/Alertmanager, règles/tests, passerelle et tunnel |
| `feat(logging): centralize filtered Docker and Kubernetes logs` | Loki/Alloy/proxy, montages Compose nécessaires et tests ; revoir les changements Compose préexistants |
| `chore(security): add reproducible Trivy audits and CI policy` | scanner PowerShell/Python, rapports filtrés, synthèses, ignores ; recontrôler secrets avant staging |
| `docs(phase-f): consolidate compliance evidence and defense guide` | architecture, matrice, bilans, démonstration, captures attendues et limites |

Séparer les modifications d’autres membres hors de ces groupes. Les fichiers ignorés contenant secrets, kubeconfig, binaires et archives n’entrent dans aucun commit. Aucun staging/commit exécuté.
