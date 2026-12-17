$Remote    = "peiran@fengheasia.com@10.0.2.28"
$Port      = 22
$RemoteDir = "/home/peiran/data/test/htmls"
$LocalDir  = "C:\Data\data\htmls"
$TeachRemoteDir = "/home/peiran/data/my-kiro-cli/mattpocock/teach"
$TeachLocalDir  = Join-Path $LocalDir "teach"

# server path -> local subdirectory, as the skills' download commands specify
function Get-LocalSubdir($rel) {
    switch -Wildcard ($rel) {
        'explain/*'        { return 'explain_summary' }
        'work-summary-*'   { return 'work_summary' }
        'design-summary-*' { return 'work_summary' }
        'note-summary-*'   { return 'note_summary' }
        default            { return 'other' }
    }
}

# list remote html files (files outside the skills' rules go to 'other'), download only the ones missing locally (existing local files, including pen marks, are never overwritten)
$files = & ssh -p $Port -o BatchMode=yes -o ConnectTimeout=10 $Remote "cd $RemoteDir && find . -type f -name '*.html'"
if ($LASTEXITCODE -ne 0) { exit 1 }
foreach ($f in $files) {
    $rel   = $f.Substring(2)
    $name  = Split-Path $rel -Leaf
    $sub   = Get-LocalSubdir $rel
    $local = Join-Path (Join-Path $LocalDir $sub) $name
    if (-not (Test-Path $local)) {
        New-Item -ItemType Directory -Force -Path (Split-Path $local) | Out-Null
        & scp -P $Port -o BatchMode=yes "${Remote}:${RemoteDir}/$rel" $local
    }
}

# teach workspaces: <topic>/{lessons,reference,assets}/** keep their relative paths because lessons link ./assets and each other.
# lessons/ and reference/ download only what is missing locally (pen marks stay); assets/ carry no marks and are always overwritten.
$teachFiles = & ssh -p $Port -o BatchMode=yes -o ConnectTimeout=10 $Remote "test -d $TeachRemoteDir || exit 0; cd $TeachRemoteDir && find . -type f \( -path './*/lessons/*' -o -path './*/reference/*' -o -path './*/assets/*' \)"
if ($LASTEXITCODE -ne 0) { exit 1 }
foreach ($f in $teachFiles) {
    $rel   = $f.Substring(2)
    $local = Join-Path $TeachLocalDir ($rel -replace '/', '\')
    if (($rel -match '^[^/]+/assets/') -or -not (Test-Path $local)) {
        New-Item -ItemType Directory -Force -Path (Split-Path $local) | Out-Null
        & scp -P $Port -o BatchMode=yes "${Remote}:${TeachRemoteDir}/$rel" $local
    }
}
