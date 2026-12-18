param([string]$LocalDir = "C:\Data\data\htmls\teach")

$Remote    = "peiran@fengheasia.com@10.0.2.28"
$Port      = 22
$RemoteDir = "/home/peiran/data/my-kiro-cli/mattpocock/teach"

# one-way upload of exported answer files: <topic>/homework/*.json -> the same path on the server.
# A file is uploaded when the server lacks it or the local copy is newer; nothing on the server is ever deleted.
$uploaded = 0
$skipped  = 0

if (-not (Test-Path $LocalDir)) {
    Write-Host "Nothing to upload: $LocalDir does not exist"
    exit 0
}

foreach ($topic in Get-ChildItem -Directory $LocalDir) {
    $hw = Join-Path $topic.FullName 'homework'
    if (-not (Test-Path $hw)) { continue }
    $files = @(Get-ChildItem -File -Filter '*.json' $hw)
    if ($files.Count -eq 0) { continue }
    if ($topic.Name.Contains("'")) {
        Write-Host "Topic name contains a single quote: $($topic.Name)"
        exit 1
    }

    $remoteHw = "$RemoteDir/$($topic.Name)/homework"
    $listing = & ssh -p $Port -o BatchMode=yes -o ConnectTimeout=10 $Remote "mkdir -p '$remoteHw' && cd '$remoteHw' && find . -maxdepth 1 -type f -name '*.json' -printf '%f\t%T@\n'"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "ssh failed for topic $($topic.Name)"
        exit 1
    }
    $remoteTimes = @{}
    foreach ($line in $listing) {
        $parts = $line -split "`t"
        if ($parts.Count -eq 2) {
            $remoteTimes[$parts[0]] = [math]::Floor([double]::Parse($parts[1], [Globalization.CultureInfo]::InvariantCulture))
        }
    }

    foreach ($f in $files) {
        $localTime = ([DateTimeOffset]$f.LastWriteTimeUtc).ToUnixTimeSeconds()
        if ($remoteTimes.ContainsKey($f.Name) -and $localTime -le $remoteTimes[$f.Name]) {
            $skipped++
            continue
        }
        & scp -P $Port -o BatchMode=yes $f.FullName "${Remote}:${remoteHw}/$($f.Name)"
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Upload failed: $($topic.Name)/$($f.Name)"
            exit 1
        }
        Write-Host "Uploaded: $($topic.Name)/$($f.Name)"
        $uploaded++
    }
}

Write-Host "Uploaded $uploaded file(s), skipped $skipped"
