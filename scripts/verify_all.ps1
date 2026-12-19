param(
    [string]$PythonExe = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")

Write-Host "==> 1. Python syntax & unit tests" -ForegroundColor Cyan
if (-not $PythonExe) {
    $Python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $Python -or $Python.Source -like "*WindowsApps*") {
        throw "Python 3.12+ not found on PATH. Pass -PythonExe <path-to-python.exe>."
    }
    $PythonExe = $Python.Source
}

Push-Location (Join-Path $RepoRoot "services/parser-fastapi")
& $PythonExe -m compileall -q app tests
& $PythonExe -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Python tests failed." }
Pop-Location

Write-Host "==> 2. PHP syntax lint & PHPUnit" -ForegroundColor Cyan
$ApiDir = Join-Path $RepoRoot "services/api-laravel"
Get-ChildItem -Path $ApiDir -Recurse -Filter "*.php" | Where-Object { $_.FullName -notmatch "\\vendor\\" } | ForEach-Object {
    php -l $_.FullName | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "PHP lint failed: $($_.FullName)" }
}
$PhpUnit = Join-Path $ApiDir "vendor/bin/phpunit.bat"
if (Test-Path $PhpUnit) {
    Push-Location $ApiDir
    & $PhpUnit
    if ($LASTEXITCODE -ne 0) { throw "PHPUnit failed." }
    Pop-Location
} else {
    Write-Host "INFO: vendor/bin/phpunit not installed locally; run 'composer install' inside services/api-laravel." -ForegroundColor Yellow
}

Write-Host "==> 3. Docker Compose validation" -ForegroundColor Cyan
$env:DB_PASSWORD = [Guid]::NewGuid().ToString("N")
$KeyBytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($KeyBytes)
$env:APP_KEY = "base64:" + [Convert]::ToBase64String($KeyBytes)
$env:INTERNAL_API_KEY = [Guid]::NewGuid().ToString("N") + [Guid]::NewGuid().ToString("N")
Push-Location $RepoRoot
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw "docker compose config failed." }
Pop-Location
Remove-Item Env:DB_PASSWORD, Env:APP_KEY, Env:INTERNAL_API_KEY -ErrorAction SilentlyContinue

Write-Host "==> 4. Secret & hygiene leak scan" -ForegroundColor Cyan
& $PythonExe (Join-Path $RepoRoot "scripts/leak_scan.py") --strict
if ($LASTEXITCODE -ne 0) { throw "Leak scan failed." }

Write-Host "==> ALL LOCAL CHECKS PASSED" -ForegroundColor Green
