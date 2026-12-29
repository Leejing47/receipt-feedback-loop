param(
    [Parameter(Mandatory = $true)][string]$Python,
    [Parameter(Mandatory = $true)][string[]]$PythonArguments,
    [string]$RuntimeRoot = 'D:\receipt-feedback-loop-runtime'
)

$ErrorActionPreference = 'Stop'
$runtimePath = [System.IO.Path]::GetFullPath($RuntimeRoot)
if (-not $runtimePath.StartsWith('D:\', [System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'This launcher requires an absolute runtime directory on D:.'
}
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Python executable does not exist: $Python"
}

# Process-local settings: do not alter user/machine environment or active jobs.
$settings = @{
    TEMP = 'tmp'; TMP = 'tmp'; PIP_CACHE_DIR = 'cache\pip';
    UV_CACHE_DIR = 'cache\uv'; CUDA_CACHE_PATH = 'cache\cuda';
    PADDLE_HOME = 'cache\paddle'; PADDLEOCR_HOME = 'cache\paddleocr';
    PADDLE_PDX_CACHE_HOME = 'cache\paddlex'; TORCH_HOME = 'cache\torch';
    HF_HOME = 'cache\huggingface'; HF_HUB_CACHE = 'cache\huggingface\hub';
    MODELSCOPE_CACHE = 'cache\modelscope'; XDG_CACHE_HOME = 'cache';
    MPLCONFIGDIR = 'cache\matplotlib'
}
foreach ($name in $settings.Keys) {
    $directory = Join-Path $runtimePath $settings[$name]
    $null = [System.IO.Directory]::CreateDirectory($directory)
    [Environment]::SetEnvironmentVariable($name, $directory, 'Process')
}
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONFAULTHANDLER = '1'
$env:OMP_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
& $Python @PythonArguments
exit $LASTEXITCODE
