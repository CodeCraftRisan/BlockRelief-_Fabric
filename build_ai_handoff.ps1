# ============================================================
#  Build AI_HANDOFF.md — analysis + complete code in one file
# ============================================================
#  Generates a single markdown document that an AI can read to
#  fully understand the codebase AND continue development:
#    1. PROJECT_SUMMARY.md (analysis, tree, API/chaincode refs, quirks)
#    2. Complete contents of every important source/config/script/doc
#
#  Re-run after any code change to refresh the bundle:
#    powershell -ExecutionPolicy Bypass -File build_ai_handoff.ps1
# ============================================================

$ErrorActionPreference = 'Stop'

$root = (Get-Location).Path
$summary = Join-Path $root 'PROJECT_SUMMARY.md'
$output = Join-Path $root 'AI_HANDOFF.md'
$tick = [char]96

# ---- What to EXCLUDE from the bundle -------------------------
$excludeDirs = @('.venv', '__pycache__', '.git', 'node_modules', 'data', 'ml')
$excludeFiles = @(
    'PROJECT_BUNDLE.md',     # old generated snapshot
    'AI_HANDOFF.md',         # this bundle
    'PROJECT_SUMMARY.md',    # prepended separately (not duplicated below)
    'backend_server.log',
    'backend_server_err.log',
    'server_pid.txt'
)

