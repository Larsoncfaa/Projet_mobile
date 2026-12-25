# Provisioning Grafana

La source utilisée par `compose.yaml` est `observability/` :

- `observability/provisioning/datasources/prometheus.yml` définit Prometheus,
  Alertmanager et Loki par `(orgId, name)`, sans UID forcé ;
- `observability/provisioning/dashboards/mobility.yml` provisionne automatiquement
  les quatre dashboards Qualité, Airflow, Infrastructure et Journaux ;
- les variables datasource `DS_PROMETHEUS` et `DS_LOKI` résolvent l'UID réel à partir
  du nom exact de la source. Les autres variables et panneaux les réutilisent.

`prune: false`, `deleteDatasources: []` : aucune suppression/recréation de source.
Une installation neuve génère ses UID, une installation existante les conserve.
La correction de l'incident d'UID est documentée dans
[le diagnostic initial](../validation/grafana-startup.md).

Les anciens répertoires `runtime/`, `provisioning/` et `dashboards/` sont historiques.
Ils ne sont pas modifiés ni retirés : le conteneur actuel peut encore les monter.
La bascule vers observability ne se produit qu'à l'activation par l'opérateur.

Voir [Loki et Alloy](../LOGGING.md) pour les commandes complètes d'activation.
Pour activer uniquement la configuration Grafana, après disponibilité de Loki :

```powershell
docker compose config -q
docker compose up -d --no-deps --force-recreate grafana
docker compose logs --tail 100 grafana
Invoke-RestMethod http://localhost:3000/api/health
```

Le test réel `python scripts/test_grafana_startup.py` utilise des ressources
éphémères, teste deux démarrages sur la même base, les quatre dashboards et les
proxies vers Prometheus, Alertmanager et Loki. L'option `--snapshot <copie SQLite>`
ajoute la base existante copiée et un UID arbitraire, chacun testé deux fois.
Le rapport actuel est `../validation/grafana-logging-startup.json` ; l'ancien
`grafana-startup.json` reste le résultat historique de la correction précédente.
