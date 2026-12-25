# Audit fonctionnel et technique — Projet_mobile

> État de soutenance : consulter la section 11 et [le bilan A à F](BILAN_CONFORMITE_A_F.md). Les sections précédentes conservent la chronologie des audits.

25 décembre 2026, branche `role5-monitoring-security`. Corrections dans le répertoire de travail, sans commit. Aucun volume persistant ni base supprimé ou réinitialisé. PostgreSQL et MinIO n’ont pas été recréés pendant cet audit.

## 1. Anomalies confirmées et causes

| Constat initial | Cause | Correction |
|---|---|---|
| Calendriers désactivés ; entraînement en pause | Variable `MOBILITY_ENABLE_SCHEDULES=false` et pause persistée | Calendriers activés et deux DAG dépausés |
| Deux DAG exécutés malgré un seul dans `airflow/dags` | Bind mount réel sur `airflow/dags_next` | Source canonique `airflow/dags`, chargeur de compatibilité dans `dags_next` |
| Compose exécutait `1.0.0` malgré `1.1.1` préparée | `.env` ancien et conteneurs non mis à jour | Livraison `1.2.0` construite, publiée, déployée sur Airflow et le dashboard |
| Capteur hebdomadaire mal aligné | Calcul erroné et ancien premier intervalle lors de l’activation | Attente du quotidien éligible le plus récent, même en cours/en attente |
| Retraitement de tout l’historique | Aucun court-circuit utilisant les points de reprise | Empreinte de traitement et contrôle des effectifs/totaux |
| Pourboire absent du dashboard Green | Requête limitée aux colonnes Blue | Sélection et affichage de `avg_tip_amount` pour Green |
| Images volumineuses | Dépendances trop larges et roues conservées dans une couche | Dépendances propres aux traitements, roues montées uniquement pendant l’installation |
| Builder Bookworm, runtime Trixie | Bases différentes | Même base Python/Trixie épinglée par digest pour les quatre traitements |
| Contrôle de migration bloquant | Marqueur absent de la base historique | Migration additive explicite, sans réinitialisation |
| Registre Swarm injoignable | Nom DNS réservé au réseau kind | `localhost:5001` pour ce poste Compose/Swarm ; `mobility-registry:5000` pour kind |

## 2. Points déjà corrects

Le DAG réellement monté séparait déjà quotidien et hebdomadaire. Green calculait déjà `AVG(tip_amount)` dans son propre schéma. Clés primaires, isolation Blue/Green, remplacement mensuel transactionnel et clés MinIO stables existaient. L’entraînement produisait déjà 168 heures par zone. Multi-stage, non-root, HEALTHCHECK et versions explicites sont conservés.

## 3. Corrections et justifications

Quotidien : `0 2 * * *` UTC. Hebdomadaire : `0 4 * * 0`. Déclenchement manuel maintenu, `catchup=False`, `max_active_runs=1` par DAG, deux nouvelles tentatives avec temporisation croissante. Aucun entraînement dans le quotidien. Le capteur attend le quotidien pertinent, plutôt qu’un ancien succès pendant une mise à jour.

Le point de reprise du nettoyage comprend SHA-256 brut, identifiants des zones, bornes tarifaires, durée maximale et version de transformation. Le champ historique `source_sha256` propage cette empreinte de traitement jusqu’aux agrégats et au modèle ; le SHA-256 physique reste dans `quality.reasons.raw_sha256`, et `raw_sha256` en local. La première réévaluation initialise les points de reprise ; les suivants évitent les mois inchangés. Modifier les règles invalide le point de reprise. Le remplacement mensuel reste atomique et transactionnel.

Les agrégations ne réutilisent un résultat que si empreinte, effectif et total correspondent au nettoyage. Blue/Green restent indépendants. La bascule du dashboard ne copie ni ne déplace de données et a été testée avec un rendu Streamlit réel.

Les dépendances complètes de développement restent dans `role1-mobilite/requirements.txt`. Les images n’installent plus les outils de tests/graphiques. Compatibilité vérifiée par imports, `pip check` et exécutions réelles.

## 4. Versions et registres

Versions `1.0.0`, `1.1.0`, `1.1.1` conservées ; les six images `1.0.0` ont aussi été publiées dans le registre accessible pour le rollback. Aucun tag `latest` créé ou utilisé.