function Get-RelativePath([string]$path) {
    return $path.Substring($root.Length + 1).Replace('\', '/')
}

function Get-CodeFence([string]$path) {
    switch ([IO.Path]::GetExtension($path).ToLowerInvariant()) {
        '.py'     { return 'python' }
        '.go'     { return 'go' }
        '.ps1'    { return 'powershell' }
        '.sh'     { return 'bash' }
        '.bat'    { return 'batch' }
        '.json'   { return 'json' }
        '.yaml'   { return 'yaml' }
        '.yml'    { return 'yaml' }
        '.html'   { return 'html' }
        '.sol'    { return 'solidity' }
        '.md'     { return 'markdown' }
        '.txt'    { return 'text' }
        default   { return 'text' }
    }
}

function Get-Hint([string]$rel) {
    switch -Regex ($rel) {
        '^chaincode/' { return 'Hyperledger Fabric Go chaincode (the smart contract) or module metadata.' }
        '^backend/fabric_api' { return 'Flask REST API server for the dashboards.' }
        '^backend/fabric_stats.py' { return 'Core helper: runs Fabric peer CLI via WSL for all query/invoke calls.' }
        '^backend/fabric_client.py' { return 'Reference (non-installed) hfc Python SDK client; not used at runtime.' }
        '^backend/register_all.py' { return 'Bulk on-chain registration of all 420 victims (with ML fraud gate).' }
        '^backend/fabric_distribute.py' { return 'Off-chain distribution pipeline: bank credit + receipt + SMS (on-chain first).' }
        '^backend/fraud_detector.py' { return 'Isolation Forest ML fraud detector (VALID / SUSPICIOUS / FLAGGED).' }
        '^backend/sms_gateway' { return 'SMS: simulator + free email-to-SMS (Gmail SMTP) gateways.' }
        '^backend/withdraw_reserve.py' { return 'Reserve withdrawal off-chain settlement companion (NOTE: arg mismatch quirk).' }
        '^backend/verify_payment.py' { return 'Test utility: verifies on-chain receiptHash matches CSV.' }
        '^frontend/' { return 'Browser dashboard (HTML/JS).' }
        '^bridge/' { return 'Fabric-to-Ethereum proof-anchoring bridge (Web3.py).' }
        '^ethereum/' { return 'Solidity contract + ABI + deployment guide.' }
        '^network/' { return 'Fabric network config/scripts (channels, Org3, connection profiles).' }
        '^benchmarks/' { return 'Hyperledger Caliper benchmark configs.' }
        '^docs/' { return 'Installation and supervisor-demo documentation.' }
        '^README|^HOW_TO_RUN|^COMPLETE_SUMMARY|^IMPLEMENTATION|^PROJECT_STATUS|^BANGLA_SUMMARY|^Q1_' { return 'Project documentation (note: some status claims are aspirational - cross-check section 23 of the summary).' }
        '\.(sh|ps1|bat)$' { return 'Deployment / test / orchestration script.' }
        default { return 'Project file.' }
    }
}

# ---- Collect files --------------------------------------------
$files = Get-ChildItem -Path $root -Recurse -File | Where-Object {
    $rel = Get-RelativePath $_.FullName
    $inExcludedDir = $false
    foreach ($d in $excludeDirs) {
        if ($rel -match "(^|/)$([regex]::Escape($d))(/)") { $inExcludedDir = $true; break }
    }
    -not $inExcludedDir -and
    ($excludeFiles -notcontains $rel) -and
    ($rel -ne (Get-RelativePath $output))
} | Sort-Object { Get-RelativePath $_.FullName }

# ---- Assemble -------------------------------------------------
$b = [Text.StringBuilder]::new()
$generatedAt = Get-Date -Format 'yyyy-MM-dd HH:mm:ss K'

[void]$b.AppendLine('# BlockRelief-Fabric — AI Handoff Bundle (Analysis + Complete Code)')
[void]$b.AppendLine()
[void]$b.AppendLine("> Generated: $generatedAt")
[void]$b.AppendLine('> This file is split into two parts so it can be fed to an AI to continue development:')
[void]$b.AppendLine('>')
[void]$b.AppendLine('> 1. **PART 1 — ANALYSIS:** the full project summary (architecture, tree,')
[void]$b.AppendLine('>    chaincode/API references, security, quirks, ports, dependencies, status).')
[void]$b.AppendLine('> 2. **PART 2 — CODE:** complete contents of every important file, one section per file.')
[void]$b.AppendLine('>')
[void]$b.AppendLine('> Re-generate after code changes with:')
[void]$b.AppendLine("> ``powershell -ExecutionPolicy Bypass -File build_ai_handoff.ps1``")
[void]$b.AppendLine()
[void]$b.AppendLine("Included files: **$($files.Count)** text-based files. Excluded (data/logs/binaries): `.venv/`, `__pycache__/`, `data/` (CSV schemas are in PART 1, section 14), `ml/fraud_detector.pkl` (binary model), server logs, `PROJECT_BUNDLE.md`.")
[void]$b.AppendLine()
[void]$b.AppendLine('---')
[void]$b.AppendLine()
[void]$b.AppendLine('# PART 1 — PROJECT SUMMARY (Analysis)')
[void]$b.AppendLine()
[void]$b.AppendLine('````markdown')
[void]$b.Append([IO.File]::ReadAllText($summary, [Text.UTF8Encoding]::new($false)))
if (-not $b.ToString().EndsWith("`n")) { [void]$b.AppendLine() }
[void]$b.AppendLine('````')
[void]$b.AppendLine()
[void]$b.AppendLine('---')
[void]$b.AppendLine()
[void]$b.AppendLine('# PART 2 — COMPLETE FILE CONTENTS')
[void]$b.AppendLine()
[void]$b.AppendLine('Each section below is one real file. Use the paths and hints to navigate the repo.')
[void]$b.AppendLine()

foreach ($file in $files) {
    $rel = Get-RelativePath $file.FullName
    $lang = Get-CodeFence $rel
    $hint = Get-Hint $rel
    [void]$b.AppendLine("## $tick$rel$tick")
    [void]$b.AppendLine()
    [void]$b.AppendLine("- Size: $($file.Length) bytes  ·  Purpose: $hint")
    [void]$b.AppendLine()
    [void]$b.AppendLine(('````' + $lang))
    $content = [IO.File]::ReadAllText($file.FullName, [Text.UTF8Encoding]::new($false))
    [void]$b.Append($content)
    if (-not $content.EndsWith("`n")) { [void]$b.AppendLine() }
    [void]$b.AppendLine('````')
    [void]$b.AppendLine()
}

[IO.File]::WriteAllText($output, $b.ToString(), [Text.UTF8Encoding]::new($false))
Write-Output "Created $output ($((Get-Item $output).Length) bytes, $((Get-Content $output).Count) lines)"