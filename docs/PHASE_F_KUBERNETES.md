# Phase F — sécurité et supervision du laboratoire Kubernetes

> Historique de la livraison initiale 48/50. Le [bilan final consolidé](PHASE_F_FINAL.md)
> fait désormais référence pour la migration corrigée, les droits actualisés,
> les 50/50 et les risques Compose/Trivy restants.

Toutes les opérations utilisent explicitement `.kind-lab/mobility-lab.kubeconfig`,
le contexte **kind-mobility-lab** et l’API **127.0.0.1:16443**. Le contexte global
n’est jamais sélectionné ni modifié. Aucun DAG ni traitement NYC complet lancé.
Les résultats exécutés sont dans [phase-f-results.json](phase-f-results.json).
Le validateur final comptabilise **48 contrôles réussis sur 50** : les deux échecs
sont les contrôles supplémentaires de compatibilité DDL métier décrits ci-dessous,
et non des refus réseau/S3/RBAC attendus considérés à tort comme des erreurs.

## Périmètre et intégration du membre 4

Les six fichiers originaux `k8s/00-namespace.yaml` à `05-dashboard.yaml`, ainsi
que `role1-mobilite/sql/init.sql`, restent inchangés (SHA-256 comparés au début de
l’intervention). `k8s/kustomization.yaml` est seulement un nouveau point d’entrée.
Les exigences utilisées sont celles de la demande : aucun document d’examen
distinct n’a été trouvé dans le dépôt pendant l’audit.

L’overlay `lab/phase-f/kustomization.yaml` ajoute politiques, comptes et secrets
référencés, suspend les deux CronJobs, sépare les identités, réduit les volumes
du **nouveau laboratoire**, supprime le HPA uniquement dans cet overlay et garde
le dashboard en ClusterIP. Il a été validé par le serveur, **sans déploiement des
applications métier**. Ne pas appliquer le répertoire `k8s/` seul : il contient
les références d’identités historiques du membre 4.

Éléments réellement installés : namespaces `mobility` et `mobility-monitoring`,
PostgreSQL et MinIO **vides et isolés** avec schéma et données factices, leurs
nouveaux PVC, huit Secrets générés pour le laboratoire, bootstrap S3,
NetworkPolicies/RBAC, kube-state-metrics, pont métriques kubelet, proxy HTTPS et
Alloy. Aucun stockage Compose n’est monté dans ces pods. Pas de Jupyter métier :
un pod représentatif a testé son compte et ses restrictions, puis a été supprimé.

Les cinq images métier `registry.local:5000/mobility-{ingest,clean,aggregate,train,dashboard}:1.0.0`
ont été importées depuis le magasin Docker local et vérifiées dans containerd du
nœud. Le registre `registry.local:5000` n’est pas supposé accessible depuis kind.
Les tests utilisent la commande Python de l’image ingest, jamais son point
d’entrée métier. L’inventaire filtré est dans `phase-f-inventory.json`.

## Architecture de supervision

```mermaid
flowchart LR
  K[Kubelet HTTPS 10250] -->|nodes/metrics seulement| M[Pont métriques 9399]
  S[kube-state-metrics 8080] --> M
  A[Alloy API logs + métriques 12345] --> M
  M -->|kubectl port-forward local 19341| P[Prometheus Compose existant]
  P --> AM[Alertmanager existant]
  P --> G[Grafana existant]
  A -->|host.docker.internal:3100| L[Loki existant, rétention 7 jours]
  L --> G
```

Aucun second Prometheus, Grafana ou Loki n’est installé. Quatre petits
Deployments sont ajoutés : kube-state-metrics **2.20.0** (client Kubernetes 1.36),
Alloy **1.12.2**, pont kubelet Python et proxy sortant Python (image Python
3.11-slim épinglée par digest). Le pont a 96 Mio de limite mémoire, KSM 128 Mio,
Alloy 160 Mio et le proxy 96 Mio. PostgreSQL : 256 Mio ; MinIO : 384 Mio. Aucun
montage Docker socket, hostPath ou conteneur privilégié ajouté à ces composants.

Le pont ne possède que quatre routes de métriques fixes, filtre les échantillons
kubelet au namespace `mobility` et ne retourne jamais son jeton. Le certificat
public du kubelet est capturé depuis le nœud du laboratoire et explicitement
approuvé ; vérification du nom `mobility-lab-control-plane`, sans désactivation
TLS. Refaire la capture contrôlée et régénérer la ConfigMap après rotation du
certificat. Le jeton ServiceAccount projeté reste dans le pod et est relu à
chaque requête.

