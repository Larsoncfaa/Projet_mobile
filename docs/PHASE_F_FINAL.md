# Phase F — bilan final, architecture et guide

**25 décembre 2026 : 50 contrôles sur 50 réussis dans mobility-lab.** Les deux échecs SQL initiaux sont corrigés. Ce résultat qualifie les contrôles du laboratoire ; il ne signifie ni absence de vulnérabilités, ni durcissement des identités Compose historiques. La politique Trivy reste en échec.

Références : [matrice de conformité](PHASE_F_CONFORMITE.md), [soutenance et contribution au rapport](PHASE_F_SOUTENANCE.md), [50 contrôles](phase-f-results.json), [audit réel de supervision](phase-f-final-audit.json), [inventaire](phase-f-inventory.json), [Trivy final](../security/reports/FINAL_AUDIT.md). Le [bilan initial 48/50](phase-f-results-initial.json) est conservé.

## Architecture consolidée

```mermaid
flowchart TB
 subgraph Lab[Cluster kind mobility-lab — Calico Iptables/VXLAN]
  subgraph App[Namespace mobility — deny ingress/egress par défaut]
   MG[Job migration — propriétaire dédié] --> PG[(PostgreSQL lab)]
   CH[Gate de migration — SELECT seulement] --> PG
   CH --> PJ[Pipeline et train — CronJobs suspendus]
   PJ --> PG
   PJ --> S3[(MinIO lab — identités GET/PUT séparées)]
   D[Dashboard — SELECT] --> PG
   J[Jupyter représentatif — GET seulement] --> S3
  end
  subgraph Mon[Namespace mobility-monitoring — deny par défaut]
   KS[kube-state-metrics]
   KP[Pont kubelet — nodes/metrics du seul nœud]
   AL[Alloy — pods/log mobility seulement]
   EP[Proxy CONNECT — domaine TLC seulement]
  end
  PJ --> EP
 end
 KS --> KP
 AL --> KP
 KP --> PF[Tunnel localhost 19341 — métriques uniquement]
 PF --> PR[Prometheus Compose existant]
 AL --> LK[Loki existant — 7 jours]
 PR --> AM[Alertmanager — récepteur local]
 PR --> GF[Grafana — 5 dashboards provisionnés]
 LK --> GF
 AF[Airflow — StatsD et exporter SQL en lecture] --> PR
 SQ[Qualité PostgreSQL — exporter SQL en lecture] --> PR
 DC[Logs Docker et fichiers Airflow — Alloy Compose] --> LK
```

Le nœud kind n’est relié à aucun réseau Compose. Le tunnel expose uniquement des routes fixes de métriques, jamais un jeton ou un proxy API arbitraire. Le certificat kubelet est vérifié. Les quatre collecteurs restent limités en mémoire : KSM 128 Mio, pont 96 Mio, Alloy 160 Mio, proxy 96 Mio. Aucun second Prometheus/Grafana/Loki. Les flux réseau et matrices initiales sont détaillés dans `lab/phase-f/` et `PHASE_F_KUBERNETES.md`, avec les corrections de droits décrites ci-dessous.

## Correction SQL et coordination avec les autres membres

Audit des appels : **clean.py, aggregate.py et train.py** appelaient `init_db()`, qui exécutait `init.sql` à chaque démarrage. PostgreSQL exige CREATE même pour CREATE SCHEMA IF NOT EXISTS ; le refus 42501 était réel.

- `mobility/schema.py` vérifie les relations par SELECT, sans DDL. En mode strict, il exige la version et le checksum d’une migration **commitée** dans `mobility.schema_migrations`.
- Les trois traitements appellent `require_schema()`. `init_db()` reste un alias de vérification sans DDL pour les appelants externes. Les algorithmes et le SQL d’origine restent inchangés.
- `mobility/migrate.py` devient l’entrée explicite de migration : transaction, verrou consultatif, délais bornés, checksum et seconde exécution idempotente.
- Le Job `mobility-schema-migration-v1` utilise uniquement `db-migrator`. Ce rôle n’a ni SUPERUSER, CREATEDB, CREATEROLE, réplication, BYPASSRLS, ni droit API Kubernetes. Il possède les trois schémas applicatifs et leurs tables et dispose de CONNECT/CREATE sur **la seule base mobility**, nécessaires au DDL initial et aux GRANT sur ses objets.
- L’opérateur provisionne cette identité et transfère les seuls objets du laboratoire. L’identité administrateur n’est jamais montée dans le Job. Pipeline/train/dashboard n’ont plus de CREATE sur base ou schémas et ne peuvent pas écrire le registre de migrations. Dashboard reste SELECT seulement.
- L’initContainer **schema-ready** précède tous les traitements des deux CronJobs, attend jusqu’à 120 s et échoue si la migration manque. Les traitements vérifient aussi le schéma avant leurs opérations métier. Les CronJobs restent suspendus et n’ont pas été activés/déployés automatiquement.

