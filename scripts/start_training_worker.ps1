param(
    [Parameter(Mandatory = $true)][string]$LaunchManifest
)

$ErrorActionPreference = 'Stop'
$trainingManifest = Get-Content -LiteralPath $LaunchManifest -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($requiredFile in @($trainingManifest.python, $trainingManifest.worker_script)) {
    if (-not (Test-Path -LiteralPath $requiredFile -PathType Leaf)) {
        throw "Required training executable/script is missing: $requiredFile"
    }
}
foreach ($newFile in @($trainingManifest.stdout, $trainingManifest.stderr, $trainingManifest.process_record)) {
    if (Test-Path -LiteralPath $newFile) {
        throw "Refusing to overwrite an existing training log/launch record: $newFile"
    }
    $null = [System.IO.Directory]::CreateDirectory([System.IO.Path]::GetDirectoryName($newFile))
}
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$trainingProcess = Start-Process -FilePath $trainingManifest.python `
    -ArgumentList $trainingManifest.argument_line -WorkingDirectory $trainingManifest.cwd `
    -WindowStyle Hidden -RedirectStandardOutput $trainingManifest.stdout `
    -RedirectStandardError $trainingManifest.stderr -PassThru
$launchRecord = [ordered]@{
    pid = $trainingProcess.Id
    launched_at_utc = [DateTime]::UtcNow.ToString('o')
    worker_script = $trainingManifest.worker_script
    stdout = $trainingManifest.stdout
    stderr = $trainingManifest.stderr
    status_file = $trainingManifest.status_file
    window_style = 'Hidden'
}
$launchRecord | ConvertTo-Json | Set-Content -LiteralPath $trainingManifest.process_record -Encoding UTF8
$launchRecord | ConvertTo-Json