Les trois anciennes versions ont les mêmes versions des huit bibliothèques principales inspectées. Entre `1.0.0` et `1.1.0`, les sources `train`, `common`, `migrate`, `schema`, `clean`, `aggregate` diffèrent. Entre `1.1.0` et `1.1.1`, les sources Python inspectées sont identiques ; les identifiants et couches d’images diffèrent. Preuve : `audit-old-images.json`.

Les configurations applicatives Compose, Swarm et Kubernetes de base ciblent `1.2.0`. Swarm utilise ici le registre loopback : un cluster distant nécessiterait une adresse routable depuis chaque nœud. Le stack `heartdisease` n’a pas été modifié.

L’overlay historique `lab/phase-f` conserve son environnement de démonstration, ses images SQL de test et ses CronJobs suspendus. Il n’a pas été promu en parallèle de Compose. Ses accès actifs et son rendu serveur ont été revérifiés. Les manifests applicatifs de base `k8s/` ciblent `1.2.0` ; le laboratoire de sécurité actif n’a pas été redéployé.

## 5. Commandes et tests réellement exécutés

| Vérification | Preuve dans `docs/` |
|---|---|
| Inventaire initial Docker, mounts, SQL et doublons | `audit-runtime-before.json` |
| Deux passages synthétiques, MinIO inchangé, points de reprise | `audit-pipeline-results.json` |
| Imports, calendriers activés/désactivés, vrai DockerOperator, StatsD | `audit-airflow-results.json` |
| Calendriers, pauses, exécutions et tâches réelles | `audit-active-dags.json` |
| Blue/Green, arrondis et pourboires | `audit-blue-green.json` |
| Bascule Compose et trois rendus métier | `audit-dashboard-switch.json` |
| Build, push, pull, `pip check` des six images | `audit-release-images.json` |
| Configurations effectives et sources des quatre images identiques au projet | `audit-deployments.json` |
| Registre et anciennes images | `audit-registry.json`, `audit-rollback-images.json` |
| Téléchargements réels par kind | `audit-kind-image-pulls.json` |
| MinIO et provenance PostgreSQL | `audit-storage.json` |
| Réseau, identités, RBAC phase F | `audit-phase-f-access.json` |
| Rendu serveur de 53 ressources, sans application | `audit-kubernetes-dryrun.json` |
| Tests Prometheus généraux et Kubernetes | `audit-monitoring-tests.json` |
| Loki, Alloy et proxy natifs | `../monitoring/validation/logging-native.json` |
| Métriques du modèle réel | `audit-model-metrics.json` |
| Services avec état et mounts préservés | `audit-stateful-preservation.json` |

Six tests unitaires passent, dont réutilisation puis invalidation du point de reprise après modification des règles. Le test de confidentialité, la compilation Python et `git diff --check` ont été exécutés.

Un premier essai Airflow isolé a échoué car son tag n’était pas encore publié ; il a réussi après publication. Une revue automatique a expiré ; la relance autorisée a abouti. Une comparaison avec l’ancienne référence `.foundation-work/baseline.json` a échoué pour MinIO : cette référence précède l’audit et son identifiant était déjà obsolète. La preuve pertinente utilise l’inventaire de cet audit et les dates réelles de démarrage, sans transformer cette ancienne comparaison en succès.

## 6. Résultats chiffrés

Initialement : **10 628 641 courses nettoyées, zéro doublon** ; Blue/Green : **315 546 lignes** et **10 628 641 courses** chacune, même période janvier-mars 2025. Les 7 778 différences d’égalité stricte des moyennes sont des arrondis : écart maximal `3,3751e-14`, aucune différence significative à `1e-8`. Green : 315 546 moyennes de pourboire non nulles.

Synthétique : **4 320 courses**, **3 rejets**, **4 320 agrégats par schéma**, **336 prévisions = 168 heures × 2 zones**. Empreintes agrégats/prévisions identiques entre les passages ; clés, tailles, ETag et dates de modification MinIO inchangés.

Réel : **44 520 prévisions = 168 heures × 265 zones**, du **1er au 7 avril 2025**. MinIO : **4 objets**, **189 478 400 octets**, trois empreintes brutes correspondant aux sources PostgreSQL. Modèle initial : MAE `3,7482` contre `4,3746` pour la baseline ; RMSE `11,0827` contre `12,9902`.

Après les exécutions réelles, les effectifs sont inchangés : **10 628 641 courses, zéro doublon, 315 546 lignes par schéma, 44 520 prévisions**. Blue et Green sont même strictement identiques sur leurs colonnes communes après réagrégation : **zéro différence**. Preuve finale : `audit-runtime.json`.