Preuves supplémentaires : migration puis répétition `already-applied`, refus du gate sur un schéma non initialisé, attributs non administrateur des quatre rôles, et compatibilité legacy sur une **base temporaire du laboratoire**, nettoyée ensuite. Aucun volume supprimé.

Compatibilité Compose/Swarm : sans `MOBILITY_REQUIRE_MIGRATION=true`, les tables déjà initialisées par l’ancien `sql/init.sql` suffisent ; l’application ne crée aucun registre. Ce chemin et l’alias `init_db()` ont été testés réellement sur l’ancien schéma. Sur une base neuve, l’initialisation PostgreSQL existante ou la migration explicite doit finir avant les traitements. Le mode strict Kubernetes exige en plus le registre. Aucun service Compose/Swarm n’a été redéployé ni sa base modifiée pour le tester.

Pour les autres membres : préserver le SQL initial ; exécuter la migration avant les étapes métier sur les futurs déploiements ; ne pas donner CREATE aux comptes d’exécution. `MOBILITY_GRANT_LAB_ROLES=true` ne concerne que les rôles précréés du laboratoire, pas la migration générique. Une évolution ultérieure doit ajouter une nouvelle version, pas réécrire la migration appliquée. Le bootstrap d’identité exige un opérateur de confiance ; il n’est pas une opération métier.

L’image distincte `mobility-phase-f-runtime:sql-v1` ajoute seulement le code corrigé sur l’image ingest locale existante, sans upgrade de paquets ni remplacement des tags 1.0.0. Les futurs rebuilds clean/aggregate/train intégreront ce code après revue avec leurs propriétaires ; aucune bascule Compose/Swarm exécutée ici.

Contrôle complémentaire Swarm : le rendu complet `docker stack config` échoue
sur l’interpolation de `services.minio.command.[]` (substitution shell `$()` non
échappée, diagnostic demandant un échappement). Sans environnement, POSTGRES_USER
manquait également ; un second essai avec les seuls identifiants lab privés a
isolé le problème de commande. Le schéma avec `--skip-interpolation` est valide.
Ce contrôle **supplémentaire aux 50** reste en échec ; il ne résulte pas des
changements SQL et le manifeste original reste intact. Faire revoir l’échappement
`$$(...)` par son propriétaire avant un déploiement Swarm. La compatibilité du
code avec le schéma legacy est testée, mais un déploiement Swarm complet n’est
donc pas qualifié. Voir [diagnostic filtré](phase-f-swarm-validation.json).

## Observations réelles et validation

Mesures d’historiques existants, sans lancement de DAG/NYC. L’audit SQL Airflow impose SET TRANSACTION READ ONLY.

| Indicateur | Observation enregistrée |
|---|---|
| Lignes reçues / acceptées / rejetées | 4 145 257 / 3 912 629 / 232 628 |
| Rejet | 5,6119 % ; HighRejectionRate réellement firing |
| Âge des données | Environ 10,47 h au relevé ; valeur dynamique |
| Dernier état DAG | success dans l’exporter SQL |
| Durées StatsD | clean 532,67 s ; aggregate_blue 33,94 s ; aggregate_green 40,78 s ; train 34,04 s |
| Durées task_instance correspondantes | 532,96 / 34,24 / 41,10 / 34,21 s ; différence de périmètre chronométré, pas facteur 1 000 |
| Ingest | 10,58 s dans les métadonnées ; pas de mesure StatsD récente |
| Collecteurs Kubernetes | 4 cibles UP ; CPU/RAM réels joints au propriétaire Job |
| Dernier Job CPU factice | 207 s ; limite 200 millicœurs / 128 Mio |
| Logs observés sur 1 h | 974 lignes Compose et 366 Kubernetes ; comptes seuls exportés |
| Dashboards | 41 requêtes API sans erreur, séries absentes laissées absentes |