Le superviseur PowerShell/Python maintient **un** tunnel lié uniquement à
127.0.0.1:19341. Prometheus accède à cette écoute par `host.docker.internal`,
capacité vérifiée réellement avec Docker Desktop sur cette machine. Le nœud kind
n’est relié à aucun réseau Compose. Un port-forward passe par l’API et n’est pas
une preuve d’application des NetworkPolicies : un client interne de supervision
a donc aussi testé les quatre routes à travers les Services et les politiques.
Arrêter la session Windows ou le superviseur coupe les scrapes et déclenche
l’alerte de collecteur après deux minutes. Ce pont local n’est pas une solution
de production : utiliser des collecteurs intégrés/ServiceMonitors et un backend
sécurisé pour un cluster distant.

## Matrice réseau

Refus par défaut des entrées **et** sorties dans les deux namespaces. Les
exceptions suivantes sont additives. Les labels `role`, `app`, `access-minio`
sont des attributs administrés : les ServiceAccounts applicatifs ne peuvent
créer ni modifier des pods et ne peuvent donc pas s’attribuer ces labels.

| Source | Destination | Port / flux | Décision |
|---|---|---|---|
| Pipeline, train, dashboard | PostgreSQL `app=postgres` | TCP 5432 | Autorisé |
| Jupyter, pod non autorisé | PostgreSQL | TCP 5432 | Refusé, testé |
| Pipeline + `access-minio=true` | MinIO | TCP 9000 | Autorisé, droits S3 distincts |
| Jupyter + `access-minio=true` | MinIO | TCP 9000 | Autorisé en lecture S3 seulement |
| Bootstrap S3 | MinIO | TCP 9000 | Autorisé pour configurer les identités |
| Dashboard, train, pod inconnu | MinIO | TCP 9000 | Refusé |
| Tous pods des deux namespaces | Pods CoreDNS `k8s-app=kube-dns`, kube-system | UDP/TCP 53 | Autorisé |
| Pipeline | Proxy `egress-proxy`, mobility-monitoring | TCP 3128 | Autorisé |
| Proxy | IP publiques | TCP 443 | Autorisé ; CONNECT limité au domaine TLC |
| Pipeline | Internet directement | TCP 443 et autres | Refusé, testé |
| KSM et Alloy | API 10.96.0.1 / nœud 172.25.0.2 | TCP 443/6443 | Découverte autorisée, RBAC restreint |
| Pont kubelet | Nœud 172.25.0.2 | TCP 10250 | Métriques HTTPS, autorisation nodes/metrics |
| Pods monitoring `role=monitoring` | KSM, pont, Alloy | TCP 8080/9399/12345 | Collecte interne autorisée, testée |
| Alloy | Passerelle Docker Desktop 192.168.65.254 | TCP 3100 | Écriture Loki |
| Autres flux entre pods | Tout | Tout | Refusé |

Le proxy accepte uniquement **CONNECT d37ci6vzurychx.cloudfront.net:443** et
rejette les adresses privées/non globales après résolution DNS ; il ne déchiffre
pas TLS. `HTTPS_PROXY` et `NO_PROXY` sont ajoutés à l’overlay. Une requête HEAD
sur le petit fichier zones a fonctionné ; aucun fichier de trajets n’a été
téléchargé. CONNECT vers example.com et sortie directe vers 1.1.1.1:443 refusés.
Une NetworkPolicy standard ne filtre pas les FQDN : le contrôle de domaine est
assuré par ce proxy et non par une prétendue règle DNS dynamique.

Les IP/CIDR sont ceux vérifiés de **ce laboratoire**. Revoir les règles après
recréation du réseau Docker, changement de CIDR ou passage à plusieurs nœuds.
Les politiques de pods ne remplacent pas les politiques hôte : le trafic du
nœud, les probes kubelet et l’administration par port-forward ont des exceptions
inhérentes au modèle Kubernetes/Calico.

## Identités et droits

