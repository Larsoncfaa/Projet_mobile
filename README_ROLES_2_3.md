# Rôles 2 et 3 — Docker, sauvegarde et Swarm

Cette couche d'infrastructure enveloppe le pipeline existant dans `role1-mobilite/`.
Elle ne modifie pas les modules métier. Les images du pipeline appellent les mêmes
modules (`mobility.ingest`, `mobility.clean`, `mobility.aggregate`, `mobility.train`)
et utilisent les tables documentées dans `role1-mobilite/sql/init.sql`.

## Démarrage local avec Compose

Prérequis : Docker Desktop avec Compose v2, Git Bash ou un shell Bash pour les
scripts, et environ 190 Mo de libre pour les sources (plus l'espace de travail).

1. Depuis la racine `projet_mobilite`, créer une copie locale de l'environnement :

   ```sh
   cp .env.example .env
   ```

2. Définir des valeurs fortes et uniques pour `POSTGRES_USER`, `POSTGRES_PASSWORD`,
   `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `MINIO_ACCESS_KEY`,
   `MINIO_SECRET_KEY`, `AIRFLOW_DB_PASSWORD`, `AIRFLOW_ADMIN_USERNAME`,
   `AIRFLOW_ADMIN_PASSWORD`, `AIRFLOW_ADMIN_EMAIL`, `AIRFLOW_WEBSERVER_SECRET_KEY`,
   `AIRFLOW_FERNET_KEY`
   et `JUPYTER_TOKEN`. Ne jamais commiter `.env`. Le `MINIO_ACCESS_KEY` et le
   `MINIO_SECRET_KEY` de l'application doivent correspondre à `MINIO_ROOT_USER`
   et `MINIO_ROOT_PASSWORD` pour cette installation locale.
   Générer `AIRFLOW_FERNET_KEY` avec
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
   Si le mot de passe Airflow contient des caractères réservés d'URL, encoder
   ceux-ci dans `AIRFLOW_DB_PASSWORD` ou choisir un mot de passe généré URL-safe.

3. Construire et démarrer la plateforme :

   ```sh
   make build
   make up
   ```

   Cela lance PostgreSQL, MinIO et son initialiseur de bucket, la base Airflow,
   Airflow, le dashboard et Jupyter. Les traitements restent inactifs sans le
   profil `pipeline`.

4. Lancer les étapes de traitement dans l'ordre :

   ```sh
   make pipeline
   ```

   Le premier passage télécharge les fichiers TLC si `INPUT_DIR` est vide.
   Si les fichiers locaux complets sont disponibles dans `role1-mobilite/data/raw`,
   définir `INPUT_DIR=/opt/reference` dans `.env`. Les sorties de train sont
   écrites dans `role1-mobilite/results/`. Pour d'autres mois que le Q1 2025,
   adapter `FORECAST_ORIGIN` à une heure valide de fin de période.

5. Interfaces : dashboard `http://localhost:8501`, Airflow `http://localhost:8080`,
   MinIO `http://localhost:9001`, Jupyter `http://localhost:8888`. La connexion
   Airflow utilise les valeurs admin de `.env`.

`make down` arrête les services sans supprimer les volumes. `make clean` a le même
comportement prudent. Pour supprimer les données locales de façon volontaire,
exécuter `docker compose down -v` après avoir sauvegardé ce qui doit être conservé.

## Réseaux Compose

- `storage` contient PostgreSQL et MinIO. PostgreSQL n'expose aucun port hôte ;
  MinIO expose seulement son API et sa console pour le travail local.
- `processing` contient Airflow et les conteneurs du pipeline. PostgreSQL et
  MinIO sont aussi membres de ce réseau, car les traitements doivent les joindre.
- `web` contient le dashboard et Jupyter. Le dashboard est aussi relié à `storage`
  pour lire PostgreSQL ; Jupyter n'est relié qu'à `web` et ne reçoit ni secret ni
  chemin réseau vers MinIO ou PostgreSQL.

Le socket Docker est monté en lecture-écriture dans Airflow afin que
`DockerOperator` puisse lancer les images de traitement. Ce privilège équivaut à
un contrôle élevé du démon : il est destiné à un hôte de démonstration isolé, pas
à un service Airflow exposé à des utilisateurs non fiables.

## Sauvegarde et restauration

`scripts/backup.sh` crée `backups/YYYYMMDD_HHMMSS/`, un dump PostgreSQL au format
custom et des archives des volumes PostgreSQL, MinIO et Airflow. Les services
doivent tourner et `.env` doit être rempli :

```sh
make backup
```

Pour restaurer, choisir le dossier produit par la sauvegarde :

```sh
make restore BACKUP_DIR=backups/20261221_200000
```

La restauration remplace les contenus des trois volumes ciblés, restaure le dump
dans PostgreSQL et exécute `role1-mobilite/sql/verify.sql`. Le rapport de
vérification capturé avant sauvegarde est comparé aux résultats restaurés ; toute
différence fait échouer le script. Faire cette opération uniquement avec une
sauvegarde validée : elle remplace les données courantes.

## Déploiement Swarm et placement

Pour un essai à plusieurs machines, initialiser un manager, joindre au moins deux
autres managers et deux workers avec les commandes `docker swarm join` affichées
par Docker, puis enregistrer les noms des nœuds dans `.env` :

```dotenv
STORAGE_NODES=manager1,worker-storage
COMPUTE_NODES=manager1,worker1,worker2
```

Fournir au script les trois valeurs de secrets soit via l'environnement du shell,
soit via `POSTGRES_PASSWORD_FILE`, `MINIO_ACCESS_KEY_FILE` et
`MINIO_SECRET_KEY_FILE`, en pointant vers des fichiers hors Git. Ensuite :

```sh
./swarm/init_cluster.sh
set -a
source .env
set +a
docker login "$REGISTRY"
./scripts/build_and_push.sh
docker stack deploy -c swarm/stack.yml mobility
```

Swarm demande un quorum de managers : avec trois managers, une panne d'un manager
est tolérée (deux restent majoritaires). Les nœuds portant `storage=true` hébergent
PostgreSQL et MinIO ; `compute=true` borne le calcul et évite de placer ces tâches
lourdes sur des nœuds non prévus. Les services de traitement sont initialement à
zéro réplique car ce sont des tâches ponctuelles ; les lancer par étape après que
les dépendances soient saines, par exemple `docker service scale
mobility_ingest=1`, puis `mobility_clean=1`, les agrégations et enfin `mobility_train=1`.
Les images de traitement lisent les secrets montés sous `/run/secrets/` via le
petit entrypoint : `/run/secrets/postgres_password`,
`/run/secrets/minio_access_key` et `/run/secrets/minio_secret_key`, sans valeur
de secret intégrée dans l'image. Les configs de traitement sont montées sous
`/run/configs/cleaning_bounds.env` et `/run/configs/taxi_zones_config.env` ;
`mobility_schema` initialise PostgreSQL via
`/docker-entrypoint-initdb.d/10-init.sql`.

Les secrets/configs Swarm sont immuables : pour changer un secret, planifier une
rotation, supprimer l'ancien après retrait des services qui l'utilisent, puis le
recréer. Les configs non sensibles sont `cleaning_bounds` et
`taxi_zones_config`, créées depuis `swarm/configs/`.

## Démonstration du failover

Déployer le stack avec au moins deux nœuds `compute=true` et démarrer les services
nécessaires. Pour démontrer le déplacement des réplicas dashboard :

```sh
./swarm/test_failover.sh worker1
```

Le script affiche les nœuds et tâches, passe le worker en `drain`, permet
d'observer la replanification, puis le remet en `active`. Pour constater la
tolérance à une panne de manager, ne drainer qu'un seul manager sur trois et
vérifier que les deux autres conservent le quorum.

## Vérifications

```sh
docker compose config
docker compose --profile pipeline config
make verify
docker compose logs --tail=100
```

`swarm/stack.yml` utilise des secrets/configs externes créés par
`swarm/init_cluster.sh`. Les tags d'images sont fixes et paramétrés par
`REGISTRY` et `IMAGE_TAG`; aucun déploiement ne dépend d'un tag flottant.
