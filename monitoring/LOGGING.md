# Logs Mobility : Loki, Alloy et Grafana

## Architecture et périmètre

`Compose services -> proxy Docker filtrant -> Alloy -> Loki -> Grafana`

`airflow_logs (lecture seule) -> Alloy fichiers de tâches -> Loki`

Images : Loki `grafana/loki:3.6.3`, Alloy `grafana/alloy:v1.12.2`, proxy
`python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34`.
Le digest rend la base du proxy immuable malgré le nom de tag mineur.
Les images ont été exécutées réellement ; digests et contrôles natifs figurent
sous `monitoring/validation/logging-native.json`.

Alloy découvre toutes les cinq secondes les conteneurs Compose du projet défini
par `COMPOSE_PROJECT_NAME` (défaut `mobility`). Le proxy applique lui-même ce filtre.
Le label Compose `config-hash` distingue les services des conteneurs DockerOperator.
Ces derniers sont souvent supprimés rapidement et ne portent pas nécessairement
les labels Compose : leurs sorties sont recopiées par Airflow dans ses fichiers.
Ces fichiers constituent donc la source canonique des tâches du DAG
`mobility_q1_pipeline`, sans attendre la découverte Docker. Les conteneurs de
traitement lancés directement par Compose restent collectés via Docker.

Les sorties DockerOperator ne sont pas collectées une seconde fois via Docker.
Les lignes de sous-processus de tâche identifiables dans les consoles scheduler /
webserver sont également écartées au profit des fichiers. Un même fichier n'est
suivi qu'une fois, par un seul agent. Les offsets Docker et fichiers persistent
sous `alloy_data`. Une suppression volontaire de ce volume pourrait provoquer une
relecture : ne pas le supprimer. Il ne s'agit pas d'une garantie transactionnelle
exactly-once lors de toute panne réseau. Les agents dupliqués seraient une source
de doublons : conserver une instance Alloy par hôte/source.

Les logs des autres DAG, des autres projets et des conteneurs sans rattachement
Compose ni journal de tâche du DAG ciblé sont exclus. Les conteneurs ultra courts
hors Airflow peuvent disparaître entre deux découvertes ; ce cas nécessite une
source durable ou une journalisation applicative ultérieure. Aucun DAG n'est
modifié pour la collecte, et aucun n'est déclenché par les validations.

## Labels, recherche et rétention

Labels : `project`, `environment`, `service`, `container`, `source` et `level`
lorsqu'un niveau est reconnu. `level` est normalisé en minuscules. Les conteneurs
Compose portent un nom stable ; les fichiers Airflow utilisent la valeur stable
`airflow-task-files`. Loki ajoute éventuellement `service_name`, dérivé de service.
Pas de filename, container_id, run_id, chemin ou contenu de ligne comme label.
L'identité de tâche reste dans le contenu, pas dans l'index.

Loki utilise TSDB v13, stockage filesystem et volume `loki_data`. La rétention du
compactor vaut `168h`, les index ont une période de 24h et le lookback est limité
à sept jours. La suppression physique est asynchrone (délai supplémentaire de 2h).
Cette rétention s'applique aux nouvelles données Loki ; aucun volume existant ni
fichier Airflow source n'est purgé. Surveiller l'espace disque : la rétention
n'impose pas une limite de taille. Les timestamps Docker sont conservés ; les
entrées fichier utilisent le temps de collecte et gardent la date originale dans
le message. Une reprise initiale peut donc montrer d'anciens événements à la date
de leur collecte. Ce point doit être pris en compte pour les enquêtes historiques.

Le quatrième dashboard **Mobility • Journaux** propose volume, erreurs,
avertissements, répartition par service et exploration. Variables projet,
environnement, service et recherche regex. Les compteurs textuels sont indicatifs,
pas une preuve de réussite ou d'échec du DAG. Une absence reste une absence ;
aucun zéro artificiel ne remplace un flux manquant.

Requêtes utiles dans Grafana Explore (source Loki) :

```logql
{project="mobility"}
{project="mobility", source="airflow-file"} |~ "(?i)traceback|exception|error|failed"
{project="mobility", service="airflow-task"} |= "docker"
{project="mobility", level=~"error|critical|fatal"}
sum by (service) (count_over_time({project="mobility"}[5m]))
{project="mobility"} |~ "(?i)connection refused|timeout|out of memory|permission denied"
```

## Droits Docker et confidentialité

Alloy n'a pas de socket Docker. Le proxy est seul sur ce socket, monté read-only ;
**read-only sur un socket ne restreint pas les méthodes de son API**. Le proxy
n'autorise que des GET/HEAD : version, liste filtrée des conteneurs, réseaux utiles,
inspection projetée et logs des seuls conteneurs du projet. Les réponses inspect
ne contiennent que TTY, type du driver de logs et état ; environnement, arguments,
volumes, LogPath et autres champs ne sont pas transmis. Les labels Docker transmis
sont limités à project/service/config-hash. POST, exec, archives, images, événements
et secrets sont refusés. Ce composant doit être revu comme une frontière de sécurité.

