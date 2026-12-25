1. Présentation de l’épreuve 
Cet examen évalue votre capacité à appliquer l’ensemble du module à un problème réel de Data 
Science : conteneuriser un traitement de données ou un modèle, le faire tourner en plusieurs 
services, l’orchestrer avec Docker Swarm puis Kubernetes, le mettre à jour sans interruption, puis le 
superviser et le sécuriser.
Quatre sujets sont proposés. Les trois premiers reprennent les projets de fin de module annoncés au 
chapitre VIII (P1 Serving ML scalable, P2 Pipeline de données, P3 Plateforme MLOps) ; le quatrième 
porte sur le calcul distribué, autre cas d’usage du chapitre VIII. Chaque groupe traite un seul sujet. 
Quel que soit le sujet, tous les chapitres du cours sont mobilisés.
Modalité Règle
Groupes Quatre ou cinq étudiants par groupe. Chaque membre doit pouvoir 
expliquer et refaire n’importe quelle partie du projet.
Rôles Chaque membre est référent d’un domaine : (1) données et modèle, (2) 
images Docker et Compose, (3) Docker Swarm, (4) Kubernetes et stratégies 
de déploiement, (5) supervision et sécurité. Dans un groupe de quatre, les 
domaines 2 et 3 sont confiés au même référent. Être référent signifie 
coordonner et vérifier ce domaine, pas en être le seul auteur ; les rôles sont 
indiqués dans le README.
Choix du sujet Chaque groupe classe les quatre sujets par ordre de préférence le premier 
jour. L’enseignant attribue les sujets de façon à équilibrer leur répartition 
dans la promotion.
Environnement Docker Engine ou Docker Desktop, Docker Compose v2, un cluster 
Kubernetes local (Minikube ou kind), kubectl, Helm, Git. Prévoir 8 Go de 
RAM au minimum (16 Go recommandés).
Cluster Swarm Simulé sur un seul poste avec des nœuds docker:dind, comme au TP3, ou 
sur plusieurs machines ou VM du groupe.
Rendu Un dépôt Git (lien transmis à l’enseignant, accès en lecture), un rapport PDF 
de 12 à 20 pages, une démonstration en direct.
2. Objectifs pédagogiques 
À l’issue du projet, chaque étudiant doit être capable de :
Code Objectif Chapitres
OS 1 Expliquer la conteneurisation (namespaces, 
cgroups, UnionFS, comparaison avec les VM) et 
justifier son intérêt pour la reproductibilité d’un 
travail de Data Science.
I, II
ITMA 2026-2027 · Master 2 Data Sciences · Examen projet – Sujets
Page 3 / 20
Code Objectif Chapitres
OS 2 Écrire des Dockerfiles optimisés (image slim, 
ordre des couches, .dockerignore, multi-stage, 
utilisateur non root, tags fixes) et composer une 
application multi-conteneurs.
II, II suite
OS 3 Gérer la persistance (volumes nommés, bind 
mounts, tmpfs, sauvegarde) et la 
communication entre conteneurs (réseaux 
utilisateurs, DNS, segmentation).
III
OS 4 Orchestrer des services avec Docker Swarm 
(stack, overlay, secrets, placement, quorum, 
rollback) puis Kubernetes (Deployment, Service, 
ConfigMap, Secret, PVC, HPA).
IV, V
OS 5 Mettre à jour une application sans interruption 
(rolling update, Blue/Green ou Canary) et 
revenir en arrière en cas d’échec.
VI
OS 6 Superviser (Prometheus, Grafana, alertes, logs) 
et sécuriser (Trivy, non-root, RBAC, 
NetworkPolicy, secrets) une application 
conteneurisée.
VII
OS DS Relier ces techniques à un cycle de vie de Data 
Science : données, entraînement, 
versionnement de modèle, mise en production, 
suivi.
VIII
3. Exigences communes aux quatre sujets 
Les exigences ci-dessous s’appliquent à tous les groupes. Les sujets précisent ensuite ce qui leur est 
propre.
Domaine Exigence minimale
Images Au moins une image construite en multi-stage ; image de base slim ou 
alpine ; .dockerignore ; utilisateur non root (USER) ; HEALTHCHECK ; 
aucun tag latest dans les fichiers de déploiement.
Registre Les images sont publiées dans un registre (Docker Hub, GitHub 
Container Registry ou registre local registry:2) avec un tag de version 
(1.0.0, 1.1.0, …).
Compose Un compose.yaml qui lance l’ensemble de l’application en local avec 
docker compose up -d, avec volumes nommés et au moins deux 
réseaux séparés.
ITMA 2026-2027 · Master 2 Data Sciences · Examen projet – Sujets
Page 4 / 20

