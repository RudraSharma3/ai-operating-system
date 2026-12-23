param (
    [Parameter(Mandatory=$false)]
    [string]$TargetPath = (Get-Location).Path,
    [Parameter(Mandatory=$false)]
    [switch]$WithClaudeHooks,
    [Parameter(Mandatory=$false)]
    [string]$Owner
)

# Detect Git User and Project Name
$gitUser = (git config user.name 2>$null)
if (-not $gitUser) { $gitUser = $env:USERNAME }
if (-not $gitUser) { $gitUser = "Developer" }

$projectName = (Split-Path -Leaf $TargetPath)

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$TemplateDir = Join-Path $RepoRoot "templates\project"

function Test-ValidOwner([string]$h) {
    if ($h -match '^@[a-zA-Z0-9]([a-zA-Z0-9._-]*)(/[a-zA-Z0-9._-]+)?$') { return $true }
    if ($h -match '^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$') { return $true }
    return $false
}

# Derive owner handle if not passed
$derivedFromRemote = $false
if ($Owner) {
    if (-not (Test-ValidOwner $Owner)) {
        Write-Error "Invalid CODEOWNERS handle '$Owner'. Must be a GitHub username (@user), team (@org/team), or valid email address."
        exit 1
    }
} else {
    try {
        $remoteUrl = git -C $TargetPath remote get-url origin 2>$null
        if ($remoteUrl -and ($remoteUrl -match '(?:https?://[^/]+/|git@[^:]+:|ssh://git@[^/]+/)([^/]+)/')) {
            $cand = $Matches[1]
            if ($cand -notmatch '^@') { $cand = "@$cand" }
            if (Test-ValidOwner $cand) {
                $Owner = $cand
                $derivedFromRemote = $true
                Write-Host "`n  [AI-OS Installer Notice]: Owner handle derived from origin remote: $Owner. For organization repositories, replace with @org/team. Verify with: gh api repos/OWNER/REPO/codeowners/errors" -ForegroundColor Yellow
            }
        }
    } catch {
        $null = $_
    }
}

# ASCII Logo Header
Write-Host ""
Write-Host "    ___    ____      ____  _____ " -ForegroundColor Cyan
Write-Host "   /   |  /  _/     / __ \/ ___/ " -ForegroundColor Cyan
Write-Host "  / /| |  / /______/ / / /\__ \  " -ForegroundColor Cyan
Write-Host " / ___ |_/ /_____/ /_/ /___/ /  " -ForegroundColor Cyan
Write-Host "/_/  |_/___/      \____//____/   " -ForegroundColor Cyan
Write-Host "   ++ AI OPERATING SYSTEM v2.0 ++" -ForegroundColor Magenta
Write-Host "       by Rudra Sharma" -ForegroundColor DarkGray
Write-Host ""

Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host " AI Operating System (AI-OS by Rudra Sharma) - Project Integrator" -ForegroundColor Cyan
Write-Host " Target Project: $projectName ($TargetPath)" -ForegroundColor Cyan
Write-Host " User:           $gitUser" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan

# Safety Check: Verify Target Exists
if (-not (Test-Path $TargetPath)) {
    Write-Error "Target directory '$TargetPath' does not exist! Please check path."
    exit 1
}

