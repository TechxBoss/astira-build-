$ErrorActionPreference = "Stop"
$repository = "FatihMakes/Mark-LVIII"
$asset = "Astira-windows-x64.zip"
$release = "https://github.com/$repository/releases/latest/download"
$temp = Join-Path $env:TEMP ("astira-setup-" + [guid]::NewGuid().ToString("N"))
$installRoot = Join-Path $env:LOCALAPPDATA "Programs"
$installDir = Join-Path $installRoot "Astira"

try {
    New-Item -ItemType Directory -Path $temp -Force | Out-Null
    Write-Host "Downloading Astira for Windows..."
    Invoke-WebRequest -UseBasicParsing -Uri "$release/$asset" -OutFile (Join-Path $temp $asset)
    Invoke-WebRequest -UseBasicParsing -Uri "$release/SHA256SUMS" -OutFile (Join-Path $temp "SHA256SUMS")

    $sumLine = Get-Content -LiteralPath (Join-Path $temp "SHA256SUMS") |
        Where-Object { ($_ -split '\s+', 2)[1].TrimStart('*') -eq $asset } |
        Select-Object -First 1
    if (-not $sumLine) {
        throw "The release checksum for $asset is missing."
    }
    $expected = ($sumLine -split '\s+', 2)[0]
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $temp $asset)).Hash
    if ($actual -ne $expected) {
        throw "The downloaded package failed its SHA-256 check."
    }

    $staging = Join-Path $temp "unpacked"
    Expand-Archive -LiteralPath (Join-Path $temp $asset) -DestinationPath $staging
    $payload = Join-Path $staging "Astira"
    $executable = Join-Path $payload "Astira.exe"
    if (-not (Test-Path -LiteralPath $executable)) {
        throw "The download is missing Astira.exe."
    }

    New-Item -ItemType Directory -Path $installDir -Force | Out-Null
    Copy-Item -Path (Join-Path $payload "*") -Destination $installDir -Recurse -Force
    foreach ($folder in @("config", "memory", "plugins", "reports")) {
        New-Item -ItemType Directory -Path (Join-Path $installDir $folder) -Force | Out-Null
    }
    $config = Join-Path $installDir "config\api_keys.json"
    if (-not (Test-Path -LiteralPath $config)) {
        [System.IO.File]::WriteAllText($config, "{}`n", [System.Text.UTF8Encoding]::new($false))
    }

    Write-Host "Starting Astira..."
    Start-Process -FilePath (Join-Path $installDir "Astira.exe") -WorkingDirectory $installDir
    Write-Host "Astira is installed for your Windows account. No administrator access was needed."
}
catch {
    [Console]::Error.WriteLine("Astira setup failed: " + $_.Exception.Message)
    exit 1
}
finally {
    if (Test-Path -LiteralPath $temp) {
        Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
    }
}
