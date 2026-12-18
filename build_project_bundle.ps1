$ErrorActionPreference = 'Stop'

$root = (Get-Location).Path
$output = Join-Path $root 'PROJECT_BUNDLE.md'
$excludedDirectories = @('.git', 'node_modules', '__pycache__')
$receiptDirectory = Join-Path $root 'data\receipts_fabric'
$tick = [char]96

function Get-RelativePath([string]$path) {
    return $path.Substring($root.Length + 1).Replace('\', '/')
}

function Get-CodeFence([string]$path) {
    switch ([IO.Path]::GetExtension($path).ToLowerInvariant()) {
        '.py' { return 'python' }
        '.go' { return 'go' }
        '.ps1' { return 'powershell' }
        '.sh' { return 'bash' }
        '.json' { return 'json' }
        '.csv' { return 'csv' }
        '.md' { return 'markdown' }
        '.txt' { return 'text' }
        default { return 'text' }
    }
}

function Add-FileSection([Text.StringBuilder]$builder, [IO.FileInfo]$file) {
    $relativePath = Get-RelativePath $file.FullName
    $language = Get-CodeFence $relativePath
    [void]$builder.AppendLine("### $tick$relativePath$tick")
    [void]$builder.AppendLine()
    [void]$builder.AppendLine("- Size: $($file.Length) bytes")
    [void]$builder.AppendLine()
    [void]$builder.AppendLine(('````' + $language))
    [void]$builder.Append([IO.File]::ReadAllText($file.FullName))
    if (-not $builder.ToString().EndsWith("`n")) { [void]$builder.AppendLine() }
    [void]$builder.AppendLine('````')
    [void]$builder.AppendLine()
}

$files = Get-ChildItem -Path $root -Recurse -File | Where-Object {
    $relative = Get-RelativePath $_.FullName
    $_.FullName -ne $output -and
    ($excludedDirectories | ForEach-Object { $relative -notmatch "(^|/)$_(/|$)" } | Where-Object { $_ }).Count -eq $excludedDirectories.Count -and
    $relative -notlike 'data/receipts_fabric/*'
} | Sort-Object { Get-RelativePath $_.FullName }

$receipts = if (Test-Path $receiptDirectory) { Get-ChildItem $receiptDirectory -File | Sort-Object Name } else { @() }
$builder = [Text.StringBuilder]::new()
$generatedAt = Get-Date -Format 'yyyy-MM-dd HH:mm:ss K'

[void]$builder.AppendLine('# BlockRelief-Fabric Project Bundle')
[void]$builder.AppendLine()
[void]$builder.AppendLine("> Generated: $generatedAt")
[void]$builder.AppendLine()
[void]$builder.AppendLine('This file is a shareable snapshot of the project structure and text-based project files. It is intended to let a reviewer understand the complete application without opening the original folder.')
[void]$builder.AppendLine()
[void]$builder.AppendLine('## Contents')
[void]$builder.AppendLine()
[void]$builder.AppendLine("- Included complete files: **$($files.Count)**")
[void]$builder.AppendLine("- Included complete file bytes: **$((($files | Measure-Object Length -Sum).Sum))**")
[void]$builder.AppendLine("- Generated receipt files indexed separately: **$($receipts.Count)**")
[void]$builder.AppendLine("- Excluded generated directories: $tick data/receipts_fabric/$tick, $tick __pycache__/$tick, $tick .git/$tick, and $tick node_modules/$tick".Replace("$tick ", $tick).Replace("/$tick", "/$tick"))
[void]$builder.AppendLine()
[void]$builder.AppendLine('## Project Structure')
[void]$builder.AppendLine()
[void]$builder.AppendLine('```text')
[void]$builder.AppendLine('BlockRelief-Fabric/')
foreach ($file in $files) {
    $relativePath = Get-RelativePath $file.FullName
    [void]$builder.AppendLine("- $relativePath")
}
[void]$builder.AppendLine('  data/receipts_fabric/ (420 generated receipt files; indexed below)')
[void]$builder.AppendLine('```')
[void]$builder.AppendLine()
[void]$builder.AppendLine('## File Index')
[void]$builder.AppendLine()
[void]$builder.AppendLine('| File | Bytes | Purpose hint |')
[void]$builder.AppendLine('|---|---:|---|')
foreach ($file in $files) {
    $relativePath = Get-RelativePath $file.FullName
    $hint = switch -Regex ($relativePath) {
        '^chaincode/' { 'Hyperledger Fabric chaincode and Go module metadata' ; break }
        '^backend/' { 'Fabric client, API, distribution, registration, statistics, or backend data' ; break }
        '^frontend/' { 'Browser dashboards and UI' ; break }
        '^network/' { 'Fabric network connection configuration' ; break }
        '^docs/' { 'Installation or demonstration documentation' ; break }
        '^data/' { 'Application data and generated operational logs' ; break }
        '\.(sh|ps1)$' { 'Deployment, network, test, inspection, or verification script' ; break }
        default { 'Project documentation or command reference' }
    }
    [void]$builder.AppendLine("| $tick$relativePath$tick | $($file.Length) | $hint |")
}
[void]$builder.AppendLine()
[void]$builder.AppendLine('## Generated Receipt Index')
[void]$builder.AppendLine()
[void]$builder.AppendLine("The directory $tick data/receipts_fabric/$tick contains $($receipts.Count) generated text receipts totaling $((($receipts | Measure-Object Length -Sum).Sum)) bytes. Their names are preserved below; the authoritative receipt table is included in full as $tick data/receipts_fabric.csv$tick above.".Replace("$tick ", $tick))
[void]$builder.AppendLine()
if ($receipts.Count -gt 0) {
    [void]$builder.AppendLine('```text')
    foreach ($receipt in $receipts) { [void]$builder.AppendLine("data/receipts_fabric/$($receipt.Name)") }
    [void]$builder.AppendLine('```')
}
[void]$builder.AppendLine()
[void]$builder.AppendLine('## Complete File Contents')
[void]$builder.AppendLine()
foreach ($file in $files) { Add-FileSection $builder $file }

[IO.File]::WriteAllText($output, $builder.ToString(), [Text.UTF8Encoding]::new($false))
Write-Output "Created $output ($((Get-Item $output).Length) bytes)"