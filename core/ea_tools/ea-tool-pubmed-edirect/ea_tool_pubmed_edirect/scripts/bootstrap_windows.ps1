# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

# Official NCBI EDirect runs on Unix shells; on Windows it runs through Git
# Bash's MSYS runtime. Locate Git Bash, run the shared official installer
# script, verify the generated .cmd launchers and persist the launcher folder
# on the user PATH so the host PATH refresh can find every EDirect command.

$ErrorActionPreference = 'Stop'

$roots = New-Object System.Collections.Generic.List[string]
if ($env:ProgramFiles) { $roots.Add($env:ProgramFiles) }
if (${env:ProgramFiles(x86)}) { $roots.Add(${env:ProgramFiles(x86)}) }
if ($env:LOCALAPPDATA) { $roots.Add((Join-Path $env:LOCALAPPDATA 'Programs')) }
$git = Get-Command git.exe -ErrorAction SilentlyContinue
if ($git) {
    $gitRoot = Split-Path (Split-Path $git.Source -Parent) -Parent
    if ($gitRoot) { $roots.Add($gitRoot) }
}

$bash = ''
foreach ($root in $roots) {
    foreach ($rel in @('Git\bin\bash.exe', 'Git\usr\bin\bash.exe')) {
        $candidate = Join-Path $root $rel
        if (Test-Path -LiteralPath $candidate) {
            $bash = $candidate
            break
        }
    }
    if ($bash) { break }
}

if (-not $bash) {
    throw 'PubMed EDirect on Windows requires Git for Windows (Git Bash). Install Git from https://git-scm.com/download/win, then retry.'
}

$installer = Join-Path $PSScriptRoot 'bootstrap.sh'
& $bash $installer
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$base = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $env:USERPROFILE 'AppData\Local' }
$binDir = Join-Path $base 'Programs\edirect\bin'
if (-not (Test-Path -LiteralPath (Join-Path $binDir 'esearch.cmd'))) {
    throw 'EDirect bootstrap finished without creating esearch.cmd'
}

$current = [Environment]::GetEnvironmentVariable('Path', 'User')
$trimmed = $binDir.TrimEnd('\')
$entries = @($current -split ';' | Where-Object { $_ })
$present = $false
foreach ($entry in $entries) {
    if ($entry.TrimEnd('\') -ieq $trimmed) {
        $present = $true
        break
    }
}
if (-not $present) {
    $next = if ($current) { $current.TrimEnd(';') + ';' + $binDir } else { $binDir }
    [Environment]::SetEnvironmentVariable('Path', $next, 'User')
}
