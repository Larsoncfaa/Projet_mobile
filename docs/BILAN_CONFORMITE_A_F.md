# Bilan de conformité — phases A à F

Établi le 25 décembre 2026 à partir de l’énoncé original actuellement placé dans
`README_ROLES_2_3.md`, des audits précédents et des essais de finalisation.
Les lettres ci-dessous suivent **l’énoncé** : C = Swarm, D = Kubernetes,
E = évolution. Aucun score estimé ne remplace une observation réelle.

## 1. Obligations encore ouvertes ou non intégralement démontrées

| Obligation | État exact à la finalisation | Action restante |
|---|---|---|
| Rapport PDF de 12 à 20 pages | `docs/rapport.pdf` absent | Rédiger/valider le rapport à partir de ce bilan et des JSON, intégrer des captures réelles |
| Noms des référents et contributions | Domaines documentés ; noms effectifs à valider par le groupe | Renseigner la répartition réelle ; chaque membre doit maîtriser chaque démonstration |
| Dépôt remis et accès enseignant | Six commits existants conservés ; modifications de travail non commitées pendant l’audit | Revoir les changements sans secrets, préparer les commits réels, vérifier le lien et l’accès lecture ; aucun push automatique effectué |
| Installation depuis un poste vierge | Environnement actuel validé, installation vierge non rejouée | Compléter/recetter la procédure hors créneau de soutenance ; ne pas reconstruire le poste stable pour simuler ce test |
| Portée stricte de la reprise métier Swarm | Panne réelle, reprise du checkpoint et succès d’un DAG isolé démontrés ; chaîne NYC complète sur Swarm non rejouée | Présenter ce périmètre représentatif sans l’assimiler au rejeu du DAG métier ; les vrais traitements sont démontrés sur Compose et sur les fixtures Kubernetes |
| Restauration après suppression littérale des anciens volumes | Restauration complète démontrée sur deux cibles vides neuves ; anciens volumes conservés | Expliquer la substitution au jury ; la suppression est exclue par la consigne de préservation |

La politique de sécurité interne reste en échec : **123 occurrences HIGH/CRITICAL
corrigibles** dans le dashboard et Airflow. L’énoncé exige l’exécution de Trivy,
pas un résultat « zéro CVE » ; les scans sont complets mais il serait faux de
présenter le projet comme entièrement sécurisé. Aucune exception globale ni
suppression de finding n’a été ajoutée. La remédiation contrôlée reste un travail
après soutenance, sans mise à niveau précipitée de la plateforme.

La prochaine échéance quotidienne Windows et les prochaines échéances Kubernetes
sont configurées ; leur survenue future n’a pas encore été observée. La tâche
Windows a, en revanche, été exécutée via le Planificateur et a terminé avec le
code **0** ; les Jobs Kubernetes issus des CronJobs ont été exécutés réellement.

## 2. Périmètre des trois environnements

| Cible | Rôle démontré | Données et isolation |
|---|---|---|
| Compose | Pipeline Airflow quotidien et entraînement hebdomadaire ; dashboard métier ; supervision | Données NYC réelles T1 2025, 10 628 641 courses nettoyées |
| Swarm dind | Trois managers, deux workers, stockage épinglé, secrets/configs, node-exporter global, panne calcul et reprise suivie par un DAG | Nouveau cluster `mobility-defense-*`, volumes neufs ; calcul à checkpoint synthétique ; Swarm hôte inchangé |
| Kubernetes kind | PostgreSQL/MinIO/PVC, dashboard, HPA, Jobs/CronJobs, persistance, rolling/rollback et politiques | Entrepôt distinct initialement vide, alimenté uniquement par les fixtures de 4 320 courses et 336 prévisions |

Le laboratoire est simulé sur un seul poste physique, ce que l’énoncé autorise.
Il ne démontre pas une disponibilité en cas de panne physique de ce poste.
Le dashboard Swarm reste à **0 réplique** pour préserver les ressources ; les
interfaces métier sont démontrées sur Compose et Kubernetes. Les services de
stockage Swarm sont bien actifs et les traitements déclarés conservent leurs
contraintes et réservations ; aucun nouveau traitement NYC complet n’a été lancé
dans les nœuds dind bornés en mémoire.

## 3. Phase A — images et traitements