# Step 1: Per-File Non-Destructive Copy
Write-Host "`n[1/3] Copying AI-OS architecture, rule files, and playbooks..." -ForegroundColor Green
$templateFiles = Get-ChildItem -Path $TemplateDir -Recurse -File -Force
foreach ($file in $templateFiles) {
    $relative = $file.FullName.Substring($TemplateDir.Length).TrimStart("\", "/")
    $normalizedRel = $relative.Replace("\", "/")
    if ($normalizedRel -eq ".github/CODEOWNERS") {
        continue
    }
    $destFile = Join-Path $TargetPath $relative
    $destDir = Split-Path -Parent $destFile
    if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Path $destDir -Force | Out-Null
    }
    if (-not (Test-Path $destFile)) {
        Copy-Item -Path $file.FullName -Destination $destFile -Force
        Write-Host "  + Added $relative" -ForegroundColor Gray
    } else {
        Write-Host "  = Preserved existing $relative" -ForegroundColor DarkGray
    }
}

# Non-destructive .gitignore merge
$destGitignore = Join-Path $TargetPath ".gitignore"
$srcGitignore = Join-Path $TemplateDir ".gitignore"
if (Test-Path $destGitignore) {
    $currentContent = Get-Content $destGitignore -Raw -ErrorAction SilentlyContinue
    if ($currentContent -notmatch "# --- AI-OS START ---") {
        $aiosBlock = "`n# --- AI-OS START ---`n.env`n.env.*`n!.env.example`n!.env.sample`n!.env.template`n!.env.dist`n.ai/private-names.txt`n.ai/evidence/`n# --- AI-OS END ---`n"
        Add-Content -Path $destGitignore -Value $aiosBlock
        Write-Host "  + Merged AI-OS secret rules into existing .gitignore" -ForegroundColor Gray
    } else {
        Write-Host "  = Existing .gitignore already contains AI-OS rules" -ForegroundColor DarkGray
    }
} else {
    Copy-Item -Path $srcGitignore -Destination $destGitignore -Force
    Write-Host "  + Created .gitignore with AI-OS rules" -ForegroundColor Gray
}

# Non-destructive CODEOWNERS configuration
$existingCo = $null
foreach ($cand in @(".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")) {
    $candPath = Join-Path $TargetPath $cand
    if (Test-Path $candPath) {
        $existingCo = $candPath
        break
    }
}

if ($existingCo) {
    $coContent = Get-Content $existingCo -Raw -ErrorAction SilentlyContinue
    if ($coContent -notmatch "\.ai/deps-approved\.txt") {
        if ($Owner) {
            $line = "`n.ai/deps-approved.txt $Owner`n"
            Add-Content -Path $existingCo -Value $line
            Write-Host "  + Appended .ai/deps-approved.txt to existing $(Split-Path -Leaf $existingCo)" -ForegroundColor Gray
        } else {
            Write-Host "  = Preserved existing $(Split-Path -Leaf $existingCo) without unowned pattern (no owner derived)" -ForegroundColor DarkGray
        }
    } else {
        Write-Host "  = Existing $(Split-Path -Leaf $existingCo) already covers .ai/deps-approved.txt" -ForegroundColor DarkGray
    }
} else {
    $destGithub = Join-Path $TargetPath ".github"
    if (-not (Test-Path $destGithub)) { New-Item -ItemType Directory -Path $destGithub -Force | Out-Null }
    $destCo = Join-Path $destGithub "CODEOWNERS"
    $srcCo = Join-Path $TemplateDir ".github\CODEOWNERS"
    if ($Owner) {
        $lines = Get-Content $srcCo
        $outLines = [System.Collections.Generic.List[string]]::new()
        if ($derivedFromRemote) {
            $outLines.Add("# owner derived from origin remote; for organization repositories replace with @org/team; verify with: gh api repos/OWNER/REPO/codeowners/errors")
        }
        foreach ($line in $lines) {
            if ($line -match '^\s*#' -or [string]::IsNullOrWhiteSpace($line)) {
                $outLines.Add($line)
            } else {
                $outLines.Add("$line $Owner")
            }
        }
        $outLines | Set-Content -Path $destCo -Encoding utf8
        Write-Host "  + Created .github/CODEOWNERS assigned to $Owner" -ForegroundColor Gray
    } else {
        $commentLines = @(
            "# AI Operating System Code Owners",
            "# Core AI-OS security boundary: requires human CODEOWNER review for rule promotion, hook modification, or harness changes.",
            "# Any pull request modifying these critical infrastructure paths requires an approving review from a human CODEOWNER.",
            "#",
            "# To activate CODEOWNERS protection, add '@your-handle' to each path below:",
            "# AGENTS.md @your-handle",
            "# .ai/rules/ @your-handle",
            "# .githooks/ @your-handle",
            "# scripts/ @your-handle",
            "# .github/workflows/ @your-handle",
            "# .ai/deps-approved.txt @your-handle"
        )
        $commentLines | Set-Content -Path $destCo -Encoding utf8
        Write-Host "  + Created .github/CODEOWNERS with comments only (no owner derived)" -ForegroundColor Gray
    }
}

$destAiDir = Join-Path $TargetPath ".ai"
if (-not (Test-Path $destAiDir)) { New-Item -ItemType Directory -Path $destAiDir -Force | Out-Null }
$destPrivNames = Join-Path $destAiDir "private-names.txt"
if (-not (Test-Path $destPrivNames)) { "" | Set-Content -Path $destPrivNames -Encoding UTF8 }

function Get-AiOsPython {
    foreach ($candidate in @($env:AI_OS_PYTHON_BIN, "python3", "python")) {
        if (-not $candidate -or -not (Get-Command $candidate -ErrorAction SilentlyContinue)) { continue }
        & $candidate -c "import sys; sys.exit(sys.version_info < (3, 9))" 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { return $candidate }
    }
    return $null
}

# Step 2: Configure Git Hooks and Chaining
Write-Host "`n[2/3] Configuring secret protection and Git hooks..." -ForegroundColor Green
Push-Location $TargetPath
try {
    $guardArmed = $true
    $pythonBin = Get-AiOsPython
    if ($pythonBin) {
        & $pythonBin (Join-Path $RepoRoot "scripts/ai_os.py") wire-hooks $TargetPath
        if ($LASTEXITCODE -ne 0) { $guardArmed = $false }
    } else {
        $existingHooksPath = (git config core.hooksPath 2>$null)
        $hookDir = (git rev-parse --git-path hooks 2>$null)
        $activeHooks = @()
        if ($hookDir -and (Test-Path $hookDir)) {
            $activeHooks = @(Get-ChildItem -Path $hookDir -File | Where-Object { $_.Extension -ne ".sample" })
        }
        if ($hookDir -and -not $existingHooksPath -and $activeHooks.Count -eq 0) {
            git config core.hooksPath .githooks
            Write-Host "  + Set core.hooksPath to .githooks" -ForegroundColor Gray
        } elseif ($existingHooksPath -ne ".githooks") {
            $guardArmed = $false
            Write-Host "  ! Python 3.9+ was not found, so existing git hooks were left alone and the guard is NOT armed." -ForegroundColor Yellow
            Write-Host "    Add this line to your pre-commit hook:  bash .githooks/pre-commit || exit 1" -ForegroundColor Yellow
        }
    }
} finally {
    Pop-Location
}

# Step 2.5: Optional Claude Code Hooks (Opt-In)
if ($WithClaudeHooks) {
    Write-Host "`n[2.5/3] Configuring optional Claude Code hooks..." -ForegroundColor Green
    $destClaude = Join-Path $TargetPath ".claude"
    $destHooks = Join-Path $destClaude "hooks"
    if (-not (Test-Path $destHooks)) { New-Item -ItemType Directory -Path $destHooks -Force | Out-Null }
    
    $hooksSrc = Join-Path $RepoRoot ".ai-os\optional\claude-hooks"
    if (-not (Test-Path $hooksSrc)) { $hooksSrc = Join-Path $TemplateDir ".ai-os\optional\claude-hooks" }
    
    if (Test-Path $hooksSrc) {
        Copy-Item -Path (Join-Path $hooksSrc "*.sh") -Destination $destHooks -Force -ErrorAction SilentlyContinue
        Copy-Item -Path (Join-Path $hooksSrc "*.ps1") -Destination $destHooks -Force -ErrorAction SilentlyContinue
        Write-Host "  + Installed optional Claude Code hooks into .claude/hooks/" -ForegroundColor Gray
        $settingsSrc = Join-Path $hooksSrc "settings.json"
        $settingsDest = Join-Path $destClaude "settings.json"
        if ($pythonBin) {
            & $pythonBin (Join-Path $RepoRoot "scripts/ai_os.py") wire-hooks $TargetPath --claude-settings $settingsSrc
        } elseif (-not (Test-Path $settingsDest)) {
            Copy-Item -Path $settingsSrc -Destination $settingsDest
            Write-Host "  + Configured Claude Code settings in .claude/settings.json" -ForegroundColor Gray
        } else {
            Copy-Item -Path $settingsSrc -Destination "$settingsDest.ai-os-update" -Force
            Write-Host "  ! Existing .claude/settings.json kept. Merge .claude/settings.json.ai-os-update by hand." -ForegroundColor Yellow
        }
    }
}

# Step 3: Run Diagnostic Validation
Write-Host "`n[3/3] Running health integrity check..." -ForegroundColor Green
$doctorScript = Join-Path $RepoRoot "scripts\doctor.ps1"
if (Test-Path $doctorScript) {
    & $doctorScript -ProjectPath $TargetPath
}

Write-Host "`n========================================================================" -ForegroundColor Yellow
Write-Host " Hey $gitUser! AI-OS by Rudra is successfully integrated" -ForegroundColor Yellow
Write-Host "    into your project '$projectName'!" -ForegroundColor Yellow
if (-not $guardArmed) { Write-Host " The commit guard is NOT armed. See the messages under step 2/3." -ForegroundColor Red }
Write-Host "========================================================================" -ForegroundColor Yellow

Write-Host "`n NEXT STEP: Open '$projectName' in your AI IDE (Antigravity/Cursor/Claude Code)" -ForegroundColor Cyan
Write-Host "   and paste this EXACT first prompt into chat:" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------------------" -ForegroundColor White
Write-Host "Read AGENTS.md and follow .ai-os/playbooks/codebase-analysis.md to analyze this repository." -ForegroundColor Green
Write-Host "Please map our existing codebase, update docs/architecture.md, docs/conventions.md," -ForegroundColor Green
Write-Host "and docs/graph.md with our current components, tech stack, and data flow," -ForegroundColor Green
Write-Host "and conclude with the AI-OS integration greeting and next steps menu." -ForegroundColor Green
Write-Host "------------------------------------------------------------------------" -ForegroundColor White
Write-Host ""
