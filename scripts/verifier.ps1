# Verifie tout, dans cet ordre (T13) :
#   serveur    : lint, format, migrations manquantes, migrations, check, tests ;
#   contrat    : schema OpenAPI et types TypeScript a jour (T11) ;
#   navigateur : Node 26, lint, format, tests, construction.
# Derniere ligne : "Tout est vert", ou le nom de l'etape qui a echoue (code 1).
# N'installe rien. Meme suite que scripts/verifier.sh, que la CI execute.
# Compatible PowerShell 5.1 ; fichier sans accent (T16).

$racine = Split-Path -Parent $PSScriptRoot
$python = Join-Path $racine "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Pas d'environnement dans backend\.venv : suis README.md"
    exit 1
}
if (-not (Test-Path (Join-Path $racine "frontend\node_modules"))) {
    Write-Host "Pas de frontend\node_modules : suis README.md"
    exit 1
}

function Echec {
    param([string]$Nom)
    Write-Host ""
    Write-Host "ECHEC : $Nom"
    exit 1
}

# Lance la commande dans le dossier ; echoue si son code de sortie n'est pas 0.
function Etape {
    param([string]$Nom, [string]$Dossier, [string]$Commande, [string[]]$Arguments)
    Write-Host "== $Nom =="
    Push-Location (Join-Path $racine $Dossier)
    try {
        & $Commande @Arguments
        $code = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($code -ne 0) { Echec $Nom }
}

# Tailles des fichiers de contexte (.contexte-budgets) : une limite que rien ne controle finit depassee.
Etape "contexte : tailles" "." $python @("scripts/mesurer_contexte.py", ".")
# Aucun emoji dans les fichiers du depot, hors docs/ (ADR 0021).
Etape "aucun emoji" "." $python @("scripts/sans_emoji.py", ".")
Etape "serveur : lint" "backend" $python @("-m", "ruff", "check", ".")
Etape "serveur : format" "backend" $python @("-m", "ruff", "format", "--check", ".")
Etape "serveur : migrations manquantes" "backend" $python @("manage.py", "makemigrations", "--check", "--dry-run")
Etape "serveur : migrations" "backend" $python @("manage.py", "migrate", "--noinput")
Etape "serveur : verifications du cadre" "backend" $python @("manage.py", "check")
# Tests en parallele, un fichier par processus et une base par processus (ADR 0011).
Etape "serveur : tests" "backend" $python @("-m", "pytest", "-q", "-n", "auto", "--dist", "loadfile")

# Contrat d'API : regenere dans un dossier temporaire, compare aux fichiers commites.
$tmp = "node_modules/.tmp/contrat-api"
New-Item -ItemType Directory -Force (Join-Path $racine "frontend/$tmp") | Out-Null
Etape "contrat d'API : export du schema" "backend" $python @("manage.py", "export_openapi_schema", "--api", "config.api.api", "--indent", "2", "--output", "../frontend/$tmp/openapi.json")
Etape "contrat d'API : generation des types" "frontend" "npx.cmd" @("--no-install", "openapi-typescript", "$tmp/openapi.json", "-o", "$tmp/schema.d.ts", "--silent")
Write-Host "== contrat d'API : comparaison =="
foreach ($fichier in @("openapi.json", "schema.d.ts")) {
    $neuf = (Get-FileHash (Join-Path $racine "frontend/$tmp/$fichier")).Hash
    $commite = (Get-FileHash (Join-Path $racine "frontend/src/api/$fichier") -ErrorAction SilentlyContinue).Hash
    if ($neuf -ne $commite) {
        Write-Host "frontend/src/api/$fichier n'est plus a jour : lance 'npm run api' dans frontend/."
        Echec "contrat d'API"
    }
}

Write-Host "== navigateur : version de Node =="
$versionNode = (& node --version) -replace "^v", ""
if ($versionNode.Split(".")[0] -ne "26") {
    Write-Host "Node 26 attendu (ADR 0001), trouve $versionNode : voir README.md"
    Echec "navigateur : version de Node"
}
Etape "navigateur : lint" "frontend" "npm.cmd" @("run", "--silent", "lint")
Etape "navigateur : format" "frontend" "npm.cmd" @("run", "--silent", "format:check")
Etape "navigateur : tests" "frontend" "npm.cmd" @("run", "--silent", "test")
Etape "navigateur : construction" "frontend" "npm.cmd" @("run", "--silent", "build")

Write-Host ""
Write-Host "Tout est vert"
