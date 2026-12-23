param([switch]$CpuOnly, [switch]$OcrCpuOnly)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$taskProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$taskTools = Join-Path $taskProjectRoot '.cache\tools'
New-Item -ItemType Directory -Path $taskTools -Force | Out-Null
$taskUv = Join-Path $taskTools 'uv.exe'
if (-not (Test-Path -LiteralPath $taskUv)) {
    $taskMetadata = Invoke-RestMethod -Uri 'https://pypi.org/pypi/uv/0.9.24/json'
    $taskWheel = $taskMetadata.urls | Where-Object { $_.filename -eq 'uv-0.9.24-py3-none-win_amd64.whl' } | Select-Object -First 1
    if (-not $taskWheel) { throw 'Pinned Windows uv wheel not found.' }
    $taskWheelPath = Join-Path $taskTools $taskWheel.filename
    Invoke-WebRequest -UseBasicParsing -Uri $taskWheel.url -OutFile $taskWheelPath -TimeoutSec 120
    if ((Get-FileHash -LiteralPath $taskWheelPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $taskWheel.digests.sha256) { throw 'uv wheel checksum mismatch.' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $taskArchive = [IO.Compression.ZipFile]::OpenRead($taskWheelPath)
    try {
        $taskEntry = $taskArchive.Entries | Where-Object { $_.FullName -match '(^|/)uv\.exe$' } | Select-Object -First 1
        if (-not $taskEntry) { throw 'uv executable missing from official wheel.' }
        [IO.Compression.ZipFileExtensions]::ExtractToFile($taskEntry, $taskUv, $false)
    } finally { $taskArchive.Dispose() }
}
$env:UV_PYTHON_INSTALL_DIR = Join-Path $taskProjectRoot '.cache\python'
$env:UV_PYTHON_BIN_DIR = Join-Path $taskProjectRoot '.cache\bin'
$env:UV_CACHE_DIR = Join-Path $taskProjectRoot '.cache\uv'
$env:UV_NO_PROGRESS = '1'
$env:UV_HTTP_TIMEOUT = '180'
& $taskUv python install 3.11.14 --native-tls --quiet
if ($LASTEXITCODE -ne 0) { throw 'Installing isolated Python failed.' }
$taskVenv = Join-Path $taskProjectRoot '.venv-b'
$taskPython = Join-Path $taskVenv 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) {
    & $taskUv venv --python 3.11.14 --seed $taskVenv --native-tls --quiet
    if ($LASTEXITCODE -ne 0) { throw 'Creating the project environment failed.' }
}
& $taskPython -c "import sys; assert sys.version_info[:2] == (3, 11), 'Use a separate Python 3.11 environment.'"
if ($LASTEXITCODE -ne 0) { throw 'Existing .venv-b is not Python 3.11; it has not been replaced.' }
if ($CpuOnly) {
    & $taskUv pip install --python $taskPython 'torch==2.6.0' 'torchvision==0.21.0' --native-tls --quiet
} else {
    & $taskUv pip install --python $taskPython 'https://download.pytorch.org/whl/cu118/torch-2.6.0%2Bcu118-cp311-cp311-win_amd64.whl' 'torchvision==0.21.0' --index-url 'https://download.pytorch.org/whl/cu118' --native-tls --quiet
}
if ($LASTEXITCODE -ne 0) { throw 'Installing PyTorch failed.' }
if ($CpuOnly -or $OcrCpuOnly) {
    & $taskUv pip install --python $taskPython 'paddlepaddle==3.3.1' --native-tls --quiet
} else {
    & $taskUv pip install --python $taskPython 'paddlepaddle-gpu==3.2.2' --index 'https://www.paddlepaddle.org.cn/packages/stable/cu118/' --native-tls --quiet
}
if ($LASTEXITCODE -ne 0) { throw 'Installing PaddlePaddle failed.' }
& $taskUv pip install --python $taskPython -r (Join-Path $taskProjectRoot 'requirements\training.txt') --native-tls --quiet
if ($LASTEXITCODE -ne 0) { throw 'Installing runtime dependencies failed.' }
Write-Output 'B runtime installed. Next: prepare_assets.ps1 and python -m receipt_b envcheck --probe'
