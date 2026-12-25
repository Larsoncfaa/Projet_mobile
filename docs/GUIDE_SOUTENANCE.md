# Soutenance — scénario de 20 minutes

État préparé le 25 décembre 2026. Référence : sujet 2 et phases A à F de
`README_ROLES_2_3.md`. Ce scénario utilise les environnements déjà préparés ; les
constructions, téléchargements, scans et grosses restaurations sont hors chronomètre.

## 1. Préparation avant l’arrivée du jury

Dans PowerShell, depuis la racine exacte du dépôt :

```powershell
Set-Location -LiteralPath 'C:\Users\LENOVO\Documents\Projet_mobile'
$kc = Join-Path $PWD '.kind-lab\mobility-lab.kubeconfig'
python scripts/check_soutenance.py
docker compose ps
docker compose exec -T airflow-scheduler airflow dags list-import-errors
docker exec mobility-defense-m1 docker node ls
kubectl --kubeconfig $kc -n mobility get pods,hpa,pvc,cronjobs
Get-ScheduledTask -TaskName Mobility-DailyBackup
Get-ScheduledTaskInfo -TaskName Mobility-DailyBackup
```

Attendus : `Functional readiness: True`, imports `No data found`, cinq nœuds Swarm
Ready dont trois managers, dashboard Kubernetes disponible, HPA avec une valeur
CPU, trois PVC Bound. La sauvegarde est Ready, résultat de la dernière exécution
`0`, prochaine échéance quotidienne à **00:30**. `Security policy: False` est un
résultat réel à expliquer, pas une panne du préflight : les scans sont complets
mais des vulnérabilités corrigibles restent présentes.

Ouvrir les interfaces dans le navigateur déjà connecté :

| Interface | URL exacte sur ce poste | À montrer |
|---|---|---|
| Tableau de bord métier Compose | http://localhost:8501 | Agrégats et prévisions réels |
| Airflow | **http://localhost:8089** | Deux DAG actifs, calendriers, derniers succès |
| Grafana qualité | http://localhost:3000/d/mobility-quality | Lignes, rejets, fraîcheur |
| Grafana Airflow | http://localhost:3000/d/mobility-airflow | Durée et état des tâches |
| Grafana infrastructure | http://localhost:3000/d/mobility-infrastructure | CPU/RAM |
| Grafana Kubernetes | http://localhost:3000/d/mobility-kubernetes | Jobs, ressources et durées |
| Grafana logs | http://localhost:3000/d/mobility-logs | Logs Docker et Kubernetes |
| Prometheus | http://localhost:9090/targets et http://localhost:9090/alerts | Neuf cibles et alertes |
| Alertmanager | http://localhost:9093 | Réception locale des alertes |
| MinIO | http://localhost:9001 | Quatre objets bruts de production |
| Jupyter, si demandé | http://localhost:8888 | Exploration, sans afficher de jeton |

**8080 n’est pas le port Airflow de ce poste.** Ne pas afficher `.env`, les
kubeconfigs, les identifiants S3 ou les jetons dans une capture. Grafana conserve
votre compte existant : l’accès interactif a été confirmé, mais le mot de passe
actuellement déclaré dans le conteneur ne permet pas l’authentification API. Ne
pas réinitialiser ce compte juste avant la démonstration.

Pour ouvrir le dashboard Kubernetes, consacrer un deuxième terminal à :

```powershell
Set-Location -LiteralPath 'C:\Users\LENOVO\Documents\Projet_mobile'
$kc = Join-Path $PWD '.kind-lab\mobility-lab.kubeconfig'
kubectl --kubeconfig $kc -n mobility port-forward --address=127.0.0.1 service/dashboard 18502:8501
```

Puis ouvrir http://localhost:18502. Un port-forward sélectionne un Pod : après un
rolling update, il peut se terminer normalement. Relancer alors cette même
commande. Ce canal d’accès local est distinct du test de continuité du Service,
qui est effectué depuis un autre Pod.

## 2. Chronométrage et commandes

### 00:00–02:00 — architecture et application

```powershell
docker compose start dashboard airflow-webserver airflow-scheduler
docker compose ps
python scripts/check_soutenance.py
```