| Exigence | Résultat | Preuves |
|---|---|---|
| Quatre images versionnées ingest/clean/aggregate/train | Validé, livraison `1.2.0`, publication/pull réels | `audit-release-images.json`, `audit-registry.json` |
| Slim, multi-stage, non-root, variables d’environnement, HEALTHCHECK, `.dockerignore` | Validé ; bases épinglées, configuration de sécurité inspectée | Dockerfiles, `audit-release-images.json`, `audit-final-checks.json` |
| Au moins trois mois et table des zones | Validé : janvier/février/mars 2025, quatre objets MinIO | `audit-storage.json`, `audit-runtime.json` |
| Contrôles qualité et agrégations horaires | Validé : dates/durées/distances/tarifs/zones, moyennes pondérées et bilan des rejets | Code métier, six tests unitaires, `audit-pipeline-results.json` |
| Idempotence | Deux passages synthétiques identiques ; second quotidien réel avec points de reprise ; zéro doublon réel | `audit-pipeline-results.json`, `audit-active-dags.json`, `audit-runtime.json` |
| Baseline puis modèle, prévisions hebdomadaires stockées | Validé : HGB Poisson + baseline saisonnière, évaluation chronologique | `audit-model-metrics.json`, `audit-runtime.json` |

Résultats métier réels :

| Mesure | Valeur |
|---|---:|
| Lignes brutes sur trois mois | 11 198 026 |
| Courses acceptées | 10 628 641 |
| Courses rejetées | 569 385 |
| Doublons `(source_month, source_row)` | 0 |
| Agrégats Blue / Green | 315 546 / 315 546 |
| Prévisions | 44 520 = 168 heures × 265 zones |
| MAE baseline / modèle | 4,37455 / 3,74823 |
| RMSE baseline / modèle | 12,99024 / 11,08269 |

Les prévisions vont du **1er au 7 avril 2025**, après le jeu traité. Elles ne sont
pas présentées comme une prévision de la semaine actuelle de décembre 2026.

Les tailles finales mesurées avant cette finalisation sont de **734 à 791 Mo**
pour les quatre traitements, contre environ 1,56 Go en `1.1.1` ; réductions
**49,43 % à 53,10 %**. Aucune nouvelle optimisation d’image n’a été entreprise
pendant la finalisation. Les nouveaux scans enregistrent les identifiants exacts
des artefacts locaux qu’ils ont réellement inspectés.

## 4. Phase B — plateforme locale et sauvegardes

| Exigence | Résultat | Preuves |
|---|---|---|
| PostgreSQL, MinIO, Airflow web/scheduler/base, dashboard et Jupyter | Services actifs ; interface Airflow sur **8089** | `soutenance-preflight.json`, Compose |
| Réseaux storage/processing/web séparés | Déclarés et utilisés ; réseaux de supervision supplémentaires | Compose, `audit-runtime.json` |
| Volumes nommés, DAG/références en lecture seule, tmpfs | Validé | Compose, DAG canonique, `audit-stateful-preservation.json` |
| Pipeline planifié et entraînement hebdomadaire | Deux DAG actifs : quotidien 02 h UTC ; dimanche 04 h UTC ; imports sans erreur | `audit-active-dags.json`, `audit-dag-loader.json` |
| Sauvegarde quotidienne | Tâche Windows `Mobility-DailyBackup` installée à 00:30 ; exécution par le Planificateur, résultat 0 | `soutenance-backup-schedule.json` |
| pg_dump, archives et restauration complète | SQL/S3 restaurés, archives froides de copies restaurées puis seconde restauration ; aucune suppression de volume source | `foundations-backup-results.json` |
| Airflow, logs et modèle sauvegardés/restaurés | Métadonnées Airflow, logs et résultats inclus dans la sauvegarde quotidienne et restaurés à part | `soutenance-backup-supplements.json` |

Preuve de sauvegarde/restauration du **25 décembre à 16:57:25 UTC** : données SQL
inchangées, **4 objets S3 / 189 478 400 octets**, métadonnées et SHA-256 vérifiés.
Deux paires de volumes vides distinctes ont reçu les restaurations logique puis
à froid. L’archive ne provient jamais d’un répertoire PostgreSQL actif copié à
chaud. Les dumps PostgreSQL fournissent la cohérence transactionnelle.

Compléments restaurés : **6 exécutions Airflow**, **32 fichiers de logs** et
**4 fichiers de modèle/résultats**, avec comparaison exacte des empreintes. Les
nouveaux volumes sont conservés. Le déclenchement de contrôle par le Planificateur
a ensuite créé une sauvegarde supplémentaire à **17:30:09 UTC** et terminé avec
le code 0. La future échéance de 00:30 n’est pas présentée comme déjà exécutée.

