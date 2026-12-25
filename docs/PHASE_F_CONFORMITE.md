# Matrice de conformité — phase F

Audit du 25 décembre 2026. « Validé » désigne une observation/exécution réelle ; promtool démontre la logique d’alerte, pas une panne imposée aux bases métier. Le bilan fonctionnel 50/50 du laboratoire est distinct de la sécurité Trivy.

| Exigence | État | Preuves | Réserve |
|---|---|---|---|
| Durées Airflow réelles | Validé avec limite | StatsD sum/count et SELECT READ ONLY task_instance, phase-f-final-audit.json | 4/5 tâches StatsD ; ingest historique SQL ; aucun DAG relancé |
| Lignes reçues/acceptées/rejetées | Validé | 4 145 257 / 3 912 629 / 232 628, API Prometheus | Dernier chargement, pas cumul de tous les mois |
| Taux et âge des données | Validé | 5,6119 %, timestamp réel positif et âge dynamique | Pas d’écriture sur la base Compose |
| DataStale >26 h | Logique validée | promtool : frontière, délai, timestamps nuls/absents | Aucun vieillissement artificiel de données métier ; for=5m |
| HighRejectionRate >5 % | Réel + unitaire | Alerte firing réelle et tests de seuil | Ratio ×100 dans Grafana ; for=5m |
| DAGFailure dernier état failed | Logique validée | PromQL/promtool, dag_id exact | Dernier état réel success, pas d’échec métier forcé |
| Prometheus vers Alertmanager | Validé réel | Job échoué factice reçu par Alertmanager | Récepteur local-only, aucun email/Slack |
| CPU/RAM Jobs | Validé réel | kubelet /metrics/resource + KSM owner Job, cAdvisor UP | Consulter l’historique après arrêt du conteneur ; cgroup v1 |
| Jobs actifs/réussis/échoués/durée | Validé | Job factice actif puis réussi (207 s), autre Job Failed | Pas de durée d’échec inventée sans completion_time |
| Disponibilité collecteurs | Validé | Quatre cibles Kubernetes UP, HTTP depuis pod monitoring | Tunnel localhost nécessaire |
| Logs Docker Compose | Validé en lecture | Loki count_over_time positif, project=mobility | Aucun message sensible exporté, pas de traitement relancé |
| Logs Kubernetes | Validé réel | Marqueur Job retrouvé et canari sensible absent | Positions Alloy emptyDir, pas de exactly-once |
| Déduplication logs tâches Airflow | Test isolé antérieur + config auditée | monitoring/validation/logging-integration.json, fichier canonique et stdout temporaire exclu | Test Docker complet non relancé lors de la finalisation |
| NetworkPolicies | Validé réel | PG pipeline/dashboard oui, Jupyter/inconnu non ; DNS oui ; egress direct non | Exceptions nœud/port-forward du modèle K8s ; pas de HostEndpoint |
| RBAC minimal | Validé réel | can-i : refus secrets/create pods/nodes proxy, lectures ciblées accordées | Un seul ClusterRole nodes/metrics du nœud, sans wildcard |
| PostgreSQL séparé/dashboard SELECT | Validé K8s, partiel global | SELECT oui, INSERT dashboard et DDL pipeline/train refusés | Compose conserve son identité bootstrap partagée |
| MinIO S3 minimal/Jupyter sans écriture | Validé K8s, partiel global | GET/PUT ingest, DELETE refusé ; Jupyter GET oui, PUT AccessDenied | Airflow Compose conserve sa clé root, non modifiée |
| Migration dédiée idempotente | Validé réel | Job complet + repeat already-applied ; rôle non admin | Bootstrap d’identité réservé à l’opérateur lab |
| Migration avant traitements | Réel + manifests | Gate refuse schéma absent ; schema-ready premier ; vérification avant métier | CronJobs suspendus, aucun NYC complet |
| Compatibilité SQL Compose/Swarm | Validé sur schéma legacy isolé | Ancien init.sql + init_db readonly, aucun registre créé par runtime | Aucun redéploiement ni mutation de leurs bases ; rendu complet Swarm échoué sur interpolation MinIO préexistante, schéma sans interpolation valide |
| Cinq dashboards Grafana | Validé réel | 4 démarrages isolés, 5 UID présents et stables ; 41 requêtes API sans erreur | Séries absentes laissées absentes |
| Persistance supervision | Config + accès aux données validés | Volumes nommés Prom/Grafana/Loki/Alloy/AM ; Prom 15 j, Loki 7 j | Pas de test de panne/restauration sur services actifs |
| Trivy images métier/infra inventoriées | Partiel, politique en échec | 25/27 ; C/H corrigibles et sans correctif ; runtime SQL/KSM scannés | Tag MinIO absent et ancien dashboard non exportable ; kind/Calico hors inventaire historique |
| Secrets non publiés | Contrôles ciblés validés | Ignorés, rapports allowlist, comparaisons en mémoire et canari | Scan historique Git ne couvre pas automatiquement nouveaux non suivis/historique |
| Préservation membre 4 | Validé | SHA-256 des 6 manifests originaux et SQL inchangés | Trois appels métier/alias modifiés et deux nouveaux modules documentés |
| Contraintes d’intervention | Validé | 17 conteneurs Compose mêmes IDs/StartedAt/RestartCount ; kubeconfig dédié ; aucun commit | Seules ressources temporaires propres aux tests nettoyées |

Preuves : [50/50](phase-f-results.json), [métriques/logs](phase-f-final-audit.json), [écarts Compose](phase-f-compose-identity-audit.json), [Trivy](../security/reports/final-audit.json), [deux références indisponibles](../security/reports/availability-final.json).

La conformité fonctionnelle du laboratoire est démontrée. La sécurité globale Compose, la couverture Trivy complète, les correctifs et la qualification de reprise restent explicitement ouverts.
