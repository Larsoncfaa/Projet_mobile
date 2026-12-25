# Cluster local mobility-lab — création et validation

Le cluster indépendant est créé et opérationnel. Aucun conteneur Mobility existant
n'a été arrêté, redémarré ou recréé. Aucun paramètre WSL/Docker Desktop, contexte
Kubernetes global, volume existant ou déploiement métier n'a été modifié. Aucun
DAG déclenché et aucun commit créé.

## Résultats réels du 25 décembre 2026

- kind **0.33.0**, binaire Windows amd64 installé localement sous
  `.tools/kind/0.33.0/kind.exe`.
- SHA-256 : `4b22adaa135368c5a465d56bbd8e520cbea87272a06ca00b6078e7b81515c9fc`.
  Correspondance vérifiée avec le fichier `.sha256sum` publié ET le champ digest
  de l'asset de la release GitHub, avant la première exécution du binaire.
- Kubernetes **1.36.1**, un nœud `mobility-lab-control-plane`, état **Ready**.
- Image kind épinglée par tag et digest dans `kind-mobility-lab.yaml` ; runtime
  interne containerd **2.3.1**, noyau WSL **5.15.167.4**.
- API : `https://127.0.0.1:16443`, contexte séparé `kind-mobility-lab`.
- Calico **3.33.1**, dataplane **Iptables**, encapsulation **VXLAN**, BGP désactivé.
- **13 pods système Running et Ready** : API server, etcd, controller-manager,
  scheduler, kube-proxy, deux CoreDNS, local-path-provisioner, opérateur Tigera,
  calico-node, Typha, kube-controllers et CSI node driver.
- Test réel : HTTP initial autorisé ; trois nouvelles connexions refusées avec la
  NetworkPolicy ; endpoint témoin toujours accessible ; HTTP rétabli après retrait
  de la seule règle de test. DNS interne et résolution externe `example.com` réussis.
- Namespace de test `mobility-np-check-692284a8` et toutes ses ressources supprimés.
  Aucun namespace de test restant ; aucun PVC créé.
- Les **17 conteneurs Mobility** ont les mêmes ID, StartedAt et RestartCount qu'avant
  l'intervention et sont toujours démarrés.
- Kubeconfig global `~/.kube/config` toujours absent, comme avant l'intervention.
  Tous les appels ont utilisé explicitement le kubeconfig séparé.
- `git check-ignore` confirme l'exclusion du kubeconfig, du binaire et des logs.
  `git diff --check` réussi.

Preuves filtrées sans identifiants : [résultat global](kind-lab-results.json) et
[test NetworkPolicy](kind-networkpolicy-results.json). Les diagnostics bruts sont
conservés dans `.kind-lab/diagnostics/`, ignoré par Git. Ils incluent aussi l'échec
initial de Calico, les événements et les journaux kubelet/containerd finaux.

## Accès quotidien — depuis la racine du dépôt

```powershell
$labKubeconfig = Join-Path $PWD '.kind-lab\mobility-lab.kubeconfig'
kubectl --kubeconfig $labKubeconfig get nodes -o wide
kubectl --kubeconfig $labKubeconfig get pods -A
kubectl --kubeconfig $labKubeconfig get tigerastatus
kubectl --kubeconfig $labKubeconfig cluster-info
```

Ne pas fusionner ce fichier avec le kubeconfig global. Il contient des identifiants
administrateur : ne pas le partager et ne pas le commiter. `.kind-lab/`, `.tools/`,
`*.kubeconfig` et `kind-debug/` sont ignorés par Git.

## Procédure reproductible de création

Ces commandes décrivent la création d'un cluster neuf. Le cluster courant existe
déjà : ne pas le supprimer ou tenter de le remplacer pour simplement y accéder.
Les manifestes applicatifs `k8s/` de Mobility ne font pas partie de cette procédure.

1. Vérifier les tâches Airflow `running`, `queued`, `restarting` par une requête
   SQL en lecture seule ; l'intervention n'en a trouvé aucune. Contrôler également
   les conteneurs de traitement et la mémoire disponible. La VM a 7,6 Gio partagés,
   et aucune réservation exclusive n'est fournie au cluster.
2. Installer kind localement avec contrôle d'intégrité :

