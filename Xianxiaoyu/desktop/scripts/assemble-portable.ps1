param([Parameter(Mandatory)][string]$Worker,[Parameter(Mandatory)][string]$OutputRoot,[Parameter(Mandatory)][string]$BuildPython,[Parameter(Mandatory)][string]$Version)
$ErrorActionPreference='Stop'
$workerPath=(Resolve-Path -LiteralPath $Worker).Path
$dest=[IO.Path]::GetFullPath($OutputRoot)
if((Test-Path -LiteralPath $dest) -or (Test-Path -LiteralPath "$dest.zip")){throw 'Specify a new empty destination path.'}
if(!(Test-Path -LiteralPath (Join-Path $workerPath '_internal/python312.dll'))){throw 'Expected a CPython 3.12 onedir worker'}
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    New-Item -ItemType Directory -Path "$dest/desktop/scripts" -Force | Out-Null
    node scripts/portable-renderer.mjs $dest
    if($LASTEXITCODE){throw 'Renderer build failed'}
    Copy-Item -LiteralPath 'node_modules/electron/dist' -Destination "$dest/runtime" -Recurse
    Copy-Item -LiteralPath $workerPath -Destination "$dest/desktop/worker" -Recurse
    Copy-Item -LiteralPath 'scripts/offline.cjs' -Destination "$dest/desktop/scripts/"
    Copy-Item -LiteralPath 'scripts/portable-readme.md' -Destination "$dest/README.md"
    & $BuildPython scripts/portable-notices.py $dest
    if($LASTEXITCODE){throw 'License collection failed'}
    $cmd=(Get-Content scripts/portable-start.cmd -Raw) -replace '\r?\n',([Environment]::NewLine)
    Set-Content -LiteralPath "$dest/Start.cmd" -Value $cmd -NoNewline -Encoding ascii
    & $BuildPython scripts/portable-manifest.py $dest $Version
    if($LASTEXITCODE){throw 'Manifest or content check failed'}
    $blocked=Get-ChildItem -LiteralPath $dest -Recurse -Force -File | Where-Object { $_.Name -match '^\.env|\.sqlite|\.db$|\.jsonl$|\.key$|\.pfx$|^cookies?$' }
    if($blocked){throw 'Unexpected data files in staging directory'}
    tar.exe -a -cf "$dest.zip" -C $dest Start.cmd README.md BUILD.json THIRD-PARTY.txt SHA256SUMS.txt runtime desktop licenses
    if($LASTEXITCODE){throw 'ZIP creation failed'}
} finally { Pop-Location }