Présenter les trois cibles : Compose pour les données réelles ; Swarm dind isolé
pour la panne de calcul ; Kubernetes pour les Jobs, HPA, PVC et mises à jour.
Le Swarm du poste contient aussi une autre application : **toutes nos commandes
Swarm passent par `mobility-defense-m1`**.

### 02:00–04:00 — pipeline et résultat métier

```powershell
docker compose exec -T airflow-scheduler airflow dags list
docker compose exec -T airflow-scheduler airflow dags trigger mobility_q1_pipeline
```

Rafraîchir Airflow pendant l’explication puis, après la fin :

```powershell
python scripts/audit_active_dags.py
```

Montrer les succès, pas seulement une exécution créée. Dernier passage mesuré :
nettoyage inchangé **17,66 s**, agrégations **6,78/6,62 s**. Présenter le tableau de
bord : **10 628 641 courses**, **44 520 prévisions = 168 heures × 265 zones**.
Préciser que les prévisions couvrent **le 1er au 7 avril 2025**, après les trois
mois historiques ; ce n’est pas une prévision de la semaine actuelle.

Si le nouveau passage dépasse le créneau, conserver son état visible et montrer
le succès réel précédent ; ne pas annoncer une réussite encore non obtenue.

### 04:00–06:00 — panne Swarm et reprise suivie par Airflow

Lancer d’abord la charge HPA en arrière-plan ; elle dure 100 secondes, puis le
script attend le retour à deux réplicas :

```powershell
$demoPython = (Get-Command python).Source
$hpaProcess = Start-Process -FilePath $demoPython `
  -ArgumentList @('scripts/test_soutenance_k8s.py','hpa') `
  -WorkingDirectory $PWD.Path -WindowStyle Hidden -PassThru `
  -RedirectStandardOutput '.foundation-work\hpa-demo.out.log' `
  -RedirectStandardError '.foundation-work\hpa-demo.err.log'

docker exec mobility-defense-m1 docker node ls
docker exec mobility-defense-m1 docker stack services mobility
python scripts/test_soutenance_swarm_dag.py
```

Attendus : trois managers et deux workers ; PostgreSQL/MinIO `1/1`, node-exporter
`5/5`. Le script arrête uniquement un worker du laboratoire pendant un calcul
synthétique avec checkpoint PostgreSQL, observe la reprise sur l’autre worker,
réactive le premier et constate le succès d’un **DAG Airflow isolé**. Mesure
obtenue : checkpoint **13 → 60**, changement de worker, **70,06 s** jusqu’à la fin.
Les trois managers restent disponibles ; quorum de trois managers = deux votes.

Dire explicitement : le test de panne utilise un calcul synthétique à état
durable, pas un nouveau traitement des dix millions de courses. Les DAG et les
métadonnées Airflow de production sont séparés de ce test. Le dashboard Swarm
reste volontairement à zéro réplique ; les interfaces métier sont démontrées
sur Compose et Kubernetes, pour limiter la charge du poste.

### 06:00–07:00 — HPA et montée en charge

```powershell
kubectl --kubeconfig $kc -n mobility get hpa dashboard
kubectl --kubeconfig $kc -n mobility get pods -l app=dashboard
Get-Content '.foundation-work\hpa-demo.out.log'
```

Montrer la valeur CPU et les réplicas. Le test réel a obtenu **2 → 5 → 2**, cible
CPU **70 %**. La charge est un processus CPU borné dans un Pod du dashboard,
mesuré par Metrics Server ; aucune métrique n’est inventée. Le retour à deux
peut survenir pendant l’étape suivante.

### 07:00–08:00 — persistance PostgreSQL

```powershell
python scripts/test_soutenance_k8s.py persistence
kubectl --kubeconfig $kc -n mobility get pod postgres-0
kubectl --kubeconfig $kc -n mobility get pvc
```

Attendus : nouvel UID de Pod, **mêmes UID de PVC et nom de PV**, empreintes et
effectifs identiques : **4 320 courses**, **336 prévisions**. Ce sont les données
synthétiques Kubernetes, distinctes des données Compose. Aucun PVC n’est supprimé.

### 08:00–11:00 — rolling update et rollback réels

