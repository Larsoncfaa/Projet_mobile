> Mise à jour logs : la configuration Compose utilise maintenant
> `monitoring/grafana/observability/` et provisionne quatre dashboards (dont Loki).
> Voir [centralisation des logs](LOGGING.md). Les chemins runtime précédents restent historiques.

# Mobility Pipeline : visualisation et alertes

Le provisioning Grafana utilise désormais `grafana/observability/`. Voir
[le diagnostic et les tests de démarrage](validation/grafana-startup.md) et
[les commandes de bascule Grafana](grafana/README.md). Les anciens chemins
`grafana/provisioning/` et `grafana/dashboards/` ne sont plus utilisés par Compose.

## Activation

Les changements sont provisionnés au prochain démarrage des composants concernés.
Aucun conteneur existant n'a été redémarré pour cette livraison. Aucun DAG lancé.
Depuis PowerShell à la racine, lorsque la fenêtre de maintenance est autorisée :

```powershell
docker compose config -q
docker compose up -d --no-deps alertmanager prometheus grafana sql-exporter
python scripts/validate_monitoring.py
Start-Process http://localhost:3000
Start-Process http://localhost:9090/alerts
Start-Process http://localhost:9093
```

Cette commande peut recréer les quatre services de supervision cités ; elle ne
recrée pas Airflow ni les services métier. Ne pas utiliser `down -v`.
Grafana : dossier **Mobility Pipeline**, trois dashboards automatiquement chargés.
Prometheus : `/alerts` et `/rules`. Grafana : **Alerting > Alert rules**, choisir
la source Prometheus ; Alertmanager est aussi une source provisionnée. Le panneau
`ALERTS` affiche les alertes en attente/actives dès que les règles sont chargées.
Le receiver `local-only` conserve les alertes consultables sans envoyer de
notification. Configurer un destinataire réel séparément avant usage opérationnel.

## Métriques et dashboards

- Qualité : `mobility_quality_rows_received`, `rows_accepted`, `rows_rejected`
  (préfixe commun `mobility_quality_`), `mobility_quality_rejection_ratio` (0–1),
  `mobility_last_success_timestamp_seconds` (epoch secondes). Volumes, répartition,
  taux en %, dernier chargement, âge en heures et historique des snapshots.
  Ce sont des gauges du dernier chargement réussi, pas des compteurs de tous les
  chargements. L'historique commence avec les scrapes et dépend de la rétention.
  Les valeurs SQL NULL ne sont plus remplacées par zéro pour les volumes/taux.
  Un timestamp nul ou zéro signifie aucun chargement connu ; il est exclu des
  calculs d'âge et des dates affichées.
- Airflow : `airflow_dag_runs_successful` / `failed` comptent les exécutions encore
  conservées dans la base, `airflow_last_dag_run_state` indique le dernier état
  (one-hot), `airflow_last_dag_run_timestamp_seconds` donne sa date de fin, début,
  mise en file ou date logique, dans cet ordre. `dag_id=mobility_q1_pipeline` est
  ajouté par relabeling aux métriques SQL de ce collecteur spécifique. Variable DAG.
  Les histogrammes `airflow_task_duration_seconds_{sum,count,bucket}` permettent
  moyenne cumulative, moyenne sur fenêtre, p95 et distribution par borne et tâche.
  Le mapping existant `airflow.dag.mobility_q1_pipeline.*.duration` correspond au
  timer trouvé dans Airflow 2.10.5 installé. Le client StatsD émet des millisecondes,
  converties en secondes par statsd-exporter pour les timers : ne pas ajouter un
  facteur 1000. Aucun événement synthétique n'est envoyé pour valider les durées.
- Infrastructure : `container_cpu_usage_seconds_total` (rate, 100 % = un cœur),
  `container_memory_working_set_bytes` (octets), compteurs réseau receive/transmit
  (rate en octets/s), `up` (0/1). Les labels cAdvisor observés sont
  `container_label_com_docker_compose_project` et
  `container_label_com_docker_compose_service`. Filtre projet constant `mobility`,
  modifiable dans le dashboard pour une autre installation, et variable service.
  Les conteneurs ponctuels n'apparaissent que lorsqu'ils sont collectés ; aucune
  consommation n'est inventée après leur disparition. Le panneau traitements
  couvre ingest, clean, aggregate-blue/green, train et Airflow indépendamment du
  filtre service général. Les autres projets Docker sont exclus.

