# Default deployment is the lightweight portal, not a LAN compute server.
param([int]$Port=5177)
& "$PSScriptRoot/start-web.ps1" -Port $Port -SkipFrontendBuild
exit $LASTEXITCODE