Le nettoyage réel initial a pris **1 056,75 s** pour initialiser les points de
reprise ; le suivant **17,66 s**. Agrégations suivantes : **6,78 s Blue**, **6,62 s
Green** ; entraînement hebdomadaire **39,23 s**. Une exécution créée mais encore
en attente ne constitue jamais une preuve de réussite.

## 5. Phase C — Docker Swarm

| Exigence | Résultat | Preuves |
|---|---|---|
| Trois managers et deux workers | **5 Ready**, leader + deux managers joignables + deux workers | `soutenance-swarm-setup.json`, préflight |
| Stockage épinglé `storage=true` | PostgreSQL et MinIO **1/1**, placés sur le manager de stockage | `lab/soutenance/swarm-stack.yaml`, script de préparation |
| Calcul `compute=true` et réservations | Deux workers étiquetés ; contraintes/réservations déclarées ; test de reprise avec réservation 64 Mo | Stack, `soutenance_swarm.py` |
| Identifiants en secrets, configuration en configs | Trois secrets et trois configs créés dans le nouveau Swarm | Stack et préparation reproductible ; valeurs non publiées |
| Node-exporter global | **5/5** | `soutenance-swarm-setup.json`, préflight |
| Panne d’un nœud de calcul et reprise du DAG | Worker arrêté, remplacement sur l’autre worker, checkpoint **13 → 60**, DAG isolé en succès, cinq nœuds rétablis | `soutenance-swarm-failover.json`, `soutenance-swarm-dag.json` |

Temps de la panne jusqu’à la fin du checkpoint : **70,06 s**. Les trois managers
restent disponibles. Avec trois managers, le quorum vaut deux ; le test exécuté
porte sur un worker, pas sur une panne physique de manager.

Le DAG de démonstration utilise sa propre base Airflow SQLite et suit un calcul
synthétique à état durable PostgreSQL. Il ne remplace pas le DAG métier, ne
modifie pas son historique et ne prétend pas rejouer les dix millions de courses.
Le nœud en panne a été réactivé et node-exporter est revenu à 5/5.

## 6. Phase D — Kubernetes

| Exigence | Résultat | Preuves |
|---|---|---|
| PostgreSQL/MinIO avec PVC, Secrets/ConfigMaps | PostgreSQL et MinIO disponibles ; PVC **2 GiB / 1 GiB** ; résultats train **1 GiB** | Préflight, manifests et cluster actif |
| Dashboard Deployment + Service | Image `1.2.0`, au moins deux réplicas disponibles, Service ClusterIP | `soutenance-k8s-preparation.json`, préflight |
| Traitements en Jobs/CronJobs, requests/limits train | Deux Jobs réels Complete issus des templates, pipeline et train ; ressources déclarées | `soutenance-k8s-pipeline.json`, `lab/soutenance/cronjobs.yaml` |
| Planification Kubernetes | Deux CronJobs actifs seulement sur les fixtures isolées, quotidien 02 h et hebdomadaire dimanche 04 h ; pas de téléchargement externe de repli | `soutenance-k8s-schedules.json` |
| HPA sur dashboard | API Metrics Server disponible avec TLS vérifié, cible CPU 70 %, **2 → 5 → 2** | `soutenance-k8s-hpa.json` |
| Suppression d’un Pod PostgreSQL sans perte | UID de Pod changé, même UID de PVC/PV ; effectifs et empreintes identiques | `soutenance-k8s-persistence.json` |

Le laboratoire, vérifié initialement vide, a reçu uniquement trois mois
synthétiques de deux zones : **4 320 courses acceptées, 3 rejets, 4 320 agrégats
par schéma et 336 prévisions**. Les CronJobs actifs utilisent cet entrepôt distinct
de Compose, une période figée et un délai de rattrapage limité à 300 secondes.
L’activation est conditionnée par le contrôle des fixtures ; elle ne crée pas un
second ordonnanceur sur l’entrepôt réel. La future exécution par l’horloge reste à
observer ; les Jobs manuels issus des mêmes templates ont terminé réellement.

