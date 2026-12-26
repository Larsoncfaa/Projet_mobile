# Projet_mobile — observatoire de la mobilité urbaine

Sujet 2 : données NYC Yellow Taxi, janvier à mars 2025. MinIO conserve les sources,
PostgreSQL les données nettoyées, agrégats et prévisions. Airflow orchestre les
traitements ; Streamlit et Grafana présentent les résultats et la supervision.

## Démarrer le programme sur le poste préparé

Ces étapes redémarrent les conteneurs existants avec leurs images, identifiants
et volumes actuels. Elles ne reconstruisent pas les images et ne redéploient ni
Kubernetes ni Swarm. Un environnement Python local n'est pas nécessaire pour
ouvrir les interfaces ; Python 3.11 sert aux scripts de vérification.

### 1. Vérifier Docker et les fichiers de configuration

Ouvrir Docker Desktop en mode conteneurs Linux et attendre que le moteur soit prêt.
Dans PowerShell :

```powershell
Set-Location -LiteralPath 'C:\Users\LENOVO\Documents\Projet_mobile'
docker version
docker compose version
if (-not (Test-Path -LiteralPath '.env')) { throw 'Fichier .env absent : voir Première installation ci-dessous.' }
if (-not (Test-Path -LiteralPath 'config/release.env')) { throw 'Configuration de livraison absente.' }
docker compose --env-file .env --env-file config/release.env config --quiet
```

La validation Compose doit se terminer sans erreur. Conserver le `.env` existant :
ses mots de passe correspondent aux bases et volumes déjà créés. Ne pas afficher
son contenu dans les captures de soutenance.

### 2. Démarrer le stockage

```powershell
docker compose start --wait --wait-timeout 180 postgres minio airflow-postgres
docker compose ps
```

Attendu : PostgreSQL, MinIO et la base Airflow en état `healthy`. Si un service
n'existe pas, ce poste n'est pas encore initialisé : `start` ne crée pas de
conteneur. Ne pas remplacer cette commande par une recréation générale improvisée.

### 3. Démarrer l'application et sa supervision

```powershell
docker compose start --wait --wait-timeout 180 `
  statsd-exporter sql-exporter airflow-sql-exporter cadvisor `
  alertmanager loki docker-log-proxy alloy prometheus grafana `
  airflow-webserver airflow-scheduler dashboard