Les trois exécutions Airflow sont **success** : quotidien planifié, quotidien manuel `audit_1_2_0_daily`, hebdomadaire planifié. Aucune erreur d’import. Prochaines créations automatiques constatées : **26 décembre à 02 h UTC**, **27 décembre à 04 h UTC**.

Nettoyage initial : **1 056,75 s** ; passage suivant : **17,66 s**. Agrégations suivantes : **6,78 s Blue**, **6,62 s Green**. Entraînement hebdomadaire : **39,23 s**. Les points de reprise ont donc été vérifiés sur les données réelles, en plus du test synthétique.

**29 contrôles d’accès phase F sur 29 réussis**, deux fichiers de tests Prometheus réussis, 53 ressources acceptées en rendu serveur. Les six tests unitaires utilisent l’image conservée avec dépendances de développement `1.1.1` et les sources actuelles montées ; les passages complets utilisent les images de production finales `1.2.0`.

| Image | Taille 1.1.1 (octets) | Taille 1.2.0 (octets) | Réduction |
|---|---:|---:|---:|
| ingest | 1,564,416,412 | 791,051,863 | 49.43 % |
| clean | 1,564,416,406 | 791,051,857 | 49.43 % |
| aggregate | 1,564,416,430 | 733,779,152 | 53.1 % |
| train | 1,564,416,406 | 762,105,850 | 51.28 % |

Tailles issues de `docker image inspect`, et non d’une estimation. Provenance et contrôles finaux : `audit-final-checks.json` ; tailles : `audit-image-size-comparison.json`.


## 7. Limites et anomalies restantes

Les sept jours suivent l’origine historique `2025-04-01` ; ce n’est pas la semaine suivant décembre 2026. Pour prévoir la semaine actuelle, il faut des données récentes et une origine adaptée. Aucune donnée manquante n’a été inventée ou remplacée par des zéros.

Les anciens scans de vulnérabilités ne constituent pas un nouveau scan `1.2.0`. Swarm : rendu valide et registre vérifié, sans nouvelle démonstration de failover multi-nœuds. Kubernetes : images disponibles et manifests de base cohérents, laboratoire de sécurité conservé dans son état existant. Ces limites ne sont pas présentées comme des tests réussis de déploiement complet.

## 8. Reproduction pendant la soutenance

Depuis la racine du projet, dans PowerShell :

```powershell
# Imports, calendriers, pauses et exécutions : lecture seule
python scripts/audit_active_dags.py
# Provenance et rendu des trois environnements, sans afficher les secrets
python scripts/audit_deployments.py
# MinIO et empreintes PostgreSQL
python scripts/audit_storage.py
# Inventaire et SQL réels : plus long sur 10 millions de lignes
python scripts/audit_runtime.py
# Deux passages isolés sans téléchargement TLC
.\.venv\Scripts\python.exe scripts/test_foundations.py
# Airflow isolé, vrai DockerOperator
python scripts/test_airflow_foundations.py
# Bascule réelle et retour à Blue
python scripts/audit_dashboard_switch.py
# Réseau, droits et RBAC du laboratoire kind
python scripts/test_phase_f.py
python scripts/validate_logging_config.py
python scripts/test_security_redaction.py
git diff --check
```

`audit_active_dags.py --trigger daily` et `--trigger weekly` soumettent chacun un identifiant stable et ne le créent pas deux fois. Pour une nouvelle démonstration :

```powershell
docker compose exec -T airflow-scheduler airflow dags trigger mobility_q1_pipeline
docker compose exec -T airflow-scheduler airflow dags trigger mobility_weekly_train
docker compose exec -T airflow-scheduler airflow dags list-import-errors
```

L’hebdomadaire attend le quotidien pertinent en cours. Constater la réussite du DAG est nécessaire : sa création ne prouve rien. Les tests isolés conservent leurs volumes et ne suppriment aucun volume existant. La bascule recrée uniquement le dashboard.

## 9. Fichiers modifiés

Fichier local ignoré par Git : `.env` (registre, tag, activation des calendriers et dossier DAG ; secrets conservés).

Fichiers suivis modifiés et nouveaux fichiers de travail :