Attendre la fin de la charge HPA si elle tourne encore :

```powershell
Get-Content '.foundation-work\hpa-demo.out.log'
python scripts/test_soutenance_k8s.py rolling
kubectl --kubeconfig $kc -n mobility rollout history deployment/dashboard
```

Le script mesure les réponses HTTP du Service pendant les transitions
`1.2.0 → 1.1.1 → 1.2.0 → rollback 1.1.1 → 1.2.0`. Il utilise readinessProbe,
`maxUnavailable: 0`, `maxSurge: 1` et un délai de drainage avant arrêt.
Dernier résultat : **371 requêtes, zéro échec** ; image finale **1.2.0**.
Ne pas transformer une éventuelle nouvelle interruption en succès : le script
la compte et échoue. Relancer le port-forward du deuxième terminal si nécessaire.

### 11:00–12:00 — Blue/Green

```powershell
python scripts/audit_dashboard_switch.py
```

Observer le dashboard Compose : Blue → Green avec `avg_tip_amount` → Blue.
Les deux schémas contiennent **315 546 lignes** et **10 628 641 courses** sur la
même période. La dernière comparaison réelle donne zéro différence sur leurs
colonnes communes. Aucun transfert ou effacement de données lors de la bascule.

### 12:00–15:00 — supervision, alertes et logs

Sur Grafana : qualité, Airflow puis Kubernetes/logs. Choisir une période « dernière
heure » et tous les Jobs. Les Jobs terminés n’ont plus de CPU instantané : afficher
leur historique autour du test. La preuve récente est :

```powershell
$obs = Get-Content docs/soutenance-observability.json -Raw | ConvertFrom-Json
$obs.marker
$obs.tests | Select-Object test,passed
Get-Content docs/soutenance-alertmanager.json -Raw
```

Dans Explore/Loki :

```text
{project="mobility-k8s",namespace="mobility"} |= "PHASE_F_PROOF_"
```

Attendus : mesures CPU/RAM positives, durée de Job **215 s** dans la preuve,
marqueurs dans Loki, alerte synthétique reçue par Alertmanager, ligne de test
ressemblant à un identifiant filtrée. Les huit contrôles ont réussi.
Le taux réel du dernier mois est **5,6119 %**, donc `HighRejectionRate` peut être
firing. `DataStale` et `DAGFailure` ont aussi des tests de règles ; ne pas provoquer
une panne ou modifier les dates de production pour les faire apparaître.

Si le jury demande une nouvelle preuve synthétique, la lancer **avant** le
chronomètre, car elle prend environ quatre minutes :

```powershell
python scripts/test_phase_f_observability.py
```

### 15:00–17:00 — sauvegarde et restauration

```powershell
Get-ScheduledTaskInfo -TaskName Mobility-DailyBackup | Format-List LastRunTime,LastTaskResult,NextRunTime
$backup = Get-Content docs/foundations-backup-results.json -Raw | ConvertFrom-Json
$backup | Select-Object timestamp,success,online_dump,logical_restore_to_empty_volumes,cold_restore_to_second_empty_volumes,existing_volumes_deleted
Get-Content docs/soutenance-backup-supplements.json -Raw
```

Expliquer la preuve exécutée avant la présentation : pg_dump et objets S3,
restauration dans des volumes vides neufs, archivage à froid de ces copies puis
deuxième restauration ; **10 628 641 courses**, quatre objets S3, métadonnées et
empreintes identiques. Historique Airflow : **6 exécutions** ; **32 fichiers de
logs** et **4 fichiers de modèle/résultats** restaurés avec empreintes exactes.

La tâche Windows a été déclenchée manuellement par le Planificateur avec résultat
**0** ; sa prochaine échéance est le 26 décembre à 00:30. Ne pas prétendre avoir
déjà observé cette future échéance automatique.

Pour refaire la restauration complète, hors chronomètre uniquement :

```powershell
.\.venv\Scripts\python.exe scripts/backup_project.py --restore-test
python scripts/test_soutenance_backup.py
```

La perte d’un ancien volume est simulée par une cible neuve vide. Aucun volume
existant n’a été supprimé : cette limite est volontaire et explicite.

### 17:00–19:00 — sécurité et scans

