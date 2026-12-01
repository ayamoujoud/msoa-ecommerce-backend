# Enregistre tous les microservices dans le Service Registry de la gateway.
# À lancer quand la gateway tourne (le registry est en mémoire : relancer après chaque redémarrage de la gateway).
$gateway = "http://127.0.0.1:8080"

$services = [ordered]@{
    "auth-service"      = "http://localhost:8081"
    "catalog-service"   = "http://localhost:8082"
    "inventory-service" = "http://localhost:8083"
    "orders-service"    = "http://localhost:8084"
    "payments-service"  = "http://localhost:8085"
    "shipping-service"  = "http://localhost:8086"
}

foreach ($name in $services.Keys) {
    $body = @{ name = $name; address = $services[$name] } | ConvertTo-Json
    $r = Invoke-RestMethod -Method Post -Uri "$gateway/registry/register" -ContentType "application/json" -Body $body
    Write-Host $r.message
}

Write-Host "`nServices enregistrés :"
Invoke-RestMethod "$gateway/registry/services" | ConvertTo-Json