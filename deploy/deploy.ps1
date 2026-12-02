<#
.SYNOPSIS
  Deploy the OpsPilot API to Azure Container Apps from the image built by GitHub Actions.

.DESCRIPTION
  The image is built and published to GitHub Container Registry by .github/workflows/ci.yml
  (Azure for Students does not allow cloud builds with ACR Tasks, and no local Docker is needed).

  1. Deploys the container with LLM_BACKEND=heuristic (starts without any secret).
  2. Stores the Anthropic key and a generated API key as Container App secrets.
  3. Switches the app to LLM_BACKEND=anthropic and runs a smoke test.

  Run from the project root:   .\deploy\deploy.ps1
  Different region:            .\deploy\deploy.ps1 -Location swedencentral
#>
param(
    [string]$ResourceGroup = "rg-opspilot",
    [string]$Location = "polandcentral",
    [string]$AppName = "opspilot-api",
    [string]$Image = "ghcr.io/mychal003/opspilot:latest"
)
$ErrorActionPreference = "Stop"

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }

# --- Anthropic key from .env (never printed) --------------------------------------------
$envLine = Get-Content .env -ErrorAction Stop | Where-Object { $_ -match '^ANTHROPIC_API_KEY=' }
$anthropicKey = ($envLine -replace '^ANTHROPIC_API_KEY=', '').Trim()
if (-not $anthropicKey) { throw "ANTHROPIC_API_KEY not found in .env" }

# Random secrets from a cryptographic RNG (Get-Random is not suitable for keys).
function New-Secret {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    -join ($bytes | ForEach-Object { $_.ToString("x2") })
}
# API key: the Logic App sends it in the X-API-Key header.
# Meraki secret: paste it into Meraki Dashboard -> Alerts -> Webhooks -> Shared secret.
# Both endpoints reject requests (503) while their secret is not set, so none stays open.
$apiKey = New-Secret
$merakiSecret = New-Secret

Step "Checking Azure CLI login"
az account show --query "{subscription:name, user:user.name}" -o table
if ($LASTEXITCODE -ne 0) { throw "Run 'az login' first." }

Step "Registering resource providers (first run only, may take a few minutes)"
foreach ($ns in "Microsoft.App", "Microsoft.OperationalInsights") {
    az provider register --namespace $ns --wait | Out-Null
}
az extension add --name containerapp --upgrade --only-show-errors | Out-Null

Step "Deploying $Image (3-5 minutes on the first run)"
az containerapp up `
    --name $AppName `
    --resource-group $ResourceGroup `
    --location $Location `
    --image $Image `
    --ingress external `
    --target-port 8000 `
    --env-vars LLM_BACKEND=heuristic RETRIEVER=bm25
if ($LASTEXITCODE -ne 0) { throw "Deployment failed (see the error above)." }

Step "Storing secrets and switching to Claude"
az containerapp secret set -n $AppName -g $ResourceGroup `
    --secrets "anthropic-key=$anthropicKey" "api-key=$apiKey" "meraki-secret=$merakiSecret" `
    --only-show-errors | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Setting secrets failed." }
az containerapp update -n $AppName -g $ResourceGroup `
    --set-env-vars "LLM_BACKEND=anthropic" "ANTHROPIC_API_KEY=secretref:anthropic-key" `
                   "OPSPILOT_API_KEY=secretref:api-key" "MERAKI_SHARED_SECRET=secretref:meraki-secret" `
    --only-show-errors | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Updating environment variables failed." }

$fqdn = az containerapp show -n $AppName -g $ResourceGroup --query properties.configuration.ingress.fqdn -o tsv
$url = "https://$fqdn"

Step "Smoke test (waiting up to 3 minutes for the new revision)"
$healthy = $false
for ($i = 0; $i -lt 18 -and -not $healthy; $i++) {
    Start-Sleep -Seconds 10
    try { $healthy = (Invoke-RestMethod "$url/health" -TimeoutSec 20).status -eq "ok" } catch { }
}
if (-not $healthy) { throw "API did not become healthy. Check: az containerapp logs show -n $AppName -g $ResourceGroup" }

$body = Get-Content logicapp\sample-request.json -Raw
$result = Invoke-RestMethod -Method Post -Uri "$url/triage" -ContentType "application/json" `
    -Headers @{ "X-API-Key" = $apiKey } -Body $body -TimeoutSec 60
$result | Select-Object ticket_id, category, priority, action, action_reason | Format-List

Write-Host "`nDONE" -ForegroundColor Green
Write-Host "API URL : $url"
Write-Host "Docs    : $url/docs"
Write-Host "API key : $apiKey   <- save it (password manager); the Logic App needs it"
Write-Host "Meraki  : $merakiSecret   <- shared secret for the Meraki Dashboard webhook"
Write-Host "Note: every run of this script generates NEW keys - update the Logic App and Meraki."