La charge HPA était un processus CPU de 100 secondes dans un Pod du dashboard,
avec vraies métriques et limites de ressources. Aucun compteur synthétique n’a
été injecté dans l’API Metrics. Les PVC sont `local-path` sur le nœud kind :
persistance après perte de Pod démontrée, pas après perte physique du nœud.

## 7. Phase E — mises à jour et Blue/Green

| Exigence | Résultat | Preuves |
|---|---|---|
| Rolling update sans interruption avec readiness | **371 requêtes HTTP, 0 échec**, version 1.1.1 puis 1.2.0 | `soutenance-k8s-rolling.json` |
| Retour arrière réel | `kubectl rollout undo`, retour observé à 1.1.1 puis remise finale à **1.2.0** | Même preuve et historique du Deployment |
| Green ajoute un indicateur | `avg_tip_amount` distinct de Blue, calculé dans le schéma Green et affiché | Code aggregate/dashboard, `audit-blue-green.json` |
| Même période, comparaison avant bascule | **315 546 lignes et 10 628 641 courses** de chaque côté ; après réagrégation, zéro différence des colonnes communes | `audit-runtime.json` |
| Bascule puis retour | Blue → Green → Blue exécutés avec trois rendus métier réels, sans déplacement de données | `audit-dashboard-switch.json` |

Les premiers essais de continuité n’étaient pas concluants : **82/82** requêtes
échouaient avec l’affinité ClientIP non supportée par le module `recent` du noyau
WSL de ce poste ; après sa suppression, **5/332** interruptions restaient au
drainage. Le Service utilise désormais `sessionAffinity: None`, puis un `preStop`
de cinq secondes laisse les endpoints se retirer avant l’arrêt du serveur.
Le résultat final 0/371 n’efface pas ces échecs initiaux, dont le premier rapport
est conservé. Aucun module noyau ni réglage système n’a été changé.

## 8. Phase F — supervision et sécurité

| Exigence | Résultat | Preuves |
|---|---|---|
| Grafana : tâches, lignes, rejets, fraîcheur, ressources Jobs | **5 dashboards**, trois datasources, **41 expressions** exécutées sans erreur ; données réelles et mesures de Jobs | `soutenance-grafana-live.json`, `phase-f-final-audit.json` |
| Alertes >26 h, rejets >5 %, échec DAG | Règles et tests Prometheus présents et exécutés ; taux réel **5,6119 %** ; acheminement d’une alerte factice vers Alertmanager | `audit-monitoring-tests.json`, `soutenance-alertmanager.json` |
| Collecte opérationnelle | **9 cibles sur 9 UP** | `soutenance-preflight.json` |
| Logs centralisés et filtrage | Marqueurs Docker/Kubernetes présents dans Loki ; canari ressemblant à un identifiant absent | `soutenance-observability.json` |
| Mesures de Jobs | CPU/RAM positifs, durée du Job de preuve **215 s**, **8 contrôles sur 8 réussis** | Même preuve |
| Trivy des images 1.2.0 | **6/6 scans complets**, findings conservés, politique en échec | `security/reports/soutenance-1.2.0-summary.json` |
| Réseau, Jupyter sans écriture MinIO, RBAC | **29 contrôles d’accès réussis** antérieurs, périmètre SQL/S3 conservé ; nouveau client de démonstration limité au port dashboard | `audit-phase-f-access.json`, NetworkPolicies |

Grafana 13 conserve ici les dashboards dans son stockage unifié `resource` : la
table historique `dashboard` est vide, ce qui ne signifie pas absence de
dashboards. Les cinq UID ont été vérifiés dans un snapshot cohérent en lecture
seule du stockage actif ; l’utilisateur a confirmé son accès interactif. Aucun
compte ni mot de passe n’a été réinitialisé.

Les alertes DataStale et DAGFailure sont testées par promtool ; leurs conditions
n’ont pas été artificiellement imposées aux données ou au DAG de production.
Le test d’acheminement réel utilise un Job volontairement échoué dans le
laboratoire ; il a été nettoyé après réception. Alertmanager est local : aucun
email ou message externe n’a été envoyé.

### Nouveaux scans Trivy

Scanner `aquasec/trivy:0.68.2`, exécution le 25 décembre à partir de 16:41 UTC,
base mise à jour le 24 décembre à 19:11 UTC, téléchargée le 25 à 01:14 UTC,
prochaine échéance annoncée à 19:11 UTC. Il s’agit de nouveaux scans des artefacts
`1.2.0`, avec la base locale encore dans son intervalle de mise à jour ; ce n’est
pas l’affirmation d’un téléchargement de base à chaque scan.

