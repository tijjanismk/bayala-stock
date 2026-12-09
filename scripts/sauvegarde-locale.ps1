# Sauvegarde quotidienne de Bayala Stock sous Windows PowerShell 5.1.
[CmdletBinding(DefaultParameterSetName = "Installation")]
param(
    [Parameter(Mandatory, ParameterSetName = "Installation")]
    [string]$Destination,
    [Parameter(ParameterSetName = "Installation")]
    [ValidatePattern('^([01][0-9]|2[0-3]):[0-5][0-9]$')]
    [string]$Heure = "18:00",
    [Parameter(ParameterSetName = "Installation")]
    [string]$BinPostgres,
    [Parameter(Mandatory, ParameterSetName = "Execution")]
    [switch]$Executer
)

$ErrorActionPreference = "Stop"
$racine = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $racine "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"
$etat = Join-Path $env:LOCALAPPDATA "BayalaStock"
$configuration = Join-Path $etat "sauvegarde.clixml"
$journal = Join-Path $etat "sauvegarde.log"
$variables = @("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD", "DOSSIER_IMPORTS")
$nomTache = "Bayala Stock - Sauvegarde quotidienne"

function Lancer-Sauvegarde([string]$Dossier, [string]$Bin) {
    $arguments = @("manage.py", "sauvegardes", "creer", $Dossier)
    if ($Bin) {
        $arguments += @("--bin-postgres", $Bin)
    }
    Push-Location $backend
    try {
        $archive = & $python @arguments 2>> $journal
        if ($LASTEXITCODE -ne 0) {
            throw "La sauvegarde a echoue (code $LASTEXITCODE). Consultez $journal."
        }
        Add-Content -LiteralPath $journal -Encoding Unicode -Value "$(Get-Date -Format o) OK $archive"
        Write-Output $archive
    } finally {
        Pop-Location
    }
}

New-Item -ItemType Directory -Path $etat -Force | Out-Null
try {
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw "Creez d'abord l'environnement Python de Bayala Stock. Voir README.md."
    }
    if ($Executer) {
        $reglages = Import-Clixml -LiteralPath $configuration
        $precedents = @{}
        try {
            foreach ($cle in $variables) {
                $nom = "BAYALA_$cle"
                $precedents[$nom] = [Environment]::GetEnvironmentVariable($nom, "Process")
                $valeur = $reglages.Environnement[$nom]
                if ($valeur -is [Security.SecureString]) {
                    $valeur = [Net.NetworkCredential]::new("", $valeur).Password
                }
                [Environment]::SetEnvironmentVariable($nom, $valeur, "Process")
            }
            Lancer-Sauvegarde $reglages.Destination $reglages.BinPostgres
        } finally {
            foreach ($nom in $precedents.Keys) {
                [Environment]::SetEnvironmentVariable($nom, $precedents[$nom], "Process")
            }
        }
        return
    }

    $dossier = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Destination)
    $bin = if ($BinPostgres) { (Resolve-Path -LiteralPath $BinPostgres).ProviderPath }
    $environnement = @{}
    foreach ($cle in $variables) {
        $nom = "BAYALA_$cle"
        $valeur = [Environment]::GetEnvironmentVariable($nom, "Process")
        if ($cle -eq "DB_PASSWORD" -and $valeur) {
            $valeur = ConvertTo-SecureString -String $valeur -AsPlainText -Force
        }
        $environnement[$nom] = $valeur
    }

    Lancer-Sauvegarde $dossier $bin
    $reglages = @{ Destination = $dossier; BinPostgres = $bin; Environnement = $environnement }
    $temporaire = Join-Path $etat ([Guid]::NewGuid().ToString() + ".clixml")
    try {
        $reglages | Export-Clixml -LiteralPath $temporaire
        if (Test-Path -LiteralPath $configuration) {
            [IO.File]::Replace($temporaire, $configuration, [NullString]::Value)
        } else {
            [IO.File]::Move($temporaire, $configuration)
        }
    } finally {
        if (Test-Path -LiteralPath $temporaire) {
            Remove-Item -LiteralPath $temporaire
        }
    }

    $session = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $powershell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
    $arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -File "{0}" -Executer' -f $PSCommandPath
    $action = New-ScheduledTaskAction -Execute $powershell -Argument $arguments -WorkingDirectory $racine
    $horaire = [DateTime]::ParseExact($Heure, "HH:mm", [Globalization.CultureInfo]::InvariantCulture)
    $declencheur = New-ScheduledTaskTrigger -Daily -At $horaire
    $compte = New-ScheduledTaskPrincipal -UserId $session -LogonType Interactive -RunLevel Limited
    $options = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $nomTache -Action $action -Trigger $declencheur `
        -Principal $compte -Settings $options -Force | Out-Null
    Write-Output "Sauvegarde quotidienne a $Heure pour $session. Journal : $journal"
} catch {
    Add-Content -LiteralPath $journal -Encoding Unicode -Value "$(Get-Date -Format o) ECHEC $_"
    throw
}