- `.env.example`
- `airflow/dags/mobility_pipeline.py`
- `airflow/dags_next/mobility_pipeline.py`
- `compose.yaml`
- `config/release.env`
- `config/swarm-release.env`
- `dashboard/app.py`
- `docker/Dockerfile.aggregate`
- `docker/Dockerfile.clean`
- `docker/Dockerfile.ingest`
- `docker/Dockerfile.train`
- `docs/AUDIT_FONCTIONNEL_TECHNIQUE.md`
- `docs/audit-active-dags.json`
- `docs/audit-airflow-results.json`
- `docs/audit-blue-green.json`
- `docs/audit-dashboard-switch.json`
- `docs/audit-deployments.json`
- `docs/audit-final-checks.json`
- `docs/audit-image-size-comparison.json`
- `docs/audit-kind-image-pulls.json`
- `docs/audit-kubernetes-dryrun.json`
- `docs/audit-model-metrics.json`
- `docs/audit-monitoring-tests.json`
- `docs/audit-old-images.json`
- `docs/audit-phase-f-access.json`
- `docs/audit-pipeline-results.json`
- `docs/audit-registry.json`
- `docs/audit-release-images.json`
- `docs/audit-rollback-images.json`
- `docs/audit-runtime-before.json`
- `docs/audit-runtime.json`
- `docs/audit-stateful-preservation.json`
- `docs/audit-storage.json`
- `k8s/04-pipeline.yaml`
- `k8s/05-dashboard.yaml`
- `monitoring/validation/logging-native.json`
- `role1-mobilite/mobility/aggregate.py`
- `role1-mobilite/mobility/clean.py`
- `role1-mobilite/requirements-aggregate.txt`
- `role1-mobilite/requirements-clean.txt`
- `role1-mobilite/requirements-ingest.txt`
- `role1-mobilite/requirements-train.txt`
- `role1-mobilite/tests/test_pipeline.py`
- `scripts/audit_active_dags.py`
- `scripts/audit_dashboard_switch.py`
- `scripts/audit_deployments.py`
- `scripts/audit_release.py`
- `scripts/audit_runtime.py`
- `scripts/audit_storage.py`
- `scripts/build_release.py`
- `scripts/configure_foundations.py`
- `scripts/deploy_audit_release.py`
- `scripts/test_airflow_foundations.py`
- `scripts/test_foundations.py`
- `swarm/stack.yml`


## 10. Complément : récursion du chargeur Airflow

Le chargeur intermédiaire cité dans le signalement avait un défaut réel introduit pendant l’audit : sous le bind mount historique `airflow/dags_next:/opt/airflow/dags`, l’expression `Path(__file__).resolve().parents[1] / "dags" / "mobility_pipeline.py"` redésignait `/opt/airflow/dags/mobility_pipeline.py`, donc le chargeur lui-même. `exec(compile(..., __file__, ...))` conservait ce même chemin et relançait indéfiniment le chargeur. La présence du fichier ne suffisait pas à valider sa destination.

Lors du contrôle de ce complément, la commande active retournait déjà `No data found` et le montage actif pointait sur la source canonique ; l’erreur n’était donc plus reproductible dans cette configuration. Ce constat est distingué du défaut confirmé dans l’ancienne version intermédiaire. Le chargeur de compatibilité restait à durcir pour empêcher une nouvelle récursion en cas de mauvais montage.

### Correction appliquée

- `airflow/dags/mobility_pipeline.py` reste l’unique définition des deux DAG.
- `airflow/dags_next/mobility_pipeline.py` est uniquement un chargeur de compatibilité, sans copie des définitions.
- `Path.samefile()` rejette l’autoréférence, y compris lorsqu’un même fichier est exposé sous deux chemins de bind mount. Une simple comparaison de chemins résolus ne couvre pas ce second cas.
- `runpy.run_path()` charge la source canonique avec son propre `__file__`. Seuls ses objets `DAG` sont exportés.
- Si aucun fichier canonique distinct n’est disponible, le chargeur échoue immédiatement avec une erreur explicite de configuration, sans récursion et sans masquer l’erreur.

### Chemins et déploiements vérifiés

Compose monte `airflow/dags` en lecture seule à `/opt/airflow/dags`, et expose la même source à `/opt/airflow/canonical` pour le mode historique. Ces deux chemins ne sont pas deux copies du code. Le second chemin est hors du dossier analysé par Airflow, donc il ne crée pas de découverte supplémentaire des DAG. Les services `airflow-init`, `airflow-scheduler` et `airflow-webserver` sont cohérents.