Le proxy tourne comme UID 65534, groupe du socket (`DOCKER_LOG_SOCKET_GID`, défaut
0 sur cet environnement Docker Desktop), sans capacités, racine read-only.
Sur Linux, renseigner le GID réel du socket dans `.env` ; ne pas mettre le proxy en
root pour contourner un problème de groupe. Le réseau `logging_docker` est interne
et n'est partagé que par Alloy et le proxy. Aucun port proxy n'est publié.
Un compromis du proxy reste un risque élevé : son processus a accès au socket en
amont de ses propres filtres. Pour un environnement hostile, utiliser un daemon
séparé ou un plugin d'autorisation Docker. Les montages socket déjà présents dans
Airflow/cAdvisor sont préexistants et ne sont pas changés par cette livraison.

Alloy tourne UID 473, groupe 0 (lecture du volume Airflow), sans capacités et en
read-only. Le service ponctuel `alloy-storage-init`, sans réseau, dispose seulement
de CHOWN pour attribuer à cet UID le nouveau volume Alloy. Il ne monte aucun autre
volume ni socket. Un refus de la revue automatique d'une solution initiale root
permanent a été résolu par cette initialisation bornée et l'agent non privilégié.

Avant envoi à Loki, les lignes contenant des clés de credentials, des URL avec
user/password, des en-têtes de clés privées ou du matériel opaque long sont
écartées de manière conservatrice. Des lignes utiles peuvent donc être perdues.
Ce filtrage n'est pas une garantie de reconnaissance de tous les secrets inconnus :
les applications ne doivent jamais journaliser de credentials. Les logs bruts Docker
et Airflow restent sous le contrôle des applications ; Alloy ne les modifie pas.
Loki n'a pas d'authentification native ici : son port est lié à 127.0.0.1 et au réseau
monitoring. Ne pas le publier sur Internet ; prévoir un proxy authentifié/TLS pour
un accès distant. Limiter également les droits Grafana des lecteurs des journaux.

## Activation PowerShell par l'opérateur

La configuration Grafana est préparée dans `grafana/observability/` pour ne pas
modifier les fichiers actuellement montés par le Grafana existant. Elle conserve
les trois sources identifiées par nom/orgId, sans UID forcé, `prune: false` et
`deleteDatasources: []`. Les dashboards résolvent les UID via variables datasource.
Les répertoires `grafana/runtime/` et antérieurs sont historiques et non utilisés
par la nouvelle configuration Compose.

```powershell
docker compose config -q
# Initialisation bornée du nouveau volume, attendue jusqu’à sa fin.
docker compose run --rm --no-deps alloy-storage-init
# Ces services sont nouveaux ; --no-deps évite toute action sur les services existants.
docker compose up -d --no-deps loki docker-log-proxy alloy
# Cette commande recrée uniquement Grafana : à exécuter lors de votre activation.
docker compose up -d --no-deps --force-recreate grafana
Invoke-RestMethod http://localhost:3100/ready
Invoke-RestMethod http://localhost:3000/api/health
docker compose logs --tail 50 loki alloy docker-log-proxy
```

Une fois connecté à Grafana, ouvrir le dossier **Mobility Pipeline**, puis
**Mobility • Journaux**. Aucun de ces démarrages n'a été exécuté sur les services
existants pendant l'implémentation. L'activation réutilise `airflow_logs` en lecture
seule et ne touche pas à Airflow, aux données métier, à Swarm ni à Kubernetes.

## Validation reproductible

```powershell
python scripts/validate_logging_config.py
python scripts/test_logging.py
python scripts/test_grafana_startup.py
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/Invoke-SecurityScan.ps1
docker compose config -q
git diff --check
```

Les tests démarrent uniquement des conteneurs temporaires sur réseaux dédiés et
ports localhost aléatoires. Le test logs injecte des messages synthétiques dans un
projet aléatoire et des fichiers Airflow synthétiques, vérifie la recherche Loki,
le filtrage des secrets factices, l'exclusion d'un autre projet, le niveau, la
projection inspect et les offsets après redémarrage du seul agent temporaire.
Il ne collecte pas les journaux réels du projet. Les tests nettoient seulement
leurs propres conteneurs/réseaux/volumes temporaires. L'option Grafana `--snapshot`
accepte une copie SQLite locale cohérente : la base existante est uniquement montée
en lecture seule lors de la création séparée de cette copie. Aucun secret de la
base n'est inclus dans les rapports. Voir les résultats sous `validation/`.

Pour Swarm/Kubernetes ultérieurs, réutiliser la rétention, le pipeline de filtrage,
les dashboards et le contrat des labels ; adapter découverte/collecte aux nœuds et
séparer les agents par hôte. Aucun déploiement de ces plateformes n'est modifié ici.