| Identité | Kubernetes | PostgreSQL | MinIO |
|---|---|---|---|
| pipeline | Aucun droit API, jeton non monté | CONNECT, USAGE, DML sur tables des 3 schémas ; CREATE dans ces schémas | Identité ingest GET/PUT raw/*, pas DELETE ; identité clean GET raw/* |
| train | Aucun droit API, jeton non monté | SELECT ; écritures seulement forecasts/model_evaluations | Aucun secret S3 |
| dashboard | Aucun droit API, jeton non monté | SELECT seulement ; transaction read-only par défaut | Aucun secret S3 |
| jupyter représentatif | Aucun droit API, jeton non monté | Aucun identifiant et réseau interdit | Identité distincte GET raw/* ; PUT/DELETE explicitement refusés |
| postgres / minio | Aucun droit API, jeton non monté | Administration du serveur neuf seulement | Root uniquement serveur neuf et bootstrap |
| bootstrap | Aucun droit API, jeton non monté | Aucun | Administration temporaire S3 du laboratoire |
| kube-state-metrics | get/list/watch pods, Jobs, CronJobs de mobility | Aucun | Aucun |
| alloy-k8s | get/list/watch pods et get pods/log de mobility | Aucun | Aucun |
| kubelet-metrics | get nodes/metrics du seul nœud mobility-lab-control-plane | Aucun | Aucun |

Le seul ClusterRole est nécessaire à la ressource non namespacée `nodes/metrics`,
avec `resourceNames` limité au nœud ; **pas de nodes/proxy**, de cluster-admin ou
de wildcard. Les autres autorisations sont deux Roles/RoleBindings namespacés.
Les tests `kubectl auth can-i --as=...` ont vérifié les permissions accordées et
les refus secrets, création de pods et proxy du nœud. Comptes par défaut des deux
namespaces sans automount ; seuls les trois collecteurs qui en ont besoin montent
un jeton.

Les mots de passe/clés sont générés aléatoirement, conservés uniquement sous
`.kind-lab/phase-f/` ignoré et dans les Secrets Kubernetes. Les applications ne
reçoivent jamais le root MinIO. Les Secrets utilisent le server-side apply pour
ne pas créer d’annotation last-applied contenant leurs valeurs. Le fichier privé
de génération doit être conservé pour réappliquer sans changer les identités ;
le supprimer n’est pas une procédure de rotation. Kubernetes Secrets ne signifient
pas chiffrement d’etcd : ce laboratoire n’a pas de chiffrement au repos/KMS.

**Compatibilité métier bloquante avant reprise des CronJobs :** le code original
`mobility.common.init_db()` exécute toujours le fichier DDL, dont `CREATE SCHEMA
IF NOT EXISTS`. Même avec les schémas déjà présents, PostgreSQL exige CREATE
sur la base et renvoie **42501, permission denied for database mobility** aux
identités pipeline et train. Les tests ont réellement reproduit les deux refus.
L’accès DML réseau fonctionne, mais cela ne prouve donc pas qu’un traitement
complet pourrait démarrer avec ces rôles. Aucun droit CREATE sur la base,
CREATEDB, propriétaire de tables ou superuser n’a été ajouté pour contourner cela.
Correction recommandée avec le membre concerné : séparer migration initiale et
exécution applicative, puis faire vérifier le schéma existant par `init_db()` sans
DDL. Le dashboard conserve son identité strictement en lecture. Cette correction
de code/image métier est laissée explicitement à traiter, sans modifier son
travail ni déclencher un traitement pour l’essayer.
Un diagnostic supplémentaire en transaction annulée a vérifié que CREATE sur
la base suffirait au pipeline, tandis que train demande aussi CREATE dans les
schémas. Cette augmentation des droits des comptes d’exécution n’a pas été retenue
pour préserver la séparation migration/exécution et le moindre privilège.

## Métriques, dashboard et alertes

Dashboard **Mobility — Kubernetes : sécurité et Jobs**, UID
`mobility-kubernetes`, dossier **Mobility Pipeline**. Fichier surveillé toutes
les 30 secondes par le provider existant ; aucun import ni redémarrage Grafana.
Variables de datasource filtrées sur les noms Prometheus/Loki, **sans UID forcé**,
compatibles avec les UID existants. Variables namespace, Job et service.

Métriques réellement auditées : `kube_job_status_active/succeeded/failed`,
`kube_job_failed{condition="true"}`, `kube_job_status_start_time`,
`kube_job_status_completion_time`, `kube_pod_owner`,
`container_cpu_usage_seconds_total`, `container_memory_working_set_bytes` et `up`.
CPU/RAM utilisent le vrai endpoint kubelet `/metrics/resource` (plus léger),
joint aux propriétaires Job de KSM. `/metrics/cadvisor` est aussi collecté et
disponible pour le détail. CPU en **cœurs**, RAM en **octets**, durées en
**secondes**. Aucun remplacement d’une série absente par zéro.

Les compteurs de Job représentent les objets encore présents, pas un total
cumulatif perpétuel. La durée fin-début n’est disponible que lorsque les deux
timestamps existent, en pratique pour les Jobs réussis. Les échecs peuvent ne
pas exposer completion_time : aucune durée n’est inventée. CPU/RAM disparaissent
après nettoyage des conteneurs ; consulter la période historique pendant le Job.
Les dix requêtes du dashboard ont été exécutées sur les APIs Prometheus/Loki.

- **KubernetesJobFailed** : condition Failed vraie, namespace mobility, cluster
  mobility-lab, pendant **30 s**, sévérité warning, environnement lab.
- **KubernetesCollectorUnavailable** : cible down ou absente, pendant **2 min**.
- Règles dans `monitoring/prometheus/rules/kubernetes.yml`, tests promtool dans
  `monitoring/prometheus/tests/kubernetes.test.yml` : attente, déclenchement,
  retour à la normale, exclusion d’un autre namespace, absence des collecteurs.
- Prometheus existant rechargé par SIGHUP après promtool, **sans redémarrage**.
  Une alerte d’échec factice a été reçue réellement par Alertmanager existant.
  Aucun email/Slack ajouté, récepteur local-only conservé.

Alloy lit les logs via l’API Kubernetes, sans filesystem hôte ni socket Docker,
et seulement dans mobility. Une seule instance ; aucun second tailer des mêmes
fichiers. Labels : namespace, container, service, project=mobility-k8s,
environment=lab, level lorsque présent (Loki ajoute service_name). Noms/UID des
pods, noms de Jobs et identifiants de run ne sont pas indexés. Les niveaux sont
normalisés en minuscules. Filtrage des lignes contenant des clés d’identifiants,
URL user:password et entêtes de clé privée ; test canari réussi. Ce filtrage est
heuristique et ne dispense jamais les applications de ne pas journaliser de
secrets. Le tampon Alloy est en emptyDir limité à 64 Mio : perte/relecture possible
au remplacement du pod et absence de garantie exactly-once. Une persistance et
une authentification TLS Loki sont nécessaires pour une cible de production.

Exemples LogQL :

```logql
{project="mobility-k8s",namespace="mobility"}
{project="mobility-k8s",namespace="mobility",level=~"error|fatal|critical"}
{project="mobility-k8s",namespace="mobility",service="phase-f-proof"} |= "PHASE_F_PROOF_"
sum by(service) (count_over_time({project="mobility-k8s",namespace="mobility"}[5m]))
```

## Résultats et preuves de soutenance

Tests positifs : pipeline SELECT/INSERT PostgreSQL ; dashboard SELECT ; pipeline
PUT/GET MinIO ; Jupyter GET avec identité propre ; DNS des quatre clients ; HEAD
TLC via proxy ; quatre routes de collecte depuis un vrai pod monitoring ; CPU et
RAM d’un Job factice ; logs de ce Job retrouvés dans Loki ; Job réussi et durée
mesurée ; Job volontairement échoué et alerte firing, réception Alertmanager.

Tests négatifs : dashboard INSERT refusé (SQLSTATE 25006), connexions PostgreSQL
Jupyter et pod inconnu bloquées, PUT Jupyter et DELETE ingest refusés (AccessDenied),
domaine HTTPS non autorisé et HTTPS direct refusés, permissions RBAC excessives
refusées, ligne canari sensible absente de Loki. Deux tests de compatibilité DDL
métier restent en échec documenté (42501), **pas assimilés à une réussite**.

Preuve CPU initiale : environ **0,0386 cœur**, RAM **21 221 376 octets** ; durée
du Job **205 secondes** (une mesure, pas un dimensionnement du pipeline).
Job factice limité à 200 millicœurs et 128 Mio, charge bornée à 200 secondes.
Les clients temporaires et Jobs volontairement échoués ont été supprimés ; Job
CPU terminé conservé jusqu’à son TTL de 24 h, sans consommation de traitement.
Les données factices/PVC du laboratoire restent en place, aucun volume supprimé.

Grafana 13.4.1 a effectivement démarré **quatre fois dans des conteneurs isolés** :
deux sur base neuve, deux sur copie cohérente de la base existante. Dashboard
provisionné et UID des datasources stables à chaque passage. Le stockage de
ressources de Grafana 13 existant contient également le nouveau dashboard ; la
table historique SQLite `dashboard` est vide et n’est pas une preuve d’absence.
La copie initiale a été obtenue par SQLite backup avec le volume existant monté
en lecture seule. Copies et logs restent ignorés.

Le premier bootstrap mc a terminé avec code 137 sous une limite de 128 Mio ; les
preuves initiales sont conservées. Aucune cause OOM n’a été affirmée sans statut
OOMKilled. Une limite de 384 Mio et GOMEMLIMIT=128MiB ont permis au bootstrap
de terminer ; seul ce Job temporaire neuf a été recréé.

## Commandes PowerShell

Depuis la racine du dépôt, accès et démonstration (aucun changement global) :

```powershell
$kc = Join-Path $PWD '.kind-lab/mobility-lab.kubeconfig'
kubectl --kubeconfig $kc get nodes
kubectl --kubeconfig $kc -n mobility get pods,jobs,networkpolicies,serviceaccounts,pvc
kubectl --kubeconfig $kc -n mobility-monitoring get deployments,pods
./scripts/Start-PhaseFTunnels.ps1
Start-Process 'http://localhost:3000/d/mobility-kubernetes'
Start-Process 'http://localhost:9090/targets'
Start-Process 'http://localhost:9090/alerts'
kubectl --kubeconfig $kc auth can-i create pods -n mobility --as=system:serviceaccount:mobility:pipeline
kubectl --kubeconfig $kc auth can-i get nodes/mobility-lab-control-plane --subresource=metrics --as=system:serviceaccount:mobility-monitoring:kubelet-metrics
```

Rejouer les tests (ressources factices seulement ; les deux refus DDL font sortir
le test d’accès et le validateur avec code 1, voir les résultats détaillés) :

```powershell
python -B scripts/test_phase_f.py
python -B scripts/test_phase_f_observability.py
python -B scripts/test_phase_f_grafana.py
python -B scripts/audit_phase_f.py
python -B scripts/validate_phase_f.py
git diff --check
```

Réappliquer **la sécurité et la supervision uniquement** sur ce même laboratoire,
après examen des fichiers et conservation des identités privées existantes :

```powershell
# Première préparation seulement si images/pin public manquent ; import local,
# sans démarrage des applications ni redémarrage des services Compose.
python -B scripts/prepare_phase_f.py
python -B scripts/build_phase_f.py
python -B scripts/deploy_phase_f.py
./scripts/Start-PhaseFTunnels.ps1
docker exec mobility-prometheus-1 promtool check config /etc/prometheus/prometheus.yml
# Rechargement de configuration du processus existant, pas restart/recreate :
docker exec mobility-prometheus-1 kill -HUP 1
kubectl --kubeconfig $kc apply --dry-run=server -k lab/phase-f
docker compose config -q
git diff --check
```

Le bootstrap est idempotent tant que son Job existe ; son TTL est 24 h et il peut
être recréé ensuite avec les mêmes identités. Une modification de son PodSpec
nécessite de traiter uniquement ce Job terminé de laboratoire, jamais des volumes.
Les scripts Python exigent Python, kubectl et Docker accessibles. Le preparateur
vérifie le binaire kind local déjà installé par SHA-256 ; les images métier doivent
déjà exister localement. Ces scripts ne reconstruisent aucune image métier.
Ne pas appliquer réellement l’overlay complet ni réactiver les CronJobs avant
résolution du point DDL et accord sur les ressources : cela déploierait aussi le
dashboard métier et le PVC des résultats d’entraînement.

## Limites du laboratoire et références

Le contournement cgroup v1, `failCgroupV1:false`, securityfs absent et annotation
de gestion de calico-node restent ceux documentés dans [KIND_LAB.md](KIND_LAB.md).
Ils n’ont pas été changés pendant cette phase. Calico utilise Iptables/VXLAN ; les
tests de refus de connexions démontrent son efficacité dans ce laboratoire, pas
la qualification d’un cluster de production. Pas de migration automatique vers
cgroup v2, pas d’eBPF, pas de déploiement Swarm/Kubernetes métier modifié.

Pas de metrics-server/HPA activé : les Jobs sont mesurés directement dans
Prometheus, donc `kubectl top` n’est pas une commande de preuve ici. Les images
héritées du membre 4 conservent leurs tags ; elles devront être épinglées par
digest après validation commune. Un seul nœud, stockage local non HA, transport
PostgreSQL/MinIO en réseau lab sans TLS, écoute Loki locale sans authentification,
Secrets sans KMS et proxy/tunnel locaux : ne pas y placer de données de production.

Références : [autorisation kubelet et risque nodes/proxy](https://kubernetes.io/docs/reference/access-authn-authz/kubelet-authn-authz/),
[collecte de logs Alloy via API](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.kubernetes/),
[labels Loki et cardinalité](https://grafana.com/docs/loki/latest/get-started/labels/).
