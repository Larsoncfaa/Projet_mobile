$u = kubectl -n mobility exec postgres-0 -- printenv POSTGRES_USER
$sql = 'SELECT (SELECT count(*) FROM mobility.clean_trips), (SELECT count(*) FROM blue.hourly_indicators), (SELECT count(*) FROM mobility.forecasts)'
function Compter {
  $r = kubectl -n mobility exec postgres-0 -- psql -U $u -d mobility -tAc $sql
  if ($LASTEXITCODE -ne 0) { Write-Host "ECHEC du comptage"; exit 1 }
  return "$r"
}
function Get-PodUid { kubectl -n mobility get pod postgres-0 -o "jsonpath={.metadata.uid}" }

$avant = Compter
Write-Host "AVANT (trajets|agregats|previsions) : $avant"
Write-Host "UID avant : $(Get-PodUid)"

kubectl -n mobility delete pod postgres-0
kubectl -n mobility rollout status statefulset/postgres --timeout=180s
if ($LASTEXITCODE -ne 0) { Write-Host "PostgreSQL n'est pas revenu"; exit 1 }

$apres = Compter
Write-Host "UID apres : $(Get-PodUid)"
Write-Host "APRES : $apres"
if ($avant -eq $apres) { Write-Host "OK : aucune donnee perdue" } else { Write-Host "ECHEC : les nombres different" }
