$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$taskProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$taskWeights = Join-Path $taskProjectRoot 'weights'
$taskThirdParty = Join-Path $taskProjectRoot 'third_party'
New-Item -ItemType Directory -Path $taskWeights, $taskThirdParty -Force | Out-Null
$taskSourcePath = Join-Path $taskThirdParty 'PaddleOCR'
$taskExpectedCommit = 'b03f46425e8ff4442b268ce449e3eef758146cd4'
if (-not (Test-Path -LiteralPath (Join-Path $taskSourcePath '.git'))) {
    git clone --depth 1 --filter=blob:none --sparse --branch v3.7.0 'https://github.com/PaddlePaddle/PaddleOCR.git' $taskSourcePath
    if ($LASTEXITCODE -ne 0) { throw 'Cloning the pinned PaddleOCR source failed.' }
    git -C $taskSourcePath sparse-checkout set configs/rec/PP-OCRv4 ppocr tools
    if ($LASTEXITCODE -ne 0) { throw 'Preparing the sparse source checkout failed.' }
}
$taskActualCommit = git -C $taskSourcePath rev-parse HEAD
if ($taskActualCommit -ne $taskExpectedCommit) { throw 'PaddleOCR source commit differs from the frozen version.' }
$taskAssets = @(
    @{ file = 'yolo11n.pt'; url = 'https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt' },
    @{ file = 'en_PP-OCRv4_mobile_rec_pretrained.pdparams'; url = 'https://paddle-model-ecology.bj.bcebos.com/paddlex/official_pretrained_model/en_PP-OCRv4_mobile_rec_pretrained.pdparams' }
)
$taskManifestPath = Join-Path $taskWeights 'pretrained-manifest.json'
$taskOldManifest = if (Test-Path -LiteralPath $taskManifestPath) { Get-Content -LiteralPath $taskManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
$taskRecords = @()
foreach ($taskAsset in $taskAssets) {
    $taskDestination = Join-Path $taskWeights $taskAsset.file
    if (-not (Test-Path -LiteralPath $taskDestination)) {
        $taskPartial = $taskDestination + '.download'
        Invoke-WebRequest -UseBasicParsing -Uri $taskAsset.url -OutFile $taskPartial -TimeoutSec 120
        Move-Item -LiteralPath $taskPartial -Destination $taskDestination
    }
    $taskDigest = (Get-FileHash -LiteralPath $taskDestination -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($taskOldManifest) {
        $taskOldRecord = $taskOldManifest.assets | Where-Object { $_.file -eq $taskAsset.file } | Select-Object -First 1
        if ($taskOldRecord -and $taskOldRecord.sha256 -ne $taskDigest) { throw ('An existing pretrained weight changed: ' + $taskAsset.file) }
    }
    $taskRecords += [pscustomobject]@{ file = $taskAsset.file; source_url = $taskAsset.url; sha256 = $taskDigest; bytes = (Get-Item -LiteralPath $taskDestination).Length }
}
$taskManifest = [pscustomobject]@{ prepared_at = [DateTime]::UtcNow.ToString('o'); ocr_source_commit = $taskActualCommit; assets = $taskRecords; status = 'PRETRAINED_INITIAL_WEIGHTS_ONLY_NOT_FINE_TUNED' }
$taskManifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $taskManifestPath -Encoding UTF8
$taskManifest | ConvertTo-Json -Depth 5