Les durées Airflow sont réelles, mais StatsD couvre actuellement quatre tâches sur cinq. Aucun échantillon artificiel n’a été injecté pour ingest. Les seuils DataStale **>26 h**, rejet **>5 %**, DAG failed, timestamps nuls et données absentes sont testés par promtool. DataStale/DAGFailure ne sont pas forcés sur les bases métier. Une alerte d’échec factice a réellement atteint Alertmanager, puis le Job a été supprimé. Aucun email/Slack ajouté.

Persistance constatée : volumes nommés Prometheus, Grafana, Loki, Alertmanager et positions Alloy Compose ; configs/dashboards montés en lecture seule. Prometheus annonce **15 jours**, Loki **168 heures**. Grafana a démarré deux fois sur base neuve et deux fois sur copie cohérente isolée de la base existante, avec les cinq dashboards et les UID conservés. Les backends actifs n’ont pas été redémarrés : panne/restauration complète et sauvegarde restent non qualifiées.

Les 50 contrôles ont tous été rejoués : SQL, réseau, S3, RBAC, collecte Jobs/logs, alertes, Grafana, promtool, validation native Alloy, server dry-run, Compose et git diff. Les six manifests originaux du membre 4 et le SQL sont identiques par SHA-256. Les 17 conteneurs Compose conservent leurs IDs/StartedAt/RestartCount. Aucun contexte global changé, volume existant supprimé ou commit créé.

## Risques résiduels — ne pas confondre 50/50 et sécurité globale

**Identités Compose non corrigées :** l’audit en mémoire confirme que dashboard et pipeline utilisent encore l’identité PostgreSQL d’initialisation du serveur et qu’Airflow utilise la clé root MinIO. Les valeurs ne sont jamais publiées. Les restrictions testées s’appliquent à Kubernetes. Les bases/services Compose restent inchangés conformément à la contrainte. Prévoir une intervention distincte : rôles DML/SELECT, identités S3 dédiées, rotation et bascule testée avec les propriétaires. Voir [preuve filtrée](phase-f-compose-identity-audit.json).

**Trivy : 25 références sur 27 analysées, 23 984 occurrences et 13 463 identifiants d’avis distincts.** Les occurrences sont sommées par référence, avec doublons possibles de bases/aliases ; les avis sont dédupliqués par VulnerabilityID, sans résolution exhaustive des alias CVE/GHSA ni preuve d’exploitabilité. Le périmètre ne constitue pas un scan exhaustif des images système kind/Calico. Les scans réussis antérieurs ont été réutilisés ; seuls les réessais et les nouvelles images ont été analysés ici. Base Trivy mise à jour le 24 décembre, téléchargée le 25, horodatages exacts dans le rapport.

Deux blocages confirmés par de vrais réessais :

- `quay.io/minio/minio:RELEASE.2025-02-07T23-21-09Z` : **no such manifest**. Référence historique Swarm à remplacer ultérieurement par une référence disponible/approuvée/épinglée ; déploiement non modifié.
- Image `sha256:e5318009…` de **mobility-dashboard-1** : contenu absent du magasin local et export impossible. Le scan du tag dashboard:1.0.0 n’atteste donc pas la sécurité de ce conteneur actif différent. Retrouver l’artefact exact ou planifier une reconstruction traçable et une bascule autorisée ; un filesystem aplati ne remplace pas l’image originale avec sa provenance.

Priorités selon rapports : Jupyter (153 CRITICAL / 2 622 HIGH), Airflow et dérivée (50 / 624 chacune), dashboard déclaré (5 / 102), MinIO (6 / 75), outils de supervision/scanner inclus. Image SQL de test : 0 CRITICAL / 66 HIGH (13 occurrences corrigibles, 53 sans correctif déclaré). KSM : 1 CRITICAL / 16 HIGH, tous corrigibles. La politique CI **reste en échec**.

