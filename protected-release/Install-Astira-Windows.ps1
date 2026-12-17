$ErrorActionPreference = "Stop"
$repository = "techxboss/astira"
$asset = "Astira-windows-x64.zip"
$release = "https://github.com/$repository/releases/latest/download"
$temp = Join-Path $env:TEMP ("astira-setup-" + [guid]::NewGuid().ToString("N"))
$installRoot = Join-Path $env:LOCALAPPDATA "Programs"
$installDir = Join-Path $installRoot "Astira"

function Expand-AstiraPackage {
    param(
        [string]$ArchivePath,
        [string]$DestinationRoot
    )

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::OpenRead($ArchivePath)
    try {
        $entries = @($archive.Entries)
        if ($entries.Count -eq 0) {
            throw "The Windows package archive is empty."
        }

        $totalBytes = 0L
        foreach ($entry in $entries) {
            if (-not $entry.FullName.StartsWith("Astira/", [StringComparison]::Ordinal)) {
                throw "The Windows package contains an unexpected path."
            }
            $totalBytes += $entry.Length
        }
        if ($totalBytes -le 0) {
            throw "The Windows package has no files to install."
        }

        $root = [System.IO.Path]::GetFullPath($DestinationRoot)
        $rootPrefix = $root.TrimEnd([char[]]@('\', '/')) +
            [System.IO.Path]::DirectorySeparatorChar
        [System.IO.Directory]::CreateDirectory($root) | Out-Null
        $writtenBytes = 0L
        $lastPercent = -1

        foreach ($entry in $entries) {
            $relativePath = $entry.FullName.Substring("Astira/".Length)
            if (-not $relativePath) {
                continue
            }

            $relativePath = $relativePath.Replace(
                '/', [System.IO.Path]::DirectorySeparatorChar)
            $destination = [System.IO.Path]::GetFullPath(
                [System.IO.Path]::Combine($root, $relativePath))
            if (-not $destination.StartsWith(
                    $rootPrefix, [StringComparison]::OrdinalIgnoreCase)) {
                throw "The Windows package contains an unsafe path."
            }

            if ($entry.FullName.EndsWith("/", [StringComparison]::Ordinal)) {
                [System.IO.Directory]::CreateDirectory($destination) | Out-Null
                continue
            }

            $parent = [System.IO.Path]::GetDirectoryName($destination)
            [System.IO.Directory]::CreateDirectory($parent) | Out-Null
            $sourceStream = $entry.Open()
            try {
                $targetStream = [System.IO.File]::Open(
                    $destination,
                    [System.IO.FileMode]::Create,
                    [System.IO.FileAccess]::Write,
                    [System.IO.FileShare]::None)
                try {
                    $sourceStream.CopyTo($targetStream, 1048576)
                }
                finally {
                    $targetStream.Dispose()
                }
            }
            finally {
                $sourceStream.Dispose()
            }

            $writtenBytes += $entry.Length
            $percent = [int][Math]::Floor(100.0 * $writtenBytes / $totalBytes)
            if ($percent -ne $lastPercent) {
                $overallPercent = 65 + [int][Math]::Floor($percent * 0.33)
                $status = "Unpacking: {0}% ({1:N0} / {2:N0} MB)" -f `
                    $percent, ($writtenBytes / 1MB), ($totalBytes / 1MB)
                Write-Progress -Activity "Installing Astira" `
                    -Status $status -PercentComplete $overallPercent
                $lastPercent = $percent
            }
        }
    }
    finally {
        $archive.Dispose()
    }
}

try {
    New-Item -ItemType Directory -Path $temp -Force | Out-Null
    $archivePath = Join-Path $temp $asset
    Write-Host "Downloading Astira for Windows (curl shows download percentage)..."
    $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
    if ($curl) {
        & $curl.Source --fail --location --progress-bar --output $archivePath "$release/$asset"
        if ($LASTEXITCODE -ne 0) {
            throw "The Windows package download failed (curl exit code $LASTEXITCODE)."
        }
    }
    else {
        Write-Host "curl.exe was not found; using PowerShell's download method."
        Invoke-WebRequest -UseBasicParsing -Uri "$release/$asset" -OutFile $archivePath
    }
    Invoke-WebRequest -UseBasicParsing -Uri "$release/SHA256SUMS" -OutFile (Join-Path $temp "SHA256SUMS")

    $sumLine = Get-Content -LiteralPath (Join-Path $temp "SHA256SUMS") |
        Where-Object { ($_ -split '\s+', 2)[1].TrimStart('*') -eq $asset } |
        Select-Object -First 1
    if (-not $sumLine) {
        throw "The release checksum for $asset is missing."
    }
    $expected = ($sumLine -split '\s+', 2)[0]
    Write-Progress -Activity "Installing Astira" -Status "Verifying package checksum" -PercentComplete 65
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $archivePath).Hash
    if ($actual -ne $expected) {
        throw "The downloaded package failed its SHA-256 check."
    }

    Write-Progress -Activity "Installing Astira" -Status "Unpacking verified files" -PercentComplete 65
    Expand-AstiraPackage -ArchivePath $archivePath -DestinationRoot $installDir
    if (-not (Test-Path -LiteralPath (Join-Path $installDir "Astira.exe"))) {
        throw "The verified package did not install Astira.exe."
    }

    Write-Progress -Activity "Installing Astira" -Status "Preparing user folders" -PercentComplete 98
    foreach ($folder in @("config", "memory", "plugins", "reports")) {
        New-Item -ItemType Directory -Path (Join-Path $installDir $folder) -Force | Out-Null
    }
    $config = Join-Path $installDir "config\api_keys.json"
    if (-not (Test-Path -LiteralPath $config)) {
        [System.IO.File]::WriteAllText($config, "{}`n", [System.Text.UTF8Encoding]::new($false))
    }

    Write-Host "Starting Astira..."
    $process = Start-Process -FilePath (Join-Path $installDir "Astira.exe") `
        -WorkingDirectory $installDir -PassThru
    if (-not $process) {
        throw "Windows did not start Astira.exe."
    }
    Write-Progress -Activity "Installing Astira" -Completed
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
