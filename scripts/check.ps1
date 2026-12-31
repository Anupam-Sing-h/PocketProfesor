#requires -Version 7.3
param([switch]$AuditOnly)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$env:NEXT_TELEMETRY_DISABLED = '1'
$env:BACKEND_URL = 'http://127.0.0.1:8000'
$env:NEXT_PUBLIC_API_URL = '/api'
$env:SEEDED_DEMO = '0'
$root = Split-Path $PSScriptRoot
$locks = @("$root/backend/uv.lock", "$root/frontend/package-lock.json")
$before = (Get-FileHash $locks).Hash
foreach ($folder in 'frontend','backend') {
    if (Get-ChildItem "$root/$folder" -Force -Filter '.env*' -Exclude '*.example') {
        throw "Run checks in a clean checkout without local $folder environment files."
    }
}

Push-Location "$root/backend"
try {
    uv lock --check
    uv sync --frozen
    uv pip check
    if (!$AuditOnly) {
        uv run --frozen --offline ruff check app tests tools seeded.py ../scripts/dashboard.py ../scripts/check_hosted_staging.py ../scripts/test_check_hosted_staging.py ../scripts/phase6_pilot_report.py ../scripts/test_phase6_pilot_report.py
        uv run --frozen --offline pytest -q tests ../scripts/test_check_hosted_staging.py ../scripts/test_phase6_pilot_report.py
    }
    foreach ($groups in '--no-default-groups','--all-groups') {
        $export = New-TemporaryFile
        try {
            Write-Host "Auditing Python $groups"
            uv export --frozen $groups --format requirements-txt --output-file $export.FullName --quiet
            uv run --frozen --group audit pip-audit --strict --require-hashes --disable-pip --progress-spinner off -r $export.FullName
        } finally {
            Remove-Item -LiteralPath $export.FullName
        }
    }
} finally {
    Pop-Location
}

Push-Location "$root/frontend"
try {
    npm ci --no-audit --no-fund
    npm audit --omit=dev --audit-level=high
    npm audit --audit-level=high
    if (!$AuditOnly) {
        npm run lint
        npx --no-install tsc --noEmit
        npm test
        npm run build
        uv run --project ../backend --frozen --offline python ../scripts/dashboard.py
    }
} finally {
    Pop-Location
}
if (Compare-Object $before (Get-FileHash $locks).Hash) {
    throw 'An installation changed a lockfile.'
}
Write-Host 'Both lockfiles unchanged.'
