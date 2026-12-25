# Diagnostic du redémarrage Grafana 13.4.1

## Cause établie avant correction

La base persistante existante contient une datasource Prometheus dans
l'organisation 1, id 1, nom `Prometheus`, UID `PBFA97CFB590B2093`.
Le premier provisioning sans UID a généré cet UID. La modification ultérieure a
imposé `mobility-prometheus` sous le même nom. Aucun `deleteDatasources` ni `prune`
n'était présent dans l'ancien fichier ; il n'y a ni doublon de fichiers ni erreur
d'URL dans ces configurations. L'intégrité SQLite de la copie est `ok`.

Un Grafana 13.4.1 isolé, avec une copie de cette base sur un volume temporaire,
reproduit le crash, code de sortie 1. La ligne de debug immédiatement antérieure
à l'erreur est :

```text
updating datasource from configuration name=Prometheus uid=mobility-prometheus
Datasource provisioning error: data source not found
```

Le code Grafana recherche d'abord par nom, puis effectue la mise à jour avec
l'UID fourni. Cet UID ne correspond pas à la ligne existante. Ce n'est pas une
indisponibilité de Prometheus ou Alertmanager : l'échec précède les contrôles HTTP.

Sources : [provisioner 13.4.1](https://github.com/grafana/grafana/blob/v13.4.1/pkg/services/provisioning/datasources/datasources.go),
[mise à jour des sources](https://github.com/grafana/grafana/blob/v13.4.1/pkg/services/datasources/service/datasource.go#L460).

## Correction

`compose.yaml` utilise désormais `monitoring/grafana/runtime/`. Les UID ne sont
plus imposés : Grafana conserve ceux d'une source existante et en génère à la
création d'une source neuve. `orgId: 1`, `prune: false`, `deleteDatasources: []`.
Les trois dashboards utilisent la variable datasource cachée `DS_PROMETHEUS`,
filtrée sur le nom exact, dans les panneaux et les autres variables de requête.
Aucune référence figée à un UID propre à une installation.

Les fichiers montés par le conteneur existant sont volontairement restés inchangés
pour ne pas appliquer la correction pendant son redémarrage automatique. La
bascule de chemin prendra effet uniquement lors de l'activation par l'opérateur.
Aucune suppression de datasource ni modification SQL de la base originale.

## Vérifications

Le résultat exploitable automatiquement est `grafana-startup.json`.
Le test `scripts/test_grafana_startup.py --snapshot <copie locale>` exécute :

- deux démarrages réels sur volume neuf ;
- deux démarrages réels sur copie cohérente de la base persistante ;
- deux démarrages réels avec UID Prometheus préexistant arbitraire ;
- vérification de `/api/health` (base ok, version 13.4.1), des UID stables et des
  trois dashboards (`meta.provisioned=true`, dossier Mobility Pipeline) ;
- contrôle de toutes les références datasource et de leur variable de résolution ;
- requêtes HTTP via les proxies Grafana vers Prometheus et Alertmanager ;
- livraison effective d'une alerte temporaire de Prometheus à Alertmanager sur
  le réseau de test, sans injection dans les services existants.

Sur les services existants, lecture seule : un Alertmanager découvert à
`http://alertmanager:9093/api/v2/alerts`, quatre notifications envoyées, zéro erreur
au moment du contrôle ; `HighRejectionRate` présent dans `/api/v2/alerts`.
Les deux configurations réseau sont donc fonctionnelles ; aucune correction de
Prometheus ou d'Alertmanager n'était nécessaire.

Les ports des tests sont limités à localhost et les instances ne sont reliées
qu'à leur réseau dédié. Les conteneurs et volumes de test sont supprimés après
validation. Aucun service existant n'est redémarré ; Grafana original reste en
attente de l'activation décrite dans `../grafana/README.md`.