5. Sujet 2 – Pipeline de données : observatoire de la mobilité 
urbaine 
En bref
Type de projet : P2 – pipeline de données conteneurisé et orchestré.
Données : fichiers mensuels « NYC Yellow Taxi Trip Records » au format Parquet publiés par la 
NYC Taxi & Limousine Commission, avec la table des zones (Taxi Zone Lookup). Au moins trois 
mois de données. Un jeu public équivalent (transports, énergie, qualité de l’air) est accepté 
après accord.
Résultat attendu : un pipeline planifié qui ingère, nettoie, agrège les données, entraîne un 
modèle de prévision de la demande et alimente un tableau de bord, avec persistance et 
sauvegardes.
5.1 Contexte
Une autorité de transport souhaite un observatoire qui calcule chaque jour les indicateurs de 
mobilité (courses par zone et par heure, durée et tarif moyens) et prévoit la demande de la semaine 
suivante. Les données arrivent sous forme de fichiers ; le traitement doit être planifié, reprendre 
proprement après une panne et ne jamais perdre l’historique.
5.2 Objectifs spécifiques
• Construire une architecture « lac de données + entrepôt » : fichiers bruts dans MinIO (stockage 
objet compatible S3), données nettoyées et agrégées dans PostgreSQL.
• Orchestrer les traitements avec Apache Airflow, une tâche = un conteneur (DockerOperator en 
local, KubernetesPodOperator ou Jobs sur Kubernetes).
• Entraîner chaque semaine un modèle de prévision du nombre de courses par zone et par heure 
(baseline saisonnière, puis modèle de régression ou de gradient boosting) et stocker ses 
prévisions.
• Garantir la persistance, les sauvegardes et la restauration, et superviser la fraîcheur des 
données.
5.3 Travail demandé
Phase A – Images des traitements (Chapitres I, II, VIII)
1. Quatre images versionnées, une par étape : ingest (télécharge ou dépose les Parquet dans 
MinIO, bucket raw), clean (contrôles de qualité, suppression des courses aberrantes : durée 
nulle, distance négative, tarif hors bornes), aggregate (indicateurs par zone et par heure dans 
PostgreSQL), train (modèle de prévision et écriture des prévisions).
2. Chaque image : multi-stage si des dépendances compilées sont nécessaires (pyarrow, etc.), non 
root, paramétrée uniquement par variables d’environnement (période traitée, adresses des 
services).
3. Chaque étape est idempotente : relancée sur la même période, elle produit le même résultat 
sans doublon.
ITMA 2026-2027 · Master 2 Data Sciences · Examen projet – Sujets
Page 9 / 20
Phase B – Plateforme en local (Chapitres II suite, III)
1. compose.yaml : postgres (entrepôt), minio, airflow (webserver, scheduler et sa propre base 
de métadonnées), dashboard (Streamlit ou Metabase) et jupyter pour l’exploration.
2. Trois réseaux : storage (PostgreSQL, MinIO), processing (Airflow et conteneurs de 
traitement), web (tableau de bord, Jupyter). Justifier qui est connecté à quoi.
3. Volumes nommés pour PostgreSQL, MinIO et Airflow ; bind mount en lecture seule (:ro) pour 
les DAGs et les fichiers de référence ; tmpfs pour les fichiers temporaires des traitements.
4. Script de sauvegarde quotidienne de l’entrepôt (pg_dump) et des volumes (archive tar) ; 
démonstration d’une restauration complète après suppression des conteneurs et des volumes.
Phase C – Docker Swarm (Chapitre IV)
1. Cluster de 3 managers et 2 workers. Services de stockage épinglés par label (storage=true) ; 
traitements lourds placés sur un nœud étiqueté compute=true avec réservation mémoire.
2. Identifiants PostgreSQL et MinIO en secrets Swarm ; configuration non sensible (liste des 
zones, bornes de nettoyage) en configs Swarm.
3. Node-exporter en mode global. Test de panne : arrêt du nœud de calcul en cours d’exécution, 
puis reprise du DAG.
Phase D – Kubernetes (Chapitre V)
1. PostgreSQL et MinIO avec PVC ; Secrets et ConfigMaps ; tableau de bord en Deployment + 
Service.
2. Traitements en Jobs lancés par Airflow (KubernetesPodOperator) ou, à défaut, par des 
CronJobs. Le train déclare des requests et limits adaptés ; HPA sur le tableau de bord.
3. Démonstration que la suppression d’un Pod PostgreSQL ne perd aucune donnée.
Phase E – Évolution du pipeline (Chapitre VI)
1. Rolling update du tableau de bord sans interruption, avec readinessProbe.
2. Blue/Green de l’étape aggregate : la version 2 (nouvel indicateur, par exemple pourboire 
moyen) écrit dans un schéma green ; bascule du tableau de bord par changement de sélecteur 
de Service ou de variable, puis retour instantané au schéma blue.
3. Comparer les deux versions sur la même période avant la bascule (nombre de lignes, totaux).
Phase F – Supervision et sécurité (Chapitre VII)
1. Tableau de bord Grafana : durée de chaque tâche, nombre de lignes traitées et rejetées, 
ancienneté de la dernière donnée chargée, ressources consommées par les Jobs.
2. Alertes : données plus vieilles que 26 heures, taux de lignes rejetées supérieur à 5 %, échec 
d’un DAG.
3. Logs centralisés (Loki ou EFK). Trivy sur les images ; NetworkPolicy : seuls les Pods de 
traitement et le tableau de bord peuvent joindre l’entrepôt ; aucun accès de Jupyter à MinIO 
en écriture.
ITMA 2026-2027 · Master 2 Data Sciences · Examen projet – Sujets
Page 10 / 20
8. Planning conseillé sur deux semaines 
Le planning ci-dessous vaut pour les quatre sujets. Les points de contrôle sont des échanges courts 
(15 minutes) avec l’enseignant ; ils ne sont pas notés mais permettent de corriger la trajectoire.
Jour Travail Point de contrôle
J1 Constitution des groupes, choix du sujet, dépôt Git, 
répartition des rôles, exploration des données.
Sujet attribué, dépôt créé
J2 Phase A : préparation des données, entraînement ou 
premiers traitements, premières images.
J3 Phase A terminée : Dockerfiles optimisés, images 
publiées dans le registre.
Contrôle 1 : images et 
premier compose.yaml
J4 Phase B : application complète en Compose, volumes, 
réseaux, sauvegarde.
J5 Phase C : cluster Swarm, stack, secrets, tests de panne 
et de rollback.
J6 Phase D : manifestes Kubernetes ou chart Helm, PVC, 
HPA.
J7 Phase D terminée et tests de charge. Contrôle 2 : application sur 
Kubernetes
J8 Phase E : rolling update, Canary ou Blue/Green, retour 
arrière.
J9 Phase F : Prometheus, Grafana, alertes, Trivy, 
NetworkPolicy, RBAC.
J10 Finalisation du README, du rapport et répétition de 
la démonstration. Remise à 23 h 59.
Remise des livrables
ITMA 2026-2027 · Master 2 Data Sciences · Examen projet – Sujets
Page 18 / 20
9. Livrables 
9.1 Dépôt Git
Organisation attendue (à adapter au sujet) :
projet/
├── README.md # installation pas à pas depuis un poste vierge
├── Makefile # build, up, swarm-deploy, k8s-deploy, test, clean
├── data/ # scripts de téléchargement (pas de données lourdes)
├── src/ # code Python : entraînement, API, traitements
├── docker/ # Dockerfiles et .dockerignore
├── compose.yaml
├── swarm/stack.yml
├── k8s/ ou helm/ # manifestes ou chart Helm
├── monitoring/ # dashboards Grafana (JSON), règles d'alerte
├── security/ # rapports Trivy avant/après, NetworkPolicies, RBAC
├── .github/workflows/ # sujet 3 (facultatif pour les autres)
└── docs/rapport.pdf
L’historique des commits doit montrer la contribution de chaque membre. Un dépôt alimenté par un 
seul commit final sera pénalisé.
9.2 Rapport (12 à 20 pages)
• Problème traité, données et modèle ou traitements, avec les résultats chiffrés.
• Schéma d’architecture pour chaque cible (Compose, Swarm, Kubernetes) : services, réseaux, 
volumes, flux.
• Choix techniques justifiés en lien avec le cours (taille des images, quorum, stratégie de 
déploiement, sécurité).
• Résultats des tests : charge, panne, mise à jour, rollback, restauration, scans ; captures à 
l’appui.
• Difficultés rencontrées, limites et pistes d’amélioration ; répartition du travail dans le groupe.
9.3 Démonstration (20 minutes + 15 minutes de questions)
La démonstration se fait en direct, sur le poste du groupe, à partir du dépôt rendu. Elle doit montrer 
: le lancement de l’application, une prédiction ou une exécution de pipeline, une montée en charge, 
une panne simulée et sa récupération, une mise à jour suivie d’un retour arrière, et le tableau de 
bord de supervision. L’enseignant peut demander à n’importe quel membre de reproduire une 
étape ou de modifier un paramètre.
10. Barème 
Le barème reprend la répartition annoncée au chapitre VIII. La note est sur 20.
Livrable Contenu évalué Poids Points
Dépôt Git Dockerfiles, Compose, stack Swarm, manifestes 
Kubernetes ou Helm, README reproductible, 
qualité du code et de l’historique.
40 % 8
Rapport Architecture, justification des choix techniques, 
résultats et analyse.
20 % 4
ITMA 2026-2027 · Master 2 Data Sciences · Examen projet – Sujets
Page 19 / 20
Livrable Contenu évalué Poids Points
Démonstration Déploiement, mise à jour, panne simulée, réponses 
aux questions.
30 % 6
Qualité Sécurité, supervision et bonnes pratiques 
transverses.
10 % 2
Total 100 % 20
La note peut être individualisée de plus ou moins 2 points selon la maîtrise démontrée par chaque 
membre pendant les questions.
11. Correspondance entre le cours et les sujets 
Chapitre Sujet 1 – Scoring 
crédit
Sujet 2 –
Pipeline mobilité
Sujet 3 – MLOps 
SMS
Sujet 4 –
Recommandation 
distribuée
I. 
Conteneurisation
Reproductibilité 
de 
l’entraînement, 
limites cgroups
Isolation des 
étapes, limites 
mémoire des 
traitements
Environnement 
identique CI / 
production
Limites CPU et 
mémoire des 
workers Spark
II. Docker Images