docker compose ps
```

Les services doivent être démarrés et ceux disposant d'une sonde doivent être
`healthy`. Cette étape conserve les données et la configuration des conteneurs
existants. Airflow reprend ses calendriers configurés ; il n'est pas nécessaire
de déclencher manuellement le pipeline à chaque ouverture du dashboard.

### 4. Vérifier et ouvrir les interfaces

```powershell
(Invoke-WebRequest 'http://localhost:8501/_stcore/health' -UseBasicParsing).Content
docker compose exec -T airflow-scheduler airflow dags list-import-errors
docker compose exec -T airflow-scheduler airflow dags list
Start-Process 'http://localhost:8501'
Start-Process 'http://localhost:8089'
Start-Process 'http://localhost:3000'
```

Attendus : santé Streamlit `ok`, aucune erreur d'import (`No data found`) et
présence de `mobility_q1_pipeline` et `mobility_weekly_train`.

| Interface | URL sur ce poste | Utilisation |
|---|---|---|
| Dashboard existant | http://localhost:8501 | Données métier de l'environnement Compose |
| Nouvelle interface isolée | http://localhost:18513 | Prévisualisation Streamlit 1.3.0, sur une copie restaurée |
| Airflow | http://localhost:8089 | DAG, calendriers et historique des exécutions |
| Grafana | http://localhost:3000 | Tableaux de bord, alertes et logs centralisés |
| Prometheus | http://localhost:9090 | Cibles et règles d'alerte |
| Alertmanager | http://localhost:9093 | Alertes reçues localement |
| Console MinIO | http://localhost:9002 | Objets sources ; API S3 sur le port 9000 |
| Jupyter, facultatif | http://localhost:8888 | Exploration, après `docker compose start jupyter` |

**Le port Airflow est 8089. La console MinIO est sur 9002**, vérifié avec
`docker compose port minio 9001` : 9001 est ici le port interne du conteneur.
Utiliser les comptes déjà configurés ; ne pas réinitialiser les mots de passe
pour démarrer les services.

### 5. Ouvrir la nouvelle interface Streamlit, si nécessaire

Les deux conteneurs de prévisualisation ont déjà été préparés :

```powershell
docker start mobility-ui13-postgres mobility-ui13-preview
Start-Process 'http://localhost:18513'
```

Attendre le chargement de l'interface. Si elle est déjà démarrée, ouvrir simplement
l'URL. Cette prévisualisation ne remplace pas le dashboard sur 8501. Elle présente
les KPI, analyses temporelles et géographiques, filtres, modèle/qualité et choix
Blue/Green. Les prévisions concernent **le 1er au 7 avril 2025**, pas la semaine actuelle.

L'image `localhost:5001/mobility-dashboard:1.3.0` a été testée et rescannée :
**0 occurrence CRITICAL, 55 HIGH, dont 2 avec correctif disponible**. Elle reste
avec réserves de sécurité. Voir le [guide de l'interface](dashboard/README.md)
et son [bilan et ses preuves](dashboard/validation/BILAN_INTERFACE.md).
Les commandes de déploiement manuel et de retour arrière y sont fournies ;
aucun déploiement automatique de cette version n'est effectué.

### 6. Vérification complète de soutenance et laboratoires

Le programme métier Compose peut être utilisé indépendamment des laboratoires.
Pour vérifier aussi Swarm, Kubernetes, leurs métriques et les scans :

```powershell
python scripts/check_soutenance.py
```

Ce contrôle global suppose les laboratoires et les tunnels déjà actifs. Un échec
Kubernetes ou de tunnel ne signifie pas nécessairement que le dashboard Compose
est indisponible. Pour l'accès Kubernetes et le scénario complet, suivre le
[guide de soutenance](docs/GUIDE_SOUTENANCE.md), sans réappliquer les manifests.
Un résultat `Security policy: False` reste une réserve réelle à expliquer.

### Première installation, distincte du redémarrage

Sur un poste neuf, le dépôt seul ne contient ni les mots de passe, ni les volumes,
ni les images privées et les données déjà préparées. L'ordre de préparation est :

1. Installer Docker Desktop/Compose et Python 3.11 ; récupérer le dépôt.
2. Créer `.env` à partir de `.env.example` **uniquement s'il n'existe pas**, puis
   renseigner tous les identifiants demandés. Ne jamais écraser celui d'un poste existant.
3. Mettre à disposition les images de livraison dans le registre configuré ou
   les importer localement. Ne pas reconstruire le nouveau code dashboard sous
   le tag déjà audité `1.2.0` ; toute nouvelle construction exige un nouveau tag.
4. Initialiser les volumes, les tables, les comptes de service séparés et les
   services ponctuels d'initialisation (MinIO, Airflow et Alloy) avant leurs consommateurs.
5. Charger les données et exécuter une première fois le pipeline dans l'ordre
   ingestion → nettoyage → agrégats Blue/Green → entraînement, selon le
   [contrat métier](role1-mobilite/README.md).
6. Vérifier les DAG, les données et les interfaces, puis activer les calendriers voulus.

Cette préparation n'est pas effectuée par les commandes `start` ci-dessus.
Un dashboard sans données sur un poste neuf ne doit pas être présenté comme
une panne de l'interface, ni corrigé en supprimant les volumes existants.

### Si le démarrage échoue

```powershell
docker compose ps -a
docker compose logs --tail 80 dashboard airflow-webserver airflow-scheduler postgres
docker compose port dashboard 8501
docker compose port airflow-webserver 8080
docker compose port minio 9001
```

Si un port est occupé, identifier le service qui l'utilise avant toute modification.
Si PostgreSQL refuse un mot de passe, préserver le `.env` et les volumes et
diagnostiquer leur correspondance. Ne pas utiliser `docker compose down -v`,
`docker volume prune`, `docker system prune --volumes` ou `make clean` comme
solution de démarrage. Pour arrêter l'environnement sans supprimer ses volumes,
utiliser `docker compose stop` ; ne pas le faire pendant une démonstration active.

## Nettoyage du dépôt

Le [diagnostic et bilan du nettoyage](docs/NETTOYAGE.md) précise les éléments
supprimés et ceux conservés. Le manifeste exact est dans
[`docs/nettoyage-resultats.json`](docs/nettoyage-resultats.json).

Pour contrôler les prochains caches, sans supprimer :

```powershell
.\scripts\Clean-Workspace.ps1
```

Pour appliquer ce nettoyage limité aux mêmes catégories vérifiées :

```powershell
.\scripts\Clean-Workspace.ps1 -Apply
```

Les sources versionnées, données métier, sauvegardes, preuves d'audit,
environnements Python, outils/kubeconfigs Kubernetes et bases de vulnérabilités
Trivy restent conservés. La suppression d'un cache ne supprime aucune image ou
volume Docker. Les caches Python peuvent réapparaître normalement à l'exécution.

## Soutenance et preuves

- [Guide de démonstration de 20 minutes](docs/GUIDE_SOUTENANCE.md).
- [Bilan de conformité A à F](docs/BILAN_CONFORMITE_A_F.md).
- [Audit fonctionnel et technique détaillé](docs/AUDIT_FONCTIONNEL_TECHNIQUE.md).
- [Énoncé original de l’examen](README_ROLES_2_3.md).
- [Code métier et installation des dépendances](role1-mobilite/README.md).

Depuis cette racine, sur le poste préparé :

```powershell
python scripts/check_soutenance.py
docker compose ps
```

La référence des images applicatives auditées est `1.2.0`. La refonte Streamlit
`1.3.0` reste une prévisualisation séparée avec les réserves indiquées ci-dessus.
Les anciennes versions sont conservées.
Sur un poste neuf, préparer `.env` à partir de `.env.example`, construire ou
télécharger les images et initialiser les services. Ne jamais publier `.env`,
les kubeconfigs, les sauvegardes privées ou les clés générées.

## Environnements

- Compose est propriétaire des exécutions quotidiennes/hebdomadaires réelles.
- Le Swarm de soutenance est isolé dans cinq conteneurs `mobility-defense-*`.
  Utiliser `docker exec mobility-defense-m1 docker node ls`, pas le Swarm hôte.
- Kubernetes utilise uniquement `.kind-lab/mobility-lab.kubeconfig` et les
  compléments `lab/soutenance/`. Ses traitements de démonstration utilisent des
  données synthétiques ; ses CronJobs sont activés uniquement après validation
  de ces données, dans un entrepôt distinct de la production Compose.
- Les restaurations vérifiées ciblent exclusivement des volumes neufs. Les
  anciens scripts de restauration qui remplacent des volumes ne sont pas utilisés.

## Répartition à valider par le groupe

| Domaine de référence | Contenu |
|---|---|
| 1 | Données, qualité, agrégations et modèle |
| 2 | Images, Compose, réseaux, volumes et sauvegardes |
| 3 | Swarm, placement, secrets, panne et reprise |
| 4 | Kubernetes, HPA, persistance et déploiements |
| 5 | Supervision, alertes, logs et sécurité |

Les noms des étudiants et leurs contributions effectives doivent être renseignés
par le groupe. L’historique Git existant est conservé ; aucun auteur ou commit
collectif n’est inventé. Le rapport PDF de 12 à 20 pages reste à produire à partir
du bilan et des preuves, puis à valider avec le dépôt avant remise.
