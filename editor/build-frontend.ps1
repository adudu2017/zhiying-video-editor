$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath 'node_modules/vite/bin/vite.js')) {throw 'Frontend dependencies are missing. Run npm ci first.'}
    & node node_modules/typescript/bin/tsc -p editor/frontend/tsconfig.json
    if ($LASTEXITCODE -ne 0) {throw 'Frontend type check failed.'}
    & node node_modules/vite/bin/vite.js build --config editor/frontend/vite.config.ts
    if ($LASTEXITCODE -ne 0) {throw 'Frontend build failed.'}
} finally {Pop-Location}
