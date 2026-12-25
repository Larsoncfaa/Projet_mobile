# Lecture des rapports

`inventory.json` et `summary.json` font autorité pour la dernière campagne. La
synthèse lisible est `SUMMARY.md`. Les éventuels autres rapports d'images d'une
campagne antérieure (par exemple HAProxy, prototype remplacé par le proxy filtrant)
restent historiques et ne sont pas comptés dans la synthèse actuelle.

Rapports image : occurrences par paquet/advisory et versions corrigées lorsque
connues. `secrets.*` ne contient aucune valeur ou snippet. `misconfigurations.*`
vient de Trivy ; `compose-checks.*` est un complément distinct. `database.json`
donne les dates de la base de vulnérabilités utilisée. `remote-availability.json`
distingue la base Airflow disponible du tag MinIO Swarm introuvable.

Le scan de l'image déployée identifiée par
`sha256:e5318009b9948faf932a5eaff1a1a972e682471187907910dbaee42bc69ab10f`
reste bloqué : le daemon répond `No such image` à l'export de cette image, bien
que le conteneur existant utilise encore son filesystem. Le tag déclaré actuel
`registry.local:5000/mobility-dashboard:1.0.0` a été analysé, mais il ne prouve pas
l'état de cette ancienne image déployée. Aucun remplacement/redémarrage de ce
conteneur n'a été effectué pour contourner ce problème.

Le tag Swarm `quay.io/minio/minio:RELEASE.2025-02-07T23-21-09Z` est introuvable.
Il appartient au déploiement Swarm préexistant, resté inchangé. L'image MinIO
Compose `netvark/minio:20260213` a été analysée normalement.

La politique future CI ne passe pas : scans incomplets, vulnérabilités corrigibles
élevées/critiques et mauvaises configurations bloquantes. Aucun ignore global.
Les mesures proposées se trouvent dans `../README.md` ; leur application aux
images/services des autres membres reste sous la responsabilité des propriétaires.
