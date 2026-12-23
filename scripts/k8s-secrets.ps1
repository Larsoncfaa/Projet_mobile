Set-Location (Join-Path $PSScriptRoot "..")
$v = @{}
foreach ($ligne in Get-Content .env -Encoding UTF8) {
    if ($ligne -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
        $v[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'")
    }
}
foreach ($cle in "POSTGRES_USER","POSTGRES_PASSWORD","MINIO_ROOT_USER","MINIO_ROOT_PASSWORD") {
    if (-not $v[$cle]) { Write-Host "Valeur manquante dans .env : $cle"; exit 1 }
}
function Verifier { if ($LASTEXITCODE -ne 0) { Write-Host "ECHEC, voir l'erreur ci-dessus"; exit 1 } }

kubectl apply -f k8s/00-namespace.yaml; Verifier
kubectl -n mobility delete secret db-secret minio-root minio-app --ignore-not-found; Verifier
kubectl -n mobility delete configmap db-init --ignore-not-found; Verifier
kubectl -n mobility create secret generic db-secret "--from-literal=POSTGRES_USER=$($v.POSTGRES_USER)" "--from-literal=POSTGRES_PASSWORD=$($v.POSTGRES_PASSWORD)"; Verifier
kubectl -n mobility create secret generic minio-root "--from-literal=MINIO_ROOT_USER=$($v.MINIO_ROOT_USER)" "--from-literal=MINIO_ROOT_PASSWORD=$($v.MINIO_ROOT_PASSWORD)"; Verifier
kubectl -n mobility create secret generic minio-app "--from-literal=MINIO_ACCESS_KEY=$($v.MINIO_ROOT_USER)" "--from-literal=MINIO_SECRET_KEY=$($v.MINIO_ROOT_PASSWORD)"; Verifier
kubectl -n mobility create configmap db-init "--from-file=10-init.sql=role1-mobilite/sql/init.sql"; Verifier
Write-Host "Secrets et ConfigMap crees"