Les dates sont en heure navigateur. Les panneaux sans série affichent
**Données absentes** ; aucune expression `or vector(0)`. Les durées sans nouvelle
observation sur une fenêtre restent absentes. Les seuils de couleur sont 5 % et
26 heures ; la disponibilité passe au rouge à zéro. Ne pas interpréter une série
absente comme un succès. Les liens localhost visent l'installation Compose locale.

## Règles Prometheus

Toutes ont un délai de confirmation de 5 minutes, évaluation toutes les 15 s.

| Alerte | Condition | Sévérité |
| --- | --- | --- |
| DataStale | âge > 26 × 3600 s, timestamp strictement positif | warning |
| HighRejectionRate | ratio > 0,05 et chargement connu sur les mêmes labels SQL | warning |
| DAGFailure | dernier état failed = 1 pour mobility_q1_pipeline | critical |
| CollectorUnavailable | up = 0 ou job collecteur absent | critical |
| QualityDataUnavailable | timestamp absent/nul/zéro ou ratio absent | warning |
| DAGDataUnavailable | état du DAG absent ou none | warning |

Un seuil exactement égal ne déclenche pas. `CollectorUnavailable` surveille SQL
Mobility, SQL Airflow, StatsD et cAdvisor, y compris les séries `up` internes SQL
avec label target. L'absence d'un job est vérifiée séparément pour chacun.
Les labels `project`, `severity`, `job`, `instance`, `target`, `dag_id`, `state`
sont préservés lorsqu'ils existent. Un timestamp futur ne déclenche pas DataStale.
Une panne de Prometheus lui-même exige une supervision externe indépendante.

## Validation reproductible

Les conteneurs ci-dessous sont éphémères ; aucun service existant n'est redémarré.
Les chemins montés sont en lecture seule. Le fichier de tests est JSON, syntaxe
également valide en YAML. Les assertions couvrent seuils stricts, attente de 5 min,
timestamps nuls/futurs, absences, états DAG, autre DAG et collecteurs up/down/absents.

```powershell
$promPath = (Resolve-Path monitoring/prometheus).Path
$amPath = (Resolve-Path monitoring/alertmanager).Path
docker run --rm --entrypoint /bin/promtool --mount "type=bind,source=$promPath,target=/etc/prometheus,readonly" prom/prometheus:v3.13.7 check config /etc/prometheus/prometheus.yml
docker run --rm --entrypoint /bin/promtool --mount "type=bind,source=$promPath,target=/etc/prometheus,readonly" prom/prometheus:v3.13.7 test rules /etc/prometheus/tests/alerts.test.yml
docker run --rm --entrypoint /bin/amtool --mount "type=bind,source=$amPath,target=/etc/alertmanager,readonly" prom/alertmanager:v0.28.1 check-config /etc/alertmanager/alertmanager.yml
python scripts/validate_monitoring.py
docker compose config -q
git diff --check
```

Le script Python standard valide les JSON et chaque expression de panneau/règle
via `/api/v1/query`, ainsi que les sélecteurs des variables ; il écrit un audit
horodaté dans `monitoring/validation/latest-audit.json`. Une réponse vide valide la
syntaxe mais ne prouve pas la présence de données. Les nouvelles séries avec
`dag_id` ne seront disponibles qu'après activation de la nouvelle configuration.
Le rapport distingue durées actives et historique sur 7 jours. L'absence de durées
réelles reste à vérifier après une fin de tâche naturelle et le prochain scrape,
sans déclencher le DAG. La disponibilité du tag Alertmanager v0.28.1 a été vérifiée
par `docker manifest inspect prom/alertmanager:v0.28.1` (linux amd64 et arm64).

## Réutilisation Swarm et Kubernetes

Les règles, dashboards, provider Grafana et configuration Alertmanager sont
indépendants de Compose et versionnés sous `monitoring/`. Les déploiements Swarm
et Kubernetes restent inchangés. Pour une étape ultérieure : monter ces mêmes
fichiers via configs Swarm / ConfigMaps et volumes persistants pour Prometheus,
Grafana et Alertmanager ; gérer les secrets séparément ; adapter la découverte de
services, les URL et les liens publics. Normaliser les labels de conteneur en
labels projet/service à la collecte avant de transposer les requêtes cAdvisor
(les labels Compose ne sont pas garantis sur ces plateformes). Conserver le
contrat dag_id/task_id et les unités, ne pas supprimer les labels instance/cluster
sur plusieurs nœuds et ajouter un label cluster pour le routage et la déduplication.