Remédiation proposée, sans application automatique : propriétaires Airflow/Jupyter, reconstruire en branches dédiées avec bases/contraintes compatibles ; prioriser libxml2 et h11 (exemples FixedVersion du rapport : Debian 12u2, h11 0.16.0), providers/dépendances inutilisés après revue. Propriétaires MinIO/dashboard/supervision, tester les versions corrigées, API et clients avant bascule. Sans correctif : exposition, propriétaire, mitigation et date de revue, sans ignore-unfixed. La future CI doit bloquer couverture incomplète, secrets, C/H corrigibles et mauvaises configurations C/H ; exceptions ciblées advisory+digest, motivées et expirantes.

Autres limites : cgroup v1/failCgroupV1:false, securityfs absent et Calico Iptables déjà documentés ; mono-nœud/local non HA ; Secrets sans KMS ; S3/PostgreSQL lab sans TLS ; Loki local sans authentification ; filtre de secrets heuristique ; positions Alloy Kubernetes en emptyDir ; tunnel local requis ; pas de qualification de données de production. Le scan de secrets historique porte sur les fichiers suivis Git, pas automatiquement les nouveaux fichiers non suivis ni l’historique complet.

## Guide PowerShell

État livré déjà actif ; aucun redémarrage Compose nécessaire. Depuis la racine :

```powershell
$kc = Join-Path $PWD '.kind-lab/mobility-lab.kubeconfig'
./scripts/Start-PhaseFTunnels.ps1
kubectl --kubeconfig $kc get nodes
kubectl --kubeconfig $kc -n mobility get pods,jobs,networkpolicies,pvc
kubectl --kubeconfig $kc -n mobility-monitoring get deployments,pods
kubectl --kubeconfig $kc -n mobility get job mobility-schema-migration-v1 mobility-schema-migration-v1-repeat
Start-Process 'http://localhost:3000/d/mobility-kubernetes'
Start-Process 'http://localhost:9090/targets'
Start-Process 'http://localhost:9090/alerts'
```

Rejouer les tests autorisés (quelques minutes, données factices seulement) :

```powershell
python -B scripts/migrate_phase_f.py
python -B scripts/test_schema_legacy.py
python -B scripts/test_phase_f.py
python -B scripts/test_phase_f_observability.py
python -B scripts/test_phase_f_grafana.py
python -B scripts/audit_phase_f.py
python -B scripts/audit_phase_f_final.py
python -B scripts/validate_phase_f.py
kubectl --kubeconfig $kc apply --dry-run=server -k lab/phase-f
docker compose config -q
git diff --check
```

Les Jobs CPU terminés ont un TTL de 24 h ; clients et Jobs d’échec sont nettoyés. Les deux Jobs migration terminés servent de preuve sans charge de traitement. Identifiants, kubeconfig, binaires, archives et logs privés restent ignorés sous `.kind-lab/`, `.tools/`, `.security-work/` et exclus du contexte Docker. Ne pas afficher ces fichiers en soutenance.

Pour préparer l’image lab après une révision du code, sans upgrade ni remplacement des images métier :

```powershell
docker build --pull=false --network=none -f lab/phase-f/Dockerfile.runtime -t mobility-phase-f-runtime:sql-v1 .
docker image save --platform linux/amd64 -o .kind-lab/phase-f/runtime-sql-v1.tar mobility-phase-f-runtime:sql-v1
& ./.tools/kind/0.33.0/kind.exe load image-archive --name mobility-lab .kind-lab/phase-f/runtime-sql-v1.tar
python -B scripts/build_phase_f.py
python -B scripts/deploy_phase_f.py
```

Les PodSpecs des Jobs sont immuables : une évolution de migration doit créer une nouvelle version/image/nom, sans modifier un Job terminé ni effacer les volumes. Ne pas appliquer réellement l’overlay métier ou désuspendre les CronJobs dans cette étape.

Trivy, sans upgrade automatique :

```powershell
python -B scripts/finalize_trivy.py
python -B scripts/finalize_trivy.py --image registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.20.0
# Audit historique complet, plus long :
./scripts/Invoke-SecurityScan.ps1 -Resume -RetryBlocked
```

Références : [droits et propriété PostgreSQL](https://www.postgresql.org/docs/16/sql-grant.html), [scan Trivy d’images/archives](https://www.trivy.dev/docs/v0.68/guide/target/container_image/).
