# Shared helpers for TS800X workflow status files.

function Initialize-Ts800xConsoleEncoding {
    try {
        chcp 65001 > $null
        [Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
        [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
        $global:OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    } catch { }
}

function Resolve-Ts800xProjectRoot {
    param(
        [string]$ProjectRoot,
        [string]$Uvprojx,
        [string]$HexFile
    )

    if ($ProjectRoot) {
        return (Resolve-Path -LiteralPath $ProjectRoot).Path
    }

    $start = $null
    if ($Uvprojx) {
        $start = Split-Path -Parent (Resolve-Path -LiteralPath $Uvprojx).Path
    } elseif ($HexFile) {
        $start = Split-Path -Parent (Resolve-Path -LiteralPath $HexFile).Path
    } else {
        $start = (Get-Location).Path
    }

    $dir = Get-Item -LiteralPath $start
    while ($dir) {
        if (Test-Path -LiteralPath (Join-Path $dir.FullName "APP")) {
            return $dir.FullName
        }
        if (Test-Path -LiteralPath (Join-Path $dir.FullName ".git")) {
            return $dir.FullName
        }
        $dir = $dir.Parent
    }

    return (Resolve-Path -LiteralPath $start).Path
}

function Resolve-Ts800xUvprojx {
    param(
        [string]$ProjectRoot,
        [string]$Uvprojx
    )

    if ($Uvprojx) {
        return (Resolve-Path -LiteralPath $Uvprojx).Path
    }

    $candidates = @()
    $appMdk = Join-Path $ProjectRoot "APP\mdk"
    if (Test-Path -LiteralPath $appMdk) {
        $candidates += Get-ChildItem -LiteralPath $appMdk -Filter "*.uvprojx" -ErrorAction SilentlyContinue
    }
    $candidates += Get-ChildItem -LiteralPath $ProjectRoot -Recurse -Filter "*.uvprojx" -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -notmatch "\\ts800x_sdk\\" }

    $unique = $candidates | Sort-Object FullName -Unique
    if ($unique.Count -eq 0) {
        throw "No .uvprojx found under $ProjectRoot"
    }
    if ($unique.Count -gt 1) {
        throw "Multiple .uvprojx files found. Pass -Uvprojx explicitly."
    }
    return $unique[0].FullName
}

function Get-Ts800xStatePath {
    param(
        [string]$ProjectRoot,
        [string]$StateFile
    )

    if ($StateFile) {
        return $StateFile
    }
    return (Join-Path $ProjectRoot "context\module_status.json")
}

function New-Ts800xStateObject {
    param([string]$ProjectRoot)

    return [ordered]@{
        schema_version = 2
        generated_at = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss")
        project_root = $ProjectRoot
        active_module = ""
        modules = [pscustomobject][ordered]@{}
        final_check = [ordered]@{}
    }
}

function Update-Ts800xStateSchema {
    param($State)

    if ($null -eq $State.modules) {
        $State | Add-Member -NotePropertyName modules -NotePropertyValue ([pscustomobject][ordered]@{}) -Force
    } elseif ($State.modules -is [System.Collections.IDictionary]) {
        $convertedModules = [pscustomobject][ordered]@{}
        foreach ($key in $State.modules.Keys) {
            $convertedModules | Add-Member -NotePropertyName ([string]$key) -NotePropertyValue $State.modules[$key]
        }
        $State.modules = $convertedModules
    }
    foreach ($moduleProperty in $State.modules.PSObject.Properties) {
        $entry = $moduleProperty.Value
        if ($null -eq $entry.PSObject.Properties["code_quality"]) {
            $legacyValue = if ($null -ne $entry.PSObject.Properties["simplify"]) {
                $entry.simplify
            } else {
                [ordered]@{ status = "pending"; timestamp = ""; evidence = "" }
            }
            $entry | Add-Member -NotePropertyName code_quality -NotePropertyValue $legacyValue
        }
        if ($null -eq $entry.PSObject.Properties["build_after_code_quality"]) {
            $legacyValue = if ($null -ne $entry.PSObject.Properties["build_after_simplify"]) {
                $entry.build_after_simplify
            } else {
                [ordered]@{ status = "pending"; timestamp = ""; evidence = "" }
            }
            $entry | Add-Member -NotePropertyName build_after_code_quality -NotePropertyValue $legacyValue
        }
        $entry.PSObject.Properties.Remove("simplify")
        $entry.PSObject.Properties.Remove("build_after_simplify")
    }
    $State.schema_version = 2
    return $State
}

function Read-Ts800xState {
    param(
        [string]$ProjectRoot,
        [string]$StateFile
    )

    $path = Get-Ts800xStatePath -ProjectRoot $ProjectRoot -StateFile $StateFile
    if (-not (Test-Path -LiteralPath $path)) {
        return New-Ts800xStateObject -ProjectRoot $ProjectRoot
    }

    $json = Get-Content -Raw -LiteralPath $path -Encoding UTF8
    if (-not $json.Trim()) {
        return New-Ts800xStateObject -ProjectRoot $ProjectRoot
    }

    $state = $json | ConvertFrom-Json
    return Update-Ts800xStateSchema -State $state
}

function Save-Ts800xState {
    param(
        $State,
        [string]$ProjectRoot,
        [string]$StateFile
    )

    $path = Get-Ts800xStatePath -ProjectRoot $ProjectRoot -StateFile $StateFile
    $dir = Split-Path -Parent $path
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    $State.generated_at = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss")
    $State | ConvertTo-Json -Depth 20 | Out-File -LiteralPath $path -Encoding UTF8
    return $path
}

function Ensure-Ts800xModuleState {
    param(
        $State,
        [string]$Module,
        [string[]]$SourceFiles
    )

    if (-not $Module) {
        throw "Module name is required."
    }

    if ($null -eq $State.modules) {
        $State | Add-Member -NotePropertyName modules -NotePropertyValue ([pscustomobject][ordered]@{})
    }

    $modules = $State.modules
    if ($null -eq $modules.PSObject.Properties[$Module]) {
        $moduleState = [pscustomobject][ordered]@{
            module = $Module
            source_files = @()
            build_initial = [ordered]@{ status = "pending"; timestamp = ""; evidence = "" }
            code_quality = [ordered]@{ status = "pending"; timestamp = ""; evidence = "" }
            build_after_code_quality = [ordered]@{ status = "pending"; timestamp = ""; evidence = "" }
            dependency = [ordered]@{ status = "pending"; timestamp = ""; evidence = "" }
            flash = [ordered]@{ status = "pending"; timestamp = ""; evidence = "" }
            hardware_verify = [ordered]@{ status = "pending"; timestamp = ""; evidence = "" }
        }
        $modules | Add-Member -NotePropertyName $Module -NotePropertyValue $moduleState
    }

    $entry = $modules.$Module
    if ($SourceFiles -and $SourceFiles.Count -gt 0) {
        $entry.source_files = @($SourceFiles | Where-Object { $_ } | Sort-Object -Unique)
    }
    $State.active_module = $Module
    return $entry
}

function Set-Ts800xStepStatus {
    param(
        $Entry,
        [string]$Step,
        [string]$Status,
        [string]$Evidence
    )

    if ($null -eq $Entry.PSObject.Properties[$Step]) {
        $Entry | Add-Member -NotePropertyName $Step -NotePropertyValue ([ordered]@{})
    }
    $Entry.$Step.status = $Status
    $Entry.$Step.timestamp = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss")
    $Entry.$Step.evidence = $Evidence
}

# Evidence binding. A whole-project fingerprint is deliberately conservative.
# Generated outputs and ordinary documentation do not invalidate source evidence.
function Get-Ts800xEvidenceSnapshot {
    param([string]$ProjectRoot, [string]$Uvprojx, [string]$Chip = "",
        [string]$SdkVersion = "", [string]$ToolchainIdentity = "",
        [string[]]$ExternalInput = @())
    $rootPath = [IO.Path]::GetFullPath($ProjectRoot).TrimEnd('\','/')
    $project = (Resolve-Path -LiteralPath $Uvprojx).Path
    $xml = [xml](Get-Content -LiteralPath $project -Raw -Encoding UTF8)
    $projectDir = Split-Path -Parent $project
    $outputNode = $xml.SelectSingleNode('//OutputDirectory')
    $outputPath = if ($outputNode -and $outputNode.InnerText) {
        if ([IO.Path]::IsPathRooted($outputNode.InnerText)) { [IO.Path]::GetFullPath($outputNode.InnerText) } else { [IO.Path]::GetFullPath((Join-Path $projectDir $outputNode.InnerText)) }
    } else { [IO.Path]::GetFullPath((Join-Path $projectDir 'obj')) }
    $rows = New-Object 'System.Collections.Generic.List[string]'
    $excluded = @('.git','reports','logs','context','__pycache__','.pytest_cache','.claude-plugin','node_modules')
    $ignoredExt = @('.md','.rst','.pdf','.docx','.png','.jpg','.jpeg','.gif','.log',
        '.axf','.map','.dep','.o','.obj','.d','.crf','.htm','.html','.lst',
        '.uvoptx','.uvguix','.pyc','.pdb')
    $stack = New-Object 'System.Collections.Generic.Stack[string]'
    $stack.Push($rootPath)
    $complete = $true
    while ($stack.Count -gt 0) {
        $folder = $stack.Pop()
        foreach ($item in Get-ChildItem -LiteralPath $folder -Force -ErrorAction Stop) {
            if ($item.PSIsContainer) {
                if ($excluded -contains $item.Name -or $item.FullName -eq $outputPath) { continue }
                if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                    $complete = $false
                    continue
                }
                $stack.Push($item.FullName)
            } else {
                if ($ignoredExt -contains $item.Extension -or $item.Name -in @('.git','.gitignore')) { continue }
                if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { $complete = $false }
                # BIN and HEX may be inputs, except the actual build output directory.
                $rel = $item.FullName.Substring($rootPath.Length).TrimStart('\','/')
                $rows.Add("$rel|$((Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash)")
            }
        }
    }
    $targets = @($xml.SelectNodes('//Targets/Target'))
    $target = ""
    if ($targets.Count -eq 1) {
        $targetNode = $targets[0].SelectSingleNode('TargetName')
        if ($targetNode) { $target = $targetNode.InnerText }
    } else { $complete = $false }
    $projectDir = Split-Path -Parent $project
    $prefix = $rootPath + [IO.Path]::DirectorySeparatorChar
    $external = @($ExternalInput | Where-Object { $_ } | ForEach-Object {
        (Resolve-Path -LiteralPath $_).Path
    })
    foreach ($node in $xml.SelectNodes('//FilePath|//IncludePath|//ScatterFile')) {
        foreach ($part in ($node.InnerText -split ';')) {
            $part = $part.Trim()
            if (!$part) { continue }
            if ($part -match '[%$]') { $complete = $false; continue }
            try {
                $p = if ([IO.Path]::IsPathRooted($part)) {
                    [IO.Path]::GetFullPath($part)
                } else { [IO.Path]::GetFullPath((Join-Path $projectDir $part)) }
                $relative = if ($p.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) { $p.Substring($prefix.Length) } else { '' }
                $insideIgnored = @($relative -split '[\\/]' | Where-Object { $excluded -contains $_ }).Count -gt 0
                if (!$relative -or $insideIgnored -or $p -eq $outputPath -or $p.StartsWith($outputPath.TrimEnd('\','/')+'\',[StringComparison]::OrdinalIgnoreCase)) {
                    if ($p -eq $rootPath) { continue }

                    $covered = @($external | Where-Object {
                        $p -eq $_ -or $p.StartsWith($_.TrimEnd('\','/') + '\',[StringComparison]::OrdinalIgnoreCase)
                    }).Count -gt 0
                    if (!$covered) { $complete = $false }
                }
            } catch { $complete = $false }
        }
    }
    foreach ($path in $external) {
        $entry = Get-Item -LiteralPath $path
        if ($entry.PSIsContainer) {
            foreach ($f in Get-ChildItem -LiteralPath $path -Recurse -File -Force -ErrorAction Stop) {
                $rows.Add("external:$($f.FullName)|$((Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash)")
            }
        } else { $rows.Add("external:$path|$((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash)") }
    }
    $rows.Add("project:$project|$((Get-FileHash -LiteralPath $project -Algorithm SHA256).Hash)")
    $rows.Add("chip:$Chip|sdk:$SdkVersion|target:$target|toolchain:$ToolchainIdentity")
    if ($Chip -notin @('TS8001','TS8100') -or $SdkVersion -notmatch '^(1\.\d+(\.\d+)?|2\.0\.\d+)$' -or !$ToolchainIdentity -or !$target) {
        $complete = $false
    }
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes((($rows | Sort-Object) -join [Environment]::NewLine))
        $fingerprint = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','')
    } finally { $sha.Dispose() }
    return [pscustomobject]@{ fingerprint = $fingerprint; complete = $complete;
        chip = $Chip; sdk_version = $SdkVersion; target = $target; toolchain = $ToolchainIdentity }
}

function Set-Ts800xEvidenceBinding {
    param($Step, $Snapshot, [string]$ArtifactHash = "", [string]$ReportHash = "",
        [string]$DeviceId = "", [string]$Conditions = "", [string]$ScopeHash = "", [string]$BuildHash = "")
    foreach ($pair in @{
        fingerprint = $Snapshot.fingerprint; binding_complete = [bool]$Snapshot.complete
        firmware_sha256 = $ArtifactHash; report_sha256 = $ReportHash
        device_id = $DeviceId; conditions = $Conditions; scope_hash = $ScopeHash; build_artifacts_sha256 = $BuildHash
    }.GetEnumerator()) {
        if ($Step -is [System.Collections.IDictionary]) { $Step[$pair.Key] = $pair.Value }
        else { $Step | Add-Member -NotePropertyName $pair.Key -NotePropertyValue $pair.Value -Force }
    }
}

function Test-Ts800xEvidenceBinding {
    param($Step, $Snapshot, [string]$ArtifactHash = "", [string]$ReportHash = "", [string]$ScopeHash = "", [string]$BuildHash = "")
    if (!$Step -or !$Snapshot.complete -or !$Step.binding_complete -or
        $Step.fingerprint -ne $Snapshot.fingerprint) { return $false }
    if ($ArtifactHash -and $Step.firmware_sha256 -ne $ArtifactHash) { return $false }
    if ($ReportHash -and $Step.report_sha256 -ne $ReportHash) { return $false }
    if ($ScopeHash -and $Step.scope_hash -ne $ScopeHash) { return $false }
    if ($BuildHash -and $Step.build_artifacts_sha256 -ne $BuildHash) { return $false }
    return $true
}