| Image | CRITICAL | HIGH | Occurrences totales | HIGH/CRITICAL corrigibles |
|---|---:|---:|---:|---:|
| ingest 1.2.0 | 0 | 53 | 220 | 0 |
| clean 1.2.0 | 0 | 53 | 220 | 0 |
| aggregate 1.2.0 | 0 | 53 | 220 | 0 |
| train 1.2.0 | 0 | 53 | 220 | 0 |
| dashboard 1.2.0 | 0 | 55 | 226 | 2 |
| airflow 1.2.0 | 19 | 339 | 1 434 | 121 |

Les occurrences se répètent entre images : leur somme n’est pas un nombre de CVE
uniques. Aucun scan n’est présenté comme « propre ». Les images n’ont pas été
reconstruites après ces scans pendant cette finalisation.

## 9. Corrections bloquantes apportées et échecs conservés

- Dashboard/HPA/API Metrics Kubernetes absents : déploiement ajouté dans le
  laboratoire, TLS vérifié ; pas de changement de base de données Compose.
- Les Jobs n’avaient pas le label d’accès MinIO : label ajouté, aucune ouverture
  de NetworkPolicy PostgreSQL ou S3 au-delà des rôles autorisés.
- MinIO Swarm héritait d’un entrypoint binaire incompatible avec sa commande
  shell : entrypoint corrigé ; interpolation et types du rendu Compose/Swarm
  corrigés dans le générateur du laboratoire.
- Le redémarrage dind échouait sur un PID périmé : entrypoint officiel restauré,
  avec mêmes adresses, volumes et identifiants des workers.
- Un tunnel metrics restait bloqué sans se terminer : redémarrage de son seul
  processus enfant, puis ajout d’un contrôle de santé dans le superviseur.
- La collecte récursive des fichiers dind surchargeait cAdvisor : métriques disque
  non utilisées par les dashboards exclues, exclusions par défaut conservées ;
  CPU/RAM/réseau maintenus et neuf cibles de nouveau UP.
- Affinité ClientIP incompatible et drainage HTTP insuffisant : corrections
  décrites en phase E, puis nouvelle mesure sans interruption.
- Sauvegarde quotidienne absente : tâche Windows installée, testée et complétée
  par métadonnées/logs Airflow et modèle ; restauration des compléments validée.

Un premier test d’observabilité a réellement échoué pendant les problèmes de
collecteurs ; `soutenance-observability-initial.json` est conservé. Le nouveau test
réussit 8/8 après correction. Un premier restore Airflow a également échoué ;
son diagnostic initial n’a pas été conservé, donc sa cause précise n’est pas
établie. Une course à l’initialisation était possible avec `pg_isready` seul : le
test attend désormais une connexion SQL réellement stable et la restauration
suivante a réussi. Les volumes sources n’ont
jamais été réinitialisés pour contourner un échec.

## 10. Utilisation dans le rapport collectif

Structure suggérée pour les 12 à 20 pages : contexte/données/modèle (2 pages),
architecture et choix Docker/Compose/volumes (3), Swarm/quorum/panne (2),
Kubernetes/HPA/persistance (2), rolling/rollback/Blue-Green (2), supervision et
sécurité (2), résultats/limites/répartition (1 à 2). Mettre les listes de CVE et
les commandes longues en annexes. Insérer des captures authentiques avec date,
unité, contexte et légende ; ne pas présenter les fixtures comme les données NYC.

Le guide de répétition est [GUIDE_SOUTENANCE.md](GUIDE_SOUTENANCE.md). Le contrôle
rapide actuel est `python scripts/check_soutenance.py`. Les anciens validateurs
spécifiques à la phase F historique imposaient des CronJobs suspendus : ils ne
sont pas le préflight du scénario complet désormais doté de CronJobs
synthétiques actifs. Leur périmètre historique n’est pas assimilé à l’état final.

### Contrôles de fichiers

La compilation Python des scripts de finalisation réussit. Le contrôle global `git diff --check` signale des espaces en fin de ligne dans l’énoncé collé par l’utilisateur dans `README_ROLES_2_3.md` ; ce fichier source a été conservé tel quel. Le contrôle des autres modifications est distingué de ce résultat global : ces espaces de mise en forme ne sont pas masqués ni considérés comme une panne fonctionnelle.