```powershell
$release = Invoke-RestMethod 'https://api.github.com/repos/kubernetes-sigs/kind/releases/tags/v0.33.0'
$asset = $release.assets | Where-Object name -eq 'kind-windows-amd64'
$checksumAsset = $release.assets | Where-Object name -eq 'kind-windows-amd64.sha256sum'
New-Item -ItemType Directory -Force .tools/kind/0.33.0, .kind-lab | Out-Null
Invoke-WebRequest $asset.browser_download_url -OutFile .tools/kind/0.33.0/kind.exe
Invoke-WebRequest $checksumAsset.browser_download_url -OutFile .kind-lab/kind.sha256sum
$expected = (Get-Content .kind-lab/kind.sha256sum -Raw).Trim().Split()[0].ToLowerInvariant()
$actual = (Get-FileHash .tools/kind/0.33.0/kind.exe -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $expected -or "sha256:$actual" -ne $asset.digest) {
    throw 'Intégrité du binaire kind non vérifiée'
}
& .\.tools\kind\0.33.0\kind.exe version
```

3. Utiliser le fichier [kind-mobility-lab.yaml](../kind-mobility-lab.yaml).
   Les CIDR `10.244.0.0/16` (pods) et `10.96.0.0/16` (services) ont été comparés aux
   réseaux Docker et routes privées Windows ; aucun chevauchement relevé. Le CNI
   kind par défaut est désactivé. Le port API 16443 était libre et est lié à localhost.

```powershell
$labKubeconfig = Join-Path $PWD '.kind-lab\mobility-lab.kubeconfig'
& .\.tools\kind\0.33.0\kind.exe create cluster --name mobility-lab `
    --config .\kind-mobility-lab.yaml --kubeconfig $labKubeconfig --retain
```

4. Vérifier la version du nœud et son noyau avant Calico. Calico 3.33 est testé
   avec Kubernetes 1.35/1.36/1.37 ; son minimum noyau est 5.10. Les fonctionnalités
   iptables, ipset, conntrack et VXLAN du noyau ont été vérifiées. Cette compatibilité
   générale n'exclut pas le défaut `securityfs` rencontré et corrigé ci-dessous.
5. Installer les fichiers officiels versionnés, puis la configuration locale :

```powershell
$calicoBase = 'https://raw.githubusercontent.com/projectcalico/calico/v3.33.1/manifests'
New-Item -ItemType Directory -Force .kind-lab/calico | Out-Null
Invoke-WebRequest "$calicoBase/v3_projectcalico_org.yaml" -OutFile .kind-lab/calico/v3_projectcalico_org.yaml
Invoke-WebRequest "$calicoBase/tigera-operator.yaml" -OutFile .kind-lab/calico/tigera-operator.yaml
kubectl --kubeconfig $labKubeconfig create -f .kind-lab/calico/v3_projectcalico_org.yaml
kubectl --kubeconfig $labKubeconfig create -f .kind-lab/calico/tigera-operator.yaml
kubectl --kubeconfig $labKubeconfig -n tigera-operator rollout status deployment/tigera-operator --timeout=240s
kubectl --kubeconfig $labKubeconfig wait --for=condition=Established crd/installations.operator.tigera.io --timeout=120s
kubectl --kubeconfig $labKubeconfig apply -f lab/kind/calico-installation.yaml
kubectl --kubeconfig $labKubeconfig -n calico-system wait --for=create daemonset/calico-node --timeout=180s
kubectl --kubeconfig $labKubeconfig -n calico-system patch daemonset calico-node `
    --type=strategic --patch-file lab/kind/calico-securityfs.patch.json
kubectl --kubeconfig $labKubeconfig -n calico-system rollout status daemonset/calico-node --timeout=240s
kubectl --kubeconfig $labKubeconfig wait --for=condition=Ready nodes --all --timeout=300s
kubectl --kubeconfig $labKubeconfig -n kube-system rollout status deployment/coredns --timeout=180s
kubectl --kubeconfig $labKubeconfig get tigerastatus
```

Les empreintes des deux fichiers officiels effectivement utilisés sont conservées
avec le résultat global. Ne pas utiliser le `custom-resources.yaml` standard sans
adaptation : son pool `192.168.0.0/16` chevaucherait ici les réseaux LAN, VMware et
`mobility_logging_docker`. Les composants optionnels APIServer Calico, Goldmane et
Whisker ne sont pas déployés.

## Deux contournements et leurs limites

### cgroup v1

Le moteur reste en cgroup v1 : aucun réglage WSL/Docker Desktop n'a été changé.
`failCgroupV1: false` est appliqué avant kubeadm via `kubeadmConfigPatches`, puis
vérifié dans `/var/lib/kubelet/config.yaml`. Le kubelet garde `cgroupDriver: systemd`
et `failSwapOn: false`. C'est un champ KubeletConfiguration, pas un feature gate.