Swarm ne déploie aucun service Airflow et aucun montage de DAG. Kubernetes ne déploie aucun Airflow dans les manifests applicatifs vérifiés ; il utilise les CronJobs `pipeline-daily` et `train-weekly`. Aucun changement de ces manifests n’était nécessaire pour cette correction.

### Tests et preuves

Commande exécutée :

```powershell
python scripts/test_dag_loader.py
```

Trois configurations réelles en conteneurs isolés, sans réseau ni base Airflow connectée : montage canonique valide, montage historique valide, double montage du chargeur sur lui-même volontairement incorrect. Les deux premiers importent exactement `mobility_q1_pipeline` et `mobility_weekly_train`. Le troisième produit l’erreur de configuration attendue et aucune `RecursionError`.

Dans les services actifs, les deux DAG sont importés par le scheduler et le webserver. Pour chacun, `airflow dags list-import-errors` termine avec le code 0 et affiche `No data found`. Compilation Python et `git diff --check` réussis.

Preuve détaillée : [audit-dag-loader.json](audit-dag-loader.json). Le test compare des lectures PostgreSQL avant/après avec `default_transaction_read_only=on`, ainsi que les identifiants, dates de démarrage et mounts des trois services avec état. Aucun redémarrage ni migration n’a été nécessaire pour ce complément.

Résultats avant/après identiques : **6 exécutions Airflow historiques**, **27 instances de tâches**, **10,628,641 courses nettoyées**, **315,546 agrégats Blue**, **315,546 agrégats Green**, **44,520 prévisions**. Les états et identifiants des anciennes exécutions sont inchangés ; les conteneurs PostgreSQL et MinIO et leurs mounts persistants sont inchangés.

Fichiers de ce complément : `airflow/dags_next/mobility_pipeline.py`, `scripts/test_dag_loader.py`, `docs/audit-dag-loader.json` et le présent compte rendu.

## 11. État final pour la soutenance

La finalisation s’appuie désormais sur l’énoncé original présent dans `README_ROLES_2_3.md`. Le [bilan A à F](BILAN_CONFORMITE_A_F.md) suit les lettres de cet énoncé et le [guide de 20 minutes](GUIDE_SOUTENANCE.md) contient les commandes et interfaces vérifiées.

Les limites antérieures « Swarm seulement rendu » et « dashboard/HPA Kubernetes non déployés » sont levées sur les laboratoires isolés : trois managers et deux workers Ready, panne et reprise à checkpoint suivie par un DAG Airflow isolé ; dashboard Kubernetes, HPA 2 → 5 → 2, Jobs synthétiques Complete et persistance après recréation du Pod PostgreSQL. Rolling update et rollback : 371 requêtes HTTP, zéro interruption au dernier essai, retour final à 1.2.0.

Les CronJobs Kubernetes sont maintenant actifs exclusivement sur des fixtures dans leur propre entrepôt, après validation de 4 320 courses et 336 prévisions. La production Compose conserve ses deux DAG et ses données réelles. Les anciennes indications de suspension concernent la phase historique, pas ce nouveau scénario.

Six nouveaux scans Trivy 1.2.0 sont complets, mais la politique reste en échec : 2 occurrences HIGH/CRITICAL corrigibles pour le dashboard et 121 pour Airflow, sans suppression des autres findings. Aucune mise à niveau risquée n’a été entreprise. La sauvegarde quotidienne a été installée puis exécutée par le Planificateur avec résultat 0 ; les restaurations de SQL/S3, métadonnées Airflow, logs et modèle dans de nouveaux volumes ont été vérifiées.

Corrections bloquantes de cette étape : labels MinIO des Jobs, entrypoint MinIO Swarm, redémarrage dind sur PID périmé, affinité ClientIP incompatible avec le module recent manquant du noyau WSL, drainage de cinq secondes avant arrêt du dashboard, tunnel metrics surveillé et collecte cAdvisor limitée aux familles utiles aux dashboards. Les échecs initiaux restent documentés dans le bilan ; ils ne sont pas présentés comme des réussites.

Le contrôle `python scripts/check_soutenance.py` distingue explicitement l’aptitude fonctionnelle de la politique de sécurité. Les données Compose sont toujours de 10 628 641 courses, 315 546 agrégats par schéma et 44 520 prévisions ; les identifiants et dates de démarrage des services PostgreSQL/MinIO de production sont inchangés. Aucun volume persistant existant n’a été supprimé. Aucun commit ni push n’a été effectué ; le rapport PDF et la validation des contributions restent à la charge du groupe.
