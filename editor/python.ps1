# Prefer Poetry, then a validated existing project venv. Never install packages.
function Invoke-EditorProcess {
    param([string]$Executable, [string]$Arguments)
    # Windows PowerShell 5.1 can turn native stderr + ErrorAction Stop into
    # a terminating error before LASTEXITCODE is read. Capture both streams
    # directly and use the process exit code, never the presence of stderr.
    $process=New-Object System.Diagnostics.Process
    $info=New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName=$Executable
    $info.Arguments=$Arguments
    $info.UseShellExecute=$false
    $info.CreateNoWindow=$true
    $info.RedirectStandardOutput=$true
    $info.RedirectStandardError=$true
    $info.StandardOutputEncoding=[System.Text.Encoding]::UTF8
    $info.StandardErrorEncoding=[System.Text.Encoding]::UTF8
    $info.EnvironmentVariables['PYTHONIOENCODING']='utf-8'
    $process.StartInfo=$info
    try {
        [void]$process.Start()
        # Drain concurrently so a full stderr pipe cannot deadlock stdout.
        $stdoutTask=$process.StandardOutput.ReadToEndAsync()
        $stderrTask=$process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(60000)) {
            $process.Kill()
            $process.WaitForExit()
            return @{ExitCode=-1; Stdout=''; Stderr='Runtime check timed out after 60 seconds.'}
        }
        return @{ExitCode=$process.ExitCode; Stdout=$stdoutTask.GetAwaiter().GetResult(); Stderr=$stderrTask.GetAwaiter().GetResult()}
    } catch {
        return @{ExitCode=-1; Stdout=''; Stderr=$_.Exception.Message}
    } finally {$process.Dispose()}
}

function Test-EditorPython {
    param([string]$Executable)
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        return @{Ready=$false; Detail='Python executable not found.'}
    }
    $result=Invoke-EditorProcess -Executable $Executable -Arguments ('"'+(Join-Path $PSScriptRoot 'runtime_check.py')+'"')
    return @{Ready=($result.ExitCode -eq 0); Detail=($result.Stdout+"`n"+$result.Stderr).Trim()}
}

function Get-EditorPython {
    $projectRoot=Split-Path $PSScriptRoot -Parent
    if ($env:EDITOR_PYTHON) {
        $check=Test-EditorPython $env:EDITOR_PYTHON
        if (-not $check.Ready) {throw "EDITOR_PYTHON is unusable: $($check.Detail)"}
        return $env:EDITOR_PYTHON
    }
    $candidates=@()
    $poetry=Join-Path $projectRoot '.tools/poetry/Scripts/poetry.exe'
    if (-not (Test-Path -LiteralPath $poetry)) {
        $command=Get-Command poetry -CommandType Application -ErrorAction SilentlyContinue
        $poetry=if ($command) {$command.Source} else {$null}
    }
    if ($poetry) {
        Push-Location $projectRoot
        try {
            $result=Invoke-EditorProcess -Executable $poetry -Arguments 'env info --executable'
            if ($result.ExitCode -eq 0 -and $result.Stdout.Trim()) {
                $candidates+=@{Path=$result.Stdout.Trim(); Source='Poetry'}
            }
        } catch {
            # A broken global Poetry must not block a usable project venv.
        } finally {Pop-Location}
    }
    foreach ($folder in @('.venv312','.venv')) {
        $candidates+=@{Path=(Join-Path $projectRoot "$folder/Scripts/python.exe"); Source=$folder}
    }
    $failures=@()
    foreach ($candidate in $candidates) {
        if (-not $candidate.Path -or -not (Test-Path -LiteralPath $candidate.Path -PathType Leaf)) {continue}
        $check=Test-EditorPython $candidate.Path
        if ($check.Ready) {
            if ($candidate.Source -ne 'Poetry') {
                Write-Warning "Using existing $($candidate.Source) environment. No packages were changed."
            }
            return $candidate.Path
        }
        $failures+="$($candidate.Source): $($check.Detail)"
    }
    throw ("No usable editor environment. Run poetry env use 3.12 and poetry install, or set EDITOR_PYTHON to an installed Python 3.12 environment. See POETRY.md.`n"+($failures -join "`n"))
}