Le même noyau et l'image Kubernetes 1.36.1 ont ainsi démarré avec succès. cgroup v1
reste déprécié et ce fallback peut disparaître ; les fonctionnalités réservées à
cgroup v2 ne deviennent pas disponibles grâce à ce paramètre. Planifier la migration
vers cgroup v2 lors d'une maintenance coordonnée, sans arrêt WSL/Docker improvisé
sur cette infrastructure. Ce cluster est un laboratoire mono-nœud, sans HA.

### Montage securityfs de Calico 3.33.1

L'installation initiale a produit une erreur réelle, conservée dans les événements :

```text
failed to apply OCI options: failed to mkdir "/sys/kernel/security":
mkdir /sys/kernel/security: read-only file system
```

Ce noyau n'expose pas securityfs. La compatibilité de version noyau seule ne permet
pas de le détecter. Le pod généré par l'opérateur demandait un hostPath absent ; le
runtime échouait avant le démarrage de Felix. Aucun remount de `/sys`, changement
de noyau ou ajout de répertoire dans WSL n'a été tenté.

Le patch [calico-securityfs.patch.json](../lab/kind/calico-securityfs.patch.json)
retire uniquement ce volume et son volumeMount. Les images restent en **3.33.1**,
le dataplane reste Iptables. Le mécanisme concerne la lecture optionnelle de l'état
kernel lockdown ; le noyau concerné n'expose précisément pas securityfs.

L'annotation `unsupported.operator.tigera.io/ignore=true` est limitée au DaemonSet
`calico-node`, pour éviter que l'opérateur réintroduise ce montage. L'opérateur
reste actif pour les autres composants, et le contrôleur Kubernetes du DaemonSet
continue à maintenir ses pods. En revanche, **les changements de configuration
opérateur visant ce DaemonSet et ses futures mises à jour ne sont plus réconciliés**.
C'est une exception de laboratoire, pas une configuration recommandée en production.

Lors d'une future maintenance, adopter une release opérateur/Calico contenant le
correctif amont, vérifier sa compatibilité et ses manifests, puis retirer
l'annotation pour rendre la gestion à l'opérateur. Ne pas la retirer maintenant :
la version actuelle rétablirait le montage bloquant.

Références : [défaut amont #13681](https://github.com/projectcalico/calico/issues/13681),
[correctif #14018](https://github.com/projectcalico/calico/pull/14018),
[partie opérateur 3.33 #5325](https://github.com/tigera/operator/pull/5325),
[versions/noyau Calico](https://docs.tigera.io/calico/latest/getting-started/kubernetes/requirements),
[champ failCgroupV1 Kubernetes 1.36](https://v1-36.docs.kubernetes.io/docs/reference/config-api/kubelet-config.v1beta1/).

## Rejouer le test de NetworkPolicy

```powershell
python scripts/test_kind_networkpolicy.py --kubeconfig .kind-lab/mobility-lab.kubeconfig
```

Le script refuse une API ou un contexte différent. Il crée un namespace à nom
aléatoire et marque son propriétaire, avec trois petits pods BusyBox 1.37.0 :
serveur cible, témoin et client. Les pods n'ont pas de token de service account,
fonctionnent non-root, avec filesystem read-only et limites CPU/mémoire.

Le test utilise de nouvelles connexions TCP, évite l'ambiguïté d'une connexion
préexistante et contrôle que le témoin reste accessible pendant le blocage. La
cible reste Ready : le refus ne peut pas être attribué à son crash. Après retrait
de la politique, trois accès successifs doivent réussir. Le namespace est supprimé
uniquement si son UID et son label de propriétaire correspondent à cette invocation.
Les états, événements et logs synthétiques sont sauvegardés avant nettoyage.

En cas d'échec de création/configuration du cluster, conserver le nœud grâce à
`--retain` et récupérer les diagnostics sans supprimer le cluster :

```powershell
& .\.tools\kind\0.33.0\kind.exe export logs .kind-lab/diagnostics/export --name mobility-lab
docker exec mobility-lab-control-plane journalctl -u kubelet --no-pager -n 200
docker exec mobility-lab-control-plane journalctl -u containerd --no-pager -n 200
```

Ne pas publier les diagnostics bruts sans revue. Aucun nettoyage global, suppression
de volume, reset Docker Desktop ou commande de changement du contexte global ne
fait partie de cette procédure.