```powershell
$scan = Get-Content security/reports/soutenance-1.2.0-summary.json -Raw | ConvertFrom-Json
$scan.images | Select-Object image,status,occurrences,fixable_high_critical
$scan | Select-Object all_scans_complete,policy_pass
kubectl --kubeconfig $kc auth can-i get secrets -n mobility --as=system:serviceaccount:mobility:jupyter
kubectl --kubeconfig $kc -n mobility get networkpolicies
```

Attendus : **6 scans complets**, `policy_pass=False`, refus RBAC `no`. Les quatre
traitements n’ont pas de HIGH/CRITICAL corrigible selon la base utilisée ; le
dashboard en a **2**, Airflow **121**. Airflow conserve **19 CRITICAL** et **339 HIGH**.
Les findings sans correctif restent publiés. La base Trivy et les digests scannés
sont enregistrés. Ne pas annoncer « zéro vulnérabilité » ni une certification de
sécurité. Les 29 tests d’accès précédents sont dans `docs/audit-phase-f-access.json`.

### 19:00–20:00 — bilan et limites

Ouvrir `docs/BILAN_CONFORMITE_A_F.md`. Rappeler : données historiques, tests
synthétiques isolés, cluster sur un seul poste physique, sécurité à durcir après
la soutenance. Chaque membre doit pouvoir expliquer quorum, persistance,
idempotence, readiness, HPA, rollback et filtrage des logs.

## 3. Solutions de secours, sans perte de données

| Incident | Action limitée | Solution de repli honnête |
|---|---|---|
| Tunnel métriques arrêté | `./scripts/Start-PhaseFTunnels.ps1`, attendre un scrape puis `python scripts/check_soutenance.py` | Preuve horodatée et annonce de l’absence du direct ; le watchdog redémarre désormais un tunnel bloqué |
| Dashboard Kubernetes inaccessible après mise à jour | Relancer le port-forward du deuxième terminal | Dashboard Compose à 8501 + résultat HTTP du test du Service |
| HPA sans CPU | `kubectl --kubeconfig $kc get apiservice v1beta1.metrics.k8s.io` puis `kubectl --kubeconfig $kc -n mobility get hpa` | Montrer `soutenance-k8s-hpa.json`, sans affirmer que la montée est en cours |
| Worker de démonstration resté arrêté | `docker start mobility-defense-w1 mobility-defense-w2`, puis `python scripts/soutenance_swarm.py status` | Montrer la preuve de panne datée ; ne pas manipuler le Swarm hôte |
| Mauvaise image après test de rollback | Commandes ci-dessous | Rester sur Compose pendant la convergence |
| Échec d’un nouveau passage pipeline | Lire l’état exact dans Airflow ; ne pas effacer l’historique | Dernière exécution réussie et résultats conservés |
| Authentification Grafana | Utiliser la session/le compte habituel déjà vérifié | Ne pas réinitialiser le compte ; Prometheus/Loki et JSON horodatés en complément |
| Restauration trop longue | Ne pas la relancer pendant les 20 minutes | Montrer les comparaisons réelles déjà effectuées et les volumes restaurés conservés |

Retour explicite à l’image stable, si nécessaire :

```powershell
kubectl --kubeconfig $kc -n mobility set image deployment/dashboard dashboard=mobility-registry:5000/mobility-dashboard:1.2.0
kubectl --kubeconfig $kc -n mobility rollout status deployment/dashboard --timeout=180s
```

Ne lancer ni build, ni mise à niveau, ni `down -v`, ni prune, ni suppression de PVC
pendant la soutenance. Ne relancer `setup`/`prepare` que hors chronomètre : ils
servent à préparer le laboratoire, pas à réparer au hasard une démonstration.

## 4. Captures utiles pour le rapport

Capturer des résultats réellement affichés : cinq nœuds Swarm, changement de worker
et checkpoint ; HPA à cinq puis deux ; nouvel UID PostgreSQL et PVC inchangé ;
371 sondes sans échec et rollback ; dashboards et alerte/logs ; restauration et
Trivy avec findings visibles. Garder dates et unités. Ne pas faire passer un JSON
ou une capture d’un essai antérieur pour une observation en direct.
