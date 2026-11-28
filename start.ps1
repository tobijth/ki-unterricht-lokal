# Windows: Installation und Laufzeit bleiben in diesem Programmordner.
$ErrorActionPreference = "Stop"
try {
    Set-Location -LiteralPath $PSScriptRoot
    # Windows begrenzt Pfade oft auf 260 Zeichen; die Laufzeit legt tiefe Ordner an.
    if ($PSScriptRoot.Length -gt 80) {
        Write-Warning "Der Programmordner liegt sehr tief ($($PSScriptRoot.Length) Zeichen). Falls die Einrichtung fehlschlaegt, den Ordner z. B. nach C:\KI-Werkstatt verschieben."
    }
    $env:KI_PROJECT_ROOT = $PSScriptRoot
    $env:UV_CACHE_DIR = Join-Path $PSScriptRoot ".uv-cache"
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $PSScriptRoot ".python"
    $env:UV_PYTHON_BIN_DIR = Join-Path $PSScriptRoot ".tools"
    $env:UV_PYTHON_INSTALL_BIN = "false"
    $env:UV_PYTHON_INSTALL_REGISTRY = "false"
    $env:UV_PYTHON_NO_REGISTRY = "true"
    $env:UV_PYTHON_PREFERENCE = "only-managed"
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $PSScriptRoot ".venv"
    $localUv = Join-Path $PSScriptRoot ".tools\uv.exe"
    if (Test-Path -LiteralPath $localUv) {
        $runtimeUv = $localUv
    } elseif (Get-Command uv -ErrorAction SilentlyContinue) {
        $runtimeUv = (Get-Command uv).Source
    } else {
        # uv direkt von GitHub laden und gegen die festgelegte Pruefsumme pruefen.
        # Die x64-Fassung laeuft auch auf Windows-ARM-Geraeten (Emulation).
        $uvVersion = "0.11.24"
        $uvSha256 = "af9573a2e36f7020b18ec5fdde20117aae74bbad3f4acb3dc3fc03319f1aa083"
        $tools = Join-Path $PSScriptRoot ".tools"
        New-Item -ItemType Directory -Force -Path $tools | Out-Null
        $archive = Join-Path $tools "uv-download.zip"
        $url = "https://github.com/astral-sh/uv/releases/download/$uvVersion/uv-x86_64-pc-windows-msvc.zip"
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        # Ohne Fortschrittsanzeige ist Invoke-WebRequest in Windows PowerShell deutlich schneller.
        $ProgressPreference = "SilentlyContinue"
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $archive
        $actual = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
        if ($actual -ne $uvSha256) {
            Remove-Item -LiteralPath $archive -Force
            throw "Der uv-Download ist beschaedigt oder veraendert (Pruefsumme stimmt nicht)."
        }
        Expand-Archive -LiteralPath $archive -DestinationPath $tools -Force
        Remove-Item -LiteralPath $archive -Force
        $runtimeUv = $localUv
    }
    $venv = Join-Path $PSScriptRoot ".venv"
    $python = Join-Path $PSScriptRoot ".python"
    if (-not (Test-Path -LiteralPath $venv) -or -not (Test-Path -LiteralPath $python)) {
        Write-Host "Erster Start: Python und Pakete werden in diesen Ordner geladen (etwa 2 GB)."
        Write-Host "Das dauert je nach Internetverbindung einige Minuten. Bitte warten."
    }
    Write-Host "KI-Werkstatt wird gestartet ..."
    & $runtimeUv run --locked --no-dev --project $PSScriptRoot python -m ki_local @args
    exit $LASTEXITCODE
} catch {
    Write-Error "KI-Werkstatt konnte nicht gestartet werden: $_" -ErrorAction Continue
    exit 1
}
